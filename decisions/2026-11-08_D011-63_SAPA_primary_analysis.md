# D011-63 — SAP-A primary analysis code (2026-11-08 ~15:49 CET)
Authority: PLAN_FINAL_v4 L296–348; PLAN_FINAL interpretation matrix (v4 L76); D011-61 (score star DEV only with reviewed analysis code). B* = 32768 frozen.

## Delivered
- QA spec: `audit/d050/qa/D011-63_SAPA_primary_analysis_QA.md`
- Code: `src/sapa/primary_analysis.py` (exact-all, sign-flip B=100000 p=(b+1)/(B+1) seed 0, Holm α=0.05, cluster bootstrap, H1/H2)
- `src/sapa/cell_weights.py` (sampler.targets() parity; collapse n<20 including 0; unplanned cells raise)
- `src/sapa/floor_ceiling.py` (floor <5% every DEV budget; ceiling >85% at B*; token-efficiency 90% CI)
- `src/sapa/null_simulation.py` (n=1000, 3 draws, heterogeneous p_i; Wilson CIs)
- Hub extract/analyze: `audit/d050/sapa/dev_dryrun.py` (TEST path guard; case_id digest; --draw-index for adapter pairing)
- Tests: 34 passed

## Review
Formal Sonnet 5.5 via `claude_consult.sh` (not Haiku). d063sapa: no verdict. d063sapab/c/d: revise (applied). d063sapae: **CLEAR** (low/info notes; length-binding and shared refuse tokens applied after CLEAR). Consults under `audit/consult/d063_sapa_sonnet_*`.

## Floor/ceiling (P1 published equal-weight rates)
midrange. H2 remains the standard one-sided test. Token-efficiency not run until FT curves exist.

## Not done in this decision
Hub DEV dry-run numbers and R0 scores (lawful next step). No TEST access. No second fine-tune.
