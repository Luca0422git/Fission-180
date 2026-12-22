# Hunt report: test-panels (2026-12-22)

Branch `parity/test-panels`. The panels every tab of Design shares: CONSTRUCT, INSPECT, INSERT,
UTILITIES. Checks: `Fission180Tests/headless/test_panels_hunt_check.py` (run by
`unit/test_panels_hunt_freecad.py`), each shown to fail on `origin/develop` deb9993d.

## Next

- Done: CONSTRUCT without a window (all 19 commands on 9 kinds of part, STEP-imported, in a moved
  component, at 1/100 size, saved and opened); Interference; Measure's distances; SVG and DXF; Canvas
  frame; Derive; parameters export and import (built).
- Next: decal, mesh, STEP, catalogue parts; scripts and add-ins; Command Search; versions; Section,
  Draft, Curvature, Zebra, Minimum Radius, Accessibility, Component Color; then the same through the
  window from the other tabs (GUI scenarios).

## Built

**Export Parameters and Import Parameters** (Fusion has both in Change Parameters; it was missing and in
no gap list). MODIFY > Change Parameters: Export writes the user parameters to a CSV file (Name, Unit,
Expression, Value, Comments, Favorite); Import shows a file's parameters with ticks. A name the design has
already becomes a second one, Width_1, as in Fusion; "Change the one in the design" is Fission 180's own
extra (people ask for it on Autodesk's forum). Files a table program saved (semicolons, tabs, other
column order) are read; a bad line is said, the rest comes in. One Undo with the rest of the dialog. New
`parameters_file.py`. Checks: G; scenario `parameters_csv`.
Source: web searches that quote [Autodesk's help](https://help.autodesk.com/cloudhelp/ENU/Fusion-Model/files/SLD-IMPORT-EXPORT-PARAMETERS.htm)
and [its forum](https://forums.autodesk.com/t5/fusion-support-forum/how-can-i-import-parameters-from-a-csv-and-overwrite-the/m-p/13947614);
the pages themselves could not be opened from here, so the exact header words are not confirmed (the
reader takes any of them). The AI has no tool of its own for it: it sets parameters directly.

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
8. **Insert DXF: a block came in three times** (once where it belongs, twice at the origin), without its
   base point, and only once when placed in rows and columns. Check H.
9. **Insert DXF: part of an ellipse came in as the whole ellipse**, and arcs, circles, polylines and
   blocks that AutoCAD had mirrored lay on the wrong side. FreeCAD's reader (C++) does this; the file's
   text is put right just before it reads it (new `dxf_tidy.py`). Check H.
10. **Derive: a sketch or plane derived together with its component stood in the wrong place.** Check I.
    A design made before is put right by its next Update Derive.
11. **Derive: unticking (or deleting) a derived parameter that a step uses left a formula with a name that
    was gone**; the step could not be changed any more. It now keeps its value. Check I.

## Not done, not confirmed

- An SVG's hidden things (`display:none`) come in. What Fusion does with them is not confirmed.
- Combine > Intersect of two rings in one place, a hair apart, may accept an empty result
  (`boolean_guard.judge` passes it; Interference now looks further). Not changed: another helper's area.
