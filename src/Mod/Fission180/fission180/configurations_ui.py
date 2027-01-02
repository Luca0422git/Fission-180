# SPDX-License-Identifier: LGPL-2.1-or-later
"""CONFIGURE panel: Create Configured Design, Configuration Table (gap G-66). The work is done
in configurations.py; this is the window. How Fusion does it, with the sources:
docs/fission180/dev/hunt-reports/configurations.md.

The table stays open beside the design (it holds no command and no undo step of its own):
every change in it is one undo step, done at once, and it follows what is changed elsewhere.
"""

import json
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import appearance, busy, commands, components, doc_epoch, layout_items, material
from . import configurations as conf
from . import configurations_core as core
from . import configurations_more as more
from . import configurations_repair, configurations_repair_ui
from . import configurations_rows_ui, configurations_series_ui, configurations_sheet_ui
from . import parameters_complete, shortcuts
from . import ui_icon, ui_icon_path, warn
from .compat import QtCore, QtGui, QtWidgets
from .parameters_ui import ERROR_STYLE
from .number_box import WholeBox
from .progress_window import ProgressWindow
from .find_words import fits
from .i18n import shown, tfmt, tjoin, tr, trn

ROW = QtCore.Qt.UserRole  # the row's id
COLUMN = QtCore.Qt.UserRole + 1  # the column's id ("" for the name)
VALUE = QtCore.Qt.UserRole + 2  # what the cell holds (its text may be a label)
CHOICES = QtCore.Qt.UserRole + 3  # [(value, label)] of a cell picked from a list
PLAIN = QtCore.Qt.UserRole + 4  # a text cell that is no size (a part number)
OFF_ALONG = tr("Off along")  # a step that is on by itself and off with one it stands on
ACTIVE_MARK = "●"
AHEAD_MS, AHEAD_S = 20, 0.015  # how often and how long the table looks at the steps ahead (_look_ahead)
_open = {"dialog": None, "configure": None, "select": None}


def _finish_open_command():
    """A command or sketch that is open is finished first: it holds an undo step."""
    if not commands.finish_open_dialog():
        commands.tell(tr("Finish the open command first (OK or Cancel in its panel)."))
        return False
    return True


# -- the cells ---------------------------------------------------------------------------------
class CellDelegate(QtWidgets.QStyledItemDelegate):
    """A list for a material, an appearance or a theme; a formula box that offers the
    parameters' names for a size; a plain box for a name."""

    def createEditor(self, parent, option, index):
        choices = index.data(CHOICES)
        if choices:
            combo = QtWidgets.QComboBox(parent)
            for value, label in choices:
                combo.addItem(label, value)
            combo.setMaxVisibleItems(16)
            combo.activated.connect(lambda *_: self._picked(combo))
            return combo
        editor = super().createEditor(parent, option, index)
        if index.data(PLAIN) is None and index.data(COLUMN) and isinstance(editor, QtWidgets.QLineEdit):
            parameters_complete.mark(editor)
        return editor

    def _picked(self, combo):
        self.commitData.emit(combo)
        self.closeEditor.emit(combo, QtWidgets.QAbstractItemDelegate.NoHint)

    def setEditorData(self, editor, index):
        if isinstance(editor, QtWidgets.QComboBox):
            editor.setCurrentIndex(max(0, editor.findData(index.data(VALUE))))
            return
        super().setEditorData(editor, index)

    def setModelData(self, editor, model, index):
        if isinstance(editor, QtWidgets.QComboBox):
            if editor.currentData() != index.data(VALUE):
                model.setData(index, editor.currentData(), VALUE)
            return
        super().setModelData(editor, model, index)


def _style(text):
    """A style sheet in the dark look's colours: theme gives it those of the look in use."""
    from . import theme

    return text.format(**theme.DARK)


# (beside the last title was a white bar; an unticked box was black on black)
# no-tr: begin
HEADER_STYLE = "QHeaderView {{ background: {chrome}; border: none; }}"
TICKS_STYLE = "QTreeView::indicator:unchecked {{ background: {check}; border: 1px solid {check_line}; }}"
# no-tr: end


class Grid(QtWidgets.QTableWidget):
    """The top table, or one theme table: a row per configuration (theme), a column per
    aspect."""

    def __init__(self, owner, theme_id=None):
        super().__init__(0, 0)
        self.owner = owner
        self.theme_id = theme_id
        self.setObjectName("Fission180ConfigurationTable" if theme_id is None else "Fission180ThemeTable")
        self.setItemDelegate(CellDelegate(self))
        self.verticalHeader().setVisible(False)
        self.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._cell_menu)
        header = self.horizontalHeader()
        header.setStretchLastSection(True)
        header.setStyleSheet(_style(HEADER_STYLE))
        header.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        header.customContextMenuRequested.connect(self._header_menu)
        # a column's title is dragged to its new place, a row by its name (Fusion moves both)
        header.setSectionsMovable(True)
        header.sectionMoved.connect(self._column_dragged)
        self.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
        self.setDragDropOverwriteMode(False)
        self.setDropIndicatorShown(True)
        self.itemChanged.connect(self._changed)
        self.cellClicked.connect(self._clicked)
        self._loading = False
        self.columns = []
        self.row_name = ""

    # the first column of the top table is the mark of the active configuration
    @property
    def lead(self):
        return 2 if self.theme_id is None else 1

    def fill(self, table):
        self._loading = True
        try:
            holder = table if self.theme_id is None else core.theme(table, self.theme_id)
            doc = self.owner.doc
            self.columns = [c["id"] for c in holder["columns"]]
            self._straighten()
            heads = [""] if self.theme_id is None else []
            heads.append(tr("Configuration") if self.theme_id is None else core.theme_name(holder))
            for column in holder["columns"]:
                heads.append(
                    core.theme_name(core.theme(table, column["theme"]))
                    if column["kind"] == core.THEME
                    else conf.column_label(doc, column)
                )
            self.setColumnCount(len(heads))
            self.setHorizontalHeaderLabels(heads)
            self.setRowCount(len(holder["rows"]))
            for r, item in enumerate(holder["rows"]):
                self._fill_row(table, holder, r, item)
            # (filled a second time, the last column kept its own width and a white bar stood
            # beside it: the stretch is only worked out when it is switched on)
            self.horizontalHeader().setStretchLastSection(False)
            self.resizeColumnsToContents()
            self.horizontalHeader().setStretchLastSection(True)
        finally:
            self._loading = False

    def _fill_row(self, table, holder, r, item):
        used = core.shown_by(table, item["id"], self.columns[0]) if self.columns else False
        self.row_name = item["name"]
        if self.theme_id is None:
            used = item["id"] == table["active"]
            mark = self._cell(r, 0, ACTIVE_MARK if used else "", item["id"], None, edit=False)
            mark.setTextAlignment(QtCore.Qt.AlignCenter)
            mark.setToolTip(tr("The active configuration") if used else tr("Click to make it active"))
        name = self._cell(r, self.lead - 1, item["name"], item["id"], "")
        if used:
            font = name.font()
            font.setBold(True)
            name.setFont(font)
        why = self.owner.marks.get(item["id"])
        if why:
            name.setIcon(configurations_rows_ui.warning_icon(self))
            name.setToolTip(why)
        for c, column in enumerate(holder["columns"]):
            value = item["cells"].get(column["id"])
            if column["kind"] == core.THEME:
                rows = core.theme(table, column["theme"])["rows"]
                choices = [(t["id"], t["name"]) for t in rows]
                text = dict(choices).get(value, "")
            else:
                try:
                    choices = self.owner.choices(column)
                except ValueError as exc:  # (an inserted part's design is not found)
                    choices = None
                    self.owner.say(str(exc))
                text = conf.value_words(self.owner.doc, column, value)
            switch = column["kind"] in core.SWITCHES
            cell = self._cell(r, self.lead + c, text, item["id"], column["id"], edit=not switch)
            cell.setData(VALUE, value)
            if column["kind"] in ("property", "text"):
                cell.setData(PLAIN, True)
            if choices:
                if value is not None and all(value != v for v, _words in choices):
                    # (not in the list: the editor showed the first entry, and leaving it took it)
                    choices = [(value, text)] + list(choices)
                # (Qt keeps plain texts only: these are for the list alone, their values are compared)
                cell.setData(CHOICES, [(v, shown(words)) for v, words in choices])
                cell.setToolTip(tr("{configuration}\nDouble-click to pick another one", configuration=item["name"]))
            if switch:
                cell.setToolTip(tr("{configuration}\nClick to change it", configuration=item["name"]))
                by = self.owner.along.get(item["id"], {}).get(column["id"])
                if by and self.theme_id is None:
                    cell.setText(OFF_ALONG)
                    cell.setToolTip(
                        tr(
                            "{configuration}\nOff here because {step} is suppressed. Its own cell says Unsuppressed, so it "
                            "comes back with that one.\nClick to suppress it on its own",
                            configuration=item["name"],
                            step=by,
                        )
                    )

    def _cell(self, r, c, text, row_id, column_id, edit=True):
        cell = QtWidgets.QTableWidgetItem(str(text))
        cell.setData(ROW, row_id)
        cell.setData(COLUMN, column_id)
        if column_id != "" or self.theme_id is not None:
            cell.setFlags(cell.flags() & ~QtCore.Qt.ItemIsDragEnabled)
        if not edit:
            cell.setFlags(cell.flags() & ~QtCore.Qt.ItemIsEditable)
        if column_id:  # (which row this is, once the names are scrolled away)
            cell.setToolTip(self.row_name)
        self.setItem(r, c, cell)
        return cell

    def cell_of(self, row_id, column_id=""):
        """The item of a cell ("" the name), or None (for the tests and Rename)."""
        for r in range(self.rowCount()):
            for c in range(self.columnCount()):
                item = self.item(r, c)
                if item is not None and item.data(ROW) == row_id and item.data(COLUMN) == column_id:
                    return item
        return None

    def rows_selected(self):
        found = []
        for index in self.selectedIndexes():
            row_id = index.data(ROW)
            if row_id and row_id not in found:
                found.append(row_id)
        return found

    # -- dragging ------------------------------------------------------------------------------
    def _straighten(self):
        """The columns drawn in the order they are filled in (a drag moves only the drawing)."""
        header = self.horizontalHeader()
        for i in range(header.count()):
            now = header.visualIndex(i)
            if now != i:
                header.moveSection(now, i)

    def _column_dragged(self, logical, _old, new):
        if self._loading:
            return
        if logical >= self.lead and logical - self.lead < len(self.columns):
            column_id, to = self.columns[logical - self.lead], new - self.lead
            self.owner.run(lambda: conf.move_column(self.owner.doc, column_id, to))
        else:
            self.owner.run(lambda: None)  # (the mark and the names stay in front)

    def dropEvent(self, event):
        """A row dropped between two others goes there (Qt's own move would only move cells)."""
        try:
            source = [i for i in self.selectedIndexes() if i.data(COLUMN) == ""]
            if event.source() is not self or not source or self.theme_id is not None:
                event.ignore()
                return
            row_id, came_from = source[0].data(ROW), source[0].row()
            point = event.position().toPoint()
            index = self.indexAt(point)
            to = index.row() if index.isValid() else self.rowCount()
            if index.isValid() and point.y() > self.visualRect(index).center().y():
                to += 1
            if to > came_from:
                to -= 1  # (counted without the row itself)
            event.setDropAction(QtCore.Qt.IgnoreAction)
            event.accept()
            if to != came_from:
                self.owner.run(lambda: conf.move_row(self.owner.doc, row_id, to))
        except Exception as exc:
            warn("configurations: the row could not be moved: %s" % exc)

    # -- changes -------------------------------------------------------------------------------
    def _changed(self, item):
        if self._loading:
            return
        row_id, column_id = item.data(ROW), item.data(COLUMN)
        doc = self.owner.doc
        if column_id == "":
            if self.theme_id is None:
                self.owner.run(lambda: conf.rename_row(doc, row_id, item.text()))
            else:
                self.owner.run(
                    lambda: conf.rename_theme_row(doc, self.theme_id, row_id, item.text())
                )
            return
        if column_id is None:
            return
        value = item.data(VALUE) if item.data(CHOICES) else item.text()
        self.owner.run(lambda: conf.set_cell(doc, row_id, column_id, value))

    def _clicked(self, r, c):
        item = self.item(r, c)
        if item is None:
            return
        row_id, column_id = item.data(ROW), item.data(COLUMN)
        if column_id is None:
            self.owner.activate(row_id)
            return
        if column_id and isinstance(item.data(VALUE), bool):
            value = not item.data(VALUE)
            self.owner.run(lambda: conf.set_cell(self.owner.doc, row_id, column_id, value))

    # -- menus ---------------------------------------------------------------------------------
    def _cell_menu(self, pos):
        item = self.itemAt(pos)
        if item is None:
            return
        if not item.isSelected():
            self.setCurrentItem(item)
        menu = self.row_menu(item.data(ROW), item.data(COLUMN))
        menu.popup(self.viewport().mapToGlobal(pos))

    def row_menu(self, row_id, column_id=None):
        """The right-click menu of a row: a configuration, or a theme of a theme table."""
        owner, doc = self.owner, self.owner.doc
        table = conf.load(doc)
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180ConfigurationRowMenu")
        menu.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        picked = self.rows_selected() or [row_id]
        if row_id not in picked:
            picked = [row_id]

        def add(text, fn, on=True, icon=None):
            action = menu.addAction(ui_icon(icon), text) if icon else menu.addAction(text)
            action.setEnabled(bool(on))
            action.triggered.connect(lambda *_: QtCore.QTimer.singleShot(0, fn))

        one = len(picked) == 1
        if self.theme_id is not None:
            theme = self.theme_id
            add(tr("Rename"), lambda: self.edit_name(row_id))
            add(tr("Duplicate"), lambda: owner.run(lambda: conf.add_theme_row(doc, theme, row_id)))
            add(
                tr("Delete"),
                lambda: owner.run(lambda: conf.delete_theme_row(doc, theme, row_id)),
                icon="delete",
            )
            return menu
        ids = [r["id"] for r in table["rows"]]
        at = ids.index(row_id)
        add(tr("Activate"), lambda: owner.activate(row_id), one and row_id != table["active"])
        menu.addSeparator()
        add(tr("Rename"), lambda: self.edit_name(row_id), one)
        add(tr("Duplicate"), lambda: owner.run(lambda: conf.copy_rows(doc, picked)))
        add(tr("Move Up"), lambda: owner.run(lambda: conf.move_row(doc, row_id, at - 1)), one and at > 1)
        add(
            tr("Move Down"),
            lambda: owner.run(lambda: conf.move_row(doc, row_id, at + 1)),
            one and 0 < at < len(ids) - 1,
        )
        menu.addSeparator()
        add(
            tr("Delete"),
            lambda: owner.run(lambda: conf.delete_rows(doc, picked)),
            ids[0] not in picked,
            "delete",
        )
        return menu

    def edit_name(self, row_id):
        item = self.cell_of(row_id)
        if item is not None:
            self.setCurrentItem(item)
            self.editItem(item)

    def _header_menu(self, pos):
        header = self.horizontalHeader()
        at = header.logicalIndexAt(pos)
        if at < self.lead - 1:
            return
        menu = self.name_menu() if at < self.lead else self.column_menu(self.columns[at - self.lead])
        if menu is not None:
            menu.popup(header.mapToGlobal(pos))

    def name_menu(self):
        if self.theme_id is None:
            return None
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180ConfigurationColumnMenu")
        menu.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        rename = menu.addAction(tr("Rename Theme Table..."))
        rename.triggered.connect(
            lambda *_: QtCore.QTimer.singleShot(0, lambda: self.owner.rename_theme(self.theme_id))
        )
        return menu

    def column_menu(self, column_id):
        """The right-click menu of a column's header."""
        owner, doc = self.owner, self.owner.doc
        table = conf.load(doc)
        holder, column = core.place_of(table, column_id)
        ids = [c["id"] for c in (holder or table)["columns"]]
        at = ids.index(column_id)
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180ConfigurationColumnMenu")
        menu.setAttribute(QtCore.Qt.WA_DeleteOnClose)

        def add(text, fn, on=True, to=menu, icon=None):
            action = to.addAction(ui_icon(icon), text) if icon else to.addAction(text)
            action.setEnabled(bool(on))
            action.triggered.connect(lambda *_: QtCore.QTimer.singleShot(0, fn))

        words = {
            "suppress": (tr("Suppress All"), tr("Unsuppress All")),
            "visible": (tr("Show All"), tr("Hide All")),
        }.get(column["kind"])
        if words:
            add(words[0], lambda: owner.run(lambda: conf.set_column(doc, column_id, "on")))
            add(words[1], lambda: owner.run(lambda: conf.set_column(doc, column_id, "off")))
            add(tr("Invert", about="switches of a column: on becomes off, off becomes on"), lambda: owner.run(lambda: conf.set_column(doc, column_id, "invert")))
            menu.addSeparator()
        add(tr("Move Left"), lambda: owner.run(lambda: conf.move_column(doc, column_id, at - 1)), at > 0)
        add(
            tr("Move Right"),
            lambda: owner.run(lambda: conf.move_column(doc, column_id, at + 1)),
            at < len(ids) - 1,
        )
        if column["kind"] == core.THEME:
            add(tr("Rename Theme Table..."), lambda: owner.rename_theme(column["theme"]))
        elif holder is None:
            picked = [i for i in self.columns_selected() if self._can_theme(table, i)]
            if column_id not in picked:
                picked = [column_id]
            to = menu.addMenu(tr("Move to Theme Table"))
            add(tr("New Theme Table"), lambda: owner.run(lambda: conf.make_theme(doc, picked)), to=to)
            for other in table["themes"]:
                if other["kind"] == core.CUSTOM:
                    add(
                        other["name"].replace("&", "&&"),
                        lambda t=other["id"]: owner.run(
                            lambda: conf.move_to_theme(doc, column_id, t)
                        ),
                        to=to,
                    )
        elif holder["kind"] == core.CUSTOM:
            add(tr("Move to Top Table"), lambda: owner.run(lambda: conf.move_to_top(doc, column_id)))
        menu.addSeparator()
        add(
            tr("Remove Column"),
            lambda: owner.run(lambda: conf.remove_column(doc, column_id)),
            icon="delete",
        )
        return menu

    def _can_theme(self, table, column_id):
        holder, column = core.place_of(table, column_id)
        return holder is None and column["kind"] != core.THEME

    def columns_selected(self):
        found = []
        for index in self.selectedIndexes():
            column_id = index.data(COLUMN)
            if column_id and column_id not in found:
                found.append(column_id)
        return found


# -- the window --------------------------------------------------------------------------------
class ConfigurationTable(QtWidgets.QDialog):
    def __init__(self, doc):
        super().__init__(Gui.getMainWindow())
        self.doc = doc
        self.doc_name = doc.Name
        self.setObjectName("Fission180ConfigurationDialog")
        self.setWindowTitle(tr("Configuration Table"))
        self.setWindowIcon(ui_icon("configuration_table"))
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.resize(900, 420)
        self._shown = None
        self.marks = {}  # {configuration's id: why it cannot be built} (Check All)
        self.along = {}
        self._gate = doc_epoch.Gate()
        self._choices = {}
        # (the table has the keyboard: the design's own Ctrl+Z and Ctrl+Y did nothing here)
        keys = shortcuts.current_map()
        for command in ("Std_Undo", "Std_Redo"):
            shortcut = QtGui.QShortcut(QtGui.QKeySequence(keys.get(command) or ""), self)
            shortcut.activated.connect(lambda name=command: self._step(name))
        layout = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QHBoxLayout()
        self.count = WholeBox()
        self.count.setObjectName("Fission180ConfigurationCount")
        self.count.setRange(1, 100)
        self.count.setToolTip(tr("How many configurations to add"))
        head.addWidget(self.count)
        self.add_button = self._button(
            head,
            tr("Add Configurations"),
            tr("New configurations at the bottom, each a copy of the active one"),
            lambda: self.run(lambda: conf.add_rows(self.doc, self.count.value())),
        )
        self.series_button = self._button(
            head,
            tr("Add Series..."),
            tr(
                "Many configurations in one go: a range of a size (50 to 200 in steps of 25), or every "
                "combination of two columns"
            ),
            lambda: configurations_series_ui.open_series(self),
        )
        self.configure_button = self._button(
            head,
            tr("Configure..."),
            tr(
                "Pick what differs between the configurations: parameters, sizes, suppressed "
                "features, what is shown, materials and appearances"
            ),
            lambda: open_configure(self.doc),
        )
        self.theme_button = self._button(
            head,
            tr("Create Theme Table"),
            tr(
                "Put the selected columns together into a table of their own: each configuration "
                "then picks one of its rows"
            ),
            self.make_theme,
        )
        self.sheet_button = self._button(
            head,
            tr("Spreadsheet"),
            tr("Write this table to a spreadsheet (XLSX, CSV), change it there and read it back"),
            lambda: None,
        )
        self.sheet_button.setMenu(configurations_sheet_ui.menu(self))
        self.check_button = self._button(
            head,
            tr("Check All"),
            tr(
                "Build every configuration aside, the design untouched: which ones have a step that "
                "fails, and the volume, mass and size of the others"
            ),
            lambda: configurations_rows_ui.open_check(self),
        )
        self.checker = None
        head.addStretch(1)
        self.export_button = self._button(
            head,
            tr("Export..."),
            tr("Write the configurations you tick to a file each (STEP, STL, 3MF, OBJ, USDZ)"),
            lambda: open_export(self.doc),
        )
        layout_items.add_layout(layout, head)
        self.top = Grid(self)
        layout.addWidget(self.top, 3)
        self.themes = QtWidgets.QTabWidget()
        self.themes.setObjectName("Fission180ThemeTables")
        layout.addWidget(self.themes, 2)
        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180ConfigurationMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(ERROR_STYLE)
        layout.addWidget(self.message)
        self.note = QtWidgets.QLabel("")
        self.note.setObjectName("Fission180ConfigurationNote")
        self.note.setWordWrap(True)
        self.note.setVisible(False)
        layout.addWidget(self.note)
        self.next = QtWidgets.QLabel("")
        self.next.setObjectName("Fission180ConfigurationNext")
        self.next.setWordWrap(True)
        layout.addWidget(self.next)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Close)
        for button in buttons.buttons():
            button.setAutoDefault(False)  # Enter in a cell ends the cell, not the window
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(400)
        self.timer.timeout.connect(self._follow)
        self.timer.start()
        self._ahead = None  # conf.look_ahead's, until it has seen every step
        self.ahead = QtCore.QTimer(self)
        self.ahead.setInterval(AHEAD_MS)
        self.ahead.timeout.connect(self._look_ahead)
        self.reload()

    def _step(self, command):
        """Undo or Redo pressed in the table: the design's."""
        try:
            Gui.runCommand(command, 0)
        except Exception as exc:
            warn("configurations: %s: %s" % (command, exc))

    def _button(self, row, text, tip, fn):
        button = QtWidgets.QPushButton(text)
        button.setObjectName("Fission180Configuration" + text.replace(" ", "").strip("."))
        button.setToolTip(tip)
        button.setAutoDefault(False)
        button.clicked.connect(lambda *_: fn())
        row.addWidget(button)
        return button

    # -- showing -------------------------------------------------------------------------------
    def _follow(self):
        """What is changed elsewhere (Change Parameters, an eye, Undo) shows here too."""
        try:
            if self.doc_name not in App.listDocuments():
                self.close()
                return
            key = doc_epoch.key()
            if self.editing() or doc_epoch.busy() or not self._gate.ready(key):
                return
            self._gate.done(key)
            self.reload()
        except Exception as exc:
            warn("configurations: the table did not follow the design: %s" % exc)

    def _look_ahead(self):
        """A click in front of a row has to know which steps have nothing solid left: that is looked at a few
        steps at a time while the person reads (six seconds of a big design's first click, 2026-12-29)."""
        try:
            if doc_epoch.busy() or QtWidgets.QApplication.mouseButtons() != QtCore.Qt.NoButton:
                return
            until = time.monotonic() + AHEAD_S
            for _step in self._ahead or ():
                if time.monotonic() > until:
                    return
        except Exception as exc:
            warn("configurations: looking at the steps ahead: %s" % exc)
        self._ahead = None
        self.ahead.stop()

    def editing(self):
        return any(
            g.state() == QtWidgets.QAbstractItemView.EditingState for g in [self.top] + self.grids()
        )

    def grids(self):
        return [self.themes.widget(i) for i in range(self.themes.count())]

    def reload(self, force=False):
        from .taskui import _doc_alive

        if not _doc_alive(self.doc):  # (the design closed: Check All, stopped by that, asks for this once more)
            self.close()
            return
        table = conf.load(self.doc)
        if table is None:  # (Undo took Create Configured Design back)
            self.close()
            return
        labels = [conf.column_label(self.doc, c) for _t, c in core.places(table)]
        shown = json.dumps([table, labels, self.doc.Label], sort_keys=True)
        if shown == self._shown and not force:
            return
        self._shown = shown
        self._choices = {}
        if len(table["rows"]) > 1:
            self._ahead = conf.look_ahead(self.doc)
            self.ahead.start()
        self.along = conf.off_along(self.doc, table)
        if conf.behind_words(table):
            self.say(conf.behind_words(table))
        self.setWindowTitle(tr("Configuration Table: {design}", design=self.doc.Label))
        self.marks = self.checker.marks() if self.checker is not None else {}
        self.top.fill(table)
        wanted = [t["id"] for t in table["themes"]]
        if [g.theme_id for g in self.grids()] != wanted:
            at = self.themes.currentWidget().theme_id if self.themes.count() else None
            for grid in self.grids():
                self.themes.removeTab(self.themes.indexOf(grid))
                grid.deleteLater()
            for theme in table["themes"]:
                self.themes.addTab(Grid(self, theme["id"]), "")
            if at in wanted:
                self.themes.setCurrentIndex(wanted.index(at))
        for i, theme in enumerate(table["themes"]):
            self.themes.setTabText(i, core.theme_name(theme).replace("&", "&&"))
            self.themes.widget(i).fill(table)
        self.themes.setVisible(bool(wanted))
        self.theme_button.setEnabled(any(c["kind"] != core.THEME for c in table["columns"]))
        self.series_button.setEnabled(bool(core.places(table)))
        if not table["columns"]:
            text = tr(
                "Each row is one variant of this design. Now press Configure... and tick what "
                "differs between them (a size, a step on or off, the material)."
            )
        elif len(table["rows"]) < 2:
            text = tr("Now press Add Configurations for a second variant, and type its values in its row.")
        else:
            text = tr("Click in front of a row to make the design that variant.")
        self.next.setText(text)

    def choices(self, column):
        """[(value, label)] of a cell picked from a list, or None."""
        kind = column["kind"]
        if kind == "insert":
            return conf.inserted_rows(self.doc.getObject(column["object"]))
        if kind in ("sheet_rule", "plastic_rule"):
            names = [(name, name) for name in conf.rule_names(self.doc, kind)]
            return ([("", tr("None", about="no column, rule, symmetry, tolerance or material condition"))] if kind == "plastic_rule" else []) + names
        if kind in more.KINDS:
            return more.choices(self.doc, column)
        if kind not in ("material", "appearance"):
            return None
        if kind not in self._choices:
            if kind == "material":
                found = [(row["key"], row["label"]) for row in material.available()]
            else:
                found = [("", tr("From its material"))]
                for look, _users in appearance.looks_in_design(self.doc):
                    if look["key"] != appearance.DEFAULT_KEY:
                        found.append((look["key"], look["label"]))
                have = {key for key, _label in found}
                found += [
                    (look["key"], look["label"])
                    for look in appearance.my_looks() + appearance.library()
                    if look["key"] not in have
                ]
            self._choices[kind] = found
        return self._choices[kind]

    # -- doing ---------------------------------------------------------------------------------
    def say(self, text):
        self.message.setText(("⚠ " + text) if text else "")
        self.tell("")

    def tell(self, text):
        """What was done, when the table itself does not show it."""
        self.note.setText(text)
        self.note.setVisible(bool(text))

    def run(self, change):
        """One change of the table; why not, in red. Returns what it returned."""
        result = None
        try:
            if not _finish_open_command():
                self.say(tr("Finish the open command first (OK or Cancel in its panel)."))
            else:
                # (a design of 40 steps takes seconds to become another configuration)
                QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                try:
                    with busy.doing(tr("Changing the configuration")):
                        result = change()
                finally:
                    QtWidgets.QApplication.restoreOverrideCursor()
                self.say("")
        except core.ConfigurationError as exc:
            self.say(str(exc))
        except Exception as exc:
            warn("configurations: %s" % exc)
            self.say(str(exc) or exc.__class__.__name__)
        # (a moment later: the cell that was typed in is still ending its editor)
        QtCore.QTimer.singleShot(0, lambda: self._reload_later())
        return result

    def _reload_later(self):
        try:
            self.reload(force=True)
        except Exception as exc:
            warn("configurations: %s" % exc)

    def activate(self, row_id):
        broken = self.run(lambda: conf.activate(self.doc, row_id))
        if broken:
            self.say(broken)

    def make_theme(self):
        table = conf.load(self.doc)
        picked = [i for i in self.top.columns_selected() if self.top._can_theme(table, i)]
        if not picked:
            self.say(tr("Select a cell in each column that goes into the theme table first."))
            return
        self.run(lambda: conf.make_theme(self.doc, picked))

    def rename_theme(self, theme_id):
        name = core.theme(conf.load(self.doc), theme_id)["name"]
        box = QtWidgets.QInputDialog(self)
        box.setObjectName("Fission180RenameThemeTable")
        box.setWindowTitle(tr("Rename Theme Table"))
        box.setLabelText(tr("Name"))
        box.setTextValue(name)
        box.textValueSelected.connect(
            lambda text: self.run(lambda: conf.rename_theme(self.doc, theme_id, text))
        )
        box.open()

    def done(self, result):
        """Every way out (Close, Esc, the window's cross, close()) comes here. (Not reject()
        calling close(): Qt's closeEvent calls reject(), took the close for refused, and the
        window stayed and kept FreeCAD from quitting.)"""
        self.timer.stop()
        self.ahead.stop()
        if self.checker is not None:
            self.checker.close()
        if _open["dialog"] is self:
            _open["dialog"] = None
        super().done(result)


# -- Configure: which aspects differ -----------------------------------------------------------
def _keys_back():
    """The main window has the keyboard again (Esc did nothing after a dialog of this closed, where the
    desktop does not see to it)."""
    from .simulation_dialogs import give_back_focus

    give_back_focus()


class ConfigureDialog(QtWidgets.QDialog):
    """A tick for each aspect that has a column. Opened from the table for the whole design,
    or by right-click > Configure for one step, body or component."""

    def __init__(self, doc, only=None):
        super().__init__(Gui.getMainWindow())
        self.finished.connect(lambda *_a: _keys_back())
        self.doc = doc
        self.setObjectName("Fission180ConfigureDialog")
        self.setWindowTitle(tr("Configure"))
        self.setWindowIcon(ui_icon("configure"))
        self.setModal(True)
        self.resize(420, 520)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(tr("Tick what differs between the configurations:")))
        self.filter = QtWidgets.QLineEdit()
        self.filter.setObjectName("Fission180ConfigureFilter")
        self.filter.setPlaceholderText(tr("Filter"))
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._filter)
        layout.addWidget(self.filter)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180ConfigureTree")
        self.tree.setHeaderHidden(True)
        self.tree.setStyleSheet(_style(TICKS_STYLE))
        layout.addWidget(self.tree, 1)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(ERROR_STYLE)
        layout.addWidget(self.message)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._fill(only)

    def _fill(self, only):
        have = {core.key_of(c): c["id"] for _t, c in core.places(conf.load(self.doc))}
        groups = {}
        for entry in conf.aspects(self.doc, only):
            aspect = entry["aspect"]
            group = groups.get(entry["group"])
            if group is None:
                group = groups[entry["group"]] = QtWidgets.QTreeWidgetItem(
                    self.tree, [entry["group"]]
                )
                group.setFlags(QtCore.Qt.ItemIsEnabled)
            text = entry["label"]
            if entry.get("now"):  # (two sizes of one sketch are told apart by their values)
                text += ": %s" % entry["now"]
            item = QtWidgets.QTreeWidgetItem(group, [text])
            column = have.get(core.key_of(aspect))
            item.setData(0, ROW, aspect)
            item.setData(0, COLUMN, column)
            item.setCheckState(0, QtCore.Qt.Checked if column else QtCore.Qt.Unchecked)
        if only is not None or len(groups) <= 6:
            self.tree.expandAll()
        else:
            self.tree.topLevelItem(0).setExpanded(True)
        if not groups:
            self.message.setText(tr("There is nothing here that can be configured."))

    def items(self):
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            for j in range(group.childCount()):
                yield group.child(j)

    def _filter(self, *_):
        typed = self.filter.text()
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            whole = fits(typed, group.text(0))
            any_shown = False
            for j in range(group.childCount()):
                show = whole or fits(typed, group.child(j).text(0))
                group.child(j).setHidden(not show)
                any_shown = any_shown or show
            group.setHidden(not any_shown)
            if typed.strip() and any_shown:
                group.setExpanded(True)

    def accept(self):
        try:
            wanted, unwanted = [], []
            for item in self.items():
                on = item.checkState(0) == QtCore.Qt.Checked
                column = item.data(0, COLUMN)
                if on and not column:
                    wanted.append(item.data(0, ROW))
                if column and not on:
                    unwanted.append(column)
            if wanted or unwanted:
                conf.configure(self.doc, wanted, unwanted)
        except Exception as exc:
            self.message.setText("⚠ " + str(exc))
            return
        super().accept()
        show_table(self.doc)


def open_configure(doc, only=None):
    """Configure for the whole design, or for the objects named in `only`."""
    try:
        if not _finish_open_command():
            return None
        if not conf.is_configured(doc):
            commands.tell(tr("Make the design a configured one first: CONFIGURE > Create Configured Design."))
            return None
        _open["configure"] = ConfigureDialog(doc, only)
        _open["configure"].open()
        return _open["configure"]
    except Exception as exc:
        warn("Configure failed to open: %s" % exc)
        return None


def configure_object(obj):
    """Right-click > Configure on a step, body or component."""
    if obj is not None:
        open_configure(obj.Document, {obj.Name})


def offers_configure(obj):
    """Whether the right-click menus show Configure: in a configured design (Fusion's
    highlighted features and objects), on what a column can be made for."""
    try:
        if obj is None or not conf.is_configured(obj.Document):
            return False
        from . import bodies, timeline_ops

        return (
            bodies.is_body(obj) or components.is_component(obj) or timeline_ops.can_suppress(obj)
        )
    except Exception:
        return False


# -- Select Configuration ----------------------------------------------------------------------
class SelectDialog(QtWidgets.QDialog):
    """Which configuration of a configured design: its table to read, with a search over the
    names and values (Fusion: "Search for a configuration name, key parameter value")."""

    def __init__(self, other, chosen, current=None, title=tr("Select Configuration"), many=False):
        super().__init__(Gui.getMainWindow())
        self.chosen = chosen
        self.many = many
        self.setObjectName("Fission180SelectConfiguration")
        self.finished.connect(lambda *_a: _keys_back())
        self.setWindowTitle(title)
        self.setWindowIcon(ui_icon("configuration_table"))
        self.setModal(True)
        self.resize(560, 340)
        layout = QtWidgets.QVBoxLayout(self)
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180SelectConfigurationSearch")
        self.search.setPlaceholderText(tr("Search names and values"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._search)
        layout.addWidget(self.search)
        self.list = QtWidgets.QTreeWidget()
        self.list.setObjectName("Fission180SelectConfigurationList")
        self.list.setRootIsDecorated(False)
        self.list.setStyleSheet(_style(TICKS_STYLE + " " + HEADER_STYLE))
        layout.addWidget(self.list, 1)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(ERROR_STYLE)
        layout.addWidget(self.message)
        self.buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        table = conf.load(other)
        columns = [c for _theme, c in core.places(table)]
        self.list.setHeaderLabels(
            [tr("Configuration")] + [conf.column_label(other, c) for c in columns]
        )
        current = current or table["active"]
        for item in table["rows"]:
            values = core.resolve(table, item["id"])
            words = [conf.value_words(other, c, values[c["id"]]) for c in columns]
            row = QtWidgets.QTreeWidgetItem(self.list, [item["name"]] + words)
            row.setData(0, ROW, item["id"])
            if many:
                row.setCheckState(0, QtCore.Qt.Checked)
            if item["id"] == current:
                self.list.setCurrentItem(row)
        for c in range(self.list.columnCount()):
            self.list.resizeColumnToContents(c)
        self.list.itemDoubleClicked.connect(lambda *_: None if many else self.accept())
        self.list.currentItemChanged.connect(lambda *_: self._state())
        self.list.itemChanged.connect(lambda *_: self._state())
        self._state()

    def rows(self):
        return [self.list.topLevelItem(i) for i in range(self.list.topLevelItemCount())]

    def _search(self, *_):
        typed = self.search.text()
        found = []
        for row in self.rows():
            row.setHidden(not fits(typed, *[row.text(c) for c in range(self.list.columnCount())]))
            if not row.isHidden():
                found.append(row)
        now = self.list.currentItem()
        if not self.many and found and (now is None or now.isHidden()):
            self.list.setCurrentItem(found[0])
        self._state()

    def picked(self):
        if self.many:
            return [r.data(0, ROW) for r in self.rows() if r.checkState(0) == QtCore.Qt.Checked]
        now = self.list.currentItem()
        return [now.data(0, ROW)] if now is not None and not now.isHidden() else []

    def _state(self):
        self.buttons.button(QtWidgets.QDialogButtonBox.Ok).setEnabled(bool(self.picked()))

    def accept(self):
        picked = self.picked()
        if not picked:
            return
        super().accept()
        # (a moment later: this window is closed before the next one opens)
        QtCore.QTimer.singleShot(0, lambda: self.chosen(picked if self.many else picked[0]))


class ExportConfigurationsDialog(SelectDialog):
    """A file for each ticked configuration, all of them ticked at first."""

    def __init__(self, doc):
        super().__init__(doc, None, title=tr("Export Configurations"), many=True)
        from . import configurations_export as ce
        from . import export, export_ui

        self.doc = doc
        self.setObjectName("Fission180ExportConfigurations")
        self.resize(560, 480)
        holder = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(holder)
        form.setContentsMargins(0, 0, 0, 0)
        self.type = QtWidgets.QComboBox()
        self.type.setObjectName("Fission180ExportConfigurationsType")
        self.type.addItems(ce.FORMATS)
        form.addRow(tr("Type"), self.type)
        self.unit = QtWidgets.QComboBox()
        self.unit.addItems(export.UNIT_NAMES)
        export_ui._start_at_design_unit(self.unit, doc)
        form.addRow(tr("Unit Type"), self.unit)
        self.level = QtWidgets.QComboBox()
        self.level.addItems([n for n in export.REFINEMENTS if n != "Custom"])
        self.level.setCurrentText(export.DEFAULT_REFINEMENT)
        form.addRow(tr("Refinement"), self.level)
        place = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(place)
        row.setContentsMargins(0, 0, 0, 0)
        self.folder = QtWidgets.QLineEdit(export_ui._home(doc))
        self.folder.setObjectName("Fission180ExportConfigurationsFolder")
        browse = QtWidgets.QPushButton(tr("Browse..."))
        browse.setAutoDefault(False)
        browse.clicked.connect(lambda *_: self._browse())
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        form.addRow(tr("Location"), place)
        self.note = QtWidgets.QLabel("")
        self.note.setWordWrap(True)
        form.addRow(self.note)
        self.layout().insertWidget(2, holder)
        self.type.currentIndexChanged.connect(lambda *_: self._state())
        self.folder.textChanged.connect(lambda *_: self._state())
        self._ready = True
        self._state()

    def _browse(self):
        from . import export_ui

        folder = export_ui._folder_dialog(tr("Export Configurations"), self.folder.text())
        if folder:
            self.folder.setText(folder)

    def _state(self):
        super()._state()
        if not getattr(self, "_ready", False):
            return
        from . import configurations_export as ce
        from . import export

        mesh = self.type.currentText() != "STEP"
        self.unit.setEnabled(export.format_entry(self.type.currentText())[2] not in ("step", "usdz"))
        self.level.setEnabled(mesh)
        old = []
        try:
            old = ce.replaced(self.doc, self.picked(), self.folder.text(), self.type.currentText())
        except Exception as exc:
            warn("Export Configurations: %s" % exc)
        self.note.setText(
            ""
            if not old
            else trn("{n} file there already will be replaced.", "{n} files there already will be replaced.", len(old))
        )

    def accept(self):
        from . import configurations_export as ce
        from . import export_ui

        self.message.setText("")
        picked = self.picked()
        window = ProgressWindow(
            tr("Making the configurations..."), name="Fission180ExportConfigurationsProgress", after_ms=500
        )

        def progress(at, count, name):
            window.tell(tr("{configuration} ({at} of {count})", configuration=name, at=at + 1, count=count))
            window.set(at / count)
            window.pump()
            return not window.cancelled()

        try:
            done = ce.export_configurations(
                self.doc,
                picked,
                self.folder.text().strip(),
                self.type.currentText(),
                level=self.level.currentText(),
                unit=self.unit.currentText(),
                progress=progress,
            )
        except Exception as exc:
            self.message.setText("⚠ " + str(exc))
            return
        finally:
            stopped = window.cancelled()
            window.close()
        if stopped:
            self._state()
            self.message.setText(
                tr(
                    "⚠ Stopped. Files written before that, in {folder}: {count}.",
                    folder=self.folder.text(),
                    count=len(done["files"]),
                )
                + ce.gaps_said(done["gaps"])
            )
            return
        if done["failed"]:
            self.message.setText(
                tr(
                    "⚠ Not exported: {configurations}",
                    configurations=tjoin(
                        "; ",
                        [
                            why if why.startswith(name) else tfmt("{name}: {why}", name=name, why=why)
                            for name, why in done["failed"]
                        ],
                    ),
                )
                + (("." + ce.gaps_said(done["gaps"])) if done["gaps"] else "")
            )
            self._state()
            return
        export_ui._remember_folder(self.folder.text())
        QtWidgets.QDialog.accept(self)
        commands.tell(
            trn(
                "{n} configuration exported to {folder}.",
                "{n} configurations exported to {folder}.",
                len(done["files"]),
                folder=self.folder.text(),
            )
            + ce.gaps_said(done["gaps"])
        )


def open_export(doc=None):
    doc = doc or App.ActiveDocument
    if not _finish_open_command():
        return None
    conf.need(doc)
    _open["select"] = ExportConfigurationsDialog(doc)
    _open["select"].open()
    return _open["select"]


def select_configuration(other, chosen, current=None, cancelled=None):
    """Select Configuration for the configured design `other`: chosen(row id) on OK."""
    dialog = _open["select"] = SelectDialog(other, chosen, current)
    if cancelled is not None:
        dialog.rejected.connect(lambda: QtCore.QTimer.singleShot(0, cancelled))
    dialog.open()
    return dialog


def switch_configuration(component):
    """Right-click a component that shows a configuration > Switch Configuration."""
    from . import design_insert

    try:
        if not _finish_open_command():
            return None
        now = design_insert.configuration_of(component)
        path = design_insert.source_path(component)
        if now is None:
            commands.tell(tr("{component} is not a configuration of another design.", component=component.Label))
            return None
        other = design_insert.whole_source(path)

        def switch(row_id):
            try:
                design_insert.switch_configuration(component, row_id)
            except ValueError as exc:
                commands.tell(str(exc))
            except Exception as exc:
                warn("Switch Configuration: %s" % exc)
                commands.tell(tr("The configuration could not be switched: {error}", error=str(exc)))

        if not conf.is_configured(other):
            commands.tell(tr("{design} has no configurations any more.", design=design_insert.design_name(path)))
            return None
        return select_configuration(other, switch, now[0])
    except ValueError as exc:
        commands.tell(str(exc))
    except Exception as exc:
        warn("Switch Configuration: %s" % exc)
        commands.tell(tr("The configurations could not be read: {error}", error=str(exc)))
    return None


def show_table(doc=None):
    doc = doc or App.ActiveDocument
    dialog = _open["dialog"]
    if dialog is not None and dialog.doc_name != doc.Name:
        dialog.close()
        dialog = None
    if dialog is None:
        dialog = _open["dialog"] = ConfigurationTable(doc)
    else:
        dialog.reload()
    dialog.show()
    dialog.raise_()
    return dialog


def current():
    """The open table's window, or None."""
    dialog = _open["dialog"]
    try:
        return dialog if dialog is not None and dialog.isVisible() else None
    except RuntimeError:
        _open["dialog"] = None
        return None


# -- the commands ------------------------------------------------------------------------------
class _Command:
    text = tip = icon = ""

    def GetResources(self):
        return {"MenuText": self.text, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self, *_):
        try:
            self.run(App.ActiveDocument)
        except core.ConfigurationError as exc:
            commands.tell(str(exc))
        except Exception as exc:
            warn("%s: %s" % (self.text, exc))
            commands.tell(tr("{command} did not work: {error}", command=self.text, error=str(exc)))


class CreateCommand(_Command):
    text = tr("Create Configured Design")
    tip = tr("Turn the design into one with several variants (configurations), kept in a table")
    icon = "configure"

    def run(self, doc):
        if not _finish_open_command():
            return
        if configurations_repair.is_damaged(doc):
            configurations_repair_ui.open_repair(doc)
            return
        if conf.is_configured(doc):
            show_table(doc)
            commands.tell(tr("This design is a configured one already: here is its table."))
            return
        conf.create(doc)
        show_table(doc)


class TableCommand(_Command):
    text = tr("Configuration Table")
    tip = tr("The variants of this design: a row for each, a column for what differs")
    icon = "configuration_table"

    def IsActive(self):
        doc = App.ActiveDocument
        return conf.is_configured(doc) or configurations_repair.is_damaged(doc)

    def run(self, doc):
        if configurations_repair.is_damaged(doc):
            configurations_repair_ui.open_repair(doc)
            return
        show_table(doc)


class ExportConfigurationsCommand(TableCommand):
    text = tr("Export Configurations")
    tip = tr("Write the configurations you tick, or all of them, to a file each")
    icon = "export"

    def run(self, doc):
        open_export(doc)


COMMANDS = {
    "Fission180_ExportConfigurations": ExportConfigurationsCommand,
    "Fission180_CreateConfiguredDesign": CreateCommand,
    "Fission180_ConfigurationTable": TableCommand,
}
