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
14. Test tool: two `run_tests.sh` started at the same moment left the AppRun copy not executable and
    every GUI scenario failed ("crashed before the first step").

## Found, not fixed

- TechDraw prints "Dimension 2d reference is a Line" once while a dimensioned hole is deleted: it works
  the dimension out before Fission can look. Needs a full build (TechDraw's own code).
- An ordinate whose origin corner is rounded away is hidden (its zero is gone), not moved.

## Not reproduced

- (none so far)

## Tests run

See the end of this file's last commit; updated at the end of the hunt.

## Change list

- Drawing dimensions, centre marks and ordinates keep measuring their own edge when you add, change or
  delete other features. Before, a new boss or notch could change a hole's or a length's number.
- Deleting something that had a dimension on a drawing hides that dimension, with a message; Undo
  brings it back.
- Changing a view's scale keeps its dimensions clear of the part.
- DXF files now show angle dimensions with their arc, and every sheet gets its own file.
- A deleted part's balloon goes away with it.
