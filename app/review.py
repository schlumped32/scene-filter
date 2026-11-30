"""What the Review section says: the scan summary, one label per flagged scene, and which scenes stay ticked.

Plain functions with no Gradio in them, so they can be tested on their own. The HTML uses the classes styled in
theme.CSS.
"""
from __future__ import annotations

from urllib.parse import quote

from scene_filter.core import EXPLICIT_CLASSES, Scene, fmt_ts


def file_url(path: str) -> str:
    """The address the page loads a saved preview from. Spaces and accents in folder names are encoded."""
    return "/gradio_api/file=" + quote(path, safe="/:\\")


def _badge(suspicious: int, accurate: bool, double_check: bool) -> str:
    if not double_check:
        return ""
    if accurate:
        return '<span class="sf-badge">&#10003; Double-checked with the accurate detector</span>'
    return ('<span class="sf-badge sf-badge-quick">Double-checked with the quick detector: the accurate detector '
            "couldn't be downloaded. Check your internet and scan again.</span>")


def _second_opinion_badge(double_check: bool, second_opinion: bool) -> str:
    if not double_check:
        return ""
    if second_opinion:
        return '<span class="sf-badge">&#10003; Checked by two AIs</span>'
    return ('<span class="sf-badge sf-badge-quick">Second opinion unavailable (no internet?), so one AI '
            "checked this. Scan again when you're online.</span>")


def summary_html(n_scenes: int, total_s: float, duration_s: float, seconds: float, suspicious: int,
                 accurate: bool, double_check: bool, animated: bool, second_opinion: bool = False) -> str:
    badge = _badge(suspicious, accurate, double_check) + _second_opinion_badge(double_check, second_opinion)
    scanned = f"Scanned in {seconds:.0f}s."
    if n_scenes == 0:
        hint = "If you expected some, raise the sensitivity and scan again"
        hint += ', or untick "Animated movie".' if animated else "."
        return (f'<div class="sf-summary"><span class="sf-empty">No scenes flagged</span>{badge}'
                f'<span class="sf-meta">in {fmt_ts(duration_s)} of video. {scanned} {hint}</span></div>')
    noun = "scene flagged" if n_scenes == 1 else "scenes flagged"
    return (f'<div class="sf-summary"><span class="sf-count">{n_scenes} <small>{noun}</small></span>{badge}'
            f'<span class="sf-meta">{fmt_ts(total_s)} in total, out of {fmt_ts(duration_s)} of video. {scanned} '
            f"Untick any scene you want left alone. Times include a little padding before and after.</span></div>")


def scene_rows(scenes: list[Scene]) -> list[dict]:
    """What each row of the scene list shows: its time range, a tag naming what was detected, and confidence."""
    return [{"index": s.index, "time": f"{fmt_ts(s.start)} – {fmt_ts(s.end, round_up=True)}",
             "tag": s.label_text(), "confidence": round(s.peak_score * 100), "certainty": s.certainty,
             **_previews(s)} for s in scenes]


def category_warning(classes: list[str]) -> str:
    """A warning when any explicit category is switched off, naming them; empty when all are on."""
    missing = [label for key, label in EXPLICIT_CLASSES.items() if key not in (classes or [])]
    if not missing:
        return ""
    return ('<div class="sf-warning">Not looking for: <b>' + ", ".join(missing) + "</b>. Scenes with only these "
            "won't be flagged. Tick them under Detection settings to include them.</div>")


def _previews(s: Scene) -> dict:
    # Both blur levels or neither: a row never offers "Look closer" without the lighter picture to show.
    if s.thumbnail and s.thumbnail_light:
        return {"thumb": file_url(s.thumbnail), "thumb_light": file_url(s.thumbnail_light)}
    return {"thumb": None, "thumb_light": None}


def apply_picks(scenes: list[Scene], picked: list[int]) -> list[Scene]:
    """Keep the ticked scenes. Numbers that aren't one of these scenes (left over from another movie) are ignored."""
    chosen = {int(p) for p in picked or []}
    for s in scenes:
        s.include = s.index in chosen
    return scenes
