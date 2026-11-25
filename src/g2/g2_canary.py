"""D011-2/3 canary check (Hub; counts only). Loads hold_keys.bin (+ hold_tabs.bin when present) from g2_det5.py,
injects a canary addendum into COPIES of both sides, and reports how many TRAIN-side canary items the detector flags.
Usage: g2_canary.py hold_keys.bin addendum.json -> prints {"n_train_items","n_hold_items","flagged"} only."""
import sys, json, os

sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src"))
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from c27.parse import parse_fdc_ingredients
import g2_det5 as G


def keys(it):
    if it["kind"] == "open_row":
        k = G.rowkeys([it["cells"]])[0]
        if "rows" in it:
            k |= G.tablekeys(it["rows"])
        return k
    cap, full, _ = parse_fdc_ingredients(it.get("ingredients"))
    k = G.txkeys(cap, full)
    k |= {G.gkey(g) for g in G.gtins(it.get("gtin"))}
    return k


def main(hb, add):
    b = open(hb, "rb").read()
    U = {b[i : i + 16] for i in range(0, len(b), 16)}
    tabpath = os.path.join(os.path.dirname(os.path.abspath(hb)), "hold_tabs.bin")
    if os.path.isfile(tabpath):
        tb = open(tabpath, "rb").read()
        U |= {tb[i : i + 16] for i in range(0, len(tb), 16)}
    a = json.load(open(add))
    for it in a.get("hold_add", []):
        U |= keys(it)
    flagged = sum(bool(keys(it) & U) for it in a.get("train_add", []))
    print(json.dumps({"n_train_items": len(a.get("train_add", [])), "n_hold_items": len(a.get("hold_add", [])), "flagged": flagged}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
