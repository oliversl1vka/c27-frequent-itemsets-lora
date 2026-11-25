# D010 BK copy of download_w2.py (identical limits); record ids au:<h16>, source "au". Prep only: not in the eval pool unless BK-1 triggers.
"""Wave-2 download+normalise (Hub). Per dataset: first CSV distribution with a direct download_url; <=50 MB; decode utf-8
(else cp1252); sniff delimiter among , ; \\t |; rows must be rectangular (trailing empty rows dropped); require 2..500 cols,
15..1,000,000 data rows (MAX_ROWS as wave 1). Writes canonical UTF-8 comma CSV tables/au-<h16>.csv + manifest_w2.json.
No row data is printed or logged; log = id, status, counts only."""
import csv, hashlib, io, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
csv.field_size_limit(10**8)
BATCH, ROOT = sys.argv[1], os.path.expanduser(sys.argv[2])
os.makedirs(f"{ROOT}/tables", exist_ok=True)
UA = "c27-open-family-acquisition/1.0 (research dataset retrieval)"
MAXB, MAXR = 50 * 2**20, 1_000_000
def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        b = r.read(MAXB + 1)
    if len(b) > MAXB: raise ValueError("too_big")
    return b
def norm(b):
    if b[:2] in (b"PK", b"\x1f\x8b") or b"\x00" in b[:4096]: raise ValueError("binary")
    try: t = b.decode("utf-8-sig")
    except UnicodeDecodeError: t = b.decode("cp1252", errors="strict")
    head = t[:20000]
    if head.lstrip().lower().startswith(("<!doctype", "<html", "<?xml", "{", "[")): raise ValueError("not_csv")
    first = head.splitlines()[0] if head else ""
    d = max([",", ";", "\t", "|"], key=lambda c: first.count(c))
    if first.count(d) < 1: raise ValueError("one_column")
    rows = list(csv.reader(io.StringIO(t, newline=""), delimiter=d))
    while rows and not any(c.strip() for c in rows[-1]): rows.pop()
    if not rows: raise ValueError("empty")
    w = len(rows[0])
    rows = [r for r in rows if any(c.strip() for c in r)]
    if any(len(r) != w for r in rows): raise ValueError("ragged")
    if not (2 <= w <= 500): raise ValueError("cols")
    if not (15 <= len(rows) - 1 <= MAXR): raise ValueError("rows")
    if len({c.strip().casefold() for c in rows[0]}) < w or any(not c.strip() for c in rows[0]): raise ValueError("bad_header")
    out = io.StringIO(); csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().encode("utf-8"), len(rows) - 1, w
def one(r):
    dist = next(x for x in r["csv"] if x.get("download_url"))
    h = hashlib.sha256(("au:" + r["id"]).encode()).hexdigest()[:16]
    rec = dict(record_id=f"au:{h}", source="au", source_id=h, eu_id=r["id"], name=r["title"], publisher=r["publisher"],
               catalog=r["catalog"], country=r["country"], licence_uris=r["licence"], download_url=dist["download_url"],
               access_url=dist.get("access_url"), upstream_url=dist.get("access_url"))
    try:
        b = fetch(dist["download_url"]); rec["orig_sha256"] = hashlib.sha256(b).hexdigest(); rec["orig_bytes"] = len(b)
        data, n, w = norm(b)
        p = f"tables/au-{h}.csv"; open(f"{ROOT}/{p}", "wb").write(data)
        rec.update(status="ok", path=p, sha256=hashlib.sha256(data).hexdigest(), n_rows=n, n_cols=w)
    except Exception as e:
        rec.update(status="fail", reason=(str(e) if isinstance(e, ValueError) else type(e).__name__)[:40])
    return rec
if __name__ == "__main__":
    sel = json.load(open(BATCH)); t0 = time.time()
    with ThreadPoolExecutor(32) as ex: recs = list(ex.map(one, sel))
    prev = f"{ROOT}/manifest_" + os.path.basename(BATCH)
    old = json.load(open(prev))["records"] if os.path.exists(prev) else []
    seen = {x["record_id"] for x in old}
    allr = old + [x for x in recs if x["record_id"] not in seen]
    json.dump({"schema": "c27-w2-acquisition-v1", "records": allr}, open(prev + ".tmp", "w"), ensure_ascii=False); os.replace(prev + ".tmp", prev)
    from collections import Counter
    print(json.dumps({"batch": len(recs), "ok": sum(x["status"] == "ok" for x in recs),
                      "fail_reasons": Counter(x.get("reason") for x in recs if x["status"] != "ok").most_common(12),
                      "manifest_total": len(allr), "secs": round(time.time() - t0)}))
