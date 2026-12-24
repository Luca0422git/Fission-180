# Efficiency sweep, chunk 13 (sketch_chamfer_core ... sketch_palette: 49 files, 28,506 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/` or `docs/`.

## For Luca, in plain words

This chunk is the open sketch: Fusion's sketch mode on top of FreeCAD's Sketcher, the inference
(guides, snaps), the palette, and Fission 180's own sketch tools (the constraints, Sketch
Dimension, Trim / Extend / Break, Fillet, Chamfer, Offset, Mirror, Move/Copy, the extra drawing
tools). It runs while you draw, so its cost is felt as lag under the pointer.

One habit causes most of the trouble. Asking FreeCAD for `sketch.Geometry` does not hand back the
sketch's curves: it builds a **fresh copy of every curve of the sketch** each time (FreeCAD's
C++ clones each one). The code often asks for one curve as `sketch.Geometry[i]` inside a loop, so
it copies the whole sketch once per curve looked at. On a 350-curve sketch that is about 120,000
curve copies for one thing.

What that means on the Quest (here = this sandbox's x86 cores; the Quest is a guess of 3 to 5
times slower per core for this kind of work, as the other sweep reports assume):

1. **The constraint tools (Coincident, Parallel, Tangent, Equal, Symmetry ... all 12), the 2- and
   3-Tangent circles, Fillet, Chamfer, Mirror's line pick, Move/Copy and Scale freeze while you
   just move the pointer**: 20 ms per mouse move on a 120-curve sketch and 120 ms on a 350-curve
   one here (Move/Copy: 8 and 82 ms). On the Quest that is a stutter on every hand movement. The
   fix remembers each curve's kind once per sketch change: 0.1 ms, same answers (S13-01).
2. **Every click that adds something in a sketch** (each line of a chain, each constraint) runs a
   check for a FreeCAD trim bug that copies the whole sketch twice per Coincident: 51 ms on the
   small sketch, **0.56 s** on the big one, after every click. Reading the curves once: 0.5 and
   1.6 ms (S13-02).
3. **A double-click in a sketch** (to edit a dimension, or Fusion's chain select on a curve) looks
   for the dimension under the pointer the same wasteful way: 28 ms / 0.28 s here (S13-03).
4. **Opening a sketch that has hidden helper lines** (a circular pattern, an offset), and OK in
   Offset or Circular Pattern, walks the whole 3D scene node by node in Python: **0.56 s** on a
   150-part test scene in real FreeCAD; walking only the sketch's own part of the scene finds the
   same nodes in 14 ms (S13-04).
5. Previews copy the whole sketch once per highlighted curve on every move: dragging Offset's
   arrow with 60 curves picked costs 23 ms per step on the big sketch (S13-05).
6. Smaller but constant: looking for scene nodes that do not exist searches the whole 3D scene
   (1 ms each on a 10,000-node scene, 0.04 ms when the search starts at the sketch's part); the
   "Show Points/Dimensions..." switches then cost 5.8 ms five times a second, forever, while one
   of them is off (S13-06). Trim/Break hover re-intersects the curve with every other curve on
   every move (S13-08); the circumscribed polygon tool polls the whole window 33 times a second
   (S13-10); four timers wake the CPU 13 to 22 times a second while a sketch is just open
   (S13-12).

Nothing here holds large amounts of memory: the costs are CPU (lag and battery). Every fix gives
the same results as today; each names the test that proves it. The pattern is general: wave 2
could add one rule to the code review ("never `sketch.Geometry[i]` / `len(sketch.Geometry)` in a
loop or a mouse handler; `GeometryCount`, `ConstraintCount`, `getPoint` are free").

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents, no GPU, Mesa llvmpipe. FreeCAD 1.1.4 AppImage
(`.fission180-cache/freecad/squashfs-root`): `freecadcmd` for the headless measurements, the real
GUI under `xvfb-run` for the scene and widget ones (stock FreeCAD with a throw-away profile; the
Fission modules imported from the repository). Scripts and raw output:
`.fission180-cache/quest-native/sweep/s13/` (`m_geo.py`, `m_pick.py`, `m_objects.py`,
`m_trim.py`, `m_scene.py`, `m_param.py`, `m_offset.py`, `m_finish.py`, `m_observer.py`,
`m_qt.py`, `m_style.py`, `g_scene.py` -> `g_scene.out`, `g_apply.py` -> `g_apply.out`).

Test sketches: "small" = 25 closed squares (100 lines, 100 Coincident) + 20 circles = 120
curves, 150-175 constraints; "big" = 75 squares + 50 circles = 350 curves, 450-525 constraints.
Real-GUI scene: 150 `Part::Box` + an open sketch of 120 lines = 10,448 Coin nodes (counted with
an `SoSearchAction` over the view's scene graph). Times are medians of 3 to 200 runs (min and max
in the script output). Quest numbers are **guesses** (3-5x this sandbox per core for CPython and
OpenCASCADE). Unit costs that every finding uses (`m_geo.py`, small / big sketch):

| read | small | big |
|-|-|-|
| `sketch.Geometry` or `len(sketch.Geometry)` (every curve cloned, `src/Mod/Part/App/PropertyGeometryList.cpp:149-156`, `Geometry.cpp:4839-4842`) | 0.103 ms | 0.338 ms |
| `sketch.GeometryFacadeList` (cloned too, `src/Mod/Sketcher/App/SketchObjectPyImp.cpp:2524-2536`) | 0.127 ms | 0.388 ms |
| `sketch.Constraints` (copied, `PropertyConstraintList.cpp:254-261`, `Constraint.cpp:104-107`) | 0.025 ms | 0.078 ms |
| `sketch.GeometryCount`, `sketch.ConstraintCount` (`SketchObjectPyImp.cpp:2508-2516`), `sketch.getPoint(g, pos)` | 0.001 ms | 0.001 ms |

## Findings (ranked by expected saving on the Quest)

### S13-01 Pick tools copy the whole sketch once per curve under test, on every mouse move

- **When**: every mouse move while one of these runs: the 12 constraint tools
  (`sketch_constrain_tools.TOOLS`), Fix/Unfix, 2-Tangent / 3-Tangent Circle, Fillet, Chamfer,
  Mirror (picking the mirror line), Move/Copy and Scale (picking objects), and Sketch Dimension's
  hover snap on a middle.
- **Evidence**: `sketch_draw.Geometry.curve_at` (`sketch_draw.py:181`) and `curves_under`
  (`sketch_draw.py:198`) call `_type_of(self.sketch, geo)` for EVERY curve of the sketch when
  `kinds` is given; `_type_of` (`sketch_draw.py:202-208`) is `sketch.Geometry[geo].TypeId`, a
  copy of all curves per call, so O(n^2) curve clones per move. Callers per move:
  `PickConstraint.moved -> item_at -> candidates` (`sketch_constrain_tools.py:646-647, 529-532,
  520`), then `fits -> kind_of -> draw._type_of` once or twice per candidate
  (`sketch_constrain_tools.py:538-542`, `Fix.item_at` `:1490`); `_LinePicker.moved`
  (`sketch_draw_tools.py:360-367`, `curve_at(..., kinds=LINE)` at `:363-365`); Fillet
  `_what_at` (`sketch_fillet_tool.py:379-399`, called from `moved` `:622-627`); Chamfer
  `_what_at` (`sketch_chamfer_tool.py:246-248`, from `moved` `:480-484`); Mirror `_line_at`
  (`sketch_mirror_tool.py:150`, from `moved` `:217-219`); Move/Copy and Scale
  `ObjectsTool._object_at` calls `self._type(geo)` = `sketch.Geometry[geo].TypeId`
  (`sketch_move_tool.py:407-410`) for every line start vertex (`:419-420`), from `moved`
  (`:515-521`); `DrawTool.snap` (`sketch_draw.py:1438`) on a middle.
  Measured (`m_pick.py`, `m_objects.py`):

  | per mouse move | small | big | with the kinds kept |
  |-|-|-|-|
  | `curves_under(raw, tol, kinds=CURVES)` (constraint tools) | 19.5 ms | 117.6 ms | 0.08 / 0.14 ms |
  | `curve_at(raw, tol, kinds=LINE)` (tangent circles, Fillet, Chamfer, Mirror) | 18.8 ms | 119.1 ms | same order |
  | Move/Copy, Scale `_object_at` | 8.3 ms | 82.0 ms | 0.9 / 2.9 ms (rest: S13-09) |

  Same answers checked (`same answer: True`). Quest (guess): 60-600 ms per move: the pointer
  visibly stalls on any sketch of real size.
- **Fix**: `sketch_draw.Geometry.__init__` already walks `sketch.Geometry` and
  `sketch.ExternalGeo` once (`sketch_draw.py:141-162`): record `self.types = {i: geo.TypeId}` for
  every own curve (hidden helpers too, before the `continue` at `:142`) and `{-1 - k: TypeId}`
  for every entry of `list(sketch.ExternalGeo)` (axes included: `_type_of` maps -1, -2, -3... to
  index 0, 1, 2...). `curve_at` / `curves_under` use `self.types.get(geo, "")`. Add
  `DrawTool.type_of(geo)` = `self.geometry().types.get(geo, "")` and use it in
  `PickConstraint.kind_of`, `Fix.item_at` / `Fix.plan`, `Dimension.kind_of` /`_word`,
  `ObjectsTool._type`, `sketch_mirror_tool._type`, `SketchOffset._usable`, `snap()`'s middle
  test. The Geometry object is already dropped synchronously on every change of the sketch's
  Geometry / Constraints / ExternalGeo / Placement (`sketch_mode.py:660-670 -> 1195-1199 ->
  sketch_draw.py:1165-1167`), so the kinds are always the sketch's.
- **Saving**: 99% of the per-move time of these tools (19.5 -> 0.08 ms small, 118 -> 0.14 ms big).
- **Behaviour risk**: none if the cache is the Geometry object's (rebuilt on every change). Keep
  `_type_of` for one-off calls outside a tool.
- **Test**: unit test on a 350-curve sketch comparing `curves_under`/`curve_at` with and without
  kinds against the old functions; GUI scenarios `book_sketch_b_constraints`,
  `book_sketch_b_constraints2`, `book_sketch_b_dimension`, the Move/Copy, Fillet, Chamfer and
  Mirror scenarios; a timing check (one `moved()` on a 350-curve sketch under 5 ms here).
- **Verification (2026-12-14): CONFIRMED.** Code read: `sketch_draw.py:181` and `:198` call
  `_type_of` (`:202-208`, `sketch.Geometry[geo]`) once per hit entry; per move from
  `PickConstraint.moved -> item_at -> candidates` (`sketch_constrain_tools.py:646, 529-532, 520`),
  Fillet / Chamfer `moved -> _what_at` unconditionally (`sketch_fillet_tool.py:622-626`,
  `sketch_chamfer_tool.py:480-484`), `_LinePicker.moved` (`sketch_draw_tools.py:360-365`),
  Move/Scale `_object_at -> _type` per vertex (`sketch_move_tool.py:407-420`). FreeCAD clones
  every curve on each read (`PropertyGeometryList.cpp:149-156`, `Geometry.cpp:4839-4842`).
  Re-measured independently (`.fission180-cache/quest-native/sweep/v13/v_pick.py` ->
  `v_pick.out`, freecadcmd 1.1.4, sandbox): `curves_under(kinds=CURVES)` 12.9 ms (120 curves) /
  124.5 ms (350), kinds kept 0.044 / 0.120 ms; `curve_at(kinds=LINE)` 12.9 / 153 ms; same answers
  at 105 of 105 pointer positions on both sketches (the report checked one). The proposed map
  `-1 - k -> list(sketch.ExternalGeo)[k]` is exactly `_type_of`'s; the cache lives in the
  Geometry object, which every tool drops on change (`DrawTool.changed`, `sketch_draw.py:1165-1167`;
  the subclasses that override `undone()` without `super()` still set `_geometry = None`:
  Chamfer `:129-131`, Fillet `:290-292`, Mirror `:96-98`, Dimension `:692-693`). Fix keeps
  behaviour. Saving as stated (~99% of hover time).

### S13-02 Every commit in an open sketch runs a trim-repair check that copies the sketch twice per Coincident

- **When**: per operation: after every committed step in an open sketch (each line of a chain,
  each constraint, each tool's OK, each drag release): `settled("commit")` schedules `_repair`
  (`sketch_mode.py:1240-1243`), which calls `sketch_fix.bad_coincidences` (`sketch_mode.py:1409`).
- **Evidence**: `sketch_fix._closed` (`sketch_fix.py:124-130`) does `len(sketch.Geometry)` and
  `sketch.Geometry[geo_id]` (two full copies) and is called for each Coincident constraint
  (`sketch_fix.py:137-143`). Measured (`m_geo.py`): 51.5 ms (120 curves, 100 Coincident) and
  560.7 ms (350 curves, 300 Coincident) per commit; the same function reading the geometry once:
  0.46 ms and 1.56 ms, same result (`same answer: True`). Quest (guess): 0.15-0.25 s after every
  click on a modest sketch, 2-3 s on a big one.
- **Fix**: in `bad_coincidences`, `geometry = sketch.Geometry` once and `count = len(geometry)`;
  `_closed(geometry, count, geo_id)` reads `geometry[geo_id]`. Optionally skip the walk when no
  closed curve exists (`any(g.TypeId in CLOSED_CURVES ...)` from the same list).
- **Saving**: 99% (51 -> 0.5 ms; 561 -> 1.6 ms per commit).
- **Behaviour risk**: none (same data, read once; the function changes nothing).
- **Test**: `Fission180Tests/unit` test of `bad_coincidences` / `repair` on a trimmed circle
  (existing core patch #7 case) plus the timing above; GUI scenarios that trim
  (`book_sketch_b_modify`).
- **Verification (2026-12-14): CONFIRMED, line numbers corrected.** `sketch_fix.py` has 52 lines:
  `_closed` is `sketch_fix.py:16-22` and the loop `:29-35` (not `:124-130` / `:137-143`). It is
  worse than "twice per Coincident": in the usual line-end-to-line-start case both branches run
  (`SecondPos` and `FirstPos` in (1, 2), the second curve not closed), so 4 full copies per
  Coincident. Caller verified (`sketch_mode.py:1242` schedules `_repair`, `:1409` calls it; every
  commit of the sketch's document). Re-measured (`v_pick.out`): 42.1 ms (120 curves, 100
  Coincident) / 412 ms (350, 300); the read-once version returns the same list on a real
  malformed case (Coincident to a full circle's start: `[(0, 1, 1, 0)]` both). Note for the
  test: there is no existing unit test of `sketch_fix` (only the GUI scenario
  `Fission180Tests/gui/scenarios/sketch_spline_luca.py` mentions it): wave 2 writes it.
  `ai/ops/sketch_ops.py:84` (`repair`) gains too.

### S13-03 A double-click in a sketch re-reads all constraints and curves for each constraint

- **When**: per event: every left double-click on the 3D view of an open sketch that is not on a
  preselected dimension, which includes Fusion's chain-select double-click on a curve:
  `_ViewFilter` (`sketch_mode.py:2589-2592`) -> `double_clicked` (`:2262-2302`) ->
  `sketch_dimension_tool.dimension_at` (`sketch_dimension_tool.py:874-933`).
- **Evidence**: `dimension_at` walks every constraint (`:896`) and calls `label_point`
  (`:849-867`, reads `sketch.Constraints[index]` = a copy of all constraints) and
  `measured_points` (`:818-846`, `sketch.Constraints[index]` again plus `ctools.point_of` ->
  `build.geometry` -> `sketch.Geometry[geo]`, a copy of all curves, two or three times); radius
  and diameter go through `sketch_mode.label_point` (`sketch_mode.py:1029-1042`, same reads) and
  `sketch.Geometry[c.First]` (`sketch_dimension_tool.py:903`). Measured (`m_pick.py`,
  `label_point` + `measured_points` for every constraint): 27.6 ms (175 constraints) and 281.8 ms
  (525 constraints), O(constraints x (constraints + curves)). Quest (guess): 0.1-1.4 s per
  double-click.
- **Fix**: read `cons = sketch.Constraints` and `geos = sketch.Geometry` once in `dimension_at`
  and give `label_point`, `measured_points`, `sketch_mode.label_point` and `ctools.point_of`
  optional `constraints=` / `geometry=` arguments (default: read as today). For points,
  `sketch.getPoint(geo, pos)` is O(1) (0.001 ms) where `point_of` costs 0.15 / 0.41 ms.
- **Saving**: about 99% (estimate from the unit costs: one copy of each list instead of 3-4 per
  constraint).
- **Behaviour risk**: none; `getPoint` must be checked against `point_of` for every curve kind
  (points, ellipses, axes) before it replaces it.
- **Test**: unit test comparing `dimension_at` hits on rotated / slanted dimensions with the old
  function (sf/book-sketch-b cases); GUI scenarios `book_sketch_b_dimension`,
  `book_sketch_a_select` (chain double-click).
- **Verification (2026-12-14): CONFIRMED.** `dimension_at` (`sketch_dimension_tool.py:874-933`)
  calls `label_point` (which reads `Constraints[index]` and calls `measured_points`, another
  `Constraints[index]`) and then `measured_points` again: 3 constraint-list copies per
  non-radius constraint, plus curve copies for distances. Caller verified
  (`sketch_mode.py:2589-2592 -> 2262-2302`); it runs per double-click only (rare, but a visible
  stall). Re-measured (`v_pick.out`, the same loop without the pixel maths): 24.5 ms (150
  constraints) / 302 ms (450). **getPoint caveat, checked**: `sketch.getPoint` differs from
  `ctools.point_of` for positions a curve does not have: circle / ellipse pos 1 or 2 (getPoint
  gives a rim point, point_of None), a sketch point at pos 0 (getPoint (0, 0), point_of its
  X, Y), pos 0 / 3 of lines, splines, axes ((0, 0) vs None); valid pairs agree (line 1/2, arc
  1/2/3, ellipse 3, point 1-3, spline 1/2, axes 1/2). Inside `dimension_at` the positions come
  from FreeCAD's own Distance constraints (valid), so the swap is safe there; anywhere else keep
  `point_of`'s None for positions the curve type does not have. The read-once part is safe as is.

### S13-04 Hidden helper lines: a Python walk of the whole 3D scene on sketch open

- **When**: per design/sketch open: opening a sketch that has hidden helper lines (circular
  pattern spokes, offset square lines: `sketch_helpers.opened`, `sketch_helpers.py:434-443`), and
  per operation after OK in Offset and Circular Pattern (`sketch_helpers.made`, called from
  `sketch_offset_tool.py:652`, `sketch_pattern_tool.py:867`).
- **Evidence**: `install` (`sketch_helpers.py:309-333`) calls `_find(coin, view.getSceneGraph(),
  ...)` (`:285-294`), a recursive Python walk that wraps every Coin node of the whole scene
  (every part of the design) to compare its name. Real FreeCAD GUI, 10,448 nodes (`g_scene.out`):
  560.5 ms; the same walk started at the sketch's `Sketch_EditRoot` node finds the same 6 nodes in
  13.9 ms. Synthetic scenes (`m_scene.py`): 195 ms (5,036 nodes), 729 ms (17,036 nodes) vs 36 /
  32 ms. Quest (guess): 2-3 s added to opening such a sketch.
- **Fix**: start the walk at `sketch_mode.find_node(root, "Sketch_EditRoot")[0]` (an
  `SoSearchAction`, 0.12 ms; FreeCAD puts every line set and point set of the open sketch under
  that node: `src/Mod/Sketcher/Gui/EditModeGeometryCoinManager.cpp` CurvesGroup / PointsGroup
  added to `EditRoot`), falling back to the whole scene when it is not found.
- **Saving**: 97% (560 -> 14 ms).
- **Behaviour risk**: none for the nodes it looks for (they only exist under the edit root).
- **Test**: the scenarios that check `sketch_helpers.nodes(view)` (circular pattern, offset with
  square lines); `book_sketch_b_pattern`.
- **Verification (2026-12-14): CONFIRMED, line numbers corrected.** `sketch_helpers.py` has 264
  lines: `_find` is `:97-106`, `install` `:121-145` (the whole-scene walk at `:134`), `opened`
  `:246-255`, `made` `:258-264` (callers `sketch_mode.py:876`, `sketch_offset_tool.py:652`,
  `sketch_pattern_tool.py:867` verified). FreeCAD side verified: `EditModeCoinManager.cpp:885-888`
  names the node `Sketch_EditRoot`; `EditModeGeometryCoinManager.cpp:620, 624` put PointsGroup /
  CurvesGroup under it; the names looked for are made at `:663` (`PointSet<i>`) and `:754`
  (`CurvesLineSet<i*10+t>`), nowhere else. Timing not re-run (needs the GUI); `g_scene.out`
  (560.5 vs 13.9 ms, 6 nodes both ways) is consistent with the code. Runs only for sketches with
  hidden helpers (`any_hidden`) and after Offset / Circular Pattern OK. Fix keeps behaviour.

### S13-05 Previews and hover copy the whole sketch once per highlighted curve, on every move

- **When**: every mouse move / drag step in Sketch Dimension, the constraint tools, the
  tangent-circle tools, Trim/Extend/Break, Fillet, Chamfer and Offset.
- **Evidence**: `draw.curve_points` (`sketch_draw.py:416-428`) -> `sketch_build.geometry`
  (`sketch_build.py:618-622`) -> `sketch.Geometry[geo]`: 0.154 / 0.380 ms per call (small / big,
  `m_pick.py`); `ctools.point_of` (`sketch_constrain_tools.py:368-388`): 0.151 / 0.406 ms per call.
  Callers per move: `Dimension.moved` (`sketch_dimension_tool.py:521-539`, one per pick and the
  hover), `pick_at` -> `kind_of` per pick and per candidate (`:165-169`, `:138-145`), and
  `_tell()` at `:545` runs `prompt()` which computes `_spec` again (`:126`) with its own
  `build.geometry` / `point_of` reads (`:257-262`, `:227-232`); `PickConstraint.moved ->
  _shape` per pick and hover (`sketch_constrain_tools.py:648-661`); `_LinePicker.moved ->
  picked_lines / line_ends` (`sketch_draw_tools.py:344-357, 360-383`); Fillet `_show_now` / `_cap` / `_arc`
  per corner (`sketch_fillet_tool.py:533-546, 583-590, 750-755`); Chamfer `_show_now`
  (`sketch_chamfer_tool.py:627-643`); Offset `_show_now` per picked curve on every drag step of its
  arrow (`sketch_offset_tool.py:564`); `TangentArc._start` (`sketch_draw_tools.py:481`,
  `self.sketch.Geometry[key[0]]` on every move at step 0). Examples from the unit
  costs: Offset with 60 picked curves on the big sketch, 60 x 0.38 = 23 ms per drag step; Sketch
  Dimension with one line picked, about 10 full copies per move = 3.4 ms (big sketch). Offset also
  computes the same offset three times per drag step (`_held` -> `core.works`, `results`,
  `_arrow_spot` -> `results`: `sketch_offset_tool.py:304-343, 441-462, 570-575`): 0.32 ms per extra
  pass for a 60-line chain (`m_offset.py`).
- **Fix**: a per-tool polyline cache keyed by curve index, emptied in `changed()` / `undone()`
  (Move/Copy already does it: `ObjectsTool.poly`, `sketch_move_tool.py:437-440`): move it into
  `DrawTool` and route `curve_points` callers through it; `point_of` via `sketch.getPoint`;
  `Dimension.moved` keeps the `Spec` it computed for the cursor and `prompt()` reuses it;
  `_arrow_spot(d, results)` takes the results `_show_now` already has.
- **Saving**: 23 -> ~0 ms per Offset drag step (60 curves, big sketch); ~3 ms per Dimension move.
- **Behaviour risk**: the cache must be emptied on every sketch change (`changed()` is called
  synchronously by the session) and on undo/redo (`undone()`).
- **Test**: the Offset, Fillet, Chamfer, Dimension GUI scenarios (preview polylines are recorded
  in `tool.state()["preview"]`, compared before/after).
- **Verification (2026-12-14): CONFIRMED with corrections to "every move".** Per move for real:
  `Dimension.moved` (`sketch_dimension_tool.py:521-545`), `PickConstraint.moved -> _shape`
  (`sketch_constrain_tools.py:646-661`), `_LinePicker.moved` (`sketch_draw_tools.py:360-367`),
  and Offset's arrow drag (`dragged -> _drag -> _show -> _show_now`, `sketch_offset_tool.py:481-512,
  553-564`; the triple offset computation `:304-343`, `:441-448`, `:570-575` verified). Not per move:
  Fillet and Chamfer call `_show()` only when the hover key changes (`sketch_fillet_tool.py:627-633`,
  `sketch_chamfer_tool.py:485-491`), Offset hover only when the hit changes (`:420-427`);
  `TangentArc._start` reads Geometry only when the snap is on a curve end (`sketch_draw_tools.py:478-481`).
  The headline example (Offset drag, 60 curves) stands. Fix: empty the cache in
  `DrawTool.changed()` (called synchronously for every Geometry / Constraints change, undo and redo
  included; Move `:379-380` and Offset `:123-124` call `super().changed()`); safest is to key it to
  the Geometry object, as `own_curve` does (`sketch_modify_tools.py:78-81`). For `getPoint` see the
  caveat under S13-03.

### S13-06 Node searches that miss walk the whole 3D scene; the display switches pay it 5 times a second

- **When**: per operation (after every sketch change, `SketchSession._refreshed`,
  `sketch_mode.py:1204-1218`) and idle (every 200 ms while any of Show Points / Dimensions /
  Constraints / Projected Geometries is off, `sketch_mode.py:3516-3518, 3533-3537`).
- **Evidence**: `find_node` (`sketch_mode.py:964-980`) searches `view.getSceneGraph()`, the whole
  design, with `setSearchingAll(True)`. FreeCAD keeps the open sketch's nodes in the viewer's
  `EditingRoot`, which comes before every part of the design (`src/Gui/View3DInventorViewer.cpp:
  607-615`; the nodes are moved there by `setupEditingRoot`, `:1013-1037`, called from
  `src/Mod/Sketcher/Gui/ViewProviderSketch.cpp:3893`), so a search for a node that exists stops
  early, but one that does not exist visits every node. Real GUI, 10,448 nodes (`g_scene.out`):
  a miss costs 1.02-1.05 ms over the whole scene, 0.043 ms from `EditingRoot`; a hit 0.11-0.20 ms
  either way. Misses in this chunk: `DisplayOptions._styles` looks up `PointsDrawStyle0..3`
  (`:3547-3550`) and FreeCAD 1.1.4 names only 0 and 1 (`g_apply.out`: 2 and 3 absent), two misses
  per apply; `ControlFrames.update` looks up its own node on every refresh even when no spline
  needs a frame (`:4078`, a miss in almost every sketch). Measured `DisplayOptions.apply`
  (`g_apply.out`): 4.7 ms per sketch change with every option shown (the default), 5.8 ms per
  tick with Show Points off = 29 ms of CPU per second while the sketch just sits there.
- **Fix**: (a) `SketchSession` finds the viewer's `EditingRoot` once (`find_node(root,
  "EditingRoot")`; the viewer owns that node for its whole life, unlike the edit nodes under it,
  so keeping it is safe) and every lookup of an edit node in this chunk searches from it
  (`DisplayOptions`, `FixedColour`, `ControlFrames`, `PolygonPreview`, `Inference._polylines`,
  `DiameterSigns._fields`); (b) `_styles` skips its six lookups when no option is hidden and
  `saved_styles` is empty (the loop does nothing then: `:3549-3560`); (c) `ControlFrames.update`
  returns before searching when there are no lines and `self.drawn` is empty.
- **Saving**: per change about 2.5-3 ms of the 4.7 ms; per idle tick 5.8 -> ~1.5 ms (estimate:
  the two misses become 0.04 ms, the six style hits disappear only when nothing is hidden).
- **Behaviour risk**: none for (a) and (c); (b) is a no-op skip.
- **Test**: GUI scenario for the palette's Show switches (book_sketch_c_grid / palette scenarios),
  `sketch_dimension_signs` tests, spline control-frame tests (`ControlFrames.drawn`).
- **Verification (2026-12-14): CONFIRMED, idle saving revised.** `find_node` (`sketch_mode.py:964-980`)
  searches the whole scene; `EditingRoot` verified (`View3DInventorViewer.cpp:607-615`, kept for the
  viewer's life `:750`; `setupEditingRoot` `:1014-1037`). But `g_scene.out` shows the EditingRoot start
  helps only misses (1.02-1.05 -> 0.043 ms); hits barely change (0.154 -> 0.125, 0.133 -> 0.120,
  0.197 -> 0.191 ms). So with Show Points off each 200 ms tick goes about 5.8 -> 3.8 ms (the two
  misses go; the four style hits, ConstraintGroup and the rest stay), ~10 ms CPU/s saved, not
  5.8 -> 1.5. Per change with everything shown, (b) + (a) + (c) do give ~3-4 ms. Notes: the number
  of `PointsDrawStyle<i>` nodes is FreeCAD's coin layer count (`EditModeGeometryCoinManager.cpp:656`),
  so `PointsDrawStyle2` exists in sketches that use Fission's hidden layer 2 (the miss count varies;
  the fix is unaffected); (b) must skip only the lookup loop, `_projected_curves` (`:3561`) still
  runs; a kept EditingRoot proxy must be dropped with the view (Fission crashed before touching
  deleted nodes: `sketch_mode.py:3965-3966, 4015-4017`).

### S13-07 Inference rebuilds its snap lists with one sketch copy per spline helper

- **When**: per operation: the first mouse move after each sketch change while drawing with
  FreeCAD's tools (`Inference.invalidate`, `sketch_mode.py:1196-1197`; rebuild in
  `sketch_infer.py:752-809`), and the same lists in `sketch_draw.Geometry` for Fission's tools.
- **Evidence**: `helper_circles` (`sketch_infer.py:772-776`) evaluates `len(sketch.Geometry)` and
  `sketch.Geometry[i]` for every InternalAlignment helper (two full copies each); then the curves
  are read twice more (`:782`, `:802`) and `sketch_helpers.hidden` clones the facade list
  (`sketch_helpers.py:241-247`: 0.84 / 3.86 ms, `m_pick.py`). Measured (`m_pick.py`, a 20-pole
  spline with its control circles, 159 curves): `helper_circles` 9.89 ms -> 0.146 ms reading the
  geometry once (same set).
- **Fix**: `geometry = sketch.Geometry` once at the top of `_geometry()`, used for
  `helper_circles` and both loops.
- **Saving**: ~10 ms per change with one shown spline (more with several or bigger sketches).
- **Behaviour risk**: none.
- **Test**: `sketch_infer` unit tests; spline scenarios (`book_sketch_a_fit`).
- **Verification (2026-12-14): CONFIRMED.** `sketch_infer.py:772-776` reads `len(sketch.Geometry)` and
  `sketch.Geometry[i]` per InternalAlignment helper. Re-measured (`v_misc.py` -> `v_misc.out`, 69
  curves incl. an 18-point interpolated spline with 38 helpers): 4.06 ms -> 0.055 ms, same set.
  (The report's `sketch_helpers.py:241-247` for `hidden` is `sketch_helpers.py:44-60`.)

### S13-08 Trim / Break hover intersects the curve with every other curve on every move

- **When**: every mouse move while Trim or Break runs (`sketch_modify_tools.py:148-161`,
  `362-381`).
- **Evidence**: `build.piece` (`sketch_build.py:423-446`) calls `intersections`
  (`sketch_build.py`, def above `piece`) which runs an OpenCASCADE `intersectCC` against every
  curve of the sketch and re-reads the geometry and helpers. Measured (`m_trim.py`): 1.29 ms (121
  curves) and 6.20 ms (351 curves) per move while the pointer stays on the same curve.
- **Fix**: in `_CurveTool`, cache `intersections(sketch, geo)` per hovered curve (a dict emptied
  in `changed()` / `undone()`, as `own_curve` already does for the helpers,
  `sketch_modify_tools.py:78-81`) and give `piece` the cached cuts (the callee is chunk
  `sketch_build`'s: one optional argument).
- **Saving**: ~1.2 / 5.7 ms per move after the first on a curve.
- **Behaviour risk**: a drag-trim changes the sketch between moves: `changed()` empties the cache
  first (the session calls it synchronously).
- **Test**: Trim / Break GUI scenarios (red piece preview polylines unchanged).
- **Verification (2026-12-14): CONFIRMED.** `Trim.moved` (`sketch_modify_tools.py:148-161`) and
  `Break.moved` (`:362-381`) call `build.piece` -> `intersections` (`sketch_build.py:398-420`,
  `intersectCC` against every curve from `curves()` `:372-389`) on every move. Re-measured
  (`v_pick.out`): 1.47 ms (121 curves) / 5.0 ms (351). After the cache, `piece` (`:428`),
  `piece_points` and `Break.moved` (`:374`) still read Geometry (~3 copies), so the saving is about
  1.0 / 4.0 ms per move. `_CurveTool` does not override `changed()`, so `DrawTool.changed` (called
  synchronously on every change, drag-trim and undo included) can empty the cache. Fix keeps
  behaviour.

### S13-09 Move/Copy, Scale and Mirror recompute the helper list on every mouse move

- **When**: every mouse move while picking objects (`sketch_move_tool.py:417`,
  `sketch_mirror_tool.py:135`).
- **Evidence**: `_helpers()` = `sketch_build.internal_geometry` (`sketch_move_tool.py:402-405`,
  `sketch_mirror_tool.py:126-129`): a constraint copy plus `sketch_helpers.hidden` (facade clone).
  Measured (`m_objects.py`): 0.76 ms (120 curves), 2.43 ms (350 curves) per move.
- **Fix**: keep it with the Geometry object, as `_CurveTool.own_curve` does
  (`sketch_modify_tools.py:78-81`).
- **Saving**: 0.8-2.4 ms per move (together with S13-01: Move/Copy hover 82 ms -> ~0.5 ms).
- **Behaviour risk**: none (rebuilt with the Geometry on every change).
- **Test**: Move/Copy, Scale and Mirror box / click selection scenarios.
- **Verification (2026-12-14): CONFIRMED** (code only, not re-timed): `ObjectsTool.moved`
  (`sketch_move_tool.py:515-524`) -> `_at` -> `_object_at` -> `_helpers()` (`:402-405, 416`) on every
  move while picking objects; Mirror `moved` (`sketch_mirror_tool.py:217-221`) -> `_object_at`
  (`:131-135`). Keeping the set with the Geometry object as `own_curve` does is behaviour-neutral.

### S13-10 Circumscribed polygon: a 30 ms poll scans the main window and rewrites the preview

- **When**: per frame (33 times a second) while FreeCAD's polygon tool runs in Fission's
  circumscribed form (`PolygonPreview`, `sketch_mode.py:3917-3955`).
- **Evidence**: every tick `polygon_tool_active()` lists every widget of the main window and asks
  each for its class name (`sketch_mode.py:3819-3833`): 1.65 ms on stock FreeCAD's 709 widgets
  (`g_scene.out`; Fission's ribbon and panels add more: not measured), 0.5 / 3.2 ms for 1,000 /
  4,000 synthetic widgets (`m_qt.py`); then `_draw` does 2-3 `find_node` (0.12 ms each) and writes
  the preview coordinates (`:4009-4010`) even when they did not change, which makes Coin notify
  and the view redraw 33 times a second with a still pointer. About 2-3 ms x 33 = 70-100 ms of CPU
  per second here.
- **Fix**: keep the `TaskSketcherTool` widget once found (check it with `_is_valid`, scan again
  only when it is gone: the way `_spline_panel_shown` does, `sketch_mode.py:1762-1787`); write
  `coords` / `numVertices` only when `out` differs from the last written.
- **Saving**: ~90% of the poll's CPU; no redraws while nothing moves.
- **Behaviour risk**: none.
- **Test**: the circumscribed polygon scenario (preview corners on edge middles), and
  `polygon_tool_active` after the tool ends (`_idle` count).
- **Verification (2026-12-14): CONFIRMED; the fix as written is incomplete.** Poll and scan verified
  (`sketch_mode.py:3917-3955`, `3819-3833`). `_draw` also writes `self.draw_style.lineWidth` on
  every tick (`sketch_mode.py:3985`) and searches for its own node (`:3968`). Coin's single-value
  `setValue` always notifies, even with the same value (Coin `SoSubField.h:150-155`:
  `this->value = valuearg; this->valueChanged();`), so guarding only coords / numVertices still
  leaves a redraw 33 times a second: guard the lineWidth write too. Runs only while FreeCAD's
  polygon tool runs in the circumscribed form.

### S13-11 Per-move small costs: parameter reads, node searches and repaint pokes

- **When**: every mouse move while drawing with FreeCAD's tools (Inference) or Fission's tools
  (`DrawTool.snap`), and after every mouse event while anything in the sketch is fixed or has a
  centerline diameter.
- **Evidence**: `Inference._plan` / `_infer` read 8 settings (`sketch_infer.py:345, 353, 695-706`,
  each an `App.ParamGet` + `Get*`, `:129-134`), `_pick_pixels` 4-6 times (`:1818-1827`),
  `snap_pixels`, `grid_reach`, `_grid_size` (`:1830-1900`): the 16 reads of one move cost 85 us
  here (`m_param.py`). `_polylines` (`:620-638`) runs 2 `find_node` and is called twice per move
  (`:321`, `:670`): ~0.5 ms (0.12-0.15 ms per hit, `g_scene.out`). `DrawTool.snap` reads 6-7
  settings per move (`sketch_draw.py:1429-1451`). `FixedColour.poke` -> `apply` after every mouse
  event (`sketch_mode.py:2462-2463, 2542-2545, 3685-3700`): 0.23 ms with one fixed curve
  (`g_apply.out`), 3 `find_node`. `DiameterSigns.poke` -> `_fields` (`sketch_dimension_signs.py:
  52-106`): a `find_node` and `len(session.sketch.Constraints)` (a full copy, `:91`) per mouse
  event. Together about 0.8 ms per move here, 2.5-4 ms on the Quest (guess): a third of a 90 Hz
  frame before FreeCAD's own work.
- **Fix**: a settings dict in `sketch_infer` filled once and refreshed by a parameter observer
  (`App.ParamGet(PARAMS).Attach(obs)`, FreeCAD calls `OnChange`; the same for the View PickRadius
  and the Sketcher Snap / General groups), so a change in the parameter editor still takes effect
  at once; the node searches from `EditingRoot` (S13-06); `ConstraintCount` in
  `sketch_dimension_signs.py:91`.
- **Saving**: ~0.5-0.6 ms per move here (~2 ms Quest, guess).
- **Behaviour risk**: the observer must cover every group read (`PARAMS`, `SNAP`,
  `SKETCHER_GENERAL`, `VIEW`).
- **Test**: `sketch_infer` unit tests; `book_sketch_a_line`, `book_sketch_c_grid` scenarios; a
  test that changes `GuidePixels` mid-sketch and sees it used.
- **Verification (2026-12-14): CONFIRMED that the reads happen; saving overstated (~0.1-0.2 ms per
  move here, not 0.5-0.6).** (1) `_polylines` runs twice per move on purpose: once before
  FreeCAD gets the event (`_plan`, `sketch_infer.py:321`) and once after `_forward` changed
  FreeCAD's preview (`_check_preview`, `:269-276, 670`); both reads are needed, and starting them
  at EditingRoot saves ~0.01-0.03 ms per hit (`g_scene.out`). (2) `FixedColour.poke` is folded into
  one call per event-loop pass (`_poked`, `sketch_mode.py:3685-3700`), and `_paint` skips its search
  when nothing of that layer is fixed. (3) `DiameterSigns.poke` returns at once unless the sketch
  has a centerline diameter (`sketch_dimension_signs.py:57-58`). (4) The parameter reads are 85 us.
  **Fix error**: FreeCAD calls the observer's `onChange` (lower-case o: `src/Base/ParameterPy.cpp:73,
  749-750`; an object without it is refused with TypeError), not `OnChange`. A simpler safe fix is
  to read the settings once per event in `_plan` / `snap()` and pass them down.

### S13-12 Four timers wake the CPU 13-22 times a second while a sketch is merely open

- **When**: idle, for the whole time a sketch is open.
- **Evidence**: `FloatingCheck` 100 ms timer, started in `__init__` and stopped only in
  `remove()` (`sketch_check.py:119-122, 275-279`); palette `_mode_timer` 300 ms
  (`sketch_palette.py:123-126`: feature options, 6 solver reads in `_refresh_freedom`
  `:215-232` via `sketch_explain.fully_constrained` `sketch_explain.py:648-662`, construction mode);
  `FixedColour` 300 ms while anything is fixed (`sketch_mode.py:3672-3674, 3745-3746`);
  `DisplayOptions` 200 ms while any Show option is off (S13-06, 5.8 ms per tick). Wake-ups:
  13.3/s with nothing fixed or hidden, up to 21.6/s. Per tick the check and the palette cost
  little (construction mode's icon comparison: 0.006 ms, `g_scene.out`), the cost is the wake-up
  itself on a battery device; `DisplayOptions` is the expensive one (29 ms/s).
- **Fix**: `FloatingCheck`: stop the timer while `wanted()` is `(None, None)` and no
  `_spline_from` is pending; start it from the session's view filter / `LineChain.start` /
  `open_spline_step` (every way a chain or spline begins passes there). Palette: refresh "left to
  define" from `SketchSession._refreshed` and `settled` (DoF only changes with a solve, which
  changes the sketch) and construction mode from the action's `QAction.changed` signal; keep the
  300 ms tick only for Feature Options while a tool runs. `DisplayOptions`: S13-06.
- **Saving**: ~10-17 wake-ups per second while sketching is paused; 29 ms/s CPU with an option off.
- **Behaviour risk**: medium (the check must still appear when a chain starts from a typed value
  or a menu): keep a cheap fallback (1 s) tick if any start path is uncertain.
- **Test**: `check_waits.py`; the green check scenarios (`book_sketch_a_line`, spline check);
  palette scenarios ("Fully constrained" note, Linetype button).
- **Verification (2026-12-14): CONFIRMED** (timers at `sketch_check.py:119-122` with
  `POLL_MS = 100` `:29`, `sketch_palette.py:123-126`, `sketch_mode.py:3672-3674 / 3746`,
  `3516-3518 / 3535`; 10 + 3.3 = 13.3/s, + 3.3 + 5 = 21.6/s). Each check tick also runs
  `session.rescue_spline()` (`sketch_check.py:194-197`; `sketch_mode.py:1805-1845` counts 3 ticks of
  100 ms before it makes an orphan spline) and, while a chain is on, re-places the button as the view
  pans or zooms: the timer must run whenever `wanted()` is not (None, None) or `_spline_from` is set.
  The risk the report gives (medium) is right: not behaviour-neutral without new tests.

### S13-13 Counts read as `len(list)` and single curves read through the whole list on commit paths

- **When**: per operation (each commit, undo, redo; each line of a chain) and per event (S13-11's
  `len(Constraints)`).
- **Evidence**: `_AppObserver._settled` reads `len(session.sketch.Constraints)` on every commit /
  abort / undo / redo of the document (`sketch_mode.py:678`); `LineChain._continue` reads
  `len(sketch.Geometry)` and `sketch.Geometry[...]` four times per committed line
  (`sketch_line.py:128, 144, 147, 304`; also `:49`, `:73`); `FilletRadius._check`
  (`sketch_mode.py:3378, 3384, 3392`); `_count_splines` sums over the whole list three times in
  `_commit_spline` (`sketch_mode.py:719-723, 1932-1946`); `SketchSession.__init__` / `settled` /
  `enter_pressed` / `_finish_typed` (`sketch_mode.py:1090, 1096, 1237, 1914, 1933, 2234, 2243`).
  Each `len(sketch.Geometry)` is 0.10 / 0.34 ms, `GeometryCount` 0.001 ms (`m_geo.py`): ~1-3 ms per
  commit together (estimate from the unit costs).
- **Fix**: `sketch.GeometryCount` / `sketch.ConstraintCount` where only the count is used; one
  `geometry = sketch.Geometry` per function where curves are read.
- **Saving**: ~1-3 ms per commit here.
- **Behaviour risk**: none (`GeometryCount == len(Geometry)`, checked by chunk 12's `geo.py`).
- **Test**: existing line-chain and fillet-radius scenarios.
- **Verification (2026-12-14): CONFIRMED.** Every cited line read (`sketch_line.py:49, 73, 128, 144,
  147, 304`; `sketch_mode.py:678, 719-723, 1090, 1096, 1237, 1914, 1933, 2234, 2243, 3378, 3384,
  3392`). `GeometryCount` / `ConstraintCount` return `Geometry.getSize()` / `Constraints.getSize()`
  (`SketchObjectPyImp.cpp:2508-2516`), checked equal (`v_pick.out`). Small but free.

### S13-14 Finish Sketch asks every object for its full dependency list

- **When**: per operation (each Finish Sketch, `sketch_mode.finish_sketch` -> `_tell_broken_features`,
  `sketch_mode.py:3875, 3879-3899`).
- **Evidence**: `sketch not in obj.OutListRecursive` for every object of the design: O(n^2).
  Measured (`m_finish.py`, a chain of features after the sketch): 0.5 ms (100) / 10.2 ms (400);
  using `{o.Name for o in sketch.InListRecursive}` once: 0.1 / 0.4 ms, same objects in the same
  order (`same objects: True`).
- **Fix**: walk `doc.Objects` as now (keeps the message's order) but test membership in the set of
  the sketch's `InListRecursive`.
- **Saving**: ~10 ms per Finish Sketch on a 400-feature design (more with Bodies, whose
  OutListRecursive holds everything).
- **Behaviour risk**: none.
- **Test**: the scenario that finishes a sketch with a broken feature (message text unchanged).
- **Verification (2026-12-14): CONFIRMED.** `sketch_mode.py:3884-3889`. Same objects in the same order
  also with a PartDesign Body (two sketches, Pad, Pocket: `v_misc.out`, the Body is in both lists).
  Even simpler and certainly identical: test `State` first and ask `sketch in obj.OutListRecursive`
  only for the broken objects. Saving is small (once per Finish Sketch).

### S13-15 Small per-move / per-step leftovers (low)

- **When**: per mouse move or drag step in Fission's tools.
- **Evidence**: `MovePanel.refresh` sets the same style sheet on three buttons on every refresh,
  i.e. every drag step of the manipulator (`sketch_move_tool.py:1399, 1409`; also
  `sketch_mirror_tool.py:604-605`): 0.077 ms for three on a synthetic panel (`m_style.py`; Qt
  repolishes even for the same text, more under Fission's app-wide style sheet: not measured).
  `Hint.follow -> _right_limit` searches the whole main window for the palette on every move
  (`sketch_draw.py:937-972`; 7-70 us, `m_qt.py`) although the session holds it
  (`SketchSession.palette`). `DrawTool._px` (`sketch_draw.py:1753-1761`) computes the global
  placement twice and projects two points, several times per move (hint marks, pick tolerance).
  `Manipulator.screen_parts` recomputes the global placement for every point of the turn arc
  (`sketch_move_handles.py:30-41, 229-246`) per move. `Overlay._draw` and `Preview.show` write
  every Coin field (including `setNum(0)` on empty parts) on every move
  (`sketch_infer.py:2134-2154`, `sketch_draw.py:320-357, 384-395`): each write notifies Coin.
- **Fix**: set a style sheet only when it differs; use `session.palette` (validity-checked) in
  `_right_limit`; compute `_px` and the placement once per event; skip writing parts whose
  polylines did not change.
- **Saving**: well under 1 ms per move each; worth doing with the others.
- **Behaviour risk**: none.
- **Test**: Move/Copy, Mirror scenarios; `tool.state()["preview"]` unchanged.
- **Verification (2026-12-14): CONFIRMED** (code only, not re-timed): `sketch_move_tool.py:1399,
  1409`, `sketch_mirror_tool.py:604-605`, `sketch_draw.py:937-972` (`findChild` per follow),
  `:1753-1761`, `sketch_move_handles.py:30-41, 229-246`, `sketch_infer.py:2134-2154`. Low value;
  behaviour-neutral.

## Checked and not worth a finding

- Always-on document observers (`sketch_mode._AppObserver`, `sketch_companions._Observer`): two
  such observers add 1.1 ms to an edit + recompute of 300 boxes (1,500 calls; `m_observer.py`).
- `repark_keys` on every sketch open: 0.27 ms for 457 commands (`g_scene.out`).
- `construction_mode()` (icon images compared): 0.006 ms per call (`g_scene.out`).
- `view.getSceneGraph()`: 0.014 ms per call.
- The pure modules (`*_core.py`, `sketch_feature_options.py`, `sketch_grid.py`) do linear work
  on small inputs; `sketch_infer_core.crossings` filters to curves near the pointer before its
  pairwise loop (`sketch_infer_core.py:609-626`).
- No large memory holders in this chunk (caches are per tool and dropped on change; the cursor
  cache `sketch_cursor._cache` is keyed by icon, ratio and colour: a handful of entries).

## Files read (all 49 of chunk 13)

sketch_chamfer_core.py, sketch_chamfer_tool.py, sketch_chamfer_ui.py, sketch_check.py,
sketch_companions.py, sketch_constrain_core.py, sketch_constrain_tools.py, sketch_copy.py,
sketch_cursor.py, sketch_dimension_core.py, sketch_dimension_signs.py, sketch_dimension_tool.py,
sketch_draw.py, sketch_draw_core.py, sketch_draw_helpers.py, sketch_draw_tools.py,
sketch_draw_ui.py, sketch_explain.py, sketch_explain_core.py, sketch_external.py,
sketch_feature_options.py, sketch_field_names.py, sketch_fillet_core.py, sketch_fillet_tool.py,
sketch_fillet_ui.py, sketch_first_dimension.py, sketch_fix.py, sketch_geometry.py,
sketch_grid.py, sketch_helpers.py, sketch_infer.py, sketch_infer_core.py, sketch_line.py,
sketch_marking.py, sketch_mirror_core.py, sketch_mirror_tool.py, sketch_mirror_ui.py,
sketch_mode.py, sketch_modify_tools.py, sketch_move_core.py, sketch_move_handles.py,
sketch_move_tool.py, sketch_move_ui.py, sketch_named_dimensions.py, sketch_offset_build.py,
sketch_offset_core.py, sketch_offset_tool.py, sketch_offset_ui.py, sketch_palette.py.

Read for context (other chunks / FreeCAD, not audited here): `sketch_build.py` (`geometry`,
`internal_geometry`, `curves`, `intersections`, `piece`), `src/Mod/Part/App/PropertyGeometryList.cpp`,
`src/Mod/Part/App/Geometry.cpp`, `src/Mod/Sketcher/App/PropertyConstraintList.cpp`,
`src/Mod/Sketcher/App/Constraint.cpp`, `src/Mod/Sketcher/App/SketchObjectPyImp.cpp`,
`src/Mod/Sketcher/Gui/EditModeCoinManager.cpp`, `EditModeGeometryCoinManager.cpp`,
`EditModeCoinManagerParameters.h`, `ViewProviderSketch.cpp`, `src/Gui/View3DInventorViewer.cpp`,
`src/Gui/View3DPy.cpp`.

Side effect of the measurements: importing the Fission modules wrote standard Python bytecode
caches under `src/Mod/Fission180/fission180/__pycache__/` (git-ignored: `.gitignore:17 *.pyc`).

## Verification (2026-12-14)

Adversarial check of this report (wave 1, W7 verifier). No source file was changed and no git
command was run; only this report was edited. Scratch scripts and their output:
`.fission180-cache/quest-native/sweep/v13/` (`v_pick.py` -> `v_pick.out`, `v_misc.py` ->
`v_misc.out`), run with the FreeCAD 1.1.4 AppImage's `freecadcmd` in the sandbox (4 shared
x86_64 cores, no GPU), with `sys.dont_write_bytecode` set (no new `.pyc` files: checked with
`find ... -newer`). Times are medians of 3-20 runs, min and max in the output files.

**For Luca, in plain words.** The report's big picture holds. The worst problems are real and
were measured again independently with my own scripts: the constraint, Fillet, Chamfer, Mirror,
Move and Scale tools copy the whole sketch once per curve on every pointer move (here 13 ms on a
120-curve sketch, 125-153 ms on a 350-curve one; with the fix 0.04-0.12 ms and the same answers at
105 pointer positions), every click in a sketch pays a trim check of 42 ms / 0.41 s, a
double-click 25 ms / 0.3 s. Three things were wrong or too rosy and are corrected under their
findings: two findings pointed at line numbers that do not exist (S13-02, S13-04: the files are
shorter; the code is real, the right lines are given now); the "show options" idle saving and the
"per-move small costs" saving were about two to four times too optimistic (S13-06, S13-11); the
polygon preview fix would not stop the 33-per-second redraws unless one more write is guarded
(S13-10). The S13-11 fix also named FreeCAD's observer method wrongly (`onChange`, not
`OnChange`). The S13-12 timer change is not safe without new tests (the report already says
medium risk).

| finding | verdict | saving after check | fix keeps behaviour |
|-|-|-|-|
| S13-01 | confirmed | as stated (~99% of hover; re-measured 12.9 -> 0.04 ms, 124.5 -> 0.12 ms) | yes |
| S13-02 | confirmed (lines corrected) | ~99% (re-measured 42 / 412 ms per commit) | yes |
| S13-03 | confirmed | ~99% per double-click (re-measured 24.5 / 302 ms) | yes (getPoint only for valid positions) |
| S13-04 | confirmed (lines corrected) | as stated (GUI number not re-run) | yes |
| S13-05 | confirmed, "every move" narrowed | Offset drag as stated; Fillet / Chamfer per hover change, not per move | yes (cache emptied in `DrawTool.changed`) |
| S13-06 | confirmed | per change ~3-4 ms; idle tick 5.8 -> ~3.8 ms (not ~1.5) | yes |
| S13-07 | confirmed | re-measured 4.06 -> 0.055 ms (38 helpers) | yes |
| S13-08 | confirmed | ~1.0 / 4.0 ms per move (re-measured piece 1.47 / 5.0 ms) | yes |
| S13-09 | confirmed (code) | as stated | yes |
| S13-10 | confirmed | as stated only if the lineWidth write is guarded too | yes |
| S13-11 | confirmed, overstated | ~0.1-0.2 ms per move here | no as written (wrong method name, observer coverage) |
| S13-12 | confirmed | as stated | no (medium risk, needs new tests) |
| S13-13 | confirmed | ~1-3 ms per commit | yes |
| S13-14 | confirmed (also with a Body) | ~10 ms per Finish Sketch on 400 features | yes |
| S13-15 | confirmed (code) | low | yes |

**Coverage**: the report's list of files read is exactly chunk 13's 49 files
(`.fission180-cache/quest-native/sweep/chunks.json`, `n` 13: compared by script, none missing,
none extra).

**Line-number corrections** (the code they describe is real): `sketch_fix.py:124-130 / 137-143`
-> `sketch_fix.py:16-22 / 29-35`; `sketch_helpers.py:285-294` -> `:97-106` (`_find`), `:309-333` ->
`:121-145` (`install`), `:434-443` -> `:246-255` (`opened`), `:241-247` -> `:44-60` (`hidden`).
Every other `path:line` spot-checked in this pass matched the code.

**Checked and found worse than written**: S13-02 makes four whole-sketch copies per ordinary
Coincident, not two.

**Not re-run here**: the GUI numbers (`g_scene.out`, `g_apply.out`: scene walk, node searches,
widget scan, DisplayOptions), S13-09, S13-10, S13-12, S13-15 timings. Their code paths were read
and agree with the report; their numbers are the report's.
