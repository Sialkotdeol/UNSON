# Credits

Everything UNISON uses that we did not make ourselves.

| What | Source | Licence |
|---|---|---|
| MuJoCo, MuJoCo Warp | https://github.com/google-deepmind/mujoco, https://github.com/google-deepmind/mujoco_warp | Apache 2.0 |
| NVIDIA Warp | https://github.com/NVIDIA/warp | Apache 2.0 |
| three.js r188 with its GLTFExporter (in `web/vendor/three`) | https://threejs.org | MIT |
| Blender 5.3 (makes the objects, people and stored light; not included) | https://www.blender.org | GPL, only the tool; what it makes is ours |
| MPFB 2 add-on for Blender (not included) | https://static.makehumancommunity.org/mpfb.html | GPL, only the tool |
| Bodies, skins, hair and clothes of the people (in `assets/glb/people`) | MakeHuman asset packs, https://static.makehumancommunity.org/assets/assetpacks.html | CC0 |
| Laminate Floor 02, Oak Veneer 01, Painted Plaster Wall (in `web/textures`) | https://polyhaven.com/textures | CC0 |
| Pachira Aquatica 01, Korean Fire Extinguisher 01, Wall Clock, Security Camera 01, Tea Set 01 (in `assets/glb/props`) | https://polyhaven.com/models | CC0 |
| Suburban Garden panorama (`web/textures/outside.webp`) | https://polyhaven.com/hdris | CC0 |
| Noto Sans (in `web/fonts`) | https://fonts.google.com/noto | SIL Open Font License 1.1 |
| YOLO26s-pose (in `models/`) | https://github.com/ultralytics/ultralytics | **AGPL-3.0**: a product that uses it must be open source too, or needs a paid licence |
| Multilingual E5 small (in `voice_app/model`) | https://huggingface.co/intfloat/multilingual-e5-small, ONNX files from Xenova | MIT |
| Qwen3-ASR-0.6B, speech to text (in `voice_app/model/speech`) | https://huggingface.co/Qwen/Qwen3-ASR-0.6B | Apache 2.0 |
| Qwen2.5-1.5B-Instruct, general questions (in `voice_app/model/chat`) | https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF | Apache 2.0 |
| llama.cpp, runs Qwen2.5 (in `voice_app/model/chat`) | https://github.com/ggml-org/llama.cpp | MIT |
| Kokoro-82M, the robots' voices (in `voice_app/model/voice`) | https://huggingface.co/hexgrad/Kokoro-82M, ONNX files from https://github.com/thewh1teagle/kokoro-onnx | Apache 2.0, kokoro-onnx MIT |
| phonemizer, eSpeak NG (used by the voices, installed by `tools/get_model.sh`, not included) | https://github.com/bootphon/phonemizer, https://github.com/espeak-ng/espeak-ng | GPL-3.0 |
| Silero VAD, notices speech (in `models/ai`) | https://github.com/snakers4/silero-vad, ONNX file from onnx-community | MIT |
| Grounding DINO tiny, finds things by name (in `models/ai`) | https://huggingface.co/IDEA-Research/grounding-dino-tiny, ONNX file from onnx-community | Apache 2.0 |
| Depth Anything V2 small, metric indoor (in `models/ai`) | https://huggingface.co/depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf | Apache 2.0 for the small models, says https://github.com/DepthAnything/Depth-Anything-V2 (the download page itself names no licence) |
| qwen-asr, Transformers | https://github.com/QwenLM/Qwen3-ASR, https://github.com/huggingface/transformers | Apache 2.0 |
| ONNX Runtime, ONNX | https://onnxruntime.ai | MIT, Apache 2.0 |
| tokenizers | https://github.com/huggingface/tokenizers | Apache 2.0 |
| PyTorch | https://pytorch.org | BSD 3-Clause |
| NumPy, SciPy | https://numpy.org, https://scipy.org | BSD 3-Clause |
| OpenCV | https://opencv.org | Apache 2.0 |
| aiohttp | https://github.com/aio-libs/aiohttp | Apache 2.0 |
| PyYAML, trimesh | https://pyyaml.org, https://github.com/mikedh/trimesh | MIT |
| Pillow | https://github.com/python-pillow/Pillow | MIT-CMU |
| ROS 2 Lyrical, Nav2, SLAM Toolbox (installed on the laptop) | https://ros.org | Apache 2.0, BSD, LGPL 2.1 |

Robot, buildings, furniture, posters and the other surface patterns were made for UNISON by the programs in `tools/` and `web/js/`. The people are computer-made and do not show anyone real.
