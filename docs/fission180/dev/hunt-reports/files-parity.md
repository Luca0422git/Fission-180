# Files parity: Data Panel folders, Get Latest, Close All, FBX / USD / SAT, DWG, decals, exchange

Branch `parity/files`, 2026-12-22 (the parity round, `docs/fission180/dev/parity-brief.md`).

## Next

The whole list is done. What is left needs something this sandbox does not have, or a decision:

1. DWG with a real converter (ODA File Converter, LibreDWG): only stand-in programs were run.
2. SAT with curved faces: needs the ACIS 7.0 "SAT Save File Format" chapter (scribd.com and paulbourke.net
   are blocked here), then cones, spheres, tori, ellipses and splines in `sat_core.py`.

## Built

- **Get Latest for one reference** (G-38). The Out-of-Date button's menu lists every out-of-date
  design and Derive by itself ("Get Latest: Wheel") and has Get All Latest, as Fusion does
  (Autodesk help, "Update components in an assembly": Get Latest on one component, Get All Latest in
  the application bar). With one reference the menu stays as it was. Taken from this menu it is now one
  undo step, and a body made or deleted in the other design comes or goes (before, only the browser's
  Get Latest did that). Check: `files_references_close` 1, 2.
- **Close All** (G-38): `Fission180_CloseAll` (Command Search), right-click a design's tab > Close,
  Close Others, Close All; FreeCAD's own File > Close All runs it too. Each design closes as its own tab
  does (a version by itself, or Fission 180's Save / Don't Save / Cancel), never FreeCAD's question;
  Cancel stops and the rest stays open. Check: `files_references_close` 4 - 6.
- **A folder card dragged onto a folder card** moves there with its designs. Check:
  `files_references_close` 3, `test_data_panel_core`.

- **FBX in and out** (G-65; `fbx_core.py`, no Autodesk library): File > Open and Insert Mesh read binary
  and text FBX 7 and newer (every mesh where it stands, the file's unit and up axis, mirrored parts
  right side out); Export writes FBX with the bodies' names and colours, in the Unit Type chosen.
  Checked with Blender 5.3 (four of its export settings read, ours opened there) and assimp.
- **USD in** (G-65; `usd_core.py`, `usd_crate_core.py`): .usdz, .usda, .usdc and .usd, with references,
  payloads, variants, hidden parts, units and axes; shapes that are no meshes are left out and said.
  **USDA out** beside USDZ. Checked against Pixar's library and Blender.
- **SAT in and out for bodies with flat faces** (G-65; `sat_core.py`, `sat_shapes.py`). Only that much of
  ACIS is openly described (ezdxf, MIT). A body with a curved face is refused by name, with the advice
  to use STEP; nothing is guessed. Read back by ezdxf; its real 4.0 and 7.0 bodies read here.
  Checks for the three: `test_exchange_formats_core`, `exchange_formats_check` (real FreeCAD).
- **DWG** (G-32; `dwg.py`, `dwg_ui.py`): Insert DXF takes DWG files, Export writes them, through the ODA
  File Converter, LibreDWG or QCAD. Without one a window says why, where to get it (buttons to the pages),
  and Choose the Program / Try Again go on with the file. Checks: `test_dwg`, `exchange_dwg`.
- **A value box on the decal's scale arrow** (G-33): the width factor; the height keeps its proportion.
  Sums and parameters work; a value that is none is refused and Enter does not close the dialog with it.
  Check: `decal_copies_scale` 2.
- **Decals on copies of a component** (G-60): the browser lists the decal under every copy (one decal,
  many rows, each opens Edit Decal); a face clicked on a copy puts it on the component's own face, so
  every copy has it. **A face that moves and changes shape in one step keeps its decal** (found by the
  face's name in the design's history): in the middle stays in the middle, on a cylinder the same side
  at the new radius. A deleted face still turns the decal red. Checks: `decal_follow_check` (six of its
  first 15 checks failed on the old code, and the copies' part could not run there), `decal_copies_scale` 3 - 5. A design saved before has the face's name
  only once its decal was computed again: its first such change can still turn the decal red.
- **Fission 180's own DXF reader** (`dxf_read_core.py`), found by the exchange tests; see Fixed.

## Fixed

Found with files of other programs (62 DXFs from the packages of ezdxf and build123d, 16 made with ezdxf; each size
compared with ezdxf's):

- **DXF: a mirrored circle, arc, polyline or block landed on the wrong side** (AutoCAD's Mirror leaves an
  extrusion direction that FreeCAD's reader does not look at): silently wrong geometry.
- **DXF: every block came in twice**, once more at the origin as it is defined; blocks without a name of
  their own (`*U7`, every dynamic block) were left out without a word; of a block array only one came.
- DXF: files with a DOS code page (`dos850`) were refused as damaged. Mils and microinches counted 1000 times
  too big. Checks for these: `test_dxf_read_core`, `real_files_check`. FreeCAD's reader is still used when
  ours cannot make sense of a file.
- **SVG with width="100%"** (most of the web's) came in 100 times too big; lengths in cm 100 times too small.
  `real_files_check` svg.

- Export > DWG wrote its helper DXF beside the DWG and left it there, over a DXF of that name.
- A DWG converter that hung stopped Fission 180 for good (now 3 minutes, then said).
- The Out-of-Date button's Get Latest left out bodies made in the other design since.

## Closed already

- G-38, Move / Copy of whole folders: right-click a folder > Move... / Copy... was there since wave 7
  (`data_panel_ui._moved_or_copied`, `versions_ui.move_folder`; scenario `book_shell_data_panel` G).
- G-65, export of USDZ: there since wave 7 (`export_usd.py`).

## Exchange with other programs: what was compared

In (size, volume, unit): STEP in mm, cm, m and inches, IGES in mm, m and inches with and without solids, STEP
files of build123d's documentation; STL (binary, text), OBJ, 3MF by trimesh, Blender, lib3mf (inches,
copies of an object); FBX and USD by Blender and Pixar's library; 78 DXFs; SVG by Inkscape and by hand.
After the fixes what differs is only what is no curve: the size of texts, the frames round
them, the width of thick polylines (4 DXFs); an SVG of an old Inkscape counts 90 pixels to the inch, rightly.
Out, read by the other program: STEP and IGES (OCCT of CadQuery), STL, OBJ, 3MF in mm and inches (trimesh; lib3mf
in strict mode: no warning, the bodies' names there), DXF of a face (ezdxf, no audit error), FBX (Blender,
assimp), USDA and USDZ (Pixar's library), SAT (ezdxf). All at the right size.
The STEP and IGES files all come from OpenCASCADE, the kernel FreeCAD uses too: files of SolidWorks or Fusion
themselves were not at hand.

## Not done, not confirmed

- SAT with curved faces, SAB, SMT, SketchUp, Inventor: closed formats (G-65 stays open for SAT's curves).
- No real DWG converter was run (see Next). ODA's page is opened by its address as of today, not visited here.
- That Fusion reads USD, and that its document tabs have a Close All: not confirmed (no source found).
  Dragging a folder in Fusion's Data Panel: its help only knows Move, on the web page; built anyway.
- Old FBX (version 6, before 2011) is refused with the advice to save it as FBX 7.
- FBX and USD come in as one mesh body, like OBJ and 3MF: names, colours and animation do not come in (said).

## Tests run

Unit suite, whole, once: `Ran 7071 tests in 3396.804s`, `FAILED (failures=6, skipped=24)`. Of the six:

- four are `test_ai_docs_contract`: the generated AI documents, not committed here on purpose. With
  `make_ai_docs.py` run they passed (tried, then put back; the texts changed no more since).
- `test_insert_damaged_freecad`: our new DXF reader took a file cut off after two thirds without a word.
  Fixed (a DXF without its end is refused), with a check in `test_dxf_read_core`.
- `test_layout_items_source`: a layout call in `dwg_ui.py`. Fixed.

After the two fixes these ran again, not the whole suite: `test_dxf_read_core`, `test_layout_items_source`,
`test_insert_damaged_freecad`, `test_real_files_freecad`, `test_exchange_formats_freecad`,
`test_decal_follow_freecad`, `test_big_part_speed_freecad`: `Ran 20 tests in 68.759s`, `OK`.
`test_big_part_speed_freecad` ("the rims of 176 holes", 25 s allowed) failed twice on this machine before
(28.6 s here, 26.7 s on `origin/develop` too): near its limit, not this branch's.

Golden models: `{'pass': 720, 'xfail': 2}`, all passed. Headless: `6 parts, 178 checks, 0 failed`,
`15 checks, 0 failed`, `71 parts, 0 failed`, all passed (both before the two fixes).

GUI scenarios, all passed. Again after the two fixes: exchange_dwg (17), files_insert_dxf_inch (12),
import_report (39), insert_dxf (35). Before them:

    book_shell_data_panel 99, data_panel_fusion 61, exchange_get_latest 65, files_references_close 24,
    files_save_safe 26, polish2_data_panel 39, versions_save 69, ai_drawing_part 67,
    book_drawings_export 83, book_shell_ribbon 76, cloud_place 46, drawing_close 37, files_open_mesh 22,
    sketch_close_design 23, decal_copies_scale 29, fixdecal_face_change 104, fixdecal_reopen 75,
    fixdecal_body_move 132, fixdecal_face_gone 61, fixdecal_joints 89, exchange2_step_open 80,
    files_insert_3mf_unit 10, insert_mesh 65, insert_reopen 25, exchange2_export 89,
    exchange2_step_insert 76, export_formats 54, insert_svg 38; earlier on the branch: misc_decal 54,
    fixdecal_components 134, polish2_versions 67

`book_drawings_export` was changed: its stand-in converter now notes where its input was beside itself, since
the DWG is made in a folder that is deleted. `exchange2_step_open` P6 now opens a SAT with a cylinder.

## Change list

- Out-of-Date button: get the latest of one inserted design, or of all.
- Right-click a design's tab: Close, Close Others, Close All. Close All asks the way closing one tab does.
- Drag a folder onto another folder in the Data Panel to move it.
- Open and insert FBX and USD files (.fbx, .usdz, .usda, .usdc), and SAT files with flat faces.
- Export FBX, USDA and (flat faces only) SAT.
- Insert DXF takes DWG files, and Export writes DWG, once a free converter is installed; Fission 180 tells you
  which one and finds it.
- Exporting DWG no longer replaces a DXF of the same name.
- DXF: mirrored shapes are on the right side; blocks come in once, none is missing; old DOS files open.
- SVG files made for the web come in at their real size.
- Decal: type the scale on its arrow; the decal is listed under every copy of its component; it stays on its
  face when the face moves and changes size at once.

For the parent: regenerate `src/Mod/Fission180/docs/ai/` (`tools/fission180/make_ai_docs.py`: three files change,
the four `test_ai_docs_contract` failures are that) and `parity-checklist.md`. Lesson: FreeCAD's compiled
importers are worth a check against another program's file of the same thing; round trips never showed these.
