# Second check of Code, and the volumes shown

Branch `track/g-check` (this session may push to no other), 2026-12-23, on top of `track/all`.

## 1. The volume shown for round bodies that cut into each other

**What was wrong.** Two rings that cut into each other showed 0.14 % too much, and it took 1 to 11 seconds. The part itself was right. Two causes:

- FreeCAD's own measuring looks at a fixed number of places on each face. On a curved face with a free cut line it is up to 0.3 % off here (2 % for
  a thin lens between a ball and a ring), and the area of a single face up to 4 %.
- The exact way (`volume_exact.py`, from track B) threw its right answer away: where a cut leaves a face on one side only of the line where a ring or
  a cylinder closes on itself, it took the face for both sides, saw that the solid did not close, and left it to the slow way.

**Now.** One place is changed: `volume_exact.py`. Rings, balls, cones and cylinders are measured by a formula of their own.

| Tried | Result |
|---|---|
| 43 random pairs of ball, ring, cone, cylinder: what both share plus the rest against the textbook volume | the same to a billionth; every solid read the quick way |
| 309 random pairs, also swept and lofted, joined, cut, shared, some rounded or shelled, against slices added up and very fine meshes | within 0.01 % for sound solids, as far as those two can tell |
| Time | 0.06 s on average, 1 s at most (it was up to 11 s); a plain body as before |
| Area of one face (Measure, Properties) | the faces of a solid now add up to its own area |

**Not covered:** a solid the geometry kernel itself built wrong (a swept body shelled so that it folds into itself) has no right volume, and 2 of 296
such odd shells still take the slow way (5 to 10 s). Very small rounded pieces whose edges the kernel left open by some thousandths of a mm are only
as sure as those edges.

Three answers of the AI connector showed FreeCAD's plain number (diff of a step, flat pattern, Derive): the exact one now.
