import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src", "sapa"))
import plateau_bstar as P
def flat(p, n=196): k = round(p * n); return [1.0] * k + [0.0] * (n - k)
def test_flat_picks_smallest():
    assert P.bstar({r: flat(0.6) for r in P.RUNGS}, boot=200)[0] == 8192
def test_big_jump_moves_up():
    acc = {8192: flat(0.3), 16384: flat(0.6), 32768: flat(0.6), 65536: flat(0.61), 131072: flat(0.61)}
    assert P.bstar(acc, boot=200)[0] == 16384
def test_monotone_rise_hits_cap():
    acc = {r: flat(0.2 + 0.15 * i) for i, r in enumerate(P.RUNGS)}
    assert P.bstar(acc, boot=200)[0] == 131072
def test_refuse_small_invalid():
    try: P.bstar({r: flat(0.5) for r in P.RUNGS}, invalid=(8192,), boot=50); assert False
    except RuntimeError: pass
