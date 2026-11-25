# G2 v5 design brief (D011-15; written by Research 2026-10-26 21:27 CET)

Status: Sonnet 5.5 consult (claude-sonnet-5-5-high) = PENDING_QUOTA (CLI usage limit, reset 2026-11-19). Opus 5.5 final pass = PENDING_QUOTA.
Builder: Composer 2.5 via the Cursor CLI on the box. G2 can at best reach PROVISIONAL_PASS until both consults agree.

## 1. Goal
G2 = the deterministic leakage gate between TRAIN-side data (TRAIN + PILOT) and the unmarked HOLD universe (DEV, DEV2, RESERVE, TEST
candidates). Plan §3.3 leakage keys: product identity (DSLD id, fdc_id, GTIN) for attribute rows; exact normalised ingredient set (≥3 items, capped and
full) for transaction rows; the full canonical row for open tables (≤2-cell rows are vocabulary). Whole-table copies are STOP. Fail closed on
anything unread, unkeyed, off-side or ambiguous.

## 2. History (why v5 exists)
- v1 failed open (hunt 1: 1 blocker, 5 major). v2: 5 major (hunt 2). v3: 2 major (hunt 3: single reader chain for HOLD prepped keys; locale numbers).
- v4 (hunt 4, 2026-10-25): 2 major. Both were *regressions against v3*: V1 the space-thousands rule ran before whitespace collapse ("1  000"
  stopped matching "1 000"); V2 dash-only cells were mapped to "-" and then dropped as missing. Named cause C27-G2-4: the strictness claim
  was tested only on the well-formed pairs the fix was designed for.
- Hunt-4 minors: V3 U+2010/U+2011 hyphen and apostrophe thousands; V4 canary/self-test lack table hashes and a superset oracle; V5 units-short
  need counted from BB.open_paths only, HOLD records readable but never preppable are not a STOP; V6 verify lacks units-short and C26-table
  rechecks, trainside_filter.json written before the STOP check. Ops: one det4 worker ran >20 min holding 36 GB (no progress log, no limit).

## 3. Design (binding for the build)
D1. Keys = UNION. det5 row/table/ingredient keys = det3 keys ∪ det4 keys ∪ new v5 keys, computed from the SAME read rows (import the
    g2_det3 / g2_det4 key functions verbatim; do not copy-edit them). verify4 = verify2 ∪ verify3 ∪ own v5 canon. By construction v5 can
    only flag more than v3 and v4 (D011-12 monotone strictness). Same hash domains (det: sha256-16 "row\x1f…"; verify: sha1+JSON).
D2. v5 canon (new keys, added on top): strip/quote/whitespace-collapse FIRST, then space/NBSP/thin-space/apostrophe thousands; minus variants
    (U+2212, U+2010, U+2011, U+2012, U+2013, U+2014, U+FE63, U+FF0D) map to "-" ONLY when the result is a number; a dash-only cell stays a
    non-missing token exactly as in v3. US and EU number conventions both emitted (as v4).
D3. Superset fuzz oracle in the self-test: a fixed-seed fuzz set (≥2,000 rows) of adversarial cells (multi-space/tab/NBSP/thin-space/apostrophe
    thousands, every dash/minus/hyphen variant alone and before digits, decimal commas, EU thousands, NFC/NFD, quotes, case, empty tokens,
    1.0/1/1e0, leading zeros) must satisfy keys_v5(x) ⊇ keys_v3(x) ∪ keys_v4(x) for rowkeys, tablekeys, txkeys (det) and the verify analogues.
    Plus the hunt-4 V1/V2/V3 pairs must match.
D4. Unpreppable HOLD tables (hunt-4 V5): for each HOLD open record that is read but never prepped on any reader/path, add per-column
    value-multiset keys (columns with ≥3 distinct non-missing values) to a HOLD column universe; a TRAIN-side open family sharing any such
    column key is dropped whole (counter trainside_open_families_dropped_col). Counter info_hold_open_unprepped. Units-short need is ALSO
    counted over all det paths (STOP_hold_units_tables_short_allpaths), keeping the v3/v4 STOP as is.
D5. verify4 independently recounts units-short (own path map) and the C26 table canon check (VERIFY_hold_units_tables_short,
    VERIFY_hold_table_c26_canon). det5 writes trainside_filter.json to a staging name and renames only when every STOP is 0.
D6. Canary/table coverage: det5 writes hold_tabs.bin (table keys) beside hold_keys.bin; g2_canary scores table keys too.
D7. Ops: per-record progress log (hashed record id for HOLD, never clear TEST ids; side, rows, elapsed, rss) every record >30 s and a
    heartbeat every 60 s; per-record wall-clock limit 900 s and per-worker address-space limit 48 GB. A record that times out or hits the
    limit is "unread": HOLD → STOP_hold_open_unread (fail closed), TRAIN-side → its family is dropped whole. The main process watchdog kills a
    worker that overruns limit+60 s. Row dedup before keying is allowed (it cannot change the key set).
D8. Unchanged: fresh run dir + nonce, tmp+fsync+os.replace, exit codes, runner PASS marker only when both flags read back with matching
    nonce/filter sha; runner exits 1 unless PASS; h1render/PC-AD refuse without a PASS marker.

## 4. Lessons from C25 and C26, and how v5 could repeat them (consult must answer this explicitly)
Known C26 failure (plan §1): the dev set was reused for every decision and leaked: 24/30 cases from sources also used in training, 14 rows
identical to training rows; all 30 cases from 7 files; leakage was already known from C25 and still got in. Our reading of the mechanisms:
L1. Leakage checks keyed on surface identity (file name, source) rather than content: exact rows slipped through.
    v5 risk: content keys exist, but only exact-after-normalisation; near-duplicates (Jaccard ≥0.8, projections, relabelled copies, nauty
    struct hashes) are NOT in D011-1 and are deferred to H1-render neighbour review. Disclosed gap.
L2. Checks that existed were not enforced (no hard stop); agents advanced gates themselves.
    v5: exit codes, PASS marker, refusing consumers; PROVISIONAL status until Sonnet+Opus consensus.
L3. Normalisation/format drift between the checker and the data path (what is rendered ≠ what is checked).
    v5: keys from units.jsonl (exact render input) + every reader on every path; union of all key versions.
L4. Fixes that silently widened what passes (C27 v4 repeated this) — D011-12 + superset oracle.
L5. Common mode: both passes share readers and the prep function; an error there blinds both. Disclosed; verify4 keeps its own canon/hash.
L6. Non-independent cases (7 files): family-level split and family-level drop; neighbour review at H1-render.
L7. C25: no written record of C25's leak mechanism exists in the c27 repo; this brief asks the consult to name any C25 pattern we cannot see.

## 5. Consult questions (Sonnet 5.5 high; PENDING_QUOTA)
Q1. Which C25/C26 mistakes (L1–L7 and any others) could this design still repeat? Be concrete.
Q2. Is the union design provably a superset of v3 and v4? Any path where v5 flags less?
Q3. Is D4 (column-multiset keys for unpreppable HOLD tables) sound and sufficient? Too broad to be practical?
Q4. Does the time/memory limit (D7) create a fail-open path?
Q5. What would you require before calling G2 PASS?
