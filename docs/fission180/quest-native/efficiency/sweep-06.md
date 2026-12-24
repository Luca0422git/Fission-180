# Efficiency sweep, chunk 6 (`fillet_ui.py` ... `insert_ui.py`: 40 files, 28,600 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/` or `.fission180-cache/`.

## For Luca, in plain words

This chunk is a set of commands (Fillet / Chamfer, Hole, Hardware, Gear, Flat Pattern, Insert Mesh /
SVG / DXF / Canvas), the Home tab, the layout grid, the drag handles of the CONSTRUCT and INSPECT
dialogs, and the see-through "ghost" a hidden body shows when its browser row is hovered. Almost
nothing here runs every frame. What matters for the headset is that these commands re-do work they
already did, every time you change a value, and on bigger parts that turns into seconds of frozen
headset. The worst ones:

1. **Hardware with several holes filled (or Select Similar) re-reads every hole from scratch on
   every change.** Changing the screw size with 35 holes filled on a plate of 206 faces re-reads
   the 35 places in 1.8 s; on a plate of 1,006 faces in 11 s, before anything is built. Select
   Similar itself took 7.5 s (200 holes) and 215 s (1,000 holes). The places do not change when
   only the screw changes: remembering them makes this almost free (S06-01).
2. **Every Hole preview measures the volume of the part twice, and builds the whole timeline two
   or three times, only to word messages.** 0.06 s per preview on a 206-face part, 0.3 s on 1,006
   faces, 0.9 s on 3,006 faces, plus 25-45 ms of timeline per preview on a 111-step design. The
   Hardware dialog does the volume pair for each of its holes: about 10 s per change with 35 holes
   on the 1,006-face plate (S06-02).
3. **The hover ghost of a hidden body keeps up to 40 full ghost meshes, and never lets go of
   them**, not even when the design is closed: 2-4 MB each for a 206-face plate, about 10-20 MB for
   a 1,000-hole plate. On an 8 GB headset shared with the graphics that is a slow leak (S06-03).
   And every hover makes a full copy of the hidden body before it even looks whether its ghost is
   kept: 8 ms (206 faces) to 48 ms (1,006 faces) per row hovered (S06-04).
4. **Editing a Shell / Draft / Scale that renames faces** makes Fission find each lost face again
   by comparing it with every face of the part, re-measuring the lost face's area for every single
   comparison: 0.3 s (206 faces) to 1.3 s (1,006 faces) per lost face. The same answer comes 40-45 %
   faster (prototype checked on 48 lookups, S06-05).
5. Smaller: the Hole dialog's face and edge look-ups (S06-06); Home re-reading every design folder
   after every save even when it is behind your design, and rebuilding all its tiles on every key
   typed in its search box (S06-07); Fillet building its edge map twice when it starts with edges
   selected (S06-08); the joint/align snap index keeping old part shapes alive after a design is
   closed (S06-09); Flat Pattern listing every face of the part for every corner (S06-10); Gear
   rebuilding its whole tooth outline when only the thickness changed (S06-11); Insert Mesh keeping
   an unused copy of the whole mesh while its dialog is open (S06-12); two more "is the camera
   moving?" timers that wake the headset 4 and 20 times a second (S06-13); Hardware building each
   screw's solid twice per change (S06-14).

Each fix computes exactly the same answer with less work (two were prototyped and compared on
real shapes), and each names the tests that prove nothing changed.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 7-7.7 during the runs, so times are
inflated and noisy), Mesa llvmpipe, no GPU. FreeCAD 1.1.4 AppImage
(`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd -c "exec(open(script).read())"`) for
the headless parts; one GUI run under `xvfb-run` with a throw-away profile
(`.fission180-cache/quest-native/sweep/s06/run_gui6.sh`, made from sweep 15's harness). Test parts:
a 400 x 400 x 5 mm plate with 200, 1,000 and 3,000 round through holes (206 / 1,006 / 3,006
faces, `make_plates.py` -> `plate*.brep`). Scripts and raw outputs:
`.fission180-cache/quest-native/sweep/s06/` (`ops_bench.py` + `.out`, `spot_prof.py` + `.out`,
`ghost_bench.py` + `ghost_bench_plates.out`, `ghost_mesh.py` + `.out`, `mesh_time.py` + `.out`,
`follow_proto.py` + `.out`, `hole_proto.py` + `.out`, `vol_bench.py` + `.out`, `insert_bench.py` +
`.out`, `gui_probe6.py` + `gui_probe6.json`). Times are min / median / max of 3-5 runs unless a
single run is said. Several freecadcmd runs that meshed the 1,006-face plate were killed by the
sandbox (exit 137); those numbers are missing and the text says so. **Quest numbers are guesses**:
nothing ran on a headset; CPython and OpenCASCADE on the XR2 Gen 2 are expected 2-3 times slower
per core than this sandbox (the same assumption as the other sweeps).

## Findings (ranked by expected saving on the Quest)

| id | what | cost | when | saving (sandbox) |
|-|-|-|-|-|
| S06-01 | Hardware: every place re-read from scratch on every change; Select Similar quadratic | freeze | per operation | 1.8 s (206 faces) / 11.1 s (1,006 faces) per change with 35 holes -> ~0 |
| S06-02 | Hole / Hardware previews: 2 volume integrals per hole, 2-3 timeline builds, a part box | freeze | per operation | 56 ms / 0.3 s / 0.9 s per preview -> half or less; 25-45 ms of timeline |
| S06-03 | Hover ghost keeps up to 40 ghost meshes, never released, not even on close | ram | per event (kept) | 2-4 MB (206 faces), ~10-20 MB (1,006 faces) per ghost, x40 |
| S06-04 | Hover ghost copies the whole hidden body on every hover, also when its ghost is kept | cpu | per event | 7.5-9.1 ms / 47-49 ms per hover -> <1 ms |
| S06-05 | follow.find re-measures the lost element against every candidate | freeze | per operation | 0.27-1.24 s per lost face/edge -> 40-45 % less |
| S06-06 | Hole: face / edge look-ups scan every face and edge, twice for a new hole | freeze | per operation | base_edge_like 39-139 ms -> 19-91 ms; base_face_at 22-58 ms -> 12-35 ms per step |
| S06-07 | Home: re-reads every folder after every open / save behind the design; rebuilds all tiles per key | cpu | per operation, per event | 48-73 ms + 113-141 ms of pictures per save / key (120 designs) |
| S06-08 | Fillet: edge map built twice at start with a selection; part box per arrow | freeze | per operation | 64-70 ms / 315-341 ms per F press |
| S06-09 | Snap index (Joint / Align) keeps up to 16 old shapes, also after the design is closed | ram | per operation (kept) | ~3-5 MB (206 faces) to ~20 MB (1,006 faces) per kept shape (estimate) |
| S06-10 | Flat pattern lists every face of the folded part twice per bend corner | cpu | per operation | 2 x 3.4-16.5 ms per corner pair |
| S06-11 | Gear: tooth outline rebuilt on every preview, also when only the thickness changed | cpu | per operation | 7.6 ms (24 teeth) - 244 ms (400 teeth) per thickness preview |
| S06-12 | Insert Mesh keeps an unused full mesh copy; Canvas decodes the whole picture for its size | ram | per operation | 76 bytes per facet (73 MB per 1 M facets) for the dialog's life |
| S06-13 | Two more polls: Measure's labels 20/s, Insert SVG/DXF/Canvas manipulator 4/s (E2-05) | battery | idle | 24 wake-ups/s while those dialogs are open |
| S06-14 | Hardware builds each part's solid twice per change; identical parts rebuilt from scratch | cpu | per operation | 16-21 ms per change; 3.3-3.5 s per modeled-thread screw |

### S06-01 Hardware: every place is re-read from scratch on every change, and Select Similar is quadratic (freeze; per operation)

- When: every change in the Hardware dialog (size, length, kind, a field typed, a hole clicked) once
  more than one place is filled, and every Select Similar.
- Evidence: `hardware_ui.py:815-832` `_rebuild` -> `hardware.update(..., more=self.picks[1:])`
  (`hardware.py:654-704`) -> `_set_more` (`hardware.py:567-596`) calls `spot(*pick)` (`:577`) for
  every place, every time, plus `_place_hole` (`:445-482`: `hole.base_face_at`, `hole.set_position`
  -> `earliest_face`, `hole.apply`). `hardware_place.spot` (`hardware_place.py:336-403`) starts with
  `global_shape(obj)` (`:42-49`, a deep `Shape.copy()` of the whole part) and, for a hole, runs
  `_hole_place` (`:191-254`): `_stack` (`:141-158`, every face's `Surface` read), two
  `shape.isInside` probes (`:59-63`, a new solid classifier each), `_flat_beside` -> up to 8 x
  `_on_face` (`:66-83`, every face again). `similar()` (`:412-452`) runs `_hole_place` once for
  every round face of the part: faces x faces. `update` also reads `spot(*pick)` for the first place
  (`hardware.py:667`; `make` at `:607`) and `join()` re-reads every place at OK (`_places`, `:877-890`).
- Cost (measured, `ops_bench.out`, `spot_prof.out`): one `spot` on a hole rim: 55-63 ms (206
  faces), 302-341 ms (1,006 faces). `spot` of 35 places (what one change re-does): 1.77 s (206
  faces), 11.1 s (1,006 faces), single runs. `similar`: 7.5 s for 199 holes, 215 s for 999 holes
  (single runs). Profile of 5 spots on 1,006 faces (1.53 s): `isInside` 0.59 s (41.6 ms per call),
  `Shape.copy` 0.37 s, `_stack` 0.35 s, `_on_face` 0.18 s. Quest: roughly 4-30 s per change with 35
  holes (guess).
- Fix (same answers):
  1. Remember `spot` results in `hardware_place` keyed by `(obj.Document.Name, obj.Name,
     obj.Shape.hashCode(), the parent's global placement matrix, sub, point rounded to 1e-9)`,
     confirmed with `isPartner` like `shape_checks.is_valid` does, a few dozen entries; hand back a
     copy (`dict` with copied `App.Vector`s) so no caller changes the kept one. The clicked
     feature's shape does not change while holes are added after it, so a size change hits for
     every place.
  2. `global_shape`: drop the deep `copy()`: `obj.Shape` already returns a new `TopoShape` sharing
     the geometry, and `transformShape` with a placement matrix only moves its location (no
     scale). Saves 9.6 ms / 62-74 ms per call.
  3. `similar`: build the per-shape table once (index, face, surface type, axis origin and
     direction for round faces, plane normal and box for flat ones) and let `_stack` / `_on_face`
     filter that table instead of re-reading `face.Surface` for every face. `isInside` stays (it
     decides which end is open); it then dominates: an estimate of what remains is 40-60 % of
     today's `similar` time (not prototyped).
- Saving: per change with unchanged places: 1.8 s (206 faces) / 11.1 s (1,006 faces) -> a few ms of
  dictionary look-ups; plus S06-02's volume pairs and S06-06's face look-ups in `_place_hole`.
- Risk: low. The key must include the parent's placement (a component moved between two changes).
- Test: `book_hardware_holes.py`, `book_hardware_countersunk.py`, `hardware_insert.py`,
  `book_hardware_joint.py`, `book_hardware_inch.py`, `book_hardware_oring_bearing.py`,
  `Fission180Tests/unit/test_hardware_core.py`; a headless check that `spot()` / `similar()`
  answers are equal before / after on the three plates.
- **Verification (2026-12-14): confirmed; fix 2 must be changed, as written it breaks.** Code and
  callers are as stated (`hardware_ui.py:815-832` -> `hardware.py:577` once per place per change;
  `similar` -> `_hole_place` -> `_stack` over every face for every round face); every cited line
  checked; numbers match `ops_bench.out` / `spot_prof.out`. Fix 1 holds: a pick is the clicked
  feature (`hole_common.py:123-140`: a Body pick becomes its Tip), whose shape does not change while
  Hardware adds holes after it. Fix 2 fails: `obj.Shape` is handed out read-only
  (`src/Mod/Part/App/PropertyTopoShape.cpp:178-185`, `setConst`) and `transformShape` is not a const
  method (`src/Mod/Part/App/TopoShape.pyi:452`; check in
  `src/Tools/bindings/templates/templateClassPyExport.py:611-614`). freecadcmd printed
  `ReferenceError This object is immutable, you can not set any attribute or call a non const method`
  (`v06/const_test.out`): every place on a body with a non-identity global placement (a moved
  body, a body in a moved component) would fail with "The part cannot go there". Use
  `obj.Shape.transformed(place.toMatrix())` (a const method) or `Part.Shape(obj.Shape)` then
  `transformShape`: 0.02-0.13 ms and 0.03 ms against 5.4-5.9 ms for today's copy on plate200, same
  boxes and face centres, still sharing the geometry (`v06/gs_test.out`). The `spot` memo keeps
  shapes alive for its `isPartner` check: clear it when the dialog closes (else S06-09's retention
  again).

### S06-02 Hole and Hardware previews: two volume integrals per hole, two or three timeline builds and a part box, every preview (freeze; per operation)

- When: after every preview recompute of the Hole dialog (each drag settle of the depth / diameter
  arrow, each centre drag, each field change), at its OK, and after every change of the Hardware
  dialog (once per hole it made).
- Evidence:
  - `hole_ui.py:1434-1457` `_recompute` -> `show_status` (`:1530-1535`) -> `problem()`
    (`:1517-1528`) -> `hole.misses(target)` (`hole.py:1650-1659`): `base.Shape.Volume` and
    `hole.Shape.Volume`. The base does not change while the dialog is open. `accept()` calls
    `problem()` again right after its recompute (`hole_ui.py:1768`). `hardware_ui.py:872-884`
    `problem()` calls `hole.misses` for each of its holes; hole k's base is hole k-1's result, so 2N
    integrals for N+1 different shapes.
  - `hole.apply` ends with `sync_label(hole)` (`hole.py:1580`) -> `helper_label` -> `display_name`
    (`hole.py:228-238`): `timeline_ops.timeline(doc, deps=False)`, the whole design, to read one
    name. `_refresh_fields` (`hole_ui.py:785-790`) -> `_ref_text(spot)` (`:1823-1838`) ->
    `display_name` again; Extents "To" adds a third (`hole.py:1172`). Hardware's `_place_hole` ->
    `hole.apply` does it once per hole per change.
  - `_make_draggers` (`hole_ui.py:1566`): `self.base.Shape.BoundBox` every preview, for a size
    that depends only on the base.
- Cost (measured): `Volume` 28-30 ms (206 faces), 149-162 ms (1,006), 434-498 ms (3,006)
  (`vol_bench.out`), so 56 ms / 0.3 s / 0.9 s per Hole preview. Hardware with 35 holes on the
  1,006-face plate: 70 x ~0.155 s = ~10.9 s per change (computed from the measured integral, not
  timed end to end). `timeline(deps=False)` on a 111-step body: 11.2-14.7 ms
  (`.fission180-cache/quest-native/sweep/s15/timeline_bench.out`), 2-3 per preview. Part box:
  0.9 ms / 4.4 ms / 14-16 ms (`ops_bench.out`, sweep 01's `faces_bench.out`).
- Fix (same answers):
  1. `shape_checks.volume(shape)`: the `is_valid` memo pattern (`shape_checks.py:14-30`: key
     `(hashCode, ShapeType)`, confirmed with `isSame`, last few kept) and use it in `hole.misses`.
     The base's volume is then computed once per dialog, each result's once (also at OK), and
     Hardware's chain N+1 times instead of 2N.
  2. `HolePanel` remembers `_ref_text` per `(obj.Name, obj.Label)` for the dialog's life (the
     feature a hole sits on keeps its timeline name while the dialog is open), and `hole.apply`
     takes `sync=True`; the Hole dialog passes `sync=False` after its first apply unless
     `hole.Label` changed since (the helper sketch's name only follows the hole's name).
  3. Keep the handle size per base (`self.base.Name`, its shape's `hashCode`).
- Saving: per Hole preview 28 ms / 155 ms / 0.45 s of integrals (the base half), plus the result
  volume at OK; 12-30 ms of timeline; Hardware with N holes: N-1 integrals per change.
- Risk: low for 1 and 3 (pure memos). 2: a hole renamed by the person while the dialog is open
  (only through the timeline's rename, which closes the dialog first) - check.
- Test: `hole.py`, `hole_qa.py`, `hole_qa_more.py`, `hole_qa_part.py`, `book_modifyc_hole_drag.py`
  (the "misses the part" message after dragging off the face), `hole_edges.py`, `hole_sketch.py`,
  the hardware scenarios of S06-01, `Fission180Tests/unit/test_hole_drag_step.py`.
- **Verification (2026-12-14): confirmed.** `hole.misses` (`hole.py:1650-1659`) runs from
  `problem()` after every preview recompute (`hole_ui.py:1434-1457`, `:1517-1528`) and again at OK
  (`:1768`); Hardware's `problem()` (`hardware_ui.py:872-884`) loops over `holes_of`, which lists the
  first hole then the further ones (`hardware.py:243-248`), the order the chain is built in, so a
  `shape_checks`-style memo of 8 entries gives N+1 integrals. `hashCode` is stable across reads
  (`vol_bench.out`). Timeline reads: `apply` -> `sync_label` -> `display_name` (`hole.py:228-251`,
  `:1580`), `_refresh_fields` -> `_ref_text` (`hole_ui.py:790`, `:1823-1838`), To (`hole.py:1172`).
  Fix 2's label sync must be decided per target: a face clicked on another body drops the hole and
  makes a new one (`hole_ui.py:962-972`, `:990`), which is a "first apply" again. Volume memos
  are safe.

### S06-03 The hover ghost keeps up to 40 ghost meshes and never lets go of them (ram; per event, kept)

- When: hovering the browser rows of hidden bodies, components and mesh bodies
  (`browser_ui.py:1856-1875` `_entered` -> `hover_ghost.show`, `:1873`). The ghost cache stays for
  the session.
- Evidence: `hover_ghost.py:25-26` `_CACHE` with `_LIMIT = 40`; `_ghost_of` (`:167-201`) refs every
  built Coin node into it (`:187`); `forget()` (`:257-264`) exists but nothing calls it (grep: no
  caller in `fission180/` or the tests), so ghosts of a closed design stay until 40 newer ones push
  them out. The ghost is tessellated at `DEFLECTION = 0.002` x the diagonal (`:23`, `:104-110`),
  which on the test plate is finer than the 3D view's own default (1.13 mm against ~1.34 mm).
- Cost (measured, `ghost_bench_plates.out`): plate with 200 holes: 44,808 points, 90,412 triangles,
  2.0 MB in Coin by count (12 bytes a point, 16 a triangle), 4.3 MB of RSS after building it;
  1,000 holes: 224,008 points, 452,012 triangles, 9.9 MB by count (about 20 MB at the measured
  ratio). 40 kept: from tens of MB (small parts) to several hundred MB (big hidden parts, guess).
  Building one (a miss) meshes a fresh copy: 2.3-2.65 s (206 faces) and 28-30 s (1,006 faces)
  (`mesh_time.out`).
- Fix (same picture):
  1. Release on close: an `App` document observer in `hover_ghost` (`slotDeletedDocument` ->
     `forget(doc.Name)`), as the module's own `forget` intends.
  2. Bound the cache by size, not only by count: keep the sum of `coordIndex` lengths under a
     budget (for example 4 M indices, ~16 MB) and drop the oldest first; a dropped ghost is built
     again on its next hover (slower, same picture).
  3. (Optional, look the same, numbers differ) build the copy with `shape.copy(True, True)`
     (copy the mesh too): when the body was meshed finely enough before, BRepMesh keeps it:
     0.17-0.22 s instead of 2.3-2.65 s on the 206-face plate (`mesh_time.out`). A finer kept mesh
     gives a ghost with more triangles: Luca decides.
- Saving: all ghost memory of closed designs; a bounded worst case instead of 40 big meshes.
- Risk: low (1, 2). 3 changes the triangle count of some ghosts.
- Test: `browser_ghost.py`, `browser_sketch_in_hidden_body.py`, `browser_opacity_hover.py`; a check
  that `_CACHE` is empty after closing the design.
- **Verification (2026-12-14): confirmed.** `_CACHE` keeps up to 40 ref'd Coin nodes
  (`hover_ghost.py:25-26`, `:187-201`); `forget` (`:257-264`) has no caller anywhere in
  `src/Mod/Fission180` (grep: only its definition). The nodes hold only Coin data (the key keeps no
  shape). The first-hover times in the outputs disagree (`mesh_time.out` 2.3-2.65 s; `ghost_bench_plates.out`
  miss 2.8-4.4 s, fresh-copy tessellation 0.27-3.5 s): seconds either way, noisy. Fixes 1-2 keep the
  picture; `bodies_gui.py:172-180` already forgets other per-document caches on close and is the
  natural place for `hover_ghost.forget(doc.Name)`.

### S06-04 The hover ghost copies the whole hidden body on every hover, also when its ghost is kept (cpu; per event)

- When: every browser row hover over a hidden body, component or mesh body (S06-03's path), also
  the second and later hovers of the same row.
- Evidence: `_ghost_of` (`hover_ghost.py:167-183`) calls `_placed(piece)` for every piece first;
  `_placed` (`:60-78`) reads `shape.Faces or shape.Solids` (`:74`, a list of every face) and makes
  `shape.copy()` (`:76`, a deep copy of the geometry) only to then build the key `("shape", name,
  hashCode, placement)` (`:78`), which is compared with the kept one at `:182`. A component copies
  every body in it (`_pieces`, `:81-101`).
- Cost (measured, `ghost_bench_plates.out`): `_placed` 7.5-9.1 ms (206 faces), 47.0-49.3 ms (1,006
  faces); a cache hit of `_ghost_of` 9.5-12.4 ms / 57.3-65.5 ms. Of that, `shape.Faces` 2.4 / 11.8-13.7
  ms, the copy 5.3 / 33-42 ms. Mesh bodies: `mesh.copy()` 0.2 ms for 32,512 facets, 76 bytes per
  facet of transient memory (`ghost_mesh.out`, `insert_bench.out`). Quest: 20-150 ms per hovered row
  of a big hidden part (guess), as the pointer sweeps the browser.
- Fix (same answers): make the key before the copy: `_placed` returns the key from
  `obj.getGlobalPlacement()`, `obj.Shape.hashCode()` and the name, and the copy (with its placement)
  is made only in `_build`, on a miss. Replace `shape.Faces or shape.Solids` by
  `shape.countElement("Face") or shape.Solids` (sweep 01 measured the count at 0.5 ms against 54 ms
  for the list on 3,006 faces). `placed_pieces` (`:113-121`, joints' limit ghosts) keeps the copy.
  Also in `_build` (`:154-156`): one comprehension for the index list (13-15 ms -> 9.5-10.6 ms on
  90k triangles, same list, `ghost_bench_plates.out`).
- Saving: 7.5-49 ms per hover on these plates -> well under 1 ms.
- Risk: none (same key, same node).
- Test: as S06-03.
- **Verification (2026-12-14): confirmed.** `_placed` copies before the cache compare
  (`hover_ghost.py:60-78`, `:173-183`), called per row entered (`browser_ui.py:1856-1875`, deduped
  only for the same row). `countElement` exists (`TopoShape.pyi:1010`). Same key, same node. A
  pre-existing nit the fix keeps: the key uses `hashCode` without keeping the shape, so after a
  recompute a new shape at a freed address could match an old key (stale ghost); S06-03's release
  on close narrows it.

### S06-05 follow.find measures the lost element again for every candidate (freeze; per operation)

- When: after a preview recompute of a pickpanel dialog (Shell, Draft, Scale ...) when a later step
  lost its face or edge (`pickpanel.py:523-535` -> `follow.repair` -> `find`), when Fission swaps
  FreeCAD's Thickness and its own shell (`shelling.py:860-893`: `find` for every reference of every
  dependent), and in the AI's shell / draft / modify ops (`ai/ops/shell_draft_ops.py:77`, `:131`,
  `:185`; `ai/ops/modify2_ops.py:137`; `ai/actions/timeline_actions.py:699`).
- Evidence: `follow.py:28-29` `_elements` builds `shape.Faces`, `shape.Edges` and `shape.Vertexes`
  to use one of them (a dict literal evaluates all three). `same()` (`:91-105`) computes
  `_size(a)` (the lost element's Area / Length, an integral) twice per candidate, then `_surface`
  and `_center` (another integral); the fuzzy pass (`:118-143`) reads `_surface(other)` up to three
  times per candidate (`_direction` calls it twice more).
- Cost (measured, `follow_proto.out`, 24 lookups of 6 faces and 6 edges, unmoved and moved 0.013 mm):
  206 faces: 2,735-2,783 ms total, 25-313 ms per lookup; 1,006 faces: 13.4-13.6 s total, 121-1,238
  ms per lookup. `_elements` alone: 20.5 ms against 3.4 ms for the one list (206 faces), 107 ms
  against 16.5 ms (1,006).
- Fix (same answers; prototype `find_fast2` in `follow_proto.py`): build only the list of the
  element's kind; work out the lost element's size, surface name, centre and direction once;
  check the surface name before the size (all are required, so the order does not change which
  candidate wins); keep each candidate's surface name from the first pass for the fuzzy pass.
- Saving: 2,783 -> 1,544 ms and 13,587 -> 7,745 ms on the 24 lookups (-43 to -45 %); same answer on
  all 48.
- Risk: none found (identical on 48 lookups); `same()` keeps its signature for its other callers.
- Test: `modify2_shell.py`, `fixsketch_shell_draft.py`, `limits_shell_draft.py`,
  `regress_presspull_shell.py`, `book_modifyb_draft.py`, `modify2_scale.py`; a headless test
  comparing `find` before / after on the three plates.
- **Verification (2026-12-14): confirmed.** `follow.py:28-29` evaluates all three lists; `same`
  calls `_size(a)` twice (`:100-101`); the fuzzy pass reads `_surface` up to 3 times per candidate.
  `repair` runs `find` only for broken / `?` references (`follow.py:224-279`), so once per lost
  reference per preview. `follow_proto.out`: same answers on 2 x 24 lookups, totals as stated. The
  only behaviour difference: today an exception from `_size` / `_center` of a candidate escapes
  `find` (no guard in `same`); checking the surface name first skips some such candidates.

### S06-06 Hole: every face / edge look-up scans the whole part, and a new hole walks the history twice (freeze; per operation)

- When: a face click (place or move the hole), an edge click (a reference), every reference change,
  each Hardware place (S06-01), and Extents "To".
- Evidence: `hole.base_face_at` (`hole.py:282-313`) reads `base.Shape.Faces` and every face's
  `BoundBox`; `earliest_face` (`:386-432`) calls it for each earlier step of the body until the face
  changes. `make_single` (`:769-784`) runs `earliest_face` twice: `_attach` (`:777` -> `:493`) and
  `set_position` (`:782` -> `:668`). `base_edge_like` (`:327-353`) builds every edge's vertex list
  (`:338`) before the cheap length test (`:339`) and reads `base.Shape.Edges` twice (`:337`,
  `:345`); `earliest_edge` (`:456-479`) repeats it per history step.
- Cost (measured, `ops_bench.out`, `hole_proto.out`): `base_face_at` 17.5-21.6 ms (206 faces),
  57-102 ms (1,006) per step; `base_edge_like` for the last edge 39-46 ms / 131-212 ms (the vertex
  lists alone 42-45 ms / 217-226 ms). A face made by the first step of a 30-step body: 30 x that per
  call, twice for a new hole (guess from the per-step numbers).
- Fix (same answers; prototyped in `hole_proto.py`): in `base_edge_like` test
  `abs(candidate.Length - edge.Length)` first and read `base.Shape.Edges` once; in `base_face_at`
  use `shape_checks.face_boxes(shape)` (the kept per-shape boxes, `shape_checks.py:33-50`; copy each
  box before `enlarge`); in `make_single` let `set_position` know the sketch was just attached to
  that face (or skip `_attach`'s `earliest_face` and let `set_position` attach).
- Saving: `base_edge_like` 39 -> 19 ms (206), 139 -> 91 ms (1,006); `base_face_at` on a second click
  on the same part 21.5 -> 11.8 ms, 57.8 -> 35.1 ms; one whole history walk per new hole.
- Risk: low (same answers on the prototyped cases); `face_boxes` keeps only the last 4 shapes: a
  long history walk does not hit it, a repeated click does.
- Test: `hole.py`, `hole_edges.py`, `hole_qa*.py`, `fixsketch_hole.py`, the hardware scenarios.
- **Verification (2026-12-14): confirmed.** `make_single` attaches (`hole.py:777` -> `:493`
  `earliest_face`) then `set_position` walks again (`:782` -> `:668`), finds the same face and does
  not re-attach. `base_edge_like` builds every vertex list before the length test (`:338-339`); the
  second `Edges` read (`:345`) only runs when the first loop found nothing. Length-first is safe on
  degenerate edges: `Length` of a cone apex / drill point / sphere pole edge is 0.0 without error
  (`v06/degen.out`). `face_boxes` boxes are shared (`shape_checks.py:37-52`): copy before
  `enlarge`, as the report says.

### S06-07 Home re-reads every design folder after every open / save even behind the design, and rebuilds every tile per key typed (cpu; per operation, per event)

- When: (a) every design opened or saved, and the last one closed: `_Watch` (`home_ui.py:1659-1681`)
  -> `record()` (`:147-159`) -> `refresh_soon()` (`:1594-1605`) -> `_refresh_now` (`:1608-1614`)
  refreshes the page whenever the Home tab exists, also behind a design (tabbed windows stay
  "visible": the idle study saw Home's banner timer fire with a design in front, E2-10); (b) every
  key typed in Home's search box (`:707` -> `show_rows`).
- Evidence: `refresh` (`:764-772`) -> `_collect` (`:774-839`): the recent list from disk,
  `_finish_unfinished_saves` (a folder walk, `:1421-1443`) and `core.walk` (`:843`, another walk)
  of every place, on the window's thread (network places too once their status is OK);
  `show_rows` (`:886-912`) deletes every row and makes every tile again, each with a new painted
  placeholder (`_tile_pixmap`, `:924`) and a new picture job (`_ask`, `:985-1000`, which reads
  `project_folder()`, `use_git()` and `all_places()` per tile); the new generation drops all earlier
  answers, so every picture is decoded and scaled again on the window's thread (`_answers`,
  `:1002-1047`, `:1020`).
- Cost (measured, `gui_probe6.json`, 120 designs in 6 folders on a local disk): `refresh` 47.9-73.3
  ms, `show_rows` 45.7-70.4 ms, then 113-141 ms of picture decoding on the window's thread over ~3 s;
  per save or per key. On the Quest the designs folder will usually be the NAS (W6): the walks
  become network I/O on the thread that draws the headset (not measured).
- Fix (same screen):
  1. `_refresh_now`: when Home is not the active tab, mark it stale; refresh in `_activated`
     (`:1819-1833`) when it becomes active (`show()` already refreshes, `:1567-1570`). The tests'
     readers (`items`, `item_for`, `loading`) run a pending refresh first.
  2. Search: wait 150 ms after the last key (a single-shot timer), then hide / show the existing
     tiles (`setHidden`) and the rows' sentences instead of rebuilding them.
  3. Read `project_folder()`, `use_git()` and the places once per `show_rows` and pass them in.
  4. Keep decoded tile pictures keyed by `(key, mtime, pinned, dim)` for the page's life (each
     ~70 KB, as the tiles already hold them).
- Saving: per save with Home behind: 48-73 ms + 113-141 ms of pictures (120 designs) -> 0; per key:
  the same -> a few ms.
- Risk: medium for 1 (a scenario that reads Home behind a design) and 2 (row sentences "Nothing
  here matches"); low for 3, 4.
- Test: `home_screen.py`, `home_tab_panels.py`, `book_shell_new_design.py`,
  `Fission180Tests/unit/test_home_core.py`; a count test: no `os.listdir` of the project folder while
  a design is saved with Home behind it.
- **Verification (2026-12-14): confirmed; fixes 1-2 change when / how rows are built.**
  `_refresh_now` refreshes whenever the Home sub-window exists (`home_ui.py:1532-1538`,
  `:1608-1614`); search -> `show_rows` per key (`:707`) rebuilds every row and tile (`:886-912`).
  `gui_probe6.json` holds refresh 62.5-73.3 ms, show_rows 53.9-70.4 ms and one picture pass of
  112.8 ms: the report's lower bounds (47.9 / 45.7 ms, 141 ms) are not in the saved file (an earlier
  run); same conclusion. Fixes 3-4 keep behaviour; fix 1 also has to treat a Home window visible
  but not active (sub-window MDI mode) as visible; fix 2 changes row sentences: run the named
  scenarios.

### S06-08 Fillet: the edge map is built twice when the command starts with a selection; the part's box once per arrow (freeze; per operation)

- When: F (Fillet / Chamfer) pressed with edges or faces selected; every pick change (arrows).
- Evidence: `start()` (`fillet_ui.py:3201-3243`) makes `blend.ShapeInfo(base.Shape)` (`:3228`) and
  `picks_from_selection` asks `info.pickable` (`:146`), which builds the edge -> faces map of the
  whole part (`blend.py:237-248`); the panel then makes its own `ShapeInfo` (`:505-506`) and
  `_start` asks `pickable` again (`:882`, `:896`), building the map a second time. `_update_arrows`
  reads `self.info.shape.BoundBox.DiagonalLength` inside the loop over arrows (`:1937`).
- Cost (measured, `ops_bench.out`): `ShapeInfo` + `pickable("Edge1")`: 64-70 ms (206 faces),
  315-341 ms (1,006 faces); the box 0.9 ms / 4.3-5.4 ms per arrow (one per set, one per radius
  point).
- Fix (same answers): `start()` passes its `info` to the panel (`panel_class(doc, refs=refs,
  info=info)`), which keeps it when its base is that same feature; read the box once before the
  loop in `_update_arrows`.
- Saving: 64-70 ms / 315-341 ms per F press with a selection; a box per extra arrow.
- Risk: none (the same `ShapeInfo` of the same shape; it is read-only).
- Test: `fillet.py`, `fillet_features.py`, `fillet2_sets.py`, `fillet2_variable.py`,
  `fillet_qa*.py`, `fix8_fillet_face_and_edges.py`, `Fission180Tests/unit/test_fillet_core.py`.
- **Verification (2026-12-14): confirmed.** `start()` builds `ShapeInfo` (`fillet_ui.py:3228`)
  and `pickable` builds the edge-face map (`blend.py:237-248`); the new panel builds another
  (`fillet_ui.py:505-506`, constructor also lists Edges and Faces, `blend.py:216-224`) and asks
  `pickable` again (`:896`). Base is `solid_base(body)` in both. The box is read per arrow
  (`:1937`). Safe when the panel checks it is the same base feature and shape (`isSame`).

### S06-09 The Joint / Align snap index keeps up to 16 old shapes alive, also after the design is closed (ram; per operation, kept)

- When: every shape hovered in Joint, Joint Origin, As-built Joint, Duplicate With Joints and Align
  makes an index (`joints.py:570-578` -> `hole_snaps.index_for`); kept for the session.
- Evidence: `hole_snaps.py:32-33` `_CACHE`, `_LIMIT = 16`; each `ShapeIndex` holds `self.shape`
  (`:185`), the same OpenCASCADE shape as the part (`_base`, `:47-57`), with the 3D view's mesh on
  its faces. `forget()` (`:78-80`) is called only by tests (`Fission180Tests/gui/scenarios/vex_robot.py:260`,
  `Fission180Tests/headless/vex_qa_check.py:909`). After a recompute or a close, the old shapes
  stay alive through the index (while the design is open the undo history also keeps old shapes;
  after a close only this cache does).
- Cost (estimate, not measured cleanly: RSS readings in `keep_bench.py` were swamped by allocator
  noise): BRep 0.7-2.2 MB (206 faces) and 4.6 MB (1,006 faces) measured on load; its view mesh at
  the default deviation ~45k points / 90k triangles (206 faces) ~2.9 MB by count; so ~3-5 MB per
  kept 206-face shape and ~20 MB per 1,006-face one; a VEX C-channel (1,970 faces) in between or
  above. Up to 16 kept.
- Fix (same answers): an `App` document observer that empties `_CACHE` on `slotDeletedDocument`
  (the next hover indexes again, lazily per element); optionally bound the cache by the kept shapes'
  face count as well as by number.
- Saving: tens to a few hundred MB after a VEX design is closed (estimate).
- Risk: low (an index is rebuilt on its next use).
- Test: `journey_vex.py`, `vex_robot.py`, `book_library2_joint_follows.py`,
  `Fission180Tests/headless/vex_qa_check.py`, `Fission180Tests/unit/test_hole_snaps_core.py`.
- **Verification (2026-12-14): confirmed (mechanism); the size is an estimate.** `_CACHE` of 16
  (`hole_snaps.py:32-33`), each index holds `Part.Shape(shape)` sharing the part's geometry
  (`:47-57`, `:185`); `forget` is called only from `Fission180Tests/gui/scenarios/vex_robot.py:260`
  and `Fission180Tests/headless/vex_qa_check.py:909` (grep). The MB per shape was not measured
  cleanly (the report says so). Rebuild on next use keeps answers.

### S06-10 Flat pattern: every face of the folded part is listed twice per bend corner (cpu; per operation)

- When: every recompute of a Flat Pattern (each change to its sheet-metal body while it exists).
- Evidence: `FlatPatternFeature.execute` (`flatpattern.py:172-216`) -> `with_corner_reliefs`
  (`:287-361`) -> for each corner pair `_bend_axis(folded, bends[i])` and `[j]` (`:318`) ->
  `folded.Faces[bend["face"] - 1]` (`:234`): the whole face list for one face. Also
  `ViewProviderFlatPattern.updateData` (`flatpattern_ui.py:281-297`) builds `obj.Shape.Edges` only
  to count it (`:290`).
- Cost (measured list costs, `ops_bench.out`): `shape.Faces` 3.4 ms (206 faces), 16.5 ms (1,006);
  2 per corner pair. A 400-face part with 12 corners: ~24 x 6.6 ms = ~0.16 s per recompute (guess
  from the per-face cost).
- Fix (same answers): `folded.getElement("Face%d" % bend["face"])` (or one `Faces` list per
  `with_corner_reliefs` call); `obj.Shape.countElement("Edge")` in `updateData`.
- Saving: as above, per flat-pattern recompute.
- Risk: none (same face, same count).
- Test: `flatpattern_corners.py`, `flatpattern_flange.py`, `flatpattern_tray.py`,
  `flatpattern_u_channel_dxf.py`, `Fission180Tests/unit/test_flatpattern_core.py`.
- **Verification (2026-12-14): confirmed, small.** `flatpattern.py:234` and `:318`,
  `flatpattern_ui.py:290` as stated. `getElement("FaceN")` uses the same element numbering as
  `Faces`; only an invalid `face` of 0 differs (`Faces[-1]` today, None after). The 0.16 s example
  is a guess; typical sheet-metal parts have far fewer faces.

### S06-11 Gear: the tooth outline is rebuilt on every preview, also when only the thickness changed (cpu; per operation)

- When: every Gear preview: dragging or typing the thickness, toggling Symmetric.
- Evidence: `gear._update` (`gear.py:249-283`) always calls `profile.recompute()` (`:268`);
  FreeCAD runs `execute` unconditionally there (`src/App/Document.cpp:3065-3082` ->
  `_recomputeFeature`, `:3008-3021`), so `GearProfile.execute` (`gear.py:112-118`) checks the
  options and builds every tooth's edges (`loop_wire`, `:136-155`) although `_set_profile`
  (`:299-308`) changed nothing.
- Cost (measured, `ops_bench.out`): `gear_core.check` 0.7-2.0 ms (24 teeth), 1.7-6.3 ms (100),
  5.8-10.4 ms (400); `loop_wire` of the outline 6.5-7.6 ms (24), 23-31 ms (100), 209-263 ms (400).
- Fix (same answers): make `_set` return whether it wrote; recompute the profile only when a
  profile property, its support or its attachment offset changed, or it is touched
  (`"Touched" in profile.State`); the document recompute that follows rebuilds the Pad as now.
- Saving: 7.6-263 ms per thickness preview.
- Risk: low (the Pad still recomputes; the profile is unchanged).
- Test: `gear_spur.py`, `gear_types.py`, `gear_refuse.py`, `book_modify_gear.py`,
  `Fission180Tests/unit/test_gear_core.py`.
- **Verification (2026-12-14): confirmed.** `profile.recompute()` (`gear.py:268`) ->
  `DocumentObjectPy::recompute` (`src/App/DocumentObjectPyImp.cpp:438-452`) ->
  `Document::recomputeFeature` (`src/App/Document.cpp:3065-3082`) -> `_recomputeFeature`
  (`:3008-3021`): no touched check. A recompute error is not raised by `recompute()` (it returns a
  flag), so skipping it when nothing changed hides nothing; the document recompute after the
  preview still runs a touched profile and its dependents.

### S06-12 Insert Mesh keeps an unused full copy of the mesh; Canvas decodes the whole picture to read its size (ram; per operation)

- When: while the Insert Mesh dialog is open for a new mesh; each Insert Canvas.
- Evidence: `InsertMeshPanel.__init__` (`insert_ui.py:632-637`) keeps `self.obj.Mesh.copy()` in
  `_restore`; the copy is used only when editing (`reject`, `:843-849`; `reset` uses items 2-3 only,
  `:736-739`). `_describe` (`:671-684`) makes another full copy (`insert.kernel_copy`) for counts and
  size. `image_pixels` (`:1399-1403`) loads the whole image (`QtGui.QImage(path)`) to read its width
  and height.
- Cost (measured, `insert_bench.out`): 76 bytes per facet per copy (9.5 MB for 130,560 facets,
  ~73 MB for a 1 M-facet scan); `_describe` 68-72 ms for 130,560 facets. A 4000 x 3000 photo decodes
  to 48 MB (by size: 4 bytes a pixel).
- Fix (same answers): keep the mesh copy only when `feature is not None` (editing); in `_describe`
  read counts and `isSolid()` from `self.obj.Mesh` and only the size from a kernel copy (or keep that
  copy for the dialog until Unit / Flip changes it); `image_pixels`: `QtGui.QImageReader(path).size()`
  (reads the header; the same width and height, neither applies EXIF orientation by default).
- Saving: one whole mesh for the dialog's life; one transient copy per Unit / Flip change; a full
  picture decode per canvas.
- Risk: none.
- Test: `insert_mesh.py`, `mesh_edit_reopen.py`, `insert_canvas.py`, `insert_reopen.py`,
  `Fission180Tests/unit/test_insert_core.py`.
- **Verification (2026-12-14): confirmed for the kept copy and the picture; the `_describe` part
  saves nothing as written, and one more kept mesh was missed.** `_restore[0]` is read only in
  `reject` when editing (`insert_ui.py:632-637`, `:843-849`). Missed: `self.source = (path, mesh)`
  (`insert_ui.py:620-626`) keeps the file's whole mesh for the dialog's life of a new insert, used
  only at OK by `export_report.mesh_import_facts` (`export_report.py:772-788`: open edges,
  orientation, pieces, all unchanged by scale / flip / placement, so they can be read from
  `obj.Mesh`): another 76 bytes per facet. `_describe`: the size still needs the kernel copy, and
  the 68-72 ms is the topology check (`isSolid`), not the 1 ms copy (`insert_bench.out`).
  `image_pixels`: on Qt 6.8.3 `QImage(path)` and `QImageReader(path).size()` both give 40 x 20 for
  a JPEG tagged Rotate90 (`v06/exif_test.out`); but a file with a valid header and a broken body is
  refused today ("The image could not be read") and would pass the header read: keep a fallback
  (`QImageReader.canRead()` and a valid size, else decode).

### S06-13 Two more polls not in E2-05: Measure's labels (20 per second) and the Insert SVG / DXF / Canvas manipulator (4 per second) (battery; idle)

- When: while Measure shows a distance label; while Insert SVG, Insert DXF or Insert Canvas is open.
- Evidence: `handles3d.Overlay` `POLL_MS = 50` (`handles3d.py:808`), started by every `label()`
  (`:846-854`, `_poll_on` `:863-871`), `_poll` (`:873-889`) places every label again;
  `insert_ui._PlaneHandles` camera timer every 250 ms (`insert_ui.py:385-387`, started `:500-501`),
  which rebuilds all four handles after any camera change (`:403-412`), each of them with its own 30
  ms poll (`taskui.ArrowDragger`, `extrude_ui.AngleDragger`). The idle study's E2-05 lists
  `handles3d.py:255` and `hole_ui.py:70` but not these two.
- Cost (measured, `gui_probe6.json`): with a `LinearHandle`, an `Overlay` label and a hole
  `PointDragger` open, timer events rose from 397 to 634 per 5 s (+47 wake-ups/s); per idle poll
  0.06-0.18 ms (a handle with a value box: `follow_box` 0.13-0.18 ms), a handle's hover hit test on
  each mouse move 0.05 ms.
- Fix: as E2-05: subscribe the label placement and the manipulator rebuild to the shared
  camera-change notice instead of their timers (same placement: they react to the same camera
  values).
- Saving: 20 + 4 wake-ups/s (plus 4 x 33/s of the rebuilt handles' polls, E2-05's part).
- Risk: medium, as E2-05 (a view swap must still reach them).
- Test: `inspect_measure.py`, `measure_markers.py`, `regress_look_measure_tabs.py`,
  `insert_svg.py`, `insert_dxf.py`, `insert_canvas.py`, `check_waits.py`.
- **Verification (2026-12-14): confirmed.** `Overlay.POLL_MS = 50` (`handles3d.py:808`),
  started by `label` (`:846-871`), used by Measure (`measure_ui.py:202`, `:412`); `_PlaneHandles`
  250 ms camera timer (`insert_ui.py:385-387`, `:500-501`). `idle.md` E2-05 lists `handles3d.py:255`
  and `hole_ui.py:70`, not these two. The fix depends on E2-05's camera notice, not built yet: its
  behaviour equality (view swap, resize) is not proven.

### S06-14 Hardware builds each part's solid twice per change, and identical parts are rebuilt from scratch (cpu; per operation)

- When: every Hardware change (`mark_threads` in `make` / `update`); every recompute of a Hardware
  step (its `execute`).
- Evidence: `mark_threads` (`hardware.py:142-158`) -> `cosmetic_threads` (`:90-130`) ->
  `hardware_shapes.raw_solid(o)` (`:104`) only to find the thread's face; the step's `execute`
  (`:181-186`) -> `solid` (`:70-79`) -> `hardware_shapes.solid` (`hardware_shapes.py:323-329`) builds
  it again, then copies it (`hardware.py:72`). Nothing is shared between steps with the same options.
- Cost (measured, `ops_bench.out`): M5 x 20 socket head: `raw_solid` 15.6-21.1 ms,
  `cosmetic_threads` 17.8-22.1 ms; modeled thread: `solid` 3.3-3.5 s (90 faces), its copy 6-13 ms.
- Fix (same answers): keep the last few `raw_solid` / `solid` results keyed by the frozen checked
  options (`value_limits.frozen`-style), handing out `copy()`s (the caller transforms in place).
- Saving: one boolean build per change (16-21 ms); 3.3 s per further identical modeled-thread screw
  when several Hardware steps recompute together.
- Risk: low (pure function of the options; copies handed out).
- Test: `hardware_insert.py`, `book_hardware_*.py`, `Fission180Tests/unit/test_hardware_core.py`,
  the golden models with hardware.
- **Verification (2026-12-14): confirmed, and the modeled-thread case is more frequent than
  stated.** `mark_threads` -> `raw_solid` (`hardware.py:104`) and `execute` -> `solid` ->
  `raw_solid` again (`hardware_shapes.py:323-329`). The step is re-executed by every change of its
  hidden options property (`_save_meta`, `hardware.py:205-208`; the property has attribute 4,
  hidden, and a change of such a property leaves the object Touched: `v06/touch_test.out`), and
  that property also stores the picks and their holes (`hardware.py:671`, `:596`, saved at `:694`). So with Modeled
  threads every extra hole clicked or Select Similar rebuilds the same threaded solid
  (3.3-3.5 s on the sandbox, `ops_bench.out`); a memo by checked options removes it. Copies handed
  out keep `thread.build` from changing the kept solid.

## Checked and not reported

- `fillet_ui.py` per drag step (`_dragged`, `:1539-1574`): `_hold` -> `_limit_key` and
  `_show_live` -> `_live_key_now` each `copy.deepcopy` the small settings dict and freeze the picks
  (`value_limits.make_key`, `value_limits.py:418-452`); not measured (guess: tens of microseconds).
  `_display_set` / `_process_selection` use list membership (quadratic in picks + chains); fine for
  realistic picks. `_Gate.allow` runs per preselection change with a few C++ reads.
- `grid_ui.py:346-372` `_tick`: 0.15-0.17 ms per tick, 4 per second (measured, `gui_probe6.json`):
  already E2-05. `draw` rebuilds the grid only when the zoom step or the snapped centre changes.
- `handle_look.PixelScale.update` is a no-op whenever FreeCAD's `SoShapeScale` exists (always in
  FreeCAD 1.1); `_pixel_ratio` and `_gl_widget` are cached. `handles3d.PointDots._moved` projects
  every dot per mouse move; its users show few dots.
- `hole_snaps`: the index is built once per shape and each element's snaps once (sweep 07 checked
  the CPU side); only the retention (S06-09) is reported.
- `hole_common.Gate`, `hole_ui.allow`, `hardware_ui.allow`: per preselection change, a few C++ reads.
- Insert SVG / DXF drag step (`insert_ui.py:1302-1329`): 3.5-4.1 ms (200 curves), 27.6-40.5 ms (1,000
  curves) for transform + delete + add + Block; the preview's sketch recompute that follows
  (24-26 ms / 219-261 ms) is needed (measured, `insert_bench.out`).
- Insert Mesh `placed_bounds` per field change: 1.3-1.4 ms for 130,560 facets (`insert_bench.out`).
- `hardware_catalog_ui.py:99-102`: the Downloads folder listed every 2 s while that dialog is open
  (one `scandir`); a `QFileSystemWatcher` would do, but it is 0.5 wake-ups/s in a rare dialog.
- `hardware_core.search` per key: about 40 standards with small regexes (not measured, guess < 1 ms).
- `home_core.load_thumbnail` lists the picture cache folder on every cache miss (worker thread, not
  the window's).
- `home_notices_ui`, `home_update_ui`: refresh on show / on an update notice only.
  `freecad_tools_ui`: `findChild` on a workbench switch only. `inline_edit`: a filter on its own
  field. `increments.linear`: two parameter reads per drag step.
- `fonts.py`: scanned once per session with a stat cache (`text.py:113-129`); a font's character map
  is read only when it lays text out.
- `flatpattern.folded_shape` (`flatpattern.py:389-402`) deep-copies the folded shape per recompute;
  whether `sheetmetal_unfold.unfold` can take the shape without it was not checked (it transforms
  shapes internally), so not reported. `flatpattern_drawing.refresh` parses `BendsJson` per note per
  drawing refresh (small).
- `gear_core.max_fillet` (30 outline evaluations) runs only to word a refusal.
- `insert.solid_from_mesh` (Convert Mesh) was already made fast in wave 8.

## Notes for other workstreams

- W1 / GPU: an Insert Canvas picture goes to Coin at full resolution (FreeCAD's image plane); a
  4000 x 3000 photo is a 48 MB texture in the headset's shared memory. Downscaling to the screen's
  need is a visual change: Luca's call.
- W5 (VR): the hover ghost (S06-03/04) and Home (S06-07) are reached from the VR pointer through
  the same Qt events; the per-hover copy is paid for every browser row the laser crosses.
- The hover ghost's `DEFLECTION = 0.002` is finer than the 3D view's own default on the test plate
  (1.13 mm against ~1.34 mm), so a ghost has at least as many triangles as the body would when
  shown: a coarser ghost would cut S06-03's memory and the 2-30 s first hover, but changes the look.
- W6 (NAS): Home's folder walks (S06-07) run on the window's thread whenever a NAS place answers.
- Sandbox: freecadcmd runs that meshed the 1,006-face plate a second time were killed (exit 137);
  repeat those numbers on a quieter machine if they matter.

## Files read (40)

Read closely (every function; per-event and per-preview paths traced to their callers):
`fillet_ui.py`, `hover_ghost.py`, `handles3d.py`, `handle_look.py`, `grid_ui.py`, `home_ui.py`,
`home_core.py`, `hole.py`, `hole_ui.py`, `hole_common.py`, `hole_snaps.py`, `hardware.py`,
`hardware_place.py`, `hardware_shapes.py`, `hardware_ui.py`, `follow.py`, `flatpattern.py`,
`gear.py`, `gear_ui.py`, `insert.py` (meshes, curves, canvas), `insert_ui.py` (plane handles, Insert
Mesh, Insert SVG / DXF, Canvas), `increments.py`, `inline_edit.py`, `home_notices_ui.py`,
`home_update_ui.py`, `freecad_tools_ui.py`, `fonts.py`, `hardware_catalog.py`,
`hardware_catalog_ui.py`, `handle_look_core.py`.

Read for structure, then every loop, shape read, recompute and timer: `flatpattern_core.py`,
`flatpattern_drawing.py`, `flatpattern_drawing_ui.py`, `flatpattern_dxf.py`, `flatpattern_ui.py`,
`gear_core.py`, `hardware_core.py` (tables, `check`, `search`, `dome_socket`), `hardware_tables.py`
(static tables), `hole_snaps_core.py`, `hole_tables.py` (static tables).

Opened outside the chunk to establish when code runs or what it costs (not audited): `blend.py`
(`ShapeInfo`, `_edge_key`), `value_limits.py` (`frozen`, `make_key`, `Limiter`), `design_units.py`,
`browser_core.py` (`length_text`), `shape_checks.py`, `fillet_sets.py` (`full_round_size`),
`browser_ui.py` (`_entered`, hover), `joints.py` (snap index, document observer), `pickpanel.py`
(`follow_later`), `shelling.py` (`_renamer`), `timeline_ops.py` (`timeline`), `doc_epoch.py`,
`sheetmetal_unfold.py` (`unfold`), `taskui.py` (`BoxCarrier.follow_box`, `ValueBoxes`,
`PollOnMove`), `drag_guard.py`, `locations_ui.py`, `versions.py` (`list_folder`,
`thumbnail_bytes`), `versions_ui.py` (`project_folder`), `text.py` (`catalog`), `bodies.py`
(`body_of`), `marker_core.py`, `src/App/Document.cpp` (`recomputeFeature`), and the reports
`docs/fission180/quest-native/efficiency/idle.md`, `startup.md`, `sweep-01.md`, `sweep-03.md`,
`sweep-10.md`, `.fission180-cache/quest-native/sweep/s15/timeline_bench.out`.

## Verification (2026-12-14)

Adversarial check of every finding above (wave 1 rules: no source file changed, no git). In plain
words: all 14 problems are real and run as often as the report says. One proposed fix would
break Hardware in moved components as written (S06-01, part 2), and three fixes need a small
change or a fallback (S06-07, S06-12, S06-13). Two savings are bigger than the report says: a
Hardware part with Modeled threads rebuilds its whole threaded solid (3.3-3.5 s here) on every
extra hole clicked (S06-14), and Insert Mesh keeps a second unused copy of the mesh besides the one
reported (S06-12).

| id | verdict | fix keeps behaviour? | note |
|-|-|-|-|
| S06-01 | confirmed | no, as written | `obj.Shape` is read-only: dropping `copy()` makes `transformShape` raise `ReferenceError` for any body with a non-identity placement; use `transformed()` (0.02-0.13 ms vs 5.4-5.9 ms) |
| S06-02 | confirmed | yes | label-sync skip must be per hole object (a click on another body makes a new hole) |
| S06-03 | confirmed | yes | `forget` has no caller; hook it where `bodies_gui.py:172-180` forgets other caches |
| S06-04 | confirmed | yes | pre-existing: key by `hashCode` without the shape can match a freed address |
| S06-05 | confirmed | yes | differs only where `same()` raises today |
| S06-06 | confirmed | yes | `Length` of degenerate edges is 0.0, no error (`v06/degen.out`) |
| S06-07 | confirmed | no (fixes 1-2) | evidence numbers partly from an earlier run; Home visible but not active (sub-window mode) must still refresh |
| S06-08 | confirmed | yes | check same base and `isSame` shape before reusing `info` |
| S06-09 | confirmed (size estimated) | yes | |
| S06-10 | confirmed, small | yes | |
| S06-11 | confirmed | yes | |
| S06-12 | confirmed, plus a missed kept mesh | no (picture part) | `self.source` keeps the file's mesh too; `_describe` fix saves no copy; header-only read no longer refuses a broken picture |
| S06-13 | confirmed | not proven | depends on E2-05's camera notice (view swap, resize) |
| S06-14 | confirmed, under-stated | yes | hidden-property change touches the step: every pick change re-executes it |

Coverage: the "Files read" list names exactly the 40 files of chunk 6 in
`.fission180-cache/quest-native/sweep/chunks.json` (script comparison: none missing, none extra;
28,600 lines). Every `path:line` cited in the findings was opened and matches the code described.

What ran (sandbox: 4 shared x86_64 cores, FreeCAD 1.1.4 AppImage `freecadcmd`, Qt 6.8.3; scripts
and outputs in `.fission180-cache/quest-native/sweep/v06/`): `const_test.py` (the read-only
`obj.Shape`), `gs_test.py` (three ways to place the global shape on plate200: same faces and boxes,
times 3 runs each), `degen.py` (edge `Length` on cone apex, sphere poles, drill point),
`touch_test.py` (a hidden property change leaves the object Touched), `exif_test.py` (`QImage` and
`QImageReader.size()` on a JPEG tagged Rotate90: both 40 x 20). Not re-measured: the report's
timings (read from its saved outputs, which match except S06-07's lower bounds).
