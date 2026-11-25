"""Isolated C26 blocklist builder. Reads C26 artifacts under the given roots; writes ONLY hashes + aggregate counts.
Usage: python build_blocklist.py OUT.json ROOT [ROOT...]. Never prints cell values, paths' contents or rows."""
import os, sys, json, csv, io, hashlib
sys.path.insert(0, os.path.dirname(__file__)); from sig import sig, tables_from_text, walk_strings
out, roots = sys.argv[1], sys.argv[2:]
MAXB = 300 * 2**20
tables = []; seen = set(); counts = dict(files_scanned=0, files_skipped_size=0, files_error=0, by_ext={})
def add(src_kind, path, header, rows):
    if len(rows) < 3 or len(header) < 2: return
    s = sig(header, rows)
    if s["canon_sha"] in seen or not (s["value_hashes"] or s["header_hashes"]): return
    seen.add(s["canon_sha"]); s["src_kind"] = src_kind; s["src_path_sha"] = hashlib.sha256(path.encode()).hexdigest()[:16]
    tables.append(s)
def texts_of(p, ext):
    if ext in (".json",):
        yield from walk_strings(json.load(open(p, errors="replace")))
    elif ext == ".jsonl":
        for line in open(p, errors="replace"):
            try: yield from walk_strings(json.loads(line))
            except Exception: pass
    elif ext in (".parquet", ".arrow"):
        import pyarrow as pa, pyarrow.parquet as pq
        if ext == ".parquet": t = pq.read_table(p)
        else:
            try: t = pa.ipc.open_stream(open(p, "rb")).read_all()
            except Exception: t = pa.ipc.open_file(open(p, "rb")).read_all()
        for col in t.column_names:
            if pa.types.is_string(t.schema.field(col).type) or pa.types.is_large_string(t.schema.field(col).type):
                for v in t.column(col).to_pylist():
                    if isinstance(v, str) and "\n" in v: yield v
            else:
                for v in t.column(col).to_pylist(): yield from walk_strings(v)
    elif ext in (".md", ".txt", ".ipynb", ".py"):
        s = open(p, errors="replace").read()
        if ext == ".ipynb":
            try: yield from walk_strings(json.loads(s))
            except Exception: yield s
        else: yield s
for root in roots:
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in (".git", "__pycache__", "unsloth_compiled_cache", ".ipynb_checkpoints", "site-packages", "node_modules", ".venv", "venv") and "checkpoint" not in d]
        for f in fn:
            p = os.path.join(dp, f); ext = os.path.splitext(f)[1].lower()
            if ext not in (".csv", ".tsv", ".json", ".jsonl", ".parquet", ".arrow", ".md", ".txt", ".ipynb"): continue
            try:
                if os.path.getsize(p) > MAXB: counts["files_skipped_size"] += 1; continue
                counts["files_scanned"] += 1; counts["by_ext"][ext] = counts["by_ext"].get(ext, 0) + 1
                if ext in (".csv", ".tsv"):
                    rows = list(csv.reader(open(p, errors="replace", newline=""), delimiter="\t" if ext == ".tsv" else ","))
                    if rows: add("file", p, rows[0], rows[1:200001])
                else:
                    for t in texts_of(p, ext):
                        for hd, rw in tables_from_text(t): add("embedded", p, hd, rw)
            except Exception:
                counts["files_error"] += 1
res = dict(schema="c27-c26-blocklist-v1", n_tables=len(tables), n_file_tables=sum(t["src_kind"] == "file" for t in tables),
           n_embedded_tables=sum(t["src_kind"] == "embedded" for t in tables), n_value_hashes=sum(len(t["value_hashes"]) for t in tables), **counts, tables=tables)
json.dump(res, open(out, "w"))
print(json.dumps({k: v for k, v in res.items() if k != "tables"}))
