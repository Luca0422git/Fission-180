# Quest mode: how Fission behaves when it runs on the Quest

Wave-2 report, workstream W5 (start-up part), key `quest-mode`. Written 2026-12-14 on branch
`experimental-vr`; follow-ups (key `quest-mode-fixes`, sections 11-14) the same day. Code:
`src/Mod/Fission180/fission180/quest_mode.py` (Qt side), `quest_mode_core.py` (pure logic),
`quest_gl.py` (one OpenGL context: section 11), `vr_keyboard.py` / `vr_keyboard_core.py` (VR's
text keyboard). Tests: `Fission180Tests/unit/test_quest_mode_core.py`, `test_quest_mode_steps.py`,
`test_vr_keyboard_core.py`, `Fission180Tests/gui/quest_mode_gui.py`, run by
`tools/fission180/android/quest_mode_check.sh` (which `tools/fission180/xr_check.sh` now runs too,
its step 4). Architecture behind it: `qt-on-quest.md` (sections 4.3, 4.5, 5.4, 6; section 11
rows 5, 6, 8).

## What this means for the Quest (plain words)

- **On the Quest, VR is the only screen, and Fission now knows it.** When Fission finds itself on
  Android it switches into "Quest mode": every window (the main window, dialogs, menus, messages)
  is kept in memory, laid out and painted as usual, but never put on a screen; VR shows them as
  panels on the left controller, as it does on the PC. VR starts by itself at launch, with an
  empty world until a design is opened from the ≡ menu.
- **There is no "leave VR" on the Quest.** The VR command, the View workspace's VR button and Esc
  in View no longer end VR there (the report view says why). If the headset ends the VR session,
  Fission starts it again. Fission ends with **≡ > Quit Fission 180** (where Close VR is on a PC:
  the usual "save changes?" questions come first, as VR panels) or from the Quest's own menu.
- **Leaving Fission no longer loses work** (section 16). When Fission leaves the front (the headset
  taken off, Meta's menu) it writes a recovery copy of every changed design and FreeCAD's settings
  at once (Qt stops the 5-minute timer while Fission is paused, and the Quest may end a paused app
  with no warning). When the Quest asks Fission to quit (Quit from Meta's menu), Fission does not
  start VR again: it keeps every changed design's recovery copy, closes the designs without a
  question nobody could answer, and quits cleanly; the next start offers the copies. For a first
  run on the headset, the files `adb pull` can fetch now say how far the start got
  (`start-progress.txt`), what VR did last (`vr-status.txt`), and hold the crash log and Report a
  Problem's file.
- **The desktop 3D view never draws on the Quest, and never even gets an OpenGL context.** Only
  VR's own context draws the design (the rule that keeps gl4es' picture right, `qt-on-quest.md`
  5.4). VR's laser still works on the view: it only needs the view's size and camera.
- **A first VR keyboard.** For names, searches, sketch texts and keys, a keyboard (letters,
  digits, signs, Shift, arrows, Enter, Next, Hide) appears under the left controller and types into
  the real field. Passwords show as dots. The number pad keeps the number fields.
- **Less memory at start.** FreeCAD's BIM and Draft workbenches (and Tux, which loads BIM's
  icons) no longer run their start-up code on the Quest, numpy starts one thread instead of three,
  and Python's copy of source files is emptied after start. Measured in this sandbox (Linux,
  FreeCAD 1.1.4 AppImage): the program's own memory (RssAnon) after start goes from **422 MiB to
  198 MiB** (−224 MiB, −53 %). The Quest's numbers will differ; the saving should carry over.
- **On the PC nothing changes.** Every piece of Quest mode is switched off unless Fission runs on
  Android (or a test asks for it). Proven: unit tests, the GUI smoke / journey / restart / quit
  tests and the four VR scenarios all pass with the change in place.
- **Two traps found and fixed on the way** (seen here on Linux; the Qt code behind both is the
  same on Android, so both would very likely have hit the headset): Qt does not close
  off-screen windows when the app quits (FreeCAD then crashed at exit and skipped its "save
  changes?"), and FreeCAD's own start-up makes Qt create OpenGL contexts for the 3D view even when
  the window is off the screen. Details in sections 4 and 5.
- **Only VR's OpenGL context draws the design** (follow-up, section 11). On the Quest one graphics
  layer (gl4es) serves the whole program, and a second drawing context would spoil VR's picture.
  So on the Quest FreeCAD no longer draws a thumbnail on every save (Fission draws the design's picture
  itself, without OpenGL: section 11), and the things that took an
  off-screen picture of the 3D view (Capture Image, the AI's screenshot, Export Everything's
  picture, Publish Video, a simulation's animation and report pictures, the Neon self-tests) say
  plainly that they are not available on the Quest; the AI's render tool uses its own software
  renderer there, so the AI still sees the design. A guard writes one line in the report view if
  anything ever draws the design in another context.
- **A start-up step that goes wrong no longer stops VR from starting** (section 12). Quest
  mode's start-up steps now run one by one: if one goes wrong it is reported and the others still
  happen. VR's start is arranged first, and windows only leave the screen once it is. (If VR
  itself cannot start, a plain Android status screen now says why: section 18.)
- **Fixed: the number pad never came after a drop-down list** (section 13, found by the new
  check). On the Quest, a closed menu or drop-down list kept the keyboard focus, and the number
  pad then ignored the number fields you clicked. Quest mode now lets that focus go.
- **The keyboard and the number pad no longer overlap** (section 14): for half a second when you
  go from a text field to a number field both are shown; the keyboard now sits below the pad.
- **A message line in VR** (section 17, finish round). When a tool cannot start ("Line cannot
  start here"), when a step of the design fails, or when Quest mode refuses a way out of VR, a short
  line under the scale label on your right controller says why, in orange, with a small buzz; it
  fades after a few seconds. While a sketch tool runs it says what the tool wants next ("Midpoint
  Line: click the middle"); with something selected it shows the read-out (area, length,
  distance). The ≡ menu's new Messages page lists the last messages and Fission's report lines.
  This works in VR on the PC too (the desktop's own tip is still shown there).
- **When VR cannot start, a plain status screen says why** (section 18): on a spare phone (no VR at
  all) it shows at once how far Fission got and that VR cannot start there; on the Quest it appears
  only after VR failed to start three times in a row, and goes when VR starts.
- **Designs go to the headset's shared Documents folder** (section 18, Luca's choice):
  `Documents/Fission 180 Designs`, once Fission 180 has all-files access (one install step); without
  it, the app's own folder as before, with a notice.
- **A start screen, and Recent on the ≡ menu** (section 20, the finish wave). With no design open,
  a small card stands about a metre in front of you: "≡ › New, Open or Recent" (≡ is the menu
  button on the left controller). The ≡ menu has **Recent** where Home was (Home is a tab VR
  cannot show); Recent lists Home's recent designs, and one click opens one.
- **What the first Quest version leaves out is not offered** (section 20, Luca's choice; drawings, Electronics and
  Manufacture were on this list until 2026-12-31): Simulation, Generative Design, Render (since 2026-12-31: there is no renderer for Android, every
  tool of it was grey), DWG and video export, ANIMATION's **View** (your head is the view), and the palette's VR item (VR is
  always on there).
  One line on the ≡ menu, beside WORKSPACE, says "Simulation, Generative Design and Render are on the PC". A design that has
  a study or scene settings and lamps still opens and keeps them.
- **Updates on the Quest** (section 20; changed 2026-12-21, 0.1.0-beta.4.5.3): the app looks for a
  newer release's `.apk` at start and on Check for Updates; **Update now** has the headset's browser
  download it, and opening the download installs it over the app (no PC). **No folder windows** (the
  Quest has no file browser): "Open the folder afterwards" is gone, the message says where the file
  went, 3D Print just saves the file.
- **Fixed: Fission would have crashed right after the first message box on the Quest** (section 19,
  found by the new checks). Qt's message boxes switch the off-screen setting themselves, and Qt then
  kept a closed one on its list of open "modal" windows; once the box was gone from memory (every
  "Save changes?" or error box is), the next look at that list (VR's keyboard looks every frame)
  crashed Fission. Quest mode now takes a closed box off that list itself (Qt's own step, the
  same fix found by the Quest journey); should that Qt step ever be missing from a Qt build, a
  message box is instead not "modal" to Qt while it is up, and VR still blocks clicks on other
  windows until it is answered.
- **Esc, Shift-click, double-click and formulas in the headset** (section 21). A quick tap of the
  right controller's **B** is the Esc key (it ends a constraint tool, cancels a half-drawn line or
  the command, closes a value box); **holding B while you click** adds to the selection, like
  Shift-click on the PC. Two quick trigger clicks are a double-click (on the PC that changes a
  placed sketch dimension; not yet on the Quest, where the laser does not light the dimension:
  section 21). The keyboard has an **Esc** key; the number pad has **= abc**, which starts a
  formula and brings the keyboard for a parameter's name (`=width/2`). A click on a window no
  longer waits 0.3 s for it to become active, and the Appearance and Material lists no longer
  start a drag that only a real mouse could end.
- **Window parts VR never shows no longer paint** (section 15, efficiency E8-06). Qt kept painting
  the ribbon, the navigation bar, the window's edges and the 3D view's frame into memory although
  the headset never shows them: 23 small pictures on every change of a design, about 50 on every
  ribbon tab switch, 90 on every workspace switch. On the Quest they are now switched off: a
  design change paints nothing at all there. What VR shows (the browser, the timeline, command
  dialogs, menus, including the ribbon's drop-down menus) still paints.
- **Fewer hitches and no slow memory growth in VR** (section 22). Python's tidy-up of unused
  memory used to look at all of Fission's ~165,000 long-lived objects each time (35-60 ms here, a
  visible hitch in the headset); they are now set aside once the start has settled and after a
  design opens, and the tidy-up takes under a millisecond. While the X panel is closed, the
  browser and the timeline no longer re-read the whole design after every change (nobody sees
  them then); they catch up the moment it opens. The ViewCube, which the headset never shows, no
  longer follows the camera 25 times a second. And VR no longer asks FreeCAD for the main window
  and the 3D view's widget every frame (FreeCAD 1.1.4 keeps 144 bytes each time): memory while
  you look around went from **+462 bytes per frame (~120 MB an hour) to about 0**.

---

## 1. When Quest mode is on

`quest_mode_core.mode()`:

| Situation | Mode | Evidence |
|-|-|-|
| CPython built for Android | `android` | `sys.getandroidapilevel` exists only there; Python 3.11 on Android reports `sys.platform == "linux"` (brief). Unit test `ModeTest.test_this_python_is_not_android` checks the PC has no such function. |
| `FISSION180_TEST_QUEST_MODE=1` (or true/yes/on/real) | `test`: the real VR module (Monado) | `test_the_test_switch` |
| `FISSION180_TEST_QUEST_MODE=fake` | `test-fake`: the test gives the pretend headset (`fake_xr.py`) and calls `quest_mode.try_start()` | same; product code never imports the tests (`test_ai_ops_layout` enforces it) |
| anything else | off: every entry point returns at once | `at_init` / `at_gui_init` first line |

## 2. Wiring (the only changes to Fission's start-up)

| File | Change |
|-|-|
| `src/Mod/Fission180/Init.py` (end) | `quest_mode.at_init()` in a `try` (as the blocks above it). Init.py runs in FreeCAD's App phase, before any module's InitGui.py (`src/App/FreeCADInit.py` runs every `Init.py`; the GUI phase comes later in `src/Gui/FreeCADGuiInit.py:333-339`). |
| `src/Mod/Fission180/InitGui.py` (end) | `quest_mode.at_gui_init()` in a `try`. InitGui runs before FreeCAD shows its main window (`src/Gui/StartupProcess.cpp:456-479` runs the GUI init scripts, then `activateWorkbench()` shows the window in `loadWindowSettings()`, `:517-523`). Being last, its `QTimer.singleShot(0, _launch)` fires after Fission's own `_fission180_startup`. Its steps run one by one (section 12). |

## 3. Start-up changes (Init.py, `at_init`)

| Change | How | Evidence |
|-|-|-|
| BIM, Draft and Tux do not run their InitGui.py | `App.ConfigSet("DisabledAddons", ...)` adds them; FreeCAD's GUI phase reads that value for each module (`FreeCADGuiInit.py:309-316`, `--disable-addon`'s mechanism, `src/App/Application.cpp:2389-2396`). Their App-phase Init.py already ran: import / export types stay registered, their folders stay on `sys.path`, so Draft's DXF / SVG importers still load when used. | GUI test A: `BIMWorkbench` / `DraftWorkbench` not registered, `Arch_rc` / `Draft_rc` / `NavigationIndicatorGui` never imported. Startup report E1-01 measured "0 missing commands" with BIM and Draft off. |
| Why Tux too | Tux's InitGui.py does `import Arch_rc` (BIM's 38 MB icon module) to detect an old BIM add-on (`.fission180-cache/freecad/squashfs-root/usr/Mod/Tux/InitGui.py:42-46`). Found with an import probe (`.fission180-cache/quest-native/quest-mode/probe/probe_hook.py`): with only BIM and Draft skipped, the stack of the `Arch_rc` import ended in `Tux/InitGui.py`, line 43 (`logs/arch_rc-import-probe.log`), and the source cache still held 41.5 M characters after start. Tux's two other parts are the desktop's status-bar navigation indicator and toolbar keeper (E1-05 turned Tux off with no missing command). | probe log, this session; with Tux skipped the cache held 3.8 M characters |
| One OpenBLAS thread | `OPENBLAS_NUM_THREADS=1` unless the launcher set it (`env_to_set`), before numpy loads (startup.md E1-07) | threads after start 19 → 16 (table below) |
| No splash screen | `General/ShowSplasher = false` (read by `MainWindow::startSplasher`, `src/Gui/MainWindow.cpp:2050-2074`, which runs after the App phase) | GUI test A |
| Source cache emptied | `linecache.clearcache()` once `shell.settling()` is false (E1-01; PySide's import check fills it) | GUI test H; log line "start-up source cache emptied (80 files, 3.8 million characters)" |
| FreeCAD's save thumbnail off | `quest_gl.at_init`: `Document/SaveThumbnail = false` (section 11) | GUI test I |

**Memory after start-up has settled** (sandbox, FreeCAD 1.1.4 AppImage + Fission linked as an
add-on, xvfb, no design, VR not started; 2 starts each, both identical to 0.1 MiB; probe
`.fission180-cache/quest-native/quest-mode/probe/mem.py` read `/proc/self/status`):

| | PC (Quest mode off) | Quest mode (`FISSION180_TEST_QUEST_MODE=fake`) |
|-|-|-|
| RssAnon (own memory) | 432,416 kB (422 MiB) | 203,236 kB (198 MiB) |
| VmRSS | 678,988 kB | 424,504 kB |
| Threads | 19 | 16 |
| Source held in `linecache` | 67,499,872 characters | 0 |
| `Arch_rc` / `Draft_rc` loaded | yes / yes | no / no |

## 4. Windows off the screen, and the 3D view that never draws (rows 5 and 6)

### 4.1 Every window `WA_DontShowOnScreen`

`at_gui_init` sets the attribute on the main window before FreeCAD's first `show()`, and installs
**one application-wide event filter** (`_Hook` / `WindowHook`) that sets it on every later window
in its `Show` event. Qt sends the show event before it makes the window visible, and setting the
attribute on a visible widget re-runs `hide_sys(); show_sys()` (`qt-on-quest.md` 4.3, Qt's
`qwidget.cpp:8070-8074, 11514-11521`). GUI tests B and F: the main window and a message box opened
later have the attribute, are `isVisible()` to Qt, and their QWindow is never exposed.

Also in `at_gui_init`: `QApplication.setAutoSipEnabled(False)` (Android's phone keyboard never
opens, `qt-on-quest.md` 6), `AA_DontUseNativeDialogs` (Qt's own file dialog, which VR can show),
`start_in.apply(True)` (FreeCAD opens in Fission).

**Hook needed in `vr_windows.py`.** `shown_windows()` skipped every window with
`WA_DontShowOnScreen` (`vr_windows.py:285` before this change): on the Quest VR would have shown
no dialog at all. A flag `OFF_SCREEN_SHOWN` (False on a PC; Quest mode sets it) keeps that skip on
the PC only. GUI test F: the message box becomes a VR panel.

**Pop-ups** (follow-up, GUI test J). The hook makes pop-ups off-screen too; checked that they
still reach VR: a `QMenu` opened with `popup()` and a combo box's drop-down list (Qt's
`QComboBoxPrivateContainer`, a `Qt.Popup` window of its own, `vr_windows.window_kind` "popup")
are each `WA_DontShowOnScreen`, never exposed, and shown in VR as panels (the list on its
dialog's panel). A tooltip (`QToolTip.showText`, Qt's `QTipLabel`) is off the screen too but is
**not** shown in VR: `vr_windows.shown_windows()` leaves every `Qt.ToolTip` window out, on the PC
as well (`vr_windows.py:280`; `vr-only-gaps.md` gap 2, plan M2b: read-only panels). The GUI test
records that as a note ("VR shows tooltip windows: False") until M2b is done. On the Quest this
matters more than on a PC: `commands.tell`, Fission's "why nothing happened" message, is a
tooltip. Since the finish round its text, and every tooltip's text on the Quest, goes to VR's
message line instead (section 17); the GUI test checks that (J).

### 4.2 The desktop 3D view: what was chosen, and why

The brief offered "zero-size viewport or updates off". Neither alone is safe:

- **0 × 0 viewport: rejected.** VR's laser drives the 3D view with real Qt mouse events at the
  pixel under the laser, through a pointer camera (`vr_pointer.py`, module text): that needs the
  view's real size. Coin's viewport region comes from the scroll area's resize
  (`src/Gui/Quarter/QuarterWidget.cpp:831-844`).
- **Updates off alone: not enough (measured).** With `setUpdatesEnabled(False)` Qt sends no paint
  event (`QWidget::update`/`repaint` return at once, `qwidget.cpp:11231, 11301`;
  `paintSiblingsRecursive` skips it, `qwidget.cpp:5783`). But a gdb trace of a Quest-mode start
  (breakpoint on `QOpenGLContext::create`, design opened) still showed **two `QOpenGLWidget`
  contexts**:
  1. FreeCAD's **hidden `QOpenGLWidget`** that `MainWindow`'s constructor makes "to force Qt to
     switch to OpenGL mode" (`src/Gui/MainWindow.cpp:344-351`) initialised in its
     `resizeEvent` (sent before its Show, from `show_helper`);
  2. the 3D view's viewport initialised in `QOpenGLWidget::event(Show)`, because the main window
     has Qt's RHI. Qt creates that RHI when the window is created whenever any child, hidden or
     not, is a `QOpenGLWidget` (`qwidget.cpp:1108-1131, 1377-1383`), off the screen or not.
     Initialising then runs FreeCAD's `initializeGL` and one draw (`sendPaintEvent`). On the
     Quest that is Coin and FreeCAD's GL running through gl4es in a context that is not VR's:
     exactly what `qt-on-quest.md` 5.2 says corrupts gl4es' single global state.
  Qt 6.8.3 makes a `QOpenGLWidget`'s context in four places: `resizeEvent`
  (`src/openglwidgets/qopenglwidget.cpp:1504`), `paintEvent` (`:1532`), `event(Show)` with an RHI
  (`:1724`) and `grabFramebuffer` (`:1055`).

**Chosen: updates off + the context's two event doors closed** (`quest_mode._gl_event`). For
every `QOpenGLWidget` the hook switches updates off at its first Resize or Show, never delivers its
Show event, and never delivers its Resize event unless it is a scroll area's viewport. FreeCAD's 3D
view is one: `QAbstractScrollArea`'s own viewport filter takes Resize and Paint and never passes
them to `QOpenGLWidget::resizeEvent` (`qtbase v6.8.3 src/widgets/widgets/qabstractscrollarea.cpp:
1036-1064`, read on GitHub), so Coin still gets the view's size. FreeCAD's hidden widget is also
hidden for good (`gl.hide()` before the window is shown).

Measured after the change (same gdb trace, `.fission180-cache/quest-native/quest-mode/logs/gdb-quest-mode.log` and `gdb-pc.log`): **4 contexts in Quest mode against 6 on the PC**:
Qt's global share context, FreeCAD's start-up check (`StartupProcess.cpp:350`, temporary) and
Qt's composition RHI (fallback surface + context); neither `QOpenGLWidget` makes one. GUI test E:
the viewport has updates off and its real size (1538 × 769), `QOpenGLWidget::isValid()` is false
(read through the C++ symbol; it reads true on a normal PC run), a pick at its middle finds the
box (`View3DInventor.getObjectInfo`), and no paint event reaches it while VR shows 40 frames after
the design changed and FreeCAD asked the view to redraw. With the real module (Monado), the left
eye sees the design (`quest-left.png`, 286 design pixels in the middle).

Left for others (not reachable from Fission's side):
- **Qt's composition RHI context** exists on the Quest too (an extra EGL context and pbuffer, Qt's
  real GLES, not gl4es). Removing it needs FreeCAD not to put a `QOpenGLWidget` in the main
  window on Android: a `FISSION180:` patch of `MainWindow.cpp:344-351` (`#ifndef Q_OS_ANDROID`)
  and, for the 3D view, a plain `QWidget` viewport in `QuarterWidget` on Android (W3).
- **Explicit `grabFramebuffer()` calls** still initialise a widget (row 7, offscreen rendering).
  Fission's Python makes none (section 11); FreeCAD's C++ does only when its `View/SavePicture`
  preference says `GrabFramebuffer` (`View3DInventorViewer.cpp:1801`; default: off-screen
  renderer), and the guard of section 11 would see it.

## 5. Quitting: Qt skips off-screen windows (found here, fixed)

Qt's quit closes only windows that are on a screen: `QApplicationPrivate::tryCloseAllWidgetWindows`
skips `WA_DontShowOnScreen` windows and `QApplication::event(Quit)` ignores them when deciding
(`qtbase v6.8.3 src/widgets/kernel/qapplication.cpp:1599-1600, 1681-1682`). In Quest mode FreeCAD's
main window was therefore never closed: no "save changes?", no window settings, and it was torn
down after the event loop while still open. Seen here: the first Quest-mode test run ended with
`SIGSEGV` in a Python slot of `QMdiArea::subWindowActivated` called from `QWidget::~QWidget`
(exit code 1; `.fission180-cache/quest-native/quest-mode/logs/arch_rc-import-probe.log`, end); the same quit on the PC ended with exit code 0 (`logs/pc-quit-no-crash.log`).

Fix: the hook also sees the application's `Quit` event and first closes the main window FreeCAD's
own way (`_quit_asked`: `main.close()` runs `MainWindow::closeEvent`; an unsaved design's question
is a VR panel, VR still runs). If the main window refuses (Cancel), the quit is refused too. Since
then every Quest-mode run ends with exit code 0 and no Fission crash marker
(`quest_mode_check.sh` checks both).

For W4: Android must end Fission through `QCoreApplication::quit()` (or FreeCAD's Exit), not by
killing the process, for this to run; whether Qt's Android plugin does so when the activity
finishes was not checked.

## 6. VR-only

| What | How | Evidence |
|-|-|-|
| VR starts by itself | `_launch` (after Fission's start) → `try_start()` → `vr_view.start()` | GUI test C; Monado log "VR session started on Monado(XRT) ... 21.0.0" before the test script ran |
| With no design in front | **hook in `vr_view.py`**: `EMPTY_START` (False on a PC); `start()` then skips "Open a design first" (`Room(None)` already works: `vr_room.py:360-364`; VR already runs without a design after one closes) | test C: `STATE["view"] is None`, frames run; test E: opening a design shows it in VR ("now showing QuestBox") |
| Ways out refused | wrappers installed by `_guard_exits`: `vr_view.toggle` (the VR command `commands.py:607-628` and View's button `view_ui.toggle_vr`, `view_ui.py:715`), `view_ui._vr_stop` (Esc in View: `view_ui._escape`, `view_ui.py:702-713`). `vr_view.Context.close_vr` (≡ > Close VR, `vr_menus.py:1505-1506`) is wrapped too, but quits Fission (≡ > Quit Fission 180, section 16). `vr_view.stop()` itself is untouched, so the headset leaving, a VR failure and quitting still end VR. | test D: the three refused, VR still showing frames; `quest_exit_gui.py` Y3: Quit |
| Start problems | `vr_view._tell` wrapped: report view only, once per text (a message box would be an invisible window, then a pile of panels once VR runs) | code |
| VR ended by the headset | a 1 s watch (`_watch`) starts it again: at once after a session of 60 s or more, else after 0, 1, 2, 4, 8, 15, 30 s (`quest_mode_core.Restarts`); not when the Quest asked Fission to quit (`EXITING`: section 16) | unit tests `RestartsTest`; GUI test K (pretend headset): the headset ends the session, Quest mode starts VR again with the design in front and the keyboard among its layers (one end, one more start, "Quest mode: VR ended" in the report view) |
| Quitting | `aboutToQuit`: watch stopped, hook removed, `vr_view.stop()` (session and context end cleanly) | exit code 0 in both test modes |

The wrappers are not edits of `vr_view.py` / `view_ui.py`; the `EMPTY_START` comment in
`vr_view.py` names them so the VR session sees them. If any target is renamed, Quest mode logs
"could not be guarded" and test C fails.

## 7. VR's text keyboard (row 8, first step)

`vr_keyboard.py` is a VR layer (`name = "keyboard"`); Quest mode inserts `"vr_keyboard"` into
`vr_view.LAYER_MODULES` before `"vr_pointer"` (so its panel is seen before the pointer, after the
number pad). Since the merge with the PC's VR round 4 (2026-12-15, `merge/vr-round4`) it is in
`LAYER_MODULES` on a PC too (Luca: "The PC vr release that includes a keyboard"; the round 4's ABC
page on the number pad was merged into it: one way to type words); Quest mode's insert is then a
no-op. Value fields stay the pad's, and the pad now also serves Sketch Dimension's box and formula
boxes such as Change Parameters' cells (the round 4's `vr_keypad.value_field`): the Quest
journey's QJ4 types the dimension on the pad. It reuses the pad's machinery without editing `vr_keypad.py`: `vr_panels.Panel` on
`ctx.room.left`, `vr_panels.hand_frame()`, `vr_panels.send_later` for real key presses, the pad's
colour roles in `vr_look`, and `vr_keypad.value_field()` to leave number fields to the pad.

- Fields: a `QLineEdit` the pad does not serve, `QTextEdit`, `QPlainTextEdit`; enabled, shown,
  writable. Which one: Qt's focus widget when a window is active (never on the Quest), else the
  focus widget of the window the laser last clicked, of a modal dialog (it opened with its field
  ready), or of the main window when its focus just moved to a text field. A search box that had
  the focus before VR started does not bring the keyboard.
- Layout (`vr_keyboard_core.PAGES`): 11 columns, 5 rows, letters page and signs page, 2 cm keys,
  26 × 14.5 cm, below the left controller in the panels' plane, its left edge 3.5 cm left of the
  controller: clear of the dialogs (right edges at −5 cm) and of the X panel (from 3 cm up), and
  since the follow-up below the number pad (section 14: its top 9.7 cm below the controller). It
  overlaps the Y palette's ring if that is open at the same time (the palette then takes the laser
  first: layers' order).
- Keys: Shift (once / caps / off), ?123 / abc, ← →, ⌫, space, Enter (one line: takes it, keyboard
  steps aside until the field is clicked again; text box: new line), Next (Tab), Hide, Esc (the
  Esc key; then it steps aside as with Hide: section 21). Password fields show dots, never the
  text.
- GUI test G: a modal dialog opens with its name field ready → the keyboard comes on the left
  controller; Shift b o d y space 2 (pressed at each key's pixel on the panel) types "Body 2";
  ⌫ 3 makes "Body 3"; the password field shows three dots for "skx"; a spin box makes the keyboard
  go; Enter takes the name (the dialog's OK). Unit tests: layout, placement against the dialogs and
  the X panel, typing, display, key names.
- Later (row 8 continued, W5/W6): Meta's `XR_META_virtual_keyboard` with a glTF → Coin converter.

## 8. Hooks in existing files (for the coordinator and the VR session)

| File | Lines | What |
|-|-|-|
| `fission180/vr_view.py` | 4 comment/flag lines after `EXTRA_LAYERS`; 1 changed condition in `start()` | `EMPTY_START = False` (`# QUEST HOOK`) |
| `fission180/vr_windows.py` | 3 lines after `SKIP_PROPERTY`; the skip line in `shown_windows()` split in two | `OFF_SCREEN_SHOWN = False` (`# QUEST HOOK`) |
| `fission180/vr_menus_core.py` | `QUIT_LABEL = None` after `FILE`; `Menu` lays out the VR section with it when set | `# QUEST HOOK`: section 16 |
| `fission180/versions_ui.py` | `Recovery.save_all(even_busy=)`, `Recovery.keep_copies()` (`kept`: `clear_for` / `clear_session` keep the copies) | section 16; unchanged on a PC (nothing sets them there) |
| `fission180/crashlog.py`, `crashlog_core.py`, `report_ui.py` | the crash folder and Report a Problem's file under the results folder on Android only | section 16 |
| `fission180/versions_ui.py` | `QUEST_DESIGNS_FOLDER = None` (`# QUEST HOOK`); `default_project_folder()` split into it and `standard_designs_folder()` | section 18: the designs folder on Android |
| `fission180/vr_windows.py` | 4 lines after `OFF_SCREEN_SHOWN`; `XPanel.rest`, two calls in `XPanel.update`, one in `XPanel.end` (section 22); the ANIMATION TIMELINE rests too (`_rest_panels`) | `REST_WHILE_X_CLOSED = False` (`# QUEST HOOK`) |
| `fission180/browser_ui.py`, `timeline_ui.py` | `rest(on)` (module and widget), a resting branch in `refresh` / `_poll`, `find` reads even resting (section 22) | idle on a PC: `_REST["on"]` is never set there |
| `Init.py`, `InitGui.py` | one `try` block each, at the end | section 2 |
| `fission180/vr_messages.py` | `SCAN_TOOLTIPS = False` (`# QUEST HOOK`, section 17) | Quest mode sets it (`_tooltips_in_vr`, a step of `_launch`); `_refused` also calls `vr_messages.say` |
| `tools/fission180/xr_check.sh` | its step 4 (follow-up) | runs `quest_mode_check.sh` (pretend headset) after the VR checks; it needs no module build, so it runs even when the build failed |
| `fission180/home_ui.py` | `LEAVE_OUT = ()`: the parts of the Home page not shown | `# QUEST HOOK`, set by `quest_shell.py` (section 20) |
| `fission180/vr_menus.py` | `LEAVE_OUT` after `_WARNED`; filters where the File page, the workspaces and the toolbar tabs are read (section 20) | `# QUEST HOOK`, set by `quest_shell.py` |
| `fission180/vr_menus_core.py` | `Menu(note=)`, `FileMenu(note=)` (defaults: the PC's menu) | section 20 |
| `fission180/marking_menu.py`, `fission180/sketch_marking.py`, `fission180/search_ui.py` | `LEAVE_OUT = None`; the entries of the ring, the list and the search filtered by it | `# QUEST HOOK`, set by `quest_shell.py` (`MARKING`, `SEARCH`) |
| `fission180/ribbon_ui.py` | `ELSEWHERE = None`; `refused()`: Ctrl+[ and Ctrl+] pass by the workspaces that are on the PC | `# QUEST HOOK`, set by `quest_shell.py` (`QUEST`) |
| `fission180/vr_panels.py` | `MODAL_BOX = None` after `_SERIAL`; 2 lines in `MirrorPanel._blocked` | `# QUEST HOOK`, set by `quest_mode._modal_boxes_in_vr` (section 19) |
| `fission180/export_ui.py` | `DESKTOP = True` after `NOTE_STYLE`; `_no_row`; a few `if not DESKTOP` lines in the Export, 3D Print and Save As Mesh dialogs, `open_folder`, `found_slicers` | `# QUEST HOOK` (section 20) |

No FreeCAD file was changed. The follow-ups (sections 11-14) added no hook to any `vr_*.py`
file: the OpenGL guards wrap Fission modules from `quest_gl.py` when they are imported, as
`_guard_exits` does for VR's ways out.

## 9. Tests and how to run them

| What | Command | Result here |
|-|-|-|
| unit tests of the new logic (41) | `python3 -m unittest discover -s Fission180Tests/unit` | all 41 pass; the whole suite: 4,797 tests, 2 failures that are not this work's (`test_ai_docs_contract`: `docs/ai/user/core-patches.md` and `quest-native-study.md` out of date after other agents edited `docs/fission180/core-patches.md` (05:40) and `quest-native-study.md`; fix: `tools/fission180/make_ai_docs.py`) |
| Quest mode, pretend headset | `tools/fission180/android/quest_mode_check.sh` | passed: 43 checks, exit code 0, no crash marker (`.fission180-cache/quest-native/quest-mode/logs/quest_mode_check/fake/`) |
| Quest mode, real module + Monado | `tools/fission180/android/quest_mode_check.sh --monado --xr <Fission180XR.so>` (default: the one `xr_check.sh` builds) | passed: 44 checks (the eye picture too). Module used: the Linux build another agent's `xr_check.sh` made at 06:11 from the current `xr_view.cpp` (sha256 `2629d31d...`), copied, not rebuilt (`logs/quest_mode_check/monado/`, `quest-left.png`) |
| PC unchanged | `tools/fission180/run_tests.sh --only gui-base` | all passed: smoke 81, journey 26, restart 8 + 9, quit saved 8, quit changed 11 checks (`logs/pc-gui/`) |
| PC VR unchanged | `tools/fission180/run_tests.sh --scenario vr_app,vr_panels,vr_menus,vr_pointer` (pretend headset) | all passed: vr_app 225, vr_menus 253, vr_panels 124, vr_pointer 41 checks (the four VR modules in their PC order, the PC's ways out of VR still end it) |
| no fixed waits | `tools/fission180/check_waits.py` | 0 / 0 |

Sandbox: 4 shared x86_64 cores (load 7-9 from other agents' builds), Mesa llvmpipe, xvfb.

**Follow-ups (sections 11-14), run again 2026-12-14 07:20-07:50** (logs kept in
`.fission180-cache/quest-native/quest-mode/logs/fixes/`; load 3-5):

| What | Command | Result here |
|-|-|-|
| unit tests of the new logic | `python3 -m unittest Fission180Tests.unit.test_quest_mode_core Fission180Tests.unit.test_quest_mode_steps Fission180Tests.unit.test_vr_keyboard_core` | 36 + 8 + 30 pass (new: `RunStepsTest`, `CoinWatchTest`, `NoPicturesTest`, `AfterImportTest`, `QuestGlSitesTest`, `AtGuiInitTest`, `LaunchTest`, `PadClearTest`) |
| the whole unit suite | `python3 -m unittest discover -s Fission180Tests/unit -t .` (from `src/Mod/Fission180`) | 4,830 tests, OK (60 skipped), 71 s (`unit-all.log`) |
| Quest mode, pretend headset | `tools/fission180/android/quest_mode_check.sh` | passed: 83 checks, exit code 0, no crash marker (`quest_mode_check/fake/`) |
| Quest mode, real module + Monado | `quest_mode_check.sh --monado --xr <Fission180XR.so>` | passed: 80 checks. Module: built by `xr_check.sh` in this session from the current sources (sha256 `6f554300...`) |
| the same without the pop-up focus fix (probe) | `logs/fixes/probe/run_probe.sh` with `quest_mode_gui_nofix.py` | the number pad never came for the clicked number field (30 s; focus left in `QComboBoxListView`): `no-focus-fix/quest_mode.log` |
| xr_check with its new step 4 | `tools/fission180/xr_check.sh OUT` (here with a `nproc` that says 2: the plan's `-j2`) | passed: 1, 2, 3a, 3b and 4 (`xr_check/xr_check.log`) |
| PC unchanged | `tools/fission180/run_tests.sh --only gui-base` | all passed: smoke 81, journey 26, restart, quit (`pc-gui/`) |
| PC VR unchanged | `tools/fission180/run_tests.sh --scenario vr_app,vr_panels` | passed: vr_app 225, vr_panels 124 checks (`pc-vr/`) |
| no fixed waits | `tools/fission180/check_waits.py` | 0 / 0 |

## 10. Open points

1. **Click activation hold on the Quest (VR session).** Done (section 21): in Quest mode
   `vr_panels.MirrorPanel._activate` still asks the window to become active but never holds the
   click for it (no window ever becomes active there).
2. ~~**≡ > Close VR** is refused on the Quest~~ Done (section 16): it is **Quit Fission 180**
   there. The other refusals show in VR's message line too (section 17).
3. **W4:** keep the XR session through STOPPING (row 2) so the restart of section 6 is only a
   safety net; end Fission through `QCoreApplication::quit()` (section 5); set `QT_SCALE_FACTOR`
   / `QT_FONT_DPI` if the Quest's density makes panels too large (risk 5 of `qt-on-quest.md`).
4. **W3:** the `MainWindow.cpp` / `QuarterWidget` patches of section 4.2 (one GLES context less).
5. **Cost of the hook.** Every Qt event passes one Python call in Quest mode (show, resize and
   quit do more). Counted by the GUI test with a design open and VR idle: 126 events in 47 frames
   (2.7 per frame) with the pretend headset, 248 in 45 (5.5 per frame) with Monado: a few hundred
   calls a second at 72-90 Hz. Their time on the Quest's CPU is for W7 to measure; moving the
   hook into C++ (Fission180XR) would remove it.
6. **Bluetooth keyboard** (risk 9) unchanged: windows are never active, so a real keyboard's keys
   have no focus window to go to. VR's keyboard does not need it (it sends to the field directly).
7. `titlebar_ui`'s frameless window flag (startup E1-11) is pointless on the Quest; skipping it
   needs a hook in that file (not done).
8. **Tooltips in VR** (section 4.1; `vr-only-gaps.md` gap 2): `commands.tell` and the text of
   every tooltip on the Quest go to VR's message line (section 17). Still open: hover tooltips on
   panels (Qt starts none from the laser: M2b's `QHelpEvent` when the laser rests).
9. **No VR at all** (sections 12 and 18): if this build has no VR module, or VR never starts, the
   windows stay off the screen (VR is retried every 30 s at most), and the status screen of section
   18 says why (at once without a VR runtime; after three failed starts on a headset). Whether the
   Quest shows an immersive app's plain Android view at all is a headset fact (a phone does).
10. **W3, FreeCAD patches for one OpenGL context** (section 11): MeshGui's 3MF thumbnail is done
    (not registered on Android, `core-patches.md` #26: a 3MF file there has no picture inside).
    MeshGui's visible-facets pick still draws its own scene in a context of its own, which the
    guard cannot see; only FreeCAD's own mesh selection tools reach it, and Fission uses none.

## 11. One OpenGL context: VR's (follow-up; plan section 2b, `gl-audit.md` risk 2, `qt-on-quest.md` 5)

On the Quest, gl4es keeps one OpenGL state for the whole program; only VR's own context may draw
Coin. `quest_gl.py` (Quest mode only; called from `quest_mode.at_init`, `at_gui_init` and the 1 s
watch) does three things.

**FreeCAD's save thumbnail off.** On every save `Gui::Document::Save` (`src/Gui/Document.cpp:1880`,
preference `User parameter:BaseApp/Preferences/Document/SaveThumbnail`, default true) has
`Thumbnail::SaveDocFile` call `View3DInventorViewer::imageFromFramebuffer` (`src/Gui/Thumbnail.cpp:99`),
which calls `makeCurrent()` on the 3D view's `QOpenGLWidget` (`View3DInventorViewer.cpp:2360`) and
draws the design in whatever context is then current. On a PC that is the 3D view's own; in Quest
mode the widget never made one, so `QOpenGLWidget::makeCurrent` returns at once (Qt 6.8.3
`qopenglwidget.cpp:1301-1305`) and the design is drawn in some other context. Measured (probe
`logs/fixes/probe/thumb_probe.py`, Quest mode, preference switched back on, the guard already on
the scene): the save drew the design once outside VR's context (the guard's line: "OpenGL context
0x7fc7200021a0; VR is not running") and the file got `thumbnails/Thumbnail.png`
(`logs/fixes/thumbnail-probe/`). `quest_gl.at_init` sets the preference false (from Python, no C++
change) before any design opens. (`AutoSaver.cpp:176-234` turns it off around a recovery save and
puts back what it read: false stays false.) GUI test I: a design FreeCAD itself saves in Quest mode has
`GuiDocument.xml` and no `thumbnails/`, the 3D view still has no context, the guard saw nothing.

**The design's picture all the same** (`save_picture.py`, 2026-12-31). Without FreeCAD's picture a design saved on the
headset was a plain cube on Home, and one from the PC lost its own. So Fission's save makes one where Quest or flat mode
turned FreeCAD's off: `take()` copies the triangles, edges, colours and places the 3D view's scene already holds (no
meshing, no OpenGL; what is hidden is not found), `png()` draws them with numpy on the save's worker thread
(`ai/render_core.py`, a depth buffer, from the design's Home side) and `design_save.pack` puts the bytes into the file as
`thumbnails/Thumbnail.png`. No new picture (nothing to draw, an error, a scene that takes over a second to read): the one
the file had stays. It never holds up or fails a save. GUI test QP7.

**Every place in Fission's Python that makes a context or draws off screen**, found with
`grep` and checked by a unit test that walks the source with `ast` (`QuestGlSitesTest`: a call
of `saveImage`, `grabFramebuffer`, `makeCurrent`, `doneCurrent`, or a new `QOpenGLContext`,
`QOffscreenSurface`, `QOpenGLFramebufferObject`, outside the tests; each must be listed in
`quest_mode_core.GL_SITES`, and each listed one must still be there):

| Place | What it does | On the Quest |
|-|-|-|
| `capture_ui.py` `save` | File > Capture Image, and the AI's screenshot (through `bridge.GuiHost.screenshot`): `view.saveImage` | `save` raises with "Capture Image is not available on the Quest: ..." (the dialog shows it); the command's `show` shows that sentence in a message box (a VR panel) before any dialog |
| `ai/bridge.py` `GuiHost.screenshot` | the AI's screenshot / window render | refused: the AI is told to use `render` with renderer software |
| `ai/actions` `ACTIONS["render"]` | the AI's render tool, "auto" picks the window when there is one | "auto" becomes "software" (`render_core`, no OpenGL): the AI still gets a picture; "window" is refused as above |
| `export_ui.py` `export_everything.screenshot`, `ai/actions/make_actions.py` `export_everything.picture` | Export Everything's PNG: `view.saveImage` | `export.export_everything` gets no picture function: STEP, STL, 3MF, OBJ and the README are written, no PNG (one log line) |
| `animation_video.py` `Job._render` | Publish Video's frames: `view.saveImage` | never reached: `animation_video.check` raises "Publishing a video is not available on the Quest: ..." (its dialog and the AI's publish say it) |
| `simulation_results_panels.py` `save_animation` | a simulation's animation: `view.saveImage` per frame | raises "Saving a simulation animation is not available on the Quest: ..." (its dialog says it) |
| `simulation_results_panels.py` `_setup_picture`, `_pictures`, `_pictures_of` | the simulation report's pictures | return no picture: the report is written without them (one log line) |
| `neon_shader.py` `_render` | the Neon rim light's self-test: its own `QOffscreenSurface` + `QOpenGLContext` + FBO, Coin draws a test sphere (`:139-166`) | never reached: `neon_shader.check` answers "not tried on the Quest ..." (Hologram is the flat see-through look, as after any failed self-test) |
| `neon_selfcheck.py` `gpu_string` | a context of its own to read the graphics card's name (`:195-221`) | no context: read through VR's context, or "the Quest's (not read here ...)" while VR is off |
| `neon_selfcheck.py` `run` | Diagnostics > Neon self-check: orbits the desktop 3D view 120 frames | not run: its report says "The Neon self-check is not run on the Quest: it measures the desktop 3D view, which never draws there ..." |
| `report_ui.py` `_read_gl`, `gl_info` | the report's OpenGL line: the 3D view's context if made, else a context of its own (`:90-110`) | read through VR's own context while VR runs (not kept before VR runs) |
| `vr_view.py` `_Context`, `_call` | VR's own context | the one that may draw Coin |
| `quest_gl.py` `vr_gl_strings` | Quest mode's own reads through VR's context | VR's context |

The modules are wrapped when something imports them (`quest_mode_core.AfterImport`, a
`sys.meta_path` finder that only wraps the loader's `exec_module`): Quest mode loads none of them
early (start-up memory). A wrapper keeps the original as `__wrapped__`; a target that is missing
or renamed gives a warning ("could not be guarded") and GUI test I fails ("every guard is in").
None of the sentences contains a word the GUI tests read as an error (unit test `NoPicturesTest`).

**The guard.** `quest_gl.guard_views` appends an `SoCallback` (named `Fission180QuestGlGuard`) to
each 3D view's scene graph (`view.getSceneGraph()`, FreeCAD's `pcViewProviderRoot`,
`View3DInventorViewer.cpp:550-578`, which VR's room draws too), every second for designs opened
since. For each `SoGLRenderAction` through it, the current `QOpenGLContext` is compared with VR's
(`quest_mode_core.CoinWatch`); the first picture drawn in any other context gives one line
"Quest mode: Coin drew a design in an OpenGL context that is not VR's (...)". It also sees what
FreeCAD's own C++ draws of a design: its screenshot command and `view.saveImage`
(`View3DInventorViewer::savePicture` renders `pcViewProviderRoot` in a new context,
`SoFCOffscreenRenderer.cpp:610-675`), TechDraw's 3D-view grab (`Grabber3d.cpp:59`), printing
(`View3DInventor.cpp:341`). A new context always gets a new Coin cache context, so its first
picture always traverses the scene (Coin's caches are per cache context). GUI test I: no picture
outside VR's context during the whole run until the test calls FreeCAD's raw `view.saveImage`
twice: then exactly one line. With Monado the guard saw 158 pictures of the design, all in VR's
context (two eyes per frame); its callback ran 173 times by frame 175, about 2.2 per VR frame.
Cost per call, measured with `logs/fixes/probe/guard_cost.py` in `freecadcmd` (sandbox, load 3.5,
5 samples of 20,000): 3.9-14 µs for a GL render action, 0.24 µs for any other action.

**What the guard cannot see** (FreeCAD drawing a scene of its own in a context of its own):

- MeshGui's 3MF thumbnail (`src/Mod/Mesh/Gui/ThumbnailExtension.cpp:88`, drawn on every 3MF export,
  so Fission's Export Everything and 3D Print too; `Mesh.export` takes the extensions,
  `MeshObject.write` does not). **Fixed in FreeCAD on Android** (`core-patches.md` #26):
  `src/Mod/Mesh/Gui/AppMeshGui.cpp` does not register its producer there, so a 3MF export on the
  Quest makes no second context and the file carries no picture. Desktop builds are unchanged.
- MeshGui's visible-facets pick (`src/Mod/Mesh/Gui/ViewProvider.cpp:1559`): still open (W3); only
  FreeCAD's own mesh selection tools reach it, and Fission uses none.

Not reachable from Python: FreeCAD's start-up OpenGL check (`StartupProcess.cpp`, `checkOpenGL`: a
temporary context, no Coin; on Android it is made current on an offscreen surface, an EGL pbuffer,
not on a window that is never shown, whose surface could make the start wait for ever:
`core-patches.md` #23) and Qt's composition RHI context (section 4.2).

## 12. Start-up steps that never stop each other (follow-up)

`at_gui_init` and `_launch` were each one `try`: one failing call skipped everything after it, VR's
start included, while the main window could already be off the screen. Now each step runs on its
own (`quest_mode_core.run_steps`): a step that raises gives one warning
("Quest mode: at window start: <step>: ...") and the next one runs. Order at window start:

1. VR's start scheduled (`QTimer.singleShot(0, _launch)`), first;
2. Qt's phone keyboard off; Qt's own file dialogs; `aboutToQuit` connected;
3. the window hook, **only if 1 happened**; the main window off the screen and the windows already
   up off the screen, **only if the hook is in** (it is what closes an off-screen main window at
   quit, section 5);
4. FreeCAD's hidden OpenGL widget quiet; opening in Fission; the OpenGL guards (section 11).

So a failed step never leaves the windows off the screen with no VR start scheduled. `_launch`
likewise: VR's hooks (empty start, every window in VR, the keyboard layer, the ways out guarded),
then VR's start, the watch, the OpenGL guard, the source cache, each on its own: a VR hook that
cannot be set does not keep VR from starting nor the restart watch from running. Unit tests with
stand-ins for Qt and FreeCAD (`test_quest_mode_steps.py`): a failing step is told and the rest run;
no VR start scheduled → the main window stays on the screen and the hook is not installed; no
hook → no window off the screen; two failing VR hooks → VR still started, the watch still runs.
`quest_mode.status()` gives each run's `done` / `failed` / `skipped`.

## 13. Pop-ups and the keyboard focus (follow-up, found by GUI test J)

A pop-up (menu, drop-down list) takes the keyboard focus when it opens (Qt counts an open pop-up
as active). When it closes, Qt gives the focus back only to the active window; on the Quest none
is ever active, so `QApplication.focusWidget()` stayed the hidden `QComboBoxListView`. VR's number
pad (`vr_keypad.focus_field`) looks at the window the laser clicked only while no widget has the
focus, so after the first drop-down list it never came for a clicked number field. Measured: the
same GUI test with the fix switched off waited 30 s for the pad, "focus: QComboBoxListView"
(`logs/fixes/no-focus-fix/quest_mode.log`). The fix is in Quest mode's own hook
(`quest_mode._popup_hidden`): when a `Qt.Popup` window is hidden with the focus still inside it,
and no other pop-up is open, the focus is cleared (as with no active window). GUI test J: after a
menu and after a drop-down list the focus is not left in them, and Quest mode counted the release;
test G: the number pad comes for the number field clicked through its dialog's VR panel.

## 14. The keyboard and the number pad side by side (follow-up)

Each layer keeps its panel 0.5 s (`GRACE_S`) after its field goes, so both are shown when the
focus moves between a text field and a number field. The pad sits in the Y palette's ring hole:
its own layout (14.2 × 23.6 cm) scaled by `vr_keypad_core.fit_scale` to the ring's inner radius
(0.163 m) is 11.0 × 18.3 cm, x from 2 to 13 cm, y ±9.1 cm. The keyboard's top-left was at
(−3.5, −3.5) cm: they overlapped 11.0 × 5.65 cm (`PadClearTest.test_the_old_place_overlapped_the_pad`).
`vr_keyboard_core.place` now keeps the keyboard's top `PAD_CLEARANCE` (6 mm) below the pad's
bottom wherever they share a column, from the two cores' own sizes (`pad_rect`, worked out once
per ring size): top −9.7 cm, bottom −24.2 cm; still clear of the dialogs and the X panel. Unit tests:
no overlap on either page, for ring radii 9 to 40 cm (40: the pad at true size), the pad where
`vr_keypad_core.pad_pose` puts it. GUI test G (both modes): with both panels on screen at that
moment ("keyboard and number pad both shown: True"), their rectangles in the hand's plane, read from
the live panels' poses, do not overlap and the keyboard is below the pad.

## 15. Parts of the window VR never shows: no painting (efficiency E8-06, wave 2)

On the Quest every window is painted into memory (section 4.1), also the parts of the main window
VR never shows. VR shows the browser and the timeline (X panel), the task panel while a command
dialog is open, and every window of its own (dialogs, menus, drop-down lists); it reads the ribbon
only as data (entries, tabs, document tabs: `vr_menus`) and draws the design itself. So Quest mode
switches the updates off (`setUpdatesEnabled(False)`: Qt sends those widgets no paint event) on:

- the ribbon's tool bar (`QToolBar#Fission180RibbonBar`), FreeCAD's status bar (hidden in Fission),
  the navigation bar (`#Fission180NavBar`, on the 3D views' area) and the eight resize grips
  (`#Fission180ResizeGrip`): `quest_mode.quiet_unseen_parts`, a step of `_launch` (all four exist by
  then) and once more when the start has settled. Each is looked for among its parent's own children
  only (the status bar without a name: in FreeCAD's PySide an empty name finds only unnamed widgets);
- each 3D view's frame (its `QMdiSubWindow`: the view, its stack, its viewer): `quiet_view_frame`,
  from `_gl_event` when the view's drawing widget is first shown (a second view, Viewports' extra
  views too). A view in a window of its own is left alone (`quest_mode_core.view_frame` stops at the
  first window). Mouse events still reach the view (VR's laser).

Qt passes "updates off" to every child that is not a window, also to children made later (a ribbon
tab built again); never to a window (`qwidget.cpp` `setUpdatesEnabled_helper`, `setParent`, Qt
6.8.3). So the ribbon's drop-down menus, built the first time they open, keep painting and VR's
picture of them is full (measured: 22 colours in a 191 × 672 menu). Nothing VR shows sits inside a
quieted part: the browser and the timeline are docks of the main window, the task panel is in
FreeCAD's right overlay, also a child of the main window.

Measured in Quest mode with the pretend headset (8 bodies, X panel closed; probe and data in
`.fission180-cache/quest-native/fixes/g16-vr/`, runs `B1` before, `A1` after): per change of a
Pad's length **23 paint events -> 0** (the navigation bar and its 8 buttons, a grip, the 3D view's
4 frame widgets, and the empty task panel's 9 layers, which repainted only because the frame under
them did); per ribbon tab switch **46-53 -> 1-2**; per workspace switch **126-157 -> 35-73** (left:
the timeline, the browser and the task panel's layers, which VR may show). A Part Box changed on its
own repaints none of these (measured), so GUI test M changes a Pad. Tests: `UnseenPartsTest`,
`ViewFrameTest` (`test_quest_mode_steps.py`), `ViewFrameTest` (`test_quest_mode_core.py`); GUI test M
and the L check (every 3D view's frame quiet) in `quest_mode_gui.py`: without the fix they fail
(paints reach the frame and the navigation bar), with it all 102 checks pass.

Left as it is (VR shows it): the task panel's overlay still repaints on workspace switches (27
paints each); switching it off between dialogs is riskier (E8-06's verification). On a PC nothing
of this runs (every entry point is Quest mode's).

## 16. Leaving Fission without losing work: a pause, a system kill, Quit (finish audit blocker 1)

The audit (`.fission180-cache/quest-native/finish-audit/audit.json`, plan blockers[0]) found three
ways to lose work on the Quest: the recovery copies came only from a 5-minute `QTimer`, which Qt
stops while Fission is paused (no `android.app.background_running`, `qt-on-quest.md` 3.1); the
module gave `EXITING` (the Quest asking the app to quit) the same message as `LOSS_PENDING`, and
`_watch` then started VR again; and a quit while VR was ending waited for Fission's Close dialog,
which nobody could answer. What happens now (all Quest mode only; nothing of it runs on a PC):

| When | What Quest mode does | Code |
|-|-|-|
| Fission leaves the front (Qt's application state changes to anything but Active: Android's `onPause`, `onStop`) | one log line per state change; a recovery copy of every changed design (`Recovery.save_all(forced=False)`: a design unchanged since its copy is not written again; postponed while a command runs, as the timer's) and FreeCAD's settings (`FreeCAD.saveParameter()`: FreeCAD writes `user.cfg` only at a clean exit), each in its own `try`, one report line | `quest_mode._app_state`, `save_work`; rule `quest_mode_core.save_on_state` |
| the VR session ends with `EXITING` (Quit from Meta's menu) | the module says so (`exit_asked()`, below); `_watch` never starts VR again; the work is kept (next row); Fission quits (`QApplication.quit()`; the main window then closes with no design left) | `quest_mode._exit_asked`, `_leave`, `_quit_app` |
| the application is asked to quit while nobody can answer (`EXITING` seen, VR not running, or Fission not in front: e.g. Android destroying a stopped Fission) | before FreeCAD's main window closes: every changed design's recovery copy (also while a command runs: `even_busy`), the copies kept for the next start (`Recovery.keep_copies`: closing a design or a clean quit normally drops them), FreeCAD's settings, an edit in progress left (`commands.leave_edit`: closing a design with a sketch tool running crashes FreeCAD), every design closed without a question (`versions_ui.close_without_asking`). Each part on its own | `quest_mode._quit_asked`, `_keep_work_and_close`; rule `quest_mode_core.quit_plan` (`KEEP` / `ASK`) |
| ≡ > **Quit Fission 180** (the VR section's Close VR, on the menu's last row across its width: the label does not fit Close VR's cell) | FreeCAD's main window is closed its own way while VR still runs: Fission's Close dialog for a changed design (then its Save dialog, or FreeCAD's own question) is a VR panel; when every design is let go FreeCAD quits (`MainWindow::closeEvent`, `QuitOnClosed`); Cancel keeps Fission open | `quest_mode.quit_fission`, the `close_vr` wrapper in `_guard_exits`, hook `vr_menus_core.QUIT_LABEL` |
| the next start | the kept copies are another session's: Fission's start-up check offers them (its Recover dialog, a VR panel) | `versions_ui.startup_check` (unchanged) |

**Fission180XR.** `Session::handleEvents` gives `EXITING` its own branch: `exitAsked` set, the
Quest's message "the Quest asked Fission 180 to quit" (the PC's message unchanged), and
`VrView::exitAsked()` keeps it after `stop()` until the next `start()`; Python reads it with the
module's new `exit_asked()` (`fake_xr.FakeXR` has it too: `end_exiting`). On Android, logging only:
each session state, the controllers' profile per hand when it changes
(`xrGetCurrentInteractionProfile`, `xrPathToString`), recentres, lost events
(`fission180xr-android.md` 2.8).

**Files `adb pull` reaches** (the results folder `F180_RESULTS_DIR`, which FissionActivity sets to
the app's external files folder; FreeCAD's own user folder is private storage, which a release APK
keeps from `adb`): `start-progress.txt` (Quest mode's milestones, a new file at each start: Init.py,
window start, VR start tried, VR started, leaving / quit asked, Fission quits), `vr-status.txt` (VR's
last start, problem or end), and on Android only `crash/` (`crashlog_core.folder_for`) and Report a
Problem's default file (`report_ui.default_save_path`). Quest mode writes its two files whenever the
variable is set (on a PC only the tests set it); the crash folder and the report's file move only on
Android (`quest_mode_core.android_results_dir`).

**Tests.** Unit: `AppStateTest`, `QuitPlanTest`, `ResultsDirTest` (`test_quest_mode_core.py`); the
new `test_quest_mode_leaving.py` (a pause writes the copies and the settings, a failed part does not
stop the other, `EXITING` keeps the work and quits without `try_start`, the headset leaving still
restarts VR, a quit while nobody can answer keeps the work before the main window closes, the ≡
menu's Close VR quits and is not refused, the two files); `test_close_vr_is_quit_on_the_quest`
(`test_vr_menus_core.py`); `folder_for` (`test_crashlog_core.py`). GUI: `quest_exit_gui.py`, run
twice in one profile by `quest_mode_check.sh` (its part 3): a pretend pause writes a copy and
`user.cfg`; a pretend `EXITING` quits by itself (exit code 0, no crash marker) without starting VR
again, with no question shown, the copy kept and newer than the pause's; the next start offers it as
a VR panel, Recover gives the box as it was at the `EXITING`; ≡ > Quit Fission 180 shows the Close
dialog as a VR panel while VR runs, Don't Save closes the design, drops its copy and quits (exit code
0). Test D of `quest_mode_gui.py` now checks three refusals and the Quit label.

**Needs the headset** (cannot be checked here): whether Horizon OS sends `EXITING` while Qt's
timers still run (if Fission is paused when Quit is chosen, the event is read only when it resumes,
and Android may destroy the activity first: then the quit while nobody can answer, above, keeps the
work); whether a recovery copy written at `onPause` finishes before Android needs Fission's thread
(a big design takes seconds: `versions_ui.Recovery._unchanged_since_copy`); whether Qt's Android
plugin ends Fission through the application's quit (section 5). The Recover dialog's words ("did not
close properly last time") are the PC's, also after a Quit from Meta's menu.

## 17. VR's message line and the ≡ Messages page (finish round)

The finish audit's blocker "a VR message line" and its "selection read-out and a Messages page"
(`.fission180-cache/quest-native/finish-audit/audit.json`, plan blockers[2], should_fix). In the
headset nobody sees the desktop's tips, the report view, or the little widgets FreeCAD and Fission
put over the 3D view; for a beginner a refused tool looked broken.

**What it does (plain words).** A short line hangs under the scale label on the right controller
(in its plane, turned the same way, towards the wrist: the laser starts at the front, so the line
never covers what it points at; the laser goes through it). It shows:

| Shown | From | How |
|-|-|-|
| Why nothing happened, in the warning colour, with a short dull buzz on the right controller | `commands.tell` (527 calls) | wrapped while VR runs (`vr_messages._wrap_tell`, as `_guard_exits` wraps VR's ways out); the wrapper runs the original first, so the desktop's tip and report line are as before; put back when VR ends |
| A tooltip's text (the timeline's refused moves, the grid and data-panel checks), warning colour | `QToolTip.isVisible()` / `text()`, read every 0.1 s of frame time | **Quest only** (`vr_messages.SCAN_TOOLTIPS`, set by Quest mode): no mouse there, so every tooltip was shown on purpose. On a PC the desk's own mouse can raise hover tips unrelated to VR, and Fission's own refusals reach the line through `commands.tell` anyway |
| A refused way out of VR (Quest), warning colour | `quest_mode._refused` calls `vr_messages.say` | the same text as the report line |
| A step that failed in a recompute, warning colour: "Pad failed: <why>. 2 more steps failed too." | a document observer while VR runs; 300 ms after a design's last recompute its objects in `Invalid` / `Error` state are compared with the last look, the new ones told; the reason is `timeline_ops.problem`'s plain words | the designs open when VR starts are looked at then, silently |
| Fission's own WARNING lines, warning colour | `fission180.RECENT`, read each look | |
| The sketch tool's prompt ("Midpoint Line: click the middle"), steady (no fade) while the tool runs; its refusals (orange beside the pointer on the desktop) as messages | `sketch_draw.current_tool().hint`: its `prompt`, and its text while its `warning` property is set | the Hint is a child of the 3D view, never drawn in VR |
| The selection read-out (area, length, distance...), steady, when no message and no tool prompt | `properties_readout_ui.text()`, every 0.25 s | |

Timing (`vr_messages_core.Line`, times from VR's frame clock, which the pretend headset drives):
a message shows 2.5 s + 0.06 s per character, refusals and problems at least 4 s, never more than
8 s, and fades in its last 0.6 s. The next one waits its turn; each shows at least 1.5 s before a
waiting one takes its place (no fade then). A burst keeps the newest three waiting (notes dropped
before refusals). The same text again starts it again (a tool clicked twice), keeping the more
serious kind. A message is cut into lines of 42 characters, three at most (an ellipsis after).
Letters are about 8 mm tall (the ≡ menu's are 9 mm), on the scale label's backing colour; the
look's text colour, or its warning colour (vr_look: kept clear of a green-screen colour).

**The ≡ Messages page.** The ≡ menu's button "Messages" (last row) turns the menu to a page (as File
and the VR page do; Back or the left trigger go back) with the last 100 messages, newest first: the
time, then the text (refusals and problems in the warning colour), each message up to three lines
of about 88 characters (the page is 50 cm wide), 14 lines at once, the right stick scrolls three lines a step. It lists Fission's
report lines (`fission180.RECENT`, already kept for Diagnostics, VR's frames-per-second line left
out) and what the line showed that the report has not (a tooltip's text, a failed step); the same
text twice in a row is listed once, with the more serious kind (a told refusal is a refusal, not
its plain report line).

**On the PC (desktop and PC VR).** The desktop is unchanged: nothing runs unless VR runs, and the
wrapped `commands.tell` still shows its tip. In VR on the PC the line is on too (chosen: in the
headset the desktop's tip is not seen either, so a refused tool looked broken there as well), except
the tooltip reading (above). The PC VR scenario checks both (B2).

Files: `fission180/vr_messages.py` (the layer, its sources, the picture), `fission180/vr_messages_core.py`
(pure: queue, timing, wrap, place, history), `vr_view.LAYER_MODULES` (+ `vr_messages`, the last
layer: it claims no laser), `vr_menus.py` / `vr_menus_core.py` (`MessagesMenu`, the button),
`quest_mode.py` (`_tooltips_in_vr`, `_refused`). No FreeCAD file changed.

Not done: hover tooltips on panels (the laser never makes Qt start one: `vr-only-gaps.md` gap 2's
M2b), Fusion's green check over the 3D view (the marking menu's OK and the pad's Enter end a
chain), the selection box drawn in the room.

Tests (2026-12-14, sandbox, logs in `.fission180-cache/quest-native/finish/messages/`):

| What | Command | Result here |
|-|-|-|
| the line's queue and timing (a clock the test drives), wrapping, place, the page's list, the report read | `python3 -m unittest Fission180Tests.unit.test_vr_messages_core` | 35 pass |
| the ≡ menu's button and the Messages page's layout, scrolling | `Fission180Tests.unit.test_vr_menus_core` (`MessagesPage`) | pass |
| Quest mode, pretend headset | `tools/fission180/android/quest_mode_check.sh` (new: C, D, J and section N) | 121 checks pass: a tool picked that cannot start (Line with no sketch, run as the Y palette runs it) is drawn in the line on the right controller as a refusal, with a buzz; the Pad made 0 mm long: "Pad failed: Cannot create a pad with a total length of zero."; Midpoint Line's prompt is the line's steady text and leaves with the tool; a selected face's read-out ("Area 2400 mm^2 Loop Length 200 mm"); the ≡ Messages page lists them newest first, the stick scrolls it, Back goes back; the tooltip of J and the four refused ways out of D reach the line |
| PC VR (pretend headset) | `run_tests.sh --scenario vr_app,vr_menus,vr_panels,vr_pointer` | all pass: vr_app 230 (new B2: `commands.tell` in the line, a desktop tooltip not), vr_menus 253, vr_panels 124, vr_pointer 41 |
| VR with the real module and Monado | `tools/fission180/xr_check.sh OUT` (`nproc` 2) | passed 1, 2, 3a, 3b (249 checks, B2 too) and 4 |
| PC desktop unchanged | `run_tests.sh --only gui-base` | all passed (smoke, journey, restart, quit) |
| the whole unit suite | `run_tests.sh --only unit` | 5,127 tests, OK |
| no fixed waits | `tools/fission180/check_waits.py` | 0 / 0 |


## 18. Without VR: the status screen; designs in the shared Documents folder (2026-12-14)

Luca wanted to try the APK on a spare Android phone, which has no VR, and on the Quest nothing at all
was shown when VR could not start (open point 9). Both now have an answer outside VR; on a PC nothing
of this runs.

**The status screen** (`fission180/quest_android.py`, logic in `quest_android_core.py`; the app shell's
`FissionActivity.java` and `native/f180_android.cpp`). Plain Android text in a scroll view, put by the
activity over Qt's (empty) view on Android's UI thread: not OpenXR, not a Qt window. Python fills it
through the app's built-in module (`_f180android.show_status(text)` -> JNI ->
`FissionActivity.showStatus`, which only posts to the UI thread; "" hides it) and writes the same text
to `<F180_RESULTS_DIR>/status-screen.txt` (`adb pull`), with one `[Fission 180]` log line per change.
It says "Fission 180 <version> started", the start steps reached (Python, FreeCAD, Fission, Quest
mode; `[!] VR`), "VR could not start on this device: <reason>" with VR's own words, where designs go
(and the notice below, if any) and where the logs are. When:
- the activity tells Python whether the device is a VR headset (`F180_VR_HEADSET`, from
  `PackageManager.hasSystemFeature("android.hardware.vr.headtracking")`). On a device that is not one
  the activity shows "Fission 180 is starting" with the app files' unpack progress at once, and Python
  replaces it at each start step and at the first failed VR start ("this device has no VR runtime (it
  is not a VR headset)");
- on a headset (or a device that did not say) the screen appears at the first failure only when trying
  again cannot help (no VR runtime: Fission180XR's `XrResult -51` / the loader would not start; no VR
  module), otherwise after `STATUS_AFTER_FAILURES` (3) failed starts in a row (a first failure can be
  the runtime waking up);
- it goes as soon as VR runs (`try_start` and the watch call `quest_android.vr_started`). On the Quest
  with VR running it never appears.
Quest mode's hooks: `at_init` and the end of `at_gui_init` report the steps, `try_start` reports each
failure (VR's words: the `_tell` guard keeps the last one in `STATE["last_problem"]`) and each start;
all through `quest_mode._android`, which never raises.

**Designs** (Luca's choice: the shared Documents folder). The manifest declares
`MANAGE_EXTERNAL_STORAGE`, which only the person grants (Settings > Apps > Fission 180 > All files
access, or `adb shell appops set --uid org.fission180.Fission180 MANAGE_EXTERNAL_STORAGE allow`). The
activity tells Python the shared Documents folder (`F180_SHARED_DOCUMENTS`, from
`Environment.getExternalStoragePublicDirectory`) and whether the access is given
(`F180_ALL_FILES_ACCESS`, `Environment.isExternalStorageManager()`). Quest mode's window start
(`at_gui_init` step "the designs folder") then sets `versions_ui.QUEST_DESIGNS_FOLDER` to
`<Documents>/Fission 180 Designs` when the access is given and a file can be written there: Save,
Open, the Data Panel, Home's Locate and Fission's file dialogs all start from
`versions_ui.project_folder()`, so they all follow (a folder chosen in the settings still wins).
Otherwise the hook stays None: the app's own folder as before (Qt's DocumentsLocation, which Android
maps to `Android/data/<package>/files/Documents`), one warning line, and a notice (how to give the
access) on the status screen and, once VR runs, through `commands.tell` (VR's message line shows it
once that group's work is in). Designs saved in the app's folder before the access was given are
named in a notice, never moved. Recovery copies, settings and AI keys stay in the app's private
folder. Applied on Android, and in a PC test that sets `F180_SHARED_DOCUMENTS`
(`quest_mode_check.sh` does, with access given).

Tests: `test_quest_android_core.py` (unit: where designs go, the reasons, when the screen shows, its
words; the glue with stand-ins for the native module, `versions_ui` and `commands`), GUI test O and N
in `quest_mode_gui.py` (designs in the run's shared folder, the fallback and back; a pretend VR module
that answers as on a phone: the screen at once with the steps, hidden when VR then starts), the app
shell's host test (`activity_hosttest.sh`: `status`, `phone`, `devicefail`, `nocontent`). Only a
device shows the views themselves.
## 19. Message boxes and Qt's list of modal windows (found by the finish wave's GUI test, fixed)

Qt's `QMessageBox`, `QErrorMessage`, `QColorDialog` and `QFontDialog` set `WA_DontShowOnScreen` to
"a native dialog is in use" every time they are shown or hidden (qtbase v6.8.3
`src/widgets/dialogs/qmessagebox.cpp:1670-1673`, `qerrormessage.cpp:415-418`,
`qcolordialog.cpp:2159-2168`, `qfontdialog.cpp:963-968`). On the Quest (Qt's own dialogs only)
that clears the attribute before the box is hidden, so `QWidgetPrivate::hide_sys` takes the path of
a window that was on a screen, which never calls `QGuiApplicationPrivate::hideModalWindow`
(`qwidget.cpp:8239-8267`); the box was never really shown, so nothing else takes it off Qt's
`modalWindowList`, and showing it added it twice (Quest mode's hook sets the attribute during the
Show event, then `show_sys` runs). Measured in this sandbox with real FreeCAD in Quest mode:
after `done()` the closed box was still `QApplication.activeModalWidget()` (on the PC: `None`), so
VR's `MirrorPanel._blocked` refused clicks on every other window; and once the box was deleted
(`WA_DeleteOnClose`, or a static `QMessageBox.question`, whose box lives on the C++ stack) the next
`activeModalWidget()` crashed with SIGSEGV in `QMetaObject::cast` (the QWindow destructor removes
one entry). VR's keyboard calls it every frame, so the first "Save changes?" on the Quest would
have ended Fission. Plain `QDialog`s and `QWidget`s are not affected (checked).

Two fixes were made for this the same day, independently, and both are kept (merge of
`fix/fin-quest-shell` into `experimental-vr`, 2026-12-14):

- **The fix that runs**: `quest_mode._modal_hidden` (the Quest journey's fix, verified with the
  pretend headset and with Monado). When a modal window is hidden and Qt has cleared its
  off-screen attribute, Quest mode makes the call Qt skipped, `QGuiApplicationPrivate::hideModalWindow`
  (found through ctypes in the loaded Qt Gui library). The box stays modal to Qt while it is up,
  so `QApplication.activeModalWidget()` is the box, as on a PC (the AI bridge, Esc in View,
  measure, animation and the VR keyboard see it), and nothing after it is closed.
- **The fallback** (below: `_box_shown`), only when that private Qt function is not found in a Qt
  build: then `_box_shown` makes the box non-modal to Qt while it is up instead of leaving the
  crash in place. With the function found, `_box_shown` does nothing and `vr_panels.MODAL_BOX`
  answers `None`, so the two never act on the same box; with it missing, `_modal_hidden` does
  nothing. `vr_panels.MirrorPanel._blocked` asks `MODAL_BOX` first, then Qt, and ignores a hidden
  modal widget (a backup). GUI test F checks the first; its box with `WA_DeleteOnClose` is run
  with the function hidden, so the fallback is checked too.

Fallback (`quest_mode._box_shown` / `_box_hidden`, `quest_mode_core.SELF_SWITCHING`, `Boxes`): when a
window of those kinds is shown modal, Quest mode's hook makes it non-modal to Qt before it goes off
the screen (`QWidget.setWindowModality`, not `QMessageBox.setWindowModality`, which sets the parent
again and hides the box), keeps its modality and gives it back when it is hidden (`QDialog.open` and
`exec` then reset it as they do). Its own event loop (`exec`) does not need Qt's modality. VR still
treats the box up as modal: `vr_panels.MODAL_BOX = quest_mode.modal_box` (set at VR's start), which
`MirrorPanel._blocked` asks first (the box blocks every other window's panel). Tests: unit
`SelfSwitchingDialogsTest`; GUI test F (a box with `WA_DeleteOnClose` closed with a laser click: Qt
has no modal window left, VR runs on, the main window's panels take clicks again). Before the fix
the same GUI run crashed at that step (with Check for Updates' answer, the same kind of box).

Tests, 2026-12-14 (logs in `.fission180-cache/quest-native/finish/quest-shell/`): unit
`python3 -m unittest Fission180Tests.unit.test_quest_mode_core Fission180Tests.unit.test_quest_mode_steps`
(46 + 20 pass); `tools/fission180/android/quest_mode_check.sh OUT`, `--monado` too: passed, exit
code 0, no crash marker. The experiments behind the cause (off-screen and PC, `done()`, a click, a
static question, `QDialog`, `QWidget`): `exp/` there.

## 20. The Quest's shell: Home, the start card, what is left out, updates, folders (finish wave)

Finish-audit should-fix items "Start screen", "Hide out-of-scope entries in Quest mode", "Switch the
automatic update check off" and "Export and open-folder actions" (`.fission180-cache/quest-native/
finish-audit/audit.json`), with Luca's choices for the first Quest version (a modeling program). Since
0.1.0-beta.8 (Luca, 2026-12-31: "id LIKE a home page", "Lets do drawings and electronics") the Home
page, drawings and electronics are there too, each as a big screen in the room (`vr_home.py`,
`docs/fission180/vr-view.md`). Code: `fission180/quest_shell_core.py` (the
rules, pure), `fission180/quest_shell.py` (puts them in place: one step of `at_gui_init`, "the
Quest's shell"), `fission180/vr_start_card.py` (the card, a VR layer). Like `quest_gl.py`,
`quest_shell.py` acts on each module when it is imported (`quest_mode_core.AfterImport`) or at once
if it already is; on a PC it never runs and every hook keeps its PC default.

- **Home**: the PC's Home page on the big screen: at the start, after the last design is closed, and with
  ≡ > Home. What cannot work on the headset is not shown on it (`HOME_LEFT_OUT`, by the parts' names):
  the AI control switch and its status, "+ Add an AI" (no other AI program runs there to connect) and
  "Connect a cloud or NAS" (no cloud folder program there). The AI panel (a chat with the user's own key),
  Preferences, New design, Open, the search and every tile are; Show in Folder says where the file is.
  The main window nobody sees is 1540 x 920 pixels (`quest_mode_core.window_size`, never larger than the
  screen Android reports; the line at the start says all three): with the browser beside it a sheet is
  1278 pixels wide, 1.16 m at the screen's 1100 pixels a metre, and 13-pixel text 0.68° high.
- **Start card** (`vr_start_card.Layer`, added to `vr_view.LAYER_MODULES` before `vr_panels`): while
  nothing at all is in front (no design, and Home's tab closed too) a 0.40 × 0.10 m panel in room space says
  "≡ › Home, New or Open" / "≡ is the menu button on your left controller". It is placed 1.0 m
  ahead along the head's heading, 0.12 m lower, level and facing you (`card_pose`); when you have
  looked more than 45° away from it for 1.5 s it comes back in front of you (`CardPlace`). It goes
  the frame a design is in front. Painted once in the look's colours (again when the look changes,
  looked at every 30 frames). It is a panel, so the laser stops on it; a click does nothing.
- **The ≡ menu** has the PC's quick-access row, Home first (the Recent page of the first version is gone:
  Home lists the same designs), and the PC's document rows (Home, designs, drawings, circuits).
- **Left out** (`LEFT_OUT_*`, `keep_items`): the Simulation, Generative Design and Render workspaces; the
  `sim_setup`, `sim_results`, `gen_design` and `rnd_render` toolbar tabs; ANIMATION's View; Publish Video (its PUBLISH group
  goes), the palette's VR item, printing a drawing and Export DWG (no printer and no DWG converter there);
  DWG in the Export dialog's Type list. The ≡ menu's main page (beside WORKSPACE) and the File page (its
  end) say "Simulation, Generative Design and Render are on the PC" (`ON_THE_PC`). Nothing is
  deleted: a design with studies or
  scene settings opens and keeps them. Since 2026-12-31 the same is left out of A's marking menus, the ring too
  (`quest_shell_core.MARKING`: with what only moves the camera; ANIMATION's ring still offered Publish Video), and of
  Command Search (`SEARCH`); and `enter_workspace` of `simulation_ui`, `generative_ui` and `render_ui`
  only says where the workspace is (`QUEST_REFUSED`: the AI's `show_workspace` still opened it). Ctrl+[ and Ctrl+] on a
  keyboard pass these workspaces by (`ribbon_ui.ELSEWHERE`).
- **Drawings and electronics** need nothing compiled: TechDraw is in the APK (a phone uses it) and the
  electronics workspace is Python. Tests: `quest_pages_steps.py`, steps QP1-QP6 of the Quest check
  (`FISSION180_QUEST_ONLY=pages`).
- **Manufacture** (2026-12-31): FreeCAD's CAM module is in the APK, with area, libarea and the adaptive clearing it
  compiles, and PyYAML (`tools/fission180/android/app/pyyaml.sh`: FreeCAD reads its cutting tools with it). A toolpath is
  made as on the PC, by the app's own command-line program beside the window, so that the headset's pictures go on;
  `manufacture_engine._window_module` stands in for `FreeCADGui`, which that program does not have. **OpenCAMLib is not
  in the APK** (it needs Boost.Python): `manufacture_ocl.py` answers in its place with Fission 180's own drop cutter,
  so 3D Parallel and 3D Contour work too. Compared with the library itself (`headless/manufacture_ocl_check.py`): the
  same points, no height more than 0.0001 mm off, about as fast or faster. Post Process and Setup Sheet have no
  "Open ... when done" box there (`manufacture_post_ui.EDITOR`), and files go to the designs' folder unless another is
  chosen. Under qemu (slower than a headset) Face took 4.9 s, 2D Pocket 4.8 s, 2D Adaptive 5.2 s, 2D Contour 4.3 s
  and Drill 1.7 s; on a real Quest it has not been timed yet. Tests: `quest_manufacture_steps.py`, steps QC1-QC6 of the
  Quest check (`FISSION180_QUEST_ONLY=manufacture`); the toolpaths and the program file on the app's own files under
  Android 14 and 10: `tools/fission180/android/app/python/f180_cam_qemu.py, run by qemu_check.sh`.
- **Updates** (`update_ui` wrapped: `_start_if_due`, `start_check`, `install_now`; the same on a phone):
  the check looks for a newer release's APK instead of the PC's files (`fission180/android_update.py`,
  rules in `android_update_core.py`): at start once a day (Preferences > General > Updates) and on
  Check for Updates, a worker thread asks GitHub; a newer release with an APK shows a box in VR
  "Fission 180 X is out." (+ the release json's line of what changed) [Update now] [Later]. Update now
  hands the APK's download address to the headset's browser (`QDesktopServices.openUrl`), and the box
  says to open the download to install it over this app; Later keeps that version away at the next
  starts. Nothing newer, no internet, GitHub limiting requests: one log line at start, one plain
  line on Check for Updates. When no browser opens: `quest_shell_core.UPDATES_TEXT` (install the new
  .apk from the release page in the headset's browser). Installing from inside the app needs the app
  shell's install permission: next full release (`apk-releases.md`).
- **Folders** (`export_ui.DESKTOP`): "Open the folder afterwards" (Export) and "Open the folder after
  saving" (3D Print) unticked and their rows hidden (`QFormLayout.setRowVisible`); `open_folder`
  logs where the files are (Export Everything; the export's own message names the folder). 3D
  Print looks for no slicer, starts on "a file only" and hides the slicer rows (Send to, Program,
  the found line, "Also save a copy"); OK asks where to save (Qt's own file dialog, a VR panel) and
  the message says "Saved <path>". Save As Mesh hides "Send to 3D Print Utility". Show in Folder
  (`versions_ui._show_in_folder`, Home's `_open_folder`) and Scripts and Add-Ins' Open File Location
  (`scripts_ui.open_location`) say "On the Quest no folder window opens: it is in <folder>"
  instead of opening one (the entries stay: they now tell where the file is).

Open points: the Quest's real Documents folder and its file dialog
(audit "Where designs are saved") are another group's.

Tests, 2026-12-14 (logs in `.fission180-cache/quest-native/finish/quest-shell/`):

| What | Command | Result here |
|-|-|-|
| unit tests of the rules | `python3 -m unittest Fission180Tests.unit.test_quest_shell_core` | 26 pass (left-out entries and that nothing of their kind stays in a tab or the File menu, Recent rows, the card's place over time, the words; `vr_menus_core`'s quick row, note and titled page; `browser_core.DRAWINGS`) |
| Quest mode, pretend headset and real module + Monado | `quest_mode_check.sh --monado --xr OUT/xr/build/b/xr/Fission180XR.so OUT` | passed: fake 144 checks (new: N; F's box, section 19), Monado 141, exit code 0, no crash marker (`qm6/`) |
| VR on the PC and Quest mode | `tools/fission180/xr_check.sh OUT` | passed: 1, 2, 3a, 3b, 4 (`xr/`, `xr_run.txt`) |
| PC unchanged | `tools/fission180/run_tests.sh --scenario export_print,send_to_slicer,exchange2_export,mesh_print,export_formats,vr_app,vr_menus,vr_panels` | all passed: 44, 107, 89, 34, 54, 225, 253, 124 checks (`pc/`) |
| the whole unit suite | `tools/fission180/run_tests.sh --only unit` | 5,116 tests, OK (11 skipped) (`unit2/`) |
| no fixed waits | `tools/fission180/check_waits.py` | 0 / 0 |

## 21. Controller and typing input (the finish audit's input items, 2026-12-14)

The finish audit (`.fission180-cache/quest-native/finish-audit/audit.json`, should_fix "Esc and
double-click in VR", "Parameter names and formulas in value boxes", "Clicks wait 0.3 s on windows
that never become active", "Appearance and Material lists start Qt drags", W5 "Multi-select outside
a command"). Luca's choice: B on the right controller, a TAP is Esc, HELD while clicking is Shift.
B was unused on the PC too: the same behaviour there (one exception below).

- **B** (`vr_input.ESC_SHIFT`, the right controller's "secondary", already bound in `xr_view.cpp`).
  (The PC's VR round 4 built B as Esc on press, the left trigger held as Shift, in `vr_keys.py`;
  merged 2026-12-15: B stays Luca's tap / hold here, a tap with one of VR's own panels open steps
  back out of it instead of sending Esc, and the left trigger held with no panel open is Shift too:
  the left trigger had no other job then.)
  `vr_input.Tap`: pressed and let go within Qt's double-click time (`tap_s()`, 0.4 s without Qt)
  with no trigger or A press in between is a tap. `vr_input.shift`: B down, or B was down and a
  button pressed with it is still held (the release of a Shift-click carries Shift too).
  `vr_pointer.Layer` sets `Pointer.shift` (every 3D-view event carries `ShiftModifier`, so
  `selection_ui` applies `selection_core.click_plan`'s Shift: add, never remove); `vr_panels.Layer`
  sets `STATE["shift"]` (the mirrored widgets' mouse and wheel events carry it).
- **The Esc** (`vr_buttons.py`, a new layer, last in `vr_view.LAYER_MODULES`: "buttons"), just
  after the VR frame, to: the open pop-up; else the field VR types into (the keyboard's, or the
  number pad's key target); else the modal dialog's focus widget; else the 3D view's viewer, as a
  real keyboard's Esc arrives (`send_escape`): ShortcutOverride first (a sketch's value box keeps
  it), else an Esc `QShortcut` of the target's window (Fusion's "Esc cancels the command",
  `preview.EscapeCancels`: a key sent by code skips Qt's shortcuts), else the key press. Not in the
  View workspace on a PC (Esc there ends VR: `view_ui._escape`); on the Quest it goes (VR stays,
  View is left).
- **Double-click in the 3D view** (`vr_pointer_core.DoubleClick`, `Pointer._double`): a second
  press of the same button by the pointer's clock (the VR frame's time) within
  `QApplication.doubleClickInterval()` and `DOUBLE_PX` (6) pointer pixels of the first, as the first
  press's camera sees the drawn laser, is sent as `MouseButtonDblClick` instead of the press (Qt's
  own sequence for widgets: press, release, double-click, release). `sketch_mode` opens its
  dimension box on it. A third quick press is a single click; the laser leaving the view forgets
  the first press.
- **Keyboard Esc** (`vr_keyboard_core.ESC`, bottom row: ?123 Esc ← space → Next Hide): `("key",
  "Escape")` then steps aside.
- **The pad's "= abc"** (`vr_keypad_core.FORMULA`, `FORMULA_ROWS`: left of Enter, the same pad
  size), only when VR has its keyboard (`vr_keypad.keyboard_layer`: the Quest, and the PC since
  the merge with the VR round 4, which brought VR's keyboard to the PC): as the first key it types "=" (FreeCAD's bound value fields open their formula box on
  it), then `vr_keyboard.Layer.take(field, target)` hands the field over and the pad steps aside
  until the field is clicked again. The keyboard types into it until Enter, Esc or Hide, the field
  goes, or the laser clicks a window; a formula box the field opens (a `QDialog` child of the spin
  box) is typed into while it is open. Extrude's box beside its arrow takes the keys itself (it
  gets the focus); a sketch tool's read-only box gets them through the 3D view.
- **No 0.3 s hold on the Quest** (`vr_panels.MirrorPanel._activate`): see open point 1.
- **No Qt drags while the laser is the mouse** (`pointer.drags_work` / `drags_follow_vr`): before
  each press Appearance's and Material's lists switch dragging off on the Quest and while VR runs
  on a PC (on again after): a press and move only click.

Tests: unit `TapOrHold` (`test_vr_input.py`), `DoubleClicks` (`test_vr_pointer_core.py`),
`DoubleClickInTheView` and the Shift tests in `Buttons` (`test_vr_pointer.py`), `FormulaKey`
(`test_vr_keypad_core.py`), the Esc tests (`test_vr_keyboard_core.py`), `test_vr_buttons.py`,
`test_pointer_drags.py`; the GUI scenario `vr_controls` (PC VR, pretend headset: Shift-click adds a
face, a double-click opens a dimension's box, a B tap closes it and ends a constraint tool, no Esc in
View); Quest GUI steps G2 (`quest_mode_gui.py`: no hold, "= abc" then w i d t h / 2 makes
"=width/2", B's Esc cancels the dialog, no drag on either list, with a control that sees a drag when
drags are on); the Quest journey's QJ4b B step (`quest_journey_steps.qj4_esc`: B ends Sketch
Dimension) runs since this merge. `qj4_edit`, the laser double-click that edits a placed dimension,
waited (`WAITING_FOR`) until fix/fin-dim-edit: in Quest mode (VR the only screen) the laser on a
dimension's value lit nothing, because FreeCAD gives a dimension label (`SoDatumLabel`) a clickable
area only when the 3D view draws it (`GLRender` sizes the text; before that `generatePrimitives`
gives picking nothing: the journey's labels gave no shapes at all) and the 3D view never draws
there. Now, during a VR laser event in Quest mode (`sketch_mode.labels_unlit`), a double-click with
nothing of the sketch lit finds the dimension by where its text is
(`sketch_dimension_tool.dimension_at`, with the laser's camera still in place); the desktop, PC VR
and flat mode are as before (unit `test_dimension_double_click_quest.py`; the journey's QJ4b runs
to the end). Not covered: FreeCAD's
own formula box opened from a bound field (the code path is there; no GUI check yet), and the
selection box drawn in the VR room (the audit's W5 item asks for it too; not done here).

## 22. Cheap fixes for VR stutter and per-frame waste (finish audit, wave "vr-efficiency")

Four changes; the first three only in Quest mode, the fourth in VR's own code (the PC's VR too).

1. **Python's long-lived objects set aside from its garbage collector** (`quest_mode.set_aside`,
   `quest_mode_core.Freezes`; startup.md verifier: "GC pauses 58-124 ms"). Once the start has
   settled (after the source cache is emptied) Quest mode runs `gc.collect()` then `gc.freeze()`;
   the watch (once a second) does it again once a newly opened design has stayed open for a whole
   look and nothing is being opened or recomputed (`doc_epoch.busy`). After a design was closed it
   first runs `gc.unfreeze()`, so objects of the closed design that only the collector can free
   (loops of references) are not kept for good. One report line each
   (`Quest mode: N long-lived Python objects set aside ...`).
2. **The browser and the timeline rest while VR's X panel is closed** (efficiency/qt-ui.md E8-03,
   its verifier's safe way). `vr_windows.REST_WHILE_X_CLOSED` (a Quest hook, set by
   `quest_mode._x_panel_rests`): `XPanel.update` calls `browser_ui.rest(True)` /
   `timeline_ui.rest(True)` when it sees the panel closed and `rest(False)` when it opens, before it
   builds the mirrors (and when VR ends). While resting, `refresh()` and the polls do not read the
   design: they mark the rows / steps stale (`"force"` when a forced refresh was asked); the
   browser still runs `_follow_active` (Fusion's Active Component Visibility, `component_look`,
   seen in VR) on each change its poll sees, the timeline still hides itself for a design without
   history. Nothing `start()` installed is removed (doc_epoch, undo_fast, `ops.install_guard`, the
   undo watcher): `stop()` is not used. The selection is matched to the rows when they wake. Find
   in Browser / Find in Timeline read the design even while resting. A widget made while the panel
   is closed starts resting.
3. **The ViewCube held off** (`viewcube_ui.hold("quest", True)`, sweep-16 / E2-05): its 40 ms
   timer (camera follow) stops, no cube is made or shown. VR never shows it.
4. **VR keeps FreeCAD's wrappers** (memory.md E5-06, the Fission half; the FreeCAD core patch
   c96923a302 is for the C++ round). `vr_keyboard._main_window` and `vr_windows._main_window` use
   `fission180.main_window()`; `vr_keypad.view_widgets` keeps the view's viewer per view and
   `vr_pointer.Pointer.widget` per pointer, each asked again once shiboken says it is gone; the
   drawing widget is read from the kept viewer each time (Qt's own call: a replaced viewport is
   seen at once). `main_window()`, `vr_panels.alive` and the pointer's check no longer run an
   import statement per call (each passed PySide's Python import hook).

Measured in Quest mode with the pretend headset (real FreeCAD 1.1.4, pi5_case in front, X panel
closed; probe and runs in `.fission180-cache/quest-native/finish/vr-efficiency/`, `runs/base3`
before, `runs/new1` after; sandbox: 4 shared x86 cores, load 6-9):

| | before | after |
|-|-|-|
| a full `gc.collect()` after the start settled (5 samples) | 31-55 ms (median 33) | 0.4-5 ms (median 0.4) |
| ... after a design opened | 32-70 ms (median 44) | 0.0-0.2 ms |
| objects a full collection looks at | 165,388 | 1,586 (163,697 set aside) |
| glibc bytes in use, 2,000 idle frames | +929 kB (462 B a frame) | +28 kB (14 B a frame) |
| Python's traced bytes (tracemalloc), 2,000 idle frames | +85 kB (42 B a frame) | +38 kB (19 B a frame, mostly the test harness) |
| `Gui.getMainWindow()` calls per frame | 1.13 | 0.005 |
| browser / timeline reads, 5 changes of a box | 5 / 5 | 0 / 0 |
| browser / timeline reads, 8 s idle | 1 / 1 (the 5 s safety read) | 0 / 0 |
| ViewCube timer | 25 a second | stopped |
| a VR frame's work (`vr_view._frame`), median / p95 | 0.23 / 0.51 ms | 0.19 / 0.49 ms |

The setting aside itself took 36-107 ms once at start (one full collection, as Python would have
done anyway) and 0-1 ms after each design opened. Frame times are noisy here (shared cores); the
counts and bytes carry over to the Quest. On the PC the set-aside (1) would save the same
collection pauses; it is Quest-only for now (develop later). (2) and (3) are Quest-only by nature
(the PC's desktop shows the panels and the cube). (4) is VR code and also helps the PC's VR (the
number pad's look-up runs every frame there too).

Tests: `FreezesTest` (`test_quest_mode_core.py`), `SetAsideTest`, `LaunchTest`, the settle test
(`test_quest_mode_steps.py`), `ViewerKept` (`test_vr_efficiency.py`), `MainWindowKept`; GUI tests
P, Q, R, S in `quest_mode_gui.py` (N, O, P, Q on the fix branch, renamed in the merge with
experimental-vr, which has its own N and O; there all 123 checks passed; with the old code P fails
at once: the reads happen and there is no rest).
