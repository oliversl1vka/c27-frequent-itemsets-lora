"""Wave-2 H1a two-classifier licence audit (D006 L4 rule: any disagreement or unclear => exclude).
Classifier 1 = scripted: data.europa.eu per-distribution licence URI of the downloaded CSV (harvest_eu.py).
Classifier 2 = LLM via OpenRouter (model below; different family from Research), BLIND to classifier 1: given only text of the
publisher's own landing page (fetched now) + the publisher's distribution URL. No page => excluded (fail closed).
Key read from env JEV_OPENROUTER_API_KEY, never printed. Writes manifests/wave2/licence_w2_c2.json (ids, classes, page sha)."""
import json, os, re, sys, hashlib, html, urllib.request
from concurrent.futures import ThreadPoolExecutor
MODEL = "google/gemini-3.5-flash-lite"
recs = json.load(open(sys.argv[1])); OUT = sys.argv[2]
RETRY = len(sys.argv) > 3 and sys.argv[3] == "--retry"; TRIES = 4 if RETRY else 1
UA = {"User-Agent": "c27-open-family-acquisition/1.0 (research dataset retrieval)"}
import threading, time as _t
_EU_LOCK, _EU_LAST = threading.Lock(), [0.0]
EU_GAP = float(os.environ.get("C27_EU_GAP", "1.5"))  # transport: polite spacing for data.europa.eu API calls
def get(url, n=600000, tries=1):
    import time, urllib.error
    for k in range(tries):
        if "data.europa.eu" in url:
            with _EU_LOCK:
                w = _EU_LAST[0] + EU_GAP - _t.time()
                if w > 0: _t.sleep(w)
                _EU_LAST[0] = _t.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r: return r.read(n)
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429, 500, 502, 503, 504) or k == tries - 1: raise  # 403 = EU API rate limit (05:4x)
            time.sleep(5 * (k + 1))
def text(b):
    t = b.decode("utf-8", "replace"); t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
    links = " ".join(sorted(set(re.findall(r"https?://[^\s\"'<>]*(?:creativecommons|opendefinition|spdx|licen[cs]e|dl-de|iodl|lizenz)[^\s\"'<>]*", t, re.I))))[:1500]
    t = html.unescape(re.sub(r"(?s)<[^>]+>", " ", t)); t = re.sub(r"\s+", " ", t)
    return t, links
def publisher_api(page):
    """Publisher's own machine-readable metadata for the same dataset (CKAN package_show / Opendatasoft explore API)."""
    from urllib.parse import urlparse
    u = urlparse(page); m = re.search(r"/dataset/([^/#?]+)", u.path)
    if "/explore/dataset/" in u.path:
        ds = u.path.split("/explore/dataset/")[1].strip("/").split("/")[0]
        return f"{u.scheme}://{u.netloc}/api/explore/v2.1/catalog/datasets/{ds}"
    if m:
        base = u.path[:m.start()]
        return f"{u.scheme}://{u.netloc}{base}/api/3/action/package_show?id={m.group(1)}"
    return None
def c1(uris):
    u = " ".join(uris).lower()
    if re.search(r"cc-?by-?4|by/4\.0|cc_by_4", u): return "CC-BY-4.0"
    if re.search(r"cc0|zero/1\.0|publicdomain/zero", u): return "CC0-1.0"
    return "OTHER"
PROMPT = """You audit dataset licences. Below is text from a public data portal page and the URL of one CSV file of that dataset.
Decide the licence that applies to that CSV file, based ONLY on the page text and links. Answer with JSON only:
{"licence": one of "CC-BY-4.0","CC0-1.0","PUBLIC-DOMAIN","OTHER","UNCLEAR", "evidence": "<=20 words quoted from the page"}
Use UNCLEAR if the page does not state a licence for this dataset. Older CC-BY versions (2.0/2.5/3.0), national licences (e.g. dl-de/by-2-0, IODL, Licence Ouverte), ODbL, CC-BY-SA/NC/ND are OTHER.
CSV URL: {csv}
Licence-related links on page: {links}
Page text (truncated): {page}"""
def llm(prompt):
    body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0, "max_tokens": 120,
                       "response_format": {"type": "json_object"}}).encode()
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=body, headers={
        "Authorization": "Bearer " + os.environ["JEV_OPENROUTER_API_KEY"], "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r: d = json.load(r)
    return d["choices"][0]["message"]["content"], d.get("usage", {})
LLM_DEAD = threading.Event()
import urllib.error
def one(r):
    if LLM_DEAD.is_set(): return dict(record_id=r["record_id"], c1=c1(r["licence_uris"]), c2="NO_PAGE", err="ABORT", err_detail="LLM unavailable", verdict="EXCLUDE")
    out = dict(record_id=r["record_id"], c1=c1(r["licence_uris"]))
    try:
        meta = json.loads(get("https://data.europa.eu/api/hub/search/datasets/" + r["eu_id"], 6000000, TRIES))["result"]
        lp = meta.get("landing_page") or []
        lp = [x.get("resource") if isinstance(x, dict) else x for x in (lp if isinstance(lp, list) else [lp])]
        page = next((x for x in lp if x and x.startswith("http") and "data.europa.eu" not in x), None)
        if not page and RETRY and publisher_api(r["download_url"]): page = r["download_url"]  # retry pass: publisher's own API for the CSV's dataset
        if not page: raise ValueError("no landing page")
        out["page_url"] = page
        try: b = b"" if page == r["download_url"] else get(page)
        except Exception: b = b""
        out["page_sha256"] = hashlib.sha256(b).hexdigest()
        t, links = text(b) if b else ("", "")
        api = publisher_api(page)
        if api:
            try:
                ab = get(api, 400000); out["api_url"] = api; out["api_sha256"] = hashlib.sha256(ab).hexdigest()
                t = "[publisher API metadata] " + ab.decode("utf-8", "replace")[:5000] + " [page] " + t
            except Exception: pass
        api2 = publisher_api(r["download_url"]) if RETRY else None  # retry pass: JS-rendered (empty) landing page -> publisher API of the CSV's dataset
        if len(t) < 200 and not links and api2 and api2 != api:
            try:
                ab = get(api2, 400000, TRIES); out["api_url"] = api2; out["api_sha256"] = hashlib.sha256(ab).hexdigest()
                t = "[publisher API metadata] " + ab.decode("utf-8", "replace")[:5000] + " [page] " + t
            except Exception: pass
        if len(t) < 200 and not links: raise ValueError("empty page")
        try: txt, use = llm(PROMPT.replace("{csv}", r["download_url"]).replace("{links}", links or "(none)").replace("{page}", t[:9000]))
        except urllib.error.HTTPError as e:  # C27: tag LLM errors so they are never mistaken for page errors; key cap -> abort run
            if e.code in (402, 403): LLM_DEAD.set()
            raise ValueError("LLM_%s" % e.code)
        j = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
        out.update(c2=j.get("licence", "UNCLEAR"), evidence=str(j.get("evidence", ""))[:200], usage=use)
    except Exception as e:
        out.update(c2="NO_PAGE", err=type(e).__name__, err_detail=str(getattr(e, "code", "") or e)[:40])
    c2 = "CC0-1.0" if out["c2"] == "PUBLIC-DOMAIN" and out["c1"] == "CC0-1.0" else out["c2"]
    out["verdict"] = "ALLOWED" if c2 == out["c1"] and c2 in ("CC-BY-4.0", "CC0-1.0") else "EXCLUDE"
    return out
if __name__ == "__main__":
    if RETRY:  # second pass only over first-pass NO_PAGE records (transient errors / missing landing page); others kept as-is
        prev = {x["record_id"]: x for x in json.load(open(OUT))["results"]}
        todo = [r for r in recs if prev[r["record_id"]]["c2"] == "NO_PAGE"]
        with ThreadPoolExecutor(6) as ex: new = {x["record_id"]: dict(x, pass_=2) for x in ex.map(one, todo)}
        res = [new.get(r["record_id"], prev[r["record_id"]]) for r in recs]
    else:
        with ThreadPoolExecutor(12) as ex: res = list(ex.map(one, recs))
    if LLM_DEAD.is_set(): print("ABORT: LLM classifier unavailable (HTTP 402/403); output not written"); sys.exit(3)
    from collections import Counter
    tok = sum((x.get("usage") or {}).get("total_tokens", 0) for x in res)
    s = dict(model=MODEL, n=len(res), verdicts=dict(Counter(x["verdict"] for x in res)), c2=dict(Counter(x["c2"] for x in res)),
             total_tokens=tok)
    json.dump(dict(summary=s, results=res), open(OUT, "w"), indent=1, ensure_ascii=False); print(json.dumps(s))
