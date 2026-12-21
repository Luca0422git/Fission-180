# Hunt report: features-modify (2026-12-21)

Branch `hunt/features-modify`. Fillet, Chamfer, Draft, Shell, Scale, Thicken.

## Fixed

1. **FreeCAD crashed on a Shell wall too thick for a half-round block or a mouse shape.** A curve
   closed by a straight line, extruded (a half disc, radius 10, its flat 6 mm off the middle):
   Shell, 8.05 mm inside or 5.99 mm outside, sharp corners. Typed in the box or tried by the
   search for the thickest wall, FreeCAD was gone. The same in **SURFACE > Offset and Thicken** with every
   face of such a block picked (6 mm). Cause: OpenCASCADE's sharp offset ends in a segfault
   (`BRepOffset_Inter2d`) when a curved face meets one other face along two edges. Such a part
   is never offset as it is now, only with the curved face split in two
   (`shelling._meets_twice`, `surface_geom._sharp_offset`). Check: `shell_corners_check.py`,
   `case_crashes`, `case_surfaces` (the old code ends in the crash).
2. **A Shell came out half solid and nothing said so.** A round post (radius 10) with a flat cut on
   its upper half, 1 mm inside: hollow below, solid above (7091 mm3 of walls instead of
   2844). Cause: the kernel lost the upper room and called the result valid. Every wall is now
   measured in both directions (`shelling.misplaced`), and the part is built with its curved face
   split. A design whose shell was made first and the flat cut later is put right too
   (`shell_rescue`). Check: `case_flats`, `case_step`.
3. **Shell refused everyday shapes at every thickness**: a half-round block, a lens, a drop, a mouse,
   spline sides closed by a flat, a slanted cut part way across a rod ("the geometry kernel
   cannot offset..."). Known item 3. Splitting the curved faces builds them. Check: `case_flats`,
   `case_points`, `case_shapes`.
4. **No outside wall with sharp corners on a tapered box or a cone, at any thickness.** Cause: our own
   check. A corner sharper than square reaches further out than the wall is thick, and the check
   took that for a wall sticking out of the part. Check: `case_tapered` (volumes by hand).
5. **No rounded outside wall with the foot open** on an L, a T, a shaft with a keyway, a tapered box:
   cut flush from the closed part's wall now (`shelling._outside_trimmed`). Check: `case_shapes`.
6. **The rim of a modeled tapped hole could not be rounded or bevelled at any useful size.** One M8
   hole, Modeled ticked, Chamfer 0.5 on its rim: "does not fit" (up to about 0.1 mm the kernel
   bevels the one short edge picked). The same for a pattern of tapped
   holes. Cause: the kernel cannot blend an edge the thread runs out through. The blend is made on
   the part without the grooves and they are cut again (`fillet_robust._under_threads`).
   A click on any part of the rim counts, also on a short edge the groove made. Check:
   `fillet_thread_cuts_check.py`, H and P; scenario `fillet_tapped_rim` (real mouse).
7. **The Pizza Cutter's Wheel Bracket round builds** (known item 2; open since November): the same
   cause and cure, with the cut and the hole made after the thread built again without it.
   Check: W; the replay scenario's step now expects the round.
8. **Shell's search for the thickest wall is faster** (known item 1): see the times under Tests run.
   The faces beside an edge are looked up by the edge's hash, and a refused wall is not built again
   only to word the message (`trial(explain=False)`). The answers are the same: 1656 walls and
   limits on 16 parts compared with `develop`'s code before any other change, 0 different.
9. **Thicken refused every closed body**, a plain box too, and blamed a curved face. It goes through
   Shell now. Check: `case_surfaces` (volumes by hand).
10. A closed part whose sharp walls cannot be built is told to choose Shell Type Rounded when that
    works (crossing cylinders), not that no thickness works.

11. **After one size too big was refused, every smaller size was refused too** on an edge where a thread
    runs out ("No smaller radius fits either"): the refused edge was remembered as in the way and
    the thread's own route not asked again. Found by the new scenario (40 mm typed). Check:
    `_after_refusal` in `fillet_thread_cuts_check.py`.

12. **Opening a saved design changed some tapped holes** (outside my area). A 1/4-20 tapped hole with a
    6.35 mm countersink of 90 degrees: saved right, opened as 12.07 mm of 82 degrees, and the next
    recompute cut that into the part without a word. The same for a counterbore narrower than FreeCAD
    likes, M8 with an 8 mm countersink, modeled or not. Cause: FreeCAD's Hole sets its properties one
    by one while a file opens and replaces a head it thinks too narrow for the thread. The head is
    measured on the saved cut and put back before anything is computed (`hole_heads.py`, installed
    from `Init.py`). A design that was already recomputed and saved with the wrong head keeps
    it: only the person knows the right size. Check: `hole_heads_check.py` (20 of 41 fail without it).

## Found, not fixed

- **A part scaled by different factors reports a wrong volume** when it has round faces: a cylinder
  scaled 0.5 x 2 x 1 (its volume does not change) reads 6337 mm3 instead of 6283, 0.9 % too much. The shape is
  right (measured on a fine mesh); OpenCASCADE turns every face into a spline and adds the volume
  up roughly. Properties, mass and the AI read that number.
- A round or bevel where threads run out takes 2 to 5 s a size (the grooves are cut again).

- **FreeCAD's own Thickness step computes in C++ without our checks.** A design whose shell was made
  as FreeCAD's step and whose earlier step is then changed into a half-round shape with a wall
  too thick can still crash on recompute. Needs a full build
  (`PartDesign/App/FeatureThickness.cpp`), like the freeze noted in lessons.md.
- A boss that hangs over the edge of its plate cannot be shelled (the kernel gives the plate without
  the boss; refused now, one outside wall was wrong before). Shell the plate first.
- Still refused: sharp outside walls on a mouse, a lens and crossing cylinders (Rounded works), an
  outside wall on a post with two flats that meet, a rounded outside wall on a drop shape,
  every wall on a loft from a rectangle to a circle, a cone with a flat, opened at its foot.
- A loft from a rectangle to a circle: its corner edges take no round at any size (they fade out
  smoothly at the circle).
- For lessons.md: FreeCAD's `edge.isSeam(face)` says True for the straight edge of a half cylinder,
  which is no seam (it hid the mouse shape from the crash guard). Other callers:
  `delete_heal`, `presspull_core`, `move`, `construct`, `joints`, `seam_edges`, `surfmod`,
  `drawing_depth`: not looked at.

## Not reproduced

- Fillet and Chamfer on tapered walls, odd angles, spline sides, ribs, a 0.05 mm step and a boss on a
  slope (11 parts, every edge, three sizes each): where they build, the material taken is what the
  corner's angle says; no wrong result found.

## Tests run

TESTS_PLACEHOLDER

## Change list

- Tapped holes keep their countersink and counterbore size when a design is opened again.
- Shell no longer crashes on half-round and mouse shapes when the wall is too thick.
- Shell builds half-round blocks, lens and mouse shapes, posts with a flat, and spline sides closed by a flat.
- Shell no longer leaves part of the inside solid without saying so.
- Shell makes sharp outside walls on tapered boxes and cones.
- Shell makes rounded outside walls with an open foot on L and T shapes and keyed shafts.
- Shell finds the thickest wall that fits several times faster on busy parts.
- Fillet and Chamfer work on the rim of a hole with a modeled thread, and on patterns of them.
- Fillet and Chamfer work where a modeled thread runs out, also when cuts or holes came after it.
- Offset (SURFACE) no longer crashes on a half-round block, and builds it.
- Thicken works on every face of a closed body.
