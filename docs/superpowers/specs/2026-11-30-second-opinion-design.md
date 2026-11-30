# Second opinion and man-or-woman check (version 10)

## Intent

A real test on Boogie Nights (owner-labeled CSV, 2026-11-30) showed two problems:

- **False alarms:** 31 scenes flagged, only 7 correct. Most wrong ones were shirtless men labeled "Exposed breast".
  No confidence cut-off separates them: wrong flags scored up to 0.78, correct ones as low as 0.52.
- **Misses:** the owner reports missed scenes. Part of this was settings (the male-genitals and buttocks categories
  were switched off), part is the detector: NudeNet learned from photos and judges single frames for body parts,
  which film footage (lighting, grain, partial views, distance) defeats.

The owner chose to add a second AI that judges the whole picture, plus a man-or-woman check, so that the app catches
more and mistakes men for women less.

## Goals

1. **Second opinion (CLIP + LAION's nudity scorer).** A CLIP image model turns each checked frame into a number
   fingerprint; LAION's small MIT-licensed scorer turns that into "how explicit is this picture". It runs:
   - on the whole movie at 1 frame a second, so it can **find moments NudeNet missed** (these become suspicious
     windows for the close look, same as NudeNet's), and
   - on every frame of the close look, beside NudeNet.
2. **Man-or-woman check.** A "breast" flag is checked against signals the app already gets or can cheaply add:
   NudeNet's own face labels (male/female) and "shirtless male chest" label, and CLIP's answer to "shirtless man vs.
   topless woman" (text prompts turned into fingerprints once, at build time, and shipped with the app).
3. **Two levels of certainty for each flagged scene:**
   - **Sure:** both AIs agree, or one is very confident and the man-or-woman check doesn't object.
   - **Less sure:** only one AI flagged it, or the man-or-woman check says "probably a man".
4. **Safer defaults:** a visible warning when any of the four explicit categories is switched off before a scan.
5. **Detail log:** a CSV beside the scene list with, for every flagged moment, every label and score from both AIs
   (faces included). Text only. This is how the owner's "Correct?" labels tune the rules.
6. Ship as version 10. Auto-update as usual.

## Non-goals / anti-goals

- **No images ever leave the computer.** Everything runs locally; only the models are downloaded, once.
- Never a clear preview (version 9's rule stands).
- A failure even if it works: scans more than about twice as long as version 9; real scenes silently dropped by the
  man-or-woman check (it may demote a scene, never delete it).
- No new Python packages: CLIP runs on onnxruntime, which the app already has.

## Approaches

1. **Small "explicit?" classifier (~10 MB).** Fast, knows drawings, but weaker on film and no help with men vs. women.
2. **Larger picture classifier (~350 MB).** Better on photos, only answers explicit-or-not.
3. **CLIP + LAION scorer.** *Chosen by the owner.* One model gives both the second opinion and the man-or-woman check.

Within 3, **CLIP's fast version (ViT-B/32)** *(Claude's call)*, so it can afford to look at the whole movie (about
7,000 frames for two hours). The large version (ViT-L/14) is several times slower; it would only fit the close look,
so it couldn't find misses. Cost of this call: LAION's test set only covers the large version, so the fast scorer's
accuracy is checked on the owner's labeled scans, not in advance.

## The owner's decision

**What happens to a "Less sure" scene?**
- (a) Listed and **ticked** (gets filtered unless unticked): safest for kids, but the false alarms stay in the way.
- (b) Listed and **unticked** (left alone unless ticked): far fewer wrong cuts, but a real scene the AIs doubted
  plays unless the parent ticks it.

## Left to the builder

- The exact scoring rules and starting cut-offs (then tuned on the owner's labeled scans).
- Model download source and caching (same pattern as the accurate detector, with the same offline fallback and badge).
- How "Sure"/"Less sure" look in the scene list.
