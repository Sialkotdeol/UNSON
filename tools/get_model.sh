#!/usr/bin/env bash
# Downloads the AI models once. After that no internet is needed. Sources and licences: CREDITS.md
#   tools/get_model.sh         answers, finding things, noticing speech (345 MB)
#   tools/get_model.sh all     also speech to text and the camera backup (about 4 GB with its own Python)
cd "$(dirname "$0")/.." || exit 1
HF=https://huggingface.co
get() { [ -f "$1" ] || { mkdir -p "$(dirname "$1")" && echo "$1" && curl -fL --progress-bar -o "$1.part" "$HF/$2" && mv "$1.part" "$1"; } || exit 1; }

get voice_app/model/e5.onnx Xenova/multilingual-e5-small/resolve/main/onnx/model_quantized.onnx
get voice_app/model/tokenizer.json Xenova/multilingual-e5-small/resolve/main/tokenizer.json
get models/ai/dino.onnx onnx-community/grounding-dino-tiny-ONNX/resolve/main/onnx/model_quantized.onnx
get models/ai/dino_tokenizer.json onnx-community/grounding-dino-tiny-ONNX/resolve/main/tokenizer.json
get models/ai/vad.onnx onnx-community/silero-vad/resolve/main/onnx/model.onnx
[ "$1" = all ] || exit 0

if [ ! -x .venv-speech/bin/python ]; then
  uv venv -q --python 3.12 .venv-speech && uv pip install -q --python .venv-speech/bin/python --index-url https://download.pytorch.org/whl/cpu torch==2.10.0 &&
    uv pip install -q --python .venv-speech/bin/python qwen-asr==0.0.6 onnx onnxruntime==1.32.0 || exit 1
fi
for f in config.json generation_config.json chat_template.json merges.txt vocab.json tokenizer_config.json preprocessor_config.json model.safetensors; do
  get "voice_app/model/speech/$f" "Qwen/Qwen3-ASR-0.6B/resolve/main/$f"
done
if [ ! -f models/ai/depth.onnx ]; then
  for f in config.json preprocessor_config.json model.safetensors; do get ".run/depth/$f" "depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf/resolve/main/$f"; done
  .venv-speech/bin/python tools/export_depth.py .run/depth models/ai/depth.onnx
fi
