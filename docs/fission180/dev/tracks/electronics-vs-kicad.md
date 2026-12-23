# Electronics beside KiCad: every difference found

KiCad runs as a separate program; its reports and files are the measure. Each part has its section: what was compared,
with what command, and what is not the same (and why that is so, or what is still to do).

## Boards, footprints and project files (`ecad/kicad/pcb.py`, `mod.py`, `pro.py`)

Compared with:

- `tools/fission180/ecad/same_nodes.py board...`: read, written, and every piece of the file compared, order and
  spelling of numbers apart: nothing of the original may be missing.
- `tools/fission180/ecad/board_through.py board...`: KiCad 9 (KiCad 10 for its files) makes its DRC report, Gerber,
  drill and position files of the original and of our copy; they must be the same, dates apart.

What our copy says differently, on purpose:

| In the original | In ours | Why |
| --- | --- | --- |
| the same uuid on two things (demos RoyalBlue54L, One-Air-Max, CM5_MINIMA: copied pads and fields) | the second one gets a new uuid | selection, undo and DRC go by it; KiCad's report then names the other one of the two |
| `(layers "F&B.Cu")`, `(layers "F.Cu")` on zones | the layers by name, `(layer "F.Cu")` | the same meaning |
| `(version 20241030)` (a test version of KiCad 9) | `20241229` | the format of KiCad 9.0 |
| via `(tenting (front none) (back none))` | left out | it says "as the board" |
| a missing bracket before `filter_ratio` (some KiCad 9 wrote it; KiCad does not open the file) | repaired | otherwise nobody could open it |
| ids missing on zones of KiCad 10 | added | |

Boards of KiCad 5 to 8, against KiCad's own upgrade of the same file:

- Hidden texts of footprints stay in the model; KiCad 10 drops them when it saves.
- `ki_description` stays beside a field "Description" where a footprint has both; KiCad puts the first over the second.
- The field "Footprint" stays; KiCad 9 and later drop it.
- "locked" on single pads stays; KiCad 7 and later have it for whole footprints only.
- Filled areas of KiCad 5 were drawn with a line of the smallest width around them. Ours are made wider by it once,
  with round corners off by at most 0.001 mm; KiCad's corners differ in the points, not in the shape.
- A text with height 0 stays 0; KiCad makes 0.001 mm of it.
- Shapes of outline-font texts are those in the file (KiCad draws them anew with the fonts of the computer it runs on).
- The reference "in a box" (knockout) of a KiCad 7 part stays; KiCad 10 keeps it too, KiCad 9 forgets it (its DRC of the
  original therefore has one silkscreen overlap less: esp32-c3).
- Arcs of KiCad 5 (centre, start, angle) become three whole points: up to 0.00005 mm off in the Gerber files.
- KiCad 4 and older (before format 20171130): not read; a sentence says to save the board in a newer KiCad first.

Boards written for KiCad 9 that hold what only KiCad 10 knows (each is told in a sentence): rectangles with round corners become an outline of
the same shape, hatched drawings lose their hatching, crosses (`point`) and "same-numbered pads are joined" are left
out. A board read from a KiCad 10 file is written in KiCad 10's format and keeps all of them.

KiCad's order of findings and which of two equally near things an "unconnected" line names depend on the order in the
file: `multichannel_mixer-unrouted` (a KiCad 9 test version's file) names a track instead of the via on its end, 3 times.
