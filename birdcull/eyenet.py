"""Heatmap eye/beak locator for bird crops.

Input: the bird box padded by 15% (as BirdCull crops it), resized
to 384x384. Output: two 96x96 heatmaps, channel 0 = eye (both eyes merged,
so a frontal bird gives two peaks), channel 1 = beak tip. A peak's height is
the confidence that the part is visible.

Backbone: torchvision ResNet50 (training starts from its ImageNet weights),
followed by three 2x up-convolutions (the "SimpleBaseline" pose head). A
heatmap keeps the spatial layout of the crop, which is what makes it
precise; regressing coordinates from one pooled feature vector loses it.
(Eye models v1 and v2 were trained from the ResNet50 of SuperPicky's CUB
keypoint model instead of ImageNet.)
"""
import math

import cv2
import numpy as np
import torch
import torch.nn as nn
import torchvision

INPUT = 384
STRIDE = 4
HM = INPUT // STRIDE
PAD = 0.15
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


class EyeNet(nn.Module):
    def __init__(self):
        super().__init__()
        r = torchvision.models.resnet50(weights=None)
        self.backbone = nn.Sequential(r.conv1, r.bn1, r.relu, r.maxpool, r.layer1, r.layer2, r.layer3, r.layer4)
        layers, c = [], 2048
        for _ in range(3):
            layers += [nn.ConvTranspose2d(c, 256, 4, stride=2, padding=1, bias=False),
                       nn.BatchNorm2d(256), nn.ReLU(inplace=True)]
            c = 256
        self.up = nn.Sequential(*layers)
        self.head = nn.Conv2d(256, 2, 1)

    def forward(self, x):
        return self.head(self.up(self.backbone(x)))

    def load_imagenet_backbone(self):
        """Start the backbone from torchvision's ImageNet ResNet50 weights (downloaded by torchvision)."""
        r = torchvision.models.resnet50(weights=torchvision.models.ResNet50_Weights.IMAGENET1K_V2)
        src = [r.conv1, r.bn1, None, None, r.layer1, r.layer2, r.layer3, r.layer4]
        for mine, theirs in zip(self.backbone, src):
            if theirs is not None:
                mine.load_state_dict(theirs.state_dict())


def crop_box(bbox, w, h, pad=PAD):
    """Square-agnostic padded crop box, clipped to the image (as in analyze.py)."""
    x1, y1, x2, y2 = bbox
    p = max(x2 - x1, y2 - y1) * pad
    return (int(max(0, x1 - p)), int(max(0, y1 - p)), int(min(w, x2 + p)), int(min(h, y2 + p)))


def to_input(crop_rgb):
    """Resize a crop to INPUT x INPUT (aspect not kept) and normalise -> CHW float32."""
    img = cv2.resize(crop_rgb, (INPUT, INPUT), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    return ((img - MEAN) / STD).transpose(2, 0, 1)


def peak(hm):
    """(x, y, value) of the strongest peak, sub-pixel by a quadratic fit, in heatmap px."""
    i = int(np.argmax(hm))
    y, x = divmod(i, hm.shape[1])
    v = float(hm[y, x])
    dx = dy = 0.0
    if 0 < x < hm.shape[1] - 1:
        a, b, c = hm[y, x - 1], hm[y, x], hm[y, x + 1]
        d = a - 2 * b + c
        dx = 0.5 * (a - c) / d if d < 0 else 0.0
    if 0 < y < hm.shape[0] - 1:
        a, b, c = hm[y - 1, x], hm[y, x], hm[y + 1, x]
        d = a - 2 * b + c
        dy = 0.5 * (a - c) / d if d < 0 else 0.0
    return x + float(np.clip(dx, -0.5, 0.5)), y + float(np.clip(dy, -0.5, 0.5)), v


def gaussian(hm, x, y, sigma):
    h, w = hm.shape
    xs = np.arange(w, dtype=np.float32)[None, :]
    ys = np.arange(h, dtype=np.float32)[:, None]
    g = np.exp(-((xs - x) ** 2 + (ys - y) ** 2) / (2 * sigma ** 2))
    np.maximum(hm, g, out=hm)


def _to_crop(hm, w, h):
    """Heatmap peaks -> (eye xy, eye conf, beak xy, beak conf) in crop pixels."""
    sx, sy = w / HM, h / HM
    ex, ey, ec = peak(hm[0])
    bx, by, bc = peak(hm[1])
    return ((ex + 0.5) * sx, (ey + 0.5) * sy), ec, ((bx + 0.5) * sx, (by + 0.5) * sy), bc


class EyeLocator:
    """Inference wrapper: crop -> (eye xy, eye conf, beak xy, beak conf) in crop pixels."""

    def __init__(self, weights, device):
        self.device = device
        self.net = EyeNet()
        self.net.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
        self.net.to(device).eval()
        if device.type == "cuda":
            self.net.half()

    @torch.inference_mode()
    def locate(self, crop_rgb):
        h, w = crop_rgb.shape[:2]
        x = torch.from_numpy(to_input(crop_rgb))[None].to(self.device)
        if self.device.type == "cuda":
            x = x.half()
        return _to_crop(self.net(x)[0].float().cpu().numpy(), w, h)


class OnnxEyeLocator:
    """The same model exported to ONNX (tools/export_onnx.py), run by ONNX Runtime (DirectML or CPU)."""

    def __init__(self, onnx_path, dml_id=None):
        from .device import ort_session
        self.sess = ort_session(onnx_path, dml_id, fixed={"n": 1})  # batch of one: a fixed shape suits DirectML
        self.inp = self.sess.get_inputs()[0].name

    def locate(self, crop_rgb):
        h, w = crop_rgb.shape[:2]
        return _to_crop(self.sess.run(None, {self.inp: to_input(crop_rgb)[None]})[0][0], w, h)
