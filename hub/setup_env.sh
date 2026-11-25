#!/bin/bash
# C27 PROVISIONAL pilot env setup (separate from ~/training). No tokens used.
set -e
P=~/c27_pilot; mkdir -p $P/{tmp,pipcache,hf,logs,out}
export TMPDIR=$P/tmp PIP_CACHE_DIR=$P/pipcache HF_HOME=$P/hf
cd $P
[ -d venv ] || /opt/tljh/user/bin/python3.12 -m venv venv
. venv/bin/activate
python -m pip install -q --upgrade pip
pip install -q torch --index-url https://download.pytorch.org/whl/cu128
pip install -q -U transformers peft accelerate bitsandbytes huggingface_hub safetensors
pip install -q -U flash-linear-attention || echo "FLA install failed"
pip install -q causal-conv1d --no-build-isolation || echo "causal-conv1d install failed (torch fallback)"
python - <<'PY'
import torch, transformers, peft
print("torch",torch.__version__,"cuda",torch.version.cuda,"avail",torch.cuda.is_available())
print("transformers",transformers.__version__,"peft",peft.__version__)
try:
    import fla; print("fla",fla.__version__)
except Exception as e: print("fla missing",e)
try:
    import causal_conv1d; print("causal_conv1d ok")
except Exception as e: print("causal_conv1d missing",type(e).__name__)
PY
echo SETUP_DONE
