# Rendering and GPU: what Fission's 3D view and VR room cost the graphics side (W7, E4-render)

Wave 1 measurement and audit, 2026-12-14, branch `experimental-vr`. No source file was changed: the
findings say what to change; wave 2 makes the changes with tests. Scratch scripts, logs and raw results:
`.fission180-cache/quest-native/E4-render/` (never committed).

## For Luca, in plain words

I counted what Fission's VR view really asks the graphics chip to do, frame by frame: every OpenGL call,
every triangle, every pixel written, every picture (texture) uploaded. FreeCAD 1.1.4 and Fission ran here
with the real VR module and Monado's simulated headset, on a small design (the Pi 5 case, 2,558 triangles)
and a big one (FreeCAD's AssemblyExample, 78,608 triangles).

- **The big one: the design is re-sent to the graphics chip, point by point, every frame, for each eye.**
  Nothing is kept on the chip. For the 78,608-triangle assembly that is **472,808 points and 472,076
  normals per frame** (about 946,000 calls, 11 MB of data), at 72 frames a second. FreeCAD's two ways of
  keeping a design on the chip (its "render cache" and its "vertex buffers") are both switched off in VR.
  I switched each one on for a test: the same picture, and the drawing time here fell from **44 ms to
  26 ms** (cache) or **35 ms** (buffers) per frame. On the Quest this is the difference between a smooth
  view and a stuttering one for any real design.
- **Each eye's depth picture is probably written to memory and thrown away** (Quest only): the module
  tells the chip "you may skip writing it" one step too late. About 36 MB a frame of needless memory
  writes at the Quest's resolution (my estimate: it can only be measured on the headset). The fix is
  swapping the order of two lines.
- **Skyboxes paint the whole view once more** (1.0 to 1.9 extra layers). The Matrix sky paints a dome
  that its own falling-text wall then covers: leaving out the hidden part of the dome gives the identical
  picture and saves half a layer (measured).
- **Hologram bodies re-sort every see-through triangle twice a frame** (once per eye) and re-upload the
  order: 942 KB a frame on the big design, +6 ms here. A Quest-only "fast see-through" choice would avoid it.
- **Menus and panels**: each picture is stored at the next power-of-two size (about twice the memory and
  upload it needs, up to 3.2 times for the palette fan), and a hover change throws the texture away and
  makes a new 2 MB one.
- Smaller: a sketch's dimension labels make, upload and delete a texture per label per eye every frame
  (FreeCAD's code); the Neon glow draws every edge a second time; the 2.4 mm laser dot is an 870-triangle
  sphere; the Quest's "foveated rendering" (drawing the edge of the view at lower resolution) is not used.

What is fine: no frame reads pixels back from the chip, no frame waits for the chip, panels cover only a
few percent of the view, lines and textures use sizes the Quest can do. Everything below can be fixed
keeping the picture identical, except the two marked "Quest-only setting", where you would choose.

## 1. How it was measured

- **Where**: the sandbox (4 x86_64 cores shared with other agents' builds, Mesa 25.2 llvmpipe: no GPU),
  FreeCAD 1.1.4 AppImage + Fission (`experimental-vr`) under xvfb (`tools/fission180/gui_env.sh`), the
  GUI test harness (`h.run(..., paced_by="state")`), the real module `Fission180XR` compiled from today's
  `src/Mod/Fission180XR` (`E4-render/xrbuild/xr/Fission180XR.so`, the flags of `tools/fission180/xr_check.sh`)
  and Monado's simulated headset with its null compositor (as `xr_check.sh` stage 3b). Eyes 128 x 128
  (runs `full1`, `x1`) and 256 x 256 (runs `hires`, `x2`; Monado caps the size there).
- **What counts the GPU work**: `E4-render/glcount/libglcount.so`, an `LD_PRELOAD` library (FreeCAD only,
  not Xvfb) that wraps 69 OpenGL functions, direct and through `glXGetProcAddress`, and runs GL queries
  `GL_SAMPLES_PASSED` (pixels written that passed the depth test: the fragment work) and
  `GL_PRIMITIVES_GENERATED` (triangles, lines, points sent). The scenario (`E4-render/e4_scenario.py`)
  wraps the module's `render()` (both eyes) and records, per frame, the difference of every counter and
  the CPU time of `render()` (`time.thread_time`). So only VR's drawing is counted, not the desktop view.
  The counters are **counts**: they do not depend on the machine. The CPU times include llvmpipe's own
  vertex work (on the Quest the GPU does that), so they are indicative only; each state is 20-40 frames,
  given as median (min-max).
- **What it does not see**: the real OpenGL ES calls gl4es makes on the Quest. For that a second probe
  (`E4-render/gl4es_bench/bench.c`) runs Coin's drawing patterns through W1's Linux gl4es build
  (`libgl4es_f180.so`) on Mesa's GLES 3 and counts the real GLES draws and buffer uploads.
- **Scene census**: at the end of every state, a walk of the room's scene graph as drawn (switches
  followed): node types, separators and their render caching, transparency nodes, line widths;
  `SoGetPrimitiveCountAction` per part (sky, floor, world, controllers, laser, panels); each panel's
  picture size. Texture uploads were logged with their sizes (`E4_TEXLOG=1`).
- **States**: hands hidden / shown, each skybox, laser on the design, ≡ menu, Y palette, X panel, a hover
  sweep over the menu, Neon Lights, Hologram (with both sorting modes), a sketch in edit with two
  dimensions, the big design, and the experiments (Coin caching forced on, FreeCAD's VBO path on, the
  Matrix dome cut, Coin's sub-image texture updates).
- **Reproduce**: `E4-render/run_real.sh LABEL [EYE_PERCENT]` with `E4_PHASES=...`, `E4_FRAMES`, `E4_BIG`,
  `E4_TEXLOG`; results in `E4-render/out/<label>/e4-results.json` and `freecad.log`. Runs used here:
  `full1` (all states), `x1` (cache and VBO experiments, texture log), `hires` (fill at 256 x 256),
  `x2` (Matrix dome cut, `COIN_TEX2_USE_GLTEXSUBIMAGE=1`). gl4es probe: `gl4es_bench/bench PATTERN FRAMES`.
- Monado's client calls `glFinish` once per frame inside `render()` (counted: 1 per frame; `xr_view.cpp`
  has none on the PC path): that is Monado's, not Fission's, and is not on the Quest.

## 2. One VR frame, both eyes (counts per frame)

Small design (pi5_case, 2,558 triangles, 1,220 lines, 200 points); eyes 128 x 128 (run `full1`; `hires`
gave the same counts at 256 x 256).

| State | glBegin | immediate vertices | glDrawElements / Arrays | triangles+lines+points sent | pixels written (128², 2 eyes = 32,768) | render CPU ms |
|-|-|-|-|-|-|-|
| design only, no hands | 30 | 15,360 | 6 / 4 | 7,944 | 1,383 | 2.97 (2.32-5.12) |
| + controllers, laser (Dark) | 62 | 16,320 | 32 / 4 | 26,248 | 2,657 | 4.83 (4.48-5.38) |
| sky gradient | 62 | 16,320 | 34 / 4 | 27,016 | 35,397 | 5.02 |
| sky vaporwave | **1,814** | 19,824 | 36 / 4 | 28,810 | 60,070 | 5.73 |
| sky matrix | 62 | 16,320 | 40 / 4 | 27,080 | 65,890 | 5.13 |
| sky city | 62 | 16,320 | 38 / 4 | 27,248 | 41,738 | 5.20 |
| ≡ menu open | 64 | 16,328 | 32 / 4 | 26,250 | 5,356 | 4.87 |
| menu, laser sweeping over it | 64 | 16,328 | 32 / 4 | 26,250 | 3,730 | 5.08; **0.6 textures made + 1.19 MB uploaded per frame** |
| Neon Lights (glow on) | 126 | 18,116 | 36 / 4 | 30,396 | 9,198 | 5.05 |
| Neon + Hologram | 122 | 2,852 | 40 / 4 | 30,396 | 9,885 | 5.82; 2.1 buffer uploads, 16 KB per frame |
| sketch in edit, 2 dimensions | **592** | 2,184 | 30 / 0 | 18,958 | 15,344 | 4.17; **4 textures made, uploaded and deleted per frame** |

Big design (AssemblyExample, 78,608 triangles, 35,708 lines, 904 points), same counters:

| State | glBegin | immediate vertices | glDrawElements / Arrays | glCallList | sent | render CPU ms |
|-|-|-|-|-|-|-|
| Dark, hands shown | 142-146 | **472,808** (+472,076 normals) | 80 / 24 | 0 | 248,734 | 44.4 (41.4-49.3) |
| Neon Lights (glow) | 210 | 474,612 | 132 / 24 | 0 | 321,858 | 51.4 (49.3-58.1) |
| Hologram (as shipped: triangles sorted) | 158 | 3,492 | 184 / 24; **52 buffer uploads, 942 KB per frame** | 0 | 321,858 | 60.9 (58.3-82.2) |
| Hologram, objects sorted (experiment) | 212 | 474,620 | 130 / 24 | 0 | 321,856 | 55.0 (49.8-69.4) |
| **Coin caching forced on (experiment)** | 60 | **1,448** | 28 / 0 | **176** | 248,730 | **26.3 (24.9-29.0)** |
| **FreeCAD's VBO path on (experiment)** | 90 | **1,688** | 132 / 24 (from buffers) | 0 | 248,730 | **35.2 (32.8-38.5)** |

`glNewList` (a display list being built) is 0 in every frame of every state, `glCallList` 0 except in the
forced-caching experiment. `glReadPixels` 0, `glTexSubImage2D` 0 in every state.

## 3. The scene graph (census)

| | Nodes drawn | Separators (render caching OFF / ON / AUTO) | Triangles per eye | Lines per eye |
|-|-|-|-|-|
| Room, small design, hands shown | 447 | 105 (12 / 0 / 93) | 12,370 | 1,221 |
| of which the design (the 3D view's scene) | 313 | 78 (12 / 0 / 66) | 2,558 | 1,220 |
| of which each drawn controller | | | 4,470 | 0 (Neon: lines on) |
| the laser's 2.4 mm dot (`SoSphere`) | | | 870 | 1 |
| the skyboxes (built) | | | gradient 384, vaporwave 426 (+876 lines), matrix 448, city 616 | |
| Room, big design | 1,063 | 264 (133 / 0 / 131) | 88,420 | 35,709 |
| Room, big design, Neon | 1,309 | 292 (159 / 0 / 133) | 88,420 | 72,271 |

Every separator is AUTO or OFF. FreeCAD sets `COIN_AUTO_CACHING=0` (`src/Gui/View3DInventorViewer.cpp:1498`),
and Coin then never caches an AUTO separator (`coin/src/caches/SoGLCacheList.cpp:463`: `if (... (autocache
&& COIN_AUTO_CACHING == 0)) return;`). Changing FreeCAD's preference RenderCache to 1 or 2 during the run
changed nothing (states `cache_distributed`, `cache_centralized`: same counts, still 0 ON). Why FreeCAD
1.1.4's own view-provider roots stay AUTO (the code at `View3DInventorViewer.cpp:1515-1527` should make
them ON) is not found yet. The desktop 3D view draws the same way: one desktop redraw sent 7,656
`glVertex3fv` and 7,638 `glNormal3fv`, 0 `glCallList` (state `desktop_pi5`).

Transparency: the room is drawn with `SORTED_OBJECT_BLEND` (`xr_view.cpp:952`), the design with
`SORTED_OBJECT_SORTED_TRIANGLE_BLEND` (`vr_scene.py:424-427`, FreeCAD's own choice). Line widths in VR:
2.0 (edges, ruler, laser, vaporwave grid), 1.6 (controller lines), 10.0 (Neon glow), 1.0 (floor grid);
gl4es draws them natively when the driver's width range exceeds 1 (`gl4es/src/gl/line.c:178-196`).
Depth: 6-8 `SoDepthBuffer` nodes (UI drawn in front, `vr_room_core.py:30`); the skybox without depth.
No anti-aliasing (`xr_view.cpp:622`, `sampleCount = 1`; W8 covers it).

## 4. Textures

Uploads seen (`E4_TEXLOG`, run `x1`/`x2`):

| Texture | Size uploaded | Bytes | Notes |
|-|-|-|-|
| each drawn controller | 1024 x 1024 RGB | 3,145,728 | mipmapped (no `SoComplexity`: Coin's quality 0.5 = mipmaps, `SoGLImage.cpp:237`, `1979`); 2 at start, a third when a button first lights (its lit copies are built on the CPU at start: E3-11) |
| ≡ menu | 512 x 1024 RGBA | 2,097,152 | picture 416 x 643 (51 % of the texture) |
| Y palette | 512 x 1024 RGBA | 2,097,152 | picture 360 x 720 (49 %) |
| palette fan | 1024 x 2048 RGBA | 8,388,608 | picture 560 x 1120 (31 %) |
| X timeline / browser | 2048 x 64 / 256 x 512 RGBA | 524,288 each | pictures 1120 x 43 (37 %) / 256 x 503 (98 %) |
| matrix sky / city windows | 512 x 512 / 256 x 256 RGB | 786,432 / 196,608 | mipmapped |
| scale label, ruler text | 170 x 64, 108 x 64 RGBA | 43,520, 27,648 | not padded (`vr_room.py:102-117`) |
| desktop 3D view (Qt's framebuffer textures) | 1538 x 770 ... 1800 x 1000 RGBA | 4.7-7.2 MB each | the desktop window, outside VR: on the Quest it must not exist (W8 rule 2) |

Panels are padded to powers of two by Fission itself (`vr_panels.py:108-109`, `_pot`; `:268-272`).
GLES 3 needs no padding, gl4es advertises `GL_ARB_texture_non_power_of_two` (W8 `gl-audit.md` section 1),
and Coin uploads a non-power-of-two picture as it is when the driver supports it
(`SoGLImage.cpp:1631-1637`); VR's text quads are uploaded unpadded today and draw correctly.

## 5. Findings, ranked by expected saving on the Quest

### E4-01 The design is re-sent vertex by vertex every frame, for each eye (no render cache, no buffers)

- **When**: every frame, both eyes, for every design; the cost grows with the design.
- **How much (measured)**: 78,608-triangle assembly: 472,808 `glVertex3fv` + 472,076 `glNormal3fv` per
  frame (11.3 MB of positions and normals, about 816 MB/s at 72 Hz, before gl4es' and the driver's
  copies), plus 198,052 vertices of edges and points re-sent from client arrays. Small design: 16,320.
  Forcing Coin's render caches on (experiment `big_force_cache`): **1,448** immediate vertices, 176
  `glCallList`, 0 `glNewList` in steady state (the caches hold across both eyes and all frames), render
  CPU **44.4 → 26.3 ms** median. FreeCAD's VBO path for faces (experiment `big_vbo`): **1,688**
  immediate vertices, no per-frame uploads, **44.4 → 35.2 ms**. Small design: 16,320 → 1,008, render CPU
  4.6 → 3.7 ms. Through gl4es (probe, x86): immediate mode costs 7.6-10.8 ns more per vertex than a
  buffer (`tris_immediate` 0.298/0.418 ms vs `tris_vbo` 0.240/0.335 ms min/mean for 7,674 vertices),
  so the assembly's 472,808 vertices cost about 3.6-5.1 ms in gl4es alone here; estimated 2-4 times more
  on the Quest's cores (guess, not measured), on top of Coin's and FreeCAD's own per-vertex loops.
- **Evidence**: section 2 tables; `src/Mod/Part/Gui/SoBrepFaceSet.cpp:770-785` (VBO only when
  `Gui::SoGLVBOActivatedElement` says so), set only by the desktop viewer
  (`src/Gui/View3DInventorViewer.cpp:2602`, `vboEnabled` from `UseVBO`, `View3DSettings.cpp:428`), never
  by VR's render action (`xr_view.cpp:950-952`); caching: section 3.
- **Fix (same picture)**: in VR's render action, switch FreeCAD's VBO path on for the design: an
  `SoCallback` first in the world (`vr_scene._world_nodes`) that sets `Gui::SoGLVBOActivatedElement` to 1
  (done in the experiment through the exported `_ZN3Gui23SoGLVBOActivatedElement3setEP7SoStatei`; in
  wave 2 better from `Fission180XR`'s C++, which can call it directly), with `UseVBO` on for the Quest.
  Then make Coin's caches work in VR for the rest (edges, points, Fission's nodes): find why the
  view-provider roots stay AUTO (section 3) and render the world with them ON (a `FISSION180:` core patch
  or VR setting `renderCaching` while it draws). Also stop `neon_view` forcing its glow separators OFF
  (`neon_view.py:256`) once caching works.
- **Saving**: the per-vertex submission of the whole design, twice a frame: measured 41 % (caches) /
  21 % (VBO) of VR's render CPU here on the big design; on the Quest, an estimated 10-20 ms per frame on a
  design of this size (the frame is 13.9 ms at 72 Hz).
- **Risk**: medium. FreeCAD's VBO path has its own highlight and selection drawing (check preselection and
  selection in VR); FreeCAD turned Coin's auto-caching off because of a Coin bug with on-top drawing of
  sorted see-through objects (`View3DInventorViewer.cpp:1490-1497`): test VR's on-top layer
  (`vr_scene` item 1) with Hologram. RAM: buffers cost 40 bytes per triangle corner (`SoBrepFaceSet.cpp:1738`,
  about 9.4 MB for this design) and gl4es keeps a CPU copy unless patched (W8 risk 3); display lists
  through gl4es cost more (W8: about 4.5 times a plain buffer). Prefer the VBO path, plus W8's gl4es patch.
- **Test**: a VR GL-count test (this `libglcount.so` in `xr_check.sh`): immediate vertices per frame under
  2 % of 3 x triangles on the AssemblyExample, `glNewList` 0 after the first frames; the eye pictures of
  `vr_app`/`vr_scene_steps` (xr_check 3b) identical with the change; preselection and selection still
  drawn (`vr_pointer` scenarios).
- **Verification (2026-12-14): CONFIRMED, with corrections to the fix.** Counts re-read from the raw
  results (`E4-render/out/x1/e4-results.json`: `big_hands` 472,364 `glVertex3fv` + 472,076 `glNormal3fv`,
  `big_force_cache` 1,448 immediate / 176 `glCallList`, `big_vbo` 1,688); the code is as stated
  (`SoBrepFaceSet.cpp:770-774`, `View3DInventorViewer.cpp:2602`; VR's render action is now at
  `xr_view.cpp:966-973`).
  - *Why the roots stay AUTO (the report's open question), found and measured* (desktop FreeCAD 1.1.4,
    `E4-render-verify/cache_root.py`): `RenderCache` defaults to 0 (`ViewParams.h:53`), so every view
    provider's root is made AUTO when it is built (`ViewProvider.cpp:113`, `125`, `1109-1113`); with
    `COIN_AUTO_CACHING=0` AUTO never caches. The viewer does set `SoFCSeparator::CacheMode` to ON
    (`View3DInventorViewer.cpp:1519-1528`), but a view provider's root is an `SoFCSelectionRoot`, which draws
    through `SoSeparator::GLRenderBelowPath` directly (`SoFCUnifiedSelection.cpp:1475`, `1594-1597`) and so
    skips the only code that copies that mode (`1182-1189`). Changing the preference later reaches the
    viewer only (`View3DSettings.cpp:432-437`). Measured: a box's root AUTO before and after drawing and
    after `RenderCache=1`, 0 `glNewList` / `glCallList`; a cylinder made after `RenderCache=1`: root ON,
    1 `glNewList` on the first redraw, then 1 `glCallList` per redraw and its vertices no longer sent. So
    the cache half needs **no core patch**: on the Quest, `View/RenderCache = 1` before any design opens
    (or each root set ON when VR starts). Not the world separator: one cache for the whole design would be
    thrown away at every change. (This also means FreeCAD 1.1.4 on the PC never caches by default:
    `gl-audit.md` risk 3's "FreeCAD caching on by default" is not what happens.)
  - *Limits of the cache half*: (1) any see-through shape inside a body invalidates that body's cache
    every frame (Coin `SoGLRenderAction.cpp:1293-1303`, `SORTED_OBJECT_*`), so it is never built: Neon's
    glow (always translucent, `neon_view_core.py:38`), Hologram, appearance patterns (`appearance_draw.py`,
    an alpha overlay in "FlatRoot"), component see-through, animation fade. Measured (desktop,
    `glow_cache.py`): a translucent glow pass on box A, A never re-cached over 6 redraws (0 `glNewList`,
    only box B's `glCallList`, A's vertices re-sent each time); the same pass opaque, re-cached after one
    frame. (2) Every hover or selection change `touch()`es the shape (`SoBrepFaceSet.cpp:198-325`,
    `SoBrepEdgeSet.cpp:566-669`), so the body's display list is compiled again (Coin rebuilds after one
    clean frame, `SoGLCacheList.cpp:480`); through gl4es that is a list compile plus a buffer upload per
    hover change. The test must sweep the laser over a big single-body part and grab/zoom the design.
  - *VBO half: same picture, measured on desktop* (`vbo_picture.py`, `vbo_transparent.py`: the live
    frame read back): 0 of 335,200 pixels differ between immediate mode and FreeCAD's VBO path, with
    per-face colours, a shiny sphere, a recolour through `ShapeAppearance` (the VBO is refreshed by
    `SoUpdateVBOAction`, `ViewProviderExt.cpp:692`, `1488`), and a see-through box drawn object-sorted
    (0 pixels). The GL counts show the path was used (16,440 → 72 `glVertex3fv` per redraw, 6
    `glBufferDataARB` once). Not yet checked in VR or through gl4es. The VBO bakes the colours at upload
    (`SoBrepFaceSet.cpp:1747-1749`, `1857-1871`) and is refreshed only by FreeCAD's own colour changes:
    a future Fission node that recolours opaque faces would show stale colours (none today: Fission's
    overrides change transparency, draw style or edges only).
  - *Both halves together*: a body root cached ON compiles the face set's buffer draw into its display
    list (gl4es compiles lists through its CPU path, `gl-audit.md` VBO row), so the data is held twice.
    Choose per body and measure RAM; the VBO half is the robust one (unaffected by see-through or hover).
  - *Neon part of the fix*: removing `renderCaching = OFF` at `neon_view.py:256` changes nothing: Coin
    builds a cache only in the outermost separator with no cache open (`SoSeparator.cpp:691`), so an OFF
    child is recorded in its body's cache anyway; the glow blocks caching for the reason in (1).
  - *Detail*: "198,052 vertices of edges and points re-sent from client arrays" is probably wrong:
    `big_hands` has 412 `glBindBuffer` and 0 `glBufferData` per frame for its 104 array draws, so Coin
    draws edges and points from its own buffer objects, uploaded once.
  - The report's "same picture" for its two experiments was not checked by the report itself
    (`e4_scenario.py` compares no pictures); checked now for the VBO path on desktop only. The ms
    figures are llvmpipe (vertex work on the CPU): indicative only; the counts are sound.
- **Done (2026-12-29, cache half)**: `fission180/draw_cache.py` sets the root of each solid body ON, on the
  Quest and on phones too (on the PC since 2026-12-23), up to 400,000 triangles in all. Measured through the
  Quest's gl4es built for Linux, both eyes, for each 100,000 triangles: 8-9 ms of processor time point by
  point, 0.3 ms kept, the pictures equal in every value, 21 MB more memory besides the driver's. A face lit or
  picked in the biggest body: its list made anew costs less than was saved (4 of 27 ms, desktop OpenGL).
  Checks: `android/gl4es_lists_check.py` step 6, scenario `draw_cache_pictures` step J.

### E4-02 The Quest throws away each eye's depth too late: depth and stencil likely written to memory every frame

- **When**: every frame, each eye (Android path only).
- **How much (estimate)**: per eye, `glFlush()` (`xr_view.cpp:1308`) goes through gl4es to the real
  `glFlush` (`gl4es/src/gl/gl4es.c:1075-1083`: `gles_glFlush()`), which submits the eye's render pass; the
  `glInvalidateFramebuffer` of depth and stencil comes after it (`xr_view.cpp:1332`,
  `xr_android.cpp:172-178`). On a tile GPU the pass is resolved at the flush, depth and stencil included,
  unless invalidated before. A `GL_DEPTH24_STENCIL8` buffer (`xr_view.cpp:646`) at the Quest 3's
  commonly reported 2064 x 2208 per eye (the module logs the real size at start) is 18.2 MB per eye,
  36.5 MB per frame, about 2.6 GB/s at 72 Hz before the GPU's own compression. Not measurable here.
- **Fix (same picture)**: invalidate before anything submits the pass: send gl4es' pending batch without
  a real `glFlush` (a small gl4es entry point doing `realize_textures`, `FLUSH_BEGINEND`, `bitmap_flush`,
  added to W1's gl4es patch), then `invalidateDepthStencil()`, then no `glFlush` at all (releasing the
  swapchain image hands the work to the runtime).
- **Saving**: the depth/stencil store, both eyes, every frame (memory bandwidth, battery, heat).
- **Risk**: low (the snapshot `glReadPixels` reads colour only).
- **Test**: on Linux, a check that the real GLES call order per eye is draws, invalidate, release (the
  spike's `check.sh`); on the headset, Meta's GPU profiler before and after (stores to system memory per
  frame).
- **Verification (2026-12-14): CONFIRMED, and already fixed in the working tree after this report was
  written** (`xr_view.cpp` changed 07:46, this report 06:31). The eye now ends `Android::sendHeldDrawing()`
  → `gles.invalidateDepthStencil()` → (tests only) read-back → `glFlush()` (`xr_view.cpp:1326-1362`);
  `sendHeldDrawing` calls gl4es' `gl4es_pre_swap`, which draws the pending glBegin/glEnd list and the
  glBitmap batch with no real flush (`xr_android.cpp:172-182`; gl4es `src/gl/gl4es.c:1269-1282`, built with
  `NOX11` + `NOEGL`). The report's line numbers (1308, 1332) are stale. `gl4es_glFlush` does call the real
  `glFlush` (`gl4es.c:1075-1083`), so the original order did end the pass before the invalidation. The
  size arithmetic is right (2064 x 2208 x 4 B = 18.2 MB per eye). `gl4es_pre_swap` skips
  `realize_textures(0)` (which `glFlush` does): harmless for the invalidation. Left to do: the headset
  profiler check.

### E4-03 Skyboxes add one to two full layers of pixels; the Matrix dome is mostly hidden behind its own strips

- **When**: every frame while a skybox is chosen (default off, `vr_settings_core.py:52`).
- **How much (measured, 256 x 256 per eye, extra pixels written / pixels of both eyes)**: gradient 0.99
  layers, city 1.16, vaporwave 1.37 (its 2-pixel grid lines weigh less at the Quest's resolution), matrix
  **1.93**. The skybox is drawn first without the depth test (`vr_skybox.py:291-295`), the Matrix strips
  (a closed 32-sided wall at 30 m, -25 to +25 m: elevations within about ±39.8°, `vr_skybox_core.py:273-290`)
  over a full dome at 100 m (`vr_skybox.py:237-260`). Experiment `sky_matrix_cut`: the dome's rings
  between -15° and 32° (all behind the strips, seen from the head the sky follows) left out: 384 → 128
  dome triangles, pixels written **261,784 → 194,749 per frame (-0.51 layer)**. One layer at
  2064 x 2208 x 2 is 9.1 million fragments a frame, 656 million a second at 72 Hz.
- **Fix (same picture)**: build the Matrix dome without the rings the strips cover (in
  `vr_skybox_core`, pure and unit-testable: drop the triangles whose three corners lie between the
  latitudes the strips hide). Later, for all skyboxes: draw them after the opaque world with the depth
  test at the far plane, so pixels already covered by the design are skipped (a few percent: the design
  covered 6.4 % of the view here).
- **Saving**: 0.51 layer per eye (Matrix); the cut is exact because the strips overwrite the dome with
  no depth test.
- **Risk**: low (the cut must follow the strips if their size changes: test it).
- **Test**: unit test in `test_vr_skybox_core`: every dropped triangle is inside the strips' elevation
  band; the `vr_app` S step's sky picture (frozen time and head) identical with and without the cut.
- **Verification (2026-12-14): CONFIRMED (the cut); the "later" part untested.** The cut is exact:
  `E4-render-verify/dome_cut.py` drops 256 of the 384 dome triangles (all three corners between -15°
  and 32°), and every corner, edge middle and centre of each dropped triangle is hidden by the strip wall
  for an eye at the sky's centre, ±32 mm sideways, ±30 cm up/down, 0.5 m and 1 m off (0 uncovered in each
  case). The strips are opaque (RGB texture, `vr_skybox.py:42-60`) and drawn after the dome with depth
  test off (`vr_skybox.py:237-260`, `291-295`). Only while the Matrix sky is chosen (default off,
  `vr_settings_core.py:52`); the fragments are plain vertex colours and, on a tile GPU, overdraw stays in
  tile memory: a real but modest saving. "Draw skies after the opaque world at the far plane" interacts
  with see-through shapes and the UI's depth tricks: a separate change, not covered by this verdict.

### E4-04 No foveated rendering on the Quest (Quest-only setting)

- **When**: every frame (fragment work in the outer part of each eye).
- **How much**: not measurable here (an estimate: the periphery is drawn at a fraction of the
  resolution; Meta's runtime does it in the driver for GLES). The module enables no foveation extension
  (`xr_view.cpp:334-365`; `XR_FB_foveation`, `XR_FB_foveation_configuration`, `XR_FB_swapchain_update_state`
  in `src/3rdParty/OpenXR-SDK/include/openxr/openxr.h:4195`, `4245`, `3077`).
- **Fix**: a Quest-only setting "Foveation: off / low / medium / high (dynamic)", default to be chosen by
  Luca after a look in the headset (it changes the picture at the edge of the view).
- **Risk**: low (Meta's own mechanism); text on panels at the edge gets softer.
- **Test**: the headset's GPU time per frame at each level; the setting round trip in `vr_settings`.
- **Verification (2026-12-14): CONFIRMED that foveation is not used; saving UNCERTAIN.** The Android
  path enables only GLES, Android instance, passthrough and the Touch Pro/Plus extensions
  (`xr_view.cpp:336-372`); `grep -rn foveat` over `src/Mod/Fission180XR`, `fission180/` and
  `tools/fission180/quest_spike` finds nothing. The extension names are at the cited `openxr.h` lines.
  How much it saves is unknown: VR's frame is CPU-bound (E4-01) and its fragments are cheap fixed-function
  ones, so the GPU saving is probably small; some battery. It changes the picture at the edge of the view,
  so only as an off-by-default Quest setting (Luca decides).

### E4-05 Hologram re-sorts every see-through triangle for each eye, every frame (Quest-only setting)

- **When**: every frame while Hologram bodies are on (`neon_view.hologram()`; also View's glass outside
  Neon Lights, `view_ui.py:639-660`).
- **How much (measured)**: big design: 52 index-buffer uploads per frame, **942,240 bytes per frame**
  (68 MB/s at 72 Hz), render CPU 60.9 ms vs 55.0 ms with objects sorted instead (same design); small
  design: 2.1 uploads, 16 KB per frame. The sort itself is Coin's CPU shell sort, re-run whenever the
  view plane changes (W8: `SoPrimitiveVertexCache.cpp:843-896`): in VR, twice a frame (two eyes).
- **Evidence**: `vr_scene.py:424-427` (`SORTED_OBJECT_SORTED_TRIANGLE_BLEND`, FreeCAD's choice for sketches'
  lines over their areas); states `big_holo`, `big_holo_objsort`, `big_holo_trisort`.
- **Fix**: keep triangle sorting for what needs it (sketch areas, picked profiles) and, as a Quest-only
  setting "See-through quality: exact / fast", sort Hologram bodies object by object (a
  `SoTransparencyType` node in each Hologram body's `FlatRoot`, set by `neon_view`). Not identical: the
  inside faces of one body may overlap in another order.
- **Saving**: about 1 MB/frame of uploads and two sorts of every see-through triangle per frame.
- **Risk**: medium (look); Luca decides.
- **Test**: GL counts (no index uploads per frame with "fast"); Hologram pictures compared by eye.
- **Verification (2026-12-14): UNCERTAIN (the cost is confirmed; the fix's net saving and its look are
  not).** Confirmed: `full1` `big_holo` 52 `glBufferData`, `x_buf_bytes` 942,240 per frame; Coin re-sorts
  when the view plane changes (`SoPrimitiveVertexCache.cpp:843-896`, Coin 4.0.9 tree), i.e. per eye.
  But: (1) "fast" changes the look far more than "inside faces in another order": desktop test
  (`vbo_transparent.py`), one see-through box (Transparency 60), triangle-sorted vs object-sorted:
  **28,468 pixels differ, up to 119 of 255 per channel** (`out/t_tri_on.png` vs `out/t_obj_off.png`: the
  object-sorted box is darker and hides its back faces). (2) On its own, "fast" sends the Hologram faces
  in immediate mode again: `big_holo_objsort` 474,620 immediate vertices vs 3,492 as shipped (the sorted
  mode goes through Coin's vertex cache), which through gl4es on the Quest may cost more than the sort and
  the 942 KB upload; the 6 ms gain here is inside the spread (58.3-82.2 vs 49.8-69.4 ms). It pays only with
  E4-01's VBO path on (with it, the object-sorted picture was unchanged: 0 pixels, same test).

### E4-06 Panel pictures padded to powers of two, and remade whole on every repaint

- **When**: per panel shown (memory); per repaint (upload): every hover change on a menu, the palette,
  the number pad, every mirrored-window refresh (E3-03, E3-04 count how often).
- **How much (measured)**: menu 416 x 643 uploaded as 512 x 1024 (2.10 MB for 1.07 MB of picture),
  palette 360 x 720 as 512 x 1024 (+102 %), palette fan 560 x 1120 as 1024 x 2048 (8.4 MB for 2.5 MB),
  timeline 1120 x 43 as 2048 x 64 (+172 %). A hover sweep over the menu: 0.6-0.7 texture objects deleted,
  created and filled per frame (1.19-1.40 MB per frame). Coin's `COIN_TEX2_USE_GLTEXSUBIMAGE=1`
  (`SoGLImage.cpp:91-97`, `774-780`) did **not** change this in FreeCAD's Coin (run `x2`: still 0.6
  delete + create per frame), so it is not the fix.
- **Evidence**: `vr_panels.py:108-109`, `257-278`; texture log (section 4); states `menu_hover`.
- **Fix (same picture)**: upload the picture at its own size (drop `_pot`; texture coordinates 0..1),
  which halves memory and upload; and, with E3-03, repaint only the changed button into a small overlay
  quad instead of the whole panel.
- **Saving**: about half of every panel's texture memory and upload bytes (two thirds for the fan).
- **Risk**: low (Coin uploads unpadded pictures when the driver supports it, `SoGLImage.cpp:1631-1637`;
  VR's text quads already do).
- **Test**: `vr_panels` scenarios' pictures unchanged; GL log: panel uploads at the picture's size.
- **Verification (2026-12-14): CONFIRMED.** Code as stated (`vr_panels.py:108-109`, `257-278`); counts
  (`menu_hover`: 0.57 (`full1`) / 0.67 (`x1`) `glGenTextures` = `glTexImage2D` = `glDeleteTextures` per
  frame); arithmetic right (416 x 643 x 4 = 1.07 MB vs 2.10 MB; fan 2.51 MB vs 8.39 MB). Coin uploads
  non-power-of-two pictures unchanged when the driver can (`SoGLImage.cpp:1631-1637`); gl4es advertises
  the extension (`getter.c:149`, `init.c:428`). One nuance to "same picture": panel textures are CLAMP,
  which Coin sends as `GL_CLAMP_TO_EDGE` (`SoGLImage.cpp:1732-1733`; gl4es maps `GL_CLAMP` to it too,
  `texture_params.c:265-268`), with linear filtering (`vr_panels.py:165`). Today the right and top edges
  fade over half a texel into the transparent padding; without padding they clamp. A sub-pixel change on
  two edges, seen in pixel-compared pictures only where a panel's border pixels are opaque: accept new
  reference pictures if so.

### E4-07 A sketch's dimension labels make, upload and delete a texture per label, per eye, per frame

- **When**: every frame while a sketch with dimensions is in edit in VR.
- **How much (measured)**: 2 dimensions: 4 `glGenTextures` + 4 `glTexImage2D` (48,000 bytes) + 4
  `glDeleteTextures` per frame; 592 `glBegin` per frame (296 per eye) for a 4-line sketch, 108
  `glLineWidth`. Scales with the number of labels.
- **Evidence**: state `sketch_edit`; FreeCAD's `src/Gui/SoDatumLabel.cpp:1520-1586` (W8 risk 4).
- **Fix (same picture)**: a `FISSION180:` patch to `SoDatumLabel` keeping the texture while its text and
  size are unchanged (W8's proposal; the numbers here size it).
- **Saving**: 2 texture creations per label per frame.
- **Risk**: low-medium (FreeCAD core).
- **Test**: GL counts in the sketch state (0 texture creations per frame when nothing changes); sketch
  scenarios' pictures.
- **Verification (2026-12-14): CONFIRMED.** `SoDatumLabel.cpp:1518-1586` makes, fills and deletes a
  texture on every draw; `full1` `sketch_edit`: 4 / 4 / 4 per frame, 592 `glBegin`, 108 `glLineWidth`.
  Fix details: the kept texture must belong to one GL context (on the PC the desktop view and VR draw the
  same node in two contexts): use Coin's `SoGLImage` or key it by the cache context; and still bind its own
  texture at every draw (the comment at `1512-1515`: FreeCAD bugs 971 and 1185). The desktop's sketch
  redraws gain too.

### E4-08 Neon glow draws every edge a second time in VR

- **When**: every frame in Neon Lights (glow is on by default there, `neon_settings.py:15-19`) and always
  on Hologram bodies (`neon_view_core.py:58-61`).
- **How much (measured)**: big design: lines per eye 35,708 → 71,404, `glDrawElements` 80 → 132,
  `glEnable` 208 → 470, `glDisable` 404 → 926, `glPushAttrib` 0 → 52, render CPU 46.4 → 51.4 ms. Fill:
  +0.10 layer at 256 x 256; 10-pixel lines (`neon_view_core.py:18-19`, `:39`) cover a smaller share at
  the Quest's resolution (about 0.01 layer, estimate).
- **Fix**: with E4-01 the second pass is cached and cheap (CPU); the remaining state churn per body is
  small. If needed, a Quest-only "Glow in VR" choice (changes the look).
- **Risk**: low. **Test**: GL counts in the `neon` state.
- **Verification (2026-12-14): cost CONFIRMED, fix REFUTED.** Counts right (`full1` `big_neon` vs
  `big_hands`). The glow cannot "become cached and cheap" with E4-01: its material is always translucent
  (transparency = 1 - 0.6 x strength / 100, at least 0.4: `neon_view_core.py:38`), so each body's glow is
  a sorted see-through path. Coin draws it in a second pass, going down from the root again for every
  body and eye (per frame, `big_neon` vs `big_hands`: `glLightfv` 48 → 464, `glLoadMatrixf` 32 → 240,
  `glDepthMask` 38 → 142). It also stops its whole body from being cached (measured on desktop,
  `glow_cache.py`: see E4-01 (1)). Removing `renderCaching = OFF` changes nothing (`SoSeparator.cpp:691`).
  Revised fix: move the glows out of the bodies' roots (one glow group per design inside the world, the
  line sets still connected to the bodies' `coordIndex`), so the bodies themselves can cache. The glow's own
  per-body second pass stays; only a Quest-only "Glow in VR" choice (a look change) removes it. Glow is on
  by default inside Neon Lights (`neon_settings.py:18`).

### E4-09 The drawn controllers' textures: 1024 x 1024, mipmapped, plus lit copies

- **When**: from VR start (GPU memory); a third upload when a button first lights.
- **How much**: 3,145,728 bytes per upload (RGB), mipmaps +33 %, possibly stored as RGBA (4 MB + mips,
  driver-dependent): about 4-5.6 MB of GPU memory per controller texture; the CPU copies are E3-11.
- **Evidence**: `vr_controller.py:147-151`, `208-219`; texture log.
- **Fix (same picture)**: build the lit textures only when first needed (E3-11); keep the base textures.
  A 512 x 512 asset would quarter it but blurs the letters up close (a look change: Luca).
- **Risk**: low. **Test**: `vr_app` S step's controller picture; RSS and GL texture bytes after start.
- **Verification (2026-12-14): facts CONFIRMED, no saving of its own.** Each controller holds a base
  texture and two lit ones (`vr_controller.py:147-151`, `186-219`). The lit ones sit under an `SoSwitch`
  (`vr_controller.py:54-65`), so Coin uploads them only when a button first lights, as the texture log
  shows. Building them lazily therefore saves no GPU memory. Its CPU saving is E3-11's (`memory.md:514`,
  counted there). Merge this into E3-11 rather than rank it.

### E4-10 The laser's 2.4 mm dot (and the hand tips) are 870-triangle spheres sent point by point

- **When**: every frame the laser shows (tips: with hand tracking, 4 spheres).
- **How much (measured)**: 870 triangles per sphere per eye (`SoGetPrimitiveCountAction`), immediate
  mode: the dot and the laser line add 960 immediate vertices per frame (state `hands` vs `bare`).
  With an `SoComplexity` of 0.1: 174 triangles (measured, `E4-render/sphere_complexity.py`).
- **Fix (same picture)**: `SoComplexity(value=0.1)` before the spheres (`vr_room.py:298`, `:392`): a
  2.4 mm dot is 3-4 eye pixels at 1 m.
- **Risk**: none visible. **Test**: `vr_app` B step (dot size), triangle count.
- **Verification (2026-12-14): REFUTED (the fix changes the picture; the saving is immaterial).** The
  174 triangles come from `SoGetPrimitiveCountAction`, which uses complexity x 2 x 30 x 29
  (`SoSphere.cpp:206`). The drawing uses int(30 x complexity) slices and stacks, raised to at least 4 and 3
  (`SoSphere.cpp:169-171`, `rendering/SoGL.cpp` `sogl_render_sphere`). Measured in the live 3D view
  (`E4-render-verify/sphere_gui.py`, unlit like the laser dot): 474 immediate vertices at 0.5 (a 15-sided
  outline), 174 at 0.3 (9 sides), 78 at 0.2 (6), **24 at 0.1: drawn as a diamond**
  (`out/spheres_side_by_side.png`). So 0.1 does not give the same picture. 0.3 keeps a round-looking dot
  and saves about 600 vertices per frame for the dot. That is under 4 % of even the small design's 16,320
  per frame, so it is a cleanup, not a ranked finding.

### E4-11 Line sets drawn one segment at a time

- **When**: every frame for each `SoLineSet` with 2-point segments: the vaporwave grid (876 per eye,
  `vr_skybox.py:211-233`), the floor grid (42, `vr_room.py:217-227`), the ruler, Fission's layout grid
  (`grid_ui.py:234-235`, outside sketches); 37 Fission files use `SoLineSet`.
- **How much (measured)**: one `glBegin`/`glEnd` per segment in Coin (vaporwave: 1,814 `glBegin` per
  frame). gl4es merges them into one GLES draw (probe `lines_strips`: 1.00 draw for 876 strips), so the
  cost is CPU only: 0.100-0.124 ms vs 0.049-0.064 ms for one vertex-array draw, per 876 segments, x86.
- **Fix (same picture)**: `SoIndexedLineSet` (Coin's vertex-array path) for these.
- **Risk**: none. **Test**: GL counts; the grid pictures.
- **Verification (2026-12-14): CONFIRMED, small.** Coin's `SoLineSet` sends one `glBegin(GL_LINE_STRIP)`
  per polyline (`SoLineSet.cpp:336`); `sky_vaporwave` 1,814 `glBegin` per frame. Fix detail:
  `SoIndexedLineSet` takes Coin's vertex-array path only with OVERALL or PER_VERTEX_INDEXED colours
  (`SoIndexedLineSet.cpp:321-327`). The vaporwave grid uses PER_VERTEX (`vr_skybox.py:228-230`), so its
  binding must change too (PER_VERTEX_INDEXED, empty `materialIndex`). The vaporwave sky is off by
  default. The saving is about 0.05 ms per frame on x86.

## 6. Checked and fine (no finding)

- **No GPU read-back or wait per frame**: `glReadPixels` 0 per frame (only the tests' snapshot,
  `xr_view.cpp:1311-1328`), `glFinish` only Monado's. Panel pictures come from QPainter and widget grabs
  (CPU raster); no grabbed widget is an OpenGL widget. Neon's glitch copies only outside 3D views
  (`neon_effects.py:1242-1257`, desktop only).
- **Panel overdraw**: the ≡ menu covered 2.3 %, the Y palette 6.7 % of both eyes at arm's length
  (256 x 256 run); Hologram's back faces +2.3 %. Blending on a tile GPU is cheap at this size.
- **The eye buffers**: cleared every frame (colour, depth, stencil: `xr_view.cpp:1290`), so tiles never
  load old content; sRGB with encoding off (W1).
- **Line widths** 1.0-2.0 and 10 (glow): drawn natively by gl4es when the driver allows more than 1
  pixel (`gl4es/src/gl/line.c:178-196`); W8 notes the Quest's range is unverified.
- **Skybox textures** are small (512², 256²) and mipmapped; the Matrix scroll moves a texture transform,
  never repaints (`vr_skybox.py:336-344`).
- **Neon's screen effects** (`neon_effects.py`: a textured quad over each desktop 3D view, made once per
  view size) and the rim-light self-test's off-screen context (`neon_shader.py:132-175`, once per session)
  are desktop parts: on the Quest there is no desktop view (W8 rules 2, 8.2).
- **Two traversals per frame** (no multiview through gl4es, W8): every per-frame count above is twice one
  eye's; E4-01 makes each traversal cheap rather than avoiding the second.
- **Refresh rate**: the module asks for none (`XR_FB_display_refresh_rate` unused), so the runtime's
  default applies (72 Hz on Quest apps: guess, to read on the headset). Asking for 90 or 120 Hz would
  cost more; staying at 72 is the frugal choice.

## 7. Not measured / open

- Real GLES draw counts and CPU per call on the Quest (Adreno driver, gl4es on ARM): the probe here runs
  on Mesa x86. The spike APK (W1) could log the same counters.
- The depth-store saving of E4-02 and the foveation saving of E4-04 need the headset's GPU profiler.
- Why FreeCAD 1.1.4's view-provider roots stay AUTO with `COIN_AUTO_CACHING=0` (section 3): to find in
  wave 2 before E4-01's cache half.
- GPU memory of mipmapped RGB textures on Adreno (stored as RGB8 or RGBA8): driver-dependent.
- A design with many see-through bodies or a busy sketch (hundreds of labels) in VR: scale E4-05, E4-07.

## Verification (2026-12-14)

Adversarial check of this report (verifier E4-render-verify). No source file was changed; scratch scripts,
logs and pictures are in `.fission180-cache/quest-native/E4-render-verify/` (never committed).

### For Luca, in plain words

- **The main finding holds.** In VR the design really is re-sent to the graphics chip point by point,
  every frame, for each eye. I also found *why* FreeCAD's own "keep it on the chip" (its render cache) is
  off. It is a FreeCAD 1.1.4 quirk: the setting is read only when a part is first shown, and the part's top
  node ignores the viewer's choice. So the cache can be switched on for the Quest **with a setting**, not a
  change to FreeCAD's code. I tested that on the desktop and it works.
- **The cache does not help Neon or see-through parts.** A part with anything see-through in it (Neon's
  glow is always slightly see-through) can never be cached, and every hover over a part rebuilds its cache.
  FreeCAD's other method, keeping each part's faces in a GPU buffer ("VBO"), works for all parts. I checked
  that it draws **exactly the same picture** (0 different pixels out of 335,200 in my tests). That is the
  half to do first.
- **The depth-buffer fix is already in the code** (it was changed after this report was written).
- **The Matrix-sky trick is exact**: I checked the hidden part of the dome from many head positions.
- **Two proposed fixes would change the look**: the "fast see-through" option makes see-through parts
  clearly darker (28,468 pixels differed on one test box), and the low-detail laser dot proposed here
  draws as a **diamond**, not a dot (pictures in the scratch folder). The first needs your decision. The
  second should use a middle setting (it saves almost nothing anyway).
- The Neon glow fix needs a new approach (move the glow out of each part), and the controller-texture item
  only repeats E3-11.

### What was checked and how

All runs: FreeCAD 1.1.4 AppImage under xvfb (`tools/fission180/gui_env.sh`, Mesa llvmpipe), the report's
own GL counter `E4-render/glcount/libglcount.so` preloaded into FreeCAD only (through `E4-render/apprun.sh`),
a plain FreeCAD profile (no Fission: these are FreeCAD/Coin behaviours). Command (one script at a time):
`FREECAD_USER_HOME=$V/home V_OUT=$V/out E4_PRELOAD=.../libglcount.so QT_XCB_GL_INTEGRATION=xcb_glx
xvfb-run -a -s "$FISSION180_XVFB_ARGS" .../E4-render/apprun.sh freecad $V/<script>.py`. Coin source cited
from the Android tree (`.fission180-cache/android/src/coin-gl4es/coin`, 4.0.9); the AppImage's Coin 4.0.3
behaved as read (measured).

| Script | What it shows | Result (counts per redraw unless said) |
|-|-|-|
| `cache_root.py` | why roots stay AUTO | box root AUTO before/after drawing and after `RenderCache=1`: 0 `glNewList`/`glCallList`; cylinder made after `RenderCache=1`: root ON, 1 `glNewList`, then 1 `glCallList` each redraw |
| `glow_cache.py` | a Neon-like glow pass vs caching | opaque glow: body re-cached after 1 frame; translucent glow (0.4): body never cached in 6 redraws (A's vertices re-sent, 0 `glNewList`) |
| `vbo_picture.py` | FreeCAD's VBO path: same picture? | 0 / 335,200 pixels differ (per-face colours, shiny sphere, recolour while VBO on); VBO used: `glVertex3fv` 16,440 → 72, `glBufferDataARB` 6 once |
| `vbo_transparent.py` | see-through box: object vs triangle sorting, VBO on/off | object-sorted, VBO off vs on: 0 pixels; triangle-sorted vs object-sorted: 28,468 pixels, max 119/255 |
| `sphere_gui.py` | what `SoSphere` really draws per complexity | 0.5: 474 immediate vertices (15-gon); 0.3: 174 (9-gon); 0.2: 78 (hexagon); 0.1: 24 (diamond) |
| `dome_cut.py` (plain python3) | Matrix dome cut exact? | 256 of 384 triangles dropped, 0 not hidden for eye offsets up to 1 m |

Raw results re-read: `E4-render/out/x1` and `out/full1` `e4-results.json` (every count quoted in the
findings matches; `menu_hover` 0.57 / 0.67 textures per frame; `big_holo` 942,240 bytes per frame).

### Verdicts

| Finding | Verdict | Saving after verification |
|-|-|-|
| E4-01 | confirmed; fix corrected | VBO half: all opaque faces, every frame (the robust half); cache half: `RenderCache=1` on the Quest, only for bodies with nothing see-through, rebuilt on hover |
| E4-02 | confirmed, already fixed in the working tree | as estimated (headset only) |
| E4-03 | confirmed (cut exact) | 0.51 layer per eye, Matrix sky only (default off) |
| E4-04 | confirmed absent; saving uncertain | unknown, probably small (CPU-bound frame, cheap fragments) |
| E4-05 | uncertain | uploads + sorts saved, but immediate mode returns unless E4-01's VBO half is on; big look change |
| E4-06 | confirmed | as stated; a half-texel edge change to accept |
| E4-07 | confirmed | as stated; per-context texture needed |
| E4-08 | cost confirmed, fix refuted | none from E4-01; needs the glows moved out of the bodies |
| E4-09 | facts confirmed, no own saving | none (GPU uploads of lit textures already lazy; CPU part is E3-11) |
| E4-10 | refuted | ~600 vertices per frame with complexity 0.3; drop from the ranking |
| E4-11 | confirmed, small | ~0.05 ms per frame on x86; binding must change too |

Ranking after verification: E4-01 (VBO half first, then caches where they hold), E4-07, E4-06, E4-03,
E4-08 (new fix), E4-05 (after E4-01, Luca's call), E4-04 (headset), E4-11; E4-02 done; E4-09 into E3-11;
E4-10 a cleanup.

### Missed by the report

- FreeCAD 1.1.4 never render-caches by default, desktop included (`ViewParams.h:53`, `ViewProvider.cpp:125`,
  `SoFCUnifiedSelection.cpp:1475` vs `1182-1189`): measured above. `gl-audit.md` risk 3 assumes the opposite.
- Every see-through node inside a body (Neon glow, Hologram, appearance pattern overlay, component
  see-through, animation fade) is a separate sorted pass re-traversed from the root per eye, and it blocks
  that body's cache (`SoGLRenderAction.cpp:1293-1303`). `big_neon`: `glLightfv` 48 → 464, `glLoadMatrixf`
  32 → 240 per frame.
- With caches on, every hover/selection change recompiles the hovered body's display list
  (`SoBrepFaceSet.cpp:198-325` `touch()`); through gl4es a list compile plus a buffer upload per change:
  to measure with a laser sweep on a big single-body part.
- Grabbing or zooming the design (the world transform changing every frame) was not tested with caches or
  VBOs: the GL-count test should check that `glNewList` stays 0 while the design moves.
- Hologram's rim-light shader switches programs 208 times per frame on the big design (`big_holo`
  `glUseProgramObjectARB`), a GLSL program converted by gl4es and compiled at every launch (gl-audit's PSA
  note): not in the ranking.
- Static skies (gradient, city) could be handed to the headset's compositor as an OpenXR cube or
  equirect layer instead of being drawn by the app (about 1 fragment layer per eye less). An idea only:
  untested, and its order with passthrough would need checking.
- Census triangle counts for Coin's `SoSphere` come from the count action's formula, not from what is
  drawn (`SoSphere.cpp:206` vs `169-171`; Coin's other primitive shapes probably work the same way, not
  checked). Trust the measured GL vertex counts instead.
