# Parity report: LOFT AND SURFACE (2026-12-22)

Branch `parity/loft-surface`. Gaps G-51 to G-56 and G-31.

## Next

The open list was closed on 2026-12-23. What is left, and why, stands below.

## Built

1. **Loft: any number of rails (G-51).** Solid and surface Loft. New files `fission180/loft_skin.py`
   (geometry) and `loft_skin_core.py` (rules, no FreeCAD): Fission 180's own loft, used where
   OpenCASCADE has none: three rails or more, closed lofts, start points. One and two rails on an open
   loft are built as before. *Try:* two circles, four arcs from one to the other, Loft, pick the circles,
   the Rails box, the four arcs. *Measured:* a barrel's volume within 0.0001 % of the formula, the rails
   on the surface within 0.0001 mm; ovals, squares with rails on their corners, a quarter and a half turn.
2. **Closed lofts with rails or a centerline (G-51), and smooth where they close.** Four circles round a
   ring with a circle as centerline or one to four circular rails: a torus within 0.0005 % of 2 pi^2 R r^2,
   hollow profiles too. Plain closed lofts turned a corner of 28 degrees at the first profile (a ring of
   four circles); Fusion's join is smooth (API help), so new ones are. A closed loft saved before keeps its
   shape until Closed is ticked again (AI and test steps: step rules 9).
3. **Start points (G-52).** A blue ball on every closed profile in both Loft dialogs, while the Profiles
   box is active. The balls loft to each other; drag one along the outline (it rests on corners and the
   middles of sides), Reset Start Points. *Try:* two squares over each other, drag the upper ball to the
   next corner: a quarter twist, 10666.67 mm3 worked out by hand. The start stays on its corner when the
   sketches change size, after save and open, in a moved body.
4. **Patch: Tangency Weight (G-55).** 0.1 to 2, for all edges or per edge with Group Edges off
   (`surface_patch_weight.py`). 0.5 is the patch as it was. On a round opening the height is
   r tan(a) x 2w / (2w + 1): checked at seven places along the dome for five weights, within 0.001 mm.
5. **Taper from a slanted or curved start (G-54).** `surface_taper.py`: the wall stands at the taper to the
   direction everywhere, corners shared. Checked: angles of all walls, volumes of a square out and in
   against the same body cut from a block by hand-worked planes, cylinders, a circle, a rectangle.
6. **Extrude All follows the timeline (G-31).** `surface_through_all.py`: bodies put in or dragged before the
   step count, those dragged behind it or deleted do not; bodies hidden when it was made stay out. The AI
   no longer has to list the bodies.

The AI: `loft` takes any number of `rails` and `start_points`; surface steps `start_points`, `weight`,
`edge_weight`.

Checks: `Fission180Tests/headless/loft_surface_parity_check.py` (run by
`unit/test_loft_surface_parity_freecad.py`), `unit/test_loft_skin_core.py`, scenarios `loft_start_points`,
`loft_many_rails`, `surface_patch_weight`, `surface_extrude_starts` (real mouse and keys, undo, redo,
edit, Cancel; the first one save and open too).

## Fixed

- **A New Body made while a surface body was the one worked in replaced the surface.** A surface body has
  no solid and was taken for an empty one: a box, an extrusion, a loft or a sweep became its next step and
  the surface was gone. Now a body of its own (`bodies.has_result`; one condition each in `extrude.py`,
  `loft.py`, `sweep.py`, `revolve.py`, `primitives.py`). Seen with the AI's steps before the fix; Revolve has
  the same change but no check of its own.

## Closed already

- **G-56** Extend, Align Edges: `surface_geom._aligned_extend` (surface part 3), golden
  `surface3_extend_align_edges`. Checked here too: the wide side (262.5 mm2), both at once (300), a slanted
  side (183.54), a half cylinder: all right.
- **G-53** Sweep, Path + Guide Rail extents: Perpendicular to Path / Full Extents and Guide Rail Distance
  (`surface_geom._rail_extent`), golden `surface3_sweep_rail_perpendicular`, scenario
  `surface3_sweep_extrude`. Read and its scenario run again, nothing changed.
- **G-55, first half**: Continuity per edge (Group Edges off).

## Closed on 2026-12-23

- **Rails to a point**: a Loft with rails can begin or end in a point, in both tabs. Two rails joined over the
  top, or one arc drawn over it, count as two. A dome is half a ball within 0.02 %.
- **G-70, one or two rails between profiles that turn**: exact now (3926.990 against 3926.991 mm3; it was
  3889), and every surface loft along rails. Lofts made before keep their shape. AI rules 12.
- Found while testing that: with straight profiles, or a rail that arrives along a profile's plane, a loft with rails
  could ripple (up to 0.7 mm off its rail; three rails had this since they were built). Fixed.
- **Tangency Weight with Interior Rails / Points** works: the patch goes through them and the weight shapes
  the rest.
- **The volume of a patch with weight 0.1** is right in Measure and Properties (it was 0.3 % off).
- Checks: `loft_surface_parity_check` `rails_to_a_point`, `one_and_two_rails_that_turn`,
  `straight_profiles_and_rails`, `rails_that_end_along_the_profile`,
  `patch_weight_with_interior`, `patch_weight`.

## Left, and why

- **Curvature patches are refused with the reason.** With core patch 14 built in, OpenCASCADE takes the setting but
  bulges to 28.7 where 20 is right (found on 2026-12-22, next/two), so there is nothing to give a weight to yet. The
  weight's own rule is ready and tested (`patch_weight_keeps_the_bend`). It needs OpenCASCADE's patch replaced.
- One start point per profile: no source says how Fusion's several points work.
- Fission 180's own rules, where Autodesk's documentation gives none: how much a weight does, the taper from a
  slanted start, that a closed loft's rails and centerline are closed curves, All and later changes.

## Tests run, open lists round (2026-12-23)

For all six reports, with `develop` merged in:

- golden "{'pass': 727, 'xfail': 2}"; headless: every summary "0 failed".
- 88 scenarios of looks, surfaces, lofts, animation, display and INSPECT, before the last merge: 84 passed. Of the
  other four, two were faults and are fixed (a loft with straight rails; Unstitch of a whole solid); two were about
  dialogs in an empty design, settled on `develop`. After the merge 11 of them were run again: "all passed".
- unit, before the last merge: "Ran 7951 tests in 2023 s", 11 failures and 1 error. One was from this round (a gear
  measured with too many cuts, fixed) and one a test that names the newest rules (now 12). Five are generated files,
  made by the parent. `test_edge_kinds` and `test_thread_faces` fail on `develop` of that day as well; `test_fighting`,
  `test_fillet_asymmetric_corners` and `test_windows_files` pass alone. After the merge only the tests of the files
  touched here were run again.

## Tests run

With `origin/develop` deb9993d (nothing newer to merge at the end):

- golden, on 7dd9076b: "golden summary: {'pass': 720, 'xfail': 2}" (the two expected failures are old ones)
- 30 scenarios of lofts, sweeps and surfaces, on 7dd9076b: all passed
- headless, on 84cf06c7: "1102 calls, 0 failed", "docs summary: 259 items, 0 failed", "agent summary: 81
  checks, 0 failed", "rebuild summary: 6 parts, 178 checks, 0 failed", "recognize summary: 71 parts, 0 failed"
- unit, on 84cf06c7: "Ran 7058 tests in 3027.021s, FAILED (failures=4, skipped=25)":
  - two in `test_ai_docs_contract`: the generated AI docs are out of date. **They stay red until the parent
    runs `tools/fission180/make_ai_docs.py`.**
  - `test_step_rules`, which said rules 8 are the newest: they are 9 now. Test brought up to date, passes
    (10a2a07b).
  - `test_big_part_speed`: 25.5 s, allowed 25, while two suites ran side by side. Alone 17.6 to 21.7 s in four
    runs, plain `develop` 17.5 to 21.1 s: no slower.
  The whole unit suite was not run again after that.
- After 7dd9076b only the AI's edit of a surface loft's start points and tests changed; the scenarios and
  golden models were not run again for it.

For the merge: `step_rules.RULES` went from 8 to 9 (and `RULES_MAX` in the golden schema). Another branch
that adds rules 9 too needs its own number.

## Change list

- Loft follows any number of rails, in the SOLID and the SURFACE tab.
- A closed Loft can follow rails or a centerline, and is smooth where it closes.
- Loft: drag the balls on the profiles to choose which corners go to each other; this takes a twist out.
- Patch: Tangency Weight works, for all edges or for each edge, and makes the patch fuller or flatter.
- Surface Extrude can have a taper when it starts on a slanted or curved face.
- Surface Extrude, All also goes through a body put in before it later.
- A new body made while you work on a surface no longer replaces that surface.
- The AI can use any number of loft rails, start points and the patch's weight.
