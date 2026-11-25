# TASK_SPEC — G1a-data v1 (parser and normaliser freeze; task and render spec)

Status: **frozen 2026-10-25 by Research under Oliver's 2026-10-25 standing order** ("dont ask me just start the research end2en"; plan Δ19). Oliver may veto within 24 h (§8). Plan refs: PLAN_FINAL_v4 §2 "Task specification", §3.3, §3.5.

Scope of this freeze: everything that **families depend on** (parser, normaliser, leakage-key inputs) plus the task/render rules already used by `c27gen`. **Not yet frozen here** (tracked as G1a-eval, needed before DEV scoring, not before families): the sha-pinned D-17 pass-criteria scripts and the R-scratch-compact trace format (frozen at G1).

## 1. Pinned code
| File | Version string | sha256 |
|---|---|---|
| `src/c27/parse.py` | `c27-parse-g1a-1` | 93f16cd7ecbe83209cf9bd9f66b1ba2711445f823d0ec8265e1755fbc8d97100 |
| `src/c27/miners.py` | (gold miners, 3 independent) | e6f1ca9177eda58fc149b98d9929615c005e130980f008caa95ffe340f066767 |
| `src/c27/gen.py` | `c27gen-draft-0` (renderer + synthetic generator) | 6d2ccb0a3eaeee9a0194242d1091b0c0476bb717b323ad8227077a157bcd4eff |

Parser logic is byte-identical to `c27-parse-draft-0` (only header, version string and the resolved-questions list changed), so `manifests/parse_diagnostics_draft0.json` remains valid for it.

## 2. Task
- Find every itemset of size 1..3 with support ≥ 3 in a 5–15-row table. **Never** single-row tables or support 1. (C26 mistake carried forward: one-row/support-1 tables gave degenerate gold; preventive check = `gen.conforms` / sampler row-range and minsup assertions.)
- Surfaces: attribute (item = `column=value`) and transaction (item = one top-level ingredient).
- Gold = agreement of the three miners in `miners.py` on the parsed rendered table, plus render→parse→re-mine round trip equality. Any disagreement rejects the case.
- Gold size bins: zero (declared 5 %), 1–10, 11–30, 31–60; >60 rejected.
- Output: compact JSON `{"itemsets":[{"items":[...],"support":n},...]}`, itemsets sorted by (size, items) (P4 may overturn before G1).

## 3. Rendering
- Attribute: header `row | c1 | c2 …`, rows `R01 | v1 | v2 …`; a missing cell renders empty and yields no item.
- Transaction: `R01: item; item; …`.
- Escaping: `\` → `\\`, `|` → `\|`, `;` → `\;`, newline → `\n`. `=`, commas and quotes are not separators in either surface and are left as is (parse splits only on `|`/`;` and the first `: `; the item is `column=value` assembled after the split, so `=` in a value is safe).
- NFC everywhere; 64-character maximum per item (longer items are dropped and counted, never truncated).
- Missing values `""`, `"?"`, `"N/A"`, `"NA"`, `"null"` (case-insensitive; parser also treats `none`, `-`) produce no item.
- Numeric columns (open tables) with > 20 distinct values: 4 equal-frequency bins, edges from the **full source table**, rounded to 3 significant digits, right-open `[a,b)`, last bin closed `[a,b]`; label `col=[a,b)`. Constant columns dropped on the full table.
- Transaction rows capped at the first 20 items in label order; cap recorded per row.

## 4. Parser / normaliser (resolutions of the draft's open questions)
1. DSLD items = all top-level Supplement Facts `ingredientRows` (not `nestedRows`), in `order`; **"Other ingredients" never read**; no category-based drops (plan wording; no corpus tuning).
2. DSLD item text = row `name` (`mode="name"`). `mode="group"` (DSLD ingredient groups) is diagnostics only. Rationale: keeps items faithful to the label; formula near-dups (Jaccard ≥ 0.8) catch form variants for leakage, and over-merging remains the safe direction there.
3. FDC qualifiers (organic, enriched, natural…) kept.
4. Items > 64 chars dropped and counted.
5. FDC "X and Y" in one top-level token not split.
6. FDC allergen / may-contain / facility tails cut using the frozen `_ALLERGEN_TAIL` list.
- Synonym map: **none** beyond these rules. No synonym or normaliser rule may be tuned on corpus strings after `assign-split` exists (§3.5).

## 5. Leakage-key inputs (from §3.3, unchanged)
- DSLD/FDC attribute rows: product identity (DSLD id, fdc_id, GTIN-14 digits).
- Transaction rows with ≥ 3 items: exact normalised ingredient set, on **both** the capped and full row. Rows with ≤ 2 items are vocabulary (reported, not leakage).
- Open tables: full canonical row.
- Zero leakage is a hard stop (G2).

## 6. Generation constants (pinned for P-stack and later)
- Sampling: temperature 0.6, top-p 0.95, top-k 20, presence 0, repetition 1.0; bf16.
- Rungs: 8,192; 16,384; 32,768; 65,536; 131,072; 221,184.
- Thinking count starts at the first token after `<think>` (id 248068).
- Closer string `"\n</think>\n\n"` = token ids **[198, 248069, 271]** (Qwen3.5-9B tokenizer, revision c202236235762e1c871ad0ccb60c8ee5ba337b9a).
