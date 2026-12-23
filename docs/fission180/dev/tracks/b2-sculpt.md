# Sculpting, second version (branch `track/b2-sculpt`)

You asked for four things on top of Fusion's Form. All four are there, each with its window, AI tool, docs, undo, save and
tests. No new library, nothing of FreeCAD's own files changed. **My advice: take it in after the checker's branch**
(`track/b-check` repairs the first version; this one builds on it and leaves its bugs alone).

## What is new, and how that is known

1. **Sculpt** (FORM > MODIFY): press on the clay and drag. Grab, Inflate, Smooth, Flatten, Pinch, with a size in mm and a
   strength. Ctrl presses in, Shift smooths, `[` and `]` change the size. Each stroke is an undo step.
   - Grab takes the place under the mouse exactly along; Inflate at 100 % swells a ball by a tenth of the brush (1.60 mm of
     1.6); a ball inflated all over has the volume of the larger ball.
   - Both sides of a mirror agree to a millionth of a mm. Frozen points and the back of a thin wall do not move.
   - 25 forms of 6 random strokes each: sound solids of the right volume. A brush wider than the whole body can still
     push it through itself (2 of 60 tries); the dialog says so at once.
   - **Speed on 2,040 faces: 5 to 8 thousandths of a second for a mouse move**, 7 to 14 for the press, 15 for letting go; you
     asked for 50. That is our own work in the window; the drawing is your graphics card's and was not measured.
   - A red ring means that the faces are too wide for the brush. **Refine Here** makes them finer and keeps the shape.
2. **Shell after holes, pockets and roundings on a form.** The wall is even round them, also where it is thicker than the
   rounding. Measured at 40 random places in each of 11 cases; one agrees with the sum by hand to a ten-millionth.
3. **Wrap Mesh** (FORM > CREATE): clay around a scan, from faces laid over it (follows holes), a box or a ball. The colours and
   the dialog say how far it is off. Measured by FreeCAD against the exact ball, ring and bottle the meshes were made of:
   0.06 mm off at most on a 40 mm ball, 0.22 on a 78 mm ring. 486,000 triangles take about 15 seconds, with Cancel.
4. **Clay Analysis** (FORM > UTILITIES): walls thinner than your number are red while you sculpt, bends that are too tight
   red or blue, or the distance from the scan. Right on a slab, a ring and a ball in a ball.

The AI app does all of it: `brush` and `wrap_mesh` in `create_form` / `edit_form`; `get_form` says the thinnest wall.

## Look at it in five minutes

1. **Create Form**, **CREATE > Quadball**, XY plane, Diameter `60`, Span Faces `6`, **OK**.
2. **UTILITIES > Clay Analysis**, *Thickness*, Thinner Than `58`, **OK**.
3. **MODIFY > Sculpt**, *Grab*: pull at the ball. *Inflate* with **Ctrl**: press a dent in. It turns red where it is thin, and the
   dialog says how thin. Size `8`: the ring is red; **Refine Here**. `Ctrl+Z` takes strokes back one by one. **OK**, **Finish Form**.
4. A new design, **INSERT > Insert Mesh** (any STL), **Create Form**, **CREATE > Wrap Mesh**, click the mesh.

## What does not work

- Shell where a step **added** material to the form, where the edge of the opened face is rounded, or where a hole in the
  opened face would leave a tube standing alone: refused, with the reason and what to do. Walls outside or on both sides
  after a hole go the old way.
- Wrap Mesh rounds sharp edges off: a 60 mm box from a scan is up to 2 mm off at its corners. Refine, or crease them. A flat,
  open scan needs Box or Ball. Refining can take half a minute.
- The wall is measured straight in from the surface: a thin rib seen from its narrow end counts as thick there.
- After more than 15 strokes in one visit the oldest become one undo step (FreeCAD keeps 20). In the dialog all stay single.
  They are kept with **OK**: a crash before it loses them, as in Edit Form.
- Brushes are for the mouse; in the headset forms still are not made.

## Decided without asking

- Going over a place twice in one stroke counts once; a second stroke adds to it. So a stroke does not depend on how fast you draw.
- After Wrap Mesh the scan is out of sight, since it lies in the very same place. Its eye brings it back.
- Sculpt and Clay Analysis have a button of their own in the ribbon. **The ribbon's look pictures differ by that.**
- Found on the way and repaired: merging faces could break a shell of a smooth ring with a hole.

## Next

Creases found by Wrap Mesh itself; a Shell after steps that add material; pen pressure; the brushes in the headset.
