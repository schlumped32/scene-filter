"""Version 12: a second AI stretches scenes the detector found, never finds new ones."""
from scene_filter import core


def scene(start, end, i=1, labels=("FEMALE_BREAST_EXPOSED",), certainty="sure"):
    return core.Scene(index=i, start=start, end=end, first_seen=start + 3, last_seen=end - 3, peak_score=0.8, hits=6,
                      labels=list(labels), certainty=certainty)


def scores(pairs):
    return [(float(t), s) for t, s in pairs]


def test_start_moves_back_while_still_explicit():
    [s] = core.stretch_scenes([scene(100, 110)], scores((t, 0.9) for t in range(81, 100)), 30, 9000)
    assert (s.start, s.end) == (80, 110) and s.stretched == 20


def test_stops_at_a_clean_stretch():
    sc = scores([(t, 0.9) for t in range(95, 100)] + [(t, 0.1) for t in range(88, 95)] + [(t, 0.9) for t in range(75, 88)])
    [s] = core.stretch_scenes([scene(100, 110)], sc, 30, 9000)
    assert s.start == 94


def test_one_clean_frame_does_not_stop_it():
    sc = scores([(99, 0.9), (98, 0.2), (97, 0.9), (96, 0.9)])
    [s] = core.stretch_scenes([scene(100, 110)], sc, 30, 9000)
    assert s.start == 95


def test_end_moves_forward_too():
    [s] = core.stretch_scenes([scene(100, 110)], scores((t, 0.85) for t in range(111, 120)), 30, 9000)
    assert s.end == 120


def test_never_past_the_limit_or_the_movie():
    every = scores((t, 0.99) for t in range(0, 300))
    [s] = core.stretch_scenes([scene(100, 110)], every, 30, 9000)
    assert (s.start, s.end) == (70, 140)
    [s] = core.stretch_scenes([scene(5, 15)], every, 30, 20)
    assert (s.start, s.end) == (0, 20)


def test_never_creates_a_scene():
    assert core.stretch_scenes([], scores((t, 0.99) for t in range(0, 300)), 30, 9000) == []


def test_below_the_bar_changes_nothing():
    [s] = core.stretch_scenes([scene(100, 110)], scores((t, 0.79) for t in range(70, 140)), 30, 9000)
    assert (s.start, s.end, s.stretched) == (100, 110, 0)


def test_off_when_limit_is_zero():
    [s] = core.stretch_scenes([scene(100, 110)], scores((t, 0.99) for t in range(70, 140)), 0, 9000)
    assert (s.start, s.end) == (100, 110)


def test_scenes_that_now_overlap_become_one():
    a = scene(100, 110, 1, ["FEMALE_BREAST_EXPOSED"], "less sure")
    b = scene(130, 140, 2, ["BUTTOCKS_EXPOSED"])
    out = core.stretch_scenes([a, b], scores((t, 0.9) for t in range(111, 130)), 30, 9000)
    assert len(out) == 1
    m = out[0]
    assert (m.index, m.start, m.end, m.labels, m.certainty) == (1, 100, 140, ["BUTTOCKS_EXPOSED", "FEMALE_BREAST_EXPOSED"], "sure")


def test_edge_windows_cover_both_sides_once():
    # 30 s each side of each scene (not the scene itself), overlapping windows merged, kept inside the movie
    assert core.edge_windows([scene(100, 110)], 30, 9000) == [(70, 100), (110, 140)]
    assert core.edge_windows([scene(100, 110), scene(120, 200, 2)], 30, 9000) == [(70, 140), (200, 230)]
    assert core.edge_windows([scene(10, 20)], 30, 25) == [(0, 10), (20, 25)]


def test_defaults():
    assert core.DEFAULT_MERGE_GAP == 3 and core.DEFAULT_STRETCH == 30 and core.STRETCH_BAR == 0.8


def test_detail_log_has_edge_scores(tmp_path):
    p = tmp_path / "d.csv"
    core.export_details([scene(100, 110)], [core.FrameInfo(105, [{"class": "FEMALE_BREAST_EXPOSED", "score": 0.7}])], p,
                        edge_scores=[(99.0, 0.91)])
    import csv
    rows = list(csv.DictReader(open(p)))
    assert [(r["seconds"], r["edge_score"]) for r in rows] == [("99.0", "0.91"), ("105", "")]


def test_unknown_movie_length_never_flips_a_scene():
    a, b = scene(97, 104), scene(110, 120, 2)
    out = core.stretch_scenes([a, b], scores([(105, 0.9), (106, 0.9)]), 30, 0)
    assert all(s.end > s.start for s in out) and out[0].end >= 104
    assert core.edge_windows([scene(100, 110)], 30, 0) == [(70, 100), (110, 140)]


def test_scenes_under_a_second_apart_join():
    out = core.stretch_scenes([scene(100, 110), scene(110.5, 120, 2)], [], 30, 9000)
    assert [(s.start, s.end) for s in out] == [(100, 120)]


def test_shared_gap_counted_once():
    a, b = scene(97, 104), scene(127, 134, 2)
    [m] = core.stretch_scenes([a, b], scores((t, 0.9) for t in range(105, 127)), 30, 9000)
    assert (m.start, m.end) == (97, 134) and m.stretched == 23


def test_scan_keeps_scenes_when_the_edge_check_fails(monkeypatch, tmp_path):
    from scene_filter import judge
    monkeypatch.setattr(core, "probe", lambda p: {"duration": 200.0})
    monkeypatch.setattr(core, "detect_hits", lambda *a, **k: [core.Hit(50.0, 0.9, ["BUTTOCKS_EXPOSED"])])
    monkeypatch.setattr(judge, "ensure_clip_model", lambda progress=None: tmp_path / "broken.onnx")
    def broken(*a, **k):
        raise RuntimeError("bad model file")
    monkeypatch.setattr(core, "edge_scores", broken)
    r = core.scan("movie.mp4", tmp_path, double_check=False, thumbnails=False)
    assert len(r.scenes) == 1 and r.edges is False


def test_scan_stretches_on_the_quick_path(monkeypatch, tmp_path):
    from scene_filter import judge
    monkeypatch.setattr(core, "probe", lambda p: {"duration": 200.0})
    monkeypatch.setattr(core, "detect_hits", lambda *a, **k: [core.Hit(50.0, 0.9, ["BUTTOCKS_EXPOSED"])])
    monkeypatch.setattr(judge, "ensure_clip_model", lambda progress=None: tmp_path / "clip.onnx")
    monkeypatch.setattr(core, "edge_scores", lambda *a, **k: [(float(t), 0.9) for t in range(40, 47)])
    r = core.scan("movie.mp4", tmp_path, double_check=False, thumbnails=False)
    assert r.edges is True and r.scenes[0].start == 39
    off = core.scan("movie.mp4", tmp_path, double_check=False, thumbnails=False, stretch=0)
    assert off.edges is None and off.scenes[0].start == 47
