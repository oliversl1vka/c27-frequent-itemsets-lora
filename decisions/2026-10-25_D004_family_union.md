# D004 — family partition choice after two independent implementations (2026-10-25)
Decided by Research under Oliver's 2026-10-25 standing order. Evidence: evidence/families/*.json (aggregates only).

DSLD+FDC (670,238 records, both impls same record set):
- dsld_fdc_a: 17,609 families, largest 506,513 (75.6%), 7 giant. dsld_fdc_v: 12,338 families, 1 giant of 616,884 (92.0%).
- v's partition is a near-coarsening of a: 99.99% of a's same-family pairs are also same-family in v; ARI 0.39.
- Union partition (same family if either impl says so): 12,323 families, largest 616,904 (92.04%).
- Cause: brand-key chaining (a: E_BRAND alone gives a 52.9% component; v narrowest reading still 86-90% per source in the giant).
OPEN (OpenML+UCI): open_l 305 records / open_b 560 (different acquisition sets; 250 common). On common records open_b keeps 99.2% of open_l's same-family pairs; union 136 families, largest 39.

Decisions:
- FAM-4: the leakage partition is the UNION of the two implementations per source group (conservative: over-merging cannot leak, it only shrinks the eval pool). Giant components go TRAIN-only per FAMILY_BUILD_SPEC_v0. DSLD/FDC eval-eligible pool = 53,334 records outside the giant (union). This is enough for multi-row eval tables at support 3; to be confirmed when tables are built.
- FAM-5: the brand-edge rule is NOT loosened by Research. Any narrowing of E_BRAND would reduce merges and raise leakage risk; it needs Oliver's decision (spec v1) and a re-run of both impls.
- FAM-6: giant rule for small open pools: open_l applies 1% per source (=> 143/305 records giant); open_b applies 1% pooled (76/560). Union + pooled rule is used; flagged for spec v1.
- Split assignment (assign-split) is still gated on Oliver (GATE-0). No split, sampler or real-data training has been run.
