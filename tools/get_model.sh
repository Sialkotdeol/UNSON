#!/usr/bin/env bash
# Downloads the small language model of the voice app once (135 MB, MIT licence). After that no internet is needed.
cd "$(dirname "$0")/../voice_app" && mkdir -p model && cd model || exit 1
B=https://huggingface.co/Xenova/multilingual-e5-small/resolve/main
[ -f e5.onnx ] || { curl -fL -o e5.part $B/onnx/model_quantized.onnx && mv e5.part e5.onnx; }
[ -f tokenizer.json ] || curl -fL -o tokenizer.json $B/tokenizer.json
