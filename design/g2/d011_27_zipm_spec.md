# D011-27 shared semantics spec: zip member keying (zipm), exact zip-member coverage, strict row counts

This spec is implemented TWICE, independently: in det5 (src/g2/g2_readers_g2.py + src/g2/g2_det5.py) and in verify4 (src/g2/g2_verify4.py only; verify4 must NOT import g2_readers_g2 or g2_det5 — an AST test enforces it). Both implementations must produce identical member labels, classes, outcomes, row counts and tables for the same input.

## S1. Zip member enumeration (reader "zipm")
Applicable iff the path's outer extension is ".zip". Always runs when applicable (not trigger-gated).
Enumerate members recursively. For a zip (top-level or nested):
- iterate over zipfile.ZipFile(...).infolist(), skip directories, order by (filename.casefold(), filename).
- member chain name: top-level member -> its filename; nested member -> parent_chain + "!" + filename.
- label = sha256(chain_name.encode("utf-8")).hexdigest()[:12]. (For top-level members this equals the existing _member_label / _v_arff_member_label.)
- data = member bytes. If the member filename casefold ends with ".gz": data = gzip.decompress(data) (on error: class "bad_gz", failure) and the effective name drops the ".gz".
- effective ext = os.path.splitext(effective_name)[1].casefold().
- class (decide in this order):
  - "zip" if effective ext == ".zip" or data starts with b"PK\x03\x04": recurse into it (zipfile.ZipFile(io.BytesIO(data))). Depth: top-level zip depth 0, nested depth 1..3; a zip at depth > 3 -> class "zip_too_deep" -> FAILURE.
  - "archive_unsupported" if effective ext in {".rar", ".7z", ".z", ".tar", ".tgz", ".bz2", ".xz"} or data starts with b"Rar!" or b"7z\xbc\xaf\x27\x1c" -> FAILURE (we cannot open it; it may hold tables).
  - "arff" if effective ext == ".arff" or the first non-blank non-% line of the decoded first 65536 bytes matches ^\s*@relation\b (case-insensitive). ARFF members are keyed by the existing arff reader; zipm does NOT read them (they count as tabular members for the census).
  - "doc" if any part of BB.SKIP_NAME_PARTS occurs in chain_name.casefold() (readme/licence/etc.): census only, not keyed.
  - "text" if effective ext in (set(BB.TEXT_EXT) | {".csv", ".tsv", ".txt", ".dat", ".data"}) (note BB.TEXT_EXT contains "" for no extension):
       if the magic class of the first 4096 bytes (same rules as g2_readers_g2._magic_class) is not "text": for ext "" -> class "nontab" (census), for any other ext -> class "text_binary" -> FAILURE.
  - "sheet" if effective ext in {".xlsx", ".xls"}
  - "json" if effective ext == ".json"
  - otherwise "nontab" (not keyed; census only, counted by effective ext; ext sanitised to [a-z0-9_], empty ext -> "noext").
- Reading:
  - text: decode (utf-8-sig, else cp1252 errors=replace) and run the tolerant text reader S2 -> list of variant tables (pad, jointail, qnone as today). The member is OK iff the reader returns tables AND the exact count rule S3 holds; else FAILURE (kind "text_exc" or "text_short").
  - sheet: if openpyxl (for .xlsx) / xlrd (for .xls) is importable, read every worksheet in workbook order as a table (first non-empty row = headers, remaining rows = data, cells str() of non-None values, None stays None); else FAILURE kind "sheet_unsupported". json: FAILURE kind "json_unsupported" (no reader exists yet; must be visible). These members have no independent row count: count them as "unchecked" per class (counter zipm_unchecked_sheet / zipm_unchecked_json). (Do not swallow MemoryError/TimeoutError: re-raise them.)
- zipm outcome for the path: "skipped" if the zip has no text/sheet/json members (at any depth) and no failures; "ok" if every text/sheet/json member is OK; "exc:member" if any member FAILED (including zip_too_deep, bad_gz, and a top-level BadZipFile on the archive itself -> "exc:BadZipFile").
- Every OK member table (each variant table of text members; the single table of sheet/json members) is passed to on_hr(headers, rows) so it is KEYED (HOLD) and matched (TRAIN) exactly like other reader tables. Tables with 0 rows are not passed.
- zipm failures count in reader_fail (HOLD -> STOP_hold_reader_fail; TRAIN -> family dropped "readerfail") — no coverage exists for zipm failures.
- Expose per path (det5: in the read bundle and the read_open result; verify4: in scan meta) these int counters, summed over paths of the record: zipm_members_text, zipm_members_sheet, zipm_members_json, zipm_members_arff, zipm_members_nested_zip, zipm_members_nontab, zipm_text_ok, zipm_text_short, zipm_text_exc, zipm_sheet_ok, zipm_sheet_exc, zipm_sheet_unsupported, zipm_json_unsupported, zipm_archive_unsupported, zipm_text_binary, zipm_text_long, zipm_members_doc, zipm_too_deep, zipm_bad_gz, zipm_unchecked_sheet, zipm_unchecked_json, and a dict zipm_nontab_by_ext {ext: n}. det5 aggregates them into counts as info_zipm_<side>_<name> (H/T) and info_zipm_<side>_nontab_<ext>; verify4 likewise as info_zipm_<side>_... in its counts.
- The existing zip census "tabular unread" must become: members of class text/sheet/json/arff that were not read OK (should be 0 when everything succeeded). Keep existing counter names.

## S2. Tolerant text reader (used for top-level tol AND zip text members)
Same as today's g2_readers_g2.read_tolerant_csv (pad / jointail / qnone variants, choose_delim, nonblank rows), refactored to work on decoded text + a name, with ONE addition:
- WHITESPACE MODE: if the first non-blank line contains none of ",", ";", "\t", "|" (and the ext is not .tsv) AND it has >= 2 whitespace-separated tokens, then rows = [line.split() for every non-blank line] (str.split() with no argument). If every token of the first row matches ^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$ the table is HEADERLESS: headers = ["_g2c%d" % j for j in range(m)] where m = max row width, data = all rows, header_consumed = False. Otherwise header = first row, data = remaining rows, header_consumed = True. Rows shorter than m are padded with None (variant "pad"); only the "pad" variant exists in whitespace mode.
- Outside whitespace mode header_consumed = True (first non-blank row is the header).
- The reader returns (variants, header_consumed, mode) where mode is "delim" or "ws". The top-level tol reader uses the same function on the file text (so top-level .txt files with whitespace layout now read in ws mode too).

## S3. Exact count rule for zip text members (ruling 2: NO slack)
indep_member = independent logical-record count of the member text (S5). The member is OK only if
   n_pad_rows + (1 if header_consumed else 0) == indep_member      (exact equality)
where n_pad_rows = number of rows of the "pad" variant. Otherwise FAILURE kind "text_short" (if less) or "text_long" (if more; also a FAILURE, counted in zipm_text_short? no: count it separately as zipm_text_long).

## S4. Row-count checks (H5-1) — strict, no _ROWCOUNT_TOL anywhere (rulings 2 and 4)
Let maxrows_all = max number of rows over ALL tables passed to on_hr for this path (BB readers, tol variants, arff tables, zipm tables).
- csv class (.csv/.tsv/.txt incl .gz): indep = independent logical-record count of the file (S5). short iff max(rows of tables that came from readers w2/tbl/fb, rows of the tol pad variant if tol ok) + 1 < indep, i.e. some keying source must hold >= indep - 1 data rows. (No _ROWCOUNT_TOL.) If tol ran in ws mode headerless, the tol requirement is pad rows >= indep.  To make this simple: compute need = indep - 1 for BB readers and for header_consumed tol; need = indep for headerless tol; short iff no source meets its need.
- parquet: short iff maxrows_all < parquet metadata rows (exact).
- arff: unchanged (exact per member).
- zip: short iff any arff member's rows != its data lines (unchanged) OR any zipm text member is text_short/text_long. fb's row count is no longer compared (fb reads only one member; zipm reads all members exactly). The zip path is "checked" if it has >= 1 arff or text member; zips with only sheet/json members are "unchecked" for class zip (rc_class_unchecked["zip"]) — fail-visible, not silent.
- Coverage (_bb_coverage): tbl width message / w2 empty covered by tol only if tol ok and tol pad rows meet the S4 csv need exactly (no slack). fb "zip without text table" covered iff (existing arff exact rule) OR (zipm outcome ok and zipm read >= 1 member). fb ok-but-short on a zip is not a failure (zipm supplies all rows); count it as info counter info_zip_fb_short_<side> when fb rows + 1 < indep_member of the fb-selected member.
- The ruling-4 invariant: for HOLD, a reader whose row count is below the independent count must never be the sole key source; with the strict S4 check a record whose only sources are short is rc_short -> STOP_hold_reader_rowcount_short.

## S5. Independent counts (must be independent code in det5 and verify4)
- det5 side: csv-module based. For a text (file or member): if the S2 mode is ws: count of non-blank lines. Else: delimiter = "\t" for .tsv else csv.Sniffer().sniff(first 65536 chars).delimiter (fallback ","), count csv.reader records having any non-blank cell (same as today's _independent_rowcount, refactored to accept text).
- verify4 side: byte state machine (existing _v_byte_logical_records) for delim mode; non-blank line count (existing _v_nonblank_line_count_bytes) for ws mode. verify4 decides ws mode with its own code.
NOTE: if the det5 and verify4 counts disagree on a real file, that shows up in the pre-scan as a disagreement; do not try to hide it.

## Tests required (both slices, each in its own new test file)
- zip with 3 text members of different delimiters, one nested zip with a csv, one .csv.gz member, one .xlsx member (monkeypatch the sheet reading function to return a fixed table), one .names nontab member: every text/sheet member keyed (keys of every member present in the HOLD key set), labels as specified, counters correct.
- whitespace headerless member with 10,800-style shape (e.g. 50 numeric rows of width 20 + 3 rows of width 22 with tabs) -> pad rows == 53 == indep -> OK; same file with one row silently lost by a mocked fb -> fb short info counter, no STOP.
- exact rule: a member where tol rows + header = indep - 1 -> text_short -> HOLD STOP (reader_fail) and TRAIN family drop.
- zip at depth 4 -> zip_too_deep failure -> STOP.
- Ruling 4: csv where mocked BB.read_w2 returns indep-1-3 rows, tbl raises ValueError(_TBL_WIDTH_MSG) and tol fails -> STOP (reader_fail or rowcount_short); same with tol ok and full pad rows -> no STOP and keys include the rows w2 dropped; csv where every reader returns indep-1-1 rows (inside the OLD slack) -> now STOP_hold_reader_rowcount_short.
- parquet maxrows = metadata - 1 -> short (strict).
- determinism: running twice gives identical keys and counters.
- sheet member with openpyxl unavailable (monkeypatch the import) -> zipm failure -> HOLD STOP; .rar member -> archive_unsupported -> HOLD STOP; readme.txt member -> doc, not keyed, no STOP; noext binary member -> nontab, no STOP; .dat binary member -> text_binary -> STOP.
