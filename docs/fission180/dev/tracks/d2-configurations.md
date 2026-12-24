# Track D, second version: big tables made easy

Branch `track/d2-configurations`, 2026-12-23, built on `track/d-configurations` (`d.md`). For Luca, to decide whether it goes in.

**In one line:** a configuration table can now be filled in with Excel, made in one go, checked as a whole and repaired, and
it can switch joints, hole and thread sizes and engraved words too.

## What is new, and how it is proved

| What | Proof (never what the program said before) |
|---|---|
| **Spreadsheet**: the table to XLSX or CSV and back. First a list: what changes, what is new, what cannot be read (line, column, reason) | Our file opened by LibreOffice and openpyxl, LibreOffice's file read by us, nothing changed on the way; volumes by hand after an import; undo, redo, save, inches, German CSV files |
| **Add Series**: 50 to 200 in steps of 25, a list, every combination of two columns, names like `Arm {length} {material}`, the count before you press Add | 7 lengths and 3 x 2 combinations, each volume by hand; 500 rows in 0.4 s |
| **New columns**: a joint's limits and where it stands, a hole's size, a thread's size, the words of a sketch's text | Where the arm stands; drills by ISO 2306, screw holes by ISO 273, heads by DIN 974-1, cylinders by hand; the same thread and letters made fresh |
| **Check All**: every row built aside while you go on working: which step fails and why, volume, mass, size | Volume, mass and size by hand; its program killed in the middle: that row is named, the rest is done, nothing is left on the disk |
| **Repair** of a damaged table: what is kept and what is lost is shown first | A table cut off at every 7th letter and damaged at random 400 times: never a crash, always a table that opens |

"A component's own active row" was a column already (**Insert**). It is tested deeper now: in a sub-component, and two designs deep.
Each has an AI tool, undo, save and reopen. 477 new checks run in FreeCAD without a window, 28 in the window; the first version's all still pass.

## Repaired on the way (older faults)

1. **A STEP file showed a turned component as before the turn.** Export Configurations, Export Everything and an AI's export of
   chosen bodies wrote a body where it stood in its component, without the joint's or Move's turn, and said nothing.
   Right now with the window and without it. (`export.py`, its own commit.)
2. A white bar stood beside the table's last column after a change.
3. A cell picked from a list could take the list's first entry when its own value was not in the list.

## What does not work, or not fully

- **CSV loses things a spreadsheet changes by itself**: a part number 007 comes back as 7. The list shows it. XLSX keeps it.
- Theme tables are spelled out in the sheet (each line has the values). Their names and the order of rows are not read from it.
- A joint's place is a number, not a formula. Planar, pin-slot and ball joints have no limits, as in their own dialog.
- A hole can only take sizes of its own standard and kind (metric stays metric, tapped stays tapped).
- A repaired cell whose value was lost has the design's value now. It is listed, but you have to put the right one in.
- Never tried: Windows, a headset, real Excel, Google Sheets. On a Quest, Check All works row by row between clicks.
- 0.1.0-beta.5.0 does not know the new columns. It works with the others and keeps the new ones untouched (this said before
  that it refuses such a table: wrong, it damaged one value; repaired in the upgrade check).

## Decided without asking

- Rows that are not in the file stay, unless you tick "Delete". A new row with a cell that cannot be read is not added at all.
- If the import would break the row you are looking at, nothing is imported, and it says why.
- A joint that only a limit pushed aside goes back when you leave that row.
- A screw hole's head follows the size's table; one you typed yourself stands in the cell ("M6; head 12 x 6.5").
- A series leaves out rows the table has already, and says which. At most 500 at a time.
- The damaged text stays hidden in the design after a repair. Fusion's names for these buttons could not be checked.

## For whoever joins the branches

`configurations.py`, `configurations_core.py` and `configurations_ui.py` have small insertions; the rest is in new files
(`configurations_sheet`, `_series`, `_more`, `_rows`, `_repair`, `sheet_files`). No library, no ribbon entry, no look picture.

## Look at it in five minutes

1. New design. MODIFY > **Change Parameters**: `length` = 60 mm. A sketch rectangle `length` x 40, **Extrude** 10 mm.
2. CONFIGURE > **Create Configured Design**, **Configure...**, tick `length`, OK.
3. **Add Series...**: From 50, To 200, Step 25, Name `Arm {length}`. It says 7 new ones. Press **Add 7**.
4. **Spreadsheet** > Export, open the file, change a length, type `abc` in another, save. **Spreadsheet** > Import: the list
   names both. Press **Import**. Ctrl+Z takes it back.
5. Give one row the length `3 mm - 3 mm`. **Check All**: that row has a warning sign and the reason, the others their weight.
