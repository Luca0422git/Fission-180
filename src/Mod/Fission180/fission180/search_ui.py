"""Command search popup (press S). Type a few letters, Enter to run.

Fusion's shortcuts box: the commands pinned to it (Pin to Shortcuts, in a command's options on
the ribbon or a right-click on a row here) are icons in the box's top row, those of the
workspace shown (shortcut_pins): a click runs one (greyed with why when it cannot run now), its
tooltip names it, a right-click unpins it."""

import FreeCADGui as Gui

from . import log, search_core, search_words, warn
from .compat import QtCore, QtGui, QtWidgets
from .i18n import language, tfmt, tr
from .i18n_qt import menu_text

# PHONE HOOK, QUEST HOOK (fission180/quest_shell.py sets it to quest_shell_core.PHONE on a phone or
# tablet, flat mode, and to SEARCH on the Quest; None on a PC): what the device cannot do is not found
# (Simulation's, Manufacture's and Render's commands, Export DWG).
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
                        "place": tfmt("{tab} > {group}", tab=tab["title"], group=group["title"]),
                        "note": item.get("note") or "",
                        "words": search_words.for_command(resolved[0]),
                        "workspaces": {workspace} if workspace else set(),
                        "icon": item.get("icon") or "",
                    }
                    seen[key] = entry
                    out.append(entry)
    except Exception as exc:
        warn("search: menu entries: %s" % exc)
    return out


# Fusion's names for tools Fission 180 lists under another name: typing Fusion's finds them
# (book parity report: "Parts List" is TABLES > Table, the Spur Gear add-in is CREATE > Gear).
ALSO_CALLED = (
    (tr("Parts List"), "Fission180_DrawingTable"),
    (tr("Spur Gear"), "Fission180_Gear"),
    (tr("Add-Ins"), "Fission180_ScriptsAddIns"),
    (tr("Fit to View"), "Fission180_Fit"),
    (tr("New Design"), "Fission180_NewDesign"),
    (tr("Rotate (Move/Copy)"), "Fission180_SketchRotate"),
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
        if LEAVE_OUT is not None and LEAVE_OUT.left_out_command(name):
            continue
        if name in available and text.lower() not in listed:
            spaces, icon = set(), ""
            for entry in entries:
                if entry["name"] == name:
                    spaces |= entry.get("workspaces") or set()
                    icon = icon or entry.get("icon") or ""
            out.append(
                {
                    "name": name,
                    "text": text,
                    "shortcut": "",
                    "ribbon": True,
                    "workspaces": spaces,
                    "icon": icon,
                }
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
            text = menu_text(name, info.get("menuText") or name).replace("&", "")
            shortcut = info.get("shortcut") or ""
        except Exception:
            pass
        if name in ours:
            shortcut = ours[name]
        entry = {"name": name, "text": text, "shortcut": shortcut}
        words = search_words.for_command(name)
        if words:  # (a command that is in no ribbon tab too: "vibration" for Simulation Workspace)
            entry["words"] = words
        entries.append(entry)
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
    try:
        from . import simulation_ui

        facts["study"] = simulation_ui.active_kind()
    except Exception:
        pass
    return facts


REASON = QtCore.Qt.UserRole + 1  # a greyed row's reason (why it cannot run now)
BESIDE = QtCore.Qt.UserRole + 7  # its English name, when that is what was found and not the name shown
SHORTCUT_ICON = 24  # pixels: the pinned commands' icons in the box's top row


def icon_of(entry):
    """The icon of a search entry: its ribbon picture, else FreeCAD's command's own."""
    from . import ui_icon

    if entry.get("icon"):
        return ui_icon(entry["icon"])
    try:
        actions = Gui.Command.get(entry["name"]).getAction()
        for action in actions or []:
            if not action.icon().isNull():
                return action.icon()
    except Exception:
        pass
    return ui_icon("not_available")


class EnglishBeside(QtWidgets.QStyledItemDelegate):
    """In another language than English: a row found by its English name shows that name in grey behind its own."""

    def paint(self, painter, option, index):
        super().paint(painter, option, index)
        try:
            beside = index.data(BESIDE)
            if beside:
                self._english(painter, option, index, beside)
        except Exception as exc:
            warn("search: %s" % exc)

    def _english(self, painter, option, index, beside):
        row = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(row, index)
        style, metrics = row.widget.style(), QtGui.QFontMetrics(row.font)
        lines = str(index.data(QtCore.Qt.DisplayRole)).split("\n")
        room = style.subElementRect(QtWidgets.QStyle.SE_ItemViewItemText, row, row.widget)
        left = metrics.horizontalAdvance(lines[0]) + metrics.horizontalAdvance("    ")
        high = metrics.lineSpacing()
        place = QtCore.QRect(room.left() + left, room.center().y() - high * len(lines) // 2 + 1, room.width() - left, high)
        if place.width() < metrics.horizontalAdvance("MMM"):
            return
        place = style.visualRect(row.direction, room, place)
        side = QtCore.Qt.AlignRight if row.direction == QtCore.Qt.RightToLeft else QtCore.Qt.AlignLeft
        colour = QtGui.QColor(_disabled_color())
        if row.state & QtWidgets.QStyle.State_Selected:  # (grey on the marked row's colour was not to be read)
            colour = row.palette.color(QtGui.QPalette.HighlightedText)
            colour.setAlphaF(0.75)
        painter.save()
        painter.setFont(row.font)
        painter.setPen(colour)
        painter.drawText(
            place,
            side | QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignVCenter,
            metrics.elidedText(beside, QtCore.Qt.ElideRight, place.width()),
        )
        painter.restore()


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
        # Fusion's shortcuts: the pinned commands' icons, in the box's top row
        self._pins = QtWidgets.QWidget()
        self._pins.setObjectName("Fission180SearchShortcuts")
        row = QtWidgets.QHBoxLayout(self._pins)
        row.setContentsMargins(0, 0, 0, 4)
        row.setSpacing(2)
        row.addStretch(1)
        self._pin_row = row
        layout.addWidget(self._pins)
        self._edit = QtWidgets.QLineEdit()
        self._edit.setPlaceholderText(tr("Search commands..."))
        self._list = QtWidgets.QListWidget()
        self._list.setMinimumHeight(300)
        if language() != "en":
            self._beside = EnglishBeside(self._list)
            self._list.setItemDelegate(self._beside)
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
        # a right-click on a row: Pin to Shortcuts / Unpin from Shortcuts (shortcut_pins)
        self._list.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._row_menu)
        self._options = None
        self._fill_pins()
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

    def shortcuts(self):
        """The entries pinned to this workspace's box (shortcut_pins), in pin order."""
        from . import shortcut_pins

        return shortcut_pins.entries(shortcut_pins.load(), self.workspace, self._entries)

    def shortcut_buttons(self):
        """The icons of the top row, left to right (for the tests)."""
        found = self._pins.findChildren(QtWidgets.QToolButton)
        return sorted([b for b in found if not b.isHidden()], key=lambda b: b.x())

    def _fill_pins(self):
        """One icon per command pinned to this workspace's box; none: the row is hidden."""
        for old in self._pins.findChildren(QtWidgets.QToolButton):
            old.hide()
            old.setParent(None)
            old.deleteLater()
        pinned = self.shortcuts()
        for k, entry in enumerate(pinned):
            reason = self.why_not(entry)
            button = QtWidgets.QToolButton(self._pins)
            button.setObjectName("Fission180SearchShortcut_%s" % entry["name"])
            button.setAutoRaise(True)
            icon = icon_of(entry)
            if reason:  # greyed, as Fusion greys what cannot run; a click says why
                size = QtCore.QSize(SHORTCUT_ICON, SHORTCUT_ICON)
                icon = QtGui.QIcon(icon.pixmap(size, QtGui.QIcon.Disabled))
            button.setIcon(icon)
            button.setIconSize(QtCore.QSize(SHORTCUT_ICON, SHORTCUT_ICON))
            words = entry["text"] + ("    [%s]" % entry["shortcut"] if entry["shortcut"] else "")
            button.setToolTip(words + ("\n" + reason if reason else ""))
            button.setProperty("command", entry["name"])
            button.setProperty("reason", reason or "")
            button.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            button.clicked.connect(lambda _c=False, e=entry, r=reason: self._run_pin(e, r))
            button.customContextMenuRequested.connect(
                lambda pos, b=button, e=entry: self._pin_menu(b, e, pos)
            )
            self._pin_row.insertWidget(k, button)
        self._pins.setVisible(bool(pinned))

    def _run_pin(self, entry, reason):
        try:
            if reason:
                self.refuse(entry["text"], reason)
                return
            self.close()
            name, label = entry["name"], entry["text"]
            QtCore.QTimer.singleShot(0, lambda: _run(name, label))
        except Exception as exc:
            warn("search: %s" % exc)

    def _pin_menu(self, button, entry, pos):
        """A right-click on a pinned icon: Unpin from Shortcuts."""
        try:
            from . import shortcut_pins

            menu = QtWidgets.QMenu(self)
            menu.setObjectName("Fission180SearchOptions")
            name, label = entry["name"], entry["text"]
            menu.addAction(shortcut_pins.UNPIN).triggered.connect(
                lambda: self.set_pinned(name, False, label)
            )
            self._options = menu  # (kept while it shows)
            menu.popup(button.mapToGlobal(pos))
        except Exception as exc:
            warn("search: %s" % exc)

    def _fill(self, query):
        self._list.clear()
        self._rows = []  # the rows' (name, why it cannot run) with their translations: an item's data loses them
        self._note.hide()
        self._dim = None
        for entry in search_core.places(search_core.rank(query, self._entries)):
            self._add_row(entry)
        self._step(1, -1)

    def _add_row(self, entry):
        label = entry["text"]
        if entry["shortcut"]:
            label += "    [%s]" % entry["shortcut"]
        if entry.get("where"):
            label += "    (%s)" % entry["where"]
        reason = self.why_not(entry)
        if reason:
            label += "\n      " + reason  # greyed, with why (Fusion greys what cannot run)
        item = QtWidgets.QListWidgetItem(label)
        item.setData(QtCore.Qt.UserRole, entry["name"])
        item.setData(REASON, reason or "")
        item.setData(BESIDE, entry.get("beside") or "")
        item.setToolTip(reason or entry["name"])
        if reason:
            if self._dim is None:
                self._dim = QtGui.QBrush(QtGui.QColor(_disabled_color()))
            item.setForeground(self._dim)
        self._list.addItem(item)
        if reason and language() != "en":  # (letters from a higher font, Arabic: the second line found no room)
            size = self._list.sizeHintForIndex(self._list.indexFromItem(item))
            item.setSizeHint(size + QtCore.QSize(0, 6))
        self._rows.append((entry["text"], reason))

    def _step(self, delta, row=None):
        """Make the next row that runs a command the current one, `delta` rows on from `row`
        (the current row when None)."""
        row = self._list.currentRow() if row is None else row
        k = row + delta
        while 0 <= k < self._list.count():
            if self._list.item(k).data(QtCore.Qt.UserRole):
                self._list.setCurrentRow(k)
                return
            k += delta

    # -- Pin to Shortcuts ----------------------------------------------------------------------
    def _row_menu(self, pos):
        """A right-click on a row: Pin to Shortcuts, or Unpin from Shortcuts when pinned."""
        try:
            from . import shortcut_pins

            item = self._list.itemAt(pos)
            name = item.data(QtCore.Qt.UserRole) if item is not None else None
            if not name:
                return
            label = item.text().split("\n")[0].split("    [")[0]
            text, on = shortcut_pins.option(shortcut_pins.load(), self.workspace, name)
            menu = QtWidgets.QMenu(self)
            menu.setObjectName("Fission180SearchOptions")
            menu.addAction(text).triggered.connect(lambda: self.set_pinned(name, on, label))
            self._options = menu  # (kept while it shows)
            menu.popup(self._list.viewport().mapToGlobal(pos))
        except Exception as exc:
            warn("search: %s" % exc)

    def set_pinned(self, name, on, label=""):
        """Pin `name` to this workspace's box (on) or unpin it; the list shows it at once."""
        try:
            from . import shortcut_pins

            store = shortcut_pins.load()
            if on:
                store = shortcut_pins.pin(store, self.workspace, name)
            else:
                store = shortcut_pins.unpin(store, self.workspace, name)
            shortcut_pins.save(store)
            log(
                "search: %s %s %s shortcuts"
                % (label or name, "pinned to" if on else "unpinned from", self.workspace)
            )
            self._fill_pins()
            self._edit.setFocus()
        except Exception as exc:
            warn("search: %s" % exc)

    def eventFilter(self, obj, event):
        try:
            if obj is self._edit and event.type() == QtCore.QEvent.KeyPress:
                key = event.key()
                row = self._list.currentRow()
                if key == QtCore.Qt.Key_Down:
                    self._step(1, row)
                    return True
                if key == QtCore.Qt.Key_Up:
                    self._step(-1, row)
                    return True
                if key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                    item = self._list.currentItem()
                    if item is not None:
                        from . import preview

                        preview.enter_started_a_command()
                        self._run_item(item)
                    return True
        except Exception as exc:
            warn("search: %s" % exc)
        return super().eventFilter(obj, event)

    def _run_item(self, item):
        try:
            name = item.data(QtCore.Qt.UserRole)
            if not name:
                return
            label, reason = self._rows[self._list.row(item)]  # (read now: the row goes with the closed popup)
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
        text = tr("{command} cannot run now. {reason}", command=label.strip(), reason=reason)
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
