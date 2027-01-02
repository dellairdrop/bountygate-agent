# BountyGate Agent

**Future AGI Hacks — Track 01: Best agent for a real job (Omega)**

## Overview & problem statement

A stateful, resumable agent that does one real job end to end: turning a
bug-bounty program's rules plus a researcher's finding notes into a
scope-checked, triaged, guard-screened report draft. It can be stopped
mid-job (pause or process kill) and resumed without repeating finished work.

Bug-bounty research is a long, interruptible job. Every program has its own
scope, exclusions and rules of engagement (one test account, no automated
scanners, own data only, …), and a single scope or rule mistake wastes the
researcher's and the triager's time — or gets a valid finding rejected.
BountyGate does the unglamorous, error-prone part of that job reliably:
**Rules Extraction → Scope Validation → Technical Triage → Report Drafting**,
refusing to draft anything that is out of scope or overclaims its evidence.

## Stateful architecture & pause/resume (Omega)

The job runs as 4 stages, checkpointed after every stage:

| Stage | What it does |
|---|---|
| 1. Rules Extraction | Parses program policy text into in-scope assets, out-of-scope assets, rules of engagement (one-account, no-scanner, own-accounts, no-DoS constraints) and mentioned rewards. |
| 2. Scope Validation | Checks the finding's asset against scope and the extracted constraints (accounts used, scanner use, other users' data). Out-of-scope ⇒ pipeline stops here, no report is drafted. |
| 3. Technical Triage | Estimates severity from the finding text, flags severity overclaim, and flags numbers asserted in the description that do not appear in the evidence (unsupported-claim check). Evaluated with Future AGI. |
| 4. Report Drafting | Produces a clean Markdown report (summary, steps, evidence, impact, remediation) only if stages 2–3 pass, then guard-screens it for secrets/sensitive phrases before marking it releasable. |

State is a JSON checkpoint per run (`.bountygate_state/<run-id>.json`,
written atomically) plus a JSONL trace (`.bountygate_state/<run-id>.trace.jsonl`)
with one span per step: stage, event, decision detail. `stage_runs` counts in
the checkpoint prove resume does not re-run completed stages.

No hard-coded answers: all decisions derive from the policy text and finding
supplied at runtime. Example inputs are generic, sanitised demo data.

## Future AGI integration

Per the official docs (https://docs.futureagi.com/docs/sdk), the Python
evaluation SDK is `agent-learning-kit==0.3.8`; local checks need no API key:

```python
from fi.alk import evals
result = evals.evaluate("contains", output="...", keyword="...")
```

BountyGate uses it in `bountygate/futureagi_adapter.py`:

- **Evaluate** — stage 3 triage output and stage 4 report are scored with
  `evals.evaluate("contains", ...)`; the guard uses `contains_none`
  (falling back to per-keyword `contains` if that metric is unavailable).
- **Observe** — every step appends a trace span (JSONL) recording stage,
  event, decision detail and the active Future AGI mode.
- **Guard** — the final report is blocked from release if it contains
  secret-shaped strings (API keys, private-key blocks, SSNs) or banned
  phrases, via the evaluation above plus deterministic patterns.

**Honest fallback:** if the SDK is not installed, the same checks run
deterministically and every result is labelled
`local-fallback (Future AGI SDK not installed)` — never presented as a
Future AGI result. Hosted/Turing evaluations and Observe cloud export need
`FI_API_KEY` + `FI_SECRET_KEY` (see `.env.example`); they are not claimed
unless keys are configured and a hosted call succeeds.

## Quickstart (reproducible from a clean clone)

Requires Python 3.10+. The core agent is standard-library only; the Future
AGI SDK is optional but recommended (local evaluation checks need no keys).

```bash
git clone <this-repo> && cd bountygate-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt   # adds the Future AGI evaluation SDK
cp .env.example .env              # optional; fill FI_API_KEY/FI_SECRET_KEY for hosted evals
python test_resume.py             # 4/4 tests, see Verification results
```

## Demo: normal run

```bash
python -m bountygate.cli run --input examples/normal.json --run-id demo
```

Expected: `status: complete`, all four stages run once, report draft printed.

## Demo: stop & resume (the Omega test)

```bash
# Start, pause after stage 2 (or kill the process mid-run — same checkpoint)
python -m bountygate.cli run --input examples/normal.json --run-id demo --stop-after 2
# -> status: paused_after_stage_2

# Resume later, in a new process: stages 1-2 are NOT repeated
python -m bountygate.cli resume --run-id demo
# -> status: complete
# -> stage_runs: {"rules_extraction": 1, "scope_validation": 1,
#                 "technical_triage": 1, "report_drafting": 1}

python -m bountygate.cli status --run-id demo
```

## Demo: out-of-scope is blocked at stage 2

```bash
python -m bountygate.cli run --input examples/out_of_scope.json --run-id oos
# -> status: blocked_out_of_scope (excluded asset + 2 accounts + scanner)
```

## Tests

```bash
python test_resume.py            # or: python -m pytest test_resume.py -q
```

Covers: normal completion, out-of-scope stop at stage 2, interrupted →
resume without repeating stages, resume of a completed run is a no-op.

## Verification results

Verified locally before submission — **4/4 tests pass**, both with the
Future AGI SDK installed (mode `futureagi-local-eval`) and on a bare
standard-library Python (mode `local-fallback`, explicitly labelled):

| # | Scenario | Result |
|---|---|---|
| 1 | Normal run, in-scope finding | Completes all 4 stages, report draft produced |
| 2 | Out-of-scope finding (excluded asset + 2 accounts + scanner) | Blocked at stage 2, three rule violations reported, no report drafted |
| 3 | Interrupted after stage 2, then `resume` in a new process | Completes; `stage_runs` shows each stage ran exactly once — finished work is not repeated |
| 4 | `resume` on an already-completed run | No-op, state unchanged |

The Future AGI SDK itself was verified directly: `contains` and
`contains_none` evaluations return `EvalResult(passed=True, score=1.0)`
locally without API keys. Hosted/Turing evaluations and Observe cloud
export require `FI_API_KEY` + `FI_SECRET_KEY` and are not claimed here.

### Measured eval set (15 cases, no API key)

`evals/cases.json` + `evals/run_evals.py` run 15 generic/sanitised cases
locally — normal and wildcard scope, excluded/unlisted/lookalike assets,
one-account/scanner/other-users'-data rule violations, severity overclaim,
unsupported numeric claim, missing evidence, secret and banned-phrase
guard blocks, pause→resume→no-op, and corrupt-checkpoint fail-closed.
The runner strips `FI_API_KEY`/`FI_SECRET_KEY` from its environment, so
the run cannot silently become a hosted evaluation.

```bash
.venv/bin/python evals/run_evals.py   # Future AGI local checks
python3 evals/run_evals.py            # labelled deterministic fallback
```

First run scored **13/15** and caught two real scope bugs: wildcard
entries (`*.example.com`) lost their `*` during policy parsing, and a
substring asset match let the lookalike host
`api.example.com.evil.example` pass scope validation. Both were fixed in
`bountygate/agent.py`; the final run scores **15/15** in both
`futureagi-local-eval` mode and the labelled `local-fallback` mode, and
`test_resume.py` still passes 4/4. Full table: `evals/RESULTS.md`;
machine-readable output: `evals/results.json`.

## Input format

```json
{
  "program_name": "Example Program",
  "policy_text": "In scope:\n- api.example.com\n\nOut of scope:\n- blog.example.com\n\nRules of engagement:\n- One test account per researcher.\n- No automated scanner.",
  "finding": {
    "title": "...", "asset": "api.example.com", "type": "broken access control",
    "description": "...", "evidence": "...", "steps": "1. ...",
    "impact": "...", "remediation": "...", "severity_claim": "high",
    "accounts_used": 1, "tools_used": ["manual browser testing"],
    "touched_other_users_data": false
  }
}
```

`policy_file` may be used instead of `policy_text`.

## Safety / fair play

- The agent never submits anything; it drafts. The researcher verifies
  every claim against their own evidence before sending, and AI assistance
  is disclosed in the draft footer.
- It refuses to draft reports for out-of-scope assets or rule violations
  (extra accounts, prohibited scanners, other users' data).
- No real program data, credentials, or embargoed findings are included in
  this repository; examples are generic.

## Round 1 mentoring notes (16–17 Jan 2027)

- Problem: bug-bounty research is a long, interruptible job; scope/rule
  mistakes waste researcher and triager time and can violate program rules.
- Approach: deterministic stage gates (scope, constraints, claim-vs-evidence)
  + Future AGI evaluation/guard on the outputs that matter + checkpointed
  state so the job survives interruption.
- Next: hosted Turing groundedness evaluation on stage 3/4 with API keys,
  Observe cloud trace export, richer policy parsing (reward tiers per
  severity), and a second real job type reusing the same checkpoint core.
