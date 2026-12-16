# Efficiency sweep, chunk 16 (`value_limits.py` ... `workspace_switch.py`: 38 files, 23,107 lines)

Wave 1 audit (W7). No source file was changed; every finding below is for wave 2 to fix, with its
tests. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/`, `Fission180Tests/` or `.fission180-cache/`.

## For Luca, in plain words

This chunk is almost the whole VR app (the frame loop, the room, the drawn controllers, the
laser as a mouse, the left-hand palette and ≡ menu, the panels, the number pad, the skyboxes) plus
the ViewCube, the VIEW workspace, Fit, versions / recovery copies and a few small modules. On the
Quest the VR code is the hottest code Fission has: it runs 72 to 90 times a second, on the same
thread that must hand the headset its next picture. What I found:

1. **A laser resting on the design still makes FreeCAD search the whole design four times a
   second.** On a big design (123,000 triangles) each search took about 42 ms here, so the
   picture froze four times a second while you only pointed (measured by the VR-frame probe,
   E3). When nothing in the design changed since the last search, the answer is the same: Coin
   already keeps a number that changes whenever anything in the scene does, so the search can be
   skipped then (S16-01).
2. **Every frame, VR looks up the same 17 Coin "fields" by name, at about 30 µs each** (a
   field is one value of a 3D node, such as where a controller is). Looked up once and kept,
   the same step costs 0.1 to 0.4 µs. That is about half a millisecond of every frame, always,
   for nothing (S16-02). The laser does the same with the 3D view's camera: about 31 lookups
   each time it moves, about 1 ms more per frame while you point around (S16-03).
3. **The left-hand palette is redrawn whole for every small change**: 8 ms (the tool rings) to
   20 ms (a group opened out) here, up to 25 times a second while the thumbstick or the laser
   moves over it. On the Quest that is a frozen picture each time. Keeping the unchanging part
   of the picture and redrawing only the lit tool gives exactly the same picture (checked pixel
   by pixel for every tool) for a fraction of the work (S16-04). The ≡ menu has the same habit.
4. **Panel pictures are padded to powers of two**: the opened-out palette becomes 1024 x 2048
   (8.4 MB) for a 560 x 1120 picture (2.5 MB); copying it to the graphics took 12 ms instead of
   2 ms. One extra transparent row and column gives the same picture for a third of the memory
   (S16-05), and closed panels keep their pictures (about 14 MB, plus the same again in
   graphics memory) when they could let them go (S16-06).
5. Smaller ones: each laser move makes the desktop's 3D view redraw for nothing through
   FreeCAD's light (S16-07), Fit measures every body when it only needs to know that one is
   shown (17 ms to 0.1 ms with 120 parts, S16-08), a few things asked again every frame (S16-09),
   and the VIEW workspace's ViewCube timer and event filter (S16-10).

None of the fixes changes what you see or what a click does; each says which test proves it.

## How it was measured

Sandbox: 4 x86_64 cores shared with other agents (load 5 to 8 during the runs), Mesa llvmpipe, no
GPU. FreeCAD 1.1.4 AppImage (`.fission180-cache/freecad/squashfs-root`): its Python with PySide6
6.8.3 (offscreen, the GUI tests' DejaVu fonts) and pivy (Coin 4.0.3) for the panel, palette,
pivy and filter benchmarks, with Fission's VR modules loaded without FreeCAD (`common.py`);
`freecadcmd` for Fit. Scripts and raw outputs: `.fission180-cache/quest-native/sweep/s16/`
(`sizes`, `bench_palette`, `bench_upload_detail`, `bench_palette_cache`, `check_palette_cache`,
`check_palette_clip`, `check_palette_cull`, `prof_palette`, `bench_small`, `bench_pivy`,
`bench_filter`, `bench_fitbox`, each `.py` + `.out`). Times are medians of 7 to 20 runs unless
said; the spread is in the `.out` files.

Per-frame VR costs come from the W7 VR-frame probe's raw data (E3, another agent of this wave,
real FreeCAD under Xvfb with the pretend headset `Fission180Tests/gui/fake_xr.py`):
`.fission180-cache/quest-native/E3-vr-frame/out/full1/e3-results.json` and `out/full2/prof-*.txt`
(`python3 .fission180-cache/quest-native/E3-vr-frame/summarize.py out/full1/e3-results.json`).
I re-read its numbers, I did not re-run it; where a finding leans on E3 it says so, so the two
reports are not counted twice.

**Quest numbers are guesses**: CPython, Qt's raster painter and pivy on the XR2 Gen 2 are taken
as 2 to 3 times slower than this sandbox per thread.

## Findings (ranked by expected saving on the Quest)

| Id | What | When | Cost here | Saving |
|-|-|-|-|-|
| S16-01 | Still laser re-sends a move (a full pick) every 0.25 s | per frame, laser on the design | ~42 ms x 4/s on a 123k-triangle design | all of it while the scene is unchanged |
| S16-02 | Room, controllers, skybox: Coin fields looked up by name | every frame | ~17 x 30 µs = 0.4-0.66 ms/frame | ~0.5 ms/frame |
| S16-03 | Laser: camera fields and FreeCAD wrappers looked up per move | per frame while the laser moves | ~31-45 x 30 µs + ~0.15 ms | ~1.0-1.5 ms per moving frame |
| S16-04 | Palette / ≡ menu repainted whole for each change | per event (stick, laser), up to 25/s | 8-20 ms per palette paint, ~5 ms per menu paint | >= 50 % exact (prototype), up to ~90 % |
| S16-05 | Panel textures padded to powers of two | per panel picture, resident | fan 8.4 MB, 12 ms upload | -70 % bytes, 12 -> 2 ms |
| S16-06 | Closed panels keep their pictures | resident while closed | ~14 MB + GL copies | ~14 MB RAM, ~14 MB GPU |
| S16-07 | Camera swap notifies through FreeCAD's light rotation | per laser move / handle swap | desktop redraw + root cache | one redraw per move |
| S16-08 | Fit measures every object | per operation (Fit, Home, new design) | 17.4 ms / 120 parts | -> 0.11 ms |
| S16-09 | Small things asked again every frame | every frame | ~0.05-0.1 ms/frame | most of it |
| S16-10 | VIEW workspace: ViewCube timer, event filter | idle / per event in View | 25 wake-ups/s; 5.1 µs/event | timer off; 1.8 µs/event |

### S16-01 A laser held still on the design re-sends a full move four times a second (freeze; per frame while the laser rests on the design)

- When: every frame the laser is in the 3D scene and not on a panel (`vr_pointer.Layer._update`,
  `vr_pointer.py:729-733`). A laser held still sends no move, except that `_still` turns false
  every `REFRESH_S = 0.25` s (`vr_pointer.py:58`, `:806`), so a full move is sent 4 times a second
  "because the design may change under it" (`vr_pointer.py:52-55`).
- Evidence: a move is the swap of the camera, our own ray pick (`_pick`, `vr_pointer.py:519-535`)
  and a Qt mouse move into FreeCAD, whose selection node does its own pick for the preselection
  (`QApplication.sendEvent`, `vr_pointer.py:564`). E3, phase `heavy_still` (laser held on a design
  of 123,132 triangles): 0.14 moves per frame (the refresh), frame median 1.13 ms, **p90 41.1 ms,
  max 46.1 ms**, the pointer layer 5.67 ms per frame on average; `heavy_sweep` (a move every
  frame): 42.6 ms per move. Light design (`design_still`): 0.37 ms per frame on average.
- Cost: on a heavy design ~4 x 42 ms = ~170 ms of CPU per second and four dropped frames a
  second here while the person only points; on the Quest (guess, 2-3x) four 85-130 ms freezes a
  second: the world visibly stutters. It is the common state (pointing, reading the design).
- Fix (same results): Coin gives every node a number that changes whenever anything under it
  notifies (`SoNode::notify` sets a new id, `.fission180-cache/android/src/coin-gl4es/coin/src/nodes/SoNode.cpp:506-521`;
  checked with pivy: `root.getNodeId()` changes after a child's field changes, stays when the
  notification is held, 0.38 µs a call). After each `Pointer._send` returns, keep
  `scene.getNodeId()` of the graph `_pick` uses (the render manager's scene graph, cached as in
  S16-03). In `Layer._update`, a still laser past `REFRESH_S` sends its refresh move only when
  `pointer.scene_changed()` (the id differs) is true; a pointer without `scene_changed` (the unit
  tests' fake) counts as changed, so `Fission180Tests/unit/test_vr_pointer.py` (StillLaser,
  `test_refreshed_now_and_then`, `test_pulled_back_with_no_hit...`) keeps passing unchanged. Any
  change that can alter the pick or the preselection (a recompute, visibility, a dialog's
  preview, a handle, the preselection itself, the desktop camera) notifies the scene, so the
  refresh still happens then, at the same 0.25 s cadence. What no longer happens: re-sending a
  ray that drifted by less than the still tolerance (`STILL_M` 0.3 mm, `STILL_DEG` 0.05°) onto an
  unchanged scene; that tolerance is already accepted between refreshes today.
- Saving: in `heavy_still` the refresh moves go from 4/s to 0/s while nothing changes (~170 ms
  of CPU per second and the four hitches). While a dialog with handles is open, VR's own handle
  work notifies every frame (E3 `extrude`: DepthBuffer[Fission180VrOnTop] 1.02 notifications
  per frame) and the refresh stays as today: no loss there. S16-07 removes another per-move
  notification; without it the gate still works (those notifications happen inside `_send`,
  before the id is kept).
- Behaviour risk: low-medium; a deferred handler that changes the scene after every move would
  keep the refresh at 4/s (no regression, no saving): check with E3's `heavy_still` counts.
- Test: `test_vr_pointer.py` unchanged; new unit test with a pointer reporting
  `scene_changed() == False` (no refresh) / `True` (refresh at `REFRESH_S`); GUI
  `vr_scene_steps.py` (s5 aim at a dimension), the VR pointer scenarios, `xr_check.sh`; E3
  `heavy_still`: pointer moves per second 4 -> 0.
- **Verification (2026-12-14): CONFIRMED (mechanism and cost while the laser counts as still);
  fix not behaviour-identical as written.** Checked: `REFRESH_S` (`vr_pointer.py:58`), `_still`
  false past it (`:806`), the move at `:729-731`. E3 `full1` (`summarize.py`): `heavy_still`
  pointer_send 0.14/frame, p90 41.07 ms, max 46.1 ms, layer_pointer 5.67 ms/frame; the design
  root's only notifications there are the swap's own `Rotation.field` (0.11/frame), so after the
  gate nothing else would reopen it. The id mechanism re-checked with the AppImage's pivy
  (`.fission180-cache/quest-native/sweep/s16/verify_nodeid.py` + `.out`): a child's field change gives the root a new id, a held
  notification does not; `getNodeId` 0.12 us (0.12-0.55). The render manager's root stays the
  same object for the viewer's life (`src/Gui/Quarter/QuarterWidget.cpp:622-657`; a camera type
  change only swaps the camera inside it, `src/Gui/Quarter/SoQTQuarterAdaptor.cpp:272-284`).
  Edge cases found:
  1. Preselection also depends on state outside the scene: the selection gate. FreeCAD does not
     re-check the current preselection when a gate is added or removed; today the next refresh
     (<= 0.25 s) does. Fission sets gates in 11 modules (wrapped by `selection_ui.py:330-360`), e.g.
     a tool chosen with the left stick on the Y palette while the right laser rests on a face:
     with the gate the face can stay lit (or unlit) until the hand moves. Clicks are not affected
     (a press does its own pick). Needed: a counter bumped by `selection_ui._add_gate` /
     `_remove_gate` counted in `scene_changed()`, plus a slow unconditional refresh (1-2 s) for
     gates set from C++.
  2. VR draws handles at a size that follows the head (`vr_scene.py:629-642`) and picks them at
     that size with notifications held (`:745-793`), so a head move can change what a still laser
     hits on a handle without a notification. In E3 `extrude` the design root gets
     `DepthBuffer.field` 1.01/frame, which keeps the gate open while bands exist; a handle kit
     without a band (not checked whether one exists) would be stale.
  3. How often a hand-held Quest laser counts as still is unverified: the laser's origin is the
     raw aim position (only its direction is weighted, `vr_view.py:202-240`), and still means
     within 0.3 mm and 0.05 degrees of the last *sent* move; E3's pretend headset holds perfectly
     still. If a real hand seldom meets it, a move goes every frame (`heavy_sweep`: 42.6 ms each)
     and this gate saves little. "It is the common state" is a guess.
  Revised saving: as claimed (refresh moves 4/s -> 0, ~170 ms CPU/s on a 123k-triangle design)
  while the laser meets the still tolerance; the share of real headset time is unknown.

### S16-02 The room, the drawn controllers and the skybox look up Coin fields by name every frame (CPU; every frame, always while VR runs)

- When: `Room.update` and `Room.after` every frame (`vr_view._frame`, `vr_view.py:487`, `:499`).
- Evidence: with this pivy, `node.field` (and `node.getField("name")`) costs 28-34 µs, a kept
  field's `setValue` 0.35 µs and `getValue` 0.09 µs (`bench_pivy.out`, with and without PySide's
  import hook; E3 measured 30-42 µs inside FreeCAD). Lookups per frame:
  - `_show` reads `switch.whichChild.getValue()` (`vr_room.py:185`): 10 calls a frame (floor and
    ruler `:602-603`; per hand the follow switch, the drawn controller, the finger tips
    `:628-629`, `:637`; laser and label `:661`, `:669`). E3 profile: 1,200 `_show` calls in 120
    frames;
  - `_set_pose` (`vr_room.py:189-192`): `translation` and `rotation` per seen hand (`:627`);
  - the head light `self.light.direction` (`:615`); the laser `laser_line.point`, `laser_dot.translation` (`:654-655`);
  - while the world moves (a grab, the smoothing settling): `apply_world` 4 more (`:509-513`);
  - a moving control of a drawn controller (trigger, grip, stick): `move` 3 and `glow` 4-5
    (`vr_controller.py:108-112`, `:119-121`), per changed part;
  - the skybox's place every frame and the matrix's three scrolls (`vr_skybox.py:340`, `:344`).
  Baseline 17 lookups a frame; E3: 48.8 `getField` calls per frame in `design_sweep` of which
  ~31.8 are the pointer's (S16-03), 17-21 in phases without a move; `room_update` 0.40-0.66 ms
  and `room_after` 0.08-0.19 ms per frame (all phases, `full1`).
- Cost: ~17 x 30 µs = ~0.5 ms every frame here (36-45 ms of CPU a second at 72-90 Hz, 4-6 % of
  the frame budget), more with a moving control or the matrix skybox; Quest (guess) 1-1.5 ms a
  frame.
- Fix (same results): look each field up once when the node is made and keep it with its node,
  as `vr_scene._Kit` already does (`vr_scene.py:199-205`, "pivy's kit.field looks it up by name
  each time: most of this module's time per picture"): `_Follow`, `_Tips`, `Room` (light,
  laser, label, world, centre, the switches' `whichChild`), `_PartNode` (transform's three,
  material's four, `textured.whichChild`), `Skybox` (place, scrolls); `_show(field, want)`
  reads and sets through the kept field (`field.setValue` is what pivy's `__setattr__` does).
  The nodes are VR's own and live as long as the room, so the kept fields stay valid.
- Saving: ~0.5 ms a frame (~0.45 ms of 0.5-0.85 ms), more while controls move.
- Behaviour risk: none (same calls on the same fields).
- Test: GUI `vr_app_steps.py` (room, controllers, skyboxes, laser dimming, scale label),
  `xr_check.sh`; E3 `getField/frame` should fall by ~17.
- **Verification (2026-12-14): CONFIRMED.** Counted in `vr_room.py`: `_show` 10 a frame (`:602`,
  `:603`, `:628`, `:629`, `:637` per hand, `:661`, `:669`), `_set_pose` 2 per hand (`:627` ->
  `:189-192`), the light `:615`, the laser `:654-655`: 17. It matches E3 exactly: `getField/frame`
  11.0 in `idle_nohands` (10 `_show` + light, no hands) and 18.6-18.8 with hands; inside FreeCAD
  `pivy_attr_field_us` 29.8 against `pivy_cached_setValue_us` 0.27 (E3 facts). The fix is safe:
  VR's own nodes, kept beside their pivy wrapper (which holds a ref), as `vr_scene._Kit` does
  (`vr_scene.py:199-205`). Mind one place: the skybox rebuilds its kinds and scrolls when the
  look changes (`vr_skybox.py:325-330`), so its kept fields must be taken again then. Only the
  `*_core` modules have unit tests (`test_vr_controller.py` imports `vr_controller_core` only),
  so no fake-coin test breaks. Saving stands: ~0.5 ms a frame.

### S16-03 Each laser move looks the view's camera fields up by name 31 to 45 times and fetches FreeCAD wrappers again (CPU; per frame while the laser moves, and per handle camera swap)

- When: every pointer move (every frame while the laser moves over the design: E3
  `design_sweep` 1.0 move per frame) and every camera swap a handle asks for through
  `shared.note_recent` (`vr_pointer.py:559-562`; E3 `extrude`: 2.48 swaps per frame).
- Evidence: `_read_camera` reads 6 fields by attribute (`vr_pointer.py:69-82`), `_write_values`
  writes 6 (`:85-94`); per move: `swapped_camera` read + write + write back (`:118`, `:121`,
  `:125`), `before`/after reads in `_send` (`:558`, `:568`), `aspectRatio` in `_camera` (`:338`):
  31 lookups, +7 when the refit finds a better camera (`:550-554`), +18 per extra swap. E3:
  `getField` 48.8 per frame in `design_sweep` (31.8 of them the pointer's), 63 in `extrude`;
  cProfile `full2/prof-design_sweep.txt`: 5,858 `getField` calls = 0.32 s of 1.39 s profiled.
  Also per move: `view.getCameraNode()` 2-3 times (`:117`, `:335`; 30 µs each in the profile),
  `getViewer().getSoRenderManager().getSceneGraph()` in `_pick` (`:526-531`;
  `SoRenderManager_getSceneGraph` 100 µs a call), `from pivy import coin` in `_is_perspective`
  4-5 times (`:63-66`).
- Cost: ~1.0-1.5 ms per moving frame here (31-45 x ~30 µs + ~0.15 ms of wrappers), ~1.4 ms a
  frame more in Extrude with its handles; Quest (guess) 2-4 ms a frame.
- Fix (same results): a small module cache `node address -> (node, its fields)`, the node held
  (`ref()`) while cached so the address cannot be reused, rebuilt when `getCameraNode()` gives
  another node (FreeCAD makes a new camera node when the camera type changes); `_read_camera`
  and `_write_values` use the kept fields; `move` fetches the camera node once and passes it on;
  `Pointer` keeps its viewer's render manager and scene root (FreeCAD sets that scene graph once
  per viewer: `src/Gui/View3DInventorViewer.cpp:578`, cleared at `:729`); `_is_perspective`
  uses a module-level import. `swapped_camera(view, camera)` keeps its signature (handles call it).
- Saving: ~1.0-1.4 ms per moving frame (E3 `design_sweep` pointer layer 2.39 ms a frame);
  ~1.4 ms a frame in Extrude.
- Behaviour risk: low (same values read and written in the same order).
- Test: GUI VR pointer scenarios (clicks, drags of Extrude's arrow, Move, sketch dimension),
  `vr_scene_steps.py`; switching Orthographic / Perspective while VR runs (the cache follows the
  new camera node).
- **Verification (2026-12-14): CONFIRMED (cost); one part of the fix breaks the unit tests.**
  Counted: `swapped_camera` 6 + 6 + 6 (`:118`, `:121`, `:125`), `_send` 6 + 6 (`:558`, `:568`),
  `_camera` 1 (`:338`) = 31; refit +7; a handle's swap +18. E3: `getField/frame` 48.6 in
  `design_sweep` against 18.8 still, i.e. ~30 per move; `prof-design_sweep.txt`: 5,858 `getField`
  = 0.32 s of 1.39 s, `SoRenderManager_getSceneGraph` 120 calls 12 ms, `_is_perspective` 480 calls
  22 ms (most of it `isOfType` + `getClassTypeId`, not the import: keeping the perspective flag in
  the camera cache removes those calls too). The scene root and render manager do stay for the
  viewer's life (see S16-01). Not safe as written: "a module-level import" of pivy in
  `vr_pointer.py` breaks `Fission180Tests/unit/test_vr_pointer.py`, which imports `vr_pointer` in
  plain `python3` with neither pivy nor PySide (`tools/fission180/run_tests.sh:162`; here
  `python3 -c "import pivy"` -> ModuleNotFoundError, and the 82 tests of `test_vr_pointer` +
  `test_vr_look` pass today). Use an import done once on first use and kept in a module global.
  Also use the kept render manager only after `widget()` succeeded in the same call (as `move()`
  already returns early for a dead view, `:358-360`), so a closed view never reaches a stale C++
  pointer. Saving stands (~1.0-1.4 ms per moving frame).

### S16-04 The Y palette and the ≡ menu repaint their whole picture for every highlight, marker or hover change (freeze; per event, up to 25 a second)

- When: the palette is painted again whenever `dirty` and at most every `PAINT_EVERY_S = 0.04` s
  (`vr_menus.py:70`, `:567-584`); dirty on every stick step of 2° (`:502-506`, `vr_menus_core.py`
  `Palette.stick`) and every laser hover change (`:591-602`). The ≡ menu on every hover change
  (`:1373-1383`, `:1317-1326`).
- Evidence: a full palette picture (`PaletteUI._paint`, `vr_menus.py:825-870`): **base 360 x 720:
  3.8-8.7 ms; fan 560 x 1120 (SOLID, a 15-tool group open): 16-20 ms** (`bench_palette.out`,
  `check_palette_cull.out`); cProfile (`prof_palette.out`): 45 % in `drawPath` of the ring sectors
  (0.217 of 0.481 s), then rounded rects and text. E3 `menu`: ~4.9 ms per ≡ menu paint (1.22 ms a
  frame at 0.25 paints a frame); `y_palette` 0.57 ms a frame on average.
- Cost: while the stick sweeps the opened-out palette: up to 25 x 18 ms = ~450 ms of CPU a second
  here; on the Quest (guess) 35-55 ms per paint, i.e. the frame rate collapses while choosing a
  tool.
- Fix (exactly the same picture): keep the palette's picture without highlight, marker and
  caption (made once per build, look, fanned group and greyed/ticked state; it changes only when
  `_refresh_states` reports a change). For a change, start from it, clear only the changed area
  (the old and new lit slot's sector bounds plus 4 px, the marker's old and new triangle, the
  caption's rect) and run the same drawing calls in the same order, clipped to that area,
  skipping items whose bounds miss it (bounds of every slot worked out once per build). Same
  for the ≡ menu (the old and new hovered button).
  Prototype on the base palette: the exact clipped variant gave **0 differing pictures out of 22
  tool highlights** (`check_palette_clip.out`, `check_palette_cull.out`) and cost 1.8 ms against
  3.8 ms for a full paint in the same run (4.5 vs 8.3 ms in a busier one), unoptimised (slot
  bounds recomputed each time). A naive overlay without clearing costs 0.40 ms (base) / 1.33 ms
  (fan) (`bench_palette_cache.out`) but **differs by 1-5 pixels on 12 of 22 tools**
  (`check_palette_cache.out`): not acceptable as is.
- Saving: >= 50 % per paint measured exactly; with the slot bounds kept, the work is one or two
  slots, the marker and the caption (estimate 80-90 %).
- Behaviour risk: medium (pixel equality must hold for every target): guarded by the test below.
- Test: new GUI-less unit test (PySide6 offscreen, like `check_palette_clip.py`): for every tab,
  every tool / group / fanned item / pointer angle and every look (Dark, Light, Neon Lights,
  keyed), the incremental picture equals a full repaint byte for byte; GUI `vr_menus.py`
  scenario; E3 `y_palette`, `menu` paint ms.
- **Verification (2026-12-14): CONFIRMED (cost); the saving is measured on part of the cases
  only.** `_paint` draws everything each time (`vr_menus.py:825-870`); a marker step makes it dirty
  (`vr_menus_core.py:456-474` returns "pointer" -> `vr_menus.py:502-506`), so does a hover
  (`:591-602`); at most every `PAINT_EVERY_S` (`:70`, `:580-584`). The exact prototype
  (`check_palette_cull.py`) checks only the base palette's 22 tool highlights, with the marker
  off (`pointer = None`) and one look: groups, the fan (the 16-20 ms case has no exact-variant
  timing), fanned items, marker moves, caption changes and the other looks are not yet shown
  equal. The kept picture must be keyed on everything `_paint` reads apart from the
  highlight and the marker: the build, `_colours()` (look and keying), `fanned`, and each
  command's state and icon (`_refresh_states`, `:556-565`). Each paint is still followed by an
  upload (fan 12 ms as written: S16-05). Safe only with the full pixel test the report asks for.
  Revised saving: >= 50 % per base-palette paint (1.81 vs 3.77 ms, 4.46 vs 8.27 ms); fan and menu
  not measured.

### S16-05 Panel pictures are padded to the next power of two (RAM, GPU, CPU; per panel picture, and resident)

- When: every panel upload (`vr_panels.Panel._upload`, `vr_panels.py:257-278`): the palette
  and menu paints (S16-04), the number pad, the X panel and dialog grabs.
- Evidence: `_pot` (`:108-109`) then `rows.copy(0, 0, full_w, full_h)` (`:271`). Sizes
  (`sizes.out`, E3 upload sizes): fan 560 x 1120 -> 1024 x 2048 (**8.4 MB for a 2.5 MB picture**),
  palette 360 x 720 -> 512 x 1024 (2.1 MB for 1.0), ≡ menu 416 x 643 -> 512 x 1024 (2.1 for 1.07),
  number pad 284 x 472 -> 512 x 512 (1.05 for 0.54), Extrude's task panel 382 x 525 -> 512 x 1024
  (2.1 for 0.8). One fan upload: **12.0 ms (9.7-16.9) as written, 2.0 ms (1.9-6.0) with one
  extra row and column**; base 0.97 vs 0.66 ms (`bench_upload_detail.out`, `bench_palette.out`):
  the time is in allocating and touching the padded copies (copy 3.1 ms, bytes 3.8 ms).
- Why the padding is not needed: Coin resizes an image only when the GL lacks non-power-of-two
  textures (`coin/src/rendering/SoGLImage.cpp:1632-1637`); it has them for GL >= 2.1 or
  `GL_ARB_texture_non_power_of_two` (`coin/src/glue/gl.cpp:2536-2538`); the panels ask for
  `textureQuality 0.4` (`vr_panels.py:165`): linear, no mipmaps (Coin's mipmap limit 0.5,
  scale-up limit 0.7, `SoGLImage.cpp:72-85`, `:1976-1984`); gl4es on GLES 3 takes such a texture
  as it is (clamp, no mipmaps: `gl4es/src/gl/texture.c:1301-1322`, `glx/hardext.c:346-349`).
- Fix (same picture): pad to `(w + 1, h + 1)` instead of powers of two (the transparent row and
  column keep the same blend at the right and top edges that the padding gives today; the texture
  coordinates stay `w / full_w, h / full_h`), and do the mirror/pad in one step.
- Saving: texture bytes -60 to -70 % (all panels together ~16 MB -> ~6 MB in the SoSFImage
  copies, the same again in GL textures); 10 ms per fan upload here; GPU upload bandwidth the
  same proportion.
- Behaviour risk: low; depends on NPOT support (desktop GL >= 2.1; gl4es: W1 to confirm on the
  headset; keep the power-of-two path as a fallback when `GL_VERSION` < 2.1).
- Test: VR GUI scenarios' eye snapshots (`vr_drive.py` / `vr_app_steps.py`) pixel-compared before
  and after; W1's gl4es pixel comparison.
- **Verification (2026-12-14): CONFIRMED (cost and sizes); the fix as worded changes some
  edges.** `_pot` (`vr_panels.py:108-109`) and the copy (`:271`) checked; Coin's CLAMP is
  CLAMP_TO_EDGE (`coin/src/rendering/SoGLImage.cpp:126-130`, `:1721-1735`); no mipmaps at
  textureQuality 0.4 (`:1976-1984`). The catch: a dimension that already is a power of two gets
  no transparent column today, so its edge texel is clamped at full strength. That happens:
  E3 shows "X browser 256x243->256x256" (its width), the first 4 x 4 blank, and any picture
  capped at `MAX_TEXTURE` 4096 (`vr_panels.py:46`, `:264-266`). Padding every picture to w + 1
  would put a transparent column there and fade the last half texel of that edge (s = 256/257 is
  the boundary, sampled half and half): a different picture. Fix: add the transparent row or
  column only along a dimension that is not a power of two today; then the texels sampled are
  the same. Sizes re-added: fan, base, menu, pad and task panel ~15.75 MB -> ~5.97 MB (-62 %).

### S16-06 Closed panels keep their full pictures (RAM, GPU; resident while closed)

- When: always after a panel was shown once: `_hide` only switches the panel off
  (`vr_menus.py:542-554`, `:1359-1365`, `vr_keypad.py:364-367`); the SoTexture2 keeps its image and
  Coin keeps the GL texture.
- Evidence: palette base 2.1 MB + fan 8.4 MB (the fan stays at 8.4 MB after the group folds back),
  ≡ menu 2.1 MB, number pad 1.05 MB: ~13.7 MB in Coin images, the same in GL textures once drawn
  (shared memory on the Quest).
- Fix (same picture): on hide, set the panel's image to a 1 x 1 transparent picture. Nothing is
  shown in between: the palette repaints at once when it shows (`_show`: `swapped` makes it due,
  `vr_menus.py:575-584`), the menu too (`_open` sets `painted_at = None`, `:1356-1357`); the
  number pad needs `self._painted = None` in `_hide` so its first frame paints (it compares the
  look first, `vr_keypad.py:376`), one paint per show (~1-2 ms).
- Saving: ~14 MB RAM + ~14 MB GPU while the panels are closed (most of the time); ~5 + 5 MB once
  S16-05 is in.
- Behaviour risk: low.
- Test: GUI `vr_menus.py`, `vr_panels.py` scenarios (open, close, reopen: same pictures); number
  pad scenario in `vr_app_steps.py`.
- **Verification (2026-12-14): CONFIRMED for RAM; the GPU half is REFUTED; two traps in the fix.**
  The panels do keep their pictures (`vr_menus.py:542-554`, `:1359-1365`, `vr_keypad.py:364-367`).
  But a new image on an SoTexture2 only marks its GL image out of date
  (`coin/src/nodes/SoTexture2.cpp:706-720`); the GL texture is replaced in `GLRender` (`:533-566`),
  which never runs while the panel's switch hides it. So the GL copy stays until the panel is
  drawn again, and the 1 x 1 picture frees only the CPU copy. Traps: (1) `vr_keypad._hide` runs
  every frame while no value field exists (`vr_keypad.py:308-323`, `_hide` at `:322`); blanking there must
  happen only when the pad goes from shown to hidden, or it uploads a 1 x 1 picture and notifies
  the room every frame. (2) Not in `Panel.visible` for every panel: `MirrorPanel` skips unchanged
  uploads (`vr_panels.py:606-609`) and would come back blank. Revised saving: ~13.7 MB of RAM
  (~5 MB after S16-05), no GPU saving.

### S16-07 Each camera swap notifies the design through FreeCAD's light rotation: the desktop view redraws and the root's cache is dropped for nothing (CPU/GPU; per laser move and per handle swap)

- When: every `swapped_camera` (S16-03): the pointer's own and the handles'.
- Evidence: FreeCAD connects its fill light's rotation to the camera's orientation
  (`src/Gui/View3DInventorViewer.cpp:533-535`, placed first under the selection root `:541-555`).
  The swap holds the camera node's notifications (`vr_pointer.py:119`), but the connected field
  still notifies its own node and, through it, the design's root: E3 counts "Rotation.field
  <SoFCUnifiedSelection/TransformSeparator/Rotation>" 2.0 per frame in `design_sweep` (one swap,
  one swap back), 3.2 in `extrude`, 0.12 in `heavy_still` (0.14 moves per frame) where the
  desktop view also painted 0.09 times a frame although nothing changed.
- Cost: on the PC a full redraw of the desktop 3D view per refresh move when nothing else
  changed (on a big design several ms of CPU and GPU), and the selection root's caches
  invalidated per swap; it also keeps S16-01's gate open while handles swap the camera.
- Fix (same picture): find that SoRotation once per view (first child of the first
  SoTransformSeparator child of `view.getSceneGraph()`, checked by type; none found: do nothing)
  and hold its notifications for the length of the swap, as the camera's are. The camera ends
  as it was, so the rotation's value after the swap equals the value before (a connected field is
  read from its master).
- Saving: one desktop redraw per pointer move that changed nothing (E3: ~0.09 a frame in
  `heavy_still`), two root notifications per swap.
- Behaviour risk: low-medium (relies on FreeCAD's node layout; falls back to today's behaviour).
- Test: E3 notification counts (Rotation.field per frame -> 0); GUI VR pointer scenarios; desktop
  preselection still drawn when the VR laser changes it.
- **Verification (2026-12-14): CONFIRMED.** `lightRotation` is connected to the camera's
  orientation (`src/Gui/View3DInventorViewer.cpp:533-535`, connected again to the new camera on a
  type change, `:3429`, so the same SoRotation stays) and is the first child of the SoTransformSeparator
  that is the selection root's first child (`:540-555`). Coin notifies a slave field through
  `notifyAuditors` whatever the master node's notify flag is (`coin/src/fields/SoField.cpp:1528-1550`),
  which is why `enableNotify(False)` on the camera (`vr_pointer.py:119`) does not stop it (E3
  `design_sweep`: 1.99 a frame at 1 swap a frame). Re-checked with pivy (`sweep/s16/verify_nodeid.out`):
  camera held -> the root still gets a new id; camera and rotation held -> the root id stays and
  the rotation reads the restored camera value afterwards (the slave is marked dirty before the
  notify check, `SoField.cpp:1518-1526`). On the Quest with no desktop view shown the saving is the
  two root notifications per swap, not a redraw.

### S16-08 Fit computes the box of every shown object only to learn whether anything is shown (freeze; per operation: Fit, ViewCube Home, a new design)

- When: `view_fit.fit` (`view_fit.py:244-256`) from F6 / Fit (`view_fit_ui.py`), Home
  (`viewcube_ui.py:247`), `show_new_design` (`home_ui.py:1327`), `orbit_ui.py:375`.
- Evidence: `if content_box(doc).isValid(): view.fitAll()` (`view_fit.py:253-254`): `content_box`
  (`:132-153`) reads every object's `Shape`, its `BoundBox` and global placement and adds 8
  corners, and FreeCAD's own `fitAll` then does its own work. 120 filleted parts (26 faces each):
  **17.4 ms for the scan, 0.11 ms stopping at the first shown part** (`bench_fitbox.out`, without
  the extra `_shows()` visibility checks the real scan also makes).
- Fix (same result): `has_content(doc)` with the same filters as `content_box`, returning True
  at the first object whose box is valid; `fit` uses it (only `view_fit` uses `content_box`).
- Saving: ~0.15 ms per shown object per Fit (17 ms with 120 parts here; Quest 35-50 ms).
- Behaviour risk: none (the union of boxes is valid iff one of them is).
- Test: GUI Fit scenarios (empty design, sketch, design), ViewCube Home.
- **Verification (2026-12-14): CONFIRMED.** `fit()` only asks `isValid()` (`view_fit.py:253-254`);
  `content_box` has no other caller (grep: only `view_fit.py:253`); `_add` skips invalid boxes
  (`:61-65`), so the union is valid iff one box is. `has_content` must keep the per-object
  `try/except: continue` (`:138-152`) and the same filters, including `_shows`. `bench_fitbox.out`:
  17.42 ms vs 0.11 ms (freecadcmd). Per Fit, not per frame.

### S16-09 Small things asked again every frame (CPU; every frame)

- The number pad's `_find` asks for the 3D view's widgets and scans the viewport's children
  every frame (`vr_keypad.py:283-297`, `:108-137`); E3: the keypad layer 0.034-0.045 ms a frame
  with no value box, 0.086-0.092 ms with Extrude's boxes. Keep `(view, gl, viewer)` while the
  view stays the same.
- The menus layer rebuilds `vr_look.key()` (a sorted tuple of the whole palette) every frame
  (`vr_menus.py:346-352`, `vr_look.py:318-326`): 5.6 µs (`bench_small.out`, E3 5.1-5.9 µs).
- Function-level imports in per-frame / per-move code go through PySide's import hook (~1.2 µs
  each, E3 `function_import_us`): `vr_pointer._is_perspective` 4-5 per move (`vr_pointer.py:64`),
  `_mouse_event` (`:486`), `_send` (`:541`), `_qt_button` (`:605`), `vr_panels.alive` per widget
  check (`vr_panels.py:76`), `vr_look.key` (`:321`), `vr_menus._look_key` (`:228`). Module-level
  imports (all of these modules already import from `.compat` or are VR-only).
- Saving together: ~0.05-0.1 ms a frame (3-9 ms of CPU a second). Behaviour risk: none.
  Test: `xr_check.sh`, VR GUI scenarios.
- **Verification (2026-12-14): CONFIRMED (small); the import part is not safe as written.**
  `_find` per frame (`vr_keypad.py:283-297`, `:108-137`) and `_look_key` per frame
  (`vr_menus.py:346`, `vr_look.py:318-326`; E3 5.2 us) checked. "All of these modules already import
  from `.compat`" is wrong for `vr_pointer.py`: its top-level imports (`:40-49`) have neither
  `.compat` nor pivy, and `test_vr_pointer.py` imports it in plain `python3` without PySide or pivy
  (`run_tests.sh:162`). A top-level `from .compat import ...` there breaks those unit tests; use an
  import done once on first use. `vr_panels.alive`'s `import shiboken6` must stay guarded (at module
  level an ImportError would take every VR panel down; today `alive` answers False). `vr_look`'s
  `from . import theme` can move up (`test_vr_look.py` imports `theme` in plain Python). Revised
  saving: the keypad layer is 0.036-0.045 ms a frame in all (E3), so ~0.02-0.06 ms a frame.

### S16-10 While the VIEW workspace shows: the ViewCube timer keeps polling, and the app-wide filter looks up three enums per event (battery; idle / per event)

- ViewCube: View holds the cubes (`view_ui.py:559-565` -> `viewcube_ui.hold`, `viewcube_ui.py:933-946`),
  but the 40 ms timer (`:50`, `:949-959`) keeps calling `_tick` 25 times a second
  (`:906-926`: `Gui.activeView()`, the cube, its visibility). E2-idle measured `_tick` at 8 µs; the
  cost is the 25 wake-ups a second. Fix: stop the timer while a reason holds the cubes and start
  it again when the last one lets go (`hold` already calls `_tick()` then). Same for a window that
  is never shown (the Quest: see Notes). Overlaps E2-idle's ViewCube item (`idle.md`, point 4).
- `view_ui._Filter.eventFilter` (`view_ui.py:910-929`), installed on the whole application while
  View shows (`:970`), compares each event with `QtCore.QEvent.KeyPress`, `.Show`, `.Resize` looked
  up per event: 5.08 µs per event as written, 3.31 µs with the three kinds in module constants
  (`bench_filter.out`; 0.34 µs with no filter). Same fix as S03-10.
- Saving: 25 wake-ups a second in View; ~1.8 µs per event. Behaviour risk: none.
  Test: GUI VIEW workspace scenarios (Esc leaves, hidden panels stay hidden), ViewCube toggle.
- **Verification (2026-12-14): CONFIRMED.** The 40 ms timer (`viewcube_ui.py:50`, `:949-957`) keeps
  running while held; `_tick` then only compares visibility (`:906-926`); `hold` calls `_tick`
  (`:946`); only `view_ui.py:562` holds. Two edges for the fix: `enable()` starts the timer
  unconditionally (`:949-958`) and must not while a hold is on; a release after `disable()` must
  not restart it (`_state["on"]` false). The filter reads three enums per event
  (`view_ui.py:914-923`), as said.

## Checked and not reported

- `vr_scene.py`: fields of kits, bands, labels and icons are already kept (`:199-205`, `:249`,
  `:289`, `:311-312`); `_refresh` per frame is a child count and every 5 frames one child and the
  edit state; the full search every `REFRESH_S = 3` s costs 0.3-1.8 ms (E3 `scene_find`), under
  0.6 ms a second. A big sketch in edit costs ~5 µs per constraint icon per frame (estimate:
  two kept reads, two writes, two restores); the restore cannot be dropped while the desktop
  draws the same nodes, so left as is (measure in E3 with a sketch).
- `vr_input.read` (E3 0.04-0.1 ms a frame), `vr_math`, `vr_app_core`, `vr_room_core`,
  `vr_scene_core`, `vr_pointer_core`, `vr_panels_core`, `vr_menus_core`, `vr_keypad_core`,
  `vr_skybox_core`, `vr_settings_core`: pure Python, a few µs a frame.
- `vr_controller._apply` acts only when the hand's state changes (rounded to 0.001, `vr_controller_core.py:182-185`);
  its lookups are in S16-02.
- `vr_windows.Popups`: `shown_windows()` every 0.1 s costs 0.14 ms (E3; 198-209 top-level
  widgets): 1.4 ms a second. `MirrorPanel.refresh` adapts its rate to 8x its grab time
  (`vr_panels.py:605`) and skips unchanged uploads (`:606-609`).
- `vr_view._follow_view` every 0.5 s, `_status` every 10 s, the freeze watch every 1 s.
- `vr_skybox`: built once per look; kinds built stay in the switch (a few hundred triangles and a
  512² + 256² RGB texture); off by default.
- `value_limits.py`: `Background` installs an app-wide filter only while a limit search runs
  (`:811-838`); `LimitCache` is bounded (48 entries, `:483-514`); `make_key` per drag step is cheap.
- `versions.py`, `versions_ui.py`: the recovery timer every 5 minutes skips unchanged designs
  (`versions_ui.py:1653-1663`); the Data Panel, the dialogs and git calls run per command.
- `viewcube.py` (pure maths), `viewcube_ui.py` paints only when the camera moved; `viewports_ui.py`,
  `workspace_switch.py`, `window_title.py`, `workbench.py`, `view_hooks.py`, `view_fit_ui.py`,
  `version_core.py`: once per command or start.

## Notes for other workstreams

- E3 (W7 VR frame): S16-01, S16-02, S16-03 and S16-07 use E3's raw data; count them once.
- W4 / W5 (Quest shell, VR only): if the main window is never shown on the Quest,
  `vr_windows.task_view()` (`vr_windows.py:296-321`) finds no visible task view and searches the
  main window's 1,258-1,462 widgets (2.2-2.6 ms, E3 `task_view_scan`) once a second while a
  command dialog is open; the ViewCube timer (S16-10) and `_tick`'s `setVisible(True)` run every
  40 ms on a cube nobody can see (quest_mode should call `viewcube_ui.disable()`).
- W4 / W5: a recovery copy (`versions_ui.Recovery`, every 5 minutes after a change) is written on
  the main thread: "2 s for a design of 120 steps and 1700 faces" (`versions_ui.py:1655-1657`); in
  VR that is a frozen headset picture. Needs a decision (not an identical-behaviour fix).
- W6 (NAS): `versions.list_folder` (`versions.py:1125-1155`) does `isdir` and `stat` per entry,
  two network round trips each on SMB; `os.scandir` gives the kind for free.
- W1: S16-05 relies on gl4es taking non-power-of-two textures with clamp and no mipmaps; the
  Linux pixel comparison can confirm it.

## Files read (38)

Read closely (every function; per-frame and per-event paths traced to their callers):
`vr_view.py`, `vr_input.py`, `vr_app_core.py`, `vr_math.py`, `vr_room.py`, `vr_room_core.py`,
`vr_scene.py`, `vr_scene_core.py`, `vr_pointer.py`, `vr_pointer_core.py`, `vr_menus.py`,
`vr_panels.py`, `vr_panels_core.py`, `vr_windows.py`, `vr_keypad.py`, `vr_look.py`,
`vr_controller.py`, `vr_controller_core.py`, `vr_skybox.py`, `vr_settings.py`, `viewcube_ui.py`,
`view_ui.py`, `view_fit.py`, `value_limits.py`.

Read for structure, then every loop, timer, observer and per-frame helper: `vr_menus_core.py`,
`vr_keypad_core.py`, `vr_skybox_core.py`, `vr_settings_core.py`, `viewcube.py`, `viewports_ui.py`,
`workspace_switch.py`, `window_title.py`, `workbench.py`, `view_hooks.py`, `view_fit_ui.py`,
`version_core.py`, `versions.py`, `versions_ui.py`.

Opened outside the chunk to establish costs or callers (not audited): `ribbon_ui.py`
(`big_entries`, `is_active`, `_command_running`), `ribbon_pins.py` (`load`), `theme.py`
(`palette`, `name`), `__init__.py` (`ui_icon`), `browser_ui.py` / `timeline_ui.py` (`widget`),
`handle_look_core.py` (`shown_count`), `Fission180Tests/unit/test_vr_pointer.py` (StillLaser),
`Fission180Tests/gui/vr_scene_steps.py` (s5), `src/Gui/View3DInventorViewer.cpp` (light rotation,
scene graph), Coin 4.0.9 (`SoGLImage.cpp`, `glue/gl.cpp`, `SoNode.cpp`) and gl4es
(`texture.c`, `hardext.c`) in `.fission180-cache/android/src/coin-gl4es/`, and
`docs/fission180/quest-native/efficiency/idle.md`, `sweep-03.md`, `sweep-14.md`.

## Verification (2026-12-14)

Adversarial check of every finding against the code at the cited lines, its callers, the raw
outputs in `.fission180-cache/quest-native/sweep/s16/` and E3's `out/full1` / `out/full2` (re-read
with `summarize.py`, not re-run), Coin's sources in `.fission180-cache/android/src/coin-gl4es/`
and FreeCAD's `src/Gui`. New measurement: `sweep/s16/verify_nodeid.py` + `.out` (the AppImage's
pivy, sandbox). No source file changed.

**In plain words for Luca:** all ten problems are real. Four fixes need changing before wave 2
makes them, or they would change what you see or break tests:

- S16-01 (the still laser): the saving is real when the laser counts as still, but the fix must
  also notice when a tool changes what may be selected (the "selection gate"), which does not
  touch the 3D scene. And nobody has measured yet how often a laser held in a real hand counts as
  still: the test headset holds perfectly still.
- S16-05 (padding): pad only the sides that are padded today, or a 256-wide picture (the X
  browser) gets a faded edge.
- S16-06 (closed panels): frees about 14 MB of normal memory, but **not** graphics memory: Coin
  only lets go of the old texture when the panel is drawn again. The number pad's hide runs
  every frame, so the picture must be dropped only when it actually closes.
- S16-03 / S16-09 (imports): moving pivy / Qt imports to the top of `vr_pointer.py` would break
  its unit tests, which run in plain Python without pivy or Qt; import once on first use instead.

| Id | Verdict | Fix as written safe? | Revised saving |
|-|-|-|-|
| S16-01 | confirmed (caveats) | no: selection gates, handle sizes | as claimed while still; real-hand share unknown |
| S16-02 | confirmed | yes (refresh skybox fields on rebuild) | ~0.5 ms/frame |
| S16-03 | confirmed | no: top-level import breaks `test_vr_pointer` | ~1.0-1.4 ms per moving frame |
| S16-04 | confirmed | yes, only with the full pixel test | >= 50 % per base paint; fan / menu unmeasured |
| S16-05 | confirmed | no: pad only non-power-of-two sides | ~15.75 -> ~5.97 MB; fan upload 12 -> 2 ms |
| S16-06 | confirmed (RAM) / refuted (GPU) | no: keypad per-frame hide, MirrorPanel | ~13.7 MB RAM, 0 GPU |
| S16-07 | confirmed | yes | 2 root notifications per swap (+ a desktop redraw on PC) |
| S16-08 | confirmed | yes | ~17 ms per Fit at 120 parts |
| S16-09 | confirmed (small) | no: same import problem | ~0.02-0.06 ms/frame |
| S16-10 | confirmed | yes (mind `enable()` / `disable()`) | 25 wake-ups/s in View; ~1.8 us/event |

**Coverage:** the report's "Files read" lists exactly the 38 files of chunk 16 in
`.fission180-cache/quest-native/sweep/chunks.json` (set comparison: none missing, none extra).

Minor: the report gives `Rotation.field` 0.12 a frame in `heavy_still`; `full1` says 0.11. The
"checked with pivy" note in S16-01 had no saved script; it is now in `verify_nodeid.py`.
