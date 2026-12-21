# Hunt report: sketch-draw (the sketch drawing tools)

Branch `hunt/sketch-draw`. Every tool of SKETCH > CREATE was driven with real clicks and keys: all
clicks on one spot, shaky double-clicks, Undo / Redo / Esc / Finish Sketch / another tool after
each click, the same shape twice, projected edges, a view 0.05 mm and 1 km wide, 1 km from the
origin, the grid as a new user has it, and 0, -5, 1e999, 1e300, 10/0, abc, 5 kg, 2 in, 20,5, formulas
and new parameters in the boxes.

Commits: **A** f6290654, **B** d2980d05, **C** f158a5a1, **D** f98b7cda. Scenarios (each failed on develop before): `sketch_undo_half_way`,
`sketch_same_spot`, `sketch_value_units`, `sketch_as_clicked`.

## Fixed

1. **Undo in the middle of a shape broke the sketch for good** (A). Draw a rectangle, start a circle on
   its corner, Ctrl+Z, click on: two circles, a rectangle of no size or constraints that never solve again.
   Same for rectangles, 3-point circle, arcs, polygons, ellipse, arc slot and splines. FreeCAD's tool kept
   the corner by its number after Undo had taken it away. The tool now starts afresh
   (`SketchSession.restart_tool`); the Line tool did that already. `sketch_undo_half_way`.
2. **Units and commas in the Line, Rectangle, Circle, Arc and Polygon boxes were misread without a
   word** (A). `2 in` made 2 mm, `20 mm` in an inch design 20 in, `20,5` made 205 mm. A letter or a comma
   after a number now opens Fission's own text box, which reads it. Also when the view is clicked
   instead of pressing Enter. (The parameters hunter's `settle` covers what is typed without letters;
   both are kept in the merge.) `sketch_value_units` A, B, E.
3. **A parameter name typed while the mouse moved a little was thrown away** (A). `Wid=12` came out as a
   circle 2 mm across: at every mouse move FreeCAD's tool takes the keyboard back. `sketch_value_units` C.
4. **Splines lost or left broken** (A), three causes:
   - a double-click on a point: FreeCAD cannot make a curve through one point twice; the spline went, and
     after a double-click on the *first* point every later click failed;
   - the second or a later point caught by an existing point: Fission's own fine adjustment called
     `moveGeometry` without solving first, which writes the curves of the last solve back, so the new
     point was deleted (`sketch_infer._spline_exact`);
   - Undo half way: the spline was made from points that were gone, or lost.
   `sketch_same_spot` A-C, F; `sketch_undo_half_way`.
5. **Center Point Arc Slot wider than its arc broke the sketch for good** (A). It is taken back and says
   why. `sketch_same_spot` D.
6. **A circle clicked onto the side of a rectangle moved away, or resized the rectangle** (B). FreeCAD
   makes a circle tangent to whatever its second click is on: the centre jumped 18 mm, or a 20 mm high
   rectangle became 31 mm. Tangent is now kept only where the circle as clicked touches the curve.
   `sketch_as_clicked` A-C.
7. **A double-click made a shape of 0.3 mm that nobody sees** (C), with nearly every tool. The second press
   of a double-click on one spot is no click any more while a drawing tool runs (a double-click on the end
   of a line still ends the chain). `sketch_same_spot` H.
8. **Sizes were a little off the grid** (B, C). With the grid as a new user has it, a circle over four
   squares was 79.8 across instead of 80, a center rectangle 79.93, a polygon's centre 0.05 mm beside its
   crossing, a 2-Point Circle on the X axis 40.09. All exact now. `sketch_as_clicked` D, E.
9. **Rectangles 0.1 mm wide** (B) when one grid line caught both corners. The second corner now goes to the
   next grid line; one clicked a pixel wide off the grid is refused in words. A typed 20 x 0.1 is made.
   `sketch_as_clicked` F.
10. **Fission's own boxes** (A, D):
    - `1e999` as a polygon's Sides ended the tool and lost the shape (the suspicion in my brief: right);
      `nan` passed the limits of Sides and Rho;
    - `1e300`, `1e999` and `10/0` as a length dropped the shape without a word;
    - a value typed after a refused one was added behind it (`5 kg`, then `20`, read `5 kg20`);
    - a box emptied with Backspace refused every click with "Type a value.";
    - an angle typed with the pointer on the other side was ignored (45 gave -135, or any angle);
    - Sides and Rho take formulas (`2*3`, `1/3`).
    `sketch_value_units` F-H.
11. **The prompt was wrong after an Undo** (A): it asked for the next point of the shape just dropped. And a
    refusal ("too short for that width") stayed on screen after the shape had been made.
12. **Ellipse with the third click beside the end of its first axis** came out 1.5 million km long
    (A). Refused in words. `sketch_same_spot` G.
13. **Text open, then Line picked: the clicks drew the text's frame** (B). The new tool gets the clicks; a
    text that is ready is kept. `sketch_as_clicked` G.
14. **Edge Polygon drawn twice on one spot** left a second construction circle on top of the first (A).
    `sketch_same_spot` E.

## Found, not fixed

- Undo half way through a shape takes back the shape *before* it as well as dropping the half-drawn one.
  Not changed: it is how every tool here works, and I could not check what Fusion does.
- An ellipse whose third click is on its first axis or its centre draws nothing and says nothing
  (FreeCAD gives up inside its own tool; nothing is left behind).
- A circle, arc, slot, ellipse or inscribed / circumscribed polygon drawn exactly on top of itself is
  there twice (lines and rectangles are merged, as before).
- FreeCAD's tools say nothing when all clicks are on one spot; they wait for another click.

## Not reproduced

- Crashes: none in any run (about 600 click sequences).
- Finish Sketch, Esc, OK or Cancel after each click, and switching from each tool half way through to
  another: nothing left behind, no tool stuck.
- Drawing at tiny and huge zoom and 1 km from the origin: right shapes, sketches solve.
- Drawing on projected edges: right constraints, nothing broken.
- Text: height 0, -5, abc, 1e999, no text, frame corners on one spot, Undo while open: all refused in
  words or handled.

## Tests run

On 3ac05f39 (this branch with develop up to de2c1950):

- 176 sketch, dimension, text and parameter scenarios, each on its own: 175 PASS, 1 FAIL:
  `dimension_names_steps` [c_click]: "No errors after c_click ['WARNING [Fission 180] Trim: d1 is used
  by: the parameter Uses. Change those first; nothing was changed']". It fails the same way on develop
  without this hunt's changes (de2c1950), so it does not come from here. Trim's refusal is the one the
  scenario asks for, but it is logged as a warning, which the test harness counts as an error. Not
  fixed: Trim is the sketch-modify hunt's area.
- Unit suite: "Ran 6935 tests in 1818.253s", "FAILED (failures=1, skipped=24)". The one failure is the
  theme check ("Changed: viewer_settings_dark"); develop has corrected it since (fdcfe006).

On 2c702698 (develop as it is now, this branch included):

- `sketch_value_units`, `sketch_undo_half_way`, `sketch_same_spot`, `sketch_as_clicked`,
  `sketch_value_new_params`, `sketch_qa_keys`: PASS. `dimension_names_steps`: FAIL, as above.
- Unit tests `test_theme*`: "Ran 17 tests in 5.211s", "OK (skipped=1)".
- The 176 scenarios and the whole unit suite were **not** run again on this newest code.
- `check_waits.py`: fixed waits 0.

## Change list

- Undo or Redo in the middle of drawing a shape no longer breaks the sketch: the tool starts afresh.
- `2 in`, `20 mm` and `20,5` typed while drawing mean what they say, whatever the design's unit.
- A parameter name typed while drawing is no longer lost when the mouse moves.
- Splines are no longer lost by a double-click, a point caught by another point, or Undo half way.
- A double-click while drawing counts as one click: no more invisible 0.3 mm shapes.
- A circle clicked onto a line or edge stays where you clicked it and no longer resizes the other shape.
- Shapes drawn on the grid have the grid's exact sizes.
- Too wide arc slots, ellipses with no sensible size and rectangles of no width are refused in words.
- A value that makes no sense (`1e999`, `nan`, `10/0`, `5 kg`) is refused in words and the shape stays;
  the next value typed replaces it.
- A polygon's Sides and a conic's Rho take formulas.
- An angle typed with the pointer on the other side of the line is no longer ignored.
- Picking another tool while the text box is open gives the clicks to that tool; a finished text is kept.
