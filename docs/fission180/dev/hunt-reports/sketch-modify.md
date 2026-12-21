# Hunt report: sketch-modify (2026-12-21)

Branch `hunt/sketch-modify`. Two hunters: the first found bug 1, the second the rest. All checks are
in `Fission180Tests/headless/sketch_modify_hunt_check.py` (run by
`Fission180Tests/unit/test_sketch_modify_hunt_freecad.py`); the numbers there and here are the same.
Each check failed on the old code for the reason given.
With real clicks and keys: the scenario `sketch_modify_hunt` (it fails on the old code in D, E and F).

How it was hunted: every tool run through the AI tool layer (the SKETCH tab's own code) on 13
awkward sketches (fit point, control point, closed and rational splines, conics, ellipses, arcs,
slots, polygons, overlapping, touching and 0.01 mm curves, a fully dimensioned rectangle), several
thousand calls, each checked for: the right shape, nothing else moved, nothing flagged by the solver,
one undo step, Undo and Redo giving exactly the same sketch, and a refusal changing nothing. Trim
and Break also on several thousand random curves with lines ending on them.

## Fixed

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

Change list line: "Sketch Trim no longer breaks a formula: trimming a curve whose dimension a
formula uses is refused with the reason, as Delete does, instead of leaving the sketch broken."

### 2. Break and Trim changed the shape of a conic (5e9188ef)

Draw a Conic Curve across a line, then Break it. The curve moved by up to 0.9 mm, it was cut at one of
its two crossings, a bit of 0.0001 mm was cut off at its end, and the whole conic's three control
circles and two guide lines stayed lying there. Cause: FreeCAD's solver is free to change the weights
of a rational spline's pieces, and does when the two end weights differ; the conic's own guide lines
counted as curves crossing it. Fix: the pieces get exactly the conic's shape, written with end weights
1, their weights held (`sketch_build.exact_pieces`, `standard_form`); the old helpers go.

### 3. Trim, Break and Extend missed a curve that ENDS on another curve (c2beb4f3) - the big one

Draw a line from one side of a shape to another, then Trim the side. About every second time (it hung
on the last digit of the line's end) the line did not count as a crossing: Trim took the whole side,
Break said there was nothing to break at, Extend ran on past it. Cause: OpenCASCADE's
`intersectCC` misses a curve ending exactly on the other. Fix: `sketch_build.meetings` adds the ends
lying on the curve. Missed before: 26 to 56 % of random cases on lines, arcs, circles and ellipses
(300 of each); now none.

### 4. Trim and Break of a circle did nothing at some angles (c2beb4f3)

"Geom_TrimmedCurve::U1 == U2" in the log, nothing in the sketch. FreeCAD's split rounds the full turn
away at about 1 angle in 9. Fix: `sketch_build.open_at`.

### 5. Break and Trim of a fit point spline moved it (c2beb4f3)

By up to 0.06 mm in about 8 % of random cases, sometimes refused instead ("cannot be removed without
moving 1 other curve"). Cause: FreeCAD shows a piece's control points with another radius than their
weight, and the solver, putting that right, moved the curve. Fix: `_exact_again`.

### 6. Trim of an ellipse arc left a sliver (c2beb4f3)

FreeCAD's trim stops at the ellipse's own axis. The axes are taken away first and come back.

### 7. Extend dragged the whole shape along (d08b88d2, a7e94d73)

Extend a side of a pentagon to a line: every other side moved, by up to 11 mm. Extend a rectangle's side:
the line it should reach came to it instead. A refused Extend left curves half moved, also after Undo.
Cause: FreeCAD's `extend` moves the point with all that is joined to it, and changes the curve outside
the undo step. Fix: `sketch_modify_tools.extend_end` grows the end itself. What was joined to the end
stays where it is, on the line that now runs past it; the length dimension is measured to that corner.
Extend and Break in the window now also refuse to take a dimension a formula uses.

### 8. Chamfer with two distances, or distance and angle, moved the rest of a free shape (2e6623fe)

A pentagon by up to 1.6 mm. The ends are now put in place first instead of pulled there by the solver.

### 9. A polygon's other sides stopped being equal (2e6623fe)

After Fillet, Chamfer, Trim, Extend or Break of the first side (every side is tied Equal to that one),
the next drag pulled the polygon out of shape. New `sketch_equal_sides.py` ties them to each other.

### 10. Mirror did not hold the copy of a slot or an ellipse (5df9392d and the commit after)

A sloped slot's copy could still move in 2 ways, an arc slot's in 3, an ellipse's in 1, so a drag pulled
it out of symmetry. A level slot's copy worked, but the palette said "partly redundant constraints...
Delete one of them". Fix: `sketch_mirror_link.choose`. An arc slot's copy keeps 1 free movement.


### 11. A spline's and a conic's own lines were left behind (6b3adc63)

Delete a conic: its two dashed guide lines stayed. The same with a spline's tangent handles. Move/Copy
and Scale left those lines where they were; the AI's move_copy left all of a spline's fit and control
points behind, so the moved spline could not be edited. Fix: `sketch_move_tool.moving_group`,
`sketch_arc_middle.delete_also`.

### 12. Trim of a circle lost its diameter (15ea48b3)

Draw a 16 mm circle, a line across it, Trim the upper half: the arc left had no size any more, without a
word (its Equal and Tangent went too). FreeCAD's split leaves them on the half that goes. Now the circle
itself becomes the arc.

### 13. A few new splines were not where they were put (2d46f682)

A control point spline's points could land up to 0.35 mm off (2 of 150 here; it hangs on what was solved
before in the session). Same cause as 5. Fix: `sketch_spline_edit.expose`. In the window FreeCAD's own
tool draws these splines, so there it only touched splines made by Fission itself (the AI, patterns,
tangent handles, a spline FreeCAD's tool did not make).

### 14. Break of a line that had been offset turned the sketch red (c8f8b402)

FreeCAD's split copies Parallel and Perpendicular to both pieces, once too often. The AI refused the
Break; the window has no such check and left the redundant constraint. Fix:
`sketch_build._drop_said_twice`.

After these fixes: about 900 random chains of 8 tools on one sketch (trim, break, extend, fillet,
chamfer, offset, mirror, patterns, move, copy, construction, delete), then the whole chain undone
and redone. Checked at each step: the sketch solves, nothing is redundant or conflicting, one undo step, a
refusal changes nothing. No step failed. (That nothing else moves was checked in the one by one runs, not
here; "partly redundant" was not counted.)

## Found, not fixed

- Where three ends meet in one corner, a constraint on it may name another of the two joined ends after
  Undo than before (the same point: nothing changes on screen).
- Esc in the middle of a Trim drag keeps the pieces already taken, as one undo step (Ctrl+Z brings them
  back). Fusion may do otherwise: not known.
- `run_tests.sh --scenario NAME` with a name that does not exist runs nothing and says "all passed".
  Outside the area; it hid a mistake of mine once.
- A rectangular pattern of an arc slot in two directions: one constraint of the original is called partly
  redundant (all copies are held).
- Trim on a side that has a shorter line lying along part of it removes the side between the real
  crossings and the shorter line with it. This is written down as wanted (Luca, 2026-12-15: "the edge the
  user sees is trimmed"). Fusion may cut only the shared stretch: check in Fusion before changing it.
- Mirror of a half circle that is joined to nothing: the copy keeps 1 free movement (FreeCAD has no
  constraint that holds it without a redundancy).
- Mirror within 0.005 mm of the mirror line: the copy lands on the original (the solver's choice).
- Offset takes lines, arcs and circles only, and says so; Fusion also offsets splines and ellipses.
  Done 2026-12-21 (`sketch_offset_free.py`): made, fixed in place; it does not follow its original.

## Not reproduced

- Trim, Break and Extend at projected edges (a body's face projected, 48 calls, five trims in a row, the
  body then made narrower): all right, the trimmed line follows the body.
- Newly drawn fit point splines: 40 random ones went exactly through their points.

## Tests run

On 93f1a136 (this branch merged with develop):

- Sketch window scenarios (sketch_*, book_sketch_*, fixsketch_*, sketch2_*, sketch3d_*, fixpattern_*, the AI's sketch
  ones), in three parts: 48 of 48, 47 of 47, 47 of 47, each part "all passed".
- `sketch_modify_hunt_check`: 174 checks, none BAD.
- Every unit test file, four at a time: 472 files, 6966 tests, 470 files passed. The two that failed:
  - `test_insert_damaged_freecad`: ".stl: cut near its start: nothing comes in 6". Not this area; develop has a newer
    commit about it (33cb180e), not run here.
  - `test_presspull_complex_freecad`: a time limit (4.79 s, limit 4.5 s). Alone, a smaller limit there fails now and
    then ("next step" 0.90 to 0.93 s, limit 0.9 s): once in 3 runs on 93f1a136, once in 2 on this branch without the
    others' work, once in 2 on the code before the hunt (42c91b20). Not from these changes: the limit is too near.
- `test_edge_kinds_freecad` failed once in an earlier run that was stopped by its time limit (2f9b0769), and passed
  all 5 times on 93f1a136. The cause was not found.

## Change list

- Trim, Break and Extend now see a line that ends exactly on another curve: Trim takes only the piece you click,
  not the whole side.
- Trimming a circle keeps its diameter.
- Extend moves only the end you extend; the rest of the shape stays where it is.
- Trim and Break of a circle work at every angle.
- Trim and Break keep the exact shape of splines and conic curves, and leave nothing behind.
- Trim of an ellipse arc no longer leaves a sliver.
- Trim, Extend and Break no longer break a formula: they say which formula uses the dimension.
- Chamfer with two distances no longer moves the rest of the shape.
- A polygon's other sides stay equal when you cut one of them.
- Mirrored slots and ellipses follow the original fully, without a "partly redundant" warning.
- Deleting, moving or scaling a conic or a spline takes its guide lines and tangent handles along.
- A new control point spline goes exactly where its points were put.
- Break of a line that has been offset no longer turns the sketch red.

## Checked and found working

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
- Second hunter: Rectangular and Circular Pattern (odd quantities, distance 0, a centre on a patterned
  curve), Move/Copy (0, 0.0001 and 100,000 mm, 360 degrees), Scale (0.001 to 1000), Construction and Delete
  on every sketch above: no bug found.
