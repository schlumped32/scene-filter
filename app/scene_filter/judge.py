"""The edge check: CLIP looks at the whole picture and LAION's small scorer says how explicit it is (0..1). Used only
to stretch scenes the main detector already found, never to find new ones (version 10 showed it can't do that).

Everything runs on this computer. The CLIP image model (ViT-B/32, about 90 MB) is downloaded once on first use;
LAION's scorer (MIT license) ships inside the app as a small NumPy file.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np

DATA = Path(__file__).resolve().parent / "data"


@lru_cache(maxsize=1)
def _head() -> dict:
    with np.load(DATA / "laion_nsfw_b32.npz") as f:
        return {k: f[k].astype(np.float64) for k in f.files}


def nsfw_scores(emb: np.ndarray) -> np.ndarray:
    """How explicit each picture is (0..1), from its unit-length CLIP ViT-B/32 fingerprint (N x 512).
    A NumPy copy of LAION's scorer: normalise, two 32-unit ReLU layers, sigmoid."""
    w = _head()
    x = (np.asarray(emb, np.float64) - w["mean"]) / np.maximum(np.sqrt(w["variance"]), 1e-7)
    x = np.maximum(x @ w["k1"] + w["b1"], 0)
    x = np.maximum(x @ w["k2"] + w["b2"], 0)
    return (1 / (1 + np.exp(-(x @ w["k3"] + w["b3"])))).ravel()


# ------------------------------------------------------------------ the CLIP image model

import os  # noqa: E402
from typing import Callable, Optional  # noqa: E402

MODELS_DIR = Path(os.environ.get("SCENE_FILTER_MODELS") or Path.home() / ".scene-filter" / "models")
CLIP_URL = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/onnx/vision_model_quantized.onnx"
CLIP_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
CLIP_STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)


def ensure_clip_model(progress: Optional[Callable[[float, str], None]] = None) -> Optional[Path]:
    """The CLIP image model's path, downloaded the first time (about 90 MB). None if it can't be had; scenes are
    then not stretched, and the scan says so."""
    from .downloads import ensure_model

    return ensure_model(CLIP_URL, MODELS_DIR / "clip_b32_vision.onnx", "the edge-check AI", progress)


def preprocess(frames_bgr: np.ndarray) -> np.ndarray:
    """Frames (N x H x W x 3, OpenCV's BGR order) -> CLIP's input (N x 3 x 224 x 224), normalised the way CLIP was
    trained. Scan frames are already square (letterboxed), so a plain resize keeps the whole picture."""
    import cv2

    out = np.empty((len(frames_bgr), 224, 224, 3), np.float32)
    for i, f in enumerate(frames_bgr):
        out[i] = cv2.resize(f, (224, 224), interpolation=cv2.INTER_CUBIC)[..., ::-1] / 255.0
    return ((out - CLIP_MEAN) / CLIP_STD).transpose(0, 3, 1, 2).astype(np.float32)


class Judge:
    """How explicit each frame in a batch looks (threads=0 lets onnxruntime use every core)."""

    def __init__(self, model_path: Path, threads: int = 0):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
            opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(model_path), opts, providers=["CPUExecutionProvider"])

    def embed(self, frames_bgr: np.ndarray) -> np.ndarray:
        emb = self.session.run(["image_embeds"], {"pixel_values": preprocess(frames_bgr)})[0]
        return emb / np.linalg.norm(emb, axis=1, keepdims=True)

    def assess(self, frames_bgr: np.ndarray) -> np.ndarray:
        return nsfw_scores(self.embed(frames_bgr))
