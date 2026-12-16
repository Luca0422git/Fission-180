# Efficiency sweep, chunk 3 (animation_timeline_ui ... curves: 54 files, 29,140 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/` or `docs/`.

## For Luca, in plain words

This chunk holds the BROWSER (the tree on the left), Appearance (looks, patterns, the look
editor), the ANIMATION workspace's playback side, Publish Video, the body tools' shared dialog
(Combine, Move/Copy...), components, Coil, construction planes and a few smaller pieces.

The biggest problem is **looks**. After *every* recompute (and every live-preview step of every
dialog is a recompute), Fission 180 checks the looks of every body that has one. Part of that
check walks through the 3D drawing of every step of those bodies, one piece at a time, to see
whether a pattern is drawn there. That walk is very slow in Python: with 40 bodies of 10 steps
it took **half a second after every change** here (5 bodies: 56 ms). Fission 180 can know the
answer without looking, because it is the only thing that ever puts a pattern there. With that,
the same check takes 51 ms (5 bodies: 4.5 ms) and nothing on screen changes (S03-01).

Second is the **browser while you do nothing**. Twice a second it re-reads which rows are
selected by copying every row's data out of Qt (14 ms each time on a robot-sized tree), and
every 5 seconds it re-reads the whole design "just in case" (about a second on the VEX robot,
by the code's own measurement). On the Quest that means the processor never rests, even when
nobody touches anything. The first part can go at no risk; the 5-second re-read needs your
decision (S03-02).

Third, **faces that were given their own look** are found again by measuring the distance from
each face to each look's point: 0.7 seconds for one step of a 70-face part with 5 such faces,
and it happens for every step of the body when a design opens. A quick box test first gives the
same answer in 19 ms (S03-03).

Then: **animation playback** does about 13 ms of avoidable reading per frame on a 300-component
design (a third of the Quest's frame time), mostly a value it computes and throws away (S03-04);
**hovering parts in the 3D view** re-scans the whole browser tree each time (3.4 ms on a big
tree, the controllers in VR hover all the time) (S03-05); with **Component Color Swatch** on,
every repaint of the browser lists all components twice per visible row (28 ms) (S03-06);
**Coil** tests 121 points against the whole part twice per change (2.4 s on a part with 262
faces) (S03-07); **Publish Video** compresses and decompresses a PNG for every frame (156 ms per
frame wasted) (S03-08); and a few smaller ones (S03-09 to S03-13).

None of the fixes changes what you see or what gets built; each one says how it is proven. One
(S03-02 b) is a real choice and is marked as such.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load average 3 to 5 during the runs), no GPU,
Mesa llvmpipe. FreeCAD 1.1.4 AppImage: `freecadcmd` for document-side numbers, the real GUI under
`xvfb-run` (`freecad <script>.py`, throw-away HOME) for anything that needs view providers and
Coin, and the AppImage's own Python with PySide6 (`QT_QPA_PLATFORM=offscreen`) for pure Qt
numbers; plain `python3` for pure modules. Scripts and their output:
`.fission180-cache/quest-native/sweep/s03/` (`g_looks.py`, `g_looks2.py`, `g_looks3.py`,
`g_pivy.py`, `g_pick.py` (GUI); `m_itemdata.py`, `m_anim_key.py`, `m_anim_view.py`,
`m_browser_read.py`, `m_rowcolor.py`, `m_isinside.py`, `m_face_looks.py`, `m_face_looks2.py`,
`m_has_solid.py`, `m_count.py`, `m_copy.py`, `m_filter.py`, `m_frame_io.py`, `m_wheel.py`,
`m_stylesheet.py`, `m_hover_row.py`, `m_swatch.py`, `m_uvs.py`, `m_pivy_import.py`).
Times are medians of 5 to 30 runs, min and max given. Quest numbers are **guesses** (marked):
CPython and OpenCASCADE on the XR2 Gen 2 are expected 2 to 4 times slower per core than this
sandbox. "Counted by reading the code" means the number of calls comes from the cited lines.

A cross-cutting fact found on the way (for the coordinator, it concerns every pivy user, 82
files): in the real GUI one `SoGroup.getChild(i)` costs **52 to 88 µs** (`g_pivy.out`,
`g_looks.out` profile: 38,000 calls, 1.99 s), because pivy's SWIG wrapper looks the node's type
up by name each time; FreeCAD's own node types are not in pivy's table, so it walks up their
parents. In `freecadcmd` with plain Coin nodes it is 27 µs (`m_pivy_import.py`). Any Python
code that walks a scene graph node by node is therefore slow; prefer `SoSearchAction`, names
looked up once, or keeping our own node references.

## Findings (ranked by expected saving on the Quest)

### S03-01 After every recompute, the looks check walks the Coin scene of every step of every body with a look (freeze; per operation, also every preview step)

- When: after every recompute, undo and redo of a design where any body has a look (or the
  design's default look was edited): `bodies_gui.Watch.slotRecomputedDocument` /
  `slotUndoDocument` / `slotRedoDocument` (`bodies_gui.py:129-136`) -> `_run` (`:184-199`) ->
  `sync` (`:294-316`) -> `appearance.sync` (`appearance.py:1016-1032`). The watch is installed
  at start-up (`combine_ui.py:338-341`). Every live preview step of every dialog is a recompute
  (`preview.recompute`, e.g. `bodies_panel.py:267`, `:334`, `:359`), so this also runs on every
  drag step of a preview. The look editor runs `appearance.sync` on every slider step
  (`appearance_ui.py:877-884`), and a body dialog's OK runs `bodies_gui.sync` up to three times
  (`bodies_panel.py:334` recompute -> watch, `:369-372`, `:393` -> `:415-418`).
- Evidence: `appearance.apply` (`appearance.py:921-986`) calls `_draw_patterns` for every
  `PartDesign::Feature` step of the body (`:944-980`). A step without a pattern (the normal case,
  and every hidden step) goes to `appearance_draw.update(step, [], "")` (`appearance.py:1009-1010`
  and `:1012-1013`), which runs `_has_node(step)` whenever the step has no stamp
  (`appearance_draw.py:283-286`): `_flat_root` searches the step's whole view-provider scene
  depth first through pivy (`appearance_draw.py:34-46`, `:56-60`), then `_existing` walks
  FlatRoot's children (`:248-256`). Profile (`g_looks.out`): 38,000 `SoGroup_getChild` calls in
  5 syncs, 1.99 of 2.87 s. One `_flat_root` = 541 µs on a 67-node step scene (`g_pivy.out`).
  Also, the visible step's stamp is built with `len(shape.Faces)` (`appearance.py:1013`) even
  when there are no patterns (the stamp is ignored then), and `_per_face` builds
  `len(shape.Faces)` for every step on every sync when the body has face looks (`:875`):
  `shape.Faces` costs 2.2 ms on a 70-face step (`m_has_solid.py`; each face wrapper carries its
  element map).
- Cost (measured, real GUI, `g_looks3.out`): `bodies_gui.sync` after a recompute that changed
  nothing: 5 bodies x 10 steps **55.9 ms** (53.9-85.4), of which `appearance.sync` 51.4 ms;
  40 bodies x 10 steps **507.8 ms** (443-647), `appearance.sync` 491.3 ms. Quest: 0.15 to 2 s per
  recompute (guess), so every preview step of every dialog stutters on a design with looks.
- Fix (same result):
  a. `appearance_draw`: keep a module set `_DRAWN` of the (document, step) keys a pattern node
     was added to: add the key where the holder goes in (`appearance_draw.py:339-340`), discard
     it where the node is taken out (`clear`, `:259-271`, after `removeChild`; the "nothing
     drawn" branch `:333-338`; the LATER branch `:302-306`) and in `forget` (`:390-392`). In
     `update` with no groups: `if key in _STAMPS or (key in _DRAWN and _has_node(step))`. Only
     `update` ever creates a node named `Fission180LookTexture` (`_holder`, `:220-245`; grep:
     the only callers of `update` are `appearance.py:1010`, `:1013`, `:1058`), so a key not in
     `_DRAWN` provably has no node: the walk is skipped exactly when it would find nothing.
  b. `appearance._draw_patterns` (`appearance.py:1002-1013`): work out `_patterns(...)` first and
     call `update(step, [], "")` without building the stamp when there are no groups (`update`
     does not read the stamp then, `appearance_draw.py:283-286`).
  c. In the two stamps (`appearance.py:875` and `:1013`) use `shape.countElement("Face")` for
     `len(shape.Faces)`: the same number (`m_count.py`: box, holed plate, compound, shell and
     null shape all equal), 1.06 ms instead of 2.2 ms on a 70-face step.
- Saving: measured with (a) simulated (`_has_node` short-circuited, `g_looks3.out`): 5 bodies
  51.4 -> **4.5 ms**, 40 bodies 491.3 -> **50.9 ms** per recompute (about 90 %). (b) and (c)
  remove a further 0.2 to 2 ms per looked body per recompute (counted, from the per-step costs
  above).
- Behaviour risk: none if `_DRAWN` is only shrunk where the node is really removed (keep the
  check for every key ever drawn). Patterns, colours, transparency and their timing stay the same.
- Test: GUI scenarios `bodies_look.py`, `book_looks_faces.py`, `book_looks_map.py`,
  `book_looks_library.py`, `book_looks_kept.py`, `book_library2_thread_look.py`,
  `book_library2_default_look.py` (patterns appear, follow edits, go with Remove and Undo);
  a new GUI check: give a textured look, undo it, redo it, delete and undo-delete the step:
  `appearance_draw.drawn(step)` matches before/after the change; count `_flat_root` calls
  during a preview drag (0 with no patterns).
- **Verification (2026-12-14): CONFIRMED; fix safe.** Code read: `appearance.py:1002-1013`
  sends every hidden or pattern-less PartDesign step to `appearance_draw.update(step, [], "")`,
  which walks the step's scene (`appearance_draw.py:283-286`, `:359-364`, `:34-46`) whenever no
  stamp is kept. Trigger chain checked: `bodies_gui.py:129-136` -> `:184-199` -> `:294-316`
  (watch installed at `combine_ui.py:338-341`); a preview step recomputes through
  `preview.recompute` (`preview.py:88-97`, `bodies_panel.py:267`, `:334`), so it fires per
  preview step. Why `_DRAWN` is complete: the only node named `Fission180LookTexture` is made by
  `_holder` (`appearance_draw.py:220-222`) and added only at `:339`; it is removed only at `:269`,
  `:305`, `:335`; `forget` has one caller chain, `appearance_ui.py:1104-1106`
  (`slotDeletedDocument`: the view providers go with the document). An undone step deletion
  brings back its old view provider with its node; its key was never discarded, so it is still
  checked. `countElement` exists (`src/Mod/Part/App/TopoShapePyImp.cpp:2086`). `g_looks3.py`
  read (it short-circuits `_has_node` exactly as fix a would on never-drawn steps); not re-run
  (GUI). Wave 2: discard a key only right after a real `removeChild`.

### S03-02 The browser works while nothing happens: a full row walk every 500 ms and a full design read every 5 s (battery/CPU; idle)

- When: always, while Fission 180's browser is shown (it replaces FreeCAD's tree): timer
  `browser_ui.py:1282-1284` (500 ms), started at `:1405`.
- Evidence:
  a. Every tick where the design did not change (`doc_epoch` gate, `browser_ui.py:1484-1487`)
     calls `_sync_selection` (`:1786-1824`), which walks every row (`_items`, `:1564-1568`) and
     reads `item.data(1, ROLE_NODE)` for each: PySide converts the stored row dict out of Qt on
     every read (the code says so itself, `:493-498`). The 3D-view selection observer already
     calls `_sync_selection` on every selection change (`:1409-1420`).
  b. Every `doc_epoch.SAFETY` = 5 s (`doc_epoch.py:22`, `Gate.ready` `:50-53`) the gate opens
     even with no change and `refresh()` (`browser_ui.py:1494-1515`) reads the whole design:
     `tree()` -> `_objects` (`:359-452`, about 15 property reads and helper calls per object),
     `_follow_active` (`component_look.update`, `component_look.py:66-96`), `signature`.
     `POLL_PAUSE` (`browser_ui.py:460`, `:1488-1489`) only spaces reads by 4x their cost.
  c. Inside `_objects`' per-object loop three function-level imports run per object
     (`browser_ui.py:406`, `:417`, `:437`); with PySide6 loaded every import statement goes
     through shiboken's import hook (`shibokensupport/signature/loader.py:59 feature_import`).
- Cost (measured):
  a. `m_itemdata.py` (PySide6 offscreen, same loop): 3,300 rows **13.9 ms** (13.2-22.1) per
     tick, 300 rows 1.0 ms. 3,300 rows is the robot the code cites (`:495`). 2.8 % of a sandbox
     core forever; Quest about 6-10 % (guess), and a wake-up twice a second.
  b. `m_browser_read.py` (headless, 520 objects): `_objects` **25.1 ms** (20.9-41.6) = 48 µs per
     object, build + signature 0.6 ms; in the GUI more (view objects). The code's own figure
     for the 300-part robot (6,000 objects) is about 1 s per read (`browser_ui.py:456-459`,
     `:1488-1489`): with POLL_PAUSE that is 1 s every 5 s, **17-20 % of a core while idle**.
  c. 4,415 `feature_import` calls in 5 reads of 520 objects, 9 ms cumulative (profile in
     `m_browser_read.py` output): about 1.8 ms (7 %) of each read.
- Fix:
  a. (same result) In `_add` (`browser_ui.py:1534-1562`) append `(item, node["object"],
     node["kind"], node["key"])` to a list reset in `_rebuild` (`:1517-1532`; the only place rows
     are made); `_sync_selection` loops over that list instead of `_items()` + `item.data()`.
     Optionally also skip the walk when the selected names, the rebuild count and a counter
     bumped by `selectionModel().selectionChanged` (not blocked by the tree's own
     `blockSignals`, `:1806-1807`, `:2433-2447`) are all unchanged since the last walk, and no
     `sim_item` row is selected (their `keep` set comes from outside, `:1800-1805`).
  b. (**needs Luca's decision**, behaviour changes on very big designs) The 5 s re-read exists
     for changes FreeCAD makes without a signal (`doc_epoch.py:13-14`). Wave 2 should first log,
     for a while, every safety read that finds a different signature (and what differed), add
     those signals to `doc_epoch`, then either drop the safety read or stretch it on big designs
     (for example `max(SAFETY, 20 x read cost)`), so a change nobody signals shows up later on a
     robot-sized design instead of costing 20 % of a core.
  c. (same result) hoist the three imports out of the loop (import once before it).
- Saving: a. 13.5 ms of every 500 ms tick on 3,300 rows (97 %); b. up to ~1 s every 5 s on the
  robot (if dropped or stretched); c. ~7 % of every read, including every real refresh.
- Behaviour risk: a. none (same rows, same order, same decisions). b. a change FreeCAD makes
  without any signal would show in the browser later; that is the decision. c. none.
- Test: unit `test_browser_core.py`, `test_browser_multi.py`, `test_doc_epoch.py`; GUI
  `browser_multi_select.py`, `browser_second_click.py`, `browser_opacity_hover.py`,
  `selection_other.py`, `perf_big_model.py`; count `item.data` calls per idle minute (0 after a).
- **Verification (2026-12-14): (a) CONFIRMED, fix safe; (b) a decision, as the report says;
  (c) OVERSTATED.** (a) `_poll` calls `_sync_selection` on every tick the gate stays shut
  (`browser_ui.py:1484-1487`), and it reads `item.data(1, ROLE_NODE)` per row (`:1811`). Rows
  are only made by `_add` from `_rebuild`: the file's only `QTreeWidgetItem(` and `clear()` are
  `:1535` and `:1524`, the only `setData(1, ROLE_NODE` in Fission is `:1536`. Re-ran
  `m_itemdata.py` (AppImage Python, offscreen): 3,300 rows **14.28 ms** (13.06-18.87) today,
  0.44 ms (0.39-0.56) from a list. Wave 2: reset the list *before* `self.clear()` (wrappers of
  deleted items raise RuntimeError); `_rebuild`'s own re-selection loop (`:1527-1529`) can use
  it too. (b) `Gate.ready` opens every 5 s (`doc_epoch.py:50-53`); with `POLL_PAUSE` = 4
  (`browser_ui.py:460`) a 1 s read repeats about every 5.5 s; the 17-20 % rests on the code's own
  1 s figure (`:456-459`), not measured. (c) Only one of the three imports runs per object
  (`:417`, `sketch_companions`); `:406` runs per flat pattern and `:437` per sketch. Counted
  (`v03/v_imports.py`, the same 520-object design as `m_browser_read.py`): 883 import-hook calls
  per read (matches the report's 4,415 / 5), of which the three in-loop imports are **280**
  (200 + 80 + 0); **520** come from FreeCAD's C++ `obj.ViewObject` getter, which runs
  `PyImport_ImportModule("FreeCADGui")` on every access (`src/App/DocumentObjectPyImp.cpp:255-270`;
  `browser_ui.py:377`, `:544`), and 80 from `_empty_body` / `_is_surface_body` (`:316`, `:325`).
  Hoisting the three saves about a third of the hook calls, roughly 2 % of a read, not 7 %.

### S03-03 Faces with their own look are matched with a distance query per face per look (freeze; per design open, per operation)

- When: in `appearance.apply` for every step of a body that has face looks, whenever the step's
  shape, the face looks or the Move frame changed (`_per_face` stamp, `appearance.py:871-882`):
  at design open (`appearance_ui._opened` -> `appearance.sync`, `appearance_ui.py:1146-1162`, all
  steps), after a face look is given or removed, and for each step a recompute rebuilt (every
  preview step of a dialog working on that body).
- Evidence: `face_looks` (`appearance.py:686-698`) builds `shape.Faces` and, for every face and
  every entry, calls `_matches` (`:669-683`), which makes two `App.Vector`s, shifts them and runs
  `face.distToShape(Part.Vertex(point))` (an OpenCASCADE extrema query) before anything else.
- Cost (measured, `m_face_looks.py`, PartDesign body, 70-face step, 5 face looks): **684.5 ms**
  (640-732) for one step. A body with 20 such steps: about 14 s at open (counted: steps x cost;
  earlier steps have fewer faces). Quest: 2-4x that (guess).
- Fix (same result): work out each entry's shifted point once (outside the face loop); per face
  take `face.optimalBoundingBox(False, True)` (exact geometry, shape tolerance; not
  `face.BoundBox`, which FreeCAD computes from the triangulation with the gap removed and can be
  smaller than the face), enlarge it by 1e-5, and call `_matches` only for points inside it. A
  point outside that box is more than 1e-5 from the face, so `_matches` is False for it
  (`:678-679`); if the box cannot be made, call `_matches` as today.
- Saving: measured with the exact box: **19.3 ms** (18.4-20.7) instead of 714.5 ms, same answer
  for all 70 faces (`m_face_looks2.py`): 97 %.
- Behaviour risk: none (a strict pre-filter of the same test).
- Test: GUI `book_looks_faces.py`, `book_looks_map.py` (face looks survive later steps and
  Move); a unit-style FreeCAD check comparing `face_looks` old and new on the holed plate, a
  cylinder, a fillet and a moved body.
- **Verification (2026-12-14): CONFIRMED; fix safe with one guard.** `face_looks`
  (`appearance.py:686-698`) calls `_matches` (`:669-683`) for every face x entry and keeps the
  *last* match (no break), so a pre-filter that only skips sure non-matches keeps the answer;
  triggers `:871-882` and `appearance_ui.py:1146-1162` checked. Re-ran `m_face_looks2.py`
  (freecadcmd, load ~4.5): **870.6 ms** (695.6-975.6) today, **29.3 ms** (25.9-38.1) with the box,
  same faces matched. Guards for wave 2: (1) a box that is made but void (`not box.isValid()`)
  must also fall back to `_matches` (a void box's `isInside` is False and would drop a real
  match); (2) enlarge by a margin above the 1e-5 threshold (e.g. 1e-4): `distToShape` has its
  own numerical tolerance and the margin costs nothing. The script only compares which faces got
  *a* look (all five entries share one look); the wave-2 test should use distinct looks.

### S03-04 Animation playback computes the whole design key three times per frame and keeps a third of it (CPU; per frame, idle in the workspace)

- When: every playback frame (`PLAY_MS = 33`, `animation_ui.py:52`) and every 150 ms tick while
  the ANIMATION workspace is shown (`TICK_MS`, `:53`; `_tick` `:865-891`).
- Evidence: `board()` (`animation_ui.py:112-128`) computes `_data_key(doc)` (`:296-313`: the
  store's JSON text, every component's Placement base, rotation quaternion (both rounded),
  visibility and label) and uses only `[:3]` (`:120`). Per frame (counted): `_play_tick` ->
  `duration()` -> `board()` (`:466`, `:148-150`); `set_playhead` -> `refresh_view` -> `board()`
  (`:144`, `:269`); `_timeline_update` -> `TimelinePanel.refresh` -> `ui.board(doc)`
  (`animation_timeline_ui.py:734`): 3 full keys per frame. `_tick` computes the full key every
  150 ms although playback changes no document property (`animation_view.py` only sets view
  transforms and Coin switches, `:163-221`). `animation_view._place` (`:163-172`) converts every
  component's own Placement to a rounded 16-number key every frame (`:165`) to compare. The
  timeline panel sets the same style sheet on a label every frame (`animation_timeline_ui.py:745`,
  which re-polishes it).
- Cost (measured, `m_anim_key.py`, 300 components, 3,601 objects): `_data_key` **5.07 ms**
  (4.72-15.87), of which the per-component tuple that `board()` throws away **3.65 ms**
  (3.46-3.97). `m_anim_view.py`: home keys for 300 components **2.27 ms** per frame (1.99-7.88).
  `m_stylesheet.py`: same style sheet 48.7 µs per call vs 0.7 µs when guarded. Per frame: 3 x 3.65
  + 2.27 + 0.05 = **13.3 ms** of a 33 ms frame here; per idle tick 5.07 ms (3.4 % of a core).
- Fix (same result):
  1. Split the key: `_board_key(doc)` = `(doc.Name, hash(text), names)` for `board()`, and
     `_data_key(doc)` = `_board_key(doc) + (design,)` for `_tick` / `refresh` (identical values).
  2. In `_tick`, when `doc_epoch.installed()`, recompute `_data_key` only when
     `(doc.Name, doc_epoch.value())` differs from the pair stored with `STATE["key"]` (set it in
     `refresh()`, `:331`). Everything the key reads (store text, components made / deleted,
     Placement, Visibility, Label, undo / redo) moves the counter (`doc_epoch.py:63-82`; the
     App's Visibility follows the view's, `:83-86`).
  3. `animation_view._place`: cache `_key(comp.Placement)` per component, keyed by
     `(doc.Name, doc_epoch.value())` (Placement changes move the counter).
  4. `TimelinePanel.refresh`: set the style sheet and the play icon only when they differ from
     the last ones set (`animation_timeline_ui.py:745-747`).
  This complements S02-03 (sweep-02: cache `store` / `_raw` / `movables` by the same counter);
  with both, playback reads almost nothing of the design per frame.
- Saving: ~13 ms per frame and ~5 ms per 150 ms tick on 300 components here (measured parts
  above); Quest: 25-50 ms per frame (guess), i.e. the difference between smooth and stuttering
  playback.
- Behaviour risk: low; rests on `doc_epoch` seeing every change, as the browser, the timeline
  and S02-03 already do. Only when `doc_epoch` is installed (else today's code).
- Test: unit `test_animation_core.py`; GUI `book_animation_playback.py`,
  `book_animation_storyboards.py`, `book_animation_switching.py`, `book_animation_transform.py`,
  `replay_animation.py` (undo in the workspace, a component deleted / undone during playback,
  hidden components, View actions).
- **Verification (2026-12-14): CONFIRMED; fix safe.** Code read: `board()` keys on
  `_data_key(doc)[:3]` (`animation_ui.py:120`); three keys per frame via `duration` (`:466`,
  `:148-150`), `set_playhead` -> `refresh_view` (`:144`, `:269`) and `TimelinePanel.refresh`
  (`animation_timeline_ui.py:734`); `_tick` builds it every 150 ms (`animation_ui.py:884-886`);
  `_place` re-keys the home Placement (`animation_view.py:163-165`); the style sheet is set every
  frame (`animation_timeline_ui.py:745`). Playback writes no document property
  (`animation_view.py:163-221`). `doc_epoch` watches App `slotChangedObject` (`doc_epoch.py:63-82`),
  so Placement, Label, the store text and App Visibility (FreeCAD copies the view's) move the
  counter; `doc_epoch.installed()` exists (`:143-144`). Not re-run. Wave 2: read
  `(doc.Name, doc_epoch.value())` *before* computing the key in `refresh()`, as `browser_ui.refresh`
  does with `key()` (`browser_ui.py:1500`), so a change during the read is not missed.

### S03-05 Each hover in the 3D view re-scans the whole browser tree to find the row to light (CPU; per event, all the time in VR)

- When: every change of FreeCAD's preselection (the face under the mouse or the VR pointer), at
  most once per 30 ms: observer `browser_ui.py:1416-1420` -> `_hover_soon` (`:1878-1884`) ->
  `_sync_hover` (`:1911-1923`).
- Evidence: `browser_core.hover_row` (`browser_core.py:522-534`) walks every node of the tree
  (recursive generators, `:496-499`) to build an object -> row map on every call; `shown_row`
  (`:537-546`) then runs `path_to` (`:565-574`), another recursive walk that copies the path list
  at every level. The tree only changes in `_rebuild` (`browser_ui.py:1517-1532`).
- Cost (measured, `m_hover_row.py`, robot-sized tree, 5,108 rows): **3.36 ms** (2.21-3.83) per
  hover change; with both maps built once per rebuild: 0.001 ms, same answer. In VR the pointer
  sweeps parts continuously: up to 3.4 ms every 30 ms = 11 % of a core here, 20-40 % on the Quest
  (guess), while it moves.
- Fix (same result): in `_rebuild` build `object -> first row key` in `walk` order (the same
  `setdefault` rule, skipping "view", "saved_view", "folder") and `row key -> parent key`;
  `hover_row` / `shown_row` use them (walk the parent chain from the row up, then test from the
  top down as `shown_row` does). Keep the pure functions for the unit tests, add indexed twins.
- Saving: ~3.4 ms per hover change on a big design (99.9 %).
- Behaviour risk: none (same first match, same outermost closed folder).
- Test: unit `test_browser_core.py` (old vs indexed on the same trees); GUI
  `browser_opacity_hover.py`, `browser_ghost.py`, `hover_after_drag.py`.
- **Verification (2026-12-14): CONFIRMED; fix safe.** `hover_row` rebuilds its map per call
  (`browser_core.py:522-534`), `shown_row` -> `path_to` walks again (`:537-546`, `:565-574`);
  `_sync_hover` reads `self._tree` (`browser_ui.py:1915-1918`), assigned only together with
  `_rebuild` (`:1509-1510`): build the maps there. Re-ran `m_hover_row.py`: **2.07 ms**
  (1.98-2.51) per hover on 5,108 rows (lighter load than the report's 3.36 ms), 0.0006 ms
  indexed, same answer.

### S03-06 With Component Color Swatch on, every browser repaint lists all components twice per visible component row (CPU; per event)

- When: every paint of a component row of the browser (`_RowDelegate.paint` -> `row_color`,
  `browser_ui.py:1064-1065`, `:909-918`) while the swatch is on; a repaint comes with each hover
  change in the 3D view (`browser_ui.py:1921-1923`), mouse moves over rows, selection, refresh.
  The timeline's step buttons ask `step_colors` the same way.
- Evidence: `row_color` (`component_colors_ui.py:314-334`) calls `components.list_components`
  (a type query, a filter and a sort, `components.py:78-95`) and then `component_color`
  (`:52-62`) calls it again and does a linear `parts.index`. `step_colors` (`:374-395`) does the
  same per step.
- Cost (measured, `m_rowcolor.py`, 300 components, 6,000 objects): `list_components` 0.46 ms;
  `row_color` for 30 painted component rows **28.0 ms** (27.3-36.4) per repaint with the swatch
  on; 0.17 ms with it off.
- Fix (same result): keep `{component name: position in list_components}` (and the list)
  cached per `(doc.Name, doc_epoch.value())`; `row_color` / `step_colors` / `component_color`
  use it (`obj.Name in index`, `index[name]`). The order depends only on which App::Part exist and
  their IDs (creating / deleting moves the counter); `Fission180ColorIndex` is still read live
  (`_cycled`, `:45-49`).
- Saving: ~27 ms per browser repaint with 30 component rows (estimated ~0.3 ms left: a dict
  lookup and a parameter read per row).
- Behaviour risk: low (same colours; falls back to today's code when `doc_epoch` is not
  installed).
- Test: GUI `book_library2_color_swatch.py`, `inspect_analysis_components.py` (cycle, undo of a
  cycle, a component added / deleted with the swatch on).
- **Verification (2026-12-14): CONFIRMED; fix safe.** `row_color` lists the components
  (`component_colors_ui.py:326`), `component_color` lists them again (`:57`) and both scan the
  list (`:332` `obj not in parts`, `:59` `parts.index`); `step_colors` the same (`:383`, `:392`);
  painter hook `browser_ui.py:1064-1065`. Re-ran `m_rowcolor.py` (throw-away HOME: the script
  writes a preference): **36.4 ms** (27.5-46.7) for 30 rows with the swatch on, 0.17 ms off. The
  cache must test `doc_epoch.installed()` (`value()` stays 0 without the watch).

### S03-07 Coil tests 121 points against the whole part, twice per change (freeze; per event in the Coil dialog)

- When: every change of a Coil field or handle drag step while the operation is automatic:
  `primitives_ui._changed` -> `_auto_operation` -> `CoilPanel._auto` -> `coil.auto_operation`
  (`primitives_ui.py:1577-1600`, `coil_ui.py:68-69`), and again in the build when the operation
  is Join: `coil.build` -> `_joins_nothing` -> `auto_operation` (`coil.py:328-329`, `:154-166`).
- Evidence: `auto_operation` (`coil.py:124-151`) calls `base.isInside(p, 1e-6, True)` for all
  121 helix points (`:132-141`); each call builds a new solid classifier of the whole part.
- Cost (measured, `m_isinside.py`): 121 calls on a box **15.8 ms**, on a plate with 256 holes
  (262 faces) **1,195 ms** (999-1,216); twice per change: up to **2.4 s per change** here.
- Fix (same result): (1) skip `isInside` for points outside `base.optimalBoundingBox(False, True)`
  enlarged by 1e-6 (such a point is more than the tolerance from the solid: `isInside` is False);
  (2) stop counting once the answer is fixed: `inside > n/2` gives "cut", and once `inside >= 1`
  and `inside + remaining <= n/2` it is "join". Optional (needs care): remember the answer for
  the same base and options within one change, so the build does not repeat it.
- Saving: a coil away from the part: almost all 121 calls (the box rejects them); a thread cut
  inside the part: at least half (early "cut"); measured base cost per call above.
- Behaviour risk: none for (1) and (2) (the same three outcomes); the optional memo must key on
  the base shape and every option that moves the helix.
- Test: GUI `primitives_coil.py`, `primitives_qa_coil.py`, `primitives_qa_more.py`,
  `replay_07_geocache.py`; unit `test_primitives_core.py`; a FreeCAD check of old vs new
  `auto_operation` on a box, a bolt (thread), the holed plate and a coil beside the part.
- **Verification (2026-12-14): CONFIRMED; fix safe; saving partly overstated.** 121 points
  (`coil.py:131` with `range(count + 1)` at `:108`), one `base.isInside` each (`:134-139`); the
  second call only for Join (`:328-329` -> `:154-166`); dialog path `primitives_ui.py:1577-1600`
  -> `coil_ui.py:68-69`. The early exit is right (cut needs `inside > n/2`; join is fixed once
  `inside >= 1` and `inside + remaining <= n/2`; a point whose test raises counts as outside, as
  today). Corrections: the early exit saves **at most** about 60 of 121 calls (a cut is known
  after 61 inside points at the earliest), not "at least half"; the box saves calls only for
  helix points outside the part's box (a coil beside an L-shaped part, inside its box, gains
  nothing). Theoretical only (PartDesign solids are valid): an inside-out solid classifies far
  points IN today, the box would make them OUT. Not re-run.

### S03-08 Publish Video writes and reads back a compressed PNG for every frame (CPU; per operation)

- When: every frame of Publish Video (`animation_video.Job._tick` -> `_render`,
  `animation_video.py:228-273`; a timer with interval 0, `:208-210`).
- Evidence: `self.view.saveImage(shot, ...)` with `shot = .../shot.png` (`:246-249`), then
  `QtGui.QImage(shot)` (`:250`), then the frame is re-encoded as JPEG or PNG (`:257-269`).
- Cost (measured, `m_frame_io.py`, 1920 x 1080): PNG save **142 ms** + load 31.6 ms per frame; BMP
  save 9.3 ms + load 8.5 ms. ~156 ms per frame wasted: 47 s for a 10 s video at 30 fps here;
  Quest more (guess).
- Fix: write the intermediate shot uncompressed (`shot.bmp`): FreeCAD picks the format from the
  extension; the frame data is the same pixels.
- Saving: ~156 ms per 1080p frame (90 % of the file round trip).
- Behaviour risk: low: check that the decoded pixels are identical (BMP keeps no alpha; with the
  "Current" background the shot is opaque; for the PNG-images output compare the written frames'
  pixels, not their bytes).
- Test: GUI `book_animation_publish.py` (AVI, PNG frames); a check that frame N's pixels are equal
  before and after the change.
- **Verification (2026-12-14): CONFIRMED for AVI / JPEG frames; fix NOT safe as written for
  PNG frames.** `animation_video.py:246-250` checked. FreeCAD picks the writer from the extension
  (`src/Gui/SoFCOffscreenRenderer.cpp:147-158`; BMP is a Qt format). But the shot is not
  guaranteed opaque: "Current" renders through `SoQtOffscreenRenderer` into an RGBA framebuffer
  (`src/Gui/View3DInventorViewer.cpp:1812-1879`, `SoFCOffscreenRenderer.cpp:675`, `:738-768`),
  where translucent bodies, and the animation's own fade (`animation_view.py:189-199` puts a
  transparency material on a component), leave alpha below 255. Tested (`v03/v_alpha.py`,
  PySide6): a pixel (200, 100, 50, alpha 128) gives the same RGB after
  `convertToFormat(RGB888)` through PNG or BMP (AVI / JPEG output unchanged), but comes back
  alpha 255 from BMP, so PNG-frames output (`animation_video.py:257-260`) would turn partly
  transparent pixels opaque. Safe version: `shot.bmp` only when the output is AVI or JPEG frames;
  keep the PNG shot for PNG frames. Saving unchanged for AVI / JPEG.

### S03-09 Combine's hover copies each body's whole solid on every mouse move over the preview (CPU; per event)

- When: while the Combine dialog is open and the pointer moves over its preview: selection_ui's
  hover -> `body_hover.meant_body` -> `CombinePanel.hover_body` (`combine_ui.py:148-165`; memo only
  for the same 0.01 mm spot) -> `_really_clicked` (`:180-201`) -> `_touches` for the target and
  each tool (`:195`, `:198`; `_touches` itself `:297-309`).
- Evidence: `_touches` calls `bodies.global_shape(obj)` with the default `copy=True`
  (`bodies.py:342-365` -> `baked`, `:332-339`: `shape.copy()`), before its own quick box test,
  and only reads the copy (BoundBox, `isInside`).
- Cost (measured, `m_copy.py`, 262 faces): the copy **8.8 ms** (8.2-9.2), the test itself
  11.2 ms; the code's own figure for 1,700 faces is 0.2 s per copy (`bodies.py:350-352`). Per
  move: one copy per body tested.
- Fix (same result): `bodies.global_shape(obj, copy=False)` in `_touches` (the shape is only
  read; a shape that must be moved is still copied by `global_shape`).
- Saving: ~44 % of each `_touches` on the 262-face part; most of it on big parts.
- Behaviour risk: none (read-only use).
- Test: GUI `body_pick_hover_combine.py`, `bodies_combine.py`, `book_modify_combine_undo.py`.
- **Verification (2026-12-14): CONFIRMED cost; fix NOT safe as written.** `_touches`
  (`combine_ui.py:297-309`) quick-rejects with `shape.BoundBox` enlarged by 1e-3. With
  `copy=False`, `global_shape` hands back the solid as FreeCAD gives it (`bodies.py:357-358`),
  which shares the 3D view's triangulation, and FreeCAD's `BoundBox` of a meshed shape is the
  mesh's box, smaller than the solid on curved faces; a copy carries no mesh, so today's box is
  the exact one. Tested (`v03/v_meshbox.py`): R50 cylinder meshed at 1.0: shared box reaches
  x = 49.9874, copy box 50; a point on the real surface at x = 50 is rejected by the shared box
  while `isInside(p, 1e-3, True)` is True, so `_touches` would answer False where it answers True
  today (pointer at the outer edge of a round tool). Safe version: `copy=False` **and**
  `shape.optimalBoundingBox(False, True)` (exact geometry plus tolerances, never smaller than the
  solid) instead of `shape.BoundBox`. Measured (`v03/v_optbox.py`, 262 faces, meshed): today's
  copy + box **13.6 ms** (8.9-19.7), exact box on the shared shape **0.52 ms** (0.50-0.59).
  Wave 2 should still compare old and new `_touches` on meshed shapes.

### S03-10 Two application-wide event filters run Python with an import or enum lookups for every Qt event (CPU/battery; per event)

- When: `blend_field.SaveFinishes` while a Fillet / Chamfer dialog is open
  (`blend_field.py:267-276`); `animation_ui._SpaceFilter` while the ANIMATION workspace is shown
  (`animation_ui.py:416-451`). Both see every event of the application (paints, timers, mouse
  moves; in VR the render loop's events too).
- Evidence: `SaveFinishes._filter` starts with `from .compat import QtGui` for every event
  (`blend_field.py:280`), then compares with `QtCore.QEvent.ShortcutOverride` /
  `QtCore.QEvent.KeyPress` looked up each time (`:283`). `_SpaceFilter.eventFilter` looks up the
  same enums per event (`animation_ui.py:423`).
- Cost (measured, `m_filter.py`, PySide6): the blend filter's body **5.85 µs** per non-key event
  (4.42-6.48) vs **0.73 µs** with the import hoisted and the two kinds in a module tuple. At a
  few thousand events a second (guess for VR): 10-15 ms of CPU a second.
- Fix (same result): import `QtGui` at module level (compat is imported there already,
  `blend_field.py:23`), keep `_KEYS = (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress)`
  at module level in both modules and test `event.type() in _KEYS` first.
- Saving: ~5 µs per event (blend filter); the Space filter about 1 µs per event (enum lookups
  only; not measured separately).
- Behaviour risk: none.
- Test: GUI `fillet.py`, `fillet2_chamfer.py` (Ctrl+S with the dialog open),
  `book_animation_playback.py` (Space plays / pauses, not in text boxes).
- **Verification (2026-12-14): CONFIRMED; fix safe; small.** `blend_field.py:278-283` (an
  import and two enum lookups per event; filter on the whole application, `:267-276`);
  `animation_ui.py:420-423`. `QtGui` can come in at module level next to `blend_field.py:23`. The
  per-event Python call into `eventFilter` itself stays; only its body shrinks. Not re-run.

### S03-11 The look editor redraws its colour wheel pixel by pixel for each brightness value, and re-syncs every look per slider step (CPU; per event)

- When: dragging the Brightness slider or any Advanced slider of the look editor
  (`appearance_edit_ui.py:162-165`, `:243-247`).
- Evidence: `ColourWheel._disc` (`appearance_edit_ui.py:56-75`) rebuilds a 150 x 150 image in
  Python for every new value (hypot, atan2, `fromHsvF`, `setPixelColor` per pixel); each step
  also calls `_push` -> `look_changed` -> `appearance.replace_look` + `appearance.sync`
  (`appearance_edit_ui.py:404-406`, `appearance_ui.py:877-884`), i.e. S03-01's cost per step.
- Cost (measured, `m_wheel.py`): **29.5 ms** (25.2-57.8) per new brightness value; with the
  disc's geometry (pixel, hue, saturation) worked out once: **11.0 ms**, identical pixels. The
  sync: see S03-01 (51-508 ms today, 4.5-51 ms after it).
- Fix (same result): compute the in-disc pixel list with hue and saturation once per widget
  (they do not depend on the value) and only colour them per value; S03-01 for the sync.
- Saving: ~18 ms per brightness step, plus S03-01's saving per slider step.
- Behaviour risk: none (pixel-identical, checked).
- Test: GUI `book_library2_new_appearance.py`, `book_looks_library.py` (editor), `looks_steps.py`.
- **Verification (2026-12-14): CONFIRMED; fix safe.** `_disc` caches by `round(value, 2)`
  (`appearance_edit_ui.py:57-59`), so each of the slider's 101 positions rebuilds the disc pixel
  by pixel (`:64-74`); each step also pushes (`:404-406`) -> `appearance.sync`
  (`appearance_ui.py:877-884`). Hue and saturation precomputed are the same floats: identical
  pixels. Optional extra: values below 0.25 draw the same disc (`max(0.25, value)`, `:72`);
  keying the cache on that value skips 25 rebuilds. Not re-run.

### S03-12 Sweep's path ball polls 33 times a second while nothing moves (battery; idle in Sweep / Loft dialogs)

- When: while Sweep (Distance) shows its path handle: `PathHandle` 30 ms timer
  (`curve_pick.py:266`, `:300-303`).
- Evidence: `_poll` (`:424-445`) runs `drag_guard.end_lost_drag`, `pixels.update` (camera read,
  `handle_look.py:246-252`) and `follow_box()` every 30 ms even when the value, the camera and the
  mouse are unchanged; `_moved` runs a full `hit()` (viewport projections) on every mouse move
  (`:407-416`). The same pattern as S10-07 (sweep-10, primitives / revolve handles).
- Cost: not measured separately; S10-07's estimate applies (0.1-0.3 ms per idle poll, 33 wake-ups
  a second).
- Fix (same result): as S10-07: skip the work in `_poll` when nothing is dragged, pending or
  released, the hover state is unchanged and a cheap view key (camera, viewport size) and the
  value equal the last full poll's; compute hover in the poll from the last mouse position.
- Saving: most of the idle poll work; fewer wake-ups.
- Behaviour risk: low-medium (as S10-07: the key must cover what `follow_box` shows).
- Test: GUI `sketch_sweep.py`, `modeling2_sweep_formula.py`, `gaps_sweep_guide_surface.py`,
  `check_waits.py`.
- **Verification (2026-12-14): CONFIRMED (the poll runs); saving not measured; fix NOT safe
  as written.** 30 ms timer always on (`curve_pick.py:266`, `:300-303`), `_poll` `:424-445`.
  Break: `follow_box` stamps `_polled_at` and registers the handle in `_LIVE_HANDLES` on every
  poll (`taskui.py:937-947`); `live_handles()` drops a handle silent for `LIVE_S` = 0.5 s
  (`taskui.py:848-857`), and `selection_ui._handle_under` uses that list (`selection_ui.py:751-781`)
  so that a press on a handle starts its drag, not a selection box. Skipping `follow_box` while
  idle would make a press on a resting ball start a box. The skip must keep that stamp. The fix
  also keeps the 33 wake-ups a second (only the work inside shrinks), so "fewer wake-ups" is not
  delivered; slowing the timer below 0.5 s is ruled out by the same liveness rule. `_paint`,
  `_draw` (`curve_pick.py:342-356`) and `pixels.update` with `SoShapeScale`
  (`handle_look.py:246-248`) already return early, so the idle work is mostly `follow_box`'s box
  placement (guess, not measured).

### S03-13 The Construct dialog's origin squares pick the scene twice at the same pixel per mouse move (CPU; per event)

- When: every mouse move over an origin square while a construction dialog waits for a plane
  (`construct_ui.py:239-244` -> `front_plane_at`, `:208-237`).
- Evidence: `_part_under_mouse` (`:188-197`) and then `_depth_under_mouse` (`:169-185`) each call
  `view.getObjectInfo(position)` for the same position (`:231`, `:233`): two ray picks of the
  whole scene with the same answer.
- Cost (measured, real GUI, `g_pick.out`): 0.31 ms per pick on a small 404 x 300 view with 40
  bodies; more on big scenes (scales with what the ray meets).
- Fix (same result): pick once and derive both answers from the same `info`.
- Saving: one scene pick per mouse move (~0.3 ms here, more on big designs).
- Behaviour risk: none.
- Test: GUI `origin_squares_small.py`, `construct_live.py`, `book_extrude2_planes.py`.
- **Verification (2026-12-14): CONFIRMED; fix safe; small.** `front_plane_at` calls
  `_part_under_mouse` then `_depth_under_mouse` (`construct_ui.py:231-233`), each
  `view.getObjectInfo(tuple(position))` (`:191`, `:175`) with nothing changed between them, and
  only while a square is under the mouse (`:209-220`). One pick serves both. Not re-run.

## Checked and not reported (no clear saving, or the fix would change behaviour)

- `bodies.has_solid` reads `body.Shape` twice and builds `.Solids` (`bodies.py:239-243`):
  35.6 µs vs 15.3 µs with one read and `countElement("Solid")` (`m_has_solid.py`, same answer);
  151 call sites, all per operation: worth doing when touching the file, not a finding.
- Pattern swatches of the Appearance library are drawn per pixel in Python
  (`appearance_ui.py:46-92`): 2.7 ms median per textured swatch (`m_swatch.py`), cached
  (`_ICONS`), 78 textured looks: about 0.2 s once per session.
- Texture coordinates (`appearance_mapping.triangle_uvs`, `appearance_draw._group`): 5.3 µs per
  triangle (`m_uvs.py`); big parts are already deferred (`appearance_draw.py:302-309`).
- The animation timeline canvas finds each bar by a linear search (`animation_timeline_ui.py:160-173`,
  `animation_core.action`) and `_preview_drag` deep-copies the board per mouse move (`:445-456`):
  O(actions²) per paint, about 0.1 ms and 1 ms for 60 actions (counted): small.
- `animation_view._hide_extras` keys on `len(doc.Objects)` every frame (`animation_view.py:127`):
  0.125 ms for 6,300 objects (`m_anim_view.py`).
- `component_look.wanted` scans `doc.Objects` for meshes on every browser refresh with a
  component active (`component_look.py:49-55`): ~1-2 ms on 6,000 objects (guess); a type query
  would not be the same set (any `Mesh::` type counts), not worth the risk.
- `combine.CombineFeature._build` copies its inputs (`combine.py:117-131`, `bodies.global_shape`
  default copy) before the boolean: the copy could change FreeCAD's element names of the result
  (toponaming), so not a safe efficiency change.
- `bodies_row_ui._highlight` copies bodies before highlighting (`bodies_row_ui.py:223-245`): the
  highlight tessellates; tessellating the original would change the body's own stored
  triangulation, so the copy stays.
- `blend.References.repair` re-reads `src.Shape` and its edge list per lost reference
  (`blend.py:686-722`, `:622-634`): per edit of an earlier step, small.
- `component_move.steps` scans the whole document (`component_move.py:45-46`) once per
  component removed (`components.py:760-766`): per delete, a few ms.
- `com_ui` follow / marker size (`com_ui.py:61-87`, `:164-177`): covered by S02-04.
- `bodies_gui.sync` also runs `opacity.apply` and `selectable.apply` after every recompute
  (`bodies_gui.py:304-315`; 4.5 ms and 16.5 ms of the measured totals for 5 and 40 bodies,
  `g_looks3.out`): other chunks' modules; the coordinator may want them checked the same way.
- Start-up: `config.py`, `build_info.py`, `core_info.py`, `compat.py`, `components_core.py`,
  `compute_core.py`, `arrow_box_core.py`, `crashlog_core.py` are constants and pure helpers;
  `crashlog.start` opens one file and installs hooks (`crashlog.py:48-84`).
- Commands' `IsActive` (`commands.py:537-538`, `:616-621`, `component_colors_ui.py:572-576`) are
  cheap and only run when FreeCAD updates its actions (event-driven since 1.x,
  `src/Gui/MainWindow.cpp:1783-1824`).
- `curves.py`, `construct.py`, `component_pattern.py`, `component_move_ui.py`, `clipboard_ui.py`,
  `capture_ui.py`, `command_options.py`, `appearance_map_ui.py`, `coil_ui.py` (uses
  primitives_ui's handles: S10-07), `compute_ui.py`, `components_ui.py`, `bodypick.py`,
  `body_hover.py`, `body_visibility.py`: per operation, already bounded, or cached (`curves._Pool`,
  `blend.ShapeInfo`).

## Files read (54)

Read closely (every function that runs often, traced to callers): `browser_ui.py`,
`browser_core.py`, `appearance.py`, `appearance_draw.py`, `appearance_ui.py` (watch, look
editor link, panel), `appearance_edit_ui.py`, `appearance_textures.py`, `appearance_mapping.py`,
`animation_ui.py`, `animation_view.py`, `animation_timeline_ui.py`, `animation_video.py`,
`bodies_gui.py`, `bodies_panel.py`, `bodies.py`, `body_visibility.py`, `body_hover.py`,
`bodypick.py`, `component_colors_ui.py`, `component_look.py`, `components.py`, `com_ui.py`,
`combine_ui.py`, `coil.py`, `coil_ui.py`, `curve_pick.py`, `blend_field.py`, `blend.py`,
`construct_ui.py` (hover, previews), `commands.py`.

Read for structure, with their loops and handlers checked: `animation_video_core.py`,
`appearance_library.py`, `appearance_map_ui.py`, `arrow_box_core.py`, `bodies_row_ui.py`,
`build_info.py`, `capture_ui.py`, `clipboard_ui.py`, `combine.py`, `command_options.py`,
`compat.py`, `component_move.py`, `component_move_ui.py`, `component_pattern.py`,
`components_core.py`, `components_ui.py`, `compute_core.py`, `compute_ui.py`, `config.py`,
`construct.py`, `core_info.py`, `crashlog.py`, `crashlog_core.py`, `curves.py`.

For context only (other chunks, not audited here): `doc_epoch.py`, `primitives_ui.py`
(`_auto_operation` / `_changed`), `handle_look.py` (`PixelScale`), `animation.py` (key helpers),
`preview.py` (`recompute`), `vr_view.py` (`available`), `src/Gui/MainWindow.cpp`
(`updateActions`), `docs/fission180/quest-native/efficiency/sweep-02.md` and `sweep-10.md` (to
avoid duplicates).

## Verification (2026-12-14)

Adversarial check of this report (wave 1, W7). No source file was changed; scratch scripts and
their outputs are in `.fission180-cache/quest-native/sweep/v03/`. Measurements ran in the same
sandbox (4 shared x86_64 cores, load average 4.4-5.6 during the runs, no GPU), FreeCAD 1.1.4
AppImage (`freecadcmd`; the AppImage's Python with PySide6 offscreen).

**For Luca, in plain words.** All 13 problems are real: the code does what the report says, as
often as it says. Ten of the proposed repairs are safe as written (S03-03 needs one extra check,
noted under it). Three would have changed what you see in rare cases, and each now says how to
do it safely:
- **Publish Video (S03-08):** the faster in-between file drops see-through pixels. Fine for
  AVI and JPEG output; for PNG frames keep today's way.
- **Combine hover (S03-09):** skipping the copy makes the quick "is the pointer near this
  body?" test use the 3D view's slightly-too-small mesh box, so the very edge of a round tool
  could be missed. With an exact box instead it is safe, and even faster (0.5 ms instead of
  14 ms).
- **Sweep's path ball (S03-12):** skipping its idle work would also skip the "I am still here"
  signal that lets a click on the ball start a drag; the repair must keep that signal.

One saving is smaller than written: hoisting the browser's imports saves about 2 % of a
browser read, not 7 % (S03-02 c).

**Coverage.** Chunk 3 of `chunks.json` lists 54 files; the report's "Files read" lists the same
54 (compared by script: none missing, none extra).

**Verdicts.**

| Finding | Verdict | Fix as written | Re-measured here |
|---|---|---|---|
| S03-01 looks walk after every recompute | confirmed | safe | (GUI script read, not re-run) |
| S03-02 browser idle work | confirmed (a), decision (b), overstated (c) | a, c safe; b needs Luca | a: 14.28 ms -> 0.44 ms; c: 280 of 883 import calls |
| S03-03 face looks by distance | confirmed | safe with an `isValid()` guard | 870.6 ms -> 29.3 ms |
| S03-04 animation key per frame | confirmed | safe | (code read) |
| S03-05 hover re-scans the tree | confirmed | safe | 2.07 ms -> 0.0006 ms |
| S03-06 colour swatch per repaint | confirmed | safe | 36.4 ms (27.5-46.7), off 0.17 ms |
| S03-07 coil isInside x121 | confirmed, saving partly overstated | safe | (code read) |
| S03-08 video PNG round trip | confirmed | not safe for PNG frames; safe for AVI / JPEG | alpha test |
| S03-09 Combine hover copy | confirmed | not safe as written; safe with an exact box | 13.6 ms -> 0.52 ms |
| S03-10 event filters | confirmed | safe | (code read) |
| S03-11 colour wheel | confirmed | safe | (code read) |
| S03-12 path ball poll | confirmed, saving not measured | not safe as written (handle liveness) | (code read) |
| S03-13 double pick | confirmed | safe | (code read) |

**For the coordinator (cross-cutting, found while checking S03-02 c).** FreeCAD's
`obj.ViewObject` getter runs `PyImport_ImportModule("FreeCADGui")` on every access
(`src/App/DocumentObjectPyImp.cpp:255-270`), and with PySide6 loaded every import goes through
shiboken's `__feature_import__` hook (`v03/v_imports.py` printed the hook as
`<built-in function __feature_import__>`). In one browser read of 520 objects that was 520 of
the 883 import-hook calls. Any loop that reads `obj.ViewObject` per object per tick pays this;
reading it once per object and keeping the reference helps everywhere.

**Scripts written for this check** (`.fission180-cache/quest-native/sweep/v03/`):
`v_imports.py` (import calls per browser read), `v_alpha.py` (PNG vs BMP shot with alpha),
`v_meshbox.py` (mesh box vs exact box under `copy=False`), `v_optbox.py` (cost of the exact
box), `apply_verdicts.py` (wrote these notes). Re-run from the report's own scripts:
`m_itemdata.py`, `m_face_looks2.py`, `m_hover_row.py`, `m_rowcolor.py`.
