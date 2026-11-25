"""D010 BB-1 (pre-registered 09:20 CET, before any TEST sampling; outcome-blind): stored-row cap for open eval tables.
Any open-unit table with more than CAP rows keeps CAP rows: the CAP smallest sha256("c27-bb1:"+family_id+"|"+t+"|"+i), kept in the
original row order. Columns are untouched (the §3.5 column steps already ran on the full table in build_bundle.py). DSLD/FDC units
are untouched. Rewrites units.jsonl in place (same serialisation as build_bundle.py) and recomputes units_manifest.json.
Usage: cap_units.py BUNDLE_DIR [CAP=2000]. Prints counts only."""
import collections, hashlib, json, os, sys


def cap(D, CAP=2000):
    src, tmp = f"{D}/units.jsonl", f"{D}/units.capped.tmp"
    old = json.load(open(f"{D}/units_manifest.json"))
    man, st = {}, collections.Counter()
    with open(src) as fi, open(tmp, "w") as fo:
        for line in fi:
            u = json.loads(line)
            if u["source_type"] == "open":
                for t, tab in enumerate(u["tables"]):
                    n = len(tab["rows"])
                    if n > CAP:
                        keep = sorted(sorted(range(n), key=lambda i: hashlib.sha256(f"c27-bb1:{u['family_id']}|{t}|{i}".encode()).digest())[:CAP])
                        tab["rows"] = [tab["rows"][i] for i in keep]; st["tables_capped"] += 1; st["rows_dropped"] += n - CAP
            s = json.dumps(u, ensure_ascii=False, separators=(",", ":")); fo.write(s + "\n")
            man[u["family_id"]] = hashlib.sha256(s.encode()).hexdigest(); st["units"] += 1
    assert set(man) == set(old["unit_sha256"]), "unit set changed"
    stats = dict(old.get("stats", {})); stats.update({f"bb1_{k}": v for k, v in st.items()}); stats["bb1_cap"] = CAP
    manifest = {"n_units": len(man), "unit_sha256": man, "stats": stats}
    for k in ("prep", "prep_code_sha256"):
        if k in old:
            manifest[k] = old[k]
    json.dump(manifest, open(f"{D}/units_manifest.tmp", "w"))
    os.replace(tmp, src); os.replace(f"{D}/units_manifest.tmp", f"{D}/units_manifest.json")
    return {"units": st["units"], "tables_capped": st["tables_capped"], "rows_dropped": st["rows_dropped"], "cap": CAP}


if __name__ == "__main__":
    D = sys.argv[1]; CAP = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
    print(json.dumps(cap(D, CAP)))
