# D011-55 — P1 complete (392/392); CANDIDATE B* = 32768 (NOT frozen) — 2026-11-08 00:55 CET
## Repair outcome (D011-54)
Resume1 (pid 185884) ran only the 6 missing; all 6 succeeded on first attempt (17:50:57–19:28:11 CET), 0 REQ_ERROR lines, SUMMARY n_items 392 n_ok 392. Original failure cause remains unknown (errors were discarded by the base_eval bug; not reproduced). No second resume needed.
Verification (audit/d050/p1repair/diag3.out): 392/392 expected files, 0 unexpected/tmp, 0 case/draw mismatches, all 5 budgets in every file; 386 pre-resume files present and unmodified after 17:28; cases file hash equals launch-time cases.sha256.
Box watcher hung after its first poll (17:30) and never reported; killed 00:5x. Completion detected only on this manual check.
## Candidate B* (audit/d050/p1bstar/d55.out; Hub P1_CANDIDATE_BSTAR.json)
Registered §14 scorer logic + committed plateau_bstar.py (1276c49; Hub copy hash-identical). Aggregates only.
- Primary, 196 cases, equal weight: exact-all 8k .625 / 16k .679 / 32k .724 / 64k .673 / 128k .694 → **32768** (8k→16k +5.4pp > tol 2.8; 16k→32k +4.6 > 2.3; 32k→64k −5.1, →128k −3.1 within tol).
- Sensitivity excl. 33 cases identical to §14: 163 cases → **32768** (agrees).
- Infra-invalid rungs: none (0 final failures).
- NOT DONE: per-source secondary (P1 case file lacks a source field; needs a join via family records), process-stat secondary.
- Disclosure: §14 exact-set had been seen (peak 16k); rule stated in advance it may pick 16k or 32k.
Status: CANDIDATE only. Freezing requires independent re-implementation (L807, different model family) + formal review + Oliver's personal G4a. FT eval HELD.
