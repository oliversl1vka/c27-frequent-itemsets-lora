# D011-25: HOLD read-key nondeterminism, named cause C27-G2-17 (2026-10-29)
Ruling by Research under Oliver's standing order (parent relay 2026-10-29 11:37 CET): C27-G2-17 is gate-blocking. A leakage gate that can
silently drop HOLD keys is fail-open, the class of mistake behind C26. G2 cannot PASS on run 7 or run 8.

## Observation
Same det5 file (sha16 9618c62021a9ecfa), same frozen inputs, runs 7 and 8: hold_keys.bin differs (only-in-7 7,356 keys, only-in-8 5,529;
hold_tabs.bin 8 / 4). Every count identical except hold_rowkeys_total (-1,827). Filter identical after removing the nonce.

## Mechanism (proven, not suspected)
1. Probe audit/g2/c27g217/probe_g217.py (read-only, Hub, 2026-10-29 11:39-11:55 CET) re-read all 508 HOLD open records except the oversize
   one, reader by reader. For the records involved, every reader's RAW rows and raw keys hash identically across readers and paths. The differing keys come from 3 records (id12 3113c6777967, 8429a9de995e, fe7b80775a53) and only from their
   PREPPED keys: the same raw rows give a different BB.prep_table output on each call (prep_h differs between readers and between paths with
   identical raw content). The re-read reproduces run-7-only keys (e.g. 884 + 2 table keys for fe7b80775a53) and new variants.
2. Proof audit/g2/c27g217/prove_g217.py: 8 calls of BB.prep_table on the same rows give 8, 8 and 5 distinct outputs for the 3 records. All
   3 have numeric columns containing NaN strings (counts by column index only in the probe output). With every float NaN replaced by one
   shared NaN object, the same 8 calls give 1 distinct output for each record.
3. Cause: prep_table bins numeric columns with >20 distinct values: `f = sorted(float(x) ...)`, `edges = sorted(set(sig3(...)))`. float('nan')
   is unordered and, in Python >= 3.10, hashed by object identity, so set iteration order and sorted() results vary per call and per
   process; the quantile edges and bin labels change, so the prepped rows and their keys change. det5 keys the prepped table of the first
   reader per distinct raw content, so each run keeps one random variant.
4. Reader exceptions: the suspected mechanism logged at 11:34 (silent per-reader exception swallowing) is not needed to explain these
   differences (raw content identical; runs 7 and 8 also have identical hold_open_raw_rows / hold_open_raw_rows_sum). The probe ran once,
   so it does not prove reader outcomes are stable across runs; that is what (b) and the run-9/10 check measure. It remains a fail-open
   path and is fixed under (a) below.
   Reader outcomes on the 508 records: w2 raises csv.Error on .pq (23) and binary .zip (67); tbl raises ValueError on .zip (87);
   applicable-reader failures: tbl 'delimited row width does not match header' and w2 0 rows on 2 csv records (2 paths each);
   fb 'zip without text table' on 1 zip record.

## Scope
- Same prep_table is used by verify4 (V-side keys), primary_ok, h1render_prep and the sampler build_bundle that produced the frozen
  units.jsonl. The frozen units.jsonl therefore contains one random binning variant for tables with NaN numeric columns; it cannot be
  rebuilt byte-identically. G2 keys the frozen units rows as read (deterministic, verified on the Hub: 170,771 units row keys and 1,090
  table keys present in both runs). Rebuilding units/h1render with the fixed prep is out of G2 scope: logged as a follow-up.
- The oversize HOLD record (b119fbb6c9e9) was not re-read by the probe (6,330 s); covered by the determinism re-run (run 9/10).

## Fix plan (Composer 2.5, slices + timeouts)
(a) Per-reader fail-closed on HOLD with explicit counters; retry once, then STOP; TRAIN-side family dropped. Applicability by format.
(b) Per-record, per-reader key-set hash log (sha16 of sorted keys; hashed record id) in det5 and verify4.
(c) Determinism test (same input twice -> byte-identical hold_keys.bin / hold_tabs.bin, separate processes, different PYTHONHASHSEED);
    fault injection (ValueError, OSError, UnicodeDecodeError, csv.Error, KeyError, RuntimeError) -> STOP.
(d) Deterministic prep for G2: NaN-safe binning (NaN excluded from edges, NaN cells missing), equal to BB.prep_table on NaN-free tables.
Preventive check: the gate requires byte-identical hold_keys.bin across two runs (run 9 + run 10 or a HOLD-read-stage re-run).

## Fix commits (2026-10-29, Composer 2.5 slices + review)
- ef83849 S1: src/g2/g2_prep_det.py `prep_table_det` (NaN -> missing in binned numeric columns, edges from non-NaN values; equals
  BB.prep_table on NaN-free input, 300-table equivalence test; determinism across PYTHONHASHSEED 0/1/2; regression test shows
  BB.prep_table gives >1 output on the same NaN table). Review fix: only NaN is treated as missing (inf kept, BB parity); guard
  for a column with no value left.
- 9b6609b S3: verify4 per-reader outcomes (ok / empty / exc:<Name>), one retry of an applicable reader, then
  VERIFY_hold_reader_fail (HOLD) or VERIFY_trainside_reader_fail_kept (TRAIN family not dropped by det5); counters
  v_reader_*; keyhash_verify.jsonl (+ keyhash_sha256); runner preflight/code_sha256 include g2_prep_det.py. Review fixes: removed a
  fallback that treated an old-shape return as reader_fail 0; a read record whose reader sidecar is missing now counts
  VERIFY_reader_meta_missing; per-reader hashes reuse the ingest keys (no second keying pass over the 5,000,000-row record).
- 6bb382b S2: det5 same rule: STOP_hold_reader_fail (+ hold_reader_fail list, id12 + outcomes only), TRAIN family dropped
  'readerfail' (trainside_open_families_dropped_readerfail), counters info_reader_*, keyhash_det.jsonl (+ keyhash_sha256), shared
  _write_sorted_keys for hold_keys.bin / hold_tabs.bin. Review fixes: w2 applicable to unknown extensions as specified (Composer had
  made it non-applicable; det5/verify4 parity test added); removed a TypeError/legacy fallback that assumed all readers "ok";
  primary-path re-reads count toward reader_fail; hashes reuse ingest keys. Fault injection: ValueError, OSError,
  UnicodeDecodeError, csv.Error, KeyError, RuntimeError, zipfile.BadZipFile, None, zero rows -> retried once -> STOP (HOLD) /
  drop (TRAIN); transient -> ok; MemoryError/TimeoutError propagate. Determinism: read_open in subprocesses with PYTHONHASHSEED
  1/2/99 gives identical keys_h/tabs_h/reader_log and byte-identical files from _write_sorted_keys (keys and tables).
- Local: pytest tests/g2 167 passed (+2 review tests passed separately); run_local_selftest 61 pass / 0 fail.
- Expected consequence (not special-cased): the 3 HOLD records with applicable-reader failures seen in the probe will STOP run 9.

## Mechanism proof with the per-reader hashes (2026-10-29 13:18-13:21 CET)
audit/g2/c27g217/hashproof_g217.py runs the FIXED det5.read_open (staged code) on the 3 HOLD records whose keys differed between
runs 7 and 8, in 16 separate processes (PYTHONHASHSEED 1-8 per mode). mode=det uses prep_table_det; mode=bb swaps in the old
BB.prep_table and nothing else. Result (audit/g2/c27g217/hashproof/summary.txt; hashes + id12 only):
- det: every record, every reader: outcome, raw_h, prep_h, tabs_h and the record keys_h/tabs_h identical in all 8 processes; reader_fail 0.
- bb: reader outcomes and raw_h identical in all 8 processes (all readers ok, reader_fail 0); prep_h, tabs_h and record keys_h vary:
  2, 5 and 2 distinct record key sets across 8 processes for 3113c6777967, 8429a9de995e, fe7b80775a53.
So the run 7/8 differences come from prep_table (NaN binning) alone, not from reader outcomes or raw content, and the fix removes it.
Cause closed on measurement. The oversize record b119fbb6c9e9 is covered by the run-9 / re-run hold_keys.bin comparison.
