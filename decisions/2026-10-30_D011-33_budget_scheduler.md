# D011-33 — shared memory-budget scheduler for G2 oversize records; overlapped prescan / run 13 / seed-1 / v4seed

Ruling by Research under Oliver's standing order, 2026-10-30 15:58 CET. Reason: Oliver's supervisor meeting is 7 Nov; the
serial D011-32 schedule (G2 done ~Mon/Tue) is too slow. Compress without weakening any check.

## What changed
1. **Budget ledger** `src/g2/g2_budget.py` (Composer 2.5 build; reviewed, two fixes by me — see below). Hub dir
   `~/c27_ops/g2_budget` (env `C27_G2_BUDGET_DIR`, cap `C27_G2_BUDGET_CAP_GIB`=700). `ledger.json` under `fcntl.flock`
   (`ledger.lock`); entries {pid,id12,gib,tag,t}; dead pids pruned at every inspection (a killed/oom'd worker frees its budget).
   An oversize record starts only if sum(AS of running oversize records + active reservations) + its own AS <= 700 GiB.
   Per-record AS: taxi 1e6117aa1802 384 GiB; every other oversize record 128 GiB (measured peaks b119 ~59–80, cba6 ~14,
   9b8f ~4 GiB, all < 0.9 x 128); `as_overrides.json` can only raise a value. `reservations.json` [{name,gib,needle}] counts
   a process we did not launch under the ledger while any /proc cmdline contains the needle.
2. **Engines** (det5 `read_open_budgeted`, verify4 `scan_budgeted`): acquire BEFORE the record registers in _STARTED and arms
   its alarm (budget waiting is never counted against the 8 h per-record wall or task timeout), lower RLIMIT_AS to the
   record's budget value, release in `finally`. Phase-2 pool = min(8, n) when the budget is enabled (else 1, unchanged);
   with the budget enabled phase 2's not-started limit = `_phase2_wall_cap_s(n)` so a record waiting for budget is not
   declared never_started after 900 s. verify4's oom backstop reads the (lowered) soft limit, so 0.9 x 128 GiB applies to
   non-taxi records. Engines stay independent (no cross-import). Phase-1 pools (64, 48 GiB, 2,700 s) unchanged.
   Without `C27_G2_BUDGET_DIR` behaviour is byte-for-byte the D011-32 path.
3. **Prescan** big pool min(8, n) with the budgeted wrappers; `hub/prescan_heavy33.sh` runs det5 and verify4 concurrently
   on taxi, cba6, b119 (stage `~/c27_ops/g2_stage33`); refuses to run without the budget env.
4. **Chain** `hub/chain_d011_31.py` "budget" mode (`ops/chain33_config.json`, dir `~/c27_ops/chain33`):
   reservations written at start; no pre_wait (does not idle for the old prescan); launches the new prescan at once;
   same strict fail-closed prescan check (wall < 28,800 s, 0 issues/disagreements/unread, taxi ok); deploy (the busy check
   no longer counts `g2_prescan.py`, because the old prescan runs its own stage copy, never live ~/c27_ops/g2; direct
   g2_det5.py/g2_verify4.py and all runners still block); run 13 + seed-1 det5 together; **v4seed** (`hub/run13_v4seed.sh`)
   launched as soon as run 13 prints `det5 exit=0` and trainside_filter.json exists, its verify4 seed-1 pass overlapping run
   13's verify4 (all outputs suffixed `seed1`, no shared file); its comparison waits for run 13's atomic
   g2_verify_result.json (max 48 h, or aborts on the chain's ABORT file); x-canary after run 13 OK. Watchdog at 255 GiB with
   kill priority seed1 > v4seed > run13 > xcanary; any kill or failure: ABORT file, no further launches, wait for children,
   STOP.json. The comparison logic, runners' marker step, units binding (bacc0267…) and all checks are unchanged.

## Old verify4 prescan (item 3)
Counted at 256 GiB via reservation needle `prescan_s27c_heavy_20261030_090950` (its big pool of 2 under the s27c stage).
Disclosure: its second big worker (also rlimit 256 GiB) is not separately counted; at most one taxi-class record is in its
big pool and its non-taxi records peak far below 256 (b119 ~80 GiB); the 255 GiB watchdog is the backstop.

## Item 4 (early untrained-baseline eval) — NOT run
See commit 1fd8495: D011-29 keeps the GPU baseline eval closed until G2 consensus + H1-render PASS, and the PLAN's HOLD
rules ("a collision is resolved before any output exists"; G4b/H3 blocks TEST work; G1-eval blocks DEV scoring) forbid
rendering/generating on candidate HOLD cases now. Added to the Sonnet consult items (audit/consult/g2v5_final_round_items.md).

## Risks disclosed
- CPU: run 13 det5/verify4 + seed-1 det5 + v4seed verify4 phase-1 pools of 64 each can overlap (~192 procs on 112 CPUs).
  Phase-1 max record so far 1,563 s vs the 2,700 s limit (1.7x slack); phase 1 is short (~25 min) and run 13 starts first,
  seed-1 20 s later, v4seed only after run 13's det5 (hours later), so the full triple overlap is limited to run 13 verify4
  phase 1 + v4seed phase 1. A phase-1 timeout would show as a non-ok record and fail closed (no weakening).
- Taxi peak is near its limit (old verify4 taxi worker RSS ~220–230 GiB under 256); at 384 GiB the D011-32 margin applies.
- Budget fairness is first-come (30 s polls); a 384 GiB taxi request can wait behind 128 GiB records; bounded (finite records).

## Fixes to the Composer build (by me)
- Wrappers called `scan(rid, need_prim=...)` by keyword; an existing test stub (positional `in_h`) raised TypeError before
  start, and the collector then waits for never-started -> hang. Changed both wrappers to positional calls (engine
  signatures unchanged). Composer process ended with empty stdout (no final summary); diff + tests reviewed by me.
