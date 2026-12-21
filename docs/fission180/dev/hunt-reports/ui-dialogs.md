# Hunt report: ui-dialogs (branch hunt/ui-dialogs)

The interface: every ribbon command started wrong, Esc and Enter, Tab, the browser's and the
timeline's right-click menus, small windows, the three looks, and a careless user (a random but
repeatable one).

## Fixed

1. **Everything disappeared after Undo.** Open a sketch (right-click > Edit Sketch), Finish Sketch
   without changing anything, Ctrl+Z: every body made after that sketch was hidden, an empty window.
   Cause: the later steps are hidden while a sketch is open, and FreeCAD shows them again inside its
   own "Sketch recompute" undo step, so undoing it hid them. Commit f753d535; the first-hours
   hunter fixed the same bug in `sketch_eyes.py`, the parent kept that one, and so does this
   branch. Check: `sketch_finish_undo` (failed: both bodies hidden after the Undo).
2. **New Component could not be ended with the keyboard** while the focus was in the 3D view: neither
   Esc nor Enter did anything (lead 1). The same held for every Fission dialog without key guards of
   its own: Move to Component, Create Drawing, Refold, the flat pattern's exports, Change Active
   Units. `taskui.Panel._guard_keys`, `browser_ui.UnitsPanel`. f753d535. Check: `sweep_solid_modify`
   (12 cases failed). Only New Component's failure was seen; the others are fixed by the same code,
   from reading it.
3. **Create Sketch refused a flat face on the first click** ("A sketch goes on a flat face or a
   plane") when a body of a component was still selected: FreeCAD takes a click on such a part for
   its parent, the whole component. The selection is cleared as the command starts waiting.
   `sketch_ui.SketchPicker`. 7468f76c. **Joint Origin** ignored the first click the same way:
   `joints_ui.JointOriginPanel`, 19e56a93. Checks: `sketch_undo_too_far`,
   `pick_after_body_selected` (both failed before). Mirror and Rectangular Pattern were tried: fine.
4. **Ctrl+Z in a sketch with nothing drawn yet** closed the sketch and opened it again (a blink); on
   another component's face it also printed red errors ("TempoVis.restore: failed to restore"). It
   only says that there is nothing more to undo now. `commands._undo_would_leave_sketch`. 7468f76c,
   19e56a93. Check: `sketch_undo_too_far` (failed). Found by `monkey_sketch`.
5. **User Coordinate System in a new design** gave two windows of FreeCAD's, "Active Body Required" and
   "Error". It opens its dialog now; Cancel leaves the design empty again. `commands._body_for`,
   `commands.ensure_body`. 007853ea. Check: `ucs_no_body` (failed). Found by `monkey_solid`.
6. **Find in Window on a construction plane or axis** did nothing but write a warning: their shapes
   have no end. `view_fit.object_box`. 00c809e2. Check: `find_in_window_plane` (failed). Found by
   `sweep_menu_browser`.
7. **Remove took the whole body away when only a sketch (or a timeline step) was selected.** It opens
   its dialog and asks now. A face, an edge or the body itself still means the body.
   `remove_ui._target`. f753d535. Check: `wrong_selection_remove` (failed); `modify_remove` still passes.
8. **FreeCAD's own "Addon Manager Warning" window** (lead 3). Fission 180 asks the same in its own
   words now, with Cancel as the default; the answer is kept, once. `scripts_ui.addon_manager_allowed`.
   f753d535. Check: `ribbon_sweep` with the UTILITIES tab (failed).
9. **Neon Lights: number boxes showed only the down arrow.** `neon_frames`, `neon_qss_chrome`.
   be85a4ab. Check: `test_neon_style`.
10. **Mirror asked for "the bodies to pattern"**: it says mirror. `pattern.check`. be85a4ab. Check:
    `wrong_selection_remove` (failed).
11. **ribbon_sweep (test, lead 4)**: it closes the FreeCAD Tools menu (that stalled it for 30 s),
    knows the windows that are meant to open, and sweeps the UTILITIES tab too.

## Found, not fixed

- **Dark and Light: number boxes have no arrows**, and they and the drop-downs have old-fashioned
  bevelled corners (Neon has rules for them, `theme._QSS` has none). Not touched: Luca said on
  2026-11-20 that Dark and Light must not change, and `look_unchanged` holds them to that. **Worth
  asking him**; the change is three style rules and new baseline pictures.
- **User Coordinate System is FreeCAD's own dialog** ("Attachment mode", "Reference2"...), and OK with
  nothing picked asks FreeCAD's question. OK with picks that do not go together keeps a coordinate
  system that prints "AttachEngine::getInertialPropsOfShape: provided shapes are incompatible" at every
  later rebuild (`monkey_solid`, seed 11). A Fission dialog for it is new work.
- **Tessellate, Move/Copy, Combine and Split Body take the body of a selected sketch.** Their dialogs
  show what they took and wait for OK, so nothing is lost; left as it is.
- **Lead 2 (Create Sketch and Text with a face selected make the sketch at once, Esc leaves it)**: kept.
  From what I know of Fusion it does the same: a planar face selected first starts the sketch at once,
  and Esc ends a tool, never the sketch. I had no Fusion and looked up no page for this.

## Not reproduced

- Tab running against the eye: the Tab key was pressed through every Fission dialog the sweeps open;
  none did.
- Dialogs squashed on a small window: only for a moment while FreeCAD's panel opens; it then scrolls.

## New lasting tests

- `command_sweep.py`, used by `sweep_solid_create|modify|rest`, `sweep_surface`, `sweep_mesh`,
  `sweep_sheet_metal`, `sweep_plastic`, `sweep_utilities`, `sweep_animation`, `sweep_manufacture`,
  `sweep_simulation`, `sweep_empty_design`, `sweep_no_design`: every command with nothing or the wrong
  thing selected, ended with Esc (over the view, and where the focus is) and Enter.
  Not swept: the DRAWING and FLAT PATTERN tabs.
- `menu_sweep.py` (`sweep_menu_browser`, `sweep_menu_timeline`): every right-click entry of every kind of
  row, then Esc, then Undo.
- `dialog_sizes.py` (`dialogs_small_solid|light|neon`): the dialogs on a 1024 x 640 window.
- `monkey.py` (`monkey_solid`, `monkey_sketch`): a careless user; `MONKEY_SEED` / `MONKEY_ACTIONS`.
- They are long (2 to 6 minutes each when four run at once): the parent may want to watch the CI
  parts' length.

## Tests run

On 356355ee (merged with `develop` 2aa714c2), 37 scenarios, three at a time: **36 passed, 1 failed**.

- `sweep_no_design: FAIL (551 checks)`: a mistake in the test (Esc in a 3D view that is not there with
  no design open). Fixed in 037c9a6251, then `sweep_no_design: PASS (551 checks)`.
- Passed: every other scenario under "New lasting tests", the six checks of the fixes, and
  `book_components_new`, `book_sketch_a_undo`, `components_basic`, `dialog_enter`, `look_unchanged`,
  `modify_remove`, `neon_chrome`, `prefs_sweep`, `ribbon_sweep`, `sketch_sweep`, `tool_switch_any`.
- All unit tests: `Ran 6983 tests in 2908.829s`, `FAILED (failures=3, skipped=24)`:
  - `test_big_part_speed_freecad`: with the machine busy; passed alone on a quiet one, and so did
    `test_presspull_complex_freecad`, which had missed its time limits in an earlier run.
  - `test_dimension_double_click_quest` (failed on plain `develop` 2aa714c2 too) and
    `test_shape_id_freecad` (`seam_edges` has no `_stamp`; not a file of this hunt).

After merging `develop` 6db3bf26da (ff20be19cf) those last two, `test_ai_docs_review` (it failed
earlier, on `develop` too), `test_neon_style` and `test_unknown_names`: `Ran 37 tests`, `OK`. The whole
unit suite and the long sweeps were not run again after that merge. Scenarios run again on it:

`find_in_window_plane` 7, `monkey_sketch` 171, `pick_after_body_selected` 4, `sketch_finish_undo` 21,
`sketch_undo_too_far` 13, `sweep_menu_timeline` 52, `ucs_no_body` 12, `wrong_selection_remove` 9: all passed.

## Change list

- Undo after looking into a sketch no longer makes your parts disappear.
- Esc and Enter work in New Component and the other small dialogs, wherever the mouse is.
- Create Sketch and Joint Origin take your first click, also when a part was still selected.
- Ctrl+Z in an empty sketch no longer closes and reopens it.
- User Coordinate System works in a new design.
- Find in Window works on construction planes and axes.
- Remove no longer takes a whole body away when only a sketch was selected.
- The question before the Add-on Manager is in Fission 180's own words.
- Neon Lights: number boxes show both arrows. Mirror's message says mirror.
