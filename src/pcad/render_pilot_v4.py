"""D011-4 PC-AD on real data, v4 port (D011-13 / D011-15 v5). Renders N PILOT cases (TRAIN-side, never TEST) with the frozen sampler's draw().
Replaces render_pilot.py, which keyed with g2_det v1 and read a stale ~/c27_data/g2/hold_keys.bin (found in the 12:15 CET dry check).
Refuses unless the G2 v5 run dir has det+verify OK counts, matching nonce/filter sha, key_version g2v5, and a valid G2V5_DET_VERIFY_OK_PROVISIONAL record;
real mode also requires G2_CONSENSUS_PASS (first line = det nonce). Filtering (strictest of both, D011-12): PILOT open families in
drop_open_families are dropped whole; PILOT product families with any member record in drop_products are dropped whole; then remaining open
rows / products are dropped on any det5 row/ingredient key in hold_keys.bin.
Public fixed key (not a salt). Writes cases JSON on the Hub only (0600); prints counts only.
Usage: render_pilot_v4.py units.jsonl train_pilot_assigned.json G2_RUNDIR OUT.json N [--provisional-dryrun]"""
import sys, os, json, hmac, hashlib, collections
from datetime import datetime
import pandas as pd
sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src")); sys.path.insert(0, os.path.expanduser("~/c27_ops/sampler/src/sampler"))
sys.path.insert(0, os.path.expanduser("~/c27_ops/g2"))
import sampler as S, g2_det5 as G, g2_consensus as C
H = os.path.expanduser("~/c27_data")
_REFUSE_G2 = "REFUSE: G2 v5 det+verify results missing, failing, or not from the same run"
_REFUSE_PROV = "REFUSE: G2 not PASS (PROVISIONAL)"


def g2_guard(g2, provisional_dryrun=False):
    det = json.load(open(f"{g2}/g2_det_result.json")); ver = json.load(open(f"{g2}/g2_verify_result.json")); filt = json.load(open(f"{g2}/trainside_filter.json"))
    fsha = hashlib.sha256(open(f"{g2}/trainside_filter.json", "rb").read()).hexdigest()
    det5_path = os.path.realpath(G.__file__)
    if det5_path.endswith(".pyc"):
        det5_path = det5_path[:-1]
    if not (det["counts"].get("G2_DET_STOPS_ZERO") == 1 and ver["counts"].get("G2_VERIFY_ZERO") == 1 and det["nonce"] == ver["nonce"] == filt["nonce"]
            and det["filter_sha256"] == ver["filter_sha256"] == fsha and filt.get("key_version") == "g2v5"
            and C.check_provisional(g2, det, ver, fsha, det5_path)):
        print(_REFUSE_G2); sys.exit(2)
    if not provisional_dryrun and not C.check_consensus(g2, det):
        print(_REFUSE_PROV); sys.exit(2)
    return det, ver, filt


def _provisional_dryrun_write(script, counts):
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    d = os.path.join(os.path.expanduser("~"), "c27_dryrun", f"{script}_{stamp}")
    os.makedirs(d, mode=0o700)
    payload = dict(counts); payload["mode"] = "PROVISIONAL_DRYRUN"
    p = os.path.join(d, "counts.json")
    with open(p, "w") as f: json.dump(payload, f)
    os.chmod(p, 0o600)


def run(up, tp, g2, outp, N, provisional_dryrun=False):
    g2_guard(g2, provisional_dryrun)
    pil = set(map(str, json.load(open(tp))["PILOT"])); b = open(f"{g2}/hold_keys.bin", "rb").read(); U = {b[i:i + 16] for i in range(0, len(b), 16)}
    assert len(b) % 16 == 0 and U, "hold_keys.bin empty or malformed"
    filt = json.load(open(f"{g2}/trainside_filter.json"))
    dropP = set(map(str, filt["drop_products"])); dropF = set(map(str, filt["drop_open_families"]))
    badfam = set()
    for p in [f"{H}/fam/union/families_union_dsld_fdc.parquet"]:
        d = pd.read_parquet(p, columns=["record_id", "family_id"])
        for rid, fid in zip(d.record_id.astype(str), d.family_id.astype(str)):
            if fid in pil and rid in dropP: badfam.add(fid)
    C = collections.Counter(); units = []
    for line in open(up):
        u = json.loads(line); u["family_id"] = str(u["family_id"])
        if u["family_id"] not in pil: continue
        if u["source_type"] == "open":
            if u["family_id"] in dropF: C["pilot_open_families_dropped_g2"] += 1; continue
            for t in u["tables"]:
                keep = [r for r in t["rows"] if not (G.rowkeys([r])[0] & U)]; C["open_rows_dropped"] += len(t["rows"]) - len(keep); t["rows"] = keep
        else:
            if u["family_id"] in badfam: C["pilot_product_families_dropped_g2"] += 1; continue
            keep = [p for p in u["products"] if not (G.txkeys(p["tx"], p["tx"]) & U)]; C["products_dropped"] += len(u["products"]) - len(keep); u["products"] = keep
        units.append(u); C[f"pilot_units_{u['source_type']}"] += 1
    key = b"c27-pcad-pilot-v1"
    order = sorted(units, key=lambda u: hmac.new(key, u["family_id"].encode(), hashlib.sha256).hexdigest())
    want = {("open", "attribute"): N // 2, ("fdc", "transaction"): N // 4, ("dsld", "transaction"): N - N // 2 - N // 4}
    cases = []
    for (st, sf), k in want.items():
        got = 0
        for u in order:
            if u["source_type"] != st or got >= k: continue
            for j in range(5):
                c, r = S.draw(u, key, j, sf)
                if c is not None: c["id"] = f"pcad-{st}-{got}"; cases.append(c); got += 1; break
        C[f"cases_{st}_{sf}"] = got
    C["g2_nonce_ok"] = 1
    if provisional_dryrun:
        _provisional_dryrun_write("render_pilot_v4", dict(C)); print(json.dumps(dict(C))); return
    json.dump(cases, open(outp, "w")); os.chmod(outp, 0o600); print(json.dumps(dict(C)))


if __name__ == "__main__":
    args = sys.argv[1:]
    dry = bool(args and args[-1] == "--provisional-dryrun")
    if dry: args = args[:-1]
    if len(args) != 5:
        print("usage: render_pilot_v4.py units.jsonl train_pilot_assigned.json G2_RUNDIR OUT.json N [--provisional-dryrun]", file=sys.stderr); sys.exit(1)
    run(args[0], args[1], args[2], args[3], int(args[4]), provisional_dryrun=dry)
