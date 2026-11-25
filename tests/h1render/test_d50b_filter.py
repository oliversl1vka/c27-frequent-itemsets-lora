"""Synthetic test for d50b whole-unit filter (no corpus)."""
import json, hashlib, subprocess, sys, os
R = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
def test_filter(tmp_path):
    close = {"rids": ["dsld:1", "fdc:9"]}
    amended = {"families": ["other_parent"]}
    units = [
        {"family_id": "u1", "parent_family_id": "giant", "source_type": "fdc", "record_ids": ["fdc:1","fdc:2","fdc:3","fdc:4","fdc:5"], "products":[{}]*5, "unit_kind":"brand"},
        {"family_id": "u2", "parent_family_id": "giant", "source_type": "fdc", "record_ids": ["fdc:9","fdc:10","fdc:11","fdc:12","fdc:13"], "products":[{}]*5, "unit_kind":"brand"},
        {"family_id": "u3", "parent_family_id": "other_parent", "source_type": "dsld", "record_ids": ["dsld:10","dsld:11","dsld:12","dsld:13","dsld:14"], "products":[{}]*5, "unit_kind":"brand"},
        {"family_id": "u4", "parent_family_id": "ok", "source_type": "dsld", "record_ids": ["dsld:20","dsld:21","dsld:22","dsld:23","dsld:24"], "products":[{}]*5, "unit_kind":"brand"},
    ]
    ut = tmp_path/"u.jsonl"
    lines = [(json.dumps(u, separators=(",",":"))+"\n").encode() for u in units]
    ut.write_bytes(b"".join(lines))
    (tmp_path/"close.json").write_text(json.dumps(close))
    (tmp_path/"am.json").write_text(json.dumps(amended))
    out = tmp_path/"out.jsonl"
    p = subprocess.run([sys.executable, f"{R}/audit/d050/d50b_filter_units.py", str(ut), str(tmp_path/"close.json"), str(tmp_path/"am.json"), str(out)], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    o = json.loads(p.stdout)
    assert o["n_kept"] == 2 and o["n_dropped_close_unit"] == 1 and o["n_dropped_amended_parent"] == 1
    kept = [json.loads(l) for l in out.read_text().splitlines()]
    assert {k["family_id"] for k in kept} == {"u1", "u4"}
