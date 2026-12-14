# Idle: what Fission 180 does while nobody touches it (W7, E2-idle)

Wave 1 measurement and audit, 2026-12-14. No source file was changed: every finding says what to
change, and wave 2 makes the change with its test. Raw data, scripts and logs:
`.fission180-cache/quest-native/E2-idle/` (not committed; see "How it was measured").

## In plain words (for Luca)

When Fission 180 sits open and nobody touches it, it should do nothing: no work, no drawing, the
processor asleep. On the Quest that matters three times over: the battery, the heat (the headset
throttles when warm), and the frame budget (everything Fission's main thread does between two VR
frames is time the frame cannot have). Today, left alone for a minute, Fission 180 is never quiet:

1. **An open command dialog with a handle (Extrude, Box, Hole, Move, Revolve, ... 19 modules)
   makes the 3D view draw itself again and again, as fast as it can, forever, while you only
   look at it.** Measured with the Box dialog open: {{E2-01 cpu}} of processor time instead of
   {{E2-01 base}}, and the 3D view redrawn {{E2-01 fps}} times a second (on this machine's
   software graphics; a real graphics card would redraw at its full refresh rate). The cause is a
   one-word bug in Coin (the 3D library) that our "draw on top" node happens to trigger. A
   one-line change in Fission stops it; measured: {{E2-01 fixed}} redraws a second.
2. **Neon Lights' animated Home page costs a quarter of a processor core** (249 ms of CPU every
   second, plus the graphics work) while Home is in front. Everything else on this list together
   is about a seventh of that.
3. **Coin's clock ticks 25 times a second, and FreeCAD's way of waiting for it spins.** Nothing in
   FreeCAD or Fission uses that clock (0 listeners, checked while running). In stock FreeCAD it is
   96% of all idle work (19.1 of 19.9 ms of CPU per second); in Fission about a quarter. A small
   FreeCAD patch removes it.
4. **Fission's own polling timers:** nine timers wake Fission between 0.3 and 25 times a second
   each (44 wake-ups a second together) to look whether something changed. Stopping them while
   running took idle CPU from {{E2-03 before}} to {{E2-03 after}} ms per second. The biggest is
   the Tasks panel check every 150 ms (it searches the whole window's 1,250 widgets each time);
   then the ViewCube, which reads the camera 25 times a second although the camera only moves
   when someone moves it.
5. Smaller ones: FreeCAD's Python console checks for output 10 times a second; one event filter
   (two in Neon Lights) runs Python for every single event of the application; the browser and
   the timeline re-read the whole design every 5 seconds "just in case" (on big designs that is a
   visible hitch, in VR a dropped frame); Home lists the recovery folder every 3 seconds even
   behind a design; with "Allow AI apps" on, two more timers wake 20 times a second each.

All of it together, measured by switching it off in a running Fission 180 (design open, Neon
Lights): idle CPU fell from 36.5 to 3.3 ms per second (-91%) and wake-ups from 78 to 13 a second;
the last 10 wake-ups are FreeCAD's Python console. Every fix keeps what the person sees and does
exactly as it is (Fusion parity untouched): the work is done when something changes instead of
asking every few milliseconds whether it did.

What I could not measure here: the Quest itself (this is a 4-core x86 sandbox, shared with other
agents' builds, with software OpenGL). Counts (wake-ups, timer fires, events, redraws, Python
calls) are the same on the headset; times will be larger there (Python on a phone-class ARM core
is slower than on this x86 core; by how much is a guess until W1/W3 run Fission on the headset).

## How it was measured

Real FreeCAD 1.1.4 (`.fission180-cache/freecad/squashfs-root`, the AppImage the tests use) with
Fission 180 from this checkout linked in as a user module, under Xvfb with
`tools/fission180/gui_env.sh`'s screen, fonts and Mesa llvmpipe, a throw-away profile per run and
`FISSION180_NO_INTERNET=1` (as the tests). Scripts in `.fission180-cache/quest-native/E2-idle/`:

- `probe_mod/` (`Init.py`, `e2_early.py`): a measurement-only FreeCAD module in the throw-away
  profile, loaded before any `InitGui.py`. It wraps `QTimer.start`, `QTimer.singleShot`,
  `QObject.startTimer`, `QObject.installEventFilter/removeEventFilter`,
  `QFileSystemWatcher.addPath(s)` (record, then call the original unchanged) and adds a
  `sys.audit` hook (file opens, `os.listdir/scandir`, sockets, `subprocess`), active only during
  window C.
- `idle_probe.py`: FreeCAD runs it like the GUI scenarios' launcher. Per phase: set the state,
  settle 15-20 s, then three windows:
  - **A** (60 s, three 20 s slices; 45 s in F2): nothing installed; CPU time and voluntary
    context switches (= wake-ups) of every thread from `/proc/self/task/*/schedstat` and
    `status`.
  - **B** (30 s; 20 s in F2): `strace -f` on every thread: every system call, every file path.
  - **C** (60 s; 45 s in F2): an app-wide counting event filter (every event Qt delivers, by
    type, receiver and, for timers, the QTimer's interval, owner and the Python line that started
    it), `sys.setprofile` (every entry into Python from Qt, with its Python call count and time),
    Python garbage collections, the audit hook, and the list of live Python timers.
  - Extra phases: `bench-*` (each idle handler called in a loop, uninstrumented, 5 x N calls,
    median and spread), `filters` (per-event cost of the app-wide filters: 3,000 events of each
    type sent to a hidden widget, 7 repetitions, with and without Fission's app-wide filters),
    `interaction` (240 real pointer moves over the 3D view: events and Python calls per move),
    `paint-attrib*` (each timer stopped for 4 s in turn while counting 3D-view paints), `x-*`
    (A/B experiments in the running process: Coin's realTime off, Fission's repeating timers
    stopped, Fission's app-wide filters removed; cumulative).
- `gdb/`: gdb scripts that found who keeps Coin busy (`timer.gdb`, `delay2.gdb`, `dis.py`).
- Runs: `F1` (dark look: Home, empty design, AssemblyExample), `F1b` (dark look: part design,
  the Simulation, Manufacture, Animation workspaces and back, interaction, filters, bench,
  experiments), `F2` (Home, a 40-body design, sketch edit, the Box dialog, paint attribution),
  `N1` (Neon Lights), `S1` (stock FreeCAD 1.1.4 without Fission), `A1` (AI bridge on).
  Results: `out/<run>.json` (`summarize.py <run> [--full]` prints them), strace logs
  `out/<run>-<phase>-strace.txt` (`strace_summary.py`).

Where a time is given it is CPU time from the kernel (`schedstat`), as milliseconds of CPU per
second of wall time (10 ms/s = 1% of one core), with the spread of the three slices. The machine
was shared with other agents' builds (load 3-4 on 4 cores) the whole time: counts are exact,
times are noisy. The profiler (window C) slows Python calls down; its times are used only to
split a total measured without it (window A, experiments).

## The numbers, state by state (window A unless noted)

| State | CPU ms/s (slices) | Wake-ups/s | Timer fires/s (C) | 3D paints/s (C) | RSS |
|-|-|-|-|-|-|
| Stock FreeCAD 1.1.4, Start page (S1) | 20.2 (19.6-20.5) | 53 | 466 | 0 | 610 MB |
| Stock FreeCAD, PartDesignExample open (S1) | 19.1 (18.8-19.4) | 48 | 411 | 0 | 654 MB |
| Stock FreeCAD, design open, Coin realTime off (S1) | 0.7 (0.7-0.8) | 10 | 10 | 0 | |
| Fission, Home, no design (F1) | 29.5 (27.7-30.9) | 75 | 291 | 0 | 674 MB |
| Fission, empty design (F1) | 33.8 (33.5-34.0) | 76 | 311 | 0 | 719 MB |
| Fission, AssemblyExample, 54 objects (F1) | 34.7 (33.6-35.4) | 77 | 271 | 0 | 798 MB |
{{STATE ROWS}}
| Neon Lights, Home (N1) | 249.4 (240.1-255.2) | 427 | 129 | 0 (261 widget paints/s) | 715 MB |
| Neon Lights, part design (N1) | 36.5 (33.2-41.6) | 78 | 229 | 0 | 788 MB |
| ... + Coin realTime off (N1 experiment) | 27.2 (24.7-31.2) | 42 | 55 | 0 | |
| ... + Fission's 9 repeating timers stopped | 4.7 (1.9-10.0) | 13 | 10 | 0 | |
| ... + Fission's 2 app-wide filters removed | 3.3 (0.6-8.5) | 13 | 10 | 0 | |

Wake-ups add up: in the Home state the main thread woke 75 times a second; the timers that fire
are Coin's realTime (25/s), the ViewCube (25/s), the Python console (10/s), the Tasks panel
check (6.7/s), the grid (4/s), the browser (2/s), the base-feature bar (2/s), the ribbon
(1.43/s), simulation results (0.33/s) and Home's banner (0.33/s): 77 a second.

## Findings, largest saving on the Quest first

{{FINDINGS}}

## Every timer that fires while idle

{{TIMER TABLE}}

## App-wide event filters

{{FILTER SECTION}}

## Files, folders, network

{{FILES SECTION}}

## 3D view redraws while idle

{{PAINT SECTION}}

## Checked and fine

{{FINE SECTION}}
