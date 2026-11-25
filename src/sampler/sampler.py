"""c27 case sampler (plan §3.5, D010 SM-1). Pure, deterministic, frozen + hashed before assign-split.
A family "unit" (built outcome-blind by build_bundle.py for every eligible family, before any split exists):
  open : {"family_id","source_type":"open","tables":[{"cols":[name..],"rows":[[str|None,..],..]}]}   (columns already §3.5-filtered)
  dsld/fdc: {"family_id","source_type","products":[{"cat":str|None,"tx":[item..],"attr":{col:str|None}}]}
draw(unit, key, j) -> case dict or None (+ reason). Seed = HMAC-SHA256(key, family_id|j). Cases: 5-15 rows, 3-8 columns (attribute),
support 3, itemsets size <= 3, three miners agree, render->parse->re-mine round trip, gold size <= 60 (G3 subset).
fill(units_in_hmac_order, quotas, key) -> (cases, reserve_ids, log): TEST fill per §3.5 (J = 20, first case filling an unfilled cell
source x surface x gold bin; skipped families -> RESERVE), then the predeclared reallocation pass (D010 SM-5)."""
from __future__ import annotations
import hmac, hashlib, json, random, unicodedata, collections, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from c27.miners import mine_agreed
from c27.gen import render, parse_render, gold_json, gold_bin
SAMPLER_VERSION = "c27-sampler-1"
MINSUP, KMAX, J = 3, 3, 20
ROWS, COLS = (5, 15), (3, 8)
SURFACES = {"open": ["attribute"], "dsld": ["transaction", "attribute"], "fdc": ["transaction", "attribute"]}
SURFACE_SHARE = {"open": {"attribute": 1.0}, "dsld": {"transaction": 0.6, "attribute": 0.4}, "fdc": {"transaction": 0.6, "attribute": 0.4}}
BIN_SHARE = {"zero": 0.05, "1-10": 0.35, "11-30": 0.35, "31-60": 0.25}
BIN_REALLOC = {"31-60": "11-30", "11-30": "1-10", "1-10": None, "zero": "1-10"}
def seed_of(key: bytes, fid: str, j: int) -> str: return hmac.new(key, f"{fid}|{j}".encode(), hashlib.sha256).hexdigest()
def _nfc(s): return unicodedata.normalize("NFC", s)
def _finish(case, txrows, surface):
    txrows = [[_nfc(i) for i in r] for r in txrows]
    if not (ROWS[0] <= len(txrows) <= ROWS[1]): return None, "rows_out_of_range"
    gold, agree, _ = mine_agreed(txrows, MINSUP, KMAX)
    if not agree: return None, "miners_disagree"
    text = render(case)
    rt, rt_agree, _ = mine_agreed(parse_render(text, surface), MINSUP, KMAX)
    if not (rt_agree and rt == gold): return None, "roundtrip"
    b = gold_bin(len(gold))
    if b == "over": return None, "gold_over_60"
    assert max((len(s) for s in gold), default=0) <= KMAX
    case.update(n_rows=len(txrows), minsup=MINSUP, kmax=KMAX, rendered=text, gold=gold_json(gold), gold_size=len(gold), gold_bin=b,
                near_threshold=sum(1 for n in gold.values() if n == MINSUP), sha256=hashlib.sha256(text.encode()).hexdigest())
    return case, "ok"
def _attr_case(rng, cols, rows):
    if len(cols) < COLS[0]: return None, "too_few_columns"
    if len(rows) < ROWS[0]: return None, "too_few_rows"
    k = rng.randint(COLS[0], min(COLS[1], len(cols))); n = rng.randint(ROWS[0], min(ROWS[1], len(rows)))
    ci = sorted(rng.sample(range(len(cols)), k)); ri = sorted(rng.sample(range(len(rows)), n))
    cs = [cols[i] for i in ci]
    table = [{cs[t]: rows[r][ci[t]] for t in range(k)} for r in ri]
    case = {"surface": "attribute", "columns": cs, "table": table}
    tx = [[f"{c}={v}" for c, v in zip(cs, (row[c] for c in cs)) if v is not None] for row in table]
    return _finish(case, tx, "attribute")
def draw(unit, key: bytes, j: int, surface: str):
    seed = seed_of(key, unit["family_id"], j); rng = random.Random(f"{SAMPLER_VERSION}:{seed}")
    st = unit["source_type"]
    if surface == "attribute" and st == "open":
        tabs = [t for t in unit["tables"] if len(t["cols"]) >= COLS[0] and len(t["rows"]) >= ROWS[0]]
        if not tabs: return None, "no_usable_table"
        t = tabs[rng.randrange(len(tabs))]; c, r = _attr_case(rng, t["cols"], t["rows"])
    elif surface == "attribute":
        P = unit["products"]; cols = sorted({k for p in P for k in p["attr"]})
        keep = [c for c in cols if 2 <= len({p["attr"].get(c) for p in P if p["attr"].get(c) is not None}) <= 20]
        c, r = _attr_case(rng, keep, [[p["attr"].get(k) for k in keep] for p in P])
    else:  # transaction: one family, one category, 5-15 products with non-empty items
        by = collections.defaultdict(list)
        for p in unit["products"]:
            if p["tx"]: by[p["cat"]].append(p["tx"])
        cats = sorted((k for k, v in by.items() if len(v) >= ROWS[0]), key=lambda x: (x is None, str(x)))
        if not cats: return None, "no_category_with_5"
        cat = cats[rng.randrange(len(cats))]; P = by[cat]; n = rng.randint(ROWS[0], min(ROWS[1], len(P)))
        rows = [P[i] for i in sorted(rng.sample(range(len(P)), n))]
        c, r = _finish({"surface": "transaction", "rows": rows}, rows, "transaction")
    if c is not None: c.update(seed_j=j, sampler_version=SAMPLER_VERSION, source_type=st)
    return c, r
def targets(quotas):
    T = {}
    for s, q in quotas.items():
        for sf, sh in SURFACE_SHARE[s].items():
            n_sf = round(q * sh); 
            bins = {b: int(n_sf * w) for b, w in BIN_SHARE.items()}; bins["1-10"] += n_sf - sum(bins.values())
            for b, n in bins.items(): T[(s, sf, b)] = n
        diff = q - sum(n for (a, _, _), n in T.items() if a == s)
        if diff: T[(s, SURFACES[s][0], "1-10")] += diff
    return T
def _pass(units, T, key, taken, log):
    filled = collections.Counter((c["source_type"], c["surface"], c["gold_bin"]) for c in taken.values())
    for u in units:
        fid = u["family_id"]
        if fid in taken: continue
        s = u["source_type"]
        for j in range(J):
            sf = SURFACES[s][j % len(SURFACES[s])]
            c, r = draw(u, key, j, sf); log[(s, sf, r if c is None else "case:" + c["gold_bin"])] += 1
            if c is None: continue
            cell = (s, sf, c["gold_bin"])
            if filled[cell] < T.get(cell, 0):
                c["family_id"] = fid; taken[fid] = c; filled[cell] += 1; log[(s, sf, "accepted")] += 1; break
    return filled
def fill(units, quotas, key: bytes):
    T = targets(quotas); taken, log = {}, collections.Counter()
    filled = _pass(units, T, key, taken, log)
    # SM-5 reallocation, repeated up to 4 rounds while it fills something: each cell's shortfall moves along BIN_REALLOC
    # (31-60 -> 11-30 -> 1-10, zero -> 1-10), and 1-10 shortfall moves to the same bin of the source's other surface.
    T2 = dict(T)
    for _ in range(4):
        moved = False
        for (s_, sf, b), n in sorted(T2.items()):
            short = n - filled[(s_, sf, b)]
            if short <= 0: continue
            nb = BIN_REALLOC[b]
            if nb is not None: tgt = (s_, sf, nb)
            else:
                other = [x for x in SURFACES[s_] if x != sf]
                if not other: continue
                tgt = (s_, other[0], b)
            T2[(s_, sf, b)] -= short; T2[tgt] = T2.get(tgt, 0) + short; moved = True
        if not moved: break
        before = sum(filled.values()); filled = _pass(units, T2, key, taken, log)
        if sum(filled.values()) == before: break
    reserve = sorted(u["family_id"] for u in units if u["family_id"] not in taken)
    summary = {"targets": {"|".join(k): v for k, v in sorted(T.items())}, "targets_realloc": {"|".join(k): v for k, v in sorted(T2.items())},
               "filled": {"|".join(k): v for k, v in sorted(filled.items())}, "draw_log": {"|".join(k): v for k, v in sorted(log.items())},
               "n_cases": len(taken), "n_reserve": len(reserve),
               "by_source": dict(collections.Counter(c["source_type"] for c in taken.values())), "quotas": quotas}
    return list(taken.values()), reserve, summary
def hmac_order(units, key: bytes):
    return sorted(units, key=lambda u: hmac.new(key, ("order|" + u["family_id"]).encode(), hashlib.sha256).digest())
