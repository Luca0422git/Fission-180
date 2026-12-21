# Hunt report: sketch profiles (detection and picking), 2026-12-21

Status: **WIP, handed over.** The code changes below are committed but **no test suite has run
on them yet**, and no check was written that fails first and then passes. The next session
should write that check (see "Next steps"), run it before and after these changes, then run the
nearby suites.

## How the areas work (for the next session)
- `fission180/sketch_regions.py` `regions()`: Fission 180's own area finder (a big sheet cut by
  every curve with OpenCASCADE's generalFuse; pieces not touching the sheet's border are areas).
  The sketch shading and picking use it.
- Extrude, Revolve and the others use FreeCAD's `InternalFaceN` (the sketch's InternalShape).
  `fission180/sketch_area_fill.py` runs after each sketch compute and adds the areas FreeCAD
  left out, so the shading and the extrude agree.

## Bugs found (probe: plain sketches, headless FreeCAD 1.1.4)
1. **A gap a hair wide gives no area.** Draw a rectangle whose last line ends 0.00001 mm (or
   0.005 mm) short of the first corner: no shading, nothing to extrude. The same happens with an
   arc that is almost a full circle, and with a line that stops a hair short of another line
   (a T). The brief asks for Fusion's behaviour: what looks closed is closed.
   *Change (WIP):* `sketch_regions.bridges()` adds short closing lines between a free curve end
   and the nearest other free end, or the middle of a curve. Limits: 0.1 % of the sketch's
   size (at least 0.0001 mm, at most 0.05 mm), and less than 5 % of the length of the curves it
   joins. Can be turned off with `regions(..., close_gaps=False)`.
2. **A circle touching another from inside gives the wrong area.** A circle of r 5 and one of
   r 3 touching it inside: FreeCAD's areas are the small disc and the *whole* big disc (78.5
   mm2, lying over the small one), not the crescent (50.3 mm2). Clicking the crescent and
   extruding makes the full disc.
3. **Two circles touching from outside give each area twice.** FreeCAD makes 4 areas
   (each disc twice); the shading shows 2.
   *Change for 2 and 3 (WIP):* `sketch_area_fill.corrected_areas()` mends FreeCAD's list: an
   area that is right keeps its number; a wrong one that is exactly made of Fission 180's areas
   is replaced in its place (the crescent), or dropped when it is a copy; areas FreeCAD left out
   come after. An area of FreeCAD's that is not made of Fission 180's areas is kept as it is
   (doubt). `complete()` uses it; `missing_areas()` was removed (it had no other user).
4. **A spline that crosses itself.** OpenCASCADE does not cut a curve where it crosses itself,
   so the shading of a figure-eight spline found one bogus sliver (3.2 mm2) instead of the two
   lobes, and the fill added that sliver to the extrude areas.
   *Change (WIP):* `sketch_regions.split_self_crossing()` cuts spline, Bezier and offset curves
   into 8 pieces before the split. Side effect: areas made by Fission 180 from a spline have
   8 edges instead of 1 (FreeCAD's own right areas are kept, so this only shows on areas FreeCAD
   could not make).

Probe results after the changes: rectangle, both gaps, the short T, bowtie, overlapping and
touching circles, nested loops, doubled lines, construction lines, squares touching at a corner,
a square inside a square, ellipse, ellipse cut by a line, a closed spline, the figure-eight
spline, the almost-closed arc, a slot and a lone point: the shading and FreeCAD's areas agree
(same count, same areas).

Seen and not changed: a square of 0.0001 mm sides makes no area (areas under 1e-7 mm2 are
ignored). That is probably fine.

## Not looked at yet
Text, projected geometry, very large sketches (more than 400 curves are skipped by the fill),
picking by click (inside, on a boundary, through an island), the area highlight, Show Profile,
and GUI scenarios.

## Next steps
1. A headless check (`Fission180Tests/headless/`, plus a `unit/test_*_freecad.py` runner, like
   `extrude_whole_sketches_check.py`) over the cases above. Each case should compare the shading
   areas, the InternalFace areas, and the volume of a Pad of the area picked by a point. Run it
   on origin/develop first (it must fail for bugs 1 to 4), then on this branch.
2. Run `--only unit`, `--only golden` and `--only headless`, plus the scenarios `sketch_areas*`,
   `sketch_projected_profiles`, `sketch_line_through_circle`, `extrude_presspull_regions` and
   `book_extrude_areas`. Also run `sketch_area_id_check`: mending areas in place changes
   InternalFace numbers, and that module should follow them.
3. Check speed: `bridges()` runs on every redraw of the shading.

## Tests run
None on the changes yet (only the ad-hoc probe scripts).

## CHANGELOG lines (when finished)
- A sketch outline whose ends miss each other by a hair now counts as closed: it is shaded and
  can be extruded.
- A circle touching another circle (inside or outside) now makes the right areas: the crescent
  extrudes as a crescent, and no area appears twice.
- A spline that crosses itself now makes its real areas instead of a stray sliver.
