#!/bin/bash
# Anonymous download of the public Apache-2.0 model; no token used (HF_HOME separate, implicit token disabled).
P=~/c27_pilot; export HF_HOME=$P/hf TMPDIR=$P/tmp HF_HUB_DISABLE_IMPLICIT_TOKEN=1 HF_HUB_ENABLE_HF_TRANSFER=0
unset HF_TOKEN HUGGING_FACE_HUB_TOKEN
. $P/venv/bin/activate
python - <<'PY'
from huggingface_hub import snapshot_download, HfApi
import json
api=HfApi(token=False)
info=api.model_info("Qwen/Qwen3.5-9B", token=False)
print("repo", info.id, "sha", info.sha, "license", (info.card_data or {}).get("license") if info.card_data else None, "gated", info.gated)
p=snapshot_download("Qwen/Qwen3.5-9B", revision=info.sha, token=False, allow_patterns=["*.json","*.safetensors","*.txt","*.model","*.jinja","LICENSE*","README*"])
print("path",p)
PY
du -sh $P/hf; echo DL_DONE
