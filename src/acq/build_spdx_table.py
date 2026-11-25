"""Post-process manifests/licence_resolution_draft.json -> final draft verdicts + raw-string->SPDX table (for Oliver at H1a).
Applies §3.1 exclusions (generated / Kaggle upstream / UCI flags) and documented manual review overrides. Nothing here is a decision on D-7/D-20."""
import json,re,collections,urllib.parse,sys
sys.path.insert(0,"src/acq"); from resolve_licences import PAT
W="/workspace/c27_work/"
d=json.load(open(W+"manifests/licence_resolution_draft.json"))
uci={r["uci_id"]:r for r in json.load(open(W+"data/candidates/uci_candidates.json"))}
OVR={ # did -> (verdict, reason)   manual review of auto-extraction, 2026-10-24
 42132:("NO LICENCE STATEMENT FOUND","upstream URL is a raw CSV download; 'CC0' regex hit was inside row data (false positive); no licence page fetched"),
 46915:("AMBIGUOUS (paper licence, not dataset)","arXiv CC BY 4.0 icon licenses the paper, not the data"),
 44068:("AMBIGUOUS (multiple licence strings)","nationalarchives OGL page reached via description link; likely OGL-UK-3.0 but page also cites CC/ODC compatibility — human check"),
 47039:("NOT ON ALLOWED LIST","CC BY-NC-SA 4.0 (non-commercial + share-alike)"),
 43896:("EXCLUDED (Kaggle upstream)","GitHub page points to Kaggle (pavansubhasht) as data source; IBM HR data is fictional"),
 43897:("EXCLUDED (Kaggle upstream)","same as 43896"),43905:("EXCLUDED (Kaggle upstream)","same as 43896"),
}
def host(a): return urllib.parse.urlparse(((a.get("fetch") or {}).get("final_url")) or a.get("upstream_url") or "").netloc
rows=[]
for x in d["openml"]+d["uci_linked"]:
    a=(x.get("attempts") or [x])[-1] if (x.get("attempts") or x.get("source")=="UCI-linked") else {}
    v=x["verdict"]; reason=""
    key=x.get("did")
    if x.get("source")=="OpenML" and key in OVR: v,reason=OVR[key]
    if "bnlearn.com" in host(a): v,reason="EXCLUDED (generated: sampled from bnlearn Bayesian network)","§3.1 generated-data exclusion; page licence CC BY-SA 3.0 noted only"
    uid=a.get("uci_id")
    if uid and uci.get(uid,{}).get("excluded_generated"): v,reason="EXCLUDED (generated: UCI upstream on generated list)",uci[uid]["name"]
    if uid and uci.get(uid,{}).get("positive_control_only"): reason=(reason+"; " if reason else "")+"positive control only"
    if uid and uci.get(uid,{}).get("person_level_flag"): reason=(reason+"; " if reason else "")+"person-level: needs sign-off"
    raw=[]
    if a.get("licence_string"): raw.append((a["licence_string"],"CC-BY-4.0" if "4.0" in a["licence_string"] else "?"))
    for f in a.get("licence_strings",[]):
        for rx,lab in PAT:
            if lab==f["label"]:
                m=re.search(rx,f["context"],re.I); raw.append(((m.group(0) if m else f["label"]).strip(),lab)); break
    if x.get("source")=="OpenML" and key==42132: raw=[]
    rows.append({"source":x.get("source","OpenML"),"id":key or x.get("uci_id"),"name":x["name"],"verdict":v,"note":reason,
      "upstream_url":a.get("upstream_url"),"final_url":(a.get("fetch") or {}).get("final_url"),"status":(a.get("fetch") or {}).get("status"),
      "licence_page_sha256":a.get("licence_page_sha256"),"snapshot":(a.get("fetch") or {}).get("snapshot") or (f"data/candidates/uci_pages/{uid}.html" if uid and a.get("via") else None),
      "raw_licence_strings":sorted(set(r[0] for r in raw)),"licence_aggregator_unverified":x.get("licence_aggregator_unverified")})
SPDX={"CC0-1.0":"CC0-1.0","CC-BY-4.0":"CC-BY-4.0","CC-BY-3.0":"CC-BY-3.0","CC-BY-SA (share-alike)":"CC-BY-SA-x.0 (version per page)","CC-BY-NC*":"CC-BY-NC-x.0 / non-commercial text",
 "CC-BY-ND":"CC-BY-ND-4.0","ODbL-1.0 (share-alike)":"ODbL-1.0","GPL":"GPL-3.0-only?","MIT":"MIT","Apache-2.0":"Apache-2.0","public domain (text)":"(none — free text)",
 "OGL (check version)":"OGL-UK-3.0?","ODC-By-1.0":"ODC-By-1.0","PDM-1.0":"PDM-1.0 (not SPDX licence)"}
ADM={"CC0-1.0":"allowed","CC-BY-4.0":"allowed","CC-BY-3.0":"D-20 (Oliver)","CC-BY-SA (share-alike)":"D-7 share-alike (Oliver)","ODbL-1.0 (share-alike)":"D-7 share-alike (Oliver)",
 "OGL (check version)":"allowed only if OGL-UK-3.0 confirmed","public domain (text)":"Oliver decides (federal publisher only)"}
table=collections.defaultdict(lambda:{"n":0,"ids":[]})
for r in rows:
    for s in r["raw_licence_strings"]: pass
for x in d["openml"]+d["uci_linked"]:
    pass
# build table from rows' raw strings with their labels
lab_of={}
for x in d["openml"]+d["uci_linked"]:
    a=(x.get("attempts") or [x])[-1] if (x.get("attempts") or x.get("source")=="UCI-linked") else {}
    if a.get("licence_string"): lab_of[a["licence_string"]]="CC-BY-4.0"
    for f in a.get("licence_strings",[]):
        for rx,lab in PAT:
            if lab==f["label"]:
                m=re.search(rx,f["context"],re.I); lab_of[(m.group(0) if m else lab).strip()]=lab; break
for r in rows:
    for s in r["raw_licence_strings"]:
        t=table[s]; t["n"]+=1; t["ids"].append(f'{r["source"][:6]}:{r["id"]}'); t["label"]=lab_of.get(s,"?")
tab=[{"raw_string":s,"proposed_spdx":SPDX.get(v["label"],"?"),"admission_draft":ADM.get(v["label"],"not on allowed list"),"n_distributions":v["n"],"example_ids":v["ids"][:8],
      "flag":("CC-BY-3.0 → D-20" if v["label"]=="CC-BY-3.0" else "share-alike → D-7" if "share-alike" in v["label"] else ""),"oliver_signature":None} for s,v in sorted(table.items(),key=lambda kv:-kv[1]["n"])]
cnt=collections.Counter((r["source"],r["verdict"]) for r in rows)
json.dump({"status":"DRAFT — auto-extracted + manually reviewed overrides; for Oliver's signature at H1a; D-7/D-20 not decided","rows":rows,"spdx_table":tab,
  "counts":{f"{k[0]}|{k[1]}":v for k,v in cnt.items()}},open(W+"manifests/licence_spdx_table_draft.json","w"),indent=1)
md=["# C27 licence resolution — DRAFT for Oliver (H1a)","","Generated 2026-10-24 (Europe/Prague). Upstream pages only; OpenML `licence` field recorded as *unverified* and never used for a verdict. D-7 / D-20 NOT decided.","",
 "## Raw licence string → proposed SPDX (sign column)","","| raw string (as on upstream page) | proposed SPDX | admission (draft) | flag | n | examples | Oliver ✔ |","|---|---|---|---|---|---|---|"]
for t in tab: md.append(f'| {t["raw_string"][:90].replace("|","/")} | {t["proposed_spdx"]} | {t["admission_draft"]} | {t["flag"]} | {t["n_distributions"]} | {", ".join(t["example_ids"][:4])} | |')
md+=["","## Verdict counts","","| source | verdict | n |","|---|---|---|"]+[f"| {k[0]} | {k[1]} | {v} |" for k,v in sorted(cnt.items(),key=lambda kv:(kv[0][0],-kv[1]))]
bl=[r for r in rows if r["verdict"].startswith("BLOCKED")]
md+=["","## Blocked / challenged (skipped, not worked around)",""]+[f'- {r["source"]}:{r["id"]} {r["name"]} — {r["verdict"]} — {r["final_url"] or r["upstream_url"]}' for r in bl]
md+=["","## Flags for Oliver",""]+[f'- {r["source"]}:{r["id"]} {r["name"]} — {r["verdict"]} — {r["note"]}' for r in rows if r["verdict"].startswith(("FLAG","AMBIG","FEDERAL","PUBLIC")) ]
open(W+"manifests/licence_spdx_table_draft.md","w").write("\n".join(md)+"\n")
for k,v in sorted(cnt.items()): print(k,v)
print(len(tab),"raw strings")
