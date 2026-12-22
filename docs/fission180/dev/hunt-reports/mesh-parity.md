# Mesh parity (2026-12-22), branch `parity/mesh-tools`

## Next

Second list (2026-12-22, from the parent):

- [x] 1. Every progress window: Esc / Cancel stops cleanly, one shared way: done, see "Second list" at the end.
- [x] 2. From a scan to a real part: done, own report `scan-to-part.md`.
- [x] 3. Big meshes everywhere but in drawing them: done, see "Second list" at the end.

First list: done, below.

Nothing half done. If someone goes on:

1. For the parent, after merging: `python3 tools/fission180/make_ai_docs.py` (3 pages) and `python3 tools/fission180/parity.py`
   (generated files, left out as the brief asks). Without them `test_ai_docs_contract` (2) and `test_parity` (1) fail; with them
   they pass (tried, then put back).
2. Repair > Wrap leaves 4 holes on the dirty mesh; Reduce and Remesh of a face group of millions of faces could be quicker.

## Built

| What | How to try it | The check | Gap |
|---|---|---|---|
| **Remesh and Reduce on picked face groups.** Only the clicked groups change; the faces outside keep their shape (a Uniform Remesh with faces smaller than the edges round the groups cuts the faces outside along those edges, so everything still fits), a closed body stays closed, the face groups are kept, the picked groups are lit. Proportion and Face Count count the picked groups' faces | Generate Face Groups on a mesh body, MESH > MODIFY > Reduce or Remesh, click a group | `test_mesh_region_core` (numbers by hand: a flat side of 200 triangles with 40 corners on its rim comes down to 38), `mesh_parity_check` "groups", scenario `mesh_region_groups` | G-59 |
| **Display Mesh Face Groups**: the colours off and on, kept for the next start | Shift+F, or INSPECT > Display Mesh Face Groups | `mesh_region_groups` | G-59 |
| **The DIRECT MESH EDITING tab** while Direct Edit is open, with Finish Direct Editing; the tab from before comes back | MESH > MODIFY > Direct Edit | scenario `mesh_direct_tab` | G-58 |
| **Fusion's triad in Direct Edit's Move**: three arrows, three turn handles, X / Y / Z Distance and Angle. The one arrow along the faces' normal is still there (Move Type Normal) | Direct Edit, pick faces, Move | `mesh_direct_tab` (5425.83 mm3 worked out by hand), `test_mesh_edit_core` | G-58 |
| **Curvature Map on mesh bodies** | INSPECT > Curvature Map Analysis, click a mesh body | `test_mesh_curvature_core` (ball, tube, saddle), scenario `mesh_curvature_map` | G-34 |
| **A long step says what it does and can be stopped**: "Remesh: 1,000,000 faces..." with a bar, Cancel and Esc | any MESH step on a big mesh | scenario `mesh_big_steps` | |
| AI connector: `mesh_modify` remesh and reduce take `groups` / `faces`; direct_edit's move takes `angle`; `analysis` curvature_map measures mesh bodies | | headless `mesh_tools` | |

## Fixed

| What went wrong | Cause | Check |
|---|---|---|
| **Esc in a mesh step's progress window** brought FreeCAD's question "Aborting" up instead of stopping it | FreeCAD's own progress bar takes every key while a design is worked out. The mesh windows are asked first now (`mesh_progress.Stops`), Convert Mesh's too | `mesh_big_steps`: a real Esc and a real click on Cancel |
| **Repair > Rebuild (and Make Closed Mesh) of a torn scan was not closed** (2 to 6 holes left) | cells touching along edges in many ways round one place | `test_mesh_core` `test_rebuild_of_a_torn_scan_is_closed` (fails without it) |
| Direct Edit's buttons Invert and Clear were cut off at the panel's right edge | three in a row were wider than the panel | `mesh_direct_tab` |

## Closed already

- Wrong units: Insert Mesh asks about very small and very big meshes since the last hunt (`mesh_careless`).

## Speed and memory

A ring with waves in it; "dirty": 30 holes, turned and doubled faces, a second shell through the first.
Seconds here (4 cores, two runs side by side). "Before" is this branch's start.

| 1 million triangles | before: s | MB at most | now: s | MB at most | 4 million: s |
|---|---|---|---|---|---|
| Repair, Close Holes (dirty) | 21.1 | 888 | 6.2 | 622 |  |
| Repair, Stitch and Remove (dirty) | 31.9 | 1172 | 14.2 | 756 | 59 |
| Repair, Wrap (dirty) | 51.7 | 1503 | 24.9 | 1007 | 139 |
| Repair, Rebuild (dirty) | 15.4 | 992 | 17.4 | 923 | 61 (now closed) |
| Remesh Adaptive | 23.4 | 3988 | 10.5 | 1012 | 37 |
| Remesh Uniform | 26.7 | 4030 | 18.6 | 1540 | 58 |
| Reduce, Tolerance | 5.5 | 1317 | 4.9 | 908 | 24 |
| Reduce to 50 % | 2.9 | 411 | 2.4 | 407 | 11 |
| Reduce to 5 %, Uniform | 11.1 | 765 | 9.8 | 771 | 45 |
| Smooth | 11.3 | 1074 | 6.0 | 762 | 31 |
| Scale Mesh | 0.1 | 313 | same |  | 0.7 |
| Shell | 15.6 | 1156 | 7.0 | 813 | 49 |
| Reverse Normal | 0.1 | 313 | same |  |  |
| Separate (dirty) | 1.1 | 334 | 0.9 | 334 | 4 |
| Plane Cut, Trim | 10.5 | 881 | 5.7 | 604 | 26 |
| Plane Cut, Split Body | 16.4 | 843 | 8.1 | 604 |  |
| Generate Face Groups, Fast | 11.1 | 1151 | 1.6 | 535 | 8 |
| Generate Face Groups, Accurate | 68.5 | 2136 | 31.7 | 1899 | not run |
| Erase and Fill | 17.3 | 1214 | 3.0 | 749 | 18 |
| Delete Faces | 8.7 | 1013 | 1.1 | 600 | 6 |
| Direct Edit, one move | 7.6 | 1018 | 3.3 | 893 | 15 |
| Create Face Group | 5.0 | 822 | 2.6 | 730 | 14 |
| Combine, Merge | 5.9 | 1051 | 3.4 | 998 | not run |
| Combine, Join (100,000 faces each) | 13.1 | 675 | 13.4 | 691 | not run |
| Reduce to 50 %, half the body picked | 19.7 | 851 | 8.0 | 838 | not run |
| Reduce, Tolerance, half picked | 79.1 | 1037 | 17.3 | 797 | 127 |
| Remesh, half picked | 72.6 | 921 | 24.4 | 753 | 107 |

The 4 million runs were made while the work went on, some before the last speed-ups (memory at most 7 GB, in Reduce, before its
need was cut by a third to a half at 1 million; nothing crashed). "Half picked" is new: its "before" is my first version.
Two test runs at a time share the machine, so read the numbers to about 20 %.

The three slowest at the start (Generate Face Groups Accurate, Repair Wrap, Repair Stitch and Remove) take less
than half the time. What did it: big meshes go to and from FreeCAD through its own file format in one piece (the
same bytes, checked) instead of as millions of Python objects; numpy where a loop went over every face, with the same
answers down to the face groups' numbers (tests compare both ways).
Undo is one step and quick at any size (0.2 s at 400,000 faces). Files with 1 million faces: STL 0.7 s, OBJ 5 s,
3MF 7 s to read.

## Not done, not confirmed

- **"Convert Face Groups" (G-59) is not built: no sign that Fusion has it.** Autodesk's help, API pages, blog and forum name
  Create, Generate and Combine Face Groups only (help.autodesk.com cannot be reached from here: read through search
  excerpts). The gap list itself says "not sure". Luca can look in Fusion: MESH > MODIFY.
- G-34: Accessibility and Minimum Radius do not take mesh bodies in Fusion either (its API pages say so). Draft and
  Environmental Map: not stated anywhere I could read, so they still refuse.
- The panels of the DIRECT MESH EDITING tab are my guess (Autodesk names the tab, Create Face Group, Erase And Fill and Finish).
- While FreeCAD's own C++ works (up to about 10 s at 4 million faces) the window stands still; Esc counts when that part ends.
  may meet FreeCAD's question too. Not tried.
- Drawing big meshes: another helper's; not touched.
- Repair > Wrap leaves 4 holes on the dirty mesh of 1 million (it says "try Rebuild", which closes it); not looked into.
- Generate Face Groups Accurate and Combine were not run at 4 million.
- Reduce of one face group that is two million faces: about two minutes (with its bar).
- Separate of a very dirty mesh makes a body of every loose bit (402 here), as asked; Repair first.

## Tests run

- Unit tests, all: `Ran 7064 tests in 3118.592s`, `FAILED (failures=6, skipped=24)`. Three are the generated files above. Three were
  mine and are fixed since: the AI catalogue and the search's tab list did not know the new entries, and the Rebuild fix had
  changed Reduce Uniform of a hollow ball. Their modules (`test_ai_catalog`, `test_search_core`, `test_mesh_hunt2_freecad`) and the
  mesh modules ran again: OK. The whole unit suite was not run a second time.
- `golden summary: {'pass': 720, 'xfail': 2}`, all passed.
- `headless summary: 1111 calls, 0 failed, 224 tools called, 0 missing`; `docs summary: 259 items, 0 failed, 1971 calls`;
  `agent summary: 81 checks, 0 failed`; `rebuild summary: 6 parts, 178 checks, 0 failed`; `rebuild-mcp summary: 15 checks, 0 failed`;
  `recognize summary: 71 parts, 0 failed`.
- Window scenarios: 31 different ones (all of mesh, insert, export and convert that touch meshes, `ribbon_sweep`, `sweep_mesh`, `tipsws_hover`,
  `dialogs_small_solid`), all PASS at the end. `mesh_region_groups` failed once on a check of its own that was older than what it
  checks (Uniform cuts the neighbours along the rim); it now checks areas and the untouched side, and passes.
- Golden, headless and most scenarios ran before the last small change (Rebuild's joining of cells for Repair only, which gives Remesh and
  Reduce back what they did before); after it: the mesh unit modules, `mesh_repair`, `mesh_reduce_remesh`, `mesh_direct_tab`.
- `check_waits: fixed waits 0 (allowed 0)`. `origin/develop` had nothing new to merge.
- Not run: simulation benchmarks, smoke test, scenarios of other areas.

## Change list

- MESH > Reduce and Remesh can work on just the face groups you click.
- Shift+F shows or hides the colours of mesh face groups.
- Direct Edit has its own ribbon tab, and Move there has the arrows and turn handles of Move/Copy.
- Curvature Map works on mesh bodies.
- Long mesh steps show a progress window, and Esc or Cancel really stops them.
- Big meshes: most MESH commands take half the time or less (Reduce and Combine Join: as before), many with less memory.
- Make Closed Mesh and Repair > Rebuild close badly torn scans they used to leave open.
- Direct Edit's buttons are no longer cut off at the edge of the panel.

## Second list

### 1. One progress window

`progress_window.py` is the one window of MESH steps, Convert Mesh, patterns and saving: a bar, Cancel, and Esc
means Cancel. It is asked before FreeCAD's own progress bar, whose question "Aborting" came up on Esc in the
pattern window. Check: `progress_windows` (a slow step; real Esc, real click on Cancel, a window that cannot be
stopped); without the filter that scenario never finishes. Not covered: an ordinary recompute without any window
of ours still shows FreeCAD's question on Esc (its own code: needs a full build).

### 3. Big meshes, seconds and memory

Without the window (freecadcmd), one closed mesh, memory: the most used above what the design held.

| | 1 million: before | now | 4 million: before | now |
|---|---|---|---|---|
| Insert Mesh reads the STL | 1.3 s | same | 5.0 s, 980 MB | same, a window says so |
| the body made | 0.1 | same | 0.3 | same |
| Section (a plane's outline) | not measured | 0.26 | not measured | 1.0 |
| Move/Copy (new) | could not | 0.07 | could not | 0.5 |
| Undo, Redo | 0 | same | 0 | same |
| Save | 4.8 | same | 15.9 | same (its window says so) |
| Close and open | 1.7 | same | 7.4 to 8.0 | same |
| What a dialog says of a body (size, closed) | 1.3 | same | 7.2 | same |
| Export STL | 1.8 | 0.5 | 9.0, 1015 MB | 1.9, 540 MB |
| Export 3MF | 7.0 | 1.9 | 31.1, 1250 MB | 8.6, 540 MB |
| Export OBJ | 3.8 | 0.75 | 18.2, 1044 MB | 3.2, 540 MB |

From 200,000 triangles on the three formats are written in pieces (`export_big_core.py`) with a window that can be
stopped; nothing is left of a stopped export. Smaller files are written as before. The 3MF is packed a little
less tightly (19 instead of 14 MB for a million); a big OBJ holds no normals (every program works them out).

Still without a way to stop: reading an STL, opening a design (FreeCAD's own readers: needs a full build), and the
line a dialog writes about a body (7 s at 4 million).
