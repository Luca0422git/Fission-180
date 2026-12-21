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
   plain words; the limit is the parameters hunt's 1000 km
   (`parameters_core.refuse_endless`, the one rule after the merge).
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

With the merge of develop:

15. **A driven dimension could leave a very tight sketch unsolved** (one random run, lines 0.001 mm
    long, 16 dimensions). The curves are put back where they were, and when the sketch still does not
    solve the dimension is not added and says so. No check of its own: the same random run is clean
    now, but its steps ran differently, so it does not prove the fix.

## Found, not fixed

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

## Not reproduced

- The first hunter's "Horizontal/Vertical: list index out of range": the test applied the tool with one
  point. The real tool waits for the second one. The test is corrected.

## Tests run

After merging origin/develop (44fd7e36):

- `sketch_foolproof`, `hunt_constraint_matrix`, `sketch_value_signs_paste`, `value_box_wrong_and_exact`,
  `sketch_explain_box`, `book_sketch_c_names`, `book_sketch_c_dimension`, `book_sketch_b_dimension`,
  `book_sketch_b_dimension_edge`: PASS. `hunt_constraint_matrix` had 127 problems before the fixes; it
  leaves out FreeCAD's curvature line (above).
- Whole unit suite, one process per module: 454 of 454 modules OK.
- Headless `parameters_check`: 29 of 29 ok. Started by hand, FreeCAD crashed (SIGSEGV) while closing,
  after the last check; not looked into. `test_parameters_freecad` runs the same file and is OK.
- Random chains of constraints, dimensions, values, undo and redo (seeds 11 to 14): no problem.

After a second merge (develop at 57afea4d): 12 of 12 scenarios around constraints and dimensions PASS
(`sketch_foolproof`, `hunt_constraint_matrix` and the parameters hunt's two among them), 54 of 54 unit
modules for sketches, parameters and dimensions OK.

Before the merge: 119 of the wide sketch suite's 131 scenarios passed, none failed; it was stopped
there for the merge and **not run again since**. `sketch_foolproof` failed on the code before the fixes.

## Change list

- An angle's box takes formulas and names (`Tilt = 60`).
- A formula no longer turns a line that runs left or down to the other side; the box shows no minus.
- A fixed curve stays where it is; what would move it is refused and names the Fix.
- Constraints and values that would shrink a line to nothing are refused, by the line's name.
- Symmetry no longer leaves a broken sketch, and works on an arc's two ends.
- Fix works on the second corner of a rectangle.
- A size that FreeCAD's solver could not reach in one go is set all the same.
- Ctrl+Z no longer seems to do nothing after dragging something that cannot move.
- Delete on a sketch's origin or axes says they are always there.
