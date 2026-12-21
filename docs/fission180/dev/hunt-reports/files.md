# Files: New, Open, Save, versions, recovery, Data Panel, Insert, Export

Branch `hunt/files`, 2026-12-21. "Full disk" was made for real: a limit on the size of the files the
program may write (`RLIMIT_FSIZE`), put on for the save or export alone; once also a tiny real disk.

## Fixed

Each was shown on the old code first (a check that failed, or the measurement given).

### A design could be lost or saved incomplete (commit 4be62c0a)

1. **Full disk while saving: the good design was replaced by a broken file, and Fission said "saved".**
   FreeCAD 1.1.4's save never looks whether everything was written, renames the cut-off file over the
   design and raises nothing. Fission then took the star away, threw the recovery copy away and kept the
   broken file as a version. Now `design_save.py` writes a stage, checks it, and only then moves it into
   place in one step. A window ("Not saved") says why, with Try Again and Save Somewhere Else.
   Check: `files_save_safe` 1, `test_design_save`.
2. **The same for recovery copies**: a cut-off one replaced the last good one. `files_save_safe` 2.
3. **A failed Save As left the design on the place that failed** (its file and name): the next Ctrl+S
   went there again. `files_save_safe` 4.
4. **Closing a design wrote over somebody else's work**, without the question Ctrl+S asks (the automatic
   version on close). `files_save_safe` 6.
5. **Closing a design opened "read-only" wrote it anyway.** `files_save_safe` 7.
6. **A recovery copy made Fission forget that somebody else had saved the file**: after the next copy
   (every 5 minutes) "Changed since you opened it" never came. `files_save_safe` 5.
7. **Save As into another folder broke every inserted design** ("not found" when opened again): FreeCAD
   goes on writing the path from the old folder. `files_slow_drive` 4.
8. **A save FreeCAD could not finish was never picked up again** once a broken copy lay over the design.
   `test_versions_core`, "stopped half way".
9. **git stopped half-way left its lock, and no design of the project got a version from then on.** A
   lock over 30 minutes old, or our own git's after its time ran out, is removed; big designs get more
   time. Version History says where versions git could not take are. `test_versions_core`, GitStore.

### Big designs on a network drive (Luca's S:) (4be62c0a, f0c71520)

10. FreeCAD writes the design to this computer first; it is then copied over in big pieces on a worker
    thread, with a window "Saving Turbine to S:\...: 23 of 61 MB" and **Stop**. The design there changes
    only when the new one has arrived whole. Its version is made from the copy here. After Stop, or when
    the drive hangs, the window comes back and the work is kept as a recovery copy. The file is no longer
    read back whole after every save and opening (only its date and size). `files_slow_drive` 1 - 3.
11. Opening a design over 8 MB says "Opening ..." in a window while FreeCAD reads. `files_slow_drive` 5.

### Exports and damaged files (f0c71520)

12. **Full disk while exporting**: STL (both), 3MF, OBJ and DXF said nothing and left a cut-off file over
    the older good one; STEP and IGES of the design destroyed the older one too. All exports (also
    drawings, flat patterns, G-code, setup sheets) are now whole or not at all. `export_whole_check` 5.
13. **An empty IGES file, or another file renamed .igs, ended the whole program** (a crash in
    OpenCASCADE). Refused in words now. `insert_damaged_check`.
14. **A damaged design opened without a word with parts missing**, and the next save or close put that
    over the file. Now it is said, Version History is one click away, and saving asks for a new name.
    112 designs in the repository: no false alarm. `files_damaged`.
15. A damaged SVG or DXF said "unclosed token: line 2, column 2"; an empty or foreign `.FCStd` said
    "Invalid project file". Plain words now. `insert_damaged_check`, `files_damaged` 4.
16. A second Fission window offered the first one's recovery copies as a crash's, ticked, with Delete
    beside them. `files_save_safe` 8.
17. A recovery copy broken off by the crash itself was offered beside the good one. `test_versions_core`.
18. Export names Windows refuses (CON, COM1), names over 255 characters, "part." -> "part..stl" (the
    earlier hunter's leads). `test_export_core`.
19. Upload of a STEP file could leave half a file in the project (now written like every copy; found by
    reading, no check of its own).

### Others

20. **A design read only for another one's link opened with parts missing, and saving it wrote nothing
    and said nothing** (4df09cc5). `files_partly_read`.
21. **After opening a long design the window stood still**: the seam lines of every step, also those
    nobody sees, were worked out at once. 210 steps: 8.2 s, now 2.6 s (4df09cc5). `seam_lines` K.
22. **Move and Rename said "moved" while a design that uses it could not be changed**: its link was
    broken without a word. Now all or nothing, and it says which design (f9399a99). Copy the same.
    `test_versions_core`, LinksFollowOrNothingMoves.

## Found, not fixed

- **Needs a full build: FreeCAD's own Additive Box / Cylinder steps double their memory with each step**
  (22 cylinders in a row in one body: 1.8 GB; 300 in ten bodies ended at 13.5 GB). Only with Refine on and only
  for steps made directly (a script, FreeCAD's PartDesign): `FeaturePrimitive::execute` does not give
  the primitive the design's string table (`Hasher`), as Extrude does. Fission's own Box and Cylinder
  tools: 40 steps, +47 MB. An AI script that uses `addObject("PartDesign::AdditiveCylinder")` meets it.
- An OBJ file that was cut off comes in with the triangles it has: the format has no end mark.
- A picture over about 60 megapixels is probably refused with "could not be read" (Qt's 256 MB limit):
  from reading the code, not tried.
- `test_ai_docs_review.test_boilerplate_does_not_fill_the_results` fails on `origin/develop` 20ace318
  too, without this branch.

## Not reproduced

- Save slow with hundreds of steps: 300 steps save in 1.9 s, all of it FreeCAD's own writing.
- Pictures inside a design lost after Save As with the original open too: kept.

## Not tried

- Windows itself: held files, S: as a mapped drive, the speed of the new network save. The network drive
  was a local folder that counts as one, its slowness held by the test. A 46 MB design was saved
  twice that way (whole, versions right); none of Luca's own.

## Tests run

GUI scenarios on the merged branch (7c52a0c5), 42 of 42 passed:

    ai_bridge: PASS (44 checks)
    book_cam_program: PASS (106 checks)
    dialog_enter: PASS (83 checks)
    drawing_export: PASS (84 checks)
    exchange2_link: PASS (42 checks)
    exchange_get_latest: PASS (65 checks)
    export_print: PASS (44 checks)
    files_open_mesh: PASS (22 checks)
    files_partly_read: PASS (9 checks)
    files_save_safe: PASS (26 checks)
    files_two_windows: PASS (16 checks)
    insert_reopen: PASS (25 checks)
    nas_offline: PASS (12 checks)
    versions_data_panel: PASS (30 checks)
    data_panel_fusion: PASS (61 checks)
    drawing_pdf_archival: PASS (42 checks)
    export_formats: PASS (54 checks)
    files_recovery_crash_copy: PASS (11 checks)
    files_slow_drive: PASS (28 checks)
    flatpattern_step_export: PASS (16 checks)
    home_screen: PASS (76 checks)
    jobs_close_hunt: PASS (17 checks)
    polish2_versions: PASS (67 checks)
    regress_save_reopen: PASS (37 checks)
    seam_lines: PASS (39 checks)
    unfinished_save: PASS (14 checks)
    versions_link: PASS (25 checks)
    versions_save: PASS (69 checks)
    book_drawings_export: PASS (83 checks)
    cloud_place: PASS (46 checks)
    delete_designs: PASS (36 checks)
    exchange2_export: PASS (89 checks)
    export_everything: PASS (27 checks)
    files_crash_recover: PASS (28 checks)
    files_damaged: PASS (14 checks)
    files_open_old_designs: PASS (30 checks)
    flatpattern_u_channel_dxf: PASS (50 checks)
    polish2_data_panel: PASS (39 checks)
    polish2_derive: PASS (55 checks)
    save_enter: PASS (88 checks)
    seam_point_picks: PASS (18 checks)
    versions_recovery: PASS (55 checks)

Again on 58419bfa (after the second merge):

    files_slow_drive: PASS (29 checks)
    files_save_safe: PASS (26 checks)
    files_partly_read: PASS (9 checks)

Unit suite before the merges (4be62c0a): `Ran 2268 tests ... OK (skipped=7)`, `Ran 2281 tests ... OK
(skipped=9)`, `Ran 2208 tests ... FAILED (failures=1)`: the `test_ai_docs_review` failure above, which
`develop` had too.

Headless on 7c52a0c5: `headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing`.

The rest of the headless suite: `docs summary: 259 items, 6 failed, 1964 calls`, `agent summary: 81
checks, 0 failed`, `rebuild summary: 6 parts, 178 checks, 0 failed`, `rebuild-mcp summary: 15 checks,
0 failed`, `recognize summary: 71 parts, 0 failed`. The same 6 documentation examples fail on the
`develop` commit merged there, without this branch (get_sketch, sketch_constraint, sketch_dimension,
set_parameter, cam_post, sketches.md line 112): their reference pages want recording again
(FISSION180_DOCS_RECORD=1, then make_ai_docs.py).

The unit suite on 7c52a0c5: `Ran 2377 tests ... OK (skipped=11)`, `Ran 2367 tests ... FAILED
(failures=2, skipped=12)`, `Ran 2211 tests ... FAILED (failures=1, skipped=1)`. The three:

- `test_insert_damaged_freecad`: this hunt's check wanted a cut-off STL refused; the mesh hunt reads its
  whole triangles on purpose and says so. The check takes that now, only when it is said.
- `test_presspull_complex_freecad`: 5.15 s for a limit of 4.5 s, with three suites running side by side.
- `test_theme_identity`: `develop`'s, fixed there by fdcfe006.

After the last merge of `develop` all three pass, run alone with the version, save, export and
Windows file tests. The whole unit suite was not run again after that merge.

## Change list

- Saving never replaces a good design with a broken one, also when the disk is full or the network
  drive goes away; a window says so when a design was not saved.
- Saving a big design to a network drive shows how far it is and can be stopped.
- Closing a design no longer writes over work somebody else saved, or over a design opened read-only.
- Save As into another folder keeps the inserted designs.
- A damaged design is said to be damaged, and is not saved over.
- Exports are written whole or not at all, also on a full disk.
- An empty or wrong IGES file no longer ends Fission 180.
- A design that is inserted in another open one opens complete.
- Long designs are ready sooner after opening.
- Moving or renaming a design never breaks the designs that use it without saying so.
- A second Fission 180 window no longer offers the first one's work as "unsaved work".

## For lessons.md

- **FreeCAD's save and its STL, 3MF, OBJ and DXF writers say nothing on a full disk.** After any writer
  of FreeCAD's, check the file (`design_save.whole`, `export.cut_off`), never the return value. A
  full disk in a test: `resource.setrlimit(RLIMIT_FSIZE)` with SIGXFSZ ignored, no root needed.
- **`doc.saveAs` sets the design's file and name before it writes**, and leaves them when it fails.
- **FreeCAD works a link's relative path out only while the design's own file exists**, and not again
  on Save As: `design_save.links_follow`.
- **`slotFinishSaveDocument` comes for every file FreeCAD writes**, recovery copies too: compare the name
  with `doc.FileName` first.
