# The Fission 180 app for the Quest: how it is put together (W4b, app shell)

Wave 2, workstream W4b, key `app-shell`. Written 2026-12-14 on branch `experimental-vr`.
Code: `tools/fission180/android/app/`. Plan: `docs/superpowers/plans/2026-12-14-quest-native.md`.
Architecture it follows: `qt-on-quest.md` sections 2, 7, 9, 10 (no evidence against them was found;
two open points are decided here, section 4 and 5).

## In plain words

- **The app is one file (an APK) that Luca installs on the Quest.** It holds Qt (once), Python 3.11,
  PySide6, numpy, pivy, FreeCAD and Fission. When the Quest starts it, a small piece of Android code
  (`FissionActivity`) unpacks Fission's files into the app's private storage the first time (and
  after every update, never at other starts). The unpack runs on its own thread, so Android never
  sees a frozen app; Qt starts meanwhile and our C++ `main()` waits for the files (section 2).
- **The APK that goes on the headset is the "release" kind (not debuggable)**, signed with the key
  kept on this machine. Only that kind proves on the headset that every piece of Python's native
  code is really installed (section 4.3). A "debug" kind stays available for poking at the app's
  files over USB.
- **Python can make secure (https) connections on the Quest**: the APK carries a list of trusted
  certificate authorities (the same one Python's `certifi` package uses), because the Quest's
  Python would otherwise trust nobody and every AI request would fail (section 5.4).
- **The check after every build fails when a part the app needs is missing** (numpy for the
  Python check; FreeCAD's libraries, Coin, OCCT, pivy, VR for Fission), instead of saying
  "passed" (section 8).
- **Step 1, the "Python check" app, is built and passes every check that can run here.**
  It is the same shell without FreeCAD: it starts Python exactly the way FreeCAD starts it, opens
  PySide6 on Qt's application, paints a hidden window and grabs it, proves https is set up, uses
  numpy and pivy, writes a results file and closes. On the PC (Linux) the same files, laid out the
  same way, ran through the same `main()` and passed all checks (section 9); the APK's own libraries
  ran on Android's own C library under an emulator (9.1); the activity's own Java ran on the PC
  (9.2). The latest APK (section 8, rebuilt 2026-12-14 10:22) has deps/python's Python, numpy and
  pivy, and its check says **passed** (no longer INCOMPLETE). The Quest itself still has to run it
  (section 10 says what to look at).
- **Step 2, the Fission app, is built** (`fission-apk.md`: what it holds, how it was checked, how to
  install it). The two FreeCAD changes this document asked W3 for (6.1 home folder, 6.2 module
  names) are handled by the app itself, without touching FreeCAD (section 6.3), as is FreeCAD's
  request for desktop OpenGL (6.2 item 4), and FreeCAD and its modules load in two planned **load
  groups** (6.3: Android's C++ runtime would otherwise break exceptions and casts between modules).
- **Nothing here changes Fission's behaviour.** Fission's and FreeCAD's Python ship as on the PC
  (source plus pre-compiled bytecode), because Fission finds its commands by listing its `*_ui.py`
  files (section 5.3).

## 1. The pieces

| Piece | File | What it does |
|-|-|-|
| Activity | `android/src/org/fission180/FissionActivity.java` | `extends QtActivity`; sets the environment (`F180_RESULTS_DIR` first, then `F180_HOME`, `F180_USER`, `F180_BUILD_ID`, `SSL_CERT_FILE`, ...), writes `install-status.txt`; when the build's stamp changed, unpacks the asset zips listed in `assets/f180/install.txt` into `<files>/f180` and links native Python modules **on its own thread**; then `super.onCreate` (Qt does the rest). `waitForFiles()` for `main()`. Also tells Python what the device is and may do (`F180_VR_HEADSET`, `F180_SHARED_DOCUMENTS`, `F180_ALL_FILES_ACCESS`) and holds the **status screen** (`showStatus`, plain Android text over Qt's view when VR cannot start: a phone, or VR starts that keep failing; filled from Python through `_f180android.show_status`; `fission-apk.md` section 6) |
| Manifest | `android/AndroidManifest.xml` | Quest + OpenXR entries (section 3) |
| Gradle file | `android/build.gradle` | Qt 6.8.3's own template, plus `noCompress 'zip'` |
| Native entry | `native/main_python_qt.cpp` (step 1), `native/main_fission.cpp` (step 2), `native/f180_android.{h,cpp}` | `libFission180_arm64-v8a.so`, whose `main()` Qt calls on its main thread |
| FreeCAD's libraries (step 2) | `native/fission_app.cpp` + FreeCAD's `MainGui.cpp` / `MainCmd.cpp`; `build_apk.sh` step 4b; `python/sitecustomize.py` | `libfission180_app.so` (load group 1: FreeCAD's core; FreeCAD's home folder and OpenGL ES request) and `libfission180_mods.so` (load group 2: every module, loaded at the first module import) (section 6.3) |
| OpenXR loader | `tools/fission180/android/deps/openxr-loader/build.sh` | Khronos' loader 1.1.49 (pinned AAR) and its licence into the prefix |
| Check script | `python/f180_selftest.py` | step 1's checks; results file + logcat |
| Python start hook | `python/sitecustomize.py` | Python's ssl uses the APK's CA bundle (section 5.4); both flavours |
| CA bundle | `cacert.sh` | certifi 2025.11.12's `cacert.pem` from PyPI, sha256 pinned (sourced by `build_apk.sh`, `linux_smoke.sh`) |
| Staging | `stage.py` | gathers libraries, Python and FreeCAD files into the Gradle project (section 4, 5) |
| Build | `build_apk.sh`, `CMakeLists.txt` | everything below, one command |
| Checks | `check_apk.sh` | section 8 |
| Fission on bionic | `qemu_check.sh` + `native/qemu_fcprobe.c`, `qemu_fission.py`, `python/f180_fission_qemu.py`; `qemu_root_34.sh` + `android_image.py`, `native/qemu_heapprobe.c` | the Fission APK's FreeCAD + Fission loaded as the app loads them, under qemu on Android 10's linker, or Android 14's (the Quest's: Scudo allocator) with `F180_QEMU_ROOT`; the linker's bindings read back (`fission-apk.md` 4.2, 4.2b) |
| PC trials | `linux_smoke.sh`, `qemu_check.sh` + `native/qemu_pyprobe.c`, `emulate_activity.py`, `activity_hosttest.sh` + `hosttest/` | the same layout and `main()` on Linux with the FreeCAD AppImage's Python (section 9); the APK's own libraries on Android's bionic under qemu (9.1); the activity's install step in Python; the activity's real Java on the PC's JVM with stand-ins for Android's classes, and its unpack time (9.2) |

## 2. What happens when the app starts

1. Android starts `FissionActivity` (the manifest's launcher activity, in VR mode because of the
   VR categories).
2. `FissionActivity.onCreate`, before Qt, on Android's UI thread (all of it takes milliseconds):
   1. the results folder first: `F180_RESULTS_DIR` = the app's external files folder
      (`/sdcard/Android/data/<package>/files`, which `adb pull` reads; `<files>/results` if Android
      offers none), so whatever happens next leaves `install-status.txt` there;
   2. reads `assets/f180/install.txt` and sets the rest of the environment, all known before any
      unpack: `F180_HOME`, `F180_FILES`, `F180_USER`, `F180_CACHE`, `F180_NATIVE_LIBS`, `F180_APK`,
      `F180_BUILD_ID` (the stamp's id), and the plan's `env` lines (`F180_FLAVOR`, `SSL_CERT_FILE`).
      The environment is only ever set here, before Qt's threads exist (`setenv` while another
      thread reads the environment is not safe in C);
   3. the stamp is the build's id (version + a hash of every zip and library) plus the folder Android
      installed the libraries in (that folder's name changes with every update). If
      `<files>/f180/.f180-stamp` matches, nothing else happens (every start but the first);
   4. otherwise it writes `install-status.txt` ("unpacking: ... If this stays the last line, the
      unpack failed or was cut short") and starts the thread `f180-unpack`, which unpacks every
      listed zip into `<files>/f180.new`, makes the links (`Os.symlink`) and the empty
      `bin/Fission180`, writes the stamp last, and swaps `f180.new` in. A half-done unpack is never
      taken for a finished one. Progress goes to logcat and `install-status.txt` at 10 %, 20 %, ...
      ("preparing Fission: unpacking: 40% (2725 of 6811 files)"; the plan's `zip` lines carry each
      zip's file count); the end to both ("ready ... unpacked in N ms" or "FAILED: ..." with the
      stack trace).
   Why a thread: the unpack used to run inside `onCreate` (as python-for-android's Qt bootstrap
   does, `kivy/python-for-android@develop:pythonforandroid/bootstraps/qt/build/src/main/java/org/kivy/android/PythonActivity.java:59-90`);
   the Fission APK's zips hold thousands of files (9.2), and Android reports an app whose UI thread
   is blocked for seconds as not responding. `<files>/user` (settings, designs) is never touched.
   Every failure is logged (`[Fission 180]`, tag `Fission180`), written to `install-status.txt`
   and handed to `main()`; no exception leaves `onCreate` or the thread.
3. `super.onCreate` = Qt's `QtActivityBase.onCreate`: Qt's loader loads `libc++_shared.so`, the Qt
   libraries and the platform plugin listed in `res/values/libs.xml`, then
   `libFission180_arm64-v8a.so`, and calls its `main()` on the thread `qtMainLoopThread`
   (`qt/qtbase@v6.8.3:src/android/jar/src/org/qtproject/qt/android/QtLoader.java:423-487`,
   `src/plugins/platforms/android/androidjnimain.cpp:396-466`). The main library's name is Qt's
   rule: `lib<android.app.lib_name>_<abi>.so` (`QtLoader.java:478-481`), hence
   `libFission180_arm64-v8a.so`, not `libFission180.so`.
4. Both `main()`s first call `f180::waitForAppFiles()` (`native/f180_android.cpp`): through JNI
   (`QJniObject::callStaticObjectMethod`, which finds the app's classes with Qt's class loader) it
   calls `FissionActivity.waitForFiles()`, which blocks Qt's main thread, never Android's UI thread,
   until the unpack thread is done, and returns `""` or what went wrong. Nothing on the UI thread
   waits for Qt's main thread before the `QApplication` exists: `QtNative.startApplication` posts
   `startQtApplication` to the Qt thread and returns (`qtbase@v6.8.3:src/android/jar/src/org/qtproject/qt/android/QtNative.java:341-356`;
   its `waitForServiceSetup` only waits when a Qt *service* runs, `androidjnimain.cpp:426-433`).
   An error ends `main()` (exit code 4; the check app also writes it into its results file).
   Then (step 1): logcat for stdout/stderr, Python started exactly as FreeCAD starts it
   (section 5.1), the `QApplication`, the check, then the `QApplication` goes and Python is
   finalised (FreeCAD's order). When `main()` returns, Qt finishes the activity and calls `exit()`
   (`androidjnimain.cpp:466-479`).
   `main()` (step 2): logcat, FreeCAD's user folders, then FreeCAD's own `main()` (section 6).
   What the headset shows meanwhile: Horizon's loading dots (an immersive app shows nothing of its
   own before its VR session starts; a 2D "preparing" window would not be seen). The state is in
   logcat, `install-status.txt` and `FissionActivity.progress()` (for a later VR screen).

## 3. The manifest

Every entry and its source (`qt-on-quest.md` section 2 table and section 9):

| Entry | Value | Source |
|-|-|-|
| activity | `org.fission180.FissionActivity` (a `QtActivity`), `launchMode=singleTask`, `screenOrientation=landscape`, `resizeableActivity=false`, `Theme.Black.NoTitleBar.Fullscreen`, `configChanges` = all Qt handles | Qt's `xr_simple` example (`qt/qtquick3d@v6.8.3:examples/quick3d/xr_simple/android/AndroidManifest.xml:18-24`), Meta's XrPassthrough sample (`:34-41`: "solid black instead of a (bad stereoscopic) gradient") |
| intent categories | `LAUNCHER`, `com.oculus.intent.category.VR` **and** `org.khronos.openxr.intent.category.IMMERSIVE_HMD` | Qt's example uses the first (`:27`), Meta's current samples the second (`XrPassthrough ... :51`). Nothing found says one breaks the other; which one Horizon OS reads is a headset fact |
| `com.oculus.intent.category.VR` = `vr_only` (application meta-data) | | Qt example `:16`, `qt3dxr-quest-quick-start.qdoc:52` |
| `com.oculus.supportedDevices` | `quest2|quest3|quest3s|questpro` | brief; the spike APK uses the same |
| `com.oculus.vr.focusaware` | `true` | the spike APK (W1) |
| features | `glEsVersion 0x00030002` required, `android.hardware.vr.headtracking` required, `com.oculus.feature.PASSTHROUGH` required | qt-on-quest table; ES 3.2 = the Quest 3's level |
| permissions | `INTERNET`, `org.khronos.openxr.permission.OPENXR`, `...OPENXR_SYSTEM` | Khronos loader AAR 1.1.49's manifest (as W1) |
| `<queries>` | provider `org.khronos.openxr.runtime_broker;org.khronos.openxr.system_runtime_broker`, intents `OpenXRRuntimeService`, `OpenXRApiLayerService` | `KhronosGroup/OpenXR-SDK-Source@main:specification/loader/runtime.adoc:236-262` |
| `android.app.extract_android_style` | `none` | Qt otherwise extracts Android's widget style at start; `none` returns at once (`qtbase@v6.8.3:src/android/jar/.../ExtractStyle.java:152-158`). Fission draws its own style |
| `allowNativeHeapPointerTagging` | `false` | as Qt's XR example (`:15`) |
| `allowBackup` | `false` | the app's files are rebuilt from the APK; designs go to the user's storage (W6) |
| minSdk / targetSdk | 34 / 34 (Gradle) | PySide6's libraries target API 34 (plan section 2) |
| `extractNativeLibs` | `true` (Gradle `useLegacyPackaging true`) | section 4.1 |
| No `%%INSERT_PERMISSIONS` / `%%INSERT_FEATURES` | | so androiddeployqt adds no second `glEsVersion` (it adds ES 2.0 for Qt OpenGL) |

## 4. Native libraries

### 4.1 `extractNativeLibs = true` (the open point of qt-on-quest.md 7.3, decided)

- Android installs from an APK only entries under `lib/<abi>/` whose name starts with `lib` and
  ends with `.so` (`aosp-mirror/platform_frameworks_base@android14-release:core/jni/com_android_internal_content_NativeLibraryHelper.cpp:270-279`).
  So `QtCore.abi3.so` or `_ssl.cpython-311.so` in `lib/arm64-v8a/` would never be installed, with
  extraction on or off.
- Qt 6.8.3's loader refuses to start when the app's installed library folder is empty
  (`QtLoader.java:290-298` sets the folder only if it lists files; `:435-438` "The native libraries
  directory is null or empty" -> `Failed`). With `extractNativeLibs=false` that folder stays empty.
  Qt's own template sets `packagingOptions.jniLibs.useLegacyPackaging true` ("Extract native
  libraries from the APK"). Kept.
- Cost: libraries are stored twice on the headset (compressed in the APK, installed uncompressed);
  sizes in section 8.

### 4.2 Names, links and one Qt

- Every library another library links by name keeps its name, which must be `lib*.so` (Qt's,
  `libpython3.11.so`, `libshiboken6.abi3.so`, `libpyside6.abi3.so`, OpenSSL, FreeCAD's, OCCT's,
  `libCoin.so`, `libgl4es_f180.so`, ...).
- Every Python module (`PySide6/QtCore.abi3.so`, `lib-dynload/_ssl.cpython-311.so`, numpy's,
  `pivy/_coin.so`, FreeCAD's `Part.so`) goes into the APK under a unique `lib*.so` name
  (`libpym.sp.PySide6.QtCore.abi3.so`, `libpym.dyn._ssl.cpython-311.so`, ...) and
  `FissionActivity` puts a link at its Python path pointing to the installed library. The linker
  loads through the link, checks the real path, and never loads the same file twice: "Check for
  symlink and other situations where file can have different names" (`aosp-mirror/platform_bionic@android14-release:linker/linker.cpp:1194-1198`),
  accessibility checked on the real path (`:1221`), which is the app's own library folder.
  The code never lives in writable storage.
- A Python module that other libraries also link (FreeCAD's `Part.so`, linked by `PartGui.so`,
  `Sketcher.so`, ...) must carry a `lib*.so` SONAME; the APK then holds it under that name and the
  link carries the Python name (`stage.py` `add_native`; request to W3 in 6.2).
- **One Qt**: Qt's libraries, plugins and `libc++_shared.so` come only from androiddeployqt, from
  the Qt 6.8.3 kit; PySide6's own copy of Qt is not in the prefix (deps/qt-pyside removed it after
  comparing it byte for byte). `libFission180` links the 12 Qt modules FreeCAD and PySide6 use
  (`CMakeLists.txt` `F180_QT_MODULES`, `--no-as-needed`) so androiddeployqt deploys them with their
  plugins (image formats, SVG icon engine).
- **Nothing is loaded early by mistake**: androiddeployqt puts `QT_ANDROID_EXTRA_LIBS` into
  `bundled_libs`, which Qt loads at every start (`androiddeployqt main.cpp:1757-1760`, template
  `res/values/libs.xml`, `QtLoader.java:471-476`). So our libraries go into the Gradle project's
  `libs/arm64-v8a/` directly (androiddeployqt copies the package source folder as it is,
  `main.cpp:1545-1560`); `check_apk.sh` fails if `bundled_libs` is not empty. Python modules load
  when Python imports them, FreeCAD's modules when FreeCAD loads them.

### 4.3 GL rule (gl4es-proof.md section 4)

`check_apk.sh` lists every library's undefined dynamic symbols: plain `gl*` / `glX*` / `glu*` are
allowed only in Qt's own libraries and PySide6's Qt modules (they use the real OpenGL ES, by design);
every other library must reach GL through gl4es' `f180_` names. Plain `egl*` only in Qt, PySide6,
Fission180XR, gl4es and the OpenXR loader.

### 4.4 Release, not debuggable (the APK for the headset)

Android 14 applies the `lib*.so` rule of 4.1 only to a **non-debuggable** APK:
`NativeLibrariesIterator` passes the APK's `debuggable` flag on
(`aosp-mirror/platform_frameworks_base@android14-release:core/jni/com_android_internal_content_NativeLibraryHelper.cpp:283-307`)
to `ValidLibraryPathLastSlash`, which checks "starts with lib, ends with .so" only
`if (!debuggable)` (`libs/androidfw/ApkParsing.cpp:64-70`, same tag). So a debuggable APK would
also get `QtCore.abi3.so` installed and could hide a wrong name that a release APK loses on the
headset. Hence `build_apk.sh` builds Gradle's **release** build type by default (`androiddeployqt
--release`: unsigned, not debuggable; `zipalign` + `apksigner` with the kept key), output
`fission180-<flavour>.apk`; `build_apk.sh <flavour> debug` (or `F180_VARIANT=debug`) builds the
debuggable one, `fission180-<flavour>-debug.apk`, for `adb shell run-as`. Both carry the same
signature, so either installs over the other and keeps the app's data. `check_apk.sh` prints which
variant it checked (aapt2's `application-debuggable`) and fails when it is not the one asked for.
Neither variant shrinks or obfuscates Java (Qt's template sets no `minifyEnabled`), so
`FissionActivity.waitForFiles()`, which only native code calls, stays in the APK.

## 5. Python

### 5.1 How Python finds itself

FreeCAD starts Python with `PyConfig_InitIsolatedConfig` (`src/Base/Interpreter.cpp:617-619`),
which ignores `PYTHONHOME` and `PYTHONPATH`: it sets `use_environment = 0`
(`python/cpython@v3.11.14:Python/initconfig.c:805-818`); FreeCAD then sets `isolated = 0` but
leaves `use_environment` alone. So the
environment cannot steer it; the **layout** does. CPython 3.11's path calculation
(`python/cpython@v3.11.14:Modules/getpath.py`) takes the executable from `argv[0]` (`:266-268`),
then searches upwards from its folder for `lib/python311.zip` (`:568-579`) and for
`lib/python3.11/lib-dynload` (`:598-606`), and builds `sys.path` from them (`:640-735`).
So both `main()`s pass `argv[0] = <F180_HOME>/bin/Fission180` (an empty file) and the app lays out:

```
<F180_HOME> = /data/user/0/<package>/files/f180
  bin/Fission180                     empty: argv[0]; FreeCAD's home = bin/.. (section 6.1)
  lib/python311.zip                  standard library, compiled, entries stored (no zlib needed
                                     before zlib itself is imported)
  lib/python3.11/lib-dynload/*.so    links -> installed libraries
  lib/python3.11/site-packages/      PySide6, shiboken6, numpy, pivy (compiled, no sources)
  lib/, Mod/, Ext/, share/ ...       FreeCAD's install (step 2); Mod/Fission180 from its own zip
<files>/user/                        kept across updates (FreeCAD's user folders: section 6)
```

Measured with this layout on Linux (section 9) and on Android's bionic (9.1): `sys.prefix` = `<F180_HOME>`, `sys.path` =
`[.../lib/python311.zip, .../lib/python3.11, .../lib/python3.11/lib-dynload,
.../lib/python3.11/site-packages]`, `encodings` imported from the zip. The brief's "sets
PYTHONHOME/PYTHONPATH" is therefore done by the layout; `main()` sets no Python variables.

### 5.2 Which Python

`build_apk.sh` takes Python from the prefix as soon as deps/python has installed it
(`lib/libpython3.11.so` with its SONAME, `include/python3.11`, `lib/python3.11/` with
`lib-dynload/`): the same Python W3 links FreeCAD against and numpy is built for. Until then it
uses Chaquopy's CPython 3.11.14-0 (Maven Central, sha256 pinned in the script; `libpython3.11.so`
is linked by name, `-L dir -lpython3.11`, so its missing SONAME does no harm: the library records
`NEEDED libpython3.11.so`, measured). The first milestone APK used Chaquopy's (deps/python was
not installed yet); the release APK of section 8 uses deps/python's (CPython 3.11.14, OpenSSL
3.6.0); numpy needs deps/python's build anyway.

### 5.3 Compiled code (startup.md E1-02)

| Code | Shipped as | Why |
|-|-|-|
| standard library | `.pyc` in `lib/python311.zip` | as Chaquopy and python-for-android |
| PySide6, shiboken6, numpy, pivy (Python parts) | `X.pyc` where `X.py` would be, no source | nothing reads their sources |
| FreeCAD's and Fission's Python | `X.py` **plus** `__pycache__/X.cpython-311.pyc` (unchecked-hash: Python only checks that the source exists, never reads or compares it) | FreeCAD runs `Init.py` / `InitGui.py` from their source (`src/App/FreeCADInit.py:200-205`, `src/Gui/FreeCADGuiInit.py:232-237`); Fission finds its commands by listing `*_ui.py` files (`src/Mod/Fission180/fission180/commands.py:690-692`), and its MCP installer copies `.py` files (`ai/installers.py:279-288`). Without the sources Fission would start with no feature commands |

Optimisation level 0 everywhere (the PC's behaviour). The compiled files carry their final
on-headset path, so tracebacks name the real file and line.

### 5.4 CA certificates for Python's ssl (https)

The verified dependency report found that Python's `ssl` on the Quest loads no CA certificates, so
every https request of Fission (AI providers: `fission180/ai/providers/_common.py:69`
`ssl.create_default_context()`; updates: urllib's default context) would fail to verify.
Two reasons, both checked:
- OpenSSL looks in its build-time folder (`ssl.get_default_verify_paths()`: deps/python's
  OpenSSL 3.6.0 under `/usr/local/ssl`, Chaquopy's likewise), which does not exist on Android;
- OpenSSL ignores `SSL_CERT_FILE` on Android: `ossl_safe_getenv` returns nothing when
  `OPENSSL_issetugid()` is true (`openssl-3.6.0 crypto/getenv.c:91-101`), which on Android is
  `getauxval(AT_SECURE) != 0` (`crypto/uid.c:39-52`), and Chaquopy's runtime says AT_SECURE "is
  always the case on Android" (`chaquo/chaquopy@master:product/runtime/src/main/python/java/android/__init__.py:101-115`,
  where Chaquopy replaces `ssl.SSLContext.set_default_verify_paths` for the same reason).

What the APK does (both flavours):
- `cacert.sh` fetches certifi **2025.11.12** (the certifi of `pixi.lock`, conda-forge
  `certifi-2025.11.12-pyhd8ed1ab_0`) as its PyPI wheel, sha256
  `97de8790030bbd5c2d96b7ec782fc2f7820ef8dba6db909ccf95449f2d062d4b` (PyPI's JSON API, measured
  the same), and reads only `certifi/cacert.pem` out of it: **143 certificates**, 283,932 bytes.
- `stage.py --cacert` puts it at `<F180_HOME>/ssl/cacert.pem` (python zip) and adds the plan line
  `env SSL_CERT_FILE ${F180_HOME}/ssl/cacert.pem`, which the activity sets (for anything that reads
  the variable itself).
- `python/sitecustomize.py` (site-packages; Python's `site` imports it at every start, FreeCAD's
  isolated configuration keeps `site_import = 1`) makes `ssl.SSLContext.set_default_verify_paths`
  load that file. It does not import `ssl` at start (no cost when nothing uses https): a finder at
  the front of `sys.meta_path` waits for the first `import ssl`, wraps that one module's loader,
  sets the default right after `ssl.py` has run, and removes itself. Nothing in it can stop Python
  from starting; a failure is logged.
- Measured with the PC's Python 3.11 (the hook alone): `create_default_context()` 143
  certificates, urllib's default 143, after `importlib.reload(ssl)` 143, `ssl.__loader__.get_source`
  still works; without the hook the same Python loads this sandbox's 120.
- `f180_selftest.py`'s required check "python: ssl uses the APK's CA bundle" proves it with no
  network: the default context and urllib's default hold every certificate of the bundle, verify
  (`CERT_REQUIRED`, hostname checking on), and a TLS client handshake set up in memory
  (`MemoryBIO`) produces its ClientHello. It also records the headset facts
  `process.at_secure` and `ssl.openssl_own_lookup_certificates` (what OpenSSL finds on its own).

## 6. Step 2: the Fission app

`build_apk.sh fission` (or `auto`, which picks it when `freecad-install/lib/libFreeCADGui.so`
exists) does everything of step 1, plus:

- **FreeCAD's own `main()`**: it takes the compile commands W3's build uses for
  `src/Main/MainGui.cpp` and `src/Main/MainCmd.cpp` (`ninja -t compdb` in
  `.fission180-cache/android/build/freecad`), compiles them again as position-independent code,
  renames their `main` to `fission180_freecad_main` / `fission180_freecad_cmd_main`
  (`llvm-objcopy --redefine-sym`) and links them into **`libfission180_app.so`** (with
  `native/fission_app.cpp`, section 6.3). So the Quest runs the very code the PC runs (branding,
  config keys, `App::Application::init`, `Gui::Application::initApplication` / `runApplication`,
  `destruct`), with no copy to keep in step. `MainCmd`'s `main` (FreeCAD without a window) is only
  called by `qemu_check.sh`. `native/main_fission.cpp` (in `libFission180_arm64-v8a.so`, Qt's main
  library) adds logcat, `argv[0]`, FreeCAD's user folders (`FREECAD_USER_HOME/_DATA/_TEMP`, read by
  `src/App/ApplicationDirectories.cpp:428-466`) in `<files>/user/freecad` and `<cache>/freecad`,
  and the `_f180android` Python module, then `dlopen("libfission180_app.so")` on Qt's main thread
  and calls its `fission180_app_main` (exit code 5 and a logcat line if that load fails).
- **FreeCAD's install** (`.fission180-cache/android/freecad-install`) laid out under `<F180_HOME>`
  as installed (`bin/`, `include/`, `lib/cmake` etc. left out; also `lib/FreeCAD.so` and
  `lib/FreeCADGui.so`, the modules for an outside Python: the app registers `FreeCAD` and
  `FreeCADGui` as built-ins, `src/App/Application.cpp:2572`, `src/Gui/Application.cpp:527-540`),
  FreeCAD in `freecad.zip`, `Mod/Fission180` in its own `fission.zip` (W6's quick update can replace
  just that one).
- **Fission180XR** at `lib/Fission180XR.so` (FreeCAD's module folder, on `sys.path`): FreeCAD's
  install has none (W3 builds with `BUILD_FISSION180_XR=OFF`), so `build_apk.sh` builds it with
  `src/Mod/Fission180XR/tests/android_check.sh` against the prefix (its GL gate and NEEDED checks
  included) into `.fission180-cache/android/app-shell/fission180xr/`; `F180_XR_MODULE` names another.
- **Khronos' OpenXR loader** 1.1.49 from the prefix (`tools/fission180/android/deps/openxr-loader`,
  sha256 pinned; the AAR fallback stays in `build_apk.sh`).
- **Licence texts** of every part under `share/doc/licenses/` (both flavours; section 8).

Tried without W3 (a small install tree from the PC AppImage: `Mod/Part`, `Mod/Fission180`, `lib/Part.so`,
`lib/PartGui.so`; `stage.py --machine X86-64`): Fission went into its own zip (3,021 files,
25.4 MB, 151 `*_ui.py` sources kept), 758 files compiled with their source, `bin/` programs left
out, and the naming problem of 6.2 reported: `Part.so` "needed by ... PartGui.so under a name Android
does not install".

### 6.1 Requested FreeCAD change (W3, `FISSION180:` + core-patches entry): done by the app instead (6.3)

*Update 2026-12-14 (integration):* W3's build does not carry this change (no `__ANDROID__` in
`src/App/ApplicationDirectories.cpp`), so the app answers `readlink("/proc/self/exe")` itself
(section 6.3). The patch below would make that answer unnecessary; it stays the cleaner fix.

FreeCAD finds its home folder (where `Mod/`, `lib/`, `Ext/` are) from `/proc/self/exe` on Linux
unless Python is already running (`src/App/ApplicationDirectories.cpp:703-752`: `Py_IsInitialized()` at `:710`, `readlink("/proc/self/exe")` at `:737`). On Android
`/proc/self/exe` is the system's `app_process64` (every app is forked from Android's zygote), so
FreeCAD would look in `/system/`. Proposed, inside the existing Linux branch:

```cpp
    // FISSION180: on Android /proc/self/exe is the system's app_process64; the app passes
    // <home>/bin/Fission180 as argv[0] (tools/fission180/android/app/native/main_fission.cpp).
#if defined(__ANDROID__)
    const bool fromArgv0 = true;
#else
    const bool fromArgv0 = Py_IsInitialized();
#endif
    if (fromArgv0) {
        char resolved[PATH_MAX];
        char* path = realpath(sCall, resolved);
```

(the branch FreeCAD already uses when it is imported from a running Python: `realpath(argv[0])`,
home = its folder's parent). Without it the Fission app starts with no modules.
Not changeable from the app side: pre-starting Python ourselves would take that branch, but then
FreeCAD skips `PythonStdOutput::init_type()` and keeps `_global` empty (`src/Base/Interpreter.cpp:653-658`), and its shutdown calls
`PyEval_RestoreThread(this->_global)` with it, a fatal error in CPython (`:681-689`).

### 6.2 What W3's build must deliver for the APK

*Update 2026-12-14 (integration):* items 1 and 3 are delivered. Item 2 (SONAMEs) is not: the
modules keep `Part.so` etc.; load group 2 of 6.3 makes those names work without it (tried on
Android 10's linker: a library that needs `Part.so` loads in the group and fails alone, "library
"Part.so" not found"). Item 4 is not: FreeCAD still asks for desktop OpenGL; the app turns that
request into OpenGL ES 3.2 (6.3).

1. `BUILD_GUI=ON` (FreeCADMain's compile command for `MainGui.cpp` is taken from W3's tree).
2. **SONAMEs**: every FreeCAD module library that another library links (`Part`, `PartGui`,
   `Sketcher`, `SketcherGui`, `Mesh`, `MeshGui`, `Measure`, `Spreadsheet`, `Import`, `TechDraw`,
   `PartDesign`'s `_PartDesign`, ...) needs a `lib*.so` SONAME (for example
   `-Wl,-soname,libPart.so`; the file may stay `Part.so`). On the PC these link as `Part.so`
   (AppImage: `SketcherGui.so` NEEDED `Part.so`, `PartGui.so`, `Sketcher.so`), a name Android never
   installs. `stage.py` then ships `libPart.so` and links `lib/Part.so` to it.
3. No versioned names anywhere (`libTKernel.so`, not `.so.7.8`): W3's own check already enforces it.
4. The surface-format change of qt-on-quest.md 11 #1 (OpenGL ES 3.2 on Android); without it
   FreeCAD's first OpenGL request fails on the Quest (the milestone measures exactly this: 10.5).

### 6.3 Load groups, and what the app answers for FreeCAD (`native/fission_app.cpp`)

**Why groups.** Android's C++ runtime (the NDK's libc++) compares `type_info` by address
(`c++/v1/typeinfo`, implementation 1), and the Android linker resolves the symbols of a library
loaded by `dlopen()` within that call's group (the global group, then the root's dependencies in
breadth-first order; `aosp-mirror/platform_bionic linker/linker.cpp`). A type without a key function
(Xerces' DOM interfaces, Boost's exception wrappers, PyCXX's exceptions, ...) has a weak `type_info`
copy in every library that uses it, so two groups bind two copies, and `dynamic_cast` / `catch`
between them fail: measured by the Xerces verifier on Android 10's bionic under qemu (13/13 checks in
the first group, 10/13 in a second one; `.fission180-cache/android/verify/xerces-c/run_verify.log`),
and for FreeCAD itself by `qemu_check.sh`'s control (27 `type_info` split when two FreeCAD libraries
are loaded one by one, `fission-apk.md` 4.2). Python imports each extension module with its own
`dlopen()`. So:

- **group 1**: `main()` `dlopen()`s `libfission180_app.so`, which needs what Qt's loader loaded
  before `main()` (libc++_shared, then the 12 Qt libraries in Qt's load order: those were bound in
  their own groups, and a symbol they define must bind to their copy for FreeCAD too; without this,
  `std::basic_filebuf<char>` and 7 more were split between libc++_shared and FreeCAD), libpython and
  FreeCAD's core libraries (`libFreeCADBase/App/Gui`);
- **group 2**: `libfission180_mods.so` (an empty library `build_apk.sh` links, step 4b) needs group 1's
  libraries in group 1's own breadth-first load order, then every FreeCAD module, OndselSolver,
  Fission180XR and pivy (`stage.py` `preload.txt`), under their APK names (a module whose SONAME is
  not its APK name, e.g. `libpym.lib.Part.so` with SONAME `Part.so`, through an empty link-time
  stand-in that carries the APK name: lld writes a library's SONAME into NEEDED). Because group 1
  comes first, a symbol group 1 defines binds to the same definition in both groups;
- `python/sitecustomize.py` `dlopen()`s `libfission180_mods.so` (named by the install plan's
  `F180_LOAD_GROUP`) the first time Python is about to load one of FreeCAD's extension modules
  (`<F180_HOME>/lib/*.so`, `Mod/`) or pivy's (it wraps `ExtensionFileLoader.create_module`, once).
  Not at start: FreeCAD's GUI modules read FreeCAD's preferences in static constructors
  (`src/Mod/Sketcher/Gui/EditModeCoinManagerParameters.cpp:59`), which crashed when all modules were
  loaded before FreeCAD's App had started (first design, one group; found with the Android linker's
  trace under qemu);
- Python's later `import Part` finds the same file loaded and reuses it (bionic matches by inode);
- inside group 2, a NEEDED name Android cannot install (`PartGui.so` needs `Part.so`) is matched
  against the SONAME of a library the root needs (bionic reads every direct NEEDED's SONAME before
  their own NEEDED): shown on Android 10's linker, and the same library alone fails ("library
  "Part.so" not found");
- `main()`'s own library (`libFission180_arm64-v8a.so`, loaded by Qt on Android's UI thread) needs
  none of FreeCAD's libraries: they load on Qt's main thread (the open point of section 11).

`check_apk.sh` fails an APK where a module is outside group 2 or inside group 1, group 2 does not
start with group 1's order, group 1 does not start with Qt's, or `main()`'s library needs FreeCAD's;
`qemu_check.sh` reads the bindings the linker made (`fission-apk.md` 4.2: 1,885 shared `type_info`,
one address each).

**What the app answers for FreeCAD** (`libfission180_app.so` comes before FreeCAD's libraries in
both groups, so these definitions take precedence for FreeCAD's libraries only; everything else is
passed on):

| FreeCAD does | On the Quest | The app answers |
|-|-|-|
| `readlink("/proc/self/exe")` to find its home folder (`ApplicationDirectories.cpp:737`) | the system's `app_process64` | `<F180_HOME>/bin/Fission180` (home = `<F180_HOME>/`, as 6.1's patch would); other paths: the real system call (`readlinkat`) |
| `QSurfaceFormat::setDefaultFormat(desktop OpenGL, compatibility profile)` before its `QApplication` (`src/Gui/Application.cpp:2526-2546`) | EGL there has no desktop OpenGL: Qt's shared context, and VR's context that copies its format (`fission180/vr_view.py:148`), could not be made | OpenGL ES 3.2, depth 24, stencil 8 (the manifest's level); a request already for OpenGL ES passes unchanged |
| links `Part.so` etc. by names Android never installs | the module would not load | group 2 (above) |

Each substitution is logged once (`[Fission 180] FreeCAD's home: ...`, `[Fission 180] FreeCAD asked
Qt for desktop OpenGL; on the Quest it gets OpenGL ES 3.2`). A FreeCAD patch (6.1, 6.2 item 4) can
replace the first two; the app's answer then changes nothing.

**FreeType.** Qt's `libQt6Gui_arm64-v8a.so` carries its own FreeType and exports its `FT_*`
functions; an unversioned reference from Coin, OCCT's TKService or FreeCAD's Part could bind to
Qt's copy for some functions and ours for others. Our `libfreetype.so` now gives every export the
version `F180_FREETYPE_2.14.1` (`deps/freetype/build.sh`, `f180_freetype.map`) and its users are
linked against it, so their references carry it and bind only to ours; `check_apk.sh` refuses an
unversioned `FT_` reference outside Qt.

## 7. Building

```
tools/fission180/android/app/build_apk.sh                  # auto (fission when W3's install exists), release
tools/fission180/android/app/build_apk.sh python-qt        # the milestone, release
tools/fission180/android/app/build_apk.sh fission debug    # the debuggable variant (adb shell run-as)
tools/fission180/android/app/linux_smoke.sh                # the shell's logic on Linux (no Android)
tools/fission180/android/app/qemu_check.sh [APK]           # the APK's Python on Android's bionic (qemu)
tools/fission180/android/app/qemu_root_34.sh               # Android 14's root; then F180_QEMU_ROOT=... qemu_check.sh
tools/fission180/android/app/activity_hosttest.sh [ASSETS] # FissionActivity.java on the PC's JVM
tools/fission180/android/app/activity_hosttest.sh ASSETS --time 3   # its unpack time
```

Needs: NDK r26b + SDK (`get_android_sdk.sh`; the script installs platform `android-34`, which
Gradle needs for `androidx.core 1.13.1`, Qt's template dependency), Qt 6.8.3 Android + host kit and
PySide6 (`deps/qt-pyside`), JDK 17+ (21 here), python3.11 on the build machine (compiles the
`.pyc`: 3.11's bytecode is the same in every 3.11.x). Gradle 8.10 and the Android Gradle plugin
8.6.0 come from Qt's template (wrapper); Maven Central sometimes answers 429: the script retries.
androiddeployqt + Gradle (and, for Fission, the two FreeCAD main files and Fission180XR) run under
`flock .fission180-cache/android/build.lock` (plan rule 5); `JOBS` (default 2). `F180_LOCK=0` runs
them at `nice 19` without the lock instead (for when another long build holds it: the python-qt
APK of section 8 was rebuilt that way while FreeCAD compiled).

Output: `.fission180-cache/android/apk/fission180-<flavour>.apk` (release) or
`fission180-<flavour>-debug.apk`, each with `.check.txt` and `.report.json`;
work folder `.fission180-cache/android/app-shell/<flavour>/`. Package names:
`org.fission180.pyqtcheck` (milestone), `org.fission180.Fission180` (the app, the desktop ID).
Signing: `.fission180-cache/android/keys/fission180-debug.keystore` (made once, PKCS12, RSA 3072,
password in `fission180-debug.pass` next to it; never committed; the file name says "debug" from
the first builds, it is our own key and signs both variants). The same key every build, so
`adb install -r` updates keep the app's data. Luca keeps the copy (sent 2026-12-14): when either
file is missing, or is another key (certificate SHA-256 not `c8a9a1ef...b1e8`), `build_apk.sh`
stops at step 1 and says to restore them (`signing_key.sh`; `F180_NEW_SIGNING_KEY=1` only on
purpose; `fission-apk.md` section 6). Variants (4.4): release by default (not
debuggable: what goes on the headset); debug on request (debuggable, so `adb shell run-as`
reaches the app's files: W6's quick updates). The native code is our Release build either way.
`F180_ALLOW_MISSING=1` builds even when a required input is missing; the check then says
INCOMPLETE (section 8): for trying the shell only, never for an APK that goes to Luca.
Version: Fission's `VERSION` + `-quest`; version code = UTC `yyDDDHHMM`, so every build installs
over the last.

## 8. Checks and results of this build

`check_apk.sh APK FLAVOUR [VARIANT]` (run by `build_apk.sh`): the variant (4.4; release or debug,
as aapt2 reads it, and it must be the one asked for), aapt2 badging (package, SDK 34/34,
`arm64-v8a` only), the manifest entries of section 3 (and exactly one `glEsVersion`), Qt's loader
lists, every library `lib*.so` and AArch64 with every `NEEDED` in the APK or an NDK public library
(API 34 stubs), no build-machine paths, one QtCore, `libc++_shared.so`, `main` exported, the GL
gate (4.3), the install plan (zips present, every link's library present, no ELF inside a zip,
stdlib zip stored, `encodings` in it), **the flavour's required parts**, apksigner v2/v3 and the
certificate's SHA-256, sizes.

Required parts: python-qt needs numpy (native modules + package), PySide6's QtCore/QtGui/QtWidgets
and the CA bundle (143 certificates in `ssl/cacert.pem`, the plan's `SSL_CERT_FILE`,
`sitecustomize.pyc`); fission needs these plus FreeCAD's core libraries (`libFreeCADBase/App/Gui`),
the Part module (`lib/Part.so` link), Coin, OCCT (`libTKernel.so`) with its licence files, pivy
and Fission180XR (`Fission180XR.so` link). A missing one **fails** the check (before this change
the check said "passed" for an APK without numpy). With `F180_ALLOW_MISSING=1` each missing part
is a WARNING line and the last line reads `check_apk: INCOMPLETE, required parts missing ...`
instead of "passed" (exit code 0, so a trial build goes on). Tried on the previous APK (debuggable,
Chaquopy's Python, no numpy, no bundle): without the variable **FAILED** ("required part missing:
numpy", "... CA bundle ..."); with it, INCOMPLETE; asked for `release`, FAILED ("the APK is debug,
release was asked for").

**Rebuilt with numpy, check passed** (first 08:49 with `F180_LOCK=0` while FreeCAD's compile held
the build lock; again 10:22 with the final shell: `JOBS=2 build_apk.sh python-qt`, release, no
`F180_ALLOW_MISSING`; integration agent): `.fission180-cache/android/apk/fission180-python-qt.apk`,
43,099,378 bytes, sha256 `800efab778d07b1a7081f2e1180e9f939c314e0036fb5dee80c4c383b8f4e928`,
versionCode `263481021`, versionName `0.1.0-beta.4.3.2.vr.3.1-quest`. `check_apk.sh`: **passed** (release variant): all
manifest entries (now also hand tracking, optional), 114 libraries, every NEEDED inside the APK or
an Android public library, GL gate as below, "FreeType references outside Qt: 15, all with the
version F180_FREETYPE_2.14.1" (Coin, relinked), required parts: numpy (14 native modules), PySide6,
CA bundle (143 certificates), licence texts (16 parts, `share/doc/licenses/README.txt`); signer
certificate SHA-256 `c8a9a1ef...b3e1e8` (the kept key, unchanged). Sizes: APK 43.1 MB; about 156 MB
on the headset after the first start (93.2 MB installed libraries, 19.8 MB unpacked files).
`qemu_check.sh`: exit 0; on Android 10's bionic the 17 standard modules, shiboken6, all 12 PySide6
modules, **numpy 1.26.4 (`linalg.solve` ok)** and `pivy.coin` imported through the renamed
libraries; "ssl: 143 CA certificates loaded ... set by sitecustomize"; Python finalised cleanly
(`.fission180-cache/android/app-shell/python-qt-qemu.log`). (One note, not a problem: numpy's
`random/bit_generator` module holds this machine's source path in a string.)

**The milestone APK built before** (`F180_ALLOW_MISSING=1 build_apk.sh python-qt`, release variant;
Python from deps/python's install in the prefix, CPython 3.11.14 with OpenSSL 3.6.0; pivy from
deps/pivy; numpy not there: deps/python's numpy step failed while this was built):
`.fission180-cache/android/apk/fission180-python-qt.apk`, 39,087,872 bytes, sha256
`93eb883a54bfd8db8bddc18303604b86ffe2cc71246da385b30020532cdf64c2`. `check_apk.sh`:
**INCOMPLETE** (only numpy missing; `.fission180-cache/android/apk/fission180-python-qt.check.txt`):

- variant **release** (no `application-debuggable`); `package: name='org.fission180.pyqtcheck'
  versionCode='263480733' versionName='0.1.0-beta.4.3.2.vr.3.1-quest'`, `sdkVersion:'34'`,
  `targetSdkVersion:'34'`, `native-code: 'arm64-v8a'`, launchable activity
  `org.fission180.FissionActivity`; all 15 manifest entries of section 3 found, one
  `glEsVersion` (`0x00030002`), `extractNativeLibs(0x010104ea)=true`. Gradle adds the permission
  `org.fission180.pyqtcheck.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION` (androidx.core's, for target
  SDK 33+; app-internal).
- Gradle: `assembleRelease` including `lintVitalRelease` and `stripReleaseDebugSymbols`,
  `BUILD SUCCESSFUL in 14s` (warm daemon, under the build lock).
- Qt's loader lists: `qt_libs` = `c++_shared` + the 12 Qt modules; `load_local_libs` = the
  platform plugin; `bundled_libs` empty (nothing of ours is loaded before `main()`).
- 100 libraries in `lib/arm64-v8a`, all `lib*.so`, all AArch64, every NEEDED inside the APK or one
  of Android's public libraries (used: `libEGL libGLESv2 libandroid libc libdl libjnigraphics liblog
  libm libz`), no build-machine paths. One QtCore, one `libc++_shared.so`.
- GL gate: plain GL only in `libQt6Gui` (89 names), `libQt6OpenGL` (90), `libQt6OpenGLWidgets` (6),
  PySide6 `QtGui` (103) and `QtOpenGL` (100): all Qt's real OpenGL ES, allowed. EGL only in
  `libQt6Gui` (18) and the platform plugin (8).
- Install plan: 1 zip (`python.zip`: 18 files, 15.3 MB unpacked: the stored stdlib zip with 560
  entries, `ssl/cacert.pem`, `sitecustomize.pyc`, `f180_selftest.pyc`, PySide6's, shiboken6's and
  pivy's Python), 68 module links (54 in `lib-dynload`, 12 PySide6 modules, `Shiboken`, pivy's
  `_coin`), plan line `env SSL_CERT_FILE ${F180_HOME}/ssl/cacert.pem`.
- Required parts: numpy **MISSING**; PySide6 ok; CA bundle ok (143 certificates, `SSL_CERT_FILE`,
  sitecustomize).
- The APK's `classes.dex` holds the new `FissionActivity` (`waitForFiles`, `progress`, `s_status`:
  `dexdump`); the native entry references `org/fission180/FissionActivity` / `waitForFiles` and
  `QJniObject::callStaticObjectMethod` (`llvm-strings`, `llvm-nm -D`).
- Signature: APK Signature Scheme v3, signer certificate SHA-256
  `c8a9a1ef9e4ed2e4c9a036318223feaf745ef72cac41dfa02feca83bcdf3b1e8` (the kept key, the same as
  before, so it installs over the earlier milestone APK).
- Sizes, MB in the APK / unpacked: Qt + libc++ 10.4 / 27.9; PySide6 + shiboken6 7.2 / 20.9; Python
  (libpython, 54 stdlib modules) 3.8 / 10.8; Coin + gl4es + pivy 5.2 / 20.0; other libraries
  (OpenSSL, SQLite, libffi, xz, ...) 3.1 / 6.9; `python.zip` 4.9 / 15.3; Java code and resources
  4.4. **APK 39.1 MB; on the headset after the first start about 141 MB** (APK + 86.5 MB installed
  libraries + 15.3 MB unpacked files).
- The debuggable variant from the same sources (`build_apk.sh python-qt debug`, 59 s in all):
  `fission180-python-qt-debug.apk`, 42,588,430 bytes, sha256
  `83d49aa5e62523630ea50b3e74fdfe8fe1449784b9fafdebd536e292884d333d`; check reports variant
  **debug**, INCOMPLETE for numpy only, same signer certificate.
- On Android's bionic under qemu (9.1) this APK: exit 0, deps/python's Python found itself from the
  layout, the probe's 17 standard library modules (`zlib` ... `_struct`, `ssl`), shiboken6, all 12 PySide6 modules and `pivy.coin`
  (558 ms under qemu) imported through the renamed libraries; `ssl: 143 CA certificates loaded, the
  bundle ... has 143 | set by sitecustomize`; numpy "not available here"; Python finalised cleanly.
- **Not in this APK**: numpy (deps/python's numpy build stopped at
  `numpy/linalg/_umath_linalg ... lapack_lite_f2c_blas.c.o`, `ninja: build stopped`). On the
  headset the required "numpy" check will report FAILED; every other check can pass.

## 9. The same shell on Linux (`linux_smoke.sh`)

Same `stage.py`, same plan, `FissionActivity`'s install steps in Python (`emulate_activity.py`:
results folder and `install-status.txt` first, as the activity; it prints the activity's
environment as shell exports, which `linux_smoke.sh` and `qemu_check.sh` source after
`deps/common.sh`. The build id is exported as `F180_BUILD_ID`, in the activity too: the old name
`F180_BUILD` replaced common.sh's build folder variable in those scripts. `emulate_activity.py` now
refuses any name `deps/common.sh` assigns, tried with a plan line `env F180_BUILD ...`: "F180_BUILD
would replace deps/common.sh's variable(s) of the same name", exit 1), `main_python_qt.cpp`
compiled for Linux, with the FreeCAD 1.1.4 AppImage's Python 3.11.14, PySide6 6.8.3, numpy 1.26.4
and pivy (Coin 4.0.3); Qt's offscreen platform; sandbox (4 shared x86-64 cores, no GPU).

Result: **PASSED**, all required checks, Python finalised cleanly (`main()` exit 0):
- Python found itself from `argv[0]` alone: prefix, `sys.path` as in 5.1, `encodings` from
  `lib/python311.zip` (636 stdlib files compiled from the AppImage's sources, stored, 12.1 MB);
- every native module through a renamed library + link (110 links, 113 libraries): `ssl`, `sqlite3`,
  `ctypes`, `lzma`, `bz2`, `decimal`, `zlib`; shiboken6, the 12 PySide6 modules; numpy
  (`linalg.solve`, random); pivy (`SoDB.init`, a scene);
- https (5.4), rerun 2026-12-14 with the CA bundle: "python: ssl uses the APK's CA bundle" **ok**:
  `OpenSSL 3.6.0 1 Oct 2025; 143 CA certificates from .../files/f180/ssl/cacert.pem (urllib's
  default too); ClientHello 1516 bytes`, `ssl.default_paths_set_by = sitecustomize`,
  `SSL_CERT_FILE` set by the activity's plan (`emulate_activity.py`). On this glibc Linux OpenSSL
  reads the variable itself too (`ssl.openssl_own_lookup_certificates = 143`,
  `process.at_secure = 0`); its built-in path is the AppImage build machine's
  (`/home/runner/work/FreeCAD/.../ssl/cert.pem`), as on the Quest a path that does not exist;
- PySide6 on the `QApplication` made in C++: `setAutoSipEnabled(False)`; a never-shown
  (`WA_DontShowOnScreen`) widget is visible to Qt, paints, and `grab()` returns the right colour
  (qt-on-quest.md 4.3 confirmed on Linux); SVG renders; PNG/SVG/JPEG readers present;
- the GL checks fail on the offscreen platform (no GL there), as expected; the Quest answers them.
Numbers (one run, Linux, not the Quest): whole check 720 ms; import ms QtCore 22.7, QtGui 6.5,
QtWidgets 6.4, numpy 227, pivy 172; RSS 29 MB at Python start, 120 MB at the end (RssAnon 46 MB).

What Linux cannot show: Android's linker and namespaces, Qt's Android plugin, the Quest's EGL, Horizon
OS's launcher.

### 9.1 The APK's own libraries on Android's C library (`qemu_check.sh`)

`qemu_check.sh` takes the built APK apart as Android installs it (`lib/arm64-v8a` -> a library
folder), runs the activity's install step (`emulate_activity.py`, the Java steps in Python), and
starts the APK's Python with FreeCAD's configuration and `argv[0] = <F180_HOME>/bin/Fission180`
(`native/qemu_pyprobe.c`) under `qemu-aarch64` on Android 10's real `linker64` and bionic (the
arm64 emulator image deps/python prepares: `.fission180-cache/android/build/python/qemu-root`).
Result on the first milestone APK (Chaquopy's Python): **exit 0**. `sys.prefix` = `<F180_HOME>`, the same `sys.path` as 5.1,
`encodings` from `lib/python311.zip`; through the renamed libraries and links: `zlib`, `_ssl`,
`ssl`, `_sqlite3`, `_ctypes`, `_lzma`, `_bz2`, `_decimal`, `_hashlib`, `_json`, `unicodedata`,
`_socket`, `select`, `pyexpat`, `_datetime`, `math`, `_struct`, `shiboken6` and all 12 PySide6
modules (`QtCore` 247 ms, `QtGui` 170 ms under qemu); Python finalised cleanly. numpy and pivy:
not in that APK. The release APK of section 8 (deps/python's Python, pivy) passed the same way,
plus `pivy.coin` and the CA bundle check (143 of 143 certificates, set by `sitecustomize`); the
probe now also requires numpy and pivy whenever the APK carries them. Android 10's linker warns once about a newer entry in `libc++_shared.so`
("unused DT entry ... type 0x70000001", ignored). So the renaming and the links work on bionic
itself, not only on Linux. Not shown there: the app's own linker namespace, Qt's Java side, API 34.

### 9.2 The activity's own Java on the PC (`activity_hosttest.sh`)

`activity_hosttest.sh` compiles the real `FissionActivity.java` with small stand-ins for the
Android classes it uses (`hosttest/stubs`: `Os`, `Log`, `AssetManager`, `ApplicationInfo`, `Bundle`,
`SystemClock`, and a `QtActivity` whose `onCreate` does what Qt and our `main()` do: start
"QtMainThread", which calls `FissionActivity.waitForFiles()` like `f180::waitForAppFiles()`) and
runs `hosttest/HostTest.java` on a real staged package. The same file also compiles cleanly
(`javac -Xlint:all`) against the real `android-34/android.jar`, Qt 6.8.3's `Qt6Android.jar` and
Qt's `bindings/QtActivity.java`. Scenarios, all **passed** on the python-qt package of section 8
(`noplan` added after the full-tree run, passed on the python-qt package) and on the full-tree
package below:
- `fresh`: the zips are held by a closed gate (slow storage, made deterministic): `onCreate`
  returned and Qt's `onCreate` ran on the UI thread while the unpack thread `f180-unpack` waited;
  `main()` was still waiting; `F180_RESULTS_DIR` and `install-status.txt` ("unpacking: ...") existed
  before a single zip byte was read; no stamp yet. Gate open: `main()`'s wait returned `""`, the
  stamp, `lib/python311.zip`, every link of the plan, `bin/Fission180` and the CA bundle are there,
  `SSL_CERT_FILE` names it, `install-status.txt` says "ready ... unpacked in N ms", nothing left in
  `f180.new`/`f180.old`, every environment variable was set on the UI thread, `F180_BUILD_ID` set
  and `F180_BUILD` not;
- `again`: no unpack thread, `main()` does not wait (0 ms), "already in place"; a second
  `onCreate` in the same process prepares nothing again;
- `noexternal`: no external files folder: results go to `<files>/results`;
- `broken`: the first zip damaged: `main()` gets "unpacking the app's files failed:
  java.io.EOFException", `install-status.txt` starts "FAILED" (with the stack trace), no stamp (the
  next start tries again), `progress()` says FAILED;
- `noplan`: no `install.txt` in the APK: `onCreate` still returns and Qt still starts, `main()` gets
  "preparing the app's files failed: java.io.FileNotFoundException ...", `install-status.txt` says
  FAILED, `F180_INSTALL_ERROR` is set.
- The status screen and the device's description (2026-12-14, `fix/fin-android-app`; stand-ins
  for `View`, `ViewGroup`, `FrameLayout`, `ScrollView`, `TextView`, `PackageManager`, `Environment`,
  `android.R`; the stand-in `QtActivity` puts Qt's layout in the content view as Qt does, and
  queues `runOnUiThread` from other threads for the test to run on "main"): `status` (a headset:
  nothing shown by itself; `showStatus` from Qt's main thread touches no view there, the UI thread
  puts the text over Qt's view, on top; "" and null hide it; shown again it is the same one view;
  `F180_VR_HEADSET=1`, `F180_SHARED_DOCUMENTS`, `F180_ALL_FILES_ACCESS=1`), `phone` (not a
  headset: "Fission 180 is starting" at once while the unpack waits, its end shown, views touched
  on the UI thread only, Python's text then replaces the activity's for good), `devicefail` (every
  device question throws: a headset, no access, no shared folder assumed; Qt still starts),
  `nocontent` (no content view: logged, nothing thrown). All passed; `FissionActivity.java` also
  compiles against the real `android-34/android.jar` with Qt's `QtActivity.java` and
  `Qt6Android.jar` (`javac -Xlint:all --release 8`: no warning but Java 8's own). Whether the text
  is really seen (a phone; on the Quest, whether Horizon OS shows an immersive app's Android view at
  all) only a device shows. `F180_HOSTTEST_DIR` gives the test a work folder of its own.

**Unpack time** (`--time N`: N first starts on fresh folders, the real Java; sandbox: 4 shared
x86-64 cores, HotSpot JVM 21, ext4 on a virtual disk, other agents' builds running; the first run
of each series is a cold JVM, as a first start is):

| Zips | Files | Unpacked | Zips in the APK | ms (runs) |
|-|-|-|-|-|
| python-qt, Chaquopy's Python (the APK before this change) | 13 | 11.6 MB | 4.3 MB | 199, 83, 83, 81, 78 |
| python-qt, deps/python's Python (section 8) | 18 | 15.3 MB | 4.9 MB | 202, 119, 103, 92, 105 |
| fission dry run (section 6: Mod/Part + Fission + Python, numpy, pivy) | 3,407 | 79.2 MB | 33.1 MB | 991, 714, 822, 671, 704 |
| **full tree**: Python + numpy + pivy, Fission, and all 30 workbenches of the FreeCAD 1.1.4 AppImage (`Mod`, `Ext`, `share/Gui`, `share/Mod`): the upper bound of the Fission APK | 6,811 | 277.4 MB | 86.3 MB | 2190, 2500 (cold); 1691, 1731, 1902 |

(The full tree was staged with `stage.py --flavor fission --machine X86-64` from the AppImage, like
the dry run of section 6, into `.fission180-cache/android/app-shell/unpack-measure/`.) In every run
`onCreate` itself took 1-109 ms on the UI thread (the larger numbers are a cold JVM loading classes).

**What the headset may take (a guess, not measured):** the work is inflating (zlib, native code
under Java's `Inflater` on both) and creating files. The Quest 3's cores are slower than these
x86-64 cores and its storage is encrypted per file (Android's file-based encryption), so creating
6,800 files costs more there. Guess: about 1.5x to 4x this machine, so **about 0.2-0.5 s for the
Python check and 3-10 s for a Fission APK of the full tree's size** on the first start after an
install or update (less if W3 ships fewer workbenches; Fission's own zip alone is 3,032 files).
The headset logs the real number ("files for build ... ready in N ms") and writes it into
`install-status.txt`; until then the headset shows Horizon's loading dots. Other starts skip it.

## 10. What only the headset can confirm

Run the milestone (a Claude session on the PC with the Quest on USB can do all of it):

```
adb install -r fission180-python-qt.apk                                         # the release variant
adb shell am start -n org.fission180.pyqtcheck/org.fission180.FissionActivity   # or Library > Unknown sources
adb logcat -s Fission180                                                        # live
adb pull /sdcard/Android/data/org.fission180.pyqtcheck/files/                   # results-python-qt.txt, install-status.txt
```

The app shows Horizon's loading dots (it opens no VR session), runs the check in a few seconds
and closes by itself. Facts it records for the next steps:

1. Horizon OS opens an app with both VR categories (qt-on-quest risk 1).
2. First start: unpack time (logged "files for build ... ready in N ms", also in
   `install-status.txt`; the guess is in 9.2); later starts skip it. Android shows no "app not
   responding" while it runs (the unpack is off the UI thread).
3. Android's linker accepts the renamed modules through links inside the app's own linker
   namespace (on bionic itself already shown, 9.1), from a **release** APK, i.e. with Android
   installing only `lib*.so` files (4.4).
4. Qt's Android platform in an immersive activity: `QApplication`, a never-shown widget painting
   and grabbing, screen size / pixel ratio / DPI (qt-on-quest risk 5: panel texture memory).
5. EGL: an OpenGL ES 3.2 context through Qt (needed by W4a/W5) and whether FreeCAD's desktop-GL
   request fails (qt-on-quest 5.1, the reason for change 6.2.4).
6. Fonts found and the time to list them (qt-on-quest 4.4).
7. `ssl`: the required check proves that the default context holds the APK's 143 certificates
   and starts a TLS handshake (5.4); facts recorded besides: `process.at_secure` (expected 1: the
   reason OpenSSL ignores `SSL_CERT_FILE`), what OpenSSL finds on its own
   (`ssl.openssl_own_lookup_certificates`, expected 0), where it looks
   (`ssl.get_default_verify_paths()`) and whether Android's folders
   (`/system/etc/security/cacerts`, `/apex/com.android.conscrypt/cacerts`) exist.
8. Import times and memory on the Quest's CPU (W7).
9. A clean exit (Python finalised, Qt's `exit()`).

## 11. Open points

- Step 2 is built (`fission-apk.md`). 6.1 and 6.2's SONAMEs and item 4 are answered by the app
  (6.3); FreeCAD patches would be the cleaner fix and would make those answers no-ops.
- The milestone is rebuilt with numpy and passes (section 8).
- **Qt loads the libraries on the UI thread**: `super.onCreate` (Qt's `loadQtLibraries`) loads Qt
  and `libFission180_arm64-v8a.so` on Android's UI thread at every start. FreeCAD's libraries are no
  longer among them: `main()` loads group 1 and Python group 2 (6.3) on Qt's main thread. What
  remains on the UI thread is Qt itself and libpython; both group loads are logged with their time
  ("FreeCAD's core libraries loaded in N ms", "FreeCAD's modules loaded as one group (..., N ms)").
- A VR-visible "preparing Fission" screen: an immersive app shows only Horizon's loading dots
  before its VR session; `FissionActivity.progress()` is there for whoever draws one.
- The busy-frame / XR-thread design (qt-on-quest 3.4) and Fission180XR's EGL binding are W4a's.
