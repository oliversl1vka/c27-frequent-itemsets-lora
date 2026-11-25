"""H1a-L4 scripted re-check: 30 HMAC-sampled admitted open records; re-fetch the upstream licence page, re-extract the
licence string and compare its class with the recorded raw strings; compare page sha (informational; pages are dynamic).
HMAC key = sha256 of manifests/licence_audit_input_blind.json as committed (fixed before sampling; disclosed)."""
import json, re, hashlib, hmac, urllib.request, time, sys, datetime
INP = "manifests/licence_audit_input_blind.json"
raw = open(INP, "rb").read(); key = hashlib.sha256(raw).digest(); recs = json.loads(raw)
oldsha = {}
for x in json.load(open("data/candidates/uci_candidates.json")): oldsha[f"uci:{x['uci_id']}"] = x.get("licence_page_sha256")
for r in json.load(open("manifests/licence_spdx_table_draft.json"))["rows"]:
    oldsha[("openml:" if r["source"] == "OpenML" else "uci:") + str(r["id"])] = r.get("licence_page_sha256")
CLS = [(r"creativecommons\.org/publicdomain/zero|\bCC[- ]?0\b|CC0", "CC0-1.0"),
       (r"creativecommons\.org/licenses/by/4\.0|\bCC[- ]BY[- ]4\.0\b|Creative Commons Attribution 4\.0", "CC-BY-4.0")]
def cls(s):
    s = s or ""
    for p, c in CLS:
        if re.search(p, s, re.I): return c
    return None
def get(u):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "c27-research-metadata"}), timeout=60) as r: return r.status, r.read()
        except urllib.error.HTTPError as e: return e.code, b""
        except Exception: time.sleep(2 * (i + 1))
    return -1, b""
order = sorted(recs, key=lambda x: hmac.new(key, x[0].encode(), "sha256").hexdigest())[:30]
out = []
for rid, name, strings, agg, url in order:
    u = f"https://archive.ics.uci.edu/dataset/{rid.split(':')[1]}" if rid.startswith("uci:") else url
    st, html = get(u); t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html.decode("utf-8", "replace")))
    mm = re.search(r"licensed under (?:a |the )?([^.]{3,120}?)(?: license)?\.", t, re.I)
    links = sorted(set(re.findall(r"creativecommons\.org/(?:licenses|publicdomain)/[a-z0-9./-]+", html.decode("utf-8", "replace"))))
    new = mm.group(1).strip() if mm else None
    rec_cls = {cls(s) for s in (strings or [])} - {None}
    new_cls = cls(new) or (cls(" ".join(links)) if links else None)
    out.append(dict(record_id=rid, url=u, http=st, recorded_class=sorted(rec_cls), refetched_string=new, refetched_links=links[:4],
                    refetched_class=new_cls, class_match=(new_cls is not None and rec_cls == {new_cls}),
                    sha_match=(hashlib.sha256(html).hexdigest() == oldsha.get(rid)) if html else None))
    print(rid, st, sorted(rec_cls), new_cls, out[-1]["class_match"], flush=True)
res = dict(when=datetime.datetime.now().astimezone().isoformat(timespec="seconds"), key="sha256(manifests/licence_audit_input_blind.json)",
           key_hex=key.hex(), n=len(out), class_match=sum(o["class_match"] for o in out), sha_match=sum(bool(o["sha_match"]) for o in out),
           mismatches=[o["record_id"] for o in out if not o["class_match"]], rows=out)
json.dump(res, open("manifests/licence_audit_recheck30.json", "w"), indent=1)
print({k: v for k, v in res.items() if k != "rows"})
