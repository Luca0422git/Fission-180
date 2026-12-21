# Hunt report: vr-quest (branch hunt/vr-quest)

VR and the Quest app, driven through the pretend headset the way a person in it can: the right hand aimed,
trigger, A, B, Y, X, ≡, the number pad, the keyboard. Every tool of the sketch tab's CREATE, MODIFY and
CONSTRAINTS groups I could aim at was used with the laser; every tool of the SOLID, SURFACE, MESH, SHEET
METAL, PLASTIC and UTILITIES tabs, the File page and the Navigation bar page was opened and closed with B.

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
10. **Readability.** Long names in the Y palette's fans were cut to the same words ("Axis Through Tw..."
    twice, "Plane Through T..." twice): two lines now. "SHEET MET..." on the ≡ menu fits its button.
11. **"Saved Box (v1)" looked like a warning** (its colour and buzz) in VR's message line (QH8).

## Found, not fixed

- Dialog, menu and pointer panels that take the laser from behind the design: left to hunt/vr-laser.
- After Enter on a slot's length the number pad goes until the laser is back on the sketch, and the width
  shown jumps while the laser crosses the gap. The slot comes out right.
- ≡ > File > Home shows an empty world with the start card on the Quest (Home is a tab VR cannot show there).
- Greyed tools in the palette (Joint with one component) do nothing and do not say why, as on the PC.
- Select Other from the palette can only say "Nothing under the pointer": the laser is on the palette then.
- The ground grid (not a sketch's) still takes its spacing from the desktop's camera. Nothing snaps to it.

## Not reproduced

- **Luca's "the laser goes straight through everything"** after the first click of a circle on a big
  cylinder's top. His steps pass here before and after these fixes, with the circle and the extrude typed on
  the pad as well. Two of the faults above look like the first half of his report and are gone: with the
  wrong grid (1) both clicks of a small circle can land on one point, which makes no circle, and a held Ctrl
  (3) takes the snap dot away. I did not get either from his exact steps, so this is a lead, not the cause.
- The earlier hunter's lead 1 (a click's handler that never returns): nothing I opened from a sketch click did
  that. The laser's own report line (`_watch_blind`) stays the way to catch it on the headset.
- Dragging sketch points with the laser first looked broken here; that was my script pressing again within
  FreeCAD's double-click time. At a person's speed corners, rims and centres drag, and Undo takes it back.

