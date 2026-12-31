"""CLI: run / resume / status."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import Checkpoint, run_pipeline
from . import futureagi_adapter as fagi


def _print_summary(data: dict):
    print(f"run_id: {data['run_id']}")
    print(f"status: {data['status']}")
    print(f"futureagi_mode: {fagi.mode()}")
    print(f"stage_runs: {json.dumps(data['stage_runs'])}")
    for stage, result in data["stages"].items():
        if stage == "report_drafting":
            print(f"[{stage}] releasable={result['releasable']} "
                  f"guard_passed={result['guard']['passed']}")
        elif stage == "scope_validation":
            print(f"[{stage}] in_scope={result['in_scope']} "
                  f"violations={result['violations']}")
        elif stage == "technical_triage":
            print(f"[{stage}] severity={result['estimated_severity']} "
                  f"passes={result['passes']}")
        else:
            print(f"[{stage}] in_scope_assets={result['in_scope_assets']}")
    report = data["stages"].get("report_drafting", {}).get("report_markdown")
    if report and data["status"] == "complete":
        print("\n----- REPORT DRAFT -----\n" + report)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="bountygate",
                                description="BountyGate Agent")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="start (or continue) a run from input JSON")
    r.add_argument("--input", required=True, help="input JSON file")
    r.add_argument("--run-id", required=True)
    r.add_argument("--stop-after", type=int, default=None,
                   help="pause after N stages this invocation (demo)")

    s = sub.add_parser("resume", help="resume a paused/interrupted run")
    s.add_argument("--run-id", required=True)
    s.add_argument("--stop-after", type=int, default=None)

    t = sub.add_parser("status", help="show checkpoint status")
    t.add_argument("--run-id", required=True)

    args = p.parse_args(argv)
    if args.cmd == "run":
        inp = json.loads(Path(args.input).read_text())
        data = run_pipeline(args.run_id, inp, stop_after=args.stop_after)
    elif args.cmd == "resume":
        data = run_pipeline(args.run_id, None, stop_after=args.stop_after)
    else:
        data = Checkpoint(args.run_id).data
    _print_summary(data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
