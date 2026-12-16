# OpenGL on the Quest through gl4es: every desktop-only use, checked (W8, `gl-audit`)

Wave 1 report, 2026-12-14, branch `experimental-vr`. Brief: every desktop-only OpenGL use that would run on
the Quest, checked against gl4es' real source, ranked by real risk.

## In plain words (what it means for the Quest)

- **gl4es can draw what Fission draws.** I built gl4es from source here and ran the risky pieces through it
  on a GLES driver: the Neon rim shader converts and draws, section views (clip planes) cut correctly even
  with the Neon shader on, wireframe works, dashed lines work. Nothing found so far makes the gl4es plan
  impossible.
- **Two things in how the app is put together will break it if they're done wrong**, and both are wave-2
  design decisions, not bugs:
  1. Every piece of FreeCAD's C++ that draws (23 files, listed in section 4) must call gl4es, never
     Android's own OpenGL ES. If one file slips through, its calls go straight to the graphics driver and
     drawing breaks with no error message. W1's name-renaming header already solves this for Coin. It has
     to be applied to FreeCAD's drawing code and to Fission's VR module too.
  2. gl4es keeps **one** memory of the drawing state for the whole program unless it creates the OpenGL
     contexts itself, and on the Quest Qt creates them. Fission makes up to five (the 3D view, which also
     draws the save thumbnail; VR; the Neon self-test; the graphics-card name check; the bug report). On the Quest there should be **one**: VR's.
- **Memory: gl4es keeps a second copy of the 3D model data.** Measured: uploading 64 MB of geometry costs
  128 MB through gl4es and 64 MB without it. On the Quest the graphics chip shares the same 8 GB, so every
  model costs about twice its size. FreeCAD's default settings cache every part this way. It can be fixed
  in gl4es (wave 2), and should be.
- **Some things are redrawn the slow way on every frame, twice (one per eye):** dimension labels make,
  upload and throw away a new picture on every frame, and sketch icons and sketch points are drawn as
  pictures pushed through the processor. With a busy sketch open that can cost the frame rate. Wave 2
  should cache them.
- **Edges will flicker in the headset:** the VR picture has no anti-aliasing (smoothing of jagged edges),
  and gl4es ignores "smooth lines". The Quest's chip can smooth edges almost for free (4x MSAA; a general
  property of tile GPUs, not measured here). Wave 2 should switch it on.
- **I found small gl4es bugs** (section 7). Three problems are each proven by a test: one makes 16-bit colour
  buffers, one refuses a format, and one breaks "select" mode when it is looked up by name. A fourth (a
  leftover debug print) was seen in the source only. None blocks the spike. gl4es doesn't accept pull
  requests that are fully or mostly written by AI (its `AGENTS.md`), so fixes would stay as our own patches.
- **Desktop-only drawing doesn't matter on the Quest** as long as the desktop 3D view never draws there: the
  navigation cube, the selection rubber band, the background gradient and the axis cross use things gl4es
  can't do (measured: two of them silently draw wrong).

The ranked risk list is in section 9.

## 1. What was checked, and how

| Item | Version / place |
|-|-|
| gl4es | `github.com/ptitSeb/gl4es` at `806c8089e60c2a266588f2580a4a3d90452c7b6d` (v1.1.7), cloned to `.fission180-cache/quest-native/gl-audit/gl4es`. Below, `gl4es/…` means a path in that clone. |
| Coin | `github.com/coin3d/coin` tag v4.0.9 = tag object `7c15225c…`, commit `87eea998ea60518ff710fd4c2a0f32dd8c9b3a4a` (`git cat-file -p 7c15225c…` → `object 87eea998… type commit tag v4.0.9`). Below, `coin/…` means a path in `.fission180-cache/quest-native/gl-audit/coin`. |
| FreeCAD + Fission | this repository, branch `experimental-vr` |
| Build | `cmake ../gl4es -DCMAKE_BUILD_TYPE=RelWithDebInfo && make -j2 GL` under `flock .fission180-cache/android/build.lock`, output `gl4es/lib/libGL.so.1` (build log: `.fission180-cache/quest-native/gl-audit/build-gl4es/build.log`) |
| Probe | `.fission180-cache/quest-native/gl-audit/probe/gl4es_probe.c`: one binary, run once against gl4es (`LD_LIBRARY_PATH=gl4es/lib`) and once against Mesa's own desktop GL, under `xvfb-run`. Outputs: `probe/info_gl4es.txt`, `probe/results*.txt`. |
| Where it ran | sandbox: x86_64, 4 shared cores, Mesa 25.2.8 llvmpipe (software GPU), gl4es on Mesa's GLES 2 through EGL. **Not the Quest.** Behaviour (what is drawn, which state is refused, memory copies) carries over. Speed doesn't, so no timings are given. |

gl4es reports itself (measured, `probe/info_gl4es.txt`):

```
LIBGL: Using GLES 2.0 backend
GL_VERSION: 2.1 gl4es wrapper 1.1.7
GLSL: 1.20 via gl4es
LIBGL: Force texture for Attachment color0 on FBO
LIBGL: Number of supported Program Binary Format: 1
MAX_CLIP_PLANES: 6        (Mesa direct: 8)
```

(Verifier, 2026-12-14: the line `LIBGL: Not using PSA (prgbin_n=0, notexarray=0)` that stood here is not in
`probe/info_gl4es.txt`, nor in any other output in the scratch folder; the file shows
`Number of supported Program Binary Format: 1` at line 41 instead. Replaced. See section 3, GLSL row.)

gl4es only has a GLES 1.1 or GLES 2.0 back end (`gl4es/USAGE.md:19-23`). Corrected by the verifier: it uses
no GLES 3 feature in a normal build. `gl4es/src/glx/hardext.c:354-358` does have a GLES 3 branch for draw
buffers, but it runs only when `hardext.esversion > 2`, and `esversion` comes from `LIBGL_ES` / `DEFAULT_ES`,
which only take 1 or 2 (`gl4es/src/gl/init.c:181-189`, `hardext.c:155`; Android builds set `DEFAULT_ES=2`:
`gl4es/CMakeLists.txt:117`, `gl4es/Android.mk:96`). Draw buffers come from `GL_EXT_draw_buffers` when the
driver lists it (`hardext.c:358`). The accumulation emulation also tries the GLES 3 format `GL_RGBA16F` and
keeps it if the framebuffer is complete (`gl4es/src/gl/accum.c:282-287`). Everything else (vertex array
objects, buffer mapping, instancing) is gl4es' own emulation on top of GLES 2 calls.

Extensions gl4es advertises, so these are what Coin and FreeCAD will see (measured; 90 names: `wc -w` of the
`GL_EXTENSIONS` line in `probe/info_gl4es.txt`, which is 2,220 characters; the report said 94). **Present:**
`GL_ARB_vertex_buffer_object`, `GL_ARB_texture_non_power_of_two`, `GL_ARB_shader_objects`,
`GL_ARB_vertex_shader`, `GL_ARB_fragment_shader`, `GL_ARB_framebuffer_object`, `GL_EXT_framebuffer_object`,
`GL_ARB_map_buffer_range`, `GL_ARB_depth_texture`, `GL_EXT_packed_depth_stencil`, `GL_ARB_multisample`,
`GL_ARB_vertex_program`, `GL_ARB_fragment_program`. **Absent:** `GL_ARB_occlusion_query`, `GL_KHR_debug`,
`GL_OVR_multiview(2)`, `GL_EXT_framebuffer_sRGB`, `GL_ARB_framebuffer_sRGB`, `GL_EXT_texture_sRGB`,
`GL_EXT_framebuffer_multisample`. The word "multiview" appears nowhere in gl4es' source (`grep -rli multiview
gl4es/src` → 0 files).

## 2. Measured: gl4es against Mesa's desktop GL, same program

All from `probe/results.txt`, `results2.txt`, `results3.txt`, `results4.txt`. Pixel counts are on a 128 x 128
picture; the test quad covers 13,456 pixels.

| Test | gl4es | Mesa desktop GL | What it shows |
|-|-|-|-|
| `glBufferData` 64 MiB, `GL_STATIC_DRAW` | RSS **+131,088 KiB**; after the app frees its own copy still **+65,548 KiB** | RSS +65,608 KiB; after freeing the app's copy +68 KiB | gl4es keeps a full CPU copy of every buffer next to the driver's copy (`gl4es/src/gl/buffers.c:205-216`). |
| Display list, 200,000 triangles with normals (14.4 MB of input floats) | +17,720 KiB after `glEndList`; +64,884 KiB after first `glCallList`; +65,120 after second | +25,636 / +65,152 / +65,152 KiB | gl4es records about 30 bytes per vertex on the CPU, then also uploads a VBO on first draw (`gl4es/src/gl/listdraw.c:130-136`). It keeps the CPU arrays until the list is deleted (`gl4es/src/gl/list.c:765-767`). On llvmpipe the totals are close to Mesa's own display lists. Against a plain GPU buffer (14.4 MB), it's about 4.5 times. |
| GL_SELECT, `glSelectBuffer` called directly | hits = 1, name 42 | hits = 1, name 42 | Software select mode works (`gl4es/src/gl/render.c:42-160`). |
| GL_SELECT, `glSelectBuffer` looked up by name (fresh process) | `glRenderMode(GL_SELECT)` error **0x502**, hits **0** | hits = 1 | Looked up by name, it is a stub (`gl4es/src/gl/gl_lookup.c:468`). Measured: the looked-up address equals the stub `glPassThrough`'s. |
| Neon rim shader (`neon_shader.py` VERTEX/FRAGMENT) | compiled = 1, linked = 1 | compiled = 1, linked = 1 | GLSL 1.10 converts to GLSL ES `#version 100` (converted text in `results3.txt`). |
| Clip plane x >= 0, fixed function | 6,728 px (half) | 6,728 px | Clip planes work. |
| Clip plane, Neon shader on (red only the shader can make) | 13,456 red px without plane, **6,728** with | 13,456 / 6,728 | Section views clip Neon-shaded bodies too. |
| `glPolygonMode(GL_LINE)` quad | 460 px | 460 px | Wireframe works (via gl4es' CPU path). |
| Line stipple, a 1-px line across the 128-px window (default width; the probe sets no `glLineWidth`, `gl4es_probe.c:345-358`) | 64 of 128 px | 64 of 128 px | Dashed lines work (CPU-made texture coordinates). |
| Polygon stipple (`GL_POLYGON_STIPPLE`) | **13,456 px** (no effect) | 348 px | Stub (`gl4es/src/gl/wrap/glstub.c:32`). |
| White XOR white (`GL_COLOR_LOGIC_OP`) | **13,456 px** (no effect) | 0 px | Ignored: GLES has no logic op (`gl4es/src/gl/gl4es.c:1165-1177`, `enable.c:177`). |
| Renderbuffer `GL_RGBA` (unsized) | **R4 G4 B4 A4** (`GL_RGBA4`) | R8 G8 B8 A8 | gl4es bug, section 7. |
| Renderbuffer `GL_RGB` (unsized) | **error 0x500** | R8 G8 B8 | gl4es bug, section 7. |
| Renderbuffer `GL_DEPTH_COMPONENT` (unsized) | **D16** | D24 | `gl4es/src/gl/framebuffers.c:998-999`. |
| Renderbuffer `GL_DEPTH24_STENCIL8` / `GL_DEPTH_COMPONENT24` / `GL_RGBA8` | D24 S8 / D24 / RGBA8 | same | The sized formats FreeCAD and VR use are fine. |

## 3. The brief's watch list: verdict per feature

Verdicts: **supported** (passed to GLES as is), **emulated** (works, at a cost), **stub** (accepted, does
nothing), **unsupported** (error).

| Feature | Who uses it (path:line) | gl4es verdict (source) | Risk on the Quest | What to do |
|-|-|-|-|-|
| `glPolygonMode` wireframe | Coin draw styles `coin/src/elements/GL/SoGLDrawStyleElement.cpp:113-119` (FreeCAD "Wireframe" / "Points" display modes) | **emulated**: `gl4es/src/gl/gl4es.c:1028-1053` stores the mode. Lines are made on the CPU (`drawing.c:261`, `listdraw.c:1091`: no VBO in that mode). `GL_BACK` alone is ignored (`gl4es.c:1033-1034`). Measured: works. | CPU per frame in wireframe display mode | fine for occasional use; don't make wireframe a VR default |
| GL_SELECT picking | Mesh `src/Mod/Mesh/Gui/SoFCMeshObject.cpp:1000-1067`, `SoFCIndexedFaceSet.cpp:1021-1088` (Mesh "select visible faces") | **emulated** on the CPU (`gl4es/src/gl/render.c:42-160`; vertices transformed by `select_transform`). By-name lookup is a **stub** (`gl_lookup.c:468`). Measured above. | low (Mesh tools only; FreeCAD's normal picking is Coin ray picking) | keep direct calls; fix the lookup (section 7) |
| Feedback mode | nothing found in FreeCAD's GUI or Fission | **stub** (`glstub.c:48`, `gl_lookup.c:453`; `render.c:47` "missing GL_FEEDBACK") | none | — |
| `glReadPixels` | NaviCube picking `src/Gui/NaviCube.cpp:1049-1050`; screenshot `src/Gui/View3DInventorViewer.cpp:2325` (`GL_BGRA`); VR snapshot `src/Mod/Fission180XR/xr_view.cpp:1324-1325` (`GL_RGBA`; the file changed after this report: the cited 1006-1007 is now event handling. On Android the snapshot reads with the real GLES call, bypassing gl4es, `xr_view.cpp:1316-1323`) | RGBA/ubyte **supported**. Other formats: read RGBA, `malloc`, convert on the CPU (`gl4es/src/gl/texture_read.c:194-210`). Depth reads "will probably fail" (`texture_read.c:191`). | low: VR snapshot uses RGBA (direct) | keep RGBA reads |
| `glDrawPixels` / `glBitmap` / `glRasterPos` (text, icons, markers) | Coin `SoText2` (`coin/src/shapenodes/SoText2.cpp:466-545`), `SoMarkerSet` (`SoMarkerSet.cpp:1259-1260`), `SoImage` (`SoImage.cpp:491-502`). FreeCAD: Sketcher constraint icons are `SoImage` (`src/Mod/Sketcher/Gui/EditModeConstraintCoinManager.cpp:1991-2021`), Sketcher points `SoMarkerSet` (`EditModeCoinManager.cpp:945-992`), Measure labels `SoFrameLabel` (an `SoImage`, `src/Gui/SoTextLabel.cpp:332`), axis cross `View3DInventorViewer.cpp:4284-4292` | **emulated**: `glDrawPixels` converts to RGBA on the CPU, copies, uploads a texture, then draws a textured quad (`gl4es/src/gl/raster.c:543-633`, `raster_to_texture` 266-313). `glBitmap` collects into a bitmap layer flushed as a texture (`raster.c:316`, `399`). `GL_DEPTH_COMPONENT`/`GL_STENCIL_INDEX` refused (`raster.c:563`). | **high in a sketch in VR**: per icon / per point / per string, per eye, per frame | wave 2: cache these as textures (section 9 item 4) |
| Accumulation buffer | Coin `SoGLRenderAction.cpp:1786-1804` (multipass, only if `setNumPasses` > 1), `SoRenderManager.cpp:643-650`. FreeCAD: only offscreen pictures, `View3DInventorViewer.cpp:1878`, `1899` | **emulated** with FBOs and textures (`gl4es/src/gl/accum.c:1-30`, `630`) | none in VR (not used there) | don't use multipass on the Quest |
| `glClipPlane` (section views) | Coin `SoGLClipPlaneElement.cpp:142`. FreeCAD `src/Gui/Clipping.cpp:56-71`, `View3DInventorViewer.cpp:3312-3322`. Fission `section_ui.py:149`, `simulation_results_view.py:117` | **emulated**: plane stored in eye space (`gl4es/src/gl/planes.c:8-30`), fragment `discard` in the generated shader (`fpe_shader.c:951-964`). For user shaders, a variant is compiled per plane set (`fpe.c:466-490`, `fpe_shader.c:1714-1720`). Max 6 planes (measured). Measured: correct, Neon included. | medium-low: `discard` costs GPU time (guess: it stops the tile GPU's early depth test); a shader compile hitch the first time a plane is turned on; the distance varying is `mediump` (`fpe_shader.c:227`, `908`), which may be 16-bit on Adreno (guess), so a cut far from the origin may look jagged | measure on the headset; pre-warm the variant when the section tool opens |
| `glPolygonOffset` | 32 FreeCAD/Fission files use `SoPolygonOffset` (verifier's re-count, `grep -rl SoPolygonOffset src/Gui src/Mod/*/Gui src/Mod/Fission180/fission180 --include=*.cpp --include=*.py`, the scope that reproduces the 22 `linePattern` files below; the report said 30) (e.g. `src/Mod/Fission180/fission180/vr_controller.py:137`) | **supported** (`gl4es/src/gl/wrap/gles.c:1731`). `GL_POLYGON_OFFSET_LINE` is emulated only together with polygon mode (`enable.c:174`, `listdraw.c:19-21`) | low | — |
| Line stipple | Coin `SoGLLinePatternElement.cpp:142` (22 FreeCAD/Fission files set `linePattern`); `GLPainter.cpp:162`, `295`, `456` | **emulated**: a 16 x 1 texture (`gl4es/src/gl/line.c:28-75`) plus texture coordinates computed on the CPU for every vertex, every draw (`line.c:83-175`). Measured: correct. | medium: CPU per dashed line, per frame, per eye; uses texture unit 0 | fine for few lines; avoid big dashed grids |
| Wide lines | `SoDrawStyle.lineWidth` everywhere; FreeCAD default shape line width 2, point size 2 (`src/Gui/ViewParams.h:63-64`); Fission VR 1.0-2.0 (`vr_room.py:343`, `388`, `486`), `LINE_WIDTH = 1.6` (`vr_controller.py:35`) | **supported** (`gles.c:1401`). gl4es draws wide lines itself only when the driver's maximum is 1 (`line.c:178-194`, probe `hardext.c:97-139`) | low: Adreno 740 reports `ALIASED_LINE_WIDTH_RANGE` [1, 8] (secondary source, see section 10; the Quest's own value is unchecked). gl4es' own wide lines also switch off while any clip plane is on (`line.c:190-192`) | read the range in the spike APK |
| `GL_LINE_SMOOTH` | `SoDatumLabel.cpp:1199`; `View3DInventorViewer.cpp:2437`; Coin `setSmoothing` (`View3DInventor.cpp:131`) | **stub-like**: accepted, no effect (`gl4es/src/gl/enable.c:170`, empty action). `GL_POINT_SMOOTH` is emulated in the shader (`fpe_shader.c:967-980`). | **quality**: jagged, shimmering edges in VR (no MSAA either, `xr_view.cpp:622` `sampleCount = 1`; was line 499 when the report was written) | 4x MSAA in VR (section 9 item 5) |
| Point sizes | `SoBrepPointSet.cpp:248-309`; `SoAxisCrossKit.cpp:317-321` (`SoRegPoint`, Manual Alignment only); `SoFCShapeObject.cpp:145-159` | **supported**: `gl_PointSize` written by the generated shader (`fpe_shader.c:719`), `gl4es/src/gl/pointsprite.c:119` | low: Adreno 740 [1, 1023] (secondary source) | — |
| GLSL 1.10 / 1.20 | Fission `neon_shader.py:24-55` (the only GLSL in Fission or FreeCAD's GUI; `grep` of `gl_FragColor`/`SoShaderProgram`) | **emulated**: converted to GLSL ES 1.00 (`gl4es/src/gl/shaderconv.c:286-289`). Built-ins replaced with gl4es uniforms (`ftransform`, `gl_FrontMaterial`, `gl_NormalMatrix`... all present). `gl_ClipVertex` becomes a plain variable (`shaderconv.c:1130-1134`). Measured: compiles, links, draws, clips. | low-medium: the converted text starts with `#extension GL_EXT_shader_non_constant_global_initializers : enable` (results3.txt). Whether Adreno has it is unchecked; GLSL ES treats an unknown `enable` as a warning (guess). Compiled at run time. Corrected by the verifier: gl4es' precompiled-shader archive (PSA) is **on** here, not off (no "Not using PSA" line in `probe/info_gl4es.txt`, which shows 1 program-binary format; `init.c:694-720` then uses `LIBGL_PSA_FOLDER`, else `$HOME`). It stores only gl4es' own fixed-function programs (`fpe.c:401`, `448`), never a custom shader like Neon's (`fpe_CustomShader`, `fpe.c:464-490`, has no PSA call), so Neon is compiled at every launch whatever the setting. On Android (`__linux__` is defined there) the archive needs `LIBGL_PSA_FOLDER` or `HOME`; whether an Android app has `HOME` set is unchecked (guess: no). | set `LIBGL_PSA_FOLDER` to app storage (it caches the fixed-function programs most of Coin's drawing uses); Neon's self-test needs its own Quest path (section 6) |
| `glMapBuffer` | `SoBrepFaceSet.cpp` (commented out: 1725-1727); Coin uses `glBufferData` | **emulated**: returns gl4es' CPU copy (`buffers.c:448-471`); unmap re-uploads the **whole** buffer (`buffers.c:511-515`) | low (not used on hot paths) | — |
| VBOs / vertex arrays | Coin `SoVBO`, `SoPrimitiveVertexCache.cpp:367-380`; SoBrepFaceSet section 4 | **supported** (real GLES buffer, `buffers.c:183-202`) **plus a CPU copy** (`buffers.c:205-216`). Client arrays: direct unless stipple, wide-line emulation, polygon mode, an odd vertex type or a display list being compiled forces the CPU path (`drawing.c:248-276`; the list case is line 274). Verifier: gl4es itself reads that CPU copy. Every `glDrawElements` / `glDrawRangeElements` takes its indices from it (`drawing.c:601-608`, `494-500`) and turns the pointer back into an offset in the real buffer by comparing addresses with it (`fpe.c:876-880`); vertex pointers into a bound buffer are kept as addresses in it (`gl4es.c:65`); list compiling and the CPU paths read the vertices from it | **high (RAM)**: doubles every buffer, measured | wave 2: gl4es patch (section 9 item 3) |
| Display lists (Coin render caches) | Coin `SoGLDisplayList.cpp:248-294`. FreeCAD turns Coin's auto caching off (`View3DInventorViewer.cpp:1498`), so with the default `RenderCache` = 0 (`ViewParams.h:53`) every view provider's separator caches **on** (`View3DInventorViewer.cpp:1516-1527`) | **emulated**: recorded on the CPU (`gl4es.c:832`), turned into a VBO on first call (`listdraw.c:130-136`), CPU arrays kept (`list.c:765-767`). Measured above. | **high (RAM)**, low CPU once compiled | same patch; measure on the headset |
| `SoShaderProgram` | Fission `neon_shader.py:66-88` | **supported** through `GL_ARB_shader_objects` (advertised, measured) and the converter | low | — |
| Textures | `SoTexture2` (VR panels `vr_panels.py:273`, room `vr_room.py:115`, controllers `vr_controller.py:220`, skybox `vr_skybox.py:59`); `SoDatumLabel.cpp:1520-1586` | **supported** for RGBA/ubyte (`gl4es/src/gl/texture.c:906`; RGB/ubyte, used by `vr_controller.py:220` and `vr_skybox.py:59`, probably also passes as `GL_RGB`, `texture.c:262-264`: verifier's reading, not traced end to end with Coin's internal format); other formats converted on the CPU. NPOT advertised (measured). No CPU copy unless `LIBGL_TEXCOPY` (`texture.c:1518`). | medium: VR panels re-upload whole textures on each repaint (Fission side, W7) | W7 measures panel uploads |
| Transparency modes | VR world: `SORTED_OBJECT_SORTED_TRIANGLE_BLEND` (`vr_scene.py:426`); VR eyes `SORTED_OBJECT_BLEND` (`xr_view.cpp:952`; was 697 before the file changed); `SCREEN_DOOR` only in Quarter's context menu (`src/Gui/Quarter/QuarterWidgetP.cpp:278`) | Blending **supported**. `SCREEN_DOOR` needs `glPolygonStipple` (`coin/src/elements/GL/SoGLLazyElement.cpp:334`): **stub**, measured no effect | **medium (CPU)**: sorted triangles mean Coin re-sorts every see-through shape's triangles whenever the view plane changes (`coin/src/caches/SoPrimitiveVertexCache.cpp:853-896`), i.e. per eye, per frame in VR. Not a gl4es cost, but it doubles with stereo | W7: measure with Hologram on; consider object sorting in VR when nothing see-through overlaps |
| `glLogicOp` XOR | `src/Gui/GLPainter.cpp:144` (rubber band, lasso) | **ignored** (measured) | none in VR (desktop only) | — |
| `glDrawBuffer` front/back | `GLPainter.cpp:156`; Coin `SoRenderManager.cpp:983-1030` (stereo modes) | **stub** (`glstub.c:30`) | none in VR | — |
| Framebuffer objects | `xr_view.cpp:642-655`, `1242-1350` (were 514-519 and 964-1018 before the file changed); Qt FBOs in `View3DInventorViewer.cpp:2351-2486`, `neon_shader.py:149-151` | **supported**, with caveats: binding an FBO gl4es didn't create fails with `GL_INVALID_VALUE` and doesn't bind (`framebuffers.c:227-231`); FB 0 is remapped to gl4es' main FBO (`framebuffers.c:256-257`); colour attachment 0 is forced to a texture (`LIBGL: Force texture for Attachment color0`) | **high if Qt and gl4es share a context** (section 9 item 2) | one context; all FBOs created through gl4es except the documented swapchain attach |
| Depth / stencil formats | `xr_view.cpp:645` `GL_DEPTH24_STENCIL8` (was 518) | sized formats fine (measured); unsized depth → 16 bits (`framebuffers.c:998-999`, measured) | low (VR uses the sized one) | keep sized formats |
| sRGB | `xr_view.cpp:588-611` prefers `GL_SRGB8_ALPHA8` (was 475-487; on Android now only when `GL_EXT_sRGB_write_control` is there, `594-597`, and encoding is switched off with the real GLES call, `1255-1257`) | gl4es offers no sRGB framebuffer switch (`GL_EXT_framebuffer_sRGB` absent, measured) | known (plan section 2) | the real-GLES `GL_EXT_sRGB_write_control` call, as planned |
| `glPushAttrib` / matrix stack | 15 `glPushAttrib` + 56 `glMatrixMode` call sites in FreeCAD's GUI (census, section 4; the verifier's re-run over the 23 files gives 15 and 54) | **emulated** on the CPU (`gl4es/src/gl/stack.c:19`, `366`; `matrix.c:177`, `312`, `419`, `432`) | low-medium CPU | — |
| `glInterleavedArrays` | `SoBrepFaceSet.cpp:525-548` (only with `RENDER_GLARRAYS`, not defined), Mesh `SoFCMeshObject.cpp:932-947`, `SoFCIndexedFaceSet.cpp:169-292` | **supported** via client arrays (`gl4es.c:147`) | low | — |
| Debug groups | `View3DInventorViewer.cpp:388-396` | **in a comment only**; also not available in gl4es (`getprocaddress` → NULL, measured) | none | — |
| Occlusion queries | none found | fake functions answering 0 (`USAGE.md` `LIBGL_GLQUERIES`); extension not advertised | none | — |

## 4. FreeCAD's C++: every file that calls OpenGL directly

Census: `grep -rlE '\bgl[A-Z][A-Za-z0-9]+\s*\(' src/Gui src/Mod/*/Gui` → 27 files. Sandbox (2 files) and
`CoinRiftWidget.cpp` aren't built (`BUILD_SANDBOX`, `BUILD_VR` default OFF:
`cMake/FreeCAD_Helpers/InitializeFreeCADBuildOptions.cmake:126`, `161`). `NavigationStyle.cpp:877` is a comment.
That leaves **23 files**, plus `src/Mod/Fission180XR/xr_view.cpp`. Most called: `glVertex3f` 63, `glBegin` 59,
`glDisable` 59, `glMatrixMode` 56 (`freecad_gl_funcs.txt` in the scratch folder). Verifier's re-run of the same
regex over the 23 files: `glVertex3f` 63, `glBegin` 59, `glDisable` 56, `glMatrixMode` 54 (the 27-file census is
confirmed; the two higher counts could not be reproduced, unverified). PartDesign/Gui and CAM/Gui
have none. CAM's simulator (`src/Mod/CAM/PathSimulator/AppGL`) isn't used by Fission (`grep` of
`CAMSimulator|SimulatorGL` in Fission: none). TechDraw's OpenGL viewport is off by default
(`src/Mod/TechDraw/Gui/QGVPage.cpp:156`, `320-328`).

"In VR" = drawn by VR's eyes. VR draws FreeCAD's scene graph (`vr_room.py:362` takes `view.getSceneGraph()`;
`vr_view.py:629-653` only uses it as a key), which is the viewer's `pcViewProviderRoot`
(`View3DInventorViewer.cpp:578`), not the desktop viewer's background, foreground, navigation cube or corner axis
cross. (The 3D axis cross, an `SoFCPlacementIndicatorKit` in an `So3DAnnotation`, is put inside that scene graph
when switched on, `View3DInventorViewer.cpp:1553-1573`, so VR draws it then; it has no direct GL calls.)

| File (call sites) | What | In VR? | gl4es | Risk | Action |
|-|-|-|-|-|-|
| `src/Mod/Part/Gui/SoBrepFaceSet.cpp` (566-575, 770-777, 1641-1990, 2070-2192) | Every Part face. Two paths: VBO (`VBO::render`: 10 floats per triangle **corner**, `malloc` 1738, `glBufferDataARB(... GL_DYNAMIC_DRAW)` 1939-1947) or immediate mode (`glBegin` 2070 ... `glEnd` 2192). VBO only if FreeCAD's `UseVBO` is on (default off, `src/Gui/View3DSettings.cpp:428`) **and** `SoGLVBOActivatedElement` is set, which only the desktop viewer does (`View3DInventorViewer.cpp:2602`; default false, `src/Gui/SoFCInteractiveElement.cpp:221-225`). | **yes, immediate-mode path** | immediate mode: recorded into render lists (`gl4es.c:247`), cached in display lists by FreeCAD's caching (section 3). (The VBO path looks its buffer functions up by name through Coin, `SoBrepFaceSet.cpp:1720-1732`, so it would get gl4es' through W1's Coin lookup patch, not through the rename header) | **high (RAM + CPU)** | wave 2: measure display-list vs VBO path in VR; patch gl4es' CPU copy |
| `src/Mod/Part/Gui/SoBrepEdgeSet.cpp` (218-264, 327-330, 411-420) | highlight / selection of edges, immediate mode | yes | emulated (immediate mode) | low (only highlighted edges) | — |
| `src/Mod/Part/Gui/SoBrepPointSet.cpp` (160-163, 248-309) | vertices, highlight | yes | emulated; point size supported | low | — |
| `src/Mod/Part/Gui/SoFCShapeObject.cpp` (117-164) | B-spline control net | yes (when shown) | emulated | low | — |
| `src/Gui/SoDatumLabel.cpp` (87-125, 1188-1212, 1282-1428, 1477, 1520-1586) | sketch dimensions, measured values. **Creates, uploads and deletes a texture on every draw** (`glGenTextures` 1520 → `glTexImage2D` 1531/1555 → `glDeleteTextures` 1586); `GL_LINE_SMOOTH` 1199 | **yes** (VR makes them readable: `vr_scene.py:42-55`) | texture create/delete supported, per call; immediate-mode quads emulated | **high in VR sketches**: per label, per eye, per frame | wave 2 core patch: keep the texture while the text is unchanged |
| `src/Gui/SoTextLabel.cpp` (173-214, 283-319) | text labels with a frame (`SoTextLabel` is an `SoText2`) | yes if used | emulated (`glBitmap`/`glDrawPixels` via Coin + immediate quads) | medium | same treatment if labels appear in VR |
| `src/Gui/Selection/SoFCUnifiedSelection.cpp` (1992-2032) | preselection/selection pass: depth test off/on | yes | supported | low | — |
| `src/Gui/Selection/SoFCSelection.cpp` (678-680) | `glDepthFunc(GL_LEQUAL)` for highlight | yes | supported | low (VR sets `GL_LESS`, `vr_scene.py:31-35`) | — |
| `src/Gui/Inventor/SoDrawingGrid.cpp` (95-170) | Sketcher grid, immediate `GL_LINES` | yes (grid on) | emulated | low-medium | — |
| `src/Gui/Inventor/SoAxisCrossKit.cpp` (311-324) | corrected by the verifier: this is `SoRegPoint::GLRender` (`SoAxisCrossKit.cpp:298`), the picked-point marker of FreeCAD's Manual Alignment (`src/Gui/ManualAlignment.cpp`), lines + points; not the axis cross | only in Manual Alignment | emulated | low | — |
| `src/Mod/Mesh/Gui/SoFCMeshObject.cpp`, `SoFCIndexedFaceSet.cpp`, `SoPolygon.cpp` | mesh drawing (`glInterleavedArrays`), GL_SELECT picking (above), `glLineWidth(3)` | when a Mesh is shown | supported / emulated | low (Fission uses Mesh rarely: 8 imports) | — |
| `src/Gui/View3DInventorViewer.cpp` (2325, 2351-2486, 2546-2547, 2590-2703, 4133-4301) | desktop viewer: screenshot readback (`GL_BGRA`), offscreen picture and **thumbnail** render into a Qt FBO, image-mode `glDrawPixels(GL_BGRA)`, alpha clear with `glColorMask`, axis cross pixmaps (`glDrawPixels` + `glPixelZoom`) | no, except the thumbnail on save (`src/Gui/Document.cpp:1880-1895` → `src/Gui/Thumbnail.cpp:99` → `imageFromFramebuffer`) | readback converted on the CPU; draw-pixels emulated; Qt FBO is outside gl4es | **medium**: on a VR-only Quest the thumbnail needs the hidden 3D view's GL context and a Qt FBO | turn `Document/SaveThumbnail` off on the Quest, or render it from VR's context through gl4es |
| `src/Gui/NaviCube.cpp` (825-1050) | navigation cube: `glFrustum`, `glShadeModel`, `glReadPixels` picking after `glFinish` | no | emulated / supported | none if never drawn | keep the desktop view from painting |
| `src/Gui/GLPainter.cpp` (69-456) | rubber band and lasso: XOR (`glLogicOp` 144), front buffer (`glDrawBuffer` 156), stipple | no | XOR ignored, front buffer stub (measured / source) | none in VR | — |
| `src/Gui/Inventor/SoFCBackgroundGradient.cpp` (101-186) | desktop background gradient (in `backgroundroot`, `View3DInventorViewer.cpp:505-508`) | no | emulated | none | — |
| `src/Gui/Quarter/SoQTQuarterAdaptor.cpp` (655-703) | frames-per-second text, `glBitmap` | no | emulated | none | — |
| `src/Gui/Quarter/QuarterWidget.cpp` (149-175, 902) | asks Qt for **desktop OpenGL, compatibility profile, deprecated functions** (168-170); corrected by the verifier: no debug context, that request is switched off by `#if defined (_DEBUG) && 0` (172-173); `glDrawBuffer` commented out | the widget exists | n/a (Qt) | **high for W4**: see section 8 | FISSION180 patch for Android |
| `src/Gui/Application.cpp` (2525-2546), `src/Gui/StartupProcess.cpp` (72-73, 389) | default surface format `OpenGL` + `CompatibilityProfile` + `DeprecatedFunctions`; `Qt::AA_UseDesktopOpenGL`; GL version check | n/a | n/a | same | same |
| `src/Gui/SoFCOffscreenRenderer.cpp` (582, 647) | offscreen pictures | only for pictures | supported | low (Fission's `saveImage` users: capture, export, animation, AI, simulation panels) | route through VR's context on the Quest |
| `src/Gui/GLBuffer.cpp` (84-317), `src/Gui/Flag.cpp` (57) | corrected by the verifier: `GLBuffer.cpp` is FreeCAD's VBO wrapper (`Gui::OpenGLBuffer`, Coin glue calls `cc_glglue_glGenBuffers` etc.), used by Mesh's `SoFCIndexedFaceSet.cpp:112`, not only an extension query; flag background clear | GLBuffer: when a Mesh is shown; Flag: no | supported (through Coin's lookup, W1 patch) | low | — |
| `src/Mod/Sketcher/Gui/SoZoomTranslation.cpp` | includes only | — | — | — | — |

## 5. Coin features FreeCAD relies on

| Coin feature | Coin source | gl4es path | Notes |
|-|-|-|-|
| Run-time GL lookups (`cc_glglue_getprocaddress`) | `coin/src/glue/gl.cpp` | W1's patch asks `gl4es_GetProcAddress` first (`tools/fission180/quest_spike/patches/coin-gl4es.patch`) | gl4es' lookup returns a stub for `glSelectBuffer`/`glFeedbackBuffer` (measured), real functions for everything else Coin asks for in section 3 |
| VBOs for vertex arrays | `coin/src/rendering/SoVBO.cpp:135-175` (VBO size limits; the upload itself is `SoVBO::bindBuffer`, `cc_glglue_glBufferData` at 313); `SoPrimitiveVertexCache.cpp:367-380` | real buffer + CPU copy | Coin also keeps its own source arrays: three copies in RAM in total (Coin's, gl4es', driver's). The Quest shares memory, so all three count. |
| Vertex arrays in `SoIndexedFaceSet`/`SoIndexedLineSet` | `SoIndexedLineSet.cpp:321-348`, `SoIndexedFaceSet.cpp:537-565` | direct client arrays or VBO | used by Fission's VR nodes (`SoIndexedFaceSet`, `SoLineSet` in `vr_*.py`) |
| Render caches (display lists) | `coin/src/elements/GL/SoGLDisplayList.cpp:248-294` | render lists → VBO, CPU copy kept | each GL cache context has its own; VR has its own (`vr_view.py:172-181`) |
| Sorted-triangle transparency | `SoShape.cpp:597-625`, `SoPrimitiveVertexCache.cpp:843-896` (CPU shell sort, re-run when the view plane changes), `soshape_trianglesort.cpp:184-212` (immediate mode) | vertex arrays / immediate mode | re-sorted per eye per frame in VR |
| `SoText2` | `SoText2.cpp:466-468` (`glBitmap` per monochrome glyph), `545` (`glDrawPixels` per anti-aliased string), `983-984` (`glRasterPos`) | raster emulation, a texture upload per call | FreeCAD: annotations (`ViewProviderAnnotation.cpp:95`), colour legend (`SoFCColorLegend.cpp:158`, `185`), bounding-box labels (`SoFCBoundingBox.cpp:82-95`) |
| `SoMarkerSet` | `SoMarkerSet.cpp:1259-1260` | one `glRasterPos` + `glBitmap` per marker | Sketcher points (all of them, in edit mode) |
| `SoImage` | `SoImage.cpp:455-512` | `glDrawPixels` emulation | Sketcher constraint icons; Measure labels |
| `SoShaderProgram` | ARB shader objects | converter | Neon rim |
| Clip planes | `SoGLClipPlaneElement.cpp:142` | shader `discard` | section views |
| Line pattern | `SoGLLinePatternElement.cpp:142` | CPU texture coordinates | dashed lines |
| Draw style | `SoGLDrawStyleElement.cpp:113-119` | polygon-mode emulation (CPU) | wireframe |
| Screen-door transparency | `SoGLLazyElement.cpp:334` | **stub** | not used by default |
| Multipass / accumulation | `SoGLRenderAction.cpp:1786-1804` | FBO emulation | not used in VR |
| Offscreen renderer | `coin/src/rendering/CoinOffscreenGLCanvas.cpp` | own contexts (EGL in Coin 4.0.9) | FreeCAD uses Qt FBOs instead (`neon_shader.py:133-135` explains why) |

## 6. Fission's own code

| Where | What | gl4es | Risk | Action |
|-|-|-|-|-|
| `neon_shader.py:24-55` | GLSL 1.10 rim shader | converts, links, draws, clips (measured) | low | — |
| `neon_shader.py:132-175` (`_render`) | self-test: a **new, unshared** `QOpenGLContext` + Qt FBO + Qt's own `glClear`/`glFinish` (real GLES), Coin draws in between (gl4es), Qt reads back | mixes real GLES and gl4es on one context; gl4es' single global state now serves a second context | **high on the Quest** (section 9 item 2) | on the Quest: decide from the GL strings, or run the test in VR's context through gl4es only |
| `neon_selfcheck.py:189-219` | GPU name: shared context + offscreen surface, Qt's `glGetString` | reads the real driver's strings (Qt functions), not gl4es' | low (switches the current context) | don't run while VR draws |
| `report_ui.py:84-109` | GPU strings for bug reports; makes the 3D view current or a new context | same | low | same |
| `vr_view.py:132-160` | VR's own context: format and share group from Qt's global share context | Qt makes it; gl4es must bind to it | **the one context to keep** | W4 |
| `vr_view.py:172-181` | own Coin cache context | per-context Coin caches | — | — |
| `neon_effects.py:584-733` | desktop overlay: a textured quad in the 3D view (`SoTexture2` 634-732), made once per view size; QPainter overlay | supported | none in VR-only (desktop views) | keep off on the Quest |
| `vr_panels.py:247-276`, `vr_room.py:115`, `vr_controller.py:220`, `vr_skybox.py:59` | RGBA/RGB uploads through `SoTexture2.image` (POT-padded) | supported (`texture.c:906`) | medium (how often panels repaint is W7's) | W7 |
| `vr_scene.py:419-427` | world drawn with `GL_LESS` and sorted-triangle transparency | supported / CPU sort | medium (CPU) | W7 measure |
| `vr_scene.py:14-55`, `91-136` | on-top layer (So3DAnnotation flag via ctypes), focal-distance callback for labels | `glDepthRange` supported (`gl4es/src/gl/depth.c:39`) | low | — |
| `vr_controller.py:137`, `234`; `vr_room.py:203-212`; `vr_skybox.py:213` | polygon offset, line widths 1.0-2.0 | supported | low | — |
| `section_ui.py:149`, `simulation_results_view.py:117` | `SoClipPlane` | emulated, measured correct | medium-low | — |
| `src/Mod/Fission180XR/xr_view.cpp` (line numbers as of the verifier's read; the file changed after this report was written: 112-144, 433-500, 570-655, 945-958, 1242-1350) | GLX/WGL (and now Android EGL, 448) binding; swapchain format; FBO + `GL_DEPTH24_STENCIL8` renderbuffer; `SORTED_OBJECT_BLEND`; per-eye render; `glReadPixels` snapshot; **`sampleCount = 1`** (622) | FBO calls via its `_gl` loader (`_gl.load()`, 958; on Android it looks names up with `gl4es_GetProcAddress`, 121-123) and direct `glViewport`/`glClear`/`glEnable` (1268-1290) | high (W4): the swapchain image must be attached with the real GLES call on an FBO gl4es made (plan section 2); everything else through gl4es. Since this report, done on Android: real-GLES attach and sRGB switch-off at 1247-1257, real-GLES snapshot read at 1316-1323, and a link-time gate against plain GL names (`src/Mod/Fission180XR/android_gl_gate.cmake`) | W4; add MSAA |
| pivy | no direct GL calls in Fission (`grep` of `pivy.gl`, `OpenGL` imports: none) | — | — | — |

## 7. gl4es bugs found (each proven)

1. **Unsized `GL_RGBA` renderbuffer becomes `GL_RGBA4`** when the hardware does support RGBA8.
   `gl4es/src/gl/framebuffers.c:1009-1014`:
   ```c
   else if (internalformat == GL_RGBA) {
       if(hardext.rgba8==0)
           internalformat = GL_RGBA8;
       else
           internalformat = GL_RGBA4_OES;
   }
   ```
   It looks inverted next to lines 1000-1003. Measured: `R4 G4 B4 A4 internal=0x8056` (Mesa: R8 G8 B8 A8).
   Unsized `GL_RGB` gets no mapping at all and fails with `GL_INVALID_ENUM` (measured `err=0x500`).
   Unsized `GL_DEPTH_COMPONENT` becomes 16-bit (`framebuffers.c:998-999`, measured D16). Nothing in
   FreeCAD's GUI asks for these through gl4es today (`grep RenderbufferStorage`: only `xr_view.cpp`, sized,
   and Coin's `SoSceneTexture2.cpp:1269`, which FreeCAD doesn't use). A trap for future code.
2. **`glSelectBuffer` (and `glFeedbackBuffer`) looked up by name return a stub**
   (`gl4es/src/gl/gl_lookup.c:453`, `468`: `STUB(glSelectBuffer); //TODO`). The real function exists
   (`render.c:145`). Measured: `GL_INVALID_OPERATION`, 0 hits. FreeCAD calls it directly, so with W1's
   renaming header it gets the real one. Anything resolving it by name (Coin's patched lookup, ctypes) would
   break.
3. **`fpe_CustomVertexShader` prints to stdout** when used with a default fragment shader
   (`gl4es/src/gl/fpe_shader.c:1678`, a debug `printf` left outside the `DEBUG` switch). Harmless, but noise in Android's log.
   Seen in source only, not triggered in the probe.

gl4es' `AGENTS.md` says the project accepts no pull requests that are "fully or predominantly AI-generated"
(`gl4es/AGENTS.md:4`). Fixes stay as local patches next to
W1's `tools/fission180/quest_spike/patches/gl4es-f180-names.patch`, or Luca reports them as issues himself.

## 8. Rules for wave 2 that follow from this

1. **One name space.** Compile Coin, all 23 FreeCAD GUI files in section 4 and `xr_view.cpp` with W1's
   force-included `f180_gl_names.h` (`tools/fission180/quest_spike/make_gl_names.sh`). Section 2 of the plan
   says Android's libGLESv2 is already loaded globally. Without the header, `glEnable`, `glDrawElements`,
   `glBindTexture`, `glTexImage2D`, `glClear`, `glLineWidth`, `glViewport`, `glReadPixels` and every other
   name GLES shares with desktop GL would reach the driver directly. Those calls would skip gl4es' state
   tracking, and desktop-only arguments (e.g. `glEnable(GL_LIGHTING)`) would only produce driver errors.
   Corrected by the verifier: names GLES lacks (`glBegin`) would **not** reach gl4es. With W1's renaming,
   gl4es exports only `f180_` names (`make_gl_names.sh:13-16` refuses a build that still exports plain ones),
   so a plain `glBegin` has no provider: the library fails to link or to load, which at least shows. The
   silent case is a file that uses only names GLES shares: `SoFCSelection.cpp` (`glDepthFunc`,
   `glGetIntegerv`), `SoFCUnifiedSelection.cpp` (`glEnable`, `glDisable`, `glIsEnabled`), `Flag.cpp`
   (`glClearColor`), `SoFCOffscreenRenderer.cpp` (`glClear`, `glClearColor`, `glEnable`, `glViewport`).
   Check: the shipped `.so` files must have no undefined `gl[A-Z]*` symbols (`nm -D --undefined-only`), as
   `make_gl_names.sh` already checks for gl4es itself (and `android_gl_gate.cmake` now does for Fission180XR).
2. **One GL context drawn by gl4es.** gl4es has one global state (`gl4es/src/gl/glstate.c:13` is the pointer to
   the current state; without its own GLX/EGL front end only `default_glstate`, `glstate.c:15`, set up at
   `649-650`, exists). It makes
   per-context state only through its own GLX/EGL front end (`gl4es/src/glx/glx.c:1236`, `NewGLState`;
   `glstate.c:629-641`, `ActivateGLState`). The public header has no context calls
   (`gl4es/include/gl4esinit.h`: `set_getprocaddress`, `set_getmainfbsize`, `initialize_gl4es`,
   `close_gl4es`, `gl4es_GetProcAddress`). On the Quest: draw only in VR's context
   (`vr_view.py:132-160`). Never initialise or paint the desktop `QOpenGLWidget` 3D view; skip the Neon
   self-test context, the report/GPU-string contexts and the save thumbnail. If a second context ever
   becomes necessary, export `NewGLState`/`ActivateGLState` from gl4es and call them on every make-current.
3. **Qt asks for GLES.** `Application.cpp:2525-2546`, `StartupProcess.cpp:73` (`AA_UseDesktopOpenGL`) and
   `QuarterWidget.cpp:168-170` ask for desktop OpenGL with the compatibility profile and deprecated functions
   (not a debug context: `QuarterWidget.cpp:172-173` is disabled by `&& 0`; verifier's correction).
   On Android these need `FISSION180:` patches to request OpenGL ES 3 (guess: Qt's Android EGL back end
   can't make a desktop GL context; unverified here, W4 to confirm).
4. **No real-GLES state changes behind gl4es' back** on the VR context, except the swapchain attach the
   plan already describes, and after it put back exactly what gl4es believes is bound. gl4es remembers the
   bound framebuffer (`framebuffers.c:256-259`), maps FB 0 to its own (`256-257`), refuses FBOs it didn't
   create (`227-231`), and caches the bound program and attributes (`glstate->gleshard`, e.g.
   `accum.c:406`, `517-524`).
5. **Settings for gl4es on the Quest:** `LIBGL_PSA_FOLDER` to app storage (shader cache across launches,
   `USAGE.md`), `LIBGL_SILENTSTUB` stays 1 (default), `LIBGL_USEVBO` stays 1 (default). gl4es reads its
   `LIBGL_*` settings from the environment inside `initialize_gl4es` (`gl4es/src/gl/init.c:89` onward, e.g.
   `LIBGL_ES` at 181), so the app shell must `setenv` them before it calls `initialize_gl4es`.

## 9. Ranked list of the real risks

| # | Risk | Severity | Evidence | Fix (wave 2) |
|-|-|-|-|-|
| 1 | A FreeCAD/Fission C++ file calls the driver's GLES instead of gl4es (silent misdrawing) | blocker if missed | 23 files + `xr_view.cpp` (section 4); plan section 2; W1's `make_gl_names.sh` | force-include `f180_gl_names.h` everywhere; `nm` check in the build |
| 2 | Several GL contexts (3D view, VR, Neon self-test, report, thumbnail) sharing gl4es' single state; Qt FBOs and real-GLES calls on gl4es' context | blocker-class (wrong textures/lists between contexts, refused FBO binds) | `glstate.c:13`, `glx.c:1236`, `gl4esinit.h`; `framebuffers.c:227-231`; contexts at `vr_view.py:142-152`, `neon_shader.py:141-147`, `neon_selfcheck.py:195-205`, `report_ui.py:99-104`, `Thumbnail.cpp:99` | one context (VR's); turn the others off on the Quest; thumbnail off or via VR |
| 3 | RAM: gl4es keeps a CPU copy of every buffer and display list, on top of Coin's arrays and the driver's (shared) memory | high | measured 64 MiB → +128 MiB (Mesa +64); `buffers.c:205-216`; `list.c:765-767`; FreeCAD caching on by default (`View3DInventorViewer.cpp:1498`, `1516-1527`, `ViewParams.h:53`) | gl4es patch: no CPU copy for draw-only buffers (keep one only while mapped, using GLES 3 `glMapBufferRange`); free list arrays after the VBO upload unless select/wireframe needs them; measure a real design on the headset (W7). Verifier's caveat: the CPU copy is load-bearing inside gl4es (index pointers `drawing.c:494-500`, `601-608`, `fpe.c:876-880`; vertex pointers `gl4es.c:65`; list compiling and the CPU paths), so the patch has to change those paths or keep the copy for buffers drawn while a list compiles or in select / wireframe / stipple mode. Bigger than the row suggests |
| 4 | Per-frame, per-eye CPU work in sketches: `SoDatumLabel` texture churn, `SoImage` icons via `glDrawPixels`, `SoMarkerSet` points via `glBitmap`, `SoText2` | high when a sketch is open in VR | `SoDatumLabel.cpp:1520-1586`; `raster.c:543-633`, `316`, `399`; `EditModeConstraintCoinManager.cpp:1991-2021`; `EditModeCoinManager.cpp:945-992` | core patch: keep the label texture while its text is unchanged; draw icons/markers as cached textured quads or point sprites (FreeCAD patches with tests) |
| 5 | No anti-aliasing in VR: `sampleCount = 1`, `GL_LINE_SMOOTH` ignored | high for looks (shimmering edges) | `xr_view.cpp:622` (was 499); `gl4es/src/gl/enable.c:170` | 4x MSAA on the eye FBO with `GL_EXT_multisampled_render_to_texture` (real GLES; guess: present on Adreno 740, check the extension string on the headset) |
| 6 | Whole scene traversed and translated twice per frame (no multiview through gl4es); Part faces drawn by SoBrepFaceSet's immediate-mode path in VR; see-through triangles re-sorted per eye | medium-high (CPU) | no multiview in gl4es (grep: 0 files; not advertised); `src/Gui/SoFCInteractiveElement.cpp:221-225`, `View3DInventorViewer.cpp:2602`; `SoPrimitiveVertexCache.cpp:853-896`, `vr_scene.py:426` | W7 measures; options: let VR set `SoGLVBOActivatedElement` (compare memory: the VBO path stores 40 B per triangle corner, `SoBrepFaceSet.cpp:1738`); keep display lists valid across both eyes |
| 7 | gl4es renderbuffer format bugs; by-name `glSelectBuffer` stub | medium (traps) | section 7, measured | local gl4es patches |
| 8 | Section views: per-pixel `discard`, a shader compile when first switched on, `mediump` clip distance | medium-low | `fpe_shader.c:227`, `951-964`; `fpe.c:466-490`; measured correct | measure on the headset; pre-warm |
| 9 | Neon shader conversion depends on `GL_EXT_shader_non_constant_global_initializers` being harmless on Adreno; shaders recompiled every launch (Neon's always: gl4es' archive never stores custom shaders, `fpe.c:464-490`; gl4es' fixed-function ones unless the archive has a folder, `init.c:694-720`) | low-medium | `results3.txt`; `USAGE.md` (PSA) | check on the headset; set `LIBGL_PSA_FOLDER` |
| 10 | Line widths above the driver's maximum are clamped | low | Adreno 740 [1, 8] (secondary source, section 10); FreeCAD default 2, VR 1.0-2.0 | read the range on the headset |
| 11 | Desktop-only features misdraw under gl4es (polygon stipple, XOR, front buffer, accumulation, navigation cube readback, axis cross pixmaps, background gradient) | low (not drawn in VR) | measured stipple/XOR; `glstub.c:29-48` | keep the desktop 3D view from painting on the Quest |

## 10. Not checked, guesses, open questions

- **Adreno 740 limits** come from WebGL captures of Android phones with "Adreno (TM) 740": `ALIASED_LINE_WIDTH_RANGE` [1, 8] and `ALIASED_POINT_SIZE_RANGE` [1, 1023]. Source: GitHub code search (`gh api search/code -f q='"Adreno (TM) 740" ALIASED_LINE_WIDTH_RANGE'`). Re-run by the verifier (25 results): ten matched files in `Arker1337/funcaptcha-solver` (`nfps/*.json`) show `"webgl_aliased_line_width_range": "[1, 8]"` and `"webgl_aliased_point_size_range": "[1, 1023]"` next to renderer "Adreno (TM) 740" (search text fragments; the report said four; the commit `5a77ac56` is unverified, the file contents API is refused for that repository here). These are fingerprint datasets, not driver documentation; one hand-written profile in `zongrongjin/antidetect-sandbox` says [1, 1] (not re-read). That the Quest 3's XR2 Gen 2 GPU is an Adreno 740 is assumed, not checked here (unverified). `opengles.gpuinfo.org` isn't reachable from this session (the agent proxy refuses it, HTTP 403, under this session's network settings; not a DNS failure; it would have to be allowed in the network settings). **The Quest's own values are unchecked**: the spike APK should log `GL_ALIASED_LINE_WIDTH_RANGE`, `GL_ALIASED_POINT_SIZE_RANGE`, `GL_EXTENSIONS` (MSAA-to-texture, sRGB write control, multiview) and the precision of `mediump` (`glGetShaderPrecisionFormat`).
- Whether `discard` and `mediump` cost what I suspect on Adreno: guesses from general tile-GPU behaviour, not measured.
- Whether FreeCAD's display-list caches stay valid frame to frame in VR (two eye cameras, Fission's per-frame callbacks), and so whether Part faces replay from VBOs or are re-recorded every frame: **unmeasured**. W1/W7 can count `glCallList` vs `glBegin` per VR frame with gl4es' `LIBGL_` debug output or an apitrace on Linux.
- Speed: none of the numbers here are timings. gl4es' per-call CPU overhead on the XR2 Gen 2 is W1's headset measurement.
- Qt on Android refusing a desktop-GL surface format (section 8 rule 3): a guess, W4 to confirm.
- The Adreno driver's own handling of buffer memory (does it keep a CPU-side copy too?): unchecked.

## 11. Reproduce

```sh
cd .fission180-cache/quest-native/gl-audit
git -C gl4es rev-parse HEAD          # 806c8089e60c2a266588f2580a4a3d90452c7b6d
mkdir -p build-gl4es && cd build-gl4es
flock ../../../android/build.lock sh -c 'cmake ../gl4es -DCMAKE_BUILD_TYPE=RelWithDebInfo && make -j2 GL'
cd ../probe && gcc -O1 -Wall -o gl4es_probe gl4es_probe.c -lGL -lX11
G=$PWD/../gl4es/lib
# LD_LIBRARY_PATH only for the probe (Xvfb itself must not load gl4es):
xvfb-run -a -s "-screen 0 640x480x24" sh -c "LD_LIBRARY_PATH=$G ./gl4es_probe vbo"   # gl4es
xvfb-run -a -s "-screen 0 640x480x24" ./gl4es_probe vbo                              # Mesa
# tests: info vbo dlist select selectproc shader clip clipred rb stubs polymode
# converted shader text: add LIBGL_DBGSHADERCONV=15
```

`xvfb-run -a` sometimes loses its display to other agents' X servers ("no X display"); the runs above were
retried until they got one (`results2.txt`, `results3.txt` show the try number).

## Verification (2026-12-14)

Adversarial check of this report by a second agent, same day, same sandbox (x86_64, Mesa 25.2.8 llvmpipe, no
GPU; not the Quest). In short: **the report's big picture holds**. The measurements reproduce, the gl4es and
Coin source lines it cites say what it says, and the ranked risks stand. Corrected: one quoted log line that
isn't in the evidence (the shader cache), the claim that gl4es uses a GLES 3 feature, one wrong file
description (`SoAxisCrossKit.cpp`), a "debug context" FreeCAD doesn't ask for, a wrong statement in rule 1 of
section 8, some counts, and line numbers in `xr_view.cpp`, which other agents changed after the report was
written (report saved 05:26, `xr_view.cpp` 06:00). Also added: a warning that the proposed RAM fix for gl4es
is bigger than it looks.

**What was checked, and how**

- Pins: `git -C .../gl4es rev-parse HEAD` → `806c8089…`; `git -C .../coin cat-file -p 7c15225c…` → `object
  87eea998… type commit tag v4.0.9`; build output `gl4es/lib/libGL.so.1` and `CMAKE_BUILD_TYPE=RelWithDebInfo`
  in `build-gl4es/CMakeCache.txt`. (Read-only `git` on the two clones; read-only `git log`/`git status` were also
  run once on this repository to date the `xr_view.cpp` change. Nothing was written to any repository.)
- Probe outputs `probe/info_gl4es.txt`, `results.txt`–`results4.txt` against every number in sections 1-2.
- Re-ran the probe (same binary) under `xvfb-run`: `info` on Mesa (MAX_CLIP_PLANES 8, Mesa 25.2.8 compat 4.5);
  `selectproc`, `vbo`, `rb`, `stubs`, `shader` on gl4es. Same results: by-name select error 0x502 / 0 hits;
  64 MiB buffer → RSS +131,084 KiB, +65,544 KiB after the app's copy is freed; RGBA → R4G4B4A4, RGB → 0x500,
  DEPTH_COMPONENT → D16; polygon stipple and XOR no effect; stipple 64 of 128 px; Neon compiles and links.
  Outputs: `/tmp/claude-0/s/751019114100/scratchpad/` (`info_mesa.txt`, `rerun_gl4es.txt`, `shader_gl4es.txt`).
- Every gl4es source citation in sections 1-3 and 7-9 opened at the line (`buffers.c`, `list.c`, `listdraw.c`,
  `gl4es.c`, `drawing.c`, `enable.c`, `render.c`, `gl_lookup.c`, `wrap/glstub.c`, `wrap/gles.c`, `raster.c`,
  `texture_read.c`, `planes.c`, `fpe.c`, `fpe_shader.c`, `shaderconv.c`, `line.c`, `pointsprite.c`, `texture.c`,
  `framebuffers.c`, `glstate.c`, `glx/glx.c`, `glx/hardext.c`, `stack.c`, `matrix.c`, `depth.c`, `accum.c`,
  `init.c`, `include/gl4esinit.h`, `USAGE.md`, `AGENTS.md`): all say what the report says, apart from the
  corrections below.
- Coin citations (`SoGLDrawStyleElement`, `SoGLClipPlaneElement`, `SoGLLinePatternElement`, `SoGLLazyElement`,
  `SoGLDisplayList`, `SoGLRenderAction`, `SoRenderManager`, `SoText2`, `SoImage`, `SoMarkerSet`, `SoVBO`,
  `SoPrimitiveVertexCache`, `SoShape`, `soshape_trianglesort`, `SoIndexedLineSet`, `SoIndexedFaceSet`,
  `SoSceneTexture2`, `glue/gl_egl.cpp`): confirmed.
- FreeCAD citations: the 27-file census (rerun: 27), the build options, `SoBrepFaceSet` (VBO path, 40 B per
  corner, immediate path, `UseVBO` default, `SoGLVBOActivatedElement`), render caching (`setRenderCache(-1)` at
  `View3DInventorViewer.cpp:454`, then `1486-1530`), `SoDatumLabel` texture churn, Sketcher `SoImage`/`SoMarkerSet`,
  Measure `SoFrameLabel`, Mesh GL_SELECT, clip planes, thumbnails, Qt surface formats, `GLPainter`, NaviCube,
  `SoFCSelection`/`SoFCUnifiedSelection`, `So3DAnnotation`. Fission citations: `neon_shader.py`,
  `neon_selfcheck.py`, `report_ui.py`, `vr_view.py`, `vr_scene.py`, `vr_room.py`, `vr_controller.py`,
  `vr_panels.py`, `vr_skybox.py`, `section_ui.py`, `simulation_results_view.py`, `neon_effects.py`.
  GLSL: only `neon_shader.py` has any (grep of `gl_FragColor|SoShaderProgram|gl_Position` over FreeCAD's GUI,
  Fission and Fission180XR). Qt OpenGL in Fission: 21 files mention it; besides those the report lists, all only
  find the 3D view's `QOpenGLWidget` by class name (no GL calls); `quest_mode.py` (new) keeps it from drawing.
- Adreno numbers: GitHub code search re-run (above). W1's tooling: `make_gl_names.sh`, `patches/coin-gl4es.patch`
  (asks `gl4es_GetProcAddress` first), `CMakeLists.txt:26` (force-include).

**What was corrected, and why**

1. Section 1: the quoted `LIBGL: Not using PSA (prgbin_n=0, …)` is not in `probe/info_gl4es.txt` (nor any
   scratch output); the file shows 1 program-binary format, and `init.c:694-720` then turns the archive on.
   Line replaced; the GLSL row in section 3 and risk 9 corrected (the archive stores only gl4es'
   fixed-function programs, never Neon's custom shader).
2. Section 1: "uses one GLES 3 feature (draw buffers)": that branch needs `esversion > 2`, which a normal or
   Android build never sets (`init.c:181-189`, `CMakeLists.txt:117`, `Android.mk:96`).
3. Section 1: 94 advertised extensions → 90 (`wc -w`).
4. Section 2: the stipple line is 1 px wide, not 2 (the probe sets no width; 128 px lit = one row).
5. Section 3: `SoPolygonOffset` users 30 → 32 (same scope that reproduces the 22 `linePattern` files).
6. Section 3/4/6/9: `xr_view.cpp` line numbers updated to the current file (snapshot 1324-1325, `sampleCount`
   622, depth 645, transparency 952, FBOs 642-655 / 1242-1350, sRGB 588-611); Android parts added since noted.
7. Section 4: `SoAxisCrossKit.cpp:311-324` is `SoRegPoint` (Manual Alignment's point marker), not the axis
   cross; the 3D axis cross is an `SoFCPlacementIndicatorKit` placed in the scene graph, so VR draws it.
8. Section 4 and rule 3: FreeCAD asks for no debug context (`QuarterWidget.cpp:172` is `#if defined (_DEBUG) && 0`).
9. Section 4: `GLBuffer.cpp` is Mesh's VBO wrapper, not only an extension query; minor line ranges
   (`SoQTQuarterAdaptor` 655-703, `SoFCBackgroundGradient` 101-186); `SoFCInteractiveElement.cpp` is in `src/Gui/`.
10. Section 4: the GL-call counts `glDisable` 59 / `glMatrixMode` 56 could not be reproduced (56 / 54).
11. Section 8 rule 1: a plain `glBegin` would not silently reach gl4es; with W1's `f180_` renaming it has no
    provider (link/load failure). The silent danger is files that use only names GLES shares (four listed).
12. Sections 3 and 9 (risk 3): gl4es reads its own CPU copy of each buffer for index and vertex pointers, list
    compiling and the CPU paths, so the proposed "no CPU copy" patch must rework those (caveat added).
13. Section 10: ten fingerprint files (not four); gpuinfo.org is refused by this session's proxy (HTTP 403), not
    by DNS. The "AI pull requests" wording now quotes `AGENTS.md` ("fully or predominantly AI-generated").
14. Plain-words summary: three gl4es problems are proven by tests; the fourth (the debug `printf`) was seen in
    source only, as section 7 already said; "almost for free" MSAA marked as unmeasured.

**Not checked (unverified)**

- The commit `5a77ac56` of `Arker1337/funcaptcha-solver`, and the `zongrongjin/antidetect-sandbox` [1, 1] profile.
- That the Quest 3's GPU is an Adreno 740; any Quest-side value (nothing here ran on the headset or on a GLES 3.2
  driver: all gl4es runs are on Mesa's GLES 2 through EGL).
- The report's `glDisable` 59 / `glMatrixMode` 56 counts (see correction 10).
- Whether an Android app has `HOME` set (it decides where gl4es' shader archive goes without `LIBGL_PSA_FOLDER`).
- "Per eye, per frame" for sketch labels, icons and points: follows from the source (Coin projects them on the
  CPU, `SoText2.cpp:64-73`, `SoMarkerSet.cpp:1209-1260`), but whether their separators' caches survive a VR frame
  was not measured (section 10 already says so).

**Missing from the report (one line each, not written up here)**

- Fission's own raster-drawn nodes, which take the same `glBitmap`/`glDrawPixels` path in VR: `SoText2`
  (`handles3d.py:950`, `origin_look.py:163`, `protractor.py:108`, `grid_ui.py:300`), `SoImage` (`handles3d.py:1027`),
  `SoMarkerSet` (`orbit_ui.py:132-139`, `text_ui.py:291`).
- gl4es' `glBitmap` layer is one viewport-sized RGBA buffer in RAM (`raster.c:463-464`, 4 bytes per eye pixel),
  re-uploaded per batch as a dirty rectangle (`raster.c:356`, `362`): RAM and upload cost at Quest eye sizes.
- How Coin's driver database answers `SO_GL_VBO_IN_DISPLAYLIST` for gl4es (`SoPrimitiveVertexCache.cpp:372`), which
  decides whether Coin's VBO drawing gets recorded into gl4es' display lists (more copies).
- `src/Mod/Fission180XR/xr_android.cpp` (written after this report; real-GLES `glInvalidateFramebuffer`,
  `glReadPixels`, sRGB switch) is not covered.
