# Bug hunt 2026-12-21: parameters (hunt/parameters)

Change Parameters, formulas and every value box. An earlier session fixed number 1 and handed the
area over; the rest is this session's. "Check" is the test that failed before the fix.

## Fixed

### Value boxes (every dialog)
1. **A parameter could be infinite** (`1/0`, `1e400`, `sqrt(-1)`, a divisor set to 0). 2a5fd59b,
   earlier session. Check: `parameters_check.no_endless_values`.
2. **A size set in a box was rounded to what the box shows.** Set 12.34567 mm: 12.35. In an inch
   design a parameter of 20 mm became 20.066 mm (0.79 in), and a size under 0.005 in became 0.
   Cause: FreeCAD's number box reads back the text it has just written. Fix:
   `taskui.DistanceField.set_value`. ea2dc419. Check: scenario `value_box_wrong_and_exact` B.
3. **A size typed with its unit was rounded** ("12.34567 mm" in Press Pull: 12.35).
   `preview.FormulaInput`. ea2dc419. Same scenario, B.
4. **A refused text still changed the size.** `7 5` was refused in red and made it 7 mm,
   `45 deg` made it 45 mm, `1/0` 1 mm, `3/4 in foo` 19.05 mm; a length box then showed its
   millimetres in degrees. Fix: the value from before the typing comes back (`put_back`,
   `ValueField._put_back`). ea2dc419. Same scenario, C and E.
5. **Type 5, press Up: the box showed 6, the dialog kept 5** (also Down, Page keys, wheel). What was
   typed is settled first now. A box following a parameter kept following it after such a step, so
   box and part differed. ea2dc419. Same scenario, D and E.
6. **Enter on a wrong text was also the dialog's OK** (seen in Move; Emboss, Loft, Joint and Flange
   have no block of their own either): the dialog closed with the reason. 593b8b98. Same
   scenario, F.

### Sketching
7. **2-Point Rectangle, Line, Circle: `1 1/2`, `2 in`, `1/8"`, `7 5`, `0` were dropped without a
   word, and the next number typed (the height) became the width.** FreeCAD's box adds its own unit
   ("2 in mm") and cannot read that. Fix: `sketch_field_names.settle` reads it on Tab and Enter. 48de0953.
   Check: scenario `sketch_value_signs_paste` E.
8. **The `"` key did nothing in Fission's own sketch boxes** (Fillet, Slot...): 1/8" in a millimetre
   design was 0.125 mm. Ctrl+V did nothing either. 593b8b98. Same scenario, A and B.
9. **The dimension box showed six digits** (1234.5678 mm as 1234.57): changing one digit lost the
   rest. 593b8b98. Same scenario, C.
10. **Sketch Text's Height was in millimetres in an inch design.** 593b8b98. Same scenario, D.
11. **A dimension made with `Width = 40`, then Width renamed: the next number typed in that
    dimension unlinked it.** 3d0eb5ca. Check: `renamed_dimension_stays_its_parameter`.

### Change Parameters
12. **Inch designs refused good values.** Side `W - 0.5`, W set to 2 in: "would be -10.7 mm". The
    check read 2 as 2 mm. The reason is in the design's units now. f15ace2c. Check:
    `inch_value_is_not_read_as_mm`.
13. **OK clicked right after typing a wrong value closed the dialog with the reason**, and a visit
    with only refused changes left an empty undo step (Ctrl+Z seemed to do nothing). Check: scenario
    `params_ok_refused` A and B.
14. **A comment was not part of the undo step:** Cancel kept it, Undo took back the step before.
    Comments changed from now on are kept in a hidden property (`Fission180Comments`). f15ace2c.
    Checks: `comment_undone`, `params_ok_refused` D.
15. **Names that broke the design's parameters** (`Document`, `addProperty`) or gave FreeCAD's raw
    error (`Label`) are refused in words. f15ace2c. Check: `names_freecad_keeps`.
16. **A pattern's quantity of 0, -2 or 2.6 became 1, 1 or 3** without a word. f15ace2c. Check:
    `whole_quantities`.
17. **Deleting a step a parameter was worked out from broke the parameter for good.** What used its
    sizes keeps the values it had; Undo brings the formula back. 3d0eb5ca. Check:
    `deleted_step_leaves_values`.

### Formulas
18. `Label`, `None`, `str(5)` gave a raw error and `Visibility` was 1 mm; `w!` was read as w and `5 $`
    as 5. All refused. Check: `words_that_are_no_value`.
19. An unfinished formula (`w +` typed for w) said "cannot be worked out from itself"; it says that it
    ends too early.
20. Read now: a pasted minus, times, divide or inch sign, 1½, `5 inches`, `5' 6 1/2"`. Check: unit test
    `AsPeopleWriteIt`.
21. The Derive dialog listed a parameter W as F180_W. Check: `derive_lists_names_as_typed`.

## Found, not fixed
- **`1,000` is 1 mm.** A comma is a decimal comma on purpose (`2,5`), so a thousands comma is read
  that way, silently. Refusing it would also refuse a European's `1,250`. Luca's choice.
- `-2^2` is 4 and `-w^2/w` is positive: FreeCAD's own rule. I do not know what Fusion gives.
- `round(1.26 in)` rounds to whole millimetres, also in an inch design (FreeCAD's rounding).
- A number past 1e9 mm cannot be typed: FreeCAD's box drops the digits that would pass its limit.
- A wrong text and then a click on OK (not Enter) in a dialog without its own block (Move, Emboss,
  Loft, Joint, Flange): the old value is kept and the reason shown, but the dialog closes.
- In the Rectangle's boxes, a click in the view instead of Tab or Enter after `1 1/2` still drops it.
- The columns of Change Parameters cannot be sorted by clicking a header. Not checked in Fusion.
- `_a` is accepted as a name although the message says names start with a letter.
- `2*(3 + 4) mm` (a unit after a bracket) is refused with a reason. Not checked in Fusion.

## Not reproduced
- Undo, Redo and Cancel of a rename, a unit change, an added and a deleted parameter: right each time.
- Circles of references, also through a step's size, a dimension or 60 parameters: refused.
- An inch design saved and opened again, then switched to mm: values and formulas stayed.
- A new user parameter with a d-name already in use: refused.

## Tests run
- Whole unit suite, on 48de0953: `Ran 6739 tests in 201.270s`, `OK (skipped=295)`. Not run again on
  the merged code.
- This area's unit tests with real FreeCAD, on the merged code (93f1a136): `Ran 227 tests in 35.632s`,
  `OK`.
- 383 GUI scenarios with value boxes, dialogs or formulas, on 3d0eb5ca (before fixes 7, 13 and `w!` of
  18): 382 passed. `limits_review: FAILED (twice)`: its search for the thickest wall was cut off by its
  time guard ("about 2.98 mm") with four test runs going at once. Alone, on the same commit:
  `limits_review: PASS (23 checks)`.
- 55 sketch scenarios that type into boxes, on 48de0953: `all passed`.
- 13 scenarios of this area on the merged code (93f1a136), the three new ones among them: `all passed`.
- `check_waits.py`: fixed waits 0.

## Change list
- A size in a dialog's box is never rounded to the digits shown.
- A value a box refuses no longer changes the part, and Enter on it keeps the dialog open.
- The arrow keys and the wheel step on from the number just typed.
- Rectangle, Line and Circle take 1 1/2, 2 in, 1/8" and 5' 6"; what they cannot read is said.
- Sketch tools' value boxes take the inch mark and Ctrl+V.
- The dimension box shows every digit; a sketch text's height is in the design's units.
- Inch designs: Change Parameters no longer refuses good values.
- Change Parameters: OK on a wrong value keeps the dialog open; comments can be undone.
- A value with no finite answer (1/0) is refused with the reason.
- A pattern quantity that is no whole number of copies is refused.
- Deleting a step no longer breaks the parameters worked out from it.
- Signs pasted from web pages, 1½ and "5 inches" are understood.
