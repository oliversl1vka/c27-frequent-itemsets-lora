# C27: LoRA fine-tuning of Qwen3.5-9B for exact frequent-itemset extraction

Code, specifications, decision records and score files of the C27 study:

> Oliver Slivka. *Leakage-Controlled LoRA Fine-Tuning of a 9B Reasoning Model for Exact Frequent-Itemset
> Extraction from Small Real Tables.* Faculty of Informatics and Statistics, Prague University of Economics and
> Business (VŠE). Manuscript in preparation, 2026.

The study asks whether LoRA fine-tuning enables Qwen3.5-9B to extract frequent itemsets from small real tables
exactly, that is, to return every itemset of size 1 to 3 with an absolute support of at least 3, together with its
correct support. The fine-tuned model is compared with the same untuned model at a fixed thinking budget of 32,768
tokens. Training recipes were developed on 193 development (DEV) cases. The selected recipe, E4, was evaluated once
on 735 held-out TEST cases under a pre-registered decision rule (`decisions/2026-11-22_D011-90_TEST_preregistration.md`).

| | base (untuned) | E4 seed 1 | E4 seed 2 | E4 pooled |
|---|---|---|---|---|
| TEST exact-all (n = 735) | 0.648 | 0.827 | 0.842 | 0.835 |

Confirmatory contrast, E4 pooled − base: +0.187 (95% CI 0.156 to 0.220; one-sided sign-flip p ≤ 1.0×10⁻⁵).
The paper reports the full DEV campaign, the confounds and the limitations.

## Repository layout

| Path | Contents |
|---|---|
| `src/c27/` | Case generator, three independent miners (gold answers), answer parser, `trace_v1` trace builder and verifier |
| `src/sampler/` | Family units and the case sampler (at most one case per family) |
| `src/sapa/` | Registered analysis: exact-all, sign-flip test, stratified case bootstrap, Holm, equivalence; `plateau_bstar.py` (thinking-budget rule) |
| `src/pstack/` | Base-model evaluation (prompting, thinking budget, vLLM client) |
| `src/acq/`, `src/fam_analysis/`, `src/g2/`, `src/h1render/`, `src/wave2/`, `src/c26/`, ... | Data acquisition, family building, leakage gate (G2), rendering, licence handling and C26 exclusion tooling |
| `hub/` | Training (`train_real.py`) and serving scripts as run on the GPU host |
| `tests/` | Test suite (see *Tests* below) |
| `spec/` | Task specification (`TASK_SPEC_G1a_v1.md`) and family-build specification |
| `plan/` | Campaign plan (`PLAN_FINAL_v4.md`) |
| `design/` | Design briefs for the leakage gate |
| `decisions/` | All 111 decision records, including the TEST pre-registration D011-90 |
| `manifests/` | Frozen family split (`split_families.json`), TEST sample summary (aggregates only), acquisition and licence manifests |
| `audit/d050/` | DEV score files (`trace/D*_SCORES.json`), per-run generation summaries, scoring scripts |
| `audit/d090/` | TEST evaluation scripts, the released TEST scores (`test_scores/TEST_SCORES.json`, per-case 0/1 keyed by hashes) and run record |
| `audit/d095/` | Per-case DEV score vectors with strata, their checker, and the software lock files of the training and serving environments |
| `docs/` | Plain-language results reports (DEV, 9 and 22 Nov 2026; TEST, 23 Nov 2026) |
| `tools/recompute_test_primary.py` | Recomputes the TEST results from the per-case scores |

## Reproducing the reported numbers

No GPU, model or data download is needed to recompute the statistics.

```bash
python3 audit/d095/check_dev_case_vectors.py          # every DEV arm mean and contrast vs the score files
python3 tools/recompute_test_primary.py              # TEST exact-all and contrasts vs TEST_SCORES.json
```

Both scripts use the registered analysis code in `src/sapa/primary_analysis.py` and report 0 mismatches when
everything agrees (the DEV checker without `--quick` also reruns every bootstrap; it takes several minutes). The TEST file carries no per-case strata, so its intervals are recomputed without stratification
and match the stored stratified intervals to about ±0.003. Estimates and p-values match exactly.

Rerunning training or inference needs the pinned base model (Qwen3.5-9B), the rendered cases and a GPU. Software
versions are in `audit/d095/requirements-train.lock.txt` (Python 3.12.6, torch 2.11.0, transformers 5.20.2,
peft 0.21.2) and `audit/d095/requirements-serve.lock.txt` (vLLM 0.32.0). vLLM serving is not batch-invariant, so a
rerun is not expected to be bit-identical.

## What is not in this repository

- **Rendered training and development cases, trained adapters and raw model outputs.** They are large and will be
  released separately on publication.
- **TEST cases.** They are stored only encrypted, in a separate vault repository, and will be released on publication.
  This repository contains the aggregate and per-case TEST scores only.
- **Raw source data** (DSLD, FDC, OpenML, UCI). Download it from the publishers; the manifests record URLs, dates
  and hashes.
- **The paper source, the campaign run log and operational tooling** (GPU-host control, vault workflow staging,
  AI consultation transcripts).

## Tests

```bash
pip install pytest pandas pyarrow
python3 -m pytest tests
```

Some tests check campaign infrastructure that is not part of this repository (vault workflow staging, GPU-host
paths, historical commits). They fail or are skipped here; see `EXPORT_NOTES.md` for the list.

## Provenance

This repository is a curated export of the private campaign repository at commit `6c01d79` (branch `research/day0`,
23 Nov 2026). The campaign repository's history, including the commit that timestamps the TEST pre-registration,
stays unchanged there. `EXPORT_NOTES.md` lists what was included, what was left out, and the three redactions of
personal identifiers.

Most of the code in this repository was generated by AI tools (Claude models through Claude Code) under the
author's direction, as disclosed in the paper's AI-use statement.

## Licence

Code: MIT (`LICENSE`). Documentation, decision records, manifests and score files: Creative Commons Attribution 4.0
International (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). The source databases keep their own licences
(CC0-1.0 for DSLD and FDC; per-publisher licences for the open tables, recorded in `manifests/`).
