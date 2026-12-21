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

## Found, not fixed

## Not reproduced

## Tests run

- `create_refused_values`: PASS (20 checks). Around it, all PASS: value_box_dialogs,
  value_box_dialogs_2, book_params_fields, dialog_enter, params_dialog_made, polish2_value_boxes,
  value_box_units, gaps_formula_units, extrude/primitives/shell_typing_race, patterns_params.

## Change list

- Typing a division by zero (`10/0`) in a size box no longer freezes Fission.
- Every dialog says why something typed is not a size, and no longer makes the step with the old size.
