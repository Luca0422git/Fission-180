# VR-only Fission: everything that still needs the desktop (W5 audit, wave 1)

Branch `experimental-vr`, 2026-12-14. Brief key `vr-only-gaps`. Nothing in Fission or FreeCAD was
changed; scratch files are in `.fission180-cache/quest-native/vr-only-gaps/` (`scan.py`,
`scan.json`, `probe.py`, `probe_output.txt`, two Qt 6.8.3 source files).

> Verifier's note (2026-12-14): "today" below means the VR of the PC before wave 2. Since this
> audit was written, wave 2 has started on gaps 1, 6 and 9: `fission180/quest_mode.py` (VR starts
> by itself on the Quest, with no design too, and cannot be closed) and `fission180/vr_keyboard.py`
> (a text keyboard on the left controller). This verification did not check them. Line numbers
> in `vr_windows.py` and `vr_view.py` are updated to those files as they are now (quest hooks
> moved them by 3-4 lines).

## In plain words (for Luca)

On the PC, anything VR does not show is still on the monitor, and the keyboard is under your
hands. On the Quest there is no monitor and no keyboard. Here is what that means for today's VR:

- **Today's VR already does a lot of the work.** Every separate Fission window (a question such
  as "Save changes?", a file dialog, a right-click menu, a drop-down list, the Preferences, a
  tool's dialog) already shows up on your left controller and can be clicked with the laser. Those
  are fine on the Quest too.
- **What is missing, most common first:**
  1. **VR is something you switch on from the desktop.** It refuses to start without a design
     open, and Close VR, Esc or taking the headset off end it. On the Quest, VR has to *be* the
     app: it starts with the app, also on Home, and never "closes" into a world with nothing in it.
  2. **Short messages are invisible.** When a tool cannot start ("Select a face first"),
     Fission shows a small tooltip by the mouse. VR leaves out every tooltip, so in the headset
     the click looks like it did nothing. There are 527 places in Fission that do this.
  3. **The hints beside the pointer, and other things drawn over the 3D view, are invisible.**
     Examples: a sketch tool's "pick the start point", the selection box, the simulation colour
     legend. VR draws only the 3D design, not the small Qt boxes on top of it.
  4. **You cannot type a sketch dimension's value.** After you place a dimension, Fission opens a
     small box to type the value in. VR does not draw that box, and the number pad does not
     recognise it. This comes from reading the code; it has not been tried in the headset.
  5. **The Home page is not shown.** That is your recent designs, New, Open, and the "Recover
     unsaved work" and update lines. It is part of the main window, and VR shows only separate
     windows. The same goes for the Drawing workspace's sheet.
  6. **There is no keyboard in VR.** Only numbers can be entered. So you cannot type names,
     searches, a sketch Text, parameters, AI keys, the AI chat or notes. Today VR shows "Type the
     name on the keyboard".
  7. **Side panels of the main window are not shown:** the Data Panel, the AI panel, the
     Animation timeline and FreeCAD's report view.
  8. **Keys with no controller button:** Shift / Ctrl to add to a selection, and a few others.
     The right controller's B button and right stick click are free for these.
  9. Smaller ones: the file dialog on Android, links that open a browser or a folder, drag and
     drop, and the windows that appear at start-up or after a crash.
- **One fix per kind, not one per window.** Six general fixes cover all of the above (section 4):
  VR as the app's shell; "show everything Qt shows" (dock panels, the Home and Drawing tabs, the
  boxes over the 3D view, tooltips shown read-only); one VR keyboard for every text field; a
  modifier button; a message line; and replacements for the links to outside programs.

## 1. What VR covers today (the generic mechanisms that work)

| What | How VR shows it today | Evidence |
|-|-|-|
| Every visible top-level window except the main window, tooltips and splash screens: `QDialog` (47 `class ...(QtWidgets.QDialog)` in Fission), `QMessageBox` (52 lines / 14 files), `QInputDialog`, `QColorDialog`, `QProgressDialog`, `Qt.Tool` windows (Properties, Edit Appearance, CAM Simulate), `Qt.Popup` widgets (marking menus, Command Search, Ground Offset), `QMenu` (60 lines / 25 files), combo drop-downs, FreeCAD's own dialogs | A `MirrorPanel` on the left side of the left controller (a pop-up that opened over another panel stays on it); the laser's moves, clicks, double-clicks, right-clicks (A), wheel (right stick) and hover (Enter / Leave / HoverMove) go to the widget under the spot | `vr_windows.py:276-294` (`shown_windows`, skip list at :280), `:365-454`; `vr_panels.py:459-910` (MirrorPanel), hover `:740-796`; probe: QMessageBox listed by `shown_windows()` |
| The open command's task panel (FreeCAD's `Gui::TaskView::TaskView`, where Fission's 99 `showDialog` call sites in 50 files put their dialogs) | Mirrored, cut to its content | `vr_windows.py:300-343` |
| Modal loops (`exec()`: 30 lines / 16 files) | VR keeps drawing inside them (frames nest) | `vr_view.py:541-560`; test check "N frames run inside a frame" `Fission180Tests/gui/vr_app_steps.py:1558` |
| Browser and timeline | X panel | `vr_windows.py:160-229` |
| Ribbon (the active tab's tools and groups) | Y palette, with tool names as captions | `vr_menus.py:13-33`, caption `:868` |
| Documents, Home / File / New / Open / Save / Undo / Redo, workspaces, toolbar tabs | ≡ menu | `vr_menus.py:34-46`, `vr_menus_core.py:112` |
| Numbers in value fields (`QAbstractSpinBox`, Fission's arrow / sketch value boxes, line edits with an int / double validator) | Number pad on the left controller | `vr_keypad.py:77-105`; probe: spin box and validated line edit `True` |
| Right-click; OK / Cancel / Delete / Undo / Redo without keys | A opens the right-click menus; the marking menus offer OK (3 o'clock), Cancel (9 o'clock, "Cancel is Esc"), Delete, Undo, Redo | `vr_panels.py:840-856`; `marking_menu.py:8-11`; `sketch_marking.py:8-12`; `ribbon_config.py:2570-2593` |
| File dialogs | Qt's own (widget) dialog while VR runs, so it can be mirrored | `vr_panels.py:925-950` |
| Keyboard shortcuts | 28 of the 33 entries in `config.SHORTCUTS` (`config.py:146-182`) have their command in the ribbon or the marking menus: 25 by the same command name, and L, O, P (`Sketcher_CreateLine`, `Sketcher_Offset`, `Sketcher_Projection`) through Fission's own versions (`Fission180_SketchLine` / `_SketchOffset` / `_SketchProject`, `ribbon_config.py:1069`, `:1176`, `:1148`). The 5 that are not: Toggle ViewCube, Viewports Toggle (both mean nothing in VR), Copy / Paste (the browser's right-click menu has them, `browser_ui.py:2546-2547`), Recovery Save Now (Ctrl+Shift+S: keyboard only) | Verifier: an exact-name search of each key's command in `ribbon_config.py` + `sketch_marking.py` printed 8 with 0 hits: those 5 and the 3 sketch commands above (corrected: the report first said only 5 had 0 hits) |

Hover-only UI is covered on mirrored panels (the hover looks, the timeline's hover highlight, the
Home tiles' "..." button) because MirrorPanel sends Enter / Leave / HoverMove
(`vr_panels.py:740-765`). The exception is tooltips (gap 2).

## 2. Ranked gaps (most common first)

"How often" is judged from where the code runs (every session, every sketch tool...), not from
usage data, which does not exist. "Size" is a guess.

| # | Gap | How often a user meets it | What VR shows today | What a VR-only Fission needs (generic first) | Size (guess) |
|-|-|-|-|-|-|
| 1 | **VR is a mode, not the app**: started from the desktop, refused with no design, ended by Close VR / Esc / headset leaving; start errors go to a desktop message box | Every session | Nothing until started; after it ends, nothing | M1: VR is the app's shell (starts with the app, before any window can ask; runs with no design; Close VR becomes Quit; headset off pauses) | M |
| 2 | **Tooltip-type messages**: `commands.tell` (527 calls, 123 files, plus 4 inside `commands.py`), 6 other `QToolTip.showText` sites, Qt tooltips (410 lines matching `setToolTip` / `QToolTip` / `toolTip(`, 116 files), Fission's tip cards, the parameter-name list | Many times a session (every refused command) | Nothing: tooltip windows are skipped, and laser hover never makes Qt start a tooltip | M2b: tooltip-type windows shown as read-only panels at the laser spot; M5: a message line for `tell` | S |
| 3 | **Things drawn over the 3D view as Qt widgets**: sketch tool prompts, the selection box, simulation legend / tags / animation bar / note, ViewCube, navigation bar | Every sketch tool; every box selection; every simulation result | Nothing | M2c: every visible child widget of a 3D view's widget (other than its GL surface) as a panel; the selection box drawn in the VR room | M |
| 4 | **Sketch dimension value box** (`DimensionEditor`) | Every dimension placed with Sketch Dimension; every double-click on a dimension | Not drawn; the number pad does not take it (probe) | Add it to the pad's value boxes now; in general M2c + M3 | S |
| 5 | **Home tab and other non-3D tabs** (Home, the Drawing workspace's sheets, FreeCAD's other tab views) | Every session (Home is the start screen); every drawing | Empty world | M2d: the active tab, when it is not a 3D view, as a large panel in front | M |
| 6 | **Text fields**: 101 creation lines (names, searches, notes, sketch Text, parameters, expressions with names, AI keys and chat, NAS folder, Report a Problem) | Often (any naming or search); blocking where there is no default | A "Type the name on the keyboard" note on save file dialogs and text questions only; nothing on Fission's own dialogs | M3: one VR keyboard for every text field (the number pad becomes its numeric layout) | M-L |
| 7 | **Dock panels of the main window**: Data Panel, AI panel, Animation timeline, FreeCAD's Report view and Python console | Sometimes (Data Panel, AI); every Animation session; Report view when something fails | Nothing while docked (only the browser and the timeline are mirrored; a dock dragged out to float is a top-level window and is mirrored, verifier's probe) | M2a: every visible dock widget as a panel, listed in the ≡ menu | S-M |
| 8 | **Keyboard-only input**: Shift / Ctrl clicks (53 lines, 26 files), Esc / Del / F2 / Space / arrows in tool code, Recovery Save Now | Shift-click every time you build a multi-selection outside a command | Real keyboard's modifiers, or none | M4: a held controller button as Shift (right B is unused), the VR keyboard's keys | S |
| 9 | **File dialogs on Android** | Open: every session until Home is shown; Export / Insert: sometimes | Qt's own dialog, only while VR runs | Qt's own dialog always on Android (the native one is a separate Android activity); typing names (M3); places (W6) | S |
| 10 | **Hand-offs to other programs**: 12 open-URL / open-folder sites | Sometimes (Show in Folder, What's new, Report a Problem) | Opens on the PC's desktop | M6: hide or replace each in VR | S |
| 11 | **Start-up, recovery, crash and quit windows** | After a crash; at every quit with unsaved work | Mirrored only if VR already runs | Covered by M1 (VR up before FreeCAD's delayed start-up) | S |
| 12 | **Drag and drop** between panels and the 3D view (Data Panel, Appearance, Material, browser) | Rare in VR (every drag has a click way) | QDrag's loop follows the real mouse | Never start a QDrag from a laser press; keep the click ways | S |

## 3. Each gap in detail

### Gap 1: VR is a mode you switch on, not the app

- VR starts only from the VR command or View's VR button (`vr_view.py:11-16`; `vr-view.md`, "Trying
  it", step 5).
- `start()` refuses with no design in front: `_tell("Open a design first: VR shows the design in
  front.")` (`vr_view.py:710-714`). Fission opens on Home, where there is no design
  (`shell.py:176-178`; `home_ui.py:22-24`, "Show Home at start", on by default).
- It ends with ≡ > Close VR (`vr_menus_core.py:686`, `vr_menus.py:1505-1506`), Esc in View
  (`view_ui.py:915-919`), the VR command again, or the headset leaving the app
  (`vr_view.py:586-589`: `if not alive or ctx.closing: stop()`). On the Quest, any of these leaves
  the user with nothing to see and no way back.
- Start errors are a desktop `QMessageBox` opened before VR runs (`vr_view.py:612-623`, called at
  `:708`, `:713`, `:718`, `:734`).
- FreeCAD asks some questions before Fission could start VR: the safe-mode box is a blocking
  `exec()` (`src/Gui/MainWindow.cpp:1752-1763`), and FreeCAD's own Document Recovery dialog is a
  blocking `exec()` (`src/Gui/DocumentRecovery.cpp:780-790`, called from
  `MainWindow::delayedStartup`, `MainWindow.cpp:1748-1750`). Fission switches FreeCAD's recovery
  off while Fission is on (`versions_ui.py:48-56`), so in practice only the safe-mode box
  remains. A blocking window opened before VR runs could never be clicked on the Quest.

**Needs (M1):** on the Quest, VR starts with the app before `MainWindow::delayedStartup` (which
runs from a 0 ms timer queued just before the event loop starts, `src/Gui/Application.cpp:2597`;
corrected by the verifier: the report said a 1-second timer, but the 1-second timer at
`MainWindow.cpp:1690` only runs FreeCAD's internal unit tests. So "before delayedStartup" means
before or at the first turn of the event loop; Fission's InitGui.py runs earlier, inside
`StartupPostProcess::showMainWindow`, `src/Gui/StartupProcess.cpp:466`) and runs with no design (an empty world
plus the Home panel, gap 5). Close VR becomes Quit, with FreeCAD's "Save changes?" questions
mirrored as they are today. When the headset is taken off or the Meta menu opens, the session
pauses instead of `stop()`. If VR cannot start, the app needs a fallback outside OpenXR (an
Android message; W4 decides how). If the APK is a Horizon OS "hybrid" app, it could also keep a
2D panel of the main window as a last-resort desktop. That is a **guess**: it comes from search
results only, because developers.meta.com cannot be reached from this session (see the open
questions).

### Gap 2: tooltip-type messages are never seen

- `commands.tell(msg)` is Fission's "why this did nothing" message: it calls
  `QToolTip.showText(pointer.global_pos(), msg, ...)` (`commands.py:125-149`). `grep -rn
  "commands\.tell(" | wc -l` printed **527** call sites in **123** files (plus 4 `tell(` calls
  inside `commands.py` itself, for example `:212` "Finish the open command first"), for example
  `animation_ui.py:581` "Open a design first...", `simulation_solve_dialog.py:998` "No mesh yet...".
  Other direct `QToolTip.showText` sites: `grid_ui.py:549`, `:602`; `timeline_ui.py:1310`, `:1375`
  (why a timeline move is refused); `browser_ui.py:1037`; `data_panel_ui.py:1822`.
- VR leaves out every `Qt.ToolTip` window: `skip_types = (QtCore.Qt.ToolTip, ...)`
  (`vr_windows.py:280`). Probe (real PySide6 6.8.3 from the FreeCAD 1.1.4 AppImage, offscreen):
  "visible tooltip-type windows: 1, of which VR shows: 0". (Verifier's rerun with the tooltip shown
  first: both windows visible, Qt's `QTipLabel` and the card; VR shows 0 of 2.)
- Qt itself never starts a tooltip from the laser. Qt starts its tooltip timer only for
  *spontaneous* mouse moves (`qapplication.cpp` v6.8.3, lines 2734-2752: `if (e->spontaneous())
  { ... toolTipWakeUp.start(...) }`; file in scratch, sha256 `d9bab192...05c74e01`). VR sends its
  events with `QApplication.sendEvent` (`vr_panels.py:373`), so they are not spontaneous
  (verifier's probe: a MouseMove sent this way reports `spontaneous()` False). So the
  widget tooltips set with `setToolTip` (within the 410 tooltip lines, 116 files) never show from
  the laser, even on mirrored panels.
- Other tooltip-type windows: Fission's tip cards (`tips_ui.py:65-78`, desktop ribbon only, so
  less important in VR) and the parameter-name completion list, which shows while you type an
  expression (`parameters_complete.py:312`).

**Needs:** (M2b) tooltip-type windows are shown in VR as read-only panels (never take the
laser) at the last laser spot or press point (`vr_panels.STATE["last_press"]` exists for this,
`vr_panels.py:1122-1127`). MirrorPanel sends a `QHelpEvent(QEvent.ToolTip)` after the laser rests
on a widget for Qt's wake-up delay, because Qt will not. (M5) `commands.tell` also writes to
a VR message line (for example under the scale display on the right controller), so the reason
stays readable after the tooltip fades.

**Status (finish round, 2026-12-14):** M5 is done: VR's message line under the scale label on the
right controller (`vr_messages.py`, `vr_messages_core.py`; `quest-mode.md` section 17) shows
`commands.tell` (wrapped while VR runs), the text of Qt's tooltip on the Quest (the timeline's
refusals, the grid and data-panel checks), the sketch tool's prompt and refusals (gap 3's Hint),
the selection read-out, failed steps and Fission's warnings; the ≡ menu's Messages page lists them.
Still open: hover tooltips on panels (the `QHelpEvent` after the laser rests) and the parameter-name
list.

### Gap 3: Qt widgets drawn over the 3D view

VR draws the Coin scene graph only (`vr-view.md`, "How it is built": `vr_room.py` holds "the
world with the 3D view's own scene graph"). Widgets that are children of the 3D view are not in
it. Probe: a label on a main window "is a separate top-level window: False", so
`shown_windows()` never sees one.

| Overlay | Where | Seen when |
|-|-|-|
| Sketch tool prompt / refusal (`Hint`, a `QLabel` child of the GL widget) | `sketch_draw.py:893-930`; set at `sketch_draw.py:1206`, `:1216`, `sketch_constrain_tools.py:637` from each sketch tool's `prompt()` (`grep "\.prompt(\|\.refuse("`: 53 lines in 13 files, 8 of them `sketch_*` files (corrected from 9); not every hit feeds the hint) | Every sketch drawing / constraint tool |
| Selection box (`RubberBand`, child of the GL widget) | `selection_ui.py:809-818` | Every box / lasso selection (VR has the gesture: `vr-view.md`, "hold it on empty space and sweep") |
| Simulation legend, result tags, animation bar, pane note | `simulation_results_view.py:686-700`, `:1025-1040`, `:1289-1292`, `:1338-1350` (parent `overlay_parent(gl)`, `:584-591`) | Every simulation result |
| ViewCube widget, navigation bar | `viewcube_ui.py:255-259` (child of the OpenGL widget); `navbar_ui.py:16-19`, a child of the main window's MDI area, not of a 3D view (`navbar_ui.py:191-195`), so M2c as worded would not catch it | Always (they mean little in VR) |
| Sketch dimension value box | gap 4 | Every dimension |
| Extrude's / sketch tools' value boxes | `taskui` ArrowValueBox, `sketch_draw.Boxes` | Covered: the number pad's top line shows their value (`vr-view.md`, "Dialogs and numbers") |

**Needs (M2c):** every visible child widget of a 3D view's widget (other than the GL surface)
becomes a panel. It is placed where the laser meets the design (prompts, boxes) or lies flat on
the left controller (legend, animation bar), and it is clickable when it takes the mouse (legend,
animation bar). The selection box is better drawn as a Coin rectangle in the room. The VR pointer
already knows both corners in the pointer camera (`pointer.py`), so this is a guess at the
easiest way.

### Gap 4: typing a sketch dimension's value

- Sketch Dimension opens `DimensionEditor` after each placed dimension
  (`sketch_dimension_tool.py:677`, `session.edit_dimension(index)`); a double-click on a dimension
  opens it too (`sketch_mode.py:1439`, `:2289`, `:2298`).
- `DimensionEditor` is a `QFrame` child of the 3D view (`sketch_mode.py:2876-2888`:
  `super().__init__(session.gl)`), holding a plain `QLineEdit` named `Fission180DimensionValue`
  with no validator (`sketch_mode.py:2902-2921`: it takes `Width = 12` and expressions).
- The number pad only takes spin boxes, the two names in `VIEW_BOX_NAMES`
  (`"Fission180ArrowValue", "Fission180SketchValue"`, `vr_keypad.py:77`) and line edits with an
  int / double validator (`vr_keypad.py:80-105`). Probe: `value_field(<the dimension QLineEdit>)`
  is **False**.
- No VR test opens it (`grep -rln "DimensionValue\|DimensionEditor" Fission180Tests` finds only
  the desktop scenario `sketch_dim_box_closes.py`).
- **Not tried in the headset.** On the PC the real keyboard hides the problem.

**Needs:** a small wave-2 fix: the pad takes `Fission180DimensionValue` (its top line shows the
value, as for the other boxes over the 3D view), with a GUI step in `vr_app_steps.py`. Named
dimensions (`Width = 12`) need letters (gap 6).

### Gap 5: Home and the other non-3D tabs

- Home is "a window of FreeCAD's MDI area, as FreeCAD's Start page is" (`home_ui.py:5-6`, added
  at `home_ui.py:1557`, `area.addSubWindow(page)`). VR shows nothing on Home ("on Home it shows no
  design until you open one", `vr-view.md`). ≡ > Home switches to it, but only the desktop shows
  it.
- On Home are: recent designs, New, Open, search (`home_ui.py:702`), the "Recover unsaved work"
  banner (`home_ui.py:713`) and the crash notice (`home_notices_ui.py:154`, `:182`), and the
  update line ("Update now / Later", `home_update_ui.py:1-7`).
- The Drawing workspace's sheet is TechDraw's page view (`drawing_ui.py:4`, `:23`,
  `PAGE_VIEW = "TechDrawGui::MDIViewPage"`). VR's `active_view()` takes only views with a scene
  graph (`vr_view.py:626-640`), so a drawing tab shows the design's 3D view, or nothing.

**Needs (M2d):** when the tab in front is not a 3D view, a large MirrorPanel of it floats in
front of you (Home's tiles, a drawing sheet: clicked and scrolled with the laser, zoomed with the
grips like the world). The same rule covers FreeCAD's other tab views.

### Gap 6: text fields

- The number pad's keys are digits, `. ( ) + − × ÷`, unit, Next, Enter and backspace
  (`vr_keypad_core.py:43-50`). Any other line edit is refused on purpose ("names are typed on the
  keyboard (spec 8b)", `vr_keypad.py:87-88`; spec non-goal:
  `docs/superpowers/specs/2026-12-11-vr-port-design.md:62-64`, `:224-226`).
- The note "Type the name on the keyboard" (`vr_windows.py:36`) appears only for a save
  `QFileDialog` and a text `QInputDialog` (`vr_panels_core.py:345`). Probe: a plain `QDialog` is
  `False`. So Fission's own Save dialog, Rename and every Fission dialog with a text field get no
  note.
- Where text is needed (creation sites from `grep -rn "QLineEdit(\|QPlainTextEdit(\|QTextEdit("`;
  the verifier's rerun, comment lines left out, printed 101 lines, not "about 90"):

| Kind | Examples (path:line) | Blocking in VR? |
|-|-|-|
| Design / version names | Save: `versions_ui.py:330` (a free default name is filled in, `:388-394`); version description `versions_ui.py:644` (default text); Close description `:2828` | No (the defaults work); renaming later is blocked |
| Renames | browser right-click Rename `browser_ui.py:2481` → `InlineEditor` (`browser_ui.py:2249`, `inline_edit.py:18`); sheets `drawing_sheets_ui.py:181`; Data Panel Rename `data_panel_ui.py:1925` | Blocked |
| Searches / filters | Home `home_ui.py:702`, Data Panel `data_panel_ui.py:1072`, Command Search `search_ui.py:105`, Hardware `hardware_ui.py:158`, materials `materials_ui.py:100`, appearance `appearance_ui.py:309`, parameters `parameters_ui.py:284`, scripts `scripts_ui.py:363`, CAM tools `manufacture_tools_ui.py:348`, shortcuts `preferences_ui.py:459` | Mostly not (lists can be scrolled); Hardware and Command Search are search-first |
| Content | sketch Text `text_ui.py:1011` (Emboss uses these texts, `emboss_ui.py:4`); drawing notes `drawing_ui.py:2716`, leaders `drawing_annot_ui.py:932`, title block `drawing_ui.py:3015`; simulation report fields `simulation_results_panels.py:2466-2503`; Report a Problem `report_ui.py:268` (required) | Blocked |
| Parameters and expressions | Parameters name / expression / comment `parameters_ui.py:173-185`; FreeCAD's formula box (`=` or the fx icon, `src/Gui/SpinBox.cpp:190-223`) is by default a normal non-modal dialog with a text line (`src/Gui/Dialogs/DlgExpressionInput.cpp:115-129`; it is a `Qt::Popup` only when the Expression preference NoSystemBackground is on, `:102-114`, off by default; corrected by the verifier): mirrored either way, but needs letters; named dimensions (gap 4) | Blocked for anything with a name |
| Keys, addresses, paths | AI key (password) `ai/chat_ui.py:97-99`, AI address `:90`, AI chat `:122` (Add an AI app's box `ai_ui.py:217` is read-only, `:219`: text to copy, not to type; verifier's correction); Connect a Cloud or NAS folder / name `locations_ui.py:402-410`; Preferences paths `preferences_ui.py:714-723`; export folders `export_ui.py:329-334` | Blocked (paths: a folder button exists in most) |
| Questions | `QInputDialog.getText` for a new CAM library `manufacture_tools_ui.py:631` | Blocked |
| Editable combo boxes | `plastic_rules_ui.py:317`, `text_ui.py:1038`, `ai/chat_ui.py:82` | Choosing works; typing does not |

**Needs (M3):** one VR keyboard, used for every editable field. It is shown whenever the focus
object accepts text input (`QGuiApplication.focusObject()` with `Qt.ImEnabled`). That one hook
catches `QLineEdit`, `QPlainTextEdit`, `QTextEdit`, editable combo boxes, inline item editors and
FreeCAD's expression line (verifier's probe with real Qt 6.8.3: an `ImEnabled` query answers True
for `QLineEdit`, `QPlainTextEdit`, `QTextEdit`, an editable `QComboBox` and also `QDoubleSpinBox`,
False for a read-only `QLineEdit` and a `QPushButton`; so a spin box must go to the pad first). It types with the same real key events the pad uses
(`vr_keypad.py:474-507`, `send_later`), shows the field's text on its own top line (as the pad
does, `vr_keypad.py:373-394`), and has Esc, Tab, Enter, Delete, arrows and Shift. A numeric field
gets today's pad as the keyboard's numeric layout. Three ways to type on the Quest:

- **Fission's own keyboard panel** (recommended): it is drawn and clicked like the pad, so it
  works in the PC VR, with Monado on Linux, and on the Quest, and is tested by the same harness.
- **Meta's `XR_META_virtual_keyboard`**: this is in the bundled OpenXR headers
  (`src/3rdParty/OpenXR-SDK/include/openxr/openxr.h:6523-6724`; the three functions named next
  are declared at `:6665-6668` and `:6699-6718`). The app draws the keyboard
  itself (`xrGetVirtualKeyboardModelAnimationStatesMETA`, `xrGetVirtualKeyboardTextureDataMETA`),
  sends it the controller rays (`xrSendVirtualKeyboardInputMETA`) and gets commit-text,
  backspace and enter events. Fission would have to draw Meta's keyboard model in Coin. That is
  more work than its own panel, and it runs on Meta's runtime only (it reads the header; not
  tried).
- **A Bluetooth keyboard paired with the Quest.** It probably reaches Qt as ordinary key events
  (**guess**, W4 / W6 to check). One more **guess** for W4: Qt for Android may open Android's own
  on-screen keyboard when a text field takes focus. Whether that shows at all inside an
  immersive OpenXR app needs a headset test.

### Gap 7: dock panels of the main window

- Data Panel: `QDockWidget("DATA PANEL", main)` (`versions_ui.py:2488-2496`); AI panel
  (`ai_panel_ui.py:366-371`); Animation timeline (`animation_timeline_ui.py:908-913`); FreeCAD's
  Report view, where Fission's `[Fission 180]` lines and VR's own status lines go (`vr-view.md`:
  "Fission 180's report view ... has lines starting `[Fission 180] VR:`"), and FreeCAD's Python
  console.
- The X panel mirrors only `browser_ui.widget()` and `timeline_ui.widget()`
  (`vr_windows.py:92-107`). Probe: a dock "is a separate top-level window: False". (Verifier: that
  holds for a docked dock; a dock set floating is a top-level window and `shown_windows()` lists
  it, so a floated Data Panel would be mirrored today.)
- The ≡ menu's quick access is Home, File, New, Open, Save, Undo, Redo (`vr_menus_core.py:112`).
  The desktop's quick-access bar also has Data Panel and Menu (`ribbon_config.py:2238-2263`).

**Needs (M2a):** every visible `QDockWidget` (except Model and Timeline, already in X) becomes a
mirrored panel. The ≡ menu gets a "Panels" row to open the Data Panel, AI, Report view and
Animation timeline. In VR, the Report view should show only Fission's lines and errors (a filter,
not a new view).

### Gap 8: keyboard-only input

- **Multi-select.** In the 3D view outside a command, a plain click replaces the selection;
  Shift adds, Ctrl toggles (`selection_core.py:242-250`; sketches `sketch_select_core.py:76-82`).
  VR's 3D events carry the real keyboard's modifiers (`vr_pointer.py:491`,
  `QApplication.keyboardModifiers()`). Panel events carry none (`vr_panels.py:714`,
  `QtCore.Qt.NoModifier`). On the Quest you can add to a selection only with the box or inside a
  command. Modifier checks: 53 lines in 26 files (scan `modifier_keys`).
- **Free controller buttons.** Right B: "B does nothing here" (`vr_pointer.py:24`; the right hand
  uses only trigger and A, `vr_pointer.py:718`). The right stick click is unused: only the left
  stick's click is read (`vr_menus.py:498`, `:508`). The left hand uses trigger, X, Y and ≡
  (`vr_app_core.py:43-51`).
- **Keys** (counts from `grep -rhoE "Qt\.Key_[A-Za-z0-9_]+" | sort | uniq -c`): Esc 45 lines in
  27 files, mostly covered by the marking menus' Cancel and the task panels' Cancel; Return /
  Enter 73 (OK and the pad's Enter); Delete 18 (marking menu Delete, right-click Delete); F2 6
  (right-click Rename); Tab 8 (the pad's Next); Space 3 (Animation play / pause,
  `animation_timeline_ui.py:620`, and, in the whole Animation workspace, an application-wide key
  filter, `animation_ui.py:416-435`; the ribbon has no Play command, so in VR playback needs the
  timeline dock of gap 7 or a key; verifier's addition); Up / Down 13 (lists,
  the parameter completion list). Recovery Save Now (Ctrl+Shift+S) is keyboard only (section 1).

**Needs (M4):** right B held = Shift (Fusion's "add"), so a click adds to the selection. Both
the 3D events and the panel events get the modifier from VR's own state, not from
`QApplication.keyboardModifiers()`. The VR keyboard (M3) has Esc, Del, Tab, Enter, Space and
the arrows. The right stick click is kept free for later. These are guesses at the best mapping;
Luca chooses.

### Gap 9: file dialogs on Android

- 26 Fission call sites (scan `file_dialog`): 7 save (`export_ui.py:55`, `capture_ui.py:165`,
  `flatpattern_ui.py:474`, `animation_panels.py:1426`, `report_ui.py:371`,
  `simulation_results_panels.py:1890`, `:2596`), 11 open (`exchange_ui.py:75` = File > Open,
  `home_ui.py:1281`, `insert_ui.py:71`, `:98`, `data_panel_ui.py:1687`, `versions_ui.py:2630`,
  `export_ui.py:645`, `scripts_ui.py:545`, `derive_ui.py:50`, `decal_ui.py:30`,
  `simulation_results_panels.py:2586`), 8 folder (`export_ui.py:62`, `versions_ui.py:569`,
  `:3314`, `preferences_ui.py:743`, `data_panel_ui.py:1866`, `locations_ui.py:479`,
  `manufacture_post_ui.py:161`, `drawing_ui.py:3156`). FreeCAD's own `Gui::FileDialog` follows
  its `DontUseNativeDialog` setting, which VR switches on (`vr_panels.py:925-942`).
- Qt's native file dialog on Android is a separate Android activity:
  `startActivityForResult` with `ACTION_CREATE_DOCUMENT` / `ACTION_OPEN_DOCUMENT_TREE` /
  `ACTION_OPEN_DOCUMENT` (`qandroidplatformfiledialoghelper.cpp` v6.8.3, lines 188-230, read from
  github.com/qt/qtbase; scratch copy sha256 `599239fd...4862214`). It hands back the Android
  `Uri` the picker returns, as text (same file, lines 44-47, 56-65). **Guesses:** that activity
  shows outside the OpenXR session (the user leaves VR), and those addresses are `content://`
  ones, which FreeCAD's file reading does not take.

**Needs:** on Android, Qt's own (widget) file dialog at all times (`AA_DontUseNativeDialogs` and
FreeCAD's `DontUseNativeDialog` set at start, not only while VR runs). Names are typed with M3.
Which folders it may show (app storage, shared storage, the NAS) is W6's.

### Gap 10: hand-offs to other programs

`QDesktopServices` / `webbrowser` at 12 sites: Show in Folder (`home_ui.py:1379`,
`export_ui.py:35`), open a file (`manufacture_post_ui.py:58`, `ai_ui.py:163`), web pages
(`update_ui.py:249` What's new, `report_ui.py:246` GitHub issue, `home_notices_ui.py:211`,
`hardware_catalog_ui.py:64`, `simulation_results_panels.py:2691` report preview), and
`scripts_ui.py:256`, `drawing_ui.py:34`, `versions_ui.py:2423`. The clipboard (8 lines, 7 files,
for example `report_ui.py:359`, `:389`) has nowhere to paste on the Quest outside Fission. Child
processes (44 lines, 11 files) are W6's. **Guess:** on the Quest a web page opens Meta's browser
as a 2D window and Fission's immersive session pauses.

**Needs (M6):** in VR-only mode, hide Show in Folder, show What's new and the report as a text
panel, and replace "Open on GitHub" with Save report.

### Gap 11: start-up, recovery, crash and quit windows

- Fission's "Recover unsaved work?" is a top-level `QDialog` opened without blocking
  (`versions_ui.py:1743-1786`, opened at `:1863` via `_show`, `versions_ui.py:285`, which calls
  `dialog.open()` at `:306-307`). It is mirrored if VR already runs.
- FreeCAD's splash (`MainWindow.cpp:2052-2069`) is skipped by VR (`vr_windows.py:280`) and has
  nothing to click. The Neon boot animation is a child widget of the main window
  (`neon_boot.py:1-10`): not seen in VR, and harmless.
- The safe-mode box and FreeCAD's recovery dialog block before VR can run (gap 1).
- At quit, FreeCAD's "Save changes?" boxes are top-level and mirrored.

**Needs:** M1 (VR up before the delayed start-up). Then all of these are windows VR already
mirrors.

### Gap 12: drag and drop

- The Data Panel's own note: "QDrag's own event loop (which needs a real mouse)"
  (`data_panel_ui.py:46-47`); its `drag.exec(...)` is at `:279`. Appearance and Material lists
  drag their rows (`appearance_ui.py:148`, `material_ui.py:46`).
- Every drag has a click way: Appearance "Pick a look (click it), then click bodies"
  (`appearance_ui.py:14-16`); Material the same (`material_ui.py:8-10`); Data Panel "Insert into
  Current Design" (`data_panel_ui.py:852-860`). The browser moves its own rows with plain mouse
  events (`browser_ui.py:1226-1231`), which VR sends.

**Needs:** while VR runs, a laser press never starts a `QDrag` (for example, the item views get
`setDragEnabled(False)` while VR runs). **Guess:** a drag started from a synthetic press would
otherwise wait on the real pointer.

## 4. The generic mechanisms (wave-2 build list)

| | Mechanism | Covers gaps | Notes |
|-|-|-|-|
| M1 | VR is the app's shell on the Quest: starts with the app (before `delayedStartup`), runs with no design, Close VR = Quit, headset off = pause, fallback for start errors | 1, 11 | Shared with W4 (activity, OpenXR loop) |
| M2 | "Show everything Qt shows": (a) dock widgets, (b) tooltip-type windows read-only, (c) child widgets of the 3D view, (d) the active non-3D tab, on top of today's top-level windows | 2, 3, 5, 7 | One rule in `vr_windows.Popups`: walk `topLevelWidgets()` plus the main window's docks, its MDI area's active subwindow, and each 3D view's children |
| M3 | One VR keyboard bound to Qt's focus object; the number pad as its numeric layout | 4, 6, 8, 9 | Replaces the "Type the name on the keyboard" note |
| M4 | Controller modifiers (right B = Shift) | 8 | Panel and 3D events take VR's modifier state |
| M5 | VR message line for `commands.tell` and refusals | 2, 3 | Right controller, under the scale display |
| M6 | VR-only replacements for outside programs | 10, 12 | Show in Folder hidden, web pages as text panels, no QDrag from the laser |

**Cost to plan for (W7).** Every mirrored panel costs a grab plus about five full-picture copies
each time it changes: `widget.grab(rect).toImage()` (`vr_panels.py:598`), `adler32` over the
bytes (`:607`), `convertToFormat` (`:260`), `mirrored` (`:269`), the power-of-two `copy`
(`:271`), `tobytes` (`:272`), then into Coin's `SoSFImage` (`:273`). Grabs are capped at 15 a
second per panel and one per VR frame (`vr_panels.py:468`, `:1129-1143`). The texture is padded
to a power of two (`vr_panels.py:257-272`): a 1600 x 900 Home panel becomes 2048 x 1024 x 4 bytes
= **8 MiB**, and a 450 x 600 dialog 512 x 1024 x 4 = **2 MiB** (arithmetic from the code, not
measured). Coin keeps these bytes and the GPU keeps a texture copy (from how Coin's `SoTexture2`
works; not measured). M2 adds big panels (Home, docks), so on the Quest: only panels that are
shown are grabbed, Home is grabbed only while it is in front, and the main window itself should
not paint for a monitor nobody sees (**guess**, W4 / W7).

**How to test it on Linux (wave 2).** Add a "nothing off-headset" check to the `vr_app` GUI
scenario and to `xr_check.sh` step 3b. At every step it lists every visible top-level window,
dock, non-3D tab, 3D-view child, tooltip-type window and focused text field, and fails if one
has no VR panel or keyboard. This catches a new desktop-only window the day it is added, instead
of waiting for a headset session.

## 5. How this was checked

- Static scan: `python3 -I .fission180-cache/quest-native/vr-only-gaps/scan.py
  src/Mod/Fission180/fission180 .../scan.json` (709 files; comment lines skipped). Printed (lines
  / files): file_dialog 30/20, message_box 52/14, input_dialog 5/4, color_dialog 2/1,
  progress_dialog 1/1, exec_loop 30/16, qdialog_class 63/32, qmenu 60/25, context_menu 30/11,
  tooltip 410/116, task_panel 99/50, line_edit 150/60, text_edit 24/17, spin_box 60/35,
  editable_combo 3/3, drag_drop 33/4, shortcut 19/7, key_handler 93/46, modifier_keys 53/26,
  hover_handler 40/20, double_click 93/67, open_url 12/12, child_process 44/11, dock_widget 20/8,
  clipboard 8/7. Each file and line is in `scan.json`. Counts are matching lines, not distinct
  windows. (Verifier's rerun on the current tree: the same numbers except line_edit 154/61,
  text_edit 25/18, key_handler 94/47, modifier_keys 54/27, all from the new `vr_keyboard.py`;
  713 files, the 4 new ones being `quest_mode*.py` and `vr_keyboard*.py`.)
- Probe of today's VR rules with real Qt: `PYTHONHOME=<AppImage>/usr QT_QPA_PLATFORM=offscreen
  <AppImage>/usr/bin/freecadcmd .fission180-cache/quest-native/vr-only-gaps/probe.py` (FreeCAD
  1.1.4 AppImage, PySide6 6.8.3, sandbox x86_64). It printed:
  `keypad takes sketch DimensionEditor's QLineEdit (Fission180DimensionValue): False`,
  `keypad takes a QDoubleSpinBox: True`, `keypad takes Save's Name QLineEdit: False`,
  `keypad takes a QLineEdit with QDoubleValidator: True`,
  `keypad takes a QPlainTextEdit (sketch Text, AI chat): False`,
  `visible tooltip-type windows (QToolTip + card): 1`, `of which VR shows: 0`,
  `dock widget is a separate top-level window: False`,
  `overlay label on the main window is a separate top-level window: False`,
  `window_kind(QMessageBox): message`, `window_kind(QFileDialog save): save_file`,
  `typing note for a save QFileDialog / a plain QDialog: (True, False)`
  (`probe_output.txt`). A `Qt.Popup` test widget did not stay open under the offscreen platform,
  so the probe says nothing about pop-ups. Their coverage rests on the code
  (`vr_windows.py:265-266`, `:421-430`).
- Qt sources read (v6.8.3, raw.githubusercontent.com/qt/qtbase): `src/widgets/kernel/
  qapplication.cpp` (tooltips only for spontaneous moves, lines 2734-2752) and
  `src/plugins/platforms/android/qandroidplatformfiledialoghelper.cpp` (the Android file dialog is
  an Intent, lines 188-230).
- Nothing was run in a headset or with Monado for this report.

## 6. Open questions and guesses (to settle in wave 2)

- Does `XR_META_virtual_keyboard`, Android's on-screen keyboard or a Bluetooth keyboard work in
  Fission's immersive session on Horizon OS? developers.meta.com cannot be reached from this
  session (`getaddrinfo ENOTFOUND developers.meta.com`; the verifier's `curl` got "CONNECT tunnel
  failed, response 403" from the session's proxy). It would have to be allowed in the
  session's network settings to read Meta's pages.
- Hybrid apps (a 2D panel activity next to the immersive one, Horizon OS v69+) could keep the
  desktop main window as a fallback panel. This comes from web-search result summaries only; the
  pages were not read.
- Should the main window paint at all on the Quest (no monitor), and does VR still work with the
  3D view hidden? VR's pointer sends its events to the 3D view's widget (`pointer.py`,
  `vr_pointer.py`), so that widget must keep a size. Not checked.
- Whether the Android document picker leaves the OpenXR session, and whether FreeCAD can open the
  `content://` addresses it returns: guesses.
- The sketch dimension box (gap 4) has not been tried in VR; confirm it with a GUI step first.
- Mapping right B to Shift is a proposal; Luca decides the buttons.

## Verification (2026-12-14)

**In plain words.** The audit holds up. Its main findings were re-checked against the code and
with real Qt, and they are right: tooltips and "why nothing happened" messages are invisible in
VR, sketch hints and the dimension box are invisible, Home and the side panels are not shown,
and only numbers can be typed. One fact about FreeCAD's start-up timing was wrong and is fixed
(it changes nothing in the plan, only how early VR must start). The rest were small slips: line
numbers, counts, one read-only box listed as a text field, and how FreeCAD's formula box opens.
A few things the brief asked about are not covered; they are listed at the end.

How it was checked (sandbox, x86_64, no headset, no Monado):

- **Every cited `path:line`** in Fission (`src/Mod/Fission180/fission180`, `Fission180Tests`),
  FreeCAD's C++ (`src/Gui/...`), `docs/fission180/vr-view.md`, the VR port spec and the OpenXR
  header was opened at the line. The code changed after the audit was written:
  `vr_windows.py` and `vr_view.py` gained Quest hooks (lines moved +3 / +4) and four new files
  arrived (`quest_mode.py`, `quest_mode_core.py`, `vr_keyboard.py`, `vr_keyboard_core.py`); all
  other cited files are unchanged. (To see this the verifier ran read-only `git log` / `git diff`
  once at the start; nothing was committed, staged or switched.)
- **Scan rerun:** `python3 -I .fission180-cache/quest-native/vr-only-gaps/scan.py
  src/Mod/Fission180/fission180 .fission180-cache/quest-native/vr-only-gaps-verify/scan.json`:
  every count in section 5 reproduced, except the four that grew by the new `vr_keyboard.py`
  (noted in section 5).
- **Probe rerun:** the author's `probe.py` under the FreeCAD 1.1.4 AppImage (PySide6 6.8.3,
  `usr/lib/python3.11/site-packages/PySide6-6.8.3.dist-info`), offscreen: identical output to
  `probe_output.txt`. Two extra probes (`.fission180-cache/quest-native/vr-only-gaps-verify/
  probe2.py`, `probe3.py`) printed: `tooltip-type windows visible / shown by VR: (2, 0)`
  (Qt's `QTipLabel` and a card); `MouseMove via QApplication.sendEvent spontaneous: False`;
  `floating dock in shown_windows(): True`; `ImEnabled` query True for `QLineEdit`,
  `QPlainTextEdit`, `QTextEdit`, editable `QComboBox`, `QDoubleSpinBox`, False for a read-only
  `QLineEdit` and `QPushButton`.
- **Qt sources:** re-downloaded `qapplication.cpp` and `qandroidplatformfiledialoghelper.cpp` from
  raw.githubusercontent.com/qt/qtbase/v6.8.3: sha256 `d9bab192...05c74e01` and
  `599239fd...4862214`, the same as the scratch copies. Lines 2734-2752 (tooltip timer only inside
  `if (e->spontaneous())`) and 188-230 (the Android dialog is `startActivityForResult` with
  `ACTION_CREATE_DOCUMENT` / `ACTION_OPEN_DOCUMENT_TREE` / `ACTION_OPEN_DOCUMENT`) say what the
  report says.
- **Greps rerun:** `commands.tell(` 527 / 123 files; `QToolTip.showText` 6 other sites;
  `class ...(QtWidgets.QDialog)` 47; `QMessageBox` 52 / 14; `showDialog(` 99 / 50; all 26 file
  dialog call sites and all 12 open-URL sites at the cited lines; the key counts (Esc 45 lines in
  27 files; Return 38 + Enter 35 = 73 occurrences; Delete 18; F2 6; Tab 8; Up 5 + Down 8 = 13).
- **developers.meta.com:** still unreachable (proxy: 403).

What was corrected, and why:

| Where | Report said | Now says | Evidence |
|-|-|-|-|
| Gap 1, Needs (M1) | `delayedStartup` "runs from a 1-second timer, `MainWindow.cpp:1687-1691`" | runs from a 0 ms timer queued just before the event loop (`Application.cpp:2597`); the 1-second timer at `MainWindow.cpp:1690` is FreeCAD's internal test run only | `grep -rn delayedStartup src/Gui` finds the only scheduling at `Application.cpp:2597`: `QTimer::singleShot(0, &mw, SLOT(delayedStartup()))` |
| Section 1, shortcuts | the grep "printed only those 5 with 0 hits" | 8 have no exact-name hit; L, O, P are in the ribbon as Fission's own sketch commands; the 5 keyboard-only ones stand | `ribbon_config.py:1069`, `:1148`, `:1176`; `sketch_marking.py:30`, `:46-47` |
| Gap 6 | "about 90" text-field creation sites | 101 lines | the report's own grep, comment lines left out |
| Gap 6 table | Add an AI app `ai_ui.py:217` as a blocked text field | read-only text to copy | `ai_ui.py:219` `setReadOnly(True)` |
| Gap 6 table | FreeCAD's formula box "is a `Qt::Popup`" | a normal non-modal dialog by default; a pop-up only with the NoSystemBackground preference | `src/Gui/Dialogs/DlgExpressionInput.cpp:102-129` |
| Gap 3 table | "9 of them sketch tools" | 8 `sketch_*` files of the 13 | the report's grep with `-l` |
| Gap 3 table | navigation bar is over the 3D view (`navbar_ui.py:19`) | a child of the MDI area, so M2c as worded misses it; ViewCube lines `255-259` | `navbar_ui.py:16-19`, `:191-195`; `viewcube_ui.py:255-259` |
| Gap 5 | recovery banner at `home_notices_ui.py:154`, `:182` | banner `home_ui.py:713`; those two lines are the crash notice | `home_ui.py:713` `setObjectName("Fission180HomeRecovery")` |
| Gap 7 / table row 7 | docks are not shown | docked ones are not; a floating dock is mirrored | probe2 |
| Gap 8 | Space only in the Animation dock | also a workspace-wide key filter; no ribbon Play | `animation_ui.py:416-435`; no Play in `ribbon_config.py` |
| Gap 2 | 410 "`setToolTip` / `toolTip(`" lines | 410 lines matching `setToolTip` / `QToolTip` / `toolTip(`; plus 4 `tell(` calls inside `commands.py` | scan pattern in `scan.py`; `commands.py:212`, `:303`, `:311`, `:364` |
| Gap 6 | XR header `openxr.h:6523-6660` | `:6523-6724` (the named functions are at `:6665-6668`, `:6699-6718`) | `grep -n VirtualKeyboard openxr.h` |
| Small line slips | `home_ui.py:20-23`, `versions_ui.py:287` | `:22-24`, `:285` | opened at the line |
| `vr_windows.py`, `vr_view.py` | lines as when written | current lines (+3 / +4) | quest hooks added after the audit |

Not checked (left as the report marks them, or marked here):

- Pop-up (`Qt.Popup`) mirroring: code read only, as the report says; the offscreen probe cannot
  keep a pop-up open.
- Everything about the headset: `XR_META_virtual_keyboard`'s behaviour (from the header only),
  Android's on-screen keyboard, Bluetooth keyboards, hybrid apps, the document picker leaving VR,
  `content://` paths, Meta's browser pausing the session, QDrag with a synthetic press.
- The texture sizes (8 MiB, 2 MiB) are arithmetic from the code, not measured.
- The "how often" column and the ranking are judgement; there is no usage data to check them
  against.
- Wave 2's `quest_mode.py` and `vr_keyboard.py` were not reviewed.

Missing from the report (things the brief asked about; one line each):

- FreeCAD 1.1's settings-migration question is a blocking `exec()` before the event loop
  (`src/Gui/StartupProcess.cpp:631-636`, `src/Gui/Dialogs/DlgVersionMigrator.cpp:180-194`); probably
  not shown on a fresh Quest install (guess), but M1 must start VR before it or skip it.
- AI consent is not named: `ai/bridge.py:455-469` asks "Allow / Deny" in a blocking
  `QMessageBox.exec_()`; mirrored while VR runs, so covered by section 1 once M1 holds.
- "Update now" runs an installer program (`update_ui.py:758-766`, `subprocess.Popen`): on the Quest
  updates are APKs (W6); the report covers only the update line on Home.
- FreeCAD's notification list and status bar: Fission hides the status bar (`shell.py:600-607`) and
  keeps notification balloons closed (`sketch_mode.py:123-136`, `MaxOpenNotifications` 0), so FreeCAD's warnings reach only
  the Report view (gap 7); not said.
