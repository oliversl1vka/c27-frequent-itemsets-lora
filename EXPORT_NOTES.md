# Export notes

This repository is a curated, public export of the private C27 campaign repository (`c27-lab-oliver/c27`), taken
from commit `6c01d7957d978366f53289efe4d6e24ae08f0b30` (branch `research/day0`, 23 Nov 2026) with `git archive`.
It starts with fresh history. The campaign repository is unchanged; its history, including the commit that
timestamps the TEST pre-registration (D011-90), stays there.

## Included (verbatim from the source commit unless listed under Redactions)

- `src/`, `tests/`, `spec/`, `plan/`, `design/`, `manifests/`, `decisions/` (all 111 records)
- `hub/`, except `hub/hubctl.py` and `hub/ctl_hub_status_check.yml` (GPU-host control tooling with account details)
- `docs/`: the three results reports (`C27_final_results_2026-11-09.md`, `C27_final_results_2026-11-22.md`,
  `C27_TEST_results_2026-11-23.md`)
- `audit/d050/sapa/`: `D63_P1_DRYRUN.json`, `D63_R0_SCORES.json`, `dev_dryrun.py`
- `audit/d050/trace/`: every `*_SCORES.json`, every `*_summary.json`, the `*_score.py` scorers, `d68_ft_eval.sh` and the
  E4 seed-2 trainer diff
- `audit/d090/`: TEST evaluation scripts, `DIFFS.md`, `model_hashes.txt`, `test_scores/` and
  `sealed/TEST_OUTPUTS_MANIFEST.json` (hashes, counts and numeric run summaries only)
- `audit/d095/`: per-case DEV vectors, their checker and output, software lock files

Added for this export: `README.md`, `LICENSE`, `EXPORT_NOTES.md`, `tools/recompute_test_primary.py`.

## Left out

- `article/`: paper sources, drafts, reviews and citation copies (kept private until publication)
- `RUNLOG.md`, `ops/`, `evidence/`, `prompts/`, `pilot_results/`, `tooling/`, `tools/make_vault_pins.py`, `vault-mirror/`, `vault-staging/`:
  operational logs and GPU-host and vault tooling
- `audit/` folders other than those listed above (AI review consultations, G2 run logs, decision-model calls, hunts)
- `data/`: candidate lists, acquisition batches and third-party licence-page snapshots
- `audit/d090/sealed/test_outputs.vault.age` (encrypted TEST outputs; readable only with the vault key)
- `docs/` files other than the results reports (internal workflow notes and prompts)

## Redactions (personal identifiers only; no content change)

| File | Original | Replaced by |
|---|---|---|
| `docs/C27_TEST_results_2026-11-23.md` (item 9) | another user's GPU-host login | `[other user]` |
| `decisions/2026-11-13_ADDENDUM_D011-83_E4_s2_TRAINING_FAILED.md` | the author's GPU-host login and domain in a cgroup path | `[hub-user]` |
| `decisions/2026-11-04_D011-50_post_marker_h1render_train.md` | the author's GPU-host login (file owner) | `[hub-user]` |

These three files therefore differ from the originals by these strings only. No other file was edited.

## Checks run before publishing

- Secret scan (API keys, tokens, private keys, `.env` files): none found. The `github_pat_` strings in the code are
  redaction patterns, not tokens.
- Personal identifiers (GPU-host logins, university e-mail domain, internal host names, local home paths): none left
  after the three redactions.
- TEST material: no TEST case, gold answer or model output; only hashes, aggregates and per-case 0/1 scores keyed by
  hashes. `manifests/split_families.json` lists families and forced TRAIN assignments only; the split salt is not here.
- `python3 audit/d095/check_dev_case_vectors.py --quick`: 124 means, 53 contrasts, 0 mismatches.
- `python3 tools/recompute_test_primary.py`: 0 mismatches (estimates and p exact; intervals within 0.003, unstratified).

## Tests

All tests from the campaign repository are kept, including those that cannot pass outside it, so that nothing is
hidden. With `pytest`, `pandas` and `pyarrow` installed (Python 3.13, no GPU), run on 25 Nov 2026:

| Tree | Passed | Failed | Errors |
|---|---|---|---|
| Campaign repository (`6c01d79`) | 846 | 24 | 4 |
| This export | 779 | 39 | 26 |

- **Failing in both trees (environment-bound):** tests that read hard-coded GPU-host paths, a virtual environment on
  the research box, or a historical commit that a fresh clone does not contain
  (`tests/g2/test_g217_*`, `test_g226_*`, `test_g227_prescan.py`, parts of `test_chain_d011_31.py`,
  `tests/h1render/test_d011_36_*`, `test_d011_41_consumers.py`, `test_g3_check.py`, `tests/pcad_h1/test_guards.py`,
  two tests in `tests/sapa/test_primary_analysis.py` and one in `tests/train/test_train_real.py`).
- **Failing only in this export:** tests of tooling that is left out (vault workflow staging, the D048 parity sweep,
  DEV assembly and review scripts in `audit/d050/`, the contamination-probe runner):
  `tests/g2/test_d045_replant.py`, `test_d048_parity.py`, `test_d043_workflow_pins.py`, `test_g2g3_train_hashes.py`,
  one test in `test_chain_d011_31.py`, `tests/h1render/test_d50_*.py`, `tests/d065/test_contam_probe.py`.

The statistics that the paper reports do not depend on any failing test; they are checked by
`audit/d095/check_dev_case_vectors.py` and `tools/recompute_test_primary.py` (see above).
