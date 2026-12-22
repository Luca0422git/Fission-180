# Mesh parity (2026-12-22), branch `parity/mesh-tools`

## Next

@@NEXT@@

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

@@TABLE@@

The three slowest at the start (Generate Face Groups Accurate, Repair Wrap, Repair Stitch and Remove) take a half
to a third of the time. What did it: big meshes go to and from FreeCAD through its own file format in one piece (the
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
- Pattern's progress window (`pattern_progress.py`, not mine) is made the same way as the mesh ones were: its Cancel and Esc
  may meet FreeCAD's question too. Not tried.
- Drawing big meshes: another helper's; not touched.
- Reduce of one face group that is two million faces: about two minutes (with its bar).
- Separate of a very dirty mesh makes a body of every loose bit (402 here), as asked; Repair first.

## Tests run

@@TESTS@@

## Change list

- MESH > Reduce and Remesh can work on just the face groups you click.
- Shift+F shows or hides the colours of mesh face groups.
- Direct Edit has its own ribbon tab, and Move there has the arrows and turn handles of Move/Copy.
- Curvature Map works on mesh bodies.
- Long mesh steps show a progress window, and Esc or Cancel really stops them.
- Big meshes: most MESH commands are 2 to 7 times as fast and need less memory.
- Make Closed Mesh and Repair > Rebuild always give a closed body.
- Direct Edit's buttons are no longer cut off at the edge of the panel.
