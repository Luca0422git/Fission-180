# Hunt report: direct edits (branch `hunt/direct-edit`, 2026-12-21)

Press Pull, Offset Face, Delete Face, Replace Face, Split Face, moving and turning faces. Every
result was compared with a solid worked out another way (the part cut out by planes, plain
booleans, or by hand): volume, number of faces, valid, no faces that cross each other.

The new permanent check, `Fission180Tests/headless/direct_edit_check.py` (random flat parts, and
what a person meets), has 172 checks. On the code before this branch 61 of the 170 it can finish
fail (the other two, "not a number" and "infinite" as a distance, hang it for good).

## Fixed

1. **Press Pull of one chamfer of a chamfered box was wrong or refused** (open question 1). It was
   worse than reported: -0.5 was refused, and +0.5 "worked" with another chamfer filled in
   (4138.7 mm3 where 3871.2 is right on the 20 x 20 x 10 box). Cause: where two chamfers end, four
   faces meet in one corner; once one face moves they no longer meet in one point. The flat-face
   mover gave up there, and the general way's healing extended the wrong faces. Now the corner
   comes apart as it should (`presspull_planes._Net._split`).
2. **Pushing or pulling past a small neighbour**: a chamfered box's top pushed 3 mm down (past its
   2 mm chamfers) was refused as "gained material". Faces with no room left now go, on the way.
   Pulled out past the point where the face itself is gone, it is refused with that distance (the
   arrow stops there); before, a step stuck out.
3. **The same with a hole or a boss in the face**: works too.
4. **A pocket's floor pushed into a slot that runs under it** gave a solid whose faces cross (up to
   760 mm3 too little), shown as done. A regression of today's `presspull_planes` merge.
5. **A spline wall between flat walls** (open question 2): +2 gives 6 faces. OpenCASCADE had closed
   one gap and not the other, and the step left was not noticed. Where it really cannot meet its
   neighbours (+5) it is refused; the solid there had crossing faces.
6. **Healing that takes far too much**: a cone standing on a cone pushed 0.01 mm lost 137 mm3. A
   healing that changes far more than the wedge beside the moved face is not taken any more
   (`presspull_core._near_steps`; Replace Face has the same guard).
7. **Rounds beside a pushed face**: on boxes rounded one edge after the other, a push of 0.01 mm
   took 9 to 34 mm3 off the corners. The rounds are only taken off and made again when that gives
   the same part back.
8. **Turning a face (Move, Object Faces) or Replace Face onto a leaning plane**: about one random
   part in three came out wrong without a word, also for one degree. The face's plane is turned
   exactly now (`presspull_planes.turn_plane`); rounded boxes and rods are pulled out and cut back.
9. **Replace Face onto a hollow round target** (a box's top onto a valley) was refused ("would cut
   the body into pieces"): the far side of the cylinder was taken as well.
10. **Turning a face by 90 degrees** gave a block six times as big. Refused with the reason.
11. **Moving a through hole along itself** left material in its lower end (it became blind);
    tilting one left slivers.
12. **A square pocket or boss could not be found as a feature**: moving a pocket gave a wrong
    solid (500 mm3 too much), and the same search serves Pattern of faces.
    `pattern.face_tool` stopped with an error of its own.
13. **Move ignored clicks on faces of a plain imported solid** (Press Pull and the others take it).
14. **Split Face, Along Vector never worked**: every tool was refused with an OpenCASCADE path in
    the message.
15. **Split Face with a loose line** (a second line that ends in the face) left an edge that
    divides nothing in the part. A single line that ends in the face now says so.
16. **Split Face of a round wall by a circle or a round tool** gave a part that fails
    OpenCASCADE's check (edges up to 0.12 mm off their faces).
17. **Delete Face** of a face whose neighbours meet further out (a cut-off tip) was refused.
18. **Merging faces** (outside my area, `merge_faces.refined`): on round walls that end slanted
    removeSplitter makes a seam that lies off the wall. That merge is not kept any more. The
    second merger, UnifySameDomain, is not tried on such parts: it can hang for good.
19. A distance that is not a number hung Press Pull for good. Refused.

Commits: e209bf15 (1-4), be3daeb3 (5-7), 8ddd8b22 (8, 9, 14-18), 590a4a6f (13, the checks),
c56682d6 (10-12, 19), 4ac9d26d (wording and speed).

## Found, not fixed

- **Delete Face on one wall of a closed pocket fills the whole pocket** (open question 3). I found
  no Autodesk page or forum thread that says what Fusion does with one wall; only that Delete heals
  in the Design workspace, and that people pick all the faces of a pocket. Left as it is. One try
  in Fusion would settle it. The same goes for one wall of a slot and the wall of a blind hole.
- **A countersink's floor pulled up exactly level with the top** (+4 on a 4 mm deep one) keeps a
  step, and the dialog says so. 3.9 and 5 are right.
- **A notch's slanted wall when the face beside it moves past the notch's end**: a step is kept, and
  said. Rare (about 1 in 40 random parts with odd pockets and chamfers).
- **A face beside a curved face that leans** (a round over a chamfered corner, a cone) still goes
  the general way. Wrong healing is caught by the guard of point 6; what is left is a step with
  its note. Turning the top of a box with rounded top edges is one of these.
- **Split Face with a ball or a cone across the seam of a round wall**: OpenCASCADE loses half of
  the cut-out face. Refused with a hint.
- **Split Face, Closest Point, of a circle onto a rod's wall across its seam** is refused.
- **A round wall split across its seam** gets one face more than Fusion would show.
- `run_tests.sh` started twice at once prints `mv: cannot stat ... AppRun-fission180-tests.tmp`
  (both write the same file); the runs themselves were fine.

## Not reproduced

Nothing: all three open questions showed as described.

## Speed

A plate with 100 pockets or holes, one Press Pull: 0.4 to 2.4 s, before 0.5 to 1.4 s. The slowest is
the top pushed down on 100 square pockets (1.2 s before, 2.2 to 2.6 s now).

## Tests run

On the final code, after merging `develop`:

- GUI scenarios, "all passed": bodies_delete, direct_edit_chamfers (new, 160 checks),
  direct_step_box, limits_presspull, limits_notes, modify2_move_face, modify_replace_face,
  modify_split_face, patterns_qa_features, extrude_presspull_presspull, _qa3, _qa4, _qa7,
  presspull_complex_drag, regress_presspull_shell, surface4_move_faces, surface4_replace_face,
  surface4_split_face, surface4_delete_merge, surface4_presspull, surface4_presspull_faces.
- `golden summary: {'pass': 720, 'xfail': 2}` (the two known ones).
- Seven unit test files of the area (direct_edit, presspull_complex, presspull_speed, delete_heal,
  merge_faces, split_face_speed, no_raw_removesplitter): `Ran 14 tests in 125.970s OK`.

One merge of `develop` earlier (small changes since, covered by the runs above):

- All unit tests: `Ran 6969 tests in 2644.128s FAILED (failures=2, skipped=24)`.
  - `test_insert_damaged_freecad` (two damaged .stl files are read): the same two checks fail on
    `develop` without this branch. Not my area, not looked into.
  - `test_presspull_complex_freecad`: two time limits missed while three suites ran at once (2.08 s
    for 2 s, 0.91 s for 0.9 s). Made a little quicker since; passes. Alone, the next step of a
    drag took 0.84 to 0.86 s (`develop`: 0.80), so there is little room under its 0.9 s limit.
- GUI, passed: live_shapes, live_past_limit, fillet_qa, move_speed, modify_remove, surface4_misc,
  patterns_rect, patterns_qa_more, book_modify_split_pattern, book_modifyb_thread_offset.
  modify_replace_face failed on the wording of a new message; the wording was put right.

Not run: `--only headless` (the AI tools) and the scenarios outside the area. Split Face Along
Vector is checked without a window only.

## Change list

- Press Pull on a chamfered or slanted part gives the right solid; before, it could fill in a
  neighbouring chamfer or refuse.
- Press Pull can push a face down past its chamfers.
- Press Pull stops where nothing is left of the face, instead of leaving a step.
- Pushing a pocket's floor into a hollow under it gives the right solid.
- Tilting a face with Move, or putting it onto a slanted plane with Replace Face, gives the right
  solid; the faces around follow.
- Replace Face works onto a hollow round surface.
- Holes and bosses moved up, down or tilted stay open and attached.
- Square pockets and bosses can be moved by their faces.
- Move takes the faces of an imported part.
- Split Face: Along Vector works; loose lines no longer leave stray edges; round walls split
  cleanly.
- Delete Face closes more gaps.
