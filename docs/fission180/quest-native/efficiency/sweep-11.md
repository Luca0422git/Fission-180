# Efficiency sweep, chunk 11 (rib ... shelling: 49 files, 28,722 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with
its tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`.

## For Luca, in plain words

The worst thing in this part of Fission 180 is a **freeze when you click a face in Shell**. To
put its blue thickness arrow on the rim of the opening, Shell compares every edge of the opening
with every edge of every face of the part, one by one. On a plate with 96 pockets (486 faces)
clicking its top face froze the program for **34 seconds** here; the same answer, worked out the
smart way, takes 1.3 s (2.0 s against 0.1 s on a 126-face part). On the Quest's phone-class
processor that freeze would be several times longer (S11-01).

Next come **sheet metal dialogs that stutter while you only move the pointer**. Hem, Bend, Join
by Bend, Corner Closure and sheet-metal Fillet/Chamfer ask "can this be picked?" every time the
pointer moves over an edge or face they do not take, and each answer measures the sheet again
from scratch: 25 to 54 ms per mouse move on a 390-face perforated sheet here. In VR the pointer
"moves" every frame, so this alone is 2 to 4 frames' worth of time per frame (S11-02). The
answer never changes while the dialog is open, so it can be remembered.

Then **previews that build the same thing twice**. Web (and Rib) build their solid once to check
it and again when the document recomputes; a Web with Extend shoots at least 32 "rays" at the part
per build, each a full boolean (45 ms each on the 486-face plate): about 3 s per preview step
here (S11-03). Scale builds the scaled part twice per preview, and each build spends 112 ms just
listing every face, edge and corner to count them, when counting costs 0.1 ms (S11-04). Shell and
Rip do the same "try it, then build it again" (S11-10).

Then **box selection** works out sample points on every face of the part, needed only for faces
that end up inside the box and only in some cases: 37 % of a 0.8 s box selection (S11-05), and
**Section Analysis** redoes its cut (a boolean per body) after every change to the design while a
section is shown, even when the cut did not move (S11-06).

Last, **start-up and idle**: the ribbon builds all 13 tabs and all 125 drop-down menus at start
(about 0.3 s and 14 MB here; the menus alone 0.16 s and 7.5 MB) though only one tab shows and VR
never shows it (S11-07); and two timers wake the processor about 8 times a second forever, even
with nothing happening, which costs battery on a headset (S11-08, S11-11). With the Body selection
priority on, every pointer move picks the scene twice (S11-09).

None of the fixes changes what you see or what gets built; each one names the tests that prove it.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 4.2 to 7.3 during the runs),
FreeCAD 1.1.4 AppImage (`.fission180-cache/freecad/squashfs-root/AppRun`), no GPU (Mesa llvmpipe
for the GUI run). Scratch scripts (not part of Fission 180), all under
`.fission180-cache/quest-native/sweep/s11/`:

- `bench_s11.py` (freecadcmd): sub-shape lists, Scale, Rib rays, Section caps, sheet metal checks,
  Selectable; results `headless_result.json`.
- `bench_shell.py` (freecadcmd): `shelling.arrow_spots` against a hashed version on four parts,
  answers compared; results `shell_result.json`.
- `gui_bench.py` + `run_gui.sh` (real FreeCAD GUI under `xvfb-run` with `tools/fission180/gui_env.sh`,
  throw-away profile, Fission 180 linked in as an add-on): object counts, timer fires over 5 s, timer
  work, hover work, box selection, ribbon build; results `gui_result.json`.
- `gui_mem.py` + `run_mem.sh`: heap bytes (glibc `mallinfo2`, C++ and Python together) of building
  the ribbon and its menus, 3 samples; results `mem_result.json`.

Times are min / median / max of n runs; the medians are quoted. Quest numbers are **guesses**
(marked so): the XR2 Gen 2 is a phone-class ARM CPU; CPython and OpenCASCADE are expected several
times slower per core than this sandbox.

Test parts: a 200 x 200 x 20 plate with 96 rectangular pockets (486 faces, 1,164 edges; its top
face has 388 edges); the same pattern as plates with 0 / 4 / 24 pockets (6 / 26 / 126 faces); a
2 mm sheet perforated the same way (390 faces) for the sheet metal checks.

A fact the whole swarm can use (measured, `headless_result.json`): in FreeCAD 1.1.4 the
sub-shape lists are expensive. On the 486-face plate `shape.Faces` took 8.7 ms, `shape.Edges`
22.0 ms, `shape.Vertexes` 14.2 ms (about 18 us per element), while `shape.countElement("Face")`
took 0.08 ms. `shape.copy()` 12.2 ms, `shape.isValid()` 97 ms, `shape.Volume` 8.4 ms,
`shape.BoundBox` 0.7 ms.

## Findings (ranked by expected saving on the Quest)

### S11-01 Shell's arrow placement compares every rim edge with every edge of the part: 34 s freeze per face click (freeze, per event)

- When: every face picked or dropped in Shell (`shell_ui.py:447` `_picks_updated` ->
  `_update_arrows`), a Direction change (`shell_ui.py:611`) and a typed value with no arrow
  (`shell_ui.py:478`). `_update_arrows` calls `shelling.arrow_spots(shape, self.names(), ...)`
  (`shell_ui.py:671`), which always looks at the first picked face (`names[0]`), so every later
  click pays again.
- Evidence: `shelling.py:442-446`: `for edge in opening.Edges: for i, face in
  enumerate(solid.Faces, start=1): ... not any(e.isSame(edge) for e in face.Edges)`. That builds
  `solid.Faces` (8.7 ms on the plate) once per rim edge and `face.Edges` for every face per rim
  edge: O(rim edges x faces x edges per face) calls into C++.
  Measured (`shell_result.json`, opening = the top face, one run each):

  | part | faces | rim edges | today | hashed | same answer |
  |-|-|-|-|-|-|
  | box | 6 | 4 | 3.2 ms | 1.8 ms | yes |
  | 4 pockets | 26 | 20 | 141 ms | 17 ms | yes |
  | 24 pockets | 126 | 100 | 1,980 ms | 112 ms | yes |
  | 96 pockets | 486 | 388 | 34,224 ms | 1,257 ms | yes |

  The hollow case (no face picked, `shelling.py:469-470`) computes `_face_middle` (a
  `CenterOfMass` for every planar face, `shelling.py:482-495`) for every face to sort them: 92 ms
  on the 486-face plate (measured).
- Saving: 33 s per click on the 486-face plate here (guess: minutes on the Quest, i.e. the app
  looks hung), 1.9 s on a 126-face part.
- Fix (same arrows): build an edge-hash index once per call, as `tangent_faces` already does
  (`shelling.py:129-149`): `faces = solid.Faces`; `by_hash[e.hashCode()] -> [(i, face, e)]` over
  every face's edges; for each rim edge take the faces whose edge `isSame` it, **sorted by face
  index** (that keeps today's tie-breaking order: rim edge order, then face index, then
  RIM_SPOTS). The version in `bench_shell.py:arrow_spots_hashed` gave identical points and
  directions on all four parts. Second step: cache the spots per (shape `hashCode()`, names,
  direction, `toward` rounded) in the panel, so a second pick of another face does not recompute
  the first face's rim. For the hollow branch: key `_face_middle` by face once per shape.
- Behaviour risk: low (same loops, same order; only the candidate faces are found by hash first).
- Test: `gui/scenarios/modify2_shell.py`, `shell_draft*.py`, `book_shell_dialogs.py`,
  `limits_shell_draft.py`, `plastic_rules.py`; a new unit test comparing `arrow_spots` old and new
  on the four plates of `bench_shell.py` (points and directions equal to 1e-12).
- **Verification (CONFIRMED, fix safe):** `shelling.py:442-446` is as quoted; the only callers are
  `shell_ui.py:447`, `478`, `611` -> `671`. `bench_shell.py:24-70` (the hashed version) drops a face
  seen twice for one rim edge and sorts by face index, so it visits faces in today's order. An index
  by `hashCode()` cannot miss a face `isSame` finds: a reversed edge is `isSame` and has the same
  `hashCode()` (`s11v/v1_result.json`: `reversed_isSame` and `reversed_hash_eq` true; `tangent_faces`,
  `shelling.py:129-149`, already relies on this). The times come from one run each, but a 27x gap is
  far beyond the noise. Caveats for the second step: `toward` follows the camera, so a spots cache
  keyed by it misses after any orbit; the hash index is the fix that counts. Any cache keyed by
  `hashCode()` must keep the shape alive and confirm with `isSame`, as `shape_checks.py:5-7, 18-30`
  does (otherwise a freed shape's address can be reused by a new one).

### S11-02 Sheet metal dialogs measure the sheet again on every pointer move over an element they refuse (freeze/cpu, per event; per frame in VR)

- When: every mouse move (every VR frame the laser moves) over an edge or face while a Hem, Bend
  (stationary face box), Join by Bend, Corner Closure or sheet-metal Fillet/Chamfer dialog is
  open. FreeCAD asks the dialog's selection gate on each move: `SoFCUnifiedSelection.cpp:879-888`
  picks on every `SoLocation2Event` and calls `Selection().setPreselect`; `Selection.cpp:837-841`
  returns early only when the element is the current preselection, and a refused element never
  becomes it (`rmvPreselect` at 841, gate at 870), so a refused element is asked again on every
  move. The gate (`hole_common.py:208-220`) calls `SmPanel.allow` -> `accept_pick`
  (`sheetmetal_bend_panel.py:281-288`, and again for another body at 316).
- Evidence (per call, 390-face perforated 2 mm sheet, `headless_result.json`):
  - Hem / Join by Bend: `sb.edge_frame(self.base.Shape, short, thickness)`
    (`sheetmetal_hem_ui.py:77`, `sheetmetal_bend_join_ui.py:99`): `ancestorsOfType` (a full
    ancestor map of the shape, `sheetmetal_bend.py:196`), `face.isInside` and `distToShape` per
    side-face edge (`sheetmetal_bend.py:228-234`), then `shape.Faces` and `isSame` for every face
    (`sheetmetal_bend.py:256-260`): **52.8 ms** median.
  - Bend, stationary box: `sb.face_thickness` (`sheetmetal_bend_ui.py:156`) loops every face and
    computes `other.CenterOfMass` for each antiparallel plane (`sheetmetal_bend.py:168-176`):
    **25.2 ms** on the top face, **32.4 ms** on a side face (the refused case).
  - Fillet/Chamfer: `sr.thickness_edge` (`sheetmetal_corner_round_ui.py:102`) loops every face
    with two `face.isInside` (`sheetmetal_corner_round.py:41-48`): **53.7 ms**.
  - Corner Closure: `sc.end_frame` (`sheetmetal_corner_ui.py:110`): `ancestorsOfType` plus
    `face_thickness` for both faces (`sheetmetal_corner.py:64-69`): not measured, by its parts
    about 50-60 ms.
  - Each of these first calls `sb.rule_values(self.body)` (`sheetmetal_bend.py:152-160` ->
    `sheetmetal.py:207-216`): JSON parse of the rules, a scan of `doc.Objects` for stray rule
    stores (`sheetmetal.py:70-83`, 102) and `ast.parse` of every rule length twice
    (`sheetmetal_core.py:203-250`): 0.37 ms with 200 objects in the design (measured).
- Saving: 25-55 ms per pointer move on such a sheet (guess: 0.1-0.25 s on the Quest), i.e. the
  difference between a pointer that follows the hand and one that drags. On a plain 10-30 face
  bracket it is a few ms, still per move.
- Fix (same answers): in `SmPanel.allow`, remember `accept_pick` results in a dict keyed by
  (box, `obj.Name`, `short`, `obj.Shape.hashCode()`, the body's rule name and its `RulesJson`
  length or text): a shape or rule change gives a new key; clear it in `_picks_updated`,
  `_move_to` and `cleanup`. Second step (also helps every build): a per-shape table of
  (face index, is plane, plane normal, CenterOfMass) cached by `shape.hashCode()` (like
  `shape_checks.face_boxes`, `shape_checks.py:37-52`) for `face_thickness`, and `rule_values`
  cached per (document, rule name, `RulesJson`).
- Behaviour risk: low (the base shape does not change while picking; the key carries its hash).
  Corner's `accept_pick` also looks at the other box's picks (`sheetmetal_corner_ui.py:113-114`):
  keep that part outside the memo.
- Test: `gui/scenarios/smmore_hem.py`, `smmore_bend.py`, `smmore_bend_two.py`, `smmore_join.py`,
  `smmore_corner.py`, `smmore_round.py`, `smmore_qa_refusals.py`, `journey_sheetmetal*.py`;
  unit `test_sheetmetal_bend_core.py`; a new scenario that hovers a refused edge 50 times and
  counts `edge_frame` calls (expect 1).
- **Verification (CONFIRMED, cost corrected for Hem / Join by Bend):** the re-ask path is real: in
  `Selection.cpp:837-839` only the current preselection returns early, and `rmvPreselect` runs at
  841. A refused gate returns 0 at 890, before `DocName/FeatName/SubName` are set (896-898), so a
  refused element is asked again on every move. But the quoted 52.8 ms `edge_frame` is the
  **accepted** path: `bench_s11.py:121-127` times an outer top edge, which Hem takes. An accepted
  element becomes the preselection and is asked once per entry. Measured here (`s11v/v2_result.json`,
  same 390-face sheet, n=5): `edge_frame` on a refused edge (the 388 edges through the thickness)
  took **1.37 ms** (1.28-1.69); on an accepted edge 55.3 ms (38.1-66.2); `ancestorsOfType` 0.56 ms.
  For Hem and Join by Bend, then, a move over a refused edge costs about 1.4 ms (faces are refused
  at once). The 55 ms is paid each time the pointer enters an accepted edge: crossing a perforated
  sheet enters many, and VR jitter at an edge boundary re-enters it. Bend's stationary box on a
  refused side face (32.4 ms, report) and sheet-metal Fillet/Chamfer `thickness_edge` on a refused
  top edge (**32.7 ms**, 31.6-38.1, measured here) are paid on every move: confirmed. Corner Closure
  (`end_frame`) was not measured. Fix: sound. Corner round's `accept_pick` also reads `self.sets`
  (`sheetmetal_corner_round_ui.py:98-100`), but `_new_set` calls `_picks_updated`
  (`sheetmetal_corner_round_ui.py:70`), where the memo is cleared, so that is covered. Keys built on
  `hashCode()` must keep the shape alive (see S11-01).

### S11-03 Web / Rib build their tool twice per preview step, each with dozens of whole-part booleans (freeze, per operation / per drag step)

- When: every preview step of the Rib and Web dialogs (value typed, thickness or depth arrow
  dragged: `rib_ui.py:482-502` -> `_changed` -> `schedule` -> `_recompute`, `rib_ui.py:331-346`),
  and every recompute of a Rib/Web step.
- Evidence:
  - `rib_ui.py:352` `rib.build(...)` runs `tool_shape(refs, options, base)` only to fail early
    (`rib.py:656`), then `preview.recompute` (`rib_ui.py:338`) runs `RibFeature.execute`, which
    builds the same tool again (`rib.py:579`). `tool_shape` ends with `_check_joins`
    (`rib.py:491-503`), a `base.fuse(tool)` that execute repeats (`rib.py:580`).
  - Each tool build shoots rays with `_hit_distance` (`rib.py:122-141`), a full
    `shape.common(segment)` boolean (`rib.py:130`): `_toward_part` 2 rays (`rib.py:309-318`;
    214, 403); a rib 2 more (`rib.py:220`); a web with Extend (on by default, `rib.py:42`)
    3 offsets x 5 fractions = **15 rays per free curve end** (`rib.py:418-431`).
  - Measured: one `_hit_distance` on the 486-face plate 45.4 ms median (30.9-56.2, n=10). A
    single straight web (2 free ends) is 32 rays = 1.45 s per tool build, about 2.9 s per preview
    step here, before the fuses (estimate from the measured ray cost; the whole step was not timed).
    One `common` of a compound of 15 rays took 299 ms, against 15 x 45 = 680 ms.
  - Both builds start from `curves.to_global(...)` (`rib.py:653`, `rib.py:574`), which deep-copies
    the base even when its placement is identity (`curves.py:52-58`; 12.2 ms on the plate).
  - `rib_ui._frame` adds 2 more rays when the arrows are rebuilt (`rib_ui.py:392`, `rib_ui.py:401`).
- Saving: half of every preview step (about 1.5 s per step on that plate here; guess 4-7 s on the
  Quest); with batched rays about a further 55 % of the ray time.
- Fix (same shapes): (1) a one-entry memo in `rib.py` for `tool_shape` keyed by
  (`[(o.Name, s, o.Shape.hashCode()) for o, s in refs]`, sorted options, the base feature's name,
  its `Shape.hashCode()` and global placement): `build()` fills it, `execute` reuses the tool and
  the `_check_joins` fuse result (keep the fused shape in the memo) instead of fusing again.
  (2) Batch each free end's 15 rays into one `common` with a compound and give every result edge
  back to the ray it lies on (point-to-line distance below 1e-9; the rays are distinct parallel
  lines). (3) `curves.to_global`: return the shape itself when the placement is identity and the
  caller only reads it (rib does not change its base).
- Behaviour risk: (1) low (same inputs, same tool object); (2) medium (a boolean of a compound may
  split a ray where two rays touch the same face edge; check every scenario's numbers); (3) low for
  rib, check other callers of `to_global` before changing it there.
- Test: `gui/scenarios/sweep_loft_rib.py`, `sweep_loft_web.py`, `sweep_loft_qa_rib.py`,
  `sweep_loft_qa_web.py`, `plastic_rules.py`; golden models with ribs/webs; a counter on
  `_hit_distance` per preview step of a one-line web (expect 32 calls, not 64).
- **Verification (CONFIRMED; fix part (2) not safe as written):** `rib_ui.py:352` `rib.build`
  runs `tool_shape` (`rib.py:656`, with the `_check_joins` fuse at 495). After that,
  `preview.recompute` (`rib_ui.py:338`) runs `execute`, which builds the tool again (579) and fuses
  again (580). 15 rays per free end are 3 offsets x 5 fractions (`rib.py:426-431`), and a one-line
  web is 2 + 30 = 32 rays per build. **Correction to (2):** with One Side thickness,
  `left, right = (t, 0.0)` or `(0.0, t)` (`rib.py:411`). The offsets `(side*left, Vector(),
  side*-right)` (426) then hold the zero offset twice, so 5 of the 15 rays per end are exact
  duplicates. "The rays are distinct parallel lines" is false there, and a batched common must
  remove duplicates first; removing them is also a free saving today, because duplicates cannot
  change `min(hits)`. Memo (1): `execute` reads options back from properties (`fp_options`) and
  refs through `_links`; a mismatch only causes a miss (safe). Keep the shapes alive (see S11-01).
  (3) changes which shape `fuse` gets (a copy keeps the element map, so names should match, but
  check them). The ~1.5 s per step is an estimate from the 45 ms ray (not timed end to end).

### S11-04 Scale counts faces by listing them, and builds the scaled part twice per preview (freeze, per operation)

- When: every Scale preview step (value typed, arrow dragged: `scale_ui.py:465-483` ->
  `schedule` -> `_preview`) and every recompute of a Scale step (an earlier step edited, undo).
- Evidence:
  - `scale.py:84-101` `_keep_names`: `len(result.Faces) == len(shape.Faces) and
    len(result.Edges) == len(shape.Edges) and len(result.Vertexes) == len(shape.Vertexes)`: six
    full sub-shape lists only to compare counts. Measured on the 486-face plate:
    `copy()` + `_keep_names` 122.4 ms against `copy()` alone 9.8 ms: **112 ms per call** in lists.
    `countElement("Face")` 0.08 ms.
  - `scale.py:107` `not shape.Faces` (8.7 ms) and `scale.py:244` `not base.Shape.Faces` in
    execute (8.7 ms), `scale.py:330` again in `make`.
  - `scale.scaled` total 308 ms (uniform, n=5), of which `isValid` about 97 ms.
  - `scale_ui.py:646` `scale.trial(self.base.Shape, ...)` builds the scaled part only to check it,
    then `scale.apply` + `quiet_recompute` (`scale_ui.py:656-659`) make `ScaleFeature.execute`
    build it again (`scale.py:256`).
- Saving: per preview step on the 486-face plate about 2 x 112 ms (lists) + 2 x 8.7 ms, and with
  the memo one more whole build (about 0.2 s): roughly 0.45 s of 0.65 s here (guess 1.5-2 s on the
  Quest).
- Fix (same shapes): (1) `_keep_names`: compare `countElement("Face"/"Edge"/"Vertex")`;
  `scaled()` and `execute`: `shape.isNull() or shape.countElement("Face") == 0` instead of
  `not shape.Faces`. (2) One-entry memo of `scaled()` keyed by (`shape.hashCode()`, `shape.Tag`,
  point, factors): execute after a trial with the same inputs returns a `copy()` of the trial's
  result (the copy keeps execute's shape independent; 12 ms) instead of rebuilding.
- Behaviour risk: (1) none (same counts); (2) low: the element map and Tag are set from the same
  base shape; check that names survive (the comment at `scale.py:85-90`).
- Test: `gui/scenarios/modify2_scale.py`, `shell_draft_scale.py`, `shell_draft_qa_scale.py`,
  `sketch_scale_dialog.py`, `book_sketch_c_scale.py`; unit `test_sketch_scale_freecad.py`; a check
  that a sketch on a scaled face keeps its face after the factor is edited.
- **Verification (CONFIRMED, split of the 112 ms corrected):** the code and the two builds per
  step are as quoted (`scale_ui.py:646`, then `656-659` -> `scale.py:256`). The test plate has
  2,426 element names, so `_keep_names` also sets `ElementMap`, and the fix keeps that work.
  Measured here (`s11v/v1_result.json`, n=5): the six lists **80.2 ms** (77.4-95.2); the
  `ElementMap` setter 22.3 ms (20.7-28.8); the getter 0.6 ms; three `countElement` calls 0.75 ms;
  the counts equal `len()` of the lists (checked). So each `_keep_names` saves about 79 ms, not 112.
  Per preview step: 2 x 79 + 2 x 8.7 + one scaled build saved by the memo (about 0.22 s after the
  count fix), roughly **0.4 s**, close to the report's 0.45 s. Memo: the trial gets
  `point_of(self._point_for_trial())`, while `execute` gets `point_of(ref)`. Key on the resolved
  vector, keep the shape alive, and return a `copy()`.

### S11-05 Box selection computes visibility samples for every face, though they are used only for faces that end up taken, and only in some modes (freeze, per operation)

- When: every window / crossing / freeform box release (`selection_ui.py:1867-1868` ->
  `_finish_box` -> `_elements_in`, `selection_ui.py:1153-1243`).
- Evidence: `_face_geometry` (`selection_ui.py:954-993`) computes, for every face of every shown
  body, `face.CenterOfMass`, two `face.isInside(...)`, `ParameterRange` and `valueAt`
  (`selection_ui.py:974-992`) before any box test. The samples are read only by `_is_visible`
  (`selection_ui.py:1257-1297`), which runs only without Select Through (`selection_ui.py:1235-1239`;
  Select Through is on by default, `selection_core.py:64`) or for faces in a box inside a command
  (`selection_ui.py:1885-1886`). `_is_visible` also recomputes per element
  `el.feature.Shape.BoundBox` (0.7 ms on the plate), the view direction and `_pixel_mm` (two
  `view.getPoint`) (`selection_ui.py:1264-1274`). Smaller: `wire.isSame(outer)` per edge instead of
  per wire (`selection_ui.py:972`); each edge is projected 3 times (two faces and the edge itself,
  `selection_ui.py:1194-1209`).
  Measured in the GUI on the 486-face plate (`gui_result.json`, n=3): window round the whole part
  781.9 ms; the same with samples skipped 491.2 ms; a 40 px crossing box 672.4 ms against 518.9 ms.
  486 `_face_geometry` calls per box.
- Saving: about 290 ms of 782 ms per box on that part here (37 %; guess 1 s on the Quest); with the
  per-box hoisting and one projection per edge more (not measured).
- Fix (same picks): keep the face on the element (`_Element` gets a `face` slot, or a list of faces
  for a body) and compute its samples the first time `_is_visible` asks (a small helper that runs
  today's lines 974-992); `_is_visible` already stops at the first visible sample, and the samples
  come in the same order. Compute `tol`, `look`, `slack` once per box and pass them in (a body's
  `feature.Shape.BoundBox` read once per candidate). Project each edge once per box through a dict
  keyed by `edge.hashCode()` with an `isSame` check (`_edge_points` does not depend on the edge's
  orientation).
- Behaviour risk: low.
- Test: `gui/scenarios/selection_box.py`, `selection_dialogs.py`, `selection_filters.py`,
  `selection_sketch.py`, `replay_04_tensegrity.py`; `check_waits.py`.
- **Verification (CONFIRMED, fix safe):** samples are read only by `_is_visible` (1276). That runs
  without Select Through (1235-1239) or, inside a dialog with Select Through, only for `faces`
  elements (`_shown_faces_first`, 1300-1315). `DEFAULT_SELECT_THROUGH = True`
  (`selection_core.py:64`). The GUI numbers are n=3 (`gui_result.json`) and their ranges do not
  overlap (699-879 against 485-497 ms). For a `bodies` element the samples of every face are joined
  in face order (1186-1189): the lazy version must produce them face by face in that order, as a
  generator, so the early stop in `_is_visible` still saves work. The edge-projection cache is safe:
  `_edge_points` (938-947) gives the same points in the same order for an edge and its reversed
  copy, and for the two faces' own copies of a shared edge (`s11v/v4_result.json`: 36 edges, 28
  shared pairs, 0 differences).

### S11-06 Section Analysis redoes every cap (a boolean per body) after every change to the design while a section is shown (cpu/freeze, per operation)

- When: after every recompute of a design with a section analysis (`section_ui.py:83-85`
  `slotRecomputedDocument` -> `schedule` -> `refresh`), after Visibility changes
  (`section_ui.py:87-93`), undo / redo (`section_ui.py:102-106`), colour or hatch changes
  (`section_ui.py:292-294`), and every step of a section drag in the dialog.
- Evidence: `refresh` (`section_ui.py:204-231`) calls `redraw` for every analysis; `redraw`
  (`section_ui.py:310-343`) calls `cut_shapes(doc)` twice (`section_ui.py:327`, `330`; each scans
  `doc.Objects` via `section.clipped_objects`, `section.py:94-113`, reading `obj.Shape` and
  `shape.Solids` of every loose solid) and, per body, `section.cap_faces` (`section.py:127-135`:
  a `common` with a plane bigger than the part) and `section.hatch_lines` (`section.py:138-169`:
  another `common`), then rebuilds the Coin nodes. Measured on the 486-face plate:
  `cap_faces` 57.3 ms, `hatch_lines` 7.0 ms, tessellation 0.1 ms. `refresh` also removes and
  re-inserts every clip node in every solid feature's root (`section_ui.py:209-227`), which makes
  Coin redo those nodes' render caches each time.
- Saving: about 64 ms per shown body per recompute here (guess 0.2-0.3 s on the Quest), whatever
  the change was (a sketch edit elsewhere, a colour); plus one doc scan per redraw.
- Fix (same picture): keep, per analysis, a cache of (body name, `shape.hashCode()`, body global
  placement, `CutPlacement` matrix) -> cap faces and (that key, spacing) -> hatch segments; redo the
  booleans only for bodies whose key changed; rebuild the Coin nodes only when faces, colour or
  hatch changed. Call `cut_shapes` once per `redraw`. In `refresh`, leave a clip node in place when
  its plane is already the wanted one (`node.plane.getValue()`).
- Behaviour risk: low (same booleans for every changed body).
- Test: `gui/scenarios/inspect_section.py`, `inspect_qa2.py` ... `inspect_qa7.py`,
  `book_modifyc_section.py`, `replay_d_section_root.py`, `replay_07_geocache.py`; a counter on
  `cap_faces` across an unrelated recompute (expect 0).
- **Verification (CONFIRMED, fix safe):** the triggers (`section_ui.py:83-106`, `292-294`) and
  `redraw` (310-343, with `cut_shapes` at 327 and 330) are as quoted. `refresh` removes and
  re-inserts every clip node on each call (209-227). `cap_faces` 57.3 ms (50.0-59.0, n=5) and
  `hatch_lines` 7.0 ms (n=3) are in `headless_result.json`. Keys: `obj.Shape` carries the body's
  placement as its location, so moving a body changes its `hashCode()`; keep the shapes alive (see
  S11-01). The hatch spacing comes from the largest diagonal among all cut bodies (325-328, 339),
  so it belongs in the hatch key, as the report says. The body colour must still be read on each
  redraw (a `ShapeColor` change triggers no refresh today either).

### S11-07 The ribbon builds every tab and every drop-down menu at start (startup, ram)

- When: once when the interface turns on (`shell.py:340` -> `_show_ribbon`, `shell.py:440-456`).
- Evidence: `RibbonWidget.__init__` makes every tab's page and every group (`ribbon_ui.py:613-633`):
  92 `GroupWidget`s for 13 tabs (shared groups such as SELECT, INSPECT, CONSTRUCT are built once
  per tab that shows them). Each `GroupWidget.refresh` builds its big buttons and its full menu
  (`ribbon_ui.py:471-485` -> `build_menu`, `ribbon_ui.py:265-329`): an icon, a tooltip watcher
  (`ribbon_ui.py:295`, `tips_ui.watch_action`) and, for ticked entries, a module import and call
  (`ribbon_ui.py:308`, `313`) per entry. Counted in the GUI: the ribbon holds 2,349 of the main
  window's 3,936 QObjects: 1,255 QActions, 125 QMenus, 432 QToolButtons (`gui_result.json`).
  Measured (`mem_result.json`, 3 samples): building a ribbon 296-341 ms and 14.1-14.2 MB of heap;
  its 125 menus alone 154-170 ms and 7.5-7.7 MB. Only the SOLID tab shows at start; VR's menus read
  `ribbon_config` and `big_entries`, not these QMenus (`vr_menus.py:276-300, 415`).
- Saving: about 0.16 s and 7.5 MB at start from lazy menus (guess 0.5 s on the Quest); about 0.3 s
  and 14 MB with lazy pages too. In a VR-only Quest session the desktop ribbon need not be built at
  all (a W5 decision).
- Fix (same menus when opened): make `GroupWidget.menu` a property that builds the menu on first
  access (`open_menu`, tests such as `gui/simres_steps.py:154` and `gui/sketch_input.py:79` read
  `widget.menu`; a property keeps that API); `refresh()` only drops the built one. Second step:
  build a tab's groups the first time `select_tab` shows it (`page_groups` and `group_widgets`
  filled then; `refresh_customization` refreshes the built ones only).
- Behaviour risk: lazy menus low; lazy pages medium (tests that look for big buttons of tabs never
  shown; `findChild(..., "Fission180Big_...")`).
- Test: `gui/scenarios/ribbon_sweep.py`, `ribbon_customize.py`, `ribbon_luca_linux.py`,
  `tips_hover.py`, `tips_solid_hover.py`, `tipsws_hover.py`, `tool_switch_any.py`, `vr_menus.py`,
  `neon_shell.py`; smoke test; unit `test_ribbon_config.py`, `test_ribbon_fit.py`.
- **Verification (CONFIRMED; lazy menus safe):** `RibbonWidget.__init__` builds a `GroupWidget` for
  every group of every tab (`ribbon_ui.py:613-633`). Each one builds its menu in `refresh`
  (482-485). `vr_menus.py` uses `big_entries`, `resolve`, `run` and `is_checked`, never
  `group_widgets` or these QMenus. Lazy menus lose nothing found here:
  - no menu action gets `setShortcut`: keys are `QShortcut`s (`shortcuts.py:159`), and
    `_park_actions` (173) only takes FreeCAD's keys off;
  - a menu built later gets the current look from `ui_icon`;
  - `open_menu` (542) and `replay_f_steps.py:418` read `.menu`, which a property keeps.

  Note on the RAM figure: it is in-use heap (`mallinfo2`, 3 samples, 14.1-14.2 MB). In
  `gui_result.json`, `rss_delta_second_ribbon_kb` is only 36, because a second ribbon reused freed
  heap. At start the saving shows as less heap growth, but the RSS saving is not measured.

### S11-08 A 150 ms timer polls the Tasks panel for as long as the interface is on (battery/cpu, idle)

- When: always while Fission 180 is on (`shell.py:350` -> `_empty_panel_on`, `shell.py:818-831`;
  `EMPTY_PANEL_MS = 150`, `shell.py:663`).
- Evidence: each tick (`shell.py:797-815`) searches the whole main window for the right overlay
  (`main.findChildren(QTabWidget, "OverlayRight")`, `shell.py:668-676`, about 3,950 QObjects to
  walk), asks `Gui.Control.activeDialog()`, lists every widget of the overlay twice
  (`_panel_shows_something`, `shell.py:679-685`; `_empty_parts`, `shell.py:688-699`). Measured:
  33 fires in 5 s idle (6.6 per second); 0.29 ms (with a design) to 0.62 ms (no design) per tick;
  `_right_overlay` alone 0.19-0.43 ms (`gui_result.json`).
- Saving: about 6.6 wake-ups per second and 2-4 ms of CPU per second at idle here (guess 10-15 ms/s
  on the Quest); the wake-ups matter more than the milliseconds on a battery device.
- Fix (same behaviour): (1) cheap: keep the overlay widget found once (re-find only when the kept
  wrapper is no longer valid), and skip the tick while the main window is hidden or minimized
  (no mouse can be over it), with one check on its Show / WindowStateChange event; (2) event-driven:
  run the check (deferred to the next event-loop turn, once) on the events that change the answer:
  `taskui` panels opening and closing, ChildAdded / ChildRemoved / Show / Hide / LayoutRequest on the
  overlay's task view and its scroll area widget (an event filter like `_OverlayTitleWatcher`,
  `shell.py:858-902`), and stop the timer.
- Behaviour risk: (1) none; (2) medium: a FreeCAD task watcher that shows content in a way not
  covered by those events would leave the panel see-through for one change; keep a slow fallback
  (e.g. 2 s) at first.
- Test: `gui/scenarios/view_wheel_strip.py` (the wheel over the empty panel strip), every dialog
  scenario (the panel must take the mouse while a dialog is open); `check_waits.py`.
- **Verification (CONFIRMED; step (1) safe):** 33 fires in 5 s matches 1000/150 = 6.7 per second.
  Each tick runs `main.findChildren` over the main window (3,936 QObjects counted,
  `gui_result.json`). When no dialog is open it also walks the overlay twice (`shell.py:679-699`).
  `_PanelForward.watch` (732-736) installs a filter only on widgets it has not seen, so
  re-checking costs nothing. Step (1) changes nothing a person sees (a hidden or minimized window
  takes no mouse). Step (2) is medium risk, as the report says. The lazy ribbon (S11-07) would
  also shorten every `findChildren` walk.

### S11-09 With the Body priority, every pointer move picks the scene twice (cpu, per event; per frame in VR)

- When: every mouse move over the 3D view (every VR frame the laser moves: `vr_pointer.py:352-387`)
  while Selection Priority is Body.
- Evidence: `_hover_moved` (`selection_ui.py:2298-2326`, a `SoLocation2Event` callback installed by
  `_watch_hover`, `selection_ui.py:2341`) calls `view.getObjectInfo(position)` (`selection_ui.py:2323`)
  right after FreeCAD's own pick of the same move (`SoFCUnifiedSelection.cpp:879-888`), whose face
  the filter gate refused (`selection_ui.py:298-307`). Measured on the 486-face plate:
  `getObjectInfo` 0.88 ms; `_hover_moved` 1.07 ms with Body priority against 0.017 ms without.
- Saving: about 1 ms per move here (guess 3-5 ms per VR frame on the Quest, out of a 11-14 ms frame).
- Fix: `FilterGate.allow` (called by FreeCAD with the top object and the sub path of its own pick on
  this move) records the last refused (document, object, sub) with a move counter; `_hover_moved`
  builds the pick dictionary from it as `_preselected_info` does (`selection_ui.py:2143-2172`; no
  point is needed: `_body_target` reads only Document, Object, ParentObject, SubName) and clears it;
  when nothing was recorded on this move, it falls back to `getObjectInfo` as today.
- Behaviour risk: medium: FreeCAD's preselection pick and `getObjectInfo` may rank overlapping
  elements differently (pick radius, edges before faces), so the lit body can differ where two
  bodies touch; a GUI check of the body lit at many positions should equal today's.
- Test: `gui/scenarios/selection_filters.py`, `body_pick_hover_combine.py`, `vr_pointer.py`,
  `selection_other.py`; a new check comparing `lit_body()` at a grid of points with and without the
  change.
- **Verification (CONFIRMED cost; the fix as written is NOT safe):** the second pick per move is
  real (`selection_ui.py:2323`; measured 0.88 ms `getObjectInfo`, n=100). But the fix rests on a
  wrong premise. FreeCAD does **not** give the gate the top object and sub path. `setPreselect`
  resolves the pick before asking (`Selection.cpp:855-870`). The resolve mode is the Python default,
  `OldStyleElement` (`int resolve = 1`, `Selection.cpp:3021`; documented at 2411), and `FilterGate`
  is installed without a mode (`selection_ui.py:414` `add(gate)`). So `FilterGate.allow` gets the
  **leaf** object and the bare element: `App::GeoFeature::resolveElement` returns `sobj`
  (`src/App/GeoFeature.cpp:155, 187, 200`), e.g. `Pad` and `Face6`. For an XLink, that leaf lives
  in the other document. A pick dict built from it has no `ParentObject` or `SubName`, so
  `_body_target` (504-525) returns `(body, body, "")`. A body inside a component would then be
  selected without the path its docstring says the view needs. A linked instance (Insert Design's
  linked copies) would light the source body in the other document. Safe variant to try: install
  `FilterGate` with `Gui.Selection.ResolveMode.NoResolve`, so the gate gets the top object and the
  full subname (`kind_of_pick` already resolves paths, 267-288). That changes what every filter
  check receives, so run all the filter scenarios. Also test the grid with bodies inside
  components and linked designs.

### S11-10 Shell and Rip also build their result twice per preview (freeze, per operation)

- When: every Shell preview that settles (`shell_ui.py:712-777`; during a drag the live picture is
  shown and the exact preview runs when the drag rests, `shell_ui.py:500-501`) and every Rip
  preview (`rip_ui.py:118-143`).
- Evidence: Shell: `shelling.trial(self.base.Shape, names, self.options)` (`shell_ui.py:744`, and
  per member body 747) builds the shell with all its checks (`shelling.py:288-391`:
  `makeThickness`, `isValid`, two `Volume`s, two exact boxes), then `quiet_recompute`
  (`shell_ui.py:774`) recomputes the step, FreeCAD's `PartDesign::Thickness` for a plain shell
  (`shelling.py:35`, 713-724), which runs `makeThickness` again in C++. Rip: `rip.build`
  (`rip_ui.py:133`, and again in `ready`, `rip_ui.py:152`) then `quiet_recompute`
  (`rip_ui.py:141`) runs `RipFeature.execute` -> `build` (`rip.py:250`). Also
  `shelling._unchanged` (`shelling.py:175-182`) lists every face of both shapes to compare counts
  and computes both volumes: 62 ms on the 486-face plate (measured), once per wall built, and up to
  14 builds in a limit search (`shelling.py:400-417`). Not measured end to end (the shell of the
  pocket plate fails in OpenCASCADE).
- Saving: one shell or rip build per preview (the biggest part of the step); 46 ms of the 62 ms in
  `_unchanged` per wall on that plate.
- Fix: `_unchanged`: `countElement("Face")` instead of the lists, and the solid's volume computed
  once per `build` and passed down (`_thick`, `_offset`, `_check`). Rip: the same one-entry memo as
  S11-04 (`build` keyed by `shape.hashCode()` and the spec; execute returns a copy). Shell with
  FreeCAD's Thickness: the trial cannot be handed to the C++ feature; keep it, but skip it when the
  same (base hash, names, options) already passed a trial (the limit search, `limit_works`
  `shell_ui.py:581-594`, has just built exactly that); for Fission 180's own ShellFeature
  (`shelling.py:614-626`) use the memo.
- Behaviour risk: low for the counts and the memo; the trial must still run whenever its inputs
  are new (it is what keeps a bad wall out of the timeline).
- Test: `gui/scenarios/modify2_shell.py`, `shell_draft_qa_shell.py`, `shell_draft_qa_sharp.py`,
  `limits_shell_draft.py`, `smmore_qa_refusals.py` (rip refusals), `flatpattern_refusals.py`,
  unit `test_shell_draft_core.py`.
- **Verification (CONFIRMED in part; the ShellFeature memo is NOT safe as written; the
  `_unchanged` saving is overstated):**
  - Rip: confirmed. `rip_ui.py:133` builds, then 141 -> `RipFeature.execute` -> `rip.py:250`
    builds again.
  - Shell: a plain shell (faces picked, Inside or Outside) is FreeCAD's `PartDesign::Thickness`.
    Fission's `ShellFeature` is used only for hollow or Both (`shelling.py:98-100`), and the report
    keeps the trial for the native one. So "one build per settled preview" applies to Rip, to
    hollow and Both shells, and to the single re-trial after a limit search.
  - ShellFeature memo: `execute` builds with `tags=wall_tags(obj)` (`shelling.py:620`). The
    trial builds without tags (`trial`, 394-397). For Both, the tags are set on the walls before
    the fuse or cut (`_tagged`, 262, 328, 339), and they decide the result's element names. Reusing
    a trial result in `execute` would give the walls other face names, the exact bug the tags fix:
    a later sketch or Press Pull loses its face. Put the tags in the key (build the trial with the
    feature's `wall_tags`) or leave ShellFeature out.
  - `_unchanged`: the 62 ms was timed as `_unchanged(shape, shape)` (`bench_shell.py:93`). That is
    the worst case: counts are equal, so both `Volume`s run too. When a wall is made, the counts
    differ and `and` short-circuits, so only the two face lists run (estimate: about 26 ms for a
    ~970-face result plus the 486-face solid, at 18 us per face). `countElement` therefore saves
    about 25 ms per wall, not 46 ms. Passing the solid's volume down saves at most one `Volume`
    (8 ms) per build.

### S11-11 The ribbon's 700 ms timer keeps checking the title and file dates while nothing happens (battery, idle)

- When: always while the ribbon exists (`ribbon_ui.py:670-673`).
- Evidence: `_refresh_title` (`ribbon_ui.py:1270-1290`) syncs the document tabs (only while
  visible), sets the title label (hidden, `ribbon_ui.py:743`) and every third tick (2.1 s) runs
  `versions_ui.out_of_date` (`ribbon_ui.py:1288-1290` -> `versions_ui.py:3117-3160`): three scans
  of `doc.Objects` (`linked_documents`, `components.list_components`, `derive.masters`) and an
  `os.stat` per linked design and Derive source. Measured: 7 fires in 5 s; 0.04 ms per tick and
  0.02 ms per `refresh_out_of_date` on a one-object design.
- Saving: 1.4 wake-ups per second at idle; the CPU is small on small designs (it grows with the
  number of objects and linked files).
- Fix (same display): skip the whole tick, not only the tab sync, while the ribbon is not visible
  (VR-only, Home hides the commands only); do the tab and title update from the signals already
  connected (`subWindowActivated`, `ribbon_ui.py:674-681`) plus a document observer for Label and
  save/recompute; keep the 2 s out-of-date check but only while the window is visible and active.
- Behaviour risk: low (the out-of-date icon may appear up to one tick later after the window
  becomes active again).
- Test: `gui/scenarios` with Out-of-Date (versions / derive scenarios), `ribbon_sweep.py`, smoke test.
- **Verification (CONFIRMED, small; fix safe if gated on visibility):** `ribbon_ui.py:670-673` and
  `_refresh_title` (1270-1290) are as quoted, and 7 fires in 5 s matches 700 ms. `_saved_date`
  (`versions_ui.py:3072-3084`) runs `os.stat`, and reads the file again only when the stamp
  changes. Nothing else reads the hidden title label or calls `refresh_out_of_date` (grep). One
  caution: the GUI tests run under xvfb with no window manager, so `isActiveWindow()` may never be
  true there. Gate the out-of-date check on visibility, plus a check when the window is activated,
  not on "active" alone, or the Out-of-Date scenarios may never see the icon.

### S11-12 Sheet metal corner checks repeat CenterOfMass for every pair of faces (cpu, per operation)

- When: every recompute of a Corner Closure with a Round/Square relief or with Extend Aligned off,
  and of sheet-metal Fillet/Chamfer steps.
- Evidence: `_flat_bases` (`sheetmetal_corner.py:384-395`) and `_lays_flat_any`
  (`sheetmetal_corner.py:398-416`) call `sb.face_thickness` per planar face, each of which computes
  `CenterOfMass` of every antiparallel planar face (`sheetmetal_bend.py:168-176`): O(faces^2)
  integrations; `corner_relief` calls `_flat_bases` twice (`sheetmetal_corner.py:453`, and via
  `_lays_flat`, 544 -> 425). `round_shape` searches `result.Edges` with `edge.CenterOfMass` per edge for
  every target (`sheetmetal_corner_round.py:79-85`). Not measured beyond `face_thickness` itself
  (25-32 ms per call on the 390-face sheet, S11-02).
- Saving: per such recompute, (planar faces - 1) x `face_thickness` cost; on the 390-face sheet
  tens of calls = seconds (estimate).
- Fix (same answers): the per-shape plane table of S11-02 (normal and CenterOfMass of every planar
  face, cached by `shape.hashCode()`), so each `face_thickness` is vector arithmetic; in
  `round_shape`, find the edge through a dict of `CenterOfMass` rounded to 1e-6 built once per
  `result`.
- Behaviour risk: low.
- Test: `gui/scenarios/smmore_corner.py`, `smmore_round.py`, `smmore_qa_reopen.py`,
  `journey_sheetmetal_tray.py`; unit `test_sheetmetal_bend_core.py`.
- **Verification (CONFIRMED with corrected scope; the `round_shape` part of the fix is NOT safe):**
  - `_flat_bases` (384-395) keeps only faces whose normal is parallel to the corner line before it
    calls `face_thickness`, so it is not O(faces^2). Measured here (`s11v/v3_result.json`, 390-face
    sheet): 2 `face_thickness` calls, **60.1 ms** (58.8-63.7, n=3). `corner_relief` runs it on two
    different solids (453, then `cut` via 544), so a per-shape cache does not carry over between
    them: about 0.12 s per relief recompute on that sheet.
  - The O(faces^2) scan is `_lays_flat_any` (398-416). It runs only with Extend Aligned off on
    flanges that are not square (276): **390 `face_thickness` calls, 11.9 s** on that sheet (n=1),
    the unfold itself not included. That is a real freeze on a rarer path.
  - `round_shape` (79-85): `result` changes after every fillet, so each result is searched once,
    and today's loop stops at the first match. A dict of all edges' `CenterOfMass` per result does
    more work, not less. Rounding to 1e-6 can also put two points 1e-7 apart into different buckets,
    where today's test (distance < 1e-6) matches them: a corner found today could be refused ("Two
    corners are too close together"). Drop that part.
  - The plane table is sound if `CenterOfMass` is computed lazily: today only antiparallel planes
    get one.

## Checked and small (no finding)

- Selection hover without Body priority: `_watch_hover` 0.014 ms and `_hover_moved` 0.017 ms per
  move; `FilterGate.allow` 0.0027 ms (`gui_result.json`). `_watch_hover` re-validates the view list
  on every move (`selection_ui.py:2329-2345`); installing the callback once in `_install` would save
  those microseconds only. `_check_lit` (120 ms) runs only while a body is lit
  (`selection_ui.py:2208-2274`).
- `_ViewFilter.eventFilter` (`selection_ui.py:1634-1668`) is on the 3D view widgets only, not
  app-wide; per event a few comparisons.
- `_with_adjacent_faces` (`selection_ui.py:1424-1461`) builds `shape.Faces` twice per neighbouring
  face of an edge under a long press (Select Other only; 9 ms per list on the plate): rare.
- `section_ui._DocWatch.slotChangedObject` (`section_ui.py:87-93`) is called for every property
  change once a section existed, returns after a string compare unless the property is Visibility.
- `selectable.apply` (`selectable.py:156-182`, after every recompute via `bodies_gui.py:313`):
  three object scans and `PropertiesList` per body; 0.28 ms for 100 bodies (`hasattr` would be
  0.085 ms). Small.
- `scale.SketchScaleWatch` (`scale.py:726-748`): deletions only.
- `search_ui` / `search_core`: every keystroke re-ranks all commands and re-lowercases each entry's
  text twice (`search_core.py:4-5, 29-30, 71-81`; `search_ui.py:113-127`); not measured; a
  per-dialog precomputed haystack would halve it. Only while the search box is open.
- `rib_ui` / `sheetmetal_flange_ui` selection observers fire on clicks only (`rib_ui.py:225-233`,
  `sheetmetal_flange_ui.py:431-439`).
- `sheetmetal_form.contour_attachment` (`sheetmetal_form.py:357-383`) lists every edge with its
  curve and vertices per contour-flange compute (22 ms list on 1,164 edges); per operation, medium
  parts only.
- `sheetmetal_unfold` already indexes edges by hash (`sheetmetal_unfold.py:385-394`); its O(faces)
  `distToShape` scan (`sheetmetal_unfold.py:592-601`) runs on an error path only.
- Every `IsActive` in this chunk is a constant or `App.ActiveDocument is not None`.
- `ribbon_config.py` is plain data: 3.0 ms to import (python3, measured). `secrets_store.py`,
  `scripts_core.py`, `scripts_ui.py`, `sheetmetal_rules*.py`, `sheetmetal_component.py`,
  `ribbon_pins.py`, `ribbon_fit.py`, `samples/SpurGear.py`: run once per command or at start, small
  inputs.
- `shape_checks.py`: bounded caches (8 validity answers, 4 face-box lists) that keep their shapes
  alive on purpose (`shape_checks.py:12-52`); fine.

## Files read (49)

Every file was opened; structure read whole, and every function that runs often read closely
(event filters, timers, gates, observers, previews, drag handlers, loops over faces and edges).
Long geometry builders that run once per step (fold, unfold, lofted, flange compute) were read for
loops over sub-shapes and repeated property reads.

1. src/Mod/Fission180/fission180/rib.py
2. src/Mod/Fission180/fission180/rib_ui.py
3. src/Mod/Fission180/fission180/ribbon_config.py (structure and TABS; data)
4. src/Mod/Fission180/fission180/ribbon_fit.py
5. src/Mod/Fission180/fission180/ribbon_pins.py
6. src/Mod/Fission180/fission180/ribbon_ui.py
7. src/Mod/Fission180/fission180/rip.py
8. src/Mod/Fission180/fission180/rip_ui.py
9. src/Mod/Fission180/fission180/samples/SpurGear.py
10. src/Mod/Fission180/fission180/scale.py
11. src/Mod/Fission180/fission180/scale_ui.py
12. src/Mod/Fission180/fission180/scripts_core.py (structure)
13. src/Mod/Fission180/fission180/scripts_ui.py (structure; startup path)
14. src/Mod/Fission180/fission180/search_core.py
15. src/Mod/Fission180/fission180/search_ui.py
16. src/Mod/Fission180/fission180/secrets_store.py
17. src/Mod/Fission180/fission180/section.py
18. src/Mod/Fission180/fission180/section_ui.py
19. src/Mod/Fission180/fission180/selectable.py
20. src/Mod/Fission180/fission180/selection_core.py
21. src/Mod/Fission180/fission180/selection_ui.py
22. src/Mod/Fission180/fission180/shape_checks.py
23. src/Mod/Fission180/fission180/sheetmetal.py
24. src/Mod/Fission180/fission180/sheetmetal_bend.py (helpers, edge_frame, face_thickness; fold skimmed)
25. src/Mod/Fission180/fission180/sheetmetal_bend_core.py (structure; pure maths)
26. src/Mod/Fission180/fission180/sheetmetal_bend_join.py (structure)
27. src/Mod/Fission180/fission180/sheetmetal_bend_join_ui.py
28. src/Mod/Fission180/fission180/sheetmetal_bend_panel.py
29. src/Mod/Fission180/fission180/sheetmetal_bend_ui.py
30. src/Mod/Fission180/fission180/sheetmetal_component.py
31. src/Mod/Fission180/fission180/sheetmetal_core.py (rules, evaluation)
32. src/Mod/Fission180/fission180/sheetmetal_corner.py
33. src/Mod/Fission180/fission180/sheetmetal_corner_round.py
34. src/Mod/Fission180/fission180/sheetmetal_corner_round_ui.py
35. src/Mod/Fission180/fission180/sheetmetal_corner_ui.py
36. src/Mod/Fission180/fission180/sheetmetal_flange.py (structure; compute's loops)
37. src/Mod/Fission180/fission180/sheetmetal_flange_ui.py
38. src/Mod/Fission180/fission180/sheetmetal_flat.py (structure)
39. src/Mod/Fission180/fission180/sheetmetal_form.py (edge_frame, contour attachment; flange maths skimmed)
40. src/Mod/Fission180/fission180/sheetmetal_hem.py (structure)
41. src/Mod/Fission180/fission180/sheetmetal_hem_ui.py
42. src/Mod/Fission180/fission180/sheetmetal_lofted.py (structure)
43. src/Mod/Fission180/fission180/sheetmetal_lofted_ui.py
44. src/Mod/Fission180/fission180/sheetmetal_rules.py (structure)
45. src/Mod/Fission180/fission180/sheetmetal_rules_ui.py (structure)
46. src/Mod/Fission180/fission180/sheetmetal_unfold.py (adjacency, traversal, checks)
47. src/Mod/Fission180/fission180/shell.py
48. src/Mod/Fission180/fission180/shell_ui.py
49. src/Mod/Fission180/fission180/shelling.py

Read for context (outside the chunk): `orbit_ui.py:383-430, 677-700`, `body_hover.py:42-104`,
`sketch_mode.py:552-575`, `marking_menu.py:250-263`, `pointer.py:69-165`,
`vr_pointer.py:40-60, 340-395, 440-570, 655-720`, `doc_tabs.py:19-137`,
`versions_ui.py:250-262, 3072-3160`, `derive.py:382-483`, `design_insert.py:84-105`,
`analysis.py:67-86`, `curves.py:52-70`, `pickpanel.py:160-260`, `hole_common.py:208-228`,
`value_limits.py:450-480`, `tips_ui.py:327-377`, `__init__.py:97-109` (`ui_icon`),
`vr_menus.py` (uses of `ribbon_ui`), `src/Gui/Selection/Selection.cpp:820-880`,
`src/Gui/Selection/SoFCUnifiedSelection.cpp:585-640, 865-900`,
`docs/fission180/quest-native/efficiency/sweep-10.md` (format), `tools/fission180/run_tests.sh`,
`tools/fission180/gui_env.sh`, `Fission180Tests/gui/harness.py`, `Fission180Tests/gui/smoke_gui.py`.

## Verification (2026-12-14)

An adversarial check of every finding above. No source file or git state was changed. Scratch is in
`.fission180-cache/quest-native/sweep/s11v/` (`v1.py` to `v4.py`, results `v1_result.json` to
`v4_result.json`). They ran in the sandbox with FreeCAD 1.1.4 `freecadcmd`: 4 shared x86_64 cores,
no GPU, times as min / median / max.

**In plain words for Luca:** all twelve slow spots are real. Three proposed fixes need changes
before wave 2 uses them, or they would change what Fission 180 does:

- S11-09: the shortcut for Body priority would light the wrong body inside components and linked
  designs.
- S11-10: reusing the Shell trial would rename the faces of a Both shell.
- S11-12: the corner-rounding lookup could refuse a corner it finds today.

Two costs were overstated:

- S11-02: Hem and Join by Bend cost about 1.4 ms per move over an edge they refuse, not 53 ms.
  The 55 ms is paid when the pointer reaches an edge they take.
- S11-10: `_unchanged` saves about 25 ms per wall, not 46 ms.

One rare path is worse than the report said: Corner Closure with Extend Aligned off spends
**12 s** checking faces on a 390-face sheet (S11-12).

| id | verdict | fix as written keeps behaviour | revised saving |
|-|-|-|-|
| S11-01 | confirmed | yes | as reported (33 s per click at 486 faces, 1.9 s at 126) |
| S11-02 | confirmed, cost corrected | yes (keep shapes alive) | Bend stationary and SM Fillet/Chamfer ~32 ms per move; Hem/Join ~1.4 ms per move + ~55 ms per accepted-edge entry |
| S11-03 | confirmed | memo yes; ray batching no (One Side duplicates) | as estimated (~half of each step); duplicate rays a free extra |
| S11-04 | confirmed | yes | ~0.4 s per step (lists 79 ms each, not 112) |
| S11-05 | confirmed | yes | as reported (~290 ms of 782 ms) |
| S11-06 | confirmed | yes | as reported (~64 ms per body per unrelated recompute) |
| S11-07 | confirmed | lazy menus yes | as reported (in-use heap; RSS not measured) |
| S11-08 | confirmed | step 1 yes | as reported |
| S11-09 | confirmed (cost) | **no** (gate gets the leaf, not the path) | ~1 ms per move with Body priority |
| S11-10 | confirmed in part | **no** for the ShellFeature memo (wall tags) | Rip: one build per preview; `_unchanged` ~25 ms per wall |
| S11-11 | confirmed | yes if gated on visibility, not activeness | as reported (small) |
| S11-12 | confirmed, scope corrected | **no** for `round_shape` | relief path ~0.12 s; Extend Aligned off path ~12 s on 390 faces |

A rule for every memo in this report: a key built from `shape.hashCode()` must keep the shape
alive and confirm a hit with `isSame`, as `shape_checks.py:5-7, 18-30` does. A hash code is the
shape's address in memory, so after a recompute frees a shape a new one can get the same code. This
applies to S11-01 (step 2), S11-02, S11-03, S11-04, S11-06, S11-10 and S11-12.

Coverage: the 49 files under "Files read" are exactly chunk 11's 49 files in
`.fission180-cache/quest-native/sweep/chunks.json` (compared by script: none missing, none extra).
Every cited `path:line` checked here points at the quoted code. Measurement files cited by the
report exist and hold the quoted numbers: `headless_result.json`, `shell_result.json`,
`gui_result.json`, `mem_result.json`.
