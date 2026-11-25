"""C27 wave-1 OpenML + UCI candidate list (metadata only; no table rows downloaded).
Publisher licence pages are snapshotted (sha256) for UCI; OpenML licence field is recorded as
AGGREGATOR metadata only (plan §3.1: never trusted alone) and must be resolved to the upstream page.
Exclusions per PLAN_FINAL_v4 §3.1 applied by name/tag/upstream; Kaggle upstream excluded entirely."""
import json, re, hashlib, time, os, sys, urllib.request, concurrent.futures as cf, datetime
OUT=sys.argv[1] if len(sys.argv)>1 else "data/candidates"
os.makedirs(OUT+"/uci_pages",exist_ok=True)
UA={"User-Agent":"c27-research-metadata (VSE Prague; contact via repo owner)"}
def get(url,tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers=UA),timeout=60) as r: return r.status,r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404,410,412): return e.code,b""
            time.sleep(2*(i+1))
        except Exception: time.sleep(2*(i+1))
    return -1,b""
GEN_NAMES=[r"car evaluation",r"^car$",r"nursery",r"monk",r"\bled\b",r"led-display",r"balance.?scale",r"tic.?tac.?toe",
 r"connect.?4",r"connect-4",r"chess",r"krk",r"kr-vs-kp",r"krvskp",r"poker",r"waveform",r"hayes.?roth",r"^bng\(",r"^bng",r"fri_c",
 r"synthetic",r"artificial",r"simulated",r"generated"]
CONTROLS=[r"^adult$",r"mushroom"]
def gen_excluded(name):
    n=name.lower()
    return next((p for p in GEN_NAMES if re.search(p,n)),None)
now=datetime.datetime.now().astimezone().isoformat(timespec="seconds")
# ---------- UCI ----------
st,b=get("https://archive.ics.uci.edu/api/datasets/list"); uci_list=json.loads(b)["data"]
def uci_one(d):
    st,b=get(f"https://archive.ics.uci.edu/api/dataset?id={d['id']}")
    if st!=200: return {"uci_id":d["id"],"name":d["name"],"error":f"api {st}"}
    m=json.loads(b)["data"]
    rec={k:m.get(k) for k in ["uci_id","name","repository_url","data_url","num_instances","num_features","feature_types","characteristics","demographics","dataset_doi","last_updated","year_of_dataset_creation"]}
    rec["source"]="UCI"
    ch=[c.lower() for c in (m.get("characteristics") or [])]; ft=[f.lower() for f in (m.get("feature_types") or [])]
    rec["tabular"]=any(c in ("multivariate","tabular") for c in ch)
    rec["has_categorical"]=any(f in ("categorical","binary") for f in ft)
    rec["person_level_flag"]=bool(m.get("demographics"))
    rec["excluded_generated"]=gen_excluded(m["name"])
    rec["positive_control_only"]=any(re.search(p,m["name"].lower()) for p in CONTROLS)
    rec["licence_string"]=None; rec["licence_page_sha256"]=None
    if rec["tabular"] and (m.get("num_instances") or 0)>=15:
        url=m.get("repository_url") or f"https://archive.ics.uci.edu/dataset/{d['id']}"
        st,html=get(url)
        if st==200:
            h=hashlib.sha256(html).hexdigest(); open(f"{OUT}/uci_pages/{d['id']}.html","wb").write(html)
            t=re.sub(r"<[^>]+>"," ",html.decode("utf-8","replace")); t=re.sub(r"\s+"," ",t)
            mm=re.search(r"licensed under (?:a |the )?([^.]{3,120}?)(?: license)?\.",t,re.I)
            rec["licence_string"]=mm.group(1).strip() if mm else None
            lk=re.findall(r"creativecommons\.org/(?:licenses|publicdomain)/[a-z0-9./-]+",html.decode("utf-8","replace"))
            rec["licence_links"]=sorted(set(lk)); rec["licence_page_url"]=url; rec["licence_page_sha256"]=h
            rec["licence_page_fetched"]=now
        else: rec["licence_page_error"]=st
    return rec
with cf.ThreadPoolExecutor(6) as ex: uci=list(ex.map(uci_one,uci_list))
json.dump(uci,open(f"{OUT}/uci_candidates.json","w"),indent=1)
print("UCI total",len(uci),"tabular>=15",sum(1 for r in uci if r.get("licence_page_sha256")),flush=True)
# ---------- OpenML ----------
rows=[]; off=0
while True:
    st,b=get(f"https://www.openml.org/api/v1/json/data/list/limit/1000/offset/{off}/status/active")
    if st!=200 or not b: break
    ds=json.loads(b)["data"]["dataset"]; rows+=ds; off+=1000
    if len(ds)<1000: break
print("OpenML active",len(rows),flush=True)
def q(d,k):
    for x in d.get("quality",[]):
        if x["name"]==k:
            try: return float(x["value"])
            except: return None
pre=[d for d in rows if (q(d,"NumberOfInstances") or 0)>=15 and (q(d,"NumberOfFeatures") or 0)>=3 and (q(d,"NumberOfSymbolicFeatures") or 0)>=2 and not gen_excluded(d["name"])]
print("OpenML prefilter",len(pre),flush=True)
def oml_one(d):
    st,b=get(f"https://www.openml.org/api/v1/json/data/{d['did']}")
    rec={"source":"OpenML","did":d["did"],"name":d["name"],"version":d.get("version"),"n_instances":q(d,"NumberOfInstances"),
         "n_features":q(d,"NumberOfFeatures"),"n_symbolic":q(d,"NumberOfSymbolicFeatures"),"max_nominal_distinct":q(d,"MaxNominalAttDistinctValues")}
    if st!=200: rec["error"]=f"desc {st}"; return rec
    m=json.loads(b)["data_set_description"]
    tags=m.get("tag") or []; tags=[tags] if isinstance(tags,str) else tags
    rec.update({"licence_aggregator":m.get("licence"),"original_data_url":m.get("original_data_url"),"citation":(m.get("citation") or "")[:300],
                "collection_date":m.get("collection_date"),"upload_date":m.get("upload_date"),"md5_checksum":m.get("md5_checksum"),"tags":tags,"url":m.get("url")})
    desc=(m.get("description") or "").lower(); od=(m.get("original_data_url") or "").lower()
    rec["kaggle_upstream"]=("kaggle" in od) or ("kaggle.com" in desc)
    rec["synthetic_tag"]=any(t.lower() in ("synthetic","artificial","simulated","synthetic data") for t in tags)
    rec["uci_upstream"]=("archive.ics.uci.edu" in od) or ("uci" in od)
    rec["positive_control_only"]=any(re.search(p,d["name"].lower()) for p in CONTROLS)
    return rec
with cf.ThreadPoolExecutor(6) as ex: oml=list(ex.map(oml_one,pre))
json.dump(oml,open(f"{OUT}/openml_candidates.json","w"),indent=1)
keep=[r for r in oml if not r.get("kaggle_upstream") and not r.get("synthetic_tag") and "error" not in r]
print("OpenML after kaggle/synthetic exclusion",len(keep),"of which UCI-upstream",sum(r["uci_upstream"] for r in keep),flush=True)
print("DONE",now)
