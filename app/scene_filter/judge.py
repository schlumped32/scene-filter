"""The second opinion: CLIP looks at the whole picture, LAION's small scorer says how explicit it is, and CLIP's
answer to "shirtless man or topless woman?" feeds the man-or-woman check.

Everything runs on this computer. The CLIP image model (ViT-B/32, about 90 MB) is downloaded once on first use;
LAION's scorer (MIT license) and the two text fingerprints ship inside the app as small NumPy files, so neither
TensorFlow nor CLIP's text model is needed here.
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


@lru_cache(maxsize=1)
def _text() -> dict:
    with np.load(DATA / "clip_text_b32.npz") as f:
        return {k: f[k].astype(np.float64) for k in f.files}


def nsfw_scores(emb: np.ndarray) -> np.ndarray:
    """How explicit each picture is (0..1), from its unit-length CLIP ViT-B/32 fingerprint (N x 512).
    A NumPy copy of LAION's scorer: normalise, two 32-unit ReLU layers, sigmoid."""
    w = _head()
    x = (np.asarray(emb, np.float64) - w["mean"]) / np.maximum(np.sqrt(w["variance"]), 1e-7)
    x = np.maximum(x @ w["k1"] + w["b1"], 0)
    x = np.maximum(x @ w["k2"] + w["b2"], 0)
    return (1 / (1 + np.exp(-(x @ w["k3"] + w["b3"])))).ravel()


def woman_scores(emb: np.ndarray) -> np.ndarray:
    """Chance each picture is "a topless woman" rather than "a shirtless man" (0..1), CLIP-style: compare the
    fingerprint with both prompts' fingerprints, scaled by CLIP's logit scale, softmax over the two."""
    t = _text()
    e = np.asarray(emb, np.float64)
    logits = t["logit_scale"] * np.stack([e @ t["man"], e @ t["woman"]], axis=1)
    logits -= logits.max(axis=1, keepdims=True)
    p = np.exp(logits)
    return p[:, 1] / p.sum(axis=1)
