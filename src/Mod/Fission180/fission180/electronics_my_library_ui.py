# SPDX-License-Identifier: LGPL-2.1-or-later
"""The window's side of the electronic half of My Library: a part's picture, putting it into a design, "Copy to My Library", and
"Libraries on This Computer" (which libraries are searched). The work is in electronics_my_library.py."""

import os

import FreeCAD as App
import FreeCADGui as Gui

from . import electronics, electronics_ui, layout_items, my_library, typed_number, warn
from . import electronics_draw as draw
from . import electronics_my_library as elec
from . import electronics_sch_draw as sch_draw
from . import my_library_core as core
from .compat import QtCore, QtGui, QtWidgets
from .ecad import lib_ops, parts
from .ecad.model import Fact, told
from .electronics_library_panels import LibForm
from .electronics_pcb_dialogs import Window
from .electronics_pcb_panels import Row
from .electronics_sch_panels import _label, footprint_scene
from .my_library_core import LibraryError
from .i18n import tjoin, tr

ROLE = QtCore.Qt.UserRole
_pictures = {}


# ------------------------------------------------------------------------------------------------- a part's picture
def picture(entry, size=256):
    """The symbol, and its footprint small in the corner, as a QImage; None when it cannot be drawn."""
    stamp = os.stat(entry.path).st_mtime_ns if entry.path and os.path.exists(entry.path) else 0
    key = (entry.key, stamp, size, draw.Palette().colour("paper").rgba())
    if key not in _pictures:
        thing = elec.thing_of(entry) if entry.origin == core.FISSION else elec.SHELVES.fetch(elec._row_of(entry))
        symbol, footprint = elec.drawings(thing, [parts.library()])
        while len(_pictures) > 400:
            _pictures.pop(next(iter(_pictures)))
        _pictures[key] = _drawn(symbol, footprint, size)
    return _pictures[key]


def _drawn(symbol, footprint, size):
    image = QtGui.QImage(size, size, QtGui.QImage.Format_ARGB32)
    palette = draw.Palette()
    image.fill(palette.colour("paper"))
    painter = QtGui.QPainter(image)
    try:
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        high = size if footprint is None else int(size * 0.62)
        if symbol is not None:
            _fit(painter, sch_draw.symbol_scene(symbol), QtCore.QRect(0, 0, size, high), 2.2e-5 * size / 256, palette)
        if footprint is not None:
            _fit(painter, footprint_scene(footprint), QtCore.QRect(0, high, size, size - high), 6e-5 * size / 256, palette)
    finally:
        painter.end()
    return image


def _fit(painter, scene, rect, limit, palette):
    box = scene.bounds()
    if box is None:
        return
    view = draw.View.around(box, rect.width(), rect.height(), max(4, rect.height() // 14))
    if view.scale > limit:
        x1, y1, x2, y2 = box
        view = draw.View(limit, (x1 + x2) / 2 - rect.width() / 2 / limit, (y1 + y2) / 2 - rect.height() / 2 / limit)
    painter.save()
    painter.setClipRect(rect)
    painter.translate(rect.topLeft())
    draw.paint_scene(painter, scene, view, rect.width(), rect.height(), palette)
    painter.restore()


# ------------------------------------------------------------------------------------------------- into a design
def insert(entry, doc):
    """With an electronics design: the part on the schematic's pointer. Without one: its 3D model as a component, then Move."""
    from . import commands, exchange_ui, transactions, versions_ui

    doc = doc or App.ActiveDocument or App.newDocument("Design")
    if versions_ui.version_of(doc):
        raise LibraryError(tr("This is an older version opened read-only: nothing can be inserted here."))
    thing = elec.thing_of(entry)
    if electronics.designs(doc):
        obj = electronics_ui.active_design(doc)
        if not electronics_ui.show_design(obj, "elec_schematic"):
            raise LibraryError(tr("The schematic could not be opened."))
        page = electronics_ui.editor("elec_schematic")
        if page is None or page.place_component(thing) is None:
            raise LibraryError(tr("{part} cannot be placed: the schematic says why.", part=entry.name))
        return None
    if not commands.finish_open_dialog():
        return None
    App.setActiveDocument(doc.Name)
    comp = elec.as_component(doc, thing, entry.name)
    transactions.close(doc)
    exchange_ui.place_after(doc.Name, comp.Name)
    return comp


# ------------------------------------------------------------------------------------------------- Copy to My Library
def copy_form(page):
    """The Library tab's "Copy to My Library": what is known about the part, then it is written."""
    part, design = page.part, page.design
    why = lib_ops.why_not(design, part)
    if why:
        raise LibraryError(why)
    license_, source = lib_ops.origin_of(design, part)
    how = {"category": part.category, "supplier": part.fields.get("Supplier", ""), "number": part.fields.get("MPN", ""), "license": license_, "source": source, "replace": False}

    def put(key):
        return lambda value: how.__setitem__(key, value)

    def rows():
        return [
            Row(tr("Category"), "text", how["category"], put("category"), hint=tr("Where it stands in My Library: Regulators, Connectors...")),
            Row(tr("Supplier"), "text", how["supplier"], put("supplier"), hint=tr("Whoever you buy it from")),
            Row(tr("Part number"), "text", how["number"], put("number")),
            Row(tr("License"), "text", how["license"], put("license"), hint=tr("As its maker says; left empty it shows “not stated”")),
            Row(tr("Source", about="who made a library part, where it was taken from"), "text", how["source"], put("source")),
            Row(tr("Replace the one that is there"), "bool", how["replace"], put("replace")),
            Row("", "info", tr("Every design can place it from there. This design keeps its own.")),
        ]

    def make():
        facts = {key: str(how[key]).strip() for key in ("category", "supplier", "number", "license", "source")}
        entries, notes = elec.keep(page.obj, [part.name], bool(how["replace"]), **facts)
        page.tell(told([Fact(tr("{part} is in My Library.", part=entries[0].name))] + list(notes)))

    return LibForm(page, "Fission180ElecLibKeep", tr("Copy {part} to My Library", part=part.name), rows, make, tr("Copy")).show_()


# ------------------------------------------------------------------------------------------------- which libraries
class LibrariesWindow(Window):
    """Libraries on This Computer: each switched on or off, further ones added. What is changed holds at once."""

    def __init__(self, parent=None):
        super().__init__(parent or Gui.getMainWindow(), "Fission180ElecLibraries", tr("Libraries on This Computer"), tr("Close"))
        self.buttons.button(QtWidgets.QDialogButtonBox.Cancel).hide()
        self.over.addWidget(_label(tr("Place Component searches the ticked ones. A part you place is copied into your design. Only My Library is ever written to."), quiet=True))
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180ElecLibrariesList")
        self.tree.setHeaderLabels([tr("Library"), tr("Parts")])
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeToContents)
        self.tree.setUniformRowHeights(True)
        self.over.addWidget(self.tree, 1)
        self.words = _label("", quiet=True)
        self.words.setObjectName("Fission180ElecLibrariesWords")
        self.over.addWidget(self.words)
        row = QtWidgets.QHBoxLayout()
        self.keys = {}
        for name, text, tip, run in (
            ("File", tr("Add File..."), tr("A library of KiCad's (.kicad_sym) or EAGLE's (.lbr); it stays where it is"), self.add_file),
            ("Folder", tr("Add Folder..."), tr("A folder with KiCad's libraries: a team's, a downloaded collection; it stays where it is"), self.add_folder),
            ("Off", tr("Take Off the List"), tr("The files stay as they are"), self.drop),
            ("Show", tr("Show Folder"), tr("In the file manager"), self.show_folder),
        ):
            button = self.keys[name] = QtWidgets.QPushButton(text)
            button.setObjectName("Fission180ElecLibraries" + name)
            button.setToolTip(tip)
            button.setAutoDefault(False)
            button.clicked.connect(lambda *_, run=run: self._run(run))
            row.addWidget(button)
        layout_items.add_layout(self.over, row)
        self.finish()
        self.resize(560, 460)
        self.tree.itemChanged.connect(self._ticked)
        self.tree.itemExpanded.connect(self._opened)
        self.tree.currentItemChanged.connect(lambda *_: self._chosen())
        self._clock = QtCore.QTimer(self)
        self._clock.setInterval(120)
        self._clock.timeout.connect(self._going)
        elec.on_new(self.fill)
        self.fill()
        elec.look()
        self._going()

    def done(self, result):
        elec.forget(self.fill)
        self._clock.stop()
        super().done(result)

    def _run(self, run):
        self.say_wrong("")
        try:
            run()
        except ValueError as exc:
            self.say_wrong(str(exc))
        except Exception as exc:
            warn("libraries: %s" % exc)
            self.say_wrong(tr("That did not go: {error}", error=str(exc)))

    def fill(self):
        """The list as it is now; what is open and chosen stays."""
        heads = [self.tree.topLevelItem(n) for n in range(self.tree.topLevelItemCount())]
        opened = {one.data(0, ROLE)[0] for one in heads if one.isExpanded()}
        now = self.tree.currentItem()
        chosen, spot = now.data(0, ROLE) if now is not None else None, self.tree.verticalScrollBar().value()
        self.tree.blockSignals(True)
        try:
            self.tree.clear()
            for place in elec.places():
                item = QtWidgets.QTreeWidgetItem([place.title, self._count(place)])
                item.setData(0, ROLE, (place.key, ""))
                item.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsUserCheckable)
                off = place.off & set(place.names())
                item.setCheckState(0, QtCore.Qt.Unchecked if not place.on else QtCore.Qt.PartiallyChecked if off else QtCore.Qt.Checked)
                item.setToolTip(0, tjoin("\n", [str(place.path)] + ([tr("Read only")] if not place.own else []) + place.problems[:5]))
                if place.names():
                    item.setChildIndicatorPolicy(QtWidgets.QTreeWidgetItem.ShowIndicator)
                self.tree.addTopLevelItem(item)
                if place.key in opened:
                    self._children(item, place)
                    item.setExpanded(True)
                if chosen is not None and chosen[0] == place.key:
                    self.tree.setCurrentItem(next((item.child(n) for n in range(item.childCount()) if chosen[1] and item.child(n).data(0, ROLE) == chosen), item))
        finally:
            self.tree.blockSignals(False)
        self.tree.verticalScrollBar().setValue(spot)
        self._chosen()

    @staticmethod
    def _count(place):
        if place.missing:
            return tr("empty", about="a library without parts") if place.own else tr("not there")
        if not place.on:
            return tr("off", about="a library that is not searched")
        if not place.ready:
            return tr("not read yet")
        return typed_number.counted(sum(1 for row in place.rows if row.library not in place.off))

    def _children(self, item, place):
        if item.childCount():
            return
        count = {}
        for row in place.rows:
            count[row.library] = count.get(row.library, 0) + 1
        for name in place.names():
            child = QtWidgets.QTreeWidgetItem([name, str(count[name]) if name in count else tr("footprints")])
            child.setData(0, ROLE, (place.key, name))
            child.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsUserCheckable)
            child.setCheckState(0, QtCore.Qt.Checked if place.on and name not in place.off else QtCore.Qt.Unchecked)
            item.addChild(child)

    def _opened(self, item):
        place = self._place(item)
        self.tree.blockSignals(True)
        try:
            if place is not None:
                self._children(item, place)
        finally:
            self.tree.blockSignals(False)

    @staticmethod
    def _place(item):
        key = item.data(0, ROLE)[0] if item is not None else None
        return next((one for one in elec.places() if one.key == key), None)

    def _ticked(self, item, _column):
        key, library = item.data(0, ROLE)
        on = item.checkState(0) != QtCore.Qt.Unchecked
        # (after the tree is done with the click: the list is filled anew)
        QtCore.QTimer.singleShot(0, lambda: self._switch(key, on, library or None))

    def _switch(self, key, on, library):
        def run():
            elec.switch(key, on, library)
            elec.look()
            self._going()

        try:
            self._run(run)
        except RuntimeError:
            pass  # (closed meanwhile)

    def _chosen(self):
        place = self._place(self.tree.currentItem())
        self.keys["Off"].setEnabled(place is not None and place.key != elec.MINE and not place.key.startswith("kicad:"))
        self.keys["Show"].setEnabled(place is not None)
        if place is not None and not self._clock.isActive():
            self.words.setText(tjoin("\n", [str(place.path)] + ([] if place.own and place.missing else place.problems[:3])))

    def _going(self):
        """How far the reading is."""
        now = elec.progress()
        if now is None:
            self._clock.stop()
            self.words.setText("")
            self._chosen()
            return
        self.words.setText(tr("Reading, {percent} %: {library}", percent=round(100 * now[0]), library=now[1]) if now[1] else tr("Reading..."))
        if not self._clock.isActive():
            self._clock.start()

    def _add(self, path):
        if path:
            place = elec.add_place(path)
            elec.look()
            self._going()
            for n in range(self.tree.topLevelItemCount()):
                if self.tree.topLevelItem(n).data(0, ROLE)[0] == place.key:
                    self.tree.setCurrentItem(self.tree.topLevelItem(n))

    def add_file(self, path=None):
        self._add(path or QtWidgets.QFileDialog.getOpenFileName(self, tr("Add Library"), "", tr("Libraries of KiCad and EAGLE (*.kicad_sym *.lbr)"))[0])

    def add_folder(self, path=None):
        self._add(path or QtWidgets.QFileDialog.getExistingDirectory(self, tr("Add Library Folder")))

    def drop(self):
        place = self._place(self.tree.currentItem())
        if place is not None:
            elec.drop_place(place.key)

    def show_folder(self):
        place = self._place(self.tree.currentItem())
        if place is None:
            return
        folder = str(place.path if place.path.is_dir() else place.path.parent)
        if place.own:
            os.makedirs(my_library.electronics_folder(), exist_ok=True)
            folder = my_library.electronics_folder()
        if not os.path.isdir(folder):
            raise LibraryError(tr("{folder} is not there.", folder=folder))
        from . import export_ui

        export_ui.open_folder(folder)  # (the Quest has no file browser: it says where the folder is)


def show_libraries(parent=None):
    window = LibrariesWindow(parent)
    window.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    window.setModal(True)
    window.show()
    return window
