"""Turns Depth Anything V2 (metric, indoor, small) into models/ai/depth.onnx. Used by tools/get_model.sh, runs in .venv-speech."""
import sys

import torch
from transformers import AutoModelForDepthEstimation


class Net(torch.nn.Module):
    def __init__(self, folder):
        super().__init__()
        self.net = AutoModelForDepthEstimation.from_pretrained(folder, attn_implementation="eager").eval()

    def forward(self, x):
        return self.net(pixel_values=x).predicted_depth


torch.onnx.export(Net(sys.argv[1]), torch.zeros(1, 3, 364, 364), sys.argv[2], input_names=["image"], output_names=["depth"], opset_version=17, dynamo=False)
