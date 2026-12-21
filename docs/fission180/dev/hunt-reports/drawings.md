# Hunt report: drawings (2026-12-21)

Branch `hunt/drawings`. A first hunter found bugs 1 to 3 and handed over; this one fixed them and
went on. The checks are in `Fission180Tests/headless/drawing_hunt3_check.py` (run by
`unit/test_drawing_hunt3_freecad.py`): each was seen to fail on the code before its fix.

## Fixed

1. **A dimension said another edge's size after an unrelated change.** Plate with two 10 mm holes,
   dimension one, add a 6 mm boss: the dimension said 6. Cut a notch in the bottom edge: the length
   80 became 10 and the height 50 became 0. *Cause*: `drawing_track` remembered "Edge7" of the part,
   a number that changes with every step. *Fix*: the source now also knows the element's history name
   (FreeCAD's mapped name without the steps that only passed it on), its place, the part's element
   counts and a `refind` record; `drawing_track.locate` uses them in that order. A length whose edge
   was cut in two goes on between the edge's two corners.
2. **Deleting a hole left a broken dimension** ("2d reference is a Line" at every update). It is now
   hidden with a plain message and comes back with Undo. The same for ordinates, arc lengths and
   hole notes. TechDraw itself still prints that error once, during the delete.
3. **Centre marks jumped onto other holes**: when their hole was deleted or made bigger, and always
   for a mark on an arc (a rounded corner), at the next update. They follow their own circle now.
4. **Centrelines, centre mark patterns and edge extensions** were lost for good when their edges went;
   Undo brings them back now, and a pattern never runs through another hole.
5. **Dimensions on parts with a round outline followed nothing** in the window: the view's middle was
   measured on the 3D window's mesh (off by its sag), so no edge was recognised. *Fix*:
   `drawing_track._centre`.
6. **Dimensions on section, exploded and breakout views** had only an edge number: a boss beside the
   cut made 10 read 22. They now remember the place they measured.
7. **An ordinate or leader jumped to the most alike other edge** (an ordinate of 60 said 40 after a
   boss). They stay on their own edge, or stay put / are hidden when it is gone.
8. **A new view scale** left the dimensions where they were on the sheet, so at 2:1 they stood on the
   part; centre marks kept the old length and the DXF had both. Fixed for dimensions, ordinates,
   leaders, centre marks, automatic marks and patterns.
9. **DXF**: an angle dimension was only a number (now its arc, arrows and lines); hidden items were
   written; two sheets whose names come to one file name ("A/B" and "a:b" on Windows) overwrote each
   other; a very long sheet name stopped the export.
10. **A deleted part's balloon stayed** on the sheet with a number the parts list no longer had.
11. **AI tools without the window**: `get_drawing` and `export_drawing` showed the drawing as it was
    before the design changed (parts list, marks, dimensions), and a detail view was never drawn again
    after the first time (TechDraw waits for a Qt event that never came).
12. **Wrong picks through the API** made broken objects: a dimension of a missing edge, of one edge
    twice, a diameter of a line; a centreline of one edge twice (also in the window) or of two edges on
    one line; a text size or view scale of 0 or less. All are refused with the reason.
13. **Ctrl+Z after placing an ordinate and Esc seemed to do nothing**: a later look noted the edge in
    the next command's undo step. It is noted when the ordinate is made.
14. **Break View took every dimension, centre mark, balloon and arrow off the sheet** when the view
    had them already (TechDraw hides them with the hidden original; the DXF still had them). They
    are carried over to the broken view (new `drawing_carry.py`), follow the design there, and go
    back when the break is deleted or undone. A break off or over the whole part (an invalid view), or
    a second one on the same view, is refused; after a refusal both ends are clicked again.
15. **A view turned with MODIFY > Rotate**: clicks found nothing on it, centre marks landed beside
    their hole, "horizontal" lengths would read 0 (TechDraw gives a turned view's edges turned and
    measures along the paper). Edges are now read in the view's own directions (`drawing.unturned`)
    and dimensions turn with the view; what cannot be shown at an odd angle is hidden, with a word.
16. **A deleted part stayed on its drawing** when it was the only one shown, in the PDF and DXF too
    (TechDraw keeps the last lines). Its views are hidden with a plain sentence; Undo brings them back.
    A section whose cut line no longer crosses the part says so in its caption.
17. **DXF texts were UTF-8 in an R12 file that names no code page**, so other programs show garbage for
    the diameter, degree and plus-minus signs and accents. Now ASCII (`%%c %%d %%p \U+XXXX`).
18. **Speed**: every look at a sheet copied the part and listed the view's lines once per dimension. With
    150 dimensions: 4.5 s after any change, 16 s when edges were renumbered; now 0.3 s and 0.6 s.
19. Dimension and Projected View left an undo step that did nothing when ended with something half
    picked; a double click on an edge measured the edge to itself (0); "Click on a view." stayed after a
    view was clicked (Detail, Break).
20. Without the window, a component moved in a design just opened was exported where it was before.
21. Test tool: two `run_tests.sh` started at the same moment left the AppRun copy not executable and
    every GUI scenario failed ("crashed before the first step").

## Found, not fixed

- Without the window TechDraw still prints "Dimension 2d reference is a Line" once on an Undo that brings a
  dimensioned hole back (the result is right). In the window it no longer appears.
- On a broken view, edge extensions and the circle of a round centre mark pattern are not carried over;
  dimensions, centre marks, centre lines, balloons and annotations are.
- A dimension TechDraw cannot show at an odd turn (a horizontal distance between two points that are not
  level, at 30 degrees) is hidden until the view is turned back: needs TechDraw's own code.
- An ordinate whose origin corner is rounded away is hidden (its zero is gone), not moved.

## Not reproduced

- Tools used in the wrong order in the window (each tool: blank paper twice, one spot twice, Ctrl+Z half
  way, leaving for the design half way, junk scales, no body, no view): every one ends in a plain message.

## Tests run

After the last merge of `origin/develop` (2a028ac6):

- GUI, every scenario with "drawing" in its name (48): 47 passed at once; `ai_drawing_part` failed on "every change of
  the drawing was one undo step named AI", because Undo now keeps 100 steps and the check met `new_design`'s own
  "Add a Body". The check leaves that one step out now: `ai_drawing_part: PASS (67 checks)`. New:
  `drawing_deleted_hole: PASS (58 checks)`, `drawing_turned_view: PASS (24 checks)`.
- `drawing hunt3 check done 103`, no BAD. The 29 unit test files of drawings, picks, refind and undo: all passed.

Before that merge (develop at 20ace318):

- 16 other scenarios that open drawings (replay_animation, replay_27_hilt, replay_manufacture, vex_duplicate,
  components_handover, ...): all passed.
- `headless summary: 1103 calls, 0 failed, 224 tools called, 0 missing`; `agent summary: 81 checks, 0 failed`;
  `recognize summary: 71 parts, 0 failed`.
- All unit test files (in two parts, the second one three at a time): one failure,
  `test_ai_docs_review ... test_boilerplate_does_not_fill_the_results`, the same on develop without this branch;
  develop has repaired it since.
- `check_waits: fixed waits 0 (allowed 0)`.

Failures seen on the way, for honesty: one GUI batch failed as a whole because of number 21, and one because
it was started while a merge conflict was still in `drawing_actions.py`; both were run again in full.

## Change list

- Drawing dimensions, centre marks and ordinates keep measuring their own edge when you add, change or
  delete other features. Before, a new boss or notch could change a hole's or a length's number.
- Deleting something that had a dimension on a drawing hides that dimension, with a message; Undo
  brings it back. A deleted part also leaves the sheet, with its balloon.
- Break View keeps the view's dimensions, centre marks, balloons and notes.
- Turned views (Rotate) can be dimensioned and marked like any other, and their dimensions turn with them.
- Changing a view's scale keeps its dimensions clear of the part.
- DXF files show angle dimensions with their arc, show diameter, degree and accented letters correctly in
  other programs, and every sheet gets its own file.
- Drawings with many dimensions react much faster after a change.
- Ctrl+Z on a drawing no longer has steps that do nothing.
- The AI reads and exports drawings as the design is now, also without the window.
