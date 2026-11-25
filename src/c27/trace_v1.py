"""R-scratch-compact v1 (D011-67; owner format approval t147u). Deterministic Apriori-pruned STEP-BY-STEP trace.
Construction: derived mechanically from the parsed rendered table (rows deduplicated per row, as in c27.gen.scratch)
and checked to end in exactly the gold itemsets. It is a worked derivation built from known answers, not evidence that
a model reasons; it is training-target text only. The final user-facing output is unchanged (compact JSON after </think>).
Variants: 'compact' (row-id evidence for frequent singletons and for every k>=2 candidate with support>=1; infrequent
singletons and zero-support candidates summarised by count) and 'full' (row ids for every counted candidate)."""
from collections import defaultdict
from itertools import combinations

JOIN = " && "  # D011-67: never occurs inside any TRAIN item (checked on all 52,123 records); '+' did (302)

def _rid(i): return f"R{i:02d}"

def mine(rows, minsup, kmax):
    rows = [frozenset(r) for r in rows]
    occ = defaultdict(list)
    for i, r in enumerate(rows, 1):
        for it in r: occ[(it,)].append(i)
    steps = []; L_prev = None; out = {}
    for k in range(1, kmax + 1):
        if k == 1:
            cands = sorted(occ); pruned = 0
            sup = {c: occ[c] for c in cands}
        else:
            prev = sorted(L_prev); cset = set(); pruned = 0
            for a, b in combinations(prev, 2):
                if a[:-1] == b[:-1]:
                    c = tuple(sorted(set(a) | set(b)))
                    if all(s in L_prev for s in combinations(c, k - 1)): cset.add(c)
                    else: pruned += 1
            cands = sorted(cset)
            sup = {c: [i for i, r in enumerate(rows, 1) if set(c) <= r] for c in cands}
        Lk = {c: len(sup[c]) for c in cands if len(sup[c]) >= minsup}
        steps.append(dict(k=k, cands=cands, sup=sup, pruned=pruned, L=Lk))
        out.update(Lk)
        if not Lk: break
        L_prev = set(Lk)
    return steps, out

def trace(rows, minsup=3, kmax=3, variant="compact"):
    if any(JOIN in it or "\n" in it for r in rows for it in r):
        raise ValueError("item contains trace joiner or newline; record must be excluded")
    steps, out = mine(rows, minsup, kmax)
    n = len(rows)
    lines = [f"{n} rows; keep itemsets in at least {minsup} rows; sizes 1 to {kmax}."]
    for st in steps:
        k = st["k"]
        if k == 1:
            lines.append("Size 1: count rows containing each item.")
        else:
            lines.append(f"Size {k}: join frequent size-{k-1} itemsets; {len(st['cands'])} candidates"
                         + (f", {st['pruned']} pruned (an infrequent subset)" if st["pruned"] else "") + ".")
        hidden_inf = hidden_zero = 0
        for c in st["cands"]:
            s = st["sup"][c]; keep = len(s) >= minsup
            if variant == "compact" and ((k == 1 and not keep) or (k > 1 and not s)):
                if k == 1: hidden_inf += 1
                else: hidden_zero += 1
                continue
            lines.append(f"{JOIN.join(c)}: {' '.join(_rid(i) for i in s) or '-'} = {len(s)} {'keep' if keep else 'drop'}")
        if hidden_inf: lines.append(f"({hidden_inf} other items appear in fewer than {minsup} rows: drop)")
        if hidden_zero: lines.append(f"({hidden_zero} other candidates appear in no row: drop)")
        L = st["L"]
        lines.append(f"L{k}: " + ("; ".join(f"{JOIN.join(c)}={v}" for c, v in sorted(L.items())) if L else "none"))
        if not L and k < kmax: lines.append("No frequent itemsets of this size, so stop.")
    lines.append(f"Total frequent itemsets: {len(out)}.")
    return "\n".join(lines), out

def gold_dict(gold_json_str):
    import json
    lst = json.loads(gold_json_str)["itemsets"]
    d = {tuple(sorted(x["items"])): int(x["support"]) for x in lst}
    assert len(d) == len(lst), "duplicate gold itemsets"
    return d

import re
_LINE = re.compile(r"^(?P<name>.*): (?P<ids>(?:R\d{2,} )*R\d{2,}|-) = (?P<n>\d+) (?P<kd>keep|drop)$")
_SIZE = re.compile(r"^Size (?P<k>\d+): ")
_HDR = re.compile(r"^Size (?P<k>\d+): join frequent size-\d+ itemsets; (?P<n>\d+) candidates(?:, (?P<p>\d+) pruned \(an infrequent subset\))?\.$")

def brute(rows, kmax):
    """Independent recount (no Apriori): every itemset of size<=kmax occurring in some row -> row ids."""
    from collections import defaultdict
    occ = defaultdict(list)
    for i, r in enumerate(rows, 1):
        r = sorted(set(r))
        for k in range(1, kmax + 1):
            for c in combinations(r, k): occ[c].append(i)
    return occ

def _indep_candidates(freq_prev, k):
    """Independent candidate definition: k-sets over frequent items whose every (k-1)-subset is frequent; pruned =
    prefix-joinable pairs of frequent (k-1)-sets whose union fails that condition."""
    prev = sorted(freq_prev); items = sorted({x for c in prev for x in c})
    cand = {c for c in combinations(items, k) if all(s in freq_prev for s in combinations(c, k - 1))}
    joined = {tuple(sorted(set(a) | set(b))) for a, b in combinations(prev, 2) if a[:-1] == b[:-1]}
    return cand, len([1 for a, b in combinations(prev, 2) if a[:-1] == b[:-1] and tuple(sorted(set(a) | set(b))) not in cand])

def verify(rows, gold_json_str, minsup=3, kmax=3, variant="compact"):
    """Checks the trace TEXT against an INDEPENDENT brute-force recount: every evidence line (ids, count, keep/drop, size =
    its section); keep lines of each section == brute frequent itemsets of that size; L lines, summary counts, candidate and
    pruned counts, stop line and total; final itemsets == gold."""
    t, out = trace(rows, minsup, kmax, variant)
    g = gold_dict(gold_json_str)
    occ = brute(rows, kmax)
    bf = {c: len(v) for c, v in occ.items() if len(v) >= minsup}
    if out != g: return False, f"final_neq_gold ({len(out)} vs {len(g)})"
    if bf != g: return False, "brute_neq_gold"
    byname = {JOIN.join(c): c for c in occ}
    lines = t.split("\n"); k = 0; keeps = {}; shown = {}; hidden = {}; hdr = {}; Ltxt = {}
    for ln in lines[1:]:
        m = _SIZE.match(ln)
        if m:
            k = int(m["k"]); keeps[k] = {}; shown[k] = 0
            h = _HDR.match(ln)
            if k > 1:
                if not h: return False, "header_format"
                hdr[k] = (int(h["n"]), int(h["p"] or 0))
            continue
        m = _LINE.match(ln)
        if m:
            c = byname.get(m["name"])
            ids = [] if m["ids"] == "-" else [int(x[1:]) for x in m["ids"].split()]
            want = occ.get(c, []) if c else []
            if c is None and ids: return False, "rowids_wrong"
            if c is not None and len(c) != k: return False, "section_size_wrong"
            if ids != want: return False, "rowids_wrong"
            if int(m["n"]) != len(ids) or (m["kd"] == "keep") != (len(ids) >= minsup): return False, "count_or_keep_wrong"
            shown[k] += 1
            if m["kd"] == "keep": keeps[k][c] = len(ids)
            continue
        if ln.startswith("(") and "other items" in ln: hidden[(k, "inf")] = int(ln[1:].split()[0]); continue
        if ln.startswith("(") and "other candidates" in ln: hidden[(k, "zero")] = int(ln[1:].split()[0]); continue
        if ln.startswith(f"L{k}: "): Ltxt[k] = ln
    freq_prev = None
    for kk in range(1, max(keeps) + 1):
        bk = {c: v for c, v in bf.items() if len(c) == kk}
        if keeps.get(kk, {}) != bk: return False, f"keep_set_neq_brute_k{kk}"
        exp_L = f"L{kk}: " + ("; ".join(f"{JOIN.join(c)}={v}" for c, v in sorted(bk.items())) if bk else "none")
        if Ltxt.get(kk) != exp_L: return False, f"L_line_wrong_k{kk}"
        if kk == 1:
            n_items = len({c for c in occ if len(c) == 1})
            if variant == "compact" and hidden.get((1, "inf"), 0) != n_items - len(bk): return False, "hidden_inf_wrong"
            if variant == "full" and shown[1] != n_items: return False, "shown_items_wrong"
        else:
            cand, pruned = _indep_candidates(freq_prev, kk)
            if hdr.get(kk) != (len(cand), pruned): return False, f"cand_or_pruned_wrong_k{kk}"
            nz = sum(1 for c in cand if occ.get(c))
            if variant == "compact" and (shown[kk] != nz or hidden.get((kk, "zero"), 0) != len(cand) - nz): return False, "zero_summary_wrong"
            if variant == "full" and shown[kk] != len(cand): return False, "shown_cands_wrong"
        freq_prev = set(bk)
    last_k = max(keeps)
    if not {c for c in bf if len(c) == last_k} and last_k < kmax and "No frequent itemsets of this size, so stop." not in lines: return False, "stop_line"
    if lines[-1] != f"Total frequent itemsets: {len(g)}.": return False, "total_wrong"
    return True, "ok"


# D011-68: pre-specified trace-format adherence of GENERATED reasoning text (descriptive; not a correctness check).
_HEAD = re.compile(r"^\d+ rows; keep itemsets in at least \d+ rows; sizes 1 to \d+\.$")
_TOTAL = re.compile(r"^Total frequent itemsets: (\d+)\.$")
_LL = re.compile(r"^L\d+: ")
def adherence(text, answer_n=None):
    """grammar_ok: first line is the header, every line is a trace_v1 line type, last line is the Total line.
    total_consistent: Total N equals the number of itemsets in the parsed answer (if given)."""
    lines = [l for l in text.strip().split("\n") if l.strip()]
    if not lines: return {"grammar_ok": False, "total_consistent": False}
    ok = bool(_HEAD.match(lines[0])) and bool(_TOTAL.match(lines[-1]))
    for l in lines[1:-1]:
        if not (_SIZE.match(l) or _LINE.match(l) or _LL.match(l) or (l.startswith("(") and l.endswith(")"))
                or l == "No frequent itemsets of this size, so stop."):
            ok = False; break
    m = _TOTAL.match(lines[-1])
    tc = bool(m) and answer_n is not None and int(m.group(1)) == answer_n
    return {"grammar_ok": ok, "total_consistent": tc}
