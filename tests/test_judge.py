from pathlib import Path

import numpy as np

from scene_filter import judge

ROOT = Path(__file__).resolve().parent.parent


def test_head_matches_laion_reference():
    ref = np.load(ROOT / "tests/data/laion_head_reference.npz")
    assert np.abs(judge.nsfw_scores(ref["inputs"]) - ref["outputs"].ravel()).max() < 1e-4


def test_woman_scores_pick_the_closer_prompt():
    t = np.load(ROOT / "app/scene_filter/data/clip_text_b32.npz")
    s = judge.woman_scores(np.stack([t["man"], t["woman"]]))
    assert s[0] < 0.5 < s[1]


def test_preprocess_shape_and_normalisation():
    x = judge.preprocess(np.zeros((2, 320, 320, 3), np.uint8))
    assert x.shape == (2, 3, 224, 224) and x.dtype == np.float32
    assert np.allclose(x[0, 0, 0, 0], -0.48145466 / 0.26862954, atol=1e-4)


def _sample_photos():
    import gradio
    import cv2

    folder = Path(gradio.__file__).parent / "media_assets" / "images"
    return np.stack([cv2.resize(cv2.imread(str(folder / n)), (320, 320)) for n in ("cheetah.jpg", "lion.jpg", "tower.jpg")])


def test_real_model_neutral_pictures_score_low():
    import pytest

    path = judge.ensure_clip_model()
    if path is None:
        pytest.skip("CLIP model unavailable here")
    nsfw, woman = judge.Judge(path).assess(_sample_photos())
    assert nsfw.shape == (3,) and woman.shape == (3,)
    assert (nsfw < 0.2).all(), nsfw


def test_judge_unavailable_falls_back(monkeypatch, tmp_path):
    monkeypatch.setattr(judge, "CLIP_URL", "http://127.0.0.1:9/x")
    monkeypatch.setattr(judge, "MODELS_DIR", tmp_path)
    assert judge.ensure_clip_model() is None
    assert not list(tmp_path.iterdir())
