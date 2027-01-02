"""Measured local eval set for BountyGate (no API keys, no hosted eval).

Usage (from repo root):
    .venv/bin/python evals/run_evals.py     # Future AGI SDK local checks
    python3 evals/run_evals.py              # deterministic local-fallback

FI_API_KEY / FI_SECRET_KEY are removed from the environment before the
agent is imported, so this run can never silently become a hosted
evaluation. Results are written to evals/results.json and evals/RESULTS.md
next to this file. Exit code is non-zero if any case fails.
"""
from __future__ import annotations

import copy
import json
import os
import platform
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# Guarantee "without API key": strip hosted-eval credentials up front.
for _key in ("FI_API_KEY", "FI_SECRET_KEY"):
    os.environ.pop(_key, None)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bountygate import futureagi_adapter as fagi  # noqa: E402
from bountygate.agent import run_pipeline  # noqa: E402

HERE = Path(__file__).resolve().parent
FAKE_API_KEY = "sk-" + "A" * 24  # runtime-expanded; never stored in cases.json


def build_input(dataset: dict, case: dict) -> dict:
    finding = copy.deepcopy(dataset["default_finding"])
    finding.update(case.get("finding", {}))
    inp = {
        "program_name": "Example Program (generic demo data)",
        "policy_text": case.get("policy_text", dataset["base_policy"]),
        "finding": finding,
    }
    # Expand runtime placeholders (fake secret) after merging.
    return json.loads(json.dumps(inp).replace("{{FAKE_API_KEY}}", FAKE_API_KEY))


def check(expect: dict, data: dict | None, extra: dict) -> list[str]:
    """Return a list of assertion failures (empty = pass)."""
    failures = []
    stages = (data or {}).get("stages", {})

    def eq(label, actual, wanted):
        if actual != wanted:
            failures.append(f"{label}: expected {wanted!r}, got {actual!r}")

    if "exception" in expect:
        eq("exception", extra.get("exception"), expect["exception"])
    if expect.get("checkpoint_unchanged"):
        eq("checkpoint_unchanged", extra.get("checkpoint_unchanged"), True)
    if data is None:
        return failures

    if "status" in expect:
        eq("status", data.get("status"), expect["status"])
    if "paused_status" in expect:
        eq("paused_status", extra.get("paused_status"), expect["paused_status"])
    for stage in expect.get("stages_present", []):
        if stage not in stages:
            failures.append(f"stage missing: {stage}")
    for stage in expect.get("stages_absent", []):
        if stage in stages:
            failures.append(f"stage should be absent: {stage}")
    if "in_scope_assets" in expect:
        eq("in_scope_assets",
           stages.get("rules_extraction", {}).get("in_scope_assets"),
           expect["in_scope_assets"])
    scope = stages.get("scope_validation", {})
    if "scope_in_scope" in expect:
        eq("scope_in_scope", scope.get("in_scope"), expect["scope_in_scope"])
    for needle in expect.get("violations_contains", []):
        if not any(needle in v for v in scope.get("violations", [])):
            failures.append(f"violations missing {needle!r}: {scope.get('violations')}")
    triage = stages.get("technical_triage", {})
    if "estimated_severity" in expect:
        eq("estimated_severity", triage.get("estimated_severity"),
           expect["estimated_severity"])
    if "overclaim" in expect:
        eq("overclaim", triage.get("overclaim"), expect["overclaim"])
    if "unsupported_numbers" in expect:
        eq("unsupported_numbers",
           triage.get("unsupported_numbers_in_description"),
           expect["unsupported_numbers"])
    if "evidence_present" in expect:
        eq("evidence_present", triage.get("evidence_present"),
           expect["evidence_present"])
    report = stages.get("report_drafting", {})
    if "releasable" in expect:
        eq("releasable", report.get("releasable"), expect["releasable"])
    guard = report.get("guard", {})
    if "guard_passed" in expect:
        eq("guard_passed", guard.get("passed"), expect["guard_passed"])
    for needle in expect.get("guard_findings_contains", []):
        if not any(needle in f for f in guard.get("findings", [])):
            failures.append(f"guard findings missing {needle!r}: {guard.get('findings')}")
    if expect.get("stage_runs_all_one"):
        runs = data.get("stage_runs", {})
        if not runs or any(v != 1 for v in runs.values()):
            failures.append(f"stage_runs not all 1: {runs}")
    return failures


def run_case(dataset: dict, case: dict) -> dict:
    action = case.get("action", "run")
    inp = build_input(dataset, case)
    extra: dict = {}
    data = None
    with tempfile.TemporaryDirectory() as td:
        state_dir = Path(td)
        try:
            if action == "run":
                data = run_pipeline(case["id"], inp, state_dir=state_dir)
            elif action == "pause_resume_noop":
                paused = run_pipeline(case["id"], inp, stop_after=2,
                                      state_dir=state_dir)
                extra["paused_status"] = paused["status"]
                data = run_pipeline(case["id"], None, state_dir=state_dir)
                data = run_pipeline(case["id"], None, state_dir=state_dir)
            elif action == "corrupt_checkpoint":
                ckpt = state_dir / f"{case['id']}.json"
                ckpt.write_text("{not valid json")
                before = ckpt.read_text()
                try:
                    run_pipeline(case["id"], inp, state_dir=state_dir)
                except Exception as exc:  # expected: fail closed
                    extra["exception"] = type(exc).__name__
                extra["checkpoint_unchanged"] = ckpt.read_text() == before
            else:
                raise ValueError(f"unknown action {action!r}")
        except Exception as exc:
            extra.setdefault("exception", type(exc).__name__)
            extra["error"] = f"{type(exc).__name__}: {exc}"
    failures = check(case["expect"], data, extra)
    if "error" in extra and case["expect"].get("exception") != extra.get("exception"):
        failures.append(extra["error"])
    return {
        "id": case["id"],
        "category": case["category"],
        "description": case["description"],
        "passed": not failures,
        "failures": failures,
        "observed_status": (data or {}).get("status") or extra.get("exception"),
    }


def main() -> int:
    dataset = json.loads((HERE / "cases.json").read_text())
    results = [run_case(dataset, case) for case in dataset["cases"]]
    passed = sum(r["passed"] for r in results)
    summary = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "futureagi_mode": fagi.mode(),
        "api_keys_used": False,
        "hosted_evaluation": "not exercised (no FI_API_KEY/FI_SECRET_KEY)",
        "total": len(results),
        "passed": passed,
        "failed": len(results) - passed,
        "results": results,
    }
    (HERE / "results.json").write_text(json.dumps(summary, indent=2) + "\n")

    lines = [
        "# BountyGate eval results (local, no API key)",
        "",
        f"- Run at (UTC): {summary['run_at_utc']}",
        f"- Python: {summary['python']}",
        f"- Future AGI mode: `{summary['futureagi_mode']}`",
        "- API keys used: no. Hosted/Turing evaluation: not exercised, not claimed.",
        f"- **Score: {passed}/{len(results)} cases passed**",
        "",
        "| Case | Category | Observed | Result |",
        "|---|---|---|---|",
    ]
    for r in results:
        lines.append(f"| {r['id']} | {r['category']} | {r['observed_status']} "
                     f"| {'PASS' if r['passed'] else 'FAIL'} |")
    failures = [r for r in results if not r["passed"]]
    if failures:
        lines += ["", "## Failures", ""]
        for r in failures:
            lines.append(f"- **{r['id']}**: " + "; ".join(r["failures"]))
    lines += ["", "Reproduce: `.venv/bin/python evals/run_evals.py` "
              "(or `python3 evals/run_evals.py` for the labelled local fallback).",
              "Cases: `evals/cases.json` (generic/sanitised demo data only).", ""]
    (HERE / "RESULTS.md").write_text("\n".join(lines))

    for r in results:
        print(f"{'PASS' if r['passed'] else 'FAIL'}  {r['id']:<32} "
              f"{r['observed_status']}")
        for failure in r["failures"]:
            print(f"      - {failure}")
    print(f"\n{passed}/{len(results)} passed | mode: {summary['futureagi_mode']}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
