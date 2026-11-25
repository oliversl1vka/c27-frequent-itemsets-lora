# D011-19 (DRAFT, 2026-10-27 05:03 CET) — options if the streaming reader (D011-18) does not converge

Status: ADOPTED 05:35 CET by the research executor under the owner's 05:02 instruction (streaming did not converge after round 16). Consult PENDING_QUOTA; this is PROVISIONAL until Sonnet/Opus consensus.
stays fail-closed and exact, log it, proceed. Frozen split unchanged. Consult (Sonnet/Opus 5.5 high) PENDING_QUOTA until 11/19/2026.

## Evidence (streaming, rounds 12-15, all Composer 2.5 via cursor-agent, each ended at its wall: rc=124, one rc=1 resource_exhausted)
- Sink oracle (exact keys vs whole-table, 2000 trials, 79.2% prep-positive): 0 mismatches.
- Sink performance: sqlite version ~450 us/row and ~2.6 KB/row temp disk (0.5M/1M rows); external-sort rewrite unfinished, memory test crashes.
- Dtype emulation: either 566 mismatches (round 13) or fails closed on every class set (rounds 14-15, empty whitelist).
- Named causes: C27-G2-12 (monolithic round stalled), C27-G2-13 (sqlite sink too slow for the 2700 s per-record wall).

## Problem being solved
Run 3 FAIL had one cause only: STOP_hold_open_unread = 1, from one HOLD record (h12 b119fbb6c9e9; a zip of 152 MiB, 2217 MiB uncompressed,
largest member 1537 MiB) that hit the 2700 s per-record wall. Every other record was read.

## Option (i) — dedicated single-purpose streaming key path for oversized zip members only
In-memory reader for everything else; only members over a threshold go through a minimal chunked path. Still has to reproduce pandas
whole-file dtype inference and prep_table exactly (the two parts that have not converged), so proving it exact is a large job.

## Option (ii) — run the oversized record(s) alone with a higher cap (CHOSEN if round 16 does not converge)
Same proven whole-table reader and identical key, filter, STOP and verdict code. Records whose zip has a member over 1 GiB (central-directory
metadata only) are deferred to a second phase that runs strictly one at a time after the 64-worker phase has finished, with a 4 h
per-record wall and RLIMIT_AS 256 GiB (Hub: 984 GB RAM, ~953 GB available, idle apart from vLLM production). If that record still times
out or OOMs, the same STOP is raised (fail closed). It is exact by construction because the reader code is unchanged.
Only a resource limit changes, for one record class; no leakage guard changes.

## Option (iii) — Hub-only targeted reread of only the failing record, merged into the run-3 result
Rejected: it would splice results from two runs, which breaks the single-run nonce/filter-sha binding.

## Decision
Round 16b (sink crash fix) ended rc=124 unfinished -> streaming has not converged. Adopt option (ii), the simplest option that is exact (reader code unchanged) and fail-closed (timeout or OOM in phase 2 = same STOP). Implemented in 4a3bd88 (Composer 2.5 rounds 16o/16o2/16o3). It also adds the C27-G2-11 guard: alarm flag and VmPeak >= 90% of RLIMIT_AS -> timeout or oom outcome, MemoryError and TimeoutError re-raised by det5/verify4 handlers, maxtasksperchild=1. Streaming work is parked on local branch wip/stream_r16 (plus a stash) and is not deployed. Frozen split unchanged.
