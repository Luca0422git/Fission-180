# vr-laser: the laser going "straight through" everything on the Quest

Branch `hunt/vr-laser`. Luca's case: a big circle extruded, a sketch on its top face, the first
click of the circle tool makes the snap cursor go, then nothing in the design can be clicked, and
Create Sketch's three squares cannot be picked.

**In short:** the squares half is reproduced and fixed. The vanishing snap cursor was **not**
reproduced from his steps; two faults that look exactly like it were found, shown and fixed, but
nothing proves that either is what happened on his Quest.

## Fixed

1. **The three plane squares could not be picked with a big solid round them.**
   How: a 300 mm cylinder, Create Sketch, the laser from beside the solid (or from inside it) on a
   square. The squares are drawn over the solid, but the part under the laser always won the click;
   when that was the curved side or the rim, no sketch can go there and the click did nothing. The
   laser also never stopped on a square, so it always looked as if it went through.
   Now: a square takes the click when the part there has no flat face (on the PC too); with VR's
   laser also when the square is nearer than a flat face; it lights and the laser ends on it.
   Cause: `sketch_ui.PlanePicker._geometry_at` / `_button`; `square_for_click` is new.
   Checks (failed before): journey QU "a plane square under the laser lights up ...", "the drawn
   laser ends on it", "the trigger on it opens a sketch on XY".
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

- Create Sketch's squares are sized for the desktop's hidden camera, not for the headset, so in VR
  they can be very small or very large. Seen: 0.65 mm wide in a design never zoomed to fit.

## If Luca sees it again

A photo of ≡ > Messages: "VR pointer: ..." there says which of these it was.

TESTS

## Change list

- VR: Create Sketch's plane squares can be picked with a big part round them; they light up and the
  laser stops on them.
- Create Sketch: a click on a plane square is no longer lost when a curved side is behind or in front
  of it.
- VR: the laser no longer stops at empty, invisible parts of a panel.
- VR: the laser recovers by itself after an error instead of going through everything.
