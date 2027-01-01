# Fission 180 on the Quest: every library it needs, and how to get each one for Android

Wave-1 report, workstream W8/W2, key `dependencies`. Written 2026-12-14 on branch `experimental-vr`.
Target: Android arm64-v8a, API 29, NDK r26b (26.1.10909125), `libc++_shared.so`.
Nothing was built for this report. Scratch files: `.fission180-cache/quest-native/dependencies/`.

## What this means for the Quest (plain words)

- **No piece is a hard "no".** Everything Fission needs is either sold ready-made for Android or can be
  compiled for it. The parts that cannot come along at first are the heavy extras: simulation (FEM),
  point clouds and the native parts of manufacture (CAM).
- **Ready-made, the same versions Fission uses today:**
  - Qt 6.8.3 for Android, from Qt itself.
  - PySide6 6.8.3 and shiboken6 6.8.3 for Android, from Qt itself. The earlier study said only 6.9.1
    and newer existed. That was wrong: Android builds exist for every release from 6.8.0 to 6.11.3.
  - Python 3.11.14 for Android, from Chaquopy on Maven Central.
  - Khronos' OpenXR loader for Android, also on Maven Central.
- **We compile these ourselves:** OpenCASCADE 7.8.1 (officially supported on Android arm64), Boost,
  Xerces, ICU, yaml-cpp, fmt, FreeType, Coin, GLU, gl4es, pivy and numpy. *(Verifier: ICU is no
  longer needed by FreeCAD on Android, see the next point.)*
- **Easy savings:**
  - FreeCAD uses ICU only to ask "is this character a letter?", and that answer is compiled into
    ICU's code. Its 30.7 MB data file can be left out. *(Verifier, 2026-12-14: since this was
    written, wave 2 went further: on Android FreeCAD no longer uses ICU at all and asks Qt instead,
    `docs/fission180/core-patches.md` entry #23, `CMakeLists.txt:81-85`, `src/Base/Tools.cpp:25-34` and `:45` onward.)*
  - FreeCAD needs 34 of the 51 OpenCASCADE libraries in today's desktop build.
  - ~~Chaquopy's Python library is 5.4 MB, against 25.5 MB in today's desktop build.~~
    *Corrected by the verifier:* this is not a real saving. The desktop file is big because it
    carries debugging information (`file`: "with debug_info, not stripped"); stripped, it is
    5,766,776 bytes, against Chaquopy's 5,389,896. The code itself is about the same size
    (`size`: 6,033,071 bytes of text+data+bss on the PC, `llvm-size`: 5,662,452 for Chaquopy's).
- **Something to fix in Fission:** cutting a mesh with the "Uniform" fill uses a FreeCAD mesher that
  lives in the simulation libraries. On the Quest that call would fail. Fission already has another
  way to do the same fill, used for big cuts. It needs to be used here too.
- ~~**Blocker today:** Qt's own files cannot be downloaded in this sandbox.~~ *Resolved since
  (verifier, 2026-12-14):* the Qt mirror `qt.mirror.constant.com` is now allowed. Qt 6.8.3 for
  Android, the host Qt and both 6.8.3 Android wheels are downloaded
  (`.fission180-cache/android/aqtinstall.log`, `.fission180-cache/android/wheels/`), and their
  sha256 match the ones in this report.
- **Two traps found (details in section 6):**
  - Chaquopy's Python library has no SONAME, its internal name. If FreeCAD is linked against it the
    usual CMake way, every library records a path on the build machine, and the headset cannot load
    it. I tested this in the sandbox.
  - PySide6's Android wheels are compiled for Android 14 (API 34). *Now measured by the verifier*
    (`.note.android.ident` of `libpyside6.abi3.so`, `QtCore.abi3.so`, `libshiboken6.abi3.so`: API 34,
    NDK r26b 10909125). The Quest then needs a Horizon OS built on Android 14 (v76 or later, from a
    search summary of Meta's docs: **unverified**).

---

## 1. The six questions

### 1.1 Python 3.11 for Android, and which Python PySide6's wheels expect

| Option | 3.11 available? | Evidence | Fit for Fission |
|-|-|-|-|
| **Chaquopy's prebuilt Python, Maven Central `com.chaquo.python:target`** | Yes: 3.11.0-2, 3.11.6-0, 3.11.10-0, 3.11.10-1, **3.11.14-0**, 3.11.17-0 | `https://repo1.maven.org/maven2/com/chaquo/python/target/maven-metadata.xml` (read). 3.11.14-0 has `target-3.11.14-0-arm64-v8a.zip` (6,358,349 bytes, sha1 `cb52fcbd912fe4e8abe491a3bb22e0621555a28e`, sha256 `b92651286e61d3e72b8fcb23289d6a2eb243b9c2b8ee7bde9a350f8923e481a1`), `-stdlib.zip` and `-stdlib-pyc.zip` (4,819,241 bytes; size **unverified**: Maven Central answered the verifier with HTTP 429). | **Recommended.** It is the same 3.11.14 as `pixi.lock:347`. MIT licence (`chaquo/chaquopy` `LICENSE.txt`). |
| python-for-android (Kivy) recipe | Possible by pinning. Default is now 3.14.2 | `kivy/python-for-android` `pythonforandroid/recipes/python3/__init__.py:57` (`version = '3.14.2'`), `:207-208` (a 3.11 patch), `:394` (`INSTSONAME=libpython3.11.so`-style soname), `:66` (needs hostpython3, sqlite3, openssl, libffi) | It builds for its own app framework (`pyside6-android-deploy` drives it through buildozer: `deployment-pyside6-android-deploy.rst:6-12`). That framework does not fit our OpenXR activity. Only worth taking its recipe ideas. |
| BeeWare Python-Android-support | 3.7-3.10, "experimental" 3.11 | `beeware/Python-Android-support` `README.rst:1-11`: "This project has been archived ... that role is now performed by Chaquopy" | No |
| BeeWare mobile-forge (wheels) | No Android | `beeware/mobile-forge` `README.md:1-24`: semi-retired, "currently only tested for iOS" | No |
| CPython's own Android support (PEP 738) | **No.** It starts at 3.13 | `python/peps` `pep-0738.rst:9` (`Python-Version: 3.13`), `:19` ("Tier 3 support in Python 3.13"). `Android/README.md` exists at `v3.13.0` but returns HTTP 404 on branch `3.11`. 3.14's `Doc/using/android.rst:45-47` points to official Android downloads on python.org. | Only if Fission moves to Python 3.13+ and PySide6 6.12 (`cp310-abi3`). That is a big jump; not now. |
| Self-build CPython 3.11.14 with NDK r26b (as Qt does) | Yes, unofficially | 3.11's `configure.ac:539-540` knows `*-*-linux-android*`, `:1174-1191` reads the API level, `:5718-5720` "On Android and Cygwin the shared libraries must be linked with libpython". PySide's script: `tools/cross_compile_android/templates/cross_compile.tmpl.sh:23-29` (`--enable-shared`, `INSTSONAME=libpython3.11.so`). Prebuilt OpenSSL/libffi/sqlite/xz/bzip2 for Android: `beeware/cpython-android-source-deps` (README; Chaquopy's `target/README.md` uses them for 3.12 and older). | Fallback. Gives r26b throughout and a proper SONAME, but means more work. |

**What Chaquopy's 3.11.14-0 contains** (measured: downloaded, `llvm-readelf` from NDK r26b):

- `jniLibs/arm64-v8a/`: `libpython3.11.so` (5,389,896 bytes), `libcrypto_python.so`, `libssl_python.so`,
  `libsqlite3_python.so`, and three `*_chaquopy.so` stubs.
- `lib-dynload/arm64-v8a/`: 59 standard-library modules, among them `_ssl`, `_ctypes`, `_sqlite3`,
  `_lzma`, `_bz2`, `_decimal`, `_hashlib`, `zlib`, `pyexpat` and `_socket`.
- `include/python3.11/`: the headers. `PY_VERSION "3.11.14"`.
- `pyconfig.h`: `ANDROID_API_LEVEL 24`, `Py_DEBUG` undefined, `Py_ENABLE_SHARED 1`, `WITH_PYMALLOC 1`.
  This is a normal release build.
- `libpython3.11.so`: `NEEDED` lists only `libm.so`, `libdl.so` and `libc.so`, so there is **no C++
  runtime and no NDK-version clash** with r26b. It has **no `SONAME` entry**. Its Android note says
  API 24 and NDK "r27d", build 13750724.

**ABI with PySide6's `cp311 android_aarch64` wheels:**

- Qt's CI builds the wheels with `tools/cross_compile_android/main.py`. The command is in
  `coin/instructions/execute_android_instructions.yaml:35`.
- That script clones CPython branch `"3.11"` (`main.py:23`, `:246-251`). It cross-builds it with
  `--enable-shared` and `INSTSONAME=libpython3.11.so` (`cross_compile.tmpl.sh:24`, `:28`), then links
  every wheel library with `-lpython3.11` (`templates/toolchain_default.tmpl.cmake:45-49`).
- So the wheels' libraries need a file called `libpython3.11.so`. Chaquopy's file has exactly that
  name.
- Both are release (non-debug) builds of CPython 3.11, so they share the cp311 ABI. CPython keeps the
  ABI stable inside 3.11.x; that is the general CPython rule, not re-read here.
- *Measured by the verifier (2026-12-14)* on the downloaded 6.8.3 wheels with NDK r26b `llvm-readelf -d`:
  `libshiboken6.abi3.so`, `Shiboken.abi3.so`, `libpyside6.abi3.so`, `QtCore.abi3.so` and
  `QtWidgets.abi3.so` all have `NEEDED [libpython3.11.so]` (plain name, the one Chaquopy's file has),
  plus `libc++_shared.so`, and `RUNPATH [$ORIGIN:$ORIGIN/Qt/lib]`.
- **Not verified on a device** (still true: nothing has been loaded on a headset yet).

### 1.2 PySide6 / shiboken6 for Android on download.qt.io

Directory pages read:

- `https://download.qt.io/official_releases/QtForPython/pyside6/`
- `https://download.qt.io/official_releases/QtForPython/shiboken6/`
- `https://download.qt.io/official_releases/QtForPython/` (also has `pyside6-essentials/`,
  `pyside6-addons/`, `shiboken6-generator/`, and others)

| PySide6 / shiboken6 | Tag | Size (aarch64) | Date | Qt inside | NDK used (PySide's script) | Default compile API | Python |
|-|-|-|-|-|-|-|-|
| 6.8.0, 6.8.0.1, 6.8.0.2 | cp311-cp311 | 75M | Oct 2024 | 6.8.0 | r26b | 34 | 3.11 |
| 6.8.1.1 | cp311 | 67M | 02-Jan-2025 | 6.8.1 | r26b | 34 | 3.11 |
| 6.8.2, 6.8.2.1 | cp311 | 67M | Jan/Feb 2025 | 6.8.2 | r26b | 34 | 3.11 |
| **6.8.3** | **cp311** | **68M (71,245,224 B)** | **27-Mar-2025** | **6.8.3** | **r26b** | **34** | **3.11** |
| 6.9.0 - 6.9.3 | cp311 | 66-75M | Apr-Sep 2025 | 6.9.x | r27c | 35 | 3.11 |
| 6.10.0 - 6.10.3 | cp311 | 76-77M | Oct 2025-Apr 2026 | 6.10.x | r27c | 35 | 3.11 |
| 6.11.0 - 6.11.3 | cp311 | 80M | Mar-Oct 2026 | 6.11.x | r27c | 35 | 3.11 |
| 6.12.0, 6.12.1 | cp310-abi3 | 86M | Oct/Dec 2026 | 6.12.x | r28c | (not read) | 3.10+ stable ABI |

x86_64 wheels exist for every one of these releases. shiboken6 has a matching Android wheel for
every release from 6.8.0 to 6.12.1; 6.8.3's is 204K.

- **"Qt inside":** the wheel carries the Qt for Android libraries and plugins of its own version.
  PySide's buildozer recipe copies `PySide6/Qt/lib` and the plugins out of the wheel
  (`sources/pyside-tools/deploy_lib/android/recipes/PySide6/__init__.tmpl.py:32-35`, `:55-61`). It
  also copies the NDK's `libc++_shared.so` (`:23-25`).
- **NDK and API columns:** read from `tools/cross_compile_android/android_utilities.py`
  (`ANDROID_NDK_VERSION`) and `main.py` (`--api-level` default) at each tag in
  `github.com/qtproject/pyside-pyside-setup`. Qt's own documented NDK, from
  `qtbase/doc/global/macros.qdocconf` at each tag:
  - 6.8.0 / 6.8.3: 26.1.10909125
  - 6.9.3: "26.1.10909125 and 27.2.12479018"
  - 6.10.x, 6.11.x: 27.2.12479018
  - 6.12.1: 30.0.16248370
- **6.8.3 checksums**, from the `.mirrorlist` pages:
  - PySide6 sha256 `fbb3c4572e2313010a5837635dd629b82622b3049966ec7de937e8aabd6706ff`
  - shiboken6 sha256 `dd19a61dc69d097b2283a842bd39295a40f2a1689dce854399edb233e27961a3` (208,964 bytes)
- **Verdict:** use **PySide6 / shiboken6 6.8.3** with Qt 6.8.3 and NDK r26b. This matches
  `pixi.lock:345` and `:355` and the plan's r26b. Moving to 6.9+ would move the whole APK to NDK r27c.
- **API 34 (measured by the verifier, 2026-12-14):** PySide's script defaults `--api-level` to 34 for 6.8.x
  (`main.py:107`), and Qt's CI does not override it (`execute_android_instructions.yaml:35`). The
  toolchain compiles with `--target=aarch64-linux-android34` (`toolchain_default.tmpl.cmake:13`, `:27`).
  The downloaded wheels confirm it: the `.note.android.ident` of `libpyside6.abi3.so`, `QtCore.abi3.so`,
  `QtWidgets.abi3.so`, `libshiboken6.abi3.so` and `Shiboken.abi3.so` says API **34**, NDK `r26b`
  `10909125`; the Qt library inside the wheel (`PySide6/Qt/lib/libQt6Core_arm64-v8a.so`) says API 28,
  r26b. So the wheel's own libraries need Android 14.
  - A web-search summary of Meta's docs says every Horizon OS release since v76 (April 2025) is Android
    14 / SDK 34. I could not read `developers.meta.com`: the host is not allowed here. (**unverified**)
- **What the wheels lack (corrected by the verifier, measured on the 6.8.3 wheels):**
  - The PySide6 wheel **does** carry C++ headers: 104 files under `PySide6/include/` (`pyside.h`,
    `pysideqobject.h`, `signalmanager.h`, ... and one folder per Qt module).
  - The shiboken6 Android wheel carries **no** headers (11 files: `libshiboken6.abi3.so`,
    `Shiboken.abi3.so`, `.py`/`.pyi` files, dist-info).
  - Neither wheel has CMake config files (no path containing `cmake`).
  - No Android `shiboken6-generator` wheel exists (its directory page lists no `android` file; 6.8.3
    has only win_amd64, manylinux aarch64/x86_64 and macOS wheels). So shiboken's headers must come
    from a desktop `shiboken6_generator` 6.8.3 package.
  - FreeCAD's finders fall back to `find_pip_package`, which asks the **host** Python's pip
    (`cMake/FreeCadMacros.cmake:273-299` when written). In a cross build that finds the wrong
    (desktop) package. *(Verifier: wave 2 has since patched this: on Android `find_pip_package`
    no longer runs pip, `cMake/FreeCadMacros.cmake:276-286`, core-patches #23.)*
  - So the FreeCAD Android build must pass `SHIBOKEN_INCLUDE_DIR`, `SHIBOKEN_LIBRARY`,
    `PYSIDE_INCLUDE_DIR` and `PYSIDE_LIBRARY` explicitly. That means shiboken's 6.8.3 headers from a
    desktop package, PySide6's headers from the Android wheel itself, and the Android `.so` files.
  - Or build with `FREECAD_USE_SHIBOKEN=OFF` / `FREECAD_USE_PYSIDE=OFF`
    (`SetupShibokenAndPyside.cmake:4-5`). FreeCAD then imports shiboken at run time and loses the C++
    Quantity converters (`src/Gui/PythonWrapper.cpp:206-260`).

### 1.3 numpy for Python 3.11 on Android

| Source | numpy for cp311 Android? | Evidence |
|-|-|-|
| PyPI | **No.** The only Android wheels are numpy **2.6.0rc1**, for cp313 / cp314 / cp315, tag `android_24_arm64_v8a`, uploaded 2026-12-08, `requires_python >=3.12` | `https://pypi.org/simple/numpy/` (JSON) and `https://pypi.org/pypi/numpy/2.6.0rc1/json` |
| Chaquopy | A recipe for numpy **1.26.2**, built against `chaquopy-openblas`. The binary wheel sits at `chaquo.com/pypi-13.1/` (not reachable here; **unverified**) | `chaquo/chaquopy` `server/pypi/packages/numpy/meta.yaml`. Chaquopy's wheels bring their own C++ runtime (`chaquopy-libcxx` version "180000" = LLVM 18 = NDK r27, `packages/chaquopy-libcxx/meta.yaml` and `version.sh`). That clashes with r26b's `libc++_shared.so` (LLVM 17: NDK r26b `__config`; `lib/clang/17`). |
| BeeWare mobile-forge | No (iOS only) | `beeware/mobile-forge` `README.md:21-24` |

**Recommendation: build numpy 1.26.4 (`pixi.lock:306`) ourselves**, with NDK r26b and a meson cross
file, **without BLAS**:

- `meson_options.txt:5` (`allow-noblas`, default true) gives numpy's internal fallback routines.
- numpy 1.26.4 contains C++ (`meson.build:3`: `'c', 'cpp', 'cython'`), so it must use r26b's
  `libc++_shared`.
- Needs host Python 3.11 plus Cython, meson and meson-python, and the target Python's headers and
  `libpython3.11.so`.
- Leaving out OpenBLAS keeps the APK smaller and avoids a second big library. Whether the slower
  linear algebra matters to Fission's 18 numpy files is for W7 to measure (guess: it does not; they
  do array and vector work).

### 1.4 pivy (Coin for Python)

- **Version:** 0.6.9 (`pixi.lock:325`), built from source with CMake. Fission uses only
  `from pivy import coin` (140 import lines in 82 files, AST scan of `src/Mod/Fission180/fission180`).
  SoQt and `pivy.gui` are not needed, and pivy's CMake skips them when SoQt is missing
  (`pivy` `CMakeLists.txt:11-19`).
- **Needs:**
  - SWIG >= 4.0 on the **host** (`CMakeLists.txt:7`).
  - Coin's CMake config (`:10`).
  - Python Interpreter (host) plus Development (target) (`:21`).
  - A host-Python helper run over Coin's headers (`:49`).
- **SWIG version matters.** Today's pivy carries SWIG runtime version 4: `grep -ao swig_runtime_data[0-9]+`
  on the AppImage's `pivy/_coin.so` gives `swig_runtime_data4`. FreeCAD refuses a mismatch and states
  "swig v4.4.x is not compatible with pivy built with swig <=4.3.x" (`cMake/FreeCAD_Helpers/SetupSwig.cmake:118-141`).
  So pin **SWIG 4.3.1** (`pixi.lock:377`) for pivy and FreeCAD alike. SWIG is not installed in this
  sandbox (`command -v swig`: not found). *(Verifier: still not on `PATH`, but W2 has since put a
  SWIG 4.3.1 at `.fission180-cache/android/host/swig-4.3.1/`. SetupSwig's lines moved when wave 2
  patched it, core-patches #23: the mismatch message is now at `SetupSwig.cmake:132-148`, and on
  Android the pivy check is skipped, `:107-113`.)*
- **Patch needed:**
  - pivy links its module against Python only on Windows (`interfaces/CMakeLists.txt:27-33`).
  - The NDK links with `-Wl,--no-undefined` by default (NDK r26b `build/cmake/flags.cmake:96-98`,
    `android-legacy.toolchain.cmake:515-517`; the legacy file is the default, `android.toolchain.cmake:46-55`).
  - CPython says Android extensions must link libpython (`configure.ac:5718-5720`).
  - So on Android `_coin.so` must link `libpython3.11.so`, by name (section 6.1).
- **FreeCAD side:** keep `FREECAD_CHECK_PIVY=OFF` for the cross build. It imports pivy with the host
  Python (`SetupCoin3D.cmake:41-81`, whose own comment reads "do not make pivy a host dependency for
  cross compiling").
  - SetupSwig's pivy import only warns when it fails (`SetupSwig.cmake:118-122`).
  - pivy must be built against the **same Coin** FreeCAD uses (`SetupCoin3D.cmake:75-80`).
- **Android upstream:** pivy and Coin have no Android documentation. Coin's OpenGL ES status is
  `coin3d/coin#449` (from the study). See Coin in the table (section 2).

### 1.5 OpenCASCADE 7.8 on Android

- **Version:** 7.8.1 (`pixi.lock:307`).
- **Officially supported:** "officially certified on ... Android (arm64)", from
  `Open-Cascade-SAS/OCCT` `dox/introduction/introduction.md:336` at tag `V7_8_1`.
- **Official build docs:** "Cross-compiling (Android)" in `dox/build/build_occt/building_occt.md:232-274`.
  They are old (NDK r12, the taka-no-me toolchain, armeabi-v7a, API 15 examples). OCCT also ships
  `adm/scripts/android_build.bat` (Windows/MinGW). That script sets `CMAKE_SYSTEM_NAME Android`,
  `BUILD_MODULE_Draw OFF`, `BUILD_MODULE_DETools OFF` and `USE_FREETYPE ON` (`android_build.bat:151-175`).
  The NDK's own `android.toolchain.cmake` with `ANDROID_STL=c++_shared` replaces all of that.
- **What OCCT's CMake does on Android:**
  - No Xlib (`CMakeLists.txt:429`).
  - `USE_OPENGL OFF` and `USE_GLES2 ON` (`:455-457`). FreeCAD does not use OCCT's renderer, so this
    does not matter.
  - Draw off (`:472-474`).
  - No TBB (`:739`).
- **What FreeCAD needs:** measured by following `NEEDED` from FreeCAD's Base, App, Gui and the
  modules Fission imports in the 1.1.4 AppImage. That gives 34 toolkits, 70,708,192 bytes on x86_64, of
  51 shipped:
  - TKBO, TKBRep, TKBin, TKBinL, TKBool, TKCAF, TKCDF, TKDE, TKDEGLTF, TKDEIGES, TKDESTEP, TKDESTL
  - TKFeat, TKFillet, TKG2d, TKG3d, TKGeomAlgo, TKGeomBase, TKHLR, TKLCAF, TKMath, TKMesh, TKMeshVS
  - TKOffset, TKPrim, TKRWMesh, TKService, TKShHealing, TKTopAlgo, TKV3d, TKVCAF, TKXCAF, TKXSBase, TKernel

  FreeCAD's list is in `cMake/FindOCC.cmake:93-136`. *(Verifier: that list is only the
  fallback path. With OCCT's CMake config, `OCC_LIBRARIES` is every toolkit OCCT installed,
  `FindOCC.cmake:20-23`; FreeCAD's own `conda` preset uses the fallback, `CMakePresets.json`
  `OCCT_CMAKE_FALLBACK` ON. So with the config path, either build only these toolkits or link with
  `--as-needed`; W3's script does the latter, `tools/fission180/android/freecad/build.sh:219-225`.
  The 34 are confirmed: same names and 70,708,192 bytes when rerun, also with SMESH and VTK left
  out of the walk.)*
- **Dependencies:** FreeType (TKService). RapidJSON is optional and header-only. *(Verifier:
  TKDEGLTF builds without it, but glTF reading and writing then report "glTF writer is unavailable
  - OCCT has been built without RapidJSON support", `src/RWGltf/RWGltf_CafWriter.cxx:1167` at
  V7_8_1; `USE_RAPIDJSON` defaults to OFF, `CMakeLists.txt:424`, so it must be turned on
  explicitly. Fission itself has no glTF export, AST/grep of `fission180/`.)* The lock has
  `rapidjson-1.1.0.post20240409`, `pixi.lock:357`.
- **Off:** FreeImage, FFmpeg, TBB, Draco, OpenVR, RapidJSON, Eigen (`CMakeLists.txt:419-427` defaults;
  corrected by the verifier: VTK is not in that list, it is decided by the toolkit list at `:520-522`).
- **Finding it from FreeCAD:** use OCCT's CMake config (`OCCT_CMAKE_FALLBACK=OFF`, `cMake/FindOCC.cmake:11-23`).

### 1.6 Qt 6.8 for Android, prebuilt, and the host tools

**Qt for Android 6.8.3, arm64.** Package `qt.qt6.683.android_arm64_v8a` (version
`6.8.3-0-202503201334`). Read from
`https://download.qt.io/online/qtsdkrepository/all_os/android/qt6_683/qt6_683_arm64_v8a/Updates.xml`.

- 5 archives, 46,460,788 bytes compressed, 375,184,420 unpacked. Built on a macOS 13 host with Clang.

| Archive (`6.8.3-0-202503201334<name>-MacOS-MacOS_13-Clang-Android-Android_ANY-ARM64.7z`) | Size | sha256 |
|-|-|-|
| qtbase | 15,489,377 | `83b195dc06e8543011c7a0abe4442789027bf110ba37d28dc2574d3401e537c1` |
| qtsvg | 172,044 | `fc2ac1f7d76da0706a04e58a2f4d74bad79724b22118c5aea0b22fba8aa32e76` |
| qtdeclarative | 25,265,692 | `fb69160afade9386dd5a93eabdf5c95e67fecfeb766b258be3fe360a725a0937` |
| qttools (UiTools) | 3,749,630 | `29d18aefd363b405f7f6ed7763d791bb309f31ea623118fee3565e6cbc61b285` |
| qttranslations | 1,783,845 | `2a906c8d5c4b2f20ec5050d42986b74edabc0a0127d986c0fe242b923eba3ddd` |

- **Add-ons for Android in the same repository (28 of them):** qtmultimedia is 15,202,398 bytes
  compressed; Fission's `neon_sound.py` probes for it, optionally. qtvirtualkeyboard is useful to W6
  for typing. There is **no QtWebEngine for Android**.
- **Every module FreeCAD asks for exists on Android:**
  - The modules: Core, Concurrent, Network, Xml, Widgets, OpenGL, OpenGLWidgets, PrintSupport, Svg,
    SvgWidgets, UiTools (`cMake/FreeCAD_Helpers/SetupQt.cmake:3-24`).
  - PrintSupport is built whenever Widgets is (qtbase `configure.cmake:1099-1104` at v6.8.3).
  - Qt for Android is **OpenGL ES only**: `opengl` = desktop **or** `opengles2`
    (`src/gui/configure.cmake:791-831`). That is the W1 question.
  - `GuiTools` and `LinguistTools` are host tool packages.
  - Leave `Test` out: `ENABLE_DEVELOPER_TESTS=OFF`.
- **Qt 6.8.3's Android requirements:**
  - NDK r26b 26.1.10909125
  - JDK 17
  - Android API 28 to 35
  - Platform 35, build-tools 35.0.1
  - Gradle 8.10, AGP 8.6.0

  Source: `qtbase/doc/global/macros.qdocconf:88-99` at v6.8.3, used by
  `qtdoc/doc/src/platforms/supported-platforms.qdocinc:106-138`, which adds: "It's recommended that Qt
  apps use the same NDK ... used for building the official Qt for Android libraries to avoid missing
  symbol errors". PySide's own doc says `platforms;android-34`, `build-tools;35.0.0`, `ndk;26.1.10909125`
  for Qt 6.8 (`deployment-pyside6-android-deploy.rst:63-69`).
- **aqtinstall 3.3.0**, already pinned by W2 in `tools/fission180/android/deps/qt-pyside/aqt-requirements.txt`:
  - Qt 6.7+ uses host `all_os` for Android, and Qt6 for Android "will not be functional unless you
    install the corresponding desktop version", hence `--autodesktop` (aqtinstall `docs/getting_started.rst:32-33`, `:302-308`).
  - Command: `aqt install-qt all_os android 6.8.3 android_arm64_v8a --autodesktop`. Add
    `-m qtmultimedia` if wanted. (Command shape from those docs; not run.)
  - Running it inside Qt's own online installer is not possible here, which is why aqt is used.
- **Host Qt 6.8.3** (`QT_HOST_PATH`: moc, rcc, uic, lrelease, androiddeployqt): package
  `qt.qt6.683.linux_gcc_64`, 202,102,995 bytes compressed / 1,593,496,119 unpacked, including an ICU
  archive (`.../linux_x64/desktop/qt6_683/qt6_683/Updates.xml`).
  - Lighter alternative: conda-forge `qt6-main 6.8.3` (`pixi.lock:355`, from the allowed conda
    registry). FreeCAD's own conda preset already sets `QT_HOST_PATH=$env{CONDA_PREFIX}`
    (`CMakePresets.json`, preset `conda`).
  - That conda's package carries every host tool Qt's Android CMake wants is a **guess**: its recipe
    was not readable here.
  - *(Verifier: W2 has since installed aqt's host Qt, `qtbase qtsvg qttools icu`, at
    `.fission180-cache/android/qt/6.8.3/gcc_64/`; `.f180-installed` there lists each archive's sha256.
    The Android archives' sha256 in that file match the table above.)*

**Host tools for the whole cross build:**

| Tool | Version | Why | In this sandbox? |
|-|-|-|-|
| Android NDK | r26b 26.1.10909125 | everything | yes (`.fission180-cache/android/sdk/ndk/26.1.10909125/source.properties`) |
| SDK platform + build-tools | android-35 + 35.0.1 (Qt 6.8.3 doc) | APK | script installs android-32 + 34.0.0 (`get_android_sdk.sh:19-20`): **raise it**. *(Verifier: the script now also names `QT_PLATFORM="android-34"`, `get_android_sdk.sh:24`; on disk only `platforms/android-32` and `build-tools/34.0.0` so far)* |
| JDK | 17 (Qt 6.8.3 doc) | Gradle / androiddeployqt | OpenJDK 21.0.13. Whether 21 is enough is a guess |
| Gradle / AGP | 8.10 / 8.6.0 | APK | no |
| CMake | >= 3.22 (`CMakeLists.txt:2`) | FreeCAD, OCCT, Coin | 3.28.3 |
| Ninja | any | | 1.11.1 |
| Python | 3.11 (build Python must match the target's minor) | FreeCAD's generators, pivy helper, numpy, CPython if self-built | 3.11.18 as `python3.11` (verifier: plain `python3` is 3.13.18 here, so scripts must name `python3.11`; W2's venv `.fission180-cache/android/venv` is 3.11.18) |
| Cython, meson, meson-python | numpy 1.26.4's | numpy | no |
| SWIG | **4.3.1** | pivy, FreeCAD's SWIG runtime check | no (verifier: since installed at `.fission180-cache/android/host/swig-4.3.1/`) |
| Host Qt | 6.8.3 | moc/rcc/uic/lrelease/androiddeployqt | no (verifier: since installed, `.fission180-cache/android/qt/6.8.3/gcc_64/`) |
| Host ICU 75.1 build | 75.1 | ICU cross-compile (`--with-cross-build`, ICU's documented way; **not re-read here**) | no (verifier: possibly no longer needed, FreeCAD's Android build drops ICU, core-patches #23) |
| patchelf | any | SONAME fix (section 6.1) | no |
| aqtinstall | 3.3.0 | Qt download | pinned by W2 |

---

## 2. Matrix: C/C++ libraries FreeCAD's CMake looks for

Sources:

- Every `find_package`, `pkg_check_modules` and `find_library` in `CMakeLists.txt`, `cMake/` and
  `src/**/CMakeLists.txt`: 116 lines (`grep`, scratch file `findpkg.txt`).
- What links what: `readelf -d` on the 1.1.4 AppImage's `lib/*.so`.

"Needed by" names the FreeCAD module, and the Fission feature where one depends on it. Fission
imports, from an AST scan of `fission180/`:

| Imported module | Files |
|-|-|
| FreeCAD | 400 |
| FreeCADGui | 216 |
| Part | 156 |
| pivy | 82 |
| Sketcher | 38 |
| numpy | 18 |
| PySide / PySide6 / shiboken6 | 14 / 7 / 12 |
| MeshPart | 5 |
| Import / Mesh / TechDrawGui | 3 each |
| Materials, SketcherGui, ImportGui, TechDraw, importDXF / importDWG (Draft), JointObject (Assembly) | 2 each |
| Fem, Path, ocl / opencamlib, PIL, keyring / secretstorage, Show, Fission180XR | 1 each |

| Library | pixi.lock | Needed by | Android upstream (evidence) | Known problems on Android | Get it by |
|-|-|-|-|-|-|
| **Python** | 3.11.14 (`:347`) | everything (`SetupPython.cmake:4`, `BUILD_DYNAMIC_LINK_PYTHON` ON at `InitializeFreeCADBuildOptions.cmake:22`) | Chaquopy prebuilt; CPython 3.11 cross-builds (section 1.1) | No SONAME in Chaquopy's lib (section 6.1) | **Prebuilt** (Chaquopy 3.11.14-0) |
| **Qt** | qt6-main 6.8.3 (`:355`) | Base/App: Core, Xml, Concurrent, Network. Gui: Widgets, OpenGL(+Widgets), PrintSupport, Svg(+Widgets), UiTools. Host: GuiTools, LinguistTools | Official (section 1.6) | GLES only; downloads are mirror-only (section 7) | **Prebuilt** via aqt |
| **Boost** | 1.86.0 (`:152-153`) | Base, App, Gui: program_options, regex, thread, date_time (`SetupBoost.cmake:6`); headers everywhere | b2 lists `android` as a `target-os` (`boostorg/build` `src/tools/features/os-feature.jam:12`, `:80` at `boost-1.86.0`). CMake build is unofficial ("the officially supported way ... remains with b2", `boostorg/cmake` `README.md:6-7`) | None known. The AppImage ships 44 Boost libraries; FreeCAD's Base, App and Gui link only these four (`readelf`). Verifier: so do all 25 module libraries Fission needs except `MeshPart.so`/`MeshPartGui.so`, which also link atomic, chrono, filesystem and serialization, listed among SMESH's libraries in their `NEEDED`; without SMESH, four should suffice (guess until W3 links) | **Build** with b2 or CMake, 4 libraries only |
| **Xerces-C** | 3.3.0 (`:409`) | Base (document XML), bundled libE57Format (Points, `src/3rdParty/libE57Format/CMakeLists.txt:80`) | CMake build; transcoder picked from icu / gnuiconv / iconv (`cmake/XercesTranscoderSelection.cmake:27-92`), net accessor socket/curl (`XercesNetAccessorSelection.cmake`) | Bionic's `iconv` exists only from API 28 (NDK r26b `sysroot/usr/include/iconv.h:59`, `__INTRODUCED_IN(28)`); fine at 29. Use `-Dtranscoder=icu` (ICU is built anyway) or `iconv`; `-Dnetwork-accessor=socket` or off. Verifier: W2 chose `-Dtranscoder=iconv`, no ICU (`tools/fission180/android/deps/xerces-c/build.sh:18-22`, `:107`) | **Build** |
| **ICU** (uc, i18n) | 75.1 (`:125`) | Base only: `Base/Tools.cpp:25-95` (`u_charType`, `icu::UnicodeString`), required by `CMakeLists.txt:81` | ICU cross-compiles (ICU docs, **not re-read here**) | `u_charType` reads a table compiled into the code (`icu4c/source/common/uchar.cpp:36-51` at `release-75-1`), so the **30,741,448-byte data library** (AppImage `libicudata.so.75.1`) is not needed. Link ICU's stub data. i18n is linked but unused (guess from grep). **Superseded (verifier):** wave 2 removed ICU from FreeCAD's Android build: `find_package(ICU)` is skipped on Android (`CMakeLists.txt:81-85`) and `getIdentifier` asks Qt's `QChar` there (`src/Base/Tools.cpp:25-34` and `:45` onward), core-patches #23 | ~~**Build** with stub data~~ not needed by FreeCAD on Android (W2 still has `deps/icu/build.sh`; whether anything uses it is for the coordinator) |
| **zlib** | 1.3.1 (`:439`) | Base, zipios, FreeType | NDK system library `libz.so` (NDK r26b `sysroot/usr/lib/aarch64-linux-android/29/`) | none | **NDK** |
| **fmt** | 12.0.0 (`:82`); FreeCAD fetches 11.1.4 if missing (`SetupLibFmt.cmake:36-38`) | Base, App | portable C++ (`fmtlib/fmt` README "Portability") | FetchContent needs GitHub at configure time | **Build** 12.0.0, `FREECAD_USE_EXTERNAL_FMT=ON` |
| **yaml-cpp** | 0.8.0 (`:437`) | Gui, Material, Assembly (AppImage `NEEDED`) | plain C++/CMake (`jbeder/yaml-cpp` `CMakeLists.txt:24-25`); no Android doc | none known (guess) | **Build** shared, tools/tests off |
| **Eigen** | 3.4.0 (`:76`) | Sketcher, Mesh; FlatMesh needs >= 3.4 (`SetupEigen.cmake:14-18`) | header-only | none | **Headers** |
| **FreeType** | 2.14.1 (`:94`) | Part (ShapeString, `Part.makeWireString`, Fission's text tools), OCCT TKService, Coin text | already being built by W2 (`tools/fission180/android/deps/freetype/build.sh`) | none | **Build** (in progress) |
| **OpenCASCADE** | 7.8.1 (`:307`) | Part and everything above it (section 1.5) | Official arm64 | 34 of 51 toolkits needed | **Build** |
| **Coin** | coin3d 4.0.3 (`:54`) | Gui (every 3D view), pivy, Fission180XR | No Android docs | 4.0.3 needs Boost headers and has no EGL glue (`coin` `CMakeLists.txt:178` at v4.0.3). 4.0.9 has EGL glue but no Boost, `COIN_BUILD_EGL` (`CMakeLists.txt:119-120`, `:219-246` at v4.0.9). That glue calls `eglBindAPI(EGL_OPENGL_API)` (`src/glue/gl_egl.cpp:225`, `:306`), which Android's EGL does not offer (guess; Android EGL is ES-only), and resolves GL names through `eglGetProcAddress` (`:502`): both need the W1 patch. Turn off runtime `dlopen` of FreeType, zlib, GLU, OpenAL and simage (`CMakeLists.txt:102-109`) and `HAVE_SOUND`; link FreeType and zlib directly | **Build** (version: W1 decides; 4.0.9 recommended). pivy must use the same one |
| **OpenGL** (+GLU) | libgl 1.7.0, libglu 9.0.3 (`:189`) | Gui, every `*Gui` module; `SetupOpenGL.cmake:11-19` **stops** with no GLU; MeshGui links GLU (`src/Mod/Mesh/Gui/CMakeLists.txt:11`) | gl4es: "known to work on ... Android" and "Standard GLU do works without any issues" (`ptitSeb/gl4es` `README.md:11`, `:61-64`) | FreeCAD calls **no** `glu*` function (grep: 0 hits in Base/App/Gui/Mod) but includes `GL/glu.h` in ~~8~~ **6** files (corrected by the verifier: `GLBuffer.cpp`, `View3DInventorViewer.cpp`, `Quarter/SoQTQuarterAdaptor.cpp`, `SoFCOffscreenRenderer.cpp`, Mesh's `SoFCMeshObject.cpp` and `SoFCIndexedFaceSet.cpp`; 9 include lines counting macOS's `OpenGL/glu.h` in 3 of them) | **Build** gl4es (W1) + GLU 9.0.3 or ptitSeb/GLU against gl4es headers |
| **SWIG** (host tool) | 4.3.1 (`:377`) | configure check when `BUILD_SKETCHER` (`SetupSwig.cmake:11-22`), pivy | host only | must stay 4.3.x (section 1.4) | **Host install** |
| **Shiboken6 / PySide6** (C++ side) | pyside6 6.8.3 (`:345`) | Gui's PythonWrapper (optional link) | Android wheels (section 1.2) | headers and CMake config probably missing; host-pip lookup | **Prebuilt** + explicit paths, or OFF |
| PyCXX | bundled (`src/3rdParty/PyCXX`) | Base, App | n/a | none | in tree |
| zipios++ | bundled (`SetupZipIos.cmake:17-64`) | Base | n/a | none | in tree |
| libE57Format | bundled | Points | n/a | needs Xerces | in tree |
| Microsoft GSL | git submodule `src/3rdParty/GSL` | Gui, Start (`src/Gui/CMakeLists.txt:3-11`) | header-only | ~~**empty in this checkout**~~ checked out since (verifier: `find src/3rdParty/GSL -mindepth 1`: 58 entries) | in tree |
| OndselSolver | git submodule | Assembly (Fission's joints: `joints.py` imports JointObject/UtilsAssembly) | plain C++ (guess) | ~~**empty in this checkout**~~ checked out since (verifier: 742 entries) | in tree |
| **OpenXR loader** | bundled trimmed Khronos 1.1.49, **Android files left out** (`src/3rdParty/OpenXR-SDK/CMakeLists.txt:4-11`) | Fission180XR | Khronos' Android loader on Maven Central: `org.khronos.openxr:openxr_loader_for_android` 1.1.49 `.aar` (3,889,904 bytes, sha256 `9a731db8a21bfc5c4be47c8862a508a2e4db3d7167062dc65683cedf7563f0cd`); versions up to 1.1.65 | `Fission180XR/CMakeLists.txt:20-22` requires desktop `OpenGL::GL` | **Prebuilt** AAR, or restore Khronos' Android sources (W4) |
| pybind11 | 3.0.1 (`:338`) | only CAM and FlatMesh (`InitializeFreeCADBuildOptions.cmake:218-220`) | header-only | none | headers, **only if** CAM or FlatMesh is on |
| SMESH (bundled 7.7.1 / conda 9.9.0.0 `:371`) + **VTK** 9.3.1 (`:394`) + MEDFile + **HDF5** 1.14.3 (`:121`) | | FEM and **MeshPart**: `BUILD_FEM OR BUILD_MESH_PART` forces SMESH on (`InitializeFreeCADBuildOptions.cmake:206-216`), which needs VTK, MEDFile and HDF5 (`SetupSalomeSMESH.cmake:13-143`) | VTK has an Android build path (not read here) | Very large. MeshPart's C++ already works without SMESH: it throws "SMESH is not available on this platform" (`src/Mod/MeshPart/App/Mesher.cpp:248-249`) and keeps the OCC "Standard" mesher | **Leave out.** Wave 2: small CMake patch so `BUILD_MESH_PART` does not force SMESH (`FISSION180:` + core-patches entry). Verifier: done since, `InitializeFreeCADBuildOptions.cmake:206-219` (`BUILD_FEM OR (BUILD_MESH_PART AND NOT ANDROID)`), core-patches #23 |
| NETGEN | (conda) | FEM | | | leave out (`BUILD_FEM_NETGEN` default OFF off Windows, `:196`) |
| PCL | 1.15.0 (`:320`) | ReverseEngineering | | | leave out (`FREECAD_USE_PCL` OFF, `:197`) |
| Spnav / X11 / 3Dconnexion | libspnav 1.1 (`:237`) | Gui's 3D mouse | n/a | | not found on Android, skipped (`SetupSpaceball.cmake`) |
| OpenSSL + CURL | openssl 3.6.0 (`:316`) | **Cloud** module only (`src/Mod/Cloud/CMakeLists.txt:10-56`), `BUILD_CLOUD` OFF (`:162`) | | | not needed. Python's `ssl` (Fission's AI) brings its own (`libssl_python.so` in Chaquopy) |
| OpenMP | llvm-openmp | FEM (optional, `src/Mod/Fem/App/CMakeLists.txt:237`) | | | leave out |
| libarea, KDL | bundled | CAM, Robot | | | leave out at first |
| TBB, zstd | tbb-devel 2022.3.0 (`:381`) | not referenced by FreeCAD's CMake (grep: 0) | | | not needed |
| C++ runtime | | everything | NDK r26b `libc++_shared.so` (LLVM 17) | must be the **only** one in the APK | **NDK** |

## 3. Matrix: Python packages with native code

| Package | pixi.lock | Needed by | Android upstream | Get it by |
|-|-|-|-|-|
| **PySide6 + shiboken6** | 6.8.3 (`:345`) | all UI. Fission uses QtCore, QtGui, QtWidgets, QtSvg, QtOpenGL, QtOpenGLWidgets, and (optional probe) QtMultimedia (grep of `from PySide…`) | Official `cp311 android_aarch64` wheels (section 1.2) | **Prebuilt** wheels 6.8.3 |
| **pivy** | 0.6.9 (`:325`) | 82 Fission files; FreeCAD Gui Python, Sketcher, Draft, Assembly | none | **Build** (section 1.4) |
| **numpy** | 1.26.4 (`:306`) | 18 Fission files; PartDesign WizardShaft, MeshPart flattening (lazy imports) | none for cp311 (section 1.3) | **Build**, no BLAS |
| Python's own native modules (`_ssl`, `_ctypes`, `_sqlite3`, `_lzma`, `_bz2`, `_decimal`, `zlib`, `pyexpat`…) | inside Python 3.11.14 | Fission's AI (`ai/providers/_common.py:27` `import ssl`), `vr_scene.py:109-133` (`ctypes`), the standard library | in Chaquopy's target (section 1.1 list) | **Prebuilt** with Python |
| FreeCAD's and Fission's own extension modules (`FreeCAD`, `Part`, `Fission180XR`…) | (built from this repo) | | | W3 / W4 |
| PyYAML | 6.0.3 (`:353`) | Material (`src/Mod/Material/materialtools/MaterialModels.py:31`, lazy). *Verifier: `MaterialModels.py:31` is a top-level import, not lazy, but nothing in `src/` imports `MaterialModels` (grep: only `Material/CMakeLists.txt:23` installs it); the lazy one is `materialtools/cardutils.py:370`, inside a function* | pure-Python mode works without its C extension. *Verified: `yaml/__init__.py:12-15` in the AppImage's PyYAML wraps `from .cyaml import *` in `try ... except ImportError`* | **pure Python** (no `_yaml`) |
| Pillow | 12.0.0 (`:323`) | Fission `simulation_results_panels.py` (simulation only) | Chaquopy recipe exists (not checked) | **leave out** with simulation |
| opencamlib (`ocl`) | 2023.01.11 (`:309`) | Fission `manufacture_engine.py` (CAM) | | **left out**: `manufacture_ocl.py` answers in its place (2026-12-31) |
| keyring / secretstorage → cryptography | cryptography 46.0.3 (`:64`) | Fission `secrets_store.py` (desktop keyrings) | | **replace** with Android Keystore (W6) |
| lxml, shapely, scipy, matplotlib, pandas, vtk, ifcopenshell, gmpy2 | in lock | BIM, Plot, FEM, others; not imported by Fission (AST scan) | | **leave out** |

## 4. What to leave out at first, and what that costs Fission

| Left out | Libraries saved | Fission feature affected (evidence) |
|-|-|-|
| FEM (`BUILD_FEM=OFF`) | SMESH, VTK, HDF5, MEDFile, NETGEN, OpenMP, CalculiX (a child process, not possible on the Quest as is) | `simulation.py` (imports Fem, ObjectsFem, femmesh…), `simulation_results_panels.py` (PIL) |
| SMESH under MeshPart (CMake patch) | as above | `mesh.py:814-815`: "Uniform" fill of a cut cap with <= 6 loops and <= 120 corners (`mesh.py:679-680`) calls `MeshPart.meshFromShape(Shape=…, MaxLength=…)`, which is the **Mefisto** (SMESH) mesher (`AppMeshPartPy.cpp:523-530`). Without SMESH it raises "SMESH is not available on this platform". Wave 2: fall back to the existing `core.split_long_edges` path (`mesh.py:816-826`). All other Fission `meshFromShape` calls use `LinearDeflection`, the OCC "Standard" mesher (`AppMeshPartPy.cpp:485-498`; `export.py:273`, `mesh.py:1235`, `plastic_advice.py:362`, `ai/actions/analysis_actions.py:528`, `ai/actions/verify_actions.py:795`) and keep working |
| CAM (`BUILD_CAM=OFF`) | libarea, pybind11, opencamlib | `manufacture_engine.py` (in the APK since 2026-12-31: `BUILD_CAM=ON`, without opencamlib) |
| FlatMesh, Points, ReverseEngineering, Inspection, BIM, OpenSCAD, Robot, Web, Cloud, Test | pybind11, E57 (Points), PCL, VTK | none found in Fission's imports |
| OpenBLAS | a large math library | numpy linear algebra speed (W7 to measure) |
| ICU data | 30.7 MB | none (section 2, ICU row; since wave 2, all of ICU is left out on Android) |

Modules Fission does need, with FreeCAD's own module rules (`CheckInterModuleDependencies.cmake:20-43`):

- Part, which needs Material
- PartDesign, which needs Sketcher
- Sketcher
- Mesh and MeshPart (MeshPart without SMESH)
- Import, which needs Part and PartDesign
- TechDraw, which needs Part, PartDesign, Spreadsheet, Measure and Import
- Draft, which needs Sketcher and TechDraw (Fission's `importDXF` / `importSVG` / `importDWG`)
- Spreadsheet, which needs Draft
- Measure
- Assembly, which needs Part, PartDesign and Spreadsheet (`CheckInterModuleDependencies.cmake:20`;
  corrected by the verifier: OndselSolver is the git submodule Assembly's C++ uses, not one of these
  module rules)
- Show
- Fission180 and Fission180XR

None of them adds a C/C++ library beyond the table above.

## 5. Build order

One big build at a time, under `flock .fission180-cache/android/build.lock`, with `-j2` (plan section 4.5).

| Stage | What | Needs | Notes |
|-|-|-|-|
| 0 host | NDK r26b; SDK platform 35 + build-tools 35.0.1; JDK 17; CMake >= 3.22; Ninja; Python 3.11 + Cython + meson + meson-python; **SWIG 4.3.1**; patchelf; host Qt 6.8.3; host ICU 75.1 build | | table in section 1.6 |
| 1 prebuilt | Qt 6.8.3 Android (5 archives, + qtmultimedia / qtvirtualkeyboard if wanted); PySide6 + shiboken6 6.8.3 `android_aarch64`; Chaquopy `target` 3.11.14-0 (`arm64-v8a.zip`, `stdlib-pyc.zip`) + SONAME fix; Khronos OpenXR loader AAR 1.1.49; NDK `libc++_shared.so`, `libz.so` | stage 0; **a Qt mirror host** (section 7) | no compiling |
| 2 leaves | Eigen, GSL, RapidJSON (headers); fmt 12.0.0; yaml-cpp 0.8.0; FreeType 2.14.1 (in progress); ICU 75.1 (stub data); Boost 1.86.0 (4 libs); **gl4es** (W1) | stage 0 | independent of each other |
| 3 | Xerces-C 3.3.0 (ICU or iconv); **OCCT 7.8.1** (FreeType, RapidJSON); GLU 9.0.3 (gl4es headers); **Coin** (gl4es + GLU headers, FreeType, zlib) | stage 2 | OCCT is the longest compile (guess) |
| 4 | **numpy 1.26.4** (Python headers + `libpython3.11.so`); **pivy 0.6.9** (Coin, Python, host SWIG) | stages 1, 3 | |
| 5 | FreeCAD 1.1.4 + Fission (bundled PyCXX, zipios, OndselSolver, OpenXR) with `FREECAD_CHECK_PIVY=OFF`, `ENABLE_DEVELOPER_TESTS=OFF`, the module set of section 4, explicit Shiboken/PySide paths | stages 1-4 | W3 |
| 6 | APK: androiddeployqt / Gradle; one copy of each Qt library (the wheel's), one `libc++_shared.so` | stage 5 | W4 |

Critical path: gl4es (W1), then Coin, then pivy, then FreeCAD Gui. OCCT and Boost can be built while
W1 is still deciding.

*Verifier's notes on this table (2026-12-14):* stage 1's "Qt mirror host" is no longer a blocker
(section 7.1) and its Qt and wheel downloads are done; ICU (stages 0 and 2) is no longer needed by
FreeCAD on Android (core-patches #23) and Xerces was built with iconv (W2); OCCT needs
`-DUSE_RAPIDJSON=ON` passed explicitly for glTF (default OFF, section 1.5); W2's prefix
(`.fission180-cache/android/prefix/arm64-v8a/lib`) already holds fmt, FreeType, Xerces-C, yaml-cpp and
Boost's CMake files.

## 6. Traps found

### 6.1 Chaquopy's `libpython3.11.so` has no SONAME (measured)

`llvm-readelf -d` shows no `SONAME` (section 1.1). I tested with NDK r26b's clang in
`.fission180-cache/quest-native/dependencies/soname-test/`:

- A library linked against it **by full path** (what CMake does with `Python3_LIBRARIES`) records
  `NEEDED [/home/user/…/chaquopy-3.11.14-0/x/jniLibs/arm64-v8a/libpython3.11.so]`, a build-machine
  path.
- Linked with `-L<dir> -lnosoname` it records `NEEDED [libnosoname.so]`.

Fix: before anything links against it, run `patchelf --set-soname libpython3.11.so` on the library,
or link with `-L … -lpython3.11`. Chaquopy's own `lib-dynload` modules record the plain name
`libpython3.11.so`, as PySide's wheels do. Android refusing absolute `NEEDED` paths at load time is
from memory (guess). The recorded path is measured.

### 6.2 PySide6 6.8.x Android wheels: compiled for API 34 (measured by the verifier)

See section 1.2: the 6.8.3 wheels' own libraries carry API 34 in their Android note (NDK r26b);
the Qt libraries inside carry API 28. So the APK's `minSdkVersion` should be 34 (the plan already
says so, `docs/superpowers/plans/2026-12-14-quest-native.md` section 2). Luca's Quest must be on
Horizon OS v76 or newer (Android 14, from a search summary of Meta's docs, not read directly:
**unverified**).

### 6.3 Only one copy of Qt and of `libc++_shared.so`

- The PySide6 wheel carries Qt 6.8.3's Android libraries (recipe lines 32-35). aqt's Qt 6.8.3 for
  Android carries the same libraries.
- Build FreeCAD against aqt's headers and CMake files, and ship one set. ~~Whether the two sets are
  byte-identical is a guess (same version and same Qt CI).~~ *Measured by the verifier:* every
  library present in both (17 `.so` files: aqt installed only qtbase, qtsvg, qttools and
  qttranslations) has the same sha256 in the wheel's `PySide6/Qt/lib/` and in
  `.fission180-cache/android/qt/6.8.3/android_arm64_v8a/lib/`. Qt keeps the binary interface stable
  within 6.8.x either way.
- Everything compiled here uses r26b's `libc++_shared.so`. Do not mix in Chaquopy's or BeeWare's C++
  wheels, which bring LLVM 18 (section 1.3).

### 6.4 Cross-build checks that run the host Python

These must be switched off or given explicit paths, because the host Python cannot import Android
modules:

- `SetupCoin3D.cmake:41-81` (pivy version)
- `SetupSwig.cmake:107-158` (pivy's SWIG runtime; only a warning when pivy cannot be imported, but a
  `FATAL_ERROR` if a host pivy imports with a different runtime, `:130-148`)
- `SetupShibokenAndPyside.cmake:133-150` (only a warning)
- `find_pip_package` (`FreeCadMacros.cmake:273`)
- *Added by the verifier:* `cMake/FindMatplotlib.cmake:16` (host `import matplotlib`; only a message,
  Plot module, `SetupMatplotlib.cmake:4-11`).
- *Verifier: since this was written, wave 2 put the SetupSwig, SetupShibokenAndPyside and
  `find_pip_package` runs inside `if(ANDROID)` / `if(NOT ANDROID)` (core-patches #23), which moved
  their line numbers (now `SetupSwig.cmake:107-113`, `SetupShibokenAndPyside.cmake:132-134`,
  `FreeCadMacros.cmake:276-286`). The pivy check still relies on `FREECAD_CHECK_PIVY=OFF` (default ON,
  `InitializeFreeCADBuildOptions.cmake:18`).*

## 7. Blockers

1. **Qt's files cannot be downloaded in this session.** `download.qt.io` serves directory pages,
   `Updates.xml`, `.sha256` and `.mirrorlist`. Every real file answers `302` to a mirror. For example:
   - `…/shiboken6-6.8.3-6.8.3-cp311-cp311-android_aarch64.whl` → `https://qt.mirror.constant.com/…`
   - `…/6.8.3-0-202503201334qtbase-…-ARM64.7z` → `https://qt.mirror.constant.com/…`

   The proxy refuses the mirror: "403 Forbidden (agent proxy: no rule or network setting allows this
   host)". aqtinstall downloads through the same mirrors. **Needed:** allow one Qt mirror host in the
   Fission-180 environment (the one `download.qt.io` picks here is `qt.mirror.constant.com`; the
   `.mirrorlist` page lists 11 others), or copy the files in from Luca's PC.
   **Resolved since (verifier, 2026-12-14):** `qt.mirror.constant.com` is allowed now (plan section 2);
   `.fission180-cache/android/aqtinstall.log` shows the Android archives downloaded from it, and
   `HEAD` requests to it return the archive sizes in section 1.6. The verifier re-counted the
   mirrorlist: 12 mirror links, `qt.mirror.constant.com` plus 11 others.
2. `doc.qt.io` and `developers.meta.com` are not reachable (DNS refused by the session). Qt facts here
   come from Qt's doc **sources** on GitHub; Meta facts from a search summary. (Not rechecked by the
   verifier.)
3. Maven Central answered `429` (rate limit) twice. Build scripts should retry with backoff and cache
   downloads. (Verifier: reproduced, a listing request got "HTTP 429 ... exceeded rate limits".)
4. ~~`src/3rdParty/GSL` and `src/3rdParty/OndselSolver` (and `src/Mod/AddonManager`) are empty
   submodules in this checkout.~~ *Resolved since for GSL and OndselSolver* (verifier: 58 and 742
   entries); `src/Mod/AddonManager` is still empty (0), which Fission does not need for the Quest.
   Gui will not configure without GSL (`src/Gui/CMakeLists.txt:3-11`).

## 8. Corrections to earlier documents

- **Wheel versions.** `docs/fission180/quest-native-study.md:38` and the plan
  (`docs/superpowers/plans/2026-12-14-quest-native.md:42`) list cp311 Android wheels only for
  6.9.1 / 6.10.x. In fact Qt publishes them for every release **6.8.0 to 6.11.3**, including **6.8.3**,
  Fission's version (section 1.2). Those from 6.9 on are built with NDK r27c, not r26b.
- **SDK pins.** `tools/fission180/android/get_android_sdk.sh:19-20` pins build-tools 34.0.0 and
  platform android-32. Qt 6.8.3 documents platform 35 and build-tools 35.0.1
  (`qtbase/doc/global/macros.qdocconf:96-97`). PySide's doc gives android-34 and 35.0.0 for Qt 6.8.
  Keep android-32 only as the Quest's *target* if Meta asks for it. Compiling Qt's Java parts needs
  the newer platform (guess on the exact failure; the documented requirement is above).
- **Coin.** The plan's Coin note (`…quest-native.md:37`) holds: 4.0.9 has EGL and no Boost, 4.0.3
  needs Boost. Add that 4.0.9's EGL glue asks for *desktop* OpenGL through EGL (`gl_egl.cpp:225`,
  `:306`), which Android's EGL does not offer (guess). W1's Coin patch needs to cover it.

## 9. Evidence: URLs read and commands run

- Directory pages and metadata:
  - `download.qt.io/official_releases/QtForPython/{pyside6,shiboken6}/`
  - the `.mirrorlist` and `.meta4` of the 6.8.3 wheels
  - `download.qt.io/online/qtsdkrepository/all_os/android/qt6_683/qt6_683_arm64_v8a/Updates.xml` and
    the archives' `.sha256`
  - `…/linux_x64/desktop/qt6_683/qt6_683/Updates.xml`
- Maven Central:
  - `repo1.maven.org/maven2/com/chaquo/python/target/maven-metadata.xml`, and the `3.11.14-0/` and
    `3.11.17-0/` listings
  - `org/khronos/openxr/openxr_loader_for_android/` metadata and the 1.1.49 listing
- PyPI: the JSON API for `shiboken6`, `pyside6-essentials`, `pyside6` 6.8.3 (desktop wheels only) and
  `numpy`.
- GitHub raw files:
  - `qtproject/pyside-pyside-setup`: `tools/cross_compile_android/*` at v6.8.0 to v6.12.1,
    `coin/instructions/execute_android_instructions.yaml`, `sources/pyside6/doc/deployment/deployment-pyside6-android-deploy.rst`,
    `sources/pyside-tools/deploy_lib/android/recipes/*`, `sources/pyside6/cmake/PySideHelpers.cmake`
  - `qt/qtbase`: `configure.cmake`, `src/gui/configure.cmake`, `src/printsupport/configure.cmake`,
    `doc/global/macros.qdocconf` at several tags
  - `qt/qtdoc`: `doc/src/platforms/supported-platforms.qdocinc`, `android.qdoc`
  - `python/cpython`: `Android/README.md` at v3.13.0 (404 on 3.11), `Doc/using/android.rst` at
    v3.14.0, `configure.ac` at v3.11.14
  - `python/peps` `pep-0738.rst`
  - `chaquo/chaquopy`: `versions.rst`, `target/README.md`, `server/pypi/README*.md`, the numpy /
    openblas / libcxx recipes, `LICENSE.txt`
  - `kivy/python-for-android` python3 recipe
  - `beeware/{Python-Android-support,mobile-forge,cpython-android-source-deps}` READMEs
  - `Open-Cascade-SAS/OCCT` at V7_8_1: `dox/…`, `adm/scripts/android_build.bat`, `CMakeLists.txt`
  - `coin3d/coin` `CMakeLists.txt` at v4.0.3 / v4.0.9 and `src/glue/gl_egl.cpp`
  - `coin3d/pivy` at 0.6.9: `CMakeLists.txt`, `interfaces/CMakeLists.txt`
  - `numpy/numpy` v1.26.4: `meson_options.txt`, `meson.build`
  - `unicode-org/icu` release-75-1: `uchar.cpp`, `unistr.cpp`
  - `apache/xerces-c` v3.3.0 `cmake/Xerces*Selection.cmake`
  - `boostorg/build` boost-1.86.0 `os-feature.jam`
  - `boostorg/cmake` README
  - `fmtlib/fmt` 12.0.0 README
  - `jbeder/yaml-cpp` 0.8.0 `CMakeLists.txt`
  - `ptitSeb/gl4es` `README.md` and `COMPILE.md`
  - `miurahr/aqtinstall` v3.3.0 `docs/getting_started.rst`
- Downloaded and inspected: the Chaquopy `target-3.11.14-0-arm64-v8a.zip` (sha1 checked against
  Maven's `.sha1`). Unpacked under `.fission180-cache/quest-native/dependencies/chaquopy-3.11.14-0/`,
  read with NDK r26b `llvm-readelf -d / -n / -h`.
- Local measurements (FreeCAD 1.1.4 AppImage, x86_64, `.fission180-cache/freecad/squashfs-root`):
  - `readelf -d` on `usr/lib/*.so` and module `.so` files (dependency map, 34-toolkit closure)
  - file sizes (ICU data 30,741,448; Coin 11,471,168; Qt6Core / Gui / Widgets 7,974,608 / 11,101,488 /
    9,750,456; conda `libpython3.11.so.1.0` 25,470,048)
  - `usr/../packages.txt`
- Sandbox: 4 shared x86_64 cores. Only file sizes and `readelf` output were measured; no timings.

## Verification (2026-12-14)

Adversarial check by a second agent, same day, same sandbox. Every check below was rerun, not
copied. Scratch files: `.fission180-cache/quest-native/dependencies-verify/`. Nothing was built.
Since the report was written, wave 2 has changed some of the files it cites. Where a statement was
true when written but is now out of date, it is marked "since" rather than "wrong".

**Checked and confirmed**

- All 31 `pixi.lock` line citations (versions at `:54`, `:64`, `:76` ... `:439`), by printing each line.
- AppImage measurements: `libicudata.so.75.1` 30,741,448 B, `libCoin.so.80.0.3` 11,471,168,
  Qt6Core/Gui/Widgets 7,974,608 / 11,101,488 / 9,750,456, `libpython3.11.so.1.0` 25,470,048; 51 `libTK*`
  and 44 Boost libraries; pivy's `_coin.so` has `swig_runtime_data4`.
- OCCT closure: rerun of `NEEDED` from Base, App, Gui and the 25 module libraries Fission needs gives
  the same 34 toolkits and 70,708,192 bytes (also with SMESH/VTK left out of the walk).
- Boost: Base, App, Gui link exactly program_options, regex, thread, date_time.
- Fission AST scan: 709 files; FreeCAD 400, FreeCADGui 216, Part 156, pivy 82 (140 lines, all
  `from pivy import coin`), Sketcher 38, numpy 18, PySide/PySide6/shiboken6 14/7/12, MeshPart 5,
  and every other row of the import table. No other non-standard native package is imported.
- download.qt.io: PySide6 and shiboken6 directory pages re-read: every Android wheel, size and date in
  the 1.2 table (6.8.0 ... 6.12.1); no Android `shiboken6-generator` wheel.
- PySide's scripts at v6.8.3: `main.py:23`, `:107`, `:246-251`, `cross_compile.tmpl.sh:24`, `:28`,
  `toolchain_default.tmpl.cmake:13`, `:27`, `:45-49`, CI yaml `:35`, recipe `:23-25`, `:32-35`, `:55-61`,
  deploy doc `:6-12`, `:63-69`. NDK and API defaults at v6.8.0, v6.9.0, v6.9.3, v6.10.0, v6.11.3,
  v6.12.0, v6.12.1 match the table.
- Qt: `macros.qdocconf:88-99` at v6.8.3 (r26b, JDK 17, API 28-35, platform 35, build-tools 35.0.1,
  Gradle 8.10, AGP 8.6.0) and the NDK at v6.8.0 / v6.9.3 / v6.10.1 / v6.11.0 / v6.12.1;
  `supported-platforms.qdocinc:124` quote; qtbase `configure.cmake:1099-1104`, `src/gui/configure.cmake:791-831`.
  Android `Updates.xml`: package version, 5 archives, 46,460,788 / 375,184,420 B, 28 add-ons, no
  WebEngine, qtmultimedia 15,202,398. Host `Updates.xml`: 202,102,995 / 1,593,496,119. All five archive
  sizes by `HEAD` on the mirror; all five sha256 (four in `.f180-installed`, qtdeclarative from its
  `.sha256`).
- The Android Qt install has every module `SetupQt.cmake:3-24` asks for, and
  `QT_FEATURE_opengles2 1` (`include/QtGui/qtgui-config.h`).
- Wheels: sha256 of both 6.8.3 files match; PySide6 is 71,245,224 B, shiboken6 208,964 B.
- Chaquopy: versions in `maven-metadata.xml`; sha1 and sha256 of the arm64 zip; 59 `lib-dynload`
  modules; `pyconfig.h` values; `PY_VERSION "3.11.14"`; no SONAME; `NEEDED` libm/libdl/libc;
  API 24, NDK r27d 13750724 (decoded from `.note.android.ident`); `_ssl` records `libpython3.11.so`.
  The SONAME test libraries in `soname-test/` record exactly what section 6.1 says. MIT licence.
- CPython `configure.ac` v3.11.14 `:539-540`, `:1174-1191`, `:5718-5720`; PEP 738 `:9`, `:19`;
  `Android/README.md` 200 at v3.13.0, 404 on 3.11; 3.14 `android.rst:45-47`. python-for-android recipe
  `:57`, `:66`, `:207-208`, `:394`. BeeWare READMEs.
- numpy: PyPI has only 2.6.0rc1 Android wheels (cp313/314/315, 2026-12-08, `>=3.12`); 1.26.4
  `meson_options.txt:5`, `meson.build:3`; Chaquopy numpy 1.26.2 + openblas, libcxx "180000"; NDK r26b
  `_LIBCPP_VERSION 170000`, `lib/clang/17`.
- pivy 0.6.9 `CMakeLists.txt:7`, `:10-21`, `:49`; `interfaces/CMakeLists.txt:27-33`. NDK r26b
  `flags.cmake:96-98`, `android-legacy.toolchain.cmake:515-517`, `android.toolchain.cmake:46-55`;
  `iconv.h:59`; `libz.so` in `sysroot/usr/lib/aarch64-linux-android/29/`.
- OCCT V7_8_1: `introduction.md:336`, `building_occt.md:232` onward (taka-no-me, r12+, armeabi-v7a,
  API 15), `android_build.bat:152-175`, `CMakeLists.txt:429`, `:455-457`, `:472-474`, `:739`.
- Coin: v4.0.3 `CMakeLists.txt:178` (Boost), no EGL; v4.0.9 `:102-109`, `:119-120`, `:223-230`, no
  Boost; `gl_egl.cpp:225`, `:306` (`eglBindAPI(EGL_OPENGL_API)`), also `:274` (`EGL_OPENGL_BIT`), `:502`.
- gl4es `README.md:11`, `:61-64`; aqtinstall `getting_started.rst:32-33`, `:302-308`; Boost
  `os-feature.jam:12`, `:80`; boostorg/cmake `README.md:6-7`; ICU `uchar.cpp:36-51`; Xerces
  transcoder file; OpenXR loader AAR 1.1.49 size and sha256, versions up to 1.1.65.
- FreeCAD files: `SetupOpenGL.cmake:11-19`, `Mesh/Gui/CMakeLists.txt:11`, `SetupShibokenAndPyside.cmake:4-5`,
  `PythonWrapper.cpp:206` onward, `SetupCoin3D.cmake:41-81`, `FindOCC.cmake:11-23`, `SetupLibFmt.cmake:36-38`,
  `SetupEigen.cmake:14-18`, `InitializeFreeCADBuildOptions.cmake:22`, `:162`, `:196-197`, the module rules,
  `Fission180XR/CMakeLists.txt:20-22`, `OpenXR-SDK/CMakeLists.txt:4-11`, `Mesher.cpp:248-249`,
  `AppMeshPartPy.cpp:485-498`, `:523-530`, Fission's `mesh.py:679-680`, `:815-826` and the five
  `LinearDeflection` callers, `_common.py:27`, `vr_scene.py` ctypes, `neon_sound.py`'s QtMultimedia probe.

**Corrected (in place above)**

1. Plain words, "Chaquopy's Python library is 5.4 MB, against 25.5 MB": not a saving. The desktop
   library is unstripped with debug info; stripped it is 5,766,776 B; code sizes are 6.03 MB vs 5.66 MB.
2. Section 1.2, "the wheels probably lack C++ headers": the PySide6 Android wheel has 104 headers
   in `PySide6/include/`; only shiboken's headers and all CMake config files are missing.
3. Section 2, OpenGL row: `GL/glu.h` is included in 6 files, not 8.
4. Section 1.5: `FindOCC.cmake:93-136` is the fallback list only (config mode links all installed
   toolkits); `USE_RAPIDJSON` defaults OFF and glTF needs it; VTK is not among `:419-427`.
5. Section 3, PyYAML: `MaterialModels.py:31` is not a lazy import (and nothing imports that file);
   the lazy one is `cardutils.py:370`. The pure-Python fallback is now verified, not a guess.
6. Section 4: Assembly's module rule is Part, PartDesign, Spreadsheet; OndselSolver is a submodule.
7. Section 6.4: SetupSwig is a `FATAL_ERROR`, not only a warning, if a host pivy with another
   runtime is found; FindMatplotlib also runs the host Python.

**Guesses settled by measurement**

- API 34 for the PySide6/shiboken6 6.8.3 Android libraries (API 28 for the Qt inside), NDK r26b.
- The wheels' `NEEDED [libpython3.11.so]`: matches Chaquopy's file name.
- Wheel Qt vs aqt Qt: byte-identical (17 of 17 shared libraries).

**Out of date since the report was written** (wave 2 work, marked in place): Qt mirror allowed and
Qt/wheels downloaded; GSL and OndselSolver checked out; SWIG 4.3.1 and host Qt installed; SMESH no
longer forced by MeshPart on Android; host-Python checks guarded on Android; ICU dropped from
FreeCAD's Android build; Xerces built with iconv; `get_android_sdk.sh:24` adds `android-34`. Several
cited line numbers in `cMake/` moved with these patches (new numbers given where it matters).

**Still unverified** (could not check, left marked): Horizon OS v76 = Android 14 (Meta's site not
reachable); `doc.qt.io` / `developers.meta.com` reachability (not retested); Chaquopy's numpy binary on
`chaquo.com`; the `-stdlib-pyc.zip` size (Maven 429); that Android's EGL refuses `EGL_OPENGL_API`;
that bionic refuses an absolute `NEEDED` path; that JDK 21 can stand in for 17; that conda's
`qt6-main` carries every host tool; VTK's Android path; ICU's `--with-cross-build`; Pillow's Chaquopy
recipe.

**Missing from the report** (one line each, not researched here)

- CA certificates for Python's `ssl` on the Quest: Fission's AI calls `ssl.create_default_context()`
  (`ai/providers/_common.py:69`); Chaquopy's OpenSSL 3.0.18 looks in `/usr/local/ssl/cert.pem` and
  `/usr/local/ssl/certs` (`llvm-strings libcrypto_python.so`), and its target zip has no CA bundle.
- How the app finds Python's standard library and sets `PYTHONHOME` / `sys.path` when Chaquopy's
  `target` is used without Chaquopy's Gradle plugin and Java bootstrap.
- DWG import/export (`importDWG`, used by `exchange.py` and `drawing_export.py`) runs an outside
  converter program, which the Quest does not have.

## Correction (2026-12-14, from the FreeCAD Android build)

MeshPart's C++ did **not** compile without SMESH as it was: `Mesher::createFrom(SMESH_Mesh*)` reads SMESH's mesh. It now has an Android-only guard (`src/Mod/MeshPart/App/Mesher.cpp`, core-patches.md #23); with it MeshPart builds without SMESH and keeps the standard mesher, as this report said.
