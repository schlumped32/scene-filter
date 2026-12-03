"""Scenes the owner adds, and overlapping ranges being filtered once."""
import csv

from scene_filter import core


def _scene(start, end, i=1, **kw):
    return core.Scene(index=i, start=start, end=end, first_seen=start, last_seen=end, peak_score=0.8, hits=3,
                      labels=["FEMALE_BREAST_EXPOSED"], **kw)


def test_merge_ranges():
    assert core.merge_ranges([(10, 20), (15, 30), (40, 50), (50, 55)]) == [(10, 30), (40, 55)]
    assert core.merge_ranges([]) == []


def test_render_joins_overlapping_ranges(monkeypatch, tmp_path):
    seen = {}

    def capture(src, dst, ranges, *a, **k):
        seen["ranges"] = ranges
        return ["ffmpeg"]
    monkeypatch.setattr(core, "build_ffmpeg_cmd", capture)
    monkeypatch.setattr(core, "probe", lambda p: {"duration": 100.0, "has_audio": False})
    monkeypatch.setattr(core, "_run_ffmpeg", lambda *a, **k: (0, ""))
    core.render("in.mp4", str(tmp_path / "out.mp4"), [_scene(10, 20), _scene(15, 30, 2)], mode="cut")
    assert seen["ranges"] == [(10, 30)]


def test_added_scene_label_and_lists(tmp_path):
    mine = _scene(50, 52, 2, added=True, missed="FEMALE_BREAST_EXPOSED", detail="Side view")
    assert mine.label_text() == "Added by you · Exposed breast"
    files = core.export_lists([_scene(10, 20), mine], "movie.mp4", tmp_path)
    rows = list(csv.DictReader(open(files["csv"], encoding="utf-8")))
    assert [r["source"] for r in rows] == ["scan", "you"]
    assert open(files["txt"], encoding="utf-8").read().splitlines()[3].endswith("(added by you)")


def test_kodi_file_has_no_overlaps(tmp_path):
    mine = _scene(15, 30, 2, added=True, missed="FEMALE_BREAST_EXPOSED")
    files = core.export_lists([_scene(10, 20), mine], "movie.mp4", tmp_path)
    assert open(files["edl"], encoding="utf-8").read() == "10.000\t30.000\t0\n"
