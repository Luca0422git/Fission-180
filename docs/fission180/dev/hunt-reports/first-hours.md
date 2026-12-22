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
17. **After a click on an area the size typed next became a taper.** The taper disc turned up right
    under the resting mouse and counted as pointed at: 10 and Enter gave 10 degrees and "The distance
    must not be zero". A handle counts only once the mouse was moved onto it
    (`taskui.ArrowValueBox.handle_hovered`). `first_hours_cable_clip` A (failed in most runs under load).
18. **"2, Enter" beside the arrow took the 2 and left the dialog open.** OK waited for Enter to be let
    go of, and FreeCAD's progress bar drops key releases while the design is computed
    (`Gui/ProgressBar.cpp`): a slow PC or a heavy part. The press is enough now when the release does
    not come within half a second (`preview.EnterKey`; Fillet and Chamfer too).
    `first_hours_careless` E, and `first_hours_name_tag`, `first_hours_knob` at times.

19. **On newest `develop` Enter was OK twice at once in Fillet and Chamfer** ("Fillet could not finish:
    ... already deleted"): the guards every dialog has got today came on top of Fillet's own.
    `taskui.Panel._guard_keys` leaves them out. `first_hours_bracket` E (failed twice).

Commits: 361e8a55 (1, 2, 3, 4, 6, 9, 10, 14, 16), ef809f29 (5, 7, 8), 6977d3d7 (11, 12, 13), and the
merge 8f9b6811 (3, 15); 17 and 18: "A size typed after a click goes to the
distance"; 19: "Enter is OK once in Fillet".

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
- `gaps_extrude_taper_to` failed once in the long run ("QFont::setPointSizeF: Point size <= 0
  (-0.75)") and passed on its second try and alone afterwards. No cause found; no font is set here.
- After a click on empty space or Undo, FreeCAD's empty "Sketch Edit" box with two bare icons sits under
  the Sketch Palette. Harmless, but it means nothing to a beginner.

## Not reproduced

- (none)

## Tests run

On the last code (`develop` 6db3bf26 merged in), three side by side, all on the first try:

- `first_hours_careless` PASS (19 checks), `_bracket` PASS (25), `_knob` PASS (26), `_cable_clip` PASS
  (26), `_name_tag` PASS (41), `_phone_stand` PASS (25), `_mug` PASS (23), `_wall_hook` PASS (48),
  `_box_lid` PASS (26), `sketch_undo_keeps_part` PASS (22), `timeline_undo_hunt` PASS (80).
- `fillet_qa` PASS (114), `fillet_qa_chamfer` PASS (64), `dialog_enter` PASS (83), `hunt_undo` PASS (119).
- Again and again, four side by side: `_name_tag` 6 of 6, `_knob`, `_cable_clip` and `_bracket` 4 of 4
  each (before: cable clip failed 3 of 3, knob 6 of 10).

The sessions' own mistakes that made them fail at times, all in `beginner_input.py`: keys and
double-clicks were let go of only after the program had answered (Ctrl+Z repeated, a double-click
became two clicks); a click came before the dialog had closed; an old timeline icon was clicked.

One merge earlier (a09d7045): `sketch_open_outline` PASS (32), `value_box_wrong_and_exact` PASS (47),
`gaps_extrude_taper_to` PASS (172), `extrude_feel_keys` PASS (34), `primitives_qa_keys` PASS (52),
`polish2_value_boxes` PASS (63), `save_enter` PASS (88).

Before fixes 17 and 18, on 8f9b6811: a wide run of other scenarios, stopped part way at the parent's
request: 91 PASS, `gaps_extrude_taper_to` FLAKY (failed, then passed). Not run: the rest of the 252.

Unit tests: "Ran 6848 tests: FAILED (failures=4, errors=1, skipped=24)", but the sources were merged and
edited under that run. Its four files again afterwards: `test_hover_ghost_cache`, `test_neon_extras`,
`test_edge_kinds_freecad` OK; `test_presspull_complex_freecad` failed
  once by time (0.91 s, limit 0.9 s, with other tests beside it) and is OK alone. The whole unit suite was
not run again on the last code. `check_waits.py`: 0 fixed waits, 0 timer paced.

## Change list

- Ctrl+Z after changing a finished part's sketch no longer makes the part disappear.
- A sketch whose outline is not closed can still be seen after Finish Sketch.
- Press Pull, too, says when a sketch's outline is open, and shows where.
- Typing a size before picking something no longer turns the view: the number waits in the dialog.
- A size typed right after clicking an area is the distance, never the taper angle.
- Enter closes a dialog also on a slow PC or with a heavy part.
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
