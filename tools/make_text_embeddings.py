"""Dev-only: turn the man/woman prompts into CLIP ViT-B/32 text fingerprints the app ships with, so the app never
needs CLIP's text model or tokenizer.

    python tools/make_text_embeddings.py <folder with text_model_quantized.onnx and tokenizer.json>

Files come from https://huggingface.co/Xenova/clip-vit-base-patch32 (onnx/text_model_quantized.onnx, tokenizer.json).
Writes app/scene_filter/data/clip_text_b32.npz with `man`, `woman` (unit length) and `logit_scale` (CLIP's 100).
Needs onnxruntime and tokenizers.
"""
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = {"man": "a photo of a shirtless man", "woman": "a photo of a topless woman"}

src = Path(sys.argv[1])
tok = Tokenizer.from_file(str(src / "tokenizer.json"))
sess = ort.InferenceSession(str(src / "text_model_quantized.onnx"), providers=["CPUExecutionProvider"])
names = [i.name for i in sess.get_inputs()]
out = {}
for key, text in PROMPTS.items():
    ids = np.array([tok.encode(text).ids], dtype=np.int64)
    feeds = {"input_ids": ids}
    if "attention_mask" in names:
        feeds["attention_mask"] = np.ones_like(ids)
    emb = sess.run(["text_embeds"], feeds)[0][0]
    out[key] = (emb / np.linalg.norm(emb)).astype(np.float32)
np.savez_compressed(ROOT / "app/scene_filter/data/clip_text_b32.npz", logit_scale=np.float32(100.0), **out)
print("saved", {k: v.shape for k, v in out.items()}, "cosine man/woman", float(out["man"] @ out["woman"]))
