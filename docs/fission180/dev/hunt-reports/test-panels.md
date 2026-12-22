# Hunt report: test-panels (2026-12-22)

Branch `parity/test-panels`. The panels every tab of Design shares: CONSTRUCT, INSPECT, INSERT,
UTILITIES. Checks: `Fission180Tests/headless/test_panels_hunt_check.py` (run by
`unit/test_panels_hunt_freecad.py`), each shown to fail on `origin/develop` deb9993d.

## Next

- Done: CONSTRUCT without a window (all 19 commands on 9 kinds of part, STEP-imported, in a moved
  component, at 1/100 size, saved and opened); Interference; Measure's distances; SVG curves; Canvas frame.
- Next: DXF (blocks, arcs, inches), derive, decal, mesh, STEP, catalogue parts; parameters export and
  import; scripts and add-ins; Command Search; versions; Section, Draft, Curvature, Zebra, Minimum
  Radius, Accessibility, Component Color; then the same through the window (GUI scenarios).

## Fixed

1. **Interference said "the bodies do not overlap" for two bodies in the same place, one of them a
   hair aside** (0.0001 to 0.000001 mm, as a move or a joint leaves it). OpenCASCADE's answer is now
   checked by points inside the bodies and asked again another way (`analysis._common`). Check C.
2. **Midplane between two walls of an imported part stood kilometres away** when they are out of
   parallel by a millionth (how exact STEP files are); Axis Through Two Planes made an axis there
   instead of saying that they are parallel; Plane Through Two Edges refused such edges. Check A.
3. **An angle over 360 became 360** in Plane at Angle and Tangent Plane (400 stood at 0, not at 40). Check B.
4. **Measure: a free-form face against a curve could read up to 0.6 mm too long** (about 1 pair in 60). Check D.
5. **Insert DXF / SVG: ellipses and their arcs of a mirrored file were turned wrong; a circle kept as a
   rational spline came in 27 % too long.** Check E.
6. **Insert SVG centred the picture wrongly**: a circle's control points counted as its size. Check E.
7. **Canvas and Save As DXF failed on the slanted wall of a loft or a tapered extrude.** Check F.
