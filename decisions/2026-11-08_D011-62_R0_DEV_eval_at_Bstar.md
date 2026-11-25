# D011-62 — R0×3 fine-tuned DEV eval at frozen B* = 32768 (2026-11-08 15:11 CET)
Authority: D011-61 (owner t145u). Plan L1078: DEV evaluations at B* as each adapter lands. Plan L590: adapter k is paired with sampling seed k.
- Cases: frozen §14 DEV draw (~/c27_data/dev_eval/d50/DEV_EVAL_CASES.jsonl, 193 cases, the target D033 registered). No new draw; no ledger draw entry. Its base outputs exist at 32768 for draws 0,1,2, so the pairing is exact.
- Adapter R0-s{k} → base_eval --rungs 32768 --draws 3 --draw-index k-1 (seeds identical to base draw k-1). Separate output dir per adapter.
- Serving: adapter merged (merge_and_unload, with the existing parity check) → vLLM on GPU2 :8132 (runtime LoRA forbidden, D006 AD-4). Sequential s1→s2→s3; one model per GPU; no training.
- Code: base_eval --draw-index (tests 14/14; Sonnet CLEAR, audit/consult/d062_*) + D011-58 error logging. Deployed to Hub co2 by sha check before launch.
- Outputs are not scored until the SAP-A analysis code exists (reviewed).
