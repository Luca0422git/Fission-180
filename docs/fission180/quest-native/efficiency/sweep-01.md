# Efficiency sweep, chunk 1 (`__init__.py`, `ai/actions/*`, `ai/alive.py` ... `ai/catalog/modify_tools.py`: 40 files, 29,295 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/`, `Fission180Tests/` or `.fission180-cache/`.

## For Luca, in plain words

This chunk is the "hands" of the AI: the code that runs when an AI app (or the built-in chat)
asks Fission 180 to read the design, change a step, draw in a sketch, run an analysis, plus the
AI bridge and the list of AI tools. None of it runs every frame: it runs once per AI request.
But every AI request runs on the same thread as the window, and in VR on the same thread as the
headset's picture, so every second wasted here is a second the window (and the headset) is
frozen. The worst cases are things that get much slower on big designs:

1. **"get_design" is quadratic in the number of bodies.** For each body it re-lists and
   re-checks every body. 0.36 s with 100 bodies, 3.4 s with 300 bodies here (11 ms when done once,
   same answer). It is one of the first tools every AI app calls (S01-01).
2. **The AI's snapshots keep old copies of your solids in memory**, up to 20 per design, and
   they are never let go when you close the design in the window. Measured: 35 MB for 20
   versions of a 306-face plate; a 3,000-face part would be roughly ten times that (guess). On
   an 8 GB headset shared with the graphics this is the kind of slow leak that gets an app killed
   (S01-02).
3. **"edit_step" (change a dimension of an existing step) measures the whole solid four times**
   (volume, area, every face, every edge, before and after) just to see whether anything
   changed: about 2 s per edit on a 3,000-face part here. Checking the cheap things first gives
   the same answer and skips almost all of it (S01-03).
4. **Insert SVG** re-reads the whole sketch for every curve it inserted: 6 s for 2,000 curves,
   0.02 s when read once (S01-04).
5. **Surface analyses** (draft, accessibility, isocurve) compute the same face area 4 to 5 times
   and the whole part's box once per face: about 2 s wasted per draft analysis on a 3,000-face part
   (S01-05).
6. Smaller ones: sketch delete / extend / break / fillet re-read the whole sketch per item
   (S01-06); face and edge lists built only to be counted (S01-07); the AI's tool search re-splits
   222 tool descriptions on every search (S01-08); the AI code loaded at start-up even with AI off
   (S01-09, the same as sweep 2's S02-15); CAM simulate's triangles held as Python lists (S01-10);
   automatic contacts measuring boxes per pair (S01-11); the AI bridge waking 20 times a second
   while "Allow AI apps" is on (S01-12).

None of the fixes changes what the AI is told or what gets built: each one computes exactly the
same answer with less work, and names the test that proves it.

One thing outside "efficiency" that matters a lot for the Quest (for the VR workstream, W5):
**during every AI call the headset gets no new frames.** The "keep the window alive" filter holds
back every timer that is not a widget's (`ai/alive.py:233-240`), and the VR frame loop is exactly
such a timer (`vr_view.py:749-753`). So the seconds above are seconds of a frozen headset.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents, Mesa llvmpipe, no GPU. FreeCAD 1.1.4 AppImage
(`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd -c "exec(open(script).read())"`) for
everything that needs FreeCAD, its own Python 3.11 for the pure modules, and one real GUI start
under `xvfb-run` (same environment as `tools/fission180/run_tests.sh`, throw-away profile).
Scripts and raw outputs: `.fission180-cache/quest-native/sweep/s01/` (`bodies_bench.py`,
`faces_bench.py` + `faces_bench.out`, `sketch_bench.py`, `near_bench.py`, `near2.py`,
`area_bench.py`, `snap_bench3.py`, `snap_bench4.py`, `peak_bench.py`, `record_bench.py`,
`find_proto.py`, `compact_proto.py`, `tri_bench.py`, `imp2.py`, `imp4.py`, `gui_mods.py` +
`gui_mods.json`). Times are min/max of 3 to 20 runs unless a single run is said. Memory: VmRSS
with `malloc_trim(0)` before each reading (so freed-but-cached heap does not count), or
`tracemalloc` peaks where said. **Quest numbers are guesses**: CPython and OpenCASCADE on the XR2
Gen 2 are expected 2 to 3 times slower per core than this sandbox; nothing here ran on a headset.

## Findings (ranked by expected saving on the Quest)

| id | what | cost | when | saving (sandbox) |
|-|-|-|-|-|
| S01-01 | get_design re-lists all bodies for each body | freeze | per AI call | 0.36 s (100 bodies), 3.4 s (300) |
| S01-02 | AI snapshots keep old solids, never dropped on window close | RAM | per AI call, kept after close | ~1.8 MB per kept version of a 306-face part, up to 20 per design |
| S01-03 | edit_step measures the whole solid 2x2 to detect "no change" | freeze | per AI call | ~2 s per edit (3,000 faces) |
| S01-04 | insert_svg reads all sketch geometry per curve | freeze | per AI call | 6.0 s -> 0.02 s (2,000 curves) |
| S01-05 | analyses: same face area 4-5x, part box per face | freeze | per AI call | ~2 s per draft analysis (3,000 faces) |
| S01-06 | sketch delete / extend / break / fillet re-read the sketch per item | freeze | per AI call | 1.35 s -> 2 ms (500 of 2,000 curves); 0.4 s per point |
| S01-07 | face / edge lists built only to count them | CPU | per AI call | 50-140 ms each |
| S01-08 | tool search re-tokenises 222 descriptions each time | CPU | per AI call | 7 ms -> 0.12 ms |
| S01-09 | AI catalogue + executor imported at start with AI off (= S02-15) | start-up, RAM | start-up | ~28 ms, ~4.5 MB (with S02-15) |
| S01-10 | CAM simulate's model triangles as Python lists | RAM | per AI call | 18 MB -> 2.8 MB peak (25k triangles) |
| S01-11 | automatic contacts recompute each box per pair | CPU | per AI call | n(n-1)/2 -> n boxes |
| S01-12 | AI bridge polls every 50 ms while "Allow AI apps" is on | battery | idle | 19 wake-ups/s -> 0 |

### S01-01 get_design re-lists and re-checks every body once per body (freeze; per AI call)

- When: every `get_design` call (one of the first sixteen tools, `ai/catalog/__init__.py:133-150`,
  that AI apps call first and often).
- Evidence: `ai/actions/inspect_actions.py:65`
  `others = [b for b in bodies.list_bodies(doc) if b not in bodies.solid_bodies(doc)]`: the
  condition calls `solid_bodies(doc)` again for every body, and `solid_bodies` (`bodies.py:263-272`)
  runs `list_bodies` (a type search and a sort, `bodies.py:52-60`) and `has_solid` for every body,
  which reads `body.Shape` twice and builds `Shape.Solids` (`bodies.py:239-243`). B bodies cost
  B x (B Shape checks). Line 42 calls `solid_bodies(doc)` once more for the loop.
- Cost (measured, `bodies_bench.py`, B PartDesign bodies of one box each, recomputed):
  B=20 (200 objects): 14.1-14.6 ms, once: 0.87 ms; B=100 (1,000 objects): 360-378 ms, once:
  3.9 ms; B=300 (3,000 objects): 3,329-3,397 ms, once: 11.5 ms; same `others` list in every case.
  Real bodies cost more per `Shape` read than one box. Quest: about 1 s (100 bodies) to 7-10 s
  (300 bodies) of frozen window per get_design (guess).
- Fix (same answer): `solid = bodies.solid_bodies(doc)` once before line 42 and loop over it;
  line 65: `names = {b.Name for b in solid}` and
  `others = [b for b in bodies.list_bodies(doc) if b.Name not in names]` (object names are unique
  in a document; nothing recomputes in between).
- Saving: O(B^2) Shape checks -> O(B): 0.35 s at 100 bodies, 3.4 s at 300 bodies (sandbox).
- Risk: none.
- Test: `Fission180Tests/headless/runner.py` (get_design on its designs, answer text compared
  before / after), plus a headless check on a design with a surface body and an empty body that
  `empty_or_surface_bodies` is unchanged; `Fission180Tests/headless/ai_speed_bench.py` for the
  timing.
- **Verification: CONFIRMED, fix safe.** `inspect_actions.py:65` re-evaluates
  `bodies.solid_bodies(doc)` in the comprehension's condition for every body. Re-run
  (`.fission180-cache/quest-native/sweep/v01/b1.py`, freecadcmd, 100 box bodies + 1 empty body):
  `solid_bodies` called 101 times by that one line, 394.6 ms; the fix 0.23 ms, same `others`
  (`['Empty']`). Frequency is real: the built-in chat's instructions say to call get_design before
  and after every change (`ai/chat_core.py:50-51`), and `ai/headless.py:74` uses it. The Python
  wrappers are the same objects on each read (checked: `all(a is b ...)` True), so the Name-based
  test gives the same list. Between `:42` and `:65` nothing recomputes (measuring and
  `material.effective` only). Material saving only from a few dozen bodies up (B=20: ~14 ms).

### S01-02 The AI's snapshots keep old versions of every body's solid, and outlive the design (RAM; per AI call, kept after the design is closed)

- When: every `inspect_design` call keeps a snapshot (`ai/actions/verify_actions.py:482`,
  `keep_snapshot`), up to `MAX_SNAPSHOTS = 20` per design (`:20-21`, oldest dropped first,
  `:403-410`); every design-changing call keeps one more in `_LAST` (`:22`, `:413-424`). AI apps are
  told to start with inspect_design and to check their work against its snapshot ids
  (`ai/catalog/__init__.py:497-528`, WORKFLOW and CHECKING_HELP), so a session collects many.
- Evidence: `record()` stores, for every body, `"_shape": _placed(body)` (`:349`): the body's
  TopoShape itself, measured only if a later diff_design asks (`measured`, `:394-400`). A kept
  TopoShape keeps its whole B-rep and the triangles the 3D view hung on its faces. When the person
  closes the design in the window nothing drops them: the only caller of
  `executor.forget(name, closed=True)` (`ai/executor.py:758-767`, which calls
  `verify_actions.forget`) is the AI's own `close_design` (`ai/actions/document_actions.py:262`);
  there is no document observer in `fission180/ai` (`grep -rn slotDeletedDocument fission180`
  lists none there). `identity()` (`:370-377`) even says so ("closed in the window, where forget()
  is not called"): a later design with the same name only replaces them when an AI call touches it.
- Cost (measured, `snap_bench3.py`, RSS after `malloc_trim`): a 306-face plate (300 holes)
  triangulated at the 3D view's default deflection ((X+Y+Z)/300 x 0.5, as
  `ai/bridge.py:733-737`), changed 20 times: without snapshots +6.3 MB, with 20 snapshots
  +41.7 MB, so about 35 MB, ~1.8 MB per kept version. Grows with the part (a 3,000-face part:
  roughly 10x, i.e. up to a few hundred MB for 20 versions; guess, not measured). Kept for the
  rest of the session after the design is closed in the window.
- Fix (same answers): (a) make `_numbers` (`:90-103`) return the dict it adds; `inspect_design`
  already measured every chosen body with it (`body_row`, `:455` -> `:120-127`) on the very shapes
  `record()` takes at the same moment (both use `_placed(body)`), so fill each snapshot row from
  that dict and drop its `_shape` (bodies not measured because `bodies` named a subset keep
  `_shape` as now). `measured()` then has nothing to do for them; diff_design compares the same
  numbers. (b) Drop a design's snapshots when it is closed: an App document observer
  (`slotDeletedDocument` -> `executor.forget(doc.Name, closed=True)`) registered where the bridge
  listener is (`ai_ui.enable`), so closing in the window does what `close_design` does.
- Saving: ~1.8 MB per kept version of a 306-face part (up to 20 per design), proportionally more
  for bigger parts; all of it once the design is closed. (`ai/geometry_facts.py:180-205` keeps
  the last 16 measured shapes too, also not dropped on close: another chunk, same fix (b).)
- Risk: low. The numbers come from the same function on the same shapes; (b) is the existing
  close path.
- Test: headless diff_design since a snapshot and since `last_change` (runner.py,
  `Fission180Tests/headless/design_tools.py`) give identical JSON before / after; new headless
  check: after `App.closeDocument`, `verify_actions._SNAPSHOTS` and `_LAST` have no entry for it;
  optional RSS check in `ai_speed_bench.py`.
- **Verification: CONFIRMED (mechanism and the leak after closing); the saving while the
  design is open is overstated; fix safe.** Code as described: `record()` keeps `_placed(body)`
  for every body (`verify_actions.py:349`); the only reader of `_shape` is `measured()`
  (`:397-398`, grep), so filling the row from `body_row`'s numbers changes no answer.
  `tight_box` / `placed_box` measure exact geometry and are kept per shape
  (`ai/geometry_facts.py:28-41`, `:329-347`), so the numbers are the same at inspect time and at
  diff time. The only `forget` of snapshots is `executor.forget(..., closed=True)`
  (`ai/executor.py:758-767`), called only by `document_actions.py:262`; no `fission180/ai`
  document observer (grep `slotDeletedDocument`: none under `ai/`). Correction to the saving:
  the benchmark ran with no undo. FreeCAD's undo copies every changed `Shape` property with
  `PropertyPartShape::Copy()`, which shares the B-rep (`src/Mod/Part/App/PropertyTopoShape.cpp:216-229`,
  `src/App/Transactions.cpp:388-399`), and the executor turns undo on (`ai/executor.py:150-151`)
  and recomputes inside its transaction (`edit_step`'s `work()`, `_run_steps`). So while the
  design is open, most versions a snapshot keeps are kept by the undo stack too. Measured
  (`v01/snap_undo.py` = `snap_bench3.py` with `UndoMode = 1` and one transaction per change,
  20 changes, 306 faces): no snapshots +239.7 MB, with 20 snapshots +249.8 MB, so ~10 MB
  (~0.5 MB per version) on top of undo, instead of ~35 MB. The ~1.8 MB per version applies
  after the design is closed (undo freed, snapshots kept) and to snapshots older than the
  20-step undo window. Fix (b) is the part that saves the most; register the observer so that it
  never raises (CLAUDE.md).

### S01-03 edit_step measures the whole step solid before and after, every time, to detect "no change" (freeze; per AI call)

- When: every `edit_step` call (the tool for "change this step's size"): `_edit_state` at
  `ai/actions/timeline_actions.py:521` (before) and `:575` (after, in `checked_work`).
- Evidence: `_edit_state` (`:465-491`) computes `shape.Volume`, `shape.Area`, `shape.Length`,
  `len(shape.Faces)`, `len(shape.Edges)` and `shape.BoundBox` of the step's own solid, none of it
  cached, plus the step's definition, formulas and `executor.shape_signature(doc)`; the tuple is
  only compared for equality.
- Cost (measured, `faces_bench.py`, a 3,006-face, 9,012-edge plate): Volume 331-339 ms, Area
  487-517 ms, `len(Faces)` 54-64 ms, `len(Edges)` 152-170 ms, Length 13-19 ms, BoundBox 14-17 ms:
  ~1.05 s per `_edit_state`, ~2.1 s per edit_step. `shape.countSubElements("Face")` /
  `("Edge")` give the same 3,006 / 9,012 in 0.5 / 3.4 ms.
- Fix (same decision): (1) counts with `shape.countSubElements(...)` (as
  `ai/geometry_facts.py:270-289` already does); (2) compare lazily: take the before-state as now
  but keep the before shape (`obj.Shape`, immutable once taken) instead of its Volume / Area; after
  the edit compare definition, formulas, the cheap shape facts and the signature first, and only
  when all of them are equal compute Volume and Area of both shapes. An exception while measuring
  must still count as `own = None` for that side, exactly as now.
- Saving: when the edit changed the step's options (the usual case: its definition text differs)
  ~2 s per edit_step on a 3,000-face part (sandbox); in the "No change" case ~0.4 s (the lists).
- Risk: low (keep the None-on-exception rule).
- Test: edit_step in `Fission180Tests/headless/runner.py` and `design_tools.py` incl. the
  "No change: ... already has these values" answer; golden models; a unit test feeding old and new
  comparison the same before/after pairs.
- **Verification: CONFIRMED, fix safe with one condition.** `_edit_state`
  (`timeline_actions.py:465-491`) computes Volume, Area, Length, `len(Faces)`, `len(Edges)` and
  BoundBox with no cache; called at `:521` and in `checked_work` at `:575`; the result is only
  compared with `==` (`:575`); `_largest_edit` uses `work`, not the state. `len(shape.Faces)` and
  `countSubElements("Face")` both count an indexed map of unique sub-shapes
  (`src/Mod/Part/App/TopoShapePyImp.cpp:2753-2789` -> `TopoShapeExpansion.cpp:1133-1140`;
  `TopoShape.cpp:365-376`), 0 for a null shape, so the counts are identical.
  `faces_bench.out` matches the quoted numbers. Condition: keep the BoundBox read eager at the
  same two moments as now. FreeCAD's BoundBox uses the faces' display triangles when present
  (`TopoShape.cpp:1126-1133`, `BRepBndLib::Add` default), and the 3D view adds them during the
  recompute, so a box read later on the kept before-shape can differ. Only Volume / Area (exact
  geometry, deterministic for the same immutable shape) may be deferred. The after-state's
  `executor.shape_signature(doc)` still measures every changed body (`ai/executor.py:1020-1046`,
  not cached for the new shape): that cost stays, outside this finding.

### S01-04 insert_svg re-reads all of the sketch's geometry for every curve it inserted (freeze; per AI call)

- When: every `insert_svg` call (SVG / DXF into a sketch).
- Evidence: `ai/actions/design2_actions.py:398-404`:
  `for index in ids: bb = sketch.Geometry[index].toShape().BoundBox`. `sketch.Geometry` builds a
  new Python list of new copies of every curve of the sketch on each access.
- Cost (measured, `sketch_bench.py`, 2,000 line segments): one `sketch.Geometry` read 2.3-2.5 ms;
  the loop as written 6,004 ms; with the list read once 20.5-21.8 ms. An SVG logo or text easily
  has thousands of curves. Quest: ~15 s (guess).
- Fix (same result): `geos = sketch.Geometry` once before the loop, `geos[index]` inside.
- Saving: O(N x G) curve copies -> O(G): 6 s -> 0.02 s at 2,000 curves.
- Risk: none (nothing changes the sketch inside the loop).
- Test: insert_svg in `Fission180Tests/headless/runner.py` / `design_tools.py` (answer text with
  the size identical).
- **Verification: CONFIRMED, fix safe.** `design2_actions.py:398-404` as quoted; it runs after
  `ctx.change(work)` returned, so the sketch does not change in the loop. Re-measured
  (`v01/sk.py`, freecadcmd, 2,000 line segments): one `Geometry` read 2.15-2.92 ms; 200 indexes
  as written 383 ms, read once 3.1 ms (same ~1.9 ms per index as the report). Do the single
  `sketch.Geometry` read inside a `try` (if it raised, today every index is skipped and the size
  is 0 x 0: keep that); `geos[index]` raising IndexError stays a `continue`.

### S01-05 Surface analyses compute the same face area 4-5 times and the part's box once per face (freeze; per AI call)

- When: every `analysis` call of kind draft, accessibility or isocurve.
- Evidence: `ai/actions/analysis_actions.py`: `_grid` reads `face.Area` (`:226`); `_draft` then
  reads it again for each of the 4 classes (`:328-329`, `for k in counts: areas[k] += face.Area *
  share[k]`) and once more for a flagged row (`:342`); `_accessibility` reads it 3 more times per
  face (`:648`, `:649`, `:654`); `_isocurve` reads `shape.BoundBox.DiagonalLength` of the whole
  part inside its per-face, per-direction loop (`:871-877`). OpenCASCADE computes Area and
  BoundBox from scratch each time.
- Cost (measured, `area_bench.py`, 3,006-face plate): one Area of every face 606 ms; the 4 extra
  reads of `_draft`'s loop 2,065 ms; `shape.BoundBox` 12.8 ms per read. The catalogue says a draft
  analysis takes "about 2 s on a 1,500-face part" (`ai/catalog/design2_tools.py:697`): about half
  of that is these repeats.
- Fix (same numbers): `area = face.Area` once per face, passed to `_grid(face, ..., area=area)`
  (new optional argument) and used at `:329`, `:342`, `:648-654`; in `_isocurve`
  `size = shape.BoundBox.DiagonalLength` once per owner (as `_curvature_comb` does at `:834`).
- Saving: ~2 s per draft analysis and ~0.6 s per accessibility analysis on 3,000 faces; 26 ms per
  picked face of an isocurve analysis (sandbox).
- Risk: none (Area and BoundBox of the same face / shape do not change).
- Test: analysis calls in `Fission180Tests/headless/design_tools.py` / runner.py (JSON identical);
  `Fission180Tests/unit/test_analysis_core.py` unaffected.
- **Verification: CONFIRMED, fix safe if the area is read lazily.** Lines as quoted:
  `:226` (`_grid`), `:328-329` (4 reads per face), `:342`, `:648`, `:649`, `:654`, `:876`.
  `area_bench.py` measures what it says. Two refinements: (1) read the area at the first place it
  is needed today and reuse it (a local, or pass it into `_grid`), not eagerly before `_grid`:
  today a face whose samples come out empty (`continue` at `:319-320`, `:635-636`) or come from
  `_mesh_samples` never has its Area read in `_grid`, and an Area read that raised there would
  now end the analysis where it used to skip the face. (2) In `_isocurve` the box is not even
  used: `_curve_rows(curves, density, size)` never reads `size` (`analysis_actions.py:792-822`),
  so `shape.BoundBox.DiagonalLength` at `:876` (and at `:834` in `_curvature_comb`) is pure waste;
  reading it once per owner is safe, dropping it is safe too.

### S01-06 Sketch delete, extend, break and fillet re-read the whole sketch for every item (freeze; per AI call)

- When: `sketch_delete` and `sketch_modify` (kinds fillet, chamfer, extend, break) calls, in
  proportion to the items given; big sketches are the traced-mesh case the AI is warned about
  (`ai/approach_core.py:1926`, 150+ points).
- Evidence: `ai/actions/sketch_actions.py:725-730`: `len(sketch.Geometry)` and
  `len(sketch.Constraints)` inside the per-index loops (each builds the full list). `:1117-1130`
  `_curve_near`: for each point, `g.toShape().distToShape(vertex)` against every curve. `:1133-1140`
  `_fillet`: per corner `_corner` -> `_curves_at` reads `sketch.Geometry` (`:1097`), then
  `sketch.Geometry[g]` twice more (`:1139`); `_chamfer` likewise per point (`:1162-1163`).
- Cost (measured, `sketch_bench.py`, `near_bench.py`, `near2.py`, 2,000 curves): deleting 500
  curves: the check loop 1,351 ms, with the count read once 2.4-3.1 ms; `sketch.Constraints` with
  2,000 constraints 0.63 ms per read (500 deletions: ~0.3 s, counted, not run); `_curve_near` one
  point: 419 ms (a second run split it: `toShape` 5 ms, `distToShape` 249 ms, curve boxes 20 ms).
- Fix (same results): read the counts once before the loops (`:725-730`); `_fillet` /
  `_chamfer`: read `sketch.Geometry` once for all corners (the sketch does not change while the
  corners are collected, `:1137-1140`); `_curve_near`: per point, build each curve's shape and
  box once and call `distToShape` only for curves whose box, enlarged by 1e-3, contains the point:
  only those can be within the 1e-3 the function accepts (`:1128`), the first-found tie rule and
  the error stay the same. (`_extend` / `_break` change the sketch between points, so the read
  stays per point.)
- Saving: 1.35 s -> 3 ms for a 500-curve delete; ~0.4 s -> ~0.03 s per extend / break point on a
  2,000-curve sketch (sandbox).
- Risk: low (the box filter must use the same 1e-3).
- Test: sketch_delete / sketch_modify in `Fission180Tests/headless/runner.py`; a unit-level check
  that old and new `_curve_near` pick the same curve on random sketches.
- **Verification: CONFIRMED for sketch_delete, `_curve_near` and `_fillet`; the `_chamfer` part
  is WRONG and its fix would change behaviour. Do not apply the fix to `_chamfer`.**
  `sketch_actions.py:725-730` re-read the lists per index (confirmed; `v01/sk.py`: `len(Geometry)`
  2.31 ms at 2,000 curves). `_fillet` (`:1136-1140`) collects every corner before building
  (`:1143`), and `sketch_fillet_tool.middle` (`sketch_fillet_tool.py:213-222`) only reads its
  argument, so one `Geometry` list for all corners is safe. `_chamfer` is different: it reads
  `Geometry` once per point (inside `_curves_at`, `:1163`), not three times, and it **builds each
  chamfer inside the loop** (`tools.SketchChamfer.build`, `:1184`), which adds a line and trims
  the two curves before the next point is looked up. A list read once before the loop would find
  the next corner on stale geometry. The report's parenthesis (":1137-1140") is true only of
  `_fillet`. `_curve_near`: the box test is a correct pre-filter (a curve within 1e-3 of the point
  has its box, enlarged by 1e-3, around the point, as long as the box contains the curve; for a
  fresh `toShape()` edge FreeCAD's box comes from the exact geometry or the B-spline poles).
  Use a margin a little larger than 1e-3 (for example 2e-3), not exactly 1e-3: the filter only
  has to keep a superset, and an exact 1e-3 margin can drop a curve at d = 1e-3 through rounding.
  The 1e-3 acceptance test and the strict `<` tie rule stay as they are.

### S01-07 Face and edge lists built only to be counted or tested for emptiness (CPU; per AI call)

- When: `start_rebuild` (`ai/actions/rebuild_actions.py:130`), `compare_to_reference` of a mesh
  rebuild (`:337` and again `:384`), zebra / environment-map analyses
  (`ai/actions/analysis_actions.py:703`, then `list(shape.Faces)` again at `:706`), software render
  (`ai/actions/verify_actions.py:853`, `not body.Shape.Faces` per body, then `face_meshes` reads
  `shape.Faces` again), diff_design since a step (`:1284`, and `old_shape.Solids` three times at
  `:1292-1293`).
- Evidence and cost (measured, `faces_bench.py`): `len(shape.Faces)` of 3,006 faces 54-64 ms,
  `bool(shape.Faces)` 49-55 ms, `countSubElements("Face")` 0.5 ms, same count. A rebuild reference
  of 7,606 faces (the case named at `rebuild_actions.py:340`) is ~137 ms per list (scaled from the
  measurement: estimate).
- Fix (same answers): `shape.countSubElements("Face")` (and `== 0` for "no faces"); read
  `old_shape.Solids` once at `verify_actions.py:1292-1293`.
- Saving: 50-140 ms per occurrence per call (sandbox).
- Risk: none (both count the shape's indexed sub-shapes; `geometry_facts.counts` already relies on
  it).
- Test: `Fission180Tests/headless/rebuild_e2e.py` (start_rebuild / compare texts identical),
  render with renderer software, diff_design since a step (runner.py).
- **Verification: CONFIRMED, fix safe.** Every site exists as quoted: `rebuild_actions.py:130`,
  `:337` (only when `careful`, a facet-copying mesh rebuild), `:384`;
  `analysis_actions.py:703`/`:706`; `verify_actions.py:853` (also reads `body.Shape` twice),
  `:1284`, `:1292-1293`. Equality of the counts is shown under S01-03 (same indexed map; null
  shape gives `[]` and 0). Note: `:706` needs the list itself, so only the emptiness test at
  `:703` changes there. The `Solids` repeats cost ~0.02 ms (`faces_bench.out`), so that part
  saves nothing measurable. Small, per-call savings (50-140 ms on big parts), not a freeze.

### S01-08 The AI's tool search re-splits all 222 tool descriptions on every search (CPU; per AI call)

- When: `list_tools` with `goal` (`ai/catalog/__init__.py:393-395`) and `plan_approach` when it
  falls back to a single step (`ai/approach_core.py:889`).
- Evidence: `ai/approach_core.py:297-332` `find_tools` re-tokenises and stems every GOALS phrase
  (`:308`) and every tool's name, title, ribbon and description (`:316-319`) on each call; these
  texts never change after the catalogue is loaded.
- Cost (measured, `find_proto.py`): 7.0-12.1 ms per call; a prototype keeping the word sets
  (keyed by the exact name / title / ribbon / description texts) 0.12-0.31 ms, with identical
  results on 294 queries (every GOALS phrase, every tool title, and edge cases). `plan()` itself
  takes 0.3-1.2 ms when it does not search (timed on 5 requests).
- Fix (same ranking): module-level caches of the GOALS word sets and of each tool's
  `(own, ribbon, about)` sets, keyed by those texts (a changed or new tool gets new keys).
- Saving: ~7 ms per search (sandbox); ~15-20 ms on the Quest (guess).
- Risk: none.
- Test: `Fission180Tests/unit/test_ai_approach_core.py`, `test_ai_catalog.py`,
  `Fission180Tests/headless/approach_tools.py`.
- **Verification: CONFIRMED, fix safe.** `find_tools` (`approach_core.py:297-332`) calls
  `_words` on every GOALS phrase and every tool's texts per call; callers
  `catalog/__init__.py:394` and `approach_core.py:889` (from `:1690`). `GOALS` is a module-level
  tuple, so caching its word sets cannot go stale. Re-ran `find_proto.py` (system python3):
  identical on 294 queries, `find_tools` 6.19-11.56 ms, cached 0.12-0.23 ms. The sums are
  formed in the same order, so the float scores (and the ranking ties) are identical. Small
  saving (~7 ms per search).

### S01-09 The AI catalogue and executor are imported at start-up with AI control off (start-up, RAM) - same issue as S02-15

- When: every start: `shell.py:375` -> `ai_ui.enable()`; `ai_ui.py:21` imports `ai.bridge`;
  `ai/bridge.py:38-40` imports `catalog` and `executor` at module level, and `GuiHost` subclasses
  `executor.Host` at import (`:529`); `ai/catalog/__init__.py:28-59` imports its 20 tool
  modules. `ai_ui.enable` also installs `alive` (`ai_ui.py:502-507` -> `ai/alive.py:506-516`),
  which wraps `QTimer.singleShot` for the whole session (`:295-310`, about 1 us extra per call).
- Evidence (real GUI start, `gui_mods.py` under xvfb, fresh profile, AI control off): 45
  modules of `fission180.ai` (plus `ai_ui`, `ai_panel_ui`) loaded after start-up (`gui_mods.json`),
  `bridge.running()` False.
  Cost (`imp4.py`, freecadcmd with Part, FreeCADGui and PySide6 already loaded): the whole AI
  subtree 26.9-32.1 ms and +4.5 MB RSS; of it `catalog` 11.0-13.7 ms / 2.2 MB, `executor`
  3.0-3.5 ms / 0.6 MB, `bridge` 0.8-1.0 ms, `chat_core` 7.0-7.9 ms / 0.9 MB.
- Fix (same behaviour): in `ai/bridge.py` import `catalog` / `executor` inside `_Handler.do_POST`
  (`:213`), `call()` and `host()`; move `GuiHost` and `_highlight_node` to a new
  `ai/bridge_host.py` and keep `bridge.GuiHost` working through a module `__getattr__` (PEP 562)
  because tests use it (`Fission180Tests/gui/rebuild_steps.py:86`,
  `Fission180Tests/headless/docs_runner.py:282`). Do it together with S02-15 (the chat side:
  `ai_panel_ui.py:154`, `ai/chat_ui.py:27`, `ai/chat_core.py:33` also import the catalogue at
  start-up); this chunk alone saves only the executor's ~3 ms / 0.6 MB.
- Saving: ~28 ms of start-up and ~4.5 MB held (sandbox, with S02-15); the first AI call pays the
  imports instead.
- Risk: medium (import order: `alive.install` and the bridge listener must still be in place
  before the first call).
- Test: GUI smoke test and `Fission180Tests/gui/scenarios/ai_bridge.py`; headless
  `docs_runner.py`; a start-up check that `fission180.ai.catalog` is not in `sys.modules` with AI
  control off.
- **Verification: CONFIRMED (import chain); this chunk's own saving is small; one change to the
  fix.** `shell.py:375` -> `ai_ui.enable`; `ai_ui.py:21` `from .ai import bridge, bridge_core,
  installers`; `bridge.py:40` `from . import bridge_core, catalog, executor, progress`;
  `bridge.py:529` `class GuiHost(executor.Host)`. `gui_mods.json` records `ai_modules: 47`,
  `bridge_running: false` (45 + `ai_ui`, `ai_panel_ui`). Import timings (`imp4.py`) not re-run.
  Without S02-15 the chat side still imports the catalogue, so alone this saves ~3 ms / 0.6 MB.
  Change to the fix: do not put the first `import catalog` in `_Handler.do_POST` (`:213`). That
  runs on the HTTP server thread, so the first AI call would import 20+ modules off the GUI
  thread, racing the GUI thread's own imports. Import `catalog` / `executor` in `start()` instead
  (GUI thread, only when AI control is turned on; `do_POST` runs only after `start()`), and lazily
  in `call()` / `host()` for the chat path.

### S01-10 CAM simulate builds the model's triangles as Python lists of tuples (RAM; per AI call)

- When: every `cam_simulate` call (gouge check), `ai/actions/manufacture_actions.py:637-649`.
- Evidence: `triangles += [[tuple(points[i]) for i in face] for face in faces]` (`:648`): per
  triangle a list and three tuples of Python floats; `ai/workspaces_core.py:244` then turns it into
  a numpy (k, 3, 3) array anyway.
- Cost (measured, `tri_bench.py`, a sphere tessellated to 25,136 triangles, under tracemalloc):
  581 ms and an 18.0 MB peak, against 286 ms and 2.8 MB with numpy indexing; same float64 values.
  Scales with the model: ~140 MB vs ~22 MB at 200,000 triangles (scaled estimate).
- Fix (same values): `P = numpy.array([(p.x, p.y, p.z) for p in points])`,
  `F = numpy.asarray(faces, dtype=numpy.int64).reshape(-1, 3)`, `P[F]` per shape, concatenated;
  `model_heights` accepts the (k, 3, 3) array unchanged.
- Saving: ~6x lower peak memory and ~2x less time for this step.
- Risk: none.
- Test: cam_simulate in the headless MANUFACTURE tests (gouge numbers identical).
- **Verification: CONFIRMED; the fix as written breaks on an empty tessellation; add two
  guards.** `manufacture_actions.py:648` and `workspaces_core.py:244` as quoted; the values are
  the same float64s (`tuple(Vector)` is `(x, y, z)`). Edge case checked with numpy
  (python3): `numpy.array([])[F]` with an empty `F.reshape(-1, 3)` has shape `(0, 3)`, not
  `(0, 3, 3)`, and `numpy.concatenate` then raises "all the input arrays must have same number of
  dimensions". With no shapes at all, `numpy.concatenate([])` raises "need at least one array".
  Both exceptions land in the `except` at `:650`, so the answer silently loses its gouge numbers.
  Today an empty list gives a `(0, 3, 3)` array and all-`-inf` heights (`workspaces_core.py:244`).
  Write `P = numpy.array([...], dtype=float).reshape(-1, 3)`, skip shapes with no triangles, and
  pass `numpy.zeros((0, 3, 3))` when nothing is left. Note that `model_heights` then loops per
  triangle in Python with numpy (`workspaces_core.py:246-268`). That loop, not the list, is
  most of cam_simulate's time, so the "~2x less time" applies only to this conversion step.

### S01-11 Automatic contacts at a tolerance recompute each body's box for every pair (CPU; per AI call)

- When: `study_setup` with `contact_tolerance` (`ai/actions/simulate_actions.py:1020-1021`).
- Evidence: `_contacts_at` (`:1086-1112`) reads `sb.BoundBox` inside the pair loop (`:1102`):
  n(n-1)/2 box computations instead of n (same pattern as S02-16 in `analysis.py`).
- Cost: 12.8 ms per box of a 3,006-face shape (measured, `area_bench.py`); 20 such bodies: 190
  boxes, ~2.4 s, instead of 20, ~0.26 s (computed from the measurement, not run).
- Fix (same result): `boxes = [s.BoundBox for _b, s in shapes]` once; enlarge a copy
  (`App.BoundBox(boxes[i])`) for `a`.
- Saving: (n-1)/2 of the box work.
- Risk: none.
- Test: simulation headless tests with `contact_tolerance`.
- **Verification: CONFIRMED (computed, not measured), fix safe.** `simulate_actions.py:1102`
  reads `sb.BoundBox` per pair; `:1099-1100` already makes a fresh box for `a`. The copy
  constructor exists (`src/Base/BoundBoxPyImp.cpp:101`). `distToShape` does not mesh the
  shapes, so the boxes cannot change during the loop. The relative saving is smaller than "2.4 s
  vs 0.26 s" suggests: every pair whose boxes touch still runs `distToShape` (hundreds of ms on
  3,000-face shapes). Also `global_shape(..., copy=False)` of a shown body carries display
  triangles, and FreeCAD's box then reads those (`TopoShape.cpp:1126-1133`), so 12.8 ms
  (measured on an untessellated shape) may be high. Real but minor.

### S01-12 The AI bridge polls every 50 ms while "Allow AI apps to control Fission 180" is on (battery; idle)

- When: from `bridge.start()` (Preferences > AI on; off by default) until it stops, also when no
  AI app is connected.
- Evidence: `ai/bridge.py:374-378` a 50 ms QTimer calls `_pump` (`:420-452`), which finds the
  queue empty almost always; the server thread's `serve_forever` (`:366-369`, default
  `poll_interval` 0.5 s) wakes twice a second too.
- Cost (measured, PySide6 `QCoreApplication`, the same `_pump` on a 50 ms QTimer, 5 s idle): 94
  fires, 10.8 ms CPU and 95 voluntary context switches, against 0.3 ms and 1 without the timer;
  one `_pump` call with an empty queue 0.98 us. Small CPU, but 19 wake-ups a second of an
  otherwise idle app.
- Fix (same behaviour): wake the window's thread only when work arrives: a QObject living in the
  GUI thread with a Signal, emitted from the server thread after `_state["jobs"].put(job)`
  (`:183`) and after `_stuck` appends a note (`:282`) (Qt queues the call to the GUI thread);
  when a call ends, run `_pump` again if the queue is not empty (calls that arrived while a
  question box of the running call was open, `:424-425`).
- Saving: 19 wake-ups/s -> 0 while idle with AI control on.
- Risk: medium (threads): one call at a time, calls queued during a question, stuck notes and
  `stop()` answering waiting calls must all stay as they are.
- Test: `Fission180Tests/gui/scenarios/ai_bridge.py` and the ai-speed scenarios (stop, stuck),
  `check_waits.py`.
- **Verification: CONFIRMED, and worse than reported; the proposed fix as written changes
  behaviour.** `bridge.py:374-378` start a 50 ms timer, and **nothing ever stops it**: `stop()`
  (`:382-400`) shuts the server but leaves `_state["timer"]` running (grep: `_state["timer"]`
  appears only at `:374-378`). So once AI control has been on in a session, the 19 wake-ups/s
  continue after the person turns it off, until Fission 180 quits (`ai_ui.disable` ->
  `bridge.stop`, `ai_ui.py:510-513`). Separately, the "-> 0" is ~2/s: `serve_forever`'s 0.5 s
  poll (`:367`) stays. Problem with the signal-to-`_pump` fix: a queued Qt signal reaches the GUI
  thread as a meta-call event, which `alive._decide` lets through (`ai/alive.py:228-266` holds
  only timer events of non-widgets, input and Close). So `_pump` would also run inside a running
  chat-panel call, where `_state["running"]` is False (the chat calls `bridge.call` directly,
  `ai/chat_ui.py:367`). It would take the AI app's job and `call()` would refuse it as busy
  (`bridge.py:487-499`). Today the held timer keeps that job queued until the chat call ends.
  Same behaviour, simpler: (1) `stop()` also stops the timer; (2) the signal only *starts* the
  50 ms timer (in the GUI thread), and `_pump` stops it when the queue is empty, no call runs and
  no note waits. Timer events stay subject to `alive`'s hold exactly as today.

## Checked and not reported

- `ai/bridge_core.py:412-426` `compact_json` serialises nested parts again at each level. A
  one-pass prototype (`compact_proto.py`, identical output on a 155 KB inspect-style answer and on
  3,000 random structures) was not faster (23.3-29.3 ms vs 19.5-35.4 ms): Python string joins cost
  what the repeated C `json.dumps` costs. Not worth a change.
- `ai/actions/verify_actions.py:332-357` `record()` before every changing call: 10-21 ms at 200
  objects, 32-35 ms at 1,000 (`record_bench.py`), linear, needed for diff_design.
- Measuring one body (`body_row`): peak memory per measure at most +9 MB on a 306-face plate
  (`peak_bench.py`: volume 9.1 MB, area 8.8 MB, isValid 7.1 MB peak, nothing kept). isValid took
  1.2 s there, but it is kept per shape (`ai/geometry_facts.py:292-300`).
- `ai/alive.py` app-wide event filter: installed only while an AI call runs (`:481-497`).
- `ai/actions/drawing_actions.py:128-149` `_idle` waits for TechDraw with a 5 ms sleep loop;
  small CPU, and the loop is how the window gets TechDraw's results.
- `__init__.py:60-91` `ui_icon_path` checks file dates on each call in the light and neon looks,
  but its callers that run repeatedly are `getIcon`, which FreeCAD's tree calls only when an item's
  status changes (`src/Gui/Tree.cpp:6143-6171`). `log` / `warn` keep a bounded list of 200 lines.
- `ai/actions/sketch_actions.py:121-147` get_sketch reads `ExpressionEngine` per dimension
  (C x E small tuples); `ai/catalog/*` per-call `deepcopy` of the arguments (small dicts);
  `ai/catalog/kit.py:421-469` validation (linear in the arguments).
- `ai/approach_core.py` `has()` builds regex strings per call; Python's `re` cache held them (359
  entries after 15 plans, limit 512), so no recompiles were seen.

## Notes for other workstreams

- VR (W5): AI calls stop the headset's frames. `ai/alive.py:233-240` drops timer events of every
  object that is not a widget or window, unless a nested loop is open; the VR frame loop is a plain
  `QtCore.QTimer` (`vr_view.py:749-753`), so it is held for the whole call. The VR timer object (or
  `vr_view`'s tick) needs to be let through by `_decide`, which is a behaviour change to design
  with the alive tests.
- `ai/geometry_facts.py:180-205` keeps the last 16 measured shapes (with their triangles) and has
  no document-close hook (S01-02 (b) could call `geometry_facts.forget()` for shapes of the closed
  design).
- Start-up (S01-09) needs S02-15's chat-side changes to pay off.

## Files read (40)

Read closely (every function; per-call paths traced to their callers): `__init__.py`,
`ai/__init__.py`, `ai/actions/__init__.py`, `ai/alive.py`, `ai/bridge.py`, `ai/bridge_core.py`,
`ai/catalog/__init__.py`, `ai/catalog/kit.py`, `ai/approach_core.py` (find_tools, normalise, plan's
detection and routes, RepeatWatch, forms), `ai/actions/inspect_actions.py`,
`ai/actions/verify_actions.py`, `ai/actions/timeline_actions.py`, `ai/actions/sketch_actions.py`,
`ai/actions/analysis_actions.py`, `ai/actions/design2_actions.py`,
`ai/actions/document_actions.py`, `ai/actions/drawing_actions.py`,
`ai/actions/approach_actions.py`, `ai/actions/rebuild_actions.py`,
`ai/actions/mesh_actions.py`, `ai/actions/simulate_actions.py`,
`ai/actions/manufacture_actions.py`.

Read for structure, then every loop, shape / sketch / document read, recompute and wait:
`ai/actions/animation_actions.py`, `ai/actions/assemble_actions.py`,
`ai/actions/docs_actions.py`, `ai/actions/make_actions.py`, `ai/actions/sheetmetal_actions.py`,
`ai/actions/view_actions.py`, `ai/catalog/animation_tools.py`, `ai/catalog/approach_tools.py`,
`ai/catalog/core_tools.py`, `ai/catalog/create_tools.py`, `ai/catalog/design2_tools.py`,
`ai/catalog/docs_tools.py`, `ai/catalog/drawing_tools.py`, `ai/catalog/history_tools.py`,
`ai/catalog/make_tools.py`, `ai/catalog/manufacture_tools.py`, `ai/catalog/mesh_tools.py`,
`ai/catalog/modify_tools.py` (module-level definitions only, plus their per-call `steps` /
`extra` / title functions).

Opened outside the chunk to establish when code runs or what it costs (not audited): `bodies.py`,
`theme.py`, `neon_icons.py`, `shell.py`, `ai_ui.py`, `ai_panel_ui.py`, `home_ui.py`,
`ai/executor.py`, `ai/geometry_facts.py`, `ai/progress.py`, `ai/workspaces_core.py`,
`ai/catalog/registry.py`, `ai/chat_ui.py`, `ai/chat_core.py`, `plastic_advice.py`,
`drawing.py` (`edge_info`), `doc_epoch.py`, `vr_view.py`, `src/Gui/Tree.cpp`.

## Verification (2026-12-14)

Adversarial check of every finding against the code at the cited lines, their callers and
FreeCAD's own source (`src/App`, `src/Mod/Part/App`, `src/Base`). No source file changed. Scratch
scripts: `.fission180-cache/quest-native/sweep/v01/` (`b1.py`, `snap_undo.py`, `sk.py`). Where they
ran: the sandbox (4 x86_64 cores shared with other agents, no GPU), FreeCAD 1.1.4 AppImage
`freecadcmd`; `find_proto.py` with the system python3. Every cited `path:line` was printed and
matches the quoted code.

**What it means for Luca, in plain words:** the report is right about where the time and memory
go. Three of its suggested fixes need a correction before anyone applies them, or they would
change what Fission does:

- the sketch **chamfer** part of S01-06 (the sketch changes between two chamfers, so it must be
  read again each time);
- the CAM triangles fix of S01-10 (it breaks on an empty shape and the gouge numbers would
  silently disappear);
- the AI-bridge fix of S01-12 (it would let a waiting AI-app call be refused as "busy" while the
  built-in chat works).

The AI snapshots (S01-02) cost much less memory while the design is open than the report says,
because FreeCAD's own Undo already keeps those versions. The real leak is after the design is
closed. The bridge timer (S01-12) is worse than reported: it never stops once AI control has
been on.

| id | verdict | fix as written | corrected saving / note |
|-|-|-|-|
| S01-01 | confirmed | safe | re-measured 394.6 ms -> 0.23 ms at 101 bodies; 101 `solid_bodies` calls from one line |
| S01-02 | confirmed | safe | ~0.5 MB per version while open with undo (+249.8 vs +239.7 MB, 20 changes); ~1.8 MB per version after close; (b) is the main saving |
| S01-03 | confirmed | safe if BoundBox stays eager | ~2 s per edit on 3,000 faces when options changed; defer only Volume / Area |
| S01-04 | confirmed | safe | re-measured ~1.9 ms per index at 2,000 curves (383 ms / 200 -> 3.1 ms) |
| S01-05 | confirmed | safe if Area is read lazily | `_isocurve`'s and `_curvature_comb`'s box is never used (`_curve_rows` ignores `size`) |
| S01-06 | confirmed (delete, `_curve_near`, `_fillet`); `_chamfer` claim wrong | **unsafe for `_chamfer`** | chamfer builds per point (`sketch_actions.py:1184`); use a prefilter margin > 1e-3 |
| S01-07 | confirmed | safe | 50-140 ms per site; the `Solids` repeats save ~0 |
| S01-08 | confirmed | safe | re-measured 6.2-11.6 ms -> 0.12-0.23 ms, identical on 294 queries |
| S01-09 | confirmed | safe if the first import is on the GUI thread | import in `start()`, not in `do_POST` (server thread); alone ~3 ms / 0.6 MB |
| S01-10 | confirmed | **unsafe without guards** | `reshape(-1, 3)` on P, skip empty shapes, `(0, 3, 3)` when nothing |
| S01-11 | confirmed (computed) | safe | minor next to `distToShape` per touching pair |
| S01-12 | confirmed, worse | **unsafe as written** | timer never stopped by `stop()`; server poll leaves ~2 wake-ups/s; start/stop the timer instead of calling `_pump` from a signal |

**Coverage:** chunk 1 of `.fission180-cache/quest-native/sweep/chunks.json` lists 40 files; the
report's "Files read" lists the same 40 (22 read closely, 18 for structure), none missing, none
extra (checked by script).

**Not covered by the report, found while checking (for wave 2, same areas):**

- `ai/bridge.py:382-400`: `stop()` leaves the 50 ms timer running (see S01-12).
- `ai/actions/analysis_actions.py:792`: `_curve_rows`' `size` argument is unused, so both callers
  compute a whole-part BoundBox for nothing (`:834`, `:876`).
- `ai/executor.py:1020-1046` `shape_signature`, run before and after every `edit_step`
  (`timeline_actions.py:491`), measures every changed body's volume and area again (new shape,
  so not cached). It is outside this chunk (`executor.py`); it is the next cost of edit_step once
  S01-03 is fixed.
- `ai/executor.py:758-767`: `_BUILDERS` (the step builder per design, with its object
  references) is also kept after a design is closed in the window. S01-02 (b) drops it too,
  because `executor.forget` pops it.
