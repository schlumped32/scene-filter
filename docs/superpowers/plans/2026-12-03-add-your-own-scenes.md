# Add Your Own Scenes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the owner add scenes the scan missed (with what/why), mark flagged scenes wrong (with why), and get one feedback file per movie for tuning.

**Architecture:** A new plain-Python module `app/feedback.py` holds time parsing, the per-movie notes store, applying notes to a fresh scan, and the feedback CSV. The scene list (`app/scene_list.py`) gains row controls that fire custom events (`trigger('remove'|'wrong'|'unwrong', data)`) handled in `app/app.py`; an Add form under the list calls an add handler. `core.render` joins overlapping ranges so added scenes that overlap flagged ones are filtered once.

**Tech Stack:** Python 3.12, Gradio 6.32 (`gr.HTML` subclass with `js_on_load` + `trigger`), ffmpeg via core, pytest, Playwright smoke test.

**Spec:** `docs/superpowers/specs/2026-12-03-add-your-own-scenes-design.md`

## Global Constraints

- Treatment is the movie-wide Save choice (blur / black screen / cut); no per-scene treatment.
- No built-in player; no pictures in the feedback file; added scenes have no preview and no confidence bar.
- "What was missed?" choices = `core.ALL_CLASSES` labels (Look-for list). Required.
- "More detail" choices, exactly: `Side view`, `Far away / small in the frame`, `Dark scene`, `Very brief`, `Partly covered`. Optional.
- "Wrong?" choices, exactly: `No nudity`, `A man`, `Artwork / statue`, `Other`. Plus "More detail" (same five, optional) and a note (optional). Marking wrong unticks the scene.
- Times accept `1:40:27`, `100:27`, `6027`, decimals allowed; end > start; end ≤ movie length. No padding added to typed times.
- Notes remembered per movie (keyed by the movie's full path) across rescans; feedback file `<movie>_feedback.csv` written whenever something is added/removed/marked, and on Save.
- Row tag for added scenes: `Added by you · <category label>`.
- Version 12.

## Review Focus

1. Added scene overlapping a flagged one, saved with **Cut out**: cut shift must not double-count (audio/video desync) → Task 1 test `test_render_joins_overlapping_ranges`.
2. Ticks survive add/remove: adding a scene must not re-tick a scene the owner unticked → Task 3 test `test_add_keeps_existing_ticks`.
3. Rescan of the same movie restores added scenes and wrong marks (wrong scene unticked); a different movie gets none → Task 2 tests `test_notes_follow_the_movie`, `test_apply_notes_on_rescan`.
4. Bad time input (`1:4O:27`, `61:99`, empty, end before start, past the end) gives a plain message, never a crash → Task 2 `test_parse_time_*` and Task 3 `test_add_rejects_bad_times`.
5. Notes file that's missing, empty or corrupt (hand-edited) → treated as no notes, never a crash → Task 2 `test_corrupt_notes_file_is_ignored`.

---

### Task 1: Scenes know they were added; overlapping ranges filtered once

**Files:**
- Modify: `app/scene_filter/core.py` (Scene dataclass; `export_lists`; `render`)
- Test: `tests/test_added_scenes.py` (create)

**Interfaces:**
- Produces: `Scene.added: bool = False`, `Scene.missed: str = ""` (category key), `Scene.detail: str = ""`, `Scene.note: str = ""`; `core.merge_ranges(ranges: list[tuple[float, float]]) -> list[tuple[float, float]]` (sorted, overlapping or touching joined); `Scene.label_text()` returns `"Added by you · " + ALL_CLASSES[missed]` when `added`.

- [ ] **Step 1: Write the failing tests** in `tests/test_added_scenes.py`:
  - `test_merge_ranges`: `core.merge_ranges([(10,20),(15,30),(40,50),(50,55)]) == [(10,30),(40,55)]`; `merge_ranges([]) == []`.
  - `test_render_joins_overlapping_ranges`: monkeypatch `core.build_ffmpeg_cmd` to capture `ranges`, `core.probe` → `{"duration": 100.0, "has_audio": False}`, `core._run_ffmpeg` → `(0, "")`; render two included scenes 10–20 and 15–30 → captured ranges `[(10, 30)]`.
  - `test_added_scene_label_and_lists`: an added Scene (`added=True, missed="FEMALE_BREAST_EXPOSED", detail="Side view"`) → `label_text() == "Added by you · Exposed breast"`; `export_lists` CSV has a last column `source` = `you` (scan scenes `scan`); the `.txt` line ends with `(added by you)`.
- [ ] **Step 2: Run** `$PY -m pytest tests/test_added_scenes.py -q` → FAIL.
- [ ] **Step 3: Implement** the fields, `merge_ranges`, `label_text` branch, CSV `source` column (after `certainty`), txt suffix, and `render` using `merge_ranges(...)` on the included ranges. Update `tests/test_previews.py::test_scenes_csv_columns_line_up` if it pins the column list.
- [ ] **Step 4: Run** full `$PY -m pytest tests/ -q` → all pass.
- [ ] **Step 5: Commit** `Scenes can be added by you; overlapping ranges filtered once`.

### Task 2: `feedback.py` — parsing, notes store, rescan, feedback file

**Files:**
- Create: `app/feedback.py`
- Test: `tests/test_feedback.py`

**Interfaces:**
- Consumes: Task 1 Scene fields; `core.FrameInfo`, `core.fmt_ts`, `core.ALL_CLASSES`.
- Produces:
  - `DETAILS = ["Side view", "Far away / small in the frame", "Dark scene", "Very brief", "Partly covered"]`, `WRONG = ["No nudity", "A man", "Artwork / statue", "Other"]`.
  - `parse_time(text: str) -> float` — raises `ValueError` with a plain message (e.g. `"Couldn't read '1:4O:27' as a time. Use 1:40:27, 100:27 or seconds."`).
  - `added_scene(start_text, end_text, missed: str, detail: str, note: str, duration: float) -> Scene` — `added=True`, `include=True`, `peak_score=0`, `hits=0`, `first_seen=start`, `last_seen=end`, `labels=[missed]`; `ValueError` for end ≤ start (`"The end time must be after the start time."`), end > duration > 0 (`"That's past the end of the movie (H:MM:SS)."`), missing category.
  - `@dataclass Notes: movie: str; added: list[dict]; wrong: list[dict]` (dict keys: `start, end, missed|kind, detail, note`).
  - `notes_path(movie: str, root: Path) -> Path` = `root / "notes" / f"{stem}_{sha1(abspath)[:10]}.json"`; `load_notes(movie, root) -> Notes` (missing/corrupt → empty); `save_notes(notes, root) -> None`.
  - `apply_notes(scenes: list[Scene], notes: Notes, duration: float) -> tuple[list[Scene], set[int]]` — returns scan scenes + added scenes sorted by start, renumbered 1..n, and the set of indexes marked wrong (a scan scene is wrong if its midpoint lies inside a saved wrong range); wrong scenes get `include=False`.
  - `record(notes: Notes, scenes: list[Scene], wrong: dict[int, dict]) -> Notes` — rebuilds `notes.added` from added scenes and `notes.wrong` from `wrong` (scene index → `{kind, detail, note}`) using each scene's start/end.
  - `write_feedback(path: Path, scenes: list[Scene], wrong: dict[int, dict], frames: list[FrameInfo]) -> None` — CSV columns `type,start,end,start_seconds,end_seconds,what,reason,detail,note,nearby_scores`; one row per added scene (`type=missed`, `what`=category label) and per wrong scene (`type=wrong`, `what`=`label_text()`, `reason`=kind); `nearby_scores` = `t:CLASS:score` (body labels ≥0.2, faces excluded) for frames within 3 s of the range, `;`-joined, at most 40.

- [ ] **Step 1: Write the failing tests** in `tests/test_feedback.py`:
  - `test_parse_time_formats`: `"1:40:27"→6027`, `"100:27"→6027`, `"6027"→6027`, `"1:40:27.5"→6027.5`, `" 0:05 "→5`.
  - `test_parse_time_rejects`: `"1:4O:27"`, `""`, `"61:99"`, `"-5"`, `"1:2:3:4"` raise `ValueError` whose text contains `"Use 1:40:27"`.
  - `test_added_scene_checks`: end before start, past `duration=120`, empty category each raise `ValueError` with the messages above; a good one has `added`, `include`, `labels == ["FEMALE_BREAST_EXPOSED"]`, `start == 6027`.
  - `test_notes_follow_the_movie(tmp_path)`: save notes for `/m/a.mp4`; `load_notes("/m/a.mp4")` returns them, `load_notes("/m/b.mp4")` is empty.
  - `test_corrupt_notes_file_is_ignored(tmp_path)`: write `"{nope"` to the notes path → `load_notes` returns empty Notes.
  - `test_apply_notes_on_rescan`: scan scenes 10–20 and 100–110; notes with one added 50–52 and one wrong 99–111 (`A man`) → 3 scenes numbered 1,2,3 by start, the added one in the middle; wrong set `{3}`; scene 3 `include is False`.
  - `test_feedback_file_rows(tmp_path)`: one added + one wrong → 2 rows with `type` `missed`/`wrong`, `what` `Exposed breast`, `reason` `A man`, `nearby_scores` containing `FEMALE_BREAST_EXPOSED:0.61` from a frame 1 s before the added range and no `FACE_` entries.
- [ ] **Step 2: Run** `$PY -m pytest tests/test_feedback.py -q` → FAIL.
- [ ] **Step 3: Implement** `app/feedback.py` per the Interfaces (no Gradio imports).
- [ ] **Step 4: Run** full suite → pass.
- [ ] **Step 5: Commit** `Feedback: parse times, remember notes per movie, write the feedback file`.

### Task 3: Screen — Add form, ✕, Wrong?/Undo, wiring

**Files:**
- Modify: `app/scene_list.py`, `app/review.py` (`scene_rows`), `app/app.py`, `app/theme.py` (only if new classes need styling beyond `_CSS`)
- Modify: `tests/ui/fake_app.py`, `tests/ui/smoke.cjs`
- Test: `tests/test_save.py` (extend) or new `tests/test_review_actions.py`

**Interfaces:**
- Consumes: Task 2 functions.
- Produces:
  - `review.scene_rows(scenes, wrong: dict[int, dict] | None = None)` rows add `added: bool`, `wrong: str | None` (kind) ; added rows have `confidence: None`.
  - `SceneList` template: added rows show `✕` (`data-remove`), no confidence bar; scan rows show `Wrong?` (`data-wrong`) opening an inline form (Wrong select from `WRONG`, More detail select from `DETAILS` with a blank first option, note input, `Mark wrong` button) that calls `trigger('wrong', {index, kind, detail, note})`; marked rows show `Wrong: <kind>` + `Undo` → `trigger('unwrong', {index})`; ✕ → `trigger('remove', {index})`. Choices are passed as props (`wrong_choices`, `detail_choices`) so copy lives in Python.
  - `app.py` state gains `"wrong": dict[int, dict]`, `"notes": Notes`, `"frames"`, `"duration"`. Handlers, each returning `(state, picks, files, result)`:
    - `do_add(state, picked, start, end, missed_label, detail, note)` — `gr.Error` with the ValueError text on bad input; keeps current ticks (by scene identity across renumbering) and ticks the new one.
    - `do_remove(state, picked, evt: gr.EventData)`, `do_wrong(state, picked, evt)`, `do_unwrong(state, picked, evt)` (unwrong re-ticks).
    - Each saves notes and rewrites `<run_dir>/<stem>_feedback.csv`.
  - `do_scan`: after scanning, `apply_notes` from `load_notes(path, OUTPUT_DIR)`; initial ticks = all except wrong. `do_export` also writes the feedback file.
  - Add form (under the list, inside the Review card, visible after a scan): two Textboxes (`Start`, `End`, placeholder `1:40:27`), Dropdown `What was missed?` (Look-for labels), Dropdown `More detail` (blank + DETAILS), Textbox `Note (optional)`, Button `Add scene`. Heading text `Add a scene the scan missed`.

- [ ] **Step 1: Write the failing tests** (call app handlers directly like `tests/test_save.py`):
  - `test_add_keeps_existing_ticks`: state with scenes 1,2 where only 2 is ticked; add 5:00–5:10 → returned SceneList value ticks the old scene 2 (by its times) and the new one, not scene 1.
  - `test_add_rejects_bad_times`: `"1:4O:27"` → `gr.Error` containing `Use 1:40:27`.
  - `test_wrong_unticks_and_writes_feedback`: wrong on scene 1 (`A man`) → scene 1 not ticked; `<stem>_feedback.csv` in run_dir has a `wrong` row with `A man`; Undo re-ticks it.
  - `test_rescan_restores_notes`: add a scene, then `do_scan` the same movie (patch `core.scan`) → the added scene is back.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** template/JS/CSS, rows, handlers, form, wiring (`picks.remove/wrong/unwrong` via the custom events). `fake_app.py` needs no detector changes.
- [ ] **Step 4: Extend `smoke.cjs`** (before the existing untick/save): fill Start `0:40`, End `0:44`, pick `Exposed buttocks`, `Side view`, click `Add scene` → a row tagged `Added by you · Exposed buttocks`, ticked; click `Wrong?` on scene 1, choose `No nudity`, `Mark wrong` → scene 1 unticked and shows `Wrong: No nudity`; click `Undo` → ticked again; ✕ removes the added row. Bad time `1:4O` shows the plain error. Keep all existing checks (adjust expected counts).
- [ ] **Step 5: Run** unit tests and the smoke test (light, dark, switch) → PASS.
- [ ] **Step 6: Commit** `Add your own scenes and mark wrong ones from the scene list`.

### Task 4: Version 12, notes, review

- [ ] `app/VERSION` → `12`; `release-notes/v12.md` (plain language: adding scenes, Wrong?, the feedback file to send, times format, remembered per movie); README section on the feedback file if README describes outputs.
- [ ] Full tests + smoke → pass. Commit, push `add-your-own-scenes`.
- [ ] Fresh reviewer (opus) on the branch; fix Critical/Important; merge to main; push; owner clicks Run workflow.
