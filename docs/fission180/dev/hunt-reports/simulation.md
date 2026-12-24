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

14. **CalculiX's crash on Windows could still fail a study after three tries.** The cause is not
    found (next section), but the odds are now known: in 36 CI runs 138 solves crashed, 14 of their
    second tries (10 %) and 1 of those 14 third tries. Each try crashes about one time in ten
    whatever came before, on a machine that crashes at all. That exit code (0xC0000005) alone now
    gets 8 tries instead of 3; every other unexplained stop keeps 3. The crash comes before
    CalculiX solves anything, so a try costs little. When all 8 crash, the message says that the
    program crashed and the study is not at fault (it showed lines of CalculiX's licence). Checks:
    test_the_windows_crash_gets_more_tries; engine/CalculiX stops without a reason (five crashes,
    then solved). Not yet run on Windows itself: the next normal CI run does that.

## What is left, and why

**Why CalculiX 2.22 for Windows (ccx.exe) crashes.** Three runs by hand of the Windows job (of the
four allowed; the parent asked to stop there), `tools/fission180/windows_sim.sh --lab`.

What is known:

- It depends on the machine GitHub hands out. The same tests had 0 to 14 crashes a run in the last
  36 runs, with no link to the date, the region or the runner image (one image throughout).
- The three runs by hand got five machines, all "quiet": 4 crashes in 14 919 solves (the table; at
  worst 1 in about 1400 on one machine), where a normal run on a bad machine has up to 14 in
  roughly 170.
- The crash comes early: `.dat`, `.sta` and `.cvg` exist and are empty, `.frd` was never written.
  A trace under Wine puts that between "You are using an executable made on ..." and the first
  results: reading the input and setting up.
- It happens with one thread (`OMP_NUM_THREADS=1`), with and without contacts, with CRLF and LF line
  ends, and with nearly all environment variables taken away.
- PARDISO / PASTIX are not in it: the default solver is SPOOLES, so "SPOOLES first" changes nothing.
- Not CalculiX's own source, as far as can be seen: 2.22 for Linux (1 input) and 2.23 (19 inputs)
  use no wrong memory under valgrind; ccx.exe itself ran 300 solves under Wine without a crash.

| Run | Machine | Solves | Crashes (way) |
|---|---|---|---|
| 50902021879 | not recorded | 85 + 4284 | 1 (LF line ends) |
| 50907750741 | EPYC 9V45 | 91 + 2214 | 0 |
| 50907750741 | EPYC 7763 | 91 + 1458 | 1 (few variables) |
| 50913072040 | EPYC 9V74 | 91 + 3700 | 0 |
| 50913072040 | EPYC 7763 | 91 + 2820 | 2 (as is) |

What is **not** known: whether stdin closed, PATH, OPENBLAS_NUM_THREADS or OPENBLAS_CORETYPE help.
None of those ways crashed, but neither did "as is" beside them: with so few crashes that says
nothing, so none of them went in. The debugger never saw a crash (it slows a solve ten times).

Next step for whoever goes on: the lab only answers on a machine that crashes often. Make it stop
at once when the first normal pass has no crash, and run "as is" and the changed ways only where it
has; or let Windows' own page heap (`gflags /p /enable ccx.exe /full`) turn the fault into a crash
every time. The lasting cure may be a newer ccx.exe (Linux already has 2.23): **needs a full build**.

Not to be settled here: it needs a Windows machine that crashes often, or a newer ccx.exe in the bundle (a full
build). Until then the crash is tried again up to 8 times (14 above).

Closed since:

- **A body in several pieces, one of them held only in part**: the pre-check says which way that piece could still
  move (2026-12-22, `sim_depth.half_held_piece`).
- **Remove rigid body modes with loads that do not balance**: the result says how much is left over, along X, Y and Z
  (`simulation_balance`; `sim_depth.out_of_balance`).

## Not reproduced

- Wrong numbers: cantilevers from 0.5 mm to 10 m, end moment, remote force, edge and corner loads, a
  clamped beam under pressure, a thin strip, a part 100 m from the origin: all as the hand
  calculation. A square bar in torsion turns 9 % too little at the default mesh, 1 % at 3 %.
- Undo / Redo of a load, clone, delete, length edits, saving and opening again: right and "out of
  date" when it should be.

## Tests run

On cb12d895 (this branch with `origin/develop` merged):

    sim summary: 256 checks, 0 failed
    simqa summary: 228 checks, 0 failed
    43 scenarios (sim_*, simres_*, journey_*sim*, ai_workspace_simulate): all passed
    check_waits: 0; check_install: all 5140 Fission 180 files are installed

The whole unit suite, on 67ec4ad5 with `develop` of an hour earlier merged, beside other suites:
`Ran 6979 tests in 2656.813s, FAILED (failures=3, skipped=24)`. The three, none in simulation files:
test_presspull_complex_freecad (2.32 s, limit 2 s) and test_insert_damaged_freecad (a time limit), missed
on the busy machine; test_shape_id_freecad (`seam_edges` has no `_stamp`), gone with the newer
`develop`. Each passes when run alone on cb12d895. The whole suite was not run again on cb12d895.

## Change list

- A study tells you when a body is pulled or tipped off its Rough or Separation contact; before, it
  could show results as if the bodies were glued.
- A far too big load is called that, not "not held enough".
- A mesh too fine for any computer is refused before it starts, with what to change.
- The pre-check warns about a load on a fixed face, and names a body with a loose separate piece.
- A Bearing Load set at an angle to its hole pushes with the force you typed.
- Reports and the AI no longer mix up load cases added or deleted after the solve.
- On Windows, a crash of the solver is retried up to 8 times, and explained if it keeps happening.
