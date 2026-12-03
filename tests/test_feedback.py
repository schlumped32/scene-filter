"""Typed times, notes remembered per movie, and the feedback file."""
import csv

import pytest

import feedback
from scene_filter import core
from scene_filter.core import FrameInfo


def _scene(start, end, i=1):
    return core.Scene(index=i, start=start, end=end, first_seen=start, last_seen=end, peak_score=0.8, hits=3,
                      labels=["FEMALE_BREAST_EXPOSED"])


def test_parse_time_formats():
    assert feedback.parse_time("1:40:27") == 6027
    assert feedback.parse_time("100:27") == 6027
    assert feedback.parse_time("6027") == 6027
    assert feedback.parse_time("1:40:27.5") == 6027.5
    assert feedback.parse_time(" 0:05 ") == 5


@pytest.mark.parametrize("bad", ["1:4O:27", "", "61:99", "-5", "1:2:3:4"])
def test_parse_time_rejects(bad):
    with pytest.raises(ValueError, match="Use 1:40:27"):
        feedback.parse_time(bad)


def test_added_scene_checks():
    with pytest.raises(ValueError, match="end time must be after"):
        feedback.added_scene("1:00", "0:50", "FEMALE_BREAST_EXPOSED", "", "", 120)
    with pytest.raises(ValueError, match="past the end of the movie"):
        feedback.added_scene("1:00", "2:30", "FEMALE_BREAST_EXPOSED", "", "", 120)
    with pytest.raises(ValueError, match="what was missed"):
        feedback.added_scene("1:00", "1:10", "", "", "", 120)
    with pytest.raises(ValueError, match="Use 1:40:27"):   # a time typo is named before a missing choice
        feedback.added_scene("1:4O", "1:50", "", "", "", 120)
    s = feedback.added_scene("1:40:27", "1:40:29", "FEMALE_BREAST_EXPOSED", "Side view", "dim", 9000)
    assert s.added and s.include and s.labels == ["FEMALE_BREAST_EXPOSED"] and s.start == 6027 and s.end == 6029
    assert (s.detail, s.note) == ("Side view", "dim")


def test_notes_follow_the_movie(tmp_path):
    n = feedback.Notes("/m/a.mp4", [{"start": 1.0, "end": 2.0, "missed": "BUTTOCKS_EXPOSED", "detail": "", "note": ""}], [])
    feedback.save_notes(n, tmp_path)
    assert feedback.load_notes("/m/a.mp4", tmp_path).added == n.added
    other = feedback.load_notes("/m/b.mp4", tmp_path)
    assert other.added == [] and other.wrong == []


def test_corrupt_notes_file_is_ignored(tmp_path):
    p = feedback.notes_path("/m/a.mp4", tmp_path)
    p.parent.mkdir(parents=True)
    p.write_text("{nope")
    n = feedback.load_notes("/m/a.mp4", tmp_path)
    assert n.added == [] and n.wrong == []


def test_apply_notes_on_rescan():
    notes = feedback.Notes("/m/a.mp4",
                           [{"start": 50.0, "end": 52.0, "missed": "BUTTOCKS_EXPOSED", "detail": "Dark scene", "note": ""}],
                           [{"start": 99.0, "end": 111.0, "kind": "A man", "detail": "", "note": ""}])
    scenes, wrong = feedback.apply_notes([_scene(10, 20), _scene(100, 110, 2)], notes, 200)
    assert [s.index for s in scenes] == [1, 2, 3]
    assert scenes[1].added and scenes[1].start == 50 and scenes[1].detail == "Dark scene"
    assert set(wrong) == {3} and wrong[3]["kind"] == "A man" and scenes[2].include is False


def test_record_round_trips():
    scenes = [_scene(10, 20), feedback.added_scene("0:50", "0:52", "BUTTOCKS_EXPOSED", "", "", 200)]
    n = feedback.record(feedback.Notes("/m/a.mp4", [], []), scenes, {1: {"kind": "No nudity", "detail": "", "note": ""}})
    assert n.added[0]["start"] == 50 and n.added[0]["missed"] == "BUTTOCKS_EXPOSED"
    assert n.wrong == [{"start": 10, "end": 20, "kind": "No nudity", "detail": "", "note": ""}]


def test_feedback_file_rows(tmp_path):
    mine = feedback.added_scene("0:50", "0:52", "FEMALE_BREAST_EXPOSED", "Side view", "dim", 200)
    mine.index = 2
    frames = [FrameInfo(49.0, [{"class": "FEMALE_BREAST_EXPOSED", "score": 0.61}, {"class": "FACE_FEMALE", "score": 0.9}]),
              FrameInfo(90.0, [{"class": "BUTTOCKS_EXPOSED", "score": 0.7}])]
    p = tmp_path / "movie_feedback.csv"
    feedback.write_feedback(p, [_scene(10, 20), mine], {1: {"kind": "A man", "detail": "", "note": "beach"}}, frames)
    rows = list(csv.DictReader(open(p, encoding="utf-8")))
    assert [r["type"] for r in rows] == ["wrong", "missed"]
    assert rows[0]["reason"] == "A man" and rows[0]["note"] == "beach"
    assert rows[1]["what"] == "Exposed breast" and rows[1]["detail"] == "Side view"
    assert "FEMALE_BREAST_EXPOSED:0.61" in rows[1]["nearby_scores"] and "FACE_" not in rows[1]["nearby_scores"]
    assert "BUTTOCKS" not in rows[1]["nearby_scores"]


def test_record_keeps_wrong_marks_this_scan_did_not_find():
    notes = feedback.Notes("/m/a.mp4", [], [{"start": 99.0, "end": 111.0, "kind": "A man", "detail": "", "note": ""}])
    n = feedback.record(notes, [_scene(10, 20)], {})          # a rescan that didn't find the 1:40 scene
    assert n.wrong == [{"start": 99.0, "end": 111.0, "kind": "A man", "detail": "", "note": ""}]
    n = feedback.record(n, [_scene(100, 110)], {})            # found again, and the owner pressed Undo
    assert n.wrong == []


def test_hand_edited_notes_with_unknown_values_are_skipped():
    notes = feedback.Notes("/m/a.mp4",
                           [{"start": 50.0, "end": 52.0, "missed": "<img src=x onerror=alert(1)>", "detail": "", "note": ""}],
                           [{"start": 9.0, "end": 21.0, "kind": "<b>x</b>", "detail": "", "note": ""}])
    scenes, wrong = feedback.apply_notes([_scene(10, 20)], notes, 200)
    assert len(scenes) == 1 and wrong == {}
