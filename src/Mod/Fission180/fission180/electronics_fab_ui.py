# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURING of the 2D PCB and the 3D PCB (docs/fission180/electronics.md, step 4): the files a board maker needs.

    open_fabrication(obj)       the window: for which maker, which files, where to; every file shown as the maker will see it, read
                                back from what is written (ecad/fab_view.py), and what the checks still find, said before
    open_list(obj, "bom")       the bill of materials (or "positions": where each part sits) as a table, then as a file

Nothing here changes the design. The work itself is in ecad/fab.py, bom.py and positions.py."""

import os

import FreeCAD as App
import FreeCADGui as Gui

from . import electronics, electronics_ui, export_ui, layout_items, theme, warn
from . import electronics_draw as draw
from .compat import QtCore, QtGui, QtWidgets
from .ecad import bom, fab, fab_view, positions, together
from .electronics_canvas import Canvas, Grid, length_text
from .electronics_fab_drawing import drawing_pdf
from .i18n import tfmt, tjoin, tr, trn

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
KINDS = (
    ("gerber", tr("Gerber and drill files"), tr("A picture of every layer and the list of the holes: what the board is made from")),
    ("bom", tr("Bill of materials"), tr("Which parts to buy, and how many")),
    ("positions", tr("Pick-and-place list"), tr("Where each part sits and how it is turned: for a maker who also solders")),
    ("drawing", tr("Drawing in real size (PDF)"), tr("Both sides at 1:1, to print and lay the parts on before you order")),
)
FOLDERS = {}  # object name in its document -> the folder the person chose
_OPEN = []  # the windows that are open (kept from being thrown away)


def _red():
    return "#b3261e" if theme.name() == "light" else "#ef6f6c"


def _amber():
    return "#8a5200" if theme.name() == "light" else "#ffb74d"


def _params():
    return App.ParamGet(PARAMS)


def _plain(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")



def _head(words, colour=""):
    """A line in bold for the words on the left."""
    return tfmt("<p><b{look}>{words}</b></p>", look=" style='color:%s'" % colour if colour else "", words=_plain(words))  # no-tr


def _points(lines):
    return "<ul>%s</ul>" % tjoin("", ["<li>%s</li>" % _plain(one) for one in lines])


# ------------------------------------------------------------------------------------------------- parts of the windows
def _table(name, table):
    """A list of rows (the headings first) as a table to look at."""
    made = QtWidgets.QTableWidget(len(table) - 1, len(table[0]))
    made.setObjectName(name)
    fill_table(made, table)
    made.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
    made.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
    made.setAlternatingRowColors(True)
    made.verticalHeader().hide()
    made.horizontalHeader().setStretchLastSection(True)
    return made


def fill_table(made, table):
    made.setRowCount(len(table) - 1)
    made.setColumnCount(len(table[0]))
    made.setHorizontalHeaderLabels([str(one) for one in table[0]])
    for row, line in enumerate(table[1:]):
        for column, cell in enumerate(line):
            item = QtWidgets.QTableWidgetItem(str(cell))
            item.setToolTip(str(cell))
            made.setItem(row, column, item)
    made.resizeColumnsToContents()
    for column in range(made.columnCount()):
        if made.columnWidth(column) > 260:
            made.setColumnWidth(column, 260)


def _dot(colour):
    """A round spot of the layer's colour for the list."""
    made = QtGui.QPixmap(14, 14)
    made.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(made)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(colour)
    painter.drawEllipse(2, 2, 10, 10)
    painter.end()
    return QtGui.QIcon(made)


def _keep(window):
    _OPEN.append(window)

    def finished(_result):
        if window in _OPEN:
            _OPEN.remove(window)
        window.deleteLater()

    window.finished.connect(finished)
    window.setModal(True)
    window.show()
    return window


def _guarded(call):
    """What a click does, its errors kept inside."""

    def run(self, *args):
        try:
            return call(self, *args)
        except OSError as exc:
            self.say_wrong(tr("The files could not be written: {error}", error=exc.strerror or str(exc)))
        except ValueError as exc:
            self.say_wrong(str(exc))
        except Exception as exc:
            warn("electronics, %s: %s" % (self.windowTitle(), exc))
            self.say_wrong(tr("That did not go: {error}", error=str(exc)))
        return None

    run.__name__ = call.__name__
    return run


# ------------------------------------------------------------------------------------------------- the files for the maker
class FabricationWindow(QtWidgets.QDialog):
    """Left: for whom, what, and what the checks say. Right: every file as it was written. Below: where to."""

    def __init__(self, order, start_folder, parent=None, key="", pdf=None):
        super().__init__(parent)
        self.order, self.key = order, key
        self.setObjectName("Fission180ElecFabrication")
        self.setWindowTitle(tr("Files for the Board Maker: {design}", design=order.name))
        self.made, self.report, self.sheets, self.views = {}, fab.Report(), [], []
        self._pdf = pdf  # the drawing: None: not made yet
        self._ready = False
        over = QtWidgets.QVBoxLayout(self)
        middle = QtWidgets.QHBoxLayout()
        middle.setSpacing(12)
        layout_items.add_layout(over, middle, 1)
        middle.addWidget(self._left())
        layout_items.add_layout(middle, self._right(), 1)
        layout_items.add_layout(over, self._below(start_folder))
        self._recall()
        self._ready = True
        self.changed()
        self.resize(1040, 700)

    # -- building it
    def _left(self):
        side = QtWidgets.QWidget()
        side.setFixedWidth(310)
        rows = QtWidgets.QVBoxLayout(side)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.addWidget(QtWidgets.QLabel(tr("Board maker")))
        self.maker = QtWidgets.QComboBox()
        self.maker.setObjectName("Fission180ElecFabMaker")
        for name, house in fab.HOUSES.items():
            self.maker.addItem(house.title, name)
        self.maker.setToolTip(tr("Sets how the columns of the two lists are called. The Gerber and drill files are the same for all."))
        rows.addWidget(self.maker)
        rows.addSpacing(6)
        rows.addWidget(QtWidgets.QLabel(tr("Files")))
        self.wants = {}
        for kind, words, tip in KINDS:
            box = QtWidgets.QCheckBox(words)
            box.setObjectName("Fission180ElecFab_" + kind)
            box.setToolTip(tip)
            box.toggled.connect(self.changed)
            rows.addWidget(box)
            self.wants[kind] = box
        self.maker.currentIndexChanged.connect(self.changed)
        rows.addSpacing(6)
        self.words = QtWidgets.QTextBrowser()
        self.words.setObjectName("Fission180ElecFabWords")
        self.words.setOpenLinks(False)
        rows.addWidget(self.words, 1)
        return side

    def _right(self):
        right = QtWidgets.QHBoxLayout()
        right.setSpacing(8)
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180ElecFabFiles")
        self.list.setFixedWidth(210)
        self.list.setSpacing(2)
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.list.setToolTip(tr("Ctrl+click shows several layers over each other"))
        self.list.itemSelectionChanged.connect(self.show_chosen)
        right.addWidget(self.list)
        column = QtWidgets.QVBoxLayout()
        self.stack = QtWidgets.QStackedWidget()
        self.canvas = Canvas(grid=Grid(style="", snap=False))
        self.canvas.setObjectName("Fission180ElecFabCanvas")
        self.canvas.moved.connect(self._moved)
        self.canvas.left.connect(lambda: self._moved(None, None))
        self.stack.addWidget(self.canvas)
        self.table = _table("Fission180ElecFabTable", [["", ""]])
        self.stack.addWidget(self.table)
        column.addWidget(self.stack, 1)
        line = QtWidgets.QHBoxLayout()
        self.caption = QtWidgets.QLabel("")
        self.caption.setObjectName("Fission180ElecFabCaption")
        self.caption.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.place = QtWidgets.QLabel("")
        line.addWidget(self.caption, 1)
        line.addWidget(self.place)
        layout_items.add_layout(column, line)
        layout_items.add_layout(right, column, 1)
        return right

    def _below(self, start_folder):
        rows = QtWidgets.QVBoxLayout()
        line = QtWidgets.QHBoxLayout()
        line.addWidget(QtWidgets.QLabel(tr("Folder")))
        self.folder = QtWidgets.QLineEdit(start_folder)
        self.folder.setObjectName("Fission180ElecFabFolder")
        self.folder.textChanged.connect(self._folder_words)
        line.addWidget(self.folder, 1)
        self.browse = QtWidgets.QPushButton(tr("Browse..."))
        self.browse.setAutoDefault(False)
        self.browse.clicked.connect(self._browse)
        line.addWidget(self.browse)
        self.together = QtWidgets.QComboBox()
        self.together.setObjectName("Fission180ElecFabTogether")
        self.together.addItem(tr("Separate files, and a zip to upload"), False)
        self.together.addItem(tr("One zip with everything"), True)
        self.together.currentIndexChanged.connect(self._folder_words)
        line.addWidget(self.together)
        layout_items.add_layout(rows, line)
        line = QtWidgets.QHBoxLayout()
        self.said = QtWidgets.QLabel("")
        self.said.setObjectName("Fission180ElecFabSaid")
        self.said.setWordWrap(True)
        self.said.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        line.addWidget(self.said, 1)
        self.show_folder = QtWidgets.QPushButton(tr("Open Folder"))
        self.show_folder.setObjectName("Fission180ElecFabOpen")
        self.show_folder.setAutoDefault(False)
        self.show_folder.clicked.connect(lambda: export_ui.open_folder(self.report.folder))
        self.show_folder.hide()
        line.addWidget(self.show_folder)
        self.write = QtWidgets.QPushButton(tr("Save Files"))
        self.write.setObjectName("Fission180ElecFabSave")
        self.write.setDefault(True)
        self.write.setMinimumWidth(110)  # (bold in Neon Lights)
        self.write.clicked.connect(self.save)
        line.addWidget(self.write)
        self.shut = QtWidgets.QPushButton(tr("Close"))
        self.shut.setObjectName("Fission180ElecFabClose")
        self.shut.setAutoDefault(False)
        self.shut.clicked.connect(self.reject)
        line.addWidget(self.shut)
        layout_items.add_layout(rows, line)
        return rows

    # -- what the person chose last time
    def _recall(self):
        kept = _params()
        self.maker.setCurrentIndex(max(0, self.maker.findData(kept.GetString("ElecFabMaker", ""))))
        wanted = kept.GetString("ElecFabKinds", "gerber,bom,positions,drawing").split(",")
        for kind, box in self.wants.items():
            box.setChecked(kind in wanted)
        self.together.setCurrentIndex(1 if kept.GetBool("ElecFabTogether", False) else 0)

    def _remember(self):
        kept = _params()
        kept.SetString("ElecFabMaker", self.maker.currentData() or "")
        kept.SetString("ElecFabKinds", ",".join(self.kinds()))
        kept.SetBool("ElecFabTogether", bool(self.together.currentData()))
        FOLDERS[self.key] = self.folder.text().strip()

    def kinds(self):
        return [kind for kind, box in self.wants.items() if box.isChecked()]

    # -- the files
    def say_wrong(self, text):
        self.said.setStyleSheet("color: %s;" % _red())
        self.said.setText(text)
        self.show_folder.hide()

    @_guarded
    def changed(self, *_args):
        """The maker or the kinds of files: they are made anew, and shown."""
        if not self._ready:
            return
        house, kinds = self.maker.currentData() or "", self.kinds()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            wanted = [one for one in kinds if one != "drawing"] + (["drill"] if "gerber" in kinds else [])
            self.made, self.report = self.order.files(house, wanted)
            self.sheets = [one for one in self.order.sheets(house) if one.name in self.made]
            if "drawing" in kinds:
                if self._pdf is None:
                    self._pdf = drawing_pdf(self.order.sheets(house), self.order.name)
                if self._pdf:
                    self.made["%s-drawing.pdf" % fab.gerber.safe_name(self.order.name)] = self._pdf
                else:
                    self.report.notes.append(tr("No drawing: it needs a closed outline of the board."))
            for sheet in self.sheets:
                if sheet.problems:
                    self.report.notes.append(tr("Reading {file} back: {problem}.", file=sheet.name, problem=sheet.problems[0]))
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._fill_list()
        self._fill_words()
        self.said.setText("")
        self.show_folder.hide()
        self.write.setEnabled(bool(self.made))
        self._folder_words()

    def _fill_list(self):
        kept = [one.text() for one in self.list.selectedItems()]
        self.list.blockSignals(True)
        self.list.clear()
        palette = self.canvas.palette_

        def add(text, what, colour=None, tip=""):
            item = QtWidgets.QListWidgetItem(text)
            item.setData(QtCore.Qt.UserRole, what)
            item.setToolTip(tip)
            item.setIcon(_dot(colour or QtGui.QColor(0, 0, 0, 0)))
            self.list.addItem(item)

        if self.sheets and self.order.as_made("top", self.maker.currentData() or ""):
            mask = QtGui.QColor(fab_view.look(self.order.design)[0])
            add(tr("The board from above"), ("board", "top"), mask, tr("Put together from the files below"))
            add(tr("The board from below"), ("board", "bottom"), mask, tr("Put together from the files below"))
        for number, sheet in enumerate(self.sheets):
            add(sheet.title, ("file", number), palette.colour(sheet.role), sheet.name)
        for kind, words, tip in KINDS[1:3]:
            if self.wants[kind].isChecked():
                add(words, ("table", kind), None, tip)
        again = [self.list.item(n) for n in range(self.list.count()) if self.list.item(n).text() in kept]
        for item in again or [self.list.item(0)] if self.list.count() else ():
            item.setSelected(True)
        self.list.blockSignals(False)
        self.show_chosen()

    def _fill_words(self):
        """What is wrong first, then what to know, then what the maker's form asks."""
        parts = []
        if self.report.problems:
            parts += [_head(tr("Not ready to be made"), _red()), _points(self.report.problems)]
            if self.report.rule_errors > 1:
                parts.append("<p>%s</p>" % _plain(tr("RULES > DRC in the 2D PCB lists every error and shows where it is.")))
        elif self.order.check_stopped:
            parts.append(_head(tr("The rule check was stopped"), _amber()))
        elif self.report.schematic_errors:
            parts.append(_head(tr("The board keeps its rules; look at the schematic"), _amber()))
        else:
            parts.append(_head(tr("The checks found nothing wrong.")))
        if self.report.notes:
            parts += [_head(tr("Good to know")), _points(self.report.notes)]
        parts += [_head(tr("What the maker's form asks")), "<table cellspacing='4'>"]
        parts += [tfmt("<tr><td>{what}</td><td>{value}</td></tr>", what=_plain(what), value=_plain(value)) for what, value in self.report.summary]
        self.words.setHtml(tjoin("", parts + ["</table>"]))

    # -- the picture
    @_guarded
    def show_chosen(self):
        what = [one.data(QtCore.Qt.UserRole) for one in self.list.selectedItems()]
        if not what:
            self.stack.setCurrentWidget(self.canvas)
            self.canvas.changed(draw.Scene(paper="paper"))
            self.caption.setText(tr("Nothing to show: tick what you want on the left.") if not self.kinds() else "")
            return
        kind, which = what[0]
        self.place.setText("")
        if kind == "table":
            self.show_table(which)
            return
        self.stack.setCurrentWidget(self.canvas)
        layers, items, below = [], [], False
        if kind == "board":
            below = which == "bottom"
            for name, colour, prims in self.order.as_made(which, self.maker.currentData() or ""):
                layers.append(draw.Layer(name, colour, pickable=False))
                items.append(draw.Item(None, name, prims))
            self.caption.setText(tr("As it comes back from the maker, seen from below") if below else tr("As it comes back from the maker, seen from above"))
        else:
            chosen = [self.sheets[number] for one, number in what if one == "file"]
            sides = {one.side for one in chosen if one.side}
            below = sides == {"bottom"}
            # (what is higher in the list lies on top, but holes and the outline go through everything)
            for sheet in sorted(reversed(chosen), key=lambda one: one.kind in ("drill", "edge")):
                layers.append(draw.Layer(sheet.name, sheet.role, 1.0 if len(chosen) == 1 else 0.7, pickable=False))
                items.append(draw.Item(None, sheet.name, sheet.prims()))
            names = ", ".join(one.name for one in chosen)
            if any(one.layer.items for one in chosen):
                self.caption.setText(tr("{files}, seen from below", files=names) if below else names)
            else:
                self.caption.setText(tr("{files} (empty), seen from below", files=names) if below else tr("{files} (empty)", files=names))
        self.canvas.changed(draw.Scene(layers, items, paper="paper"))
        turned = below != self.canvas.view.flip
        self.canvas.turn_over(below)
        if turned or not getattr(self, "_fitted", False):
            self._fitted = True
            self.canvas.fit_first()

    def show_table(self, kind):
        house = fab.HOUSES[self.maker.currentData() or ""]
        fill_table(self.table, table_of(self.order.design, kind, house))
        self.stack.setCurrentWidget(self.table)
        self.caption.setText(next((one for one in self.made if ("-bom." in one) == (kind == "bom") and one.endswith("csv")), ""))

    def _moved(self, x, y):
        self.place.setText("" if x is None else "X %s   Y %s" % (length_text(x), length_text(-y)))

    # -- writing them
    def _browse(self):
        chosen = export_ui._folder_dialog(tr("Folder for the files"), self.folder.text())
        if chosen:
            self.folder.setText(chosen)

    def _folder_words(self, *_args):
        """How many files there would be replaced: said before, as nothing asks afterwards."""
        self._stale_said()
        folder = self.folder.text().strip()
        if self.together.currentData():
            names = ["%s-fabrication.zip" % fab.gerber.safe_name(self.order.name)]
        else:
            names = list(self.made) + (["%s-gerbers.zip" % fab.gerber.safe_name(self.order.name)] if self.report.upload else [])
        there = sum(os.path.exists(os.path.join(folder, one)) for one in names) if folder else 0
        self.said.setStyleSheet("")
        self.said.setText(trn("{n} file of an earlier export there will be replaced.", "{n} files of an earlier export there will be replaced.", there) if there else "")

    def _stale_said(self):
        self.show_folder.hide()

    @_guarded
    def save(self, *_args):
        folder = os.path.expanduser(self.folder.text().strip())
        if not folder:
            raise ValueError(tr("Choose a folder first."))
        if not os.path.isabs(folder):
            raise ValueError(tr("Give the whole path of the folder, from the drive or / on."))
        report = fab.Report(problems=self.report.problems, summary=self.report.summary, upload=self.report.upload)
        fab.save(self.made, report, folder, self.order.name, together=bool(self.together.currentData()))
        self.report.folder, self.report.files, self.report.zip = report.folder, report.files, report.zip
        self._remember()
        words = [trn("{n} file in {folder}.", "{n} files in {folder}.", len(report.files), folder=folder)]
        if report.zip and not self.together.currentData():
            words.append(tr("Upload {file}.", file=report.zip))
        if self.report.problems:
            words.append(tr("Not ready to be made: see the list on the left."))
        words = tjoin(" ", words + list(report.notes))
        self.said.setStyleSheet("color: %s;" % _amber() if self.report.problems or report.notes else "")
        self.said.setText(words)
        self.show_folder.setVisible(export_ui.DESKTOP)
        App.Console.PrintLog("[Fission 180] fabrication files: %s\n" % words)


def table_of(design, kind, house):
    """[[cell]], the headings first, as the maker's file has them."""
    if kind == "bom":
        return bom.table(design, bom.Options(preset=house.bom))
    return positions.table(design, positions.Options(preset=house.positions))


# ------------------------------------------------------------------------------------------------- the two lists by themselves
class ListWindow(QtWidgets.QDialog):
    """The bill of materials or the pick-and-place list: a table to look at, how it is made, Save and Copy."""

    TITLES = {"bom": tr("Bill of Materials"), "positions": tr("Pick-and-Place List")}

    def __init__(self, design, kind, start_folder, parent=None, name=""):
        super().__init__(parent)
        self.design, self.kind, self.start, self.name = design, kind, start_folder, name or design.name
        self.setObjectName("Fission180ElecList_" + kind)
        self.setWindowTitle(tfmt("{title}: {name}", title=self.TITLES[kind], name=self.name))
        over = QtWidgets.QVBoxLayout(self)
        line = QtWidgets.QHBoxLayout()
        line.addWidget(QtWidgets.QLabel(tr("Columns for")))
        self.preset = QtWidgets.QComboBox()
        self.preset.setObjectName("Fission180ElecListPreset")
        for key, one in (bom if kind == "bom" else positions).PRESETS.items():
            self.preset.addItem(one.title, key)
        line.addWidget(self.preset)
        self.boxes = {}

        def box(name, words, tip):
            made = QtWidgets.QCheckBox(words)
            made.setObjectName("Fission180ElecList_%s_%s" % (kind, name))
            made.setToolTip(tip)
            made.toggled.connect(self.fill)
            line.addWidget(made)
            self.boxes[name] = made

        if kind == "bom":
            box("each", tr("A line for every part"), tr("Else equal parts share a line"))
            box("fitted", tr("Only parts that are fitted"), tr("Leaves out what is marked as not to be fitted (DNP)"))
        else:
            box("inch", tr("Inches"), tr("Else millimetres"))
            box("smd", tr("Without through-hole parts"), tr("Most machines place only parts that sit on the surface"))
            box("fitted", tr("Only parts that are fitted"), tr("Leaves out what is marked as not to be fitted (DNP)"))
        line.addStretch(1)
        layout_items.add_layout(over, line)
        self.table = _table("Fission180ElecListTable", [["", ""]])
        over.addWidget(self.table, 1)
        self.note = QtWidgets.QLabel("")
        self.note.setObjectName("Fission180ElecListNote")
        self.note.setWordWrap(True)
        over.addWidget(self.note)
        line = QtWidgets.QHBoxLayout()
        self.said = QtWidgets.QLabel("")
        self.said.setObjectName("Fission180ElecListSaid")
        self.said.setWordWrap(True)
        line.addWidget(self.said, 1)
        for name, words, call in (("Copy", tr("Copy"), self.copy), ("Save", tr("Save..."), self.save), ("Close", tr("Close"), self.reject)):
            button = QtWidgets.QPushButton(words)
            button.setObjectName("Fission180ElecList" + name)
            button.setAutoDefault(False)
            button.clicked.connect(call)
            line.addWidget(button)
        layout_items.add_layout(over, line)
        self.preset.currentIndexChanged.connect(self.fill)
        self.fill()
        self.resize(860, 480)

    def say_wrong(self, text):
        self.said.setStyleSheet("color: %s;" % _red())
        self.said.setText(text)

    def options(self):
        on = {name: box.isChecked() for name, box in self.boxes.items()}
        if self.kind == "bom":
            made = bom.Options(preset=self.preset.currentData())
            if on["each"]:
                made.group = ()
            if on["fitted"]:
                made.unfitted = "leave out"  # no-tr
            return made
        made = positions.Options(preset=self.preset.currentData(), unit="inch" if on["inch"] else "mm")
        made.without_through_hole = on["smd"]
        if on["fitted"]:
            made.unfitted = False
        return made

    def _what(self):
        return bom if self.kind == "bom" else positions

    @_guarded
    def fill(self, *_args):
        options = self.options()
        self.rows = self._what().table(self.design, options)
        fill_table(self.table, self.rows)
        words = []
        if self.kind == "bom":
            found = bom.rows(self.design, options)
            parts = sum(one.quantity for one in found if one.fitted)
            left = sum(one.quantity for one in found if not one.fitted)
            lines, buy = trn("{n} line", "{n} lines", len(found)), trn("{n} part", "{n} parts", parts)
            if left:
                words.append(tr("{lines}, {parts} to buy, {count} not fitted.", lines=lines, parts=buy, count=left))
            else:
                words.append(tr("{lines}, {parts} to buy.", lines=lines, parts=buy))
        else:
            parts = trn("{n} part", "{n} parts", len(self.rows) - 1)
            if options.unit == "inch":
                words.append(tr("{parts}. Measured from the page's corner in inches, seen from above; turned counterclockwise.", parts=parts))
            else:
                words.append(tr("{parts}. Measured from the page's corner in millimetres, seen from above; turned counterclockwise.", parts=parts))
        preset = self._what().PRESETS[options.preset]
        if not preset.sure:
            words.append(tr("The columns' names for {maker} are our best guess: compare them with the sample on its website.", maker=preset.title))
        self.note.setText(tjoin(" ", words))
        self.said.setText("")

    @_guarded
    def copy(self, *_args):
        """For a spreadsheet: tabs between the cells."""
        clean = lambda cell: str(cell).replace("\t", " ").replace("\n", " ")  # noqa: E731
        lines = [[bom.safe_cell(clean(cell)) for cell in line] if number else line for number, line in enumerate(self.rows)]
        QtWidgets.QApplication.clipboard().setText("\n".join("\t".join(str(cell) for cell in line) for line in lines))
        self.said.setStyleSheet("")
        self.said.setText(tr("Copied: paste it into a spreadsheet."))

    @_guarded
    def save(self, *_args):
        last = "bom" if self.kind == "bom" else "pick-and-place"
        start = os.path.join(self.start, "%s-%s.csv" % (fab.gerber.safe_name(self.name), last))
        path = export_ui._save_dialog(tr("Save Bill of Materials") if self.kind == "bom" else tr("Save Pick-and-Place List"), start, tr("Table (*.csv);;Text (*.txt)"))
        if not path:
            return
        if not os.path.splitext(path)[1]:
            path += ".csv"
        options = self.options()
        if path.lower().endswith(".txt"):
            options.format = "text"
        text = self._what().text(self.design, options)
        together.write({path: text.encode("utf-8", "replace")})
        self.said.setStyleSheet("")
        self.said.setText(tr("Saved: {file}", file=path))


# ------------------------------------------------------------------------------------------------- opening them
def _folder_of(obj):
    from . import manufacture_ui

    return manufacture_ui.default_folder(obj.Document)


def _key(obj):
    return "%s/%s" % (obj.Document.Name, obj.Name)


def _settle(obj):
    """What a tool in hand has not finished is left as Esc would, and the design read."""
    from . import electronics_pcb_ui

    page = electronics_pcb_ui.page_of(obj)
    if page is not None and page.canvas.tool is not page.canvas.idle:
        page.canvas.cancel()
    return electronics.read(obj)


def open_fabrication(obj):
    """Fills the pours for the files, checks the board (Cancel: goes on without the check, and says so), then the window."""
    from .progress_window import ProgressWindow

    design = _settle(obj)
    waiting = ProgressWindow(tr("Making the files and checking the board..."), cancel=tr("Skip the Check"), name="Fission180ElecChecking", after_ms=400)

    def tell(done, *_what):
        waiting.set(0.4 + 0.6 * done)
        waiting.pump()

    def step(done):
        waiting.set(done)
        waiting.pump()

    try:
        step(0)
        order = fab_view.Order(design, obj.Label)
        step(0.1)
        order.files()
        step(0.2)
        order.sheets()
        order.as_made("top")
        step(0.3)
        pdf = drawing_pdf(order.sheets(), order.name)
        tell(0)
        order.look_over(tell, waiting.cancelled)
    finally:
        waiting.close()
    folder = FOLDERS.get(_key(obj)) or os.path.join(_folder_of(obj), "%s fabrication" % fab.gerber.safe_name(obj.Label))
    return _keep(FabricationWindow(order, folder, Gui.getMainWindow(), _key(obj), pdf))


def open_list(obj, kind):
    return _keep(ListWindow(_settle(obj), kind, _folder_of(obj), Gui.getMainWindow(), obj.Label))


class _Command(electronics_ui.Command):
    def why(self):
        return "" if electronics_ui.active_design() is not None else electronics_ui.NO_DESIGN

    def run(self):
        obj = electronics_ui.active_design()
        QtCore.QTimer.singleShot(0, lambda: self._later(obj))  # (when the menu it came from is gone)

    def _later(self, obj):
        try:
            self.open(obj)
        except ValueError as exc:
            from . import commands

            commands.tell(str(exc))
        except Exception as exc:
            warn("%s failed: %s" % (self.label, exc))


class FabricationCommand(_Command):
    label = tr("Export Gerber, NC Drill, Assembly and Drawing Outputs")
    tip = tr("The files a board maker needs, each shown as the maker will see it, before they are saved")
    icon = "elec_gerber"

    def open(self, obj):
        open_fabrication(obj)


class PreviewCommand(FabricationCommand):
    label = tr("CAM Preview")
    tip = tr("Every layer and the finished board as the maker will see them, read back from the files")
    icon = "elec_cam_preview"


class BomCommand(_Command):
    label = tr("Bill of Materials")
    tip = tr("Which parts to buy and how many: a table to look at, then a file for a spreadsheet or a maker")
    icon = "elec_bom"

    def open(self, obj):
        open_list(obj, "bom")


class PositionsCommand(_Command):
    label = tr("Pick-and-Place List")
    tip = tr("Where each part sits and how it is turned, for a maker who also solders the parts on")
    icon = "elec_positions"

    def open(self, obj):
        open_list(obj, "positions")


COMMANDS = {
    "Fission180_ElecFabrication": FabricationCommand,
    "Fission180_ElecCamPreview": PreviewCommand,
    "Fission180_ElecBom": BomCommand,
    "Fission180_ElecPositions": PositionsCommand,
}
