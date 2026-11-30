"""Runs Scene Filter with a stand-in detector, for the screen test in smoke.cjs.

    python tests/ui/fake_app.py

Every scan "finds" two scenes in a generated 60-second test video, in a few seconds, so the test can click
through scanning, unticking and saving without a real movie. Scan settings, saving and everything on screen are
the real app. Writes the test video's path and the app's address to <temp>/scene-filter-ui/.
"""
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "app"
WORK = Path(tempfile.gettempdir()) / "scene-filter-ui"
WORK.mkdir(exist_ok=True)
os.environ.setdefault("SCENE_FILTER_OUTPUT", str(WORK / "out"))
os.environ["SCENE_FILTER_URL_FILE"] = str(WORK / "url")
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
(WORK / "url").unlink(missing_ok=True)

sys.path.insert(0, str(APP))
from scene_filter import core, judge  # noqa: E402

video = WORK / "test.mp4"
if not video.exists():
    subprocess.run([core.find_tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc=size=1280x720:rate=24:duration=60", "-f", "lavfi", "-i", "sine=d=60",
                    "-c:v", "libx264", "-c:a", "aac", "-shortest", str(video)], check=True)
(WORK / "video").write_text(str(video))


def _picture():
    """A stand-in frame with big shapes and fine detail, so the two blur levels look visibly different."""
    import cv2

    f = np.full((320, 320, 3), (60, 90, 140), np.uint8)
    cv2.rectangle(f, (30, 50), (150, 170), (230, 220, 200), -1)
    cv2.circle(f, (230, 200), 70, (90, 170, 230), -1)
    f[250:310, 20:300] = ((np.indices((60, 280)).sum(axis=0) % 6 < 3) * 255).astype(np.uint8)[..., None]
    return f


def _frames():
    """Scene 1 (10-12 s): both AIs agree, so "Sure". Scene 2 (30-31 s): only NudeNet, at 0.7, so "Less sure"."""
    both = [core.FrameInfo(t, [{"class": "FEMALE_BREAST_EXPOSED", "score": 0.9}], nsfw=0.8, woman=0.9)
            for t in (10, 11, 12)]
    one = [core.FrameInfo(30 + i / 6, [{"class": "BUTTOCKS_EXPOSED", "score": 0.7}], nsfw=0.1, woman=0.9)
           for i in range(7)]
    return both + one


def fake_detect(path, fps, threshold, classes, progress=None, keep=None, workers=None, judge_path=None,
                clip_find=None, clip_log=None):
    if progress:
        progress(1.0, "Quick pass finished")
    return [core.Hit(f.t, 0.9, ["FEMALE_BREAST_EXPOSED"]) for f in _frames()]


def fake_refine(path, windows, threshold, classes=None, model_path=None, judge_path=None, clip_confirm=None,
                refine_fps=6.0, progress=None, keep_frames_for=None):
    frames = _frames()
    if keep_frames_for is not None:
        for f in frames:
            keep_frames_for[f.t] = _picture()
    return frames


core.detect_hits = fake_detect
core.refine_frames = fake_refine
core.ensure_accurate_model = lambda progress=None: Path("stand-in-accurate-model")
judge.ensure_clip_model = lambda progress=None: Path("stand-in-clip-model")

sys.argv = [str(APP / "app.py")]
runpy.run_path(str(APP / "app.py"), run_name="__main__")
