"""D011-26: rebuild sampler units.jsonl with deterministic prep (g2_prep_det.prep_table_det).

Usage: rebuild_units_det.py split_families.json NEW_OUTDIR [CAP=2000]

Runs build_bundle with C27_PREP=det, caps open tables, writes NEW_OUTDIR/UNITS_REBUILT_DET.json.
Does not install the marker at ~/c27_data/final/bundle/UNITS_REBUILT_DET.json — after review, copy
the generated marker explicitly, e.g.:
  install -m 0600 NEW_OUTDIR/UNITS_REBUILT_DET.json ~/c27_data/final/bundle/UNITS_REBUILT_DET.json
"""
import hashlib
import json
import os
import subprocess
import sys

FROZEN_BUNDLE = os.path.expanduser("~/c27_data/final/bundle")
REBUILT_AFTER = "D011-26"


def _file_sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def frozen_bundle_dir():
    return os.path.realpath(FROZEN_BUNDLE)


def check_outdir(outdir):
    """Return (ok, reason) where reason is a short refuse token."""
    out_real = os.path.realpath(os.path.abspath(outdir))
    if out_real == frozen_bundle_dir():
        return False, "refuse_frozen_bundle"
    if os.path.isdir(outdir) and os.listdir(outdir):
        return False, "refuse_nonempty"
    return True, None


def _unit_line_hashes(units_jsonl):
    hashes = {}
    with open(units_jsonl) as f:
        for line in f:
            line = line.rstrip("\n")
            u = json.loads(line)
            hashes[u["family_id"]] = hashlib.sha256(line.encode()).hexdigest()
    return hashes


def diff_vs_frozen(new_units_path, frozen_units_path):
    """Count families whose unit line sha256 differs from frozen bundle (by family_id)."""
    if not os.path.isfile(frozen_units_path):
        return {"n_families_frozen": 0, "n_unit_line_hash_changed": 0, "n_only_in_new": 0, "n_only_in_frozen": 0}
    old_h = _unit_line_hashes(frozen_units_path)
    new_h = _unit_line_hashes(new_units_path)
    shared = set(old_h) & set(new_h)
    changed = sum(1 for fid in shared if old_h[fid] != new_h[fid])
    return {
        "n_families_frozen": len(old_h),
        "n_unit_line_hash_changed": changed,
        "n_only_in_new": len(set(new_h) - set(old_h)),
        "n_only_in_frozen": len(set(old_h) - set(new_h)),
    }


def write_units_rebuilt_marker(outdir, split_families_path, prep_code_path, diff_summary, n_units, frozen_units_sha256):
    units_path = os.path.realpath(os.path.join(outdir, "units.jsonl"))
    prep_code_path = os.path.realpath(prep_code_path)
    rec = {
        "kind": "UNITS_REBUILT_DET",
        "rebuilt_after": REBUILT_AFTER,
        "units_path": units_path,
        "units_sha256": _file_sha256(units_path),
        "prep_code_path": prep_code_path,
        "prep_code_sha256": _file_sha256(prep_code_path),
        "n_units": n_units,
        "frozen_units_sha256": frozen_units_sha256,
        "split_families_sha256": _file_sha256(split_families_path),
        "diff_vs_frozen": diff_summary,
    }
    dest = os.path.join(outdir, "UNITS_REBUILT_DET.json")
    tmp = dest + ".tmp"
    with open(tmp, "w") as f:
        json.dump(rec, f, sort_keys=True, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, dest)
    os.chmod(dest, 0o600)
    return rec


def _resolve_prep_code_path(manifest=None):
    """Path of the det prep module WITHOUT importing it: importing g2_prep_det here re-imports build_bundle with
    C27_PREP=det set, which re-enters g2_prep_det while it is partially initialised (P1 run 2026-10-30 12:45 failed so).
    If the build's units_manifest is given, require prep=det and its prep_code_sha256 to equal this file's sha256."""
    g2 = os.path.expanduser(os.environ.get("C27_G2_DIR", "~/c27_ops/g2"))
    path = os.path.realpath(os.path.join(g2, "g2_prep_det.py"))
    if not os.path.isfile(path):
        raise SystemExit("prep_code_missing")
    if manifest is not None:
        if manifest.get("prep") != "det" or manifest.get("prep_code_sha256") != _file_sha256(path):
            raise SystemExit("prep_code_mismatch")
    return path


def rebuild(split_families_path, outdir, cap=2000, *, run_build=None, run_cap=None):
    ok, reason = check_outdir(outdir)
    if not ok:
        raise SystemExit(reason)
    os.makedirs(outdir, exist_ok=True)
    os.environ["C27_PREP"] = "det"
    g2_dir = os.path.expanduser(os.environ.get("C27_G2_DIR", "~/c27_ops/g2"))
    os.environ.setdefault("C27_G2_DIR", g2_dir)
    if run_build is None:
        sampler_dir = os.path.dirname(os.path.abspath(__file__))
        code = (
            "import os, sys; "
            "os.environ['C27_PREP']='det'; "
            f"os.environ.setdefault('C27_G2_DIR', {g2_dir!r}); "
            f"sys.path.insert(0, {sampler_dir!r}); "
            "import build_bundle as BB; "
            f"BB.main({split_families_path!r}, {outdir!r})"
        )
        proc = subprocess.run([sys.executable, "-c", code], check=False)
        if proc.returncode != 0:
            raise SystemExit("build_bundle_failed")
    else:
        run_build(split_families_path, outdir)
    if run_cap is None:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from cap_units import cap as cap_fn

        counts = cap_fn(outdir, cap)
    else:
        counts = run_cap(outdir, cap)
    man = json.load(open(os.path.join(outdir, "units_manifest.json")))
    n_units = man["n_units"]
    prep_code_path = _resolve_prep_code_path(man)
    frozen_units = os.path.join(frozen_bundle_dir(), "units.jsonl")
    frozen_sha = _file_sha256(frozen_units) if os.path.isfile(frozen_units) else None
    diff = diff_vs_frozen(os.path.join(outdir, "units.jsonl"), frozen_units)
    write_units_rebuilt_marker(outdir, split_families_path, prep_code_path, diff, n_units, frozen_sha)
    print(
        json.dumps(
            {
                "n_units": n_units,
                "cap": counts.get("cap", cap),
                "tables_capped": counts.get("tables_capped", 0),
                "rows_dropped": counts.get("rows_dropped", 0),
                **diff,
            }
        )
    )


def main(argv=None):
    args = argv if argv is not None else sys.argv[1:]
    if len(args) not in (2, 3):
        print("usage: rebuild_units_det.py split_families.json NEW_OUTDIR [CAP=2000]", file=sys.stderr)
        raise SystemExit(2)
    sf, out = args[0], args[1]
    cap = int(args[2]) if len(args) > 2 else 2000
    rebuild(sf, out, cap)


if __name__ == "__main__":
    main()
