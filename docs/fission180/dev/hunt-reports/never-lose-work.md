# Never lose work: everything around a person's files

Branch `parity/files`, 2026-12-22. Second list of the files round (the first: `files-parity.md`).
What the earlier hunt (`files.md`) had done was not done again; this is what it had left.

## Next

Nothing is under way. Open, for somebody else: see "Not done, not confirmed".

## Built

- **Find Design** (`find_design.py`, `find_design_ui.py`): a design that uses others (inserted or
  derived) whose file was moved or renamed outside Fission 180. Opening it shows "Designs not found"
  when the file can be found: by its name in the places of this computer, or by its bytes when it has
  another name. The very file is picked; with two of the name the person says which. Connect is one
  Undo step a design; a file that is another design is refused with the reason and nothing changes. Also:
  UTILITIES > Find Design, search, right-click on the component and on the Derive, and the AI tool
  `find_design` (`list_designs` says what is missing). Autodesk's Fusion moves files in its own
  cloud and has no such case; that a missing file is asked for is what Inventor does (from memory, not looked up).
- **3MF with colours** (`mesh_files_core.write_3mf`): each body's colour, a face's own, and how
  see-through, as the base materials of the 3MF core; names and unit as before. No look given to any
  body: no colours in the file. Whether Fusion writes face colours to 3MF is not confirmed.

## Fixed

Each check was seen to fail on the code before, unless it says otherwise.

### Work that could be lost, or older than the person thinks

1. **A recovery copy older than the design was offered ticked, and saving it went over the newer design
   without a question** (a crash right after a save; another computer's save since). Now the row says
   when the design was saved again, it is not ticked, and saving it asks. `lose_recover_versions` 1.
2. **Killed in the middle of a save, the newest work was not offered**: the design was written whole, but
   not in its place yet, and nobody looked there (on a network drive that is a minute, not a moment). It
   is offered as unsaved work now. `lose_kill_moments` stage_whole, between_names, network_half.
3. **Killed between a save and its version, that state was in no version**, and the next save went over
   it. Whatever is on the disk and in no version becomes one before it is written over: also a design
   another program saved, and before Save As Latest. `lose_kill_moments` saved_no_version, version_half,
   version_no_index; `lose_recover_versions` 4 and `test_versions_core` WorkOnTheDiskIsKept.
4. **Version 1 of "Bracket" in one folder was shown for version 1 of the "Bracket" in another**, when both
   were opened; the same for "Open theirs". `lose_recover_versions` 3.
5. **A recovered design did not find the designs it inserts** (looked for beside the recovery copies).
   `lose_kill_moments` linked_open.
6. A recovery copy put off because a command was running came only with the next turn, 5 minutes later:
   now after 10 seconds. One that cannot be written (disk full) is said, once. (No check of their own.)
7. What a killed save left beside the design (a hidden folder with a whole copy) stayed for ever.
8. After a power cut a file could have its name and nothing in it: files are put on the disk itself
   (fsync) before they get their name. (By reading; a power cut was not tried.)

### Folders and links

9. **Renaming a folder (Data Panel, Save window) broke every design outside that uses one in it, and
   with git ended the versions of all designs in it**; with one of them open, the next save made the
   old folder again. Now links and versions follow, all or nothing. (The fault: by reading.)
   `lose_find_design` 1, 2; `test_versions_core` MoveTreeTests.
10. Moving a folder did it design by design and could stop half-way; it reads each design once now.
11. **Move and Rename in a Dropbox or NAS place told only the designs of the project folder**: those of
    the same place kept the old path. (By reading.)
12. Delete named only the open designs that use a design; now the closed ones too. `lose_find_design` 5.

### Designs from older releases

13. **A Corner Closure from before 0.1.0-beta.4.5.1 turned red once computed again** (since then the
    flange before it has its relief in the folded part, and the edges got other names).
    `test_old_closure_freecad`.

### For the printer

14. A 3MF's numbers had 6 digits: 0.005 mm off at 1.2 m from the origin. Now exact. `test_print_files_freecad`.

## Closed already (tried, right as it was)

- Killed with a dialog open, in a sketch, in a recompute, while a recovery copy is written, while FreeCAD
  writes the design: the design is whole and the work of the last recovery copy is offered.
- 3000 designs (1200 in one folder): listed in 1.3 s, searched at once, a folder that 177 designs use
  renamed in 1.2 s (`lose_many_designs`).
- STL, OBJ and 3MF at three refinements, two units, one file and one a body: watertight, right volume, right
  place, right names, read with readers written for the test. The slicer gets the file.
- Disk full, read-only folder, two windows, a file changed by a sync app: `files_save_safe`,
  `files_two_windows`, `files_slow_drive`, `cloud_place` cover them and pass.

## Designs of the older releases

The golden models of the release tags were built and saved with each release's own modules (in today's
FreeCAD 1.1.4), then opened with today's: volumes, faces and red steps compared as opened, after computing
everything again, and after save and reopen.

All 40 releases from 0.1.0-beta to 0.1.0-beta.4.5.2 (the VR previews left out): 6797 designs. Every
model for 0.1.0-beta, 3.2.1, 3.3, 4.2.0 and 4.5.2, about every sixth for the others. All open whole, look as they
were saved, and are the same after save and reopen. (The old modules need their tag: this is no test
that stays; the closure of 13 and `files_open_old_designs` are.)

What differs, only once a step is computed again:
- Sheet metal with a 2-bend corner relief: a little less material. Meant, and in the changelog of
  0.1.0-beta.4.5.1 (the relief is cut into the folded part, as in Fusion).
- `sf_scale_non_uniform_keeps_faces`: the same solid with faces in one plane joined.
- Threads saved by 0.1.0-beta.4.5.1 (the newest release for one day): 0.02 mm3 and fewer faces.

## Not done, not confirmed

- **A Chamfer on the end of a modelled thread saved by 0.1.0-beta.4.5.1 loses its edges when the thread is
  computed again** ("Select the edges to chamfer"): pick them again. That release only.
- **Save Copy As** on a component (gap G-91) belongs to the helper who has the browser's commands; it is
  not there yet. FreeCAD's own Save a Copy is not in Fission 180's menus.
- Links between designs in two places are followed when the other place is on this computer, not on a
  network drive.
- Copying a folder: the copies use the originals' parts, not each other's. Fusion's way is not confirmed.
- `jobs_close_hunt` failed once in a busy run and passed the second time: a stopped simulation's folder stayed
  in the temporary files. `simulation.py` removes it once (`shutil.rmtree`, errors ignored) while the solver may still
  be writing. A lead for the simulation's helper; not changed here.
- Windows, a real power cut, a real network drive and a real slicer were not tried here.

## Tests run

GUI scenarios (the last run of each):

    cloud_place: PASS (46 checks)
    data_panel_fusion: PASS (61 checks)
    delete_designs: PASS (36 checks)
    exchange2_export: PASS (89 checks)
    exchange2_link: PASS (42 checks)
    files_crash_recover: PASS (28 checks)
    files_damaged: PASS (14 checks)
    files_open_old_designs: PASS (30 checks)
    files_partly_read: PASS (9 checks)
    files_recovery_crash_copy: PASS (11 checks)
    files_references_close: PASS (24 checks)
    files_save_safe: PASS (26 checks)
    files_slow_drive: PASS (29 checks)
    files_two_windows: PASS (16 checks)
    home_screen: PASS (76 checks)
    jobs_close_hunt: PASS (17 checks)
    lose_find_design: PASS (30 checks)
    lose_many_designs: PASS (14 checks)
    lose_print_colours: PASS (14 checks)
    lose_recover_versions: PASS (23 checks)
    misc_derive: PASS (77 checks)
    nas_offline: PASS (12 checks)
    polish2_data_panel: PASS (39 checks)
    polish2_derive: PASS (55 checks)
    polish2_versions: PASS (67 checks)
    regress_save_reopen: PASS (37 checks)
    save_enter: PASS (88 checks)
    send_to_slicer: PASS (107 checks)
    tips_solid_hover: PASS (44 checks)
    unfinished_save: PASS (14 checks)
    versions_data_panel: PASS (30 checks)
    versions_link: PASS (25 checks)
    versions_recovery: PASS (55 checks)
    versions_recovery_unchanged: PASS (8 checks)
    versions_save: PASS (69 checks)
    lose_kill_moments: PASS (121 checks)
    exchange_get_latest: PASS (65 checks)
    export_everything: PASS (27 checks)
    export_formats: PASS (54 checks)
    export_print: PASS (44 checks)
    export_report: PASS (62 checks)
    insert_reopen: PASS (25 checks)
    mesh_print: PASS (34 checks)

`jobs_close_hunt` failed once, then passed (above). `lose_kill_moments` on the code before this branch's
second list: FAIL, 14 checks.

Unit suite, in three parts side by side: `Ran 2252 tests ... OK (skipped=12)`, `Ran 2335 tests ... FAILED
(failures=4)`, `Ran 2505 tests ... FAILED (failures=13, errors=1, skipped=12)`. Of these:
- two were this branch's (a colour word in a comment, ">" in a 3MF's names): fixed, run again: `Ran 6 tests ... OK`;
- those of the hardware stack, the old SciForge designs and the sketch corners came from how the parts
  were started (without the settings of run_tests.sh); with them: `Ran 4 tests ... OK`, `Ran 96 tests ... OK (skipped=1)`;
- the AI documents and the parity checklist are generated and not committed, as asked; once made:
  `Ran 59 tests ... OK`. **There is a new tool: run `tools/fission180/parity.py`, then `make_ai_docs.py`;**
- `test_big_part_speed_freecad` was too slow with the machine busy (28.3 s, 25 allowed); alone: `Ran 2 tests ... OK`.
The whole suite was not run again after these fixes.

Golden models: `{'pass': 720, 'xfail': 2}`. Headless: `1106 calls, 0 failed, 225 tools called, 0 missing`,
`docs summary: 260 items, 0 failed`, `agent summary: 81 checks, 0 failed`, `rebuild summary: 6 parts, 178 checks, 0
failed`, `recognize summary: 71 parts, 0 failed`. `check_waits`: 0 fixed waits.

### Once more after merging develop (f314a62a)

GUI scenarios: 46 on the merged code, all of the area and develop's `configurations_insert`, `configurations_out`,
`external_edit_in_place`, `external_in_place_inside`: all PASS. (`export_formats` failed its first try on files an
earlier run had left in the same output folder.)

Whole unit suite in two parts, with the settings of run_tests.sh: `Ran 3745 tests ... FAILED (failures=4,
skipped=11)`, `Ran 3772 tests ... FAILED (failures=6, errors=1, skipped=14)`:
- **Insert SAT was broken on develop** (its importer wants a fourth value for each piece, the SAT reader gave
  three): fixed here, `test_exchange_formats_freecad` OK. Release 4.5.3 has no SAT import.
- **Two fail on develop f314a62a without this branch, not looked into:** `test_left_geometry_freecad` (corner
  reliefs, "bends lofted": 2) and `test_advice_readings_freecad` (32 checks ran, the test wants 26).
- the generated AI documents and the parity checklist: `OK` once made.

Golden models on the merged code: `{'pass': 726, 'xfail': 2}`.

## Change list

- When Fission 180 goes down in the middle of a save, the design as it was being saved is offered again.
- An older recovery copy says so, is not ticked, and never goes over a newer design without a question.
- What is on the disk and in no version yet becomes a version before it is written over.
- Designs of the same name in two folders: Version History opens the right one's versions.
- A recovered design finds the designs it inserts.
- Fission 180 says when it cannot keep a recovery copy of your work.
- Renaming or moving a folder: the designs that use its designs follow, and all versions stay.
- Move and Rename also look after the designs of a Dropbox or NAS place.
- Delete names every design that uses the one you delete, also when it is closed.
- New: Find Design. A part whose file you moved in the file manager is found and connected again.
- 3D Print and Export: a 3MF carries the colours of your bodies and faces, and exact numbers.
- A Corner Closure in an older sheet metal design no longer turns red.
