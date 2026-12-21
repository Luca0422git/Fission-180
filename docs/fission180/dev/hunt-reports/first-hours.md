# Hunt report: first-hours (branch `hunt/first-hours`, 2026-12-21)

Whole sessions as a beginner works, on the PC, with the X server's own mouse and keyboard and a new
install's settings (grid snap, layout grid and "Scale entire sketch at first dimension" on; most
older scenarios switch these off). Nine sessions stay as scenarios (`first_hours_*`), from an empty
design to a saved file and an STL, each with a beginner's mistakes on purpose. Their input helper is
`Fission180Tests/gui/beginner_input.py`; every Ctrl+Z and Ctrl+Y made through it also checks that no
part that was in view vanished.

## Fixed

1. **Ctrl+Z after Finish Sketch made the whole part vanish.** Draw a plate, extrude it, open its
   sketch, change a size, Finish Sketch, Ctrl+Z: an empty view, the body's eye closed. Cause: while a
   sketch is open its part is hidden; FreeCAD shows it again inside the undo step it records as the
   sketch closes ("Sketch recompute"), so undoing that step hid it. Now what is shown stays as it was
   (`sketch_mode._keep_shown`). Proven on plain `develop`: `sketch_undo_keeps_part` fails there.
2. **A shape that is not closed was invisible after Finish Sketch**: FreeCAD's near-black lines on
   the dark view. They are drawn blue (white when fully constrained), as in the open sketch
   (`sketch_line_look.py`; only what is drawn, the file is untouched). `first_hours_phone_stand` A.
3. **Nobody said that the shape is not closed.** Also found and fixed by the `sketch-profiles` hunter
   with red rings at the open ends: at the merge theirs was kept and mine taken out. Added on top:
   Press Pull shows the rings and says it too, and Extrude goes on saying it while a distance is typed.
   `first_hours_phone_stand` B.
4. **A size typed before anything was picked spun the view away** (FreeCAD's keys 0-6: "3" is the view
   from the right). It goes into the tool's value field now; also when the keyboard was still on the
   Tasks panel after a dialog closed, where the typed size missed every tool's box. With no tool open
   the digits do nothing. `first_hours_name_tag` B, C, `first_hours_bracket` B, `first_hours_mug` A, C.
5. **Deleting one step broke others it has nothing to do with.** A plate joined to a pipe, two screw
   holes in the plate, the pipe deleted: the holes swung out of the plate, or the deleted pipe stayed
   in the part. Cause: the plate's back face got a new name and its own axes turned 90 degrees.
   Sketches (a Hole's too) keep lying as they lay when their face is the same one
   (`timeline_ops._hold_frames`, `picks.reattach`). `first_hours_wall_hook` D.
6. **Holes left in the air said nothing.** A bracket made shorter, its holes beside it: gone without a
   word. A hole or cut that cuts nothing is yellow in the timeline and says why (`idle_steps.py`).
   `first_hours_bracket` D.
7. **A step whose hidden pieces failed looked fine** (a Pipe whose sketch was deleted): red with the
   reason now (`timeline_ops._helper_failure`). `first_hours_wall_hook` E, F.
8. **A sketch on a face opened sideways or upside down** when the part was drawn on the Front or Right
   plane or turned (a knob's top: TOP on its head, text too). New sketches on faces: Y points up, on a
   level face X is the design's X, which is what parts drawn on XY, boxes and cylinders already did
   (`sketch_ui._set_upright`; existing sketches are not touched). `first_hours_knob` C.
9. **On a mug no origin square could be clicked**: they are drawn over the round wall, and the answer to
   a click was "click a plane". Create Sketch: a square over a curved face takes the click.
   `first_hours_mug` B.
10. **The first dimension put on a finished part's sketch shrank the whole part** ("Scale entire sketch
    at first dimension"): not any more once a step uses the sketch. `first_hours_bracket` C.
11. **Ctrl+S in an open sketch threw you out of it.** The sketch is open again after Save or Cancel,
    looked at as before. `first_hours_careless` A.
12. **"-5" and Enter in a dialog's field left the dialog open** (FreeCAD's box took the Enter): one
    Enter, also "-2.5 cm". `first_hours_careless` C.
13. **After a refused value the next number was glued on** ("abc10", "0-5"): it replaces it.
    `first_hours_careless` B, C.
14. **Sketch Offset refused -2** ("more than 0"): a minus puts the offset on the other side, as in
    Fusion. `first_hours_box_lid` C.
15. **A number typed fast, or while the program was busy, was lost.** "10mm" and Enter over the 3D
    view: Enter was taken before the digits (they reach the value box a moment later) and refused
    an empty 0, and the m opened Move. Keys typed behind a digit now follow it in order
    (`taskui.TypeOverView._follow`). `first_hours_careless` E; found because `first_hours_cable_clip`
    and `first_hours_knob` failed at times with three programs side by side.
16. Dialogs named a sketch by FreeCAD's name ("Sketch001") where the browser says "Sketch 2".

Commits: 361e8a55 (1, 2, 3, 4, 6, 9, 10, 14, 16), ef809f29 (5, 7, 8), 6977d3d7 (11, 12, 13), and the
merge of develop (3, 15).

## For the merge

- Outside my area, small changes in `taskui.py` (TypeOverView, `Panel.typing_field`, `_FractionEnter`),
  `timeline_ops.py` (`settle`, `problem`, `remember_references`), `sketch_mode.py`, `shortcuts.py`
  (`PARKED_ALWAYS` holds FreeCAD's view keys).
- 8 changes the coordinates of **new** sketches on faces of parts drawn on XZ or YZ. A test that writes
  raw sketch coordinates there may need `h.to_sketch`.

## Found, not fixed

- **The box beside an arrow shows no preview while you type**, only after Enter (which is OK already).
  The dialog's own field does. Fusion previews as you type. Not a small change (limits, notes and the
  live pictures hang on it).
- Pipe / Sweep with Chain Selection on: one click on a handle drawn with sharp corners takes one line,
  not the whole path (joined smoothly only: the documented reading of Autodesk's help).
- After a click on empty space or Undo, FreeCAD's empty "Sketch Edit" box with two bare icons sits under
  the Sketch Palette. Harmless, but it means nothing to a beginner.

## Not reproduced

- (none)

## Tests run

@@TESTS@@

## Change list

- Ctrl+Z after changing a finished part's sketch no longer makes the part disappear.
- A sketch whose outline is not closed can still be seen after Finish Sketch.
- Press Pull, too, says when a sketch's outline is open, and shows where.
- Typing a size before picking something no longer turns the view: the number waits in the dialog.
- A number and Enter typed fast (or while the program is busy) are no longer lost or taken as shortcuts.
- Deleting a step no longer moves holes and sketches it has nothing to do with.
- A hole or cut that no longer touches the part is marked in the timeline, with the reason.
- A step that could not be built (a pipe whose sketch was deleted) is marked red and says why.
- New sketches on a face open the right way up, also on parts drawn on the Front or Right plane.
- The origin planes can be clicked through a round wall, as on a mug.
- The first dimension added to a part's sketch no longer shrinks the whole part.
- Ctrl+S while sketching keeps you in the sketch.
- One Enter is enough after a negative number; after a refused value, just type the next one.
- Sketch Offset takes a negative distance: the offset goes to the other side.
- Dialogs call sketches by the names the browser shows.
