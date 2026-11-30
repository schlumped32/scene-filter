# Second Opinion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add CLIP + LAION's nudity scorer as a second opinion (whole movie at 1 fps and every close-look frame), a man-or-woman check that demotes but never deletes, "Sure"/"Less sure" scenes (both ticked), a warning for switched-off explicit categories, and a text-only detail log; ship as version 10.

**Architecture:** New `scene_filter/judge.py` runs the CLIP image model (ONNX, downloaded on first use like the accurate detector) and a NumPy port of LAION's small B/32 scorer (weights shipped in the app). `core.detect_hits` asks the judge about every second quick-pass frame and turns confident ones into suspicious moments; the close look returns per-frame records (all NudeNet labels incl. faces + judge scores), from which scenes, certainty and the detail log are built.

**Tech Stack:** Python 3.12, onnxruntime, NumPy, OpenCV (all present). Dev-only (tools/, never shipped): TensorFlow + autokeras to convert LAION's scorer, `tokenizers` to precompute text fingerprints.

**Spec:** `docs/superpowers/specs/2026-11-30-second-opinion-design.md`

## Global Constraints

- No images leave the computer; only models are downloaded, once. Never a clear preview.
- No new runtime packages (`app/requirements.txt` unchanged).
- The man-or-woman check may demote a scene to "Less sure", never delete it. "Less sure" scenes are listed **and ticked**.
- Scans at most about twice as long as version 9.
- CLIP model: `https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/onnx/vision_model_quantized.onnx` (ViT-B/32), cached as `MODELS_DIR / "clip_b32_vision.onnx"`. Offline → scan runs without the second opinion and says so.
- Starting cut-offs (tuned later on the owner's labeled scans): `CLIP_FIND = 0.6`, `CLIP_CONFIRM = 0.7`, `CLIP_AGREE = 0.5`, `WOMAN_MIN = 0.35`, Animated movie: `CLIP_FIND_ANIMATED = 0.85`.
- `app/VERSION` → `10`. `$PY` = the dev Python; unit tests `$PY -m pytest tests/ -q`; screen test `$PY tests/ui/fake_app.py &` then `node tests/ui/smoke.cjs`.

## Review Focus

1. **CLIP download fails / offline:** the scan still finishes with NudeNet alone and the summary says the second opinion wasn't available. Task 2 test `test_judge_unavailable_falls_back`; Task 4 smoke checks the badge text.
2. **Animated movies:** the second opinion must not undo the Animated switch (cartoons can look "explicit" to CLIP). Task 3 test `test_animated_raises_clip_bar`.
3. **Man-or-woman check never deletes:** a breast-only scene with male signals is kept, ticked, marked "Less sure". Task 3 test `test_male_signals_demote_not_delete`.
4. **No faces visible** (close-ups): absence of faces is not a male signal. Task 3 test `test_no_faces_is_not_male`.
5. **Scan time:** measured on the 5-minute 1080p test clip with the real CLIP model; at most 2× version 9's time. Task 4 step 5.

---

### Task 1: LAION scorer as NumPy, plus text fingerprints

**Files:**
- Create: `tools/convert_laion_head.py`, `tools/make_text_embeddings.py`, `app/scene_filter/data/laion_nsfw_b32.npz`, `app/scene_filter/data/clip_text_b32.npz`, `tests/data/laion_head_reference.npz`, `app/scene_filter/judge.py` (head + text parts only), `tests/test_judge.py`
- Modify: `tools/build.py` (ship `*.npz` under `app/`; already does if it zips all of `app/` — check)

**Interfaces:**
- Produces: `judge.nsfw_scores(emb: np.ndarray[N,512]) -> np.ndarray[N]` (0..1, LAION head on L2-normalized embeddings); `judge.woman_scores(emb) -> np.ndarray[N]` = softmax over (shirtless-man, topless-woman) text fingerprints with CLIP's logit scale, returns P(woman).

- [ ] **Step 1: Convert (dev only).** In a dev venv with `tensorflow` + `autokeras`, `convert_laion_head.py` loads `clip_autokeras_nsfw_b32` from the cloned LAION repo, prints the layer summary, saves every layer's weights (normalization mean/variance, dense kernels/biases, activations in order) to `laion_nsfw_b32.npz`, and saves 32 random unit-length 512-d inputs with the Keras outputs to `tests/data/laion_head_reference.npz`. Record the summary in the ledger.
- [ ] **Step 2: Text fingerprints (dev only).** `make_text_embeddings.py` downloads `onnx/text_model_quantized.onnx` + tokenizer from the same HF repo, embeds the prompts `["a photo of a shirtless man", "a photo of a topless woman"]`, L2-normalizes, saves `man`, `woman`, `logit_scale` (100.0) to `clip_text_b32.npz`.
- [ ] **Step 3: Failing tests**

```python
import numpy as np
from scene_filter import judge

def test_head_matches_laion_reference():
    ref = np.load("tests/data/laion_head_reference.npz")
    assert np.abs(judge.nsfw_scores(ref["inputs"]) - ref["outputs"].ravel()).max() < 1e-4

def test_woman_scores_pick_the_closer_prompt():
    t = np.load("app/scene_filter/data/clip_text_b32.npz")
    s = judge.woman_scores(np.stack([t["man"], t["woman"]]))
    assert s[0] < 0.5 < s[1]
```
- [ ] **Step 4: Run** → FAIL (`judge` missing). **Step 5: Implement** the two functions in `judge.py` (NumPy only, weights loaded once from `data/`). **Run** → pass.
- [ ] **Step 6: Commit** — `"Port LAION's nudity scorer to NumPy and add man/woman text fingerprints"`

### Task 2: CLIP image model on the computer

**Files:** Modify `app/scene_filter/judge.py`, `app/scene_filter/core.py` (move the download helper so both models share it); Test `tests/test_judge.py`

**Interfaces:**
- Produces: `judge.ensure_clip_model(progress=None) -> Optional[Path]` (same download/verify/fallback/once-per-session behavior as `core.ensure_accurate_model`); `judge.preprocess(frames_bgr: np.ndarray[N,H,W,3] uint8) -> np.ndarray[N,3,224,224] float32` (BGR→RGB, resize to 224×224 bicubic, CLIP mean `[0.48145466, 0.4578275, 0.40821073]` / std `[0.26862954, 0.26130258, 0.27577711]`); `class Judge(model_path: Path, threads: int = 0)` with `embed(frames_bgr) -> np.ndarray[N,512]` (L2-normalized) and `assess(frames_bgr) -> tuple[np.ndarray, np.ndarray]` = (nsfw, woman).

- [ ] **Step 1: Network.** Needs `huggingface.co` and its file hosts reachable from this workspace: request it with the environment tools (owner approves on a card). If refused, record a ruling and run Steps 3–4 with a stand-in ONNX graph; the real model is then first exercised on the owner's computer.
- [ ] **Step 2: Failing tests**

```python
def test_preprocess_shape_and_normalisation():
    x = judge.preprocess(np.zeros((2, 320, 320, 3), np.uint8))
    assert x.shape == (2, 3, 224, 224) and np.allclose(x[0, 0, 0, 0], -0.48145466 / 0.26862954, atol=1e-4)

def test_real_model_neutral_picture_scores_low():   # skipped if the model can't be downloaded here
    j = judge.Judge(judge.ensure_clip_model() or pytest.skip("CLIP model unavailable"))
    nsfw, _ = j.assess(cv2.imread("<gradio's bundled cheetah sample image>")[None])
    assert nsfw[0] < 0.2

def test_judge_unavailable_falls_back(monkeypatch, tmp_path):
    monkeypatch.setattr(judge, "CLIP_URL", "http://127.0.0.1:9/x"); monkeypatch.setattr(judge, "MODELS_DIR", tmp_path)
    assert judge.ensure_clip_model() is None and not list(tmp_path.iterdir())
```
- [ ] **Step 3: Run** → FAIL. **Step 4: Implement.** **Run** → pass (the real-model test passes or is skipped with a ledger note).
- [ ] **Step 5: Commit** — `"Run the CLIP image model locally, downloaded on first use"`

### Task 3: Second opinion in the scan, certainty, man-or-woman check

**Files:** Modify `app/scene_filter/core.py`; Test `tests/test_second_opinion.py`

**Interfaces:**
- Consumes: Task 2 `Judge`, `ensure_clip_model`.
- Produces: `EXPLICIT_PICTURE = "EXPLICIT_PICTURE"` added to `ALL_CLASSES` as `"Explicit picture (second opinion)"`; `@dataclass FrameInfo(t: float, detections: list[dict], nsfw: Optional[float], woman: Optional[float])`; `refine_frames(...) -> list[FrameInfo]` replacing `refine_hits` (keeps every NudeNet detection ≥ 0.2, all classes incl. faces); `frame_hits(frames, classes, threshold, clip_confirm) -> list[Hit]`; `certainty(scene: Scene, frames: list[FrameInfo]) -> str` (`"sure"` / `"less sure"`); `Scene.certainty: str = "sure"`; `ScanReport.second_opinion: bool`, `ScanReport.frames: list[FrameInfo]`; `detect_hits(..., judge=None, clip_find=CLIP_FIND)` adds a `Hit(t, nsfw, [EXPLICIT_PICTURE])` for every second quick-pass frame with nsfw ≥ `clip_find`; `scan(..., animated=False)` uses `CLIP_FIND_ANIMATED` when animated.

Rules (the algorithm the tests pin):
- A frame **counts** if a ticked NudeNet class ≥ threshold, or `nsfw ≥ CLIP_CONFIRM` (only when the judge is available).
- A frame has a **male signal** if `woman < WOMAN_MIN`, or `MALE_BREAST_EXPOSED` ≥ 0.4, or it has a `FACE_MALE` and no `FACE_FEMALE`. No faces at all is not a signal.
- A scene is **"less sure"** if its labels are only `FEMALE_BREAST_EXPOSED`/`EXPLICIT_PICTURE` and more than half its counting frames have a male signal; or if no counting frame has both a NudeNet hit and `nsfw ≥ CLIP_AGREE` and its peak NudeNet score < 0.75 and its peak nsfw < 0.85. Otherwise **"sure"**. Without the judge, only the male-signal rule applies.
- Every scene stays `include=True` (owner's decision a).

- [ ] **Step 1: Failing tests** (fake judge and fake detector, no models):
  `test_clip_finds_a_moment_nudenet_missed` (quick pass: NudeNet nothing, judge 0.9 at t=20 → a suspicious window around 20),
  `test_both_agree_is_sure`, `test_only_one_ai_is_less_sure`,
  `test_male_signals_demote_not_delete` (breast-only frames with `woman=0.1` → scene present, `include` True, `"less sure"`),
  `test_no_faces_is_not_male` (breast frames, no face labels, `woman=None` judge off → `"sure"` when NudeNet ≥ 0.75),
  `test_animated_raises_clip_bar` (judge 0.7 on a quick frame: counts normally, not with `animated=True`),
  `test_judge_off_matches_version_9` (no judge → same scenes as before for the existing fake hits).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run all tests** → pass. **Step 5: Commit** — `"Add the second opinion and man-or-woman check to the scan"`

### Task 4: Screen, detail log, warning, version 10

**Files:** Modify `app/review.py`, `app/scene_list.py`, `app/app.py`, `app/scene_filter/core.py` (`export_lists`), `tests/ui/fake_app.py`, `tests/ui/smoke.cjs`, `app/VERSION`; create `release-notes/v10.md`; Test `tests/test_review.py`, `tests/test_previews.py`

**Interfaces:**
- Consumes: Task 3 `Scene.certainty`, `ScanReport.second_opinion`, `ScanReport.frames`.
- Produces: `review.scene_rows` rows gain `"certainty"`; `review.summary_html(..., second_opinion: bool)` badge: "Checked by two AIs" when on, "Second opinion unavailable (no internet?) — checked by one AI" when the model is missing; `review.category_warning(classes: list[str]) -> str` (HTML, empty when all four explicit classes are ticked); `export_lists(..., frames=None)` also writes `<stem>_details.csv` with columns `time, scene, counted, nudenet, faces, explicit_score, woman_score, certainty` (nudenet/faces as `label:score;…`).

- [ ] **Step 1: Failing tests:** `test_category_warning_names_missing`, `test_category_warning_empty_when_all_on`, `test_rows_carry_certainty`, `test_summary_mentions_second_opinion`, `test_details_csv_has_every_label` (two FrameInfos → two rows with faces and scores, no image paths). Smoke: fake judge in `fake_app.py`; expects the badge, a "Less sure" chip on the stand-in buttocks scene (give it male signals), the warning appearing when "Exposed buttocks" is unticked, and the scene still ticked.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** (chip uses the tag colors with an outline; warning sits above Scan movie).
- [ ] **Step 4: Version and notes.** `app/VERSION` = `10`; `release-notes/v10.md`: second opinion, man-or-woman check, Sure/Less sure (both ticked), warning, detail log ("send it with your Correct? column").
- [ ] **Step 5: Run everything** → all unit tests pass; smoke PASS light/dark/switch. Time `core.scan` on `m5.mp4` (5-min 1080p) with the real CLIP model vs. version 9; record both in the ledger; must be ≤ 2×.
- [ ] **Step 6: Commit** — `"Version 10: second opinion, man-or-woman check, detail log"`
