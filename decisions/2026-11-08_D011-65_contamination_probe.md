# D011-65 — Contamination probe spec (2026-11-08 ~17:05 CET)

Authority: PLAN_FINAL_v4 L552–554; D011-61 (SAP-A work item; blocks TEST/G4b, not DEV generation); t145u full execution.
Spec + code: `audit/d050/qa/D011-65_contamination_probe_QA.md`, `d65_contam_probe.py`, `d65_contam_run.sh`.
Tests: `tests/d065/test_contam_probe.py` (31/31 pass, local, no GPU).

## Registered method
Row completion plus teacher-forced NLL of serialised rows under the **base** Qwen3.5-9B, vs a within-row value-shuffle control. One job on GPU2 only (≤1500 MiB gate), port 8134, vLLM always stopped. No TEST, no HF writes, no Hub restart, GPU0/1 untouched.

## Controls
UCI Adult and Mushroom raw CSVs on the Hub (`raw/open/tables/uci-00000002.csv`, `uci-00000073.csv`). They are **not** in `train_pilot_assigned` PILOT/TRAIN and not in `split_families.json` (D-31 said PILOT-only; they were not admitted). Used as external positive controls from files already on disk. No download.

## Flag rule
If both controls show a signal (gap > 0 or exact-rate > 0, n≥8), flag a group whose gap or exact-rate is at least the minimum of the two controls. Otherwise INCONCLUSIVE and flag nothing. Flagged sources stay in the primary analysis (exclusion sensitivity later).

## Review
Formal Sonnet review via `claude_consult.sh` before the GPU job (id `d065contam`).

## Review (continued, 2026-11-08 ~17:20 CET)
Sonnet `d065contam` / `d065contamb` / `d065contamc` / `d065contamd` each returned REVISE; blocking issues were applied (last: never walk PID 0/1 in `stopv`). Remaining notes are low/info. No Decider consult (implementation of a registered method, not an owner fork). GPU job not launched in the spec commit.
