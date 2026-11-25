# D008 — H1a sign-off, C26 exclusions, D-15 outcome, D-21 outcome, salts blocker (2026-10-25, CET)

All actions here were **executed by Research under Oliver's standing order** (parent message 02:21 CEST:
"do everything yourself, you are logged as me so you dont need any of my approvals"). Pre-registration: D007 (a6b312b, amended 4db128a), written before any outcome.

## S-1 H1a licence table — signed by Research
- File `manifests/licence_h1a_final.json`, commit 94586b2c8467af2ca0e832afb441f6d0e4a47687, sha256 4e3e2021… (full value in the file header).
- 615 open records: 573 allowed (CC0-1.0 / CC-BY-4.0 only), 42 excluded (L4 CC-BY/CC0 conflicts 38 [the 33 named conflicts + 5 found in L4], IPUMS-origin AJ-2 4).
- Person-level exclusions (194) kept, as ruled.

## S-2 C26 blocklist (step 3) — coverage and results
- The first three c27-ctl runs (40146720665, 40146984988, 40147119077) scanned C26 **main only**. That is a coverage gap: the C26 record lives in 9 refs.
  **Named cause:** builder written against a checkout, not the full object store. **Preventive check:** the scan now mirrors all refs and
  reports `refs` and the number of materialised blobs, and the run summary is compared against `git count-objects`-scale expectations before use.
- Run 40149252114 (c27-ctl ddf8534, workflow `c26-blocklist-all`) covers all refs and history: 14,196 unique blobs; 223,998 DSLD projection-cache blobs
  listed and not scanned (D-15); 2,618 tables, 44,972 value hashes; 35 C26 files unreadable on the C26 side (counted).
- Matching (MC rule, D007) used three blocklists: all-refs, main with LFS content (run 40147119077), and the Hub (~/training, ~/frequent_itemsets, link dir; 1,007 tables).
  Result: see S-2b (filled in from `~/c27_data/c26bl/match_result_final.json`).

## S-2b All-refs MC matcher result (open pool)
- Run on the Hub (pid 2790066, ~56 min), `src/c26/match_blocklist.py` with the 3 all-refs blocklists (all/main/hub): 2,774 distinct C26 tables (2,089 matchable, ≥8 hashes) vs 615 admitted open records. Read 497; **unread 118** (all UCI; unread ⇒ family excluded, fail closed, D007). Candidates 89, all rule (b) (≥50 % of a C26 table's hashes present); rules a/c/d: 0. AJ-2 4 present. **185 families / 274 records excluded.** Evidence: evidence/c26/match_result_final_open.json (ids, rule, 12-hex C26 table hash prefix, coverage — no C26 content).
- Open eval-usable pool recomputed (`src/wave2/pool_open_after_mc.py`; reproduces D006 394 kept / 330 records / 306 families exactly first): **306 → 171 eval-usable families (186 records)**. evidence/families/pool_open_after_mc.json.
- Consequence for D009: the open stratum needs ≥617 families, so wave-2 (d) must add **≥446** new usable families (not 311). Named cause of the shrink: wave-1 UCI archives the matcher cannot parse are excluded by the fail-closed unread rule; preventive check: unread counted and listed every run.

## S-3 D-15 DSLD touched ids
- 73 distinct ids across all refs + Hub (63 in the d24_lock_amend_lf2 / bounded_draw_001 artifacts). 66 hit DSLD records = 0.031 % of 214,780, which is < 5 %, so ids are **recoverable**
  and DSLD **stays eval-eligible** (no TRAIN-only fallback).
- Fail closed: the 2 families containing touched records leave the eval pool (1 is the giant, already TRAIN-only). DSLD eval pool (≥5 records): 362 → **361**.
- Identical-formula clause (run 03:16 CET, `src/c26/dsld_purge.py`): 28 touched ≥3-item formulas; 136 records share them, all inside the 2 already-excluded families → 0 extra. Residual: 7 C26 id hashes are absent from the C27 DSLD corpus, so their formulas cannot be checked from C27 data.

## S-4 D-21 outcome
- D21-1 widening is exhausted. 101 unreachable/blocked upstream pages were re-fetched: 23 reachable, 0 with an explicit CC0/CC-BY/PD licence. Among 16 UCI tabular sets without a licence record, at most 2 could be usable, against a gap of ≥94 families.
- D21-3 fallback, computed with `src/d21_size.py` on **upper-bound** pools (C26 exclusions can only lower them): open 306, DSLD 361, FDC 2,522.
  Supply = floor(N·1000/1950) gives 156 / 185 / 1,293. With the 40 % cap, T = **568**, quotas 156 / 185 / 227.
- **T = 568 < 800 → pre-registered STOP: no TEST freeze.** This holds whatever the matcher finds, because exclusions only shrink the open pool.
- Consequence: assign-split cannot be sized (its thresholds come from the quota simulation), so it is **not dispatched**. Sampler, leakage check, PC-AD-on-real-data and the real-data fine-tune wait.
- Options for Oliver or the parent. None is chosen here, because each changes a pre-registered quantity:
  (a) lower the TEST floor (e.g. TEST = 568 under the 40 % cap);
  (b) raise the per-source cap (FDC ≤ 60 % would give T = 852 with quotas 156 / 185 / 511);
  (c) lower the eval-family size floor for DSLD (≥3 gives 604 families);
  (d) wave-2 sources (data.gov / data.europa.eu), which needs a new licence audit and is outside §3.4(6).

## S-5 BC-1 per-brand cap (pre-registered in D007)
- Giant family: 616,904 records, 22,548 brands. Top-1 brand = 0.99 %, 0 brands > 1 %, p99 ≈ 405 records.
- Cap: ≤ 12 TRAIN examples per primary brand **and** ≤ 1 % of TRAIN. Unchanged.

## S-6 Salts and vault
- No age public key exists for Oliver, so `SALT_*` cannot be escrowed per §7.2. c27-vault holds only C27_FF_TOKEN, PIN_WRITE_TOKEN and VAULT_DELIVER, and has no assign-split workflow.
  Vault run history: only probe-guard (2026-10-23). **No vault dispatch was made.**
- Unblock: Oliver creates an age keypair (or the parent rules on an alternative escrow). The salts are then set from his `gh` by a no-echo pipe and escrowed by a vault workflow.
