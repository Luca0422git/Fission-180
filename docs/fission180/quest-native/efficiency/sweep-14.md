# Efficiency sweep, chunk 14 (`sketch_pattern_core.py` ... `sweep_ui.py`: 43 files, 28,593 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/`, `Fission180Tests/` or `.fission180-cache/`.

## For Luca, in plain words

This chunk is the second half of the sketch tools (patterns, scale, selection, the 90-degree
marks, the shaded profiles), the whole SURFACE tab (its geometry, its dialogs, Trim's clickable
pieces), the surface analyses (Zebra, Draft, Accessibility...), Split Body / Split Face, Sweep,
Convert to Sheet Metal and STEP import. Most of it runs once per click or per change, not every
frame; but on the Quest every one of those runs on the thread that also feeds the headset, so a
second spent here is a second of frozen picture. The worst things found:

1. **A shown surface analysis is worked out again from scratch after every change anywhere in
   the design.** Accessibility on a simple 10-face plate took 18.5 s here, Draft about 0.6 s,
   even when you edited a different body. Remembering the colours until the body or the
   analysis' settings change removes almost all of it (S14-01).
2. **The analyses cut flat faces into hundreds of thousands of tiny triangles for nothing.**
   The same plate became 406,528 triangles (3.2 million with High Quality) holding 112 MB of
   memory; 84 % of them sit on flat faces whose colour is one single colour for Draft,
   Curvature Map and Minimum Radius. Leaving flat faces whole gives the same picture with about
   a sixth of the memory and of the triangles the headset draws every frame (S14-02).
3. **Some surface tools compare every edge with every other edge.** Finding the open edges of
   a 1,505-face surface took 130 s (73 ms with a lookup table, same answer); Trim's pieces of a
   205-face surface 9.9 s; Minimum Radius' sharp edges of a 206-face part 10.8 s, again at
   every click in its dialog (S14-03, S14-04, S14-05, S14-13).
4. **Trim and Boundary Fill work hard while you only move the mouse:** a ray test in plain
   Python over 80,000 triangles 20 times a second, and every piece re-meshed whenever the
   highlighted piece changes (S14-06).
5. **Sketching gets slower as the sketch grows, on every edit:** the shaded profiles test every
   edge of the face you sketch on about 1,800 times (110 ms, 15 ms with a quick box test), and
   the 90-degree marks compare every level line with every upright line (170 ms with 100
   rectangles). Sketch Scale and the sketch patterns re-read the whole sketch once per picked
   curve on every drag step (S14-07 to S14-11, S14-17).
6. Smaller ones: whole bodies copied only to read them (S14-12), face lists built only to count
   them (S14-14), the Split Face bookkeeping after every recompute (S14-15), the zebra stripes
   converting 200,000 points on every camera move (S14-16), and four small polling timers
   (S14-20).

None of the fixes changes what is drawn or built: each computes exactly the same answer with
less work, and each names the test that proves it.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load 3 to 5 during the runs), Mesa llvmpipe, no
GPU. FreeCAD 1.1.4 AppImage (`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd -c
"exec(open(script).read())"`) for everything that needs FreeCAD (Fission's modules imported from
`src/Mod/Fission180`), the sandbox's Python 3 for the pure modules (loaded without the package's
`__init__`), the AppImage's Python + PySide6 (offscreen) for the Qt check. Scripts and raw
outputs: `.fission180-cache/quest-native/sweep/s14/` (`geo_bench`, `pure_bench`, `ties_bench`,
`cc_bench`, `regions_bench`, `access_bench2`, `planar_bench`, `meshmem_bench`, `zebra_bench`,
`cells_bench`, `topo_bench`, `topo_proto`, `shells_bench`, `chain_bench`, `iso_bench`,
`qss_bench`, each `.py` + `.out`). Times are min..max of 3 to 5 runs unless a single run is said.
Memory: `tracemalloc` (Python objects only). **Quest numbers are guesses**: CPython and
OpenCASCADE on the XR2 Gen 2 are taken as 2 to 3 times slower than this sandbox per thread.

## Findings (ranked by expected saving on the Quest)

| id | what | when | measured here |
|-|-|-|-|
| S14-01 | analysis colours and Coin nodes redone after every recompute | per operation | 18.5 s (Accessibility), ~0.6 s (Draft) |
| S14-02 | analysis meshes split flat faces for nothing | design open + every frame | 406k triangles, 112 MB for a 10-face plate |
| S14-03 | free_edges / shells_or_faces quadratic | per operation | 130 s at 1,505 faces (73 ms prototype at 205) |
| S14-04 | Trim cells compare all piece pairs | per operation | 9.9 s at 205 faces |
| S14-05 | sharp concave edges: every edge x every face | per operation, per dialog change | 10.8 s at 206 faces |
| S14-06 | Trim / Boundary Fill cell hover and repaint | per event | 70 ms per hover tick + 124 ms per hover change |
| S14-07 | sketch shading's face-area test | per sketch edit | 110 ms -> 11-18 ms |
| S14-08 | right-angle marks pair every level and upright line | per sketch edit | 170 ms (100 rectangles) |
| S14-09 | Sketch Scale / Pattern re-read the sketch per curve | per drag step, hover, box | ~0.22 s per drag step (computed) |
| S14-10 | sketch pattern duplicate check O(n^2) | per drag step | 0.39-0.44 s at 50 x 50 |
| S14-11 | circular pattern spokes one by one; constraints per copy | per OK | 0.5-1.4 s; 1.35 s |
| S14-12 | whole bodies copied only to be read | per operation, per preview | 43-91 ms per 1,500-face body per call |
| S14-13 | face Chain Selection scans per edge | per click | 16 ms per edge at 1,506 faces |
| S14-14 | face lists built to count / test emptiness | per preview, per recompute | ~50 ms per list at 3,000 faces (sweep 1) |
| S14-15 | Split Face bookkeeping after every recompute | per operation | estimate (not measured) |
| S14-16 | zebra restripe converts the mesh every camera tick | per camera move (11 Hz) | ~170 of ~420 ms per tick |
| S14-17 | sketch double-click chain O(n^2) | per double-click | 0.33-0.40 s (1,000 curves), 1.5 s (2,000) |
| S14-18 | surface modify steps find their picks twice | per recompute | estimate |
| S14-19 | Isoparametric Curve re-reads the face's surface 257 times | per value change | 4.6-5.0 ms -> 0.2-0.3 ms |
| S14-20 | polling timers while a sketch / tool / zebra is open | idle | 4 to 11 wake-ups a second each |


### S14-01 Every shown surface analysis recomputes all its colours and rebuilds its Coin nodes after any recompute in the design (freeze, GPU re-upload; per operation)

- **When**: `_DocWatch.slotRecomputedDocument` (`surface_analysis_ui.py:123-125`) schedules
  `refresh(doc)` after every recompute of a document that holds an analysis, and so do a
  Visibility change of any object (`127-132`), undo / redo (`141-145`), any property change of
  the analysis itself (`updateData`, `530-537`) and every option change in its dialog
  (`_changed` -> `schedule` -> `_apply` -> recompute, `1358-1450`). `refresh` (`70-80`) calls
  `redraw` for every analysis of the document.
- **What it does each time**: `redraw` (`588-645`) empties its Coin content
  (`content.removeAllChildren()`, 592) and rebuilds it. Only the mesh is cached (`_mesh`,
  `574-586`, keyed on the body's shape stamp); the colours are computed again every time:
  `_colors` (`672-690`) -> `sa.draft_colors` / `map_colors` / `radius_colors` /
  `access_colors` (`surface_analysis.py:701-726, 779-784`), then `core.mix` per point (635), then
  `surface_nodes` builds the face index list in a Python loop (`339-341`) and five Coin fields are
  refilled (`330-345, 351-360`), which also throws away Coin's render caches (the GPU gets the
  whole mesh again).
- **Cost (measured, `access_bench2.out`)**: a 100 x 60 x 20 plate with 4 holes (10 faces; its
  analysis mesh is 216,638 points / 406,528 triangles, see S14-02): `access_colors` 18,540 ms,
  `draft_colors` 290 ms, the mix 118 ms, the index list 99 ms, the Coin field fill 86 ms. So with
  an Accessibility analysis shown, every recompute anywhere (editing another body, an undo)
  freezes the app about 18.5 s here, 40-55 s on the Quest (guess); a Draft analysis about 0.6 s.
  Each Opacity change the dialog lets through (its slider is paced, not every pixel) re-runs the
  whole accessibility test, although only the mix changes.
- **Saving**: all of it when neither the analysed body nor the analysis' settings changed (the
  usual case: you work elsewhere); on an Opacity change only the mix (~0.1 s instead of ~18.6 s).
- **Fix (same picture)**: in `ViewProviderSurfaceAnalysis` keep per owner the colours under a key
  of every input of `_colors`: the mesh key and owner stamp, the kind, DraftStart, DraftStop,
  ToleranceZone, MapType, MapDisplay, MapScale, LimitRadius, MinimumRadius, ToolRadius,
  AccessMode, PullVector, `frame.Rotation.Q`, and for Curvature Map the owner box diagonal
  (`680`); keep the mixed colours under that key plus (model colour, opacity). Keep the built
  group too: when the whole draw key (visibility, Problem, frame placement, all of the above) is
  the one last drawn, leave `content` as it is instead of `removeAllChildren()` and refilling.
- **Behaviour risk**: low, if the key holds every input (an input left out would show stale
  colours). List the inputs from the `obj.` reads of `_colors` and the `*_colors` functions, and
  assert it in a test.
- **Test**: GUI scenario per analysis kind: (1) recompute an unrelated body: the analysis'
  `SoMaterial.diffuseColor` and `coordIndex` stay the same and `sa.access_colors` /
  `sa.draft_colors` are not called (count with a wrapper); (2) each option change gives exactly
  the arrays a fresh build gives; (3) undo / redo; plus the existing surface analysis scenarios.
- **Verification (2026-12-14): CONFIRMED.** Read `surface_analysis_ui.py:40-80` (`schedule` / `_run` / `refresh`), `119-145` (`_DocWatch`), `530-537` (`updateData`), `588-645` (`redraw`: `removeAllChildren` at 592, `_colors` at 634, `core.mix` at 635), `672-690` (`_colors`) and `surface_analysis.py:701-726, 779-784`: only the mesh (574-586) and the sharp edges (646-651) are cached; the colours are recomputed on every redraw. The dialog's `_apply` (1397-1450) writes each changed option (Opacity included) on the analysis, `updateData` schedules a redraw, so an Opacity change re-runs `access_colors`. The key listed covers every input read (Flip is folded into `PullVector`, `surface_analysis.py:518`; `obstacle_triangles` reads only the owner, covered by `stamp`). Numbers match `access_bench2.out`. Fix note: when the group is kept, keep `self.stripes`, `self.curves` and `self.sharp_edges` too (scenarios read them).

### S14-02 Analysis meshes cut flat faces into hundreds of thousands of triangles whose colour does not vary (RAM, GPU every frame; per design open / analysis shown)

- **Where**: `surface_analysis.py:676` (`max_edge = size / 40`, `/110` with High Quality) and
  `610` (`face_mesh` -> `analysis_core.subdivide`, `analysis_core.py:439-479`: every triangle with
  a side longer than `max_edge` is split in four, up to 8 rounds; the 400,000-point stop is only
  checked after a whole round).
- **Why it explodes**: the display triangles of a flat face are long thin fans, so each one is
  split 4^k times. Measured (`planar_bench.out`, the plate of S14-01): 406,528 triangles /
  216,638 points, of which **342,016 triangles (84 %) on the 6 flat faces**; those flat faces
  unsplit are 1,036 triangles. High Quality: 3,162,112 triangles, 2,129,920 on flat faces.
- **Memory (measured, `meshmem_bench.out`)**: the `Mesh` the view provider keeps holds 112 MB of
  Python objects (lists of tuples), plus a 14 MB index list on every redraw, plus Coin's copy
  (computed: 216,638 x 3 fields x 12 bytes + 3 index fields x 1,626,112 x 4 bytes, about 27 MB).
  One Draft analysis of a simple plate is ~150 MB of the Quest's 8 GB shared memory; High
  Quality several times that.
- **Why the extra triangles add nothing for three kinds**: on a flat face `face_mesh` gives every
  point the same normal (`617-628`) and curvature (0, 0), so Draft (`draft_colors`: depends on
  the normal only), Curvature Map (curvatures only) and Minimum Radius (curvatures only) give
  every point of the face the same colour; equal vertex colours interpolate to that colour.
  (Zebra, Accessibility and Environment vary across a flat face: they keep splitting.)
- **Saving**: for Draft, Curvature Map and Minimum Radius on prismatic parts about 84 % of the
  triangles and points here: ~95 of the 112 MB, ~23 MB of Coin data, ~84 % of the analysis'
  triangles drawn every frame by the Quest GPU (twice, one per eye), and ~84 % of the per-redraw
  colour, mix and index work of S14-01.
- **Fix**: `face_mesh(..., split_flat=True)`; `mesh()` takes the kind (or a flag) from `_mesh`
  (put it in the cache key) and passes `split_flat=False` for DRAFT, CURVATURE_MAP and
  MIN_RADIUS, so a planar face keeps its own display triangles (max_edge 0 for that face only).
  Keep splitting a planar face whose `normalAt` failed (`normal is None`: per-triangle fallback
  normals, `625`). Second step, same values and less memory for all kinds: keep
  `Mesh.points/normals/curvatures/triangles` as `array('d')` / `array('i')` or numpy arrays
  (5 MB per 216,638 x 3 doubles instead of ~29 MB of tuples) and convert at the edges.
- **Behaviour risk**: low. Same colours; same depth (same plane, same polygon offset); faces are
  already meshed one by one, so the border with a split curved neighbour has the same kind of
  T-junctions as now.
- **Test**: for each of the three kinds on the golden models, the set of colours on every planar
  face is the same single colour old and new; screenshot diff of the Draft scenario on llvmpipe
  is 0; triangle count reported in the scenario log.
- **Verification (2026-12-14): CONFIRMED.** `surface_analysis.py:604-628`: each face is subdivided (610) and a planar face gets one normal and curvature (0, 0); `draft_colors` / `map_colors` / `radius_colors` read only normals / curvatures (701-726); `subdivide` adds linear midpoints (`analysis_core.py:459`) and already leaves T-junctions (474-475). Each view provider has its own `cache` (`surface_analysis_ui.py:513`), so putting the kind in the mesh key loses no sharing. `colored_into` lights per vertex (348-362) with FreeCAD's directional headlight, so equal normals and colours give the same shade across the face; "same picture" rests on that (no local viewer, no point light): the screenshot diff the report asks for is the proof. Numbers match `planar_bench.out` and `meshmem_bench.out`.

### S14-03 Open-edge and shell bookkeeping of surfaces is quadratic: 2-3 s at 205 faces, 130 s at 1,505 faces (freeze; per operation)

- **Where**: `surface_geom.py:107-134` (`free_edges`) and `324-331` (`shells_or_faces`).
  `free_edges` lists `shape.Edges` again for every free edge it found (129 and 131: a new list of
  new Edge objects each time) and scans it with `isSame`; it also tests every face against every
  shell face (121) and every match against every kept edge (133). `shells_or_faces` tests every
  face against every shell face (327-329).
- **Who calls it, per recompute or per dialog step**: `sew` -> `_open_count` (282-290, up to 3
  calls), `stitched_edges` (304-321: every input and the result, Stitch's preview), `stitch`
  (2654), `untrim` (2180, 2207), `extend` (2303), `offset_faces` / `thicken`
  (`shells_or_faces`, 1814, 1864, 2637), the surface modify checks (`surfmod.py:536, 758, 884`:
  `free_edges(result)` and `free_edges(shape)` on every Surface Fillet / Chamfer / Press Pull
  recompute; also 300, 344, 1742, 1789) and Chain Selection on edges (`surface_ui.py:92, 2632`).
- **Cost (measured)**: an open shell of 205 faces / 492 edges: `free_edges` 2,016-3,103 ms
  (`topo_bench.out`, `topo_proto.out`); 1,505 faces / 3,612 edges: **130,494 ms** (single run);
  `shells_or_faces` 120 ms at 205 faces, 7,118 ms at 1,505 (`shells_bench.out`).
- **Saving**: prototype with hash maps (`topo_proto.py`): 3,103 ms -> 73 ms at 205 faces, the
  same edges in the same order. At 1,505 faces from ~130 s to about a second or two (guess:
  linear growth), per call, several calls per recompute.
- **Fix**: list `shape.Edges` once; bucket it by `hashCode()` (equal for `isSame` shapes: same
  TShape and Location; orientation ignored by both); the match is the first `isSame` edge of the
  bucket, in `shape.Edges` order as now; `own` deduplicated through the same kind of bucket;
  `in_shell` and `shells_or_faces`' `taken` as hash buckets with an `isSame` check. Keep
  `_same_place_edge` as the fallback, unchanged.
- **Behaviour risk**: none found (the prototype gives identical edges in identical order); the
  bucket only narrows where `isSame` is asked.
- **Test**: unit test old vs new `free_edges` / `shells_or_faces` on random open shells and the
  golden surfaces (same edges, same order); golden models Stitch, Untrim, Extend, Offset, Thicken,
  Surface Fillet.
- **Verification (2026-12-14): CONFIRMED.** Code as described (`surface_geom.py:107-134, 324-331`); callers found by grep: `surface_geom.py:151, 282-299, 308-312, 1814, 1864, 2180, 2207, 2303, 2637, 2654`, `surfmod.py:300, 344, 536, 758, 884, 1742, 1789`, `surface_ui.py:92, 2632` (`sew` calls `_open_count` only when its tolerance is above 1e-6). `topo_proto.py` is the proposed fix and compares the result edge by edge in order. Cost of the fix itself, measured here: `hashCode()` takes 13-28 us per call (`hc.out`: 7,224 edge hash codes 95-105 ms), so the ~1-2 s at 1,505 faces stays a guess (plausible).

### S14-04 Trim's pieces: every pair of pieces compares their edges, with the edge lists rebuilt in the inner loop: 9.9 s at 205 faces (freeze; per operation)

- **Where**: `surface_geom.py:2047-2054` in `cells_for_trim` (`2021-2065`): for each pair (i, j)
  `for e1 in pieces[i].Edges: if any(e1.isSame(e2) for e2 in pieces[j].Edges) and not _on(...)`;
  `pieces[j].Edges` is listed again for every `e1`.
- **When**: every recompute of a Trim step (`trim()` -> `cells_for_trim`, `2089-2091`) and in the
  dialog for each new tool (`surface_ui.py:2906-2925`).
- **Cost (measured, `topo_bench.out`)**: the 205-face open shell cut by one plane: 41 cells in
  9,893 ms (single run).
- **Saving**: most of it: one pass over each piece's edges into hash buckets, then one `_on` per
  shared edge (guess: well under a second here; S14-03's same change gave 40x).
- **Fix**: for each piece list its edges once; bucket `(piece index, edge)` by
  `edge.hashCode()`; for entries of one bucket from different pieces that are `isSame`, union the
  two pieces unless `_on(cutter, edge)`. The pieces join exactly when they share an edge that is
  not on the cutter, as now; union-find, grouping and the final sort are unchanged.
- **Behaviour risk**: none: the result is the connected components of the same graph; `_on` on
  either copy of a shared edge measures the same geometry.
- **Test**: unit test old vs new on the golden Trim cases (same cells: sorted points and sizes);
  golden Trim models; Trim dialog scenario.
- **Verification (2026-12-14): CONFIRMED.** `surface_geom.py:2047-2054` re-lists `pieces[j].Edges` for each `e1`. The groups do not depend on the union order: `groups` is filled in piece order (2056-2057), members stay in piece order, and the cells are sorted afterwards (2064), so the hash-bucket version gives the same cells in the same order. Runs in `trim()` (2089) and in `TrimPanel._compute_cells` (`surface_ui.py:2906-2934`), which is cached by `cells_key` (2888-2904).

### S14-05 Minimum Radius "Include Sharp Curves": every edge scans every face's edges, 10.8 s at 206 faces, and the dialog does it again, uncached, at every change (freeze; per operation and per dialog change)

- **Where**: `surface_analysis.py:755`: `owners = [f for f in faces if any(e.isSame(edge) for e in
  f.Edges)]` for every edge (`753`), O(edges x faces x edges per face) with lists rebuilt.
- **When**: per shape change in the view provider (cached by stamp:
  `surface_analysis_ui.py:646-651`) and, **uncached, on every option change of the dialog**:
  `_apply` counts the lines for its hint with `sa.sharp_concave_edges(o)` for every target
  (`surface_analysis_ui.py:1448-1449`), right after the view provider computed the same thing.
- **Cost (measured, `access_bench2.out`)**: 10 faces / 24 edges 51 ms; **206 faces / 492 edges
  10,832 ms**. A 3,000-face part is far worse (it grows with edges x faces).
- **Saving**: ~10.8 s -> tens of ms (guess) per shape; the dialog's second computation goes
  entirely.
- **Fix**: one pass `for index, face in enumerate(faces): for e in face.Edges:
  by_edge[e.hashCode()].append((index, e))`; `owners` = the faces of the edge's bucket whose
  entry `isSame(edge)`, sorted by face index (the order `owners[0]` / `owners[1]` has now). Cache
  the result in `surface_analysis` by `(owner.Name, stamp(owner))` and use it from both the view
  provider and the dialog's hint (or read the view provider's `sharp_edges`).
- **Behaviour risk**: low; the owners' order must stay the faces' order (the probe side depends on
  `owners[0]`), which the sort by index keeps.
- **Test**: old vs new polylines (same list, same order) on golden parts; Minimum Radius scenario:
  hint count unchanged; count calls per option change (1 at most).
- **Verification (2026-12-14): CONFIRMED.** `surface_analysis.py:753-755` as described; the dialog's count (`surface_analysis_ui.py:1448-1449`) is uncached and runs on every option change with Include Sharp Curves on. Small correction: it runs before the view provider's redraw (`schedule(self.doc, 0)` at 1444 fires after `_apply` returns), not after; when the shape is unchanged the view provider reads its cache, so the dialog's call is the whole 10.8 s per change at 206 faces. `face.Edges` lists each edge once, so a face cannot appear twice in a bucket.

### S14-06 Trim and Boundary Fill pieces: Python ray casting at every hover tick, re-meshing at every hover change, double rebuild after each click (freeze; per event)

- **Hover (`surface_pick.py:288-309`, every 50 ms while the mouse moves)**: `cell_at` ->
  `nearest_hit` (`155-184`): Moeller-Trumbore in plain Python with `App.Vector` arithmetic over
  every triangle of every piece. Pieces are meshed at 0.4 % of their own diagonal (`30-37`).
  Measured (`cells_bench.out`): 6 pieces of a cylinder and a B-spline sheet, 80,121 triangles:
  **69-74 ms per tick**; the same test in numpy with the arrays built once: 8.8-11.3 ms, same hit.
- **Hover change (`227-239`)**: `paint()` rebuilds all four overlay groups; `ShapeOverlay.show`
  tessellates every drawn piece again (`123-126`) although `set_cells` already did (`218`):
  **124 ms** for those 6 pieces (1.7 s the first time), plus the Coin rebuild.
- **After a click**: `_cell_clicked` -> `_paint_cells` (`surface_ui.py:2979-2989, 2944-2957`:
  `set_cells` tessellates every piece again and repaints), then `changed()` -> recompute ->
  `after_recompute` -> `refresh_cells` -> `_paint_cells` again (`2888-2904`). `_is_removed(i)`
  calls `_owner(e)` for every removed entry, which measures the distance to every face of every
  piece (`2962-2978`): O(pieces^2 x removed x faces) `distToShape`. Boundary Fill the same with
  solids (`3126-3140, 3164-3180`). And `TrimPanel.refs()` (`2808-2811`), called by every preview
  build (`SurfacePanel.apply`, `724-740`), recomputes `_candidates` (`2850-2868`): a copy of every
  surface body's base, twice, the tool cutter and a `distToShape` per body.
- **Saving**: per hover tick ~70 -> ~10 ms (numpy), less with a per-piece box test; per hover
  change ~124 ms + Coin rebuild -> ~0; per click one rebuild instead of two and no re-meshing.
- **Fix**: (a) `set_cells`: keep per piece its triangles as numpy arrays (A, B-A, C-A) and its
  bounding box; `cell_at`: ray / box test per piece first, then the vectorised test with the same
  formula and tolerances (cross and dot in `Base::Vector3d`'s order, float64); (b) build each
  piece's Coin faces node once from `self.meshes` (the same `tessellate` call) and on a state or
  hover change only move nodes between the coloured groups; (c) `_paint_cells`: when `cell_data`
  is the same list as last time call `set_states` only; (d) owners of the removed entries computed
  once per paint; (e) cache `_candidates` under the same key `refresh_cells` uses (`cells_key`).
- **Behaviour risk**: low. (a) float64 in both; check that the chosen piece is the same over a grid
  of rays (ties only at exact equal distances). (b) same triangles.
- **Test**: unit: `nearest_hit` old vs new over 10,000 rays on golden pieces; GUI scenarios of
  Trim and Boundary Fill; count `tessellate` calls per hover change (0).
- **Verification (2026-12-14): CONFIRMED.** `surface_pick.py:155-184` (pure-Python ray test), 206-209 and 288-309 (50 ms single-shot hover timer), 227-239 (`paint` calls `ShapeOverlay.show`, which tessellates again, 112-126); `surface_ui.py:2944-2989` (click: `_paint_cells` then `changed()`; `after_recompute` 769-779 -> `refresh_cells` -> `_paint_cells` again) and `TrimPanel.refs` (2808-2811) from `SurfacePanel.apply` (738). Notes: the ray is cast only while the Cells box is active (`_cells_off`); only drawn states are re-tessellated ("idle" cells are not drawn), so 124 ms is the all-drawn case. On the Quest the C++ `Base::Vector3d` arithmetic may be compiled with fused multiply-add on aarch64 while numpy's separate ufuncs are not, so run the 10,000-ray comparison on the Quest build as well (ties only at triangle borders).

### S14-07 Sketch shading: the "face's own area" test runs distToShape against every projected edge, ~1,800 times per sketch edit (freeze; per event)

- **When**: after every change of the open sketch (120 ms debounce, `sketch_mode.py:1153-1156,
  1195-1218`): `shading.update` -> `sketch_regions.profile_regions` (`sketch_mode.py:3478`) ->
  `face_areas` (`sketch_regions.py:92-105`) -> `outline_only` for every area (`67-89`): for each
  outline edge, 3 probe points, each `any(p.distToShape(vertex)[0] <= tolerance for p in
  projected)` (87). It runs whenever Auto project put the face's edges in the sketch (on by
  default when sketching on a face).
- **Cost (measured, `regions_bench.out`)**: a 200 x 120 face with 24 holes (28 projected edges),
  12 rectangles and 8 circles drawn, 45 areas: the planar split itself 26-45 ms, **`face_areas`
  109-115 ms (1,778 `distToShape` calls)**; with a bounding-box test first **11-18 ms, same
  result**.
- **Saving**: ~100 ms per sketch edit here, ~0.2-0.3 s on the Quest (guess); more with more
  projected edges or areas.
- **Fix**: in `face_areas` take each projected edge's `BoundBox` once, enlarged by the tolerance
  (plus a hair); in `outline_only` ask `box.isInside(point)` before `distToShape` (a point within
  `tolerance` of an edge lies inside its box enlarged by `tolerance`).
- **Behaviour risk**: none (an exact prefilter; OCC's edge boxes enclose the edge).
- **Test**: `face_areas` old vs new on the golden sketches (identical index lists); sketch shading
  scenario.
- **Verification (2026-12-14): CONFIRMED.** `sketch_regions.py:67-105` as described; runs from `SketchSession._refreshed` (`sketch_mode.py:1204-1218`, 120 ms single-shot restarted by each change) -> `shading.update` (3478). The projected edges are fresh `geometry.toShape()` edges (`sketch_regions.py:61`) with no mesh on them, so their `BoundBox` is computed from the curve and encloses it: the prefilter is exact with the tolerance plus a margin.

### S14-08 The 90-degree marks pair every level line with every upright line on every sketch edit (freeze; per event)

- **Where**: `sketch_right_angles.py:84-87` (`held_pairs`: every Horizontal x every Vertical) and
  `98-112` (`corners`: `_touch` on every pair, sorted). Run by `RightAngleMarks.update`
  (`254-264`) after every sketch change (`sketch_mode.py:1217-1218`).
- **Cost (measured, `pure_bench.out`)**: a sketch of n rectangles has (2n)^2 pairs of which 4n
  touch: 25 rectangles 10 ms, 50 -> 41-42 ms, **100 -> 169-172 ms, 200 -> 724-812 ms** per edit.
- **Saving**: nearly all of it: 170 ms -> a few ms at 100 rectangles (only touching pairs tested).
- **Fix**: in `corners`, before the pair loop, put the lines' boxes (enlarged by `tol`) in a
  uniform grid and keep only the held pairs whose boxes overlap; a pair whose boxes do not overlap
  cannot touch (`_touch` needs an end within `tol` of the other line), so it yields no corner. Keep
  the `sorted()` order and the `seen` key. `held_pairs` stays as it is (unit tested).
- **Behaviour risk**: none (exact filter).
- **Test**: the existing unit tests of `sketch_right_angles` plus random sketches old vs new (same
  list).
- **Verification (2026-12-14): CONFIRMED; saving smaller than stated with the fix as written.** `held_pairs` itself builds every Horizontal x Vertical pair and `corners` sorts them (`sketch_right_angles.py:84-87, 98`). Measured here (`verify/ra_resid.py`, sandbox Python, 5 runs): `held_pairs` + `sorted` alone take 18-31 ms at 100 rectangles and 85-164 ms at 200, against 183-270 ms / 770-1,092 ms for the whole `corners` in the same runs. Keeping `held_pairs` as is and filtering its pairs leaves that quadratic part: ~170 ms -> ~20-30 ms at 100 rectangles, not "a few ms". For a few ms: take candidate pairs from the grid, keep those that are held (Perpendicular pair set, or one line level and the other upright), then sort them (same order, since the list is sorted).

### S14-09 Sketch Scale and the sketch patterns re-read the whole sketch for every picked curve, on every drag step and hover change (freeze; per event)

- **The root**: `sketch_build.geometry` (`sketch_build.py:618-622`) returns one curve through
  `sketch.Geometry[geo]`, which builds a new list of copies of every curve. Measured
  (`geo_bench.out`): `sketch.Geometry` 0.06 ms (100 curves), 0.29-0.39 ms (500), 1.20-1.53 ms
  (2,000); `Geometry[i]` the same.
- **Sketch Scale**: `default_base` (`sketch_scale_tool.py:80-94`) calls `_vertex` -> 
  `sketch.Geometry[geo]` (100) three times per object unless a point lies on the origin, and
  `base()` -> `default_base` runs 5 times per drag step when no base point was picked (the
  default): `drag_grab` (180), `_place_arrow` (160), `result_polys` (197), `extra_marks` (203),
  `ScalePanel.refresh` -> `base_text` (358); `_changed`: `sketch_move_tool.py:494-498, 689-695`.
  50 objects in a 500-curve sketch: 150 reads x 0.29 ms x 5 = **~0.22 s per drag step** (computed
  from the measured read).
- **Sketch patterns**: `originals()` (`sketch_pattern_tool.py:468-469`) -> `draw.curve_points`
  per object (`sketch_draw.py:416-428` -> `geometry`) on every `_show`: every hover change
  (`630-639`) and every drag step / value (`434-439`): 100 objects x 0.29 ms = ~29 ms per event in
  a 500-curve sketch. `_box_pick` (`684-697`) calls `curve_points` for every curve of the sketch:
  n reads of n curves: ~0.15 s at 500 curves, **~2.5 s at 2,000** per box released (computed).
- **Saving**: those reads become one per event (0.3-1.3 ms).
- **Fix**: read `geos = sketch.Geometry` once per event and pass the Part geometry: a
  `curve_points_of(g, n=48)` beside `curve_points` (same end points / `discretize(48)`); Sketch
  Scale: compute `default_base` once per change of Objects or base point (cache it next to
  `_polys` / `_ref`, cleared where they are: `objects_changed`, `pick_point`, `clear_point`,
  `apply`'s failure path) with one geometry read; patterns: cache `originals()` by
  `(tuple(objects), sketch change)` and clear it in `undone()` (`260-266`) with `_geometry`.
- **Behaviour risk**: same values (copies of the same curves, read once instead of many times);
  the cache must be cleared on undo while the tool runs (as `_geometry` is).
- **Test**: sketch pattern / scale GUI scenarios (drag, box, undo while the tool runs); unit:
  `default_base` old vs new.
- **Verification (2026-12-14): CONFIRMED; one gap in the fix.** Five `base()` calls per drag step checked: `drag_grab` (180), `_place_arrow` (160), `_changed` -> `_show` -> `result_polys` (197) and `extra_marks` (203) (`sketch_move_tool.py:689-695`), `ScalePanel.refresh` -> `base_text` (358); `_polys` is cached (`sketch_move_tool.py:437-443`), `_vertex` is not (100). Pattern `originals()` (468-469) runs on every `_show` (495-498) and in `copies()` (477). Gap: both new caches must also be cleared in `changed()` (every sketch change while the tool runs: `sketch_move_tool.py:379-381` clears `_polys` there, `sketch_draw.py:1165-1167` clears `_geometry` there), not only where `_ref` is cleared or in `undone()`; otherwise a sketch change that does not come through those paths leaves a stale base point or stale originals.

### S14-10 The sketch pattern's duplicate check compares every copy with every earlier one, on every drag step (freeze; per event)

- **Where**: `sketch_pattern_core.py:137-172` (`unique_moves`: each move against every kept move,
  147-151 and 157-167), called by `_compute` (`sketch_pattern_tool.py:441-458`) on every change
  (`_changed`, `434-439`: each drag step of the arrows or disc, each typed value).
- **Cost (measured, `pure_bench.out`)**: rectangular 20 x 20: 13-18 ms; 30 x 30: 55-70 ms;
  **50 x 50 (the allowed maximum, 2,500): 385-441 ms per call**; circular 1,000: 58 ms.
- **Saving**: ~0.4 s -> a few ms (guess) per drag step at 50 x 50.
- **Fix**: keep the same decisions with an index: "move" keys in a dict by
  `(round(dx / tol), round(dy / tol))`, checking the 3 x 3 neighbouring cells with the same
  `hypot` test; "turn" keys by `round(turn / tol)` with the neighbours and the wrap at 360; the
  "move (0, 0) versus whole turn" case as now. Same kept moves in the same order.
- **Behaviour risk**: none if the neighbour cells cover the tolerance (cell = tol, +-1).
- **Test**: `test_sketch_pattern_core`: old vs new on random and degenerate move lists.
- **Verification (2026-12-14): CONFIRMED cost; the fix as written is not exact.** Python's `round()` rounds halves to even (`round(0.5) == 0`, `round(1.5) == 2`), so two values exactly the tolerance apart can fall two cells apart and a +-1 neighbourhood misses them: `verify/grid_round.py` found 6,601 such pairs (first: -0.0083755 and -0.0083745 with tol 1e-6) and none with `floor()`. Use `floor()` and cells a little bigger than the tolerance (or look +-2 cells), for moves and for turns (with the 360 wrap). Cost and callers as stated (`sketch_pattern_core.py:137-172`, `sketch_pattern_tool.py:434-458`).

### S14-11 Circular Pattern's OK adds its hidden spokes one at a time, re-reading the sketch for each point; the copies' constraints loop the whole sketch per copy (freeze; per operation)

- **Spokes**: `Spokes._line` (`sketch_pattern_ties.py:108-118`) reads the point through
  `_point` -> `sketch_build.geometry` (a full sketch read, 44-59) and adds one line with
  `sketch.addGeometry(line, True)`, twice per tied point per copy; `at_centre` (127-129) reads
  again. Measured (`ties_bench.out`): 36 copies of a rectangle (144 spokes): `ties.build` 504 ms
  in an otherwise empty sketch, 781 ms with 300 other curves, **1,401 ms with 1,000**; one
  `addGeometry` call with all 144 spokes takes 3.2-6.3 ms against 2.7-8.6 ms per one-by-one call.
- **Copied constraints**: `build` (`sketch_pattern_tool.py:844-845`) runs `copied_constraints`
  over every constraint of the sketch for every copy. Measured (`cc_bench.out`): 17 ms
  (200 constraints x 100 copies), 160 ms (500 x 400), **1,354 ms (1,000 x 2,500)**.
- **Saving**: ~0.5-1.4 s -> ~50 ms (guess) per Circular Pattern; up to ~1.3 s on big patterns.
- **Fix**: read `geos = sketch.Geometry` once after the copies are added (or take the copies'
  points from the list given to `addGeometry`); work out every spoke line first, add them with one
  `sketch.addGeometry(lines, True)` (indices come out consecutive in the same order as one by one),
  then build the constraints with those indices. `copied_constraints`: keep only the constraints
  whose curves are all picked (the only ones it can copy or tie, `sketch_pattern_core.py:374-376`)
  once, before the loop over copies.
- **Behaviour risk**: low; spoke indices and geometry identical.
- **Test**: circular / rectangular sketch pattern GUI scenarios (tied degrees of freedom
  unchanged), golden models with sketch patterns, `test_sketch_pattern_core`.
- **Verification (2026-12-14): CONFIRMED.** The copies are added in one call with no constraint before the spokes (`sketch_pattern_tool.py:824-841`), so adding all spokes in one `addGeometry(list, True)` gives the same points and consecutive indices in the same order (base spoke before its copy's spoke, as `Spokes.ties` makes them, `sketch_pattern_ties.py:131-143`). The constraint prefilter is exact: `copied_constraints` skips any constraint naming a curve outside `mapping` (`sketch_pattern_core.py:374-376`), whose keys are the picked curves for every copy.

### S14-12 Whole bodies are copied where they are only read (freeze; per operation, per preview)

- **Root**: `bodies.global_shape(obj)` copies the shape (and copies again through
  `transformShape(..., True)` when it is placed) unless `copy=False` (`bodies.py:342-365`; its own
  docstring: "a copy of a part of 1700 faces took 0.2 s"). Measured (`topo_bench.out`): 206 faces
  7.6-8.3 ms; **1,506 faces 42.5-45.7 ms (copy), 72.7-90.7 ms (copy + move)**.
- **Read-only uses in this chunk**: `sketch_ui.design_box` (`sketch_ui.py:82`): every visible body
  at each Create Sketch; `split.SplitFeature.execute` (`split.py:326`) every recompute;
  `split.preview_pieces` (451) and `tool_preview` (479, only for the box of `around`) after every
  change in the Split Body dialog (`split_ui.py:256-290`); `split_face.SplitFaceFeature._build`
  (`split_face.py:650`); `surface._edge_faces` (`surface.py:488-492`) **once per boundary edge**
  of Patch and of loft edge profiles on every recompute; `surface._base` (510-514);
  `surface_ui.sketch_curve_near` (`surface_ui.py:601`) per click, for every shown sketch;
  `TrimPanel._candidates` (2855, 2863, per preview, see S14-06) and `_compute_cells` (2912).
- **Saving**: ~45-90 ms per 1,500-face body per call here; e.g. a Patch with 8 boundary edges on
  such a body ~0.36 s per recompute; Create Sketch with 5 such bodies ~0.2-0.45 s.
- **Fix**: `copy=False` at these read-only sites (it still moves a copy when a placement must be
  applied); in `_edge_faces` take each object's shape once per `compute()` (a small dict).
- **Behaviour risk**: low: the callers only read (`getElement`, `ancestorsOfType`, `BoundBox`,
  `distToShape`, BOPTools `slice`, booleans: none changes its input); an unplaced shape comes back
  as is, so the same geometry and element names.
- **Test**: golden Split Body, Split Face, Patch, Loft-with-edges, Trim models; Create Sketch
  scenarios; a test that the body's `Shape.hashCode()` is unchanged after each call.
- **Verification (2026-12-14): cost CONFIRMED; the fix is NOT safe as written at the sites that take the shape's box.** A shape that has been displayed carries its display mesh, and FreeCAD's `BoundBox` is then computed from that mesh (`src/Mod/Part/App/TopoShape.cpp:1126-1135`: `BRepBndLib::Add` with triangulation, gap 0), while `copy()` drops the mesh. Measured (`verify/bb.py`): a cylinder of radius 10 gives Y -9.99689..9.99689 uncopied after tessellation, -10..10 for its copy. Sites that size tools from that box: `split.tool_shape` (`split.py:84`, used by 326, 451, 479), `surface.tool_cutter` -> `g.reach` (`surface.py:869`, via `_base` in `_c_trim` 889 and TrimPanel's `around`, `surface_ui.py:2855, 2912`), `sketch_ui.design_box` (82). With `copy=False` those sizes (and the BSpline intersection curves made against the resized tools) would follow the display mesh in the GUI only; the golden models run headless and would not catch it. Safe as proposed: `_edge_faces` (`surface.py:490`), `surface_ui.py:601`, the `distToShape` in `_candidates` (2863). At the box-sizing sites keep the copy or take a box that ignores the mesh (not checked on FreeCAD 1.1 here).

### S14-13 Face Chain Selection lists the shape's ancestors and scans every face for each edge it visits (freeze; per click)

- **Where**: `surface_ui.py:63-64` (`tangent_faces`, and the same code in
  `UnstitchPanel.expand`, `2693-2694`): per edge of every face in the chain,
  `shape.ancestorsOfType(edge, Part.Face)` (a map of the whole shape per call) and
  `next(k for k, f in enumerate(faces) if f.isSame(other))` (a scan of all faces).
  `free_chain` (`84-125`) is O(edges x free edges) (95) plus S14-03.
- **Cost (measured, `chain_bench.out`)**: one click on a 4-edge face of a 1,506-face part:
  65 ms (~16 ms per edge visited); 206-face part: 9 ms. A face with 600 edges (the pocketed top of
  that part) or a long tangent chain: ~10 s (computed from the per-edge cost).
- **Saving**: per edge ~16 ms -> microseconds.
- **Fix**: once per click: `for index, face in enumerate(faces): for e in face.Edges:
  by_edge[e.hashCode()].append((index, e))`; per visited edge take the faces of its bucket that
  are `isSame`, giving their indices directly. Output `sorted(taken)` as now. `free_chain`: a
  hash set of the free edges.
- **Behaviour risk**: none (`taken` is a set, the output is sorted, `_smooth` sees the same pairs).
- **Test**: unit old vs new on golden parts; Chain Selection scenarios (surface tools, Unstitch).
- **Verification (2026-12-14): REFUTED (the fix makes the usual click slower; the per-edge cost is overstated).** Measured with FreeCAD 1.1.4 here (`verify/chain_v.py`, `chain_v2.py`, `hc.py`, load ~6, 3 runs unless one): the proposed edge map built once per click costs more than today's whole click: 1,506-face part, 4-edge face: today 47-63 ms, with the map 291-404 ms; 206 faces: 5-17 ms vs 54-73 ms; only a 1,204-edge face gains, 13.7 s -> 6.2-6.5 s (same faces). The per-edge cost today is `ancestorsOfType` 2.0-2.2 ms plus at most 3.3 ms of face scan, not ~16 ms: most of the 65 ms was `list(shape.Faces)` (23-49 ms), which the fix keeps; listing every face's `Edges` costs 172-203 ms and 7,224 `hashCode()` calls 95-105 ms. On the many-edge face ~5 ms per edge stays in `_smooth` (`normalAt` on a face with 1,204 edges). A fix that pays: keep the edge map per shape (`hashCode` / stamp) across the clicks of one dialog, or build it only when the faces visited have many edges.

### S14-14 Face and edge lists built only to count them or to see that they are not empty, on every preview and recompute (CPU; per operation)

- **Cost reference**: `shape.Faces` builds a new list of new Face objects; sweep 1 measured
  `len(shape.Faces)` 54-64 ms vs `countSubElements` 0.5 ms on 3,006 faces
  (`docs/fission180/quest-native/efficiency/sweep-01.md`, S01-07); `surface.py:126-127` notes
  23 ms at 1,700 faces.
- **Sites**: `split_face_ui.py:245` (`after_recompute`: two full lists after every preview, only
  for the "N more faces" note); `split_face.py:637` (`not base.Shape.Faces`), `562` and `587`
  (`len(out.Faces) <= len(base.Faces)`), `579-581` (`ancestorsOfType(f, Part.Shell)` for every
  face: a whole-shape map per face, O(faces^2), on surface bodies); `split.py:319`;
  `surfmod.py:1388` (execute), `217` and `219` (`blend_shape`: three more lists), `78`
  (`_result`); `sweep.py:787` (`bool(base.Shape.Solids)`); `sm_convert.py:174`.
- **Saving**: ~50 ms per list at 3,000 faces: e.g. ~0.1 s per Split Face preview step, ~0.2 s per
  Surface Fillet recompute on such a body; the `_split_open` count much more on big surfaces.
- **Fix**: `shape.countElement("Face")` / `"Solid"` (as `surface.is_surface_shape` and
  `surfmod.has_faces` already do); for `_split_open` count the faces that are in shells through a
  hash set built from `out.Shells`.
- **Behaviour risk**: none (same counts).
- **Test**: golden Split Face / Split Body / Surface Fillet / Sweep models; unit: counts equal.
- **Verification (2026-12-14): CONFIRMED.** Every site read (`split_face_ui.py:246` (the list is on 246, not 245), `split_face.py:154, 562, 579-581, 587, 637`, `split.py:319`, `surfmod.py:78, 217, 219, 1388`, `sweep.py:787`, `sm_convert.py:174`); `countElement` is already used by `surface.is_surface_shape` (`surface.py:130`) and `surfmod.has_faces` (`surfmod.py:39`).

### S14-15 The Split Face bookkeeping after every recompute lists every later step's faces and edges (CPU; per operation; only in designs with a Split Face) - cost estimated

- **Where**: `split_face.keep_splits` (`split_face.py:193-245`) runs after every recompute
  (`timeline_ops.py:144`). In a body with a Split Face, every later step with Refine on (Fission
  turns Refine on for most steps) goes through `_merged_away` (`149-170`: `not shape.Faces` (154),
  `Part.makeCompound(shape.Edges)` (157), one or two `distToShape` per split line), and steps
  already switched through `_still_there` (`172-190`, the same compound). `made_edges` (`288-320`)
  also lists the Split Face's and its base's edges twice. In every body, each step reads
  `PropertiesList` up to four times (`204, 217, 126, 111`) plus `State` and `Shape` (219-220) even
  when no Split Face exists (they are only used after one).
- **Cost (estimate, not measured)**: per later step a Faces list and an Edges list of its shape:
  ~50 ms per list at 3,000 faces (sweep 1), so a body with a Split Face early and 30 later steps
  of ~1,000 faces costs on the order of 1 s per recompute here (guess).
- **Fix**: `countElement("Face")` at 154; cache the `_merged_away` / `_still_there` answer per
  `(step name, shape.hashCode(), lines key)` (unchanged steps keep their shape between settles);
  read `State` / `Shape` only once a Split Face was seen.
- **Behaviour risk**: none (same answers; the cache key holds every input).
- **Test**: the Split Face golden models and the wave 7 replay scenario that checks splits stay;
  measure the settle time before / after on a 30-step body.
- **Verification (2026-12-14): CONFIRMED, now measured.** Path checked: `keep_splits` (`split_face.py:193-245`) from `timeline_ops.settle` (144, after every recompute); `State` / `Shape` read at 219-220 before `seen` is tested. Measured (`verify/mw.py`): on a 1,506-face step with one split line `_merged_away` 263-330 ms and `_still_there` 264-269 ms; a later step with Refine on that keeps the split runs both at every settle (~0.5 s at 1,500 faces), so the report's ~1 s for 30 steps of ~1,000 faces is low (guess now: several seconds). Fix note: `made_edges` builds new edge objects on every call, so the cache key needs the lines by geometry (rounded midpoints) or hash code, not by object.

### S14-16 Zebra stripes convert the whole mesh to arrays on every camera tick (CPU; per camera move)

- **Where**: `_Tracker._tick` (`surface_analysis_ui.py:226-246`, every 90 ms while an unlocked
  zebra is shown) -> `restripe` (`747-791`) -> `core.zebra_parameters(m.points, m.normals, ...)`
  (780), which does `np.asarray` of both lists of tuples every time (`analysis_core.py:391-392`)
  and returns a list, then a list of texture points is built and set (790-791). `restripe` also
  calls `sa.global_box` per piece (768), which copies the whole shape when the body sits in a moved
  component (`surface_analysis.py:397-405`).
- **Cost (measured, `zebra_bench.out`, 216,638 points of S14-02)**: 416-474 ms per tick, of
  which the two conversions are ~171 ms; with arrays kept 150-291 ms (same values). The copy in
  `global_box` is S14-12's 43-91 ms per 1,500-face body, per tick.
- **Saving**: ~170 ms per tick plus the box copy (Zebra keeps its split mesh under S14-02, so
  this stays); while orbiting this tick is about 100 % of one core here.
- **Fix**: keep `numpy` arrays of points and normals on the `Mesh` (built once with the mesh);
  cache `global_box` per `(owner stamp, frame)` in the view provider.
- **Behaviour risk**: none (same numbers, measured identical).
- **Test**: zebra scenario: texture coordinates identical for a scripted camera path.
- **Verification (2026-12-14): CONFIRMED.** `_Tracker._tick` (`surface_analysis_ui.py:226-246`) restripes only when the camera signature changed, so the cost is per tick while the camera moves (as stated); `restripe` (747-791) converts both lists in `core.zebra_parameters` (`analysis_core.py:391-392`) every time. Numbers match `zebra_bench.out`.

### S14-17 Double-click chain selection in a sketch is quadratic (freeze; per double-click)

- **Where**: `sketch_select_core.py:31-55` (`chain`): for each curve reached, every curve of the
  sketch is tested (48-54). Called from `SketchSelect.select_chain` (`sketch_select.py:158-180`).
- **Cost (measured, `pure_bench.out`)**: a chain of 200 curves 14-18 ms, **1,000: 325-400 ms,
  2,000: 1,546 ms** (imported DXF outlines reach these sizes).
- **Fix**: bucket every curve's end points by `(floor(x / tol), floor(y / tol))` once; for a
  reached curve, look in the 3 x 3 neighbouring cells, keep the same `_close` test and kind
  check, and append the found curves in `curves` order (sort the candidates by their position in
  the dict) so the result order is the same.
- **Behaviour risk**: none if the order is kept as described.
- **Test**: `test_sketch_select_core` old vs new on random chains, branches and duplicates.
- **Verification (2026-12-14): CONFIRMED.** `sketch_select_core.py:31-55` as described, called once per double-click (`sketch_select.py:158-180`). The proposed `floor()` cells with +-1 neighbours missed no pair in `verify/grid_round.py`; still give the cells a small margin over `tol` (division rounding at the boundary) and remove duplicate candidates (a curve found through both ends).

### S14-18 Surface modify steps resolve their picks twice per recompute (CPU; per operation) - cost estimated

- **Where**: `SurfaceModifyFeature.execute` (`surfmod.py:1385-1393`) calls `compute`, which calls
  `_names_on` (1588), then `remember_picks(obj, base.Shape, _names_on(obj, base.Shape))` (1391)
  computes it again. When the picks were made on an earlier step, `_same_place` (`1568-1583`)
  computes `Area` (or `Length`) and `CenterOfMass` of every face (edge) of the base for each pick.
- **Cost (estimate)**: in the common case a few `getElement` / `distToShape` calls (small); in
  the earlier-step case 2 x picks x faces mass-property integrations per recompute.
- **Fix**: compute the names once in `execute` and pass them to `compute(obj, base_shape,
  names)`.
- **Behaviour risk**: none.
- **Test**: golden surface modify models.
- **Verification (2026-12-14): CONFIRMED; small.** `surfmod.py:1385-1391` and 1588: `compute` does not change MEMORY or the picks, so the second `_names_on` returns the same list. In the usual case (picks on the base) it is a `getElement` + `distToShape` per pick (`_checked`, 1514-1535); only picks made on an earlier step (`_same_place`, 1568-1583) make it material.

### S14-19 Isoparametric Curve re-reads the face's surface for each of its 257 samples (CPU; per value change)

- **Where**: `surface_iso.py:48-64` (`_point` reads `face.Surface`, a new copy of the surface,
  for every sample of `lengths`). `lengths` runs on every Distance change in the panel
  (`surface_iso_ui.py:200, 230-243`), at every click (`96`, via `distance_of_point`, `surface_iso.py:78`) and in every recompute of a
  Single curve (`surface_iso.py:84, 159`).
- **Cost (measured, `iso_bench.out`)**: a 30 x 30-pole B-spline face: `face.Surface` 16.5-22.1
  us per read; `lengths` 4.6-5.0 ms; with the surface read once 0.2-0.3 ms, identical list.
- **Fix**: `surface = face.Surface` once in `lengths` and pass it to `_point`.
- **Behaviour risk**: none. **Test**: `lengths` old vs new; Isoparametric Curve scenario.
- **Verification (2026-12-14): CONFIRMED; small (~4.5 ms per call).** `surface_iso.py:48-64` reads `face.Surface` per sample; callers 78, 84, 159 and `surface_iso_ui.py:96, 243`. Numbers match `iso_bench.out`.

### S14-20 Polling timers while a sketch, a tool or a zebra is open (battery; idle)

- `RightAngleMarks._poll` every 120 ms (`sketch_right_angles.py:37, 246-248, 321-330`) for the
  whole time a sketch with a right-angle mark is open (most sketches), even when nothing moves:
  8.3 wake-ups a second, each reading the active document, its edit object and 4 camera fields.
- While FreeCAD's Project / Include tool runs: `WatchedTool._watch` every 250 ms
  (`sketch_tools_ui.py:206-209`) and `AcrossWatch._look` every 250 ms
  (`sketch_project_across.py:102-104, 139-145`), the second only asks whether the first still runs.
- Create Sketch's origin squares: `_follow_zoom` every 250 ms (`sketch_ui.py:173-181, 277-289`;
  `_alive` lists every open document each time).
- Zebra: `_Tracker` every 90 ms (`surface_analysis_ui.py:200-224`) while an unlocked zebra is shown.
- **Cost**: tens of microseconds each, but 4 to 11 wake-ups a second each, while idle; on the
  Quest the VR frame loop wakes the CPU anyway, so this matters mostly on the desktop and with the
  headset idle (guess).
- **Fix (same behaviour)**: stop `AcrossWatch`'s timer and let `WatchedTool.stop` stop it (it
  already has an `after` hook); for the camera polls, a single shared camera watcher (one timer,
  or a Coin camera sensor read from a Qt timer only when the camera changed) feeding the right-angle
  marks, the origin squares and the zebra.
- **Behaviour risk**: low. **Test**: `check_waits.py`; scenarios that zoom with marks shown.
- **Verification (2026-12-14): CONFIRMED as described; saving negligible on the Quest.** Timers checked (`sketch_right_angles.py:246-248, 321-330`, `sketch_tools_ui.py:206-209`, `sketch_project_across.py:102-104, 139-145`, `sketch_ui.py:173-181, 277-289`, `surface_analysis_ui.py:208-224`). Fix gap: `WatchedTool.after` already holds `_GlyphClicks.stop` for Project / Include (`sketch_tools_ui.py:400`, and `_PlaneClicks.stop` for Intersect, 387), so the hook must call both; and `AcrossWatch` must still stop when the `WatchedTool` never started (`start()` returns False, 197-201) or it keeps its event filter on the view.

## Checked and not reported

- `sketch_ui.PlanePicker._moved` (`sketch_ui.py:464-473`): one or two extra ray picks per mouse
  move while Create Sketch waits (FreeCAD's preselection does one too). Reusing FreeCAD's
  preselection would change behaviour (its lag, CI #135); not measurable without a GUI here.
- Panel refreshes calling `setStyleSheet` with an unchanged value
  (`sketch_pattern_tool.py:1498`, `sketch_scale_tool.py:353, 356`): measured 0.14-0.26 ms per
  refresh for 3 buttons (`qss_bench.out`): negligible next to the findings above.
- `sketch_value_arrow.ValueArrow.update` / `hit`: a few `getGlobalPlacement` and viewport
  projections per mouse move; small.
- `_DocWatch.slotChangedObject` (`surface_analysis_ui.py:127-132`): a Python call for every property
  change of every object once an analysis dialog was opened; returns at once unless the property
  is Visibility.
- `surface_analysis.analyses(doc)` scans `doc.Objects` per call (per recompute, per Visibility
  change); small next to S14-01.
- `sketch_project.py` (`_closest`: 64 `distToShape` per curve per recompute), `sketch_spline.py`,
  `sketch_polygon.py`, `sketch_reference.py` (pick-time searches bounded by the box test at 191-197
  and `MANY_EDGES`), `sm_convert*` (the unfold check is the feature's own validation),
  `slicer_core.py`, `start_in.py` (startup, early returns), `step_import.py` (one-off import;
  `_component_label` lists components per component: quadratic but per import),
  `sweep.py` / `sweep_ui.py` (`execute` computes `Volume` up to three times per recompute; small),
  `split_core.py`, `surface_core.py`, `surfmod_core.py` (pure, no hot loops),
  `sketch_pick_ui.py` (its 250 ms waiter is no longer started by any command).
- `bodies.to_local` / `baked` copies in `surface.SurfaceFeature.execute` (`surface.py:258`) and
  `split.py`: needed for the stored result; not reported.

## Notes for other workstreams

- W7 (other chunks): `sketch_build.geometry` (`sketch_build.py:618-622`) and
  `sketch_draw.curve_points` (`sketch_draw.py:416-428`) read the whole sketch for one curve; every
  caller in a loop is quadratic (S14-09, S14-11 here; check the other sketch tools' chunks).
  `analysis_core.subdivide` (S14-02) and `analysis_core._reachable_numpy` (S14-01: 92 MB traced
  peak, 18.5 s for one plate) belong to the chunk with `analysis_core.py`.
- W5 (VR): the analyses' zebra tracker and the right-angle marks follow the desktop view's camera;
  in VR they need the headset's camera (or a fixed one), otherwise they keep repolling a camera
  nobody sees.

## Files read (43)

Read closely (every function; per-event paths traced to their callers): `sketch_pattern_core.py`,
`sketch_pattern_ties.py`, `sketch_pattern_tool.py`, `sketch_pick_ui.py`, `sketch_polygon.py`,
`sketch_project.py`, `sketch_project_across.py`, `sketch_project_tool.py`, `sketch_reference.py`,
`sketch_regions.py`, `sketch_right_angles.py`, `sketch_scale_tool.py`, `sketch_scale_ui.py`,
`sketch_select.py`, `sketch_select_core.py`, `sketch_spline.py`, `sketch_tools_ui.py`,
`sketch_ui.py`, `sketch_value_arrow.py`, `surface_analysis.py`, `surface_analysis_ui.py`,
`surface_iso.py`, `surface_iso_ui.py`, `surface_pick.py`.

Read for structure, then every loop, timer, observer, preview / recompute path and shape or sketch
read: `slicer_core.py`, `sm_convert.py`, `sm_convert_ui.py`, `split.py`, `split_core.py`,
`split_face.py`, `split_face_ui.py`, `split_ui.py`, `start_in.py`, `step_import.py`, `surface.py`,
`surface_core.py`, `surface_geom.py`, `surface_ui.py`, `surfmod.py`, `surfmod_core.py`,
`surfmod_ui.py`, `sweep.py`, `sweep_ui.py`.

Opened outside the chunk to establish when code runs or what it costs (not audited):
`sketch_mode.py` (refresh timer, observer, shading), `sketch_move_tool.py` (`ObjectsTool`),
`sketch_draw.py` (`curve_points`), `sketch_build.py` (`geometry`, `internal_geometry`),
`sketch_fillet_tool.py`, `sketch_auto_project.py` (`auto_ids`), `bodies.py` (`global_shape`,
`baked`), `profile_pick.py` (`mouse_ray`, `ray_plane`), `pattern_core.py` (`check_total`),
`analysis_core.py` (`zebra_parameters`, `reachable_points`, `subdivide`), `extrude.py`
(`face_areas` cache), `sketch_area_pick.py`, `timeline_ops.py` (`settle`), `handle_look.py`
(`PixelScale.update`), and `docs/fission180/quest-native/efficiency/sweep-01.md`, `sweep-09.md`
for reference costs.

## Verification (2026-12-14)

Adversarial check of every finding above: I read the cited code and its callers, re-derived the
claims, and measured where a claim or a fix was in doubt. No source file and no git state was
changed. Scripts and outputs: `.fission180-cache/quest-native/sweep/s14/verify/` (`ra_resid`,
`chain_v`, `chain_v2`, `hc`, `bb`, `mw`, `grid_round`, each `.py` + `.out`). Sandbox: 4 shared
x86_64 cores (load 5.6 to 6.9 during the runs), FreeCAD 1.1.4 AppImage `freecadcmd` for the
FreeCAD measurements, the sandbox's Python 3 for the pure ones; 3 to 5 runs each unless one is
said.

**In plain words for Luca**: 19 of the 20 findings hold up; one (S14-13, face Chain Selection)
does not: its proposed fix makes the usual click about 5 times slower. Four fixes need a
correction before wave 2 uses them, or they would change behaviour in rare cases: S14-09
(clear the new caches on every sketch change), S14-10 (Python's rounding can miss a duplicate:
use `floor`), S14-12 (an uncopied body's box follows its screen mesh, so tool sizes would differ
between the app and the headless tests: keep the copy where the box sizes a tool) and S14-20
(the Project tool's stop hook is already taken). Two estimates were off: the right-angle marks
fix as written leaves ~20-30 ms per edit at 100 rectangles (S14-08), and the Split Face
bookkeeping costs more than estimated: ~0.5 s per later 1,500-face step on every settle (S14-15).

| id | verdict | fix safe as written | note |
|-|-|-|-|
| S14-01 | confirmed | yes | keep `stripes` / `curves` / `sharp_edges` with the kept group |
| S14-02 | confirmed | yes | same shade relies on FreeCAD's directional light (screenshot diff) |
| S14-03 | confirmed | yes | `hashCode()` costs 13-28 us per call here; 1,505-face estimate plausible |
| S14-04 | confirmed | yes | cells come out in the same order (sorted afterwards) |
| S14-05 | confirmed | yes | the dialog's count runs before the redraw, not after |
| S14-06 | confirmed | yes | compare picks on the Quest build too (aarch64 FMA in C++) |
| S14-07 | confirmed | yes | projected edges carry no mesh: box encloses the curve |
| S14-08 | confirmed | yes | saving ~170 -> ~20-30 ms with `held_pairs` kept; few ms needs grid candidates |
| S14-09 | confirmed | no | also clear the caches in `changed()` |
| S14-10 | confirmed | no | `round()` half-to-even misses pairs exactly `tol` apart: 6,601 found; use `floor` |
| S14-11 | confirmed | yes | |
| S14-12 | confirmed | no | `BoundBox` of a displayed shape comes from its mesh (-9.99689 vs -10): tool sizes |
| S14-13 | refuted | no | map per click: 291-404 ms vs 47-63 ms today (1,506 faces, 4-edge face) |
| S14-14 | confirmed | yes | `split_face_ui.py` list is on line 246 |
| S14-15 | confirmed | yes | measured 263-330 ms + 264-269 ms per 1,506-face step; key lines by geometry |
| S14-16 | confirmed | yes | |
| S14-17 | confirmed | yes | `floor` cells: no miss found; add a small margin, dedupe candidates |
| S14-18 | confirmed | yes | small unless picks were made on an earlier step |
| S14-19 | confirmed | yes | small (~4.5 ms per call) |
| S14-20 | confirmed | no | `WatchedTool.after` already holds `_GlyphClicks.stop` / `_PlaneClicks.stop` |

**Coverage**: the "Files read (43)" list above names exactly the 43 files of chunk 14 in
`.fission180-cache/quest-native/sweep/chunks.json` (compared by script: no file missing, none
extra). Anchor lines of all 20 findings were checked against the code; all point at the cited
statement except `split_face_ui.py:245` (the list is on 246) and `surface_iso.py:50` (the
`face.Surface` read is on 49), both one line off.

**New measurements (this check)**:

- `verify/ra_resid.out`: 100 rectangles `held_pairs` 7.7-31.3 ms, `held_pairs` + `sorted`
  18.0-30.7 ms, `corners` 183-270 ms; 200 rectangles 38-61, 85-164, 770-1,092 ms (two runs of
  the script, 5 samples each).
- `verify/chain_v.out`: `tangent_faces` today vs with a whole-shape edge map: 206 faces, 4-edge
  face 5-17 vs 54-73 ms; 164-edge face 255-397 vs 148-222 ms; 1,506 faces, 4-edge face 47-63 vs
  291-404 ms; 1,204-edge face 13,725 ms (one run) vs 6,169-6,549 ms; same faces every time.
- `verify/chain_v2.out` / `verify/hc.out` (1,506 faces): one `ancestorsOfType` 2.0-2.2 ms; one
  face-list `isSame` scan up to 3.3 ms; `list(shape.Faces)` 23-49 ms; every face's `Edges`
  172-203 ms; 1,506 face `hashCode()` 39-43 ms; 7,224 edge `hashCode()` 95-105 ms.
- `verify/bb.out`: cylinder r 10 fused with a sphere: copy's box Y -10..10 before and after
  tessellating; the tessellated shape's own box Y -9.99689..9.99689.
- `verify/mw.out`: `split_face._merged_away` with one line on a 1,506-face shape 263-330 ms;
  `_still_there` 264-269 ms.
- `verify/grid_round.out`: neighbour-cell bucketing with `round(x / tol)` missed 6,601 pairs
  that `abs(a - b) <= tol` accepts (first: -0.0083755 / -0.0083745, tol 1e-6); `floor` missed none.
