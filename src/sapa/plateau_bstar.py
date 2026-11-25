"""D011-53 precommitted plateau rule (DRAFT for SAP-A; Oliver freezes at G4a). Committed BEFORE any P1 model output exists.
Input: acc[r] = list of per-case scores (mean of that case's draws; exact-all 0/0.5/1), same case order for every rung.
Rule (Sonnet d053p1): B* = smallest rung r such that for every larger r', acc(r') - acc(r) <= tol(r,r'),
tol = max(SE_paired(r,r'), 0.02), SE_paired = max(sd(d)/sqrt(n) [n-1], bootstrap SE over cases, 10k resamples, seed 0).
Ties -> smaller rung. No qualifying rung -> cap 131072. Pooled equal weight per case. Invalid rungs (>5% infra failures)
are dropped; if one of the two smallest is invalid or >1 invalid -> refuse (escalate)."""
import math, random
RUNGS = [8192, 16384, 32768, 65536, 131072]; CAP = 131072; FLOOR = 0.02
def mean(x): return sum(x) / len(x)
def se_paired(a, b, boot=10000, seed=0):
    d = [y - x for x, y in zip(a, b)]; n = len(d); m = mean(d)
    sd = math.sqrt(sum((v - m) ** 2 for v in d) / (n - 1)) if n > 1 else 0.0
    rng = random.Random(seed); bs = []
    for _ in range(boot):
        s = [d[rng.randrange(n)] for _ in range(n)]; bs.append(mean(s))
    bm = mean(bs); bse = math.sqrt(sum((v - bm) ** 2 for v in bs) / (len(bs) - 1))
    return max(sd / math.sqrt(n), bse)
def bstar(acc, invalid=(), boot=10000):
    rungs = [r for r in RUNGS if r in acc and r not in invalid]
    if len([r for r in RUNGS if r in invalid]) > 1 or any(r in invalid for r in RUNGS[:2]): raise RuntimeError("REFUSE: invalid rungs; escalate")
    n = {len(acc[r]) for r in rungs}; assert len(n) == 1, "case alignment"
    detail = []
    for i, r in enumerate(rungs):
        ok = True
        for r2 in rungs[i + 1:]:
            gain = mean(acc[r2]) - mean(acc[r]); tol = max(se_paired(acc[r], acc[r2], boot), FLOOR)
            detail.append((r, r2, gain, tol))
            if gain > tol: ok = False; break
        if ok: return r, detail
    return CAP, detail
