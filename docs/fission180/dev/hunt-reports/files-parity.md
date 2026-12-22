# Files parity: Data Panel folders, Get Latest, Close All, FBX / USD / SAT, DWG, decals, exchange

Branch `parity/files`, 2026-12-22 (the parity round, `docs/fission180/dev/parity-brief.md`).

## Next

1. G-38, G-65, G-32, G-33, G-60: done (see Built).
2. Exchange with real files of other programs, sizes and units: in progress.
3. Then: merge origin/develop, gap rows and parity docs, all suites of the area again.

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
  at the new radius. A deleted face still turns the decal red. Checks: `decal_follow_check` (7 of its 15
  checks fail on the old code), `decal_copies_scale` 3 - 5. A design saved before has the face's name
  only once its decal was computed again: its first such change can still turn the decal red.

## Fixed

- Export > DWG wrote its helper DXF beside the DWG and left it there, over a DXF of that name.
- A DWG converter that hung stopped Fission 180 for good (now 3 minutes, then said).
- The Out-of-Date button's Get Latest left out bodies made in the other design since.

## Closed already

- G-38, Move / Copy of whole folders: right-click a folder > Move... / Copy... was there since wave 7
  (`data_panel_ui._moved_or_copied`, `versions_ui.move_folder`; scenario `book_shell_data_panel` G).
- G-65, export of USDZ: there since wave 7 (`export_usd.py`).
