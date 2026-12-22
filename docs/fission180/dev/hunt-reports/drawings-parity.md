# Parity report: drawings (2026-12-22)

Branch `parity/drawings`, AREA `drawings-parity`.

## Next

Everything on the list is done or closed; what is open is under "Not done". If somebody goes on:

1. Hatching in a detail view of a section (TechDraw draws none; `drawing_breakout.py` shows how
   Fission 180 draws hatch lines of its own).
2. Thread lines in detail views (TechDraw's details do not take over the parent's added lines).
3. Neighbouring parts in a section all have the same 45 degree hatching.

## Built

- **Section Depth on cut lines with bends (closes G-43).** `fission180/drawing_bent.py`. CREATE > Section
  View, click three or more points, Section Depth: Slice or Distance. The depth counts from each run of
  the line. The line TechDraw draws at a jog or a fold in the middle of cut material is gone. Check:
  `headless/drawing_bent_depth_check.py` (27, pins at worked out distances behind each run);
  `scenarios/drawing2_sections` F with real clicks (it was refused before).
- **Thread Edges** (not on the list; Fusion's view dialog has it, on by default; the shaft drawing showed an
  M20 end as a plain bar). `fission180/drawing_threads.py`: threads that are not modeled show their thin
  lines from the side, in straight and bent sections, and dashed among the hidden edges. A box in the
  view dialogs. Checks: `headless/drawing_workshop_check.py` part 2 (root radius 8.4664 of M20x2.5),
  `scenarios/drawing_unopened_sheets` B (tick, Cancel, OK, one Undo).
- **The AI connector makes what the DRAWING tab has**: `add_drawing_annotation` hole_note, hole_table,
  revision_table; `add_drawing_symbol` welding_symbol, revision_marker, revision_cloud; `drawing_sheet`
  settings (a sheet's own size); `edit_drawing_view` thread_edges. `get_drawing` names hole and revision
  tables (it called them parts lists). Check: `headless/drawing_ai_notes_check.py` (23).

## Fixed (met while drawing a bearing housing, a shaft, a bracket and an assembly)

1. **The Hole and Thread Note of a patterned or mirrored hole was wrong**: "⌀6.60 THRU" for one of six
   counterbored holes. Now "6x ⌀6.60 THRU / ⌴ ⌀11.00 ↧ 6.50"; hole tables and thread circles too. A
   bore without a Hole step (imported, revolved) with a counterbore or countersink says so.
2. **Every centre line, centre mark, thread circle and breakout hatching was printed dashed.** TechDraw takes
   the look of an added line from a preference, not from the style it is given
   (`drawing.cosmetic`). Centre lines are dash-dot now, thread lines and hatching solid.
3. **The flat ends of turned parts could not be dimensioned** ("This curve has no simple size"): a circle
   seen from the side is a line now, and its dimensions follow the part.
4. **Export PDF left out the frame and title block** of a sheet not shown yet, in a design made without
   the window (the AI's). Check: `scenarios/drawing_unopened_sheets` A with a fixture.
5. A boss moved towards the cut kept its old place in a Slice / Distance section (same volume, same
   outline: nothing noticed). Also a turned section lost its depth.
6. Aligned sections were empty without the window (and could end FreeCAD).
7. The hole table measured from the start of a rounded corner; now from the sharp corner, which follows.
8. Balloons of an exploded view could point at a trail line.
9. DXF: no hatching on bent sections; a detail's caption stood inside its circle; thread lines are on
   their own layer THREAD.
10. AI placement: isometric views and long notes off the sheet, a detail over the frame, a parts list
    through the frame, notes and symbols on dimensions or captions. `hole` with `tap_depth` alone
    threaded the whole hole.

## Closed already (in the code before this round)

| ID | Where |
|---|---|
| G-21 | TEXT > Hole and Thread Note (`drawing_holenote.py`), with fixes 1 above |
| G-85 | TABLES > Hole Table, Renumber, Align Balloons; EXPORT > Export CSV |
| G-86 | MODIFY > Move, Rotate; GEOMETRY > Center Mark Pattern (Create Sketch: another helper) |
| G-41 | TEXT > Text and Leader (Fusion has no separate Note command: parity/drawings.md 62); SYMBOLS > Welding Symbol |
| G-62 | CREATE > Exploded View, New Drawing > From Animation |
| G-24 | right-click a sheet's tab > Sheet Settings |
| G-42 | EXPORT > Export DWG through LibreDWG, the ODA File Converter or QCAD when one is installed, else the dialog offers a DXF. No free way without a converter: FreeCAD has no DWG writer, and a home made file could not be checked against AutoCAD |

`remaining-gaps.md`, `core-workflows.md` and `parity/drawings.md` say so now.

## Not done, not confirmed

- How Fusion measures Distance on a bent line: no Autodesk page says it. Measured from each run (a guess).
- A hairline stays between the hatched faces at a jog: it is part of TechDraw's face (needs a full build).
- Centre lines in older drawings stay dashed until they are made again.
- Welding symbol contours, ISO 2553's dashed line, a hole table's column choice: as before.
- In the AI's picture of a sheet (not in the PDF) wide table texts run over their column and the
  counterbore and depth signs are boxes: the picture's own font.

## For the parent session

- `src/Mod/Fission180/docs/ai/` is out of date on this branch: run `tools/fission180/make_ai_docs.py` after
  merging (`test_ai_docs_contract` fails until then, 4 tests, only for that). First record the example
  add_drawing_annotation#1 again with `FISSION180_DOCS_RECORD=1` (the docs suite names it).
- Lesson: a check that passes must be seen to fail: `drawing_unopened_sheets` passed five times without
  the fix, because the file had been made with the window.

## Tests run

`origin/develop` had nothing new to merge at the end.

- GUI: the 49 scenarios with drawings in them: `pass 49`, none repeated. The parts list's default place
  changed during that run, so the six it could touch ran again on the final code: `ai_drawing_part: PASS (67
  checks)`, `ai_drawing_assembly: PASS (45)`, `ai_drawing_sheetmetal: PASS (33)`, `book_drawings_exploded: PASS
  (96)`, `replay_drawings: PASS (166)`, `drawing_unopened_sheets: PASS (11)`.
- `headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing`; `agent summary: 81 checks, 0 failed`;
  `rebuild summary: 6 parts, 178 checks, 0 failed`; `recognize summary: 71 parts, 0 failed`.
- **Not green:** `docs summary: 259 items, 1 failed`: the recorded answer of the example
  add_drawing_annotation#1 (a note at x 20 is moved in to 49.56, so that it starts on the sheet). See "For
  the parent session".
- Unit files, one by one: 482 of 491 passed. `test_ai_docs_contract` waits for the generated docs (it passed
  with them rebuilt, 29 tests; they were put back). The other 8 (hardware_stack, legacy, six sketch files)
  failed the same on untouched develop because they were started without the test profile of
  `run_tests.sh`; with it all 8 passed.
- `check_waits: fixed waits 0 (allowed 0)`. Not run: the golden models and the GUI scenarios of other areas.

## Change list

- Section views along a stepped or angled cut line can be limited in depth (Slice, Distance).
- Drawings show threads from the side and in sections, with a Thread Edges box to turn them off.
- Hole notes and hole tables count patterned and mirrored holes and give their counterbore or thread.
- Centre lines print as dash-dot lines and thread lines as thin solid lines; they were all dashed.
- The ends of round parts can be dimensioned in side views and sections.
- A hole table can measure from the sharp corner of a rounded plate.
- Exported PDFs always have every sheet's frame and title block.
- Balloons in exploded views point at the part, not at a trail line.
- DXF files have the hatching of stepped sections.
- The AI can add hole notes, hole tables, revision tables and marks and welding symbols, and set a
  sheet's size; what it places stays on the sheet and clear of other texts.
