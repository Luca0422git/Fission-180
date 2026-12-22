<!-- A copy of docs/fission180/parity/mesh.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: the MESH tab (outline 7.12, mesh basics)

Repair (and Make Closed Mesh), Remesh, Reduce, Smooth, Shell, Plane Cut, Separate, Combine,
Reverse Normal, Erase and Fill, Delete Faces, Generate Face Groups, Tessellate, Create Mesh
Section Sketch; since wave 5 (branch `sf/mesh-inspect-2`) also Direct Edit, Create Face Group,
Combine Face Groups, Smooth on face groups and mesh steps that roll back with the history
marker. Insert Mesh and Convert Mesh are in `parity/insert-export.md`. Copied behaviour only,
never Fusion's assets, wording or code. Status: **built and tested with real clicks (8 + 4
scenarios, 510 + 310 checks), not yet signed off by Luca.**

Every row says where its behaviour comes from:

- **Autodesk**: Autodesk's own help page, blog or API reference (read through search summaries
  on 2026-10-13 and 2026-10-16; the help site itself is not reachable from the build sandbox).
- **Forum**: an Autodesk community forum answer (a user or an Autodesk employee).
- **Guess**: nothing found; Fission 180's choice, to confirm in real Fusion.

## Values past what fits stop at the limit (Luca's decision, 2026-10-21)

**This deliberately differs from Fusion.** Fusion refuses a value that does not fit (a
radius too big, a wall too thick, an angle too steep) with an error, and the dialog waits
until a smaller value is typed. Luca (2026-10-21): "limit edits to stop at that limit, so if
I want to chamfer something to the max I can quickly drag it without having to type
whatever obscure value the error spits out", and "add the functionality to any tool that
can give that sort of error". So in Fission 180 (shared helper `fission180/value_limits.py`):

- an arrow (or disc) dragged past the limit stops there, like the end of a slider; the
  preview shows that result and a blue note under the message says "Largest that fits
  here: 3.47 mm" ("Furthest that fits here" for a limit on the other side: a push into the
  part, a negative angle); OK works at once;
- a plain number typed past the limit is set to it and the note says so: "5 mm does not
  fit: limited to 3.47 mm" (the box keeps what is being typed and shows the limit once it
  is left);
- the limit is found once (a time-budgeted bisection), rounded toward the safe side to the
  box's precision (0.01 mm, 0.1 deg) and built once more to be sure; it is kept for the
  inputs it was found for (the part, the picks, the other values), so a drag never runs a
  search on every mouse move;
- a value from a formula or parameter ("width / 2") is never rewritten: the dialog keeps
  the explanation, with "Largest that fits here: ..." added, and OK waits.

Not held here: MESH > Shell keeps its refusal ("A 2.00 mm wall does not fit: the body is
... at its thinnest"), which already names the thinnest size; the mesh dialogs have no
drag handle on the value.

## Wave 5: Direct Edit, face groups, the history marker (behaviour spec, 2026-10-16)

Sources read (search excerpts): help "Edit a mesh body directly" (MESH-DIRECT-EDIT.htm), "Mesh
Selection Palette reference" (MESH-SELECTION-PALETTE.htm), "Create a face group from faces on
a mesh body" (MESH-CREATE-FACE-GROUP.htm), "Combine face groups on a mesh body"
(MESH-COMBINE-FACE-GROUPS.htm), "Reverse normal direction of faces", "Smooth a mesh body",
the Fusion keyboard shortcut guide (Direct Mesh Editing table), the blog "Mastering Mesh
Conversion" (face groups), Autodesk Community threads "How do we edit individual face groups
on a mesh?" (2025) and "Can't select faces on mesh body", the Autodesk Learn lesson "Generate
and edit face groups on a mesh body".

| Fusion | Fission 180 | Source |
|---|---|---|
| MODIFY > Direct Edit on a mesh body opens the Direct Mesh Editing environment (its own toolbar tab) | MESH > MODIFY > Direct Edit opens the dialog (the palette and the tools) and, from 2026-12-22, the contextual ribbon tab DIRECT MESH EDITING beside the others, selected: PREPARE Create Face Group; MODIFY Move, Erase And Fill, Delete, Smooth, Reverse Normal; SELECT Grow, Shrink, Invert, Expand To Face Group, Expand To Connected, Clear Selection; Finish Direct Editing. Closed, the tab from before is back | Autodesk (the tab, Create Face Group and Erase And Fill in it, Finish on the toolbar and the palette); Guess (the panels) |
| Direct Edit adds a mesh base feature to the timeline; the changes inside it are not separate features | one timeline step "Mesh Base Feature 1"; its edits are listed in the dialog, the timeline shows the one step | Autodesk |
| A copy of the mesh is the body after the base feature | the step is the body (same name), the step before it is used up, as every MESH step | Autodesk |
| The base feature keeps the mesh as edited | the step keeps its edits (one per line, the picked faces by their centres) and plays them again on the body as the step before leaves it, so an earlier change still reaches it (a picked face that is gone is reported: "N picked faces are gone") | deliberate difference (never loses a later edit of an earlier step); Guess |
| Edit Feature on the base feature (timeline or browser) re-enters Direct Edit | double-click the step in the timeline (or the body in the browser): the dialog opens with its edits listed | Autodesk |
| Finish Direct Editing (toolbar or palette) leaves the environment | Finish Direct Edit button (or OK, Enter); Cancel / Esc leave the body as it was; one undo step | Autodesk; Guess (Esc) |
| Finish with no edit | refused: "No edit yet: pick faces and Delete, Move, Smooth... them (or Cancel)" | Guess |
| The Mesh Selection Palette opens set to Paint | Selection: Paint (default), Window, Free Form | Autodesk |
| Paint: a brush whose size scales with the body | Brush Size (mm), 5 % of the body's size at first; a click or a drag paints the faces joined to the face under the pointer within the brush | Autodesk (brush); Guess (5 %, mm field instead of a slider) |
| Window and Free Form selection | Window: a box (left to right: faces wholly inside; right to left: faces it touches, as Fission 180's box selection); Free Form: draw round the faces | Autodesk (types); Guess (crossing rule) |
| Filter Faces or Face Groups | Select: Faces / Face Groups (a pick takes whole face groups) | Autodesk |
| Select Back Faces (off: a face is taken only from its front) | same, off at first; off, a box or lasso takes only faces turned towards you and not hidden by the body | Autodesk; Guess (hidden faces left out) |
| Grow (Shift+Up), Shrink (Shift+Down), Invert (Alt+N), Expand To Face Group (Alt+G), Expand To Connected (Alt+C) | same buttons and keys (Grow / Shrink by one ring of faces sharing a corner) | Autodesk |
| Clicking empty canvas clears the selection | same (Clear button too); Ctrl takes faces off | Autodesk (clear); Guess (Ctrl) |
| Delete removes the picked faces | Delete (Del) | Autodesk |
| Erase and Fill (Direct Edit only) | Erase and Fill with Type Uniform / Minimal and Density, on the picked faces | Autodesk |
| Create Face Group: faces picked (joined or not) become one face group | Create Face Group: the picked faces become one new face group, shown in its colour | Autodesk |
| Reverse Normal of single faces in Direct Edit | Reverse Normal of the picked faces | Autodesk |
| Faces moved in Direct Edit (Move/Copy on the selected faces) | Move: Move Type Free Move (from 2026-12-22: Move/Copy's triad, three arrows and three turn handles, X / Y / Z Distance and Angle, the angles about the axes through the picked faces' middle, X first) or one arrow along Normal (their mean normal) / X / Y / Z with a Distance; typed or dragged, value box beside the handle; the faces around stretch; Apply Move makes it an edit | Forum / tutorial (moving selected faces); Guess (Apply Move, the Normal arrow) |
| Smooth (selected faces or face groups) | Smooth of the picked faces with Smoothness (0..1, 0.02): their rim stays where it is | Autodesk (Smooth takes face groups); Guess (Laplace with a fixed rim for a region) |
| Undo inside the environment | Remove Last Edit takes the last edit back (Ctrl+Z cancels the whole dialog, as every Fission 180 dialog) | Guess |
| In parametric mode face groups are the smallest pick; single faces need Direct Edit | same: MODIFY tools pick whole bodies or face groups | Forum |
| PREPARE > Create Face Group (with the palette) | PREPARE > Create Face Group: also a timeline step of its own with the brush (as Fission 180's Erase and Fill), besides the edit inside Direct Edit | Autodesk (in Direct Edit); deliberate (a step of its own) |
| PREPARE > Combine Face Groups: two or more face groups that share an edge become one; a timeline feature | same: click the groups (a click on a picked one drops it); groups that do not touch are refused: "These face groups do not touch: Combine Face Groups joins face groups that share an edge"; "Combine Face Groups 1" | Autodesk |
| Smooth of a mesh body or of face groups (MODIFY > Smooth) | Smooth has a Face Groups box (when the body has face groups): only those groups are smoothed, their rim stays | Autodesk |
| Features after the timeline marker are rolled back; a new feature goes in at the marker | every mesh step (Insert Mesh, Tessellate, Repair ... Direct Edit) rolls back: hidden, not in the browser, using nothing up, so the body shows as the step before it left it; a mesh step made there goes in at the marker and the body's later steps build on it; a design of mesh bodies only can have its marker anywhere | Autodesk (timeline) |

## Sources

## Sources

| Page | What it gave |
|---|---|
| help "Mesh creation" (Fusion-Mesh/files/MESH-CREATE-TOOLS.htm) | the CREATE tools: Insert Mesh (all faces in one face group), Tessellate (face groups made automatically), Create Face Group, Create Mesh Section Sketch (a sketch holding the line where a plane cuts the mesh; refined later with Fit Curves to Mesh Section) |
| help "Mesh preparation" (MESH-PREPARE-TOOLS.htm) | the PREPARE tools: Create Face Group, Generate Face Groups, Combine Face Groups, Repair |
| help "Mesh modification" (MESH-MODIFY-TOOLS.htm) | the MODIFY tools: Remesh, Reduce, Plane Cut, Shell, Combine (join / intersect / cut / merge, overlapping boundary edges stitched), Separate, Reverse Normal, Smooth, Direct Edit |
| help "MESH REPAIR" (MESH-REPAIR.htm) | Repair Type Close Holes (flipped triangles and holes, fastest), Stitch and Remove (+ stitch, double triangles, degenerate faces, tiny shells), Wrap (+ wraps the surface, inner structures destroyed), Rebuild (4 rebuild types, slowest); opened from PREPARE > Repair or the warning icon beside the body in the browser; the detailed analysis lists issues before and after |
| blog "Introducing the Mesh Repair Detailed Analysis Tool" (Jan 2022) | a bad mesh has a yellow warning icon in the browser, hovering it lists the problems; small-shell threshold slider |
| API `MeshRepairFeatureInput`, `MeshRepairTypes`, `MeshRepairRebuildTypes` | meshRepairType default **Stitch and Remove**; rebuild types Fast (default), Preserve Sharp Edges, Accurate, Blocky (newer: Adaptive, Adaptive Preserve Sharp Edges); density 8..256, default 128; offset (Accurate only), default 0; OneTouchFix type |
| blog (2016) on the mesh environment; forum "Make Closed Mesh" threads | "Rebuild as Solid" renamed "Make Closed Mesh"; it closes the holes of scans, with accuracy and offset settings; users report it loses detail |
| help "Remesh faces on a mesh body" (MESH-REMESH.htm), API `MeshRemeshFeatureInput` | Remesh Type Adaptive (small faces where the detail is) / Uniform (faces of a similar size); Density 0..1 (0.25); Shape Preservation 0..1 (0.5, Adaptive only); Preserve Sharp Edges, Preserve Boundaries (both off); Preview |
| help "Reduce faces on a mesh body" (MESH-REDUCE.htm), API `MeshReduceFeatureInput` | Reduce Target Tolerance (default; a maximum deviation in design units) / Proportion (percent of the faces kept) / Face Count; Reduce Type Adaptive (default) / Uniform, ignored for Tolerance; a mesh body or face groups; Preview |
| help "Smooth a mesh body" (MESH-SMOOTH.htm), API `MeshSmoothFeatureInput` | Smoothness 0 (least) .. 1 (most), API default 0.02; whole body or face groups; Preview |
| help "Shell a mesh body" (MESH-SHELL.htm) | the body, Thickness, Preview; hollows the inside (3D printing: less material and time); no Direction option on the mesh page |
| help "Trim or split a mesh body with a plane" (MESH-PLANE-CUT.htm); forum "Mesh body plane cut problem" | a body and a plane or planar face; distance / plane / rotation manipulators and Distance / angle fields; Type Trim / Split Body / Split Faces; Flip changes the side removed; Fill Type No Fill / Uniform / Minimal for Trim and Split Body; no Preview box (an Autodesk community manager agreed it should have one) |
| help "Separate a mesh body" (MESH-SEPARATE.htm), API `MeshSeparateFeatureInput` | Separate Type Mesh Shells / All Face Groups / Select Face Groups; Keep Body (default off); a Separate feature in the timeline |
| help "Combine mesh bodies" (MESH-COMBINE.htm), API `MeshCombineFeatureInput` | Target Body, Tool Bodies, Operation Join (default; inner structures removed) / Cut / Intersect / Merge (inner structures kept), Keep Tools (default off), New Component |
| help "Reverse normal direction of faces" (MESH-REVERSE-NORMAL.htm), API `MeshReverseNormalFeatureInput` | the faces of a whole body or of face groups (MODIFY), single faces in Direct Edit; a timeline feature |
| help "Erase and fill regions on a mesh body" (MESH-ERASE-FILL.htm); forum on its removed Weight option | Direct Edit only; Type Uniform (even faces, Density) / Minimal (fewest faces, long thin ones); double-click a face on a hole's rim takes the whole rim |
| help "Edit a mesh body directly" (MESH-DIRECT-EDIT.htm), "Mesh Selection Palette" | Direct Edit makes a mesh base feature; faces picked with a paint brush; Delete removes faces |
| help "MESH GENERATE FACE GROUPS", API `MeshGenerateFaceGroupsFeatureInput`, blog "Mastering Mesh Conversion" | Method Fast (Angle Threshold, API 0.436 rad = 25 deg; Minimum Face Group Size, 0.02 of the area) / Accurate (Boundary Tolerance, 0.001 of the largest size); a Generate Face Groups feature in the timeline |
| help "MESH TESSELLATE", API `TessellateFeatureInput`, blog "Convert solid body to mesh body" | Refinement High / Medium (default) / Low / Custom (Surface Deviation, Normal Deviation, Maximum Edge Length, Aspect Ratio; changing one turns it Custom); triangle count; Create Quads; the solid is converted to a mesh body on OK |
| help "Create a mesh section sketch" / "Fit curves to mesh sections" (Fusion-Sketch) | pick a mesh body and a plane, move the section; a sketch with the section line; Fit Curves to Mesh Section draws lines, arcs, splines over it; one sketch per section (forum) |

## How it is built

| File | What |
|---|---|
| `mesh_core.py` | no FreeCAD, no Qt (unit tested, 52 tests): Fusion's choices and defaults, the value mappings, open edges / holes / shells, the plane cut's 2D regions, face groups by angle, splitting long edges without cracks, welding open edges, hole filling, the voxel rebuild (Rebuild, Uniform remesh, Make Closed Mesh), the plane section, the brush |
| `mesh.py` | the document side: every MESH step is a `Mesh::FeaturePython` (proxy `MeshStep`, view `MeshStepView`) reading the body as the step before left it (`Source`); the newest step *is* the body (same name), the earlier ones are used up (hidden, not listed); pieces (`MeshPiece`) for Separate and Split Body; a step that cannot be done shows the body as it was and says why (timeline warning, dialog message); history, delete and rename of a whole mesh body |
| `mesh_ui.py` | Repair / Make Closed Mesh, Remesh, Reduce, Smooth, Shell, Reverse Normal, Separate, Combine, Generate Face Groups, Tessellate dialogs and commands |
| `mesh_boolean_core.py` (2026-12-18) | no FreeCAD, no Qt (unit tested, `test_mesh_boolean_core.py`; in FreeCAD `mesh_big_combine_check`, `mesh_touching_check`): Combine's exact Join / Cut / Intersect of two closed meshes (exact integer predicates, co-refinement, winding number / exact ray), progress and Cancel through a callback |
| `mesh_progress.py` (2026-12-18) | the small window of a long Combine (bar, Cancel; modal) while the work runs on a worker thread, installed by `mesh_ui.py`; reads `clock` (a test drives it) |
| `mesh_cut_ui.py` | Plane Cut and Create Mesh Section Sketch (origin squares, the plane's arrow and turn handles, Distance / X Angle / Y Angle) |
| `mesh_pick_ui.py` | Erase and Fill and Delete Faces (the Faces box, Brush Size, marks on the picked faces) |
| `mesh_edit_core.py` (wave 5) | no FreeCAD, no Qt (unit tested, `test_mesh_edit_core.py`): Direct Edit's edits as text and how they are played again (delete, erase and fill, create face group, reverse, move, smooth a region with its rim fixed), the palette's Grow / Shrink / Invert / Expand To Face Group / Connected, faces facing the eye, faces inside a box or lasso, Combine Face Groups' "do they touch" rule, rims of gaps whose faces disagree on their winding |
| `mesh_direct_ui.py` (wave 5) | MODIFY > Direct Edit: the palette and the tools in one dialog; Fission 180's own mouse handling on the 3D view while it picks faces (paint strokes, window box, free form lasso: rays through the body, FreeCAD's selection is not used), the environment's keys, the Move arrow with its value box, the list of edits |
| `mesh_groups_ui.py` (wave 5) | PREPARE > Create Face Group (brush) and Combine Face Groups (click the groups); Display Mesh Face Groups |
| `mesh_region_core.py` (2026-12-22) | no FreeCAD, no Qt (`test_mesh_region_core.py`): Reduce and Remesh of a part of a mesh, its rim kept |
| `mesh_curvature_core.py` (2026-12-22) | no FreeCAD, no Qt (`test_mesh_curvature_core.py`): how strongly a mesh bends at each point (Curvature Map on a mesh body) |
| shared files | `timeline_core.py` (step kinds and icons), `timeline_ops.py` (step names, rename, pieces go with their step), `browser_core.py` / `browser_ui.py` (mesh steps in Bodies, the warning, right-click Repair, rename and delete of a mesh body's history), `insert.py` (a mesh step is a mesh body), `export.py` / `export_ui.py` (3D Print, Export, Export Everything take mesh bodies), `bodies.py` / `commands.py` (a body used up by a mesh step, a Tessellated solid, is no longer the active body nor picked for new work), `ribbon_config.py`, `tools/fission180/make_icons.py` (14 icons; wave 5: 3 more) |
| shared files, wave 5 | `timeline_ops.py` (`is_mesh_step`, mesh steps roll back: `follow_mesh_steps` from `show_marker_state` and `settle`, flag `Fission180RolledBack`), `timeline_core.py` (the marker without solid steps, the new kinds), `bodies.py` (`is_active_step`: a rolled-back step outside the bodies uses nothing up), `browser_ui.py` (rolled-back mesh steps are not listed), `insert.py` (Insert Mesh at a rolled-back marker goes in there), `mesh_ui.py` (`body_end`, a new step at the marker becomes what the later steps read, Smooth's Face Groups box) |

The ribbon: CREATE Insert Mesh, Tessellate, Create Mesh Section Sketch; PREPARE Create Face
Group, Generate Face Groups, Combine Face Groups, Repair; MODIFY Remesh, Reduce, Plane Cut,
Shell, Smooth, Combine, Separate, Reverse Normal, Direct Edit, Erase and Fill, Delete Faces,
Make Closed Mesh; CONVERT Convert Mesh.

## What the user does (and what Fission 180 does)

Common to every dialog (Fusion's pattern): the body box waits blue for a click on a mesh body
(one picked before the command is taken); OK adds one step to the timeline, one undo step;
Cancel or Esc leaves the body as it was; timeline double-click opens the step again with its
values; a step that cannot be done says why in the dialog and OK waits.

| Fusion | Fission 180 | Source |
|---|---|---|
| A mesh body that is not closed has a warning icon in the browser; hovering lists the problems | the browser row shows the warning; its tip lists holes, flipped faces, edges with more than two faces and says "right-click > Repair, or MESH > Repair" | Autodesk (blog) |
| Clicking the warning icon opens Repair | right-click the body > Repair (the icon is not a button yet) | Autodesk / gap |
| An inside-out body (every face pointing in) | flagged in the browser the same way ("Inside out: Reverse Normal or Repair") | Guess (useful for printing; FreeCAD's `Mesh.Volume` is never negative, so Fission 180 works out the signed volume itself) |
| Steps named after the tool in the timeline ("Repair 1"); the body keeps its name | same: the body keeps the file's name through every step; the timeline shows Repair 1, Remesh 1...; rename the body from the browser | Autodesk |
| A feature that fails stays in the timeline with a warning, the later ones go on | same: a step that cannot be done passes the body through and the timeline step shows the reason; deleting a step from the middle makes the next one read the step before (it may then fail and say why) | Autodesk (general timeline behaviour) |

### Repair (PREPARE > Repair)

| Fusion | Fission 180 | Source |
|---|---|---|
| Repair Type Close Holes / Stitch and Remove / Wrap / Rebuild, least to most invasive | same four; Close Holes: flipped faces turned and holes filled; Stitch and Remove: + doubled points and faces removed, cracks welded (within 1e-4 of the size), faces of no area and edges with more than two faces removed, tiny shells removed (few faces and under a hundredth of the body's size: a small part stays; how many went is said); each separate part turned to face out by itself; Wrap: + inner shells and inside faces removed, self-crossings fixed; Rebuild: a new closed surface from a voxel model | Autodesk |
| Default Stitch and Remove | same | Autodesk (API) |
| Rebuild Type Fast / Preserve Sharp Edges / Accurate / Blocky, Density 8..256 (128), Offset (Accurate only) | same rows and defaults; Density = cells along the body's longest side; Fast is smoothed, Preserve Sharp Edges puts each corner on the crease, Accurate puts the corners on the original surface (and moves it out by Offset), Blocky leaves the cubes | Autodesk (API); the methods are Fission 180's |
| The analysis before and after | "Before:" with the faces, size and problems; "After:" with the result and one plain sentence: closed (watertight), or "Not closed yet: try Wrap or Rebuild", or "This mesh cannot be repaired into a closed body (it may be a surface with no inside): try a higher Density, or Plane Cut away the broken part" | Autodesk (what); wording Fission 180's |
| Preview | a Preview box, off at first (the body shows as it is until ticked) | Guess (Fusion's other slow mesh tools have one; forum) |
| Make Closed Mesh | MODIFY > Make Closed Mesh opens Repair with Rebuild / Accurate chosen | Forum (older name of the same job); Guess (which rebuild) |
| OneTouchFix (API), the detailed analysis's small-shell and degenerate thresholds | not built | gap |

### Remesh, Reduce, Smooth, Shell (MODIFY)

| Fusion | Fission 180 | Source |
|---|---|---|
| Remesh: Type Adaptive / Uniform, Density 0..1 (0.25), Shape Preservation (0.5, Adaptive), Preserve Sharp Edges, Preserve Boundaries, Preview | same rows and defaults. Density sets the edge length (a tenth of the diagonal at 0, a thousandth at 1: 0.25 is about 3 %); Adaptive splits long edges then decimates, smoothing by (1 - Shape Preservation); Uniform rebuilds a closed body from a voxel model (even triangles), an open one by splitting edges | Autodesk (rows); Guess (the mapping) |
| Reduce: Target Tolerance (default) / Proportion / Face Count; Reduce Type Adaptive / Uniform (not for Tolerance); Preview | same rows; Tolerance starts at 0.05 mm (Fusion's API starts at 0, which reduces nothing), Proportion at 50 %, Face Count at half the body's faces; Face Count gives exactly that many faces | Autodesk (rows); Guess (the starting values) |
| Plane Cut through a ring of the mesh's own points (a scan cut at its equator) | closed, as any cut (2026-12-18): FreeCAD's trim leaves the cut's edge up to 0.02 mm off the plane there, and the fill took it as not on the plane: the body stayed open, silently. Now, when points lie exactly on the plane, the cut is made by Fission 180's own trim (points on the plane kept as they are, each crossing edge split once, faces lying in the plane left out), so the loop is exactly on the plane and both fills close it. A Uniform fill that still leaves a closed body open is done the Minimal way as a net, with a warning in the report view (the tests count it: none) | Autodesk (the cut is closed) |
| Remesh keeping a round body's size | kept (2026-12-18): FreeCAD's remesher moved a 20 mm ball's points up to 0.3 mm inside and took 1.9-2.7 % of its volume; each new point is now put on the nearest point of the original surface and the volume that is still missing is put back along the normals (volume within 0.001 %, points within 0.04 mm). Remesh steps saved before keep their old result (`RemeshVersion` 1) | Autodesk (Shape Preservation keeps the shape) |
| Make Closed Mesh / Rebuild of a rough scan | closed (2026-12-18): where two cells of the voxel model touch only along an edge, four faces shared it and FreeCAD dropped faces: the result had 8 open edges. Each solid now gets its own copy of that edge, moved a ten-thousandth of a cell apart | Autodesk (the result is closed) |
| Reverse Normal, Combine (Join / Cut / Intersect of two scans overlapping at an angle), Erase and Fill, Separate, Generate Face Groups, Mesh Section Sketch through two joined scans, driven through their dialogs on scans | right (2026-12-18 hunt, `mesh_scan_tools`): volumes within 1 % of the exact ones, undo and redo, closed results | Autodesk |
| Reduce asks for more faces than the body has | refused: "ask for fewer"; OK waits | Guess |
| Reduce Tolerance keeps the body within the tolerance | same (2026-12-18): FreeCAD's decimation takes the tolerance but on big meshes stops on its reduction factor alone (a 179,400-face sphere "within 0.05 mm" came back 2.1 mm off, a fifth of its volume gone), so the result is measured (`mesh_distance_core.py`: the result's corners and face centres within the tolerance of the original, the original's corners within it of the result) and, when it strays, fewer faces are taken off (a search over the faces kept: twice the most that strayed until one holds, then halfway on a log scale, within 10 %; the original's grid kept between tries): 5,344 faces within 0.05 mm in 3 s, 13,862 within 0.01 mm in 2.4 s (5-6 decimations) |
| Smooth keeps the body's size | same (2026-12-18): Taubin's two steps (lambda 0.5, mu -0.53) on the mesh's own neighbours, then the volume the rounds took put back along the normals (`mesh_core.taubin_keep_volume`; an open rim stays); FreeCAD's smoothing shrank a sphere 13 % at 0.5, 25 % at 1.0. A Smooth step saved before keeps its old result (hidden `SmoothVersion` 1; new steps 2) | Guess (Fusion's page does not say it shrinks) |
| Volumes and areas of a body far from the origin | right (2026-12-18): `mesh.volume` / `mesh.area` sum in double precision about the body's middle (FreeCAD's Mesh.Volume read 4,778 mm3 for a 4,165 mm3 sphere 3 m away), used by Convert Mesh's check, the round-face fitting, the AI's mesh facts, rebuild and recognize | Guess | Autodesk (the help: a maximum deviation) |
| Shell of a body with an inside crease (two round parts joined) | same (2026-12-18): where the moved-in wall folds over itself, what it encloses is the inside wall (`mesh_boolean_core.untangle`), parts of it that enclose nothing are dropped; before, every wall was refused ("its inside wall would cross itself", even 0.2 mm) | Guess (Fusion shells it) |
| Smooth: Smoothness 0..1 (0.02), Preview | same; rounds of Taubin smoothing (keeps the volume, unlike plain averaging): 0.02 = 2 rounds, 1 = 60 | Autodesk (rows); Guess (the mapping) |
| Smooth / Remesh / Reduce on face groups only | a Face Groups box in all three (Remesh and Reduce from 2026-12-22, `mesh_region_core.py`): only the clicked groups change, the faces outside and the line round them stay exactly as they are (Uniform cuts the faces outside along a line longer than the new faces, their shape stays); Proportion and Face Count count the picked groups' faces; the face groups are kept; Tolerance is measured. The picked groups are lit | Autodesk (both take face groups); Guess (what Proportion counts) |
| MODIFY > Convert Face Groups | not built: no Autodesk page, API page or forum thread found that names it (2026-12-22); face groups count in Convert Mesh | not confirmed to exist |
| Big meshes: a step works a while | from about a second on: a small window "Remesh: 1,000,000 faces..." with a bar; Cancel or Esc stops the step, the body stays as it was and the dialog says so (2026-12-22) | Guess |
| Scale Mesh: a mesh body scaled by a factor | MODIFY > Scale Mesh (2026-12-21): Scale Type Uniform (one factor) / Non Uniform (X, Y, Z), Stays in Place: the middle of the body, of its bottom, or its component's origin; factors above 0 only; face groups kept; one timeline step. SOLID > Scale with a mesh body selected opens it | Guess (the rows) |
| Move/Copy of a mesh body | MODIFY > Move/Copy, or M with a mesh body selected (2026-12-22, `mesh_move_ui.py`): the triad, X / Y / Z Distance and Angle, Create Copy, a step in the timeline; ours: Flat Face (lies on the ground), Side Face (turns square), Center, Move to Ground | forum (that it moves mesh bodies); Guess (the rest) |
| Shell: Thickness, Preview | same; Thickness starts at 2 mm; the inside wall is the surface moved in by exactly the thickness (corners too), facing in; a wall that does not fit is refused with the most that fits ("under 2.50 mm"), one whose inside would cross itself too | Autodesk (rows); Guess (2 mm) |

### Plane Cut (MODIFY)

| Fusion | Fission 180 | Source |
|---|---|---|
| Pick the body, then a plane or planar face | same: the three origin squares show while the Plane box waits; a construction plane or a flat face can be clicked | Autodesk |
| Distance, angle fields and manipulators | Distance (an arrow to drag), X Angle and Y Angle (turn handles), like Section Analysis | Autodesk |
| Type Trim / Split Body / Split Faces; Flip | same; Trim keeps the side behind the plane's arrow, Flip keeps the other; Split Body makes two bodies "name" and "name (2)"; Split Faces cuts the faces along the plane and keeps one body | Autodesk |
| Fill Type No Fill / Uniform / Minimal | same: Minimal closes the cut with the fewest triangles, Uniform with even ones; holes and islands in the cut are kept (a ring cut gives a ring) | Autodesk; Guess (Uniform first) |
| A plane that misses the body | "The plane does not cut the body: it lies wholly on one side. Move the plane onto the body (drag the arrow or type a Distance)"; OK waits | Guess |
| No Preview box, the cut follows at once | same | Autodesk / Forum |

### Separate, Combine (MODIFY)

| Fusion | Fission 180 | Source |
|---|---|---|
| Separate Type Mesh Shells / All Face Groups / Select Face Groups; Keep Body (off) | same; the pieces appear at once ("name", "name (2)" ...), biggest first; Select Face Groups waits for clicks on the groups (picked groups first, the rest last); Keep Body leaves the body as well | Autodesk; Guess (names, order) |
| A body that is one shell | "The body is one shell: there is nothing to separate" (try face groups or Plane Cut > Split Body) | Guess |
| Combine: Target Body, Tool Bodies, Operation Join / Cut / Intersect / Merge, Keep Tools (off) | same; Join / Cut / Intersect with Fission 180's exact mesh booleans (`mesh_boolean_core.py`, next rows but one), Merge puts the bodies together as they are; the tools are used up unless Keep Tools (not listed, not exported; the marking menu's Show All leaves them hidden: `bodies.keep_hidden`) | Autodesk |
| Join / Cut / Intersect of big bodies, round or flat, touching or crossing, also bodies that cut themselves (an STL of overlapping parts) or have facets of no area: Fusion combines them (its booleans are exact) | same (2026-12-18). `mesh_boolean_core.py` (numpy and Python only): every coordinate made a whole number (one power of two, nothing rounded) so every side test is exact (floating point first, Python's integers when it is too close to call); facets of no area are taken out first (the facet across their long side split at their middle corner: the body stays closed); the triangles that cross or share a plane, of the two bodies and of one body with itself, are split along the cut lines (each new point an edge meeting a plane, or three surfaces meeting, kept as an exact fraction, so every side of a cut uses the very same points; a constrained triangulation in each cut triangle, with Delaunay flips against slivers). Each piece is kept or not by the two bodies' winding numbers in front of it and behind it (inside a body = winding above 0, so a body that overlaps itself counts once and its inner walls go; pieces in one plane are kept once or dropped), decided per group of pieces between cut lines by a winding number, or by exact rays (signed crossings, all groups at once through a grid of the triangles seen along the ray) where surfaces nearly coincide. Faces away from the cut keep their points exactly. Two crossing spheres of 10,224 faces each: under a second, volumes within 0.2 % of the round spheres'; two 20 mm boxes of 24,576 faces in all sharing a face: Join about 2 s, one closed body of 16,000 mm3 (before: refused); one body of two crossing spheres: their union; a sphere and the same sphere tessellated another way (10,000 faces each): 5 s. The work runs on a worker thread; a Combine still running after a second shows a small window with a bar and Cancel (`mesh_progress.py`; Cancel: "Cancelled: the bodies were not combined."). Its result must close; if it ever cannot answer, the ways used before it take over (next row) | Guess (Fusion's help does not cover it) |
| Join needs closed bodies | refused for open bodies: "Join needs closed bodies: Repair them first (or use Merge, which keeps them as they are)"; Intersect of bodies that do not overlap and a Cut that leaves nothing are refused too | Guess (wording) |
| Bodies that touch: a box and a cylinder standing on one floor, a body stacked on another, a pocket flush with the top, a cone resting on its tip; Fusion combines them | same result (now by the exact mesh booleans above; what follows is how it was done before them, and is still the way when they give no answer). FreeCAD's mesh booleans crash the whole program on faces in one plane (a segfault in their Delaunay step: 4 of 30 touching cases, 2026-11-13) and give wrong bodies or false refusals on the rest (13 of 30), so Combine first looks for touching (`mesh_core.touching`: faces of both in one plane that overlap, within 1e-5 of the bodies' size plus single precision's rounding at their distance from the origin; a corner or an edge on the other's face, within a tenth of that) and combines touching bodies as exact solids instead (OpenCASCADE on solids made of the triangles, then triangles again: only the faces the other body cuts are split; `mesh.py _exact_boolean`; 30 of 30 right). That takes seconds (1.2 s at 1,850 faces, 21 s at 18,000), so it is used up to 5,000 faces in all; bigger bodies with faces in one plane are refused in plain words ("the bodies share a flat face ... Move one body slightly so the faces no longer line up, Reduce both bodies, or use Merge"), never sent to the mesh booleans; bigger bodies that only touch at a corner or an edge go to the mesh booleans, checked as always. A mesh-boolean result with holes is also computed the exact way when the bodies are small enough | Guess (Fusion's help does not cover it; its booleans are exact) |
| New Component | not offered (no components in this flow yet) | gap |

### Reverse Normal, Generate Face Groups (MODIFY / PREPARE)

| Fusion | Fission 180 | Source |
|---|---|---|
| Reverse Normal of the whole body or of face groups | same: without face groups every face turns at once; with face groups the Face Groups box waits for clicks ("All faces" when none picked) | Autodesk |
| Single faces (Direct Edit) | Direct Edit > Reverse Normal of the picked faces (wave 5) | Autodesk |
| Display Mesh Face Groups (Shift+F) | INSPECT > Display Mesh Face Groups, Shift+F: the colours on or off in every design, kept for the next start; on at first (they always were) | Autodesk (Shift+F); Guess (the menu, on at first) |
| Generate Face Groups: Fast (Angle Threshold 25 deg, Minimum Face Group Size 0.02) / Accurate (Boundary Tolerance 0.001), Preview | same rows and defaults; Fast grows groups across edges that bend less than the angle and folds groups smaller than the minimum into a neighbour; Accurate (from 2026-12-21) finds planes, cylinders, cones, spheres and tori with Convert Mesh's own fitting (a hole or a ball is one group), a mesh too rough for it by flat areas and angles; steps saved before keep FreeCAD's; each group drawn in its own colour; the dialog counts them | Autodesk |
| Create Face Group, Combine Face Groups | built (wave 5, see the spec at the top) | Autodesk |

### Erase and Fill, Delete Faces (Fusion: Direct Edit)

| Fusion | Fission 180 | Source |
|---|---|---|
| Inside Direct Edit (a mesh base feature, not in the parametric history) | in Direct Edit (wave 5), and also MODIFY > Erase and Fill and Delete Faces as ordinary timeline steps of their own (editable, one undo step), as before | Autodesk; deliberate (the steps of their own stay) |
| Faces picked with a paint brush (Mesh Selection Palette) | a click takes the faces within Brush Size around the clicked one (joined to it); Ctrl+click takes them off; Clear Faces; the picked faces are marked; picks are kept by their centres, so an edit earlier in the history keeps them where they still exist | Autodesk (brush); Guess (keys) |
| Erase and Fill Type Uniform (Density) / Minimal | same; only the holes the erase made are filled (holes the body had stay) | Autodesk |
| Delete: the faces removed, the hole stays | same (the browser then flags the hole; Repair or Erase and Fill close it) | Autodesk |
| Double-click a hole's rim to take the whole rim | not built | gap |

### Tessellate, Create Mesh Section Sketch (CREATE)

| Fusion | Fission 180 | Source |
|---|---|---|
| Tessellate a solid: Refinement Low / Medium / High / Custom, a changed value turns it Custom, the triangle count | same (the presets of Fission 180's 3D Print); Custom with Surface Deviation, Normal Deviation, Maximum Edge Length; the count shown; one face group per face of the solid | Autodesk |
| The solid is converted on OK | the solid is used up (hidden, not listed, no longer the active body: a new sketch goes into a body that is shown, made if needed); the mesh body takes its name; Ctrl+Z brings the solid back | Autodesk (blog) |
| Aspect Ratio, Create Quads | not built (FreeCAD's mesher has no aspect setting; FreeCAD meshes are triangles) | gap |
| Create Mesh Section Sketch: the body, a plane, the section moved | same: the origin squares, Distance arrow; the section drawn over the part as you move it and counted; OK makes a sketch "Mesh Section name" on that plane with the section's lines, fixed (green) | Autodesk |
| Fit Curves to Mesh Section (in the sketch): Fit Curve Type, a click on the section line, Spline Fit Tolerance, the largest deviation | SKETCH > CREATE > Fit Curves to Mesh Section (2026-12-22, `sketch_fit_section_tool.py`): Closed Spline, Circle, Ellipse; Line, Arc, Open Spline between two clicks; Lines and Arcs (ours) finds what the section is made of; the section line becomes construction | Autodesk as quoted by search engines, productdesignonline.com; Guess (open pieces) |
| Fusion's section is a special curve; Fit Curves to Mesh Section draws over it | Fission 180's sketch holds plain fixed line segments (simplified within 0.02 % of the size), which a closed section can be extruded from straight away; no Fit Curves | gap |
| A plane that misses the body | the dialog says so; OK waits | Guess |
| The sketch needs no body | Fission 180 puts every sketch in a body: a design of mesh bodies only gets an empty "Body" for it | deliberate (Fission 180's sketches live in bodies) |

### 3D Print, Export, Export Everything of mesh bodies

| Fusion | Fission 180 | Source |
|---|---|---|
| A mesh body can be 3D printed and saved as STL / 3MF / OBJ | same: the dialogs list mesh bodies beside solids; a mesh body is written with its own triangles (the refinement does not change it); 1000 mm3 in, 1000 mm3 out | Autodesk |
| STEP of a mesh body | refused: "STEP holds solid bodies only: convert the mesh bodies first (MESH > Convert Mesh), or export them as STL, 3MF or OBJ"; Export Everything of a design of mesh bodies only writes no STEP and its README names none | Guess (Fusion has no STEP of a mesh either) |

## Known gaps (never faked: listed here)

| Fusion behaviour | Why not (yet) |
|---|---|
| Fusion's frozen mesh base feature | Fission 180 plays the edits again on the body as the step before leaves it (an earlier change reaches the Direct Edit; picks that are gone are reported) |
| Undo of single edits inside Direct Edit with Ctrl+Z | Remove Last Edit; Ctrl+Z cancels the dialog as in every Fission 180 dialog |
| A hole's rim double-clicked to take the whole rim | not built (Expand To Connected / Grow help) |
| Playback buttons over mesh steps (Previous / Next) | they step over the solid steps only; dragging the marker and Roll History Marker Here reach every mesh step |
| Repair's OneTouchFix and the detailed analysis (thresholds, before / after table) | the dialog lists the problems before and after in one line each |
| The warning icon as a button that opens Repair | right-click > Repair instead |
| Rebuild types Adaptive and Adaptive Preserve Sharp Edges (newer Fusion API) | the four of the help page only |
| Tessellate's Aspect Ratio and Create Quads; Combine's New Component | FreeCAD's mesher has no aspect setting and no quads; mesh Combine's result is always the target body (New Component not built for meshes) |
| Fusion's mesh-section curve and Fit Curves to Mesh Section | plain fixed lines instead |
| Remesh / Reduce / Smooth results equal to Fusion's | different algorithms (FreeCAD's decimation and Taubin smoothing, Fission 180's voxel rebuild); the rows, ranges and defaults are Fusion's, the faces they make are not |
| Combine of two surfaces that nearly coincide (one body and a copy of it tessellated another way) | combined right; thousands of slivers between the surfaces, so slower than other Combines (5 s for two 10,000-face spheres; Cancel works). (Big bodies sharing a flat face, big round bodies, bodies that cut themselves and facets of no area were refused or stepped around until 2026-12-18: combined exactly now) |
| Big meshes | the voxel rebuild and the section are pure Python: a 500 000-face body takes seconds to minutes; the dialogs' Preview stays off until ticked (Fusion's way too) |
