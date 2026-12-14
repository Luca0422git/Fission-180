# Efficiency sweep, chunk 2 (ai/catalog ... animation_panels: 77 files, 29,621 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/` or `docs/`.

## For Luca, in plain words

This chunk is the AI side of Fission 180 (the chat, the AI tools, the documentation the AI reads),
the ANIMATION workspace, Align and the Center of Mass / Interference / surface analyses.

The worst problem is in **Animation, with trail lines on**. Working out the trail lines re-reads
every component of the design for every point of every line: 1.4 seconds for 20 trail lines on a
300-component test design here, so several seconds on the Quest. And it is worked out again
whenever the zoom changes, which a storyboard with a View (camera) action does on every frame of
playback: playback would crawl at well under one frame a second. The fix computes exactly the same
lines while reading only the components each line needs (S02-01).

Second is a **memory spike** that could get Fission 180 killed on the Quest: the Accessibility
analysis tests rays against the part's triangles in batches whose size does not depend on how many
triangles there are. With 20,000 triangles one batch needs 664 MB. Smaller batches give the same
answer with 45 MB, and even run faster (S02-02).

Third, **playback of an animation** reads the design many times per frame: it looks for the hidden
"Animation" object about six times and lists all components about four to five times for every
frame (30 a second). On a 300-component test design that alone is 7 to 22 ms per frame here,
before any drawing; the Quest has 33 ms per frame for everything. Remembering the answers until the
design really changes (Fission 180 already has a counter for that) removes almost all of it (S02-03).

Then come **freezes after each change**: a "Center of Mass of all visible bodies" makes a full copy
of every visible body and re-measures all of them after every recompute, undo or redo, even if only
one body changed (S02-04); and the AI's face/edge picker ("the edges of the top face") compares
every edge with every edge of the face: 1 second on a plate with 256 holes, 2.5 ms done the smart
way with the same answer (S02-05).

Then **things that run while you move**: zebra stripes are recomputed every 90 ms while the view
turns (in VR the view always turns), converting the whole mesh into another format each time:
three times less work if the converted mesh is kept (S02-06); the Auto Explode slider re-measures
every body for each slider step (26 ms per step, 3 ms with the same answer) (S02-07); dragging the
Transform Components arrows re-reads all components three times per mouse step (S02-08).

Last, smaller items: each AI tool call reads the whole design 7 or so times and rebuilds the
timeline up to 5 times (S02-09); the AI documentation search keeps 29 MB in memory, 9 MB of it
duplicate words (S02-10); the AI chat panel wakes up 20 times a second forever once it was opened,
even when closed (S02-11); and a few per-event and start-up costs (S02-12 to S02-19).

None of the fixes changes what you see or what gets built; each names the test that proves it.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average about 3.6 during the runs), no
GPU. FreeCAD 1.1.4 AppImage (`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd`) for
everything that needs FreeCAD; plain `python3` (numpy 2.5.3) for the pure modules
(`analysis_core.py`, `ai/docs_core.py`). Scripts: `.fission180-cache/quest-native/sweep/s02/`
(`m_anim.py`, `m_explode.py`, `m_scan.py`, `m_same.py`, `m_access.py`, `m_zebra.py`,
`m_docs.py`, `p_docs.py`, `p_docs2.py`, `m_import*.py`, `m_res.py`, `m_tools.py`, `m_sub.py`).
Times are medians of 3 to 20 runs (min and max given where they matter). Memory numbers are
`tracemalloc` peaks (Python-level allocations only; numpy buffers are traced). Quest numbers are
**guesses** (marked so): CPython and OpenCASCADE on the XR2 Gen 2 are expected several times slower
per core than this sandbox. "Counted by reading the code" means the number of calls comes from the
cited lines, not from a run.

Test designs (synthetic, built by the scripts): "robot": 300 App::Part components (one solid each),
600 App::FeaturePython "joints", 8,401 objects in all, a storyboard of 60 turning actions;
"explode": 300 components each with a PartDesign body (a cylinder); "scan": 6,000 objects (2,000
App::FeaturePython, 2,000 Part::Feature boxes, 2,000 App::Part); a 100 x 100 x 5 plate with 256
holes (262 faces, 780 edges).

Per-object costs measured on the "scan" design (`m_scan.py`), used below:

| what | cost (6,000 objects) |
|-|-|
| `doc.Objects` (the list alone) | 0.71 ms |
| `doc.Objects` scan reading `TypeId` | 10.9 ms |
| `doc.Objects` scan reading `Fission180Type` (getattr) | 16.2 ms |
| same + `isAttachedToDocument()` (`analysis.of_kind`) | 14.8 ms |
| `doc.findObjects("App::FeaturePython")` (2,000) + TypeId + getattr | 1.57 ms |
| `components.list_components` (2,000 App::Part, sorted by ID) | 3.5 ms |
| `obj.Shape` / `obj.Shape.BoundBox` (a box) | 4 us / 16 us each |

## Findings (ranked by expected saving on the Quest)

### S02-01 Trail lines re-read the whole design for every point (freeze; per frame in playback with View actions)

- When: `animation.trail_lines` runs when the overlay of the ANIMATION view is redrawn with any
  trail line on (`animation_view.py:280`), and whenever the overlay key changes. The key includes
  the camera zoom (`animation_view.py:263`), so it runs on every zoom step, and on **every frame**
  of a playback whose storyboard animates the camera (View actions: `animation_view.py:89` draws the
  overlay, `:94` then moves the camera, so the next frame's key differs). Also Drawing's Exploded
  View (`drawing_exploded.py:21,185`).
- Evidence: `animation.py:838-867`. For each trailed component, for each of its transform actions,
  for each of up to 13 samples (`steps=12` for a turn, `:859`), it calls
  `global_of(doc, placements_of(doc, board, at))` (`:863`): `placements_of` lists every component
  (`movables`, `:264`) and computes every component's placement (`:258-270`), `global_of` resolves
  every component's global placement through `container_of` (`:279-296`); only `world[comp.Name]`
  is used (`:864`). `component(doc, name)` is also looked up twice per name (`:842`, `:848`, `:853`).
- Cost (measured, `m_anim.py`): 20 trailed components with one turning action each on the "robot"
  design: **1,434 ms** median (1,424 to 1,480) per call. `global_of` alone 5.2 to 9.5 ms per call on
  300 components, `placements_of` 2.8 ms. Quest: several seconds per call (guess); in a playback
  with View actions that is per frame.
- Fix (same numbers): per trailed component take its chain once (`[comp] + components.ancestors(comp)`,
  the same `container_of` walk `global_of` does) and, per sample, compute only those placements with
  the same arithmetic as now: for each chain member outermost first,
  `own = App.Placement(c.Placement)` when its offset is missing or identity (1e-12), else
  `_placement(core.pose_mul(offset, _pose(c.Placement)))`; then
  `place = App.Placement(own)` for the outermost and `place = place.multiply(own)` going in, exactly
  as `global_of.resolve` does. Offsets from `core.offsets_at(board, at)` (or a variant that only
  walks actions whose target is in the chain: the `ordered()`/`fraction()`/`pose_mul` sequence per
  target is unchanged, so the poses are identical). Hoist `component(doc, name)` out of the loops.
  Separately (other chunk, `animation_view.py`): cache the trail polylines by `_trail_key` alone,
  since they do not depend on the zoom; only the callout dots do.
- Saving: from 260 full-design reads to 260 reads of 1 to 3 components: about 1.4 s to well under
  50 ms per call here (estimate from the measured parts: `offsets_at` 0.45 ms for 60 actions, a
  chain placement a few microseconds).
- Risk: low, if the multiplication order is kept (outermost first, `multiply`, not `*` with swapped
  operands).
- Test: a unit/headless test that builds nested components (two levels) with turning and moving
  actions and asserts the new `trail_lines` returns exactly the old one's points (`==` on vectors);
  the animation GUI scenarios with trails; Drawing's Exploded View golden tests.
- **Verification (2026-12-14): CONFIRMED, fix safe; the chain-limited offsets are required, not optional.**
  Re-run (`v02/v_trail.py`, freecadcmd): a 3-level design (390 App::Part components, 160 actions, 22 trails
  on low, middle and top components). Today's `trail_lines` **2,486 ms** median (2,477 to 2,696, n=3); the
  proposed chain-only version **42 ms** (34 to 53, n=5) when offsets are worked out only for the chain's
  targets, but **222 ms** (220 to 231) with the full `core.offsets_at` per sample (0.9 ms each x 260
  samples). Points bitwise equal (`(x, y, z) ==`) for t = None, 1.5, 2.7 and 4.0, both variants. Chain
  members are always movables: `container_of` stops only at an exact `App::Part`
  (`components.py:105-111`), the same type `movables` lists (`components.py:92-95`). Nuance on "every
  frame": the overlay key changes only when the camera's `height` (orthographic) or `focalDistance`
  (perspective) moves by 0.001 or more (`animation_view.py:302-309`); a View action that only orbits at a
  fixed distance leaves the key unchanged.

### S02-02 Accessibility analysis can allocate 664 MB at once (RAM; per analysis recompute)

- When: an Accessibility analysis is made or recomputed (`surface_analysis.py:784`
  `core.reachable_points(m.points, m.normals, directions, triangles)`, triangles = the whole body
  at display tolerance, `surface_analysis.py:686-697`).
- Evidence: `analysis_core.py:342-379` `_reachable_numpy(..., chunk=256)`: per batch it builds
  `(chunk, T, 3)` float64 arrays `s`, `q` and their products (`:363-367`); with a fixed chunk of
  256 points the batch grows with the triangle count T. `reachable_points` (`:316-331`) uses that
  default. The AI tool's version already limits the work by grouping points in columns
  (`ai/actions/analysis_actions.py:549-593`, "the same rays, a fraction of the work", `:552`), the
  dialog's does not.
- Cost (measured, `m_access.py`, T = 20,000 triangles, 2,000 points): chunk 256: **peak 664 MB**,
  7.0 s; chunk 16: peak 45 MB, 4.8 s; results identical (`a == b` for chunk 256 vs 100, two
  directions). On the Quest (8 GB shared with the GPU and the OS) a 0.7 GB spike risks the low
  memory killer (guess); a bigger part (50,000 triangles) would need about 1.6 GB (scales with T).
- Fix (same answer): choose the batch from the triangle count, e.g.
  `chunk = max(1, min(256, PAIRS // max(1, len(T))))` with `PAIRS` about 300,000 point-triangle
  pairs (peak about 45 MB whatever the part). Better still, move the column grouping of
  `analysis_actions._reach` into `analysis_core.reachable_points` so the dialog gets it too (the
  mask there is conservative: a triangle outside a column's box, or entirely behind its points,
  cannot be hit with `t > lift`).
- Saving: about 620 MB of transient RAM per recompute on a 20k-triangle body, and about 30 % of
  the time (measured above); the column grouping saves most of the time on big parts (not measured
  here).
- Risk: none for the chunk size (pure batching); for the column grouping, prove equality.
- Test: unit test in `Fission180Tests/unit/` comparing `reachable_points` before/after on random
  meshes (several T, both directions, "Both Directions"); the surface-analysis GUI scenarios.
- **Verification (2026-12-14): CONFIRMED, fix safe (batch size).** Re-run (`v02/v_access.py`, plain
  numpy): T = 5,000 random triangles, 1,000 points, Both Directions: chunk 256 peak **86 MB** (0.74 s),
  chunk 60 (= 300,000 // T) **25 MB** (0.56 s), chunk 1 2 MB (0.91 s); the three answers identical. One
  `(256, T, 3)` float64 array is 31 MB at T = 5,000 and 123 MB at 20,000, so 664 MB at 20,000 fits when
  every point faces the direction (only facing points not reached yet enter a batch,
  `analysis_core.py:359-361`: the peak scales with that share and with T).

### S02-03 Animation playback looks for the same objects 6 + 4 times per frame (CPU; per frame)

- When: every playback frame (`animation_ui.py:52` `PLAY_MS = 33`) and every 150 ms idle tick of
  the workspace (`animation_ui.py:53`, `_tick` `:865-890`).
- Evidence (counted by reading the code): per `_play_tick` (`animation_ui.py:459-477`):
  `duration()` -> `board()` -> `current()` -> `storyboard_names()` -> `animation.storyboards()` ->
  `_raw()` -> `store()`; `board()`'s `_data_key()` -> `store()` + `movables()`
  (`animation_ui.py:296-313`); `set_playhead()` -> `current()` (`:143`); `refresh_view()` ->
  `board()` (`current` + `_data_key`) and `playhead()` -> `current()` (`:257-269`);
  `animation_view.show` -> `placements_of` (-> `movables`) and `movables` again
  (`animation_view.py:79-81`), `callout_points` -> `placements_of` + `global_of` when there are
  callouts (`animation.py:820-835`). That is about 6 `store()` and 4 to 5 `movables()` per frame.
  In my chunk: `animation.store` scans every App::FeaturePython and reads `Fission180Type` on each
  until it finds the store (`animation.py:73-81`), `_raw` then copies the whole storyboard JSON out
  of the property every time (`:184-189`), `movables` re-lists and sorts every component
  (`:104-107`, `components.py:78-95`).
- Cost (measured, `m_anim.py`, "robot" design, 300 components): `store()` 0.38 ms with 601
  FeaturePython objects, 2.6 ms with 3,001; `movables()` 0.55 ms; `placements_of` 2.8 ms. The
  per-frame share (6 `storyboards`, 4 `movables`, 1 `placements_of`) is **7.4 ms** median (7.2 to
  14.4) with 601 FeaturePython objects and **22.4 ms** (20.3 to 44.7) with 3,001. Quest: a large part
  of the 33 ms frame, before Coin draws anything (guess).
- Fix (same answers): `doc_epoch` already counts every document change (`doc_epoch.py:29-31` and `:63-95`,
  `bump` on created / deleted / changed / recomputed objects, undo / redo, documents opened and
  closed); playback changes only Coin nodes and view transforms (`animation_view.py:163-200`),
  so the count stays still while it plays. Cache, keyed by `(doc.Name, doc_epoch.value())` and only
  when `doc_epoch.installed()` (else today's code): the store object found by `store()`, the parsed
  data of `_raw()` (skip the property read when the key is unchanged), and the component list of
  `movables()` (return `list(cached)` so callers may change their copy). `write()` keeps popping
  `_CACHE`; its `setattr` bumps the counter anyway.
- Saving: about 6 ms of the 7.4 ms (or 19 ms of 22 ms) per frame here; the rest is
  `placements_of`'s own work. The 150 ms idle tick gets the same saving.
- Risk: low; correctness rests on `doc_epoch` seeing every change, which the browser and the
  timeline already rely on. A test that changes the store property and deletes / undeletes a
  component must see the new answer at once.
- Test: unit/headless test: store found, deleted (undo), recreated; a component added / deleted /
  undone between two calls; `animation` GUI scenarios (play, loop, View actions); the golden
  animation models.
- **Verification (2026-12-14): CONFIRMED, fix safe with one addition.** Counted again: `_play_tick`
  -> `duration` -> `board` -> `current` -> `storyboards` -> `_raw` -> `store` (1) and `_data_key`
  (store 2, movables 1); `set_playhead` -> `current` (3); `refresh_view` -> `board` (4, 5; movables 2) and
  `playhead` -> `current` (6); `show` -> `placements_of` (movables 3) and `movables` (4); callouts add 2
  more (`animation_ui.py:89-99,112-128,139-145,257-269,296-313,459-477`, `animation_view.py:79-81`).
  Corrections: (1) the 150 ms idle tick (`animation_ui.py:865-890`) does only 1 `store` + 1 `movables`, so
  it saves about 1 ms per tick, not "the same"; (2) the browser and timeline do not trust the counter
  alone: they re-read at least every 5 s (`doc_epoch.py:23,44-55`, "a flag FreeCAD sets without telling
  anyone"); what store / movables / `_raw` read (objects made, deleted, property values) all raise
  signals, so a pure epoch key is right here, but "as browser/timeline already do" overstates it;
  (3) `doc_epoch.install()` runs only from `timeline_ui.py:745` and `browser_ui.py:1403`: on a VR-only Quest
  build without them the cache would silently stay off. Install it from `animation_ui` too.

### S02-04 "Center of Mass of all visible bodies" copies and re-measures every body after every recompute (freeze; per operation)

- When: once any Center of Mass view provider has been attached in the session, its observer
  (`com_ui.py:61-85`) runs after **every recompute, undo and redo of any document** and every
  Visibility change of a body: `_follow_later` (`com_ui.py:47-58`) calls `analysis.of_kind`, and
  if the document has an "all visible bodies" analysis, `analysis.follow` runs 30 ms later.
- Evidence: `analysis.of_kind` scans `doc.Objects` reading `Fission180Type` and
  `isAttachedToDocument` on every object (`analysis.py:35-43`), also in documents without any
  analysis. `follow` (`analysis.py:231-254`) scans again, then `measure_com` (`:223-228`) ->
  `_targets` (`:140-152`) -> `section.clipped_objects` (another full scan, `section.py:94-113`) and,
  for every visible body, `solid_of` (`:53-64`) -> `bodies.global_shape(obj)` with its default
  `copy=True`, a deep copy of the body (`bodies.py:342-365`; "a copy of a part of 1700 faces took
  0.2 s", `bodies.py:350-351`), then `Volume` and `CenterOfMass` of every solid (`:112-119`).
- Cost: the `of_kind` scan alone is 14.8 ms per 6,000 objects (measured, `m_scan.py`) after every
  recompute even with no analysis in the design; with an all-bodies analysis on a 300-body design
  every recompute copies and integrates all 300 bodies (not measured; at the cited 0.2 s for a
  1,700-face copy this reaches seconds). Quest: several times that (guess).
- Fix (same numbers): (a) `of_kind`: `doc.findObjects("App::FeaturePython")` instead of
  `doc.Objects` (both analyses are `App::FeaturePython`, `analysis.py:456,464`; `findObjects` keeps
  document order): 14.8 ms -> about 1.6 ms (measured on the same design, fewer with fewer
  FeaturePython objects). (b) In `measure_com`, keep per body the per-solid `(Volume, CenterOfMass)`
  computed exactly as today, keyed by the body's `Shape` found again with `isSame` and its parent's
  global placement (`isSame`), holding a reference to the shape so its address is never reused
  (the pattern of `ai/geometry_facts.py:173-204`); recompute only bodies whose key changed, and
  keep summing in the same order so the result is bit-identical. Densities are still read every
  time (`density_of`, cheap).
- Saving: per recompute from "copy and integrate every body" to "the bodies that changed"
  (usually one); about 13 ms of pure scanning per recompute on a 6,000-object design even without
  analyses.
- Risk: low; cache eviction must drop bodies that are gone.
- Test: the Center of Mass unit/headless tests and golden models; a test that edits one body of
  three and checks the result equals a fresh `measure_com`; `com_ui` GUI scenarios.
- **Verification (2026-12-14): CONFIRMED (not timed end to end), fix safe.** The observer exists once a
  Center of Mass view provider attached (`com_ui.py:105-108`, `:89-97`) and calls `of_kind` (a full
  `doc.Objects` scan, `analysis.py:35-43`) after every recompute / undo / redo of any document
  (`com_ui.py:47-85`). Both kinds are made only as `App::FeaturePython` (`analysis.py:456,464`; no other
  maker in the tree). The cache key in (b) covers everything `global_shape` reads: `obj.Shape` (TShape and
  Location, `isSame`) and `parent.getGlobalPlacement()` (`bodies.py:352-365`). Not fixed by it:
  `section.clipped_objects` (`section.py:94-113`) still reads `Shape.Solids` of every loose Part::Feature
  on each recompute.

### S02-05 The AI's "edges on these faces" selector is quadratic: 1 s on a holed plate (freeze; per AI call)

- When: any AI tool call whose selector has `on_faces` / `not_on_faces` (fillet, chamfer, hole
  picks, query_geometry...).
- Evidence: `ai/ops/selectors.py:171-181`: `face_edges` are the edges of the picked faces, then
  `any(_same_edge(e, fe) for fe in face_edges)` for every edge of the shape: E x F_e `isSame` calls
  through Python. Also `shape.Edges` / `shape.Faces` are re-listed for every `any_of` branch
  (`:112-119`; 17.7 ms per `plate.Edges` on 780 edges, measured).
- Cost (measured, `m_same.py`, plate with 256 holes, 780 edges, top face with 260 edges): the
  `any(isSame)` loop **1,025 ms**; `{shape.findSubShape(fe)[1] for fe in face_edges}` then a set
  test: **2.5 ms**, same edges.
- Fix (same answer): `findSubShape` returns `("Edge", index)` from OpenCASCADE's own map, which
  matches with `IsSame` semantics (orientation ignored: checked, `m_sub.py`); keep
  `inside_ids = {i for t, i in (shape.findSubShape(fe) for fe in face_edges) if t == "Edge" and i > 0}`
  and filter `items` by `i in inside_ids`. Optionally list `shape.Edges` once per `select` and pass
  it down to `any_of` branches.
- Saving: about 1 s per selector on a VEX-like plate (400x here); scales with E x F_e.
- Risk: very low (index semantics checked equal on the test plate).
- Test: `Fission180Tests/unit/test_selectors*`, the headless AI tool runs (every tool once), the
  docs runner (every documented call); add a holed-plate selector test comparing old and new.
- **Verification (2026-12-14): CONFIRMED, fix safe.** Re-run (`v02/v_sel.py`): holed plate, 780 edges,
  top face 260 edges: `isSame` loop **893 ms**, `findSubShape` **23 ms** (listing `shape.Edges` included),
  same edges; `selectors.select` gives 260 on_faces / 256 not_on_faces circles. Old and new equal for every
  face and for all faces together on: a cylinder (seam edge), the same with a non-identity Placement, a
  sphere (degenerated edges), a torus, a box fused with a cylinder, a compound of two boxes, a revolved disc.
  FreeCAD's `findSubShape` looks the edge up in the shape cache's indexed map (IsSame), stripping the
  parent's location (`src/Mod/Part/App/TopoShapeCache.cpp:128-134`), and returns `(None, 0)` when not
  found (`src/Mod/Part/App/TopoShapePyImp.cpp:2581-2587`): the proposed filter handles both.

### S02-06 Zebra stripes convert the whole mesh to numpy every 90 ms while the view moves (CPU, battery; per frame of camera motion)

- When: every 90 ms while the camera moves with an unlocked Zebra analysis shown
  (`surface_analysis_ui.py:216-219` timer, `:226-246` `_tick` -> `restripe`). In VR the head
  always moves, so this runs continuously.
- Evidence: `analysis_core.py:382-410` `zebra_parameters` converts `points` and `normals` (Python
  lists of tuples, `surface_analysis_ui.py:780-788`) with `np.asarray` and normalises the normals on
  every call, and returns a Python list of floats (`:410`); the caller then builds a list of
  tuples and hands it to Coin (`surface_analysis_ui.py:790-791`). The mesh does not change between
  ticks; only the camera does.
- Cost (measured, `m_zebra.py`): 100,000 points: `zebra_parameters` 72 ms with lists, **29 ms**
  with arrays given (identical output); with the caller's tuple list 94 ms per tick. 400,000 points
  (`subdivide`'s limit, `analysis_core.py:477`): 400 ms vs 255 ms (583 ms with the tuples). So at
  100k points one tick already exceeds the 90 ms interval here; Quest several times more (guess).
- Fix (same values): let `zebra_parameters` take arrays (it already calls `np.asarray`, a no-op on
  an ndarray) and optionally return the ndarray; the caller (other chunk) keeps `P` and `N` as
  float64 arrays per stripes mesh (made once in `_stripes` / when the analysis recomputes) and,
  if pivy accepts it (to check), passes `np.column_stack((values * repeats, 0.5))` to
  `setValues`; else build the tuples from the array. Normalising N once is also possible (the sign
  flip stays per tick).
- Saving: about 60 % of the stripe work per tick (measured above), more with numpy output.
- Risk: low; float64 conversion of the same floats is exact (`identical=True` in the run).
- Test: `Fission180Tests/unit/test_analysis_core*` (zebra cases) with list and array inputs;
  the zebra GUI scenario.
- **Verification (2026-12-14): CONFIRMED for the desktop; the VR / Quest claim is REFUTED.** The tracker
  reads the desktop 3D view's camera (`surface_analysis_ui.py:189-197`, `:226-246`) and restripes only
  when it moved. VR draws with eye cameras of its own (`vr_scene.py:7`) and only swaps the view's camera
  inside a pick, restoring it with notifications off (`vr_pointer.py:112-128`). So head movement does not
  restripe: on the Quest (no desktop view) this costs about nothing today. The finding stands for a
  desktop orbit (numbers not re-run). If VR is ever made to restripe per eye pose, this fix becomes per
  frame there.

### S02-07 Auto Explode re-measures every body on every slider step (CPU; per event)

- When: every value of the Explosion Scale slider while it is dragged, and every Sequence / Trail
  change (`animation_panels.py:715`, `:741-743` -> `changed()` -> `:170-177` `preview()` ->
  `preview_board` `:750-761`).
- Evidence: `preview_board` deep-copies the board and calls `explode_plan` (`animation.py:592-606`)
  -> `placements_of` + `explode_groups` + `sibling_boxes` (`:526-534`) -> `local_box` for every
  component, which reads `body.Shape.BoundBox` of every body (`:482-506`). Only
  `core.explode_moves(boxes, scale)` and `explode_order` depend on the slider; the board used is
  the stored one (`self.board()`), unchanged while the dialog is open.
- Cost (measured, `m_explode.py`, 300 components with one cylinder body each): `explode_plan`
  **26.4 ms** per step (25.4 to 33.4), of which `sibling_boxes` 19.4 ms and the scale-dependent
  maths 1.9 ms. Real bodies have far more faces than a cylinder, so more (not measured). Quest:
  about 100 ms per slider step (guess).
- Fix (same plan): split `explode_plan` into `explode_boxes(doc, board, t, selected, levels)`
  (groups and their boxes) and a pure `plan_from(groups_boxes, scale)`; `ExplodePanel` computes the
  boxes once (per `self.at`, `self.roots`, `self.levels`) and only redoes the plan on slider moves.
- Saving: about 24 of 26 ms per slider step here (90 %).
- Risk: low (the same boxes; the dialog cancels on Undo: `preview.UndoCancels`,
  `animation_panels.py:109`).
- Test: unit test that `plan_from(explode_boxes(...), s) == explode_plan(..., s)` for several
  scales and levels; Auto Explode GUI scenarios; animation golden models.
- **Verification (2026-12-14): CONFIRMED (numbers not re-run), fix safe.** `explode_moves` and
  `explode_order` are pure and do not change `boxes` (`animation_core.py:1000-1044`); `self.at` is fixed
  when the dialog opens (`animation_panels.py:94`). Put the board (or `ui.board`'s object) in the cache
  key as well, though Undo cancels the dialog. Also: with Trail Line Visibility ticked, each slider step
  redraws through `animation_view.show` -> `trail_lines` (S02-01).

### S02-08 Transform Components recomputes the same centre three times per drag step (CPU; per event)

- When: every mouse step while a Transform Components arrow or turn handle is dragged
  (`animation_panels.py:643-652` `_dragged` -> `triad.set_center(self._triad_centre())` and
  `changed()` -> `preview_board` `:543-546` -> `apply_to` `:511-534`).
- Evidence: `_triad_centre` -> `centre()` (`:580-581`, `:498-509`): `placements_of` plus, per
  picked component, `global_centre` -> `local_box` (Shape.BoundBox of its bodies) and `global_of`
  over every component (`animation.py:546-553`); `apply_to` calls `centre()` again (`:520`) and
  `global_of(placements_of(board))` (`:521`) on a copy of the stored board before anything is
  recorded on it. None of these change during the dialog (the design is not touched; Undo cancels).
- Cost: from the measured parts on the 300-component design (`m_anim.py`): `placements_of` 2.8 ms,
  `global_of` 5.2 ms; per step with one pick about 3 x 8 ms = 24 ms plus the bodies' boxes
  (estimate, not timed end to end). Quest: about 0.1 s per drag step (guess).
- Fix (same values): cache in the panel `world` (`global_of(placements_of(self.board(), self.at))`)
  and the pre-move centre, keyed by `(tuple(c.Name for c in self.picks), self.pivot, self.at)`;
  drop them in `picks_changed` / `point_clicked`. `apply_to` and `centre` read the cache.
- Saving: about 24 ms per drag step on 300 components (estimate).
- Risk: low (same numbers from the same unchanged design).
- Test: Transform Components GUI scenarios (drag, typed values, Set Pivot, nested components).
- **Verification (2026-12-14): CONFIRMED (estimate only), fix safe.** `_dragged` works out `centre()` once
  per mouse event; the preview is coalesced by the 0 ms single-shot timer (`animation_panels.py:99-102`,
  `:157-160`), then `apply_to` does `centre()` and `global_of(placements_of)` again. With a pivot set,
  `centre()` is cheap. `self.at` is fixed (`:94`). At OK, `apply_to` runs on a freshly loaded board
  (`commit`, `:659-676`): it equals the cached one only because the design is unchanged; limit the cache
  to the preview, or key it on the board too.

### S02-09 Every AI tool call reads the whole design about 7 times and builds the timeline up to 5 times (CPU; per AI call)

- When: every AI tool call that changes the design (chat panel, MCP, command line).
- Evidence: `ai/executor.py:200-217` `state()` (called for every call, `:340`) scans `doc.Objects`
  twice (`TypeId`, then `Fission180Type`) and checks every body's solid, although
  `catalog.availability` reads only the tool's `needs` (`ai/catalog/__init__.py:366-378`; most
  tools need only "design"). `naming.snapshot` and `naming.made_since` scan again
  (`ai/naming.py:43-50`, `:88-95`; `:355`, `:380`). `Context.builder` -> `Builder.learn` scans every
  object reading Name, Label, TypeId (`ai/ops/core.py:85-99`), then two passes over the
  Name+Label dictionary (twice as many entries as objects) calling `isAttachedToDocument` and
  `TypeId` (`ai/executor.py:460-467`). `Context.new_id` scans twice more for Names and Labels
  (`:505-...`). `build()` builds `timeline_ops.timeline(doc)` (a full snapshot with dependencies,
  `timeline_ops.py:1057-1059`) in `_broken` (`:550`), `broke_text` (`:597`, `:663`) and
  `_marker_at_end` (`:602`, `:661`): 3 times per call, 5 with a size value (`limited`).
- Cost: one scan reading `TypeId` / `Fission180Type` is 10.9 / 16.2 ms per 6,000 objects
  (measured); about 7 scans plus 4 x 6,000 attribute reads is roughly 100 to 150 ms per call on a
  6,000-object design here (estimate from the measured per-scan cost, not timed end to end); a
  timeline read of a 120-step design was 30 ms (`doc_epoch.py:6`). Quest: about 0.5 s per call
  (guess).
- Fix (same answers): (a) compute only the `state` keys the tool's `needs` ask for (a lazy dict:
  "design" first; "solid" -> `bodies.solid_bodies`; "drawing" and "reference" through
  `doc.findObjects("TechDraw::DrawPage")` / the `Fission180Type` scan only when needed);
  (b) `Builder.learn`: one pass over `doc.Objects` reading each attribute once, and run the
  alive / sketch passes over unique objects, not over both keys; (c) `naming.snapshot` /
  `made_since` with `doc.findObjects("PartDesign::Body")` + `doc.findObjects("Sketcher::SketchObject")`
  (same set; `made_since` sorts by ID anyway); (d) build the timeline once after the steps and pass
  it to `broke_text` / `_marker_at_end` (same document state, so the same answers).
- Saving: most of the 100 to 150 ms scanning and 2 to 4 timeline builds per call on big designs.
- Risk: low; (a) must keep the exact refusal text order (`availability` checks needs in order).
- Test: headless AI tool runs (`run_tests.sh --only headless`), the speed benchmark
  (`--only speed`), the docs runner, golden models.
- **Verification (2026-12-14): CONFIRMED (estimate, not timed), fix safe with two conditions.**
  (1) Fix (d): the two timeline builds inside `_changed_nothing` (`executor.py:661,663`) run before
  `commitTransaction` and before the final `doc.recompute()` (`:586`); the ones at `:597,602` run after it.
  Share one timeline only within each phase (3 builds -> 2, 5 -> 3), never across that recompute (a
  step's error state can change there). (2) Fix (c): `naming._kind` tests a body by exact TypeId
  (`ai/naming.py:32-36`) while `findObjects` also returns derived types: keep a `TypeId ==` check, as
  `components.of_type` does (`components.py:78-89`).

### S02-10 The AI documentation index holds 29 MB, 9 MB of it duplicate words; every docs call stats 328 files (RAM; per AI docs call)

- When: the first `docs_search` (chat, MCP, command line) builds the index and keeps it for the
  session; `docs_core.library()` runs on every docs tool call, MCP resource read and at import of
  `ai/chat_core.py` (`:93`, the system prompt's index).
- Evidence: `ai/docs_core.py:262-272` `words()` stems every word occurrence again (`stem`,
  `:245-259`) and returns a new string object per occurrence; `_Unit` keeps them as dict keys
  (`:389-405`), so the 212,204 term entries hold 191,275 duplicate string objects (11,114 distinct
  words). `library()` (`:615-626`) recomputes `_signature` (`:438-450`): an `os.walk` and an
  `os.stat` of every document (328 files) and the golden folder, on every call.
- Cost (measured, `m_docs.py`, `p_docs.py`, `p_docs2.py`, plain Python): index build about 500 ms
  (497 to 573), **29.2 MB** traced; term-key strings 9.9 MB (0.6 MB if each word were stored once),
  dict overhead 5.9 MB, section bodies 3.3 MB, document texts 3.6 MB. `library()` on an already
  built library: **15.4 ms** per call (15.3 to 16.1).
- Fix (same index): memoise `words()` per raw word (`{word: tuple of search words}`, with
  `sys.intern`), so equal words are one object and `stem` runs once per distinct word. Measured:
  index identical (`terms`, `length`, `body`, `df` all equal), **20.4 MB** (-8.8 MB), build 406 to
  442 ms (-15 to -20 %). Optionally keep a section's body as (document, start, end) lines instead of
  a copy (-3.3 MB). For `library()`: check the signature at most once every few seconds (a
  documentation file edited during a session is then seen a few seconds later; installed builds
  never change them), or only in a source checkout.
- Saving: 8.8 MB RAM for the session after the first docs search; about 15 ms per docs call (more
  on Android storage: guess).
- Risk: none for the memo; the signature throttle is a small behaviour change (say so in its test).
- Test: `Fission180Tests/unit/test_docs_core*` and the docs runner; add a test that the memoised
  `words()` equals the old one on every document.
- **Verification (2026-12-14): CONFIRMED, numbers corrected.** Re-run (`v02/v_docs.py`, plain Python):
  memoised `words()` gives an identical index (2,661 units); memory held after the build 25.6 MB -> 19.0 MB
  (**-6.6 MB**, the 12,766-word memo included). `library()` on a built library: **1.9 ms** median (1.9 to
  2.3, n=10), not 15.4 ms: `m_docs.py` times it with tracemalloc running (re-run: 15.6 to 25 ms). So the
  signature throttle saves about 2 ms per docs call: not worth a behaviour change. The memo also serves
  later `snippet()` / query calls and grows with each new word: build-time only, or bounded.

### S02-11 The AI chat panel's 50 ms timer runs forever once the panel was opened (battery; idle)

- When: always, from the first time the AI panel is shown (`ai_panel_ui.py:356-373` makes the dock
  once; closing only hides it), whether a chat runs or not.
- Evidence: `ai/chat_ui.py:143-146` starts a 50 ms `QTimer` in `__init__`; nothing stops it
  (`grep timer.stop` finds none). `_drain` (`:358-388`) is only needed while a worker thread runs or
  its queues hold something.
- Cost: 20 wake-ups a second of the Qt event loop and Python for the whole session (CPU per tick
  small: two `queue.get_nowait` and a return; not measured); on a battery device it keeps the CPU
  from idling deeply (guess).
- Fix (same behaviour): start the timer in `send()` and `list_models()` (and keep it running while
  `self.worker` / `self._models_thread` is alive or either queue is not empty); in `_drain`, stop it
  when the worker is done and both queues are empty (after the "done" event).
- Saving: 20 wake-ups per second while idle.
- Risk: low; a test must check that "done", "models" and a tool call arriving late are still
  shown.
- Test: chat GUI scenarios (fake provider), `check_waits.py`; a unit test with a fake worker.
- **Verification (2026-12-14): CONFIRMED (by reading, not measured), fix safe.** Started at
  `ai/chat_ui.py:143-146`, no `stop` anywhere in the file. Everything the timer serves comes from the chat
  worker (`:329-344`), its tool calls (`_call_tool`, `:349`) or the models thread (`:450-453`), all started
  by `send()` / `list_models()`: starting the timer there and stopping it once those threads are done and
  both queues are empty loses nothing.

### S02-12 Align's snap hover measures the whole part's box on every hover update (CPU; per event)

- When: every hover update while Align is open (`joints_ui.py:48` `HOVER_MS = 30`, `:196-199`,
  `:279` `key = self._key(pick)`): up to 33 times a second while the mouse (or a VR ray) moves.
- Evidence: `align_ui.py:82-84` `_key` returns `tuple(ref.obj.Shape.BoundBox.Center)`: a Shape
  copy and a full `BRepBndLib` box of the body each time, only to notice that the preview moved the
  part.
- Cost: 16 us on a box (measured, `m_scan.py`); on a VEX-like plate with many faces and its display
  mesh the box walks every mesh node (not measured; estimated 1 to 2 ms, so a few % of a core while
  hovering, more on the Quest: guess).
- Fix (same snaps): key on `(ref.obj.Name, ref.element, doc_epoch.value())` when
  `doc_epoch.installed()` (any preview recompute moves the counter), else today's key. The
  candidates are recomputed from the same shape, so the same dots; note that it also refreshes them
  when a change keeps the box centre (today's key would keep stale dots then).
- Saving: one full bounding box per hover update.
- Risk: low (see the note: strictly more refreshes, never fewer).
- Test: Align GUI scenarios with snap dots (hover, Ctrl lock, Shift off, preview moved).
- **Verification (2026-12-14): CONFIRMED, small.** Measured (`v02/v_sel.py`): `Shape.BoundBox` of the
  780-edge holed plate **0.59 ms** median without a mesh, **0.98 ms** meshed at 0.05 mm: about 1 ms per
  hover update (the pick itself, `object_info`, likely costs more; not measured).

### S02-13 The streamed chat answer is re-parsed from its first word on every tick (CPU; per event)

- When: every 50 ms while an answer streams in.
- Evidence: `ai/chat_ui.py:229-247` `_render_live` selects the whole live paragraph and
  `insertHtml`s the whole escaped text again each tick, so a long answer costs O(length) per tick,
  O(length^2) per answer (Qt's HTML parser and layout each time).
- Cost: not measured (a 4,000-character answer over 20 s is about 400 re-parses of up to 4,000
  characters: estimate).
- Fix (same final text): keep how many characters of `text.strip()` are on screen; each tick insert
  only the new part with `QTextCursor.insertText` at the end (newlines as U+2028, which is what
  `<br>` becomes) in the paragraph's normal format; fall back to today's full re-render when the
  stripped text is not an extension of what is shown (it always is, as text only grows).
- Saving: per tick cost proportional to the new words, not the whole answer.
- Risk: medium-low (formatting must match exactly: bold "AI:" then plain text).
- Test: chat GUI scenario comparing `transcript.toHtml()` with today's for a streamed and a
  non-streamed answer.
- **Verification (2026-12-14): CONFIRMED cost; the fix as written is NOT safe.** Measured (`v02/v_html.py`,
  Qt offscreen, a shown 400 x 600 QTextEdit, events processed each tick): a 5,490-character answer in 458
  ticks: today **0.91 to 1.11 s** in all (about 4 ms per tick near the end), suffix insert 0.30 to 0.34 s.
  But `insertHtml` collapses white space and `insertText` does not: today `"  1. Sketch\n    code  here"`
  shows as `1. Sketch` / `code here`; the proposed code shows the spaces; tabs too (`a\tb` shows `a b`
  today). Lists and code in AI answers would look different. A safe fix must collapse white space exactly
  as Qt's HTML parser does, or keep the full render and only render less often.

### S02-14 After every AI call the AI panel and Home re-read config files, keys and the whole activity list (CPU; per AI call)

- When: after every AI call (`ai_ui.py:458-467` `_after_call`, a bridge listener).
- Evidence: `ai_panel_ui.refresh` (`ai_panel_ui.py:266-300`) -> `entries()` (`:130-172`):
  `ai_ui.configured()` reads and parses Claude Desktop's and Gemini CLI's settings files
  (`ai_ui.py:82-87`, `ai/installers.py:198-205`), `secrets_store.read` per provider (file read,
  decrypt on Windows: `secrets_store.py:226-231`), a new badge pixmap per row; then
  `ActivityPanel.refresh` (`ai_ui.py:421-440`) rebuilds all up to 200 rows, running
  `" ".join(text.split())` over each full answer (answers can be pages, `ai/bridge.py:801-805`).
  `_refresh_home()` then does `entries()` again (`home_ui.py:583-604`).
- Cost: not measured (file reads, JSON parses and up to 200 full-text splits per call).
- Fix (same display): keep each activity row's line and tooltip, computed once when recorded
  (keyed by stamp and tool), and insert only new rows; compute `entries()` once per `_after_call`
  and pass it to both lists; badges cached per (badge id, size, theme).
- Saving: per AI call file I/O and string work proportional to the activity list.
- Risk: low; a key saved or removed and Add an AI already call `_refresh_home` (`ai_ui.py:166-176`).
- Test: AI panel / Home GUI scenarios (activity list text, badges, keys added / removed).
- **Verification (2026-12-14): CONFIRMED (by reading, not measured), fix safe.** `ai_ui.py:458-467`,
  `ai_panel_ui.py:130-172,266-300`, `ai_ui.py:421-440`, `home_ui.py:583-604`; the activity list keeps 200
  (`ai/bridge.py:802-810`). Runs once per AI call (seconds apart): small.

### S02-15 Start-up loads the AI catalogue, executor and chat modules even with AI control off (start-up, RAM)

- When: at start-up, when Home builds its AI card (`home_ui.py:583-594`: imports `ai.bridge`,
  calls `ai_panel_ui.entries()`), and `shell.py:375` -> `ai_ui.enable()` (`ai_ui.py:21` imports
  `ai.bridge`, `bridge_core`, `installers` at module level).
- Evidence: `ai/bridge.py:40` imports `catalog` (222 tools), `executor` (and `geometry_facts`,
  `value_fit`), `progress`; `ai_panel_ui.entries()` imports `ai.chat_ui` (`:154`) only for
  `PREFS`, `key_name`, `secrets_folder`, which imports `chat_core` whose module level runs
  `docs_core.library()` and `prompt_index()` (`ai/chat_core.py:82-95`).
- Cost (measured, `m_import4.py`, with `update_core` already loaded as at start-up): bridge's
  imports +20 ms (18.6 to 20.4) and +3.1 MB traced; chat_core + providers +10 ms and +1.0 MB.
  Quest: about 0.1 s of start-up (guess) and 4 MB held.
- Fix (same behaviour): move `PREFS`, `key_name`, `secrets_folder` to a small module (e.g.
  `ai/chat_prefs.py`, re-exported by `chat_ui`); in `chat_core` compute the documentation index
  lazily (PEP 562 module `__getattr__` for `SYSTEM_PROMPT` / `DOCS_INDEX`, and `system=None`
  resolved in `Chat.__init__`); in Home and `ai_ui.enable`, read the AI option with `App.ParamGet`
  and import `bridge` only when it is on or when the AI panel opens.
- Saving: about 30 ms and 4 MB at start-up while AI control is off (the default).
- Risk: medium (import order: `alive.install` and the bridge listener must still be in place
  before the first call; keep them in the import path of `bridge.start`).
- Test: start-up GUI smoke test, AI panel and Home scenarios, chat_core unit tests reading
  `SYSTEM_PROMPT`.
- **Verification (2026-12-14): CONFIRMED, fix safe if the stated order is kept.** Re-measured in freecadcmd
  (`v02/v_import.py`, tracemalloc): importing `ai.bridge` after the start-up modules adds 58 modules and
  **3.7 MB**; `chat_core` + `providers` 1.0 MB more (times not comparable under tracemalloc). Note for the
  fix: the chat works with AI control off and calls `bridge.call` (`ai/chat_ui.py:367`): the bridge must be
  imported when the chat panel opens, as the fix says.

### S02-16 Interference measures each body's box once per pair (CPU; per operation)

- When: every recompute of an Interference analysis (its picked bodies changed).
- Evidence: `analysis.py:276-296`: for every pair `a.BoundBox.intersect(b.BoundBox)` (`:283`)
  recomputes both boxes: n(n-1) box computations instead of n; each shape is a deep copy from
  `solid_of` (`:53-64`, `bodies.global_shape` copy).
- Cost: not measured; 20 bodies -> 380 box computations instead of 20.
- Fix (same result): `boxes = [s.BoundBox for _l, s in named_shapes]` once, then
  `boxes[i].intersect(boxes[j])`.
- Saving: (n-1)/n of the box work.
- Risk: none (deterministic box of the same shape object).
- Test: interference unit/headless tests and golden models.
- **Verification (2026-12-14): CONFIRMED (not measured), fix safe.** `TopoShape::getBoundBox` runs
  `BRepBndLib::Add` on every call, with no cache (`src/Mod/Part/App/TopoShape.cpp:1126-1148`); nothing in
  the loop adds a mesh to the shapes, so boxes worked out once are the same. For scale: one box of the
  780-edge plate is 0.6 ms (`v02/v_sel.py`).

### S02-17 Publish Video's info line deep-copies every storyboard several times per field change (CPU; per event)

- When: every change of a Publish Video field (`animation_panels.py:1454-1477` `_changed`).
- Evidence: for each name `animation.storyboards()` twice and `animation.duration()` twice
  (`:1458-1465`), and `names()` calls `duration` for every storyboard with scope "All"
  (`:1437-1442`); each `duration` -> `storyboard()` -> `load()` deep-copies **all** storyboards and
  lists the components (`animation.py:199-210`, `:238-247`).
- Cost (measured, `m_anim.py`): one `storyboard()` 1.7 ms on the 60-action board with 300
  components; with N storyboards about 3N of them per field change (counted by reading).
- Fix (same text): load once per `_changed` (`data = animation.load(doc)`) and take durations from
  it with `core.find` / `core.duration`.
- Saving: O(N) instead of O(N^2) copies per change.
- Risk: none.
- Test: Publish Video GUI scenario (info text).
- **Verification (2026-12-14): CONFIRMED (by reading), fix safe.** `names()` plus the two loops of
  `_changed` (`animation_panels.py:1437-1465`): 3N `load()` calls with scope All, 3 with one storyboard;
  every name is checked against `storyboards` first, so `core.find` on one `load()` gives the same text.

### S02-18 Sheet metal point picks measure the distance to every edge (CPU; per AI call)

- When: AI sheet metal steps whose edges / faces are given as points (`ai/ops/sheetmetal_ops.py`).
- Evidence: `ai/ops/sheetmetal_ops.py:216-222` `_smm_edge` runs `edge.distToShape(vertex)` for every
  edge until one is within 1e-4; `:225-232` `_smm_face` the same over faces.
- Cost: not measured (one `distToShape` per edge, an OpenCASCADE extrema computation).
- Fix (same answer): skip an edge (face) whose `BoundBox`, enlarged by 1e-4, does not contain the
  point (a point within 1e-4 of the edge lies in its enclosing box enlarged by 1e-4), before calling
  `distToShape`; keep the loop order so the first match is the same.
- Saving: most `distToShape` calls on big sheet metal parts.
- Risk: very low.
- Test: sheet metal golden models and headless AI tool runs.
- **Verification (2026-12-14): CONFIRMED cost; the fix as written is NOT safe.** Measured (`v02/v_box.py`):
  `distToShape` against all 780 edges of the holed plate **54 ms** per point. FreeCAD's `BoundBox` sets the
  box's gap to 0 (`src/Mod/Part/App/TopoShape.cpp:1131-1133`), so once a shape has a display mesh an
  edge's box is the box of its mesh nodes, which can be smaller than the curve. On a cylinder meshed at
  0.5 mm a point lying ON the top circle was 0.0016 mm outside that edge's box (`v02/v_sel.py`): today's
  code finds Edge1, the 1e-4 prefilter finds nothing (the step would fail "no edge through"). Shapes the
  window has shown carry a mesh. Safe version: `e.optimalBoundingBox(False, False)` (geometry only: 0 mm
  outside in the same test; 4.4 ms for all 780 edges) enlarged by 1e-4, keeping the loop order.

### S02-19 A new TLS context for every AI request (CPU; per AI request)

- When: every chat request and model list (`ai/providers/_common.py:140-146` `_opener`, used by
  `request_json` and `post_stream`).
- Evidence: `ssl.create_default_context()` per call loads the system certificate store again.
- Cost (measured): 5.5 ms median (5.2 to 8.6) per context here; on the worker thread, next to
  seconds of network time.
- Fix (same behaviour): one module-level context, made on first use (it is not changed after
  creation).
- Saving: about 5 ms per request.
- Risk: none.
- Test: providers unit tests (fake http), chat scenarios.
- **Verification (2026-12-14): CONFIRMED, fix safe; line corrected.** `_opener` is at
  `ai/providers/_common.py:66-72` (line 140 is `safe_id`). Measured `ssl.create_default_context()` 5.7 ms
  median (system Python) / 4.9 ms (FreeCAD's Python), n=20. On the Quest the context reads the shipped CA
  bundle (plan section 2): first use comes after the app sets `SSL_CERT_FILE`, so one cached context is
  fine.

## Checked and not reported (no clear saving, or the fix would change behaviour)

- `ai/ops/shell_draft_ops.py:48` and `ai/ops/modify2_ops.py:160` tessellate the whole tip at 0.1 mm
  before Shell, on purpose ("as drawn in the view": the box depends on the mesh). A finer mesh than
  the view's costs time and RAM on big parts, but changing the deflection could change which faces
  a selector picks; it needs a behaviour decision, not an efficiency fix.
- Tool schemas translated per AI request (`ai/providers/openai.py:73-82`, `gemini.py:138-145`,
  `anthropic`): 3.4 / 2.7 / 10.2 ms per request measured (`m_tools.py`), on the worker thread.
- Screenshots in the chat history are sent again with every request (each adapter's
  `to_provider_messages`): that is how the APIs keep context, not waste.
- `ai/geometry_facts.py:173-204` keeps the last 16 measured shapes alive; the document's Undo keeps
  the same shapes anyway in most cases.
- MCP `resources/list` (`ai/mcp_resources.py:251-336`): 52 ms measured (`m_res.py`), three full
  exports to count tokens; it runs in the MCP server process, not in Fission 180.
- `ai/progress.py` `step()` is already cheap; `ai/render_core.py` and `ai/drawing_picture.py` are
  vectorised with memory budgets; `align_core.py`, `angle_snap_core.py`, `animation_core.py` are
  small pure maths (per frame `offsets_at` 0.45 ms for 60 actions, measured).
- `animation_browser.tree` runs once per browser rebuild, already gated by `doc_epoch`
  (`browser_ui.py:1494-1510`).
- Catalogue modules (`ai/catalog/*`): import-time definitions and per-call argument checks only.

## Files read (77)

Read closely (every function, hot paths traced to their callers): `animation.py`,
`animation_core.py`, `animation_panels.py`, `animation_browser.py`, `align.py`, `align_core.py`,
`align_ui.py`, `analysis.py`, `analysis_core.py`, `angle_snap_core.py`, `ai_panel_ui.py`,
`ai_ui.py`, `ai/chat_ui.py`, `ai/chat_core.py`, `ai/docs_core.py`, `ai/progress.py`,
`ai/executor.py`, `ai/providers/_stream.py`, `ai/providers/_common.py`,
`ai/providers/__init__.py`, `ai/geometry_facts.py` (facts, caching, boxes), `ai/ops/selectors.py`,
`ai/ops/core.py` (Builder, learn, run, recomputes), `ai/catalog/registry.py`.

Read for structure, then the functions that loop, cache, recompute or run per call:
`ai/catalog/more_tools.py`, `ai/catalog/plastic_tools.py`, `ai/catalog/rebuild_tools.py`,
`ai/catalog/sheetmetal_tools.py`, `ai/catalog/simulate_tools.py`, `ai/catalog/sketch_tools.py`,
`ai/catalog/verify_tools.py`, `ai/cli.py`, `ai/drawing_core_ai.py`, `ai/drawing_picture.py`,
`ai/fission180_mcp.py`, `ai/headless.py`, `ai/installers.py`, `ai/mcp_core.py`,
`ai/mcp_resources.py`, `ai/naming.py`, `ai/ops/__init__.py`, `ai/ops/animation_ops.py`,
`ai/ops/blend_ops.py`, `ai/ops/bodies_ops.py`, `ai/ops/component_ops.py`, `ai/ops/direct_ops.py`,
`ai/ops/emboss_ops.py`, `ai/ops/extrude_bodies_ops.py`, `ai/ops/fillet2_ops.py`,
`ai/ops/flatpattern_ops.py`, `ai/ops/gear_ops.py`, `ai/ops/hardware_ops.py`, `ai/ops/hole_ops.py`,
`ai/ops/inspect_ops.py`, `ai/ops/manufacture_ops.py`, `ai/ops/modify2_ops.py`,
`ai/ops/pattern_ops.py`, `ai/ops/plastic2_ops.py`, `ai/ops/plastic_ops.py`,
`ai/ops/primitive_ops.py`, `ai/ops/revolve_ops.py`, `ai/ops/sheetmetal_ops.py`,
`ai/ops/shell_draft_ops.py`, `ai/ops/sketch_ops.py`, `ai/ops/surface3_ops.py`,
`ai/ops/surface_ops.py`, `ai/ops/sweep_loft_ops.py`, `ai/providers/anthropic.py`,
`ai/providers/gemini.py`, `ai/providers/openai.py`, `ai/providers/openai_compat.py`,
`ai/render_core.py`, `ai/spline_def.py`, `ai/tool_docs.py`, `ai/tools_core.py`,
`ai/value_fit.py`, `ai/workspaces_core.py`.

Callers outside the chunk opened to establish when code runs (not audited): `animation_ui.py`,
`animation_view.py`, `animation_timeline_ui.py`, `components.py`, `bodies.py`, `section.py`,
`com_ui.py`, `measure_ui.py`, `surface_analysis.py`, `surface_analysis_ui.py`, `joints_ui.py`,
`joints.py`, `doc_epoch.py`, `browser_ui.py`, `home_ui.py`, `shell.py`, `timeline_ops.py`,
`secrets_store.py`, `update_core.py`, `ai/bridge.py`, `ai/alive.py`,
`ai/actions/analysis_actions.py`, `ai/catalog/__init__.py`.

## Verification (2026-12-14)

Adversarial check of every finding above by a second agent: no source file changed, no git. Scratch
scripts and their outputs: `.fission180-cache/quest-native/sweep/v02/` (`v_trail.py`, `v_sel.py`,
`v_box.py`, `v_access.py`, `v_docs.py`, `v_html.py`, `v_import.py`; their printed output in `results.txt`). Ran in the sandbox (4 shared x86_64
cores, load average about 6.4 during the runs, no GPU), FreeCAD 1.1.4 AppImage for anything that needs
FreeCAD or Qt.

**In plain words for Luca.** The report holds up. All 19 problems are real. Four of them needed
correcting:
- The animation trail-line fix (S02-01, the biggest one) was re-run on a three-level design:
  2.5 s -> 0.04 s with exactly the same lines. It only gets that fast if the fix's "optional" part
  (working out only the moves of the components on the line) is done. Without it the result is 0.22 s.
- Two of the proposed fixes would have changed what you see:
  - The chat (S02-13): spaces and indentation in AI answers would show differently.
  - The sheet metal point picks (S02-18): a pick that works today could fail on a part the window has
    already drawn.
  Both now say what a safe version is.
- The zebra-stripe fix (S02-06) does not help in VR. The stripes follow the desktop view's camera, not
  your head, so on the Quest they cost almost nothing today.

| id | verdict | fix as written | saving after checking |
|-|-|-|-|
| S02-01 | confirmed (re-run) | safe; chain-limited offsets required | 2,486 ms -> 42 ms per call here, identical points |
| S02-02 | confirmed (re-run) | safe | peak 86 -> 25 MB at T = 5,000 (scales with T), same answers |
| S02-03 | confirmed (counted) | safe; also install doc_epoch from animation_ui | as reported per frame; idle tick ~1 ms, not the same |
| S02-04 | confirmed (read) | safe | as reported (estimate) |
| S02-05 | confirmed (re-run) | safe | 893 -> 23 ms per selector, 7 edge-case shapes equal |
| S02-06 | confirmed desktop, VR claim refuted | safe | desktop orbit only; Quest ~0 today |
| S02-07 | confirmed (read) | safe | as reported |
| S02-08 | confirmed (read) | safe; cache for the preview only | as reported (estimate) |
| S02-09 | confirmed (read) | safe if the timeline is shared within each phase only | 3 -> 2 (5 -> 3) timeline builds, scans as reported (estimate) |
| S02-10 | confirmed, numbers corrected | safe | -6.6 MB; `library()` 2 ms per call, not 15 |
| S02-11 | confirmed (read) | safe | 20 wake-ups/s idle |
| S02-12 | confirmed (measured) | safe | ~1 ms per hover update |
| S02-13 | confirmed (measured) | **not safe**: white space | ~1.0 s -> 0.3 s per 5,500-char answer |
| S02-14 | confirmed (read) | safe | small, per AI call |
| S02-15 | confirmed (re-measured) | safe if bridge is imported when the chat opens | 4.7 MB, start-up time |
| S02-16 | confirmed (read) | safe | n(n-1) -> n boxes |
| S02-17 | confirmed (read) | safe | O(N^2) -> O(N) copies |
| S02-18 | confirmed (measured) | **not safe**: mesh-tight boxes | ~54 ms -> ~5 ms per point pick on a 780-edge part |
| S02-19 | confirmed (measured), line corrected | safe | ~5 ms per AI request |

Coverage: the 77 files under "Files read" are exactly the 77 files of chunk 2 in
`.fission180-cache/quest-native/sweep/chunks.json` (compared by script: none missing, none extra).
Evidence lines spot-checked for all 19 findings and 27 of their cited callers: all point at the code
described except S02-19 (`_common.py:66-72`, not `:140-146`) and two off-by-one lines (S02-18's `:216` is
the blank line above `_smm_edge`; S02-14's `bridge.py:801` is the blank line above `_record`).
