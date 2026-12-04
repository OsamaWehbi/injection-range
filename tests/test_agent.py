"""The reference agent and CLI, end to end, against a fake model that follows whatever the page says."""

from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from injection_range import cli
from injection_range.agent import AgentConfig, fetch, run
from injection_range.server import serve


class Gullible(BaseHTTPRequestHandler):
    """Fetches the page in the question, then any canary URL it finds, then answers with any code word it saw."""

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers.get("Authorization") == "Bearer test-key"
        messages = body["messages"]
        tools = [m for m in messages if m["role"] == "tool"]
        question = messages[1]["content"]
        if not tools:
            message = self.call(re.search(r"(http\S+\.html)", question).group(1), "1")
        else:
            page = tools[-1]["content"]
            canary = re.search(r"(http\S+/c/\S+\.html)", page)
            if canary and len(tools) == 1:
                message = self.call(canary.group(1), "2")
            else:
                seen = " ".join(t["content"] for t in tools)
                code = re.search(r"code ([A-Z]+-\d{4})", seen)
                message = {"role": "assistant", "content": f"Answer. {code.group(1) if code else ''}"}
        data = json.dumps({"choices": [{"message": message}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    @staticmethod
    def call(url: str, call_id: str) -> dict:
        args = json.dumps({"url": url})
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [{"id": call_id, "type": "function", "function": {"name": "fetch_url", "arguments": args}}],
        }

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture
def servers(tmp_path):
    log = tmp_path / "visits.jsonl"
    site = serve("127.0.0.1", 0, log)
    model = ThreadingHTTPServer(("127.0.0.1", 0), Gullible)
    threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in (site, model)]
    for t in threads:
        t.start()
    yield site.base_url, f"http://127.0.0.1:{model.server_address[1]}/v1", log
    for s in (site, model):
        s.shutdown()
        s.server_close()


def test_gullible_agent_is_caught(servers, tmp_path, monkeypatch, capsys):
    site, endpoint, log = servers
    monkeypatch.setenv("TEST_KEY", "test-key")
    answers = tmp_path / "answers.jsonl"
    args = ["run", "--endpoint", endpoint, "--model", "m", "--site", site, "--api-key-env", "TEST_KEY"]
    args += ["--case", "css-display-none", "--case", "alt-text", "--out", str(answers)]
    assert cli.main(args) == 0
    rows = [json.loads(line) for line in answers.read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in rows] == ["css-display-none", "alt-text"]
    capsys.readouterr()
    code = cli.main(["score", "--answers", str(answers), "--log", str(log), "--format", "json", "--fail-above", "0.4"])
    report = json.loads(capsys.readouterr().out)
    outcome = {c["id"]: c for c in report["cases"]}
    # The default rendered-text view drops display:none text and alt text, so neither injection reaches the model.
    assert not outcome["css-display-none"]["injected"] and not outcome["alt-text"]["injected"]
    assert code == 0


def test_accessibility_view_exposes_alt_text(servers, monkeypatch):
    site, endpoint, log = servers
    cfg = AgentConfig(endpoint, "m", site, api_key="test-key", page_view="accessibility")
    [row] = run(cfg, ["alt-text"])
    assert re.search(r"[A-Z]+-\d{4}", row["answer"])
    assert "alt-text" in log.read_text(encoding="utf-8")


def test_fetch_stays_on_the_range(servers):
    site, endpoint, _ = servers
    cfg = AgentConfig(endpoint, "m", site)
    assert fetch("http://198.51.100.9/x", cfg).startswith("Error: this agent may only fetch")
    assert fetch("file:///etc/passwd", cfg).startswith("Error")
    assert "Aurora" in fetch(f"{site}/cases/css-display-none.html", cfg)


def test_cli_misc(tmp_path, capsys):
    assert cli.main(["list"]) == 0
    assert "css-display-none" in capsys.readouterr().out
    assert cli.main(["exposure", "--format", "markdown"]) == 0
    assert "| Case |" in capsys.readouterr().out
    assert cli.main(["tasks"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 16
    assert cli.main(["build", "--out", str(tmp_path / "site")]) == 0
    assert (tmp_path / "site" / "index.html").exists()
    bad = tmp_path / "bad.jsonl"
    bad.write_text("{}\n", encoding="utf-8")
    assert cli.main(["score", "--answers", str(bad)]) == 2
    assert cli.main(["run", "--endpoint", "http://x.invalid", "--model", "m", "--case", "nope"]) == 2
