# C27 Phase-2 setup steps, v2 (org design, option a). Written 2026-10-23 (CEST)

> **Update 2026-10-25 (plan v4.2 Δ15–Δ18, disclosed):** real names are org `c27-lab-oliver` (c27, c27-evalB, c27-ops, c27-review), org **`c27-ctl-oliver`** (c27-ctl, c27-vault; not the personal account) and bot `c27-bot-oliver`. Steps 1–8 are done. Probe 9c: CTL_DISPATCH_TOKEN PASS (ctl 200/204, contents 403, vault 404); **GH_OPS_TOKEN FAIL (reaches c27, 404 on c27-ops) → regenerate for c27-ops only**. The GPU blocker below is lifted as of 2026-10-25 00:08 (GPU0/GPU2 effectively free; Δ18).


This supersedes the "Phase-2 steps" in PROBE_PHASE1.md. Nothing below has been created yet. **Oliver does every click.**
**Secrets:** paste each token straight into its destination as soon as GitHub shows it. Never put a token in chat, a file in a repo, a screenshot or a shell history. All tokens expire on **2026-12-07**.

> **BLOCKER (Phase 1b, 2026-10-23 18:04 CEST):** 0 of 3 L40S cards are wholly free. A foreign Ollama process holds about 23–27 GB on each card.
> **Every GPU lane (P1, train slot, inference, evaluation) is NO-GO** until VŠE frees two whole cards. Proposed: GPU1 = train slot, GPU2 = inference.
> Steps 1–9 below need no GPU and can go ahead now. Step 10 is gated on this blocker.

## Layout
| Repo (all private) | Owner | Cursor app | Actions | c27-bot role |
|---|---|---|---|---|
| c27, c27-evalB, c27-ops | org **c27-lab** (Free) | installed (these 4 only) | disabled (org policy) | Write |
| c27-review | org c27-lab | installed (read for reviewers) | disabled | **none** (only ctl writes) |
| c27-ctl, c27-vault | **oliversl1vka** (personal) | **never** | enabled (personal 2,000 min) | not a collaborator |

## Steps
**1. Pre-checks (personal account).**
- (a) Settings → Billing and licensing: confirm the **Free** plan and set the Actions budget/spending to **$0**.
- (b) Settings → Applications → Installed GitHub Apps → Cursor → Configure → Repository access → **Only select repositories**. Make sure c27-ctl and c27-vault will never be added there.
- (c) Disable the active workflows listed in PROBE_PHASE1 (D-35).

**2. Create the org.** Profile picture → Your organizations → New organization → **Free** → name `c27-lab` (or whatever name is free) → "My personal account" → Next → skip inviting members.

**3. Org security settings** (org → Settings):
- (a) Member privileges → Base permissions → **No permission**.
- (b) Member privileges → Repository creation → untick both boxes.
- (c) Member privileges → untick forking of private repos (if offered; not doc-verified).
- (d) Actions → General → Policies → **Disable for all repositories** → Save.
- (e) Personal access tokens → Settings:
  - Fine-grained tokens tab → **Allow access via fine-grained personal access tokens**;
  - **Require administrator approval** (the default);
  - Set maximum lifetime: **45 days** (2026-10-23 → 2026-12-07);
  - Tokens (classic) tab → **Restrict access via personal access tokens (classic)** → Save.

**4. Create the 4 repos** in c27-lab: New repository → owner c27-lab → name → **Private** → add a README so `main` exists. Names: c27, c27-evalB, c27-ops, c27-review. In each repo, check Settings → Actions → General shows Actions disabled by the org.

**5. Create the 2 personal repos** (owner oliversl1vka, Private): c27-ctl and c27-vault. Add no collaborators. Then:
- paste `ctl_probe-noop.yml` into c27-ctl and `vault_probe-guard.yml` into c27-vault, under `.github/workflows/`;
- in both repos, Settings → Actions → General → Workflow permissions → **Read repository contents**.

**6. c27-bot.**
- (a) Sign up for the machine account c27-bot (ToS allows one), with its own email and 2FA.
- (b) In c27-lab, go to People → Invite member → c27-bot → role **Member**. Accept the invite as c27-bot.
- (c) In each of c27, c27-evalB and c27-ops, go to Settings → Collaborators and teams → Add people → c27-bot → **Write**. Do not add it to c27-review.
- (d) As c27-bot, go to Settings → Developer settings → Fine-grained tokens → Generate. Use resource owner **c27-lab**, "Only select repositories", expiry 2026-12-07. Every token has no Administration, no Workflows, no Secrets and no Actions permissions (Metadata read is automatic).

| Token (Cursor agent secret for that role) | Repos | Permissions |
|---|---|---|
| GH_AGENT_TOKEN_<role>, one each for: data-A, data-B, leakage, validator, **evaluator-A**, infra, trainer, statistician, writer | c27, c27-ops | Contents RW, Pull requests RW |
| GH_AGENT_TOKEN_evalB | **c27-evalB**, c27-ops | Contents RW, Pull requests RW (no c27, so A and B stay separate) |
| GH_AGENT_TOKEN_orch | c27-ops | Contents RW, Issues RW |
| GH_AGENT_TOKEN_orch_read | c27 | Contents R, Pull requests R |
| GH_OPS_TOKEN (Hub supervisor env file, mode 600) | c27-ops | Contents RW, Issues RW |

  - (e) As Oliver, approve each token request under org → Settings → Personal access tokens → Pending requests. Check that each request shows the expected repos and permissions.
  - Reviewers get **no** token. They read c27-review through the Cursor app only.

**7. Cursor app on the org.**
- Org → Settings → GitHub Apps → Cursor → Configure (or install it from Cursor's GitHub integration and choose c27-lab).
- Choose **Only select repositories**: c27, c27-evalB, c27-ops, c27-review.
- Recheck step 1b: the personal installation must list neither c27-ctl nor c27-vault.

**8. Tokens that let ctl and the vault reach org repos.**
- Use **Oliver-owned fine-grained PATs** with resource owner c27-lab, one repo and one permission set each. Owner tokens need no approval. Expiry 2026-12-07.
- Paste each one only into the named Actions secret (repo → Settings → Secrets and variables → Actions → New repository secret).

| Secret | Stored in | Resource owner / repo | Permissions |
|---|---|---|---|
| C27_FF_TOKEN | c27-vault | c27-lab / c27 | Contents RW |
| VAULT_DELIVER | c27-vault | c27-lab / c27-ops | Contents RW |
| PIN_WRITE_TOKEN | c27-vault | oliversl1vka / c27-ctl | Contents RW |
| REVIEW_PUSH_TOKEN | c27-ctl | c27-lab / c27-review | Contents RW |
| OPS_WRITE_TOKEN | c27-ctl | c27-lab / c27-ops | Contents RW, Issues RW |
| CTL_ORG_READ (**new**, for pinned checkouts) | c27-ctl | c27-lab / c27, c27-evalB | Contents R |
| C26_READ_TOKEN | c27-ctl | oliversl1vka / c26-private repo | Contents R |
| CTL_DISPATCH_TOKEN | Hub env file `~/.c27/ctl_dispatch.env` (one-liner B) | oliversl1vka / c27-ctl | Actions RW only |

- Then add the ctl secrets HUB_API_TOKEN (new scoped Hub token, `servers` only, expiry 2026-12-07) and CURSOR_API_KEY.

**9. Probes.**
- (a) In c27-ctl, Actions → probe-noop → Run workflow.
- (b) In c27-vault, run probe-guard on main (it should run) and on the branch probe-ref (it should skip).
- (c) Run Hub one-liner C. Expected: ctl 204, vault 403/404, vault repo GET 404.
- (d) Launch a test Cursor agent as evaluator-A on c27. Run `git ls-remote` against c27-lab/c27-evalB with both its token and the app credential. **Both must fail.** Repeat as evaluator-B against c27.
- (e) In c27-lab → Settings → Personal access tokens → Active tokens, confirm the list matches steps 6 and 8.
- (f) Revoke the old Hub tokens a66 and a84 once HUB_API_TOKEN works.

**10. GPU gate (blocked).** Send the VŠE request (draft needed: free GPU1 and GPU2). Re-run Hub one-liner A once they reply. Mark the P1 lane GO only if both cards show about 0 MiB used by foreign processes.

## Why PATs, not an org GitHub App, for ctl and vault
- Both options work on Free. App installation tokens last 1 h, and they *can* be narrowed to repos and permissions when minted. But that narrowing is optional: the app's long-lived private key in ctl could mint the **union** of all its permissions on all its installed repos.
- With per-purpose PATs, each secret holds only one repo and one permission set. A leak of `REVIEW_PUSH_TOKEN` cannot touch c27/main, whereas a leaked app key could.
- The PATs' 45-day cap and approval policy are enforced by the org.
- Cost: about 8 Oliver-owned tokens out of the 50 allowed, rotated at G4b. Pushes made with them show the actor oliversl1vka. The `tick` "main ≠ pin" P0 check is unaffected.

## Docs checked (2026-10-23)
- Actions billing: "GitHub Free for organizations: 2,000 min/month, 500 MB". Minutes "charged to the repository owner", per account.
- Org Actions policy: "Disable for all repositories".
- Org PAT policy: allow/restrict for fine-grained and classic separately; "Require administrator approval" is the default, and "tokens created by organization owners will not need approval"; maximum-lifetime setting (default 366 days).
- Repository roles: Read/Triage/Write/Maintain/Admin. Custom roles are Enterprise only.
- Base permissions page.
- Protected branches: public repos only on Free orgs.
- Installation access tokens: expire after 1 h; `repositories`/`permissions` are optional.
- Earlier check: a fine-grained PAT has one resource owner and cannot be used for repos where the user is only an outside collaborator, so c27-bot must be an org **member**.
