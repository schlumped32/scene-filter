"""Scene certainty and per-label bars (version 11: one detector, no second AI)."""
from scene_filter import core
from scene_filter.core import FrameInfo

BREAST = "FEMALE_BREAST_EXPOSED"
CLASSES = core.DEFAULT_CLASSES


def det(cls, score, box=None):
    d = {"class": cls, "score": score}
    if box:
        d["box"] = box
    return d


def scenes_for(frames, threshold=0.45, merge_gap=3.0, padding=1.5):
    scenes, _ = core.build_scenes(frames, CLASSES, threshold, duration=120, padding=padding, merge_gap=merge_gap,
                                  needed=1, strong_single=core.STRONG_SINGLE)
    return scenes


def run(frames):
    [scene] = scenes_for(frames)
    return scene


def test_breast_scene_is_sure():
    assert run([FrameInfo(t, [det(BREAST, 0.8)]) for t in (10, 10.5, 11)]).certainty == "sure"


def test_same_spot_called_male_chest_is_less_sure_but_kept():
    frames = [FrameInfo(t, [det(BREAST, 0.6, [100, 100, 40, 40]), det("MALE_BREAST_EXPOSED", 0.7, [102, 98, 42, 40])])
              for t in (10, 10.5, 11)]
    scene = run(frames)
    assert scene.certainty == "less sure" and scene.include is True


def test_love_scene_with_mans_chest_and_face_elsewhere_stays_sure():
    frames = [FrameInfo(t, [det(BREAST, 0.8, [100, 100, 40, 40]), det("MALE_BREAST_EXPOSED", 0.6, [400, 120, 60, 50]),
                            det("FACE_MALE", 0.8, [380, 20, 50, 50])]) for t in (10, 10.5, 11)]
    assert run(frames).certainty == "sure"


def test_genital_labels_need_point_seven():
    weak = [FrameInfo(t, [det("MALE_GENITALIA_EXPOSED", 0.64), det("FEMALE_GENITALIA_EXPOSED", 0.64)])
            for t in (10, 10.5, 11)]
    strong = [FrameInfo(t, [det("MALE_GENITALIA_EXPOSED", 0.72)]) for t in (40, 40.5, 41)]
    scenes = scenes_for(weak + strong, threshold=0.45)
    assert [(s.first_seen, s.labels) for s in scenes] == [(40, ["MALE_GENITALIA_EXPOSED"])]


def test_other_labels_still_follow_sensitivity():
    assert scenes_for([FrameInfo(t, [det(BREAST, 0.5)]) for t in (10, 10.5)], threshold=0.45)


def test_join_setting_still_joins_far_moments():
    frames = [FrameInfo(10, [det(BREAST, 0.8)]), FrameInfo(35, [det(BREAST, 0.8)])]   # 25 s apart
    assert len(scenes_for(frames, merge_gap=30, padding=core.DEFAULT_PADDING)) == 1
    assert len(scenes_for(frames, merge_gap=core.DEFAULT_MERGE_GAP, padding=core.DEFAULT_PADDING)) == 2
    assert core.DEFAULT_PADDING == 3
