# Nov-19 consult package (G2-v5 PROVISIONAL -> PASS decision)
- sonnet_q2_prompt.md: Sonnet 5.5 high design consult (original Q1-Q5 plus addendum A1-A4).
- opus_final_v2_prompt.md: Opus 5.5 high final verification pass (original 1-4 plus item 5 / A1-A4).
- ADDENDUM_since_D011-15.md: aggregated changes since the D011-15 brief.
How to run (box, after the quota reset on 2026-11-19): /workspace/c27_ops_box/try_consult.sh sonnet|opus OUTFILE (now points at these v2 prompts).
G2 becomes PASS only on Sonnet+Opus consensus (owner order; how to treat AGREE_WITH_CHANGES is for Research/Oliver to decide). Only then is G2_CONSENSUS_PASS (with the run nonce) written
into the run dir. Otherwise G2 stays PROVISIONAL_PASS or FAIL. Aggregates only; no record ids, no secrets.
