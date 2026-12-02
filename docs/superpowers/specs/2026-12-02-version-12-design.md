# Version 12: stretch scenes with a second AI, short joins

Owner-approved on 2026-12-02 after version 11 missed a side view in Mulholland Drive (1:40:27-29) and joining
moments 30 s apart cut plot.

## Evidence (Mulholland Drive, replayed from the version 10 details log and the owner's "Correct?" labels)

At 1:40:00-1:40:45 NudeNet found no body part at all (only a woman's face), so no sensitivity can catch it.
CLIP + LAION scored it 0.83-0.99.

| Setup | Real nudity covered | Cut outside labeled scenes | 1:40:27-29 |
|---|---|---|---|
| Version 11 (30 s join) | 52% | 32 s | missed |
| 3 s join | 29% | 18 s | missed |
| 3 s join + stretching (0.8, 30 s) | 67% | 18 s | caught |

## Design

1. NudeNet alone decides which scenes exist (unchanged).
2. For each scene, CLIP + LAION scores one frame a second in the 30 s before and after it. The start moves back
   (end forward) to the farthest frame scoring 0.8+, walking outward and stopping once 2.5 s pass with no such
   frame, plus one second (checks are a second apart). Never more than the limit; never a new scene.
3. Stretched scenes that now overlap or touch become one.
4. "Join scenes closer than" back to 3 s by default (slider still up to 60). New setting: "Stretch scenes by up to"
   0-60 s, default 30; 0 turns it off.
5. The CLIP model (~90 MB) downloads on first use; without it scenes aren't stretched and the summary says so.
   When it runs, the summary says scene edges were checked.
6. The detail log adds the edge check's scores (edge_score column), for tuning.

## Testing plan (owner)

Mulholland Drive, The Master and Babylon first; Boogie Nights is the final test movie.
