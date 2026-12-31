"""Future AGI integration adapter.

Real integration path (per official docs, https://docs.futureagi.com/docs/sdk):
  pip install agent-learning-kit==0.3.8
  from fi.alk import evals
  result = evals.evaluate("contains", output="...", keyword="...")
Local checks need no API key. Hosted/Turing evaluations need FI_API_KEY and
FI_SECRET_KEY.

Honesty contract:
- If the SDK is importable, evaluations run through Future AGI locally and
  results are labelled mode="futureagi-local-eval".
- If it is not importable, a small deterministic local check runs instead and
  results are labelled mode="local-fallback (Future AGI SDK not installed)".
  The fallback is never presented as a Future AGI result.
- Cloud/Observe export is NOT claimed unless FI_API_KEY/FI_SECRET_KEY are set
  AND a hosted call succeeds; this adapter does not silently fake it.
"""
from __future__ import annotations

import os
import re


def _sdk():
    try:
        from fi.alk import evals  # type: ignore
        return evals
    except Exception:
        return None


def mode() -> str:
    if _sdk() is not None:
        if os.environ.get("FI_API_KEY") and os.environ.get("FI_SECRET_KEY"):
            return "futureagi-local-eval (cloud keys present, hosted eval not invoked by default)"
        return "futureagi-local-eval (no cloud keys; local checks need none)"
    return "local-fallback (Future AGI SDK not installed)"


def evaluate_contains(output: str, keyword: str) -> dict:
    evals = _sdk()
    if evals is not None:
        try:
            r = evals.evaluate("contains", output=output, keyword=keyword)
            return {"check": "contains", "keyword": keyword,
                    "passed": bool(getattr(r, "passed", False)),
                    "score": getattr(r, "score", None), "mode": mode()}
        except Exception as exc:  # SDK present but call failed: say so
            return {"check": "contains", "keyword": keyword,
                    "passed": keyword.lower() in output.lower(),
                    "score": None,
                    "mode": f"local-fallback (Future AGI call failed: {type(exc).__name__})"}
    return {"check": "contains", "keyword": keyword,
            "passed": keyword.lower() in output.lower(), "score": None,
            "mode": mode()}


def evaluate_contains_none(output: str, banned: list[str]) -> dict:
    """Guard check: none of the banned strings may appear."""
    evals = _sdk()
    hits = [b for b in banned if b.lower() in output.lower()]
    if evals is not None:
        # Try the SDK's contains_none metric if this version provides it;
        # fall back to per-keyword contains checks through the SDK.
        try:
            r = evals.evaluate("contains_none", output=output, keywords=banned)
            return {"check": "contains_none", "banned": banned,
                    "passed": bool(getattr(r, "passed", not hits)),
                    "hits": hits, "mode": mode()}
        except Exception:
            pass
        results = [evaluate_contains(output, b) for b in banned]
        return {"check": "contains_none(via contains)", "banned": banned,
                "passed": not any(r["passed"] for r in results),
                "hits": hits, "mode": mode()}
    return {"check": "contains_none", "banned": banned,
            "passed": not hits, "hits": hits, "mode": mode()}


_SECRET_PATTERNS = [
    (r"sk-[A-Za-z0-9]{16,}", "possible API key"),
    (r"AKIA[0-9A-Z]{16}", "possible AWS key"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key block"),
    (r"\b\d{3}-\d{2}-\d{4}\b", "possible SSN"),
]


def guard_scan(text: str) -> dict:
    """Block output containing secrets / sensitive identifiers."""
    findings = []
    for pat, label in _SECRET_PATTERNS:
        if re.search(pat, text):
            findings.append(label)
    banned = ["password is", "seed phrase is", "private key is"]
    eval_result = evaluate_contains_none(text, banned)
    if not eval_result["passed"]:
        findings.append(f"banned phrases present: {eval_result['hits']}")
    return {"passed": not findings, "findings": findings,
            "evaluation": eval_result, "mode": mode()}
