# D011-22 — G2-v5 Sonnet 5.5 consult result (2026-10-28, CET)
Executed by Research under Oliver's standing order [t99u/t100u]. Decided by Research under Oliver's standing order: record only, no fixes yet.

- Route: Claude Code 2.1.312 on the box, claude.ai login (Oliver's Pro plan), pinned via c27_ops_box/claude_sonnet.sh.
  Model actually used: claude-sonnet-5-5 (modelUsage), effort high, no tools, empty cwd, 1 turn, single review id
  g2v5_sonnet_q3_cc_20261028, no retry. Usage: cache-create input 15,944, output 17,198 (thinking 12,722), 138 s.
- Prompt: audit/consult/g2v5_sonnet_q3_cc_prompt.md = design/consult_pkg_nov19/sonnet_q2_prompt.md (brief + addendum A1–A4)
  + audit/g2/g2v5_run6_result.json (aggregates) + verbatim code excerpts (canon_memo.py; g2_det5.py 20–90, 690–1020;
  g2_verify4.py 15–70, 540–600). No row-level data, no record ids, no secrets (scan: only the filter sha16).
- Output: audit/consult/g2v5_sonnet55_high_20261028.{md,json} (cost fields stripped).

## Verdict: AGREE_WITH_CHANGES (G2-v5 acceptable as PROVISIONAL_PASS only)
Required changes (Sonnet's severities):
1. [BLOCKER] Runner/marker: emit a distinct PROVISIONAL marker or require a consensus record so h1render/PC-AD refuse.
2. [MAJOR] Phase-1 collector: confirm/test record_limit_s=None defaults to the record wall in _worker_elapsed_within_limit.
3. [MAJOR] Readers: independent row-count reconciliation (completeness) + MemoryError/alarm fault injection per reader.
4. [MAJOR] Hunt 5 on final code (G2-8..G2-15) with a held-out adversarial set; run canary_verify; explain the 5 clean|flagged.
5. [MAJOR] D4: add raw-row + sorted-cell-set keys for unpreppable HOLD tables; list the 4 by hashed id + side; emit dropped_col counter.
6. [MAJOR] Aggregates: reconcile v_hold_open_rowkeys 14,316,831 vs hold_open_raw_rows 14,290,026 (Δ 26,805); show id-based drop counter.
7. [MAJOR] H1-render neighbour review as an enforced, recorded gate (family-level); DEV/TEST usage ledger (C26 root cause).
8. [MAJOR] D3/memo tests: fuzz oracle on final code memo on/off, cache boundary, Decimal context; U+2019/U+02BC/U+2032 apostrophes; slow reference canon.
9. [MINOR] Collector: queue-aware bound for the "never-started" loop (currently only the 8 h wall cap).
10. [MINOR] Bind PASS to code/split/filter hashes; repeat run shows same filter sha.

## Research code-check notes (read-only; facts Sonnet could not see because the excerpts were cut)
- Item 1: consumers already gate on G2_CONSENSUS_PASS (first line = det nonce), not on G2V5_DET_VERIFY_PASS:
  src/h1render/h1render_prep.py:29, src/pcad/render_pilot_v4.py:28, hub/run_pcad_v5.sh:11; refusal exercised in hub/dry6.sh.
  The marker naming ambiguity remains (result json says PASS markers + PROVISIONAL verdict). To be confirmed by a reviewer, not self-cleared.
- Item 2: g2_det5.py:685 and g2_verify4.py:531 set lim = _RECORD_LIMIT_S when record_limit_s is None. A dedicated test is still absent unless in test_g215_*.
- Excerpt cut-off (prompt started at det5 line 690, the function header is at 684) is a Research packaging slip; preventive check:
  excerpt ranges are taken from `rg -n "def "` boundaries, not fixed line numbers.

## Status
G2-v5 stays PROVISIONAL_PASS. No fixes applied. Opus final pass: PENDING (not available via this Claude Code route by Oliver's order;
Cursor pool resets 2026-11-19). Consensus not reached.
