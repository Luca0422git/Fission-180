# Parity report: the 3D sketch (gap G-63), branch parity/sketch-3d, 2026-12-22

## Next

1. Solver core `sketch3d_solve_core.py` with unit tests (in work).
2. Document side: constraints, dimensions, arcs, fillets, spline handles in `sketch3d.py`.
3. Window: typed length and angles, D, the constraint tools, labels, Fillet, arc, handles, the triad.
4. Uses: sweep, pipe, loft rail, extrude; edit afterwards. AI tool. Scenarios.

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
