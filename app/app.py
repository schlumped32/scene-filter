"""Scene Filter: a local app that finds nudity in a movie file you own and makes a filtered copy.

Run:  python app.py      (opens http://127.0.0.1:7860 in your browser; nothing leaves your computer)
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import gradio as gr

import feedback
import review
import theme
from scene_list import SceneList
from scene_filter import core

APP_DIR = Path(__file__).resolve().parent
try:
    APP_VERSION = (APP_DIR / "VERSION").read_text(encoding="utf-8").strip()
except OSError:
    APP_VERSION = "?"
OUTPUT_DIR = Path(os.environ.get("SCENE_FILTER_OUTPUT", APP_DIR / "output"))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

VIDEO_TYPES = ["video", ".mp4", ".m4v", ".mkv", ".mov", ".avi", ".wmv", ".webm", ".mpg", ".mpeg", ".ts", ".m2ts"]
MODE_LABELS = {
    "Cut out": "cut",
    "Blur": "blur",
    "Black screen": "black",
    "Times only": "none",
}
CLASS_CHOICES = [(label, key) for key, label in core.ALL_CLASSES.items()]


IS_MAC = sys.platform == "darwin"
IS_WINDOWS = os.name == "nt"
CAN_PICK = IS_MAC or IS_WINDOWS
MOVIE_PATTERNS = ";".join(f"*{t}" for t in VIDEO_TYPES if t.startswith("."))

# Windows file picker: a standard Open dialog shown by PowerShell (built into Windows), kept on top of the browser.
WIN_PICKER = (
    "Add-Type -AssemblyName System.Windows.Forms;"
    "$o = New-Object System.Windows.Forms.Form -Property @{TopMost=$true; ShowInTaskbar=$false};"
    "$d = New-Object System.Windows.Forms.OpenFileDialog;"
    "$d.Title = 'Pick a movie for Scene Filter';"
    f"$d.Filter = 'Movies|{MOVIE_PATTERNS}|All files|*.*';"
    "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8;"
    "if ($d.ShowDialog($o) -eq 'OK') {{ $d.FileName }}"
).replace("{{", "{").replace("}}", "}")


def pick_movie(current):  # returns (path, cleared drop zone)
    """Open the computer's own file picker so big movies aren't copied through the browser."""
    if IS_WINDOWS:
        out = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", WIN_PICKER], capture_output=True,
                             text=True, encoding="utf-8", errors="replace", creationflags=0x08000000)
    else:
        script = ('tell me to activate\n'
                  'POSIX path of (choose file with prompt "Pick a movie for Scene Filter" of type {"public.movie", "mkv", "webm"})')
        out = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    path = out.stdout.strip()
    return (path, None) if path else (current, gr.update())


def show_output(state):
    folder = state["run_dir"] if state else str(OUTPUT_DIR)
    if IS_MAC:
        subprocess.run(["open", folder])
    elif os.name == "nt":
        os.startfile(folder)  # type: ignore[attr-defined]
    return f"Output folder: `{folder}`"


def _movie_path(upload, typed: str) -> str:
    path = (typed or "").strip().strip('"').strip("'")
    if not path and upload:
        path = upload if isinstance(upload, str) else getattr(upload, "name", "")
    if not path:
        raise gr.Error("Pick a movie file, or paste the full path to one.")
    if not Path(path).is_file():
        raise gr.Error(f"Can't find a file at: {path}")
    return path


def do_scan(upload, typed, animated, sensitivity, classes, sample_fps, padding, merge_gap, min_hits,
            double_check, brighten_dark=True, progress=gr.Progress()):
    path = _movie_path(upload, typed)
    if not classes:
        raise gr.Error("Tick at least one thing to look for.")
    run_dir = OUTPUT_DIR / f"{Path(path).stem}_{time.strftime('%Y%m%d-%H%M%S')}"
    threshold = core.threshold_for(int(sensitivity), animated)
    if animated:
        min_hits = max(int(min_hits), core.ANIMATED_MIN_HITS)
    t0 = time.time()
    report = core.scan(
        path, run_dir, double_check=double_check, sample_fps=sample_fps, threshold=threshold, classes=classes, padding=padding,
        merge_gap=merge_gap, min_hits=int(min_hits),
        strong_single=core.ANIMATED_STRONG_SINGLE if animated else core.STRONG_SINGLE,
        progress=lambda f, msg: progress(f, desc=msg), brighten_dark=bool(brighten_dark),
    )
    found, duration = report.scenes, report.duration
    files = core.export_lists(found, path, run_dir, frames=report.frames)
    summary = review.summary_html(len(found), sum(s.duration for s in found), duration, time.time() - t0,
                                  report.suspicious, report.accurate_model, double_check, animated)
    # The owner's own notes for this movie (added scenes, wrong marks) come back on every scan of it.
    notes = feedback.load_notes(path, OUTPUT_DIR)
    scenes, wrong = feedback.apply_notes(found, notes, duration)
    state = {"path": path, "run_dir": str(run_dir), "scenes": scenes, "wrong": wrong, "notes": notes,
             "frames": report.frames, "duration": duration}
    warning = _write_feedback(state) if notes.added or notes.wrong else ""
    # A fresh list every scan: ticks from a previous movie never carry over; scenes marked wrong start unticked.
    picks = _scene_list(state, [s.index for s in scenes if s.include])
    # The result line is cleared so the last save message can't be mistaken for this movie's.
    return state, summary, picks, _files(state, files), warning, gr.update(visible=True)


def _scene_list(state, ticked: list[int]) -> SceneList:
    return SceneList(review.scene_rows(state["scenes"], state["wrong"]), value=ticked, label=SCENES_LABEL,
                     visible=bool(state["scenes"]), elem_classes="sf-scenes", padding=False,
                     wrong_choices=feedback.WRONG, detail_choices=feedback.DETAILS)


def _feedback_path(state) -> Path:
    return Path(state["run_dir"]) / f"{Path(state['path']).stem}_feedback.csv"


def _write_feedback(state) -> str:
    """Remember the notes for this movie and rewrite its feedback file (the one to send back for tuning).
    Never raises: a locked file (open in Excel) only gives a warning to show, so the list on screen and what will
    be filtered never fall out of step. Returns the warning, or ""."""
    try:
        feedback.save_notes(feedback.record(state["notes"], state["scenes"], state["wrong"]), OUTPUT_DIR)
        Path(state["run_dir"]).mkdir(parents=True, exist_ok=True)
        feedback.write_feedback(_feedback_path(state), state["scenes"], state["wrong"], state.get("frames", []))
    except PermissionError as e:
        return "Your change is on screen, but " + _locked(e)[0].lower() + _locked(e)[1:]
    except OSError as e:
        return f"Your change is on screen, but the feedback file couldn't be saved: {e}"
    return ""


def _files(state, files: dict | None = None) -> list[str]:
    """The download list: the scan's lists plus the feedback file once there is one."""
    paths = list((files or {}).values()) or [str(p) for p in sorted(Path(state["run_dir"]).glob("*"))
                                              if p.is_file() and p.suffix in (".csv", ".json", ".txt", ".edl")]
    fb = _feedback_path(state)
    if fb.exists() and str(fb) not in paths:
        paths.append(str(fb))
    return paths


def _changed(state, ticked_scenes: set[int], wrong_by_scene: dict[int, dict]):
    """After an add, remove or mark: renumber, keep each scene's tick and wrong mark (by the scene itself, not its
    old number), save the notes and feedback file, and redraw the list."""
    state["scenes"] = feedback.renumber(state["scenes"])
    state["wrong"] = {s.index: wrong_by_scene[id(s)] for s in state["scenes"] if id(s) in wrong_by_scene}
    ticked = [s.index for s in state["scenes"] if id(s) in ticked_scenes]
    warning = _write_feedback(state)
    return state, _scene_list(state, ticked), _files(state), warning


def _ticked_ids(state, picked) -> set[int]:
    chosen = {int(p) for p in picked or []}
    return {id(s) for s in state["scenes"] if s.index in chosen}


def _wrong_by_id(state) -> dict[int, dict]:
    return {id(s): state["wrong"][s.index] for s in state["scenes"] if s.index in state["wrong"]}


def _need_scan(state):
    if not state:
        raise gr.Error("Scan a movie first.")


def do_add(state, picked, start, end, missed, detail, note):
    _need_scan(state)
    try:
        scene = feedback.added_scene(start, end, missed, detail, note, state.get("duration", 0.0))
    except ValueError as e:
        raise gr.Error(str(e))
    ticked = _ticked_ids(state, picked) | {id(scene)}
    state["scenes"].append(scene)
    return _changed(state, ticked, _wrong_by_id(state))


def _event_scene(state, evt: gr.EventData, added: bool) -> Scene | None:
    """The scene a row button was clicked on: same number and same start, so a second click that arrives after the
    list was renumbered (a double-click) can't hit a different scene. None if it no longer matches."""
    data = getattr(evt, "_data", None) or {}
    try:
        i = int(data.get("index"))
        start = float(data["start"]) if data.get("start") is not None else None
    except (TypeError, ValueError):
        return None
    return next((s for s in state["scenes"] if s.index == i and s.added == added
                 and (start is None or abs(s.start - start) < 1e-3)), None)


def _unchanged(state, picked):
    return state, _scene_list(state, [int(p) for p in picked or []]), _files(state), ""


def do_remove(state, picked, evt: gr.EventData):
    _need_scan(state)
    scene = _event_scene(state, evt, added=True)   # only your own scenes can be removed
    if scene is None:
        return _unchanged(state, picked)
    ticked, wrong = _ticked_ids(state, picked), _wrong_by_id(state)
    state["scenes"] = [s for s in state["scenes"] if s is not scene]
    return _changed(state, ticked, wrong)


def do_wrong(state, picked, evt: gr.EventData):
    _need_scan(state)
    scene = _event_scene(state, evt, added=False)
    if scene is None:
        return _unchanged(state, picked)
    i, data = scene.index, evt._data or {}
    kind = data.get("kind") if data.get("kind") in feedback.WRONG else feedback.WRONG[0]
    detail = data.get("detail") if data.get("detail") in feedback.DETAILS else ""
    state["wrong"][i] = {"kind": kind, "detail": detail, "note": str(data.get("note") or "").strip()[:500]}
    scene.include = False
    return _changed(state, _ticked_ids(state, picked) - {id(scene)}, _wrong_by_id(state))


def do_unwrong(state, picked, evt: gr.EventData):
    _need_scan(state)
    scene = _event_scene(state, evt, added=False)
    if scene is None:
        return _unchanged(state, picked)
    state["wrong"].pop(scene.index, None)
    ticked = _ticked_ids(state, picked) | {id(scene)}
    return _changed(state, ticked, _wrong_by_id(state))


def _locked(e: PermissionError) -> str:
    name = Path(e.filename).name if e.filename else "a file in the output folder"
    return (f"Couldn't write {name}. If it's open in Excel or another program, close it and save again.")


def do_export(state, picked, mode_label, mute, progress=gr.Progress()):
    if not state:
        raise gr.Error("Scan a movie first.")
    scenes = review.apply_picks(state["scenes"], picked)
    try:
        files = core.export_lists(scenes, state["path"], state["run_dir"], tag="_ticked")
    except PermissionError as e:
        raise gr.Error(_locked(e))
    warning = ""
    if "notes" in state and (state["notes"].added or state["notes"].wrong or state.get("wrong")
                             or any(s.added for s in scenes)):
        warning = _write_feedback(state)   # a feedback file open in Excel never blocks saving the movie
        if _feedback_path(state).exists():
            files["feedback"] = str(_feedback_path(state))
    tail = f"\n\n{warning}" if warning else ""
    mode = MODE_LABELS[mode_label]
    chosen = [s for s in scenes if s.include]
    if mode == "none":
        return list(files.values()), (
            f"Saved the timestamp list for {len(chosen)} scene(s). No video was changed.\n\n"
            f"Files are in `{state['run_dir']}`. Tip: put the `.edl` file next to the movie with the "
            "same name and Kodi will skip those scenes during playback." + tail)
    if not chosen:
        raise gr.Error("No scenes are ticked, so there is nothing to filter.")
    dst = core.default_output_name(state["path"], mode, state["run_dir"])
    try:
        core.render(state["path"], dst, scenes, mode=mode, mute=mute,
                    progress=lambda f, msg: progress(f, desc=msg))
    except PermissionError as e:
        raise gr.Error(_locked(e))
    except (RuntimeError, OSError) as e:
        if "permission denied" in str(e).lower():  # ffmpeg couldn't write: the old copy is open in a player
            raise gr.Error(f"Couldn't write {Path(dst).name}. If it's open in a video player or another program, "
                           "close it and save again.")
        raise gr.Error(f"Couldn't save the filtered movie: {e}")
    # The movie itself isn't handed to the browser: copying a multi-GB file there is slow. It's on disk.
    return list(files.values()), (
        f"Done. {len(chosen)} scene(s) filtered ({mode_label.lower()}).\n\nSaved to `{dst}`" + tail)


SCENES_LABEL = "Flagged scenes: ticked ones get filtered"

HEADER = f"""<div class="sf-header">
  <div class="sf-brand"><span class="sf-mark"><svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <path d="M3 4h10M3 8h10M3 12h6" stroke-width="2" stroke-linecap="round"/></svg></span>Scene Filter</div>
  <div class="sf-header-end">
    <span class="sf-pill">Version {APP_VERSION}</span>
    <button type="button" class="sf-theme" data-sf-theme-toggle aria-label="Switch between light and dark"
      title="Switch between light and dark">
      <svg class="sf-moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
        stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>
      <svg class="sf-sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
        aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4
        M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>
    </button>
  </div>
</div>
<p class="sf-tagline">Finds nudity in a movie you own, shows you exactly when it happens, and can make a filtered
copy. Everything stays on this computer.</p>"""


def _step(text: str) -> None:
    gr.HTML(f'<div class="sf-step">{text}</div>', padding=False)


def build_ui() -> gr.Blocks:
    with gr.Blocks(title="Scene Filter") as ui:
        state = gr.State(None)
        gr.HTML(HEADER, padding=False)

        with gr.Column(elem_classes="sf-card"):
            _step("Movie")
            upload = gr.File(label="Drop a movie here, or click to browse", file_types=VIDEO_TYPES,
                             type="filepath", height=150, elem_classes="sf-drop")
            with gr.Row(equal_height=True):
                typed = gr.Textbox(label="...or choose one without copying it (best for big files)" if CAN_PICK
                                   else "...or paste the movie's full path (best for big files)",
                                   placeholder="/Users/you/Movies/movie.mp4  or  C:\\Movies\\movie.mkv", scale=4)
                pick_btn = gr.Button("Choose movie...", visible=CAN_PICK, scale=1)
            animated = gr.Checkbox(False, label="Animated movie",
                                   info="Cartoons can fool the detector. This only flags confident, repeated matches.")
            with gr.Accordion("Detection settings", open=False):
                sensitivity = gr.Slider(1, 10, value=5, step=1, label="Sensitivity",
                                        info="Higher flags more, with more false alarms.")
                classes = gr.CheckboxGroup(CLASS_CHOICES, value=core.DEFAULT_CLASSES, label="Look for")
                with gr.Row():
                    sample_fps = gr.Slider(0.5, 5, value=2, step=0.5, label="Frames checked per second")
                    padding = gr.Slider(0, 5, value=core.DEFAULT_PADDING, step=0.5, label="Extra seconds before and after each scene")
                    merge_gap = gr.Slider(0, 60, value=core.DEFAULT_MERGE_GAP, step=1, label="Join scenes closer than (seconds)")
                    min_hits = gr.Slider(1, 5, value=2, step=1, label="Frames a scene needs to count")
                double_check = gr.Checkbox(True, label="Double-check suspicious moments with the accurate detector",
                                           info="Recommended. A little slower.")
                brighten = gr.Checkbox(True, label="Brighten dark scenes",
                                       info="Dark frames are brightened before they're checked, so nudity in dim "
                                            "rooms isn't missed. Your movie and the previews aren't changed.")
            warning = gr.HTML(review.category_warning(core.DEFAULT_CLASSES), padding=False)
            scan_btn = gr.Button("Scan movie", variant="primary", size="lg")

        with gr.Column(elem_classes="sf-card"):
            _step("Review")
            summary = gr.HTML('<div class="sf-summary"><span class="sf-meta">Scan a movie to see what it '
                              "finds here.</span></div>", padding=False)
            picks = SceneList(label=SCENES_LABEL, visible=False, elem_classes="sf-scenes", padding=False)
            with gr.Column(visible=False, elem_classes="sf-add") as add_box:
                gr.HTML('<div class="sf-add-title">Add a scene the scan missed</div>', padding=False)
                with gr.Row(equal_height=True):
                    add_start = gr.Textbox(label="Start", placeholder="1:40:27", min_width=120)
                    add_end = gr.Textbox(label="End", placeholder="1:40:29", min_width=120)
                    add_missed = gr.Dropdown(CLASS_CHOICES, value=None, label="What was missed?", min_width=180)
                    add_detail = gr.Dropdown(feedback.DETAILS, value=None, label="More detail (optional)",
                                             min_width=180)
                with gr.Row(equal_height=False, elem_classes="sf-add-last"):
                    add_note = gr.Textbox(label="Note (optional)", max_length=500, scale=4)
                    add_btn = gr.Button("Add scene", scale=1, elem_classes="sf-add-btn")

        with gr.Column(elem_classes="sf-card"):
            _step("Save")
            mode = gr.Radio(list(MODE_LABELS), value="Cut out", label="What to do with ticked scenes",
                            elem_classes="sf-modes")
            mute = gr.Checkbox(False, label="Also mute the sound (Blur and Black screen only)")
            with gr.Row():
                export_btn = gr.Button("Save filtered movie", variant="primary", size="lg", scale=3)
                folder_btn = gr.Button("Open output folder", visible=IS_MAC or os.name == "nt", scale=2)
            result = gr.Markdown()
            files = gr.File(label="Timestamp lists and detail log (CSV, JSON, text, Kodi skip file)",
                            file_count="multiple",
                            elem_classes="sf-boxed")

        scan_btn.click(do_scan, [upload, typed, animated, sensitivity, classes, sample_fps, padding, merge_gap, min_hits,
                                 double_check, brighten], [state, summary, picks, files, result, add_box])
        add_btn.click(do_add, [state, picks, add_start, add_end, add_missed, add_detail, add_note],
                      [state, picks, files, result]).success(
            lambda: ("", "", None, ""), None, [add_start, add_end, add_detail, add_note])
        picks.remove(do_remove, [state, picks], [state, picks, files, result])
        picks.wrong(do_wrong, [state, picks], [state, picks, files, result])
        picks.unwrong(do_unwrong, [state, picks], [state, picks, files, result])
        pick_btn.click(pick_movie, [typed], [typed, upload])
        classes.change(review.category_warning, [classes], [warning])
        upload.upload(lambda: "", None, typed)  # a dropped movie replaces a chosen one
        folder_btn.click(show_output, [state], [result])
        export_btn.click(do_export, [state, picks, mode, mute], [files, result])
    return ui


# Gradio 6 takes the look at launch time.
STYLE = {"theme": theme.make_theme(), "css": theme.CSS, "head": theme.HEAD}


if __name__ == "__main__":
    os.chdir(OUTPUT_DIR)  # a stable working folder, whatever folder the app was started from
    ui = build_ui().queue()
    _, url, _ = ui.launch(server_name="127.0.0.1", inbrowser=True, allowed_paths=[str(OUTPUT_DIR)],
                          prevent_thread_lock=True, show_error=True, **STYLE)
    url_file = os.environ.get("SCENE_FILTER_URL_FILE")  # set by the Mac app so it can reopen the page
    if url_file:
        Path(url_file).write_text(url)
    ui.block_thread()
