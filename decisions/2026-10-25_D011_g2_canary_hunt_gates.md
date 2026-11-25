# D011 — G2 route, automated blind canary, cross-family hunt, gate delegation (ruling 10:47 CET; executed by Research under Oliver's standing order)

Oliver's gate items are decided by Research and logged as such. Disclosed as automating Oliver's role.

## D011-1 G2 deterministic checks
- Code: src/g2/g2_det.py (Hub; aggregates only). HOLD = unforced families that are neither TRAIN nor PILOT, as one unmarked set.
  TRAIN-side = forced TRAIN + assigned TRAIN + PILOT (PILOT is filtered too, because the P2/P3 re-check trains on it).
- Input on the Hub: ~/c27_data/vaultart/train_pilot_assigned.json (sha256 0c6615fc…), derived from vault run 40181590067
  assignment_public.json (f56aec75…). It holds the TRAIN and PILOT lists only. The full assignment file was not uploaded to the Hub
  (Auto-review blocked that; the reduced file is the lower-exposure route and follows AP-1).
- Keys (plan §3.3): product identity (record id; GTIN as digits with leading zeros stripped, ≥7 digits); exact normalised ingredient
  set for ≥3 items, on the capped and the full row; open tables: full canonical row (sig.norm per cell), on both the raw table and
  the prepped (rendered) table. Rows with ≤2 non-missing cells are vocabulary (counted, not keys).
- Hard stops (cannot be filtered): a record in both sides; a whole-table canonical hash shared between sides; a HOLD record in the C26
  blocklist exclusions; a HOLD open table whose canonical hash is in the C26 blocklist; a HOLD DSLD record touched by the D-15 purge.
- Filter: TRAIN-side products and open-row keys that share a HOLD key are dropped (~/c27_data/g2/trainside_filter.json, mode 700).
  An independent second pass on the filtered TRAIN-side must find 0 shared keys.
- Not covered here, stated in advance: HOLD-vs-HOLD collisions on rendered case rows and near-duplicate cases need rendered cases
  (DEV/DEV2 at H1-render; TEST inside the vault at `g2g3-test` before TEST mode). They are run at those points.

## D011-2 Blind canary (automates Oliver's manual plant)
- Vault workflows canary-plant / canary-verify (c27-vault main e77aa81; both once-only, actor/ref guarded).
- Seed: vault-only secret CANARY_SEED, generated with `openssl rand -hex 32` piped straight into `gh secret set`. Never echoed, never seen by agents.
- The plant writes synthetic items only (no real rows): leak pairs (open rows equal under norm after case/space/quote changes;
  ingredient sets equal after reorder/case/spacing changes; GTINs equal after leading-zero changes) and decoys that must NOT be flagged
  (vocabulary rows, 2-item lists, near-miss rows and sets, short GTINs, train-only items). They go into COPIES of both sides (src/g2/g2_canary.py).
- The answer is encrypted to the vault recipient only. canary-verify reveals PASS/FAIL only.
- Dry run with a throwaway seed on the box: expected 12, detector flagged 12.

## D011-3 Adversarial leak hunt and cross-family canaries
- Cursor cloud agents, model `grok-4.6` (effort high, fast false, included usage, no new spend). A different family from the data builder. Disclosed.
- Inputs: c27 code, manifests and aggregates only. Never TEST rows or ids; c27 holds none (AP-1).

## D011-4..6
- G2 passes only when D011-1, D011-2 and D011-3 all pass. Then PC-AD. Then the P2/P3 re-check on real PILOT (GPU0).
- No R0-s1 before H1-render, H1-solve and G4a. Research decides those in Oliver's place, with the plan's reviewer setup.
  If the plan's reviewer model is out of quota, the review is queued (no reviewer swap), the quota is checked every few hours, and each wait is logged.

## D011-7 P3 stays behind H1-render (ruling 11:07 CET; fail closed)
- Plan §0 item 27 and §8: H1-render "blocks all real-data training". The P2/P3 re-check on real PILOT is a real-data training run, so it waits for H1-render, not only R0-s1.
- Named cause: D011-5 put P3 straight after G2 and PC-AD. Preventive check: before any GPU training launch, list the plan §8 gates that block it and require each to be logged as decided.
- PC-AD on real PILOT is inference only (served merged checkpoint, teacher-forced), so it is not blocked by H1-render.

## D011-8 H1-render preparation (Research in Oliver's place, plan reviewer setup)
- Cases: 30 DEV cases drawn with the frozen sampler draw() and the fixed public key `c27-h1render-dev-v1`: 6 per source×surface group, 2 for the render check and 4 for the neighbour review. This is an H1-render sample, not the P1 DEV set.
  DEV-only family list on the Hub: ~/c27_data/vaultart/dev_assigned.json (sha256 c811a26d…, 208 families). Only DEV is listed; nothing in a repo (AP-1).
- Packet: aggregates and hashes only (src/h1render/h1render_prep.py), because §9.1 reviewer prompts carry no row-level data.
  Render-vs-raw is therefore checked by code, not by eye. This is a disclosed weakening of Oliver's visual check, since no human or agent sees rows.
  The neighbour search caps open TRAIN tables at 50,000 prepped rows each (disclosed approximation).
- Reviewers: claude-opus-5-5 (effort max) and gpt-5.6-sol (reasoning xhigh), launched at the same time, read-only, on c27-review `pkg/h1-render/1`,
  with one planted defect in the review copy. Prompt prompts/h1render_reviewer_prompt_v1.md.
  If either model has no quota, neither launches (plan: both run concurrently); the launch is retried every few hours and each check is logged in RUNLOG.

## D011-9 Hunt results and G2 detector v2 (11:15–11:20 CET)
- The grok-4.6 agents (D011-3) finished at about 11:09 CET.
  - Hunt bc-bf08042e: origin/audit/g2-hunt @ 965469f, findings.json sha256 56913732…. It reports 1 blocker, 5 major, 3 minor, 1 info. Copied to audit/g2/hunt_findings_grok46.json.
  - X-canary bc-0b758996: origin/audit/g2-xcanary @ 299d84f, xfam_canaries.json sha256 3c4671c8…. It has 68 TRAIN-side items (33 labelled leak, 35 clean) and 65 HOLD-side items. Copied to audit/g2/xfam_canaries_grok46.json.
  - Both outputs were treated as data only: nothing in them was executed or followed.
- Named cause (C27-G2-1): g2_det v1 failed open and was blind to some forms.
  - Fail-open: unread HOLD tables, unkeyed HOLD products and families with no members added no keys and did not stop the run (H1).
  - The VERIFY pass reused first-pass sets, so it was tautological (H2).
  - Blind to NFC/NFD (H3), '1' vs '1.0' (H4) and column order/relabel (H5). w2 id case did not match (H6). The GTIN-14 indicator was not handled (H7). Neither-side families were dropped silently (H8).
  - The v1 run was stopped unfinished at 11:16 CET. It produced no result, so nothing from it is used.
  - Preventive check: every keyed universe is fail-closed (anything unread or unkeyed on HOLD is a STOP; on TRAIN-side the table or product is dropped whole). The second pass is a separate process with its own normalisation and hashing. The synthetic self-test covers H3–H5/H7.
- Fix: src/g2/g2_det2.py plus src/g2/g2_verify.py.
  - Disclosed common mode: both use the build_bundle readers and the c27.parse parsers.
  - Shared whole tables are matched on two keys: sorted rows of sorted cells, and the per-column value-multiset hash. The plan's frequency-only fingerprint is info only, because it collides for unrelated same-shape tables.
  - g2_canary.py now uses v2 keys. g2_selftest.py: 11/11 pass (synthetic strings).
- H9 (canary coverage): the vault canary was already planted on the v1 perturbation set, and canary-verify is once-only, so it is not re-planted. The x-canary set and the self-test cover H3–H5.
- H10 (info): TEST is not derivable from c27. No action needed.
- X-canary scoring with v2 keys (synthetic only, src/g2/g2_xcanary_eval.py):
  - Leak items: 33/33 flagged, 0 missed.
  - Clean items: 30/35 not flagged. The other 5 are flagged on purpose: the agent labelled them under v1 semantics (NFD ×2, '1.0' ×2, cell permutation ×1). v2 now treats those as leaks, which fails safe.

## D011-10 Second adversarial hunt on v2 (ruling 11:21 CET)
- G2 now also requires a second grok-4.6 adversarial hunt on g2_det2/g2_verify (prompt prompts/g2_hunt2_prompt.md), run while v2 executes.
- G2 passes only with 0 blocker and 0 major findings, or with each one fixed and re-run (the detector, then the hunt as needed).
- Full G2 pass criteria: det2 STOPs all 0; verify VERIFY_* all 0; blind canary-verify PASS; x-canary 0 missed leaks on the real HOLD keys; hunt 2 clean. Then PC-AD.

## D011-11 Hunt 2 results and G2 detector v3 (11:41–11:46 CET)
- Hunt 2 (grok-4.6, bc-66cce6e2): origin/audit/g2-hunt2 @ 02b4754, findings sha256 a81539b7…, copied to audit/g2/hunt2_findings_grok46.json. 0 blocker, 5 major, 5 minor, 2 info. Under D011-10, v2 fails; each major is fixed below and re-run.
  - V1 (major): HOLD prep failure was not a STOP, and prepped TRAIN rows could miss the filter. Fix: HOLD prepped keys are taken from units.jsonl itself (the exact render input). STOP_hold_units_tables_short fires if a HOLD family has fewer units tables than records the bundle's own reader chain can read and prep. The open filter is family-level: a TRAIN-side open family is dropped whole on any shared raw or prepped row key, or any unread record.
  - V2 (major): verify had no table keys and returned 0 by construction for skipped tables. Fix: g2_verify2 has its own table keys (VERIFY_shared_table_after), plus VERIFY_hold_open_unread, VERIFY_family_neither_side and VERIFY_trainside_open_unread_kept. It imports nothing from g2_det*.
  - V3 (major): flags were not enforced. Fix: both scripts exit 1 unless every STOP_* / VERIFY_* is 0, with all names initialised to 0. run_g2v3.sh writes the G2V3_DET_VERIFY_PASS marker only after reading both flags back with a matching nonce and filter sha. h1render_prep refuses to run otherwise.
  - V4 (major): stale or partial outputs. Fix: a fresh run directory per run (det3 refuses a non-empty OUTDIR), a run nonce in every file, and tmp + fsync + os.replace writes.
  - V5 (major): the h1render port was incomplete. Fix: TRAIN-side neighbours are read from units.jsonl for kept families only; ids are str-coerced; the script requires both G2 results to PASS from one run.
  - V6 (minor): own path map with casefold keys, never overwritten, w1/w1b/w2 kept as parallel paths.
  - V9 (minor): thousands commas unify in both passes.
  - V10 (minor): verify uses casefold.
  - V12 (minor): g2_canary docstring corrected.
  - V7 (minor): HOLD products with fewer than 3 ingredients and no GTIN are counted as info_hold_products_vocab_only and are not a STOP. Plan §3.3 treats rows of ≤2 items as vocabulary, so they carry no leakage key.
  - V8 (minor): the self-test now covers vocab-only whole tables and thousands commas (13/13 pass). The vault canary is not re-planted (D011-9).
  - V11 (info): the C26 table check keeps the C26 sig canon, because the C26 tables cannot be re-hashed (restricted). Residual channel disclosed.
- v2 run stopped unfinished at 11:43 CET; it produced no result. v3 launched 11:45:35 CET (hub/run_g2v3.sh, run dir ~/c27_data/g2/run_20261025_114535).
- Hunt 3 (grok-4.6) runs on v3 while it executes. G2 needs hunt 3 with 0 blocker / 0 major, or each fixed and re-run.
- Named cause C27-G2-2: fixes for hunt 1 were partial (filter at row level against a re-derived prep; flags not enforced).
  Preventive check: each finding gets a test (self-test or counter), and every gate flag is enforced by exit code and read back by the runner.

## D011-12 Convergence rule for the G2 hunt loop (ruling 11:47 CET)
- Monotone strictness: a fix for a reported issue must never widen what passes. Each fix must be at least as strict as the code it replaces: no STOP removed or loosened, no key coarsened in a way that drops matches, no filter narrowed. Every fix note states why it is at least as strict.
  - v1→v2→v3 audit against this rule:
    - v2 added STOPs and keys.
    - v3 is stricter in three ways: it filters whole families instead of single rows, it adds units-table keys and the units-short STOP, and it enforces exit codes.
    - The one exception is the v2 frequency-only table fingerprint. It was info only and never a STOP, so dropping it widens nothing.
- Hunt cap: hunt 3 runs on v3. If hunt 3 finds a blocker or major, those are fixed in v4 and hunt 4 runs on v4.
  If hunt 4 still finds any blocker or major, Research stops G2 and reports it to Oliver as a blocker. There is no hunt 5.

## D011-13 Hunt 3 results and G2 detector v4 (12:05–12:10 CET)
- Hunt 3 (grok-4.6, bc-5fc42773, branch audit/g2-hunt3, on 9f9a7b8): findings sha256 b5f60b51…, copied to audit/g2/hunt3_findings_grok46.json. 0 blocker, 2 major, 6 minor, 2 info. Under D011-10/12, v3 fails; v4 fixes below; hunt 4 is the last hunt.
  - V1 (major): HOLD prepped keys came only from units.jsonl, and the units-short count used the bundle reader chain only. Fix: det4 and verify3 each re-run prep_table on every reader result on every parallel path for HOLD (and TRAIN-side) open records and add those prepped row and table keys; the units.jsonl keys and STOP_hold_units_tables_short are kept as they were. Strictness: only adds keys; no STOP removed.
  - V2 (major): "1,5" vs "1.5", space/NBSP/thin-space thousands, and U+2212 minus did not unify. Fix: minus variants map to "-", space thousands are removed, and every row, table and ingredient key is computed under both number conventions (US = the v3 behaviour, EU = "." thousands / "," decimal); both keys are kept. Strictness: a superset of v3 keys (self-test "v3 keys kept").
  - V6 (minor): run_g2v4.sh exits 1 unless PASS; the PASS marker is fsynced; verify3 adds VERIFY_det_not_pass. h1render_prep also requires the marker file. Strictness: adds checks.
  - V8 (minor): STOP_family_both_sides is kept, and STOP_tpa_conflict is added (an id in both TRAIN and PILOT, or assigned against its forced side). verify3 adds VERIFY_tpa_conflict, VERIFY_hold_family_no_members, VERIFY_hold_c26_excluded_records and VERIFY_hold_dsld_purge_touched. Strictness: adds checks.
  - V3 (minor), canary has no table keys: not changed. The vault addendum has no tables, so this is a test-coverage gap, not a pass criterion. Disclosed.
  - V4 (minor), GTIN read only from upcSku/gtinUpc: not changed. These are the only GTIN fields in the C27 product schema. Disclosed.
  - V5/V7 (minor), h1render's DEV trace uses the bundle reader chain: kept on purpose, because that chain produced units.jsonl, which is the render input. det4 itself uses its own parallel paths.
  - V9/V10 (info): the C26 canon residual and the common-mode risk are disclosed as before.
- Self-test 19/19 (adds "1,5", U+2212, NBSP, EU thousands, EU ingredients, US-superset). The x-canary with v4 keys still flags 33/33 leaks, and the same 5 deliberately stricter clean items.
- v3 run stopped at 12:09 CET while det3 was still running; it produced no result. v4 launched 12:09:49 CET (hub/run_g2v4.sh, run dir ~/c27_data/g2/run_20261025_120949).
- Hunt 4 (grok-4.6) runs on the v4 commit once it is pushed (the Mac push path was offline from 12:07 CET). Per D011-12: any blocker or major in hunt 4 means G2 stops and is reported to Oliver as a blocker.
- Named cause C27-G2-3: number formats were normalised for one locale only, and HOLD keys depended on a single reader chain. Preventive check: multi-convention keys with a superset self-test, and a re-prep on all paths in both passes.

## D011-14 Hunt 4 results: G2 STOPPED, blocker reported to Oliver (12:38–12:45 CET)
- Hunt 4 (grok-4.6, effort high, bc-07a59a2d, on e82ca83) finished at 12:38 CET. Findings sha256 5026867e…, copied to audit/g2/hunt4_findings_grok46.json (the agent's branch is cursor/c27-g2-hunt4-68d1 / audit/g2-hunt4). Result: 0 blocker, 2 major, 4 minor, 2 info.
  - V1 (major): v4 applies the space/NBSP thousands rule before whitespace collapse. So "1  000" (two spaces) or "1<TAB>000" no longer matches "1 000", although v3 matched them. That violates D011-12: v4 is not a superset of v3, and both passes share the miss.
  - V2 (major): minus variants are mapped to "-" before the missing-token filter. A cell that is only U+2212 or a dash becomes missing, so a 3-cell row that v3 keyed gets no key in v4. Both passes share the miss.
  - Research reproduced both on the Hub at 12:42 CET with the shipped code. V1: det3 rows match; det4 and verify3 rows do not. V2: det3 gives 1 key; det4 and verify3 give 0.
  - Minors: V3, U+2010/U+2011 hyphens and apostrophe thousands. V4, the canary has no table hashes, and the self-test has no v3-superset oracle for these cases. V5, units-short need still comes from BB.open_paths, and nprep==0 is not a STOP. V6, verify has no units-short or C26-table recheck. Info: V7 (C26 old norm) and V8 (common mode).
- Under D011-12 (the hunt cap): hunt 4 found majors, so G2 is STOPPED and reported to Oliver as a blocker. There is no hunt 5 and no v5 without his ruling.
- The v4 Hub run was stopped at 12:44 CET while det4 was still running; it produced no filter, no result and no PASS marker. Fail-closed effects: H1-render prep and PC-AD v4 both refuse without a G2 v4 PASS. P3 and R0 stay blocked.
- Named cause C27-G2-4: the v4 strictness claim was checked only on the well-formed pairs it was designed for. There was no v3-vs-v4 key-superset oracle over adversarial cells, so two fixes narrowed keys.
  Preventive check: any future detector version must pass a superset oracle in the self-test, asserting keys(new) ⊇ keys(old) on a fuzz set (whitespace variants, dash-only cells, unicode minus/hyphen variants, separators). Simplest compliant design: emit old-version keys in addition to new ones.

## D011-15 G2 v5 and model roles (decided by Oliver, 2026-10-26 21:25 CET)
- (a) G2 v5 is approved. Research proceeds fully and autonomously and does not ask Oliver for permission.
- (b) All build and orchestration work goes through the Cursor CLI on the box: `cursor-agent -p --trust --model composer-2.5`. No Cursor cloud agents (that usage is used up).
- (c) For important design decisions, Research consults Claude Sonnet 5.5 at high effort (`claude-sonnet-5-5-high`) before Composer builds. Every consult must explicitly ask which C25/C26 mistakes the design could repeat.
- (d) When everything passes, Claude Opus 5.5 (`claude-opus-5-5-high` or higher) does a full final verification pass. Research proceeds only on consensus.
- Quota: Oliver confirmed that Sonnet and Opus both fail through the CLI with a usage limit that resets on 2026-11-19. No substitute models are used and no spend limit is turned on. The Sonnet consult is queued as PENDING_QUOTA. Research tries it once, with a single call, before each major step, and carries on if it errors.
- The v5 build follows D011-14, and the design is in design/G2_v5_design_brief.md: union of the v3 and v4 keys, a key-superset fuzz oracle, fixes for hunt-4 minors V3–V6, and per-record progress logging with time and memory limits. Research reviews Composer's output (tests, self-test, x-canary) and runs v5 once on the Hub.
- The result is marked G2-v5 PROVISIONAL_PASS or FAIL. G2 becomes PASS only when the Sonnet consult and the Opus final pass agree (after quota returns on 2026-11-19).
- Deterministic work after G2 (PC-AD and H1-render packaging) may be built and dry-run against PROVISIONAL. It must not render real-data outputs or touch GPU training until G2 is PASS. Where a G2 guard blocks a dry run, an explicit PROVISIONAL dry-run mode is added that writes nothing under the real output paths; the guard itself is not weakened.
- c27 pushes: use the box push credential (/home/box/.c27/gh_box_push.env, via GIT_ASKPASS, fast-forward only) only if that file exists; otherwise push through the Mac.
- Hunt-cap note: D011-12 forbade a hunt 5 without Oliver's ruling. D011-15 approves v5. The adversarial review of v5 is the Sonnet consult plus the Opus final pass, not a grok-4.6 cloud hunt.

## D011-16 (2026-10-26 23:16 CET, Research executor; build by Composer 2.5 via CLI; Sonnet/Opus PENDING_QUOTA)
- v5 built per D011-15 and reviewed in 7 Composer rounds. Named causes: C27-G2-5 (liveness bug introduced by my round-2 instruction: dropping dead-pid state let the collector wait forever; fixed with a separate `started` map, wall deadline, real Pool SIGKILL tests), C27-G2-6 (canary import path untested because the local self-test stubs c27.parse; Hub import self-test added), C27-G2-7 (per-record limit applied to the read pool only; a second untimed Pool.map hung run 1; primary checks moved into the timed task, single-pass readers, source check for untimed pools). Round 1 also fixed a fail-open: TRAIN-side column keys were computed only when nprep==0.
- Run 1 hung (stopped, no output). Run 2: G2-v5 FAIL with STOP_hold_open_unread 9 (per-record timeouts, HOLD) and STOP_hold_c26_excluded_records 97. Not PROVISIONAL_PASS; post-G2 prep stays dry-run-only. Next steps need Oliver: diagnose the 97 C26-excluded HOLD records (assignment vs key format) and decide how HOLD records that exceed 900 s are handled (longer limit or a streaming reader; no weakening of fail-closed).

## D011-17 (2026-10-26 23:17 CET; rulings by Research under Oliver's 21:25 autonomy order; executed by Research executor)
Rulings: (1) diagnose the 97 C26-excluded HOLD records (counts/hashes only); real overlap => split-integrity finding, stop and report, no patch; format bug => named cause + test. (2) The 9 records over 900 s: streaming/chunked reader with bounded memory, per-record limit 2700 s; a timeout still counts as a STOP; no record skipped. Build with Composer 2.5 via the CLI; Sonnet tried once before the design change (try 4, 23:19 CET: usage limit, PENDING_QUOTA); then run 3.
Diagnosis result (src/g2/diag/diag_c26_hold*.py, Hub, counts only; overlap-set sha256/16 22006a0957a926ff):
- All 97 come from c26bl/match_result_hubonly.json only; overlap with the authoritative D008 S-2b match_result_final.json = 0 (HOLD) and 0 (train side; train side has 35 hubonly-only records).
- hubonly is the earlier preliminary run (Hub blocklist only: 1,007 C26 tables, read 313/615, unread 302, 1 candidate). final used all/main/hub blocklists (2,774 tables, read 497/615, unread 118, 89 rule-b candidates).
- Of the 97: 88 were UNREAD in hubonly (fail-closed family exclusion), 9 are their family-mates; 0 are candidates (hash matches) in either run. All 97 are in the matcher universe and final read them and found no match. 84 HOLD families, all fully covered by the hubonly exclusion.
- Verdict: NOT real overlap and NOT a key-format mismatch. It is a stale-input check bug. Named cause C27-G2-8: det2..det5/verify2..verify4 union the superseded preliminary matcher output with the final one, so 'unread in a weaker preliminary run' is treated as a C26 exclusion even after the authoritative run read and cleared the record. The split itself was built from final (0 overlap on both sides).
- Fix (narrowing, disclosed; must be confirmed by the Sonnet consult and Opus final pass): STOP_hold_c26_excluded_records counts HOLD records in final's excluded set, plus HOLD records in any family that has a hubonly CANDIDATE (positive match), plus hubonly-excluded HOLD records NOT in final's matcher universe or UNREAD in final. hubonly-only exclusions that final read and cleared become info_hold_c26_hubonly_stale (counted, reported). Test: synthetic final/hubonly files covering each case.

## D011-18 (2026-10-27 00:52 CET) — run 3 FAIL follow-up: true streaming reader (carries out D011-17 ruling 2)
- Ordered by Oliver at 00:50 CET under the 21:25 autonomy order (D011-15). Builds go through Composer 2.5 via the cursor-agent CLI.
- Sonnet try 5 at 00:51 CET hit the usage limit (PENDING_QUOTA). Proceeding as ordered.
- Run 3 (run_20261026_234104): FAIL with STOP_hold_open_unread=1; every other STOP is 0. The remaining HOLD timeout is h12 b119fbb6c9e9: a 152 MiB w1b zip, 15 members, 2217 MiB uncompressed, largest member a 1537 MiB csv.
- Named cause C27-G2-10: round 8 split only the key-hashing into chunks; the readers still materialise whole files and members.
- Scope of the fix:
  - Every file or member at or above STREAM_MIN_BYTES is read in chunks, never in full, including zip members read through ZipFile.open with no extraction.
  - Whole-table quantities are computed exactly, using bounded-memory, disk-backed algorithms where needed: table canon/colset keys, the c26 canon_sha and prep_table.
  - The pandas whole-file dtype inference used by read_text_table on files over 256 MiB must be reproduced exactly. Where exact reproduction is not provable, the stricter superset applies (D011-12 monotone strictness): both forms are keyed.
- Tests:
  - equivalence against whole-table outputs on small tables, with thresholds patched down;
  - a memory bound under RLIMIT_AS;
  - "never loads in full", with read()/read_bytes guarded;
  - speed on a synthetic file of at least 1.5 GiB, on the Hub;
  - the progress done= counter now counts each completion.
- Fail closed is unchanged: a timeout or OOM is a STOP, and no record is ever skipped.
- G2 stays PROVISIONAL at best until Sonnet and Opus reach consensus.
