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

## Found, not fixed

### exchange_get_latest [l6_opened]: GitHub's failure is not explained yet

- **The fix on develop did nothing, and its explanation was wrong.** `versions_ui._keep_in_front` (the
  0.25 s window) starts by asking for the open menu and gives up when there is none. Qt has always
  closed the menu before its entry runs (checked: exec and popup, click and Enter, a submenu), and the
  browser runs the entry later still. So it returned at once, every time. It is taken out.
- **Not the cause** (each forced on purpose, Wheel stayed in front): the window losing the keyboard
  before, during or after Open and getting it back, in seven orders, with the keyboard in the browser
  or in the 3D view; Wheel's tab having another title at that moment; the file opened once more while
  loaded. Also 120 Opens from the menu with varied pauses (0 wrong), and 16 runs of the scenario.
- **What is there now:** L6 notes every design and tab that comes to the front, when, and from which
  line. The next failure on GitHub prints that list in its message: start there.

## Not reproduced / already fixed

- **surface4_presspull**, stuck for 360 s (runs 50391921285 and 50405194783, 2026-12-18): that was the
  garbage collection deadlock, fixed the same night (`e9b9da0b`). 3 of 3 under --stress here.
- **auto_operation_into [r1_in]** (run 50201012653): the scenario forces that order with its own clock
  since. 3 of 3 under --stress here.
- **cam_setup, 11 mm for 10** (headless): left to hunt/manufacture as asked. 0 failures in 2 runs here.
