# Fission 180's VR module on the Quest (W4a, `fission180xr-android`)

Status 2026-12-14, branch `experimental-vr`: **the module builds for the Quest against the Android prefix
(its gl4es package, Coin and Python 3.11, the way FreeCAD's Quest build will build it) and passes every
check that can run here; the PC version is unchanged (the same preprocessed source and the same compiled
code) and its full VR check passes.** The headset itself has not run it: that needs the Fission APK
(W3 + W4b) and Luca's Quest. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`. Graphics model:
`gl4es-proof.md` (W1). The verifier's five findings of the same day are fixed: section 9 lists them.

## In plain words

- Fission's VR module (the C++ piece that talks to the headset: `src/Mod/Fission180XR`) now also works
  on the Quest itself, with Meta's own VR system, instead of only on a PC through Virtual Desktop.
- Fission's Python VR code (`fission180/vr_*.py`) does not change at all: the module answers exactly the
  same ten calls the same way. The two files that define that interface are byte-for-byte the same.
- **Real see-through:** on the Quest, when Fission asks for a see-through background, the module now
  turns on the Quest's cameras (passthrough) and shows the real room behind the design. The cameras run
  only while see-through is asked for (they cost battery and graphics time).
- **Controllers:** the Quest 3 / 3S controllers (Touch Plus) and the Quest Pro ones are now named as what
  they are, on top of the Quest 2 controller set the PC version uses (which still works on all of them).
  Hand tracking works as on the PC.
- **Taking the headset off no longer ends VR** on the Quest: VR pauses and carries on when it is put back
  on (on a VR-only Fission, ending VR would leave nothing on screen).
- **The PC is untouched:** every Quest change sits behind an "Android only" switch. Checked by comparing
  the compiled source of the PC builds before and after (identical), and by the full PC VR test.
- **Two traps found and avoided** (both proved with a test on this machine): the graphics translator
  (gl4es) must keep one drawing context for the whole app, so the module now makes its own; and gl4es
  holds back the last piece of each picture until told to send it, so the module tells it at the end of
  each eye (without that, sketch points, text and some edges could be missing in the headset).
- **One drawing state for the whole app:** gl4es remembers ONE picture of the graphics state for the
  whole app. So VR's context must be the only one Coin ever draws in through gl4es: any Coin drawing
  through gl4es in another context, at any time (before, during or after VR), puts gl4es out of step
  with VR's context, and VR then draws wrongly. Section 7 says what the app must do about it.
- **Less memory traffic on the Quest's graphics chip:** at the end of each eye the depth buffer is now
  thrown away before anything sends the eye on, so the chip never writes it to memory (the order was
  the other way round before, and then the throwing-away came too late to save anything).
- **Colours:** the picture format is chosen on purpose from the headset's list (the one that gives the
  PC's colours first) and written to the log; an odd list can no longer give washed-out colours plus a
  graphics error, and a list with nothing usable stops VR with a clear message.
- What only the headset can answer is listed in section 6.

## 1. What changed

Only `src/Mod/Fission180XR/` and this document. No FreeCAD file, so no `FISSION180:` core-patch entry.

| File | Change |
|-|-|
| `xr_platform.h` | an Android branch first (`#if defined(__ANDROID__)`): `jni.h`, EGL, gl4es' `GL/gl.h` and `gl4esinit.h`, `XR_USE_PLATFORM_ANDROID` + `XR_USE_GRAPHICS_API_OPENGL_ES` (line 9) |
| `xr_android.h`, `xr_android.cpp` (new, Android only) | the JavaVM and activity from Qt and Khronos' loader start; VR's own OpenGL ES context (`startGl`, `GlScope`); the real OpenGL ES functions (`RealGles`, from W1's `f180_gles.h`); gl4es' start; `sendHeldDrawing` (gl4es sends what it holds back, no flush); Coin's cache context; logcat |
| `xr_format.h` (new, used on Android only) | the picture format chosen from the runtime's list (section 2.5 step 3); plain C++ so it is tested on any machine |
| `xr_view.cpp` | Android-only blocks: loader start, Android instance, extensions, GLES binding, picture format chosen and logged, image type, depth attached once through gl4es, per eye: real attach, sRGB encoding off when chosen, gl4es' held drawing sent, depth / stencil invalidated, real read-back (tests), gl4es' flush; passthrough, Touch Pro / Plus profiles, pause instead of end, `info()["blend"]`, GL context scope around every call that needs it |
| `CMakeLists.txt` | an `if(ANDROID)` branch: gl4es from the prefix's package (`find_package(Fission180GL4ES)`, target `Fission180::gl4es`) or W1's spike tree (`F180_GL4ES_DIR` + `F180_GL_NAMES_H`), Khronos' Android loader, EGL + log, Qt 6 Core, `QT_NO_KEYWORDS`, Python linked by name; the desktop branch unchanged; the GLX check skips Android |
| `android_gl_gate.cmake` (new) | the GL-symbol gate, run after every Android link (fails the build on a plain `gl*`/`glX*`/`glu*` import) |
| `tests/android_check.sh` (new) | builds the module standalone for the Quest against the prefix and checks it, with the format test (section 4) |
| `tests/test_xr_format.cpp` (new) | the picture format choice, 9 cases (runs on any machine; `android_check.sh` runs it) |
| `tests/gl4es_context_check.cpp` (new) | a Linux check of the gl4es facts the Android design rests on (sections 2.3, 2.5), with the real calls of the end of an eye recorded in order |
| `module.cpp`, `xr_view.h`, `xr_math.h`, `tests/test_xr_math.cpp` | **unchanged** (`cmp` against the originals) |

## 2. How each piece works on the Quest, and why

### 2.1 The JavaVM and the activity: from Qt

Khronos' Android loader (`xrInitializeLoaderKHR`) and `XR_KHR_android_create_instance` need the JavaVM
and the activity. The module is loaded by Python's `import` (a `dlopen`), so no `JNI_OnLoad` of its own
ever runs; a `JNI_OnLoad` + hook would need the app shell's cooperation. **Chosen: Qt's public API**,
`QJniEnvironment::javaVM()` and `QNativeInterface::QAndroidApplication::context()` (an activity when
`isActivityContext()`), `xr_android.cpp:50-90`. This is what Qt's own VR module does
(`docs/fission180/quest-native/qt-on-quest.md:86`, `qquick3dxrmanager_openxr.cpp:416-431, 2057-2064`
read there), and the app runs in Qt's `QtActivity` (`qt-on-quest.md` section 2). The activity is held
as a JNI global reference (a `QJniObject`) for the app's life; the loader is started once per process
and before any other OpenXR call, also from `probe()` (`xr_view.cpp:315`, `:1661`). Cost: the module
links Qt 6 Core on Android (FreeCAD's build has the `Qt6::Core` target anyway).

### 2.2 OpenXR on Android

- Instance: `XR_KHR_opengl_es_enable` and `XR_KHR_android_create_instance` required; `XR_FB_passthrough`,
  `XR_FB_touch_controller_pro`, `XR_META_touch_controller_plus` enabled when offered; hand tracking and
  local floor as on the PC. `XrInstanceCreateInfoAndroidKHR` (VM + activity) chained (`xr_view.cpp:396`).
- Session: `xrGetOpenGLESGraphicsRequirementsKHR` asked first (the spec requires it), then
  `XrGraphicsBindingOpenGLESAndroidKHR` with VR's own display / config / context (`xr_view.cpp:452`).
- Khronos' Android loader 1.1.49 from Maven Central (the AAR W1 uses, sha256
  `9a731db8…f0cd` pinned in `tools/fission180/quest_spike/build_apk.sh`); headers from
  `src/3rdParty/OpenXR-SDK/include` (also 1.1.49).

### 2.3 VR's own OpenGL ES context (a decision; differs from the brief's wording)

The brief said: use the current EGL context (Python's `QOpenGLContext` from `fission180/vr_view.py`) and
start gl4es on it. **That breaks at the second VR start**, so the module makes **one EGL context of its
own for the whole app**, at the first start, from the display (and, when it can make OpenGL ES 3
pbuffer contexts, the configuration) of the context Python made current (`xr_android.cpp:227-338`).
It is not shared with Python's (nothing needs sharing: Python never calls GL in VR). OpenXR gets this
context; gl4es starts on it once; every module call that draws or talks to OpenXR's GL side
(`start`, `wait`, `render`, `stop`) runs in a `GlScope` that makes it current and puts Python's back
(`xr_android.cpp:379` on, `xr_view.cpp:1721, 1745, 1760, 1804`).

Why: gl4es keeps **one** picture of the GL state for the whole process unless it makes the contexts
itself (`gl-audit.md` section 8 rule 2, `gl4es/src/gl/glstate.c:13`), and Python makes a **new**
`QOpenGLContext` at every VR start and destroys it at the end (`vr_view.py:712`, `:817`). Measured here
(`tests/gl4es_context_check.cpp stale`, Mesa EGL + W1's gl4es): after a context change, gl4es'
`glEnable(GL_BLEND)` "gl4es says 1, the driver says 0": gl4es skipped the call because it believed
blending was already on. Every enable, binding and program would go wrong the same way after a restart
(and on the Quest a restart happens whenever VR is closed and opened again). With the module's own
context the same test passes across two VR starts with two different Python contexts
(`gl4es_context_check own`: both pictures correct, Python's context current again after each).

The rule that follows, for the whole app: gl4es' one picture of the GL state must always be VR's
context's. Any Coin drawing through gl4es in another EGL context, at any time (before VR's first start,
while VR runs, or after it stopped, between two starts), changes gl4es' picture to that context's state,
and from then on gl4es skips or mis-sends calls in VR's context exactly as in the `stale` test. Section 7
says what the app must guarantee.

Coin's cache context: on Android the first start's is kept (`xr_android.cpp:370`, `xr_view.cpp:1722`):
the same GL context, so Coin's display lists and buffers stay valid across starts and those of freed
nodes are deleted at the next drawing instead of piling up under a forgotten id.

Cost: two `eglMakeCurrent` per call, four per frame (`wait` + `render`). Not measurable here; to measure
on the headset (section 6). If it shows, `wait()` is the candidate to drop it (only its rare left-over
`xrEndFrame` needs GL).

### 2.4 The gl4es names model and the gate

As W1 proved: every file of the module is compiled with `-include f180_gl_names.h -idirafter
<gl4es>/include` and linked to `libgl4es_f180.so` (`CMakeLists.txt:31-97`). Both normally come from the
Android prefix's package `Fission180GL4ES` (installed by `tools/fission180/android/deps/coin-gl4es`):
`find_package(Fission180GL4ES 1.0 CONFIG)` (`CMakeLists.txt:44`), and the module links its target
`Fission180::gl4es`, whose usage requirements carry `-include <prefix>/include/f180_gl_names.h
-idirafter <prefix>/include/gl4es` (and `-DF180_GL4ES`, which nothing in the module reads: the module's
own `F180_GL4ES` definition is gone). This is how FreeCAD's Android build
(`tools/fission180/android/freecad/build.sh`, which has the prefix in `CMAKE_PREFIX_PATH` and passes
the package's `Fission180GL4ES-OpenGL.cmake` with `-C`) finds it. GLU is not linked: the module calls
none. W1's spike tree stays the fallback: set both `F180_GL4ES_DIR` and `F180_GL_NAMES_H`
(`CMakeLists.txt:39-48`, `:66-75`); setting only one is an error.

The prefix's `include/f180_gl_names.h` is used as installed (not regenerated): it renames GLU too, and in
every C++ file that can see Qt it first includes Qt's `<QtGui/qopenglextrafunctions.h>`, so Qt's
`#undef`s of GL names cannot undo the renames later in the file. Because of that block, Qt's keyword
macros now reach `module.cpp` before `Python.h`, and Qt's `slots` broke Python's `object.h:239`
(`PyType_Slot *slots;`: "expected member name", the first build here). The module therefore defines
`QT_NO_KEYWORDS` (`CMakeLists.txt:90`), as FreeCAD's build does for every file
(`cMake/FreeCAD_Helpers/SetupQt.cmake:50`); the module uses no Qt keyword.

Lookups by name go to `gl4es_GetProcAddress` only (`xr_view.cpp:123`, the framebuffer functions; all
ten are in gl4es' `glesfuncs.inc` by their plain names); the few real OpenGL ES calls come from
Android's GLES library opened privately (`RTLD_LOCAL`) plus `eglGetProcAddress` (`RealGles`, from W1's
`f180_gles.cpp`).

Deliberately **not** linked: `libGLESv2` / `libGLESv3` (the brief listed GLESv3). Unlinked, a plain GL
call that slipped through is a **link error** (the NDK links with `--no-undefined`), before the gate
even runs. Proved: a test library calling `glEnable` without the rename header fails with
`ld.lld: error: undefined symbol: glEnable`.

The gate (`android_gl_gate.cmake`, run after every Android link): `llvm-nm -D --undefined-only` must
show no `gl[A-Z]*`, `glX*`, `glu[A-Z]*`. On the module built against the prefix: "no plain GL imports,
12 gl4es (f180_) imports" (`f180_glClear` … `f180_glViewport`; besides them it imports gl4es'
`gl4es_GetProcAddress`, `gl4es_pre_swap`, `initialize_gl4es`, `set_getprocaddress`,
`set_getmainfbsize`, which the gate rightly lets through). Proved to catch a bad library: on W1's
desktop-GL Coin it fails and lists `glAccum, glAlphaFunc, glBegin, …`.

### 2.5 Drawing an eye (`renderEye`, `xr_view.cpp:1262-1381`)

gl4es sources cited below: `.fission180-cache/android/src/coin-gl4es/gl4es/` (the prefix's gl4es; its
`src/` is identical to W1's `.fission180-cache/quest-spike/src/gl4es/src`, `diff -rq` silent).

1. gl4es binds VR's framebuffer (made by gl4es at `createSwapchains`, with gl4es' depth / stencil
   buffer attached once there, `:674`; gl4es splits `GL_DEPTH_STENCIL_ATTACHMENT` into depth + stencil,
   `src/gl/framebuffers.c:896-901`).
2. OpenXR's picture is attached with the **real** `glFramebufferTexture2D` (`:1275`): through gl4es it
   would be swapped for an empty texture (W1's trap).
3. **The picture format** (`createSwapchains`, `:600`; the rule in `xr_format.h`). OpenGL ES always
   encodes into an sRGB picture, and the runtime reads an sRGB format as sRGB and every other format as
   linear values (OpenXR specification, `specification/sources/chapters/rendering.adoc` lines 26-33,
   read from github.com/KhronosGroup/OpenXR-Docs). Coin's colours are already display colours, so:
   1. `GL_SRGB8_ALPHA8` when `GL_EXT_sRGB_write_control` exists; then at every eye the real
      `glDisable(GL_FRAMEBUFFER_SRGB_EXT)` (`:1277`): the PC's colours;
   2. else `GL_RGBA8`, else `GL_RGB10_A2` (colour formats with alpha, which see-through needs; both
      renderable in every OpenGL ES 3.0): the PC's own fallback, read as linear by the runtime, so the
      colours may come out lighter than with 1 (a headset check, section 6);
   3. else `GL_SRGB8_ALPHA8` with the encoding left on (colours lighter), and **no** `glDisable` (without
      the extension that enum is `GL_INVALID_ENUM`);
   4. else VR does not start: "the VR runtime offers no picture format Fission can draw into (offered:
      …)". The runtime's depth formats (it lists them too) are never taken.

   Before, an odd list left the runtime's first format, which could be sRGB without write control
   (washed-out colours and a `GL_INVALID_ENUM` at every eye) or a depth format. Logged at every start:
   "eye picture format: … (0x…); the runtime offers 0x… 0x…; GL_EXT_sRGB_write_control yes|no", and named
   in the start message. Tested: `tests/test_xr_format.cpp`, 9 cases (the verifier's case among them).
4. Completeness checked with the real call; Coin draws through gl4es.
5. **The end of the eye, in this order** (`:1325-1362`). The Quest's GPU is a tile GPU: it keeps
   colour, depth and stencil on the chip and writes every attachment still valid to memory when the
   render pass ends, which a real `glFlush`, a read-back or detaching the picture all cause. gl4es'
   `glFlush` sends what gl4es holds back and then calls the real `glFlush` (`src/gl/gl4es.c:1075-1083`,
   the real call at `:1082`), so invalidating after it (the order before) came too late. Invalidating
   right after Coin's render would be too early: gl4es still holds the last `glBegin`/`glEnd` batch
   (`glstate->list`) and the `glBitmap` drawing (`bitmap_flush`), and those draws still test against the
   depth buffer. So:
   1. `Android::sendHeldDrawing()` (`:1339`) = gl4es' exported `gl4es_pre_swap()`
      (`src/gl/gl4es.c:1273-1283`): draws the held list and bitmaps and calls **no** real flush. Its only
      other work, gl4es' own main framebuffer, exists only when gl4es makes the EGL surfaces itself
      (`createMainFBO` is called only from `src/glx/glx.c:1490, 1585`, and `glx.c` is not built for
      Android: `src/CMakeLists.txt:142-170`).
   2. The real `glInvalidateFramebuffer(depth, stencil)` (OpenGL ES 3.0; skipped if absent), `:1340`; the
      colour picture is kept. A hint that changes no picture; the depth and stencil of an eye are never
      written to memory.
   3. Snapshot (tests only): the real `glReadPixels`, pack alignment put back (`:1353`).
   4. gl4es' `glFlush()` (`:1362`): nothing is left in gl4es; the real flush sends the eye to the GPU.

   Measured on Linux (`gl4es_context_check own`, which hands gl4es recording wrappers for the real
   `glDrawArrays`, `glDrawElements`, `glInvalidateFramebuffer`, `glFlush`): the real calls from `glBegin`
   on are `PDIF` (P = the test calls `gl4es_pre_swap`, D = the quad's draw, I = invalidate, F = flush) at
   both VR starts: gl4es held the quad until `gl4es_pre_swap`, drew it before the invalidation, and no
   flush came before it. The old order (gl4es' `glFlush`, then invalidate) records `PDFIF`: a real flush
   before the invalidation (negative control, run once, not kept). Without step 1 the quad is missing
   (`noflush`: centre pixel = clear colour). FreeCAD draws with `glBegin` in 17 files and Coin draws text
   and markers with `glBitmap` (`gl-audit.md` section 3). Coin's own `glFlush` calls are only in nodes
   that render to textures or shadows (`SoSceneTexture2`, `SoSceneTextureCubeMap`, `SoShadowGroup`,
   `SoGLSLShaderObject`, `CoinOffscreenGLCanvas`), not in a normal scene's drawing.
6. The picture is detached (real call) and gl4es' previous framebuffer bound again.

### 2.6 Real see-through (passthrough)

Meta's runtime offers its own apps only an opaque blend; see-through is the `XR_FB_passthrough` layer
under the pictures. The module (`xr_view.cpp`: `createPassthrough`, `showRoom`, `dropPassthrough`,
`passthroughChanged`, `endFrame`):
- enables `XR_FB_passthrough` when the runtime lists it, and makes the passthrough feature and a
  reconstruction layer (`XR_PASSTHROUGH_LAYER_PURPOSE_RECONSTRUCTION_FB`) **paused** at session start
  (cameras off);
- at each frame with pictures, when Python's background alpha is under 1: starts / resumes them,
  submits the passthrough layer first, then the pictures with `BLEND_TEXTURE_SOURCE_ALPHA`
  (premultiplied: no `UNPREMULTIPLIED_ALPHA` bit), the eyes cleared to (0, 0, 0, 0) where nothing is
  drawn; when alpha is 1 again, pauses them (log lines "passthrough on: ..." / "passthrough paused");
- reports it to Python: `info()["passthrough"]` (True while the room can show; `info()["blend"]` is
  "alpha" then too, as before);
- gives passthrough up for the rest of the session when the runtime refuses to start it, or sends
  `XR_TYPE_EVENT_DATA_PASSTHROUGH_STATE_CHANGED_FB` with `NON_RECOVERABLE_ERROR` (one log line
  "passthrough off for this VR session: ..."): the pictures are opaque again (or the runtime's own
  `ALPHA_BLEND`, if it offers one) and `info()["passthrough"]` says False; `REINIT_REQUIRED` makes the
  feature and layer again; a recoverable error and its end are only logged;
- prefers the layer over the runtime's `ALPHA_BLEND` when both exist: the layer lets the cameras be
  paused whenever the room is not wanted (battery, GPU time).

Python (2026-12-15, Luca: "the keying option is there, but there is no pass-through option"):
**Passthrough** is its own switch (`vr_settings.passthrough()`, on by default; the ≡ menu's first VR row
and the VR page's YOUR ROOM, only while `info()["passthrough"]`); while it shows, the void's alpha is 0
(`vr_settings_core.void`) and the skybox and floor grid are hidden. Keying and passthrough exclude each
other. Before, the only way was a black green-screen key (`void`'s old rule), which is gone.
`vr_view.Context.follow_headset` reads `info()` every 36 frames, so a passthrough the headset gave up
is noticed (VR's message line says so). Coin writes alpha with the colour's blend factors, so
see-through things let somewhat more of the room through than exact "over" compositing would
(`docs/fission180/vr-view.md`, known limits).

The PC behaviour is unchanged (Virtual Desktop keys out the colour; `ALPHA_BLEND` runtimes report
`info()["passthrough"]` True and get the same switch).

### 2.7 Controllers and hands

The PC binds `/interaction_profiles/oculus/touch_controller` (every control) and
`/interaction_profiles/khr/simple_controller`. On Android the same Touch bindings are also suggested for
`/interaction_profiles/facebook/touch_controller_pro` (Quest Pro) and
`/interaction_profiles/meta/touch_controller_plus` (Quest 3 / 3S) when the runtime offers their
extensions (`xr_view.cpp:737-776`). Both profiles' paths are supersets of the Touch profile's, read in
the OpenXR spec sources (`OpenXR-Docs/specification/sources/chapters/extensions/meta/meta_touch_controller_plus.adoc`,
`.../fb/fb_touch_controller_pro.adoc`, via raw.githubusercontent.com): every path the module binds
(x/y/a/b click and touch, menu, squeeze, trigger value and touch, thumbstick, its click and touch,
thumbrest touch, grip and aim pose, haptic) is listed for both. A refused profile is named in the start
message, and the Touch profile still works (Meta maps newer controllers onto it). Hand tracking:
`XR_EXT_hand_tracking`, unchanged.

### 2.8 Pause and resume

On the PC, `STOPPING` ends VR ("the headset ended the VR view"). On the Quest it means "the app was
paused" (headset off, Meta's menu): the module ends the session, pauses passthrough and keeps going;
`READY` begins it again (existing code), and meanwhile `wait()` returns "running, no frame", which
`vr_view.py` already handles (20 ms polls). Only `EXITING` / `LOSS_PENDING` end VR (`Session::handleEvents`).
This matches Meta's own framework and the OpenXR spec as read by the Qt-on-Quest report
(`qt-on-quest.md` section 3.4, item 1).

`EXITING` (the runtime asks the app to quit: Quit from Meta's menu) has its own flag: the module's
`exit_asked()` says so after the session ended, until the next `start()` (`VrView::exitAsked`), and
the Quest's message is "the Quest asked Fission 180 to quit". Quest mode then keeps the work and
ends Fission instead of starting VR again (`quest-mode.md` section 16). On the PC the message is
unchanged and nothing reads the flag (there `STOPPING` ends VR first). For a first run's diagnosis,
Android's log (tag Fission180) also gets one line per session state ("VR session state: FOCUSED"),
the controllers' profile in use for each hand when the runtime says it changed, each recentre
(`REFERENCE_SPACE_CHANGE_PENDING`) and each count of lost events; nothing else changes with them.

## 3. The PC is unchanged: evidence

Checked again after the verifier's fixes (section 9), against a copy of the module taken before them:

- **Token for token.** `g++ -std=c++17 -E -P` of `xr_view.cpp` and `module.cpp`, before and after, for
  Linux with GLX (`-DFISSION180_XR_XLIB`), Linux without GLX, and Windows (`-D_WIN32 -DCOIN_NOT_DLL`,
  empty `windows.h` / `unknwn.h` stand-ins): identical after dropping blank lines (`xr_view.cpp`
  56,370 / 51,327 / 52,476 non-blank lines for GLX / no GLX / Windows; `module.cpp` 25,057 each). The
  new `xr_format.h` is included only inside `xr_android.h`'s Android block. The only `CMakeLists.txt`
  changes outside the Android branch are `AND NOT ANDROID` / `OR ANDROID` terms, false on a PC.
- **The same compiled code.** The Linux objects the VR check builds (RelWithDebInfo, the AppImage's
  Coin), from the old and the new sources, are byte-identical after `objcopy --strip-debug`
  (`xr_view.cpp.o` 111,088 bytes, `module.cpp.o` 29,960); unstripped they differ only in debug
  information (the Android lines above move the PC lines' numbers).
- **`tools/fission180/xr_check.sh`, all four parts, on the changed code** (Linux, xvfb, Monado's
  simulated headset; sandbox: 4 shared x86_64 cores, Mesa llvmpipe; 2 min 26 s): 1. vector maths
  "passed: 0 failure(s)"; 2. the module built; 3a. the module API 37 PASS, `xr_api.json` passed; 3b. the
  VR view 244 PASS, `vr.json` passed; 4. Quest mode "fake: 83 checks, 0 failed"; "xr_check: passed".
  Output: `.fission180-cache/quest-native/fission180xr-android/xr-check/`.

## 4. Building for the Quest

`src/Mod/Fission180XR/tests/android_check.sh [OUT]` (default `.fission180-cache/quest-native/fission180xr-android`):
standalone CMake build with NDK r26b (`tools/fission180/android/deps/common.sh`: arm64-v8a, API 29,
c++_shared), JOBS 2. It first builds and runs `tests/test_xr_format.cpp` on this machine. Inputs
(environment overrides in the script's header; prefix = `.fission180-cache/android/prefix/arm64-v8a`):

| Input | Used here |
|-|-|
| gl4es + `f180_gl_names.h` | the prefix's package `lib/cmake/Fission180GL4ES` (`tools/fission180/android/deps/coin-gl4es`): `lib/libgl4es_f180.so`, `include/f180_gl_names.h`, `include/gl4es/`, found by the module's `find_package`. W1's spike tree only when `F180_GL4ES_DIR` and `F180_GL_NAMES_H` are set (then W1's Coin too) |
| Coin (gl4es-named) | the prefix's Coin 4.0.9, found with `find_package(Coin)` (`lib/cmake/Coin-4.0.9`), as FreeCAD's Android build finds it; `F180_COIN_PREFIX` names another |
| OpenXR loader | Khronos 1.1.49 AAR, `.fission180-cache/quest-spike/build/android/openxr/lib/libopenxr_loader.so` (the prefix has none yet) |
| Qt | 6.8.3 for Android + host, `.fission180-cache/android/qt/6.8.3/{android_arm64_v8a,gcc_64}` (`Qt6_DIR`, `QT_HOST_PATH`) |
| Python | the prefix's CPython 3.11 for Android (`tools/fission180/android/deps/python`): `include/python3.11`, `lib/libpython3.11.so` with SONAME `libpython3.11.so` (`llvm-readelf -d`). Not Chaquopy's: that is only the script's fallback when the prefix has no Python (sha256 `b9265128…81a1`, `dependencies.md` 1.1). The module uses only Python's stable ABI (`Py_LIMITED_API` 3.11). |

Result (measured, built against the prefix): `Fission180XR.so`, ELF AArch64, Android note API 29 /
NDK r26b 10909125, 1,181,544 bytes (136,776 stripped with the NDK's `llvm-strip`). NEEDED:
`libopenxr_loader.so libgl4es_f180.so libEGL.so liblog.so libQt6Core_arm64-v8a.so libCoin.so
libpython3.11.so libm.so libc++_shared.so libdl.so libc.so` (all names, no build-machine path; no
`libGLU_f180.so`). The compile lines carry the prefix's `-include …/f180_gl_names.h -idirafter
…/include/gl4es`, `-DF180_GL4ES` (from the package) and `-DQT_NO_KEYWORDS`. Compiled with `-Wall
-Wextra` (the build's own three compile lines plus `-fsyntax-only`): no warnings in the module's code
apart from OpenXR's usual `{XR_TYPE_...}` initialisers (`-Wmissing-field-initializers`: 57 in
`xr_view.cpp`, 1 in `xr_android.cpp`, as on the PC).

In FreeCAD's own build (W3, `tools/fission180/android/freecad/build.sh`, which today passes
`-DBUILD_FISSION180_XR=OFF`): `src/Mod/CMakeLists.txt:39` adds the module with `BUILD_FISSION180_XR`
(and `BUILD_GUI`). gl4es is found by the package (the script already has the prefix in
`CMAKE_PREFIX_PATH` and gives `Fission180GL4ES-OpenGL.cmake` to `-C`); its global flags and the
package's target both force-include the same header (include guard: harmless). Pass
`F180_OPENXR_ANDROID` (the prefix has no OpenXR loader yet). Coin and Qt come from FreeCAD's targets;
`QT_NO_KEYWORDS` is FreeCAD's own already; `Python3_LIBRARIES` (the prefix's libpython, with its SONAME)
is linked on Android too, so NEEDED says `libpython3.11.so`.

## 5. Checks run here

| Check | Command | Result |
|-|-|-|
| Android build + gate, against the prefix | `JOBS=2 src/Mod/Fission180XR/tests/android_check.sh` | passed: "gl4es from the prefix's package Fission180GL4ES", "Python from the prefix (W2)", format choice "passed: 0 failure(s)", AArch64, "no plain gl*/glX*/glu* imports; 12 gl4es (f180_) imports", no path in NEEDED, `PyInit_Fission180XR` exported, every NEEDED shipped or an NDK system library |
| Picture format choice | `tests/test_xr_format.cpp` (g++ `-Wall -Wextra -Werror`) | 9 PASS, among them "sRGB first, no RGBA8-class, no write control -> 0x8c43, encoding off no" and "nothing drawable -> 0x0" |
| Gate catches a bad library | `cmake -DNM=… -DLIBRARY=<W1 desktop Coin> -P android_gl_gate.cmake` | fails, lists the plain imports |
| Stray GL call | NDK clang, `glEnable` without the rename header, `--no-undefined`, no GLES linked | `undefined symbol: glEnable` (first version; not repeated) |
| Context design + end-of-eye order | `tests/gl4es_context_check.cpp` modes `stale`, `noflush`, `own` (Linux, Mesa EGL, W1's Linux gl4es) | stale state shown; lost batch shown; own context: both starts correct, real calls `PDIF` at both (old order: `PDFIF`, caught) |
| PC preprocessed source | `g++ -E -P` before / after, Linux GLX, no GLX, Windows | identical |
| PC compiled code | Linux objects of the old and new sources, `objcopy --strip-debug`, `cmp` | identical |
| PC VR | `tools/fission180/xr_check.sh` | see section 3 |

## 6. What only the headset can confirm

- Qt's `QAndroidApplication::context()` is the activity in Fission's `QtActivity`, and
  `xrInitializeLoaderKHR` succeeds with it inside the Qt app (the start message says otherwise).
- Meta's runtime accepts VR's own context (Qt's config, or the ES3 / RGBA8 / pbuffer fallback).
- `GL_EXT_sRGB_write_control` on the Quest's Adreno: logcat "eye picture format: sRGB (encoding off)
  (0x8c43); the runtime offers …; GL_EXT_sRGB_write_control yes" means the PC's colours. Any other line
  (RGBA8, RGB10_A2, sRGB with the encoding on): compare the colours with the PC's, since the runtime reads
  those as linear (OpenXR specification) and they may come out lighter; whether Meta's runtime does so
  for RGBA8 was not checked here.
- Passthrough: the room shows at the start (on by default), ≡ > Passthrough switches it, the cameras
  stop when it is off (logcat "passthrough paused"); needs `com.oculus.feature.PASSTHROUGH` in the
  manifest (it is there: else logged "passthrough refused"). Steps: `work-test.md`, Quest 3.
- Touch Plus / Pro profiles accepted (else listed in the start message) and every button / touch read.
- Hand tracking joints (needs the manifest entries below).
- Headset off and on again: VR pauses and comes back without a restart. Note: Qt stops running timers
  from `onPause` (`qt-on-quest.md` 3.1), so the `STOPPING` event is only read once the app resumes;
  whether Meta's runtime tolerates that delay is open (the XR-thread design in `qt-on-quest.md` 3.4
  would remove it).
- Cost per frame of the four `eglMakeCurrent`, the two `glFlush` (one per eye) and the gain of the depth
  invalidation, now made before any flush (W7: logcat timing and the GPU's memory traffic on the
  headset; nothing here has a tile GPU).
- Logcat (`adb logcat -s Fission180`): "VR's OpenGL ES context: …", "eye picture format: …", "VR session
  started on …".

## 7. What the app shell (W4b) and the FreeCAD build (W3) must provide

- `QtActivity` (or a subclass): the module needs Qt's activity (2.1).
- Manifest, besides Qt's and Meta's VR entries (`tools/fission180/quest_spike/android/AndroidManifest.xml`
  has W1's): the OpenXR loader's permissions and `<queries>` (as W1's manifest);
  `<uses-feature android:name="com.oculus.feature.PASSTHROUGH" android:required="false"/>`; for hand
  tracking `<uses-feature android:name="oculus.software.handtracking" android:required="false"/>` and
  `<uses-permission android:name="com.oculus.permission.HAND_TRACKING"/>` (Meta's documented entries;
  not read from Meta's site here, its host is not reachable: a guess to confirm).
- In the APK: `libopenxr_loader.so` (Khronos 1.1.49), `libgl4es_f180.so`, the gl4es-named `libCoin.so`,
  Qt Core, `libpython3.11.so`, `libc++_shared.so`, and `Fission180XR.so` where Python imports it.
- **gl4es keeps ONE picture of the GL state for the whole process, so VR's context must be the only one
  Coin ever draws in through gl4es.** Any Coin drawing through gl4es (Coin, FreeCAD's own GL calls,
  pivy) in another EGL context, at any time, before VR's first start, while VR runs, or after VR
  stopped (and so before its next start), puts gl4es' picture out of step with VR's context, and VR then
  draws wrongly (switches and bindings skipped: the `stale` test of 2.3). The module cannot repair that:
  its `GlScope` only makes VR's context current. So on the Quest nothing else may draw Coin at all; the
  plan lists what to switch off (`docs/superpowers/plans/2026-12-14-quest-native.md` section 2b: the
  desktop 3D view's painting, FreeCAD's save thumbnail, Neon's self-test context, the report view's GL
  widget). Qt's own OpenGL (its widgets and Quick) does not go through gl4es and does not count. Also,
  nothing else may start gl4es: the module starts it on VR's context (`initialize_gl4es` runs only
  once per process).
- gl4es settings (`LIBGL_*`) must be in the environment before the first VR start (gl4es reads them in
  `initialize_gl4es`).

## 8. Found on the way

- **W1's test app has the flush bug of 2.5**: `tools/fission180/quest_spike/src/xr_app.cpp` `renderEye`
  reads back / detaches with real calls right after Coin draws, with no gl4es flush. Its four designs
  passed, but text and `glBegin` drawing can lose their last batch. The fix there is the end of the eye
  of 2.5 step 5 (`gl4es_pre_swap()`, then any invalidation, then `glFlush()`); W1's file, not changed here.
- **The RGBA8 fallback's colours** (2.5 step 3): by the OpenXR specification the runtime reads a
  non-sRGB picture as linear, so Coin's display colours in RGBA8 may show lighter than in sRGB with the
  encoding off. The PC has the same fallback (it is only used when a runtime offers no sRGB format).
- ~~The Quest-only `XR_KHR_android_thread_settings` (telling the runtime which thread draws) was left out.~~
  In since 0.1.0-beta.7.1, with the headset's speed levels: section 10.

## 9. The verifier's findings (2026-12-14) and what was done

| Finding | Done | Evidence |
|-|-|-|
| CMake expected a gl4es source tree; the prefix installs a package | `find_package(Fission180GL4ES 1.0 CONFIG)` and its target `Fission180::gl4es` by default; W1's tree with `F180_GL4ES_DIR` + `F180_GL_NAMES_H` (both, or an error); the prefix's own `f180_gl_names.h`; the module's unused `F180_GL4ES` definition removed; `QT_NO_KEYWORDS` (2.4) | `android_check.sh` passed with the package and with the spike tree; one variable only: "set both F180_GL4ES_DIR and F180_GL_NAMES_H, or neither"; no package on the search path: "no gl4es. Put the Android prefix … in CMAKE_PREFIX_PATH, or set …" |
| Depth / stencil invalidated after gl4es' flush (a real `glFlush`), too late for a tile GPU | gl4es' held drawing sent without a flush (`gl4es_pre_swap`), then the invalidation, then gl4es' flush; order explained in `renderEye` (2.5 step 5). Not "right after Coin's render": gl4es' held draws still need the depth buffer | `gl4es_context_check own`: real calls `PDIF` at both starts; the old order records `PDFIF` |
| An odd format list left `formats[0]`: sRGB without write control (washed out, `GL_INVALID_ENUM`) or a depth format | `xr_format.h`: sRGB only with write control, else RGBA8 / RGB10_A2, else sRGB with the encoding on (no disable call), else VR does not start; logged with `[Fission 180]` and named in the start message (2.5 step 3) | `tests/test_xr_format.cpp`: 9 PASS |
| Section 7: the one-state rule was worded as "before VR starts" only | Section 7 (and 2.3, "In plain words"): any Coin drawing through gl4es in another context at any time, before, during or after VR | this document |
| Build against the prefix's Python, gl4es and Coin; gate; PC unchanged | built and gated against the prefix (section 4); PC: preprocessed source and stripped objects identical, `xr_check.sh` passed (section 3) | sections 3, 4, 5 |

## 10. How fast the headset runs Fission (2026-12-29)

Before, Fission asked the Quest for nothing: it ran at the levels an app gets that says nothing, and
the runtime did not know which of its threads the pictures wait for. The module now offers two calls
(`Fission180XR.performance`, `Fission180XR.declare_thread`; both False on the PC), and Python decides
(`fission180/vr_speed.py`), so a patch release can change the choice without a new build:

| What | When | How |
|-|-|-|
| the thread that draws (Qt's and Python's own) is "main" and "renderer" | VR starts | `XR_KHR_android_thread_settings` |
| the processor at the level it can hold (`SUSTAINED_HIGH`) | VR starts | `XR_EXT_performance_settings` |
| the processor faster still (`BOOST`) | while Fission computes (`busy.py`), and 0.6 s after | the same |
| one processor level more, one of the graphics chip less (Quest 3, 3S) | always | the manifest: `com.oculus.trade_cpu_for_gpu_amount` -1 |

What was asked is told again whenever the headset begins the session anew (put back on, back from
Meta's menu). The start message says whether the runtime has both ("speed levels", "thread kinds").

Where the numbers come from: Meta's pages "CPU and GPU levels" and "Boosting CPU and GPU levels", read
through a web search's excerpts only (Meta's site cannot be reached from here): Quest 3 and 3S level 4
is 1.92 GHz, 5 is 2.05 GHz, 6 is 2.36 GHz; a boost lasts at most 45 seconds and a fifth of the time, and
is refused when the headset is hot or saves its battery. Dual-core mode (`com.oculus.dualcorecpuset`)
is for the Quest 2 and Pro only and takes cores away: not used, FreeCAD meshes on several.

**Not measured**: none of this can be tried without a headset. What to look at there: the seconds a big
design takes to open and to recompute, the late pictures of the status line with a long menu open, the
heat after half an hour.

## 11. The picture kept moving while Fission computes (2026-12-29)

Fission's Python, Qt and VR share one thread. While it computed, nobody sent the headset pictures: the
last one stood still and turned with the head, which makes people feel sick. Now the module has a
second thread (`Fission180VR`) that sleeps and takes over when Fission's thread stays away.

**What it does.** Every call into the module is a turn (`xr_turn.h`). When none has come for about three
headset frames (40 to 100 ms; longer for a Fission that is always slow), the thread takes the turn, ends a
frame Fission had begun, and shows the last picture from where the head is now, at the headset's own
rate. The next call of Fission's gets the turn back after one frame at most. The thread also answers the
headset taken off, put on again and Quit, so `STOPPING` no longer waits for Fission (or for Qt's timers,
section 6). It has no Python, no Coin and no gl4es: it draws with the real OpenGL ES 3 only.

**How the picture stays right.** The picture's depth is kept too (a depth texture per eye in place of the
depth buffer), so the picture is a surface in the room, not a card (`xr_still.cpp`, `xr_still_math.h`):
cells of 8 x 8 pixels, split where the distance jumps; behind an edge comes what was seen beside it,
beyond the picture's rim its last colours, blurred and dimmed (with passthrough: the room). Panels,
handles and the design are told apart by their depth bands (`vr_room_core.UI_DEPTH`,
`vr_scene_core.ON_TOP_RANGE`; a unit test holds the numbers together). After half a second a small ring
turns quietly below the middle of the view.

**OpenGL.** OpenXR wants its pictures drawn in the context the session was made with, and a context is
current in one thread at a time: it is handed over with the turn. On the Quest it is the module's own
(2.3): nothing else can take it. On a PC it is Python's: `vr_view._call` takes the turn first (`hold()`,
`let_go()`) and never leaves the context current between two calls. Every OpenGL state the thread touches
is put back (`Gl3::StateKeeper`).

**A frame that was taken.** `render()` of a frame the thread has ended begins a fresh one and shows
Python's room in it: a Fission that is always slower than the thread's patience still shows what is new.

**When it goes wrong.** Any failure ends the thread's work for this session, with one log line ("the
picture is not kept moving while Fission computes: ..."); VR goes on as it was before. A crash cannot be
caught: a small file (`vr-keep-moving-tried` in Fission's settings folder) is there while it is tried
for the first time after a start. Found at the next start, it stays off for that version, and VR says so
once. The switch is on the VR page (≡ > VR): on by default on the Quest, off on a PC (Virtual Desktop
and SteamVR turn the picture themselves).

**While the thread has the turn, what the code does when** (read again 2026-12-29; `xr_view.cpp`,
`keepOneFrame`, `handleEvents`):

| moment | what happens |
|-|-|
| the headset is taken off | the thread ends its frame, hears `STOPPING` before the next one, ends the session at once and pauses passthrough; then it only asks for events, 10 times a second, and draws nothing |
| it is put on again | the thread hears `READY`, begins the session, tells the speed levels and thread kinds again and goes on with the kept picture; Fission's next call gets the turn as always |
| the system menu is opened | the session stays running (`VISIBLE`): the kept picture goes on under the menu; where the runtime says "do not draw" (`shouldRender` false) frames without pictures are sent |
| Fission is left and come back to | as taken off and put on; a paused Fission that calls nothing any more is looked after by the thread too, after half a second |
| Quit from the menu (`EXITING`) | the thread stops; Fission's next call, `wait()` or `render()`, says that VR ended and `exit_asked()` that it was Quit, so Quest mode saves and ends. That call comes only when the computation is over: if the Quest ends the app before, the recovery copy is what is left |
| VR is ended in Fission | `stop()` waits for the thread's frame (one at most), the thread puts OpenGL's state back and lets go of the context, then the session is destroyed |
| the battery saver | nothing of its own: the thread sends a frame when `xrWaitFrame` says so, so a lower rate is kept to, and its patience (three frames) grows with the frame's length; the runtime's messages about speed levels are not read |
| `xrWaitFrame`, `xrEndFrame` or a picture is refused | the thread stops for this session, a begun frame is ended with the last picture, one log line; VR goes on without it. If the fault stays, Fission's own next call meets it and ends VR with a message |
| `xrBeginFrame` is refused | VR ends with a message at Fission's next call, whoever had the turn: after a frame that was waited for and not begun the next `xrWaitFrame` may never return |
| the session or the runtime is lost | the event (`LOSS_PENDING`) stops the thread, and Fission's next call ends VR with a message; a call that answers `XR_ERROR_SESSION_LOST` first counts as refused, as above |

Only the headset shows how long the Quest waits after Quit, and whether `xrWaitFrame` holds a thread
back while the headset is off.

**What it costs** (the Quest's pictures at 1680 x 1760, 72 a second; computed, not measured):

| | |
|-|-|
| memory, always | 24 MB: two depth textures |
| memory, while it shows pictures and 5 s after | 40 MB more: copies of the two pictures, one depth buffer, the surfaces |
| the depth written to memory | at most 1.7 GB/s (24 MB a picture), less with the chip's compression: 2 to 3 % of what the Quest 3's memory can carry, an estimated 0.2 to 0.3 ms of the graphics chip per picture |
| processor, while nothing computes | one lock per call; the thread sleeps |

**What still stands still**: the picture while Coin draws in `render()` (the first drawing after a big
recompute), because Coin has the context then.

**Checks**: `tools/fission180/xr_check.sh` stages 1 and 3c: `tests/test_xr_turn.cpp` (also under
ThreadSanitizer), `tests/test_xr_still.cpp`, `tests/still_check.cpp` (the kept picture against a made-up
room's true one, OpenGL ES 3), `tests/keeper_check.cpp` (Monado: every frame the thread submits),
`Fission180Tests/gui/vr_keep_gui.py` (the whole app).

**To look at on the headset**: a long recompute with the head moving (calm? the edges of the view? the
ring?), passthrough during it, the headset taken off during it, the late pictures of the status line
with the switch on and off ("N moved on while Fission computed"), logcat for "not kept moving".
