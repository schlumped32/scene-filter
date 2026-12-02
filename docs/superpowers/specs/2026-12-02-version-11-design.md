# Version 11: remove the second AI, quieter genitals labels, longer joins, Windows save fix

Owner-approved on 2026-12-02, from the labeled Mulholland Drive scan (scenes CSV with "Correct?" + details CSV).

## Evidence (Mulholland Drive, replayed under different rules)

| Rule | Flagged | Real | Wrong |
|---|---|---|---|
| Version 10 as shipped | 255 | 9 | 246 |
| Second AI only counts at 0.99+ | 193 | 14 | 179 |
| No second AI, bar 0.5, genitals need 0.7 | 9 | 8 | 1 |

- The second AI (CLIP + LAION scorer) flagged 223 scenes alone, 5 correct. No cut-off rescues it.
- "Exposed genitals" (M and F) fired on hundreds of frames with none present (max 0.64).
- Without the second AI, flagged moments covered ~24% of the real stretches; joining moments within 30 s raised
  that to ~50% for ~22 s more wrong cuts in the whole movie.
- Windows: every save failed because Save rewrote the scenes CSV the owner had open in Excel (Windows locks it).

## Goals

1. Remove the second AI completely (code, model download, shipped weights, badge, "Explicit picture" label).
2. "Exposed genitals" (M and F) need 0.7 or more, whatever the sensitivity (`CLASS_MIN`).
3. Join flagged moments within 30 s by default, with 3 s padding; the "Join scenes closer than" slider goes to 60 s.
4. Man-or-woman check keeps only NudeNet's "male chest on the same spot as the breast flag" signal; it still only
   demotes to "Less sure" (ticked). The male-face rule is dropped (it would demote love scenes).
5. Saving never rewrites the scan's scenes list: the ticked list goes to `<movie>_ticked_scenes.*`. A locked file
   gives a plain message ("close it in Excel, then save again"); other errors show their real reason.
6. The detail log stays (NudeNet labels per close-look frame), without the second AI's columns.
7. Version 11.

## Non-goals

- New detection categories (clothed sex, kissing: parked by the owner).
- Re-tuning the breast threshold: one movie isn't enough; the owner's Boogie Nights rescan is next.
