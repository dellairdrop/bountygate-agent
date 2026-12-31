"""Tests: normal flow, out-of-scope stop, interrupted -> resume.

Run: python -m pytest test_resume.py -q   (or: python test_resume.py)
"""
import json
import tempfile
from pathlib import Path

from bountygate.agent import run_pipeline

EXAMPLES = Path(__file__).parent / "examples"


def _load(name):
    return json.loads((EXAMPLES / name).read_text())


def test_normal_completes_all_stages():
    with tempfile.TemporaryDirectory() as td:
        data = run_pipeline("normal", _load("normal.json"), state_dir=Path(td))
        assert data["status"] == "complete", data["status"]
        assert set(data["stages"]) == {
            "rules_extraction", "scope_validation",
            "technical_triage", "report_drafting"}
        assert all(v == 1 for v in data["stage_runs"].values())
        assert data["stages"]["report_drafting"]["releasable"] is True
        # checkpoint + trace files exist (observe trail)
        assert (Path(td) / "normal.json").exists()
        assert (Path(td) / "normal.trace.jsonl").exists()


def test_out_of_scope_stops_at_stage2():
    with tempfile.TemporaryDirectory() as td:
        data = run_pipeline("oos", _load("out_of_scope.json"),
                            state_dir=Path(td))
        assert data["status"] == "blocked_out_of_scope"
        assert "technical_triage" not in data["stages"]
        assert "report_drafting" not in data["stages"]
        violations = data["stages"]["scope_validation"]["violations"]
        assert any("out-of-scope" in v for v in violations)
        assert any("one test account" in v for v in violations)
        assert any("scanner" in v for v in violations)


def test_interrupted_then_resume_without_repeating_stages():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        # Simulate being stopped after stage 2 (kill / pause).
        data = run_pipeline("demo", _load("normal.json"), stop_after=2,
                            state_dir=td)
        assert data["status"] == "paused_after_stage_2"
        assert set(data["stages"]) == {"rules_extraction", "scope_validation"}

        # Resume in a fresh call (as after a process restart): stages 1-2
        # must NOT run again.
        data = run_pipeline("demo", None, state_dir=td)
        assert data["status"] == "complete"
        assert data["stage_runs"] == {
            "rules_extraction": 1, "scope_validation": 1,
            "technical_triage": 1, "report_drafting": 1}, data["stage_runs"]


def test_resume_completed_run_is_noop():
    with tempfile.TemporaryDirectory() as td:
        run_pipeline("done", _load("normal.json"), state_dir=Path(td))
        data = run_pipeline("done", None, state_dir=Path(td))
        assert data["status"] == "complete"
        assert all(v == 1 for v in data["stage_runs"].values())


if __name__ == "__main__":
    test_normal_completes_all_stages()
    test_out_of_scope_stops_at_stage2()
    test_interrupted_then_resume_without_repeating_stages()
    test_resume_completed_run_is_noop()
    print("all tests passed")
