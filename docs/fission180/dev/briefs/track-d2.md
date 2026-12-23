# Track D, second version: tables that are filled in outside, made in one go, and checked (spec, 2026-12-23)

The first version (`track-d.md`, `../tracks/d.md`) proved the table. This one makes a big table bearable. No new library:
Python's own `csv`, `zipfile` and `xml` write and read the files.

## 1. The table to and from a spreadsheet

- **Do**: Configuration Table > Spreadsheet > Export (CSV or XLSX), change it in Excel, LibreOffice or Google Sheets, Import.
- **Get**: a list first: what changes (configuration, column, old, new), what is new, what is renamed, what cannot be read
  (line, configuration, column, the reason). Import does the readable part as one undo step; the rest stays as it was.
- **The sheet**: a line per configuration, a column per aspect, theme tables spelled out (a theme's value stands in every
  line that uses it; on the way back equal lines share a theme again). The unit is in the heading ("length (mm)"), so that a
  size is a number to calculate with; a formula or another unit is a text ("width / 2", "3 in"). Last column "ID": a renamed
  line is known by it.
- Configurations that are not in the file stay, unless "Delete the ones that are not in the file" is ticked. Columns that are
  not in the file stay as they are. A heading the table does not have is said, never guessed.
- Said, not guessed: a size a spreadsheet turned into a date, "#REF!", "1,000", a formula with no saved result.

## 2. Rows made for you

- **Do**: Configuration Table > Add Series: a column with a range (50 to 200, step 25) or a list (PLA, Steel), a second one if
  wanted, a pattern for the names (`Arm {length} {material}`).
- **Get**: before OK the count, the names and values; then all rows, one undo step. A row that is there already with the same
  values is not made twice, and that is said. At most 500 at a time.

## 3. The missing columns

A joint's limits and its position, a hole's and a thread's size (from the same lists as their dialogs), the words of a
sketch's text. A component's own active row is a column since the first version ("Insert"); here it is only tested deeper.

## 4. Check all rows

- **Do**: Configuration Table > Check All. The design stays free to work on; Stop ends it.
- **Get**: for each row: OK or the step that fails with its reason, volume, mass, size. It is worked out in a second FreeCAD
  without a window, on a copy of the design as it is now (where no second program can run: here, row by row between clicks).
  A change of the design marks the list as out of date.

## 5. A damaged table repaired

- **Do**: a design whose table cannot be read offers Repair, with a list of what is kept and what is lost, before anything is
  written. One undo step. A table of a newer Fission 180 is never "repaired": it is not damaged.

## Everywhere

Window, AI connector tool, tips, undo, save and reopen, headless tests against numbers worked out by hand or by a second reader
(the XLSX is also read by a second program, LibreOffice or openpyxl, in the sandbox, not in the program).

## Left out

Results of a simulation per row, lattice columns, pictures per row (track "together"). Fusion's own file format. Google
Sheets directly.

## Guesses

Fusion's own names for these entries could not be checked; the sheet's layout is ours.
