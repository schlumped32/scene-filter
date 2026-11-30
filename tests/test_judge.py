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
