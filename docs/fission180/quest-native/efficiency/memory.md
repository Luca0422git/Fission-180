# Memory (W7, area E5-memory)

Wave 1 measurement and audit, 2026-12-14, branch `experimental-vr`. No source file was changed;
every finding below is for wave 2, with the test that proves it. Scripts, logs and raw JSON:
`.fission180-cache/quest-native/E5-memory/` (see "Reproduce" at the end). Paths are relative to
`src/Mod/Fission180/fission180/` unless they start with `src/`, `docs/`, `Fission180Tests/` or
`.fission180-cache/`.

## In plain words (for Luca)

The Quest 3 has 8 GB of memory shared by Horizon OS, passthrough, the compositor and the app.
I could not find a published per-app limit, so this is a guess: plan for Fission to stay under
about 3 GB in total, because Android ends an app without a warning when memory runs out. On the PC
Fission uses about 690 MB right after start; with Quest mode's start-up changes (from startup.md,
E1) 442 MB, measured here. That leaves room, as long as memory does not pile up during a session.
This report is about what happens after start: opening designs, closing them, undoing, using the
AI, and the caches Fission fills on the way. The numbers are from the PC (no headset here):
the Quest's memory allocator and graphics differ, so the exact megabytes will too.

What I found, biggest saving for the Quest first:

1. **An open design costs 43 to 73 MB here, but almost none of that is the design.** The sample
   Raspberry Pi case holds 1.7 MB of shapes and 8,600 triangles; opening it costs 59 MB. The rest
   is the desktop 3D view's own picture buffers (here in software, in main memory): even an empty
   design costs 51 MB, and a second window on the same design 45 MB more. Fission adds nothing
   measurable per design (four designs open: 473.4 MB in Fission, 473.3 MB in stock FreeCAD). On
   the Quest this part is already gone: Quest mode never lets the desktop view make its pictures,
   and the same design costs 15 MB there (measured with Quest mode's test switch). It has to stay
   that way; a test should guard it (E5-01).
2. **Undo keeps a full copy of everything a change rebuilt.** Changing the first step of the Pi
   case costs 6.5 MB per undo step, 126 MB once FreeCAD's 20 steps are full; a design ten times
   bigger would hold over a gigabyte. It is FreeCAD's undo, not Fission's (stock FreeCAD: the
   same). The real cure on the Quest is to limit undo by memory as well as by count, which means
   Undo would go back fewer steps on very big designs: that needs your decision (E5-02).
3. **Nothing in Fission gives memory back when a design closes or when Android says memory is
   low.** About 40 caches in Fission's modules (shapes kept for previews, pictures, the AI's
   documentation index) only empty themselves when they are full or when Fission quits; three of
   them even have a "forget" function that nothing calls. The other agents measured several (Draft
   56 MB, fillets 12 MB, tooltips up to 94 MB, the AI index 29 MB); with AI calls I measured 7 to 11
   MB kept per design reopened. One "forget what you can" path, run when a design closes and when
   Android asks the app to trim, gets it all back without changing anything a person sees (E5-03).
4. **Freed memory stays with the program.** After each design closed, 30 to 50 MB of freed memory
   stayed in the process until I asked the C library to hand it back (`malloc_trim`). On the Quest
   the same call (Android's `mallopt(M_PURGE)`) belongs at the end of that "forget" path (E5-04).
5. **A CAM toolpath is kept in a wasteful shape**: one Python dictionary per tool move, 621 bytes a
   move, 62 MB for a 100,000-move toolpath, up to 64 toolpaths kept. The same points as plain
   numbers take 4.8 MB (E5-05).
6. **A slow leak while doing nothing**: a FreeCAD function that Fission calls about ten times a
   second (to find its main window) keeps 144 bytes each time: 5 MB an hour, 41 MB over an
   8-hour session. Fission can ask once and keep the answer; FreeCAD's bug is a one-line fix
   (E5-06).
7. **Small leaks per design and per click.** Opening and closing the same design ten times,
   Fission keeps 0.4 MB each time (stock FreeCAD 0.14 MB); with a different design each time,
   1.2 MB each time (part of that is Home's picture of each recent design, which is fine). Three
   causes are Fission's own: the browser leaks one Qt helper object on every selection change and
   refresh (E5-07), the layout grid of every design ever opened stays (E5-08), and the right-click
   menu and the Active Component look keep a little per design (E5-09).

All of these fixes keep Fission behaving exactly as now, except E5-02 part 1 (Luca decides).

## How it was measured

- **Where**: the sandbox: 4 shared x86_64 cores (load average 6 to 9 from other agents' builds
  during the runs), Mesa llvmpipe (no GPU), Xvfb 1920 x 1200 through `tools/fission180/gui_env.sh`.
  Real FreeCAD 1.1.4 (`.fission180-cache/freecad/squashfs-root`), Fission linked as an add-on into
  a throw-away profile (as `run_tests.sh` does), `FISSION180_NO_INTERNET=1`. Bytecode went to a
  scratch `sys.pycache_prefix` (a tiny `Mod/Probe0/Init.py` that runs before Fission's; checked:
  no Fission module was loaded before it in any run).
- **Control**: the same probe on stock FreeCAD 1.1.4 without Fission (`run_base.sh`).
- **Probe** (`e5probe.py`, run by FreeCAD as the command-line macro): waits until Fission is on
  with its ribbon shown and `shell.settling()` is false, then runs one experiment. Every snapshot
  first runs the Qt event loop, `gc.collect()`, then records `/proc/self/status`,
  `smaps_rollup`, `/proc/self/smaps` by kind, glibc `mallinfo2` (bytes in use), the same after
  `malloc_trim(0)`, pymalloc's arenas (`sys._debugmallocstats`), the number of gc objects and a
  histogram by type, every Qt widget / QObject / timer count, the Coin nodes under every open
  view, `linecache`, and the length of every container held by any `fission180` module global
  or class attribute. Designs are opened the way the Data Panel opens them
  (`versions_ui.open_design`) and closed with `App.closeDocument`.
- **Leak runs**: the Fission sample `examples/pi5-case/pi5_case.FCStd` (44 objects, 2 bodies, 26
  steps) opened and closed 10 times: the same file (`same10_a`, `same10_b`) and ten copies with
  different names (`diff10_a`), as a person opening different designs over a session; each open
  state waits 6 s after settling (the browser's 5 s refresh and the 0.7 s ribbon tick run), each
  closed state 3 s. The leak per cycle is the least-squares slope over closed states 2 to 10
  (cycle 1 also loads code and builds panels once).
- **Which numbers**: "malloc" = glibc bytes in use (C and C++ heap, Python's big objects): the
  direct leak signal, unaffected by fragmentation. "RssAnon" = the process's own resident memory
  after `malloc_trim` (adds Python's small-object arenas, Mesa, fragmentation). RSS with files is
  not used for leaks: other agents' builds made the kernel drop file pages during the runs
  (`diff10_a` RSS fell by 140 MB at cycle 9 while RssAnon did not).
- **Repeats**: the two same-file runs agree within 1 % on malloc per cycle (404.7 and 407.1 kB)
  and within 4 % on RssAnon (1,899 and 1,976 kB). The counts (objects, widgets, nodes) were the
  same in every sample. Times are not used for any finding.
- **Attribution**: tracemalloc (12 frames) for Python allocations; `gc.get_referrers` chains for
  the objects that grew (`hook_holders.py`); clearing each Fission cache in turn and measuring the
  bytes given back (`hook_attrib.py`); FreeCAD's `Shape.MemSize` and Coin's
  `SoGetPrimitiveCountAction` for the geometry; heaptrack for the C++ side (heaptrack 1.5.0 attached after two warm-up cycles, `hook_heaptrack.py`; "leaked" = allocated during four recorded cycles and still held at the end, the process ended with `os._exit` so nothing is freed at shutdown; the same run on stock FreeCAD to compare).

## Results

### 1. Memory per open design, and what it is

| | Fission | stock FreeCAD |
|-|-|-|
| after start, settled (RSS / RssAnon / malloc, MB) | 691 / 438 / 232 | 612 / 348 / 195 |
| pi5_case open (malloc, median of 9 cycles, range) | +58.8 MB (57.5 to 76.4) | +69.7 MB (68.6 to 70.9) |
| 4 designs open together: pi5_case, PartDesignExample, EngineBlock, AssemblyExample (malloc) | 473.4 MB (+241.5) | 473.3 MB (+277.9) |
| ... each design in turn (malloc) | +73.4 (first: +13 MB is code and panels loaded once), +42.7, +53.3, +72.0 | +97.2 (first), +47.6, +52.3, +80.7 |
| after closing the four (malloc / RssAnon) | 248.5 / 479.1 | 224.4 / 407.4 |

What one open pi5_case is made of (`hook_attrib.py`, `runs/attrib_pi5.json`):

- the shapes of all 44 objects: **1.68 MB** (`Shape.MemSize`, B-rep and triangulation; the two
  bodies' tips 0.17 MB each, counted again as the bodies' shapes; the 14 hidden intermediate steps
  0.97 MB together; the 10 sketches 0.04 MB);
- Coin: 2,259 node paths, **8,592 triangles** drawn (the two bodies, 1,224 and 1,320 triangles;
  hidden steps are not tessellated: 0 triangles each);
- Fission's caches for this design: emptying every non-empty container of every Fission module
  gave back at most 0.3 MB (the AI documentation's file list), nothing per design;
- EngineBlock (36 objects, `runs/attrib_engine.json`): 0.52 MB of shapes, 6,326 triangles,
  +68.7 MB to open (as the first design of its run: ~13 MB of that is loaded once).

So about 45 MB of each open design is neither the geometry nor Fission. It is the desktop 3D view itself (`hook_views.py`): a new **empty** design costs +51.2 MB, and a second and third view of the open pi5_case, which add no geometry, cost +44.8 and +50.9 MB (stock FreeCAD +37.2 and +44.8 MB). Under Quest mode (`FISSION180_TEST_QUEST_MODE=fake`), where the desktop view never makes an OpenGL context, pi5_case costs **15.3 MB** on every reopen (`quest_same6`, 6 cycles, 15.2 to 15.3), and the four designs together +84.5 MB instead of +241.5 MB (`quest_multi4`; EngineBlock alone +36.3 MB there, the first time a design of its kind is opened). See E5-01.

### 2. Opening and closing a design ten times

| run | malloc kept per cycle | RssAnon kept per cycle | gc objects per cycle | widgets |
|-|-|-|-|-|
| Fission, same file (`same10_a`, `same10_b`) | +404.7 / +407.1 kB | +1,899 / +1,976 kB | +153 | 1,290 every closed state |
| Fission, a different file each time (`diff10_a`) | +1,223.7 kB | +2,723 kB | +156 | 1,290 |
| stock FreeCAD, same file (`base_same10_a`) | +135.4 kB | +1,024 kB | +37 | 779 |
| stock FreeCAD, different files (`base_diff10_a`) | +134.4 kB | +954 kB | +39 | 779 |
| Fission, 3 cycles with 14 AI tools each (`ai3_trace`) | +10.9, then +6.8 MB | +56, then +11 MB | | |

So Fission keeps about **270 kB per open/close** more than FreeCAD, and about **820 kB more for
every new design name**. Python's share of that, by tracemalloc (`diff10_trace`, closed 2 to 10):
about 25 kB per cycle in all. The objects that grow per cycle in Fission and not in stock FreeCAD
(type histogram, closed 1 -> closed 10): 23 `QTreeWidgetItemIterator` (E5-07), 47 weak
references, 1 `SoSeparator` per new design name (the layout grid, E5-08), and PySide wrappers of
deleted widgets held by Fission lists (E5-09). Stock FreeCAD itself leaks one wrapper of each of
its view's widgets per cycle (QMainWindow, QMdiSubWindow, QGraphicsView... +1 each) and 13
`QAction`s: not Fission's.

The first cycle keeps more (+13.4 MB malloc, +20 MB RssAnon): code loaded and panels built the
first time a design is open (timeline, browser rows, the design's menus). Stock FreeCAD's first
cycle keeps +26.5 MB (it loads PartDesign then).

Where the ~0.8 MB per new design name goes (measured one by one): the layout grid keeps 697 points and 348 line segments per design (`hook_grid.py`); switching the grid off lowered the per-cycle growth from 1,078 to 1,028 kB (`grid_on8`, `grid_off8`, one run each: ~50 kB, E5-08). Home's Recent row adds one 132 x 132 tile picture (70 KB) for every new design, up to its 50 remembered designs (`home_core.py:31`, `home_ui.py:47`, `:205-229`): bounded at ~3.5 MB, the list Home shows, not a leak. Home's tiles also explain why stock FreeCAD does not grow with new names (it has no such page).

heaptrack (four recorded cycles with four different designs, `heaptrack/leaks.txt`, `base_leaks.txt`): still held at the end, 12.19 MB in Fission and 8.76 MB in stock FreeCAD. Most of both is the window's current pictures (`QImageData::create`: 9.79 / 7.37 MB: the backing store's composition copies and, in Fission, 36 Home tiles of 70 KB made by Python from a timer). Fission's extra: Qt style-sheet render rules for its widgets (597 vs 263 kB), Python dict tables (273 vs 8 kB), `QObject::connectImpl` (106 kB, of which 169 connections from `Gui.getMainWindow()`: E5-06), shiboken's parent / reference bookkeeping for wrappers (~60 kB: E5-07, E5-09), Coin coordinates (61 kB, the grid: E5-08). Both keep 960 `SoFCShape` and 608 `SoBrepPointSet` nodes made by FreeCAD's sketch and part view providers of the closed designs (72 + 46 kB): a small leak in FreeCAD's core, the same with and without Fission.

### 3. Memory given back after a design closes

With all designs closed again (`same10_a`, closed 10): glibc holds 122.6 MB of free memory in
its heap, and the process's RssAnon is 522 MB; `malloc_trim(0)` brings RssAnon down to 476 MB
(**-46 MB**; 34 to 51 MB at the other closed states of this run, 29 to 70 MB across every closed
state of every run). The memory was freed, but glibc kept it. Four designs opened and closed (`multi4`): RssAnon 479 MB after trim, 635 MB before (-156 MB).
Android's allocator (Scudo) releases free pages on its own schedule, so the size of this on the
Quest is not known (a guess: smaller, but a long session's peak stays unless asked).

### 4. Undo

`hook_undo.py` changed pi5_case's first step (Extrude, Length) 25 times, each in its own undo step as a dialog's OK does (`openTransaction`, `recompute`, `commitTransaction`):

| | Fission (`undo25`) | stock FreeCAD (`base_undo25`) |
|-|-|-|
| C heap per undo step (steps 3 to 20) | +6,520 kB (6,498 to 6,536) | +6,468 kB (6,447 to 6,499) |
| after 20 steps (FreeCAD's limit) | +126.2 MB | +138.6 MB |
| per step after the 20th (the oldest is dropped) | +0.1 MB | +0.1 MB |
| after undoing all 20 (now in the redo stack) | +137.3 MB | +142.2 MB |
| after closing the design | all given back | all given back |

Without undo (headless, `py/rebuild_growth.py`) the same change keeps nothing after the first recompute: the 6.5 MB per step is the undo stack holding the old shapes of the 16 rebuilt steps. FreeCAD caps the stack by count only. See E5-02.

### 5. AI tool calls

`hook_ai.py` ran 14 AI tools per cycle through the window's bridge (as the chat panel does:
`get_design`, `inspect_design`, `get_timeline`, `physical_properties`, `check_design`,
`design_advice`, `list_parameters`, three `screenshot`s, `docs_search`, `section_analysis`,
`interference`, `center_of_mass`) on pi5_case, then closed it, three times.

- The first `docs_search` builds the documentation index: +27.1 MB traced in `ai/docs_core.py`,
  kept for the session (S02-10 measured 29.2 MB and a fix for 8.8 MB of it).
- After closing the design, C heap kept per cycle: +84 MB (first cycle, with the index and code),
  then **+10.9 MB and +6.8 MB** (Fission without AI calls: +0.4 MB). Still held after close:
  `ai.actions.verify_actions._SNAPSHOTS` (an entry for the closed design, snapshots S1, S2, S3 of
  both bodies: one more per cycle, as the design reopens with the same name),
  `ai.geometry_facts._KEPT` (12 measured shapes), `extrude._EMPTY`. This is S01-02's mechanism,
  now measured in the window.
- Screenshot answers: 101,924 characters of base64 for the default 1024 x 768 view, 13,908 and
  14,276 for the top and front views. The chat keeps every answer in `Chat.history`
  (`ai/chat_core.py:521`) and sends all of it again with every request (`ai/providers/
  anthropic.py:178-183`, `openai.py:173-179`): 10 screenshots are about 1 MB. Small; listed under
  "checked".

### 6. The caches: what every module keeps

All 194 containers held by a module global of `fission180` (`grep` of `^NAME = {}` / `[]` /
`set()` / `deque(` / weakref containers, then read one by one where they grow) and the nested
per-design state dicts (`_STATE["nodes"][doc.Name]`). Measured at runtime: after opening and
closing 10 designs, the only containers still naming a closed design were
`component_look._STATE` (10 entries) and `grid_ui._STATE["nodes"]` (found by the referrer chains:
`runs/holders.json`); after AI calls also `verify_actions._SNAPSHOTS` and `extrude._EMPTY`.

| kind | containers | what happens to them |
|-|-|-|
| registries filled once at import (commands, tools, tables) | ~60 | fixed size, fine |
| per-design state with a `slotDeletedDocument` / `forget()` | ~70 (30 modules have `forget`) | emptied when the design closes |
| per-design state never emptied on close | `grid_ui._STATE["nodes"]` (a ref'd Coin node), `component_look._STATE`, `marking_menu._filters`, `verify_actions._SNAPSHOTS` / `_LAST` (S01-02), `geometry_facts._KEPT`, `extrude._EMPTY`, `rebuild._LIVE_DOCS`, `undo_fast._quiet` | grow with every design or view (E5-08, E5-09; the AI ones S01-02) |
| bounded shape caches ("newest last", 4 to 40 entries) | `drafting._RESULTS/_UNPLACED/_VOLUMES/_FACE_AT`, `shape_checks._VALID/_FACE_BOXES`, `fillet_sets._RESULTS`, `fillet_robust._STATE`, `hole_snaps._CACHE`, `hover_ghost._CACHE`, `presspull_core._UNMOVED`, `recognize_mesh._FACES`, `draft_walls._CACHE`, `mesh._HEALTH`, `manufacture._SEGMENTS` (64), `simulation_results._CACHE` | bounded, but each entry can be a whole solid or toolpath, and they outlive the design (S04-05, S05-08, S10-13, S12-08; E5-03 for all of them at once) |
| pictures and textures held in Python | `appearance_textures._PIXELS` (18 patterns x 64 KB, also copied into Coin), `appearance_ui._ICONS` (28 px swatches), `surface_analysis._IMAGES` (16 KB), `__init__._ICON_CACHE` (358 QIcons), `sketch_cursor._cache`, `viewcube_ui._LABEL_PATHS`, `tips_ui.Card._pictures` (S15-04), `data_panel_ui._thumbs` (S04-12) | small and bounded, except the last two |
| a `forget()` that nothing calls | `component_look.forget` (`component_look.py:105`), `hover_ghost.forget` (`hover_ghost.py:257`: up to 40 ref'd ghost nodes built from bodies' shapes), `hole_snaps.forget` (`hole_snaps.py:78`: up to 16 shape indexes); `grep -rn` finds no caller outside tests | kept after the design closes (E5-03) |
| Coin nodes held for the session | `appearance_draw._TEXTURES` (one 128 x 128 texture per pattern used), `simulation_glyphs._MODELS` (shared glyph models) | bounded, fine |

### 7. Python's own memory

At start Python's small-object heap (pymalloc) holds 242 MB in Fission and 187 MB in stock
FreeCAD (`sys._debugmallocstats`, 236 and 182 arenas of 1 MiB). Most of it is the 1.78 million
line strings of FreeCAD source that PySide's import check puts into `linecache` (startup.md
E1-01, about 170 MB). Quest mode already empties `linecache` once the start has settled
(`quest_mode.py:468-489`). Measured under Quest mode (`FISSION180_TEST_QUEST_MODE=fake`): after start RSS 442 MB, RssAnon 214 MB, glibc 141 MB, pymalloc 74 MB in 81 arenas, `linecache` 2 files / 24 K characters (desktop: 691 / 438 / 232 / 242 MB, 67.5 M characters), 16 threads.

Python object overhead in big structures, measured in plain Python
(`py/cam_moves_mem.py`, `manufacture_core` loaded from the repository):

- a CAM toolpath as `manufacture_core.moves()` returns it and `manufacture._SEGMENTS` keeps it:
  **621 bytes per move** (a dict of 6 keys, a list, two 3-float tuples, floats): 62.1 MB for
  100,000 moves; the same points as one `array('d')`: 4.8 MB. Reading the G-code first builds
  `parse_gcode()`'s list: 525 bytes per line (52.5 MB for 100,002 lines), dropped after.

## Findings, ranked by expected saving on the Quest

### E5-01 Each desktop 3D view costs ~45-50 MB of its own: on the Quest no design may ever get one (keep Quest mode's guard, and test it)

- **When**: per design opened, and per extra view of a design (Window > New 3D view, Std_ViewCreate);
  held while it is open.
- **Measured** (`hook_views.py`, `runs/views.json`, `base_views.json`): a new **empty** design
  costs +51.2 MB malloc (+27.5 MB RssAnon) and gives back 50.2 MB when closed; a second and a
  third 3D view of the open pi5_case (same geometry, nothing else new) cost **+44.8 and +50.9 MB**
  each in Fission, +37.2 and +44.8 MB in stock FreeCAD. pi5_case's own geometry is 1.68 MB of
  shapes and 8,592 triangles (section 1). Under Quest mode
  (`FISSION180_TEST_QUEST_MODE=fake`, `runs/quest_same6.json`, 6 cycles) the same design costs
  **15.3 MB** (15.2 to 15.3) instead of 58.8 MB, and stays at 15.3 MB on every reopen: Quest mode's
  `quiet_view` / `_gl_event` (`quest_mode.py:174-181`, `:205-...`) keep the view's OpenGL context
  from ever being made. Four designs together under Quest mode (`runs/quest_multi4.json`):
  +84.5 MB instead of +241.5 MB.
- **What the 45 MB is**: the view's OpenGL context and its buffers, which Mesa llvmpipe keeps in
  main memory here. On the Quest a context made by gl4es would hold its own copies (gl-audit
  risk 3: a CPU copy of every buffer) and break gl4es' one-context rule (plan section 2b). Not
  measured on the device.
- **Fix**: none needed in the code today; Quest mode already does it. What is missing is a test
  that keeps it so: any later change that lets a design's view make a context (a new kind of view,
  a split view, a drawing page, a picture-in-picture) silently costs ~45 MB per design on the
  Quest and breaks gl4es.
- **Saving**: ~43.5 MB per open design (58.8 -> 15.3 MB measured), ~45-50 MB per extra view.
- **Risk**: none (a test).
- **Test**: a GUI scenario under `FISSION180_TEST_QUEST_MODE=fake`: open pi5_case, open a
  second view (`Std_ViewCreate`), then assert for every 3D view's drawing widget (the
  `QOpenGLWidget` inside each `Gui::View3DInventorViewer`) that `context()` is None (no context
  was made) and that glibc's bytes in use grew by less than 25 MB from before the
  open (measured 15.3 MB; the desktop's 58.8 MB fails it). Run it in `xr_check.sh` too.
- **Verification (2026-12-14): CONFIRMED (numbers), but it saves nothing new on the Quest and
  half of the test already exists.** Re-derived from the raw runs: empty design 283,124 − 231,930
  = +51,194 kB (`runs/views.json`); 2nd / 3rd view +44,770 / +50,874 kB (stock +37,164 / +44,763);
  Quest mode open − closed of the same cycle 15,153 to 15,260 kB (`quest_same6`); four designs
  +84,530 kB (`quest_multi4`). Corrections: (1) line numbers moved (the file grew 44 lines since
  `cfd329ac`): `quiet_view` is now `quest_mode.py:218-225`, `_gl_event` `:249-263`, the
  `linecache` emptying `:582-587`. (2) A guard test exists: `Fission180Tests/gui/quest_mode_gui.py`
  checks that the design's 3D view never makes its context (`:300-304`, `:354`, `:478`, through
  `_gl_made`, `:248-260`), and it runs in `xr_check.sh` step 4 (`tools/fission180/android/
  quest_mode_check.sh`). What is missing is only a second view (`Std_ViewCreate`) and the memory
  bound. (3) `context() is None` cannot be written: PySide wraps FreeCAD's viewport as a plain
  `QWidget` (the report's own `runs/views.json` `gl_widgets`: "AttributeError ... 'QWidget' object
  has no attribute 'format'"); use `_gl_made` (`QOpenGLWidget::isValid` through ctypes). (4) As a
  ranking: 0 MB new on the Quest; it is a regression guard. Test: safe.

### E5-02 Every undo step keeps the old shapes of every step it rebuilt: 6.5 MB a step here, 126 MB at FreeCAD's 20

- **When**: per change that rebuilds part of the timeline, kept while it is among the last 20
  undo steps (FreeCAD's `MaxUndoSize`, default 20, `src/Gui/Document.cpp:540`), and the same again
  in the redo stack after an Undo.
- **Measured** (`hook_undo.py`, `runs/undo25.json`, `base_undo25.json`): pi5_case's first step
  (Extrude, Length) changed 25 times, one undo step each (`openTransaction` / `recompute` /
  `commitTransaction`, as a dialog's OK does): **+6,520 kB of C heap per step** (median of steps 3
  to 20, range 6,498 to 6,536), +126 MB after 20 steps; from step 21 on +0.1 MB per step (FreeCAD
  drops its oldest). Stock FreeCAD: 6,468 kB per step, +139 MB at 20: the cost is FreeCAD's, Fission
  adds nothing. After undoing all 20: still +137 MB (the redo stack holds the newer shapes); closing
  the design gives it all back. Headless, without undo, the same change kept nothing after the
  first two recomputes (`py/rebuild_growth.py`: +4,085 and +362 kB, then +34, +6, +6, +1, 0, +5 kB
  per recompute), so it is the undo stack. `Shape.MemSize` gives 1.3 MB for the 16 rebuilt steps;
  one rebuild of them allocates 6.56 MB of new shape data that stays while the old shapes are
  still referenced (`py/elementmap.py`); the element maps' names are 79 KB of text (3,184 entries;
  the C++ structures around them were not measured).
- **Why it matters on the Quest**: it scales with the design and with the number of steps a change
  rebuilds. A design ten times this size, edited near the start of its timeline, holds about
  1.3 GB in its undo stack (scaled, not measured). FreeCAD only counts steps
  (`src/App/Document.cpp:497-501`); its memory limit `UndoMemSize` is stored but never used
  (`setUndoLimit`, `:707-710`; no reader but `getMemSize`, `:1673`).
- **Fix**: there is no change that keeps 20 full steps for less memory without work in FreeCAD's
  core, so two parts:
  1. (Luca's decision: it changes behaviour on big designs) on the Quest, bound the undo stack by
     memory as well as by count: after each commit, while the steps' memory is above a budget
     (say 400 MB) and more than 5 steps are kept, drop the oldest. The memory of a step is
     measured as glibc/Scudo bytes in use before and after its commit (FreeCAD's own
     `Transaction::getMemSize`, `src/App/Transactions.cpp:108`, counts property sizes, not the
     shapes' real cost: check before using it). Fusion's own undo limit was not checked.
  2. (W3, FreeCAD core, no behaviour change) look at what the 6.5 MB per rebuild is (5x what
     `Shape.MemSize` reports; a guess: pcurves, history, element maps, boolean result data) and whether
     the copy kept for undo can drop what can be recomputed (triangulation of shapes that are not
     shown, maps rebuilt on restore). Not measured in detail here.
- **Saving**: up to ~120 MB for this small design at 20 steps; for big designs hundreds of MB (1.
  caps it at the budget).
- **Risk**: 1. changes how far back Undo goes on big designs (that is the trade); Fission's
  `undo_fast` ledger follows FreeCAD's stack by count (`undo_fast.py:115-133`) and must follow
  dropped steps too. 2. high (core).
- **Test**: `hook_undo.py` as a headless/GUI check: 25 changes, bytes in use per step, steps kept;
  with the budget, the stack never exceeds it and keeps at least 5; `undo_fast` unit tests and the
  undo scenarios (`undo_*`, `redo_*`) unchanged.
- **Verification (2026-12-14): CONFIRMED (cost); fix part 1 cannot be done from Fission's
  Python.** Raw data re-derived (`runs/undo25.json`: steps 3-20 +6,498 to +6,536 kB; undo_20 −
  undo_0 = +126,196 kB; undone_all +137,258 kB). New, without the GUI (`E5-memory-verify/
  undo_headless.py`, `freecadcmd`, UndoMode 1, the same 25 transactions, two runs):
  **+5,088 kB per step** (5,083 to 5,107), +103.9 MB at 20 steps, `clearUndos()` gives back
  ~100 MB (`runs/undo_headless.txt`). So ~78 % of the 6.5 MB is App-level undo data (shapes),
  ~1.4 MB per step is the GUI's; part 2's investigation can start headless. Part 1 needs a
  FreeCAD core patch (`FISSION180:` + `core-patches.md`), which the finding does not say: Python
  has no way to drop the oldest step or change one document's cap (`src/App/Document.pyi`:
  `undo`, `redo`, `clearUndos` only; `setMaxUndoStackSize` is C++, set once from `MaxUndoSize`
  when the Gui document is made, `src/Gui/Document.cpp:540`), and `_commitTransaction` drops at
  most ONE step per commit (`if`, not `while`, `src/App/Document.cpp:498`), so lowering the cap
  later never shrinks a full stack. `Transaction::getMemSize` returns 0
  (`src/App/Transactions.cpp:108-111`): unusable, as the report suspected. Behaviour change:
  Luca's decision, as stated.

### E5-03 Nothing gives memory back when a design closes or when Android asks: one release path for every cache

- **When**: all session long. Android sends `onTrimMemory` (UI hidden, running low, critical)
  and kills the app with the largest footprint when memory is short; Fission has no handler for
  it (`grep -rn "onTrimMemory\|onLowMemory\|applicationStateChanged\|malloc_trim"` in
  `src/Mod/Fission180` and `tools/fission180/android`: only `derive_ui.py:896`, which re-checks
  Derive sources on activation). And ~40 module-level caches (section 6) are emptied only when
  full or never; 30 modules have a `forget()`, each wired (or not) on its own.
- **Measured / reported**: after AI tool calls, +6.8 to +10.9 MB kept per design reopen (section
  5, S01-02); Draft's caches 56 MB per drag session (S04-05); fillet caches 11.8 MB after close
  (S05-08); tooltip pictures 249 KB each, up to 94 MB (S15-04); AI documentation index 27.1 MB
  (section 5, S02-10, rebuilt in ~0.5 s); Data Panel pictures 36 KB per design listed (S04-12);
  the grid nodes and the other per-design leftovers (E5-08, E5-09); plus the freed memory glibc
  keeps (E5-04).
- **Fix** (behaviour identical: every one of these is a cache that refills on demand):
  1. `fission180/memory.py` (new): `register(name, clear, scope)` with scope "design" (called with
     the closed design's name) or "session"; `release(reason)` runs them, never letting an
     exception out (one `[Fission 180]` line each), then `gc.collect()` and E5-04's purge.
  2. One App document observer: `slotDeletedDocument` -> `release("design closed", name)` on the
     next event-loop turn (not inside FreeCAD's delete). Each module registers its existing
     `forget(doc_name)` instead of keeping its own observer; the ones with none get one
     (`grid_ui`, `component_look`, `verify_actions`/`geometry_facts` via `executor.forget(name,
     closed=True)`, `drafting`, `fillet_sets`/`fillet_robust`, `presspull_core`,
     `recognize_mesh`, `hole_snaps`, `shape_checks`).
  3. On the Quest, the app shell (W4) forwards `Activity.onTrimMemory(level)` to the Qt thread,
     which calls `release("trim", level)`: at `TRIM_MEMORY_UI_HIDDEN` and above, also the session
     caches (the AI documentation index, tooltip and Data Panel pictures, `linecache`,
     `QPixmapCache.clear()`, every bounded shape cache). On the desktop, nothing calls this.
- **Saving**: whatever the session filled: tens of MB in a normal session, a few hundred MB in
  the worst cases above; most of all, it keeps Fission from being the app Android kills.
- **Risk**: low. The first use after a release recomputes what the cache held (a slower first
  preview or docs search). Keep `release` off the VR frame path.
- **Test**: unit test of `memory.py` (registration, a failing clear does not stop the others);
  a GUI scenario that fills caches (an expanded tooltip, a `docs_search`, a fillet preview),
  closes the design and checks every registered design-scope cache holds nothing for it, then
  calls `release("trim")` and checks the session caches are empty and the next docs search
  still answers; on the headset, `adb shell am send-trim-memory <package> RUNNING_CRITICAL`
  with `dumpsys meminfo` before / after.
- **Verification (2026-12-14): CONFIRMED as a gap; the Android half is weaker than written.**
  `grep` finds no trim / low-memory handling (only `derive_ui.py:896`); `component_look.forget`,
  `hover_ghost.forget`, `hole_snaps.forget` have no caller outside tests; `executor.forget(name,
  closed=True)` runs only when the AI itself closes a design (`ai/actions/document_actions.py:262`).
  `ai3_trace` re-derived: +10,854 then +6,816 kB per reopen. Corrections: (1) the Fission APK is
  minSdk = targetSdk = 34 (`tools/fission180/android/app/check_apk.sh:78-80`), and Android's
  `ComponentCallbacks2` reference (developer.android.com, read 2026-12-14) says of
  `TRIM_MEMORY_RUNNING_CRITICAL` / `RUNNING_LOW` / `RUNNING_MODERATE` / `MODERATE` / `COMPLETE`:
  "Apps are not notified of this level since API level 34", and of `onLowMemory`: "Since API level
  34 this is never called". So while Fission is in front it gets **no warning** before the
  low-memory killer; only `UI_HIDDEN` (headset off / app left) and `BACKGROUND` arrive. The
  protection has to come from Fission itself: release after a design closes and after big
  temporary work, plus a slow self-check (e.g. every 10 s: `/proc/self/status` RssAnon or
  `ActivityManager.getMemoryInfo()` against a budget). The headset test with `am send-trim-memory
  ... RUNNING_CRITICAL` checks a level the system never sends this app: use `HIDDEN` /
  `BACKGROUND`. (2) 26 modules define `forget` (`grep -rln "^def forget"`), not 30. (3)
  `hover_ghost.forget(name)` calls `hide()` first whatever design the shown ghost is of
  (`hover_ghost.py:257-259`): registered as is, closing one design would take another design's
  hover ghost away; hide only when `_STATE["object"]` is of the closed design. (4) 38 modules
  already have their own `slotDeletedDocument`; the registry is a refactor; the smallest
  behaviour-identical step is wiring the un-called `forget`s, `grid_ui`, `component_look` and
  `executor.forget(name, closed=True)` to design close. Fix otherwise safe (caches refill).

### E5-04 The memory freed when a design closes stays in the process: 30-50 MB each time here

- **When**: after every design close (and after any big temporary work: a preview, a mesh, an
  analysis).
- **Measured**: in every closed state of every cycle run, `malloc_trim(0)` lowered RssAnon by
  29 to 70 MB (`same10_a`: 34 to 51 MB; 10 cycle runs, every closed state); after four designs
  closed, by 156 MB (`multi4`: 635 -> 479 MB). The memory was already freed (glibc's bytes in use
  had dropped: `same10_a` closed 10 holds 122.6 MB of free space in a 354 MB heap); glibc just
  keeps the pages. Under Quest mode the gap is smaller (`quest_same6`: 9 to 14 MB per closed
  state) because the 3D view's buffers are gone.
- **Fix**: at the end of E5-03's `release()`, give free memory back: on Linux glibc
  `ctypes.CDLL(None).malloc_trim(0)`; on Android bionic `mallopt(M_PURGE, 0)` (`M_PURGE` = -101,
  `<malloc.h>`; Scudo returns its cached free pages; to check on the device which API level
  first has it, and whether `M_PURGE_ALL` is better). Called after a design closes and on
  `onTrimMemory`, never per frame.
- **Saving**: 30-50 MB returned to the system after each close here (glibc); on the Quest a guess:
  less (Scudo releases on its own schedule), but the peak of a long session is given back when it
  matters.
- **Risk**: none for behaviour; a few milliseconds per call (not timed here: time it in the fix's
  test); the next allocations fault pages in again.
- **Test**: the E5-03 scenario reads `/proc/self/status` RssAnon before the close and after the
  release: the drop must be at least the size of the closed design's measured cost.
- **Verification (2026-12-14): CONFIRMED on the desktop; on the Quest it is ~10 MB a close, not
  30-50.** `same10_a` closed_10 re-read: 122,573 kB free in a 354,312 kB arena, RssAnon 522,444 ->
  476,112 kB. Per-run ranges of the gap at closed states: cycle runs 28.8 to 69.0 MiB (heaptrack
  runs down to 5.7). The Quest-relevant number is Quest mode's: **8.5 to 13.3 MiB** per closed
  state (`quest_same6`), falling each cycle; most of the desktop gap was the freed 3D-view buffers
  (E5-01), which the Quest never has. Time, measured in the real process after a design closed
  (`E5-memory-verify/hook_trim_time.py`, `runs/desktop_trim_time.json`, 4 closes): **7.0 to 9.0 ms**
  per `malloc_trim(0)` here, giving back 54 to 66 MB. bionic: `M_PURGE` (-101) since API 28,
  `M_PURGE_ALL` (-104) since API 34 (NDK r26b `sysroot/usr/include/malloc.h:190-206`), no
  `malloc_trim`; with minSdk 34 both exist. Fix safe (off the frame path).

### E5-05 A CAM toolpath is kept as one Python dict per move: 621 bytes a move, up to 64 toolpaths

- **When**: per operation shown or simulated in MANUFACTURE (`manufacture_ui.py:355`
  `cam.segments(op)` for the view, `manufacture.py:1820` for Simulate), then kept: `_SEGMENTS`
  holds up to 64 toolpaths for the session (`manufacture.py:1294-1311`, emptied only past 64).
- **Evidence**: `manufacture_core.moves()` (`manufacture_core.py:1767-1798`) makes, per move, a
  dict of six keys with a list of 3-float tuples; `parse_gcode()` (`:1706-1728`) first makes a
  tuple and a dict per G-code line. Simulate then adds a 6-tuple per straight piece
  (`manufacture_sim.py:157-188`, `self.steps`).
- **Measured** (`py/cam_moves_mem.py`, 100,000 straight cuts, tracemalloc): kept **62.1 MB**
  (621 bytes per move); the same points as one `array('d')`: 4.8 MB; `parse_gcode`'s transient
  list 52.5 MB on top while reading. A 3D surface or adaptive toolpath has 10^5 to 10^6 moves
  (a guess from typical CAM output; not measured here): 62 to 620 MB per toolpath kept.
- **Fix** (same numbers everywhere): keep a toolpath as a small class with parallel compact
  arrays: points in one `array('d')` (x, y, z), per move an offset into it, a kind code
  (`array('b')`), feed, length and dwell (`array('d')`), line (`array('i')`), plus a
  `__getitem__` / iteration that yields the same dict view for the few readers that want one
  (`manufacture_view.show_paths` `manufacture_view.py:284-306`, `manufacture_sim.Playback`).
  Parse the G-code as a generator (no full list). Cap `_SEGMENTS` by total moves rather than by
  64 entries, and register it with E5-03.
- **Saving**: ~56 MB per 100,000 moves kept (62.1 -> ~6 MB), and the 52.5 MB parse peak.
- **Risk**: medium: every reader of `seg["points"]` etc. must see the same values; the view's
  400,000-point cap (`manufacture_view.py:24`) and Simulate's timing must not change.
- **Test**: unit tests of `manufacture_core.moves` (old dicts vs the compact view on the same
  G-code, every field equal, arcs and drilling cycles included); the MANUFACTURE GUI scenarios
  (show toolpaths, Simulate) with identical counts in `manufacture_view.STATE["counts"]`; a
  memory check: 100,000 moves under 10 MB.
- **Verification (2026-12-14): CONFIRMED.** `py/cam_moves_mem.py` re-run twice (python 3.13):
  621.4 / 621.5 B per move kept, 524.9 / 525.0 B per line parsed, points as `array('d')` 4,800,048
  B. Code as quoted (`manufacture.py:1294-1311`, `manufacture_core.py:1706-1728`, `:1767-1798`,
  `manufacture_sim.py:157-188`). Corrections: the compact form with the listed per-move arrays is
  ~8 MB per 100,000 moves (4.8 MB points + ~3.3 MB offset, kind, feed, length, dwell, line), ~6 MB
  only if each move's start point is shared with the previous move's end; `_SEGMENTS` holds 65
  entries then empties all (`> 64`, `:1305`) and is never emptied on design close. Readers that
  must see the same dicts: `manufacture_view.show_paths`, `manufacture_sim.Playback`,
  `manufacture.py:1577` (`path_stats`), and GUI scenarios that index `core.moves()` directly
  (`book_cam_feeds.py:44`, `book_cam_book_projects.py:307`). The 10^5-10^6 moves per toolpath is
  a guess. Fix safe if the view yields identical dicts (medium risk, as stated).

### E5-06 Every `FreeCADGui.getMainWindow()` keeps 144 bytes, and Fission calls it ~10 times a second while idle

- **When**: idle, all session long (and more while working).
- **Evidence**: FreeCAD's `WrapperManager::addQObject` (`src/Gui/PythonWrapper.cpp:401-439`),
  which `Gui.getMainWindow()` runs every time (`Gui::MainWindowPy::createWrapper`, seen in
  heaptrack's stacks), connects the main window's `destroyed` signal to the wrapper's helper object
  again on every call (`:438`) and never disconnects it while the window lives. Fission has 141
  `Gui.getMainWindow()` calls; counted while idle with pi5_case open (`hook_mainwindow.py`,
  `runs/mainwindow.json`): **297 calls in 30.1 s (9.9 a second)**, from `shell.py:61` (238 of
  them over the run), `titlebar_ui.py:67` (154), `doc_tabs.py:23` (110), `home_ui.py:1512` (33),
  `orbit_ui.py:680` (15). Stock FreeCAD idle: 0 calls.
- **Measured**: 50,000 calls kept **7,031 kB: 144 bytes per call**, in Fission and in stock
  FreeCAD alike (`base_mainwindow.json`). heaptrack (`heaptrack/leaks.txt`): 169 connections
  from `sGetMainWindow` -> `addQObject` -> `QObject::connectImpl` still held after the four
  recorded cycles.
- **Cost**: 9.9 calls a second x 144 bytes = 5.1 MB an hour while idle, 41 MB over an 8-hour
  session, never given back; more while menus, VR panels and timers are busy.
- **Fix** (both keep behaviour identical):
  1. Fission: one accessor `fission180.main_window()` that keeps the wrapper it got the first time
     and returns it while `shiboken6.isValid(wrapper)` (the main window lives for the whole
     session); the 141 call sites use it (a mechanical change; `shell._main`, `titlebar_ui._main`,
     `doc_tabs._area`, `home_ui._area` first).
  2. FreeCAD core (a `FISSION180:` patch, `docs/fission180/core-patches.md`): in `addQObject`, make
     the `obj -> destroyed -> deleteLater` connection only when the helper object is created (move
     `:438` inside the `if (PyW_invalidator == nullptr)` branch). That fixes every other caller too.
- **Saving**: ~5 MB an hour of a session (all of it); a little CPU per call (no new wrapper, no
  `findChild` over the helper objects).
- **Risk**: low. 1: a wrapper kept across a main-window re-creation would be stale (FreeCAD never
  re-creates it; the validity check covers it). 2: the core change must keep one helper per
  wrapper and still invalidate the wrapper when the window goes.
- **Test**: GUI: call `Gui.getMainWindow()` 50,000 times and check glibc bytes in use grow by less
  than 100 kB (with the core patch); count calls for 30 s idle with a design open, expect under 1 a
  second (with the accessor). All GUI scenarios unchanged.
- **Verification (2026-12-14): CONFIRMED, and ~25-30x UNDERSTATED for the Quest: VR hits it ~3.4
  times every frame.** Code as quoted (`PythonWrapper.cpp:438` runs on every call; nothing disconnects it).
  Re-measured under Quest mode with VR running (`FISSION180_TEST_QUEST_MODE=fake`, the pretend
  headset of `Fission180Tests/gui/fake_xr.py`, pi5_case open, idle; `E5-memory-verify/
  hook_vr_rates.py`, `hook_vr_growth.py`, `runs/quest_vr_*.json`): **1.18 `getMainWindow()` calls
  per VR frame** in three 20 s windows (4,194 / 4,273 / 4,195 calls; 207.6 a second at the
  fake's 178 frames a second), almost all from `vr_keyboard.py:125` (`_main_window`, called by
  `Keyboard._find` at `:206` every frame while no text field has the focus, i.e. nearly always)
  and `vr_windows.py:257` (`shown_windows`, every `SCAN_EVERY` = 0.1 s); then `shell.py:61`,
  `doc_tabs.py:23`, `titlebar_ui.py:67`. Bursts of 20,000 calls, twice each: `getMainWindow()`
  **144.0 B/call**, and `view.graphicsView()` **144.0 B/call** too (the same leak through
  `src/Gui/View3DPy.cpp:2775` -> `fromQWidget`), which `vr_pointer.Pointer.widget()` calls on each
  laser move / press over the 3D view (`vr_pointer.py:321`, used at `:356`, `:416`, `:423`, `:443`,
  `:467`; 0 calls in the idle fake run, where the laser is not on the view). glibc bytes in use
  per VR frame: **450 to 466 B** as Fission is, **272 to 294 B** with VR's two look-ups answered
  from one kept wrapper (in the test process only): the accessor saves ~170 B per frame. The
  rest is the same leak again: heaptrack attached for 20 s of idle VR frames after that change
  (`hook_vr_heaptrack.py`, `heaptrack/vr_idle_leaks.txt`, 3,705 frames): **1.04 MB kept in all,
  ~1.01 MB of it `QObject::connectImpl` from `WrapperManager::addQObject`**: 8,224 calls from
  `View3DInventorPy::graphicsView()` (**2.22 per frame**) and 163 from `getMainWindow()` (timers).
  The per-frame `graphicsView()` calls are `vr_keypad.Keypad._find` (`vr_keypad.py:288-296`):
  `focus_field(view)` calls `view_widgets(view)` (`:154`) whenever no widget has the focus (on the
  Quest, nearly always) and `view_box(view)` calls it again (`:121`, `:294`). So **in idle VR this
  one FreeCAD bug is ~3.4 leaked connections per frame, ~490 B per frame, essentially all of the
  C-heap growth**: on the headset ~130 MB per hour at 72 Hz, ~160 MB per hour at 90 Hz (scaled
  from the per-frame counts; the per-second callers counted once), over 1 GB in an 8-hour day,
  never given back (not 5.1 MB per hour).
  Fix order: the core patch (one line moved, `PythonWrapper.cpp:438` into the `nullptr` branch)
  fixes every caller at once and should come first; then keep the wrappers in
  `vr_keyboard._main_window`, `vr_windows._main_window`, `vr_keypad.view_widgets` (per view) and
  `vr_pointer.Pointer.widget` (also CPU: no wrapper, no `findChild` per call). Accessor risk the finding missed: unit
  tests put fakes in `FreeCADGui.getMainWindow` (`Fission180Tests/unit/test_quest_mode_steps.py:105`,
  `test_smoke_fake_freecad.py:154`); a module-level cache must notice that the function was
  replaced (keep the function it came from beside the wrapper) or a test gets the previous
  test's fake. Fix safe with that.

### E5-07 The browser leaks one Qt iterator per selection change and per refresh (and they slow Qt down)

- **When**: every selection change (`_sync_selection`, `browser_ui.py:1786-1820`), every browser
  rebuild (`_rebuild`, `:1517-1532`), every rename / Find / eye click that looks a row up
  (`item_for`, `:1570-1574`; `labels`, `row`). In VR, every pick.
- **Evidence**: `_items()` (`browser_ui.py:1564-1568`) makes a `QTreeWidgetItemIterator(self)`.
  PySide6 6.8.3 keeps every such iterator alive as a child of the tree it was made on, and `it +=
  1` adds a reference of its own (`py/iter_leak.py`: 100 iterators made and dropped -> 100 still
  alive; refcount 3 -> 4 after one `__iadd__`). A live iterator stays registered with the
  tree's model, which updates every one of them when rows are taken out (the slowdown measured
  below; whether the browser's `clear()` in `_rebuild` walks them too was not measured).
  Same pattern in `materials_ui.py:322`.
- **Measured**: in the window (`hook_select.py`, `runs/select_iter.json`): 88 selection changes
  -> +83 live iterators; 10 recomputes -> +15. Per open/close cycle +23 (every run, Quest mode
  included). Per leaked iterator (`py/iter_leak2.py`, plain PySide6 6.8.3): **406-422 bytes** of
  C heap plus its Python wrapper; and taking out and putting back 200 rows went from 0.3 ms
  (no leaked iterator) to 2.9 ms (1,000), 27 ms (11,000) and 140 ms (61,000).
- **Fix** (same rows, same order): walk the tree without an iterator, pre-order as
  `QTreeWidgetItemIterator` does: a stack of `topLevelItem(i)`, then each item's `child(j)` in
  order. Or keep the iterator and `shiboken6.delete(it)` in a `finally` of the generator (also
  when a caller stops early). The same in `materials_ui.py:322`.
- **Saving**: ~0.5 KB per selection change and refresh, for the whole session; a VR session with
  thousands of picks keeps MBs and makes every later browser row removal slower.
- **Risk**: low: the order must stay pre-order (tests compare `labels()`).
- **Test**: GUI: select 50 objects one after another and refresh 10 times; the number of live
  `QTreeWidgetItemIterator` objects (`gc.get_objects()`) does not grow; the browser scenarios
  (`browser_*`, `labels()` order) unchanged; unit test of the walk on a small tree against
  `QTreeWidgetItemIterator`'s order.
- **Verification (2026-12-14): CONFIRMED, also under Quest mode.** `py/iter_leak.py` re-run with
  FreeCAD's own PySide6 6.8.3 / python 3.11.14 (offscreen): "100 iterators made and dropped (no
  +=): 100" alive, so the constructor (the iterator kept as the tree's child) leaks, not `+=`.
  Under Quest mode with VR running (`E5-memory-verify/hook_vr_rates.py`,
  `runs/quest_vr_rates.json`): 88 selection changes, live iterators 73 -> 155 (+82); three
  open/close cycles +34. `_items()` is used 5 times in `browser_ui.py`; 113 test files call
  `.labels()`, so the walk order is well covered. Fix safe.

### E5-08 The layout grid of every design ever opened stays in memory

- **When**: per design opened (one grid per design name), kept for the session.
- **Evidence**: `grid_ui.draw()` stores a ref'd node per design, `_STATE["nodes"][doc.Name] =
  node` (`grid_ui.py:271-273`), and only `_detach()` (`:151-168`) unrefs it, called when the same
  design's grid is redrawn (`:196`) or the grid is switched off (`:476-478`). The module's only
  observer watches sketches being opened (`_GuiWatch.slotInEdit`, `:442-452`): nothing runs
  when a design closes. Seen at runtime: after 5 different designs opened and closed,
  `grid_ui._STATE["nodes"]` held 5 `SoSeparator`s keyed `pi5_case_1` ... `pi5_case_5`
  (`runs/holders_diff.json`, referrer chain); one more `pivy.coin.SoSeparator` per new design
  name in every different-file run.
- **Measured**: 697 points and 348 line segments per design (`hook_grid.py`, `grid_on8`: 8 nodes for 8 closed designs); per-cycle growth 1,078 kB with the grid, 1,028 kB with it off (`grid_off8`); about 50 kB per design (one run each: approximate).
- **Fix**: a `slotDeletedDocument` (or E5-03's registry) that pops the closed design's node and
  `unref()`s it (the views it was in are gone: no `removeChild` needed). Same grid on screen.
- **Saving**: ~50 kB per design opened in a session (a node with its coordinates and Coin's caches).
- **Risk**: none.
- **Test**: GUI: open and close three designs with different names; `grid_ui._STATE["nodes"]`
  is empty; the grid scenarios (`grid_*`) unchanged.
- **Verification (2026-12-14): CONFIRMED, also under Quest mode.** Code as quoted
  (`grid_ui.py:151-168`, `:271-273`, `:442-452`, `:476-478`). Run here under Quest mode
  (`runs/quest_vr_rates.json`): after `pi5_case_1..3` were opened and closed,
  `grid_ui._STATE["nodes"]` = `['pi5_case_1', 'pi5_case_2', 'pi5_case_3']`. A reused name is
  cleaned by the next `draw()` (`_detach` first), so only new names pile up. `unref()` is safe
  whether or not FreeCAD has already destroyed the views (a parent still holding it keeps it
  alive). The ~50 kB is one run each: approximate. Fix safe.

### E5-09 Small per-design leftovers: the right-click menu's view list, the Active Component look

- **When**: per design (per 3D view) opened, kept for the session.
- **Evidence**: `marking_menu._install` appends every 3D view's GL widget to `_filters`
  (`marking_menu.py:386-390`) and only `disable()` empties it (`:408-414`): +1 per design in every
  run (0 -> 10 in `same10_a`, `diff10_a`), each a PySide wrapper of a widget Qt has deleted.
  `component_look.update` does `_STATE.setdefault(doc.Name, {})` (`component_look.py:71`); its
  `forget()` (`:104-105`) has no caller (`grep -rn "component_look.forget"`: none): +1 entry per
  design name, holding the override `SoMaterial` nodes when a component was active at close.
  Under Quest mode two `QOpenGLWidget` wrappers per cycle stay (`quest_same6` types).
- **Measured**: about 0.1 to 1 KB per design each (a wrapper, a dict; the material nodes when
  present); the 47 weak references per cycle that grow with them.
- **Fix**: in `_install`, drop widgets `shiboken6.isValid()` says are gone before appending;
  call `component_look.forget(name)` from E5-03's design-closed release.
- **Saving**: small (KBs per design); listed so the leak checks of E5-03's test pass clean.
- **Risk**: none.
- **Test**: in E5-03's scenario: after closing three designs, `marking_menu._filters` holds only
  live widgets and `component_look._STATE` has no closed design.
- **Verification (2026-12-14): CONFIRMED (small).** Quest mode, three designs closed
  (`runs/quest_vr_rates.json`): `marking_menu._filters` 6 entries, 0 valid (`shiboken6.isValid`),
  two per design; `component_look._STATE` keys `pi5_case_1..3`. `_install` runs on every
  `subWindowActivated` and its `_view_widgets()` calls `Gui.getMainWindow()` each time
  (`marking_menu.py:351`, E5-06). Fix safe.

## Already reported by other agents (cross-checked here, not repeated)

| finding | memory it keeps | checked here |
|-|-|-|
| E1-01 `linecache` holds FreeCAD's source (startup.md) | ~164 MiB | measured again: 67.5 M characters in 67 files at start; Quest mode empties it (`quest_mode.py:468`) (Quest mode: 2 files, 24 K characters after start) |
| S01-02 AI snapshots keep every body's solid, after close | ~1.8 MB per version of a 306-face part, up to 20 | confirmed in the window: +6.8 to +10.9 MB per reopen with AI calls (section 5) |
| S02-10 AI documentation index | 29.2 MB | measured 27.1 MB traced after the first `docs_search` |
| S04-05 Draft's caches | 56 MB per drag session | not re-measured; part of E5-03 |
| S04-09 the closed Derive dialog keeps copies of its source's bodies | 1.11 MB per 406-face body | not re-measured; part of E5-03 |
| S04-12 Data Panel card pictures | 36 KB per design listed, never dropped | code read: `data_panel_ui.py:999`, `:1507-1520` |
| S05-08 fillet caches after close | 11.8 MB | part of E5-03 |
| S10-10 a Remove step keeps a deep copy of its body | 0.94 MB per 486-face body, per step | not re-measured |
| S10-13 Press Pull / mesh caches after close | ~15 MB (estimate) | part of E5-03 |
| S12-08 simulation results per study, with a Python copy of every node | +32 MB for 130,000 nodes | not re-measured |
| S15-04 tooltip pictures | 249 KB each, up to 94 MB | not re-measured |
| S15-08 Sketch Text keeps every font's outlines | 8.4 MB for 11 fonts | not re-measured |
| S16-05 / S16-06 VR panel pictures (padded, kept while closed) | ~16 MB of panel textures (-> ~6 MB) | not re-measured |
| E3-02 pivy field lookups leak 44 bytes each | per frame | seen here too: `pivy/coin.py:3442` +1,390 blocks over 9 cycles |
| E3-11 the drawn controllers keep three 1024 x 1024 textures each | 18 MB CPU (computed) | not re-measured |
| gl-audit risk 3: gl4es keeps a CPU copy of every buffer | +128 MiB on a test scene | not re-measured; see E5-01's note |

## Checked and fine

- **VR does not copy the design's geometry**: `vr_scene.py:453-481` keeps search paths (ref'd
  and unref'd, `:221-224`), not copies of nodes. `vr_view.py` deletes its state on
  `slotDeletedDocument` (`:682`).
- **Widgets and QObjects do not grow** over 10 open/close cycles: 1,290 widgets and 3,990
  QObjects under the main window in every closed state, in every run.
- **Coin node references**: 27 `.ref()` calls in Fission; the four modules with more `ref()` than
  `unref()` hold shared, fixed-size nodes (`appearance_draw._TEXTURES`, `simulation_glyphs._MODELS`)
  or call `unref` elsewhere (`vr_scene.py`); `sketch_scale_tool.py`'s `ref()` is a method of its own.
- **The AI activity list** is capped at 200 lines of text (`ai/bridge.py:802-805`); the report
  log `RECENT` at 200 (`__init__.py:114-122`).
- **undo_fast's ledgers** follow FreeCAD's undo stack (`undo_fast.py:115-133`): at most 20 small
  dicts per design, dropped with the design (`:337`).
- **The chat history** grows with a conversation, ~100 KB per default screenshot; `reset()` empties
  it (`ai/chat_core.py:557-561`).
- **Fission per open design**: no measurable cost of its own (section 1).
- **Threads**: 19 at start, 23 once a design was opened, 23 after ten cycles: no thread leak.

## Not measured / open

- The real Quest: Scudo instead of glibc, gl4es instead of Mesa, VR's one GL context. The
  per-design and per-cycle numbers that come from the desktop 3D view do not transfer (section 1,
  E5-01). A run on the headset with `dumpsys meminfo` per cycle is the check.
- Large designs: the samples are small (17 to 54 objects). Shape and Coin memory grow with
  faces; the leaks above do not depend on the design's size, except the AI snapshots (S01-02)
  and undo (E5-02), which grow with it.
- How long `malloc_trim` / `mallopt(M_PURGE)` take on a big heap (E5-04), which part of an undo
  step's 6.5 MB is what (E5-02), Fusion's own undo limit, and Scudo's behaviour after a design
  closes.
- CAM, simulation, drawings and sketches were not opened in the cycles (their caches are covered
  by reading the code and by the sweeps).

## Reproduce

All in `.fission180-cache/quest-native/E5-memory/`:

- `run.sh LABEL` (Fission) and `run_base.sh LABEL` (stock FreeCAD): one start under xvfb with a
  throw-away profile; the experiment is chosen by `E5_MODE` (`cycle`, `multi`, `hook` with
  `E5_HOOK=hook_*.py`), `E5_DESIGNS` (paths separated by `:`), `E5_CYCLES`, `E5_TRACEMALLOC=N`.
  `batch*.sh` hold the exact command lines used; `designs/` the ten renamed copies of pi5_case.
- `summarize.py LABEL` prints one run; `table.py LABEL...` the per-cycle table.
- Hooks: `hook_holders.py` (who holds what grew), `hook_attrib.py` (where one design's memory
  goes), `hook_views.py` (the 3D view's own cost), `hook_undo.py`, `hook_ai.py`, `hook_select.py`
  (iterators per selection change), `hook_grid.py` (the grid nodes, with `E5_GRID=off`),
  `hook_heaptrack.py` (heaptrack attached after two warm-up cycles; heaptrack 1.5.0 was installed
  in the sandbox with apt for this; `heaptrack/leaks.txt` and `base_leaks.txt` are
  `heaptrack_print --print-leaks` of the Fission and stock runs), `hook_mainwindow.py`
  (`Gui.getMainWindow()` calls per second and bytes per call). Quest mode runs: the same scripts
  with `FISSION180_TEST_QUEST_MODE=fake` (`quest_same6`, `quest_multi4`).
- `py/iter_leak.py`, `py/iter_leak2.py` (the iterator leak in plain PySide6 6.8.3, offscreen),
  `py/cam_moves_mem.py` (CAM moves), `py/elementmap.py` and `py/rebuild_growth.py` (headless
  `freecadcmd`: shape and element-map sizes, memory per recompute without undo).
- Raw results: `runs/*.json` and `runs/*.log`.

## Verification (2026-12-14)

Adversarial check of this report on the same machine (4 shared x86_64 cores, load 2.2 to 3.0,
Mesa llvmpipe, Xvfb), the same FreeCAD 1.1.4 AppImage and today's tree. The report's probe
(`E5-memory/e5probe.py`, `Probe0`, `apprun.sh`) was run read-only from a runner of its own;
everything new is in `.fission180-cache/quest-native/E5-memory-verify/`. No source file was
changed. Each finding above has its verdict under it.

### In plain words (for Luca)

The report's numbers hold: I re-read every raw file it quotes and re-ran the cheap measurements
(CAM moves, the Qt iterator leak, the per-call leak of FreeCAD's main-window function) and got
the same bytes. But it measured the PC with no headset running, and that hid the biggest memory
problem on the Quest:

1. **In VR, FreeCAD's small per-call leak (E5-06) happens about 3.4 times every frame**, not 10
   times a second. Two VR helpers ask FreeCAD for "the 3D view's widget" twice a frame (the number
   pad, `vr_keypad.py`) and for "the main window" once a frame (the keyboard, `vr_keyboard.py`);
   each answer leaves 144 bytes behind. Measured with the pretend headset: that is essentially
   all of the memory VR piles up while you just look around: **about 130 to 160 MB an hour on the
   headset, over 1 GB in a working day**, never given back. A one-line fix in FreeCAD stops it
   everywhere; keeping the answer in those four Fission helpers also saves the work. This should
   be the first memory fix.
2. **Android 14 no longer warns a running app that memory is low.** The Quest build targets
   Android 14 (API 34), and Android's documentation says the "running low / critical" warnings
   are no longer sent to apps from that version on. So Fission cannot wait for Android to ask: it
   has to tidy up itself, after closing a design and with a slow check of its own size (E5-03).
3. **Undo**: the cost is confirmed, and 78 % of it is FreeCAD's own data (5.1 MB per step even
   without the 3D view). Limiting Undo by memory cannot be done from Fission alone: FreeCAD has
   no way to drop just the oldest step, so it needs a small FreeCAD change, and your decision.
4. Smaller corrections: memory given back after closing a design is ~10 MB on the Quest, not
   30-50 (the PC number was mostly the desktop 3D view, which the Quest never makes); the Quest
   3D-view test the report asks for already half exists; and the CAM saving is ~54 MB per
   100,000 moves, as claimed.

### Verdicts

| id | verdict | revised saving on the Quest | fix keeps behaviour |
|-|-|-|-|
| E5-06 | confirmed, understated ~25-30x for VR | **~130-160 MB per hour of VR (3.4 leaked connections a frame), >1 GB per 8 h** | yes (core patch: still invalidates the wrapper; accessor: must notice a test's fake) |
| E5-02 | confirmed; part 1 needs a FreeCAD core patch | 100-126 MB at 20 steps on this small design (5.1 MB/step App-level, 6.5 MB/step with the GUI) | part 1 no (Luca); part 2 unknown |
| E5-05 | confirmed | ~54 MB per 100,000 moves kept (62.1 -> ~8 MB; ~6 MB with shared endpoints) + 52.5 MB parse peak | yes, if the dict view is identical |
| E5-03 | confirmed as a gap; trim levels wrong for API 34 | tens of MB per session; only `UI_HIDDEN` / `BACKGROUND` arrive from Android | yes, with the `hover_ghost.hide` caveat |
| E5-04 | confirmed | ~9-13 MiB per close (Quest mode, glibc); Scudo unknown; 7-9 ms per trim | yes |
| E5-07 | confirmed (also Quest mode) | ~0.5 KB per selection change + growing row-removal cost | yes |
| E5-08 | confirmed (also Quest mode) | ~50 kB per new design name | yes |
| E5-09 | confirmed | KBs per design | yes |
| E5-01 | confirmed (numbers); test half exists | 0 MB new (regression guard for ~43.5 MB per design) | yes (test only; use `_gl_made`, not `context()`) |

### What the report missed

- **VR's per-frame FreeCAD wrapper calls** (`vr_keypad.Keypad._find` -> `view_widgets` x2.22 a
  frame, `vr_keyboard.Keyboard._find` -> `getMainWindow` x1 a frame, `vr_windows.shown_windows`
  ~14 a second): measured ~490 B of C heap kept per idle VR frame, ~98 % of it this leak
  (heaptrack). Folded into E5-06 above. The keypad's look-up also runs in PC VR (`view_box` every
  frame), so PC VR leaks too.
- **E3-02's pivy leak is invisible to glibc**: `pivy_cheap_leak.py` (`freecadcmd`, 3 x 100,000
  `getField("translation")`): 0.0 B/call of glibc bytes in use without tracemalloc, 44.0 B/call
  traced (the 101 B/call of glibc seen with tracemalloc on is tracemalloc's own bookkeeping). It
  lives in pymalloc's mmap'd arenas, so every leak check proposed here (glibc bytes in use) must
  also count pymalloc (`sys._debugmallocstats` arenas or tracemalloc), or the VR frame checks miss
  E3-02 entirely.
- **No low-memory warning while in front on API 34** (E5-03): a self-check budget is needed for
  "keeps Fission from being the app Android kills".
- **Undo memory is 78 % App-level** (headless 5,088 kB/step vs 6,520 kB/step in the GUI): part 2
  of E5-02 can be investigated in `freecadcmd`; `_commitTransaction`'s `if` (drops one step per
  commit) also matters to any cap change.
- **Leak tests on the device**: bionic has `mallinfo()` (no `mallinfo2`) and no `malloc_trim`;
  the proposed GUI checks need a per-platform byte counter (or `dumpsys meminfo` /
  `/proc/self/status` RssAnon) to run on the headset.

### Reproduce (all in `.fission180-cache/quest-native/E5-memory-verify/`)

- `run.sh LABEL`: one FreeCAD start under xvfb with the E5-memory probe (read-only), runs in
  `runs/`. Env as in E5-memory; `FISSION180_TEST_QUEST_MODE=fake` for Quest mode.
- `hook_vr_rates.py` (`runs/quest_vr_rates.json`): getMainWindow calls per VR frame and where,
  20,000-call bursts of `getMainWindow()` / `graphicsView()`, iterators per selection change,
  grid / filters / component-look leftovers after three designs.
- `hook_vr_growth.py` (`runs/quest_vr_growth.json`): glibc bytes per VR frame, 3 x 20 s as is,
  3 x 20 s with VR's two main-window look-ups kept (test process only).
- `hook_vr_trace.py` (`runs/quest_vr_trace.json`): tracemalloc diff over 20 s of VR frames (the
  growth it sees is E3-02's 43-byte pivy names: 43.0 B x ~2 per frame per site, ending in
  `vr_room.py:185`, E3-02's `_show`, called from `vr_room.py:602-669`).
- `hook_vr_heaptrack.py` (`heaptrack/vr_idle.gz`, `heaptrack/vr_idle_leaks.txt`): heaptrack over
  20 s of idle VR frames.
- `hook_trim_time.py` (`runs/desktop_trim_time.json`): `malloc_trim(0)` time after 4 closes.
- `undo_headless.py` (`runs/undo_headless.txt`), `pivy_cheap_leak.py`
  (`runs/pivy_cheap_leak.txt`), `trim_time.py` (a synthetic heap; not used for any verdict).
