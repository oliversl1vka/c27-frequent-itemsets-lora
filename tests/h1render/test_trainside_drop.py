"""D011-50 TRAIN-side drop: ties-at-max rule and strictly-lower recompute (synthetic)."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("tsd", ROOT / "src" / "h1render" / "h1render_trainside_drop.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


def _idx(sets):
    inv = {}
    for i, s in enumerate(sets):
        for x in s: inv.setdefault(x, []).append(i)
    return inv


def test_ties_dropped_and_after_strictly_lower():
    tsets = [{"a", "b", "c"}, {"a", "b", "c"}, {"a", "b", "x"}, {"q"}]
    fam = {0: "F0", 1: "F1", 2: "F2", 3: "F3"}
    case = {"surface": "transaction", "source_type": "fdc", "rows": [["a", "b", "c"], ["q"]]}
    best, best3 = m.per_record_best(case, tsets, _idx(tsets), [], {}, [], {}, str)
    fam_of = lambda k: fam[k[1]]
    drop, st = m.plan_drop([best], fam_of)
    assert drop == {"F0", "F1", "F3"} and st[0]["max_before"] == 1.0 and st[0]["tied_records"] == 3  # 'q' row also exact (1-item)
    a, a3 = m.after_drop(best, best3, fam_of, drop)
    assert a == 0.5 and a3 == 0.5 and a < st[0]["max_before"]


def test_attribute_ge3_tracking():
    tattr = [{"k1": "v1", "k2": "v2", "k3": "v3"}, {"k1": "v1", "k2": None, "k3": None}]
    ainv = {("k1", "v1"): [0, 1], ("k2", "v2"): [0], ("k3", "v3"): [0]}
    case = {"surface": "attribute", "source_type": "fdc", "table": [{"k1": "v1", "k2": "v2", "k3": "v3"}, {"k1": "v1", "k2": None, "k3": None}]}
    best, best3 = m.per_record_best(case, [], {}, tattr, ainv, [], {}, str)
    assert best[("a", 0)] == 1.0 and best[("a", 1)] == 1.0 and best3[("a", 1)] == round(1 / 3, 10) or abs(best3[("a", 1)] - 1 / 3) < 1e-9
    drop, _ = m.plan_drop([best], lambda k: f"F{k[1]}")
    assert drop == {"F0", "F1"} and m.after_drop(best, best3, lambda k: f"F{k[1]}", drop) == (0.0, 0.0)
