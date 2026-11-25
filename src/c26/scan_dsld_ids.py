"""C26 DSLD 'touched' id scan (plan §3.2 D-15): reads C26 artifacts, outputs ONLY sha256('dsld:'+id)[:16] hashes and counts.
Usage: python scan_dsld_ids.py OUT.json ROOT [ROOT...]. Never prints ids, paths or contents."""
import os, re, sys, json, hashlib, collections
out, roots = sys.argv[1], sys.argv[2:]
PATS = {"dsld_ctx": re.compile(r"(?i)dsld[^0-9\n]{0,24}?(\d{2,7})\b"),
        "label_id_key": re.compile(r"(?i)\blabel[_ ]?id\W{0,4}(\d{2,7})\b"),
        "label_url": re.compile(r"(?i)/label/(\d{2,7})\b")}
ids = collections.defaultdict(set); bydir = collections.defaultdict(set); counts = collections.Counter(); scanned = 0
for root in roots:
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in (".git", "__pycache__", "unsloth_compiled_cache", ".ipynb_checkpoints", "site-packages", "node_modules", ".venv", "venv") and "checkpoint" not in d]
        for f in fn:
            p = os.path.join(dp, f)
            ext = os.path.splitext(f)[1].lower()
            if ext in (".parquet", ".arrow") and os.path.getsize(p) <= 300 * 2**20:
                scanned += 1
                try:
                    import pyarrow as pa, pyarrow.parquet as pq
                    if ext == ".parquet": t = pq.read_table(p)
                    else:
                        try: t = pa.ipc.open_stream(open(p, "rb")).read_all()
                        except Exception: t = pa.ipc.open_file(open(p, "rb")).read_all()
                    for col in t.column_names:
                        typ = t.schema.field(col).type
                        if re.search(r"(?i)dsld|label_?id", col) and pa.types.is_integer(typ):
                            v = {str(x) for x in t.column(col).to_pylist() if x is not None}; ids["col_" + "id"].update(v); counts["col_id"] += len(v)
                        elif pa.types.is_string(typ) or pa.types.is_large_string(typ):
                            s2 = "\n".join(x for x in t.column(col).to_pylist() if isinstance(x, str))
                            for k, rx in PATS.items():
                                for m in rx.finditer(s2): ids[k].add(m.group(1)); counts[k] += 1
                except Exception: counts["err"] += 1
                continue
            if ext not in (".csv", ".tsv", ".json", ".jsonl", ".md", ".txt", ".ipynb", ".py", ".log", ".yaml", ".yml") or os.path.getsize(p) > 300 * 2**20: continue
            scanned += 1
            for name in (f,):
                for k, rx in PATS.items():
                    for m in rx.finditer(name): ids[k].add(m.group(1))
            try: s = open(p, errors="replace").read()
            except Exception: counts["err"] += 1; continue
            for k, rx in PATS.items():
                for m in rx.finditer(s): ids[k].add(m.group(1)); counts[k] += 1; bydir[os.path.relpath(dp, root).split(os.sep)[0]].add(m.group(1))
allids = set().union(*ids.values()) if ids else set()
H = lambda i: hashlib.sha256(f"dsld:{int(i)}".encode()).hexdigest()[:16]
res = dict(schema="c27-c26-dsld-ids-v1", files_scanned=scanned, hits=dict(counts), distinct_by_pattern={k: len(v) for k, v in ids.items()},
           n_distinct=len(allids), distinct_by_dir=dict(sorted(((k, len(v)) for k, v in bydir.items()), key=lambda x: -x[1])), id_hashes_by_dir={k: sorted({H(i) for i in v}) for k, v in bydir.items()}, id_hashes_by_pattern={k: sorted({H(i) for i in v}) for k, v in ids.items()})
json.dump(res, open(out, "w")); print(json.dumps({k: v for k, v in res.items() if k not in ("id_hashes_by_pattern", "id_hashes_by_dir")}))
