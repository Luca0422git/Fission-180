# Form > MODIFY (helper C, branch `form/modify`)

## Next
1. (done) research, 24 tools, entries, tests, hammer, scenarios; T points through all of them, with clicks.
2. (done) Pull: Auto (any body in sight). Exact keeps the surface, also for one edge, some faces, Insert Point.
3. (done) a mouse, a bottle with a handle, a mask, a cup made with the tools (`Fission180Tests/form_things.py`).
4. Handles: Bevel and Slide by dragging (`Option(handle="arrow")` is used by Thicken only).
5. The help pages themselves, once `help.autodesk.com` can be opened: everything marked Guess in the spec.

## Built
- `form_modify.py` (all names, the FORM tab's entries), `form_modify_base.py` (checks, chains, sides with T points,
  where the surface lies), `form_modify_lines.py` (Insert Edge, Subdivide, Insert Point), `form_modify_join.py`
  (Merge Edge, Bridge, Fill Hole, Erase and Fill, Weld, UnWeld, Delete), `form_modify_edges.py` (Crease, UnCrease,
  Bevel, Slide, Thicken, Freeze, UnFreeze), `form_modify_shape.py` (Smooth, Cylindrify, Pull, Flatten, Straighten,
  Match, Interpolate).
- To try: Create Form, Box, a double click on an edge, MODIFY > Insert Edge.
- Checks: `unit/test_form_modify.py` (numbers by hand), `unit/test_form_modify_hammer.py` (random cages;
  `FISSION180_FORM_HAMMER=200` for the long run), `headless/form_modify_check.py` (real bodies, valid solids),
  `gui/scenarios/form_modify.py` (clicks: Insert Edge, Bevel, Crease, Delete, Fill Hole, Bridge, Insert Point, Thicken).

## Fixed
- `form_cage.split_sides`: two T points on one side changed their order when one was moved past the other.
- An endless loop in `form_knots` (a star point halved for ever; `fixtures/form_endless_lines.json`). A had bounded
  the work at the same time; merged. No form is refused any more for its T points: at worst they count as corners.
- Bevel on one edge moved the surface half a face all round the body: beside a face that has not four corners T points
  now count as corners, there alone (`form_knots._beside_others`; test `Local.test_far_away_nothing_moves`).
- Insert Point worked out the first click's place from the second click's ray (found by the click scenario).
- A line put in with Exact lost its shape when another body came to the form (`knots` was not passed on).

## For the others
- **A**: FreeCAD's own volume of the finished mouse is 1.7 % too large: 176,852 mm3; its triangles and the shown surface
  say 173,938. The shape itself is right (no point off by 0.05 mm). It is the last step of `form_things.mouse()`; the step
  before is right. The face that wraps round the sides (8 edges, u 0 to 12) differs by about the same amount. Properties
  and the print's weight would show it. `headless/form_modify_check.py` prints both numbers.
- **A**: one face of a box subdivided (Simple): on the far side, where its two lines cross, 0.02 mm are left.
- **A**: a rounded outside corner of a sheet (UnCrease on a corner point) needs a mark in the cage.
- **D**: `test_form_script.test_an_open_rim` fails on `form/window` itself.

## Not done, not confirmed
- `help.autodesk.com` is not allowed by this session's network settings; the help was read as search summaries.
- Exact says how far the surface moved where it cannot keep it (3 x 3 round star points: 0.0015 mm on a 20 mm box; Insert
  Point from corner to corner: more). Where nothing works it says to use Simple.
- **G2** is refused against a face that is curved across the edge (the spec says why).
- Bridge on a symmetric form works on the picked sides only; a symmetry the form no longer has is dropped.
- With many lines that end inside the form the dialog says that the surface is drawn a little simpler.

## Tests run
- all 21 `unit/test_form*.py`, with FreeCAD: OK but `test_form_script` (above, not from here).
- scenarios `form_modify`: `PASS (48 checks)`, `form_modify_part`: `PASS (30 checks)`; `check_waits`: 0 fixed waits.
- hammer, T points drawn too: 40 cases for each of 24 tools: 675 made, 285 refused in words, 0 wrong, 0 over 6 s.

## Change list
- FORM > MODIFY: Insert Edge, Subdivide, Insert Point, Merge Edge, Bridge, Fill Hole, Erase And Fill, Weld Vertices,
  UnWeld Edges, Crease, UnCrease, Bevel Edge, Slide Edge, Smooth, Cylindrify, Pull, Flatten, Straighten, Match,
  Interpolate, Thicken, Freeze, UnFreeze and Delete work, each with a live preview.
