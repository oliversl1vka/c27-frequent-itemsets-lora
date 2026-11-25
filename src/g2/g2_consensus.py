"""G2 v5 provisional marker and research consensus (stdlib only)."""
import hashlib
import json
import os

PROV = "G2V5_DET_VERIFY_OK_PROVISIONAL"
CONS = "G2_CONSENSUS_PASS"
_MARKER = PROV
_XCANARY = "XCANARY_RESULT.json"
XCANARY_PIN = {
    "sha256": "114bd75a3fa6fdaf0779fb9461b582a8264966ac1a9de47ae6245383a84a6a3a",
    "items_sha256": "3c4671c87480b00d94abea9c90d69a717f8f9e419c3e25d7dcfc3bd149dcd521",
    "expected_clean_flagged": [52, 55, 56, 57, 58],
}
_KEY_SHA_KEYS = (
    "hold_keys.bin",
    "hold_tabs.bin",
    "keyhash_det.jsonl",
    "keyhash_verify.jsonl",
)
_REQ_STR = (
    "kind",
    "nonce",
    "filter_sha256",
    "det_counts_sha256",
    "verify_counts_sha256",
    "python_version",
    "run_script_path",
)
_REQ_DICT = ("code_sha256", "input_sha256", "input_paths", "key_sha256")


def _marker_path(g2dir):
    return os.path.join(g2dir, _MARKER)


def _consensus_path(g2dir):
    return os.path.join(g2dir, CONS)


def _file_sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _valid_record(record):
    if not isinstance(record, dict):
        return False
    if record.get("kind") != PROV:
        return False
    for k in _REQ_STR:
        if not isinstance(record.get(k), str):
            return False
    for k in _REQ_DICT:
        d = record.get(k)
        if not isinstance(d, dict):
            return False
        for kk, vv in d.items():
            if not isinstance(kk, str) or not isinstance(vv, str):
                return False
    ks = record["key_sha256"]
    for k in _KEY_SHA_KEYS:
        if k not in ks:
            return False
    return True


def _resolve_code_rundir(g2dir, fifth, sixth=None):
    if sixth is not None:
        return fifth, sixth
    if fifth is None:
        return None, g2dir
    if os.path.isfile(fifth):
        return os.path.dirname(os.path.abspath(fifth)), g2dir
    return fifth, g2dir


def load_provisional(g2dir):
    try:
        raw = open(_marker_path(g2dir), "rb").read()
        text = raw.decode()
    except OSError:
        return None
    lines = text.splitlines()
    if len(lines) < 2:
        return None
    try:
        record = json.loads(lines[1])
    except (json.JSONDecodeError, IndexError, TypeError, ValueError):
        return None
    if not isinstance(record, dict):
        return None
    if lines[0] != record.get("nonce") or record.get("kind") != PROV:
        return None
    if not _valid_record(record):
        return None
    return record


def check_provisional(g2dir, det, ver, fsha, code_dir_or_legacy=None, rundir=None):
    record = load_provisional(g2dir)
    if record is None:
        return False
    code_dir, rundir = _resolve_code_rundir(g2dir, code_dir_or_legacy, rundir)
    if code_dir is None:
        return False
    if record.get("nonce") != det.get("nonce") or record.get("nonce") != ver.get("nonce"):
        return False
    if record.get("filter_sha256") != fsha:
        return False
    if not record.get("python_version"):
        return False
    code = record.get("code_sha256") or {}
    run_script = record.get("run_script_path")
    for fn, want in code.items():
        if fn == "run_g2v5.sh":
            path = run_script
        else:
            path = os.path.join(code_dir, fn)
        try:
            got = _file_sha256(path)
        except OSError:
            return False
        if got != want:
            return False
    inputs = record.get("input_sha256") or {}
    paths = record.get("input_paths") or {}
    for name, want in inputs.items():
        ip = paths.get(name)
        if not ip:
            return False
        try:
            got = _file_sha256(ip)
        except OSError:
            return False
        if got != want:
            return False
    key_sha = record.get("key_sha256") or {}
    for kn in _KEY_SHA_KEYS:
        want = key_sha.get(kn)
        if not want:
            return False
        try:
            got = _file_sha256(os.path.join(rundir, kn))
        except OSError:
            return False
        if got != want:
            return False
    det_sha = hashlib.sha256(json.dumps(det["counts"], sort_keys=True).encode()).hexdigest()
    ver_sha = hashlib.sha256(json.dumps(ver["counts"], sort_keys=True).encode()).hexdigest()
    if record.get("det_counts_sha256") != det_sha:
        return False
    if record.get("verify_counts_sha256") != ver_sha:
        return False
    return True


def _xcanary_pinned_ok(xc):
    pin = xc.get("pin")
    if not isinstance(pin, dict):
        return False
    if pin.get("sha256") != XCANARY_PIN["sha256"]:
        return False
    if pin.get("items_sha256") != XCANARY_PIN["items_sha256"]:
        return False
    n_missed = xc.get("n_missed_leaks")
    if type(n_missed) is not int or n_missed != 0:
        return False
    conf = xc.get("confusion") or {}
    if conf.get("leak|not_flagged", 0) != 0:
        return False
    if xc.get("items_sha256") != XCANARY_PIN["items_sha256"]:
        return False
    if xc.get("pin_items_sha_match") is not True:
        return False
    if sorted(xc.get("clean_flagged_items") or []) != XCANARY_PIN["expected_clean_flagged"]:
        return False
    if xc.get("n_unexpected_overflags") != 0:
        return False
    if xc.get("n_missing_expected_overflags") != 0:
        return False
    if xc.get("n_disagree_unpinned") != 0:
        return False
    if xc.get("n_disagree") != len(XCANARY_PIN["expected_clean_flagged"]):
        return False
    return True


def _xcanary_ok(rundir, record, det):
    path = os.path.join(rundir, _XCANARY)
    try:
        with open(path, "rb") as f:
            xc = json.loads(f.read().decode())
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return False
    if not isinstance(xc, dict) or xc.get("kind") != "G2_XCANARY_RESULT":
        return False
    if xc.get("nonce") != det.get("nonce") or xc.get("nonce") != record.get("nonce"):
        return False
    hold_want = (record.get("key_sha256") or {}).get("hold_keys.bin")
    if not hold_want or xc.get("hold_keys_sha256") != hold_want:
        return False
    n_dis = xc.get("n_disagree", 1)
    if n_dis == 0:
        pass
    elif not _xcanary_pinned_ok(xc):
        return False
    if not (isinstance(xc.get("n_items"), int) and xc["n_items"] > 0):
        return False
    return True


def check_consensus(g2dir, det, ver=None, fsha=None, code_dir_or_legacy=None, rundir=None):
    if ver is None:
        try:
            ver = json.load(open(os.path.join(g2dir, "g2_verify_result.json")))
        except (OSError, json.JSONDecodeError):
            return False
    if fsha is None:
        try:
            fsha = _file_sha256(os.path.join(g2dir, "trainside_filter.json"))
        except OSError:
            return False
    resolved_code, resolved_run = _resolve_code_rundir(g2dir, code_dir_or_legacy, rundir)
    if not check_provisional(g2dir, det, ver, fsha, resolved_code, resolved_run):
        return False
    record = load_provisional(g2dir)
    if record is None:
        return False
    try:
        raw = open(_consensus_path(g2dir), "rb").read()
        marker_raw = open(_marker_path(g2dir), "rb").read()
    except OSError:
        return False
    lines = raw.decode().splitlines()
    if len(lines) < 2:
        return False
    if lines[0].strip() != det.get("nonce"):
        return False
    want = hashlib.sha256(marker_raw).hexdigest()
    if lines[1].strip() != want:
        return False
    if not _xcanary_ok(resolved_run, record, det):
        return False
    return True


def write_consensus(g2dir):
    record = load_provisional(g2dir)
    if record is None:
        raise RuntimeError("no provisional marker")
    marker_raw = open(_marker_path(g2dir), "rb").read()
    nonce = record["nonce"]
    line2 = hashlib.sha256(marker_raw).hexdigest()
    path = _consensus_path(g2dir)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(nonce + "\n")
        f.write(line2 + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    os.chmod(path, 0o600)
    return path
