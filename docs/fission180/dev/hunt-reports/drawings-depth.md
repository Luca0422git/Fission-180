# Drawings in depth (parity/drawings, started 2026-12-22)

## Next

1. What comes out: PDF, DXF, SVG, CSV, print against the sheet.
2. Golden models and every drawing scenario once on the final code; report to the parent session.

## Sources

Autodesk's help pages do not open from this container (its network does not allow
help.autodesk.com), so they were read through search excerpts of: Document Settings reference
(DWG-REF-DOCUMENT-SETTINGS), Preferences reference (DWG-REF-PREFERENCES), Override dimension
settings (GUID-158FA8F2), Edit Drawing View (DRAWINGS-VIEW-EDIT-CMD), Insert an image into a title
block (GUID-B4BC813B), and the support article on showing metric and imperial units together.
What no excerpt says is marked "unconfirmed".

## What differs from what Fusion documents, by how often a person meets it

| # | What | Fusion | Fission 180 before | State |
| --- | --- | --- | --- | --- |
| 1 | Text height of the whole drawing | Document Settings > text height group small / medium / large or custom, 1.8 to 7 mm | none; dimensions 5 mm and notes 3.5 mm | built |
| 2 | Linear and angular precision of the whole drawing | 0 to 8 decimals | only one dimension at a time, 0 to 4 | built |
| 3 | Leading zeros, trailing zeros, units shown | drawing-wide, and per dimension (Zeros/Units) | none | built |
| 4 | Alternate units | Dimension dialog > Alternate Units with its own precision | none | built |
| 5 | A title block field a person added | typed like the others | could be laid out, never typed (the Title Block dialog lists only the standard fields) | built |
| 6 | A logo in the title block | Insert > Image while editing the title block | none | built |
| 7 | Projection angle apart from the standard | a preference and a document setting | fixed by the standard | built |
| 8 | Line width group | Document Settings, with thin / medium / thick | fixed | built |
| 9 | Defaults for new drawings | Preferences > Drawing | ISO / ASME by the design's units, nothing kept | built |
| 10 | Arrange Dimensions, Create Sketch on a sheet | yes | built on another branch | left alone |

Built (2026-12-22): MODIFY > Document Settings (also a sheet tab's and the browser drawing's
right-click menu, Command Search, the AI's `drawing_sheet` action `document_settings`):
`fission180/drawing_settings.py`, `drawing_settings_ui.py`. The Dimension dialog's Leading zeros,
Trailing zeros, Units, Alternate units and Alternate precision. Create Drawing's Projection. The
Title Block dialog's own fields and Logo. Checks: `headless/drawing_settings_check.py` (31),
`gui/scenarios/drawing_document_settings.py`, `unit/test_drawing_dims_core.py`.

Chosen here, unconfirmed against Fusion: the names' heights (small 2.5, medium 3.5, large 5 mm);
the second unit in square brackets behind the value (ASME Y14.5's way); drawing-wide Alternate
units (Fusion has it per dimension, no excerpt says drawing-wide); a drawing made before this
keeps its look (dimensions 5 mm) until its Document Settings are changed.

Still different: Fusion's dimension format Fractional / Architectural for inches; the font; text
height of tables, of view labels and section letters; hole notes keep their own decimals; the AI
cannot fill a title block field a person added, nor choose a logo; a DXF (R12) has no logo.

## A design that changes after its drawing was made

20 changes on a full sheet (dimensions, ordinate, leader, hole note, centre mark, hole table, front
view, section with its cut line, detail with a dimension), 20 things looked at after each, against
numbers worked out by hand (`headless/drawing_changes_check.py`): **378 of 400 right before (9 of
the 20 changes left something wrong), 400 of 400 after.** What was wrong:

- A detail's circle slid off its hole or corner when the part grew or the hole moved, and the
  dimension in it was lost. It stays on what it was put on (`drawing_spots.py`).
- A section through a hole's centre cut beside it once the hole moved. It follows the hole; Fusion's
  way here is unconfirmed (Inventor's inferred section line does the same).
- The cut line in the DXF and in what the AI reads stayed where the view's old middle had it.
- The hole note of a round hole that is no Hole step vanished when the hole moved.
- Hole notes and hole tables found no hole in a body that was itself moved.

Not covered: a cut line with bends does not follow a hole (its place in the design stays).
