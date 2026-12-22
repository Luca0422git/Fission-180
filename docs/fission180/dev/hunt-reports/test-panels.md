# Hunt report: test-panels (2026-12-22)

Branch `parity/test-panels`. The panels every tab of Design shares: CONSTRUCT, INSPECT, INSERT,
UTILITIES. Checks: `Fission180Tests/headless/test_panels_hunt_check.py` (run by
`unit/test_panels_hunt_freecad.py`), each shown to fail on `origin/develop` deb9993d.

## Next

Second round (list from the parent session, 2026-12-22 08:00 UTC). In this order:

1. Open items of round one: Version History and Recover through the window, also after a real crash (killed
   in the middle of an edit and of a save); catalogue parts in odd hole sizes; Isocurve and Environmental Map
   through the window; the whole unit suite once with `run_tests.sh`'s set-up. (begun)
2. A stranger's test of Configurations: `origin/parity/configurations` merged in, tried as a careless beginner.
3. New area, own report `dialog-depth.md`: SOLID > CREATE and MODIFY, dialog by dialog, against what Fusion
   documents. Loft, sweep, surface, fillet, hole, press pull and move: note differences only.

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

12. **A Tangent Plane (or an axis square to a round face) swung round when the round part moved**: a boss
    moved 8 mm turned its plane by 53 degrees. It keeps the side it was made on now, as in Fusion. Check K.
    A design made before gets this from its first rebuild on: a move made in that same rebuild still swings.
13. **Curvature Map and Minimum Radius: a dot of the wrong colour at the poles of every ball.** Check J.
14. **A script could not use a second file beside it; an add-in stopped, changed and run again went on with
    its old helper file; two add-ins with a `utils.py` each shared one.** `scripts_core.own_files_first`,
    `unit/test_scripts_own_files.py`.

## Tried and right

- CONSTRUCT: every command on a STEP-imported cylinder, half cylinder, cone, pointed cone, ball, ring, box,
  wedge and a loft from a square to a circle, at the root and in a moved component, at full and 1/100
  size, saved and opened; a sketch and an extrude on them; 16 of them on a part whose sizes change.
- Measure: 13 kinds of thing against each other (91 pairs, 25 places each) against a search of its own; by hand:
  shafts, balls, rings, circles inside each other, 0.01 mm and 100 m parts, endless planes far away.
- Interference, Center of Mass, Measure, Section, a plane and Draft's pull on a copy of a component.
- Draft, Curvature, Minimum Radius with sharp corners, Accessibility, Isocurves, Combs on plain, turned,
  mirrored, spline and tiny parts.
- OBJ and STL in the spellings other programs write; STL, 3MF, OBJ out and in again in mm, inch and metre;
  STEP and IGES out and in again with a component in a component; decals on every kind of face.
- CONSTRUCT and INSPECT opened from SURFACE, SHEET METAL, PLASTIC and MESH (scenario `panels_every_tab`).

## Not done, not confirmed

- An SVG's hidden things (`display:none`) come in. What Fusion does with them is not confirmed.
- The MESH tab has no INSERT panel. I could not confirm whether Fusion's has one (its help pages do not open
  from here), so it was left.
- Measure takes no mesh bodies. Autodesk's forum says that Fusion's hardly does either; left.
- Combine > Intersect of two rings in one place, a hair apart, may accept an empty result
  (`boolean_guard.judge` passes it; Interference now looks further). Not changed: another helper's area.

## Tests run

- `[Fission 180] golden summary: {'pass': 720, 'xfail': 2}`
- `run_tests.sh --only headless`:

      [Fission 180] headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing
      [Fission 180] docs summary: 259 items, 0 failed, 1971 calls
      [Fission 180] agent summary: 81 checks, 0 failed
      [Fission 180] rebuild summary: 6 parts, 178 checks, 0 failed
      [Fission 180] rebuild-mcp summary: 15 checks, 0 failed

- GUI scenarios, 37 different ones, each `PASS`: the new `parameters_csv` (20 checks) and
  `panels_every_tab` (55); canvas, SVG, DXF, mesh, STEP, reopen, decal and derive; Measure, Interference,
  Section, Draft and Curvature; `inspect_construct*` and three `construction_*`;
  `book_params_dialog`, `book_params_units`, `follow_parameters`, `misc_scripts`, `search_workspaces`,
  `hunt_undo`, `hunt_inspect_components`, `hunt_section_components`, `exchange2_export`. The first 13 of them
  ran before fixes 12 to 14; `inspect_construct_planes` ran again after them.
- The whole unit suite, in three parts side by side, started with `python3 -m unittest`: 7044 tests, 7
  failures (`test_legacy_freecad`, `test_sketch_chamfer_d_freecad`, `test_sketch_arc_fillet_freecad`,
  `test_sketch_fillet_tab_freecad`). They came from how I started it: without the add-on link and
  FISSION180_AI_NAMES=off that `run_tests.sh` sets. With both, those four files: `Ran 9 tests`, `OK`; this
  area's own: `Ran 14 tests`, `OK`. The whole suite was not run again through `run_tests.sh`, and fix 12
  went in while it ran: worth one run after the merge.
- `check_waits: fixed waits 0 (allowed 0)`.
- Not run: `--stress`, `--only sim`, `--only recognize`, `xr_check.sh`.

## Change list

- Change Parameters has Export and Import: user parameters go to a CSV file and come from one.
- Interference finds the overlap of two bodies that lie almost exactly on each other.
- Insert DXF: blocks come in once and in the right place, also in rows and columns; parts of ellipses stay
  parts; mirrored arcs, circles, polylines, ellipses and blocks are on the right side.
- Insert SVG puts the middle of the picture on the middle of the sketch.
- A midplane between two walls of an imported part stands between them.
- Tangent planes keep their side when the round part they touch is moved.
- Plane at Angle and Tangent Plane understand angles over 360 degrees.
- Canvas and Save As DXF work on slanted walls.
- Derive: sketches and planes stand in the right place in their component; unticking a parameter that is in
  use no longer breaks the part.
- Measure is exact between free-form faces and curves.
- Scripts and add-ins can be made of several files.
