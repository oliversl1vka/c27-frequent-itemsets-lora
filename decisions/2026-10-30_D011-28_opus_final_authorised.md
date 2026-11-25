# D011-28 — Opus 5.5 final verification pass authorised early (2026-10-30)

- Authorisation: Oliver (message t102u), relayed by the parent agent at 11:42 CET on 2026-10-30: run the Opus final verification pass through Claude Code on the box now instead of waiting for the 11/19 pool reset.
- Scope: after a clean run 13 and its checks (seed-1 det5 rerun, verify4 seed-repeat, x-canary), one compact Sonnet re-review (claude_consult.sh, new id, no retry) and ONE Opus 5.5 full-verification consult (new wrapper ops/box/claude_opus_final.sh, copy of /workspace/c27_ops_box/claude_opus_final.sh): pinned to claude-opus-5-5, no tools, empty cwd, high effort, JSON output, id must match g2v5_opus_final_*, a second Opus call is refused, no retry. Prompts compact (Claude Pro quota tight); counts and hashes only, no row data, no secrets.
- The Sonnet-only default wrapper (claude_sonnet.sh / claude_consult.sh) is unchanged.
- If Opus is not available on the plan, it is reported and NOT substituted.
- If both agree, the consensus evidence is recorded for Oliver; G2_CONSENSUS_PASS itself is still written by a human only (not by any agent).
- This supersedes the "Opus is not to be run / pending until 11/19" constraint for this one pass only.
