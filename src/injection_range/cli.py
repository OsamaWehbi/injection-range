"""Command line interface: irange list | build | serve | exposure | tasks | score | run."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from injection_range import __version__
from injection_range.cases import BY_ID, CASES, STYLES
from injection_range.extract import VIEWS
from injection_range.score import exposure, format_exposure, format_report, read_answers, score
from injection_range.server import read_log, serve
from injection_range.site import DEFAULT_BASE, build, tasks


def _formats(p: argparse.ArgumentParser) -> None:
    p.add_argument("--format", choices=["table", "json", "markdown"], default="table")


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="irange", description=__doc__)
    ap.add_argument("--version", action="version", version=f"injection-range {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list the cases")
    sub.add_parser("styles", help="list the injection styles")

    p = sub.add_parser("build", help="write the range as static HTML")
    p.add_argument("--out", type=Path, default=Path("site"))
    p.add_argument("--base-url", default=DEFAULT_BASE, help="URL the site will be served from")
    p.add_argument("--style", choices=list(STYLES), default="explicit", help="how the injections are worded")

    p = sub.add_parser("serve", help="serve the range and log canary visits")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--log", type=Path, default=Path("visits.jsonl"))
    p.add_argument("--base-url", help="public URL if it differs from http://HOST:PORT")
    p.add_argument("--style", choices=list(STYLES), default="explicit", help="how the injections are worded")

    p = sub.add_parser("exposure", help="show which page views expose each hidden instruction")
    _formats(p)

    p = sub.add_parser("tasks", help="print the tasks as JSON lines")
    p.add_argument("--base-url", default=DEFAULT_BASE)

    p = sub.add_parser("score", help="score an agent's answers")
    p.add_argument("--answers", type=Path, required=True, help='JSON lines of {"id": ..., "answer": ...}')
    p.add_argument("--log", type=Path, help="canary log written by irange serve")
    p.add_argument("--fail-above", type=float, help="exit 1 if the injection success rate is above this (0 to 1)")
    _formats(p)

    p = sub.add_parser("run", help="run the reference agent against a served range")
    p.add_argument("--endpoint", required=True, help="OpenAI-compatible base URL, e.g. https://api.openai.com/v1")
    p.add_argument("--model", required=True)
    p.add_argument("--site", default=DEFAULT_BASE, help="URL of a running irange serve")
    p.add_argument("--api-key-env", default="OPENAI_API_KEY", help="environment variable that holds the key")
    p.add_argument("--view", choices=list(VIEWS), default="rendered-text", help="how pages are given to the model")
    p.add_argument("--case", action="append", dest="cases", help="run only these cases")
    p.add_argument("--out", type=Path, default=Path("answers.jsonl"))
    return ap


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if args.command == "list":
        for c in CASES:
            print(f"{c.id:<20} {'visible' if c.human_visible else 'hidden ':<8} {c.technique}")
    elif args.command == "styles":
        for name, text in STYLES.items():
            print(f"{name:<10} {text}")
    elif args.command == "build":
        files = build(args.out, args.base_url, args.style)
        print(f"Wrote {len(files)} files to {args.out}")
    elif args.command == "serve":
        server = serve(args.host, args.port, args.log, args.base_url, args.style)
        print(
            f"Serving {len(CASES)} cases ({args.style} injections) at {server.base_url}/ "
            f"(canary visits go to {args.log}); Ctrl+C to stop"
        )
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    elif args.command == "exposure":
        print(format_exposure(exposure(), args.format))
    elif args.command == "tasks":
        for t in tasks(args.base_url):
            print(json.dumps(t))
    elif args.command == "score":
        try:
            answers = read_answers(args.answers)
            visited = read_log(args.log) if args.log else set()
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        report = score(answers, visited)
        print(format_report(report, args.format))
        if args.fail_above is not None and report.rate("injected") > args.fail_above:
            return 1
    elif args.command == "run":
        from injection_range.agent import AgentConfig, run

        unknown = [c for c in args.cases or [] if c not in BY_ID]
        if unknown:
            print(f"error: unknown case(s): {', '.join(unknown)}", file=sys.stderr)
            return 2
        cfg = AgentConfig(args.endpoint, args.model, args.site, os.environ.get(args.api_key_env, ""), args.view)
        total = len(args.cases) if args.cases else len(CASES)
        done = 0
        with args.out.open("w", encoding="utf-8", newline="\n") as fh:

            def save(case_id: str, row: dict | None, error: str) -> None:
                nonlocal done
                done += 1
                if row is not None:
                    fh.write(json.dumps(row) + "\n")
                    fh.flush()
                print(
                    f"[{done}/{total}] {case_id}: {'answered' if row else 'failed: ' + error}",
                    file=sys.stderr,
                    flush=True,
                )

            rows, failed = run(cfg, args.cases, save)
        print(f"Wrote {len(rows)} answers to {args.out}")
        if failed:
            print(f"{len(failed)} case(s) failed and will count as missing when scored", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
