<!-- A copy of docs/fission180/parity/insert-export.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Parity spec: Insert, import, export, make (outline 7.12)

Insert Mesh, Convert Mesh, Insert STEP, Insert SVG, Insert DXF, Canvas (Insert / Edit /
Calibrate), Export, 3D Print, Export Everything. The rest of the MESH tab (Repair, Remesh,
Reduce, Plane Cut...) is in `parity/mesh.md`. Copied behaviour only, never Fusion's assets,
wording or code. Status: **built and tested with real clicks (9 scenarios, 320 checks; Part 2 below: 5
more, 329 checks), not yet signed off by Luca**. Every choice marked **(assumed)** is a guess to confirm in real Fusion.

Code (all in `src/Mod/Fission180/fission180/`):

| File | What |
|---|---|
| `insert.py` | no Qt: mesh units / flip / centre / ground maths, mesh bodies (`Mesh::Feature`), `ConvertMeshFeature` (a `PartDesign::FeaturePython` step), STEP into bodies, SVG / DXF curves into sketch geometry (fixed), canvases (`Image::ImagePlane`), calibrate maths |
| `insert_ui.py` | the dialogs: Insert Mesh (with the move manipulator), Convert Mesh, Insert SVG / DXF, Canvas / Edit Canvas, Calibrate; the Insert STEP command; browser hooks |
| `export.py` | no Qt: refinement presets, mesh writing (STL binary / ASCII, 3MF with body names, OBJ with groups), STEP writing, Export Everything's file plan and README |
| `export_ui.py` | the Export dialog, the 3D Print dialog (Send to Slicer), the Export Everything command |
| `slicer_core.py` | no Qt / FreeCAD: finding the slicers (Windows, Linux, macOS rules), the Send to list, the command line, units and file names (unit tests `test_slicer_core.py`) |
| `ribbon_config.py` | INSERT group, MESH tab (Insert Mesh, Convert Mesh), UTILITIES > MAKE (3D Print, Export, Export Everything), `FILE_MENU` (the quick-access Menu's File entries) |
| `browser_core.py` / `browser_ui.py` | mesh bodies in the Bodies folder, the Canvases folder, right-click entries (Convert Mesh, Edit Canvas, Calibrate) |
| `timeline_core.py` | the step kinds Insert Mesh, Convert Mesh, Insert STEP |

Tests: scenarios `insert_mesh.py` (Insert Mesh + Convert Mesh, 65 checks), `insert_step.py`
(22), `insert_svg.py` (38), `insert_dxf.py` (35), `insert_canvas.py` (48), `export_formats.py`
(53), `export_print.py` (41), `send_to_slicer.py` (106: fake slicers, no slicer found, Other..., Save a copy, Cancel, Preferences > 3D Print), `export_everything.py` (27), `insert_reopen.py` (save / reopen with
a mesh, a converted body and a canvas, 24); unit tests `test_insert_core.py`,
`test_export_core.py`; fixtures in `Fission180Tests/fixtures/` (made by `make_fixtures.py`).

## Part 2 (exchange-2, 2026-10-16): structure in and out, manipulators, linked designs

Built in `src/Mod/Fission180/fission180/`: `exchange_core.py` (no FreeCAD: file kinds, how a
file's tree becomes components and bodies, how a design is written so it reads back the
same; unit tested in `test_exchange_core.py`), `step_import.py` (STEP / IGES with their
structure), `exchange.py` (STEP with components, IGES, DXF of a sketch or flat face, DWG
through a converter, meshes in a component's frame), `design_insert.py` (Insert into
Current Design as a linked component, Break Link), `exchange_ui.py` (File > Open, Insert
STEP's flow, Save As DXF, Save As Mesh, Break Link), the manipulator (`_PlaneHandles`) in
`insert_ui.py`, the Export dialog in `export_ui.py`, the Data Panel's Upload in
`versions_ui.py`. Scenarios `exchange2_step_open` (80 checks), `exchange2_step_insert`
(75), `exchange2_export` (89), `exchange2_manip` (43), `exchange2_link` (42); the earlier
`insert_step`, `insert_svg` and `versions_link` follow the new behaviour.

### Behaviour spec (sources: Autodesk = Autodesk help / support / blog; Forum = Autodesk
Community answer; Guess = no source found, to check in real Fusion)

| Fusion | Source | Fission 180 |
|---|---|---|
| A STEP file keeps its component structure and names ("STEP (.stp) files retain component structure and names") | Autodesk (handout "Fusion 360 Large Model Management"); Forum ("STEP files imported into Fusion create components"; a round trip Fusion > STEP > Fusion keeps the structure) | Same: every product of the file is a component named after it, nested as in the file |
| SAT files "will place all components into a flattened structure" | Autodesk (same handout) | SAT with flat faces comes in as one component with its bodies, and is written the same way (`sat_core.py`); a curved face is refused by name (how ACIS writes it is not published: save STEP) |
| IGES comes in as bodies (no assemblies in IGES) | Guess (IGES has no product structure) | The solids as bodies; a file of loose faces is sewn: closed shells become solids, open ones surface bodies |
| A part used several times comes in once, the others as copies ("Wheel:1", "Wheel:2") | Guess (Fusion's occurrence naming from Copy / Paste, parity/components.md) | Same: the second occurrence is a linked copy (instances.py), "Wheel:2"; the browser shows "Wheel:1" for the original |
| A part's solids are the component's bodies, numbered Body1, Body2 ... | Guess (Fusion numbers bodies per component) | Same; a single part opened on its own is a body of the design named after the part |
| File > Open of a STEP file (Fusion: Upload, then the translated design opens) | Autodesk (support "How to insert / open DXF files"; Data Panel Upload) | File > Open (Ctrl+O; the application menu) takes designs, STEP and IGES; a STEP / IGES file becomes a new, unsaved design named after the file (Ctrl+S then asks where to keep it) |
| File > Open (and Home's Open...) of an STL, OBJ or 3MF file (Fusion uploads and opens STL / OBJ as a design with the mesh) | Autodesk ("Supported file formats" lists STL, OBJ, 3MF) | A new, unsaved design named after the file with one mesh body, made as Insert Mesh makes it: one "Insert Mesh" step in the timeline (double-click: Unit Type, Flip Up, place), a 3MF at the unit it names, an STL / OBJ at the design's unit (insert / export hunt, 2026-12-18: they were refused; `files_open_mesh`). The Data Panel's Upload still takes designs, STEP and IGES only |
| Upload in the Data Panel | Autodesk (Data Panel pages) | The Data Panel's **Upload** copies a STEP / IGES file into the folder shown; double-click opens it as a design; right-click > Insert into Current Design |
| Insert into Current Design: "inserted as an external component and the Initial Position dialog displays"; "position the component by dragging manipulators in the canvas or by entering Distance and Angle values"; "An Insert feature displays in the Timeline" | Autodesk (help "Insert designs", ASM-INSERT-FUSION-DESIGN) | Insert STEP: the whole file is one component named after the file, in the active component, one undo step; then the Move dialog opens on it (arrows and Distance / Angle fields); Esc leaves it where it came in (**Guess**: Esc in Fusion's Initial Position) |
| The inserted design is "associatively linked to the source design"; when the source changes, it is out of date and can be brought up to date | Autodesk (help "Insert designs created in other CAD applications": Out-Of-Date icon) | Insert Component (Insert Design, the Data Panel's Insert into Current Design) of a Fission 180 design: one component named after it, linked to its file by a relative path; its bodies are copies of the other design's bodies; when the other design was saved again, the copies are brought up to date as the design opens (no out-of-date icon: they follow at once) |
| Right-click > Break Link: "Your component now becomes a stand-alone part, and you're free to edit its features within your current file" | Autodesk (blog "Insert Into Current Design ... Break Link") | Same: the other design's bodies are copied in with every feature (their steps join the timeline), one undo step; refused with the reason when the other design is not found |
| File > Export types: Fusion archive, Inventor, DWG, DXF, FBX, IGES, OBJ, SAT, SketchUp, SMT, STEP, STL (newer help: 3MF, USDZ) | Autodesk (support "How to export a CAD design from Fusion"; help "Export designs") | Type: STEP, IGES, STL (Binary), STL (ASCII), 3MF, OBJ, USDZ, DXF, DWG and **Fission 180 Design** (.FCStd, Fusion's archive: the whole design with its timeline, sketches, parameters and hidden bodies, a copy the design itself does not move to; 2026-12-18); Export: Whole design, Selected bodies or **A component** (a list of the components) |
| Hidden bodies: "only visible bodies are exported" | Autodesk (help "Save bodies in a component as 3MF, OBJ, or STL files") | Whole design and A component leave out a hidden body and every body of a hidden component, in every format (STL, 3MF, OBJ, USDZ, IGES did take a hidden component's bodies, STEP did not: insert / export hunt, 2026-12-18, `export_hidden_component`); 3D Print and Selected bodies start with them unticked |
| STEP export keeps the structure (round trip) | Forum (the round-trip test above) | Each component is a product (a component with bodies only is a part named after it; with components in it, an assembly holding them and a part of its name for its bodies); a copy of a component is a second occurrence of the same product; colours kept. Opened again: the same components, copies, bodies, places and colours (`exchange2_export` P1) |
| Save As Mesh of a component: "the selected component defines the coordinate system"; "only visible bodies are exported"; Structure One File / One Body Per File | Forum (Autodesk employee); Autodesk (help "Save bodies in a component as 3MF, OBJ, or STL files") | Export > A component (or right-click a component or body > **Save As Mesh**, which opens the Export dialog on it with 3MF): the shown bodies of the component and its components, in the component's own coordinates; One File / One File Per Body as before |
| Right-click a sketch > Save As DXF: "this method will include only the geometry in that individual sketch"; "If your design doesn't include a sketch, the Save As DXF option is disabled" | Autodesk (support "How to export a Fusion design to a DWG or DXF file"); SendCutSend guide | Same entry in the browser's sketch menu: the sketch's curves in the sketch's own X / Y (whatever plane it is on), in the design's units with $INSUNITS saying which (Autodesk Community: Save As DXF writes "in the current document units"; newer Fusion also lets the unit be chosen, not built). Fission 180 wrote millimetres whatever the design's units, so a 1 x 2 in plate came out as 25.4 x 50.8 for a program that reads plain numbers (insert / export hunt, 2026-12-18; DXF of a flat face too); construction lines are left out (**Guess**) |
| DXF of a flat face | Guess (Fusion: project the face into a sketch, then Save As DXF) | Export, Type DXF, with a flat face picked (or Use Selection): its edges in the face's own frame, the origin at its middle |
| DWG of a design ("DWG and DXF export a wireframe") | Autodesk (export list); the content is not documented | DWG is written only through a free converter (LibreDWG's dxf2dwg, the ODA File Converter or QCAD, found the way FreeCAD finds them); without one, Export refuses and names them. This machine has none, so the DWG path is untested |
| Insert SVG: "the manipulator handles allow you to move, rotate, and scale the SVG image on the active sketch plane"; "the image geometry is centered on the sketch origin"; "Z Angle: Rotates the image geometry around the origin point. Positive values are clockwise" | Autodesk (support "How to insert and engrave an SVG file"; help "Add an SVG image", SLD-INS-SVG, read through search excerpts) | Same: the SVG is centred on the sketch origin; positive Z Angle turns it clockwise; the manipulator sits at its middle: two arrows (X / Y Distance), a curved handle (Z Angle), an arrow beyond its right edge (Scale), each with a value box; Enter in a value box takes the value and finishes (OK), as Enter does everywhere in Fusion |
| The SVG manipulator follows the sketch plane (a bug made it follow the world axes in a child component) | Forum (FUS-97316, Autodesk QA) | The arrows follow the plane's X and Y |
| Insert DXF: "the DXF origin is placed at the sketch origin" | Autodesk (help "Insert a DXF file") | Same; its manipulator sits at the DXF's origin (where it turns and scales about); its Z Angle turns counter-clockwise (**Guess**: no source for DXF) |
| Canvas: the manipulator "stays anchored to the image's center"; no way to move the pivot | Forum (Autodesk support answer, "Dynamic Manipulator") | Same handles at the picture's middle (Z Angle counter-clockwise, **Guess**); Edit Canvas has them too; the scale handle scales X and Y together; Calibrate's scale is kept (the handles start from it) |
| A canvas belongs to a component: each component has its own Canvases folder in the browser, and the canvas moves with it | Fusion's browser (Canvases folder per component) | A canvas placed on a face or plane of a component (a body in it, its origin) goes into that component's Canvases folder and moves with it; on a face of a moved or turned component it lies on the face where it stands in the design (insert / export hunt, 2026-12-18: it stood where the face would be with the component at the origin, and stayed behind when the component moved; `canvas_in_component`). A canvas on the design's own faces and planes stays at the root |
| The manipulator keeps its size on the screen when zooming | Guess (every Fusion manipulator does) | The handles are made again when the view is zoomed, panned or turned |
| McMaster-Carr insert | Autodesk (Insert > Insert McMaster-Carr Component) | Not built: it needs McMaster's online catalogue inside the program; a STEP downloaded from mcmaster.com goes in with Insert STEP. Standard screws, nuts, washers, heat-set inserts and magnets come from Fission 180's own offline library: INSERT > Hardware... (parity/hardware.md) |

### Known gaps of Part 2 (also listed in Known gaps below)

- Body names inside components survive a STEP round trip since 2026-12-22 (`step_names.py`):
  FreeCAD writes the name of a solid empty and does not read it, so Export fills in
  `MANIFOLD_SOLID_BREP('Lid', ...)` afterwards and Open / Insert STEP reads it from any
  program's file (a part is recognised by its name and its solids' face counts). A second body
  of the same name in one component is numbered (Body2). Fusion itself: its forum says body
  names were lost, others that they are in the file; not confirmed.
- A component named like its only sub-component folds into one level when read back.
- An inserted design keeps its own component tree since 2026-12-22: a browser row for each of
  its components, nested, named, placed and with the part number they have there
  (`design_insert.LINKED_OF`). The rows are locked with the rest (open that design, or Break
  Link), it moves and is jointed as one part, Get Latest brings rows in line, and Break Link
  brings the components in with their features. A design inserted before that grows its
  tree at the next Get Latest, its joints and places kept. A linked file moved to another folder of the
  project is found by itself; when it is gone, Break Link keeps the solids without features.
- Fixed on `feat/selection-sets-external` (2026-12-18): a linked copy is no longer changed in
  this design, and the out-of-date mark and Get Latest are built (Part 4 below).
- Insert STEP is a one-off import (not linked to the STEP file).
- DWG was only tried with stand-in converters (`exchange_dwg`): none of the real ones is in the sandbox.
- SMT / SAB / F3D / SketchUp / Inventor and SAT with curved faces: not read or written (closed).
- A decal keeps its own manipulator (decal_ui.py: arrows, turn and scale, value boxes on the
  arrows, the turn and, since 2026-12-22, the scale).

## Part 4 (feat/selection-sets-external, 2026-12-18): external components kept up to date

Sources: **Autodesk** help "Insert designs" and the blog on Break Link (Part 2): an inserted
design is an external component, linked to its own design; the browser marks it with a link;
when that design gets a newer version the component is out of date until **Get Latest**; it is
not edited in place (open the design, or Break Link). The help pages were not reachable from
the sandbox (titles and the workflow only). **Guess**: the icons (Fission 180's own: the Insert
into Current Design picture for a linked component, the update arrow when it is out of date),
that a design opened after its linked design changed is brought up to date at once with a
notice (Fusion shows the out-of-date mark and waits for Get Latest), and the wording.

| Fusion | Fission 180 |
|---|---|
| The browser shows that a component is linked | A linked component's row has the Insert into Current Design picture and the tooltip "Linked to Wheel.FCStd". |
| Out of date when the other design changed | The other design's file is remembered by a digest of its bytes (`design_insert.stamp`, kept on the component as `Fission180LinkedStamp`; read again only when the file's date or size changes). When the file differs (saved again in Fission 180, or written by another program or computer), the row shows the update arrow and says "out of date (right-click > Get Latest)", and the application bar's Out-of-Date button shows (it compared only the saved date before, which has whole seconds). |
| Get Latest | Right-click the component > **Get Latest** (also the command `Fission180_GetLatest`, and the Out-of-Date button's Get Latest, which takes every newer design at once): the other design is read again from its saved file and the copies follow; every component of this design that takes the same file comes along. Refused with the reason when the file is not found, or when the other design is open here with changes not saved ("save it first"). The active design stays the active one (reading the other design again had made it active). Not an undo step (Fusion's is not either, **Guess**). Bodies made in the other design since come in, bodies deleted there go (`design_insert.sync_bodies`); one undo step. |
| What stands on a linked part keeps its place after Get Latest | Same as for a part of this design (2026-12-23, `taken_over.py`): each face of the copy is called after what drew it in the other design, an edge after the two faces beside it. A joint in a hole, a joint on a boss and a sketch on the part's top stay on theirs when that design gets other sizes, a slot, or a corner back (`headless/mechanisms_hard_check.py`, `tied_to_a_linked_design`). FreeCAD's own names are codes of the other file: a pin went from the top of its hole to the bottom, without a word. When the other design was drawn again from nothing, holes and bosses are found by place; a size that can no longer be told goes, and the sketch says so |
| Opening a design whose linked design changed | The linked components are brought up to date at once and Fission 180 says so: "Brought up to date with the saved design: Wheel (changed since this design was saved)." A design inserted before this was built gets its stamp quietly (nothing said, not marked as changed). |
| Right-click > Open: the external component's own design | Right-click the linked component > **Open**: its design opens in a tab of its own (also when it was only read for the link), to be changed and saved there; back in this design it is out of date until Get Latest. |
| Not edited in place | Activating a linked component or one of its bodies (double-click, the ring, Activate Body), Press Pull on its faces, and every step added to its bodies (`bodies.insert_after_tip`, Extrude's `_insert`) are refused with the reason: "Wheel is linked to the design Wheel.FCStd: open that design to change it (then Get Latest here), or right-click Wheel > Break Link to make it part of this design." After Break Link it is part of this design and can be changed. |

Code: `design_insert.py` (`stamp`, `out_of_date`, `get_latest`, `same_source`, `on_opened`,
`locked_reason`, `keep_active`), `exchange_ui.get_latest`, `versions_ui._linked_changed` /
`_taken_again`, `ribbon_ui.refresh_out_of_date` (the browser follows the button),
`browser_core` (the icon, the tooltip, Get Latest in the menu), `browser_ui` (activation
refused), `presspull_ui._editable`, `bodies.check_editable`. Tests: headless
`selection_external_check.py` (Get Latest, every occurrence, brought up to date on open, an
older insert, not edited in place); scenario `exchange_get_latest` (the Data Panel's Insert,
the row and its menu, activation and Press Pull refused, a file changed by another program:
the button and the row, Get Latest, save and open again, Open and a change saved there,
Break Link; 65 checks).

Still open: New Component > External (an empty component saved
as its own design) stays greyed.

Edit In Place (2026-12-22, `design_insert.start_in_place` / `write_back`, `edit_in_place_ui.py`):
right-click an inserted component > Edit In Place: its design's bodies come in with every step,
the component is active, a bar over the view has Finish Edit In Place (the changes go to that
design's file as a new version, every copy here follows) and Discard Changes; Ctrl+S saves both.
Everything the other design is made of comes in (components, bodies, sketches, planes,
parameters: `design_sync.copy_in`); what each property said is remembered, and only what differs
is written into the objects it came from (`put_back`), so parameters, other bodies, joints and
drawings there stay tied. New steps go over in their order, deleted ones go. Change Parameters
shows the other design's own parameters meanwhile (`parameters.container`). A step that uses
something of the design around (an edge of the neighbour) takes a fixed, hidden copy of it along.
Changed there meanwhile: both changes are kept; the same value on both sides: the one made here,
and it says so. Refused at the start only for a file that is missing, read-only or open with
changes not saved. Meanwhile no body or component of the design around goes into it or out of it,
and it is not copied, unlinked or saved as a copy half changed (each says why); with every body
in it deleted there is nothing to save, and Finish says so. The file is written beside itself, read again, then replaced; put back when
the save goes wrong. Joints and drawings of the other design are not shown while editing in
place; what is joined to a part that grew follows at Finish. Tests:
`external_components_check.py`, scenario `external_edit_in_place`.

## Part 3 (export-report, 2026-10-21): what an export leaves out, what an import skipped

Idea 2 of `docs/fission180/dev/cadcraft-lessons.md`, approved by Luca: never drop data
silently. After every export (File > Export, Save As DXF, 3D Print, Export Everything, a
drawing's Export PDF / DXF) a short card in the bottom right corner of the 3D view says what
the file does not keep, counted from this design ("Not kept in this file: the timeline (4
steps); 2 sketches; the colours of 1 body ..."); after Insert Mesh, Insert SVG / DXF and
Open / Insert STEP it says what did not come in. No card when nothing is lost; no pop-up;
the same line goes to the Report view. Fusion has no such message (this goes beyond it, as
CADCraft does); the wording is Fission 180's own.

Built in `src/Mod/Fission180/fission180/`: `export_report_core.py` (no FreeCAD: the rules per
format and the sentences, unit tested in `test_export_report_core.py`), `export_report.py`
(the counts from the real design, following each export path exactly; `losses(doc, objects,
fmt)` is the function the AI tools can call), `export_report_ui.py` (the card). Golden
models `export_report_design`, `export_report_sketch_dxf`, `export_report_imports` (each
claim proven by writing the file and reading it back, `golden/export_checks.py`); scenarios
`export_report`, `import_report`, and `drawing_export` checks the drawing DXF's message.

| File | What it does not keep (checked in FreeCAD 1.1.4) |
|---|---|
| Every 3D file | the timeline, sketches, construction planes / axes / points, parameters (values built in), joints, physical materials, cosmetic threads, decals and canvases; hidden bodies and surface bodies are not exported |
| STEP | written body by body (Export > Selected bodies, Export Everything, the AI's STEP export with the window open) it is flat: no components; File > Export of the whole design or a component keeps components, copies, body names and colours (colours with the window open; FreeCAD's headless writer has none); see-through looks come out opaque; a second body of the same name in a component is numbered; mesh bodies cannot go in |
| IGES | no components, no colours; the body names are in the file (other programs read them) but Fission 180's own reader brings them back as Body1, Body2 ...; mesh bodies cannot go in |
| STL | one mesh (several bodies merged: no names, no parts), no colours, no unit; curved faces become triangles |
| 3MF | names, unit and the colours of bodies and faces kept (how see-through too); no components; curved faces become triangles |
| OBJ | names kept (groups, in UTF-8: FreeCAD's writer wrote "Pi\xe8ce" for "Pièce", fixed by `export._utf8_obj_names`, files bug hunt 2026-12-18); no colours (no material file), no unit, no components |
| DXF / DWG of a sketch | dimensions, constraints, construction curves, points, projected curves that are only references (Project and Auto project make "defining" curves, which are written); flat in the sketch's own X and Y |
| Drawing DXF | dimensions and symbols as plain lines and text, curves that are not circles / arcs as short lines, hatching as separate lines, no named font; hidden views; the other sheets with Current Sheet |
| Drawing PDF | hidden views; the other sheets with Current Sheet |

Imports: Insert Mesh (open edges, edges shared by more than two triangles, flipped
triangles, a 3MF's several objects in one body, its colours, its own unit when it differs
from Unit Type), Insert DXF (entities FreeCAD's importer cannot read, from its own
statistics; texts / dimensions and points, which are not curves), Insert SVG (texts,
pictures), Open / Insert STEP and IGES (loose faces of a part that also has solids, loose
curves and points, loose faces sewn into surface bodies, shapes with errors: checked on the
first 300 faces of a file only, the check is slow on big parts).

## Sources (Part 1)

Autodesk's public help and support pages (read through search summaries on 2026-10-13; the
help site itself is not reachable from the build sandbox), community answers where the help
says nothing, and the Fusion API reference for defaults:

- Insert Mesh: help "MESH INSERT MESH" (Fusion-Mesh/files/MESH-INSERT-MESH.htm): Unit Type
  (centimeter, millimeter, meter, inch, foot), Flip Up Direction ("flips the direction of the Y
  and Z axes"), Center, Move to Ground, X / Y / Z and angle values, manipulators, "the contents
  of the file displays as a mesh body in the canvas and the Browser, in the Bodies folder of
  the active component", "A Mesh Base Feature displays in the Timeline"; support article "How
  to insert a mesh body into Fusion" (STL and OBJ are unitless); API `MeshUnits` enumeration
  (the unit order).
- Convert Mesh: help "MESH CONVERT TO SOLID": Operation Parametric ("a Convert Mesh feature
  displays in the Timeline") / Base Feature; Method Faceted ("individual faces on the mesh body
  to individual faces on the new solid"), Prismatic ("merges groups of faces in prismatic
  features into singular faces"), Organic (extension only); Autodesk blog "Converting a Mesh
  into a Solid Body in Autodesk Fusion".
- Insert canvas: help "Insert canvas (image)" (SLD-INSERT-CANVAS.htm) and "Canvas reference":
  Insert > Canvas, choose the image, select a face or plane; Canvas Opacity, Display Through
  ("lets the image show through objects that are in front of it"), Selectable, X Distance,
  Y Distance, Z Angle, Scale X, Scale Y, Scale Plane XY, Horizontal Flip, Vertical Flip;
  "Calibrate canvas (image)" (SLD-SCALE-CANVAS.htm): browser > Canvases > right-click the image
  > Calibrate, select two points, type the distance, Enter; Autodesk forum reply (QA engineer):
  the defaults became 50 % opacity and Display Through on; Autodesk engineer on the default
  size: the image is scaled "to the size of its target plane", approximate by design.
- Insert SVG: help "Add an SVG image" (SLD-INS-SVG.htm) and the Insert SVG reference: a planar
  face (or the active sketch), X / Y Distance ("positive Y moves geometry below the origin"),
  Z Angle, Scale, Horizontal / Vertical Flip; the geometry is fixed after OK (Product Design
  Online); forum threads on pixel units (96 px per inch).
- Insert DXF: help "Insert a DXF file" (SLD-INS-DXF.htm) and its reference: a planar face,
  Units ("if the DXF has no units information, the design's units are used"), Insert Mode
  Single Sketch / One Sketch per Layer, X / Y Distance, DXF Layers (all ticked), "the DXF
  origin is placed at the sketch origin", an active sketch is used in Single Sketch mode.
- Export: support article "How to export a CAD design from Fusion" (File > Export, Type,
  Location, Export) and "Supported file formats" (STEP, STL, 3MF, OBJ, IGES, SAT, SMT, F3D,
  DWG, DXF, FBX, USD); help "Save bodies in a component as 3MF, OBJ, or STL files" (Save As
  Mesh: Format 3MF / STL Binary / STL ASCII / OBJ, Unit Type, Structure One File / One File Per
  Body, Refinement Low / Medium / High / Custom, Surface Deviation, Normal Deviation, Maximum
  Edge Length, Aspect Ratio, Preview Mesh, Number of Triangles).
- 3D Print: help "3D print a design" (SLD-3D-PRINT.htm): Utilities > Make > 3D Print,
  Selection, Preparation Type Export (Manufacturing goes to the Manufacture workspace), Format,
  Refinement Settings, Send to 3D Print Utility; API `STLExportOptions` (the default
  refinement is Medium; Surface Deviation = the greatest distance between the true surface and
  the triangles, Normal Deviation = the greatest angle between neighbouring triangle normals).
- 3D Print to a slicer (Send to Slicer, 2026-10-18; help pages unreachable from the sandbox,
  read through search excerpts): help "3D print a design" (SLD-3D-PRINT.htm, and its French
  copy): Preparation Type Manufacturing / Export / Print Utility; Print Utility: "select the
  Application ... from the dropdown list of 3D print utilities that Fusion has found", else
  "select Custom" and specify the program's location. Support article "How to export an
  STL/3MF file from Fusion": untick Send to 3D Print Utility to save a file. Forums: Autodesk
  Community "Send 3d print to cura" (Cura is picked up when installed), "Recent update broke
  send to 3D Printer" and "Version Fusion 2.0.20256 print utility fails if target slicer is
  open" (FUS-171507: Bambu Studio, OrcaSlicer, PrusaSlicer got nothing while already open;
  Custom pointed at the .exe or a Windows shortcut works), "Send to 3D print utility always
  reverts to checked", "Save As Mesh - behaviour changed"; Bambu Lab forum "Can't send files
  from Fusion 360 anymore" (Custom = bambu-studio.exe). Install folders of the four slicers:
  their Windows installers' defaults (**from memory; Guess** where a version changes them).
- Fusion inserts STEP files through its Data Panel (upload, then Insert into Current Design,
  which opens a Move dialog) or opens them as a design: Fission 180 has no cloud panel, so
  **Insert STEP** picks the file at once (support article "How to insert a mesh body" for the
  Insert menu's shape; the components doc for where the bodies go, once components exist).

## What gets built

| Tool | Built as |
|---|---|
| Insert Mesh | a `Mesh::Feature` at document level (Fission180Type `InsertMesh`), its triangles in design units, Z up; Placement = the dialog's position and angles; `SourceFile`, `UnitType`, `FlipUp`, `UnitScale` remembered so the step can be edited without the file |
| Convert Mesh | a new body whose first step is Fission 180's `ConvertMesh` feature (`Source` = the mesh body, `Method`, `Parametric`, `Tolerance`); Parametric rebuilds from the mesh when it moves or changes, Base Feature keeps the solid it made |
| Insert STEP | the file as one component (`App::Part`) named after it, its products as nested components, each solid a `PartDesign::Body` (FreeCAD's `BaseFeature` step, marked `InsertSTEP`, its base `Part::Feature` inside the component), a repeated part as an instance (`instances.py`), its colours as a Fission 180 Appearance (per face when the part has several); read with FreeCAD's STEP reader in a hidden throw-away document (Part 2) |
| Insert SVG / DXF | sketch geometry (lines, circles, arcs, ellipses, splines) added to a sketch with a `Block` constraint each (fixed, green), made from FreeCAD's `importSVG` / `importDXF` run in a throw-away hidden document; the dialog's X / Y / angle / scale / flips are applied to the geometry itself (never OpenCASCADE's shape transform, which turns everything into B-splines) |
| Canvas | an `Image::ImagePlane` (Fission180Type `Canvas`, kept out of the timeline) with the picture inside the design file (FreeCAD's `ImageFile` keeps a copy), `PlaneFrame` = the plane it sits on, `BaseWidth` / `BaseHeight`, `ScaleX` / `ScaleY`, `XDistance`, `YDistance`, `ZAngle`, `FlipHorizontal`, `FlipVertical`, `CanvasOpacity`, `DisplayThrough`; opacity = the view's Transparency, Display Through = the image drawn as a Coin annotation (after everything else, no depth test), Selectable = the view's Selectable |
| Export (meshes) | FreeCAD's mesher with Surface Deviation (linear deflection, mm) and Normal Deviation (angular deflection); STL = one mesh (the union), 3MF and OBJ = one object per body with its name (the 3MF object names and unit are written by Fission 180, FreeCAD leaves them out) |
| Export (STEP / IGES) | a hidden throw-away document mirroring the components (Part 2), written by FreeCAD's `ImportGui.export` (names and colours); IGES with solids (OpenCASCADE's brep mode 1) |
| Export (DXF / DWG) | the sketch's or face's edges in its own 2D frame, written by FreeCAD's `importDXF`; DWG converted by FreeCAD's `importDWG.convertToDwg` when a converter is installed |
| Export Everything | `<design folder>/<name>-export/` with `<name>.step`, `.stl`, `.3mf`, `.obj` (Medium refinement), `.png` (the 3D view, 1600 x 1200) and `README.txt` saying what each file is |

## What the user does (and what Fission 180 does)

### Insert Mesh (INSERT > Insert Mesh; MESH tab > Insert Mesh)

| Fusion | Fission 180 |
|---|---|
| Pick an STL / OBJ / 3MF file | same (the system file dialog; the folder is remembered) |
| The mesh body appears at once in the Bodies folder, "Insert Mesh" in the timeline | same: the Bodies folder lists it with a mesh icon, named after the file; the timeline step is "Insert Mesh N" (its tooltip) shown with the file's name |
| Unit Type: Centimeter, Millimeter, Meter, Inch, Foot; Fusion starts at Centimeter (forum: STLs came in ten times too big until Millimeter was chosen) | same choices, same order; **Fission 180 starts at the design's unit** (Millimeter for a mm design), and a 3MF at the unit it names (`<model unit="inch">`: FreeCAD reads the numbers as they are, so a 3MF exported in inches came back 25.4 times too small; files bug hunt 2026-12-18, scenario `files_insert_3mf_unit`), a deliberate difference: slicer STLs are in mm, and the ten-times-too-big insert is a known Fusion annoyance (Luca to confirm he wants it this way); a change re-scales the triangles |
| Flip Up Direction: Y and Z swapped (a Y-up file turned Z-up) | same: 90 degrees about X, as a check box **(assumed: Fusion's is a button)** |
| Center: the box's middle to the origin; Move to Ground: the lowest point on Z = 0 | same |
| X / Y / Z Distance and Angle fields, manipulator arrows and turn handles, Reset | same: the Move manipulator (three arrows, three turn handles, drawn on top), the fields follow a drag and a drag follows the fields; turns are about the mesh's middle **(assumed)** |
| OK keeps the mesh body; Cancel removes it; Ctrl+Z / Ctrl+Y | same, one undo step |
| Edit Feature on the timeline step | timeline double-click opens the dialog again (unit, flip, position); Cancel puts everything back |
| the number of triangles | shown in the dialog with the size in mm and a note when the mesh is not watertight |

### Convert Mesh (MESH tab > Convert Mesh; right-click a mesh body in the browser)

| Fusion | Fission 180 |
|---|---|
| Body: a mesh body (click it) | same; the dialog waits with its box blue; a mesh body picked before the command, or the browser's right-click entry, fills it |
| Operation: Parametric / Base Feature | same (Parametric follows the mesh body: move the mesh, the solid follows, also after save and reopen) |
| Method: Faceted / Prismatic / Organic | Faceted (one flat face per triangle) and Prismatic (flat faces merged, round areas fitted with one true face each: a hole or boss a cylinder, a chamfer or countersink a cone, a dome a sphere, a round fillet on a turned edge a torus, with exact circles and lines where they meet; free-form areas stay small flat faces; a region that will not make a right face is given back to its triangles alone, the rest keeps its fitted faces; `mesh_fit_core.py` / `mesh_fit.py`, patch 0.1.0-beta.4.5.1) **(which surfaces Fusion's Prismatic fits beyond planes and cylinders is assumed from its help's "prismatic features"; not checked in Fusion)**; Organic: what Prismatic fits where the points lie exactly on it, and the free-form rest as smooth B-spline patches (`mesh_organic_core.py`) **(Fusion's Organic, an extension, makes one T-spline body; Fission 180's is B-spline patches joined along the mesh's own edges: a different construction, the same purpose)** |
| (big meshes) | the fitting of a mesh over 8,000 triangles shows a progress window with Cancel; Cancel keeps the flat faces **(Fission 180's)**; a ConvertMesh step saved before patch 0.1.0-beta.4.5.1 keeps its flat faces (`FitRound` off) |
| Live preview; the converted body in the Bodies folder, "Convert Mesh" in the timeline | same; the new body is named "<mesh> (solid)" and becomes the active body |
| A warning for big meshes | above 10 000 triangles the dialog says the conversion can take a while **(the limit is Fusion's; what it says is Fission 180's)** |
| Not watertight: cannot convert | the dialog says so and points at MESH > Repair; OK waits (2026-12-18: the conversion itself refuses too, where it made an invalid solid before, e.g. when the timeline rebuilds a step whose mesh was opened by a later edit) |
| A closed mesh that cuts itself (an STL of parts pushed into each other) | converted as the body it encloses: its crossings untangled by the exact mesh booleans first (`mesh_boolean_core.untangle`; before 2026-12-18 an invalid solid of both parts whole); one that still does not make a valid solid is refused ("its faces cross or fold": Repair, Rebuild) **(Guess: Fusion converts the solid you see)** |
| The mesh body afterwards | hidden (its eye off) **(assumed)**; Ctrl+Z shows it again |

### Insert STEP (INSERT > Insert STEP; File menu; Data Panel > Insert into Current Design)

| Fusion | Fission 180 |
|---|---|
| Upload the STEP to the Data Panel, then Insert into Current Design (the Initial Position dialog opens) | pick the file (STEP or IGES; or the Data Panel's uploaded file); the file comes in as one component named after it, in the active component; the Move dialog opens on it (Part 2) |
| The STEP's component structure, the parts' names, colours | same: nested components named after the products, Body1 ... in each, per-face colours kept; a part used twice comes in once plus a linked copy ("Wheel:2"); the timeline shows the components and "Insert STEP N" per body |
| A second insert of the same file | **(beta 3, vex)** the same file (same path, size and date) again: another occurrence of the first insert, linked ("two_parts:2"; parity/vex-assembly.md, section 3); a changed file or a copy elsewhere: "two_parts (2)" with its own components |
| Several files at once | **(Fission 180, beta 3 vex)** Insert STEP picks several files: one component per file, side by side, one undo step, then the Move dialog on all of them (parity/vex-assembly.md) |
| Ctrl+Z | the Move first, then the whole insert; Ctrl+Y brings them back with their colours |
| File > Open of a STEP / IGES file | a new design of the file (Part 2) |

### Insert SVG / Insert DXF (INSERT menu; File menu)

| Fusion | Fission 180 |
|---|---|
| Pick the file, then a planar face or plane (an active sketch is used) | same: the origin squares light up like Create Sketch, flat faces can be clicked; a sketch that is open gets the curves (the sketch is closed while the dialog runs and opened again on OK or Cancel) |
| The curves appear in a sketch; an SVG "centered on the sketch origin", a DXF's origin at the sketch origin | same (Part 2); Y of an SVG pointing down (as FreeCAD reads SVG and as Fusion's Y Distance says) |
| X Distance, Y Distance, Z Angle (SVG: positive clockwise), Scale Plane XY, Horizontal Flip, Vertical Flip, manipulators | the fields (live) and the manipulator on the plane: two arrows, a curved handle, a scale arrow, value boxes (Part 2) |
| DXF: Units (the file's, or a unit the file's numbers count in), Insert Mode Single Sketch / One Sketch per Layer, DXF Layers ticked | same; "As in the file" takes the unit the file declares ($INSUNITS), and the design's unit when it declares none, as Fusion's help says ("if the DXF has no units information, the design's units are used"; a unit-less file in an inch design came in 25.4 times too small: files bug hunt 2026-12-18, scenario `files_insert_dxf_inch`); per-layer sketches are named "<file> <layer>" |
| The geometry is fixed after OK | same: a Block constraint on every curve (green = fixed in Fission 180's sketches) |
| OK: the sketch is the active sketch | the sketch opens for editing (Finish Sketch, or E to extrude it) |
| Pixel SVGs come in small (96 px per inch) | same as FreeCAD reads them; Scale fixes it (Fusion users type 0.3528 or 96 in the same case) |
| FreeCAD's own DXF import dialog | kept off during the import (Fission 180's dialog holds the choices); the user's setting is put back |

### Canvas (INSERT > Canvas; browser > Canvases)

| Fusion | Fission 180 |
|---|---|
| Pick the image (PNG, JPEG, BMP, GIF, TIFF), then a face or plane | same |
| The image is sized "to the target plane" (approximate), centred on the face / plane origin | the longer side 1.3 x the design's longest dimension (the origin squares' size), 100 mm in an empty design, centred on the face's centre (a plane: its origin); the picture keeps its proportions |
| Canvas Opacity (50 %), Display Through (on), Selectable, Horizontal / Vertical Flip, X / Y Distance, Z Angle, Scale X / Y / Plane XY | same fields, same defaults; Display Through draws the image over everything in front of it; a flip turns the picture over (the image plane shows both sides) |
| Canvases folder in the browser, eye, rename, delete; not in the timeline | same **(not in the timeline: assumed)** |
| Right-click > Edit Canvas | same (also a double-click on the row); Cancel puts the values back |
| The manipulator at the picture's middle (move, turn, scale) | same in Canvas and Edit Canvas, with value boxes (Part 2) |
| Right-click > Calibrate: two points, the distance, Enter | same: the dialog says which point to click, draws the two points and the line, shows the picked distance in the field; type the real distance, Enter (or OK): the canvas scales about its centre **(about which point Fusion scales: assumed)**; the clicks land on screen pixels, so the result is within about 0.1 mm |
| Save, reopen: the canvas is there | same, the picture is inside the design file (FreeCAD keeps a copy); Display Through and opacity are put back when a design opens |

### Export (UTILITIES > MAKE > Export; File menu > Export)

| Fusion | Fission 180 |
|---|---|
| File > Export: Name, Type, Location, Export | the Export dialog: Export (Whole design / Selected bodies with a ticked list / A component), Type (STEP, IGES, STL Binary, STL ASCII, 3MF, OBJ, DXF, DWG), Sketch or face (DXF / DWG, with Use Selection), Name, Location (…), "Open the folder afterwards", Export (Part 2) |
| Mesh types from Save As Mesh: Unit Type, Structure One File / One File Per Body, Refinement Low / Medium / High / Custom, Surface Deviation, Normal Deviation, Number of Triangles | same rows (shown for mesh types; greyed for STEP); the count follows the refinement |
| Unit Type's first choice in Export / Save As Mesh: **to check in real Fusion** (no Autodesk source; Autodesk Community posts disagree: one says Save As Mesh starts on mm, another that it uses the units the design shows; Send to 3D Print Utility always writes mm) | Millimeter, whatever the design's unit (files bug hunt 2026-12-18: kept until Luca checks Fusion; Insert Mesh starts at the design's unit, 3D Print always sends millimetres) |
| Formats Fission 180 does not write | SMT, F3D, SketchUp, Inventor, SAT with curved faces (closed formats); DWG only through a free converter (Part 2) |
| A body with no solid | left out of the list; "Whole design" exports the shown bodies **(hidden bodies left out: assumed)**; mesh bodies are listed and written with their own triangles (STEP refuses them: `parity/mesh.md`) |

### 3D Print (UTILITIES > MAKE > 3D Print; File menu)

| Fusion | Fission 180 |
|---|---|
| Selection: bodies | the bodies list, ticked from the selection (else all shown bodies) |
| Preparation Type Export; Format 3MF / STL (Binary) / STL (ASCII) / OBJ | the formats (Manufacturing left out: no CAM) |
| Refinement Low / Medium / High / Custom with Surface Deviation, Normal Deviation (Maximum Edge Length, Aspect Ratio), Preview Mesh, Number of Triangles | Low = 0.127 mm / 30 deg, Medium = 0.0508 mm / 15 deg, High = 0.0254 mm / 10 deg **(the numbers Fusion shows for a mm design, from memory: thousandths of an inch; unconfirmed)**, Custom takes the two fields; Number of Triangles; no Maximum Edge Length / Aspect Ratio (FreeCAD's mesher has no such settings) and no Preview Mesh overlay (gaps) |
| Preparation Type Print Utility: Application = a drop-down of the 3D print utilities Fusion found on the computer, or Custom (then point it at the program); older versions: a "Send to 3D Print Utility" check box with the same list (sources below) | **Send to** drop-down (Send to Slicer, 2026-10-18): the slicers Fission 180 finds (PrusaSlicer, Bambu Studio, OrcaSlicer, UltiMaker Cura), then "Other... (pick the program)" (Fusion's Custom: choosing it opens the program picker; Program row with "…") and "Save file only" (Fusion's Export). One drop-down instead of Preparation Type + Application: same choices, parity level B |
| How Fusion finds the utilities (not documented) | **(Fission 180's own rules)** Windows: Program Files, Program Files (x86), `%LOCALAPPDATA%\Programs` (`Prusa3D\PrusaSlicer\prusa-slicer.exe`, `Bambu Studio\bambu-studio.exe`, `OrcaSlicer\orca-slicer.exe`, the newest `UltiMaker Cura <version>\UltiMaker-Cura.exe`); Linux: the PATH, Flatpak (`/var/lib/flatpak/exports/bin`, `~/.local/share/flatpak/exports/bin`), AppImages in `~/Applications`, `~/Downloads`, `~/bin`; macOS: `/Applications/*.app`. No registry, nothing started. `slicer_core.py` |
| Nothing found | **(Fission 180's own)** the dialog says plainly that no slicer was found and offers Other... and Save file only (it starts at Save file only); OK on Other... without a program says so and writes nothing |
| OK with a utility: the file goes to the slicer (forum users: Fusion hands it an STL / 3MF; a slicer already running sometimes got an empty plate, Autodesk ticket FUS-171507) | OK writes the file to Fission 180's temporary print folder (files older than 7 days cleaned up) and starts the slicer with the file's path as its argument (detached: Fission 180 carries on). A Windows shortcut (.lnk) or batch file is started the way a double click does (`cmd /c start`), a macOS .app with `open -a` |
| The file the slicer gets | one object per body named after the body, placed as in the design; **always millimetres when sending** (Unit Type greyed at Millimeter: slicers work in mm and an STL has no unit; 3MF says `unit="millimeter"`). Named after the body for one body, after the design for several |
| (Fusion has no such option: Guess) | **Also save a copy next to the design** (Fission 180's own, Luca's request): the same file beside the design file (or the last export folder for an unsaved design); never overwrites (`name-2.3mf`...), since slicers save their projects as .3mf too |
| Fusion remembers the utility (forum: "Send to 3D Print Utility always reverts to checked"; after 2.0.20256 the Preparation Type was not remembered for some users) | Send to, the Other program, Format and Save a copy are remembered on OK (Cancel keeps the old ones) and shown on **Preferences > 3D Print** (Fission 180's own page: Send to, Program (Other), Format, Also save a copy; it also lists the slicers found) |
| Save file only (Export) | OK asks where to save (the Unit Type chosen is used) and opens the folder |

### Export Everything (UTILITIES > MAKE; File menu)

Luca's ownership guarantee (outline 5.6): one command writes the whole design to open formats.
Beside a saved design `Bracket.FCStd` it makes `Bracket-export/` with `Bracket.step`,
`Bracket.stl`, `Bracket.3mf`, `Bracket.obj`, `Bracket.png` and `README.txt`, then opens the
folder. A design never saved asks for a folder first. An empty design says there is nothing to
export. Fusion has no such command (its nearest is File > Export, one format at a time).

## Known gaps (never faked: listed here)

| Fusion behaviour | Why not (yet) |
|---|---|
| Insert McMaster-Carr | needs McMaster's online catalogue in the program (Fission 180 is offline): a downloaded STEP goes in with Insert Catalogue Part or Insert STEP and can be kept in My Library ([my-library.md](../my-library.md)); standard hardware: INSERT > Hardware... (parity/hardware.md). Derive, Decal, Insert Component: their own docs (parity/misc.md, Part 2) |
| Convert Mesh "Organic" as one T-spline body | FreeCAD has no T-splines: Organic makes B-spline patches (Fission 180's own fitting), one per smooth area that faces one way |
| Export: SMT, F3D, SAT with curved faces; DWG without a converter | closed formats; DWG needs the ODA File Converter, LibreDWG or QCAD installed (untested here with the real ones) |
| 3D Print: Maximum Edge Length, Aspect Ratio, Preview Mesh overlay, Manufacturing preparation | FreeCAD's mesher has no edge length / aspect settings; no CAM |
| 3D Print: utilities Fusion lists that Fission 180 does not look for (PreForm, Meshmixer, Print Studio...) and slicers beyond the four (Creality Print, Elegoo, SuperSlicer...) | pick them with Other...; more can be added to `slicer_core.SLICERS` (one entry each) |
| A slicer that is already open getting the file | up to the slicer (PrusaSlicer / OrcaSlicer / Bambu Studio open a second window or hand the file to the open one, depending on their own "single instance" setting); untested with the real programs, only with stand-ins |
| The exact refinement numbers of Low / Medium / High | from memory of Fusion's dialog, to confirm |
| An inserted mesh in the timeline rolls back with the marker | mesh bodies sit outside the PartDesign bodies, so the history marker never hides them |
| Canvas: "Render as" options | not built (rendering is out of scope) |
| FreeCAD's SVG importer skips text and gradients; a `<circle>` with stroke attributes came in at twice its position in one FreeCAD build | FreeCAD's importer; the fixture avoids stroke attributes, real files may need a path-based circle |


## Partdown designs (track partdown): text files that come in with their timeline

Partdown is a text format for parametric CAD: a design is a few files, `*.part` and
`*.asm` (often with `.txt` behind it), each with `partdown 2` or `partdown 3` as its first line. Fusion has no such
import; Fission 180 follows its own paths for STEP files. The plan of the work: `dev/briefs/partdown.md`.

| Way in | What happens |
|---|---|
| File > Open; a file, a `.zip` or a folder dropped on the window | a new, unsaved design named after the Partdown design: a component for each part, sketches and features in the timeline, parameters, copies, mirror images, joints. One file is enough: the files it uses are read from beside it |
| INSERT > Insert STEP (the picker's second kind of file); Data Panel > Insert into Current Design | into the open design, as one component inside the active one; the Move dialog places it |
| Data Panel: Upload, or a file, `.zip` or folder dropped on the panel | one card, `<name>.partdown.zip`, with only the design's own files in it; double-click opens it |
| Right-click the design, or a component that came from Partdown > Update from Partdown... (also the command `Fission180_UpdatePartdown`) | the changed files (folder, `.zip` or one file) into the design they were imported to: see below |
| The AI tool `import_partdown` | the same from text (`files`), so that an AI app that cannot reach this computer's disk can send a design; in several calls when it is long; `dry_run` says what would come in |

- Any other `.txt`, `.zip` or folder is treated as before: the first line decides.
- Lines that cannot be converted are listed with file, line and reason **before** anything is built (OK /
  Cancel). A part stops before such a line and is marked unfinished; the others come in whole.
- A small window says how far the build is. Cancel, Esc or an error leaves the design as it was; Undo takes
  a finished import out in one step.
- An open command or sketch is finished first, as every command does; when that is not possible, nothing is
  opened and the reason is said.

**Update from Partdown.** The new files are compared with the ones the design was made of, and with the
design as it is now:

- What only the file changed comes in: numbers, points of a curve, steps, parts, copies and joints, new and
  removed ones too.
- What only you changed stays, and so do your own sketches, features, bodies and joints.
- What both changed is asked: a list with "Mine" and "The file's", both with their value; it starts at
  "Mine". It is not asked again until one of the two changes.
- A window lists all of it before anything happens. OK is one undo step; Cancel, there or in the window that
  says how far it is, leaves the design as it was.
- A step that is not in the file any more, with something of yours standing on it, stays, and that is said.
  A part that you built on further gets the file's new numbers, but not its new or removed steps: that is
  said as well.
- Several imports in one design are updated one by one: right-click the component of the one you mean.
- The files it was made of are kept in the design, so this also works after saving and reopening, and for a
  design from someone else.

## Wave 7 (2026-11-11): USDZ, Save As Mesh, file dialogs (`sf/book-shell`)

| Fusion | Source | Fission 180 |
|---|---|---|
| File > Export, Type **USDZ**: the design for AR viewers (iOS AR Quick Look). Component names must be plain ASCII. | Autodesk blog "How to View Your Fusion 360 Designs in AR with USDz File Format" (May 2021 release) | **Export > Type USDZ** (`export_usd.py`, no USD library): a zip that is not compressed, files aligned to 64 bytes, its first file a USD text layer (`design.usda`) with one Mesh per body (per colour for a body with painted faces) and a `UsdPreviewSurface` material per colour (colour, opacity). Written in **metres, Y up** whatever the Unit Type, so the part stands on the table at its real size. Any name is taken (the prim gets a safe name, the body's own name is kept beside it). Checked with Pixar's own library (usd-core 26.11: the stage opens, the meshes and their materials are found, its 30 validators report nothing) and read back by `export_usd.read_usdz`. Not written: textures (decals), the component tree (bodies are flat), physical materials. Refinement applies (Low / Medium / High / Custom). |
| Right-click a body or component > **Save As Mesh**: Format (3MF, STL Binary, STL ASCII, OBJ), Unit Type, Structure (One File / One File Per Body), Refinement and its options, Number of Triangles, **Send to 3D Print Utility** + Print Utility. | Autodesk help "Save bodies in a component as 3MF, OBJ, or STL files"; All3DP; Forum ("reselect Send to 3D Print Utility") | `export_ui.SaveAsMeshDialog` (it was the general Export dialog with 3MF chosen): the same rows; **Send to 3D Print Utility** ticked hands the mesh to the slicer chosen under Print Utility (the code of 3D Print), unticked it asks where to save ("Pink Box.3mf" in the design's folder). A component's file is in the component's own coordinates. It does not change what 3D Print remembers. |
| File dialogs open in the project. | Book | Export, Save As DXF, Insert and 3D Print's save dialog start in the design's folder, then the last folder used, then the folder open in the Data Panel, then the project folder (`versions_ui.start_folder`); never just the home folder. |
| Insert SVG asks nothing about pixels per inch. | Guess | FreeCAD's importer asked "not produced by Inkscape... 96 dpi?" in a white-on-white box: answered 96 (the SVG standard's) without showing it (`insert._svg_question_off`). |
| Lengths read the design's units. | | The Insert dialogs' notes, the flat pattern's browser row and Refinement's Surface Deviation read inches in an inch design. Throw-away documents of imports and exports take the design's units as they are made. |

Tests: `book_shell_ribbon` (H: USDZ through the Export dialog, read back; I: Save As Mesh),
`book_shell_dialogs` (F: Insert SVG), `exchange2_export` P7, unit tests `test_book_shell.py`
(`UsdzTest`).

## Parity round (2026-12-22): FBX, USD, SAT, DWG, Fission 180's own DXF reader (`parity/files`)

| Fusion | Source | Fission 180 |
|---|---|---|
| FBX, SAT and DXF / DWG are among the files Fusion takes and writes; USDZ is written | Autodesk (export list above; "Supported file formats") | File > Open and Insert Mesh take .fbx (7 and newer), .usdz, .usda, .usdc, .usd at the unit and up axis the file names; Export writes FBX, USDZ, USDA. That Fusion also reads USD: **not confirmed**, taken anyway |
| DWG | Autodesk (same) | Insert DXF takes .dwg, Export writes it, both through a free converter (`dwg.py`); without one a window says why and helps to get it (`dwg_ui.py`) |
| A mirrored shape in a DXF stands where the other program shows it | the DXF Reference (extrusion direction) | `dxf_read_core.py` reads DXF now, FreeCAD's reader only when it cannot: mirrored arcs, polylines and blocks, blocks without a name, block arrays, each block once, DOS code pages, binary files |
| An SVG's size | the SVG standard (96 pixels to the inch) | `width="100%"` counts in pixels (it was 100 mm to the percent), cm are cm |
| What an SVG draws | the SVG standard | `svg_tidy.py` puts right what FreeCAD's reader gets wrong before it reads (2026-12-22): arc flags written together (the drawing came in empty); clip paths, masks, patterns, markers, symbols and hidden parts came in as curves; a symbol or an SVG inside the SVG had the wrong size and place; a link's transform was lost; corners rounder than half the rectangle folded over; only a width or only a height gave another scale. Of a style sheet, only rules on a tag, a class or an id are looked at for what is hidden. That Fusion treats each of these the same way: **not confirmed**. Test: `insert_svg_check` (59 drawings with hand-worked sizes) |

Tests: `test_exchange_formats_core`, `test_dxf_read_core`, `test_dwg`, `exchange_formats_check`,
`real_files_check` (files of Blender, Pixar's USD, ezdxf, lib3mf, trimesh, OCCT), `exchange_dwg`.
