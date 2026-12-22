# Drawings in depth (parity/drawings, started 2026-12-22)

## Next

1. Golden models and every drawing scenario once on the final code; report to the parent session.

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

Still different: leaders, symbols, tables and the title block are written in a sans-serif font whose
capitals are 0.73 of the set height (3.5 mm gives 2.55 mm), dimensions and notes in osifont at the
full height; an ASME drawing's dimensions are turned along their lines as ISO's are (Fusion's ASME
way unconfirmed: level, in the line); Fusion's dimension format Fractional / Architectural for inches; the font; text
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

## What comes out, against the sheet on the screen

An A3 and an A0 sheet with every kind of thing on them, drawn from the screen's own scene and from
the files, laid over one another and measured:

| File | Found | Now |
| --- | --- | --- |
| PDF | right: page 420 x 297 and 1189 x 841 mm, an 80 mm edge measures 79.998 mm, line widths 0.7 / 0.5 / 0.35 / 0.25 / 0.18 mm as on the screen, fonts embedded, accents and the diameter sign kept and searchable | a one-part section's hatching 0.1 mm wide, now 0.13 as Fission 180's own |
| DXF | dimension lines through the middle of their texts (3.6 mm off); the text of upright, slanted and round dimensions level across the part; balloons 4 mm instead of 6.5 and without their level bit; the cut line as long as it was clicked, not as drawn; captions and detail letters 3.5 mm instead of 5; a note's lines 5.3 apart instead of 7.9 | all where the sheet has them: `headless/drawing_out_check.py` (15) |
| CSV | right: UTF-8 with the mark Excel needs | unchanged |
| SVG, print | the app has no such command for a sheet (no excerpt of Fusion's drawing export names one either): a sheet is printed from its PDF, at "actual size" | open: say if a Print command is wanted |

Not the same in a DXF by its kind (R12): no logo, a tolerance on one line, the reader's own font.

## Sections (the three things `drawings-parity.md` named)

`drawing_cut.py`: the Section View dialog's Objects to Cut (Autodesk help "Create a section view");
fasteners start unticked and are drawn whole; parts that touch are hatched at different angles and
spacings, a face under 1 mm on the paper is not; a detail of a section takes over its hatching, whole
parts, thread lines and what its depth leaves out. The angles and spacings are chosen here
(unconfirmed). On the way: lines taken off a view stayed in TechDraw's list until it drew the view
again and were taken for lines of the part, so the depth was worked out from them over and over.
Checks: `headless/drawing_cut_check.py` (21), `drawing_workshop_check.py`, scenario
`drawing_objects_to_cut`.

## For whoever merges

- Run `tools/fission180/parity.py`, then `tools/fission180/make_ai_docs.py` (in this order): the
  parity checklist and the AI documents are generated and not committed here.
- CHANGELOG: Document Settings of a drawing; alternate units; a logo and own fields in the title
  block; Objects to Cut and a hatching per part; details, sections, hole notes and hole tables follow
  a changed design; the DXF has dimensions, balloons, cut lines and captions where the sheet has them.
- New drawings write dimensions 3.5 mm high (5 before), as notes are; Document Settings > Large gives
  the old height. A person will notice: worth a line in the CHANGELOG.
