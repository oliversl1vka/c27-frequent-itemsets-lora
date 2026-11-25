# G2 gate checklist (created 2026-10-29 under D011-26)
Before G2 can be called PASS (G2_CONSENSUS_PASS is written by a human only):
- [ ] det5 and verify4 clean on one run with the current code (all STOP_* and VERIFY_* 0), runner-written provisional marker.
- [ ] det5 determinism re-run: hold_keys.bin, hold_tabs.bin, keyhash_det.jsonl byte-identical (D011-25).
- [ ] HOLD reader failures resolved per D011-26 (tolerant csv mode; exemptions only with no-table proof; tamper fails closed).
- [ ] H5-1 closed: row-count check for every HOLD record class, or a documented reviewed reason per class.
- [ ] verify4 row-count check independent of det5 (different code path, no shared helper).
- [ ] x-canary on the final keys; canary-verify (vault) run.
- [ ] Sonnet consult and Opus consult agree.

Preconditions for any training or render (not part of G2 itself):
- [ ] P1 (D011-26): frozen units.jsonl and h1render rebuilt with the fixed prep step (g2_prep_det.prep_table_det) before any training or render.
