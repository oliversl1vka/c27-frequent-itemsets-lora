"""D011-43 (consult d043a SHOULDs): workflow pins agree with manifests/plan_g2_pins.json."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / "vault-staging/d011_37/.github/workflows"
PINS = json.loads((ROOT / "manifests/plan_g2_pins.json").read_text())


def _flat(d):
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out.update(_flat(v))
        else:
            out[k] = v
    return out


FLAT = _flat(PINS)


def test_receipt_cosign_shas_match_plan_pins():
    s = (WF / "g2-receipt.yml").read_text()
    assert re.search(r'COSIGN_SHA256="([0-9a-f]{64})"', s).group(1) == FLAT["cosign_bin_sha256"]
    assert re.search(r'COSIGN_PUB_SHA256="([0-9a-f]{64})"', s).group(1) == FLAT["cosign_pub_sha256"]
    assert "REPLACE_WITH_PINNED" not in s


def test_escrow_cosign_pub_matches_plan_pin():
    pub = ROOT / "vault-staging/d011_37/escrow/cosign.pub"
    assert hashlib.sha256(pub.read_bytes()).hexdigest() == FLAT["cosign_pub_sha256"]


def test_actions_pinned_by_sha():
    for wf in WF.glob("*.yml"):
        for m in re.finditer(r"uses:\s*(\S+)", wf.read_text()):
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", m.group(1)), (wf.name, m.group(1))
