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

7. **Sweep with a taper or twist round a sharp corner made a broken solid of the wrong size**, taken
   without a word (a 6 x 4 profile round an L, taper 2: 5099 mm^3 instead of 4570, not a valid solid;
   FreeCAD's sweep cannot do it). The taper is now built with its walls meeting on the corner's mitre;
   a twist, or a taper where the path also has arcs, says to round the corner.
   (Another hunt made the same with guide rails too, on `develop` first: that one is kept, mine is out.
   What is left of mine: a line between corners too short for the profile, and a last check that the
   solid is sound.)
8. **Sweep and Pipe round a bend tighter than they are thick ran through themselves.** Sweep says so;
   Pipe holds the size at the largest that fits.
9. **Sweep, Parallel, along the profile's own plane** left that leg out silently. Now it says why.
10. **Loft with the profiles picked out of order was built inside out** (volume -1760 mm^3) and a Closed
    loft of profiles in one line ran through itself (or said "Failed to create shell"). Both say why.

    Check for 7 to 10: `headless/sweep_loft_sound_check.py` (27 checks), run by the unit tests. Limits
    are checked only when a dialog, script or AI builds the step: a saved design still opens as it was.

11. **Rib, Web, a Hole's place and Extrude's Start Offset forgot a parameter typed in them**: `wall` became its number
    of that moment and stayed there when `wall` changed. They keep the formula now, list it, and show it
    again when edited. (Extrude: the hidden `ExtrudeStart` helper carries it. Hole:
    its sketch's constraints, for Distance 1 and 2 or X and Y; a click or a drag drops them.)
12. **Every value box could lose digits.** FreeCAD's box rounds a value set by code to the two decimals
    it shows (8.4667 became 8.47). Seen in Hole: a hole 1/3 in from the edge, edited, only Y typed: X
    moved to 8.47. Fixed in the one place all boxes use (`taskui.DistanceField._put`).
13. **Pipe and Coil took a size by a formula with a minus sign** and could not be edited again (OCC errors
    in the Report view). Refused at once now: "must be larger than 0". (A typed `-5` still means 5.)
14. "SketchBased: No faces found in this direction" (Extrude, All, New Body) is said in plain words.

    Checks for 11 to 13: scenario `create_formulas_kept`, `extrude_formulas_sides_check` (now 44).

15. **Hole, Taper Tapped with the extent All failed for the small sizes** ("Hole error: Could not revolve
    sketch"; the first sizes offered, 1/16 and 1/8 NPT, on a 60 mm part): FreeCAD's through-all is twice
    the part's size, and the taper closes before that. Now as deep as the size allows; a part that is
    really too thick says so.
16. **Hole: raw or missing words.** A counterbore as wide or as deep as the hole: "BRep_API: command not
    done". One -1 mm deep, or a countersink of 180 degrees: left out without a word. All say why now.
17. **Sweep's Distance box swallowed keys**: `5 mm` came out as `mm`, `-1` as `-`, and the dialog
    complained about those. Now: "type a number from 0 to 1".

18. **A size typed in another unit changed by the rounding of what the box shows.** Design in inches,
    Extrude `10 mm`, then any other box: 9.906 mm (0.39 in). Rib `5 mm`: 5.08 mm thick. The box now holds
    what was typed (`taskui.DistanceField.hold`). Check: `create_formulas_kept` F5.

    Checks for 11, 15 and 16: `headless/hole_values_check.py` (20 checks), run by the unit tests.

19. **A whole sketch whose loops cross or lie side by side was taken wrongly.** Two overlapping 20 mm
    squares, the whole sketch: Extrude's dialog took one of them, a script or an AI got an empty solid;
    Revolve made minus one square; Sweep made nothing. Two holes that cross came out wrong too. Now all
    the areas are taken, together (Fusion lets you pick each area; the whole sketch means all of them).
20. **Extrude, Two Sides: the second arrow stopped at the sketch**, though its box takes a negative
    distance (item 6). It can be dragged past it now.
21. "No face selected" (Extrude, To Object) is said in plain words.

    Check for 19: `extrude_formulas_sides_check` (now 60).

22. **Loft along a centerline that stops short was cut off with it.** Two circles 30 mm apart, a line of
    20 mm: a loft of 20 mm, taken without a word. It says now which profile it does not reach.
23. **Loft of profiles in one plane was a step with nothing in it** (volume 0), or said "shape is invalid".
    Now: it comes out flat, pick profiles that stand apart. FreeCAD's own words ("Segments of a
    Loft/Pad...") go to the Report view only.

    Check for 22 and 23: `sweep_loft_sound_check` (now 36).

24. **Revolve, Sweep, Loft and Pipe refused to start in a new, empty component**, with a sketch of the
    design in plain view. Another hunt fixed the same at the same time; that one is kept, with one more
    check from here: scenario `create_other_component`.
25. **A hole on a curved face** lost what keeps it on the face when its sketch was made again: a mistake
    in fix 11 here, found by the golden models and put right (also found on `develop` by another hunt).

26. **Loft and Sweep: a click in the middle of a thin area took its outline** for a rail or a path (an
    ellipse some 10 pixels high on the screen: "Rail 1 does not touch profile 1"). Inside an area that is
    not picked yet the area is meant now, unless the click is right on a line, as Revolve did already.
    `replay_03_surfboard` failed on `develop` because of it. (Another hunt fixed it at the same time; that
    one is kept.) Check: scenario `create_thin_areas`.

## Found, not fixed

- **Emboss over a hole in the face** closes the hole, as it should, but with a skin that reaches 0.005 mm
  down into it (the overlap that glues an emboss to the part). Too small to see or print.
- **Hole as big as the part**: the body becomes empty without a word (Extrude does the same on purpose:
  "used up"). What Fusion says there I could not check.
- **After a typing error in Extrude, OK stays refused until that box is typed in again.** Safe, a little
  strict; it was so before.
- **Emboss and Loft do not take a whole sketch selected in the browser** before the command; clicking
  its areas works.

- **Fails on `develop` too, not from this branch** (each was run there): `dimension_names_steps` (a
  warning in Trim the scenario does not expect); `replay_13_tesla_turbine` ("five 1/16
  holes": a sketch pattern set to Symmetric runs sideways now, it ran upwards);
  `insert_damaged_check` (two damaged .stl files) and `shape_id_check` (`seam_edges` has no `_stamp`).
  The last two were seen on `develop` of 22:25 and pass on the later one.
- `first_hours_name_tag` failed twice on a very busy machine and passes on a quiet one: it types a size
  right after the double click on Sketch 1, without waiting for the sketch to open.
- `test_big_part_speed_freecad`: "the seams of ring ([1, 2, 3, 4], [2, 4])", on `develop` since its last
  merges too (`seam_edges.py` was changed there).

## Not reproduced

- `fillet_live` failed twice in the first wide run ("no exact rebuild between the moves") with the
  machine fully busy, and passes since.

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

- `sweep_loft_sound_check`: 27 of 27. Golden models twice: 720 pass, 2 expected failures. Scenarios, all
  PASS: the sweep_loft_* of sweep and loft, gaps_loft_ends, gaps_sweep_guide_surface,
  modeling2_sweep_formula, primitives_pipe, primitives_qa_pipe, primitives_qa_paths, replay_03, 05, 11, 17,
  book_extrude_loft, surface2_solid_loft, construction_coil_reopen, limits_primitives.

- `hole_values_check`: 20 of 20. Scenarios, all PASS: hole, hole_edges, hole_qa, hole_qa_more, hole_qa_part,
  hole_qa_thread, hole_sketch, hole_tapped, book_hardware_holes, book_modifyc_hole_drag,
  book_modifyc_hole_sketch, drawing_hole_note, create_formulas_kept, sweep_loft_sweep_cut,
  modeling2_sweep_formula, sweep_loft_rib.

- After 18, all PASS: create_formulas_kept, units_inch_commands/decimals/hunt, value_box_units,
  vex_qa_inch, value_box_dialogs, book_params_units, limits_presspull.

- Last run, on `develop` of the night merged in: 128 scenarios of the area (extrude, revolve, sweep, loft,
  rib, web, emboss, coil, thread, hole, shapes, pipe, value boxes and the replays near them): 127 PASS,
  `replay_03_surfboard` failed and led to 26. After 26: it and 22 more of sweep, loft and revolve PASS.
  Golden models: 720 pass, 2 expected failures. Unit tests: 7029, all OK but the big part one above.
  Before that, a wide run over 252 scenarios of other areas too.

## Change list

- Typing a division by zero (`10/0`) in a size box no longer freezes Fission.
- Every dialog says why something typed is not a size, and no longer makes the step with the old size.
- Editing an extrude or revolve that uses a formula (`-w`, `2*(w+2)`, a Symmetric one) no longer changes
  its size or side.
- Extrude, Two Sides: a negative distance goes the other way, as its arrow shows (10 and -5 is the slab
  from 5 to 10).
- Sweep: a taper round a sharp corner is right; what cannot be swept says why instead of making a broken
  part. Pipe stops at the largest size its bends take.
- Loft: profiles picked out of order, or a Closed loft that would run through itself, say so.
- Rib, Web, a Hole's place and Extrude's Start Offset follow a parameter typed in them.
- Value boxes keep every digit: editing a hole no longer moves it by the rounding of the shown number.
- Hole: Taper Tapped through the part works for every size, and sizes that do not go together say why.
- A size typed in another unit than the design's (`10 mm` in an inch design) is kept exactly.
- A sketch with overlapping or touching shapes: Extrude, Revolve and Sweep take the whole of it.
- Extrude, Two Sides: the second arrow can be dragged past the sketch.
- Loft: profiles in one plane, or a centerline that stops short, say so instead of making a wrong step.
- Revolve, Sweep, Loft and Pipe start in a new, empty component and take a sketch of the design.
- Loft and Sweep: a click inside a thin area picks the area, not its outline.
