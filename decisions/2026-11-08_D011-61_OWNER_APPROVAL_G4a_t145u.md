# D011-61 — OWNER APPROVAL (chat), G4a scope as presented — recorded 2026-11-08 15:11 CET
**Source:** Oliver Slivka, chat message t145u, 2026-11-08 15:09 Europe/Prague, relayed verbatim by the parent agent:
> "ok all approved and signed now proceed fully with the whole execution without any more stops"
This was given in direct reply to Research's report (D011-60) and the parent's explicit list of deviations. **It is a chat approval.** There is no cryptographic signature, no earlier signature, and no agent-written marker. Research records it; Research did not create it.
## Scope approved (as presented)
- P1 realised as 196 families × 2 draws (amend 208×2; 12 structurally ineligible excluded); no TEST-mirror cell quotas.
- Exposure: §14 baseline (193×3) correctness had been viewed before the plateau rule was precommitted.
- 33 P1 cases identical to §14; excluding them still gives 32768.
- Source heterogeneity: per-source B* dsld 8192 / fdc 16384 / open 32768 (secondary; dsld >1-rung disagreement disclosed).
- 6 failed-only retries (D011-54); 0 final infra failures.
- **Freeze B* = 32768** for the main comparison via the committed rule (1276c49), once technical prerequisites pass.
- Evaluate the 3 R0 adapters and continue C27 in registered order.
## Technical prerequisites for the B* freeze — verdict: **PASS**
Committed rule unchanged (Hub copy sha equal); P1 392/392 × 5 verified (diag3); answer QA PASS (D011-60 §1); independent other-family re-implementation agrees on every B* (D011-59, re-verified D011-60 §4); formal Sonnet review CLEAR on analysis code (D011-57) and on the base_eval fixes (D011-58, D011-62); secondaries (process-stat, TEST-weight) all 32768.
→ **B* = 32768 FROZEN** under D011-61 (owner approval t145u). Limitations and sensitivities above stay part of SAP-A.
## Not covered by this approval (fields not presented to Oliver; resolved under the plan and logged when done)
Cell weights (source × surface × gold bin + zero cell); null simulation n=1000; floor/ceiling branch specification; primary analysis code DEV dry-run; contamination probe; H1-solve. These remain SAP-A work items. They block **TEST** (G4b), not the generation of DEV outputs at B*. Star DEV outputs are generated now and **scored only by the SAP-A analysis code once it is written and reviewed**.
D-33/D-4 (D011-60 §3): Oliver's "continue whole C27 registered order" is read as keep trimmed star, accept a longer timeline. No arm cancelled.
