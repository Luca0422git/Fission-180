# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change Parameters dialog (Fusion: Modify > Change Parameters).

Top: Favorites (the starred parameters of both kinds), then the user parameters (Name, Unit,
Expression, Value, Comment) with "+ User Parameter" and Delete, then the model parameters:
every size in the design, grouped by step, in the design's units, editable in place; each
shows what it is (Parameter: Distance) and its name (Name: d7, model_names), which is
renamed by typing over it, as a user parameter's.
Expressions are written Fusion's way: parameter names bare (`width / 2 + wall`), a number
without a unit in the design's units (`Arm_Length + 5`), `;` between a function's arguments.
A name is renamed by typing over it (every formula follows); the star in front of a row
makes it a favourite.
Everything is one undo step; Cancel puts the design back as it was.
A value that would break a step (a feature that fails, a sketch whose constraints conflict, a
sketch length of 0 or less) is tried and put back, and the message names the step and the
dimension (parameters.change_checked). What cannot be done is said in red in the dialog,
never only in the log.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui

from . import in_pieces, in_pieces_ui
from . import log, parameters, parameters_complete, parameters_core as core, parameters_file, parameters_text
from . import preview
from . import ui_icon, ui_icon_path, warn
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items, mirror, wide_lists
from .find_words import fits
from .i18n import known_text, shown, tfmt, tjoin, tr, trn

USER_COLUMNS = [tr("Name"), tr("Unit"), tr("Expression"), tr("Value"), tr("Comment")]
MODEL_COLUMNS = [tr("Parameter"), tr("Name"), tr("Expression"), tr("Value")]
FAVORITE_COLUMNS = [
    tr("Name"),
    tr("Unit"),
    tr("Expression"),
    tr("Value"),
    tr("Of", about="table heading: what the parameter belongs to"),
]
UNIT_CHOICES = [
    ("mm", "mm"),
    ("cm", "cm"),
    ("m", "m"),
    ("in", "in"),
    ("ft", "ft"),
    ("deg", "deg"),
    ("rad", "rad"),
    ("", tr("No Units")),
    (parameters_text.UNIT, tr("Text")),
]
STAR_WIDTH = 20
STAR_ON = "#f5b301"
STAR_OFF = "#8a94a6"
ERROR_STYLE = "color: #ff8a80;"
STOPPED = (
    tr("Stopped. The value is changed, and the steps after it are not built again yet: your next change builds them, or "
    "Compute All (Ctrl+B).")
)


def _fmt(value, unit):
    if isinstance(value, float):
        text = ("%.4f" % value).rstrip("0").rstrip(".")
    else:
        text = str(value)
    return text + (" " + unit if unit else "")


def _is_on(state):
    """True for a checked check state, whether Qt hands it over as a number or an enum."""
    return getattr(state, "value", state) == 2


def unit_label(unit):
    return dict(UNIT_CHOICES).get(unit, unit)


class RowDelegate(QtWidgets.QStyledItemDelegate):
    """The cells of the three lists: a drop-down for a user parameter's unit, and an expression
    editor that offers the parameter names while typing."""

    def __init__(self, view, unit_column=None, formula_column=2):
        super().__init__(view)
        self.unit_column = unit_column
        self.formula_column = formula_column

    # -- editors ------------------------------------------------------------------------------
    def createEditor(self, parent, option, index):
        if self.unit_column is not None and index.column() == self.unit_column:
            combo = QtWidgets.QComboBox(parent)
            for unit, label in UNIT_CHOICES:
                combo.addItem(label, unit)
            combo.activated.connect(lambda *_: self._commit_combo(combo))
            return combo
        editor = super().createEditor(parent, option, index)
        if index.column() == self.formula_column and isinstance(editor, QtWidgets.QLineEdit):
            parameters_complete.mark(editor)
        return editor

    def _commit_combo(self, combo):
        self.commitData.emit(combo)
        self.closeEditor.emit(combo, QtWidgets.QAbstractItemDelegate.NoHint)

    def setEditorData(self, editor, index):
        if isinstance(editor, QtWidgets.QComboBox):
            unit = index.data(QtCore.Qt.UserRole)
            at = editor.findData(unit if unit is not None else "mm")
            editor.setCurrentIndex(max(0, at))
            return
        super().setEditorData(editor, index)
        if isinstance(editor, QtWidgets.QLineEdit):
            editor.setText((editor.text() or "").strip())

    def setModelData(self, editor, model, index):
        if isinstance(editor, QtWidgets.QComboBox):
            model.setData(index, editor.currentData(), QtCore.Qt.UserRole)
            model.setData(index, shown(unit_label(editor.currentData())), QtCore.Qt.EditRole)
            return
        super().setModelData(editor, model, index)


class StarDelegate(RowDelegate):
    """The first cells: a star in front of a row that can be a favourite (a click on it toggles it). For their column
    alone: Qt asks Python about each cell of the others too, for the width of the columns and at each paint."""

    # -- the star ---------------------------------------------------------------------------
    def _starred(self, index):
        return index.data(QtCore.Qt.CheckStateRole)

    def star_rect(self, option):
        rect = QtCore.QRect(option.rect)
        rect.setWidth(STAR_WIDTH)
        return mirror.rect(None, rect, option.rect)

    def paint(self, painter, option, index):
        state = self._starred(index)
        if state is None:
            super().paint(painter, option, index)
            return
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.features &= ~QtWidgets.QStyleOptionViewItem.HasCheckIndicator
        style = opt.widget.style() if opt.widget is not None else QtWidgets.QApplication.style()
        style.drawControl(QtWidgets.QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        on = _is_on(state)
        painter.save()
        painter.setPen(QtGui.QColor(STAR_ON if on else STAR_OFF))
        font = QtGui.QFont(opt.font)
        font.setPointSizeF(max(8.0, font.pointSizeF() * 1.15))
        painter.setFont(font)
        painter.drawText(self.star_rect(option), QtCore.Qt.AlignCenter, "★" if on else "☆")
        painter.restore()

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        if self._starred(index) is not None:
            option.features &= ~QtWidgets.QStyleOptionViewItem.HasCheckIndicator
            option.text = "     " + (option.text or "")  # room for the star

    def editorEvent(self, event, model, option, index):
        if self._starred(index) is None:
            return super().editorEvent(event, model, option, index)
        kind = event.type()
        mouse = (QtCore.QEvent.MouseButtonRelease, QtCore.QEvent.MouseButtonDblClick)
        if kind in mouse and self.star_rect(option).contains(event.pos()):
            # (a second click soon after the first reaches the view as a double-click, and
            # the view then sends no release for it: each of the two is one click here)
            # (plain numbers: a PySide enum stored in the model reads back as "unchecked")
            model.setData(index, 0 if _is_on(self._starred(index)) else 2, QtCore.Qt.CheckStateRole)
            return True
        if kind == QtCore.QEvent.MouseButtonPress and self.star_rect(option).contains(event.pos()):
            return True
        return False

    def updateEditorGeometry(self, editor, option, index):
        rect = QtCore.QRect(option.rect)
        if self._starred(index) is not None:
            rect.setLeft(rect.left() + STAR_WIDTH)
        editor.setGeometry(mirror.rect(None, rect, option.rect))


class AddParameterDialog(QtWidgets.QDialog):
    """Fusion's Add User Parameter: Name, Unit, Expression, Value (worked out while typing),
    Comment. OK is refused, with the reason in red, until the name and the expression are
    good."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.doc = owner.doc
        self.setWindowTitle(tr("Add User Parameter"))
        self.setObjectName("Fission180AddParameter")
        form = QtWidgets.QFormLayout(self)
        self.name = QtWidgets.QLineEdit()
        self.name.setObjectName("Fission180ParameterName")
        self.unit = QtWidgets.QComboBox()
        self.unit.setObjectName("Fission180ParameterUnit")
        for unit, label in UNIT_CHOICES:
            self.unit.addItem(label, unit)
        design = parameters.design_unit(self.doc)
        self.unit.setCurrentIndex(max(0, self.unit.findData(design)))
        self.expression = parameters_complete.mark(QtWidgets.QLineEdit())
        self.expression.setObjectName("Fission180ParameterExpression")
        self.value = QtWidgets.QLabel("")
        self.value.setObjectName("Fission180ParameterValue")
        self.comment = QtWidgets.QLineEdit()
        self.comment.setObjectName("Fission180ParameterComment")
        form.addRow(tr("Name"), self.name)
        form.addRow(tr("Unit"), self.unit)
        form.addRow(tr("Expression"), self.expression)
        form.addRow(tr("Value"), self.value)
        form.addRow(tr("Comment"), self.comment)
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(ERROR_STYLE)
        form.addRow(self.message)
        self.buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        form.addRow(self.buttons)
        self.expression.textChanged.connect(self._preview)
        self.unit.currentIndexChanged.connect(self._preview)
        self.name.textChanged.connect(self._preview)
        self.resize(360, self.sizeHint().height())
        self.name.setFocus()

    def chosen_unit(self):
        return self.unit.currentData() or ""

    def problem(self):
        """Why the parameter cannot be made as typed ("" when it can)."""
        name = self.name.text().strip()
        text = self.expression.text().strip()
        if not name:
            return tr("Give the parameter a name.")
        try:
            taken = parameters.user_names(self.doc) + parameters.own_names(self.doc)
            core.check_name(name, existing=set(taken))
        except core.ParameterError as exc:
            return str(exc)
        if not text:
            return tr("Type a value or a formula.")
        try:
            unit = self.chosen_unit()
            if unit == parameters_text.UNIT:
                parameters_text.read(self.doc, text)
                return ""
            parameters.read(self.doc, text, core.PARAMETER_UNITS[unit], unit=unit or None)
        except core.ParameterError as exc:
            return str(exc)
        return ""

    def _preview(self, *_):
        text = self.expression.text().strip()
        unit = self.chosen_unit()
        shown = ""
        if text:
            try:
                if unit == parameters_text.UNIT:
                    self.value.setText(parameters_text.read(self.doc, text)[1])
                    return self._say_again()
                got = parameters.read(self.doc, text, core.PARAMETER_UNITS[unit], unit=unit or None)
                shown = parameters.value_text(got.value, unit)
            except Exception:
                shown = ""
        self.value.setText(shown)
        self._say_again()

    def _say_again(self):
        if self.message.text():
            self.message.setText(self.problem())

    def accept(self):
        try:
            problem = self.problem()
            if problem:
                self.message.setText(problem)
                return
            refused = self.owner.add_parameter(
                self.name.text().strip(),
                self.chosen_unit(),
                self.expression.text().strip(),
                self.comment.text().strip(),
            )
            if refused:
                self.message.setText(refused)
                return
        except Exception as exc:
            self.message.setText(str(exc))
            return
        super().accept()


class ImportParametersDialog(QtWidgets.QDialog):
    """Fusion's Import Parameters: the parameters of a file, each with a tick, and what happens
    to a name the design has already."""

    def __init__(self, owner, path, rows):
        super().__init__(owner)
        self.owner = owner
        self.rows = rows
        self.setWindowTitle(tr("Import Parameters"))
        self.setObjectName("Fission180ImportParameters")
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(QtWidgets.QLabel(tr("Selected parameters of {file}", file=os.path.basename(path))))
        self.table = QtWidgets.QTableWidget(len(rows), 4)
        self.table.setObjectName("Fission180ImportList")
        self.table.setHorizontalHeaderLabels([tr("Name"), tr("Unit"), tr("Expression"), tr("Comment")])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        for r, row in enumerate(rows):
            unit = "" if row["unit"] is None else unit_label(row["unit"])
            for c, text in enumerate([row["name"], unit, row["expression"], row["comment"]]):
                item = QtWidgets.QTableWidgetItem(text)
                if c == 0:
                    item.setCheckState(QtCore.Qt.Checked)
                self.table.setItem(r, c, item)
        self.table.resizeColumnsToContents()
        layout.addWidget(self.table)
        form = QtWidgets.QFormLayout()
        self.existing = QtWidgets.QComboBox()
        self.existing.setObjectName("Fission180ImportExisting")
        self.existing.addItem(tr("Make a new one (Name_1)"), parameters_file.NEW)
        self.existing.addItem(tr("Change the one in the design"), parameters_file.CHANGE)
        form.addRow(tr("Name already used"), self.existing)
        layout_items.add_layout(layout, form)
        self.buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.resize(560, 360)

    def chosen(self):
        return [
            row
            for r, row in enumerate(self.rows)
            if self.table.item(r, 0).checkState() == QtCore.Qt.Checked
        ]

    def accept(self):
        chosen, mode = self.chosen(), self.existing.currentData()
        super().accept()
        self.owner.import_rows(chosen, mode)


class ParametersDialog(QtWidgets.QDialog):
    last = None

    def __init__(self, doc, parent=None):
        super().__init__(parent or Gui.getMainWindow())
        ParametersDialog.last = self
        self.doc = doc
        self.adder = None
        self.importer = None
        self.setWindowTitle(tr("Parameters"))
        self.setWindowIcon(ui_icon("parameters"))
        self.resize(820, 640)
        # Like Fusion's, the dialog keeps the rest of the window still while it is open (it
        # holds one undo step: another command started under it would close that step).
        self.setModal(True)
        self._open_step()
        self._loading = False

        layout = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QHBoxLayout()
        self.filter = QtWidgets.QLineEdit()
        self.filter.setObjectName("Fission180ParameterFilter")
        self.filter.setPlaceholderText(tr("Filter parameters"))
        self.filter.setMinimumWidth(wide_lists.words(self.filter, self.filter.placeholderText()) + 50)
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._filter)
        head.addWidget(self.filter, 1)
        # (push buttons: the theme styles them; a bare QToolButton was drawn as a blank
        # white square with its "+" in the theme's light text colour)
        self.add_button = QtWidgets.QPushButton(tr("+ User Parameter"))
        self.add_button.setObjectName("Fission180AddParameterButton")
        self.add_button.setToolTip(tr("Add a user parameter"))
        self.add_button.setAutoDefault(False)
        # (clicked passes Qt's `checked`: never straight into a method with arguments)
        self.add_button.clicked.connect(lambda *_: self.ask_parameter())
        self.remove_button = QtWidgets.QPushButton(tr("Delete"))
        self.remove_button.setObjectName("Fission180DeleteParameterButton")
        self.remove_button.setToolTip(tr("Delete the selected user parameter"))
        self.remove_button.setAutoDefault(False)
        self.remove_button.clicked.connect(lambda *_: self.remove_parameter())
        self.import_button = QtWidgets.QPushButton(tr("Import"))
        self.import_button.setObjectName("Fission180ImportParametersButton")
        self.import_button.setToolTip(tr("Import Parameters: user parameters from a CSV file"))
        self.import_button.setAutoDefault(False)
        self.import_button.clicked.connect(lambda *_: self.ask_import())
        self.export_button = QtWidgets.QPushButton(tr("Export"))
        self.export_button.setObjectName("Fission180ExportParametersButton")
        self.export_button.setToolTip(tr("Export Parameters: the user parameters into a CSV file"))
        self.export_button.setAutoDefault(False)
        self.export_button.clicked.connect(lambda *_: self.ask_export())
        self.order_button = QtWidgets.QPushButton(tr("Sort in Timeline Order"))
        self.order_button.setObjectName("Fission180ParameterOrderButton")
        self.order_button.setToolTip(tr("The user parameters in the order they were made again"))
        self.order_button.setAutoDefault(False)
        self.order_button.setEnabled(False)
        self.order_button.clicked.connect(lambda *_: self.sort_by(None))
        head.addWidget(self.order_button)
        head.addWidget(self.add_button)
        head.addWidget(self.remove_button)
        head.addWidget(self.import_button)
        head.addWidget(self.export_button)
        layout_items.add_layout(layout, head)

        self.favorites_label = QtWidgets.QLabel(tr("<b>Favorites</b>"))
        layout.addWidget(self.favorites_label)
        self.favorites = QtWidgets.QTableWidget(0, len(FAVORITE_COLUMNS))
        self.favorites.setObjectName("Fission180FavoriteParameters")
        self.favorites.setHorizontalHeaderLabels(FAVORITE_COLUMNS)
        self.favorites.horizontalHeader().setStretchLastSection(True)
        self.favorites.verticalHeader().setVisible(False)
        self.favorites.setItemDelegate(RowDelegate(self.favorites))
        self.favorites.setItemDelegateForColumn(0, StarDelegate(self.favorites))
        self.favorites.itemChanged.connect(self._favorite_changed)
        layout.addWidget(self.favorites, 1)

        layout.addWidget(QtWidgets.QLabel(tr("<b>User Parameters</b>")))
        self.user = QtWidgets.QTableWidget(0, len(USER_COLUMNS))
        self.user.setObjectName("Fission180UserParameters")
        self.user.setHorizontalHeaderLabels(USER_COLUMNS)
        self.user.horizontalHeader().setStretchLastSection(True)
        # (as in Fusion: a click on a title sorts by it, a second one the other way round; the
        # next time the dialog opens the list is in timeline order again)
        self._sort = None  # (column, downwards)
        self.user.horizontalHeader().setSectionsClickable(True)
        self.user.horizontalHeader().sectionClicked.connect(self.sort_by)
        self.user.verticalHeader().setVisible(False)
        self.user.setItemDelegate(RowDelegate(self.user, unit_column=1))
        self.user.setItemDelegateForColumn(0, StarDelegate(self.user))
        self.user.itemChanged.connect(self._user_changed)
        layout.addWidget(self.user, 2)

        layout.addWidget(QtWidgets.QLabel(tr("<b>Model Parameters</b>")))
        self.model = QtWidgets.QTreeWidget()
        self.model.setObjectName("Fission180ModelParameters")
        self.model.setColumnCount(len(MODEL_COLUMNS))
        self.model.setHeaderLabels(MODEL_COLUMNS)
        self.model.setItemDelegate(RowDelegate(self.model))
        self.model.setItemDelegateForColumn(0, StarDelegate(self.model))
        self.model.itemChanged.connect(self._model_changed)
        layout.addWidget(self.model, 3)

        self.message = QtWidgets.QLabel("")
        self.message.setObjectName("Fission180ParameterMessage")
        self.message.setWordWrap(True)
        self.message.setStyleSheet(ERROR_STYLE)
        layout.addWidget(self.message)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel
        )
        for button in buttons.buttons():
            button.setAutoDefault(False)  # Enter in a cell ends the cell, not the dialog
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        # OK clicked with a cell still open ends the cell first: when that value is refused the
        # same click must not close the dialog with the reason (2026-12-21 hunt)
        self._just_refused = False  # a refusal the lists were not filled again after yet
        self._stay = False  # this click on OK refused a value
        self._changed_any = False  # a change stands (else OK leaves no undo step)
        buttons.button(QtWidgets.QDialogButtonBox.Ok).pressed.connect(self._ok_pressed)
        layout.addWidget(buttons)
        self.reload()

    # -- filling -------------------------------------------------------------------------------
    def _ok_pressed(self):
        self._stay = self._just_refused

    def reload(self):
        self._loading = True
        self._just_refused = False
        try:
            user_rows = self._fill_user()
            model_rows = self._fill_model()
            self._fill_favorites(model_rows, user_rows)
            self._filter()
        except Exception as exc:
            warn("parameters: the lists could not be filled: %s" % exc)
        finally:
            self._loading = False

    def sort_by(self, column):
        """The title of `column` was clicked (None: timeline order)."""
        try:
            again = self._sort is not None and self._sort[0] == column and not self._sort[1]
            self._sort = None if column is None else (column, again)
            header = self.user.horizontalHeader()
            header.setSortIndicatorShown(self._sort is not None)
            if self._sort is not None:
                header.setSortIndicator(
                    column, QtCore.Qt.DescendingOrder if again else QtCore.Qt.AscendingOrder
                )
            self.order_button.setEnabled(self._sort is not None)
            self.reload()
        except Exception as exc:
            warn("parameters: sorting: %s" % exc)

    def _fill_user(self):
        rows = parameters.user_rows(self.doc)
        derived = parameters.derived_rows(self.doc)
        if self._sort is not None:
            column, down = USER_COLUMNS[self._sort[0]], self._sort[1]
            rows = parameters.core.sorted_rows(rows, column, down)
            derived = parameters.core.sorted_rows(derived, column, down)
        self.user.setRowCount(len(rows) + len(derived))
        grey = QtGui.QBrush(QtGui.QColor("#8a94a6"))
        for r, row in enumerate(rows + derived):
            own = r < len(rows)
            cells = [
                row["name"],
                unit_label(row["unit"]),
                row["shown"],
                row["display"],
                row["comment"],
            ]
            for c, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                if c == 3 or not own:
                    item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
                if not own:  # derived (Derive): greyed, changed in its source
                    item.setForeground(grey)
                if c == 0:
                    item.setData(QtCore.Qt.UserRole, row["name"])
                    if own:
                        star = QtCore.Qt.Checked if row["favorite"] else QtCore.Qt.Unchecked
                        item.setCheckState(star)
                if c == 1:
                    item.setData(QtCore.Qt.UserRole, row["unit"])
                self.user.setItem(r, c, item)
        self.user.resizeColumnsToContents()
        return rows

    def _fill_model(self):
        expanded = {
            self.model.topLevelItem(i).text(0)
            for i in range(self.model.topLevelItemCount())
            if self.model.topLevelItem(i).isExpanded()
        }
        seen = self.model.topLevelItemCount() > 0
        self.model.clear()
        groups = {}  # owner: (its line, the lines under it), put into the list in one go (it notes each change)
        rows = parameters.model_parameters(self.doc)
        editable = QtWidgets.QTreeWidgetItem().flags() | QtCore.Qt.ItemIsEditable
        for row in rows:
            if row["owner"] not in groups:
                group = QtWidgets.QTreeWidgetItem([row["owner"]])
                group.setFlags(group.flags() & ~QtCore.Qt.ItemIsEditable)
                groups[row["owner"]] = (group, [])
            # Fusion's columns: what the size is (Distance), its name (d7: typed over, renamed)
            item = QtWidgets.QTreeWidgetItem([row["parameter"], row["name"], row["shown"], row["display"]])
            item.setData(0, QtCore.Qt.UserRole, row)
            item.setFlags(editable)
            item.setCheckState(0, QtCore.Qt.Checked if row["favorite"] else QtCore.Qt.Unchecked)
            groups[row["owner"]][1].append(item)
        for group, items in groups.values():
            group.addChildren(items)
        self.model.addTopLevelItems([group for group, _items in groups.values()])
        for owner, (group, _items) in groups.items():
            group.setExpanded(not seen or owner in expanded)
        for c in range(len(MODEL_COLUMNS)):
            self.model.resizeColumnToContents(c)
        return rows

    def _fill_favorites(self, model_rows, user_rows):
        entries = []
        for row in user_rows:  # (the rows _fill_user listed: read once per reload)
            if row["favorite"]:
                cells = [row["name"], unit_label(row["unit"]), row["shown"], row["display"]]
                entries.append((("user", row["name"]), cells + [tr("User Parameters")]))
        for row in model_rows:
            if row["favorite"]:
                cells = [row["name"], row["display_unit"], row["shown"], row["display"]]
                entries.append((("model", row), cells + [row["owner"]]))
        self.favorites.setRowCount(len(entries))
        for r, (key, cells) in enumerate(entries):
            for c, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                if c != 2:
                    item.setFlags(item.flags() & ~QtCore.Qt.ItemIsEditable)
                if c == 0:
                    item.setData(QtCore.Qt.UserRole, key)
                    item.setCheckState(QtCore.Qt.Checked)
                self.favorites.setItem(r, c, item)
        self.favorites.resizeColumnsToContents()
        self.favorites.setVisible(bool(entries))
        self.favorites_label.setVisible(bool(entries))

    def _filter(self, *_):
        """Show only the rows whose name, expression, comment or step holds the typed text."""
        typed = self.filter.text()
        for table in (self.user, self.favorites):
            for r in range(table.rowCount()):
                texts = [
                    table.item(r, c).text() for c in range(table.columnCount()) if table.item(r, c)
                ]
                table.setRowHidden(r, not fits(typed, *texts))
        for i in range(self.model.topLevelItemCount()):
            group = self.model.topLevelItem(i)
            in_group = fits(typed, group.text(0))
            any_shown = False
            for j in range(group.childCount()):
                child = group.child(j)
                texts = [child.text(c) for c in range(len(MODEL_COLUMNS))]
                show = in_group or fits(typed, *texts)
                child.setHidden(not show)
                any_shown = any_shown or show
            group.setHidden(not any_shown)

    # -- editing -------------------------------------------------------------------------------
    def say(self, text):
        """Show why something was not done (red, in the dialog), or clear the message."""
        self.message.setStyleSheet(ERROR_STYLE)
        self.message.setText(("⚠ " + text) if text else "")

    def tell(self, text):
        """Show what was done (not in red)."""
        self.message.setStyleSheet("")
        self.message.setText(text)

    def _apply(self, fn, checked=None):
        """Run a change. `checked`: (object, property path, "name = value") of a value change,
        tried first: when it would break a step it is put back and the message says which
        step and which dimension (parameters.change_checked). Returns the message ("" when
        the change stands). With many steps after it they are built in pieces (in_pieces_ui): Stop
        keeps the value."""
        refused = ""

        def change():
            if checked is not None:
                obj, path, what = checked
                return parameters.change_checked(self.doc, obj, path, fn, what)
            from .ai import compute

            fn()
            compute.recompute(self.doc)
            return ""

        try:
            # (what waits after a Stop is said here, in the dialog)
            refused = in_pieces_ui.operate(self.doc, tr("Building the steps after the change"), change, lambda: None)
            self.say(refused)
            if in_pieces.stopped(self.doc) and not refused:
                self.tell(STOPPED)
        except Exception as exc:
            refused = str(exc) or exc.__class__.__name__
            self.say(refused)
            log("parameters: not changed: %s" % refused)
        self._just_refused = bool(refused)
        self._changed_any = self._changed_any or not refused
        QtCore.QTimer.singleShot(0, self.reload)
        return refused

    def _set_user(self, name, text):
        prop = core.prop_name(name)
        return self._apply(
            lambda: parameters.set_user(self.doc, name, text),
            (parameters.container(self.doc), prop, "%s = %s" % (name, text.strip())),
        )

    def _set_model(self, row, text):
        label = known_text(row["label"]) if row["label"] == row["parameter"] else row["label"]
        return self._apply(
            # (a number typed here is in the design's units, like in every value box)
            lambda: parameters.set_model(
                self.doc, row, text, unit=parameters.design_unit(self.doc)
            ),
            (
                self.doc.getObject(row["object"]),
                row["path"],
                tfmt("{name} = {value}", name=label, value=text.strip()),
            ),
        )

    def _user_changed(self, item):
        if self._loading:
            return
        column = item.column()
        name = self.user.item(item.row(), 0).data(QtCore.Qt.UserRole)
        if name is None:
            return
        if column == 0:
            new = item.text().strip()
            starred = item.checkState() == QtCore.Qt.Checked
            if new != name:
                self._apply(lambda: parameters.rename_user(self.doc, name, new))
            elif starred != (name in parameters.favorites(self.doc)):
                self._apply(lambda: parameters.set_favorite(self.doc, name, starred))
        elif column == 1:
            unit = item.data(QtCore.Qt.UserRole)
            if unit != parameters.unit_of_parameter(self.doc, name):
                self._apply(lambda: parameters.set_unit(self.doc, name, unit))
        elif column == 2:
            self._set_user(name, item.text())
        elif column == 4:
            text = item.text()
            self._apply(lambda: parameters.set_comment(self.doc, name, text))

    def _model_changed(self, item, column):
        if self._loading:
            return
        row = item.data(0, QtCore.Qt.UserRole)
        if row is None:
            return
        if column == 0:
            starred = item.checkState(0) == QtCore.Qt.Checked
            key = parameters.model_key(row)
            if starred != (key in parameters.favorites(self.doc)):
                self._apply(lambda: parameters.set_favorite(self.doc, key, starred))
            elif item.text(0) != row["parameter"]:
                self._loading = True  # (what the size is: not a name to type over)
                item.setText(0, known_text(row["parameter"]))
                self._loading = False
        elif column == 1:
            new = item.text(1).strip()
            if new != row["name"]:
                self.rename_model(row, new)
        elif column == 2:
            self._set_model(row, item.text(2))

    def rename_model(self, row, new):
        """A model parameter's name typed over (Fusion): every formula that uses it shows
        the new name. Returns "" or why it was not renamed (also shown in red)."""
        return self._apply(lambda: parameters.rename_model(self.doc, row, new))

    def _favorite_changed(self, item):
        if self._loading:
            return
        first = self.favorites.item(item.row(), 0)
        key = first.data(QtCore.Qt.UserRole) if first is not None else None
        if key is None:
            return
        kind, what = key
        if item.column() == 0:
            if item.checkState() != QtCore.Qt.Checked:
                star = what if kind == "user" else parameters.model_key(what)
                self._apply(lambda: parameters.set_favorite(self.doc, star, False))
        elif item.column() == 2:
            if kind == "user":
                self._set_user(what, item.text())
            else:
                self._set_model(what, item.text())

    def ask_parameter(self):
        """+ User Parameter: Fusion's Add User Parameter box."""
        try:
            self.say("")
            self.adder = AddParameterDialog(self)
            self.adder.open()
        except Exception as exc:
            self.say(tr("The parameter could not be added: {error}", error=str(exc)))

    def add_parameter(self, name, unit="mm", text="10", comment=""):
        """Add the user parameter `name`. Returns "" or why it was not added (also shown)."""
        return self._apply(
            lambda: parameters.add_user(self.doc, str(name).strip(), unit, text, comment)
        )

    # -- a file of parameters -----------------------------------------------------------------
    def _file(self):
        """Where the file window starts: beside the design, named after it."""
        name = "%s parameters.csv" % (self.doc.Label or "Design")  # no-tr
        name = "".join("_" if ch in '<>:"/\\|?*' else ch for ch in name)
        folder = os.path.dirname(self.doc.FileName) if self.doc.FileName else ""
        return os.path.join(folder or os.path.expanduser("~"), name)

    def ask_export(self):
        """Export Parameters."""
        try:
            path, _f = QtWidgets.QFileDialog.getSaveFileName(
                self, tr("Export Parameters"), self._file(), "CSV (*.csv)"  # no-tr
            )
            if path:
                path, count = parameters_file.export_file(self.doc, path)
                self.say("")
                self.tell(trn("{n} parameter saved in {file}", "{n} parameters saved in {file}", count, file=path))
        except Exception as exc:
            self.say(str(exc))

    def ask_import(self):
        """Import Parameters: the file, then the list of what is in it."""
        try:
            path, _f = QtWidgets.QFileDialog.getOpenFileName(
                self, tr("Import Parameters"), os.path.dirname(self._file()), "CSV (*.csv *.txt)"  # no-tr
            )
            if path:
                rows = parameters_file.read_file(path)
                self.say("")
                self.importer = ImportParametersDialog(self, path, rows)
                self.importer.open()
        except Exception as exc:
            self.say(str(exc))

    def import_rows(self, rows, mode=parameters_file.NEW):
        """The ticked rows of a file into the design, in this dialog's undo step."""
        found, before = {}, self._changed_any

        def run():
            found["done"], found["not"] = parameters_file.import_rows(self.doc, rows, mode)

        if not rows or self._apply(run):
            return
        self._changed_any = before or bool(found["done"])
        if found["not"]:
            self.say(
                tr(
                    "Not imported: {parameters}",
                    parameters=tjoin("; ", [tfmt("{name} ({reason})", name=n, reason=why) for n, why in found["not"]]),
                )
            )
        elif not in_pieces.stopped(self.doc):  # (that was told)
            count = len(found["done"])
            self.tell(trn("{n} parameter imported", "{n} parameters imported", count))

    def selected_user(self):
        """The name of the selected user parameter, or None."""
        row = self.user.currentRow()
        if row < 0 or self.user.item(row, 0) is None:
            return None
        return self.user.item(row, 0).data(QtCore.Qt.UserRole)

    def remove_parameter(self):
        name = self.selected_user()
        if name is None:
            self.say(tr("Click the user parameter to delete first."))
            return
        self._apply(lambda: parameters.remove_user(self.doc, name))

    def _open_step(self):
        """One undo step for everything done in the dialog. It has to outlive the command
        that opens the dialog: FreeCAD closes a step opened inside a command when the
        command returns (App::AutoTransaction), and the dialog's changes were then made
        outside any undo step: Ctrl+Z did not take them back and Cancel put nothing back
        (found by scenario book_params_dialog). `persist` keeps the step open."""
        try:
            # every model parameter's name as listed, kept (model_names), before the dialog's
            # step opens: Cancel takes that step back, and the names must stay
            from . import model_names

            model_names.keep_all(self.doc)
        except Exception as exc:
            log("parameters: dimension names not kept: %s" % exc)
        preview.dialog_opened(self.doc)
        try:
            App.setActiveTransaction(tr("Change Parameters"), True)
        except Exception:
            self.doc.openTransaction(tr("Change Parameters"))

    def _close_step(self, abort):
        try:
            if abort:
                self.doc.abortTransaction()
            else:
                self.doc.commitTransaction()
        finally:
            try:
                App.closeActiveTransaction(abort)  # the step's name, when nothing changed
            except Exception:
                pass

    def accept(self):
        if self._stay:
            self._stay = False
            return
        try:
            if not self._changed_any:
                # (only refused changes, each put back: nothing for Undo to take back. Taking the step back marks what
                # it held, so what waits is looked at after it, as at Cancel: else the next change computed it all.)
                self._close_step(True)
            if not in_pieces.stopped(self.doc):  # (what the person stopped waits)
                preview.recompute_changed(self.doc)
            if self._changed_any:
                self._close_step(False)
            log("parameters changed")
        except Exception as exc:
            warn("Change Parameters: %s" % exc)
        super().accept()
        self._back_to_the_design()

    def reject(self):
        try:
            self._close_step(True)
            preview.recompute_changed(self.doc)  # (nothing changed: nothing is built again)
        except Exception as exc:
            warn("Change Parameters: %s" % exc)
        super().reject()
        self._back_to_the_design()

    def _back_to_the_design(self):
        """The keyboard goes back to the main window (Ctrl+Z right after OK is the window's
        shortcut: without a window manager handing the focus back it did nothing)."""
        try:
            window = Gui.getMainWindow()
            window.activateWindow()
            view = Gui.ActiveDocument.ActiveView if Gui.ActiveDocument is not None else None
            if view is not None and hasattr(view, "setFocus"):
                view.setFocus()
        except Exception:
            pass


class ChangeParametersCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Change Parameters"),
            "ToolTip": tr("Named user parameters and every dimension of the design in one table"),
            "Pixmap": ui_icon_path("parameters"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            if not _finish_open_command():
                return
            dialog = ParametersDialog(App.ActiveDocument)
            dialog.show()
        except Exception as exc:
            warn("Change Parameters failed to open: %s" % exc)


def _finish_open_command():
    """Fusion: starting a command ends the one in progress. A Fission 180 command dialog
    that is open (Extrude, Fillet...) is finished first: Change Parameters holds an undo step
    of its own, and opened over another command's it would close that one half-way. An open
    sketch stays open (Fusion's sketch has Change Parameters in its MODIFY menu)."""
    from . import commands, taskui

    panel = taskui.current()
    if panel is None:
        return True
    try:
        panel.finish()
    except Exception as exc:
        warn("could not finish the open command: %s" % exc)
    if taskui.current() is not None:
        commands.tell(tr("Finish the open command first (OK or Cancel in its panel)."))
        return False
    return True


try:  # the list of parameter names under every value box (parameters_complete.py)
    parameters_complete.install()
except Exception as exc:
    warn("parameter names while typing are off: %s" % exc)
try:  # every design keeps its units (design_units.py: bug 2 of the book parity report)
    from . import design_units

    design_units.install()
except Exception as exc:
    warn("units: designs are not held to their units: %s" % exc)
