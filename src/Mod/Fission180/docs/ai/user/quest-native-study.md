<!-- A copy of docs/fission180/quest-native-study.md for AI models, made by tools/fission180/make_ai_docs.py: edit the original, then run the script. -->

# Fission 180 running natively on the Quest: what it would take

Study, 2026-12-14 (branch `experimental-vr`, after 0.1.0-beta.4.3.2.vr.3.1). Luca asked: "if we're
able to run Fission in VR on my PC, there should be a way to run Fission on the Quest natively. What
would it take?" Nothing is built yet. Both VR specs list "a standalone Quest app" as a non-goal "for
now" (`docs/superpowers/specs/2026-12-10-vr-view-design.md`, `2026-12-11-vr-port-design.md`).

## 1. Why the PC version works

On the PC the headset is only a screen. The whole of Fission runs on the PC: FreeCAD's C++ core,
OpenCASCADE (the geometry engine), Coin3D (the 3D drawing engine), Qt and Python, and about 900,000
lines of Fission's own Python. VR adds a small C++ module (`src/Mod/Fission180XR`, ~2,200 lines) and
~13,000 lines of Python (`fission180/vr_*.py`, `pointer.py`). Virtual Desktop sends the pictures to
the Quest as video.

"Natively on the Quest" means all of that has to run on the Quest itself.

## 2. What the Quest is, as a computer

- Horizon OS is Android underneath. Apps are Android packages (APKs) built for 64-bit ARM.
- Quest 3: Snapdragon XR2 Gen 2 (a phone-class chip), 8 GB of memory shared with the system, a
  battery.
- Graphics: **only OpenGL ES and Vulkan**. Meta calls OpenGL ES legacy and recommends Vulkan.
  Desktop OpenGL, which Fission uses today, does not exist there.
- VR: OpenXR (the same standard Fission already speaks), through Meta's own runtime instead of
  Virtual Desktop's.

## 3. What carries over

- **The VR Python layer, almost all of it.** The C++ module is deliberately thin: `start`, `wait`
  (returns a dictionary of every input), `render`, `set_background`, `haptic`, `info`, `stop`. The
  palettes, panels, pointer, number pad, menus and settings sit on top of that dictionary. If an
  Android build of the module returns the same dictionary, they work unchanged.
- **Fission's Python**, apart from the platform pieces in section 4.6.
- **OpenCASCADE, Boost, Xerces, Eigen, zlib, freetype, yaml-cpp, fmt**: all build for Android
  (OpenCASCADE documents an Android build).
- **Qt and PySide6**: Qt ships for Android. Qt for Python publishes official Android ARM64 wheels
  for **Python 3.11**, the version Fission uses (cp311 wheels for 6.9.1, 6.10.0, 6.10.1, 6.10.3).
- FreeCAD already runs on 64-bit ARM (Linux on ARM, Apple Silicon), so the C++ itself is not tied
  to Intel chips.

## 4. What has to be new

### 4.1 Graphics (the biggest unknown)

Coin3D draws with old desktop OpenGL. FreeCAD asks for OpenGL 2.0 in the "compatibility profile"
with the old functions switched on (`Gui/Application.cpp`, `Gui/StartupProcess.cpp`). In this
repository FreeCAD's own C++ has 78 `glBegin` calls in 17 files and 132 other old-style calls
(`glPushAttrib`, `glMatrixMode`, display lists...), on top of Coin itself. Fission's Neon look uses
an old-style GLSL shader (`gl_FragColor`, `neon_shader.py`). Nobody has ported Coin or FreeCAD to
OpenGL ES (a Coin issue says parts would have to be rewritten), and no FreeCAD Android port exists.
FreeCAD is slowly moving its own overlay nodes off the old calls (June 2026), but Coin is not
being moved.

Ways round it, cheapest first:
- **gl4es**: a library that translates OpenGL 1.x/2.x into OpenGL ES, used for years to run old
  desktop-GL programs on Android. It covers the "OpenGL 2.0 with the old functions" FreeCAD wants.
  Risk: speed (every old call is translated), and OpenGL ES is "legacy" on the Quest (new Meta
  features only come for Vulkan).
- **Mesa's Zink**: desktop OpenGL 4.x on top of Vulkan. Works on Android phones in some projects.
  Nobody has reported it working with the Quest's own Vulkan driver and OpenXR together.
- **Rewrite Coin's drawing for Vulkan or OpenGL ES**: months, and it pulls away from FreeCAD.

### 4.2 The C++ VR module for Android

`xr_view.cpp` takes Windows (WGL) or Linux (GLX) OpenGL. The Android version needs an EGL / OpenGL
ES binding (or Vulkan), Android's way of starting OpenXR (`XR_KHR_android_create_instance`, an
Android activity), and Meta's runtime. What we gain: **real colour passthrough** (`XR_FB_passthrough`)
instead of the green-screen key, and no Virtual Desktop controller offset (`vr_settings_core.RUNTIME_FIT`).

### 4.3 Building everything for Android

The full builds today use conda / pixi (`pixi.toml`), which has no Android packages. We would need a
new recipe that cross-compiles about 20 C++ libraries and FreeCAD with Android's NDK, plus the
Python packages that contain C code. **pivy** (Coin for Python, used by 82 Fission files) and
**numpy** (18 files) are needed. scipy, pandas, matplotlib, opencv, vtk, smesh, calculix and
opencamlib can be left out at first (simulation, manufacture, FEM). It would be a new CI job, and
the first Android build would be long.

### 4.4 VR with no desktop behind it

Today anything VR does not show (a file dialog, a message box, a crash or recovery question, a name
to type) is on the PC's monitor and keyboard. On the Quest there is no monitor. Every window that can
appear must appear and work in VR. Typing text (names, expressions) is a non-goal on the PC, but on
the Quest it is needed: Meta has a keyboard for native apps, or a Bluetooth keyboard pairs with the
Quest.

### 4.5 Speed and freezes

Luca's "Indexing Turntable 5deg" Extrude took ~3.4 s of Fission's checks plus ~9 s of FreeCAD's own
recompute on his PC (vr.3.1 entry in MEMORY.md). A phone-class chip will be slower; by how much has
to be measured. While OpenCASCADE computes, VR stops drawing. On the PC that is a pause. In a headset
the world freezes in front of your eyes. A native app would have to run long recomputes off the frame
loop and keep drawing a "working" sign. FreeCAD recomputes on its main thread, so this is real
engineering, not a setting.

### 4.6 Quest-specific plumbing

- Designs on the NAS: Android apps have no built-in network-share access. The data panel's places
  would need an SMB client.
- AI keys: `secrets_store` uses the system keyring (Windows / Linux). Android needs the Android
  Keystore.
- Updates: an APK instead of the installer. Quick Python updates can still go into the app's own
  storage for a sideloaded app.
- Windows-only and child-process code (`titlebar_win`, installers, `subprocess` / `QProcess` in 9
  files: simulation, manufacture, video export, AI installers) has to be switched off or replaced.
- Delivery: Luca's Quest in developer mode, the APK sideloaded (adb or SideQuest). A Claude session
  on his PC can run adb itself.

## 5. Three ways

| | Way | Needs a PC? | Size | Main risk |
|-|-|-|-|-|
| **A** | **Full native**: all of Fission on the Quest (sections 4.1-4.6) | No | Biggest Fission project so far: roughly 2-4 months of sessions if the spikes pass | Graphics translation, speed on the Quest's chip |
| **B** | **Fission on the PC or the home server, drawn by a small Quest app**: Fission sends the design's triangles and lines (once per change, not video) and the panel pictures. The Quest app draws them with real passthrough and sends back the same input dictionary `wait()` returns today | Yes (the server in the closet is enough; no Virtual Desktop) | Roughly 3-6 weeks | Turning FreeCAD's scene into meshes, including the parts drawn at screen size (arrows, dimension labels), which already needed VR fixes |
| C | Keep Virtual Desktop (today) | Yes | - | - |

B keeps the heavy CAD work on a fast computer, gives sharp lines (no video compression) and real
passthrough, and reuses almost all of today's VR Python. A gives a Quest that works with no computer
anywhere.

## 6. Recommendation: two small spikes before choosing

Following "hardest risks first", two spikes answer the questions that decide A against B:

1. **Graphics spike**: an APK with no Qt and no Python that loads a Fission design's Coin scene
   (exported as an `.iv` file) and draws it in the Quest through gl4es and OpenXR. Measured: does it
   look right (edges, transparency, the Neon look), and does it hold 72/90 fps on the turntable?
2. **Engine spike**: FreeCAD's engine without its interface (App, Part, PartDesign, Sketcher,
   Python, OpenCASCADE) on the Quest. It opens the turntable, recomputes it and runs the Extrude
   checks, timed against the PC.

Both pass -> A is realistic. Graphics passes but the engine is too slow -> B. Graphics fails -> B
(the Quest app draws with Vulkan itself, so Coin never runs there).

## 7. What Luca would need to do

- Put the Quest in developer mode (a free Meta developer account, then a switch in the Meta Horizon
  phone app).
- Let a Claude session on his PC sideload the test APKs with adb (USB or Wi-Fi), and look in the
  headset.

## Sources

- Meta, graphics APIs on Quest: https://developers.meta.com/horizon/documentation/native/android/os-vulkan-opengl/
- Coin3D and OpenGL ES: https://github.com/coin3d/coin/issues/449
- FreeCAD forum, Coin needs desktop OpenGL: https://devtalk.freecad.org/t/force-windows-to-use-opengl-with-qt6/72463
- FreeCAD weekly, June 2026 (overlay nodes off legacy GL): https://blog.freecad.org/2026/06/10/wip-wednesday-10-june-2026/
- Qt for Python Android deployment: https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-android-deploy.html
- PySide6 Android wheel (6.10.3, cp311, aarch64): https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.10.3-6.10.3-cp311-cp311-android_aarch64.whl.mirrorlist
- Mesa Zink: https://docs.mesa3d.org/drivers/zink.html
