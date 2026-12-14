# VR per frame: what Fission's Python does every headset frame, and what it costs (W7, E3-vr-frame)

Wave 1 measurement and audit, 2026-12-14. No source file was changed: the findings say what to change;
wave 2 makes the changes with tests. Scratch scripts, logs and raw results:
`.fission180-cache/quest-native/E3-vr-frame/` (never committed).

## For Luca, in plain words

On the Quest a frame at 90 Hz is 11.1 ms for everything: Fission's Python and Coin drawing both
eyes. I measured, frame by frame, what Fission's Python does in VR (the VR app with the tests'
pretend headset, and again with the real VR module and Monado's simulated headset).

- **Doing nothing, Fission's Python takes about 0.75 to 1.1 ms a frame here.** On the Quest's slower
  cores (my guess, not measured: 2 to 4 times slower) that is 1.5 to 4.5 ms: already a third of the
  frame before anything is drawn.
- **The laser moving over the design is the big one.** Every frame the laser moves, Fission sends
  the 3D view a mouse move and the design is searched twice for what the laser hits (once by
  Fission, once by FreeCAD's highlight). On the test box that is 3.5 ms a frame here; on a design
  with 123,000 triangles it is **43.6 ms a frame here**, so on the Quest roughly 90 to 170 ms:
  6 to 11 pictures a second instead of 90. FreeCAD searches every triangle of a shape, one by one.
- **A memory leak in every frame.** Asking Coin for a property by its name from Python (the way
  much of VR's code does, about 11 to 113 times a frame) costs about 30 microseconds each time
  here, **and never gives back 44 bytes**. In VR that is 180 MB to 1.5 GB lost per hour of use,
  depending on what you do. On an 8 GB headset a long session would run out of memory. A quick
  test of the fix on the busiest places (look each property up once and keep it) halved the
  Python time per frame (1.11 to 0.61 ms; 4.23 to 2.07 ms with the laser moving) and cut the leak
  by 79 to 87 % in those states.
- **Menus and panels redraw their whole picture** when the laser moves over a different button:
  5 to 6 ms each here (10 to 24 ms on the Quest), up to 18 times a second. Each one is a dropped
  frame on the Quest. Panels that mirror Fission's own windows (the browser, a command's dialog)
  are re-photographed up to 15 times a second (2 to 4 ms each here), and in a test 23 of 25 of
  those photos of a dialog were identical to the one before.
- Smaller things: the desktop 3D view redraws 24 to 36 times a second while the laser is used in
  VR (a FreeCAD light follows the camera that Fission briefly swaps for each laser event); a
  laser held still on a big design still costs a 40 ms frame four times a second; some windows
  are searched for by polling; a watchdog makes a new thread every second.

All of these can be fixed without changing what you see or what the tests check; the details,
the measured numbers and the test for each fix follow. The order of the findings is the order
of the saving I expect on the Quest.

## 1. How it was measured

- **Where**: the sandbox (4 x86_64 cores shared with other agents' builds, Mesa llvmpipe, no GPU),
  FreeCAD 1.1.4 AppImage + Fission (branch `experimental-vr`) under xvfb, with
  `tools/fission180/gui_env.sh`'s settings, through the GUI test harness (`h.run(..., paced_by="state")`).
- **Two headsets**: (a) the tests' pretend headset `Fission180Tests/gui/fake_xr.py` (no drawing; 72
  frames a second of pretend time), for every Python measurement; (b) the real module
  `Fission180XR` built from `src/Mod/Fission180XR` (as `tools/fission180/xr_check.sh` stage 2 builds
  it) with Monado's simulated headset and null compositor, 256 x 256 pixels per eye, for the same
  Python plus the real `render()`.
- **What is counted per frame**: Python CPU time of the main thread (`time.thread_time()`, so other
  agents' builds do not inflate it) of one VR tick minus the module's `wait()`, split per part
  (`vr_input.read`, `Room.update`/`after`, each layer, `vr_scene` before/after a picture, the
  module's `render`); cProfile call counts; tracemalloc per frame (transient peak, net growth, the
  lines that grew); Coin notifications per frame (immediate `SoNodeSensor`s on the room root and on
  the design's root, with the path of the node that changed); paint events of the desktop 3D
  view; panel paints, widget grabs, texture uploads (count, pixels, bytes); pointer moves, ray
  picks, camera swaps, events sent. Nothing in Fission was edited: `e3probe.py` wraps the
  functions at run time.
- **States** (180 frames per probe pass, 4 passes: timing, cProfile, tracemalloc, Coin
  notifications): no hands; both controllers seen, laser pointing at nothing; laser held still on
  the design; laser sweeping over the design; a click every 24 frames; the Y palette, the ≡ menu,
  the X panel open with the laser sweeping over them; Extrude open (its dialog mirrored, the
  number pad, its arrow handle) with the laser on the design and on the dialog; and a heavier
  design (400 spheres in one shape + 60 boxes: 4,108 nodes, 123,132 triangles) with the laser away,
  still and sweeping. The first design is the VR tests' 400 x 200 x 100 mm box (317 nodes, 24
  triangles).
- **The Quest**: not measured. A Quest core is assumed 2 to 4 times slower than a core here for
  this Python and Coin work: **a guess**. Wall-clock numbers here are disturbed by other agents;
  CPU-time medians were stable between runs (e.g. hands seen: 1.053, 1.108 ms in two runs).
- **Reproduce**: `.fission180-cache/quest-native/E3-vr-frame/run_fake.sh LABEL` (env:
  `E3_FRAMES`, `E3_KINDS=time,prof,mem,coin`, `E3_PHASES=...`, `E3_PATCH=1` for the E3-02 prototype),
  `run_real.sh LABEL 200` (Monado), then `python3 summarize.py out/LABEL/e3-results*.json`.
  Results used here: `out/full1` (all states, all passes), `out/full2` (raw profiles, notification
  paths), `out/real1` (real module), `out/patched` / `out/unpatched` (E3-02 A/B, back to back).

## 2. What runs every VR frame

`vr_view._tick` (a 0 ms Qt timer, `src/Mod/Fission180/fission180/vr_view.py:541`) per frame:

1. `_watch_for_freeze` (`vr_view.py:527`): re-arms `crashlog.watch` once a second.
2. `Fission180XR.wait()` inside `_call` (`vr_view.py:187`): VR's GL context made current, the
   module blocks in `xrWaitFrame` and returns a frame dict (`module.cpp:148-176`: 2 hand dicts,
   12 keys each, poses as 7-tuples), context released.
3. `_frame` (`vr_view.py:472`): `vr_input.read` (new `Frame`, two `Hand`s, five dicts each);
   `_follow_view` (every 0.5 s: the design in front); the laser (`Laser.aim`, weighted direction);
   `Room.update` (`vr_room.py:605`: head light, look every 30 frames, floor grid, both controllers'
   poses and drawn input, finger tips, grip world move); the left-hand panel buttons; the layers
   in order: menus (`vr_menus.py:346`), panels (`vr_panels.py:1036`, with `vr_windows`), keypad
   (`vr_keypad.py:275`), pointer (`vr_pointer.py:661`); `Room.after` (`vr_room.py:647`: laser line
   and dot, scale label).
4. `render()` inside `vr_scene.drawing` (`vr_view.py:592`, `vr_scene.py:598`): per picture
   `_refresh` (a full search of the design every 3 s), handles resized for VR, then the module
   draws both eyes (`Session::renderEye` / `drawEyes`, `xr_view.cpp:1242-1390` as of 06:00 today,
   while W4 was editing it: one `SoGLRenderAction::apply` per eye, `:1302`), then everything is put
   back.

## 3. Cost per frame, measured

Python CPU per frame, main thread, this machine (pretend headset; `out/full1`, timing pass, 180
frames each). "Quest" multiplies by the guessed 2 to 4.

| State | median ms | p90 | max | biggest part (ms/frame) | Quest, guess |
|-|-|-|-|-|-|
| VR on, no hands seen | 0.753 | 1.200 | 4.05 | Room.update 0.404 | 1.5-3.0 |
| controllers seen, laser on nothing | 1.053 | 1.660 | 12.9 | Room.update 0.627 | 2.1-4.2 |
| laser held still on the box | 1.096 | 3.482 | 4.36 | pointer 0.372 (re-sends) | 2.2-4.4 |
| laser sweeping over the box | 3.482 | 3.921 | 4.45 | pointer 2.392 | 7-14 |
| a click every 24 frames | 1.213 | 4.788 | 10.1 | pointer 0.761 | 2.4-4.9 |
| Y palette, laser sweeping on it | 1.086 | 1.781 | 8.24 | panel paints 0.574 | 2.2-4.3 (paint frames 16-33) |
| ≡ menu, laser sweeping on it | 1.141 | 6.069 | 7.14 | panel paints 1.218 | 2.3-4.6 (paint frames 12-29) |
| X panel, laser sweeping on it | 1.323 | 3.578 | 14.5 | panels 0.686 (grabs 0.308) | 2.6-5.3 |
| Extrude open, laser on the design | 7.258 | 8.101 | 10.8 | pointer 5.674 | 15-29 |
| Extrude open, laser on its dialog | 1.711 | 5.629 | 8.46 | panels 1.229 (grabs 0.590) | 3.4-6.8 |
| heavy design, laser away | 1.087 | 3.321 | 4.66 | Room.update 0.559 | 2.2-4.3 |
| heavy design, laser still on it | 1.128 | **41.07** | 46.1 | pointer re-send every 0.25 s | spikes 82-164 |
| heavy design, laser sweeping | **43.60** | 45.93 | 69.2 | pointer 42.59 (pick 19.84) | 87-174 |

With the real module and Monado (256 x 256 per eye, `out/real1`, 150 frames each) the Python parts
match (pointer on the heavy design 43.05 ms/frame), and `render()` costs this machine's main thread
1.16 ms (no hands), 3.3 ms (the two drawn controllers in view), 4.35 ms (Extrude), 55 ms (heavy
design) per frame. Those render numbers are llvmpipe's (it shades vertices on the calling thread):
they say nothing reliable about the Quest's GPU, only that rendering, not Python, should get most
of the 11.1 ms. Monado ran at 16 to 20 frames a second on the box and 5 to 9 on the heavy design.

Other per-frame counts (`out/full1`, `out/full2`):

- Python function calls per frame: 799 (no hands), 1,252 (hands), 2,480 (laser sweeping), 4,468
  (Extrude).
- pivy look-ups of a field by name (`SoFieldContainer_getField`) per frame: 11.0, 18.6, 48.8, 63.0
  (same states).
- Coin notifications per frame: room root 2 (no hands: head light, the scene probe), 8 with hands
  even when nothing moves (two grip transforms x 2 fields, head light, laser line, laser dot,
  probe), 10 while sweeping, 19 on the heavy design; design root 0 when idle, **2 per pointer
  event** (FreeCAD's light rotation, finding E3-06), 11 per frame on the heavy design (preselection
  highlights).
- Desktop 3D view paint events per VR frame: 0.00 (no pointer events), 0.33 (laser sweeping), 0.50
  (Extrude open, even with the laser on its dialog).
- Pointer: 1 move, 1 Python ray pick, 1 event sent per moved frame; camera swaps per event 1.0
  (box), 2.48 (Extrude: the handles look again through `pointer.spot`).
- Panels while the laser sweeps over them: palette 7.2 paints/s (360 x 720 px picture, 512 x 1024
  texture), menu 18 paints/s (416 x 643, 512 x 1024), number pad 10.8 paints/s (284 x 472, 512 x
  512); grabs: X browser 9.6/s (256 x 243 px), Extrude's dialog 10/s (382 x 525 px, 2 of 25 grabs
  changed the picture).
- tracemalloc, transient Python heap per frame (median): 5.4 KB (no hands) to 19.1 KB (Extrude);
  2.1 MB in a frame that paints a 512 x 1024 panel (`constBits().tobytes()`).

## 4. Findings, ranked by expected saving on the Quest

### E3-01 The laser on the design searches the whole design twice every frame it moves

- **When / how much**: per frame while the laser moves over the design (most of the time it is on
  the design). Box: pointer layer 2.39 ms/frame (pick 0.20, event 2.20). Heavy design (123,132
  triangles): **42.54 ms/frame** = Fission's ray pick 19.84 + the mouse move event 22.34
  (`out/full1`, timing pass); real module: 43.05 ms. Quest guess: 85-170 ms a frame on such a
  design.
- **Evidence**: `vr_pointer.py:729` sends a move whenever the laser is not "still"; `Pointer.move`
  -> `_send` (`vr_pointer.py:537`) first runs `_pick` (`vr_pointer.py:519-535`: an
  `SoRayPickAction` over the view's whole scene graph), then `QApplication.sendEvent`, whose
  mouse move makes FreeCAD's `SoFCUnifiedSelection` pick again for preselection
  (`src/Gui/Selection/SoFCUnifiedSelection.cpp:879-886`, `getPickedList`; FreeCAD's own comment
  there: "this search may slow down extremely the system on really big data sets"). Fission's
  own event filters inside the event cost about 1 ms (`sketch_area_pick.eventFilter` 6 calls per
  event, `preview._filter`, `selection_ui._moved`, cProfile `out/full2/prof-heavy_sweep.pstats`).
  Both picks are brute force: `SoBrepFaceSet` (`src/Mod/Part/Gui/SoBrepFaceSet.cpp`) has no
  `rayPick`, only `generatePrimitives` (`:1115`), so Coin tests every triangle of any shape whose
  bounding box the ray crosses. Counted with `facecull.py` (FreeCAD's own tessellation of each
  face, rays along the sweep): per-face boxes would leave **0.2 %** of today's triangle tests on
  the 400-sphere shape and **49 %** on a 400 x 200 mm plate with 60 holes and filleted edges.
- **Fix (same results)**: (1) a FreeCAD core patch (`FISSION180:`, core-patches.md): `rayPick`
  overrides for `SoBrepFaceSet` / `SoBrepEdgeSet` / `SoBrepPointSet` that test each face's (part's)
  cached bounding box before its triangles, and for big faces a cached triangle tree (BVH) rebuilt
  when `coordIndex` / the coordinates change. A ray that misses a face's box cannot hit its
  triangles, so the picked points and details are identical; the desktop's preselection on every
  real mouse move gets the same saving. (2) In `vr_pointer`, do not pick twice: keep the pick
  Fission needs before the event (it sizes the pointer camera: `refit`), and let FreeCAD's
  preselection reuse it, or keep FreeCAD's and drop the Python one when it can answer (the Python
  pick exists because `getObjectInfo` misses the handles: `vr_pointer.py:520-523`), which needs a
  small hook in `SoFCUnifiedSelection` (core patch) to hand over the picked point list.
- **Saving**: (1) alone: the heavy design's ~40 ms of picking to about 0.1-1 ms (from the 0.2 %
  count), plates about half; (2) halves whatever remains.
- **Risk**: medium (core C++ in the selection path, desktop too). Bounding boxes must be in the
  same space Coin tests the ray in (object space, after the model matrix).
- **Test**: a golden test: for each of several designs (box, the 400 spheres, a plate with holes,
  a sketch, an assembly), a grid of 10,000 rays through `SoRayPickAction` and through a mouse
  move: picked points, detail face/edge/point indices and preselection must be identical with
  and without the patch; plus a counter of triangle tests (must drop) and the VR scenarios
  `vr_pointer`, `vr_app`, `vr_panels`, xr_check.sh 3b.

### E3-02 Looking a Coin field up by name from Python costs ~30 us and leaks 44 bytes, 11 to 113 times a frame

- **When / how much**: every frame. pivy name look-ups per frame: 11 (no hands), 18.6 (hands),
  48.8 (laser sweeping), 63 (Extrude) (cProfile, `out/full2`). Each costs 28-32 us here (cached
  field: 0.27-0.29 us; `facts` in `out/full1/e3-results.json`), so 0.33 / 0.56 / 1.46 / 1.9 ms per
  frame (Quest guess 0.7 to 7.6 ms). Each also **leaks one Python object of 33 + len(name)
  bytes**: in VR 558 B/frame (no hands), 879 (hands), 2,186 (sweeping), 4,848 (Extrude), 3,631
  (heavy sweeping) (tracemalloc: the lines that grew are `pivy/coin.py:3442`, `getField`, and
  `coin.py:12349`, another `SbName` argument): **181 MB to 1.57 GB per hour at 90 Hz**.
- **Evidence**: `pivy_leak.py`, `pivy_leak2.py` (FreeCAD's own pivy, 20,000 calls each):
  `t.getField("translation")` 32.0 us and 44.1 B/call (1.00 object/call), `t.translation`,
  `t.translation.setValue(...)`, `switch.whichChild.getValue()`, `setattr(switch, "whichChild", ...)`
  the same; a cached field's `setValue` / `getValue` 0 B; `getField("translationtranslation")` 55.0
  B/call (11 bytes more for 11 more letters), `SoType.fromName("SoTransform")` 44.0 B, `setName("abc")`
  36.0 B, `getField(SbName("translation"))` 0.1 B: every pivy call that turns a Python `str` into an
  `SbName` keeps a bytes object of the name (inference from the sizes; pivy's typemap source could
  not be read here: GitHub access to coin3d/pivy is refused in this session). The 30 us is not
  the name: a missing name answers in 1.5 us; it is returning the field (also `getChild` /
  `getNode`: 30.8 us, no leak). The busiest sites (`out/full2`, callers of `getField`):
  `vr_room._show` 10 per frame (`vr_room.py:183-186`), `_set_pose` 4 (`:189-192`), `Room.after` 2
  (`:654-655`), the head light 1 (`:615`), `vr_pointer._read_camera` 18 and `_write_values` 12 per
  event (`vr_pointer.py:69-94`, three reads and two writes per camera swap), `vr_scene.picking` 15
  per event (`vr_scene.py:771`), the drawn controllers' `glow` / `move` when the input changes
  (`vr_controller.py:108-121`). `vr_scene` already knows: "pivy's kit.field looks it up by name each
  time: most of this module's time per picture" (`vr_scene.py:199-205`).
- **Fix (same values, same order)**: look each field up once when the node is made and keep it
  (as `vr_scene._Kit` does); keep each switch's `whichChild` field (or the last value set) beside
  the switch; for the 3D view's camera, keep its fields keyed by the camera node's address
  (`int(node.this)`; looked up again when `getCameraNode()` answers another node). Upstream, the
  Android pivy (W2) gets its `SbName` typemap fixed so a `str` argument no longer leaks
  (Fission's desktop code calls pivy by name too).
- **Saving, measured** (prototype `e3patch.py` at four sites only: `_show`, `_set_pose`, the camera
  read and write; back-to-back A/B, `out/patched` vs `out/unpatched`): Python per frame **1.108 ->
  0.607 ms** (hands seen), **4.233 -> 2.073 ms** (laser sweeping), 7.913 -> 5.660 ms (Extrude);
  `Room.update` 0.592 -> 0.156 ms; leak 864 -> 180 B/frame (hands), 2,202 -> 296 (sweeping), 4,869
  -> 1,805 (Extrude, the remaining sites not done).
- **Risk**: low. A cached field must belong to a node that is still alive (keep it on the object
  that holds the node).
- **Test**: a unit test that wraps `SoFieldContainer.getField` / `__getattr__` and counts: zero
  look-ups by name in a steady VR frame (fake headset, hands seen, laser sweeping, Extrude); a
  tracemalloc test: 2,000 frames grow the Python heap by less than a few KB; the VR scenarios and
  xr_check.sh unchanged.

### E3-03 Menus, the palette and the number pad repaint their whole picture inside the frame

- **When / how much**: per event (the laser onto another button, a press, a key typed): 7.2
  palette paints/s, 18 menu paints/s, 10.8 number pad paints/s while the laser sweeps (at 72 Hz).
  Per paint, including the upload: palette **5.96 ms** (360 x 720 px; 7.00 ms with the real
  module), menu **4.81 ms** (416 x 643), number pad 2.30 ms (284 x 472); the upload part 0.6-1.3
  ms. Quest guess 10-24 ms: each paint is a dropped frame. A paint also allocates 2.1 MB of
  Python bytes in the frame (tracemalloc peak).
- **Evidence**: `vr_menus.py:70` `PAINT_EVERY_S = 0.04`, `PaletteUI._show` (`vr_menus.py:567`) and
  `MenuUI._paint_now` (`:1317`) call `Panel.paint` (`vr_panels.py:229`), which paints everything
  again with QPainter (the menu: 31 buttons, `_menu_button` 0.18 ms each, `prof-menu.pstats`);
  `Panel._upload` (`vr_panels.py:257-278`) then copies the picture five times (convert to RGBA8888,
  `mirrored`, `copy` to a power of two, `constBits().tobytes()`, into `SoSFImage`), and Coin sends
  the whole texture again at the next render. The new VR keyboard (`vr_keyboard.py`, W5, not
  measured) follows the same pattern.
- **Fix (same pixels)**: paint the panel's static picture once per content change and keep it;
  for a hover / press change, copy the kept picture and draw only the highlight (or keep the
  highlight as a second small textured quad over the panel). Cut the copies: flip with texture
  coordinates instead of `mirrored`, paint straight into the power-of-two image, hand Coin the
  bytes without the intermediate `tobytes` (or a `memoryview`). Optionally paint off the main
  thread (QPainter on a QImage is allowed in a worker thread) and swap the texture when ready
  (one frame later: must be checked against the tests).
- **Saving**: estimate: a hover change from ~5-6 ms to ~1-1.5 ms here (one 2 MB copy + one
  highlight + one upload), no change to what is shown.
- **Risk**: low-medium (pictures must stay pixel-identical: compare with the current painter).
- **Test**: a picture test: for every menu, palette, pad and keyboard state the tests already
  reach, the new and old pictures are byte-identical; a counter: one full repaint per content
  change, none per hover change; `vr_menus`, `vr_panels` scenarios.

### E3-04 Mirrored windows are re-photographed whole, up to 15 times a second, often for nothing

- **When / how much**: per event (any repaint inside the mirrored window, including the hover
  repaints that VR's own laser moves cause): X browser 9.6 grabs/s at 2.22 ms each (256 x 243 px),
  Extrude's dialog 10 grabs/s at **4.11 ms** each (382 x 525 px) of which **23 of 25 produced the
  same picture** (no upload followed). One grab per frame at most, inside the frame: Quest guess
  4-16 ms per grab frame.
- **Evidence**: `_PaintWatch` (`vr_panels.py:394`) marks the panel dirty on any Paint / Resize of
  any widget in it; `wants_grab` / `refresh` (`vr_panels.py:579-623`) then `widget.grab(rect)` the
  whole shown part, hash it (`zlib.adler32`) and upload only if it changed; `GRAB_EVERY = 1/15 s`
  (`:468`); `_grab_one` (`:1129`).
- **Fix (same pixels)**: record the paint events' rectangles (`QPaintEvent.rect()` mapped into the
  mirrored widget) and grab only their union into a kept full picture (Qt clips a repaint to its
  region, so the rest cannot have changed); upload only if the patched picture changed. Later, a
  sub-image upload (a small node in Fission180XR doing `glTexSubImage2D`) instead of a full
  texture.
- **Saving**: estimate: a caret or a hover highlight is a few thousand pixels instead of 200,000:
  most of the 2-4 ms per grab; identical repaints still cost a small grab, not a whole one.
- **Risk**: medium: widgets with graphics effects or translucent parents may paint outside their
  rect (fall back to a whole grab for those).
- **Test**: picture test (the mirrored panel's texture identical after each step of the
  `vr_panels` scenario); a counter of grabbed pixels per second.

### E3-05 A laser held still is sent again every 0.25 s: a 40 ms frame four times a second

- **When / how much**: idle with the laser resting on the design: 0.14 moves/frame (= every 0.25
  s); on the heavy design each one costs ~40 ms: p90 41.1 ms, max 46.1 ms with a 1.13 ms median
  (`heavy_still`). Visible as a stutter on the Quest.
- **Evidence**: `vr_pointer.py:52-58` (`REFRESH_S = 0.25`, "the design may change under it"),
  `Layer._still` (`vr_pointer.py:799-812`).
- **Fix (same results)**: send the refresh only when the design's scene changed since the last
  move (an `SoNodeSensor` on the view's scene root sets a flag; a recompute or a selection change
  does it) or the laser moved; nothing changed means the same pick and the same preselection.
  Whether a real Quest controller ever counts as "still" (0.3 mm, 0.05 degree) is **not
  measured**: count `pointer moves per second` with the laser held still on Luca's headset.
- **Saving**: the four 40 ms frames a second on big designs (with E3-01, four small ones).
- **Risk**: low-medium (a handler that relies on periodic moves, e.g. a hover timer).
- **Test**: scenario: laser held still for 300 frames over an unchanged design: zero moves sent;
  after a recompute under it: one move; `vr_pointer` scenario unchanged.

### E3-06 Each laser event makes the design's root and the desktop 3D view redraw

- **When / how much**: per pointer event: 2 notifications of the design root per event (set and
  restore), `Rotation.field <SoFCUnifiedSelection/TransformSeparator/Rotation>` 2.00/frame while
  sweeping, 3.20/frame in Extrude (`out/full2`, coin pass); desktop 3D view paints 0.33 per VR
  frame while sweeping (~24/s at 72 Hz). On the PC that is a full extra render of the design each
  time; on the Quest it invalidates the render caches of the design's root separator every frame
  the laser moves.
- **Evidence**: `vr_pointer.swapped_camera` (`vr_pointer.py:113-127`) holds the camera node's
  notifications ("so nothing redraws for it", `vr_pointer.py:15-16`), but FreeCAD connects a light
  to the camera: `lightRotation->rotation.connectFrom(&cam->orientation)`
  (`src/Gui/View3DInventorViewer.cpp:533-535`, in `threePointLightingSeparator` under the scene
  root, `:541-555`); a connected field still changes and notifies.
- **Fix (same picture)**: in `swapped_camera`, also hold notifications of that `SoRotation` (child
  0 of the scene root's first child, found once per view) while the camera is swapped; its value
  is back to the original when the camera is.
- **Saving**: the desktop render per laser event on the PC; one root cache invalidation per frame
  in VR.
- **Risk**: low.
- **Test**: coin-notification counter: zero design-root notifications and zero desktop paints
  per laser event over the box (`vr_pointer` scenario with a sensor).

### E3-07 vr_scene re-walks every handle's path on each laser event

- **When / how much**: per pointer event while handles are shown (Extrude): 32 `getNode` (30 us
  each) and 15 `getField("pickCulling")` (30 us + a 44 B leak each) per event: ~1.4 ms per moved
  frame here.
- **Evidence**: `vr_scene.picking` (`vr_scene.py:745-794`), the list at `:763`, `:771`; cProfile
  `out/full2/prof-extrude.pstats` (callers of `getNode` / `getField`).
- **Fix (same results)**: when `_find` makes a `_Kit`, keep the list of separator nodes on its path
  and their `pickCulling` fields; `_refresh` already finds the kits again when a path changes
  (`vr_scene.py:576-583`).
- **Saving**: ~1.4 ms per moved frame here in Extrude (Quest guess 3-6 ms), and its leak.
- **Risk**: low.
- **Test**: as E3-02 (no look-ups by name per event); `vr_scene_steps` (S1 arrow grabbed where drawn).

### E3-08 With handles on screen, every picture does per-handle work and the desktop redraws

- **When / how much**: per frame in Extrude: `vr_scene._before` + `_after` 0.28 ms/frame for 4 kits
  (an `SoGetMatrixAction` per kit per frame, `vr_scene.py:207-211`, `:630`; insert/remove a child
  and six field sets per kit); and **one `DepthBuffer[Fission180VrOnTop]` notification of the design
  root per frame** with the desktop 3D view painting 0.50 times per VR frame even when no laser
  event happens (`extrude_on_task`). The cause of that notification is not pinned down: a
  stand-alone copy of vr_scene's set-and-restore of the band fields with notifications held gave
  zero notifications (`ignored_test.py`).
- **Fix**: find the source with a trigger-path sensor (as `e3probe.py` does) and hold it; compute a
  kit's centre only when its path's transforms changed (a node sensor on the path).
- **Saving**: ~0.2 ms/frame here; the desktop's redraws on the PC; one root cache invalidation per
  frame.
- **Risk**: low-medium.
- **Test**: zero design-root notifications per frame with Extrude open and the laser off the
  design; `vr_scene_steps` pictures unchanged.

### E3-09 Polling that should be events

- **When / how much**: per second: `vr_windows.shown_windows` every 0.1 s walks 198-209 top-level
  widgets (0.12-0.15 ms each, ~1.4 ms/s); `task_view` while a command dialog is open and its panel
  is not found walks all 1,258-1,463 widgets of the main window once a second (1.8-2.5 ms, a
  spike); the palette re-reads the ribbon (`ribbon_pins.load` per group) and the menu its model
  every 0.5 s (menu 0.45 ms); `_follow_view` every 0.5 s (two scene-graph wrappers).
- **Evidence**: `vr_windows.py:30`, `:273-290`, `:296-321`; `vr_menus.py:69`, `:513-521` (palette), `:1311-1314` (menu); `vr_view.py:666-675`;
  measured in `facts` (`out/full1`).
- **Fix**: an application event filter for Show / Hide of top-level windows, `Gui.Control`'s
  dialog open / close, the ribbon's own change signal, `Gui.Selection`/document observers instead
  of timers; same results, only when something changed.
- **Saving**: ~2-4 ms per second here (Quest 4-16), and the once-a-second spike.
- **Risk**: low-medium (a missed signal = a window not shown in VR).
- **Test**: `vr_panels` scenario (pop-ups, dialogs, file dialogs appear in VR as now); a counter:
  zero scans per second when nothing opens.

### E3-10 The room sets Coin fields every frame even when nothing moved

- **When / how much**: per frame: 8 notifications of the room root with both hands still (two
  grip transforms x 2 fields, the head light, laser line, laser dot, the vr_scene probe), each
  invalidating the caches on the way to the room root.
- **Evidence**: coin pass `hands_away` (`out/full2`): `Transform.field 4.00, DirectionalLight 1.00,
  Coordinate3 1.00, Translation 1.00 + 1.00` per frame with no movement; `vr_room.py:615`, `:627`,
  `:654-655`, `vr_scene.py:625`. Coin notifies even for an equal value (`sensor_test.py`: the same
  value set twice gave two notifications).
- **Fix (same picture)**: compare with the last value set (kept in Python, with E3-02's cached
  fields) and skip equal ones.
- **Saving**: small per frame; on the Quest the head and hands always move a little, so mainly
  when the controllers are put down or not seen.
- **Risk**: low.
- **Test**: notification counter: zero room notifications per frame with a still pretend head and
  hands.

### E3-11 The drawn controllers keep three 1024 x 1024 textures each

- **When / how much**: from VR start, RAM: per controller the model texture plus two lit copies
  (`core.TOUCHED`, `core.PRESSED`), each 1024 x 1024 RGB = 3 MB in its `SoSFImage`: 18 MB of CPU
  memory for both, plus the GPU copies (more with mipmaps): computed from the code, not measured.
  The models are 4,470 triangles each in 6-7 parts.
- **Evidence**: `vr_controller.py:149-151`, `_fill` (`:208-219`), `vr_assets/controller_*.png`
  (1024 x 1024, 8-bit colour table), `controller_*.json` (`triangle_count` 4470).
- **Fix**: the lit textures only differ in their colour table: build each one the first time a
  button is touched / pressed (lazily), or crop them to the printed buttons' UV area.
- **Saving**: up to 12 MB CPU + GPU until a button is used (estimate).
- **Risk**: low (a first touch then fills a texture: ~a few ms once).
- **Test**: the controller pictures of `vr_app` S (lit buttons) identical; RSS after VR start lower.

### E3-12 The freeze watch makes a new thread every second

- **When / how much**: once a second: `faulthandler.dump_traceback_later` cancels and joins the
  old watchdog thread and starts a new one: 100 re-arms -> 100 `clone3` (strace, `fh_test.py`,
  FreeCAD's Python 3.11.14); 0.01-0.14 ms median, up to 2.3-6 ms on the main thread (`facts`).
- **Evidence**: `vr_view.py:527-538`, `vr_app_core.py:163-169` (`WATCH_EVERY_S = 1.0`),
  `crashlog.py:148-165`.
- **Fix**: one watchdog of Fission's own (a thread that waits on a heartbeat the frame updates)
  instead of re-arming faulthandler; it calls `faulthandler.dump_traceback` when a frame is late by
  `HANG_S`.
- **Saving**: one thread start and join a second, and the occasional ms on the main thread.
- **Risk**: low-medium (the dump must still work while the main thread holds the GIL: test it).
- **Test**: the `vr_app` B step's freeze-watch check, adapted; a stuck frame (a test hook sleeping
  `HANG_S`) still writes every thread's stack.

### E3-13 VR's GL context is switched on and off around every module call

- **When / how much**: per frame: 2 `makeCurrent` + 2 `doneCurrent` (more with buzzes): 0.05
  ms/frame here (GLX on llvmpipe). On Android/EGL a context switch flushes (not measured).
- **Evidence**: `vr_view._call` (`vr_view.py:187-198`); counts `gl_makeCurrent=2.00` per frame.
- **Fix**: on the Quest (no desktop view drawing in between) make VR's context current once for
  the session, or keep it current from `wait()` to `render()`.
- **Risk**: low on the Quest; on the PC the 3D view's own context must be current when it draws.
- **Test**: xr_check.sh 3a / 3b; the frame counter.

### E3-14 The module holds Python's lock while it waits for the headset

- **When / how much**: per frame: `xr_wait` and `xr_render` (`module.cpp:213-258`) never release
  the GIL (no `Py_BEGIN_ALLOW_THREADS` in `module.cpp` / `xr_view.cpp`), so any other Python thread
  (AI bridge, downloads, background saves) is stopped for most of every frame. Not a CPU cost of
  its own.
- **Fix**: release the GIL around `xrWaitFrame` / `xrWaitSwapchainImage` only (no Python is called
  there); `render()` keeps it (pivy `SoCallback`s in the scene call Python).
- **Risk**: low.
- **Test**: a Python thread counting while VR runs keeps counting at its normal rate; xr_check.sh.

Measured and **not** worth a finding: function-level imports in per-frame code (1.2-1.3 us each,
25-87 per frame: under 0.1 ms; most disappear with E3-02), `vr_look.key()` every frame (5 us),
`vr_input.read` (0.04-0.1 ms), the vr_scene full search every 3 s (0.13-2.1 ms, i.e. under 1 ms/s).

## 5. What must move out of the per-frame path

1. **Ray picks**: keep one per moved frame, make it cheap (E3-01); none when nothing changed (E3-05).
2. **Python access to Coin by name**: none per frame (E3-02, E3-07); look up once, keep.
3. **Panel pictures**: no full repaint or full grab inside a frame for a hover change (E3-03,
   E3-04); paint once, composite the highlight, grab only what changed.
4. **Polling** (E3-09, E3-12): events instead of timers.
5. **Side effects on the desktop's scene** (E3-06, E3-08): none per frame.

Target after these: Python under ~1 ms a frame here in every state measured (Quest guess 2-4 ms),
leaving the rest of the 11.1 ms to the two Coin renders.

## 6. Not measured / open

- The Quest itself: the 2-4x factor is a guess; render cost per eye on the Quest's GPU, render
  caching per eye, multiview: other W7 / W1 work.
- How often a real controller counts as "still" (E3-05) and how often its analogue trigger and
  stick values change by 0.001 at rest (the drawn controller then moves its parts:
  `vr_controller_core.State.key`).
- `vr_keyboard.py` and `quest_mode.py` (added by W5 during this audit, 05:52-05:55): not measured.
- Sketch editing in VR (dimension labels, constraint icons: `vr_scene._sketch_before`): not
  measured.
- pivy's typemap source (the leak's exact line): GitHub access to coin3d/pivy was refused here;
  the leak itself is measured.
