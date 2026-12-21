# Bug hunt report: simulation

Branch `hunt/simulation`. Checks named "engine/..." are in
`Fission180Tests/headless/sim_benchmarks.py`; unit checks are `BeginnerSlips` in
`Fission180Tests/unit/test_simulation_core.py`.

## Fixed

1. **A body pulled off its Rough or Separation contact was "solved" as if it were glued.** Two
   10 x 10 mm bars end to end, the first held, the second pulled away with 100 N: 0.0005 mm, green.
   Cause: `*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR` without its second number lets CalculiX
   hold a pull of its own choosing (between 300 and 1000 N on this contact). Now 0.01 MPa
   (`CONTACT_PULL`). Check: engine/contacts: a body pulled off its contact; unit test_separation.
2. **When such a solve did fail, the reason was wrong**: "Two constraints hold the same corner or edge".
   Every solve with contacts prints "Decascading the MPC's", which with any `*ERROR` was read as
   clashing constraints. Now the contact is named. Check: test_a_contact_that_lets_go_is_not_two_constraints.
3. **A body tipping off its Rough contact solved without end** (over 95 s, steps getting ever
   smaller). The smallest step is now a thousandth of the load (`CONTACT_MIN_STEP`): it stops
   after about a minute with the sentence of 2.
4. **A far too big load was called "not held enough"** (1e8 N on a beam fixed at its end), so a
   beginner added constraints instead of looking at the number. Also in the solve window's "moved
   more than half its size". Check: test_too_big_a_load_is_not_called_a_loose_model.
5. **A mesh no computer can solve was started without a word** (element size 0.05 mm on a 100 mm
   bar: at least 600 million nodes). The pre-check refuses it from about 3 million nodes and warns
   from 300 000. Check: test_a_mesh_no_computer_can_solve_is_refused_before_it_starts.
6. **A load on the fixed face solved to all zeros without a word.** Now a warning. Check:
   test_loads_only_where_the_model_is_held_do_nothing.
7. **A Bearing Load at 45 degrees to its hole pushed 1.41 times too hard** (1000 N gave a reaction
   of 1414 N). It now pushes across the hole with the size typed. Check:
   test_a_bearing_load_askew_to_its_hole_keeps_its_size.
8. **One body in two separate pieces, one held by nothing**: the pre-check was green and the solve
   said "every body must be held". Now it says which. Check: engine/a body in two pieces.
9. **Load cases made or deleted after the solve**: a new case showed another case's numbers (the
   report, the AI's study_results and study_probe), a deleted one stayed in the report as "2".
   Check: engine/results of a load case made or deleted after the solve.
10. **Held at one corner**: three odd axes ("(0.796, -0.429, 0.427) through (28.28, ...)") are now
    "turn any way about the point (0, 0, 10)". Check: test_a_model_held_at_one_corner...
11. **Poisson's ratio 0.5** (the material window allows it) was "has no Poisson's ratio". Check:
    test_a_poissons_ratio_out_of_range_is_not_called_missing.
12. **Infinite or not-a-number values** (scripts, the AI) solved as zero load, or stopped with "The
    solve failed: syntax error". Check: test_a_direction_or_setting_without_a_finite_number_is_refused.
13. `run_tests.sh`: two runs started at the same moment shared a temporary file and one could lose it.

