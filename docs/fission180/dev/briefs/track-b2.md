# Track B, second version: sculpting by hand, even walls, scans, thickness (2026-12-23)

The first version (`track-b.md`) proved Fusion's Form workspace. This one goes beyond Fusion. In this order, each
part whole (window, AI tool, docs, undo, save and reopen, headless tests) before the next.

## 1. Brushes (FORM > MODIFY > Sculpt)

**A person** opens one dialog, chooses Grab, Inflate, Smooth, Flatten or Pinch, a Size (mm across, a ring on the clay
shows it) and a Strength (%), and drags over the clay. Ctrl turns Inflate and Pinch round (press in, spread), Shift
smooths meanwhile. Every stroke is one undo step, in the dialog and after OK.
**Inside** (`form_brush.py`, numpy only; `form_brush_ui.py` the window). A stroke is a line over the surface as it was
when the button went down, so the result does not depend on how quickly the mouse was moved. Each point of the cage that
is joined to the place under the mouse inside the ring gets a share by its distance from that line; the back of a thin
wall is not joined, so it stays. A brush says how far the *surface* shall move; the cage's points that do it are found from
the surface's own weights. Partners in a symmetry get the turned or mirrored move. Frozen points stay, creases stay
creases, and Smooth moves a crease only along itself.
**Too coarse**: with faces wider than half the ring the clay cannot follow the ring. The ring turns red, the dialog says so,
and *Refine Here* halves the faces there.
**AI**: an edit `brush` in `create_form` / `edit_form`: the brush, places on the form, size, strength.
**Proof**: how far the surface went against the number asked for; a ball inflated all over against the formula of a ball;
flattened places against their plane; both sides of a mirror; random strokes finished into solids; the time of a
stroke on 2,000 faces.

## 2. Shell with an even wall after holes and roundings on a form

**A person** shells a form that has holes, pockets or fillets since it was finished. The wall is as thick round the hole as
everywhere. **Inside**: the inside of a wall is every place at least the wall's thickness from every face. For a body that
only lost material since the form that is exactly the form's own inside (`form_inner.py`) less all that is nearer than
the wall to one of the new faces: a hole grown by the wall, an inner fillet of radius less the wall. Where that is
not possible, the sentence says which step is in the way. **Proof**: distances measured from the inside to the outside, all over.

## 3. A form around a scan (FORM > CREATE > Wrap Mesh)

**A person** picks a mesh body and how to start (box, ball, or faces laid over the mesh, which also follows holes
through it), a number of faces, a tolerance. The cage is pulled onto the mesh, made finer where it is still far off, and
the dialog says the average and the largest distance; colours show where. **AI**: an edit `wrap_mesh`.
**Proof**: meshes of known shapes (ball, ring, block); the distance measured by FreeCAD, not by our sum.

## 4. Thickness and curvature while sculpting (FORM > UTILITIES > Thickness, Curvature)

The clay is coloured while one works: red where the wall is thinner than the number typed. The thinnest place is said
in mm. **AI**: `get_form` says the thinnest wall and where. **Proof**: a slab, a tube and a ball in a ball of known walls.

## Left out

Brushes in the headset; pens with pressure (a pen works as a mouse); brushes that make new faces by themselves; painting a
mask (Freeze does it); a shell after steps that *added* material to a form, if it does not come out of the same sum.

Guesses: none of these is in Fusion's Form, so there is nothing to copy; the keys (Ctrl, Shift) and the names are those
sculpting programs share.
