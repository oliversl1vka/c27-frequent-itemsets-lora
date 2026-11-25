"""Materialise every unique blob in all refs + history of a bare C26 mirror into OUT/<dir-key>/<blobsha><ext> for the blocklist
builder and the D-15 id scan. Skips the DSLD bulk projection cache (plan §3.2: listed, not purged) and counts it. Prints counts only.
Usage: python materialise_all.py BARE_REPO OUT"""
import os, re, sys, json, subprocess, collections
repo, out = sys.argv[1], sys.argv[2]
SKIP = "pc_sr_corpus_download_checkpoint_v1"
EXT = {".csv", ".tsv", ".json", ".jsonl", ".parquet", ".arrow", ".md", ".txt", ".ipynb", ".py", ".log", ".yaml", ".yml"}
objs = subprocess.run(["git", "-C", repo, "rev-list", "--objects", "--all"], capture_output=True, text=True, check=True).stdout.splitlines()
paths = {}
for l in objs:
    if " " in l:
        sha, p = l.split(" ", 1); paths.setdefault(sha, p)
chk = subprocess.run(["git", "-C", repo, "cat-file", "--batch-check"], input="\n".join(paths), capture_output=True, text=True, check=True).stdout.splitlines()
c = collections.Counter(); todo = []
for l in chk:
    sha, typ, size = l.split()[:3]
    if typ != "blob": continue
    p = paths[sha]; ext = os.path.splitext(p)[1].lower()
    if SKIP in p: c["projection_cache_blobs_listed_not_scanned"] += 1; continue
    if ext not in EXT: c["other_ext"] += 1; continue
    if int(size) > 300 * 2**20: c["too_big"] += 1; continue
    parts = p.split("/"); key = re.sub(r"[^A-Za-z0-9_.-]", "_", "__".join(parts[:3]) if len(parts) > 3 else "__".join(parts[:-1]) or "root")
    todo.append((sha, key, ext))
proc = subprocess.Popen(["git", "-C", repo, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
for sha, key, ext in todo:
    proc.stdin.write((sha + "\n").encode()); proc.stdin.flush()
    hdr = proc.stdout.readline().split(); n = int(hdr[2]); data = proc.stdout.read(n); proc.stdout.read(1)
    d = os.path.join(out, key); os.makedirs(d, exist_ok=True)
    open(os.path.join(d, sha + ext), "wb").write(data); c["materialised"] += 1
proc.stdin.close(); proc.wait()
c["refs"] = len(subprocess.run(["git", "-C", repo, "for-each-ref"], capture_output=True, text=True).stdout.splitlines())
print(json.dumps(dict(c)))
