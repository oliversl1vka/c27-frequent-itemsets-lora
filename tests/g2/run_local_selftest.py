#!/usr/bin/env python3
"""Run g2_selftest5 on the box by stubbing Hub-only imports."""
import hashlib
import os
import sys
import types
import runpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
G2 = os.path.join(ROOT, "src", "g2")


def _stub_modules():
    bb = types.ModuleType("build_bundle")
    bb.read_w2 = bb.read_table = bb.read_fallback = lambda *a, **k: ((), None)
    bb.prep_table = lambda *a, **k: None
    bb.open_paths = lambda: {}
    sys.modules["build_bundle"] = bb
    sys.modules["families"] = types.ModuleType("families")
    parse = types.ModuleType("c27.parse")
    parse.parse_fdc_ingredients = lambda text: (
        [p.strip() for p in (text or "").split(",") if p.strip()][:3],
        [p.strip() for p in (text or "").split(",") if p.strip()],
        None,
    )
    parse.parse_dsld_label = lambda d: ([], [], None)
    sys.modules["c27"] = types.ModuleType("c27")
    sys.modules["c27.parse"] = parse
    sig = types.ModuleType("sig")
    sig.sig = lambda h, rows: {
        "canon_sha": hashlib.sha256(repr([h, rows]).encode()).hexdigest()[:16]
    }
    sys.modules["sig"] = sig


def main():
    _stub_modules()
    sys.path.insert(0, G2)
    import io
    from contextlib import redirect_stdout

    buf = io.StringIO()
    with redirect_stdout(buf):
        runpy.run_path(os.path.join(G2, "g2_selftest5.py"), run_name="__main__")
    out = buf.getvalue().strip()
    print(out)
    if '"fail": []' not in out and "'fail': []" not in out:
        sys.exit(1)


if __name__ == "__main__":
    main()
