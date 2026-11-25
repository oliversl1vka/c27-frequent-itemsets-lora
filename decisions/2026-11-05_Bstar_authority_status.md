# B* authority status — 2026-11-05 ~20:16 CET (Europe/Prague)

## Authoritative plan text (quoted)

PLAN_FINAL_v4.md **L343–345** (SAP mechanics):
> SAP-A is frozen at **G4a**. **Star DEV outputs are not scored before G4a**, so B* can never be chosen with star results in view [O5-r2]. SAP-A contains:
> - B* (computed from P1 by the **plateau rule**, with tolerance **max(1 SE, 2 pp)**, capped at **131,072**);

PLAN_FINAL_v4.md **L1077** (schedule):
> t=3.0 | … | **B* from P1**; SAP-A dry run | R0-s1 starts | P1 completes | **H1-solve**; **G4a** | SAP-A

PLAN_FINAL_v4.md **L742** (D-33):
> … projects the typical case from measured c(L), B* and the cap-hit rate … **It never uses any arm's accuracy.**

PLAN_FINAL_v4.md **L269** (primary correctness endpoint for H1):
> **Q1 / H1:** **exact-all** of the base reasoning model at 128k vs 8k thinking tokens, plus the full curve…

## What is NOT authority
- Heuristic 32768 (parse_ok/natural_finish/cap_hit) is NOT the plateau rule and is NOT locked.
- Choosing 16384 for max exact_set uses accuracy; plan never authorises that for B*.

## Missing prerequisites to lock B*
1. **Executable plateau-rule definition** — plan names the rule + tolerance max(1 SE, 2 pp) but does not specify metric/SE estimator/walk direction. No sha-pinned script in src/, audit/d050/, hub/. Inventing one needs the once-only Sonnet 5.5 high consult.
2. **SAP-A freeze at G4a** — B* is SAP-A content frozen at G4a (Oliver ~3 h). No SAP-A artifact; do not forge marker.
3. **P1 binding** — baseline is D011-50§14 DEV eval (193x3=579), not plan table P1 300x2 to 131k. Acceptance as P1 input needs explicit ruling/SAP-A text.

## Decision (simplest/safest)
- **B* remains UNLOCKED.** Do not apply 32768 or 16384.
- No evaluation launch claiming at B* until plateau rule specified (consult if needed) and SAP-A/G4a freezes it.
- D-33 keep-trimmed-star unchanged.
