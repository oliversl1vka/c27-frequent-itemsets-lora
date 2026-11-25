"""Three independent frequent-itemset miners (support >= minsup, size <= kmax). Gold = their agreed output.
Each returns dict{frozenset(items): support}. Implementations deliberately share no code."""
from itertools import combinations
from collections import Counter

def mine_bruteforce(rows, minsup=3, kmax=3):
    """Enumerate every k-subset of every row and count (exact, exponential in row length; rows are small)."""
    cnt = Counter()
    for r in rows:
        s = sorted(set(r))
        for k in range(1, kmax + 1):
            for c in combinations(s, k):
                cnt[frozenset(c)] += 1
    return {k: v for k, v in cnt.items() if v >= minsup}

def mine_apriori(rows, minsup=3, kmax=3):
    """Level-wise Apriori with join + downward-closure pruning, counting by subset test."""
    tx = [frozenset(r) for r in rows]
    items = sorted({i for t in tx for i in t})
    level = {}
    for i in items:
        c = sum(1 for t in tx if i in t)
        if c >= minsup:
            level[frozenset([i])] = c
    out = dict(level)
    k = 1
    while level and k < kmax:
        prev = sorted(tuple(sorted(s)) for s in level)
        cands = set()
        for a in range(len(prev)):
            for b in range(a + 1, len(prev)):
                if prev[a][:-1] == prev[b][:-1]:
                    c = frozenset(prev[a]) | frozenset(prev[b])
                    if all(frozenset(sub) in level for sub in combinations(sorted(c), k)):
                        cands.add(c)
        level = {}
        for c in cands:
            n = sum(1 for t in tx if c <= t)
            if n >= minsup:
                level[c] = n
        out.update(level)
        k += 1
    return out

def mine_eclat(rows, minsup=3, kmax=3):
    """Vertical DFS with integer-bitset tidlists."""
    tid = {}
    for j, r in enumerate(rows):
        for i in set(r):
            tid[i] = tid.get(i, 0) | (1 << j)
    out = {}
    def dfs(prefix, bits, cands):
        for idx, (i, b) in enumerate(cands):
            nb = b if bits is None else (bits & b)
            sup = bin(nb).count("1")
            if sup < minsup:
                continue
            ps = prefix + (i,)
            out[frozenset(ps)] = sup
            if len(ps) < kmax:
                dfs(ps, nb, cands[idx + 1:])
    dfs((), None, sorted(tid.items()))
    return out

MINERS = {"bruteforce": mine_bruteforce, "apriori": mine_apriori, "eclat": mine_eclat}

def mine_agreed(rows, minsup=3, kmax=3):
    res = {n: f(rows, minsup, kmax) for n, f in MINERS.items()}
    a = res["bruteforce"]
    ok = all(r == a for r in res.values())
    return a, ok, {n: len(r) for n, r in res.items()}
