# W1: FreeCAD's 3D engine through gl4es, and the Quest test app

Status 2026-12-14: **passed on Linux** (every check here); the APK is built and checked; **the Quest
itself is not tested yet** (only Luca's headset can). Code: `tools/fission180/quest_spike/`
(README there). Plan: `docs/superpowers/plans/2026-12-14-quest-native.md` (W1).

## In plain words

The Quest's graphics chip only speaks the mobile dialect of OpenGL. FreeCAD's 3D engine (Coin) speaks
the old desktop dialect. gl4es translates between them. Four real designs were drawn both ways on this
machine and compared pixel by pixel: they come out the same. Getting there found and fixed two
real bugs in gl4es and one trap that would have made the headset show black. A small Quest app that
shows the designs at true size in the headset is built and passes every check that can run here.

## 1. Test designs

`make_scenes.sh` / `export_scenes.py`: real FreeCAD 1.1.4 opens each design and its 3D view's scene
graph is copied with FreeCAD's own node types swapped for their plain-Coin ancestors
(SoBrepFaceSet -> IndexedFaceSet, SoBrepEdgeSet -> IndexedLineSet, SoFCSelection -> Group,
SoFCTransform -> Transform, ...). Dropped: only node kits without a plain equivalent
(SoShapeScale's screen-sized arrows, SoFCPlacementIndicatorKit).

| Design | Triangles | Lines | Points | Dropped |
|-|-|-|-|-|
| pi5_case (Fission's example) | 2,556 | 1,208 | 200 | 14 SoShapeScale, 42 placement indicators |
| EngineBlock (FreeCAD example) | 6,338 | 1,387 | 138 | 35 placement indicators |
| AssemblyExample (FreeCAD example) | 78,532 | 35,696 | 904 | 200 SoShapeScale, 34 indicators |
| PartDesignExample (FreeCAD example) | 262 | 148 | 42 | 7 SoShapeScale, 16 indicators |

Luca's "Indexing Turntable 5deg" is not in the repository; once he provides it, it can be exported the
same way, or pushed to the headset as an .iv file.

## 2. Pixels: desktop OpenGL against gl4es (Linux, Mesa llvmpipe)

`check.sh`, 768 x 768, three views each. gl4es draws into a texture made outside gl4es (as OpenXR's
are) and attached with the real `glFramebufferTexture2D`; the picture is read back with real GLES.

| Picture | Drawn area overlap | Pixels off by > 32 levels |
|-|-|-|
| 11 of 12 pictures | 0.99994 - 1.00000 | 0 - 7 of 589,824 (PSNR 51 - 98 dB) |
| EngineBlock, top | 1.00000 | 5,989 (1.0 %): see below |

EngineBlock from the top: two different objects (the block's top face and a zero-thickness face
object) lie exactly at z = 110 mm with the same polygon offset. Which one shows is undefined in OpenGL
(FreeCAD itself can flicker between them on other graphics cards). Lifted or lowered 0.5 mm, desktop
and gl4es agree (5 and 1 pixels). Narrowed down by bisection (each object alone: equal; leave-one-out:
removing any of the three coplanar objects removes the difference).

CPU time of Coin's render action, same machine (llvmpipe, other agents' builds running): desktop
46.70 ms, gl4es 46.74 ms for the 12 pictures together. gl4es' translation costs no measurable CPU
here. AssemblyExample (78k triangles) takes ~13 ms per view on one x86 core: on the Quest, two eyes
inside 11-14 ms means large designs will need Coin's vertex-buffer paths (FreeCAD's SoBrepFaceSet has
its own); measure on the headset.

## 3. Found and fixed (patches/)

1. **The trap**: a texture gl4es did not create, attached through gl4es' `glFramebufferTexture2D`, is
   replaced by a new empty texture (`gl4es_getTexture` makes a fresh entry): the framebuffer is
   incomplete (0x8CD6) and the headset would show nothing. Rule: attach OpenXR's images with the real
   GLES function on an FBO gl4es created and bound (`f180_gles.h`). `check.sh` keeps proving the trap.
2. **Colours**: Coin asks `glGetBooleanv(GL_RGBA_MODE)` (`SoGLLazyElement.cpp:428`); gl4es did not
   answer it, so Coin believed the context was in colour-index mode and never sent a colour: every
   design drew white. gl4es now answers RGBA mode true, index mode false.
3. **gl4es calling itself by plain names**: `glStencilFunc`, `glStencilOp` (stencil.c) and
   `glGetFloatv(GL_MODELVIEW_MATRIX)` (texgen.c) called gl4es' exported names, which another library
   (Android's libGLESv2) could answer. Now its internal functions.
4. **gl4es' start-up leaves GL_INVALID_OPERATION behind** (its probing): cleared in `startGl4es`, so
   Coin starts on a clean context.
5. Coin's run-time lookup (`cc_glglue_getprocaddress`) asks gl4es first and takes its answer as final
   (`patches/coin-gl4es.patch`; strips the `f180_` prefix Coin's `PROC()` macro quotes).
6. **A display list calling a display list** (2026-12-15, found on the Quest: VR's controllers drew as
   huge dark polygons, then without housings). Coin's render caches nest: a separator's list calls its
   children's lists. gl4es inlines a called list into the caller by copying its record
   (`append_calllist`, `src/gl/list.c`), real vertex and index buffers (`list2VBO`) and `mode_inits`
   included, though only the called list owns them: freeing the caller (Coin does whenever something
   under it changes) deleted the called list's buffers, which then drew nothing, or another shape's
   vertices once the driver handed the buffer name out again; `mode_inits` was freed twice. The copy
   now makes buffers of its own (`patches/gl4es-calllist-vbo.patch`). Check:
   `tools/fission180/android/gl4es_lists_check.py` (xr_check step 7). The four designs above draw the
   same with and without the patch (`check.sh` step 1's numbers unchanged); the controllers' scene
   went wrong within a few frames without it and matches desktop Coin exactly with it.

Known and harmless: gl4es has no polygon stipple (`glDisable(GL_POLYGON_STIPPLE)` from Coin leaves
GL_INVALID_ENUM; only Coin's SCREEN_DOOR transparency uses stipple, FreeCAD does not).

## 4. The linking model for all of FreeCAD (recommended, verified on the built libraries)

FreeCADGui.so, PartGui.so, SketcherGui.so, MeshGui.so and Coin all call GL directly; on Android the
system's libGLESv2 is already in the process. What bionic does (read in its source and docs,
github.com/aosp-mirror/platform_bionic: `android-changes-for-ndk-developers.md`, `linker/linker.cpp`
lines 1728-1813, `linker/linker_namespaces.cpp` `get_global_group`): from API 23, a library's
symbols are looked up in the **global group first** (main executable, LD_PRELOAD, DF_1_GLOBAL
libraries), then its own breadth-first DT_NEEDED closure; `dlsym` by name in the process searches
everything loaded, in load order, and the system's GLES is loaded long before the app. Whether
libGLESv2 is in an app's global group on the Quest is **not verifiable here**. The model below does
not depend on it:

1. gl4es is one shared library, `libgl4es_f180.so`, built with `F180_GL_NAMES`: it exports every GL
   function only as `f180_<name>` (1,222 names on Android, plus 13 glX ones on Linux), no plain names.
2. Every C/C++ file of Coin, superglu (FreeCAD needs a GLU: `Gui/View3DInventorViewer.cpp`,
   `Gui/SoFCOffscreenRenderer.cpp`, `Gui/GLBuffer.cpp`, `Gui/Quarter/SoQTQuarterAdaptor.cpp`,
   `Mod/Mesh/Gui/SoFCMeshObject.cpp`, `Mod/Mesh/Gui/SoFCIndexedFaceSet.cpp`), FreeCAD's GUI modules,
   pivy and Fission180XR is compiled with `-include f180_gl_names.h -idirafter <gl4es>/include` and
   linked to `libgl4es_f180.so`. No other library defines an `f180_` name, so no lookup order can pick
   the wrong one; a GL function gl4es lacks becomes a link error, not a silent mix-up.
3. Run-time lookups by name go to `gl4es_GetProcAddress` only (Coin patch; FreeCAD's own lookups must
   be found and treated the same way).
4. Gate on every built library: `llvm-nm -D --undefined-only` shows no plain `gl*`/`glX*`/`glu*`
   (`check_apk.sh`; verified on libCoin.so, libgl4es_f180.so and the app, Linux and Android).
5. **Open risk for W3/W4**: Qt's own OpenGL (QOpenGLWidget's framebuffer, QOpenGLFramebufferObject,
   QOpenGLFunctions in FreeCAD's Gui) calls the real GLES on the same context and changes state gl4es
   tracks (the bound framebuffer, textures). Every such use in FreeCAD and Fission must be listed and
   either routed through gl4es or followed by putting gl4es' view back. Not done here.

## 5. The Quest test app

`.fission180-cache/quest-spike/fission180-quest-graphics-test.apk` (4.6 MB, package
org.fission180.questspike, minSdk 29 / target 32, arm64-v8a, signed with a debug key, APK Signature
Scheme v3). NativeActivity, no Java. Inside: libfission180quest.so (the app), libCoin.so,
libgl4es_f180.so, libopenxr_loader.so (Khronos 1.1.49, Maven Central, SHA-1 matches Maven's,
sha256 pinned), libc++_shared.so; the four designs in assets/scenes.

- OpenXR through Khronos' Android loader (`xrInitializeLoaderKHR`, `XR_KHR_android_create_instance`,
  `XR_KHR_opengl_es_enable`), OpenGL ES 3 context, gl4es started on it, Coin draws each eye.
- sRGB swapchain with encoding switched off (`GL_EXT_sRGB_write_control`, real call); RGBA8 if the
  extension is missing. Coin's colours are already display colours.
- Passthrough (`XR_FB_passthrough`) on from the start when the runtime has it; B toggles.
- The design appears 0.6 m in front at true size, Z up. Either grip holds it, both grips scale and
  turn it, A / X next / previous design, Y back to true size in front. A text above the left
  controller shows fps, CPU ms per eye (and 95th percentile), frame CPU ms, late frames, size.
- Every 5 s the same numbers go to logcat (tag Fission180) and to
  /sdcard/Android/data/org.fission180.questspike/files/results.txt; extra designs (.iv) pushed to
  .../files/scenes/ are loaded at start.

Checked here: `check_apk.sh` passed (aapt2 badging; all five libraries AArch64; every NEEDED library in
the APK or an NDK public library; no plain GL imports; only the app uses EGL; designs present; signature
verifies). The same app code ran on Linux against Monado (simulated headset, null compositor):
OpenXR session, sRGB swapchains with encoding off, 90 frames, the design and the status text visible in
the left eye (`check.sh` part 4).

**Not verifiable here** (Luca's headset decides): Meta's runtime accepting this EGL setup; the
Touch controller bindings; `GL_EXT_sRGB_write_control` on the Quest's Adreno GPU (logged at start);
passthrough; frame rate and CPU per eye on the Quest (logged and shown); how gl4es' shader generation
performs on Adreno.

## 6. Not covered by this test

FreeCAD's own drawing nodes (SoBrepFaceSet's vertex buffers and highlight, SoFCSelection, SoDatumLabel
text, So3DAnnotation's on-top pass, the sketcher), Fission's Neon GLSL shader through gl4es' shader
converter, line widths and point sizes on Adreno (OpenGL ES limits), Qt in the same context (4.5). These
need the FreeCAD build for Android (W3) and come next.

## 7. For Luca

1. Quest in developer mode (Meta developer account, then the switch in the Meta Horizon phone app).
2. The APK installed: `adb install -r fission180-quest-graphics-test.apk` (a Claude session on the PC
   with the Quest on USB can do it).
3. In the headset: Library > Unknown Sources > "Fission 180 Quest test". Look at each design (A / X):
   colours and edges right? Note the fps and eye ms on the left controller for each, the
   AssemblyExample (78k triangles) above all. Try the grips and passthrough (B).
4. The numbers: `adb pull /sdcard/Android/data/org.fission180.questspike/files/results.txt`
   (or `adb logcat -s Fission180`).
