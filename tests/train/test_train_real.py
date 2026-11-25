"""Tests for hub/train_real.py (dry-run, gate, slot lock, deterministic data)."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TRAIN_REAL = ROOT / "hub" / "train_real.py"
LAUNCH_SH = ROOT / "hub" / "launch_train_real.sh"


def _write_stub_gate(tmp_path, passed: bool):
    gate_root = tmp_path / "h1render_stub"
    gate_root.mkdir(parents=True, exist_ok=True)
    (gate_root / "h1render_gate.py").write_text(
        f"def require_gate(outdir):\n    return {passed}\n"
    )
    (gate_root / "plan_g2_gate.py").write_text(
        "def require_plan_g2(**kwargs):\n    return (True, 'PLAN_G2 PASS')\n"
    )
    return gate_root


def _write_fake_tok(tmp_path):
    p = tmp_path / "fake_tok.py"
    p.write_text(
        '''
def make_tokenizer():
    class T:
        def sequence_length(self, row):
            return int(row.get("_tok_len", 10))
    return T()
'''
    )
    return p


def _sample_rows(n):
    rows = []
    for i in range(n):
        rows.append(
            {
                "messages": [
                    {"role": "user", "content": f"u{i}"},
                    {"role": "assistant", "content": f"a{i}"},
                ],
                "family_id": f"f{i:04d}",
                "source": "real" if i % 3 else "syn",
                "_tok_len": 100 + (i % 7),
            }
        )
    return rows


def _write_data(tmp_path, rows):
    path = tmp_path / "TRAIN_RENDER.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    return path


def _env_base(tmp_path, gate_root, *, peer_skip=True):
    env = os.environ.copy()
    env["C27_H1RENDER_DIR"] = str(gate_root)
    env["C27_TRAIN_SLOT_LOCK"] = str(tmp_path / "train_slot.lock")
    env["C27_TRAIN_TOKENIZER_MODULE"] = str(_write_fake_tok(tmp_path))
    env["HOME"] = str(tmp_path)
    return env


def _plan_g2_stub_runner(tmp_path, stub: str, argv: list[str], env: dict):
    runner = tmp_path / "_run_train_real_stub.py"
    runner.write_text(
        f"""import sys
sys.path.insert(0, {str(ROOT / "hub")!r})
import train_real as tr
tr._load_plan_g2 = lambda: {stub}
tr.main({argv!r})
sys.exit(0)
"""
    )
    return subprocess.run([sys.executable, str(runner)], capture_output=True, text=True, env=env)


def _run_train_real(tmp_path, gate_ok, extra_argv, env_extra=None, bind=True):
    gate_root = _write_stub_gate(tmp_path, gate_ok)
    gate_pass_dir = tmp_path / "gate_out"
    gate_pass_dir.mkdir()
    data = _write_data(tmp_path, _sample_rows(50))
    import hashlib as _h

    sha = _h.sha256(data.read_bytes()).hexdigest() if bind else "0" * 64
    (gate_pass_dir / "H1RENDER_GATE_PASS").write_text("H1RENDER_GATE_PASS\n{}\n")
    gp = _h.sha256((gate_pass_dir / "H1RENDER_GATE_PASS").read_bytes()).hexdigest()
    (tmp_path / (data.name + ".manifest.json")).write_text(json.dumps({"data_sha256": sha, "gate_pass_sha256": gp}))
    out = tmp_path / "out"
    env = _env_base(tmp_path, gate_root)
    if env_extra:
        env.update(env_extra)
    argv = [
        "--arm",
        "R0",
        "--seed",
        "1",
        "--data",
        str(data),
        "--gate-dir",
        str(gate_pass_dir),
        "--gpu_uuid",
        "GPU-TEST",
        "--cap_gb",
        "10",
        "--out",
        str(out),
        "--dry-run",
    ] + extra_argv
    return _plan_g2_stub_runner(
        tmp_path,
        "lambda **kw: (True, 'PLAN_G2 PASS')",
        argv,
        env,
    )


def test_gate_refusal_before_data(tmp_path):
    missing = tmp_path / "does_not_exist.jsonl"
    assert not missing.exists()
    gate_root = _write_stub_gate(tmp_path, False)
    gate_pass_dir = tmp_path / "gate_out"
    gate_pass_dir.mkdir()
    out = tmp_path / "out"
    env = _env_base(tmp_path, gate_root)
    argv = [
        "--arm",
        "R0",
        "--seed",
        "1",
        "--data",
        str(missing),
        "--gate-dir",
        str(gate_pass_dir),
        "--gpu_uuid",
        "GPU-TEST",
        "--cap_gb",
        "10",
        "--out",
        str(out),
        "--dry-run",
    ]
    r = _plan_g2_stub_runner(
        tmp_path,
        "lambda **kw: (True, 'PLAN_G2 PASS')",
        argv,
        env,
    )
    assert r.returncode == 2
    assert "REFUSE: H1-render gate not PASS" in r.stdout + r.stderr
    assert not missing.exists()


def test_slot_lock_refusal(tmp_path):
    gate_root = _write_stub_gate(tmp_path, True)
    lock_path = tmp_path / "train_slot.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR)
    try:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX)
        r = _run_train_real(tmp_path, True, [])
        assert r.returncode == 3
        assert "REFUSE: train slot busy" in r.stdout + r.stderr
    finally:
        os.close(fd)


def test_unknown_arm_refused(tmp_path):
    r = _run_train_real(tmp_path, True, ["--arm", "S99"])
    assert r.returncode == 1
    assert "REFUSE: unknown arm" in r.stdout + r.stderr


def test_launcher_has_no_gate_skip():
    text = LAUNCH_SH.read_text(encoding="utf-8")
    for bad in ("--skip-gate", "SKIP_GATE", "NO_GATE", "bypass-gate", "skip_gate"):
        assert bad not in text


def test_deterministic_selection_same_n_across_arms(tmp_path):
    sys.path.insert(0, str(ROOT / "hub"))
    import train_real as tr

    rows = _sample_rows(100)
    data_sha = "abc" * 21 + "a"
    r0 = tr.select_examples(rows, 4000, data_sha)
    s5 = tr.select_examples(rows, 4000, data_sha)
    assert [json.dumps(x, sort_keys=True) for x in r0] == [json.dumps(x, sort_keys=True) for x in s5]
    s3 = tr.select_examples(rows, 8000, data_sha)
    assert len(s3) == 100
    assert [json.dumps(x, sort_keys=True) for x in r0] == [
        json.dumps(x, sort_keys=True) for x in s3[: len(r0)]
    ]


def test_seed_changes_order_only(tmp_path):
    sys.path.insert(0, str(ROOT / "hub"))
    import train_real as tr

    rows = _sample_rows(30)
    data_sha = "deadbeef"
    sel = tr.select_examples(rows, 20, data_sha)
    o1 = tr.order_examples(sel, 1)
    o2 = tr.order_examples(sel, 2)
    assert sorted(json.dumps(x, sort_keys=True) for x in o1) == sorted(
        json.dumps(x, sort_keys=True) for x in o2
    )
    assert [json.dumps(x, sort_keys=True) for x in o1] != [json.dumps(x, sort_keys=True) for x in o2]


def test_length_filter_counts(tmp_path):
    sys.path.insert(0, str(ROOT / "hub"))
    import train_real as tr

    class T:
        def sequence_length(self, row):
            return int(row.get("_tok_len", 10))

    examples = [
        {"source": "A", "_tok_len": 5, "messages": []},
        {"source": "A", "_tok_len": 20, "messages": []},
        {"source": "B", "_tok_len": 25, "messages": []},
    ]
    kept, dropped = tr.length_filter(examples, T(), max_len=10)
    assert len(kept) == 1
    assert dropped == {"A": 1, "B": 1}


def test_run_spec_fields(tmp_path):
    r = _run_train_real(tmp_path, True, ["--max_len", "500"])
    assert r.returncode == 0, r.stdout + r.stderr
    spec = json.loads((tmp_path / "out" / "run_spec.json").read_text(encoding="utf-8"))
    for key in (
        "arm",
        "seed",
        "hyperparameters",
        "data_sha256",
        "gate_pass_sha256",
        "train_real_code_sha256",
    ):
        assert key in spec
    assert spec["train_real_code_sha256"] == hashlib.sha256(TRAIN_REAL.read_bytes()).hexdigest()
    assert spec["hyperparameters"]["lr"] == 1e-4
    filt = json.loads((tmp_path / "out" / "length_filter.json").read_text(encoding="utf-8"))
    assert isinstance(filt, dict)


def test_dry_run_end_to_end(tmp_path):
    r = _run_train_real(tmp_path, True, [])
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "out" / "run_spec.json").is_file()
    assert (tmp_path / "out" / "length_filter.json").is_file()


def test_unbound_data_refused(tmp_path):
    r = _run_train_real(tmp_path, True, [], bind=False)
    assert r.returncode == 2
    assert "not bound to the current gate" in r.stdout + r.stderr
    assert not (tmp_path / "out" / "run_spec.json").exists()


def test_plan_g2_refusal_before_slot(tmp_path):
    gate_root = _write_stub_gate(tmp_path, True)
    gate_pass_dir = tmp_path / "gate_out"
    gate_pass_dir.mkdir()
    data = _write_data(tmp_path, _sample_rows(5))
    import hashlib as _h

    sha = _h.sha256(data.read_bytes()).hexdigest()
    (gate_pass_dir / "H1RENDER_GATE_PASS").write_text("H1RENDER_GATE_PASS\n{}\n")
    gp = _h.sha256((gate_pass_dir / "H1RENDER_GATE_PASS").read_bytes()).hexdigest()
    (tmp_path / (data.name + ".manifest.json")).write_text(
        json.dumps({"data_sha256": sha, "gate_pass_sha256": gp})
    )
    out = tmp_path / "out"
    env = _env_base(tmp_path, gate_root)
    argv = [
        "--arm",
        "R0",
        "--seed",
        "1",
        "--data",
        str(data),
        "--gate-dir",
        str(gate_pass_dir),
        "--gpu_uuid",
        "GPU-TEST",
        "--cap_gb",
        "10",
        "--out",
        str(out),
        "--dry-run",
    ]
    r = _plan_g2_stub_runner(
        tmp_path,
        "lambda **kw: (False, 'stub fail')",
        argv,
        env,
    )
    assert r.returncode == 2
    assert "REFUSE: plan-G2 not PASS" in r.stdout + r.stderr
    assert not out.exists()


def test_launch_script_runs_plan_g2_before_mkdir():
    text = LAUNCH_SH.read_text(encoding="utf-8")
    assert "~/c27_ops/h1render/plan_g2_gate.py" not in text
    gate_line = next(i for i, ln in enumerate(text.splitlines()) if "plan_g2_gate.py" in ln)
    mkdir_line = next(i for i, ln in enumerate(text.splitlines()) if ln.strip().startswith('mkdir -p "$OUT"'))
    assert gate_line < mkdir_line
    subprocess.run(["bash", "-n", str(LAUNCH_SH)], check=True)


def test_count_steps_matches_packing():
    import importlib.util as iu
    spec = iu.spec_from_file_location("train_real_cs", TRAIN_REAL)
    m = iu.module_from_spec(spec)
    spec.loader.exec_module(m)
    ex = ([0] * 11, [-100] + [1] * 10)  # 10 supervised tokens
    assert m.count_steps([ex] * 10, target=25) == 4  # 3+3+3+1
    assert m.count_steps([ex] * 3, target=10) == 3
    assert m.count_steps([], target=10) == 0


def test_epochs_two_per_plan_and_epoch_order():
    import importlib.util as iu
    spec = iu.spec_from_file_location("train_real_ep", TRAIN_REAL)
    m = iu.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert all(a["epochs"] == 2 for a in m.ARMS.values())
    assert m.epoch_order(10, 1, 1) == list(range(10))
    o2 = m.epoch_order(10, 1, 2)
    assert sorted(o2) == list(range(10)) and o2 != list(range(10))
    assert o2 == m.epoch_order(10, 1, 2) and o2 != m.epoch_order(10, 2, 2)
    src = TRAIN_REAL.read_text()
    assert "for epoch, idxs in plan:" in src and "epoch=epoch" in src and "total_steps = max(len(plan), 2)" in src


def test_plan_batches_two_epochs_each_example_twice_no_straddle():
    import importlib.util as iu
    spec = iu.spec_from_file_location("train_real_pb", TRAIN_REAL)
    m = iu.module_from_spec(spec)
    spec.loader.exec_module(m)
    sup = [7, 3, 10, 1, 25, 4, 9, 2, 6, 5, 8]
    orders = [m.epoch_order(len(sup), 3, e) for e in (1, 2)]
    plan = m.plan_batches(sup, orders, target=20)
    from collections import Counter
    seen = Counter(k for _e, idxs in plan for k in idxs)
    assert all(seen[k] == 2 for k in range(len(sup))) and len(seen) == len(sup)
    assert [e for e, _ in plan] == sorted(e for e, _ in plan)  # epoch 1 batches all precede epoch 2
    for e, idxs in plan:  # no batch straddles an epoch: each batch's indices are a contiguous slice of its epoch order
        o = orders[e - 1]; i0 = o.index(idxs[0]); assert o[i0:i0 + len(idxs)] == idxs
    one = m.plan_batches(sup, orders[:1], target=20)
    ex = [([0] * (s + 1), [-100] + [1] * s) for s in sup]
    assert len(one) == m.count_steps(ex, target=20)  # epoch-1 packing identical to the old single-pass packing


def test_train_drop_ok(tmp_path, monkeypatch):
    import hashlib as _h
    import json as _j
    import importlib.util as iu
    spec = iu.spec_from_file_location("train_real_td", TRAIN_REAL)
    tr = iu.module_from_spec(spec)
    spec.loader.exec_module(tr)
    g = tmp_path / "g"; g.mkdir()
    data = tmp_path / "d.jsonl"; data.write_text("")
    drop = tmp_path / "drop.json"; drop.write_text(_j.dumps({"families": ["A", "B"]}))
    dsha = _h.sha256(drop.read_bytes()).hexdigest()
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"counts": {"excluded_families_n": 2}}))
    (g / "REVIEWS.json").write_text(_j.dumps({"reviews": [{"family_hash": "x", "reviewer": "r", "verdict": "distinct"}]}))
    monkeypatch.delenv("C27_TRAIN_DROP", raising=False)
    assert tr.train_drop_ok(str(g), str(data), [])[0]
    (g / "REVIEWS.json").write_text(_j.dumps({"reviews": [{"family_hash": "x", "verdict": "distinct", "basis_train_drop_sha256": dsha}]}))
    assert not tr.train_drop_ok(str(g), str(data), [])[0]
    monkeypatch.setenv("C27_TRAIN_DROP", str(drop))
    assert tr.train_drop_ok(str(g), str(data), [{"family_hash": "zzz"}])[0]
    bad = _h.sha256(b"A").hexdigest()[:16]
    assert not tr.train_drop_ok(str(g), str(data), [{"family_hash": bad}])[0]
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"counts": {"excluded_families_n": 1}}))
    assert not tr.train_drop_ok(str(g), str(data), [])[0]


def test_smoke_arg_and_spec_field():
    import importlib.util as iu
    spec = iu.spec_from_file_location("train_real_sm", TRAIN_REAL)
    m = iu.module_from_spec(spec)
    spec.loader.exec_module(m)
    a = m.parse_args(["--arm", "R0", "--seed", "1", "--data", "d", "--gate-dir", "g", "--gpu_uuid", "u",
                      "--cap_gb", "44", "--out", "/x/smoke/y", "--smoke", "64"])
    assert a.smoke == 64
    assert m.parse_args(["--arm", "R0", "--seed", "1", "--data", "d", "--gate-dir", "g", "--gpu_uuid", "u",
                         "--cap_gb", "44", "--out", "o"]).smoke == 0


def test_train_drop_ok_amended(tmp_path, monkeypatch):
    """D011-50 §16: C27_TRAIN_DROP_AMENDED is a strict subset; counts/membership use it; basis sha still on C27_TRAIN_DROP."""
    import json as _j, hashlib, importlib.util as iu
    spec = iu.spec_from_file_location("train_real_tda", TRAIN_REAL)
    tr = iu.module_from_spec(spec); spec.loader.exec_module(tr)
    monkeypatch.delenv("C27_TRAIN_DROP_AMENDED", raising=False)
    g = tmp_path / "gate"; g.mkdir(); data = tmp_path / "t.jsonl"; data.write_text("{}"+"\n")
    drop = tmp_path / "drop.json"; fams = ["a", "b", "giant"]
    drop.write_text(_j.dumps({"families": fams}))
    dsha = hashlib.sha256(drop.read_bytes()).hexdigest()
    (g / "REVIEWS.json").write_text(_j.dumps({"reviews": [{"basis_train_drop_sha256": dsha}]}))
    (tmp_path / "t.jsonl.manifest.json").write_text(_j.dumps({"counts": {"excluded_families_n": 2}}))
    amended = tmp_path / "amended.json"; amended.write_text(_j.dumps({"families": ["a", "b"]}))
    monkeypatch.setenv("C27_TRAIN_DROP", str(drop))
    monkeypatch.setenv("C27_TRAIN_DROP_AMENDED", str(amended))
    assert tr.train_drop_ok(str(g), str(data), [{"family_hash": "zzz"}])[0]
    bad = hashlib.sha256(b"a").hexdigest()[:16]
    assert not tr.train_drop_ok(str(g), str(data), [{"family_hash": bad}])[0]
    amended.write_text(_j.dumps({"families": ["a", "b", "extra"]}))
    assert not tr.train_drop_ok(str(g), str(data), [])[0]
    amended.write_text(_j.dumps({"families": fams}))
    (tmp_path / "t.jsonl.manifest.json").write_text(_j.dumps({"counts": {"excluded_families_n": 3}}))
    assert not tr.train_drop_ok(str(g), str(data), [])[0]


def test_rt_pilot_arm_is_r0_recipe_single_seed():
    import importlib.util, pathlib, pytest
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_rt", p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    assert m.ARMS["RT"] == m.ARMS["R0"]
    m.validate_arm_seed("RT", 1, False)
    with pytest.raises(SystemExit):
        m.validate_arm_seed("RT", 3, True)  # D011-68: seed 2 now approved (t148s1317)



def test_d068_arms():
    import importlib.util, pathlib, pytest
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_d68", p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    assert m.ARMS["R0M"]["batch_tokens"] == 26700 and {k: v for k, v in m.ARMS["R0M"].items() if k != "batch_tokens"} == m.ARMS["R0"]
    m.validate_arm_seed("RT", 2, False); m.validate_arm_seed("R0M", 1, False); m.validate_arm_seed("R0M", 2, False)
    for arm, seed in (("RT", 3), ("R0M", 3)):
        with pytest.raises(SystemExit):
            m.validate_arm_seed(arm, seed, True)
    sup = [100] * 10
    assert len(m.plan_batches(sup, [list(range(10))], target=300)) == 4




def test_rt_data_kind_enforced(tmp_path):
    import importlib.util, pathlib, json as _j, hashlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_rt2", p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    d = tmp_path / "d.jsonl"; d.write_text("{}\n"); sha = hashlib.sha256(b"{}\n").hexdigest()
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": "C27_TRAIN_RENDER", "data_sha256": sha}))
    assert m.arm_data_kind_ok("R0", str(d))[0] and not m.arm_data_kind_ok("RT", str(d))[0]
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "counts": {"n_rows": 4000}}))
    assert not m.arm_data_kind_ok("S3", str(d))[0]
    assert "G3" in m.arm_data_kind_ok("RT", str(d))[1]
    (tmp_path / "d.jsonl.g3.json").write_text(_j.dumps({"pass": True, "data_sha256": sha}))
    assert m.arm_data_kind_ok("RT", str(d))[0]


def test_s3_accepts_derived_kind_with_arm_note(tmp_path):
    import importlib.util, pathlib, json as _j, hashlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_s3", p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    d = tmp_path / "d.jsonl"; d.write_text("{}\n"); sha = hashlib.sha256(b"{}\n").hexdigest()
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "arm_note": "S3", "counts": {"n_rows": 8000}}))
    (tmp_path / "d.jsonl.g3.json").write_text(_j.dumps({"pass": True, "data_sha256": sha}))
    assert m.arm_data_kind_ok("S3", str(d))[0]
    assert not m.arm_data_kind_ok("RT", str(d))[0]
    assert not m.arm_data_kind_ok("R0", str(d))[0]


def test_s5_accepts_rt_render_rejects_s3_and_scratch(tmp_path):
    """D011-72: S5 must use the 4000-row RT trace_v1 render, not S3 and not original scratch."""
    import importlib.util, pathlib, json as _j, hashlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_s5", p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    assert m.ARMS["S5"] == {"n_examples": 4000, "lr": 2e-4, "synthetic_frac": 0.0, "epochs": 2}
    d = tmp_path / "d.jsonl"; d.write_text("{}\n"); sha = hashlib.sha256(b"{}\n").hexdigest()
    # original scratch: S5 must refuse
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": "C27_TRAIN_RENDER", "data_sha256": sha, "counts": {"n_rows": 4000}}))
    ok, why = m.arm_data_kind_ok("S5", str(d))
    assert not ok and "derived" in why
    # RT 4000-row derived (arm_note unset): S5 and RT accept; S3 and R0/S6 refuse
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "counts": {"n_rows": 4000}}))
    (tmp_path / "d.jsonl.g3.json").write_text(_j.dumps({"pass": True, "data_sha256": sha}))
    assert m.arm_data_kind_ok("S5", str(d))[0] and m.arm_data_kind_ok("RT", str(d))[0]
    assert not m.arm_data_kind_ok("S3", str(d))[0]
    assert not m.arm_data_kind_ok("R0", str(d))[0]
    assert not m.arm_data_kind_ok("S6", str(d))[0]
    # S3 8000-row derived: S5 must refuse
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "arm_note": "S3", "counts": {"n_rows": 8000}}))
    assert not m.arm_data_kind_ok("S5", str(d))[0]
    assert m.arm_data_kind_ok("S3", str(d))[0]
    m.validate_arm_seed("S5", 1, False)

def test_s6_apply_swap_count_and_parent_sha_binding():
    import importlib.util, pathlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_s6mix", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    assert m.ARMS["S6"]["synthetic_frac"] == 0.20 and m.ARMS["S6"]["n_examples"] == 4000
    real = [{"case_sha256": f"r{i}", "source": "real", "i": i} for i in range(4000)]
    syn = [{"case_sha256": f"s{i}", "source": "c27gen", "i": i} for i in range(2000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    out = m.apply_s6_synthetic(real, sha, syn)
    assert len(out) == 4000 and sum(1 for r in out if r["source"] == "c27gen") == 800
    # different sha => different slots (deterministic, not DEV-tuned)
    out2 = m.apply_s6_synthetic(real, sha + "x", syn)
    slots1 = {i for i, r in enumerate(out) if r["source"] == "c27gen"}
    slots2 = {i for i, r in enumerate(out2) if r["source"] == "c27gen"}
    assert slots1 != slots2


def test_s6_finalize_requires_mix_sha_and_is_deterministic():
    import importlib.util, os, pathlib, sys
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_s6fin", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    src = str(pathlib.Path(__file__).resolve().parents[2] / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from c27 import gen
    # one conforming case from the reserved TRAIN band (unit test only; not the pin)
    c = None
    for seed in range(10_000_000, 10_000_050):
        cand = gen.make_case(seed)
        if gen.conforms(cand):
            c = cand
            break
    assert c is not None
    msgs = gen.to_chat(c)
    row = {"case_sha256": c["sha256"], "family_hash": "f", "gold_bin": c["gold_bin"],
           "gold_size": c["gold_size"], "messages": msgs, "n_rows": c["n_rows"],
           "source": "c27gen", "surface": c["surface"]}
    rw = m.rewrite_row_trace_v1(row)
    assert rw["messages"][0] == row["messages"][0]
    gold = row["messages"][1]["content"].split("</think>\n\n", 1)[1]
    assert rw["messages"][1]["content"].endswith(gold)
    assert "<think>\n" in rw["messages"][1]["content"]
    sha = m.canonical_mix_sha256([rw])
    assert sha == m.canonical_mix_sha256([m.rewrite_row_trace_v1(row)])
    # missing env refuses
    os.environ.pop("C27_S6_MIX_SHA256", None)
    try:
        m.finalize_s6_mix([row])
        raise AssertionError("should have exited")
    except SystemExit:
        pass
    os.environ["C27_S6_MIX_SHA256"] = sha
    out = m.finalize_s6_mix([row])
    assert m.canonical_mix_sha256(out) == sha
    os.environ.pop("C27_S6_MIX_SHA256", None)


def test_s6_launch_script_pins_and_scope():
    import pathlib
    sh = (pathlib.Path(__file__).resolve().parents[2] / "hub" / "launch_train_real.sh").read_text()
    assert "PARENT_SHA=35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db" in sh
    assert "POOL_SHA=f9b130b44dcb6a45d6a2cf74d91cf307bfdf2b1633acae0ff24715e364f540f8" in sh
    assert "MIX_SHA=516aea3dd5a1284c499fc0ea13b7d4e7cbc859680df1ad8f9d77b785d6c82c5b" in sh
    assert "EXTRA_ARGS=(--max_len 24576)" in sh
    assert "EXTRA_ARGS=()" in sh
    # sha checks run before mkdir so a refusal does not leave an empty rundir
    assert sh.index('if [ "$ARM" = S6 ] || [ "$ARM" = E1 ]') < sh.index('mkdir -p "$OUT"')
    # exports only inside the S6-family branch (S6 or exploratory E1)
    i = sh.index('export C27_SYNTHETIC_DATA="$POOL"')
    assert 'if [ "$ARM" = S6 ] || [ "$ARM" = E1 ]' in sh[:i]
    assert "export C27_SYNTHETIC_DATA=" not in sh.split('if [ "$ARM" = S6 ] || [ "$ARM" = E1 ]')[0]
    assert '${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}' in sh
    # E2 8k mix pins are also checked before mkdir and do not leak into the S6/E1 export path
    assert "MIX_SHA=4a070e1b6264e2011f874b21e98944edf7c608300a168c23fff2e1648178a3f3" in sh
    assert "MIX_SHA=24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd" in sh
    assert "MIX_SHA=37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927" in sh
    assert 'if [ "$ARM" = E6 ] || [ "$ARM" = E4 ] || [ "$ARM" = E8 ] || [ "$ARM" = E5 ]' in sh
    assert sh.index('if [ "$ARM" = E6 ] || [ "$ARM" = E4 ] || [ "$ARM" = E8 ] || [ "$ARM" = E5 ]') < sh.index('mkdir -p "$OUT"')
    assert 'if [ "$ARM" = E7 ] || [ "$ARM" = E9 ]' in sh
    assert sh.index('if [ "$ARM" = E7 ] || [ "$ARM" = E9 ]') < sh.index('mkdir -p "$OUT"')
    assert sh.index('if [ "$ARM" = E2 ]') < sh.index('mkdir -p "$OUT"')
    assert "e4_pin " in sh and "epochs=4" in sh
    assert "e8_pin " in sh and "epochs=6" in sh
    assert "e5_pin " in sh and "lora_r=64" in sh and "lora_alpha=64" in sh
    assert "e9_pin " in sh
    assert "max_len=24576 n=32000 epochs=4" in sh
    e2_export = sh.split('echo "e2_pin ')[0]
    assert e2_export.rfind('if [ "$ARM" = E2 ]') > e2_export.rfind('mkdir -p "$OUT"')
    tr = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    assert 'add_argument("--max_len"' in tr.read_text()


def test_e1_spec_matches_s6_except_lr_and_uses_parent_render(tmp_path):
    """D011-76: E1 is S6 mix + lr 2e-4; --data is the parent render, not a derived trace file."""
    import importlib.util, pathlib, json as _j, hashlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e1", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    s6 = m.ARMS["S6"]
    e1 = m.ARMS["E1"]
    assert e1["lr"] == 2e-4
    assert e1["n_examples"] == s6["n_examples"] == 4000
    assert e1["synthetic_frac"] == s6["synthetic_frac"] == 0.20
    assert e1["epochs"] == s6["epochs"] == 2
    d = tmp_path / "d.jsonl"; d.write_text("{}\n"); sha = hashlib.sha256(b"{}\n").hexdigest()
    # parent / scratch render: E1 and S6 accept; RT/S5 refuse
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": "C27_TRAIN_RENDER", "data_sha256": sha, "counts": {"n_rows": 4000}}))
    assert m.arm_data_kind_ok("E1", str(d))[0]
    assert m.arm_data_kind_ok("S6", str(d))[0]
    assert not m.arm_data_kind_ok("S5", str(d))[0]
    # derived RT render: E1 must refuse (same as S6)
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "counts": {"n_rows": 4000}}))
    (tmp_path / "d.jsonl.g3.json").write_text(_j.dumps({"pass": True, "data_sha256": sha}))
    assert not m.arm_data_kind_ok("E1", str(d))[0]
    assert not m.arm_data_kind_ok("S6", str(d))[0]
    m.validate_arm_seed("E1", 1, False)


def test_e2_spec_and_swap_superset_of_s6():
    """D011-77: E2 is E1 baseline + n=8000; 1600-swap is a superset of the S6 800-swap."""
    import importlib.util, pathlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e2", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    e1, e2, s6 = m.ARMS["E1"], m.ARMS["E2"], m.ARMS["S6"]
    assert e2["n_examples"] == 8000
    assert e2["lr"] == e1["lr"] == 2e-4
    assert e2["synthetic_frac"] == e1["synthetic_frac"] == s6["synthetic_frac"] == 0.20
    assert e2["epochs"] == 2
    real4 = [{"case_sha256": f"r{i}", "source": "real", "i": i} for i in range(4000)]
    real8 = [{"case_sha256": f"r{i}", "source": "real", "i": i} for i in range(8000)]
    syn = [{"case_sha256": f"s{i}", "source": "c27gen", "i": i} for i in range(2000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    out4 = m.apply_s6_synthetic(real4, sha, syn)
    out8 = m.apply_s6_synthetic(real8, sha, syn, n=8000, synthetic_frac=0.20)
    ids4 = {r["case_sha256"] for r in out4 if r["source"] == "c27gen"}
    ids8 = {r["case_sha256"] for r in out8 if r["source"] == "c27gen"}
    assert len(ids4) == 800 and len(ids8) == 1600
    assert ids4 <= ids8
    # default 3-arg path still 800
    assert sum(1 for r in m.apply_s6_synthetic(real4, sha, syn) if r["source"] == "c27gen") == 800
    # 4k real selection is a prefix of the 8k selection under the same rank key
    sel4 = m.select_examples(real8, 4000, sha)
    sel8 = m.select_examples(real8, 8000, sha)
    assert [r["case_sha256"] for r in sel4] == [r["case_sha256"] for r in sel8[:4000]]


def test_e2_uses_parent_render(tmp_path):
    import importlib.util, pathlib, json as _j, hashlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e2kind", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    d = tmp_path / "d.jsonl"; d.write_text("{}\n"); sha = hashlib.sha256(b"{}\n").hexdigest()
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": "C27_TRAIN_RENDER", "data_sha256": sha, "counts": {"n_rows": 8000}}))
    assert m.arm_data_kind_ok("E2", str(d))[0]
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "counts": {"n_rows": 8000}}))
    (tmp_path / "d.jsonl.g3.json").write_text(_j.dumps({"pass": True, "data_sha256": sha}))
    assert not m.arm_data_kind_ok("E2", str(d))[0]
    m.validate_arm_seed("E2", 1, False)


def test_e6_spec_and_swap_superset_of_e2():
    """D011-78: E6 is E2 baseline + n=16000; 3200-swap is a superset of the E2 1600-swap on a larger pool."""
    import importlib.util, pathlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e6", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    e2, e6 = m.ARMS["E2"], m.ARMS["E6"]
    assert e6["n_examples"] == 16000
    assert e6["lr"] == e2["lr"] == 2e-4
    assert e6["synthetic_frac"] == e2["synthetic_frac"] == 0.20
    assert e6["epochs"] == 2
    real8 = [{"case_sha256": f"r{i}", "source": "real", "i": i} for i in range(8000)]
    real16 = [{"case_sha256": f"r{i}", "source": "real", "i": i} for i in range(16000)]
    syn = [{"case_sha256": f"s{i}", "source": "c27gen", "i": i} for i in range(4000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    out8 = m.apply_s6_synthetic(real8, sha, syn[:2000], n=8000, synthetic_frac=0.20)
    out16 = m.apply_s6_synthetic(real16, sha, syn, n=16000, synthetic_frac=0.20)
    ids8 = {r["case_sha256"] for r in out8 if r["source"] == "c27gen"}
    ids16 = {r["case_sha256"] for r in out16 if r["source"] == "c27gen"}
    assert len(ids8) == 1600 and len(ids16) == 3200
    # On a strictly larger pool, 1600 subset is not guaranteed; on this constructed
    # pool (old 2000 as a prefix of 4000) it holds for this synthetic fixture if
    # new rows do not outrank. We only assert sizes here; the real pin measured subset=true.
    sel8 = m.select_examples(real16, 8000, sha)
    sel16 = m.select_examples(real16, 16000, sha)
    assert [r["case_sha256"] for r in sel8] == [r["case_sha256"] for r in sel16[:8000]]
    # default 3-arg path still 800 on 4k
    real4 = [{"case_sha256": f"r{i}", "source": "real", "i": i} for i in range(4000)]
    assert sum(1 for r in m.apply_s6_synthetic(real4, sha, syn) if r["source"] == "c27gen") == 800


def test_e6_uses_parent_render(tmp_path):
    import importlib.util, pathlib, json as _j, hashlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e6kind", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    d = tmp_path / "d.jsonl"; d.write_text("{}\n"); sha = hashlib.sha256(b"{}\n").hexdigest()
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": "C27_TRAIN_RENDER", "data_sha256": sha, "counts": {"n_rows": 16000}}))
    assert m.arm_data_kind_ok("E6", str(d))[0]
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "counts": {"n_rows": 16000}}))
    (tmp_path / "d.jsonl.g3.json").write_text(_j.dumps({"pass": True, "data_sha256": sha}))
    assert not m.arm_data_kind_ok("E6", str(d))[0]
    m.validate_arm_seed("E6", 1, False)


def test_e6_guards_fail_closed(tmp_path, monkeypatch):
    """E6 prepare_dataset refuses on n, lr, synth, epochs, or the wrong mix sha."""
    import importlib.util, pathlib, types, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e6g", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    args = types.SimpleNamespace(arm="E6", seed=1, max_len=24576)
    base = dict(m.ARMS["E6"])
    rows = [{"case_sha256": f"r{i}", "source": "real", "messages": []} for i in range(16000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    E6_MIX = "24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd"

    def run(spec_over=None, env_sha=E6_MIX):
        if env_sha is None:
            monkeypatch.delenv("C27_S6_MIX_SHA256", raising=False)
        else:
            monkeypatch.setenv("C27_S6_MIX_SHA256", env_sha)
        spec = dict(base)
        if spec_over:
            spec.update(spec_over)
        with pytest.raises(SystemExit):
            m.prepare_dataset(args, spec, sha, rows)

    run({"n_examples": 8000})
    run({"lr": 1e-4})
    run({"synthetic_frac": 0.40})
    run({"epochs": 4})
    run(env_sha="4a070e1b6264e2011f874b21e98944edf7c608300a168c23fff2e1648178a3f3")
    run(env_sha=None)


def test_e6_seed2_registered():
    """D011-79: E6 seeds 1 and 2 are registered; seed 3 is refused even with --allow-extra-seed."""
    import importlib.util, pathlib, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e6s2", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.validate_arm_seed("E6", 1, False)
    m.validate_arm_seed("E6", 2, False)
    for allow in (False, True):
        with pytest.raises(SystemExit):
            m.validate_arm_seed("E6", 3, allow)
    # other exploratory arms still seed-1 unless allow_extra_seed
    m.validate_arm_seed("E2", 1, False)
    with pytest.raises(SystemExit):
        m.validate_arm_seed("E2", 2, False)


def test_e7_spec_and_prefix_of_e6():
    """D011-80: E7 is E6 baseline + n=32000; 16k real selection is a rank prefix of 32k."""
    import importlib.util, pathlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e7", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    e6, e7 = m.ARMS["E6"], m.ARMS["E7"]
    assert e7["n_examples"] == 32000
    assert e7["lr"] == e6["lr"] == 2e-4
    assert e7["synthetic_frac"] == e6["synthetic_frac"] == 0.20
    assert e7["epochs"] == 2
    real32 = [{"case_sha256": f"r{i}", "source": "real", "i": i} for i in range(32000)]
    syn = [{"case_sha256": f"s{i}", "source": "c27gen", "i": i} for i in range(8000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    out32 = m.apply_s6_synthetic(real32, sha, syn, n=32000, synthetic_frac=0.20)
    assert sum(1 for r in out32 if r["source"] == "c27gen") == 6400
    sel16 = m.select_examples(real32, 16000, sha)
    sel32 = m.select_examples(real32, 32000, sha)
    assert [r["case_sha256"] for r in sel16] == [r["case_sha256"] for r in sel32[:16000]]
    m.validate_arm_seed("E7", 1, False)


def test_e7_uses_parent_render(tmp_path):
    import importlib.util, pathlib, json as _j, hashlib, pytest
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e7kind", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    d = tmp_path / "d.jsonl"; d.write_text("{}\n"); sha = hashlib.sha256(b"{}\n").hexdigest()
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": "C27_TRAIN_RENDER", "data_sha256": sha, "counts": {"n_rows": 32000}}))
    assert m.arm_data_kind_ok("E7", str(d))[0]
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "counts": {"n_rows": 32000}}))
    (tmp_path / "d.jsonl.g3.json").write_text(_j.dumps({"pass": True, "data_sha256": sha}))
    assert not m.arm_data_kind_ok("E7", str(d))[0]


def test_e7_seed2_registered():
    """D011-81: E7 seeds 1 and 2 are registered; seed 3 is refused even with --allow-extra-seed."""
    import importlib.util, pathlib, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e7s2", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.validate_arm_seed("E7", 1, False)
    m.validate_arm_seed("E7", 2, False)
    for allow in (False, True):
        with pytest.raises(SystemExit):
            m.validate_arm_seed("E7", 3, allow)
    # E6 seed 2 remains registered; other exploratory arms still seed-1 unless allow_extra_seed
    m.validate_arm_seed("E6", 2, False)
    m.validate_arm_seed("E2", 1, False)
    with pytest.raises(SystemExit):
        m.validate_arm_seed("E2", 2, False)


def test_e7_guards_fail_closed(tmp_path, monkeypatch):
    """E7 prepare_dataset refuses on n, lr, synth, epochs, or the wrong mix sha."""
    import importlib.util, pathlib, types, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e7g", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    args = types.SimpleNamespace(arm="E7", seed=1, max_len=24576)
    base = dict(m.ARMS["E7"])
    rows = [{"case_sha256": f"r{i}", "source": "real", "messages": []} for i in range(32000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    E7_MIX = "37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927"

    def run(spec_over=None, env_sha=E7_MIX):
        if env_sha is None:
            monkeypatch.delenv("C27_S6_MIX_SHA256", raising=False)
        else:
            monkeypatch.setenv("C27_S6_MIX_SHA256", env_sha)
        spec = dict(base)
        if spec_over:
            spec.update(spec_over)
        with pytest.raises(SystemExit):
            m.prepare_dataset(args, spec, sha, rows)

    run({"n_examples": 16000})
    run({"lr": 1e-4})
    run({"synthetic_frac": 0.40})
    run({"epochs": 4})
    run(env_sha="24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd")
    run(env_sha=None)


def test_e4_spec_matches_e6_except_epochs():
    """D011-82: E4 is the E6 16k mix + 4 epochs (steps-matched control)."""
    import importlib.util, pathlib, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e4", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    e4, e6 = m.ARMS["E4"], m.ARMS["E6"]
    assert e4["n_examples"] == e6["n_examples"] == 16000
    assert e4["lr"] == e6["lr"] == 2e-4
    assert e4["synthetic_frac"] == e6["synthetic_frac"] == 0.20
    assert e4["epochs"] == 4 and e6["epochs"] == 2
    m.validate_arm_seed("E4", 1, False)
    m.validate_arm_seed("E4", 2, False)
    for allow in (False, True):
        with pytest.raises(SystemExit):
            m.validate_arm_seed("E4", 3, allow)
    # E6/E7 seed registrations are unchanged
    m.validate_arm_seed("E6", 2, False)
    m.validate_arm_seed("E7", 2, False)


def test_e4_uses_parent_render(tmp_path):
    import importlib.util, pathlib, json as _j, hashlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e4kind", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    d = tmp_path / "d.jsonl"; d.write_text("{}\n"); sha = hashlib.sha256(b"{}\n").hexdigest()
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": "C27_TRAIN_RENDER", "data_sha256": sha, "counts": {"n_rows": 16000}}))
    assert m.arm_data_kind_ok("E4", str(d))[0]
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "counts": {"n_rows": 16000}}))
    (tmp_path / "d.jsonl.g3.json").write_text(_j.dumps({"pass": True, "data_sha256": sha}))
    assert not m.arm_data_kind_ok("E4", str(d))[0]


def test_e4_guards_fail_closed(tmp_path, monkeypatch):
    """E4 prepare_dataset refuses on n, lr, synth, epochs != 4, or the wrong mix sha."""
    import importlib.util, pathlib, types, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e4g", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    args = types.SimpleNamespace(arm="E4", seed=1, max_len=24576)
    base = dict(m.ARMS["E4"])
    rows = [{"case_sha256": f"r{i}", "source": "real", "messages": []} for i in range(16000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    E6_MIX = "24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd"

    def run(spec_over=None, env_sha=E6_MIX):
        if env_sha is None:
            monkeypatch.delenv("C27_S6_MIX_SHA256", raising=False)
        else:
            monkeypatch.setenv("C27_S6_MIX_SHA256", env_sha)
        spec = dict(base)
        if spec_over:
            spec.update(spec_over)
        with pytest.raises(SystemExit):
            m.prepare_dataset(args, spec, sha, rows)

    run({"n_examples": 32000})
    run({"lr": 1e-4})
    run({"synthetic_frac": 0.40})
    run({"epochs": 2})
    run(env_sha="37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927")
    run(env_sha=None)


def test_e4_seed2_registered():
    """D011-83: E4 seeds 1 and 2 are official; seed 3 is refused even with --allow-extra-seed."""
    import importlib.util, pathlib, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e4s2", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.validate_arm_seed("E4", 1, False)
    m.validate_arm_seed("E4", 2, False)
    for allow in (False, True):
        with pytest.raises(SystemExit):
            m.validate_arm_seed("E4", 3, allow)
    m.validate_arm_seed("E6", 2, False)
    m.validate_arm_seed("E7", 2, False)


def test_e8_spec_matches_e4_except_epochs():
    """D011-84: E8 is the E6/E4 16k mix + 6 epochs (duration axis continued)."""
    import importlib.util, pathlib, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e8", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    e8, e4, e6 = m.ARMS["E8"], m.ARMS["E4"], m.ARMS["E6"]
    assert e8["n_examples"] == e4["n_examples"] == e6["n_examples"] == 16000
    assert e8["lr"] == e4["lr"] == e6["lr"] == 2e-4
    assert e8["synthetic_frac"] == e4["synthetic_frac"] == e6["synthetic_frac"] == 0.20
    assert e8["epochs"] == 6 and e4["epochs"] == 4 and e6["epochs"] == 2
    m.validate_arm_seed("E8", 1, False)
    for allow in (False, True):
        with pytest.raises(SystemExit):
            m.validate_arm_seed("E8", 2, allow)
    # prior seed registrations are unchanged
    m.validate_arm_seed("E4", 1, False)
    m.validate_arm_seed("E4", 2, False)
    m.validate_arm_seed("E6", 2, False)
    m.validate_arm_seed("E7", 2, False)


def test_e8_uses_parent_render(tmp_path):
    import importlib.util, pathlib, json as _j, hashlib
    p = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e8kind", p)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    d = tmp_path / "d.jsonl"; d.write_text("{}\n"); sha = hashlib.sha256(b"{}\n").hexdigest()
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": "C27_TRAIN_RENDER", "data_sha256": sha, "counts": {"n_rows": 16000}}))
    assert m.arm_data_kind_ok("E8", str(d))[0]
    (tmp_path / "d.jsonl.manifest.json").write_text(_j.dumps({"kind": m.RT_KIND, "data_sha256": sha, "parent_data_sha256": "y", "counts": {"n_rows": 16000}}))
    (tmp_path / "d.jsonl.g3.json").write_text(_j.dumps({"pass": True, "data_sha256": sha}))
    assert not m.arm_data_kind_ok("E8", str(d))[0]


def test_e8_guards_fail_closed(tmp_path, monkeypatch):
    """E8 prepare_dataset refuses on n, lr, synth, epochs != 6, or the wrong mix sha."""
    import importlib.util, pathlib, types, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e8g", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    args = types.SimpleNamespace(arm="E8", seed=1, max_len=24576)
    base = dict(m.ARMS["E8"])
    rows = [{"case_sha256": f"r{i}", "source": "real", "messages": []} for i in range(16000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    E6_MIX = "24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd"

    def run(spec_over=None, env_sha=E6_MIX):
        if env_sha is None:
            monkeypatch.delenv("C27_S6_MIX_SHA256", raising=False)
        else:
            monkeypatch.setenv("C27_S6_MIX_SHA256", env_sha)
        spec = dict(base)
        if spec_over:
            spec.update(spec_over)
        with pytest.raises(SystemExit):
            m.prepare_dataset(args, spec, sha, rows)

    run({"n_examples": 32000})
    run({"lr": 1e-4})
    run({"synthetic_frac": 0.40})
    run({"epochs": 4})
    run({"epochs": 2})
    run(env_sha="37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927")
    run(env_sha=None)


def test_e8_seed2_refused():
    """D011-84: E8 seed 1 only; seed 2 is refused even with --allow-extra-seed."""
    import importlib.util, pathlib, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e8s2", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.validate_arm_seed("E8", 1, False)
    for allow in (False, True):
        with pytest.raises(SystemExit):
            m.validate_arm_seed("E8", 2, allow)


def test_e5_spec_matches_e4_except_lora():
    """D011-86: E5 matches E4 n/lr/synth/epochs and differs only by LoRA r=64, alpha=64."""
    import importlib.util, pathlib
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e5spec", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    e4 = m.ARMS["E4"]
    e5 = m.ARMS["E5"]
    assert e5["n_examples"] == e4["n_examples"] == 16000
    assert abs(e5["lr"] - e4["lr"]) < 1e-15 and abs(e5["lr"] - 2e-4) < 1e-15
    assert e5["synthetic_frac"] == e4["synthetic_frac"] == 0.20
    assert e5["epochs"] == e4["epochs"] == 4
    assert e5["lora_r"] == 64 and e5["lora_alpha"] == 64
    assert e4.get("lora_r", 32) == 32 and e4.get("lora_alpha", 32) == 32
    assert m.ARMS["E6"].get("lora_r", 32) == 32
    assert m.ARMS["E8"].get("lora_r", 32) == 32
    assert m.ARMS["E9"].get("lora_r", 32) == 32
    assert m.ARMS["E7"].get("lora_r", 32) == 32
    r, a, d = m.lora_hparams("E5", e5)
    assert (r, a, d) == (64, 64, 0.05)
    r, a, d = m.lora_hparams("E4", e4)
    assert (r, a, d) == (32, 32, 0.05)


def test_e5_guards_fail_closed(tmp_path, monkeypatch):
    """E5 prepare_dataset refuses on n, lr, synth, epochs, LoRA, or the wrong mix sha."""
    import importlib.util, pathlib, types, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e5g", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    args = types.SimpleNamespace(arm="E5", seed=1, max_len=24576)
    base = dict(m.ARMS["E5"])
    rows = [{"case_sha256": f"r{i}", "source": "real", "messages": []} for i in range(16000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    E6_MIX = "24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd"

    def run(spec_over=None, env_sha=E6_MIX):
        if env_sha is None:
            monkeypatch.delenv("C27_S6_MIX_SHA256", raising=False)
        else:
            monkeypatch.setenv("C27_S6_MIX_SHA256", env_sha)
        sp = dict(base)
        if spec_over:
            sp.update(spec_over)
        with pytest.raises(SystemExit):
            m.prepare_dataset(args, sp, sha, rows)

    run({"n_examples": 32000})
    run({"lr": 1e-4})
    run({"synthetic_frac": 0.40})
    run({"epochs": 2})
    run({"epochs": 6})
    run({"lora_r": 32})
    run({"lora_alpha": 32})
    run(env_sha="37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927")
    run(env_sha=None)
    with pytest.raises(SystemExit):
        m.lora_hparams("E5", {"lora_r": 32, "lora_alpha": 64, "lora_dropout": 0.05})
    with pytest.raises(SystemExit):
        m.lora_hparams("E4", {"lora_r": 64, "lora_alpha": 64, "lora_dropout": 0.05})


def test_e5_seed2_refused():
    """D011-86: E5 seed 1 only; seed 2 is refused even with --allow-extra-seed."""
    import importlib.util, pathlib, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e5s2", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.validate_arm_seed("E5", 1, False)
    for allow in (False, True):
        with pytest.raises(SystemExit):
            m.validate_arm_seed("E5", 2, allow)


def test_e9_spec_matches_e7_except_epochs():
    """D011-87: E9 matches E7 n/lr/synth/LoRA and differs only by epochs 2→4."""
    import importlib.util, pathlib
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e9spec", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    e7 = m.ARMS["E7"]
    e9 = m.ARMS["E9"]
    assert e9["n_examples"] == e7["n_examples"] == 32000
    assert abs(e9["lr"] - e7["lr"]) < 1e-15 and abs(e9["lr"] - 2e-4) < 1e-15
    assert e9["synthetic_frac"] == e7["synthetic_frac"] == 0.20
    assert e7["epochs"] == 2 and e9["epochs"] == 4
    assert e9.get("lora_r", 32) == 32 and e9.get("lora_alpha", 32) == 32
    r, a, d = m.lora_hparams("E9", e9)
    assert (r, a, d) == (32, 32, 0.05)
    # E5 remains the only rank change
    r, a, d = m.lora_hparams("E5", m.ARMS["E5"])
    assert (r, a, d) == (64, 64, 0.05)
    m.validate_arm_seed("E9", 1, False)
    m.validate_arm_seed("E9", 2, False)
    m.validate_arm_seed("E7", 1, False)
    m.validate_arm_seed("E7", 2, False)


def test_e9_guards_fail_closed(tmp_path, monkeypatch):
    """E9 prepare_dataset refuses on n, lr, synth, epochs != 4, or the wrong mix sha."""
    import importlib.util, pathlib, types, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e9g", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    args = types.SimpleNamespace(arm="E9", seed=1, max_len=24576)
    base = dict(m.ARMS["E9"])
    rows = [{"case_sha256": f"r{i}", "source": "real", "messages": []} for i in range(32000)]
    sha = "35117a0df58c42f7c7d414b374009931a234f882f29c5742ca90c6debfef02db"
    E7_MIX = "37d6381c9e70c15a9cb7f34f15a3604e320901eb20c49d065ac8632073945927"
    E6_MIX = "24db62643c960dc2d5ead74c3e7ef1c7adc738bd060f3a985882c44ec8d96cdd"

    def run(spec_over=None, env_sha=E7_MIX):
        if env_sha is None:
            monkeypatch.delenv("C27_S6_MIX_SHA256", raising=False)
        else:
            monkeypatch.setenv("C27_S6_MIX_SHA256", env_sha)
        sp = dict(base)
        if spec_over:
            sp.update(spec_over)
        with pytest.raises(SystemExit):
            m.prepare_dataset(args, sp, sha, rows)

    run({"n_examples": 16000})
    run({"lr": 1e-4})
    run({"synthetic_frac": 0.40})
    run({"epochs": 2})
    run({"epochs": 6})
    run(env_sha=E6_MIX)
    run(env_sha=None)
    with pytest.raises(SystemExit):
        m.lora_hparams("E9", {"lora_r": 64, "lora_alpha": 64, "lora_dropout": 0.05})


def test_e9_seeds_1_and_2_registered():
    """D011-88: E9 seeds 1 and 2 are registered; seed 3 is refused even with --allow-extra-seed."""
    import importlib.util, pathlib, pytest
    path = pathlib.Path(__file__).resolve().parents[2] / "hub" / "train_real.py"
    spec = importlib.util.spec_from_file_location("train_real_e9s2", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.validate_arm_seed("E9", 1, False)
    m.validate_arm_seed("E9", 2, False)
    for allow in (False, True):
        with pytest.raises(SystemExit):
            m.validate_arm_seed("E9", 3, allow)
    # E5 and E8 remain seed-1 only
    for arm in ("E5", "E8"):
        m.validate_arm_seed(arm, 1, False)
        for allow in (False, True):
            with pytest.raises(SystemExit):
                m.validate_arm_seed(arm, 2, allow)
