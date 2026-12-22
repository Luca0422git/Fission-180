# Drawings in depth (parity/drawings, started 2026-12-22)

## Next

1. Document Settings of a drawing (text height, precision, zeros, units, dual units, line widths,
   projection) with its dialog, defaults for new drawings, AI tool.
2. Dimension dialog: Zeros, units shown, Alternate Units and their precision.
3. Title block: a person's own fields can be typed; a logo.
4. A design that changes after its drawing was made: 20 cases by script, before and after.
5. What comes out: PDF, DXF, SVG, CSV, print against the sheet.
6. Golden models and every drawing scenario once on the final code; report to the parent session.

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
| 1 | Text height of the whole drawing | Document Settings > text height group small / medium / large or custom, 1.8 to 7 mm | none; dimensions 5 mm and notes 3.5 mm | open |
| 2 | Linear and angular precision of the whole drawing | 0 to 8 decimals | only one dimension at a time, 0 to 4 | open |
| 3 | Leading zeros, trailing zeros, units shown | drawing-wide, and per dimension (Zeros/Units) | none | open |
| 4 | Alternate units | Dimension dialog > Alternate Units with its own precision | none | open |
| 5 | A title block field a person added | typed like the others | could be laid out, never typed (the Title Block dialog lists only the standard fields) | open |
| 6 | A logo in the title block | Insert > Image while editing the title block | none | open |
| 7 | Projection angle apart from the standard | a preference and a document setting | fixed by the standard | open |
| 8 | Line width group | Document Settings, with thin / medium / thick | fixed | open |
| 9 | Defaults for new drawings | Preferences > Drawing | ISO / ASME by the design's units, nothing kept | open |
| 10 | Arrange Dimensions, Create Sketch on a sheet | yes | built on another branch | left alone |
