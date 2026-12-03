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

## Non-goals / anti-goals
- No built-in video player: the app never shows a clear picture. The owner finds times in their own player.
- No per-scene treatment (blur one, cut another).
- No bulk paste box (approach B, declined).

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
