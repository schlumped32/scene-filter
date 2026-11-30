"""The second opinion and man-or-woman check, with stand-in detectors (no video or models needed)."""
from pathlib import Path

import numpy as np

from scene_filter import core
from scene_filter.core import FrameInfo

BREAST = "FEMALE_BREAST_EXPOSED"
CLASSES = core.DEFAULT_CLASSES


def det(cls, score):
    return {"class": cls, "score": score}


def scenes_for(frames, judge_on=True):
    scenes, _ = core.build_scenes(frames, CLASSES, threshold=0.45, judge_on=judge_on, duration=120,
                                  padding=1.5, merge_gap=3.0, needed=1, strong_single=core.STRONG_SINGLE)
    return scenes


def run(frames, judge_on=True):
    [scene] = scenes_for(frames, judge_on)
    return scene


# ---- the quick pass: CLIP can raise a moment NudeNet missed

class _FakeDetector:
    def detect(self, frame):
        return []


class _FakeJudge:
    """Scores 0.7 or 0.9 at chosen seconds; the frame's first pixel carries its sample number."""
    def __init__(self, scores_at):
        self.scores_at = scores_at

    def assess(self, frames):
        t = [int(f[0, 0, 0]) / 2.0 for f in frames]
        return (np.array([self.scores_at.get(x, 0.0) for x in t]), np.full(len(frames), 0.9))


def _quick_pass(monkeypatch, scores_at, clip_find):
    def frames(path, fps, start=0.0, length=None, box=core.FRAME_BOX):
        for i in range(60):  # 30 seconds at 2 frames a second
            f = np.zeros((box, box, 3), np.uint8)
            f[0, 0, 0] = i
            yield i / fps, f
    monkeypatch.setattr(core, "iter_frames", frames)
    monkeypatch.setattr(core, "probe", lambda p: {"duration": 30.0, "fps": 24, "has_audio": False})
    monkeypatch.setattr(core, "make_detector", lambda *a, **k: _FakeDetector())
    monkeypatch.setattr(core, "get_detector", lambda: _FakeDetector())
    monkeypatch.setattr(core, "make_judge", lambda path, threads=0: _FakeJudge(scores_at))
    return core.detect_hits("movie.mp4", 2.0, 0.3, CLASSES, workers=1, judge_path=Path("clip.onnx"),
                            clip_find=clip_find)


def test_clip_finds_a_moment_nudenet_missed(monkeypatch):
    hits = _quick_pass(monkeypatch, {20.0: 0.9}, core.CLIP_FIND)
    assert [(h.t, h.labels) for h in hits] == [(20.0, [core.EXPLICIT_PICTURE])]
    assert core.suspicious_windows(hits, 30.0) == [(19.0, 21.0)]


def test_animated_raises_clip_bar(monkeypatch):
    assert _quick_pass(monkeypatch, {20.0: 0.7}, core.CLIP_FIND)
    assert not _quick_pass(monkeypatch, {20.0: 0.7}, core.CLIP_FIND_ANIMATED)


# ---- certainty

def test_both_agree_is_sure():
    frames = [FrameInfo(t, [det(BREAST, 0.6)], nsfw=0.7, woman=0.9) for t in (10, 10.5, 11)]
    assert run(frames).certainty == "sure"


def test_only_one_ai_is_less_sure():
    frames = [FrameInfo(t, [det(BREAST, 0.6)], nsfw=0.1, woman=0.9) for t in (10, 10.5, 11)]
    assert run(frames).certainty == "less sure"


def test_male_signals_demote_not_delete():
    frames = [FrameInfo(t, [det(BREAST, 0.8)], nsfw=0.8, woman=0.1) for t in (10, 10.5, 11)]
    scene = run(frames)
    assert scene.include is True and scene.certainty == "less sure"


def test_male_chest_and_only_male_faces_count_as_male_without_clip():
    frames = [FrameInfo(10, [det_box(BREAST, 0.8, [100, 100, 40, 40]),
                             det_box("MALE_BREAST_EXPOSED", 0.6, [100, 100, 40, 40])], None, None),
              FrameInfo(10.5, [det(BREAST, 0.8), det("FACE_MALE", 0.7)], None, None),
              FrameInfo(11, [det(BREAST, 0.8), det("FACE_MALE", 0.7), det("FACE_FEMALE", 0.6)], None, None)]
    assert run(frames, judge_on=False).certainty == "less sure"  # 2 of 3 frames point to a man


def test_no_faces_is_not_male():
    frames = [FrameInfo(t, [det(BREAST, 0.8)], nsfw=None, woman=None) for t in (10, 10.5, 11)]
    assert run(frames, judge_on=False).certainty == "sure"


def test_clip_alone_counts_a_frame_when_confident():
    frames = [FrameInfo(t, [], nsfw=0.9, woman=0.9) for t in (10, 10.5, 11)]
    scene = run(frames)
    assert scene.labels == [core.EXPLICIT_PICTURE] and scene.certainty == "sure"


def test_judge_off_matches_version_9():
    frames = [FrameInfo(10, [det(BREAST, 0.8)], None, None), FrameInfo(30, [det(BREAST, 0.3)], None, None),
              FrameInfo(50, [], nsfw=0.95, woman=0.9)]  # a CLIP score is ignored with the judge off
    hits = core.frame_hits(frames, CLASSES, 0.45, clip_confirm=None)
    assert [(h.t, h.labels) for h in hits] == [(10, [BREAST])]


# ---- review fixes

def det_box(cls, score, box):
    return {"class": cls, "score": score, "box": box}


def test_animated_raises_clip_bar_in_the_close_look_too():
    frames = [FrameInfo(10 + i / 6, [], nsfw=0.8, woman=0.9) for i in range(7)]
    assert scenes_for(frames)                                    # 0.8 counts normally...
    scenes, _ = core.build_scenes(frames, CLASSES, threshold=0.45, judge_on=True, duration=120, padding=1.5,
                                  merge_gap=3.0, needed=1, strong_single=core.STRONG_SINGLE,
                                  clip_confirm=core.CLIP_FIND_ANIMATED)
    assert scenes == []                                          # ...but not in an animated movie


def test_love_scene_with_mans_chest_elsewhere_stays_sure():
    frames = [FrameInfo(t, [det_box(BREAST, 0.8, [100, 100, 40, 40]),
                            det_box("MALE_BREAST_EXPOSED", 0.6, [400, 120, 60, 50]),
                            det_box("FACE_MALE", 0.8, [380, 20, 50, 50])], nsfw=0.8, woman=0.7)
              for t in (10, 10.5, 11)]
    assert run(frames).certainty == "sure"


def test_same_spot_called_both_is_a_male_signal():
    frames = [FrameInfo(t, [det_box(BREAST, 0.6, [100, 100, 40, 40]),
                            det_box("MALE_BREAST_EXPOSED", 0.7, [102, 98, 42, 40])], nsfw=0.8, woman=0.7)
              for t in (10, 10.5, 11)]
    assert run(frames).certainty == "less sure"


def test_clip_only_scene_is_not_man_checked():
    frames = [FrameInfo(t, [], nsfw=0.9, woman=0.1) for t in (10, 10.5, 11)]   # e.g. a nude man
    assert run(frames).certainty == "sure"


def test_quick_pass_scores_are_kept_for_the_log(monkeypatch):
    log = []
    def frames(path, fps, start=0.0, length=None, box=core.FRAME_BOX):
        for i in range(8):
            f = np.zeros((box, box, 3), np.uint8)
            f[0, 0, 0] = i
            yield i / fps, f
    monkeypatch.setattr(core, "iter_frames", frames)
    monkeypatch.setattr(core, "probe", lambda p: {"duration": 4.0, "fps": 24, "has_audio": False})
    monkeypatch.setattr(core, "get_detector", lambda: _FakeDetector())
    monkeypatch.setattr(core, "make_judge", lambda path, threads=0: _FakeJudge({0.0: 0.3, 2.0: 0.4}))
    core.detect_hits("m.mp4", 2.0, 0.3, CLASSES, workers=1, judge_path=Path("c"), clip_log=log)
    assert sorted(log) == [(0.0, 0.3), (1.0, 0.0), (2.0, 0.4), (3.0, 0.0)]   # one a second
