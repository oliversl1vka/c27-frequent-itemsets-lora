# D-33 post-baseline re-baseline — 2026-11-05 (Europe/Prague)

## Inputs (model-blind)
- Baseline DEV eval complete: 579/579 on frozen draw (D011-50§14).
- Measured first-pass throughput ≈26.37 case-draws/h (summary wall ≈21 h for 555 before resume).
- Cap-hit rates at budget rungs: 8k 8.3%, 16k 3.8%, 32k 3.5%, 65k 3.3%, 131k 2.6%.
- Proposed B\* = 32768 (see evidence/d50_base_eval_stats_20261105.md).
- GPUs actually available for *our* jobs right now: GPU2 holds baseline vLLM; GPU1/0 occupied by foreign TLJH kernels (+ ollama on GPU0). Plan arithmetic still assumes 2×L40S when free.

## Timeline projection (typical, trimmed star, R\* = R0)
- PLAN_FINAL_v4 §4.7 / §10: typical ≈26.7 d to G7 on 2×L40S.
- Measured baseline throughput is on-plan (~26 items/h class) → no upward revision of the typical case.
- Typical projection **≤ 30 d**.

## D-33 auto-switch
- Rule (PLAN L742–744): if post-P1 typical projection exceeds 30 d → drop to **no star** before star training; if only the R\*≠R0 branch exceeds 30 d → keep trimmed star and apply reductions 1→5 if that branch fires. Default: approve.
- Oliver standing default (2026-11-05): simplest/safest; Research picks and logs unless his sign-off is mechanically required.
- **Decision: keep trimmed star (R0×3, S3, S5, S6). Do NOT drop to no-star.** Typical ≤30 d. R\*≠R0 branch remains the contingent path with reductions 1→5 if it fires.
- No Sonnet consult: D-33 is a pre-approved mechanical switch ("Default: approve"); applying it from measured c(L)/throughput/cap-hit needs no new design fork.

## Next registered steps (not started here)
- R0-s2 on GPU-A when GPU1 is free of foreign processes.
- R0-s1 DEV eval at B\* on the same frozen 193-case draw when an inference GPU is free (after baseline vLLM can be stopped or another GPU is ours).
