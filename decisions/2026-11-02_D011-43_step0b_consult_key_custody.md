# D011-43 — step 0b, consult d043a dispositions, key custody (2 Nov 2026)

Owner request [pt106u] (09:39 CET): catch up and finish the planned work before 8 Nov; Mac no longer used; box + Hub only.

## 0b sources
- cosign v2.4.1 linux-amd64 sha256 8b24b946… = official cosign_checksums.txt line; independently verified (consult MUST 5) by
  OpenSSL against cosign-linux-amd64.sig with release-cosign.pub, which is byte-identical to the copy in the sigstore/cosign repo
  (audit/d043/cosign_provenance.json).
- age v1.3.2 linux-amd64 tarball sha256 cbe24006… from the release; checked on the Hub before encryption.
- Actions pinned via the GitHub API: checkout v4.4.0 -> 11d5960a…, download-artifact v4.3.0 -> d3f86a10…,
  upload-artifact v4.6.2 -> ea165f8d… (tag refs resolved through the API, annotated tags dereferenced).
- cosign keypair generated on the Hub (~/.c27/, mode 600 key + password; never printed). cosign.pub escrowed at
  vault-staging/d011_37/escrow/cosign.pub (sha256 4babfe4b…).

## Consult
- First id g2v5_sonnet_d043_cc_20261102 was a NULL call: the wrapper's input redirect failed on a relative path, the model was
  never reached (rc=1, empty input), lock consumed. Disclosed here; no result exists.
- g2v5_sonnet_d043a_cc_20261102 (Claude Code, claude-sonnet-5-5, effort high, single call): APPROVE_WITH_CHANGES.

| item | disposition |
|---|---|
| MUST 1 giant fk forced into rehash selection | fixed: g2g3_rehash forces family_key(UNITS_TRAIN_DET.giant_family_id) whenever units_train is given (required iff header has units_train_sha256); pass requires giant bundle case set == reproduced set, non-empty |
| MUST 2 bind chain to header | fixed: validated units_train sha == header.units_train_sha256 and sha(UNITS_TRAIN_DET.json) == header.units_train_det_sha256, else refuse |
| MUST 3 acceptance + negative control | fixed: report carries n_units_train_giant_lines / n_giant_bundle_cases / n_giant_repro_cases; chain step 2b_negctl re-runs the rehash on two tampered copies of the real bundle (one giant case hash flipped; one giant case deleted) and requires both to fail. Unit tests for both tamper modes. |
| MUST 4 key custody | fallback chosen (owner asked the executor to generate the key): after the Hub gh login the executor sets COSIGN_KEY/COSIGN_PASSWORD from the Hub files, then shreds ~/.c27/cosign.key and ~/.c27/cosign_password. Residual risk: the executor had the private key between generation and shred, so the receipt signature does not prove the executor could not sign; it binds content only. Needs Oliver's countersign. Preferred alternative (Oliver generates the pair himself) stays open: it only changes cosign_pub_sha256 -> re-pin; 3b is unaffected. |
| MUST 5 cosign provenance | fixed (above) |
| MUST 6 re-pin after fixes | done: vault pins regenerated with --plan-pins at this commit; vault tests + full suite re-run |
| SHOULD refuse --units-train-check without --units-train | fixed + test |
| SHOULD single drop_p | fixed |
| SHOULD workflow cosign sha == plan pins; remove vacuous guard | fixed: guard removed; tests/g2/test_d043_workflow_pins.py asserts COSIGN_SHA256 / COSIGN_PUB_SHA256 == plan pins, escrow pub sha == pin, all `uses:` pinned to 40-hex |
| SHOULD workflow checks escrow cosign.pub sha | fixed: g2-receipt sha256-checks vault/escrow/cosign.pub before verify-blob |
| SHOULD Action tag v4.4.0 | re-checked: the API resolves actions/checkout tag v4.4.0 to 11d5960a…; kept |
| SHOULD synthetic product brand-unit test | deferred (open-unit path covered; product units go through the same producer function) |
| SHOULD document scope | the rehash re-derives the data path with the same code; it does not independently validate the producer's logic |

## 3b on an unpushed sha
No box/Hub credential can push research/day0 (inventory without values: Hub CTL token sees only c27-ctl; ops token sees none;
cursor-github MCP is read-only on c27). stage_3b.sh gained ALLOW_UNPUSHED=1 (sha must fast-forward the known origin tip;
recorded as "unpushed": true in expect.json). The same sha is pushed unchanged (ff) after Oliver's Hub gh login, before g2g3-test.

## Owner choice on key custody (MUST 4)
Oliver, 2 Nov 2026 23:27 CET (Prague), owner message [pt107u]: "set the key up yourself if you can please and double check its
done correctly please." = option B (fallback): Research sets COSIGN_KEY / COSIGN_PASSWORD on c27-ctl-oliver/c27-vault from the
Hub files (stdin, never printed), confirms both via the API, then shreds the Hub key + password. Verification evidence (hashes
only): audit/d043/key_verify.json. Secrets not yet set: the Hub gh login does not exist yet (staged:
~/c27_ops/d43/set_cosign_secrets.sh, run from ~/c27_ops/d43/post_login.sh).
This is a choice of option B, NOT a countersign.

## Shred deferral (Research, 2 Nov 2026 23:36 CET)
Research decided: set_cosign_secrets.sh does NOT shred the Hub key/password after setting the secrets. The shred happens only
after the first g2-receipt run produces a signature that verifies with the escrowed vault cosign.pub (shred_after_receipt.sh,
hash-only shred receipt). Reason: the API cannot read secret values back, so an immediate shred could leave an irreversible
bad-secret state (new keypair + re-pin). Residual: the key stays on the Hub (mode 600) until that verification.
Hub gh login by Oliver at 23:36 CET (oliversl1vka; scopes gist, read:org, repo, workflow).

## Countersign status (SIGNED, 4 Nov 2026)
- D011-37 §2: SIGNED
- D011-38 §3: SIGNED
- D011-39 (waiver #10, deviation #8, partial independence #11): SIGNED
- D011-43 (MUST 4 fallback residual risk + unpushed 3b): SIGNED

Countersign (Oliver), 4 Nov 2026 01:22 CET (Prague), owner message [pt114u], verbatim:
"I countersign D011-37 §2, D011-38 §3, D011-39 and D011-43 please follow through fully and autonomously working nonstop to get as much work done as we can without doing duplicite or incorrect work"
Follow-through record: decisions/2026-11-04_D011-44_countersign_followthrough.md
