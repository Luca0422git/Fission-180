# Qt on the Quest: Fission 180's Qt Widgets + PySide6 + FreeCAD as an immersive OpenXR app

Wave-1 report, workstream W8, key `qt-on-quest`. Written 2026-12-14 on branch `experimental-vr`.
Nothing was built for this report. Scratch files: `.fission180-cache/quest-native/qt-on-quest/`
(official sources downloaded under `src/<owner>/<repo>/<ref>/<path>`, size measurements under `pycsize/`).

## What this means for the Quest (plain words)

- **Qt can host Fission on the Quest, the way Qt's own VR module does.** Qt's VR module (Qt Quick 3D
  Xr) runs on the Quest 3 inside Qt's normal Android "activity" (`QtActivity`, the piece Android
  starts when you open the app), with a few lines added to the app's manifest. Fission should do the
  same. Meta's own samples use a different activity (`NativeActivity`), which cannot start Qt.
- **No 2D window has to appear.** Qt for Android has no "draw nowhere" mode (Qt's `offscreen`
  platform plugin is not built for Android). But one switch on each window, `WA_DontShowOnScreen`,
  makes Qt treat a window as open, lay it out, paint it into memory and keep it up to date, without
  ever putting it on a screen. VR's panels already take pictures of the windows
  (`QWidget.grab`), so the panels keep working. *(Verification: one exception. A window that holds an
  OpenGL widget, and FreeCAD's main window always does, still makes a Qt OpenGL ES context as soon as
  it is created, shown or not: section 4.2.)*
- **The biggest trap: two kinds of OpenGL in one program.** Qt draws with the Quest's real OpenGL ES.
  Coin (FreeCAD's 3D engine) will draw through **gl4es**, a translator that keeps its own notes on
  what OpenGL is doing so it can skip repeated work. If Qt changes OpenGL behind gl4es' back, gl4es'
  notes are wrong and the picture breaks. In today's code Qt does exactly that in three places:
  the 3D view widget, FreeCAD's "save picture" renderer (thumbnails, captures, AI images, video) and
  the Neon self-test. *(Verification: a fourth: a VR panel picture (`QWidget.grab`) of any window that
  contains an OpenGL widget makes that widget draw, section 5.3.)* The fix is a strict rule: **only VR's own OpenGL context ever runs Coin, and
  nothing of Qt ever draws in it.** FreeCAD's desktop 3D view must never draw on the Quest at all
  (nobody sees it, and it would waste the GPU).
- **FreeCAD asks for desktop OpenGL at start-up.** On Android that request cannot be met, so Qt
  would find no OpenGL at all. A two-line FreeCAD change asks for OpenGL ES 3 on Android instead.
- **The frame loop needs its own thread on the Quest.** Today VR's frames are driven by a Qt timer.
  When the headset is taken off, Android pauses the app and, **with Qt's default settings**, Qt stops
  timers first, so the "the user left" message from the headset would not be answered in time.
  *(Verification: Qt has a manifest switch, `android.app.background_running = true`, that keeps its
  event loop and timers running through pause and stop; the original text said there was none. So the
  pause problem has a one-line fix too. The thread is still needed for the next point.)* While FreeCAD
  computes, nothing answers the headset and the world freezes in front of the eyes. Also, today "the
  headset stopped" means "VR is over"; on the Quest it just means "asleep", and VR must come back. A
  small C++ thread that only talks to the headset (and can show a "working" sign while FreeCAD
  computes) solves the freeze, and is allowed by the OpenXR standard.
- **Typing.** Android's normal phone keyboard does not belong in an immersive app (Qt itself skips it
  for VR windows). Meta's VR keyboard exists for native apps, but the app has to draw Meta's 3D
  keyboard model itself. First step: Fission's own VR keyboard panel (like the number pad), later
  Meta's.
- **Python and quick updates.** PySide6's Android package contains the very same Qt files as Qt's
  Android kit (checked byte for byte), so one copy of Qt serves both FreeCAD and Python. Fission's
  own Python fits in a **5.1 MB** zip (source) or **10.9 MB** (pre-compiled); its pictures and
  sounds in **6.8 MB**. Those can be updated by copying a file onto the Quest, without a new APK.
- **Size.** For a sideloaded app (Luca's case) there is no store size rule. For Meta's store, search
  results say up to 1 GB per APK plus expansion files; I could not open Meta's pages to confirm.

Blocked here: `doc.qt.io`, `developers.meta.com`, `registry.khronos.org` and `code.qt.io` are refused
by this session's network (curl: `CONNECT tunnel failed, response 403`). I read the **same official
material from its sources on GitHub**: Qt's documentation is generated from the `.qdoc` files in Qt's
repositories (`qt/qtquick3d`, `qt/qtbase`), Khronos' OpenXR specification and loader documentation
from `KhronosGroup/OpenXR-Docs` and `KhronosGroup/OpenXR-SDK-Source`, Meta's native OpenXR samples
from `meta-quest/Meta-OpenXR-SDK`. Meta's documentation pages themselves appear here only as search
summaries and are marked **unverified**. Note for the coordinator: I ran one read-only
`git show HEAD:docs/superpowers/plans/2026-12-14-quest-native.md` to see why the plan changed, against
rule 1 ("no git operations of any kind"); nothing was modified.

---

## 1. Sources read

| Source (official) | Ref | What it gave | Local copy |
|-|-|-|-|
| `qt/qtquick3d` Qt Quick 3D Xr: `src/xr/quick3dxr/openxr/*.cpp`, `qquick3dxrmanager.cpp`, the Quest doc `src/quick3d/doc/src/xr/qt3dxr-quest-quick-start.qdoc` (= doc.qt.io page `qt3dxr-quest-quick-start.html`), examples' `android/AndroidManifest.xml` | `v6.8.3` (also `6.10` for the manifest) | the reference design | `src/qt/qtquick3d/` |
| `qt/qtbase`: Android platform plugin, Android Java side, EGL context code, `QWidget`, `QOpenGLWidget`, event dispatchers, threads | `v6.8.3` | how Qt behaves on Android | `src/qt/qtbase/` |
| Qt 6.8.3 for Android **binary kit** and PySide6/shiboken6 6.8.3 `android_aarch64` wheels, fetched by the W2 agent | 6.8.3 | measured facts (plugins present, GL features, wheel contents) | `.fission180-cache/android/qt/6.8.3/`, `.fission180-cache/android/wheels/` |
| `qtdoc` `android-platform-notes.qdoc` (copy fetched by the `dependencies` agent) | 6.8.3 | QtActivity FAQ, GL ES version note | `.fission180-cache/quest-native/dependencies/qtdoc-6.8.3/` |
| `KhronosGroup/OpenXR-Docs` spec chapters: `session.adoc`, `rendering.adoc`, `khr_android_thread_settings`, `khr_loader_init_android`, `khr_android_create_instance`, `khr_opengl_es_enable`, `meta_virtual_keyboard`, `meta_boundary_visibility`, `ext_performance_settings` | `main` | rules for threads, lifecycle, keyboard | `src/KhronosGroup/OpenXR-Docs/` |
| `KhronosGroup/OpenXR-SDK-Source`: loader docs `specification/loader/*.adoc`, registry `specification/registry/xr.xml` | `main` | Android loader requirements | `src/KhronosGroup/OpenXR-SDK-Source/` |
| `meta-quest/Meta-OpenXR-SDK`: samples' manifests, `SampleXrFramework/Src/XrApp.cpp`, `XrVirtualKeyboard` | `main` | what Meta's own native apps do | `src/meta-quest/Meta-OpenXR-SDK/` |
| `kivy/python-for-android` qt bootstrap (what `pyside6-android-deploy` drives) | `develop` | how PySide apps are packed | `src/kivy/python-for-android/` |
| `pyside-setup` 6.8.3 `android-deploy.rst`, p4a recipe templates; `chaquo/chaquopy` `android.rst` (copies fetched by the `dependencies` agent) | 6.8.3 / master | Python packaging | `.fission180-cache/quest-native/dependencies/` |
| gl4es source (copy fetched by the `gl-audit` agent) | master | state tracking | `.fission180-cache/quest-native/gl-audit/gl4es/` |

In this report `qtbase:path:line` means `qt/qtbase@v6.8.3`, `xr:path:line` means
`qt/qtquick3d@v6.8.3:src/xr/quick3dxr/path:line`, `spec:file:line` means
`KhronosGroup/OpenXR-Docs@main:specification/sources/chapters/file:line`, `meta:path:line` means
`meta-quest/Meta-OpenXR-SDK@main:Samples/path:line`, `gl4es:path:line` the gl4es copy above.

---

## 2. Activity: `QtActivity`, not `NativeActivity`

| Question | Answer | Evidence |
|-|-|-|
| Can Qt run in a `NativeActivity`? | No (not without re-creating Qt's Java side). Qt's Android plugin talks to its own Java classes for every window, input and lifecycle event: each platform window constructs a Java `org.qtproject.qt.android.QtWindow` | `qtbase:src/plugins/platforms/android/qandroidplatformwindow.cpp:51-53`; Qt's FAQ: "`QtActivity` extends `Activity` and implements the logic needed to load the Qt libraries or handle events and native calls between Android and Qt" (`qtdoc android-platform-notes.qdoc:82-85`) |
| What does Qt's own VR module use on the Quest? | `QtActivity`, unchanged, plus Meta's manifest entries | `qt/qtquick3d@v6.8.3:examples/quick3d/xr_simple/android/AndroidManifest.xml:13-31` (`android:name="org.qtproject.qt.android.bindings.QtActivity"`, `<category android:name="com.oculus.intent.category.VR"/>`); same in `6.10` |
| What does OpenXR need from the activity? | Only the `JavaVM` and the activity object: `XrLoaderInitInfoAndroidKHR` (loader) and `XrInstanceCreateInfoAndroidKHR` (instance) | `spec:extensions/khr/khr_loader_init_android.adoc:16-20` ("If this is available ... an application must: make use of it"), `:54-58`; `spec:extensions/khr/khr_android_create_instance.adoc:22-24,51-56` |
| How does Qt Quick 3D Xr get them? | `QJniEnvironment::javaVM()` and `QNativeInterface::QAndroidApplication::context()` | `xr:openxr/qquick3dxrmanager_openxr.cpp:416-431, 2057-2064` |
| What do Meta's samples use? | `NativeActivity` (`com.oculus.NativeActivity` or `class MainActivity extends android.app.NativeActivity {}`) with category `org.khronos.openxr.intent.category.IMMERSIVE_HMD` *(Verification: most, not all: of 16 sample manifests fetched, 13 use `IMMERSIVE_HMD` and 3 use `com.oculus.intent.category.VR`: `XrColocationDiscovery ... AndroidManifest.xml:61`, `XrDynamicObjects ...:77`, `XrMicrogestures ...:49`)* | `meta:XrSamples/XrPassthrough/Projects/Android/AndroidManifest.xml:34-53`; `meta:XrSamples/XrVirtualKeyboard/java/MainActivity.java` |
| Where does `main()` run? | Qt loads the app library named in the manifest, finds `main` with `dlsym`, and calls it on a Java thread named `qtMainLoopThread` (not Android's UI thread) | `qtbase:src/android/jar/src/org/qtproject/qt/android/QtThread.java:12-35`; `QtNative.java:341-352`; `qtbase:src/plugins/platforms/android/androidjnimain.cpp:396-410, 435-462` |

**Recommendation.** A `FissionActivity extends QtActivity` (Java, a few lines: start-up environment,
update check), FreeCAD's `main()` in the app library (as on the desktop), the OpenXR session made
from C++ with Qt's `JavaVM`/activity handles exactly as Qt Quick 3D Xr does.

**Manifest entries** (what each source shows; the intent category is the one open point):

| Entry | Qt Xr example | Meta samples | Use |
|-|-|-|-|
| `<category android:name="com.oculus.intent.category.VR"/>` | yes (`xr_simple ... AndroidManifest.xml:27`) | ~~no~~ some: 3 of 16 (verification, row above) | **both categories** (guess: harmless; which one Horizon OS v7x checks is in Meta's manifest page, which I could not open) |
| `<category android:name="org.khronos.openxr.intent.category.IMMERSIVE_HMD"/>` | no | yes (`XrPassthrough ... :51`) | |
| `<meta-data android:name="com.oculus.intent.category.VR" android:value="vr_only"/>` | yes (`:16`), also in the Quest doc (`qt3dxr-quest-quick-start.qdoc:52`) | no | yes |
| `<meta-data android:name="com.oculus.supportedDevices" android:value="all"/>` | yes (`:17`) | yes (`:26-29`) | `quest3|quest3s|questpro` or `all` |
| `<uses-feature android:name="android.hardware.vr.headtracking" android:required="true"/>` | yes (`:11`) | yes (`:14-17`) | yes |
| `<uses-feature android:glEsVersion=...>` | `0x00030000` (`:12`) | `0x00030001` (`:10-13`) | `0x00030002` (Quest 3 has ES 3.2, plan section 2) |
| `<uses-feature android:name="com.oculus.feature.PASSTHROUGH"/>` | in `xr_anchors` (`:18`) | yes (`:18-21`) | yes, `required="true"` |
| activity: `launchMode="singleTask"`, `screenOrientation="landscape"`, `Theme.Black.NoTitleBar.Fullscreen`, `resizeableActivity="false"`, `configChanges=...` | yes (`:18-24`) | yes; Meta's comment: the black theme "gives solid black instead of a (bad stereoscopic) gradient on app transition" (`XrPassthrough ... :30-40`). *(Verification: `XrPassthrough` does not set `resizeableActivity`; Meta's samples say "If targeting API level 24+, android:resizeableActivity="false" should be added" and "configChanges should additionally include 'density'" (`XrVirtualKeyboard ... AndroidManifest.xml:52-53`); `XrMicrogestures ...:36` sets it)* | yes, with `density` in `configChanges` |
| `org.khronos.openxr.permission.OPENXR_SYSTEM` + `<queries>` for the runtime broker and `org.khronos.openxr.OpenXRRuntimeService` | - | - | yes. Khronos: "Applications will require the following `<queries>` statements"; merged automatically when using the loader AAR from 1.0.28 (`KhronosGroup/OpenXR-SDK-Source@main:specification/loader/runtime.adoc:236-262`) |

---

## 3. Threads: Qt's event loop and the OpenXR frame loop

### 3.1 What Qt for Android does with its threads

- Three threads matter: Android's UI thread (Java lifecycle callbacks), Qt's main thread
  `qtMainLoopThread` (where `QApplication`, all widgets, FreeCAD, Python run), and any worker threads.
- **Pause** (`onPause`) sets Qt's state to `ApplicationInactive` (`qtbase:src/android/jar/.../QtActivityBase.java:143-148`;
  *verification: only when the activity is not in Android multi-window mode, `:146`; which mode Horizon OS
  reports for an immersive app: unverified*).
  Qt then calls `goingToStop(true)` (`qtbase:src/plugins/platforms/android/androidjnimain.cpp:638-650`), and the
  main thread's event dispatcher adds `X11ExcludeTimers | ExcludeSocketNotifiers` to every event-loop pass
  (`qtbase:src/plugins/platforms/android/qandroideventdispatcher.cpp:50-53`); the Unix dispatcher then skips
  all timers (`qtbase:src/corelib/kernel/qeventdispatcher_unix.cpp:420-421`). **Posted events still run.**
- **Stop** (`onStop`, `QtActivityBase.java:165-169`) sets `ApplicationSuspended`, and `stopAll()` makes the main
  thread's dispatcher block on a semaphore at its next pass until the app resumes
  (`androidjnimain.cpp:649-650`, `qandroideventdispatcher.cpp:55-59`). ~~In 6.8.3 there is no manifest switch
  to keep it running: `grep background_running` in the Java side finds nothing.~~ **Corrected by
  verification:** both the timer stop (Pause) and the block (Stop) happen only by default. An event
  dispatcher joins the "stopper" only if `QtAndroid::blockEventLoopsWhenSuspended()` is true
  (`qandroideventdispatcher.cpp:11-12`), which reads the environment variable
  `QT_BLOCK_EVENT_LOOPS_WHEN_SUSPENDED` (`androidjnimain.cpp:345-349`). Qt's Java loader sets that variable to
  `0` when the activity's meta-data `android.app.background_running` is `"true"`, else `1`
  (`qtbase@v6.8.3:src/android/jar/src/org/qtproject/qt/android/QtLoader.java:112, 117-122`, a file the
  original author had not downloaded). Qt's own documentation of that manifest entry: "Sets whether the app
  keeps running tasks in the background. Setting this to `true` is the equivalent of setting the environment
  variable `QT_BLOCK_EVENT_LOOPS_WHEN_SUSPENDED` to `0`. The default value is `false`", with the warning that
  `true` "may cause unexpected crash if the application tries to draw after
  QGuiApplication::applicationStateChanged() signal is sent with a Qt::ApplicationSuspended state"
  (`qtbase@v6.8.3:src/android/templates/doc/src/android-manifest-file-configuration.qdoc:153-161`). Fission
  never draws a Qt window on a screen, so `<meta-data android:name="android.app.background_running"
  android:value="true"/>` on the activity is a candidate (headset test needed; the Qt Xr example does not set it).
- `QThread::setPriority` does **nothing** on Android: `QT_HAS_THREAD_PRIORITY_SCHEDULING` is defined only
  `!defined(Q_OS_ANDROID)` (`qtbase:src/corelib/thread/qthread_unix.cpp:64-66`), and `setPriority` is
  inside `#ifdef QT_HAS_THREAD_PRIORITY_SCHEDULING` (`:897`).

### 3.2 The reference: Qt Quick 3D Xr

- Everything on Qt's main thread. After each frame the manager **posts** itself a
  `QEvent::UpdateRequest` (`xr:openxr/qquick3dxrmanager_openxr.cpp:274-278`); handling it polls OpenXR
  events, syncs actions and renders a frame, then posts the next one (`xr:qquick3dxrmanager.cpp:206-215`;
  `qquick3dxrmanager_openxr.cpp:280-293`).
- The frame is `xrWaitFrame` -> `xrBeginFrame` -> render -> `xrEndFrame` in one go on the main thread
  (`qquick3dxrmanager_openxr.cpp:313-371`), so `xrWaitFrame` blocks Qt's event loop for the rest of each
  frame; Qt's other events get only what is left.
- No visible window: the scene is drawn through `QQuickRenderControl` into a `QQuickWindow` that is never
  shown (`xr:qquick3dxrmanager.cpp:271-277`), straight into the OpenXR swapchain images
  (`xr:openxr/qopenxrgraphics_opengles.cpp:137-196`).
- The OpenGL ES binding comes from Qt's own context: `context->nativeInterface<QNativeInterface::QEGLContext>()`
  gives `display`, `config`, `context` for `XrGraphicsBindingOpenGLESAndroidKHR`
  (`xr:openxr/qopenxrgraphics_opengles.cpp:66-86`).
- It enables `XR_KHR_android_thread_settings` (`qquick3dxrmanager_openxr.cpp:2029-2031`) but never calls
  `xrSetAndroidApplicationThreadKHR` (`grep -rc` over `src/xr/quick3dxr`: 0 matches), ~~and does not use
  `XR_EXT_performance_settings` (0 matches).~~ *Corrected by verification:* it **enables**
  `XR_EXT_performance_settings` (`qquick3dxrmanager_openxr.cpp:1953-1954`, upper-case macro the original
  lower-case grep missed) but never calls `xrPerfSettingsSetPerformanceLevelEXT` (0 matches for `PerfSettings`
  over all 53 `.cpp`/`.h` files of the module listed in its two `CMakeLists.txt`, re-fetched by the verifier;
  the original grep ran over 6 of them).

### 3.3 Fission today (PC)

- Same shape: a `QTimer` with interval 0 calls `_tick()` -> `wait()` (blocks in `xrWaitFrame`) -> layers ->
  `render()` -> `xrEndFrame`, all on Qt's main thread (`src/Mod/Fission180/fission180/vr_view.py:537-585,
  749-753`); 20 ms polls while no frame is wanted (`:69, 578-579`). *(Verification: `vr_view.py` was edited
  after this report (file time 05:55 vs report 05:35); the same code is now at `:541-589, 753-757` and
  `IDLE_MS = 20` at `:73, 582-583`.)*
- `XR_SESSION_STATE_STOPPING` ends VR for good: `xrEndSession`, `over = true`, "the headset ended the VR
  view" (`src/Mod/Fission180XR/xr_view.cpp:745-750`). *(Verification: `xr_view.cpp` was rewritten after this
  report (06:00); on the PC this is still true, now at `xr_view.cpp:1019-1031` (`#else` branch); the Android
  branch already treats STOPPING as "paused" (`:1022-1027`).)*

### 3.4 What must change on the Quest, and why

1. **STOPPING is "asleep", not "over".** OpenXR: "If the XR session is temporarily paused in the
   background, the runtime will keep the session state at IDLE and later transition the session state back
   to READY when the XR session is resumed" (`spec:session.adoc:90-95`); "If the system supports a user
   engagement sensor and the session is running, the runtime may: transition to the STOPPING state when
   the user stops engaging with the device" (`spec:session.adoc:614-616`). Meta's framework ends the
   session on STOPPING and begins it again on the next READY, asserting that the activity is paused at
   STOPPING and resumed at READY (`meta:SampleXrFramework/Src/XrApp.cpp:127-133, 207-215`). On a VR-only app,
   ending VR leaves nothing; only EXITING / LOSS_PENDING should close the app.
2. **A timer-driven loop dies at the wrong moment.** Meta's own framework shows the activity is already
   paused when STOPPING arrives (`XrApp.cpp:209`, `assert(Resumed == false)`). From `onPause` on, Qt runs no
   timers (3.1), so Fission's `QTimer` would never poll the STOPPING event and never call `xrEndSession`
   until the app is resumed. Qt Quick 3D Xr's posted-event loop keeps running through `onPause`, but both
   designs freeze at `onStop` (3.1). (Inferred from the sources above; not yet seen on a headset.)
   *(Verification: true only with Qt's default `android.app.background_running = false`; with `true` the
   timers keep running and nothing blocks, 3.1. Points 1 and 3 do not depend on this.)*
3. **Freezes during recompute.** While FreeCAD recomputes on the main thread nothing calls `xrWaitFrame`;
   the study (`docs/fission180/quest-native-study.md` 4.5) already says the world must not freeze.

OpenXR explicitly allows the split that fixes all three:
- "`xrWaitFrame` must: be callable from any thread, including a different thread than
  `xrBeginFrame`/`xrEndFrame` are being called from" (`spec:rendering.adoc:818-819`);
- "While `xrBeginFrame` and `xrEndFrame` do not need to be called on the same thread, the application must:
  handle synchronization" (`spec:rendering.adoc:934-936`);
- a pipelined app "may call `xrWaitFrame` on a separate thread" (`spec:rendering.adoc:1009-1013`).

**Recommendation (for W4):** an **XR thread** inside `Fission180XR` (plain C++ thread, not a Qt event
loop, so Qt's pause/stop never blocks it):
- owns `xrPollEvent` and the session lifecycle (READY -> `xrBeginSession`; STOPPING -> `xrEndSession`
  and wait; EXITING -> ask the activity to finish);
- calls `xrWaitFrame`, then posts a "frame N is due" event to Qt's main thread
  (`QCoreApplication::postEvent` is thread-safe; posted events also survive `onPause`);
- the main thread keeps today's Python flow (`vr_view._tick`): `xrBeginFrame` -> layers -> Coin draws the
  eyes -> `xrEndFrame`, under a mutex shared with the XR thread;
- if the main thread has not begun frame N by a deadline (it is inside a recompute), the XR thread ends
  that frame itself with a **busy frame**: the passthrough layer plus a quad layer showing a "working"
  card (a texture uploaded once, drawn with real GLES in the XR thread's own EGL context, never gl4es).
  The design disappears for that moment instead of freezing in front of the eyes (better looks, e.g.
  keeping the last eye pictures, cost an extra copy of both eyes every frame; decide after measuring).
  *(Verification, two cautions: (a) for desktop OpenGL (the PC / Monado test path) OpenXR says the
  session's context "must: not be bound in another thread by the application when calling" `xrBeginFrame`,
  `xrEndFrame`, `xrAcquireSwapchainImage`, ... (`KhronosGroup/OpenXR-Docs@main:.../extensions/khr/khr_opengl_enable.adoc:62-80`),
  and VR's context may still be current on the busy main thread; for OpenGL ES the rule is left open "This
  is an oversight" (`spec:extensions/khr/khr_opengl_es_enable.adoc:55-62`). So the XR thread must only end a
  frame while the main thread has released VR's context, or the busy-frame path stays Quest-only and
  untested on the PC. (b) The "working" card's swapchain images are textures of the session's context; the
  XR thread's own context must share with it, or the card must be a static image (written once by the main
  thread) that the XR thread only submits.)*

### 3.5 Priorities and performance levels

| Thread | Type to declare (`xrSetAndroidApplicationThreadKHR`) | Why |
|-|-|-|
| XR thread (`xrWaitFrame`, events) | `XR_ANDROID_THREAD_TYPE_APPLICATION_MAIN_KHR` | "time critical CPU tasks" (`spec:extensions/khr/khr_android_thread_settings.adoc:49-50`) |
| Qt main thread (does the Coin/GL drawing) | `XR_ANDROID_THREAD_TYPE_RENDERER_MAIN_KHR` | "time critical graphics device tasks" (`:53-55`) |
| OpenCASCADE / recompute workers, Python network threads | `XR_ANDROID_THREAD_TYPE_APPLICATION_WORKER_KHR` | "background CPU tasks" (`:51-52`) |

The thread id is the kernel `gettid()` (`:79-80`); the call is per session, so it is repeated after each
`xrBeginSession` (Meta does it there: `meta:SampleXrFramework/Src/XrApp.cpp:195-204`; *verification: the
spec takes a session handle but does not say a re-call after `xrBeginSession` is required; repeating it is
Meta's practice, unverified as a requirement*). `QThread` priorities
cannot do this on Android (3.1). Meta's framework sets CPU level 2 (`SUSTAINED_HIGH`) and GPU level 3
(`BOOST`) through `xrPerfSettingsSetPerformanceLevelEXT` right after `xrBeginSession`
(`meta:SampleXrFramework/Src/XrApp.h:295-296`, `XrApp.cpp:143-193`). For Fission: low levels while idle,
high while drawing or recomputing (a measurement for W7 on the headset).

---

## 4. Qt Widgets with no window on screen

### 4.1 No `offscreen` plugin on Android

- Qt's build adds only the `android` platform plugin on Android: `if(QT_FEATURE_freetype AND NOT ANDROID AND
  NOT WASM) add_subdirectory(offscreen)` (`qtbase:src/plugins/platforms/CMakeLists.txt:4-12`).
- Measured in the real kit: `ls .fission180-cache/android/qt/6.8.3/android_arm64_v8a/plugins/platforms`
  prints only `libplugins_platforms_qtforandroid_arm64-v8a.so`; the PySide6 wheel has the same single
  platform plugin (`PySide6/Qt/plugins/platforms/libplugins_platforms_qtforandroid_arm64-v8a.so`).
- Even if we built it, `offscreen` can make OpenGL contexts only through GLX on X11
  (`qtbase:src/plugins/platforms/offscreen/CMakeLists.txt:29-34`), and it would lose the Android glue
  (lifecycle, `JavaVM`/activity for OpenXR, input). **Not an option.**

### 4.2 What the `android` plugin does with windows

- Every `QWindow` becomes an OpenGL ES window (`QAndroidPlatformOpenGLWindow`) or Vulkan window
  (`qtbase:src/plugins/platforms/android/qandroidplatformintegration.cpp:393-404`); each also builds a Java
  `QtWindow` view (`qandroidplatformwindow.cpp:51-54`).
- Widget windows use `QRhiBackingStore` (`qandroidplatformintegration.cpp:342-348`), which **is a raster
  backing store** (`class QRhiBackingStore : public QRasterBackingStore`,
  `qtbase:src/gui/painting/qrhibackingstore_p.h:22`): widgets are painted by the CPU into an image; the GPU
  (an RHI / OpenGL ES context) is only created when that image is put on screen, in `flush()`
  (`qrhibackingstore.cpp:18-48`). **Corrected by verification: not for every window.** When a top-level is
  created, Qt checks whether it or any child asks for RHI composition and, if so, creates the RHI **up
  front** ("Trigger creation of support infrastructure up front", `qtbase:src/widgets/kernel/qwidget.cpp:1377-1383`,
  child search `:1108-1131`). Every `QOpenGLWidget` asks for it (`rhiConfig()` returns OpenGL,
  `qtbase:src/openglwidgets/qopenglwidget.cpp:551`), and FreeCAD's main window always holds one: "this
  forces QT to switch to OpenGL mode" (`src/Gui/MainWindow.cpp:344-351`, a hidden `QOpenGLWidget` at
  -100,-100). So the main window gets a Qt OpenGL ES context (real GLES, not gl4es) even with
  `WA_DontShowOnScreen`: memory, and it lets the 3D view's `QOpenGLWidget` initialise on Show (4.5).
  Wave 2 saw this in the sandbox (`fission180/quest_mode.py:205-214`, written after this report).
- `QOffscreenSurface` is an EGL pbuffer (`qandroidplatformintegration.cpp:368-379`).
- Window grabbing from the screen is not implemented on Android (`ScreenWindowGrabbing: return false`,
  `:336`): only widget rendering (`QWidget::grab`) works, which is what Fission uses.

### 4.3 `WA_DontShowOnScreen`: open, painted, never on screen

Read from `qtbase:src/widgets/kernel/qwidget.cpp` and `qwidgetrepaintmanager.cpp`:

| Step | What happens with `Qt::WA_DontShowOnScreen` | Line |
|-|-|-|
| `show()` | the platform window is still created (`q->create()`) | `qwidget.cpp:8316-8333` |
| show event | sent **before** the window is put on screen | `qwidget.cpp:8070-8074` |
| `show_sys()` | marks the widget mapped, invalidates its backing store, registers modality, and returns **without** making the platform window visible (no Android surface, no EGL surface) | `qwidget.cpp:8100-8118` |
| attribute set on an already visible widget | `hide_sys(); show_sys();` (so it can be set from the show event) | `qwidget.cpp:11514-11521` |
| repaints | allowed: a sync is discarded only if not mapped or not visible (`shouldDiscardSyncRequest`), so dirty widgets are painted into the raster backing store | `qwidgetrepaintmanager.cpp:638-666` |
| flush to screen | skipped ("`if (tlw->testAttribute(Qt::WA_DontShowOnScreen) ... return;`"), so no RHI / GL is ever created for widgets *(corrected by verification: flush never creates one, but a window with an OpenGL widget child already made its RHI when it was created, 4.2)* | `qwidgetrepaintmanager.cpp:1010-1017` |

Consequences for Fission:
- Windows stay "visible" to Fission's logic: `vr_windows.py` mirrors "every visible window other than the
  main window" (`isVisible()` at `vr_windows.py:279-281`; *now `:284`, file edited after this report*), and `vr_panels.py` watches `Paint`/`Resize`
  events to know a widget changed (`vr_panels.py:403-405`). Both keep working. Plain hidden widgets would
  not: they get no paint events and fail the `isVisible()` tests.
- `QWidget.grab` (`vr_panels.py:598`) renders with the raster engine into a `QPixmap`
  (`qwidget.cpp:5240-5269`); it even lays out never-shown widgets (`prepareToRender`, `:5351-5378`).
- Cost: each shown top-level keeps a full-size raster backing store (width x height x 4 bytes, e.g.
  1920 x 1080 = 8.3 MB; a guess for our window sizes), and `grab()` paints the region a second time. A
  later saving (guess, not checked): read the panel picture from the backing store image instead of
  re-painting.
- How to set it on every window (wave 2, to be tested): an application-wide event filter that sets
  `WA_DontShowOnScreen` on `QEvent::Show` of any `isWindow()` widget (allowed by the table above), plus
  setting it on FreeCAD's main window before its first `show()`.
- *(Added by verification)* Qt's quit path skips such windows: `QApplicationPrivate::tryCloseAllWidgetWindows`
  and `QApplication::event(Quit)` ignore every `WA_DontShowOnScreen` top-level
  (`qtbase:src/widgets/kernel/qapplication.cpp:1599-1600, 1681-1682`), so FreeCAD's main window is never
  closed by a quit (no "save changes?" question) unless Fission closes it itself (wave 2 does:
  `fission180/quest_mode.py:184-202`).

### 4.4 Fonts

- Qt's Android font database reads **every** `*.ttf`, `*.otf`, `*.ttc` in `/system/fonts` at start-up
  and registers each with FreeType (`qtbase:src/plugins/platforms/android/qandroidplatformfontdatabase.cpp:15,
  33-42`); default family "Roboto" (`:20`). How many files the Quest has: not checked (start-up cost to
  measure on the headset).
- Fission registers its own 5 fonts with `QFontDatabase.addApplicationFont(os.path.join(FONTS, name))`
  (380 KB in `fission180/fonts`; *verification: 380 KB is `du` disk use, the five `.ttf` are 352,652 bytes*);
  these need real files on disk (section 7). Two places ask for
  "DejaVu Sans Mono" / "Monospace", which Android does not have by those names (falls back; guess).

### 4.5 The 3D view widget must never draw on the Quest

FreeCAD's 3D view is a `QGraphicsView` with a `QOpenGLWidget` viewport (`src/Gui/Quarter/QuarterWidget.h:63`,
`QuarterWidget.cpp:150-171`). `QOpenGLWidget` draws even when nothing can show it: "If rhi or contextFromRhi
is null, showing content on-screen will not work. However, offscreen rendering and grabFramebuffer() will
stay fully functional" (`qtbase:src/openglwidgets/qopenglwidget.cpp:851-852`). Each resize creates its
context and frame buffer and paints (`:1494-1512`), each paint event renders (`:1527-1537`). With the main
window "shown" (4.3) the 3D view would render every change of the design invisibly: wasted GPU and memory,
**and** the gl4es clash of section 5. Two cheap guards, both in Qt's code above:
- `paintEvent` renders only `if (updatesEnabled())` (`:1534-1535`): `setUpdatesEnabled(false)` on the
  viewport;
- a resize to an empty size sets `fakeHidden` and returns before creating anything (`:1497-1500`): keep
  the viewport at 0 x 0, so it never creates its context and frame buffer.

*Corrected by verification: the first guard alone does not stop the context.* `paintEvent` calls
`d->initialize()` (context creation, FreeCAD's `initializeGL`) **before** the `updatesEnabled()` test
(`qopenglwidget.cpp:1532-1535`), and three more paths initialise and draw whatever the updates flag says:
a non-empty resize (`:1498-1513`), the Show event when the window has an RHI, which FreeCAD's main window has
(4.2; `:1715-1731`), and any `grabFramebuffer`, including a `QWidget::grab` of an ancestor (5.3;
`:1051-1068`). So the 3D view needs updates off **and** its Show (and resize) events kept from it, or a
0 x 0 size that never grows; wave 2 found the same (`fission180/quest_mode.py:205-214`).

Fission code that looks for `QOpenGLWidget` by class name (13 files, e.g. `selection_ui.py`,
`navigate_ui.py`) only installs desktop mouse / keyboard filters; on the Quest these are idle.
*(Verification: now 18 files, `grep -rln QOpenGLWidget --include=*.py`; not all are filters:
`simulation_results_view.py:577` uses it as the overlays' parent, `report_ui.py:90-95` makes its context
current to read GL strings (only `if widget.isValid()`), `neon_effects.py:1560` waits for its frames in tests.)*

### 4.6 Pixel density (risk)

`QWidget::grab` makes a pixmap of `size x devicePixelRatio` (`qwidget.cpp:5260-5262`). On Android the ratio
comes from the display density. What density a Quest immersive activity reports is not known: a ratio of
2 would make every panel texture 4 x larger in GPU memory. To check on the headset; Qt's
`QT_SCALE_FACTOR` / `QT_FONT_DPI` environment variables can pin it.

---

## 5. OpenGL: Qt's EGL / OpenGL ES and Coin's gl4es in one process

### 5.1 Qt on Android is EGL + OpenGL ES

- The kit is built for OpenGL ES: `QT_FEATURE_opengles2 1`, `QT_FEATURE_opengles3 -1` (ES 3 headers not
  used at compile time; ES 3 contexts can still be requested), `QT_FEATURE_egl 1`, `QT_FEATURE_vulkan 1`
  (`.fission180-cache/android/qt/6.8.3/android_arm64_v8a/include/QtGui/qtgui-config.h:9-27`, measured), so
  `QOpenGLContext::openGLModuleType()` is `LibGLES` (`qtbase:src/gui/kernel/qopenglcontext.cpp:911-921`).
  Qt's own docs: set the ES version with `QSurfaceFormat::setVersion()` (`qtdoc android-platform-notes.qdoc:32-34`).
- **FreeCAD's start-up format asks for desktop OpenGL**: `setRenderableType(QSurfaceFormat::OpenGL)`,
  `CompatibilityProfile`, `DeprecatedFunctions` (`src/Gui/Application.cpp:2524-2546`; again in the 3D view,
  `src/Gui/Quarter/QuarterWidget.cpp:166-170`). Qt's EGL code turns that into `EGL_RENDERABLE_TYPE =
  EGL_OPENGL_BIT` (`qtbase:src/gui/opengl/platform/egl/qeglconvenience.cpp:228-230`) and `eglBindAPI(EGL_OPENGL_API)`
  (`qeglplatformcontext.cpp:142-156`). The fallback loop that relaxes the request never removes the
  renderable type (`q_reduceConfigAttributes`, `qeglconvenience.cpp:89-188`: it touches swap behaviour,
  surface type, buffer size, samples, depth, alpha, stencil only). If the Quest's EGL has no desktop-GL
  configs (Android's EGL is OpenGL ES only: well known, **not checked on the headset**), Qt finds no config
  ("Cannot find EGLConfig, returning null config", `qeglconvenience.cpp:288-290`) and every context fails,
  including the global share context Qt makes at start-up from that same default format without checking
  the result (`qtbase:src/gui/kernel/qguiapplication.cpp:1733-1741`).
- **Fix (wave 2, FreeCAD patch with `FISSION180:`):** on Android the default format is
  `OpenGLES`, version 3.2 (3.0 minimum for OpenXR's GLES binding), 8-bit RGBA, 24/8 depth/stencil. gl4es
  then supplies the desktop GL 2.1 that Coin and FreeCAD call, on top of that ES context.

### 5.2 Why Qt and gl4es must never share a context

gl4es keeps a shadow copy of the GL state and **skips calls it believes are redundant**:
- blend function: "`if(sfactor==glstate->blendsfactorrgb && ...) return; // already set`"
  (`gl4es:src/gl/blend.c:165-171`);
- shader program: `glUseProgram` is sent only `if(glstate->gleshard->program != program)`
  (`gl4es:src/gl/fpe.c:1163-1169`);
- textures: `if (glstate->texture.bound[...] == tex)` (`gl4es:src/gl/texture_params.c:191`), and gl4es binds
  its own name for a texture (`tex->glname`, `:208`).
- frame buffers: binding a name gl4es did not create fails with `GL_INVALID_VALUE` and **binds nothing**
  (`find_framebuffer` -> `errorShim(GL_INVALID_VALUE); return;`, `gl4es:src/gl/framebuffers.c:220-231`);
  binding 0 binds gl4es' own "main" frame buffer (`:252-253`). *(Verification: the line is `:256-257`
  (`framebuffer = glstate->fbo.mainfbo_fbo`), and `mainfbo_fbo` is 0, the real default frame buffer, unless
  gl4es' own GLX layer made a main FBO (`createMainFBO`, `framebuffers.c:1209`, called from `glx/glx.c:1490,
  1585`), which a `NOEGL` build driven by our contexts does not use.)*
- the state is **one global pointer for the whole process**, not per thread
  (`glstate_t *glstate = NULL;`, `gl4es:src/gl/glstate.c:13`); per-context states exist but must be
  switched by hand: `NewGLState(shared, es2only)` / `ActivateGLState(state)` (`glstate.c:65, 627-645`),
  and `ActivateGLState` re-reads only the viewport and scissor (`:631-642`).

Qt, meanwhile, issues real OpenGL ES calls in the same context:
- `QOpenGLWidget::render` sets the viewport, `glUseProgram(0)`, `glBindBuffer(GL_ARRAY_BUFFER, 0)`,
  `glEnable(GL_BLEND)` and redirects frame buffer 0 to its own FBO before calling FreeCAD's `paintGL`
  (`qtbase:src/openglwidgets/qopenglwidget.cpp:964-975`).

So after Qt's calls gl4es believes the old program, blend state, buffers and frame buffer are still in
place and skips the calls Coin needs: wrong pictures, not crashes, which makes them hard to find.

### 5.3 Where Qt and Coin meet in today's code

| Place | What it does | On the Quest |
|-|-|-|
| 3D view `QOpenGLWidget` (FreeCAD) | Qt binds its FBO and state, then Coin draws (5.2) | must never draw (4.5) |
| `SoQtOffscreenRenderer::renderFromBase` (FreeCAD `saveImage`: thumbnails on save, Fission's capture, AI image export, animation video, simulation frames) | new `QOpenGLContext` + `QOffscreenSurface` per call, `QOpenGLFramebufferObject` (Qt) `->bind()`, then Coin draws, then Qt `toImage()` (`src/Gui/SoFCOffscreenRenderer.cpp:605, 622-675`) | clashes three ways: a Qt-made FBO gl4es cannot bind, Qt-made state, and a second context sharing gl4es' single global state. Needs an Android path: draw in VR's context into an FBO made **through gl4es**, read back through gl4es |
| `neon_shader._render` (Neon self-test) | its own `QOpenGLContext`, a Qt `QOpenGLFramebufferObject`, then `SoGLRenderAction` (`src/Mod/Fission180/fission180/neon_shader.py:132-166`) | same clash; route through the same Android path |
| `report_ui` GL info | Qt's `functions().glGetString` only (`report_ui.py:99-108`) | harmless (reports the real ES driver, not gl4es) |
| VR's own context (`vr_view._Context`, `vr_view.py:132-168`; *now `:136-170`*) | a Qt context in the share group on an offscreen surface; only Coin draws in it (*verified: no `QOpenGL*` call in `vr_*.py` besides creating it, `vr_view.py:146-147`*) | the right model: keep it, and make it the **only** context that runs gl4es |
| *(added by verification)* `QWidget.grab` of a window that contains a `QOpenGLWidget` (VR panels, `vr_panels.py:598`) | rendering a widget tree into a pixmap has no repaint manager, so for a render-to-texture child Qt calls `grabFramebuffer()` (`qtbase:src/widgets/kernel/qwidget.cpp:5594-5603`), which initialises the child's own context and renders it (`qopenglwidget.cpp:1051-1068`) | a second context running Coin through gl4es: no window holding a 3D view may be grabbed for VR, or its GL widget must be skipped |
| *(added by verification)* FreeCAD main window's RHI | Qt's own OpenGL ES context for compositing, made at window creation because of the hidden `QOpenGLWidget` (4.2) | real GLES only (no gl4es), but memory and a share-group member; consider not creating that hidden widget on Android (`src/Gui/MainWindow.cpp:344-351`) |

### 5.4 Rules (for W1/W4 and the FreeCAD patches)

1. **One gl4es context.** Coin and FreeCAD's legacy GL run only in VR's context, on Qt's main thread. Every
   other place that renders with Coin (5.3) uses that context on the Quest.
2. **Qt never draws in that context.** No `QOpenGLFramebufferObject`, `QOpenGLWidget`, `QOpenGLFunctions` or
   `QPainter`-on-GL there. Qt only creates it, makes it current and gives OpenXR its EGL handles
   (`QNativeInterface::QEGLContext`, as Qt Quick 3D Xr does, or `eglGetCurrentContext/Display` +
   `EGL_CONFIG_ID` in C++, mirroring the GLX code at `src/Mod/Fission180XR/xr_view.cpp:365-382`; *now
   `:477-500`; wave 2 meanwhile makes VR's ES context in C++, `xr_view.cpp:447-455`*).
3. **FBOs that Coin draws into are made through gl4es**; the swapchain image is attached with the **real**
   `glFramebufferTexture2D` on that gl4es-made FBO (plan section 2, gl4es findings).
4. **Real-GLES code reaches the driver through `eglGetProcAddress` pointers**, never by plain symbol
   names: with gl4es linked statically into the same library (`-Bsymbolic`, plan section 2), a plain
   `glBindTexture` would resolve to gl4es' version.
5. If a second gl4es context is ever unavoidable: give it its own gl4es state with `NewGLState` and call
   `ActivateGLState` every time it becomes current (a hook keyed on `eglGetCurrentContext()` at the start of
   each Coin render), and never use gl4es from two threads (its state is a single global).
6. The XR thread (3.4) draws its "working" card with real GLES in its **own** EGL context; it never calls
   gl4es or Coin.

---

## 6. Text input

| Way | What it takes | Evidence | Verdict |
|-|-|-|-|
| Android's soft keyboard (`InputMethodManager`) through Qt | Qt shows it when a text widget gets focus (`autoSipEnabled`, default `true`, `qtbase:src/widgets/kernel/qapplication.cpp:125, 849-866`). Qt itself refuses for windows without a platform window: "`return; // not a real window, probably VR/XR`" (`qtbase:src/plugins/platforms/android/qandroidinputcontext.cpp:924-925`). Our `WA_DontShowOnScreen` windows **do** have platform windows (4.3), so Qt would try | sources cited | switch off: `QApplication.setAutoSipEnabled(False)` |
| `XR_META_virtual_keyboard` (Meta's VR keyboard) | runtime gives a glTF keyboard model via `XR_FB_render_model` that **the app renders and animates**, updating its textures; app sends ray / poke input with `xrSendVirtualKeyboardInputMETA`; text arrives as `XrEventDataVirtualKeyboardCommitTextMETA`, backspace / enter events (`spec:extensions/meta/meta_virtual_keyboard.adoc:25-36, 55-101`; registry `xr.xml:18214`). Manifest: `com.oculus.feature.VIRTUAL_KEYBOARD` (`required="false"`), `com.oculus.feature.RENDER_MODEL`, `com.oculus.permission.RENDER_MODEL` (`meta:XrSamples/XrVirtualKeyboard/Projects/Android/AndroidManifest.xml:31-41`). Meta's sample README: "Enable Quest system property to use experimental features ... `adb shell setprop debug.oculus.experimentalEnabled 1`" (repo `README.md`, Build section; whether the keyboard still needs it: not checked) | sources cited | phase 2: Coin has no glTF reader, so a glTF -> Coin converter (Python) is needed |
| Meta's older "overlay keyboard" (`oculus.software.overlay_keyboard`) | search summary of Meta's pages: belongs to the Mobile SDK, unsupported since 31 Aug 2022 | **unverified** (pages not readable here) | no |
| Fission's own VR keyboard panel | a Qt widget panel like the number pad (`vr_keypad`), sending key events to the focused widget | Fission's panels already click through pictures of widgets | **phase 1** |
| Bluetooth keyboard | Android delivers key events to the focused activity -> Qt. A `WA_DontShowOnScreen` window is never activated by the platform, so Qt may have no focus window to deliver to | **not checked** | test on the headset; may need `activateWindow()` on the dialog VR shows |

---

## 7. Python + PySide6 on Android

### 7.1 What `pyside6-android-deploy` does (and why we only borrow from it)

- It writes a buildozer spec with `requirements = python3,shiboken6,PySide6`, `p4a.bootstrap = qt`
  (`pyside-setup 6.8.3 deploy_android/buildozer.py:27, 39-47`); the app's entry must be `main.py`
  (`android-deploy.rst`, "How to use it?").
- python-for-android's `qt` bootstrap: `PythonActivity extends QtActivity`
  (`kivy/python-for-android@develop:pythonforandroid/bootstraps/qt/build/src/main/java/org/kivy/android/PythonActivity.java:18-20`).
  On start it unpacks `assets/private.tar` (the app) into `files/app` when its version stamp changed
  (`PythonActivity.java:60-68`; `bootstraps/common/build/src/main/java/org/kivy/android/PythonUtil.java:141-200`),
  unpacks the standard library + site-packages from `lib/<abi>/libpybundle.so` (a tar file named `.so` so
  Android installs it; `build.py:383-390`), and sets `PYTHONHOME`, `PYTHONPATH`, `PYTHONOPTIMIZE=2`
  (`PythonActivity.java:79-87`). `.py` files are compiled with `-OO` (docstrings stripped) at build time
  (`build.py:268-288`).
- The PySide6 recipe copies the wheel's Qt libraries and each `Qt<Module>.abi3.so` into the APK's
  `lib/<abi>` folder so Android loads them (`pyside-setup 6.8.3 deploy_android/recipes_PySide6___init__.tmpl.py:23-50`).
- Our `main()` is FreeCAD's C++ (Python is embedded), not `main.py`, and the `dependencies` report chose
  Chaquopy's prebuilt Python 3.11.14. So: borrow the mechanisms, not the tool.

### 7.2 The PySide6 Android wheel (measured)

```
PySide6-6.8.3-6.8.3-cp311-cp311-android_aarch64.whl: 3262 files, 205,867,276 bytes unpacked, 70,572,250 compressed
  53 modules (PySide6/<Module>.abi3.so), incl. QtCore, QtGui, QtWidgets, QtOpenGL, QtOpenGLWidgets, QtSvg, QtMultimedia
  145 Qt libraries in PySide6/Qt/lib, 115,766,504 bytes; 1 platform plugin (android); 10 Qt .jar files
shiboken6-...android_aarch64.whl: 11 files, 470,852 bytes
```
The wheel's Qt libraries are **byte-identical** to the Qt 6.8.3 Android kit (sha256 equal for Core,
Gui, Widgets, OpenGL, OpenGLWidgets, Svg, Network, Xml, Concurrent, PrintSupport, SvgWidgets, UiTools;
these 12 total 24.9 MB). So FreeCAD, built against the kit, and PySide6 can load **one** copy from
`lib/arm64-v8a` (file names `libQt6<Module>_arm64-v8a.so`). Fission imports QtCore (3,295 mentions),
QtWidgets (3,064), QtGui (983), QtSvg (5), QtMultimedia (5), QtOpenGL (4), QtOpenGLWidgets (4)
(`grep -rhoE` over `fission180/*.py`); the other ~40 PySide modules and their Qt libraries stay out.

### 7.3 How Python code and native modules are loaded

| Kind | Proposed place | Why / evidence |
|-|-|-|
| All native libraries (Qt, FreeCAD, OCCT, Coin + gl4es, `libpython3.11.so`, PySide6 `*.abi3.so`, pivy `_coin`, numpy) | APK `lib/arm64-v8a/`, installed by Android | the place p4a uses for PySide6 (7.1); Android itself loads from there. Whether module files without the `lib` prefix are installed with `extractNativeLibs` on and off: **not checked** (open question) |
| Python standard library | a zip on `sys.path` | Chaquopy's `stdlib-pyc.zip` is 4,819,241 bytes (`dependencies` report, Chaquopy row) |
| Fission's Python (709 files) | a versioned zip in the app's private storage, on `sys.path` first | measured below |
| Fission's data (859 SVG, 380 PNG, 5 WAV, 5 TTF, JSON) | extracted to the app's private storage on version change | Fission and Qt open them by file path (`os.path.join(__file__, ...)`), so they must be real files; Qt alone could read `assets:/` (`androidjnimain.cpp:383`), Python's `open()` cannot |
| FreeCAD's `Mod/*` Python and resources | as Fission's | same reason |

Chaquopy, for comparison: "At runtime, Python modules are usually loaded directly from the APK, and don't
exist as separate files"; packages that need files are extracted on first import; "Your app will start up
faster if its Python code is compiled to .pyc format" (`chaquo/chaquopy product/runtime/docs/sphinx/android.rst`,
copy lines 397-410, 446-449, 463-467).

**Measured sizes** (sandbox, Python 3.11.14 from the FreeCAD AppImage, `compileall -OO -b`, `zip -9`):

| What | Bytes |
|-|-|
| Fission `.py` source, 709 files | 17,730,549 |
| zip of the source | **5,071,311** |
| `.pyc` compiled with `-OO`, 709 files | 25,642,655 (larger than the source) |
| zip of the `.pyc` | **10,871,159** |
| zip of Fission's non-Python files | **6,755,929** |

`-OO` / `PYTHONOPTIMIZE=2` is safe for Fission today: 0 `assert` statements, and the only two `__doc__`
uses write it (`legacy.py:130`, `extrude_finish.py:80`), none read it for behaviour.

### 7.4 Quick updates (sideloaded app)

- Python-only fixes: a new versioned zip in the app's own storage, put first on `sys.path`, with the APK's
  copy as fallback if the new one fails to import. Size per update: about 5 MB (source; compiled on the
  headset once, cached in writable storage) or 11 MB (pre-compiled). A Claude session on Luca's PC can push
  it with `adb` (to the app's external files folder, or with `adb shell run-as <package>` for debuggable
  builds; standard Android, **not re-read for this report**).
- Native fixes (C++ / Qt / FreeCAD) need a new APK (assumption: loading native code from writable storage is
  avoided; Android's rules on it not re-read here).

---

## 8. Size limits

| Delivery | Limit | Evidence |
|-|-|-|
| Sideload (`adb install`, Luca) | no store rule | - |
| Meta Horizon Store | search summaries of Meta's pages: APK up to 1 GB; one OBB expansion file up to 4 GB; more "asset files" possible | **unverified**: `developers.meta.com/horizon/resources/publish-apk/`, `.../documentation/native/ps-assets/` could not be opened here |
| Our APK, estimate | Qt part measured: the 12 Qt libraries Fission needs 24.9 MB + PySide6 modules; FreeCAD + Fission tier 1 was 532 MB of files on the Linux build (`freecad-modules.md` lines 8-12), compressed in the APK by an unknown factor | estimate; the first real number comes from W3's build |

---

## 9. Horizon OS rules for immersive apps

| Topic | Rule / behaviour | Evidence |
|-|-|-|
| Visible vs focused | VISIBLE: frames shown, no input ("modal pop-up on top"); keep rendering at full rate; FOCUSED: input. Fission should stop acting on input and hide controllers / laser while not focused (inactive actions) | `spec:session.adoc:574-591` (VISIBLE), `:593-605` (FOCUSED) |
| Not visible | SYNCHRONIZED: keep the loop, "avoid heavy GPU work", may skip rendering until `shouldRender` | `spec:session.adoc:559-572` |
| Sleep / headset off | runtime may go to STOPPING when the user stops engaging; resume goes IDLE -> READY | `spec:session.adoc:614-616, 90-95`; Meta's framework (3.4) |
| Exit | EXITING: end the app (finish the activity) | `spec:session.adoc:618` onwards |
| Passthrough | `com.oculus.feature.PASSTHROUGH` | 2, manifest table |
| Boundary (guardian) | `XR_META_boundary_visibility`: the app may ask to hide the boundary; the runtime may refuse, e.g. when the app fully hides the real world (so: only with passthrough); permission `com.oculus.permission.BOUNDARY_VISIBILITY` | `spec:extensions/meta/meta_boundary_visibility.adoc:19-60`; `meta:XrSamples/XrSceneModel/Projects/Android/AndroidManifest.xml:24` |
| Hands | `com.oculus.permission.HAND_TRACKING`, `oculus.software.handtracking` (`required="false"`) | `qt3dxr-quest-quick-start.qdoc:56-57`; `meta:XrSamples/XrVirtualKeyboard/... :20-25` |
| Network (AI, NAS) | `android.permission.INTERNET` | Qt Xr example manifest `:8` |
| Runtime discovery | `org.khronos.openxr.permission.OPENXR_SYSTEM` + `<queries>` | section 2 |
| Experimental Meta features | `debug.oculus.experimentalEnabled 1`, reset at every reboot | `meta-quest/Meta-OpenXR-SDK` `README.md` Build section |
| Minimum OS | PySide6's libraries target API 34 (plan section 2, measured by W2), so the Quest needs a Horizon OS on Android 14 | plan section 2 |

---

## 10. Recommended architecture

```
 APK  (arm64-v8a, minSdk 34)
 ├─ lib/arm64-v8a/   libFission180.so (FreeCAD main + Coin + gl4es static, -Bsymbolic)
 │                   libQt6{Core,Gui,Widgets,OpenGL,OpenGLWidgets,Svg,...}_arm64-v8a.so  (ONE Qt, shared)
 │                   libplugins_platforms_qtforandroid_arm64-v8a.so, libpython3.11.so,
 │                   PySide6 Qt{Core,Gui,Widgets,...}.abi3.so, libshiboken6, pivy _coin, OCCT, Fission180XR
 │                   libopenxr_loader.so (Khronos AAR)
 ├─ assets/          stdlib zip, fission180-<ver>.zip, FreeCAD Mod zip, data zips (extracted on version change)
 └─ AndroidManifest  FissionActivity (QtActivity), VR + IMMERSIVE_HMD categories, headtracking,
                     PASSTHROUGH, ES 3.2, OPENXR_SYSTEM + <queries>, INTERNET, BOUNDARY_VISIBILITY ...

 Threads at run time
 ┌──────────────────────────┐   lifecycle    ┌───────────────────────────────────────────────┐
 │ Android UI thread (Java) │ ─────────────▶ │ Qt main thread  "qtMainLoopThread"            │
 │ FissionActivity          │  onPause: Qt   │  QApplication, FreeCAD Gui, Python + PySide6  │
 │  - env, update check     │  stops timers  │  all windows WA_DontShowOnScreen:             │
 │  - BT key events ──────────────────────▶  │   laid out + raster-painted, never on screen  │
 └──────────────────────────┘  onStop: Qt    │  3D view QOpenGLWidget: never draws (0x0)     │
                               blocks        │  VR GL context (EGL, OpenGL ES 3.2, pbuffer): │
                                             │   the ONLY context running Coin -> gl4es      │
                                             │  on "frame N due":                            │
                                             │   xrBeginFrame -> panels (QWidget.grab ->     │
                                             │   texture) -> Coin eyes into gl4es-made FBOs  │
                                             │   on swapchain images -> xrEndFrame           │
                                             │  thread type RENDERER_MAIN                    │
                                             └───────────────▲───────────────────────────────┘
                                         postEvent "frame N" │ │ mutex: who ends frame N
 ┌──────────────────────────────────────────────────────────┴─▼────────────────────────────────┐
 │ XR thread (C++, Fission180XR; not a Qt event loop, never suspended by Qt)                    │
 │  xrPollEvent: READY -> xrBeginSession (+ thread types, perf levels); STOPPING -> xrEndSession │
 │  and wait (asleep, NOT "VR over"); EXITING -> finish activity                                │
 │  xrWaitFrame -> post "frame N due"; deadline missed (recompute) -> busy frame:              │
 │  passthrough + quad "working" card, own EGL context, real GLES, no gl4es / Coin              │
 │  thread type APPLICATION_MAIN                                                                │
 └──────────────────────────────────────────────────────────────────────────────────────────────┘
 Workers: OpenCASCADE threads, Python network threads (AI, NAS) -> APPLICATION_WORKER
```

The Python VR layer (`vr_*.py`) keeps the same `wait()` / `render()` dictionary interface; only what
happens inside `Fission180XR` changes (study, section 3).

## 11. Wave-2 changes this report asks for

| # | Change | Where | Workstream |
|-|-|-|-|
| 1 | Default surface format OpenGL ES 3.2 on Android | `src/Gui/Application.cpp:2524-2546`, `src/Gui/Quarter/QuarterWidget.cpp:166-170` (`FISSION180:` + core-patches entry) | W3 |
| 2 | STOPPING = asleep: end session, keep it, begin again on READY; only EXITING / LOSS_PENDING end the app | `src/Mod/Fission180XR/xr_view.cpp:745-756`; `vr_view.py` `_tick` / `stop()` | W4 |
| 3 | XR thread + busy frame + thread types + perf levels | `src/Mod/Fission180XR/` | W4 |
| 4 | EGL / GLES binding from VR's context; loader init with Qt's `JavaVM` / activity | `xr_platform.h`, `xr_view.cpp:355-385` | W4 |
| 5 | Every top-level window `WA_DontShowOnScreen`; `setAutoSipEnabled(False)` | Fission's Quest start-up | W5 |
| 6 | 3D view never draws on the Quest (0 x 0 viewport or updates disabled) | Fission's Quest start-up or a FreeCAD patch in `QuarterWidget` | W5 / W3 |
| 7 | Offscreen rendering (`saveImage`, Neon self-test) through VR's context with gl4es-made FBOs | `src/Gui/SoFCOffscreenRenderer.cpp:610-675`, `neon_shader.py:132-166` | W3 / W5 |
| 8 | Fission's own VR keyboard panel; later `XR_META_virtual_keyboard` with a glTF -> Coin converter | `vr_*` | W5 / W6 |
| 9 | Python / data packaging with version stamps, update zip first on `sys.path` | app shell | W4 / W6 |

## 12. Open risks

1. **Intent category**: Qt's examples use `com.oculus.intent.category.VR`, Meta's current samples the Khronos
   `IMMERSIVE_HMD`; which one current Horizon OS needs was not readable (Meta's manifest page blocked).
2. **EGL without desktop GL** (5.1) is inferred from Qt's code and Android's ES-only EGL, not seen on the
   headset.
3. **Lifecycle timing** (3.4): that `onPause` precedes STOPPING is inferred from Meta's asserts; the exact
   order on Horizon OS (headset off, Meta button, guardian) must be logged on the device.
4. **Busy frame**: dropping the projection layer during recompute shows passthrough + card only; whether that
   is acceptable, and what the compositor does on its own when no frame comes (reprojection, "not
   responding"), needs a headset test.
5. **Pixel density** of an immersive `QtActivity` (4.6): affects every panel texture's memory.
6. **Backing store memory**: one raster image per shown top-level window (4.3); to be measured.
7. **gl4es multi-context**: any FreeCAD / Fission path that makes its own `QOpenGLContext` and draws with
   Coin (5.3) silently corrupts gl4es' single state; needs a guard (a log line `[Fission 180]` when Coin
   renders in a context other than VR's).
8. **Native module install names** (7.3): whether Android installs `QtCore.abi3.so`-style names from
   `lib/arm64-v8a` with `extractNativeLibs` on / off.
9. **Bluetooth keyboard focus** (6): key delivery to windows that were never activated.
10. **Font start-up cost** (4.4): Qt scans all of `/system/fonts`.
11. **Store limits** (8) are search summaries only.
12. **Network here**: `doc.qt.io`, `developers.meta.com`, `registry.khronos.org`, `code.qt.io` refused; the
    rendered Meta pages (manifest, keyboard, performance, store) should be read by someone who can open them.
