# Efficiency sweep, chunk 4 (`cut_preview.py` ... `drawing_pdf_core.py`: 43 files, 28,538 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/`, `Fission180Tests/` or
`.fission180-cache/`.

## For Luca, in plain words

This chunk is a mixed bag: Delete (and Delete Face), Decal, Derive, Insert into Current Design,
the Data Panel, Display Settings (visual styles, ground, object visibility), Draft (with its live
picture), Capture Design History / base features, the document tabs, and most of the Drawing
workspace (views, sections, annotations, PDF / DXF export). Most of it runs once per command, but
a few pieces run behind your back on every change of the design, and a few commands do the
same heavy job twice. What matters most for the headset:

1. **Delete on a face builds the healed solid twice.** It first heals the solid only to check
   that it can (so it can refuse with a reason), throws the result away, then the new Delete
   Face step heals it again. Healing is the most expensive thing OpenCASCADE does here:
   0.4 s on a plate with 100 holes, 1.9 s with 225 holes, 5-6 s with 400 holes, here; so every
   Delete Face waits that long twice. Keeping the first result for the step saves one of them
   (S04-01).
2. **The red "material removed" picture is made 5 times finer than the part itself.** Press
   Pull, Extrude cuts, Split and the "Bodies to Cut" highlight redraw it after every exact
   preview; on a 231-face part that is 114,000 triangles and 3-10 s each time (24,000 triangles
   and about 0.5-1.4 s at the 3D view's own fineness). This one changes how the picture looks
   (round edges as faceted as the part's own), so it needs your OK (S04-02).
3. **Display Settings re-reads the whole design after every change.** After every rebuild,
   every move of a component and every eye click, it looks at every object of the design to
   see whether one of them must be hidden, even when nothing is hidden (the default), and then
   asks the 3D view to draw a whole extra frame. 27 ms per change on a 2,000-object design,
   about 80 ms on a 6,000-object robot, up to 16 times a second while you drag. Checking "is
   anything hidden at all?" first gives the same result for free (S04-03).
4. **A decal re-measures its whole body (volume and centre, three times) every time it is
   rebuilt**, even when you only moved the picture: 150 of the 180 ms of each rebuild on a
   351-face body (S04-04).
5. **Draft keeps old solids in memory.** While you drag a two-sided or symmetric draft, it
   remembers intermediate solids "for speed" and never lets them go after the dialog closes:
   56 MB stayed behind after one drag over 40 angles of a 150-face block (S04-05).
6. **Drawings with a section view measure every part 9 times after each change of the design**
   (copy + volume of every part, about 300 ms per section view per change on a 231-face part)
   only to find out that nothing changed (S04-06).
7. Smaller ones: the Drawing watcher and the Derive watcher scan every object of every design
   after every rebuild / undo / redo / save (12 ms and 17 ms on a 6,000-object design, 0.3 ms
   and 0.9 ms the right way, S04-07, S04-08); the Derive dialog stays in memory with copies of
   every body of the source design after it closes (S04-09); decals find their face again and
   compute their picture with more work than needed (S04-10) and redraw themselves three times
   per rebuild (S04-11); the Data Panel keeps every design picture it ever showed (S04-12);
   the "hidden edges" styles and the ground shadow are rebuilt from scratch for every body on
   every change (S04-13).

Every fix except S04-02 gives exactly the same result with less work, and names the tests that
prove it. Nothing in this chunk runs every frame of the headset by itself; the per-change ones
(3, 6, 7) run on the same thread as the headset's picture, so their milliseconds are dropped
frames while you drag something in VR.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 6 to 8 during the runs: other
agents were building), Mesa llvmpipe, no GPU. FreeCAD 1.1.4 AppImage
(`.fission180-cache/freecad/squashfs-root/usr/bin/freecadcmd -c "exec(open(script).read())"`)
for the document side, TechDraw included (it works headless); one real GUI start under
`xvfb-run` (`AppRun freecad g_gui.py`, `tools/fission180/gui_env.sh`, throw-away profile with
Fission 180 linked in as an add-on, Fission 180 workbench active) for view providers, Qt and
paints. Scripts and outputs: `.fission180-cache/quest-native/sweep/s04/` (`m_scans.py`,
`m_decal.py`, `m_decal2.py`, `m_decal_setup.py`, `m_draftlive.py`, `m_delete.py`, `m_heal.py`,
`m_cutprev.py`, `m_cutprev2.py`, `m_techdraw.py`, `m_misc.py`, `m_observers.py`,
`m_draftcache.py`, `m_hidden_edges.py`, `g_gui.py`, each with its `.out`). Times are the median
of 3 to 50 runs with min and max; because of the load, ratios and counts (calls, triangles,
entries, MB) are more reliable than the absolute times. Memory: VmRSS after `malloc_trim(0)`.
**Quest numbers are guesses**: CPython and OpenCASCADE on the XR2 Gen 2 are expected 2 to 3
times slower per core than this sandbox; nothing here ran on a headset.

## Findings (ranked by expected saving on the Quest)

| id | what | cost | when | saving (sandbox) |
|-|-|-|-|-|
| S04-01 | Delete Face heals the solid twice (check, then the step) | freeze | per operation | 0.4 s (106 faces), 1.9 s (231), 5-6 s (406) per delete |
| S04-02 | cut / highlight picture meshed at 5.7 degrees (the view: 28.65) **(look change)** | freeze, GPU, RAM | per operation | 0.2-8 s per preview, 4.7x fewer triangles |
| S04-03 | Display Settings scans every object and forces a frame on every change | CPU, GPU | per event | 27 ms (2,000 objects), ~80 ms (6,000) + 1 frame |
| S04-04 | a decal measures its body's volume twice and centre once per rebuild | freeze | per operation | ~145 of 180 ms per rebuild (351 faces) |
| S04-05 | Draft's caches pin intermediate solids for the whole session | RAM | per operation, kept | 56 MB after one 40-angle drag (150 faces) |
| S04-06 | section views copy and weigh every part 9 times per design change | CPU | per operation | ~300 ms per section view per change (231 faces) |
| S04-07 | drawing.all_pages scans every object on every rebuild of every design | CPU | per operation | 3 -> 0.06 ms (2,000), 12 -> 0.25 ms (6,000) |
| S04-08 | Derive scans every object per undo / redo / save / activation; re-hashes the source file | CPU | per event | 17 -> 0.9 ms (6,000 objects); 17 ms per 20 MB per check |
| S04-09 | the closed Derive dialog keeps copies of every source body | RAM | per operation, kept | ~1.1 MB per 400-face body of the source |
| S04-10 | decal: face found again with full scans; normals recomputed per triangle corner | freeze | per operation | 10-150 ms per decal rebuild (351 faces) |
| S04-11 | a decal's picture is rebuilt 3 times per rebuild (4 for Opacity) | CPU | per operation | 2 of 3 rebuilds (~2.6 ms per 350 triangles) |
| S04-12 | Data Panel keeps every card picture it ever showed | RAM | per event, kept | 36 KB per design listed, unbounded |
| S04-13 | hidden-edge styles / ground shadow rebuilt for every body on every change | CPU | per event (non-default) | 20-29 ms per 231-face body per change |

### S04-01 Delete Face builds the healed solid twice (freeze; per operation)

- When: every Delete of faces of a solid (Delete key or right-click Delete with faces selected,
  SOLID tab), and every face picked or dropped in Edit Delete Face.
- Evidence: `delete.py:659-664` `delete_faces`: `heal(feature.Shape, faces)  # refuse before
  anything is added`, result thrown away, then `bodies.insert_after_tip` makes the step;
  `delete.run` recomputes (`delete.py:484`, `timeline_ops.recompute(doc)`) and the step's
  execute `DeleteFaceFeature._build` (`delete.py:575-591`) runs
  `obj.Shape = heal(base.Shape, faces, refine=bool(obj.Refine))`: the same base (the new step's
  BaseFeature is the old Tip, `feature`) and the same faces (`source.Shape.getElement(name)`,
  source = `feature`), Refine True by default (`delete.py:557-563`). Edit Delete Face does the
  same: `delete_ui.py:167-172` heals to check, then the preview recompute heals again.
  `heal` (`delete.py:627-656`) = `shape.defeaturing(faces)` + `healed.isValid()` +
  `removeSplitter()`.
- Cost (`m_heal.py`, `m_delete.py`; a 200 x 200 x 10 plate with N holes, deleting one hole's
  face): 106 faces 403-436 ms (defeaturing 325-351, isValid 113-123, removeSplitter 5-7);
  231 faces 1,860-2,027 ms (defeaturing 1,432-1,617, isValid 509-643); 406 faces
  5,098-6,137 ms. Each Delete Face pays it twice today. Quest: 1-18 s more per delete (guess).
- Fix (same shape): a one-entry memo in `delete.py`, the pattern of `drafting._volume`
  (`drafting.py:1122-1135`): key = (`shape.hashCode()`, the shape's Placement as a tuple,
  tuple of each face's `hashCode()`, `refine`); keep (key, shape, faces, healed); `heal()`
  returns the kept `healed` when the key matches and `kept.isSame(shape)` and every kept face
  `isSame` the asked one; only successful heals are kept (a refusal raises before any step is
  made). One entry, replaced by the next heal, so at most one solid is held.
- Saving: one full heal per Delete Face and per Edit Delete Face pick: 0.4 / 1.9 / 5-6 s on
  these parts.
- Risk: low. If the base recomputes between the check and the step, its hashCode changes and the
  step heals as today. OpenCASCADE is not asked twice for the same thing, so the result is the
  very solid the check made.
- Test: GUI scenarios that delete faces (`Fission180Tests/gui/scenarios/surface4_step_part.py`,
  `direct_step_box.py`, `direct_base_feature.py`, `journey_surface.py`), plus a headless check:
  `heal(s, f)` twice returns the same object, and its face count and volume equal a fresh
  `heal` with the memo cleared; a timing line in `m_heal.py` style for the saving.
- **Verification (2026-12-14): CONFIRMED; fix safe, with two changes.** A real `delete.run`
  headless (`.fission180-cache/quest-native/sweep/v04/v_delete.py`, `.out`), `heal` wrapped
  to record its inputs: exactly 2 calls per Delete Face, both on a plain solid (adopted into a
  body first) and on a body's Tip; both calls get the same shape `hashCode()`, Placement, face
  `hashCode()`s and `refine=True`; `isSame` holds for the shape and every face; the step ends
  Up-to-date with the check's volume. One heal took 85-113 ms (31 faces) and 572-831 ms
  (106 faces) here, so the memo would hit and the saving stands. Edit Delete Face: every pick
  runs `apply` (the check, `delete_ui.py:167-172`) and then `preview.recompute`
  (`bodies_panel.py:252-270`), confirmed. Changes to the fix: (1) `run` checks every body's
  faces first and recomputes once at the end (`delete.py:470-484`), so a one-entry memo saves
  only the last body of a multi-body delete: keep one entry per checked shape for the
  command; (2) drop an entry when it is used (the execute is its only reader), so no solid
  stays pinned after the command.

### S04-02 The red cut picture and the blue "Bodies to Cut" picture are meshed 5 times finer than the part (freeze, GPU, RAM; per operation) - changes the look, needs Luca's OK

- When: every exact preview of Press Pull pushing a face in (`presspull_ui.py:1016-1048`, the
  removed material is `tool.copy()`, `:1024`), every exact preview of a cutting Extrude /
  Revolve / Sweep / Loft (`bodies_row_ui.py:277-294` `show_cut`), Split's tool
  (`split_ui.py:288`), each time the "Bodies to Cut" row becomes active (one mesh per listed
  body, `bodies_row_ui.py:223-250`, bodies passed as `bodies.global_shape` copies), Extrude to
  Face's snap mark (`extrude_to_face.py:165`).
- Evidence: `cut_preview.py:60-61` `shape.tessellate(max(0.002 * size, 0.005))`. FreeCAD's
  `tessellate` meshes with an angular deflection of `min(0.1, 5 x tol + 0.005)` = 0.1 rad
  (5.7 degrees) (`src/Mod/Part/App/TopoShape.cpp:224-231`, `:3651-3667`), while the 3D view
  draws the part with `MeshDeviation` 0.2 ((X+Y+Z)/300 x 0.2 mm) and `MeshAngularDeflection`
  28.65 degrees (`src/Mod/Part/Gui/ViewProviderExt.cpp:935-953`). The shapes handed in are
  fresh booleans or copies, so they carry no triangles: everything is meshed from scratch, then
  every point is turned into a Python tuple (`cut_preview.py:63`), the index built in a Python
  loop (`:65-68`) and every edge discretized (`:89-97`).
- Cost (`m_cutprev.py`, `m_cutprev2.py`; plates with holes): 31 faces: 12,712 triangles,
  tessellate 121-251 ms; with the 3D view's parameters 2,712 triangles, 32-52 ms. 231 faces:
  114,312 triangles, 3.3-9.8 s (two loaded runs); view's parameters 24,312 triangles,
  0.52-1.42 s. Python conversions on top at 231 faces: 22-25 ms (points) + 7-8 ms (index) +
  25-40 ms (outline). The 114k triangles are drawn twice per frame (normal and x-ray layer,
  `cut_preview.py:122-131`) for as long as the dialog is open; in VR, twice per eye.
- Fix: mesh with the 3D view's own settings:
  `MeshPart.meshFromShape(Shape=shape, LinearDeflection=(X+Y+Z)/300*dev,
  AngularDeflection=math.radians(ang), Relative=False)` with `dev`, `ang` read from
  `User parameter:BaseApp/Preferences/Mod/Part` (`MeshDeviation` 0.2, `MeshAngularDeflection`
  28.65, as the view provider reads them), points and facets from `mesh.Topology`.
- Saving: 70-90 % of the preview's meshing (0.1-0.2 s on a small part, 3-8 s on a 231-face
  part) per exact preview; 4.7 times fewer triangles in RAM and on the GPU while the dialog is
  open.
- Risk / behaviour: **not identical**: the red and blue pictures' round edges get as faceted as
  the part's own drawing (28.65 degree steps instead of 5.7). Bounding boxes are unchanged
  (tests read `CutPreview.shape`'s BoundBox, `cut_preview.py:112`). Needs Luca's OK; if he says
  no, keep the deflection and only do the identical parts (no saving worth the change).
- Test: `extrude_cut_xray.py`, `extrude_cut_drag_live.py`, `extrude_presspull_*.py`,
  `bodies_split.py`, `extrudeface_*.py` (they find the nodes by name and read the shape's box),
  plus a screenshot comparison by Luca.
- **Verification (2026-12-14): CONFIRMED as a cost; the fix changes the look (as the report
  says), so it is not a no-change fix.** `cut_preview.py:60-61` as quoted; the angular limit
  is `defaultAngularDeflection` (`TopoShape.cpp:224-231`) used by `getFaces`
  (`:3651-3667`); the view's own meshing reads `MeshDeviation` / `MeshAngularDeflection`
  (`ViewProviderExt.cpp:942-943`) and meshes at `Part::Tools::getDeflection` and that angle
  (`:1079-1109`, `Tools.cpp:890-897`). The callers hand in fresh shapes or copies
  (`presspull_ui.py:1024` `tool.copy()`; `extrude_bodies.before_shape` defaults to
  `copy=True`, `extrude_bodies.py:494`). The triangle counts are in `s04/m_cutprev2.out`.
  One correction: "Bounding boxes are unchanged" is not true for round shapes. Both meshes
  are stored on the shape, and FreeCAD's `BoundBox` then comes from the mesh nodes with the
  gap removed (`TopoShape.cpp:1132-1133`). Measured in `v04/v_cutbox.py` (`.out`): an r5
  cylinder tool's XMax is 4.9987 today and 4.9914 with the proposed mesh; a torus's ZMax is
  9.9969 and 9.9271. `split_preview.py` compares the red tool's box at `TOL = 1e-4`
  (`:33`, `:110-125`). Its tools are flat, so it probably passes, but it must be run. The
  fix also needs `MeshPart` in the Android build.

### S04-03 Display Settings re-reads every object and forces a 3D frame after every change (CPU, GPU; per event)

- When: after every recompute of any design (each OK, each preview recompute inside a dialog,
  undo / redo), every `Visibility` or `Placement` change of any object (component drags, joint
  motion, eye clicks, VR moves), every object made or deleted (`display_ui.py:677-711`), at most
  once per 60 ms (`schedule` / `_run`, `:194-217`; it waits while the design recomputes).
- Evidence: `draw` (`display_ui.py:265-279`) runs `_detach`, then `apply_visibility(doc)`
  (`:550-580`): `for obj in doc.Objects:` `kind_of(obj)` (`:502-532`: `TypeId`,
  `getattr(obj, "Fission180Type")`, `getattr(obj, "Role")`, mostly failing attribute lookups)
  for every object, even when Object Visibility hides nothing (the default:
  `_STATE["hidden"]` empty, `:60`); then `_draw` (returns at once in the default style,
  `:281-286`), then `surface_analysis_ui.cover(doc)` (`surface_analysis_ui.py:441-`) whose
  `analysed_owners` scans `doc.Objects` again (`surface_analysis.py:216-217`), then
  `ui.redraw_views(doc)` (`surface_analysis_ui.py:97-108`): `view.redraw()` for every 3D view
  = `viewport()->update()` (`src/Gui/Quarter/QuarterWidget.cpp:971-992`), a whole extra frame.
- Cost (`g_gui.py`, real GUI, default settings; design of N objects, a quarter each Part
  features, FeaturePython, components, sketches): `draw` 5.6-10.0 ms (500 objects),
  25.0-38.6 ms (2,000); of which `apply_visibility` 4.2-4.7 / 18.0-20.0 ms and `cover`
  1.2-3.4 / 5.4-5.6 ms. Paints of the 3D view: 0 in 0.4 s idle, 5 after 5 `redraw_views`
  calls: each draw adds one frame. Headless (`m_scans.py`, 6,000 objects): the visibility loop
  57.5-66.0 ms, `surface_analysis.analyses` 19.6-22.0 ms. During a component drag on a
  2,000-object design: ~27 ms of every 60 ms (45 % of the main thread) plus up to 16 extra
  frames a second. Quest (guess): 55-80 ms per draw at 2,000 objects, longer than the 60 ms
  period: no idle time left on the thread that also runs the VR frame loop.
- Fix (same result):
  (a) `apply_visibility`: return at once when `not _STATE["hidden"]` and no key of
  `_STATE["hides"]` has `k[0] == doc.Name` (then every pass computes `hide = False`,
  `held = None` and does nothing, and the trailing loop finds no key of this design).
  (b) `surface_analysis.analyses`: `doc.findObjects("App::FeaturePython")` instead of
  `doc.Objects` (analyses are `App::FeaturePython`, `surface_analysis.py:318`; same objects in
  the same order) - that file is another chunk's; 17-20 ms -> about 1 ms at 6,000 objects
  (the same change measured 16.9 -> 0.9 ms for `derive.masters`, S04-08).
  (c) Ask for the extra frame only when `draw` changed something: `_detach` removed a node,
  `_draw` added one, `apply_visibility` inserted or removed override nodes, or `cover` held or
  restored a face style (make it return that).
- Saving: ~23 ms of CPU and one 3D frame per change at 2,000 objects; ~80 ms per change at
  6,000 (headless).
- Risk: (a), (b) none. (c) low: `redraw_views` was added because a change inside a view
  provider's own nodes "did not always reach the screen until the next mouse move"; it stays
  for every change that touches nodes.
- Test: `navbar_display.py` (styles, object visibility, ground), `neon_scene.py`, the surface
  analysis scenarios (cover / uncover), `check_waits.py`; the g_gui.py numbers again.
- **Verification (2026-12-14): CONFIRMED; do (a) and (b), and leave (c) out until a GUI run
  proves it.** The code is as described: the observer is at `display_ui.py:677-711`, added
  once by `enable` (`:728-730`); `schedule` / `_run` is at `:194-217`; `draw` at `:265-279`;
  the loop at `:550-580`. `hide` needs a switched-off kind and `_STATE["on"]` (`:557`). (a)
  gives the same result: with `_STATE["hidden"]` empty every pass computes `hide = False`, and
  only held keys (none for this design) or deleted objects are acted on (`:579-581`). (b)
  gives the same list: `Document::findObjects` keeps document order and uses `isDerivedFrom`
  (`src/App/Document.cpp:3694-3727`). An `App::` type never imports a module
  (`src/Base/Type.cpp:113-116`), and analyses are only made as `App::FeaturePython`
  (`surface_analysis.py:318`). (c) cannot be proven the same headless. Today `draw` asks for
  a frame 60 ms after every recompute, whatever changed. The reason given for that call
  (`surface_analysis_ui.py:98-99`: changes "did not always reach the screen until the next
  mouse move") may also cover changes `draw` did not make. (a) and (b) save about 22 of the
  27 ms at 2,000 objects (`s04/g_gui.out`: `apply_visibility` 18.0-20.0 ms, `cover`
  5.4-5.6 ms, most of it the analyses scan, `s04/m_scans.out`). The forced frame stays.

### S04-04 A decal weighs its whole body three times on every rebuild (freeze; per operation)

- When: every recompute of a decal: its OK, each value typed or handle released in the Decal
  dialog (`decal_ui.py:516-520` apply -> schedule), each change of its body (the decal is a
  later step), stale decals after undo / redo (`decal_ui.py:708-713`).
- Evidence: `decal.build` (`decal.py:807-820`) -> `remember_face(obj, face)` (`:634-647`) ->
  `face_record(face, point, shape)` (`:427-447`) -> `_mass(shape)` (`:450-462`):
  `total = sum(s.Volume for s in solids)`, then per solid
  `s.CenterOfMass * (s.Volume / total)`: two Volume and one CenterOfMass integrations of every
  solid of the body, each time, even when only the decal's own options changed (the body is
  the same shape). `_likeliest` (`:513-522`) calls `_mass` again when the face moved.
- Cost (`m_decal2.py`, a 351-face body, a 64 x 32 mm decal on its cylinder): `decal.build`
  179-183 ms, of which `_mass` 132-195 ms (one Volume 45-68 ms, one CenterOfMass 51-72 ms);
  the whole recompute 202-272 ms. `m_misc.py`: `_mass` on a 231-face plate 62 ms, with each
  Volume read once 43-45 ms, identical values.
- Fix (same numbers): (a) read each solid's Volume once (list); (b) keep (volume, centre) for
  the last 4 shapes like `drafting._volume` (`drafting.py:1122-1135`: key
  `(hashCode(), ShapeType)` plus `kept.isSame(shape)`), used by `face_record` and
  `_likeliest`.
- Saving: ~145 of ~180 ms per decal rebuild when the body did not change (every dialog step);
  a third of `_mass` (~20-50 ms) when it did.
- Risk: none (same integration on the same shape; the memo keeps 4 shapes).
- Test: `misc_decal.py`, `fixdecal_body_move.py`, `fixdecal_face_change.py`,
  `fixdecal_components.py`, `fixdecal_joints.py`, `fixdecal_reopen.py`;
  `Fission180Tests/unit/test_misc_cores.py`; the FaceRecord JSON compared before / after.
- **Verification (2026-12-14): CONFIRMED; the fix is safe.** The call chain is as quoted
  (`decal.py:807-820` -> `:634-647` -> `:427-447` -> `:450-462`). Volume is read twice per
  solid (in the `sum`, then in the loop) and CenterOfMass once. `body_shape` returns
  `body.Shape` itself (`decal.py:143-150`). Two reads of an unchanged document shape give the
  same `hashCode()` (seen in `v04/v_delete.out`), so the memo hits on every dialog step.
  `isSame` compares the Location too, so a moved body misses the memo, which is right because
  its centre changed. The profile in `s04/m_decal2.out` shows `build` 215 ms, of which
  `_mass` takes 144 ms.

### S04-05 Draft's caches keep intermediate solids for the rest of the session (RAM; per operation, kept)

- When: every Draft with Two Sides / Symmetric / a parting line (two hinge groups), each angle
  dragged or typed, each trial angle of the steepest-angle search; DraftFeature recomputes.
  Nothing is let go when the dialog closes.
- Evidence: `drafting._face_at` (`drafting.py:962-998`) stores `_FACE_AT[key] = (found,
  shape)` "the shape is kept" for every (shape, point); for the second hinge group it is called
  on the first group's result, a new solid per angle (`_draft_shape` `:937-939` ->
  `_scratch` `:1013-1020`). Cleared only past 256 entries (`:996-997`).
  `draft_walls._cached` (`draft_walls.py:98-121`) keeps `(names, shape)` per
  (shape, names, pull), cleared only past 256 entries. `draft_ui.DraftPanel.cleanup`
  (`draft_ui.py:1509-1516`) clears neither (nor `_RESULTS`, 8 entries, `drafting.py:841-849`).
- Cost (`m_draftcache.py`, a 150-face block, symmetric draft of its 4 outer walls, 40 angles
  as a drag would give, 33 of them valid): RSS +72 MB; afterwards `_FACE_AT` holds 35 entries
  pinning 9 distinct solids, `draft_walls._CACHE` 73 entries; clearing the caches gives back
  56 MB. The caps allow 256 entries each: several hundred MB on bigger parts (guess, scaled).
- Fix (same results; caches only make repeats faster): `drafting.forget()` clearing
  `_FACE_AT`, `_RESULTS`, `_UNPLACED`, `_VOLUMES` and `draft_walls._CACHE`, called from
  `DraftPanel.cleanup` and when a design closes. Optionally lower both caps to 64.
- Saving: 56 MB per drag session measured; bounded instead of up to 256 pinned solids.
- Risk: none for results; the next Draft dialog builds what it needs (a new part would anyway).
- Test: `draft_live.py`, `draft_live_fixes.py`, `draft_curved.py`, `perf_draft.py`,
  `book_modifyb_draft.py`; RSS before / after closing the dialog in `m_draftcache.py` style.
- **Verification (2026-12-14): CONFIRMED; the fix is safe.** The code is as quoted
  (`drafting.py:962-998`, cleared only past 256 at `:996-997`; `draft_walls.py:98-121`). A
  grep for `_FACE_AT`, `_CACHE`, `_RESULTS`, `_UNPLACED` and `_VOLUMES` finds no user outside
  these two modules, and `DraftPanel.cleanup` (`draft_ui.py:1508-1516`) clears none of them.
  The 56 MB freed in `m_draftcache.py` also counts `_RESULTS` (`:50`), which the fix clears
  too. Clearing is safe because each entry is removed together with the shape it pins, so no
  stale key can outlive its shape. The step is already computed by the live preview before
  `finish_ok` calls `cleanup` (`draft_ui.py:1488-1489`, `pickpanel.py:572-577`). A later
  recompute only loses speed, never changes a result.

### S04-06 Section views copy and weigh every part they show 9 times after each change of the design (CPU; per operation)

- When: after every recompute of a design that has a drawing with a straight section view,
  whatever changed: `drawing_ui.refresh_drawings` (`drawing_ui.py:425-445`) runs
  `drawing.refresh(page)` (-> `refresh_depth(view)`, `drawing.py:1218-1225`, `:2492-2501`) now,
  when TechDraw has drawn (`:495-506`) and 1.5 s later; each of the two later passes starts a
  `_watch_depth` chain at 3, 6 and 12 s (`:512-529`) that calls `refresh_depth` again: 9 runs
  of `drawing_depth.refresh` per section view per recompute.
- Evidence: `drawing_depth.refresh` (`drawing_depth.py:514-553`) builds, before comparing its
  signature (`:531-533`), `_whole(_sources(section))` (`:58-71`: `bodies.global_shape(src)`,
  whose default `copy=True` copies every source, `bodies.py:332-365`) and
  `_fingerprint(whole)` (`:74-90`): `whole.Volume` of all of them. `cut_centre` (`:147-160`)
  does the same.
- Cost (`m_techdraw.py`, TechDraw headless, a 231-face part in one view): `_whole` 11.6-12.3 ms
  (with `copy=False` 0.8-1.2 ms), `_fingerprint` 23.8-25.0 ms: ~36 ms per run, ~330 ms per
  section view per recompute on one 231-face part; an assembly view multiplies by its parts.
- Fix (same signature strings, same decisions): (a) `bodies.global_shape(src, copy=False)` in
  `_whole` (it only reads: compound, BoundBox, Volume, `common`); (b) keep the fingerprint per
  sources' identity (tuple of each source shape's `(hashCode(), Placement)`, kept shapes
  `isSame`, a few entries), so `Volume` is integrated once per change of a source.
- Saving: ~8 Volume integrations and 9 copies per section view per recompute (~300 ms here).
- Risk: none.
- Test: `drawing2_sections.py`, `drawing2_update.py`, `drawing2_reopen.py`,
  `drawing2_breakout.py`, `book_drawings_views.py`, `drawing_pdf_layers.py`.
- **Verification (2026-12-14): CONFIRMED as a cost. The fix as written is NOT the same, and
  (b) misses a case.** The 9 runs are right. `refresh_drawings` runs `refresh(page)` at once
  (1). `_refresh_when_drawn` runs it again (2) and starts a `_watch_depth` chain at 3, 6 and
  12 s (3-5). The 1.5 s pass runs it (6) and starts another chain (7-9)
  (`drawing_ui.py:425-445`, `:495-506`, `:509-529`). `drawing.refresh` calls `refresh_depth`
  for every view (`drawing.py:2492-2501`). Problems with the fix:
  (a) A shape that is not copied keeps the 3D view's mesh, and FreeCAD's `BoundBox` then
  comes from the mesh nodes (`TopoShape.cpp:1132-1133`, the gap is set to 0). The copy has
  no mesh, so it gives the exact box. Measured in `v04/v_bbox.py` (`.out`): a torus is 54.1196
  wide exact and 50.0000 with a mesh; a sphere is 20.0000 and 19.9878. So the fingerprint
  strings change, and they flip when a source gets or loses its mesh (shown or hidden),
  which sets off a full `hidden_lines` run. (a) also saves nothing when the source or its
  component has a Placement, because `global_shape` copies then anyway (`bodies.py:360-364`).
  (b) `global_shape` also applies the parent component's global Placement
  (`bodies.py:359-364`). A key made only of each source's own (`hashCode`, Placement) would
  keep an old fingerprint after a component is moved, and the section's lines would not
  update.
  The same saving, done safely: keep the copies and key the fingerprint memo by each source's
  (`src.Shape.hashCode()`, `src.Shape.Placement`, parent global Placement), with kept shapes
  checked by `isSame`. Compare the signature first, and build `_whole` only when it changed.

### S04-07 drawing.all_pages scans every object of a design on every rebuild of every design (CPU; per operation)

- When: `drawing_ui`'s watch (`_Observer`, `drawing_ui.py:354`) calls `drawing.drawings(doc)` after
  every recompute of every open design, with or without drawings (`drawing_ui.py:362-367`), so also after each preview
  recompute inside any dialog; `_align` on every X / Y change of a view or annotation (each
  step of dragging a view on a sheet, `drawing_ui.py:383-412`); the refresh passes of S04-06.
- Evidence: `drawing.py:136-146` `sorted([o for o in doc.Objects if o.TypeId == PAGE], ...)`.
- Cost (`m_scans.py`): `drawings(doc)` 2.9-3.5 ms (2,000 objects), 10.2-13.7 ms (6,000);
  `findObjects("TechDraw::DrawPage")` with the exact TypeId filter 0.05-0.06 / 0.18-0.41 ms.
- Fix (same list): `sorted([o for o in doc.findObjects(PAGE) if o.TypeId == PAGE], key=ID)`,
  as `bodies.list_bodies` does (`bodies.py:52-60`).
- Saving: ~3 ms (2,000 objects) / ~12 ms (6,000) per recompute of every design.
- Risk: none (exact TypeId kept, same sort).
- Test: `drawing_new.py`, `drawing2_sheets.py` (further sheets are pages too),
  `Fission180Tests/unit/test_drawing_book.py`, the drawing scenarios.
- **Verification (2026-12-14): CONFIRMED as a cost. The fix as written costs 12 MB of RAM in
  every session without drawings.** The scan and its caller are as quoted
  (`drawing.py:136-146`, `drawing_ui.py:362-367`). But `doc.findObjects(Type)` resolves the
  type with `loadModule=true` (`src/App/DocumentPyImp.cpp:819-820`), which imports the
  type's module (`src/Base/Type.cpp:108-129`). Fission 180 loads TechDraw only when a drawing
  is made (`drawing.py:567`, `drawing_ui.py:174-183`). Checked in a real GUI start
  (`v04/g_techdraw_loaded.py`, `.out`): the Fission 180 workbench, a new design and a
  recompute leave TechDraw unloaded. Headless (`v04/v_findobjects.py`, `.out`): the first
  `findObjects("TechDraw::DrawPage")` loaded TechDraw and Measure, and RSS grew by 12.1 MB.
  The 12.16 ms maximum in `s04/m_scans.out` is that first load. Safe version: return `[]`
  when `App.Base.TypeId.fromName(PAGE).isBad()`, else use the `findObjects` version. Checked
  in `v04/v_typeguard.py` (`.out`): that test does not load TechDraw, and it is False once
  TechDraw is loaded, which opening a design with a drawing does.

### S04-08 Derive scans every object on every undo, redo, save and app activation, and re-hashes an out-of-date source each time (CPU; per event)

- When: `derive_ui._Watch` (`derive_ui.py:814-852`): every undo and redo of any design
  (`_quiet_check` -> `derive.masters(doc)`), every save (`check_all` over every open design,
  `:833-837` -> `:803-813`), every time Fission 180 comes back to the front
  (`applicationStateChanged`, `:873-886`, `:896`), every design opened (`:819-824`).
- Evidence: `derive.py:386-387` `[o for o in doc.Objects if is_derive(o)]` (a
  `getattr(obj, "Fission180Type")` per object). `derive.state` (`derive.py:463-483`) ->
  `derive_core.compare_stamp` (`derive_core.py:232-246`) hashes the whole source file
  (`file_digest`, `:212-221`) whenever the stored time / size differ; once the source was saved
  again (NEWER) the stamp is not refreshed, so every later check hashes the file again.
- Cost (`m_scans.py`): `masters` 4.5-5.7 ms (2,000 objects), 16.5-20.7 ms (6,000);
  with `findObjects("App::FeaturePython")` 0.18-0.39 / 0.86-1.38 ms (same list; masters are
  `App::FeaturePython`, `derive.py:407`). `file_digest` of a 20 MB file 16.3-17.6 ms here
  (`m_misc.py`), plus reading it (from a NAS: the network) per out-of-date Derive per check.
- Fix (same states): (a) `findObjects("App::FeaturePython")` in `masters`; (b) remember the
  digest per `(path, st_mtime, st_size)` in a small dict in `derive_core` (a changed file has a
  new time or size, so it is read again).
- Saving: ~5 / ~17 ms per undo, redo, save, activation at 2,000 / 6,000 objects; one hash per
  change of the source instead of one per check.
- Risk: none.
- Test: `misc_derive.py` (out-of-date note after the source is saved, Update Derive, undo);
  a headless check that `state()` answers NEWER / UP_TO_DATE as before with the memo.
- **Verification (2026-12-14): CONFIRMED; the fix is safe.** The triggers are as quoted
  (`derive_ui.py:814-852`, `:871-896`). `slotStartSaveDocument` also calls `masters` on
  every save (`:826-831`). Masters are only made as `App::FeaturePython`
  (`derive.py:407`). An `App::` type never imports a module (`src/Base/Type.cpp:113-116`),
  and the list keeps document order (`src/App/Document.cpp:3710-3726`). The file hash:
  `compare_stamp` hashes the file whenever the time or size differ, and keeps no new stamp
  while the file stays NEWER (`derive_core.py:232-246`), so every check hashes it again.
  Keying the hash memo by (path, mtime, size) relies on what `compare_stamp` already relies
  on. A rewrite with the same time and size is already read as UP_TO_DATE without hashing.
  Keep at most one entry per path.

### S04-09 The closed Derive dialog keeps copies of every body of its source design (RAM; per operation, kept)

- When: after every Insert Derive / Derive / Edit Derive dialog, until the next one opens.
- Evidence: `derive_ui.py:122`, `:129` `DerivePanel.last = self`, never cleared (`cleanup`,
  `:539-546`); the panel holds `self.data` = `read_source`'s dict with `shape.copy()` of every
  body of the source design (`derive.py:159-191`, `:178`) and every sketch's geometry
  (`:206-215`). Nothing reads `DerivePanel.last` (grep: only `derive_ui.py`).
- Cost (`m_misc.py`): one copy of a 406-face solid without triangles = 1.11 MB; a source of
  50 such bodies keeps ~55 MB (guess, scaled).
- Fix: in `cleanup`: `if DerivePanel.last is self: DerivePanel.last = None` and
  `self.data = None` after the guards are removed.
- Saving: all of it once the dialog closes.
- Risk: none.
- Test: `misc_derive.py`; `Fission180Tests/gui/misc_steps.py` (reads the open dialog, not
  `last`).
- **Verification (2026-12-14): CONFIRMED; the fix is safe.** `derive_ui.py:122` (the class
  attribute) and `:129` set it. Nothing in `src/Mod/Fission180`, tests included, reads
  `DerivePanel.last`. The generic `panel()` helpers (`shell_draft_steps.py:164-170`,
  `smmore_steps.py:145-149`) are never given `DerivePanel`. Clearing in `cleanup` is safe:
  the OK path uses `self.data` in `_accept_*` before `taskui.Panel.accept` calls `cleanup`
  (`derive_ui.py:440-453`, `taskui.py:2034-2043`), and `_refresh()` afterwards does not read
  the panel (`derive_ui.py:572-583`). The size per body (1.11 MB per 406-face copy) is
  `s04/m_misc.out`'s. The 50-body total is a guess, as the report says.

### S04-10 Decal: its face is found again with whole-shape scans, and its normals are computed per triangle corner (freeze; per operation)

- When: every decal rebuild (as S04-04); the full scans when an edit of the body renamed or
  changed the decal's face (the common case after any earlier step changes).
- Evidence:
  - `follow` (`decal.py:542-580`): `_congruent` on faces in turn (hint first), each computing
    `face.Area` (an integration), `CenterOfMass`, `Vertexes`; when none matches, a second pass
    `_rigid` (`:499-510`) computes every face's `Area` again and `_congruent` again.
  - `_in_place` -> `find_face` (`:282-306`): `face.distToShape(Part.Vertex(point))` for every
    face, a new Vertex each time (`:292`); `_moved_plane` / `_resized_cylinder` the same
    (`:323-348`, `:351-392`).
  - `chained` (`:650-675`, Chain Faces is on by default): `shape.ancestorsOfType(edge,
    Part.Face)` per edge of each chained face - FreeCAD maps all edges of the whole shape to
    their faces on every call (`src/Mod/Part/App/TopoShapePyImp.cpp:945-947`) - and
    `[f for f in faces if f.isSame(other)]` over all faces per face added (`:672`).
  - `mesh` (`:763-805`): `normal_of` per triangle corner (`:789-796`) runs `_normal_at`
    (`:246-248`: a new `face.Surface` object and a projection) and `uv_of` per corner; each
    point is a corner of several triangles (526 normal calls for 348 triangles here).
- Cost (`m_decal.py`, 351-face body): `follow` with the face renamed 54-62 ms (in place 8 ms);
  `find_face` 85-176 ms; `chained` 20-23 ms; `mesh` 44-52 ms. Normals and uv memoised per point
  with the Surface read once: `mesh` 37-46 ms (8-face body: 18.3-19.2 -> 9.2-9.8 ms); the
  points, uv, normals and triangles were compared and are identical.
- Fix (same answers): (a) `find_face` & co.: one `Part.Vertex`; skip a face whose BoundBox
  enlarged by `max(tol, slack)` does not hold the point (the box distance is a lower bound;
  `drafting._face_at` uses the same test, `drafting.py:973-978`). (b) `follow`: each face's
  `Area` once per call (dict by index), `surface_kind` and the vertex count before `Area`.
  (c) `chained`: one edge -> faces map per call (one pass over `shape.Faces`, edges grouped by
  `hashCode()` and confirmed with `isSame`), a `hashCode` -> face dict for `same`. (d) `mesh`:
  per face, `surface = f.Surface` once, normals and uv memoised by point tuple.
- Saving: ~5-10 ms per rebuild (normals) always; 50-150 ms per rebuild after the body changed
  (351 faces); grows with the face count.
- Risk: low; (a) relies on OpenCASCADE's boxes holding their faces (they are enlarged by the
  triangulation deflection and tolerances).
- Test: `fixdecal_face_change.py`, `fixdecal_face_gone.py`, `fixdecal_body_move.py`,
  `misc_decal.py`, `test_misc_cores.py`; the mesh lists compared as in `m_decal.py`.
- **Verification (2026-12-14): CONFIRMED as a cost. Fixes (b), (c) and (d) are safe; (a)
  rests on a wrong reason and needs a larger margin.** The code is as described: Area is read
  in `_congruent` and in `_rigid` (`decal.py:473-510`), a new Vertex per face (`:292`), and
  `ancestorsOfType` maps the whole shape on every call
  (`src/Mod/Part/App/TopoShapePyImp.cpp:945-947`). (a) FreeCAD does NOT enlarge boxes by the
  deflection. `getBoundBox` sets the gap to 0 after `BRepBndLib::Add`
  (`TopoShape.cpp:1132-1133`). On a shape that carries the 3D view's mesh, which every body
  in the GUI does, a face's box can lie inside the face. Measured (`v04/v_facebox.py`,
  `.out`): a round face's box stopped at ZMax 29.9589 while the face reaches 30.0000. Whole
  shapes: `v04/v_bbox.out`. `drafting._face_at` is safe because it falls back to a full
  `distToShape` scan (`drafting.py:985-993`). `find_face` has no fallback. Today the margin
  `max(tol, slack)` is usually larger than that shrink, because `slack` is half the decal's
  smaller side (`decal.py:315-320`), but nothing guarantees it: a tiny decal or a coarse
  MeshDeviation preference would skip the right face. Add the mesh deflection to the margin,
  e.g. the box's (X+Y+Z)/300 times the larger of 0.2 and the Part MeshDeviation preference.
  (c) Build the map in `shape.Faces` order, with no repeats by `isSame`, as
  `ancestorsOfType` returns them (`TopoShapePyImp.cpp:948-958`), so `found` keeps its order.
  In passing: `mesh` runs `f.tessellate(size/1000)` on the body's own faces
  (`decal.py:776-783`). That replaces the 3D view's mesh on those faces of the document
  shape with a finer one (RAM). This was not measured; it is for wave 2 to check.

### S04-11 A decal's picture is rebuilt three times per rebuild (CPU; per operation)

- When: every decal recompute (3 rebuilds of its Coin picture), an Opacity change (4).
- Evidence: `decal._set_mesh` (`decal.py:822-831`) writes MeshPoints, MeshUV, MeshNormals,
  MeshTriangles; `ViewProviderDecal.updateData` (`decal_ui.py:196-200`) runs `_update` for
  MeshPoints, MeshUV, MeshTriangles (and Opacity, ImageFile). `_update` (`:156-183`) re-reads
  the four lists, builds Python lists and the index, rewrites four Coin fields (each write
  invalidates the decal's render caches) and re-runs `place` (`copy_places` walks the body's
  InList).
- Cost (`g_gui.py`): 3 `_update` calls per decal recompute, 4 for `Opacity = 50` and its
  recompute. One `_update` body 1.3-2.1 ms for 348 triangles (`m_decal.py`), linear in the
  triangles (a decal wrapped round a part at `size/1000` tolerance has thousands).
- Fix (same picture): in `updateData`, skip `MeshPoints` / `MeshUV` while
  `obj.Document.Recomputing` (the execute always ends with `MeshTriangles`, `decal.py:831`;
  `Recomputing` is set by `Document::recompute` only, `src/App/Document.cpp:2663`, so undo /
  redo and a single `obj.recompute()` keep all three updates); `Opacity` sets only
  `self.material.transparency`; `ImageFile` only the texture.
- Saving: 2 of 3 picture rebuilds per decal recompute, 1 of 4 field rewrites on Opacity.
- Risk: low.
- Test: `misc_decal.py` (`drawn()` counts after OK, opacity), `fixdecal_reopen.py`,
  `fixdecal_components.py` (copies drawn), undo / redo of a decal step.
- **Verification (2026-12-14): CONFIRMED; the fix is safe (low risk, small saving).**
  `updateData` (`decal_ui.py:196-200`) and `_update` (`:156-183`) are as quoted. The
  properties are written only by `_set_mesh`, all four in a row with `MeshTriangles` last
  (`decal.py:822-831`, grep). `_set_mesh` writes nothing when it has nothing to change
  (`:826-827`). `Recomputing` is set only by `Document::recompute`
  (`src/App/Document.cpp:2663`). A single `obj.recompute()` goes through `_recomputeFeature`
  and does not set it (`:3065-3082`). The counts (3 per recompute, 4 for Opacity) are in
  `s04/g_gui.out`.

### S04-12 The Data Panel keeps every card picture it ever showed (RAM; per event, kept)

- When: every folder listed and every search (up to 200 results, `data_panel_core.py:30`), kept
  for as long as the panel exists (the whole session).
- Evidence: `data_panel_ui.py:999` `self._thumbs = {}`; `_thumbnail` (`:1507-1520`) adds
  `(path, 96) -> (mtime, QIcon of a 96 px pixmap)` for every design listed; nothing removes
  entries (`refresh` resets `_counts`, `:1369`, not `_thumbs`).
- Cost: 96 x 96 x 4 bytes = 36 KB per design with a picture (computed); browsing or searching
  1,000 designs of a project folder or NAS keeps ~36 MB.
- Fix (same pictures): an LRU cap (`OrderedDict`, `move_to_end` on a hit, drop the oldest past
  ~400 entries, ~14 MB). A design not listed for a long time reads its picture from its file
  again when it comes back.
- Saving: bounded at ~14 MB instead of 36 KB per design ever listed.
- Risk: none visible.
- Test: `data_panel_fusion.py`, `book_shell_data_panel.py`, `delete_designs.py`,
  `Fission180Tests/unit/test_data_panel_core.py`.
- **Verification (2026-12-14): CONFIRMED; the fix is safe.** `data_panel_ui.py:999`,
  `:1507-1520`. The only other reader is the test helper `has_thumbnail` (`:1541-1544`). A
  listed card keeps its own QIcon, so evicting an entry never changes what is shown. A card
  picture is at most 96 x 96 (`THUMB`, `:35`; scaled with KeepAspectRatio, `:1529-1531`).
  Keep the cap at least as large as the longest listing, so a refresh does not read again
  the pictures it just read.

### S04-13 Hidden-edge styles and the ground shadow are rebuilt for every body on every change (CPU; per event, only with those settings)

- When: with Visual Style "Shaded with Hidden Edges", "Wireframe with Hidden Edges" or
  "Wireframe with Visible Edges Only", or Effects > Ground Shadow / Ground Plane on: every
  `draw` (S04-03's triggers, up to every 60 ms during drags).
- Evidence: `_draw` (`display_ui.py:281-305`) makes a new node every time; `_hidden_edges`
  (`:369-411`) discretizes every edge of every shown body at size/1500 (`:395`); `_fill`
  (`:346-366`) meshes every body; `_ground` (`:438-...`) computes `ground_box` (`:414-428`,
  a `shape.transformed` per moved body) twice (`ground_z` calls it again, `:431-432`), then moves
  every mesh point in Python (`frame.multVec(App.Vector(*p))`, `:486`).
- Cost (`m_hidden_edges.py`): hidden edges of one 231-face body (687 edges) 20-29 ms, of one
  31-face body 2-10 ms. A 50-body design: about 1 s per change (guess, scaled).
- Fix (same Coin content): keep each body's built group (lines, fill faces, shadow points)
  keyed by (body Name, Shape `hashCode()`, global Placement, style, ground offset) and reuse it
  on the next draw; rebuild only bodies whose key changed; compute `ground_box` once per draw.
- Saving: all of it for unchanged bodies (every other body during a drag of one component).
- Risk: low (Coin groups can sit under a new separator; refcounts as `group_for` makes them).
- Test: `navbar_display.py` (each style, ground shadow / plane, offset slider).
- **Verification (2026-12-14): CONFIRMED as a cost; the key as written misses the ground
  height.** The code is as described: `_hidden_edges` (`display_ui.py:369-411`); `_ground`
  calls `ground_box` and then `ground_z`, which calls it again (`:441`, `:444`, `:431-435`). `sa.mesh` keeps
  no cache (`surface_analysis.py:666-683`). The failure: every shadow point is placed at
  `z + lift` (`:487`), and `z` comes from the box of ALL shown bodies (`:431-435`). Drag one
  component below the others and the ground drops, but the reused shadows of the unchanged
  bodies stay at the old height. Fix: add `z` (and the `lift`) to the shadow's key, or build
  the shadows at z = 0 under one `SoTranslation` that each draw sets. The fill mesh also
  depends on the Part mesh preferences (`display_tolerance`), so clear the kept groups when
  they change. The per-body transform from `group_for` (`surface_analysis_ui.py:300-309`)
  is covered by "global Placement".

## Looked at and not worth changing (numbers for the record)

- Draft's live picture per mouse move (`draft_live.py:387-401`, `:523-536`): 0.19-0.38 ms for
  268 points (`m_draftlive.py`); handing numpy arrays to Coin was no faster (0.22-0.39 ms) and
  gave the same values.
- Document tabs (`doc_tabs.py:215-235`), synced every 700 ms by the ribbon
  (`ribbon_ui.py:670-673`): 0.02 ms per sync; the main window has 3,941 QObjects and
  `findChild(QMdiArea)` takes under 0.01 ms (`g_gui.py`).
- `doc_epoch.key()` 0.01 ms, `busy()` under 0.01 ms per timeline / browser poll (`g_gui.py`).
- Idle timers in this chunk: the base-feature bar (`direct_ui.py:529-532`, 500 ms, always on,
  ~0 ms per tick), "Perspective with Ortho Faces" camera watch (`display_ui.py:641-667`, 150 ms,
  only with that camera), Data Panel folder poll (`data_panel_ui.py:1125-1128`, 4 s, returns at
  once while hidden). They wake the main thread a few times a second; in VR the frame loop runs
  it 72-90 times a second anyway. Wave 2 may still stop the bar timer while no base feature is
  open (start it from `direct`'s session start) for desktop battery.
- `decal_ui.place_drawings` on every Body / Part Placement, Group, Visibility change
  (`decal_ui.py:718-734`, `:763-768`): `decal.decals` already uses `findObjects`
  (`decal.py:1010-1021`): 0.18 ms (2,000 objects), 0.85 ms (6,000).
- Python document observers with `slotChangedObject` in this chunk (doc_epoch, decal_ui,
  display_ui): 0.22-0.30 microseconds each per property change (`m_observers.py`); opening a
  1,200-object design signals 9,000 property changes: ~3 ms for these three.
- `drawing_annot.elements` fetches each view edge twice (`drawing_annot.py:156-191` and
  `drawing.edge_info`): reusing the edge saved 11 % (23.5 -> 20.9 ms, 908 elements); not worth
  it. `drawing.has_geometry` (builds every visible edge) 0.1 ms for 229 edges.
- `delete._same_element` (`delete.py:210-236`): 8-130 ms per linked sub-element (31-406 faces),
  once per Delete of a step that has dependents; reading the base's lengths once did not help in
  my runs (`distToShape` dominates; one run was disturbed by memory pressure). Not reported.
- `design_units._asked_for` disassembles the calling code on a UnitSystem change nobody asked
  for (`design_units.py:118-152`): rare, small. `dialog_fit._check` per focus change of a
  window: a loop over top-level widgets.
- Data Panel card painting (`data_panel_ui.py:77-191`) makes a few QFont / QFontMetrics /
  QColor per card per paint: not measured; the panel is a small list.
- `derive.read_doc` copies every source body (`derive.py:178`) and every sketch geometry
  (`:215`, `obj.Geometry` already hands out copies): per Derive operation; the shape copy may
  be avoidable but changes which triangulation the derived body carries: not proposed.

## Notes for other workstreams and chunks

- `surface_analysis.analyses` (`surface_analysis.py:216-217`, another chunk) scans
  `doc.Objects`; S04-03 calls it after every change. Same fix as S04-08 (a).
- `bodies_row_ui._highlight` (`bodies_row_ui.py:240-244`) hands `extrude_bodies.before_shape`
  to `BodyHighlight.show`, which calls `shape.tessellate()`: if that shape shares its
  OpenCASCADE faces with a document object, the 5.7-degree triangulation is stored on that
  object's faces until it recomputes (RAM). Guess, not checked: the owner of
  `extrude_bodies.py` should check whether `before_shape` returns a copy.
- VR (W4 / W5): `display_ui`'s forced repaint (S04-03 c) asks the desktop 3D view for a frame;
  on the Quest, with no desktop window, check whether that viewer still renders (if it is
  hidden, Qt skips the paint and only the CPU part of S04-03 remains).
- `vr_menus.py:1132-1149` reads `doc_tabs` entries every REFRESH_S while the menu is open:
  0.01-0.02 ms, fine.

## Files read (43, the whole chunk)

Read closely (every function; per-call paths traced to their callers): `cut_preview.py`,
`data_panel_core.py`, `data_panel_ui.py`, `decal.py`, `decal_core.py`, `decal_ui.py`,
`delete.py`, `delete_ui.py`, `derive_ui.py`, `design_insert.py`, `design_units.py`,
`design_units_core.py`, `dialog_fit.py`, `direct_ui.py`, `display_ui.py`, `doc_epoch.py`,
`doc_tabs.py`, `draft_live.py`, `drag_guard.py`, `drawing_annot.py`, `drawing_depth.py`.

Read for structure, then every loop, timer, observer, shape / document read and cache:
`derive.py`, `derive_core.py`, `diagnostics.py`, `direct.py`, `direct_core.py`,
`draft_live_core.py`, `draft_ui.py`, `draft_walls.py`, `drafting.py`, `drawing.py`,
`drawing_annot_core.py`, `drawing_annot_ui.py`, `drawing_breakout.py`,
`drawing_breakout_ui.py`, `drawing_core.py`, `drawing_dims_core.py`, `drawing_exploded.py`,
`drawing_export.py`, `drawing_export_ui.py`, `drawing_fits.py`, `drawing_pdf.py`,
`drawing_pdf_core.py` (the last eight: pure tables, SVG / PDF writers and dialogs that run once
per command; no timers, observers or import-time work beyond constant tables and three
precompiled regexes in `drawing_pdf.py:14-16`).

Opened outside the chunk to establish when code runs or what it costs (not audited):
`bodies.py`, `components.py`, `surface_analysis.py`, `surface_analysis_ui.py`,
`component_colors_ui.py`, `nav_core.py`, `value_limits.py`, `presspull_ui.py`,
`bodies_row_ui.py`, `extrude_to_face.py`, `split_ui.py`, `ribbon_ui.py`, `vr_menus.py`,
`drawing_ui.py`, `src/App/DocumentObject.cpp`, `src/App/Document.cpp`,
`src/App/DocumentObserverPython.cpp`, `src/Gui/View3DPy.cpp`,
`src/Gui/Quarter/QuarterWidget.cpp`, `src/Mod/Part/App/TopoShape.cpp`,
`src/Mod/Part/App/TopoShapePyImp.cpp`, `src/Mod/Part/App/Tools.cpp`,
`src/Mod/Part/Gui/ViewProviderExt.cpp`, `src/Mod/TechDraw/App/DrawViewPartPyImp.cpp`.

## Verification (2026-12-14)

An adversarial check of every finding above, by a second agent. No source file was changed,
and there were no git operations. Scratch scripts and their outputs are in
`.fission180-cache/quest-native/sweep/v04/`.

**In plain words, for Luca.** All 13 slow spots are real: the code does what the report
says, as often as it says. Five of the proposed fixes are right as written (S04-04, -05, -08,
-09, -12). S04-11 is right too, with a small saving. Six need a correction before wave 2
codes them. Without the correction they would change what Fission does or cost memory:

- S04-07: the faster object search would load the whole TechDraw module (12 MB more RAM)
  into every session that never makes a drawing. A one-line guard avoids that.
- S04-06: dropping the shape copies would make the section-view check depend on whether a
  part is shown in the 3D view. The memo key also has to include the component's position,
  or a moved component would not update the section. A safe version saves the same time.
- S04-13: reusing each body's ground shadow would leave shadows at the old floor height when
  another part moves lower. The floor height has to be part of the key.
- S04-10 (a): the "skip faces far from the point" shortcut relies on FreeCAD's boxes always
  enclosing their faces. They do not once the 3D view has meshed a shape. A slightly larger
  margin makes it safe.
- S04-03 (c): stop asking for an extra frame only after a GUI run shows nothing relied on it.
  Parts (a) and (b) are safe and give most of the saving.
- S04-01: right, but with several bodies in one Delete it saves only the last body's heal
  unless the memo keeps one entry per body. It should also drop each entry once used.
- S04-02 changes the look, as the report already says, and the cut picture's box changes by
  up to 0.07 mm on round tools.

| id | verdict | fix as written | what to change |
|-|-|-|-|
| S04-01 | confirmed (2 heals per delete, same inputs, measured) | safe | one entry per body in a multi-body Delete; drop an entry once used |
| S04-02 | confirmed | changes the look (needs Luca's OK) | boxes of round tools change too (<= 0.07 mm here); MeshPart needed on Android |
| S04-03 | confirmed | (a) (b) safe, (c) unproven | ship (a) + (b); (c) only after GUI scenarios prove it |
| S04-04 | confirmed | safe | none |
| S04-05 | confirmed | safe | none |
| S04-06 | confirmed (9 runs counted) | not the same | keep the copies; memo keyed with the parent's global Placement; build `_whole` only when the signature changed |
| S04-07 | confirmed | costs 12 MB RAM | guard: `App.Base.TypeId.fromName(PAGE).isBad()` -> `[]` |
| S04-08 | confirmed | safe | at most one digest per path |
| S04-09 | confirmed | safe | none |
| S04-10 | confirmed | (a) unsafe margin; (b) (c) (d) safe | add the mesh deflection to (a)'s margin; (c) in `shape.Faces` order |
| S04-11 | confirmed | safe (low risk) | none |
| S04-12 | confirmed | safe | cap at least as large as the longest listing |
| S04-13 | confirmed | misses the ground height | add `z` / `lift` to the shadow key (or one shared translation) |

**Coverage.** The "Files read" list names exactly the 43 files of chunk 4 in
`.fission180-cache/quest-native/sweep/chunks.json`, with none missing and none extra
(28,538 lines, the chunk's count). Checked with a script that compares the two lists.

**What was run** (sandbox: 4 shared x86_64 cores, Mesa llvmpipe, no GPU; FreeCAD 1.1.4
AppImage):
- `v_delete.py`: a real `delete.run` (plain solid, then a body's Tip), `heal` wrapped to
  record its inputs: 2 calls each, same key, `isSame` True.
- `v_bbox.py`, `v_facebox.py`, `v_facebox_dev1.py`: `BoundBox` with and without the 3D
  view's mesh. Torus 54.1196 -> 50.0000; sphere 20.0000 -> 19.9878; a round face's top
  30.0000 -> 29.9589. The shrink depends on where the mesh nodes fall: it was 0.0033 with a
  coarser MeshDeviation 1.0.
- `v_cutbox.py`: the cut tool's box after today's mesh and after the proposed one.
- `v_findobjects.py`, `v_typeguard.py` (headless) and `g_techdraw_loaded.py` (real GUI under
  `xvfb-run`, throw-away profile with Fission 180 linked in, `tools/fission180/gui_env.sh`):
  TechDraw is not loaded in a session without drawings; `findObjects` with a TechDraw type
  loads it (+12.1 MB RSS headless); the TypeId guard does not.

**Not checked here.** S04-03 (c) in a GUI scenario. The Quest-side guesses. The sweep's own
timings were not re-measured except S04-01's heal. The decal `tessellate` side effect noted
under S04-10 was not measured.
