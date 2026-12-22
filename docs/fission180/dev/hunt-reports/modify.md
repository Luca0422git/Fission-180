# Form > MODIFY (helper C, branch `form/modify`)

## Next
1. (done) research `docs/fission180/parity/form-modify.md`, all 24 tools, their entries, tests, hammer, scenario.
2. **When A's T points are in** (`origin/form/solid`, its list, item 3): merge, then
   - clicks for what makes T points: Insert Edge on one edge, Insert Point on two edges, Bevel on one edge,
     Subdivide on one face (`gui/scenarios/form_modify.py` leaves them out: until then the dialog answers "T points
     are not worked out yet." and the preview logs a warning);
   - the hammer also draws cages with T points (`check` in `test_form_modify_hammer.py` skips them);
   - Exact uses `form_subdiv.insert` by itself as soon as it exists (`insert_edge`): try it.
3. Pull's "Auto" target (every body in sight). It needs the form's placement in `form_tools.Context` (B's file).
4. Handles: Bevel and Slide by dragging; `Option(handle="arrow")` is used by Thicken only.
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
- `form_cage.split_sides`: two T points on one side changed their order when one was moved past the other, and
  the cage was read wrongly. They now follow the edges (test: `TPoints.test_moved_past_each_other`).

## For the others
- **B**: `gui/form_steps.box()` no longer fits D's Box (rows are called "length faces", a plane is asked for): the
  scenarios that use it, and `form_first`, need it once `form/create` is merged. An error of a T point in the
  view's preview leaves an undo step open (seen after Insert Point's OK).
- **A**: a rounded outside corner of a sheet (UnCrease on a corner point, as Fusion has it) needs a mark in the
  cage: `form_subdiv` always holds a rim's corner.

## Not done, not confirmed
- `help.autodesk.com` is not allowed by this session's network settings; the help was read as search summaries.
- **Exact is not exact** for Insert Edge and for Subdivide of some faces: near (0.04 mm on a 20 mm box, Simple 0.87
  mm). A surface with evenly spaced lines cannot do it; whole bodies by 2, 4, 8... are exact.
- **G2** is refused against a face that is curved across the edge (the spec says why).
- Bridge on a symmetric form works on the picked sides only; a symmetry the form no longer has is dropped.
- Uncreasing a sheet's outside corner (above).

## Tests run
- `test_form_modify`, `test_form_modify_freecad`, `test_form_tools`, `test_form_core`: `Ran 93 tests in 6.639s OK`.
- scenario `form_modify`: `PASS (48 checks)`; `check_waits`: 0 fixed waits.
- hammer, 200 cases for each of 24 tools (`Ran 1 test in 77.003s OK`): no wrong cage, no other exception.

## Change list
- FORM > MODIFY: Insert Edge, Subdivide, Insert Point, Merge Edge, Bridge, Fill Hole, Erase And Fill, Weld Vertices,
  UnWeld Edges, Crease, UnCrease, Bevel Edge, Slide Edge, Smooth, Cylindrify, Pull, Flatten, Straighten, Match,
  Interpolate, Thicken, Freeze, UnFreeze and Delete work, each with a live preview.
