import hashlib, importlib.util, json, os, sys
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("chain31", os.path.join(ROOT, "hub", "chain_d011_31.py"))
C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
IDS = ["1e6117aa1802", "9b8f43f7eb96", "cba6cf72b7a5", "b119fbb6c9e9", "25af8f577fc6", "c720f203fc6a"]
TAXI = IDS[0]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def rec(i, **kw):
    r = {"id12": i, "side": "H", "family": "f", "status": "ok", "elapsed": 100.0, "reader_fail": 0, "rc_short": 0,
         "rc_class_unchecked": [], "zip_tabular_unread": 0}
    r.update(kw); return r


def summ(**kw):
    s = {"engine": "x", "issues": [], "deferred": [], "wall_seconds": 1,
         "counts_by_side": {"H": {"records": 6, "ok": 6, "timeout": 0, "oom": 0, "unread": 0, "reader_fail": 0, "rc_short": 0}}}
    s.update(kw); return s


def make_prescan(tmp, mut=None, out_txt="det5 exit=0\nv4 exit=0\nPRESCAN_CLEAN\nPRESCAN_DONE\n"):
    pdir = tmp / "prescan_fake_heavy"; d = {}
    for eng in ("det5", "v4"):
        (pdir / eng).mkdir(parents=True, exist_ok=True)
        d[eng] = {"summary": summ(), "records": [rec(i) for i in IDS]}
    d["merged"] = {"disagree": [], "combined_issues": [], "det5_summary": {}, "verify4_summary": {}}
    if mut:
        mut(d)
    for eng in ("det5", "v4"):
        (pdir / eng / "summary.json").write_text(json.dumps(d[eng]["summary"]))
        (pdir / eng / "records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in d[eng]["records"]))
    (pdir / "merged.json").write_text(json.dumps(d["merged"]))
    lo = tmp / "launcher.out"; lo.write_text(out_txt)
    return str(pdir), str(lo)


def test_pass_branch(tmp_path):
    ok, reasons, facts = C.check_prescan(*make_prescan(tmp_path), IDS, TAXI)
    assert ok and reasons == [] and facts["det5"]["taxi_status"] == "ok"


def _set(eng, idx, **kw):
    def m(d):
        d[eng]["records"][idx].update(kw)
    return m


FAILS = {
    "det5_issue": lambda d: d["det5"]["summary"].update(issues=[{"kind": "x"}]),
    "v4_issue": lambda d: d["v4"]["summary"].update(issues=[{"kind": "x"}]),
    "disagree": lambda d: d["merged"].update(disagree=[{"id12": "a"}]),
    "combined": lambda d: d["merged"].update(combined_issues=[{"id12": "a"}]),
    "deferred": lambda d: d["v4"]["summary"].update(deferred=["a"]),
    "unread_side": lambda d: d["det5"]["summary"]["counts_by_side"]["H"].update(unread=1),
    "zip_unread": _set("v4", 2, zip_tabular_unread=1),
    "unread_status": _set("det5", 3, status="unread"),
    "taxi_oom": _set("v4", 0, status="oom"),
    "taxi_timeout_det5": _set("det5", 0, status="timeout"),
    "wall": _set("det5", 1, elapsed=14400.0),
    "wall_v4": _set("v4", 4, elapsed=20000.0),
    "reader_fail": _set("v4", 5, reader_fail=1),
    "rc_short": _set("det5", 5, rc_short=2),
    "rc_unchecked": _set("det5", 2, rc_class_unchecked=["T"]),
    "missing_id": lambda d: d["v4"]["records"].pop(),
    "dup_id": lambda d: d["det5"]["records"].append(rec(IDS[1])),
    "taxi_missing": lambda d: d["det5"]["records"].__setitem__(0, rec("ffffffffffff")),
}


@pytest.mark.parametrize("name", sorted(FAILS))
def test_fail_branches(tmp_path, name):
    ok, reasons, _ = C.check_prescan(*make_prescan(tmp_path, FAILS[name]), IDS, TAXI)
    assert not ok and reasons


@pytest.mark.parametrize("txt", ["det5 exit=1\nv4 exit=0\nPRESCAN_CLEAN\nPRESCAN_DONE\n",
                                 "det5 exit=0\nv4 exit=137\nPRESCAN_CLEAN\nPRESCAN_DONE\n",
                                 "det5 exit=0\nv4 exit=0\nPRESCAN_ISSUES 3\nPRESCAN_DONE\n"])
def test_fail_launcher_out(tmp_path, txt):
    ok, reasons, _ = C.check_prescan(*make_prescan(tmp_path, out_txt=txt), IDS, TAXI)
    assert not ok


def test_missing_files_fail_closed(tmp_path):
    pdir, lo = make_prescan(tmp_path)
    os.remove(os.path.join(pdir, "merged.json"))
    assert not C.check_prescan(pdir, lo, IDS, TAXI)[0]
    os.remove(os.path.join(pdir, "v4", "records.jsonl"))
    assert not C.check_prescan(pdir, lo, IDS, TAXI)[0]
    assert not C.check_prescan(pdir, str(tmp_path / "nope"), IDS, TAXI)[0]


# ---------------- e2e with stub runners ----------------
UNITS = b'{"u":1}\n'


def stub(path, body):
    path.write_text("#!/bin/bash\n" + body); return str(path)


def e2e_cfg(tmp, run13_ok=True, v4_ok=True, seed1_same=True, src_bad=False, bak_conflict=False, mem=900,
            prescan_mut=None, selftest_fail=False, marker_sha=None):
    pdir, lo = make_prescan(tmp, prescan_mut)
    live = tmp / "live"; live.mkdir(); stage = tmp / "stage"; stage.mkdir()
    (live / "a.py").write_text("old\n"); (stage / "a.py").write_text("new\n")
    want = sha(b"bad\n" if src_bad else b"new\n")
    if bak_conflict:
        (live / "a.py.run11bak").write_text("other\n")
    (live / "same.py").write_text("same\n")
    u = tmp / "units.jsonl"; u.write_bytes(UNITS); us = sha(UNITS)
    (tmp / "UNITS_REBUILT_DET.json").write_text(json.dumps({"units_sha256": us, "units_path": str(u)}))
    rd = tmp / "rd13"; rd12 = tmp / "rd12"; marker = json.dumps({"input_sha256": {"units.jsonl": marker_sha or us},
                                                                   "input_paths": {"units.jsonl": str(u)}})
    r13 = stub(tmp / "r13.sh", f"""mkdir -p {rd}; echo "start x rundir={rd}"; [ "$C27_G2_UNITS_SHA256" = "{us}" ] || exit 9
printf 'A' > {rd}/hold_keys.bin; printf 'B' > {rd}/hold_tabs.bin; printf 'C' > {rd}/keyhash_det.jsonl
printf 'G2V5_DET_VERIFY_OK_PROVISIONAL\\n%s\\n' '{marker}' > {rd}/G2V5_DET_VERIFY_OK_PROVISIONAL
sleep 1; {'echo G2V5_DONE_OK_PROVISIONAL' if run13_ok else 'echo G2V5_FAIL det5; exit 1'}
""")
    s1 = stub(tmp / "s1.sh", f"""mkdir -p {rd12}; echo "start x rundir={rd12}"; sleep 2
printf '{'A' if seed1_same else 'Z'}' > {rd12}/hold_keys.bin; printf 'B' > {rd12}/hold_tabs.bin; printf 'C' > {rd12}/keyhash_det.jsonl; echo RUN12_FINISHED
""")
    v4 = stub(tmp / "v4.sh", f"""echo "V4SEED_CMP $1"; {'echo RUN11_V4SEED_FINISHED' if v4_ok else 'exit 3'}\n""")
    xc = stub(tmp / "xc.sh", 'echo "XCANARY $1"\n')
    st = "echo \"{'pass': 1, 'fail': ['x']}\"" if selftest_fail else "echo \"{'pass': 1, 'fail': []}\""
    return {"chain_dir": str(tmp / "chain"), "prescan_dir": pdir, "prescan_launcher_out": lo, "prescan_ids": IDS,
            "taxi_id12": TAXI, "deploy": [{"src": str(stage / "a.py"), "dst": str(live / "a.py"), "sha256": want}],
            "verify_live": [{"path": str(live / "same.py"), "sha256": sha(b"same\n")}],
            "units": str(u), "units_sha256": us, "units_rebuilt": str(tmp / "UNITS_REBUILT_DET.json"),
            "post_deploy_checks": [{"name": "selftest5", "cwd": str(tmp), "cmd": st, "require": ["'fail': []"]}],
            "cmd_run13": f"bash {r13}", "cmd_seed1": f"bash {s1}", "cmd_v4seed": f"bash {v4} {{RD}}",
            "cmd_xcanary": f"bash {xc} {{RD}}/hold_keys.bin", "launch_min_avail_gib": 300,
            "kill_floor_gib": [["seed1", 280], ["v4seed", 270], ["run13", 255]], "fake_mem_gib": mem,
            "poll_s": 0.2, "status_every_s": 1, "stagger_s": 0, "ram_wait_max_s": 1, "prescan_max_wait_s": 5}


def run_chain(cfg):
    ch = C.Chain(cfg); rc = ch.run()
    d = cfg["chain_dir"]
    stop = json.load(open(os.path.join(d, "STOP.json"))) if os.path.exists(os.path.join(d, "STOP.json")) else None
    done = json.load(open(os.path.join(d, "CHAIN_DONE.json"))) if os.path.exists(os.path.join(d, "CHAIN_DONE.json")) else None
    return rc, stop, done, open(os.path.join(d, "chain.log")).read()


def test_e2e_pass(tmp_path):
    cfg = e2e_cfg(tmp_path)
    rc, stop, done, log = run_chain(cfg)
    assert rc == 0 and stop is None and done
    st = done["state"]
    assert st["run13"]["verdict"] == "OK_PROVISIONAL" and st["seed1_cmp"]["all_identical"] is True
    assert st["v4seed"]["finished"] and st["xcanary"]["exit"] == 0
    assert open(tmp_path / "live" / "a.py").read() == "new\n" and open(tmp_path / "live" / "a.py.run11bak").read() == "old\n"
    assert "CHAIN_DONE" in log and "launched run13" in log


def test_e2e_seed1_differs_recorded(tmp_path):
    rc, stop, done, _ = run_chain(e2e_cfg(tmp_path, seed1_same=False))
    assert done["state"]["seed1_cmp"]["hold_keys.bin"] is False and done["state"]["seed1_cmp"]["all_identical"] is False


@pytest.mark.parametrize("kw,step", [
    ({"prescan_mut": FAILS["taxi_oom"]}, "prescan_check"),
    ({"src_bad": True}, "deploy_precheck"),
    ({"bak_conflict": True}, "deploy"),
    ({"selftest_fail": True}, "post_deploy_check"),
    ({"mem": 200}, "launch_run13"),
    ({"run13_ok": False}, "run13"),
    ({"marker_sha": "0" * 64}, "run13_marker"),
    ({"v4_ok": False}, "v4seed"),
])
def test_e2e_stop_branches(tmp_path, kw, step):
    cfg = e2e_cfg(tmp_path, **kw)
    rc, stop, done, log = run_chain(cfg)
    assert rc == 2 and stop and stop["step"] == step and done is None
    if step in ("prescan_check", "deploy_precheck", "post_deploy_check", "launch_run13"):
        assert "launched run13" not in log
    if step in ("prescan_check", "deploy_precheck"):
        assert open(tmp_path / "live" / "a.py").read() == "old\n"
    if step in ("run13", "run13_marker"):
        assert "launched v4seed" not in log and "seed1 exited" in log


def test_e2e_units_marker_mismatch(tmp_path):
    cfg = e2e_cfg(tmp_path)
    json.dump({"units_sha256": "f" * 64, "units_path": cfg["units"]}, open(cfg["units_rebuilt"], "w"))
    rc, stop, _, _ = run_chain(cfg)
    assert stop["step"] == "deploy_precheck"


def test_wait_prescan_times_out(tmp_path):
    cfg = e2e_cfg(tmp_path)
    open(cfg["prescan_launcher_out"], "w").write("det5 exit=0\n")
    cfg["prescan_max_wait_s"] = 0.5
    rc, stop, _, _ = run_chain(cfg)
    assert stop["step"] == "wait_prescan"


def test_watchdog_kills_seed1_then_stops(tmp_path):
    cfg = e2e_cfg(tmp_path)
    ch = C.Chain(cfg)
    import subprocess
    p = subprocess.Popen(["sleep", "30"], start_new_session=True)
    ch.cfg["fake_mem_gib"] = 275
    assert ch.watchdog({"seed1": p, "run13": None}) == "seed1"
    p.wait(timeout=5)
    assert p.returncode != 0


def _sha_in_history(rel, want):
    """Historic chain configs pin the file version deployed at the time; accept the current file or any committed version."""
    import subprocess
    if sha(open(os.path.join(ROOT, rel), "rb").read()) == want:
        return True
    revs = subprocess.run(["git", "-C", ROOT, "rev-list", "HEAD", "--", rel], capture_output=True, text=True).stdout.split()
    for r in revs:
        b = subprocess.run(["git", "-C", ROOT, "show", f"{r}:{rel}"], capture_output=True).stdout
        if sha(b) == want:
            return True
    return False


def test_deploy_config_matches_repo():
    cfg = json.load(open(os.path.join(ROOT, "ops", "chain31_config.json")))
    rel = {"g2_det5.py": "src/g2/g2_det5.py", "g2_readers_g2.py": "src/g2/g2_readers_g2.py", "g2_verify4.py": "src/g2/g2_verify4.py",
           "test_runner_marker_layout.py": "tests/g2/test_runner_marker_layout.py", "run_g2v5.sh": "hub/run_g2v5.sh",
           "run12_det.sh": "hub/run12_det.sh", "run11_v4seed.sh": "hub/run11_v4seed.sh"}
    names = [os.path.basename(it["dst"]) for it in cfg["deploy"]]
    assert sorted(names) == sorted(rel)
    for it in cfg["deploy"]:
        assert _sha_in_history(rel[os.path.basename(it["dst"])], it["sha256"])
    assert cfg["units_sha256"].startswith("bacc0267") and cfg["wall_s"] == 14400
    assert cfg["launch_min_avail_gib"] >= 246


# ---------------- D011-32: serial mode, pre_wait, chain-launched prescan ----------------
def serial_cfg(tmp, **kw):
    cfg = e2e_cfg(tmp, **kw)
    cfg.update({"serial": True, "kill_floor_gib": [["run13", 255], ["xcanary", 255], ["seed1", 255], ["v4seed", 255]]})
    return cfg


def test_serial_pass_and_order(tmp_path):
    rc, stop, done, log = run_chain(serial_cfg(tmp_path))
    assert rc == 0 and stop is None and done
    order = [l.split("launched ")[1].split()[0] for l in log.splitlines() if "launched " in l]
    assert order == ["run13", "xcanary", "seed1", "v4seed"]
    st = done["state"]
    assert st["seed1_cmp"]["all_identical"] is True and st["v4seed"]["finished"]
    # nothing overlapped: each step started after the previous one ended
    assert st["run13"]["end"] <= st["xcanary"]["start"] <= st["xcanary"]["end"] <= st["seed1"]["start"]
    assert st["seed1"]["end"] <= st["v4seed"]["start"]


@pytest.mark.parametrize("kw,step", [({"run13_ok": False}, "run13"), ({"marker_sha": "0" * 64}, "run13_marker"),
                                     ({"v4_ok": False}, "v4seed"), ({"mem": 200}, "launch_run13")])
def test_serial_stop_branches(tmp_path, kw, step):
    rc, stop, done, log = run_chain(serial_cfg(tmp_path, **kw))
    assert rc == 2 and stop["step"] == step and done is None
    if step in ("run13", "run13_marker"):
        assert "launched seed1" not in log and "launched v4seed" not in log


def test_serial_watchdog_kill_stops(tmp_path, monkeypatch):
    cfg = serial_cfg(tmp_path)
    ch = C.Chain(cfg)
    calls = {"n": 0}

    def mem():
        calls["n"] += 1
        return 900 if calls["n"] < 2 else 200   # RAM collapses while run13 runs
    monkeypatch.setattr(ch, "mem_avail_gib", mem)
    assert ch.run() == 2
    stop = json.load(open(os.path.join(cfg["chain_dir"], "STOP.json")))
    assert stop["step"] == "run13" and "watchdog" in stop["reasons"][0]


def test_pre_wait_blocks_until_done_file(tmp_path):
    cfg = serial_cfg(tmp_path)
    flag = tmp_path / "old_stop.json"
    cfg["pre_wait"] = [{"name": "old chain", "done_file": str(flag), "done_text": '"stop": true'}]
    cfg["pre_wait_max_s"] = 0.5
    rc, stop, _, log = run_chain(cfg)
    assert stop["step"] == "pre_wait" and "launched" not in log
    os.remove(os.path.join(cfg["chain_dir"], "STOP.json"))
    flag.write_text('{"stop": true}')
    rc, stop, done, _ = run_chain(cfg)
    assert rc == 0 and done


def test_chain_launches_prescan(tmp_path):
    cfg = serial_cfg(tmp_path)
    pdir = cfg["prescan_dir"]
    lo = os.path.join(cfg["chain_dir"], "prescan.out")
    os.remove(cfg["prescan_launcher_out"])
    cfg["prescan_launcher_out"] = lo
    cfg["prescan_launch_cmd"] = "sleep 1; echo 'det5 exit=0'; echo 'v4 exit=0'; echo PRESCAN_CLEAN; echo PRESCAN_DONE"
    rc, stop, done, log = run_chain(cfg)
    assert rc == 0 and done and "launched prescan" in log


def test_chain_prescan_launcher_dies(tmp_path):
    cfg = serial_cfg(tmp_path)
    cfg["prescan_launcher_out"] = os.path.join(cfg["chain_dir"], "prescan.out")
    cfg["prescan_launch_cmd"] = "echo 'det5 exit=1'; exit 1"
    rc, stop, _, log = run_chain(cfg)
    assert stop["step"] == "wait_prescan" and "launched run13" not in log


def test_wall_28800_for_oversize(tmp_path):
    pdir, lo = make_prescan(tmp_path, _set("det5", 1, elapsed=20000.0))
    assert not C.check_prescan(pdir, lo, IDS, TAXI, 14400)[0]
    assert C.check_prescan(pdir, lo, IDS, TAXI, 28800)[0]
    pdir2, lo2 = make_prescan(tmp_path / "b", _set("v4", 1, elapsed=28800.0))
    assert not C.check_prescan(pdir2, lo2, IDS, TAXI, 28800)[0]


def test_chain32_config_matches_repo():
    cfg = json.load(open(os.path.join(ROOT, "ops", "chain32_config.json")))
    rel = {"g2_det5.py": "src/g2/g2_det5.py", "g2_readers_g2.py": "src/g2/g2_readers_g2.py", "g2_verify4.py": "src/g2/g2_verify4.py",
           "test_runner_marker_layout.py": "tests/g2/test_runner_marker_layout.py", "run_g2v5.sh": "hub/run_g2v5.sh",
           "run12_det.sh": "hub/run12_det.sh", "run11_v4seed.sh": "hub/run11_v4seed.sh"}
    for it in cfg["deploy"]:
        assert _sha_in_history(rel[os.path.basename(it["dst"])], it["sha256"])
    assert cfg["serial"] is True and cfg["wall_s"] == 28800 and cfg["units_sha256"].startswith("bacc0267")
    assert sorted(cfg["prescan_ids"]) == sorted(["1e6117aa1802", "cba6cf72b7a5", "b119fbb6c9e9"])
    assert all(f >= 246 for _, f in cfg["kill_floor_gib"]) and cfg["prescan_kill_floor_gib"] >= 246
    assert cfg["prescan_dir"] in cfg["prescan_launch_cmd"]


# ---------------- D011-33 budget mode ----------------
def budget_cfg(tmp, r13_det5_ok=True, **kw):
    cfg = e2e_cfg(tmp, **kw)
    rd = tmp / "rd13"
    # run13 stub: det5 phase writes trainside_filter + "det5 exit=0", then a "verify4" phase long enough for v4seed to overlap
    us = cfg["units_sha256"]
    marker = json.dumps({"input_sha256": {"units.jsonl": kw.get("marker_sha") or us}, "input_paths": {"units.jsonl": cfg["units"]}})
    ok = kw.get("run13_ok", True)
    r13 = stub(tmp / "r13b.sh", f"""mkdir -p {rd}; echo "start x rundir={rd}"; [ "$C27_G2_UNITS_SHA256" = "{us}" ] || exit 9
[ -n "$C27_G2_BUDGET_DIR" ] || {{ echo NO_BUDGET_ENV; exit 8; }}
printf 'A' > {rd}/hold_keys.bin; printf 'B' > {rd}/hold_tabs.bin; printf 'C' > {rd}/keyhash_det.jsonl
{'echo "{}" > ' + str(rd) + '/trainside_filter.json; echo "det5 exit=0"' if r13_det5_ok else 'echo "det5 exit=1"; echo G2V5_FAIL det5; exit 1'}
sleep 2; printf 'G2V5_DET_VERIFY_OK_PROVISIONAL\\n%s\\n' '{marker}' > {rd}/G2V5_DET_VERIFY_OK_PROVISIONAL
{'echo G2V5_DONE_OK_PROVISIONAL' if ok else 'echo G2V5_DONE_FAIL; exit 1'}
""")
    v4 = stub(tmp / "v4b.sh", f"""[ -n "$C27_G2_BUDGET_DIR" ] || exit 8; echo "start v4 $1"; date +%s.%N > {tmp}/v4_start
for i in $(seq 1 50); do [ -f "$C27_CHAIN_ABORT" ] && {{ echo V4SEED_ABORT; exit 3; }}; [ -f {rd}/G2V5_DET_VERIFY_OK_PROVISIONAL ] && break; sleep 0.1; done
{'echo RUN11_V4SEED_FINISHED' if kw.get('v4_ok', True) else 'exit 3'}
""")
    cfg.update({"cmd_run13": f"bash {r13}", "cmd_v4seed": f"bash {v4} {{RD}}",
                "budget": {"dir": str(tmp / "budget"), "cap_gib": 700,
                           "reservations": [{"name": "old prescan", "gib": 256, "needle": "prescan_s27c_heavy_x"}]},
                "kill_floor_gib": [["seed1", 255], ["v4seed", 255], ["run13", 255], ["xcanary", 255]]})
    return cfg


def _launch_order(log):
    return [l.split("launched ")[1].split()[0] for l in log.splitlines() if "launched " in l]


def test_budget_pass_overlap_and_env(tmp_path):
    cfg = budget_cfg(tmp_path)
    rc, stop, done, log = run_chain(cfg)
    assert rc == 0 and stop is None and done, log
    order = _launch_order(log)
    assert order[:2] == ["run13", "seed1"] and order.index("v4seed") < order.index("xcanary")
    st = done["state"]
    # v4seed was launched while run13 was still running (not strictly after)
    assert st["v4seed"]["start"] <= st["run13"]["end"]
    assert st["v4seed"]["finished"] and st["seed1_cmp"]["all_identical"] is True
    res = json.load(open(tmp_path / "budget" / "reservations.json"))
    assert res == [{"gib": 256, "name": "old prescan", "needle": "prescan_s27c_heavy_x"}]
    assert "NO_BUDGET_ENV" not in open(st["run13"]["out"]).read()


def test_budget_run13_fail_aborts_v4seed_no_xcanary(tmp_path):
    rc, stop, done, log = run_chain(budget_cfg(tmp_path, run13_ok=False))
    assert rc == 2 and stop["step"] == "budget_runs" and done is None
    assert "launched xcanary" not in log and "ABORT written" in log
    assert any("run13 verdict" in r for r in stop["reasons"])


def test_budget_det5_fail_never_launches_v4seed(tmp_path):
    rc, stop, done, log = run_chain(budget_cfg(tmp_path, r13_det5_ok=False))
    assert rc == 2 and "launched v4seed" not in log and "launched xcanary" not in log


def test_budget_marker_mismatch_stops(tmp_path):
    rc, stop, done, log = run_chain(budget_cfg(tmp_path, marker_sha="0" * 64))
    assert rc == 2 and any("run13_marker" in r for r in stop["reasons"]) and "launched xcanary" not in log


def test_budget_watchdog_kills_seed1_first(tmp_path, monkeypatch):
    cfg = budget_cfg(tmp_path)
    ch = C.Chain(cfg); calls = {"n": 0}

    def mem():
        calls["n"] += 1
        return 900 if calls["n"] < 3 else 200
    monkeypatch.setattr(ch, "mem_avail_gib", mem)
    assert ch.run() == 2
    stop = json.load(open(os.path.join(cfg["chain_dir"], "STOP.json")))
    log = open(os.path.join(cfg["chain_dir"], "chain.log")).read()
    kills = [l.split("WATCHDOG killed ")[1].split()[0] for l in log.splitlines() if "WATCHDOG killed" in l]
    assert kills and kills[0] == "seed1"
    assert any("watchdog killed seed1" in r for r in stop["reasons"]) and "launched xcanary" not in log


def test_budget_cap_over_700_stops(tmp_path):
    cfg = budget_cfg(tmp_path); cfg["budget"]["cap_gib"] = 701
    rc, stop, done, log = run_chain(cfg)
    assert rc == 2 and stop["step"] == "budget_setup" and "launched" not in log


def test_budget_deploy_busy_ignores_old_prescan_only(tmp_path, monkeypatch):
    cfg = budget_cfg(tmp_path); ch = C.Chain(cfg)
    monkeypatch.setattr(ch, "procs_matching", lambda n, allow_chain=False: [1] if n == "g2_prescan.py" else [])
    ch.deploy()   # budget mode: an old prescan (own stage copy) does not block the live deploy
    monkeypatch.setattr(ch, "procs_matching", lambda n, allow_chain=False: [1] if n == "g2_det5.py" else [])
    with pytest.raises(C.Stop):
        ch.deploy()



def _v4seed_home(tmp, write_seed0):
    home = tmp / "home"; g2 = home / "c27_ops" / "g2"; g2.mkdir(parents=True)
    vb = home / "c27_data" / "venv-data" / "bin"; vb.mkdir(parents=True); os.symlink(sys.executable, vb / "python")
    (g2 / "g2_verify4.py").write_text(
        "import json,os,sys\nrd=sys.argv[4];s=os.environ['G2V4_OUTSUFFIX']\n"
        "open(f'{rd}/keyhash_verify{s}.jsonl','w').write('k\\n')\n"
        "json.dump({'counts':{'a':0}},open(f'{rd}/g2_verify_result{s}.json','w'))\n")
    rd = tmp / "rd"; rd.mkdir(); (rd / "trainside_filter.json").write_text("{}")
    if write_seed0:
        (rd / "keyhash_verify.jsonl").write_text("k\n"); (rd / "g2_verify_result.json").write_text(json.dumps({"counts": {"a": 0}}))
    u = tmp / "u.jsonl"; u.write_bytes(UNITS)
    env = dict(os.environ, HOME=str(home), C27_G2_UNITS=str(u), C27_G2_UNITS_SHA256=sha(UNITS), C27_V4SEED_POLL_S="0.1",
               C27_CHAIN_ABORT=str(tmp / "ABORT"))
    return rd, env


def test_run13_v4seed_waits_then_compares(tmp_path):
    import subprocess, threading, time as _t
    rd, env = _v4seed_home(tmp_path, write_seed0=False)
    def later():
        _t.sleep(1.0); (rd / "keyhash_verify.jsonl").write_text("k\n")
        (rd / "g2_verify_result.json").write_text(json.dumps({"counts": {"a": 0}}))
    th = threading.Thread(target=later); th.start()
    r = subprocess.run(["bash", os.path.join(ROOT, "hub", "run13_v4seed.sh"), str(rd)], env=env, capture_output=True, text=True, timeout=60)
    th.join()
    assert "seed0 verify4 result present" in r.stdout and "RUN11_V4SEED_FINISHED" in r.stdout
    cmp = json.load(open(rd / "v4seed_cmp.json"))
    assert cmp["byte_identical"] is True and cmp["counts_equal"] is True


def test_run13_v4seed_abort_and_timeout(tmp_path):
    import subprocess
    rd, env = _v4seed_home(tmp_path, write_seed0=False)
    (tmp_path / "ABORT").write_text("x")
    r = subprocess.run(["bash", os.path.join(ROOT, "hub", "run13_v4seed.sh"), str(rd)], env=env, capture_output=True, text=True, timeout=60)
    assert "V4SEED_ABORT" in r.stdout and "RUN11_V4SEED_FINISHED" not in r.stdout and r.returncode == 3
    os.remove(tmp_path / "ABORT"); env["C27_V4SEED_MAX_WAIT_S"] = "0"
    r = subprocess.run(["bash", os.path.join(ROOT, "hub", "run13_v4seed.sh"), str(rd)], env=env, capture_output=True, text=True, timeout=60)
    assert "V4SEED_FAIL" in r.stdout and "RUN11_V4SEED_FINISHED" not in r.stdout


def test_prescan_heavy33_concurrent_and_needs_budget():
    s = open(os.path.join(ROOT, "hub", "prescan_heavy33.sh")).read()
    assert "g2_stage33" in s and "C27_G2_BUDGET_DIR:-" in s
    assert s.count("--include-oversize --only $IDS") == 2 and "wait $p1" in s and "wait $p2" in s


def test_chain33_config_matches_repo():
    cfg = json.load(open(os.path.join(ROOT, "ops", "chain33_config.json")))
    rel = {"g2_det5.py": "src/g2/g2_det5.py", "g2_readers_g2.py": "src/g2/g2_readers_g2.py", "g2_verify4.py": "src/g2/g2_verify4.py",
           "g2_budget.py": "src/g2/g2_budget.py", "test_runner_marker_layout.py": "tests/g2/test_runner_marker_layout.py",
           "run_g2v5.sh": "hub/run_g2v5.sh", "run12_det.sh": "hub/run12_det.sh", "run13_v4seed.sh": "hub/run13_v4seed.sh"}
    assert sorted(os.path.basename(it["dst"]) for it in cfg["deploy"]) == sorted(rel)
    for it in cfg["deploy"]:
        assert _sha_in_history(rel[os.path.basename(it["dst"])], it["sha256"])
    assert "serial" not in cfg and cfg["pre_wait"] == [] and cfg["wall_s"] == 28800
    b = cfg["budget"]; assert b["cap_gib"] == 700
    assert b["reservations"] == [{"name": b["reservations"][0]["name"], "gib": 256, "needle": "prescan_s27c_heavy_20261030_090950"}]
    assert [n for n, _ in cfg["kill_floor_gib"]][:3] == ["seed1", "v4seed", "run13"]
    assert all(f >= 246 for _, f in cfg["kill_floor_gib"]) and cfg["prescan_kill_floor_gib"] >= 246
    assert "prescan_heavy33.sh" in cfg["prescan_launch_cmd"] and cfg["prescan_dir"] in cfg["prescan_launch_cmd"]
    assert "run13_v4seed.sh" in cfg["cmd_v4seed"] and cfg["units_sha256"].startswith("bacc0267")


def test_exclude_setup_pass(tmp_path):
    exc = tmp_path / "exc.json"
    body = json.dumps({"families": ["f1"]}).encode()
    exc.write_bytes(body)
    sh = hashlib.sha256(body).hexdigest()
    cfg = e2e_cfg(tmp_path)
    cfg["exclude"] = {"path": str(exc), "sha256": sh}
    cfg["prescan_sources"] = [
        {"dir": cfg["prescan_dir"], "launcher_out": cfg["prescan_launcher_out"], "ids": IDS},
    ]
    cfg["excluded_id12s"] = []
    cfg["required_oversize_id12s"] = IDS
    rc, stop, done, _ = run_chain(cfg)
    assert rc == 0 and done


def test_exclude_setup_fail_bad_sha(tmp_path):
    exc = tmp_path / "exc.json"
    exc.write_text(json.dumps({"families": ["f1"]}))
    cfg = e2e_cfg(tmp_path)
    cfg["exclude"] = {"path": str(exc), "sha256": "0" * 64}
    rc, stop, _, _ = run_chain(cfg)
    assert rc == 2 and stop["step"] == "exclude_setup"


def test_prescan_sources_pass(tmp_path):
    pdir, lo = make_prescan(tmp_path)
    cfg = e2e_cfg(tmp_path)
    cfg["prescan_sources"] = [{"dir": pdir, "launcher_out": lo, "ids": IDS}]
    cfg["excluded_id12s"] = []
    cfg["required_oversize_id12s"] = IDS
    rc, stop, done, _ = run_chain(cfg)
    assert rc == 0 and done


def test_prescan_sources_unlisted_disagree_ignored(tmp_path):
    pdir, lo = make_prescan(tmp_path, lambda d: d["merged"].update(disagree=[{"id12": "notlisted"}]))
    cfg = e2e_cfg(tmp_path)
    cfg["prescan_sources"] = [{"dir": pdir, "launcher_out": lo, "ids": IDS}]
    cfg["excluded_id12s"] = []
    cfg["required_oversize_id12s"] = IDS
    ok, reasons, facts = C.check_prescan_sources(
        cfg["prescan_sources"], [], IDS, TAXI, 14400, lambda p: p
    )
    assert ok and not reasons


def test_prescan_sources_listed_disagree_fails(tmp_path):
    pdir, lo = make_prescan(tmp_path, lambda d: d["merged"].update(disagree=[{"id12": IDS[1]}]))
    ok, reasons, _ = C.check_prescan_sources(
        [{"dir": pdir, "launcher_out": lo, "ids": IDS}], [], IDS, TAXI, 14400, lambda p: p
    )
    assert not ok and any("disagreements" in r for r in reasons)


def test_prescan_sources_disjoint_fail(tmp_path):
    pdir, lo = make_prescan(tmp_path)
    ok, reasons, _ = C.check_prescan_sources(
        [{"dir": pdir, "launcher_out": lo, "ids": IDS}], [IDS[0]], IDS, TAXI, 14400, lambda p: p
    )
    assert not ok and any("excluded_id12s" in r for r in reasons)


def test_prescan_sources_required_mismatch(tmp_path):
    pdir, lo = make_prescan(tmp_path)
    ok, reasons, _ = C.check_prescan_sources(
        [{"dir": pdir, "launcher_out": lo, "ids": IDS[:3]}], [], IDS, TAXI, 14400, lambda p: p
    )
    assert not ok and any("required minus excluded" in r for r in reasons)


def test_prescan_taxi_skipped_when_excluded(tmp_path):
    listed = [i for i in IDS if i != TAXI]
    pdir, lo = make_prescan(tmp_path)
    for eng in ("det5", "v4"):
        os.path.join(pdir, eng, "records.jsonl")
        open(os.path.join(pdir, eng, "records.jsonl"), "w").write(
            "".join(json.dumps(rec(i)) + "\n" for i in listed)
        )
    ok, reasons, _ = C.check_prescan(
        pdir, lo, listed, TAXI, 14400, listed_only=True, excluded_id12s={TAXI}
    )
    assert ok, reasons



# ---- D011-34: realistic two-source check (unlisted failed records present, merge line PRESCAN_ISSUES) ----
ISS = "det5 exit=0\nv4 exit=0\nPRESCAN_ISSUES\nPRESCAN_DONE\n"


def _two_sources(tmp_path, mut_a=None, mut_b=None, txt_b=ISS):
    a_ids, b_ids = IDS[1:4], IDS[4:6]          # IDS[0] is the taxi (excluded)
    def bad_a(d):                               # source A: taxi oom + b-ids timeout (re-run in B), all unlisted for A
        for eng in ("det5", "v4"):
            d[eng]["records"][0].update(status="oom")
            for i in (4, 5):
                d[eng]["records"][i].update(status="timeout", elapsed=14400.0)
            d[eng]["summary"].update(issues=[{"id12": IDS[0]}, {"id12": IDS[4]}],
                                     counts_by_side={"H": {"oom": 1, "timeout": 2}})
        d["merged"].update(combined_issues=[{"id12": IDS[0]}, {"id12": IDS[5]}], disagree=[{"id12": IDS[4]}])
        if mut_a: mut_a(d)
    def bad_b(d):                               # source B: only taxi + the two re-run ids; taxi failed
        for eng in ("det5", "v4"):
            d[eng]["records"] = [rec(IDS[0]), rec(IDS[4]), rec(IDS[5])]
            d[eng]["records"][0].update(status="timeout" if eng == "det5" else "oom", elapsed=28800.0)
            d[eng]["summary"].update(issues=[{"id12": IDS[0]}], counts_by_side={"H": {"oom": 1}})
        d["merged"].update(combined_issues=[{"id12": IDS[0]}])
        if mut_b: mut_b(d)
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    pa, la = make_prescan(tmp_path / "a", bad_a, out_txt=ISS)
    pb, lb = make_prescan(tmp_path / "b", bad_b, out_txt=txt_b)
    src = [{"dir": pa, "launcher_out": la, "ids": a_ids}, {"dir": pb, "launcher_out": lb, "ids": b_ids}]
    return C.check_prescan_sources(src, [IDS[0]], IDS, IDS[0], 28800, lambda x: x)


def test_prescan_sources_realistic_pass(tmp_path):
    ok, reasons, facts = _two_sources(tmp_path)
    assert ok, reasons


@pytest.mark.parametrize("which", ["listed_bad_status", "listed_issue", "listed_wall", "no_done", "exit_nonzero"])
def test_prescan_sources_realistic_fail(tmp_path, which):
    kw = {}
    if which == "listed_bad_status":
        kw["mut_b"] = lambda d: d["v4"]["records"][1].update(status="timeout")
    elif which == "listed_issue":
        kw["mut_b"] = lambda d: d["merged"].update(combined_issues=[{"id12": IDS[5]}])
    elif which == "listed_wall":
        kw["mut_b"] = lambda d: d["det5"]["records"][2].update(elapsed=28800.0)
    elif which == "no_done":
        kw["txt_b"] = "det5 exit=0\nv4 exit=0\nPRESCAN_ISSUES\n"
    else:
        kw["txt_b"] = "det5 exit=0\nv4 exit=1\nPRESCAN_ISSUES\nPRESCAN_DONE\n"
    ok, reasons, _ = _two_sources(tmp_path, **kw)
    assert not ok and reasons


def test_d011_34_manifest_pins():
    m = json.load(open(os.path.join(ROOT, "manifests", "g2_exclusions_d011_34.json")))
    assert m["families"] == ["uci:339"] and m["record_id12s"] == ["1e6117aa1802"]
    assert m["expected_families_n"] == 1 and m["expected_records_n"] == 1


def test_chain34_config_matches_repo():
    cfg = json.load(open(os.path.join(ROOT, "ops", "chain34_config.json")))
    rel = {"g2_det5.py": "src/g2/g2_det5.py", "g2_readers_g2.py": "src/g2/g2_readers_g2.py", "g2_verify4.py": "src/g2/g2_verify4.py",
           "g2_budget.py": "src/g2/g2_budget.py", "test_runner_marker_layout.py": "tests/g2/test_runner_marker_layout.py",
           "run_g2v5.sh": "hub/run_g2v5.sh", "run12_det.sh": "hub/run12_det.sh", "run13_v4seed.sh": "hub/run13_v4seed.sh"}
    assert sorted(os.path.basename(it["dst"]) for it in cfg["deploy"]) == sorted(rel)
    for it in cfg["deploy"]:   # chain34 pins the CURRENT files exactly
        assert it["sha256"] == sha(open(os.path.join(ROOT, rel[os.path.basename(it["dst"])]), "rb").read())
        assert "g2_stage34" in it["src"] or "chain34/src" in it["src"]
    assert cfg["decision"] == "D011-34" and cfg["chain_dir"] == "~/c27_ops/chain34"
    assert cfg["exclude"]["sha256"] == sha(open(os.path.join(ROOT, "manifests", "g2_exclusions_d011_34.json"), "rb").read())
    assert cfg["excluded_id12s"] == ["1e6117aa1802"] and "prescan_launch_cmd" not in cfg and "prescan_dir" not in cfg
    listed = [i for s in cfg["prescan_sources"] for i in s["ids"]]
    assert sorted(listed) == sorted(set(cfg["required_oversize_id12s"]) - {"1e6117aa1802"}) and len(listed) == 5
    assert cfg["budget"]["cap_gib"] == 700 and cfg["budget"]["reservations"] == []
    assert [n for n, _ in cfg["kill_floor_gib"]][:3] == ["seed1", "v4seed", "run13"] and all(f >= 246 for _, f in cfg["kill_floor_gib"])
    assert cfg["units_sha256"].startswith("bacc0267") and cfg["wall_s"] == 28800 and cfg["launch_min_avail_gib"] >= 246
