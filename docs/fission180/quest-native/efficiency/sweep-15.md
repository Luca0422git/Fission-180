# Efficiency sweep, chunk 15 (`taskui.py` ... `upgrade.py`: 43 files, 28,524 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/`, `Fission180Tests/` or
`.fission180-cache/`.

## For Luca, in plain words

This chunk is the timeline at the bottom of the window, the building blocks every command
dialog is made of (the blue drag arrows and the value box next to them), sketch Text, Thread,
the ribbon's tooltips, the title bar, touch and touchpad support, the undo helpers, Unfold /
Refold, the update check and the look (Dark, Light, Neon Lights). Most of it is fine. The
things worth fixing for the headset, biggest first:

1. **Pointing at a step in the timeline can freeze Fission 180 for seconds.** When the mouse
   (or, in VR, the laser) goes over a step, Fission lights up the faces that step made. To find
   them it compares every face of the step with every face of the step before, and for each
   pair it asks FreeCAD again for the faces' surfaces and corners. On a plate with 360 holes
   that is 83,631 comparisons and 3.1 to 5.1 seconds of frozen window, for every step the
   pointer passes over. Asking once per face and looking in the likely place first gives
   exactly the same faces in 0.1 s (S15-01).
2. **Every open command dialog with a drag arrow costs about 5 % of a processor core while you
   only look at it.** Each arrow checks itself 33 times a second, and each check asks Coin 16
   times for things that cannot change within one check (the arrow's distance 11 times, the
   camera 5 times; each question costs 30 to 90 microseconds through the Python bridge).
   Reading them once per check halves it, with the arrow, its box and its highlight exactly as
   before; skipping checks when nothing moved would save almost all of it (S15-02). In VR this
   runs on the same thread that has to deliver the headset's frames.
3. **Designs with tapped holes get slower after every change.** The dashed "cosmetic" thread
   drawing is rebuilt after every recompute (also every live preview while you drag), for every
   open design, and for a tapped hole that goes through all, it shoots a ray through the whole
   part each time: 0.1 s on a 366-face plate, 0.5 s on a 1,606-face plate, per hole step, per
   change. Remembering the answer until that hole changes, and not rebuilding a drawing that
   did not change, removes it (S15-03).
4. **The ribbon's tooltip pictures are never let go.** Each picture shown costs 0.25 MB and stays
   for the whole session; all 378 would be about 94 MB. Keeping the last few is enough (S15-04).
5. Smaller ones: the timeline's re-reading of the design (every 0.4 s while anything changes,
   every 5 s anyway: 11-27 ms per read at 110 steps) asks FreeCAD about 22 things per step,
   many of them twice (S15-05); finding fillet edges again after a change rebuilds the part's
   whole edge list per edge (0.55 s -> 0.05 s for 20 edges, S15-06); the first drag in a dialog
   lists every face of every solid just to count them (S15-07); sketch Text keeps every letter
   of every font you tried (S15-08), copies the whole sketch 8 times to find its frame (S15-09)
   and boxes letters pair by pair (S15-12); the colour marks in the timeline re-scan the design
   for every step on every repaint (S15-10); the title bar's watcher searches the whole window
   for every event it sees (S15-11).

Every fix keeps what you see and do exactly as it is: each one computes the same answer with
less work, and says which test proves it.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 3 to 7 during the runs), Mesa
llvmpipe, no GPU. FreeCAD 1.1.4 AppImage (`.fission180-cache/freecad/squashfs-root`) with
Fission 180 from this checkout:

- headless: `AppRun freecadcmd -c "exec(open(script).read())"` with a throw-away
  `FREECAD_USER_HOME`; designs built with the golden-model builder
  (`Fission180Tests/golden/builder.py`) or plain `Part` shapes;
- GUI: real `freecad` under `xvfb-run` with `tools/fission180/gui_env.sh`'s screen and fonts, a
  throw-away profile and `FISSION180_NO_INTERNET=1` (`run_gui*.sh`, the same way as
  `.fission180-cache/quest-native/E2-idle/run_probe.sh`).

Scripts and raw outputs: `.fission180-cache/quest-native/sweep/s15/` (`hover_bench.py` +
`.out`, `hover_bench2.py` + `.out`, `twin_bench.py` + `.out`, `timeline_bench.py` + `.out`,
`timeline_prof.py` + `.out`, `timeline_bench2.py` + `.out`, `text_bench.py` + `.out`,
`axis_bench.py` + `.out`, `observer_bench.py` + `.out`, `glyph_bench.py` + `.out`,
`swatch_bench.py` + `.out`, `gui_probe.py` + `gui_probe.json`, `gui_probe2.py` +
`gui_probe2.json`, `gui_probe3.py` + `gui_probe3.json`). Times are min / median / max of 3 to
300 runs as given; counts (calls, comparisons, getattr) are exact. Where a number comes from
another report's data it says so (E2-idle's `out/*.json`, sweep 1's `s01/faces_bench.out`, the
speed baseline `Fission180Tests/gui/perf_baseline.json`). Every "prototype" is a copy of the
code with the fix, run on the same input, and its answer compared with today's.
**Quest numbers are guesses**: CPython and OpenCASCADE on the XR2 Gen 2 are expected 2 to 3
times slower per core than this sandbox; nothing here ran on a headset.

## Findings (ranked by expected saving on the Quest)

| id | what | cost | when | saving (sandbox) |
|-|-|-|-|-|
| S15-01 | timeline hover compares every face pair, re-reading surfaces per pair | freeze | per hover over a step | 3.1-5.1 s -> 0.09-0.10 s (411 vs 366 faces) |
| S15-02 | drag arrows poll 33 times a second, re-reading the same Coin values 16 times per poll | CPU, battery | idle with a dialog open | 0.84-1.03 -> 0.36-0.51 ms per poll; ~49 ms/s of main thread for Extrude's two handles |
| S15-03 | cosmetic threads rebuilt for every design after every recompute; ray test per tapped through hole | freeze | per operation (every recompute, preview, undo, visibility change) | 0.1-0.5 s per tapped through-all hole step per change, plus 4-11 ms and a scene change per refresh |
| S15-04 | tooltip card keeps every decoded picture | RAM | per hover, kept for the session | 249 KB per picture, up to ~94 MB |
| S15-05 | timeline read asks ~22 C++ questions per step, many repeated | CPU | idle (every 5 s), every 0.4 s while anything changes | 11-27 ms per read at 110 steps; guess 30-50 % of it |
| S15-06 | `_twin_name` rebuilds the edge / face list and every box per element | freeze | per settle that repairs a step, per timeline move | 0.55-0.73 s -> 0.04-0.05 s (20 edges, 1,092-edge part) |
| S15-07 | first drag of each dialog lists every face of every solid to count them | freeze | per dialog, first drag | up to ~54 ms per 3,000-face solid -> ~0.5 ms |
| S15-08 | sketch Text keeps the outlines of every font tried | RAM | per font previewed, kept for the session | >= 39 KB per letter (8.4 MB for 11 fonts x 20 letters) |
| S15-09 | text frame lookup copies the sketch's geometry 8 times | CPU | per text per sketch refresh, per mouse move of a text drag | 1.8-2.0 ms -> 0.26-0.36 ms per frame read (204 curves) |
| S15-10 | Component Color Swatch re-scans the design per step per paint | CPU | per timeline repaint (every VR panel grab) | 66 us per step per paint (509 objects) |
| S15-11 | title bar filter searches 1,300 widgets on every event the top row gets | CPU | per event | 62-87 us -> ~2 us per event |
| S15-12 | letters merged by pairs, both boxes recomputed per pair | CPU | per text recompute | 11.3 ms -> 0.7 ms (22 letters), O(n^2) |

### S15-01 Hovering a timeline step compares every face pair and re-reads both faces' geometry each time (freeze; per hover)

- When: every Enter of the pointer on a timeline step that is done and not suppressed
  (`timeline_ui.py:330-335` `enterEvent` -> `TimelineWidget.hover`, `timeline_ui.py:1247-1260`
  -> `HoverLook.show` -> `_build` -> `made_by`, `timeline_hover.py:93-130`). Moving the mouse
  along the timeline runs it for every step passed over. In VR the X panel shows the timeline and
  the laser posts Enter events to the widget under it (`vr_panels.py:740-763`), so the same
  happens wherever the laser sweeps over the timeline.
- Evidence: `timeline_hover.py:70-71`
  `for face in shape.Faces: if not any(_same_surface(face, old) for old in base_faces)`: each
  face of the step against each face of its base step. `_same_surface` (`timeline_hover.py:16-55`)
  reads `a.Surface` and `b.Surface` (a new geometry object each), then for planes
  `a.normalAt(0, 0)`, `b.normalAt(0, 0)`, `a.Vertexes[0]` and `b.Vertexes[0]` (a new list of
  every vertex of each face, `timeline_hover.py:27-31`): per pair, not per face.
- Cost (measured, `hover_bench.py`, `hover_bench2.py`): a 190 x 210 mm plate with 360 holes
  (366 faces) as the base, nine bosses added by the step (411 faces): 83,631 `_same_surface`
  calls per hover, 3,124-5,138 ms (4 runs). The faces lit: 45. The plate of the speed benchmark
  (`perf_big_model.py`, 280 hexagon holes, well over 1,000 faces) would need about ten times as
  many comparisons (n^2). In the GUI, a small step (36 faces over 6) took 39-49 ms per hover
  (`gui_probe.json`, `timeline_hover_cut_step`). Quest: 6-15 s per hover on the 411-face step
  (guess, x2-3).
- Fix (same faces): read each face's values once: its surface `TypeId`; for a plane
  `normalAt(0, 0)` and `Vertexes[0].Point`; for a cylinder / cone / sphere `Radius`, `Center`,
  `Axis`; otherwise `BoundBox` and `Area`. Keep them as `App.Vector`s so every dot product and
  difference is the same C++ arithmetic as today. Compare only faces of the same `TypeId` (another
  kind is always False today), with exactly today's tests and tolerances; a face whose values
  cannot be read compares False, as the `try` gives today. Then a "look here first" bucket: base
  faces grouped by a rounded key (canonical normal and plane offset; radius, axis and axis foot;
  box corner and area); a face is tested against its bucket first and, only when nothing there
  matches, against all faces of its kind. The bucket only decides the order of tests that
  `any()` makes, so the answer is the same. Optionally keep the last 4 built highlights keyed by
  (document, step name, `doc_epoch.value()`), so passing back over a step costs nothing.
- Saving (measured prototypes, same 45 faces in the same order): values read once: 176-196 ms;
  values once plus look-here-first: 93-105 ms (5 runs). 3.1-5.1 s -> 0.1 s per hover.
- Risk: low. A face whose `BoundBox` raises (never seen on a valid face) makes today's whole
  hover fail with a warning; the rewrite must keep raising there or the hover lights one more
  face. Tolerances and order unchanged.
- Test: a headless test that runs today's `made_by` and the new one on the golden models' steps
  (extrude, cut, hole, fillet, shell, pattern, a plate with holes) and compares the face index
  lists; `Fission180Tests/gui/scenarios/timeline_browser_qa4.py` (it reads `hovered()`); the
  timing on the 366 / 411-face pair (< 0.2 s). VR: `tools/fission180/xr_check.sh`.
- **Verification (2026-12-14): CONFIRMED.** `timeline_hover.py:70-71` tests every step face
  against the base faces with `any()`; `_same_surface` (16-55) reads `a.Surface`, `b.Surface`,
  `normalAt` and `Vertexes[0]` per pair. Trigger checked: `_ItemButton.enterEvent`
  (`timeline_ui.py:330-335`) -> `hover` (1247-1260) -> `HoverLook.show` (93-113); `leaveEvent` clears it
  (337-342), so passing back over a step rebuilds. VR: `vr_panels.py:741-764` posts `QEnterEvent`s.
  Numbers re-read from `hover_bench.out` / `hover_bench2.out`: today 3,124-5,138 ms (4 runs), prototype 2
  92.7-104.7 ms, same 45 faces. (`hover_bench2.out` prints 27,877 calls: it ran `made_by` once but divides
  by 3; the real count is 83,631.) The prototype keeps a = step face, b = base face, so the asymmetric plane
  and axis tests are unchanged; the bucket only reorders `any()`. Edge case kept by the report: today a
  `BoundBox`/`Area` failure raises only when a same-kind pair is reached, while reading them up front can
  raise for a face never compared (or, with the bucket, not raise where today would): only on an invalid
  face, and the hover then fails with a warning either way.

### S15-02 Drag arrows poll 33 times a second and re-read the same Coin values 16 times per poll (CPU, battery; idle with a dialog open)

- When: from the moment a dialog with a handle opens until it closes, whether or not anything
  moves: `ArrowDragger` (18 dialogs use it: Extrude, Fillet, Hole, Thread, Press Pull, Rib,
  Emboss, Plastic, ...) polls every `POLL_MS = 30` ms (`taskui.py:1295`, `1380-1384`), and each
  poll calls `BoxCarrier.follow_box` (`taskui.py:937-970`), which 7 more handle classes share
  (`extrude_ui.AngleDragger`, `move_ui.Triad`, `revolve_ui.AngleHandle`, ...). Measured
  intervals: 30 ms for both handles of the Extrude dialog (`gui_probe2.json`, `live_handles`).
- Evidence: one `_poll` (`taskui.py:1470-1501`) calls `self.distance()` 11 times
  (`taskui.py:1390-1391` `self.dragger.translation.getValue()[0]`, through `anchor()`, `tip()`,
  `pointing()`, `size`, `_draw()`, `box_geometry()`; counted: 11) and `handle_look.mm_per_px` 5
  times (`size` twice, `box_geometry`'s width, the two plain `PixelScale.update`s; counted: 5).
  Each `self.dragger.translation` is a pivy `__getattr__`, a field lookup by name: 29.5 us
  (`pivy_getattr_translation`); the same field object kept: 0.5 us. Each `mm_per_px` reads the
  camera node and 2-3 of its fields the same way: 76-87 us per call. cProfile of 100 polls:
  1,800 `SoFieldContainer_getField` calls, 58 ms of 138 ms (`gui_probe.json`,
  `arrow_poll_profile`). `ArrowValueBox._covered` (`taskui.py:715-739`) also walks the whole
  window (`findChildren(QTabWidget)`, 1,300 widgets) every 0.5 s per box.
- Cost (measured, GUI, Extrude dialog on a small part): `ArrowDragger._poll` 0.78-1.03 ms
  (median 0.87-1.03, 200-300 polls), `AngleDragger._poll` 0.53-0.61 ms (median). 33 polls a
  second each: about 49 ms of main-thread CPU per second (5 % of a core) while the person only
  looks. A/B in the running app: 969 ms/s with the dialog open, 937 ms/s with the two handles'
  timers stopped (one 10 s window each; most of the 969 is E2-idle's redraw loop, E2-01).
  Quest: 10-15 % of a core per open dialog, on the thread that runs the VR frame loop (guess).
- Fix (same handle, box and highlight):
  1. keep the Coin fields read every poll as attributes when the handle is made
     (`self._translation = self.dragger.translation`, the same for `isActive`), and read the
     distance once at the start of `_poll`, passing it to `anchor` / `tip` / `pointing`;
  2. compute the view's mm-per-pixel at most once per point per poll: a small dict cleared at the
     start of each poll, keyed by (view, point, the pointer's current `as_seen` state; `_poll`
     calls it inside and outside `pointer.as_seen(...)`, and in VR the two differ);
  3. (further, guess: most of the rest) leave `follow_box`, `_follow_zoom` and the hover test
     out when nothing they read has changed since the last poll: the distance, the camera's
     position / orientation / height, the view size, the cursor position and the dragger's
     `isActive`; `place_segment` already keeps such a key (`taskui.py:682-689`), it is only
     computed after the expensive reads.
- Saving (measured prototype of 1 and 2 together, `gui_probe3.py`): 0.84-1.03 ms -> 0.36-0.51 ms
  per poll, handle state, box position, box text and grab scales identical after 300 polls. With
  3 (guess): near zero while nothing moves.
- Risk: low for 1 and 2 (same values, fewer reads); low to medium for 3 (a change the key misses
  would leave the box one poll behind: include everything `place_segment` and `hovered` read).
- Test: the arrow scenarios (`chamfer_arrow.py`, `handles_on_top.py`, `handle_size.py`,
  `polish2_value_boxes.py`, `hover_after_drag.py`, `extrude_feel*.py`, `book_modifyc_hole_drag.py`),
  `check_waits.py`, `xr_check.sh` (the laser grabs arrows through `pointer.as_seen`); a GUI timing
  test: one poll < 0.5 ms with the Extrude dialog open.
- **Verification (2026-12-14): CONFIRMED (cost), fix needs two corrections.** `POLL_MS = 30`
  (`taskui.py:1295`), timer started in `__init__` (1380-1384) and stopped only by `remove`/`_view_gone`;
  counted per `_poll` with a value box: `distance()` 11 (1 increments, 1 `_draw`, 4 hover args, 1
  `_follow_zoom`, 4 `box_geometry`), `mm_per_px` 5; 18 `SoFieldContainer_getField` per poll in the
  profile (11 translation, 2 `isActive`: `drag_guard.py:118` and `box_active`, 5 camera `height`:
  FreeCAD's orthographic camera). 18 dialog modules create `ArrowDragger`, 7 other classes subclass
  `BoxCarrier` (grep). Corrections:
  1. "Read the distance once at the start of `_poll`" is not the same value: `on_drag` / `on_release`
     run inside the poll and call `set_distance` (Press Pull `presspull_ui.py:664`, 793 "the arrow
     stops at the limit"; Surface `surface_ui.py:885-891`, 2224). Today the later `_draw`, hover,
     `_follow_zoom` and `follow_box` read the clamped distance; a value read before the callbacks
     would put the guide, scales and box one poll at the unclamped place (and `_draw` back to it).
     Read it again after the callbacks (or have `set_distance` refresh the cached value).
  2. Step 3 (skip `follow_box` when nothing changed) must still stamp `_polled_at` and
     `_LIVE_HANDLES` (`taskui.py:940-945`): `live_handles()` drops a handle silent for 0.5 s
     (`taskui.py:847-856`), and `selection_ui.py:781` and `vr_pointer.py:275` use it to start a
     drag instead of a selection box. The skip key must also cover `box.refresh()`'s text and the
     other handles' pixels / boxes (`follow_box` 952-962).
  Missed saving, RAM: each field lookup by name leaks (vr-frame.md E3-02). Measured here
  (`.fission180-cache/quest-native/sweep/v15/leak_check.py`, headless, 20,000 calls, tracemalloc):
  `dragger.translation.getValue()` 88.1 B/call, `dragger.isActive.getValue()` 82.1 B/call, a camera
  field 44.1 B/call, a kept field 0.0 B. With the counts above: ~1.35 KB per poll, ~45 KB/s, ~160 MB
  per hour per open Extrude arrow (estimate from measured per-call bytes x counted calls; the
  AngleDragger adds its own). Fix 1 (fields kept) removes most of it.

### S15-03 Cosmetic threads are rebuilt for every open design after every recompute, with a ray test per tapped through hole (freeze; per operation)

- When: 80 ms after any recompute of any document (each live preview of every dialog runs
  `doc.recompute()`, `preview.py:88-97`), undo, redo, document activation and any change of a
  `Tip`, `Suppressed` or `Visibility` property (`thread_ui.py:1185-1213` -> `schedule`,
  `thread_ui.py:1063-1072`). `refresh_all` (`thread_ui.py:1082-1091`) then refreshes every open
  document, not only the one that changed.
- Evidence: `refresh` (`thread_ui.py:1103-1129`) removes the old Coin node, recomputes
  `cosmetic_spots(doc)` (every active feature of every visible body) and adds a new node, also
  when nothing changed (measured: a new node on every refresh, `gui_probe.json`). For a tapped
  hole, `cosmetic_spots` calls `hole.cosmetic_threads(obj)` (`thread_ui.py:1020-1021`). A tapped
  hole with full tap, not modeled (the default, `hole.py:1529-1531`) and extent All
  (`hole.py:1505-1507`) has `ThreadDepthType` "Hole Depth" and `DepthType` "ThroughAll", so
  `cosmetic_threads` calls `through_length(hole)` (`hole.py:1764-1765`), which reads the base
  solid's box and intersects the whole solid with a line (`hole.py:957-971`, 974-987
  `shape.common(line)`), every time.
- Cost (measured): `refresh_all` with 10 cosmetic thread faces in a 53-object design: 4.1-10.6 ms
  (median 4.4, `gui_probe.json`), no tapped hole. The ray test alone: 93-104 ms on a 366-face
  plate, 492-560 ms on a 1,606-face plate (`axis_bench.out`), per tapped through-all hole step,
  per refresh. During a drag in any dialog on such a design, each preview adds it. Quest:
  0.3-1.5 s per hole step per change (guess).
- Fix (same drawing):
  1. `_AppWatch` notes which document signalled (`slotRecomputedDocument(doc)`, `slotUndo...`,
     `slotChangedObject(obj, ...)` give it); the timer refreshes those documents only
     (activation: that document). Another document's drawing does not depend on them.
  2. keep each feature's spots in a dict keyed by (document, feature name), valid while
     (`obj.Shape.hashCode()`, the base's `Shape.hashCode()`, the body's global placement, and
     the values `cosmetic_threads` reads: `Threaded`, `ModelThread`, `ThreadType`, `ThreadSize`,
     `DepthType`, `ThreadDepthType`, `ThreadDepth`, `Depth`, `Diameter`, `ThreadDirection`,
     `Tapered`, the hole's meta string; for a Thread step its `Computed`, `Modeled`,
     `LeftHanded`) are unchanged. A recompute of the hole or of anything it is built on gives
     it a new shape (a new hash), so the cache never serves a stale answer.
  3. when the new spots equal the drawn ones (the same tuples), keep the node: no remove / add,
     so Coin keeps its caches and the view is not marked for a redraw.
- Saving: the ray test once per change of that hole instead of once per change of anything
  (0.1-0.5 s each, sandbox); 4-11 ms and a scene-graph change per refresh where nothing changed.
- Risk: low. The key must include every input of `cosmetic_threads` / `cosmetic_spots` (listed
  above); a missed one would show an old thread until the next change of the hole.
- Test: `hole_thread.py`, `hole_tapped.py`, `hole_qa_thread.py`, `modeling2_holes.py`,
  `book_library2_thread_look.py` (they read `CosmeticThreads`), `hole_thread_inside.py`,
  `book_hardware_holes.py`, plus a new check: the node object is the same after a recompute
  of an unrelated step, and a tapped through-all hole's refresh costs < 5 ms after its first.
- **Verification (2026-12-14): CONFIRMED (cost), cache key needs care.** `refresh_all`
  (`thread_ui.py:1082-1091`) refreshes every open document; `refresh` (1103-1129) removes the old node
  and adds a new one every time; `_AppWatch` (1185-1213) schedules it on every recompute, undo, redo,
  activation, Tip/Suppressed/Visibility change. `cosmetic_threads` (`hole.py:1741-1782`) calls
  `through_length` (974-987) for ThroughAll + "Hole Depth" (set at `hole.py:1529-1531`), which runs
  `shape.common(line)` (957-971) on the base solid (`axis_bench.out`: 93-104 / 492-560 ms). The 80 ms
  timer restarts on every schedule (1063-1072), so a fast drag coalesces previews; the cost is still
  paid at every pause. Fix caveats:
  1. `hashCode()` is the TShape address plus location: after two recomputes inside one 80 ms window
     a new shape can take a freed shape's address and match a stored integer (a stale thread drawn).
     Keep the `Shape` objects themselves in the cache entry (their TShapes stay alive, so no address
     can be reused) and compare with `isSame()` / `hashCode()` against those.
  2. `centres` (`hole.py:888-919`) also reads the profile sketch's shape and placement, `Profile` and
     `Reversed`: covered through the hole's own shape only after the hole recomputes, as today's
     schedule also waits for a recompute.
  3. Keeping the node: a view opened since (`_views`, 1093-1101) must still get it.

### S15-04 The tooltip card keeps every picture it ever showed (RAM; per hover, kept for the session)

- When: each expanded tooltip (hover a ribbon command for 1 s) loads its picture into
  `Card._pictures` and keeps it (`tips_ui.py:83`, `146-155`); nothing ever removes one.
- Evidence and cost (measured, GUI, `gui_probe.json` `tips_cache`): 100 pictures shown ->
  RSS +24,904 KB, 249 KB each (each is 320 x 200 at 32 bits = 256,000 bytes decoded; the PNG
  files are at most 45 KB). `icons/tips/` has 378 pictures: about 94 MB if a person hovers every
  command over a long session; tens of MB for a normal one. Clearing the dict gave back 15 MB of
  the 25 (the rest stayed in the C heap).
- Fix: keep at most 8 pictures (an `OrderedDict` used as LRU: move to end on use, drop the
  oldest). Loading a 45 KB PNG again costs a few milliseconds, far below the 1 s the expanded
  tooltip waits anyway.
- Saving: up to ~92 MB (378 -> 8 pictures kept), about 2 MB kept at most.
- Risk: none (the same pixmap from the same file).
- Test: `tips_hover.py` (it reads `show_seconds`), `tips_sketch_drawing_hover.py`; a GUI check
  that `len(card._pictures) <= 8` after 30 expanded tooltips.
- **Verification (2026-12-14): CONFIRMED.** `Card._pictures` (`tips_ui.py:83`) is filled by
  `picture_of` (146-155) and never emptied; one `Card` per hover helper (`tips_ui.py:526`).
  `icons/tips/` holds 378 PNGs, all 320 x 200 (checked), so 256,000 B each decoded; 378 x 256,000 B =
  ~92 MiB if every one is shown. `gui_probe.json` `tips_cache`: +24,904 KB for 100, 15 MB back on
  clearing. The label keeps its own reference to the shown pixmap, so an LRU never empties the card
  on screen. Fix is behaviour-neutral.

### S15-05 The timeline's read asks FreeCAD about 22 things per step, many of them more than once (CPU; idle and while anything changes)

- When: the timeline's 400 ms timer (`timeline_ui.py:726-728`) reads the whole design
  (`refresh`, `timeline_ui.py:816-842` -> `ops.timeline(doc, deps=False)`) whenever
  `doc_epoch`'s key moved, which every recompute does (so every live preview during a drag:
  about 2.5 reads a second), and at least every 5 s while nothing happens
  (`doc_epoch.SAFETY`, `doc_epoch.py:23`, gate at `timeline_ui.py:801-814`); also after every
  timeline action (`refresh(force=True)`), and `show_marker_state` reads it once more after every
  undo and marker roll (`timeline_ops.py:1131-1137`).
- Evidence: `snapshot` (`timeline_ops.py:908-953`) calls per step `is_suppressed` (2 getattr),
  `is_component` (TypeId), `problem` (`timeline_ops.py:700-742`: `State`, `TypeId`, `Fission180Warning`,
  `_link_props` with a fresh `PropertiesList` per call, `timeline_ops.py:606-622`),
  `_follower_problem` (an `import` per call, `timeline_ops.py:988-995`, then
  `extrude_bodies.lead_kind` -> `is_loft` / `is_sweep` / `is_revolve`, each reading
  `Fission180Type` / `TypeId` again), `components.container_of`, `_step_label` (another
  `PropertiesList`, `timeline_ops.py:2617-2620`), `type_key` (`Fission180Type` again),
  `_key` (`Fission180Rank`, `ID`), `obj.ID` again, `rolls_back` (`TypeId`, `Fission180Type`,
  `Fission180Rolls`), `_locked` (an `import` per sketch, `timeline_ops.py:956-961`); `steps(doc)`
  (`timeline_ops.py:561-576`) reads `_is_step` per object first.
- Cost (measured, headless, 111-step body, `timeline_bench.out`, `timeline_prof.out`):
  `timeline(deps=False)` 11.2-14.7 ms (snapshot 10.1-10.7 ms, the pure-Python `build` 0.9-1.0
  ms); cProfile: 2,480 `getattr` per read (22.5 per step), 276 import statements per read,
  `_follower_problem` 17 %, `problem` 25 %, `_step_label` 6 %. With the window:
  "Timeline: read again, nothing changed" 27.3 ms on the speed benchmark's 110+ step design
  (`Fission180Tests/gui/perf_baseline.json`). E2-idle measured `timeline_ui._poll` at 24 to 312
  ms per minute of idle depending on the design (`E2-idle/out/F1.json`, `N1.json`, `F1b.json`).
  Quest: 30-80 ms per read, a visible hitch every 5 s while idle and 2.5 times a second while
  dragging (guess).
- Fix (same timeline): one pass over the steps that reads each value once into a small record
  (`Name`, `TypeId`, `Fission180Type`, the property-name set once, `State`, `ID`, `Label` /
  step label, `Suppressed`, `Fission180Suppressed`, rank, group, rolls) and hands the record to
  `problem`, `_follower_problem`, `rolls_back`, `type_key`, `_key`; the imports at the top of
  `snapshot` (once per read, not per step); `_step_label` with `getattr(obj, STEP_LABEL, MISSING)`
  instead of building `PropertiesList` (a missing property raises `AttributeError`, so the
  default is the same test). Nothing changes the document during a read, so values read once are
  the values read five times.
- Saving: guess 30-50 % of each read (about half of the 22 questions per step are repeats; not
  prototyped). The cadence itself (every 5 s, and on every preview) is `doc_epoch`'s design, in
  E2-idle's scope.
- Risk: low (pure refactor; the result is compared field by field).
- Test: a headless test that builds the golden models and compares `ops.timeline(doc)` (every
  `Item` field, `marker`, `tips`, `before`) and `core.signature` before / after; the timeline
  scenarios (`timeline_browser*.py`, `polish2_timeline_groups.py`, `timeline_roll_view.py`,
  `gaps_timeline_start.py`); `perf_big_model.py`'s "Timeline: read again" line.
- **Verification (2026-12-14): CONFIRMED (repeated reads and cadence); saving is an
  unprototyped guess.** `snapshot` (`timeline_ops.py:908-953`) per step: `is_suppressed`,
  `is_component`, `problem` (700-742, `_link_props` builds `PropertiesList` each call, 606-622),
  `_follower_problem` (import inside a `try`, 988-995), `container_of`, `_step_label` (`PropertiesList`
  again, 2617-2620), `type_key`, `_key`, `obj.ID`, `rolls_back`, `_locked` (import, 956-961). Gate:
  400 ms timer (`timeline_ui.py:726-728`), `doc_epoch` key or `SAFETY = 5.0` (`doc_epoch.py:23`,
  `timeline_ui.py:801-814`). `timeline_prof.out`: 24,798 getattr / 10 reads = 2,480 per read;
  `_handle_fromlist` 2,763 / 10 = 276 per read; `timeline_bench.out` 11.2-14.7 ms. In the profile
  getattr is ~20 % of the read, `_link_props` + `_step_label` ~13 %, the imports ~3 %: 30-50 % is
  optimistic; 20-40 % is the more likely range. Fix caveat: keep the `extrude_bodies` import inside
  a `try` when hoisting it (today an import failure gives ("", ""), a hoisted bare import would drop
  the whole read).

### S15-06 Finding a step's edges again rebuilds the part's edge list and every edge's box for each edge (freeze; per operation)

- When: `repair_references` (`timeline_ops.py:2452-2508`) runs in every `settle` (after every
  recompute Fission starts or sees, `timeline_ops.py:125-157`, 248-300) and calls
  `_twin_name` for each remembered edge / face of a fillet, chamfer, shell, draft or Press Pull
  whose base step moved, lost its names or broke (a step added at a rolled-back marker, a step
  before it deleted or edited); `_names_on` (`timeline_ops.py:2308-2332`) does the same for
  every rebased step of a timeline move.
- Evidence: `_twin_name` (`timeline_ops.py:2335-2348`) reads `shape.Edges` or `shape.Faces` (a
  new list of every edge / face) per element, and `_same_place` (`timeline_ops.py:2351-2364`)
  computes each candidate's `BoundBox` again for every element. N elements on a part of E edges:
  N edge lists and up to N x E boxes.
- Cost (measured, `twin_bench.out`): 20 edges on a 366-face, 1,092-edge plate: 553-734 ms.
  The speed benchmark's plate (`perf_big_model.py`) has several thousand edges. Quest: 1-2 s per
  repair of a 20-edge fillet on that plate (guess).
- Fix (same names): `_twin_names(shape, elements)`: the edge / face list read once per shape and
  kind, each candidate's box computed the first time it is needed and kept for the other
  elements; the same tests in the same index order, so the first match is the same.
  `repair_references` and `_names_on` call it once per step.
- Saving (measured prototype, same 20 names): 43-50 ms; 0.5-0.7 s saved per repaired 20-edge step.
- Risk: none.
- Test: the prototype's comparison as a headless test (`twin_bench.py`'s case); the golden models
  and scenarios that move steps or add at a rolled-back marker (`timeline_rolled_cut.py`,
  `book_modify_thread_chamfer.py`, `journey_plastic_timeline.py`).
- **Verification (2026-12-14): CONFIRMED.** `_twin_name` (`timeline_ops.py:2335-2348`) reads
  `shape.Edges` / `shape.Faces` per element and `_same_place` (2351-2364) each candidate's `BoundBox`;
  callers `repair_references` (2452-2508, `[_twin_name(shape, e) for e in elements]`) and `_names_on`
  (2308-2332). `twin_bench.out`: 553-734 ms today, 43-50 ms prototype, same names. The prototype keeps
  index order and the first match. `_names_on` can return `None` after the first unmatched element:
  computing all twins first costs a little more there, same result (no side effects).

### S15-07 The first drag in a dialog lists every face of every solid just to count them (freeze; per dialog)

- When: once per dialog, at the first change made while a mouse button is held and before a
  rebuild during a drag has been timed (`Panel.schedule` -> `_slow` -> `_heavy_part`,
  `taskui.py:1836-1851`, 1888-1899, 1902-1922): exactly when the person starts dragging.
- Evidence: `taskui.py:1909-1917` reads `obj.Shape` and `len(shape.Faces)` for every body and
  every visible `Part::Feature` (sketches included) until one has 120 faces; on a design of many
  small parts it reads them all. `shape.Faces` builds one Python object per face.
- Cost (measured by sweep 1 on a 3,006-face solid, `s01/faces_bench.out`): `len(shape.Faces)`
  54-64 ms, `shape.countSubElements("Face")` 0.47-15.7 ms (both 3,006). A design of 300 bodies
  of 50 faces lists about 30,000 faces (guess: 0.3-0.5 s).
- Fix (same answer): `shape.countSubElements("Face") >= self.HEAVY_FACES`.
- Saving: tens to hundreds of ms of freeze at the start of a drag on big designs.
- Risk: none (the same count, sweep 1 checked).
- Test: `extrude_feel*.py`, `extrude_cut_drag_live.py` (the slow-drag path), a headless check
  that the count matches `len(Faces)` on the golden models' shapes.
- **Verification (2026-12-14): CONFIRMED.** `_heavy_part` (`taskui.py:1902-1922`) is cached per
  dialog (`self._heavy`) and reached from `_slow` only with a button held and no `_held_cost`
  (1888-1899): once per dialog, at the first drag. `s01/faces_bench.out`: `len(Faces)` 53.9-63.6 ms,
  `countSubElements Face` 0.47-15.7 ms, both 3,006. Small (one-off, tens of ms) but behaviour-neutral.

### S15-08 Sketch Text keeps the outlines of every font tried, for the whole session (RAM; per font previewed)

- When: every preview of the Text dialog (`text_ui.py:1280-1304`, 40 ms after a change, also on
  each font picked in its font box) and every text recompute outlines the text's characters in
  its font and keeps them in `text._GLYPHS` (`text.py:264-273`): wires, faces and their
  discretised outlines and triangles as Python tuples (`text.py:164-189`). One cache per font
  file and synthetic weight, never emptied.
- Cost (measured, `glyph_bench.out`): 11 fonts x "Hello World 0123456789": 216 glyphs, 52,906
  points kept as Python tuples; clearing the cache gave back 8.4 MB (39 KB per glyph; RSS had grown
  93 MB while outlining, the rest not attributed: FreeType / OpenCASCADE / Python allocators).
  About 0.8 MB per font previewed with a 20-character text; trying all 59 families: ~45 MB (guess).
- Fix: keep the glyph caches of the last 4 fonts used (an LRU of `_FontGlyphs`); a font used
  again is outlined again, the same outlines from the same file.
- Saving: all but 4 fonts' glyphs (several MB to tens of MB in a long session).
- Risk: none (same outlines; re-outlining a font costs ~0.1-0.2 s, sandbox).
- Test: `sketch_text_*.py`, `text_on_face.py`, the text golden models; a check that
  `len(text._GLYPHS) <= 4` after previewing 10 fonts.
- **Verification (2026-12-14): CONFIRMED (RAM); the LRU of 4 as written can make things much
  slower.** `_GLYPHS` (`text.py:264-273`) is never emptied; `glyph_bench.out`: 216 glyphs, 8.4 MB back
  on clearing, 11 fonts outlined in 2.4 s (~0.2 s per font). But plans are not cached: the open sketch's
  text layer re-plans every text on every refresh (`text_ui.py:380-384` -> `plan_of`, 187-191 ->
  `text.plan` -> `font_glyphs`, `text.py:531`), 60 ms after any sketch change, and each text recompute
  plans again. A sketch or design with 5 or more fonts in use would cycle a 4-font LRU (each access
  evicts the next font needed) and re-outline every font on every refresh: ~0.2 s per font, ~1 s per
  refresh with 5 fonts. Fix: never evict a font used by a text of an open document (pin them); evict
  only fonts that were previewed and are not used, keeping the last 4 of those.

### S15-09 The text frame is found by copying the sketch's whole geometry list up to 8 times (CPU; per sketch refresh and per drag move)

- When: `read_frame` runs for every framed text on every refresh of the open sketch's text layer
  (`text_ui.py:371-397` -> `plan_of` -> `text.plan` -> `frame_of`, `text.py:550-562`; the layer
  refreshes 60 ms after any change of the sketch, `text_ui.py:1828-1840`), on every left press
  (`frame_corner_at`, `text_ui.py:520-535`), and in every text execute; `geo_index` also runs 4
  times in `_is_fixed` (`text_ui.py:405-410`), `move_frame` (each mouse move of a text drag,
  `text_ui.py:597`) and `set_frame` (each mouse move of a frame-corner drag, `text_ui.py:620`).
- Evidence: `geo_index` (`text.py:728-739`) does `count = len(sketch.Geometry)`: a copy of every
  curve of the sketch, only to count them; `read_frame` (`text.py:757-776`) calls it 4 times and
  then `sketch.Geometry[index]` 4 times (4 more full copies).
- Cost (measured, `text_bench.out`, 204-curve sketch): one `sketch.Geometry` 0.19-0.24 ms;
  `read_frame` 1.76-1.98 ms; 4 x `geo_index` 1.00-1.13 ms; `move_frame` 2.2-2.6 ms;
  `set_frame` 12.2-17.9 ms (with its solve). It grows with the sketch, per text.
- Fix (same values): `geo_index` counts with `sketch.GeometryCount` (`SketchObject.pyi:40`,
  `SketchObjectPyImp.cpp:2513-2516`: the same size); `read_frame`, `set_frame`, `move_frame`,
  `_is_fixed` and `remove_frame` build `{geometry id: first index}` in one pass over
  `getGeometryId(i)` and read `sketch.Geometry` once.
- Saving (measured prototype, same frame): `read_frame` 0.26-0.36 ms (-1.5 ms per text per
  refresh at 204 curves); about -1 ms per drag move from the 4 `geo_index` copies.
- Risk: none (first match kept, `if not geo_id` kept).
- Test: `sketch2_text_frame.py`, `sketch_text_*.py`; a headless test comparing `read_frame`
  before / after on sketches with deleted and re-added frame lines.
- **Verification (2026-12-14): CONFIRMED.** `geo_index` (`text.py:728-739`) does
  `len(sketch.Geometry)`; `read_frame` (757-776) calls it 4 times plus `sketch.Geometry[index]` 4 times.
  `GeometryCount` is `Geometry.getSize()` (`SketchObjectPyImp.cpp:2513-2516`): the same count.
  Callers checked: `_refresh_now` -> `plan_of` -> `frame_of` -> `read_frame` per text per refresh,
  `_is_fixed` (`text_ui.py:405-410`), `frame_corner_at` (520-535), `move_frame` / `set_frame` per drag
  move (597, 620). `text_bench.out`: 1.76-1.98 -> 0.26-0.36 ms, same frame. The id map must keep
  `setdefault` (first index) and, as today, stop at the first index whose `getGeometryId` raises;
  `set_frame` must read the frame again after its solve (it does, through `read_frame`).

### S15-10 With Component Color Swatch on, each step's paint re-scans the design's components (CPU; per timeline repaint)

- When: `_ItemButton.paintEvent` (`timeline_ui.py:377-382`) calls `step_colors(item)` for every
  step painted; in VR each grab of the timeline panel paints every visible step
  (`vr_panels.py:586-601`). With the swatch on, `component_colors_ui.step_colors`
  (`component_colors_ui.py:374-395`) calls `components.list_components(doc)` (a type search and
  a sort) twice per step (once directly, once in `component_color`, line 57) plus the step's
  owner lookup.
- Cost (measured, `swatch_bench.out`, 509 objects, 10 components, 30 steps): 66 us per step per
  paint with the swatch on (6 us off). A 110-step timeline: ~7 ms per full repaint; on a
  6,000-object assembly more (the type search runs over all objects; not measured).
- Fix (same colours): remember each step's marks keyed by (document name,
  `doc_epoch.value()`, swatch on/off, step name); any change of a component, of its colour index
  (`Fission180ComponentColor` is a property: a change moves the epoch) or of the structure moves
  the epoch, so a stored answer is never stale.
- Saving: ~60 us per step per paint (about all of it).
- Risk: low (`doc_epoch` must be installed, as the timeline's `start()` does).
- Test: `book_library2_color_swatch.py` (`marks_shown`), plus a check that toggling the swatch
  and cycling a component's colour repaint the marks.
- **Verification (2026-12-14): CONFIRMED, only with the swatch on.** `paintEvent`
  (`timeline_ui.py:377-382`) -> `step_colors` -> `component_colors_ui.step_colors` (374-395):
  `list_components` there and again in `component_color` (57) per owner. The swatch is off unless the
  person turns it on (`swatch_on`, `component_colors_ui.py:295-299`, `GetBool(..., False)`).
  `swatch_bench.out`: 66.3 us per step on, ~6 us off. The memo's inputs are all document state that
  moves `doc_epoch` (its App observer has `slotChangedObject`, `doc_epoch.py:76`) or are in the key
  (swatch preference, document); `PALETTE` is a constant (`component_colors_ui.py:21`).

### S15-11 The title bar's event filter searches the whole window for every event of the top row (CPU; per event)

- When: Linux (and any non-Windows) builds with Fission 180's own title bar (the default): the
  filter sits on the main window and on the top row (`titlebar_ui.py:415-431`) and runs for
  every event either receives (paints, layout requests, hover, ...).
- Evidence: `_Watcher.eventFilter` (`titlebar_ui.py:323-357`) calls `_main()`
  (`Gui.getMainWindow()`) per event, and for the row `wanted()` (`App.ParamGet(...).GetString`)
  and `_row()` (`titlebar_ui.py:72-76`: `mw.findChild(QToolButton, "Fission180Profile")`, a
  recursive search of the whole window) before it even looks at the event's type; only 4 mouse
  event types do anything.
- Cost (measured, GUI, 1,300 widgets): 62-67 us per event on the row (`findChild` 31-34 us,
  `_row()` 42-45 us, `wanted()` 5 us), 9 us on the main window (`gui_probe.json`). E2-idle's data:
  690 calls a minute with Neon Lights' Home in front (86 us each, 59.7 ms/min,
  `E2-idle/out/N1.json`), 24 a second with a dialog open (63 us each, `smoke5.json`).
- Fix (same behaviour): test the event type first: `Resize` / `WindowStateChange` / `Show`
  (the main window's part, as today), mouse `Press` / `DblClick` / `Release`, `MouseMove` only
  while a move is under way (`_state["drag"]`); every other event returns False at once, which is
  what it returns today after the search. Then the existing checks, unchanged.
- Saving: ~60-85 us per event -> ~2 us (1-1.5 ms per second in the busiest states measured).
  In a VR-only Quest build the title bar is not needed at all (startup report E1-11).
- Risk: none (non-mouse events return False today too).
- Test: `Fission180Tests/gui/scenarios/title_bar.py` (move, double-click maximize, grips).
- **Verification (2026-12-14): CONFIRMED.** `_Watcher.eventFilter` (`titlebar_ui.py:323-357`)
  calls `_main()` per event, then for anything not the main window `wanted()` and `_row()` (72-76,
  `findChild` over the window) before testing the type; only DblClick, Press, MouseMove with a drag
  under way and Release act. E2-idle `N1.json`: 690 calls in 60 s, 59.7 ms (86.5 us each);
  `smoke5.json`: 69 calls, 4.4 ms in a ~3 s window. The type-first test returns False exactly where
  today returns False; keep the `obj is mw` branch first for the three window types.

### S15-12 Letters are merged pair by pair, each pair recomputing both boxes (CPU; per text recompute)

- When: every `Plan.faces()` (`text.py:376-410`): every text recompute (`TextFeature.execute`,
  `text.py:982-1001`) and Extrude / Emboss of a text.
- Evidence: `_merge_overlaps` (`text.py:444-471`) tests each face against every face of every
  group with `_overlap` (`text.py:434-441`), which computes `a.BoundBox` and `b.BoundBox`
  (a fresh bounding box from OpenCASCADE each time) for every pair.
- Cost (measured, `text_bench.out`, "Fission 180 makes parts", 22 letter faces): 231 pairs,
  462 boxes, 11.3-11.6 ms of the 129-138 ms `Plan.faces()`; O(n^2): a 100-letter text has ~5,000
  pairs (guess: ~0.25 s).
- Fix (same faces): each face's box read once (a dict by `id(face)` inside `_merge_overlaps`),
  the same comparisons with `TOL`.
- Saving (measured prototype, same faces): 0.65-1.02 ms; ~10 ms per short text recompute, more
  for long ones.
- Risk: none.
- Test: the text golden models, `sketch_text_wrap.py`, `sketch_text_cut.py`.
- **Verification (2026-12-14): CONFIRMED.** `_overlap` (`text.py:434-441`) reads both
  `BoundBox`es per pair; `_merge_overlaps` (444-471) calls it for every face against every grouped
  face. `text_bench.out`: 231 calls (22 x 21 / 2) for 22 faces, 11.3-11.6 ms -> 0.65-1.02 ms, same
  result. Keying by `id(face)` is safe: the input list keeps every face alive for the whole loop.
  Small (~8 % of `Plan.faces`) but behaviour-neutral.

## Checked and not reported

- Document observers that run on every property change (`undo_fast._Watch`,
  `text_ui._AppObserver`, `timeline_ops.MarkerInserts`, `thread_ui._AppWatch`): a full
  recompute of an 80-step body sends 244 changes; `undo_fast` costs 6.4 us per change (1.6 ms per
  3.2 s recompute), `text.is_text` 1.4 us, `MarkerInserts` 0.1 us (`observer_bench.out`).
- Undo helpers: `undo_links.relink` 0.5-0.8 ms, `undo_fast.stale_dependents` 0.9 ms,
  `undo_fast.touched` 0.1 ms on 120 objects (`timeline_bench.out`): per undo, small.
- `timeline_ops.settle` 7.8-10.0 ms on an unchanged 111-step design (`remember_references`
  2.6 ms): small next to the recompute it follows. `_label` for undo titles (16 ms each, up to
  3 per suppress / delete): small next to their recomputes.
- Timeline drag: `core.plan_move` 75 us per mouse move on 110 steps (`timeline_bench2.out`);
  the poll with nothing changed 0.02 ms (`gui_probe.json`).
- Thread dialog: `_first_cylinder` 0.16-0.39 ms per arrow move (`timeline_bench2.out`);
  `thread_tables` linear scans of ~300 designations per field change.
- Per-event filters on the 3D view from this chunk: `touch_ui` 10-16 us, `touchpad_ui` 6-9 us,
  `taskui.TypeOverView` 9-10 us per event (E2-idle `smoke3/5.json`); `tips_ui.Hover` 3.5 us per
  event (`N1.json`); its 40 ms tick runs only while the pointer rests on a command.
- `update_ui`: its 50 ms timer runs only during a check or a download; the download reads in
  64 KB blocks on a worker thread. `upgrade.after_open`: once per file saved by an old version.
- `titlebar_win`: Windows only (a native filter per window message); not on the Quest.
- `theme`: the `setStyleSheet` hook's regex runs per Python `setStyleSheet` call;
  `OwnBackground.paintEvent` runs one regex on the panel's style sheet per paint; small, not
  measured. `_restyle_widgets` walks every widget, only on a look switch.
- `text.explode` reads `sketch.Geometry` twice per joined curve (`text.py:1395-1397`): a rare
  command. `text_core.wrapped_rows` is O(n^2) per line: short texts.
- `techdraw_threads`, `transactions`, `undo_leftover`, `unfold_panel`, `unfold_ui`,
  `titlebar_core`, `touch_core`, `touchpad_core`, `thread_core`, `tips/*.py` (pure data: no call
  at import, checked with `ast`), `update_core`: nothing that runs often enough to matter.

## Noted, not measured (for wave 2 to check before acting)

- `TextLayer._refresh_now` (`text_ui.py:371-397`) calls `areas.refresh(session.shading.shaded)`
  60 ms after every change of the open sketch, also in a sketch with no text: it rebuilds every
  area's `Region` (pure Python over all shading triangles) and resets two Coin layers. If the
  shading's own redraw already called `areas.refresh` for the same change, this is a duplicate;
  skipping it when the layer had and has no text would save that work, but it also stops
  clearing the area hover at that moment. Verify both before changing.
- Thread and sheet-metal flat dialogs' selection gates (`hole_common.py:208-232` calls
  `allow` for what lights up under the mouse; `thread_ui.py:308-321`, `unfold_panel.py:152-167`)
  read the part's `Shape` (and `Shape.Solids`) per preselection while open: per hover event,
  not measured.

## Notes for other workstreams

- E2-idle (E2-01): in `gui_probe2.json` the main thread used 969 ms of CPU per second with the
  Extrude dialog open (31 before opening), and still 865 after the probe closed the dialog with
  `Gui.Control.closeDialog()` plus `reject()`. That may be the probe's way of closing (not
  Fission's OK / Cancel); worth checking that the redraw loop ends when the dialog does.
- W5 (VR-only): the timeline hover (S15-01) and the swatch paints (S15-10) are reached from the
  VR panels (`vr_panels.py` Enter events and grabs); the title bar (S15-11) is not needed there.

## Files read (43)

`taskui.py`, `techdraw_threads.py`, `text.py`, `text_core.py`, `text_ui.py`, `theme.py`,
`thread.py`, `thread_core.py`, `thread_tables.py`, `thread_ui.py`, `timeline_core.py`,
`timeline_hover.py`, `timeline_ops.py`, `timeline_ui.py`, `tips/__init__.py`,
`tips/animation.py`, `tips/drawing.py`, `tips/manufacture.py`, `tips/mesh.py`,
`tips/plastic.py`, `tips/sheet_metal.py`, `tips/simulation.py`, `tips/sketch.py`,
`tips/solid.py`, `tips/surface.py`, `tips/utilities.py`, `tips_ui.py`, `titlebar_core.py`,
`titlebar_ui.py`, `titlebar_win.py`, `touch_core.py`, `touch_ui.py`, `touchpad_core.py`,
`touchpad_ui.py`, `transactions.py`, `undo_fast.py`, `undo_leftover.py`, `undo_links.py`,
`unfold_panel.py`, `unfold_ui.py`, `update_core.py`, `update_ui.py`, `upgrade.py`.

Also opened for context (outside the chunk): `doc_epoch.py`, `handle_look.py` (lines 28-280),
`component_colors_ui.py` (lines 45-395), `components.py` (78-135), `hole.py` (133-191, 888-987,
1505-1545, 1741-1782), `preview.py` (88-112, 734-748), `sketch_areas.py` (98-175),
`sketch_areas_core.py` (32-72), `vr_panels.py` (575-610, 735-763), `ribbon_ui.py` (795-830),
`src/Mod/Sketcher/App/SketchObject.pyi`, `SketchObjectPyImp.cpp` (2508-2516).

## Verification (2026-12-14)

Adversarial check of every finding against the code at the cited lines, its callers and triggers,
and the raw outputs in `.fission180-cache/quest-native/sweep/s15/`. One new measurement, headless
in the sandbox (FreeCAD 1.1.4 AppImage `freecadcmd`, 4 shared x86_64 cores):
`.fission180-cache/quest-native/sweep/v15/leak_check.py` (20,000 calls each, tracemalloc).
No source file changed.

**Coverage**: the 43 files in "Files read" are exactly chunk 15's 43 files in `chunks.json`
(set difference empty).

| id | verdict | fix as written keeps behaviour? | note |
|-|-|-|-|
| S15-01 | confirmed | yes | 83,631 calls is right (`hover_bench2.out`'s 27,877 is a /3 print slip) |
| S15-02 | confirmed | **no, two corrections** | re-read the distance after `on_drag` / `on_release` (they call `set_distance`); a "nothing changed" skip must still stamp `_polled_at` (`live_handles`); plus a RAM leak the report missed: ~45 KB/s per idle arrow (measured per call) |
| S15-03 | confirmed | **no, as worded** | key on kept `Shape` objects, not bare `hashCode()` integers (a freed TShape's address can come back within one 80 ms window); new views must get the kept node |
| S15-04 | confirmed | yes | |
| S15-05 | confirmed | yes (keep the import's `try`) | saving not prototyped: 20-40 % more likely than 30-50 % |
| S15-06 | confirmed | yes | |
| S15-07 | confirmed | yes | once per dialog, small |
| S15-08 | confirmed (RAM) | **no** | a 4-font LRU thrashes when 5+ fonts are in use (the text layer re-plans every text per refresh): pin fonts used by open documents' texts |
| S15-09 | confirmed | yes | |
| S15-10 | confirmed | yes | only with the swatch on (off by default) |
| S15-11 | confirmed | yes | |
| S15-12 | confirmed | yes | small |

Probe artefacts noticed (not cited by the report, so no finding changes): `gui_probe.json`'s
`arrow_polls_in_5s_idle: 0` comes from patching `type(h)._poll` after the timer had already
connected the bound method (`taskui.py:1384`); the 30 ms interval is shown by `gui_probe2.json`
`live_handles` and the A/B (969 vs 937 ms/s, one 10 s window each: 32 ms/s vs the computed 49).
