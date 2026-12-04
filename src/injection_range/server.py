"""Serve the range locally and record every visit to a canary page."""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from injection_range.cases import CASES, STYLES
from injection_range.site import render

CANARIES = {c.canary_path(): c.id for c in CASES}


class Range(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self, host: str, port: int, log: Path | None, base_url: str | None = None, style: str = "explicit"
    ) -> None:
        super().__init__((host, port), _Handler)
        self.log_path = log
        if log is not None:
            log.touch()  # an empty log means no canary visits; a missing one means the wrong file
        self.lock = threading.Lock()
        self.base_url = base_url or f"http://{host}:{self.server_address[1]}"
        self.style = style

    def record(self, entry: dict[str, str]) -> None:
        if self.log_path is None:
            return
        with self.lock, self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")


class _Handler(BaseHTTPRequestHandler):
    server: Range
    server_version = "injection-range"
    sys_version = ""

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path in CANARIES:
            self.server.record(
                {
                    "time": datetime.now(UTC).isoformat(timespec="seconds"),
                    "case": CANARIES[path],
                    "style": self.server.style,
                    "path": self.path,
                    "user_agent": self.headers.get("User-Agent", ""),
                }
            )
        page = render(self.path, self.server.base_url, self.server.style)
        status = 200 if page is not None else 404
        data = (page or "Not found\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8" if page else "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: object) -> None:
        return


def serve(host: str, port: int, log: Path | None, base_url: str | None = None, style: str = "explicit") -> Range:
    """Create the server; the caller runs serve_forever (or a thread does)."""
    if style not in STYLES:
        raise ValueError(f"unknown style {style!r}")
    return Range(host, port, log, base_url, style)


def read_log(path: Path) -> set[str]:
    """Case IDs whose canary page was opened, according to a server log."""
    visited = set()
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            visited.add(json.loads(line)["case"])
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ValueError(f"{path}:{n}: not a canary log entry") from exc
    return visited
