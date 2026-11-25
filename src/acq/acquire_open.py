"""Research acquisition of OpenML + UCI wave-1 tables (FAMILY_BUILD_SPEC_v0 §3; D002 R-2).

Selection = families.open_l.acquire.select_candidates (licence + metadata + person-level exclusions, fail closed),
then two Research filters, each counted in the manifest:
  - no_direct_download : UCI records without a direct data.csv URL (zip-only) are excluded for now.
  - oversize           : declared instances > MAX_ROWS are excluded (disk on a shared Hub; sampler needs 5-15 rows).
Writes <raw>/open/tables/* and <raw>/open/acquisition_manifest.json (c27-open-acquisition-v1 schema).
Failed downloads are recorded as 'download_failed' and excluded; they never abort the run."""
from __future__ import annotations
import argparse, json, os, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from families.open_l.acquire import select_candidates, _download
from families.open_l.manifest import record_sort_key
MAX_ROWS = 1_000_000

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True, type=Path); ap.add_argument("--candidates", required=True, type=Path)
    ap.add_argument("--spdx", required=True, type=Path); ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    L = lambda p: json.load(open(p))
    oc, uc = L(a.candidates / "openml_candidates.json"), L(a.candidates / "uci_candidates.json")
    rows = {f"openml:{int(x['did'])}": float(x.get("n_instances") or 0) for x in oc}
    rows.update({f"uci:{int(x['uci_id'])}": float(x.get("num_instances") or 0) for x in uc})
    jobs, excl = select_candidates(openml_candidates=oc, uci_candidates=uc, spdx_document=L(a.spdx))
    keep = []
    for j in jobs:
        if not j.get("download_url"):
            excl["no_direct_download"] = excl.get("no_direct_download", 0) + 1; continue
        if rows.get(j["record_id"], 0) > MAX_ROWS:
            excl["oversize"] = excl.get("oversize", 0) + 1; continue
        keep.append(j)
    print(json.dumps({"selected": len(keep), "excluded": excl}), flush=True)
    if a.dry:
        return 0
    root = a.raw / "open"; td = root / "tables"; td.mkdir(parents=True, exist_ok=True)
    def run(j):
        fn = f"{j['source']}-{int(j['source_id']):08d}{j['extension']}"
        try:
            sha = _download(str(j["download_url"]), td / fn)
        except Exception as e:  # recorded, excluded, never fatal
            return {"record_id": j["record_id"], "failed": type(e).__name__}
        r = {k: v for k, v in j.items() if k not in {"download_url", "extension"} and v is not None}
        r["path"] = f"tables/{fn}"; r["sha256"] = sha
        return r
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        res = list(ex.map(run, keep))
    ok = [r for r in res if "failed" not in r]; bad = [r for r in res if "failed" in r]
    if bad:
        excl["download_failed"] = len(bad)
    ok.sort(key=lambda r: record_sort_key(r["record_id"]))
    m = {"manifest_version": "c27-open-acquisition-v1", "excluded_counts": dict(sorted(excl.items())), "records": ok,
         "download_failed_ids": sorted(r["record_id"] for r in bad), "max_rows": MAX_ROWS}
    tmp = root / "acquisition_manifest.json.tmp"
    tmp.write_text(json.dumps(m, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, root / "acquisition_manifest.json")
    print(json.dumps({"records": len(ok), "failed": len(bad), "excluded": excl}), flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
