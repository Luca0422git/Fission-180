# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Library editor's panels: the list of parts, the part's data, its pins / pads / 3D model, what is connected; and its small
windows. Rows to type in are electronics_pcb_panels.Row in an Inspector, as on the board."""

from . import electronics_library as library
from . import electronics_library_draw as lib_draw
from . import layout_items, warn
from .compat import QtCore, QtWidgets
from .ecad import lib_ops, spice_design
from .ecad import model as m
from .electronics_canvas import fill_menu
from .electronics_pcb_dialogs import Form, Window
from .electronics_pcb_panels import MIXED, Inspector, Row
from .electronics_sch_panels import STYLE, Picture, _label

ROLE = QtCore.Qt.UserRole
MM = 1_000_000
KINDS = [
    ("Input", "input"), ("Output", "output"), ("Both ways", "bidirectional"), ("Three states", "tri_state"), ("Passive", "passive"),
    ("Supply in", "power_in"), ("Supply out", "power_out"), ("Open collector", "open_collector"), ("Open emitter", "open_emitter"),
    ("Not connected", "no_connect"), ("Free", "free"), ("Not said", "unspecified"),
]
SIDES = [("Left", "left"), ("Right", "right"), ("Top", "top"), ("Bottom", "bottom")]
SHAPES = [
    ("Line", "line"), ("Inverted", "inverted"), ("Clock", "clock"), ("Inverted clock", "inverted_clock"), ("Input low", "input_low"), ("Clock low", "clock_low"),
    ("Output low", "output_low"), ("Falling clock", "edge_clock_high"), ("Not logic", "non_logic"),
]
PAD_KINDS = [("smd", "SMD"), ("thru", "PTH (plated hole)"), ("npth", "Hole without copper")]
PAD_SHAPES = [("roundrect", "Rounded corners"), ("rect", "Rectangle"), ("circle", "Circle"), ("oval", "Oval")]
NOT_SAID = "not stated"


def _button(text, tip, run, name=""):
    made = QtWidgets.QPushButton(text)
    made.setToolTip(tip)
    made.setObjectName("Fission180ElecLib" + (name or text.replace(" ", "").replace(".", "")))
    made.clicked.connect(lambda *_: _run(run))
    return made


def _run(run):
    try:
        run()
    except Exception as exc:
        warn("electronics library: %s" % exc)


def _table(names, stretch):
    table = QtWidgets.QTableWidget(0, len(names))
    table.setHorizontalHeaderLabels(names)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(24)
    table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
    head = table.horizontalHeader()
    for n in range(len(names)):
        head.setSectionResizeMode(n, QtWidgets.QHeaderView.Stretch if n == stretch else QtWidgets.QHeaderView.Interactive)
    return table


# ------------------------------------------------------------------------------------------------- the list
class ListPanel(QtWidgets.QWidget):
    """The design's own parts and Fission 180's: search, category, look, edit."""

    def __init__(self, page):
        super().__init__()
        self.page, self.shown = page, None
        self.setObjectName("Fission180ElecLibList")
        self.setStyleSheet(STYLE)
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(8, 8, 8, 8)
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180ElecLibSearch")
        self.search.setPlaceholderText("Search: led 0805, op amp, usb...")
        self.search.setClearButtonEnabled(True)
        self.category = QtWidgets.QComboBox()
        self.category.setObjectName("Fission180ElecLibCategory")
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180ElecLibTree")
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setUniformRowHeights(True)
        self.tree.setTextElideMode(QtCore.Qt.ElideRight)
        self.tree.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.symbol, self.footprint = Picture(high=90), Picture(high=90, limit=4e-5)
        self.words = _label("", quiet=True)
        self.words.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        over.addWidget(self.search)
        over.addWidget(self.category)
        over.addWidget(self.tree, 3)
        both = QtWidgets.QHBoxLayout()
        both.addWidget(self.symbol)
        both.addWidget(self.footprint)
        layout_items.add_layout(over, both, 1)
        over.addWidget(self.words)
        row = QtWidgets.QHBoxLayout()
        self.new = _button("New Part", "A part of your own: symbol, footprint, 3D model", page.new_component)
        self.edit = _button("Edit a Copy", "Fission 180's own parts stay as they are: a copy of it is yours to change", self._edit, "Edit")
        self.more = QtWidgets.QPushButton("More")
        self.more.setObjectName("Fission180ElecLibMore")
        self.more.setToolTip("Variants, import, export, updates")
        menu = QtWidgets.QMenu(self.more)
        menu.setToolTipsVisible(True)
        menu.aboutToShow.connect(lambda: (menu.clear(), fill_menu(menu, page.list_menu())))
        self.more.setMenu(menu)
        for one in (self.new, self.edit, self.more):
            row.addWidget(one)
        layout_items.add_layout(over, row)
        self._late = QtCore.QTimer(self)
        self._late.setSingleShot(True)
        self._late.setInterval(120)
        self._late.timeout.connect(self.fill)
        self.search.textChanged.connect(lambda *_: self._late.start())
        self.search.returnPressed.connect(self.fill)
        self.category.activated.connect(lambda *_: self.fill())
        self.tree.currentItemChanged.connect(lambda now, _old: self._chosen(now))
        self.tree.itemActivated.connect(lambda *_: _run(self._edit))
        self.tree.customContextMenuRequested.connect(self._menu)

    def _menu(self, at):
        menu = QtWidgets.QMenu(self)
        menu.setToolTipsVisible(True)
        fill_menu(menu, self.page.list_menu())
        menu.exec(self.tree.viewport().mapToGlobal(at))
        menu.deleteLater()

    def refresh(self):
        """After a change of the design: the list only when something in it is new."""
        design = self.page.design
        state = [(one.name, getattr(one.thing, "description", ""), len(one.gaps)) for one in lib_ops.entries(design, "", "In this design")]
        if state != self.shown:
            self.shown = state
            self.fill()
        else:
            self._told()

    def fill(self):
        self._late.stop()
        design, text = self.page.design, self.search.text().strip()
        now = self.category.currentData()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem("All categories", None)
        for name in lib_ops.categories(design):
            self.category.addItem(name, name)
        self.category.setCurrentIndex(max(0, self.category.findData(now)))
        self.category.blockSignals(False)
        found = lib_ops.entries(design, text, self.category.currentData())
        self.tree.blockSignals(True)
        try:
            self.tree.clear()
            heads, chosen = {}, None
            for entry in found:
                head = heads.get(entry.group)
                if head is None:
                    head = heads[entry.group] = QtWidgets.QTreeWidgetItem([entry.group])
                    head.setFlags(QtCore.Qt.ItemIsEnabled)
                    self.tree.addTopLevelItem(head)
                label = entry.name + (" (symbol)" if entry.kind == "symbol" else " (footprint)" if entry.kind == "footprint" else "")
                item = QtWidgets.QTreeWidgetItem([label])
                item.setData(0, ROLE, (entry.kind, entry.name, entry.own))
                bad = [words for serious, words in entry.gaps if serious]
                item.setToolTip(0, "\n".join([getattr(entry.thing, "description", "")] + bad).strip())
                if bad:
                    item.setText(0, label + "  - not finished")
                head.addChild(item)
                if entry.kind == "part" and entry.name == self.page.name:
                    chosen = item
            for name, head in heads.items():
                head.setText(0, "%s (%d)" % (name, head.childCount()))
                head.setExpanded(bool(text) or name == "In this design" or len(heads) == 1)
            if chosen is not None:
                chosen.parent().setExpanded(True)
                self.tree.setCurrentItem(chosen)
        finally:
            self.tree.blockSignals(False)
        self._told("" if found else "Nothing found for %s." % text)

    def entry(self):
        """("part"/"symbol"/"footprint", name, own) that is chosen, or None."""
        item = self.tree.currentItem()
        return item.data(0, ROLE) if item is not None else None

    def _chosen(self, item):
        entry = item.data(0, ROLE) if item is not None else None
        if entry is not None and entry[0] == "part":
            self.page.show_part(entry[1])
        self._told()

    def _told(self, words=""):
        """The two small pictures and what is known of the part."""
        page, entry = self.page, self.entry()
        symbol = footprint = None
        self.edit.setEnabled(page.part is not None)
        self.edit.setText("Edit" if page.is_own() else "Edit a Copy")
        try:
            if entry is not None and entry[0] != "part":
                many = page.design.library.symbols if entry[0] == "symbol" else page.design.library.footprints
                one = next((one for one in many if one.id == entry[1]), None)
                symbol, footprint = (one, None) if entry[0] == "symbol" else (None, one)
                words = "" if one is None else "%s\nNo part uses it.\n%s" % (one.id, origin_words(page.design, one))
            elif page.part is not None:
                symbol, footprint = page.symbol, page.footprint
                lines = [page.part.description or page.part.name] + ([page.part.footprint.split(":")[-1]] if page.part.footprint else ["No footprint"])
                words = words or "\n".join(lines + [origin_words(page.design, page.part)])
            self.symbol.show_scene(lib_draw.symbol_scene(symbol) if symbol is not None else None, "No symbol")
            self.footprint.show_scene(lib_draw.footprint_scene(footprint) if footprint is not None else None, "No footprint")
        except Exception as exc:
            warn("electronics library, preview: %s" % exc)
        self.words.setText(words or "Choose a part to look at it, or make one of your own.")

    def _edit(self):
        if self.page.part is None:
            return
        if self.page.is_own():
            self.page.show_panel(self.page.about)
        else:
            self.page.edit_copy()

    def choose(self, name):
        """The part of that name (tests, the menu)."""
        for n in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(n)
            for k in range(head.childCount()):
                data = head.child(k).data(0, ROLE)
                if data and data[1] == name:
                    head.setExpanded(True)
                    self.tree.setCurrentItem(head.child(k))
                    return True
        return False


def origin_words(design, one):
    license_, source = lib_ops.origin_of(design, one)
    return "License: %s\nSource: %s" % (license_ or NOT_SAID, source or NOT_SAID)


# ------------------------------------------------------------------------------------------------- the part's data
class PartPanel(QtWidgets.QWidget):
    """Name, value, maker, license... of the part that shows, what it still lacks, and Place."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setObjectName("Fission180ElecLibPart")
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(0, 0, 0, 0)
        self.box = Inspector(page)
        over.addWidget(self.box, 1)
        self.state = _label("")
        self.state.setObjectName("Fission180ElecLibGaps")
        self.state.setContentsMargins(10, 0, 10, 0)
        over.addWidget(self.state)
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(8, 0, 8, 8)
        self.place = _button("Place in Schematic", "It hangs on the pointer in the schematic", page.place_it, "Place")
        self.update_ = _button("Update Placed", "The ones that are placed become what the library has now", page.update_placed, "Update")
        row.addWidget(self.place)
        row.addWidget(self.update_)
        layout_items.add_layout(over, row)

    def refresh(self):
        page, part = self.page, self.page.part
        if part is None:
            self.box.show_rows("No part chosen", [Row("", "info", "Choose one in the Library, or make a new one.")])
            self.state.setText("")
            self.place.setEnabled(False)
            self.update_.setEnabled(False)
            return
        mine = page.is_own()
        license_, source = lib_ops.origin_of(page.design, part)

        def row(label, key, value, hint="", name=""):
            return Row(label, "text", value, (lambda text, key=key: page.step(name or label, lib_ops.set_info, key, text)) if mine else None, hint=hint)

        rows = [
            Row("Name", "text", part.name, page.rename_to if mine else None),
            row("Description", "description", part.description),
            row("Value", "value", part.value, "What a placed one shows: 10k, LM317..."),
            row("Prefix", "prefix", m.field_value(page.symbol, "Reference") if page.symbol is not None else "", "The letters before the number: R, U, J..."),
            row("Category", "category", part.category),
            row("Manufacturer", "Manufacturer", part.fields.get("Manufacturer", "")),
            row("Part number", "MPN", part.fields.get("MPN", ""), "The maker's own number (MPN), for the parts list"),
            row("Data sheet", "datasheet", part.datasheet, "A web address or a file"),
        ]
        rows += [row(name, name, text) for name, text in part.fields.items() if name not in lib_ops.FIELDS]
        if mine:
            rows.append(Row("Add Attribute...", "button", apply=page.add_attribute, hint="A further field of your own"))
        rows += [
            Row("Where it is from", "head"),
            row("License", "license", license_, "Under which license it may be used and passed on. Empty: shown as not stated"),
            row("Source", "source", source, "Who drew it, or where it was taken from. Empty: shown as not stated"),
            row("Checked with", "facts", part.source, "Where its pins and sizes are from: the data sheet, its page"),
            Row("Simulation", "head"),
            Row("SPICE", "info", spice_words(part.spice), hint=spice_design.says(part.spice.get("card"))),
        ]
        if mine:
            rows.append(Row("Simulation Model...", "button", apply=lambda: SpiceWindow(page).show_()))
        self.box.show_rows(part.name + ("" if mine else " (Fission 180's own: edit a copy)"), rows)
        gaps = lib_ops.gaps(page.design, part) if mine else []
        bad = [text for serious, text in gaps if serious]
        words = ["Not finished: " + " ".join(bad)] if bad else ["Ready to place."]
        words += [text for serious, text in gaps if not serious]
        self.state.setText("\n".join(words))
        self.state.setStyleSheet("color: #ffb74d;" if bad else "")
        self.place.setEnabled(not bad)
        self.place.setToolTip(" ".join(bad) or "It hangs on the pointer in the schematic")
        count = len(lib_ops._placed(page.design, part)) if mine else 0
        self.update_.setEnabled(bool(count) and not bad)
        self.update_.setToolTip("%d placed: they become what the library has now" % count if count else "None of them is placed.")

    def look(self, label):
        """The row is ready to type in."""
        for box in self.box.boxes:
            if box.property("fission180Row") == label:
                box.setFocus()
                if hasattr(box, "selectAll"):
                    box.selectAll()
                self.box.ensureWidgetVisible(box)
                return box
        return None


def spice_words(spice):
    if not spice:
        return "none: the simulation leaves it out"
    return "%s, pins %s%s" % (spice["device"], " ".join(spice["pins"]), ", model %s" % spice["model"] if spice.get("model") else "")


# ------------------------------------------------------------------------------------------------- the pins
class _Choices(QtWidgets.QStyledItemDelegate):
    """A cell with a list to choose from."""

    def __init__(self, table, choices):
        super().__init__(table)
        self.choices = choices

    def createEditor(self, parent, _option, _index):
        box = QtWidgets.QComboBox(parent)
        for text, value in self.choices:
            box.addItem(text, value)
        box.activated.connect(lambda *_: (self.commitData.emit(box), self.closeEditor.emit(box)))
        return box

    def setEditorData(self, box, index):
        box.setCurrentIndex(max(0, box.findText(index.data() or "")))

    def setModelData(self, box, table, index):
        table.setData(index, box.currentText())


class PinsPanel(QtWidgets.QWidget):
    """The pins as a table: typing in it changes the symbol, the last line makes a new one."""

    KEYS = ("number", "name", "kind", "side")

    def __init__(self, page):
        super().__init__()
        self.page, self._filling = page, False
        self.setStyleSheet(STYLE)
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(8, 8, 8, 8)
        self.unit = QtWidgets.QComboBox()
        self.unit.activated.connect(lambda n: page.show_unit(n + 1))
        over.addWidget(self.unit)
        self.table = _table(["Pin", "Name", "Kind", "Side"], 1)
        self.table.setObjectName("Fission180ElecLibPins")
        for column, wide in ((0, 48), (2, 92), (3, 62)):
            self.table.setColumnWidth(column, wide)
        self.table.setItemDelegateForColumn(2, _Choices(self.table, KINDS))
        self.table.setItemDelegateForColumn(3, _Choices(self.table, SIDES))
        self.table.cellChanged.connect(self._typed)
        self.table.itemSelectionChanged.connect(self._marked)
        over.addWidget(self.table, 3)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(_button("Paste Pins...", "A list from the data sheet or a spreadsheet: number, name, kind, side", lambda: PinsWindow(page).show_()))
        self.again = _button("Draw Box Again", "Every pin back to its place round the box; what you drew by hand stays", page.redraw_box)
        row.addWidget(self.again)
        layout_items.add_layout(over, row)
        self.box = Inspector(page)
        over.addWidget(self.box, 2)

    def refresh(self):
        page, symbol = self.page, self.page.symbol
        mine = page.is_own()
        self._filling = True
        try:
            units = symbol.units if symbol is not None else 1
            self.unit.setVisible(units > 1)
            if units > 1 and self.unit.count() != units:
                self.unit.clear()
                self.unit.addItems(["Unit %s" % (symbol.unit_names.get(str(n)) or n) for n in range(1, units + 1)])
            self.unit.setCurrentIndex(page.symbol_unit - 1)
            pins = list(enumerate(symbol.pins)) if symbol is not None else []
            self.rows = [n for n, pin in sorted(pins, key=lambda one: lib_ops.natural(one[1].number)) if pin.unit in (0, page.symbol_unit)]
            many = len(self.rows) + (1 if mine and page.part is not None else 0)
            self.table.setRowCount(many)
            kinds, sides = {v: t for t, v in KINDS}, {v: t for t, v in SIDES}
            for row in range(many):
                pin = symbol.pins[self.rows[row]] if row < len(self.rows) else None
                texts = ("", "", "", "") if pin is None else (pin.number, "" if pin.name == "~" else pin.name, kinds.get(pin.kind, pin.kind), sides[lib_ops.side_of(pin)])
                for column, text in enumerate(texts):
                    item = self.table.item(row, column)
                    if item is None:
                        item = QtWidgets.QTableWidgetItem()
                        self.table.setItem(row, column, item)
                    if item.text() != text:
                        item.setText(text)
                    flags = QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsEnabled
                    item.setFlags(flags | QtCore.Qt.ItemIsEditable if mine and (pin is not None or column < 2) else flags)
                    item.setToolTip("Type a number here for a new pin" if pin is None else "")
            self.mark(page.canvas.selection)
        finally:
            self._filling = False
        self.again.setEnabled(mine and bool(pins) and not lib_ops.draws_itself(symbol))
        self.again.setToolTip("Every pin back to its place round the box; what you drew by hand stays" if self.again.isEnabled() else "The box draws itself already.")
        self.look_at(page.canvas.selection)

    def _typed(self, row, column):
        if self._filling:
            return
        text = self.table.item(row, column).text().strip()
        QtCore.QTimer.singleShot(0, lambda: _run(lambda: self._take(row, column, text)))

    def _take(self, row, column, text):
        page = self.page
        if row >= len(self.rows):
            if text:
                page.do("Pin", lib_ops.add_pin, **({"number": text} if column == 0 else {"label": text}), unit=page.symbol_unit)
                self.table.setCurrentCell(self.table.rowCount() - 1, 0)
            return
        value = dict(KINDS).get(text, text) if column == 2 else dict(SIDES).get(text, text.lower()) if column == 3 else text
        if page.do("Pin", lib_ops.set_pin, self.rows[row], **{self.KEYS[column]: value}) is None:
            self.refresh()

    def _marked(self):
        if not self._filling:
            rows = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
            self.page.canvas.choose([("pin", self.rows[row]) for row in rows if row < len(self.rows)])

    def mark(self, keys):
        """The rows of what is chosen in the picture."""
        before, self._filling = self._filling, True
        try:
            want = {key[1] for key in keys if key[0] == "pin"}
            chosen = self.table.selectionModel()
            now = {self.rows[index.row()] for index in chosen.selectedRows() if index.row() < len(self.rows)}
            if want != now:
                chosen.clearSelection()
                for row, n in enumerate(self.rows):
                    if n in want:
                        chosen.select(self.table.model().index(row, 0), QtCore.QItemSelectionModel.Select | QtCore.QItemSelectionModel.Rows)
        finally:
            self._filling = before

    def look_at(self, keys):
        """The rows under the table: what the table has no room for."""
        page, symbol = self.page, self.page.symbol
        pins = [key[1] for key in keys if key[0] == "pin" and symbol is not None and key[1] < len(symbol.pins)]
        others = [key[1] for key in keys if key[0] == "graphic"]
        if others and not pins and symbol is not None:
            self.box.show_rows("%d drawing%s" % (len(others), "" if len(others) == 1 else "s"), page.graphic_rows(symbol, others))
            return
        if not pins:
            text = "Click a pin, or type in the table. The last line makes a new pin; the box draws itself." if page.is_own() else ""
            self.box.show_rows("No pin chosen", [Row("", "info", text)])
            return
        many = [symbol.pins[n] for n in pins]
        mine = page.is_own()

        def put(key):
            return (lambda value: page.step("Pin", lib_ops.set_pin, pins, **{key: value})) if mine else None

        rows = [
            Row("Drawn as", "choice", shared(p.shape for p in many), put("shape"), [(value, text) for text, value in SHAPES]),
            Row("Length", "choice", shared(p.length for p in many), put("length"), _lengths(many)),
            Row("Hidden", "bool", shared(p.hidden for p in many), put("hidden"), hint="A supply pin that is not drawn. It still needs its net"),
        ]
        if len(many) == 1:
            rows += [Row("X", "length", many[0].x, put("x")), Row("Y", "length", many[0].y, put("y"))]
        self.box.show_rows("Pin %s" % many[0].number if len(many) == 1 else "%d pins" % len(many), rows)


def _lengths(pins):
    steps = [(0, "None"), (2_540_000, "2.54 mm"), (5_080_000, "5.08 mm"), (7_620_000, "7.62 mm")]
    return steps + [(one, "%g mm" % (one / MM)) for one in sorted({p.length for p in pins} - {value for value, _t in steps})]


def shared(values):
    values = list(values)
    return values[0] if all(one == values[0] for one in values) else MIXED


# ------------------------------------------------------------------------------------------------- the pads
class PadsPanel(QtWidgets.QWidget):
    """Where the footprint is from, the chosen pads (or what the next one is like), outline and courtyard."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(8, 8, 8, 8)
        self.name = _label("")
        over.addWidget(self.name)
        grid = QtWidgets.QGridLayout()
        self.buttons = [
            _button("Generator...", "A package by its sizes, with its 3D shape: SOIC, QFN, header, chip...", page.generator),
            _button("Existing...", "A footprint that is in the library already", page.existing_footprint),
            _button("Outline...", "The part's body on the silkscreen and the document layer, with the courtyard round it", page.outline),
            _button("Courtyard", "The room the part takes: 0.25 mm round the pads and the outline", page.courtyard),
        ]
        for n, one in enumerate(self.buttons):
            grid.addWidget(one, n // 2, n % 2)
        layout_items.add_layout(over, grid)
        self.box = Inspector(page)
        over.addWidget(self.box, 1)

    def refresh(self):
        page, footprint = self.page, self.page.footprint
        mine = page.is_own()
        for one in self.buttons:
            one.setEnabled(mine)
        for one in self.buttons[2:]:
            one.setEnabled(mine and footprint is not None and bool(footprint.pads))
        if footprint is None:
            self.name.setText("No footprint yet." if page.part is None or not page.part.footprint else "%s is in no library here." % page.part.footprint)
        else:
            own = footprint.library != lib_ops.FISSION
            self.name.setText("%s, %d pads%s" % (footprint.name, len(footprint.pads), "" if own or not mine else ". Fission 180's own: it becomes a copy when you change it"))
        self.look_at(page.canvas.selection)

    def look_at(self, keys):
        page, footprint = self.page, self.page.footprint
        pads = [key[1] for key in keys if key[0] == "pad" and footprint is not None and key[1] < len(footprint.pads)]
        others = [key[1] for key in keys if key[0] == "graphic"]
        mine = page.is_own()
        if others and not pads and footprint is not None:
            self.box.show_rows("%d drawing%s" % (len(others), "" if len(others) == 1 else "s"), page.graphic_rows(footprint, others))
            return
        if not pads:
            if not mine:
                self.box.show_rows("No pad chosen", [])
                return
            self.box.show_rows("The next pad", self.next_rows())
            return
        many = [footprint.pads[n] for n in pads]

        def put(key):
            return (lambda value: page.step("Pad", lib_ops.set_pad, pads, **{key: value})) if mine else None

        plain = all(p.shape not in ("custom", "trapezoid") for p in many)
        rows = [Row("Number", "text", many[0].number, put("number"))] if len(many) == 1 else []
        if plain:
            rows += [
                Row("Kind", "choice", shared(p.kind for p in many), put("kind"), PAD_KINDS),
                Row("Shape", "choice", shared(p.shape for p in many), put("shape"), PAD_SHAPES),
                Row("Width", "length", shared(p.width for p in many), put("width")),
                Row("Height", "length", shared(p.height for p in many), put("height")),
            ]
            if all(p.kind != "smd" for p in many):
                rows += [Row("Hole", "length", shared(p.drill for p in many), put("drill")), Row("Slot", "length", shared(p.drill_height for p in many), put("slot"), hint="The hole's other size; 0: round")]
            if all(p.shape == "roundrect" for p in many):
                rows.append(Row("Roundness", "number", shared(p.corner for p in many), put("corner"), hint="The corner's radius against the shorter side, 0 to 0.5"))
        else:
            rows.append(Row("Shape", "info", "a shape of its own"))
        rows += [Row("X", "length", shared(p.x for p in many), put("x")), Row("Y", "length", shared(-p.y for p in many), (lambda value: put("y")(-value)) if mine else None),
                 Row("Turn", "angle", shared(p.angle for p in many), put("angle"))]
        self.box.show_rows("Pad %s" % many[0].number if len(many) == 1 else "%d pads" % len(many), rows)

    def next_rows(self):
        """What the pad tools put down."""
        page = self.page
        how = page.pad_how

        def put(kind, key):
            def take(value):
                if value <= 0 and key != "height":
                    raise ValueError("It must be more than nothing.")
                how[kind][key] = value
                QtCore.QTimer.singleShot(0, page.canvas.update)

            return take

        rows = []
        for kind, title, keys in (("smd", "SMD Pad", ("width", "height")), ("thru", "PTH Pad", ("width", "height", "drill")), ("npth", "Hole", ("drill",))):
            rows.append(Row(title, "head"))
            names = {"width": "Width", "height": "Height", "drill": "Hole"}
            rows += [Row(names[key] if kind != "npth" else "Diameter", "length", how[kind][key], put(kind, key)) for key in keys]
        return rows


# ------------------------------------------------------------------------------------------------- the 3D model
class ModelPanel(QtWidgets.QWidget):
    """Which 3D model, where it stands and how it is turned."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(8, 8, 8, 8)
        self.words = _label("")
        over.addWidget(self.words)
        grid = QtWidgets.QGridLayout()
        self.buttons = [
            _button("STEP File...", "A 3D model from a file. It is kept in the design: the file is not needed later", page.model_from_file),
            _button("Body of Design...", "A body you modelled here, as it is now", page.model_from_body),
            _button("Generator...", "A package by its sizes: pads and 3D shape", page.generator, "ModelGenerator"),
            _button("No Model", "Take the 3D model away", page.no_model),
        ]
        for n, one in enumerate(self.buttons):
            grid.addWidget(one, n // 2, n % 2)
        layout_items.add_layout(over, grid)
        self.box = Inspector(page)
        over.addWidget(self.box, 1)

    def refresh(self):
        page, footprint = self.page, self.page.footprint
        mine = page.is_own()
        have = footprint is not None and bool(footprint.models)
        for one in self.buttons:
            one.setEnabled(mine)
        self.buttons[3].setEnabled(mine and have)
        if not have:
            self.words.setText("No 3D model: on the board a plain box shows the part's room.")
            self.box.show_rows("", [])
            return
        one = footprint.models[0]
        more = ". And %d more" % (len(footprint.models) - 1) if len(footprint.models) > 1 else ""
        self.words.setText(library.model_words(page.obj, one) + more + (". " + "; ".join(page.model_said) if page.model_said else ""))

        def put(key, axis):
            def take(value):
                values = list(getattr(page.footprint.models[0], key))
                values[axis] = value / MM if key == "offset" else value
                page.step("Align Package", lib_ops.set_model, **{key: values})

            return take if mine else None

        rows = [Row("Place", "head")]
        rows += [Row(axis, "length", int(round(one.offset[n] * MM)), put("offset", n)) for n, axis in enumerate("XYZ")]
        rows.append(Row("Turn", "head"))
        rows += [Row("About %s" % axis, "angle", one.rotate[n], put("rotate", n)) for n, axis in enumerate("XYZ")]
        if mine:
            rows.append(Row("Middle of Pads, on Board", "button", apply=page.model_to_middle, hint="Over the middle of the pads, its underside on the board"))
        self.box.show_rows("Align Package", rows)


# ------------------------------------------------------------------------------------------------- pins to pads
class ConnectPanel(QtWidgets.QWidget):
    """Every pin with its pads; what is missing is told."""

    def __init__(self, page):
        super().__init__()
        self.page, self._filling, self.numbers = page, False, []
        self.setStyleSheet(STYLE)
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(8, 8, 8, 8)
        self.table = _table(["Pin", "Name", "Pads"], 1)
        self.table.setObjectName("Fission180ElecLibConnect")
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setColumnWidth(0, 48)
        self.table.cellChanged.connect(self._typed)
        self.table.itemSelectionChanged.connect(self._marked)
        over.addWidget(self.table, 1)
        self.words = _label("")
        self.words.setObjectName("Fission180ElecLibConnectWords")
        over.addWidget(self.words)
        row = QtWidgets.QHBoxLayout()
        self.click = _button("Click Pads", "Click the pads one after the other for the pin that is marked; Shift: a further pad for it", page.connect_pads)
        self.by_name = _button("Connect by Name", "Every pin to the pad called as its number, or as its name", page.connect_by_name)
        row.addWidget(self.click)
        row.addWidget(self.by_name)
        layout_items.add_layout(over, row)

    def refresh(self):
        page, part = self.page, self.page.part
        mine = page.is_own()
        ready = part is not None and page.symbol is not None and page.footprint is not None
        for one in (self.click, self.by_name):
            one.setEnabled(mine and ready)
        joined = lib_ops.connections(part, page.symbol, page.footprint) if ready else {}
        names = {pin.number: "" if pin.name == "~" else pin.name for pin in page.symbol.pins} if page.symbol is not None else {}
        self._filling = True
        try:
            now = self.current()
            self.numbers = sorted(names, key=lib_ops.natural)
            self.table.setRowCount(len(self.numbers))
            for row, number in enumerate(self.numbers):
                pads = ", ".join(joined.get(number, ()))
                for column, text in enumerate((number, names[number], pads)):
                    item = self.table.item(row, column)
                    if item is None:
                        item = QtWidgets.QTableWidgetItem()
                        self.table.setItem(row, column, item)
                    if item.text() != text:
                        item.setText(text)
                    flags = QtCore.Qt.ItemIsSelectable | QtCore.Qt.ItemIsEnabled
                    item.setFlags(flags | QtCore.Qt.ItemIsEditable if mine and ready and column == 2 else flags)
            if now in self.numbers:
                self.table.selectRow(self.numbers.index(now))
        finally:
            self._filling = False
        gaps = lib_ops.gaps(page.design, part) if part is not None else []
        self.words.setText("\n".join(text for _serious, text in gaps) or ("Every pin has its pad." if ready else ""))
        self.words.setStyleSheet("color: #ffb74d;" if any(serious for serious, _text in gaps) else "")

    def current(self):
        """The number of the pin that is marked, or None."""
        row = self.table.currentRow()
        return self.numbers[row] if 0 <= row < len(self.numbers) and self.table.selectionModel().hasSelection() else None

    def go_to(self, number):
        if number in self.numbers:
            self.table.selectRow(self.numbers.index(number))

    def _typed(self, row, column):
        if self._filling or column != 2:
            return
        pads = [one.strip() for one in self.table.item(row, 2).text().replace(";", ",").replace(" ", ",").split(",") if one.strip()]
        number = self.numbers[row]
        QtCore.QTimer.singleShot(0, lambda: _run(lambda: self.page.do("Connect", lib_ops.connect, number, pads) or self.refresh()))

    def _marked(self):
        if not self._filling:
            self.page.light_pin(self.current())


# ------------------------------------------------------------------------------------------------- windows
class LibWindow(Window):
    # (what an Inspector in it asks its editor for)
    @property
    def unit(self):
        return self.editor.unit

    @property
    def canvas(self):
        return self

    def say(self, text):
        self.say_wrong(text)

    def show_(self):
        """Opens it beside the work (nothing waits for it)."""
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        self.setModal(True)
        self.editor.dialog = self
        self.show()
        return self


class LibForm(Form):
    show_ = LibWindow.show_


class PinsWindow(LibWindow):
    def __init__(self, page):
        super().__init__(page, "Fission180ElecLibPaste", "Paste Pins", "Make Pins")
        self.over.addWidget(_label("One pin on each line: number, name, kind, side. Kind and side may be left out.\nExample:  1  VCC  power  top"))
        self.text = QtWidgets.QPlainTextEdit()
        self.text.setObjectName("Fission180ElecLibPasteText")
        self.over.addWidget(self.text, 1)
        self.add = QtWidgets.QCheckBox("Keep the pins that are there")
        self.over.addWidget(self.add)
        self.finish()
        self.resize(420, 380)

    def take(self):
        rows = lib_ops.read_pins(self.text.toPlainText())
        if self.add.isChecked() and self.editor.symbol is not None:
            rows = lib_ops.pin_rows(self.editor.symbol) + rows
        self.editor.step("Pins", lib_ops.set_pins, rows)


class SpiceWindow(LibWindow):
    LETTERS = [("Leave it out", ""), ("Resistor (R)", "R"), ("Capacitor (C)", "C"), ("Inductor (L)", "L"), ("Diode (D)", "D"), ("Transistor (Q)", "Q"),
               ("MOSFET (M)", "M"), ("JFET (J)", "J"), ("Circuit of its own (X)", "X")]

    def __init__(self, page):
        super().__init__(page, "Fission180ElecLibSpice", "Simulation Model")
        said = page.part.spice
        form = QtWidgets.QFormLayout()
        self.device = QtWidgets.QComboBox()
        for text, value in self.LETTERS:
            self.device.addItem(text, value)
        self.device.setCurrentIndex(max(0, self.device.findData(said.get("device", ""))))
        self.pins = QtWidgets.QLineEdit(" ".join(said.get("pins", ())))
        self.pins.setPlaceholderText("Pin numbers in the order of the model's nodes: 1 2 3")
        self.model = QtWidgets.QLineEdit(said.get("model", ""))
        self.card = QtWidgets.QPlainTextEdit(said.get("card", ""))
        self.card.setPlaceholderText(".model NAME D(IS=... N=...)\nor .subckt NAME ... .ends, as the maker gives it")
        form.addRow("Works as", self.device)
        form.addRow("Pins", self.pins)
        form.addRow("Model", self.model)
        form.addRow("Model text", self.card)
        layout_items.add_layout(self.over, form, 1)
        self.over.addWidget(_label("R, C and L take the part's value and need no model.", quiet=True))
        self.finish()
        self.resize(460, 380)

    def take(self):
        self.editor.step("Simulation Model", lib_ops.set_spice, self.device.currentData(), self.pins.text(), self.model.text(), self.card.toPlainText())


class ChooseWindow(LibWindow):
    """One of many, with a search and a picture. `rows(text)` -> [(value, text, tip)]; `scene(value)`; `done(value)`."""

    def __init__(self, page, title, rows, scene, done, ok="Use", now=None):
        super().__init__(page, "Fission180ElecLibChoose", title, ok)
        self.rows, self.scene, self.done_ = rows, scene, done
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search")
        self.search.setObjectName("Fission180ElecLibChooseSearch")
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180ElecLibChooseList")
        self.picture = Picture(high=170, limit=8e-5)
        self.over.addWidget(self.search)
        self.over.addWidget(self.list, 2)
        if scene is not None:
            self.over.addWidget(self.picture, 1)
        self.finish()
        self.search.textChanged.connect(lambda *_: self.fill())
        self.list.currentItemChanged.connect(lambda item, _old: self._show(item))
        self.list.itemDoubleClicked.connect(lambda *_: self._take())
        self.fill(now)
        self.resize(420, 560)

    def fill(self, now=None):
        self.list.clear()
        for value, text, tip in self.rows(self.search.text())[:600]:
            item = QtWidgets.QListWidgetItem(text)
            item.setData(ROLE, value)
            item.setToolTip(tip)
            self.list.addItem(item)
            if value == now:
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)

    def _show(self, item):
        if self.scene is None:
            return
        try:
            self.picture.show_scene(self.scene(item.data(ROLE)) if item is not None else None, "Nothing found")
        except Exception as exc:
            warn("electronics library, preview: %s" % exc)

    def take(self):
        item = self.list.currentItem()
        if item is None:
            raise ValueError("Choose one first.")
        self.done_(item.data(ROLE))


class GeneratorWindow(LibWindow):
    """Package Generator: the family, a ready-made size, the values, and the picture of what comes out."""

    def __init__(self, page):
        super().__init__(page, "Fission180ElecLibGenerator", "Package Generator", "Make Footprint")
        from .ecad.parts import packages

        self.families = packages.FAMILIES
        self.values = {}
        form = QtWidgets.QFormLayout()
        self.family = QtWidgets.QComboBox()
        self.family.setObjectName("Fission180ElecLibFamily")
        for name, one in sorted(self.families.items(), key=lambda pair: pair[1].title.lower()):
            self.family.addItem(one.title, name)
        self.ready = QtWidgets.QComboBox()
        self.ready.setObjectName("Fission180ElecLibPreset")
        form.addRow("Package", self.family)
        form.addRow("Ready-made", self.ready)
        layout_items.add_layout(self.over, form)
        both = QtWidgets.QHBoxLayout()
        self.box = Inspector(self)
        self.box.setMinimumWidth(340)
        self.picture = Picture(high=240, limit=1e-4)
        self.picture.setMinimumWidth(260)
        both.addWidget(self.box, 1)
        both.addWidget(self.picture, 1)
        layout_items.add_layout(self.over, both, 1)
        self.finish()
        self.family.activated.connect(lambda *_: self._family())
        self.ready.activated.connect(lambda *_: self._ready())
        now = page.recipe()
        if now is not None:
            self.family.setCurrentIndex(max(0, self.family.findData(now[0])))
        else:
            self.family.setCurrentIndex(max(0, self.family.findData("soic")))
        self._family(now[1] if now is not None else None)
        self.resize(760, 600)

    @property
    def one(self):
        return self.families[self.family.currentData()]

    def _family(self, values=None):
        self.ready.clear()
        self.ready.addItem("My own sizes", None)
        for name in self.one.presets:
            self.ready.addItem(name, name)
        self.values = self.one.values(values)
        self._rows()

    def _ready(self):
        name = self.ready.currentData()
        if name:
            self.values = self.one.values(self.one.presets[name])
            self._rows(True)

    def _rows(self, keep=False):
        if not keep:
            self.ready.setCurrentIndex(0)

        def put(one):
            def take(value):
                given = dict(self.values, **{one.key: value / MM if one.unit == "mm" else value})
                made = self.one.values(given)
                self.one.make(made)
                self.values = made
                QtCore.QTimer.singleShot(0, self._rows)

            return take

        rows = []
        for one in self.one.fields:
            value = self.values[one.key]
            if one.choices:
                rows.append(Row(one.label, "choice", value, put(one), [(c, str(c)) for c in one.choices]))
            elif one.unit == "mm":
                rows.append(Row(one.label, "length", int(round(value * MM)), put(one)))
            else:
                rows.append(Row(one.label, "number", value, put(one)))
        rows.append(Row("Sizes from", "info", self.one.source))
        try:
            self.box.show_rows(self.one.title, rows)
            self.picture.show_scene(lib_draw.footprint_scene(self.one.make(self.values)))
            self.say_wrong("")
        except ValueError as exc:
            self.say_wrong(str(exc))

    def take(self):
        self.editor.step("Package Generator", lib_ops.use_family, self.family.currentData(), self.values)
        self.editor.show_view("footprint")


def _count(n, what):
    return "%d %s%s" % (n, what, "" if n == 1 else "s")


class ImportWindow(LibWindow):
    """What an opened KiCad library has: which of it, under which license, from where."""

    def __init__(self, page, opened, notes, place):
        super().__init__(page, "Fission180ElecLibImport", "Import Library", "Import")
        self.opened, self.place = opened, place
        self.over.addWidget(_label("%s: %s, %s" % (place, _count(len(opened.symbols), "symbol"), _count(len(opened.footprints), "footprint")), head=True))
        if notes:
            self.over.addWidget(_label("\n".join(notes[:6]), quiet=True))
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search")
        self.list = QtWidgets.QListWidget()
        self.list.setObjectName("Fission180ElecLibImportList")
        self.list.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        for one in list(opened.symbols) + list(opened.footprints):
            item = QtWidgets.QListWidgetItem(one.name + (" (footprint)" if isinstance(one, m.Footprint) else ""))
            item.setData(ROLE, one.id)
            item.setToolTip(m.field_value(one, "Description") if isinstance(one, m.Symbol) else one.description)
            self.list.addItem(item)
        if self.list.count() <= 40:
            self.list.selectAll()
        self.over.addWidget(self.search)
        self.over.addWidget(self.list, 1)
        self.over.addWidget(_label("Marked ones are taken in (Ctrl or Shift: several)." + ("" if self.list.count() <= 40 else " None is marked yet: there are many."), quiet=True))
        said = lib_ops.said_origin(opened)
        form = QtWidgets.QFormLayout()
        self.license = QtWidgets.QLineEdit(said[0])
        self.license.setObjectName("Fission180ElecLibLicense")
        self.license.setPlaceholderText("As its maker says: CC-BY-SA 4.0, MIT, my own...")
        self.source = QtWidgets.QLineEdit(said[1])
        self.source.setObjectName("Fission180ElecLibSource")
        self.source.setPlaceholderText("Who made it, where it is from")
        form.addRow("License", self.license)
        form.addRow("Source", self.source)
        layout_items.add_layout(self.over, form)
        differ = "Some of them state their own: those keep it, this is for the others. " if lib_ops.says_different(opened) else ""
        self.over.addWidget(_label(differ + "Both are kept with the parts and shown. Left empty, the parts show “not stated”.", quiet=True))
        self.into = QtWidgets.QComboBox()
        self.into.setObjectName("Fission180ElecLibInto")
        self.into.addItem("This design", "")
        self.into.addItem("My Library (every design can place it)", "mine")
        form.addRow("Into", self.into)
        self.replace = QtWidgets.QCheckBox("Replace the ones of the same name that are there")
        self.over.addWidget(self.replace)
        self.finish()
        self.search.textChanged.connect(self._look)
        self.resize(460, 620)

    def _look(self, text):
        words = text.lower().split()
        for n in range(self.list.count()):
            item = self.list.item(n)
            item.setHidden(not all(word in (item.text() + " " + item.toolTip()).lower() for word in words))

    def take(self):
        names = {item.data(ROLE) for item in self.list.selectedItems()}
        if not names:
            raise ValueError("Mark what is to be taken in.")
        page = self.editor
        if self.into.currentData():
            from . import electronics_my_library

            title = self.place.rsplit(".", 1)[0]
            entries, notes = electronics_my_library.add_library(
                self.opened, title, names, self.replace.isChecked(), license=self.license.text(), source=self.source.text())
            said = "%s is in My Library." % entries[0].name if len(entries) == 1 else "%d parts are in My Library." % len(entries)
            page.notes_window("Imported", [said] + notes)
            return
        more = library.read_chosen(self.opened, names)
        did = page.step("Import Library", lambda design: lib_ops.take_in(design, self.opened, names, self.license.text(), self.source.text(), self.replace.isChecked()), bare=True)
        page.notes_window("Imported", did.notes + more)
        first = next((one.name for one in did.added if isinstance(one, m.Part)), None)
        if first:
            page.show_part(first)
            page.list.choose(first)


class NotesWindow(LibWindow):
    """What a step has to say when it is more than a line."""

    def __init__(self, page, title, notes):
        super().__init__(page, "Fission180ElecLibNotes", title)
        self.buttons.button(QtWidgets.QDialogButtonBox.Cancel).hide()
        words = _label("\n\n".join(notes))
        words.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        words.setMinimumWidth(380)
        self.over.addWidget(words)
        self.finish()
