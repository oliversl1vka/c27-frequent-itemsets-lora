"""c27gen — synthetic case generator, DRAFT v0 (PLAN_FINAL_v4 §2, §3.5, §3.7 G3). CC0, seed-deterministic.
Case = 5-15 rows; attribute surface: 3-8 columns (cardinality 2-6, Zipf-skewed, optional missing cells);
transaction surface: 3-8 'slots' worth of items per row from a pseudo-word vocabulary with planted co-occurrence.
Gold = all itemsets with support >= 3 and size <= 3, mined by 3 independent miners that must agree, plus a
render->parse->re-mine round-trip check. Rendering/answer format are DRAFTS until frozen at G1."""
from __future__ import annotations
import json, random, hashlib, unicodedata
from .miners import mine_agreed
GEN_VERSION = "c27gen-draft-0"
MINSUP, KMAX = 3, 3
GOLD_BINS = [(0, 0, "zero"), (1, 10, "1-10"), (11, 30, "11-30"), (31, 60, "31-60")]
_SYL = ["ka","lo","mi","ne","ru","ta","vi","so","pe","du","ga","ri","zo","be","fu","hi","jo","ku","ma","no","pa","se","ti","we","xa","yo"]

def _word(rng, n=(2, 3)):
    return "".join(rng.choice(_SYL) for _ in range(rng.randint(*n)))

def _zipf_choice(rng, vals, s=1.1):
    w = [1 / (k + 1) ** s for k in range(len(vals))]
    return rng.choices(vals, weights=w, k=1)[0]

def gen_attribute(rng, n_rows, n_cols, p_missing=0.05):
    cols = []
    used = set()
    while len(cols) < n_cols:
        c = _word(rng)
        if c not in used:
            used.add(c); cols.append(c)
    vocab = {c: list(dict.fromkeys(_word(rng, (1, 2)) for _ in range(rng.randint(2, 6)))) for c in cols}
    skew = {c: rng.uniform(0.3, 2.0) for c in cols}
    table = []
    for _ in range(n_rows):
        table.append({c: (None if rng.random() < p_missing else _zipf_choice(rng, vocab[c], skew[c])) for c in cols})
    return cols, table

def attribute_rows(cols, table):
    return [[f"{c}={r[c]}" for c in cols if r[c] is not None] for r in table]

def gen_transaction(rng, n_rows, width):
    V = list(dict.fromkeys(_word(rng) for _ in range(rng.randint(width + 2, 3 * width + 2))))
    n_pat = rng.randint(0, 3)
    pats = [rng.sample(V, min(len(V), rng.randint(2, 3))) for _ in range(n_pat)]
    rows = []
    for _ in range(n_rows):
        r = []
        for p in pats:
            if rng.random() < 0.45:
                r += p
        k = rng.randint(1, width)
        r += [_zipf_choice(rng, V, 0.8) for _ in range(k)]
        rows.append(list(dict.fromkeys(r)))
    return rows

# ---------- canonical rendering (draft) ----------
def _esc(s):
    return s.replace("\\", "\\\\").replace("|", "\\|").replace(";", "\\;").replace("\n", "\\n")

def render(case):
    if case["surface"] == "attribute":
        cols = case["columns"]
        lines = ["row | " + " | ".join(_esc(c) for c in cols)]
        for j, r in enumerate(case["table"], 1):
            lines.append(f"R{j:02d} | " + " | ".join("" if r[c] is None else _esc(r[c]) for c in cols))
        return "\n".join(lines)
    return "\n".join(f"R{j:02d}: " + "; ".join(_esc(i) for i in r) for j, r in enumerate(case["rows"], 1))

def _unesc_split(s, sep):
    out, buf, i = [], [], 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            nx = s[i + 1]; buf.append({"n": "\n"}.get(nx, nx)); i += 2; continue
        if ch == sep:
            out.append("".join(buf)); buf = []; i += 1; continue
        buf.append(ch); i += 1
    out.append("".join(buf))
    return out

def parse_render(text, surface):
    lines = text.split("\n")
    if surface == "attribute":
        cols = [c.strip() for c in _unesc_split(lines[0], "|")][1:]
        rows = []
        for ln in lines[1:]:
            cells = [c.strip() for c in _unesc_split(ln, "|")][1:]
            rows.append([f"{c}={v}" for c, v in zip(cols, cells) if v != ""])
        return rows
    return [[x.strip() for x in _unesc_split(ln.split(": ", 1)[1], ";")] for ln in lines]

def gold_json(gold):
    """Compact JSON answer (draft): itemsets sorted by (size, items), each [items..., support]."""
    items = sorted(([sorted(s), n] for s, n in gold.items()), key=lambda x: (len(x[0]), x[0]))
    return json.dumps({"itemsets": [{"items": i, "support": n} for i, n in items]}, ensure_ascii=False, separators=(",", ":"))

def gold_bin(n):
    for lo, hi, name in GOLD_BINS:
        if lo <= n <= hi:
            return name
    return "over"

def make_case(seed: int, surface: str | None = None, rows=(5, 15), cols=(3, 8)):
    rng = random.Random(f"{GEN_VERSION}:{seed}")
    surface = surface or rng.choice(["attribute", "transaction"])
    n_rows = rng.randint(*rows)
    width = rng.randint(*cols)
    if surface == "attribute":
        c, t = gen_attribute(rng, n_rows, width)
        case = {"surface": surface, "columns": c, "table": t}
        txrows = attribute_rows(c, t)
    else:
        txrows = gen_transaction(rng, n_rows, width)
        case = {"surface": surface, "rows": txrows}
    txrows = [[unicodedata.normalize("NFC", i) for i in r] for r in txrows]
    gold, agree, sizes = mine_agreed(txrows, MINSUP, KMAX)
    text = render(case)
    rt_rows = parse_render(text, surface)
    rt_gold, rt_agree, _ = mine_agreed(rt_rows, MINSUP, KMAX)
    case.update({
        "id": f"c27gen-{seed}", "seed": seed, "gen_version": GEN_VERSION, "n_rows": n_rows, "width": width,
        "minsup": MINSUP, "kmax": KMAX, "rendered": text, "gold": gold_json(gold), "gold_size": len(gold),
        "gold_bin": gold_bin(len(gold)),
        "checks": {"miners_agree": agree, "miner_sizes": sizes, "roundtrip_equal": rt_agree and rt_gold == gold,
                    "rows_in_range": rows[0] <= n_rows <= rows[1], "max_itemset_size": max((len(s) for s in gold), default=0)},
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
    })
    return case

def conforms(case):
    ch = case["checks"]
    return ch["miners_agree"] and ch["roundtrip_equal"] and ch["rows_in_range"] and ch["max_itemset_size"] <= KMAX and case["gold_bin"] != "over"

# ---------- draft compact Apriori scratchpad (stand-in for R-scratch-compact, frozen at G1) ----------
def scratch(case):
    rows = parse_render(case["rendered"], case["surface"])
    from collections import Counter
    from itertools import combinations
    lines = []
    L_prev = None
    for k in range(1, KMAX + 1):
        cnt = Counter()
        for r in rows:
            s = sorted(set(r))
            for c in combinations(s, k):
                if k == 1 or all(frozenset(x) in L_prev for x in combinations(c, k - 1)):
                    cnt[c] += 1
        Lk = {frozenset(c): n for c, n in cnt.items() if n >= MINSUP}
        lines.append(f"L{k}: " + ("; ".join(f"{'+'.join(sorted(c))}={n}" for c, n in sorted(Lk.items(), key=lambda x: sorted(x[0]))) or "none"))
        if not Lk:
            break
        L_prev = Lk
    return "\n".join(lines)

PROMPT_TMPL = ("Find every itemset of size 1 to {kmax} that occurs in at least {minsup} rows of the table below "
               "({surface} surface; an item is {item_desc}). Answer with compact JSON "
               '{{"itemsets":[{{"items":[...],"support":n}},...]}}, itemsets sorted by size then items.\n\n{table}')

def to_chat(case):
    item_desc = "column=value" if case["surface"] == "attribute" else "one listed ingredient"
    user = PROMPT_TMPL.format(kmax=KMAX, minsup=MINSUP, surface=case["surface"], item_desc=item_desc, table=case["rendered"])
    return [{"role": "user", "content": user},
            {"role": "assistant", "content": f"<think>\n{scratch(case)}\n</think>\n\n{case['gold']}"}]
