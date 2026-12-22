# Hunt report: test-panels (2026-12-22)

Branch `parity/test-panels`. The panels every tab of Design shares: CONSTRUCT, INSPECT, INSERT,
UTILITIES. Checks: `Fission180Tests/headless/test_panels_hunt_check.py` (run by
`unit/test_panels_hunt_freecad.py`), each shown to fail on `origin/develop` deb9993d.

## Next

Both rounds are done. Left for others: see "Not done" here and in `dialog-depth.md`.

## Second round (2026-12-22, from 08:00 UTC)

**Fixed in the product**

1. **Hardware on a plain 11 mm hole chose M6** (whose head's counterbore is 11 mm), now M10. The hole's
   counterbore only counts when there is one (`hardware_core.size_for_place`).
2. **A size changed right after a suppression in the same action was in no undo step** (in `develop` too):
   `timeline_ops.suppress` ended the step it was part of. In Configurations: after some Undos the table, the
   sizes and the part did not belong together.
3. **Configurations: -5 typed for a sketch's width turned the sketch to its other side, and it stayed there in
   every other row** (the holes missed the plate). Refused in the cell now, like a quantity of 0, -2 or 2.5.
4. **A design could be inserted into itself**, or into one it is built with: refused, with the reason.
5. **Configurations: a suppressed component with a copy** was reported as "a step that fails". It does not.
6. A drawing dialog ended (and the program crashed) when a configuration was chosen in it: found here too; the
   author's own fix is the one kept.

**Fixed in the tests**

- `dialog_input.choose` clicked a drop-down with the mouse pointer left elsewhere. FreeCAD's overlay panel asks
  where the pointer is, not where the click is, and gave the click to the 3D view. It hit three hardware
  scenarios as soon as the new CONFIGURE panel moved the INSERT menu to the right. A person's pointer is on
  the list, so the product is fine.

**Tried and right**

- Killed 92 times in the middle of a save: no damaged design. Killed with a sketch open and half drawn: it
  comes back with its lines (now part of `files_crash_recover`).
- Configurations: rows with impossible values, switches undone and redone, a parameter or step with a column
  renamed or deleted, a sketch's sizes after its constraints were renumbered, patterns, joints that keep their
  angle, components and copies, inserted twice, exported as `CON`, `a/b:c*?` and 300 letters, a 1000 px
  window (new scenario `configurations_careless`, 46).
- Isocurve, Environmental Map, Version History and Recover through the window: their scenarios pass.

**Tests run (second round)**

On this branch with `origin/develop` deb9993d and `origin/parity/configurations` 2e226157 merged in (the
Configurations branch has moved on since, with simulation and animation work: not merged here).

```
unit, whole suite with run_tests.sh's set-up, before that merge: Ran 7044 tests in 2013.501s  OK (skipped=24)
unit, after it, in four parts:  Ran 1164 (failures=5, errors=1)  Ran 2090 OK  Ran 2310 (failures=1)  Ran 1524 OK
golden summary: {'pass': 720, 'xfail': 2}
headless summary: 1114 calls, 0 failed, 227 tools called, 0 missing
docs summary: 263 items, 0 failed, 1999 calls
agent summary: 81 checks, 0 failed
rebuild summary: 6 parts, 178 checks, 0 failed;  rebuild-mcp summary: 15 checks, 0 failed
configurations check done 255;  draft angle mode check done 64;  draft point check done 109
38 window scenarios: 35 PASS at once; the three hardware ones failed (the test helper above), PASS after it
  was corrected: book_hardware_countersunk (72), hardware_insert (84), hardware_stack (76)
check_waits: timer paced scenarios 0
```

**The 7 failures are generated files that are out of date** (this branch may not commit them): six in
`test_ai_docs_contract` (three new Configurations tools have no page yet) and one in `test_parity`. Whoever
merges runs `python3 tools/fission180/parity.py` and the AI docs generator.

The hardware size choice (Fixed 1) is checked by its unit tests, not with a click on an 11 mm hole in the window.

**Change list (second round)**

- Hardware: a screw put on a plain hole gets the size that fits the hole.
- Undo: a step switched off together with another change is one undo step.
- Configurations: values that can never work are refused where they are typed; a design cannot be put into itself.
- Draft: Angle Mode (see `dialog-depth.md`).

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
