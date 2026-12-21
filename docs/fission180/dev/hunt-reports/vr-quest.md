# Hunt report: vr-quest (branch hunt/vr-quest)

VR and the Quest app, driven through the pretend headset the way a person in it can: the right hand aimed,
trigger, A, B, Y, X, ≡, the number pad, the keyboard. What was used with the laser: the sketch tools for
lines, rectangles, circles, arcs, polygons, the ellipse, slots, splines and the conic; Trim, Break, Fillet and
Offset; Project; Coincident, Parallel, Equal, Horizontal/Vertical, Fix and Midpoint; Sketch Dimension; dragging points;
Extrude, Fillet, Box, Measure, the selection tools, Save, Rename, the timeline's Edit Feature, Undo and Redo.
Every tool of the SOLID, SURFACE, MESH, SHEET METAL, PLASTIC and UTILITIES tabs and every entry of the File
page was opened and closed with B (opened only, not used for a part).

Opened only, not worked in: Intersect, Include 3D Geometry, Text, the sketch's patterns, Mirror and Sketch
Scale; the Animation and View workspaces; the AI panel; the skybox and passthrough page. The
update box has its own steps in quest_mode_gui.py (they pass); I did not go further there.

An earlier hunter ran the check only (no fixes); their three leads on the laser are answered under
"Not reproduced".

## Fixed

Each has a check in `Fission180Tests/gui/quest_hunt_steps.py` (QH1-QH10, run by `quest_mode_check.sh`; alone
in under a minute with `FISSION180_QUEST_ONLY=hunt`). "Before" is what that check, or the same steps by hand,
gave on develop 42c91b20.

1. **The laser snapped to a grid nobody could see (QH1).** At true size the sketch grid shows a line every
   10 mm; the laser snapped to every 50 mm. A 23 x 37 mm rectangle came out 50 x 50, a circle aimed at
   (20, 20) with radius 40 came out round (0, 0) with radius 50.37. Cause: the snap worked the spacing out
   from the 3D view's camera, which during a laser event is the laser's own. Zooming in VR never changed the
   grid either. Now (`vr_grid.py`, `vr_grid_core.py`) the grid follows VR's zoom (10 mm at true size, 2 mm
   five times up) and the lines you see are the lines it snaps to.
2. **Sizes were a pixel off (QH1).** A circle's rim on the 30 mm line gave radius 29.39: a pixel of the
   laser's camera is over a millimetre at true size. The point meant is now exact (`sketch_infer._nudged`).
   While a tool draws, the laser reaches 4 mm (it was 6): a point on one grid line was pulled to the next.
3. **A number typed on the pad left Ctrl held (QH3).** After a rectangle's sizes and Enter, Fission took Ctrl
   for held until the next key: no snap dot, no guide, no grid. The next Line ended in a line 0.02 mm long
   and the solver failed. Cause: the Ctrl + Enter Fission sends to FreeCAD's boxes; Qt keeps the last key
   press's modifiers, and VR's events carry them on. A capital letter on the VR keyboard left Shift held the
   same way (QH5). `pointer.keys_let_go`, `pointer.hold_only`. It can happen in VR on a PC too.
4. **A typed value was lost when OK was pressed without Enter (QH4).** Extrude, 1 5, OK: "The distance must
   not be zero". On a PC the box gives its value when it loses the keyboard; on the Quest Qt had no active
   window, so no box ever lost it. Quest mode now gives Qt one (`quest_mode.make_active`). The same cause:
   Rename in the browser stayed open when you clicked elsewhere (QH7), and a dialog that opens with its text
   field ready got no keyboard (QH5).
5. **B did not close menus (QH2, QH6).** With the marking menu open, B cancelled the tool and the menu
   stayed: Qt never says a menu is open on the Quest. Also Measure's and View's own Esc, and the check that
   finishes a spline while its menu is open, asked Qt the same question (`pointer.open_popup`).
6. **B did not close Properties, the Material Browser, Sheet Metal Rules or New Component (QH6).** It goes to
   the window in front now. New Component takes Esc from the 3D view on a PC too.
7. **A small face could not be picked (QH9).** At true size the middle of a wall 15 mm wide was "an edge":
   the laser reached 6 mm and edges win. It now reaches 3 mm near by and up to 12 mm far away (a hand's shake
   is an angle).
8. **Next on the number pad left the dialog (QH9)** after its last value (to a button VR never shows; the pad
   went). It goes round the dialog's values.
9. **Fit did nothing, and Orbit, Pan and Zoom left a mode on in which the laser picked nothing (QH10).** They
   move the 3D view's camera, which nobody in the headset sees. Fit (≡, the marking menu, Find in Window)
   brings the design in front of you, about 45 cm long; the camera-only entries and the split views are not
   offered on the Quest.
10. **Small circles came out with no size (QH1).** On develop, circles drawn with the laser round (60, 20) and
    (-30, 40) had a radius of 0.0, 0.29 or 0.7 mm: nothing to see, though the tool had "worked". Mostly (1);
    besides, a rim clicked back on the centre now makes no circle, says so and waits for the next click
    (on a PC too).
11. **Readability.** Long names in the Y palette's fans were cut to the same words ("Axis Through Tw..."
    twice, "Plane Through T..." twice): two lines now. "SHEET MET..." on the ≡ menu fits its button.
12. **"Saved Box (v1)" looked like a warning** (its colour and buzz) in VR's message line (QH8).

13. **A pressed three times quickly opened, closed and then did nothing (QH12).** Within 0.4 s the third press
    went out as a double click with the first, although the second (it only closed the menu) stood between
    them. Before: 0 menus after three presses, one double click sent. The headset does the same to a quick
    thumb; at a normal pace A was right already.
14. **Select Other is not offered in the Y palette on the Quest**: the laser is on the palette then, so it could
    only say "Nothing under the pointer".

## Found, not fixed

- Dialog, menu and pointer panels that take the laser from behind the design: left to hunt/vr-laser.
- After Enter on a slot's length the number pad goes until the laser is back on the sketch, and the width
  shown jumps while the laser crosses the gap. The slot comes out right.
- ≡ > File > Home shows an empty world with the start card on the Quest (Home is a tab VR cannot show there). test_quest_shell_core
  asks for Home on that page, so it stays.
- Greyed tools in the palette (Joint with one component) do nothing and do not say why, as on the PC.
- The ground grid (not a sketch's) still takes its spacing from the desktop's camera. Nothing snaps to it.

## Not reproduced

- **The second half of Luca's report: the laser goes straight through faces and plane squares** and stays
  like that. His steps pass here on develop and on this branch, with the sizes typed on the pad as well.
  The first half ("the snap cursor disappeared and no circle was being sketched") I did get on develop: see
  10 (circles of no size) and 3 (a held Ctrl takes the snap dot away). Whether that is what he saw, only the
  headset can tell. Choosing Orbit, Pan or Zoom from ≡ also left the laser picking nothing until B (9), which
  looks like the second half; he did not mention doing that.
- The earlier hunter's lead 1 (a click's handler that never returns): nothing I opened from a sketch click did
  that. The laser's own report line (`_watch_blind`) stays the way to catch it on the headset.
- Dragging sketch points with the laser first looked broken here; that was my script pressing again within
  FreeCAD's double-click time. At a person's speed corners, rims and centres drag, and Undo takes it back.

## Tests run

On the branch with develop 20ace318 merged in:

- `xr_check.sh`: passed; its Quest check: fake 362 checks, 0 failed; leave-exit 25, 0 failed; leave-again 16,
  0 failed; flat mode 85, 0 failed. Step 8 (characters on Android) was skipped: a piece is missing here.
- Unit tests: `Ran 6755 tests in 1720.578s`, `FAILED (failures=1, skipped=16)`: test_ai_docs_review
  test_boilerplate_does_not_fill_the_results. It failed the same way on develop 20ace318 itself.
- 25 scenarios (all seven vr_*, the sketch ones around the changed files, inspect_measure, view_workspace,
  components_basic): `all passed`.

With develop 332e032e merged in: Quest check, fake: 376 checks, 0 failed. Units and scenarios were not run again.

**`quest_mode_check.sh --monado` (the real VR module, about 20 frames a second)** failed three marking menu
checks, on develop 42c91b20 too. Two causes, both fixed: the quick third press (13), and the journey left the
≡ menu open on the left hand, which in some runs hung between the right hand and the design (the step now puts it
away). A now opens and closes the menu five times in a row there, and the journey runs to its end on Monado for
the first time. QH7's Rename clicked the menu before its picture had settled; it waits now.

On develop a09d7045 with these changes: fake 380 checks, 0 failed; leave-exit 25, leave-again 16, 0 failed;
hunt steps on Monado 45 checks, 0 failed, three times; vr_pointer and vr_menus pass; the VR and Quest unit tests
pass (988). No full suites were run again.

**Open: the whole Monado run is not reliably green.** Its last run stopped at qj6c_plane (240 checks, 1 failed): the
laser on the XZ plane square after the extrude was answered "A sketch goes on a flat face or a plane: click one of
those", so the click arrived but something else than the square was picked. Once in 7 Monado runs that got there.
Cause not found. It may be the test (it takes the square's place the moment the squares appear, and they are sized for
the headset now) or a real miss; it is near Luca's "straight through the 3 plane selectors". For hunt/vr-laser.

For the parent: one push of this branch ended in a merge without `[skip ci]` (f17454a9) and started CI run 50900852357; it was cancelled. 6569b7f6 is a relabelled copy of develop's
332e032e (same files).

## Change list

- VR sketching: the laser snaps to the grid lines you see, and the grid gets finer as you zoom in.
- VR sketching: circles and other shapes get exactly the size the grid shows; small circles no longer vanish.
- VR: snapping keeps working after you type a size on the number pad.
- Quest: a value typed on the number pad counts when you press OK, without Enter first.
- Quest: B closes an open menu, and windows such as Properties and the Material Browser; it cancels New Component.
- Quest: renaming in the browser keeps the name when you click somewhere else.
- Quest: small faces can be picked at true size.
- Quest: Next on the number pad goes round a dialog's values.
- Quest: Fit and Find in Window bring the design in front of you.
- VR: long tool names in the Y palette are written in two lines.
- VR: "Saved" no longer looks like a warning.
- VR: the radial menu opens and closes on every press of A, however quickly you press.
- A second click on a circle's centre no longer makes a circle of no size.
