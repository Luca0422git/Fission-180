# Report: ai-papers (branch parity/ai-sheet-plastic)

What a person asks an AI for after the part exists. I was the AI app: the real MCP server connected to a real Fission 180
window (a PDF needs one), knowing only what the connector says. The results were looked at (the sheet's picture and the
PDF) and measured (the DXF, the CSV, the 3MF), not believed.

## Next

- [x] First run of the ten jobs
- [x] Causes fixed, a check for each, second run
- [x] Scenarios, headless tools, golden models, unit suite; `develop` merged (f314a62a)
- [ ] Open: the first two points of "Not done"

## The ten jobs

1 a shop drawing of a motor bracket (three views, sizes, section, hole note) · 2 a turned shaft on A4 · 3 an assembly drawing
with balloons · 4 the parts list as CSV · 5 files for a 3D printer, each part on its own · 6 a plate for the laser cutter ·
7 a package for a supplier (STEP and PDF) · 8 the drawing after the part changed · 9 tolerances, fit, datum, position frame,
surface finish, notes · 10 a sheet metal tray: flat drawing with bend table, DXF.

## Before and after

| | before | after |
|---|---|---|
| calls | 94 | 87 |
| refused calls | 6 (two were my own wrong guesses) | 0 |
| wrong results reported as fine | 9 | 0 |
| what is still wrong on a sheet and is told | - | 1 (the section on the full A3) |
| false alarms | 0 | 0 seen on the ten jobs |

The jobs are the same; the first run needed more calls for refusals and renames. Seconds are not compared: the machine ran
other tests during the second run.

The nine that were reported as fine: the 34 mm dimension outside the frame · the hole note written over "SECTION A-A" ·
⌀12 and ⌀22 over each other · the datum's leader through "90 ±0.100" · the parts list on top of the front view · two
identical screws as two rows of one (also in the CSV) · the lid 20 mm up in the air in the print file · bend identifiers B1
and B2 on each other · "Steel" on the paper although nobody chose a material.

## Fixed

1. **The sheet is checked** (`drawing_check.py`, new): texts over each other, lines through a text, tables, views and the
   title block over each other, anything outside the frame. Said when something is added, moved or changed, in `get_drawing`
   (`to_correct`) and when the drawing is exported ("Before you send it: ...").
2. **Sizes nobody gave** are listed (`sizes_not_given`, and at export): overall sizes and round edges of a single part that no
   dimension, note or hole table gives.
3. A dimension, note or symbol placed without `at` goes to the first place where it covers nothing.
4. Parts, bend and hole tables placed without `at` go on empty paper.
5. **Two inserts of the same screw are one row with quantity 2.** (This holds for the window too: part numbers in Properties.)
6. Bend identifiers stand beside the end of their own bend, the arrow on its middle, also in the window. Older drawings
   keep theirs.
7. `print_part` has `one_file_per_body` (each on z = 0), and without it says which body hangs above the bed.
8. `export` takes the format from the file's ending; a face's DXF says its size, openings and scale.
9. A request for papers and files of a finished design gets a plan for those; it got one that built new parts.
10. `bend_table`, `bend_note` and `center_marks` take the only fitting view by themselves.
11. An inserted standard part names its own body (the next call was refused until the AI had renamed "Body1").
12. A default material on a drawing or parts list is told, with the bodies it is on.
13. The picture's letters are as narrow as on paper (tables looked as if their texts ran together).

## Decided

- The check says and does not refuse: an exported drawing with a fault is still the person's.
- A plate alone "for the laser cutter" keeps the sheet metal route an existing check asks for; the one-call way is a note.
- `parts_list` and `hole_table` still need `view`, as an existing check asks.
- Each part's print file keeps the way up the design has; turning it for printing is the slicer's.

## Not done, not confirmed

- A section on a sheet that is already full lands on another view: told, not solved (smaller scale, bigger sheet).
- A cut line's arrow can run through a dimension that was there before it: told, not moved.
- The parts list has no mass column. I did not confirm what Fusion offers there.
- In the DXF the title block's small captions touch the values under them (not in the PDF): a DXF's text height is
  the height of a capital, the template's is a font size. Also there before.
- `sizes_not_given` does not look at positions of holes, depths or angles: an empty list does not mean fully dimensioned.
- A base view alone on A4 starts at 1:2 where 1:1 fits: the rule keeps room for projected views.

## Tests run

On the branch with `develop` merged:

- `ai_papers_check` (new, 20 checks, run by `test_ai_papers_freecad`): all pass; 12 of 18 were BAD with the old code around it.
- Golden models: "golden summary: {'pass': 726, 'xfail': 2}" (both known).
- Drawing, hardware, flat pattern, export and print scenarios: 87 of 88 passed. `flatpattern_drawing` failed on my first version of
  the bend identifiers (the arrow has to be on the bend's middle); fixed, then "flatpattern_drawing: PASS (42 checks)".
- Headless tools, before the merge: "1137 calls, 3 failed" (all `sketch_autoconstrain`, failing on next/merge alone too).
- Unit suite: "Ran 7497 tests in 792 s (557 files, 4 at a time)", 11 files failed:
  - `test_ai_docs_contract`: `export.md` and `print_part.md` must be generated again (see below).
  - Ten that fail with the same messages on `develop` alone (f314a62a) in this sandbox, also with a fresh profile:
    advice_readings, browser_commands, exchange_formats, left_geometry, sketch_arc_fillet, sketch_chamfer_d,
    sketch_corner_pins, sketch_dimension_flip, sketch_fillet_tab, sketch_loose_ends (all `_freecad`). I did not look for the
    cause, nor whether they fail on GitHub.

After the last fix (bend identifiers) I ran `test_ai_papers_freecad` and three sheet metal scenarios, not everything again.

## Change list

New: `drawing_check.py`, `Fission180Tests/headless/ai_papers_check.py`, `Fission180Tests/unit/test_ai_papers_freecad.py`.
Changed: `drawing.py` (the DXF of one thing is a function of its own), `flatpattern_drawing.py`, `hardware.py`, `instances.py`,
`ai/actions/{drawing,document,make}_actions.py`, `ai/approach_core.py`, `ai/drawing_core_ai.py`, `ai/drawing_picture.py`,
`ai/ops/hardware_ops.py`, `ai/catalog/{brief,core_tools,drawing_tools,make_tools,spellings}.py`.

## For the parent

- Run `tools/fission180/make_ai_docs.py` after merging.
- Ten unit test files fail on `develop` f314a62a here; worth a look before a release.
- CHANGELOG: "Drawings made through the AI connector are checked: texts over each other, things outside the frame and sizes
  nobody gave are told. The same screw inserted twice is one row in a parts list. One print file per part."
