# Bug hunt of 2026-12-21: features-create

Extrude, Revolve, Sweep, Loft, Rib, Web, Emboss, Coil, Thread, Hole, Box, Cylinder, Sphere, Torus, Pipe.

## Fixed

1. **Typing `10/0` as a size froze Fission for good.** Extrude, Distance `10/0`, Tab: FreeCAD's box
   makes it infinite and OpenCASCADE builds an endless solid. Now refused in every value box ("'10/0'
   has no value: it divides by zero"), also in Change Parameters; the size from before stays. A length
   or angle past 1e9 is refused too. (`parameters_core.usable`, `taskui.DistanceField.put_back`.)
2. **A typo in Rib, Web and other boxes without formulas was only said next to the mouse, and Enter
   made the step with the old number.** Rib, Thickness `abc`, Enter: a 2 mm rib, no word in the
   dialog. In Emboss, Loft, Flange and the surface tools the words went at the next rebuild. Now every
   dialog keeps the words until the box takes a value, and an OK that comes with the typo waits
   (`taskui.value_refused`, `Panel._refused_ok`).
3. **Pipe kept saying the old typo was wrong after a good value** when that value was limited to the
   one already shown (`taskui.value_taken`).
4. **Thin Extrude, wall `-2`: "'-' is not a value".** The box dropped the 2. Now "The wall thickness
   must be more than zero."

   Checks for 1 to 4: scenario `create_refused_values`, unit `test_parameters_read.Usable`.

5. **An extrude with a formula changed size or side each time it was edited.** `-w` went to the other
   side of the sketch at every OK, `2*(w+2)` became half as long, a Symmetric one by `w` doubled each
   time (8, 16, 32, 64 mm). The same for a Revolve's angle. Cause: FreeCAD's Length has no sign and
   holds a Symmetric's whole length, so the formula is stored with a `-` or a `2 *` before it; FreeCAD
   drops brackets, and reading back only knew the form with brackets (or took a `2 * (` the person had
   typed). One pair of functions now does both ways (`parameters_core.with_factor / without_factor`),
   also for Offset Plane on the Front plane.
6. **Two Sides with a distance on the other's side built something else than its arrows showed.** 10 and
   -5: the arrows stood at 10 and 5, the part went from -5 to 10. Now it is the slab from 5 to 10, as
   the surface Extrude always did, and 10 and -10 says that nothing is left. Scripts, the AI tools and
   designs saved before keep their shape (`signed_sides` in `extrude.DEFAULTS`).
   (That Fusion does this is my reading of its signed distances, not checked in Fusion.)

   Check for 5 and 6: `headless/extrude_formulas_sides_check.py` (36 checks; 20 fail without the fix),
   run by the unit tests.

## Found, not fixed

## Not reproduced

## Tests run

- `create_refused_values`: PASS (20 checks). Around it, all PASS: value_box_dialogs,
  value_box_dialogs_2, book_params_fields, dialog_enter, params_dialog_made, polish2_value_boxes,
  value_box_units, gaps_formula_units, extrude/primitives/shell_typing_race, patterns_params.

- `extrude_formulas_sides_check`: 36 of 36. Unit tests of extrude, revolve, parameters, construct, live:
  284 OK. Scenarios, all PASS: revolve_qa, revolve_edit, extrude_presspull_options, extrude_presspull_qa,
  extrude_feel, extrude_review_fixes, gaps_extrude_taper_to, limits_extrude, limits_extrude_other,
  gaps_thin_extrude, modeling2_extrude, extrudeface_sides/basic/drag, extrude_multibody,
  book_extrude_direction, book_extrude2_planes, book_extrude_operation, auto_operation_into,
  extrude_taper_picture.

## Change list

- Typing a division by zero (`10/0`) in a size box no longer freezes Fission.
- Every dialog says why something typed is not a size, and no longer makes the step with the old size.
- Editing an extrude or revolve that uses a formula (`-w`, `2*(w+2)`, a Symmetric one) no longer changes
  its size or side.
- Extrude, Two Sides: a negative distance goes the other way, as its arrow shows (10 and -5 is the slab
  from 5 to 10).
