"""Saving on Windows: a list open in Excel is locked, and the save must say so plainly."""
import os

import gradio as gr
import pytest

from scene_filter import core


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SCENE_FILTER_OUTPUT", str(tmp_path / "out"))
    import app as app_module
    return app_module


def _state(tmp_path):
    scenes = [core.Scene(index=1, start=10, end=20, first_seen=11, last_seen=19, peak_score=0.8, hits=3,
                         labels=["FEMALE_BREAST_EXPOSED"])]
    return {"path": str(tmp_path / "movie.mp4"), "run_dir": str(tmp_path), "scenes": scenes}


def test_saving_leaves_the_scans_list_alone(app, tmp_path):
    (tmp_path / "movie_scenes.csv").write_text("the scan's own list\n")
    app.do_export(_state(tmp_path), [1], next(k for k, v in app.MODE_LABELS.items() if v == "none"), False)
    assert (tmp_path / "movie_scenes.csv").read_text() == "the scan's own list\n"
    assert (tmp_path / "movie_ticked_scenes.csv").exists()


def test_locked_file_gives_a_plain_message(app, tmp_path, monkeypatch):
    def locked(*a, **k):
        raise PermissionError(13, "Permission denied", os.path.join(str(tmp_path), "movie_ticked_scenes.csv"))
    monkeypatch.setattr(core, "export_lists", locked)
    with pytest.raises(gr.Error) as e:
        app.do_export(_state(tmp_path), [1], next(iter(app.MODE_LABELS)), False)
    assert "movie_ticked_scenes.csv" in str(e.value) and "Excel" in str(e.value)
