# BountyGate Agent — Submission Kit

**Future AGI Hacks · Track 01: Best agent for a real job (Omega)**
Submission deadline: 7 January 2027, 23:59 IST (8 January 2027, 01:29 WIB)

## Submission summary (paste into the Spaces dashboard form)

BountyGate Agent does one real, interruptible job end to end: it turns a
bug-bounty program's rules and a researcher's finding notes into a
scope-checked, triaged, guard-screened report draft through four
checkpointed stages (Rules Extraction, Scope Validation, Technical Triage,
Report Drafting), refusing to draft anything out of scope or overclaiming
its evidence. It is stateful and resumable — kill it mid-job and `resume`
continues from the last checkpoint without repeating finished stages, as
proven by per-stage run counters in the checkpoint. Future AGI evaluates
the triage and report outputs and guards the final draft against secrets
and unsupported claims, with every step recorded in a trace.

## 60-second demo script

| Time | Show | Say |
|---|---|---|
| 0:00–0:10 | README top + `examples/normal.json` | "One real job: program rules plus finding notes in, a scope-checked report draft out. Four stages, checkpointed after each." |
| 0:10–0:25 | `python -m bountygate.cli run --input examples/normal.json --run-id demo --stop-after 2` | "Start the job and stop it mid-way — after stage 2. State is on disk: checkpoint plus trace." |
| 0:25–0:40 | `python -m bountygate.cli resume --run-id demo` | "Resume in a new process. It finishes stages 3–4 only — `stage_runs` proves every stage ran exactly once. No repeated work." |
| 0:40–0:50 | Point at the Future AGI evaluation/guard lines in the output and the trace file | "Future AGI evaluates the triage and report and guards the draft against secrets and unsupported claims; every step is traced." |
| 0:50–1:00 | `python -m bountygate.cli run --input examples/out_of_scope.json --run-id oos` | "And it knows when to stop: an excluded asset with rule violations is blocked at stage 2 — no report is drafted." |

Fallback if time is cut: run `python test_resume.py` — 4/4, covering
normal, out-of-scope, interrupted→resume, and resume-no-op.

## Round 1 mentoring pitch (9–10 January 2027)

1. **A real job, from real work.** This is not a toy workflow: scope and
   rules-of-engagement mistakes are the most common way legitimate
   bug-bounty research gets rejected, and the job is naturally long and
   interruptible. BountyGate automates exactly that error-prone part and
   refuses — visibly, with reasons — when a finding is out of scope or
   breaks program rules.
2. **Stateful by design, provably resumable.** Every stage writes an
   atomic JSON checkpoint plus a JSONL trace span; resume is a new process
   reading that state, and per-stage run counters prove finished work is
   never repeated. The same checkpoint core can host a second job type
   without redesign.
3. **Grounded output, not confident output.** Deterministic gates
   (scope, constraints, claim-vs-evidence numbers) run first; Future AGI
   evaluation and guard screening run on the triage and final report, and
   the agent labels its own fallback honestly when the SDK or hosted keys
   are absent. Next step with mentoring: hosted Turing groundedness
   evaluation on stages 3–4 and Observe cloud trace export.
