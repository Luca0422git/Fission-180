# Files parity: Data Panel folders, Get Latest, Close All, FBX / USD / SAT, DWG, decals, exchange

Branch `parity/files`, 2026-12-22 (the parity round, `docs/fission180/dev/parity-brief.md`).

## Next

1. G-38: done (see Built). 
2. G-65: FBX, USD (usda / usdz / usdc), SAT: in progress. Cores without FreeCAD first
   (`fbx_core.py`, `usd_read_core.py`, `sat_core.py`), then Insert Mesh / Open / Export.
3. G-32 DWG. 4. G-33 decal value box. 5. G-60 decals on copies, faces that change and move.
6. Exchange with real files of other programs, sizes and units.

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

## Closed already

- G-38, Move / Copy of whole folders: right-click a folder > Move... / Copy... was there since wave 7
  (`data_panel_ui._moved_or_copied`, `versions_ui.move_folder`; scenario `book_shell_data_panel` G).
- G-65, export of USDZ: there since wave 7 (`export_usd.py`).
