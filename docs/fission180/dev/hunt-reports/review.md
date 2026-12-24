# Hunt report: review (the code of 12-17 to 12-21)

Branch `hunt/review`. Read: `git diff fission180-v0.1.0-beta.4.5.0..origin/develop -- src/Mod/Fission180`
(828 code files, 64,509 added lines). Nobody reads that line by line in one evening: every added module
global, cache key, observer, event filter, timer, clock, `openTransaction`, thread and broad `except` with a
reassuring answer was listed by script and looked at; the files behind the suspicious ones were read.

## Fixed

Each has a check that failed on the old code for the reason given.

1. **The "11 mm of stock for 10" on CI: found and reproduced** (`5629337e8e`). Not rounding. An operation's
   moves were remembered by when its toolpath was generated (whole seconds) and the length of its text. A Face cut
   1 mm deep and generated again within the same second 2 mm deep has a text of the same length, so the old
   toolpath was simulated (12 - 1 = 11). With the clock held still, the headless session gives the very CI message
   every time; with the text itself as the key it gives 10. This could also hide a collision in Simulate.
   `8a02e64ace`'s tolerance was not the cause (Setup2 does not go through that code); it is harmless and stays,
   hunt/manufacture found the same cause on its own; its cure (`develop`'s) is the one kept. Check:
   `manufacture_moves_check`.
2. **Answers remembered for a shape that is gone** (`c97b0696ed`). FreeCAD's `hashCode()` is an address in memory,
   and the next shape often gets a freed one's. Measured: bare shapes 200 of 200; a design with undo off (the AI
   without a window) 75 edits in a row; with undo on 1 to 2 in 300. Twelve places used the number alone: a body's
   volume in the properties readout, a value's limits, hidden seams, a sketch's areas, Shell's "no thickness
   works", auxiliary views, Auto project, surface analysis, looks, load glyphs, ghosts, a step's references. New
   `shape_id.of(shape)` holds the shape and compares with isSame. Check: `shape_id_check` (9 failures before).
3. **A drawing dimension jumped to another edge** (`c292fde3df`). Change what a dimension measures, press Esc, then
   undo anything: it measured the edge of the change you had cancelled. Check: `drawing_track_undo_check`.
4. **Drags that end without their release** (`67ef343373`, `eca5ff15e5`). A dialog takes the mouse in the middle:
   - a spline's tangent handle kept every mouse move, left four hidden Block constraints and an open undo step;
   - a handle that cannot be made, and Esc while dragging a 3D sketch point, left the undo step open;
   - a sketch text's drag too, also when the right button is pressed in the middle.
   Checks: scenarios `sketch_drags_let_go`, `sketch_text_drag_lost`.
5. **The wrong curve changed** (`67ef343373`). Tangent Handle, Toggle Curvature Display, Edit Pattern and Toggle
   Driven went on meaning the curve right-clicked before, even after another was selected, or in another design
   whose sketch has the same name (Toggle Driven: for 60 s). Now only while nothing changed (`sketch_at_hand`).
   Only Tangent Handle's case was made to fail; the other three share the code.
6. **Look At** (`fe1b3d790a`). Esc did not give it up (the keyboard is with another widget), and a command started
   meanwhile lost its first click to it. Check: scenario `look_at_gives_way`.
7. **A big design opened half set up on a slow computer** (`3f0291be9a`). Looks, used-up bodies, linked designs, an
   older version's steps and a rebuild's active body waited 5 to 10 s for the file, then gave up without a word.
   Check: scenario `slow_open_finishes` (6 of 6 gave up before). The slow file is a stand-in, not a real one.
8. **gc_main_thread: memory during long work** (`17f3eec424`). The timer cannot tick inside a long step, and every
   size the kernel refuses leaves a loop holding its shapes: 210 MB instead of 174 after a 10 s AI search.
   Recomputes and searches now look themselves, on the same thread, at most once a second: 174 MB.
9. **A mesh smoothed or turned inside out was not seen as changed** (`3b1c41601c`): the browser's ghost, surface
   analysis and Direct Edit's kept state. Check: `mesh_stamp_check`.
10. **Edit Pattern on a pattern of an older design** (`980c23d18f`) opened with the distance it had before, and OK
    put the copies back. Check: in `sketch_pattern_edit_check`.
11. **Temporary folders left behind** (`087646e2b5`) by each kernel call another program could not answer. Unit test.
    In the same commit, `joints.tidy` failing would have left its undo step open: read, not reproduced.

12. **Where two hunts meet** (`948f4e0ae8`): after a moved step made a blend one of Fission 180's own, the timeline
    recomputes once more, and what the later steps had picked then was not remembered (timeline-undo's new "remember
    once settled" meets the older blend rescue). Check: `picks_operation_check` (failed before; it plays the second
    recompute itself, not a real blend rescue).

## Read and found sound

- `gc_main_thread` itself: automatic collection off is right for the deadlock; nested event loops and modal dialogs
  tick the timer; worker threads never collect; something turning collection on again is put right in a second.
- Caches that keep the shape and compare with isSame / isEqual: drafting, fillet_robust, fillet_runout, fillet_sets,
  presspull_*, pattern, decal, delete, scale, shape_checks, refind, sheetmetal_bend_panel.
- `transactions.py`, `undo_fast`, `doc_opened`, `shell_rescue`, `seam_view`'s sensors, `plane_size`,
  `plane_resize`, `hardware_preview`, `kernel_outside`, `mesh_progress`, `android_update`, `animation_video`,
  Select Other's release, the second Enter after a sum. Dialogs whose design closes under them clean up while it
  still exists.
- Changed expectations in the tests (about 150 lines): those I followed up come from intended changes (Face covers
  the stock, corner reliefs, body names, the inlet round now builds). None was found bent to fit a bug.

- `20ace318..origin/develop`, only where hunts meet: AI values as formulas with parameters, sketch areas mended and
  followed, held keys, value boxes, timeline operations, VR pointer / panels / grid, Quest's active window, Windows
  files, every new module global. Not read: the inside of drawing_track, mesh, simulation, manufacture and joints.

## Found, not fixed

- `versions_ui._keep_in_front` decides by time (a tab coming in front within 0.25 s of the menu closing is the menu's
  doing). A slow computer can miss it. It needs a signal of what gave the focus; none was found.
- Selecting a spline's END fit point by a click selects another point lying on the same spot, so the Tangent Handle
  command (not the right-click entry, which works) says to right-click a fit point.
- `pattern_ui._picked_faces` still keys by hash alone; its text says the part cannot change while the dialog is open.

## Not reproduced

- Solids made from shells whose faces point in (`Part.Solid(shell)` then `Volume < 0`, which never fires, in
  delete_heal, presspull_local, presspull_planes, face_merge, flat_faces): 23 such calls in presspull_complex_check
  and 5 in flat_bspline_walls_check all had faces pointing out. Left as they are.
  `thread.py` does get them facing in (21 of 23), but cut, join, common and a fillet on the threaded part came out
  identical with the shell turned over first, so it is left too.
- The 11 mm by rounding: the simulation shifted by 1e-9 and 1e-7 mm in x, y and the tool's radius gave 10 each time.

## Tests run

After the later merge with the twelve hunts (conflicts in manufacture.py and manufacture_core.py settled for
`develop`'s version): manufacture_moves, manufacture_hunt, shape_id, drawing_track_undo and mesh_stamp checks pass.

Unit suite on `ec282bf3c6` (that merge), in three parts: 2281 OK (skipped as usual), 2380 OK (skipped=17), 2258 with
3 failures: `test_theme_identity` ('viewer_settings_dark' differs) **fails the same on plain `origin/develop`**;
`test_neon_panels` (2) passes alone (the split's order). Scenarios, all PASS: sketch_drags_let_go,
sketch_text_drag_lost, look_at_gives_way, slow_open_finishes, sketch_spline_handles, undo_fast; with the timeline fix
on top: timeline_browser, _2, _qa, _qa2, _qa3, _qa4, timeline_hunt_fixes, and the headless timeline_undo_hunt check
(61), lost_references and picks_operation.

On `e8a6c98117` (this branch with `origin/develop` merged):

- Unit suite in three parts side by side: "Ran 2328 tests OK", "Ran 2126 tests OK (skipped=7)", "Ran 2383 tests
  FAILED (failures=6, errors=1, skipped=17)". Of those 7:
  - `test_edge_kinds_freecad` (2): **fails the same on plain `origin/develop`** (39 checks for 51, "A revolve of the
    stubbed profile: Not do..."). It came with the last merges; the parent should look before the release.
  - `test_draft_forget`, `test_fillet_robust`, `test_legacy`, `test_neon_panels`: pass alone on this branch and on
    `develop`. My split changed the order the files run in, and they lean on what ran before.
- Headless: "headless summary: 1102 calls, 0 failed, 224 tools called, 0 missing"; agent 81 checks, rebuild 178 and
  15, recognize 71 parts: 0 failed. "docs summary: 259 items, **5 failed**": the AI's answers changed on `develop`
  (get_sketch, sketch_constraint, sketch_dimension, set_parameter, sketches.md line 112); they must be recorded again
  (`FISSION180_DOCS_RECORD=1`, then `make_ai_docs.py`), which is the parent's.
- Scenarios, all PASS: sketch_drags_let_go, sketch_text_drag_lost, look_at_gives_way, slow_open_finishes,
  sketch_spline_handles, sketch_pattern_edit, seam_lines, drawing_dimension_follow, undo_fast.

Before that last merge (`3e8b14b722`), all PASS: golden models, and the scenarios drawing_auxiliary, limits_fillet,
sketch_spline_tools, hover_after_drag, construction_plane_resize, book_cam_setup, book_cam_program,
limits_shell_draft, shell_switch_after_insert, timeline_hunt_gaps. And on the fixes as they were made:
exchange_get_latest, sketch3d_delete, book_sketch_b_dimension, hunt_navigation_2, combine_used_up_browser,
sketch_text_edit, sketch2_text_frame. The whole GUI suite was not run here.

## Change list

- Simulate and "From preceding setup" always use the toolpath just generated, never the one before it.
- A body's volume in the properties, a value's limit and Shell's "too thick" no longer come from an earlier shape.
- Undo after a cancelled change of a drawing dimension no longer moves the dimension to another edge.
- Dragging a tangent handle, a 3D sketch point or a sketch text always ends cleanly, whatever interrupts it.
- Tangent Handle, Curvature Display, Edit Pattern and Toggle Driven act on what is selected now.
- Look At: Esc gives it up, and it no longer takes the first click of the next command.
- Big designs open with all their looks, linked designs and bodies in order on slow computers too.
- Long AI searches use less memory.
- Smoothed or reversed mesh bodies show their new shape everywhere.
- Edit Pattern on patterns of older designs opens with their present distances.

For `lessons.md`: a cache key made of a time in seconds or a count is a bug waiting for a fast computer; hold the
thing itself (`shape_id.of`, the text). A check that fails "now and then" on CI: hold the clock still and look.
Do not name a scratch script after a Python package (`h2.py`): FreeCAD imports the package instead.
