# vr-laser: the laser going "straight through" everything on the Quest

Branch `hunt/vr-laser`. Luca's case: a big circle extruded, a sketch on its top face, the first
click of the circle tool makes the snap cursor go, then nothing in the design can be clicked, and
Create Sketch's three squares cannot be picked.

**In short:** the squares half is reproduced and fixed. The vanishing snap cursor was **not**
reproduced here from his steps; two faults that look exactly like it were found, shown and fixed, but
nothing proves that either is what happened on his Quest. The vr-quest hunter did get that half another
way (circles of no size, a held Ctrl): see `vr-quest.md`, 3 and 10.

## Fixed

1. **The three plane squares could not be picked with a big solid round them.**
   How: a 300 mm cylinder, Create Sketch, the laser from beside the solid (or from inside it) on a
   square. The squares are drawn over the solid, but the part under the laser always won the click;
   when that was the curved side or the rim, no sketch can go there and the click did nothing. The
   laser also never stopped on a square, so it always looked as if it went through.
   Now: a square takes the click when the part there has no flat face (on the PC too); with VR's
   laser also when the square is nearer than a flat face more than three squares across (a small part's
   top face, which a square can hide from edge to edge, keeps its click); it lights and the laser ends
   on it.
   Cause: `sketch_ui.PlanePicker._geometry_at` / `_button`; `square_for_click` is new.
   Checks (failed before): journey QU "a plane square under the laser lights up ...", "the drawn
   laser ends on it", "the trigger on it opens a sketch on XY".
   (The check "a square in front of a flat face lights" was written with the fix, not seen failing.)
2. **Invisible parts of VR's panels took the laser.** The task panel is a see-through 19 x 30 cm
   rectangle for some frames after Create Sketch's click (its picture is taken before its content is
   there); the Y palette's rectangle is 75 % see-through. The laser stopped there, the 3D view was
   told the pointer had left (the snap cursor goes) and clicks went nowhere. Now a panel takes the
   laser only where something is seen, or within 8 mm of it (`Panel.takes_laser`). With the palette's
   pin menu open all of it still counts: a click beside that menu only closes it.
   Check (failed before): QU "the laser goes through a panel's see-through part".
3. **One bad number in the pointer killed the laser until VR was started again.** With an endless
   hit distance every later frame failed: no snap cursor, no clicks, the laser drawn through
   everything, one line in the log, menus and panels working. All of Luca's description. Now such a
   distance is refused and the pointer is made again after any error. The check puts the bad number
   in by hand: **where one could come from on the Quest is not known.**
   Check (failed with the old handler): QU "the pointer gets over a bad number by itself".
4. **The watch now covers a panel holding the laser:** after 2 s with the design beginning nearer
   than the panel, one log line names the panel. It is not a warning on VR's message line, because
   using a dialog held inside a big solid is normal.

5. **The plane squares, some arrows and a sketch's right-angle marks took their size from the desktop's
   camera, which nobody in the headset sees.** A square was 0.65 mm wide in a design never zoomed to fit.
   Now a square is about 10 degrees across as seen from the head, never under 4 cm or over 25 cm of the
   room, at any scale of the world; it changes only when a quarter off, so a nod does not move it. It
   stays at the origin. The arrows sized in millimetres (`taskui.handle_size_at`: joints, Align, surfaces,
   canvas, decals) and the right-angle marks use the headset's own pixel. Arrows Coin sizes itself
   (Extrude's, Move's) were right already.
   Checks (failed before): QU "a plane square is a comfortable size ...", "... so is a drag arrow sized in
   millimetres", "... with the world zoomed out to a fifth", "a sketch's right-angle mark can be seen"
   (0.004 mm before).
   Round 3: the same for Animation's Manual Explode arrows. Check (failed before: under a thousandth of a
   millimetre long): QV "Manual Explode's arrows are a size a hand can hit in the headset". Construct's
   arrow was right already (this report said before that its size came from the part: wrong, that number
   is no longer used); QV drags Offset Plane's arrow 40 mm with VR's laser.
6. **A click could land on a button not shown yet.** A panel's picture can be older than its window (few
   pictures are made when one takes long). A press on the last dialog's button then clicked what had come
   in its place. Now such a press only brings the new picture; the next click works as always.
   Check (failed before): `vr_panels` "a press on the old picture does not click the new button", same size
   and grown.
7. **A flaky check in `vr_panels`** ("a click on the mirrored button"): the test stopped its VR frames while
   the click waited for its window to become active, so on a busy machine it never came. Shown on plain
   `develop` with a window that is active 0.2 s late; VR itself never stops its frames.

8. **A click on a lit plane square was lost when the head moved (round 4: the rare Monado failure at
   qj6c_plane, vr-quest.md).** A real miss, not the test. A timer sizes the squares again as the head comes
   nearer or goes away; it did so also under a resting laser, so the square slipped out from under it, still
   lit, and the click went to the part behind or to nothing. With the head moving and the laser resting under
   a second: 7 of 20 clicks lost; now 0 of 40. A square under the laser now holds still. The
   same step's aim on its box, with the squares made smaller between aim and click, gives the very message
   Monado gave. (Our own doing: the squares have changed size with the head only since round 2, so this is
   not what Luca met.)
   Check (failed before): QU "a lit square holds still under the laser while the head moves".
9. **A click on a flat face close to its edge was refused** ("A sketch goes on a flat face or a plane"):
   FreeCAD selects the edge there. On the 300 mm cylinder the last 0.6 mm inside the rim, now the last 0.2 mm.
   This one is older than the hunt, and on a PC too by the code (tried in VR only). It can also be what
   qj6c_plane met: it gives the same message without any resize.
   Check (failed before): QU "a click on a flat face right beside its rim gives a sketch on the face".

## The given lead: a panel behind or inside the solid

Not a fault. Panels are drawn over the design wherever they are (`vr_room_core.UI_DEPTH`; gl4es passes
`glDepthRange` on, read in its source, not seen on a headset), so a panel inside the solid is seen and
should win. Comparing distances would have broken clicking such a panel. Only see-through parts were
wrong (2 above).

## Not reproduced

- **The circle's first click making the snap cursor go.** Tried in the pretend Quest with both hands:
  cylinders of 300 and 600 mm, 30 to 300 mm tall; the right hand above, beside and inside the solid;
  the left hand near the laser's path; laser smoothing off and strong; a shaking hand with a slow
  trigger. The circle was drawn each time the sketch opened.
- **The pointer staying "busy" (lead 2):** no nested event loop found in the circle tool's click.
  `_watch_blind` still reports it if it happens.
- **A press left over from a panel that went away (lead 3):** read, no fault found
  (`Router.forget` handles it).

## Found, not fixed

- Animation's callout pins and leader lines still take their size from the desktop's camera
  (`animation_view.py`). Read, not tried in VR.
- With a big part's flat face in front of a square, the face takes the click, as on the desktop: the
  square is then picked from another side, from inside the part, or in the browser.

## If Luca sees it again

A photo of ≡ > Messages: a line "VR pointer: ..." there means the pointer failed or found nothing, and
says why. A panel holding the laser (4 above) is only in the log, not on that page.

## Tests run

Round 4 (the last commit, `origin/develop` 54c74cf6 merged in; no full suites):

- `quest_mode_check: fake: 387 checks, 0 failed`; `leave-exit: 25 checks, 0 failed`;
  `leave-again: 16 checks, 0 failed`; `passed`
- `sketch_qa: PASS (461 checks)`, `view_origin_planes: PASS (56 checks)`, `origin_squares_small: PASS (23 checks)`
- `--monado` was not run (it is not installed here): the head was moved in the pretend headset instead.

Round 3 (a newer `origin/develop` merged in):

- `quest_mode_check: fake: 379 checks, 0 failed`; `leave-exit: 25 checks, 0 failed`;
  `leave-again: 16 checks, 0 failed`; `passed`. The run before had `378 checks, 1 failed`: the tooltip step read
  Qt's tooltip a step after it was seen, and it had gone; it is looked at while it is up now.
- `book_animation_explode: PASS (83 checks)`, `regress_offset_plane: PASS (51 checks)`,
  `joints_basic: PASS (86 checks)`, `vr_panels: PASS (159 checks)`; `all passed`. The four VR unit files: OK.

Round 2, `origin/develop` (4b0adb51) merged in:

- `quest_mode_check: fake: 376 checks, 0 failed`; `leave-exit: 25 checks, 0 failed`;
  `leave-again: 16 checks, 0 failed`; `passed`
- `sketch_qa: PASS (461 checks)`, `vr_menus: PASS (309 checks)`, `vr_panels: PASS (159 checks)`,
  `vr_pointer: PASS (42 checks)`, `joints_basic: PASS (86 checks)`, `origin_squares_small: PASS (23 checks)`,
  `sketch_arc_middle: PASS (184 checks)`, `view_origin_planes: PASS (56 checks)`,
  `vr_app: PASS (439 checks)`, `vr_controls: PASS (27 checks)`; `all passed` (both parts)
- every unit file (454): no failure; those that start FreeCAD were skipped in this run

Before that merge:

- `vr_beta: PASS (25 checks)`, `sketch_infer: PASS (224 checks)`, `insert_canvas: PASS (48 checks)`,
  `surface_extrude: PASS (60 checks)`, `modeling2_bodies: PASS (57 checks)`, `patterns_circ: PASS (68 checks)`,
  `sweep_loft_loft: PASS (72 checks)`, `sweep_loft_qa_loft: PASS (255 checks)`,
  `sketch_face_reshaped: PASS (55 checks)`, `revolve_basic: PASS (76 checks)`
- the unit files that start FreeCAD, after the first four fixes: all passed.
  `test_presspull_complex_freecad` failed three times on its time limits (0.91 s for 0.9 s; 4.75 s for
  4.5 s) with other tests beside it; on an idle machine it passes, here and on `develop`.
- failures on the way, all dealt with: `quest_mode_check: fake: 333 checks, 1 failed` (QJ6b: the bigger squares
  took a small part's top face; fix 1's size rule), `vr_panels` failed twice, then passed (7 above).
- `vr_panels` after 7: 1 run with the late window, 1 without; before it, 12 of 12 on a busy machine.

Not run: `xr_check.sh` (the real VR module with eye pictures; not built here), nothing on a real Quest.

## Change list

- VR: Create Sketch's plane squares can be picked with a big part round them; they light up and the
  laser stops on them.
- Create Sketch: a click on a plane square is no longer lost to a curved side of the part.
- VR: the laser no longer stops at empty, invisible parts of a panel.
- VR: the laser recovers by itself after an error instead of going through everything.
- VR: Create Sketch's plane squares, joint and surface arrows and right-angle marks have a size you can see
  and hit, however the desktop's view was zoomed.
- VR: a click never lands on a button that is not shown yet.
- VR: a plane square under the laser holds still, so a click on it is never lost while you move your head.
- Create Sketch: a click on a flat face right beside its edge is taken.
