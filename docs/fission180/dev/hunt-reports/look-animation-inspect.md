# Hunt report: look-animation-inspect (2026-12-21)

Appearance and Physical Material, display settings, the Animation workspace, INSPECT.

## Fixed

1. **Measure said two planes (or axes) that meet far away are apart.** Two planes 100 mm apart and
   half a degree out of parallel read 91.273 mm; they meet, so it is 0. Cause: endless planes and axes
   were measured as finite sheets of about 1 m. Now worked out from their positions and directions
   (`measure._endless`). Check: `look_inspect_hunt_check` A (8 of its lines failed before).
2. **Measure gave too long a distance to a cone that runs to a point (a drill's tip).** Up to 3 % too
   long in about 1 position of 14 (two pointed cones, 200 positions: 14 wrong). Cause: OpenCASCADE's
   distToShape misses the nearest point of a cone's side and answers with its rim or tip. The cone's side
   is searched again from the nearest of a grid of points (`measure._nearer`). Check: B.
3. **Interference said "the bodies do not overlap" when a body's name holds a `|`.** The stored line was
   split at it and the row lost. Check: C.
4. **Interference's volume differed from Measure's for spline walls** (938.880 and 938.838 mm3 for the
   same solid). It now uses the same exact measuring (`mass_exact`). Check: C.
5. **Draft Analysis coloured half the walls red on a part drafted exactly the asked angle** (range
   2 .. 2 on a 2 degree draft): 1.9999999999 against 2. Check: D.
6. **Measure, Selection Filter Body or Component: a picked one clicked again was not dropped** (an edge
   or face is). Check: scenario `hunt_inspect_components` C, D.
7. **Measure forgot a measured component when a step was undone while it was open** (the AI's undo; a
   person's Ctrl+Z ends Measure). Check: `hunt_inspect_components` E.

## Found, not fixed

- Center of Mass uses OpenCASCADE's own centre for free-form bodies: about 2e-5 of the part's size off
  (0.0002 mm on a 20 mm spline block). The exact measuring takes 1-2 s for a big free-form body, and this
  runs after every recompute, so it was left.

## Not reproduced

- A hidden component still counted in "all visible bodies" of Center of Mass: hiding it with its eye
  gives the right centre (kept as a check: `hunt_inspect_components` B).

## Tests run

## Change list

- Measure: planes and axes that meet far away now show distance 0.
- Measure: distances to pointed cones (drill tips) are exact.
- Measure: click a picked body or component again to drop it.
- Interference finds overlaps of bodies whose name contains "|", and its volumes match Measure's.
- Draft Analysis: walls drafted exactly the asked angle are no longer red.
