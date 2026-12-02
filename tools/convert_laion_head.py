"""Dev-only: convert LAION's CLIP ViT-B/32 nudity scorer (Keras/autokeras SavedModel, MIT license,
https://github.com/LAION-AI/CLIP-based-NSFW-Detector) into plain NumPy weights the app can run without TensorFlow.

    python tools/convert_laion_head.py <unzipped clip_autokeras_nsfw_b32 folder>

Writes app/scene_filter/data/laion_nsfw_b32.npz (the weights) and tests/data/laion_head_reference.npz (32 random
inputs with the original model's answers, so tests can check the NumPy version gives the same results).
Needs tensorflow (not part of the app).
"""
import sys
from pathlib import Path

import numpy as np
import tensorflow as tf

ROOT = Path(__file__).resolve().parent.parent
model_dir = Path(sys.argv[1])
r = tf.train.load_checkpoint(str(model_dir / "variables" / "variables"))
w = {name: r.get_tensor(f"layer_with_weights-{key}/.ATTRIBUTES/VARIABLE_VALUE")
     for name, key in [("mean", "1/mean"), ("variance", "1/variance"),
                       ("k1", "2/kernel"), ("b1", "2/bias"), ("k2", "3/kernel"), ("b2", "3/bias"),
                       ("k3", "4/kernel"), ("b3", "4/bias")]}
np.savez_compressed(ROOT / "app/scene_filter/data/laion_nsfw_b32.npz", **{k: v.astype(np.float32) for k, v in w.items()})

rng = np.random.default_rng(0)
inputs = rng.normal(size=(32, 512))
inputs /= np.linalg.norm(inputs, axis=1, keepdims=True)  # CLIP fingerprints are unit length
serve = tf.saved_model.load(str(model_dir)).signatures["serving_default"]
outputs = serve(input_1=tf.constant(inputs, tf.float64))["classification_head_1"].numpy()
np.savez_compressed(ROOT / "tests/data/laion_head_reference.npz", inputs=inputs.astype(np.float32), outputs=outputs)
print("saved", {k: v.shape for k, v in w.items()}, "reference outputs range", outputs.min(), outputs.max())
