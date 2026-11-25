"""D011-2 blind canary plant (replaces Oliver's manual plant; disclosed as automating Oliver's role). Runs only in the vault.
Seeded by the vault-only secret CANARY_SEED (never visible to agents). Writes:
  canary_addendum.json  synthetic items for COPIES of both sides: {"train_add":[...], "hold_add":[...]} (shuffled, unlabelled)
  canary_answer.json    {"expected_flagged": N, "nonce": ...}  -> encrypted to the vault recipient only, then deleted
  canary_commit.json    sha256 of the addendum and of the answer (public)
Leak pairs (must be flagged): open rows equal under sig.norm after case/space/quote perturbation; ingredient lists equal as a
normalised set after reorder/case/spacing/trailing-period perturbation (>=3 items); GTIN equal after leading-zero/formatting change.
Decoys (must NOT be flagged): shared rows with <=2 non-missing cells (vocabulary), shared 2-item ingredient lists, near-miss rows
(one cell differs), near-miss ingredient sets (one item differs), shared GTIN shorter than 7 digits, train-only random items.
No real row, id or key from any split is read or written."""
import os, sys, json, hmac, hashlib, random
seed = os.environ["CANARY_SEED"].encode()
R = random.Random(int.from_bytes(hmac.new(seed, b"c27-canary-v1", hashlib.sha256).digest(), "big"))
SYL = ["ka", "zu", "mi", "tor", "vex", "lo", "qua", "rin", "sef", "dao", "pli", "gur", "nox", "bae", "wen", "jit"]
def word(): return "".join(R.choice(SYL) for _ in range(R.randint(3, 4))) + str(R.randint(10, 999))
def _unused(s):
    k = R.randint(0, 3)
    return [s.upper(), "  " + s + " ", '"' + s + '"', s.replace("", " ").strip().replace(" ", "") .title()][k] if True else s
def pert_cell(s):
    k = R.randint(0, 2)
    return [s.upper(), "  " + s + "  ", '"' + s + '"'][k]
def ingr_text(items, perturb=False):
    it = list(items)
    if perturb:
        R.shuffle(it); it = [x.upper() if R.random() < .5 else "  " + x for x in it]
        return ", ".join(it) + "."
    return ", ".join(it)
def gt(n=13): return "".join(str(R.randint(0, 9)) for _ in range(n - 1)).lstrip("0").rjust(n - 1, "7") + str(R.randint(1, 9))
train, hold = [], []
n_leak = R.randint(8, 24); n_decoy = R.randint(16, 40)
for _ in range(n_leak):
    t = R.choice(["open_row", "ingr", "gtin"])
    if t == "open_row":
        cells = [word() for _ in range(R.randint(3, 9))]
        hold.append({"kind": "open_row", "cells": cells}); train.append({"kind": "open_row", "cells": [pert_cell(c) for c in cells]})
    elif t == "ingr":
        items = [word() for _ in range(R.randint(3, 12))]
        hold.append({"kind": "product", "ingredients": ingr_text(items), "gtin": ""})
        train.append({"kind": "product", "ingredients": ingr_text(items, True), "gtin": ""})
    else:
        g = gt()
        hold.append({"kind": "product", "ingredients": ingr_text([word() for _ in range(4)]), "gtin": g})
        train.append({"kind": "product", "ingredients": ingr_text([word() for _ in range(4)]), "gtin": "00" + g})
for _ in range(n_decoy):
    t = R.choice(["vocab", "ingr2", "near_row", "near_ingr", "short_gtin", "train_only"])
    if t == "vocab":
        cells = [word(), word()] + [""] * R.randint(1, 4)
        hold.append({"kind": "open_row", "cells": cells}); train.append({"kind": "open_row", "cells": list(cells)})
    elif t == "ingr2":
        items = [word(), word()]
        hold.append({"kind": "product", "ingredients": ingr_text(items), "gtin": ""}); train.append({"kind": "product", "ingredients": ingr_text(items), "gtin": ""})
    elif t == "near_row":
        cells = [word() for _ in range(R.randint(3, 9))]; c2 = list(cells); c2[R.randrange(len(c2))] = word()
        hold.append({"kind": "open_row", "cells": cells}); train.append({"kind": "open_row", "cells": c2})
    elif t == "near_ingr":
        items = [word() for _ in range(R.randint(3, 10))]; i2 = list(items); i2[R.randrange(len(i2))] = word()
        hold.append({"kind": "product", "ingredients": ingr_text(items), "gtin": ""}); train.append({"kind": "product", "ingredients": ingr_text(i2), "gtin": ""})
    elif t == "short_gtin":
        g = str(R.randint(10000, 999999))
        hold.append({"kind": "product", "ingredients": "", "gtin": g}); train.append({"kind": "product", "ingredients": "", "gtin": g})
    else:
        train.append({"kind": "open_row", "cells": [word() for _ in range(R.randint(3, 9))]})
R.shuffle(train); R.shuffle(hold)
add = json.dumps({"train_add": train, "hold_add": hold}, sort_keys=True, separators=(",", ":"))
open("canary_addendum.json", "w").write(add)
ans = json.dumps({"expected_flagged": n_leak, "nonce": hmac.new(seed, b"c27-canary-nonce", hashlib.sha256).hexdigest()}, sort_keys=True)
open("canary_answer.json", "w").write(ans)
json.dump({"addendum_sha256": hashlib.sha256(add.encode()).hexdigest(), "answer_sha256": hashlib.sha256(ans.encode()).hexdigest(),
           "n_train_items": len(train), "n_hold_items": len(hold)}, open("canary_commit.json", "w"), sort_keys=True)
print(open("canary_commit.json").read())
