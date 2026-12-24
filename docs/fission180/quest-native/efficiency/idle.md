# Idle: what Fission 180 does while nobody touches it (W7, E2-idle)

Wave 1 measurement and audit, 2026-12-14, branch `experimental-vr`. No source file was changed:
each finding says what to change; wave 2 makes the change with its test. Scripts, raw results and
logs: `.fission180-cache/quest-native/E2-idle/` (not committed; "How it was measured" below).

## In plain words (for Luca)

Left alone, a program should do nothing: no work, no drawing, the processor asleep. On the Quest
this matters three times over: battery, heat (a warm headset slows itself down), and the frame
budget (whatever Fission's main thread does between two VR frames is time the frame cannot
have). Today Fission 180, untouched for a minute, is never quiet. Biggest saving on the Quest
first:

1. **Coin's clock ticks 25 times a second, and FreeCAD's way of waiting for the next tick spins**
   (E2-01). Nothing in FreeCAD or Fission uses that clock (0 listeners, checked while running).
   It is 96% of all idle work in stock FreeCAD (18.4 of 19.1 ms of CPU per second) and 37% in
   Fission (11.7 of 31.7), plus 37 wake-ups a second. A small FreeCAD patch removes it.
2. **Fission's own polling timers**: nine timers wake Fission 44 times a second together, to look
   whether something changed. Stopped in a running Fission they freed 18.5 ms of CPU per second
   (58% of all idle work) and 29 wake-ups a second. The biggest: the Tasks-panel check every
   150 ms, which searches the main window's ~1,300 widgets each time (E2-02); the browser and
   the timeline re-reading the whole design "just in case" every 5 seconds, 35 ms each time on a
   40-body design: a hitch, in VR three dropped frames (E2-04); the ViewCube and several other parts
   reading the camera up to 25 times a second although it only moves when someone moves it
   (E2-05).
3. **Neon Lights' animated Home page costs a quarter of a core** (249 ms of CPU per second here,
   89 of them in Fission's own thread, the rest putting the picture on the screen) whenever Home
   is in front (E2-03). Only in Neon Lights, but then it is the biggest cost of all.
4. **An open command dialog with a handle or a plane picker (Box, Extrude, Revolve, Hole, Move,
   Fillet, Pattern, Thread, ...) makes the 3D view redraw itself non-stop, as fast as it can,
   while you only look at it** (E2-06). Measured with the Box dialog open on a 40-body design:
   793 ms of processor time every second (80% of one core) and 923 wake-ups a second, against
   40 ms and 73 with the same design and no dialog. The cause is a one-word typo in Coin (the 3D
   library; still in Coin 4.0.9, the version planned for the Quest) that our "draw on top" node
   triggers; a one-line change in Fission stops it (measured: 18 redraws a second -> 0.25). On
   the PC (and PC VR) this is by far the largest idle cost found. On the Quest it should not
   run, because nothing paints the desktop 3D view there and the VR pass already sets that node
   so the typo does not fire; to confirm on the headset.
5. Smaller: FreeCAD's Python console looks for output 10 times a second (E2-07); one event
   filter (two in Neon Lights, three with a dialog open) runs Python for every single event of the
   program (E2-08); the ribbon re-scans every object of the design every 2.1 s (E2-09); Home lists
   the recovery folder every 3 s even when a design is in front (E2-10); with "Allow AI apps" on,
   and after the AI panel was opened once, two more timers wake 20 times a second each (E2-11).

All of it switched off inside a running Fission 180 (design open, dark look): idle CPU fell from
31.7 to 0.6 ms per second (-98%), system calls from 355 to 12 a second, wake-ups from 76 to 10 a
second, and the last 10 are FreeCAD's Python console. Every fix keeps what the person sees and
does exactly as it is (Fusion parity untouched): the work happens when something changes instead
of asking every few milliseconds whether it did.

Not measured here: the Quest itself. This is a 4-core x86 sandbox shared with other agents'
builds, with software OpenGL. Counts (wake-ups, timer fires, events, redraws, Python calls) are
the same on the headset; times will be larger there (Python on a phone-class ARM core is slower
than on this x86 core; by how much is a guess until Fission runs on the headset).

## How it was measured

Real FreeCAD 1.1.4 (`.fission180-cache/freecad/squashfs-root`, the AppImage the tests use) with
Fission 180 from this checkout linked in as a user module (as `tools/fission180/run_tests.sh`
does), under Xvfb with `tools/fission180/gui_env.sh`'s screen, fonts and Mesa llvmpipe, a
throw-away profile per run, `FISSION180_NO_INTERNET=1` (as the tests). In
`.fission180-cache/quest-native/E2-idle/`:

- `probe_mod/` (`Init.py`, `e2_early.py`): a measurement-only module in the throw-away profile,
  loaded before any `InitGui.py`. It wraps `QTimer.start`, `QTimer.singleShot`,
  `QObject.startTimer`, `QObject.installEventFilter` / `removeEventFilter`,
  `QFileSystemWatcher.addPath(s)` (records, then calls the original with the same arguments) and
  adds a `sys.audit` hook (file opens, `os.listdir` / `scandir`, sockets, `subprocess`) that
  counts only during window C.
- `idle_probe.py`: FreeCAD runs it as the GUI scenarios' launcher runs a scenario. Per phase it
  sets a state, waits 15-20 s, then:
  - **A** (60 s as three 20 s slices; 45 s in F2 and A1): nothing installed; CPU time and
    voluntary context switches (= wake-ups) of every thread from `/proc/self/task/*/schedstat`
    and `status`.
  - **B** (30 s; 20 s in F2 / A1): `strace -f` on every thread: every system call and path.
  - **C** (60 s; 45 s in F2 / A1): an app-wide counting event filter (every event Qt delivers,
    by type and receiver; for a timer its interval, owner and the Python line that started it),
    `sys.setprofile` (every entry into Python from Qt, with its call count and time), Python
    garbage collections, the audit hook, the list of live Python timers.
  - Extra phases: `bench-*` (each idle handler called in a loop, uninstrumented: median of 5 x N
    calls, with min-max), `filters` (3,000 events of each type to a hidden widget, 7 repetitions,
    with and without Fission's app-wide filters), `interaction` (240 real pointer moves over the
    3D view), `paint-attrib*` (each timer stopped for 4 s in turn while counting 3D-view paints,
    then two fixes tried live), `x-*` (A/B in the running process, cumulative: Coin's realTime
    off, then Fission's repeating timers stopped, then Fission's app-wide filters removed).
- `gdb/`: the gdb scripts that found who keeps Coin busy (`timer.gdb`, `delay2.gdb`, `dis.py`).
- Runs: `F1` (dark look: Home, empty design, FreeCAD's AssemblyExample), `F1b` (dark look:
  Fission fixture `pattern_bodies_v1.FCStd`, the Simulation, Manufacture and Animation
  workspaces and back, interaction, filters, bench, experiments), `F2` (Home, a 40-body design
  of 440 objects made by the probe, a sketch open for edit, the Box dialog open, paint
  attribution), `N1` (Neon Lights, preset "v"), `S1` (stock FreeCAD 1.1.4, no Fission), `A1`
  ("Allow AI apps" on, AI panel opened and closed). F1 was stopped by mistake (mine) after its
  third phase; F1b ran the rest of its plan from a fresh start. Results `out/<run>.json`
  (`summarize.py <run> [--full]` prints them), strace logs `out/<run>-<phase>-strace.txt`
  (`strace_summary.py`).

Times are kernel CPU time (`schedstat`) as milliseconds of CPU per second of wall time
(10 ms/s = 1% of one core) with the three slices' range. The machine ran other agents' builds
all the time (load 3-4 on 4 cores): counts are exact, times noisy. The profiler (window C) makes
Python slower; its times only split totals measured without it (window A and the experiments).
"Hot loop" times (bench) are a lower bound: in place, after a sleep, the same code runs with cold
caches; the A/B experiments are the real totals.

## The numbers, state by state

Window A (no instrument) unless marked C. RSS is shown for context only (memory is another
agent's area).

| State | CPU ms/s (slices) | Wake-ups/s | Syscalls/s (B) | Timer fires/s (C) | 3D paints/s (C) | Fission Python calls/s (C) | RSS MiB |
|-|-|-|-|-|-|-|-|
| Stock FreeCAD 1.1.4, Start page (S1) | 20.2 (19.6-20.5) | 53 | 810 | 466 | 0 | - | 610 |
| Stock FreeCAD, PartDesignExample (S1) | 19.1 (18.8-19.4) | 48 | 494 | 411 | 0 | - | 654 |
| Stock, same, Coin realTime off (S1, x) | 0.7 (0.7-0.8) | 10 | 11 | 10 | 0 | - | 686 |
| Fission, Home, no design (F1) | 29.5 (27.7-30.9) | 75 | 296 | 291 | 0 | 1,162 | 674 |
| Fission, Home (F2, second run) | 27.4 (27.0-27.7) | 74 | 330 | 341 | 0 | | 663 |
| Fission, empty design (F1) | 33.8 (33.5-34.0) | 76 | 343 | 311 | 0 | 2,437 | 719 |
| Fission, AssemblyExample, 54 objects (F1) | 34.7 (33.6-35.4) | 77 | 307 | 271 | 0 | | 798 |
| Fission, pattern_bodies_v1, 47 objects (F1b) | 30.6 (30.2-30.8) | 77 | 388 | 321 | 0 | 2,772 | 749 |
| Fission, 40 bodies / 440 objects (F2) | 39.6 (38.6-40.6) | 73 | 311 | 302 | 0 | 6,062 | 807 |
| Fission, sketch open for edit (F2) | 44.6 (43.8-45.1) | 71 | 368 | 278 | 0 | 6,360 | 828 |
| **Fission, Box dialog open (F2)** | **793.4 (752.7-821.6)** | **923** | 2,027 | 71 | **19.6** | 7,028 | |
| Fission, Simulation workspace (F1b) | 33.8 (30.2-36.5) | 76 | 198 | 326 | 0 | | |
| Fission, Manufacture workspace (F1b) | 34.1 (33.4-34.9) | 73 | 267 | 351 | 0 | | |
| Fission, Animation workspace (F1b) | 31.7 (30.6-32.8) | 75 | 360 | 297 | 0 | | |
| Fission, back in Design (F1b) | 31.7 (30.3-33.2) | 76 | 355 | 278 | 0 | | 612 |
| ... + Coin realTime off (F1b, x) | 20.0 (18.9-21.0) | 39 | 46 | 55 | 0 | | |
| ... + Fission's 9 repeating timers stopped | 1.5 (1.5-1.6) | 10 | 11 | 10 | 0 | | |
| ... + Fission's app-wide filter removed | 0.6 (0.6-0.6) | 10 | 12 | 10 | 0 | | |
| AI apps allowed, part design (A1) | 31.4 (30.7-31.9) | 82 | 334 | 291 | 0 | | 637 |
| ... AI panel opened once, then closed (A1) | 32.7 (31.4-35.0) | 84 | 361 | 338 | 0 | 3,201 | |
| **Neon Lights, Home (N1)** | **249.4 (240.1-255.2)** | **427** | 1,265 | 129 | 0 (261 widget paints/s) | 4,301 | 715 |
| Neon Lights, part design (N1) | 36.5 (33.2-41.6) | 78 | 308 | 229 | 0 | | 788 |
| ... + Coin realTime off (N1, x) | 27.2 (24.7-31.2) | 42 | 60 | 55 | 0 | | |
| ... + Fission's 9 repeating timers stopped | 4.7 (1.9-10.0) | 13 | 29 | 10 | 0 | | |
| ... + Fission's 2 app-wide filters removed | 3.3 (0.6-8.5) | 13 | 11 | 10 | 0 | | |

Wake-ups add up: in the Home state the main thread woke 75 times a second, and the timers that
fire there are Coin's realTime (25/s), the ViewCube (25/s), the Python console (10/s), the
Tasks-panel check (6.7/s), the grid (4/s), the browser (2/s), the base-feature bar (2/s), the
ribbon (1.43/s), simulation results (0.33/s) and Home's banner (0.33/s): 77/s. Every thread but
the main one sleeps at idle (0-2 wake-ups/s), except in the redraw loop (llvmpipe) and in Neon
Home (llvmpipe and Qt's pooled threads).

## Findings, largest saving on the Quest first

### E2-01 Coin's realTime clock ticks 25 times a second and FreeCAD's sensor manager spins waiting for it (FreeCAD core)

- **When**: always (startup to quit), every state, also in stock FreeCAD.
- **Evidence**: one C++ `QTimer` (one object per run, e.g. `obj@559c2940b610` in F1b)
  fires at 39 ms (25/s), 1 ms (~10/s), 2 ms (~3/s) and 0 ms (139-414/s at idle, the busier the
  main thread the fewer): Quarter's `SensorManager::timerqueuetimer`. gdb (`gdb/timer.gdb`): the only
  timer sensor that triggers is `SoDBP::updateRealTimeFieldCB` (40 of 40). FreeCAD sets it to
  25 Hz (`src/Gui/Quarter/SensorManager.cpp:71`, `SoDB::setRealTimeInterval(1.0 / 25.0)`); Coin
  schedules it whether or not anything listens (Coin `src/misc/SoDB.cpp:432-444` at v4.0.3, with
  its own FIXME saying so). The spin: `sensorQueueChanged()` re-arms the timer with
  `interval.getMsecValue()` (`SensorManager.cpp:114-123`), which truncates (Coin `SbTime.cpp:332`):
  a sensor due in 0.9 ms re-arms a 0 ms timer, again and again, until it is due; the timer is a
  coarse timer that may fire early, so this happens on most ticks. Listeners of `realTime` while
  running: 0 in every run (`x-realtime-off`, `paint-attrib`: `getForwardConnections`), and no
  `realTime`, `SoElapsedTime`, `SoTimeCounter`, `SoRotor`, `SoBlinker`, `SoShuttle`,
  `SoPendulum` in FreeCAD's `src/` or Fission's code (grep, 0 hits).
- **Measured A/B** (`SoDB.setRealTimeInterval(0)` live): Fission dark look 31.7 -> 20.0 ms/s,
  76 -> 39 wake-ups/s, 355 -> 46 syscalls/s (F1b); Neon 36.5 -> 27.2 ms/s, 78 -> 42 (N1); stock
  FreeCAD 19.1 -> 0.7 ms/s, 48 -> 10 wake-ups/s, 494 -> 11 syscalls/s (S1). No paint, no visible
  change.
- **Fix** (FreeCAD core patch, `FISSION180:` comment and a `docs/fission180/core-patches.md`
  entry): in `SensorManager.cpp` (1) round the timer-queue interval up, not down
  (`int(std::ceil(interval.getValue() * 1000.0))`) and make `timerqueuetimer` a
  `Qt::PreciseTimer`, which ends the spin for every Coin timer sensor (a sensor fires at most
  1 ms late); (2) replace the 25 Hz `setRealTimeInterval` with `SoDB::enableRealTimeSensor(FALSE)`
  and switch it on only for a scene that connects something to `realTime` (none today).
- **Saving**: 11.7 ms/s CPU and 37 wake-ups/s in Fission at idle (37% of its idle CPU), 18.4 ms/s
  and 38 wake-ups/s in stock FreeCAD; also removes ~200 Python filter calls a second (each timer
  event passes E2-08's app-wide filter).
- **Risk**: (1) none visible; (2) a future engine on `realTime` would not animate until the
  sensor is switched on: a check in the patch's test.
- **Test**: GUI test counting this timer's fires over a test-driven number of event-loop passes
  (0 when nothing is scheduled); a pivy unit test that an `SoTimerSensor` still fires (Coin's
  timers still work); stock FreeCAD's own tests; golden models and scenarios unchanged.
- **Verification (2026-12-14): CONFIRMED on the desktop; REFUTED as the Quest's biggest saving
  (with VR presenting it saves no wake-ups and no measurable CPU); fix part (2) is not
  behaviour-identical as written.** Code as cited (`SensorManager.cpp:71`, `:110-123`; the
  `timerEpsilon` of 1/5000 s, `:69`, `:116-117`, also re-arms a 0 ms timer); Coin 4.0.9 truncates
  the same way (`.fission180-cache/android/src/coin-gl4es/coin/src/base/SbTime.cpp:332-335`);
  the F1b A/B reproduces from `out/F1b.json` (every fire of the Quarter timer `obj@559c2940b610`
  gone, 30.6-31.7 -> 20.0 ms/s, 76 -> 39 wake-ups/s). On the Quest, VR presents all the time
  (quest_mode). The verifier measured that state (runs V1, V2 below: real FreeCAD + Fission, the
  tests' pretend headset paced at 72 Hz like `xrWaitFrame`, nothing drawn): the spin does not
  happen (the Quarter timer fires only at 39 ms, 17.9-18.0/s; no 0 / 1 / 2 ms fires), and an
  ABAB of realTime on/off (V2, six 30 s windows) gave on 96.0 / 110.8 / 102.9 ms/s, off 95.7 /
  102.0 / 106.7 ms/s (spread within a window up to 17 ms/s), wake-ups 72.6-75.2 on, 72.9-73.0 off:
  no difference above the noise, and none in wake-ups (every timer's fire falls inside a frame
  wake-up: 73/s = 72 frames + 1). So on the headset E2-01 is worth only the 18 timer events/s
  and their app-filter calls (E2-08), not 11.7 ms/s and 37 wake-ups/s; it matters for the
  desktop and for the Quest's headset-off state (E2-15). Part (1) (round up + `PreciseTimer`)
  is safe. Part (2) is not identical: `realTime` is read by Coin features FreeCAD can load.
  `SoTrackballDragger` takes its clock from realTime's value (Coin
  `src/draggers/SoTrackballDragger.cpp:169-179`; FreeCAD's Mesh workbench uses one,
  `src/Mod/Mesh/Gui/ViewProviderTransformDemolding.cpp:58`), and VRML `TimeSensor` /
  `TouchSensor` / `ProximitySensor` / `VisibilitySensor`, `SoElapsedTime`, `SoTimeCounter`,
  `SoOneShot`, `SoRotor` connect to it (Coin `src/vrml97/TimeSensor.cpp:292`, `src/engines/`,
  `src/nodes/SoRotor.cpp`); FreeCAD opens such scenes (`App::VRMLObject`,
  `src/App/Application.cpp:2105`; Inventor / VRML import). "0 listeners" was checked with
  `getForwardConnections`, which counts field connections, not sensors attached to the field.
  Do part (1) everywhere; do part (2) only with a defined switch-on (after any VRML / Inventor
  scene is loaded, and while a trackball dragger exists) and the trackball's clock kept fresh.
  Switching it off for the Quest alone is not obviously safe either: MeshGui ships in the Quest
  build (`quest-native/freecad-modules.md:77`), and with VR presenting the gain is ~0 anyway.

### E2-02 The Tasks-panel check searches the whole window every 150 ms

- **When**: always while Fission's interface is on (`shell._empty_panel_on`,
  `fission180/shell.py:818-831`, `EMPTY_PANEL_MS = 150` at `:663`).
- **Evidence**: 6.67 fires/s in every state. Each call (`shell.py:797-815`) does
  `main.findChildren(QTabWidget, "OverlayRight")` (a walk of the main window's whole widget tree,
  1,250-1,700 widgets: `QApplication.allWidgets()` 1,252-1,689 in these runs), then two more
  `findChildren(QWidget)` over the right panel (`_panel_shows_something`, `_empty_parts`),
  wrapping every found widget as a Python object. Hot loop: 285-380 us at Home, 312-587 us with a
  design (bench-home, bench-part, bench-big). In place (profiler on): 9.3-16.4 ms/s, the largest
  single Python cost at idle in every Fission state: about 40% of the nine timers' in-place
  total (11.8 of 29.8 ms/s, F1b ws-design), i.e. roughly 7 of the 18.5 ms/s that stopping all
  nine saved (E2-04, E2-05, E2-09, E2-10, E2-13 share the rest).
- **Fix**: event-driven, same result: keep the overlay widget (found once, again only if it was
  destroyed: `shiboken6.isValid`), and recompute the "empty" flag and the watched empty parts
  only when the panel's content can have changed: a dialog opened or closed (`Gui.Control`, which
  Fission's `taskui` already wraps), or a `ChildAdded` / `ChildRemoved` / `Show` / `Hide` /
  `LayoutRequest` event from the overlay or its task view (one event filter on those two widgets,
  not on the application), coalesced into one `singleShot(0)`.
- **Saving**: ~2-10 ms/s CPU (hot-loop to in-place range) and 6.7 wake-ups/s at idle; on the
  Quest also a 0.3-0.6 ms main-thread stall (x86 hot) every 150 ms between VR frames.
- **Risk**: medium: a missed change would leave the panel letting clicks through (or not). The
  existing scenarios that click through the empty Tasks panel and into dialogs cover it.
- **Test**: the existing panel scenarios (clicks through an empty panel reach the 3D view; clicks
  on a dialog's empty part go on to the view; FreeCAD's task watchers) plus a count test: no
  `findChildren` on the main window while idle (wrap it in the test).
- **Verification (2026-12-14): CONFIRMED (cost); the event-driven fix as worded would miss
  changes.** Code as cited (`shell.py:663`, `:668-697`, `:797-815`, `:818-831`); F1b shows
  6.53-6.67 fires/s and 10.0-10.5 ms/s in place in every state, and the verifier's VR-on run
  (V1, below) the same 6.67/s, 10.8-11.9 ms/s. What the proposed events do not see: FreeCAD
  shows and hides the task-watcher boxes on the content widgets themselves
  (`src/Gui/TaskView/TaskView.cpp:731-772`, `it2->show()` / `it2->hide()`, also 100 ms after a
  document is activated, `:493`). Those are grandchildren of the TaskView (inside its scroll
  area), so no ChildAdded / Show / Hide / LayoutRequest reaches the overlay or the TaskView, and
  `_panel_shows_something` also depends on `height() > 2` (a box collapsing). A first step that
  keeps behaviour exactly: keep the overlay and the TaskView once found (find again only when
  `shiboken6.isValid` fails). That removes the walk of the main window's widget tree
  (`QApplication.allWidgets()` 1,285-1,326 in F1b and V1), the biggest part of each call, and
  keeps the 150 ms check. Go event-driven only with filters on the
  watcher content widgets as well (installed from ChildAdded of the TaskView's scroll-area
  widget), and test it with a selection that shows a watcher box (no dialog open).

### E2-03 Neon Lights' animated Home page: a quarter of a core while Home is in front

- **When**: idle with Neon Lights on (opt-in look; `HomeAnimation` defaults to on,
  `neon_settings.py:33`) and Home in front.
- **Evidence**: N1 `home`: 249.4 ms/s (240.1-255.2): main thread 89 ms/s, llvmpipe 158 ms/s
  (composing the window: a window holding a `QOpenGLWidget` is composed with OpenGL, so every
  repaint redraws the whole window), Qt's pooled threads 148 wake-ups/s; 427 wake-ups/s in all.
  Window C: `neon_home` timer at 84 ms (11.9/s), 261 widget paints/s: the backdrop and the page
  11.5/s each, then the Home rows, labels, lines and the resize grip 18-23/s each (they are
  see-through over the backdrop, so each frame repaints them too), and Neon's overlay layer
  (`neon_effects.py:838 paintEvent`) once per frame (49.6 ms/s with the profiler on). The same
  session with a design in front: 36.5 ms/s (the animation stops: `neon_home.py:125-147`).
- **Fix** (needs Luca's choice; it is Fission's own look, not a Fusion behaviour): (a) pause the
  backdrop after N seconds without input and resume it on the next input (no visible change while
  someone uses Home); (b) on the Quest draw the Home backdrop only when the Home panel is being
  looked at; (c) keep the animation but give the see-through Home list an opaque cached
  background picture under the moving strips so each frame repaints only the strips (today each
  frame repaints 5 child widgets as well). (a) alone removes the cost after the timeout.
- **Saving**: up to ~245 ms/s CPU and the per-frame window composition (GPU on a real device),
  ~410 wake-ups/s, while Home is in front with Neon on. On the Quest, every repaint of a widget
  shown in VR is also a texture upload (`vr_panels`).
- **Risk**: low for (a)/(b) (only after no input); (c) needs the Neon look-compare tests.
- **Test**: N1-style scenario in Neon: Home in front, no input; after the pause time the
  backdrop's `frames` counter (`neon_home.py:117`, already kept for tests) stops growing; any
  key or move resumes it; `look_compare` of Home unchanged while running.
- **Verification (2026-12-14): CONFIRMED on the desktop; REFUTED as a Quest saving (~0 there).**
  The N1 numbers reproduce from `out/N1.json` (`summarize.py N1`: 249.4 ms/s, llvmpipe 158.5,
  main 89.1, 261.4 paints/s, `neon_home.py:157` 11.91 fires/s). But the animation already stops
  whenever the window is not the active one (`neon_home.py:135-136`, "the window is not active"),
  and on the Quest no window is ever active: quest_mode puts every top-level window off the
  screen (WA_DontShowOnScreen) and documents that none ever becomes active
  (`quest_mode.py:198-205`). So on the headset the backdrop does not run and there is no
  per-repaint texture upload to save. This is a desktop (and PC VR) cost; rank it with those.
  The fixes and their risks stand as written for the desktop.

### E2-04 The browser and the timeline re-read the whole design every 5 s, and poll twice a second when nothing changed

- **When**: idle with a design open; cost grows with the design (per design open).
- **Evidence**: `doc_epoch.SAFETY = 5.0` (`fission180/doc_epoch.py:23`): a poll re-reads the
  design at least every 5 s "in case something changed without a signal". Hot loop, full read:
  browser 3.0 ms and timeline 1.2 ms (47 objects, bench-part); browser 23.5 ms (21.9-26.3) and
  timeline 11.2 ms (11.1-12.9) on the 40-body, 440-object design (bench-big): a 35 ms main-thread
  stall every 5 s on this x86 core (three VR frames at 90 Hz). In between, the browser's poll
  (`browser_ui.py:1477-1494`) calls `_sync_selection()` on every tick although its selection
  observer already does that on every selection change: 141 us (47 objects) and 371 us (440
  objects) per tick, 2/s; the timeline's 27-30 us, 2.5/s. In place (profiler on): browser
  4.3-14.2 ms/s, timeline 0.9-8.9 ms/s; Python calls per browser tick 146 (47 objects) and 1,009
  (440 objects); Fission's Python calls per second at idle rose from 2,772 to 6,062 with the big
  design.
- **Fix**: (1) Find what can change without a signal (the reason for SAFETY), add a signal for
  it to `doc_epoch.bump`, then drop the 5 s re-read (or move it to the moment the window is
  activated). (2) Make both panels event-driven: `doc_epoch.bump` schedules one coalesced
  `singleShot(0)` refresh instead of 400 / 500 ms polls; the browser's selection is synced by
  its observer only.
- **Saving**: on the 440-object design ~7 ms/s (hot) of periodic reads plus 0.8 ms/s of no-change
  polls and 4.5 wake-ups/s; the 35 ms hitch every 5 s goes. Grows with design size (doc_epoch's
  own notes: 55 + 30 ms per read at 160 objects in October).
- **Risk**: medium: a change that sends no signal would not show until the next one. Needs the
  list of what SAFETY catches (an audit, then tests for each).
- **Test**: unit tests of `doc_epoch.Gate` without SAFETY; scenario: change a property through a
  path that has no document signal (each one found) and check the browser / timeline follow;
  count test: no `BrowserWidget.refresh` while idle 60 test-driven event-loop passes.
- **Verification (2026-12-14): CONFIRMED, with three corrections.** Code as cited
  (`doc_epoch.py:23`, `:46-55`; `browser_ui.py:1477-1494`; `timeline_ui.py:801-814`); bench
  numbers reproduce from `out/F1b.json` / `out/F2.json`. (1) The "35 ms stall" is two stalls:
  the browser (500 ms timer) and the timeline (400 ms timer) each keep their own `Gate`, so their
  5 s re-reads land on different ticks: ~23.5 ms and ~11.2 ms (x86, 440 objects), each longer
  than a 90 Hz frame (11.1 ms), about 2 + 1 frames lost per 5 s. (2) "Move the re-read to window
  activation" does not exist on the Quest (no window is ever active there, `quest_mode.py:198-205`),
  so on the headset the audit route is the only one. (3) The audit must include view-provider
  changes: the Gui observer deliberately has no `slotChangedObject` (`doc_epoch.py:83-86`), so a
  view-provider-only property shown in a panel is caught today only by SAFETY. Dropping the
  per-tick `_sync_selection()` looks safe: the observer syncs 30 ms after each selection change
  (`browser_ui.py:1414`) and every refresh syncs after its rebuild (`:1511`), but that needs the
  test, since `_sync_selection` returns early while `_building` / `_syncing` (`:1787`).

### E2-05 Camera polls everywhere (ViewCube 25/s, grid 4/s, squares, glyphs, handles) where one camera-change notice would do

- **When**: always with a 3D view (ViewCube, grid), plus in the workspaces and dialogs.
- **Evidence**: ViewCube `_tick` every 40 ms (`viewcube_ui.py:50`, `:906-926`, `:949-958`):
  25 fires/s, 33 Python calls each with a design, 8 us hot (bench), 2.5-3.6 ms/s in place.
  Layout grid `_tick` every 250 ms (`grid_ui.py:328-366`): 77 Python calls, 183-249 us hot,
  2.3-5.8 ms/s in place. Sketch origin squares `_follow_zoom` every 250 ms while shown
  (`sketch_ui.py:176-179`, `:277`), simulation glyphs `follow_zoom` in a 500 ms tick
  (`simulation_ui.py:507-548`: 309 Python calls a tick), animation `_watch_camera` in a 150 ms
  tick (`animation_ui.py:850-889`: 135 Python calls a tick), every handle's 30 ms poll while a
  dialog is open (`taskui.py:1295`, `:1383`, `primitives_ui.py:256`, `extrude_ui.py:159`,
  `move_ui.py:74`, `hole_ui.py:70`, `revolve_ui.py:168`, `handles3d.py:255`), the sketch's
  right-angle marks every 120 ms (`sketch_right_angles.py:37`).
- **Fix**: one module (e.g. `camera_watch.py`) with one `SoFieldSensor` per view on the camera's
  `position`, `orientation`, `height` / `heightAngle`, `focalDistance` (re-attached when FreeCAD
  swaps the camera node; pivy sensors are created in Python but their callback only posts a
  coalesced `QTimer.singleShot(0)`, so no Python runs inside Coin's notification) plus the
  view's resize; subscribers (cube sync, grid, squares, glyphs, handles' zoom follow) run only
  when the camera or size changed. The handle polls keep their per-move path
  (`taskui.poll_on_move`) and drop the 30 ms timer.
- **Saving**: at idle with a design 29 wake-ups/s (25 + 4) and ~5-9 ms/s in place; in dialogs
  33 more wake-ups/s per handle; in Simulation / Animation 2-6.7 more.
- **Risk**: medium: a camera change that does not touch those fields (a view swap) must still
  reach the subscribers (re-attach on view activation). The handle and ViewCube scenarios cover it.
- **Test**: scenarios that orbit, zoom (wheel and Fit All animation), switch perspective /
  orthographic and check the cube, grid and handle sizes follow; count test: no Python call from
  these modules over 60 idle event-loop passes.
- **Verification (2026-12-14): CONFIRMED (cost); the fix as worded drops duties these polls also
  do.** Timers and intervals as cited (`viewcube_ui.py:50`, `:949-958`; `grid_ui.py:326-336`;
  `sketch_ui.py:177`; `POLL_MS = 30` at `taskui.py:1295`, `primitives_ui.py:256`,
  `extrude_ui.py:159`, `move_ui.py:74`, `hole_ui.py:70`, `revolve_ui.py:168`, `handles3d.py:255`;
  `sketch_right_angles.py:37`), same rates in V1 with VR presenting (ViewCube 25.0/s, grid
  4.0/s). Not camera work, so not covered by a camera notice: (a) the ViewCube tick also gives a
  newly active view its cube and shows / hides it (`viewcube_ui.py:915-921`); (b) the grid's
  signature includes the ReferenceNumbers setting and sketch editing (`grid_ui.py:355-362`);
  (c) a handle's 30 ms `_poll` (`taskui.py:1470-1501`) also ends a drag whose release FreeCAD never
  passed on (`drag_guard.guard_coin_dragger`, documented "for Coin draggers polled by a timer",
  `drag_guard.py:114-124`), reports dragged values, clears the hover light, and follows the VR
  laser's hover (`pointer.recent`). With `poll_on_move` only, a release outside the window leaves
  the drag active and the hover lit until the next move over the view. The camera notice is
  right for the zoom-follow part; keep a handle poll (or hook Leave, the app's mouse release
  and the value box) for the rest. On the Quest the ViewCube is a desktop overlay of a view that
  is never seen; see "Missed" below.

### E2-06 Any dialog with a handle makes the 3D view redraw non-stop (Coin bug x `handle_look.on_top`)

- **When**: idle while a command dialog that shows an on-top handle or the plane-picking squares
  is open (the person reads the dialog, thinks, looks at the part). 18 modules call
  `handle_look.top_root` / `on_top` directly (`grep top_root(\|on_top(`): `taskui`, `handles3d`,
  `primitives_ui`, `sketch_ui` (the origin squares of Create Sketch and Box), `hole_ui`,
  `move_ui`, `pattern_ui`, `thread_ui`, `draft_ui`, `revolve_ui`, `extrude_ui`, `curve_pick`,
  `com_ui`, `interference_ui`, `sketch3d_ui`, `sketch_move_handles`, `sketch_pattern_tool`,
  `sketch_value_arrow`. Through `taskui.ArrowDragger` (`taskui.py:1279`, root at `:1332`) the
  distance arrows of Extrude, Press Pull, Hole, Fillet, Pattern, Thread, Rib, Emboss, Decal,
  Insert, Surface, the plastic features, Flange, joint limits and simulation results use it too;
  through `handles3d._Handle` (`handles3d.py:249-271`) Construct, Section Analysis, Mesh Cut,
  mesh editing and Emboss.
- **Evidence**: F2 `dialog-box` (40-body design, `Fission180_Box` run, nothing touched): window A
  793.4 ms/s (752.7-821.6), of which llvmpipe 630 ms/s and main thread 162 ms/s; 923 wake-ups/s;
  window C: 19.6 paints/s of the 3D view's `QOpenGLWidget`, each with an `UpdateRequest` of the
  main window and 9 Python view filters. Same design without the dialog (`big-design`): 39.6
  ms/s, 73 wake-ups/s, 0 paints. Stopping each timer in turn did not stop the paints (15-23/s
  with any one stopped, `paint-attrib2`). gdb (`gdb/delay2.gdb`, log `gdb/delay-box.txt`):
  53 of 60 delay-sensor schedules come from
  `SoDepthBuffer::GLRender <- ... <- View3DInventorViewer::renderScene <- QuarterWidget::paintEvent`
  through `SoField::valueChanged`; disassembly (`gdb/dis.py`) shows the call is
  `SoSFVec2f::setValue`. Coin's source, `src/nodes/SoDepthBuffer.cpp` lines 212-214 at tag
  v4.0.3 (raw.githubusercontent.com/coin3d/coin/v4.0.3/...): `if (this->range.isIgnored()) {
  range = SoDepthBufferElement::getRange(state); }` assigns to the **field** `range` instead of
  the local `depthrange`: every render of a node whose `range` is ignored changes a field,
  which notifies the scene, which schedules the next redraw. Same code in v4.0.4 to v4.0.9
  (checked each tag); fixed on Coin's master. Fission's `handle_look.on_top()`
  (`fission180/handle_look.py:197-204`) ignores all four fields including `range`, so every
  handle root carries such a node.
- **Fix tried live** (`paint-attrib2`): with the on-top node's `range` no longer ignored,
  0.25 paints/s; with the field still ignored but `enableNotify(False)` on the node, 0.25
  paints/s (from 18.2).
- **Fix**: in `handle_look.on_top()` add `band.enableNotify(False)` after creating the node. Its
  fields are changed only by Coin's bug and by `vr_scene` (which already turns notification off
  around its own changes and restores the previous state, `vr_scene.py:645-651`, `:709-716`), so
  nothing that should notify is lost. Also, for the Android build (W2 builds Coin): patch Coin's
  `SoDepthBuffer::GLRender` as on master (`SbVec2f depthrange = this->range.isIgnored() ?
  SoDepthBufferElement::getRange(state) : this->range.getValue();`), which also fixes the same
  loop for any other ignored-range node.
- **Saving**: about 750 ms/s of CPU here (0.75 of a core) and ~850 wake-ups/s for as long as
  such a dialog is open, plus the whole GPU cost of a full redraw at the display's refresh rate
  on a real GPU. That is on Windows and Linux, PC VR included (the desktop view keeps redrawing
  next to the VR frames). On the Quest (VR only) it should not run: nothing paints the desktop 3D
  view there, and the VR pass un-ignores the fields of every on-top node it finds while it draws
  (`vr_scene.py:523-526`, `:644-651`), so the typo does not fire inside VR frames. Not checked on
  a headset (W4): a handle made between two of VR's searches for these nodes would still fire it
  once per VR frame (a notification up through every separator above it, losing their render
  caches). Ranked sixth for the Quest for that reason; for the desktop builds it is first.
- **Risk**: low. The node does nothing on the desktop (all fields ignored); VR's on-top pass sets
  its fields with notification already off.
- **Test**: GUI scenario: open Box (and Extrude with its arrow), let the app settle, then count
  `Paint` events on the 3D view's `QOpenGLWidget` over a fixed number of event-loop passes driven
  by the test (no clock): must be 0 (today: one per pass). Unit test (pivy, headless):
  `handle_look.on_top(coin).isNotifyEnabled()` is False. `xr_check.sh` for the VR on-top pass.
- **Verification (2026-12-14): CONFIRMED, reproduced independently; the risk is not "low/none"
  as written: add one line to keep caching as it is today.** Reproduced outside FreeCAD with the
  AppImage's Coin 4.0.3 + pivy and a Qt-made GL context
  (`.fission180-cache/quest-native/E2-idle-verify/depthbuffer_notify_qt.py`, log `.log`): a scene
  holding `handle_look.on_top()`'s node (all four fields ignored) notifies its root once per
  render, 5 of 5; with `range` not ignored 0 of 5; all ignored plus `enableNotify(False)` 0 of 5.
  The Coin built for the Quest still has the typo
  (`.fission180-cache/android/src/coin-gl4es/coin/src/nodes/SoDepthBuffer.cpp:212-214`, Coin
  4.0.9). `on_top()` is only called from `top_root()` (`handle_look.py:193`; 18 modules use
  `top_root`, count confirmed). The risk the finding misses: today that notification also
  invalidates, every frame, the render cache of the handle's root (`So3DAnnotation` /
  `SoAnnotation` are separators with `renderCaching` AUTO; FreeCAD's `So3DAnnotation` draws its
  children through `SoSeparator::GLRenderBelowPath` in the delayed pass,
  `src/Gui/Inventor/So3DAnnotation.cpp:151-159`). With notification off, Coin may start caching
  that root after a few unchanged frames (Coin `src/caches/SoGLCacheList.cpp:479-520`), while
  `vr_scene` changes the node's fields with notification off (`vr_scene.py:644-651`) and so never
  invalidates such a cache: on PC VR a cache built in a desktop frame could be replayed in a VR
  frame (handles no longer on top in VR) if its element checks pass. Keep today's behaviour
  exactly by also setting `root.renderCaching = SoSeparator.OFF` in `top_root()` (FreeCAD does the
  same for its own annotation, `src/Gui/EditableDatumLabel.cpp:79`), and run `xr_check.sh` on
  PC VR. With that line the fix is safe. Quest value: small as the finding says, not checked on
  a headset (VR draws every frame anyway; there the notification costs the walk up and lost caches).

### E2-07 FreeCAD's Python console checks for output 10 times a second, forever (FreeCAD core)

- **When**: always (the console widget exists even while hidden).
- **Evidence**: `QTimer 100ms`, parent `Gui::PythonConsole`, 10.00 fires/s in every run, the only
  timer left after all experiments (10 of the last 10 wake-ups/s). `src/Gui/PythonConsole.cpp:490-492`
  starts it in the constructor; `flushOutput()` (`:714-721`) does something only while
  `d->interpreter->isOccupied()` (a command typed in the console is running).
- **Fix** (FreeCAD core patch): start the flusher when the interpreter becomes occupied (in the
  console's run of a command) and stop it when that ends. On the Quest (VR only) also do not
  create the Python console dock at all (also saves its widgets).
- **Saving**: 10 wake-ups/s (all that remains once the rest is fixed: the difference between a
  sleeping and a ticking idle processor) and ~0.6 ms/s.
- **Risk**: low: output of a long command run from the console must still appear while it runs
  (the timer runs exactly then).
- **Test**: a console test running a loop that prints for 1 s: output shows before it ends;
  count test: no timer fires from `PythonConsole` while idle.
- **Verification (2026-12-14): CONFIRMED; on the Quest the wake-up saving is ~0.** Code as cited
  (`PythonConsole.cpp:490-492`, `:714-721`; `isOccupied()` is `d->trace.isActive()`, `:290-293`,
  true only inside `runCode`, `:305-312`). A console command runs on the GUI thread, so the timer
  only ever fires inside it through nested event processing; starting it in `runSource` before
  `push()` and stopping it after keeps that exactly. Measured again in V1/V2 (VR presenting):
  10.00 fires/s. But while VR presents, the main thread already wakes at least once per headset
  frame (the VR timer is a 0 ms timer whose `wait()` blocks until the frame, `vr_view.py:753-757`),
  so these 10 fires join wake-ups that happen anyway: on the headset it saves ~0.6 ms/s of CPU
  (x86) and nothing in sleep time while VR runs. "Do not create the console on the Quest" is a
  product decision (W5 lists every window as reachable in VR).

### E2-08 Python app-wide event filters: every event of the program runs Fission's Python

- **When**: per event, always (1 filter, dark look), 2 in Neon Lights, 3 with a preview dialog
  open, 2 in the Animation workspace.
- **Evidence**: filters on the application recorded by the probe (`filters_all` in each
  `out/*.json`): `sketch_area_pick._MouseFilter` (`sketch_area_pick.py:338-367`, installed at
  start, `:395-403`), always; `neon_popups.PopupFilter` (`neon_popups.py:458`, `:486`) in Neon;
  `preview.UndoCancels.KeyFilter` (`preview.py:546-551`) while a preview dialog is open;
  `animation_ui._SpaceFilter` in the Animation workspace (removed on leaving it); `neon_boot._Skip`
  only during the boot screen (removed). Cost per event (`filters` phase, 3,000 events x 7,
  median): with the one dark-look filter 3.3-3.7 us against 0.53-0.63 us without (+2.7-3.1 us,
  3 Python calls per event); Neon's two: 5.6-6.3 us against 0.52-0.74 us (+5.1-5.8 us, 6 calls).
  `preview.KeyFilter` makes 9 Python calls per event (profiler, F2 dialog-box): it runs
  `from .compat import ...` and builds a tuple of enums on every event (`preview.py:566-570`).
  Idle event rates: 55 events/s once E2-01 is fixed, 270-350/s today (most are E2-01's timer
  events). A/B: removing the filter at the end saved 0.9 ms/s (dark, 1.5 -> 0.6 ms/s in all
  three slices, at 10.3 events/s: about 90 us per event in place, far above the hot 3 us: the
  filter runs cold after each sleep) and about 1.4 ms/s (Neon, clean slices).
- **Fix**: `sketch_area_pick`: install `_MouseFilter` on the 3D views' drawing areas with
  `view_hooks.install` (made for exactly the "already deleted" PySide problem its comment cites,
  `view_hooks.py:1-8`; `touch_ui` / `touchpad_ui` use it), so only the views' events run it.
  `preview.KeyFilter`: install it on the main window and the dialog only, or keep it app-wide but
  return at once on an `int` frozenset type test (as `neon_sound.py:444-461` already does) with
  the imports hoisted. `neon_popups`: the same frozenset first test. `_SpaceFilter`: the same.
- **Saving**: ~2.7-3 us x every event of the program (x86 hot; cold in place about 90 us): at
  idle 0.9-1.4 ms/s; during work it scales with the event rate (a VR pointer synthesising moves
  every frame, menus, typing).
- **Risk**: low for the frozenset test; medium for moving `sketch_area_pick` (new views must get
  the filter: `view_hooks.install` on view creation and activation).
- **Test**: the sketch-area click-through scenarios; filters phase repeated: per-event overhead
  under 0.3 us for event types the filters ignore.
- **Verification (2026-12-14): CONFIRMED (cost); one of the proposed fixes would break behaviour,
  and the other needs the filter order kept.** Code as cited (`sketch_area_pick.py:338-367`,
  `:395-403`; `preview.py:546-551`, `:566-570` imports and builds a tuple per event); filters
  phase reproduces from `out/F1b.json` (Timer 3.68 us with, 0.63 without, 3.25 again). With VR
  presenting (V1) the filter runs for every VR frame's timer event too: 144.75 entries/s, 1.47
  ms/s in place. (1) "Install `preview.KeyFilter` on the main window and the dialog only" would
  break Ctrl+Z / Ctrl+S cancelling the preview: an event filter on a widget sees only that
  widget's own events, and ShortcutOverride / KeyPress go to the focus widget (the 3D view, a
  browser row, a field). Keep it app-wide with the int frozenset first test. (2) Moving
  `_MouseFilter` onto the views changes when it runs: an application filter runs before every
  widget's filters; on the widget, Qt calls the filter installed last first, and a filter that
  returns True (orbit, selection, touch, marking menu, `taskui` filters on the same widgets) would
  stop it from running at all. `update()` must run "before any widget sees" the press
  (`sketch_area_pick.py:339-342`), so it must be (re)installed last on each view, or keep it
  app-wide behind a frozenset test of the five mouse types. Also see "Missed": its Wheel branch.

### E2-09 The ribbon's 700 ms tick: document tabs, title and an Out-of-Date scan of every object every 2.1 s

- **When**: always while the ribbon is visible; the scan grows with the design.
- **Evidence**: `ribbon_ui.py:670-673` (700 ms), `_refresh_title` `:1270-1290`: `doc_tabs.sync()`
  (27-30 us hot; it searches the main window for the MDI area through `_area()`,
  `doc_tabs.py:19-40`, on each call), the title, and every third tick
  `versions_ui.out_of_date()` (`versions_ui.py:3117-3161`), which walks every object of the design
  (`linked_documents`, `:3103-3114`) and every Derive: 105 us hot at 47 objects, 701 us at 440;
  it then sets the Out-of-Date button's tooltip even when unchanged (29 `ToolTipChange` events a
  minute seen in F1, each passing the app filters). Whole tick: 103 us (47 objects) and 276 us
  (440) hot; in place 0.35-1.9 ms/s.
- **Fix**: tabs: follow `QMdiArea.subWindowActivated` and FreeCAD's document signals
  (`doc_epoch`) instead of polling; keep the MDI area once found. Title: on `doc_epoch` changes
  (rename, modified flag) only. Out-of-Date: recompute when a document is opened, saved or
  activated, when a linked file changes (one `QFileSystemWatcher` on the linked files' folders,
  which also covers files changed by another computer on a mounted NAS), and when the window is
  activated; set the tooltip only when it changes.
- **Saving**: 1.4 wake-ups/s; 0.2-1.9 ms/s; the O(objects) scan every 2.1 s goes.
- **Risk**: low-medium (Out-of-Date must still appear: the existing versions scenarios).
- **Test**: versions / insert scenarios (Out-of-Date appears after the inserted design is saved
  elsewhere); count test: no `out_of_date` call while idle.
- **Verification (2026-12-14): CONFIRMED (cost, larger than measured with links); the NAS part
  of the fix is wrong.** Code as cited (`ribbon_ui.py:670-673`, `:1270-1290`, `:1292-1309`;
  `versions_ui.py:3103-3161`); same 1.43 fires/s in V1. Not measured here: for every inserted
  design and every Derive source, each 2.1 s scan does an `os.stat` of that file
  (`versions_ui.py:3072-3084` `_saved_date`, `derive.state(refresh=True)` `derive.py:463-472`);
  the measured designs had none, so the file cost is 0 in the report's numbers. On a NAS that is
  one network round trip per linked file every 2.1 s. The fix's claim that a
  `QFileSystemWatcher` "also covers files changed by another computer on a mounted NAS" does not
  hold: on Linux and Android it is inotify, which reports only changes made through the local
  kernel, not those made by another computer on a network share; and on the Quest the NAS is
  reached through a user-space SMB client, not a mount (`quest-native/platform-code.md:226`,
  `:405`), which no watcher can watch. "When the window is activated" never happens on the Quest.
  As written, Out-of-Date would no longer appear for an inserted design saved again from the PC.
  Keep a poll for network paths (slower, with back-off, and on document activation / VR panel
  shown); the watcher only for local folders.

### E2-10 Home's recovery banner lists the recovery folder every 3 s, even behind a design

- **When**: always: Home stays "visible" to Qt behind a maximized design tab (`HomeView` is in the
  `visible` list of every bench with a design open; its 3000 ms timer fires 0.33/s in every
  design state).
- **Evidence**: `home_ui.py:526-528` (3000 ms), `showEvent` / `hideEvent` `:749-762`,
  `update_banner` `:1049-1066` -> `_leftovers()` `:1493` -> `versions.list_recovery`
  (`versions.py:947-969`): `os.listdir` of the recovery folder and `open` of every recovery
  copy's `.json` sidecar. strace: `openat(.../Fission180/recovery)` 10 times per 30 s in every
  Fission state (even when the folder does not exist), plus the sidecar 10 times per 30 s once a
  recovery copy exists (F1b, N1, F2). 4-25 us hot.
- **Fix**: compute the leftovers once at start (they are other sessions' copies: on the Quest
  only one session can run), and again only on a `QFileSystemWatcher.directoryChanged` of the
  recovery folder (or when Home becomes the current tab: the check `neon_home` already uses,
  `area.currentSubWindow() is not sub`, `neon_home.py:141-144`).
- **Saving**: 0.33 wake-ups/s and 2-4 file-system calls every 3 s (on Android app storage:
  flash I/O and its wake-ups).
- **Risk**: low.
- **Test**: the recovery scenarios (the banner appears after a crash-left copy, disappears after
  recovering); count test: no `list_recovery` call while idle.
- **Verification (2026-12-14): CONFIRMED; fix fine with two details.** Code as cited
  (`home_ui.py:526-528`, `:749-762`, `:1049-1066`, `:1493-1497`; `versions.py:947-969`); F1b audit
  shows `os.listdir` and the sidecar `open` 19 times per 60 s window (0.32/s), V1 (VR presenting)
  the same 0.33/s. Every change of the leftover list is a file added, removed or renamed in the
  recovery folder (`leftovers()` = every copy of another session, `versions_ui.py:1728-1729`), so
  `directoryChanged` covers it, with two details for the fix: the folder often does not exist
  yet (strace shows the `openat` failing), and Qt cannot watch a missing path (watch the parent,
  or create the folder); and a sidecar rewritten in place (not via rename) fires no
  `directoryChanged`. Small saving on the Quest (0.33 calls/s).

### E2-11 AI apps and the AI panel: two 50 ms pumps and a 0.5 s server poll, forever once on

- **When**: always while "Allow AI apps to control Fission 180" is on (off by default,
  `ai/bridge.py:42`, `:67-69`), and always after the AI panel was opened once.
- **Evidence**: A1: `ai/bridge.py:358-378` starts a 50 ms `QTimer` (`_pump`, 18-20 fires/s, 6
  Python calls each) and `server.serve_forever` (Python's default `poll_interval=0.5`: the
  `Fission180AIBridge` thread wakes 2.0 times a second). After `ai_panel_ui.show("chat")` and
  closing the panel again, `ai/chat_ui.py:143-146` keeps a second 50 ms timer (`_drain`, 20
  fires/s, 12 Python calls each); nothing stops it (no `timer.stop` in `chat_ui.py`). Wake-ups
  measured 82-84/s against 77/s without (Qt aligns coarse timers, so 40 fires/s added "only"
  5-7 wake-ups while the other timers run; once those are fixed, these two are 40 wake-ups/s).
- **Fix**: the HTTP handler thread and the chat worker post to the GUI thread with a Qt queued
  signal (or `QMetaObject.invokeMethod(..., Qt.QueuedConnection)`) when a job arrives, instead of
  being polled; `serve_forever(poll_interval=...)` replaced by a selector loop on the listening
  socket plus a wake-up pipe that `stop()` writes to; the chat timer only while a reply streams.
- **Saving**: 40 timer fires/s and 2 thread wake-ups/s for the people who use the AI (Luca does).
- **Risk**: low-medium (the bridge's concurrency: `ai_bridge*` and `ai_chat*` scenarios).
- **Test**: AI bridge / chat scenarios; count test: with AI allowed, no timer fires from
  `ai/bridge.py` / `ai/chat_ui.py` while idle.
- **Verification (2026-12-14): CONFIRMED.** Code as cited (`ai/bridge.py:358-378`: 50 ms timer
  and `serve_forever` with Python's default 0.5 s poll; `ai/chat_ui.py:143-146` started in the
  constructor, the only `timer` call in the file). On the Quest while VR presents the 40 fires/s
  join frame wake-ups that happen anyway (see E2-07), so the real saving there is the Python
  work: 20 x 6 + 20 x 12 = 360 Python calls/s (A1 counts), not the wake-ups. The fix keeps
  behaviour if the queued call carries the same job objects `_pump` takes today.

### E2-12 Workspace and sketch ticks

- **When**: in the Simulation (500 ms), Manufacture (300 ms), Animation (150 ms) workspaces and
  while a sketch is edited.
- **Evidence**: F1b C: `simulation_ui._tick` (`simulation_ui.py:507-548`) 2/s, 309 Python calls a
  tick (glyph zoom follow and the Pre-check light; 2.0 ms/s in place);
  `manufacture_ui._tick` (`manufacture_ui.py:403-440`) 3.3/s, 134 calls; `animation_ui._tick`
  (`animation_ui.py:850-891`) 6.7/s, 135 calls, 4.0 ms/s in place, plus its app-wide
  `_SpaceFilter`. F2 sketch-edit: `sketch_check` 100 ms (`sketch_check.py:29`, `:119-122`, 10/s,
  27 calls), `sketch_palette._refresh_mode` 300 ms (`sketch_palette.py:123-126`, 3.3/s);
  sketch editing measured 44.6 ms/s against 39.6 for the same design not in a sketch.
- **Fix**: same pattern: the camera part through E2-05, the rest on `doc_epoch` changes, on the
  workspace's own signals (a run's progress, selection, the sketch solver's update) instead of
  ticks; `sketch_check`'s spline rescue on the sketcher's tool-change signal.
- **Saving**: 2-10 wake-ups/s and 1-5 ms/s per state.
- **Risk**: medium (each workspace's scenarios).
- **Test**: the workspace and sketch scenarios; idle count tests per state.
- **Verification (2026-12-14): CONFIRMED (counts); part of the fix needs a FreeCAD patch.** Timers
  as cited (`simulation_ui.py:505-512`, `manufacture_ui.py:403-410`, `animation_ui.py:850-857`,
  `sketch_check.py:29`, `:119-122`, `sketch_palette.py:123-126`); F1b counts reproduce
  (`summarize.py F1b`: 2.00/s 309 calls, 3.33/s 134 calls, 6.67/s 135 calls). The "sketcher's
  tool-change signal" exists only in C++ (`ViewProviderSketch::signalToolChanged`, a boost
  signal, `src/Mod/Sketcher/Gui/ViewProviderSketch.h:723`, `:864`); Python cannot connect to it,
  so that part needs a FreeCAD patch (FISSION180 + core-patches.md) exposing it, or stays a
  (slower) tick. `sketch_check`'s 100 ms tick also moves the Finish button with the point and
  sets its words (`sketch_check.py:194-224`).

### E2-13 Small always-on timers that could be events

- **When**: always.
- **Evidence**: base-feature bar `direct_ui._update_bar` every 500 ms (`direct_ui.py:497-532`,
  started at start: 2 fires/s, 2-3 Python calls, 0.5 us hot); simulation results' tab watcher,
  module-level, 1 s then 3 s forever (`simulation_results_ui.py:2636-2646`, `:352-360`; 0.33/s,
  18 calls, 11-13 us hot); data panel folder poll every 4 s (`data_panel_ui.py:43`, `:1125-1128`)
  that fires even while the panel is hidden (the handler returns when not visible,
  `:1491-1500`).
- **Fix**: the bar on `direct.session` start / end (Fission's own commands); the results watcher
  connected once when the ribbon is made (no timer); the data panel's timer started in
  `showEvent` and stopped in `hideEvent`.
- **Saving**: 2.3 wake-ups/s (more with the data panel made); under 0.1 ms/s.
- **Risk**: low.
- **Test**: base-feature, simulation results and data panel scenarios; idle count tests.
- **Verification (2026-12-14): CONFIRMED.** Code as cited (`direct_ui.py:495-532`,
  `simulation_results_ui.py:2636-2646`, `:352-360`, `data_panel_ui.py:43`, `:1125-1128`,
  `:1491-1500`); F1b and V1 counts match (2.00/s, 0.30-0.33/s). For the bar's event version: the
  tick also re-creates the bar when its parent changes and calls `raise_()` every 500 ms
  (`direct_ui.py:511-521`), and `direct.session(doc)` follows the active document and undo, so
  the events must include document activation and undo/redo (doc_epoch), not only Fission's own
  start/end commands.

### E2-14 Data panel: the shown folder is listed and every file stat-ed every 4 s (NAS on the Quest)

- **When**: while the data panel is visible.
- **Evidence**: `data_panel_ui.py:1462-1476` (`os.scandir` of the folder and `stat()` of every
  file), called every 4 s (`:1486-1504`); a folder slower than `SLOW_SCAN` is dropped from the
  poll (`:1473-1475`). Not open in these runs (code audit). On the Quest, a NAS folder goes
  through Fission's SMB access (W6), so this is a network round-trip and radio wake-up every 4 s.
- **Fix**: for local folders a `QFileSystemWatcher` (inotify on Android); for network folders keep
  the poll but only while the panel is visible and the app is focused (on the Quest: the panel
  is looked at), and back off (4 s, 8 s, ... up to 60 s) while nothing changes; Refresh as today.
- **Saving**: one directory listing + N stats every 4 s per visible panel; on a NAS one SMB
  exchange every 4 s.
- **Risk**: low-medium (Fusion's data panel refreshes by itself: keep that for changes made
  elsewhere; the watcher covers local ones at once).
- **Test**: data panel scenarios (a file added in the folder by another program appears).
- **Verification (2026-12-14): CONFIRMED (code); saving not measured.** Code as cited
  (`data_panel_ui.py:1462-1476` scandir + `stat()` per file, `:1486-1504`; the code's own comment
  names "another computer on the NAS" as the reason). The fix correctly keeps a poll for network
  folders (a watcher would not see another computer's changes, see E2-09). On the Quest
  `os.scandir` cannot reach the NAS at all (user-space SMB client, `platform-code.md:226`), so
  what this poll costs there depends on W6's data-panel port; "visible" includes a panel shown in
  VR whether or not it is looked at (windows are off screen but shown, `quest_mode.py` docstring).

### E2-15 VR on the Quest: a 20 ms poll while the headset shows nothing, and a new thread every second

- **When**: in VR (the Quest build is VR-only).
- **Evidence** (code; not measurable without a headset or a running fake): `vr_view.py:69`
  `IDLE_MS = 20`: while the headset gives no frame (session not focused, headset off the head)
  the loop looks again 50 times a second (`:576-579`). The freeze watch re-arms
  `crashlog.watch` about once a second (`vr_view.py:523-533`), and
  `faulthandler.dump_traceback_later` starts a new OS thread on every call: measured with the
  AppImage's Python 3.11, 10 calls -> 10 `clone()` syscalls (`strace -f -e clone`).
- **Fix**: when the session is idle / not visible, poll OpenXR events at 100-250 ms (a resume
  waits at most that long) or block in the event wait the runtime offers; arm the freeze watch
  once with a longer horizon and re-arm it only every few seconds (one thread per re-arm), or
  keep one watchdog thread of Fission's own that checks a frame counter.
- **Saving**: ~40 wake-ups/s while the headset is idle; one thread create / join per second in VR.
- **Risk**: low (resume latency up to the new poll interval; freeze-dump timing).
- **Test**: `xr_check.sh` / the fake-XR scenarios (`Fission180Tests/gui/fake_xr.py`): session
  idle -> poll interval grows; resume -> frames again; a forced hang still writes the crash log.
- **Verification (2026-12-14): CONFIRMED, now measured in a running Fission; two corrections.**
  Thread per re-arm reproduced (`E2-idle-verify/fh_threads.py`, AppImage Python 3.11.14, `strace
  -f`: 0 / 1 / 10 re-arms -> 0 / 1 / 10 threads created) and seen in Fission with VR presenting
  (V1, strace of the whole process: `clone3` 1.0/s, plus ~8 syscalls/s from the short-lived
  threads). (1) `IDLE_MS = 20` is 50 fires/s, not ~40. (2) "Block in the event wait the runtime
  offers": OpenXR has no blocking event wait (`xrPollEvent` only), so the fix is the longer poll
  (or a wait on Android's own looper). Whether this loop runs at all with the headset off the
  head depends on how the app shell keeps Qt running in the background (plan 2b,
  `android.app.background_running`), so the 50/s saving is uncertain until W4 decides that.
  Re-arming less often changes the dump time from "30 s after the stall" to "30 s plus up to one
  re-arm period"; a single watchdog thread checking a frame counter keeps it exact.

## Every timer that fires while idle

From window C (fires per second, measured) and the live-timer list. "In place" = profiler-on
ms/s (an upper bound, see the method); "hot" = bench, uninstrumented.

| Owner (file:line that starts it) | Interval | Fires/s | What it does each time | Cost | Finding |
|-|-|-|-|-|-|
| Quarter `SensorManager` timer-queue timer (C++) | 39 / 1 / 2 / 0 ms | 25 + 140-414 | Coin's realTime field, then spins | 11.7 ms/s (Fission), 18.4 (stock), A/B | E2-01 |
| `viewcube_ui.py:958` | 40 ms | 25 | reads the camera, syncs the cube | 8 us hot, 2.5-3.6 ms/s in place | E2-05 |
| `PythonConsole.cpp:490` (C++) | 100 ms | 10 | nothing unless a console command runs | ~0.6 ms/s, 10 wake-ups | E2-07 |
| `shell.py:830` | 150 ms | 6.67 | Tasks panel empty?: 3 widget-tree searches | 285-587 us hot, 9-16 ms/s in place | E2-02 |
| `grid_ui.py:336` | 250 ms | 4 | camera -> layout grid | 183-249 us hot | E2-05 |
| `timeline_ui.py:755` | 400 ms | 2.5 | design changed?; full read every 5 s | 27-30 us; 1.2-11.2 ms per read | E2-04 |
| `browser_ui.py:1405` | 500 ms | 2 | selection sync; full read every 5 s | 141-371 us; 3.0-23.5 ms per read | E2-04 |
| `direct_ui.py:532` | 500 ms | 2 | base-feature bar | 0.5 us | E2-13 |
| `ribbon_ui.py:673` | 700 ms | 1.43 | tabs, title; Out-of-Date scan every 3rd tick | 103-276 us; scan 105-701 us | E2-09 |
| `simulation_results_ui.py:2642` (module level) | 3 s | 0.33 | hooks the results tab watcher | 11-13 us | E2-13 |
| `home_ui.py:752` | 3 s | 0.33 | recovery banner: listdir + sidecars | 4-25 us + file I/O | E2-10 |
| `versions_ui.py:1593` | 300 s | 0.003 | recovery copies of changed designs (gated by `doc_epoch`) | only when changed | fine |
| `locations_ui.py:838` | 3,600 s | 0.0003 | refreshes NAS "in use" notes | | fine |
| `simulation_ui.py:514` (Simulation) | 500 ms | 2 | glyph zoom, Pre-check light | 309 Python calls | E2-12 |
| `manufacture_ui.py:410` (Manufacture) | 300 ms | 3.33 | run poll, view refresh | 134 calls | E2-12 |
| `animation_ui.py:857` (Animation) | 150 ms | 6.67 | undo, workspace, camera watch | 135 calls, 4 ms/s in place | E2-12 |
| `sketch_check.py:122` (sketch edit) | 100 ms | 10 | spline rescue, check button | 27 calls | E2-12 |
| `sketch_palette.py:126` (sketch edit) | 300 ms | 3.33 | construction mode, feature options | 32 calls | E2-12 |
| `sketch_ui.py:179` (plane squares shown) | 250 ms | 4 | squares follow the zoom | 41 calls | E2-05 |
| `ai/bridge.py:378` (AI apps allowed) | 50 ms | 20 | takes waiting AI calls | 6 calls | E2-11 |
| `ai/chat_ui.py:146` (after the AI panel opened) | 50 ms | 20 | drains the chat worker | 12 calls | E2-11 |
| `neon_home.py:157` (Neon, Home in front) | 84 ms | 11.9 | one backdrop frame | 72 calls + paints | E2-03 |
| `neon_effects.py:1205` (Neon) | 40-120 s | ~0.01 | schedules a glitch (33 ms frames for 80-150 ms) | | fine |
| Qt `QPixmapCache`, status bar (C++) | 30 s / 5 s | 0.1 / 0.2 | Qt / FreeCAD housekeeping | | fine |

## App-wide event filters

| Filter | Installed | Per event | Python calls / event | Finding |
|-|-|-|-|-|
| `sketch_area_pick._MouseFilter` (`sketch_area_pick.py:399`) | at start, always | +2.7-3.1 us (x86 hot) | 3 (4 for a mouse move) | E2-08 |
| `neon_popups.PopupFilter` (`neon_popups.py:486`) | Neon Lights | +2.5-2.8 us | 3 | E2-08 |
| `preview.UndoCancels.KeyFilter` (`preview.py:551`) | while a preview dialog is open | not timed; 9 calls against 3: estimated about 3x the above | 9 | E2-08 |
| `animation_ui._SpaceFilter` (`animation_ui.py:446`) | Animation workspace (removed on leaving) | | 3 | E2-08 |
| `neon_boot._Skip` (`neon_boot.py:646`) | boot screen only (removed) | | | fine |

Base dispatch without them: 0.5-0.7 us per event. Not app-wide but on every 3D-view event: 6
Python filters on the view's drawing area and 5 on the viewer (`orbit_ui`, `selection_ui`,
`touch_ui`, `touchpad_ui`, `taskui`, `marking_menu`) and 3 on the main window (`titlebar_ui`,
`properties_readout_ui`, `versions_ui`); each 3D-view paint runs those on the main window (one
`UpdateRequest` per paint). That is per-event work (another agent's area); one hub filter per
widget dispatching to Fission's handlers by event type would cut it to one Python entry.

## Files, folders, network

At idle the only file-system activity is E2-10 (the recovery folder every 3 s) and, after 5
minutes with a changed design, the recovery copy (gated: `versions_ui.py:1640-1662`). strace in
every state shows no other path touched by Fission; the audit hook saw no `socket`, `urllib`,
`subprocess` or `scandir` event from Fission at idle. The update check runs once a day at most,
4 s after start, on a worker thread with a 50 ms answer poll only while it runs
(`update_ui.py:1-12`, `:340-410`; not started under `FISSION180_NO_INTERNET`, so its network use
was read, not measured). NAS places: reachability is looked at on demand with a 30 s freshness
(`locations_ui.py:35`, `:207-225`) and the "in use" notes hourly (`:827-838`): fine. The data
panel's 4 s poll (E2-14) is the one periodic folder read, while it is open. No
`QFileSystemWatcher` is used anywhere (the wrapper recorded none). Seen in strace but not
Fission's: other agents' FreeCAD starts connecting to `/tmp/FreeCAD` (FreeCAD's single-instance
socket) - sandbox noise.

## 3D view redraws while idle

0 per second in every idle state except one: a dialog with a handle or plane squares (E2-06,
19.6/s here, continuous). Neon Lights' screen effects do not redraw the 3D view at idle (N1
design-part: 0 paints of the `QOpenGLWidget`; the overlay's 3D part is a texture drawn by the
view only when it draws, `neon_effects.py:13-27`); its optional rolling band (off by default,
`neon_settings.py:22`) would repaint the overlay at 25 fps while the window is active.

## Checked and fine

- No Python garbage collection runs at idle (0-3 gen-0 collections a minute, none older).
- Recovery copies: written only for designs changed since their last copy
  (`versions_ui.py:1640-1662`), FreeCAD's own autosave and recovery are switched off
  (`versions_ui.py:51-55`).
- Threads: besides the main thread every thread sleeps at idle (llvmpipe 0-2 wake-ups/s, Qt's
  X11 reader 0.3/s, the AI bridge thread 2/s when on).
- Coin delay sensors: none scheduled at idle outside E2-06 (gdb, stock and Fission).
- The update check, NAS reachability, hourly notes, Neon glitch timer: rare by design.

## Verification (2026-12-14)

Adversarial check of every finding above (verifier, area E2-idle). No source file was changed.
Scripts, logs and results: `.fission180-cache/quest-native/E2-idle-verify/`.

### In plain words (for Luca)

The report is accurate about what it measured: every timer, rate and cost I re-checked matches,
and the Coin typo behind E2-06 reproduces on its own outside Fission. But it measured Fission
with VR **off**, and on the Quest VR is **always on**. I measured that state too (real FreeCAD +
Fission, the tests' pretend headset paced at 72 frames a second, nothing drawn). There the
picture changes:

- The processor is woken once per headset frame anyway (73 wake-ups a second = 72 frames + 1),
  so "wake-ups saved" by any of these fixes is worth nothing while VR runs. Only the CPU work
  saved counts.
- The report's number one (E2-01, Coin's clock) saves nothing measurable with VR on: its
  busy-wait does not happen when the frame loop runs. It is still the biggest fix for the PC.
- Neon's animated Home (E2-03) never runs on the Quest (no window is ever "active" there), so it
  saves nothing on the headset.
- The biggest idle cost on the Quest is VR's own per-frame Python: 383 Python calls per frame
  (a few of them the pretend headset's own), 27,500 a second, about two thirds of the main thread's 96-111 ms of CPU per second, against
  ~19 ms/s (upper bound) for all of the desktop polls in this report together. That belongs to
  the VR-frame report (E3), but it is what "idle" means on the headset.
- Four fixes as written would change behaviour: E2-01 part 2 (things that use Coin's clock would
  stop), E2-02 (the panel would miss boxes FreeCAD shows on selection), E2-08's "key filter on the
  main window only" (Ctrl+Z in a preview would stop cancelling), E2-09's "a file watcher sees
  NAS changes" (it does not; Out-of-Date would not appear). E2-05 and E2-06 need one more piece
  each. The corrected versions are under each finding.

### Verdicts

| Finding | Verdict | Quest value (VR presenting) | Fix as written |
|-|-|-|-|
| E2-01 Coin realTime + spin | confirmed (desktop) | ~0: no spin, no wake-ups, CPU within noise (ABAB) | part 1 safe; part 2 not identical |
| E2-02 Tasks-panel check | confirmed | 6.6/s, 10.2-11.9 ms/s in place: the largest desktop poll under VR | incomplete (misses watcher boxes) |
| E2-03 Neon Home animation | confirmed (desktop) | 0: never runs on the Quest | fine for desktop |
| E2-04 browser/timeline SAFETY | confirmed | two stalls (23.5 + 11.2 ms at 440 objects) per 5 s; 2 ms/s in place | needs the audit; no window activation on the Quest |
| E2-05 camera polls | confirmed | ViewCube + grid 4.5-5.1 ms/s in place | drops drag-guard / hover / cube-assignment duties |
| E2-06 Coin SoDepthBuffer typo | confirmed (reproduced) | small, not checked on a headset | add `renderCaching = OFF` on the root |
| E2-07 Python console flush | confirmed | ~0.6 ms/s; 0 wake-ups | safe |
| E2-08 app-wide filters | confirmed | per event incl. each frame's timer event: 145/s, 1.4 ms/s | "main window only" breaks Ctrl+Z; keep filter order |
| E2-09 ribbon tick / Out-of-Date | confirmed | 0.6 ms/s; plus one stat per linked file per 2.1 s (unmeasured) | NAS watcher claim wrong |
| E2-10 recovery banner | confirmed | 0.33 listings/s | fine (watch parent if missing) |
| E2-11 AI pumps | confirmed | 360 Python calls/s when on; 0 wake-ups | fine |
| E2-12 workspace / sketch ticks | confirmed | 1-5 ms/s per state | tool-change signal needs a FreeCAD patch |
| E2-13 small timers | confirmed | <0.1 ms/s | fine (bar also needs doc switch / undo) |
| E2-14 data panel poll | confirmed (code) | unmeasured; depends on W6's SMB port | fine |
| E2-15 VR idle poll + thread/s | confirmed (measured: clone3 1.0/s) | 50 fires/s headset-off (if Qt runs then); 1 thread/s | no blocking OpenXR event wait exists |

### How it was checked

- Code: every cited `path:line` opened; callers followed (`top_root` only caller of `on_top`,
  18 modules; `view_hooks.install` callers; `doc_epoch` observers; `TaskView::updateWatcher`).
- The report's raw results re-read with its own `summarize.py` (F1b, N1, F2): numbers match.
- E2-06 independently: `depthbuffer_notify_qt.py` (AppImage Python 3.11.14, Coin 4.0.3, pivy,
  a Qt GL context under Xvfb/llvmpipe): renders of a scene holding `on_top()`'s node notify the
  root 5 of 5; 0 of 5 with `range` not ignored or with `enableNotify(False)`.
- E2-15: `fh_threads.py` under `strace -f`: 0 / 1 / 10 re-arms -> 0 / 1 / 10 threads.
- VR presenting (the Quest's idle): `run_probe_vr.sh` + `idle_probe_vr.py` (a copy of E2-idle's
  probe with phases `vr-fake`, `x-rt-off*`, `x-rt-on*`). `vr-fake` gives `vr_view` the tests'
  `FakeXR` whose `wait()` blocks until the next 1/72 s boundary (as `xrWaitFrame`), `render()`
  draws nothing. V1: design-part, vr-fake, realTime off, all timers off (A 30 s in 3 slices, B
  strace 10 s, C 30 s); V1's fake also slept 0 s per frame (a second wake-up per frame: 144.9/s),
  removed in V2. V2: design-part, vr-fake, then realTime off / on / off / on / off (A 30 s each).
  Results (main thread, ms of CPU per second, 3 slices): no VR 36.6 (36.1-37.2), 73 wake-ups/s,
  Quarter timer 204 fires/s at 0 ms; VR on 96.0 (93.5-98.1), 73.0 wake-ups/s, Quarter timer 18/s
  at 39 ms only; realTime off 95.7 / 102.0 / 106.7, on 110.8 / 102.9 (drift up over the run).
  Python: `vr_view._tick` 383 calls per frame; desktop polls in place (profiler on, an upper
  bound) shell 10.2, ViewCube 2.4, grid 2.1, browser 1.4, sketch_area_pick filter 1.4, timeline
  0.6, ribbon 0.6 ms/s. Same sandbox caveats as the report (4 shared cores, llvmpipe; times
  noisy, counts exact).

### Missed (important costs in this area the report does not name)

1. Idle on the Quest is "VR presenting", not measured by the report: 96-111 ms/s main thread with
   nothing drawn, 383 Python calls per frame (V1/V2). Every desktop poll's wake-up coincides with
   a frame wake-up there; rank the fixes by CPU, not wake-ups (table above).
2. quest_mode's own application-wide Python filter (`quest_mode.py:146-185`, installed
   `:284-285`) runs for every event on the Quest, each VR frame's timer event included; its first
   test compares PySide enum objects (not an int frozenset). Not in the report's filter table.
3. quest_gl's guard node: an `SoCallback` added to every design's scene (`quest_gl.py:466-486`)
   whose Python callback `_seen` (`:432-446`, imports `PySide6.QtGui` and asks for the current GL
   context on each render) runs for every action that traverses the scene (Coin
   `src/nodes/SoCallback.cpp:163-233`: render, pick, bounding box, search, ...): at least once per
   eye per frame plus every laser pick. Plus quest_mode's 1 s watch walking every document's views
   (`quest_mode.py:533-538`). Not measured (needs Quest mode); count it in E3.
4. `sketch_area_pick`'s Wheel branch has no `_is_view` test (`sketch_area_pick.py:362-364`;
   `_POINTER_EVENTS` has no Wheel, `:370-375`): a wheel over any widget (browser, lists, a VR
   panel scrolled with the thumbstick, if delivered as wheel events) schedules a full
   `update()` of every sketch.
5. The ViewCube (25 fires/s, 2.4 ms/s in place under VR) keeps running on the Quest, where the 3D
   view it sits on never paints; no VR or Quest module refers to it (grep `viewcube` in
   `vr_*.py`, `quest_*.py`: 0). If the main window's VR panel does not show it (unverified),
   quest_mode can switch it off (`viewcube_ui.disable()`) with no visible change.
6. With VR presenting, strace shows ~4 `getpid` calls per frame (302/s, V1) that do not come
   from Fission's Python (no per-frame `getpid` in `fission180/`); probably the GL context's
   make-current path. Small; for E3 to check on Android.
