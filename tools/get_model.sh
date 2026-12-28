#!/usr/bin/env bash
# Downloads the AI models once. After that no internet is needed. Sources and licences: CREDITS.md
#   tools/get_model.sh         answers, finding things, noticing speech (345 MB)
#   tools/get_model.sh chat    also general questions, such as "how tall is Mount Everest" (1.2 GB)
#   tools/get_model.sh all     all of it, with speech to text, the robots' voices and the camera backup (about 5.5 GB with its own Python)
cd "$(dirname "$0")/.." || exit 1
HF=https://huggingface.co
get() { [ -f "$1" ] || { mkdir -p "$(dirname "$1")" && echo "$1" && curl -fL --progress-bar -o "$1.part" "$HF/$2" && mv "$1.part" "$1"; } || exit 1; }

get voice_app/model/e5.onnx Xenova/multilingual-e5-small/resolve/main/onnx/model_quantized.onnx
get voice_app/model/tokenizer.json Xenova/multilingual-e5-small/resolve/main/tokenizer.json
get models/ai/dino.onnx onnx-community/grounding-dino-tiny-ONNX/resolve/main/onnx/model_quantized.onnx
get models/ai/dino_tokenizer.json onnx-community/grounding-dino-tiny-ONNX/resolve/main/tokenizer.json
get models/ai/vad.onnx onnx-community/silero-vad/resolve/main/onnx/model.onnx
[ "$1" = all ] || [ "$1" = chat ] || exit 0

# Qwen2.5-1.5B and the small program that runs it
CHAT=voice_app/model/chat B=b13735
get $CHAT/qwen.gguf Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf
if [ ! -x $CHAT/llama/llama-server ]; then
  T=$CHAT/llama.tar.gz
  curl -fL --progress-bar -o $T https://github.com/ggml-org/llama.cpp/releases/download/$B/llama-$B-bin-ubuntu-x64.tar.gz &&
    echo "225f8bc8050b5a897390e2d686dff5c61603c1f830351d2c2563855ad09f9dd5  $T" | sha256sum -c --quiet &&
    mkdir -p $CHAT/llama && tar -xzf $T -C $CHAT/llama --strip-components=1 && rm $T || exit 1
fi
[ "$1" = all ] || exit 0

if [ ! -x .venv-speech/bin/python ]; then
  uv venv -q --python 3.12 .venv-speech && uv pip install -q --python .venv-speech/bin/python --index-url https://download.pytorch.org/whl/cpu torch==2.10.0 &&
    uv pip install -q --python .venv-speech/bin/python qwen-asr==0.0.6 onnx onnxruntime==1.32.0 || exit 1
fi
for f in config.json generation_config.json chat_template.json merges.txt vocab.json tokenizer_config.json preprocessor_config.json model.safetensors; do
  get "voice_app/model/speech/$f" "Qwen/Qwen3-ASR-0.6B/resolve/main/$f"
done
.venv-speech/bin/python -c "import kokoro_onnx" 2>/dev/null || uv pip install -q --python .venv-speech/bin/python kokoro-onnx==0.7.0 || exit 1
V=voice_app/model/voice; mkdir -p $V                                   # the robots' voices
for f in kokoro-v1.0.onnx:kokoro.onnx voices-v1.0.bin:voices.bin; do
  [ -f "$V/${f#*:}" ] || { curl -fL --progress-bar -o $V/part "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/${f%:*}" && mv $V/part "$V/${f#*:}"; } || exit 1
done
if [ ! -f models/ai/depth.onnx ]; then
  for f in config.json preprocessor_config.json model.safetensors; do get ".run/depth/$f" "depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf/resolve/main/$f"; done
  .venv-speech/bin/python tools/export_depth.py .run/depth models/ai/depth.onnx
fi
