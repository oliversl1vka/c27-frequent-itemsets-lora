# Addendum: D011-84 E8_s1 result (B*=32768, DEV draw 0, 193/193)

Recorded 2026-11-16 ~05:50 CET from Hub `~/c27_ops/d84/D84_SCORES.json` (sha256 `da474c1711f37b059be1e6ec456ca18eec1d1d2ff4bb35caf3d1d02de0d80e2b`, 15805 bytes), copied unchanged to `audit/d050/trace/D84_SCORES.json`. Eval summary copied to `audit/d050/trace/E8_s1_B32768_summary.json` (sha256 `50f63328f75db4ed754bfc1b2355fbd1f18a56b567ffba20358da2c75b376102`). This does not rewrite the D011-84 launch package. Official scoring is the reviewed tests in `d84_score.py`; two-sided case-sampling 95% and 90% CIs below are taken from the same SAP-A contrast objects (already stored in D84_SCORES) and are reported descriptively. The D011-83 E4_s2 failed rundir and its 17:21 CET step-884 checkpoint were not used, resumed, or modified.

This is an **exploratory post-plan A/B**, not a star arm and not R* selection. It is **outcome-aware** (chosen after E4_s1 beat E6_s1 and E7 vs E4 was equivalent, and after E4_s2 failed). One training seed (seed 1). The registered contrast is 6 epochs vs 4 epochs, plus the schedule that follows (warmup 42 vs E4's 28; LR decay scales with total_steps; epochs 5–6 are seed+epoch shuffles), at a fixed 16k mix — not a pure-epoch or pure-steps knob, and not a data-size contrast. E8 vs E7 is not step-matched (1387 vs 928) and still carries the D011-80 pool/slot confounds; do not call a residual a pure n effect. CIs cover case sampling only. No TEST. DEV 193 × draw 0 is reused with no multiplicity adjustment. E4_s2 produced no scores and is not in this file.

## Run

- Run: `E8_s1_20261115_092200`. Launch pin co2 `a227f38d5584819ea7e6a0e157943988b82b9cd5`, orch pid 641829, trainer pid 641992, GPU2 only. Frozen E6 16k/20% mix sha `24db6264…`, pool sha `7fd19850…`, parent sha `35117a0d…`, `--max_len 24576`, lr 2e-4, **6 epochs**, seed 1, LoRA r=32. `hub/train_real.py` sha `1d2dd42b…`.
- Schedule 09:23:21 CET 15 Nov: 6 epochs, **1387** total steps, warmup 42 (warmup_frac 0.03 in run_spec; `effective_batch_tokens` 64000). Train ended ok 05:10:47 CET 16 Nov, 1387/1387 steps, final loss ≈0.000565, adapter present (346,294,736 bytes). Wall ≈19 h 47 min from the schedule (71246 s, ≈51.37 s/step). Observed 1387 matches the scheduled total; the step count was recorded, not asserted.
- Eval draw 0: n_expected=193, n_missing=0, n_ok=193, n_errors=0, wall 990.77 s.
- Orch `ALL done D011-84 E8_s1 complete` at 05:32:44 CET. At the 05:49:39 CET check, no d84/E8/d68/train_real process remained and pids 641829 and 641992 were gone. GPU2 was 0 MiB, 0% util. Foreign ollama on GPU0 (pid 564524, 927 MiB, 0%) was not touched. GPU1 was idle. The E4_s2 rundir `E4_s2_20261113_043928` and its 17:21 CET checkpoint (346,294,736 bytes) were still present and untouched. Nothing has been launched since.
- A stale `~/c27_runs/train_slot.lock` remained from trainer pid 641992 (payload `{"arm": "E8", "pid": 641992, "seed": 1}`, mtime 09:22 CET 15 Nov), and stale empty `orchestrate.lock` files remained under `~/c27_ops/d80`, `d81`, `d82`, and `d84`. The trainer and orch close the flock fd on exit but do not unlink the path. Clearance is recorded in RUNLOG after this addendum is FF-pushed, and only after a repeat check that those pids are still gone, no C27 job is on GPU2, and flock `LOCK_EX|LOCK_NB` succeeds.
- Comparators: E4_s1 `E4_s1_20261112_143748`, E7_s1 `E7_s1_20261111_104432`, E7_s2 `E7_s2_20261112_004127`, E6_s1 `E6_s1_20261110_202755`, E6_s2 `E6_s2_20261111_033917`, base `d50_20261104_174758`. B*=32768, draw 0, 193 DEV, no TEST.

## Exact means (163, 168, 166, 168, 152, 158, 124 exact of 193; pooled values are case-level means)

- E8_s1: 0.844559585492228 (163/193)
- E4_s1: 0.8704663212435233 (168/193)
- E7_s1: 0.8601036269430051 (166/193)
- E7_s2: 0.8704663212435233 (168/193)
- E6_s1: 0.7875647668393783 (152/193)
- E6_s2: 0.8186528497409327 (158/193)
- base: 0.6424870466321243 (124/193)
- E7_pooled: 0.8652849740932642 (case-level mean of s1 and s2; equal to 167/193)
- E6_pooled: 0.8031088082901554 (case-level mean of s1 and s2; equal to 155/193)

## Contrasts (SAP-A `contrast`, case-bootstrap CIs)

- **Primary (6 epochs vs 4 epochs, plus the schedule that follows, at the frozen 16k mix; seed-matched):** E8_s1 − E4_s1 = −0.025906735751295335. 95% CI [−0.06217616580310881, +0.0051813471502590676]. p=0.95450045499545 (one-sided “greater”; this p is not a useful summary when the point estimate is negative). 90% CI [−0.05699481865284974, 0.0]. Discordant: E8-only 4, E4-only 9. n=193. Not equivalent at SESOI. E8 did not beat E4_s1. The one-sided primary cannot, by itself, establish a drop.
- **Descriptive, reported alongside the primary (pre-declared overfit / plateau / inconclusive read):** E8_s1 − E4_s1 two-sided = −0.025906735751295335. 95% CI [−0.06217616580310881, +0.0051813471502590676]. p=0.26724732752672475 (two-sided). 90% CI [−0.05699481865284974, 0.0]. Not equivalent at SESOI. The 95% CI is **not** entirely below 0, so this is **not** a declared overfit (or other harm from further repetition) under the pre-declared rule. It is also not a SESOI plateau. A two-sided result that is neither significant nor equivalent nor entirely below 0 is **inconclusive**: no overfit or plateau claim on the official n=193 contrast.
- **Additional:** E8_s1 − E6_s1 = +0.05699481865284974. 95% CI [+0.010362694300518135, +0.10362694300518134]. p=0.02183978160218398 (one-sided “greater”). Discordant: 18 / 7. This is the same mix at epochs 2→6 and is not the incremental primary. Not equivalent at SESOI.
- **Additional:** E8_s1 − E6_pooled = +0.04145077720207254. 95% CI [0.0, +0.08290155440414508]. p=0.037769622303776965 (one-sided “greater”). Discordant: 21 / 12. Descriptive of E8 versus the two-seed E6 mean. Not a confirmation interval.
- **Additional, two-sided, not step-matched, still pool/slot-confounded:** E8_s1 − E7_s1 = −0.015544041450777202. 95% CI [−0.05181347150259067, +0.02072538860103627]. p=0.5779642203577964. 90% CI inside ±SESOI (equivalent at SESOI). Discordant: 5 / 8. Observed steps 1387 vs 928.
- **Additional, two-sided, not step-matched, still pool/slot-confounded:** E8_s1 − E7_s2 = −0.025906735751295335. 95% CI [−0.06735751295336788, +0.015544041450777202]. p=0.3323966760332397. Not equivalent at SESOI. Discordant: 6 / 11.
- **Additional, two-sided, not step-matched, still pool/slot-confounded:** E8_s1 − E7_pooled = −0.02072538860103627. 95% CI [−0.054404145077720206, +0.010362694300518135]. p=0.3049969500304997. 90% CI inside ±SESOI (equivalent at SESOI). Discordant: 10 / 12.
- **Additional / non-confirmatory:** E8_s1 − base = +0.20207253886010362. 95% CI [+0.13471502590673576, +0.2694300518134715]. p=9.99990000099999e-06 (one-sided “greater”). Discordant: 51 / 12. A positive result here was expected given that E4_s1 already beat base on this draw; do not claim a new “beats base” finding from this contrast alone.
- **D065 sensitivity** (27 excluded, n=166): E8_s1 − E4_s1 (one-sided greater) −0.03614457831325301, 95% CI [−0.06626506024096386, −0.006024096385542169], p=0.996470035299647. The two-sided companion on this slice has the same CI, two-sided p=0.07043929560704393, and is not equivalent at SESOI. That 95% CI lies entirely below 0, which on the official n=193 two-sided contrast would have been the pre-declared “drop consistent with overfit” read; it is reported here as a **sensitivity-only** observation, not a change to the official n=193 inconclusive reading, and the two-sided p on this slice is not <0.05. E8_s1 − E6_s1 +0.05421686746987952, 95% CI [0.0, +0.10843373493975904], p=0.03944960550394496. E8_s1 − E6_pooled +0.04216867469879518, 95% CI [−0.0030120481927710845, +0.08734939759036145], p=0.05240947590524095. E8 vs E7_s1 and vs E7_pooled are equivalent at SESOI on this slice; vs E7_s2 is not. E8_s1 − base +0.23493975903614459, 95% CI [+0.16265060240963855, +0.3072289156626506].

## Plain reading

On the registered primary, six epochs on the frozen 16k mix scored five fewer exact cases than four epochs (163 vs 168 of 193): −2.6 percentage points, 95% CI about −6.2 to +0.5 pp. E8 did not beat E4_s1. The pre-declared two-sided companion uses the same CI; because that interval is not entirely below 0, is not inside ±SESOI on the 90% CI, and is not two-sided significant (p=0.27), the official n=193 read is **inconclusive**. It does not show that extra training still helps, and it is not a declared overfit or a plateau. Training past about four epochs on this mix is not buying a clear further gain on this DEV draw.

E8 is still clearly above E6 seed 1 (+5.7 pp, 95% CI about +1.0 to +10.4 pp) and above base (+20.2 pp, 163 vs 124 of 193), as expected given that E4 already was. The E8 vs E7 contrasts are not step-matched and still carry pool/slot confounds; on n=193, E8 vs E7_s1 and vs E7_pooled are equivalent at SESOI, while E8 vs E7_s2 is not. None of those reopens E7-vs-E4 as a pure n effect.

On D065 (n=166) the two-sided E8−E4 95% CI lies entirely below 0 (about −6.6 to −0.6 pp), with two-sided p=0.070. That is disclosed as a sensitivity slice only; it does not override the official n=193 inconclusive reading.

This remains an **outcome-aware** one-seed result on the reused DEV 193 × draw 0 only, with no multiplicity adjustment. CIs cover case sampling only. One seed does not estimate a seed-variance component. Nothing here authorizes TEST or informal R* selection. E4_s2 is not scored here. Oliver’s 17:09 CET 15 Nov instruction to rerun E4 seed 2 from scratch, noting the crash, is a separate package (D011-85) and is not launched in this record commit.
