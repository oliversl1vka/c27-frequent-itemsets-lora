#!/usr/bin/env python3
"""D011-31 Hub-side chain (D011-33: optional "budget" mode -- shared memory-budget ledger env for every step,
reservations.json for the old prescan, run 13 + seed-1 + v4seed overlapping; D011-32: optional pre_wait, chain-launched prescan with watchdog, serial mode where each
heavy step runs alone): wait for the s27c heavy prescan to exit -> strict fail-closed check -> deploy the stage to live
~/c27_ops/g2 (.run11bak backups, sha256 vs repo) -> run 13 (seed 0) + seed-1 det5 rerun concurrently on the rebuilt units
-> after run 13 exits: verify4 seed-repeat -> x-canary (each only with RAM above the 25% rule). Any failure: write STOP.json,
launch nothing more. Status lines with timestamps go to LOG. Counts/hashes only; never prints rows or ids beyond id12.
Usage: chain_d011_31.py CONFIG.json"""
import datetime, hashlib, json, os, shutil, signal, subprocess, sys, time

AS_WALL_S = 14400


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class Stop(Exception):
    pass


class Chain:
    def __init__(self, cfg):
        self.cfg = cfg
        self.dir = os.path.expanduser(cfg["chain_dir"])
        os.makedirs(self.dir, exist_ok=True)
        self.log_path = os.path.join(self.dir, "chain.log")
        self.sleep = cfg.get("poll_s", 60)
        self.state = {}

    def x(self, p):
        return os.path.expanduser(p)

    def log(self, msg):
        line = f"{now()} {msg}"
        with open(self.log_path, "a") as f:
            f.write(line + "\n")
        print(line, flush=True)

    def stop(self, step, reasons):
        rec = {"stop": True, "step": step, "reasons": reasons, "time": now(), "state": self.state}
        p = os.path.join(self.dir, "STOP.json")
        with open(p + ".tmp", "w") as f:
            json.dump(rec, f, indent=1, sort_keys=True)
        os.replace(p + ".tmp", p)
        self.log(f"STOP step={step} reasons={json.dumps(reasons)}")
        raise Stop(step)

    # ---- memory ----
    def mem_avail_gib(self):
        if "fake_mem_gib" in self.cfg:
            return float(self.cfg["fake_mem_gib"])
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) / 1048576
        return 0.0

    # ---- step 1: wait for prescan ----
    def procs_matching(self, needle, allow_chain=False):
        out = []
        for pid in os.listdir("/proc"):
            if not pid.isdigit() or int(pid) == os.getpid():
                continue
            try:
                cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="replace")
            except OSError:
                continue
            if needle in cmd and (allow_chain or "chain_d011_31" not in cmd):
                out.append(int(pid))
        return out

    def pre_wait(self):
        """D011-32: wait for earlier runs of ours (old prescan, old chain) to exit before anything is launched."""
        for w in self.cfg.get("pre_wait", []):
            t0 = time.time(); last = 0
            while True:
                done_ok = True
                if w.get("done_file"):
                    f = self.x(w["done_file"])
                    done_ok = os.path.isfile(f) and (w.get("done_text") is None or w["done_text"] in open(f).read())
                running = self.procs_matching(w["needle"], allow_chain=True) if w.get("needle") else []
                if done_ok and not running:
                    self.log(f"pre_wait ok: {w.get('name', w.get('needle'))}")
                    break
                if time.time() - t0 > self.cfg.get("pre_wait_max_s", 172800):
                    self.stop("pre_wait", [f"{w.get('name', w.get('needle'))} still running after max wait"])
                if time.time() - last >= self.cfg.get("status_every_s", 1800):
                    self.log(f"pre_wait {w.get('name', w.get('needle'))}: done={done_ok} procs={len(running)} avail_gib={self.mem_avail_gib():.0f}")
                    last = time.time()
                time.sleep(self.sleep)

    def wait_prescan(self, proc=None):
        c = self.cfg; out = self.x(c["prescan_launcher_out"]); pdir = self.x(c["prescan_dir"])
        t0 = time.time(); last = 0
        while True:
            if proc is not None and self.watchdog({"prescan": proc}, [["prescan", c.get("prescan_kill_floor_gib", 255)]]):
                self.stop("wait_prescan", ["watchdog killed the prescan (25% RAM floor)"])
            done = os.path.isfile(out) and "PRESCAN_DONE" in open(out).read()
            if proc is not None and proc.poll() is not None and not done:
                self.stop("wait_prescan", [f"prescan launcher exited rc={proc.returncode} without PRESCAN_DONE"])
            running = self.procs_matching(os.path.basename(pdir.rstrip("/")))
            if done and not running:
                self.log("prescan exited (PRESCAN_DONE, no prescan process left)")
                return
            if time.time() - t0 > c.get("prescan_max_wait_s", 86400):
                self.stop("wait_prescan", ["prescan did not finish within max wait"])
            if time.time() - last >= c.get("status_every_s", 1800):
                self.log(f"waiting for prescan: done_line={done} procs={len(running)} avail_gib={self.mem_avail_gib():.0f}")
                last = time.time()
            time.sleep(self.sleep)

    # ---- step 2: strict check ----
    def check_prescan(self):
        return check_prescan(self.x(self.cfg["prescan_dir"]), self.x(self.cfg["prescan_launcher_out"]),
                             self.cfg["prescan_ids"], self.cfg["taxi_id12"], self.cfg.get("wall_s", AS_WALL_S))

    def check_prescan_sources(self):
        return check_prescan_sources(
            self.cfg["prescan_sources"],
            self.cfg.get("excluded_id12s") or [],
            self.cfg.get("required_oversize_id12s") or [],
            self.cfg["taxi_id12"],
            self.cfg.get("wall_s", AS_WALL_S),
            self.x,
        )

    # ---- step 3: deploy ----
    def deploy(self):
        c = self.cfg; reasons = []
        names = ["g2_det5.py", "g2_verify4.py", "run_g2v5.sh", "run12_det.sh", "run11_v4seed.sh", "run13_v4seed.sh"]
        if not c.get("budget"):
            names.insert(2, "g2_prescan.py")
        # D011-33: in budget mode the old s27c prescan (its own stage copy, never the live ~/c27_ops/g2 code) may still run;
        # live engines are only ever started directly as g2_det5.py / g2_verify4.py by the runners, which stay in the list.
        busy = [n for n in names if self.procs_matching(n)]
        if busy:
            self.stop("deploy", [f"G2 process still running: {busy}"])
        for it in c["deploy"]:
            src, dst, want = self.x(it["src"]), self.x(it["dst"]), it["sha256"]
            if not os.path.isfile(src) or sha(src) != want:
                reasons.append(f"source sha mismatch/missing: {os.path.basename(src)}")
        for it in c["verify_live"]:
            p = self.x(it["path"])
            if not os.path.isfile(p) or sha(p) != it["sha256"]:
                reasons.append(f"live file not equal to repo: {os.path.basename(p)}")
        u = self.x(c["units"]); m = self.x(c["units_rebuilt"])
        if not os.path.isfile(u) or sha(u) != c["units_sha256"]:
            reasons.append("rebuilt units sha mismatch")
        try:
            mk = json.load(open(m))
            if mk.get("units_sha256") != c["units_sha256"] or os.path.realpath(mk.get("units_path", "")) != os.path.realpath(u):
                reasons.append("UNITS_REBUILT_DET does not bind the rebuilt units")
        except (OSError, ValueError):
            reasons.append("UNITS_REBUILT_DET unreadable")
        if reasons:
            self.stop("deploy_precheck", reasons)
        for it in c["deploy"]:
            src, dst, want = self.x(it["src"]), self.x(it["dst"]), it["sha256"]
            bak = dst + ".run11bak"
            if os.path.exists(dst):
                if os.path.exists(bak):
                    if sha(bak) != sha(dst) and sha(dst) != want:
                        self.stop("deploy", [f"backup exists and differs: {os.path.basename(bak)}"])
                else:
                    shutil.copy2(dst, bak)
            tmp = dst + ".c31tmp"
            shutil.copy2(src, tmp); os.replace(tmp, dst)
            if sha(dst) != want:
                self.stop("deploy", [f"post-copy sha mismatch: {os.path.basename(dst)}"])
        self.log(f"deployed {len(c['deploy'])} files (sha256 == repo, .run11bak kept); verified {len(c['verify_live'])} live files")
        for chk in c["post_deploy_checks"]:
            r = subprocess.run(chk["cmd"], shell=True, cwd=self.x(chk.get("cwd", "~")), capture_output=True, text=True,
                               timeout=chk.get("timeout", 1800))
            outp = r.stdout + r.stderr
            ok = r.returncode == 0 and all(s in outp for s in chk.get("require", [])) and not any(s in outp for s in chk.get("forbid", []))
            self.log(f"check {chk['name']}: rc={r.returncode} ok={ok} tail={outp.strip().splitlines()[-1][:200] if outp.strip() else ''}")
            if not ok:
                self.stop("post_deploy_check", [chk["name"]])

    # ---- step 4+: runs ----
    def launch(self, name, cmd, env_extra):
        env = dict(os.environ)
        env.update(self.budget_env())
        env.update(self.exclude_env())
        env.update(env_extra)
        outp = os.path.join(self.dir, f"{name}.out")
        f = open(outp, "w")
        p = subprocess.Popen(["bash", "-c", cmd], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             env=env, start_new_session=True, cwd=self.x("~"))
        self.state[name] = {"pid": p.pid, "out": outp, "start": now()}
        self.log(f"launched {name} pid={p.pid} out={outp}")
        return p

    # ---- D011-33: shared memory budget ----
    def budget_env(self):
        c = self.cfg
        if not c.get("budget"):
            return {}
        return {"C27_G2_BUDGET_DIR": self.x(c["budget"]["dir"]), "C27_G2_BUDGET_CAP_GIB": str(c["budget"]["cap_gib"])}

    def exclude_env(self):
        c = self.cfg
        ex = c.get("exclude")
        if not ex:
            return {}
        return {"C27_G2_EXCLUDE": self.x(ex["path"]), "C27_G2_EXCLUDE_SHA256": ex["sha256"]}

    def exclude_setup(self):
        ex = self.cfg.get("exclude")
        if not ex:
            return
        p = self.x(ex["path"])
        if not os.path.isfile(p) or sha(p) != ex["sha256"]:
            self.stop("exclude_setup", ["exclude manifest missing or sha256 mismatch"])
        self.log(f"exclude manifest ok sha16={ex['sha256'][:16]} basename={os.path.basename(p)}")

    def budget_setup(self):
        b = self.cfg["budget"]; d = self.x(b["dir"]); os.makedirs(d, mode=0o700, exist_ok=True)
        if b["cap_gib"] > 700:
            self.stop("budget_setup", [f"budget cap {b['cap_gib']} > 700 GiB (D011-33)"])
        p = os.path.join(d, "reservations.json")
        with open(p + ".tmp", "w") as f:
            json.dump(b.get("reservations", []), f, indent=1, sort_keys=True)
        os.replace(p + ".tmp", p)
        if b.get("as_overrides"):
            q = os.path.join(d, "as_overrides.json")
            with open(q + ".tmp", "w") as f:
                json.dump(b["as_overrides"], f, indent=1, sort_keys=True)
            os.replace(q + ".tmp", q)
        self.log(f"budget dir={d} cap_gib={b['cap_gib']} reservations={json.dumps(b.get('reservations', []), sort_keys=True)}")

    def run_budget(self):
        """D011-33: run 13 + seed-1 det5 concurrently; v4seed as soon as run 13's det5 is done (its verify4 phase shares the
        budget); x-canary after run 13 is OK. Oversize records of all of them share the budget ledger (engine-side). Watchdog
        at the 25% floor kills in priority order (cfg kill_floor_gib). Any failure: no further launches, abort file for the
        v4seed waiter, wait for running children, then STOP."""
        c = self.cfg
        uenv = {"C27_G2_UNITS": self.x(c["units"]), "C27_G2_UNITS_SHA256": c["units_sha256"],
                "C27_UNITS_REBUILT": self.x(c["units_rebuilt"])}
        abort = os.path.join(self.dir, "ABORT")
        uenv_v4 = dict(uenv, C27_CHAIN_ABORT=abort)
        self.wait_ram("launch_run13")
        procs = {"run13": self.launch("run13", c["cmd_run13"], uenv)}
        time.sleep(c.get("stagger_s", 20))
        procs["seed1"] = self.launch("seed1", c["cmd_seed1"], uenv)
        killed = []; fails = []; rd = None; r13_done = False; last = 0
        while True:
            k = self.watchdog(procs)
            if k:
                killed.append(k); fails.append(f"watchdog killed {k} (25% RAM floor)")
            if time.time() - last >= c.get("status_every_s", 1800):
                self.log("status " + " ".join(f"{n}={'running' if p.poll() is None else 'exit' + str(p.returncode)}"
                                             for n, p in procs.items()) + f" avail_gib={self.mem_avail_gib():.0f}")
                last = time.time()
            txt13 = open(self.state["run13"]["out"]).read()
            rd = rd or run_dir_from(txt13)
            if (not fails and "v4seed" not in procs and rd and "det5 exit=0" in txt13
                    and os.path.isfile(os.path.join(rd, "trainside_filter.json"))
                    and self.mem_avail_gib() >= c["launch_min_avail_gib"]):
                procs["v4seed"] = self.launch("v4seed", c["cmd_v4seed"].replace("{RD}", rd), uenv_v4)
            if not r13_done and procs["run13"].poll() is not None:
                r13_done = True
                verdict = "OK_PROVISIONAL" if "G2V5_DONE_OK_PROVISIONAL" in txt13 else "NOT_OK"
                self.state["run13"].update({"exit": procs["run13"].returncode, "rundir": rd, "end": now(), "verdict": verdict})
                self.log(f"run13 exited rc={procs['run13'].returncode} verdict={verdict} rundir={rd}")
                if verdict != "OK_PROVISIONAL" or not rd:
                    fails.append(f"run13 verdict {verdict}")
                else:
                    marker_ok, why = marker_binds_units(rd, c["units_sha256"], self.x(c["units"]))
                    self.log(f"run13 marker binds units sha: {marker_ok} {why}")
                    if not marker_ok:
                        fails.append(f"run13_marker: {why}")
                if not fails and "v4seed" not in procs:
                    fails.append("run13 exited before v4seed could be launched")
                if not fails:
                    procs["xcanary"] = self.launch("xcanary", c["cmd_xcanary"].replace("{RD}", rd), {})
            if fails and not os.path.exists(abort):
                open(abort, "w").write(json.dumps(fails) + "\n")
                self.log(f"ABORT written (no further launches): {json.dumps(fails)}")
            if r13_done and all(p.poll() is not None for p in procs.values()):
                break
            time.sleep(self.sleep)
        # ---- collect ----
        s1 = open(self.state["seed1"]["out"]).read(); rd12 = run_dir_from(s1)
        self.state["seed1"].update({"exit": procs["seed1"].returncode, "rundir": rd12, "finished": "RUN12_FINISHED" in s1,
                                    "end": self.state["seed1"].get("end", now())})
        if rd and rd12:
            self.state["seed1_cmp"] = cmp_det(rd, rd12)
        self.log(f"seed1 exited rc={procs['seed1'].returncode} cmp={json.dumps(self.state.get('seed1_cmp'), sort_keys=True)}")
        if "RUN12_FINISHED" not in s1:
            fails.append("seed1 did not finish")
        if "v4seed" in procs:
            v = open(self.state["v4seed"]["out"]).read()
            self.state["v4seed"].update({"exit": procs["v4seed"].returncode, "end": now(), "finished": "RUN11_V4SEED_FINISHED" in v})
            self.log(f"v4seed exited rc={procs['v4seed'].returncode} finished={'RUN11_V4SEED_FINISHED' in v}")
            if "RUN11_V4SEED_FINISHED" not in v:
                fails.append("v4seed did not finish")
        if "xcanary" in procs:
            self.state["xcanary"].update({"exit": procs["xcanary"].returncode, "end": now()})
            self.log(f"xcanary exited rc={procs['xcanary'].returncode}")
            if procs["xcanary"].returncode != 0:
                fails.append(f"xcanary rc={procs['xcanary'].returncode}")
        if killed:
            self.state["killed"] = killed
        if fails:
            self.stop("budget_runs", sorted(set(fails), key=fails.index))

    def wait_ram(self, step):
        floor = self.cfg["launch_min_avail_gib"]; t0 = time.time()
        while self.mem_avail_gib() < floor:
            if time.time() - t0 > self.cfg.get("ram_wait_max_s", 7200):
                self.stop(step, [f"MemAvailable stayed below {floor} GiB"])
            time.sleep(self.sleep)

    def watchdog(self, procs, floors=None):
        a = self.mem_avail_gib()
        for name, floor in (floors or self.cfg["kill_floor_gib"]):
            p = procs.get(name)
            if p is not None and p.poll() is None and a < floor:
                try: os.killpg(p.pid, signal.SIGTERM)
                except ProcessLookupError: pass
                self.log(f"WATCHDOG killed {name} at avail_gib={a:.0f} < {floor}")
                self.state.setdefault("watchdog", []).append({"name": name, "avail_gib": round(a), "time": now()})
                return name
        return None

    def run(self):
        c = self.cfg
        try:
            self.log(f"chain start ({c.get('decision', 'D011-31')})")
            self.exclude_setup()
            if c.get("budget"):
                self.budget_setup()
            self.pre_wait()
            if c.get("prescan_sources"):
                ok, reasons, facts = self.check_prescan_sources()
                self.state["prescan"] = facts
                self.log(f"prescan_sources check ok={ok} facts={json.dumps(facts, sort_keys=True)}")
                if not ok:
                    self.stop("prescan_check", reasons)
            elif c.get("prescan_launch_cmd"):
                self.wait_ram("launch_prescan")
                pp = self.launch("prescan", c["prescan_launch_cmd"], {})
                self.wait_prescan(pp)
                ok, reasons, facts = self.check_prescan()
                self.state["prescan"] = facts
                self.log(f"prescan check ok={ok} facts={json.dumps(facts, sort_keys=True)}")
                if not ok:
                    self.stop("prescan_check", reasons)
            else:
                self.wait_prescan()
                ok, reasons, facts = self.check_prescan()
                self.state["prescan"] = facts
                self.log(f"prescan check ok={ok} facts={json.dumps(facts, sort_keys=True)}")
                if not ok:
                    self.stop("prescan_check", reasons)
            self.deploy()
            if c.get("budget"):
                self.run_budget()
                self.write_done()
                return 0
            if c.get("serial"):
                self.run_serial()
                self.write_done()
                return 0
            uenv = {"C27_G2_UNITS": self.x(c["units"]), "C27_G2_UNITS_SHA256": c["units_sha256"],
                    "C27_UNITS_REBUILT": self.x(c["units_rebuilt"])}
            self.wait_ram("launch_run13")
            procs = {"run13": self.launch("run13", c["cmd_run13"], uenv)}
            time.sleep(c.get("stagger_s", 20))
            procs["seed1"] = self.launch("seed1", c["cmd_seed1"], uenv)
            stage = "run13"; v4p = xcp = None; killed = []
            last = 0
            while True:
                k = self.watchdog(procs)
                if k:
                    killed.append(k)
                if time.time() - last >= c.get("status_every_s", 1800):
                    self.log("status " + " ".join(f"{n}={'running' if p.poll() is None else 'exit' + str(p.returncode)}"
                                                 for n, p in procs.items()) + f" avail_gib={self.mem_avail_gib():.0f}")
                    last = time.time()
                if stage == "run13" and procs["run13"].poll() is not None:
                    txt = open(self.state["run13"]["out"]).read()
                    rd = run_dir_from(txt)
                    self.state["run13"].update({"exit": procs["run13"].returncode, "rundir": rd, "end": now()})
                    verdict = "OK_PROVISIONAL" if "G2V5_DONE_OK_PROVISIONAL" in txt else "NOT_OK"
                    self.state["run13"]["verdict"] = verdict
                    self.log(f"run13 exited rc={procs['run13'].returncode} verdict={verdict} rundir={rd}")
                    if "run13" in killed or verdict != "OK_PROVISIONAL" or not rd:
                        self.finish_seed1(procs)
                        self.stop("run13", [f"run13 verdict {verdict}" + (" (watchdog)" if "run13" in killed else "")])
                    marker_ok, why = marker_binds_units(rd, c["units_sha256"], self.x(c["units"]))
                    self.log(f"run13 marker binds units sha: {marker_ok} {why}")
                    if not marker_ok:
                        self.finish_seed1(procs)
                        self.stop("run13_marker", [why])
                    if killed:
                        self.finish_seed1(procs)
                        self.stop("run13", [f"watchdog killed {killed} during run13; no further launches"])
                    self.wait_ram("launch_v4seed")
                    procs["v4seed"] = v4p = self.launch("v4seed", c["cmd_v4seed"].replace("{RD}", rd), uenv)
                    stage = "v4seed"
                if stage == "v4seed" and v4p.poll() is not None:
                    txt = open(self.state["v4seed"]["out"]).read()
                    self.state["v4seed"].update({"exit": v4p.returncode, "end": now(), "finished": "RUN11_V4SEED_FINISHED" in txt})
                    self.log(f"v4seed exited rc={v4p.returncode} finished={'RUN11_V4SEED_FINISHED' in txt}")
                    if "v4seed" in killed or "RUN11_V4SEED_FINISHED" not in txt:
                        self.finish_seed1(procs)
                        self.stop("v4seed", ["v4seed did not finish"])
                    self.wait_ram("launch_xcanary")
                    procs["xcanary"] = xcp = self.launch("xcanary", c["cmd_xcanary"].replace("{RD}", self.state["run13"]["rundir"]), {})
                    stage = "xcanary"
                if stage == "xcanary" and xcp.poll() is not None:
                    self.state["xcanary"].update({"exit": xcp.returncode, "end": now()})
                    self.log(f"xcanary exited rc={xcp.returncode}")
                    if xcp.returncode != 0:
                        self.finish_seed1(procs)
                        self.stop("xcanary", [f"xcanary rc={xcp.returncode}"])
                    stage = "seed1"
                if stage == "seed1":
                    self.finish_seed1(procs)
                    break
                time.sleep(self.sleep)
            self.write_done()
        except Stop:
            return 2
        return 0

    def run_step(self, name, cmd, env, floor):
        """Launch one step alone (D011-32: nothing else of ours concurrently); watchdog; return (rc, text, killed)."""
        self.wait_ram(f"launch_{name}")
        p = self.launch(name, cmd, env); last = 0; killed = False
        while p.poll() is None:
            if self.watchdog({name: p}, [[name, floor]]):
                killed = True
            if time.time() - last >= self.cfg.get("status_every_s", 1800):
                self.log(f"status {name}=running avail_gib={self.mem_avail_gib():.0f}")
                last = time.time()
            time.sleep(self.sleep)
        txt = open(self.state[name]["out"]).read()
        self.state[name].update({"exit": p.returncode, "end": now(), "killed": killed})
        self.log(f"{name} exited rc={p.returncode} killed={killed}")
        if killed:
            self.stop(name, [f"watchdog killed {name} (25% RAM floor); no further launches"])
        return p.returncode, txt

    def run_serial(self):
        c = self.cfg; fl = dict(c["kill_floor_gib"])
        uenv = {"C27_G2_UNITS": self.x(c["units"]), "C27_G2_UNITS_SHA256": c["units_sha256"],
                "C27_UNITS_REBUILT": self.x(c["units_rebuilt"])}
        rc, txt = self.run_step("run13", c["cmd_run13"], uenv, fl["run13"])
        rd = run_dir_from(txt)
        verdict = "OK_PROVISIONAL" if "G2V5_DONE_OK_PROVISIONAL" in txt else "NOT_OK"
        self.state["run13"].update({"rundir": rd, "verdict": verdict})
        self.log(f"run13 verdict={verdict} rundir={rd}")
        if verdict != "OK_PROVISIONAL" or not rd:
            self.stop("run13", [f"run13 verdict {verdict}"])
        marker_ok, why = marker_binds_units(rd, c["units_sha256"], self.x(c["units"]))
        self.log(f"run13 marker binds units sha: {marker_ok} {why}")
        if not marker_ok:
            self.stop("run13_marker", [why])
        rc, _ = self.run_step("xcanary", c["cmd_xcanary"].replace("{RD}", rd), {}, fl.get("xcanary", fl["run13"]))
        if rc != 0:
            self.stop("xcanary", [f"xcanary rc={rc}"])
        rc, txt = self.run_step("seed1", c["cmd_seed1"], uenv, fl["seed1"])
        rd12 = run_dir_from(txt)
        self.state["seed1"].update({"rundir": rd12, "finished": "RUN12_FINISHED" in txt})
        if rd12:
            self.state["seed1_cmp"] = cmp_det(rd, rd12)
        self.log(f"seed1 cmp={json.dumps(self.state.get('seed1_cmp'), sort_keys=True)}")
        if "RUN12_FINISHED" not in txt:
            self.stop("seed1", ["seed1 did not finish"])
        rc, txt = self.run_step("v4seed", c["cmd_v4seed"].replace("{RD}", rd), uenv, fl["v4seed"])
        self.state["v4seed"]["finished"] = "RUN11_V4SEED_FINISHED" in txt
        if "RUN11_V4SEED_FINISHED" not in txt:
            self.stop("v4seed", ["v4seed did not finish"])

    def finish_seed1(self, procs):
        p = procs.get("seed1")
        if p is None:
            return
        while p.poll() is None:
            self.watchdog({"seed1": p})
            time.sleep(self.sleep)
        txt = open(self.state["seed1"]["out"]).read()
        rd12 = run_dir_from(txt)
        self.state["seed1"].update({"exit": p.returncode, "rundir": rd12, "finished": "RUN12_FINISHED" in txt, "end": now()})
        rd = self.state.get("run13", {}).get("rundir")
        if rd and rd12:
            self.state["seed1_cmp"] = cmp_det(rd, rd12)
        self.log(f"seed1 exited rc={p.returncode} cmp={json.dumps(self.state.get('seed1_cmp'), sort_keys=True)}")
        procs.pop("seed1", None)

    def write_done(self):
        p = os.path.join(self.dir, "CHAIN_DONE.json")
        with open(p + ".tmp", "w") as f:
            json.dump({"done": True, "time": now(), "state": self.state}, f, indent=1, sort_keys=True)
        os.replace(p + ".tmp", p)
        self.log("CHAIN_DONE (verdicts and consults are for the session; no marker written by the chain)")


def run_dir_from(txt):
    for line in txt.splitlines():
        if "rundir=" in line:
            return line.split("rundir=", 1)[1].strip().split()[0]
    return None


def cmp_det(rd, rd12):
    out = {}
    for fn in ("hold_keys.bin", "hold_tabs.bin", "keyhash_det.jsonl"):
        a, b = os.path.join(rd, fn), os.path.join(rd12, fn)
        out[fn] = (sha(a) == sha(b)) if (os.path.isfile(a) and os.path.isfile(b)) else None
    out["all_identical"] = all(v is True for v in out.values())
    return out


def marker_binds_units(rd, want_sha, units_path):
    p = os.path.join(rd, "G2V5_DET_VERIFY_OK_PROVISIONAL")
    try:
        lines = open(p).read().split("\n")
        rec = json.loads(lines[1])
    except (OSError, ValueError, IndexError):
        return False, "marker missing/unparseable"
    if (rec.get("input_sha256") or {}).get("units.jsonl") != want_sha:
        return False, "marker units sha != rebuilt units sha"
    if os.path.realpath((rec.get("input_paths") or {}).get("units.jsonl", "")) != os.path.realpath(units_path):
        return False, "marker units path != rebuilt units path"
    return True, "ok"


def _records(p):
    with open(p) as f:
        return [json.loads(l) for l in f if l.strip()]


def check_prescan(pdir, launcher_out, ids, taxi, wall_s=AS_WALL_S, listed_only=False, excluded_id12s=None):
    """Strict, fail-closed. Returns (ok, reasons, facts)."""
    reasons, facts = [], {}
    excluded = set(excluded_id12s or [])
    listed = set(ids)
    try:
        txt = open(launcher_out).read()
    except OSError:
        return False, ["launcher output missing"], facts
    for eng in ("det5", "v4"):
        if f"{eng} exit=0" not in txt:
            reasons.append(f"{eng} exit not 0")
    if listed_only:
        # D011-34: sources may hold excluded/re-run records, so the merge line may be PRESCAN_ISSUES; per-record checks below
        if "PRESCAN_DONE" not in txt:
            reasons.append("merge did not finish (no PRESCAN_DONE)")
    elif "PRESCAN_CLEAN" not in txt:
        reasons.append("merge status line is not PRESCAN_CLEAN")
    want = set(ids)
    for eng in ("det5", "v4"):
        try:
            s = json.load(open(os.path.join(pdir, eng, "summary.json")))
            recs = _records(os.path.join(pdir, eng, "records.jsonl"))
        except (OSError, ValueError):
            reasons.append(f"{eng} summary/records missing or unparseable")
            continue
        if listed_only:
            n_all = len(recs)
            recs = [r for r in recs if r.get("id12") in listed]
        got = {r.get("id12") for r in recs}
        f = facts[eng] = {"records": len(recs), "issues": len(s.get("issues") or []), "deferred": len(s.get("deferred") or []),
                          "max_elapsed_s": round(max([float(r.get("elapsed", 0)) for r in recs] or [0]), 1)}
        if listed_only:
            f["records_in_source"] = n_all
        if got != want or len(recs) != len(want):
            reasons.append(f"{eng} record set != expected ({len(got & want)}/{len(want)} expected, {len(recs)} records)")
        issues = s.get("issues") or []
        if listed_only:
            issues = [iss for iss in issues if iss.get("id12") in listed]
            unlisted_n = len(s.get("issues") or []) - len(issues)
            if unlisted_n:
                f[f"{eng}_unlisted_issues_ignored"] = unlisted_n
        if issues:
            reasons.append(f"{eng} issues={len(issues)}")
        if s.get("deferred"):
            reasons.append(f"{eng} deferred={len(s['deferred'])}")
        for side, cnt in ({} if listed_only else (s.get("counts_by_side") or {})).items():
            for k in ("unread", "timeout", "oom", "reader_fail", "rc_short"):
                if int(cnt.get(k, 0) or 0):
                    reasons.append(f"{eng} side {side} {k}={cnt[k]}")
        bad_status = [
            r["id12"]
            for r in recs
            if r.get("status") != "ok" and not (listed_only and r.get("id12") in excluded)
        ]
        if bad_status:
            reasons.append(f"{eng} non-ok records={bad_status}")
        for r in recs:
            if listed_only and r.get("id12") in excluded:
                continue
            if int(r.get("reader_fail", 0)) or int(r.get("rc_short", 0)) or r.get("rc_class_unchecked"):
                reasons.append(f"{eng} {r['id12']} reader_fail/rc_short/rc_unchecked")
            if int(r.get("zip_tabular_unread", 0) or 0):
                reasons.append(f"{eng} {r['id12']} zip_tabular_unread={r['zip_tabular_unread']}")
            if float(r.get("elapsed", 0)) >= wall_s:
                reasons.append(f"{eng} {r['id12']} elapsed {float(r['elapsed']):.0f} >= wall {wall_s}")
        skip_taxi = listed_only and taxi in excluded
        if not skip_taxi:
            t = [r for r in recs if r.get("id12") == taxi]
            f["taxi_status"] = t[0].get("status") if t else None
            f["taxi_elapsed_s"] = round(float(t[0].get("elapsed", 0)), 1) if t else None
            if not t or t[0].get("status") != "ok":
                reasons.append(f"{eng} taxi status {f['taxi_status']} (must be ok, not oom)")
    try:
        m = json.load(open(os.path.join(pdir, "merged.json")))
        facts["merged"] = {"disagree": len(m.get("disagree") or []), "combined_issues": len(m.get("combined_issues") or [])}
        disagree = m.get("disagree") or []
        combined = m.get("combined_issues") or []
        if listed_only:
            unlisted_dis = [d for d in disagree if d.get("id12") not in listed]
            if unlisted_dis:
                facts["merged_unlisted_disagree_ignored"] = len(unlisted_dis)
            disagree = [d for d in disagree if d.get("id12") in listed]
            unlisted_ci = [d for d in combined if d.get("id12") not in listed]
            if unlisted_ci:
                facts["merged_unlisted_combined_ignored"] = len(unlisted_ci)
            combined = [d for d in combined if d.get("id12") in listed]
        if disagree:
            reasons.append(f"disagreements={len(disagree)}")
        if combined:
            reasons.append(f"combined_issues={len(combined)}")
    except (OSError, ValueError):
        reasons.append("merged.json missing or unparseable")
    return (not reasons), reasons, facts


def check_prescan_sources(sources, excluded_id12s, required_oversize_id12s, taxi, wall_s, expand):
    """D011-34: validate listed prescan outputs per source (no prescan launch)."""
    reasons, facts = [], {}
    excluded = set(excluded_id12s or [])
    listed = set()
    for src in sources:
        pdir = expand(src["dir"])
        lo = expand(src["launcher_out"])
        ids = list(src["ids"])
        listed |= set(ids)
        if excluded & set(ids):
            reasons.append(f"prescan source {pdir}: listed id overlaps excluded_id12s")
        ok, sub, sub_facts = check_prescan(
            pdir, lo, ids, taxi, wall_s, listed_only=True, excluded_id12s=excluded
        )
        facts[os.path.basename(pdir.rstrip("/"))] = sub_facts
        for r in sub:
            reasons.append(f"{os.path.basename(pdir)}: {r}")
    want = set(required_oversize_id12s or []) - excluded
    if listed != want:
        reasons.append(f"listed id12 union {len(listed)} != required minus excluded {len(want)}")
    return (not reasons), reasons, facts


if __name__ == "__main__":
    cfg = json.load(open(sys.argv[1]))
    sys.exit(Chain(cfg).run())
