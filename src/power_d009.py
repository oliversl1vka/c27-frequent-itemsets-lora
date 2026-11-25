"""D009 PW-1..PW-5: power at T and n_req. Inputs only from the plan + P0 (no TEST outcomes)."""
import json, math
from statistics import NormalDist
N = NormalDist(); z975, z8 = N.inv_cdf(0.975), N.inv_cdf(0.8)
W = dict(dsld=0.30, fdc=0.30, open=0.40)
def deff(q): n = sum(q.values()); return n * sum(W[s] ** 2 / q[s] for s in q)
def power(delta, n_eff, sd): return N.cdf(delta * math.sqrt(n_eff) / sd - z975)
def n_req(delta, sd, de): return math.ceil(de * ((z975 + z8) * sd / delta) ** 2)
sd_plan = math.sqrt(0.4); sd_p0 = math.sqrt(2 * 0.516 * 0.484)
q = dict(open=156, dsld=185, fdc=227); n = 568; de = deff(q)
out = dict(inputs=dict(z975=z975, z8=z8, sd_plan=sd_plan, sd_p0_bound=sd_p0, weights=W, quotas=q, n=n, deff=de),
  check_plan=dict(mde_n1000=(z975 + z8) * sd_plan / math.sqrt(1000), mde_n800=(z975 + z8) * sd_plan / math.sqrt(800)))
for lab, sd in [("plan_psi0.4", sd_plan), ("p0_bound", sd_p0)]:
    for dl, d in [("deff", de), ("deff1", 1.0)]:
        out[f"{lab}_{dl}"] = dict(power_6p3=power(0.063, n / d, sd), power_5p0=power(0.05, n / d, sd), mde=(z975 + z8) * sd * math.sqrt(d / n), n_req_6p3=n_req(0.063, sd, d))
print(json.dumps(out, indent=1))
json.dump(out, open("evidence/power_d009.json", "w"), indent=1)
# PW-5 n_req under the 40 % cap with DSLD supply fixed (185) and FDC at its cap; open = remainder (minimum open needed)
for n in range(568, 1001):
    fdc = math.floor(0.4 * n); dsld = 185; op = n - fdc - dsld
    if op > fdc: continue
    qq = dict(open=op, dsld=dsld, fdc=fdc)
    if power(0.063, n / deff(qq), sd_plan) >= 0.8:
        need = dict(n=n, quotas=qq, deff=deff(qq), power=power(0.063, n / deff(qq), sd_plan), open_families_needed=math.ceil(op * 1950 / 1000), extra_open_families_vs_306=math.ceil(op * 1950 / 1000) - 306)
        print(json.dumps(need)); out["n_req_under_cap"] = need; break
json.dump(out, open("evidence/power_d009.json", "w"), indent=1)
