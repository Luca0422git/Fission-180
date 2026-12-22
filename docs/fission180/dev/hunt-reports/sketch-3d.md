# Parity report: the 3D sketch (gap G-63), branch parity/sketch-3d, 2026-12-22

## Next

Both lists are built, nothing is open. After merging, run
`tools/fission180/make_ai_docs.py`: until then the checks of the AI's generated pages say they are out of
date (`sketch_project` has a new kind, `sketch_in_space` two new constraints, extrude's `to` takes a point).

VR sketching has its own report: `vr-sketching.md`.

## Second list (2026-12-22)

### Built

| What | How to try it | Check |
|---|---|---|
| Symmetry between 3D curves | 3D Sketch on, CONSTRAINTS > Symmetry: two points (lines, arcs), then the plane's coloured square or a line | scenario `sketch3d_mirror` A |
| Curvature at a 3D spline's end | CONSTRAINTS > Curvature: the spline, then the line it joins | `sketch3d_mirror` B; the finished edges' curvature measured in `sketch3d_constrain_check` 14 |
| Extrude To Object on a point follows | Extrude, Extent To Object, click a 3D line's end or any corner; change it later | `extrude_point_check` (19), `sketch3d_mirror` C-D |
| Intersection Curve: a plane as what it meets | CREATE > Project / Include: a circle, Next, a construction plane | `surface_curves_follow_check` 11 |
| Spun Profile (new) | CREATE > Project / Include: a block, Next, one of the sketch's axes; Finish, Revolve or Extrude its area | scenario `sketch_spun_profile`; `spun_profile_check` (24); `test_sketch_spun_core` |
| Project to Surface shows its result before OK and takes a direction | Along Vector, Direction, click an edge | `sketch_spun_profile` E; `surface_curves_follow_check` 10 |
| The AI connector does all of these | `sketch_project` kind `spun_profile`; `sketch_in_space` `symmetric`, `curvature`; extrude `to` `{"point": ..., "of": ...}` | the headless tool run |

### Fixed

- **Project to Surface and Isoparametric curves landed in the wrong place** on a part whose component does not
  stand at the origin, and **were lost when the part's outline changed** (an error, the curves stayed where they
  were). 20 of the 30 first checks of `surface_curves_follow_check` failed before.
- **Included curves, 3D constraints on a part and the point an extrude ends on jumped** when a component had been
  moved and anything was computed again. Now they follow the part's changes and not its later moves, as in Fusion (an
  Autodesk employee on the forum: a move after the sketch is computed after it), as Project already did here.
- Many 3D curves (300 lines, 600 constraints): a drag step 0.35 s to 0.04 s without a window, 0.68 s to 0.31 s in the
  window here (no graphics card); setting a dimension 0.58 s to 0.1 s; opening such a sketch about 1 s. Scenario
  `sketch3d_many`.

### Closed already

- Intersection Curve was built here and on `parity/sketch` at the same time. When merging `develop` the other one was
  kept (it can be edited again, and designs may use it already); this branch's was taken out, its two extras moved over.
- Include 3D Geometry and Isoparametric Curve have what Fusion's have, apart from the fixes above.
- Offset of a curve on a face, or of 3D curves: Fusion has neither (Autodesk's help: flat sketch curves only).

### Not done, not confirmed

- Spun Profile takes whole bodies; Fusion also single faces. A line of the open sketch itself cannot be the axis (its
  two axes can). When the part later sweeps more separate areas than before, it says so and has to be made again. A plate
  with 42 crossing holes takes about 10 s to work out, a usual part well under one.
- Fusion's Projection Link box is not in the two new tools (Break Link does it for Intersection Curve).
- Where a sketch stands in the timeline against a Move is not looked at: "later" means after the pick.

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
- The manipulator's planes turn now (closed 2026-12-22, scenario `sketch3d_turned_plane`): drag one of
  its three balls, 5 degrees a step; a click on a ball straightens them. The steps, the click and that
  each command begins straight are **guesses**. A typed angle there places the line but is no
  dimension, because the turned plane is no part of the sketch; its length is one.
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

## Tests run, second list (2026-12-22)

After the merge at `fea390687c`, everything once:

- Unit suite in three parts: `Ran 2458 tests`, `Ran 2662 tests`, `Ran 2400 tests`; 8 failures.
- Window: 219 scenarios, 4 failed twice: `ribbon_customize`, `look_unchanged`, `ribbon_sweep`, `sketch_spun_profile`.
- Headless: `headless summary: 1143 calls, 3 failed, 230 tools called, 3 missing`; `docs summary: 271 items, 28 failed`;
  `agent summary: 212 checks, 5 failed`; rebuild, rebuild-mcp and recognize 0 failed.
- `xr_check: passed` (`fake: 515 checks, 0 failed`; `leave-exit: 25`, `leave-again: 16`, flat mode `85`, 0 failed).
  Step 8, the characters on Android, was skipped: a piece is missing here.

Then `develop` at `7c95e7df2f` (it holds this branch too): not everything again, only what had failed, this area's
suites and the whole headless run.

- Unit, what failed plus all sketch, theme and laser tests: `Ran 1024 tests`, 2 failures, both the same generated page
  (`docs/ai/user/dev/lessons.md is out of date`): run `make_ai_docs.py`. The other earlier failures pass.
- Window: `ribbon_customize`, `look_unchanged`, `ribbon_sweep`, `sketch2_project`, `sketch_intersection_curve` and all
  13 `sketch3d_*` pass.
- `sketch_spun_profile` failed again, by the scenario's own aim: its two clicks in Extrude fell on the arrow and on the
  taper ring. It clicks beside them now and also checks that the circle was dropped: 3 of 3 on a slowed machine.
- Headless: `headless summary: 1204 calls, 2 failed, 238 tools called, 0 missing`; `docs summary: 278 items, 0 failed`;
  `agent summary: 212 checks, 0 failed`; `rebuild summary: 6 parts, 178 checks, 1 failed`; `rebuild-mcp summary: 15
  checks, 0 failed`; `recognize summary: 71 parts, 0 failed`.
- `check_waits.py`: fixed waits 0, timer paced 0. The VR checks were not run again on this `develop`.

The fixture `theme_identity.json` got one new key, the new icon `sk_spun.svg`; nothing in it was changed.

**Three failures left on `develop`, not from this branch and not touched here:**

1. `inspect_design` calls 005 and 010: the check itself is wrong. `Fission180Tests/headless/speed_checks.py` line 59
   calls `ancestorsOfShape`, which FreeCAD 1.1.4 does not have (it has `ancestorsOfType`). From `b3fd9575c7`.
2. `rebuild`, "free form: the forged lever": with an empty body being rebuilt, Hole answers "Done" where it used to say
   the body has no solid yet. It fails every time (2 of 2) and passed at `fea390687c`. Perhaps from `a165d9c597` (steps
   work in the body that has the solid): then the hole goes into another body than the one meant. Not proven.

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
- Symmetry and Curvature work between 3D curves.
- Extrude To Object: a corner or the end of a line is followed when it moves.
- Intersection Curve also takes a plane.
- New: Spun Profile, the outline a part sweeps when it turns.
- Project to Surface shows its result before OK, and Along Vector takes a direction you click.
- Projected, included and isoparametric curves stay on the part when it changes, also in components that were moved.
- Sketches with hundreds of 3D curves are quicker to work in.
