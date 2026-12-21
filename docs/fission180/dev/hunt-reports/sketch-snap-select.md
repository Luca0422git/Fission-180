# Hunt report: snaps, selecting in sketches, sketch planes, 3D sketches (2026-12-21, branch hunt/sketch-snap-select)

Method: probe scripts in the real window that use a sketch the way a careless beginner does (every
kind of face, wrong order, Esc half way, real mouse buttons, Undo and Redo after each step), with
parts in components that were moved, turned and copied. Every fix below has a scenario; each was run
on the old code too and failed there for the reason given.

## Fixed

1. **Ctrl+Z after Finish Sketch made the parts disappear.** Three bodies; edit the first sketch, draw a
   circle, Finish Sketch, Ctrl+Z: an empty view, every eye shut. What comes after a sketch is hidden
   while it is open; FreeCAD shows it again inside the undo step it records as the sketch closes, so
   Undo took the showing back too. New `sketch_eyes.py`: undoing or redoing that step turns no eye.
   Commit 6eaf99ce31, check `sketch_undo_shown`.
2. **Select everything in a sketch on a face, Delete: the whole program crashed.** The projected edges
   went first, then FreeCAD's Delete was asked for corners that were gone with them. Whatever else is
   selected now goes first, in one undo step (it was two). The same order mistake could delete the wrong
   dimension. A circle's centre or a free end selected alone: a tip says why it stays (it did nothing
   and left an empty undo step). `sketch_mode._delete_projected`, `_delete_rest`. Commit a99708b3d9, check
   `sketch_delete_everything`.
3. **A sketch in a component that was moved or turned opened back at the design's origin**, off the part,
   the camera looking the wrong way, every click landing somewhere else. FreeCAD was told only the
   sketch, not the way to it through the component. `sketch_ui._set_edit`. Commit 9193c9c476, check
   `sketch_moved_component`. (This may be part of "I could not sketch" reports with moved parts.)
4. **In such a sketch a double-click on a dimension did nothing** (and the Line's end point, Text and the
   areas did not see what was under the pointer): `sketch_select.lit_names`. Commit a99708b3d9; found by
   running the sketch scenarios with every sketch opened that way (see Tests run).
5. **A sketch on a face of a linked copy (Copy, Paste) of the component being edited made the design a
   loop for good**: "the graph must be a DAG" at every change, never worked out again, in the end an
   invalid part. The same with Extrude on the copy's face and with CONSTRUCT planes and axes. The work
   now goes on the original, as in Fusion every copy gets it, and a tip says so.
   `instances.original`, a guard in `components.reference_binder`. Commits bc89b7c13a, 80a7039c49, check
   `sketch_on_linked_copy`.
6. **Esc did not end Project once it had projected something**: the next click on a face projected it
   too. FreeCAD left the tool's cursor on the view and Fission read from it that the tool still ran. The
   same with Enter and when another tool starts. `SketchSession._drop_cursor`. Commit a99708b3d9, check
   `sketch_esc_click`.
7. **A formula typed for the next circle or rectangle was dropped now and then** (`Dia=12`, Enter, next
   circle, `=Dia + 3`): the new value box often stands at the memory address of the last one and was
   taken for it. This is why `sketch_value_new_params` was flaky: on develop it failed 4 of 5 runs,
   now 12 of 12 pass, and the check forces the case. `SketchSession.typed_in`. Commit 52f5592666.
8. **Look At** did nothing for a sketch, a body or two things selected, and with a line of the open sketch
   selected it turned the sketch edge-on. A click on a face's edge counts for the face. Look At waiting
   for its click now gives up when another command starts (Look At, Create Sketch, a face: the view
   turned and no sketch came). `look_at_ui.py`, `recent.py`. Commits fe76dfad70, 26dab55e61, check
   `look_at_selected`.
9. **3D Sketch: Ctrl+Z in the middle of a 3D line put the flat Line tool in its place**, without a word.
   The arrows on a 3D point stayed where an undone move had put them, also when the point was gone; 0
   typed there was refused; Ctrl+Z past the beginning switched 3D Sketch off; a click in the middle of a
   manipulator square drew on another plane from some sides. Commits 971c001235, a4ad5996a0, check
   `sketch3d_undo`.
10. **A right-click in the middle of a selection box** opened a menu that took the left button's release:
    that box and the next one selected nothing and a hand stayed on the view. In sketches and in the
    model. Commits f48851d83c, 26dab55e61, check `sketch_box_right_click`.

## Looked at and sound

Create Sketch on all 13 faces of a part with a tapered post and a cylinder (tapered walls, faces of
later steps, the underside: right plane, right way up, camera square to it, its edges projected, one Undo
each); a curved face is refused with a tip and a flat one can be clicked straight after. Origin planes
hidden inside a solid (picked in the browser), a plane selected first, an edge or body selected first,
the button pressed twice, a real double-click on a face or a square, a click on nothing, a hidden body,
another body, another component's turned face, an offset plane (moved: the sketch follows; deleted).
Window, crossing, Ctrl and Shift boxes, a box released outside the view, Esc in a box, chains by
double-click (rectangle, open chain, circle, projected edges), Delete and Undo of each. VR's hold on
a snap (`sticky_snap`, `grid_held`): read with its unit tests, nothing found.

## Found, not fixed

- **A box or window does not take 3D curves**, so select everything and Delete leaves 3D lines (a click
  on one and Delete works). A missing feature more than a fault.
- **A sketch on a face of another component that is turned against the active one** opens square to the
  face but rolled (its X follows the active component), so the face stands askew on the screen.
- **A** (Appearance) typed in a sketch with no tool running closes the sketch. By design today; a
  beginner may not expect it.
- `run_tests.sh`: runs started at the same moment race for `AppRun-fission180-tests`; the loser draws with
  other fonts, and `look_unchanged` then fails. Alone it passes.

## Not reproduced

- "After extruding I could not sketch" (Luca, on the Quest): on the desktop Create Sketch after an extrude
  worked in every order tried. Two causes that would look like it are fixed: 1 and 3.

## Tests run

On the branch merged with develop fd5cca3c80 (the last merge):

- 159 scenarios of the area (every `sketch*`, `book_sketch*`, `selection_*`, `construction*`, `look*`,
  `hunt_navigation*`, `view_origin*`), in four parts: "all passed" four times.
- `test_theme_identity`: OK.

On the branch merged with develop 2aa476d4de (one merge earlier, all fixes in):

- 244 scenarios (the above, components, copies, extrude, timeline, undo, text, view...): 239 PASS, none
  failed; the other 5 names were misspelt in my list and passed when run by their names.
- VR: vr_app, vr_beta, vr_controls, vr_menus, vr_panels, vr_pointer, vr_quit: "all passed".
- Unit: "Ran 6904 tests", "FAILED (failures=5, errors=5, skipped=42)". Run in a copy holding only the
  module and the tools: 7 of the 10 need the rest of the repository and pass in it.
  `test_dimension_double_click_quest`: mine, its stand-in for FreeCAD lacked the names FreeCAD gives; put
  right, with two more cases. `test_theme_identity`: failed on that develop too, right since.
  `test_presspull_complex_freecad`: only its speed limits (1.06 s, allowed 0.9), the same on plain
  develop with the machine busy.
- Headless: "1102 calls, 0 failed"; agent "81 checks, 0 failed"; rebuild "177 checks, 0 failed"; recognize
  "71 parts, 0 failed"; docs examples "259 items, 6 failed", the same six on plain develop 2aa476d4de.
- `sketch_value_new_params`: develop 1 of 5 passed; with fix 7, 12 of 12.
- The sketch and text scenarios with every sketch opened through its component (a throw-away change): two
  faults found that way (4 and 6), the rest passed.

Not run: the golden models, `xr_check.sh`, and the whole unit suite again after the last merge.

## Change list

- Ctrl+Z after finishing a sketch no longer makes your parts disappear.
- Selecting everything in a sketch and pressing Delete no longer closes the program.
- Sketching on a part that was moved or turned now happens on the part, not back at the origin.
- Copies of a component: sketching or extruding on a copy now changes the original and every copy; before,
  it could ruin the design.
- Esc and Enter really end Project.
- A formula typed for the next circle or rectangle is no longer lost now and then.
- Look At works on sketches and never turns a sketch edge-on.
- 3D Sketch and Undo work together: you stay in 3D and the arrows follow their point.
- A right-click in the middle of a selection box no longer loses the box.
