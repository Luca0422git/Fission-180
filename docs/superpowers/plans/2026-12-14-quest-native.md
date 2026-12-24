# Fission 180 fully native on the Quest: the program (branch `experimental-vr`)

Status: started 2026-12-14. Luca: "We're not just going to do the test. I don't care what it takes. Go full
native ... This thing has to be fast, efficient, and fully native. That means making sure that all of
Fission's code is as efficient as possible ... saving RAM, saving CPU resources, saving GPU resources ...
Make no mistakes." Background and the facts behind this plan: `docs/fission180/quest-native-study.md`.

Every agent working on this reads this file first. The coordinator (the main Claude session) owns git.

## 1. Target

One Android app (APK, arm64-v8a) for Quest 3 / 3S / Pro: the whole of Fission 180 (FreeCAD's core and the
modules Fission needs, OpenCASCADE, Coin, Qt, Python 3.11, PySide6, pivy, Fission's Python) running on the
headset, shown only in VR (no desktop window), with Meta's OpenXR runtime, real passthrough, the Quest
controllers and the same VR interface as the PC version (`fission180/vr_*.py`).

**Scope of the first version (Luca, 2026-12-14): a proper working modeling program.** Not in it:
Simulation, Manufacture, DWG, video export and similar extras. Every optimization also goes to the main
project (develop, the PC releases), in one batch with the other fixes once the APK is finished; nothing is
offered to outside projects (pivy included).

Graphics, first choice (to be proven by W1): Coin and FreeCAD keep their desktop OpenGL calls, translated to
OpenGL ES 3 by **gl4es**, linked statically. Fallbacks if W1 fails: Mesa Zink over Vulkan; porting Coin's
drawing to OpenGL ES / Vulkan.

## 2. What is already known (do not rediscover)

- Quest: Android on ARM, OpenGL ES 3.2 and Vulkan only, 8 GB shared memory, Snapdragon XR2 Gen 2.
- FreeCAD asks for OpenGL 2.0 compatibility profile with the old functions (`src/Gui/Application.cpp`,
  `src/Gui/StartupProcess.cpp`); 78 `glBegin` calls in 17 FreeCAD files plus 132 other legacy calls.
- gl4es (github.com/ptitSeb/gl4es) findings, 2026-12-14:
  - A texture gl4es did not create (OpenXR's swapchain images) is replaced by a new empty one when it is
    attached through gl4es' `glFramebufferTexture2D` (`gl4es_getTexture` creates a fresh entry). Attach
    the swapchain image with the **real** GLES function, on an FBO gl4es created and bound.
  - Built normally, gl4es also exports EGL functions; built with `NOEGL` it takes a "get proc address"
    callback (`set_getprocaddress`) and initialises against the current context (`initialize_gl4es`,
    with `NO_INIT_CONSTRUCTOR`).
  - On Android the system's libGLESv2 is already loaded and global: any GL name looked up at run time
    (Coin's `cc_glglue_getprocaddress` -> `dlsym(process)`) finds the system's function, not gl4es'.
    Hence: gl4es linked statically into the same shared library as Coin and the app, references bound at
    link time (`-Bsymbolic`), and a small Coin patch that asks `gl4es_GetProcAddress` first.
- Coin 4.0.9 has EGL glue and no Boost; FreeCAD 1.1.4's AppImage ships Coin 4.0.3.
- sRGB: GLES always encodes into an sRGB swapchain image; Coin's colours are already display colours.
  Switch encoding off with `GL_EXT_sRGB_write_control` (real GLES call) or the colours wash out.
- Fission's Python: 709 program files, 455,000 lines (`src/Mod/Fission180/fission180`), 1,265 test files.
  pivy is used by 82 files, numpy by 18. Child processes (`subprocess`, `QProcess`) in 9 files.
- PySide6 publishes official `android_aarch64` wheels for cp311 (6.9.1, 6.10.x) on download.qt.io.
- Toolchain: `tools/fission180/android/get_android_sdk.sh` (NDK r26b 26.1.10909125, build-tools 34.0.0,
  platform android-32, platform-tools) into `.fission180-cache/android/sdk`. r26b because Qt 6.8 and
  PySide6's Android builds use it: every library in the APK must share one libc++_shared.so.
- The session's network allows dl.google.com, download.qt.io and its mirror qt.mirror.constant.com
  (environment "Fission-180"), plus GitHub, PyPI, Maven Central, conda, npm and the other registries.
- Qt 6.8.3 for Android + host Qt + PySide6/shiboken6 6.8.3 Android wheels are fetched
  (`tools/fission180/android/deps/qt-pyside/build.sh` -> `.fission180-cache/android/qt/6.8.3/`, `wheels/`).
  Measured from their `.note.android.ident`: PySide6's libraries target **API 34** (Android 14), Qt's API 28,
  both NDK r26b. So the Fission APK's minSdkVersion is **34** (the Quest needs a Horizon OS built on
  Android 14); libraries we build stay at API 29 (they run on 34). The graphics spike APK can stay at 29.
- Submodules `src/3rdParty/GSL` and `src/3rdParty/OndselSolver` are checked out (FreeCAD's Gui and Assembly).
- Qt for Android's packaging (qt-cmake + androiddeployqt + Gradle) works here once platform android-34 is
  installed (AndroidX needs compileSdk >= 34); a probe Widgets app packed into an APK.
- From the verified dependency report: Python's `ssl` on the Quest finds NO CA certificates (Chaquopy's
  OpenSSL looks in /usr/local/ssl); ship a CA bundle (certifi's cacert.pem) and set SSL_CERT_FILE, or the
  AI features fail. The app shell sets PYTHONHOME / sys.path itself (no Chaquopy Gradle plugin). DWG
  import/export calls an outside converter program: not available on the Quest (say so in the UI).

## 2b. Must-dos found by wave 1 (verified reports), for whoever touches the area next

- **One GL context only** (gl-audit.md risk 2, qt-on-quest.md 5): gl4es has a single state. On the Quest
  only VR's context may draw Coin. Turn off on Android: the desktop 3D view's painting, FreeCAD's save
  thumbnail (`src/Gui/Thumbnail.cpp:99`, renders offscreen on EVERY save: set its preference off from
  quest_mode or patch it), the Neon self-test context (`neon_shader.py:141-147`, `neon_selfcheck.py:195-205`),
  the report view's GL widget (`report_ui.py:99-104`). Log `[Fission 180]` if Coin ever renders elsewhere.
- **VR frame cost** (efficiency/vr-frame.md, verification pending): field lookups by name from Python leak
  44 bytes each and cost ~30 us (11-113 per frame): cache them; laser picking searches every triangle twice
  per frame (43.6 ms on 123k triangles here): one pick per frame, bounding boxes first.
- **Startup** (efficiency/startup.md): ship precompiled .pyc (else +5.3 s, +34 MiB per start on a read-only
  install); do not run BIM/Draft workbench start-up code; Fission's own memory at start 422 -> 160 MiB measured
  with four fixes.
- **gl4es RAM** (gl-audit.md risk 3): a CPU copy of every buffer and display list (+128 MiB measured on a test
  scene); patch only with care (the copy is used inside gl4es: see the verifier's caveat there).
- **Sketch in VR** (gl-audit.md risk 4): SoDatumLabel textures rebuilt per frame per eye; icons via
  glDrawPixels; markers via glBitmap: cache.
- **Python ssl**: ship a CA bundle (above).
- **Native Python modules in the APK** (qt-on-quest.md, verifier's correction 5): Android installs from
  `lib/arm64-v8a/` only files named `lib*.so` for a non-debuggable APK; anything else (e.g. `QtCore.abi3.so`,
  `Part.so`) silently vanishes on the headset. Ship every extension module under a `lib*.so` name and link or
  load it under its Python name at start; test with a NON-debuggable release APK.
- **Qt keeps running in the background** with the manifest switch `android.app.background_running`
  (verifier's correction 1): consider it before building the separate XR thread for headset-off handling.
- **OCCT 7.8.1 for Android is built** (tools/fission180/android/deps/occt/build.sh, 34 toolkits = exactly
  FreeCAD's set, conda-forge's 16 patches + 2 small f180 ones, 65 MB stripped). The APK must ship
  `share/doc/opencascade/LICENSE_LGPL_21.txt` and `OCCT_LGPL_EXCEPTION.txt`; it does not need OCCT's
  resources. If golden models differ on the Quest, first suspect clang's fused multiply-add on aarch64
  (`-ffp-contract=on` by default): rebuild OCCT with `-ffp-contract=off` (~35 min).
- **Coin + gl4es + GLU for Android are installed** (deps/coin-gl4es: libgl4es_f180.so, libGLU_f180.so,
  libCoin.so, include/f180_gl_names.h, lib/cmake/Fission180GL4ES with targets Fission180::gl4es / ::GLU and
  an initial cache Fission180GL4ES-OpenGL.cmake for FreeCAD's SetupOpenGL). Use the PREFIX's
  f180_gl_names.h (it has a Qt pre-include block and the GLU renames). Known risk for FreeCAD's Gui compile:
  that Qt block can define Qt's slots/signals/emit macros before a file's own includes, which clashes with
  QT_NO_KEYWORDS (FreeCAD sets it): if Gui files fail on keywords, fix the header's Qt block, not FreeCAD.
  pivy for Android is installed (`_coin.cpython-311.so`: the APK ships it under a lib*.so name).
- **C++ type identity across libraries (measured, Xerces verifier):** Android's libc++ compares type_info by
  ADDRESS; a library loaded as its own dlopen root (every Python import of a FreeCAD extension module) keeps
  its own copy of header-only typeinfo, so dynamic_cast / catch across libraries can silently fail (10/13 vs
  13/13 on bionic under qemu). Load all FreeCAD/Fission native libraries as ONE load group at start (a bundle
  library that NEEDs them all, before Python imports them).
- **Two FreeType copies:** Qt's libQt6Gui bundles FreeType and exports FT_* (@@Qt_6); Coin, OCCT TKService and
  FreeCAD Part use ours. Give our libfreetype a symbol version and relink its users so they can only bind to
  ours (or at least load ours before Qt in the single group).
- **The Fission APK must include the VR module and the OpenXR loader.** FreeCAD's Android build
  (tools/fission180/android/freecad/build.sh) passes BUILD_FISSION180_XR=OFF and the prefix has no OpenXR loader:
  build Fission180XR for Android as src/Mod/Fission180XR/tests/android_check.sh does (prefix gl4es via
  find_package(Fission180GL4ES), prefix Coin and Python; passes the GL gate) or switch it ON in FreeCAD's build with
  F180_OPENXR_ANDROID = W1's Khronos AAR (1.1.49, sha256 pinned in tools/fission180/quest_spike/), and ship
  libopenxr_loader.so plus the module (under a lib*.so name) in the APK.
- **The 3D view's GL context** is created even for a never-shown window (verifier's correction 3): updates
  off is not enough; quest_mode closes the context's event paths (measured 4 contexts on the Quest path vs 6).

## 3. Workstreams

| | Workstream | Wave | Output |
|-|-|-|-|
| W1 | Graphics proof: Coin through gl4es on Linux (pixels compared with desktop GL), then the spike APK | 1 | `tools/fission180/quest_spike/` |
| W2 | Android toolchain and every C/C++/Python-native dependency cross-compiled | 1 | `tools/fission180/android/deps/<name>/build.sh`, prefix `.fission180-cache/android/prefix/arm64-v8a` |
| W3 | FreeCAD + Fission built for Android (the modules Fission needs) | 2 | CMake toolchain + presets, `tools/fission180/android/` |
| W4 | Fission180XR's Android binding (EGL / GLES, Android loader init, passthrough) and the app shell (activity, manifest, Qt + OpenXR loop) | 2 | `src/Mod/Fission180XR/`, `tools/fission180/android/app/` |
| W5 | VR-only Fission: every window, question and text field reachable in VR with no desktop | 1 audit, 2 build | `fission180/vr_*.py`, tested on Linux with Monado |
| W6 | Quest platform services: NAS (SMB), key storage, updates / APK, keyboard, storage, permissions | 1 audit, 2 build | |
| W7 | Efficiency of all of Fission: RAM, CPU, GPU (startup, idle, per frame, per operation) | 1 measure + audit, 2 fix | `docs/fission180/quest-native/efficiency/` then fixes |
| W8 | Port research: FreeCAD modules Fission needs, dependency matrix, GL call audit vs gl4es, Qt on Quest | 1 | `docs/fission180/quest-native/*.md` |

Wave 1 (now): W1, W2, W5/W6 audits, W7 measurement and audits, W8. Wave 2 starts from wave 1's verified
results. Gates: W1's Linux pixel comparison, then Luca's headset run of the spike APK.

## 4. Rules for every agent

1. **Git**: never commit, push, merge, rebase, stash, reset or switch branches. The coordinator commits.
2. **Files**: write only the files and folders your brief names. In wave 1 do not edit existing Fission or
   FreeCAD source files (findings say what to change; wave 2 changes it with tests).
3. **Evidence**: every claim carries its evidence: `path:line`, a command and what it printed, a measured
   number, or a source URL you actually read. Mark anything not checked as a guess.
4. **Measurements**: say where they ran (sandbox: 4 x86_64 cores shared with other agents, Mesa llvmpipe,
   no GPU). Prefer counts (calls, timer fires per second, bytes, nodes, allocations) over wall-clock times,
   which other agents' builds disturb; when timing, take several samples and give the spread.
5. **CPU**: 4 cores for everyone. Builds use `-j2`. Hold `flock .fission180-cache/android/build.lock`
   around any build longer than a few minutes, so two big builds never run at once.
6. **Downloads**: pin versions; record sha256 in the script; untrusted archives into their own new folder;
   no script runs from inside a downloaded tree except that project's own build.
7. **Versions**: match `pixi.lock` (what FreeCAD 1.1.4 / Fission build with today) unless Android needs
   otherwise; then say why.
8. **Fission's rules still hold** (CLAUDE.md): log lines start `[Fission 180]`; no exception escapes a
   command, timer or handler; FreeCAD changes get `FISSION180:` and a `docs/fission180/core-patches.md`
   entry; Fission's own code in `src/Mod/Fission180`; copy Fusion's behaviour, never its assets.
9. **Reports** are for Luca too: plain words first (what it means for the Quest), then the precise
   details. No filler, no guesses presented as facts.
10. **Efficiency changes must not change behaviour.** Every wave-2 fix keeps the tests green (unit,
    golden models, GUI scenarios, `check_waits.py`, `xr_check.sh` for VR) and says what it saves, measured.
    Fixes in code shared with the desktop go to `develop` first; `experimental-vr` merges `develop`.

## 5. Directory map

- `tools/fission180/android/`: toolchain (`get_android_sdk.sh`), `deps/<name>/build.sh`, later the app.
- `.fission180-cache/android/`: SDK, sources, builds, prefix (never committed).
- `tools/fission180/quest_spike/`: W1.
- `docs/fission180/quest-native/`: wave-1 reports; `efficiency/` for W7.
