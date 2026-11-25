# D011-40 — Research rulings A/B/C (Oliver's standing order; parent brief 1 Nov 06:18 CET)
Read-only. No data, split, units or marker was changed; no rebuild, no GPU, no G2 rerun. src/pcad/* and pid 603016 untouched.
Analyses are non-authoritative counts only (Hub ~/c27_ops/d40_dry; scripts copied to audit/d040/; nice 19).

## A — F1–F5 accepted
F1–F5 (commit 0ad6be3, D011-39 §7) are accepted. Sonnet d039b (audit/consult/g2v5_sonnet_d039b_cc_20261101.*) said YES
conditional only on F1–F4, which are done; no further review is needed for them.

## B — §3.6 drop share per source (plan: >5 % for any source → common-formula exemption request to Oliver)
Two filters exist; both reported. Denominators stated; case counts are first-match deduplicated (one reason per case).
1. G2 run 13 product/row-level HOLD filter on the whole TRAIN side (forced TRAIN ∪ assigned TRAIN ∪ PILOT; trainside_filter.json):
   - DSLD: 1,843 / 208,301 trainside products dropped = 0.88 %
   - FDC: 105 / 446,082 = 0.02 %
   - open: 5 / 211 trainside families (drop_open_families) = 2.37 % (family level; row-level count not in the artifact)
2. Producer case-level filter (g2g3_train_hashes.apply_hold_filter, dry run at 9915a36) — TRAIN candidates exist for FDC only:
   - FDC all: 8,083 / 14,641 candidate cases dropped = 55.2 % (8,078 distinct rs). Reasons: rk 7,722, sh 358, ch 2, near_dup 1.
   - FDC attribute: 7,924 / 8,226 = 96.3 %; FDC transaction: 159 / 6,415 = 2.5 %.
   - Unique ≥3-item row keys (the §3.6 "rows") found in HOLD: attribute 747 / 2,784 = 26.8 %; transaction 0 / 6,277 = 0 %;
     FDC combined 747 / 9,061 = 8.2 %.
   - DSLD, open: 0 TRAIN candidate cases → share undefined (see C).
   - FDC families with ≥1 kept case: 824 of 1,153 with candidates (plan §3.6 TRAIN target ≥1,000 families).
**FDC is above 5 % (8.2 % row-level, 55.2 % case-level). Not exempted here: Oliver's call (§3.6).**
Cause of the attribute drop: the producer applies the ≥3-item row-content key (rk) to attribute rows; plan §3.3 keys DSLD/FDC
attribute rows on product identity, and rows like col=value triples are generic across families. This is stricter than the plan
(safe direction). Options for Oliver: (a) keep as is (FDC attribute TRAIN ~4 % survives); (b) exempt attribute surface from rk and
use product identity per §3.3 (G2 product filter already covers it); (c) a common-formula exemption list.

## C — Why TRAIN is FDC-only (root cause)
Not a filter/prep/rebuild bug and not a pilot subset. "P1" in RUNLOG is the units rebuild phase; units.jsonl is the full SM-3 bundle
(2,935 units = every eligible family: open 501, DSLD 335, FDC 2,099; RUNLOG l.119; rebuild l.271 same family set).
- src/sampler/build_bundle.py l.1: units only for eligible (unforced) and PILOT families. Forced TRAIN families get no unit.
- manifests/split_thresholds.json (SZ-6): TRAIN probability 0.0 for dsld and open; D010 SZ-3 note (decisions D010 l.68):
  "p_TRAIN(DSLD) = 0 among eligible families (DSLD TRAIN = forced families only)". Open likewise (open was the bottleneck).
- src/h1render/train_render.py l.290 builds train_ids = forced TRAIN ∪ assigned TRAIN, but l.334–343 iterates units.jsonl only;
  forced families without a unit are skipped with no counter. Same in src/g2/g2g3_train_hashes.py l.460, l.497–514.
Forced TRAIN families (split_families, union parquet record counts; audit/d040/forced_an.py):
| source | reason | families | records | ≥5 records |
|---|---|---|---|---|
| dsld+fdc | giant (one family; fdc 411,370 + dsld 205,534 records) | 1 | 616,904 | 1 |
| dsld | <5 records | 1,619 | 2,490 | 0 |
| dsld | FE-1 infeasible | 26 | 150 | 26 (FE-1 failed anyway) |
| dsld | D-15 touched | 1 | 25 | 1 |
| fdc | <5 records | 7,860 | 13,754 | 0 |
| fdc | FE-1 infeasible | 382 | 2,359 | 382 (FE-1 failed anyway) |
| open | FE-1 infeasible | 173 | 184 | 0 |
| open | w2 giant | 2 | 257 | 2 |
So almost every forced family cannot yield a case by construction. **The real gap is the giant family**: plan §3.3 l.413 and
D007 BC-1 / D008 S-5 pre-registered it as a TRAIN source sampled by primary brand (≤12 examples per brand, no brand >1 % of TRAIN;
22,548 brands, 9,728 with ≥5 records, 5,712 with ≥12; ~fdc 2/3, dsld 1/3). BC-1 was never implemented (no code in src besides
src/fam_analysis/brand_dist.py). That is the bug: the plan's DSLD TRAIN (and most FDC TRAIN) is missing, silently.
Open TRAIN: only the 2 w2-giant families could add rows; a real open TRAIN share needs a threshold change on eligible open,
which would shrink HOLD/TEST (400 open TEST) — Oliver's call, not proposed here. TEST strata (300 DSLD / 300 FDC / 400 open)
vs TRAIN today (FDC only) is a source/surface distribution shift H1 should not carry silently.

## G2 run 13 coverage
- Product/raw level: yes. trainside 11,503 includes the giant family and all forced TRAIN (det5 members_of/products,
  g2_det4 l.144–184); the drop_products above already apply to giant records.
- Prepped unit rows: only for families in units.jsonl. Brand units from the giant would be new prepped rows and, by D011-29,
  need their own binding (the marker binds the units.jsonl sha, which would stay unchanged if brand units go to a separate file).

## Recommended path (not run; needs the parent's/Oliver's go)
1. Implement BC-1: build_bundle mode `--train-giant-brands` → separate units_train.jsonl (one unit per primary brand with ≥5
   records, C27_PREP=det, BB-1 row cap) + UNITS_TRAIN_REBUILT_DET binding (sha, code sha, input shas). units.jsonl/HOLD untouched.
2. train_render + producer: read units_train; enforce ≤12/brand and ≤1 % TRAIN; count and STOP on any TRAIN family that is
   neither in a unit file nor in a declared no-unit reason (lt5 / FE-1 infeasible) — no more silent skip.
3. G2: scoped delta check (every record of units_train ∈ run-13 trainside products and ∉ drop_products; unit rows derive only
   from those products) — needs a decision that this satisfies D011-29 for TRAIN-only units; otherwise full det5 rerun.
4. Rerun producer dry run (gives real DSLD shares for §3.6), vault test, one Sonnet review.
Estimates (Hub CPU wall, from RUNLOG: bundle 08:46–09:18 ≈ 0.5 h for 2,935 units, rebuild 35 min, run 13 10:01→01:15 ≈ 15 h):
code + tests (Composer, reviewed) 3–5 h; brand-unit build 1–3 h; scoped G2 delta 0.5 h; producer + vault 1 h; review 1 h
→ ~7–11 h. With a full det5 rerun instead of the delta: +~15 h → ~22–26 h.
