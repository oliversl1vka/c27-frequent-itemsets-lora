# D011-45 — canary plant artifact outage: retention raise + one deterministic re-plant (4 Nov 2026)

Ruling (Research, under Oliver's standing order and his 01:22 CET [pt114u] order to proceed nonstop; D011-37 §3 allows a
second plant only with a new Research ruling — this is that ruling): the expired plant artifact is an OUTAGE, not a FAIL;
run-13 consensus stands. Do (c) + (a) (and persist plant files as release assets, covering (b) for future runs).

## Part A (before the re-plant)
### (c) retention — REFUSED by the API, recorded
- Before = after: c27-ctl-oliver/c27-vault {"days":1,"maximum_allowed_days":1}; c27-ctl-oliver/c27-ctl {"days":1,"maximum_allowed_days":1}.
- Org GET/PUT orgs/c27-ctl-oliver/actions/permissions/artifact-and-log-retention: 403 (needs org admin / admin:org; the Hub gh
  token has gist, read:org, repo, workflow). Repo PUT days=30: 409 "limited by the organization to 1 days".
- Free tier: org plan "free"; artifacts 0 (0 bytes) and caches 0 on both repos; org billing usage Nov 2026: no usage items.
- Consequence: the chain runs under the 1-day constraint (re-plant -> verify -> g2g3-test -> g2-receipt -> downloads, one session).
  Oliver can raise the org cap himself (org Settings -> Actions -> General -> Artifact and log retention); not required now.

### Design + consult
- Design: vault-staging/d011_45/DESIGN_replant.md (+ executor draft canary-plant.draft.yml).
- Consult g2v5_sonnet_d045_cc_20261104 (Claude Code, served model claude-sonnet-5-5 only, effort high, one call, lock consumed):
  APPROVE_WITH_CHANGES. Prompt/result: audit/consult/g2v5_sonnet_d045_cc_20261104_prompt.md / .json / .md.
  Q1 sound (same pinned script + byte-identical addendum => same seed stream => same expected_flagged and nonce).
| item | disposition |
|---|---|
| MUST 1 VAULT_AGE_KEY <-> recipient preflight | canary-keycheck.yml (no seed, repeatable) run before the re-plant; recipient sha d0603049… pinned in the plant step |
| MUST 2 rehearsal in a scratch repo | private scratch repo oliversl1vka/c27-canary-rehearsal with a dummy seed and throwaway age key (results in Part B); actionlint 1.7.7 clean |
| MUST 3 re-run hole | `[ "$GITHUB_RUN_ATTEMPT" = 1 ]` first guard line |
| MUST 4 scripted pre-verify precondition | readiness script: plant run completed/success, canary-plant artifact present and unexpired, numeric id, flagged 9, actor oliversl1vka, ref main; dispatch within the same session |
| SHOULD python3 -I, set -euo pipefail, explicit lines, if-no-files-found error | applied |
| SHOULD exclude skipped runs | not applied (kept strict, fail-closed) |
| SHOULD concurrency, total_count == 2 | applied |
| SHOULD count only seed-step runs | not applied (complexity; rehearsal covers pre-seed bugs) |
| SHOULD persist --target $GITHUB_SHA, step-level continue-on-error | applied |
| SHOULD pin more of the original commitment | answer_sha256 not recoverable (original log + artifact expired; searched Hub/box); n_train_items 40 / n_hold_items 35 (recorded in run-13 docs) pinned |
| SHOULD D011-45 content | canary-plant.yml changes (new sha recorded in Part B); no pin file hashes canary workflows. Pre-stated: an addendum mismatch or any re-plant failure => canary UNVERIFIED, no further plants, no marker |
| SHOULD capture verdict immediately | verdict line + canary-verdict artifact hashed and committed in the same session |
- Build: Composer 2.5 via cursor-agent (brief /workspace/c27_builds/t5_d045_replant.md): vault-staging/d011_45/.github/workflows/
  canary-plant.yml + canary-keycheck.yml; tools/make_vault_pins.py reads canary from plan pins (output byte-identical at the
  current plan pins); tests/g2/test_d045_replant.py (18). Composer ran tests/g2 + tests/h1render: 640 passed, 1 skipped.

### Pre-registration amendment (written before the re-plant)
- The D011-37 §3 rule stands, with plant_run_id := the re-plant run id (recorded in Part B before canary-verify), flagged 9,
  detector_ref unchanged. PASS = "CANARY PASS". FAIL = no marker, no retry, no further plant, run-13 consensus void.
  Re-plant refused/mismatch, or an outage before the compare = UNVERIFIED: stop, report, no retry.
- The executor stays blind to the planted count (only hashes, ciphertext and PASS/FAIL are ever printed).

## Part B: rehearsal result and new blocker (04 Nov 2026, ~02:00 CET)

### MUST 2 rehearsal: all checks PASS
Scratch repo: oliversl1vka/c27-canary-rehearsal (private, dummy seed, throwaway age key). Record: audit/d045/rehearsal_result_20261104.txt; script: audit/d045/rehearse.sh.
- Pinned action shas resolve (checkout 11d5960a, upload ea165f8d, download d3f86a10).
- keycheck 41749648928: success, KEYCHECK OK line present.
- cof-probe 41749692840: success (job-level continue-on-error works).
- Original plant 41749728758: success. The Hub-local regeneration equals the runner addendum.
- Mismatch run 41749793121 (zero sha): failure, "mismatch" line present, 0 artifacts. Rerun as attempt 2: failed at the once-only guard.
- Correct re-plant 41749898331: success, artifact present, persist job success. Release carries canary_addendum.json, canary_answer.age and canary_commit.json. Addendum and commit equal run A's.
- Second re-plant 41749963013: refused at the guard.
- canary-verify 41749990506: success with the PASS line. A second verify (41750031371) was refused.
- Dummy key and seed shredded (only the public recipient is left).
- Final workflow files: canary-plant.yml d0ba26c1d690b7c4bfe8d672b7c3d160d4c3e6c590061c975b2d5c034bab0c65, canary-keycheck.yml 6235610f8db762af724706b903ec69cbf24d0b7d0d81771a241b980b678adb27.

### STOP before any real vault change: downstream TEST artifact expired
Downstream inputs were checked before the once-only re-plant. g2g3-test (vault-staging/d011_37 g2g3-test.yml) runs `actions/download-artifact` on `test-sample-<sample_c27_sha>` from run 40181879863 (25 Oct). Under the org's 1-day cap that artifact is long gone (the repo's artifact list is empty). test-sample itself is once-only and depends on the assign-split artifact from run 40181590067, which has also expired. No copy of test_cases.age, test_reserve.age or test_candidates.vault.age exists on the Hub or the box (find over ~ and /tmp).

So the chain cannot finish "all within the retention window". Running the re-plant and canary-verify now would spend both once-only actions on a verdict whose artifact and log (both needed by g2g3-test) expire before g2g3-test can ever run. Fail-closed: no vault push, no keycheck, no re-plant, no canary-verify, no pin change. The vault is untouched (main 8152e86). The once-only budget is intact: plant re-plant 0/1, canary-verify 0/1.

Research has to rule on the TEST input before the chain can resume. Options:
1. Oliver raises the org's artifact and log retention cap (Settings → Actions → artifact and log retention, up to 90 days on free private repos; $0). This alone does not bring back the expired test-sample artifact.
2. A deterministic re-run of assign-split and test-sample under the same frozen salts, with an output-hash identity check against the recorded aggregates (manifests/test_sample_summary.json 44046af8…, and sha256 lines in the run-40181879863 log if they are still readable). The ciphertext will differ (age is randomised), so the identity check has to run on the plaintext inside the job. This needs a once-only-guard amendment like D011-45(a), and a consult.
3. Change g2g3-test and canary-verify so they persist to and consume from releases instead of run artifacts, keeping the same hash pins.
Recommendation: 1, then 2 with release persistence (3) for every hand-off, then resume the D011-45 chain unchanged from the vault push.
