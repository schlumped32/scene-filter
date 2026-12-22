# Version 13: brighten dark frames

Owner-approved on 2026-12-22 after Beau Is Afraid (sensitivity 7, feedback file): two misses at 2:19:00-2:20:27 (a
dark scene: no detector output at all, never closely checked) and 2:20:37-2:20:46 (the end of a caught scene, never
closely checked: the close look covers only 1 s either side of each quick-pass hit).

Checked and ruled out first: stretching scenes on the detector's own weaker scores (0.3-0.4) changed nothing on
Beau Is Afraid or Mulholland Drive.

## Goals
1. **Brighten dark scenes** (checkbox in Detection settings, on by default). A frame is dark when the median
   brightness (0-255) of the picture, black letterbox bars ignored, is **between 20 and 70** (owner's range; under
   20 is a fade or black frame, where brightening only makes noise). Dark frames are brightened before the detector
   sees them, in the quick pass and the close look: shadows lifted a lot, bright parts barely, locally
   (gamma lift + local contrast). Only the detector's copy changes: the movie and the blurred previews never do.
2. ~~Wider close look (5 s)~~ dropped after review (owner's choice): ~3x the close-look work, and the missed end of
   scene at 2:20:40-45 had been closely checked already (it scored 0.45-0.52, mixed with armpit and male-chest labels).
3. The detail log marks which close-look frames were brightened (`brightened` column).
4. Version 13.

## Non-goals
- No second AI. No change to bars, joins or the man-or-woman check.

## Approaches
- **Median brightness of the picture, bars excluded, owner's 20-70 range (picked).** The median isn't fooled by one
  bright lamp or window the way an average is.
- Average brightness: simpler, but one bright spot hides a mostly dark frame. Declined.

## Calls (mine)
- Bars are found as fully black rows/columns at the frame's edges (the letterbox the app adds).
- Brightening: gamma 0.5 on the picture, then CLAHE (clip 2.0, 8x8 tiles) on lightness. Starting values; the
  owner's Beau Is Afraid rescan is the test (its notes and Wrong? marks are remembered).
