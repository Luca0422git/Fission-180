# Efficiency sweep, chunk 7 (`instances.py` ... `manufacture_ui.py`: 32 files, 28,605 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/`, `Fission180Tests/` or
`.fission180-cache/`.

## For Luca, in plain words

This chunk is the assembly side of Fission 180 (joints, dragging components, motion studies,
contact, copies of components), three live pictures (Shell, Press Pull, Extrude), Loft, the
MANUFACTURE workspace, cloud places and the old-SciForge-name import. The test design is the
VEX-like robot the speed tests already use (`Fission180Tests/fixtures/vex/vex_robot.py`: 298
parts, 289 of them copies, 5,960 objects, 4 revolute joints). What I found, worst first:

1. **Playing a Motion Study recomputes every copy of every component on every frame.** On the
   robot one frame takes 2.2 to 2.7 seconds instead of 40 ms, although only 3 of the 289 copies
   moved. A Motion Study on any design with copies (screws, nuts, patterned parts) is a slide
   show; on the headset it would freeze the picture for seconds per frame (S07-01).
2. **With contact on, every contact check copies the whole solid of every part** before looking
   at whether two parts are even near each other: about 2.3 s per check on the robot, and a drag
   step can do 14 checks. A quick box test first gives the same answer: 0.15 s (S07-02).
3. **After every recompute of a design with joints, every joint re-measures both faces it is
   attached to**, even when those parts did not change: 89 to 140 ms for the robot's 4 joints,
   on every edit, every dialog preview and every Motion Study frame. Remembering "this side was
   checked on this very solid" makes it about 0 (S07-03).
4. **Shell and Press Pull freeze for seconds when the face is picked** (they build their live
   picture): 7 to 10 s for a Shell of a plate with 80 holes, 3.6 s for a Press Pull of its top
   face. The same picture, point for point, in about a third of the time (S07-04).
5. **The ASSEMBLE menu's commands look at every object of the design to decide whether to be
   greyed**: 90 to 136 ms each time the menu opens, and in VR twice a second while the ASSEMBLE
   group is open on the controller palette. Stopping at the second part found: under 3 ms (S07-05).
6. Smaller ones: every joint-animation / drag / Motion Study frame re-checks all 298 parts
   (7 ms -> 3 ms, S07-06); the Loft dialog builds the same loft 3 to 4 times per change (S07-07);
   the joints watch searches all 5,960 objects for joint origins after every recompute, in every
   design (S07-08); the MANUFACTURE workspace re-reads the whole design 3 times a second while
   nothing happens (S07-09); opening a design reads its whole description (13 MB for the robot)
   into memory once to look for the old name (S07-10); a Tangent loft end on a face measures
   every face and edge of the part (S07-11).

Every fix gives exactly the same result as today (where a fix depends on an argument rather
than on running both versions, the argument is spelled out and marked). Most of the waste is
Python asking FreeCAD the same question many times; the solver itself (FreeCAD's C++) takes
under 1 ms of a 17 ms animation frame on the robot.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 8 to 10 during every run, so
wall-clock times are noisy: min / max or min / median / max of 3 to 15 runs are given), Mesa
llvmpipe, no GPU, FreeCAD 1.1.4 AppImage headless
(`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd -c "exec(open(script).read())"`,
throw-away `HOME`). Headless means no view providers: the GUI adds tessellation and scene work
on top of every recompute measured here (not measured, so every GUI number is a guess). The
robot was built once with the test fixture and saved (`vex_build.py` -> `vex.FCStd`). Scripts
and outputs: `.fission180-cache/quest-native/sweep/s07/` (`b1_scans`, `b2_drive`, `b2b_apply`,
`b3_follow`, `b4_watch`, `b5_contact`, `b5b_boxes`, `b6_engineinfo`, `b7_shell`,
`b7b_shell_prof`, `b7c_shell_fast`, `b7d_shell_memo`, `b8_loft`, `b9_faceguide`,
`b10_instcopy`, `b11_legacy`, `b12_shared`, each `.py` + `.out`). Prototypes that check "same
output" live only in those scripts. **Quest numbers are guesses**: CPython and OpenCASCADE on
the XR2 Gen 2 are expected 2 to 3 times slower per core than this sandbox.

## Findings (ranked by expected saving on the Quest)

| id | what | cost | when | saving (sandbox, VEX robot unless said) |
|-|-|-|-|-|
| S07-01 | Motion Study touches and recomputes every copy of every component each frame | freeze | per frame (Motion Study play / scrub) | 2.2-2.7 s -> ~40 ms per frame (3 of 289 copies moved) |
| S07-02 | contact checks build every part's solid (deep copies) before a box test | freeze | per drag step / animation frame with contact on | ~2.3 s -> ~0.15 s per check, up to 14 checks per drag step |
| S07-03 | joints watch re-verifies every joint side after every recompute | CPU / freeze | per recompute of a design with joints | 89-140 ms -> <1 ms (4 joints); grows with joints |
| S07-04 | Shell / Press Pull live picture: C++ round trips and repeated maths per point | freeze | per operation (right after the pick) | 7.1-10.1 s -> 3.2-3.4 s (Shell, 80-hole plate), same points |
| S07-05 | ASSEMBLE commands' IsActive scan the whole design | freeze | per menu open; 2 Hz in VR while the ASSEMBLE group is fanned | 90-136 ms -> <3 ms per pass |
| S07-06 | apply_placements calls is_part on all 298 parts each frame | CPU | per frame (joint animation, drag step, Motion Study) | 6.3-8.4 ms -> 3.0-3.7 ms per call |
| S07-07 | Loft dialog builds the same loft 3-4 times per change | freeze | per dialog change | 2-3 lofts of 11-100 ms each per change |
| S07-08 | joint_origins scans all objects (getattr on each) after every recompute | CPU | per recompute, every design | 4.7-9.7 ms -> 0.7-2.3 ms |
| S07-09 | MANUFACTURE 300 ms tick reads every object before its "nothing changed" key | battery / CPU | idle in MANUFACTURE | ~5 ms every 300 ms -> ~0 |
| S07-10 | old-name check reads Document.xml whole into memory | RAM | per design open | 28.6 MB -> 5.0 MB peak |
| S07-11 | Loft Tangent / Curvature end on a face measures every face and edge | freeze | per loft build (x3-4 per change, S07-07) | 27-186 ms -> 0.6-7 ms per build (86-506 faces) |

### S07-01 A Motion Study recomputes every copy in the design on every frame (freeze; per frame)

- When: every Motion Study tick (`PLAY_MS = 40`, `joints_motion_ui.py:29`, `_tick` `:966-984`),
  every move of its Playhead slider (`_scrub`, `:941-945`), every Set Point (`_set_point`, `:902-919`) and once
  when the dialog closes (`before_close`, `:1007-1012`): each calls `_pose`
  (`:936-939`) -> `_copies_follow` (`:1024-1031`) -> `instances.follow(doc)`.
- Evidence: `instances.py:150-163` `follow` takes every instance part
  (`components.of_type(doc, "App::Part")`), calls `feature.touch()` on **every** copy feature
  (`copy_features`, `:138-147`) and then `doc.recompute()`, whatever moved. Each touched copy
  runs `InstanceCopy.execute` (`:306-335`), which deep-copies its source's solid
  (`bodies.global_shape(source)` -> `bodies.baked`, `bodies.py:332-365`; one copy of the robot's
  1,970-face rail takes 167-264 ms, `b10_instcopy.out`), and its copy body recomputes after it.
  In the GUI each recomputed copy body is also tessellated again and its scene rebuilt (not
  measured). The recompute then also fires the joints watch (S07-03) once per frame.
- Cost (measured, `b3_follow.out`): `follow(doc)` after a drive step: 2,664 / 2,421 / 2,494 /
  2,406 / 2,212 ms per call (289 copy features). After one more drive only **3** copy features
  had a different source or root placement. Quest: 5 to 8 s per frame (guess).
- Fix (same result): a copy whose inputs are unchanged recomputes to the same solid, so only
  touch the ones whose inputs changed. In `follow`, compute per copy feature a key of what
  `InstanceCopy.execute` reads: `Source.Shape` identity (`hashCode()` of the source's shape),
  `Source.getGlobalPlacement()`, `Root.getGlobalPlacement()`, and for a pattern's copy its
  `Moves[Index]`, the mirror plane and the copy body's `getGlobalPlacement()` (`:313-328`);
  touch the copies whose key differs from the one stored after the previous `follow` (and the
  ones with no stored key: the first call per document touches all, exactly as now); store
  the keys after the recompute. Keep the store per document and drop it on
  `slotDeletedDocument` / when the Motion Study dialog closes (bounded: one small tuple per
  copy).
- Saving: reading the keys of 289 copies took 12.8 ms (`b3_follow.out`), plus recomputing the
  copies that really moved (3 here; ~8 ms each judging from 2.4 s / 289, guess): about 40 ms
  instead of 2.2-2.7 s per frame on the robot. Designs without copies: no change.
- Risk: low; a copy is touched whenever anything its execute reads has changed. The wave-7
  replay case this code was written for (the Robotic Hand's copied fingers following their
  original) still has its keys change, so its copies are still touched.
- Test: `Fission180Tests/gui/scenarios/replay_16_robotic_hand.py` (copies follow during and
  after the study), `book_joints_study.py`, `joints2_motion.py`; a headless check on
  `vex.FCStd`: after `study_pose` + `follow`, every copy feature's `Shape` equals (isSame /
  same vertexes) what touching all of them gives, and the count of touched copies is 3.
- **Verification (2026-12-14): CONFIRMED, fix safe.** Code path checked (`joints_motion_ui.py:936-939`,
  `:1024-1031`; `instances.py:150-163` touches every copy; `:306-335`). Re-measured headless on
  `vex.FCStd` (`.fission180-cache/quest-native/sweep/s07/verify/v3_follow_selective.out`): touching
  only the copies whose key (source name + `Shape.hashCode()` + global placement, root global
  placement, pattern move / copy body) changed after a drive: 3 copies, 28 / 31 ms, 3
  `InstanceCopy.execute` calls; touch-all right after: 1,642 / 1,665 ms, 289 calls; all 289 copy
  shapes equal (volume, local and global box). Note: `b3_follow.out`'s "execute called 0 times" is a
  bench artifact (FreeCAD caches the proxy's `execute` at load, so the class patch never ran); a
  profile shows 289 executes per touch-all. Edge reasoning: a copy whose source body recomputes is
  recomputed by FreeCAD itself (its `Source` link), so a reused `hashCode` cannot leave it stale;
  more robust still is to record the key inside `InstanceCopy.execute` (the inputs it really used)
  instead of after `follow`'s recompute. Keep "drop on dialog close".

### S07-02 Contact checks copy every part's whole solid before the box test (freeze; per drag step / animation frame with contact on)

- When: with Enable Contact Sets or Enable All Contact on (`set_contact_mode`): every Component
  Drag step (`joints_drag.py:373-390`: `put(1.0)` then `joints.blocked`; when it hits,
  `motion_core.last_free(blocked, steps=12)` runs 13 more `blocked` calls), every drive with
  contact (`joints.drive_until_contact`, `joints.py:3101-3136`: `free_pairs` over all pairs on
  every call, then `blocked` once or up to 15 times through `last_free`), which the joint
  animation calls on every 40 ms frame (`joints_ui.py:729-731`) and Drive Joints on every change
  (`joints_ui.py:2680`); `free_pairs` once at drag start (`joints_drag.py:236`).
- Evidence: `joints.py:3645-3666` `overlapping(a, b)` first builds `part_shape(a)` and
  `part_shape(b)` (`:3579-3608`): a compound of `bodies.global_shape(obj)` of every body of the
  part, i.e. a deep copy of each body's solid (`bodies.py:332-365`), and only then compares the
  two boxes. `blocked` / `free_pairs` (`:3669-3681`) call it per pair, so a part in many pairs
  is copied once per pair. With All Contact, `contact_pairs` (`:3545-3571`) pairs every moving
  part with every other part (297 pairs for one shaft on the robot).
- Cost (measured): 40 pairs whose boxes do not meet: 745-984 ms per `blocked` call, 80
  `part_shape` builds (`b5_contact.out`). Building the 297 still parts' shapes once: 1.83 s
  (`b5b_boxes.out`); the mover's own shape is rebuilt once per pair on top (1.1-2.9 ms x 297).
  So about 2.3 s per `blocked` call on the robot, up to 14 per drag step (guess from those
  two numbers; the full 297-pair run did not finish in 10 minutes because 3 pairs touch and run
  `distToShape` + `common`, which stays).
- Fix (same answers): before building any shape, test a box that is sure to contain the exact
  one: for each object `part_shape` would take (same filters, `:3584-3604`), its own
  `obj.Shape.BoundBox` moved to design coordinates by its parent's `getGlobalPlacement()` (the
  box of the 8 moved corners); for a root part its `Shape.BoundBox`. If these outer boxes do not
  meet within `tol`, return False; otherwise run today's exact test. Why it is the same: a
  FreeCAD bound box contains its shape's geometry (enlarged by tolerance / mesh deflection), so
  the outer box contains the true solid; if two solids overlap or come within `tol`, their outer
  boxes meet and the exact test runs as today; if the outer boxes are more than `tol` apart, the
  exact path ends in "False" too (box test or `distToShape > tol`). An invalid outer box means
  "run the exact test". In addition, cache the outer boxes and `part_shape` results per
  `blocked` / `free_pairs` call (no part moves during one call).
- Saving (measured, `b5b_boxes.out`): outer boxes of all 298 parts 0.145 s; every outer box
  contained the exact one (0 of 298 failed), and the same 3 pairs met with outer and exact
  boxes. About 2.3 s -> 0.15 s (+ the 3 exact tests, unchanged) per check; with per-body box
  caching across one drag (the bodies' own boxes do not change while only placements move) it
  drops further (not measured).
- Risk: low with the containment argument above; the outer box is never used for a "True".
- Test: `Fission180Tests/gui/scenarios/joints2_drag.py`, `drag_rest.py`,
  `joints2_slider.py` (contact cases), `book_joints_motion.py`; a headless check that
  `blocked` / `free_pairs` give the same pair on the robot with All Contact for a set of
  drive values, before / after.
- **Verification (2026-12-14): CONFIRMED, fix safe.** `overlapping` builds both `part_shape`s
  (deep copies through `bodies.global_shape` -> `baked`, `bodies.py:332-365`) before the box test
  (`joints.py:3645-3666`); `drive_until_contact` runs `free_pairs` over all pairs on every call
  (`joints.py:3101-3107`) and the animator calls it every tick with contact on
  (`joints_ui.py:729-731`); the drag does 1 + 13 `blocked` (`joints_drag.py:373-390`,
  `motion_core.py:261-274`). Containment argument holds: the exact path can only answer True when
  `distToShape <= tol` / common volume > 0, which needs the true solids within `tol`, and the outer
  box (body box moved by its parent's global placement, 8 corners) contains the true solid (OCCT
  enlarges triangulation boxes by deflection + tolerance). Measurements not re-run (taken from
  `b5_contact.out`, `b5b_boxes.out`).

### S07-03 After every recompute every joint re-measures both of its faces (CPU / freeze; per recompute of a design with joints)

- When: `joints_ui.Watch` is installed at start-up for every document (`joints_ui.py:3131-3134`,
  `:3370`); `slotRecomputedDocument` (`:3030-3031`) schedules `_run` (`:3046-3100`) after every
  recompute, including every dialog preview (the watch runs "also while a dialog is open",
  `:3080-3086`) and every Motion Study frame (S07-01's recompute). It calls
  `joints.repair_references(doc)` (`joints.py:1337-1360`) whenever the design has the hidden
  assembly and nothing is being dragged.
- Evidence: `repair_side` (`joints.py:1231-1334`) checks every element of both sides of every
  joint against its stored signature with `_fits` (`:1013-1048`): `element_signature` ->
  `_face_point` (`:953-969`: `CenterOfMass`, `Surface.parameter`, `valueAt` and up to 25
  `isInside`) plus a `distToShape` per face, then `_remember_snap` (`:904-925`). Nothing
  remembers that the same side was already checked on the very same solid.
- Cost (measured, `b4_watch.out`): `repair_references` 89.0-139.6 ms for 4 joints (8 sides)
  that need nothing; profile: `isInside` 60 calls 243 ms, `distToShape` 40 calls 202 ms per 5
  runs. Per side it is ~11-17 ms on the robot's rail flange (a face with many holes). A design
  with 50 joints on similar faces: ~1-2 s per recompute (guess, scaled). Quest: x2-3.
- Fix (same result): `repair_side` is a pure function of (the side's snap record text, the
  reference's sub names, the owner object, and the owner's shape). Keep a small dict
  `(joint.Name, index) -> (record text, subs, owner name, shape)` of the last call that changed
  nothing; at the start of `repair_side`, after `geometry(obj)` (`:1248`), return False when the
  record text and subs are the same and `shape.isSame(kept)` (same B-rep and placement: a body
  that was not recomputed keeps its shape) and orientation is the same. Store the entry after a
  call that returned False with `changed` False (or after writing the new record). Drop entries
  on `slotDeletedDocument` / `forget_marker(doc)`. The kept shape is the one the body holds
  anyway until it is recomputed, so no extra memory beyond one reference per side.
- Saving: 89-140 ms -> under 1 ms per recompute on the robot (the remaining cost is one
  `tip.Shape` read and one `isSame` per side, a few microseconds each). Also removes the same
  cost from every Motion Study frame (S07-01) and every dialog preview in an assembly.
- Risk: low; any change of the shape (a body recomputed, a fillet added) or of the record makes
  the key differ and the full check runs as now.
- Test: `book_joints_survive.py`, `drag_release_lost.py`, `joints_delete.py`,
  `replay_10_fire_piston.py` (references found again after edits), plus a headless check that
  calling `repair_references` twice returns the same and that an edited body (fillet) is
  still repaired the same way.
- **Verification (2026-12-14): CONFIRMED, fix safe.** `Watch.slotRecomputedDocument` ->
  `_later` (one `singleShot(0)` per document) -> `_run` -> `repair_references` whenever the design
  has an assembly and nothing is dragged (`joints_ui.py:3030-3100`). `repair_side`
  (`joints.py:1231-1334`) reads only the snap record, the reference subs, the owner (from
  `ref[0]` + path) and `geometry(obj)` (`:348-362`: the Tip's stored shape, so reading it twice
  gives `isSame` shapes until the body recomputes); `_fits`, `find_element`, `likeness`,
  `_remember_snap` / `_snap_of_record` are functions of shape and record. Holding the shape in the
  memo (not only its `hashCode`) is what makes the key safe against a reused address. Small RAM
  note: an entry for a skipped joint (the open dialog's) or a rolled-back one pins its old B-rep
  until it is checked again; drop entries of joints not visited in a run.

### S07-04 Shell / Press Pull live picture: seconds of freeze right after the pick (freeze; per operation)

- When: `LivePanel.live_soon` (`live_shapes.py:925-933`) builds the picture right after the
  picks (`singleShot(0)` -> `_live_prepare` -> `Live.prepare` -> `make()`), so the window (and
  the headset) stops for the whole build before the first drag. Shell builds `ShellPicture`
  over every face of the part but the opened ones (`:394-475`); Press Pull / Offset Face builds
  `OffsetPicture` over the picked faces (`:281-392`).
- Evidence: per tessellation point, `Faces.on` (`:251-271`) tests every edge box of the face
  with `BoundBox.isInside(App.Vector)` (a C++ call each), `_move_of` (`:421-427`, `:306-311`)
  asks `Faces.normal` -> `flat_normal` -> `key()` (`:176-177`: `hashCode()` and
  `str(Orientation)` per call) and `_is_opened` / `_is_moved` (`isSame` per opened face), and
  solves the same small system in pure Python (`live_core.offset_move`) for points with the same
  rows. The edge dedupe `any(edge.isSame(e) for e in done)` (`:320-321`, `:440-441`) is
  quadratic in the number of edges.
- Cost (measured, plate with holes, `b7_shell.out`): Shell 2.27 s (20 holes, 26 faces), 13.2 s
  (80 holes), 24.2 s (200 holes); the dedupe alone 0.02 / 0.52 / 2.05 s (3,934 / 46,504 /
  272,044 `isSame`). Profile at 80 holes (`b7b_shell_prof.out`): 1.82 million
  `BoundBox.isInside`, 166k `_is_opened` generators, 82k `key()` calls. Press Pull of the 80-hole
  plate's top face (84 edges): 3.58 s (profiled run).
- Fix (same output, prototyped in `b7c_shell_fast.py` / `b7d_shell_memo.py`):
  (a) `Faces.boundary` keeps each box as a tuple `(xmin, ymin, zmin, xmax, ymax, zmax)` and
  `on()` tests `p` against it in Python (inclusive bounds, like `isInside`); (b) `Faces.key`
  memoised per face object for the build (`id` plus a reference, so a reused id cannot match);
  (c) `_is_opened` / `_is_moved` check `face.hashCode()` against a set of the opened / moved
  faces' hashCodes before `isSame` (equal `isSame` implies equal hashCode); (d) the `done`
  dedupe as a dict `hashCode -> [edges]`, `isSame` only within a bucket; (e) `offset_move`
  memoised per build on `(tuple of rows, parallel)` (a pure function of its inputs; 2,306
  distinct inputs for 40,356 points).
- Saving (measured, 80-hole plate, two runs each): 10.1 / 7.1 s -> 3.4 / 3.2 s, with identical
  `points`, `pa`, `pg`, `triangles`, `line_points` and `lines` (`b7d_shell_memo.out`); (a)-(c)
  alone: 8.9 / 6.6 s -> 4.5 / 4.2 s (`b7c_shell_fast.out`). (d) adds 0.5 s (80 holes) to 2 s
  (200 holes) more. The rest is FreeCAD's `tessellate` and the first `offset_move` per row.
- Risk: low (the prototypes compare the whole picture). The memo lives in the `Faces` /
  picture object and is dropped with it.
- Test: `Fission180Tests/unit/test_live_shapes_freecad.py`, `test_live_core.py`, scenarios
  `live_shapes.py`, `modify2_shell.py`, `regress_presspull_shell.py`,
  `extrude_presspull_presspull.py`; add a check that the picture arrays are equal before / after
  on a holed plate.
- **Verification (2026-12-14): CONFIRMED, fix safe.** Per-point `on()` / `_move_of` / edge dedupe
  as described (`live_shapes.py:251-271`, `:306-321`, `:418-441`); built from `live_soon`'s
  `singleShot(0)` (`:925-933`). Checked the equivalence arguments: `BoundBox.isInside(Vector)` is
  inclusive (`src/Base/BoundBox.h:446-458`, via `BoundBoxPyImp.cpp:489-506`); `hashCode()` is
  `ShapeMapHasher` (TShape + Location, `src/Mod/Part/App/ShapeMapHasher.h:41-47`,
  `TopoShapePyImp.cpp:1679`), so `isSame` implies equal `hashCode` and (c) / (d) only prefilter;
  `offset_move` (`live_core.py:109-134`) is pure and returns tuples. Degenerate edges (sphere
  poles, cone apex) have valid boxes (`verify/v1_degenerate_boxes.out`), so the tuple test never
  hides an `isInside` exception that today would abort the picture. Timings not re-run
  (`b7*.out`).

### S07-05 The ASSEMBLE commands look at every object to decide whether to be greyed (freeze; per menu open, 2 Hz in VR)

- When: the ribbon's ASSEMBLE drop-down asks every entry's `IsActive` when it opens
  (`ribbon_ui.py:318-328`, `aboutToShow`). In VR the controller palette asks the tools shown
  every `REFRESH_S = 0.5` s while it is open (`vr_menus.py:69`, `:511-521`, `_refresh_states`
  `:556-565`, `_Command.refresh` `:284-293` -> `ribbon_ui.is_active`), including every item of a
  fanned-out group: with the ASSEMBLE group fanned, all of the commands below twice a second.
  (These commands have no FreeCAD QAction, so FreeCAD's own `testActive` does not call them:
  `docs/fission180/quest-native/efficiency/startup.md:262-265`.)
- Evidence: `joints_ui.py:3167-3168` (Joint, and As-built Joint / Rigid Group through their
  base class, `:3179`, `:3213`) `len(joints.parts(doc)) >= 2`; `:3204-3205` (Joint Origin)
  `bool(joints.parts(doc))`; `joints_motion_ui.py:1085-1087` (New Contact Set) the same.
  `joints.parts` (`joints.py:208-209`) runs `is_part` on every object of the design
  (`:182-205`: `getParentGeoFeatureGroup`, type tests, `getattr`, and `Shape.Solids` for root
  solids). Also `joints_motion_ui.py:1068-1070` / `:1129-1131` build the whole sorted joint list
  to count it; `joints_ui.py:3266-3268` (Capture / Revert) parse JSON (cheap on the robot).
- Cost (measured, `b1_scans.out`): `joints.parts(doc)` 19.0-25.8 ms (5,975 objects, 298
  parts); the 10 ASSEMBLE `IsActive` in one pass 90.0-135.6 ms. In VR: 90-136 ms of frozen
  headset every 0.5 s while the group is fanned (Quest: 200-400 ms, guess).
- Fix (same answers): a helper `joints.count_parts(doc, at_least)` that walks `doc.Objects` with
  `is_part` and stops when it has found `at_least` parts; `IsActive` uses
  `count_parts(doc, 2)` / `count_parts(doc, 1)`; `_moving_joints`' callers use `any(...)` /
  stop at the second. `run()` keeps the full list where it needs it.
- Saving (measured): early exit 0.21-0.45 ms instead of 19.0-25.8 ms per scan; the pass's part
  scans together 0.24-3.48 ms. Worst case (a design whose first parts come late in its object
  list, e.g. one body with thousands of features) is today's cost, never more.
- Risk: none (same boolean).
- Test: `Fission180Tests/gui/scenarios/vr_menus.py`, `book_shell_ribbon.py`, `joints_basic.py`
  (greyed / enabled states), plus a unit-style headless check of the `IsActive` values on an
  empty design, a one-part and a two-part design.
- **Verification (2026-12-14): CONFIRMED, fix safe.** `IsActive` at `joints_ui.py:3167-3168`,
  `:3204-3205`, `joints_motion_ui.py:1085-1087` call `len(joints.parts(doc))` / `bool(...)`
  (`joints.py:208-209` runs `is_part` on every object). The VR palette re-asks its tools and the
  fanned group every `REFRESH_S = 0.5` s (`vr_menus.py:69`, `:511-521`, `:556-565`, `:284-293` ->
  `ribbon_ui.is_active`, `ribbon_ui.py:122-127` -> `cmd.isActive()`). Same booleans with an
  early exit. Quest stall size is a guess, as the report says.

### S07-06 Every animation / drag / Motion Study frame re-checks all parts (CPU; per frame)

- When: `joints.apply_placements(doc, stored)` (`joints.py:3801-3813`) runs on every joint
  animation frame (`joints_ui.py:700-712`, 40 ms), every Component Drag `put` (`_restore`,
  `joints_drag.py:269-270`: 1 to 14 per mouse move with contact), every Limits drag step,
  every Motion Study frame (`joints_motion_ui.py:937`) and every `drive_until_contact` `put`
  (`joints.py:3115-3122`, `:3124`).
- Evidence: for each of the stored parts it calls `is_part(obj)` first (`:3807`), which for a
  component does two function-level imports (`joints.py:192-194` `from . import components`,
  `components.py:1107-1117` `from . import instances`; PySide6's import hook makes each a few
  microseconds) and builds `PropertiesList` (`instances.py:169-174`), and only then checks
  `same_place`. In a frame only the moving side's parts differ.
- Cost (measured): `apply_placements` with nothing to move: min 6.3, median 7.2, max 8.4 ms
  (298 parts, `b2b_apply.out`); a whole animation tick (apply + drive) min 13.0, median 16.9,
  max 27.2 ms, of which FreeCAD's `asm.solve()` is 0.6-1.2 ms (`b2_drive.out`; per tick: 298
  `is_part`, 16 `_python_objects`, 5 `active_links`). Quest: ~15-25 ms per frame for this call
  alone (guess), at 25 frames a second.
- Fix (same result): in the loop, read `obj.Placement` and `same_place` first and call
  `is_part(obj)` only for a part that has to move (both are side-effect free; the stored
  placement is written only when both say so, as now). Also hoist the `components` import in
  `is_part` to module level (it is a lazy import to avoid a cycle; a module-level
  `from . import components` inside a try, or a cached module reference, does the same).
- Saving (measured): min 3.0, median 3.3, max 3.7 ms instead of 6.3 / 7.2 / 8.4 ms, and the
  parts end where the current code puts them (`b2b_apply.out`: same placements after a drive,
  both versions). ~4 ms per frame on the robot, more on designs with more parts.
- Risk: none.
- Test: `joints_drive.py`, `joints2_drag.py`, `book_joints_study.py`, `drag_rest.py`.
- **Verification (2026-12-14): CONFIRMED, fix safe with one guard.** `apply_placements`
  (`joints.py:3801-3813`) runs `is_part` before `same_place`; callers per frame / step checked
  (`joints_ui.py:712`, `joints_drag.py:270`, `joints_motion_ui.py:937`, `joints.py:3116`). The
  reorder writes exactly the same placements (`b2b_apply.out`). Edge the report missed: `is_part`
  swallows every exception (`:183-205`), so today a stored name that now names an object without
  a `Placement` (a captured Position replayed after deletes, `joints_ui.py:3328`,
  `joints.py:3947`) is skipped silently; reading `obj.Placement` first would raise out of
  `apply_placements`. Read it with `getattr(obj, "Placement", None)` (skip on None) or inside a
  `try`. The module-level import must stay cycle-safe (a cached module reference).

### S07-07 The Loft dialog builds the same loft 3 to 4 times per change (freeze; per dialog change)

- When: every change in the Loft dialog (`loft_ui.py:936-941` `_changed`, then the scheduled
  `_recompute` `:943-953`).
- Evidence: `_auto_operation` -> `loft.auto_operation` -> `tool_shape` (`loft_ui.py:911-934`,
  `loft.py:580-592`, when the person has not picked an operation and there is a solid);
  `_apply` -> `_test_bodies` -> `bodies_row.update(lambda: loft.tool_shape(...))`
  (`loft_ui.py:448-453`, `bodies_row_ui.py:109-116`) for Join / Cut / Intersect;
  `loft.build` -> `tool_shape` "fails early" (`loft.py:910`); then `preview.recompute` ->
  `LoftFeature.execute` -> `tool_shape` again (`loft.py:694`) when the feature is Fission 180's
  own (rails, centerline, end conditions, merge, faces); `_misses` -> `tool_shape` for Cut /
  Intersect (`loft_ui.py:1007`). All with the same profiles, guides and options.
- Cost (measured, `b8_loft.out`, 3 sketches): one `tool_shape` 10.7-70.4 ms plain, 70.5-100.4
  ms with Direction ends; rails add 8 stations per gap (heavier, not measured). 2 to 3
  redundant builds per change: ~20-300 ms per change on the sandbox.
- Fix (same result): a one-entry memo in `loft.tool_shape`: key = for each profile / rail /
  centerline ref `(obj.Name, sub, obj.Shape.hashCode(), tuple(obj.getGlobalPlacement().toMatrix().A))`
  plus the option values `tool_shape` reads (`closed`, `guide`, `merge`, the six end keys);
  return the kept solid when the key matches. Callers already treat the tool as read-only
  (`execute` copies before `transformShape`, `loft.py:696-700`; the others use `common`,
  `cut`, `fuse`, `distToShape`). Errors are not cached. Keep only the last entry (one solid).
- Saving: 2-3 loft builds per change (20-300 ms here; x2-3 on the Quest, guess).
- Risk: low; the key includes every input `tool_shape` reads (it reads `curves.refind`'s
  renamed subs through `ordered_profiles`, which then differ). A test should change a sketch
  between two previews and see the new loft.
- Test: `book_extrude_loft.py`, `gaps_loft_ends.py`, plus a headless check that
  `tool_shape` gives the same solid (volume, faces) with and without the memo after editing a
  profile sketch.
- **Verification (2026-12-14): CONFIRMED (cost), fix NOT safe as written.** Calls checked:
  `_changed` -> `_auto_operation` -> `loft.auto_operation` -> `tool_shape` (`loft_ui.py:911-941`,
  `loft.py:580-592`), `_apply` -> `_test_bodies` (`loft_ui.py:448-453`,
  `bodies_row_ui.py:109-116` calls `tool_fn()` every time), `loft.build` (`loft.py:910`),
  `LoftFeature.execute` (`loft.py:694`), `_misses` (`loft_ui.py:1007`): 2 to 5 builds per change.
  Option keys read are exactly `closed`, `guide`, `merge` and start/end `_condition`, `_weight`,
  `_angle` (`loft.py:89-106`, `loft_ends.py:61-86`, `:766-774`). The defect: `hashCode()` is an
  address-based hash (`ShapeMapHasher` = `std::hash<TopoDS_Shape>`: TShape pointer + Location,
  truncated to `int`, `TopoShapePyImp.cpp:1679`), and the proposed memo keeps only the result, not
  the input shapes. A profile sketch recomputed twice with no `tool_shape` call in between (the
  loft rolled back on the timeline while the sketch is edited, then rolled forward; a FreeCAD
  `Part::Loft` edited outside the dialog) frees its first shape, and the allocator may give the
  third shape the same address (possible, not observed here); a shape with an identity placement
  hashes as its TShape pointer alone (OCCT 7.8.1 `TopLoc_Location.lxx:77-83` returns 0 for an
  empty location, `TopoDS_Shape.hxx:314-321`), so the key matches and the old loft comes back. Required amendment: keep the input
  `TopoShape`s (the ones read for the key) in the memo entry, which pins their TShapes so an equal
  hash means the same shape (or compare `isSame` against them). Drop the entry when the dialog
  closes (it pins one loft solid plus its inputs).

### S07-08 The joints watch searches every object for joint origins after every recompute (CPU; per recompute, every design)

- When: `joints_ui.Watch._run` after every recompute of every design (`joints_ui.py:3046-3075`):
  `joints.assembly(doc) is None and not joints.joint_origins(doc)` for designs without joints,
  `for origin in joints.joint_origins(doc)` for designs with them (one scan either way).
- Evidence: `joints.py:4148-4149` `joint_origins` = `doc.Objects` filtered by
  `getattr(o, "Fission180Type", "")` (`:4141-4145`): a property lookup that fails on almost every
  object. Joint origins are only ever made as `PartDesign::CoordinateSystem` or
  `App::LocalCoordinateSystem` (`create_joint_origin`, `joints.py:4152-4179`).
- Cost (measured): 5.2-9.7 ms (`b1_scans.out`), 4.7-7.4 ms (`b4_watch.out`) per call on 5,975
  objects.
- Fix (same list): `doc.findObjects("PartDesign::CoordinateSystem") +
  doc.findObjects("App::LocalCoordinateSystem")`, skipping `TypeId == "App::Origin"` before the
  `getattr`, de-duplicated by name, sorted by `ID` as now.
- Saving (measured): 0.73-2.29 ms per call (597 candidates, mostly bodies' origins).
- Risk: low; an object marked "JointOrigin" of another type would be missed. None is made
  anywhere (`grep -rn '"JointOrigin"' fission180` lists only the type name and labels).
- Test: `joints2_modes.py`, `joints_asbuilt_group.py` (joint origins), plus a headless check
  that both versions list the same objects on a design with joint origins in a body and in a
  component.
- **Verification (2026-12-14): CONFIRMED, fix safe.** One `joint_origins` scan per watch run either
  way (`joints_ui.py:3054`, `:3072`; the `b4_watch` "x2 per run" is the bench calling it twice).
  `bodies.mark(obj, "JointOrigin")` appears only in `create_joint_origin` (`joints.py:4165`;
  grep of `src/Mod/Fission180` for `JointOrigin`), on `PartDesign::CoordinateSystem` or
  `App::LocalCoordinateSystem` only. `findObjects` matches derived types
  (`src/App/Document.cpp:3694-3727`, `isDerivedFrom`), `App::Origin` derives from
  `App::LocalCoordinateSystem` (`src/App/Origin.h:35`, hence the skip) and
  `PartDesign::CoordinateSystem` from `Part::Datum` (`src/Mod/PartDesign/App/DatumCS.h:33`, hence
  the second call). No fixture holds a joint origin of another type.

### S07-09 MANUFACTURE re-reads the whole design 3 times a second while nothing happens (battery; idle)

- When: while the MANUFACTURE workspace is on, a 300 ms timer (`manufacture_ui.py:403-410`)
  calls `_tick` (`:418-438`) -> `refresh_view()` (`:317-361`).
- Evidence: `refresh_view` computes `active_setup(doc)` (`:79-93` -> `manufacture.setups(doc)`,
  `manufacture.py:189-192`: `getattr(o, "Fission180Type")` on every object, sorted) and
  `shown_ops(doc)` before it compares its key (`:325-339`), whose change detector is
  `doc_epoch.value()` (moved by every document signal, `doc_epoch.py:1-34`).
- Cost: the same `getattr` pass measured 4.3-5.2 ms on the robot (`b1_scans.out`), i.e. ~15 ms
  of CPU per second and 3.3 wake-ups per second for as long as the workspace is open; small on
  small CAM designs.
- Fix (same result): compare a cheap pre-key first: `(doc.Name, STATE["active"].get(doc.Name),
  tuple(STATE["shown"].get(doc.Name, ())), doc_epoch.value(), id(own),
  manufacture_view.STATE["view"] is not None)`; when it equals the last one and not `force`,
  return before `active_setup` / `shown_ops`. Every input of the full key is either in the
  pre-key or comes from the document, which cannot change without moving `doc_epoch`.
- Saving: ~5 ms per tick on a 6,000-object design -> a few microseconds.
- Risk: low (relies on `doc_epoch`, which the timeline and browser already trust).
- Test: `book_cam_setup.py`, `book_cam_operations.py`, `ai_workspace_manufacture.py`.
- **Verification (2026-12-14): CONFIRMED, fix safe with one guard; saving smaller than worded.**
  `_tick` -> `refresh_view` computes `active_setup` (`manufacture.setups`, a full `doc.Objects`
  pass, `manufacture.py:189-192`) and `shown_ops` before the key (`manufacture_ui.py:317-339`).
  Guard: `doc_epoch.value()` only moves once `doc_epoch.install()` ran (the browser and timeline
  start it: `browser_ui.py:1403`, `timeline_ui.py:745`); with it not installed (a VR-only shell
  that never starts them?) the pre-key would never change and a deleted setup would stay drawn,
  where today's key still sees the setup name change. Skip early only when
  `doc_epoch.installed()`, as `manufacture.py:499` / `:1206` already do. Saving: the timer still
  wakes 3.3 times a second (only the work per tick shrinks), and ~5 ms per tick is for a
  6,000-object design; a typical CAM design of a few hundred objects saves well under 1 ms per
  tick (scaled from the measured getattr pass, guess).

### S07-10 Opening a design reads its whole Document.xml into memory to look for one word (RAM; per design open)

- When: every design opened (`legacy.py:273-288` `_Observer.slotActivateDocument` ->
  `finish_openings`, `:294-310` -> `saved_by_sciforge(doc.FileName)`).
- Evidence: `legacy.py:257-268` `archive.read(member)` for `Document.xml` and
  `GuiDocument.xml`, then `b"SciForge" in data`.
- Cost (measured, `b11_legacy.out`): the robot's `Document.xml` is 13.0 MB uncompressed;
  41-74 ms and a 28.6 MB Python allocation peak at the moment the design has just been loaded.
- Fix (same answer): read each member with `archive.open(member)` in 1 MB blocks and search
  each block plus the last `len(word) - 1` bytes of the previous one (so a word split across
  blocks is found); stop at the first hit.
- Saving (measured): same answer, 42-53 ms, 5.0 MB peak (-23.6 MB transient RAM per open of a
  design this size; bigger designs, more).
- Risk: none.
- Test: `Fission180Tests/unit/test_legacy.py`, `test_legacy_freecad.py` (designs saved by
  SciForge are still renamed), plus a unit test with the word across a block boundary.
- **Verification (2026-12-14): CONFIRMED, fix safe.** `saved_by_sciforge` reads each member whole
  (`legacy.py:257-268`), once per opened design (`_Observer.slotActivateDocument` ->
  `finish_openings`, `:273-310`). Streaming keeps the same answer; the only difference is a
  damaged member whose CRC error zipfile raises at the end: today False, streamed True if the word
  comes before the damage (FreeCAD could not open such a file anyway). Transient RAM only (freed
  right after the check).

### S07-11 A Tangent / Curvature loft end on a face measures every face and edge of the part (freeze; per loft build)

- When: building a loft whose first or last profile is a face of a part with a Tangent or
  Curvature end (`loft_ends._FaceGuide`, `loft_ends.py:854-883`); in the dialog 3 to 4 times per
  change (S07-07).
- Evidence: `others = [f for f in shape.Faces if not _same_face(f, picked)]` (`:877`) computes
  `Area` and `CenterOfMass` of every face (`_same_face`, `:961-962`); then for each edge of the
  picked face `next(f for f in others if _shares(f, edge))` (`:879-882`), where `_shares`
  (`:965-975`) asks `e.Length` of every edge it passes.
- Cost (measured, `b9_faceguide.out`, the end face of a holed plate): 27 ms (86 faces), 71 ms
  (206 faces), 186 ms (506 faces) per build.
- Fix: look up the faces on the other side of each picked edge with
  `shape.ancestorsOfType(edge, Part.Face)` (topological neighbours), keep those that are not the
  picked face, in `shape.Faces` order; fall back to today's scan when that finds none. Same
  faces in every measured case (0.6 / 2.5 / 7.1 ms). Marked as an argument, not proven for every
  shape: `_shares` also accepts a non-identical edge with the same length and centre, which in a
  valid solid can only be the same edge; a non-manifold or unsewn part could differ, hence the
  fallback only covers "none found" and the test below must include an imported, unsewn part.
- Saving: 26-180 ms per build (x3-4 per dialog change).
- Risk: low to medium (see above); keep the old path as the fallback.
- Test: `gaps_loft_ends.py`, `test_loft_ends_core.py`, plus a check on a STEP-imported part.
- **Verification (2026-12-14): cost CONFIRMED, fix REFUTED as written (saves nothing in the real
  path).** In production `picked = section.face` comes from `extrude.local_faces` /
  `_to_global` (`loft.py:167`, `extrude.py:366-385`) while `shape = curves.to_global(obj.Shape,
  obj)` is always a `.copy()` (`curves.py:52-58`): a deep copy with new TShapes, so no edge of the
  picked face is in `shape` (that is why `_same_face` / `_shares` compare area, length and centre).
  `shape.ancestorsOfType(edge, Part.Face)` then raises `OCCError` (`NCollection_IndexedDataMap::
  FindFromKey`) for every edge: measured with a real `loft.Section` on an 80-hole plate as a root
  `Part::Feature` and as a PartDesign body (`verify/v2_faceguide_real_section.out`). Uncaught, the
  loft fails; caught, the fallback runs every time. The bench (`b9_faceguide.py`) took `picked`
  from the same shape, which production never does. A working variant, measured on the same two
  objects: `inner = shape.getElement(sub)` (the picked face inside the same global copy), then
  `shape.ancestorsOfType(e, Part.Face)` minus `inner` for `e in inner.Edges`: 6.1-7.2 ms instead
  of 34.9-48.4 ms (three runs), same neighbour faces (area and centre) and same edge order. It
  needs today's scan as the fallback for a `sub` with a path (a body face picked through its
  component) or a non-manifold part, and the pairs' edges must stay those of `section.face`
  (or be shown equal), since `at()` / `_one()` use them.

## Looked at, nothing worth changing (or covered elsewhere)

- `joints.py:4412-4426` `_DeleteWatch.slotChangedObject`: one tuple test and one string test
  for almost every property change; `slotDeletedObject` calls `assembly(doc)` (by name first:
  0.001-0.024 ms, `b4_watch.out`).
- `instances._Watch` (`instances.py:696-753`): `_any_instance` uses FreeCAD's type filter; the
  sync runs once per recompute and only touches what changed.
- `joints.solve` (`joints.py:2815-2843`): `active_links` 5 times and `_python_objects` 16 times
  per drive (`b2_drive.out`) is cheap on the robot (5 FeaturePython objects: `findObjects`
  0.05-0.07 ms); it grows with the number of joints (computing `active_links` once per `solve`
  and passing it down is the natural follow-up when a design with ~100 joints is measured).
- `joints_ui.SnapHover` (`joints_ui.py:156-610`): 30 ms single-shot while the pointer moves in a
  joint dialog; snaps are cached per (part, element, placement) and per shape
  (`hole_snaps.index_for`, `joints._shape_snaps`); at most 48 `getPointOnViewport` per update.
- `joints_limit_drag.py`: per drag step one drive + solve (as S07-06 / solve above); ghosts are
  rebuilt only when their key changes (`refresh_ghosts`, `:260-303`).
- `joints_motion_ui.StudyGraph.paintEvent` (`:114-151`): a few lines per joint, painted per
  frame while playing.
- `live_core.py`: pure maths per point (S07-04 memoises it); `live_shapes.Mesh.points_at` uses
  numpy per drag step.
- `ExtrudePicture` (`live_shapes.py:471-578`): one face set per profile, per-point tests over the
  profile's own edges only (small).
- `interference_ui.ViewProviderInterference` (`interference_ui.py:32-110`, `_update` / `_face`
  `:53-92`): one separator per overlap
  face; static once shown, few faces in practice.
- `loft.Section.center` / `normal` recompute `CenterOfMass` per access (`loft.py:184-191`): a
  handful of sections per build.
- `locations_ui.py`: the 250 ms reach timer runs only while a network look is busy
  (`:173-200`); the 1-hour note timer is one wake-up an hour (`:827-838`);
  `remember` hashes the design file once per open / save (`locations_core.py:258-268`,
  `versions.file_sha1` reads 1 MB blocks).
- `manufacture.frame` / `setup_signature` / `segments` are cached by `doc_epoch` or by the
  toolpath's stamp (`manufacture.py:494-506`, `:1200-1241`, `:1294-1311`).
- `manufacture_browser.rows` (`manufacture_browser.py:69-134`): `setups(doc)` twice per browser
  refresh, which the browser already gates with `doc_epoch`.
- `manufacture_sim.Stock.cut` (`manufacture_sim.py:150-166`): one small numpy stamp per 0.6 cell
  of tool travel; per Simulate tick only the machining time of that tick is cut.
- `manufacture_engine.py` runs in a separate `freecadcmd` with the window open; in this process
  `manufacture.engine_info` imports FreeCAD's `Path` and `opencamlib` once per session
  (+4.2 MiB, 19 modules, `b6_engineinfo.out`): once, small.
- `manufacture_tools_ui.ToolLibrary.fill` (`:477-520`) re-reads the library's tool files on each
  search keystroke (`manufacture_tools.py:120-150`): a few small JSON files, and it shows tools
  changed outside Fission 180 at once, so caching would change behaviour.
- `interface_scale.py`, `labels.py`: start-up / one label; `legacy._AliasFinder.find_spec` is the
  first meta-path finder (one string test per import).
- `instances.InstanceCopy.execute` (`instances.py:306-335`): one deep copy of the source per
  execute when nothing has to move (rail: 167-264 ms, `b10_instcopy.out`); with moves it
  copies more than once (`bodies.baked` then `transformShape(..., True)`), but every copy on the
  robot needed no move (286 of 289), so no saving was measured. A try at sharing the source's
  solid without copying (`b12_shared.py`) could not show a RAM difference (the copy bodies hold
  the same B-rep): not a finding.

## Notes for other chunks and workstreams

- `manufacture_view.show_simulation` (another chunk) is called by Simulate on every 60 ms tick
  (`manufacture_simulate_ui.py:156-167` -> `show_now`, `:183-199`) and builds up to 140 x 140
  points as Python tuples and a new `SoSeparator` / `SoQuadMesh` / tool nodes each tick
  (`manufacture_view.py:359-417`); keeping the nodes and updating only `coords.point` (from the
  numpy grid) and the tool's translation would spare the per-tick node churn and GPU re-upload of
  everything but the changed points.
- `bodies.global_shape` / `bodies.baked` (`bodies.py:332-365`, another chunk): `baked` copies
  then `transformShape(..., True)` copies again; S07-02's pre-test removes most callers here,
  but other callers of `global_shape` pay two deep copies for any moved body.
- `components.is_holder` (`components.py:1107-1117`, another chunk) imports `instances` on every
  call and `instances.is_nested_holder` builds `PropertiesList` each time; it is on the hot path
  of `joints.is_part` (S07-05, S07-06).
- W5 (VR): S07-05 is the VR palette's own refresh (`vr_menus.py:511-521`); S07-01 / S07-06 are
  per-frame on the same thread as the headset loop.
- W6 / porting: toolpath generation starts a second FreeCAD (`subprocess.Popen` of
  `freecadcmd`, `manufacture.py:1440-1452`); on the Quest that is a second full FreeCAD process
  in 8 GB (or not allowed at all): the headless path (`manufacture_engine.run(folder)` in
  process, `manufacture.py:1427-1430`) is the one Android will need.

## Files read (32)

Read closely (every function that runs often traced to its callers): `joints.py` (all 4,523
lines), `joints_ui.py` (snap hover, animator, panels' shared base, watch, commands, view
providers; dialogs' per-change handlers), `joints_drag.py`, `joints_limit_drag.py`,
`joints_motion_ui.py`, `instances.py`, `live_shapes.py`, `live_core.py`, `legacy.py`,
`loft.py`, `loft_ui.py` (change / preview path, selection observer), `manufacture_ui.py`
(workspace, timer, view refresh, generate queue), `manufacture_simulate_ui.py`,
`manufacture_sim.py`, `locations_ui.py` (network-folder look, watch, timers).

Read for structure, then every loop, shape read, scan, timer and per-event handler:
`interface_scale.py`, `interference_ui.py`, `joints_core.py`, `labels.py`,
`locations_core.py`, `loft_ends.py`, `loft_ends_core.py`, `manufacture.py`,
`manufacture_browser.py`, `manufacture_core.py`, `manufacture_engine.py`,
`manufacture_op_ui.py`, `manufacture_panels.py`, `manufacture_post_ui.py`,
`manufacture_setup_ui.py`, `manufacture_tools.py`, `manufacture_tools_ui.py`.

Opened outside the chunk to establish when code runs or what it costs (not audited):
`bodies.py` (`baked`, `global_shape`), `components.py` (`of_type`, `is_holder`), `hole_snaps.py`
(`index_for`, `ShapeIndex`), `motion_core.py` (`last_free`, `boxes_meet`), `doc_epoch.py`,
`ribbon_ui.py` (`is_active`, menu refresh, `big_entries`), `ribbon_config.py` (ASSEMBLE group),
`vr_menus.py` (palette refresh), `commands.py` (`_active`), `bodies_row_ui.py` (`update`),
`manufacture_view.py` (`show_simulation`, `show_setup`, `show_paths`, `drop`), `versions.py`
(`file_sha1`), `src/Gui/MainWindow.cpp` (`updateActions`), `src/Gui/Command.cpp`
(`testActive`, `PythonCommand::isActive`), `src/Gui/Document.cpp`, `src/Gui/Application.cpp`,
`src/Mod/PartDesign/App/DatumCS.h`, `src/App/Origin.h`, `src/App/Datums.h`,
`Fission180Tests/fixtures/vex/vex_robot.py`,
`docs/fission180/quest-native/efficiency/startup.md`, `sweep-01.md`, `sweep-03.md`,
`sweep-05.md`, `sweep-10.md`.

## Verification (2026-12-14)

Adversarial check of every finding above: the code at each `path:line` was read, its callers and
triggers were followed, the equivalence argument of each fix was tested for an edge case that
breaks it, and three things were measured again (sandbox, 4 shared x86_64 cores, FreeCAD 1.1.4
AppImage headless; scripts and outputs in `.fission180-cache/quest-native/sweep/s07/verify/`).
No source file was changed.

In plain words for Luca: all 11 slow spots are real. 7 fixes are right as written, 2 need a
one-line safety check the wave-2 change must include (S07-06, S07-09). The worst one (Motion Study
recomputing every copy each frame) was measured again: 1.6 s per frame today, 28-31 ms with the
fix, and every copy came out exactly the same. One fix (the Loft memo, S07-07) could in rare
cases hand back an old loft after a sketch edit, unless it also keeps the sketch shapes it
compared; one fix (S07-11, Tangent loft end) does not work at all as written, because the face
it starts from is a copy, but a variant of it does (measured 6-7 ms instead of 35-48 ms).

| id | verdict | fix as written | note |
|-|-|-|-|
| S07-01 | confirmed | safe | re-measured: 3 copies touched, 28 / 31 ms vs 1,642 / 1,665 ms, all 289 shapes equal (`v3_follow_selective.out`); bench's "execute 0 times" is an artifact |
| S07-02 | confirmed | safe | containment argument holds; numbers not re-run |
| S07-03 | confirmed | safe | keep the shape itself (not only its hash) in the memo; drop entries of unvisited joints |
| S07-04 | confirmed | safe | `isInside` inclusive; `isSame` implies equal `hashCode`; degenerate edges have valid boxes (`v1_degenerate_boxes.out`) |
| S07-05 | confirmed | safe | |
| S07-06 | confirmed | safe with a guard | read `Placement` with `getattr` / `try`: `is_part` used to swallow the exception for a name that now has no `Placement` |
| S07-07 | confirmed | not safe as written | address-based `hashCode` without holding the inputs: keep the input shapes in the memo entry |
| S07-08 | confirmed | safe | |
| S07-09 | confirmed | safe with a guard | skip early only when `doc_epoch.installed()`; wake-ups stay 3.3/s; the 5 ms is for 6,000 objects |
| S07-10 | confirmed | safe | |
| S07-11 | confirmed (cost) | refuted | `ancestorsOfType` raises on `section.face`'s edges (a copy); variant via `shape.getElement(sub)` measured 6.1-7.2 ms vs 34.9-48.4 ms, same faces (`v2_faceguide_real_section.out`) |

Coverage: the report's "Files read" lists 32 files (15 read closely, 17 for structure), exactly
the 32 files of chunk 7 in `.fission180-cache/quest-native/sweep/chunks.json`; files opened outside
the chunk are listed separately and were not audited, as it says.
