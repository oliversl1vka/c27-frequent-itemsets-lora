# D011-29: units/G2 ordering, TRAIN-render build, run gates (2026-10-30 12:07 CET)

Decided by Research under Oliver's standing order (relayed 12:07 CET). Logged by the executor.

1. **Units/G2 ordering.** units.jsonl is rebuilt with prep_table_det BEFORE run 13, so G2 keys exactly the units that are trained on (one G2 run, not two). The rebuild runs on Hub CPU only while host RAM stays above the 25% free rule during the prescan; otherwise it waits for det5 to finish. Before use, verify that the rebuild changes only the prep step (readers and raw inputs unchanged), so the s27c prescan coverage result still applies; if readers or raw inputs differ, extend the prescan to them before run 13. The rebuild is G2's own input, not training data, so it is allowed now. Run 13 is bound to the rebuilt units sha256.
2. **TRAIN-render.** Spec written from the plan render rules (§8 render TRAIN only after H1RENDER_GATE_PASS; data manifest bound to data sha and gate-PASS sha; 100% gold round-trip; no support-1 and no one-row training; budgets 8k to ~216k), built with Composer 2.5, reviewed and tested. Code and tests only until the gate passes.
3. **Running.** GPU baseline eval and training stay closed until G2 consensus (Sonnet re-review AND the Opus final pass via claude_opus_final.sh, both agreeing; G2_CONSENSUS_PASS itself stays human-written) and H1-render PASS. After that, without asking: H1-render, then TRAIN render, then the baseline eval on the second GPU in parallel with the first fine-tune. Never use a GPU another user is on.

Executed by Research under Oliver's standing order.

## Amendment (D011-37, 2026-11-01)
Item 3 is amended: G2_CONSENSUS_PASS is hub-side consensus only and alone authorises no GPU, training, baseline eval,
materialise-test or TEST mode. Those require plan-G2 PASS (vault g2g3-test pass + CI-signed G2 receipt) plus H1-render PASS.
Full text: decisions/2026-11-01_D011-37_opus_final2_d011_29_amendment.md §2.
