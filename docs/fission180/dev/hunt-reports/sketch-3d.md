# Parity report: the 3D sketch (gap G-63), branch parity/sketch-3d, 2026-12-22

## Next

Everything on the list is built. Open: "Not done, not confirmed" below. The parent session has to run
`tools/fission180/make_ai_docs.py` after merging (one new AI tool, `sketch_in_space`, one new parity section):
until then six checks of `test_ai_docs_contract` say the pages are out of date (with the pages
written they pass: tried, then taken away again).

## Decision: which solver (written before building on it)

A 3D curve's points are held by a small solver of Fission 180's own, in Python with numpy
(numpy ships with FreeCAD on every platform we build). What was looked at:

| Route | Sound? | Why |
|---|---|---|
| FreeCAD's sketch solver (planegcs) | No | Every point has two coordinates. Its Python side takes flat geometry only; a third coordinate is C++ work and a full build |
| One hidden flat sketch per plane, joined | No | A line chain that leaves its plane has points in two sketches; each solves without the other, so a dimension in one breaks the other. A skew angle fits in neither |
| The Assembly solver (Ondsel) | No | It moves rigid parts. A line whose length changes, an arc whose radius changes and a tangent spline handle are not rigid |
| SolveSpace's solver | Would work | It is compiled code we do not ship: a patch release carries only the Python module |
| **Own solver (chosen)** | **Yes** | The equations are few and well known; the method is the usual one (Newton steps that take the smallest move, by singular values) |

How it works, in plain words:

- The unknowns are the 3D points: a line is two points, an arc three (start, middle, end), a
  spline's handle is one more point. Lengths, radii and directions are worked out from them.
- Each constraint or dimension is an equation that is 0 when it is met. The solver takes steps
  that make all of them 0 while moving the points as little as possible.
- First only the end that should move may move (a longer line grows at its end); only when that
  cannot work may everything move.
- A new constraint is judged before it is kept: it cannot be met (refused, and the ones in its way
  are named); it says nothing new (refused; a dimension becomes a driven one, in brackets); else kept.
- Points tied to the flat sketch, to included geometry or to the origin do not move: the flat
  sketch drives the 3D curves, never the other way round.
- The stored places are where a solve starts from. A recompute never writes them, so the result
  depends on the design alone and not on the order things were changed in.

Limits, on purpose:

- A 3D constraint cannot move the flat sketch's curves or the model (they are its fixed references).
- Of several solutions (a corner bent up or down) the nearest to where the curve is wins, as in
  every CAD solver. A parameter that jumps far is walked there in steps.
- Made for sketches, not for thousands of curves: only the curves joined by constraints are solved
  together.
- A spline is held at its points and its handles, not along its length.

How Fusion does it: the method names of Fusion's own programming interface show which constraints
a 3D sketch takes besides the flat ones: point on a surface, line on a flat surface, line parallel to a
flat surface, curve perpendicular to a surface, distance from a line to a flat surface (Autodesk's help
for the Fusion API, `GeometricConstraints` and `SketchDimensions`, seen in search results only:
help.autodesk.com cannot be opened from here).

## Built (closes G-63)

How to try all of it: Create Sketch, tick **3D Sketch** in the Sketch Palette.

| What | How to try it | Check |
|---|---|---|
| Typed length and angles of a 3D line | L, click the origin, type `20`, Tab, Tab, `90`, Enter: 20 straight up. The boxes are the length, the angle in the drawing plane and the rise out of it. The typed values hold the line | `sketch3d_typed` A |
| Dimensions that drive 3D curves | D, click a 3D line, click beside it, type. Two lines: their angle. A point and a line, plane or face: the distance. An arc: its radius. A formula or `Reach = 18` works; Change Parameters lists them; double-click a dimension to change it; drag its text; Delete | `sketch3d_typed` B-I |
| Constraints in 3D | The CONSTRAINTS group on 3D curves; a plane is picked on the small coloured squares, a face or edge by clicking the part. What cannot be is refused, says why and lights up what is in the way | `sketch3d_constraints` A-E, H |
| Fillet between 3D lines | MODIFY > Fillet, click the corner, `3`, Enter. Also between a flat sketch line and a 3D line | `sketch3d_constraints` F-G, `sketch3d_shapes` G |
| Arcs | CREATE > Arc > 3-Point Arc: two ends, then a point on it or its radius | `sketch3d_shapes` A |
| Splines with handles | Click a 3D spline: grey handles at its points; drag a dot | `sketch3d_shapes` C-D |
| Moving points | Click a point: arrows, three plane squares, the point itself; type a distance, Tab for the next axis. Held points say so | `sketch3d_shapes` E-F |
| Sweep, pipe, loft rail; edited afterwards | A pipe along a dimensioned, rounded path; 30 made 40 in the sketch: the pipe is 10 longer | `sketch3d_uses` |
| Fully constrained | The palette's note and the padlock count the 3D curves | `sketch3d_typed` |
| AI connector | `sketch_in_space` draws, holds, rounds, dimensions, moves and deletes 3D curves in one undo step; `get_sketch` lists them; sweep, pipe and loft take them as a path | `sketch3d_constrain_check` 13 |

The solver: `test_sketch3d_solve_core` (33 tests, the numbers worked out by hand, and 100 random pipes);
in the real program without a window: `sketch3d_constrain_check` (76 checks: also the model changing
under a constraint, a moved component, save and open, an old design left as it was).

## Decided

- A point drawn on the sketch's origin stays on it (it was free: a dimension would have moved the start).
- Typed values hold the line; a line drawn without typing is held by nothing, as before.
- Horizontal/Vertical on a 3D line means along the nearest of X, Y and Z.
- Seen from straight above, where a flat and a 3D curve lie on each other, a click takes the flat one.
- A fillet keeps its corner as a point, so another radius finds the same corner.
- Extrude got no direction box: Fusion's has none ("Extrude is defined to always be perpendicular to the
  plane the sketch is on", Autodesk forum). Sweep with Orientation Parallel along the 3D line does it, tested.

## Fixed on the way

- A 3D line drawn from a point that had moved since (a sketch corner it was tied to) did not join it.
- 3D arcs could not be picked, deleted or snapped to in the window with 3D Sketch on.

## Not done, not confirmed

- Autodesk's help cannot be opened from here: the exact look of Fusion's 3D value boxes, and whether Fusion
  adds constraints to a typed 3D line, are guesses (marked in `parity/sketch.md`).
- Symmetry and Curvature between 3D curves: not built (both still work on flat curves).
- Extrude > To Object on the end of a 3D line takes its height at that moment and does not follow it later
  (so for every corner picked there, 3D or not).
- The manipulator has no turning handles: a slanted plane is reached by typing the angle and the rise.
- Nothing here needs a full build.

## Tests run (2026-12-22, `origin/develop` had nothing new to merge)

- Unit suite: `Ran 7070 tests in 3283.091s`, `FAILED (failures=8, errors=1, skipped=24)`. All nine come from
  the new AI tool: its first name had a digit in it and its example was not recorded yet (three checks,
  fixed since, run again: pass), and the six checks of the generated pages above.
- Golden models: `golden summary: {'pass': 720, 'xfail': 2}`.
- Headless: `headless summary: 1104 calls, 0 failed, 225 tools called, 0 missing`; `docs summary: 260 items,
  0 failed`; `agent summary: 81 checks, 0 failed`; `recognize summary: 71 parts, 0 failed`; `all passed`.
- Window: all 150 `sketch*`, `book_sketch*` and `fixsketch*` scenarios pass; the four new ones pass 3 of 3 on
  a slowed machine (`--stress --repeat 3`); 67 more that touch it (sweep, pipe, parameters, browser,
  timeline, marking menu, ribbon, search, and the ones that click through every menu command) pass. No failures.
- `check_waits.py`: fixed waits 0, timer paced 0.

One older check was changed because the behaviour changed on purpose: `sketch3d_follow` looked for the first
tied 3D point, which is now the one on the origin; it skips that one.

## Change list

- 3D Sketch: type a line's length and angles while drawing it; the line keeps what you typed.
- Sketch Dimension works on 3D curves: lengths, distances, angles, radii, with formulas and parameters.
- The constraints work in 3D, also to the sketch's planes and to faces and edges of the part.
- Fillet rounds the corner between 3D lines, or a flat and a 3D line.
- 3-Point Arc draws in 3D.
- 3D splines have tangent handles you can drag.
- A 3D point can be moved in a plane or freely, not only along an arrow; Tab picks the axis of a typed distance.
- 3D arcs can be picked and deleted with 3D Sketch on.
- "Fully constrained" and the padlock count the 3D curves.
- Pipes, sweeps and lofts along 3D curves follow their dimensions.
- The AI connector can draw and dimension 3D curves.
