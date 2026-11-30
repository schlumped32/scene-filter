from pathlib import Path

import cv2
import numpy as np

from scene_filter import core


def _img(path):
    return cv2.imread(str(path)).astype(np.float64)


def _frame():
    """A test picture: big shapes (what kind of scene it is) on the left, fine checkerboard (detail) on the right."""
    f = np.full((320, 320, 3), 40, np.uint8)
    cv2.rectangle(f, (20, 40), (140, 160), (230, 230, 230), -1)
    cv2.circle(f, (80, 240), 50, (120, 200, 90), -1)
    fine = (np.indices((320, 160)).sum(axis=0) % 4 < 2).astype(np.uint8) * 255
    f[:, 160:] = fine[..., None]
    return f


def _scene_and_hits():
    hits = [core.Hit(10.0, 0.9, ["FEMALE_BREAST_EXPOSED"])]
    return core.merge_hits(hits, 60), hits


def test_two_blur_levels_and_no_clear_file(tmp_path):
    scenes, hits = _scene_and_hits()
    core.save_thumbnails(scenes, {10.0: _frame()}, hits, tmp_path / "t")
    s = scenes[0]
    assert sorted(p.name for p in (tmp_path / "t").iterdir()) == ["scene_001.jpg", "scene_001_light.jpg"]
    assert s.thumbnail.endswith("scene_001.jpg") and s.thumbnail_light.endswith("scene_001_light.jpg")
    original = _frame().astype(np.float64)
    heavy, light = _img(s.thumbnail), _img(s.thumbnail_light)
    # The light preview keeps more of the overall picture than the heavy one. Compared at 40px (shapes, not
    # pixels), since pixel-by-pixel comparison penalises smooth blurs for softening edges that blocks keep sharp.
    def shapes(x):
        return cv2.resize(x, (40, 40), interpolation=cv2.INTER_AREA)[:, :20]
    assert np.abs(shapes(light) - shapes(original)).mean() < np.abs(shapes(heavy) - shapes(original)).mean()
    # ...and both wipe out fine detail: the checkerboard half comes out nearly flat.
    for blurred in (heavy, light):
        assert blurred[:, 170:310].std() < original[:, 170:310].std() / 5


def test_scene_without_frame_gets_no_previews(tmp_path):
    scenes, hits = _scene_and_hits()
    core.save_thumbnails(scenes, {}, hits, tmp_path / "t")
    assert scenes[0].thumbnail is None and scenes[0].thumbnail_light is None


def test_export_json_leaves_out_preview_paths(tmp_path):
    scenes, _ = _scene_and_hits()
    scenes[0].thumbnail, scenes[0].thumbnail_light = "a.jpg", "b.jpg"
    text = Path(core.export_lists(scenes, "movie.mp4", tmp_path)["json"]).read_text()
    assert "a.jpg" not in text and "b.jpg" not in text


def _closeup():
    """A close-up-style picture: dark shapes 16-30px across (like features in a frame-filling shot)."""
    f = np.full((320, 320, 3), 200, np.uint8)
    rng = np.random.default_rng(7)
    for _ in range(40):
        x, y = rng.integers(20, 300, 2)
        cv2.circle(f, (int(x), int(y)), int(rng.integers(8, 15)), (40, 40, 40), -1)
    return f


def _sharpest_edge(img):
    g = cv2.cvtColor(img.astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float64)
    return np.hypot(cv2.Sobel(g, cv2.CV_64F, 1, 0), cv2.Sobel(g, cv2.CV_64F, 0, 1)).max()


def test_light_preview_softens_outlines_on_closeups(tmp_path):
    """The owner chose the softer light blur (option B): on a close-up, no outline keeps more than a fifth of its
    sharpness. (The first light blur kept 24%, the chosen one about 15%.)"""
    hits = [core.Hit(10.0, 0.9, ["FEMALE_BREAST_EXPOSED"])]
    scenes = core.merge_hits(hits, 60)
    core.save_thumbnails(scenes, {10.0: _closeup()}, hits, tmp_path / "t")
    assert _sharpest_edge(_img(scenes[0].thumbnail_light)) < 0.2 * _sharpest_edge(_closeup())


def test_details_csv_has_every_label(tmp_path):
    import csv

    scenes, _ = _scene_and_hits()
    scenes[0].certainty = "less sure"
    scenes[0].thumbnail = "/secret/scene_001.jpg"
    frames = [core.FrameInfo(10.0, [{"class": "FEMALE_BREAST_EXPOSED", "score": 0.81},
                                    {"class": "FACE_MALE", "score": 0.66}], nsfw=0.42, woman=0.12),
              core.FrameInfo(40.0, [], nsfw=0.05, woman=0.5)]
    path = core.export_lists(scenes, "movie.mp4", tmp_path, frames=frames)["details"]
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    assert [r["scene"] for r in rows] == ["1", ""]
    assert rows[0]["nudenet"] == "FEMALE_BREAST_EXPOSED:0.81" and rows[0]["faces"] == "FACE_MALE:0.66"
    assert rows[0]["explicit_score"] == "0.42" and rows[0]["woman_score"] == "0.12"
    assert rows[0]["certainty"] == "less sure"
    assert "secret" not in open(path, encoding="utf-8").read()


def test_scenes_csv_columns_line_up(tmp_path):
    import csv

    scenes, _ = _scene_and_hits()
    rows = list(csv.reader(open(core.export_lists(scenes, "movie.mp4", tmp_path)["csv"], encoding="utf-8")))
    assert rows[0][-1] == "certainty" and len(rows[0]) == len(rows[1]) and rows[1][-1] == "sure"


def test_details_csv_includes_quick_pass_scores(tmp_path):
    import csv

    scenes, _ = _scene_and_hits()
    path = core.export_lists(scenes, "movie.mp4", tmp_path, frames=[], quick_scores=[(4.0, 0.33), (6.0, 0.12)])["details"]
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    assert [(r["pass"], r["seconds"], r["explicit_score"]) for r in rows] == [("quick", "4.0", "0.33"), ("quick", "6.0", "0.12")]
