# Hunt report: sketch constraints (2026-12-21), handed over unfinished

Stopped early on the parent session's request; a new session takes over this area. **No fixes
were made.** What exists is a fuzz scenario and its first run's findings, none of them confirmed
by hand yet.

## The fuzz scenario (WIP)

`src/Mod/Fission180/Fission180Tests/gui/scenarios/hunt_constraint_matrix.py`: a sketch with a
line, a second line, a Horizontal line, a construction line, a circle, an arc, an ellipse, an arc
of ellipse, a spline and a sketch point. Every constraint tool is started for real and given
every combination of picks (curves, their ends and centres, the origin, the axes) through the
tool's own `fits` / `why_not` / `apply`. It checks: wrong picks get words, refusals leave the sketch
and the undo list as they were, a constraint that is added leaves a sketch that solves cleanly with
no curve squeezed to nothing, and Undo restores the sketch. One run takes several minutes. Its
`rebuild()` (recovery after an Undo that fails) only deletes extra constraints; it does not move
curves back yet.

Run: `tools/fission180/run_tests.sh --freecad .fission180-cache/freecad --only scenarios --scenario hunt_constraint_matrix --out <dir>`

## What the first run found (one run, not yet reproduced by hand)

1. **Horizontal/Vertical: "could not be added (list index out of range)"** (20 cases). The first
   pick was a single point (for example the origin `(-1,1)` or a line's start `L1.1`), which the
   matrix applied on its own. In the real tool one point is not complete (`complete()` needs a line
   or two points), so this may be the matrix calling `apply` with one point. Check that first. If a
   selection of one point can reach `apply` (picks first), `_delta` indexes `picks[1]` and raises:
   that would be a real bug, and the raw exception text is shown to the user.
2. **Midpoint on an arc: raw text "could not be added (the point cannot reach the arc's
   middle)"** (point = origin, or an ellipse arc's end, with arc A). The wording comes through
   `apply`'s generic exception path ("could not be added (...)") because `Midpoint.constrain`
   raises ValueError outside `forms()`. The reason itself is plain; the wrapper should be
   "Midpoint: not added, the point cannot reach the arc's middle." (small fix in `_constrain_own`
   / `constrain_one`: catch ValueError like `forms()` does).
3. **Report view errors while trying** (they fail any GUI scenario):
   - Coincident: `<Exception> Geometry.cpp(1107): LProp_CLProps::CurvatureNotDefined()`, printed
     many times (probably a point put on the spline or on a line, where FreeCAD asks for a
     curvature that is not defined). Find which pick prints it. If a real click can reach it,
     wrap it in `preview.quiet()` or avoid the call.
   - Midpoint: `Updating geometry: Error build geometry(7)` / `Invalid solution from DogLeg
     solver.` (a failed try on an arc that is not kept quiet: `sketch_arc_middle.hold` solves
     outside `preview.quiet()`).
4. **Symmetry of two points: about 40 combinations reported "left a sketch that does not solve"**
   (code -3, redundant `[2, 1]`, one new `Symmetric` kept), for example two points mirrored about
   the line that one of them belongs to (`Symmetric 7,1, 7,2, 0`: the spline's two ends about
   line L1; `Symmetric 0,1, 2,2, 0`: L1's start mirrored about L1 itself). This may be a matrix
   artifact: constraint indices 1 and 2 are not in the reference sketch, so an earlier Undo may not
   have restored it. Check one by hand. If it is real, Symmetry keeps a constraint the solver calls
   redundant or partly redundant, and `core.judge` should refuse it.
5. The modal-dialog watch, Tangent (80 tried, 10 refused) and the other tools showed nothing else
   in this run. Coincident, Collinear, Concentric, Fix, Parallel, Perpendicular, Curvature and
   Equal finished without matrix problems apart from the Report-view errors above (judged from
   the summary lines; the full list of 145 problems is in that run's result JSON, which was not
   kept).

## Not started

Sketch Dimension (values 0 / negative / huge / formulas / names / units / parameters), driven
dimensions, fully-constrained colour, dragging constrained geometry, deleting constrained
geometry, auto-constraints.

## Suites run

Only `hunt_constraint_matrix` (FAIL, as above). No fix, so no other suite was run.

## CHANGELOG lines

None (no fixes).
