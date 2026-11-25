#!/usr/bin/env bash
# D011-90 Hub TEST worker step 1: fetch the materialise-test release from c27-vault with the vault's own handoff.py
# (verifies the run is a successful Oliver-dispatched materialise-test on main, the handoff and every asset hash, TOCTOU),
# check the prompts ciphertext against the sha printed in that run's log, and decrypt the TEST prompts (no gold) with the
# worker key into RAM (/dev/shm, mode 600). Prints hashes and counts only.
# Usage: d90_fetch_decrypt.sh <MATERIALISE_RUN_ID> <PROMPTS_CIPHER_SHA256 from the run log "cipher ..." line>
set -euo pipefail
RID=${1:?materialise-test run id}; CSHA=${2:?prompts cipher sha256}
echo "$RID" | grep -Eq '^[0-9]+$'; echo "$CSHA" | grep -Eq '^[0-9a-f]{64}$'
G=~/c27_ops/bin/gh; AGE=~/c27_ops/bin/age/age; K=~/.c27/testmode_worker_age.txt; R=c27-ctl-oliver/c27-vault
HANDOFF_PY_SHA256=f05431d5be263027b34f727d26c249bf9f999bf354462ac3085d47a07a4a0d04
WORKER_RECIPIENT_SHA256=8c52e4006641bb64d97bd1048d674c30336d1dab1ba32065bc8af2b52a102c61
umask 077
[ "$(stat -c %a "$K")" = 600 ] || { echo "REFUSE: worker key mode"; exit 2; }
echo "$WORKER_RECIPIENT_SHA256  $HOME/.c27/testmode_worker_recipient.txt" | sha256sum -c - >/dev/null
D=~/c27_ops/d90/materialise-$RID; mkdir -p "$D"; [ -z "$(ls -A "$D")" ] || { echo "REFUSE: $D not empty"; exit 2; }
$G api "repos/$R/contents/vault-src/handoff.py?ref=main" --jq .content | base64 -d > ~/c27_ops/d90/handoff.py
echo "$HANDOFF_PY_SHA256  $HOME/c27_ops/d90/handoff.py" | sha256sum -c - >/dev/null
GITHUB_REPOSITORY=$R PATH=~/c27_ops/bin:$PATH python3 ~/c27_ops/d90/handoff.py fetch \
  --workflow materialise-test --run-id "$RID" --tag "materialise-test-$RID" \
  --expect materialise_manifest.json,test_prompts.worker.age --dir "$D" --secret-jobs main --repo "$R"
echo "$CSHA  $D/test_prompts.worker.age" | sha256sum -c - >/dev/null
python3 - "$D" "$CSHA" <<'P'
import hashlib, json, sys
d, csha = sys.argv[1], sys.argv[2]; m = json.load(open(d + "/materialise_manifest.json"))
assert m["prompts_cipher_sha256"] == csha, "cipher sha vs manifest"
assert m["worker_recipient_sha256"] == "8c52e4006641bb64d97bd1048d674c30336d1dab1ba32065bc8af2b52a102c61"
assert m["n_prompts"] == 735 and m["cases_sha256"] == "01a60d24c9da6ee22efb9f14a0a41e25716c4847ee449ac9045b8bf7ce9a290b"
assert m["gold_included"] is False and m["fields"] == ["case_id", "surface", "rendered"]
print("manifest OK")
P
S=/dev/shm/c27_test/test_eval; mkdir -p "$S"; chmod 700 /dev/shm/c27_test "$S"
$AGE -d -i "$K" -o "$S/test_prompts.jsonl" "$D/test_prompts.worker.age"; chmod 600 "$S/test_prompts.jsonl"
python3 - "$S/test_prompts.jsonl" "$D/materialise_manifest.json" <<'P'
import hashlib, json, sys
raw = open(sys.argv[1], "rb").read(); m = json.load(open(sys.argv[2]))
assert hashlib.sha256(raw).hexdigest() == m["prompts_plain_sha256"], "plain sha mismatch"
rows = [json.loads(l) for l in raw.decode().splitlines() if l.strip()]
assert len(rows) == 735 and all(set(r) == {"case_id", "surface", "rendered"} for r in rows), "schema"
assert all(hashlib.sha256(r["rendered"].encode()).hexdigest() == r["case_id"] for r in rows), "rendered/case_id"
assert hashlib.sha256("\n".join(sorted(r["case_id"] for r in rows)).encode()).hexdigest() == m["cases_sha256"]
print("prompts OK n=%d (no gold fields)" % len(rows))
P
