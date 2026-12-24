# Qt interface cost: widgets, style sheets, repaints, rebuilds (W7, E8-qt-ui)

Wave 1 measurement and audit, 2026-12-14, branch `experimental-vr`. No source file was changed: each
finding says what to change; wave 2 makes the change with its test. Scripts, raw results and logs:
`.fission180-cache/quest-native/E8-qt-ui/` (not committed; `README.txt` there lists every run).

## In plain words (for Luca)

On the Quest, Fission's 2D interface (ribbon, browser, timeline, command dialogs) still exists: Qt
builds it, lays it out and paints it into memory, and VR shows parts of it as panels by copying
their pixels (`qt-on-quest.md` 4.3). So everything the interface does costs memory, processor time and
battery on the headset, including work for windows nobody can see. I measured what the interface
does when you use it (switching workspaces, changing a design, opening dialogs, hovering, sketching)
and looked for waste. Biggest saving on the Quest first:

1. **Command dialogs are never freed** (E8-01). Each time an Extrude or Fillet dialog is opened and
   cancelled, about 0.5-0.7 MB stays in memory for good (the whole dialog's Python side, its preview
   pieces of the 3D scene, ~1,350 Python objects). The cause is one small coding pattern (a helper
   class made anew inside a function) that PySide never lets go of once it is used as an event
   filter: proven on its own outside Fission (100 of 100 kept, against 0 with the class made once).
   Over a long session of a few hundred commands that is 100+ MB of the Quest's 8 GB, never given
   back. The fix is mechanical and changes nothing you see.
2. **Every sketch you open leaves a full copy of FreeCAD's menus behind** (E8-02): 58 hidden menu
   widgets and 1.2-1.6 MB per sketch opened and closed, never freed. This is a FreeCAD bug (it clears
   its menu bar on every workbench change without deleting the menus), which Fission triggers each
   time a sketch opens and closes. Deleting the leftovers in the measurement freed 6.5 MB after five
   switches. Fission can clean them up itself; FreeCAD can be patched too.
3. **On the Quest, the browser and the timeline keep reading the whole design although nobody sees
   them** (E8-03). They are only visible in VR when the X panel is open, yet after every change they
   re-read the design (40-50 ms of the main thread on a 40-body design here, more on the headset: a
   visible stutter in VR) and poll while idle. Pausing them while the X panel is closed removes all of
   it.
4. **Panels re-apply a style that did not change** (E8-04). Setting a widget's style again with the
   same text costs 0.27-0.31 ms each here (Qt recomputes the widget's look), against 0.0006 ms to
   check first. Sketch > Move/Copy does it three times on every drag step (0.44 ms -> 0.045 ms per
   step with the check), CAM Simulate 17 times a second while playing, the command tips on every tip
   shown. A one-line check fixes it.
5. Smaller: clicking a browser eye or renaming re-reads the whole design (E8-05); on the Quest the
   ribbon, status bar, ViewCube and nav bar still paint into memory although VR never shows them
   (E8-06); adding a step repaints every timeline step (E8-07); a blinking text cursor in a dialog
   shown in VR makes VR copy the whole dialog twice a second (E8-08).

Good news, also measured: no software blur or shadow effects are active (FreeCAD's overlay has them
attached but switched off), no animations run outside Neon Lights, no picture is scaled inside a
paint, fonts load once (Neon only), switching ribbon tabs and workspaces creates no widgets, and the
app-wide style sheet costs little per paint (switching it off made panels at most ~0.7 ms faster to
draw, some slower). The interface is idle when nothing happens (E2 measured 0 widget paints at idle
in the normal looks).

Not measured here: the Quest itself. This is a 4-core x86 sandbox shared with other agents' builds
(load average 5.5-5.9 during the runs), Mesa llvmpipe, no GPU. Counts (widgets, events, paints, style
recalculations, objects, bytes) are the same on the headset; times will be larger there (Python and
Qt's raster painting on a phone-class ARM core: a guess of 2-4x, not measured). Memory numbers carry
over (both 64-bit).

## How it was measured

Real FreeCAD 1.1.4 (`.fission180-cache/freecad/squashfs-root`, the AppImage the tests use, PySide6
6.8.3) with Fission 180 from this checkout linked in as a user module (as `run_tests.sh` does), under
Xvfb with `tools/fission180/gui_env.sh`'s screen (1920 x 1200, 96 DPI), fonts and Mesa llvmpipe, a
throw-away profile per run, `FISSION180_NO_INTERNET=1`. In `.fission180-cache/quest-native/E8-qt-ui/`:

- `probe_mod/e8_early.py`, loaded from the profile's `Mod/AAAE8Probe` before any `InitGui.py`: wraps
  `QWidget.setStyleSheet` and `QApplication.setStyleSheet` (records call site, widget class, time,
  then calls the original with the same arguments). Fission's own style-sheet hook
  (`theme.py:691-711`) wraps this wrapper, so every Python `setStyleSheet` passes it.
- `qt_probe.py`, run by FreeCAD as the GUI scenarios' launcher runs a scenario. It waits for
  Fission's start to settle, then per phase: builds a 40-body design (each body a sketch + Pad, as
  the E2-idle probe: 125 objects, 80 timeline steps, 98 browser rows) and drives actions. Every action
  runs in a "window": an application-wide counting event filter (every event by type; paint events
  by receiver with their painted area; widgets added; polishes), main-thread CPU from
  `/proc/self/task/<pid>/schedstat`, `mallinfo2` (malloc in use), widget counts, style sheets set,
  wrappers on `BrowserWidget` / `TimelineWidget` `refresh`, `_rebuild`, `_sync_selection` (count and
  own time; the methods run unchanged), the `doc_epoch` counter, and `cProfile` in one repetition.
- `run_probe.sh RUN PHASES` starts it. Runs used: `A1` (inventory, workspaces), `B1` (document
  changes x5, forced rebuilds x6, hover, style-sheet micro tests, VR-style grabs with the app style
  sheet on/off, dialogs), `D1`, `E1`, `F1`, `G2`, `H1` (sketch cycles, workbench switches, Move/Copy
  panel, dialogs opened and cancelled, object growth and its referrer chain, idle before / after).
- `micro/filter_keepalive.py`, `micro/class_per_call.py`: plain PySide6 6.8.3 (the AppImage's
  Python, offscreen), no FreeCAD, for E8-01's mechanism.

Caveat: in `B1` and `D1` dialogs were closed with `Gui.Control.closeDialog()`, which skips the panels'
own Cancel; that left preview event filters installed and stacked (see "Checked" below), so B1/D1
dialog timings after the first dialog are inflated and their leak numbers are not used. All leak
numbers below come from `E1`, `F1`, `G2`, `H1`, which press the panel's Cancel button as a person
does (`harness.task_button`).

## The interface in numbers (40-body design unless said)

| What | Measured | Run |
|-|-|-|
| Widgets at Home / visible | 1,252 / 75; 194 top-level widgets (1 visible) | t1 |
| ... of which in the ribbon bar | 751 (60 %); 190 hidden `QMenu` with 1,740 actions; 400 `QToolButton` | t1 |
| Widgets with a 40-body design / visible | 1,348 / 256 (+80 timeline step buttons) | t1 |
| Per workspace (total / visible) | DESIGN 1,374 / 256, ANIMATION 1,375 / 156 (+27 made on first entry), MANUFACTURE 1,374 / 152, VIEW 1,377 / 54, SIMULATION 1,374 / 159 | A1 |
| Sketch edit | +340 widgets while in edit (1,359 -> 1,699) | C1 |
| Command dialog widgets made per open | Box 42-48, Fillet 115-121, Extrude 202-208 | B1 |
| App style sheet | 8,284 characters, 80 rules, set once at start (77 ms) | t1 |
| Widgets with an own style sheet | 12 at Home, 14 with a design, 24 in sketch edit | t1, C1 |
| Workspace switch (call + events, 3 cycles) | ANIMATION 141-235 ms, back to DESIGN 163-232, MANUFACTURE 95-100, VIEW 165-208, SIMULATION 209-265; 147-308 paints; 0-27 widgets made | A1 |
| Ribbon tab switch | 23-80 ms, 25-57 paints, 0 widgets made (all built at start: E1-04) | A1 |
| Browser read (no change) / forced rebuild | 24-38 ms / 28-47 ms, of which the Qt rebuild (98 rows) 2.9-8.3 ms | B1 |
| Timeline read (no change) / forced rebuild | 11.6-13.8 ms / 14-33 ms, of which the rebuild 1.8-4.2 ms | B1 |
| One picture of a panel (`QWidget.grab`, what VR does) | browser 256 x 788: 2.8-3.2 ms; timeline 1,800 x 43: 3.0-6.2; ribbon 1,800 x 147: 3.3-4.3; Box dialog 382 x 594: 2.2-2.9 | B1 |
| `setStyleSheet` with the same text on a shown label | 230-331 us (medians 265, 307); a container of 31 widgets: 17-26 ms | B1, t2 |
| One Python app-wide event filter | +2.7-3.0 us per event (7.8-8.1 against 4.9-5.4 us) | C1 |

## Findings (largest saving on the Quest first)

### E8-01 Command dialogs are never freed: their event-filter classes are made per call

- **When**: per operation: every Extrude / Fillet / other dialog with drag arrows or a preview,
  opened and closed (OK or Cancel). RAM, for the rest of the session.
- **How much**: dialog opened and cancelled with its Cancel button, slope over 6-8 cycles after a
  warm-up: Extrude **+0.54 MB malloc per cycle** (E1 395.91 -> 399.15 MB over 6; H1 388.30 -> 392.08
  over 7; F1 0.73), **+1,346 Python objects per cycle**, RssAnon +0.35 MB per cycle; Fillet +0.42-0.68
  MB and +729 objects per cycle; Box +0.055 MB and +224 objects (no arrows at that stage). The widget
  count stays constant (1,458 in E1), so the C++ widgets are deleted, but their Python side stays.
  Per Extrude cycle (F1): +9 `taskui.DistanceField`, +5 `extrude_ui.SelectionField`, +8
  `preview.FormulaInput`, +8 `handle_look.PixelScale`, **+14 `pivy.coin.SoSeparator`** (preview and
  handle scene pieces), +67 `QWidget`, +45 `QLabel`, +22 `QScrollBar` wrappers, +914 weakrefs; per
  Fillet cycle +7 `Shiboken.ObjectType` and +7 `QMetaObject` (new classes kept). After 3 Extrude
  cycles, 3 `ExtrudePanel` objects are alive (G2), only one of them held on purpose
  (`ExtrudePanel.last`, `extrude_ui.py:598, 611`). Quest estimate: a session with 200 such dialogs
  keeps ~100-140 MB (the count of dialogs is a guess; the per-dialog numbers are measured).
- **Evidence**: referrer chain of a cancelled `ExtrudePanel` (G2, `qt_probe.py ph_leakchain`):
  `ExtrudePanel <- bound method ExtrudePanel._dragged <- taskui.ArrowDragger <- bound method
  ArrowDragger._poll <- taskui.PollOnMove <- cell <- function PollOnMove.__init__.<locals>.MoveFilter.eventFilter
  <- MoveFilter's class dict`. `taskui.py:418-442`: `PollOnMove.__init__` defines `class
  MoveFilter(QtCore.QObject)` inside the function, its `eventFilter` closes over `guard = self`, and an
  instance is installed with `installEventFilter` (`:442`); `remove()` (`:453-460`) removes the filter
  but the class stays. Mechanism proven without Fission (`micro/filter_keepalive.py`, PySide6 6.8.3):
  a class made per call whose method closes over its holder, once used with `installEventFilter`,
  keeps **100 of 100** holders alive after `gc.collect()`, removed or not; the same class defined once
  at module level with the holder on the instance: **0 of 100**. Without `installEventFilter` the
  per-call class is freed (`micro/class_per_call.py`: 0 of 200), so it is the filter use that pins
  the class. The same pattern (a Qt class defined inside a function or `__init__` and installed as an
  event filter, closing over its owner), found by an AST scan of `fission180/`:
  `taskui.py:424` (MoveFilter, per drag handle), `taskui.py:1176` (KeyFilter, `:1189`),
  `preview.py:546` (`UndoCancels.KeyFilter`, app-wide, every preview dialog), `handles3d.py:105`
  (app-wide), `extrude_ui.py:1273` (MouseFilter), `blend_field.py:124, 271`, `value_limits.py:822`
  (app-wide), `theme.py:319` (`keep_opaque.Watch`, per OwnBackground panel in the overlay). Neon's
  `_make_filter` / `_filter_class` factories (`neon_*.py`) and `quest_mode._Hook.make` build their
  class once and are not affected.
- **Fix** (behaviour identical): define each filter class once at module level and give it its
  owner as an attribute (`self.guard = guard`; or a `weakref` to it), e.g. `class _MoveFilter(QObject):
  def __init__(self, guard): super().__init__(); self.guard = guard`, and in `PollOnMove.__init__`:
  `self.filter = _MoveFilter(self)`. Same for the other sites listed. `remove()` can also drop
  `self.filter.guard = None`. Separately, `ExtrudePanel.last` keeps one closed panel (with its
  preview nodes) on purpose; if only its settings are needed, keep those instead of the panel.
- **Risk**: low (the same code runs, from a class made once); the filters must still be removed where
  they are today.
- **Test**: unit test of `taskui.PollOnMove` with a stub poll: after `remove()` and `gc.collect()` a
  `weakref` to the owner is dead. GUI scenario: open Extrude, Cancel, five times; assert at most one
  `ExtrudePanel` (`ExtrudePanel.last`) and no `taskui.DistanceField` beyond the live dialog's in
  `gc.get_objects()`, and malloc growth per cycle under 0.1 MB (`qt_probe.py ph_leak` /
  `ph_leaktypes` measure both). The extrude / fillet / hole / pattern GUI scenarios stay green.
- **Verification (2026-12-14): CONFIRMED (leak, size, fix); the mechanism is stated wrongly, the site
  list needs two corrections, and the fix leaves a smaller second leak.**
  - *Leak re-measured, and the fix tried* (real FreeCAD 1.1.4 + Fission under xvfb, 8-body design,
    Extrude then Fillet opened and closed with the panel's Cancel 8 times each;
    `E8-qt-ui-verify/leakfix_probe.py`, `run_leakfix.sh`, `out/V0.json`, `V1.json`, `V2.json`):
    as-is, per cycle after the first: Extrude **+521-555 KB malloc, +1,124 Python objects**, Fillet
    **+634-684 KB, +731**; after 8 cycles 8 `ExtrudePanel`, 16 `PollOnMove`, 72 `DistanceField`, 113
    `SoSeparator` alive, +7 classes per Fillet cycle (`Shiboken.ObjectType` 976 -> 1025). With the
    report's fix applied at run time by the probe (each per-call filter class swapped right after
    its `__init__` for one defined once, owner as an attribute: `PollOnMove`, `TypeOverView`,
    `UndoCancels`, `blend_field.ValueField.Steps`, `blend_field.SaveFinishes`, `theme.keep_opaque`;
    no source changed): **1 `ExtrudePanel` (the `last` one), 0 `PollOnMove`, 1 `SoSeparator`, no new
    classes** after 8 cycles; Extrude +96-187 KB and +313 objects per cycle (plus one +1.1 MB step
    at the third cycle in both fixed runs, not repeated), Fillet +164-210 KB and +141. So the fix removes about **70-75 %** of the leak (Extrude ~0.54 -> ~0.14 MB per cycle, Fillet
    ~0.66 -> ~0.19).
  - *What is left after the fix* (`out/V2.json grown`, cycles 2 -> 7): per Extrude cycle +60 `QWidget`,
    +22 `QScrollBar`, +17 `QLabel`, +14 `QFrame`, +11 `QListView`, +9 `QLineEdit`, +9 `QAbstractSpinBox`
    Python wrappers of widgets Qt already deleted (the widget count stays 1,286), +137 weakrefs, +9
    `AttributeError` ("'QAbstractSpinBox' object has no attribute 'valueChanged'", with no Python
    referrer, so held from C; most likely one per `DistanceField` from `self.widget.valueChanged.connect`,
    `taskui.py:253`, on FreeCAD's QuantitySpinBox, which PySide sees as a `QAbstractSpinBox`: 9 fields
    per Extrude dialog, 9 errors per cycle; inferred, not traced; a plain `QAbstractSpinBox` does not
    keep such errors, `micro/attr_error.py`) and +8 `QTreeWidgetItemIterator`
    (`browser_ui._items`, `:1564-1568`). Not traced to a root here. Hence the report's test threshold
    ("malloc growth per cycle under 0.1 MB") **fails with E8-01's fix alone** (0.13-0.19 MB measured):
    wave 2 must find this second holder too, or set the threshold to what it reaches.
  - *Mechanism, corrected*: it is not `installEventFilter` that pins the class. A PySide6 6.8.3
    instance holds **two** references to its class but reports only one to Python's garbage
    collector (`micro/typeref.py`: the class's reference count rises 2.0 per instance, a plain
    class's 1.0; `micro/traverse.py`: `gc.get_referents` lists the class once), so **a reference
    cycle that runs through a PySide class object is never collected**. A per-call class whose
    method closes over an object that holds an instance of it is such a cycle, filter or not
    (`micro/pin_mechanism3.py`: PollOnMove's shape with `installEventFilter` 50/50 kept, **without
    it also 50/50**; the class made per call but taking its owner as an attribute 0/50; the same
    closure cycle with a plain Python class 0/50; `micro/typeref.py`: instance -> per-call QObject
    class -> closure -> instance, 50/50 kept). `class_per_call.py` found 0 kept only because its
    closure held an unrelated object, not the instance's holder. The original
    `filter_keepalive.py` result was reproduced (100/100 vs 0/100, 2 runs). So wave 2's rule is
    "no PySide (or pivy) subclass defined inside a function whose methods use the function's
    locals", whatever it is used for.
  - *Sites, corrected* (AST scan of `fission180/` for Qt subclasses defined in a function and
    closing over its locals: `E8-qt-ui-verify/scan_nested_qt_classes.txt`, 27 classes, 17 with
    closures): leaking as described: `taskui.py:424` (holds the panel through `poll`: the big one),
    `blend_field.py:124` (the field and its panel), `theme.py:319` (the panel widget's Python side),
    `taskui.py:1176`, `preview.py:546`, `blend_field.py:271` (these three set `panel = None` in
    `remove()`, so only the small guard object and its class stay). **Not leaking** on the normal
    path: `handles3d.py:105` (`remove()` drops the filter: `self.filter = None`, `:142-143`, which
    breaks the cycle), `extrude_ui.py:1273` (the panel's close drops `_mouse_filter`, `:1339`),
    `value_limits.py:822` (its class closes over `kinds`, `move`, `none` only, not over its owner).
    **Missing from the list**: `neon_popups.py:377` (`Overlay` per Neon error glitch, closes over
    `owner`, which holds it as `self.overlay`), `vr_pointer.py:247` (`Filter` per `RealMouseGuard`,
    closes over `guard`, which holds it as `self.filter`, `:166`: one per VR pointer, small).
    Converting the non-leaking ones too is harmless and keeps one rule.
  - Fix safe: the probe ran both dialogs 8 times each with the swapped classes and no error
    (`errors: []`); the GUI scenarios named in the test remain the proof.

### E8-02 Each sketch opened and closed leaves a full set of FreeCAD menus behind (FreeCAD core)

- **When**: per operation: every workbench change, which FreeCAD does twice per sketch edit (into
  Sketcher and back). RAM, for the rest of the session.
- **How much**: per sketch entered and left (D1, 5 cycles): **+58 widgets, +1.58 MB malloc**, +678
  Python objects, linear (in edit 1,758 -> 1,990; after leaving 1,561 -> 1,793). Workbench switched
  to Sketcher and back with no sketch (E1, 5 cycles): +58 widgets, +16 menus left directly under the
  menu bar, **+1.19 MB per cycle**; deleting the 93 left-over menus after 5 cycles freed **325 widgets
  and 6.46 MB**. Quest estimate: 50 sketches in a session keep ~60-80 MB.
- **Evidence**: `src/Gui/MenuManager.cpp:224` `menuBar->clear();` then `:226` reads
  `menuBar->actions()` (now always empty, so the reuse branch never runs) and `:240` makes a new
  `QMenu` per top-level menu with `menuBar->addMenu(...)`. `QMenuBar::clear()` removes the actions;
  the menus stay as children of the menu bar. Grown types after 3 sketch cycles (D1): `QMenu#&File`,
  `&Edit`, `&View`, `&Tools`, `&Macro`, `&Windows`, `&Help`, `Standard &Views`, `&Zoom`, `&Stereo`, ...
  +2 each per cycle, Sketcher's +1 each, 21 unnamed submenus. Fission hides the menu bar
  (`shell.py:547-551`) and never shows these menus, so all of them are dead weight.
- **Fix**: either (a) Fission: in `shell.on_workbench` (`shell.py:74`, connected to
  `workbenchActivated`, `:64-71`), after FreeCAD's setup, `deleteLater()` every direct `QMenu` child
  of the menu bar whose `menuAction()` is not in `menuBar.actions()` (E1 did exactly this as an
  experiment); or (b) FreeCAD patch in `MenuManager::setup`: before `menuBar->clear()`, collect the
  menus of the current actions and `deleteLater()` them (with a `FISSION180:` comment and a
  `core-patches.md` entry). (a) needs no core change. The application menu that copies FreeCAD's
  menus (`ribbon_ui.py:933-941`) reads `menuBar().actions()` when opened, so it sees only live ones.
- **Risk**: low-medium: something holding a pointer to an old menu would see it deleted. In FreeCAD
  the commands own their actions (not the menus), and `MenuManager` keeps no menu pointers; Python
  wrappers held by Fission: none found (grep `menuBar()`: `ribbon_ui.py:933`, `shell.py:548, 556`).
- **Test**: GUI scenario: enter and leave a sketch 5 times; the count of `QMenu` widgets and of all
  widgets is the same after the 2nd and the 5th cycle (`qt_probe.py ph_sketchcycle`,
  `ph_workbench`); FreeCAD's menus still work from the application menu (open it, run Help > About).
- **Verification (2026-12-14): CONFIRMED; fix (a) safe with the test above.** Code read again:
  `src/Gui/MenuManager.cpp:224` `menuBar->clear()`, `:226` `actions = menuBar->actions()` (empty, so
  `findAction` never finds a menu to reuse), `:240` `menuBar->addMenu(...)` creates a new menu each
  time; nothing deletes the old ones (`:264-267` only hides the actions still listed). Sketch edit does
  switch workbench (FreeCAD's `EditingWorkbench` property, `src/Mod/Sketcher/Gui/ViewProviderSketch.cpp:609-613`,
  default `SketcherWorkbench`). The raw data agree with the numbers: `E1.json workbench` 1491 -> 1549
  -> 1607 -> 1665 -> 1723 widgets, orphans 29 -> 45 -> 61 -> 77 -> 93, malloc +1.18 MB per round trip;
  `workbench_orphans_deleted` 93 menus, 325 widgets, 6,458,240 bytes; `D1.json sketchcycle` 1561 ->
  1793 widgets and 398.22 -> 404.55 MB over 4 cycles (+58 widgets, +1.58 MB each). Fix (a) runs at the
  right moment: FreeCAD activates the workbench (menus built, `Workbench::activated` ->
  `MenuManager::setup`, `src/Gui/Workbench.cpp:468-471`) before `MainWindow::activateWorkbench`
  emits `workbenchActivated` (`src/Gui/Application.cpp:1845-1847`). The only Fission reader of
  FreeCAD's menus (`ribbon_ui.py:933-940`, the application menu, and `report_ui.add_help_entry`,
  `report_ui.py:451-469`) reads `menuBar().actions()` afresh each time it opens and keeps no pointer.
  Not re-run here (data and code agree). Extra note: the D1 sketch cycle also grew **+678 Python
  objects per cycle** against +20 for the plain workbench switch (E1): about 0.4 MB of each sketch
  cycle's 1.58 MB is something else than these menus (not traced; see "Missed" in the verification
  section).

### E8-03 On the Quest the browser and the timeline work for a panel nobody sees

- **When**: per operation (every design change), per event (selection, hover in the 3D view) and idle,
  on the Quest whenever the X panel (browser + timeline on the left controller) is closed: most of
  the time.
- **How much**: per design change on the 40-body design (B1, reps 1-4, no profiler): browser read
  25.6-45.0 ms (+ rebuild 2.9-5.7 ms when rows change) and timeline read 12.1-22.7 ms (+ rebuild
  2.0-5.1 ms when steps change): **~40-50 ms of the main thread per change**, in one go (VR's frame
  budget at 72 Hz is 13.9 ms: on the Quest, with a 2-4x slower core, an estimated 6-14 frames). Idle:
  the 5-second safety read (E2-04: browser 26-44 ms + timeline 12-24 ms each time, measured again in
  H1) and the browser's selection walk 3-5 ms per 2 s (B1 `noop`): ~10 ms/s here. Per hover in the 3D
  view the browser also looks for the row to light (S03-05). Paints: the timeline repaints its steps
  on every change (E8-07), the browser its viewport.
- **Evidence**: on the Quest every window is "shown" off screen (`quest_mode.py:16-20`,
  `qt-on-quest.md` 4.3), so the docks count as visible. The browser starts its 500 ms poll and its
  selection observer when shown (`browser_ui.py:1402-1426`, from `:3040-3061`) and stops only in
  `stop()` (`:1428-1437`); the timeline likewise (400 ms, `timeline_ui.py:726-729`, `start` `:744-755`,
  `stop` `:757-767`, `show` / `hide` `:1887-1899`). VR shows them only in the X panel
  (`vr_windows.py:160-230`: `XPanel.update` mirrors `_browser_widget()` / `_timeline_widget()`
  (`:92`, `:101`) when `open_panel_name(ctx) == "x"`, `close()` `:225`). `doc_epoch.SAFETY = 5.0`
  (`doc_epoch.py:23`).
- **Fix** (Quest mode only; the PC unchanged): when the X panel closes (and at Quest start), call the
  browser's and the timeline's `stop()`, and mark them stale; their `refresh(force=True)` from commands
  (52 call sites: `grep -rn "refresh(force=True)"`) returns at once while stopped and only marks them
  stale. When the X panel opens, `start()` (which already refreshes before the first picture). After
  E2-04's fix (event-driven polls) the per-change reads remain, so this saving stands on its own.
- **Risk**: medium: code that reads the browser's rows for logic while it is stopped would see old
  rows. Readers found: `manufacture_browser.py:216` (`item_for`), the browser's own `find` (tests,
  Find in Browser). Find in Browser from VR must open the X panel first (it does: it shows the row).
- **Test**: Quest-mode GUI test (`FISSION180_TEST_QUEST_MODE=fake`, as `quest_mode_gui.py`): with the X
  panel closed, change the design 5 times: `BrowserWidget.refresh` / `TimelineWidget.refresh` run 0
  times (wrappers as in `qt_probe.py wrap_methods`); open the X panel: its first picture shows the
  changed design (rows and steps match `timeline_ops.timeline`). `xr_check.sh` green.
- **Verification (2026-12-14): the cost is CONFIRMED in Quest mode; the fix as written is NOT safe
  (it would change how designs behave on the Quest).**
  - *Measured in Quest mode* (`E8-qt-ui-verify/quest_probe.py`, `run_quest.sh`, `out/Q1.json`: real
    FreeCAD + Fission with `FISSION180_TEST_QUEST_MODE=fake`, the pretend headset of `fake_xr.py`
    started as `quest_mode_gui.py` starts it, VR running (70 frames), main window off screen,
    **X panel closed** (`open_panel_name` None), 8-body design): browser and timeline "visible",
    both poll timers active; each of 3 design changes ran `BrowserWidget.refresh` 1, `.tree` 1,
    `TimelineWidget.refresh` 1; 6 s idle ran 2 browser and 1 timeline safety reads. So on the Quest
    every change pays the reads for panels nobody sees, as claimed (times as in B1).
  - *Why `stop()` must not be used*: `TimelineWidget.stop()` (`timeline_ui.py:757-767`) also calls
    `ops.remove_guard()` (`timeline_ops.py:341-348`), which takes away the `RecomputeGuard` document
    observer that settles the design after every recompute (`timeline_ops.py:248-276`), and removes
    the `_UndoWatcher` (`timeline_ui.py:418-428`) through which Fission recomputes after Undo / Redo
    as Fusion does (`after_undo`, `:769-794`). On the PC the timeline is stopped only when Fission's
    interface is switched off (`shell.py:385-397`). Stopping it whenever the X panel closes would
    leave red / waiting steps after an undo and skip the settle step on the Quest: a behaviour change.
    On the browser side, `refresh()` is what keeps Fusion's Active Component Visibility up to date
    (`browser_ui.py:1503` -> `_follow_active` `:825-833` -> `component_look.update`; "The browser
    calls update() as it follows the active component", `component_look.py:9-11`; no other caller):
    a `refresh(force=True)` that only marks the browser stale would leave the 3D view un-dimmed (or
    wrongly dimmed) in VR after a component is activated or a body added, until the X panel opens.
  - *Fix that keeps behaviour*: Quest mode only, while the X panel is closed: stop only the two poll
    timers (`_timer`) and make `refresh()` skip the design read and row rebuild (mark stale), but keep
    everything `start()` installed (doc_epoch, undo_fast, `ops.install_guard`, the undo watcher) and
    still run `_follow_active(doc)` on each change (it reads only the active component,
    `component_look.py:66-96`); the selection observer may pause. On opening: refresh before
    `XPanel._keep` builds the mirror (`vr_windows.py:213-221` checks `isVisible()` first; the
    timeline's `_follow_history_mode` may hide its dock on that refresh). Saving unchanged (the reads
    are the cost); risk medium. Add to the test: in Quest mode with the X panel closed, activate a
    component and check the outside bodies are dimmed; undo a step and check the design recomputed.

### E8-04 Style sheets set again with the same text re-style the widget each time

- **When**: per event: Sketch > Move/Copy (and Mirror, Scale, Pattern) on every drag step of a handle;
  CAM Simulate on every playback tick; simulation panels on every preview; command tips on every tip
  shown; the solve status window every 150 ms while solving.
- **How much**: on a shown `QLabel` of a command dialog under Fission's app style sheet,
  `setStyleSheet(same text)` costs **230-331 us** (B1, 5 x 200 calls, medians 265-307 us; with or
  without Fission's hook alike) and sends 1 `StyleChange` and 2 `PaletteChange` events, plus a repaint;
  comparing `styleSheet()` first costs **0.5-0.6 us**, `setText(same)` 0.55-1.1 us. On a container of 31
  widgets: **17-26 ms per call** (63 `StyleChange`, 122 `PaletteChange`, 4 `Polish` per call). In place:
  Move/Copy's `MovePanel.refresh` sets 3 style sheets per call: **0.42-0.46 ms per refresh, 0.045 ms
  with unchanged style sheets skipped** (E1, 2 x 50 calls; the experiment swapped the probe's wrapper,
  no source change). VR moves the pointer once per frame, so a drag runs ~72 refreshes a second:
  ~30 ms/s here, an estimated 60-120 ms/s on the Quest. CAM Simulate: one restyle per 60 ms tick,
  ~4.5-5 ms/s here. During widget construction (not yet shown) a style sheet costs only 0.02-0.15 ms
  (B1 `stylesheet_dialog` rows), so only re-styling shown widgets matters. This corrects S13-15 / sweep-14
  ("0.077 ms for three", "negligible"), which were measured on a synthetic panel without Fission's app
  style sheet: in the real window it is about 10x more.
- **Evidence**: `sketch_move_tool.py:1393-1415` (`setStyleSheet` at `:1399`, `:1409`), reached from
  `drag_grab` (`:901-923`) -> `_changed` (`:494-498`); `sketch_mirror_tool.py:604-605`,
  `sketch_scale_tool.py:353, 356`, `sketch_pattern_tool.py:1498`; `manufacture_simulate_ui.py:217, 232`
  in `show_now` (`:183`), called by `_tick` every `TICK_MS = 60` (`:25`, `:108-109`, `:156-167`);
  `simulation_panels.py:1251-1254` (`_preview`); `simulation_solve_dialog.py:751-789` from the 150 ms
  poll (`:342-343`, `:473`); `tips_ui.py:124-143`: guarded in Neon (`:130`), not in the other looks
  (`:137`), called from `fill` (`:157-159`) on every tip; `animation_timeline_ui.py:745` (already
  S03-04). Qt re-polishes on every `setStyleSheet` of a polished widget without comparing the text
  (`QWidget::setStyleSheet` -> `QStyleSheetStyle::repolish`); the measured events confirm it. Two
  places already guard (`parameters_complete.py:289-296`, `tips_ui.py:130`).
- **Fix**: compare before setting. Simplest everywhere: in Fission's hook (`theme.py:701-708`), after
  translating, `if widget.styleSheet() == text: return`. Narrower: a helper `theme.set_style(widget,
  text)` used at the sites above. Behaviour identical: Qt would compute the same look.
- **Risk**: low. A caller that re-sets the same text on purpose to force a re-polish after changing a
  dynamic property would stop working; grep finds none in Fission (`setProperty` followed by
  `setStyleSheet`: only `parameters_complete.py:296`, which is already guarded); the property-driven
  ones use `unpolish/polish` explicitly (`timeline_ui.py:1170-1171`, `sketch_draw.py:647-648`, ...).
  The hook also sees other add-ons' Python calls: the helper variant avoids that.
- **Test**: unit test of the guard (a fake widget records calls). GUI: Move/Copy scenario
  (`sketch_move` scenarios) green; a counting test: 50 `MovePanel.refresh()` with nothing changed send
  0 `StyleChange` events (`qt_probe.py ph_sketchmove`).
- **Verification (2026-12-14): CONFIRMED; fix safe.** Re-measured on its own (plain PySide6 6.8.3,
  offscreen, Fission's `theme._QSS` with every colour filled in: 8,222 characters, 80 rules;
  `E8-qt-ui-verify/micro/same_qss.py`, 2 runs x 5 x 200 calls): `setStyleSheet(same text)` on a shown
  button **61-102 us** (medians 74-75), and exactly 1 `StyleChange` + 2 `PaletteChange` per call; the
  compare-first guard 0.3-1.2 us (median 0.4) with no event; the same text on a dialog of 61 widgets
  7.1-9.2 ms (7,438 `StyleChange` for 20 calls). The real window's 230-331 us is about 3x this bare
  case (deeper parents, more widgets); the mechanism and the event counts agree. `setStyleSheet("")`
  on a widget with no own sheet is already cheap (0.2-1.9 us: Qt returns early), so in
  `MovePanel.refresh` (`sketch_move_tool.py:1399, 1409`) only the field marked `_ACTIVE` costs; the
  refresh runs once per drag event (`drag_grab` ends in `_changed()`, `sketch_move_tool.py:927`).
  CAM Simulate: `show_now` sets `self.collisions` style on every 60 ms tick
  (`manufacture_simulate_ui.py:25, 156-162, 217, 232`), but the same tick also rebuilds the
  simulation scene (`manufacture_view.show_simulation`, `:188-192`), so the style sheet is a small part
  of that tick. Behaviour: no Fission code re-sets the same text to force a re-polish (grep
  `setStyleSheet(...styleSheet())`: none); the three places that set a property next to a style sheet
  (`neon_qss_panels.py:510, 522`, `parameters_complete.py:296`) store data, not selector inputs, and
  the property-driven selectors (`sketch_draw.py:524-525`, `neon_qss_panels.py:252-255`) are re-polished
  with `unpolish/polish` (`sketch_draw.py:645-648, 846-849`, `neon_qss_panels.py:619-621`). The hook
  must compare with the translated text (what `styleSheet()` returns), as written. Saving on the
  Quest: modest (a few % of one core during a Move/Copy drag), real.

### E8-05 A click on a browser eye, a rename or an activation re-reads the whole design

- **When**: per event: each eye click, rename, Activate in the browser (desktop, and VR's X panel).
- **How much**: `refresh(force=True)` on the 40-body design: **28-47 ms** (B1, 6 samples), of which the
  Qt rebuild of 98 rows 2.9-8.3 ms and the rest the design read; the change itself touches one row.
  Quest estimate 60-150 ms: a visible hitch after a laser click on an eye.
- **Evidence**: `_set_visible` (`browser_ui.py:1949-1966`) and `_set_visible_rows` (`:1980-1997`),
  `_activate` (`:2138-2142`), `activate_component` (`:2144-2155`), `_renamed` (`:2253-2279`) end in
  `_refresh_soon` (`:2287-2289`) -> `refresh(force=True)` (`:1494-1515`): `self.tree()` reads every
  object, then `_rebuild` (`:1517-1532`) clears and re-adds every row.
- **Fix**: for an eye click, update the row(s) in place: set the node's `visible` from
  `_shows(node)` (`:1967`) for the clicked node and its children, `viewport().update(rect)`, and let the
  next poll's normal (gated) read catch anything else; for a rename, set the item's text. Keep the forced
  refresh for structural changes (move, delete).
- **Risk**: medium: a component's eye hides rows inside it (`_component_eye`); updating only the
  clicked rows must cover them (walk `core.walk(node)` as `_set_visible` already does).
- **Test**: browser GUI scenarios (eye, rename, activate, components) green; a count test: one eye
  click runs 0 `BrowserWidget.tree` calls and repaints only the rows concerned.
- **Verification (2026-12-14): UNCERTAIN: the cost is real, the fix as written does not remove it.**
  The code path is as described (`browser_ui.py:1949-1966` -> `:2287-2289` -> `refresh(force=True)`
  `:1494-1515`, full `tree()` read `:1457-1475`, `_rebuild` `:1517-1532`), and B1 has the cost
  (browser `refresh` 26-53 ms per change, `_rebuild` 2.9-5.7 ms). But an eye click changes the
  object's `Visibility`, which moves `doc_epoch` ("FreeCAD's own Visibility follows the view's, and the
  App watch sees it", `doc_epoch.py:83-85`; B1 `doc hide` rows: `epoch_delta` 1). So with the click
  updating rows in place and "the next poll's normal (gated) read catching anything else", that poll
  (at most 500 ms later, `browser_ui.py:1282-1284`) finds the gate ready, reads the whole design
  anyway, and, because `core.signature` contains each node's `visible` (`browser_core.py:480-493`)
  while `self._sig` is the old one, rebuilds every row too. The work only moves by up to half a
  second; the hitch stays. To save it, the in-place update must also bring `self._tree` / `self._sig`
  up to date and record the new key (`self._gate.done(doc_epoch.key())`), which takes over the
  correctness duty of the read for that change (component eyes, `body_visibility`'s sketch rules,
  origin rows); the 5 s safety read (`doc_epoch.py:23`) would repair any mismatch, visibly, later.
  Saving as written: none; with that harder fix up to the measured 28-47 ms per click. Risk of the
  harder fix: medium-high. Rename / Activate: the same reasoning (a label or the active body moves
  the key too: `doc_epoch.py:10-12`).

### E8-06 On the Quest, window parts that VR never shows still paint into memory

- **When**: per event / per operation on the Quest: every design change, selection, workspace switch.
- **How much**: per design change (B1): 8-16 ribbon button paints, the empty Tasks overlay repainted
  in 7 stacked layers (227,000-240,000 px each, ~1.6 Mpx in all), ViewCube, NavBar, resize grips; per
  workspace switch (A1): 147-308 paints, 14-45 Mpx painted (the 3D view's containers, which Quest mode
  already silences, are about half of it). Cost per widget paint, from the grabs: the ribbon's 72
  paints take 3.3-4.3 ms, ~50-60 us each here, so ~1-2 ms per change and ~5-12 ms per workspace switch
  (estimate). On the Quest that is CPU raster painting into a backing store nothing displays
  (`qt-on-quest.md` 4.3: repaints are allowed off screen; VR then paints the panels it shows a second
  time with `grab()`).
- **Evidence**: paint receivers per action in `out/B1.json` `docchange[*].events.paint_area_by_receiver`
  and `out/A1.json` `workspaces`. VR mirrors only other windows, the X panel and dialogs
  (`vr_windows.py:222`, `:431`). Measured semantics (D1 `menuoff`): a ribbon with updates off still
  lets its 125 drop-down menus (own windows) paint and be grabbed (`updatesEnabled` stays True on
  them; a grab shows 20 distinct colours); a `grab()` of a widget with updates off is **blank** (C1), so
  this is only for parts VR never grabs.
- **Fix** (Quest mode only): `setUpdatesEnabled(False)` on the ribbon bar
  (`QToolBar#Fission180RibbonBar`), the status bar, the NavBar, the ViewCube (or `viewcube_ui.disable()`,
  as sweep-16 proposes) and the title-bar grips, from `quest_mode.at_gui_init` after they exist.
  Not on the browser, timeline or Tasks area (VR grabs those).
- **Risk**: low-medium: anything that reads pixels of these parts (screenshots, tests) gets blank
  pictures on the Quest; VR's menus are separate windows and keep working (measured).
- **Test**: Quest-mode GUI test: after a design change, 0 paint events reach the ribbon, status bar,
  NavBar and ViewCube; a ribbon menu opened from VR still shows (non-blank grab).
- **Verification (2026-12-14): CONFIRMED but smaller than estimated, and it misses the larger
  painters.** Measured in Quest mode (`out/Q1.json`, see E8-03's verification: VR running, X panel
  closed, a Pad length changed + recompute, 3 reps, identical): **23 paint events per change**, 0 in 6
  s idle. Of those, the parts this fix targets: 8 unnamed `QToolButton`s, 1 `Fission180NavBar`, 1
  `Fission180ResizeGrip` (10 paints; no status bar or ViewCube paint seen). The rest: the empty Tasks
  overlay, 9 layers (`OverlayTabWidget#OverlayRight` ... `TaskPanel`), and the 3D view's
  containers, 4 (`QMdiSubWindow`, `Gui::View3DInventor`, `QStackedWidget`,
  `Gui::View3DInventorViewer`). The report's remark that "Quest mode already silences" the view's
  containers is wrong: only the `QOpenGLWidget` is silenced (`quest_mode.py:218-223`); the four
  containers still paint once per change, each about 1.18 Mpx (B1 `paint_area_by_receiver`, `doc
  length`). VR never grabs them (VR draws the scene itself; mouse events still reach a widget with
  updates off), so they belong in this fix (not timed: how much each container paint costs was not
  measured). The Tasks overlay: VR mirrors it only while a dialog is open (`vr_windows.py:298-305, 390-392`;
  `task_region`), so it repaints for nobody between dialogs; switching it off and on around dialogs
  is riskier (left as an idea). VR reads the ribbon only as data (`vr_menus.py:403-415, 1138-1166`:
  entries, tab buttons, doc tabs); the only VR pixel grab is `vr_panels.py:598` (mirrored windows),
  so updates off on the ribbon does not blank anything VR shows. Revised saving: ~10 small paints per
  change (~0.5 ms here at ~50 us each), more with the view containers added; workspace switch in
  Quest mode not measured.

### E8-07 Adding or removing one step repaints every step of the timeline

- **When**: per operation: every new step, delete, undo / redo that changes the step list.
- **How much**: adding one body (2 steps) on the 80-step design: **91 `_ItemButton` paints** (B1 `add`,
  4 of 4 reps), undo: 45; each step button paints in Python (`_ItemButton.paintEvent`,
  `timeline_ui.py:377-415`). From the timeline grab (58 paints in 3.0-3.3 ms) ~55 us a paint: ~5 ms
  here per change; with the X panel open VR then grabs the whole timeline again (3-6 ms).
- **Evidence**: `_rebuild` (`timeline_ui.py:935-945`) -> `_clear(keep_steps=True)` (`:906-925`) takes
  every widget out of the row layout and `_build_row` (`:947-1021`) adds them all back; the buttons are
  reused (`_item_button`, `:1065-1099`) but every one is re-laid out and repainted.
- **Fix**: when the reused buttons keep their order (the common case: steps added or removed at the
  end or at the marker), insert / remove only the changed widgets with `insertWidget` /
  `removeWidget` and leave the others in place.
- **Risk**: medium: group headers, the marker and the hidden-steps note must end up where
  `_build_row` puts them; compare the resulting widget order with a full rebuild in a test.
- **Test**: timeline GUI scenarios green; a test that the row's widget order after an incremental
  update equals a full rebuild's, and that adding a step at the end paints fewer than 10 step buttons.
- **Verification (2026-12-14): UNCERTAIN: the saving holds only when every step fits in the panel.**
  Code as described (`timeline_ui.py:906-925, 935-945, 947-1021, 1065-1099`). Tested what the fix
  changes on its own (`E8-qt-ui-verify/micro/timeline_relayout.py`, plain PySide6 6.8.3: a
  `QScrollArea` holding a row of 80 fixed-size step buttons + stretch, like the timeline; counts of
  step-button paints): with the whole row visible (panel 2,400 px), adding 2 steps at the end
  repainted **82** buttons with the take-all-and-re-add rebuild and **2** with `insertWidget`; with a
  row longer than the panel (1,200 px, the case where many steps make it matter) both ways repainted
  **55** (every visible button: the row's inner widget grows, and Qt repaints it whole), and removing
  2 steps also 55 / 55. `WA_StaticContents` on the row's inner widget made removal 0 / 0 but adding
  still 55 / 53. In Fission, `_marker_into_view` then scrolls to the marker after a new step
  (`timeline_ui.py:1012-1021`), which repaints the visible buttons again. The 80-step B1 design is at
  the boundary (80 steps in an 1,800 px timeline: 91 paints for an add, 45 for an undo). So: ~4-5 ms
  saved per add only for short designs whose steps all fit; little or nothing for long ones, where the
  cost is paid. Wave 2 should measure on a long timeline before taking this; the incremental-order
  test the report asks for stays needed.

### E8-08 A blinking text cursor in a dialog shown in VR re-copies the whole dialog twice a second

- **When**: idle, while a text or number field of a dialog mirrored in VR has the focus.
- **How much**: Qt blinks the cursor every `cursorFlashTime / 2` = 500 ms (measured flash time 1,000
  ms): 2 paints a second of the field; each paint marks the mirrored panel dirty (`vr_panels.py:394-412`)
  and VR grabs the whole dialog (Box dialog 2.2-2.9 ms here per grab, B1) plus a hash and maybe an
  upload: ~5 ms/s here, more on the Quest. Small on its own.
- **Evidence**: `focusidle` phase (D1): focus in `Gui::QuantitySpinBox`'s line edit, 34 line-edit paints
  in 6 s (with other repaints of the panel in the same window); `vr_panels.MirrorPanel.wants_grab` /
  `refresh` (`:579-623`).
- **Fix**: E3-04's "grab only the dirty rectangle" (`vr-frame.md`) makes this a 2 x 20-pixel copy;
  nothing else needed. (A steady cursor in VR, `QApplication.setCursorFlashTime(0)` while VR runs,
  would also remove it, but that changes what the person sees: only with Luca's OK.)
- **Risk / Test**: as E3-04.
- **Verification (2026-12-14): REFUTED for the Quest (true on a PC running VR).** On the Quest no
  window is ever active (all are `WA_DontShowOnScreen`, `quest_mode.py:198-215`), and Qt gives a
  widget the real keyboard focus, which starts the caret blinking, only in the active window: the
  widget becomes the window's focus child and nothing more. Measured twice: plain PySide6 6.8.3
  under xvfb (`micro/caret_offscreen.py`): a normal dialog's line edit with focus painted **7 times
  in 4 s**, the same dialog with `WA_DontShowOnScreen` was not active, its edit had no focus and
  painted **0 times**; and in Quest mode (`out/Q1.json caret`): a dialog given the focus the way VR
  gives it (`vr_panels.give_focus` + `activateWindow`): off screen, `isActiveWindow` False,
  `QApplication.focusWidget()` not the edit, `hasFocus` False, the window's focus widget the edit,
  **0 paints of the edit in 4 s** (cursorFlashTime 1,000). So no caret blinks and nothing is
  re-copied on the headset. (Side note for the VR-only work, not efficiency: it also means no text
  caret is drawn at all in a Quest dialog field.) On a PC with a headset the cost stands as
  described (D1: 34 paints in 6 s), small; E3-04 covers it.

## Checked, nothing worth changing (or already reported elsewhere)

- **QGraphicsEffect (software shadows, blur, glow)**: Fission sets none (`grep setGraphicsEffect`: 0 in
  `fission180/`). FreeCAD's overlay panels attach two `OverlayGraphicsEffect` each (tab bar, splitter:
  `src/Gui/OverlayWidgets.cpp:374-379`), but its blur runs only when `enableEffect` is set
  (`OverlayWidgets.h:81, 440`, `.cpp:1570`): measured False on all four overlays (C1 `overlay`). Its
  `draw()` then just draws the source (`.cpp:2803-2806`). Nothing to do unless a theme turns it on.
- **Animations**: the only `QVariantAnimation`s are Neon's pop-ups (`neon_popups.py:172, 389`); no
  `QPropertyAnimation` anywhere. Neon's animated Home is E2-03.
- **Fonts**: only Neon registers fonts (`neon_style.py:49`, 5 files, once, cached in `_state`); 6
  families seen here. Android's font database at start: `qt-on-quest.md` 4.4.
- **Pictures scaled in paint events**: none. Every Python `paintEvent` / `paint` (34) was scanned for
  `scaled`, `QPixmap(`, `QImage(`, `load(`: the Home and Data Panel thumbnails are scaled once when
  loaded and cached (`home_ui.py:205-232`, `data_panel_ui.py:1505-1530`). The ViewCube makes a 140 x
  140 image per paint (`viewcube_ui.py:360-382`): small, and it should be off on the Quest anyway
  (sweep-16).
- **The app-wide style sheet**: 80 rules, set once. Grabs with it switched off (B1, experiment): browser
  3.5-4.8 ms (on: 2.8-3.2), timeline 4.1-5.0 (on: 3.0-6.2), ribbon 3.2-3.5 (on: 3.3-4.3), Box dialog
  1.9-2.6 (on: 2.2-2.9). At most ~0.7 ms per dialog picture: not worth a rewrite that risks the look.
  Switching it (a look change) re-styles every widget: 571-814 ms, 3,262 `StyleChange` events; rare.
- **`theme.OwnBackground` per paint** (sketch palette and other panels): its regex 2.9 us and the
  overlay walk 4.7 us per paint against a 0.98 ms repaint (C1): negligible (sweep-15 noted it too).
- **Widget counts**: 60 % of all widgets are the ribbon's (751 of 1,252), mostly hidden menus: E1-04 /
  S11-07 (build the ribbon's tabs and menus on demand) cover it. Workspace switches and ribbon tab
  switches create no widgets (A1); first entry into ANIMATION makes 27.
- **Repaint storms on a document change**: none in the widgets themselves; a change repaints the
  changed rows, the timeline (E8-07) and the 3D view's stack (the Quest silences the latter). Browser
  hover repaints only the hovered row (12,800 px, D1); ribbon hover the button and the transparent
  layers under it (2,200-232,000 px).
- **Python app-wide event filters**: each costs +2.7-3.0 us per event here (C1). E2-08 covers
  `sketch_area_pick` and `preview.KeyFilter`; `quest_mode`'s `WindowHook` (`quest_mode.py:159-182`) is
  one more on the Quest. Same frozenset type test as E2-08 recommends.
- **Preview filters left installed** (robustness, not a user path today): when a preview dialog is
  closed by `Gui.Control.closeDialog()` instead of its own OK / Cancel, `preview.UndoCancels.remove()`
  never runs and its app-wide filter stays: in B1 6-8 of them were stacked (33,256 Python filter calls
  while my counter saw 5,545 events). Fission's own close paths call the panels' cleanup first
  (`taskui.py:2098`, `browser_ui.py:3005`), and with Cancel nothing stays (H1: idle main-thread CPU
  250 ms per 6 s before 20 dialogs, 334 after, the difference being one more safety read in the window,
  no left-over filter). Wave 2 could tie `remove()` to the dialog's `destroyed` signal as a guard.
- **Dialog construction time**: Box 96-140 ms, Fillet 290-424, Extrude 467-654 ms (call, profiled rep
  in B1; later reps inflated by the stacked filters above). Mostly Fission's own logic (picker,
  timeline read, first preview: `extrude_ui._start` 125 ms, `_recompute` 101 ms), not Qt; the sweeps
  cover those paths.

## Measurement files

- Scripts: `.fission180-cache/quest-native/E8-qt-ui/run_probe.sh`, `qt_probe.py`, `probe_mod/`,
  `micro/class_per_call.py`, `micro/filter_keepalive.py`, `README.txt`.
- Raw data: `.fission180-cache/quest-native/E8-qt-ui/out/{t1,t2,A1,B1,C1,D1,E1,F1,G2,H1}.json` and
  `.log`.

## Verification (2026-12-14)

Adversarial check of every finding above (verdicts also under each finding). Sandbox: 4 shared
x86_64 cores (load 3-5 from other agents' builds), Mesa llvmpipe, real FreeCAD 1.1.4 AppImage
(PySide6 6.8.3, Python 3.11) with Fission from this checkout under xvfb (`gui_env.sh`), and plain
PySide6 for the small tests. No source file changed; everything is in
`.fission180-cache/quest-native/E8-qt-ui-verify/` (`README.txt` lists the runs).

### In plain words (for Luca)

- The biggest one holds: command dialogs stay in memory after they close (E8-01). I re-measured it
  (about 0.55 MB per Extrude, 0.65 MB per Fillet) and tried the proposed fix in the running program:
  it frees about three quarters of it. A smaller part (0.13-0.19 MB per dialog) still stays and needs
  its own hunt in wave 2. The report's explanation of the cause was slightly off (it is any "loop" of
  references through a class made inside a function, not the event filter as such); that widens
  the rule wave 2 must follow, not the fix.
- The FreeCAD menu leak on every sketch (E8-02) holds as written.
- Stopping the browser and timeline while the X panel is closed (E8-03) would save what the report
  says, but done as written it would also switch off two things that change your designs (the
  clean-up after every rebuild, and Fusion's rebuild after Undo) and the dimming of other components.
  I wrote down a safe way to do it.
- The style-sheet check (E8-04) holds and is safe.
- Three smaller ones are weaker than claimed: the browser-eye fix (E8-05) as written would only move
  the work half a second later; the timeline fix (E8-07) helps only when all steps fit on screen; the
  blinking cursor (E8-08) does not happen on the Quest at all (no window there is ever "active", so
  no cursor blinks).
- New: every right-click menu (timeline, browser, application menu, workspace menu and 14 more) is
  kept in memory after it closes: about 66-244 KB each, for the whole session.

### Verdicts

| Finding | Verdict | Fix keeps behaviour? | Saving after verification |
|-|-|-|-|
| E8-01 dialogs never freed | confirmed (mechanism and sites corrected) | yes | ~0.40 MB per Extrude, ~0.47 MB per Fillet (measured: 0.54 -> 0.14, 0.66 -> 0.19); 0.13-0.19 MB per dialog still kept |
| E8-02 FreeCAD menus per sketch | confirmed | yes (fix a) | 1.2-1.6 MB, 58 widgets per sketch edit (data re-read) |
| E8-03 browser/timeline unseen on the Quest | confirmed (measured in Quest mode) | **no, as written**: safe variant given | 1 browser + 1 timeline read per change (~40-50 ms here) and the idle safety reads |
| E8-04 same style sheet re-set | confirmed | yes | ~0.3-0.4 ms per Move/Copy drag event; 61-102 us (bare) / 230-331 us (window) per call vs 0.4 us |
| E8-05 browser eye re-reads | uncertain | as written yes, but it saves nothing | ~0 as written; up to 28-47 ms per click only with the gate / signature kept in step |
| E8-06 hidden parts paint on the Quest | confirmed, smaller | yes | ~10 small paints per change in Quest mode (~0.5 ms here); add the 3D view's 4 containers |
| E8-07 timeline step repaint | uncertain | not checked (ordering) | ~4-5 ms per add only when every step fits; ~0 on long timelines |
| E8-08 caret blink in VR | refuted for the Quest | n/a | 0 on the Quest (0 caret paints measured); stands on a PC with a headset |

### Missed in this area

- **Right-click and drop-down menus are never deleted** (per event: each time one opens; RAM for the
  session). 18 places make `QtWidgets.QMenu(<long-lived widget>)`, `exec_()` it and never
  `deleteLater()` it (AST scan for a parented `QMenu` and `exec_` without `deleteLater` in one
  function, plus the browser's, built in one method and shown in another; lines are the `QMenu(`
  calls): `timeline_ui.py:1726` (step menu) and `:1609` (group menu), `browser_ui.py:2466` (row
  menu, shown at `:2453`), `ribbon_ui.py:921` (the application menu, which also makes a copy of
  each FreeCAD menu that has Preferences in it, `:952`), `:849` (workspace menu), `:791`, `:823`,
  `:1028`, `:1317`, `animation_timeline_ui.py:545, 809`, `appearance_ui.py:826, 843`,
  `material_ui.py:299`, `data_panel_ui.py:964, 1909`, `drawing_sheets_ui.py:149`,
  `scripts_ui.py:574`. (The timeline's settings menu, `:1663`, already deletes itself.) Measured
  (`micro/menu_leak.py`, a 24-entry menu with a submenu, 200 opens): **+2 widgets and +66 KB per
  menu** under xcb (the same with `WA_DontShowOnScreen`, as on the Quest), **+244 KB** with Qt's
  offscreen raster platform (backing store kept in the process, as on Android); with `deleteLater()`
  after it closes: +1.4-1.5 KB. Fix: `menu.deleteLater()` after `exec_()` returns (or
  `WA_DeleteOnClose`); behaviour identical. Test: open/close each menu 20 times, widget count flat.
- **Signal connections to a lambda / `functools.partial` that closes over the owner of a
  Python-owned QObject are never freed** (same root as E8-01: the connection is held where Python's
  collector cannot see it; `micro/signal_cycle.py`: QTimer held by its owner, `timeout` connected to
  `lambda: self.tick()`: 50/50 owners kept; a bound method `self.tick`: 0/50). A scan of
  `self.X = QtCore.QTimer()` / `QObject()` without parent followed by such a connection found none;
  widgets deleted by Qt release their connections. Wave 2: add both patterns to one leak check.
- **Sketch edit keeps ~0.4 MB and ~660 Python objects per enter/leave beyond the menus** (D1
  `sketchcycle`: +678 objects and +1.58 MB per cycle; E1 `workbench` round trip without a sketch: +20
  objects and +1.18 MB). Not traced; likely the same class of reference loop in the sketch tools.
- **On the Quest the 3D view's containers still paint on every change** (Q1: `QMdiSubWindow`,
  `View3DInventor`, `QStackedWidget`, `View3DInventorViewer`, 1 paint each per change, ~1.18 Mpx each
  in B1): see E8-06's verification.
- Not efficiency, for the VR-only work: on the Quest no dialog field ever has the real keyboard focus,
  so no text caret is drawn (E8-08's verification).

### How it was checked

- E8-01: `micro/pin_mechanism*.py`, `typeref.py`, `traverse.py`, `attr_error.py` (plain PySide6);
  `leakfix_probe.py` in real FreeCAD: `out/V0.json` (as-is), `V1.json` (report's fix applied at run
  time), `V2.json` (fix + grown types), `V3.json` (referrer chains); AST scan
  `scan_nested_qt_classes.py` -> `scan_nested_qt_classes.txt`.
- E8-02: code and the report's raw `E1.json` / `D1.json` (not re-run).
- E8-03 / E8-06 / E8-08: `quest_probe.py` in Quest mode (`FISSION180_TEST_QUEST_MODE=fake`):
  `out/Q1.json`; `micro/caret_offscreen.py` (xcb).
- E8-04: `micro/same_qss.py` with Fission's own app style sheet text.
- E8-05: code reading and B1's `epoch_delta` / method times.
- E8-07: `micro/timeline_relayout.py`.
- Missed menus: `micro/menu_leak.py`, `menu_leak_dontshow.py`; signal loops: `micro/signal_cycle.py`.
