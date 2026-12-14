# Efficiency: OpenCASCADE work on the main thread (E6-geometry)

Wave 1 audit and measurements (W7). No source file was changed; every finding is for wave 2 to fix,
with its tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths without a folder are
in `src/Mod/Fission180/fission180/`; FreeCAD's own files are given from `src/`. Scratch scripts, logs
and raw outputs: `.fission180-cache/quest-native/E6-geometry/` (`results.txt` collects every printed line).

## For Luca, in plain words

Every shape calculation (OpenCASCADE: "is this point inside the part?", "cut this from that", "make
faces from these sketch loops") runs on the one thread that also runs the window, and in VR the
headset's picture. While it computes, nothing else moves. On your PC that is a pause; on the Quest,
whose chip is a phone chip, the same work takes longer and the world stops in front of your eyes.
What I found, biggest saving on the Quest first:

1. **A sketch with many closed loops is made into faces in a way that gets 4x slower every time the
   number of loops doubles** (FreeCAD's own code, E6-01). 144 holes: 0.33 s, 400: 2.0 s, 900: 10.1 s,
   and FreeCAD's Pocket "through all" does it **twice** per rebuild (E6-07). Measured: a 900-hole plate's
   Pocket rebuild takes 35 s, and 12 of 14 snapshots of the program caught it inside this one routine.
   A sketch whose areas Fission turned on (every Extrude profile picked as an area) pays the same at each
   rebuild of the sketch. A cheap box test first gives the very same faces; for the 900 separate
   loops the work should fall to the 0.2-0.6 s the simpler face makers take (estimate).
2. **Python threads cannot take this work off the main thread** (E6-02). I tested it: while a thread
   runs a cut, the main thread is frozen for the whole cut (170 ms on the platter, 650 ms on the
   900-hole plate). Only FreeCAD's mesher lets go (frozen 9-20 ms instead of 730-910 ms). So the
   Quest's headset thread must be pure C++, and "work in the background" needs small C++ helpers that
   let go of Python while they compute.
3. **In VR, dragging a handle in many dialogs freezes the picture 40-80 % of the time**, in
   chunks of up to a quarter of a second (E6-03, the real pacing code on a simulated clock). The
   preview pacing was tuned for a desktop mouse, and a rebuild longer than 0.15 s loses the pause it
   was meant to leave. In VR the handle should move freely and the part follow when the hand pauses.
4. **"Is this point inside?" rebuilds its whole search structure for every single point**
   (E6-04): 16-32 ms per point on a detailed part, also for points nowhere near it. Keeping the
   structure and checking the box first: 40 points 555 ms -> 25 ms (platter), 880 -> 43 ms (900 holes),
   same answers.
5. **"Which face (edge) is this point on?" measures the distance to every face** (E6-05). With the
   boxes of the faces kept: 753 ms -> 4 ms (platter), 2.6 s -> 12 ms (edges of the 900-hole plate),
   same answers.
6. **Numbers that FreeCAD recomputes at every ask** (list of faces, box, volume, area, centre) are asked
   inside loops (E6-06): 100 faces read one by one from a 900-hole plate: 1.6 s; listed once: 15 ms.
   Fission already has the right tool for it (`shape_checks.py`); only two features use it.
7. Smaller: fine meshes made for a highlight stay stored on the design's own shape (+29 MB on the
   900-hole plate, E6-08); full validity checks on every rebuild (0.15-2 s each on detailed parts,
   E6-09); FreeCAD's drawing section views check the whole part twice just to print a warning (E6-10).

What is **not** a problem: Fission's own reactions to a rebuild cost 2-12 ms during it and about
3-40 ms more than idle in the 1.5 s after (measured on three designs): the time goes into FreeCAD's
rebuild itself and its re-meshing for the screen.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents' builds (load average 4-7 during the runs), Mesa
llvmpipe, no GPU. FreeCAD 1.1.4 AppImage with OCCT 7.8.1 (`usr/lib/libTKernel.so.7.8.1`), Python 3.11,
Fission linked in as an add-on in a throw-away profile:
`FREECAD_USER_HOME=<profile> .fission180-cache/freecad/squashfs-root/AppRun freecadcmd -c "exec(open(script).read())"`.
One GUI run under `xvfb-run` with `tools/fission180/gui_env.sh` (`run_gui.sh` + `e6probe.py`, Fission
on, waits until the ribbon is up and Fission has settled). Two C++ timings (`classifier_reuse.cpp`,
`check_parallel.cpp`) were compiled with g++ against the AppImage's own OCCT libraries and OCCT 7.8.1's
headers (`.fission180-cache/android/src/occt/OCCT-7.8.1`, the same version).

Test bodies (`bodies.py`), all valid solids:

| body | what | faces / edges |
|-|-|-|
| box6 | 20 x 10 x 5 box | 6 / 12 |
| platter | `extrude_beside_check._platter()`: cylinder 100 x 34, 72 angle marks, 24 spline "letters" | 411 / 939 |
| holed144 | 200 x 200 x 10 plate, filleted corners, 12 x 12 holes | 154 / 456 |
| grille900 | same plate, 30 x 30 holes | 910 / 2724 |

Times are medians of 3 to 50 samples with min-max where given; wall-clock times move with the other
agents' load, so the findings lean on ratios between two ways of computing the same answer, measured
back to back in one process, and on counts. **Quest numbers are not measured**: the XR2 Gen 2's cores
are slower than a desktop x86 core (by how much is a guess until W3's build runs there), so every
cost below is a lower bound for the headset.

### What OCCT calls cost on these bodies (ms, median)

| call | box6 | platter | holed144 | grille900 |
|-|-|-|-|-|
| `shape.Faces` (list built at every access) | 0.075 | 6.9 | 2.5 | 15.2 |
| `shape.Edges` | 0.15 | 16.7 | 7.7 | 47.4 |
| `shape.BoundBox` (recomputed at every access) | 0.012 | 0.27-1.9 | 0.36 | 2.7-3.0 |
| `Volume` / `Area` / `CenterOfMass` | 0.08-0.12 | 19 / 19 / 19 | 13 / 19 / 13 | 79 / 116 / 81 |
| `copy()` / `copy(False)` | 0.11 / 0.09 | 14.2 / 14.0 | 4.2 / 3.9 | 28 / 26 |
| `isInside(point)`, point inside / outside the box | 0.08 / 0.10 | 15.9 / 18.5 | 2.3 / 5.1 | 17.3 / 32.3 |
| `distToShape(vertex)` / `(small box)` | 0.29 / 2.3 | 24 / 151 | 6.7 / 57 | 48 / 260 |
| `common` / `cut` / `fuse` with a small cylinder | 5.3 / 5.3 / 5.6 | 130 / 175 / 178 | 47 / 54 / 66 | 463 / 536 / 522 |
| `fuse` + `removeSplitter` | 5.7 | 253 | 89 | 846 |
| `section(plane)` / `slice` | 1.6 / 6.3 | 22 / 416 | 71 / 325 | 463 / 3,622 |
| `isValid()` / `check(True)` | 0.6 / 2.5 | 153 / 1,309 | 89 / 429 | 2,060 / 10,206 |
| `tessellate(0.1)` fresh / again | 0.6 / 0.3 | 663 / 108 | 2,176 / 199 | 47,972 / 1,871 |
| `exportBrepToString` | 0.13 | 12.4 | 5.9 | 40.5 |
| `makeShell(shape.Faces)` | - | 201 | 95 | 2,449 |
| `hashCode()` | 0.004 | 0.004 | 0.004 | 0.005 |
| 100 x `shape.Faces[i]` vs listed once | - | 743 vs 10.9 | 260 vs 2.5 | 1,582 vs 15.0 |

Source: `occt_costs.py` -> `occt_costs.log`, `occt_costs.json`. `obj.Shape` on a document object costs
0.004 ms and does not copy (same TShape: `gil_and_access.log`); 20 x `obj.Shape.Faces[i]` costs 142 ms
(platter) and 327 ms (grille900) because each access lists all faces again.

## Findings (ranked by expected saving on the Quest)

| id | what | cost | when | measured | fix in short |
|-|-|-|-|-|-|
| E6-01 | FaceMakerBullseye / FaceMakerRing are quadratic in the number of sketch loops (FreeCAD) | freeze | per operation (Pad / Pocket / Extrude rebuild and preview, sketch rebuild with areas on) | 0.33 / 2.0 / 10.1 s for 144 / 400 / 900 loops; 900-hole Pocket 35 s, 12/14 samples in it | box test before the face classifier (core patch, same faces) |
| E6-02 | Part's Python calls hold the GIL: no Python thread can take geometry off the main thread | freeze | per operation / per event | main thread frozen for the whole call: 147-173 ms (platter cut), 539-650 ms (grille), 734-908 ms (tessellate); 9-20 ms with MeshPart | pure-C++ XR thread; GIL-free native batch helpers on copies |
| E6-03 | Preview pacing blocks a VR drag 40-80 % of the time, in blocks up to 250 ms | freeze | per frame while dragging in VR | real `schedule`/`_tick` on a simulated clock: 40 % busy at 40-120 ms rebuilds, 73-80 % at 160-240 ms; preview steps measured 0.17-0.27 s (pi5 case), 2.1-2.8 s (144 holes) | keep the calm gap after long rebuilds; in VR, rebuild at the pause |
| E6-04 | `isInside` builds a new classifier per point and tests no box | freeze | per operation / per event | 40 points: 555 -> 54 (reuse) -> 25 ms (box + reuse), grille 880 -> 43 ms; Python box-first 683 -> 364 ms | `shape_checks.inside()` with a kept box; native `inside_many` |
| E6-05 | "element at a point" loops run `distToShape` on every face / edge | freeze | per click / pick, per preview | faces 753 -> 4 ms (platter), 1,012 -> 1.9 ms (grille); edges 772 -> 1.9 ms, 2,619 -> 12 ms | `shape_checks.element_at()` with kept per-element boxes |
| E6-06 | Lists, boxes and mass properties recomputed at every access, inside loops | cpu | per operation / per event | 100 x `Faces[i]` 1,582 vs 15 ms; `match_face` 628 -> 5.8 ms | one shape-facts cache (the `shape_checks.py` pattern), hoist invariants |
| E6-07 | The profile face is built twice per "through all" Pocket; Fission's whole-sketch faces are not kept | freeze | per operation | one build = 0.33-10.1 s (E6-01) | build once per rebuild (core); keep per sketch shape (Fission) |
| E6-08 | Fine absolute meshes (0.05-0.1 mm) made on the design's own shapes stay stored on them | ram / cpu | per event (hover, highlight), per operation | 18,060 -> 457,724 triangles on the document's shape, RSS +29 MiB; `tessellate(0.1)` 0.66-48 s | mesh a copy; drawn-only meshes at the view's deflection (look: Luca's OK) |
| E6-09 | Full validity checks (`isValid`) on every build result, mostly uncached | freeze | per operation (every rebuild and preview) | 153 ms (platter), 2,060 ms (grille) per check | `shape_checks.is_valid` everywhere a result is checked twice |
| E6-10 | TechDraw section cuts validate the whole part twice only to print a warning (FreeCAD) | freeze | per operation (each section view update) | 0.18 s (platter) / 2.1 s (grille) of checks per cut | check only when the cut fails (core patch) |

### E6-01 Making faces from many sketch loops is quadratic (FreeCAD core; per Pad / Pocket / Extrude rebuild, per sketch rebuild with areas on)

**Where.** `src/Mod/Part/App/FaceMakerBullseye.cpp:123-147`: each new loop is tested against every face
made so far (`for (auto rit = faces.rbegin(); ...) switch ((*rit)->hitTest(it->wire))`, no `break`
after a hit), and `hitTest` (`:201-257`) builds a `BRepClass_FaceClassifier` of the whole face every
time (`:227`, `:239`). `FaceMakerRing` derives from it (`FaceMakerBullseye.h:158`).

Who runs it:
- FreeCAD's PartDesign, for every profile that is wires (a sketch), at every rebuild:
  `src/Mod/PartDesign/App/FeatureSketchBased.cpp:309-310` (`makeElementFace()`, "default to use
  FaceMakerBullseye"). Fission's Extrude builds `PartDesign::Pad` / `PartDesign::Pocket`
  (`extrude.py:1011-1017`, created at `extrude.py:2096` -> `:1596`/`:1599`) with a SubShapeBinder profile
  (`extrude.py:1662-1700`, `_binder`): a whole sketch picked as the profile is wires.
- A sketch with its areas on: `SketchObject.cpp:471-486` (`buildInternals`, `Part::FaceMakerRing`) at
  every rebuild of the sketch. Fission turns areas on for every sketch whose area is extruded
  (`extrude.py:152-160`, `ensure_regions`).
- Fission's own calls: `extrude.py:357-363` (`_whole_sketch_faces`, no cache; reached from
  `local_faces` / `global_faces`, which 30+ call sites use: Extrude, Revolve, Sweep, Loft, Emboss,
  Pattern, `extrude_bodies` checks), `gear.py:163`, `text.py:281`, `drawing.py:2906`, `mesh.py:810`,
  `draft_walls.py:513, 671`, `surface_geom.py:1549`, `surfmod.py:739, 834`, `sheetmetal_unfold.py:336`,
  `recognize_mesh.py:555, 632`.

**Measured** (`facemaker.py`, `facemaker_ring.py`, `results.txt`): N separate circles (a grille, a row of
letters):

| loops | Bullseye | Ring | Cheese | Simple | N holes inside one outline (Bullseye) |
|-|-|-|-|-|-|
| 144 | 0.33 s | 0.43 s | 0.05 s | 0.03 s | 0.21 s |
| 400 | 2.0 s | 2.1 s | 0.17 s | 0.12 s | 1.3 s |
| 900 | 10.1 s | 11.1 s | 0.59 s | 0.19 s | 8.1 s |

A PartDesign Pocket "through all" of 900 circles on a 200 x 200 plate: 35.1 s per rebuild without the GUI
(3 runs 34.9-42.5 s, `headless_tax.py`), 51-54 s in the GUI (`runs/tax1.json`); the same 900 holes as
one Part-level cut take 2.6 s + 0.1 s refine (`cut_breakdown.py`). 14 gdb stack samples of that rebuild
(`stacks.txt`): 12 in `FaceMakerBullseye::FaceDriller::hitTest`. The doubling comes from E6-07.

**Fix (behaviour identical).** In the loop at `:132-147`, skip a face whose outer-wire box (each wire's
box is already computed: `:108-118`, `BRepBndLib::AddOptimal`) does not contain the tested vertex
enlarged by the vertex tolerance: the classifier would answer OUT there, which is `HitNone`, so the
result is the same face for the same loops in the same order. That removes all 404,550 classifier runs
of the 900-circle grid (no circle's first vertex lies in another circle's box; count from the layout,
not run). For holes inside one outline (the common "plate with holes" sketch: the box test passes),
classify first against the outer wire alone (a face of only the outer wire, kept in the FaceDriller),
then against the hole wires whose boxes hold the point; when any hole box holds it, fall back to
today's classifier on the whole face, so a point near a hole is decided exactly as now.
Expected: separate loops down towards the Simple / Cheese times (0.2-0.6 s at 900; **estimate**);
holes-in-outline down to a linear number of classifier runs (estimate). It goes to `core-patches.md`
with a `FISSION180:` comment, and to `develop` first (desktop gains the same).

**Risk.** Low for the box skip (an OUT answer the classifier would give anyway); medium for the
outer-then-holes split (tolerance cases): keep the full-classifier fallback whenever a hole box is hit.
**Test.** A unit test in C++ or a headless check comparing patched vs unpatched faces (count, area,
wire count, `isSame` order of outer wires) over: the grid, holes in an outline, nested rings (a target),
islands in holes, touching holes, letters (`text.py`) and every golden model; plus a count of
classifier calls (a counter in a test build) that must fall from n(n-1)/2.

**Verification (2026-12-14): CONFIRMED. The saving holds only if the patch is written as corrected below.**
The code is as cited: the `break`s at `:137`, `:143`, `:145` only leave the `switch`, so every face is tested.
Re-measured here (`E6-geometry-verify/fm_now.py`, `fm_now.log`): 144 / 400 / 900 loops took 0.30-0.41 /
2.06-2.77 / 11.46-11.60 s, 900 holes in a rim 7.7 s, Simple 0.03 / 0.13-0.14 / 0.20-0.22 s. I then
rebuilt the Bullseye algorithm (its no-reuse path, `:74-257`, `:270-282`, `:337-357`) against the
AppImage's OCCT in `bullseye_box.cpp` (log: `bullseye_box.log`) and ran it three ways on the same wires.
All 10 cases gave the same faces: same count, order, area, wire count and outer wire `IsSame`. The cases:
grids of 144/400/900 circles, a rim with 144/400/900 holes, a 40-ring target, 64 holes with islands,
near or touching holes, and rims next to diagonal circles.

| case | today | + (u,v) box skip | + hole-box split |
|-|-|-|-|
| grid of 900 circles | 5.91 s, 404,550 classifier runs | 0.159 s, 0 | 0.159 s, 0 |
| rim + 900 holes | 3.54 s, 1,799 | 3.68 s, 1,799 | 0.103 s, 900 |
| rim + 64 holes with islands | 0.097 s, 2,271 | 0.061 s, 255 | 0.041 s, 192 |

Corrections:
1. **The box skip alone does nothing for a plate outline with holes**, the most common sketch: every
   hole lies inside the outline's box. The hole-box split is what saves there (3.5 s -> 0.1 s in the
   copy), so both parts are needed.
2. **Hoist the vertex out of the loop.** In FreeCAD 8 of 40 gdb samples of a 900-loop build
   (`fm900_stacks_summary.txt`; 30 of 40 are in the classifier) are not in the classifier. They are in
   `hitTest`'s `shape.getSubShape(TopAbs_VERTEX, 1)`, which copies the wire's TopoShape and allocates a
   new `TopoShapeCache` on every call (`TopoShape.cpp:342-347`). A skip placed inside `hitTest` after
   that line would leave about 20 % of today's time (~2 s at 900 loops). Take each wire's first vertex,
   its point, tolerance and (u,v) once, outside the `rit` loop, and test the box before anything else.
3. **Test in the plane, not in 3D.** Compare the point's (u,v) on the plane against the outer wire's
   (u,v) box enlarged by tol (the classifier works on that projection, `:220-223`); do not compare the 3D
   vertex with a flat 3D box. With a plane the caller supplied (`planeSupplied`) or one found within
   tolerance, a vertex can sit off the plane: outside the 3D box, yet IN after projection.
4. **FaceMakerRing:** keep its "vertex on an existing hole wire -> Hit" check (`:210-214`) before the
   skip, or test against the box of the outer wire and its holes. My copy does not cover Ring's hole
   merging (WireJoiner); the core patch's own test must.

With these changes the 0.2-0.6 s estimate stands: the copy took 0.16 s, plus FreeCAD's per-face element
mapping, which Simple's 0.2 s already includes. On the Quest the saving is large only for sketches with
roughly 100 or more loops (grilles, hole grids drawn in a sketch, long texts). One part of "who runs
it" is wrong: a SubShapeBinder profile reaches the Pocket as faces, not wires (E6-07's verification).

### E6-02 Part's Python calls hold Python's lock: Python threads cannot take geometry off the main thread

**Evidence.** No `Py_BEGIN_ALLOW_THREADS` / `PyGILStateRelease` anywhere in `src/Mod/Part` (grep:
only `src/Mod/MeshPart/App/AppMeshPartPy.cpp:479` and Sandbox). Measured with a worker thread running
the OCCT call and the main thread spinning a counter (`gil_and_access.py` -> `gil_and_access.log`):

| worker thread does | its time | main thread's longest stall |
|-|-|-|
| nothing (baseline) | - | 4.1 ms (the 5 ms switch interval) |
| platter `common` x 3 | 379-493 ms | 147-173 ms (= one boolean) |
| grille900 `common` x 2 | 987-1,256 ms | 539-650 ms |
| platter `isInside` x 20 | 492-653 ms | 21-41 ms (= one call) |
| platter `tessellate(0.1)` | 793-971 ms | 734-908 ms |
| platter `MeshPart.meshFromShape` | 306-380 ms | 9-20 ms |

So a Python thread only moves the freeze around. Consequences for the Quest:
1. The headset thread proposed in `qt-on-quest.md` (keep the world drawn while FreeCAD computes) must
   never call into Python, not even a callback, or it waits for the whole OCCT call.
2. Work can leave the main thread only through C++ that lets go of the lock. Proposal: a small native
   module (next to `src/Mod/Fission180XR`) with batch, read-only queries that run on a worker thread:
   `inside_many(shape, points)` (E6-04), `element_at(shape, points)` (E6-05), `distances`, and booleans
   on copies, each releasing the lock (`Base::PyGILStateRelease`) around plain `TopoDS_Shape` work,
   results handed back on the main thread (Qt queued signal). Meshes that are only drawn can already be
   made in a thread with `MeshPart.meshFromShape` (measured above).
3. Thread safety, measured or read here: booleans are non-destructive (`FCBRepAlgoAPI_BooleanOperation.cpp:42-43, 63-64`:
   `SetNonDestructive(Standard_True)`), but meshing writes into the shared OCCT faces (E6-08: a mesh made
   on a face of `obj.Shape` ends up on the document's shape), and the 3D view re-meshes the document's
   shape in place after every rebuild (`src/Mod/Part/Gui/ViewProviderExt.cpp:1102-1109`). FreeCAD's
   `Part::TopoShape` also builds a cache lazily (`TopoShapeCache` frames in `stacks.txt`). So a worker
   gets its own `copy()` (4-28 ms on these bodies, paid on the main thread) and touches only
   `TopoDS_Shape`, never `TopoShape` or Python objects.

**Saving.** The whole call leaves the frame loop: 150-650 ms per boolean, 20-40 ms per point test on
these bodies (more on the Quest). CPU and battery unchanged. **Risk:** medium (threads; document
changes stay on the main thread; a result that arrives after the design changed is dropped by a
generation counter). **Test:** the GIL-stall probe as a headless test (main-thread stall below 20 ms
while a native helper computes a 500 ms query), plus a TSan build of the helper on the bodies above.

**Verification (2026-12-14): CONFIRMED. One correction: MeshPart must be given a copy.** The grep is as
cited: only MeshPart and Sandbox release the lock. I re-ran the test with a different script
(`gil_probe.py`, `gil_probe.log`; platter, worker thread vs a spinning main thread):

| worker does | worker call | main thread's longest stall |
|-|-|-|
| `common` | 137-151 ms | 145.7 ms |
| `isInside` | 20-25 ms | 20.3 ms |
| `copy().tessellate(0.5)` | 640-728 ms | 683 ms |
| `MeshPart.meshFromShape` | 136-148 ms | 1.2 ms |
| sleep (baseline) | 205 ms | 0.8 ms |

The correction: MeshPart lets go of the lock, but it still changes the shape it is given. Its standard
mesher runs `BRepTools::Clean(shape)` and then `BRepMesh_IncrementalMesh` on that shape in place, with
the lock released (`MeshPart/App/Mesher.cpp:229-231`, `AppMeshPartPy.cpp:477-481`). If a thread passes
it `obj.Shape`, it writes into the document's faces while the main thread may be reading or re-meshing
them (a data race), and it wipes the view's stored mesh. So point (3) here, and E6-08's "MeshPart in a
thread", need a `copy()` made on the main thread first (14 ms platter, 28 ms grille900), just like (2).
Saving: none in CPU or battery (the copy adds work). The gain is responsiveness: the stalls measured
above leave the frame loop.

### E6-03 In VR, a dragged handle freezes the picture 40-80 % of the time (preview pacing tuned for the desktop)

**Where.** `taskui.py:1731-1738` (`PREVIEW_MS = 60`, `PREVIEW_MAX_MS = 400`, `PAUSE_MS = 200`,
`SLOW_DRAG = 0.25`), `:1836-1867` (`schedule`), `:1938-1998` (`_tick`). The VR frame loop is a Qt timer
on the same thread (`vr_view.py:753-757`, interval 0).

**How much (the real `schedule` / `_tick` driven by a simulated clock, `pacing_sim.py`).** A 3 s drag with
a pointer move every 11.1 ms (90 Hz), the rebuild given a fixed cost; moves that arrive during a
rebuild are delivered as one right after it (Qt's mouse-move compression):

| rebuild cost | rebuilds in 3 s | main thread busy | longest block (frames at 90 Hz) |
|-|-|-|-|
| 11 ms | 42 | 15 % | 11 ms (0) |
| 20 ms | 37 | 25 % | 20 ms (1) |
| 40 / 80 / 120 ms | 30 / 15 / 10 | 40 % | 40 / 80 / 120 ms (3 / 7 / 10) |
| 160 / 200 / 240 ms | 14 / 12 / 10 | 73 / 77 / 80 % | 160 / 200 / 240 ms (14 / 18 / 21) |
| 300 / 500 ms | 1 | 10 / 17 % | 300 / 500 ms (26 / 45), then it waits for the pause |

The same with the button held or not. Between 150 and 250 ms the calm gap the docstring promises
(`:1939-1943`, "1.5 times this one's time") is lost: `streaming` compares the move after a rebuild with
the move before it (`:1849-1850`, `STREAM_GAP = 0.15` at `:1733`), so a rebuild longer than 0.15 s makes the drag look
ended and the next rebuild starts after only `PREVIEW_MS` (60 ms). Each block is a stretch where the hands,
the laser and the handle stand still in the headset. Only dialogs with their own live picture
(`REST_FIRST`, `settle=True`: Extrude, Press Pull, Shell, Draft: `live_shapes.py:828-950`, `draft_live.py`)
avoid it. Preview rebuilds measured in the GUI (`runs/tax1.json`, `preview.recompute` after touching the
body's last step): 0.17-0.27 s on the 56-face Pi 5 case, 2.1-2.8 s on the 144-hole plate, 51-54 s on the
900-hole plate. On the Quest more dialogs fall into the 11-250 ms band (slower cores; guess).

**Fix.** (a) Everywhere: count the stream from the end of the last rebuild (or compare against
`STREAM_GAP` plus the last rebuild's cost), so the documented 1.5 x calm gap holds for 150-250 ms
rebuilds too: busy 73-80 % -> about 40 % of a drag (expected from the 40-120 ms rows; not run). This changes desktop pacing in that
band towards what the docstring says. (b) While VR runs (or `quest_mode`), use the frame budget as
`SLOW_DRAG` (one frame, 11-14 ms): every rebuild during a drag then waits for the pause (`PAUSE_MS`) or the
release (`settle_now`), and the handle moves at full frame rate. Desktop untouched. Once the pure-C++
headset thread (E6-02) draws while the main thread computes, (b) can be relaxed again. **Risk:** (a) low;
(b) behaviour changes in VR only (the part follows at pauses instead of every ~0.1-0.4 s): **needs Luca's
OK** (Fusion parity is a desktop mouse). **Test:** `pacing_sim.py` turned into a unit test with an
injected clock (the rule from `check_waits.py`): (a) busy share <= 40 % at 160-240 ms; (b) with VR on, a
stream of changes every 11 ms gives no rebuild until 200 ms of calm; with VR off the existing taskui
tests unchanged.

**Verification (2026-12-14): CONFIRMED (mechanism and numbers). Both fixes have a cost, and (b) does not
reach "0 blocked frames".** The author's harness reproduces the table exactly (`pacing_fix_sim.py`,
`pacing_fix_sim.log`). The fall-off starts slightly below 0.15 s: a 149 ms rebuild is already 71 % busy,
because the move after a rebuild is compared with the move before it, which can be up to one frame
older than the rebuild's start. VR counts as a held button (`pointer.buttons()` includes the VR
trigger, `pointer.py:157-170`), and held=True gives the same rows.

- **Fix (a), simulated** (a change within STREAM_GAP of a rebuild's end counts as streaming): rebuilds
  of 149-240 ms fall to 40-42 % busy, as predicted. The price is that the part follows less often: the
  longest wait between two rebuilds grows from 209-300 ms to 372-600 ms (5-8 rebuilds in 3 s instead of
  10-15). That is a visible desktop change too.
- **Fix (b), simulated** (SLOW_DRAG = 1/90 s): one rebuild per 3 s drag (two with a 300 ms stop), 1-8 %
  busy. But that one rebuild (10-21 frames at 120-240 ms) still comes at the start of the drag whenever
  the dialog's last known cost is one frame or less, or unknown: `_slow()` needs a known cost above
  SLOW_DRAG (`taskui.py:1888-1900`). To get no rebuild during the drag, treat an unknown or trivial cost
  as slow while VR runs. (b) changes what the user sees, so it needs Luca's OK, as the finding says.

### E6-04 `isInside` builds a new point classifier for every point and tests no box

**Where.** `src/Mod/Part/App/TopoShapePyImp.cpp:2034` (`BRepClass3d_SolidClassifier solidClassifier(shape)`
per call); on a face, wire or edge it is a full distance computation (`:2019-2031`). In Fission: 108
call sites named `isInside` in 51 files (some are box tests), 68 inside loops; 37 of the in-loop ones
are in functions with no box test at all (`scan_calls.py`), e.g. `extrude_prism.py:462, 514`,
`simulation.py:1493`, `surface_ui.py:3132`, `sheetmetal_form.py:485`, `recognize.py:962`,
`plastic_advice.py:642`, `pattern.py:756`, `text.py:1422`, `manufacture.py:792`, `draft_walls.py:764`,
`extrude.py:544, 749`, `coil.py:138` (S03-07), `sketch_areas.py:356`, `sketch_regions.py:132, 150`,
`emboss.py:474`, `offset_type.py:84`, `ai/ops/core.py:350`.

**Measured.** One call 15.9-18.5 ms (platter), 17.3-32.3 ms (grille900), and a point far outside the
part costs as much or more than one inside (table above). 40 points, half above the part:

| | platter | grille900 |
|-|-|-|
| Python, as today | 683 ms | 1,071 ms |
| Python, kept box first (`helpers_bench.py`) | 364 ms | 355 ms |
| C++, a new classifier per point (what FreeCAD does) | 555 ms | 830-893 ms |
| C++, one classifier for all points | 54-58 ms | 106-121 ms |
| C++, kept box first + one classifier | 24-26 ms | 42-44 ms |

All variants gave the same 40 answers (`classifier_reuse.cpp`, `helpers_bench.log`).

**Fix.** (1) `shape_checks.inside(shape, point, tol, on)`: the shape's box kept per shape (the
`hashCode` + `isSame` key already used in `shape_checks.py:14-34`), enlarged by `tol`; outside it the
answer is "not inside" without OCCT. (2) A native `inside_many(shape, points, tol, on)` (E6-02's module)
that builds the classifier once, tests the box first and releases the lock. Callers that test many
points (sampling, pattern checks, Coil) move to (2).

**The kept box must come from the geometry, not from `BoundBox`.** FreeCAD's `BoundBox` of a shape that
carries a mesh is the box of the mesh nodes: OCCT enlarges it by the mesh's deflection
(`OCCT-7.8.1/src/BRepBndLib/BRepBndLib.cxx:88-91`) and FreeCAD then sets that gap to zero
(`src/Mod/Part/App/TopoShape.cpp:1132-1133`). Measured (`box_safety.py`): on a cylinder of radius 10 meshed
at 1 mm, a point on the true surface at 91 degrees lies outside `BoundBox` while `isInside(p, 1e-6, True)`
says True. Shapes shown in the 3D view carry the view's mesh (~0.7 mm on these plates). So the helper keeps
`shape.optimalBoundingBox(False, True)` (geometry and tolerances, no mesh; once per shape: 11 ms platter,
2.4 ms grille900) enlarged by `tol`. **Risk:** low with that box; wrong answers with a plain `BoundBox` of
a meshed shape. **Test:** the same-answers check above as a headless test over the golden models' bodies,
each also meshed at the view's deflection first, with random points and points on curved faces; a count
of classifier builds (one per batch).

**Verification (2026-12-14): CONFIRMED for solids. For faces, about half the sites named, a box test
saves nothing.** `TopoShapePyImp.cpp:2034` is as cited.
- **C++ re-run** (`classifier_reuse_rerun.log`, under heavier load). Same answers every time.

  | 40 points | new classifier per point | one classifier | box + one classifier |
  |-|-|-|-|
  | platter | 807-911 ms | 89-94 ms | 40-41 ms |
  | grille900 | 1,231-1,517 ms | 120-161 ms | 47-78 ms |

- **Box safety re-run** (`box_rerun.log`): on a cylinder of radius 10 meshed at 1 mm, the meshed
  `BoundBox` has YMax 9.99689, and 6 of 360 surface points lie outside it while `isInside(on=True)` says
  True. No point lies outside `optimalBoundingBox(False, True)`.

The correction: 9 of the 21 sites named test a face, not a solid. They are `extrude.py:544, 749`,
`pattern.py:756`, `text.py:1422`, `sketch_areas.py:356`, `sketch_regions.py:132, 150`,
`offset_type.py:84` and `ai/ops/core.py:350`.
- On a face, `isInside` is one BRepExtrema distance per point (`:2019-2031`), and these sites sample
  their points on the face itself, so a box rules nothing out.
- Example: `extrude.interior_point`'s 21 x 21 grid (`extrude.py:540-546`, run for ring-like faces) had
  0 of 441 points outside the face's box. It cost 43-44 ms on a ring and 1,473-1,666 ms on a face with
  144 holes, 3.3 ms per point (`face_inside.py`, `face_inside.log`).
- Only the native helper helps there, with a 2D face classifier built once per face
  (`BRepTopAdaptor_FClass2d`). Its tolerance for "on the boundary" is not the same as BRepExtrema's, so
  it needs its own same-answers test.

Saving for solids: as stated. For faces: about zero from the Python helper; not measured for the
native one.

### E6-05 "Which face / edge is this point on?" measures the distance to every element

**Where.** 123 `distToShape` call sites inside loops (81 files); 91 of them in functions with no box test
(`scan_calls.py`), typically `for f in shape.Faces: if f.distToShape(Part.Vertex(p))[0] < tol`:
`move_face.py:53`, `drafting.py:755`, `decal.py:292` (S04-10), `delete.py:119, 225`, `direct.py:281`,
`hole.py:349, 1288`, `fillet_sets.py:336, 1430`, `fillet_section.py:363, 391, 395`, `fillet_robust.py:292`,
`pattern.py:2042, 2359`, `pattern_ui.py:1379`, `plastic_lip_ui.py:708`, `loft_ui.py:745`,
`loft_ends.py:892`, `surface_ui.py:606` (every edge of every shown sketch per click), `split_face.py:163-186, 320`,
`surfmod.py:1164, 1493, 1527`, `surface_geom.py:142`, `sketch_project.py:91, 307`,
`sketch_auto_project.py:191` (S12-18), `drawing_ui.py:953` (S05-09), `rebuild.py:2030`, `decal_ui.py:333`,
`emboss_ui.py:438`, `ai/ops/sheetmetal_ops.py:64, 83, 222, 232`.

**Measured** (`helpers_bench.py`, 3 points on the last elements of the list, same answers checked):

| | platter faces | grille faces | platter edges | grille edges |
|-|-|-|-|-|
| loop of `distToShape` (today) | 753 ms | 1,012 ms | 772 ms | 2,619 ms |
| boxes first, boxes built in the call | 39 ms | 74 ms | 54 ms | 135 ms |
| boxes first, boxes kept | 4.3 ms | 1.9 ms | 1.9 ms | 12.4 ms |

**Fix.** `shape_checks.element_at(shape, point, kind, tol)` and `elements_at(...)`: per-element boxes kept
per shape (`shape_checks.face_boxes`, `shape_checks.py:37-56`, already does it for faces and is used by
Extrude and Draft), the exact `distToShape` only where the box (enlarged by `tol`) holds the point; same
first match in the same order. The boxes must be geometry boxes (`optimalBoundingBox(False, True)` per
element, or `BoundBox` of an unmeshed copy), not `BoundBox` of a meshed shape (E6-04: it can be smaller
than the element by the mesh's deflection). **Risk:** low with geometry boxes. **Test:** same-answers
headless check over golden bodies, unmeshed and meshed at the view's deflection (first match index equal
for points on, near and off every element); call counts of `distToShape`.

**Verification (2026-12-14): CONFIRMED for "first element within tol" lookups. The list of sites counts
too many.** Re-run (`element_at.py`, `element_at.log`; 3 points on the last faces, same answers):

| | plain loop | kept boxes first | distToShape calls per lookup |
|-|-|-|-|
| platter | 175-285 ms | 3.7-5.7 ms | 409-411 -> 4 |
| grille900 | 787-829 ms | 2.9-4.3 ms | 908-910 -> 1 |

Building the 411 / 910 geometry boxes once took 16 / 9 ms.

Corrections to the site list:
- `rebuild.py:2030` is a false positive of the scan. It already sorts faces by box lower bound and
  stops early (`rebuild.py:2004-2030`, `_Distances`).
- `decal_ui.py:333`, `emboss_ui.py:438`, `plastic_lip_ui.py:708`, `surfmod.py:1164` and
  `pattern.py:2042` want the **nearest** element, so a tol box does not apply. They need the
  lower-bound pruning that `_Distances` already does (same answer, fewer calls).
- `delete.py:119`, `direct.py:281`, `hole.py:349` and `drafting.py:755` already filter by area, length
  or curve type first, so only look-alikes reach `distToShape`. What remains is the per-face
  `Area`/`Length`, an E6-06 item.
- `fillet_section.py:363` loops over points, not elements, and `loft_ui.py:745` measures only
  `isSame` matches.

So far fewer than the 91 sites gain the 100-400x. The plain idiom (`move_face.py:53` and the like) does.

### E6-06 Lists, boxes and mass properties recomputed at every access, inside loops

FreeCAD keeps none of these: each `shape.Faces` builds a new list of Python faces (6.9 ms platter,
15 ms grille), `Edges` 17-47 ms, `BoundBox` 0.3-3 ms, `Volume` / `Area` / `CenterOfMass` 13-116 ms
(table above). Static scan of loop-invariant uses (`scan_invariant.py` -> `scan_invariant.json`: the
receiver does not change inside the loop): 141 sites, 39 of them lists (`Faces` / `Edges` / `Vertexes`) in
24 files, 16 boxes, 31 mass properties. Shared ones that every dialog reaches:
- `pickpanel.py:150-165` (`match_face`, called from `shell_ui.py:351, 366`, `draft_ui.py:657`, `simulation_panels.py:97`, `surface_analysis_ui.py:990`): for each face of the base it recomputes the
  picked item's `Area` and `CenterOfMass` again. Measured 98 ms (platter) and 628 ms (grille) per call;
  same answer with `isSame` first, the item's values once and the kept face boxes: 2.75 ms / 5.8 ms
  (35 / 60 ms when the boxes are built in that call) (`helpers_bench.py` C).
- the same idiom in `fillet_ui.py:165-166`, `delete.py:117, 231`, `direct.py:287`, `pattern.py:1685-1686`,
  `revolve.py:1493-1504`, `simulation_panels.py:108`, `surfmod_ui.py:428`, `surface_analysis_ui.py:996`,
  `loft_ends.py:971`.
- whole-part lists re-read inside a loop: `fillet_sets.py:574, 585, 587` (`work.Edges[index - 1]`, S05-05),
  `simulation.py:2652-2653`, `move.py:544`, `blend.py:320`, `draft_walls.py:306`, `extrude.py:865`,
  `presspull_core.py:353`, `presspull_ui.py:122`, `plastic_lip.py:400`, `shelling.py:443`,
  `manufacture.py:690, 727`, `loft_ui.py:742`, `surfmod.py:493, 702, 863, 1195`.

**Fix.** Grow `shape_checks.py` into the one shape-facts cache (faces, edges, their boxes, box, volume,
area, centre; last few shapes, `hashCode` + `ShapeType` + `isSame` key, the shape kept so the key cannot
be reused: the pattern it already has), hoist the invariants out of the loops above. Many single sites
are already findings of the sweeps (S01-05, S05-05, S06-05, S06-06, S09-03, S10-12, S14-04, S15-06):
wave 2 should fix them with this one helper rather than ten local caches. **Risk:** low; the cache
holds a few shapes (RAM: the kept lists, e.g. 910 face wrappers; bounded at a few entries). **Test:**
unit tests of the cache (hit, miss after a change, eviction, no reuse of a dead shape's key) and the
same-answers checks.

**Verification (2026-12-14): CONFIRMED (the costs). The proposed cache key is unsafe.** `pickpanel.py:150-165`
is as cited: `isSame` is tested first, but `item.Area` is recomputed for every candidate. The key
`hashCode` + `ShapeType` + `isSame` ignores orientation. Measured on a box and its `reversed()`
(`key_check.py`, `key_check.log`): same hashCode, `isSame` True, `isEqual` False, Volume 1000 against
-1000, `Faces[0]` normals opposite. A facts cache keyed like `shape_checks` would hand a reversed shape
the other shape's Volume sign and faces. Key on `isEqual`, or add `Orientation` to the key.
`shape_checks.face_boxes` has the same latent issue: it returns the first shape's face objects. That is
harmless for the boxes, but not for a caller that reads those faces' normals. One more caution: a
TShape changed in place (`fix()`, `sewShape()`, meshing in place) keeps its key, so the cache must not
be used across such calls.

### E6-07 The profile face is built twice per "through all" Pocket; Fission's whole-sketch faces are not kept

**Where.** `src/Mod/PartDesign/App/FeatureExtrude.cpp:338` calls `getThroughAllLength()`, which builds the
profile face (`FeatureSketchBased.cpp:925-929`) only to take its box; `FeatureExtrude.cpp:368` then builds
it again (three times with "Two sides" both through all, `:341`). Fission's cuts use "ThroughAll"
(`extrude.py:1773`, `:1888`). On the Fission side `_whole_sketch_faces` (`extrude.py:357-363`) builds the
faces again at each of its 30+ callers' calls. Measured: both calls are in the stack samples
(`stacks.txt`); each build is one row of the E6-01 table.

**Fix.** Core: in `buildExtrusion`, build the face once and compute the through-all length from it
(same box, same length, same result). Fission: keep `_whole_sketch_faces` per sketch shape
(`hashCode` + `isSame`), returning copies if a caller changes them. **Saving:** one of the two builds
(0.33-10 s before E6-01; still the larger part of the remaining face making after it). **Risk:** low.
**Test:** the Pocket's result identical (faces, volume, element names via the golden models) and a
counter of face builds per rebuild.

**Verification (2026-12-14): CONFIRMED for sketch profiles. Fission's binder profiles already build the
face once.** `FeatureExtrude.cpp:338`, `:341` and `:368` are as cited.

Measured (`binder_pocket.py`, `binder_pocket.log`; a "through all" Pocket of n circles, touch +
recompute, 3 runs each). Volume and face count are the same in both columns:

| profile | 144 circles | 400 circles |
|-|-|-|
| the sketch itself | 1.52-2.03 s | 8.35-12.16 s |
| a SubShapeBinder of the same sketch | 0.83-1.00 s | 3.77-4.00 s |

Why: a SubShapeBinder makes the faces itself at its own recompute (`MakeFace` defaults to true,
`PartDesign/App/ShapeBinder.cpp:351, 920-925`), so the Pocket receives faces and never runs the face
maker. Fission uses a binder only when `_needs_binder` says so (`extrude.py:1575-1581`: start offset,
several objects, or another body); otherwise it links the sketch itself (`:2302-2304`). So the common
case pays twice. And because `_binder` reassigns `Support` at every build (`extrude.py:1686`), binder
profiles pay one face build per build.

Also missed in the same chain (GUI only, not measured): `ViewProviderSketchBased::updateProfileShape`
builds the profile face once more at every `Profile` change and every preview update
(`PartDesign/Gui/ViewProviderSketchBased.cpp:96-132`). Fission assigns `feature.Profile` at every
build (`extrude.py:2304`), and `PropertyLink*::setValue` has no same-value guard
(`App/PropertyLinks.cpp:730-740`), so this is plausibly one more face build per build in the GUI. A
Fission-only way out (a binder for every profile) would change element names of existing designs:
keep the core patch, and also skip the `Profile` assignment when the value is unchanged.

### E6-08 Fine meshes made on the design's own shapes stay stored on them

**Measured** (`tess_shared.py`): calling `face.tessellate(0.1)` on the faces of a document object's shape
(what a highlight does) leaves the fine mesh on the document's shape: 18,060 -> 457,724 triangles on
grille900, RSS 119.9 -> 148.9 MiB with the face list dropped. The 3D view throws it away only at the
object's next re-mesh (`ViewProviderExt.cpp:1102-1109`). Making such a mesh costs 0.66 s (platter),
2.2 s (holed144), 48 s (grille900) for the whole shape (table). `extrude_prism.py:400-403` already does it
right (meshes `shape.copy(False)`, comment says why).

**Sites that mesh at a fixed 0.05-0.1 mm, to check for in-place use:** `timeline_hover.py:176` (hover over
a timeline step), `pattern_ui.py:149`, `drafting.py:678`, `extrude_prism.py:445, 591`,
`sketch_mode.py:3484`, `pattern_light.py:123`, `profile_pick.py:145, 409, 436`, `draft_live.py:259`,
`live_shapes.py:319, 433, 548`, `decal.py:783`, `surface_analysis.py:607, 692`, `text.py:184`. Exception:
`ai/ops/shell_draft_ops.py:48` and `ai/ops/modify2_ops.py:160` mesh the base on purpose so `BoundBox` matches
the view's (their comment).

**Fix.** Mesh a copy (`face.copy(False)`, ~0.1 ms for a face) where the shape is the document's: same
triangles, nothing stored. Separately, a mesh that is only drawn could use the view's deflection
(`Part::Tools::getDeflection`, ~0.7 mm on these plates) or be made by `MeshPart` in a thread (E6-02):
that changes how fine the highlight is drawn, **Luca's OK**. **Risk:** low for the copy. **Test:** after a
hover / highlight, the document shape's stored triangle count is unchanged (headless count as above).

**Verification (2026-12-14): CONFIRMED.** Re-run on the platter (`tess_rerun.py`, `tess_rerun.log`):
- The document's shape stored 1,437 triangles before (what a coarse request makes on an unmeshed shape)
  and 40,302 after `face.tessellate(0.1)` on `obj.Shape.Faces`.
- With `face.copy(False).tessellate(0.1)` instead, it stays at 1,437.

The hover does mesh the document's own faces: `timeline_hover.py:130` -> `made_by` passes
`obj.Shape.Faces` (`:59-72`). The view's next update cleans the shape before meshing
(`ViewProviderExt.cpp:1102-1109`), so the fine mesh never replaces the view's. "Identical triangles"
holds as long as no finer mesh was already stored on the face (OCCT returns a stored finer mesh as it
is). The same hover has a bigger cost: `made_by` compares every pair of faces, 3.0-3.1 s on the platter
and 11.1-11.5 s on grille900 measured here (`hover_cost.py`, `hover_cost.log`). That is sweep-15's
finding.

### E6-09 Full validity checks on every build result, mostly uncached

`isValid()` costs 153 ms (platter) and 2,060 ms (grille900), `check(True)` 1.3 s and 10.2 s. Build paths
that check every result at every rebuild and preview: `combine.py:194` (Combine), `shelling.py:211, 387`,
`blend.py:896`, `scale.py:121`, `split_face.py:345, 560`, `presspull_core.py:315, 332`, `drafting.py:1070`,
`plastic_boss.py:550, 557`, `move_face.py:83`, `replace_face.py:282`, `silhouette.py:114`, `surfmod.py:968`
(in a loop), `fillet_sets.py:920` (S05-02). The kept answer exists (`shape_checks.is_valid`,
`shape_checks.py:18-34`) and is used only by `draft_ui.py` and `fillet_ui.py`; `rebuild.py:446` and
`fillet_robust.py:765` keep `check(True)` answers already. OCCT's parallel check mode was measured
(`check_parallel.cpp`): wall 14-35 % lower, CPU 5-10 % higher: not a Quest gain (battery).

**Fix.** Use `shape_checks.is_valid` wherever the same result is checked more than once (a feature's
build, then its dialog's status line, then OK: the reason the cache was made). **Saving:** each repeat
check (0.15-2 s on detailed parts). **Risk:** none (same answer for the same shape). **Test:** a count of
`BRepCheck` runs per preview step (one per new shape).

**Verification (2026-12-14): REFUTED as stated. Every site listed is the first check of a shape just
built, so a cache saves nothing there.**
- Each site checks the result its own function has just made: `combine.py:194` (`result`),
  `shelling.py:211` (the offset's result) and `:387` (the final result), `blend.py:896`,
  `scale.py:121`, `presspull_core.py:315` (`healed`) and `:332` (`result`), `split_face.py:345, 560`
  (`out`), `move_face.py:83` (`out`), `fillet_sets.py:920`, and `surfmod.py:968` (a new face per
  candidate).
- Each answer decides the outcome (an error, or another route), so the check must run once and cannot
  be skipped.
- Every rebuild makes a new TShape, so the next preview cannot hit the cache either.

The same shape is checked again only in the dialogs: after the build path has checked the result, the
OK and status-line code checks `obj.Shape` once more at `shell_ui.py:876` and `scale_ui.py:753`
(`fillet_ui` and `draft_ui` already use the cache). Using `shape_checks.is_valid` in both the build path
and those two dialogs saves one check per OK there (0.15-2 s on detailed parts). That works only if
`obj.Shape` keeps the result's location (not checked). The cost per check is confirmed by the author's
numbers.

### E6-10 TechDraw section cuts validate the whole part twice, only to print a warning (FreeCAD core)

`src/Mod/Part/App/FCBRepAlgoAPI_BooleanOperation.cpp:54-60`: the two-shape constructor runs
`BRepCheck_Analyzer` on both inputs and only prints "Base shape is not valid". Used by
`src/Mod/TechDraw/App/DrawViewSection.cpp:525, 542` (each solid, then a second trim cut) and Part's
boolean features (`FeaturePartCut.cpp:46` etc.; Fission creates none: grep, only reads them in
`timeline_core.py:164-168`). Measured the check alone: 0.18 s (platter + tool), 2.1 s (grille900 + tool)
(`validating_cut.py`). **Fix:** check only when the cut fails or its result is invalid (the warning still
appears when it matters). **Risk:** a warning no longer printed for an invalid input whose cut succeeded.
**Test:** section views of the drawing golden models unchanged; BRepCheck count per section update.

**Verification (2026-12-14): CONFIRMED, and it reaches further than TechDraw: Python's `Shape.slice`
pays it too.** `FCBRepAlgoAPI_BooleanOperation.cpp:47-60` is as cited, and Fission does make TechDraw
section views (`drawing.py:43-45, 121`).

The same validating two-shape constructor is used by `CrossSection::sliceSolid` (`CrossSection.cpp:146,
316`), which is what `Shape.slice` runs (`TopoShapePyImp.cpp:755-767` -> `makeElementSlice`). Measured
(`slice_probe.py`, `slice_probe.log`, `slice_stacks.txt`):
- grille900: `slice` 3.28-3.50 s against 2.07-2.08 s for `isValid` of the same solid; 14 of 20 gdb
  samples of the slice are in `BRepCheck_Analyzer`, under `FCBRepAlgoAPI_BooleanOperation`.
- platter: `slice` 295-308 ms against 153-156 ms for `isValid`.

Fission calls `Shape.slice` in `drawing.py:2903` (each body of a drawing section), `loft.py:407` (8
stations per profile pair when rails guide the loft) and `sheetmetal_unfold.py:834`. TechDraw's detail
views (`DrawViewDetail.cpp:300, 319, 339`), geometric hatches (`DrawGeomHatch.cpp:344`), broken views
and `DrawProjectSplit` use the same constructor. The proposed core patch fixes all of them: about
0.15 s (platter) to 2 s (grille900) saved per slice or cut. The risk is as stated.

## Checked and not a problem (or covered elsewhere)

- **Fission's reactions to a rebuild are cheap.** GUI, Fission on, `preview.recompute` after touching the
  body's last step (`runs/tax1.json`): Fission Python inside the rebuild 2-12 ms (319-915 calls), in the
  1.5 s after it 0.013-0.052 s against 0.009-0.015 s idle. Observer slots per preview rebuild: 1 + 5-7 +
  7-9 + 2 + 1. Rebuilds are FreeCAD's: 0.17-0.27 s (56 faces), 2.1-2.8 s (150 faces), 51-54 s (906 faces).
- **The view's re-mesh after a rebuild** (`view_mesh.py`): 0.11 s (platter), 0.26 s (holed144), 5.4 s
  (grille900) at the view's deflection. Keeping the unchanged faces' meshes saves nothing here (the cut's
  big faces are new). For W7 render (E4).
- `obj.Shape` does not copy (0.004 ms, same TShape). `copy(False)` costs as much as `copy()` (14.0 vs 14.2 ms
  platter): there is no cheap copy; avoid copies that are only read (S14-12, S09-18, S06-04, S07-02).
- `extrude_bodies.py` (the vr.3.1 freeze fix) already has box-first samples, kept samples and a counted
  budget (`:569-599`); `shape_checks.face_boxes` is used there. Its pattern is what E6-04 / E6-05 / E6-06
  generalise.
- `pattern_progress.py` already sends heavy pattern booleans to a separate FreeCADCmd; on the Quest there is
  none (`platform-code.md`), so they run in-process.

## Notes for other workstreams

- W4 (headset thread): E6-02's measurement is the constraint: the thread must not take Python's lock.
- Correctness check for whoever touches `shape_checks.py` / `extrude_bodies.py` (not an efficiency
  finding, not verified as a bug): `shape_checks.face_boxes` uses `face.BoundBox` (`shape_checks.py:49`),
  which on a meshed shape can be smaller than the face by the mesh's deflection (E6-04, `box_safety.py`).
  If any caller passes a shape that carries the view's mesh (a document shape, not an unmeshed copy), a
  box test with a `THIN` margin (`extrude_bodies.py:566`) could skip a real contact. Worth a test with
  shapes meshed at the view's deflection.
- W3 (core patches): E6-01, E6-07, E6-10 are FreeCAD changes (`FISSION180:` comments, `core-patches.md`).
- E4 render: 5.4 s view re-mesh per rebuild of a 900-hole plate (above).

## Files

Scratch (`.fission180-cache/quest-native/E6-geometry/`): `bodies.py`, `occt_costs.py` (+ `.log`, `.json`),
`gil_and_access.py` (+ `.log`), `helpers_bench.py` (+ `.log`), `classifier_reuse.cpp`, `check_parallel.cpp`,
`facemaker.py`, `facemaker_ring.py`, `headless_tax.py`, `cut_breakdown.py`, `pocket30.py` + `stacks.txt`,
`validating_cut.py`, `view_mesh.py`, `tess_shared.py`, `box_safety.py`, `pacing_sim.py`, `e6probe.py` + `run_gui.sh` + `runs/tax1.json`,
`scan_calls.py` (+ `.json`), `scan_invariant.py` (+ `.json`), `results.txt`.

## Verification (2026-12-14)

Adversarial check of every finding above by a second agent, same sandbox (4 shared x86_64 cores, load
1.3-5.7 during the runs, FreeCAD 1.1.4 AppImage, OCCT 7.8.1, no GPU). Scratch scripts, logs and the
lines they printed: `.fission180-cache/quest-native/E6-geometry-verify/` (`results.txt`). No source file
was changed.

### For Luca, in plain words

Most of this report holds up, and its biggest finding is real:
- **Sketch faces (E6-01).** I rebuilt FreeCAD's face-making routine on its own and tried the proposed
  fix on 10 kinds of sketches. It gave exactly the same faces every time and was far faster: 900
  separate circles 5.9 s -> 0.16 s, a plate with 900 holes 3.5 s -> 0.1 s. That only works if the
  patch is written a little differently from what the report says (details under E6-01).
- **Validity check cache (E6-09).** It would save almost nothing where the report says, because each
  check there is the first check of a brand-new shape. Only two dialogs check the same shape twice.
- **Shape-facts cache (E6-06).** As proposed, it could give wrong answers for a part that is "turned
  inside out" (a reversed shape): negative volume, faces pointing the other way. It needs a stricter
  key.
- **Background meshing (E6-02).** FreeCAD's mesher can run in the background, but it must get its own
  copy of the part, or it scribbles on the design's own data while the screen reads it.
- **A bigger miss.** Cutting a part with a plane (`Shape.slice`, used by drawings, lofts with rails and
  sheet-metal unfolding) spends 60-70 % of its time on a check that only prints a warning. The same
  small FreeCAD fix as E6-10 removes it.

### Verdicts

| id | verdict | revised saving on the Quest |
|-|-|-|
| E6-01 | confirmed; fix corrected (both parts needed, vertex hoisted out of the face loop, test in the plane's (u,v), Ring's hole check kept) | copy of the algorithm, same faces: grid 900 5.91 -> 0.16 s, rim + 900 holes 3.54 -> 0.10 s; FreeCAD today 11.5 s / 7.7 s. Only for sketches with ~100+ loops |
| E6-02 | confirmed; MeshPart needs a copy (it cleans and meshes its input in place, GIL released) | stalls 146 ms (cut), 20 ms (isInside), 683 ms (tessellate) leave the frame loop; no CPU or battery gain (+ the copy) |
| E6-03 | confirmed; (a) halves busy time but doubles the wait for the part (372-600 ms); (b) still lets one rebuild through at drag start when the cost is unknown or trivial | (a) 71-80 % -> 40-42 % busy at 149-240 ms rebuilds; (b) 1-8 % busy, one block of 10-21 frames per drag unless unknown cost counts as slow in VR |
| E6-04 | confirmed for solids; 9 of the 21 sites test faces, where the box helps nothing | solids: 807-911 -> 40-41 ms per 40 points (C++); face sites: Python helper ~0, native one with a 2D classifier unmeasured (today 3.3 ms per point on a 144-hole face) |
| E6-05 | confirmed for first-within-tol lookups; list overcounts (`rebuild.py:2030` already box-first; nearest searches need lower-bound pruning; several sites already prefilter) | 175-829 ms -> 3-6 ms per 3 lookups where the idiom is plain; boxes 9-16 ms once per shape |
| E6-06 | confirmed (costs); the key must include orientation (`isEqual`) | as stated, once the key is safe |
| E6-07 | confirmed for sketch profiles; binder profiles already build once; the GUI view provider adds one more build per `Profile` write | one face build per through-all rebuild with a sketch profile (400 circles: 8.4-12.2 s vs 3.8-4.0 s with a binder) |
| E6-08 | confirmed | as stated (1,437 -> 40,302 stored triangles on the platter; copy keeps 1,437) |
| E6-09 | refuted as stated (listed sites are first checks of new shapes) | one check per OK in `shell_ui.py:876` and `scale_ui.py:753` only |
| E6-10 | confirmed, and wider: Python `Shape.slice` pays it (60-70 % of a slice) | 0.15-2 s per section cut, slice, detail view or hatch on detailed parts |

### Costs in this area the report missed

- `Shape.slice` validates the whole solid on every call (`CrossSection.cpp:146, 316` -> validating
  `FCBRepAlgoAPI_Cut`): 14 of 20 samples, grille900 slice 3.3-3.5 s against `isValid` 2.07 s. Fission:
  `drawing.py:2903`, `loft.py:407` (8 per profile pair), `sheetmetal_unfold.py:834`. Fix: E6-10's patch.
- Bullseye's `hitTest` copies the wire's TopoShape and allocates a new `TopoShapeCache` per face pair
  (`TopoShape.cpp:342-347`): 8 of 40 samples (20 %) of a 900-loop build. It must be hoisted for E6-01's
  saving.
- GUI: `ViewProviderSketchBased::updateProfileShape` rebuilds the profile face at every `Profile`
  write and preview update (`ViewProviderSketchBased.cpp:96-132`). Fission writes `Profile` at every
  build (`extrude.py:2304`), so that is one more Bullseye per build (not measured).
- `MeshPart.meshFromShape` changes its input in place with the GIL released (`Mesher.cpp:229-231`):
  calling it on `obj.Shape` from a thread races with the main thread and drops the view's stored mesh.
- `shape_checks` keys (`hashCode` + `ShapeType` + `isSame`) ignore orientation; `face_boxes` can hand
  back a reversed shape's faces with the wrong orientation (latent).
- TechDraw detail views, geometric hatches, broken views and `DrawProjectSplit` use the same validating
  boolean constructor as sections (`DrawViewDetail.cpp:300, 319, 339`, `DrawGeomHatch.cpp:344`).
- Covered elsewhere, not missed: timeline hover's `made_by` (3.0-3.1 s platter, 11.1-11.5 s grille900
  per hover, measured here) is sweep-15's finding.

### Ranking after verification

E6-01 (with the corrected patch) stays first for designs with many sketch loops. E6-10 moves up
(slices, sections, details, hatches) and E6-07 next to it. Then E6-02 and E6-03 for VR responsiveness,
then E6-05 / E6-04 (solids) / E6-06 (with a safe key) and E6-08. E6-09 drops to two dialog sites.

### Files

`.fission180-cache/quest-native/E6-geometry-verify/`:
- `bullseye_box.cpp` (+ `.log`): copy of the Bullseye algorithm, three variants, same-faces check and
  classifier counts.
- `fm_now.py` (+ `.log`): FreeCAD face-maker timings now.
- `fm900_loop.py` + `fm900_stacks.txt` + `fm900_stacks_summary.txt`: gdb samples of the 900-loop build.
- `binder_pocket.py` (+ `.log`), `gil_probe.py` (+ `.log`), `pacing_fix_sim.py` (+ `.log`),
  `face_inside.py` (+ `.log`), `classifier_reuse_rerun.log`, `box_rerun.py` (+ `.log`),
  `element_at.py` (+ `.log`), `key_check.py` (+ `.log`), `tess_rerun.py` (+ `.log`),
  `hover_cost.py` (+ `.log`).
- `slice_probe.py` (+ `.log`) + `slice_stacks.txt`: the `Shape.slice` validation share.
- `results.txt`: every line these printed.
