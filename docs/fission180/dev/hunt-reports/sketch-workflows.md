# Parity report: sketch-workflows (branch `parity/sketch`, 2026-12-22)

Twelve sketches drawn as a stranger draws them: with the mouse, quickly, every click up to four
pixels beside what was meant (`Fission180Tests/gui/stranger_input.py`; the same few pixels in every
run). Then the speed of sketches with 200, 500 and 1000 curves.

## Next

1. Finish Sketch at 1000 curves (4 s) is FreeCAD's own solve and rebuild: needs a full build.
2. Not confirmed, left as it is: how far apart Fusion draws its grid lines. A click goes to the nearest
   crossing, on ours up to about 40 pixels away: the largest gap left between what was meant and
   what came (the gasket's holes are not evenly spaced, the spanner's handle is 20 wide, not 12).
3. Fixed 2026-12-22: Extrude of a 1000 pole outline measured a slice of it in 13 s, four times over,
   to choose Join or Cut. 0.2 s now, same answers (`extrude_bodies._light_face`). Making the
   body itself (OK takes about 13 s for the surfboard's fin) is FreeCAD's boolean: needs a full build.
4. For the merge: `tools/fission180/parity.py`, THEN `tools/fission180/make_ai_docs.py`.

## The twelve

Clicks, keys and seconds are those of the test (it waits for the program, it does not think).

| Sketch | Clicks | Keys | Seconds | What was wrong, or surprising |
|---|---:|---:|---:|---|
| Gasket with 14 holes | 33 | 52 | 34 | D on the plate's edge took the Y axis; the size typed then went nowhere, silently. Ctrl+Z after a wrong centre did nothing. Both fixed |
| Cam | 22 | 20 | 25 | A flank ended 25 pixels beside its click and the small circle moved; the small circle's middle could not be dragged. Fixed |
| Spanner | 28 | 24 | 31 | A side six pixels off was not trimmed. Fixed. A size too many: explained in words, kept as a driven one |
| Bottle profile | 18 | 7 | 20 | A point on the axis ignored the grid (33.73 mm). Fixed |
| Lattice plate | 19 | 24 | 15 | The size of a hole was written over its middle. Fixed. One hole dragged: all fifteen go along |
| Logo over a canvas | 17 | 5 | 18 | Nothing |
| DXF of 400 lines | 6 | 2 | 26 | Lines drawn twice beside a hair-wide gap: no area at all. Fixed. A box round 30 lines took 3.4 s: 1.0 s now |
| Tilted face, projected edges | 15 | 15 | 22 | Nothing: corners and middle exact, the hole stays on the middle after a later edit |
| Text along an arc | 19 | 8 | 20 | Extrude proposes Cut for letters that lie in the disc: Join has to be chosen (Fusion too) |
| Slot plate in inches | 14 | 21 | 13 | Nothing: `1/2`, `1/8` and `10 mm` are read as meant |
| One profile, three extrudes | 18 | 17 | 17 | As the text: Cut is proposed. The sketch hides after the first Extrude, its eye brings it back (Fusion too) |
| Copied to another plane | 10 | 16 | 14 | Nothing: curves, constraints and sizes come along, not linked |

## Built

- Scenarios `stranger_gasket`, `_cam`, `_spanner`, `_bottle`, `_lattice`, `_logo`, `_dxf`,
  `_tilted`, `_text`, `_inches`, `_shared`, `_copy`, volumes worked out by hand.
- Scenario `sketch_many_curves` (`FISSION180_CURVES=200,500,1000` for the table below).

## Fixed

- **D and the constraint tools took an axis** where a line crosses it just out of reach. The line wins.
  With nothing right under the pointer a curve up to twice as far away is taken (it lights up first);
  Trim, Extend and Break likewise. (`sketch_infer_core.curves_under`)
- **A size typed with nothing picked** is answered with what to click.
- **A line from a circle's side that becomes tangent** keeps its other end where it was clicked; the
  end on the circle slides round. Nothing else moves. (`sketch_infer._tangent_as_clicked`)
- **A click just beside a curve** goes onto the curve when that is nearer than the grid crossing.
- **A point on an axis** goes to the grid line there, but not back onto the shape's own start and
  not onto another curve (on a coarse grid that moved a hole's edge 10 mm and tied it to a side).
- **A circle's edge** stays on the grid crossing it was clicked on when its middle is put exactly on
  its own (the radius was up to a pixel off).
- **Ctrl+Z with a shape half drawn** takes back that shape's clicks; the tool stays. For FreeCAD's
  own tools the key did nothing (the value box had it); from the toolbar the finished shape
  before it lost its last step. Ellipse and Center Point Arc Slot too. `sketch_undo_half_way`
  asked for the old way (the finished rectangle goes at once); it now asks for both steps: the
  first Ctrl+Z takes the click, the second the rectangle, and all its other checks are the same.
- **A typed circle size** is written beside the circle, not across its middle.
- **A point under a dimension's line** can be picked and dragged (`sketch_point_first.py`).
- **Texts in a sketch opened on a busy computer** could not be dragged until it was opened again:
  their handles looked for the sketch once, 50 ms after it opened. (A scenario that failed once in
  seven runs; it now makes that delay itself.)
- **Areas:** curves drawn twice count once; ends a hair too long are not called open.
- **A sketch on the face a Press Pull moved** stays when that step is suppressed.
- **AutoConstrain, splines:** a box, "Fix splines in place", holds them where they are.

## Speed

Milliseconds, before -> after. "Dimension placed" and "line, second click" hold about 700 ms of the
test's own waiting.

| Action | 200 curves | 500 | 1000 |
|---|---:|---:|---:|
| Open the sketch | 995 -> 1212 | 1012 -> 928 | 1961 -> 2624 |
| Hover over 12 lines | 308 -> 456 | 382 -> 380 | 439 -> 479 |
| Drag, one move | 24 -> 44 | 32 -> 30 | 45 -> 57 |
| Drag, let go | 341 -> 450 | 443 -> 442 | 1403 -> 1651 |
| Dimension placed | 1475 -> 1312 | 1543 -> 1459 | 4040 -> 3114 |
| Its value typed | 706 -> 529 | 740 -> 821 | 3364 -> 2313 |
| Line, second click | 1170 -> 1138 | 1287 -> 1286 | 2315 -> 2323 |
| Trim, one click | 1513 -> 1241 | 1736 -> 1322 | 7541 -> 4855 |
| Ctrl+Z | 619 -> 668 | 775 -> 712 | 2300 -> 2366 |
| Delete | 1052 -> 555 | 1747 -> 500 | 5907 -> 1870 |
| Finish Sketch | 685 -> 1125 | 643 -> 1643 | 691 -> 4050 |

Better: Delete, Trim, a dimension. **Worse: Finish Sketch.** Delete used to rebuild the design at
once; now Finish does that work. The other rises (open, hover, drag) are on code that was not
changed and were measured once each: probably the machine, not proven. These numbers are from
before the fixes above.

The DXF of 400 lines: box selection 3.4 -> 1.0 s, OK in Insert DXF 3.0 -> 2.1 s, areas of a
360-piece outline with gaps 2.0 -> 0.5 s.

The outline of a lofted board in a sketch (the surfboard of the book, two splines of 1000 poles):
the search for gaps took 8 to 9 s, again after every click. Now 0.2 s, with the same answer
(`sketch_regions._beside`; the board's real outline is a fixture of `sketch_profiles_check`).

## Closed already

- One size too many, in words and as a driven dimension; the first size scales the sketch.

## Not done, not confirmed

- Autodesk's pages are blocked here; its forum was read as search excerpts.
- Ctrl+Z in a tool differs from Fusion on purpose. There the first Ctrl+Z ends the tool and undoes
  nothing, which users complain about
  ([forum](https://forums.autodesk.com/t5/fusion-support-forum/is-it-possible-to-change-the-behavior-of-ctrl-z-to-simply-undo/td-p/12865716)).
  Here the begun shape goes and the tool stays.
- Cut as the proposal inside a body is Fusion's own rule
  ([forum](https://forums.autodesk.com/t5/fusion-design-validate-document/extrude-what-happened/m-p/6498877)); left as it is.
- **Guess**, not found for Fusion: the wider reach for curves, a point before a dimension's line,
  a curve before a far grid crossing.

- The failures below are the same on plain `develop` (7c95e7df), checked there: `test_slow_steps`
  (a decal is not drawn), `inspect_design` (`ancestorsOfShape`), the rebuild's free form lever,
  golden `hardware_button_head_m4`, and the AI's copy of `lessons.md` (`make_ai_docs.py`).
- The AI checks and examples of `sketch_autoconstrain` got a sketch that is free again
  (`dimensions: none`): the AI's sketches size themselves now, so nothing was left to constrain.

## Tests run

On this branch with `develop` of 2026-12-22 18:15 (7c95e7df) merged in:

    Ran 7766 tests in 1258 s (602 files, 4 at a time)
    FAILED: test_ai_docs_contract.py, test_slow_steps_freecad.py (skipped=25)
    golden summary: {'pass': 725, 'error': 1, 'xfail': 2}
    headless summary: 1204 calls, 2 failed, 238 tools called, 0 missing
    docs summary: 278 items, 0 failed, 2106 calls
    agent summary: 212 checks, 0 failed
    rebuild summary: 6 parts, 178 checks, 1 failed
    rebuild-mcp summary: 15 checks, 0 failed
    recognize summary: 71 parts, 0 failed

- 22 scenarios PASS there: the twelve `stranger_*`, `sketch_undo_half_way` (493 checks),
  `sketch_many_curves`, `sketch_autoconstrain`, `sketch_text_edit`, `sketch_text_drag_lost`,
  `ribbon_customize`, `replay_01`, `_03`, `_13`, `_14`.
- Before that merge and before the last three fixes (the gaps' speed, texts in a slowly opened
  sketch, an import): 303 scenarios that use sketches, 301 PASS, two of them at the second try
  (`replay_08_metric_bolt`: the machine was busy, 2 of 2 alone; `sketch_text_drag_lost`: a real
  fault, fixed). Failed: `replay_03_surfboard` (too slow, fixed) and `ribbon_customize` (passes now).
  They were not all run again after the merge.

Closing the open lists (all sketch reports), on `develop` f22f4557 merged in:

- 18 scenarios PASS, among them `sketch_twice_there` (342), `sketch3d_turned_plane` (19),
  `sketch3d_delete`, `sketch3d_include_edit`, `sketch_undo_half_way`, `replay_03_surfboard`.
- Before that merge all 188 sketch and extrude scenarios: 186 PASS; `sketch2_3d` and
  `sketch3d_follow` failed by the new turning balls, fixed, they pass.
- headless summary: 1216 calls, 0 failed; agent 212, 0 failed; rebuild 193, 0 failed; docs 282, 7
  failed (drawings, a sheet metal rule).
- Unit, the files of these areas: Ran 1921 tests; failed `test_ai_docs_contract` (pages to be made
  again) and `test_ai_assembly_freecad` (joint limits). These two groups are areas this branch does
  not touch; they were not compared with plain `develop`.

## Change list

- Sketching forgives careless clicks: a line wins over the axis behind it, a curve just beside the
  click is taken, and a line that touches a circle ends where you clicked.
- Ctrl+Z while a shape is half drawn takes back only that shape.
- The size of a circle is written beside it, and its middle can be dragged.
- Points on an axis snap to the grid.
- Drawings with lines drawn twice and tiny gaps give closed areas.
- Sketches that show the outline of a lofted part no longer wait seconds after every click.
- Delete, Trim and dimensions are faster in big sketches; so are selecting many curves and inserting a DXF.
- AutoConstrain can fix splines in place.
- A sketch on a face that a Press Pull moved stays when the Press Pull is suppressed.
