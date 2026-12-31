# Flat mode: the Fission APK on a phone or tablet

## In plain words

The same APK that is VR-only on a Meta Quest now opens **flat** on a phone or tablet: Fission's
normal window fills the screen (landscape) and is used by touch. VR is never started on such a
device (in that run). What the app cannot do on a phone is not offered: Simulation, Generative
Design, Render and DWG export (below, "The phone's workspaces"); drawings and Manufacture stay.

How Fission decides, once, when its window starts:

1. **A person's choice wins.** `F180_DISPLAY=flat` or `F180_DISPLAY=vr` in the environment, or a
   file `display.txt` holding one word (`flat`, `vr` or `auto`) in the app's results folder
   (`Android/data/<package>/files`, reachable over USB), its files folder or its user folder.
2. **A Meta Quest** (Android says the maker is Oculus / Meta): VR, exactly as before. Nothing new
   is asked of the headset.
3. **Anything else:** the VR module is asked whether an OpenXR runtime is there
   (`Fission180XR.probe()`, which needs no OpenGL context). No runtime (a phone: the OpenXR loader
   answers `XR_ERROR_RUNTIME_UNAVAILABLE`), or no VR module in the build: **flat**. A runtime that
   answers: VR.

The choice is never changed later in that run: two OpenGL contexts drawing through gl4es would
break its single state (gl-audit.md risk 2).

## One OpenGL context: the rule chosen, and why

FreeCAD gives every 3D view (one per open design, more with Std_ViewCreate) its own
`QOpenGLWidget`, so its own OpenGL context. gl4es keeps **one** drawing state for the whole program
and caches it (what is switched on, which texture and program are bound): a second context starts
with fresh state that gl4es does not know about, so switching contexts draws wrong, even one after
the other (a closed design's context, then a new design's).

So in flat mode exactly **one** context ever draws Coin, for the whole run: the **flat screen**
(`flat_mode.FlatScreen`, a `QOpenGLWidget` Fission makes once and never deletes). It is Quest
mode's rule with the flat screen in VR's place:

- FreeCAD's own 3D views never make a context (their Show and Paint events, and their Resize unless
  their scroll area takes it, never reach their OpenGL widget: as in Quest mode). They still take
  touches and picks (Coin picks on the processor), keep their real size, and keep their own
  overlays (the ViewCube) painting.
- The flat screen sits inside the 3D view of the design in front, under the view's overlays, lets
  every touch through to the view, and draws that view's design **with the view's own render
  manager** (`getSoRenderManager().render()`: its camera, headlight, background colour and FreeCAD's
  render action with selection highlighting). A Coin sensor on the view's scene and camera asks
  for a new picture whenever either changes.
- Switching designs **hands the screen over**: it moves into the new design's view (same window,
  so the same context: FreeCAD shares OpenGL contexts). A view that closes gives it back first (its
  Hide comes before it is deleted), so closing designs never costs the context.
- quest_gl's guard on each design's scene checks every picture Coin draws: all must be in the flat
  screen's context (`quest_gl.ALLOWED_CONTEXT`); one in another context gives one report line.
- Every off-screen renderer stays off as on the Quest (save thumbnail, Capture Image, Export's
  picture, videos, simulation pictures, Neon self-tests), with the refusals in a phone's words.
- Not drawn in flat mode: FreeCAD's background gradient (a plain colour instead), its own
  navigation cube and axis cross (Fission's ViewCube widget is shown), "on top" annotations drawn
  after the scene (So3DAnnotation). Other OpenGL widgets (a material preview) stay blank.

## How the flat screen draws on Android: "direct" (default) or the "fbo" fallback

Qt binds the flat screen's framebuffer with the **real** OpenGL ES before each `paintGL`, behind
gl4es' back: gl4es still believes framebuffer 0 is bound. **direct** (the default) draws Coin
through gl4es straight into it. That is right as long as nothing makes gl4es bind "0" again: gl4es
turns 0 into its main framebuffer, which is 0 in our build (`gl4es_glBindFramebuffer`,
`framebuffers.c` 256-261; the same in `readfboEnd` 64-76, `ReadDraw_Pop` 285-294,
`gl4es_setCurrentFBO` 1507-1510, used by glAccum), so the REAL framebuffer 0 gets bound and the rest
of the picture is lost. In Coin only `SoSceneTexture2` saves and restores a framebuffer (as 0, what
gl4es reports) during a picture; FreeCAD's scenes have none, and gl4es' read-backs rebind only
with different read and draw framebuffers, so on paper the direct path is safe.

**fbo** is a fallback for a phone that shows a black 3D area anyway. Coin draws into a framebuffer
gl4es made and bound itself (so every rebind of gl4es comes back to it), with a depth / stencil
buffer through gl4es and a colour buffer attached with the real call: VR's eyes' pattern
(`xr_view.cpp` createSwapchains / renderEye). After `gl4es_pre_swap` the picture is copied into
Qt's framebuffer with the real `glBlitFramebuffer`; real bindings and the scissor test are put back
as they were, so gl4es' cached state stays true (`flat_mode._FboPath`). Any failure (an incomplete
framebuffer, an error from the copy: a multisampled Qt framebuffer) gives one `[Fission 180]` line
and the direct path for the rest of the run.

To switch it on, put a file **`flat-render.txt`** containing the one word **`fbo`** in the folder
that holds `display.txt` (the results folder, `Android/data/<package>/files`, over USB), then start
Fission again; `direct`, or no file, is today's path. Tests: `F180_FLAT_RENDER=fbo|direct`. Read once,
when the flat screen starts gl4es; `flat_mode.status()["render"]` says which path runs and why.
Checked on Linux with the real gl4es on Mesa's OpenGL ES 3.2 (`tools/fission180/android/
flat_fbo_check.py`: a Qt-like framebuffer bound with the real calls, Coin-like drawing through
gl4es): direct loses everything after a saved-and-restored framebuffer, fbo draws every scene
(also after a resize and with the scissor test left on). Never checkable here: Mali's driver.

## Touch, keyboard, Back

- Qt's on-screen keyboard is on: Android's keyboard opens for a text box.
- Qt's own file dialogs (Android's would hand back `content://` addresses FreeCAD cannot open).
- **Back** = Esc: closes the open menu, then the open dialog, then is Esc for the running command
  (a task panel, a sketch in edit). With nothing open, a first press shows "Press Back again to
  quit Fission 180"; a second one within 2.5 s closes the main window FreeCAD's way (it asks about
  unsaved designs). Back is never left to Android (which would end the app without asking).
- Sizes: Qt's high-DPI scaling makes Qt's pixels Android's dp; dialogs are kept on the screen by
  `dialog_fit`. A phone (shortest side under 600 dp) or a tablet is named in the report view.

## The phone's workspaces

Luca, 2026-12-15, after seeing Simulation and Manufacture on his phone: "Make sure that the phone
has the correct workspaces." The APK holds only these FreeCAD modules: Assembly, CAM (since 2026-12-31), Draft, Fission180,
Import, Material, Measure, Mesh, MeshPart, Part, PartDesign, Show, Sketcher, Spreadsheet, TechDraw.
No FEM, so Simulation cannot work there; TechDraw is in, so drawings
work and stay, and so does Manufacture (quest-mode.md, section 20) (on the Quest too, since 0.1.0-beta.7.2.1). A DWG is written by a
converter program on a PC (LibreDWG, ODA, QCAD), so Export DWG is left out, as on the Quest.

At window start flat mode runs `quest_shell.install_phone()` (the Quest's own machinery,
`quest_shell_core.LeaveOut`, with the phone's list `quest_shell_core.PHONE`); the Quest's
`install()` never runs on a phone, and the Quest is unchanged:

- the workspace menu offers Design, Animation, Manufacture, Drawing and View; one greyed line under them says
  "Simulation, Generative Design and Render are on the PC" (Generative Design since 2026-12-23: the app has no
  SciPy, and every outcome is checked with a simulation; Render since 2026-12-31: there is no renderer for Android, so
  every tool of it was grey);
- the SETUP, RESULTS, GENERATIVE and RENDER tabs are never made; the command search and Preferences' keyboard
  shortcuts list none of their commands (every command only those tabs offer), nor Export DWG;
  DRAWING > EXPORT and File > Export's Type list have no DWG;
- entering one of these workspaces another way (New Simulation Study run by an old
  shortcut, the AI's `show_workspace`) only says "Simulation, Generative Design and Render are on the PC: open
  this design there to use them (its studies and scene settings are kept)": the design stays in Design.

A design that has a study, an outcome or scene settings and lamps opens on the phone and keeps them (they are only not shown),
so it goes back to the PC as it came.

## Taps in menus, drop-downs and dialogs: Qt's platform plugin, rebuilt

**The bug.** With Qt 6.8.3 a finger tap in any window that is not at the screen's top-left corner (a
menu, a drop-down list, a dialog) reached Qt at the wrong place. The tap's position is moved by the
window's position twice: Qt's Java side (`QtWindow.onTouchEvent`, in the kit's `Qt6Android.jar`) adds
the window's place in its parent view, then Qt's Android platform plugin (`androidjniinput.cpp`,
`touchAdd()`) adds the window's position again with `QWindow::mapToGlobal` (in device-independent
pixels). Qt's own reports: QTBUG-127925, QTBUG-130576. Qt fixed it in 6.9.1 with two commits that go
together: `1bf44cc7` in the plugin (`touchAdd()` maps with `window->handle()->mapToGlobalF()`) and
`141f0611` in the Java code (Java stops adding the window's position).

**The backport.** Only the plugin changes, only `touchAdd()`
(`tools/fission180/android/deps/qt-android-plugin/touch-mapping.patch`, which explains it line by
line): a top-level window's touch is taken as Java sends it (already the global position); a child
window's gets its parent's position added (`QPlatformWindow::mapToGlobalF`, physical pixels). That is
the position Qt 6.9.1's two commits give together. Upstream's plugin line alone would not do here:
with 6.8.3's Java code unchanged it would add the window's position twice again. Qt's Java jar and
every other file of Qt stay as shipped.

**How it is built.** `tools/fission180/android/deps/qt-android-plugin/build.sh` (once; `FORCE=1`
rebuilds) downloads qtbase 6.8.3's source (pinned sha256), applies the patch and builds the plugin
with Qt's own build rules, which the Qt kit carries (`Qt6BuildInternals`), against the installed Qt
for Android: the same sources, features (Vulkan, style assets), flags (`-Oz`, hidden visibility,
stack protector, ...), version script and plugin metadata as Qt's build, NDK r26b, API 28 as Qt's.
It installs `.fission180-cache/android/prefix/arm64-v8a/plugins/platforms/libplugins_platforms_qtforandroid_arm64-v8a.so`
and checks it against the kit's prebuilt plugin every run: no SONAME and the same 11 NEEDED libraries
in the same order, the same 8 exported symbols (versions included), the same plugin metadata, every
undefined symbol exported by its libraries, and undefined symbols that differ from the prebuilt's
only by `touchAdd()`'s two (`+ QPlatformWindow::mapToGlobalF`, `- QWindow::mapToGlobal(QPointF)`).
Measured on the first build (2026-12-14): 635,720 bytes against the prebuilt's 635,672, every section
the same size except `.text` (+32 bytes) and `.dynstr` (+10); compared instruction by instruction
(the operation, not its addresses: 78,456 instructions in the prebuilt, 78,464 here), every
difference is in `androidjniinput.cpp`'s code (`touchAdd()` and the compiler's outlined helpers of
that file), so the rest is the same code as Qt's own build.

**In the APK.** `build_apk.sh` stops at once without it (also with `F180_ALLOW_MISSING=1`), puts it in
the package folder, which androiddeployqt copies over the kit's prebuilt plugin, and checks that the
Gradle project holds this one; `check_apk.sh` checks that the APK's plugin is the fixed one (by its
symbols, so Gradle's stripping does not matter).

Not checkable here: a tap on a real phone. Watch: a drop-down list's items, a menu's entries, a
dialog's buttons.

## The app shell's no-VR status screen

`flat_mode.hide_status_screen()` is the hook: PySide has no Java bridge on Android, so the shell is
asked to provide a native function `f180_status_screen_hide()` (void, no arguments) in one of its
libraries; flat mode looks for it in the app's native libraries once the window is up and logs
what it found. It also writes `display-state.txt` in the results folder (next to the shell's
`install-status.txt`): `flat: window up (why)`, for `adb pull` and as a second way for the shell
to know.

## Checked

- `Fission180Tests/unit/test_flat_mode_core.py`: the choice, Back with a driven clock, words.
- `tools/fission180/android/flat_mode_check.sh [OUT_DIR]`: real FreeCAD on xvfb as a pretend phone
  (`FISSION180_TEST_QUEST_MODE=fake FISSION180_TEST_PHONE=1`): flat chosen, the window on the
  screen, the flat screen draws (its picture is not blank), only it made a context, through a
  second design, closing the design shown and a new one; Back closes a dialog; VR never starts;
  the phone's workspaces (I: the workspace menu, the tabs, the command search, the shortcuts,
  Export DWG, the refused entries, a design with a study, a setup and scene settings kept).
- `Fission180Tests/unit/test_quest_shell_core.py` (`PhoneTest`, `QuestUnchangedTest`): the phone's
  list is every Simulation, Generative Design and Render command and Export DWG, nothing else; the Quest's is as
  before.
- `tools/fission180/android/quest_mode_check.sh`: unchanged, still passes.

Not checkable here: the drawing through gl4es on a real phone (the Linux AppImage uses Mesa
directly). Watch on the phone: the design drawn at all (Qt binds the widget's framebuffer with
the real GLES, behind gl4es: gl4es-proof.md section 4 point 5), touch navigation, the keyboard.
