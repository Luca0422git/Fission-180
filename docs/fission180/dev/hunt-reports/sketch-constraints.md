# Hunt report: sketch constraints and dimensions (2026-12-21)

A first hunter stopped early and left a test that tries every constraint tool on every pair of
things (`hunt_constraint_matrix`). This session checked its findings, fixed the real ones and went on
to dimensions, dragging, deleting and Fix. The checks for the fixes are in the new scenario
`sketch_foolproof`; each was run on the code before the fix and failed there.

## Fixed

Commit fbb4ba95 (all in `sketch_constrain_tools.py`, `sketch_mode.py`, `parameters.py` unless said):

1. **An angle took no formula and no name.** Type `120/4`, `Tilt = 60` or a parameter into an
   angle's box: "Unit mismatch (mm != deg)". Cause: the box read every formula's result in mm.
   A formula that gives 0, a negative angle or 360 and more is now refused in words.
2. **A formula turned a line round.** A size measured leftwards, downwards or clockwise (a line drawn
   to the left, a point fixed left of the origin, a line drawn downwards with a typed angle) is a
   negative number in FreeCAD. A typed number kept the direction, a formula or name did not: the
   line flipped over. The box also showed "-30 mm", and typing -31 was refused. It now shows the size.
3. **Fix did not hold.** Fix a line, then Horizontal or a length: the fixed line moved. Cause:
   FreeCAD's Block gives way when nothing else can move. Now refused, naming the Fix; the size of a
   fixed curve is a driven dimension.
4. **Collinear flattened a rectangle.** Its top and bottom onto one line: the sides shrank to
   nothing and it was called "added". Refused now: "Line 2 and Line 4 would shrink to nothing".
5. **A typed value did the same** (an L shape whose step is typed away). Refused, naming the line.
6. **Symmetry left a sketch that no longer solves**, when one of the two points lies on the mirror
   line (the origin about an axis, a line's own end). It solved once, and failed at the next change.
   Every new constraint is now solved twice before it counts as fitting.
7. **`1/0` and `1e400` said "syntax error"**, and a size of 1e15 mm was accepted. Refused in
   plain words; the most a dimension in a sketch takes is 10 km.
8. **"That value does not fit" for a value that does fit.** An arc's end 33 mm from a point, typed
   138.6: the solver does not find its way that far in one go. It is now taken there in steps
   (one second at most).
9. **Midpoint on an arc** wrapped its reason in "could not be added (...)", and failed tries of it and
   of typed values printed red lines in the (hidden) Report view.

Commit 70ca6d36:

10. **Ctrl+Z seemed to do nothing** after dragging something that cannot move (fixed or fully
    constrained): FreeCAD made an undo step of it. That step is taken away.
11. **Symmetry of an arc's two ends about a line** put both ends on one spot or changed the radius
    (10 to 26 mm). The arc is now turned and moved whole.
12. **Toggle Driven** made the size of a fixed curve driving again. It stays driven and says why.
13. **Delete on the origin or an axis** did nothing without a word and left an undo step.

Last commit:

14. **Fix refused the second corner of a rectangle** ("part of it is already said by..."), since the
    level line held half of it. Only the missing half is now added.

## Found, not fixed

- **Open, being worked on:** a driven dimension can leave a very tight sketch unsolved (one random run
  in sixteen, seed 13: lines 0.001 mm long, 16 dimensions).
- **Needs a full build:** a point on a spline can print "LProp_CLProps::CurvatureNotDefined" in the
  Report view (hidden from people). FreeCAD's drawing code works out the curvature a hair past the
  spline's end (`EditModeGeometryCoinConverter.cpp`). Harmless; the matrix ignores this one line.
- **Dragging a circle's rim to its centre, or a line's end onto its start,** prints FreeCAD errors in
  the hidden Report view. The shape goes back as it was. Silencing them would hide our own warnings too.
- **`sketch_value_new_params` is flaky** (step d_drawn2, "the next circle was drawn") when the machine
  is busy: 1 run in 6 failed on the code before this branch and 1 in 6 on this branch. Cause not found.
- **Change Parameters** (the parameters hunter's area) shows a leftward size as "-33 mm" and "-Rx" and
  takes signed numbers there, while the box in the sketch shows the plain size.
- **A parameter changed later** can still move a fixed curve that has a size following it.
- **Two circles about one centre with a small gap:** typing a big diameter for the inner one can make it
  the outer one (gap 0.5, diameter 24.5 to 40). The gap stays right.
- `5 inch` is not understood in a value box (`5 in` is).

## Not reproduced

- The first hunter's "Horizontal/Vertical: list index out of range": the test applied the tool with one
  point. The real tool waits for the second one. The test is corrected.

## Tests run

- `sketch_foolproof`: PASS with the fixes, FAIL on the code before them.
- `hunt_constraint_matrix`: 127 problems before, none after the first commit (only FreeCAD's curvature
  line was left, ignored since; the run with that line ignored is still to do).
- Random chains of constraints, dimensions, values, undo and redo: 16 runs, 1 problem (above).
- Unit test modules for sketches, parameters, dimensions: 52 of 52 OK after the first fixes. The whole
  unit suite was stopped part way (slow): still to do.
- The wide sketch suite (131 scenarios) is still running: 31 passed, none failed so far.
