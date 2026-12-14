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
Fission uses about 690 MB right after start; startup.md (E1) already found how to cut most of it.
This report is about what happens after start: opening designs, closing them, undoing, using the
AI, and the caches Fission fills on the way.

What I found, in order of importance for the Quest:

1. **An open design costs 43 to 73 MB here, but almost none of that is the design.** The sample
   Raspberry Pi case holds 1.7 MB of shapes and 8,600 triangles; opening it costs 59 MB. The rest
   is the desktop 3D view's own picture buffers (here in software, in main memory) and FreeCAD.
   Fission adds nothing measurable per design: four designs open cost 473.4 MB in Fission and
   473.3 MB in stock FreeCAD. ⟦VIEWS_PLAIN⟧
2. **Closing a design does not give everything back, and a long session adds up.** Opening and
   closing the same design ten times, Fission keeps about 0.4 MB more each time (stock FreeCAD
   0.14 MB); with a different design each time, 1.2 MB each time. ⟦GRID_PLAIN⟧ Four small
   causes are Fission's own: the layout grid of every design ever opened stays in memory, the
   browser leaks one Qt helper object on every selection change and every refresh, the
   right-click menu keeps a reference to every 3D view ever opened, and the Active Component look
   keeps a record per design. After AI tool calls it is worse: 7 to 11 MB per reopen, because the
   AI's snapshots of every body stay after the design is closed (already reported as S01-02; my
   measurement below confirms it in the real window).
3. **The memory freed when a design closes stays with the process.** After closing a design,
   45 MB of freed memory stayed in the program until I asked the C library to give it back
   (`malloc_trim`). On the Quest the same call (Android's `mallopt(M_PURGE)`) after a design
   closes, and when Android says memory is low, gives it back to the system.
4. **Nothing in Fission reacts when Android says memory is low.** About 40 caches in Fission's
   modules (shapes kept for previews, pictures, the AI's documentation index) only empty
   themselves when they are full or when Fission quits. The other agents measured several of them
   (Draft 56 MB, fillets 12 MB, tooltips up to 94 MB, the AI index 29 MB). One "forget what you
   can" function, called when a design closes and when Android asks the app to trim memory, gets
   all of that back without changing anything a person sees.
5. **Some data is kept in a wasteful shape.** A CAM toolpath is kept as one Python dictionary per
   tool move: 621 bytes per move, 62 MB for a 100,000-move toolpath, and up to 64 toolpaths are
   kept. The same points in a plain number array take 4.8 MB.
6. **Undo.** ⟦UNDO_PLAIN⟧

None of the fixes changes what Fission does or shows; each one is listed with its test.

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
  `SoGetPrimitiveCountAction` for the geometry; heaptrack for the C++ side ⟦HEAPTRACK_HOW⟧.

## Results

### 1. Memory per open design, and what it is

| | Fission | stock FreeCAD |
|-|-|-|
| after start, settled (RSS / RssAnon / malloc, MB) | 691 / 438 / 232 | 612 / 348 / 195 |
| pi5_case open (malloc, median of 9 cycles, range) | +58.8 MB (57.5 to 76.4) | +69.7 MB (68.6 to 70.9) |
| 4 designs open together: pi5_case, PartDesignExample, EngineBlock, AssemblyExample (malloc) | 473.4 MB (+241.5) | 473.3 MB (+278.1) |
| ... each design in turn (malloc) | +73.4 (first: +13 MB is code and panels loaded once), +42.7, +53.3, +72.0 | +97.2 (first), +47.6, +52.3, +80.7 |
| after closing the four (malloc / RssAnon) | 248.5 / 479.1 | 224.4 / 407.4 |

What one open pi5_case is made of (`hook_attrib.py`, `runs/attrib_pi5.json`):

- the shapes of all 44 objects: **1.68 MB** (`Shape.MemSize`, B-rep and triangulation; the two
  bodies' tips 0.17 MB each, the 18 hidden intermediate steps 1.3 MB together);
- Coin: 2,259 node paths, **8,592 triangles** drawn (the two bodies, 1,224 and 1,320 triangles;
  hidden steps are not tessellated: 0 triangles each);
- Fission's caches for this design: emptying every non-empty container of every Fission module
  gave back at most 0.3 MB (the AI documentation's file list), nothing per design;
- EngineBlock (36 objects): 0.52 MB of shapes, 6,326 triangles, +55 MB to open.

So 55 MB or more of each open design is neither the geometry nor Fission. ⟦VIEWS_RESULT⟧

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
(type histogram, closed 1 -> closed 10): 23 `QTreeWidgetItemIterator` (E5-05), 47 weak
references, 1 `SoSeparator` per new design name (the layout grid, E5-04), and PySide wrappers of
deleted widgets held by Fission lists (E5-06). Stock FreeCAD itself leaks one wrapper of each of
its view's widgets per cycle (QMainWindow, QMdiSubWindow, QGraphicsView... +1 each) and 13
`QAction`s: not Fission's.

The first cycle keeps more (+13.4 MB malloc, +20 MB RssAnon): code loaded and panels built the
first time a design is open (timeline, browser rows, the design's menus). Stock FreeCAD's first
cycle keeps +26.5 MB (it loads PartDesign then).

⟦GRID_RESULT⟧

⟦HEAPTRACK_RESULT⟧

### 3. Memory given back after a design closes

With all designs closed again (`same10_a`, closed 10): glibc holds 122.6 MB of free memory in
its heap, and the process's RssAnon is 522 MB; `malloc_trim(0)` brings RssAnon down to 476 MB
(**-46 MB**, every closed state of every run: 38 to 49 MB). The memory was freed, but glibc kept
it. Four designs opened and closed (`multi4`): RssAnon 479 MB after trim, 635 MB before (-156 MB).
Android's allocator (Scudo) releases free pages on its own schedule, so the size of this on the
Quest is not known (a guess: smaller, but a long session's peak stays unless asked).

### 4. Undo

⟦UNDO_RESULT⟧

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
| per-design state never emptied on close | `grid_ui._STATE["nodes"]` (a ref'd Coin node), `component_look._STATE`, `marking_menu._filters`, `verify_actions._SNAPSHOTS` / `_LAST` (S01-02), `geometry_facts._KEPT`, `extrude._EMPTY`, `rebuild._LIVE_DOCS`, `undo_fast._quiet` | grow with every design or view (E5-04, E5-06; the AI ones S01-02) |
| bounded shape caches ("newest last", 4 to 40 entries) | `drafting._RESULTS/_UNPLACED/_VOLUMES/_FACE_AT`, `shape_checks._VALID/_FACE_BOXES`, `fillet_sets._RESULTS`, `fillet_robust._STATE`, `hole_snaps._CACHE`, `hover_ghost._CACHE`, `presspull_core._UNMOVED`, `recognize_mesh._FACES`, `draft_walls._CACHE`, `mesh._HEALTH`, `manufacture._SEGMENTS` (64), `simulation_results._CACHE` | bounded, but each entry can be a whole solid or toolpath, and they outlive the design (S04-05, S05-08, S10-13, S12-08; E5-02 for all of them at once) |
| pictures and textures held in Python | `appearance_textures._PIXELS` (18 patterns x 64 KB, also copied into Coin), `appearance_ui._ICONS` (28 px swatches), `surface_analysis._IMAGES` (16 KB), `__init__._ICON_CACHE` (358 QIcons), `sketch_cursor._cache`, `viewcube_ui._LABEL_PATHS`, `tips_ui.Card._pictures` (S15-04), `data_panel_ui._thumbs` (S04-12) | small and bounded, except the last two |
| Coin nodes held for the session | `appearance_draw._TEXTURES`, `simulation_glyphs._MODELS` (shared models), `hover_ghost._CACHE` (40, unref'd when dropped) | bounded, fine |

### 7. Python's own memory

At start Python's small-object heap (pymalloc) holds 242 MB in Fission and 187 MB in stock
FreeCAD (`sys._debugmallocstats`, 236 and 182 arenas of 1 MiB). Most of it is the 1.78 million
line strings of FreeCAD source that PySide's import check puts into `linecache` (startup.md
E1-01, about 170 MB). Quest mode already empties `linecache` once the start has settled
(`quest_mode.py:466-489`). ⟦QUEST_RESULT⟧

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
  second view (`Std_ViewCreate`), then assert for every `QOpenGLWidget` that `context()` is None
  (no context was made) and that glibc's bytes in use grew by less than 25 MB from before the
  open (measured 15.3 MB; the desktop's 58.8 MB fails it). Run it in `xr_check.sh` too.

### E5-02 Nothing gives memory back when a design closes or when Android asks: one release path for every cache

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
  the grid nodes and the other per-design leftovers (E5-06, E5-08); plus the freed memory glibc
  keeps (E5-03).
- **Fix** (behaviour identical: every one of these is a cache that refills on demand):
  1. `fission180/memory.py` (new): `register(name, clear, scope)` with scope "design" (called with
     the closed design's name) or "session"; `release(reason)` runs them, never letting an
     exception out (one `[Fission 180]` line each), then `gc.collect()` and E5-03's purge.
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

### E5-03 The memory freed when a design closes stays in the process: 30-50 MB each time here

- **When**: after every design close (and after any big temporary work: a preview, a mesh, an
  analysis).
- **Measured**: in every closed state of every cycle run, `malloc_trim(0)` lowered RssAnon by
  29 to 70 MB (`same10_a`: 34 to 51 MB; 10 cycle runs, every closed state); after four designs
  closed, by 156 MB (`multi4`: 635 -> 479 MB). The memory was already freed (glibc's bytes in use
  had dropped: `same10_a` closed 10 holds 122.6 MB of free space in a 354 MB heap); glibc just
  keeps the pages. Under Quest mode the gap is smaller (`quest_same6`: 9 to 14 MB per closed
  state) because the 3D view's buffers are gone.
- **Fix**: at the end of E5-02's `release()`, give free memory back: on Linux glibc
  `ctypes.CDLL(None).malloc_trim(0)`; on Android bionic `mallopt(M_PURGE, 0)` (`M_PURGE` = -101,
  `<malloc.h>`; Scudo returns its cached free pages; to check on the device which API level
  first has it, and whether `M_PURGE_ALL` is better). Called after a design closes and on
  `onTrimMemory`, never per frame.
- **Saving**: 30-50 MB returned to the system after each close here (glibc); on the Quest a guess:
  less (Scudo releases on its own schedule), but the peak of a long session is given back when it
  matters.
- **Risk**: none for behaviour; a few milliseconds per call (not timed here: time it in the fix's
  test); the next allocations fault pages in again.
- **Test**: the E5-02 scenario reads `/proc/self/status` RssAnon before the close and after the
  release: the drop must be at least the size of the closed design's measured cost.

⟦UNDO_FINDING⟧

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
  64 entries, and register it with E5-02.
- **Saving**: ~56 MB per 100,000 moves kept (62.1 -> ~6 MB), and the 52.5 MB parse peak.
- **Risk**: medium: every reader of `seg["points"]` etc. must see the same values; the view's
  400,000-point cap (`manufacture_view.py:24`) and Simulate's timing must not change.
- **Test**: unit tests of `manufacture_core.moves` (old dicts vs the compact view on the same
  G-code, every field equal, arcs and drilling cycles included); the MANUFACTURE GUI scenarios
  (show toolpaths, Simulate) with identical counts in `manufacture_view.STATE["counts"]`; a
  memory check: 100,000 moves under 10 MB.

### E5-06 The layout grid of every design ever opened stays in memory

- **When**: per design opened (one grid per design name), kept for the session.
- **Evidence**: `grid_ui.draw()` stores a ref'd node per design, `_STATE["nodes"][doc.Name] =
  node` (`grid_ui.py:271-273`), and only `_detach()` (`:151-168`) unrefs it, called when the same
  design's grid is redrawn (`:196`) or the grid is switched off (`:476-478`). The module's only
  observer watches sketches being opened (`_GuiWatch.slotInEdit`, `:442-452`): nothing runs
  when a design closes. Seen at runtime: after 5 different designs opened and closed,
  `grid_ui._STATE["nodes"]` held 5 `SoSeparator`s keyed `pi5_case_1` ... `pi5_case_5`
  (`runs/holders_diff.json`, referrer chain); one more `pivy.coin.SoSeparator` per new design
  name in every different-file run.
- **Measured**: ⟦GRID_MEASURED⟧
- **Fix**: a `slotDeletedDocument` (or E5-02's registry) that pops the closed design's node and
  `unref()`s it (the views it was in are gone: no `removeChild` needed). Same grid on screen.
- **Saving**: ⟦GRID_SAVING⟧
- **Risk**: none.
- **Test**: GUI: open and close three designs with different names; `grid_ui._STATE["nodes"]`
  is empty; the grid scenarios (`grid_*`) unchanged.

### E5-07 The browser leaks one Qt iterator per selection change and per refresh (and they slow Qt down)

- **When**: every selection change (`_sync_selection`, `browser_ui.py:1786-1820`), every browser
  rebuild (`_rebuild`, `:1517-1532`), every rename / Find / eye click that looks a row up
  (`item_for`, `:1570-1574`; `labels`, `row`). In VR, every pick.
- **Evidence**: `_items()` (`browser_ui.py:1564-1568`) makes a `QTreeWidgetItemIterator(self)`.
  PySide6 6.8.3 keeps every such iterator alive as a child of the tree it was made on, and `it +=
  1` adds a reference of its own (`py/iter_leak.py`: 100 iterators made and dropped -> 100 still
  alive; refcount 3 -> 4 after one `__iadd__`). Qt keeps each live iterator registered in the
  tree's model and updates all of them on every row removal (`QTreeModel::beginRemoveItems`).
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

### E5-08 Small per-design leftovers: the right-click menu's view list, the Active Component look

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
  call `component_look.forget(name)` from E5-02's design-closed release.
- **Saving**: small (KBs per design); listed so the leak checks of E5-02's test pass clean.
- **Risk**: none.
- **Test**: in E5-02's scenario: after closing three designs, `marking_menu._filters` holds only
  live widgets and `component_look._STATE` has no closed design.

⟦HEAPTRACK_FINDING⟧

## Already reported by other agents (cross-checked here, not repeated)

| finding | memory it keeps | checked here |
|-|-|-|
| E1-01 `linecache` holds FreeCAD's source (startup.md) | ~164 MiB | measured again: 67.5 M characters in 67 files at start; Quest mode empties it (`quest_mode.py:466`) ⟦QUEST_LINECACHE⟧ |
| S01-02 AI snapshots keep every body's solid, after close | ~1.8 MB per version of a 306-face part, up to 20 | confirmed in the window: +6.8 to +10.9 MB per reopen with AI calls (section 5) |
| S02-10 AI documentation index | 29.2 MB | measured 27.1 MB traced after the first `docs_search` |
| S04-05 Draft's caches | 56 MB per drag session | not re-measured; part of E5-02 |
| S04-09 the closed Derive dialog keeps copies of its source's bodies | per Derive | not re-measured; part of E5-02 |
| S04-12 Data Panel card pictures | 36 KB per design listed, never dropped | code read: `data_panel_ui.py:999`, `:1507-1520` |
| S05-08 fillet caches after close | 11.8 MB | part of E5-02 |
| S10-10 a Remove step keeps a deep copy of its body | per step | not re-measured |
| S10-13 Press Pull / mesh caches after close | ~15 MB (estimate) | part of E5-02 |
| S12-08 simulation results per study, with a Python copy of every node | per study | not re-measured |
| S15-04 tooltip pictures | 249 KB each, up to 94 MB | not re-measured |
| S15-08 Sketch Text keeps every font's outlines | per font | not re-measured |
| S16-05 / S16-06 VR panel pictures (padded, kept while closed) | per panel | not re-measured |
| E3-02 pivy field lookups leak 44 bytes each | per frame | seen here too: `pivy/coin.py:3442` +1,390 blocks over 9 cycles |
| E3-11 the drawn controllers keep three 1024 x 1024 textures each | ~24 MB | not re-measured |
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
- **undo_fast's ledgers** follow FreeCAD's undo stack (`undo_fast.py:118-127`): at most 20 small
  dicts per design, dropped with the design (`:337`).
- **The chat history** grows with a conversation, ~100 KB per default screenshot; `reset()` empties
  it (`ai/chat_core.py:556-562`).
- **Fission per open design**: no measurable cost of its own (section 1).
- **Threads**: 19 at start, 23 once a design was opened, 23 after ten cycles: no thread leak.

## Not measured / open

- The real Quest: Scudo instead of glibc, gl4es instead of Mesa, VR's one GL context. The
  per-design and per-cycle numbers that come from the desktop 3D view do not transfer (section 1,
  E5-01). A run on the headset with `dumpsys meminfo` per cycle is the check.
- Large designs: the samples are small (17 to 54 objects). Shape and Coin memory grow with
  faces; the leaks above do not depend on the design's size, except S01-02.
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
  `hook_heaptrack.py` (heaptrack attached after two warm-up cycles).
- `py/iter_leak.py`, `py/iter_leak2.py` (the iterator leak in plain PySide6 6.8.3, offscreen),
  `py/cam_moves_mem.py` (CAM moves).
- Raw results: `runs/*.json` and `runs/*.log`.
