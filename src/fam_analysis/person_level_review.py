"""Person-level review of admitted OpenML/UCI records (union of open_l and open_b). Scripted, conservative.
Signals: (1) UCI metadata `demographics` non-empty or person_level_flag; (2) column names matching a person-attribute
lexicon; (3) OpenML/UCI name or tags matching person/patient/census/student/credit lexicon. Output: ids + matched
lexicon terms only (no row data). Rule (D006 PL-1): any signal => excluded unless the record is a named PILOT control."""
import json, os, re, sys, glob, pyarrow.parquet as pq
H = os.path.expanduser("~/c27_data")
fam = pq.read_table(f"{H}/fam/union/families_union_open.parquet").to_pandas()
uci = {f"uci:{x['uci_id']}": x for x in json.load(open(os.path.expanduser("~/c27_ops/openl_run/data/candidates/uci_candidates.json")))}
oml = {f"openml:{x['did']}": x for x in json.load(open(os.path.expanduser("~/c27_ops/openl_run/data/candidates/openml_candidates.json")))}
COL = re.compile(r"(^|[^a-z])(age|sex|gender|race|ethnic\w*|marital|married|spouse|religio\w*|nationality|native.country|income|salary|wage|"
                 r"education|occupation|employ\w*|birth|dob|zip|postcode|address|name|surname|patient|diagnos\w*|disease|pregnan\w*|"
                 r"smok\w*|bmi|blood|cholesterol|hiv|cancer|tumou?r|diabet\w*|heart|student|grade|school|absence|credit|loan|debt|"
                 r"customer|client|person|individual|household|family|children|child|parent|mother|father|weight|height)([^a-z]|$)")
NAME = re.compile(r"(adult|census|credit|bank|loan|student|patient|diabet|cancer|heart|hepatitis|medical|health|clinic|hospital|"
                  r"survey|employee|customer|marketing|insurance|crime|recid|titanic|german|default|churn|personal|people|social)")
def cols_of(rid):
    src, i = rid.split(":")
    pats = [f"{H}/raw/open/tables/{src}-{int(i):08d}.*", f"{H}/raw_b/open/{src}/{i}/*"]
    for p in pats:
        for f in sorted(glob.glob(p)):
            try:
                with open(f, "r", errors="replace") as fh:
                    if f.endswith(".arff"):
                        out = []
                        for line in fh:
                            l = line.strip()
                            if l.lower().startswith("@attribute"): out.append(l.split()[1].strip("'\""))
                            if l.lower().startswith("@data"): break
                        return out
                    return re.split(r"[,;\t]", fh.readline().strip())[:500]
            except Exception:
                continue
    return None
rows = []; nohdr = 0
for rid in fam.record_id:
    m = uci.get(rid) or oml.get(rid) or {}
    sig = []
    if m.get("demographics"): sig.append("uci_demographics")
    if m.get("person_level_flag"): sig.append("uci_person_flag")
    nm = (m.get("name") or "").lower()
    if NAME.search(nm): sig.append("name:" + NAME.search(nm).group(1))
    for t in m.get("tags") or []:
        if re.search(r"(medic|health|social|census|education|finance|demograph)", t.lower()): sig.append("tag:" + t.lower()); break
    cols = cols_of(rid)
    if cols is None: nohdr += 1; sig.append("no_header_read")
    else:
        hits = sorted({mm.group(2) for c in cols for mm in [COL.search(c.lower().replace("_", " ").replace("-", " "))] if mm})
        if hits: sig.append("cols:" + "|".join(hits[:8]))
    rows.append(dict(record_id=rid, signals=sig))
flag = [r for r in rows if r["signals"]]
res = dict(records=len(rows), flagged=len(flag), clean=len(rows) - len(flag), header_unreadable=nohdr,
           by_signal_type={k: sum(any(s.startswith(k) for s in r["signals"]) for r in rows) for k in ("uci_demographics", "uci_person_flag", "name:", "tag:", "cols:", "no_header_read")},
           flagged_records=flag)
print(json.dumps(res, indent=1))
