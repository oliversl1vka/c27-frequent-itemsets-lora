# D011-26: HOLD reader-failure STOP (run 9) — proposed ruling (2026-10-29)
Research ruling under Oliver's standing order (parent relay 2026-10-29 16:19 CET). Status: PROPOSED, to be checked by Sonnet
(review id g2v5_sonnet_q4_cc_20261029, one call, no retry) before any build.

Principle: HOLD keys must be complete; no HOLD record is exempted without proof that it contributes no keys.

Context: run 9 / run 10 (fixed code) STOP_hold_reader_fail = 3: 1f51143d19cb, 4dd8ffe688d3 (csv; tbl ValueError width mismatch, w2 empty),
5cfb9c1011a4 (zip; fb ValueError 'zip without text table'). Deterministic (byte-identical keys, same list in both runs).

(c) Primary: fix the readers. csv width-mismatch records are read in a deterministic tolerant mode: short rows padded, surplus fields
    kept as extra columns (never dropped); row count checked independently; keys stable across runs.
(b) Fallback only: a record that provably has no tabular member (e.g. the zip) gets an exemption entry bound to record id, reader
    outcome and raw-content sha256, plus a member listing (sha256 of names, sizes, types) showing no table. Any change fails closed.
    det5 and verify4 apply the rule independently.
Before G2 PASS:
- Close H5-1: row-count check for the 111 unchecked HOLD records, or a documented, reviewed reason per class.
- verify4 row-count check genuinely independent (different code path, no shared helper).
- P1 precondition: frozen units.jsonl and h1render rebuilt with the fixed prep (prep_table_det) before any training or render;
  added to the gate checklist.
Plan: Sonnet check -> (if AGREE / AGREE_WITH_CHANGES) Composer 2.5 slices + tests (fault injection, determinism, exemption tamper)
-> redeploy + sha verify + self-test -> run 11 (det5 + verify4) + det5 re-run (byte-identical keys) -> x-canary. DISAGREE -> stop.

## Sonnet check (g2v5_sonnet_q4_cc_20261029, one call, no retry, 2026-10-29 16:20-16:23 CET; Claude Code, model claude-sonnet-5-5, effort high)
VERDICT: AGREE_WITH_CHANGES (ruling Q7: AGREE_WITH_CHANGES). Full text audit/g2/consult_q4/sonnet_q4_result.md. Required changes:
1 [BLOCKER] resolve the 3 STOPs (G2-owned tolerant csv reader; narrow zip exemption bound to reader+exception type+message); full det5+verify4
  run, plus a repeat verify4 with identical keyhash_verify.jsonl. 2 [MAJOR] tolerant key variants (pad cells excluded or both keyed; joined-tail
  variant; QUOTE_NONE pass; collision count). 3 [MAJOR] exemption: magic-byte recursive member classification, per-path binding, manifest sha in
  marker, exempt_applied count, full tamper list. 4 [MAJOR] close H5-1. 5 [MAJOR] check_consensus calls check_provisional; consumers re-hash all
  code+inputs; marker binds key/keyhash shas, manifest sha, Python version. 6 [MAJOR] per-table prep-exception counter + real-data prep_table_det
  vs BB differential. 7 [MAJOR] P1 enforced in require_gate + count of NaN-binned units tables. 8 [MAJOR] canary_verify on final keys before
  consensus. 9-12 [MINOR] magic-byte/extension mismatch counter + per-path applicability; repeat with different PYTHONHASHSEED and mechanism
  wording (set iteration over id-hashed NaN, not sorted()); load_provisional non-dict + verify4 applicable branch + .gz parity; list the 2
  'readerfail' TRAIN families.
Status: ruling ACCEPTED WITH THESE CHANGES; build proceeds (Composer 2.5 slices).

## Characterisation before build (2026-10-29 16:35-16:45 CET; aggregates only; audit/g2/d011_26/char_g226.json, classes_g226.json)
- 1f51143d19cb (HOLD csv, 2 paths same bytes): header 8 fields, all 58,000 data rows 10 fields (QUOTE_NONE same); fb reads 58,000 rows
  (header 8), tbl ValueError width mismatch, w2 0 rows (BB.read_w2 keeps only rows whose width equals the header). Independent count 58,001
  (header incl.).
- 4dd8ffe688d3 (HOLD csv): header 20 fields, all 148 data rows 19 fields; fb 148 rows; tbl width mismatch; w2 0 rows.
- 4590dbb392f3 (TRAIN csv, dropped 'readerfail'): header 129, 120 rows 129 + 13,790 rows 130; fb 13,910 rows, w2 only 120 rows (silent
  width filter), tbl width mismatch.
- 5cfb9c1011a4 (HOLD zip, 2.88 MB) and 5b989c6574dc (TRAIN zip, dropped): ONE member each, an .arff file (text). ARFF is tabular, so the
  "no tabular member" exemption (b) does NOT apply to the zip: its table has never been keyed by G2 (fb 'zip without text table'; w2 read 1
  binary row). Resolution under (c): a G2-owned ARFF reader.
- H5-1 census of the 111 unchecked HOLD records: 23 records with an .arff path + a .pq path (same dataset), 88 .zip records (members:
  .txt 1,219, .dat 2,924, .csv 168, (none) 381, .data 19, .xlsx 2, .arff 2, nested .zip 6 / .rar 16 / .gz 1, plus images/docs). The BB
  fallback reads only the largest text member of a zip. TRAIN: 1 arff+pq, 34 zip.
- BB.read_w2 silently drops rows whose width differs from the header (seen on 4590dbb392f3: 120 of 13,910). Other readers cover these
  records today; it is now counted, see S4.

## Build status vs Sonnet q4 changes (2026-10-29 18:08 CET)
Commits: 8cab838 S4a readers, 1b4ee90+a2e682d S4b det5, cd13d09 S4c verify4, 77d8f9a S4d consensus/marker/P1, c87ebff prep differential, S4e (this
commit's parent) verify4 reader independence. Tests: tests/g2 + tests/h1render 263 passed; run_local_selftest 61/0.
Disclosure: fallback (b) was NOT used. The proposed zip exemption turned out invalid: both zips (HOLD 5cfb9c1011a4, TRAIN 5b989c6574dc) hold one
ARFF member, which is tabular, so they are read by a G2-owned ARFF reader under (c). The HOLD zip's table was never keyed in runs 6-9.
1 BLOCKER: DONE in code (tol reader "pad/jointail/qnone"; coverage only on the exact open_l width message / w2 empty, tol rows >= indep-1-tol;
  fb "zip without text table" covered only by arff with row count == data lines). Full run + seed-repeat verify4: run 11 (pending).
2 MAJOR: pad cells are None, so excluded from row keys; jointail and QUOTE_NONE variants keyed too (all variants ingested). Collision count
  (audit/g2/d011_26/collide_g226.json, 18:19-18:22 CET, row keys only): 1f51143d19cb pad 52,745 / jointail 53,143 keys, intersection 0, all 105,888
  beyond the BB keys (39,009; fb parsed the 10-field rows against an 8-field header differently); 4dd8ffe688d3 pad 127 = BB 127, nothing new;
  TRAIN 4590dbb392f3 pad 13,910 / jointail 13,910, intersection 120 (the 120 header-width rows), 27,580 beyond BB 14,030. QUOTE_NONE added no
  distinct variant on these files. Extra HOLD keys can only widen the TRAIN-side filter (conservative); the TRAIN-side effect shows in run 11's
  trainside drop counters vs run 9.
3 MAJOR: N/A, no exemption mechanism is used (all 3 STOPs covered by readers). Tamper tests cover the coverage conditions instead
  (other message text, short rows, arff count mismatch, zip without arff -> STOP).
4 MAJOR H5-1: DONE: row counts for csv, parquet (metadata), arff (data lines, exact) and zip (arff members, or the fb member's lines); per-class
  checked/unchecked counters. Remaining class reason: non-primary zip members are counted (census) but not keyed, because the sampler builds
  cases only from the fb member. This reason is documented here and still NEEDS REVIEW (the Sonnet id is used; Opus pending 11/19).
5 MAJOR: DONE (check_consensus -> check_provisional; re-hash of code, inputs and 4 key files; marker binds key shas, python version,
  PYTHONHASHSEED, g2_readers_g2.py). No manifest sha because there is no exemption manifest.
6 MAJOR: DONE (prep_exc_n per table; STOP_hold_prep_exception / 'prepexc' drop; verify4 VERIFY_hold_prep_exception). Real-data differential
  (c87ebff): 400 tables, 285 equal, 115 both None, 0 differ, 0 exceptions (single process; does not test cross-run NaN set order).
7 MAJOR: require_gate enforces P1 (UNITS_REBUILT_DET.json, units + prep code shas) DONE. Count of NaN-binned units tables: PENDING, it needs
  the P1 rebuild itself (compare old vs rebuilt units.jsonl).
8 MAJOR: check_consensus requires XCANARY_RESULT.json bound to the final hold_keys sha with 0 disagreements (DONE in code). The vault-side
  canary_verify stays PENDING until the Mac is reachable.
9 MINOR: DONE (magic/extension mismatch counter + list; applicability evaluated per path).
10 MINOR: seed-repeat verify4 (G2V4_OUTSUFFIX, PYTHONHASHSEED=1) in run 11 (pending). Wording fix: the run-7/8 mechanism is set iteration
  order over id-hashed NaN objects in BB.prep_table, not sorted().
11 MINOR: DONE (load_provisional tolerates non-dict JSON; verify4 applicability rewritten without the redundant branch; .gz fixtures in the
  RG and verify4 differential tests).
12 MINOR: run-9 TRAIN reader failures: 4590dbb392f3 (csv, tbl width error) and 5b989c6574dc (zip, fb no text member, ARFF inside). Both are now
  covered by tol/arff.
