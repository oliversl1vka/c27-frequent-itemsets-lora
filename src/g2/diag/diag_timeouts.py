"""D011-17: the run-2 records that hit the 900 s limit: file size, suffix, path kind. Hashed ids only."""
import sys, os, json, hashlib, re
sys.path.insert(0, os.path.expanduser("~/c27_ops/g2"))
import g2_det5 as G
R = sys.argv[1]
to = set()
for ln in open(f"{R}/progress.log"):
    m = re.match(r"slow id=(\w+) side=(\w) rows=\d+ elapsed=([\d.]+)", ln)
    if m and float(m.group(3)) >= 880: to.add(m.group(1))
P = G.paths()
for rid, ps in P.items():
    h = hashlib.sha256(str(rid).encode()).hexdigest()[:12]
    if h in to:
        for p in ps:
            sz = p[0].stat().st_size if p[0].exists() else -1
            print("P", h, p[1], p[0].suffix.casefold(), f"{sz/2**20:.0f}MiB")
print("P n_timeouts", len(to))
