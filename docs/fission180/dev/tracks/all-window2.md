# The window, second round (23 December)

On `track/all-window` (this session may push to no other branch; `track/all-window2` was not made). It starts from `track/all`.
Dark and Light look as before: `look_unchanged` and `theme_identity` pass, no baseline was changed.

## The seven repairs asked for

1. **Group names at 150 %**: a name that is too long is drawn narrower, and whole.
2. **Search**: two commands of one name say where each is, "(SOLID > CREATE)".
3. **Neon, workspace button**: bright text on the red.
4. **After a solve**: Job Status shrinks to "Done" and Close in the lower right corner, beside the results. Enter closes it.
   The design keeps the keyboard, so Ctrl+Z still undoes the design.
5. **1366 x 768**: SOLVE shows Solve when only one button fits.
6. **"Could not be computed"**: 22 failures made by hand in real FreeCAD each say what is wrong and what to do
   (`step_reasons_check.py`).
7. **Neon tick boxes**: visible in Export, Derive and Create Drawing.

## The five-minute tours, with a real mouse

Every step in the four reports works, but Ctrl+Z after Import (d2) did not. Repaired on the way:

- **Configuration Table**: Ctrl+Z and Ctrl+Y did nothing while the table had the keyboard. They work now.
- **Check All**: the reason was cut off by the column. It now stands whole under the list.
- **A size of 0**: the Extrude was blamed too ("a curve was deleted"). Only the sketch is named now.
- **Configure**: sizes with the same words ("Sketch 1 Linear Dimension") show their value.
- **Add Series**: says what `{length}` and `{n}` do. A stray "1" over the empty list is gone.
- **Code**: a coil whose turns touch says how high the shape is and which number of `helix` to raise.
- **Pre-check, Frictionless in a Modal study**: the sentence spoke of "modes". It now says what is missed, and to draw the
  whole part and hold it where it is really held.
- **Results Details, heat**: "go in and out again, through Applied Temperature 1" named one load for both ways. It says "go in,
  and leave again through ...".
- **Sculpt**: "refine the faces" now names the button, Refine Here.

## Seen, and left

- Clay Analysis and Wrap Mesh name a place by coordinates, "near (14.46, 21.9, -14.46)". A mark in the view would say more.
- Results Details gives conductivity in W/(m K) in an inch design too, as the material dialog does.
- `all-window-dark-light.patch` (grey buttons, list ticks in Dark and Light) still waits for Luca.

## Not tried

- Windows, a real graphics card, the real renderer (its download is blocked here).
- An inch design's heat was looked at in one study; the other results in inches only by the tests.

## Checked

- Window tests on the final code, all pass: `configurations_table`, `_broken`, `_careless`, `sim_qa_beginner` (now with Ctrl+Z
  and Enter after a solve), `journey_sim_bracket`, `form_sculpt`, `code_dialog`, `search_by_use`.
- Window tests that passed earlier in the round, before the last small edits: `look_unchanged`, `sim_first_walk`,
  `sim_study_types`, `sim_setup_kinds`, `sim_five_minutes`, `sim_qa_close`, the other `configurations_*`.
- All 689 unit test files ran (in two parts): 9 failed. 8 fail on the version this round started from too, so not from here:
  `form_entries`, `same_answers_quicker`, `screens` (repaired in `track/all` since); `form_shell_freecad`, `form_ai_freecad`
  (still fail on `track/all`); `exact_volume_freecad`, `lattice_freecad`, `configurations_freecad` (Judge: 51 cases of 60;
  not run on today's `track/all`).
- The ninth, `sim_studies_freecad` (what people do wrong), failed once in the full run and passed twice alone. Cause not found.
