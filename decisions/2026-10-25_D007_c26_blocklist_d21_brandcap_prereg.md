# D007 — C26 blocklist matching, adjudications, D-21, per-brand cap (PRE-REGISTERED)

Written 2026-10-25 ~02:45 Europe/Prague **before** any C26-vs-C27 match outcome, any widening-source outcome or any split outcome was
computed. Decided by Research under Oliver's 2026-10-25 standing order ("dont ask me just start the research end2en"; "do
everything yourself, you are logged as me so you dont need any of my approvals"), per the parent's 02:21 instruction (steps 2–6).
Owner-only GitHub steps are **executed by Research under Oliver's standing order** through Oliver's Mac `gh` (scopes checked:
gist, read:org, repo, workflow).

## Executed steps logged here
| Id | Step | Evidence |
|---|---|---|
| X-1 | Step 2: `hub-status-check.yml` added to c27-ctl-oliver/c27-ctl main (0947c8e), dispatched; run 40146433874: `/hub/api/user` **200**, scopes_has_servers **True**, server_ready **True**, single-user `/api/status` **403** (expected for a hub-scoped token). HUB_API_TOKEN **verified**. a66/a84 revocation left to the parent. | ctl run 40146433874 log (codes only) |
| X-2 | Step 3: `c26-blocklist.yml` + `blocklist/{sig,build_blocklist,scan_dsld_ids}.py` added to c27-ctl main (6a63a04 → eaefdcf → cd23d70). The only job that reads the C26 repo; outputs hashes + aggregate counts only, artifact retention 1 day, GitHub-owned actions only. Hub-side twin run of the same scripts over the Hub C26 copies (`~/training`, `~/frequent_itemsets`, `~/C26-A09-R2-dispatch-link`), output under `~/c27_data/c26bl/` (hashes + counts only). | ctl runs 40146720665, 40146984988, 40147119077 |

## MC — C26 blocklist matching rule (pre-registered)
- **Tokens.** For every table, T = hashes of informative normalised cell values ∪ informative normalised header tokens (`src/c26/sig.py`:
  lower-case, whitespace-collapsed; drops values shorter than 3 chars, 1–2 digit numbers and a fixed stop list of generic values).
- **C26 side.** All tables from the repo artifact and the Hub artifact (union, deduplicated by canonical sha). A C26 table is
  *matchable* if |T26| ≥ 8.
- **C27 side.** Every open record in the union open pool (all 615, including PILOT-only), read from its acquired table (≤200k rows).
- **Near-copy candidate** if any of:
  (a) equal canonical sha;
  (b) |T26| ≥ 8 and |T26 ∩ T27| / |T26| ≥ 0.50 (C26 table largely contained in the C27 table — catches extracts/projections);
  (c) |T27| ≥ 8, |T26 ∩ T27| ≥ 8 and |T26 ∩ T27| / |T27| ≥ 0.50 (C27 table largely contained in a C26 table);
  (d) named near-copy rulings: **carInsurance (`carInsurance_train`) is excluded** per the parent's near-copy ruling, along with any
      C27 record whose name matches `car.?insurance`; the same-upstream rule (§3.2) stays as applied in D006 C26-1.
- **Unreadable.** A C27 open record whose acquired table cannot be read is excluded with its family (fail closed).
- **Action.** Every candidate is excluded **together with its entire union family**, from every split (conservative; "exclude every
  near-copy candidate"). No manual un-flagging. Counts and the excluded C27 record ids (our own public metadata) are recorded;
  nothing from the C26 side except table-index hashes.
- **DSLD (D-15, ids only).** A DSLD label is *touched* if its id hash appears in the C26 id scan (`scan_dsld_ids.py`: `dsld…<id>`
  context, `label_id` keys, `/label/<id>` URLs, DSLD/label-id integer columns). Touched labels and every DSLD/FDC record with an
  identical ≥3-item formula are purged from all C27 splits. If >5 % of DSLD would be purged, D-15 says DSLD becomes TRAIN-only;
  Research will apply that (fail closed) and report it. Content matching is **not** used for DSLD/FDC records (plan §3.2: a one-row
  projection matches thousands); a content containment figure is reported as a diagnostic only.

## AJ — adjudications (step 5, all conservative)
- AJ-1: the 33 publisher-CC-BY vs OpenML-CC0 conflicts stay **excluded** (already excluded in D006 L4-1).
- AJ-2: the 4 IPUMS-origin rows are **excluded**: `openml:378`, `openml:381`, `openml:382`, `uci:127` (identified from the
  classifier-2 reasons in manifests/licence_audit_second_classification.json), with their union families.
- AJ-3: all 194 person-level exclusions are **kept** (D006 PL-1).

## D21 — open-pool shortfall (step 4), decided by Research
- D21-1 **Widen first, inside the frozen wave-1 sources.** §3.4(6) fixes the TEST open stratum to **OpenML + UCI only** and the
  wave-1 source list is frozen, so widening means more OpenML/UCI datasets that are clearly licensed real tabular data
  (CC0 / CC-BY / public domain, confirmed on the publisher page), not new source types. Wave-2 sources (data.gov, data.europa.eu)
  are **not** added to TEST (that would break §3.4(6)). Every added record goes through the same pipeline: licence policy §3.1,
  the same two-classifier audit (L4 procedure), this blocklist (MC), the person-level screen (PL-1 rules), and the union family
  build. Target: ≥ 400 TEST-usable open families (parent's §3.6 TEST need). The brand rule is **not** narrowed.
- D21-2 **Time box.** About one working day from this decision. If the target is not met by then, fall back (D21-3).
- D21-3 **Fallback — rebalance TEST toward FDC with a share cap.** The plan's largest per-source TEST share is 40 % (the open quota
  in 300/300/400), so **no source may exceed 40 % of TEST**. Each source's TEST supply = floor(N_eval_families(source) ×
  1000/1950) (TEST's share of the TEST+DEV+DEV2+PILOT+RESERVE need in §3.6; DEV/DEV2/PILOT keep mirroring the TEST mix).
  TEST size T is the largest value ≤ 1000 such that every source's quota ≤ min(supply, 0.40·T), filled open → DSLD → FDC.
  §3.6 lets TEST shrink toward the **800 floor** before TRAIN shrinks. **If T < 800, stop (fail closed)**: no TEST freeze, the
  shortfall is reported, and no rule is loosened.
- D21-4 This rule is fixed now, before any widening or split outcome is known.

## BC — per-brand cap for the giant TRAIN-only family (§3.3, step 4)
Distribution (computed now from the union giant family; it is TRAIN-only, so this is not an outcome): 616,904 records,
22,548 primary brands; top-1 brand 0.99 %, top-10 7.66 %, top-100 32.3 % of records; 0 brands > 1 %, 150 brands > 0.1 %;
records per brand p50 3, p75 12, p90 39, p99 ≈ 405, p99.9 ≈ 2,420; 5,712 brands with ≥ 12 records
(evidence: `~/c27_data/fam/union/brand_dist_giant.json`, src/fam_analysis/brand_dist.py).
- BC-1 Inside the giant family the sampling unit is the **primary brand** (first E_BRAND key). Each brand is capped like a family:
  **≤ 12 TRAIN examples per brand** (the §3.5 per-family cap), and **no brand > 1 % of all TRAIN examples**.
- BC-2 Justification: the distribution is heavy-tailed (p99.9 brand ≈ 200× the median), so uncapped record-proportional draws
  would put ~1/3 of giant-family examples on 100 brands. A 12-per-brand cap makes the effective unit the brand, consistent with
  the family cap; with ≥ 5,712 brands able to supply 12 examples, the cap never binds TRAIN size.
- BC-3 The giant family as a whole stays TRAIN-only and is subject to the HOLD row filter like every TRAIN family.
