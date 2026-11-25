"""Plan-G2 launch guard v2: consensus + g2g3 report + signed receipt + deployed code pins (no env overrides)."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_G2_RUNDIR = "~/c27_data/g2/run_20261031_100055"
DEFAULT_PLAN_DIR = "~/c27_data/plan_g2"
DEFAULT_G2_CODE_DIR = "~/c27_ops/g2"

_SHA256_KEYS = (
    "g2_consensus_sha256",
    "hub_marker_sha256",
    "xcanary_sha256",
    "cosign_pub_sha256",
    "cosign_bin_sha256",
    "units_sha256",
)
_MARKER = "G2V5_DET_VERIFY_OK_PROVISIONAL"
_XCANARY = "XCANARY_RESULT.json"
_SELF_CANARY_KINDS = ("c26", "c26v", "exact", "gtin", "near_dup", "renamed", "utx")
_OPTIONAL_C26_CHECKS = ("c26_row_matches", "c26_minhash_near_matches")
_TRAIN_RENDER_REL = "src/h1render/train_render.py"
_SAMPLER_REL = "src/sampler/sampler.py"


def _file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _valid_sha256(s: object) -> bool:
    return isinstance(s, str) and len(s) == 64 and all(c in "0123456789abcdef" for c in s)


def _valid_c27_sha(s: object) -> bool:
    return isinstance(s, str) and len(s) == 40 and all(c in "0123456789abcdef" for c in s)


def _expand(path: str | None) -> str | None:
    if path is None:
        return None
    return os.path.expanduser(path)


def _default_pins_path() -> str:
    return os.path.join(_REPO_ROOT, "manifests", "plan_g2_pins.json")


def _load_pins(pins_path: str) -> tuple[dict | None, str]:
    try:
        with open(pins_path, "rb") as f:
            raw = f.read()
        pins = json.loads(raw.decode("utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None, "pins unreadable"
    if not isinstance(pins, dict) or pins.get("kind") != "C27_PLAN_G2_PINS":
        return None, "bad pins kind"
    for key in _SHA256_KEYS:
        val = pins.get(key)
        if not isinstance(val, str) or val.startswith("REPLACE_") or not _valid_sha256(val):
            return None, "pins not set"
    req = pins.get("required_zero_checks")
    if not isinstance(req, list) or not req or not all(isinstance(x, str) and x for x in req):
        return None, "bad required_zero_checks"
    if not isinstance(pins.get("cosign_path"), str) or not pins.get("cosign_path"):
        return None, "bad cosign_path"
    canary = pins.get("canary")
    if not isinstance(canary, dict):
        return None, "bad canary pins"
    if not isinstance(canary.get("plant_run_id"), str) or not canary.get("plant_run_id"):
        return None, "bad canary pins"
    if not isinstance(canary.get("detector_ref"), str) or not canary.get("detector_ref"):
        return None, "bad canary pins"
    if pins.get("bundle_format") != 2:
        return None, "bad bundle_format pin"
    if not isinstance(pins.get("canon_version"), str) or not pins.get("canon_version"):
        return None, "bad canon_version pin"
    waiver = pins.get("c26_waiver")
    if waiver is not None and not isinstance(waiver, str):
        return None, "bad c26_waiver pin"
    pins["_raw_bytes"] = raw
    return pins, ""


def _import_g2_consensus(code_dir: str):
    mod_path = os.path.join(code_dir, "g2_consensus.py")
    spec = importlib.util.spec_from_file_location("g2_consensus_plan_gate", mod_path)
    if spec is None or spec.loader is None:
        raise ImportError("g2_consensus load failed")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def consensus_check(rundir: str, code_dir: str) -> bool:
    det = json.load(open(os.path.join(rundir, "g2_det_result.json")))
    ver = json.load(open(os.path.join(rundir, "g2_verify_result.json")))
    fsha = _file_sha256(os.path.join(rundir, "trainside_filter.json"))
    mod = _import_g2_consensus(code_dir)
    return mod.check_consensus(rundir, det, ver, fsha, code_dir, rundir) is True


def cosign_verify(cosign_bin: str, pub: str, sig: str, blob: str) -> bool:
    try:
        r = subprocess.run(
            [
                cosign_bin,
                "verify-blob",
                "--key",
                pub,
                "--signature",
                sig,
                "--insecure-ignore-tlog=true",
                blob,
            ],
            capture_output=True,
            timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0


def _import_h1render_gate():
    base = os.path.dirname(os.path.abspath(__file__))
    gate_py = os.path.join(base, "h1render_gate.py")
    spec = importlib.util.spec_from_file_location("h1render_gate_plan", gate_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _check_report(report_path: str, pins: dict) -> str | None:
    try:
        with open(report_path, "rb") as f:
            report = json.load(f)
    except (OSError, json.JSONDecodeError):
        return "g2g3 report unreadable"
    if report.get("kind") != "C27_G2G3_REPORT":
        return "g2g3 report kind"
    if report.get("mode") != "pretrain":
        return "g2g3 report mode"
    if report.get("pass") is not True:
        return "g2g3 report not pass"
    if report.get("bundle_format") != pins.get("bundle_format"):
        return "g2g3 bundle_format"
    if report.get("canon_version") != pins.get("canon_version"):
        return "g2g3 canon_version"
    sc = report.get("self_canary")
    if not isinstance(sc, dict):
        return "self_canary missing"
    planted = sc.get("planted")
    detected = sc.get("detected")
    if not (
        isinstance(planted, int)
        and not isinstance(planted, bool)
        and isinstance(detected, int)
        and not isinstance(detected, bool)
        and planted == detected
        and planted > 0
    ):
        return "self_canary zero"
    if sorted(sc.get("kinds") or []) != sorted(_SELF_CANARY_KINDS) or planted != len(_SELF_CANARY_KINDS):
        return "self_canary kinds"  # D011-39 (Sonnet d039 N9): all 7 pinned kinds must be planted and detected
    checks = report.get("checks")
    if not isinstance(checks, dict) or not checks:
        return "g2g3 checks empty"
    not_run = report.get("not_run")
    if not_run is None:
        not_run = []
    if not isinstance(not_run, list):
        return "g2g3 not_run shape"
    for name in _OPTIONAL_C26_CHECKS:
        if name in not_run:
            if pins.get("c26_waiver") is None:
                return f"c26 waiver required ({name} not_run)"
        elif name in checks:
            c = checks.get(name)
            if not isinstance(c, dict) or c.get("must_be_zero") is not True:
                return f"g2g3 missing check {name}"
            count = c.get("count")
            if not isinstance(count, int) or isinstance(count, bool) or count != 0:
                return f"g2g3 check {name} nonzero"
    for name, c in checks.items():
        if not isinstance(c, dict):
            return "g2g3 check shape"
        if name in not_run:
            # D011-39 (Sonnet d039 N1): waived/not-run checks carry count null; only the waived C26 ones may be not_run.
            if name not in _OPTIONAL_C26_CHECKS or c.get("count") is not None:
                return f"g2g3 not_run check {name}"
            continue
        if c.get("must_be_zero"):
            count = c.get("count")
            if not isinstance(count, int) or isinstance(count, bool):
                return f"g2g3 check {name} count"
            if count != 0:
                return f"g2g3 check {name} nonzero"
    for name in not_run:
        if name not in _OPTIONAL_C26_CHECKS:
            return f"g2g3 not_run {name}"
    for name in pins["required_zero_checks"]:
        c = checks.get(name)
        if not isinstance(c, dict) or c.get("must_be_zero") is not True:
            return f"g2g3 missing check {name}"
    if not _valid_c27_sha(report.get("c27_sha")):
        return "g2g3 c27_sha"
    return None


def _check_rehash(plan_dir: str, receipt: dict) -> str | None:
    rehash_path = os.path.join(plan_dir, "rehash.json")
    if not os.path.isfile(rehash_path):
        return "rehash missing"
    try:
        rehash = json.load(open(rehash_path))
    except (OSError, json.JSONDecodeError):
        return "rehash unreadable"
    if rehash.get("kind") != "C27_G2G3_REHASH":
        return "rehash kind"
    if rehash.get("pass") is not True:
        return "rehash not pass"
    bundle_path = os.path.join(plan_dir, "train_hashes.jsonl.gz")
    bundle_sha = _file_sha256(bundle_path)
    if rehash.get("bundle_plain_sha256") != bundle_sha:
        return "rehash bundle sha"
    rehash_sha = _file_sha256(rehash_path)
    if receipt.get("rehash_sha256") != rehash_sha:
        return "receipt rehash sha"
    return None


def _check_receipt(
    plan_dir: str,
    pins: dict,
    pins_path: str,
    rundir: str,
    report_path: str,
    report: dict,
) -> str | None:
    receipt_path = os.path.join(plan_dir, "receipt.json")
    sig_path = os.path.join(plan_dir, "receipt.sig")
    pub_path = os.path.join(plan_dir, "cosign.pub")
    marker_path = os.path.join(rundir, _MARKER)
    xcanary_path = os.path.join(rundir, _XCANARY)
    for p in (receipt_path, sig_path, pub_path):
        if not os.path.isfile(p):
            return "receipt files missing"
    try:
        receipt = json.load(open(receipt_path))
    except (OSError, json.JSONDecodeError):
        return "receipt unreadable"
    if receipt.get("kind") != "C27_G2_RECEIPT":
        return "receipt kind"
    if receipt.get("scope") != "G2":
        return "receipt scope"
    pins_raw = pins.get("_raw_bytes")
    if pins_raw is None:
        try:
            pins_raw = open(pins_path, "rb").read()
        except OSError:
            return "pins unreadable"
    plan_pins_sha = hashlib.sha256(pins_raw).hexdigest()
    if receipt.get("plan_pins_sha256") != plan_pins_sha:
        return "receipt plan_pins sha"
    if not _valid_sha256(receipt.get("pins_sha256")):
        return "receipt pins_sha256"
    rc = receipt.get("canary")
    pc = pins.get("canary") or {}
    if not isinstance(rc, dict):
        return "receipt canary shape"
    vid = rc.get("verify_run_id")
    if not isinstance(vid, str) or not re.fullmatch(r"\d+", vid):
        return "receipt canary verify_run_id"
    if rc.get("plant_run_id") != pc.get("plant_run_id"):
        return "receipt canary plant_run_id"
    if rc.get("detector_ref") != pc.get("detector_ref"):
        return "receipt canary detector_ref"
    if not _valid_sha256(rc.get("verdict_sha256")):
        return "receipt canary verdict_sha256"
    if str(receipt.get("canary_verify_run_id")) != vid:
        return "receipt canary run id binding"
    if receipt.get("pins_sha256") != report.get("pins_sha256"):
        return "receipt vault pins sha"
    marker_sha = _file_sha256(marker_path)
    xcanary_sha = _file_sha256(xcanary_path)
    if marker_sha != pins["hub_marker_sha256"]:
        return "receipt hub marker sha"
    if xcanary_sha != pins["xcanary_sha256"]:
        return "receipt xcanary sha"
    if receipt.get("hub_marker_sha256") != marker_sha:
        return "receipt hub_marker field"
    if receipt.get("xcanary_sha256") != xcanary_sha:
        return "receipt xcanary field"
    rep_sha = _file_sha256(report_path)
    if receipt.get("g2g3_report_sha256") != rep_sha:
        return "receipt report sha"
    if receipt.get("c27_sha") != report.get("c27_sha"):
        return "receipt c27_sha"
    rerr = _check_rehash(plan_dir, receipt)
    if rerr:
        return rerr
    if _file_sha256(pub_path) != pins["cosign_pub_sha256"]:
        return "cosign pub sha"
    cosign_bin = _expand(pins["cosign_path"])
    if not cosign_bin or not os.path.isfile(cosign_bin):
        return "cosign bin missing"
    if _file_sha256(cosign_bin) != pins["cosign_bin_sha256"]:
        return "cosign bin sha"
    if not cosign_verify(cosign_bin, pub_path, sig_path, receipt_path):
        return "cosign verify failed"
    return None


def _parse_bundle_header(first_line: dict) -> dict | None:
    if first_line.get("kind") == "C27_TRAIN_HASHES":
        return first_line
    if first_line.get("t") == "header" and first_line.get("kind") == "C27_TRAIN_HASHES":
        return first_line
    return None


def _check_deployed_code(header: dict, pins: dict) -> str | None:
    if header.get("canon_version") != pins.get("canon_version"):
        return "train bundle canon_version"
    code = header.get("code_sha256")
    if not isinstance(code, dict) or not code:
        return "train bundle code_sha256 missing"
    for rel, expected in code.items():
        if not isinstance(rel, str) or not _valid_sha256(expected):
            return "train bundle code_sha256 entry"
        path = os.path.join(_REPO_ROOT, rel)
        if not os.path.isfile(path):
            return f"deployed code missing {rel}"
        if _file_sha256(path) != expected:
            return f"deployed code sha mismatch {rel}"
    return None


def _zero_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v == 0


def _check_footer_counts(footer: dict) -> str | None:
    """D011-39 (Sonnet d039 N3): producer coverage counters must show no silent loss."""
    if footer.get("t") != "footer":
        return "train bundle footer"
    counts = footer.get("counts")
    if not isinstance(counts, dict):
        return "train bundle footer counts"
    if not _zero_int(counts.get("raw_products_missing")):
        return "train bundle raw_products_missing"
    if not _zero_int(counts.get("canon_ab_disagree")):
        return "train bundle canon_ab_disagree"
    hc = footer.get("hold_check")
    if not isinstance(hc, dict) or not hc or not all(_zero_int(v) for v in hc.values()):
        return "train bundle hold_check"
    if "c26_value_check" in counts:
        return "train bundle c26_value_check not run"
    tn = counts.get("c26_tables_n")
    if not isinstance(tn, int) or isinstance(tn, bool) or tn <= 0:
        return "train bundle c26_tables_n"
    nc = footer.get("n_case")
    if not isinstance(nc, int) or isinstance(nc, bool) or nc <= 0:
        return "train bundle n_case"
    return None


def _check_train_bundle(
    plan_dir: str,
    report: dict,
    hub_marker_sha: str,
    units_sha: str,
    filter_sha: str,
    pins: dict,
) -> tuple[set[str] | None, dict | None, str | None]:
    bundle_path = os.path.join(plan_dir, "train_hashes.jsonl.gz")
    if not os.path.isfile(bundle_path):
        return None, None, "train bundle missing"
    inputs = report.get("inputs_sha256")
    if not isinstance(inputs, dict):
        return None, None, "report inputs_sha256"
    expected = inputs.get("train_hashes")
    if not _valid_sha256(expected):
        return None, None, "report train_hashes sha"
    if _file_sha256(bundle_path) != expected:
        return None, None, "train bundle sha mismatch"
    try:
        with gzip.open(bundle_path, "rt", encoding="utf-8") as gz:
            lines = gz.read().splitlines()
    except OSError:
        return None, None, "train bundle unreadable"
    if len(lines) < 2:
        return None, None, "train bundle truncated"
    try:
        first = json.loads(lines[0])
    except json.JSONDecodeError:
        return None, None, "train bundle header"
    header = _parse_bundle_header(first)
    if header is None:
        return None, None, "train bundle header"
    if header.get("marker_sha256") != hub_marker_sha:
        return None, None, "train bundle marker sha"
    if header.get("c27_sha") != report.get("producer_c27_sha"):
        return None, None, "train bundle producer sha"
    if header.get("units_sha256") != units_sha:
        return None, None, "train bundle units sha"
    if header.get("filter_sha256") != filter_sha:
        return None, None, "train bundle filter sha"
    derr = _check_deployed_code(header, pins)
    if derr:
        return None, None, derr
    try:
        footer = json.loads(lines[-1])
    except json.JSONDecodeError:
        return None, None, "train bundle footer"
    ferr = _check_footer_counts(footer)
    if ferr:
        return None, None, ferr
    body_lines = lines[1:-1]
    n_lines = footer.get("n_lines")
    if not isinstance(n_lines, int) or isinstance(n_lines, bool):
        return None, None, "train bundle footer n_lines"
    if n_lines != len(lines) - 1:
        return None, None, "train bundle footer count"
    rs_set: set[str] = set()
    for line in body_lines:
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return None, None, "train bundle line"
        if obj.get("t") == "case":
            rs = obj.get("rs")
            if not _valid_sha256(rs):
                return None, None, "train bundle rs"
            rs_set.add(rs)
    return rs_set, header, None


def _check_data_manifest(data_path: str, header: dict, bundle_sha: str | None = None) -> str | None:
    man_path = data_path + ".manifest.json"
    if not os.path.isfile(man_path):
        return "TRAIN data manifest missing"  # fail closed (D011-39 review)
    try:
        man = json.load(open(man_path))
    except (OSError, json.JSONDecodeError):
        return "TRAIN data manifest unreadable"
    code = header.get("code_sha256") or {}
    tr_sha = code.get(_TRAIN_RENDER_REL)
    sam_sha = code.get(_SAMPLER_REL)
    if not _valid_sha256(tr_sha) or man.get("train_render_code_sha256") != tr_sha:
        return "TRAIN data manifest train_render sha"
    if not _valid_sha256(sam_sha) or man.get("sampler_code_sha256") != sam_sha:
        return "TRAIN data manifest sampler sha"
    if bundle_sha is not None and man.get("train_hashes_sha256") != bundle_sha:
        return "TRAIN data manifest train_hashes sha"  # D011-39 (Sonnet d039 N14)
    return None


def _check_g3_report(data_path: str) -> str | None:
    g3_path = data_path + ".g3.json"
    if not os.path.isfile(g3_path):
        return "G3 report missing/fail"
    try:
        g3 = json.load(open(g3_path))
    except (OSError, json.JSONDecodeError):
        return "G3 report missing/fail"
    if g3.get("kind") != "C27_G3_REPORT":
        return "G3 report missing/fail"
    if g3.get("pass") is not True:
        return "G3 report missing/fail"
    if g3.get("data_sha256") != _file_sha256(data_path):
        return "G3 report missing/fail"
    not_run = g3.get("not_run")
    if not_run:
        return "G3 report missing/fail"
    fails = g3.get("fails")
    if isinstance(fails, dict) and any(fails.values()):
        return "G3 report missing/fail"
    return None


def _check_data_cases(data_path: str, rs_set: set[str], header: dict, bundle_sha: str | None = None) -> str | None:
    if not os.path.isfile(data_path):
        return "TRAIN data missing"
    try:
        size = os.path.getsize(data_path)
    except OSError:
        return "TRAIN data missing"
    if size == 0:
        return "TRAIN data empty"
    bad = 0
    with open(data_path, "rb") as f:
        for raw in f:
            if not raw.strip():
                continue
            try:
                row = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return "TRAIN data malformed"
            cs = row.get("case_sha256")
            if not _valid_sha256(cs) or cs not in rs_set:
                bad += 1
    if bad:
        return "TRAIN data case not in hashed TRAIN candidate set"
    merr = _check_data_manifest(data_path, header, bundle_sha)
    if merr:
        return merr
    gerr = _check_g3_report(data_path)
    if gerr:
        return gerr
    return None


def require_plan_g2(
    g2_rundir=None,
    plan_dir=None,
    *,
    pins_path=None,
    g2_code_dir=None,
    gate_dir=None,
    data_path=None,
) -> tuple[bool, str]:
    try:
        g2_rundir = _expand(g2_rundir) or _expand(DEFAULT_G2_RUNDIR)
        plan_dir = _expand(plan_dir) or _expand(DEFAULT_PLAN_DIR)
        pins_path = _expand(pins_path) or _default_pins_path()
        g2_code_dir = _expand(g2_code_dir) or _expand(DEFAULT_G2_CODE_DIR)
        gate_dir = _expand(gate_dir)
        data_path = _expand(data_path)

        pins, perr = _load_pins(pins_path)
        if pins is None:
            return False, perr

        if not g2_code_dir or not os.path.isdir(g2_code_dir):
            return False, "g2 code dir missing"
        consensus_py = os.path.join(g2_code_dir, "g2_consensus.py")
        if _file_sha256(consensus_py) != pins["g2_consensus_sha256"]:
            return False, "g2_consensus sha mismatch"

        marker_path = os.path.join(g2_rundir, _MARKER)
        xcanary_path = os.path.join(g2_rundir, _XCANARY)
        pass_path = os.path.join(g2_rundir, "G2_CONSENSUS_PASS")
        for label, path in (
            ("marker", marker_path),
            ("xcanary", xcanary_path),
            ("consensus pass", pass_path),
        ):
            if not os.path.isfile(path):
                return False, f"missing {label}"
        if _file_sha256(marker_path) != pins["hub_marker_sha256"]:
            return False, "hub marker sha mismatch"
        if _file_sha256(xcanary_path) != pins["xcanary_sha256"]:
            return False, "xcanary sha mismatch"
        if not consensus_check(g2_rundir, g2_code_dir):
            return False, "consensus check failed"

        if not plan_dir or not os.path.isdir(plan_dir):
            return False, "plan dir missing"
        report_path = os.path.join(plan_dir, "g2g3_report.json")
        rerr = _check_report(report_path, pins)
        if rerr:
            return False, rerr
        report = json.load(open(report_path))

        rerr = _check_receipt(plan_dir, pins, pins_path, g2_rundir, report_path, report)
        if rerr:
            return False, rerr

        rs_set, header, berr = _check_train_bundle(
            plan_dir,
            report,
            pins["hub_marker_sha256"],
            pins["units_sha256"],
            _file_sha256(os.path.join(g2_rundir, "trainside_filter.json")),
            pins,
        )
        if berr:
            return False, berr
        assert rs_set is not None and header is not None

        if gate_dir is not None:
            gate_mod = _import_h1render_gate()
            if not gate_mod.require_gate(gate_dir):
                return False, "H1-render gate not PASS"

        if data_path is not None:
            derr = _check_data_cases(
                data_path, rs_set, header, _file_sha256(os.path.join(plan_dir, "train_hashes.jsonl.gz"))
            )
            if derr:
                return False, derr

        return True, "PLAN_G2 PASS"
    except Exception:
        return False, "plan-G2 check error"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--g2-rundir")
    ap.add_argument("--plan-dir")
    ap.add_argument("--pins")
    ap.add_argument("--g2-code-dir")
    ap.add_argument("--gate-dir")
    ap.add_argument("--data")
    args = ap.parse_args(argv)
    ok, reason = require_plan_g2(
        g2_rundir=args.g2_rundir,
        plan_dir=args.plan_dir,
        pins_path=args.pins,
        g2_code_dir=args.g2_code_dir,
        gate_dir=args.gate_dir,
        data_path=args.data,
    )
    if ok:
        print("PLAN_G2 PASS")
        return 0
    print(f"REFUSE: plan-G2 not PASS: {reason}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
