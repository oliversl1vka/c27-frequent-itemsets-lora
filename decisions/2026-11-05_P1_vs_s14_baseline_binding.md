# P1 vs D011-50 §14 baseline binding — audit (2026-11-05 ~20:45 CET)

Status: **UNSIGNED / UNRESOLVED**. B* remains **UNLOCKED**. Fine-tuned eval **HELD**.
This record is an audit + proposed reconciliation. It does **not** amend the plan, lock B*, or write G4a/SAP-A.

## Sources read
1. `plan/PLAN_FINAL_v4.md` L633 (budget: "P1: base on DEV 300 × 2 to 131k"); L343–345 (SAP-A at **G4a** contains B* from P1 by plateau rule, tol **max(1 SE, 2 pp)**, cap 131072; star DEV unscored before G4a); L1076–1077 (schedule: P1 on DEV 300×2; B* from P1; **G4a** freezes SAP-A); L742 (D-33 never uses arm accuracy).
2. `decisions/2026-11-04_D011-50_post_marker_h1render_train.md` **§14** (full): authorizes one-shot untrained-base DEV draw under Oliver standing order + Sonnet `d050devdraw` revise→applied. Ledger purpose **`base_eval_dev`** / `D011-50§14`. Draws: **3 per case** (plan §4.2). Budget check: case-draw count "reported after the draw, **against P1's 600**". Source quotas = DEV supply (deviation from TEST-mirror stated openly). Does **not** say the draw *is* plan-table P1, does **not** rename ledger to P1, does **not** authorize B* lock.
3. Prior consult `d050devdraw` (2026-11-04): covers draw procedure only — not P1-for-B* binding or plateau algorithm.
4. `decisions/2026-11-05_Bstar_authority_status.md`: B* UNLOCKED; no executable plateau; no SAP-A.
5. Sonnet consult **`d050p1bstar`** (2026-11-05 20:21 CET, burned once; `audit/consult/d050_p1bstar_sonnet_20261105.{md,json}`): verdict **revise**. **Advice only** — not Oliver signature; not new plan authority. Parent verified: do not adopt Sonnet's "stricter = min tolerance" or other extra constraints as user orders; plan text keeps **max(1 SE, 2 pp)**.

## Finding A — does §14 lawfully substitute plan P1?
**No.** §14 authorizes a **descriptive untrained-base DEV baseline** (`base_eval_dev`), complete at 193 cases × 3 draws = 579 case-draws, with an explicit **budget check against** P1's 600 — i.e. it treats P1's 600 as the reference figure, not as something already satisfied by relabeling. Deviations from the plan budget line (n 193 vs 300; draws 3 vs schedule "× 2"; DEV-supply quotas vs TEST-mirror) are stated as draw design under §14, not as a P1 amendment.

**Completed descriptive baseline ≠ registered plan P1 for B*.** Broad campaign autonomy / standing order for the draw does **not** retrospectively pre-register this run as plan-table P1 or freeze B*.

No other existing decision found that expressly substitutes §14 for P1. Hub `evidence/p1` is the units rebuild audit (D011-30 family), not pilot P1.

## Finding B — plateau / SAP-A artifacts
- Plan names "plateau rule" + tolerance + cap; **no** executable metric / SE / walk / aggregation script located under `src/`, `hub/`, `audit/d050/`.
- **No** SAP-A draft artifact with B* field; G4a not done.
- Heuristic 32768 (process-stat) and exact_set peak 16k are **not** applied.

## Finding C — contamination disclosure (Research-authored, unsigned)
Already viewed on this frozen draw: exact_set-by-rung (peaks at 16k) and process aggregates (parse_ok / natural_finish / cap_hit) used for D-33 keep-trimmed-star only. **No B* was chosen from either.** Any future plateau rule must be precommitted without fitting those curves.

## Proposed reconciliation (UNSIGNED — fields UNSET)
| Field | Value |
|---|---|
| `base_eval_dev` status | descriptive baseline complete under §14 |
| plan P1 status | **OWED / not satisfied** unless Oliver signs an explicit substitute amendment listing deviations + contamination |
| B* | **UNSET** |
| SAP-A / G4a | **not written**; marker empty |
| plateau rule | **not specified**; draft options may be prepared later; not executed on real rung data in this chunk |
| tolerance (plan) | remains **max(1 SE, 2 pp)** — unchanged |

## Authority split
- **(a) Already authorized deterministic:** leave R0-s3 running; leave foreign GPU users alone; keep holds; FF-push audit; do not score star DEV for B*; do not launch FT eval.
- **(b) Reversible prep (later, not this chunk):** draft unsigned plateau-option doc / SAP-A template with B*=UNSET; Composer CLI only if separately asked.
- **(c) Oliver-only:** P1 substitute-or-keep-owed decision; plateau field choices; G4a / SAP-A freeze including B*; any first run of a frozen rule on real data. **No agent forgery of markers.**

## Shortest Oliver question (deliver later; do not self-answer)
> For C27 B*/G4a: (1) Treat completed §14 `base_eval_dev` (193×3=579, DEV-supply quotas; scores already seen) as a substitute for plan P1 (300×2), listing those deviations, **or** keep plan P1 owed? (2) When you are ready, freeze SAP-A at G4a with a precommitted plateau rule (plan tol max(1 SE, 2 pp), cap 131072) — B* stays UNSET until you sign. Reply with substitute / keep-owed and any plateau field picks; do not ask Research to invent a new draw or pick B* from exact_set.

## Holds preserved
B* unlocked; FT eval held; no new DEV draw; no split/budget rule made effective by Research; no Hub start/stop; one fine-tune; ≥25% RAM; no restricted rows.
