# C27 Family Build Spec v0 (DRAFT, Research, 2026-10-25)
Source of truth: `plan/PLAN_FINAL_v4.md` §3.1, §3.3, §3.4, §3.5 (v4.2). Where this file and the plan disagree, the plan wins; report the conflict.

## 0. Hard rules for every implementer (agents)
- You never see raw data. Raw archives live only on the VŠE Hub. Research runs your code there and returns **aggregate counts only**.
- Never commit, print or log row-level values (brand names, ingredient strings, label text, ids of real records) from real data. Tests use **synthetic fixtures you write yourself** under `tests/fixtures/` with obviously fake names (e.g. `brand-zeta`, `ingr-07`).
- No C26 file, path or repo is read. No secrets are needed or used. Do not use any `GH_AGENT_TOKEN_*` variable.
- Pure Python 3.11, stdlib + `ijson`, `pandas`, `pyarrow`, `datasketch`, `xxhash`, `networkx` (pinned on Hub: `venv-data.lock.txt` sha256 cfebab5a…). Deterministic: every random element seeded by a constant in the spec.
- Work only inside your own directory (below) and its tests. Do not read other implementers' directories or branches; independence is a control (§3.3 "Two implementations").
- Push to your own branch only. Do not open PRs to `main`, do not merge.

## 1. Inputs (Hub paths; schema in `manifests/schema_probe_wave1.json`, field names/types only)
- DSLD: `~/c27_data/raw/DSLD-full-database-JSON.zip` — one JSON per label (214,780). Keys used: `id`, `brandName`, `fullName`, `upcSku`, `contacts[].contactDetails.{name,id}`, `contacts[].types[]`, `entryDate`, `offMarket`, `productVersionCode`, `labelRelationships[]`, `productType.langualCodeDescription`, `physicalState.langualCodeDescription`, `targetGroups[]`, `claims[]`, `ingredientRows[]` (top-level rows only; "Other ingredients" excluded).
- FDC Branded (2026-04-30): `~/c27_data/raw/FoodData_Central_branded_food_json_2026-04-30.zip`, stream `BrandedFoods.item` (455,458). Keys used: `fdcId`, `brandOwner`, `brandName`, `subbrandName`, `gtinUpc`, `brandedFoodCategory`, `ingredients` (free text), `publicationDate`, `modifiedDate`, `marketCountry`, `discontinuedDate`.
- Ingredient parsing: use `src/c27/parse.py` (`parse_dsld_label(label, mode="name")`, `parse_fdc_ingredients(text)`), parser `c27-parse-g1a-1` (frozen at G1a-data v1, spec/TASK_SPEC_G1a_v1.md; logic identical to draft-0). Do not write your own ingredient parser; import it. Leakage keys are computed on both the 20-item-capped row and the full row.

## 2. Family keys (DSLD + FDC, merged across sources) — §3.1, §3.3
Union-find over records. Edge types (each edge carries a reason code):
- `E_BRAND`: same normalised brand. Normalisation: NFKC, casefold, strip ®™©, strip punctuation except `&`, collapse whitespace, drop legal suffixes {inc, llc, ltd, co, corp, corporation, company, gmbh, sa, srl, plc, lp, llp} at end, `&`→`and`. DSLD `brandName`; FDC `brandOwner` and `brandName` (both).
- `E_CONTACT`: same DSLD contact (`contactDetails.id`) of type manufacturer/distributor, **only as corroboration** (merges only if a name key or a formula key also matches between the two components).
- `E_GS1`: UPC/GTIN company prefix — **corroboration only, never merges on its own** (prefix length unknown without GEPIR). Record the 6-, 7-, 8-digit prefixes of normalised GTIN-14 as candidate keys.
- `E_FORMULA_RARE`: exact normalised top-level ingredient set with ≥5 items appearing in ≤3 distinct brands → merge those brands.
- Near-duplicate formulas (Jaccard ≥0.8 on ingredient sets, MinHash LSH 42 bands × 3 rows = 126 perms, seed 2710, candidates verified exactly) are **not merged**; emit them as `near_dup_pairs` for TRAIN removal.
- Giant-component rule: any component holding >1% of a source's labels is flagged `giant=True` (goes TRAIN-only later, with per-brand cap). Report component size distribution.
- Family id = smallest member id, as string `dsld:<id>` / `fdc:<fdcId>`; ordering `dsld:` < `fdc:` then numeric.
- Dedup (report only, do not delete): (family, normalised formula) duplicates keeping latest version; GTIN / pack-size duplicates.

## 3. OpenML + UCI families — §3.1, §3.3
- Sources limited to the licence-allowed set (D001: CC BY 4.0 variants and CC0 only; `manifests/licence_resolution_draft.json`, `manifests/licence_spdx_table_draft.json`).
- Excluded by name/metadata: UCI Car Evaluation, Nursery, MONK's, LED, Balance Scale, Tic-Tac-Toe, Connect-4, Chess (KRK, KRvKP), Poker Hand, Waveform, Hayes-Roth; OpenML `BNG(*)`, `fri_c*`, tags synthetic/artificial; OpenML copies whose upstream is Kaggle. Mushroom and Adult → `pilot_only=True` (D-31).
- Family = upstream dataset: union-find over (normalised DOI/URL of `original_data_url`), UCI id, content hash of the canonical table (sorted rows, NFC, trimmed), relabel-invariant column fingerprints (sorted value-frequency vectors + row count), mirrors. Schema-similarity merging is OFF for DSLD/FDC and ON for open tables only with generic column names ignored.
- Acquisition script (OpenML API, UCI direct) writes to `~/c27_data/raw/open/`, records sha256 per file; the Hub run is done by Research.

## 4. Outputs (all written on the Hub; only the aggregate file is ever committed)
- `families_<impl>.parquet`: `record_id, source, family_id, giant, pilot_only`.
- `edges_<impl>.parquet`: `a, b, reason`.
- `near_dup_pairs_<impl>.parquet`.
- `family_stats_<impl>.json` (**aggregate only**: counts per source, component size quantiles, #giant, #edges per reason, #near-dup pairs, dedup counts, runtime). This is the only output that may be committed.
- CLI: `python -m families.<impl>.build --raw ~/c27_data/raw --out ~/c27_data/families/<impl>`; must run in <2 h on 16 CPUs / 64 GB RAM.
- Comparison (Research, later): union of graphs; any assignment disagreement is reported.

## 5. Required tests (synthetic fixtures only)
Brand normalisation table; corroboration-only edges never merge alone; rare-formula threshold boundaries (4 vs 5 items, 3 vs 4 brands); smallest-member family id stable under merge order permutation; LSH recall on planted near-dups at J∈{0.5,0.8,0.9}; giant flag; deterministic output hash across two runs.
