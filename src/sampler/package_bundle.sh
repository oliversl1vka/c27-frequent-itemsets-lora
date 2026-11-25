#!/bin/bash
# D010 SM-4: units.jsonl + units_manifest.json -> tar | zstd -19 -> parts <= 1.8 GiB -> age (vault recipient). Writes bundle_manifest.json.
# Usage: package_bundle.sh BUNDLE_DIR RECIPIENT_FILE   (run on the Hub; prints counts/hashes only)
set -euo pipefail
D=$1; R=$2; AGE=~/c27_ops/bin/age/age
cd "$D" && rm -f bundle.tar.zst part_* *.age
tar -cf - units.jsonl units_manifest.json | zstd -q -19 -T8 -o bundle.tar.zst
PLAIN=$(sha256sum bundle.tar.zst | cut -d' ' -f1)
split -b 1800M -d -a 2 bundle.tar.zst part_
for p in part_*; do "$AGE" -R "$R" -o "bundle_${p}.age" "$p" && rm -f "$p"; done
rm -f bundle.tar.zst
~/c27_data/venv-data/bin/python - "$PLAIN" <<'P'
import json, hashlib, glob, sys, os
parts = [{"name": os.path.basename(p), "bytes": os.path.getsize(p), "cipher_sha256": hashlib.sha256(open(p, "rb").read()).hexdigest()} for p in sorted(glob.glob("bundle_part_*.age"))]
um = hashlib.sha256(open("units_manifest.json", "rb").read()).hexdigest()
json.dump({"plain_sha256": sys.argv[1], "units_manifest_sha256": um, "parts": parts}, open("bundle_manifest.json", "w"), indent=1)
print(json.dumps({"parts": len(parts), "bytes": sum(p["bytes"] for p in parts)}))
P
