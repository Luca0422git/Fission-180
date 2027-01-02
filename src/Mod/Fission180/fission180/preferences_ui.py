# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Preferences window (UTILITIES > Preferences): the pages on the left (General with
Design and API under it, Material, Graphics, Unit and Value Display, Default Units, Network),
the options of the page on the right, Restore Defaults at the lower left, OK / Cancel / Apply.

The pages and options are data (prefs_core.py); every option is kept where it acts: FreeCAD's
own parameters (units, language, anti-aliasing...) or Fission 180's (the mouse preset, reverse
zoom, design history for new designs...). The ones that change the 3D view's mouse are applied
while Fission 180 is on and the user's own FreeCAD values come back when it is off
(theme.keep_and_set / give_back), like the rest of Fission 180's viewer settings.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, theme, ui_icon, ui_icon_path, warn
from . import prefs_core as core
from .compat import QtCore, QtWidgets
from . import find_words, layout_items, wide_lists
from .number_box import WholeBox
from .i18n import shown, tjoin, tr

BACKUP = "User parameter:BaseApp/Preferences/Mod/Fission180/PreferencesBackup"  # no-tr
# PHONE HOOK (fission180/quest_shell.py sets it to quest_shell_core.PHONE on a phone or tablet,
# flat mode; None on a PC): the keyboard shortcuts page lists no command the phone cannot run
# (Simulation's and Manufacture's, Export DWG).
LEAVE_OUT = None
# Shown for an option whose parameter was never set (FreeCAD's own default applies).
FALLBACK = {
    "anti_aliasing": 0,
    "transparency": 0,
    "show_fps": False,
    "decimals": 2,
    "default_units": 0,
}
_state = {"on": False, "observer": None, "dialog": None}


# -- reading and writing ------------------------------------------------------------------------
def _group(path):
    return App.ParamGet(path)


def _has(group, kind, name):
    try:
        return name in getattr(group, "Get" + kind + "s")()
    except Exception:
        return False


def _fallback(opt):
    key = opt["key"]
    if key in FALLBACK:
        return FALLBACK[key]
    if key == "project_folder":
        from . import versions_ui

        return versions_ui.project_folder()
    if key == "scripts_folder":
        return App.getUserMacroDir(True)
    if key == "addins_folder":
        return addins_folder()
    if key == "script_editor":
        return ""
    return opt["default"]


def _shown(condition):
    """An option's ``shown`` condition (prefs_core): "" always; "experimental_lines" once
    Diagnostics > Experimental update lines is on, or on an experimental build."""
    if not condition:
        return True
    try:
        if condition == "experimental_lines":
            from . import update_ui

            return update_ui.lines_shown()
    except Exception as exc:
        warn("preferences: %s: %s" % (condition, exc))
    return False


def value(key):
    """The option's value now (its parameter, else its default)."""
    if key == "update_line":  # (the default is the line this build is on)
        from . import update_ui

        return update_ui.line()
    opt = core.option(key)
    store = opt["store"]
    if store is None:
        return opt["default"]
    path, kind, name = store
    group = _group(path)
    if _has(group, kind, name):
        try:
            return getattr(group, "Get" + kind)(name)
        except Exception:
            pass
    return opt["default"] if opt["default"] is not None else _fallback(opt)


def write(key, new_value):
    """Keep one option (its parameter, or removed for a None default)."""
    if key == "language":  # (FreeCAD's own windows get it too)
        from . import language_choice

        language_choice.choose(new_value or "")
        return
    opt = core.option(key)
    for path, kind, name, val in core.writes(opt, new_value):
        group = _group(path)
        if val is None:
            getattr(group, "Rem" + kind)(name)
        else:
            getattr(group, "Set" + kind)(name, val)


def addins_folder():
    try:
        path = _group(core.PREFS).GetString("AddInsFolder", "")
    except Exception:
        path = ""
    return path or os.path.join(App.getUserAppDataDir(), "Fission180", "AddIns")


def mouse_preset():
    try:
        preset = _group(core.PREFS).GetString("MousePreset", core.DEFAULT_MOUSE)
    except Exception:
        return core.DEFAULT_MOUSE
    return (
        preset
        if preset in core.choice_values(core.option("mouse_preset"), True)
        else (core.DEFAULT_MOUSE)
    )


def fusion_mouse():
    """True while the mouse works Fusion's way (orbit_ui's middle-button handling)."""
    return mouse_preset() == "fusion"


def capture_history_default():
    try:
        return _group(core.PREFS).GetBool("CaptureHistory", True)
    except Exception:
        return True


# -- applying -----------------------------------------------------------------------------------
def _viewer_settings():
    """Fission 180's values of FreeCAD's viewer parameters this window decides (the user's own
    are kept in BACKUP while Fission 180 is on)."""
    reverse = bool(value("reverse_zoom"))
    return [(core.VIEW, "Bool", "InvertZoom", core.invert_zoom(reverse))]


# Written again after a new NavigationStyle (theme.VIEWER_SETTINGS sets them after it too).
_AFTER_STYLE = ("OrbitStyle", "RotationMode", "ShowRotationCenter", "ZoomAtCursor")


def _set_navigation(style):
    """FreeCAD's navigation style for the mouse preset. FreeCAD tells every 3D view about
    each write, even of the same value, and a view then makes a new navigation style that
    has lost the orbit settings: written only when it changes, and then the orbit settings
    written again after it."""
    group = _group(core.VIEW)
    if group.GetString("NavigationStyle", "") == style:
        return False
    group.SetString("NavigationStyle", style)
    for name in _AFTER_STYLE:
        if name in group.GetInts():
            group.SetInt(name, group.GetInt(name))
        elif name in group.GetBools():
            group.SetBool(name, group.GetBool(name))
    return True


def apply_viewer():
    """The mouse preset and the zoom direction on FreeCAD's 3D views (Fission 180 on only)."""
    if not _state["on"]:
        return
    try:
        # NavigationStyle is kept with Fission 180's own viewer settings (theme.VIEWER_SETTINGS):
        # the user's value comes back when Fission 180 is off.
        _set_navigation(core.mouse_style(mouse_preset()))
    except Exception as exc:
        warn("preferences: mouse: %s" % exc)
    try:
        settings = _viewer_settings()
        group = _group(core.VIEW)
        kept = theme._backup_key(core.VIEW, "InvertZoom") in _group(BACKUP).GetStrings()
        if not kept or any(group.GetBool(n, not v) != v for _p, _k, n, v in settings):
            theme.keep_and_set(settings, BACKUP)
    except Exception as exc:
        warn("preferences: zoom direction: %s" % exc)


def _apply(kind):
    try:
        if kind in ("mouse", "zoom"):
            apply_viewer()
        elif kind == "orbit":
            from . import orbit_ui, shell

            if shell.is_on():
                orbit_ui.apply_mode()
        elif kind == "recovery":
            from . import versions_ui

            recovery = versions_ui.recovery()
            if recovery is not None:
                recovery.restart()
        elif kind == "project":
            from . import versions_ui

            panel = versions_ui._state.get("panel")
            if versions_ui._alive(panel):
                panel.set_folder(versions_ui.project_folder())
            from . import home_ui

            home_ui.refresh_soon()  # (Home's "This computer" is the project folder)
        elif kind == "titlebar":  # Title bar: Fission 180's or the system's, at once
            from . import titlebar_ui

            titlebar_ui.apply()
        elif kind == "theme":  # Look: dark, light or neon, at once
            if theme.current() != theme.name():
                theme.set_theme(theme.current())
        elif kind == "neon":  # a Neon Lights colour or setting (its own page)
            theme.refresh_neon()
        elif kind == "ai":  # Allow AI apps to control Fission 180 (the bridge on / off)
            from . import ai_ui
            from .ai import bridge

            bridge.apply()
            ai_ui._refresh_home()
        elif kind == "startup":  # Start in Fission 180 (counts from the next start)
            from . import start_in

            start_in.apply()
        elif kind == "update_line":  # Updates from: ask the chosen line at once
            from . import update_ui

            update_ui.line_changed()
        elif kind == "display":  # Anti-aliasing: in the open views at once
            from . import display_ui, view_effects

            view_effects.try_again("samples")  # (chosen by hand)
            display_ui.apply_all()
        elif kind == "working":  # the line that says what Fission 180 is doing
            from . import busy

            busy.install()
        elif kind == "components":  # Active component visibility (components-2)
            from . import component_look

            component_look.refresh_all()
    except Exception as exc:
        warn("preferences: %s: %s" % (kind, exc))


def save(values, remove=()):
    """Keep {key: value} and apply what changed; the keys in `remove` go back to FreeCAD's own
    default (their parameter is removed). Returns the keys that need a restart."""
    before = {k: value(k) for k in values}
    restart = []
    applies = []
    wrote = False
    for key in remove:
        opt = core.option(key)
        if opt["store"] is None or not opt["available"]:
            continue
        path, kind, name = opt["store"]
        if not _has(_group(path), kind, name):
            continue
        write(key, None)
        wrote = True
        if opt["restart"]:
            restart.append(key)
        if opt["apply"] and opt["apply"] not in applies:
            applies.append(opt["apply"])
    for key, val in values.items():
        opt = core.option(key)
        if opt["store"] is None or not opt["available"] or key in remove:
            continue
        if val == before.get(key):
            continue
        write(key, val)
        wrote = True
        if opt["restart"]:
            restart.append(key)
        if opt["apply"] and opt["apply"] not in applies:
            applies.append(opt["apply"])
    for kind in applies:
        _apply(kind)
    if applies or restart:
        log("preferences saved (%s)" % ", ".join(applies + restart))
    if wrote:
        _write_settings_file()
    return restart


def _write_settings_file():
    """FreeCAD's settings file (user.cfg) written now, as FreeCAD's own Preferences window does on
    OK / Apply (unless Preferences > General's "Save user parameter" is off): FreeCAD writes it
    otherwise only when it closes cleanly, which a crash, a forced close or a phone ending an app
    in the background skip (2026-12-14: the interface size chosen on Luca's phone was gone at the
    next start). Never raises."""
    try:
        general = _group("User parameter:BaseApp/Preferences/General")  # no-tr
        if not general.GetBool("SaveUserParameter", True):
            return
        App.saveParameter()
    except Exception as exc:
        warn("preferences: the settings file was not written: %s" % exc)


def _slicers_text():
    """What the 3D Print page says about this computer's slicers."""
    try:
        from . import export_ui, slicer_core

        found = export_ui.found_slicers()
        if not found:
            return slicer_core.NONE_FOUND
        programs = "; ".join("%s (%s)" % (name, program) for _sid, name, program in found)
        return tr("Found on this computer: {programs}", programs=programs)
    except Exception as exc:
        warn("preferences: slicers not listed (%s)" % exc)
        return ""


def reset_for_tests():
    """The test harness (harness.run): every option that changes how clicks, views or new
    designs behave back to its default, so a scenario never inherits another's choice."""
    for key in (
        "mouse_preset",
        "reverse_zoom",
        "capture_history",
        "default_units",
        "default_material",
        "orientation",
        "active_component_visibility",
        "version_on_close",
        "sketch_auto_project",
        "sketch_project_on_reference",
        "sketch_scale_first_dimension",
        "print_send_to",
        "slicer_program",
        "print_format",
        "print_save_copy",
    ):
        opt = core.option(key)
        try:
            write(key, opt["default"])
        except Exception as exc:
            warn("preferences reset %s: %s" % (key, exc))
    try:  # no scripts or add-ins run at start-up in the next scenario
        App.ParamGet(core.PREFS).RemString("RunOnStartup")
    except Exception:
        pass
    apply_viewer()


# -- new designs ---------------------------------------------------------------------------------
class _NewDesigns:
    """A design made with New (not opened from a file) gets the Design preferences: Capture
    design history off makes it a direct design from the start. (Its units come from FreeCAD,
    which gives every new document the default unit schema.)"""

    def slotCreatedDocument(self, doc):
        try:
            name = doc.Name
            QtCore.QTimer.singleShot(0, lambda: _new_design(name))
        except Exception:
            pass


def _new_design(name):
    try:
        if name not in App.listDocuments() or capture_history_default():
            return
        doc = App.getDocument(name)
        if doc.FileName or doc.Objects or getattr(doc, "Restoring", False):
            return  # opened from a file, or a helper document already in use
        gdoc = Gui.getDocument(name)
        if gdoc is None or gdoc.ActiveView is None:
            return  # a hidden helper document (an import, a Derive's copy)
        from . import direct

        undo = doc.UndoMode
        doc.UndoMode = 0  # not a step to undo: the design starts this way
        try:
            direct.settings(doc, create=True).CaptureHistory = False
        finally:
            doc.UndoMode = undo
        gdoc.Modified = False
        log("%s: a new design without design history (Preferences)" % doc.Label)
    except Exception as exc:
        warn("new design preferences: %s" % exc)


def enable():
    _state["on"] = True
    apply_viewer()
    try:  # Scripts and Add-Ins ticked Run on Startup: once per session, after the start
        from . import scripts_ui

        QtCore.QTimer.singleShot(2000, scripts_ui.run_startup)
    except Exception as exc:
        warn("scripts at start-up: %s" % exc)
    if _state["observer"] is None:
        _state["observer"] = _NewDesigns()
        App.addDocumentObserver(_state["observer"])


def disable():
    _state["on"] = False
    try:
        theme.give_back(_viewer_settings(), BACKUP)
    except Exception as exc:
        warn("preferences off: %s" % exc)
    observer, _state["observer"] = _state["observer"], None
    if observer is not None:
        try:
            App.removeDocumentObserver(observer)
        except Exception:
            pass


def give_back_left_over():
    """Fission 180 is off: the user's own zoom direction back (a session that ended with Fission 180
    on left Fission 180's)."""
    try:
        theme.give_back(_viewer_settings(), BACKUP)
    except Exception as exc:
        warn("preferences: %s" % exc)


# -- keyboard shortcuts -------------------------------------------------------------------------
def shortcut_rows():
    """[(label, key, command)] of every command with a key or in the ribbon, one row per
    command (Fission 180's version and FreeCAD's share a row), sorted by label."""
    from . import command_options, config, ribbon_config as cfg, shortcuts_core

    rows = {}
    for entry in cfg.all_items():
        command = command_options.command_of(entry)
        if command is None:
            continue
        if LEAVE_OUT is not None and LEAVE_OUT.left_out_entry(entry):
            continue  # (a phone: PHONE HOOK)
        own = shortcuts_core.canonical(command, config.SHORTCUTS, config.PREFERRED)
        if own not in rows:
            rows[own] = (entry["label"], command_options.key_for(entry), command)
    mapping = command_options.shortcuts.current_map()
    available = set(Gui.listCommands())
    for name in config.SHORTCUTS:
        if name in rows:
            continue
        command = config.PREFERRED.get(name, name)
        if command not in available:
            command = name if name in available else None
        if command is None:
            continue
        if LEAVE_OUT is not None and LEAVE_OUT.left_out_command(command):
            continue  # (a phone: PHONE HOOK)
        rows[name] = (command_options.label_of(command), mapping.get(name, ""), command)
    return sorted(rows.values(), key=lambda r: find_words.sort_key(r[0]))


class KeyboardPage(QtWidgets.QWidget):
    """Every command and its key; double-click (or Change...) opens Change Keyboard Shortcut;
    Reset All Shortcuts gives every default back."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Fission180KeyboardPage")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180KeyboardSearch")
        self.search.setPlaceholderText(tr("Search commands or keys"))
        self.search.textChanged.connect(self._filter)
        layout.addWidget(self.search)
        self.table = QtWidgets.QTableWidget(0, 2)
        self.table.setObjectName("Fission180KeyboardTable")
        self.table.setHorizontalHeaderLabels([tr("Command"), tr("Key")])
        # The command's name takes the room, the key column only what its keys need. (Only the
        # last column stretched: the names kept the header's default width, 100 pixels on a PC and
        # 57 on a phone, and were cut ("2-Point ...") beside a mostly empty Key column.)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setMinimumHeight(300)
        self.table.cellDoubleClicked.connect(lambda row, _col: self.change(row))
        layout.addWidget(self.table, 1)
        buttons = QtWidgets.QHBoxLayout()
        self.change_button = QtWidgets.QPushButton(tr("Change..."))
        self.change_button.clicked.connect(lambda: self.change(self.table.currentRow()))
        self.reset_button = QtWidgets.QPushButton(tr("Reset All Shortcuts"))
        self.reset_button.setObjectName("Fission180KeyboardResetAll")
        self.reset_button.clicked.connect(self.reset_all)
        buttons.addWidget(self.change_button)
        buttons.addStretch(1)
        buttons.addWidget(self.reset_button)
        layout_items.add_layout(layout, buttons)
        self.rows = []
        self.fill()

    def fill(self):
        try:
            self.rows = shortcut_rows()
        except Exception as exc:
            warn("keyboard page: %s" % exc)
            self.rows = []
        self.table.setRowCount(len(self.rows))
        for i, (label, key, command) in enumerate(self.rows):
            first = QtWidgets.QTableWidgetItem(label)
            first.setToolTip(command)
            self.table.setItem(i, 0, first)
            self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(key))
        self._filter(self.search.text())

    def row_of(self, label):
        for i, row in enumerate(self.rows):
            if row[0] == label:
                return i
        return -1

    def _filter(self, text):
        wanted, words = (text or "").strip().lower(), find_words.words(text)
        for i, (label, key, _command) in enumerate(self.rows):
            hide = not find_words.fits(words, label) and wanted != key.lower()
            self.table.setRowHidden(i, hide)

    def change(self, row):
        if row < 0 or row >= len(self.rows):
            return None
        from . import command_options

        label, _key, command = self.rows[row]
        dialog = command_options.change_shortcut(label, command)
        if dialog is not None:
            dialog.finished.connect(lambda _r: self.fill())
        return dialog

    def reset_all(self):
        try:
            answer = QtWidgets.QMessageBox.question(
                self,
                tr("Reset All Shortcuts"),
                tr("Give every command its default key back?"),
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.No,
            )
            if answer != QtWidgets.QMessageBox.Yes:
                return False
            from . import command_options, shortcuts_core

            command_options.save_overrides(shortcuts_core.reset_all())
            log("every shortcut reset to its default")
            self.fill()
            return True
        except Exception as exc:
            warn("reset shortcuts: %s" % exc)
            return False


# -- the window ---------------------------------------------------------------------------------
def _not_yet(why):
    return tjoin(" ", [why, tr("(Not available in Fission 180 yet.)")])


class PreferencesDialog(QtWidgets.QDialog):
    last = None

    def __init__(self, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        PreferencesDialog.last = self
        self.setObjectName("Fission180Preferences")
        self.setWindowTitle(tr("Preferences"))
        self.setWindowIcon(ui_icon("tl_settings"))
        self.resize(780, 560)
        # The pages scroll; their background stays the window's (a light scroll area put
        # Fission 180's light text on white).
        self.setStyleSheet(
            "#Fission180Preferences QScrollArea, #Fission180Preferences QScrollArea > QWidget, "
            "#Fission180Preferences QScrollArea > QWidget > QWidget { background: transparent; }"
        )
        self.widgets = {}  # key -> widget
        self.conditional = []  # (shown condition, label, widget): rows shown only sometimes
        self.page_index = {}
        self.restart_note = QtWidgets.QLabel("")
        self.restart_note.setObjectName("Fission180PreferencesNote")
        self.restart_note.setWordWrap(True)
        self.restart_note.setStyleSheet("color: #ffcc66;")

        outer = QtWidgets.QVBoxLayout(self)
        body = QtWidgets.QHBoxLayout()
        self.pages = QtWidgets.QTreeWidget()
        self.pages.setObjectName("Fission180PreferencesPages")
        self.pages.setHeaderHidden(True)
        self.pages.setFixedWidth(210)
        self.stack = QtWidgets.QStackedWidget()
        body.addWidget(self.pages)
        body.addWidget(self.stack, 1)
        layout_items.add_layout(outer, body, 1)
        outer.addWidget(self.restart_note)

        buttons = QtWidgets.QHBoxLayout()
        self.restore_button = QtWidgets.QPushButton(tr("Restore Defaults"))
        self.restore_button.setObjectName("Fission180PreferencesRestore")
        self.restore_button.clicked.connect(self._restore)
        buttons.addWidget(self.restore_button)
        buttons.addStretch(1)
        self.ok_button = QtWidgets.QPushButton(tr("OK"))
        self.ok_button.setObjectName("Fission180PreferencesOK")
        self.ok_button.setDefault(True)
        self.ok_button.clicked.connect(self.accept)
        self.cancel_button = QtWidgets.QPushButton(tr("Cancel"))
        self.cancel_button.setObjectName("Fission180PreferencesCancel")
        self.cancel_button.clicked.connect(self.reject)
        self.apply_button = QtWidgets.QPushButton(tr("Apply"))
        self.apply_button.setObjectName("Fission180PreferencesApply")
        self.apply_button.clicked.connect(self.apply)
        for button in (self.ok_button, self.cancel_button, self.apply_button):
            buttons.addWidget(button)
        layout_items.add_layout(outer, buttons)

        items = {}
        for pid, title, parent in core.pages():
            parent_item = items.get(parent)
            item = (
                QtWidgets.QTreeWidgetItem(parent_item, [title])
                if parent_item is not None
                else QtWidgets.QTreeWidgetItem(self.pages, [title])
            )
            item.setData(0, QtCore.Qt.UserRole, pid)
            items[pid] = item
            self.page_index[pid] = self.stack.addWidget(self._page(pid, title))
        self.pages.expandAll()
        self.pages.setFixedWidth(max(210, min(320, self.pages.sizeHintForColumn(0) + 12)))  # (longer words)
        self.pages.currentItemChanged.connect(self._page_changed)
        self.pages.setCurrentItem(items["general"])
        self.load()

    # -- building -------------------------------------------------------------------------
    def _page(self, pid, title):
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        inner = QtWidgets.QWidget()
        inner.setObjectName("Fission180PreferencesPage_" + pid)
        layout = QtWidgets.QVBoxLayout(inner)
        if pid != "neon":  # (the Neon Lights page has its own title)
            heading = QtWidgets.QLabel("<b>%s</b>" % title)
            layout.addWidget(heading)
        for group, opts in core.groups(pid):
            box = QtWidgets.QGroupBox(group)
            form = QtWidgets.QFormLayout(box)
            for opt in opts:
                widget = self._widget(opt)
                self.widgets[opt["key"]] = widget
                label = QtWidgets.QLabel(opt["label"] if opt["kind"] != "bool" else "")
                if not opt["available"]:
                    widget.setEnabled(False)
                    label.setEnabled(False)
                    tip = _not_yet(opt["why"])
                    widget.setToolTip(tip)
                    label.setToolTip(tip)
                elif opt["tip"]:
                    widget.setToolTip(opt["tip"])
                    label.setToolTip(opt["tip"])
                form.addRow(label, widget)
                if opt["key"] == "language":
                    self._language_state(form, widget)
                if opt.get("shown"):
                    self.conditional.append((opt["shown"], label, widget))
            layout.addWidget(box)
        if pid == "keyboard":
            self.keyboard = KeyboardPage(inner)
            layout.addWidget(self.keyboard, 1)
        if pid == "print":
            self.print_note = QtWidgets.QLabel(_slicers_text())
            self.print_note.setObjectName("Fission180PreferencesSlicers")
            self.print_note.setWordWrap(True)
            self.print_note.setStyleSheet("color: #c3cad4;")
            layout.addWidget(self.print_note)
        if pid == "neon":
            self.neon = None
            try:
                from . import neon_prefs_ui

                self.neon = neon_prefs_ui.NeonPage(self, inner)
                layout.addWidget(self.neon)
            except Exception as exc:
                warn("preferences: Neon Lights page: %s" % exc)
        if pid == "network":
            note = QtWidgets.QLabel(
                tr("Fission 180 sends nothing by itself except the update check: one request to "
                "GitHub that asks for the newest release (General > Updates switches it off). "
                "There is no account and no data collection. Besides that, only the Add-on "
                "Manager goes online, with these settings.")
            )
            note.setWordWrap(True)
            note.setStyleSheet("color: #c3cad4;")
            layout.addWidget(note)
        layout.addStretch(1)
        scroll.setWidget(inner)
        wide_lists.whole(scroll, 760)
        return scroll

    def _language_state(self, form, box):
        try:
            from . import language_ui

            self.language_state = language_ui.StateRow(box)
            form.addRow("", self.language_state)
        except Exception as exc:
            warn("preferences: language: %s" % exc)

    def _widget(self, opt):
        kind = opt["kind"]
        name = "Fission180Pref_" + opt["key"]
        if kind == "bool":
            widget = QtWidgets.QCheckBox(opt["label"])
        elif kind == "int":
            widget = WholeBox()
            widget.setRange(
                opt["minimum"] if opt["minimum"] is not None else -(10**6),
                opt["maximum"] if opt["maximum"] is not None else 10**6,
            )
            if opt["suffix"]:
                widget.setSuffix(opt["suffix"])
            widget.setKeyboardTracking(False)
        elif kind == "choice":
            widget = QtWidgets.QComboBox()
            wide_lists.narrow(widget)
            for val, label, available, why in self._choices(opt):
                widget.addItem(label, val)
                if not available:
                    index = widget.count() - 1
                    model_item = widget.model().item(index)
                    if model_item is not None:
                        model_item.setEnabled(False)
                        model_item.setToolTip(_not_yet(why))
                    widget.setItemData(index, shown(_not_yet(why)), QtCore.Qt.ToolTipRole)
        elif kind in ("folder", "file"):
            widget = QtWidgets.QWidget()
            row = QtWidgets.QHBoxLayout(widget)
            row.setContentsMargins(0, 0, 0, 0)
            field = QtWidgets.QLineEdit()
            field.setObjectName(name + "_field")
            button = QtWidgets.QToolButton()
            button.setText("...")
            button.clicked.connect(lambda _=False, o=opt, f=field: self._browse(o, f))
            row.addWidget(field, 1)
            row.addWidget(button)
            widget.field = field
        else:
            widget = QtWidgets.QLineEdit()
        widget.setObjectName(name)
        return widget

    def _choices(self, opt):
        if opt["key"] == "language":
            from . import language_choice

            return [(c, name, True, "") for c, name in core.languages(language_choice.of_system())]
        if opt["key"] == "default_material":
            from . import material

            return [(e["key"], e["label"], True, "") for e in material.entries()]
        return opt["choices"]

    def _browse(self, opt, field):
        try:
            if opt["kind"] == "folder":
                path = QtWidgets.QFileDialog.getExistingDirectory(self, opt["label"], field.text())
            else:
                path, _f = QtWidgets.QFileDialog.getOpenFileName(self, opt["label"], field.text())
            if path:
                field.setText(path)
        except Exception as exc:
            warn("preferences: %s" % exc)

    def _page_changed(self, current, _previous):
        try:
            if current is None:
                return
            pid = current.data(0, QtCore.Qt.UserRole)
            if pid in self.page_index:
                self.stack.setCurrentIndex(self.page_index[pid])
        except Exception as exc:
            warn("preferences: %s" % exc)

    def show_page(self, pid):
        for item in self.pages.findItems("*", QtCore.Qt.MatchWildcard | QtCore.Qt.MatchRecursive):
            if item.data(0, QtCore.Qt.UserRole) == pid:
                self.pages.setCurrentItem(item)
                return True
        return False

    def current_page(self):
        item = self.pages.currentItem()
        return item.data(0, QtCore.Qt.UserRole) if item is not None else None

    # -- values ---------------------------------------------------------------------------
    def set_widget(self, key, val):
        widget = self.widgets[key]
        opt = core.option(key)
        kind = opt["kind"]
        if kind == "bool":
            widget.setChecked(bool(val))
        elif kind == "int":
            widget.setValue(int(val if val is not None else 0))
        elif kind == "choice":
            index = widget.findData(val)
            if index < 0 and val is not None:
                index = widget.findText(str(val))
            if index < 0 and val is not None and val != "":
                # A value the list does not have (a language FreeCAD names differently): shown
                # as it is, so OK never changes it by accident.
                widget.insertItem(0, str(val), val)
                index = 0
            if index >= 0:
                widget.setCurrentIndex(index)
        elif kind in ("folder", "file"):
            widget.field.setText(str(val or ""))
        else:
            widget.setText(str(val or ""))

    def get_widget(self, key):
        widget = self.widgets[key]
        kind = core.option(key)["kind"]
        if kind == "bool":
            return widget.isChecked()
        if kind == "int":
            return int(widget.value())
        if kind == "choice":
            return widget.currentData()
        if kind in ("folder", "file"):
            return widget.field.text().strip()
        return widget.text().strip()

    def load(self):
        for condition, label, widget in getattr(self, "conditional", []):
            visible = _shown(condition)
            label.setVisible(visible)
            widget.setVisible(visible)
        self.loaded = {}
        for opt in core.options():
            key = opt["key"]
            try:
                val = value(key)
            except Exception as exc:
                warn("preferences: %s: %s" % (key, exc))
                val = opt["default"]
            self.loaded[key] = val
            try:
                self.set_widget(key, val)
            except Exception as exc:
                warn("preferences: %s: %s" % (key, exc))
        self.restart_note.setText("")
        self.restored = False

    def values(self):
        found = {}
        for opt in core.options():
            if opt["store"] is None or not opt["available"]:
                continue
            try:
                found[opt["key"]] = self.get_widget(opt["key"])
            except Exception as exc:
                warn("preferences: %s: %s" % (opt["key"], exc))
        return found

    # -- buttons --------------------------------------------------------------------------
    def apply(self):
        try:
            values = self.values()
            changed = {k: v for k, v in values.items() if v != self.loaded.get(k)}
            remove = []
            if self.restored:  # FreeCAD's own defaults: their parameters removed again
                for key, val in values.items():
                    opt = core.option(key)
                    if opt["default"] is None and val == _fallback_default(opt):
                        remove.append(key)
            restart = save(changed, remove)
            self._neon("commit")
            self.load()
            if restart:
                self.restart_note.setText(_restart_text(restart))
            return True
        except core.PrefError as exc:
            self.restart_note.setText("⚠ %s" % str(exc))
            return False
        except Exception as exc:
            warn("preferences: %s" % exc)
            self.restart_note.setText("⚠ %s" % str(exc))
            return False

    def _restore(self):
        """Fusion's Restore Defaults: every option of every page to its default (OK or Apply
        keeps them, Cancel does not)."""
        for opt in core.options():
            if opt["store"] is None:
                continue
            try:
                default = opt["default"]
                if default is None:
                    default = _fallback_default(opt)
                self.set_widget(opt["key"], default)
            except Exception as exc:
                warn("preferences: %s: %s" % (opt["key"], exc))
        self.restored = True
        self.restart_note.setText(tr("Defaults shown: OK or Apply keeps them."))

    def accept(self):
        if self.apply():
            again = self.restart_note.text()
            super().accept()
            if again:  # (the window that says so is gone)
                commands.tell(again)

    def reject(self):
        self._neon("revert")  # (the Neon Lights page shows its changes at once)
        super().reject()

    def _neon(self, action):
        page = getattr(self, "neon", None)
        if page is None:
            return
        try:
            getattr(page, action)()
            page.sync()
        except Exception as exc:
            warn("preferences: Neon Lights page: %s" % exc)


def _restart_text(keys):
    """What to restart for. A new language says it in its own words too: whoever chose it may not read the old one."""
    lines = []
    others = [core.option(k)["label"] for k in keys if k != "language"]
    if others:
        lines.append(tr("Restart Fission 180 to see the new {options}.", options=tjoin(", ", others)))
    if "language" in keys:
        from . import language_choice, language_ui

        lines.append(language_ui.restart_text(language_choice.now()))
    return tjoin("\n", [line for line in lines if line])


def _fallback_default(opt):
    """The value a None default shows (FreeCAD's own default)."""
    key = opt["key"]
    if key in FALLBACK:
        return FALLBACK[key]
    if key == "project_folder":
        from . import versions_ui

        return versions_ui.default_project_folder()
    if key == "scripts_folder":
        return App.getUserMacroDir(False)
    if key == "addins_folder":
        return os.path.join(App.getUserAppDataDir(), "Fission180", "AddIns")
    return ""


def refocus_main():
    """After a window closes: the main window active again and the 3D view gets the keys
    (without a window manager nothing else does it, and every shortcut was dead)."""
    try:
        from . import versions_ui

        versions_ui._refocus_main()
    except Exception as exc:
        warn("focus after a dialog: %s" % exc)


def show(page=None):
    dialog = _state.get("dialog")
    try:
        if dialog is not None and dialog.isVisible():
            dialog.raise_()
            dialog.activateWindow()
            if page:
                dialog.show_page(page)
            return dialog
    except RuntimeError:
        pass
    try:
        # The closed window before goes: it belongs to the main window, so each opening kept
        # one more window (and its Neon Lights page) alive.
        if dialog is not None and not dialog.isVisible():
            dialog.deleteLater()
    except RuntimeError:
        pass
    dialog = PreferencesDialog()
    _state["dialog"] = dialog
    dialog.finished.connect(lambda *_: QtCore.QTimer.singleShot(0, refocus_main))
    if page:
        dialog.show_page(page)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    return dialog


class PreferencesCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Preferences"),
            "ToolTip": tr("Fission 180's preferences: navigation, units of new designs, design "
            "history, materials, graphics, network (Fusion's Preferences window)"),
            "Pixmap": ui_icon_path("tl_settings"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        try:
            show()
        except Exception as exc:
            warn("Preferences: %s" % exc)
            commands.tell(tr("Preferences could not open: {error}", error=str(exc)))


COMMANDS = {"Fission180_Preferences": PreferencesCommand}
