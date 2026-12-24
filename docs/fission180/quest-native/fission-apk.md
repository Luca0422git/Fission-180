# The Fission APK for the Quest: what it holds, how it is built and checked, how to install it

Status 2026-12-14 10:30 UTC, branch `experimental-vr` (integration agent). Plan:
`docs/superpowers/plans/2026-12-14-quest-native.md`. App shell: `app-shell.md` (this APK is its step 2;
section 6.3 there has the design of the load groups). **Nothing here has run on a headset yet.**

## In plain words (for Luca)

- **The whole of Fission 180 for the Quest is now one file**:
  `.fission180-cache/android/apk/fission180-fission.apk`, 170 MB. It holds FreeCAD (its core and the
  15 workspaces Fission needs), OpenCASCADE, Coin, Qt, Python with numpy, PySide6 and pivy, Fission's
  own Python, the VR module (Fission180XR) and Meta's standard OpenXR loader. On the headset it takes
  about 590 MB after the first start.
- **Everything that can be checked without a headset passes.** The APK's own FreeCAD and Fission ran
  on Android's own C library and loader (under an emulator on this PC), loaded exactly the way the app
  loads them: FreeCAD found its files, made a 10 x 20 x 60 mm box (12000 mm3), rounded all its edges,
  cut a hole, solved a sketch, padded it, meshed it, wrote and read STEP, STL and a FreeCAD document,
  drew text outlines through the font library, and loaded every Fission module that has no window.
  The numbers are the PC's to the last digit (12000.000000000, 11701.687229558, ...). It then shut
  down cleanly.
- **Four problems that would only have shown on the headset were found and fixed on the way:**
  1. On Android, FreeCAD looked for its own files in the wrong place (in Android's system folder):
     the app now tells it where they are.
  2. FreeCAD asked for the PC kind of OpenGL, which the Quest does not have: the app turns that
     request into the Quest's kind (OpenGL ES 3.2), so Qt and the VR view can make their graphics
     contexts.
  3. Android's C++ runtime treats a type loaded twice as two different types, which breaks error
     handling between FreeCAD's parts (shown on this PC: 27 such types were split in two when two
     FreeCAD libraries were loaded one by one). The app now loads FreeCAD in two planned steps
     ("load groups") so that every part agrees: checked on all 1,885 shared types, none split.
  4. Qt carries its own copy of the font library; FreeCAD, Coin and OpenCASCADE could have mixed it
     with ours. Our font library now carries its own label, and all 108 font calls go to it.
- **Object names are now exactly the PC's**: FreeCAD on the Quest uses the same Unicode library
  (ICU, linked in, 60 KB) as on the PC instead of Qt's tables (the coordinator's decision).
- **What only your headset can show** is in section 5; **how to install it** in section 6 (USB cable,
  developer mode, two commands: the install and the all-files access that puts your designs in the
  headset's shared Documents folder, `Documents/Fission 180 Designs`, where they survive an uninstall).
- **A spare Android phone can run it too, just to see it start** (section 6, "On a phone"): Android 14
  or newer, 64-bit. A phone has no VR, so instead of the 3D view it shows a plain status screen that
  says how far Fission got (Python, FreeCAD, Fission, Quest mode) and that VR cannot start there.
- **The app has Fission's own icon**, and every APK must be signed with the one kept key (Luca has
  the copy): a build stops instead of quietly making a new key (section 6, "The signing key").

## 1. What the APK holds

`fission180-fission.apk`: 170,318,187 bytes, sha256
`f9813c0b2c55cb8d3c6ceff2cc281ee80c3f7df4af77df405907129e2876d143`, package `org.fission180.Fission180`,
versionCode `263481018`, versionName `0.1.0-beta.4.3.2.vr.3.1-quest`, minSdk 34 / targetSdk 34,
`arm64-v8a` only, **release** (not debuggable), APK Signature Scheme v3, signer certificate SHA-256
`c8a9a1ef9e4ed2e4c9a036318223feaf745ef72cac41dfa02feca83bcdf3b1e8` (the kept key, the same as the
milestone APK). Built 2026-12-14 10:19 UTC.

**Rebuilt the same day with the efficiency fix wave** (experimental-vr `d6d2e0de94`: develop's 171 efficiency
commits merged, and E6-10, a two-shape boolean checks its inputs only when it fails, core-patches #25):
170,477,931 bytes, sha256 `4262957bd990eea1a7254adae59253c5e0bb66ded3f211bb505b4dcffb70243d`, versionCode
`263481544`, the same key, so it installs over the first one and keeps its data (`adb install -r`).
check_apk.sh passed, qemu_check.sh 46 of 46 with the same numbers as the PC's FreeCAD. E6-10 was also run
there (15 boolean and slice cases: the same shapes as PC FreeCAD 1.1.4 and the first build; the "not
valid for boolean operation" warning still comes when an operation with an invalid input fails). The
sizes below are the first build's (the rebuild is 0.16 MB larger).

Sizes, MB (in the APK, compressed / on the headset, installed or unpacked); measured from the APK's
entries (`zipfile`):

| Part | In the APK | On the headset |
|-|-|-|
| FreeCAD libraries and modules (`libFreeCADBase/App/Gui`, 25 module libraries, OndselSolver) | 58.2 | 114.7 |
| Fission's Python (`assets/f180/fission.zip`: 3,019 files, sources + compiled `.pyc`) | 25.5 | 57.2 |
| OpenCASCADE 7.8.1 (34 toolkits) | 22.6 | 64.0 |
| FreeCAD's Python, resources, examples (`freecad.zip`: 2,105 files) | 19.0 | 60.8 |
| Qt 6.8.3 (12 modules, platform and image plugins) + libc++ | 10.4 | 27.9 |
| PySide6 + shiboken6 6.8.3 (12 modules) | 7.2 | 20.9 |
| Python's standard library, PySide6/numpy/pivy Python, CA bundle, licences (`python.zip`: 202 files) | 6.4 | 19.8 |
| Coin 4.0.9 + gl4es + GLU + pivy | 5.4 | 20.4 |
| Java code (FissionActivity, Qt's), resources, manifest | 4.4 | 4.5 |
| Python 3.11.14 (`libpython3.11.so`, 54 native standard modules) | 3.8 | 10.8 |
| OpenSSL 3.6.0 | 2.6 | 5.9 |
| numpy 1.26.4 (14 native modules) | 2.6 | 6.7 |
| Xerces-C, FreeType, fmt, yaml-cpp, Boost program_options, SQLite, libffi, xz, bz2 | 1.6 | 4.8 |
| VR: Fission180XR (137 KB) + Khronos OpenXR loader 1.1.49 | 0.5 | 1.7 |
| the app's own native code (`libFission180_arm64-v8a.so`, `libfission180_app.so`, `libfission180_mods.so`) | 0.1 | 0.2 |
| **APK** | **170.3** | about **586** after the first start (APK 170.3 + 180 installed libraries 277.9 + 5,326 unpacked files 137.8) |

What is in it, and from where:

- **FreeCAD** from W3's install (`.fission180-cache/android/freecad-install`, built by
  `tools/fission180/android/freecad/build.sh`, rebuilt 10:03 with static ICU): Part, Material,
  PartDesign, Sketcher, Mesh, MeshPart (no SMESH), Import, Spreadsheet, Measure, TechDraw, Draft,
  Assembly + OndselSolver, Show, Fission180, each App and Gui side (`freecad-modules.md` tiers 1 and 2).
  **Left out**: `bin/` (`Fission180`, `Fission180Cmd`: programs, not libraries), `include/`,
  `lib/cmake`, `lib/pkgconfig`, `share/pkgconfig`, `share/doc` (FreeCAD's licence comes from the
  repository instead), `lib/FreeCAD.so` and `lib/FreeCADGui.so` (FreeCAD's modules for an outside
  Python: the app registers `FreeCAD` and `FreeCADGui` as built-ins itself,
  `src/App/Application.cpp:2572`, `src/Gui/Application.cpp:527-540`), and Fission's
  `Fission180Tests` (22 MB of tests and fixtures). Checked in the built APK: 0 entries under
  `include/`, `share/pkgconfig`, `bin/`, `lib/cmake`, `lib/pkgconfig`, `Mod/Fission180/Fission180Tests`.
- **Fission** (`Mod/Fission180`: `fission180/`, `docs/`, `examples/`, `Init.py`, `InitGui.py`,
  `VERSION`) as source plus `__pycache__/*.cpython-311.pyc` (unchecked-hash), in its own zip
  (`app-shell.md` 5.3: Fission finds its commands by listing `*_ui.py` sources).
- **Fission180XR** (`lib/Fission180XR.so`), built for Android against the prefix by
  `src/Mod/Fission180XR/tests/android_check.sh` (FreeCAD's build has `BUILD_FISSION180_XR=OFF`):
  "picture format choice: passed: 0 failure(s)", "GL gate: no plain GL imports, 12 gl4es (f180_)
  imports", "android_check: passed"; NEEDED `libopenxr_loader.so libgl4es_f180.so libEGL.so liblog.so
  libQt6Core_arm64-v8a.so libCoin.so libpython3.11.so libm.so libc++_shared.so libdl.so libc.so`.
- **Khronos' OpenXR loader** 1.1.49: `tools/fission180/android/deps/openxr-loader/build.sh` (new) puts
  the AAR's `jni/arm64-v8a/libopenxr_loader.so` and its licence into the prefix; AAR sha256
  `9a731db8a21bfc5c4be47c8862a508a2e4db3d7167062dc65683cedf7563f0cd` (the pin W1 uses); check:
  SONAME `libopenxr_loader.so`, `xrGetInstanceProcAddr` exported, NEEDED only Android's
  `libdl liblog libandroid libm libc`, 1,590,568 bytes.
- **pivy** 0.6.9 as rebuilt with the coordinator's two patches (prefix `_coin.cpython-311.so`
  09:10, sha256 `550802dc3280...`: the same file is in the APK as `libpym.sp.pivy._coin.cpython-311.so`).
- **numpy 1.26.4, PySide6/shiboken6 6.8.3, CPython 3.11.14, OpenSSL 3.6.0**, certifi's CA bundle
  (143 certificates) as in the milestone APK (`app-shell.md` 5).
- **OCCT's licence files** (`share/doc/opencascade/LICENSE_LGPL_21.txt`, `OCCT_LGPL_EXCEPTION.txt`)
  and **every part's licence texts** under `share/doc/licenses/<part>/` with a `README.txt` (24 parts:
  Fission 180 / FreeCAD, Qt, PySide6, Python, OpenSSL, libffi, SQLite, xz, bzip2, numpy, certifi,
  libc++, pivy, Coin, gl4es, GLU, OpenCASCADE, FreeType, Boost, Xerces-C, fmt, yaml-cpp, Eigen, the
  OpenXR loader). Qt's and PySide6's binary kits ship no licence file: their LGPL-3.0 and GPL-3.0
  texts come from the build machine's `/usr/share/common-licenses`.
- **Manifest** (`tools/fission180/android/app/android/AndroidManifest.xml`): as the milestone, plus hand
  tracking (`oculus.software.handtracking` not required, `com.oculus.permission.HAND_TRACKING`;
  `fission180xr-android.md` section 7).

## 2. How it is put together (the parts that are new for the Fission APK)

The app shell is `app-shell.md`'s; what the Fission APK adds (`app-shell.md` section 6.3 has the why):

1. **Load group 1**: `main()` (in `libFission180_arm64-v8a.so`, which Qt loads on Android's UI thread)
   `dlopen()`s `libfission180_app.so` on Qt's main thread. That library holds FreeCAD's own `main()`
   (`src/Main/MainGui.cpp`, compiled with W3's flags, `main` renamed) and needs, in this order, what Qt
   loaded before `main()` (libc++_shared, the 12 Qt libraries in Qt's load order), libpython, then
   FreeCAD's core libraries: 35 libraries in all.
2. **Load group 2**: `libfission180_mods.so`, an empty library that needs group 1's 35 libraries in
   group 1's own load order and then the 26 module libraries (every FreeCAD module, OndselSolver,
   Fission180XR, pivy's `_coin`). The app's `sitecustomize.py` `dlopen()`s it the first time Python
   is about to load one of them (`F180_LOAD_GROUP` in the install plan). Not at start: FreeCAD's GUI
   modules read FreeCAD's preferences in static constructors
   (`src/Mod/Sketcher/Gui/EditModeCoinManagerParameters.cpp:59`, `Gui::ViewParams::instance()`), which
   crashed (null + 0x460) when everything was loaded before FreeCAD's App had started: found with the
   Android linker's own trace (`LD_DEBUG=3`) under qemu and the NDK's `llvm-symbolizer`.
3. **What the app answers for FreeCAD** (`native/fission_app.cpp`, defined in group 1's first library,
   so they take precedence for FreeCAD's libraries only): `readlink("/proc/self/exe")` (FreeCAD's home
   folder) and `QSurfaceFormat::setDefaultFormat()` (desktop OpenGL becomes OpenGL ES 3.2). Each is
   logged once.
4. **FreeType with a symbol version** (`tools/fission180/android/deps/freetype/build.sh`,
   `f180_freetype.map`): every export is `FT_...@@F180_FREETYPE_2.14.1` (220 of 220); Coin, OCCT's
   TKService and FreeCAD's Part were relinked against it (Coin and TKService in their build trees,
   installed into the prefix by atomic rename; Part by FreeCAD's own rebuild), so their 15 + 12 + 9 `FT_`
   references carry the version and the Android linker binds them only to our library, never to the
   FreeType inside `libQt6Gui_arm64-v8a.so` (which exports `FT_...@@Qt_6`).
5. **ICU, static** (coordinator's decision): `src/Base/Tools.cpp` and the root `CMakeLists.txt` are back
   to FreeCAD's own lines (the Android-only QChar branch and `if(NOT ANDROID)` removed; `git diff
   --ignore-cr-at-eol` shows only those deletions: 89 lines, 2 files); FreeCAD's configure found
   `libicuuc.a` / `libicui18n.a` 75.1 in the prefix ("Found ICU ... version 75.1");
   `freecad/build.sh` passes `-DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF`; `core-patches.md` row #23 updated.

## 3. How to rebuild it

```
tools/fission180/android/deps/openxr-loader/build.sh     # once: the OpenXR loader into the prefix
tools/fission180/android/deps/freetype/build.sh          # once: FreeType with its symbol version
tools/fission180/android/deps/qt-android-plugin/build.sh # once: Qt's platform plugin with the touch fix (flat-mode.md)
tools/fission180/android/freecad/build.sh                # FreeCAD for Android (W3), into freecad-install
tools/fission180/android/app/build_apk.sh fission        # the APK (release); builds Fission180XR too
tools/fission180/android/app/qemu_check.sh .fission180-cache/android/apk/fission180-fission.apk
tools/fission180/android/app/qemu_root_34.sh             # once: the Android 14 root (section 4.2b)
F180_QEMU_ROOT=$PWD/.fission180-cache/android/build/qemu-root-34 F180_QEMU_WORK=<a new folder> \
    tools/fission180/android/app/qemu_check.sh .fission180-cache/android/apk/fission180-fission.apk
```

`build_apk.sh` runs `check_apk.sh` at its end and fails if any check fails. `F180_LOCK=0` runs its
compile steps at `nice 19` without the shared build lock (when another long build holds it);
`build_apk.sh fission debug` makes the debuggable variant for `adb shell run-as`. A Coin, OCCT or
FreeCAD rebuild after a FreeType rebuild needs nothing special: their link picks up the versioned
library; `check_apk.sh` refuses an APK with an unversioned `FT_` reference outside Qt. Logs of this
build: `.fission180-cache/android/app-shell/fission-build.log`, `fission-qemu.log`,
`freecad-icu-rebuild.log`.

## 4. What was checked, and how (all on this sandbox: 4 shared x86_64 cores, no GPU)

### 4.1 `check_apk.sh` (static checks of the APK): passed

`.fission180-cache/android/apk/fission180-fission.check.txt`:
- variant **release**; aapt2 badging: `sdkVersion:'34'`, `targetSdkVersion:'34'`, `native-code:
  'arm64-v8a'`, launchable activity `org.fission180.FissionActivity`; all 17 manifest entries (both VR
  categories, `vr_only`, head tracking, passthrough, OpenGL ES 3.2 exactly once, OpenXR permissions
  and queries, focus aware, supported devices, `extractNativeLibs=true`, extract style `none`, hand
  tracking feature and permission);
- Qt's loader lists: `qt_libs` = libc++_shared + 12 Qt modules, `load_local_libs` = the platform
  plugin, `bundled_libs` empty;
- 180 libraries, all `lib*.so`, all AArch64, every NEEDED inside the APK, an Android public library
  (`libEGL libGLESv2 libandroid libc libdl libjnigraphics liblog libm libz`) or (15 names such as
  `Part.so`) the SONAME of a library of group 2; one QtCore, one libc++_shared;
- GL gate: plain GL names only in Qt's own libraries and PySide6's QtGui / QtOpenGL (real OpenGL ES, by
  design); EGL only in Qt, its platform plugin and Fission180XR;
- FreeType: 36 `FT_` references outside Qt, all `@F180_FREETYPE_2.14.1`;
- load groups: group 1 needs FreeCAD's three core libraries and no module, starts with Qt's
  preloaded libraries in Qt's order; `libfission180_mods.so` needs group 1's 35 libraries first, in
  that order, then all 25 module links' libraries; the install plan sets `F180_LOAD_GROUP`; `main()`'s
  library needs no FreeCAD library; `libfission180_app.so` defines `fission180_app_main`, `readlink`
  and `QSurfaceFormat::setDefaultFormat`;
- install plan: 3 zips (5,326 files, 137.8 MB unpacked), 106 native module links (54 in
  `lib-dynload`), no ELF inside a zip, the standard library zip stored, `encodings` in it;
- required parts: numpy, PySide6 QtCore/QtGui/QtWidgets, the CA bundle (143 certificates,
  `SSL_CERT_FILE`, sitecustomize), licence texts (24 parts), the OpenXR loader, FreeCAD's core
  libraries, `lib/Part.so`, Coin, OCCT with its licence, pivy, Fission180XR: all **ok**;
- `apksigner verify`: ok (v3).
- Notes, not problems: four FreeCAD libraries contain the relative string
  `src/.fission180-cache/android/prefix/arm64-v8a/include/boost/...` (Boost headers' `__FILE__`, after
  `-ffile-prefix-map`); numpy's `random/bit_generator` module holds this machine's source path.

### 4.2 `qemu_check.sh` (the APK's own code on Android 10's C library and linker): passed

How: the APK is taken apart as Android installs it, FissionActivity's install step is run
(`emulate_activity.py`), and the test program (`native/qemu_fcprobe.c`) runs under `qemu-aarch64` on
Android 10's real `linker64` and bionic (`.fission180-cache/android/build/python/qemu-root`): it first
`dlopen()`s, each on its own, what Qt's loader loads before `main()` (libc++_shared, the 12 Qt
libraries, the platform plugin, `libFission180_arm64-v8a.so`), then `libfission180_app.so` (group 1),
then runs FreeCAD's own window-less `main()` (`MainCmd.cpp`, in that library) with
`python/f180_fission_qemu.py`; FreeCAD's Python loads group 2 at its first module import ("FreeCAD's
modules loaded as one group (libfission180_mods.so, 1658 ms)" under qemu). After FreeCAD returns, the
binding probe reads 8,547 relocations of every loaded library as the Android linker bound them.

Two stand-ins exist only in the test program (`native/qemu_qtpaths.cpp`, never in the APK): Qt for
Android answers `QStandardPaths::writableLocation` and `QTimeZone::systemTimeZone` through Java, and
there is no Java VM under qemu (Qt crashed in `QJniEnvironment::getJniEnv` at both: seen with the
NDK's `lldb` on qemu's gdb stub). The test program answers them as Android would (folders in the
test's storage; UTC). Also: Android 10 keeps ICU (needed by its `libandroid.so`, which the OpenXR
loader and Qt's plugin need) in its runtime APEX, which the test's library path names.

Results (`.fission180-cache/android/app-shell/fission-qemu.log`, `qemu-check-fission/`):

- **Python probe** (as the milestone): exit 0; standard modules, shiboken6, 12 PySide6 modules, numpy
  (`linalg.solve`), `pivy.coin`; ssl with the APK's 143 certificates.
- **FreeCAD + Fission: 46 checks, 0 failed**, FreeCAD returned 0 (clean shutdown):
  FreeCAD's home = the app's files (the app's `readlink` answer); Python found itself from the layout;
  `sys.getandroidapilevel()` = 29; imported Part, Materials, PartDesign, Sketcher, Mesh, MeshPart,
  Import, Spreadsheet, Measure, TechDraw, AssemblyApp; **box 10 x 20 x 60: 12000.000000 mm3; fillet
  r 2 on all 12 edges: 11701.687230 mm3** (the rounded-box formula 11701.687230, 26 faces, valid);
  cut by a cylinder r 3: 11717.256661 mm3 (12000 - 90 pi); OCCT exception across libraries (TKFillet
  throws `StdFail_NotDone`, Part catches it, Python gets `OCCError`); sketch of 11 constraints solved,
  fully constrained; PartDesign pad 30 x 20 x 15 = 9000 mm3; fillet meshed with MeshPart's standard
  mesher (2,796 facets, closed, 11699.917 mm3) and written / read as STL; STEP written and read back
  (12000 mm3); document saved as `.FCStd` and opened again (12 objects); FreeCAD's XML preferences;
  Materials (200 materials, yaml-cpp); Part ShapeString through FreeType (10 wires); Coin `SoText3`
  through FreeType (Coin's own log: "FreeType library version is 2.14.1", the DejaVu font loaded, "not
  from the default font"); numpy; PySide6 QtCore, QtGui, QtWidgets, QtSvg, QtOpenGL, QtNetwork, QtXml,
  QtUiTools imported (no display needed); PartGui, SketcherGui, MeshGui, MatGui, ImportGui loaded in
  group 2 and their init refused a window-less FreeCAD ("Cannot load Gui module in console
  application", as on the PC); **all 114 `fission180/*_core.py` modules imported**; Quest mode
  `mode() == "android"`; Fission's compiled `.pyc` used; Fission180XR imported; ssl 143 certificates.
- **The same script in the PC's FreeCAD** (FreeCAD 1.1.4 AppImage `freecadcmd`): box, fillet, cut,
  pad, STEP and fillet face count **identical to the last printed digit** (12000.000000000,
  11701.687229558, 11717.256661177, 9000.000000000, 12000.000000000, 26). So no sign of the
  fused-multiply-add difference the plan warned about, on these models.
- **Bindings the Android linker made** (`qemu_fission.py analyze`):
  FreeCAD's `readlink` → `libfission180_app.so`; FreeCAD's `QSurfaceFormat::setDefaultFormat` →
  `libfission180_app.so`; all **108** FreeType calls of Coin, TKService, Part (and FreeType's own) →
  `libfreetype.so`; **1,885** `type_info` objects used by two or more libraries (787 of them weak, i.e.
  types without a key function): **one address each** across FreeCAD, its modules, Fission180XR,
  pivy and all their libraries, libc++_shared included. Noted, not failed: 5 `type_info` with a
  second copy inside Qt's own libraries (Qt's loader loads each Qt library as its own group;
  `QOpenGLSharedResource`, `QRhiRenderTarget`, `std::bad_function_call`, two `std::function` bases).
- **Negative control** (the hazard is real): `libFreeCADApp.so` and `libpym.lib.Materials.so`
  `dlopen()`ed one by one, as Python's imports would: **27 `type_info` split in two** (all weak: PyCXX's
  `Py::BaseException`, `Py::Byte`, `Py::Char`, `Py::Dict`, ...). In the first try of the single group,
  the same probe showed 8 more split between libc++_shared (loaded first by Qt) and everything else
  (`std::basic_filebuf<char>`, `std::basic_stringstream<char>`, ...): fixed by putting what Qt loaded
  first at the front of group 1.
- Also shown: a library that needs `Part.so` loads inside a group that has `libpym.lib.Part.so` and
  fails alone ("library "Part.so" not found"), on the same Android 10 linker.

### 4.2b The same on Android 14, the Quest's own C library (Scudo allocator): passed

In plain words: the Quest runs Android 14. Its memory manager (Scudo) stops a program that frees the
same memory twice, or frees memory it never got, where Android 10's (jemalloc, what 4.2 ran on) lets it
pass and the bug stays hidden until something else breaks. The same check on Android 14's own C library
and linker passed with the same numbers, and Scudo found nothing to stop.

How: `qemu_root_34.sh` takes from Google's Android 14 arm64 emulator image (`arm64-v8a-34_r04`, build
UE1A.230829.036.A1, sha256 pinned, sha1 as in Google's `sys-img2-3.xml`) only what qemu needs:
`/system/lib64`, the runtime APEX (`linker64`, bionic: its `libc.so` holds Scudo, no jemalloc), the
i18n APEX (ICU, needed by `libandroid.so`) and the tzdata APEX, into
`.fission180-cache/android/build/qemu-root-34` (277 MB). It checks that 15 public NDK libraries and
everything they need (214 libraries in all) are there. `qemu_check.sh` takes the root and its work folder from
`F180_QEMU_ROOT` and `F180_QEMU_WORK` (defaults as before), reads what the root is from its
`.f180-root.sh`, fails on any "Scudo ERROR" in its logs, requires every PySide6 module on API 34, and
runs a control (`native/qemu_heapprobe.c`: one block freed twice, on purpose).

Results (APK of 14 Dec 18:54, sha256 `5f9646df0363e662711ff158da31e5c977232c99041ca97a3587b7e54ac28823`;
both roots on the same copy, each with its own work folder under
`.fission180-cache/quest-native/finish/android14-qemu/`):

- **Control**: Android 14: "scudo: Scudo ERROR: invalid chunk state when deallocating address ...",
  then SIGABRT. Android 10: the double free passes silently. So the check can fire, and Android 10
  does hide this kind of bug.
- **Python probe**: exit 0; 17 standard modules, shiboken6, all 12 PySide6 modules (required here),
  numpy (`linalg.solve`), `pivy.coin`, ssl with the APK's 143 certificates.
- **FreeCAD + Fission: 46 checks, 0 failed**, FreeCAD returned 0. Every value is identical to the
  Android 10 run and to the PC's FreeCAD 1.1.4: box 12000.000000000, fillet 11701.687229558 (26
  faces), cut 11717.256661177, pad 9000, STEP 12000, mesh 2,796 facets / 11699.917, ShapeString 10
  wires, `SoText3` width 33.25, 114 `*_core` modules.
- **Bindings**: 8,543 relocations; `readlink` and `setDefaultFormat` to `libfission180_app.so`, 108
  FreeType calls to `libfreetype.so`, 1,883 shared `type_info` with one address each; the negative
  control splits the same 27. Same as Android 10's run of this APK.
- **Scudo errors: 0** (Python probe, FreeCAD run, control run).
- Differences from Android 10, none a problem: Android 14's linker warns "failed to find generated
  linker configuration from /linkerconfig/ld.config.txt" (nothing generates it under qemu; it then
  uses its default library folders); the saved `.FCStd` is a few bytes larger or smaller on every run
  (dates, a UUID and ID counters: 9216 and 9218 bytes on Android 10, 9221 and 9222 on 14). The
  Android 10 root has no time zone data ("couldn't find any tzdata when looking for posixrules"); the
  Android 14 root has it. The Python-only probe's "loading FreeCAD's modules as one group failed
  (... libicu.so not found ...)" is printed on both roots (on Android 10: libandroidicu.so): that probe
  runs without the APEX library folders; the FreeCAD run, which needs the group, has them.
- **Stricter than the Quest, once by hand**: Android's own heap checker, malloc debug, on the same
  root (`LIBC_DEBUG_MALLOC_OPTIONS="guard=32 free_track=4096 verify_pointers abort_on_error"`: guard
  bytes around every block, the last 4,096 freed blocks kept and checked for later writes, every
  `free()` checked, the program stopped at the first finding). Shown to work under qemu on small test
  programs: it caught a one-byte overflow ("CORRUPTED REAR GUARD") and a write after `free()` (at exit;
  its exit-time report is lost under qemu because its own exit step closes stderr first, so
  `abort_on_error` makes it show as the exit code). FreeCAD + Fission
  under it: 46 checks, 0 failed, the same values, **no finding**, during the run or at exit (exit code
  0; 23 minutes under qemu, against half a minute without it; FreeCAD's step only, Coin's font
  messages off, see the next point; the runner, `tools/fc_run.sh`, and the logs, `exp-*.log`, are in
  the folder above).
- **Found on the way (not a Quest problem today)**: with malloc debug on, the first try stopped at exit
  with "fdsan: attempted to close file descriptor 2, expected to be unowned, actually owned by FILE*
  ...". Traced with a preloaded `close`/`fclose`/`fdopen` logger: Coin's `coin_get_stderr()`
  (`libCoin.so`, `src/tidbits.cpp`) does `dup(2)` and `fdopen(2, "w")` the first time Coin's default
  message handler prints (here because `qemu_check.sh` sets `COIN_DEBUG_FONTSUPPORT=1`), so fd 2 then
  belongs to Coin's `FILE` in Android's fd checker (fdsan); malloc debug's exit step (bionic
  `MallocFiniImpl`, `malloc_common_dynamic.cpp`) closes `stdin`, `stdout` and `stderr`, and fdsan
  stops the program at `close(2)`. Without malloc debug that exit step does not exist (the plain runs
  exit 0), so without malloc debug this is not a Quest problem. (FreeCAD's own Coin message handler,
  `src/Gui/Application.cpp:2588`, is only installed in Debug builds (`#ifdef FC_DEBUG`); the Android
  FreeCAD is a Release build, so on the headset Coin's default handler runs and any Coin message
  reaches `coin_get_stderr()`.) Worth knowing for anyone who turns on malloc debug for the app on the
  headset: it would stop at the app's exit after any Coin message printed; without Coin's font
  messages the malloc-debug run exits cleanly.
- Measured, worth knowing: on Android, Scudo cannot catch `new[]` released with `free()` (Android's
  `operator new` is plain `malloc`; `SCUDO_OPTIONS=dealloc_type_mismatch=true` changes nothing), and
  without memory tagging a write after `free()` or one byte past a block passes silently too. Android's
  malloc debug (above) catches the last two; neither catches the first.
- What this cannot show: the app's own linker namespace (ART's class-loader namespace lets the app link
  only Android's public libraries: all 9 system libraries the APK needs are in Android 14's
  `public.libraries.txt`, and `check_apk.sh` checks every `NEEDED` against the NDK's API 34 list), the
  GPU, and Meta's own changes to Android 14 in Horizon OS.

### 4.3 Also built and checked

- **Milestone APK** (`fission180-python-qt.apk`, rebuilt 10:22 with numpy and the final shell:
  43,099,378 bytes, sha256 `800efab778d07b1a7081f2e1180e9f939c314e0036fb5dee80c4c383b8f4e928`):
  `check_apk.sh` passed, `qemu_check.sh` exit 0 (numpy `linalg.solve`, pivy, 143 CA certificates
  "set by sitecustomize", Python finalised cleanly); `app-shell.md` section 8.
- **The activity's own Java on this PC's JVM** (`activity_hosttest.sh` on the Fission package's
  assets): every scenario passed (`fresh`, `again`, `noexternal`, `broken`, `noplan`); the real
  unpack of the Fission APK's files: "ready: files for build ...-d07e79abc890ff05 unpacked in 1618 ms
  (3 zips, 5326 files, 137754692 bytes, 106 native module links)" (one run, a warm machine; the
  headset will be slower, `app-shell.md` 9.2).
- **The shell on Linux** (`linux_smoke.sh`, the FreeCAD AppImage's Python, the changed `stage.py` and
  `sitecustomize.py`): "python-qt check: PASSED (exit code 0; Python finalised cleanly)".
- **FreeCAD for Android, rebuilt with ICU** (`tools/fission180/android/freecad/build.sh configure core
  modules gui install check`): "check: 0 problem(s)", 31 ELF files; Part's 9 `FT_` references carry
  the version.
- **FreeType** (`deps/freetype/build.sh`): "all 220 exported symbols carry the version
  F180_FREETYPE_2.14.1"; link tests (C, CMake `find_package(Freetype)` and CONFIG) passed; 1 of 62
  installed files changed (the library), so nothing else needed recompiling.

## 5. What only the headset can show

1. Horizon OS starts the app (both VR categories) and FissionActivity unpacks 5,326 files on the first
   start (`install-status.txt`: "ready ... in N ms"; guessed 3-10 s, `app-shell.md` 9.2).
2. Qt's real Android platform, Java and EGL: `QStandardPaths` and the time zone through Java (stood in
   for under qemu), the `QApplication`, FreeCAD's start-up OpenGL check and Qt's shared context **as
   OpenGL ES 3.2** (logcat "FreeCAD asked Qt for desktop OpenGL; on the Quest it gets OpenGL ES 3.2").
3. FreeCAD's GUI side: `Gui::Application`, the GUI modules' Python init (refused without a window
   under qemu), Fission's workbench, Quest mode's off-screen windows (`quest-mode.md`).
4. VR: Fission180XR with Meta's runtime (context, sRGB, passthrough, controllers, hand tracking:
   `fission180xr-android.md` section 6), gl4es drawing Coin, frame times.
5. Times on the Quest's CPU: group 1 (logcat "FreeCAD's core libraries loaded in N ms") and group 2
   ("FreeCAD's modules loaded as one group (..., N ms)"; 1.7 s under qemu on this PC, which says
   little about the headset).
6. Memory on the headset (W7): all FreeCAD modules load at the first module import (group 2).

## 6. Install on the Quest (Luca)

1. Once: the Quest in **developer mode** (Meta Horizon app on the phone: Menu > Devices > the
   headset > Headset settings > Developer mode on; it needs a Meta developer account, free).
2. Connect the Quest to the PC with a USB-C cable; in the headset, allow USB debugging ("Always allow
   from this computer").
3. On the PC (or let a Claude session with the Quest on USB do it):
   ```
   adb install -r fission180-fission.apk
   adb shell appops set --uid org.fission180.Fission180 MANAGE_EXTERNAL_STORAGE allow
   ```
   (`-r` replaces an earlier install and keeps its data: every APK is signed with the same kept key,
   see "The signing key" below.) The second line gives Fission 180 **all-files access**, once per
   install, so your designs go to the shared Documents folder (next step). In the headset the same
   switch is **Settings > Apps > Fission 180 > All files access** (the exact menu names on Horizon OS
   are not checked yet). The file is `.fission180-cache/android/apk/fission180-fission.apk` on the
   build machine.
4. In the headset: **Library > Unknown sources > Fission 180** (with Fission's own icon). The first
   start unpacks Fission's files (Horizon's loading dots for a few seconds), then VR starts by itself
   (Quest mode).
5. Results and logs:
   ```
   adb logcat -b all > fission-log.txt                                          # everything, into a file
   adb logcat -b crash                                                           # native crash backtraces
   adb pull /sdcard/Android/data/org.fission180.Fission180/files/              # install-status.txt, status-screen.txt
   ```
   That folder (the app's results folder, `F180_RESULTS_DIR`) also holds `start-progress.txt` (each
   start-up milestone, written by Quest mode), `vr-status.txt` (VR's last start, problem or end),
   `crash/` (Fission's crash log) and Report a Problem's file (`quest-mode.md` section 16).
   (`adb logcat -s Fission180` shows only Fission's own lines; it hides gl4es (tag `LIBGL`), Qt, the
   OpenXR loader and Android's crash lines.) FreeCAD's own settings, Fission's recovery copies and AI
   keys stay in the app's private folder (`/data/user/0/org.fission180.Fission180/files/user/freecad`);
   the debuggable variant (`build_apk.sh fission debug`) lets `adb shell run-as
   org.fission180.Fission180` read them.

**Where your designs are.** With all-files access (step 3) Fission saves and opens designs in
**`/sdcard/Documents/Fission 180 Designs`** (the shared Documents folder,
`/storage/emulated/0/Documents/...`; `fission180/quest_android.py`). That folder stays when Fission 180
is uninstalled, shows when the Quest is connected to a PC by USB, and holds what other apps save there.
Copy designs with adb:
```
adb pull "/sdcard/Documents/Fission 180 Designs" .                              # headset -> PC
adb push "My part.FCStd" "/sdcard/Documents/Fission 180 Designs/"               # PC -> headset
```
Without all-files access Fission falls back to its own folder,
`/sdcard/Android/data/org.fission180.Fission180/files/Documents/Fission 180 Designs` (what every build
before this one used): it still works and `adb pull` reaches it, but **Android deletes it when Fission
180 is uninstalled**. Fission then writes one `[Fission 180]` line, puts the notice on the status screen
and, once VR runs, tells it in VR. Give the access and start Fission again: new designs go to the
shared folder; designs saved before stay where they were (Fission names how many and never moves them
itself: open each and save it into the shared folder). A folder chosen in Fission's settings
(the project folder) still wins over both.

**The signing key.** Every Fission 180 APK is signed with one kept key:
`.fission180-cache/android/keys/fission180-debug.keystore` and its password file
`fission180-debug.pass` (made 2026-12-14; never committed; the name says "debug" from the first
builds, it signs both variants). Its certificate SHA-256 is
`c8a9a1ef9e4ed2e4c9a036318223feaf745ef72cac41dfa02feca83bcdf3b1e8` (`check_apk.sh` prints the one each
APK carries). **Luca has a copy (sent to him 2026-12-14); that copy is the backup.** Android installs an
APK over the one on the headset only when both carry the same key; with another key the only way is
an uninstall, which deletes the app's private data (settings, recovery copies, AI keys) and the
designs in its own folder. So `build_apk.sh` never makes a new key by itself: when either file is
missing, or the keystore is not this certificate, it stops before building and says to restore both
files from Luca's copy into `.fission180-cache/android/keys/` (`chmod 600` both;
`tools/fission180/android/app/signing_key.sh`). `F180_NEW_SIGNING_KEY=1` makes or accepts another key,
only on purpose (and the headset then has to uninstall Fission 180 first).

**On a phone or tablet (no VR).** The same APK installs on an Android phone if it runs **Android 14 or
newer on a 64-bit ARM chip** (arm64-v8a; most phones since about 2017 have one; check with
`adb shell getprop ro.build.version.release` and `adb shell getprop ro.product.cpu.abi`). Install it
the same way (developer options and USB debugging on the phone, then step 3; about 600 MB free after
the first start). The manifest's headset entries are filters for app stores, which `adb install`
should not apply: not tried on a phone yet. While it starts, the app shows a plain **status screen**: "Fission 180 is starting" with the app
files' unpack progress, then which start steps were reached (Python, FreeCAD, Fission). A phone has no
VR runtime, so Fission then opens **flat**: its normal window full screen in landscape, with touch
controls (tap selects, one finger orbits, two fingers pan, pinch zooms, a long press opens the marking
menu, double tap on empty space fits the design, finger scrolling in panels; Android's Back closes
what is open, twice with nothing open quits), and the status screen goes (`fission180/flat_mode.py`,
`touch_input.py`, `docs/fission180/quest-native/flat-mode.md`). `display.txt` containing `flat` or
`vr` in the results folder forces either. Memory use is written to `memory.txt` in the results folder
at start and each time a design comes in front (`fission180/memory_note.py`). On the Quest the
status screen appears only when VR fails to start three times in a row, and goes when VR starts
(whether Horizon OS shows an immersive app's plain Android view at all is a headset fact, not checked
yet).

## 7. Problems left open

- **Not run on a headset** (section 5).
- **The APK described in section 1 predates the icon, the status screen, all-files access and the
  signing-key guard** (2026-12-14, `fix/fin-android-app`): they are in the next build. Only a device
  shows whether the status screen is seen over Qt's view (on a phone; on the Quest, whether Horizon OS
  shows an immersive app's plain Android view at all), the exact name of Horizon OS's all-files access
  switch, and that the shared Documents folder is writable once the access is given (Fission falls back
  to its own folder, with a notice, if not).
- The app answers two FreeCAD assumptions itself (`readlink`, `setDefaultFormat`). FreeCAD patches
  (`app-shell.md` 6.1, 6.2 item 4: `#ifdef __ANDROID__` in `ApplicationDirectories.cpp` and
  `Gui/Application.cpp`) would be the cleaner fix; the app's answers then change nothing.
- `QuarterWidget` asks for desktop OpenGL per widget (`src/Gui/Quarter/QuarterWidget.cpp:168-170`);
  Quest mode never lets that widget make a context (`quest-mode.md` 4.2), so it should not matter;
  a headset fact.
- Group 2 loads every FreeCAD module (TechDraw, Assembly, Mesh GUI, ...) at the first module import,
  where the PC loads each on first use: more memory at start (W7 to measure on the headset). Splitting
  group 2 further would need the same ordering rule (each later group lists the earlier groups' load
  order first).
- Five `type_info` objects have a second copy inside Qt's own libraries (Qt's loader makes one group
  per Qt library); harmless unless such an object crosses between Qt and FreeCAD (`std::bad_function_call`
  thrown in one and caught in the other).
- `docs/ai/user/core-patches.md` must be regenerated after the change of `core-patches.md` row #23
  (`tools/fission180/make_ai_docs.py`; `test_ai_docs_contract` checks it).
- `pivy`'s dist-info is not in the prefix, so the staging report shows its version as `?`.
