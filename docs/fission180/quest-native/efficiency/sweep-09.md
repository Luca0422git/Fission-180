# Efficiency sweep, chunk 9 (neon_style ... preferences_ui: 47 files, 29,013 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Scratch scripts:
`.fission180-cache/quest-native/sweep/s09/`.

## For Luca, in plain words

The costly things in this part of Fission 180 are not in drawing: they are in the geometry work
behind a few tools, and several of them grow with the **square** of the size of the part or of the
pattern (twice the part, four times the wait). On the Quest's phone-class processor every number
below will be bigger (a guess: 2 to 3 times), and anything that blocks the main thread also stops
the VR picture.

1. **Pattern of bodies** (Rectangular / Circular Pattern with Pattern Type Bodies): each copy, when
   it is rebuilt, makes a full copy of *every* copy and then keeps only its own. With 20 copies
   that is 400 full-body copies per rebuild instead of 20. One copy of a 906-face test part took
   37 ms here, so 20 copies cost about 15 s instead of under 1 s, and while it runs the memory holds
   20 bodies instead of one (S09-01).
2. **Boss** (PLASTIC): the rounded root checks every new edge against every edge of the body with an
   exact distance (67 µs each here) and rebuilds the list of all the body's edges for each new edge.
   On a 2,700-edge body that is roughly 15 s per rebuild of a four-boss step; the fix finds the
   same edges in well under a second (S09-02).
3. **Design Advice** (PLASTIC > INSPECT): the knife-edge check asks "which faces touch this edge?" in
   a way that re-reads the whole body for each edge: 4.2 s on a 2,700-edge part here, 0.2 s done
   once. It runs again after every change of a checked body while the analysis is shown (S09-03).
4. **Work done on every mouse step of a drag**: the pattern dialog re-meshes the blue highlight of
   up to 400 picked faces (1.5 to 1.9 s here for 400 round faces), rebuilds the timeline list and
   copies the body, 33 times a second while you drag an arrow (S09-04); the Pipe dialog builds the
   whole pipe, copies the body and runs a boolean on every mouse step just to choose Join or Cut
   (S09-05); clicking a model edge with Chain Selection walks every edge of the part for each edge
   of the chain: 0.19 s per chained edge on a 2,700-edge part, so about 8 s for a rounded rim of 40
   edges (S09-06).
5. Then: Change Parameters measures the volume of every step twice per change (S09-07); patterns
   copy the full geometry of each copy where moving a reference is enough (37 ms against 0.02 ms per
   copy) (S09-08); Neon Lights rewrites every body's outline colour after every rebuild, which throws
   away the 3D view's drawing caches (S09-09); the Lip dialog and Design Advice copy whole bodies
   they only look at (S09-10, S09-11).

None of the fixes changes what is built or what you see; each one names the tests that must stay
green and the number to measure.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 4.5 when the runs started), no GPU,
FreeCAD 1.1.4 AppImage headless (`.fission180-cache/freecad/squashfs-root/AppRun freecadcmd`).
Scripts: `.fission180-cache/quest-native/sweep/s09/measure.py`, `measure2.py`, `measure3.py`.
Times are medians (min..max) of 3 to 20 runs. Test parts:

- part A: 200 x 200 x 10 mm plate, 144 holes, edges filleted: **154 faces, 456 edges**;
- part B: 460 x 460 x 10 mm plate, 900 holes: **906 faces, 2,712 edges**.

| What (FreeCAD call as Fission uses it) | part A | part B |
|---|---|---|
| `shape.copy()` + `transformShape(m)` (full geometry copy) | 5.5 ms (5.2..5.8) | 37 ms (37..39) |
| `shape.transformed(m)` (same result, moved reference) | < 0.2 ms | 0.02 ms |
| `shape.copy(False)` (topology only) | 5.8 ms | not run |
| `bool(shape.Faces)` / `shape.countElement("Face") > 0` | 2.4 ms / 0.02 ms | |
| `obj.Shape` (fetch) / `obj.Shape.getElement("Edge7")` | | 4 µs / 185 µs |
| `obj.Shape.Faces` / `obj.Shape.Edges` (new list of new wrappers) | | 15 ms / 48 ms |
| `shape.Volume` / `shape.Area` | 15 ms / - | 0.10 s / 0.14 s |
| `shape.ancestorsOfType(edge, Part.Face)` per call | 0.26 ms | 1.56 ms (all 2,712 edges: 4.2 s) |
| one edge->faces map for all edges, built in Python | 30 ms | 0.19 s |
| `edge.distToShape(Part.Vertex(p))` per call | | 67 µs |
| `BoundBox` of all edges, once | | 20 ms |
| `face.tessellate(0.1)` of 400 faces (repeated call) | | 1.9 s (1.5..64.5; the 64.5 s first call does the fine meshing) |
| `pipe.chain`'s inner loop: one queued edge against all edges | | 0.194 s (0.193..0.210) |
| ends + lengths of all edges, once | | 0.087 s |
| 200k `matrix.multVec` + tuples / numpy + `tolist()` | 0.144 s / 0.311 s | |
| `obj.PropertiesList` / + `getTypeIdOfProperty` for each (Fillet, 20 props) | 4 µs / 29 µs | |

FreeCAD facts checked in this repository's sources (they explain why some Python lines cost):

- `obj.Shape` gives a new wrapper around a copy of the TopoShape (`src/Mod/Part/App/TopoShape.cpp:548-578`,
  `PropertyTopoShape.cpp:178-185`): cheap. `shape.Faces` / `shape.Edges` build a new list of new
  wrappers on every access (`TopoShapePyImp.cpp:2753-2760, 2786-2789`).
- `shape.ancestorsOfType(sub, type)` builds the edge->face map of the **whole** shape on every call
  (`TopoShapePyImp.cpp:945-947`).
- `face.tessellate(d)` runs `BRepMesh_IncrementalMesh` on the face at each call (`TopoShape.cpp:3650-3669`).
- `face.Surface` makes a new geometry object; a B-spline surface is copied (`TopoShapeFacePyImp.cpp:865-925`,
  `Geometry.cpp:5226-5229`).
- `shape.copy()` keeps the element map (`TopoShapeExpansion.cpp:3523-3543`); FreeCAD's own PartDesign
  patterns move copies without copying geometry (`src/Mod/PartDesign/App/FeatureTransformed.cpp:368`).
- `hashCode()` is the OCC shape hasher used by FreeCAD's maps (`TopoShapePyImp.cpp:1672-1681`,
  `ShapeMapHasher.h:41-47`), so hash buckets + `isSame` reproduce `ancestorsOfType` exactly.
- Coin notifies on every field write, even of the same value; Fission's own code says so
  (`fission180/neon_view.py:289-290`).

A pattern that repeats in the fixes below, called a **held-reference cache**: keep the `Shape`
object an answer was computed from; when the new `Shape` `isSame` the kept one, the answer is the
same. Holding the object keeps its OCC data alive, so (unlike `hashCode()` alone) an address can
never be reused for another shape.

## Findings, ranked by expected saving on the Quest

Paths are under `src/Mod/Fission180/fission180/` unless written in full.

### S09-01 Pattern of bodies: every copy bakes every copy (N^2 full-body copies per rebuild)

- **Where**: `pattern.py:2796-2814` (`BodyCopyFeature.execute`: `copies = _computed_copies(definition)`
  at 2802, then uses only `copies[obj.Index]`); `pattern.py:2906-2921` (`children = [_baked(c) for c in
  shape.childShapes()]` at 2916: bakes all N children); `pattern.py:2924-2932` (`_baked`: `shape.copy()`
  plus `transformShape(..., True)` when the child carries a placement). In the pattern step itself,
  `pattern.py:2859-2903` (`body_copy_shapes`): `local = shape.copy(); local.transformShape(..., True)`
  (2884-2885) for each copied body, used only for a Pattern on Path's centre (2888-2889;
  `all_placements` uses `tools`/`center` only for "path", `pattern.py:1604-1640`), and
  `copy = shape.copy(); copy.transformShape(whole, True)` (2900-2901): two full copies where one is the
  result. `pattern.py:2988` (`_match_copies`): `count = len(body_copy_shapes(feature))` makes every copy
  just to count them; it runs after **every** recompute for patterns whose quantity is a formula
  (`follow_counts`, `pattern.py:3003-3027`, from `timeline_ops.py:142`).
- **When**: per operation: every recompute that reaches a pattern of bodies (an edit before it, its
  dialog's preview, undo / redo).
- **Cost**: N copy bodies each bake all N children: N^2 deep copies per rebuild (2N^2 when the children
  carry a placement), plus 2 per copy and 2 per source in the pattern step. Measured deep copy of part
  B: 37 ms. N = 10: about 100 copies = 3.7 s; N = 20: about 400 = 15 s; after the fix N copies (0.37 s /
  0.74 s). Peak memory during each copy step: N baked bodies alive in the list, instead of 1.
- **Fix**: (1) `_computed_copies(definition, index)`: when the compound is up to date, bake only
  `children[index]` and return the count with it (the `Index >= count` and `None` checks in `execute`
  stay as they are). (2) `body_copy_shapes`: build `locals_` only when `kind == "path"`.
  (3) `copy = shape.transformed(whole.toMatrix(), True)` instead of `copy()` + `transformShape(..., True)`
  (one geometry copy instead of two). (4) `_match_copies`: count = 0 when every source is gone, else
  `len(moves) * len(sources)`, from the same `placements()` call (a path pattern that runs off its path
  still raises the same `PatternError`) but without making the copies.
- **Behaviour risk**: (1), (2), (4): none (same child, same transform, same count). (3): element names;
  `copy()` keeps the element map and `transformed()` goes through the same `makeElementTransform` as
  `transformShape`: expected identical, the golden models decide.
- **Test**: GUI `patterns_qa`, `components2_pattern`, `book_components_pattern`,
  `book_modifyc_pattern_quantity` (formula count), `fixpattern_*`, `surface4_pattern`,
  `book_library2_big_pattern`; golden models with body patterns (names unchanged). New headless check:
  count calls of `pattern._baked` during one recompute of a 10-copy pattern (100 -> 10) and time it with
  part B as the source.
- **Verdict (verifier): CONFIRMED, fix safe.** `pattern.py:2802` calls `_computed_copies(definition)` and
  `pattern.py:2916` bakes every child, so each of the N copy bodies (each linked to the step, so each recomputed
  after it) makes N deep copies: N^2. `_baked` is one copy per child here (the children come from
  `Part.makeCompound` of baked copies, `pattern.py:2759-2760`, identity placement). Measured again on part B:
  `copy()` 35.5 ms (34.1..39.8) and 38.1 ms (36.8..41.4); `copy()+transformShape(m, True)` 68-72 ms against
  `transformed(m, True)` 33-38 ms. Fix (3) checked: same element map (32 entries, equal dicts), same volume
  and box, identity placement, because `body_copy_shapes`' shapes come from `bodies.global_shape` (baked,
  identity placement). `_match_copies` runs only for patterns whose Quantity has a formula
  (`pattern.py:3015-3017`). For fix (4): the "every source gone" test must read `step is None or
  step.Shape.isNull()` (what `_source_shape` + `isNull` gives) without copying, and a path pattern still
  needs the copies' centre.

### S09-02 Boss root fillet: every new edge is compared with every body edge, and the edge list is rebuilt for each

- **Where**: `plastic_boss.py:562-600` (`_root_fillet`): `for edge in result.Edges` (569),
  `base.distToShape(Part.Vertex(mid))` (592), `for old in base.Edges:` (595) builds the list of all edges
  of the body again for each candidate, and `old.distToShape(...)` (596) for each of them.
- **When**: per operation: every recompute of a Boss step with a Root Radius (the rule gives one), so
  every preview of the Boss dialog and every recompute that reaches the boss.
- **Cost**: a genuinely new edge (the ones that get the fillet) lies on no old edge, so the inner loop
  runs over all of them. Part B: `base.Edges` 48 ms per build, `distToShape` 67 µs per call: about 0.23 s
  per new edge. With about 15 new root edges per boss with four ribs and 4 bosses (a guess from the
  geometry: root arcs plus three edges per rib), 60 to 80 candidates: 14 to 18 s per rebuild on part B,
  about 3 to 5 s on a 1,000-edge enclosure (guess, linear in the edge count).
- **Fix**: before the loop, `base_edges = base.Edges` and `boxes = [e.BoundBox for e in base_edges]`,
  each enlarged by 1e-3 mm (20 ms for 2,712 edges); in the loop call `old.distToShape` only for edges
  whose box contains `mid`. `base` is the mesh-free copy made at `plastic_boss.py:527`, so its boxes are
  computed from the geometry and enclose each edge: an edge within 1e-6 of `mid` always passes the box
  test, the answer `on_old` is the same.
- **Behaviour risk**: none while the boxes come from the mesh-free copy (as now); the 1e-3 margin covers
  edge tolerances.
- **Test**: GUI `plastic_boss`, `plastic_boss_face`, `plastic_boss_fastener`, `journey_plastic*`,
  `plastic_qa_tools`; compare the filleted edges (count and positions) before / after on those parts;
  time one Boss recompute on a body of 1,000+ edges.
- **Verdict (verifier): CONFIRMED, fix safe.** `plastic_boss.py:592-598` as described; `base.Edges` is
  evaluated once per candidate that passes the 1e-5 test. `base` is `base.copy()` (`plastic_boss.py:527`,
  copyMesh False) and nothing in `plastic_boss.py` meshes it. Checked: edge boxes of mesh-free shapes enlarged
  by 1e-3 hold all 41 sampled points of every edge (part A, and a box+sphere+cylinder fuse with B-spline
  intersection curves and seams: 0 outside); on a meshed shape with no margin 14 points fall outside, so the
  mesh-free condition matters. Measured `B.Edges` 48-51 ms. The number of candidates per Boss is a guess.

### S09-03 `ancestorsOfType` called once per edge: the whole body's edge->face map is rebuilt each time

- **Where**: `plastic_advice.py:610-647` (`knife_edges`: `for i, edge in enumerate(shape.Edges)` 616,
  `owners = shape.ancestorsOfType(edge, Part.Face)` 620); the same pattern in `plastic_lip.py:116-155`
  (`Rim._rim_face`: `planar_faces(edge)` (122-127) called again for every candidate rim face, 134-147),
  `plastic_lip.py:594` (`wall_lean`), `pattern.py:1875-1890` (`face_tool`, 1885: each edge of each
  picked face, on every recompute of a pattern of faces).
- **When**: `knife_edges`: per operation, each Design Advice check, which runs again after every recompute
  of a checked body while the analysis is shown (`plastic_advice.py:109-137`), dialog previews included.
  Lip: each Lip recompute and preview. Pattern of faces: each recompute.
- **Cost**: part B: 1.56 ms per call, 4.2 s for the 2,712 edges, against 0.19 s to build one edge->faces
  map in Python for all edges; part A 0.26 ms per call. Grows with edges^2.
- **Fix**: build the map once per shape: `for i, face in enumerate(faces): for e in face.Edges:
  buckets[e.hashCode()].append((e, i))`; find an edge's faces by its `hashCode()` and keep only entries
  that `isSame` it; one entry per face (as `ancestorsOfType` drops duplicates, `TopoShapePyImp.cpp:950-958`)
  in face order (the order `MapShapesAndAncestors` gives). Memoise `planar_faces` per edge in
  `Rim._rim_face`. In `knife_edges` also take each face's `Surface` once (today `_normal` makes it twice
  per edge). A core alternative, `ancestorsOfType` through the cached `TopoShape::findAncestorsShapes`
  (`TopoShapeExpansion.cpp:701-710`), would help every caller but is a FreeCAD patch.
- **Behaviour risk**: low; order and de-duplication must match (a seam edge has one face twice: one
  entry, as now).
- **Test**: GUI `plastic2_advice` (Results JSON identical), `plastic2_lip`, `plastic_qa_tools`, the
  faces-pattern cases of `patterns_qa`; unit test: the map gives exactly `ancestorsOfType` for every edge
  of parts A and B; time `knife_edges` on part B (4.2 s -> about 0.2 s).
- **Verdict (verifier): CONFIRMED, fix safe.** `TopoShapePyImp.cpp:945-947` builds
  `MapShapesAndAncestors` per call (dedup at 950-958 is by hash code). Measured 1.60 ms (1.50..1.75) and
  1.87 ms (1.64..2.38) per call on part B. The proposed map (hashCode buckets + `isSame`, one entry per face
  index, face order) gave exactly `ancestorsOfType`'s faces in the same order for every edge of part A (456),
  a fuse with seams and B-spline edges (27) and a cylinder (3): 0 mismatches. Keep one difference out: today a
  missing edge raises (`FindFromKey`); the map should raise too (face_tool relies on the exception path).

### S09-04 Pattern dialog: every arrow-drag step re-meshes the highlight, rebuilds the timeline list and copies the body

- **Where**: `pattern_ui.py:1970-1990` (`_dragged` -> `_changed`), `2017-2027` (`_changed` calls
  `_refresh()` at once, then `schedule()`), `2193-2213` (`_refresh` -> `_titles()` -> 
  `timeline_ops.timeline(doc)`, 2244-2252, a walk of every step, `timeline_ops.py:908-953`; then
  `_show_marks()`), `2254-2300` (`_show_marks` -> `pattern.objects_center` at 2289 ->
  `pattern.py:2280` `step.Shape.copy()` for a picked body -> `marks.show`), `144-187` (`Marks.show`:
  `removeAllChildren()` then `face.tessellate(0.1)` of every lit face, Python index lists, new Coin
  nodes). Up to 400 faces of a picked body are lit (`MAX_LIT_FACES`, 2304). `on_drag` fires at each 30 ms
  poll and mouse move while the value changes (`taskui.py:1295, 1482-1483`). After the debounce,
  `_recompute` runs `_refresh()` again and `_update_dots()` (1861-1882: `objects_center` twice, two more
  body copies, a new `SoSphere` per copy).
- **When**: per event: each drag step and each typed value; again at each preview.
- **Cost**: `Marks.show` re-meshing measured on part B: 400 faces at 0.1 mm = 1.9 s median (1.5..64.5);
  body copy for the arrow position 37 ms (part B) per `objects_center` call, up to 2 per step and 3 more
  per preview; the timeline walk: not timed (guess: tens of ms on a 200-step design).
- **Fix**: (a) `Marks`: keep a key of what is drawn (each lit face's owner, element and held shape, the
  reference lines) and return at once when it is the same; cache each face's points / index lists while
  holding the face. (b) `_titles`: cache for the dialog, cleared when the objects or references change or
  when `_apply` makes a new step. (c) `objects_center`: memoise per (objects, base) with a held-reference
  check, used by `_show_marks`, `_update_dots`, `_make_handles`, `_size_along`. A distance or angle drag
  then does no geometry work besides the preview itself.
- **Behaviour risk**: none if every input is in the keys (the lit-faces cache is already keyed on shape
  hashes, 2316, 2324; use held references so a hash is never reused).
- **Test**: GUI `patterns_qa`, `fixpattern_rect`, `fixpattern_circ`, `fixpattern_path`, `fixpattern_mirror`,
  `patterns_params`, `book_sketch_b_pattern`, `components2_pattern`; count `Marks.show` rebuilds during a
  30-step drag (30 -> 1) and the time per drag step with part B picked as a body.
- **Verdict (verifier): CONFIRMED, fix safe** (with complete keys). `pattern_ui.py:2017-2027` calls
  `_refresh()` synchronously per `on_drag` (30 ms poll, `taskui.py:1295, 1482-1483`); `Marks.show`
  re-tessellates every lit face. Measured again: 400 faces of part B, `tessellate(0.1)` again 1.42 s
  (1.25..1.43), first time 63 s. `_size()` and the lines depend only on the base and the references, so the
  key stays the same during a value drag. Correction: `_update_dots`' two `objects_center` calls run only with
  Suppression checked (`pattern_ui.py:1866`), and `objects_center` copies only when a body is picked.

### S09-05 Pipe dialog: every drag step sweeps the pipe, copies the body and runs a boolean (not debounced)

- **Where**: `pipe_ui.py:877-911` (`_distance_dragged` / `_size_dragged` -> `_changed`), `690-696`
  (`_changed` calls `_auto_operation()` at once, before `schedule()`), `676-688` (`pipe.tool_shape`: the
  sweep, `pipe.py:800-812, 452-469`, then `primitives.auto_operation(self._base_shape(), tool)`),
  `primitives.py:363-372` (`tip.Shape.copy()`: the whole body) and `322-338`
  (`base_shape.common(tool).Volume`, `distToShape`). The debounced preview builds the tool again:
  `pipe.py:617` (`build` -> `tool_shape` for Join) and the `hidden_work_body` lambda (`pipe_ui.py:767`).
- **When**: per event: each drag step of the ball or the size arrow (30 ms polls), each typed value.
- **Cost**: per mouse step one sweep, one full body copy (37 ms on part B), one boolean `common` with the
  body and its volume (part B's `Volume` alone: 0.10 s). Sweep 10 measured the same pattern for Box: about
  0.1 s per step on a 486-face part (S10-01).
- **Fix**: call `_auto_operation()` from `_recompute`, just before `_apply`, instead of from `_changed`:
  every build sees the same options, only the intermediate drag steps skip it. Memoise
  `tool_shape(path, options)` for the dialog (key: path references, options, held source shapes) so
  `build()` and `hidden_work_body` reuse the same solid; cache `_base_shape()` per (body, target) with a
  held-reference check.
- **Behaviour risk**: the Operation box changes at the preview instead of during the drag (what is built
  is the same); check what `primitives_qa_pipe` expects about the moment the box changes.
- **Test**: GUI `primitives_pipe`, `primitives_qa_pipe`, `primitives_qa_paths`, `limits_primitives`; count
  `tool_shape` calls during a 30-step drag (>= 30 -> number of previews).
- **Verdict (verifier): CONFIRMED cost; fix NOT safe as written.** `pipe_ui.py:690-696` runs
  `_auto_operation()` (sweep + `primitives.base_shape` copy + `common().Volume`) on every drag poll. But
  `_accept_now` (`pipe_ui.py:936-939`) calls `_apply()` directly when a change is still pending: moved into
  `_recompute` only, a value typed or dragged and then OK before the debounce fires would build with the old
  Operation. Put the call at the top of `_apply()` (both callers) instead.

### S09-06 Chain picks walk every edge of the part for each chained edge

- **Where**: `pipe.py:109-130` (`chain`: for each queued edge, every edge; `_ends` evaluates 4 points /
  tangents of both edges and `other.Length` for each pair), called for every seed at each pick
  (`pipe.expand`, `pipe.py:133-144`, from `pipe_ui.py:583`) and again when a pick is dropped
  (`pipe_ui.py:566-575`); `plastic_lip.py:409-445` (`tangent_chain`, same pattern, from
  `plastic_lip_ui.py:382`); `plastic_lip.py:387-406` (`inner_loop`: `shape.Edges` rebuilt for every inner
  edge, 400); `pipe_ui.py:529-557` (`_base_edge`: `base.Shape`, `getElement` and an edge copy for each
  candidate, 542-544); `plastic_lip_ui.py:696-734` (`_nearest`, `_within`: `distToShape` per edge, three
  per edge in `_within`).
- **When**: per event: a click on a model edge with Chain Selection on (the default), a click on a rim
  face, a click on the pipe's own edge.
- **Cost**: part B: one queued edge against all edges 0.194 s; all edges' ends and lengths once 0.087 s.
  A 40-edge tangent loop (a rounded rim): about 7.8 s per click, repeated for every earlier seed at the
  next click. `inner_loop`: 48 ms (the edge list) per inner edge. `_within`: 3 x 67 µs x 2,712 = 0.55 s per
  fallback pick.
- **Fix**: per shape, compute every edge's two (point, unit tangent) and its length once; index the ends
  in a dict keyed by coordinates rounded to the join tolerance, looking in the neighbouring cells too, so
  a queued edge only tests edges that share an end, with the same tolerance tests as now. `inner_loop`:
  one `shape.Edges` list, hash buckets + `isSame`. `pipe.expand`: cache each seed's chain for the dialog.
  `_within` / `_nearest`: box prefilter as in S09-02.
- **Behaviour risk**: the neighbour-cell lookup must include adjacent cells so no pair within the
  tolerance is missed; then the chain is the same set (sorted as now).
- **Test**: GUI `primitives_pipe`, `primitives_qa_paths`, `primitives_qa_pipe`, `plastic2_lip`; unit test
  comparing old and new `chain` / `tangent_chain` for every edge of part A; time a chain pick on part B.
- **Verdict (verifier): CONFIRMED; fix safe only with one correction.** `pipe.py:109-130`,
  `plastic_lip.py:387-445` as described (`_tangent_joined` evaluates both edges' ends on every pair).
  Correction to the risk line: `pipe.chain` does **not** sort, it returns the discovery order with `sub` first
  (its docstring; `ordered_path` starts from the first edge). The spatial index must visit candidates in
  ascending index j and keep `found` in discovery order; only `tangent_chain` sorts. Also `_within`
  short-circuits (`all(...)`): about one `distToShape` per non-matching edge, so ~0.2 s per fallback pick on
  part B, not 0.55 s.

### S09-07 Change Parameters measures every step's volume twice per change

- **Where**: `parameters.py:1453-1503` (`change_checked`: `broken_problems(doc)` before, 1462, and after,
  1486), `1162-1180` (every object), `1284-1287` (`shape.Volume` of every PartDesign solid step); also
  `signs_of` (1183-1192) and `_sketch_shots` (1317-1331, every sketch) per change.
- **When**: per operation: each value typed in Change Parameters (and the AI tools that use
  `change_checked`).
- **Cost**: `Volume` integrates the step's whole solid (each step's Shape is the body at that step):
  15 ms on part A, 0.10 s on part B. A 40-step body of a few hundred faces: 80 integrations, about 2 s per
  change (guess, scaled from the two parts), on top of the recompute itself.
- **Fix** (same answers): make the empty test lazy in `change_checked`: in the "before" pass keep each
  step's `Shape` instead of its volume; in the "after" pass, a step whose shape `isSame` the kept one has
  the same empty state, so no fresh problem can come from it: skip both volumes; otherwise compute the
  after volume, and the before volume (from the kept shape) only when the after one is empty.
  `broken_problems` / `broken_steps` stay eager for their other callers.
- **Behaviour risk**: none; the kept shapes hold their data during the change (also what makes `isSame`
  safe).
- **Test**: GUI `book_params_dialog`, `book_params_drone`, `book_params_fields`, `book_params_sketch`,
  `book_params_units`; headless `parameters_check`; unit `test_parameters_freecad`; count `Volume` calls
  per change (2N -> the steps that changed).
- **Verdict (verifier): CONFIRMED, fix safe.** `parameters.py:1462` and `1486` run `broken_problems`
  before and after; `1284-1287` integrates `Volume` for each PartDesign solid step (measured 95-97 ms on
  part B). The lazy form must keep `_problems`' control flow: the empty test is only reached when no earlier
  problem returned (`1270`, state `Invalid`/`Error` at `1271-1282`), so keep a shape only for steps whose
  before-pass reached the volume test. Saving: the before-volumes, and after-volumes of steps not recomputed
  (steps after the changed one get new shapes, so their after-volume stays).

### S09-08 Pattern copies made with full geometry copies where a moved shape is enough

- **Where**: `pattern.py:1643-1649` (`_moved`: `shape.copy()` then `transformShape`; used for every copy of
  every tool by `apply_tools` 1855-1859, `_adjusted`, `_surface_join`, `repeat_splits`); `pattern.py:1837-1842`
  (`combine`: `result = base_shape.copy()` although `fuse` / `cut` return new shapes); `pattern.py:1368-1384`
  (`execute`: `base.Shape` fetched up to five times, `_is_open` builds the face list only to test it,
  1420-1422; in a light preview `obj.Shape = base.Shape.copy()` at each execute, 1383); `pattern.py:1831`
  (`_heavy_build` builds every tool's face list); `pattern_adjust.py:185-191` (`_move_shape`), `240`
  (`apply_adjusted`), `374-375` (`follower_result`); `pattern.py:2300-2306` (`to_global_shape`);
  `pattern_ui.py:100-115` (`_local`, `_global`). FreeCAD's own PartDesign pattern moves its copies
  without copying geometry (`FeatureTransformed.cpp:368`).
- **When**: per operation: each recompute of a Fission pattern / mirror / Adjust follower; in a light
  preview, each preview.
- **Cost**: per copy, part A 5.5 ms -> < 0.2 ms, part B 37 ms -> 0.02 ms (same volume, area and box
  checked); `bool(shape.Faces)` 2.4 ms (part A) -> `countElement` 0.02 ms. Memory: each copy holds its own
  geometry until the boolean ends (25 copies of a knurl groove = 25 geometry copies).
- **Fix**: `_moved`, `_move_shape`, `to_global_shape`, `_local`, `_global`: `shape.transformed(matrix)`
  (copy=False, the same default as `transformShape`); `combine` / `apply_adjusted`: no leading copy when
  there are adds or cuts (keep it for the no-change branch); `execute`: one `shape = base.Shape`;
  `_is_open`: `countElement("Face") > 0 and countElement("Solid") == 0`.
- **Behaviour risk**: the copies then share geometry, as FreeCAD's own patterns do; element names go
  through the same `makeElementTransform`: expected identical, the golden models decide. Keep
  `base.Shape.copy()` where a shape is assigned to `obj.Shape` (light mode) unless the golden models
  show the same names without it.
- **Test**: GUI `patterns_qa`, `modify2_pattern_adjust`, `modify2_pattern_path`, `fixpattern_*`,
  `surface4_pattern`; headless `pattern_benchmark` (time before / after); golden models.
- **Verdict (verifier): CONFIRMED waste; fix NOT safe as written.** The copies are real
  (`pattern.py:1643-1649`, `1842`; `pattern_adjust.py:189-190, 240`). But `combine` and `apply_adjusted`
  refine with `removeSplitter()` right after the boolean, and this repository documents that in FreeCAD 1.1.4
  `removeSplitter()` on a boolean result can change the shapes it was made from
  (`docs/fission180/parity/plastic.md:216-220`, `plastic_boss.py:525-527`, `plastic_rest.py:143-145`).
  `base_shape` here is `base.Shape`, which shares its OCC data with the base step's stored shape: dropping
  `result = base_shape.copy()` could corrupt the previous step. Keep that copy (and `apply_adjusted`'s). The
  `_moved` / `_move_shape` / `to_global_shape` / `_local` / `_global` change to `transformed(m)` keeps the
  same location semantics (checked) and matches FreeCAD's own `FeatureTransformed.cpp:355-368`; wave 2
  should still check base and result volumes before/after on refined patterns (9 quick probes here did not
  reproduce the documented change, so it stays unproven either way). Revised saving: the N tool copies only
  (small for a hole, large for a B-spline knurl), not the base copy.

### S09-09 Neon Lights: after every recompute, every body's outline is rewritten and its scene searched twice

- **Where**: `neon_view.py:510-524` (`slotRecomputedDocument`, `slotActivateDocument` -> `apply_document`),
  `399-410` (every object of the document), `130-152` (`_groups`: two `SoSearchAction` over each view
  provider's whole scene; `_object_root_type()` looked up each time), `213-226` (`_apply_outline` writes
  `diffuseColor`, `emissiveColor` and `setOverride` every time), `311-327` (`_apply_hologram` writes five
  fields every time). `_set_colour` ("only when it changes (a write makes Coin draw again)",
  `neon_view.py:289-296`) is used only for the glow.
- **When**: per operation while Neon Lights is on: every recompute (each dialog preview too) and each
  document activation.
- **Cost**: per Part feature or body: 2 scene searches and at least 2 field writes (7 with Hologram), so
  every body's render cache is thrown away after any recompute and the next frame re-traverses and
  re-caches every body, not only the changed one. Not timed (needs the GUI); count: 50 features -> 100+
  Coin notifications per recompute. Guess: costs most through gl4es, which emulates Coin's display-list
  caches.
- **Fix**: write outline and hologram colours and transparency only when they differ (`_set_colour`; the
  transparency test `_apply_glow` already does at 283-284); look up `_object_root_type()` once per pass.
  Optional, with care: keep the found "Edge" / "FlatRoot" groups per view provider (they are made once in
  `attach`) to skip the searches.
- **Behaviour risk**: none for the guarded writes (the fields end with the same values).
- **Test**: GUI `neon_outlines`, `neon_bodies`, `neon_effects`, `neon_glow_speed` (its frame budget),
  `neon_switch`, `neon_scene`; count notifications with an `SoNodeSensor` on each body's root per
  recompute (all bodies -> the changed ones).
- **Verdict (verifier): CONFIRMED, fix safe.** `neon_view.py:224-226` and `322-327` write fields with
  no guard on every `slotRecomputedDocument` / `slotActivateDocument` (`510-524`); `_set_colour`
  (`289-296`) is the file's own guarded write. `setOverride` does not notify in Coin (it only flips a flag),
  so the count is two notifications per outline group (diffuse, emissive) and five per hologram. Not timed.

### S09-10 Lip dialog: each preview rebuilds the rim several times, each time from a full copy of the body

- **Where**: `plastic_lip_ui.py:434-447` (`_recompute`): `_apply` -> `plastic_lip.update` -> `rim_of_names`
  (`plastic_lip.py:558-563`: `global_shape` copy + `Rim`); the preview recompute -> `LipFeature.execute`
  -> `build_own` (`rim_of` -> `picked_edges`, `global_shape` at 540; `apply(bodies.global_shape(base))` at
  696) and the groove follower (`rim_of` again, `baked` + copies at 787-799); then `_refresh_picks` ->
  `_edges` (`plastic_lip_ui.py:404-411`: a full `global_shape` copy only to draw the picked edges) and
  `_make_arrows` -> `rim_of` (530). Each `Rim` runs `ancestorsOfType` per edge (S09-03).
- **When**: per event: each preview of the Lip dialog after a typed or dragged value.
- **Cost**: about 6 full body copies (37 ms each on part B) and 4 `Rim` builds per preview; the 2 copies
  and 2 `Rim`s on the dialog side (about 0.1 to 0.3 s on part B, guess) are avoidable.
- **Fix**: `_edges()`: take the picked edges with `self.source.Shape.getElement(n)` and move each with the
  same placements `bodies.global_shape` bakes in (`bodies.py:332-366`), in the same order; keep one `Rim`
  per (source, names, held shape) for the dialog (update's checks, the arrows). The step's own execute
  keeps building its `Rim`.
- **Behaviour risk**: the per-edge transform must apply the same matrices as `global_shape` so the drawn
  edges are where they are now.
- **Test**: GUI `plastic2_lip`, `journey_plastic`, `journey_plastic_rule`, `plastic_qa_tools`.
- **Verdict (verifier): CONFIRMED, fix safe.** `plastic_lip_ui.py:434-447` then
  `plastic_lip.py:917-941` (`rim_of_names`, and `rim_of` + `find_mate` when the mate is looked for again),
  `685-696`, `776-799`, `plastic_lip_ui.py:404-411`, `523-530`. A simpler, surely identical variant of the
  `_edges` fix: keep one `global_shape(self.source)` per held `source.Shape` for the dialog.

### S09-11 Design Advice: whole-body volume and area on every Undo / Redo and every show; full re-mesh to recolour

- **Where**: `plastic_advice_ui.py:99-111` (`_after_undo` -> `out_of_date` for every analysis),
  `163-170` (eye toggled -> `out_of_date`), `plastic_advice.py:162-172` (`signature`: `shape.Volume` and
  `shape.Area` of every checked body), `191-200`; `plastic_advice_ui.py:199-257` (`redraw`: `face_mesh`
  of every face of every body on each Results / Display change; `_display_changed` 488-494 redraws the same
  results); `plastic_advice.py:288` + `352-367` (`measure` passes a private `global_shape` copy that
  `premeshed` copies again), `382`, `398`, `502-503` (`shape.Faces` built four times per check).
- **When**: per event (Undo / Redo of anything in a design with a Design Advice, the eye, Issues /
  Thickness) and per check.
- **Cost**: part B: `Volume` 0.10 s + `Area` 0.14 s per checked body at each Undo / Redo; one extra deep
  copy (37 ms) and three extra face lists (45 ms) per check; full re-meshing to change the colours.
- **Fix**: at the end of `execute`, keep the checked bodies' shapes (held references); `out_of_date`
  returns False at once when every body's current `Shape` `isSame` its kept one (same volume, area and
  face count, so the signature matches) and computes the signature otherwise. `premeshed(shape,
  tolerance, private=True)` skips its copy when `measure` hands it the private copy. One face list per
  check, passed to `Rays`. Keep the last redraw's per-face meshes (key: held body shape, tolerance,
  split) and only recolour on a Display switch.
- **Behaviour risk**: none for the `isSame` shortcut (it skips work only when the answer is known); the
  mesh cache is dropped when the body's shape changes.
- **Test**: GUI `plastic2_advice` (including its undo cases), `plastic2_qa`, `journey_plastic*`.
- **Verdict (verifier): CONFIRMED, fix safe.** `plastic_advice_ui.py:99-111`, `163-170`;
  `plastic_advice.py:162-172`; measured Volume 95-97 ms + Area 128-149 ms on part B. `measure` hands
  `premeshed` a private copy (`bodies.global_shape` copies, `bodies.py:332-366`), so `private=True` is safe.
  Belt and braces for the held references: keep them together with the `CheckedShapes` text they were taken
  with and use the shortcut only while `obj.CheckedShapes` still equals it (an Undo can restore that property).

### S09-12 Picks keeper redoes each picked element's record after every recompute, even when nothing it reads changed

- **Where**: `picks.py:171-180` (`slotRecomputedObject` -> `remember` for every recomputed step),
  `120-130` (`_picks` computed twice per property; `_lost` -> `curves._exists`, one `getElement` per pick,
  `curves.py:517-522`; then `curves.remember`: `getElement` + `_record` (curve, length, centre) per pick,
  `curves.py:420-458`).
- **When**: per operation: every recompute of a body step with picks (fillet, chamfer, shell, hole...),
  every preview step of its own dialog too (dragging a fillet radius recomputes the fillet, not its base).
- **Cost**: `getElement` 185 µs (part B), twice per pick, plus `_record`: a 40-edge fillet about 15 ms +
  records (guess 10 to 30 ms) per recompute on part B.
- **Fix**: compute `_picks` once per property; skip the whole `remember` when the link values and every
  linked object's `Shape` (held reference, `isSame`) are the same as at this step's last `remember`: the
  JSON would be identical and is not written anyway (`curves.py:454-455`).
- **Behaviour risk**: none (skips only with identical inputs).
- **Test**: GUI `gaps_picks_kept`, `fixpattern_*`, fillet / chamfer scenarios that edit an earlier step;
  count `remember` runs during a 30-step fillet radius drag.
- **Verdict (verifier): CONFIRMED, fix safe; saving small.** `picks.py:127-128` computes `_picks` twice
  and `_lost` fetches `obj.Shape` per pick (a new wrapper each time, so each `getElement` rebuilds the element
  index); `curves.remember` writes only on change (`curves.py:454-455`). Comparing the current `PICKS` text
  with the one last written costs nothing and makes the skip exact.

### S09-13 Small per-pick loops that recompute the same geometry for every candidate

- `pickpanel.py:150-165` (`match_face`): `item.Area` (twice) and `item.CenterOfMass` of the picked face
  for every face of the base: compute once.
- `pattern.py:781-811` (`twin_element`): `element.Surface.TypeId` / `element.Curve.TypeId` made again for
  every candidate (a B-spline surface is copied each time): compute once.
- `pattern.py:354-372` (`native_axis_ref`): `face.Edges` rebuilt for every circular edge: once.
- `pattern.py:2309-2328` (`faces_made_by`): `shape.Faces` built twice; each tool's `BoundBox` recomputed
  for every face: once each.
- `pattern_ui.py:87-97` with `1690-1692` (`_same_edge` in `_base_ref`): the picked edge's curve, length and
  vertices recomputed for every candidate: once.
- `pattern_progress.py:147-159`: the label text is set every 50 to 100 ms even when the whole seconds shown
  did not change: set it only when they do.
- **When**: per event (picks), per operation (patterns of faces, a heavy build). **Cost**: tens of ms to
  about 0.5 s per pick on big parts (guess from the measured list builds and GProp costs). **Risk**: none
  (pure hoists). **Test**: `patterns_qa`, `fixpattern_*`, the Shell / Draft scenarios (pickpanel users).
- **Verdict (verifier): CONFIRMED except the progress label (negligible).** The hoists are real
  (`pickpanel.py:159-164`, `pattern.py:795-797`, `362-365`, `2317-2324`, `pattern_ui.py:87-97`). Keep the
  exception behaviour: in `twin_element` a failing `element.Surface` today skips every candidate (returns
  None), so a hoisted lookup must return None on error. `pattern_progress.py:83-87`: Qt's `QLabel::setText`
  already returns when the text is unchanged (from Qt's source, not checked here), so that part saves next
  to nothing.

### S09-14 Orbit about a pivot: every mouse move searches all open designs for the view and reads two preferences

- **Where**: `orbit_ui.py:587-593` (`_moved` -> `_view_for` at each move), `410-428` (`_view_for`:
  `listDocuments`, `mdiViewsOfType` per design, viewport and shiboken checks per view), `346-354`
  (`turn_about_pivot` -> `_sensitivity()` and `mode()`, a `ParamGet` each, per move).
- **When**: per event: each mouse or VR-pointer move during Shift + middle drag with an orbit centre set.
- **Cost**: small per move (guess 0.05 to 0.3 ms) but on the event path of every orbit step.
- **Fix**: when `press.turning` starts, resolve the view, the mode and the degrees per pixel once and keep
  them in `_Press`.
- **Behaviour risk**: none (the view and these preferences cannot change during a drag).
- **Test**: GUI `navigation_orbit`; unit `test_orbit`.
- **Verdict (verifier): CONFIRMED, fix safe; tiny.** `orbit_ui.py:587-593` -> `_view_for` builds the
  list of every design's views before testing (`410-428`) and `turn_about_pivot` reads two parameters per move
  (`346-354`).

### S09-15 Opacity sync walks every object of the design after each recompute, undo and redo

- **Where**: `bodies_gui.py:294-318` (`sync` -> `opacity.apply`, 307), `opacity.py:199-202` (`_meshes`: a
  Python filter over `doc.Objects`), `205-226` (`apply`).
- **When**: per operation: every recompute, undo and redo (`bodies_gui._run`).
- **Cost**: one Python pass over all objects; on the 6,000-object robot design the code mentions
  (`bodies.py:52-60`) a guess of 5 to 10 ms per sync.
- **Fix**: `_meshes`: `doc.findObjects("Mesh::Feature")` filtered with `mesh.is_mesh` (same objects, same
  order), as `components.of_type` does for parts and bodies (`components.py:78-89`).
- **Behaviour risk**: none. **Test**: `browser_opacity_hover`, `test_opacity_core`, the mesh scenarios.
- **Verdict (verifier): CONFIRMED, fix safe; tiny.** `Document::findObjects` tests `isDerivedFrom`
  in `objectArray` order (`src/App/Document.cpp:3710-3711`), so `findObjects("Mesh::Feature")` also returns
  `Mesh::FeaturePython` (both in `mesh.MESH_TYPES`) in the same order.

### S09-16 Settle after each recompute scans the design twice for patterns of bodies

- **Where**: `timeline_ops.py:124-153` (`settle` -> `_resolve_patterns`, `_follow_counts`),
  `pattern.py:2630-2651` (`resolve_sources`: `[o for o in doc.Objects if is_body_pattern(o)]`, 2634),
  `pattern.py:3003-3027` (`follow_counts`: `list(doc.Objects)` again, 3010).
- **When**: per operation: every recompute that settles.
- **Cost**: two Python passes over all objects per recompute (guess 5 to 15 ms on the 6,000-object design).
- **Fix**: one `doc.findObjects("Part::FeaturePython")` then `is_body_pattern` (its exact `TypeId` test
  stays), shared by both.
- **Behaviour risk**: none. **Test**: `patterns_qa`, `book_modifyc_pattern_quantity`, `components2_pattern`.
- **Verdict (verifier): CONFIRMED, fix safe; small.** `pattern.py:2634` and `3010`;
  `is_body_pattern` already tests `TypeId == "Part::FeaturePython"` exactly (`pattern.py:2399, 2431-2437`).

### S09-17 Parameters: small repeated work on activation, keystrokes and dialog reloads

- `parameters.py:545-549` with `526-535`: every document activation (a tab switch) walks every object to
  find sketches: `doc.findObjects("Sketcher::SketchObject")` (+ the exact `TypeId` test) and read
  `sketch.State` (512) only when a `.Constraints` formula is found.
- `parameters_complete.py:141-154, 248-257`: each keystroke in a value box with the name list calls
  `parameters.user_names`, which also works out every parameter's kind and the design unit; only the names
  are used: `parameters._in_group(doc, (GROUP, DERIVED_GROUP))`.
- `parameters.py:671, 679, 686`: `read()` calls `kinds()` (which calls `user_names` again) up to three
  times: once.
- `parameters_ui.py:353-363, 366, 424`: `reload` calls `user_rows` twice; `parameters.py:884-899`
  (`_props_of`): `prop in obj.PropertiesList` per listed property (36 for a Chamfer sets step): one `set`.
- **When**: per event (activation, keystroke), per operation (dialog reload). **Cost**: sub-ms to tens of ms
  (`PropertiesList` 4 µs, with types 29 µs measured; activation on a 6,000-object design guess 5 to 10 ms).
  **Risk**: none. **Test**: `book_params_*`, `test_parameters_core`, `test_parameters_freecad`,
  `test_parameters_read`, `parameters_check`.
- **Verdict (verifier): CONFIRMED, fix safe; tiny.** In `fix_constraint_paths` the `State` read must
  stay before the first `setExpression` (it is what tells whether the sketch was touched before).

### S09-18 Snap Fit, Lip, Boss and Pipe steps copy or fetch whole bodies they do not need

- `plastic_snap.py:553-556` (`build_hooks`): a full global copy of the body is made before testing
  `options["hook"]`, then another copy is returned when the hook is off: test first.
- `plastic_snap.py:664-673` and `plastic_lip.py:790-799` (the followers): `baked()` then
  `transformShape(..., True)`, then `result.copy()` + `transformShape(..., True)`: one copying transform
  each (as S09-01 (3)).
- `plastic_boss.py:735-748` (`find_participants` -> `body_hits`, 726): `global_shape` of every candidate
  body for each of the two sides: once per body.
- `pipe.py:502-529` (`PipeFeature.execute`): `base.Shape` fetched up to six times, `result.Solids` built
  three times: once each.
- **When**: per operation. **Cost**: one to three full copies per recompute (37 ms each on part B) and the
  memory they hold. **Risk**: none for the reordering and single fetches; the merged copies as S09-01 (3)
  (golden models). **Test**: `plastic2_snap`, `plastic2_snap_options`, `plastic2_lip`, `plastic_boss*`,
  `primitives_pipe`.
- **Verdict (verifier): CONFIRMED (snap hook-off copy, boss `global_shape` per side); one fix needs care;
  the pipe part is negligible.** Checked: `shape.transformed(Q, True)` on a shape that carries a Placement gives
  the same global geometry and element map as `bodies.baked(shape)` + `transformShape(Q, True)` but keeps the
  shape's own Placement (baked gives identity). Assigned to a feature's `Shape`, that placement becomes the
  feature's (the trap in `MEMORY.md`, "A PartDesign primitive keeps its placement..."). So the followers'
  merged copy must reset the wrapper's Placement first, or keep `baked`. `pipe.py:504-529`: extra
  `base.Shape` fetches are 4 µs each and `Solids` lists of one element: not worth a change.

## Looked at, nothing worth changing

- `pointer.py`: dictionary lookups on the VR pointer path, already minimal.
- `orbit.py`, `origin_look.py`, `neon_view_core.py`, `neon_style.py`, `opacity_core.py`, `pattern_core.py`,
  `plastic_core.py`, `plastic_lip_core.py`, `plastic_snap_core.py`, `plastic_boss_core.py`,
  `notices_core.py`, `parameters_core.py`: pure maths and data on small inputs.
- `pattern_light.Ghosts.show`: per-point `multVec` in Python; measured 200k points 0.144 s against 0.311 s
  with numpy + `tolist()` (pivy needs Python lists): no win, leave it.
- `plastic_advice_core.RayGrid`: already vectorised with numpy.
- `pattern_worker.py` / `pattern_progress.build_outside`: the separate FreeCAD process is there to give
  back the kernel's memory (830 MB for the knurl); whether Android can start it is a W3 / W6 porting
  question, not an efficiency fix.
- `PropertiesList` / `getTypeIdOfProperty` loops (`picks._link_props`, `opacity._managed`): 4 to 29 µs per
  object measured; not worth changing.
- `preferences_ui.py`, `plastic_rules_ui.py`, `opacity_ui.py`, `offset_type.py`, `planes_aside.py`:
  dialog or command time only.
- `neon_view._GuiObserver` / `_later`: already one timer per document.
- `parameters_complete.install`: one `focusChanged` connection, no app-wide event filter.

## Patterns for wave 2 (seen across this chunk)

1. `x = shape.copy(); x.transformShape(m)` -> `x = shape.transformed(m)` (or `transformed(m, True)` when a
   baked copy is wanted): one copy or none instead of one or two.
2. Never `bool(shape.Faces)` / `len(shape.Faces)` to count: `shape.countElement("Face")`.
3. Never `ancestorsOfType` in a loop over edges; never rebuild `shape.Edges` / `shape.Faces` inside a loop.
4. Heavy geometry belongs in the debounced `_recompute`, never in `_changed` (which runs per mouse step).
5. Held-reference caches (`isSame` against a kept `Shape`) instead of recomputing measures of unchanged
   shapes.

## Files read

All 47 files of chunk 9 (`.fission180-cache/quest-native/sweep/chunks.json`, entry n = 9), each opened, its
structure skimmed and every function that runs often read closely:

`neon_style.py`, `neon_view.py`, `neon_view_core.py`, `notices_core.py`, `offset_type.py`, `opacity.py`,
`opacity_core.py`, `opacity_ui.py`, `orbit.py`, `orbit_ui.py`, `origin_look.py`, `parameters.py`,
`parameters_complete.py`, `parameters_core.py`, `parameters_ui.py`, `pattern.py`, `pattern_adjust.py`,
`pattern_core.py`, `pattern_light.py`, `pattern_progress.py`, `pattern_ui.py`, `pattern_worker.py`,
`pickpanel.py`, `picks.py`, `pipe.py`, `pipe_ui.py`, `planes_aside.py`, `plastic.py`, `plastic_advice.py`,
`plastic_advice_core.py`, `plastic_advice_ui.py`, `plastic_boss.py`, `plastic_boss_core.py`,
`plastic_boss_fastener.py`, `plastic_boss_ui.py`, `plastic_core.py`, `plastic_lip.py`, `plastic_lip_core.py`,
`plastic_lip_ui.py`, `plastic_rest.py`, `plastic_rest_ui.py`, `plastic_rules_ui.py`, `plastic_snap.py`,
`plastic_snap_core.py`, `plastic_snap_ui.py`, `pointer.py`, `preferences_ui.py` (all under
`src/Mod/Fission180/fission180/`).

Also consulted for evidence (not part of the chunk): `fission180/components.py`, `bodies.py`,
`bodies_gui.py`, `curves.py`, `mesh.py`, `primitives.py`, `taskui.py`, `timeline_ops.py`, `profile_pick.py`,
`theme.py`, `neon_settings.py`, `preview.py`, `handles3d.py` (poll intervals); FreeCAD sources
`src/Mod/Part/App/TopoShape.cpp`, `TopoShapePyImp.cpp`, `TopoShapeFacePyImp.cpp`, `TopoShapeExpansion.cpp`,
`PropertyTopoShape.cpp`, `Geometry.cpp`, `ShapeMapHasher.h`, `TopoShape.pyi`,
`src/Mod/PartDesign/App/FeatureTransformed.cpp`; `docs/fission180/quest-native/efficiency/sweep-10.md`
(S10-01, for the Box drag comparison).

## Verification (2026-12-14)

Adversarial check of this report by a second agent (wave 1). No source file changed, no git command run.
Scratch scripts: `.fission180-cache/quest-native/sweep/s09v/` (`verify.py`, `verify2.py`, `splitter.py`,
`located.py`, `verdicts.py`).

**In plain words.** The slow spots this report found are real. I re-read the code behind each one and
measured the important numbers again. They match. Three of the proposed fixes would change behaviour if
wave 2 wrote them exactly as described, and one claim about order was wrong:

- **S09-08**: removing the copy of the part before the boolean is risky. This project has already found
  that FreeCAD's "Refine" step can damage the shapes it was given. The copy has to stay. The cheaper copies
  of the pattern's tools are still fine.
- **S09-05**: the Pipe dialog's OK button builds the pipe without waiting for the preview. The fix must go
  where both paths pass (`_apply`).
- **S09-18**: a single combined move keeps the part's own placement. Done naively, the step would get a
  different Placement.
- **S09-06**: Chain Selection on a pipe keeps the order in which the edges are found, with the clicked edge
  first. It does not sort them.

The verdict under each finding gives the details.

**Where and how.** Sandbox: 4 x86_64 cores shared with other agents (load average 9.0 when the runs
started), no GPU. FreeCAD 1.1.4 AppImage headless (`.fission180-cache/freecad/squashfs-root/AppRun
freecadcmd`). Same test parts as the report (part A 154 faces / 456 edges, part B 906 faces / 2,712 edges).
Times are medians (min..max) of 3 to 5 samples. The script ran twice by accident, so where two values are
given, they are both runs.

| Check | Result |
|---|---|
| `B.copy()` (deep copy) | 35.5 ms (34.1..39.8); 38.1 ms (36.8..41.4) (report: 37 ms) |
| `copy()` + `transformShape(m, True)` / `transformed(m, True)` / `transformed(m)` | 68-72 ms / 33-38 ms / 0.02 ms |
| `B.Edges` / `B.Volume` / `B.Area` | 48-51 ms / 95-97 ms / 128-149 ms |
| `ancestorsOfType` per call, part B | 1.60 ms (1.50..1.75); 1.87 ms (1.64..2.38) |
| Edge->faces map (hashCode + `isSame`) against `ancestorsOfType`, every edge | 0 mismatches (A: 456 edges; box+sphere+cylinder fuse: 27; cylinder: 3) |
| Edge `BoundBox` + 1e-3 holds 41 points per edge (mesh-free) | 0 outside (A, the fuse); meshed fuse, no margin: 14 outside; its `copy()`: 0 |
| `copy()+transformShape(m, True)` vs `transformed(m, True)` (Part::Cut shape, 32-entry element map) | maps equal, same volume and box, both identity Placement |
| Same, source with a Placement P | same global geometry and element map; `transformed` keeps P, `baked` gives identity |
| `tessellate(0.1)` of 400 faces of part B | first 63.3 s; again 1.42 s (1.25..1.43) (report: 1.9 s) |
| `removeSplitter()` changing its inputs (9 simple probes, shared moved copies and cut+fuse+refine) | not reproduced; still documented in `docs/fission180/parity/plastic.md:216-220` |

**Verdicts.**

| Finding | Verdict | Fix as written safe? | Note |
|---|---|---|---|
| S09-01 | confirmed | yes | N^2 bakes measured per copy; fix (3) element maps checked equal |
| S09-02 | confirmed | yes | box enclosure checked on mesh-free shapes; candidate count a guess |
| S09-03 | confirmed | yes | map equals `ancestorsOfType` on every edge tested; keep raising for a missing edge |
| S09-04 | confirmed | yes | `_update_dots` copies only with Suppression on |
| S09-05 | confirmed | **no** | OK path `pipe_ui.py:936-939` bypasses `_recompute`: put it in `_apply` |
| S09-06 | confirmed | **no, as worded** | `pipe.chain` keeps discovery order; `_within` ~0.2 s, not 0.55 s |
| S09-07 | confirmed | yes | keep `_problems`' early returns |
| S09-08 | confirmed | **no** | keep `combine` / `apply_adjusted` base copy (removeSplitter trap) |
| S09-09 | confirmed | yes | `setOverride` does not notify; 2 (outline) / 5 (hologram) field writes |
| S09-10 | confirmed | yes | simpler variant: cache `global_shape` per held source shape |
| S09-11 | confirmed | yes | tie held refs to the `CheckedShapes` text |
| S09-12 | confirmed | yes | small saving |
| S09-13 | confirmed (label part negligible) | yes | keep `twin_element`'s exception behaviour |
| S09-14 | confirmed | yes | tiny |
| S09-15 | confirmed | yes | tiny; `findObjects` includes `Mesh::FeaturePython` |
| S09-16 | confirmed | yes | small |
| S09-17 | confirmed | yes | tiny |
| S09-18 | confirmed (pipe part negligible) | **no, for the follower merge** | `transformed(.., True)` keeps the source Placement |

**Coverage.** The report's "Files read" list holds exactly the 47 files of chunk 9 in
`.fission180-cache/quest-native/sweep/chunks.json` (none missing, none extra). I also spot-checked the files that
have no finding (`plastic.py`, `plastic_rest*.py`, `plastic_boss_ui.py`, `plastic_boss_fastener.py`,
`plastic_snap_ui.py`, `planes_aside.py`, `preferences_ui.py`). Their dialogs debounce (`_changed` only sets
`dirty` and schedules), and their whole-design loops run at command time. I found nothing the report missed.

**Seen on the way (not an efficiency finding, not tested).** `PipeFeature.execute` (`pipe.py:514-520`) runs
`base.Shape.cut/common/fuse(tool)` and then `removeSplitter()` with no copy of the base. That is the pattern
`plastic_boss.py:525-527` documents as able to change the input in FreeCAD 1.1.4. Worth a look when wave 2
touches `pipe.py`.
