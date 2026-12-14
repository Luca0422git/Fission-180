# Fission 180's VR module on the Quest (W4a, `fission180xr-android`)

Status 2026-12-14, branch `experimental-vr`: **the module builds for the Quest and passes every check that
can run here; the PC version is unchanged (proved token for token) and its full VR check passes.** The
headset itself has not run it: that needs the Fission APK (W3 + W4b) and Luca's Quest. Plan:
`docs/superpowers/plans/2026-12-14-quest-native.md`. Graphics model: `gl4es-proof.md` (W1).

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
- What only the headset can answer is listed in section 6.

## 1. What changed

Only `src/Mod/Fission180XR/` and this document. No FreeCAD file, so no `FISSION180:` core-patch entry.

| File | Change |
|-|-|
| `xr_platform.h` | an Android branch first (`#if defined(__ANDROID__)`): `jni.h`, EGL, gl4es' `GL/gl.h` and `gl4esinit.h`, `XR_USE_PLATFORM_ANDROID` + `XR_USE_GRAPHICS_API_OPENGL_ES` (line 9) |
| `xr_android.h`, `xr_android.cpp` (new, Android only) | the JavaVM and activity from Qt and Khronos' loader start; VR's own OpenGL ES context (`startGl`, `GlScope`); the real OpenGL ES functions (`RealGles`, from W1's `f180_gles.h`); gl4es' start; Coin's cache context; logcat |
| `xr_view.cpp` | Android-only blocks: loader start, Android instance, extensions, GLES binding, swapchain format and image type, depth attached once through gl4es, real attach / sRGB off / gl4es flush / depth invalidation / real read-back per eye, passthrough, Touch Pro / Plus profiles, pause instead of end, `info()["blend"]`, GL context scope around every call that needs it |
| `CMakeLists.txt` | an `if(ANDROID)` branch (Khronos' Android loader, gl4es names model, EGL + log, Qt 6 Core, Python linked by name); the desktop branch unchanged; the GLX check skips Android |
| `android_gl_gate.cmake` (new) | the GL-symbol gate, run after every Android link (fails the build on a plain `gl*`/`glX*`/`glu*` import) |
| `tests/android_check.sh` (new) | builds the module standalone for the Quest and checks it (section 4) |
| `tests/gl4es_context_check.cpp` (new) | a Linux check of the two gl4es facts the Android design rests on (sections 2.3, 2.5) |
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
and before any other OpenXR call, also from `probe()` (`xr_view.cpp:311`, `:1631`). Cost: the module
links Qt 6 Core on Android (FreeCAD's build has the `Qt6::Core` target anyway).

### 2.2 OpenXR on Android

- Instance: `XR_KHR_opengl_es_enable` and `XR_KHR_android_create_instance` required; `XR_FB_passthrough`,
  `XR_FB_touch_controller_pro`, `XR_META_touch_controller_plus` enabled when offered; hand tracking and
  local floor as on the PC. `XrInstanceCreateInfoAndroidKHR` (VM + activity) chained (`xr_view.cpp:392`).
- Session: `xrGetOpenGLESGraphicsRequirementsKHR` asked first (the spec requires it), then
  `XrGraphicsBindingOpenGLESAndroidKHR` with VR's own display / config / context (`xr_view.cpp:448`).
- Khronos' Android loader 1.1.49 from Maven Central (the AAR W1 uses, sha256
  `9a731db8…f0cd` pinned in `tools/fission180/quest_spike/build_apk.sh`); headers from
  `src/3rdParty/OpenXR-SDK/include` (also 1.1.49).

### 2.3 VR's own OpenGL ES context (a decision; differs from the brief's wording)

The brief said: use the current EGL context (Python's `QOpenGLContext` from `fission180/vr_view.py`) and
start gl4es on it. **That breaks at the second VR start**, so the module makes **one EGL context of its
own for the whole app**, at the first start, from the display (and, when it can make OpenGL ES 3
pbuffer contexts, the configuration) of the context Python made current (`xr_android.cpp:217-326`).
It is not shared with Python's (nothing needs sharing: Python never calls GL in VR). OpenXR gets this
context; gl4es starts on it once; every module call that draws or talks to OpenXR's GL side
(`start`, `wait`, `render`, `stop`) runs in a `GlScope` that makes it current and puts Python's back
(`xr_android.cpp:367` on, `xr_view.cpp:1691, 1715, 1730, 1774`).

Why: gl4es keeps **one** picture of the GL state for the whole process unless it makes the contexts
itself (`gl-audit.md` section 8 rule 2, `gl4es/src/gl/glstate.c:13`), and Python makes a **new**
`QOpenGLContext` at every VR start and destroys it at the end (`vr_view.py:712`, `:817`). Measured here
(`tests/gl4es_context_check.cpp stale`, Mesa EGL + W1's gl4es): after a context change, gl4es'
`glEnable(GL_BLEND)` "gl4es says 1, the driver says 0": gl4es skipped the call because it believed
blending was already on. Every enable, binding and program would go wrong the same way after a restart
(and on the Quest a restart happens whenever VR is closed and opened again). With the module's own
context the same test passes across two VR starts with two different Python contexts
(`gl4es_context_check own`: both pictures correct, Python's context current again after each).

Coin's cache context: on Android the first start's is kept (`xr_android.cpp:358`, `xr_view.cpp:1692`):
the same GL context, so Coin's display lists and buffers stay valid across starts and those of freed
nodes are deleted at the next drawing instead of piling up under a forgotten id.

Cost: two `eglMakeCurrent` per call, four per frame (`wait` + `render`). Not measurable here; to measure
on the headset (section 6). If it shows, `wait()` is the candidate to drop it (only its rare left-over
`xrEndFrame` needs GL).

### 2.4 The gl4es names model and the gate

As W1 proved: every file of the module is compiled with `-include f180_gl_names.h -idirafter
<gl4es>/include` and linked to `libgl4es_f180.so` (`CMakeLists.txt` lines 26-68); lookups by name go
to `gl4es_GetProcAddress` only (`xr_view.cpp:123`, the framebuffer functions; all ten are in gl4es'
`glesfuncs.inc` by their plain names); the few real OpenGL ES calls come from Android's GLES library
opened privately (`RTLD_LOCAL`) plus `eglGetProcAddress` (`RealGles`, from W1's `f180_gles.cpp`).

Deliberately **not** linked: `libGLESv2` / `libGLESv3` (the brief listed GLESv3). Unlinked, a plain GL
call that slipped through is a **link error** (the NDK links with `--no-undefined`), before the gate
even runs. Proved: a test library calling `glEnable` without the rename header fails with
`ld.lld: error: undefined symbol: glEnable`.

The gate (`android_gl_gate.cmake`, run after every Android link): `llvm-nm -D --undefined-only` must
show no `gl[A-Z]*`, `glX*`, `glu[A-Z]*`. On the built module: "no plain GL imports, 12 gl4es (f180_)
imports". Proved to catch a bad library: on W1's desktop-GL Coin it fails and lists `glAccum, glAlphaFunc,
glBegin, …`.

### 2.5 Drawing an eye (`renderEye`, `xr_view.cpp:1242-1353`)

1. gl4es binds VR's framebuffer (made by gl4es at `createSwapchains`, with gl4es' depth / stencil
   buffer attached once there, `:654`; gl4es splits `GL_DEPTH_STENCIL_ATTACHMENT` into depth + stencil,
   `.fission180-cache/quest-spike/src/gl4es/src/gl/framebuffers.c:896-901`).
2. OpenXR's picture is attached with the **real** `glFramebufferTexture2D` (`:1253`): through gl4es it
   would be swapped for an empty texture (W1's trap).
3. sRGB swapchain only when `GL_EXT_sRGB_write_control` exists, and then encoding off with the real
   `glDisable(GL_FRAMEBUFFER_SRGB_EXT)` (`:594`, `:1256`); otherwise RGBA8. Coin's colours are already
   display colours.
4. Completeness checked with the real call; Coin draws through gl4es.
5. **gl4es' `glFlush()` at the end of the eye** (`:1308`). gl4es holds immediate-mode geometry
   (`glBegin`/`glEnd`, `glstate->list.pending`) and `glBitmap` drawing (`bitmap_flush`) until a later call
   such as `glFlush` (`.fission180-cache/quest-spike/src/gl4es/src/gl/gl4es.c:1075-1083`). Without it the last batch is still in gl4es when
   the picture is read or detached with the real calls. Measured (`gl4es_context_check noflush`): the
   quad is missing (centre pixel = clear colour); with the flush (`own`) it is there. FreeCAD draws with
   `glBegin` in 17 files and Coin draws text and markers with `glBitmap` (`gl-audit.md` section 3).
6. Snapshot (tests only): the real `glReadPixels`, pack alignment put back (`:1321`).
7. `glInvalidateFramebuffer(depth, stencil)` (real, OpenGL ES 3.0; skipped if absent) (`:1332`): the
   Quest's tile GPU then never writes the depth values of an eye back to memory. A hint that changes no
   picture; saves memory bandwidth each eye.
8. The picture is detached (real call) and gl4es' previous framebuffer bound again.

### 2.6 Real see-through (passthrough)

Meta's runtime offers its own apps only an opaque blend; see-through is the `XR_FB_passthrough` layer
under the pictures. The module (`xr_view.cpp:852-935`, `:1391`):
- makes the passthrough feature and a reconstruction layer **paused** at session start (cameras off);
- at each frame with pictures, when Python's background alpha is under 1: starts / resumes them,
  submits the passthrough layer first, then the pictures with `BLEND_TEXTURE_SOURCE_ALPHA`; the clear
  colour is premultiplied as on the PC (alpha 0 = the room); when alpha is 1 again, pauses them;
- reports `info()["blend"] == "alpha"` when see-through is possible (`:1494`), so Python's existing rule
  (`vr_settings_core.void`, `vr_settings_core.py:153-161`: alpha 0 for a black key on an "alpha" runtime)
  works unchanged: **on the Quest the black background key shows the real room**;
- falls back to the PC way (the runtime's own `ALPHA_BLEND`, if it offers it) when passthrough is
  missing or refused; a start the runtime refuses is logged once and not retried.

The PC behaviour is unchanged (Virtual Desktop keys out the colour; `ALPHA_BLEND` runtimes as before).
**For every key colour to be see-through on the Quest** (not only black), Python's `void()` would need
one more rule; that is Python (W5), not this module (decision for the coordinator).

### 2.7 Controllers and hands

The PC binds `/interaction_profiles/oculus/touch_controller` (every control) and
`/interaction_profiles/khr/simple_controller`. On Android the same Touch bindings are also suggested for
`/interaction_profiles/facebook/touch_controller_pro` (Quest Pro) and
`/interaction_profiles/meta/touch_controller_plus` (Quest 3 / 3S) when the runtime offers their
extensions (`xr_view.cpp:717-756`). Both profiles' paths are supersets of the Touch profile's, read in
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
`vr_view.py` already handles (20 ms polls). Only `EXITING` / `LOSS_PENDING` end VR (`xr_view.cpp:1019-1032`).
This matches Meta's own framework and the OpenXR spec as read by the Qt-on-Quest report
(`qt-on-quest.md` section 3.4, item 1).

## 3. The PC is unchanged: evidence

- **Token for token.** `g++ -E -P` of `xr_view.cpp` and `module.cpp`, before and after, for Linux with
  GLX (`-DFISSION180_XR_XLIB`), Linux without GLX, and Windows (`-D_WIN32 -DCOIN_NOT_DLL`, empty
  `windows.h` / `unknwn.h` stand-ins): identical after dropping blank lines (56,370 / 52,476 / 51,327
  non-blank lines of `xr_view.cpp`; `module.cpp` byte-identical). The only `CMakeLists.txt` changes
  outside the Android branch are `AND NOT ANDROID` / `OR ANDROID` terms, false on a PC.
- **`tools/fission180/xr_check.sh`, all three parts, on the changed code** (Linux, xvfb, Monado's
  simulated headset; sandbox: 4 shared x86_64 cores, Mesa llvmpipe): 1. vector maths "passed: 0
  failure(s)"; 2. the module built; 3a. the module API 37 PASS, `xr_api.json` passed; 3b. the VR view 244
  PASS, `vr.json` passed; "xr_check: passed". Output: `.fission180-cache/quest-native/fission180xr-android/xr-check/`.

## 4. Building for the Quest

`src/Mod/Fission180XR/tests/android_check.sh [OUT]` (default `.fission180-cache/quest-native/fission180xr-android`):
standalone CMake build with NDK r26b (`tools/fission180/android/deps/common.sh`: arm64-v8a, API 29,
c++_shared), JOBS 2. Inputs (environment overrides in the script's header):

| Input | Used here |
|-|-|
| gl4es (`F180_GL_NAMES`) + `f180_gl_names.h` | W1's Android build, `.fission180-cache/quest-spike/build/android/{gl4es/src,f180_gl_names.h}` |
| Coin (gl4es-named) | W1's, `.fission180-cache/quest-spike/build/android/prefix` |
| OpenXR loader | Khronos 1.1.49 AAR, `.fission180-cache/quest-spike/build/android/openxr/lib/libopenxr_loader.so` |
| Qt | 6.8.3 for Android + host, `.fission180-cache/android/qt/6.8.3/{android_arm64_v8a,gcc_64}` (`Qt6_DIR`, `QT_HOST_PATH`) |
| Python | **No Python for Android is in the W2 prefix yet** (`tools/fission180/android/deps/` has no `python`). Built against **Chaquopy's `target-3.11.14-0-arm64-v8a.zip`** from Maven Central (sha256 `b9265128…81a1`, as `dependencies.md` 1.1; checked), headers and `libpython3.11.so` unpacked into their own folder. The module uses only Python's stable ABI (`Py_LIMITED_API` 3.11), so any 3.11 build fits. The script takes W2's install instead once it exists. |

Result (measured): `Fission180XR.so`, ELF AArch64, Android note API 29 / NDK r26b 10909125, 1,178,152
bytes (136,040 stripped). NEEDED: `libopenxr_loader.so libgl4es_f180.so libEGL.so liblog.so
libQt6Core_arm64-v8a.so libCoin.so libpython3.11.so libm.so libc++_shared.so libdl.so libc.so` (all
names, no build-machine path; Python linked with `-l` because Chaquopy's library has no SONAME,
`dependencies.md` 6.1). Compiled with `-Wall -Wextra`: no warnings in the module's code apart from
OpenXR's usual `{XR_TYPE_...}` initialisers (`-Wmissing-field-initializers`, as on the PC).

In FreeCAD's own build (W3): `src/Mod/CMakeLists.txt:39-40` adds the module with `BUILD_FISSION180_XR`;
pass `F180_GL4ES_DIR`, `F180_GL_NAMES_H`, `F180_OPENXR_ANDROID`; Coin and Qt come from FreeCAD's targets;
`Python3_LIBRARIES` is linked on Android too (mind the SONAME: `patchelf --set-soname` first, or `-l`).

## 5. Checks run here

| Check | Command | Result |
|-|-|-|
| Android build + gate | `src/Mod/Fission180XR/tests/android_check.sh` | passed: AArch64, "no plain gl*/glX*/glu* imports; 12 gl4es (f180_) imports", no path in NEEDED, `PyInit_Fission180XR` exported, every NEEDED shipped or an NDK system library |
| Gate catches a bad library | `cmake -DNM=… -DLIBRARY=<W1 desktop Coin> -P android_gl_gate.cmake` | fails, lists the plain imports |
| Stray GL call | NDK clang, `glEnable` without the rename header, `--no-undefined`, no GLES linked | `undefined symbol: glEnable` |
| Context design | `tests/gl4es_context_check.cpp` modes `stale`, `noflush`, `own` (Linux, Mesa EGL, W1's gl4es) | stale state shown; lost batch shown; own context: both starts correct |
| PC preprocessed source | `g++ -E -P` before / after, Linux GLX, no GLX, Windows | identical |
| PC VR | `tools/fission180/xr_check.sh` | all three parts passed |

## 6. What only the headset can confirm

- Qt's `QAndroidApplication::context()` is the activity in Fission's `QtActivity`, and
  `xrInitializeLoaderKHR` succeeds with it inside the Qt app (the start message says otherwise).
- Meta's runtime accepts VR's own context (Qt's config, or the ES3 / RGBA8 / pbuffer fallback).
- `GL_EXT_sRGB_write_control` on the Quest's Adreno (in the start message: "picture format sRGB
  (encoding off)" or "RGBA8"; colours must look as on the PC either way).
- Passthrough: the black background key shows the room; the cameras stop when it is switched off;
  needs `com.oculus.feature.PASSTHROUGH` in the manifest (else logged "passthrough refused").
- Touch Plus / Pro profiles accepted (else listed in the start message) and every button / touch read.
- Hand tracking joints (needs the manifest entries below).
- Headset off and on again: VR pauses and comes back without a restart. Note: Qt stops running timers
  from `onPause` (`qt-on-quest.md` 3.1), so the `STOPPING` event is only read once the app resumes;
  whether Meta's runtime tolerates that delay is open (the XR-thread design in `qt-on-quest.md` 3.4
  would remove it).
- Cost per frame of the four `eglMakeCurrent`, the two `glFlush` (one per eye) and the gain of the depth
  invalidation (W7: logcat timing on the headset).
- Logcat (`adb logcat -s Fission180`): "VR's OpenGL ES context: …", "VR session started on …".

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
- **Nothing else may start gl4es or draw through it on another context before VR starts**: the module
  starts it on VR's context (`initialize_gl4es` runs only once per process).
- gl4es settings (`LIBGL_*`) must be in the environment before the first VR start (gl4es reads them in
  `initialize_gl4es`).

## 8. Found on the way

- **W1's test app has the flush bug of 2.5**: `tools/fission180/quest_spike/src/xr_app.cpp` `renderEye`
  reads back / detaches with real calls right after Coin draws, with no gl4es flush. Its four designs
  passed, but text and `glBegin` drawing can lose their last batch. A one-line fix there (`glFlush()`
  after `drawEye`) is W1's file, not changed here.
- The Quest-only `XR_KHR_android_thread_settings` (telling the runtime which thread draws) was left out:
  Fission's drawing thread is also Qt's and Python's main thread, and what the runtime's priority change
  does to it can only be judged on the headset (W7).
