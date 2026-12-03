"""The owner's own input: scenes the scan missed, flagged scenes marked wrong, and the feedback file that carries both
back for tuning.

Notes are remembered per movie (keyed by its full path) in the output folder, so a rescan keeps them. Text only:
no pictures are ever written here. Plain functions with no Gradio in them.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from scene_filter.core import ALL_CLASSES, FrameInfo, Scene, fmt_ts

DETAILS = ["Side view", "Far away / small in the frame", "Dark scene", "Very brief", "Partly covered"]
WRONG = ["No nudity", "A man", "Artwork / statue", "Other"]
NEARBY = 3.0       # seconds around a scene whose detector scores go into the feedback file
MAX_NEARBY = 40

_TIME = re.compile(r"^(?:(\d+):)?(?:(\d+):)?(\d+(?:\.\d+)?)$")


def parse_time(text: str) -> float:
    """"1:40:27", "100:27" or "6027" (decimals allowed) -> seconds."""
    t = (text or "").strip()
    m = _TIME.match(t)
    bad = ValueError(f"Couldn't read '{t}' as a time. Use 1:40:27, 100:27 or seconds.")
    if not m:
        raise bad
    parts = [p for p in m.groups() if p is not None]
    *bigger, secs = parts
    if len(bigger) == 2 and int(bigger[1]) >= 60 or bigger and float(secs) >= 60:
        raise bad
    total = 0.0
    for p in bigger:
        total = total * 60 + int(p)
    return total * 60 + float(secs) if bigger else float(secs)


def added_scene(start_text: str, end_text: str, missed: str, detail: str, note: str, duration: float) -> Scene:
    """A scene the owner typed in: exactly the times given (no padding), ticked."""
    start, end = parse_time(start_text), parse_time(end_text)   # a typo in a time is reported first
    if not missed:
        raise ValueError("Pick what was missed.")
    if end <= start:
        raise ValueError("The end time must be after the start time.")
    if duration > 0 and end > duration:
        raise ValueError(f"That's past the end of the movie ({fmt_ts(duration)}).")
    return Scene(index=0, start=start, end=end, first_seen=start, last_seen=end, peak_score=0.0, hits=0,
                 labels=[missed], added=True, missed=missed, detail=detail or "", note=(note or "").strip())


@dataclass
class Notes:
    movie: str
    added: list[dict] = field(default_factory=list)   # {start, end, missed, detail, note}
    wrong: list[dict] = field(default_factory=list)   # {start, end, kind, detail, note}


def notes_path(movie: str, root: Path) -> Path:
    key = hashlib.sha1(os.path.abspath(movie).encode("utf-8")).hexdigest()[:10]
    return Path(root) / "notes" / f"{Path(movie).stem}_{key}.json"


def load_notes(movie: str, root: Path) -> Notes:
    """This movie's notes; none if there are none yet or the file can't be read."""
    try:
        data = json.loads(notes_path(movie, root).read_text(encoding="utf-8"))
        return Notes(movie, [dict(a) for a in data.get("added", [])], [dict(w) for w in data.get("wrong", [])])
    except (OSError, ValueError, AttributeError, TypeError):
        return Notes(movie)


def save_notes(notes: Notes, root: Path) -> None:
    p = notes_path(notes.movie, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"movie": notes.movie, "added": notes.added, "wrong": notes.wrong}, indent=2),
                 encoding="utf-8")


def renumber(scenes: list[Scene]) -> list[Scene]:
    scenes = sorted(scenes, key=lambda s: (s.start, s.end))
    for i, s in enumerate(scenes, 1):
        s.index = i
    return scenes


def apply_notes(scenes: list[Scene], notes: Notes, duration: float) -> tuple[list[Scene], dict[int, dict]]:
    """A fresh scan plus the owner's notes: added scenes back in, scenes marked wrong found again (a scene is the
    same one if its middle falls in a saved wrong range) and unticked. Returns the scenes and {index: wrong mark}."""
    mine = []
    for a in notes.added:
        if a.get("missed") not in ALL_CLASSES:   # hand-edited or damaged: skipped (it would be shown on screen)
            continue
        try:
            mine.append(Scene(index=0, start=float(a["start"]), end=float(a["end"]), first_seen=float(a["start"]),
                              last_seen=float(a["end"]), peak_score=0.0, hits=0, labels=[a.get("missed", "")],
                              added=True, missed=a.get("missed", ""), detail=a.get("detail", ""),
                              note=a.get("note", "")))
        except (KeyError, TypeError, ValueError):
            continue   # a hand-edited entry that can't be read is skipped, not fatal
    scenes = renumber(list(scenes) + mine)
    wrong: dict[int, dict] = {}
    for s in scenes:
        if s.added:
            continue
        mid = (s.start + s.end) / 2
        for w in notes.wrong:
            if w.get("kind") not in WRONG:
                continue
            try:
                if float(w["start"]) <= mid <= float(w["end"]):
                    wrong[s.index] = {k: w.get(k, "") for k in ("kind", "detail", "note")}
                    s.include = False
                    break
            except (KeyError, TypeError, ValueError):
                continue
    return scenes, wrong


def _matches(s: Scene, w: dict) -> bool:
    try:
        return float(w["start"]) <= (s.start + s.end) / 2 <= float(w["end"])
    except (KeyError, TypeError, ValueError):
        return False


def record(notes: Notes, scenes: list[Scene], wrong: dict[int, dict]) -> Notes:
    """The notes as they stand on screen now. Wrong marks for scenes this scan didn't find (a rescan at a lower
    sensitivity, say) are kept, so they come back when the scene does."""
    found = [s for s in scenes if not s.added]
    unseen = [w for w in notes.wrong if not any(_matches(s, w) for s in found)]
    notes.added = [{"start": s.start, "end": s.end, "missed": s.missed, "detail": s.detail, "note": s.note}
                   for s in scenes if s.added]
    notes.wrong = unseen + [{"start": s.start, "end": s.end,
                             **{k: wrong[s.index].get(k, "") for k in ("kind", "detail", "note")}}
                            for s in found if s.index in wrong]
    return notes


def _nearby(s: Scene, frames: list[FrameInfo]) -> str:
    found = [f"{f.t:.1f}:{d['class']}:{d['score']:.2f}"
             for f in frames if s.start - NEARBY <= f.t <= s.end + NEARBY
             for d in f.detections if not d["class"].startswith("FACE_") and d["score"] >= 0.2]
    return ";".join(found[:MAX_NEARBY])


def write_feedback(path: Path, scenes: list[Scene], wrong: dict[int, dict], frames: list[FrameInfo]) -> None:
    """One row per scene the owner added (type "missed") or marked wrong (type "wrong"), with the detector's scores
    from a few seconds around it. This is the file to send back for tuning."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["type", "start", "end", "start_seconds", "end_seconds", "what", "reason", "detail", "note",
                    "nearby_scores"])
        for s in scenes:
            if s.added:
                row = ["missed", ALL_CLASSES.get(s.missed, s.missed), "", s.detail, s.note]
            elif s.index in wrong:
                m = wrong[s.index]
                row = ["wrong", s.label_text(), m.get("kind", ""), m.get("detail", ""), m.get("note", "")]
            else:
                continue
            w.writerow([row[0], fmt_ts(s.start, True), fmt_ts(s.end, True), round(s.start, 3), round(s.end, 3),
                        *row[1:], _nearby(s, frames)])
