# Hunt report: sketch-modify (2026-12-21)

Branch `hunt/sketch-modify`. Handed over to a new session part way through (the parent's request);
this is what was done and seen.

## Bug fixed

### 1. Trim broke a formula and left the sketch invalid (commit b6fddafe on this branch)

How to reproduce (before the fix): in a sketch, draw a line across a rectangle and give it a
length dimension named `tall`. Give another dimension (a circle's diameter) the formula
`tall / 6`. Trim the end of the line that sticks out of the rectangle.

- With the AI's `sketch_trim`: "Not done: sketch_trim left 'Sketch1' invalid: []", which tells
  the user nothing.
- In the window: the trim was done, then taken back a moment later by the sketch's general
  "formula lost its dimension" check.

Cause: trimming the end of a dimensioned line drops its length dimension (right: Fusion does the
same), but here a formula used that dimension, so the formula broke.

Fix: `sketch_modify_tools.trim_piece` (used by a Trim click, a Trim drag and the AI) now notes
which dimensions formulas use before trimming. If one is gone afterwards, it refuses with the same
words Delete uses ("tall is used by: another dimension of Sketch 1. Change those first; nothing was
changed"), and nothing changes. A used dimension that FreeCAD moves onto what is left (trimming the
middle of the line keeps the 60 mm span) keeps its name (`parameters.carry_names`).

Test: new `Fission180Tests/headless/sketch_modify_hunt_check.py` (case_trim_used_dimension),
run by `Fission180Tests/unit/test_sketch_modify_hunt_freecad.py`. It fails on the old code (the
"left invalid" message) and passes with the fix.

CHANGELOG line: "Sketch Trim no longer breaks a formula: trimming a curve whose dimension a
formula uses is refused with the reason, as Delete does, instead of leaving the sketch broken."

## Suites run

- `test_sketch_hunt_freecad.py`, `test_sketch_modify_hunt_freecad.py`, `test_trim_twins_freecad.py`
  and the other `*trim*` / `*twins*` unit tests, with real FreeCAD 1.1.4: 44 passed.
- Not run: the GUI scenarios (`sketch_trim_curves`, `sketch_modify`, `sketch_tools_modify`) and the
  full unit suite. Run them before merging.

## Checked and found working (no bug)

Probed headless through the AI tool layer, which runs the SKETCH tab's own code. Undo was checked
after each step that succeeded, and it always gave back the same sketch.

- Fillet on a fully constrained rectangle corner: radius 100 refused with the reason; 1e-6, 19.999
  and 20 work, nothing is flagged and DoF stays 0.
- Chamfer: too big a distance is limited to what fits (50 -> 40); distance 10 at 89 degrees is
  limited to 0.70 mm (right: the other side would be about 573 mm long); two distances work.
- Break on a spline, an ellipse, an arc and a 0.002 mm line works. A circle nothing crosses, and a
  line lying along a rectangle side, are refused with "crosses no other curve".
- Trim on a 0.002 mm line, a rectangle side, a lone circle and a dimensioned line end works. A
  trim that leaves an end free drops that end's placement (DoF 0 -> 1), as Fusion does.
- With a formula on a line's length: trimming or breaking the middle, Move/Copy, Mirror and
  Toggle Construction all keep the formula. Delete refuses with the reason.

## Open: not looked at yet (for the next session)

- Possible behaviour question (not a crash): Trim on a rectangle side that has a shorter line
  lying along part of it removes the whole side and the shorter line. An end touching the side
  is not taken as a cut point. Fusion may cut only the overlapping stretch. Check against Fusion
  before changing anything.
- Not probed yet: Scale (factor tiny or huge, splines, ellipses, constrained curves; it can be
  driven headless as in `ai/actions/sketch_actions._tool` with `SketchScale.apply`); rectangular
  and circular sketch patterns with odd quantities, distance 0, or a centre on a patterned curve;
  Mirror of splines, ellipses and projected edges; Move/Copy of projected curves; Project/Include;
  Extend of splines (my probe picked a point off the curve); Fillet between a spline and a line
  (my probe chose a corner where 3 curves meet); every GUI-only path (drags, Esc part way, repeated
  use with Undo).
- The probe scripts are not in the repository: they were throwaway. The pattern is in
  `sketch_modify_hunt_check.py`.
