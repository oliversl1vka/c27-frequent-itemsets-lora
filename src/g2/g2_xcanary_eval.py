"""D011-3 cross-family canary scoring (synthetic items only). Per TRAIN-side item: detector flag vs agent label. Prints the confusion
matrix and, for disagreements, the agent's stated reason category only (no item content)."""
import argparse
import hashlib
import json
import os
import collections
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import g2_canary as K


def _atomic_json(path, obj):
    tmp = path + ".tmp"
    data = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    with open(tmp, "w") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def _pin_payload(pin_path):
    raw = open(pin_path, "rb").read()
    pin = json.loads(raw.decode())
    expected = sorted(pin["expected_clean_flagged"])
    return raw, pin, expected


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--out")
    p.add_argument("--nonce")
    p.add_argument("--pin")
    p.add_argument("canary_json")
    p.add_argument("hold_keys", nargs="?")
    args, _rest = p.parse_known_args()
    canary_path = args.canary_json
    d = json.load(open(canary_path))
    U = set()
    hold_keys_sha = hashlib.sha256(b"").hexdigest()
    if args.hold_keys:
        b = open(args.hold_keys, "rb").read()
        hold_keys_sha = hashlib.sha256(b).hexdigest()
        U = {b[i : i + 16] for i in range(0, len(b), 16)}
    for it in d["hold_add"]:
        U |= K.keys(it)
    M = collections.Counter()
    dis = []
    missed_leak_items = []
    clean_flagged_items = []
    for i, (it, e) in enumerate(zip(d["train_add"], d["expected"])):
        f = bool(K.keys(it) & U)
        M[(e["label"], "flagged" if f else "not_flagged")] += 1
        if e["label"] == "leak" and not f:
            missed_leak_items.append(i)
        if e["label"] != "leak" and f:
            clean_flagged_items.append(i)
        if (e["label"] == "leak") != f:
            dis.append({"i": i, "label": e["label"], "flagged": f, "reason": e["reason"][:240]})
    missed_leak_items.sort()
    clean_flagged_items.sort()
    confusion = {f"{a}|{b}": v for (a, b), v in sorted(M.items())}
    print(json.dumps({"confusion": confusion, "disagreements": dis}, indent=1, ensure_ascii=False))
    if args.out:
        items_sha = hashlib.sha256(open(canary_path, "rb").read()).hexdigest()
        n_missed_leaks = len(missed_leak_items)
        pin_obj = None
        pin_expected = None
        pin_items_sha_match = False
        if args.pin:
            pin_raw, pin_doc, pin_expected = _pin_payload(args.pin)
            pin_obj = {
                "sha256": hashlib.sha256(pin_raw).hexdigest(),
                "items_sha256": pin_doc["items_sha256"],
                "expected_clean_flagged": pin_expected,
            }
            pin_items_sha_match = pin_doc["items_sha256"] == items_sha
        clean_set = set(clean_flagged_items)
        if args.pin and pin_items_sha_match:
            exp_set = set(pin_expected)
            n_unexpected_overflags = len(clean_set - exp_set)
            n_missing_expected_overflags = len(exp_set - clean_set)
        elif args.pin:
            n_unexpected_overflags = len(clean_flagged_items)
            n_missing_expected_overflags = len(pin_expected)
        else:
            n_unexpected_overflags = len(clean_flagged_items)
            n_missing_expected_overflags = 0
        n_disagree_unpinned = (
            n_missed_leaks + n_unexpected_overflags + n_missing_expected_overflags
        )
        payload = {
            "kind": "G2_XCANARY_RESULT",
            "nonce": args.nonce or "",
            "hold_keys_sha256": hold_keys_sha,
            "items_sha256": items_sha,
            "confusion": confusion,
            "n_items": len(d["train_add"]),
            "n_disagree": len(dis),
            "missed_leak_items": missed_leak_items,
            "n_missed_leaks": n_missed_leaks,
            "clean_flagged_items": clean_flagged_items,
            "pin": pin_obj,
            "pin_items_sha_match": pin_items_sha_match,
            "n_unexpected_overflags": n_unexpected_overflags,
            "n_missing_expected_overflags": n_missing_expected_overflags,
            "n_disagree_unpinned": n_disagree_unpinned,
        }
        _atomic_json(args.out, payload)


if __name__ == "__main__":
    main()
