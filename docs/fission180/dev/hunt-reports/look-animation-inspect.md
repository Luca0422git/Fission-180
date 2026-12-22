# Hunt report: look-animation-inspect (2026-12-21)

Appearance and Physical Material, display settings, the Animation workspace, INSPECT.

## Fixed

1. **Measure said two planes (or axes) that meet far away are apart.** Two planes 100 mm apart and
   half a degree out of parallel read 91.273 mm; they meet, so it is 0. Cause: endless planes and axes
   were measured as finite sheets of about 1 m. Now worked out from their positions and directions
   (`measure._endless`). Check: `look_inspect_hunt_check` A (8 of its lines failed before).
2. **Measure gave too long a distance to a cone that runs to a point (a drill's tip).** Up to 3 % too
   long in about 1 position of 14 (two pointed cones, 200 positions: 14 wrong). Cause: OpenCASCADE's
   distToShape misses the nearest point of a cone's side and answers with its rim or tip. The cone's side
   is searched again from the nearest of a grid of points (`measure._nearer`). Check: B.
3. **Interference said "the bodies do not overlap" when a body's name holds a `|`.** The stored line was
   split at it and the row lost. Check: C.
4. **Interference's volume differed from Measure's for spline walls** (938.880 and 938.838 mm3 for the
   same solid). It now uses the same exact measuring (`mass_exact`). Check: C.
5. **Draft Analysis coloured half the walls red on a part drafted exactly the asked angle** (range
   2 .. 2 on a 2 degree draft): 1.9999999999 against 2. Check: D.
6. **Measure, Selection Filter Body or Component: a picked one clicked again was not dropped** (an edge
   or face is). Check: scenario `hunt_inspect_components` C, D.
7. **Measure forgot a measured component when a step was undone while it was open** (the AI's undo; a
   person's Ctrl+Z ends Measure). Check: `hunt_inspect_components` E.
8. **Publish Video as PNG images deleted a folder.** Save As "Pictures" with PNG chosen, where a folder
   "Pictures" is there already: the whole folder went, with everything in it. Now only pictures of an
   earlier video (`frame_00001.png`...) are replaced. Check: scenario `book_animation_publish` (a
   person's file in the folder) and `test_animation_core` SaveAs; both failed before.
9. **A video named "Arm v1.2" got no .mp4 ending** (".2" was taken for a file type), so Windows would not
   open it; choosing another File Type turned it into "Arm v1". Check: SaveAs.
10. **The last moment was missing from a video** when the storyboard's length is no whole number of
    frames (2.3 s at 24 a second ended at 2.292 s). Check: `test_animation_core` Frames.
11. **Animation: a part moved in the middle of a turn jumped somewhere else on OK, and Restore Home there
    did not bring it home.** The new action was put before the running one. Check: `test_animation_core`
    "recorded during a turn" (153 of 500 random storyboards wrong before).
12. **Reverse Storyboard showed a part that was hidden** when Hide had been recorded twice. Check: "a
    second hide".
13. **A turn's trail line stayed the old arc when only its axis or centre changed.** Check:
    `look_inspect_hunt_check` E.
14. **Test runner:** two `run_tests.sh` started together lost each other's font set-up, and `neon_switch`
    then failed for its fonts only (`run_tests.sh`, a file name per run).
15. **Decals on round sides.** A thin stripe of the whole picture was also drawn on the far side of a
    shaft (every decal on a full cylinder: 1.6 % too much area), and a decal moved round it was cut off
    past the far side and gone at 90 mm on a 40 mm shaft. The unrolled cylinder was cut opposite the
    decal's first place and triangles across that cut stretched over the picture
    (`decal_core.round_uvs`). Check: `look_inspect_hunt_check` F.
16. **A decal on top of a box rounded all over was on its bottom too** (Chain Faces is on by itself, and
    the picture was laid straight through the part). Only faces that look the picture's way get it. An
    older design's decal takes the fix when it is next computed. Check: F.
17. **A painted face lost its colour** when a hole was drilled through its middle, when the part was made
    taller or shorter, or when a cut split it. Cause: a face's look was tied to one point in space. It is
    now followed: found on the step it was given on by FreeCAD's own name for it, then from step to step
    (`appearance_faces.py`, new; also about 30 times faster on a part of 150 faces with 60 painted). Looks
    stored before still work, and take the fix when the face is painted again. Check:
    `look_inspect_hunt_check` G. (The old code cannot run that check, it has no such module; asked directly it lost the red
    top after a hole through its middle, a pocket there, 10 to 14 mm taller and 40 to 15 mm shorter.)
    On the screen: scenario `hunt_face_looks` (5 of its 15 lines failed on the old code).
18. **Section Analysis drew the cut faces in the wrong place for a component that was moved**: where the
    part was modelled, not where it stands. Check: scenario `hunt_section_components` A, B, C, E.
19. **"From Body" section colour stayed grey** on a body with an Appearance or a material. Check: D.
20. **A body hidden with its eye while its sketch still shows** (the usual state after hiding a body made
    from a visible sketch) still counted in Center of Mass, kept its colours in Display Component Colors
    and its stripes in the analyses, and its hidden edges in the "with hidden edges" styles. Any hidden
    body kept its stripes. Check: `hunt_inspect_components` F.
21. **A material's density could be "nan" or endless** (a body then had no mass). Refused now, and more
    than 1000 g/cm3 too; "0,5" is taken as 0.5 when a copy is made. Check: H.
22. **Properties gave the wrong size for round bodies**: a cylinder of 20 mm read 19.85 mm wide once the
    window had drawn it, a ring 54.12 instead of 50, a spline wall 21.93 instead of 18.17. Cause: the box of
    the triangles on the screen, or of the curves' control points. Check: I (6 lines failed before).
23. **The read-out at the corner of the view disagreed with Measure**: a round side's Loop Length counted
    the line where it closes on itself twice (82.832 for 62.832 mm); distances and angles now come from
    Measure's own rules (pointed cones, slanted round parts). Check: J.
24. **A copy lost the paint of its faces**: a pasted or patterned component, Create Copy, a body inserted
    from another design. The copy's faces are now found by FreeCAD's name of the original's and follow its
    size. The same for a piece split off a body (its faces are looked for on the body it came from) and
    the new body of a Combine. Check: K.

## Closed on 2026-12-23

- **Center of Mass of free-form bodies** is exact, the same number as Properties. On the way: the exact
  measuring itself was up to 7e-5 off for a wavy block as long as wide, because it cut the block along its waves
  only. It now also cuts across.
- **Painting a body paints every copy of its component**, faces too, whichever copy is clicked. A look dropped on
  one component's row stays on that copy. Source: Autodesk API help (occurrences; `Occurrence.appearance`).
- **A decal in an older design** gets its picture cut again when the design is opened.
- **Display Component Colors after deleting a component**: already gone, the colour comes from the component's
  own number.
- Checks: `reports_closed_check` `looks_of_copies`, `centre_of_a_wavy_block`, `older_decal`.

## Not reproduced

- A hidden component still counted in "all visible bodies" of Center of Mass: hiding it with its eye
  gives the right centre (kept as a check: `hunt_inspect_components` B).

## Tests run

Last run, on d61ec716b0 (this branch merged with `origin/develop` of 21:35 UTC, twelve hunts in it):

- 89 scenarios (8210 checks: the area's, the new ones, and those around split, combine and copies), in three
  parts: `== [Fission 180] all passed` three times.
- `Ran 6911 tests in 1738.110s`, `FAILED (failures=1, skipped=24)`. The one:
  `test_theme_identity.test_dark_and_light_unchanged` ("Changed: viewer_settings_dark"). **Not from this
  branch: it fails the same on `origin/develop` alone (57afea4d0e).** It comes with a5d9071fb0 ("Undo keeps
  100 steps instead of 20", theme.py), and will make CI red until settled. Left alone: the test says to fix
  the code, never the fixture.
- `[Fission 180] golden summary: {'pass': 720, 'xfail': 2}`, before that second merge (not run again).
- Then `origin/develop` (57afea4d0e) was merged once more: a conflict in appearance.py settled (its
  `shape_id` is used in `appearance_faces.py` now). After it only `hunt check done 133`, `hunt_face_looks`
  and `book_looks_faces` were run: all passed. The full suites were not run again on that commit.
- `hunt check done 133`, no BAD (`test_look_inspect_hunt_freecad`).
- `check_waits: fixed waits 0 (allowed 0)`.
- Not run: `--only headless` (the AI tools), `--stress`, `xr_check.sh`.
- Before any change, `neon_switch` failed twice (fonts: fix 14) and passed after it.

New: `appearance_faces.py`; scenarios `hunt_inspect_components`, `hunt_section_components`,
`hunt_look_careless`, `hunt_face_looks`; `headless/look_inspect_hunt_check.py` with its unit test.

## Change list

- Measure: planes and axes that meet far away now show distance 0.
- Measure: distances to pointed cones (drill tips) are exact.
- Measure: click a picked body or component again to drop it.
- Interference finds overlaps of bodies whose name contains "|", and its volumes match Measure's.
- Draft Analysis: walls drafted exactly the asked angle are no longer red.
- Publish Video: PNG pictures no longer delete a folder of the same name with your own files in it.
- Publish Video: names with a dot ("Arm v1.2") get their .mp4 ending; the video shows the very last moment.
- Animation: moving a part while it is turning leaves it where you put it; Restore Home always brings it home.
- Animation: Reverse keeps hidden parts hidden; trail lines follow a changed axis.
- Decals on round parts: no stray stripe on the far side, and they can be moved all the way round.
- Decals on parts rounded all over no longer show on the underside as well.
- A painted face keeps its colour when you drill through it, cut it in two or change the part's size.
- Section Analysis shows cut faces in the right place on moved components, in the body's own colour.
- Hidden bodies no longer count in Center of Mass or show stripes and component colours.
- Properties gives the exact length, width and height of round and free-form bodies.
- The selection read-out gives the same loop length, distance and angle as Measure.
- Copies of a component or a body, and the pieces of a split one, keep the colours of painted faces.
