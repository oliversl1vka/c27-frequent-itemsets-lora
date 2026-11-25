# Addendum: D011-83 E4_s2 TRAINING_FAILED_INFRA_SUSPECTED (no scores)

Recorded 2026-11-13 ~18:08 CET from a live Hub check of run `E4_s2_20261113_043928`. This does not rewrite the D011-83 launch package. There are **no scores**. No eval was started. **No retry was performed.** Under the current campaign rules, a failed training job is not auto-rerun. The next-arm decision is pending Oliver. The 17:21 CET checkpoint was left untouched.

Kind: `TRAINING_FAILED_INFRA_SUSPECTED`. Compact evidence: `audit/d050/trace/D83_FAILURE_EVIDENCE.json`. Frozen orchestrator STATE (copied unchanged): `audit/d050/trace/d83_STATE_after_failure.json` (sha256 `934d8e2321e6ab1608da94a473e7b34af2d741995afee7ee5d74ecac3ceb41c5`).

## Run (incomplete)

- Run: `E4_s2_20261113_043928`. Launch pin co2 `a99e8a3f1c2538809dd0d95184d9feb3980f5c1a`, orch pid 524628, trainer pid 524795, GPU2 only. Identical E4 16k/20% mix sha `24db6264…`, pool sha `7fd19850…`, parent sha `35117a0d…`, `--max_len 24576`, lr 2e-4, 4 epochs, seed 2. `hub/train_real.py` sha `1a24d166…`.
- Schedule 04:40:49 CET 13 Nov: 4 epochs, **924** total steps, warmup 28. Training started and ran normally through epoch 4.
- Last metrics line: step **917/924**, epoch 4, loss 0.0008520706457662387, at **17:49:54 CET**. There is no `end` event, no `ended_ok`, and no adapter at the rundir root. `n_steps` in metrics.jsonl is 917. Loss and step interval through 917 look healthy (≈51.7 s/step, comparable to E4_s1).
- Orch log and `~/c27_ops/d83/STATE.json` froze at **17:48:27 CET** with `state=running`, detail `915 steps`, pid 524628 (the 2-minute poll). The orchestrator never recorded `failed`, `blocked`, or `ALL done`.
- `train.log` contains only the model-load progress banner. There is no Traceback and no CUDA/Python error.
- No `~/c27_runs/ft_eval/E4_s2_20261113_043928_B32768` directory. No `D83_SCORES.json`.
- At the 18:07:17 CET recheck, pids 524628 and 524795 were gone, no d83/train_real/d68/score/base_eval process was running, and GPU2 was 0 MiB / 0% util. Foreign compute on GPU0 (ollama pid 564524, 918 MiB) was not touched. GPU1 was idle.

## Checkpoint (preserved, not resumed)

- The last checkpoint event in metrics.jsonl is at **17:21:34 CET**, path `~/c27_runs/real/E4_s2_20261113_043928/ckpt`. That write sits immediately after the step **884** metrics line (17:21:33 CET, epoch 4, loss ≈0.000727). The on-disk files (`adapter_model.safetensors` 346,294,736 bytes, `adapter_config.json`, `README.md`) have mtimes 17:21:33–17:21:34 CET. This is the 25th (and last) checkpoint of the run, overwriting the same `ckpt/` path on a ~30-minute cadence.
- The checkpoint was **left untouched**. It was not loaded, copied, deleted, or used to resume training.

## Cause evidence (no privileges; nothing restarted)

Likely cause: the Jupyter user server restarted at ~17:50 CET and took the trainer and orchestrator with it. This is suspected, not proven. A GPU OOM is not ruled out.

Supporting observations:

- A new `jupyterhub-singleuser` process, pid **563102**, started at **17:49:59 CET** (5 seconds after the last metrics line), with parent pid 1 and cmdline `/opt/tljh/user/bin/python /opt/tljh/user/bin/jupyterhub-singleuser`. The Jupyter runtime file `~/.local/share/jupyter/runtime/jpserver-563102.json` has mtime 17:50 CET.
- Both campaign pids vanished together, with no fail-closed orch state and no Python traceback, which is the pattern expected if the user server (and therefore its child processes) was torn down mid-run rather than if `train_real.py` exited cleanly.
- `journalctl` was unreadable (insufficient permissions). `dmesg` was unreadable (`Operation not permitted`), so a kernel or GPU OOM log could not be checked.
- The live Jupyter service cgroup (`system.slice/system-jupyter-[hub-user].slice/jupyter-[hub-user].service`) is readable: `memory.max` 805,306,368,000 bytes (≈750 GiB), `memory.peak` 434,160,738,304 bytes (≈404 GiB), and `memory.events` reports `oom 0`, `oom_kill 0`, `oom_group_kill 0`. Those counters are host-RAM cgroup events only, and the current/peak values were observed after the restart, so they do **not** rule out a GPU OOM during the run.

Nothing on the Hub was restarted as part of this record. No training was launched, resumed from the checkpoint, or retried.

## Locks

At 18:07:17 CET both stale locks were still present: `~/c27_runs/train_slot.lock` (payload `{"arm": "E4", "pid": 524795, "seed": 2}`, mtime 04:39 CET) and `~/c27_ops/d83/orchestrate.lock` (empty flock file, mtime 04:39 CET). After a repeat check at **18:08:30 CET** confirmed pids 524628 and 524795 gone, no C27 training/orch/eval process, GPU2 idle at 0 MiB, and `flock LOCK_EX|LOCK_NB` succeeding on both files, they were unlinked. The checkpoint was still present after clearance. This is logged in RUNLOG.

## Policy

This remains an exploratory post-plan A/B package that did not produce scores. Training failures are not auto-rerun under the current rules. This addendum does not authorize a retry, a checkpoint resume, or a next arm. The next-arm decision is pending Oliver.
