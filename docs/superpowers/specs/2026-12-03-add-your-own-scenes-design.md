# Add your own scenes (version 12)

Owner-approved approach on 2026-12-03. A small change.

## Why
The scan can miss things (side views, people small in the frame). The owner wants to filter a missed moment
themselves by typing its times, without leaving the app.

## Goals
- An "Add a scene the scan missed" row under the scene list: start time, end time, Add.
- An added scene joins the list ticked, tagged "Added by you", with a small remove (✕) button, and is filtered on
  Save like any other scene, with the same blur / black screen / cut choice as the rest (owner's choice).
- Added scenes are remembered per movie: a rescan (say, at another sensitivity) keeps them.
- They go into the saved lists and the Kodi `.edl`, marked as added by you.
- **Say why (owner's request, so the notes can tune the app):** each added scene has
  - "What was missed?": the same categories as "Look for" (Exposed breast, Exposed genitals (F), Exposed genitals
    (M), Exposed buttocks, plus the optional ones), so it lines up with what the detector reports;
  - "More detail": Side view, Far away / small in the frame, Dark scene, Very brief, Partly covered;
  - an optional note in the owner's words.
- **"Wrong?" on flagged scenes (owner approved):** each flagged scene can be marked wrong: No nudity, A man,
  Artwork / statue, Other, plus the same detailed reason. Marking a scene wrong also unticks it. Replaces the
  "Correct?" column the owner has been adding in Excel.
- **One feedback file per movie** (`<movie>_feedback.csv`, text only) holds every added and wrong-marked scene with
  its times, choice and reason, plus the detector's scores within a few seconds of each, as numbers. The owner
  sends this one file after a test.

## Non-goals / anti-goals
- No built-in video player: the app never shows a clear picture. The owner finds times in their own player.
- No per-scene treatment (blur one, cut another).
- No bulk paste box (approach B, declined).
- No pictures in the feedback file, ever.

## Approaches
- **A. One "Add a scene" row (picked):** one scene at a time, typos caught on the spot, each removable.
- B. A box of pasted time ranges, one per line: quick for many, easier to mistype. Declined.

## Calls (mine, open to correction)
- Scan first, then add. Adding works even when the scan found nothing (the list shows just your scenes).
- Times accept `1:40:27`, `100:27`, or seconds (`6027`, decimals allowed). End must be after start; neither past
  the movie's end. Plain error messages otherwise.
- No padding is added to your times: you get exactly what you typed.
- An added scene that overlaps a detected one is kept as its own row; the filter joins overlapping ranges when
  saving, so nothing is filtered twice.
- Remembered in a small file per movie in the output folder (keyed by the movie's full path), text only.
- Added scenes have no preview picture and no confidence bar; the detail log is unchanged.
- "What was missed?" is required; "More detail" and the note are optional, so a quick test isn't slowed down.
- Wrong-marks and reasons are remembered per movie like added scenes, so a rescan keeps them (matched by times).
- The feedback file is written whenever something is added or marked, not only on Save.
