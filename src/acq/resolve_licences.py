"""Resolve licences for OpenML candidates + 9 UCI 'see linked dataset' entries from UPSTREAM pages (§3.1).
Snapshots every fetched page (sha256). Auto-extracted licence strings are DRAFTS for Oliver's H1a signature.
Never trusts the OpenML `licence` field alone (recorded only). Challenges/403 are recorded as BLOCKED and skipped."""
import json, re, hashlib, time, os, sys, urllib.request, urllib.parse, concurrent.futures as cf, datetime, threading, collections
W="/workspace/c27_work/"; SNAP=W+"data/licence/upstream/"
UA={"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) c27-research-licence-audit"}
now=lambda: datetime.datetime.now().astimezone().isoformat(timespec="seconds")
host_locks=collections.defaultdict(threading.Lock)
def fetch(url):
    # box egress: plain http (port 80) hangs -> try https first, then http with a short timeout
    if url.startswith("http://"):
        r=_fetch("https://"+url[7:],20)
        if r.get("status",-1)!=-1: r["note"]="fetched via https upgrade of "+url; return r
        r2=_fetch(url,8); r2["https_error"]=r.get("error"); return r2
    return _fetch(url,25)
class _Up(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, hdrs, newurl):
        if newurl.startswith("http://"): newurl="https://"+newurl[7:]
        return super().redirect_request(req, fp, code, msg, hdrs, newurl)
_opener=urllib.request.build_opener(_Up)
dead_hosts={}; url_cache={}
def _fetch(url,tmo):
    if url in url_cache: return dict(url_cache[url])
    h=urllib.parse.urlparse(url).netloc
    with host_locks[h]:
        if url in url_cache: return dict(url_cache[url])
        if h in dead_hosts: return {"url":url,"status":-1,"error":"host previously unreachable: "+dead_hosts[h]}
        try:
            req=urllib.request.Request(url,headers=UA)
            with _opener.open(req,timeout=tmo) as r:
                b=r.read(3_000_000); final=r.geturl(); st=r.status; ct=r.headers.get("content-type","")
        except urllib.error.HTTPError as e:
            b=e.read(200_000) if hasattr(e,"read") else b""; st=e.code; final=url; ct=""
        except Exception as e:
            err=type(e).__name__+": "+str(e)[:120]
            if re.search(r"timed out|Timeout|refused|Name or service|getaddrinfo|unreachable",err,re.I): dead_hosts[h]=err
            return {"url":url,"status":-1,"error":err}
        time.sleep(0.5)
    t=b.decode("utf-8","replace")
    challenged = st in (403,429,503) and re.search(r"just a moment|cf_chl|captcha|challenge|access denied|attention required",t,re.I) is not None
    rec={"url":url,"final_url":final,"status":st,"content_type":ct,"bytes":len(b),"fetched":now(),"challenged":bool(challenged)}
    if b:
        sh=hashlib.sha256(b).hexdigest(); rec["sha256"]=sh
        open(SNAP+sh[:16]+".bin","wb").write(b); rec["snapshot"]="data/licence/upstream/"+sh[:16]+".bin"
    rec["_text"]=t if ("html" in ct or "text" in ct or "json" in ct or not ct) else ""
    url_cache[url]=dict(rec)
    return rec
PAT=[ # (regex, spdx-ish label)
 (r"creativecommons\.org/publicdomain/zero/1\.0|\bCC0\b|CC-0|CC ?Zero|Public Domain Dedication", "CC0-1.0"),
 (r"creativecommons\.org/publicdomain/mark", "PDM-1.0"),
 (r"creativecommons\.org/licenses/by/4\.0|\bCC[- ]BY[- ]4\.0\b|Creative Commons Attribution 4\.0(?! International[- ]?(?:Non|Share))", "CC-BY-4.0"),
 (r"creativecommons\.org/licenses/by/3\.0|\bCC[- ]BY[- ]3\.0\b|Creative Commons Attribution 3\.0", "CC-BY-3.0"),
 (r"creativecommons\.org/licenses/by/2\.\d|\bCC[- ]BY[- ]2\.\d", "CC-BY-2.x"),
 (r"creativecommons\.org/licenses/by-sa/|\bCC[- ]BY[- ]SA\b|ShareAlike|Share-Alike", "CC-BY-SA (share-alike)"),
 (r"creativecommons\.org/licenses/by-nc|\bCC[- ]BY[- ]NC\b|NonCommercial|Non-Commercial", "CC-BY-NC*"),
 (r"creativecommons\.org/licenses/by-nd|\bCC[- ]BY[- ]ND\b|NoDerivatives|NoDerivs", "CC-BY-ND"),
 (r"\bODbL\b|opendatacommons\.org/licenses/odbl", "ODbL-1.0 (share-alike)"),
 (r"opendatacommons\.org/licenses/pddl|\bPDDL\b", "PDDL-1.0"),
 (r"opendatacommons\.org/licenses/by|\bODC[- ]By\b", "ODC-By-1.0"),
 (r"Open Government Licen[cs]e", "OGL (check version)"),
 (r"Licence Ouverte|etalab", "etalab-2.0?"),
 (r"Datenlizenz Deutschland|dl-de", "DL-DE?"),
 (r"\bNLOD\b|Norwegian Licen[cs]e for Open Government Data", "NLOD?"),
 (r"\bGNU General Public License\b|\bGPL-?[23]\b|\bGPLv[23]\b", "GPL"),
 (r"\bMIT License\b|\bMIT license\b", "MIT"),
 (r"\bApache License\b", "Apache-2.0"),
 (r"\bpublic domain\b", "public domain (text)"),
 (r"PhysioNet Credentialed Health Data License|Credentialed Access", "PhysioNet-credentialed"),
 (r"Open Data Commons Attribution", "ODC-By-1.0"),
]
ALLOWED={"CC0-1.0","CC-BY-4.0","etalab-2.0","OGL-UK-3.0","DL-DE-BY-2.0","NLOD-2.0"}
FEDERAL=re.compile(r"(^|\.)(cms|bts|transtats\.bts|census|bls|nasa|jpl\.nasa|noaa|usgs|epa|cdc|nih|nlm\.nih|fda|usda|nal\.usda|energy|eia|ed|data|faa|nhtsa|dot|fbi|justice|hhs|va|ssa)\.gov$")
LOCAL_GOV=re.compile(r"(lacity|nyc|montgomerycountymd|cityof|county|\.ca\.gov|\.ny\.gov|state\.)",re.I)
def detect(text):
    txt=re.sub(r"\s+"," ",re.sub(r"<script.*?</script>|<style.*?</style>"," ",text,flags=re.S|re.I))
    found=[]
    for rx,lab in PAT:
        m=re.search(rx,txt,re.I)
        if m:
            s=max(0,m.start()-100); found.append({"label":lab,"context":re.sub(r"<[^>]+>"," ",txt[s:m.end()+100])[:260]})
    return found
def verdict(found, host, status, challenged):
    if challenged: return "BLOCKED (challenge)"
    if status in (401,403): return "BLOCKED (403/401)"
    if status!=200: return f"UNREACHABLE ({status})"
    labs={f["label"] for f in found}
    labs.discard("public domain (text)") if len(labs)>1 else None
    if not labs:
        if FEDERAL.search(host) and not LOCAL_GOV.search(host): return "FEDERAL-PD CANDIDATE (no explicit string; Oliver decides)"
        return "NO LICENCE STATEMENT FOUND"
    if "CC-BY-SA (share-alike)" in labs or "ODbL-1.0 (share-alike)" in labs: return "FLAG share-alike (D-7)" if len(labs)==1 else "AMBIGUOUS (multiple strings incl. share-alike)"
    if "CC-BY-3.0" in labs and len(labs)==1: return "FLAG CC-BY-3.0 (D-20)"
    if labs & {"CC-BY-NC*","CC-BY-ND","GPL","MIT","Apache-2.0","PhysioNet-credentialed","CC-BY-2.x"} and len(labs)==1: return "NOT ON ALLOWED LIST"
    if len(labs)==1 and labs <= ALLOWED: return "ALLOWED (draft)"
    if labs=={"public domain (text)"}: return "PUBLIC-DOMAIN TEXT (Oliver decides; federal? )"
    return "AMBIGUOUS (multiple licence strings)"
# ---------- UCI map ----------
uci=json.load(open(W+"data/candidates/uci_candidates.json"))
norm=lambda s: re.sub(r"[^a-z0-9]","",(s or "").lower())
uci_by_name={norm(r["name"]):r for r in uci}; uci_by_id={r["uci_id"]:r for r in uci}
def uci_match(url, name):
    m=re.search(r"archive\.ics\.uci\.edu/(?:ml/)?datasets?/(\d+)",url)
    if m and int(m.group(1)) in uci_by_id: return uci_by_id[int(m.group(1))]
    m=re.search(r"archive\.ics\.uci\.edu/ml/datasets/([^/?#]+)",url)
    if m:
        k=norm(urllib.parse.unquote(m.group(1)).replace("+"," "))
        if k in uci_by_name: return uci_by_name[k]
    m=re.search(r"machine-learning-databases/([^/]+)",url)
    if m and norm(m.group(1)) in uci_by_name: return uci_by_name[norm(m.group(1))]
    return None
def resolve_url(url, name):
    url=url.strip().rstrip(".,;)")
    host=urllib.parse.urlparse(url).netloc.lower()
    if "kaggle.com" in host: return {"upstream_url":url,"verdict":"EXCLUDED (Kaggle upstream)"}
    if "openml.org" in host: return None
    if "archive.ics.uci.edu" in host:
        u=uci_match(url,name)
        if u and u.get("licence_page_sha256"):
            ls=u.get("licence_string")
            v="ALLOWED (draft)" if ls and "4.0" in ls and "Attribution" in ls else ("NO LICENCE STATEMENT FOUND" if not ls else "CHECK")
            return {"upstream_url":u.get("repository_url"),"via":"UCI page (already snapshotted)","uci_id":u["uci_id"],"licence_string":ls,
                    "licence_page_sha256":u["licence_page_sha256"],"verdict":v}
    r=fetch(url); t=r.pop("_text","")
    found=detect(t) if r.get("status")==200 else []
    # UCI landing after redirect
    fu=r.get("final_url","")
    if "archive.ics.uci.edu/dataset/" in fu and r.get("status")==200:
        m=re.search(r"licensed under (?:a |the )?(.{3,140}?) licen[cs]e",re.sub(r"\s+"," ",re.sub(r"<[^>]+>"," ",t)),re.I)
        if m: found=[{"label":"CC-BY-4.0" if "4.0" in m.group(1) else m.group(1),"context":m.group(0)}]
    v=verdict(found, urllib.parse.urlparse(fu or url).netloc.lower(), r.get("status"), r.get("challenged"))
    return {"upstream_url":url,"fetch":r,"licence_strings":found,"licence_page_sha256":r.get("sha256"),"verdict":v}
URLRX=re.compile(r"https?://[^\s\"'<>\]\)]+")
def get_desc(did):
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://www.openml.org/api/v1/json/data/{did}",headers=UA),timeout=60) as r:
            return json.loads(r.read())["data_set_description"].get("description") or ""
    except Exception: return ""
def one_openml(r):
    out={"source":"OpenML","did":r["did"],"name":r["name"],"licence_aggregator_unverified":r.get("licence_aggregator"),"original_data_url":r.get("original_data_url")}
    urls=[u for u in re.split(r"[\s,]+",(r.get("original_data_url") or "").strip()) if u.startswith("http")]
    desc=None
    if not [u for u in urls if "openml.org" not in u]:
        desc=get_desc(r["did"]); urls+= URLRX.findall(desc)
        out["urls_from_description"]=True
    tried=[]
    for u in urls[:4]:
        res=resolve_url(u, r["name"])
        if res is None: continue
        tried.append(res)
        if res["verdict"].startswith(("ALLOWED","FLAG","NOT ON","EXCLUDED","FEDERAL","PUBLIC")): break
    if not tried:
        uc=uci_by_name.get(norm(r["name"]))
        if desc and re.search(r"\bUCI\b",desc) and uc and uc.get("licence_page_sha256"):
            ls=uc.get("licence_string")
            tried.append({"upstream_url":uc.get("repository_url"),"via":"name match to UCI + description cites UCI (needs content check)","uci_id":uc["uci_id"],
                          "licence_string":ls,"licence_page_sha256":uc["licence_page_sha256"],"verdict":("ALLOWED (draft; name-matched UCI)" if ls else "NO LICENCE STATEMENT FOUND")})
    out["attempts"]=tried
    out["verdict"]= tried[-1]["verdict"] if tried else "NO UPSTREAM (aggregator metadata only — not admissible under §3.1)"
    return out
if __name__=="__main__":
    om=[r for r in json.load(open(W+"data/candidates/openml_candidates.json")) if not r.get("kaggle_upstream") and not r.get("synthetic_tag") and "error" not in r]
    with cf.ThreadPoolExecutor(12) as ex: res=list(ex.map(one_openml, om))
    LINKED={465:"https://www.eti.uni-siegen.de/ubicomp/home/datasets/icmi18/index.html.en?lang=en",690:"https://allisonhorst.github.io/palmerpenguins/",
      877:"https://mover.ics.uci.edu/",880:"https://hbiostat.org/data",890:"https://classic.clinicaltrials.gov/ct2/show/NCT00000625",
      891:"https://www.kaggle.com/datasets/alexteboul/diabetes-health-indicators-dataset",892:"https://portal.gdc.cancer.gov/projects/",
      925:"https://physionet.org/content/face-oral-temp-data/1.0.0/",938:"https://zenodo.org/records/7669442"}
    ures=[]
    for i,u in LINKED.items():
        x=resolve_url(u, uci_by_id[i]["name"]); x.update({"source":"UCI-linked","uci_id":i,"name":uci_by_id[i]["name"]}); ures.append(x)
    for x in res+ures:
        for a in x.get("attempts",[x]):
            if "fetch" in a: a["fetch"].pop("_text",None)
    json.dump({"generated":now(),"openml":res,"uci_linked":ures},open(W+"manifests/licence_resolution_draft.json","w"),indent=1)
    print(collections.Counter(x["verdict"] for x in res).most_common()); print([(x["uci_id"],x["verdict"]) for x in ures])
