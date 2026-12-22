"""Version 13: dark frames are brightened for the detector; the close look is wider."""
import numpy as np

from scene_filter import core


def letterboxed(level, box=320, picture_h=180):
    """A square frame like the app makes: a picture of the given brightness between black bars."""
    f = np.zeros((box, box, 3), np.uint8)
    top = (box - picture_h) // 2
    rng = np.random.default_rng(0)
    pic = np.clip(rng.normal(level, 6, (picture_h, box, 3)), 1, 255).astype(np.uint8)
    f[top:top + picture_h] = pic
    return f


def test_dark_range_is_20_to_70():
    assert core.DARK_MIN == 20 and core.DARK_MAX == 70
    assert core.is_dark(letterboxed(40))
    assert core.is_dark(letterboxed(65))
    assert not core.is_dark(letterboxed(12))     # a fade or black frame: left alone
    assert not core.is_dark(letterboxed(110))    # a normally lit picture


def test_black_bars_are_ignored():
    # A normal picture with tall bars would look dark if the bars counted.
    assert not core.is_dark(letterboxed(110, picture_h=100))
    assert core.picture_brightness(letterboxed(110, picture_h=100)) > 100


def test_brighten_lifts_shadows_keeps_bars_and_bright_spots():
    f = letterboxed(40)
    f[150:170, 150:170] = 235                    # a lamp
    out = core.brighten(f)
    assert out.shape == f.shape and out.dtype == np.uint8
    assert core.picture_brightness(out) > 80
    assert out[:60].max() == 0                   # bars stay black
    assert out[155:165, 155:165].mean() > 215    # the lamp stays bright
    assert core.picture_brightness(f) < 45       # the original is untouched


def test_for_detector_only_changes_dark_frames():
    normal, dark = letterboxed(110), letterboxed(40)
    same, flag = core.for_detector(normal, True)
    assert same is normal and flag is False
    lifted, flag = core.for_detector(dark, True)
    assert flag is True and core.picture_brightness(lifted) > 80
    off, flag = core.for_detector(dark, False)
    assert off is dark and flag is False


class _Det:
    def __init__(self):
        self.seen = []

    def detect(self, frame):
        self.seen.append(core.picture_brightness(frame))
        return [{"class": "FEMALE_BREAST_EXPOSED", "score": 0.9}]


def test_quick_pass_shows_the_detector_brightened_frames_but_keeps_originals(monkeypatch):
    det = _Det()
    monkeypatch.setattr(core, "probe", lambda p: {"duration": 2.0})
    monkeypatch.setattr(core, "get_detector", lambda: det)
    monkeypatch.setattr(core, "scan_workers", lambda: (1, 1))
    monkeypatch.setattr(core, "iter_frames", lambda *a, **k: iter([(0.0, letterboxed(40)), (0.5, letterboxed(110))]))
    kept = {}
    core.detect_hits("m.mp4", 2.0, 0.5, keep_frames_for=kept, brighten_dark=True)
    assert det.seen[0] > 80 and 100 < det.seen[1] < 120
    assert core.picture_brightness(kept[0.0]) < 45     # previews come from the original frame


def test_close_look_marks_brightened_frames(monkeypatch):
    det = _Det()
    monkeypatch.setattr(core, "make_detector", lambda *a, **k: det)
    monkeypatch.setattr(core, "scan_workers", lambda: (1, 1))
    monkeypatch.setattr(core, "iter_frames", lambda *a, **k: iter([(10.0, letterboxed(40)), (10.2, letterboxed(110))]))
    frames = core.refine_frames("m.mp4", [(9.0, 11.0)], 0.5, brighten_dark=True)
    assert [f.brightened for f in frames] == [True, False]


def test_close_look_margin_unchanged():
    # A 5 s margin was tried and dropped: ~3x the close-look work, and Beau Is Afraid's missed end of scene had
    # already been looked at closely (it scored too low).
    assert core.REFINE_MARGIN == 1.0


def test_detail_log_marks_brightened(tmp_path):
    import csv
    p = tmp_path / "d.csv"
    core.export_details([], [core.FrameInfo(1.0, [], brightened=True), core.FrameInfo(2.0, [])], p)
    assert [r["brightened"] for r in csv.DictReader(open(p))] == ["yes", ""]
