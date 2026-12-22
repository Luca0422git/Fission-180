# Hunt report: tests that fail only sometimes (`hunt/flaky`)

What each failure was, how to make it happen at will, and what was done. Times are UTC, 2026-12-21.
GitHub's test artifacts cannot be downloaded from the sandbox (its network refuses the storage
host), so everything here comes from the job logs and from runs in the sandbox.

## Fixed

### 1. A tool key held down could start its tool twice (hunt_undo [held_check], run 50865912305)

- **What went wrong:** E held a moment opened Extrude, then opened it again, and the face picked for
  it was gone.
- **Cause:** on Linux (X11) a held key arrives as release + press pairs. Qt marks a pair as a repeat
  only when the press is already in its queue as it handles the release. With an idle window it often
  is not, and the press looks like a new one. Measured with a key held for 25 s on an idle window:
  572 presses, 465 of them not marked. `QShortcut.setAutoRepeat(False)` lets those through. The test
  let go after the first repeat, so it seldom met one.
- **Shown:** an unmarked release + press put on the open dialog gives GitHub's failure exactly
  (`('ExtrudePanel', [], ...)`). The new scenario `keys_held` failed before the fix: Extrude asked for
  7 times, 7 presses not marked, 0 marked.
- **Fix:** both halves of such a pair carry the same X time (346 of 346 measured); a finger never lets go
  and presses again within 0 ms. `fission180/held_key.py` compares the two times. It has no time window,
  so it does not swallow a key pressed twice on purpose, which the guard taken out today did.
  Windows marks its repeats itself: nothing is watched there.
- **Checks:** `keys_held` (new), `test_held_key` (new), and hunt_undo, sketch_glyphs,
  sketch_offset_dialog, sketch_infer_undo, tool_switch_any, keys.

### 2. sketch_explain [a_not_locked], "the palette says 2 left to define" (run 50878752766)

- **What went wrong:** nothing in the app. The palette's note is read again every 0.3 s; the test read
  it right after the click, on a quick machine before that.
- **Shown:** with the palette's timer slowed to 4 s the check fails every time with GitHub's message.
- **Fix (test):** the harness's "has the app settled" now also waits for the palette's note, as it does
  for the palette's Linetype button. With the 4 s timer the check then waits and passes.

### 3. Open brought the wrong design to the front (found on the way, not a flaky test)

- **What went wrong:** with "Wheel 2" and "Wheel" both open, opening "Wheel" (Data Panel, Home, a linked
  component's Open) showed "Wheel 2". Two designs of one name from different folders: always the first.
- **Cause:** `drawing_ui.show_design` looked for the tab whose title *begins* with the design's name.
- **Fix:** the tab is found through the design's own 3D view.
- **Check:** `files_open_similar_names` (new; 3 of its 7 checks failed before).

### 4. extrude_cut_drag_live [while_dragged] (new; 1 of 3 under --stress in the sandbox)

- **What went wrong:** nothing a person sees. The check wanted the *live* picture at every move of the
  drag. When a move comes late the dialog takes it for a rest, builds the exact cut and shows its still
  red picture instead, until the next move.
- **Shown:** in every sample without the live picture (moves 11 and 37 in two more failing runs) the
  still red picture was there.
- **Fix (test):** the cut's picture, live or still, must show at every move, and the live one at more
  than half of them. The colour is read at the first move from the 20th on that shows the live picture.

### 5. A formula typed for a shape being drawn could vanish (sketch_value_new_params [d_drawn2])

"D the next circle was drawn", about 1 run in 6 on a busy machine. Two bugs in the app, each of which gives
exactly that failure. Which of the two hit in a given run cannot be told afterwards; both are fixed.

- **A nudge of the mouse threw the formula away.** At every pointer move FreeCAD gives the keyboard to its own
  value box. Fission's text box on top took that for a click elsewhere and closed. Shown: "=Di", a small
  move, "a + 3", Enter: no circle, every time. Another window in front for a moment did the same.
  Now only a click in the view drops the text; the text box takes the keyboard back, and a key that
  arrives in between is passed on to it.
- **The new circle's box could be taken for the last one's.** Fission remembered the box last typed into, and
  compares boxes by their address in memory. FreeCAD makes new boxes for every shape, at the same few
  addresses again and again (one address served 7 of 15 circles). When two in a row matched, the new
  box counted as already typed into, and "=Dia + 3" went into FreeCAD's number box (seen: "=Dia mm").
  A box is now forgotten when FreeCAD deletes it.
- **Checks:** the scenario now nudges the mouse in the formula and before Enter, and looks that the last box is
  forgotten. With the old code 3 of its 79 checks fail, "the next circle was drawn []" among them.
- 52 undisturbed tries under load never failed: only forcing the order showed it.

## Found, not fixed

### exchange_get_latest [l6_opened]: explained and fixed on 2026-12-22 (`next/shell`)

- **The cause**: FreeCAD's own model tree lives on, hidden behind the browser. Its Sync View (on by
  default) brings the design with the selection to the front 0.1 s after every change of the
  selection (`TreeWidget::onSelectTimer` > `selectItems` > `syncView`). The right-click selected
  Wheel's row in Cart at about 100 ms, Open ran at 120 ms, the timer at 202 ms: Cart was back. Not the
  menu and not the window's keyboard. Opening 0.03 s after a selection showed it every time, 0.3 s never.
- **The fix**: Sync View is off while the browser stands in for that tree (`browser_ui._tree_sync`; the
  user's own value comes back with FreeCAD's tree). The second `_to_front` a moment later is gone.
  Check: `tab_after_selection` (without the fix: "Two stays in front: One").
- What was tried before that:

- **The fix on develop did nothing, and its explanation was wrong.** `versions_ui._keep_in_front` (the
  0.25 s window) starts by asking for the open menu and gives up when there is none. Qt has always
  closed the menu before its entry runs (checked: exec and popup, click and Enter, a submenu), and the
  browser runs the entry later still. So it returned at once, every time. It is taken out.
- **Not the cause** (each forced on purpose, Wheel stayed in front): the window losing the keyboard
  before, during or after Open and getting it back, in seven orders, with the keyboard in the browser
  or in the 3D view; Wheel's tab having another title at that moment; the file opened once more while
  loaded. Also 120 Opens from the menu with varied pauses (0 wrong), and about 20 runs of the scenario.
- **What is there now:** L6 notes every design and tab that comes to the front, when, and from which
  line. The next failure on GitHub prints that list in its message: start there.

## Not reproduced / already fixed

- **surface4_presspull**, stuck for 360 s (runs 50391921285 and 50405194783, 2026-12-18): that was the
  garbage collection deadlock, fixed the same night (`e9b9da0b`). 3 of 3 under --stress here.
- **auto_operation_into [r1_in]** (run 50201012653): the scenario forces that order with its own clock
  since. 3 of 3 under --stress here.
- **cam_setup, 11 mm for 10** (headless): left to hunt/manufacture as asked. 0 failures in 2 runs here.

## Tests run

- Golden twice: `{'pass': 720, 'xfail': 2}`, all passed. Headless twice: 1099 calls, 0 failed, all passed.
- Unit: 6740 tests OK (before fixes 3 to 5); the `test_s*` files again after fix 5: 1330 OK.
- Scenarios, 3 times each under --stress: 24, all 3 of 3 but extrude_cut_drag_live (2 of 3, fix 4).
- Scenarios once under --stress: 61 passed, 0 failed. Once at normal speed: 31 passed, 0 failed.
  **The sweep of all of about 1,010 scenarios is not finished** (stopped to keep the session small): one
  pass under --stress takes 10 to 12 hours in the sandbox.
- After fix 5: 15 sketch and key scenarios once each, all passed (sketch_value_new_params, book_sketch_c_names,
  book_sketch_c_scale, book_sketch_b_dimension, sketch_qa, sketch_qa_keys, sketch_tools_circles, _draw, _slots,
  _audit, sketch_options, sketch_everyday_part, sketch_glyphs, sketch_infer_undo, keys).

## Change list

- Linux: holding a tool's key down no longer opens the tool twice (Extrude lost the face picked for it).
- Opening a design brings that design to the front, also when another one's name begins the same.
- Sketch: moving the mouse while typing a formula or a name for a line, rectangle or circle no longer throws
  it away, and the next shape's formula is no longer lost now and then.
