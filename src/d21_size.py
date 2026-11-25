"""D21-3 (D007, pre-registered): supply_s = floor(N_s * 1000/1950); T = largest T<=1000 with every quota <= min(supply_s, 0.4*T),
quotas filled open -> DSLD -> FDC. T < 800 -> STOP (no TEST freeze). Usage: d21_size.py N_open N_dsld N_fdc"""
import sys, math
N = dict(zip(["open", "dsld", "fdc"], map(int, sys.argv[1:4])))
sup = {k: math.floor(v * 1000 / 1950) for k, v in N.items()}
best = None
for T in range(1000, 0, -1):
    cap = math.floor(0.4 * T); q = {}; left = T
    for k in ["open", "dsld", "fdc"]:
        q[k] = min(sup[k], cap, left); left -= q[k]
    if left == 0: best = (T, q); break
print(dict(N=N, supply=sup, T=best[0] if best else 0, quotas=best[1] if best else None, stop=(not best or best[0] < 800)))
