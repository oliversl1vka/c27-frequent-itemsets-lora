# D011-20 — Profile the oversize record before raising any wall

Status: ADOPTED (Research ruling under Oliver's autonomy order, 2026-10-27 10:31 CET). It stays provisional until the Sonnet/Opus consensus (PENDING_QUOTA until 11/19).

Context: in G2v5 run 4 (FAIL), the single oversized H record (id12 b119fbb6c9e9) hit the 4 h phase-2 wall, giving
STOP_hold_open_unread=1. Peak RSS was ~67 GiB, so memory was not the issue. Pandas reads ~1.5 GiB of CSV in minutes, so a 4 h stall means a
pathological hotspot, not just size.

Ruling:
1. Do not raise the wall blindly. Profile the reader on b119fbb6c9e9 alone on the Hub under a hard 20 min timeout
   (py-spy if available or installable in the user venv, otherwise faulthandler.dump_traceback_later every 60 s).
2. Name the cause C27-G2-14. Fix only that hotspot, built with Composer 2.5 (timeout 1800), with an equivalence test
   (byte-identical keys, old path vs fixed path, on the existing oracle tables plus a 50 MB synthetic table) and a timing test.
3. Re-run that single record standalone. If it finishes in under ~60 min, launch full run 5 with the same frozen split and
   the oversize phase wall unchanged at 4 h.
Monotone strictness (D011-12) is kept: no key, filter or STOP logic is relaxed.

## D011-20a (amendment, Research ruling at 12:11 CET, logged at 12:11:59 CET)
The 60 min gate in step 3 is replaced. The test is clearing the unchanged 4 h oversize wall with margin.
If the standalone re-run of b119fbb6c9e9 (started at 11:49:38 CET) completes in ≤ 2.5 h with no errors, launch full run 5
(frozen split, oversize wall unchanged at 4 h). If it has not finished by 14:19:38 CET, stop it (our own process only) and report.
