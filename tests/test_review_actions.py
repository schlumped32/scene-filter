"""Adding scenes, removing them, and marking flagged scenes wrong, through the app's own handlers."""
import csv

import gradio as gr
import pytest

from scene_filter import core


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SCENE_FILTER_OUTPUT", str(tmp_path / "out"))
    import app as app_module
    monkeypatch.setattr(app_module, "OUTPUT_DIR", tmp_path / "out")
    return app_module


def _scene(start, end, i):
    return core.Scene(index=i, start=start, end=end, first_seen=start, last_seen=end, peak_score=0.8, hits=3,
                      labels=["FEMALE_BREAST_EXPOSED"])


def _state(app, tmp_path):
    import feedback
    movie = str(tmp_path / "movie.mp4")
    return {"path": movie, "run_dir": str(tmp_path), "scenes": [_scene(10, 20, 1), _scene(100, 110, 2)],
            "wrong": {}, "notes": feedback.Notes(movie), "frames": [], "duration": 600.0}


def _ticked(picks):
    return sorted(int(i) for i in picks.value)


def _evt(**data):
    return gr.EventData(None, data)


def test_add_keeps_existing_ticks(app, tmp_path):
    st = _state(app, tmp_path)
    st, picks, files, msg = app.do_add(st, [2], "5:00", "5:10", "BUTTOCKS_EXPOSED", "Side view", "")
    by_start = {s.start: s.index for s in st["scenes"]}
    assert _ticked(picks) == sorted([by_start[100], by_start[300]])
    assert [s.start for s in st["scenes"]] == [10, 100, 300]


def test_add_rejects_bad_times(app, tmp_path):
    with pytest.raises(gr.Error, match="Use 1:40:27"):
        app.do_add(_state(app, tmp_path), [1, 2], "1:4O:27", "1:41:00", "BUTTOCKS_EXPOSED", "", "")


def test_remove_drops_only_added_scenes(app, tmp_path):
    st, picks, *_ = app.do_add(_state(app, tmp_path), [1, 2], "0:50", "0:52", "BUTTOCKS_EXPOSED", "", "")
    added = next(s.index for s in st["scenes"] if s.added)
    st, picks, *_ = app.do_remove(st, picks.value, _evt(index=added))
    assert [s.start for s in st["scenes"]] == [10, 100] and _ticked(picks) == [1, 2]
    st, picks, *_ = app.do_remove(st, picks.value, _evt(index=1))   # a scan scene can't be removed
    assert len(st["scenes"]) == 2


def test_wrong_unticks_and_writes_feedback(app, tmp_path):
    st, picks, files, msg = app.do_wrong(_state(app, tmp_path), [1, 2], _evt(index=1, kind="A man", detail="", note="beach"))
    assert _ticked(picks) == [2]
    rows = list(csv.DictReader(open(tmp_path / "movie_feedback.csv", encoding="utf-8")))
    assert [(r["type"], r["reason"], r["note"]) for r in rows] == [("wrong", "A man", "beach")]
    assert any(f.endswith("movie_feedback.csv") for f in files)
    st, picks, *_ = app.do_unwrong(st, picks.value, _evt(index=1))
    assert _ticked(picks) == [1, 2] and st["wrong"] == {}


def test_rescan_restores_notes(app, tmp_path, monkeypatch):
    movie = tmp_path / "movie.mp4"
    movie.write_bytes(b"x")
    report = lambda *a, **k: core.ScanReport([_scene(10, 20, 1), _scene(100, 110, 2)], 600.0, 2, True, [])
    monkeypatch.setattr(core, "scan", report)
    st, *_ = app.do_scan(None, str(movie), False, 5, core.DEFAULT_CLASSES, 2, 3, 3, 2, True)
    st, *_ = app.do_add(st, [1, 2], "0:50", "0:52", "BUTTOCKS_EXPOSED", "", "")
    st, *_ = app.do_wrong(st, [1, 2, 3], _evt(index=3, kind="No nudity", detail="", note=""))
    st, _summary, picks, *_ = app.do_scan(None, str(movie), False, 5, core.DEFAULT_CLASSES, 2, 3, 3, 2, True)
    assert [s.added for s in st["scenes"]] == [False, True, False]
    assert _ticked(picks) == [1, 2] and 3 in st["wrong"]


def _lock_feedback(monkeypatch):
    import feedback

    def locked(path, *a, **k):
        raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(feedback, "write_feedback", locked)


def test_locked_feedback_file_keeps_screen_and_state_together(app, tmp_path, monkeypatch):
    _lock_feedback(monkeypatch)
    st, picks, files, msg = app.do_add(_state(app, tmp_path), [2], "5:00", "5:10", "BUTTOCKS_EXPOSED", "", "")
    assert "close it" in msg
    by_start = {s.start: s.index for s in st["scenes"]}
    assert len(picks.props["rows"]) == 3 and _ticked(picks) == sorted([by_start[100], by_start[300]])


def test_save_works_while_feedback_file_is_open(app, tmp_path, monkeypatch):
    _lock_feedback(monkeypatch)
    monkeypatch.setattr(core, "render", lambda *a, **k: "out.mp4")
    st = _state(app, tmp_path)
    st["wrong"] = {1: {"kind": "A man", "detail": "", "note": ""}}
    files, msg = app.do_export(st, [2], "Black screen", False)
    assert msg.startswith("Done.") and "close it" in msg


def test_double_click_remove_takes_only_one_scene(app, tmp_path):
    st, picks, *_ = app.do_add(_state(app, tmp_path), [1, 2], "0:50", "0:52", "BUTTOCKS_EXPOSED", "", "")
    st, picks, *_ = app.do_add(st, picks.value, "1:00", "1:02", "BUTTOCKS_EXPOSED", "", "")
    first = next(s for s in st["scenes"] if s.added)
    click = dict(index=first.index, start=first.start)
    st, picks, *_ = app.do_remove(st, picks.value, _evt(**click))
    st, picks, *_ = app.do_remove(st, picks.value, _evt(**click))   # second click of a double-click, list renumbered
    assert [s.start for s in st["scenes"] if s.added] == [60]
