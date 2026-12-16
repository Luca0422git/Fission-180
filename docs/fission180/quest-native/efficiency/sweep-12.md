# Efficiency sweep, chunk 12 (shortcuts ... sketch_centerline: 32 files, 28,486 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with
its tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`.

## For Luca, in plain words

Most of this chunk is the SIMULATION workspace (studies, loads, the solve, the coloured
results) and a group of sketch helpers (the areas of a finished sketch, Trim, 3D Sketch).

The biggest waste is **work done again and again while nothing changes**. In the SIMULATION
workspace the browser re-reads the design every 5 seconds even when you only look, and each
time it re-measures the volume, area and centre of every body of every solved study, twice.
For one 366-face plate that is about 0.3 s of work in the sandbox each time; on the Quest it
will be a small freeze every five seconds and a battery drain. Remembering those numbers until
the body really changes gives the same answers for almost nothing (S12-01).

Next come costs **every Fission 180 user pays while sketching**: each time a sketch is
computed, its areas are checked by two watchers that do the same 25-35 ms job one after the
other (S12-02); and with a finished sketch on a face visible, every mouse move over the 3D view
tests the pointer against every area of it with OpenCASCADE (about 3 ms per sketch per move
here; 0.13 ms with a quick box test first and the same answer, S12-03).

Then the **results display**: the deformation animation rebuilds 220,000 points from scratch
on every frame (25 ms of the 63 ms each frame may take, before the drawing itself; 1 ms with
the same picture, S12-04), and dragging the Slice Plane slider redraws the whole result (colours,
shape, colour map, legend) on every step though only the cut changed (about 70 ms per step,
S12-05). Hovering with Surface Probes tests the mouse ray against every triangle 25 times a
second (S12-09).

Some **freezes on a click**: a load or constraint on many holes of a body inside a moved
component copies the whole body once per hole, for the drawing, the live preview and the
pre-check (5 s for 120 holes; 42 ms once is enough, S12-06); the pre-check counts faces, edges
and corners by building lists of all of them, three times (51 ms per body; 1 ms with
FreeCAD's own counter, S12-07).

And **memory**: the results of every study you have looked at stay in memory until the
design is closed, including a copy of all node positions as 130,000 separate Python objects
that is never used again (28 MB measured for a 130,000-node result) and bulky index tables
kept at double the size they need (S12-08).

None of the fixes changes what you see, what gets built or the numbers a solve gives; each one
names the tests that prove it.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 6 to 13 during the runs),
FreeCAD 1.1.4 AppImage (`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd -c
"exec(open(...).read())"`), no GPU; Qt measurements with the AppImage's Python and PySide6
under `QT_QPA_PLATFORM=offscreen`. Scripts (scratch, not committed):
`.fission180-cache/quest-native/sweep/s12/*.py` (named per finding below). Times are min /
median / max of 3 to 50 runs; the medians are quoted. With the machine this loaded, ratios
are more reliable than absolute times. Quest numbers are **guesses** (marked so): the XR2
Gen 2 is a phone-class ARM CPU; CPython and OpenCASCADE are expected several times slower per
core than this sandbox. Where a cost was not measured, the text says "not measured".

Test data: a 190 x 210 x 5 plate with 360 holes (366 faces, 1,092 edges, 728 vertices); two
50 x 50 x 10 blocks with 36 holes each (42 faces); a 20-curve sketch (rectangle, 15 circles,
a line across them: FreeCAD 1.1.4 makes no areas for it, Fission 180 adds 22) and the same
without the line (16 areas); a 100-curve sketch (40 + 40 crossing lines, 20 circles); 30
holed square faces; a synthetic result mesh of 130,000 nodes, 40,000 surface nodes and 20,000
6-node surface faces (180,000 extra drawn points, 320,000 drawn triangles); 500 Part::Box
objects.

## Findings (ranked by expected saving on the Quest)

### S12-01 The SIMULATION browser re-measures every body of every solved study on each read, also every 5 s while idle (cpu/freeze, idle)

- When: every browser read while the design is in the SIMULATION workspace: after each design
  change and, with no change, at least every 5 s (`doc_epoch.py:23` SAFETY = 5.0;
  `browser_ui.py:1282-1284` 500 ms poll, `browser_ui.py:1485` gate, `browser_ui.py:1462`
  uses `simulation_browser.tree`). Also after every recompute while results show
  (`simulation_results_ui.py:367-368` -> `_later` 431-442 -> `_run_later` 445-465 ->
  `refresh_status` 1095-1106 -> `out_of_date`).
- Evidence: `simulation_browser.py:91` `sim.mesh_summary(study)` -> `simulation.py:3862`
  `mesh_signature` (3866-3876) -> `_shape_key(body)` per body (3879-3924: `shape.Volume` 3890,
  `shape.Area`, `len(shape.Faces)`, `solids[0].CenterOfMass` 3907);
  `simulation_browser.py:126` `sim.out_of_date(study)` -> `signature` (4059-4074) ->
  `_shape_key(body)` again plus `study_material` per body; `simulation_browser.py:82`
  `results_dropped` -> `_has_data` (`simulation.py:4004`: `len(result.NodeNumbers)` builds a
  Python list of every node number); `simulation_browser.py:72` `lost_items` ->
  `resolve_picks` -> `_fits` -> `_signature` per pick (Area, CenterOfMass, BoundBox, normal).
- Measured (`s12/shapekey.py`, `s12/sig.py`): on the 366-face plate Volume 43 ms, Area 57 ms,
  CenterOfMass 47 ms, `len(Faces)` 6 ms: about 150 ms per `_shape_key`, twice per body per
  read (a plain box: 0.4 ms). `_signature` of 120 hole picks: 36 ms per `lost_items`. The
  cache key proposed below costs 2.6 ms for the same plate.
- Saving: per such body about 300 ms of CPU per read becomes about 3 ms. Idle in SIMULATION
  with one such body: from a 0.3 s burst every 5 s to almost nothing (on the Quest, guess: a
  0.6 to 1 s hitch every 5 s per body).
- Fix (same answers): memoise `_shape_key(body)` in a small bounded dict (32 entries) keyed by
  (document, body name, `shape.hashCode()`, `shape.countElement` of Face / Edge / Vertex,
  rounded BoundBox, `body.getGlobalPlacement()` matrix): the same "hash plus cheap checks" key
  `_geometry_key` (`simulation.py:937-964`) and `_local_shape` (543-571) already rely on.
  `signature` and `mesh_signature` both use it. Optionally the same for `resolve_picks` per
  item (key: References names, the item's JSON, and the shape keys of the picked bodies).
- Risk: a key that misses a change would show "up to date" wrongly: the key includes the
  global placement and the TShape hash, which every edit replaces.
- Tests: `simres_out_of_date.py`, `sim_setup_browser.py`, `sim_setup_components.py`,
  `simres_reopen.py`, `sim_qa_speed.py`; unit `test_simulation_core.py`; new: a counter of
  `_shape_key` computations across two browser reads with no change must be 0 the second time.
- **Verification (2026-12-14): CONFIRMED; fix needs one change.** Both calls are real:
  `simulation_browser.py:91` -> `mesh_summary` (`simulation.py:3855-3863`, only once a mesh was
  made) and `:126` -> `out_of_date` (`simulation.py:4085-4087`, only once solved) each run
  `_shape_key` (3879-3924) per body. The browser poll (`browser_ui.py:1477-1491`) re-reads after
  the Gate's 5 s (`doc_epoch.py:23`), pausing at most `POLL_PAUSE` 4 x the last read
  (`browser_ui.py:460`), so a 0.3 s read still comes every ~5 s. Re-measured (sandbox,
  freecadcmd, same 366-face plate, 5 runs, medians): Volume 36.8 ms, Area 53.8 ms,
  CenterOfMass 54.8 ms, the three `len(...)` 35.1 ms; `countElement` x3 0.68 ms. Edge case in
  the fix as written: `hashCode()` is the TShape address plus Location
  (`src/Mod/Part/App/ShapeMapHasher.h:41-47`); a new body shape built at a freed one's address
  with the same counts, box and placement (the docstring's own "hole moved along a plate") would
  return the old key and show the study as up to date. The code already admits this for
  `_geometry_key` (`simulation.py:951-952`). My trial (200 freed/new shape pairs) did not
  reproduce it, but the fix should keep one entry per (document, body) that holds the shape
  object itself (its TShape then cannot be freed and reused) and test `isSame` plus the global
  placement: same values, no stale hit possible, at most one old shape kept per body.

### S12-02 Two document observers both complete a sketch's areas after every sketch compute (cpu, per operation, every user)

- When: every recompute of every sketch (Finish Sketch, a parameter change, undo, the golden
  models, the AI tools), for all users (installed by `extrude.py:157` and
  `timeline_ops.py:333`).
- Evidence: `sketch_area_fill.py:79-82` `Filler.slotRecomputedObject` -> `complete(obj)`;
  `sketch_area_id.py:640-644` `Follower._sketch_computed` -> `sketch_area_fill.complete(sketch)`
  again ("adds nothing when it already ran"); both observers are installed together
  (`sketch_area_fill.py:100-108`) and FreeCAD calls them in connection order. Each `complete`
  -> `missing_areas` (`sketch_area_fill.py:26-51`) -> `sketch_regions.regions`
  (`sketch_regions.py:157-185`: a `generalFuse` of every edge with a sheet) and an
  `isInside` per area, whether or not anything is missing.
- Measured (`s12/fill.py`): the second, useless call on the 20-curve sketch: 35 ms median
  (27 to 38); on a 16-area sketch FreeCAD filled itself: 24 ms per call.
- Saving: 24 to 35 ms per sketch compute (a rebuild that recomputes 20 such sketches: about
  0.6 s); on the Quest, guess 2 to 4 times that.
- Fix (same result): `Follower._sketch_computed` does not call `complete` when the Filler
  observer is installed (`sketch_area_fill._filler["observer"] is not None`: always, since
  `sketch_area_id.install` is only called from `sketch_area_fill.install`); or `complete`
  remembers (document, sketch, `InternalShape.hashCode()`, `countElement("Face")`) after a
  run and returns 0 at once when it is unchanged.
- Risk: none if the Filler is installed first (it is); the memo variant also covers any order.
- Tests: `sketch_areas.py`, `sketch_areas_face.py`, `sketch_areas_more.py`,
  `book_extrude_areas.py`; unit `test_sketch_area_id_freecad.py`; golden models.
- **Verification (2026-12-14): CONFIRMED; fix safe.** `Filler` is added first
  (`sketch_area_fill.py:102-104`), then `sketch_area_id.install` (108 -> `sketch_area_id.py:719-723`);
  these are the only `install` paths (`extrude.py:157`, `timeline_ops.py:333`); areas are on for
  every new sketch (`sketch_mode.py:141`). FreeCAD calls observers in connection order, so the
  Follower's `complete` (`sketch_area_id.py:644`) always runs after the Filler's and adds nothing.
  Re-ran `s12/fill.py`: the second `complete()` 27.7 ms median (25.4-57.9), a sketch FreeCAD
  filled itself 16.4 ms (15.3-17.4): the saving holds.

### S12-03 With a finished sketch on a face visible, every mouse move tests every area of it with OpenCASCADE (cpu/battery, per event, every user)

- When: every mouse move without a button over the 3D view, with no command running (or a
  dialog that takes face areas), while any visible sketch has an area bounded only by its
  auto-projected face edges (the usual "sketch on a face" case). The 150 ms throttle is
  skipped then (`sketch_area_pick.py:234`).
- Evidence: `sketch_area_pick.py:399` application-wide Qt event filter; 350-368 runs for every
  Qt event of the application; 360 `update(force=False, ...)` per move; 248-278 loop over every
  sketch of the design (`getGlobalPlacement` twice per sketch); 312-335 `_over_face_area`:
  `extrude.face_areas` (`extrude.py:230-248`: two `InternalShape` reads, `hashCode`, `_stamp`),
  then `sketch.InternalShape.Faces` built again (329) and `face.isInside` on every area
  (330).
- Measured (`s12/inside.py`, `s12/filt.py`): 30 holed areas: the `isInside` loop 2.3 ms, the
  `Faces` list 0.55 ms, per sketch per move; with the faces and their boxes kept per sketch
  and a box test before `isInside`: 0.13 ms, same hit. The Python application filter itself:
  +3.3 microseconds per Qt event (200,000 events, offscreen).
- Saving: about 2.8 ms per such sketch per mouse move; at about 60 moves per second (guess)
  170 ms of CPU per second while the pointer moves becomes about 9 ms.
- Fix (same picks): keep per sketch, under the stamp `extrude.face_areas` already uses
  (`_stamp(sketch)`, `InternalShape.hashCode()`), the list of area faces with their
  sketch-local bounding boxes enlarged by the `isInside` tolerance (1e-6); test the box, then
  `isInside` only for candidates; compute the global placement once per sketch per pass. The
  event filter: install it on the 3D views' drawing areas (on `subWindowActivated`, retrying
  as the module notes PySide needs) instead of the application, or merge Fission 180's
  application filters into one dispatcher (chunk 10's S10-09 is another of them).
- Risk: an area whose box was cached under an old stamp: the stamp is the one the area list
  itself is cached under.
- Tests: `sketch_areas_face.py`, `sketch_areas.py`, `sketch_areas_more.py`,
  `book_extrude_areas.py`, the Press Pull scenarios that click face areas.
- **Verification (2026-12-14): CONFIRMED; fix safe.** Line 234 skips the throttle whenever the
  last pass saw any visible sketch with own face areas (`face_areas` is set from
  `over is not None`, 270), then every sketch is walked (248-278). Re-ran `s12/inside.py`: 30
  areas, `isInside` on all 2.09 ms vs box first 0.11 ms (same hit); the `Faces` list 0.68 ms.
  A FreeCAD `BoundBox` holds the whole face (`TopoShape.cpp:1126-1148`, OCC adds the
  triangulation's deflection before the box is read), so the enlarged-box test only drops faces
  that cannot contain the point. Recommended: keep the `InternalShape` object in the cache entry
  (the existing stamp, `extrude.py:237`, is a pair of TShape hashes). Moving the filter to the
  views: the module explains why that failed before (`sketch_area_pick.py:339-342`); the single
  dispatcher is the safer variant.

### S12-04 The results animation rebuilds every drawn point from scratch on every frame (cpu, per frame)

- When: every animation step while Animate plays (`core.animation_interval_ms`: 1200 ms /
  (frames - 1): 63 ms at the default 20 frames, `simulation_results_core.py:607-610`).
- Evidence: `simulation_results_ui.py:1529-1556` `_animate` -> `display.set_factor(full *
  fraction)` (1539) -> `simulation_results_view.py:381-384` -> `_drawn(self.surface_points())`
  (373-379, 386-389): two fancy-index gathers of the surface nodes and an `einsum` over the
  6-node faces' extra points, every frame; then `update_tags()` every frame (1544), which
  with Reaction Force open re-parses the summary JSON and re-reads every constraint face's
  CenterOfMass through `global_shape` (954, 1028-1052 -> `simulation_results.py:412-440`); the
  slice and iso-surface are cut again per frame up to 20,000 elements (1540-1543).
- Measured (`s12/anim.py`, synthetic 220,000 drawn points): the numpy part 24.6 ms per frame;
  with `base = _drawn(points[nodes])` and `disp = _drawn(displacement[nodes])` made once and
  `base + f * disp` per frame: 0.9 ms, bit-identical float32 coordinates in this run
  (`np.array_equal`). Sending 220,000 points to Coin (`setValues`) costs another 42 ms per
  frame (`s12/piv.py`: pivy copies element by element; that part stays).
- Saving: about 24 ms of the 63 ms frame budget, about 380 ms of CPU per second of
  animation at this size. Reaction tags: not measured (one body copy per constraint per frame
  when its component is moved, see S12-06).
- Fix: in `ResultDisplay`, compute `self._base` / `self._disp` (float64, once per display)
  and `set_factor` sends `self._base + factor * self._disp`. Node rows are the same arithmetic
  as now; the extra (6-node face) rows can differ by one float64 rounding before the float32
  cast (none did here). Keep the reaction places and the parsed reactions per results stamp
  (`data.stamp`), they do not move with the animation (only the offset is added).
- Risk: float rounding of the extra rows as said; scenarios compare drawn points with
  tolerances.
- Tests: `simres_deformation.py`, `simres_cantilever.py`, `simres_inspect.py`,
  `simres_compare.py`; unit `test_simulation_results_core.py`.
- **Verification (2026-12-14): CONFIRMED; fix needs two changes.** `_animate`
  (`simulation_results_ui.py:1529-1551`) calls `set_factor` (view 381-384) and `update_tags` every
  step. Re-ran `s12/anim.py`: current 27.2 ms, proposed 0.8 ms, `setValues` 49 ms; float32 output
  identical on this data. (1) RAM not counted: `_base` and `_disp` are 2 x 220,000 x 3 float64 =
  10.6 MB per display, and displays are kept (S12-08): build them when Animate starts and drop
  them when it stops. (2) Keying the reaction places by the results stamp changes behaviour: today
  the tags follow the constraint faces if the design is edited while results show
  (`simulation_results.py:410-440` reads the current shapes); key them by
  (`data.stamp`, `doc_epoch.value()`) or keep them only for the length of one animation.

### S12-05 Every Slice Plane slider step (and every legend or option change) redraws the whole result, not just what changed (cpu/gpu, per event)

- When: each value step while the Slice Plane slider or drag arrow moves, each legend change
  (result, unit, range, bands), each display option.
- Evidence: `simulation_results_panels.py:645-653` `_slider_moved` -> `_changed` 655-680 ->
  `session.set_slice(self.spec)` (678) -> `simulation_results_ui.py:1229-1231` -> `apply()`
  (838-878): `set_positions(_positions(...))` (847; `_positions` builds a Python list per
  node, 1666-1685, and `set_positions` turns it back into an array with another list,
  `simulation_results_view.py:358-371`), `set_texture(core.texture_rows(...))` (849; 256
  colours in Python every time, `simulation_results_core.py:300-314`), `set_factor(...)` (853;
  re-gathers and re-sends every drawn point though the factor did not change), `_apply_iso`
  (recomputed though the iso level did not change), `legend.fill` (874; clears and refills
  two combo boxes and sets a style sheet, `simulation_results_view.py:1169-1230`),
  `update_tags`.
- Measured (`s12/anim.py`, `s12/tex.py`): at 220,000 drawn points `set_factor` 24.6 ms numpy
  + 42 ms `setValues`; positions through Python lists 5.1 ms, as an array 0.1 ms (identical
  array with `equal_nan`); `texture_rows` 1.5 ms. At least 70 ms per slider step besides the
  cut itself.
- Saving: about 70 ms of CPU per step, and no re-upload of 2.6 MB of coordinates and the
  texture coordinates to the GPU per step (Coin re-sends a field's whole buffer when it is
  set).
- Fix (same picture): `_positions` returns a float array with NaN for "no value"
  (`np.where`), `set_positions` takes it as is; `ResultDisplay.set_factor`,
  `set_positions` and `set_texture` return early when the value equals the last one sent
  (factor equal; `np.array_equal(..., equal_nan=True)`; same bytes); `texture_rows` memoised
  by (banded, targets); `Legend.fill` refills its combo boxes only when the result group or
  unit list changed; `_apply_iso` only when (level, result, factor, shown bodies) changed.
- Risk: a skipped write where Coin's field was changed elsewhere: only ResultDisplay writes
  these nodes.
- Tests: `simres_probes_slice.py`, `simres_inspect.py`, `simres_linear.py`,
  `simres_deformation.py`, `simres_report.py` (pictures).
- **Verification (2026-12-14): CONFIRMED cost; the `_positions` change as written breaks two
  callers.** `set_slice` -> full `apply()` (`simulation_results_ui.py:1229-1231`, 838-877).
  Re-ran `s12/anim.py`: positions through lists 9.0 ms vs array 0.1 ms (identical), `set_factor`
  27 ms + `setValues` 49 ms. But `_positions` also feeds the slice cap
  (`simulation_results_ui.py:1271` -> view 472 `core.texture_coordinate`, which maps `None` to the
  grey row and NaN to `(nan, 0.25)`, `simulation_results_core.py:317-321`) and the vector arrows'
  colours (1288-1289, `map_colour(nan)` instead of `NO_VALUE`, core 278-286). Keep `_positions`
  as it is for those and add an array variant for the `set_positions` callers
  (`simulation_results_ui.py:847, 2138`; `simulation_results_panels.py:2837`). The
  skip-when-equal parts are safe: only `ResultDisplay` writes those fields (view 356, 371, 384).
  `Legend.fill`: check that it also restores the combos' current entries before skipping a refill.

### S12-06 One full copy of a body per pick when its component (or the body) is moved: glyphs, live preview, pre-check, reaction tags (freeze, per operation)

- When: the setup glyphs' rebuild (after every SETUP command, and when the study changes),
  each live preview of the Structural Constraints / Loads dialog (each pick or value change),
  the pre-check (after each design change in SIMULATION, each SETUP command, each solve),
  Reaction Force tags (each tag update, see S12-04).
- Evidence: `bodies.py:342-365` `global_shape(copy=False)` still copies the whole shape when
  the body's or its component's placement is not identity (360-364). Called once per pick:
  `simulation_glyphs.py:328` `_element` (from `_anchors` 394, `_round_axis` 412, `_centroid`
  433, `_pin_rod` 568; a Pin calls three of them per pick: 479, 482, 489); preview
  `simulation_panels.py:902` and `describe_picks` 907 -> `simulation.py:379`;
  `round_axis` `simulation.py:399`; pre-check `_held_rows` `simulation.py:1165` (one per
  resolved pick); `simulation_results.py:423`.
- Measured (`s12/glyph.py`): `global_shape(copy=False)` of the 366-face plate in a moved
  App::Part: 42 ms per call; 0.0 ms when the component is not moved.
- Saving: a Fixed on 120 holes of such a body: about 5 s per glyph rebuild (15 s for a Pin),
  about 10 s per dialog preview update (glyphs + `describe_picks`), about 5 s in the
  pre-check's held-enough test; with one copy per body per call: 42 ms each.
- Fix (same shapes): a per-call memo `{object name: global shape}` passed down (exactly what
  `_map_onto` already does, `simulation.py:1596-1598`), or a small module cache keyed like
  `_local_shape` (document, name, `hashCode`, BoundBox, own and parent global placement).
  The shapes are only read.
- Tests: `sim_setup_components.py`, `sim_setup_glyphs.py`, `sim_qa_picks.py`,
  `sim_setup_kinds.py`, `journey_sim_bracket.py`, `simres_inspect.py` (reaction tags).
- **Verification (2026-12-14): CONFIRMED; fix safe (per-call memo).** Re-measured (sandbox, a
  Part::Feature holding the 366-face plate in an App::Part): `global_shape(copy=False)` 41.5 ms
  moved, 0.03 ms not moved. Also copies when the body's own Placement is not identity
  (`bodies.py:360`). Per pick: `resolve_picks` returns one row per pick
  (`simulation.py:725-757`), so `_held_rows` (1162-1165) copies per pick; glyphs 328 via
  394/412/433/568, Pin 479/482/489; `simulation.py:379, 399`. The per-call memo is the pattern
  already used at `simulation.py:585-586` and 1590-1591. Prefer it over a module cache, which
  would keep full transformed copies in RAM and carry the hash-reuse caveat of S12-01.

### S12-07 The contacts' geometry key builds every face, edge and vertex as Python objects, three times per pre-check (cpu, per operation)

- When: every pre-check of a study with more than one body (after each design change while
  SIMULATION shows unless the last one took over 0.3 s, `simulation_ui.py:555-580`; after each
  SETUP command; in the Solve dialog per study; at every solve, `simulation.py:3015`), and in
  DOF View.
- Evidence: `simulation.py:953` `(len(shape.Faces), len(shape.Edges), len(shape.Vertexes))` in
  `_geometry_key`, computed in `_contact_data` (1005) for each of `contacts`, `overlaps`,
  `slight_contacts` (1058-1072), all three called by `precheck` (1324-1326), and again by
  `loose_bodies` / `_pieces` (1080, 1210) when not given the contacts.
- Measured (`s12/shapes.py`): 51 ms per call for the 366-face plate; `shape.countElement`
  of the three kinds: 1.0 ms, the same numbers (both count `TopExp::MapShapes`' unique
  sub-shapes: `src/Mod/Part/App/TopoShape.cpp:365-377`, `TopoShapePyImp.cpp:2086-2098` and
  2753-2789).
- Saving: 3 x bodies x 50 ms per pre-check (ten such bodies: 1.5 s) becomes 3 x bodies x
  1 ms; the pre-check then stays under the 0.3 s mark more often, so the Pre-check light keeps
  following changes as designed.
- Fix: `countElement("Face")` etc.; also compute the key once per `precheck` (pass the
  contact data to the three readers).
- Tests: `sim_setup_two.py`, `sim_setup_odd.py`, `sim_qa_engine.py`; unit
  `test_simulation_core.py`; the simulation benchmarks (`run_tests.sh --only sim`).
- **Verification (2026-12-14): CONFIRMED; fix safe.** `precheck` calls `contacts`,
  `overlaps`, `slight_contacts` (`simulation.py:1324-1326`), each computing `_geometry_key`
  (1005) before the cache lookup. Re-measured on the plate: the three `len(...)` 35.1 ms,
  `countElement` 0.68 ms, same numbers (`countSubShapes`: `TopExp::MapShapes`,
  `TopoShape.cpp:365-377`; `.Faces` through the ancestry cache, `TopoShapeExpansion.cpp:1133-1152`).

### S12-08 Results stay in memory per study for the whole session, with an unused copy of every node as a Python object (ram, per operation)

- When: from the first time a study's results are shown until the design is closed or the
  study solved again; one entry per study ever shown, kept after leaving the RESULTS tab or
  the SIMULATION workspace.
- Evidence: `simulation_results.py:23` `_CACHE`, filled at 287-295 and only dropped by
  `forget` (doc closed) or a new stamp; `SESSIONS` (`simulation_results_ui.py:148, 247`)
  keeps each Session with its `ResultDisplay` (Coin nodes) after `deactivate` (664-713 only
  detaches). `ResultData` keeps `self.results` (`simulation_results.py:39`), a
  `simulation.Results` whose `points` is a list of FreeCAD Vector objects and `node_ids` a
  list of ints (`simulation.py:3933-3936`), used only to build `self.points`
  (`simulation_results.py:47-49`; nothing else reads them from the kept object: grep of
  `results.points` / `node_ids`). Index arrays are int64: `tets` (61), the straight tetrahedra
  (`core.straight_tets`, 8 per 10-node element), the triangles; `_boxes` float64 (238).
- Measured (`s12/mem.py`, 130,000 nodes): `FemMesh.Nodes` dict +32 MB RSS (53 ms); after the
  dict is dropped the Vector list `Results.points` still holds 28 MB; `node_ids` +5.2 MB.
  Computed (count x itemsize) for 80,000 10-node elements: tets 6.4 MB, straight tets
  20.5 MB, element boxes 30.7 MB, 1 MB per result viewed; Coin: 2.6 MB of points and 5.1 MB of
  face indices.
- Saving: about 33 MB per shown study at once; about 14 MB more with int32 indices at this
  size; up to about 50 MB more after slices and point probes; and all of it when results are
  put away (on the Quest's 8 GB shared with the GPU and the compositor).
- Fix (same results): (1) after building `self.points`, set `results.points = None` and
  `results.node_ids = None` on the kept object; (2) int32 for node index arrays (fewer than
  2^31 nodes; numpy indexing gives the same values); (3) keep at most one `ResultData` (two
  while comparing) and drop `Session.display` on `deactivate`: re-entry rebuilds them (the
  only change is the time to show results again, seconds on a big mesh: say so in the
  change); (4) drop `_boxes` and `_subsets` when no probe or slice panel needs them
  (rebuilt on demand).
- Tests: `simres_workspace.py`, `simres_reopen.py`, `simres_probes_slice.py`,
  `simres_compare.py`, `sim_qa_results_close.py`; a new check that `ResultData.results.points`
  is None and the index arrays are int32.
- **Verification (2026-12-14): CONFIRMED; part (2) of the fix as written costs more than it
  saves.** `Results.points` / `node_ids` are read only at `simulation_results.py:45-49`
  (`Results.values` reads `self.result`, `simulation.py:3939-3961`; `simulation.py:2595` makes its
  own `Results`), so (1) is safe. `SESSIONS` holds one Session per document
  (`simulation_results_ui.py:142-148, 245-247`), `_CACHE` one ResultData per study. (2): every core
  function turns index arrays into int64 on entry (`simulation_results_core.py:652, 812, 853,
  1005, 1152, 1168, 1205`), so int32 storage would make a fresh int64 copy on every call (a slice
  cut per slider step or animation frame: ~20 MB at 80,000 elements) unless those casts go too;
  the face / edge key arithmetic (671-673, 785-786) multiplies by an `np.int64` and stays 64-bit.
  (3) is the trade-off the report states (slower re-entry). Note `forget` is called only from
  `_DocWatch.slotDeletedDocument` (`simulation_results_ui.py:423`; see S12-13).

### S12-09 Surface / Point Probes hover: a ray against every surface triangle, 25 times a second (cpu, per event)

- When: while a probe dialog is open and the pointer moves over the result (one update per
  40 ms, `simulation_results_panels.py:60-76`, 120-127). In VR the controller ray would do
  the same every frame.
- Evidence: `simulation_results_ui.py:1072-1086` `set_hover` -> `probe_at` 1168-1200:
  `surface_points()` re-gathered (view 386-389), the clip test `pts[tris].mean` per call, then
  `core.ray_hit` over every triangle (`simulation_results_core.py:807-837`: three
  fancy-index gathers and two cross products per call), then `update_tags()` (every tag, see
  S12-04).
- Measured (`s12/ray.py`, 80,000 triangles, 40,000 nodes): `ray_hit` 17.5 ms; with v0, e1, e2
  kept per (display, factor, clip) 10.3 ms, the same hit.
- Saving: about 7 ms per update (180 ms per second of hovering); a uniform grid over the
  triangles' boxes (not measured) would make it well under 1 ms with the same answer if the
  candidates of every cell the ray crosses are tested with the same formula and the smallest
  t, then the lowest index, wins.
- Tests: `simres_probes_slice.py`, `simres_inspect.py`.
- **Verification (2026-12-14): CONFIRMED; fix safe.** Re-ran `s12/ray.py`: `ray_hit` 23.2 ms,
  with v0/e1/e2 kept 12.0 ms, same hit (another agent's load this run). `display.triangles` is set
  only when the display is made (`simulation_results_view.py:100-101`), so (display, factor, clip
  spec) is a complete key. RAM: v0, e1, e2 take 72 bytes per triangle (23 MB at 320,000
  triangles): keep them only while a probe dialog is open.

### S12-10 Sketch-area notes: the fingerprint of all areas is recomputed once per profile, and a before-change observer runs on every property change forever (cpu, per operation)

- When: after every compute of a step that uses sketch areas (Extrude, Revolve, Sweep, Loft
  and their helpers), for all users; the observer on every property change of every object.
- Evidence: `sketch_area_id.py:374-392` `notes_for` calls `signatures(sketch)` (388) once per
  area entry; `signatures` (229-254) computes `_fingerprint` (214-226: Area, CenterOfMass and
  Edges of every area) on every call, before its cache check. `remember` runs from
  `_step_computed` (665-678). `slotBeforeChangeObject` (680-688) only matters once per
  document (adoption) but stays connected; FreeCAD connects only the slots an observer
  object defines (`src/App/DocumentObserverPython.cpp:58-99`).
- Measured (`s12/fill.py`, `s12/obs.py`): `_fingerprint` for 22 areas 5.1 ms, and a cache hit
  of `signatures` 5.1 ms; an Extrude of 10 such profiles: about 50 ms per compute of it
  (estimate: 10 x 5.1). `_step_computed` on a plain box: 0.02 ms. The before-change observer:
  +3 to +10 microseconds per property change (noisy, 3 runs on 500 boxes).
- Fix (same notes): `notes_for` asks `signatures` once per sketch per call (a dict by sketch
  name); `signatures` checks a cheap key first (`InternalShape.hashCode()`,
  `countElement("Face")`, the GeometryFacade ids) and computes the full fingerprint only when
  it differs; adoption moves into a second small observer that is removed once every open
  document is adopted and added again from `slotCreatedDocument`.
- Tests: unit `test_sketch_area_id_core.py`, `test_sketch_area_id_freecad.py`; golden models
  (the drone parameter case); `book_extrude_areas.py`.
- **Verification (2026-12-14): CONFIRMED; the cheap-key part needs one change.** `notes_for`
  calls `signatures` per area entry (`sketch_area_id.py:383-389`), which computes `_fingerprint`
  first (233). Re-ran `s12/fill.py`: `_fingerprint` (22 areas) 3.5 ms, cache hit 3.6 ms;
  `slotBeforeChangeObject` on an adopted document 1.6 microseconds. A memo per sketch inside
  `notes_for` is safe. The cheap key (`InternalShape.hashCode()`, face count, facade ids) can
  repeat after a dimension change (same ids, same count) if the new compound lands at the freed
  one's address; the cache keeps the faces (253) but not the compound, so its address can be
  reused. Keep the `InternalShape` object in the entry and compare with `isSame`.

### S12-11 Names on a selection button are fitted in quadratic time (cpu, per event)

- When: every update of a dialog's selection button (each pick) and every resize of a
  `NamesButton` (`taskui.py:1538-1560` `set_names`, 1589-1595 `_refit`).
- Evidence: `shown_names.py:12-31` tries every count of names from n - 1 down, joining and
  measuring the whole prefix each time.
- Measured (`s12/fit.py`, `QFontMetrics.horizontalAdvance`, 260 px): 50 names 1.2 ms, 200 names
  18.5 ms, 500 names 120 ms per call; bounding the count first with a binary search on the
  prefix width (prefix widths only grow), then the same downward scan: 0.13 / 0.42 / 0.95 ms,
  the same text in all three cases.
- Fix: as measured (`s12/fit.py` `fast`): the largest count whose prefix alone fits is an upper
  bound (the shortened text is the prefix plus " + k more"), so the scan starts there.
- Tests: unit tests of `shown_names` (add cases with 1, 2, 50, 500 names against the old
  function), `book_shell_dialogs.py`, `sketch2_palette.py`.
- **Verification (2026-12-14): CONFIRMED; fix safe.** Re-ran `s12/fit.py` (offscreen
  PySide6): current 1.24 / 20.4 / 124 ms for 50 / 200 / 500 names, bounded 0.13 / 0.39 / 1.00 ms,
  same text. Called from `taskui.py:1549` (`set_names`) and 1591 (`_refit`, run by `resizeEvent`
  1608-1613 and `showEvent` 1615-1620). Same output as long as a longer prefix is never narrower
  (appending glyphs; true for real fonts).

### S12-12 Face-against-face loops rebuild the other body's face list for every face (freeze, per operation)

- When: `_touch_kind`: in the pre-check's contacts for bodies whose cut does not close (edge or
  corner contact, a pin in a hole), once per geometry (cached); `_rigid_rows`: every solve with
  Remove rigid body modes on (default off, `simulation_core.py:84`), per pair of model solids.
- Evidence: `simulation.py:983-993` (`for fb in sb.Faces` inside `for fa in sa.Faces`, and
  `fb.BoundBox` per pair); `simulation.py:2298` `any(fa.isSame(fb) for fa in solids[i].Faces for
  fb in solids[j].Faces)` (the inner `.Faces` is built again for every `fa`).
- Measured (`s12/shapes.py`, two 42-face blocks): the box loop 120 ms -> 7.1 ms with B's faces
  and boxes listed once (same candidates); the pair test 51.6 ms -> 4.5 ms with the faces listed
  once and bucketed by `hashCode()` (isSame implies the same TShape and location, hence the same
  hash; isSame confirms), same answer. Both grow with the square of the face count.
- Fix: hoist the lists and boxes out of the loops; hash buckets for `isSame`.
- Tests: `sim_setup_two.py`, `sim_qa_engine.py`, the simulation benchmarks.
- **Verification (2026-12-14): CONFIRMED; fix safe.** The generator at `simulation.py:2298`
  evaluates `solids[j].Faces` again for each `fa`; `_touch_kind` (983-993) the same for
  `sb.Faces`. Checked the bucket's premise where it matters: in a `generalFuse` of two touching
  boxes the shared face is `isSame` across the two solids with orientations Forward / Reversed
  and equal `hashCode()` (OCC's hash is TShape + Location, no orientation). Frequency is low:
  `_touch_kind` only for pairs whose section does not close, cached per geometry; `_rigid_rows`
  only with Remove rigid body modes on (off, `simulation_core.py:84`).

### S12-13 The results module starts a timer, a permanent document observer and the whole simulation code at start-up, for everyone (startup/battery, startup + per event)

- When: at start-up (every `*_ui.py` is imported, `commands.py:687-701`) and then for the whole
  session, simulation used or not.
- Evidence: `simulation_results_ui.py:18-24` imports `simulation`, `simulation_results`,
  `simulation_results_core`, `simulation_results_view` at the top; 2636-2644 starts a 1 s
  QTimer at import, which keeps firing every 3 s for the whole session (352-361);
  `ensure_watch` (319-335) installs `_DocWatch` (363-430) for good: `slotChangedObject` on every
  property change of every document, `slotCreatedObject`, `slotDeletedObject` (reads
  `obj.InList` for every deleted object, 383-388), `slotRecomputedDocument` arms an 80 ms
  single-shot per recompute (431-442).
- Measured (`s12/imp2.py`, `s12/imp3.py`): importing `simulation`, `simulation_results_core` and
  `simulation_results` (the other simulation modules already loaded, as the MANUFACTURE dialogs
  load `simulation_dialogs`) 15 to 20 ms and 2.4 MB of Python objects (part of it standard
  library that other modules may load anyway: `subprocess`, `hashlib`, `html`);
  `simulation_results_view` not measured (needs the GUI). Observer: about +3 microseconds per
  property change (noisy).
- Fix (same behaviour): import those modules inside the functions that use them (the
  `COMMANDS` table only needs the command classes); stop the watch timer once the ribbon is
  hooked and hook a new ribbon from where the shell makes it; install `_DocWatch` on the first
  `show()` / `start_compare()` and remove it when no Session or Compare is left (setting
  `shown_again = True` when it is attached, which is what a missed creation would have done).
- Tests: `simres_workspace.py`, `sim_setup_workspace.py`, `sim_qa_close.py`,
  `sim_qa_results_close.py`, the GUI smoke test (start-up).
- **Verification (2026-12-14): CONFIRMED cost; removing the observer as written leaks
  results.** Top-level imports at `simulation_results_ui.py:20-23` (`simulation_results_panels`
  also imports `simulation` at top but is loaded lazily, 673). My headless measurement (3 runs):
  importing `simulation`, `simulation_results_core`, `simulation_results` 139-162 ms and 2.54 MB
  traced when the standard library modules they pull in (`subprocess`, `hashlib`, `tempfile`,
  `shutil`...) are not loaded yet; the report's 15-20 ms is the case where they are. Edge case:
  `_DocWatch.slotDeletedDocument` is the only caller of `results_data.forget`
  (`simulation_results_ui.py:423`), and ResultData is also cached with no Session by the AI tools
  (`ai/actions/simulate_actions.py:564-568` -> `simulation_results.data`). Removing the watch when
  no Session or Compare is left would keep those arrays (and dead study objects) after the design
  closes. Keep a document-closed hook while `_CACHE` is not empty (or install the watch from
  `simulation_results.data()`).

### S12-14 Silhouette Split's live preview computes the outline and the split twice, on copies (cpu, per operation)

- When: each preview update of the Silhouette Split dialog (each pick or option change).
- Evidence: `silhouette_ui.py:127-141` `apply` -> `silhouette.build` (`silhouette.py:269-292`)
  -> `preview_pieces` (257-266, 278) -> `compute(bodies.global_shape(base), ...)`; then
  `bodies_panel.py:257-271` `preview.recompute(doc)` -> `SilhouetteSplitFeature.execute`
  (194-224) -> `compute(bodies.global_shape(base), ...)` again (214-215); both
  `global_shape` calls copy (default `copy=True`) though `compute` only reads (reflectLines,
  generalFuse, `split.split_shape` -> `BOPTools.SplitAPI.slice`, `split.py:219-234`).
- Measured (`s12/sil.py`, a 4-face sphere + cylinder): `compute` 14.5 ms ("faces") / 79.5 ms
  ("shelled"); real parts: not measured.
- Fix: `build` hands its pieces to the feature's proxy with a key (base name,
  `base.Shape.hashCode()`, face count, direction, operation) and `execute` reuses them when the
  key matches; `copy=False` where only read.
- Tests: `modify_silhouette.py`, golden models with Silhouette Split.
- **Verification (2026-12-14): CONFIRMED (code; not re-measured); the hand-off must be one-shot.**
  `build` -> `preview_pieces` -> `compute` (`silhouette.py:265, 278`); then `bodies_panel.py:267`
  `preview.recompute` -> `execute` -> `compute` again (214-215). The proposed key misses the
  base's component placement (`global_shape` adds it, `bodies.py:356-364`) and would need the
  direction as a vector, not a link: consume the stored pieces on the next `execute` only (one
  shot), and the key then only guards against a mismatch. `copy=False` is safe here: the only
  OCC operations are `reflectLines` and FreeCAD's `generalFuse` / `slice`, which are
  non-destructive (`TopoShapeExpansion.cpp:4200`, `TopoShape.cpp:2018`); every result is a new
  shape and `execute` stores a copy (`bodies.to_local`).

### S12-15 Trim / Break / Extend hover intersects the curve under the pointer with every curve, on every mouse move (cpu, per event)

- When: every mouse move over a curve while Trim, Break or Extend runs.
- Evidence: `sketch_modify_tools.py:148-161` (Trim), 361-381 (Break), 300-312 (Extend) ->
  `sketch_build.py:423-446` `piece` -> 398-420 `intersections` (an `intersectCC` with every
  other curve) -> 372-389 `curves` (copies of all constraints, all geometry and all projected
  geometry); `sketch.Geometry[geo]` copies the whole geometry list to get one curve
  (`sketch_build.py:428, 401, 451`, and 303-332, 468, 543, 590, 605-621).
- Measured (`s12/trim.py`, 100 curves): 1.15 ms per move, of which `intersections` 1.0 ms; one
  `sketch.Geometry` copy 0.06 ms (four per move).
- Fix (same pieces): cache `intersections(sketch, geo)` per (sketch, geo, `doc_epoch.value()`:
  every geometry change bumps it) and take one Geometry list per call.
- Saving: about 1 ms per move at 100 curves, growing with the curves; about 0.1 ms on the
  same curve.
- Tests: `sketch_modify.py`, `sketch_tools_modify.py`, `sketch_trim_after_spline.py`,
  `sketch_modify_panels.py`.
- **Verification (2026-12-14): CONFIRMED (code; not re-measured); fix needs a guard.**
  `piece` -> `intersections` -> `curves` (`sketch_build.py:423-446, 398-420, 372-389`), on every
  move (`sketch_modify_tools.py:148-161`). `doc_epoch.value()` only moves while its observer is
  installed (`doc_epoch.py:104-111, 143-144`; installed by `browser_ui.py:1403`,
  `timeline_ui.py:745`); without it the cache would never be refreshed after a trim. Cache only
  when `doc_epoch.installed()`.

### S12-16 3D Sketch: the manipulator is rewritten on every mouse move, and tied points copy all geometry to find one (cpu, per event)

- When: every mouse move while 3D Line / Spline runs; every move of a triad drag.
- Evidence: `sketch3d_ui.py:733-742` `moved` -> `_show_manipulator` -> `Manipulator.show`
  (526-543): the transform, three coordinate, three line and three face fields set again
  (`setNum(0)` then `setValues`: two notifications each) though nothing changed;
  `_near_point` (663-682) -> `sketch3d.resolved_points` -> `geo_index` per tied point
  (`sketch3d.py:36-44`: `len(sketch.Geometry)` copies every geometry) and `ref_of` (a
  `getGeometryId`) for every sketch vertex; a triad drag calls `resolved_points` three times
  per move (`sketch3d_ui.py:288-330`) besides `move_point`'s recompute.
- Measured (`s12/geo.py`, 100 curves): `geo_index` 0.104 ms; with `range(sketch.GeometryCount)`
  0.032 ms, same index (`SketchObject.pyi:40`); `len(sketch.Geometry)` alone 0.068 ms.
- Fix (same result): skip `Manipulator.show`'s writes when (anchor, size, plane, placement) are
  unchanged; `geo_index` over `GeometryCount`, and `resolved_points` builds {id: index} once;
  `ref_of` only for the vertex that wins.
- Tests: `sketch2_3d.py`; unit `test_sketch3d_core.py`.
- **Verification (2026-12-14): CONFIRMED (small); fix safe.** `Manipulator.show`
  (`sketch3d_ui.py:526-543`) runs from `moved` (733-742) via `_show_manipulator` (629-633).
  `geo_index` evaluates `len(sketch.Geometry)` once per call, i.e. once per tied point
  (`sketch3d.py:36-44`, via `resolve` in `resolved_points` 147-155). `GeometryCount` exists
  (`SketchObject.pyi:40`). Saving per move is well under a millisecond; worth doing with the
  rest, not alone.

### S12-17 Idle polling in SIMULATION and on RESULTS (battery, idle)

- When: twice a second while the SIMULATION workspace shows; 14 times a second while results
  show.
- Evidence: `simulation_ui.py:505-512` (500 ms) -> `_tick` 522-551: `active_study` scans every
  object of the design (542 -> `simulation.py:171-174`) and `refresh_light` scans again (574);
  `doc_epoch.key()` three times per tick (543, 575, `simulation_glyphs.py:131-150` via
  `follow_zoom` 182). Results: `simulation_results_ui.py:577-580` 70 ms timer -> `_tick`
  1557-1580: `camera_key` (`simulation_results_view.py:612-636`) every tick; every sixth tick
  `_hide_again` (60 objects) and `_follow_bodies`; Compare's `_tick` (2239-2288) also calls
  `gl_widget_of` (`findChildren` over the window, view 566-583) when a pane moved.
- Measured (`s12/obs.py`): `simulation.studies(doc)` on 500 objects 0.59 ms (about 2.4 ms per
  second idle); the results tick: not measured.
- Fix: one `doc_epoch.key()` and one `active_study` per tick, reused (the active study only
  changes through `set_active_study`, which already forces a refresh); for results, an
  `SoFieldSensor` on the camera's position / orientation / height plus the GL widget's resize
  (the legend already filters it) to re-place the tags, and the design-hidden check driven by
  `_DocWatch` with a slow fallback.
- Tests: `sim_setup_workspace.py`, `sim_setup_canvas.py`, `simres_workspace.py`,
  `simres_compare.py`.
- **Verification (2026-12-14): CONFIRMED (small); fix safe.** `_tick` calls `active_study`
  (542) and `refresh_light` calls it again (574); `doc_epoch.key()` at 543, 575 and in
  `_model_centre` (`simulation_glyphs.py:136`). Reusing them within one tick is safe whatever
  changes the active study (nothing runs between the two calls). The results-tick sensor idea
  must keep the slow fallback: a display-mode change reaches only the Gui side
  (`simulation_results_ui.py:390-395`).

### S12-18 Auto project follow-up after every recompute builds lists before its memo check; Project rebuilds the part's edge list per edge (cpu, per operation)

- When: after every recompute (`timeline_ops.py:176-182` -> `follow_all`), per sketch that keeps
  Create Sketch's point; `missing_edges` on each Project click over a face or edge.
- Evidence: `sketch_auto_project.py:398-415` -> `follow` 334-357: `_followable` (235-264:
  `PropertiesList`, `auto_curves_left` copies all projected geometry 114-128, `owner_body`
  twice, the edit check) and `_step_before` (267-279: `body.Group`, `PropertiesList` and `Shape`
  of the earlier steps) run before the memo (`_state`, 316-331) is compared;
  `missing_edges` 131-167: `shape.Edges` is built again for every edge of the face (142-146).
- Not measured.
- Fix: compare a cheap memo first (sketch's ExternalGeometry links, Placement, the body's Group
  names and the previous step's shape hash); hoist `shape.Edges` out of the loop (or match by
  `hashCode` buckets as in S12-12).
- Tests: the Auto project / fixsketch golden models, `sketch_tools_extrude.py`.
- **Verification (2026-12-14): UNCERTAIN (code confirmed, saving not shown).** `_followable` and
  `_step_before` do run before the `_state` memo (`sketch_auto_project.py:342-350`), and
  `missing_edges` rebuilds `shape.Edges` for every edge of the face (142-146). But the proposed
  cheap memo still needs the step before the sketch (its shape hash), which is most of
  `_step_before`'s work, and nothing was measured. The `missing_edges` hoist (or `hashCode`
  buckets, safe as checked in S12-12) is safe and runs once per Project click.

## Checked and not reported (no saving worth a change, or runs rarely)

- `sketch_axes.AxisColours.apply` runs a Coin search from the scene root on every mouse move in
  a sketch (`sketch_axes.py:151-155`, `sketch_mode.py:2460-2463, 2543-2545`): the node is found
  under FreeCAD's `EditingRoot`, which comes before every object in the scene
  (`src/Gui/View3DInventorViewer.cpp:607-621`), so the search stops early; a whole-scene search
  of 10,000 nodes costs 0.9 ms (`s12/search.py`) and only happens when the name is missing.
- `sketch_areas.AreaPicker` hover is a 40 ms single-shot restarted on each move (it runs once the
  pointer pauses) and its region test is pure Python with box checks (`sketch_areas.py:77-80,
  280-311`, `sketch_areas_core.py:54-72`).
- `shortcuts.apply` walks all FreeCAD commands once when the interface turns on.
- `simulation.Job.poll` (150 ms during a solve) and `simulation_solve_dialog._update_status`:
  only while a solve runs; Gmsh and CalculiX dominate. `_mesh_groups`, `_mesh_stats` (sampled),
  `_thin_wall_note` (sampled), the numpy result fast paths: per solve, already vectorised.
- `simulation_core`, `simulation_setup_core`, `simulation_results_core` (pure functions),
  `sketch3d_core`, `sketch_areas_core`, `sketch_area_id_core`, `shortcuts_core`: called by the
  hot paths above; their own loops are small.
- `sketch_centerline.lines` returns at once for a sketch without centerlines.
- `simulation_dialogs.contact_pairs` (uncached distances) runs only when the Contacts dialogs
  open.
- The selection gate of the Structural Constraints / Loads dialogs (`simulation_panels.py:44-62,
  392-408`) reads one face's surface per preselection change: small.
- Legend / animation bar / pane note each filter the 3D view's events in Python for Resize and
  Show only (`simulation_results_view.py:1151-1157`, 1304-1310, 1412-1418): a few microseconds
  per event of that one widget (see S12-03 for the general point).
- `simulation_results_ui` command `IsActive` methods (Compare's reads every study's
  `NodeNumbers`): the ribbon asks only when a menu opens (`ribbon_ui.py:318-327`); whether
  FreeCAD's own action update asks more often was not checked.

## Files read (32)

1. src/Mod/Fission180/fission180/shortcuts.py
2. src/Mod/Fission180/fission180/shortcuts_core.py
3. src/Mod/Fission180/fission180/shown_names.py
4. src/Mod/Fission180/fission180/silhouette.py
5. src/Mod/Fission180/fission180/silhouette_ui.py
6. src/Mod/Fission180/fission180/simulation.py
7. src/Mod/Fission180/fission180/simulation_browser.py
8. src/Mod/Fission180/fission180/simulation_core.py (structure; settings, options, check, and
   the functions the hot paths call)
9. src/Mod/Fission180/fission180/simulation_dialogs.py (structure; DOF View, contacts, gravity)
10. src/Mod/Fission180/fission180/simulation_glyphs.py
11. src/Mod/Fission180/fission180/simulation_panels.py (structure; gate, picks, preview)
12. src/Mod/Fission180/fission180/simulation_results.py
13. src/Mod/Fission180/fission180/simulation_results_core.py (structure; texture, legend,
    surface, ray_hit, nearest, straight_tets, level_set, cut, iso, tet_boxes, locate,
    refine_quadratic, animation timing)
14. src/Mod/Fission180/fission180/simulation_results_panels.py (hover, probes, slice, point
    probes, iso, dialogs' structure, solve-here poll)
15. src/Mod/Fission180/fission180/simulation_results_ui.py
16. src/Mod/Fission180/fission180/simulation_results_view.py
17. src/Mod/Fission180/fission180/simulation_setup_core.py (structure; pure helpers)
18. src/Mod/Fission180/fission180/simulation_solve_dialog.py (dialog, job loop, status, mesh
    display)
19. src/Mod/Fission180/fission180/simulation_ui.py
20. src/Mod/Fission180/fission180/sketch3d.py
21. src/Mod/Fission180/fission180/sketch3d_core.py
22. src/Mod/Fission180/fission180/sketch3d_ui.py
23. src/Mod/Fission180/fission180/sketch_area_fill.py
24. src/Mod/Fission180/fission180/sketch_area_id.py
25. src/Mod/Fission180/fission180/sketch_area_id_core.py
26. src/Mod/Fission180/fission180/sketch_area_pick.py
27. src/Mod/Fission180/fission180/sketch_areas.py
28. src/Mod/Fission180/fission180/sketch_areas_core.py
29. src/Mod/Fission180/fission180/sketch_auto_project.py
30. src/Mod/Fission180/fission180/sketch_axes.py
31. src/Mod/Fission180/fission180/sketch_build.py
32. src/Mod/Fission180/fission180/sketch_centerline.py

Read for context (outside the chunk): `bodies.py:263-375, 611-639`, `bodies_panel.py:240-300`,
`doc_epoch.py`, `browser_ui.py:98-128, 455-462, 1282-1285, 1457-1520`, `commands.py:670-720`,
`ribbon_ui.py:105-130, 300-330, 655-680`, `taskui.py:1535-1600`, `extrude.py:230-290`,
`sketch_regions.py:21-60, 137-190`, `sketch_mode.py:964-981, 1200-1215, 2450-2605`,
`sketch_modify_tools.py:140-170, 300-385`, `split.py:219-234`, `timeline_ops.py:170-185, 333`,
`pickpanel.py:235-255`, `src/Mod/Part/App/TopoShape.cpp:350-392`,
`src/Mod/Part/App/TopoShapePyImp.cpp:2086-2098, 2753-2800`,
`src/Mod/Part/App/TopoShape.pyi:1010`, `src/Mod/Fem/App/FemMeshProperty.cpp:94-99`,
`src/Mod/Fem/App/FemMesh.cpp:98-150`, `src/App/DocumentObserverPython.cpp:58-99`,
`src/Gui/View3DInventorViewer.cpp:595-625`, `src/Mod/Sketcher/App/SketchObject.pyi:40`.

## Verification (2026-12-14)

Adversarial check of every finding above (a second agent, wave 1; no source file changed).

**In plain words.** Every cost in this report is real: the code does what it says, as often as it
says, and the numbers held up when I ran the measurements again. Two findings are small (S12-16,
S12-17) and one is not proven to be worth the work (S12-18). The important part for wave 2 is that
seven of the proposed fixes need a change before they are safe, because as written they would
either change what you see in a rare case or quietly keep memory the fix was meant to free:

- S12-01 and S12-10 remember results by FreeCAD's shape "hash", which is a memory address: a new
  shape can land where an old one was freed. The cache must hold the shape itself.
- S12-04: the animation shortcut needs about 10 MB more memory (only while animating), and the
  reaction tags must still follow design edits.
- S12-05: the faster colour positions must not replace the function the slice cap and arrows use.
- S12-08: smaller index arrays only help if the result functions stop converting them back.
- S12-13: the results' document watcher is also what frees results when a design closes.
- S12-14 and S12-15: a hand-off and a cache that need a "use once" rule and a guard.

**How.** Read every cited line (the line numbers all match the current tree); followed callers and
timers; re-ran the report's scripts `s12/fill.py`, `s12/inside.py`, `s12/anim.py`, `s12/ray.py`,
`s12/fit.py` and my own checks (scratch: shared-face hash across a general fuse, 200 freed/new
shape hash pairs, `global_shape` copy cost, `countElement`, the simulation imports). Sandbox:
4 shared x86_64 cores (load average 6-7 during the runs), FreeCAD 1.1.4 AppImage `freecadcmd`,
NumPy 1.26.4, offscreen PySide6, no GPU; medians of 3-20 runs. Times moved by 10-40 % against
the report's (other agents' builds); the ratios held.

| Finding | Verdict | Fix as written | Re-measured / note |
|---|---|---|---|
| S12-01 | confirmed | needs change (hold the shape in the memo) | Volume 36.8, Area 53.8, CoM 54.8, len x3 35.1 ms; key 0.68 ms |
| S12-02 | confirmed | safe | second `complete()` 27.7 ms |
| S12-03 | confirmed | safe | 2.09 ms -> 0.11 ms, Faces list 0.68 ms |
| S12-04 | confirmed | needs change (RAM, reaction key) | 27.2 ms -> 0.8 ms per frame |
| S12-05 | confirmed | needs change (keep `_positions` for cap / arrows) | positions 9.0 -> 0.1 ms |
| S12-06 | confirmed | safe (per-call memo) | 41.5 ms moved, 0.03 ms not |
| S12-07 | confirmed | safe | 35.1 ms -> 0.68 ms |
| S12-08 | confirmed | needs change (int32 only with the core casts) | code-checked |
| S12-09 | confirmed | safe (RAM while a probe dialog is open) | 23.2 ms -> 12.0 ms |
| S12-10 | confirmed | needs change (hold InternalShape) | fingerprint 3.5 ms |
| S12-11 | confirmed | safe | 124 ms -> 1.0 ms at 500 names |
| S12-12 | confirmed | safe | shared face: equal hash across orientations |
| S12-13 | confirmed | needs change (keep the close hook for `_CACHE`) | import 139-162 ms cold, 2.54 MB |
| S12-14 | confirmed | needs change (one-shot hand-off) | not re-measured |
| S12-15 | confirmed | needs guard (`doc_epoch.installed()`) | not re-measured |
| S12-16 | confirmed (small) | safe | code-checked |
| S12-17 | confirmed (small) | safe | code-checked |
| S12-18 | uncertain | safe, saving unknown | not measured by either agent |

**Coverage.** The report's "Files read" list is exactly the 32 files of chunk 12 in
`.fission180-cache/quest-native/sweep/chunks.json`. Seven were read in part ("structure", as the
list says: `simulation_core`, `simulation_dialogs`, `simulation_panels`,
`simulation_results_core`, `simulation_results_panels`, `simulation_setup_core`,
`simulation_solve_dialog`). I scanned all 32 for timers, observers, event filters and event
callbacks: none besides those reported or listed under "Checked and not reported" runs while
idle (`simulation_ui._Watch` has only document-level slots, `simulation_ui.py:470-484`; the
150 ms timers run only during a solve).
