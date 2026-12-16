# Startup efficiency (W7, area E1-startup)

Wave 1 measurement and audit, 2026-12-14, branch `experimental-vr`. No source file was changed;
the fixes below are for wave 2, each with the test that proves it. Scripts, logs and raw JSON:
`.fission180-cache/quest-native/E1-startup/` (see its `README.txt`).

## In plain words (for Luca)

Starting Fission 180 today takes about 2.8 s on the sandbox to a usable window, and 4.2 s until
everything has settled. Stock FreeCAD needs 1.2 s. After start-up Fission holds 673 MiB of memory;
422 MiB of that is the program's own memory, the rest is shared libraries. The first number that
matters for the Quest is that own memory. The sandbox is a shared 4-core Xeon with software
graphics; the Quest's ARM cores will be slower (my guess, not measured: 1.5 to 3 times for the
Python parts).

Most of that memory and time is not doing anything useful at start:

1. **About 200 MiB goes to two FreeCAD workbenches Fission never uses (BIM and Draft).** They
   carry their icons as two huge Python files (38 MB and 26 MB of text). PySide reads those texts
   to check them and keeps a copy in a Python cache for the whole session. With the two
   workbenches switched off, Fission started without any error and used 197 MiB less. Leaving them
   out of the Quest build, plus one line in Fission that empties that cache after start, removes
   it.
2. **Every start can recompile all the Python.** FreeCAD's AppImage, and our own Linux build
   script, ship no precompiled Python (`.pyc`). If the program folder is read-only (a mounted
   AppImage, maybe Program Files, maybe the APK), Python has to recompile 773 files at every start:
   +5.3 s and +34 MiB here. The APK must ship precompiled files.
3. **Fission loads 487 of its ~600 Python files at start**, only to read the list of commands each
   one defines. Switching that off (as a measurement only) saved 57 MiB, 0.6 s and 3 threads. The
   fix is a small generated list of commands; each file then loads the first time its command is
   used.
4. **The ribbon is built in full at start**: 13 tabs, 92 groups, 125 drop-down menus with 1,255
   entries and 358 icons, while the Home page hides all of it. If each tab and menu is built the
   first time it is opened, start-up saves about 0.3 s and 14 MB.

Taken together (measured with a test switch, not as a finished fix), Fission's own memory at
start went from 422 to 160 MiB (−62 %), and the time to a usable window from 2.8 to 2.15 s.
Fusion behaviour does not change. The fixes come in wave 2, each with its own test.

## How it was measured

- **Where**: sandbox, Intel Xeon @ 2.1 GHz (`/proc/cpuinfo`), 4 cores shared with other agents'
  builds (load average 2.6–5 during the runs), Mesa llvmpipe (no GPU), Xvfb 1920x1200 with
  `tools/fission180/gui_env.sh`. Real FreeCAD 1.1.4 (`.fission180-cache/freecad/squashfs-root`),
  Fission linked as an add-on in a throw-away profile (as `run_tests.sh` does), `FISSION180_NO_INTERNET=1`.
- **Probe**: a scratch FreeCAD module `Mod/Probe0` in the same profile. Its `Init.py` runs before
  Fission's (checked: `fission_before_probe` is empty in every sample). It wraps
  `importlib._bootstrap._find_and_load`, the place `-X importtime` measures (FreeCAD starts Python
  with `PyConfig_InitIsolatedConfig`, `src/Base/Interpreter.cpp:618`, so `PYTHONPROFILEIMPORTTIME`
  and `-X` are ignored). It also times `SourceLoader.source_to_code` (compiles), each workbench's
  `Initialize`/`Activated` and the main window's first Show/Paint. A command-line macro
  (`probe_ready.py`, run by FreeCAD's `delayedStartup`) polls every 10 ms until Fission is on with
  its ribbon visible (**usable**), then until `shell.settling()` is false (**settled**), and takes
  snapshots: `/proc/self/status`, `smaps_rollup`, glibc `mallinfo2`, module and gc counts, all
  widgets, actions, timers, threads, `linecache` and PySide's feature table. Bytecode goes to a
  scratch `sys.pycache_prefix`, never into the repository.
- **Samples**: 5 warm starts per main configuration (same profile, a discarded warm-up start
  first), 3 for the variants, 1 for the costly tracers (cProfile, tracemalloc, strace, gdb). The
  counts (modules, widgets, actions, objects) were identical in every sample. RAM varied by under
  1 MiB. Times are given as median (min–max).
- **RAM figures**: `RssAnon` (the process's own memory) is the main figure. Total RSS also counts
  file-backed pages (shared libraries), which moved by about 10 MiB between identical runs.

## Results

### The three starts compared (warm bytecode, warm profile)

| | stock FreeCAD, empty workbench | stock FreeCAD, Start page | **Fission 180** |
|-|-|-|-|
| main window shown (s) | 1.11 (1.02–1.20) | 1.69 (1.51–2.33) | **2.62 (2.47–3.27)** |
| usable (s) | 1.18 (1.12–1.26) | 3.21 (2.71–3.82) | **2.82 (2.67–3.76)** |
| settled (s) | = usable | = usable | **4.20 (3.94–4.73)** |
| RSS (MiB) | 518.2 | 609.5 | **672.7** |
| RssAnon (MiB) | 314.2 | 396.1 | **422.4** |
| malloc in use (MiB) | 161.4 | 194.4 | **220.9** |
| Python modules | 322 | 461 | **968** (487 Fission) |
| gc-tracked objects | 66,543 | 75,650 | **172,750** |
| widgets / of them under Fission | 217 / 0 | 782 / 0 | **1,255 / 895** |
| QActions in main window | 82 | 559 | **1,837** |
| top-level widgets (mostly hidden QMenus) | 16 | 69 | **194** |
| threads | 16 | 20 | **19** |

Runs: `runs/final_base_none`, `runs/base_warm`, `runs/final_fis` (`table.py`). Fission's own cost
over the empty FreeCAD: +1.5 s to the first pixel, +1.6 s to usable, +3.0 s to settled,
+108 MiB own memory, +646 modules, +1,038 widgets, +1,755 actions, +3 threads.

The window appears late because FreeCAD activates the start workbench before it shows the main
window (`src/Gui/StartupProcess.cpp:514-523`). Everything Fission builds in `Initialize` and
`Activated` therefore comes before the first pixel. Fission's workbench `Initialize` takes
0.64 s (0.58–0.83) and `Activated` 0.64 s (0.56–0.88), without a profiler. Fission's `Init.py` and
`InitGui.py` cost 0.042 s and 0.004 s (cProfile). Settled comes 1.4 s after usable because
of the timed passes in `shell.py:174` and `:491` (finding E1-12).

### Where Fission's own memory goes

Measured by starting FreeCAD with Fission installed but off, then adding the pieces one at a
time (`steps_ready.py`, 3 samples, RssAnon MiB, spread ±1):

| step | RssAnon | malloc | RSS | time (s) |
|-|-|-|-|-|
| FreeCAD GUI modules Fission imports (`workbench.py:8`: PartGui, PartDesignGui, SketcherGui, MeshGui, SurfaceGui, MatGui) | +5 | +2 | +36 | 0.094–0.098 |
| pivy (Coin's Python binding) | +17 | +3 | +22 | 0.050–0.051 |
| numpy (+3 OpenBLAS threads) | +6 | +3 | +13 | 0.058–0.127 |
| the 487 Fission modules a start loads (imports only) | +40 | +12 | +41 | 0.28–0.29 |
| switching Fission on (commands, ribbon, look, panels, Home) | +36 | +33 | +38 | 0.75–0.87 |

The 487 modules split into three groups (`groups_ready.py`, `module_groups.json`): 316 "feature"
modules that only define commands (231,298 lines, +30.3 MiB, 0.14–0.20 s), 126 "core" modules
the interface really uses (89,876 lines, +8.4 MiB) and 45 AI modules (25,017 lines).

On top of Fission's share, PySide keeps about 164 MiB of FreeCAD source text in `linecache`
(E1-01). That is also there in stock FreeCAD.

### Imports

- 1,182 imports run after the probe in a Fission start (235 in the empty FreeCAD); 23 fail
  (among them `keyring` and `secretstorage` at every start, `secrets_store.py:370`).
- 128 of the 150 `*_ui.py` files are imported by `commands._feature_commands`
  (`commands.py:690-695`), which brings in 442 Fission modules in all during `Initialize`.
- pivy arrives through `duplicate_joints_ui -> duplicate_joints -> joints -> JointObject`
  (`joints.py:53`), numpy through `extrude_ui -> live_shapes` (`live_shapes.py:29`). None of the
  2,597 Fission functions that run during start-up uses either (checked with cProfile against
  their source).
- Self import time, warm, 5 samples: Fission feature modules 0.294 s, core 0.084 s, AI 0.029 s;
  non-Fission modules loaded during the start 0.85 s (FreeCAD's own `InitGui.py` files included:
  NavigationIndicatorGui 0.17 s, Measure 0.11 s, AddonManager 0.095 s, MeshGui 0.077 s).
- PySide 6.8.3 replaces `builtins.__import__` with a Python function: 8,548 import statements
  went through it during one start (cProfile).

### Files, processes, threads

`strace -f` of one start each, including 1 s idle (`strace/`, `strace_sum.py`):

| | stock (empty wb) | Fission |
|-|-|-|
| system calls | 28,700 | 59,279 |
| `openat` | 1,152 | 2,388 |
| `stat` | 5,632 | 11,501 |
| `access` | 235 | 1,709 |
| bytes read | 99.6 MB | 130.3 MB |
| SVG files opened (distinct) | 33 | 395 |
| event-loop wake-ups (eventfd writes) | 421 | 2,396 |
| processes started | 0 | 0 |

At start Fission writes only its crash-log session file and running marker; the settings file
is written at quit. It starts no child processes. The three extra threads are OpenBLAS workers
(`blas_thread_server` in `libcblas.so.3`; gdb, `runs/gdb/s1.json.gdb.txt`), started by the
numpy import. Fission starts no Python thread at start (`threading.enumerate()` = MainThread).

### Bytecode and the first start

- Without `.pyc` files (an empty bytecode folder; 3 samples): 773 compiles. Usable came at 8.14,
  8.52 and 8.94 s instead of 2.82, own memory was 456.5 MiB instead of 422.4. Compiling Fission's
  487 files took 2.51–2.80 s (13 MB of source); FreeCAD's 286 files took 2.14–2.16 s (72 MB of
  source, mostly `Arch_rc.py` and `Draft_rc.py`).
- The official FreeCAD 1.1.4 AppImage ships 0 `.pyc` for 10,199 `.py` (`find` against the AppRun
  timestamp). Fission's own bundle script deletes them too (`package/rattler-build/linux/create_bundle.sh:42-44`),
  so does the Windows packaging step (`package/WindowsInstaller/Delete.bat:3`). Fission's CMake
  install skips `__pycache__` (`src/Mod/Fission180/CMakeLists.txt:79`).
- First start in a brand-new profile, warm FreeCAD bytecode: usable 6.04 s (5.92–6.05). That
  includes the 2.6 s Fission compile (a new profile path means new bytecode), so the first-start
  work itself (theme pack, legacy checks) is about 0.35 s.

### With the sample design open

`examples/pi5-case/pi5_case.FCStd` (44 objects), opened 2 s after start (3 samples):

| | stock FreeCAD (empty wb) | Fission |
|-|-|-|
| RssAnon before → with design (MiB) | 313–315 → 373–376 (+60…63) | 422 → 489–493 (+67…71) |
| RSS (MiB) | 517–518 → 601–604 | 672–673 → 752–756 |
| `openDocument` call (s) | 0.80–1.15 | 0.64–1.12 |
| open → settled (s) | 1.53–1.96 | 1.24–1.81 |

Per-design cost is another agent's area; listed here because the brief asked for RAM with a
sample design.

### The variants that prove the savings (measurement switches, not fixes)

| run | usable (s) | settled (s) | RssAnon | RSS | modules |
|-|-|-|-|-|-|
| Fission as is (`final_fis`, 5) | 2.82 | 4.20 | 422.4 | 672.7 | 968 |
| feature modules not imported (`nofeat`, 3; commands then missing) | 2.20 | 3.57 | 364.9 | 603.2 | 524 |
| BIM and Draft disabled (`fis_nobimdraft`, 3; 0 missing commands, no errors) | 2.57 | 3.92 | 225.3 | 475.3 | 966 |
| 9 unused FreeCAD modules disabled (`trim9`, 2) | 2.45 | 3.81 | 218.3 | 467.5 | 893 |
| both (`combo`, 3) | 2.15 | 3.39 | 160.0 | 397.3 | 449 |
| `linecache` emptied after start, with `malloc_trim` (`fis_linecache`, 3) | | | 422.7 → 253.8 | 673.0 → 504.1 | |

## Findings, ranked by expected saving on the Quest

### E1-01 PySide keeps ~164 MiB of FreeCAD source text; BIM and Draft add ~30 MiB more

- **When**: at every start, then held for the whole session (idle RAM).
- **How much**: emptying `linecache` once after start gave −164 MiB, in RSS and in RssAnon alike
  (684,000 → 516,156 kB RSS; `malloc_trim` alone had given −5 MiB just before; 3 samples within
  0.6 MiB). In stock FreeCAD the drop was the same: 530,112 → 362,324 kB. Disabling BIM and Draft (`--disable-addon`) gave −197 MiB RssAnon, −187 MiB
  RSS and −0.25 s to usable, with 0 missing commands and no errors. With 9 unused modules off:
  −204 MiB.
- **Evidence**: tracemalloc: `linecache.py` holds 169.85 MB in 1.78 M blocks of 289.4 MB traced
  (`runs/tracemalloc`). At ready `linecache` holds 67 files and 67.5 M characters, of which
  `Arch_rc.py` is 38,017,540 and `Draft_rc.py` 26,009,335. The chain: `src/Mod/BIM/InitGui.py:31`
  `import Arch_rc` and `src/Mod/Draft/InitGui.py:232` `import Draft_rc` run at every start, whatever
  workbench is active. PySide 6.8.3's import hook (`shibokensupport/feature.py`, `feature_imported` ->
  `_mod_uses_pyside`) calls `inspect.getsource(module)` on each new module an import statement
  returns, to look for the word "PySide6". That reads the whole file into `linecache`: 82 calls,
  0.245 s under cProfile. In a plain Python, `import PySide6.QtCore; import Arch_rc, Draft_rc` takes
  +196 MiB, and `linecache.clearcache()` gives back 168. Fission's Python imports neither BIM,
  Draft nor Arch (grep of `fission180/`).
- **Fix**: (a) in Fission, shared with the desktop: `linecache.clearcache()` once start-up has
  settled. A good place is the end of the last pass `shell.startup` schedules (`shell.py:174`), or a
  `QTimer.singleShot` after it. `linecache` is only a cache; a later traceback reads the file again.
  (b) In the Quest build (W8/W3): do not ship or enable BIM and Draft. Fission needs neither, and
  that also removes the ~27 MB of resource bytes the two modules keep loaded. (c) Optional, W3:
  ship the Python as `.pyc` only, or patch the Android PySide so `_mod_uses_pyside` does not
  cache. Check first whether the PySide6 release used for Android still has this check (not
  checked: the wheels for 6.9/6.10 were not opened).
- **Risk**: (a) none for behaviour (a cache). The modules PySide checks later (features loaded on
  use) fill it again, but only with their own small sources. (b) A FreeCAD command
  from BIM or Draft that the ribbon names would go missing. The measured run reported 0 missing
  commands. Draft also registers import/export preference pages and file types: check the
  exchange formats Fission offers (DXF/SVG import is Draft's).
- **Test**: a GUI test that reads `sum(len(l) for v in linecache.cache.values() for l in v[2])`
  after `shell.settling()` is false and asserts it is under 5 M characters. The
  `exchange_*` scenarios with BIM/Draft absent. A traceback test showing that source lines still
  print after the clear.

**Verification (2026-12-14, coordinator id E1-01): CONFIRMED, with corrections. Fix (b) as
written breaks Fusion parity.**

- Mechanism re-checked. PySide 6.8.3's `shibokensupport.feature._mod_uses_pyside` calls
  `inspect.getsource` (its bytecode names, read at run time: `pyside_feature_dis.txt`), and
  `feature_imported` checks each module once. `BIM/InitGui.py:31` and `Draft/InitGui.py:232` were
  checked in the AppImage. Missed: `Tux/InitGui.py:43` also imports `Arch_rc`. At ready, linecache
  holds 67 files and 67.5 M characters (3 starts, identical).
- Fix (a) as written does not call `malloc_trim`. The clear alone, in the real process: RssAnon
  422 → 272 MiB (−150); `malloc_trim` afterwards → 253 (−19 more); 3 starts within 1 MiB
  (`runs/v_fis`). In plain Python: 208 → 58 → 40 MiB (`linecache_rss.log`).
- **Wrong**: "Fission's Python imports neither BIM, Draft nor Arch". `insert.py:784`
  (`import importSVG`), `insert.py:791` (`import importDXF`), `exchange.py:395` (DXF export),
  `exchange.py:409,434` and `drawing_export.py:128` (`importDWG`) all load Draft's modules. With
  `--disable-addon Draft` all three imports fail with ModuleNotFoundError (`try_import.log`,
  headless FreeCAD 1.1.4), because a disabled add-on is never put on `sys.path`
  (`src/App/FreeCADInit.py:278-280`). So (b) "do not ship or enable Draft" removes Insert SVG,
  Insert DXF and DXF/DWG export. Ship Draft's files and skip only its `InitGui.py`. That is what
  `quest_mode_core.py:46` `SKIPPED_GUI_ADDONS` does now (written after this report).
- **Gap**: a one-time clear does not cover later imports. In the GUI, `Draft.py:38-39` imports
  `Draft_rc`. With Draft's InitGui skipped, the first Insert SVG/DXF or DXF export therefore puts
  26 M characters (~65 MiB) back into linecache for the rest of the session.
  - Better fix (measured): wrap `_mod_uses_pyside` so the source it read is dropped at once.
    `pyside_check_wrap.py` gave the same answers, linecache stayed at 0.08 M characters, and
    RssAnon was 48 MiB instead of 208 after both resource modules (the peak of 177 MiB is
    transient).
  - Install the wrapper from Fission's `Init.py`, which runs before any `InitGui.py`. Keep the
    settle-time clear (`quest_mode.py:581`) as a backstop. Test that the private attribute
    exists, and log `[Fission 180]` if it does not.
- The savings are not additive. After (a) or the wrapper, (b) only adds the resource bytes:
  ~30–37 MiB (37 MiB in plain Python).

### E1-02 No precompiled Python: up to 5.3 s and 34 MiB at every start where the folder is read-only

- **When**: startup, at every start if the bytecode cannot be written next to the source
  (read-only install), else at the first start after each install.
- **How much**: 773 compiles. Usable 8.14–8.94 s instead of 2.82 (+5.3 s), RssAnon 456.5 instead
  of 422.4 (+34 MiB). Fission's 487 files took 2.5–2.8 s, FreeCAD's 286 took 2.1 s. On the
  Quest's slower cores, my guess is 10–15 s per start if nothing is cached.
- **Evidence**: `runs/cold_pyc_{1,2,3}`. The FreeCAD 1.1.4 AppImage ships 0 `.pyc`.
  `package/rattler-build/linux/create_bundle.sh:42-44` deletes every `.pyc`, so does
  `package/WindowsInstaller/Delete.bat:3`, and `src/Mod/Fission180/CMakeLists.txt:79` installs `.py`
  without `__pycache__`. A mounted AppImage is read-only. Program Files is not writable for a normal
  user (MultiUser with `MULTIUSER_USE_PROGRAMFILES64`, `package/WindowsInstaller/Settings.nsh:60`).
  Whether the Windows build really recompiles at every start was **not checked** (sandbox is Linux).
- **Fix**: compile at build time with
  `python -m compileall -q --invalidation-mode unchecked-hash` over the stdlib, FreeCAD's `Mod`/`Ext`
  and `Mod/Fission180`, and stop deleting the result. For the APK (W3): ship the `.pyc` in the
  package. Alternatively set `sys.pycache_prefix` to the app's writable cache folder before the
  first import. `unchecked-hash` also saves the source `stat` per module.
- **Risk**: low. A stale `.pyc` is the only danger: `unchecked-hash` never re-checks the source, so
  quick updates (`make_quick_update.sh`) that replace `.py` files must replace or remove their
  `.pyc` too.
- **Test**: in the packaging check (`tools/fission180/check_install.sh`): every `.py` that the start
  imports has a matching `.pyc`. A start test that records `SourceLoader.source_to_code` calls
  and asserts 0 on the installed build (the probe here does exactly that).

**Verification (2026-12-14, coordinator id E1-02): CONFIRMED (no `.pyc` shipped, +34 MiB). The
time cost is smaller here, and one reason given for the fix is wrong.**

- None shipped: all 605 `.pyc` now in the extracted AppImage are newer than `AppRun` (written by
  later runs), out of 10,199 `.py`. `create_bundle.sh:42-44`, `Delete.bat:3` and
  `CMakeLists.txt:79` were checked.
- Cold bytecode, 2 starts (each with a new profile and an empty bytecode folder): 775 compiles in
  3.45–3.52 s (Fission's 489 in 2.05–2.07 s). Usable at 6.13–6.14 s, against 2.79 s
  (2.61–2.80) warm; RssAnon 456.8 against 422.6 MiB. So the cost is +3.3 s here; the report's
  +5.3 s was under heavier load. The +34 MiB is confirmed.
- **Wrong**: "`unchecked-hash` also saves the source `stat` per module". CPython 3.11's
  `SourceLoader.get_code` stats the `.py` before it reads any `.pyc`
  (`lib/python3.11/importlib/_bootstrap_external.py:1026`). An strace of one import shows 2
  `stat` calls on the `.py` both with timestamp and with unchecked-hash bytecode
  (`pyc_stat/result.txt`). The same wrong claim is in
  `tools/fission180/android/deps/python/build.sh:48`.
- What to use instead:
  - Desktop: default (timestamp) `.pyc` are as fast and are never stale. Check that the AppImage
    and the NSIS installer keep file times.
  - APK: unchecked-hash is right, because extraction may change file times.
  - Only sourceless `.pyc` (no `.py` shipped) also removes the `stat`, the linecache text (E1-01)
    and the source bytes in the APK. The cost: tracebacks show no source lines.
- Not checked (Linux sandbox): whether Windows users install for everyone, in Program Files.
  `FreeCAD-installer.nsi:29` (`MULTIUSER_EXECUTIONLEVEL Highest`) lets the user choose.

### E1-03 Every feature module is imported at start just to read its command list

- **When**: startup (and the memory stays for the session).
- **How much**: with the import switched off (measurement only): −57.5 MiB RssAnon
  (422.4 → 364.9), −69 MiB RSS, −16 MiB malloc. Usable −0.62 s (2.82 → 2.20), settled −0.63 s,
  `Initialize` 0.64 → 0.096 s. −444 modules (−316 Fission), −72k gc objects, −3 threads
  (no OpenBLAS), and −2.5 s of compiling on a cold start (E1-02).
- **Evidence**: `commands.py:668-703` (`_feature_commands`) does `importlib.import_module` on every
  `*_ui.py` in the folder (`commands.py:690-695`). 128 files define `COMMANDS`, 65 `EDITORS`, 1
  `MENU_EXTRAS`. Runs `final_fis` vs `nofeat`. Caller attribution (`runs/fis_caller`):
  `commands.py:695` accounts for 128 top-level imports with 0.415 s cumulative. Only 7 of Fission's
  467 commands have a FreeCAD QAction, so FreeCAD's periodic `testActive` would not force the
  imports back (`exp2`: 223 commands with actions in all; one `isActive` pass over them
  takes 2.3–2.8 ms).
- **Fix**: a generated command manifest, `fission180/command_manifest.py`, written by a tool like
  `make_ai_docs.py`: command name -> (module, class, the `GetResources` dict), plus the `EDITORS`
  and `MENU_EXTRAS` keys per module. `register_all` adds small proxy commands whose
  `GetResources` returns the manifest's dict. `IsActive`, `Activated` and the other methods import
  the module on first use and delegate. `taskui.EDITORS`/`MENU_EXTRAS` look up the manifest and
  import on demand. Import-time side effects must stay at start: at least 17 module-level calls
  in `*_ui.py`, e.g. `construct_ui.py:1321`, `flatpattern_ui.py:259`, `pattern_ui.py:68`,
  `plastic_*_ui.py` `_register()`, `rebuild_ui.py:1182`, 7 `sheetmetal_*_ui.py` `register_kinds(...)`,
  `surfmod_ui.py:64`, `unfold_ui.py:48`. Move them into a cheap `register()` the manifest calls at
  start, or keep those modules on an explicit eager list. Then also make the remaining start paths
  lazy: `ribbon_ui.is_checked` imports modules while building menus (E1-15).
- **Risk**: medium. Command text, icons and keys must stay the same (the manifest test checks
  this). A side effect that is missed would make a feature misbehave only until its module loads.
  The first click on a command pays its import (usually 5–50 ms warm).
- **Test**: a headless FreeCAD unit test that imports every `*_ui.py` and compares `COMMANDS`,
  `EDITORS`, `MENU_EXTRAS` and each `GetResources()` with the manifest, so a missed regeneration fails.
  A start test: fewer than ~200 Fission modules in `sys.modules` after settling. The whole
  scenario suite (commands run through proxies). A list test of module-level calls in
  `*_ui.py` against the eager list.

**Verification (2026-12-14, coordinator id E1-03): CONFIRMED as an upper bound. The fix as
written is incomplete.**

- Reproduced (3 starts each) with all feature imports off: RssAnon 422.6 → 365.2 MiB (−57.4),
  usable 2.79 → 2.22 s, modules 970 → 526, threads 19 → 16.
- **Side effects: 48, not "at least 17".** An AST scan finds 48 module-level calls (`warn` not
  counted) in 38 `*_ui.py` files (`ui_side_effects.py`, `.log`). They include:
  - document observers and watches: `align_ui.py:504`, `appearance_ui.py:1211`,
    `decal_ui.py:847`, `materials_ui.py:639`, `joints_ui.py:3370`, and more;
  - a 1 s timer started at import (`simulation_results_ui.py:2637-2642`).
- **Keeping those 38 modules on an eager list saves half.** Measured (`E1V_EAGER_LIST`, 3
  starts): RssAnon 395.7 MiB, so −26.9 MiB (47 % of the claim). Fission modules go 489 → 315,
  not 173. pivy still loads (`joints_ui` → `joints` → `JointObject`). The full −57 MiB needs each
  side effect moved into a small module that does not import its feature.
- **Manifest.** FreeCAD stores a Python command's `GetResources` once, at registration
  (`src/Gui/Command.cpp:1374`). Fission's `Pixmap` paths depend on the look and on the install
  folder (`fission180/__init__.py:60-75`). So the manifest must hold icon names and call
  `ui_icon_path` at registration, not replay a recorded dict. Some `EDITORS` keys are computed in
  loops (`mesh_ui.py:1318`, `primitives_ui.py:2512-2514`).
- **VR.** The VR palette calls `ribbon_ui.is_active` for every tool of the active tab
  (`vr_menus.py:290`, `_refresh_states` `:556`). Proxies that import on `IsActive` would import
  ~20 modules inside the VR frame loop at the first palette open: a visible hitch. The proxy's
  `IsActive` must not import. Import ahead in idle time instead, or answer from a rule in the
  manifest.
- Once the `*_ui` modules are lazy, `ribbon_ui.is_checked` would import 12 of them while menus are
  built, one of them starting the 1 s timer. E1-13's fix (coordinator id; "E1-15" in this file)
  is therefore a precondition.

### E1-04 The whole ribbon (13 tabs, 125 menus, 358 icons) is built before the first pixel

- **When**: startup, before the main window is first shown. The objects stay for the session.
- **How much**: one `RibbonWidget` costs 0.29–0.32 s, +14.0–14.1 MB malloc (+6.8–8.1 MiB
  RssAnon) and 744 widgets (`exp_ready.py`, 2 starts × 3 repetitions). Its group drop-downs
  alone cost 0.13–0.17 s, +7.3 MB malloc, 1,255 QActions and 125 top-level QMenus. 358 SVG icons
  are parsed on creation (`QIcon(path)` makes a `QSvgRenderer` to check validity): 12–22 ms,
  +0.8 MB. Drawing them at 32 px takes 45 ms more. At start the Home page hides the whole command area
  (`ribbon_ui.py:683-689` `set_home`), so none of it is visible. The SOLID tab alone is 7 of 92
  groups, 22 of 183 big buttons, 130 of 971 menu entries and 106 of 329 icons
  (`ribbon_config.TABS`). Building on demand would save about 0.25–0.3 s before the first pixel,
  ~12 MB, ~650 widgets, ~1,200 actions, ~250 SVG parses. It would also drop the start-up's
  5,215 `_MenuOptions.eventFilter` and 8,581 `tips_ui.eventFilter` calls (cProfile).
- **Evidence**: `ribbon_ui.py:613-633` builds every tab's `GroupWidget`, and `GroupWidget.refresh`
  builds its `QMenu` at once (`ribbon_ui.py:483`). Each menu then calls `shown_key` (1,200 calls),
  `_fusion_tooltip` (1,200) and `ui_icon` (1,270 calls, 358 distinct). cProfile: `_show_ribbon`
  0.475 s, `RibbonWidget.__init__` 0.392, `GroupWidget.__init__` ×92 0.323, `build_menu` 0.232.
- **Fix**: build a tab's page the first time `select_tab` shows it, and SOLID right after the first
  paint (`QTimer.singleShot(0, ...)` once the window is up), so the first design view does not
  wait. Build a group's `QMenu` in `open_menu` (first open), not in `refresh`. Keep a
  `page(tab_id)` / `menu()` accessor that builds on demand, for code that walks
  `group_widgets` (theme change, pins, `ribbon_fit`).
- **Risk**: low to medium. Code or tests that look up a button of a tab that was never shown
  (`Fission180Big_*` by `findChild`) must go through the accessor. The first opening of a tab or
  menu costs its build once (~30 ms for a tab, a few ms for a menu, here).
- **Test**: a GUI test that compares, for every tab, the button object names, tooltips, enabled
  states and menu entry texts with a list recorded before the change. The scenario suite. A
  count test (widgets fewer than ~600 after settling with Home in front).

**Verification (2026-12-14, coordinator id E1-04): CONFIRMED.**

- Re-measured in the running program (`exp_ready.py`, 1 start × 3 repetitions):
  - `RibbonWidget`: 0.295–0.300 s, +13.7–13.8 MB malloc, +6.7–8.0 MiB RssAnon.
  - All group menus: 0.134–0.138 s, +7.1–7.2 MB.
  - 358 `QIcon(svg)`: 13–14 ms.
  - The code at `ribbon_ui.py:613-633`, `:483` and `:683-689` does what the finding says.
- 19 GUI test files find ribbon buttons by object name, or through `group.menu` /
  `page_groups` (e.g. `harness.py:1677`, `inspect_analysis_components.py:207-214`, the
  `vr_menus.py` scenario `:724`). They need the accessor.
- The VR palette reads `ribbon_config` and `big_entries`, not the widgets
  (`vr_menus.py:402-416`). So a VR-only build could skip the desktop ribbon pages entirely.

### E1-05 Other FreeCAD modules Fission does not use load at every start

- **When**: startup.
- **How much**: with AddonManager, Tux, OpenSCAD, Robot, Web, Idf and Test also off (on top of BIM
  and Draft): a further −7 MiB RssAnon, −8 MiB RSS and about −0.1 s (`trim9` vs `fis_nobimdraft`;
  1–3 samples, so the time is within noise). Import times inside a Fission start: NavigationIndicatorGui
  (Tux) 0.17 s (0.16–0.28), Measure 0.11 s (0.10–0.19), AddonManager 0.095 s (0.08–0.16).
- **Evidence**: runs `trim9`, `trim_nofilter` (Fission started cleanly, 0 missing commands).
  Fission's Python imports none of these (grep). Measure was not disabled, because the ribbon may
  name its commands.
- **Fix**: W8's module list for the APK. Do not build or ship modules Fission does not use, or
  pass `--disable-addon` for them.
- **Risk**: a FreeCAD command named by the ribbon or the AI tools disappears. Check with
  `registry.MISSING` (the workbench log line "0 missing commands") and the AI tools' headless run.
  One caveat seen while measuring: with all nine off, a `FreeCADGui.getMainWindow()` call made
  *before any module had imported PySide* (my probe's, not Fission's) failed with
  "Failed to wrap widget" for the rest of the session. Without that early call, Fission started
  normally. So a trimmed build must not call `getMainWindow()` from Python before PySide is
  imported.
- **Test**: start test on the trimmed build: 0 missing commands, no errors, AI tools headless run.

**Verification (2026-12-14, coordinator id E1-05): CONFIRMED; the saving is small.**

- Fission imports none of AddonManager, Tux (`NavigationIndicator`/`PersistentToolbars`),
  OpenSCAD, Robot, Web, Idf or Test. Grep: 0 files; the "Robot" hits are text such as file names.
- Import times in my 3 starts: `NavigationIndicatorGui` 0.154–0.182 s, `AddonManager`
  0.066–0.072 s, `Measure` 0.094–0.111 s.
- Not rerun: the `trim9` RAM figure and the "Failed to wrap widget" caveat.
- Drop Tux together with BIM:
  - `Tux/InitGui.py:43` imports `Arch_rc`, so skipping BIM's InitGui alone still loads it while
    Tux runs.
  - When `Arch_rc` cannot be imported, Tux renames a user's `Mod/BIM` folder
    (`Tux/InitGui.py:47-59`).

### E1-06 The Tasks-panel check runs every 150 ms and searches the whole window each time

- **When**: idle (set up at start; for the idle agent). Counted here because it already ran 46
  times in one profiled run (start plus 5 s idle).
- **How much**: each tick, `_right_overlay()` does `main.findChildren(QTabWidget, "OverlayRight")`
  over the main window's ~1,244 widgets, then two more `findChildren` inside the overlay. A full
  `findChildren(QWidget)` takes 1.3–1.6 ms here (`exp_ready.py`, 10 calls per sample: 13–16 ms).
  At 6.7 Hz that is roughly 7–10 ms of CPU per second (~1 % of a core) for as long as Fission is
  on, more on the Quest. cProfile of the start: 46 calls, 0.054 s in `findChildren`.
- **Evidence**: `shell.py:818-829` (`_empty_panel_on`, `EMPTY_PANEL_MS = 150`), `shell.py:797`,
  `shell.py:668-676`. The timer has no parent, so `findChildren(QTimer)` does not list it.
- **Fix**: keep the overlay in a `QPointer` (find it once, again only when it is gone). Run the
  check on the overlay's `ChildAdded`/`Show`/`Hide` events and on `Gui.Control` dialog changes,
  instead of on a timer.
- **Risk**: low, if every way a task box appears triggers the check. The 150 ms timer is a safety
  net today.
- **Test**: `check_waits.py`-style count: fewer than 1 `findChildren` per second at idle (wrap and
  count). The existing scenarios for the Tasks panel (wheel and clicks over an empty panel).

**Verification (2026-12-14, coordinator id E1-06): CONFIRMED. The per-tick figure was
estimated from a different call.**

- The code is as described (`shell.py:663`, `:668-676`, `:797-831`; started at `:350`, stopped
  at `:649`).
- A tick runs `findChildren(QTabWidget, "OverlayRight")`, which wraps only the matches. So the
  re-measured 1.3–1.4 ms per `findChildren(QWidget)` overstates the cost of a tick.
- The idle agent measured it independently (`idle.md` E2-02): 285–587 µs per tick hot (about
  2–4 ms/s), and 9.3–16.4 ms/s in place with the profiler on. Saving: 2–10 ms/s and 6.7
  wake-ups/s.
- This is the same finding as E2-02: count it once.
- PySide6 has no `QPointer`: keep the widget, and check it with `shiboken6.isValid`.

### E1-07 numpy starts OpenBLAS worker threads; pivy loads 17 MiB, both unused at start

- **When**: startup. The threads live for the whole session.
- **How much**: pivy +17 MiB RssAnon (+22 RSS), 0.05–0.20 s. numpy +6 MiB RssAnon (+13 RSS),
  0.06–0.20 s, plus 3 OpenBLAS threads on this 4-core machine (19 vs 16 threads). On a 6-core
  Quest I expect 5 (OpenBLAS starts one per core minus one; guess, not measured there).
- **Evidence**: gdb thread stacks `blas_thread_server` (`runs/gdb/s1.json.gdb.txt`). Import chains
  (`runs/fis_caller`): `joints.py:53` (`import JointObject`, which imports pivy) and
  `live_shapes.py:28-29` (`import numpy as _np`). No function executed during start uses either.
- **Fix**: mostly solved by E1-03 (the modules that import them stop loading at start). The
  Quest launcher should also set `OPENBLAS_NUM_THREADS=1` (or 2) before Python starts: Fission's
  numpy work is small vectors.
- **Risk**: the thread count can change the last bits of large BLAS sums. Golden models and
  simulation benchmarks compare with tolerances, so run them.
- **Test**: start test: no `pivy`/`numpy` in `sys.modules` after settling with no design. Thread
  count after settling. Simulation benchmarks green.

**Verification (2026-12-14, coordinator id E1-07): CONFIRMED on the desktop. Much smaller on
the Quest.**

- The import chains were checked: `joints.py:52-53` → `Mod/Assembly/JointObject.py:41`
  (`from pivy import coin`), and `live_shapes.py:28-29`.
- **pivy: no saving on the Quest.** There VR is the only screen and starts with Fission, and
  `vr_panels.py:36` imports pivy at module level (so do `vr_pointer`, `vr_room`, `vr_scene`,
  `vr_skybox` and `vr_view`). Its 17 MiB loads at start anyway. With E1-03's eager list it loads
  on the desktop too (`joints_ui.py:3370`).
- **numpy.** `OPENBLAS_NUM_THREADS=1` is already in `quest_mode_core.py:50` (written after this
  report). What is left on the Quest is numpy's ~6 MiB, if nothing else loads it.

### E1-08 The AI stack (45 modules) loads at every start with AI switched off

- **When**: startup. Once E1-03 lands, these paths would keep it at start.
- **How much**: 45 modules, 25,017 lines, import self time 0.029 s (0.027–0.039). Memory roughly
  2–3 MiB (estimate: the measured groups cost 0.09–0.13 MiB per 1,000 lines). cProfile: `ai_ui`
  import 0.050 s, the Home AI panel 0.042 s (`chat_core._docs_index` -> `docs_core.prompt_index`, 551
  `stat` of `docs/ai/reference`). Two failed imports (`keyring`, `secretstorage`) per provider check.
- **Evidence**: with Fission installed but off, 32 AI modules are loaded already at ready
  (`runs/groups`). `legacy.py:510` imports `ai_ui` at every start, to look for an old "sciforge"
  entry in two JSON files. `ai_ui.py:21` imports `bridge`, `bridge_core` and `installers` at module
  level (the 222-tool catalog). `ai_panel_ui.py:153-160` imports `chat_ui` and providers and calls
  `secrets_store.read` for each provider while building Home (`home_ui.py:536`).
- **Fix**: in `repoint_ai_apps`, import `installers` only and `ai_ui` only when an old entry is found.
  `ai_ui.enable` registers its listener without importing the catalog until the bridge really
  starts (`bridge.apply()` with the preference off). Home's AI panel reads the configured
  providers from settings first and imports `chat_ui` when the panel is opened or a key exists.
- **Risk**: low. The panel's list must stay the same (same providers, same "key kept" status).
- **Test**: start test: no `fission180.ai.catalog*` in `sys.modules` after settling with AI off.
  Existing AI panel and `legacy` unit tests.

**Verification (2026-12-14, coordinator id E1-08): CONFIRMED.**

- The code is as described: `legacy.py:509-510`, `ai_ui.py:21`, `ai_panel_ui.py:153-160`,
  `home_ui.py:536`.
- Reproduced (3 starts): 47 AI modules loaded at ready, 22 of them `fission180.ai.catalog*`;
  import self time 0.027–0.042 s.
- Correction: `keyring` and `secretstorage` fail once each per start (import records), not
  twice per provider check.

### E1-09 Event filters on every ribbon button and menu, and one on the whole application

- **When**: per event, all session; created at startup. For the per-event agent.
- **How much**: during one start, `sketch_area_pick.eventFilter` ran 17,574 times,
  `tips_ui.eventFilter` 8,581, `ribbon_ui._MenuOptions.eventFilter` 5,215 (cProfile; 0.13 s with the
  profiler). That is 32,832 `QEvent.type()` calls, each making a Python enum object in PySide 6.8.
- **Evidence**: `sketch_area_pick.py:399` installs on `QApplication` when sketch mode turns on with
  the interface (no sketch needs to be open). `tips_ui.py:329,335`: one filter per ribbon button
  and menu. `ribbon_ui.py:165`: one per menu.
- **Fix**: install the application-wide filter only while a sketch is being edited, or on the 3D
  view's viewport only. With E1-04 the tips and menu filters exist only for built widgets.
  In the filters, compare `event.type()` once against a precomputed `frozenset` of ints.
- **Risk**: low to medium (a sketch pick that relies on events outside the viewport).
- **Test**: count filter calls during 10 s idle and during a scripted mouse move. The sketch-area
  scenarios.

**Verification (2026-12-14, coordinator id E1-09): CONFIRMED. The first fix option breaks
Fusion parity.**

- `sketch_mode.py:384-388` turns `sketch_area_pick` on with the interface, and
  `sketch_area_pick.py:399` installs `_MouseFilter` on `QApplication`. The idle agent measured
  the same filter (`idle.md` E2-08: +2.7–3.1 µs per event, hot).
- **The first option is wrong.** The filter exists for *finished* sketches
  (`sketch_area_pick.py:1-24`): with no command running, a visible sketch's areas are moved a hair
  toward the camera so a click picks them, and `mode()` returns IDLE when nothing is being edited.
  Installing the filter only while a sketch is edited would stop that.
- Use the second option instead: the 3D views' drawing areas through `view_hooks.install`, as
  E2-08 proposes. Or simply no filter while no document is open. Add the frozenset test.
- This is the same finding as E2-08 for the application-wide filter.

### E1-10 MeshGui and SurfaceGui load at start for the MESH and SURFACE tabs

- **When**: startup.
- **How much**: the six FreeCAD GUI modules together: 0.094–0.098 s, +5 MiB RssAnon, +36 MiB
  RSS (shared libraries). MeshGui alone takes 0.066–0.113 s to import (`MeshGui.so` 3.0 MB,
  `SurfaceGui.so` 0.75 MB). PartGui, PartDesignGui and SketcherGui are needed for any design anyway.
- **Evidence**: `workbench.py:6-12` (`_import_sibling_workbench_commands`). `runs/steps`.
- **Fix**: after E1-03/E1-04, import MeshGui and SurfaceGui when the MESH/SURFACE tab is first
  built or one of their commands is resolved. `registry.available_commands()` must not be cached
  before that.
- **Risk**: medium. Command search and AI tools list FreeCAD's Mesh/Surface commands. They need
  the same on-demand import.
- **Test**: start test (`MeshGui` not in `sys.modules`). The mesh and surface scenarios. The AI
  tools headless run.

**Verification (2026-12-14, coordinator id E1-10): CONFIRMED; the saving is small.**

- `workbench.py:6-12` is as described. The ribbon names 9 `Mesh_*` commands
  (`ribbon_config.py`).
- Import times in my 3 starts: `MeshGui` 0.067–0.081 s, `SurfaceGui` only 0.005–0.006 s. So
  deferring SurfaceGui is not worth its risk.
- The +36 MiB RSS is mostly library pages backed by files, which Android can reclaim. Own memory:
  ~5 MiB for all six modules.
- Not checked: whether a design holding a Mesh object loads MeshGui by itself on open.

### E1-11 Saving from the frameless title bar is not proven

- **When**: startup (desktop only; in a VR-only Quest build there is no system title bar at all).
- **How much**: `setWindowFlag(FramelessWindowHint)` is one Qt call costing 0.148 s (cProfile,
  C++ time). With the system title bar, `Activated` took 0.497 s instead of 0.636 (4 vs 5 samples).
  But launch → usable did not move (2.87 vs 2.82 s, spread ±0.3 s), so the saving on the clock is
  **not proven**. The cost seems to move to the window's first show (a repolish of the whole window).
- **Evidence**: `titlebar_ui.py:392` (no native window yet, so `setWindowFlag` reparents the
  window). Runs `titlebar_system` vs `final_fis`.
- **Fix**: when there is no window handle yet, `overrideWindowFlags(flags)` (the window is then
  created with the flag) instead of `setWindowFlag`. In the VR-only build, skip `titlebar_ui`.
- **Risk**: medium on desktops (CI #190 history: keyboard focus after flag changes; Windows uses
  `titlebar_win`).
- **Test**: the title-bar and keyboard-focus scenarios, plus `windows_window_check.py` on Windows.

**Verification (2026-12-14, coordinator id E1-15): UNCERTAIN.**

- `titlebar_ui.py:386-392`: with a window handle the code already uses `overrideWindowFlags`;
  without one it uses `setWindowFlag`.
- Not rerun. The report itself found no wall-clock gain.
- Plausible cause, not checked: `QWidget::setParent` resolves the style again for the whole
  window tree under the application's style sheet.
- Nothing to do on a VR-only Quest build.

### E1-12 Settled comes 1.4 s after usable because of fixed-delay passes

- **When**: startup (and after each workbench switch).
- **How much**: 4 passes of `_show_own_bars` (0/150/600/1500 ms) and 3 of `_hide_toolbars_soon`
  (0/150/600 ms), each a `findChildren(QToolBar)` over the window. Little CPU (~26 ms profiled),
  but the start is not settled until +1.5 s (usable 2.82 → settled 4.20 s). The tests wait for it.
- **Evidence**: `shell.py:174-175`, `shell.py:488-492`.
- **Fix**: one pass after FreeCAD's `loadWindowSettings`/`restoreState` (connect to the main
  window's first `Show` and to the workbench's toolbar updates) instead of fixed delays.
- **Risk**: medium. These passes work around FreeCAD restoring toolbars from its own timers
  (Luca, 2026-10-17). Keep them until the restart test proves the event-driven pass.
- **Test**: `restart_gui.py` (both phases), `quit_gui.py`, `smoke_gui.py`.

**Verification (2026-12-14, coordinator id E1-11): CONFIRMED. Little value on the Quest.**

- `shell.py:174-175` and `:488-492` are as described. Settled at 4.10 s against usable at 2.79 s
  (3 starts).
- The gap matters to the tests and to anything waiting for `settling()`. The user can already
  click at "usable", and the CPU cost is small.
- One of "FreeCAD's own timers" is Tux's toolbar keeper (`Tux/PersistentToolbarsGui.py:247-248`):
  it polls every 500 ms, then restores toolbars on every `workbenchActivated`. If Tux is dropped
  (E1-05), the passes may need fewer delays; prove it with `restart_gui.py`.
- The event-driven fix is not proven safe; the report says so too.

### E1-13 The shortcut map is rebuilt 1,200 times while the ribbon is built

- **When**: startup (and each ribbon rebuild).
- **How much**: `shortcuts.current_map()` is called 1,201 times. Each call copies the dict and
  checks for `shortcuts.json`: 1.3 ms in all without the file (1,201 `stat` in the strace).
  If the user changed a key, the JSON is read and parsed 1,200 times: 24 ms for a 20-entry file
  (plain-Python measurement). `command_options.key_for` is called 1,200 times as well.
- **Evidence**: `ribbon_ui.py:130-138` -> `command_options.py:76-84` -> `shortcuts.py:53-68`.
- **Fix**: read the map once per ribbon or menu build (pass it in), or cache it keyed by the
  file's mtime.
- **Risk**: none if the cache is cleared when the keys are changed (`Change Keyboard Shortcut`).
- **Test**: unit test that changing a key updates the next menu text. A call count in the ribbon
  build.

**Verification (2026-12-14, coordinator id E1-12): CONFIRMED.**

- `shortcuts.py:53-68` and `command_options.py:76-84` are as described. The strace has 1,201
  lookups of `shortcuts.json` (`strace/fis_all.trace`).
- In the running program, 1,000 `current_map()` calls take 5–6 ms with no file (`exp_ready.py`),
  so about 6–7 ms per ribbon build.
- In plain Python with a 20-entry file: 17–20 ms per 1,200 calls (`shortcut_bench.log`).

### E1-14 Import machinery: 44 path entries, 11.5k stat calls, failed imports every start

- **When**: startup, and every later import.
- **How much**: Fission's start makes 5,869 more `stat` and 1,474 more `access` calls than stock
  (strace). 4,818 of the `stat` calls are on FreeCAD's `Mod` folders, because each top-level import
  walks all 44 `sys.path` entries. 23 imports fail, among them `keyring` and `secretstorage` at every
  start (`secrets_store.py:370`). On Android flash that is an estimated 10–30 ms (at 2–5 µs per stat).
- **Fix**: comes mostly with E1-02 (`unchecked-hash` drops the source stat) and E1-03 (fewer
  imports). Remember a failed `keyring` import for the session in `secrets_store`.
- **Risk**: none.
- **Test**: strace count in the start test (optional, Linux only).

**Verification (2026-12-14, coordinator id E1-14): REFUTED as a finding of its own. The counts
are real; the explanation and the fix are not.**

- Recount of `strace/fis_all.trace` against `base_all.trace`: 11,725 against 5,831 `stat`-family
  calls; `access` 1,709 against 235.
- Stock FreeCAD already makes 4,208 `stat` calls on the Mod folders; Fission adds 1,336 there.
  Fission's 5,894 extra calls are:
  - `shortcuts.json`: 1,201 (E1-12);
  - its own `.py` files: 1,137 (2 per module: CPython stats the source even when a `.pyc` exists);
  - other Fission files: 881;
  - Mod-folder searches: 1,336;
  - the standard library: 578;
  - icons: 359;
  - the profile folder: 244.
- "`unchecked-hash` drops the source stat" is wrong (see E1-02).
- Of the 23 failed imports, 21 are the standard library's platform probes (`nt`, `_winapi`,
  `msvcrt`, `winreg`, `org.python.core`...). Fission's are `keyring` and `secretstorage`, once
  each.
- Nothing is left to do beyond E1-12 and E1-03.

### E1-15 Menu ticks import modules while the menus are built

- **When**: startup.
- **How much**: `ribbon_ui.is_checked` imported 10 modules during menu building (0.088 s
  cumulative in cProfile). The same ticks are read again each time a menu opens, in `refresh` on
  `aboutToShow` (`ribbon_ui.py:319-326`), so the reading at build time is duplicate work.
- **Evidence**: `ribbon_ui.py:251-262`, `:308`, `:313`. Caller attribution: `ribbon_ui.py:258`
  `is_checked` with 10 imports, 0.088 s.
- **Fix**: comes with E1-04 (menus built on first open). Until then, do not call `is_checked`
  while building, because `refresh` sets the tick before the menu shows.
- **Risk**: none (the tick is set before the menu is visible).
- **Test**: the scenarios that check ticked entries (selection filters, display modes).

**Verification (2026-12-14, coordinator id E1-13): REFUTED as a start-up saving today. Needed
once E1-03 lands.**

- The "10 imports, 0.088 s" comes from the probe, not from `is_checked`:
  - The probe keeps only the last top-level caller of each module (`e1probe.py`:
    `STATE["callers"][name]` is overwritten on every call).
  - The 0.089 s is the sum of these modules' *first* loads, and those came from `commands.py:695`.
    For example, `simulation_results_ui` took 0.079 s at depth 0 during `Initialize`, and the later
    `is_checked` calls took 0.0 s (`runs/fis_caller`, recomputed; `runs/v_fis`).
- Today `is_checked` imports nothing new.
- After E1-03 it would import 12 modules at ribbon build, one of which starts a 1 s timer. So
  the fix (no `is_checked` while building; `refresh` on `aboutToShow` sets the ticks) belongs with
  E1-03 and E1-04.
- The fix is safe: the tests that read ticks emit `aboutToShow` first, or read a menu that is
  open (`inspect_analysis_components.py:214`, `orbit_feel.py:248-255`).

## Checked and fine, or not measured

- **Icons**: the `tools/fission180/icons_*.py` generators run at build time only. No icon is
  generated at start in the default (dark) look: 0 icon files were written (strace). The Light
  and Neon looks write recoloured copies once into the user folder, then check them with `stat`
  (`fission180/__init__.py:60-91`, `neon_icons.py:63-84`); not measured.
- **No child processes, no network, no Python threads at start**; the Home page reads thumbnails
  on its own worker thread, and network places are checked on a worker thread.
- **Home walks the local "This computer" folder on the GUI thread** (`home_ui.py:806-827`). In a
  fresh profile it is empty, so it was not measured. It grows with the number of designs there;
  worth one measurement with a few hundred designs.
- **Fission's `Init.py` (0.042 s) and `InitGui.py` (0.004 s)** are small. `legacy.at_start`,
  `interface_scale`, `program_version` and `techdraw_threads` are cheap.
- **The look's style sheet** is applied once (`QApplication.setStyleSheet`, 0.072 s, 8,345 characters).
- **`Gui.getMainWindow()` is called 429 times during start** (25 µs each, ~11 ms); minor.
- **Quest wall-clock times**: not measured. Every time here is from the sandbox Xeon; treat the
  Quest multipliers above as guesses.

## Reproduce

```
cd .fission180-cache/quest-native/E1-startup
./run_startup.sh fission final_fis 5 warm                       # Fission as is
E1_AUTOLOAD=NoneWorkbench ./run_startup.sh baseline final_base_none 5 warm
E1_NO_FEATURE_IMPORTS=1 ./run_startup.sh fission nofeat 3 warm   # E1-03 (measurement switch)
E1_EXTRA_ARGS="--disable-addon BIM --disable-addon Draft" ./run_startup.sh fission fis_nobimdraft 3 warm
E1_EXPERIMENT_LINECACHE=1 ./run_startup.sh fission fis_linecache 3 warm
python3 table.py final_fis final_base_none nofeat fis_nobimdraft
```

## Verification (2026-12-14)

Adversarial check of this report. It used the same machine and FreeCAD 1.1.4 AppImage, today's
tree, and the original harness copied into `.fission180-cache/quest-native/E1-startup-verify/`
(the probe copy adds three switches; see its `README.txt`). No source file was changed.

### In plain words (for Luca)

The report's measurements hold up. I re-ran them and got the same memory to within 1 MiB, and
the same counts. Five things change what wave 2 should do:

1. **Draft must stay in the Quest build.** Fission's own Insert SVG, Insert DXF, DXF export and
   DWG export use Draft's import modules. With Draft switched off they fail. Only Draft's
   start-up code can go (what `quest_mode` already does).
2. **Emptying the Python source cache once is not enough.** The first DXF insert on the Quest
   would fill it again (+65 MiB). A two-line wrapper around PySide's check keeps it empty all
   the time. Measured: 48 MiB instead of 208 MiB in a test process.
3. **Loading the command files on demand saves half of what was claimed** (−27 MiB, not −57)
   unless 48 small set-up calls, spread over 38 files, are moved out first. The VR palette
   would also stutter if a command file loaded while you open it in the headset.
4. **pivy's 17 MiB cannot be saved on the Quest.** VR itself needs pivy as soon as it starts.
5. **New, and important for VR:** Python's garbage collector pauses the program for 60–120 ms
   here whenever it checks all 174,000 objects that exist after start. On the headset that is
   several dropped frames each time. One call when start-up has settled (`gc.freeze()`) brings
   the pause to 0 ms.

### Finding numbers

The last five headings of this file are numbered differently from the coordinator's list:

| this file | coordinator |
|-|-|
| E1-11 (title bar) | E1-15 |
| E1-12 (settled) | E1-11 |
| E1-13 (shortcut map) | E1-12 |
| E1-15 (menu ticks) | E1-13 |

E1-01 to E1-10 and E1-14 are the same in both.

### Verdicts (coordinator ids)

| id | verdict | revised saving on the Quest | fix as written safe? |
|-|-|-|-|
| E1-01 | confirmed, corrected | −150 MiB from the clear (−169 with `malloc_trim`); ~30–37 MiB more without the start-up code of BIM/Draft/Tux | no: Draft's files must ship; use the wrapper (measured) instead of a one-time clear |
| E1-02 | confirmed, corrected | +34 MiB and +3.3–5.3 s per start if bytecode is not shipped | yes; `unchecked-hash` does not save the `stat` |
| E1-03 | confirmed (upper bound) | −27 MiB with an eager list (measured), −57 MiB only if 48 side effects move out | no: 48 side effects, not 17; icon names; no import in VR frames |
| E1-04 | confirmed | ~0.3 s, +14 MB malloc, ~650 widgets (re-measured) | yes (accessor for 19 test files) |
| E1-05 | confirmed | ~7 MiB, ~0.1–0.3 s | yes (drop Tux with BIM) |
| E1-06 | confirmed (= E2-02) | 2–10 ms/s CPU, 6.7 wake-ups/s | yes |
| E1-07 | confirmed, Quest smaller | pivy 0 on the Quest (VR loads it); numpy ~6 MiB; threads already handled | yes |
| E1-08 | confirmed | ~0.03–0.1 s, ~2–3 MiB (estimate) | yes |
| E1-09 | confirmed (= E2-08) | ~3 µs × every event | no: "only while a sketch is edited" breaks finished-sketch picking |
| E1-10 | confirmed | ~0.07 s, a few MiB of own memory | yes |
| E1-11 | confirmed | ~1.3 s to "settled" (test time); ~0 for the user | not proven |
| E1-12 | confirmed | 6–7 ms per ribbon build (20 ms with keys changed) | yes |
| E1-13 | refuted today | 0 today; needed with E1-03 | yes |
| E1-14 | refuted (own finding) | covered by E1-12 and E1-03 | n/a |
| E1-15 | uncertain | unproven | not proven |

### Costs in this area the report missed

- **Full garbage-collection pauses.** 173,700 objects are tracked at ready, and 5 automatic full
  collections already run during start. A full `gc.collect()` takes 58–124 ms here (15 samples,
  3 starts, `runs/v_gc`); after `gc.freeze()` it takes 0.00–0.01 ms.
  - When: any time Python decides on a full collection, which on the Quest means a main-thread
    stall of several VR frames.
  - Fix: `gc.freeze()` once start-up has settled, and again after a design opens.
  - Risk: cycles among start-up objects that later die are never collected; measure that after a
    look switch.
  - Test: a stall test that times `gc.collect()` after settling.
- **Import-time side effects of the feature modules**: 48 calls in 38 `*_ui.py` files, including
  a 1 s timer started at import (`simulation_results_ui.py:2637-2642`, also E2-13). They decide
  what E1-03 can save.
- **PySide's check fills linecache again after a one-time clear**, for any later `import X` of a
  large module: `Draft_rc` (26 M characters) on the first Insert SVG/DXF when Draft's InitGui is
  skipped (`Draft.py:38-39`). Fix: wrap `_mod_uses_pyside` (`pyside_check_wrap.py`).
- **`Tux/InitGui.py:43` imports BIM's 38 MB `Arch_rc`**, and `:47-59` renames a user's `Mod/BIM`
  folder when that fails.
- **VR loads pivy at start on the Quest** (`vr_panels.py:36`). pivy's 17 MiB cannot be deferred
  there.
- **Docstrings**: Fission's modules, classes and functions hold ~1.87 M characters of docstrings
  (measured, nested functions not counted). Running with `-OO` would drop them (~2–4 MiB,
  estimate). Fission uses `__doc__` only to copy it (`legacy.py:130`, `extrude_finish.py:80`), but
  FreeCAD and the libraries were not tested with `-OO`. Minor.
- **The probe's caller attribution** keeps the last caller, not the first. That makes E1-13 wrong,
  and the "128 imports at `commands.py:695`" in E1-03 a lower bound.

### Revised ranking for the Quest

1. E1-01 (~150–200 MiB; most already in `quest_mode`, plus the wrapper).
2. The missed gc pause (frame stalls).
3. E1-02 (+34 MiB, +3–5 s if bytecode is missing).
4. E1-03 (27–57 MiB).
5. E1-04 (14 MB, 0.3 s; a VR-only build can skip the desktop pages).
6. E1-05, E1-07 (numpy), E1-08, E1-10.
7. Per-event and idle costs: E1-06 and E1-09, already counted in `idle.md`.
8. E1-12, then E1-11, E1-15, E1-13 and E1-14.

### Reproduce

```
cd .fission180-cache/quest-native/E1-startup-verify
E1V_LINECACHE_NOTRIM=1 ./run_startup.sh fission v_fis 3 warm     # baseline + clear without trim
E1V_EAGER_LIST=$PWD/eager_modules.txt ./run_startup.sh fission v_eager 3 warm
E1_NO_FEATURE_IMPORTS=1 ./run_startup.sh fission v_nofeat 3 warm
E1V_GC=1 ./run_startup.sh fission v_gc 3 warm                    # gc pause, gc.freeze, docstrings
E1_MACRO=$PWD/exp_ready.py ./run_startup.sh fission v_exp 1 warm  # ribbon/menu/icon isolates
python3 table.py v_fis v_eager v_nofeat
python3 ui_side_effects.py ../../../src/Mod/Fission180/fission180   # module-level calls
SR=../../freecad/squashfs-root/usr; PYTHONHOME=$SR LD_LIBRARY_PATH=$SR/lib $SR/bin/python -I pyside_check_wrap.py $SR
```
