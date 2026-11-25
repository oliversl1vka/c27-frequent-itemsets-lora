#!/usr/bin/env bash
# D011-90 Hub TEST worker step 3: seal the three arms' raw outputs + summaries to the VAULT recipient only, write a
# hashes-only manifest into the c27 worktree, then delete every TEST plaintext on the Hub (prompts in /dev/shm, raw outputs,
# eval side files, the worker ciphertext and the worker key) and check that none remain. Prints counts and hashes only.
# Usage: d90_seal.sh <c27 worktree dir>
set -euo pipefail
WT=${1:?c27 worktree}; AGE=~/c27_ops/bin/age/age; T=~/c27_runs/test_eval; P=/dev/shm/c27_test/test_eval/test_prompts.jsonl
VAULT_RECIPIENT=age1278ejp44qcehta7g9cnagevt5f72rd05l7skexhf7p6l7jeefqus60hq0c
echo "d0603049caefb80a37bbc7c351fcc1e54e1d8437d5eb47a283cf6a58c8719b94  $WT/manifests/vault_age_recipient.txt" | sha256sum -c - >/dev/null
echo "d0603049caefb80a37bbc7c351fcc1e54e1d8437d5eb47a283cf6a58c8719b94  $WT/vault-mirror/escrow/vault_recipient.txt" | sha256sum -c - >/dev/null
grep -qx "$VAULT_RECIPIENT" "$WT/manifests/vault_age_recipient.txt"
umask 077
declare -A SRC=([base]=base_B32768 [E4_s1]=E4_s1_20261112_143748_B32768 [E4_s2]=E4_s2_20261116_060321_B32768)
for a in base E4_s1 E4_s2; do   # completeness (pre-registered): n_expected 735, n_missing <= 36 (5%), raw files == 735 - n_missing
  python3 - "$T/${SRC[$a]}" <<'P'
import json, os, sys
d = sys.argv[1]; s = json.load(open(d + "/summary.json"))
raw = [f for f in os.listdir(d + "/raw") if f.endswith("_0.json")]
assert s.get("n_expected") == 735, "n_expected"
assert s.get("n_missing", 999) <= 36, "n_missing > 5%: do not seal; report to Oliver"
assert len(raw) == 735 - s["n_missing"], "raw count"
print(os.path.basename(d), "n_missing", s["n_missing"], "raw", len(raw))
P
done
ST=$(mktemp -d /dev/shm/c27_test/seal.XXXX); mkdir -p "$ST/test_eval"
for a in base E4_s1 E4_s2; do
  mkdir -p "$ST/test_eval/$a/raw"; cp "$T/${SRC[$a]}/summary.json" "$ST/test_eval/$a/"
  cp "$T/${SRC[$a]}"/raw/*_0.json "$ST/test_eval/$a/raw/"
done
tar -C "$ST" --sort=name --owner=0 --group=0 --numeric-owner --mtime='2026-11-22 00:00Z' -cf "$ST/test_outputs.tar" test_eval
mkdir -p "$WT/audit/d090/sealed"
$AGE -r "$VAULT_RECIPIENT" -o "$WT/audit/d090/sealed/test_outputs.vault.age" "$ST/test_outputs.tar"
python3 - "$ST" "$WT/audit/d090/sealed" <<'P'
import hashlib, json, os, sys
st, out = sys.argv[1], sys.argv[2]
def h(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
cnt = {a: len(os.listdir(os.path.join(st, "test_eval", a, "raw"))) for a in ("base", "E4_s1", "E4_s2")}
keep = ("n_items", "n_ok", "n_errors", "n_expected", "n_missing", "run_errors", "wall_s", "throughput_items_per_h", "rungs", "model")
summ = {a: {k: v for k, v in json.load(open(os.path.join(st, "test_eval", a, "summary.json"))).items() if k in keep} for a in cnt}
m = {"kind": "C27_D090_SEALED_TEST_OUTPUTS", "recipient": "vault (manifests/vault_age_recipient.txt, sha d0603049)",
     "tar_plain_sha256": h(os.path.join(st, "test_outputs.tar")), "cipher_sha256": h(os.path.join(out, "test_outputs.vault.age")),
     "raw_file_counts": cnt, "summaries_numeric_only": summ}
json.dump(m, open(os.path.join(out, "TEST_OUTPUTS_MANIFEST.json"), "w"), indent=1, sort_keys=True)
print(json.dumps({k: m[k] for k in ("cipher_sha256", "raw_file_counts")}))
P
# Leak scan before deletion: count files (outside RAM) containing any of 5 prompt fragments. Counts only.
python3 - "$P" > "$ST/frags.txt" <<'P'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
for r in rows[::150][:5]:
    t = r["rendered"].strip().splitlines(); print(max(t, key=len)[:60])
P
hits=$({ grep -rlIF --exclude="*.safetensors" --exclude="*.bin" --exclude="*.pt" --exclude-dir=merged --exclude-dir=real --exclude-dir=hf -f "$ST/frags.txt" ~/c27_ops ~/c27_runs ~/c27_pilot/tmp 2>/dev/null || true; } | { grep -v "^$T/" || true; } | sort -u | wc -l)
echo "LEAK_SCAN files_with_prompt_fragments_outside_test_eval=$hits"
rm -rf "$ST" /dev/shm/c27_test/test_eval
for a in base E4_s1 E4_s2; do find "$T/${SRC[$a]}" -mindepth 1 ! -name summary.json -exec rm -rf {} + 2>/dev/null || true; done
rm -rf ~/c27_ops/d90/materialise-*/test_prompts.worker.age
shred -u ~/.c27/testmode_worker_age.txt 2>/dev/null || rm -f ~/.c27/testmode_worker_age.txt
left=$(find /dev/shm/c27_test "$T" ~/c27_ops/d90 -type f ! -name summary.json ! -name '*.log' ! -name '*.sh' ! -name '*.txt' ! -name '*.json' ! -name '*.py' ! -name '*.lock' 2>/dev/null | wc -l)
rawleft=$(find "$T" -path '*/raw/*' 2>/dev/null | wc -l)
[ "$left" = 0 ] && [ "$rawleft" = 0 ] && [ ! -e ~/.c27/testmode_worker_age.txt ] && [ ! -e "$P" ] && echo "PLAINTEXT_REMOVED ok" || { echo "PLAINTEXT_REMOVED FAIL left=$left raw=$rawleft"; exit 9; }
[ "$hits" = 0 ] || { echo "LEAK_SCAN found fragments in $hits file(s): investigate before push"; exit 10; }
