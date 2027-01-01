<!-- A copy of docs/fission180/dev/front-page.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# The GitHub front page (README.md)

The front page is what most people see first. It shows itself when `Release` moves (that is the repository's default branch), so what it says must
be true for the version that is released **with** it.

## What it may say

- Only what the released program does. Something that comes with a later version stands in the "Coming with the next update" box or under "What
  comes next", in words that say so. When that version is released, move it up into the tour.
- No number that goes stale by itself: the version badge asks GitHub. Numbers that are on the page and where they come from:
  AI tools (`len(fission180.ai.catalog.TOOLS)`), scripted sessions (`Fission180Tests/gui/scenarios/*.py`), study types (`fission180/study_kinds.py`
  and the workspace's list).
- About other programs only what their maker says, with the address and the day it was read. What Fusion has and Fission 180 has not is not
  brought up in the comparison (Luca, 2026-12-31); what does not work yet stands in its own list, without a word about others. Nobody's logos,
  pictures or words. The sentences about Autodesk and FreeCAD at the end stay (a unit test checks them).
- `**More info**` and `**Run anyway**` with a link to `smartscreen.md` stay (`tools/fission180/check_links.py`).
- Long explanations go into a page of `docs/fission180/`: `install.md`, `first-steps.md`.

## How it looks

One picture as wide as the page for each feature, never a table of pictures: that reads well on a phone too. No background that only suits the light or
the dark page. Look at the page in both, wide and narrow, before it goes out.

## The pictures

```
tools/fission180/screenshots.sh --freecad <an unpacked released Fission 180>
```

makes them all; with names behind it (`study board`) only those chapters. The designs in them are made up and built step by step by Fission 180's
own tools (`Fission180Tests/gui/readme_designs.py`), so a new version is shown by running the script again. Never use somebody's own design, and never
a photo of somebody's room for the headset.

| File in `images/` | Chapter | What it shows |
|---|---|---|
| `build.webp` | `build` | the moving picture at the top: the gearbox from its first step to its last, then the gears turning |
| `sketch.webp` | `sketch` | a lever's sketch |
| `explode.webp` | `explode` | the exploded view in ANIMATION |
| `study.webp` | `study` | the stress in the wall bracket |
| `board.webp`, `board_3d.webp` | `board` | the fan controller's circuit board, flat and in 3D |
| `drawing.webp` | `drawing` | the bearing plate's drawing |
| `milling.webp` | `milling` | the bearing plate's toolpaths |
| `render.webp` | `render` | the gearbox, path-traced |
| `neon.webp` | `neon` | the Neon Lights look |
| `headset.webp` | `headset` | the gearbox in VR under the vaporwave sky, drawn as one eye sees it |

Look at every picture before you commit it. A still is at most 480 KB, the moving one at most 4.6 MB (`tools/fission180/front_page_pictures.py`).
