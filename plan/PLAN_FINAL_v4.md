# C27 campaign plan — PLAN_FINAL_v4 (v3 + Oliver's decisions of 22–23 Oct 2026; v4.2 name/probe/GPU update 25 Oct)

**Status: plan only.** Nothing has been trained, run, downloaded or materialised. No repository has been created and no paid API call has been made. Nothing starts until Oliver approves this plan at G0, and the pre-G0 probe needs his explicit go. v4 was produced from PLAN_FINAL_v3 by the lead agent. No new council round was run. Every figure below is either taken from v3 or derived from v3 figures with the arithmetic shown, or it is marked **[assumption]**.

## v4.2 changelog (2026-10-25, Research, under Oliver's standing order of 2026-10-25 00:05 "dont ask me just start the research end2en"; disclosed plan changes)
| # | Change | Why | Where |
|---|---|---|---|
| Δ15 | **Real names.** The agent org is **`c27-lab-oliver`** (repos `c27`, `c27-evalB`, `c27-ops`, `c27-review`). `c27-ctl` and `c27-vault` live in a **second Free org, `c27-ctl-oliver`** (Oliver sole member; no GitHub Apps; Actions restricted to GitHub-owned actions; default workflow permissions read-only), **not** under the personal account `oliversl1vka`. The machine account is **`c27-bot-oliver`**. Read `c27-lab-oliver/` for every `c27-lab/` or `oliversl1vka/c27*` agent-repo reference, and `c27-ctl-oliver/` for `oliversl1vka/c27-ctl` and `oliversl1vka/c27-vault`. Consequences: (i) ctl and vault Actions minutes come from **c27-ctl-oliver's own Free-org pool** (2,000 min/month), not Oliver's personal pool, so D-35 (other private repos' workflows) no longer competes with the vault reserve; the §11.1 budget table is unchanged as an upper bound. (ii) `PIN_WRITE_TOKEN` and `CTL_DISPATCH_TOKEN` have resource owner `c27-ctl-oliver`; `C26_READ_TOKEN` stays resource owner `oliversl1vka`. (iii) The vault actor guard (`github.actor == 'oliversl1vka'`) is unchanged. | The orgs were created this way in Phase 2 (24 Oct); the plan text lagged | §7.1, §7.2, §11.1, probe/PHASE2_STEPS_v2.md |
| Δ16 | **Known gap: Cursor agent secrets are account-wide.** Cursor only offers "All repositories" scope for personal Cloud Agent runtime secrets, so every cloud agent can read all 12 `GH_AGENT_TOKEN_*`. The real control is GitHub-side: each token reaches only its own repos (e.g. `GH_AGENT_TOKEN_EVALB` cannot reach `c27`). Residual risk: an agent of role X could use role Y's token. Mitigations: per-role SSH commit signatures checked by `verify-and-enqueue` (§7.1); prompts name only the role's own secret; the probe-9d separation test; org token-activity audit at each gate. New threat **T55**. `HF_TOKEN_RW` therefore stays **out of** agent context (HF writes via Hub jobs only), as §7.2 already requires when secrets cannot be scoped per agent. | Cursor dashboard (24 Oct) | §7.2, §12 |
| Δ17 | **Probe 9c result (2026-10-25 00:07).** `CTL_DISPATCH_TOKEN`: ctl repo 200, workflows 200, dispatch `probe-noop` 204, ctl contents 403; vault repo/workflows/dispatch 404; `c27` 404 → **PASS (D-34)**. `GH_OPS_TOKEN` (login `c27-bot-oliver`): **reaches `c27` (repo 200, contents 200) and gets 404 on `c27-ops`** → **FAIL: wrong repository selected**. It must be regenerated with `c27-ops` only (Contents RW, Issues RW). Until then the Hub supervisor has no working ops credential and the token's c27 read access is unused. | Probe output (status codes only) | §7.2, PHASE2 step 6d/9c |
| Δ18 | **GPU state changed (2026-10-25 00:08).** The foreign Ollama hold of 23–27 GB per card (Δ14) is gone: GPU0 537 MiB used (foreign process 526 MiB), GPU1 929 MiB (foreign Ollama 916 MiB), GPU2 5 MiB. Two cards are effectively whole, so the GPU lanes reopen under the VŠE rule (one fine-tune at a time, 2 GPUs for C27): **GPU2 `GPU-25d67594…` = inference (GPU-B)**, **GPU0 `GPU-bb14ea93…` = train slot (GPU-A)**. GPU1 is not used (Ollama resident). Every GPU job re-checks free memory first and refuses if foreign use on its card exceeds 1.5 GB; foreign processes are never touched. | nvidia-smi on the Hub | §4.6, Δ14, PHASE2 step 10 |
| Δ19 | **Human gates under the standing order.** Oliver ordered Research not to ask him. Research therefore takes the gate decisions whose criteria are pre-approved (§8, §14 defaults approved 23 Oct; D-17 pseudo-code) and logs each one in `c27/decisions/` as "decided by Research under Oliver's 2026-10-25 standing order", with rationale and evidence paths. Licence decisions are conservative: anything not clearly on the §3.1 allowed list is excluded. **Not delegated (fail closed):** actions that would need Oliver's own GitHub login to dispatch **vault** workflows (salts, `assign-split`, `ff-merge`, TEST mode, `score-test`), because the vault's trust model is that no token outside Oliver's login can dispatch it (§7.1); these wait for Oliver's click, and every lane that does not depend on them continues. Oliver may veto any logged decision within 24 h (§8). | Oliver, 25 Oct 00:05 | §8, §14 |
| Δ20 | **Evaluator isolation under account-wide Cursor secrets (design; evaluators stay HELD until it is in place).** Finding (25 Oct 01:55): the Cursor Cloud Agents API supports **repository-scoped secret versions** (`PUT /v1/me/secrets/{name}` with `repos:[...]`; an agent receives only versions scoped to its repo or unscoped ones). All 12 `GH_AGENT_TOKEN_*` are currently unscoped (`repos: []`, names/scopes listed, no values read). Research cannot re-scope them: the PUT requires the secret value, which only Oliver holds. **Option A (preferred, Oliver ~10 min):** re-PUT each token with its own repos — `GH_AGENT_TOKEN_EVALB` → `c27-lab-oliver/c27-evalB` only; `GH_AGENT_TOKEN_ORCH` → `c27-ops`; all other role tokens → `c27`. Then an evaluator-B agent (repo `c27-evalB`) receives only `EVALB`, and no `c27` agent receives `EVALB`. Probe 9d is re-run (each role agent lists env var **names** only) before evaluators launch. **Option B (if A is refused):** evaluator B runs in a separate execution context whose token arrives only at launch: a `c27-ctl` `launch-agent` workflow passes `GH_AGENT_TOKEN_EVALB` from a ctl Actions secret into the agent's per-launch `envVars` (session-scoped, deleted with the agent), and the account-wide Cursor copy of `EVALB` is deleted; evaluator A likewise gets `EVALUATOR_A` per launch. Residual risk in both: same-role misuse; mitigations of Δ16 stay. | Cursor API docs (fetched 25 Oct); D005 EV-1 | §7.1, §7.2, §9.1, T55 |
| Δ21 | **P-stack results (D003).** P0 PASS; P3 no interference (1,576 vs 1,581 tok/s at 4,096); **resubmission is not bit-exact** on vLLM 0.32.0 + Qwen3.5-9B with bf16 or fp32 SSM state → **R-2:** every reasoning-budget rung is an independent greedy run from the prompt (no nested continuation). Base HF↔vLLM parity: argmax match 0.9983 over 4,096 tokens, |Δlogprob| mean 0.0035, p99 0.061. Adapter save/merge parity: see D006. | evidence/pstack/ | §4.2, §4.3, §4.7 |
| Δ22 | **Family partition (D004).** Two implementations disagree mainly by coarsening; the leakage partition is their **union** per source group. DSLD/FDC: 12,323 families, one giant of 616,904 records (92.04 %) → TRAIN-only; 53,334 records eval-eligible. Brand rule not loosened. | evidence/families/ | §3.3 |
| Δ23 | **§3.6 P-acq size gate FAILS on source composition (D005 SP-2, D006).** Open stratum: 397 eval-usable families before person-level removal, 307 after it, **306 after person-level + C26 upstream + H1a-L4** (TEST alone needs 400); DSLD: 362 families with ≥5 records (≈480+ needed); FDC 2,522 PASS. Per §3.6 this is a **P-acq escalation to Oliver (D-21)**: options are (i) more open sources under the §3.1 licence list, (ii) re-balancing the 300/300/400 TEST composition, (iii) a narrower brand edge (spec v1, both implementations re-run). Research does not loosen any rule. The giant TRAIN family also needs the §3.3 per-brand cap defined. | evidence/families/pool_*.json, person_level_review_open.json | §3.3, §3.5, §3.6, D-21 |
| Δ24 | ~~**GATE-0 dispatches are not executable by Research.**~~ **Superseded 2026-10-25 02:21:** Oliver's standing order ("do everything yourself, you are logged as me") makes owner-only steps Research's to execute through Oliver's own `gh` on his Mac (scopes gist, read:org, repo, workflow); each is logged "executed by Research under Oliver's standing order" (D007 X-1/X-2, D008). The vault's actor guard still holds (the actor is `oliversl1vka`); the trust-model note in §7.1 ("only Oliver can press Run workflow") now reads "only Oliver's own credentials, used by Research under his standing order". Original text: `assign-split` and the other GATE-0 actions are vault workflows; `CTL_DISPATCH_TOKEN` gets 404 on the vault (probe 9c), as §7.1 intends. They wait for Oliver's own click after H1a; no other credential is used. | D005 G0-1 | §3.4, §7.1, §8 |
| Δ27 | **Escrow key, salts and D-21 resolution (D009).** Research created the escrow `age` keypair on Oliver's Mac under his standing order: age v1.3.2 official binary (sha256 e2020b07…, `gh attestation verify` rc 0); recipient `age1jvzfjvxnwwjcut957pne0ycvrxpt7dxn8va0lhe70su5yuefy4cq7m6jjt` (manifests/escrow_age_recipient.txt, c27-vault escrow/). **The private key exists only at `~/.c27-escrow/age_key.txt` on Oliver's Mac (mode 600, dir 700); Oliver holds the only copy — REMINDER: Oliver must back it up offline (paper or offline USB); losing it makes the salts unrecoverable at G8.** Deviation from §7.2: `SALT_SPLIT`, `SALT_TEST_SAMPLER`, `SALT_STRESS` were generated on Oliver's Mac (openssl, never printed), set with `gh secret set` via pipe, and age-encrypted to the recipient (ciphertext committed to c27-vault 3253254), instead of inside a vault workflow; no human or agent saw them. Vault `assign-split` created (once-only guard, §7.1 actor/ref guard), not dispatched. D-21: power at T = 568 is 0.626 < 0.80 at δ = 6.3 pp → wave-2 (option d) enters the open TEST stratum before any split (amends §3.4(6); the DEV-mirroring objection does not apply because nothing is frozen yet); target n = 834. | D009 | §3.4, §3.6, §7.2 |
| Δ26 | **Salts escrow needs Oliver's age public key; D-21 fallback outcome.** No age recipient exists yet, so `SALT_*` cannot be escrowed per §7.2; GitHub Actions secrets cannot be written from a workflow without a secrets-write token, so salts would be set from Oliver's `gh` by a no-echo pipe and escrowed later by a vault workflow once the age key is pinned. D-21 (D007 D21-3) evaluated in D008. | D007, D008 | §3.4, §3.6, §7.2 |
| Δ25 | **Adapter serving = merged checkpoint only; vLLM runtime LoRA forbidden (D006 AD-2..AD-4).** vLLM 0.32.0 runtime LoRA loads a Qwen3.5 PEFT adapter without error but serves base-model outputs (silent no-op). Every scored trained model is a `merge_and_unload` bf16 checkpoint, and must pass **PC-AD** first (served outputs teacher-forced through HF base+PEFT: argmax ≥0.99, and measurably different from base). Merged path parity: HF base+PEFT vs vLLM-merged argmax 0.9965, \|Δlp\| mean 0.0037 (base band 0.9983 / 0.0035). Cost: one ~18 GB merged checkpoint per scored arm on Hub disk (308 GB free). | evidence/pstack/ | §4.3, §4.4, §6 |

## v4.1 changelog (2026-10-23, Oliver: design-gap option (a))
| # | Change | Why | Where |
|---|---|---|---|
| Δ11 | **The 4 agent repos move to a free GitHub org (`c27-lab`, name tbc).** The repos are `c27`, `c27-evalB`, `c27-ops` and `c27-review`. `c27-ctl` and `c27-vault` stay **private under `oliversl1vka`**, with Oliver as sole collaborator and the Cursor app never installed. In the §7.1 table, read `c27-lab/` instead of `oliversl1vka/` for those 4 rows. Org policy: Actions **disabled for all repositories**; base permission **No permission**; members cannot create repos; classic PATs restricted; fine-grained PATs allowed with **admin approval** and a **45-day max lifetime**. | A fine-grained PAT cannot act on repos where the user is only a collaborator, so `c27-bot` must be an org **member**. | §7.1, §7.2, §9.1 |
| Δ12 | **Tokens.** `c27-bot` is an org member with Write on c27, c27-evalB and c27-ops only. Each role has its own fine-grained PAT, with resource owner = org, selected repos, Contents/PR (orchestrator: ops Contents/Issues + c27 read), no admin or workflows, and expiry 2026-12-07. Evaluator-B's token excludes c27, and evaluator-A's excludes c27-evalB. ctl and the vault reach org repos with **Oliver-owned fine-grained PATs (resource owner = org), one repo per token**: C27_FF_TOKEN, VAULT_DELIVER, REVIEW_PUSH_TOKEN, OPS_WRITE_TOKEN, plus new `CTL_ORG_READ` (Contents read on c27 and c27-evalB, for pinned checkouts). This was chosen over an org GitHub App because the App's long-lived key would hold the union of its permissions. PIN_WRITE_TOKEN, CTL_DISPATCH_TOKEN and C26_READ_TOKEN stay resource owner = oliversl1vka. | Least privilege on Free (GitHub docs re-checked 23 Oct) | §7.2; probe/PHASE2_STEPS_v2.md |
| Δ13 | **Actions minutes.** The org gets its own Free-org allowance (2,000 min/month, billed to the repo owner), but it stays **unused** because Actions are disabled there. The §11 budget (1,630/2,000 personal minutes, for ctl and the vault) is unchanged. | GitHub Actions billing docs | §11 |
| Δ14 | **GPU NO-GO (Phase 1b, 23 Oct 18:04 CEST).** None of the 3 L40S cards is wholly free: a foreign Ollama process holds about 23–27 GB on each. **All GPU lanes are blocked** until VŠE frees two whole cards (proposed: GPU1 = train slot, GPU2 = inference). Non-GPU Phase-2 setup may proceed. | probe/PROBE_PHASE1.md §Phase 1b | §0.14, §4.6, §10 |

## v4 changelog (v3 → v4)

| # | Change | Why | Where |
|---|---|---|---|
| Δ1 | **One fine-tune at a time.** A single *train slot* (GPU-A) has a global mutex enforced in three layers. Inference and evaluation only run on GPU-B and any further GPUs, concurrently with that one fine-tune. When no fine-tune is running, GPU-A also serves inference. R0's 3 seeds, S3, S5 and S6 are trained **sequentially**. | VŠE written OK (22 Oct) with a one-fine-tune limit | §4.6, §5, §9.2 |
| Δ2 | **Schedule re-derived with serialized training.** 2×L40S typical: **≈26.7 d to G7, or ≈26.1 d with the DEV smoke test moved into the G4b wait** (v3 gave ≈26.1 by the same method). ≥4 GPUs: **≈18.8 d** (v3 claimed ≈14–15; replicating v3's own method gives ≈15.6). Tiered serving brings these to ≈21–23 and ≈16–17. R\* ≠ R0 adds **+5.5–6.9 d** on 2 GPUs (v3 said +2–4). | Serial training floor = 7 R0-units × 16 GPU-h ÷ 17 GPU-h/day = 6.6 d | §4.7, §10 |
| Δ3 | **Scope options priced in days**, plus a model-blind auto-switch rule (D-33). | The worst case exceeds 30 d on 2 GPUs | §4.7 |
| Δ4 | **GitHub Free vault.** No environments, required reviewers or branch protection exist on Free private repos. Trust now rests on **an Oliver-pinned sha recorded by an Oliver-only, dispatch-only vault**, not on branch protection. A separate Oliver-only automatic control repo, `c27-ctl`, holds the operational secrets. Actions are **disabled** in every repo agents can write to. | Oliver: no extra GitHub spend | §7 |
| Δ5 | **Actions-minute budget** of ≤2,000 min/month, spending limit $0: 1,630 min planned, 370 min (18.5%) reserve, 240 min hard-reserved for the vault, throttle at 1,300 and freeze at 1,600. | Free plan | §11 |
| Δ6 | **Gate reviewers move from `cursor-agent` inside Actions to read-only Cursor cloud agents** on an immutable review package (pinned sha). Read-only status and independence are enforced by ctl checks (described in §9.1). | Actions minutes | §9.1 |
| Δ7 | **No Cursor dollar cap and no on-demand spend.** The model/effort table is re-tiered: top effort (max/xhigh) only for gates, leakage, statistics and security code. Routine orchestration uses `claude-sonnet-5-5-high`. A per-day cloud-agent run estimate is added (≈290 runs in total). | Oliver: only his paid Cursor subscription | §9.1, §11 |
| Δ8 | **D-29 accepted** (MDE ≈5.6–6.3 pp, reported honestly). **D-18:** Oliver gives ≈3 h each on D2 and D3. **D-19 (GitHub Pro) removed.** **D-28 rewritten** as a throttle order with $0 spend. New D-32 to D-35. | Oliver, 22–23 Oct | §14 |
| Δ9 | **Correction.** v3 §0.12 is right that GitHub *required reviewers* are unavailable on private repos on Free, Pro and Team. Pro (or Education's Pro) would restore **environments, environment secrets, deployment-branch rules, branch protection and CODEOWNERS**, but **not** required reviewers. | GitHub docs (environments page; plans page), re-checked 23 Oct 2026 | §7.1 |
| Δ10 | **Inconsistency in v3 flagged:** the DEV2 cost is 0/0/140 GPU-h in §4.5 but "≈40–110 GPU-h" in §5. A bottom-up count gives 188–236 GPU-h (§4.7). This must be re-priced after P1. | No fabrication | §4.7 |

Everything else in v3 is unchanged. That includes zero leakage and the stop rule, multi-row support-3 training only, one factor per contrast, reasoning rungs 8,192 → 221,184, no GPT/frontier comparison, real data as the primary corpus, and cloud-only execution. v3's §0 (changes from PLAN_v3) is kept below as history; items superseded by v4 are marked **[v4: …]**.

### Decision status at a glance (full table in §14)
- **Decided by Oliver:** VŠE permission with one fine-tune at a time, plus inference allowed concurrently (1); GitHub Free with no extra spend (2/3); no Cursor spend beyond the subscription (3); ≈3 h on each of D2 and D3 (4); D-29 accept (5).
- **Still needs Oliver:**
  - go for the pre-G0 probe;
  - D-4 (ask VŠE for ≥4 GPUs; inference GPUs are what help now);
  - D-32 (whether one training job may span 2 GPUs);
  - dates for G4b, G6 and G7 (D-18 remainder);
  - optionally, whether he has or will claim GitHub Education (D-19′);
  - his Cursor plan tier and included usage (for §11);
  - **"approve defaults"** for every row marked *default* in §14.
- **Default (recommended, pending "approve defaults"):** D-7, D-13, D-15, D-16′, D-17, D-20 to D-27, D-28′, D-30, D-31, D-33 to D-35.

---

## Provenance (v3)

**How this version was produced.**
- Oliver's binding changes of 21 Oct 2026 → PLAN_v3.
- Five independent validators, all `claude-opus-5-5-max` (Claude Opus 5.5, maximum thinking), run with `cursor-agent --mode ask` (read-only) in detached tmux on the box. Lenses: O1 data, licensing and leakage; O2 recipe, model and long context; O3 evaluation, statistics and prereg; O4 execution architecture; O5 red team.
- **Round 1** → PLAN_v4 (O1–O4) → PLAN_v5 (+O5).
- **Round 2 (cross-check):** each validator reviewed PLAN_v5 plus all five round-1 critiques → this document.
- All 10 reviews returned **approve-with-changes**. Every must-fix item from round 2 is applied here (§0, items 25–40). Open dissent and owner decisions are in §13 and §14.
- **Connection failures, disclosed.** O5 round 1 succeeded on attempt 3 (attempts 1 and 2 died with connection stalls). In round 2, O2, O4 and O5 each succeeded on attempt 2. No validator was substituted.

**Critique files:** `council_opus/r1_O*.md`, `council_opus/r2_O*.md`. Tags like [O1-F1] cite round 1; [O3-r2-C2] cites round 2.

**What still holds from earlier versions.** PLAN_FINAL (13 Oct) remains valid wherever this document does not contradict it, specifically:
- the threat model T1–T35 (extended here to T36–T49);
- the mapping of R1–R43 and AD1–AD23;
- the SESOI and the interpretation matrix;
- the evaluator design.

---

## 0. Changes from PLAN_v3, in one list (v3 history; superseded items marked [v4: …])

1. **Gold always follows from the prompt.**
   - Normalisation happens before rendering, so the prompt shows only canonical strings.
   - Gold is re-mined from the re-parsed rendered prompt and must match byte for byte. This round-trip check runs on 100% of TRAIN, DEV and TEST cases. [O1-F1, O3-F2]
2. **G2 can now pass and can run on TEST.**
   - Leakage keys are defined per data surface.
   - TRAIN is filtered against the whole HOLD row universe before any case is sampled.
   - A vault-side G2/G3 check on TEST reports aggregates only.
   - A predeclared RESERVE-replacement rule handles cases that fail.
   - The stop rule fires only on a *detected leak*. A gate that fails to run is an outage, not a leak. [O1-F2, O4-minor]
3. **New order of steps:** freeze sources → build families → **H1a** (Oliver signs licences, the C26 lists and the near-miss review) → `assign-split`.
   - Assignment uses a per-family HMAC threshold, so it is stable when new data arrives in waves.
   - One-way rule: a family that has fed TRAIN or DEV can never become TEST. [O1-M2, O4]
4. **Families are resolved at company level across DSLD and FDC**, and at publisher-plus-schema level for open portals.
   - Merge thresholds favour recall and are validated on known real aliases.
   - Oliver reviews the 20 closest pairs that fell just below the merge threshold.
   - An agent from a different model family re-implements the family keys independently. [O1-M1, O3-M5]
5. **C26 DSLD ruling, new recommended option:**
   - Scan the entire C26 record for every DSLD label a C26 model consumed or a C26 report showed. Bulk caches are excluded (narrowed in round 2, §3.2).
   - Purge those labels, plus any label with an identical formula of 3 or more items, from **all** C27 splits.
   - Otherwise assign brands normally.
   - Fall back to TRAIN-only only if the ids cannot be recovered. [O1-M3]
6. **Real data only, verified.**
   - Generated or enumerated benchmark tables (Car, Nursery, MONK, LED, Balance, BNG, fri_c) are excluded.
   - Each licence is taken from the publisher's own page.
   - Oliver signs a licence-string → SPDX mapping.
   - Person-level tables are excluded.
   - **Kaggle is dropped.** [O1-M5]
7. **No TEST prompt exists anywhere before G4b.** From G4b onward a separate "TEST mode" applies:
   - a vault-keyed worker runs the jobs;
   - data is encrypted at rest;
   - agents' tokens are revoked;
   - only ciphertext hashes are visible until G6.

   The T34 threat statement is rewritten to describe this honestly. [O3-F1, O4-M1]
8. **Hidden second factors are removed.**
   - Presence penalty is fixed at 0.
   - Every rung's answer is generated through one resubmission path, natural finishes included.
   - All TEST arms, base included, are served as merged full-weight checkpoints under a byte-identical server config.
   - GPU model, driver, CUDA version, lock hash and code sha are part of the G5 diff.
   - Both sides of H2 run on the same GPU type. [O2-M3, O3-M3, O4-M4]
9. **The compute model and the schedule are capacity-limited and realistic.**
   - Cost is a fitted curve c(L) over trace length, measured by the P-stack pilot.
   - Corrected arithmetic (the PLAN_FINAL "800 GPU-h" figure was wrong).
   - The GPU reserve is real.
   - The critical path is re-derived in round 2 (§4.5, §10): **≈26 days typical on 2×L40S; ≈20–21 if tiered serving validates; ≈14–15 with ≥4 GPUs.** The earlier 14-day (v3) and 20-day (v4) claims are withdrawn. **[v4: re-derived with serialized fine-tunes: ≈26.1 / ≈21–23 / ≈18.8 days; §4.7]** [O2-M1/M2, O3, O4; all five validators in r2]
10. **The star design is fixed.**
    - S1 (RFT) is dropped.
    - S6 is held at a fixed size.
    - R0 is trained with 3 seeds, so the selection SE includes seed-to-seed training variance.
    - Selection happens at B\*.
    - R\* is confirmed on DEV2 with fresh seeds.
    - A predeclared adapter rule applies (reuse only if R\* = R0, all three seeds; open dissent §13). [O2-M5, O3-M1]
11. **Estimand and power.**
    - The estimand uses fixed stratum weights.
    - TEST is filled deterministically in HMAC order.
    - The real-data calibration re-freeze is **dropped**.
    - Power is based on σ_d at B\*.
    - N_H2 is a subset of TEST chosen in HMAC order.
    - A predeclared budget rule covers the T arms. [O3-M2/M4]
12. **The vault works on Oliver's actual GitHub plan.** **[v4: redesigned for GitHub Free without environments or branch protection; §7]**
    - GitHub Free, Pro and Team support *required reviewers* only on **public** repos (checked in GitHub docs on 22 Oct 2026). The approval is therefore Oliver **dispatching** the workflow himself, enforced by a `github.actor` guard.
    - No other collaborator exists on the vault repo.
    - Secrets are escrowed, and a disclosure workflow releases them at G8. [O4-F2]
13. **Signing and secrets only ever run on pinned `main` code.** The vault never executes agent code while it holds a salt. [O4-F3]
14. **An infrastructure probe runs before G0.** It checks Hub reachability, GitHub plan features and VŠE permission. It is an explicit pre-G0 request to Oliver, takes about 1–2 hours, and touches no data and no GPU job. [O4-F1]
    **Numeric go/no-go [O4-r2-E7]:**
    - The Hub API is reachable from Actions runners. Otherwise: pull-only, and the schedule is re-baselined.
    - The keep-alive holds a server for at least 3× the idle timeout.
    - The maximum server age is at least 24 h.
    - At least 2 whole GPUs are available at the same time, and the GPU model is reported.
    - The Hub can issue a token limited to `servers` lifecycle.
    - At least 150 GB of disk.
    - Every model id in §9.1 resolves through the Cursor API.
    - An agent PR shows `c27-bot` as its author. If not (the Cursor GitHub App pushes as Oliver), the fallback is branch protection plus a classic token without `workflow` scope, and the app installed on selected repos only, never the vault.
    - The scope of Cursor agent secrets (per agent or account-wide) is known.
    - Oliver's fast-forward merge path works end to end (D-25).
    - The location of the C26 artifacts is known for the blocklist job.
15. **Operations.**
    - A separate `c27-ops` repo holds the queue and heartbeats.
    - A Hub-side supervisor manages job leases.
    - Traces are resumable; training is checkpointed.
    - Budgets cover Actions minutes, Cursor usage and storage. **[v4: $0 extra spend; §11]**
    - Reviewers come from both model families (Claude and GPT) and must catch a planted defect.
    - Role branches are enforced by CI. [O4-M2..M8] **[v4: by `c27-ctl/verify-and-enqueue`, §7.1]**

16. **Fixes from the O5 red team for family independence** [O5-F2].
    - **P5-T:** a transaction-level ROC with planted substitutions, synonyms, 20-item truncation and subsets, alongside the attribute-table ROC P5.
    - **Adversarial leak hunt:** an agent from the other model family tries to find a TRAIN↔HOLD near-pair before G2 is signed.
    - **Neighbour review:** at **H1-render (D2, after the split)**, Oliver sees the closest TRAIN neighbour for 20 DEV cases. These are hashes plus a rendered snippet of ≤10 rows, viewed in the vault Codespace and never in agent prompts. It blocks TRAIN use [moved in round 2: O1-r2-C2, O3-r2-C9].
    - **Super-family sensitivity:** families are grouped by parent company or publisher and upstream collection. A super-family-clustered sign-flip is a predeclared sensitivity analysis for H1 and H2.
17. **Agent identity** [O5-F3].
    - Agents use a separate GitHub machine account (`c27-bot`), not Oliver's identity. Oliver can therefore review their PRs.
    - Its fine-grained token has no `workflows` and no admin permission, and it has no vault access. **[v4: no ctl access either; Actions disabled in agent repos, §7.1]**
    - Vault workflows assert `github.ref == 'refs/heads/main'` in addition to the actor guard.
    - Merges stay **fast-forward only and done by Oliver** (Oliver's standing rule; O5's squash suggestion is not adopted).
18. **Attempt ledger** [O5-M2].
    - Every (case, draw, arm) attempt is recorded.
    - A transport failure resumes from the checkpointed token-id prefix with a **derived, logged seed**. vLLM is not batch-invariant, so the same seed would not reproduce the stream anyway. Resume is predeclared as equivalent [O1-r2, O3-r2].
    - Only the first complete attempt counts.
    - Requeues and resumes per arm are reported, with a sensitivity analysis that excludes resumed traces.
19. **Rung-aware automation** [O5-M5].
    - Parse-ok kill thresholds are defined per rung (forced closes at 8k are expected): ≥90% at ≥32k and ≥60% at 8k/16k, finalised at G0 in D-17.
    - Struct-hash collisions between different families are reported but are **not** a leak. A leak needs an equal canonical (value-level) hash or a shared leakage key.
    - Struct-hash duplicates within TEST are resolved by RESERVE replacement before any output exists.
    - Every pre-approved criterion is a sha-pinned script, not prose (D-17).
20. **Canaries.** They are written by the family that did *not* build the data. They are injected into a *copy* of the manifests *after* the HOLD filter, so the filter cannot delete them [O1-r2-C11]. Oliver plants one blind canary through a vault workflow, and G2 must catch it [O5-M6].
21. **Relabelled-REAL construct control** [O5-M7]. This is predeclared and secondary.
    - 300 TEST-REAL-main cases are re-rendered with values pseudonymised by a vault-salted bijection. Structure and gold are unchanged.
    - T is compared with base at B\* (≈10–15 GPU-h).
    - The comparison separates counting from learned co-occurrence priors. A large T advantage on REAL that vanishes on relabelled cases is reported as a prior effect.
22. **Licence verification** [O5-M8]. Licences are classified independently by both model families from the stored snapshot, and disagreement means exclusion. At H1a Oliver audits 30 randomly drawn sources against their snapshots.
23. **Hub credential decision** [O5-M10]. Routing all Hub lifecycle control through Actions (no Hub token in agent context) is the default if the probe shows the Hub API is reachable from Actions runners. Otherwise Oliver decides D-16: a token in Cursor's agent secret store, or pull-only.
24. **Smaller fixes** [O5-minor]:
    - `scored.lock` is set only after a complete, verified write.
    - The blocklist builder's C26-hash grep exception is a signed allowlist entry.
    - The C26 upstream map is listed explicitly (Student Performance on UCI and OpenML; UCI Bank Marketing as the upstream of `carInsurance`, Oliver's ruling at H1a).
    - No C26 GPT number is cited anywhere.
    - TEST-STRESS is generated with `c27gen-b`, and S6 uses `c27gen`.
    - Owners for loop-abort review and contamination thresholds are named in §9.1.


**Round-2 changes (cross-check of PLAN_v5):**

25. **"Touched" narrowed** to labels a C26 model consumed or a C26 report showed. The 214,780-id cache is listed, not purged. If the purge exceeds 5%, the question goes back to Oliver [all five validators].
26. **Wave 2 is off the critical path.** The default is to drop it (D-22). The open-table TEST stratum is OpenML+UCI only.
27. **PILOT is carved out before the split.** D1 pilots run on synthetic cases. The neighbour review and the 10-example render check move to **H1-render on D2**, which blocks all real-data training.
28. **Family mechanics.**
    - G1a (parser/normaliser freeze) comes before families are built.
    - Family ids are the smallest member id, frozen at H1a.
    - Product merges happen only on exact rare formulas. Near-duplicates are filtered, not merged.
    - A giant-component rule applies.
    - LSH uses 42 × 3 banding.
    - The merge graph is the union of both implementations.
    - G2 manifests are built on the Hub.
29. **G2 scope.** HOLD is defined. TRAIN is filtered against the HOLD universe, with transaction keys taken on both the capped and the full row. HOLD-vs-HOLD collisions are resolved from RESERVE. The near-duplicate unit is the case. Relabel-invariant table fingerprints restore relabelled-copy detection. Canaries are injected after filtering.
30. **The balance gate is permutation-calibrated** (99.9th percentile of 10,000 dummy-salt reassignments). The SMD/TVD tolerances are withdrawn.
31. **Estimand cells.** A zero-gold cell is added. Each cell has a minimum of 20, with a collapse order that never looks at model results. The fill pool is sized by simulation. The bootstrap is stratified by cell.
32. **Star statistics.**
    - σ_train floor of 2 pp; SE² = SE²_case + (4/3)σ²_train against the R0 mean.
    - DEV2 rule.
    - σ_d source (R0 vs P1 when R\* = R0).
    - N_H2 = N_H1, fixed.
    - MTP is decided on PILOT and smoke tests are gold-free, leaving 9 of 10 DEV decisions.
    - Star DEV outputs are not scored before G4a.
33. **Rules after G4b are frozen:** failed-seed retraining, transport-only remediation, HMAC-ordered queueing and cuts, and kill criteria that apply only to training arms (H1 rungs exempt).
34. **TEST mode hardened.**
    - No agent Hub credential after G4b.
    - Only an Oliver-merged `main` sha runs on the worker; `staging` auto-merge is suspended.
    - Encrypted checkpoints; vLLM request logging off.
    - STRESS is generated only in the vault.
    - Before G4b, the worker accepts only allowlisted DEV/PILOT/TRAIN case hashes.
    - Loop review on DEV only.
35. **The vault hardened.** Agent code runs with no network, at an Oliver-pinned sha. Escrow ciphertext is committed and test-decrypted at D0. Missing credentials (C26 read, vault data read and delivery) are added. Tokens are per role, and evaluator B cannot read A.
36. **Operations.**
    - Signed `enqueue` and `launch-agent` workflows, with a job schema.
    - Keep-alive and a restart actor.
    - Culls are P2 unless the restart fails.
    - A planted-defect miss is P1, and defects appear in review copies only.
    - Away mode runs materialised TEST jobs.
    - Gate reviewers run `cursor-agent` inside Actions with `contents: read`. **[v4: superseded; read-only Cursor cloud agents on pinned packages, §9.1]**
37. **The probe has numeric go/no-go criteria,** covering identity (`c27-bot` authorship), App scope, Cursor secret scope, the merge path, disk, server age and GPUs.
38. **Compute re-derived** from one c(L), with 2 epochs and 16 GPU-h per R0-unit, and 8.5 units for the full star (not 9.5). TEST base is re-priced from P1 (170–370 GPU-h). The relabelled control (35–70 GPU-h), DEV smoke tests and the 221k DEV continuations are budgeted. Predeclared reductions are priced and ordered, with H1 on at least 2 draws.
39. **Lossless speed-up: length-tiered serving / two-pass generation,** validated in P-stack. It saves ≈150–250 GPU-h (≈5 days). There is one TP setting per contrast and one answer per distinct prefix.
40. **Bookkeeping.** One seed rule for resumes (derived and logged). §0.23 and §7.2 are reconciled (Hub token in Actions by default). The decision table is complete (§14). The threat list now runs to T49.

---

## 1. Summary


### What went wrong in C26
C26 scored 0/30 on exact-all with fine-tuned Qwen2.5-7B adapters. The result cannot carry the intended claims, for these reasons:
- **Leaky dev set.** The dev set was reused for every decision and leaked: 24/30 cases come from sources also used in training, and 14 rows are identical to training rows.
- **Non-independent cases.** All 30 cases came from 7 files.
- **Tiny reasoning budgets.** Thinking was capped between 0 and 512 tokens.
- **Training did not match the task.** The model was trained on one-row tables at support 1.
- **Confounded GPT comparison.** It changed five factors at once.
- **Overcounted experiments.** 37 records came from only 18 distinct adapters. The best arm was chosen post hoc, with a single seed.
- **Process failures.**
  - Receipts were future-dated.
  - Raw outputs were missing.
  - Agents advanced gates themselves.
  - No human spot-checked the numbers.

### What C27 will establish
These claims rest on a real-data test set that is source-disjoint, company-disjoint and blinded, and that is scored exactly once:
- **Q1 / H1:** exact-all of the base reasoning model at 128k vs 8k thinking tokens, plus the full curve from 8k to 216k.
- **Q2 / H2:** a LoRA fine-tune trained on task-conformant real multi-row data, compared with its own base at a fixed budget B\*, plus curves.
- **Q3:** C26's base model with C26's caps removed.
- **Q4:** a synthetic stress set, reported descriptively.

There is no frontier-model comparison. Every contrast differs in exactly one factor, and a machine verifies that.

---

## 2. Hypotheses, estimand, SAP

### Task specification
The task spec carries over from PLAN_FINAL, with a new **canonical rendering spec** frozen at G1:
- **Item strings.**
  - Attribute items: `column=value`. Transaction items: `ingredient`.
  - Escaping rules for `=`, commas, quotes and newlines.
  - NFC normalisation and a 64-character maximum per item.
  - Missing values ("", "?", "N/A", "NA", "null") produce no item.
  - Bin labels for numeric columns look like `age=[30,45)`.
  - Constant columns are dropped, and bin edges are set, **from the full source table, not the sample** [O5-r2].
  - Each transaction row is capped at 20 items, keeping the first 20 top-level ingredients in label order. The rule is recorded.
- **Gold.** Gold is mined from the parsed rendered table by three independent miners and checked by round trip.
- **Output.** Compact JSON with no row lists, unless pilot P4 overturns this before G1.
- **Rung sizes, as exact integers:** 8,192; 16,384; 32,768; 65,536; 131,072; 221,184.
- **Thinking count** starts at the first token after `<think>`.
- **Closer string** is fixed by its token ids.

### Primary estimand
Per-case success probability, averaged over that case's draws, then combined as a **stratum-weighted mean** over TEST-REAL-main.
- The weights are fixed in SAP-A, per **cell** = source type × surface × gold-size bin, **plus one zero-gold cell**. The cells, quotas and weights are published in SAP-A [O1-r2-C12, O3-r2-C2].
- **Minimum 20 TEST cases per cell.** A cell that can't reach that collapses by a predeclared order that never looks at model results: adjacent gold bins merge within the same source × surface. The collapse is reported as a deviation.
- The fill-pool size is simulated at P-acq with a dummy salt, because rare cells need far more than 1,000 candidates.
- A family's inclusion probability is the distribution of its 20 sampler seeds over cells.
- The bootstrap is stratified by cell.
- A quota shortfall cannot change the estimand; it only increases the variance.
- The paper describes the estimand as weighted by family and conditional on the predeclared gold-size filter. It also reports rejection rates per source. [O3-M2]

### Confirmatory family
Both tests are one-sided, with Holm correction at α = 0.05.
- **H1:** base at 131,072 tokens > base at 8,192.
- **H2:** T(R\*) > base at B\*, on the N_H2 subset.
- **Test procedure:** a Monte-Carlo sign-flip test on stratum-weighted per-case differences, with B = 100,000, p = (b+1)/(B+1) and a fixed RNG seed. A cluster bootstrap gives the confidence interval.
- **Sensitivity analyses:**
  - a studentised version, since 3 vs 3 draws are paired by seed (see §6);
  - GEE and GLMM models;
  - a bootstrap clustered by manufacturer or publisher;
  - excluding zero-gold cases;
  - excluding sources flagged by the contamination probe;
  - a sign-flip clustered by super-family (parent company or publisher and upstream collection) [O5-F2];
  - excluding resumed traces (attempt ledger) [O5-M2];
  - complete-case analysis.
- **Harmful effects** are reported as two-sided CIs, descriptively.

### Missing outcomes
- An unrecoverable (case, seed, arm) counts as a failure.
- A parse failure counts as a failure.
- Loop-abort status is defined per rung.
- If more than 1% of outcomes are missing, this is reported as a deviation.

### Secondary analyses
These are estimates only, with no p-values, except for one predeclared interaction test each for arm × source type and arm × surface. If per-source signs disagree, the pooled H2 is never reported without its breakdown. The secondary outputs are:
- curves;
- results per surface and per source;
- STRESS;
- Q3;
- the error taxonomy;
- token use;
- cap-hit and loop rates;
- trivial baselines;
- the deterministic oracle;
- the human reference;
- the relabelled-REAL construct control (T vs base at B\* on 300 pseudonymised cases) [O5-M7].

### SAP mechanics
- SAP-A is frozen at **G4a**. **Star DEV outputs are not scored before G4a**, so B\* can never be chosen with star results in view [O5-r2]. SAP-A contains:
  - B\* (computed from P1 by the plateau rule, with tolerance max(1 SE, 2 pp), capped at 131,072);
  - the weights, the TEST fill algorithm and the budget rules;
  - the analysis code, dry-run on DEV outputs;
  - a null simulation of type-I error at n = 1,000 with the actual draw structure;
  - the floor and ceiling branches, fully specified, including the token-efficiency test for the ceiling case.
- SAP-B (**G4b**) may only fill in options already listed in SAP-A: R\* and the branch taken.
- **Rules after G4b, frozen in SAP-A** [O3-r2-C4]:
  - A T seed that fails merge parity, the gold-free smoke test or a kill criterion is retrained once with seed k+3. If it fails again, H2 runs on the remaining seeds, and this is reported.
  - TEST integrity findings can trigger only transport remediation. They never remove an arm, a case or a rung.
  - TEST jobs are queued in HMAC-rank order, and the budget rule cuts only from the end of that order.
- Both SAPs get an embargoed OSF or RFC 3161 timestamp. [O3-§2.5]

### Power
- MDE = (z₀.₉₇₅ + z₀.₈) σ_d / √n. σ_d comes from the seed-averaged paired differences at B\*:
  - from R0's three seeds against P1's base outputs on DEV when R\* = R0;
  - from the DEV2 run when R\* ≠ R0 [O1-r2, O3-r2-C5].
- **N_H2 = N_H1 (fixed), adopted in round 2** [O5, O3-r2-B3]. TEST is cut only by the budget rule, which never looks at model results, and every cut keeps the HMAC-rank prefix. This removes a DEV decision and the dependence of N on σ_d. At ψ = 0.4 the H2 MDE is ≈5.6 pp (n = 1,000) to ≈6.3 pp (n = 800), above the 5 pp SESOI. **Oliver accepted this on 23 Oct 2026 (D-29 = accept).** The paper states the MDE explicitly. A non-significant H2 is reported as "a gain of ≈5 pp could not be shown at this n", never as "no effect".

---

## 3. Data plan (real primary corpus)

### 3.1 Sources and licences
**Admission rules:**
- **Licence.** Allowed: CC0-1.0, CC-BY-4.0, US federal public domain (federal publishers only), etalab-2.0 / Licence Ouverte 2.0, OGL-UK-3.0, DL-DE-BY-2.0, NLOD-2.0. CC-BY-3.0 needs a decision (D-20). Share-alike licences are excluded by default (D-7). The licence is taken from the **creator's or publisher's own page per distribution**, and that page is snapshotted with its sha256. Aggregator metadata (OpenML uploaders, data.europa.eu harvests) is never trusted alone. Oliver signs the table mapping each raw licence string to an SPDX id at H1a.
- **Real data only.** Generated or enumerated tables are excluded by metadata plus audit:
  - UCI Car Evaluation, Nursery, MONK's, LED, Balance Scale, Tic-Tac-Toe, Connect-4, Chess (KRK, KRvKP), Poker Hand, Waveform and Hayes-Roth;
  - OpenML BNG(·), fri_c\*, and anything tagged "synthetic" or "artificial";
  - OpenML copies whose upstream is Kaggle.

  Mushroom ("hypothetical samples") and Adult (person-level) are allowed only as positive controls forced into PILOT, and only with Oliver's sign-off [O1-r2].
- **No person-level records,** except established de-identified research datasets, case by case, with Oliver's sign-off.

| Source | Family (independence unit) | Surface | Licence (checked) | Role |
|---|---|---|---|---|
| DSLD (full JSON download, pinned archive sha and date) | company entity: union-find over normalised brand, DSLD manufacturer/distributor contacts, GS1 company prefix of the UPC, and rare exact formulas; **merged across DSLD and FDC** | transaction (top-level ingredients); attribute (product form, target group, claims) | CC0-1.0; no endorsement implied; no NIH logo | TRAIN / DEV / TEST, subject to the C26 purge |
| USDA FDC Branded (Apr 2026 release, pinned) | the same company entity (brand_owner, brand_name, GS1 prefix) | transaction (parsed top-level ingredients); attribute (category, serving unit, etc.) | CC0-1.0 | TRAIN / DEV / TEST |
| OpenML + UCI (deduplicated; OpenML copies of UCI resolved via `original_data_url` and content) | upstream dataset: DOI/URL plus content hash, union-find with mirrors | attribute | per-publisher licence page | TRAIN / DEV / TEST |
| data.gov (federal publishers only for public domain; state and city data need an explicit open licence) and data.europa.eu | publisher + schema similarity (generic column names ignored) + content hashes; yearly re-releases merged | attribute | per-distribution licence page | TRAIN / DEV / TEST; **second wave** (§3.4) |
| Synthetic `c27gen` / `c27gen-b` | seed | both | CC0 | STRESS test; ≤20% of TRAIN only if star arm S6 wins |

Also excluded:
- data.gov's copies of FDC and DSLD;
- FDC's non-branded data types;
- Kaggle, entirely: one missed mirror would cost more under the hard stop rule than its data is worth.

### 3.2 C26 exclusions
- **The 7 C26 eval CSVs, the 249 legacy groups and the 30-case set** are excluded from every split. A single isolated "blocklist builder" job reads C26 artifacts and outputs only hashes and MinHash signatures; that job is whitelisted against the "no C26 file is read" CI rule. Any table matching the blocklist is dropped, together with its **entire upstream family**. Matching means any of: an equal hash, near-duplicate thresholds, the same upstream (e.g. the UCI Student Performance dataset), or a near-copy that Oliver rules on. An example of the last is `carInsurance_train`, which parallels UCI Bank Marketing with renamed columns; no hash rule catches it. [O1-M1]
- **DSLD — recommended ruling (D-15).**
  - **"Touched" (narrowed in round 2) [O1-r2-C1, O3-r2-C8]** means a label id that was **consumed by a C26 model** (in a training, validation, eval or pilot input, including the BOUNDED_63 draw and the thesis-era files) **or shown in a C26 report**. It is found by a full scan of the C26 record that reads ids only. The 214,780-id projection directory is a bulk cache of essentially all of DSLD. It is listed and used as an index, but it is **not** purged; purging it would remove DSLD entirely.
  - "Recoverable" means explicit id lists exist. Content matching is not used, because a one-row projection matches thousands of labels.
  - **Escalation.** P-acq reports the purge count. If more than 5% of DSLD would be purged, D-15 goes back to Oliver.
  - Touched labels, and any label with an identical ≥3-item formula, are purged from all C27 splits.
  - Brands are otherwise assigned normally. This avoids biasing TEST toward small brands, which a TRAIN-only rule would cause, since a brand with m labels is touched with probability ≈ 1 − e^(−m/215).
  - If the ids cannot be recovered, DSLD becomes TRAIN-only. FDC still provides the natural transaction surface in TEST.
  - **Evidence.** DSLD was never C26 eval data. C27 loads no C26 adapter. The remaining exposure is the researchers' own exposure to the data, and the purge removes it. [O1-M3]

### 3.3 Identity, families, leakage keys
**Hashes.**
- Canonical hash and nauty struct hash, computed **per case** (not per full table).
- Row hashes.
- MinHash with LSH banding (42 × 3; see below). Candidates are verified exactly.
- Projection containment.
- Upstream-id rules.

**Product-level merging (bounded) [O1-r2-C10].**
- DSLD/FDC products merge across brands **only** on exact rare formulas: at least 5 items, appearing in at most k = 3 brands.
- Near-duplicates with Jaccard ≥ 0.8 are **removed from TRAIN**, not merged.
- GS1 prefixes and contacts only *corroborate* a name or formula key. They never merge on their own, since prefix length can't be read without GEPIR.
- P-acq reports component sizes. Any component above 1% of a source's labels goes to TRAIN only, with a per-brand cap.
- **LSH for formula near-dups:** 42 bands × 3 rows (126 permutations). Recall is ≈0.996 at J = 0.5, and only ≈0.29 at J = 0.2, so the number of candidate pairs stays manageable [O3-r2-C10].

**Relabelled copies [O1-r2-C3].** Every case gets a nauty struct hash.
- If a TRAIN case and a HOLD case collide, the TRAIN case is dropped. Their parent tables are then compared with relabel-invariant column fingerprints (sorted value-frequency vectors plus row count).
- A table match is a family merge, and a **leak** if either side has already been used.
- The same fingerprints, run against the 7 C26 CSVs and the 249 legacy groups, produce the near-copy list Oliver rules on.
- The relabelled-isomorphic canary from PLAN_FINAL c.5 is kept.
- Struct collisions *inside* HOLD are resolved from RESERVE before any output exists.

**Two implementations [O1-r2-C9].** The hash functions and seeds are pinned in the spec. The merge graph is the **union** of both implementations' graphs, and G2 flags a leak if **either** implementation flags one.

**Where G2 runs [O1-r2-C14].** Pinned `main` code builds the hash manifests on the Hub, since a full-corpus G2 exceeds GitHub-hosted runner limits. CI intersects the manifests and re-hashes a random 1% of rows from the raw data, to bind the manifests to the data.

**Thresholds.** Recall-first: over-merging is the safe error. They are validated end to end, including LSH, on known real aliases (OpenML → UCI copies, data.gov double harvests) and on a planted-duplicate ROC (pilot P5). Schema-similarity merging is **off** for fixed-schema sources (DSLD, FDC).

**Leakage keys per surface** [O1-F2]:

| Surface | Leakage key |
|---|---|
| DSLD/FDC attribute rows | product identity (DSLD id, fdc_id, GTIN) |
| Transaction rows | exact normalised ingredient set, for rows with ≥3 items |
| Open tables | the full canonical row |

- **HOLD** = DEV ∪ DEV2 ∪ RESERVE ∪ TEST-candidates. Agents receive it as one list that does not mark which families are TEST candidates.
- TRAIN and the SFT validation split are **filtered against the whole HOLD row universe** before any case is sampled. Transaction keys are computed on both the 20-item-capped row and the full row.
- **HOLD splits are checked against each other only on the rows of rendered cases.** A collision is resolved before any output exists, by replacing the case from RESERVE in HMAC order. This prevents common DEV↔TEST formulas from triggering a false stop [O1-r2-C5].
- Shared rows with ≤2 items are vocabulary, not leakage. They are reported.

**Deduplication.**
- By (family, normalised formula), keeping the latest label version.
- GTIN and pack-size duplicates are collapsed.

**Independent re-implementation.** The family keys and G2 are implemented a second time by a different model family (Claude if the builder is GPT, and vice versa). Both must agree on every assignment. [O1-M1, O4-M5]

### 3.4 Order of operations and split [O1-M2, O4-§2]
0. **G1a (parser and normaliser freeze) comes before families are built.** The normaliser defines the transaction leakage keys and formula merges [O1-r2-C7].
1. **Wave 1:** DSLD, FDC, OpenML+UCI (the source list is frozen).
2. **Families are built** for wave 1.
3. **H1a (Oliver, ≈2–3 h; includes the 30-source licence audit) [O1/O5-r2]:**
   - signs the licence-string table and the C26 lists (blocklist and near-copies);
   - rules on the 20 near-miss pairs;
   - decides D-7, D-15 and D-20.
3b. **PILOT carve-out before the split [O2/O4/O5-r2].** PILOT is carved out **before** `assign-split`, so D1 pilots have real cases. It is dispatched by Oliver right after families exist, with its own salt. It contains:
   - the named positive controls (Adult and Mushroom, subject to sign-off);
   - an HMAC slice of DSLD/FDC/OpenML families;
   - C26-touched brands, where these are retained.

   PILOT families can never feed TEST. Until the D1 carve-out, P-stack runs on `c27gen` synthetic cases.
4. **Family ids are frozen at H1a** [O5-r2]. A later removal only deletes. A late merge sends the merged family to the non-TEST side.
5. **`assign-split`** (vault, Oliver dispatches). For each family, `u = HMAC(salt_split, family_id) / 2^256`. Fixed thresholds on u, **set per source type**, give PILOT, TRAIN, DEV, DEV2, RESERVE and TEST-candidates. The thresholds are sized at P-acq by simulating the greedy fill with a *dummy* salt. Because assignment depends only on the family's own id, a family keeps its assignment when others are removed.
   - **Family id** is the smallest member id, which stays stable when families merge. A merged family takes the most-used side among its members, and it stays a TEST candidate only if every member was one [O1-r2-C8].
   - **Balance gate (replaces the SMD/TVD tolerances, which would halt by chance) [O1-r2-C6, O3-r2-C1].** It runs once at `assign-split`, on family-level features of the TRAIN pool versus the HOLD pool. It halts only if the maximum statistic exceeds the 99.9th percentile of 10,000 reassignments with dummy salts. Quota counts remain exact hard checks. Case-level comparisons between splits are descriptive only.
6. **Wave 2 (data.gov, data.europa.eu) is off the critical path [O1-r2-C4, O3-r2-C3].** Wave 2 would arrive after DEV, the star TRAIN set and SAP-A are frozen, so it could only ever enter TEST as a stratum that DEV never mirrored. The open-table stratum of TEST-REAL-main is therefore **OpenML + UCI only**.
   - **Recommended default: drop wave 2 (D-22).**
   - The alternative is a descriptive-only TEST-WAVE2 stratum. It would have its own licence gate (H1a-2), use the same union-find disjointness rule, carry no confirmatory weight and need about 0.5 extra GPU-day.
7. **Locking rules.**
   - **One-way rule:** a family that fed TRAIN, DEV or PILOT can never move to TEST. Family ids are stable content hashes.
   - Any family that merges with a PILOT family becomes PILOT/TRAIN only.
   - A stop-rule rebuild keeps every already-used family on its side.
8. **SFT validation split** is family-disjoint inside TRAIN and covered by G2 (prevents a repeat of R4).

### 3.5 Case sampler (frozen at G1) [O1-M4]
**Attribute cases:**
1. Detect ID-like columns on the **full** table.
2. Keep columns with cardinality 2–20.
3. Use record-level tables only (no totals or cross-tabs).
4. Choose 3–8 columns and 5–15 rows with a seed.

**Transaction cases:**
1. Within one family and one product category, sample 5–15 products with a seed.
2. Parser frozen at G1a.
   - DSLD items are the Supplement Facts top-level rows, **excluding "Other ingredients"**.
   - FDC "top level" means outside parentheses.
   - Top-level ingredients only, with amounts, units, allergen and "may contain" text, and ®/™ stripped. A synonym map built from rules and external authority (e.g. DSLD ingredient groups), **never tuned on corpus strings after splits exist**.

**Quotas.**
- Gold size bins: 1–10, 11–30, 31–60.
- Near-threshold count.
- Zero-gold share: 5%, declared.
- Rejection sampling defines the task's difficulty bands. It is computed from data only.
- Every candidate draw is logged, so inclusion probabilities exist for a weighted sensitivity estimate.

**TEST fill (deterministic, blind to models).**
1. Walk the TEST-candidate families in HMAC order.
2. For each, try sampler seeds j = 0…J−1 (J = 20).
3. Take the first case that fills an unfilled cell (source × surface × gold bin). Otherwise skip the family.
4. Skipped families go to RESERVE.

DEV, DEV2 and PILOT mirror the TEST quotas.

**Unfillable cells.** Cells are reallocated within a source type in a predeclared order. The 300 DSLD / 300 FDC / 400 open split stays fixed; if it cannot be met, a P-acq escalation goes to Oliver.

**Per-family cap.** At most 12 TRAIN examples per family.

### 3.6 Sizes (P-acq go/no-go gate on Day 1–2)
P-acq counts eligible families per source, surface and stratum after all filters. It also reports:
- the share of TRAIN rows dropped by the ≥3-item HOLD filter (if more than 5% for any source, Oliver gets a "common formula" exemption request);
- rejection rates.

**Targets:**

| Pool | Families |
|---|---|
| TEST-REAL-main | 1,000 (floor 800, which keeps MDE ≤ 6.3 pp at ψ = 0.4) |
| DEV | 300 |
| DEV2 | 300 |
| PILOT | 150 |
| RESERVE | ≥200 |
| TRAIN | ≥1,000 |

That is ≥2,950 families in total. If P-acq finds fewer, TEST shrinks toward its 800 floor before TRAIN does. Below that, Oliver decides (D-21). The decoy pool is removed: it hid nothing once prompts were released. [O1-minor, O3-§2.1]

### 3.7 Gates on data
**G2 (leakage).** Signed CI receipt; canaries must fail correctly; the vault runs `g2g3-test`, which outputs aggregates only. It checks:
- zero shared family or canonical (value-level) hash; struct-hash collisions across families are reported, not treated as leaks (§0 item 19);
- the blind canary Oliver planted is detected (a canary hit never fires the stop rule);
- the adversarial leak hunt (other model family) is closed;
- zero shared leakage keys;
- zero near-duplicate **cases** above threshold (the unit is the case, not the row) [O4-r2-A];
- zero C26 blocklist matches;
- zero purged DSLD labels.

**Stop rule.** A *detected* leak stops training on the affected data permanently. The split is rebuilt under the one-way rule and dependent runs are marked INVALID.
- A TEST case that fails before any TEST output exists is replaced from RESERVE in HMAC order.
- A gate that fails to run is an outage and triggers a P1 escalation, not the stop rule.

**G3 (conformance).** 100% of cases. All of the following must hold:
- round-trip gold invariant;
- 5–15 rows (stress: 16–20);
- support 3, maximum itemset size 3;
- three miners agree;
- gold tokens ≤ A/1.5;
- template byte-equality between training and inference;
- training length rule (§4.4);
- answer schema equals evaluator schema.

**Split-balance gate (round 2).** Exact quota counts are a hard check. All other covariates go through the family-level, permutation-calibrated gate at `assign-split` (§3.4): it halts only above the 99.9th percentile of 10,000 dummy-salt reassignments, with TRAIN compared **before** its length filter. Case-level SMD/TVD values are reported descriptively. The round-1 tolerances (SMD ≤ 0.1, TVD ≤ 0.05) are withdrawn, because they would fail by chance in about 40% of variables [O1/O2/O3/O5-r2].

**Contamination probe.** Row completion plus perplexity, run before G4a.
- Positive controls (UCI Adult, Mushroom) sit in PILOT.
- The flag rule and its consequence are in SAP-A: flagged sources stay in the primary analysis, with an exclusion sensitivity analysis.

**Datasheets** are written per source type, together with a licence and attribution manifest. Brand names and contact fields never appear in prompts.

---

## 4. Models, ladder, compute

### 4.1 Models
- **M = Qwen3.5-9B** (Apache-2.0; 262,144 native context; 32 KiB of KV cache per token).
- **P0** is now a **sanity check**, not a model contest. It checks that the model is not at floor, that parse-ok is ≥90% at ≥32k, and the loop rate.
  - On D1 it runs on **synthetic `c27gen` cases**, because PILOT does not exist until `assign-split`.
  - H0 is based on those results and re-checked on real PILOT after D2 [O4-r2-C1, O3-r2-C9].
- **Fallbacks**, in order:
  1. **Engine:** pinned SGLang, then HF generation with FLA kernels at lower throughput.
  2. **Hardware:** more or newer VŠE GPUs (D-4).
  3. **Qwen3-8B, ≤32k only if Oliver waives the 216k requirement** (D-13). [O2-M7]
- **L = Qwen2.5-7B-Instruct.** L-C26 and L-free are decoded at temperature 0, one draw each, and parsed by an adapter that maps C26's row-list format to the C27 schema (specified at G1). [O2, O3]

### 4.2 Ladder and generation harness [O2]
- **Nested ladder.**
  - Every trace is generated up to 131,072 tokens.
  - The 221,184 continuation is predeclared for a **random 300-case subset of TEST-REAL-main** (all 3 draws), chosen by HMAC.
  - STRESS is capped at 65,536.
  - B\* is chosen only from rungs ≤131,072.
- **Single answer path.** Every rung's answer, natural finishes included, is generated by resubmitting the thinking prefix **as token ids** plus the closer token ids, with answer cap A. One path for every rung means no hidden factor.
  - Trace requests stop on the `</think>` id, and the closer ids *replace* the model's own `</think>`.
  - **One answer per distinct prefix:** a natural finish below a rung reuses that answer for every higher rung. Otherwise batch non-determinism would break the nesting and multiply answer calls [O2-r2-C6].
  - The GDN state dtype is pinned (fp32 if supported) and included in G5.
- **Server.** One persistent vLLM server per GPU (pinned version).
  - Batched concurrent requests.
  - `max_num_seqs` sized for zero preemptions at the longest rung; the maximum concurrency is logged.
  - Text-only model load; the GDN fast path is asserted to be active.
  - Streaming, with client-side loop detection.
  - Token ids checkpointed every 16k tokens, so a culled trace resumes with ≈1 minute of re-prefill. The resume is logged as a transport retry with a derived seed.
- **Sampling.** Precise profile: temperature 0.6, top-p 0.95, top-k 20, **presence penalty 0**, repetition penalty 1.0.
- **Draws.** Base: 3 draws per case. Each T adapter k (k = 1..3) is paired with sampling seed k, so T also has 3 draws per case. [O2-minor]
- **Precision.** bf16 everywhere.

### 4.3 Serving equality for H2 [O2-M3, O3-M3]
- **Merged weights for every DEV and TEST arm** (vLLM LoRA-on-GDN support is therefore no longer a P-stack blocker [O2-r2-B1]). Parity tolerances (top-1 agreement, KL) are in D-17.
  - T adapters are merged in fp32 and cast to bf16.
  - Base is served from its own bf16 weights through the identical server binary and config, with LoRA disabled for both.
  - Merged vs PEFT logit parity is checked on 20 prompts per adapter. The predeclared tolerance (top-1 agreement ≥ 99%, mean KL ≤ 10⁻³) is in D-17.
  - **Fallback if parity fails** (bf16 casting drops sub-ULP deltas): both arms run on one LoRA-enabled server, with a zero adapter for base (O3's path). This is decided at H0 [O5-r2].
- **Same hardware for both sides.** Base-at-B\* and T run on the same GPU type and driver. If the hardware changes after base has run, base is re-run up to B\* on T's hardware.
- **G5 diff** now covers model sha, code shas, lock hash, GPU model, driver, CUDA, vLLM version and kernel flags.

### 4.4 Training [O2-M4/M6]
- **Setup.** LoRA, r = 32, α = 32, dropout 0.05.
  - Target modules: language-model linear layers only (attention, GDN `in_proj*`/`out_proj` and MLP), selected by regex.
  - AdamW, lr 1e-4, cosine schedule with 3% warmup, effective batch ≈ 64k tokens.
  - Per-token loss normalisation across gradient accumulation; gradient clipping at 1.0.
  - Loss on assistant tokens only; **no packing**; always the last checkpoint.
  - Checkpoints every 30 minutes, for resume only.
- **Traces.** The scratchpad format is "R-scratch-compact", an Apriori-pruned trace frozen at G1, with a **hard cap of 24,576 tokens**.
  - A predeclared TRAIN length filter applies, and its effect per stratum is reported.
  - max_seq equals the maximum length of the frozen render. Nothing is truncated; anything that does not fit is filtered before training, and that is reported.
  - Pilot P3 measures peak memory at that length (≈35 GB expected on 48 GB).
- **P-stack/P3 correctness checks:**
  - adapter coverage: every LoRA tensor is consumed;
  - HF+PEFT vs vLLM logit parity;
  - loss is equal packed vs unpacked, or packing stays off;
  - hard failure if the GDN fast path is inactive;
  - zero preemptions;
  - token-id resubmission matches the nested trace.

### 4.5 Compute model [O2-M1, O3, O4; re-derived in round 2: O1/O2/O3/O4-r2]
**Cost model.** Cost is a fitted curve c(L) per trace. O2's working fit to the plan's own anchors is c(L) ≈ 1.9·10⁻⁶·L + 8.1·10⁻¹²·L² GPU-h (≈5 concurrent sequences per L40S). P-stack re-measures it **under the production serving setup**. Every budget row below is derived from one c(L) and one length distribution per arm type (P1 measures that distribution). No row uses a flat token rate. The PLAN_FINAL figure "138M tokens ≈ 800 GPU-h" was an arithmetic error.

**Training unit.** R0 = 4k examples × **2 epochs**. One R0-unit ≈ 16 GPU-h including the 2× risk factor (≈1 GPU-h per 1k examples per epoch). P3 re-derives it from measured throughput [O2-r2-C2].

**Training samples are nested:** S2 ⊂ R0 ⊂ S3, and S6 = R0 with a fixed 20% swapped out for synthetic data [O2-r2-C4].

**Demand on 2×L40S** (≈34 GPU-h/day usable at 70% uptime), using the recommended trimmed star (D-23: R0 × 3, S3, S5, S6):

| Block | Low | Typical | High | Notes |
|---|---|---|---|---|
| Pilots: P-stack (incl. tiered serving), P0 folded into P1 sanity, P2, P3, P5-GPU, contamination probe, MTP fit on PILOT | 45 | 50 | 60 | |
| P1: base on DEV 300 × 2 to 131k + M-B0 | 30 | 40 | 50 | |
| Star training: 7 R0-units × 16 (full star 8.5 units = 136) | 100 | 112 | 140 | |
| Star DEV evaluations: 6 adapters × 300 × 2 at B\* | 90 | 120 | 160 | |
| DEV2 confirmation (only if R\* ≠ R0): 3 R\* seeds + base and R0 at B\* on DEV2 | 0 | 0 | 140 | |
| DEV smoke tests on merged weights, including 20 DEV continuations to 221,184 | 15 | 20 | 30 | |
| TEST base: 1,000 × 3 to 131k; 300 × 3 continued to 221,184; STRESS 300 × 3 to 65,536 | 170 | 260 | 370 | |
| TEST T: 3 adapters × paired draws, 1,000 × 3 at B\*; STRESS at min(B\*, 65,536) | 90 | 140 | 200 | |
| Relabelled-REAL control: 300 × 2 arms × 3 draws at B\* | 35 | 50 | 70 | |
| L-arms + M-B0 on TEST | 5 | 8 | 10 | |
| **Subtotal** | **≈580** | **≈800** | **≈1,230** | |
| Reserve | 100 | 100 | 100 | |

**Converted to days on 2 GPUs (v3, assuming pooled GPUs; superseded by §4.7 in v4):**
- **Typical:** ≈800 GPU-h ≈ 23.5 GPU-days. Add ≈2 days of unavoidable GPU idle (the D0–D2 data dependency and the G4b gap), so **G7 lands around Day 25–26**.
- **Low:** ≈Day 19–20.
- **High (R\* ≠ R0 and long traces):** ≈Day 36+ before reductions.

The GPU-h rows above are unchanged in v4. Only their placement in time changes, because training is now serial on one GPU (§4.6, §4.7).

**Speed-ups (lossless; adopted for *all* arms only if P-stack validates them).**
1. **Length-tiered serving / two-pass generation** [O2-r2-C5, O4-r2-C7].
   - Tier A (max_model_len ≈ 44k, ≥24 sequences, preemption allowed) takes every trace to 32,768.
   - Tier B (≈142k, zero preemptions) continues traces to 131,072 from their token-id prefixes.
   - Tier C continues the 300-case subset to 221,184.
   - The hand-off is identical for every arm, so it adds no factor. It is logged as a planned hand-off, not as a resume.
   - **Expected saving: ≈150–250 GPU-h, which brings the typical case to ≈Day 20.** **[v4: ≈21–23 on 2 GPUs, because the serial star phase cannot shrink; §4.7]**
2. **MTP speculative decoding,** if supported. It is validated by a token-level goodness-of-fit test on PILOT prefixes, so it uses no DEV decision.

**One TP setting** is used for every trace in a contrast.

**Predeclared reductions, priced with c(L) and applied in this order** if the projection after P1 exceeds the budget [O2-r2-C1]:
1. The relabelled control drops to 1 draw (saves ≈25–45).
2. STRESS base runs 2 draws, to 32,768 tokens (saves ≈20–40).
3. The third base draw stops at B\*, so H1 runs on 2 draws (saves ≈60–120).
4. The 221,184 subset drops to 150 cases (saves ≈20–45).
5. TEST-REAL-main drops to 800, cutting from the end of the HMAC-rank order (saves ≈15–20% of the TEST rows).

H2's adapters, the B\* rung and H1's 8k/131k rungs (2 draws minimum) are never cut. If the long scenario still exceeds ≈30 days, it goes to Oliver: D-4 (more GPUs). **[v4: plus the model-blind star-scope switch D-33; days per reduction in §4.7]**

**Fallback.** If the engine falls back to HF+FLA, costs rise several-fold, and that **automatically triggers D-4** [O2-r2].

### 4.6 Serialized fine-tuning and GPU allocation (v4, binding: VŠE one-fine-tune rule)
- **Train slot.** Exactly one GPU, GPU-A, on one designated Hub user server may run a training process: star arms, T seeds, the P-stack 50-step training, P3 and any retrain with seed k+3. Every other GPU is **inference-only**. When no training job is leased, GPU-A serves inference through the same pinned server binary and config.
- **Mutex, three layers (no two training jobs, ever):**
  1. `c27-ctl` `verify-and-enqueue` signs a `train` spec only if `c27-ops` shows no `train` lease in state leased/running. The train queue has concurrency 1.
  2. The supervisor runs a `train` spec only on the server whose pinned config says `train_capable: true`. It must first acquire the `train.lock` lease (fencing token) plus a local flock, and `nvidia-smi` must show no training process on any GPU of that server. Every other server rejects `train` specs outright.
  3. Heartbeats report the training-process count. A count above 1 is a **P0** (VŠE breach): the newest process is killed and Oliver is paged.
- **Interference check (new P-stack item).** Training throughput on GPU-A is measured with vLLM saturating GPU-B on the same server (host CPU, RAM, PCIe and disk contention). The 2× risk factor in the 16 GPU-h R0-unit is assumed to cover this **[assumption, measured at P-stack]**.
- **Training order (frozen at G0, model-blind):** R0-s1 → R0-s2 → R0-s3 → S3 → S5 → S6. R0 goes first because the "> 2 SE below R0" kill rule and T = R0 both need it. The smallest arm goes last to shorten the eval tail.
- **Environment drift.** Star training now spans ≈6.6 days, so the risk of a Hub image, driver or CUDA change mid-star (a hidden second factor) is higher. Every training run logs the G5 environment fingerprint. A mismatch with R0-s1 raises a P1, and Oliver decides whether to re-run, as in v3 §9.2 ("any patch re-runs them").
- **Hardware equality (H2)** is unchanged: all GPUs are L40S. If more GPUs are of a different type, they are used only for arms whose contrast stays on one GPU type (v3 §4.3).
- **D-32 (new).** If VŠE confirms that one training *job* spanning 2 GPUs counts as one fine-tune, data-parallel training becomes possible. It would be declared at G1 for **all** training arms and T alike, with the effective batch unchanged. Default: **no**, single-GPU training.

### 4.7 Schedule arithmetic with serialized training (v4)
**Inputs (all from v3):**
- usable capacity of 17 GPU-h/day per GPU (v3: 2×L40S ≈ 34 GPU-h/day at 70% uptime);
- R0-unit = 16 GPU-h;
- trimmed star = R0×3 (3 units) + S3 (2) + S5 (1) + S6 (1) = 7 units = 112 GPU-h;
- star DEV evaluations 120 GPU-h ÷ 6 adapters = **20 GPU-h per adapter evaluation** (derived);
- TEST block 478 GPU-h (base 260 + T 140 + relabelled 50 + L-arms 8 + DEV smoke 20);
- phase 1 (pilots 50 + P1 40) occupies D0–D3. It is data-dependency-bound, as in v3, and star training starts at **t = 3.0 d**;
- G4b wait ≈1.2 d, taken from v3's spacing (star end 9.8 → TEST start 11.0);
- G6 to G7 ≈1 d (v3).

**Serial training on GPU-A:** one 1-unit arm takes 16 ÷ 17 = 0.94 d. The arms finish at t = 3.94 (R0-s1), 4.88 (R0-s2), 5.82 (R0-s3), 7.71 (S3), 8.65 (S5) and 9.59 (S6). That is **6.59 d of training, which is a hard floor** whatever the number of GPUs.

**DEV evaluations on the inference pool:**
- On 2 GPUs, GPU-B alone takes 20 ÷ 17 = 1.18 d per adapter. This is slower than one 1-unit training arm (0.94 d), so a backlog builds. After t = 9.59 both GPUs clear the rest (28 GPU-h ÷ 34 = 0.82 d), so **the star phase ends at t = 10.41**. v3, with both GPUs pooled, had 3.0 + 232 ÷ 34 = 9.82. **Serialization costs +0.6 d.**
- On ≥4 GPUs (1 train + 3 inference), each evaluation takes 20 ÷ 51 = 0.39 d and keeps up with training. The last one (S6) runs on 4 GPUs (0.29 d), so the **star phase ends at t = 9.88**. v3 had 3.0 + 232 ÷ 68 = 6.41, so **the cost is +3.5 d**. Training is the binding constraint, and ≈236 GPU-h of inference capacity sits idle during the star phase (3 GPUs × 6.59 d × 17 − 100 GPU-h of evaluations). Pre-G4b, no TEST work may use it.

**Lossless re-placement (adopted):** the DEV smoke test on merged T weights (20 GPU-h, gold-free, and not a DEV decision) runs **inside the G4b wait**, once selection has computed R\*. On 2 GPUs this takes 0.59 d, which fits in the 1.2 d wait. The TEST block then shrinks to 458 GPU-h.

**Totals to G7 (typical, trimmed star, R\* = R0):**

| Configuration | Arithmetic | G7 at |
|---|---|---|
| v3 method on 2 GPUs (reference) | 3.0 + 6.82 + 1.18 + 478/34 (14.06) + 1 | 26.1 d |
| **v4, 2×L40S** | 3.0 + 7.41 + 1.18 + 458/34 (13.47) + 1 | **26.1 d** (26.7 d if smoke is not moved) |
| v4, 2×L40S, tiered serving validated | TEST saving ≈100–167 GPU-h (2.9–4.9 d) + star tail ≈0.4 d **[assumption: v3's 150–250 GPU-h saving is spread pro rata over the 688 inference GPU-h]** | **≈21–23 d** |
| v3 method on 4 GPUs (reference) | 3.0 + 3.41 + 1.18 + 478/68 (7.03) + 1 | 15.6 d (v3 text said ≈14–15) |
| **v4, ≥4 GPUs (one fine-tune at a time)** | 3.0 + 6.88 + 1.18 + 458/68 (6.74) + 1 | **18.8 d** |
| v4, ≥4 GPUs, tiered serving | TEST saving 1.5–2.5 d | **≈16–17 d** |
| v4, ≥4 GPUs + D-32 (2-GPU data-parallel training, ideal scaling **[assumption]**) | training floor ≈3.3 d instead of 6.6 | ≈15.6 d |

**Branches and scope (days relative to the typical case; derived as above):**

| Branch / option | GPU-h | 2×L40S | ≥4 GPUs | Status |
|---|---|---|---|---|
| R\* ≠ R0 (DEV2 confirmation): 3 R\* seeds trained serially (48 GPU-h if R\* ∈ {S5, S6}; 96 if R\* = S3) + DEV2 evaluations of base, R0×3 and R\*×3 = 7 × 20 = 140 | 188–236 (**exceeds v3's 140 envelope**) | **+5.5 / +6.9 d** | +3.1 / +5.9 d | v3 rule; re-price after P1 |
| Full star (keep S2, S4; 8.5 units) | +24 training + 40 evaluation | +1.9 d | +1.4 d | D-23 option |
| **Trimmed star (default)** | — | 0 | 0 | D-23 default |
| O3 variant: R0×3 + S3 + S6 (drop S5) | −16 training − 20 evaluation | **−1.1 d** | −0.9 d | D-23 option (v3 §13) |
| **No star** (T = R0×3; B\* and H2 untouched; removes the R\* ≠ R0 branch and DEV decisions 3–9) | −64 training − 60 evaluation | **−3.8 d** (≈22.3 d total) | −3.8 d (≈15.0 d) | D-23 option |
| Predeclared reduction 1: relabelled control at 1 draw | −25–45 | −0.7–1.3 d | −0.4–0.7 d | v3 §4.5, model-blind |
| Reduction 2: STRESS base 2 draws to 32k | −20–40 | −0.6–1.2 d | −0.3–0.6 d | same |
| Reduction 3: third base draw stops at B\* (H1 on 2 draws) | −60–120 | −1.8–3.5 d | −0.9–1.8 d | same |
| Reduction 4: 221,184 subset → 150 cases | −20–45 | −0.6–1.3 d | −0.3–0.7 d | same |
| Reduction 5: TEST-REAL-main → 800 (HMAC-prefix cut; 15–20% of the 458 TEST GPU-h) | −69–92 | −2.0–2.7 d | −1.0–1.4 d | same; MDE → 6.3 pp (accepted) |

Never cut: H2's adapters, the B\* rung, H1's 8k/131k rungs (≥2 draws), the leakage gates, the evaluators and the TEST/vault process.

**Does it fit 30 days?**
- **Typical, 2×L40S: yes.** About 26 d to G7, with ≈4 d of margin. Consuming the full 100 GPU-h reserve costs 100 ÷ 34 = 2.9 d, bringing G7 to ≈29 d. The ≤12-page paper adds 3–5 d, overlapping G6/G7 (v3).
- **R\* ≠ R0 on 2 GPUs: no** (v3 §5 expects R\* = R0 as the most likely result). It lands at ≈31.6–33.0 d. Reductions 1–2 bring it back to ≈29–32 d. Adding reductions 3–5 reaches ≈24–29 d, at the cost of H1 draws and TEST size.
- **High scenario (v3 high subtotal 1,230 GPU-h):**
  - v3 method: 1,230 ÷ 34 + 2 = 38.2 d.
  - Serialization adds ≈0.6 d (star) and ≈1.4–2.8 d (DEV2), for ≈40–41.6 d.
  - All five reductions together (5.7–10 d) leave ≈30–36 d, so the high scenario needs D-4 (≥4 GPUs; ≈27–30 d before reductions) or no star.
- **≥4 GPUs: fits (≤ ≈30 d) in every scenario listed.** The high case with R\* = S3 is ≈29.7 d before reductions.
- **D-33 (new, model-blind auto-switch).** At the post-P1 re-baseline, the orchestrator projects the typical case from measured c(L), B\* and the cap-hit rate on the GPUs actually available. It never uses any arm's accuracy.
  - If the projection exceeds 30 d, the star drops to **no star** before any star training starts.
  - If only the R\* ≠ R0 projection exceeds 30 d, the trimmed star stays, and reductions 1 → 5 apply in order if that branch fires.
  - Default: approve.

---

## 5. Experiment matrix (one factor; no frontier arm)

| Arm | Parent | Only factor | Values | Answers |
|---|---|---|---|---|
| M-B0 | — | thinking off (anchor) | — | context |
| M-L | M at 8,192 | thinking budget (nested) | 8,192 … 221,184 | H1, curve |
| T-R\*-k (k = 1..3) | M at the same rung, same hardware and server | weights (merged LoRA) | 3 adapters × paired seed; rungs 16k / 32k / 64k / B\* | H2, curves |
| L-C26 | — | Qwen2.5-7B at C26 settings | think 256, JSON 5,632, temperature 0 | Q3 |
| L-free | L-C26 | output cap removed (to 32k) | — | Q3 |

**Star recipe search** (exploratory, DEV only). Reference R0, as in §4.4: 4k examples, real TRAIN only. Each arm differs from R0 in **one** factor:

| Arm | Change from R0 |
|---|---|
| S2 | 2k examples |
| S3 | 8k examples |
| S4 | learning rate 5e-5 |
| S5 | learning rate 2e-4 |
| S6 | 20% synthetic, **replacing** real examples at a fixed 4k |

S1 (RFT) is dropped.

**Default scope: trimmed star = R0 × 3, S3, S5, S6 (D-23).** S2 and S4 are the arms least likely to clear 2 SE [O2-r2-B5, O3-r2-D3]. Keeping them is Oliver's option (+≈1.9 days with serialized training, §4.7). The counter below lists the full star; with the trim, decisions 3 and 5 are not used.
- **Seeds.** R0 has 3 training seeds, trained **sequentially on the single train slot** (v4, VŠE one-fine-tune rule; §4.6). Training seeds control initialisation and data order; the data sample is fixed.
- **Selection.** At B\* on DEV, 300 cases × 2 draws. Each arm is compared with the **mean of R0's 3 seeds**, using SE² = SE²_case + (4/3)·σ²_train. Because 3 seeds give only 2 degrees of freedom, σ_train := max(σ̂_train, 2 pp). A level is promoted only if it beats R0 by ≥2 SE [O3-r2-A].
- **Expected outcome, stated up front.** With σ_train included, the SE is ≈3.8 pp. The power to promote an arm that truly gains 5 pp is therefore only ≈25%, and R\* = R0 is the most likely result. This is why star scope is an Oliver decision (D-23).
  - **Tie-break:** if both levels of one factor pass, take the larger effect; if they are equal, take the cheaper.
  - **Fallback:** if every arm, including R0, trips the kill criteria, escalate to Oliver.
- **Confirmation (only if R\* ≠ R0).** A **declared-combination** arm type in G5. R\* is trained with three fresh seeds, which also become the T adapters. They are compared once against R0 (its 3 seeds) and base at B\* on **DEV2**, with fresh draws.
  - **Rule:** R\* is kept if its mean exceeds R0's on DEV2. Otherwise T = R0.
  - The same run measures σ_d.
  - Cost: ≈40–110 GPU-h (§4.5). **[v4: inconsistent with §4.5 (0/0/140). The bottom-up count is 188–236 GPU-h and +5.5–6.9 days on 2 GPUs (§4.7); re-priced after P1]**
- **The R\* vs R0 comparison is labelled exploratory and multi-factor.** H2 (T vs base) differs only in weights.
- **DEV-decision counter**, machine-enforced, cap 10, with **9 used** [O3-r2-C6]. Calibration no longer exists for real data, and N_H2 is fixed. The decisions are:
  1. A
  2. B\*
  3–7. S2–S6
  8. star selection
  9. DEV2 confirmation (or the floor/ceiling branch)

  These do not count as DEV decisions: MTP adoption (decided on **PILOT** before P1) and the DEV smoke tests (gold-free: parse, schema and loop checks only).
- **Kill criteria** (applied by the watchdog plus the orchestrator, as sha-pinned scripts). They apply **only to training arms, at their decision rung**. H1's base rungs are exempt, and a parse failure there is simply a failure [O3-r2-C4]:
  - parse-ok below its per-rung threshold on DEV (≥90% at ≥32k; ≥60% at 8k/16k; D-17);
  - output byte-identical to the parent on a weights arm;
  - loop rate > 30%;
  - star arm > 2 SE below R0 after its first evaluation;
  - any detected leak;
  - no matching matrix row;
  - **failed DEV smoke test** (≥100 DEV cases under the exact TEST config before any TEST queueing). [O3-§2.4]

---

## 6. Evaluation and statistics
- **Evaluator E-C27.**
  - Implementation A: Claude.
  - Implementation B: GPT, written in a **separate repo with no access to A**.
  - ≥300 fixtures, with 100% agreement on fixtures and DEV.
  - The sha is frozen at G1.
- **Re-implementation of all DEV decision rules.** B\*, star selection, kill criteria, the TEST fill and the split-balance gate are re-implemented by the other model family **before G4a and G4b**, not only the primary test at the end. [O3-minor, O4-M5]
- **Only integrity checks that do not need gold** may run on TEST outputs before G6.
- **G7 sample** is stratified by HMAC across sources and surfaces: 8 cases. The real control for gold errors is the 100% round-trip invariant.

---

## 7. Blinding, secrets and repos (cloud-only; redesigned for GitHub Free in v4) [O4-F2/F3, M1, M6; Δ4]

### 7.1 Repos and the trust anchor
**GitHub Free facts for private repos** (GitHub docs, re-checked 23 Oct 2026):
- no environments, environment secrets or deployment-branch rules;
- no required reviewers or wait timers (also absent on Pro and Team; public repos only);
- no protected branches, rulesets or CODEOWNERS enforcement;
- no organisation secrets;
- **2,000 Actions minutes/month** per account, pooled across all private repos, with Linux jobs billed per job rounded up to the minute;
- 500 MB Packages/Artifacts storage;
- 120 Codespaces core-hours/month.

The plan is unverified (D-19′). The probe reads it.

**Consequence.** On Free, anyone with write access to a private repo can push to `main`. Any workflow that a push can trigger can read that repo's secrets. v4 therefore draws its trust from **one Oliver-pinned sha, recorded only by Oliver-dispatched vault workflows**, and puts **no secret in any repo that an agent or the Cursor GitHub App can write to**.

| Repo (all private) | Purpose | Who can write | Cursor app | Actions |
|---|---|---|---|---|
| `c27-lab-oliver/c27` | code, configs, SAP, ledger, aggregate results | role agents (`c27-bot` / Cursor app) on role branches; `main` is only a mirror of the pin | installed | **disabled** (repo setting) |
| `c27-lab-oliver/c27-evalB` | evaluator B | evaluator-B agent | installed | disabled |
| `c27-lab-oliver/c27-ops` | job queue (leases), requests from agents, heartbeats, digests, collected reviews | Hub supervisor (`GH_OPS_TOKEN`), orchestrator, `c27-ctl` | installed | disabled |
| `c27-lab-oliver/c27-review` | immutable review packages (pinned sha + planted-defect copy) | `c27-ctl` only (`REVIEW_PUSH_TOKEN`) | installed (read for reviewers) | disabled |
| `c27-ctl-oliver/c27-ctl` | **automatic control plane:** cron `tick`, `launch-agent`, `hub-lifecycle`, `verify-and-enqueue`, G2/G3 intersection, blocklist builder, review packaging and collection | **Oliver only** (sole collaborator) | **not installed** | enabled |
| `c27-ctl-oliver/c27-vault` | **salts, gold key, pin, ff-merge, TEST mode, scoring, disclosure** | **Oliver only** (sole collaborator) | **not installed** | enabled; `workflow_dispatch` only |

**Vault (dispatch-only).**
- Every vault workflow is `on: workflow_dispatch` only, with no `push`, `schedule` or `repository_dispatch` trigger.
- Every job is guarded by `if: github.actor == 'oliversl1vka' && github.triggering_actor == 'oliversl1vka' && github.ref == 'refs/heads/main'`.
- Because Oliver is the sole collaborator and the Cursor app is not installed, **only Oliver can press "Run workflow"** (web or mobile). The press is the approval, and GitHub records it server-side.
- **No token able to dispatch vault workflows exists outside Oliver's own login.** The one PAT owned by Oliver for automation (`CTL_DISPATCH_TOKEN`) is fine-grained and scoped to `c27-ctl` only. Its actor would be `oliversl1vka`, so the probe must show that it gets 403/404 on the vault (D-34).

**The pin replaces branch protection.**
- `ff-merge` lives in the **vault** (Oliver dispatches; D-25). It fast-forwards `c27/main` to a reviewed sha. It refuses anything that is not a fast-forward and never force-pushes.
- If any of `.github/`, `gates/`, `sap/`, `spec/` or `vault-src/` changed, it prints the diff summary and requires the input `ack_protected_paths=true`. This replaces CODEOWNERS.
- It then writes `pins/c27.sha` into `c27-ctl` and the vault variable `PINNED_C27_SHA`. It does this with `PIN_WRITE_TOKEN`: contents write on `c27-ctl` only, held only in the vault.
- Every secret-holding or signing job, in ctl or in the vault, checks out `c27` **at that pin**. It never uses `main` HEAD or a PR head.
- `c27/main` ≠ pin is detected by `tick` and is a **P0** (unauthorised push or history rewrite). Nothing on an unpinned `main` is ever executed with a secret.

**Trusted checks move out of agent repos.** Actions are disabled in every repo an agent can write to. This blocks secret exfiltration through new workflows and stops an agent-written workflow from burning the shared minute pool.
- Agents run unit tests in their own cloud VMs. Those runs are a convenience, not evidence.
- Evidence is `c27-ctl/verify-and-enqueue`. It takes gate scripts from the pinned sha and candidate code from the requested sha, then checks branch-prefix path allowlists, the per-role SSH commit signatures and the pinned test subset.
- Only then does it sign a job spec (pre-G4b: CI-green `staging` shas; from G4b: the pin only, v3 §7.4).

**Requests without agent credentials.**
- Agents never hold a token for ctl or the vault. They write signed request files to `c27-ops/requests/`.
- The Hub supervisor polls `c27-ops` every 10 min and dispatches the matching ctl workflow with `CTL_DISPATCH_TOKEN` (`actions: write` on ctl only; stored on the Hub in an env file with mode 600).
- ctl workflows treat every input as untrusted and schema-validate it.
- The `tick` cron is the fallback dispatcher, for when the Hub is down.

**Optional (D-19′).** If Oliver already has, or claims, GitHub Education (Pro), then on `c27`: branch protection, CODEOWNERS and `main`-only environments are re-enabled as **extra** layers, and the ops secrets can move into `main`-restricted environments. Pro gives 3,000 min. Required reviewers stay unavailable on private repos even on Pro, so the vault's dispatch-is-approval design is kept either way.

### 7.2 Secrets matrix (Actions repo secrets in Oliver-only repos; never committed; never printed)
| Secret | Stored in | Scope | Expiry / rotation |
|---|---|---|---|
| `SALT_SPLIT`, `SALT_TEST_SAMPLER`, `SALT_STRESS` | vault repo secrets | generated inside a vault workflow (nobody sees them); escrowed encrypted to Oliver's age public key; the ciphertext is committed to the vault | disclosed at G8 by `disclose-salts` |
| `GOLD_KEY` | vault | decrypts gold only inside `score-test` | escrowed; disclosed at G8 |
| `TESTMODE_WORKER_PUBKEY` | vault variable | pinned by Oliver at G4b | Oliver only |
| `PIN_WRITE_TOKEN` (fine-grained: contents write on `c27-ctl`) + `C27_FF_TOKEN` (contents write on `c27`) | vault | `ff-merge` only | rotated at G4b; revoked at G8 |
| `VAULT_DATA_READ` / `VAULT_DELIVER` | vault | read-only HF data; write ciphertext to `c27-ops` | revoked at G8 |
| `COSIGN_KEY` (G2/G3/G5 receipts, job-spec signatures) | ctl | signs only from pinned-sha gate code | rotated at G8 |
| `CURSOR_API_KEY` | ctl | `launch-agent` only | rotated monthly; revoked at G8 |
| `HUB_API_TOKEN` (JupyterHub `servers` scope, no `access:servers`) | ctl (default; D-16′) | `hub-lifecycle` only | expires at G8 |
| `C26_READ_TOKEN` | ctl | blocklist builder job only | revoked after the blocklist is built |
| `REVIEW_PUSH_TOKEN` (contents write on `c27-review`), `OPS_WRITE_TOKEN` (contents on `c27-ops`), `BUDGET_READ_TOKEN` (Plan read-only for the minute meter, if available; otherwise the run-timing API) | ctl | packaging, collection, budgets | revoked at G8 |
| `CTL_DISPATCH_TOKEN` (fine-grained, `actions: write` on `c27-ctl` only) | Hub supervisor env file (mode 600) | dispatch ctl workflows; **no** contents and no other repo | rotated at G4b; revoked at G8 |
| `HF_TOKEN_RW` (private results/artifacts dataset) | Hub worker env file; Cursor agent secret store **only if the probe shows that agent secrets can be scoped per agent**. Otherwise HF writes go through Hub jobs only | one HF private repo | rotated at G4b; revoked at G8 |
| `GH_OPS_TOKEN` | Hub supervisor | `c27-ops` contents and issues (for P0/P1 pages) | revoked at G8 |
| `GH_AGENT_TOKEN_<role>` (`c27-bot`, one per role) | that role's Cursor agent | `c27` (or `c27-evalB`, or `c27-ops` for the orchestrator) contents and PRs; **no** admin, `workflows`, ctl or vault | revoked at G8 |

**Why encrypted Actions secrets and not committed files.** v3's reasoning is unchanged: committed files are readable by every collaborator, clone and token and stay in history, while Actions secrets are sealed and redacted. On Free, the scoping that environments used to provide comes from **placing secrets only in Oliver-only repos**, where no agent can add a workflow.

**Credentials in agent context.** By default there are none apart from each role's `GH_AGENT_TOKEN`, and `HF_TOKEN_RW` only under the per-agent-scope condition above. Each role signs commits with its own SSH key, and `verify-and-enqueue` checks prefix against key.

### 7.3 Signing and untrusted code [O4-F3]
- **Pinned code only.** Jobs that hold a secret or sign anything run only the pinned `main` sha, never PR-head code. `pull_request_target` is banned.
- **Agent-written code inside the vault runs offline [O4-r2-A].** This covers the sampler, renderer, gold miners, `c27gen-b`, G2/G3 and the evaluator.
  - The vault checks out `c27` at an **Oliver-pinned sha** recorded in a vault variable (no hand copying).
  - Agent code runs in a separate job step **with no network** (network disabled by `unshare -n`), and receives only derived per-family seeds or encrypted inputs, never the salt.
  - Its output is schema-checked before any networked step uploads ciphertext.
- **Escrow is durable.** The age ciphertext of the salts and the gold key is **committed to the vault repo** (ciphertext only; Actions artifacts expire after 90 days), with an offline copy on Oliver's side. It is test-decrypted at the D0 drill. Oliver keeps his age key offline (paper or a password manager) and never in any repo.
- **Cursor GitHub App.** Its permissions are checked at the probe. It is installed only on `c27`, `c27-evalB`, `c27-ops` and `c27-review`, **never on `c27-ctl` or `c27-vault`**. Because Actions are disabled in those four repos, a `workflows` permission could neither expose a secret nor burn minutes (v4).
- **"Pinned `main`" in this section and in §7.4 means the Oliver-pinned sha** (`pins/c27.sha`, written by the vault `ff-merge`), not `main` HEAD (v4).

### 7.4 TEST mode (from G4b) [O3-F1, O4-M1]
**Before G4b: a worker input allowlist [O5-r2-A].** The worker accepts only CI-signed specs whose case hashes appear in a PILOT, DEV, DEV2, TRAIN or synthetic-PILOT manifest. Agents therefore cannot run self-sampled cases from HOLD families on the GPUs. The G4b reviewers audit the `c27-ops` job log for any violation.
- Loop-abort review samples come from **DEV only**.
- TEST integrity checks run *inside the worker* and report aggregates only.

1. **From G4b, no agent holds any Hub credential** [O4-r2-A]. Oliver revokes the agents' HF token, and the Hub token (if D-16 put one in agent context). Server lifecycle runs only through the pinned Actions workflow.
   - The supervisor runs only an **Oliver-merged `main` sha recorded in the vault**, T training included. `staging` auto-merge is suspended for runner code.
   - The worker's age private key lives on the Hub disk with mode 600, so it survives culls. It is the residual risk disclosed in T34.
2. The TEST worker on the Hub generates an age keypair. Oliver pins its public key in the vault.
3. `materialise-test` encrypts the TEST prompts to the worker key.
   - The worker decrypts them in memory only.
   - Outputs are encrypted to the vault key.
   - Only ciphertext sha256 values are committed to `c27-ops`.
4. Agents see job status, timing and token counts only. They see no text.
   - **TEST checkpoints** (the token-id prefixes from §4.2) are encrypted to the worker key and deleted once the output is sealed [O3-r2-C7].
   - In TEST mode the supervisor runs **only pinned job types at the pinned `main` sha**, and all other (DEV and pilot) jobs pause until G6. vLLM request logging is asserted off.
   - STRESS cases are generated only inside `materialise-test` [O1-r2].
   - The Infra token is scoped to JupyterHub `servers` (lifecycle) **without `access:servers`**. This removes the "attach to the worker" residual risk where the Hub supports the scope; the probe checks it [O1-r2].
5. `score-test` (at G6, dispatched by Oliver) decrypts, scores with the frozen evaluator sha, writes the scores, sets `scored.lock` under a concurrency group, and RFC-3161-timestamps the score-file hash.
6. **G7:** gold and outputs for the 8 sampled cases are encrypted to Oliver's age key. He checks them in a vault Codespace.

**T34 rewritten.** Before G4b, no TEST prompt exists anywhere. After G4b, the prompts exist only as ciphertext and in the TEST worker's memory. An agent with server-lifecycle rights could still, in principle, attach to the worker process. That residual risk is procedural, and it is disclosed together with the fact that all decisions were frozen beforehand.

---

## 8. Gates (async with pre-approved criteria)

### Automatic gates (CI; Oliver may veto within 24 h)
These gates are G2, G3, G5, split-balance, evaluator fixtures, DEV smoke tests and the budget rule.
- **Veto:** the affected artifacts are quarantined and cannot enter G4a, G4b or G6. Other work continues.
- **Failure:** the affected lane halts and the failure is escalated.

### Human gates
While a human gate waits, only its dependants wait.

| Gate | Oliver | Blocks |
|---|---|---|
| **Probe** (pre-G0) | approves running the infrastructure probe (VŠE written permission obtained 22–23 Oct: one fine-tune at a time) | G0 |
| **G0** | approves the plan, the pass-criteria table, budgets and decisions | everything |
| **H0** | P-stack numbers and model | **all training** and GPU evaluation (data and evaluator lanes continue) |
| **G1a / G1-data** (D0–D1) | task, render and parser spec, normaliser and synonym rules (frozen **before families are built**); exact pseudo-code of the D-17 criteria, whose script shas are pinned here | family building, case sampling and rendering |
| **G1-eval** | evaluator sha; canaries; scratchpad format | DEV scoring [O4-r2-C2] |
| **H1a** | licence table, C26 lists, near-miss review, D-15 | `assign-split` and any TRAIN use |
| **H1-render** (D2, ≈45 min) | 10 rendered DEV examples shown beside raw records (2 per source type); **neighbour review**: the closest TRAIN neighbour for 20 DEV cases (hashes plus a ≤10-row snippet, in the vault Codespace) | **star TRAIN rendering and all training on real data** [O1-r2-B, O1-r2-C2, O5-F4] |
| **H1-solve** | 15 hand-solved small-gold DEV cases, timed | G4a |
| **G4a** | SAP-A | star training uses DEV (already allowed); blocks TEST nothing yet |
| **G4b / H3** | R\*, SAP-B; dispatches `materialise-test`; TEST mode | all TEST work |
| **G6** | dispatches `score-test` | scoring |
| **G7 / H5** | recomputes ≥3 headline numbers from raw files; checks 8 cases | results memo |

**Response targets.**
- Oliver answers within 12 h at any hour; the watchdog re-pings at 24 h.
- **Away mode:** with prior notice, DEV jobs and **already-materialised TEST jobs** run, so the GPUs do not idle [O4-r2-C4].
- **D0 drill:** a P0 test alert must reach Oliver's phone.

### Two kinds of "independent work" while a gate waits
- data, evaluator and SAP lanes;
- PILOT, DEV and star jobs.

---

## 9. Operating model

### 9.1 Roles, agents and models
**Model ids.** Ids are taken from `cursor-agent --list-models` as of 21 Oct 2026. Cloud agents use the same catalog. At Day 0 the Infra agent verifies each id through the Cursor Cloud Agents API. A substitution is allowed only within the same family and tier, and it is logged and reported to Oliver.

**Rules.**
- **Separation of duties:** builder and validator always come from different model families.
- **Gate reviews:** each gate gets one Claude and one GPT reviewer.
- **Planted defects:** every review package contains a planted defect, placed **only in the review copy**. CI checks that the merged tree equals the reviewed tree minus the defect. A review that misses it is void and is re-run (P1).
- **How reviewers run (v4, Δ6): read-only Cursor cloud agents on a pinned, immutable package.** This replaces `cursor-agent -p` inside Actions, which would cost ≈30–60 Actions minutes per review **[assumption]**.
  1. *Pinned input.* `c27-ctl` builds the package: the candidate or pinned `c27` sha plus the planted-defect review copy. It pushes the package as a new branch `pkg/<gate>/<n>` to `c27-review` and records the commit and tree hash in `c27-ops`. It never force-pushes. Each reviewer must quote that sha and tree hash in its verdict, or the review is void.
  2. *Launch.* `launch-agent` starts **two separate cloud agents at the same time**, one Claude and one GPT, on that ref. Both get a fixed, versioned prompt template that contains no other reviewer's output and no row-level data. Neither gets attached secrets (no HF token; see §7.2).
  3. *Read-only, enforced and not just requested.* The verdict is collected from the agent's final message through the Cloud Agents API. The probe must confirm that this endpoint exists. The fallback is a single `verdict.md` on the agent's own branch in a per-family review repo.
     - When the run completes, ctl checks that the reviewer created **no commit, branch or PR** in any repo where the app is installed (`c27`, `c27-evalB`, `c27-ops`, `c27-review`). Any write voids the review (P1).
     - A reviewer write can never take effect anyway. It has no role signing key, so `verify-and-enqueue` rejects it. It cannot reach ctl or the vault (app not installed). `main` ≠ pin raises a P0.
  4. *Independence.* Each reviewer gets a fresh context and comes from a different model family. Both run concurrently, and **neither verdict is written anywhere readable until both runs have ended**; ctl then commits both to `c27-ops/reviews/` in one commit. Each must catch the planted defect on its own, and dissent goes to Oliver.

| Role | Agent type | Model id | Effort tier | Validated by |
|---|---|---|---|---|
| Orchestrator, routine 4-h tick (6-h in TEST mode) | Cursor cloud agent, launched by ctl `tick` | `claude-sonnet-5-5-high` | **routine** | Oliver (digest); `tick` |
| Orchestrator, P0/P1 triage and re-baselines (post-probe, H0, P1) | cloud agent, event-launched | `claude-opus-5-5-high` | build | Oliver |
| Watchdog | deterministic: Hub supervisor checks every 10 min + ctl `tick` dead-man every 2 h; samples 20 loop aborts per **DEV** arm for the Statistician | — | — | Orchestrator |
| Infra, routine (queue, job specs, supervisor ops) | cloud agent | `gpt-5.6-sol-high` | build | `claude-opus-5-5-xhigh` review of any security-relevant diff |
| Infra, security code (`vault-src`, ctl workflows, mutex, TEST mode) | cloud agent | `gpt-5.3-codex-xhigh` | **top** | `claude-opus-5-5-xhigh` + Oliver (ff-merge with `ack_protected_paths`) |
| Data builder A (DSLD/FDC) | cloud agent | `gpt-5.6-sol-high` | build | Data validator (Claude) |
| Data builder B (OpenML/UCI) | cloud agent | `claude-opus-5-5-high` | build | Leakage auditor (GPT) re-implements B's family keys |
| Leakage auditor (G2, canaries, blocklist, P5, adversarial leak hunt) | cloud agent | `gpt-5.6-sol-xhigh` | **top** | Data validator re-implements family keys and G2 |
| Data validator / datasheets / split-balance | cloud agent | `claude-opus-5-5-xhigh` | **top** | Leakage auditor cross-checks |
| Evaluator A | cloud agent | `claude-opus-5-5-high` | build | must agree with B on ≥300 fixtures and DEV (100%) |
| Evaluator B (separate repo) | cloud agent | `gpt-5.6-sol-high` (v3: `gpt-5.3-codex-xhigh`) | build | must agree with A |
| Trainer / GPU runner (job specs; Hub via ctl until G4b, then Infra only) | cloud agent | `gpt-5.6-sol-high` (v3: `gpt-5.3-codex-xhigh`) | build | `claude-opus-5-5-xhigh` code review of training/serving code; G5; post-run checks |
| Statistician (SAP, power, analysis) | cloud agent | `claude-opus-5-5-xhigh` | **top** | `gpt-5.6-sol-xhigh` re-implements every DEV rule and the primary test |
| Gate reviewers | read-only Cursor cloud agents on a `c27-review` package (above) | `claude-opus-5-5-max` + `gpt-5.6-sol-xhigh` | **top** | planted-defect check; dissent goes to Oliver |
| Writer (drafting) | cloud agent | `claude-opus-5-5-high` | build | `gpt-5.6-sol-xhigh` number check against raw files (**top**); Oliver |

**Tier rules (Δ7).**
- **Top** (max/xhigh) is used only for gates, leakage, statistics, the final number check and security-relevant code.
- **Build** (high) is used for builders.
- **Routine** is used for the scheduled orchestrator tick.
- v4 names only ids seen in `cursor-agent --list-models` on 21 Oct 2026. If the probe lists cheaper effort variants of the same models (for example a `-medium` tier), routine and build roles may move down **only** with a logged, reported change. Top roles never move down.
- Switching Evaluator B and the Trainer from `gpt-5.3-codex-xhigh` to `gpt-5.6-sol-high` is a deliberate re-tiering, disclosed here. Both remain GPT-family, so separation of duties is unchanged.

**Cloud-agent workload estimate** (number of launches, not dollars) **[assumption: derived from the lane plan in §10; re-measured on D0–D1]:**

| Phase | Days (2 GPUs) | Orchestrator | Builders (data A/B, eval A/B, infra, trainer, writer) | Top-tier roles (leakage, validator, statistician, re-implementation) | Gate reviewers (2 per package, + re-runs) | ≈ runs/day | ≈ runs/phase |
|---|---|---|---|---|---|---|---|
| D0–D3 (data, pilots, G1a, H0a/b, G2/G3, G4a) | 4 | 6–8 | 8–10 | 4–5 | 4 (≈7 packages + ≈2 re-runs) | 22–27 | ≈100 |
| D3–D11.6 (star, selection, G4b) | ≈8 | 6–7 | 2–3 | 1–2 | ≈0.5 (G4b, smoke) | 9–12 | ≈85 |
| D11.6–D25 (TEST mode) | ≈13.5 | 4 | 0–2 | 0–1 | — | 5–7 | ≈80 |
| G6–G7 | ≈1–2 | 4 | 2–3 | 3 | 2 | ≈12 | ≈20 |
| **Campaign** | ≈26 | | | | | | **≈285–300, of which ≈65 top tier** |

The five plan validators for this planning phase ran with `cursor-agent` on the box, as Oliver instructed. During execution all reviewers are cloud agents.

### 9.2 Infrastructure
- **Hub supervisor.** One flock-guarded supervisor per user server, auto-started from `~/.jupyter/jupyter_server_config.py`.
  - It kills stale GPU processes at start.
  - It runs one persistent vLLM server per GPU, or a trainer **on the train slot only** (GPU-A, one training job globally; mutex in §4.6).
  - It pulls jobs from `c27-ops` using leases with fencing tokens: the first committed output wins, and duplicates are logged but never scored.
  - **Signed enqueue [O4-r2-A].** Only `c27-ctl/verify-and-enqueue`, running pinned-sha gate scripts, writes job specs (v4). Each spec carries the job type, model sha, adapter sha, rung, case-batch ids, priority and GPU affinity (one model per GPU at a time, since weights are merged). The workflow signs the spec with the G5 key, and the supervisor verifies the G2/G5 signatures before running it.
  - Agent launches likewise go through `c27-ctl/launch-agent`, because `CURSOR_API_KEY` exists only in ctl. Agents request launches and enqueues via `c27-ops/requests/`, and the supervisor dispatches the ctl workflows with `CTL_DISPATCH_TOKEN` (v4, §7.1).
  - **Culling.** A keep-alive (VŠE-approved) runs, and the supervisor auto-restarts through the lifecycle workflow. It dispatches a planned restart before the max server age. An unplanned cull is caught by `tick` within ≤2 h (v4). In TEST mode the restart actor is that workflow, never an agent [O4-r2-A].
  - It writes local heartbeats and pushes a status summary every 10 min.
- **Pull-only fallback.** If cloud agents cannot reach the Hub API (probe), the worker opens every connection itself. A server restart then needs Oliver's click (a P1 page).
- **Pinned environment.**
  - Spawn profile and GPU type are pinned.
  - A locked venv lives on persistent disk.
  - Every job logs its environment fingerprint.
  - R0 and all star arms share one code sha; any patch re-runs them.
- **CPU-heavy data work** (downloads, nauty, MinHash) runs on the Hub's CPUs or on cloud-agent VMs.
  - Artifacts go to a private HF dataset.
  - Only aggregates and hashes go into git.
  - No restricted row-level data appears in prompts to reviewer agents.

### 9.3 Monitoring cadence
| Who | Cadence | Checks |
|---|---|---|
| Hub supervisor | continuous; status every 10 min | leases, GPU utilisation, preemptions, disk |
| Watchdog (v4: Hub supervisor every 10 min + ctl `tick` dead-man every 2 h) | 10 min / 2 h | supervisor status age (supervisor self-alerts; `tick` alerts at > 2 h), queue depth (≥24 h kept), kill criteria, G5 refusals, train-process count (must be ≤1), `main` = pin, budgets (Actions minutes at 1,300 / 1,600; Cursor runs vs estimate; storage at 50% / 80%) |
| Orchestrator | every 4 h (6 h in TEST mode), and within ≤2 h of a P0/P1 issue (v4: `tick` cadence) | progress against the capacity schedule; re-plans queue priorities; pinned digest issue |
| Gate reviewers | per gate package | — |
| Oliver | digest about every 12 h (≈10 min); gates | — |

**Queue priority classes:**
1. critical-path jobs;
2. TEST-mode jobs;
3. DEV fills;
4. pilots and continuations.

### 9.4 Escalation rules
- **P0 (halt everything and page Oliver):**
  - detected leak (stop rule);
  - secret exposure;
  - TEST plaintext outside the worker;
  - force-push or history rewrite;
- **P1 (lane halts; orchestrator triage within 1 h):**
  - a planted-defect miss: the review is void and re-run [O4-r2-C4];
  - kill criterion;
  - G3 or G5 failure;
  - evaluator disagreement;
  - projected budget overrun;
  - the supervisor stays silent **after its automatic restart has failed**. A routine cull plus a successful restart is P2 [O4-r2-C4].
- **P2 (digest):**
  - throughput below 70%;
  - a Hub restart;
  - retries.
- **Two-strike rule:** the same P1 twice in one lane becomes a blocking human gate.

---

## 10. Day-by-day schedule (v4: serialized fine-tunes, concurrent inference)

Day 0 is the day of the G0 approval. Times are elapsed days (t). The table shows the **typical scenario on 2×L40S without tiered serving, trimmed star, R\* = R0**. GPU-A is the single train slot; GPU-B is inference only. Arithmetic is in §4.7. With ≥4 GPUs the star phase barely shortens (it is training-bound), while the TEST block halves. The schedule is re-baselined after the probe, H0 and P1, and D-33 is evaluated at the post-P1 re-baseline.

| t (days) | Lane A: data (cloud agents / Hub CPU) | Lane E/S: evaluator, stats | GPU-A (train slot) | GPU-B (inference) | Gates / validations | Outputs |
|---|---|---|---|---|---|---|
| pre-G0 | — | — | — | — | **Probe** (Infra `gpt-5.3-codex-xhigh`, ≈1–2 h; no data, no GPU job; §0.14 + v4 items below) | probe report |
| 0–1 | Oliver creates the 6 repos, disables Actions in the 4 agent repos, adds the ctl and vault secrets and disables workflows on other private repos (D-35); vault generates salts; escrow committed and test-decrypted (D0 drill, including a P0 page); Data A/B start downloads and licence snapshots; parser/normaliser draft | Evaluator A/B start | **P-stack** incl. 50-step training + the train/infer interference check | P-stack serving: vLLM 262k, tiered serving, budget forcing, token-id resubmission, merge parity, GDN fast path, c(L) | **G1a** (Oliver ≈1 h); reviewers on P-stack | P-stack report; G1a |
| 1–2 | families (both implementations), blocklist job (ctl), P5/P5-T, P-acq | fixtures ≥300; A = B; canaries | P3 (training memory and throughput) on synthetic data | P0/P2 on synthetic `c27gen`; MTP test | **H0a**; P-acq go/no-go; family cross-check | family table; P-acq report |
| 2–3 | **H1a** (Oliver ≈2–3 h) → `assign-split` (vault) → balance gate → sampler → G2/G3 (Hub manifests + ctl intersection) → **H1-render + neighbour review** (Oliver ≈45 min) | SAP-A draft; null simulation; DEV-rule re-implementation | P2/P3 re-check on real PILOT | **P1** on DEV (300 × 2 to 131k) | H1a; G2/G3 auto; **H0b** | allowlists; DEV/DEV2 cases |
| 3.0 | TRAIN rendering (R0, S3, S5, S6) | B\* from P1; SAP-A dry run | **R0-s1** starts | P1 completes; contamination probe | **H1-solve**; **G4a** (Oliver ≈3 h on D2–D3 in total, as agreed) | SAP-A |
| 3.0–9.6 | RESERVE checks; datasheets final | star selection code; power code | R0-s1 → 3.94, R0-s2 → 4.88, R0-s3 → 5.82, S3 → 7.71, S5 → 8.65, S6 → 9.59 (112 GPU-h, serial) | DEV evaluations at B\* as each adapter lands: R0-s1 3.94–5.12, R0-s2 –6.29, R0-s3 –7.47, (contamination/P1 tail fill 7.47–7.71), S3 7.71–8.88, S5 8.88– | kill criteria; env-fingerprint check per run | star outputs (unscored until G4a rule allows) |
| 9.6–10.4 | — | — | S6 evaluation (shared) | S5 and S6 evaluations finish (28 GPU-h on both) | — | star results |
| 10.4–11.6 | — | selection rule + GPT re-implementation | merged T weights (R0×3); **DEV smoke on the exact TEST config** (20 GPU-h, gold-free) | DEV smoke (shared) | **G4b / H3** (Oliver); `materialise-test` + STRESS in the vault; **TEST mode on**; `g2g3-test` | SAP-B; TEST ciphertext hashes |
| 11.6–25.1 | — | analysis code final; G7 sample frozen | TEST inference (both GPUs; no training unless a seed k+3 retrain is needed, which then takes GPU-A ≈0.94 d) | TEST base, T, relabelled, L-arms: 458 GPU-h in HMAC-rank order | gold-free integrity checks; budget rule | ciphertext outputs |
| 25.1 | — | — | — | — | **G6** (Oliver dispatches `score-test`) | scores; `scored.lock` |
| 25.1–26.1 | results memo (Writer; number check `gpt-5.6-sol-xhigh`) | frozen analysis + re-implementation | — | — | **G7 / H5** (Oliver ≈2 h) | results memo |

**R\* ≠ R0 branch:** between t ≈ 10.4 and G4b, three R\* seeds train serially on GPU-A (2.8 d for S5/S6, 5.6 d for S3), while GPU-B runs DEV2 base and R0×3. G4b moves +5.5 or +6.9 d (§4.7), and D-33 and reductions 1 → 5 apply.

**Critical path:** probe → G0 → P-stack + G1a → families + H0a → H1a → split → H1-render → P1 → B\* → G4a (t = 3) → **serial star training (6.6 d, hard floor)** + last evaluation (t = 10.4) → G4b with smoke inside (t = 11.6) → TEST block (t = 25.1) → G6 → G7 (t ≈ 26.1).

| Configuration (one fine-tune at a time throughout) | G7 at |
|---|---|
| Typical, 2×L40S, trimmed star | **≈26.1 d** (26.7 without the smoke re-placement) |
| + tiered serving validated | ≈21–23 d |
| Typical, ≥4 GPUs | **≈18.8 d**; ≈16–17 with tiered serving; ≈15.6 if D-32 allows 2-GPU data-parallel training |
| No star (D-23 / D-33) | 2 GPUs ≈22.3 d; ≥4 GPUs ≈15.0 d |
| Full star | +1.9 d (2 GPUs) / +1.4 d (≥4) |
| R\* ≠ R0 | +5.5–6.9 d (2 GPUs) / +3.1–5.9 d (≥4) |
| High scenario, 2 GPUs | ≈40–42 d before reductions, ≈30–36 after → D-4 or no star |

Writing the ≤12-page paper adds ≈3–5 d and overlaps G6/G7.

**v4 probe additions (numeric go/no-go):**
- the GitHub plan as reported by the API (Free assumed);
- Actions disabled in the 4 agent repos, and agent and app tokens cannot re-enable them;
- whether the Cursor app has `workflows` permission (reported; harmless once Actions are disabled);
- `CTL_DISPATCH_TOKEN` can dispatch a ctl no-op and gets 403/404 on the vault;
- the vault actor guard rejects a non-Oliver dispatch;
- the Cloud Agents API returns the final message, and agent secrets can be scoped per agent;
- a train-slot mutex dry run with a dummy CPU "train" spec: a second spec is refused;
- the number of GPUs, and whether one server sees ≥2 of them at once;
- the minute meter is readable (billing or run-timing API);
- Oliver's Cursor plan tier and included usage (Oliver reports it).

No data, no model and no GPU training are involved.

---

## 11. Budgets (v4: $0 beyond the paid Cursor subscription; approved at G0)

### 11.1 GitHub Actions (Free: 2,000 min/month, spending limit **$0**)
With a $0 limit, Actions can never bill. When minutes run out, workflows simply fail until the monthly reset. The budget therefore has to protect the vault. Planned per 30 days, Linux runners only (macOS and Windows multipliers are banned), with every job given `timeout-minutes` **[run lengths are assumptions, re-measured in week 1]**:

| Workflow | Repo | Trigger | Runs / 30 d | min/run (billed) | Minutes |
|---|---|---|---|---|---|
| `tick`: dead-man (heartbeat age, `main` = pin, Actions-disabled check, minute meter); launches the routine orchestrator on every 2nd tick | ctl | cron every 2 h | 360 (180 with launch) | 1 (2 on launch ticks) | 540 |
| `launch-agent` (event, builder and reviewer launches; ≈120 of the ≈290 runs in §9.1, the rest via `tick`) | ctl | dispatch | ≈130 | 1 | 130 |
| `hub-lifecycle` (planned restart before max server age; cull recovery) | ctl | dispatch (supervisor / `tick`) | ≤90 | 2 | 180 |
| `verify-and-enqueue` (trusted checks + job-spec signing; a day's GPU work batched per run) | ctl | dispatch | ≤4/day → 120 | 3 | 360 |
| G2/G3 manifest intersection + 1% re-hash | ctl | dispatch | ≤6 | 15 | 90 |
| C26 blocklist builder | ctl | Oliver dispatch | ≤2 | 15 | 30 |
| Review packaging + collection | ctl | dispatch | ≈40 | 1–2 | 60 |
| **Vault** (salts, escrow drill, PILOT carve, assign-split, canary, materialise-test, g2g3-test, score-test, G7 package, disclose) + `ff-merge` (≈60) | vault | Oliver dispatch | ≈72 | 1–15 | **240 (hard reserve)** |
| CI in `c27`, `c27-evalB`, `c27-ops`, `c27-review` | — | Actions **disabled** | 0 | — | 0 |
| **Planned total** | | | | | **1,630** |
| **Reserve** | | | | | **370 (18.5%)** |

**Guards.**
- `tick` reads the minute meter. At **1,300 used**, it throttles: tick every 3 h, ≤2 enqueue runs/day, review packaging batched.
- At **1,600 used**, it freezes everything except the vault and `hub-lifecycle`, which leaves ≥400 min. The only other way to unfreeze is the monthly reset.
- Workflows on Oliver's other private repos (for example the C26 repo) are disabled for the campaign, because minutes are pooled per account (D-35).
- Artifacts get 1-day retention, since escrow ciphertext is committed rather than stored as an artifact; this stays inside 500 MB.
- **Fallback if minutes run out at G6:** Oliver runs the same pinned `score-test` script in a vault Codespace (free: 120 core-h/month), with `GOLD_KEY` as an Oliver-only Codespaces secret. This is predeclared as equivalent because the evaluator sha and inputs are identical.
- A billing-cycle reset mid-campaign gives extra headroom, but the plan does not count on it.

### 11.2 Cursor (subscription only; no on-demand, no cap needed)
- On-demand / usage-based spending stays **off**, so over-spend is impossible. The risk becomes *running out of included usage*, which stops lanes.
- Workload is ≈285–300 cloud-agent runs over the campaign, ≈65 of them top tier (§9.1). D0–D1 measures usage per run by role and extrapolates. Oliver checks the usage meter at the 12-h digest.
- **Throttle order if the projection exceeds the included usage (D-28′):**
  1. Writer drafting is deferred to after G7.
  2. The routine orchestrator tick goes to every 6 h (8 h in TEST mode).
  3. Build roles move to a lower listed effort.
  4. Last resort: the orchestrator pauses and the deterministic supervisor and `tick` keep the GPUs fed from the pre-signed queue, with ≥24 h of depth kept at all times.
- **Never throttled:** gate reviewers, the leakage auditor, the data validator's re-implementations, the Statistician and its re-implementation, and the vault.

### 11.3 Storage and other
- HF private storage: adapters ≈150–300 MB each; merged weights are rebuilt on the Hub; traces are a few GB of text (v3).
- Hub disk ≥300 GB (P-stack check).
- **OpenRouter: $0.** No frontier arm.

---

## 12. Threat model additions (T36–T54; T50–T54 new in v4)
| ID | Threat | Control |
|---|---|---|
| T36 | Cross-portal mirrors and near-copies of C26 sources | upstream-family blocklist; near-copy list signed by Oliver |
| T37 | Secret leaked by an agent | vault isolation; least-privilege tokens; revocation at TEST mode |
| T38 | Pipeline stalls on a human gate | async gates; independent lanes; away mode |
| T39 | Gold not derivable from the prompt (normalisation mismatch) | normalise before rendering; 100% round-trip invariant |
| T40 | Hidden serving or hardware factor in H2 | merged weights, identical server config, hardware in G5 |
| T41 | Agent code runs with secrets | signing only from pinned `main`; vault sampler copy; no `pull_request_target` |
| T42 | Queue double-runs or lost jobs on culling | leases and fencing tokens; resumable traces; checkpointed training |
| T43 | Correlated reviewer errors | mixed model families; planted defects |
| T44 | Speed pressure skips a check | gates are CI-enforced and cannot be bypassed by the orchestrator; any deviation needs an Oliver PR |
| T45 | Selection bias from the gold-size filter | logged inclusion probabilities; weighted sensitivity; rejection rates reported |

| T46 | Families that are not truly independent (white-label, owner aliases) | owner resolution with GS1; P5-T; adversarial leak hunt; super-family sensitivity |
| T47 | Selective regeneration after crashes | attempt ledger; first complete attempt counts; resume-excluded sensitivity |
| T48 | T learns co-occurrence priors rather than counting | relabelled-REAL control |
| T49 | Automation misfires on expected behaviour (8k forced closes, tiny-case struct collisions) | rung-aware thresholds; struct-collision rule; sha-pinned criteria |
| T50 (v4) | Two training jobs run at once (VŠE breach) | single train slot; three-layer mutex; P0 on count > 1 (§4.6) |
| T51 (v4) | Agent pushes to `c27/main` without branch protection (Free) | trust only the vault-written pin; `main` ≠ pin is a P0; secrets only in Oliver-only repos |
| T52 (v4) | Actions minutes exhausted, so the vault or `score-test` is starved | Actions disabled in agent repos; throttle at 1,300 / freeze at 1,600; 240-min vault reserve; Codespace fallback |
| T53 (v4) | Environment drift across serial star training (≈6.6 d) | per-run G5 fingerprint; mismatch is a P1, Oliver decides the re-run |
| T54 (v4) | Cursor included usage runs out (no on-demand) | run estimate + D0 measurement; throttle order; deterministic supervisor keeps GPUs fed |
| T55 (v4.2) | A cloud agent uses another role's `GH_AGENT_TOKEN_*` (Cursor secrets are account-wide, Δ16) | GitHub-side per-token repo scoping; per-role SSH signatures in `verify-and-enqueue`; probe 9d; token-activity audit at gates |

All 35 earlier threats (T1–T35) still apply.

## 13. Consensus and dissent after the round-2 cross-check

All five round-2 validators (`claude-opus-5-5-max`) returned **approve-with-changes** on PLAN_v5. Every must-fix item they listed is applied in this document (§0, items 25–40). The full log is in `council_opus/DISSENT_LOG.md`.

**Consensus (5/5 or 4/5), adopted:**
- **Reusing the R0 seeds as T when R\* = R0.** O1, O2, O4 and O5 agree. O3 changed its position and now agrees with conditions.
  - The rule is frozen in SAP-A before any star result.
  - All three seeds are used. If any seed trips a kill criterion, three fresh seeds are trained.
  - The same merge-parity and smoke checks apply.
  - The DEV2 confirmation seed is never reused on its own.
  - H2 is worded as a fixed-effects claim about these three adapters, with the recipe chosen on DEV.
  - The rule is extended to the R\* ≠ R0 branch: the three R\* seeds trained for DEV2 become T if R\* is confirmed [O4-r2].
- **Merged weights for both arms; the zero-adapter LoRA server is the fallback** (5/5).
- **No TEST before G4b, and no "isolated early TEST"** (5/5).
- **A permutation-calibrated balance gate instead of SMD/TVD tolerances** (5/5; O1 and O3 withdrew their own round-1 rule).
- **Narrowing "touched" so that DSLD is not purged wholesale** (5/5).
- **Wave 2 off the critical path / out of confirmatory TEST** (O1, O3, O4 and O5).
- **PILOT carved out before the split; neighbour review after the split** (O1–O5).
- **The schedule is longer than 20 days on 2×L40S** (5/5: estimates of 24–27 typical).
- **Fast-forward-only merges** (Oliver's rule) rather than squash (O1, O2 and O3 agree; O4 and O5 point out that the GitHub UI cannot fast-forward, so a mechanism is needed: D-25).

**Open dissent, for Oliver:**
1. **N_H2.** O3 and O5 want N_H2 = N_H1, fixed (adopted). O1 and O2 accept a data-dependent subset (≥800) if it is a sha-pinned formula. The adopted fixed N costs nothing and removes a DEV decision. Oliver may overrule.
2. **Star scope (D-23).** O2 recommends dropping S2 and S4. O3 lays out three options: full, trimmed (S3 + S6) or no star, noting only ≈25% power to promote a true +5 pp arm. The default adopted is trimmed (R0 × 3, S3, S5, S6).
3. **Super-family as the primary analysis (O5 round 1) or as a sensitivity analysis** (O1, O3, O5 round 2, adopted).
4. **Where reviewers run** (O4). v3 adopted `cursor-agent` inside Actions. **v4 moves them to read-only Cursor cloud agents on immutable `c27-review` packages** (Actions-minute budget). Read-only status and independence are enforced by ctl checks (§9.1). This change was not reviewed by the council; the G0 reviewers should check it. The planning-phase council ran on the box, as Oliver instructed.
5. **The stop rule for a TRAIN↔HOLD link found before any TEST output exists (O5, D-26).** Option one: retrain every dependent run (the hard rule; costly under speed pressure). Option two: move the HOLD family to TRAIN and keep the adapters. PLAN_FINAL's rule is option one. The recommendation is option one for any link that touched DEV decisions, and option two only for families that never entered a scored DEV case.

## 14. Decisions for Oliver (v4 status)

Legend: **DECIDED** = Oliver ruled (date). **NEEDS OLIVER** = open. **default** = recommended, adopted on "approve defaults".

| ID | Decision | Status / recommendation |
|---|---|---|
| Probe | Approve the pre-G0 infrastructure probe (≈1–2 h; no data, no GPU job; v4 items in §10) | **NEEDS OLIVER** (go) |
| VŠE | Written permission: 24/7 use, keep-alive, access from cloud services, HF uploads; **one fine-tune at a time**, inference concurrent | **DECIDED** 22–23 Oct |
| D-4 | GPU capacity: 2×L40S (≈26 d typical) or ≥4 GPUs (≈19 d; only inference GPUs help, since training is serial). Automatic trigger if the HF fallback engine is needed or the post-P1 projection exceeds 30 d | **NEEDS OLIVER**: recommend asking VŠE for ≥2 more inference GPUs (assume 2 until the probe) |
| D-7 | Share-alike licences | default: exclude |
| D-13 | Fallback model Qwen3-8B only if 216k is waived | default: keep 216k; escalate to D-4 first |
| D-15 | DSLD purge of labels a C26 model consumed or a C26 report showed; TRAIN-only fallback; re-ask if >5% | default: approve |
| D-16′ | Hub credential: `HUB_API_TOKEN` in `c27-ctl` repo secrets, lifecycle via `hub-lifecycle` only. If Actions cannot reach the Hub: pull-only (Oliver's click for restarts) | default: ctl-only, else pull-only |
| D-17 | Pass-criteria table as sha-pinned pseudo-code | default: approve |
| D-18 | Response target 12 h, re-ping at 24 h; ≈3 h on D2 and D3 | **DECIDED** for D2/D3 (23 Oct); **NEEDS OLIVER**: availability for G4b (≈t 10.4–11.6), G6 (≈t 25), G7 (≈t 26) |
| ~~D-19~~ | ~~GitHub Pro mandatory~~ | **REMOVED** (Free design, §7) |
| D-19′ | Optional: if Oliver has or claims GitHub Education (Pro), add branch protection, CODEOWNERS and `main`-only environments on `c27` as extra layers (required reviewers stay unavailable on private repos) | **NEEDS OLIVER** (optional; nothing depends on it) |
| D-20 | CC-BY-3.0 sources | default: allow with attribution |
| D-21 | TEST size and mix if families run short (floor 800; ±10 pp shift) | default: approve |
| D-22 | Wave 2 | default: drop |
| D-23 | Star scope: full (+1.9 d), trimmed (0), O3 variant without S5 (−1.1 d), none (−3.8 d) | default: trimmed, with D-33 |
| D-24 | Reuse the R0 (or confirmed R\*) seeds as T | default: approve |
| D-25 | Fast-forward merges via an Oliver-dispatched **vault** `ff-merge` that also writes the pin | default: approve; verified at the probe |
| D-26 | Stop rule for a TRAIN↔HOLD link before any TEST output | default: §13 item 5 |
| D-27 | Separate account for `c27-bot` if agent PRs are authored as Oliver | default: approve as contingency |
| ~~D-28~~ → D-28′ | Budgets: **$0 extra**. Actions limit stays $0 with the §11.1 guards (throttle at 1,300, freeze at 1,600, vault reserve 240); Cursor on-demand stays off with the §11.2 throttle order; HF storage | **DECIDED** $0 (23 Oct); default: guards and throttle order as written |
| D-29 | H2 MDE ≈5.6–6.3 pp, above the 5 pp SESOI, reported honestly | **DECIDED** accept (23 Oct) |
| D-30 | Residual T34 risk (worker key on Hub disk) | default: accept, disclosed |
| D-31 | Adult/Mushroom as PILOT-only positive controls; common-formula exemption | default: Adult/Mushroom yes; no exemption unless P-acq shows >5% loss |
| D-32 (new) | Ask VŠE whether one training job spanning 2 GPUs (data-parallel) counts as "one fine-tune". Useful only with ≥4 GPUs (≈−3.2 d) | **NEEDS OLIVER** (one question to VŠE); default until answered: no |
| D-33 (new) | Model-blind auto-switch: if the post-P1 typical projection exceeds 30 d, use no star; otherwise trimmed, with reductions 1 → 5 if R\* ≠ R0 | default: approve |
| D-34 (new) | `CTL_DISPATCH_TOKEN` (Oliver-owned fine-grained PAT, `actions: write` on `c27-ctl` only) held by the Hub supervisor | default: approve; the probe proves it cannot touch the vault |
| D-35 (new) | Disable Actions in the 4 agent repos and workflows on Oliver's other private repos for the campaign | default: approve |
| Info | Oliver's Cursor plan tier and included usage (sizes §11.2) | **NEEDS OLIVER** (information only) |
