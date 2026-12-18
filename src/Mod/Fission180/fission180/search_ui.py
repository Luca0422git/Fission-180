"""Command search popup (press S). Type a few letters, Enter to run."""

import FreeCADGui as Gui

from . import log, search_core, warn
from .compat import QtCore, QtGui, QtWidgets

# PHONE HOOK (fission180/quest_shell.py sets it to quest_shell_core.PHONE on a phone or tablet,
# flat mode; None on a PC): what the phone cannot do is not found (Simulation's and Manufacture's
# commands, Export DWG).
LEAVE_OUT = None


def _fission180_keys():
    """{command: key} Fission 180 binds itself (the current map, after Change Keyboard Shortcut):
    FreeCAD's own shortcut of those commands is parked while Fission 180 is on."""
    try:
        from . import config, shortcuts

        keys = {}
        for name, key in shortcuts.current_map().items():
            keys[name] = key
            better = config.PREFERRED.get(name)
            if better:
                keys[better] = key
        return keys
    except Exception:
        return {}


def _ribbon_entries(available):
    """Fission 180's menu entries under the names its menus show (Fusion's: "Control Point
    Spline", not FreeCAD's "B-spline by control points"), each with the command it runs, its
    note (the ribbon's tooltip line) and the workspaces whose tabs list it."""
    from . import ribbon_config as cfg
    from .ribbon_ui import resolve

    out, seen = [], {}
    try:
        for tab in cfg.TABS:
            if LEAVE_OUT is not None and LEAVE_OUT.left_out_tab(tab["id"]):
                continue  # (a phone: PHONE HOOK)
            workspace = search_core.tab_workspace(tab["id"])
            for group in tab["groups"]:
                for item in cfg.iter_items(group["items"]):
                    if LEAVE_OUT is not None and LEAVE_OUT.left_out_entry(item):
                        continue
                    resolved = resolve(item.get("command"), available)
                    if resolved is None or resolved[0] == "__menu__" or resolved[1] is not None:
                        continue
                    key = (item["label"], resolved[0])
                    if key in seen:
                        if workspace:
                            seen[key]["workspaces"].add(workspace)
                        continue
                    entry = {
                        "name": resolved[0],
                        "text": item["label"],
                        "shortcut": item.get("key") or "",
                        "ribbon": True,
                        "note": item.get("note") or "",
                        "workspaces": {workspace} if workspace else set(),
                    }
                    seen[key] = entry
                    out.append(entry)
    except Exception as exc:
        warn("search: menu entries: %s" % exc)
    return out


# Fusion's names for tools Fission 180 lists under another name: typing Fusion's finds them
# (book parity report: "Parts List" is TABLES > Table, the Spur Gear add-in is CREATE > Gear).
ALSO_CALLED = (
    ("Parts List", "Fission180_DrawingTable"),
    ("Spur Gear", "Fission180_Gear"),
    ("Add-Ins", "Fission180_ScriptsAddIns"),
    ("Fit to View", "Fission180_Fit"),
    ("New Design", "Fission180_NewDesign"),
    ("Rotate (Move/Copy)", "Fission180_SketchRotate"),
)

# FreeCAD commands the search leaves out: Fission 180's own command (listed) does their job
# the Fusion way. FreeCAD's Rotate / Polar Transform snapped its angle only while Ctrl was held
# (known issue "Sketch Rotate still snaps with Ctrl"); Fusion turns sketch curves with
# Move/Copy (Rotate (Move/Copy) here) and copies them round a centre with Circular Pattern.
REPLACED = {"Sketcher_Rotate": "Fission180_SketchRotate"}


def _also_called(available, entries):
    """Fusion's names (ALSO_CALLED), in the workspaces whose menus list their command."""
    listed = {e["text"].lower() for e in entries}
    out = []
    for text, name in ALSO_CALLED:
        if name in available and text.lower() not in listed:
            spaces = set()
            for entry in entries:
                if entry["name"] == name:
                    spaces |= entry.get("workspaces") or set()
            out.append(
                {"name": name, "text": text, "shortcut": "", "ribbon": True, "workspaces": spaces}
            )
    return out


def _build_entries():
    available = set(Gui.listCommands())
    entries = _ribbon_entries(available)
    entries += _also_called(available, entries)
    ours = _fission180_keys()
    for name in Gui.listCommands():
        if LEAVE_OUT is not None and LEAVE_OUT.left_out_command(name):
            continue  # (a phone: PHONE HOOK)
        if REPLACED.get(name) in available:
            continue  # (Fission 180's own is listed)
        text, shortcut = name, ""
        try:
            info = Gui.Command.get(name).getInfo()
            text = (info.get("menuText") or name).replace("&", "")
            shortcut = info.get("shortcut") or ""
        except Exception:
            pass
        if name in ours:
            shortcut = ours[name]
        entries.append({"name": name, "text": text, "shortcut": shortcut})
    return entries


def current_workspace():
    """The workspace the window shows (design, drawing, simulation, manufacture, animation),
    from the ribbon's tabs shown."""
    try:
        from . import shell

        ribbon = shell.ribbon()
        if ribbon is None:
            return "design"
        shown = [tid for tid, button in ribbon.tab_buttons.items() if button.isVisibleTo(ribbon)]
        return search_core.shown_workspace(shown)
    except Exception as exc:
        warn("search: workspace: %s" % exc)
        return "design"


def _facts():
    """What the window shows, for the reasons of greyed rows (search_core.why_greyed)."""
    import FreeCAD as App

    facts = {"design": App.ActiveDocument is not None, "sketch": False, "results": False}
    try:
        from . import commands

        facts["sketch"] = commands._in_sketch()
    except Exception:
        pass
    try:
        from . import shell

        ribbon = shell.ribbon()
        button = ribbon.tab_buttons.get("sim_results") if ribbon is not None else None
        facts["results"] = bool(button is not None and button.isVisibleTo(ribbon))
    except Exception:
        pass
    return facts


REASON = QtCore.Qt.UserRole + 1  # a greyed row's reason (why it cannot run now)


class CommandSearchDialog(QtWidgets.QDialog):
    def __init__(self, parent=None):
        super().__init__(parent, QtCore.Qt.Popup)
        self.setObjectName("Fission180Search")  # (Neon Lights' rules: neon_qss_panels)
        self.setMinimumWidth(520)
        self.workspace = current_workspace()
        self._entries = search_core.for_workspace(_build_entries(), self.workspace)
        self._why = {}  # (command, note) -> None (it can run) or why not, once per popup
        self._facts = None

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        self._edit = QtWidgets.QLineEdit()
        self._edit.setPlaceholderText("Search commands...")
        self._list = QtWidgets.QListWidget()
        self._list.setMinimumHeight(300)
        # what a greyed row chosen anyway says (it does not run): never silence
        self._note = QtWidgets.QLabel()
        self._note.setObjectName("Fission180SearchNote")
        self._note.setWordWrap(True)
        self._note.hide()
        layout.addWidget(self._edit)
        layout.addWidget(self._list)
        layout.addWidget(self._note)

        self._edit.textChanged.connect(self._refresh)
        self._edit.installEventFilter(self)
        self._list.itemActivated.connect(self._run_item)
        self._list.itemClicked.connect(self._run_item)
        self._refresh("")

    def why_not(self, entry):
        """None when the entry's command can run now, else why not (plain words). As the
        ribbon: while a command or a sketch is open, a command that waits only for it is
        offered (running it ends that one first: commands.make_way_for)."""
        name = entry["name"]
        key = (name, entry.get("note", ""))
        if key in self._why:
            return self._why[key]
        from . import ribbon_ui

        reason = None
        try:
            if not ribbon_ui._command_running() and not ribbon_ui.is_active((name, None)):
                if self._facts is None:
                    self._facts = _facts()
                reason = search_core.why_greyed(name, entry.get("note", ""), self._facts)
        except Exception as exc:
            warn("search: %s: %s" % (name, exc))
        self._why[key] = reason
        return reason

    def _refresh(self, query):
        try:
            self._fill(query)
        except Exception as exc:
            warn("search: %s" % exc)

    def _fill(self, query):
        self._list.clear()
        self._note.hide()
        dim = None
        for entry in search_core.rank(query, self._entries):
            label = entry["text"]
            if entry["shortcut"]:
                label += "    [%s]" % entry["shortcut"]
            reason = self.why_not(entry)
            if reason:
                label += "\n      " + reason  # greyed, with why (Fusion greys what cannot run)
            item = QtWidgets.QListWidgetItem(label)
            item.setData(QtCore.Qt.UserRole, entry["name"])
            item.setData(REASON, reason or "")
            item.setToolTip(reason or entry["name"])
            if reason:
                if dim is None:
                    dim = QtGui.QBrush(QtGui.QColor(_disabled_color()))
                item.setForeground(dim)
            self._list.addItem(item)
        if self._list.count():
            self._list.setCurrentRow(0)

    def eventFilter(self, obj, event):
        try:
            if obj is self._edit and event.type() == QtCore.QEvent.KeyPress:
                key = event.key()
                row = self._list.currentRow()
                if key == QtCore.Qt.Key_Down:
                    self._list.setCurrentRow(min(row + 1, self._list.count() - 1))
                    return True
                if key == QtCore.Qt.Key_Up:
                    self._list.setCurrentRow(max(row - 1, 0))
                    return True
                if key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                    item = self._list.currentItem()
                    if item is not None:
                        self._run_item(item)
                    return True
        except Exception as exc:
            warn("search: %s" % exc)
        return super().eventFilter(obj, event)

    def _run_item(self, item):
        try:
            name = item.data(QtCore.Qt.UserRole)
            label = item.text().split("\n")[0]  # (read now: the row goes with the closed popup)
            reason = item.data(REASON)
            if reason:
                self.refuse(label, reason)
                return
            self.close()
            # (ribbon_ui.run records it, as the ribbon, the menus and the keys do: Repeat, and
            # the sketch knows which tool runs; a spline started here was lost on OK: Luca,
            # 2026-11-04) Run after the popup has closed so commands that open dialogs work;
            # the running tool ends first, as with the ribbon and the keys (ribbon_ui.run: it
            # stayed, or FreeCAD asked about the dialog already open)
            QtCore.QTimer.singleShot(0, lambda: _run(name, label))
        except Exception as exc:
            warn("search: %s" % exc)

    def refuse(self, label, reason):
        """A greyed row chosen anyway: it does not run, and the popup (and the status bar) say
        why, in plain words."""
        name = label.split("    [")[0].strip()
        text = "%s cannot run now. %s" % (name, reason)
        self._note.setText(text)
        self._note.show()
        log("search: %s" % text)
        try:
            Gui.getMainWindow().statusBar().showMessage(text, 8000)
        except Exception:
            pass


def _disabled_color():
    """The look's colour of greyed words (theme.py)."""
    try:
        from . import theme

        return theme.palette().get("disabled", "#7d8593")
    except Exception:
        return "#7d8593"


def _run(name, label):
    try:
        from . import ribbon_ui

        ribbon_ui.run((name, None), label)
    except Exception as exc:
        warn("search: %s" % exc)


def show():
    main = Gui.getMainWindow()
    dialog = CommandSearchDialog(main)
    geo = main.geometry()
    dialog.move(geo.center().x() - 260, geo.top() + 120)
    dialog.show()
    dialog._edit.setFocus()
