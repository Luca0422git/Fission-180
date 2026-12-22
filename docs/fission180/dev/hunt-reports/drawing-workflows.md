# Eight real drawing jobs, start to end (parity/drawings, 2026-12-22)

## Next

Nothing is left but "Still open" below. To do at the merge:
`tools/fission180/make_ai_docs.py` (new arguments: `get_drawing picture_only`, `edit_title_block
general_tolerance / surface_finish`).

## The last short list (2026-12-22, after develop 633133d63c)

| What a fresh reader missed | Now |
| --- | --- |
| "2x ⌀8", and nothing said that the holes go through | Automatic and AI-made diameters say it: THRU, ↧ depth, a counterbore's depth, a countersink's angle, a tapped hole's thread. They follow the design until a person writes something there (`drawing_dim_holes.py`). A blind hole is no longer counted among the "2x" that go through |
| The text lay across the view's outline, no answer said so | Hole sizes of an automatic drawing stand beside the view, where their leader crosses the least; `drawing_check.py` names a text across an edge of its own view, after a move too, and the answers say where a dimension stands |
| No centre marks | Automatic views of one part have them (a person's Automatic too). Not an assembly's: its views would be full of its screws' lines, and TechDraw draws each view once more for them. `edit_drawing_view` says how many were made |
| Found with it: with centre lines on a view, hidden edges were taken for visible ones (a size of 24 went to a hidden hole's side) | `drawing.edge_counts` |
| Only the picture | `get_drawing picture_only` |
| Where is the drawing kept? | create, export and `get_drawing` say: with the design, and whether that has unsaved changes |
| General tolerance, surface finish | `edit_title_block general_tolerance / surface_finish`: a text note over the title block of every sheet (`drawing_general.py`); asked for once with a workshop drawing, never filled in by itself |

| A winch of six parts on an A4 at 1:4 in a corner, the rest of the sheet empty | `drawing_pack.py`: the arrangement of views, parts list and balloons is tried before a smaller scale; a like winch comes out at 1:2 |
| At 1:2 a view outside the frame and one over the title block | Views are moved first; a scale that fits no arrangement is lowered and said (with `at` the place stays the caller's). No room for the list: the answer names the moves that make it, and the check carries them out |
| Balloons on the front view, their leaders crossing | On the isometric view (or the view that shows more of the parts); a balloon on a table or the title block and crossing leaders are named. A view named by the caller keeps them |

## Runs on the final code

57 of 58 window scenarios (all drawing ones, flat patterns, sheet metal journeys, old designs, the
AI's drawings) passed; `drawing_assembly` expected a parts list hanging 30 mm off the sheet, now
expects it to end at the frame, and passes. Changes check 400 of 400.

538 unit files: 12 failed. One was this branch's (Print was left out of the phone's menus), fixed.
Two only need the generated files (`parity.py`, then `make_ai_docs.py`; tried in a copy: they pass).
Nine fail on the merged `next/merge` commit 78f64df4a6 as well: `test_ai_wire` (the tool list is
over its limit: 241,331 of 240,450 there, 243,569 with this branch's drawing options),
`test_ai_sheet_plastic_freecad`, `test_edge_kinds_freecad`, `test_edit_step_state`,
`test_exchange_formats_freecad`, `test_legacy_freecad`, `test_selectors_freecad`,
`test_theme_identity`, `test_timeline_parity_freecad`. So do golden's one error
(`pattern_adjust_hole_to_slope`; 725 pass, 2 known), 2 of 1127 headless calls (sample tool
libraries), 4 of 212 agent checks and 16 of 265 documentation examples (recorded answers older than
that merge; a 17th, a drawing's text, is recorded again).

## The jobs

Each made with real clicks and keys in the window (`gui/workflow_steps.py` counts them; a typed word
is one), saved as PDF, the PDF rendered and looked at; then the design changed and the PDF looked at
again. Seconds are the program's with nobody thinking in between. No job ever stopped the window for
more than about a second; the lid's and the plate's long times are sections being cut.

| Job | Clicks | Seconds | The change |
| --- | --- | --- | --- |
| Turned shaft: thread, two k6 fits, keyway section, detail of the undercut, notes | 99 | 48 | 230 to 250 long |
| Milled block, 20 holes: stepped section, hole table, two hole notes, isometric | 76 | 52 | 160 to 170 long, one hole moved 5 |
| Sheet metal box: flat pattern, bend table, folded view | 45 | 20 | flanges 30 to 40 high |
| Welded frame: two views, isometric, weld symbols, parts list and balloons | 62 | 24 | beam 400 to 440 long |
| Plastic lid: section, detail of the wall, isometric | 55 | 63 | 90 to 100 long |
| Assembly: section, exploded view, parts list and balloons | 40 | 21 | shaft 80 to 100 long |
| Two sheets with a revision table: housing, section, hole note | 52 | 28 | flange 12 to 15 thick (it covers the holes) |
| A part in inches: ASME B sheet, third angle, UNC thread | 55 | 22 | 3 to 3.5 in long |

The most clicks go into the shaft's fits (three Dimension dialogs, 8 clicks each) and the title block
(9). The diameter sign on a shaft seen from the side is typed by hand, as a prefix.

## What went wrong, and is fixed

| Job | What a stranger saw | Now |
| --- | --- | --- |
| Assembly | The exploded view and all its balloons missing on paper, nothing said. The design had been saved without a window (an AI's): opened, its components' own eyes were off, so the storyboard hid every part | The components are shown as the bodies are (`opened_look.py`: also in the 3D view); a storyboard that hides every part says so |
| Plate, housing, inch | Hole notes gone: Esc after placing one took it away without a word, while Esc after a dimension keeps it | The command stays for the next hole; Esc and OK keep, Cancel takes away |
| Plate, thicker | Holes covered by the change kept their centre marks, thread circles, tags and notes on an empty face | They go with the hole and come back with it (`drawing.seen_end_on`) |
| Shaft, box, frame, inch | Numbers stayed where they were while the part grew: the diameter of the shaft's end stood on the shaft, "28" was off its line | A number keeps its place beside what it measures (`drawing_dim_place.py`), stops at the sheet's frame; one a person moved starts from there |
| Box | Bend table on top of the view; "K-FACTOR" ran over its column; the identifiers in one row above, over one another | On empty paper; columns as wide as their captions; identifiers round the flat, going out with it when it grows |
| Box | No way to show the box folded beside its flat pattern | Base View > Representation: Model or the flat pattern (as Fusion has it) |
| Frame | Leaders of balloons crossed, lay along the edge they pointed at, and balloons stood on dimensions | None cross; a leader comes in slanted; balloons stand outside the dimensions |
| Frame, plate | A parts list or hole table clicked near the edge hung off the sheet | It stays inside the frame, the outline at the mouse shows it (the hole table had no outline) |
| Inch | The line of a 0.5 in step ran through its number | A number that has no room in its line goes beside it |
| Plate | Tags A1 to A4 on the counterbore's circle | Outside it |
| All | The title touched its caption | 4 mm instead of 5 |

A PDF, DXF or print made within 1.5 s of a change had the dimensions' old places: they are brought
up to date first.

Checks: `gui/scenarios/drawing_workflow.py` (one job as a whole), `drawing_hole_note`,
`flatpattern_drawing`, `files_open_old_designs`; `headless/drawing_workshop_check.py` parts 4 to 6,
`drawing_holetable_check.py` part 4; `unit/test_drawing_book.py`, `test_drawing_core.py`,
`test_drawing_dims_core.py`. Seen to fail before the fix: the hidden components, hole notes and Esc,
covered holes, numbers that follow, captions, tables off the sheet, crossing leaders. The others'
checks were written together with the fix, and three were looked at on paper only: the title's
height, the place of the tags, an export just after a change.

## Two readers with the AI connector (2026-12-22)

Two readers who knew nothing of the code made drawings through the AI connector. Each finding was
tried again on the combined version (1a6d130bd8); all nine were still true, in part. Checks:
`headless/ai_drawing_readers_check.py` (one part per finding, sizes worked out by hand), unit tests
beside it.

| # | Finding | Now |
| --- | --- | --- |
| 1 | "Too big even at 1:200" of a layout of its own | That sentence was gone, but an aligned view that ran off the sheet was pushed onto the front view. It stays on its line; the answer names it and the place, or the scale, at which all fit |
| 2 | Automatic too small, isometric view with hidden edges, "Steel" | A bigger scale is taken when the three views fit beside the title block (a bar on an A3: 2:1 instead of 1:1); the isometric view has visible edges only; MATERIAL is empty until somebody chooses one, in the window as well (a parts list still says the default) |
| 3 | Sizes nobody gave | `drawing_sizes.py` follows the places of the part, not the numbers on the sheet: steps, holes, slots, slanted faces, bolt circles, depths. **The automatic dimensions had the same fault: a hole 60 from one end was left out because 100 - 60 is 40 and a step was 40** |
| 4 | Elements | No hidden line under a visible one, none of an isometric view, `orientation` is the view's own side |
| 5 | `at` of a dimension | The tool says where the line runs from the number; what crosses the frame is named (it was, already) |
| 6 | Style changes projected views; default look | The answer names the views that changed with it. An AI's views leave out tangent edges. The dashes above the uprights are true hidden edges and stay |
| 7 | PDF without the window | `drawing_pdf_plain.py`: laid over the window's PDF of the shaft, the plate and the assembly, lines, hatching, tables and texts fall on each other |
| 8 | Caption over the title in the picture | The picture is written in the sheet's own letters (osifont); "mm" is no longer "MM" |
| 9 | Parts list on the view, 12 rows on an A4 | The view gives way (smaller, beside the list), balloons spread over all sides and stay inside the frame. Asked for later with no room, the list is refused with the scale and place that make room |

The plain PDF differs from the window's in this: shaded views are drawn by their lines (the answer
says so), the arrows of a short dimension stay inside, zone letters, section letters and view labels
stand up to 1 mm aside. A note in a text box started at the wrong place in the DXF as well and was not
wrapped in it: both follow the box now.

Runs: 603 unit files, 593 pass; the ten others fail on 1a6d130bd8 as well (two of them only need the
generated files). Headless tools, examples and agent: nothing fails that does not there. 58 window
scenarios pass, `drawing_new` only when the user is not called "root" (Drawn By leaves that name out).

## Print, and what was left open before

- **Print** (Ctrl+P in a drawing, File > Print): the system's print dialog; every sheet on paper of its
  own size at 1:1, or fitted to the printer's paper, or a page range. Measured: 80 mm is 80 mm; an A3
  fitted on A4 is 0.707. Fusion's: File > Print with All / Current / Range and a scale.
- **SVG**: left out. No page found by searching Autodesk's help and forum gives Fusion a drawing export
  to SVG (PDF, DWG, DXF of a sheet, CSV of tables).
- **Text height**: leaders, symbols, tables and the title block have capitals exactly as high as set
  (they were 0.73 of it), all in osifont.
- **ASME**: dimensions level, in a gap of their line, radius and diameter on a level leader; ISO aligned
  as before; Document Settings can choose. Source: Autodesk's forum.
- **Fractional inches** in Document Settings and per dimension.
- **AI**: fills title fields a person added, sets a logo, fractions and the way dimensions lie.
- **Bent cut lines** follow the hole each run goes through.
- **DXF**: a logo is left out and the export says so (R12 has no pictures).

## What was still open, and is done (2026-12-22, the last round)

Checks: `headless/drawing_left_open_check.py` (10 of its first 16 failed on the code before),
`ai_drawing_finish_check.py` part 7, scenario `drawing_detail` E.

| # | What | Now |
| --- | --- | --- |
| 1 | **`drawing_reopen` failed now and then on GitHub, and it was right**: for a moment after opening, a view is drawn and its dimension still measures from (0, 0) to (0, 0). A look at that moment carried the number up to 20 mm away, and the design just opened counted as changed | A dimension not measured yet moves nothing; a closed design's places are forgotten |
| 2 | A number longer than its dimension (4.35 at 1:1) lay over the extension lines | Beside it, for a person's click too when there is no room where it was put; ASME's level ones as well |
| 3 | The rows of the top view's automatic dimensions ran off the sheet: only the front view's were counted | Every view's rows have paper before a scale is chosen |
| 4 | DXF, the AI's picture and the PDF without the window: a short dimension's number in its line, arrows inside | As on the sheet: beside, arrows from outside, the line to the number |
| 5 | A leader's, a hole note's, a symbol's words stayed while the part grew over them | They go as far as the edge they point at, inside the frame |
| 6 | Parts list balloons did not go out with a view that grows | They keep their distance |
| 7 | A section on a full sheet lay on another view: told, not solved | The answer names the move that makes room (the check carries it out), or says that none does |
| 8 | The letter of a detail's circle on the part | One of eight places where it lies on nothing. In the DXF its place was right for one size of circle only |
| 9 | A view with nothing in it left out without a word | Named by the AI's answers; the window's export message counts it as a hidden view (it did) |
| 10 | Hole notes kept their own decimals | The drawing's Document Settings |

## Still open

- **Needs a full build** (parity/core): the Windows build has Qt's print module but not its
  `printsupport` plug-in (Print makes a PDF and opens it there); the hairline between hatched faces at a
  jog; the height of view labels and section letters per drawing (TechDraw has one preference for all).
- A cut line's arrow through a dimension that was there before it: told, not moved (a person put it
  there, or may have).
- A broken view does not carry edge extensions and the circle of a round centre mark pattern.
- A base view alone starts at the scale that leaves room for projected views, on purpose.
- Unconfirmed against Fusion: what Esc does in its Hole and Thread Note; whether its numbers move with
  the edges they measure; a mass column in its parts list; a choice of columns in its hole table.

## Sources

[Flat pattern in a drawing](https://help.autodesk.com/cloudhelp/ENU/Fusion-Sheet-Metal/files/SM-FLAT-PATTERN-DRAWING.htm)
and [flat and folded on one sheet](https://forums.autodesk.com/t5/fusion-design-validate-document/put-and-maintain-flat-pattern-in-a-drawing/m-p/7176474),
read through search excerpts (Autodesk's pages do not open from this container).
