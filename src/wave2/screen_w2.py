"""Wave-2 screens on Hub (ids/aggregates only, no row data):
 PL (D006 PL-1 rule, unchanged: any signal => record's whole family excluded): wave-1 English lexicons + the same
   concepts in de/it/fr/es/nl/el/pt/pl/cs (EU tables are multilingual; extension only adds terms => more conservative).
 MC (D007 rules a/b/c/d vs the 3 C26 all-refs blocklists, AJ-2 n/a): any hit => whole family excluded; unread => excluded.
Output ~/c27_data/fam/w2/screen_w2.json."""
import csv, json, os, re, sys, collections, hashlib
sys.path.insert(0, os.path.expanduser("~/c27_ops/c26src")); from sig import sig
import pyarrow.parquet as pq
csv.field_size_limit(10**8)
H = os.path.expanduser("~/c27_data")
EN = (r"age|sex|gender|race|ethnic\w*|marital|married|spouse|religio\w*|nationality|native.country|income|salary|wage|"
      r"education|occupation|employ\w*|birth|dob|zip|postcode|address|name|surname|patient|diagnos\w*|disease|pregnan\w*|"
      r"smok\w*|bmi|blood|cholesterol|hiv|cancer|tumou?r|diabet\w*|heart|student|grade|school|absence|credit|loan|debt|"
      r"customer|client|person|individual|household|family|children|child|parent|mother|father|weight|height")
ML = (r"alter|geschlecht|einkommen|gehalt|geburt\w*|vorname|nachname|adresse|anschrift|staatsangeh\w*|schüler\w*|krank\w*|"
      r"età|eta|sesso|genere|reddito|stipendio|nascita|nato|nome|cognome|indirizzo|paziente|studente|cittadinanza|malattia|"
      r"âge|sexe|revenu|salaire|naissance|nom|prénom|élève|nationalité|maladie|"
      r"edad|sexo|ingresos|salario|nacimiento|nombre|apellidos?|dirección|domicilio|paciente|estudiante|nacionalidad|enfermedad|"
      r"leeftijd|geslacht|inkomen|geboorte\w*|naam|adres|patiënt|leerling|nationaliteit|ziekte|"
      r"idade|morada|doença|wiek|płeć|dochód|imię|nazwisko|adres|pacjent|věk|pohlaví|příjem|jméno|příjmení|adresa|"
      r"ηλικία|φύλο|εισόδημα|όνομα|επώνυμο|διεύθυνση|ασθενής|μαθητής")
COL = re.compile(rf"(^|[^\w])({EN}|{ML})([^\w]|$)")
NAME = re.compile(r"(adult|census|credit|bank|loan|student|patient|diabet|cancer|heart|hepatitis|medical|health|clinic|hospital|"
                  r"survey|employee|customer|marketing|insurance|crime|recid|titanic|german|default|churn|personal|people|social|"
                  r"personen|persone|personnes|personas|gesundheit|sanità|santé|salud|kranken|ospedal|hôpital|hospital|"
                  r"schüler|studenti|élèves|alumnos|einwohner|residenti|habitants|bewoners|cittadini|bürger|elector|wähler|"
                  r"dipendenti|beschäftigte|salariés|empleados|ammalat|deceduti|todesf|décès|defunciones|nati|geburten)", re.I)
fam = pq.read_table(f"{H}/fam/w2/families_w2.parquet").to_pandas()
import glob
man = {r["record_id"]: r for p in sorted(glob.glob(f"{H}/raw_w2/manifest_*.json")) for r in json.load(open(p))["records"]}
bls = [json.load(open(f"{H}/c26bl/{n}")) for n in ("blocklist_c26_all.json", "blocklist_c26_main.json", "blocklist_c26_hub.json")]
T26, seen = [], set()
for b in bls:
    for t in b["tables"]:
        if t["canon_sha"] in seen: continue
        seen.add(t["canon_sha"]); T26.append((t["canon_sha"], set(t["value_hashes"]) | set(t["header_hashes"])))
canon26 = {c for c, _ in T26}; inv = collections.defaultdict(list)
for i, (_, s) in enumerate(T26):
    for x in s: inv[x].append(i)
pl, mc, unread = {}, {}, []
for rid in fam.record_id[fam.record_id.str.startswith("eu:")]:
    m = man[rid]
    try:
        with open(f"{H}/raw_w2/{m['path']}", encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        hd, rw = rows[0], rows[1:200001]
    except Exception:
        unread.append(rid); continue
    sigs = []
    nm = (m.get("name") or "")
    if NAME.search(nm): sigs.append("name:" + NAME.search(nm).group(1).lower())
    hits = sorted({mm.group(2) for c in hd for mm in [COL.search(c.lower().replace("_", " ").replace("-", " "))] if mm})
    if hits: sigs.append("cols:" + "|".join(hits[:8]))
    if sigs: pl[rid] = sigs
    s = sig(hd, rw); t27 = set(s["value_hashes"]) | set(s["header_hashes"]); rs = []
    if s["canon_sha"] in canon26: rs.append(["a", None, 1.0])
    for i, k in collections.Counter(i for x in t27 for i in inv.get(x, ())).items():
        n26 = len(T26[i][1])
        if n26 >= 8 and k / n26 >= 0.5: rs.append(["b", hashlib.sha256(T26[i][0].encode()).hexdigest()[:12], round(k / n26, 3)])
        if len(t27) >= 8 and k >= 8 and k / len(t27) >= 0.5: rs.append(["c", hashlib.sha256(T26[i][0].encode()).hexdigest()[:12], round(k / len(t27), 3)])
    if re.search(r"(?i)car.?insurance", nm): rs.append(["d", None, 1.0])
    if rs: mc[rid] = rs
f_of = dict(zip(fam.record_id, fam.family_id))
bad = fam[fam.giant | fam.links_wave1 | fam.pilot_only].family_id
fx_pl = {f_of[r] for r in pl}; fx_mc = {f_of[r] for r in mc} | {f_of[r] for r in unread}
allf = set(fam.family_id); base = allf - set(bad)
usable = sorted(base - fx_pl - fx_mc)
w1_linked_fams = sorted(set(fam.family_id[~fam.record_id.str.startswith("eu:")]))
res = dict(w1_linked_component_ids=w1_linked_fams, w1_linked_records=sorted(fam.record_id[~fam.record_id.str.startswith("eu:")]), records=len(fam), families=len(allf), base_new_families=len(base), pl_flagged_records=len(pl), mc_candidate_records=len(mc),
           unread=len(unread), families_excl_pl=len(fx_pl & base), families_excl_mc=len(fx_mc & base),
           mc_by_rule=dict(collections.Counter(a[0] for v in mc.values() for a in v)), usable_families_pre_licence=len(usable),
           usable_family_ids=usable, pl_flags=pl, mc_candidates=mc, unread_ids=unread)
json.dump(res, open(f"{H}/fam/w2/screen_w2.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps({k: v for k, v in res.items() if k not in ("usable_family_ids", "pl_flags", "mc_candidates", "unread_ids")}))
