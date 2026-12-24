# Efficiency sweep, chunk 8 (`manufacture_view.py` ... `neon_sound.py`: 52 files, 28,458 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/` or `.fission180-cache/`.

## For Luca, in plain words

This chunk is the MESH tab (Direct Edit, Repair, Remesh, Plane Cut, Section Sketch, face groups),
Measure and the physical materials, Move/Copy, the navigation bar, the MANUFACTURE drawing and
most of Neon Lights. The worst waste is in the MESH tools, because a scanned or downloaded mesh
easily has 200,000 to 500,000 triangles and the code goes over every one of them, in Python,
many more times than it needs to. What I found, worst first (times measured on this sandbox's
PC-class processor; the headset is guessed 2 to 3 times slower):

1. **Direct Edit, box or lasso selection** (Select Back Faces off, the default): for every
   triangle taken, it shoots a ray through *every* triangle of the body. Taking 1,000 triangles
   of a 200,000-triangle mesh is 32 to 45 seconds of frozen window; on a 500,000 one over a
   minute. The same answers come 7 to 13 times faster by first keeping only the triangles that
   can be on the ray (checked: same triangle and same point on 120 of 120 rays) (S08-01).
2. **Direct Edit: every click, box, paint stroke or Grow/Shrink re-checks the whole mesh** for
   holes and bad faces, although the mesh has not changed: 1.6 to 1.85 s per click at 200,000
   triangles. Remembering the answer until the mesh changes makes it free (S08-02).
3. **Direct Edit: every drag step of Move, and every edit, costs about 3 seconds** at 200,000
   triangles (rebuilding the whole mesh from Python lists, re-indexing every triangle, checking
   it all again, rebuilding the dialog's own copy twice). Parts of that drop 30 to 100 times
   with the same result (S08-03).
4. **Direct Edit paint brush**: each mouse move shoots 4 full rays and measures the area of the
   whole mesh 3 times: 160 ms per move at 200,000 triangles, 300 ms at 500,000 (S08-04).
5. **Every MESH dialog's preview** checks the result by walking every edge three times; once is
   enough, same answer: 40-52 % less (0.8 s saved per preview at 200,000 triangles) (S08-05).
6. **Move/Copy: clicking a corner** of a big part looks at every edge and lists every face
   again per edge: 0.84 s per click on the robot's 1,970-face part; 26 ms with OpenCASCADE's
   own "what touches this corner" map, same answers on 105 corners (S08-06).
7. **Measure** measures every picked body again on every refresh (the second pick, a change of
   Precision, a snap point): 1 to 1.9 s wasted per refresh for one free-form body; it also copies
   whole bodies to measure them (0.12 s per pick of a 1,970-face part) (S08-07). The exact
   volume and area of a free-form body cut the same body twice (S08-08).
8. **Physical Material**: every body clicked re-measures the volume of every body of the
   design: 0.9 s per click on the robot (298 bodies) instead of about 0.03 s (S08-09).
9. **Memory**: Direct Edit keeps about 250 bytes per triangle in Python lists, twice while open
   (about 330 MB for a 500,000-triangle mesh) and once more for as long as the design is open
   (124 MB) (S08-10). Neon Lights keeps its full-window glow picture twice (8 to 33 MB) (S08-14).
10. **Neon Lights and saving**: every save, and every 5-minute recovery copy, takes the neon
    look off every object and puts it back, only so the small preview picture inside the file
    is in normal colours. On the Quest the plan already switches that picture off, so all of it
    is wasted (and in VR every body would be re-sent to the graphics chip twice) (S08-11).
11. Smaller ones: per-body values recomputed on every click or drag step in the mesh dialogs
    (S08-12), the browser measuring every mesh's area on every refresh (S08-13), the Simulate
    playback rebuilding its 3D nodes 16 times a second (S08-15), cached pieces of meshes kept
    forever (S08-16), the Rebuild repair keeping data it never reads (S08-17), the Move
    manipulator's hover test (S08-18), and a few per-event costs in Neon Lights (S08-19 to 21).

Every fix keeps exactly the same result (where that rests on an argument rather than a run of
both versions, the argument is written out). Nothing in this chunk runs a timer at idle of its
own except the ones `idle.md` already lists (Neon's Home animation E2-03, the move triad poll in
E2-05, the pop-up and sound filters in E2-08).

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 6 to 9 during every run), Mesa
llvmpipe, no GPU. FreeCAD 1.1.4 AppImage headless
(`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd -c "exec(open(script).read())"`,
throw-away `HOME`). Headless means no view providers and no 3D view: GUI-only costs (Coin
re-tessellation, widget painting, `getPointOnViewport`) are not timed and are marked as guesses.
Test meshes: `Mesh.createSphere(50, s)` with s = 160 / 320 / 500 (50,880 / 204,160 / 499,000
facets), placed off the origin so `global_mesh` really transforms; test solids: the VEX robot of
sweep 07 (`.fission180-cache/quest-native/sweep/s07/vex.FCStd`, 298 bodies, biggest body 1,970
faces) and B-spline walls made in `b4`. Times are min / median / max of 3 to 15 runs (wall clock,
noisy). Scripts and outputs: `.fission180-cache/quest-native/sweep/s08/` (`b1_mesh_events`,
`b2_mesh_parts`, `b3_rebuild_rays`, `b4_mass_exact`, `b5_simulate_view`, `b6_materials`,
`b7_small`, `b8_seam_circle`, `b9_ray_candidates`, `b10_analyze_onepass`,
`b11_material_click`, each `.py` + `.out`). Prototypes that check "same output" live only in
those scripts. **Quest numbers are guesses**: CPython and OpenCASCADE on the XR2 Gen 2 are expected
2 to 3 times slower per core than this sandbox.

## Findings (ranked by expected saving on the Quest)

| id | what | cost | when | saving (sandbox, x86) |
|-|-|-|-|-|
| S08-01 | Direct Edit box/lasso: one ray through every facet per facet taken | freeze | per operation | 32-45 ms -> 6-7 ms per facet taken (204k facets); minutes -> seconds |
| S08-02 | Direct Edit re-analyzes the unchanged mesh on every selection change | freeze | per event | 0.38-0.56 s (51k) / 1.6-1.85 s (204k) -> 0 per click |
| S08-03 | Direct Edit drag step / edit: replay, find table, full mesh rebuild, dialog copy twice | freeze | per event | ~3.2 s -> ~1.1 s per Move drag step (204k); 689 -> ~20 ms for the replay part |
| S08-04 | Direct Edit paint: 4 full rays + 3 `Area` per mouse move | cpu | per event | 158 ms (204k) / 298 ms (499k) -> ~40 ms per move |
| S08-05 | `mesh.analyze` walks every edge three times | freeze | per operation | 1.61-1.66 s -> 0.80-0.95 s (204k), same info |
| S08-06 | `move.seam_circle` scans every edge, lists faces per edge | freeze | per event | 835 ms -> 26 ms per corner click (1,970 faces) |
| S08-07 | Measure re-measures every pick on each refresh; copies whole bodies | freeze | per event | 1.0-1.9 s re-measure per refresh per free-form body -> 0; 122 ms copy per body pick |
| S08-08 | `mass_exact` volume and area cut the same solid twice | freeze | per event | 1.0-1.9 s -> 0.71-1.44 s per body selection |
| S08-09 | Physical Material re-integrates every body's volume per click; library rescans per key | freeze | per event | 0.88 s -> ~0.03 s per click (298 bodies); 22-63 ms -> ~3 ms per key |
| S08-10 | Direct Edit RAM: EditState 249 B/facet x2 + neighbours, cache kept forever | ram | per operation | ~124 MB per Direct Edit step after closing (499k) |
| S08-11 | Neon: every save / recovery copy strips and re-applies the look on every object | freeze | per operation | two full-scene passes per save -> 0 when no thumbnail is saved |
| S08-12 | Mesh dialogs recompute per-body constants per click / change | cpu | per event | 160 of 272 ms per Section preview (204k); 200 -> ~33 ms per group click |
| S08-13 | Browser stamps every mesh body with `Mesh.Area` on every read | cpu | idle | 10 ms per 204k-facet mesh body per browser read |
| S08-14 | Neon effects keep the full-window still picture twice | ram | idle | 8.3 MB (1080p) to 33 MB (4K) |
| S08-15 | Simulate rebuilds its nodes and every point as tuples each 60 ms tick | cpu | per frame | 2.4-6.0 -> 1.3-2.2 ms per tick + static nodes not re-cached |
| S08-16 | Plane Cut / Separate keep whole meshes on the step's proxy forever | ram | per operation | 35 B/facet per piece (7 MB at 204k for a cut) |
| S08-17 | Rebuild keeps ray crossings Fast and Blocky never read | ram | per operation | peak 60.6 -> 44.7 MB (density 128, 51k facets), -24-26 % |
| S08-18 | Move manipulator hover: 36 `getPointOnViewport` per mouse move | cpu | per event | not timed (guess 0.1-0.3 ms per move; per frame in VR) |
| S08-19 | Neon title fit walks the whole main window per Tasks layout change | cpu | per event | one `findChildren(QWidget)` (~1,300-1,700 widgets) per change |
| S08-20 | Per-event filters build enum tuples on every event | cpu | per event | ~1-3 us per event per filter |
| S08-21 | Neon pop-up lists grow by one wrapper per pop-up, never pruned | ram | per event | tiny (one wrapper per menu opened) |

### S08-01 Direct Edit's box / lasso selection casts one full-body ray per facet taken (freeze; per operation)

- **When**: every Window or Free Form selection in Direct Edit with Select Back Faces off, which is
  the default (`mesh_direct_ui.py:299-301`, `QCheckBox` unticked): `select_polygon`
  (`:566-584`) -> `_in_view` (`:621-652`), called at `:582`.
- **Evidence**: `_in_view` calls `shown.nearestFacetOnRay(start, ray)` (`:639`) once per facet in
  `found`. FreeCAD's `MeshPy::nearestFacetOnRay` (`src/Mod/Mesh/App/MeshPyImp.cpp:2111-2140`) ->
  `MeshObject::nearestFacetOnRay` (`src/Mod/Mesh/App/Mesh.cpp:815-837`) -> the overload of
  `MeshAlgorithm::NearestFacetOnRay` that loops over every facet ("slow execution with no grid",
  `src/Mod/Mesh/App/Core/Algorithm.cpp:84-120`). So the work is (facets taken) x (facets of the body).
- **Cost (measured)**: one ray: 10.2 ms (51k facets), 31.7-44.9 ms (204k), 62.5-96.1 ms (499k)
  (`b1_mesh_events.out`, `b9_ray_candidates.out`). A box taking 1,000 facets: 32-45 s at 204k,
  62-96 s at 499k (product of the measured ray time; the selection itself not run headless).
  Quest: 2-3x that (guess).
- **Fix (same result)**: before the rays, collect the candidate facets of a ray: those whose box,
  seen along the ray's direction, holds the ray (numpy over the facets' projected corners, with a
  margin of 1e-5 x the body size so float32 rounding in `MeshGeomFacet::Foraminate`,
  `Elements.cpp:887-935`, never drops a facet), then run the *same* `nearestFacetOnRay` on
  `shown.meshFromSegment(candidates)` and map the index back. `MeshObject::meshFromSegment`
  keeps the facets in the order given (`Mesh.cpp:2073-2087`), so a tie is won by the same facet as
  in the full search; points are copied as stored. In an orthographic view all rays share one
  direction, so the projection is made once per selection; in perspective it is per ray (still
  O(n) numpy, not O(n) C++ `Foraminate`). Prototype `b9_ray_candidates.py`: 6.3 ms (204k) and
  7.1 ms (499k) per ray after a one-time 0.34 / 0.62 s set-up, **same facet and same point on
  60/60 rays at each size**. A 2D bucket grid of the projected boxes (same candidates, found in
  O(candidates)) would bring a ray under 1 ms (not prototyped).
- **Saving**: ~7x (204k) to ~13x (499k) per ray: a 1,000-facet box at 204k from ~32-45 s to ~6.6 s,
  then far less with the bucket grid.
- **Risk**: low with the margin; the candidate set must be a superset (unit test against the full
  search on random rays, both views).
- **Test**: `Fission180Tests` Direct Edit scenarios (window / crossing / free form, back faces off);
  a headless test comparing `_in_view` old vs new on the 204k sphere and a mesh with overhangs.
- **Verification (2026-12-14): CONFIRMED for the orthographic camera; the fix as written is
  slower in perspective.** Code as described: `_in_view` (`mesh_direct_ui.py:621-652`) casts one
  `nearestFacetOnRay` (`:639`) per facet left after `ec.facing` (`:580-582`); the overload used
  loops over every facet with no grid (`src/Mod/Mesh/App/Core/Algorithm.cpp:84-120`). Same answers:
  `meshFromSegment` keeps the given order (`Mesh.cpp:2073-2087`) and the search keeps the first of
  equal distances (strict `<`, `Algorithm.cpp:109`); `Foraminate` has no tolerance and meets the
  whole line, behind the start too (`Elements.cpp:887-935`), which the box test also covers.
  But `b9` only tried one direction (all 60 rays parallel). In perspective (`eye` set,
  `mesh_direct_ui.py:629-630`) every ray has its own direction, so the projection is per ray:
  measured here (`.fission180-cache/quest-native/sweep/v08/v_persp.out`, 204,160 facets, 30 rays):
  full search median 23.7 ms, candidates 41.3 ms (40.6 ms of it the per-ray numpy projection),
  same facet and point on 30/30. Fission's default camera is Orthographic
  (`nav_core.py:77`), but Perspective and Perspective with Ortho Faces are one click away
  (`display_ui.py:134-142`). Wave 2: use the candidates only for an orthographic camera, or take
  them from the facets' screen boxes that `select_polygon` already computed (`screen`, `:577`),
  which works for both cameras. Revised saving: 7-13x per ray in orthographic; none (1.7x slower)
  in perspective as written.

### S08-02 Direct Edit re-analyzes the unchanged mesh on every selection change (freeze; per event)

- **When**: every non-quiet selection change in Direct Edit: a click (`pick_at` -> `_take` ->
  `set_selection`, `mesh_direct_ui.py:557-565`, `:654-673`), a box or lasso (`:566-584`), the end
  of a paint stroke (`painted`, `:553-555`), Grow / Shrink / Invert / Expand / Clear (`key_action`,
  `:685-721`).
- **Evidence**: `set_selection` -> `_selection_changed` (`:675-678`) -> `report()` (`:1053-1059`) ->
  `MeshPanel.report` (`mesh_ui.py:336-352`) -> `result_health` (`:354-366`) ->
  `mesh.analyze(self.step.Mesh)` (`:360`), the full Python analysis (topology, boundary loops,
  non-manifold edges, duplicates, a facet-area per facet, signed volume; `mesh.py:175-210`). The
  step's mesh did not change: picking faces does not recompute the step.
- **Cost (measured)**: `mesh.analyze`: 0.38-0.56 s at 51k facets, 1.61-1.85 s at 204k
  (`b1_mesh_events.out`, `b10_analyze_onepass.out`); above 250k facets it takes the C++ path
  (`_analyze_big`, `:213-239`, still a full `topology` for the signed volume when closed).
  Quest: 3-5 s per click at 204k (guess).
- **Fix (same result)**: keep the last `result_health()` text per step and drop it in
  `MeshPanel._recompute` (`mesh_ui.py:317-334`, the only place the step's mesh changes while the
  dialog is open) and when the step changes; `report()` reuses it. The analysis is a pure function
  of the mesh, and the mesh is unchanged between two recomputes.
- **Saving**: the whole analysis per selection change (1.6-1.85 s at 204k).
- **Risk**: none if every path that changes the step's mesh goes through `_recompute` (undo while
  the dialog is open: `taskui`'s document watch closes or rebuilds the dialog; check).
- **Test**: Direct Edit scenarios (the info line after a pick still says closed / open);
  a count test: no `mesh.analyze` call between two recomputes.
- **Verification (2026-12-14): CONFIRMED, and it runs more often than reported.** The chain is as
  written (`mesh_direct_ui.py:654-678`, `:1053-1059`, `mesh_ui.py:336-366`). In addition, every
  MeshPanel recompute calls `report()` twice: `taskui.Panel._recompute` calls `self.show_status()`
  (`taskui.py:2000-2008`), which MeshPanel overrides as `self.report()` (`mesh_ui.py:368-369`;
  `insert_ui._InsertPanel`, `insert_ui.py:163-282`, does not override `_recompute`), and
  `MeshPanel._recompute` then calls `self.report()` again (`mesh_ui.py:328`). Remove Last Edit
  adds a third (`mesh_direct_ui.py:814`). So `mesh.analyze` runs twice per preview of every MESH
  dialog (S08-03, S08-05). **Where to drop the kept text matters**: at the start of
  `MeshPanel._recompute`, before `super()._recompute()`; dropped after it, the `show_status()`
  inside `super()._recompute()` would reuse the text of the mesh before the recompute (a stale
  info line). OK's own `doc.recompute()` (`mesh_ui.py:388`) calls `report()` only on failure,
  which skips `result_health`. Undo while the dialog is open: not checked. Revised saving:
  1.6-1.85 s per selection change at 204k as claimed, plus one of the two analyses per preview
  recompute of every MESH dialog.

### S08-03 A Direct Edit drag step (Move) or edit costs about 3 s at 204k facets (freeze; per event)

- **When**: every rebuild of a Move being dragged (`_dragged` -> `_preview_move` -> `schedule`,
  `mesh_direct_ui.py:944-1007`) and every edit (`_commit_step` -> `_recompute_now`, `:790-802`).
- **Evidence**, per rebuild (each part measured at 204k facets, `b1`, `b2`):
  1. the step's execute replays the pending move (`mesh.py:1782-1800`): `replayed` makes two full
     copies of the kept `EditState` even when nothing new is replayed (`:1767-1778`, 27 ms), then
     `edit_core.apply` -> `state.find` builds a centroid table of **every** facet for the few picks
     (`mesh_core.py:1072-1077`: 325 ms), then `state_mesh` makes an `App.Vector` per point and a new
     Mesh (`mesh.py:165-171`, `:1709-1710`: 244-264 ms). Whole `_direct_edit` with a pending move:
     164 ms (51k), 689 ms (204k), 2.1 s (499k).
  2. `MeshPanel._recompute` -> `report()` -> `mesh.analyze` of the result (S08-02's 1.6-1.85 s).
  3. `DirectEditPanel._recompute` sets `_work = None` and redraws the marks (`:1029-1033`), so
     `work()` (`:464-479`) rebuilds the dialog's copy: `global_mesh` + `edit_state` (topology
     182 ms) + `core.facet_neighbours` (625 ms) = ~0.82 s. For an edit, `_recompute_now`
     (`:798-802`) then sets `_work = None` **again** and redraws: a second identical rebuild.
  Sum: ~3.2 s per Move drag step, ~4 s per edit at 204k (x86, GUI tessellation of the new mesh
  not included). Quest: 7-10 s (guess).
- **Fix (same result)**: (a) keep the kept state's centroid table with it in `cache["direct"]` and
  hand it to `find` while the points and facets are unchanged (it is built from them only; drop it
  on any change, `move_facets`, `compact`, ...); (b) `replayed` returns the kept state without the
  two copies when nothing new is replayed (`_direct_edit` already copies before applying the
  pending edit, `:1787`); (c) for a pending **move** (facets unchanged), build the result from a
  copy of the kept state's FreeCAD mesh plus `setPoint` for the moved points: 2.0 ms instead of
  244 ms, **same Topology verified** (`b2_mesh_parts.out`); (d) `_recompute_now` must not
  invalidate `_work` a second time (`:801-802`); (e) in `work()`, reuse the old `facet_neighbours`
  when the new facet list equals the old one (a move or a smooth keeps it; list equality ~10 ms vs
  625 ms). (f) S08-05 for the analysis.
- **Saving**: replay 689 -> ~20 ms (a)-(c), work rebuild 0.82 -> ~0.2 s (e), second rebuild 0.82 s
  -> 0 per edit (d), analysis 1.6 -> 0.9 s (S08-05): about 3.2 -> 1.1 s per drag step at 204k.
- **Risk**: medium for (a) (the table must be dropped on every mutation: unit tests of every edit
  op with and without the kept table); low for the rest.
- **Test**: `test_mesh_edit_core` replay tests; Direct Edit scenarios (move by drag and typed value,
  delete, erase and fill, smooth, remove last edit, reopen the step); a headless check that the
  step's `Mesh.Topology` equals the old code's after each op on the 51k sphere.
- **Verification (2026-12-14): CONFIRMED; the total is understated.** `replayed` copies twice with
  nothing new (`mesh.py:1768`, `:1778`); `find_facets` tables every facet (`mesh_core.py:1075-1077`)
  per `apply` (`mesh_edit_core.py:171`); `from_topology` makes an `App.Vector` per point
  (`mesh.py:165-171`); `DirectEditPanel._recompute` empties `_work` and redraws (`:1029-1033`) and
  `_recompute_now` does it again (`:798-802`): a second identical rebuild. Not counted: the
  analysis runs twice per recompute (S08-02), so one rebuild is ~4.9 s at 204k (0.69 + 2 x
  1.6-1.85 + 0.82 s), an edit ~5.7 s, Remove Last ~7.5 s. Frequency: a rebuild over 0.25 s makes
  `taskui` wait until the mouse rests (`taskui.py:1737-1738`, `:1851`, `_slow` `:1888`), so it is
  one freeze per pause or release of the drag, not per mouse move. (c) checked:
  `Mesh.Mesh((points, facets))` leaves out facets that would make an edge non-manifold
  (`MeshPyImp.cpp:801-823`, check on), which depends on the facets only, and a move keeps them
  (`move_facets`, `mesh_edit_core.py:240-248`), so copy + `setPoint` gives the same mesh, as `b2`
  found; but (c) needs a FreeCAD mesh of the kept state held too (+35 B/facet, see S08-10).
  (a) stays medium risk: edits change the lists in place (`mesh_edit_core.py:246-248`).
  Revised saving: ~4.9 s -> ~1.1 s per rebuild at 204k with (a)-(e), S08-02's kept text and S08-05.

### S08-04 Direct Edit's paint brush: 4 full-body rays and 3 area sums per mouse move (cpu; per event)

- **When**: every mouse move of a paint stroke (`_ViewMouse._moved` -> `paint_at`,
  `mesh_direct_ui.py:137-165`, `:538-551`); per frame in VR when the pointer paints.
- **Evidence**: `_facet_under` (`:481-525`) casts 4 rays a hair apart (`:506-517`), each the full
  `nearestFacetOnRay` (S08-01). `work()` (`:464-479`) reads `step.Mesh.Area` for its stamp
  (`:471`; `MeshObject::getSurface` sums every facet) and is called by `_facet_under` (`:486`),
  `paint_at` (`:544`), `draw_marks` (`:729`, via `set_selection`), and `_take` with Select Face
  Groups (`:658`): 3-4 times per move. `FacetMarks.show` then rebuilds the marks of every picked
  facet (`mesh_pick_ui.py:50-62`: 2.1 ms for 10k picked, 10 ms for 50k, `b7_small.out`).
- **Cost (measured parts)**: rays 4 x 31.7 ms + Area 3 x 10.4 ms = 158 ms per move at 204k;
  4 x 62.5 + 3 x 15.9 = 298 ms at 499k (`b1`). Quest: 0.3-0.9 s per move (guess): the brush lags
  the pointer by seconds.
- **Fix (same result)**: compute `work()` once per event and pass it down (the stamp cannot change
  inside one event); use S08-01's candidates for the 4 rays (one projection per camera direction
  and mesh, rebuilt when either changes).
- **Saving**: ~158 -> ~40 ms per move at 204k (4 x 7 ms + one Area), far less with the bucket grid.
- **Risk**: low. **Test**: Direct Edit paint scenarios (same faces picked for the same stroke).
- **Verification (2026-12-14): CONFIRMED.** `work()` (`:471` reads `Area`) is called by
  `_facet_under` (`:486`), `paint_at` (`:544`), `draw_marks` (`:729`, through `_take` ->
  `set_selection`, `:665`) and with Face Groups `_take` (`:658`): 3-4 area sums per move; 4
  brute-force rays (`:506-517`). The 4 rays share one direction (only their start is nudged,
  `:507`), so in perspective one projection per move is enough (~40 ms at 204k, `v_persp.out`).
  Revised saving: ~158 -> ~40 ms per move at 204k in orthographic; ~158 -> ~60-75 ms in
  perspective (with S08-01's caveat).

### S08-05 `mesh.analyze` walks every edge three times (freeze; per operation)

- **When**: after every preview of the MESH dialogs (`result_health`, `mesh_ui.py:354-366`: Remesh,
  Reduce, Smooth, Shell, Reverse Normal, Combine, Face Groups, Erase and Fill, Delete Faces, Direct
  Edit, Create / Combine Face Groups), on every body pick (`describe_source` -> `mesh.describe`,
  `mesh_ui.py:251-258`), twice per Repair (`repair_mesh`, `mesh.py:428`, `:474`).
- **Evidence**: `analyze` (`mesh.py:175-210`) calls `core.boundary_loops` (which calls
  `boundary_edges`, `mesh_core.py:238-243`), `core.boundary_edges` again (`mesh.py:186`) and
  `core.non_manifold_edges` (-> `edge_facets`, `mesh_core.py:276-278`, `:211-223`): three dicts over
  every edge. Profile at 204k facets (`b2_mesh_parts.out`): `boundary_edges` x2 1.25 s and
  `edge_facets` 0.83 s of 3.95 s profiled.
- **Fix (same result)**: one pass counting each edge gives the open edges (count 1, in their facet's
  winding, same dict order as `boundary_edges`) and the non-manifold edges (count > 2); give the open
  edges to the loop builder. Prototype `b10_analyze_onepass.py`: **same info dict** on closed and
  broken meshes (holes, doubled facets, a fin) at 51k and 204k.
- **Saving (measured)**: 0.38-0.40 -> 0.19-0.23 s (51k), 1.61-1.66 -> 0.80-0.95 s (204k): 40-52 %.
- **Risk**: none (pure function, compared). **Test**: `test_mesh_core`; the MESH scenarios' info
  lines; the prototype's equality check as a unit test.
- **Verification (2026-12-14): CONFIRMED.** `mesh.py:184-186` and `mesh_core.py:211-278` as
  described. The one pass gives the same open edges in the same order (same loop and dict
  insertion order as `boundary_edges`) and `count > 2` equals `len(owners) > 2` (one append per
  occurrence). `b10` re-read: same info dict on closed and broken meshes. Callers checked:
  `mesh_ui.py:360`, `mesh.py:244` (`describe`), `:428`, `:474`. Per S08-02 it runs twice per
  preview, so the saving counts twice there.

### S08-06 `move.seam_circle` scans every edge and lists the faces again per edge (freeze; per event)

- **When**: every vertex pick that goes through `move.point_of` (`move.py:490-527`, seam check
  `:503-509`): Move/Copy Point to Point and Point to Position picks (`move_ui.py:1049-1063`), Set
  Pivot clicks (`:929-940`), Move Components picks (`component_move_ui.py:148`).
- **Evidence**: `seam_circle` (`move.py:532-547`) loops over `shape.Edges` (all edges, a new wrapper
  list) with `edge.Vertexes` + `isSame` each, and for each edge at the vertex rebuilds `shape.Faces`
  and every face's `Edges` (`:544`).
- **Cost (measured)**: 835 ms per vertex pick on the robot's 1,970-face / 5,904-edge body;
  6.7 ms on a 34-face plate (`b8_seam_circle.out`). Quest: ~2 s per click (guess).
- **Fix (same result)**: the edges at the vertex from `shape.ancestorsOfType(vertex, Part.Edge)`
  ordered by their index in the shape (`shape.findSubShape(edge)[1]`, so a first-found circle is the
  same one), and an edge's faces from `shape.ancestorsOfType(edge, Part.Face)` (only used in
  `any(...)`). Prototype: 26.3 ms per pick on the robot body, 0.22 ms on the plate, **same answers on
  105/105 vertices**.
- **Saving**: ~32x per corner click (835 -> 26 ms).
- **Risk**: low (compared on every vertex of the plate and 41 of the robot body).
- **Test**: Move point-to-point scenarios on a round edge's start vertex (it must still take the
  circle's centre) and on a real corner; the prototype as a unit test.
- **Verification (2026-12-14): CONFIRMED.** `move.py:532-547` as described; callers
  `move_ui.py:933`, `:1054`, `component_move_ui.py:148` through `point_of` (`move.py:503-509`). The
  ancestor version keeps the rule: edges sorted by their index give the same first circle; any
  open non-seam edge returns None whatever the order; an edge with no face gives `any([])` False
  in both. `b8`: same answers 105/105; `b7` timed the old one again at 656-767 ms.

### S08-07 Measure re-measures every pick on every refresh, and copies whole bodies (freeze; per event)

- **When**: every `MeasurePanel._refresh` (`measure_ui.py:388-431`): the second pick
  (`_process_selection`, `:530-561`), each Precision change (`_precision_changed`, `:453-454`, which
  only changes how numbers are written), a snap point (`add_snap`, `:516-522`), a centre-of-mass dot
  (`_com_picked`, `:690-702`), a restart, an undo (`_revalidate`, `:730-751`).
- **Evidence**: `_refresh` calls `measure.properties(e)` (`measure.py:274-300`) for every entity:
  a body's or a face's exact volume / area (`mass_exact`, General Fuses for free-form shapes,
  `measure.py:509-525`). A whole-body pick also deep-copies the body: `target.Shape.copy()`
  (`measure.py:115`), only read afterwards.
- **Cost (measured)**: one free-form body's exact volume and area: 1.0-1.9 s (`b4_mass_exact.out`);
  the bench's "first pick, then the same body measured again at the second pick" took 2.1-3.3 s with
  8-12 General Fuses, i.e. the whole first measurement is paid again on every refresh (a Precision
  change pays every pick's). Body copy: 122 ms per pick on a 1,970-face body (`b7_small.out`).
- **Fix (same result)**: keep each Entity's measured rows on the Entity (computed once, numbers
  then formatted by `self.text`); `_refresh` recomputes only the relation of two picks; `_revalidate`
  makes new Entities (so a changed body is measured again). Drop `.copy()` for a body's own shape
  (`measure.py:115`): nothing mutates `Entity.shape` (`global_element` / `global_shape` copy before
  their `transformShape`, kept).
- **Saving**: the first pick's whole measurement on every later refresh (1-1.9 s per free-form body
  here); 122 ms and one body-sized copy per body pick.
- **Risk**: low. **Test**: Measure scenarios (precision change, second pick, snap, undo after a pick).
- **Verification (2026-12-14): CONFIRMED.** `_refresh` measures every entity (`measure_ui.py:397`)
  and is called from `:252`, `:454` (Precision), `:460`, `:522`, `:559`, `:700`, `:748`.
  `_revalidate` (`:730-751`) makes new Entities for every pick with an object (a loose point is kept:
  its rows are coordinates), so rows kept on an Entity are measured again after an undo. Dropping
  `.copy()` (`measure.py:115`): nothing in `measure.py` / `measure_ui.py` transforms `e.shape`, and
  Part's General Fuse is non-destructive (`src/Mod/Part/App/TopoShape.cpp:2018`,
  `TopoShapeExpansion.cpp:4200`). Kept rows also stop the digits from changing between refreshes
  (S08-08's time cap).

### S08-08 `mass_exact`: volume and area cut the same solid twice (freeze; per event)

- **When**: the selection read-out on every body selection (`properties_readout_ui.py:73-81`, chunk
  10: `mass_exact.volume(shape)` then `mass_exact.area(shape)`), Measure's body rows
  (`measure.py:292-293`), Properties (`properties_ui.py:150`), the AI's geometry facts.
- **Evidence**: `volume` and `area` each run `_converged` (`mass_exact.py:91-112`), which cuts the
  solid with `_split` (one General Fuse per count, `:84-88`) for 4, 8 (16) pieces; the two calls
  cut the same solid with the same planes. `_worth_it` (`:50-58`) scans every face and edge twice.
  Re-selecting the same body measures from scratch.
- **Cost (measured, `b4_mass_exact.out`)**: 1.0-1.9 s per body selection, 4-6 General Fuses;
  with each (solid, count) cut kept: 0.71-1.44 s, 3 General Fuses, **same numbers**.
- **Fix (same result)**: a small cache in `mass_exact` of the last one or two solids' cuts and their
  `free_form` verdict, matched with `isEqual` (same TShape, location and orientation) and the count;
  a re-selection then costs nothing.
- **Saving**: 25-30 % per first selection, ~100 % per re-selection.
- **Risk**: low. **Note (behaviour on the Quest)**: `SLOW_S = 2.0` (`mass_exact.py:28`, `:108-109`)
  stops the refinement by wall-clock time, so on a 2-3x slower headset fewer cuts may be made than on
  the PC and the "exact" numbers can differ in their last digits from the PC's for the same design.
  Not efficiency, but Luca's NREAL benchmark depends on it: wave 2 should decide (count-based cap).
- **Test**: `test_mass_exact` (values unchanged); the read-out scenarios.
- **Verification (2026-12-14): CONFIRMED; the fix needs one condition to keep results
  identical.** `mass_exact.py:84-112`, `:144-165` as described; the read-out passes
  `global_shape(..., copy=False)` (`properties_readout_ui.py:73-81`), so a re-selection gives an
  `isEqual` shape. Edge case: `_converged` stops on wall-clock time (`SLOW_S`, `:108-109`). With the
  volume pass's cuts kept, the area pass runs faster and can go on to 16 pieces where it stops at
  8 today, giving different digits. Keep each cut's original time with it and count it in
  `_converged` (or make the cap count-based, as the note proposes). Saving as claimed.

### S08-09 Physical Material re-integrates every body's volume per click; library rescans per key (freeze; per event)

- **When**: every body clicked or dropped on (`_give`, `material_ui.py:378-401`) -> `_fill_design`
  (`:261-274`) -> `_show_masses` (`:276-283`); every key typed in its search box (`_fill_library`,
  `:181`, `:239-259`); Manage Materials' search (`materials_ui.py:103`, `:271-313`).
- **Evidence**: `_show_masses` calls `material.mass(body)` (`material.py:601-606`: `effective`,
  then `body.Shape.Volume`, an integration over the faces) and `effective` again for every visible
  solid body. `_fill_library` calls `material.search` -> `available()` -> `user_entries()` (a dict
  of FreeCAD's whole library, `material.py:300-326`), then `density_of(key)` per row, and for a
  user's own material `entry(key)` (`:198-203`) scans the library again.
- **Cost (measured)**: robot, 298 bodies: `_show_masses` 0.85-0.91 s per click, of which the volumes
  0.77-0.86 s (`b11_material_click.out`); `_fill_design` 0.03 s. Search: FreeCAD's library holds 200
  materials, one scan 1.9 ms; a keystroke makes U+1 scans (U own materials): 6 scans / 22 ms with 5,
  21 scans / 63 ms with 20 (`b6_materials.out`).
- **Fix (same result)**: keep each body's volume for the dialog's life, matched by
  `body.Shape.isEqual(kept_shape)` (assigning a material never changes a shape); build the user
  entries once per list fill and look keys up in that dict.
- **Saving**: ~0.85 s per click on the robot (to ~0.03 s); per keystroke 22-63 ms -> ~3 ms.
- **Risk**: low. **Test**: Physical Material scenarios (masses after a click, a new own material
  listed and found by search).
- **Verification (2026-12-14): CONFIRMED.** `material_ui.py:276-283` -> `material.mass` (`material.py:601-606`)
  + `effective` again per visible solid body; keystroke: `search` -> `available()` ->
  `user_entries()` (one scan, `material.py:300-326`, `:487-498`), then `density_of` -> `entry` ->
  `user_entries()` per own material (`:198-203`, `:523-534`): U+1 scans. A volume is deterministic,
  so an `isEqual`-matched cache gives the same masses.

### S08-10 Direct Edit's RAM: Python lists at 249 bytes per facet, kept after the dialog closes (ram; per operation)

- **When**: while Direct Edit is open, and for as long as the design is open afterwards.
- **Evidence**: `EditState` keeps points and facets as lists of tuples (`mesh_edit_core.py:55-70`):
  measured 248-249 bytes per facet (12.6 MB at 51k, 50.9 MB at 204k, 123.9 MB at 499k,
  `b1_mesh_events.out`); `core.facet_neighbours` another 125 bytes per facet (25.6 MB at 204k,
  `b2_mesh_parts.out`). The dialog holds one state + neighbours + the shown mesh in `_work`
  (`mesh_direct_ui.py:474-478`); the step's proxy holds another state in `cache["direct"]`
  (`mesh.py:1765-1778`, `_cache` `:1695-1699`) that is never dropped.
- **Cost**: at 499k facets ~124 + 124 + 62 + 17 MB = ~330 MB while the dialog is open (the
  neighbours and the mesh copy scaled from the 204k measurements); 124 MB per
  Direct Edit step for the rest of the session (8 GB shared on the Quest, with gl4es' own copies).
- **Fix (same result)**: drop `cache["direct"]` when the dialog closes (`DirectEditPanel.cleanup`).
  Outside the dialog the step recomputes when its source changed (the stamp then differs and the
  cache is not used) or when the timeline marker passes it (then it replays from scratch: slower,
  same mesh). Further (larger change): points and facets as `array('d')` / `array('l')`
  (~36 bytes per facet).
- **Saving**: 249 bytes per facet per Direct Edit step after closing (124 MB at 499k).
- **Risk**: low (output identical; a rare replay is slower). **Test**: reopen a Direct Edit step,
  roll the marker across it: same mesh; RSS after closing.
- **Verification (2026-12-14): CONFIRMED.** `cache["direct"]` is written at `mesh.py:1778` and never
  removed (`grep`: no other writer); `DirectEditPanel.cleanup` (`mesh_direct_ui.py:1061-1075`) does
  not touch it. `EditState.copy` shares the point and facet tuples (`copy` `mesh_edit_core.py:67-70` -> `__init__` `:59-60`:
  `tuple()` of a tuple is the same object), so while the dialog is open the kept and replayed
  states share them; after closing the cache alone holds them (124 MB at 499k). Trade-off as
  stated: the first edit after reopening replays from scratch (seconds at 499k).

### S08-11 Neon Lights: each save and recovery copy takes the look off every object and puts it back (freeze; per operation)

- **When**: in Neon Lights, every save and every 5-minute recovery copy of a changed design
  (`versions_ui.py:1687`, `doc.saveCopy` -> `Document::saveToFile`, which emits `signalStartSave` /
  `signalFinishSave`: `src/App/Document.cpp:1713-1717`, `:1763-1765`, `:1899`).
- **Evidence**: `neon_view`'s save observer (chunk 9: `neon_view.py:526-544`) runs `_to_normal`
  (`:446-461`: `remove_document` over every object, `remove` + `_strip` walks each view provider's
  whole scene, `:350-376`, `:413-419`) and after the save `_to_neon` (`:464-480`: `apply_document`
  on every object). Its hooks call this chunk's `neon_scene._before_save` / `_after_save`
  (`neon_scene.py:237-260`, registered at `:378-381`): `_paint_views`, `_sketch_colours`, `repaint()` ->
  `sweep` (`:196-218`) over `_scene_roots` (`:118-140`, which reads `obj.ViewObject.RootNode` of
  every object of every design), twice per save (`_again`, `:300-307`). All of it exists so the
  thumbnail FreeCAD draws into the file (`src/Gui/Document.cpp:1880`, preference
  `Document/SaveThumbnail`) is in normal colours.
- **Cost**: not timed (needs the GUI). Counted: on the robot 5,960 objects, so 2 x 5,960 view
  providers stripped and re-applied plus 2 sweeps per save; every outlined body's scene changes twice,
  so on the Quest every body's render caches (gl4es' CPU copies of its display lists) are rebuilt
  after each save and recovery copy.
- **Fix (same result)**: when `SaveThumbnail` is off (the plan's must-do turns it off on the Quest,
  `2026-12-14-quest-native.md` 2b) skip the neon save hooks entirely (`neon_view` observer and
  `neon_scene._SaveObserver` `:319-355`): no picture is drawn, so nothing changes in the file.
- **Saving**: two full-scene passes and a full re-upload per save / recovery copy on the Quest.
- **Risk**: none with the thumbnail off. **Test**: `neon_scene`, `neon_switch` scenarios; a save in
  Neon with `SaveThumbnail` off leaves every view provider untouched (a node sensor count of 0).
- **Verification (2026-12-14): CONFIRMED (not timed).** `saveCopy` -> `saveToFile`
  (`src/App/Document.cpp:1713-1717`) emits the save signals (`:1765`, `:1899`); `neon_view._Observer`
  (`neon_view.py:526-544`) -> `_to_normal` / `_to_neon` (`:446-480`) -> this chunk's hooks
  (`neon_scene.py:237-260`, `_again` `:300-307`). Everything Neon does to the 3D view is display
  only (`neon_view.py:4-5`), and its sketch parameters leave out the one FreeCAD copies into a
  saved property (`neon_scene_core.py:141-144`), so the thumbnail is the only thing the hooks
  change in the file (`src/Gui/Document.cpp:1880`). `quest_gl.py:88-92` turns `SaveThumbnail`
  off in Quest mode. Skipping the hooks then writes the same file.

### S08-12 Mesh dialogs recompute per-body constants on every click or change (cpu; per event)

- **When / evidence**: the body does not change while these dialogs are open, yet:
  - Create Mesh Section Sketch: each preview (each Distance drag step, `schedule`) copies the body
    and converts all of it to Python (`section`, `mesh_cut_ui.py:655-662` -> `mesh.section_polylines`,
    `mesh.py:2349-2352`): 272 ms per change at 204k, of which `topology(global_mesh)` 160 ms
    (`b1`); 615 ms at 499k, of which 461 ms.
  - Combine Face Groups: each click copies the body and casts a full ray (`facet_at`,
    `mesh_ui.py:772-783`), then copies it again and converts all of it to Python for one centroid
    (`mesh_groups_ui.py:77-86`): 200 ms per click at 204k, 547 ms at 499k (`b1`).
  - every face-group click of Smooth / Reverse Normal and every brush click (`facet_at`): a full
    copy (2-8 ms, 7-17 MB transient) and a full ray (32-62 ms).
  - Plane Cut: every Distance drag step copies the whole body for its bounding box (`body_size`,
    `mesh_cut_ui.py:212-219`, called at `:310`, `:386`): 2-5 ms and 7-17 MB of allocation per step.
- **Fix (same result)**: keep the body's global mesh, its topology and its size in the panel,
  cleared in `set_body` / `after_body` (the `FacePickPanel.topology()` pattern,
  `mesh_pick_ui.py:102-106`); take the centroid from the kept topology; rays as S08-01.
- **Saving**: Section preview 272 -> ~52 ms (204k); group click 200 -> ~33 ms; copies per click / step.
- **Risk**: none. **Test**: Section Sketch, Plane Cut, Combine Face Groups scenarios.
- **Verification (2026-12-14): CONFIRMED.** `mesh_cut_ui.py:655-662` -> `mesh.py:2349-2352`;
  `body_size` (`:212-219`) from `show_squares` (`:310`) and per drag move `_dragged_distance`
  (`:386`); Combine click `mesh_groups_ui.py:77-86` + `facet_at` `mesh_ui.py:772-783`. Risk is
  low, not none: an undo or redo while the dialog is open can change the source. Clear the kept data
  then too (`taskui`'s undo watch), as well as in `set_body` / `after_body`.

### S08-13 The browser stamps every mesh body with `Mesh.Area` on every read (cpu; idle)

- **When**: every browser read of the design (every 5 s at idle and on every change: `idle.md` E2-04)
  for every mesh body listed (the newest step of each mesh body and the pieces; used-up steps are
  skipped, `browser_ui.py:358-366`): `browser_ui.py:424-427` -> `mesh.browser_note`
  (`mesh.py:263-310`).
- **Evidence**: the cache key is `(CountFacets, CountPoints, round(mesh.Area, 6))` (`:277`); `Area`
  sums every facet each time: 1.7 ms (51k), 10.4 ms (204k), 15.9 ms (499k) per mesh body (`b1`),
  whether or not anything changed.
- **Fix**: invalidate `_HEALTH[(doc, name)]` from a document observer on the object's `Mesh`
  property change and drop the stamp. Same notes, and it also fixes a stale case of today's stamp: a
  change that keeps counts and area (all facets turned over in an edited Reverse Normal step) keeps
  the old "Inside out" note.
- **Saving**: O(facets) per mesh body per browser read: 10.4 ms per 204k-facet body per read (about
  2 ms/s at idle per such body with today's 5 s re-read; more on every change while editing).
- **Risk**: low. **Test**: browser scenarios with an open / inside-out mesh (the warning appears
  and goes after Repair / Reverse Normal).
- **Verification (2026-12-14): CONFIRMED.** `browser_ui.py:424-427` -> `_mesh_note` (`:688-694`) ->
  `mesh.py:263-310`, stamp `:277`; 5 s re-read per `idle.md` E2-04. Fix note: the observer must
  also clear a design's entries when it closes (keys `(doc.Name, obj.Name)` come back when a
  design is reopened under the same name) and on undo / redo.

### S08-14 Neon effects keep the full-window still picture twice (ram; idle)

- **When**: whenever Neon Lights' effects are on (glow or CRT).
- **Evidence**: `Overlay.rebuild` keeps `self.still` (a `QImage`) and `self.still_px` (a `QPixmap`
  made from it) (`neon_effects.py:769-771`, `:820-826`); paints use only `still_px` (`:854-862`),
  `still` only feeds `build_view_image` when a 3D view's texture is made on settle (`:1100`).
- **Cost**: 4 bytes x window pixels x dpr² each: 8.3 MB each at 1920x1080, 33 MB each at 3840x2160.
- **Fix (same result)**: keep only `still_px`; in `_update_views` use `overlay.still_px.toImage()`
  (raster pixmaps hold the same pixels) when a texture is rebuilt (rare).
- **Saving**: 8-33 MB while the effects are on. **Risk**: none. **Test**: `neon_effects` and
  `look_compare` pictures.
- **Verification (2026-12-14): REFUTED: the pixels are held once.** `QPixmap.fromImage` of a
  `Format_ARGB32_Premultiplied` image (what `build_still` makes, `neon_effects.py:365`) shares the
  image's buffer, and `setDevicePixelRatio` with the ratio the image already has (`:416`, then
  `:826`) does not copy it. Measured with the AppImage's PySide6 6.8.3
  (`.fission180-cache/quest-native/sweep/v08/v_still.out`): a 3840x2160 image +33.7 MB, the pixmap
  made from it +0.1 MB, dropping the image frees nothing, and `still_px.toImage()` has the
  image's `cacheKey`. Qt uses raster pixmaps on Android too. Revised saving: ~0.

### S08-15 Simulate rebuilds its nodes and every point as Python tuples on each 60 ms tick (cpu; per frame)

- **When**: while Simulate plays (`TICK_MS = 60`, `manufacture_simulate_ui.py:25`; `_tick` ->
  `show_now`, `:156-199`) and while its slider is dragged.
- **Evidence**: `manufacture_view.show_simulation` (`:359-417`) builds every grid point as a tuple
  (up to 140 x 140) and a new `SoSeparator` / `SoMaterial` / `SoShapeHints` / `SoCoordinate3` /
  `SoQuadMesh`, box lines and tool cylinder each tick, replacing the old part (`_set_part`, `:103-116`).
  (Confirms the note in `sweep-07.md`.)
- **Cost (measured, `b5_simulate_view.out`)**: 2.4-6.0 ms per tick (10,000-15,070 points) ->
  1.3-2.2 ms with the nodes kept and the points written from numpy, **same float32 coordinates**.
  The static nodes (box lines, cylinder) are no longer re-created, so their render caches survive.
- **Saving**: ~1-4 ms per tick x 16.7 ticks/s (17-63 ms/s) plus the per-tick re-cache of the static
  nodes (GPU upload through gl4es, not measured).
- **Risk**: low. **Test**: Simulate scenarios (`counts()["simulation"]`, `tool_at`).
- **Verification (2026-12-14): CONFIRMED.** `manufacture_view.py:359-417` makes new nodes each call and
  `_set_part` (`:103-116`) swaps them; `show_now` runs per 60 ms tick
  (`manufacture_simulate_ui.py:25`, `:109`, `:156-162`, `:183-192`). The kept nodes must be rebuilt
  when the grid's size changes (another setup) and the tool node removed when there is no tool.

### S08-16 Plane Cut and Separate keep whole meshes on the step's proxy for the life of the design (ram; per operation)

- **Evidence**: `compute` stores `cache["pieces"] = [kept, other]` (Plane Cut, `mesh.py:1653-1654`)
  or all parts (Separate, `:1658`) on `obj.Proxy._cache` (`:1695-1699`); the pieces copy them into
  their own Mesh (`_piece`, `:1911`), and the cache is never dropped. A FreeCAD mesh copy costs
  35 bytes per facet (`b2`: 7.2 MB per 204k copy).
- **Fix (same result)**: drop the cache after the recompute that made the pieces (a document
  observer's `slotRecomputedDocument`); a later lone piece recompute recomputes its step first, as
  `_piece` already does when the cache is empty (`:1902-1907`).
- **Saving**: about the body's size in C++ mesh memory per Plane Cut / Separate step (7 MB at 204k,
  17 MB at 499k). **Risk**: low (rare lone piece recompute is slower). **Test**: mesh separate / cut
  scenarios, undo / redo, reopen.
- **Verification (2026-12-14): CONFIRMED (the RAM is held); the fix as written BREAKS Separate.**
  The cache is read right after a recompute: `SeparatePanel.sync_pieces` takes the number of
  pieces from it (`mesh_ui.py:855-861`), called from `MeshPanel._recompute` after
  `super()._recompute()` (`mesh_ui.py:323-324`); the AI's mesh action does the same after
  `doc.recompute()` (`ai/actions/mesh_actions.py:457-460`). `preview.recompute` runs
  `doc.recompute` (`preview.py:88-97`), whose `slotRecomputedDocument` comes before those reads:
  with the meshes dropped there, the Separate dialog reads 0 and `set_piece_count(step, 0)`
  deletes every piece (`mesh.py:2173-2185`), and the AI makes none. Safe variant: keep the piece
  count apart (for example `cache["count"]`) and drop only the meshes, or drop them when no MESH
  dialog is open; a lone piece then recomputes its step (`mesh.py:1902-1907`).

### S08-17 Repair > Rebuild keeps ray crossings that Fast and Blocky never read (ram; per operation)

- **Evidence**: `rebuild` always calls `solid_cells(..., keep_rays=True)` (`mesh_core.py:1743`),
  so the crossing lists of all three axes stay alive together (`:1484-1497`); only Accurate and
  Preserve Sharp Edges read them (`:1752-1753`). Fast is the default Rebuild Type (`:20`).
- **Cost (measured, `b3_rebuild_rays.out`, 51k-facet sphere)**: `solid_cells` peak 5.8 -> 3.4 MB
  (density 64) and 29.5 -> 19.1 MB (density 128, the default); whole Fast / Blocky rebuild peak
  16.3 -> 12.4 MB at density 64 and 60.6 -> 44.7 MB at density 128 (23.8 s and 13.3 s of Python
  for Fast and Blocky there), **identical output** (points and facets compared).
- **Fix (same result)**: `keep_rays=kind in ("Accurate", "Preserve Sharp Edges")`.
- **Saving**: a quarter of the operation's peak memory (16 MB at density 128 on 51k facets; the
  crossing lists grow with the number of rays, density squared: about 4x at density 256). It runs on
  every preview change while Preview is ticked.
- **Risk**: none (compared). **Test**: `test_mesh_core` rebuild tests.
- **Verification (2026-12-14): CONFIRMED.** `mesh_core.py:1743`, `:1752-1753`, default Fast `:20`;
  `b3`: identical output. Note `solid_cells` returns a bare `inside` when `keep_rays` is False
  (`:1497`), so the call site must unpack by kind.

### S08-18 Move's manipulator hover test projects 36 points per mouse move (cpu; per event)

- **When**: every mouse move over the 3D view while the Move/Copy triad shows (`Triad._moved`,
  `move_ui.py:414-420` -> `handle_at`, `:306-333`); in VR the pointer moves every frame.
- **Evidence**: per call 6 `getPointOnViewport` for the arrows and 3 x (9 arc points + 1 ball) for the
  turn handles, each a Python -> C++ call making `App.Vector`s, plus `arc_points` recomputed.
- **Cost**: not timed (needs a 3D view); guess 0.1-0.3 ms per move on x86.
- **Fix (same result)**: project the triad's points once per camera / centre / size change (the
  `_mmpp` caching already keys on the look, `:105-153`) and hit-test from the kept screen points.
- **Risk**: low (stale points after a camera change: key on the camera's fields).
- **Test**: Move scenarios (hover lights the handle under the mouse after orbit and zoom).
- **Verification (2026-12-14): CONFIRMED (code); the saving is unmeasured.** `handle_at`
  (`move_ui.py:305-333`): 6 + 3 x (9 + 1) = 36 `getPointOnViewport` (`:301-303`,
  `arc_points(i, 8)`), plus `reach_px`, per mouse move while not dragging (`:414-420`). The
  saving remains a guess (well under a millisecond per move on x86).

### S08-19 Neon title fit walks the whole main window on every Tasks panel layout change (cpu; per event)

- **Evidence**: `TitleWatch` (`neon_qss_panels.py:686-714`) schedules `_fit_later` (`:717-725`),
  which calls `_task_views()` (`:669-683`): `main.findChildren(QtWidgets.QWidget)`, wrapping every
  widget of the window (1,250-1,700 per `idle.md` E2-02), on each coalesced Show / Resize /
  LayoutRequest / ChildAdded of a task view in Neon. `_fit["views"]` (`:573`) exists but is unused.
- **Fix (same result)**: keep the watched task views (they get the filter in `_watch`, `:737-745`)
  and fit only those; re-find on a `RuntimeError`.
- **Saving**: one whole-window walk (~0.3-1 ms, by E2-02's measures) per dialog layout change.
- **Risk**: low. **Test**: `neon_dialog_titles`-style scenario (long titles fit after switching).
- **Verification (2026-12-14): CONFIRMED.** `TitleWatch` (`neon_qss_panels.py:704-713`) ->
  `_fit_later` (`:717-725`) -> `_task_views` (`:669-683`); `_fit["views"]` is used only where it is
  made (`:573`). The saving comes from E2-02's measure; it was not measured again.

### S08-20 Per-event filters in this chunk build enum tuples on every event (cpu; per event)

- **Evidence**: `marking_menu._RightClickFilter` on every 3D view (`marking_menu.py:332-348`),
  `NavBar.eventFilter` on the MDI area (`navbar_ui.py:124-127`), Neon's `Follow` on the main window,
  panels and 3D views (`neon_effects.py:930-957`), Neon Home's `_Follow` on the main window
  (`neon_home.py:460-483`, `_hook_class`), Physical Material's drop filters while open
  (`material_ui.py:61-82`, `:95-118`): each compares `event.type()` against freshly looked-up enum
  members and tuples of them on every event.
- **Fix (same result)**: the `neon_sound` pattern (`neon_sound.py:444-470`): a frozenset of ints made
  once, `int(event.type())` tested first.
- **Saving**: ~1-3 us per event per filter (E2-08's measure of the same pattern); per frame in VR on
  the view filters. **Risk**: none. **Test**: `filters` phase of the idle probe.
- **Verification (2026-12-14): CONFIRMED (small).** `marking_menu.py:332-348`, `navbar_ui.py:124-127`,
  `neon_effects.py:930-957`, `neon_home.py:460-483` compare `event.type()` with enum members
  looked up on every event. The saving is E2-08's measure, not measured again.

### S08-21 Neon pop-up lists grow with every pop-up and are never pruned (ram; per event)

- **Evidence**: `see_through` appends every pop-up made see-through or solid to
  `_state["translucent"]` / `_state["solid"]` (`neon_popups.py:101-108`); only `disable()` clears them.
  Menus made per opening (the marking menu's list, `build_menu`) add one each time; the wrappers of
  deleted menus stay.
- **Fix**: `translucent` is never read: stop appending; keep `solid` as weak references or prune dead
  entries on append. **Saving**: tiny (a wrapper per menu opened). **Risk**: none.
- **Verification (2026-12-14): CONFIRMED (tiny).** The lists are appended at `neon_popups.py:103`, `:107`
  and cleared only in `disable()` (`:515-524`); `"translucent"` is never read (`:26`, `:103`, `:524`
  only). Fission's menus are made with a parent (`QMenu(parent)`), so the list holds wrappers,
  not whole menus.

## Checked and fine (no finding)

- `marker_core.py`, `nav_core.py`, `neon_glitch_core.py`, `neon_palette.py`, `neon_prefs_core.py`,
  `motion_core.py`: pure maths on a few values. (`motion_core.turn_from_ray`'s edge-on branch samples
  720 points per drag move, `:99-123`, a few ms only while a revolute joint is dragged seen edge-on.)
- Timers: Neon Home (E2-03), the Move triad's 30 ms poll (E2-05), Neon glitch (40-120 s, active
  window only), boot screen (2.5 s once), sound reaper (only while a player runs), Measure's 250 ms
  sketch poll (only while Measure runs inside a sketch, `measure_ui.py:290-293`): known or bounded.
- `neon_shader.program` is made once and shared by every Hologram body (`neon_view.py:300-307`); its
  self-test context is in the plan's 2b list.
- `neon_frames.write` / `neon_icons.path`: files written once per palette; `ui_icon` caches QIcons.
- `material.library_material` is cached; `materials_ui._restore` runs once per design open.
- `move_live`, `move.py`'s features (`placed_copy`: one copy, `move.py:175-188`), `move_ui`'s drag
  path (only the picture moves while dragging) were already made lean (move-speed).
- `modify_bodies` / `modify_common`: per-operation; `orphans` scans on delete only.
- `mesh_ai_core`, `mesh_convert_core`: AI / Convert Mesh, per operation, already grid-free.
- `navigate_ui`, `navbar_ui`: work only while Pan / Zoom runs; the bar's Neon frame paints on its own
  repaints only.

## Notes for other chunks and workstreams

- Chunk 9 (`neon_view.py`): the save cycle of S08-11 lives mostly there (`:434-480`, `:526-544`);
  S09-09 covers its recompute writes, not the save path.
- Chunk 10 (`properties_readout_ui.py:73-81`): calls `mass_exact.volume` then `area` on every body
  selection with no cache (S08-08's cache fixes it from inside `mass_exact`).
- W5 / VR: S08-04 and S08-18 run per frame when the VR pointer paints or hovers; S08-02/03 freeze the
  headset loop for seconds (main thread).
- W6: Neon's sounds use `paplay` / `pw-play` / `aplay` child processes on Linux (`neon_sound.py:309-328`);
  on Android only the Qt Multimedia path can work.
- `mass_exact.SLOW_S` (S08-08 note): a time-based cap makes results depend on processor speed.

## Files read (52)

Read closely (every often-running function traced to its callers): `mesh.py` (all 2,482 lines),
`mesh_direct_ui.py`, `mesh_edit_core.py`, `mesh_ui.py`, `mesh_pick_ui.py`, `mesh_cut_ui.py`,
`mesh_groups_ui.py`, `mesh_core.py` (topology, picks, refinement, welding, face groups, rebuild),
`measure.py`, `measure_ui.py`, `mass_exact.py`, `material.py`, `material_ui.py`, `materials_ui.py`,
`manufacture_view.py`, `move.py`, `move_ui.py`, `move_face.py`, `move_live.py`, `marking_menu.py`,
`neon_effects.py`, `neon_scene.py`, `neon_scene_core.py`, `neon_home.py`, `neon_popups.py`,
`neon_qss_panels.py`, `neon_sound.py`, `neon_boot.py`, `neon_shader.py`, `neon_prefs_ui.py`
(timer, change handlers).

Read for structure, then every loop, timer, filter and per-event handler: `marker_core.py`,
`mesh_ai_core.py`, `mesh_convert_core.py`, `mirror_ui.py`, `modify_bodies.py`,
`modify_bodies_gui.py`, `modify_common.py`, `motion_core.py`, `nav_core.py`, `navbar_ui.py`,
`navigate_ui.py`, `neon.py`, `neon_frames.py`, `neon_glitch_core.py`, `neon_icons.py`,
`neon_palette.py`, `neon_prefs_core.py`, `neon_qss_chrome.py`, `neon_qss_shell.py`,
`neon_selfcheck.py`, `neon_settings.py`, `neon_shell_paint.py`.

Opened outside the chunk to establish when code runs or what it costs (not audited):
`manufacture_simulate_ui.py`, `manufacture_sim.py` (`Stock`), `properties_readout_ui.py`,
`ai/geometry_facts.py`, `insert.py` (`kernel_copy`), `insert_ui.py`, `taskui.py` (`schedule`),
`browser_ui.py` (`_mesh_note`), `registry.py`, `neon_view.py` (save hooks, `apply` / `remove`),
`neon_style.py` (`folder`), `theme.py` (`palette`, `normal_look`), `__init__.py` (`ui_icon_path`),
`versions_ui.py:1687`, `component_move_ui.py:148`, `quest_mode.py`,
`src/Mod/Mesh/App/MeshPyImp.cpp`, `src/Mod/Mesh/App/Mesh.cpp`,
`src/Mod/Mesh/App/Core/Algorithm.cpp`, `src/Mod/Mesh/App/Core/Elements.cpp`,
`src/App/Document.cpp`, `src/Gui/Document.cpp`, `src/Gui/AutoSaver.cpp`,
`docs/fission180/quest-native/efficiency/idle.md`, `render.md`, `startup.md`, `sweep-07.md`,
`sweep-09.md`, `sweep-11.md`.

## Verification (2026-12-14)

An adversarial check of every finding above. I read each cited line, followed callers and
triggers, re-read the bench scripts and outputs in `.fission180-cache/quest-native/sweep/s08/`, and
ran two new measurements (`.fission180-cache/quest-native/sweep/v08/`: `v_persp.py` / `.out` with
the AppImage's `freecadcmd`, throw-away `HOME`; `v_still.py` / `.out` with its PySide6 6.8.3,
offscreen). No source file was changed; this report is the only file edited.

**In plain words for Luca:** 18 of the 21 findings hold as written, and some cost more than the
report says. One is wrong: the Neon glow picture is not kept twice, because Qt shares its pixels
(S08-14). Two need changes before wave 2 builds them:

- S08-16: as written, the fix would delete the pieces of a Separate.
- S08-01: the faster box selection only helps with the orthographic camera, which is Fission's
  default. With a perspective camera, the prototype's method is slower than today.

S08-08's cache also needs one guard to keep exactly the same numbers.

| id | verdict | note |
|-|-|-|
| S08-01 | confirmed (ortho) | perspective: candidates 41.3 ms vs full search 23.7 ms per ray (`v_persp.out`); use screen boxes or ortho only |
| S08-02 | confirmed, more often | `report()` runs twice per MeshPanel recompute (`taskui.py:2007` `show_status` + `mesh_ui.py:328`), three times per Remove Last; drop the kept text before `super()._recompute()` |
| S08-03 | confirmed, understated | ~4.9 s per rebuild at 204k with the double analysis; one freeze per rest of the drag (`taskui` `SLOW_DRAG`) |
| S08-04 | confirmed | perspective saving smaller (~60-75 ms per move left) |
| S08-05 | confirmed | saving counts twice per preview (S08-02) |
| S08-06 | confirmed | |
| S08-07 | confirmed | |
| S08-08 | confirmed | `SLOW_S` time cap: cached cuts can change where the area pass stops; count the cuts' original time |
| S08-09 | confirmed | |
| S08-10 | confirmed | |
| S08-11 | confirmed (not timed) | thumbnail is the only file effect; `quest_gl.py:88-92` turns it off |
| S08-12 | confirmed | risk low, not none (undo while open) |
| S08-13 | confirmed | clear entries on document close and undo too |
| S08-14 | **refuted** | `QPixmap.fromImage` shares the image's pixels: +0.1 MB, not +33 MB (`v_still.out`) |
| S08-15 | confirmed | |
| S08-16 | confirmed; **fix unsafe** | Separate's `sync_pieces` (`mesh_ui.py:855-861`) and the AI's mesh action (`mesh_actions.py:457-460`) read the cache after the recompute |
| S08-17 | confirmed | `solid_cells` return shape differs without rays |
| S08-18 | confirmed (code) | saving unmeasured |
| S08-19 | confirmed | |
| S08-20 | confirmed (small) | |
| S08-21 | confirmed (tiny) | |

**Coverage:** the report's "Files read (52)" lists exactly the 52 files of chunk 8 in
`.fission180-cache/quest-native/sweep/chunks.json` (compared by script: none missing, none extra).

**Missed by the sweep (found while verifying):** the double `report()` per MeshPanel recompute
(see S08-02). It doubles `mesh.analyze` after every preview of every MESH dialog (Remesh, Reduce,
Smooth, Shell, Combine, Face Groups, Erase and Fill, Delete Faces, Direct Edit...): 1.6-1.85 s
wasted per preview at 204k facets on x86. S08-02's kept text removes it when it is dropped at the
start of `MeshPanel._recompute`.
