# Efficiency sweep, chunk 5 (`drawing_pdf_export.py` ... `fillet_sets.py`: 39 files, 28,821 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/`, `Fission180Tests/` or
`.fission180-cache/`.

## For Luca, in plain words

This chunk is Extrude, Fillet / Chamfer (the selection-set kind), Emboss, the DRAWING workspace,
Export / 3D Print / Save As Mesh, file exchange and the export reports. None of it runs every
frame when nothing is open. But it is where you spend your time when modelling, and in VR every
second the window is busy is a second the headset shows a frozen picture. The worst cases:

1. **Dragging an Extrude arrow over a part searches every face of the part on every step of the
   drag**, to see whether the mouse is over a face it could snap to. On a plate with 1,000 holes
   that is 0.1 to 0.2 s per step here (so the drag moves in jerks), 15 to 30 ms on a plate with
   144 holes. The part does not change during the drag, so the answer can be kept (S05-01).
2. **Fillets with several selection sets (and Variable, Chord, Rule, Full Round) check the finished
   solid for validity twice**, the second time on the very same solid, and check the "refined"
   solid again on every rebuild even when nothing changed. One check takes 0.23 s on a 154-face
   part and 9.9 s on a 1,010-face plate with 1,000 holes in one face. Same answers with one check
   (S05-02).
3. **Export, 3D Print and Save As Mesh turn every ticked body into triangles when the dialog
   opens, again on every tick or setting change (all bodies, not just the one ticked), and once
   more when you press Export.** 0.76 s per pass on the 144-hole plate, 11 s on the 1,000-hole
   plate, 21 s at High. Keeping the triangles the dialog already made gives the same file (S05-03).
4. **Extrude's "Bodies to Cut" list re-draws every listed body from scratch on every change while
   that row is active** (twice per click): 3.7 s per 150-face body here (S05-04).
5. Fillet repeats whole-part lists once per picked edge: 1 s wasted for 20 edges on the 1,000-hole
   plate (S05-05). A thin or tapered "Join through All" extrude meshes the whole body very finely
   on every rebuild: 2.2 s on the 144-hole plate (S05-06). Opening a mesh file counts its open
   edges in plain Python: 1.1 s and 56 MB at 180,000 triangles, roughly 13 s and 600 MB at the
   2-million cap (S05-07).
6. Smaller: the fillet caches keep old solids after the design is closed (12 MB measured, S05-08);
   drawing clicks measure the distance to every edge (0.1 to 0.3 s per click, S05-09); drawing
   tools walk every item of the sheet on every mouse move (S05-10); every rebuild of a design with
   a drawing starts its own set of 9+ timers and 3 refresh passes (S05-11); the Extrude taper disc
   wakes up 33 times a second (S05-12); the live fillet picture re-maps the whole part per edge end
   (S05-13); editing a rolled-forward step polls 7 times a second (S05-14).

Every fix computes the same answer with less work (a value kept instead of computed again, a list
built once instead of per item, a cheap test that skips work whose result is known); each names
the tests that prove nothing changed.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents, Mesa llvmpipe, no GPU. FreeCAD 1.1.4 AppImage
(`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd -c "exec(open(script).read())"`) with
Fission 180's package on `sys.path`; PySide6 offscreen for the Qt measurement. Scripts and every
printed number: `.fission180-cache/quest-native/sweep/s05/` (`bench1.py` ... `bench15.py`,
`imp.py`, `imp2.py`, all outputs in `results.txt`). Times are min / median / max of 3 to 20 runs.
Memory: VmRSS after `gc.collect()` + `malloc_trim(0)`, or `tracemalloc` peaks where said.

Two test parts (built in the scripts): **part A** = 200 x 200 x 10 plate with 144 holes of 6 mm
(150 faces, 444 edges; 154 faces with four corner rounds), **part B** = 400 x 400 x 5 plate with
1,000 holes of 4 mm (1,006 faces, 3,012 edges). Part B is a stress part (1,000 inner wires in one
face makes OpenCASCADE's validity check and meshing especially slow); part A is an ordinary
perforated plate. Two runs on part B were not repeated because the shared sandbox ran short of
memory (noted where it applies). **Quest numbers are guesses**: CPython and OpenCASCADE on the XR2
Gen 2 are expected 2 to 3 times slower per core than this sandbox; nothing here ran on a headset.
GUI-only costs (Coin picks, TechDraw scene item counts, Qt timer work) were not measured: those
findings give counts (calls, wake-ups) and say so.

## Findings, ranked by expected saving on the Quest

| id | what | cost | when | saving (sandbox) |
|-|-|-|-|-|
| S05-01 | Extrude drag: every step searches every face of the part (and deep-copies it) | freeze | per drag step | 100-200 ms per step (B), 15-30 ms (A) |
| S05-02 | Fillet sets: same solid validated twice; Refine re-checked on cache hits | freeze | per fillet preview / recompute | 0.23 s (154 faces) to 9.9 s (1,010 faces) per compute; 0.26 s per cached execute |
| S05-03 | Export / Print / Save As Mesh mesh all bodies on open, on each change, and again on Export | freeze | per dialog change + per export | 0.76 s (A) to 11.4 s (B) per body per pass |
| S05-04 | Extrude "Bodies to Cut" highlight re-meshes every listed body twice per change | freeze, gpu | per change while the row is active | ~3.7 s per 150-face body per re-mesh |
| S05-05 | Fillet sets: `shape.Edges` per claimed edge; OCC ancestor map per item | freeze | per fillet compute | ~1 s for 20 edges (B); 55 ms for 8 (A) |
| S05-06 | Join-through-All own extrude meshes the whole body at 0.05 mm per rebuild | freeze | per recompute of such a step | 2.2 s per rebuild (A) |
| S05-07 | Mesh import report: Python lists of every facet to count open edges | ram, freeze | per mesh import | 1.1 s, 56 MB at 179k facets; ~13 s, ~600 MB at 2M (extrapolated) |
| S05-08 | Fillet caches keep old solids after the design is closed | ram | after fillet work, until next fillets | 11.8 MB (A, 10 sizes) |
| S05-09 | Drawing pick: distToShape to every edge of the view, edges listed twice | freeze | per click (Dimension, Center Mark, Centerline, Balloon) | ~90 ms (300-edge view), ~310 ms (1,164 edges) |
| S05-10 | Drawing tools walk every scene item on every mouse move | cpu | per mouse move | 0.45-2.6 ms per move (2k-10k items) |
| S05-11 | Drawing refresh: 3 passes + 2 depth chains + polls per recompute, never coalesced | battery, cpu | per recompute of a design with a drawing | ~9 wake-ups and 3 passes per recompute -> once per burst |
| S05-12 | Extrude taper disc polls 33 times a second while the dialog is open | battery | idle (dialog open) | 33 wake-ups/s |
| S05-13 | Live fillet picture: `ancestorsOfType(vertex)` per edge end | cpu | per pick / option change | ~136 ms for 20 edges (B) |
| S05-14 | Editing a rolled-forward step polls every 150 ms | battery | idle (while editing) | 6.7 wake-ups/s |

### S05-01 Extrude arrow drag: every drag step searches every face of the part, and deep-copies it (freeze; per drag step)

- When: every drag step of an Extrude distance arrow (taskui's `ArrowDragger._poll` runs every 30 ms
  and on every mouse move while held, `taskui.py:1295`, `:1383-1386`, and calls `on_drag` on each
  new value, `:1479-1483`), whenever the mouse is over the part or the preview, which is where the
  arrow head sits.
- Evidence: `extrude_ui.py:2068-2084` `_dragged` -> `_drag_snap` (`:1820-1847`, held: `_snap_now`
  at `:1847`) -> `_snap_under` (`:1874-1910`): `extrude_to_face.hits_at` (`extrude_to_face.py:92-114`),
  then `_end_target(obj, short, point)` (`extrude_ui.py:1683-1716`) -> `_base_face` (`:1586-1601`):
  for a face of the body the extrude is in (`later`) or of the extrude itself (`ours`) it calls
  `profile_pick.face_name_in(base, face)` (`profile_pick.py:848-859`), which builds
  `base.Shape.Faces` and runs `same_face` (`:837-845`: two `Surface` objects, `Area`,
  `CenterOfMass`) on every face until one matches; the preview's own new face matches none, so all
  faces are tried and then `extrude_to_face.base_face_at` (`extrude_to_face.py:117-137`) deep-copies
  the whole base solid (`extrude._to_global` = `shape.copy()` + Placement, `extrude.py:379-385`) and
  reads every face's `BoundBox`. Over a corner of the preview `_base_has_vertex`
  (`extrude_ui.py:1737-1744`) does the same copy plus every `Vertexes`. Nothing is kept between
  steps, although the base solid does not change during a drag (the exact preview waits for the
  mouse to rest: `schedule(settle=True)`, `:2240`).
- Cost (bench1, bench2): `face_name_in` with a face not in the part: 14.7 ms (A) / 103 ms (B);
  `base_face_at` miss: 14.1 / 105 ms; `_base_has_vertex` miss: 14.2 / 105 ms; the same lookup from a
  memo: 0.014 ms. So 100-200 ms of every drag step on part B (5-10 steps a second at best), 15-30 ms
  on part A. Quest: about 0.3-0.6 s per step on B (guess).
- Fix (same answers): a memo on the panel, dropped in `cleanup()`: `_base_face` results keyed by
  `(obj.Name, short, obj.Shape.hashCode(), base.Name, base.Shape.hashCode())`; for `base_face_at` and
  `_base_has_vertex`, the global base shape with its per-face boxes and its vertex points built once
  per `(base.Name, base.Shape.hashCode())`. Optional on top: build that global shape with
  `Part.Shape(base.Shape)` + `Placement` instead of `copy()` (0.02 ms instead of 41.8 ms on B): the
  copy changes nothing either, `_to_global` only sets the copy's location.
- Saving: 100-200 ms per drag step on a 1,000-face part, 15-30 ms on a 150-face part.
- Behaviour risk: low. The key holds both shapes' hash codes: a rebuilt preview or base is a new key.
- Test: GUI `extrudeface_drag.py`, `extrudeface_basic.py`, `extrudeface_objects.py`,
  `extrudeface_sides.py`, `extrude_feel.py`, `extrude_feel_box.py`, `extrude_feel_cut.py`,
  `book_extrude_picking.py`; unit `test_extrude_to_face_core.py`; timing with
  `.fission180-cache/quest-native/sweep/s05/bench2.py`.

### S05-02 Fillet sets: the finished solid is validated twice, and Refine re-validates on every execute (freeze; per fillet preview and recompute)

- When: every `fillet_sets.compute` not answered from its cache: the Fillet / Chamfer dialog's trial
  for each new size when the step is Fission 180's own (several selection sets, Variable, Chord
  Length, Rule, Full Round, or a size only another route builds: `fillet_ui.py:2090-2104`,
  `:2120-2130`), every trial of the "largest size that fits" search (`fillet_ui.py:1630-1647`), every
  recompute of such a step after an earlier step changed (`FilletSetsFeature.execute`,
  `fillet_sets.py:1136-1166`). Refine (on by default, `fillet_sets.py:1129-1130`) on every execute,
  also when `compute` answered from its cache (the dialog's trial, then the step's own execute, then
  OK's recompute all ask for the same blend).
- Evidence: `kernel()` returns only a result `fillet_robust.sound()` accepted
  (`fillet_sets.py:159-161` -> `fillet_robust.py:130-141`, `result.isValid()` at `:139`; the retry
  routes check `sound()` too, `:457`, `:504`, `:648`, `:681`, `:787`); `_compute` then runs
  `result.isValid()` again on the very same object (`fillet_sets.py:920`). The profile of one compute
  (bench6, part A, 8 picks): 2 calls to `isValid` = 442 ms of 944 ms. `_build` with Refine runs
  `result.removeSplitter()` + `refined.isValid()` (`fillet_sets.py:1159-1165`) on every execute,
  including cache hits (`compute`, `:848-862`).
- Cost: `isValid` of a filleted result: 233 ms (154 faces) and 9.9 s (1,010 faces) (bench7);
  `removeSplitter` + `isValid`: 264 ms (154 faces) (bench14). A cache check (`hashCode` + `isSame`)
  costs 0.009 ms.
- Fix (same verdicts): (a) `sound()` keeps the last few results it found valid (by identity, holding
  the objects); `_compute` skips `isValid()` for such a result (a `_local` Tangent-Chain-off result
  or a Full Round result is a new object: still checked). (b) Keep the refined solid next to each
  `_RESULTS` entry (or a small list keyed by the compute result's identity): an execute whose
  `compute` came from the cache reuses it instead of running `removeSplitter` + `isValid` again.
- Saving: one validity check per new size (233 ms to 9.9 s here) and one refine + check per cached
  execute (264 ms on part A); 2 to 3 times that on the Quest (guess).
- Behaviour risk: low (`isValid` and `removeSplitter` are pure functions of the shape; same objects).
- Test: GUI `fillet2_sets.py`, `fillet2_variable.py`, `fillet2_chord.py`, `fillet2_rule.py`,
  `fillet2_full_round.py`, `fillet2_chain.py`, `fillet2_edit_later.py`, `limits_fillet.py`,
  `book_modify_fillet_limit_note.py`; golden `fillet2_two_sets.json`, `fillet2_tangent_chain_off.json`,
  `live_fillet2_chord_90_120.json`; unit `test_fillet_robust.py`; timing with bench6.

### S05-03 Export, 3D Print and Save As Mesh mesh every ticked body on open, on every change, and again on Export (freeze; per dialog change and per export)

- When: the triangle count runs 150 ms after the dialog opens (`export_ui.py:422` Export with a mesh
  type, `:718` 3D Print, `:977` Save As Mesh), after every tick in the bodies list (`:127` ->
  `:286`, `:665`), every refinement, format or component change (`:292`, `:328`, `:693`, `:698`); then
  Export / Print / Save meshes the bodies again (`export.py:411` in `export_mesh_files`, `:526` for
  USDZ).
- Evidence: `_count` (`export_ui.py:238-257`) -> `export.body_triangles` (`export.py:259-260`) ->
  `body_mesh` -> `mesh_of` (`:264-279`, `MeshPart.meshFromShape`) of `bodies.global_shape(body)` (a
  deep copy, `:244-246`) for every chosen body, every time; nothing is kept.
- Cost (bench8): `mesh_of` at Medium (the default): 760 ms (A, 28,236 facets), 11.4 s (B, 196,012
  facets); High: 1.5 s (A), 21.2 s (B). With k ticked bodies each tick re-meshes all k; Export meshes
  them once more.
- Fix (same files): a memo for the dialog's life: `(body.Name, bodies.global_shape(body, copy=False)
  .hashCode(), surface, normal) -> Mesh` (the hash code includes the placement); `_count` sums
  facets from it and meshes only bodies it has not seen; Export / Print / Save pass it to
  `export_mesh_files` / `_export_usdz` (an optional `meshes=` argument) so they mesh nothing again.
  Mesh bodies (`is_mesh_body`) stay as they are. Clear it when the dialog closes.
- Saving: one full meshing pass per export (0.76 s per 150-face body, 11.4 s for part B here) and
  k-1 body meshes per tick; the Quest about 2-3 times that (guess).
- Behaviour risk: low-medium: the writers must not change a mesh in place (`export_mesh_files`
  copies before transforming, `export.py:412-414`; `_scaled` copies, `:286-294`; `write_meshes` and
  `_export_usdz` to be checked in wave 2).
- Test: GUI `export_formats.py`, `export_print.py`, `export_everything.py`, `mesh_print.py`,
  `exchange2_export.py`, `export_report.py`; golden `export_checks.py` (files compared byte for byte
  before / after).

### S05-04 Extrude's "Bodies to Cut" highlight re-meshes every listed body, twice per change (freeze, gpu; per change while the row is active)

- When: while the dialog's Bodies to Cut / Join / Intersect row is active (clicked, to leave bodies
  out): on activation (`activate`, `extrude_ui.py:1164-1168`), on every change (`_changed` ->
  `_update_visibility` -> `_update_bodies_row`, `:2211`, `:929`, `:2834-2841`), after every rebuild
  (`_show_status`, `:2541-2542`), on every body click (`_body_picked`, `:3005-3022`) and tick-box
  toggle (`:2937-2957`).
- Evidence: `_show_bodies_row` (`:2843-2890`) calls `_highlight_bodies(names)` (`:2862`), which takes
  `extrude_bodies.before_shape(body, self.target)` for each listed body (a deep copy, `copy=True`,
  `extrude_bodies.py:494-511`) and `cut_preview.BodyHighlight.show` (`cut_preview.py:164-178`), which
  clears and rebuilds `_mesh_node` for each (`:33-75`: `tessellate(0.002 x diagonal)`, a Python list
  per point and per triangle, the outline). There is no check whether the list or the solids changed.
- Cost (bench12): copy + tessellate + lists for part A: 3.7 s (73,164 triangles) per body per
  re-mesh. A click that leaves out one of three such bodies re-meshes the others twice: about 15 s
  here (count from the code; not timed in the GUI).
- Fix (same picture): keep the nodes per body, keyed by `(body.Name, its before-step's Name,
  before_shape(..., copy=False).hashCode())`; on each call remove the nodes of bodies no longer
  listed, make nodes only for new keys, and do nothing when the keys are unchanged.
- Saving: every re-mesh after the first (3.7 s per 150-face body per change here) and the matching
  GPU upload.
- Behaviour risk: low.
- Test: GUI `extrude_bodies_highlight.py`, `extrude_multibody.py`, `extrude_multibody_edit.py`,
  `extrude_separate_bodies.py`, `fix9_hidden_body_sketch_extrude.py`.

### S05-05 Fillet sets: a whole-part edge list per claimed edge, an OpenCASCADE ancestor map per item (freeze; per fillet compute)

- When: every `fillet_sets.compute` not answered from its cache (as S05-02).
- Evidence: `_round_fillet_rows` reads `work.Edges[index - 1]` once per claimed edge
  (`fillet_sets.py:574`, `:585`, `:587`; the module itself notes "FreeCAD builds this list anew at
  every `shape.Edges`", `:195`); `_relocate` (`:483-489`) and `_edge_on` (`:320-340`) build
  `shape.Edges` per call (variable rows). Before the kernel runs, `fillet_robust._first` calls
  `fillet_section.misses` per item (`fillet_robust.py:911-915`) -> `_Piece` (`fillet_section.py:89-94`)
  -> `blend.faces_of` (`blend.py:76-84`) = `shape.ancestorsOfType(edge, Part.Face)`, which re-maps the
  whole part on each call; `_mixed_open_corner` -> `_edges_at` (`fillet_robust.py:519-538`) does it
  per vertex of the inside corners. Profile (bench6, 8 items on A): 28 `ancestorsOfType` calls,
  `_round_fillet_rows` own time 62 ms.
- Cost (bench1): `shape.Edges` 7.7 ms (A) / 53 ms (B); 20 claimed edges on B: 1.07 s against 52 ms
  with one list; 60: 3.26 s against 52 ms. `ancestorsOfType(edge, Face)` 0.22 ms (A) / 1.85 ms (B) per
  call, `ancestorsOfType(vertex, Face)` 0.38 / 3.4 ms.
- Fix (same answers): `every = work.Edges` once in `_round_fillet_rows` (as `kernel_once` does at
  `:195-196`), passed to `_relocate` / `_edge_on`; an edge -> faces map built once per shape in
  `fillet_robust._table` (bucketed by `hashCode`, matched with `isSame`, faces in the shape's face
  order and each face once, as `ancestorsOfType` gives them; sweep 9's S09-03 describes the same map)
  used by `_Piece` / `misses` and `_edges_at`.
- Saving: about 50 ms per claimed edge after the first on B (1 s at 20 edges), 7.7 ms on A; 2-3
  ancestor maps per item (1.85 ms each on B).
- Behaviour risk: low (order and de-duplication of the faces must match: unit test against
  `ancestorsOfType` for every edge of parts A and B).
- Test: the S05-02 tests; unit `test_fillet_robust.py` plus the map-equivalence test.

### S05-06 A thin or tapered "Join through All" extrude meshes the whole body at 0.05 mm on every rebuild (freeze; per recompute of such a step)

- When: every recompute of Fission 180's own extrude feature whose side is a Join through All
  (UpToLast, `extrude.py:1885-1888`; the own feature is used for thin extrudes, tapers PartDesign
  cannot build, Intersect...: `own_feature_needed`, `:911-935`): each preview while its dialog is
  open, and each recompute after an earlier step changed.
- Evidence: `ExtrudeFeature.execute` passes `reach=[base.Shape]` (`extrude.py:1409-1410`);
  `extrude_prism.side` -> UpToLast -> `farthest(reach, ...)` (`extrude_prism.py:554-555`), which
  tessellates a topology copy of the whole body at 0.05 mm (`shape.copy(False).tessellate(0.05)`) and
  loops over every point in Python (`:392-408`). The base does not change between the previews of the
  step's own dialog.
- Cost (bench9): 2.2 s per call on part A (36,296 points). (Part B was not run: sandbox memory.)
- Fix (same number): keep the vertex + tessellation points per shape (key `hashCode`, checked with
  `isSame`, last two shapes); the loop then only takes the maximum (optionally with numpy).
- Saving: 2.2 s per preview after the first on part A here (more on bigger bodies).
- Behaviour risk: low.
- Test: GUI `gaps_thin_extrude.py`, `gaps_extrude_taper_to.py`, `book_extrude_taper.py`,
  `limits_extrude.py`; golden extrude models with thin / tapered joins through All.

### S05-07 Mesh import report: every facet copied into Python lists to count open edges (ram, freeze; per mesh import)

- When: every mesh file brought in (Insert Mesh / open), up to 2,000,000 facets
  (`export_report.py:32`, `:772-779`).
- Evidence: `core.open_edges(mesh.Topology[1])` (`export_report.py:777`): `Topology` builds a Python
  list of every point and every facet; `open_edges` (`export_report_core.py:793-804`) counts every
  edge in a dict.
- Cost (bench10): 179,400 facets: `Topology` 614 ms + count 526 ms, Python peak 56 MB; 44,700 facets:
  260 ms, 14 MB. The C++ checks `mesh.isSolid()` + `mesh.hasNonManifolds()` take 154 ms at 179,400.
  Linear: about 13 s and 600 MB at the 2-million cap (extrapolated, a guess): enough to get the app
  killed on an 8 GB headset.
- Fix (same counts): when `mesh.isSolid()` is True and `mesh.hasNonManifolds()` is False the
  answer is (0, 0) without the lists; otherwise as now.
- Saving: about 1 s and 56 MB per 180k-facet watertight import (the usual printable STL), ~10x at
  2M.
- Behaviour risk: medium-low: the equivalence (border edges and edges with 3+ facets by point
  index, as `open_edges` counts them) must be proven by a unit test on open, non-manifold and
  unwelded meshes before relying on it.
- Test: GUI `insert_mesh.py`, `ai_mesh_relic.py`, `ai_mesh_repair.py`; unit
  `test_export_report_core.py`, `test_export_report_counts.py` plus the equivalence test.

### S05-08 The fillet caches keep old solids alive after the design is closed (ram; after fillet work)

- When: after any Fission 180 fillet / chamfer work; kept until later fillets push them out, also
  after the design is closed.
- Evidence: `fillet_sets._RESULTS` keeps 4 (input, result) pairs (`fillet_sets.py:827-831`,
  `:860-861`); `fillet_robust._STATE` (`fillet_robust.py:65-86`) keeps memo 6 (input, result)
  (`:861-866`), refined 3 (`:460-488`), tables 4 (every edge wrapper of 4 shapes, `:156-179`), clean 6
  (`:740-772`), twins 3. Module globals; nothing drops them when a design closes.
- Cost (bench5, part A, 10 sizes in a row, the results dropped by the caller and meshed as the
  view does): clearing these lists gave back 11.8 MB of RSS. Proportionally more for bigger parts
  (guess: ~80 MB for a 1,000-face part).
- Fix: an App document observer (`slotDeletedDocument`) that empties `_RESULTS` and the
  `_STATE` lists (`memo`, `tables`, `refined`, `clean`, `twins`, `suspects`, `fails`). Entries for a
  closed design can never be hit again (new shapes are never `isSame` old ones).
- Saving: 11.8 MB on part A after closing the design, more on bigger parts.
- Behaviour risk: low (a second open design loses its entries: at most one recompute more).
- Test: the S05-02 tests; unit `test_fillet_robust.py`; a headless check that the lists are empty
  after `App.closeDocument`.

### S05-09 Drawing clicks measure the distance to every edge of the view, and list the edges twice (freeze; per click)

- When: every click on the sheet in Dimension (`drawing_ui.py:2557`), Center Mark (`:2456`),
  Centerline (`:2498`) and Balloon (`:2911`).
- Evidence: `pick_at` (`drawing_ui.py:926-972`) lists the view's edges one C++ call at a time
  (`_edges_of`, `:895-908`) and runs `edge.distToShape(probe)` on every edge (`:953`), then
  `_signature` twice per near edge (`:960-961`); `_seam_only` (`:975-990`) lists every edge again
  and runs `distToShape` on each; `_visible_signatures` (`:1029-1036`).
- Cost (bench13, part A drawn with automatic views): Top view, 296 edges: listing 4.2 ms,
  `distToShape` on all 97.5 ms; isometric view, 1,164 edges: 42 ms + 313 ms.
- Fix (same picks): skip `distToShape` for an edge whose `BoundBox` enlarged by the tolerance does
  not contain the probe (the distance to the box is never more than to the edge, so such an edge is
  out of reach anyway); list the edges once per click and pass them to `_seam_only`; compute
  `_signature` once.
- Saving: about 90 ms per click on a 300-edge view, 300 ms on a 1,164-edge view (sandbox).
- Behaviour risk: low.
- Test: GUI `drawing_dimensions.py`, `drawing_annotations.py`, `book_drawings_balloons.py`,
  `book_drawings_tools.py`, `drawing2_ordinate.py`; unit `test_drawing_core.py`,
  `test_drawing_dims_core.py`.

### S05-10 Drawing tools walk every item of the sheet on every mouse move (cpu; per mouse move)

- When: every mouse move while Section (cut line), Detail (circle), Break, Text (box), Table,
  Balloon and Move draw their orange preview.
- Evidence: `DrawingPanel.clear_overlay` (`drawing_ui.py:1223-1233`) asks for `scene.items()` and
  `item.data()` of every item of the sheet; called on every move by `SectionPanel._draw_line`
  (`:1957-1958`, from `on_move` `:1993`), `DetailPanel.on_move` (`:2319`), `BreakPanel.on_move`
  (`:2418`), `TextPanel.on_move` (`:2773`), `TablePanel.on_move` (`:2872`), `BalloonPanel.on_move`
  (`:2936`) and Move's `_apply` (`drawing_tools_ui.py:142-150`, from `on_move` `:137-140`). The panel
  already keeps its own items in `self.overlay` (`:1174-1178`).
- Cost (bench4, PySide6, plain line items): 0.45 ms (2,000 items), 1.2 ms (5,000), 2.6 ms (10,000)
  per move; the tracked list: 0.0001 ms. TechDraw's item count per sheet not measured (every edge,
  vertex, face, label and the template are items).
- Fix (same overlay): remove the items in `self.overlay` on each move; keep the whole-scene sweep for
  the first `clear_overlay` of a panel (left-overs of an earlier panel go then, as now) and in
  `cleanup()`.
- Saving: 0.5-2.6 ms per mouse move here (1.5-8 ms on the Quest, guess).
- Behaviour risk: low (the items are created through the panel's one scene wrapper, `:1163-1172`).
- Test: GUI `drawing_section.py`, `drawing2_sections.py`, `drawing_detail.py`,
  `book_drawings_tools.py`, `book_drawings_partslist.py`, `drawing_annotations.py`.

### S05-11 Every recompute of a design with a drawing starts 3 refresh passes, 2 depth chains and a poll, never coalesced (battery, cpu; per recompute)

- When: after every recompute of a design that has a drawing (any change in the design or the
  drawing; drawing dialogs recompute on each change, `DrawingPanel._recompute`,
  `drawing_ui.py:1264-1283`), and after each drawing dialog's OK (`:1291-1295`).
- Evidence: `_Observer.slotRecomputedDocument` (`:362-367`) -> `refresh_drawings` at +30 ms
  (`:425-451`): a pass over every page; `_refresh_when_drawn` (`:495-506`) polls every 100 ms while
  `hlr_busy()` (any thread of Qt's global pool, `:454-460`; up to 1,200 tries) and then runs a second
  pass plus a `_watch_depth` chain at 3, 6 and 12 s (`:509-529`); a third pass at +1,500 ms
  (`LATE_REFRESH_MS`, `:422`, `:434`) starts a second depth chain. N recomputes in a row start N of
  all of these.
- Cost: per recompute at least 9 timer wake-ups, 3 refresh passes, 6 depth passes, plus 10 polls a
  second while TechDraw draws. A pass on a bare 4-view drawing: 0.5 ms (bench3); with annotations
  `drawing.refresh` (`drawing.py:2476-2545`) also follows centre marks, dimensions, balloons, parts
  list and `drawing_annot.follow` (not measured).
- Fix (same final drawing): a per-document generation number: a newer recompute supersedes pending
  passes of older ones; one `_watch_depth` chain and one `_refresh_when_drawn` poller per document,
  restarted rather than added. The last pass still comes at the same delays after the last recompute.
- Saving: 3N-3 passes and about 9(N-1) wake-ups for N recomputes in a row (a 2 s drag of a view at
  ~10 recomputes a second: ~60 passes become 3).
- Behaviour risk: low-medium (timing-sensitive scenarios).
- Test: GUI `drawing2_update.py`, `drawing_update.py`, `drawing2_sections.py`, `drawing2_breakout.py`,
  `book_drawings_views.py`, `drawing_reopen.py`; `check_waits.py`.

### S05-12 The Extrude taper disc polls 33 times a second while the dialog is open (battery; idle with the dialog open)

- When: the whole time the Extrude dialog shows its taper disc, which it does whenever Extent is
  Distance and a profile is picked (`_make_taper_handle`, `extrude_ui.py:3332-3360`), i.e. in almost
  every Extrude; taskui's arrow timers run beside it (`taskui.py:1295`, `:1383`).
- Evidence: `AngleDragger.POLL_MS = 30` (`extrude_ui.py:159`), timer `:229-234`; each tick
  (`_poll`, `:355-379`) runs `_look` (`:381-396`: `handle_look.hovered` with the cursor and two
  viewport projections, four `PixelScale.update`, two of which compute `mm_per_px`, `_shape_arc`
  with another `mm_per_px`) and `follow_box`, also when nothing moved.
- Cost: 33 wake-ups a second (count); CPU per tick not measured (the same pattern as sweep 10's
  S10-07, guessed there at 0.1-0.3 ms).
- Fix: as S10-07: skip `_look` / `follow_box` when not dragging and a cheap key (camera position,
  orientation, height, viewport size, mouse position, value) is unchanged; take the hover from the
  mouse-move poll that already exists (`taskui.poll_on_move`, `:234`).
- Saving: most of 33 polls a second (the wake-ups matter more than the milliseconds on a battery).
- Behaviour risk: low-medium (zoom / orbit with the disc shown; the value box text must follow the
  field).
- Test: GUI `book_extrude_taper.py`, `gaps_extrude_taper_to.py`, `extrude_feel.py`,
  `extrude_feel_keys.py`, `limits_extrude.py`; `check_waits.py`.

### S05-13 Live fillet picture: the whole part is re-mapped for each end of each picked edge (cpu; per pick or option change)

- When: each new live picture (a pick or an option changes; not per drag step),
  `fillet_live.py:224-241`.
- Evidence: `_Edge._end_faces` (`fillet_live.py:182-210`) calls
  `info.shape.ancestorsOfType(vertex, Part.Face)` (`:194`) for both ends of every picked edge;
  `ShapeInfo` already keeps an edge -> faces map built once (`blend.py:237-248`) but no vertex one.
- Cost (bench1): 0.38 ms (A) / 3.4 ms (B) per call, two per edge: ~136 ms per picture for 20 edges
  on B.
- Fix (same faces): a vertex -> faces map built once per `ShapeInfo` (bucketed by `hashCode` +
  `isSame`, face order, each face once), used here.
- Saving: ~136 ms per new picture for 20 edges on B (about 15 ms on A).
- Behaviour risk: low.
- Test: GUI `fillet_live.py`, `fillet_qa*.py`; unit `test_fillet_live_core.py`; golden
  `live_fillet2_chord_90_120.json`.

### S05-14 Editing a rolled-forward step polls every 150 ms until the edit ends (battery; while editing)

- When: editing a step after the history marker (a sketch, FreeCAD's own editor): the marker is
  rolled forward and `back_later` puts it back afterwards (`taskui.py:168-180`).
- Evidence: `edit_rollback.back_later` (`edit_rollback.py:145-183`): a repeating 150 ms `QTimer` runs
  `check` -> `timeline_ui._command_open()` (`timeline_ui.py:104-114`) for as long as the editor is
  open (a sketch session can last minutes).
- Cost: 6.7 wake-ups a second during the edit (count); each tick is cheap.
- Fix (same moment): run `check` (deferred, once) when the edit ends: a Gui document observer's
  `slotResetEdit` and taskui's dialog close; keep a slow fallback timer (1 s) for editors that end
  another way.
- Saving: ~6 wake-ups a second while editing.
- Behaviour risk: low-medium.
- Test: GUI `gaps_edit_rollback.py`, `book_modify_edit_feature.py`, `fillet2_edit_later.py`.

## Looked at, nothing worth changing (or covered elsewhere)

- `drawing_ui._Observer.slotChangedObject` (`drawing_ui.py:383-399`): two string tests for almost
  every property change; `slotRecomputedDocument`'s `drawing.drawings(doc)` costs 0.011 ms (bench3).
- Drawing commands' `IsActive` -> `active_page()` (`drawing_ui.py:61-92`, `:3246-3247`): the
  `QMdiArea` is the main window's central widget (found at the first level); FreeCAD updates actions
  on events.
- `PageInput` event filter (`drawing_ui.py:624-679`): only on the active drawing tab; per move one
  `alive` and one coordinate mapping.
- Extrude per drag step bookkeeping (`_update_visibility`, `_collect`, `_update_bodies_row`, live
  picture keys, `extrude_ui.py:866-960`, `:2278-2329`): widget reads and dict work;
  `bodies.list_names` runs `list_bodies` once per body (1.4 ms per call at 100 bodies, bench11,
  twice per step): small; can build the label map once when S05-04 is done.
- Bodies in the way (`extrude_ui.py:2678-2713`), automatic Cut (`:2653-2672`) and
  `extrude_bodies.py:584-606`: cached by signature and budgeted already.
- `fillet_live.Overlay.show` per drag step: `tolist` + `setValues` 2.3 ms for 17,000 points; numpy
  float32 is not faster in pivy (bench15). `fillet_live_core`, `fillet_core`, `emboss_core`,
  `extrude_to_face_core`, `extrude_bodies_core`, `extrude_pick_core`, `exchange_core`,
  `export_report_core` (apart from S05-07): pure maths and text.
- Emboss (`emboss_ui.py:410-443` face lookup per click, `emboss.py:153-178` tangent chain per face
  click): per click, small; handles rebuilt per rebuild (`emboss_ui.py:533-545`).
- `export_report_ui` notice: keeps a Python event filter on the main window after the first report
  (`export_report_ui.py:209-212`, `:262-270`); it reacts to Resize only and events to the main window
  object itself are rare.
- `export_usd` (string formatting per point at export), `drawing_pdf_*` (per PDF export),
  `exchange*`, `duplicate_joints*`, `drawing_sheets*`, `drawing_tools*` (apart from S05-10),
  `extrude_pieces`, `extrude_finish`: per operation, bounded.
- Start-up: every `*_ui.py` module is imported when the workbench starts (`commands.py:666-700`);
  in console FreeCAD `extrude_ui` took 1.35 s / 23 MB with 37 Fission modules, mostly shared
  dependencies, and `duplicate_joints_ui` adds 133 ms after it (JointObject, UtilsAssembly, pivy via
  `joints_ui`, itself a `*_ui` module imported anyway) (`imp.py`, `imp2.py`). This chunk adds no
  import-time work of its own beyond module-level regexes and constants; the lazy-loading question
  belongs to `commands.py` (sweep 2, S02-15).

## Patterns for wave 2 (seen across this chunk)

- `shape.Edges` / `shape.Faces` / `shape.Vertexes` inside a loop: 53 ms per list on a 3,000-edge
  part; take the list once.
- `ancestorsOfType` per element: an OpenCASCADE map of the whole part per call; build one map per
  shape (S09-03, S05-05, S05-13).
- `shape.copy()` to change only the placement: 42 ms on part B against 0.02 ms for `Part.Shape(s)` +
  `Placement` (the copy does not move the geometry either).
- The same expensive answer asked for again with the same inputs (validity, meshes, face lookups):
  keep it, keyed by `hashCode` + `isSame`, for the dialog's life.

## Files read (39)

Read closely (every function that runs per event, per drag step, per frame, per recompute or from a
timer / observer): `drawing_ui.py` (all 3,580 lines), `extrude_ui.py` (all 3,644 lines),
`extrude_to_face.py`, `edit_rollback.py`, `fillet_live.py`, `fillet_sets.py` (compute, kernel, rows,
feature), `fillet_robust.py` (caches, `sound`, `first`, `retry`, `_table`, `_edges_at`, `_by_groups`,
`_clean`), `fillet_section.py` (`_Piece`, `misses`, `_end_faces`), `extrude.py` (profiles, globals,
options, own feature execute, `_fp_side`), `extrude_bodies.py` (followers, `before_shape`,
`candidate_bodies`, `tool_prism`, `in_the_way`, `start_state`, budgets), `extrude_prism.py`
(`farthest`, `side`, `_to_shape`), `emboss_ui.py` (selection, recompute, handles), `emboss.py`
(`tangent_chain`, `find_face`, feature), `export_ui.py` (count timer, dialogs), `export.py` (meshes,
`export_mesh_files`), `export_report.py` (`design_facts`, `mesh_import_facts`), `export_report_ui.py`
(notice, filter, timer), `drawing_sheets_ui.py`, `drawing_tools.py`, `drawing_tools_ui.py`,
`extrude_pieces.py`.

Opened and skimmed for structure (per-operation code: exports, file exchange, pure helpers):
`drawing_pdf_export.py`, `drawing_pdf_font.py`, `drawing_pdf_objects.py`, `drawing_sheets.py`,
`duplicate_joints.py`, `duplicate_joints_ui.py`, `emboss_core.py`, `exchange.py`, `exchange_core.py`,
`exchange_ui.py`, `export_report_core.py`, `export_usd.py`, `extrude_bodies_core.py`,
`extrude_finish.py`, `extrude_pick_core.py`, `extrude_to_face_core.py`, `fillet_core.py`,
`fillet_live_core.py`.

Outside the chunk, read only as evidence for the call paths above: `taskui.py` (ArrowDragger poll,
schedule), `handle_look.py` (PixelScale, `mm_per_px`, `hovered`), `profile_pick.py` (`same_face`,
`face_name_in`, `global_face`), `cut_preview.py` (`BodyHighlight`, `_mesh_node`), `blend.py`
(`faces_of`, `ShapeInfo`, `trial`), `drawing.py` (`all_pages`, `refresh`, `keep_aligned`),
`bodies.py` (`shown_name`), `live_shapes.py` (`live_show`), `value_limits.py` (`make_key`),
`timeline_ui.py` (`_command_open`), `commands.py` (`_feature_commands`), `fillet_ui.py` (when
fillet sets are used).
