# Hunt report: ui-dialogs (branch hunt/ui-dialogs)

Work in progress.

## Fixed

1. **Everything disappeared after Undo.** Open a sketch (right-click > Edit Sketch), Finish
   Sketch without changing anything, Ctrl+Z: every body made after that sketch was hidden, an
   empty window. Cause: the later steps are hidden while a sketch is open, and FreeCAD shows them
   again inside its own "Sketch recompute" undo step, so undoing it hid them. `sketch_mode.py`
   (`_keep_shown`). Check: `sketch_finish_undo` (failed: tips hidden after Undo).
2. **New Component could not be ended with the keyboard** while the focus was in the 3D view:
   neither Esc nor Enter did anything. The same held for every Fission dialog without key guards of
   its own (Move to Component, Create Drawing, Refold, the flat pattern's exports, Change Active
   Units). `taskui.Panel._guard_keys`, `browser_ui.UnitsPanel`. Check: `sweep_solid_modify`
   (12 cases failed).
3. **Remove took the whole body away when only a sketch (or a timeline step) was selected.** It
   now opens its dialog and asks. A face, an edge or the body itself still means the body.
   `remove_ui._target`. Seen by `sweep_solid_modify` (its report).
4. **FreeCAD's own "Addon Manager Warning" window** came before the Add-on Manager. Fission 180 asks
   the same in its own words now, Cancel first; the answer is kept, once.
   `scripts_ui.addon_manager_allowed`. Check: `ribbon_sweep` with the UTILITIES tab (failed).
5. **ribbon_sweep** (test): closes the FreeCAD Tools menu (it stalled for 30 s), knows the windows
   that are meant to open, and sweeps the UTILITIES tab too.
