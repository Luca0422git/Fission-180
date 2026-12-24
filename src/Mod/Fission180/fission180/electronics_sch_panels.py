# SPDX-License-Identifier: LGPL-2.1-or-later
"""The panels of the schematic editor: Place Component, Inspector, Errors, Find, the bar with the sheets, and the strip that asks."""

from . import electronics_draw as draw
from . import electronics_sch_draw as sch_draw
from . import layout_items, warn
from .compat import QtCore, QtGui, QtWidgets
from .ecad import netlist, parts, sch_ops, shelf, textvars
from .ecad import model as m
from .electronics_canvas import fill_menu

ROLE = QtCore.Qt.UserRole
SEVERAL = "(several)"
STYLE = (
    "QLabel[quiet=\"true\"] { color: #97a1af; } QLabel[head=\"true\"] { font-weight: bold; }"
    "QTreeWidget, QTableWidget { border: 1px solid #4a5361; }"
)


def libraries(design):
    """The Libraries a part is looked for in, the design's own first."""
    found = [design.library] if design.library.parts or design.library.symbols else []
    try:
        from . import electronics_library

        found += list(electronics_library.libraries())
    except ImportError:
        found.append(parts.library())
    except Exception as exc:
        warn("libraries: %s" % exc)
        found.append(parts.library())
    return found


def _label(text, quiet=False, head=False):
    made = QtWidgets.QLabel(text)
    made.setWordWrap(True)
    made.setProperty("quiet", quiet)
    made.setProperty("head", head)
    return made


class Picture(QtWidgets.QWidget):
    """A small picture of a Scene that fits its frame."""

    def __init__(self, parent=None, high=150, limit=1.1e-5):
        super().__init__(parent)
        self.limit = limit  # pixels for a nm at most: a small symbol is not blown up
        self.setMinimumHeight(high)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.scene, self.words = None, ""

    def show_scene(self, scene, words=""):
        self.scene, self.words = scene, words
        self.update()

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        try:
            palette = draw.Palette()
            painter.fillRect(self.rect(), palette.colour("paper"))
            if self.scene is None or self.scene.bounds() is None:
                painter.setPen(palette.colour("text_dim"))
                painter.drawText(self.rect(), QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap, self.words)
                return
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            view = draw.View.around(self.scene.bounds(), self.width(), self.height(), 12)
            limit = self.limit
            if view.scale > limit:
                x1, y1, x2, y2 = self.scene.bounds()
                view = draw.View(limit, (x1 + x2) / 2 - self.width() / 2 / limit, (y1 + y2) / 2 - self.height() / 2 / limit)
            draw.paint_scene(painter, self.scene, view, self.width(), self.height(), palette)
        except Exception as exc:
            warn("preview: %s" % exc)
        finally:
            painter.end()


def footprint_scene(footprint):
    """A footprint as a Scene; the library's own drawing when it is there."""
    try:
        from . import electronics_library_draw

        return electronics_library_draw.footprint_scene(footprint)
    except (ImportError, AttributeError):
        pass
    from .ecad import board_ops, geom

    items = []
    shapes = getattr(board_ops, "pad_shape", None)
    for pad in footprint.pads:
        ring = None
        if shapes is not None:
            try:
                ring = geom.polygon(shapes(m.BoardFootprint(), pad))
            except Exception:
                ring = None
        if not ring:
            w, h = pad.width / 2, pad.height / 2
            from .ecad import place

            matrix = place.turn(pad.angle, pad.x, pad.y)
            ring = [place.apply(matrix, int(x), int(y)) for x, y in ((-w, -h), (w, -h), (w, h), (-w, h))]
        items.append(draw.Item(None, "pads", [("area", [ring], "pad")]))
        if pad.drill:
            items.append(draw.Item(None, "holes", [("disc", pad.x, pad.y, pad.drill / 2, "hole")]))
    for one in footprint.graphics:
        if one.layer in ("F.SilkS", "F.Fab") and one.kind not in ("text", "textbox"):
            _behind, front = sch_draw.graphic_prims(one, None, one.layer, 100_000)
            items.append(draw.Item(None, "lines", front))
    return draw.Scene([draw.Layer("lines", "F.SilkS"), draw.Layer("pads", "pad"), draw.Layer("holes", "hole")], items)


# ------------------------------------------------------------------------------------------------- Place Component
class PlacePanel(QtWidgets.QWidget):
    """Look for a part, see it, put it on the pointer."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setObjectName("Fission180ElecPlacePanel")
        self.setStyleSheet(STYLE)
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(8, 8, 8, 8)
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180ElecPlaceSearch")
        self.search.setPlaceholderText("Search: led 0805, header 1x04, gnd...")
        self.search.setClearButtonEnabled(True)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180ElecPlaceList")
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(14)
        self.tree.setUniformRowHeights(True)
        self.tree.setTextElideMode(QtCore.Qt.ElideRight)
        self.symbol, self.footprint = Picture(high=110), Picture(high=110, limit=4e-5)
        self.words = _label("", quiet=True)
        self.words.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.button = QtWidgets.QPushButton("Place")
        self.button.setObjectName("Fission180ElecPlaceButton")
        self.button.setEnabled(False)
        self.where = QtWidgets.QPushButton("Libraries...")
        self.where.setObjectName("Fission180ElecPlaceLibraries")
        self.where.setToolTip("Which libraries on this computer are searched: My Library, KiCad's, your own")
        self.where.clicked.connect(self._libraries)
        over.addWidget(self.search)
        over.addWidget(self.tree, 3)
        both = QtWidgets.QHBoxLayout()
        both.addWidget(self.symbol)
        both.addWidget(self.footprint)
        layout_items.add_layout(over, both, 1)
        over.addWidget(self.words)
        keys = QtWidgets.QHBoxLayout()
        keys.addWidget(self.button, 1)
        keys.addWidget(self.where)
        layout_items.add_layout(over, keys)
        self.part, self.instead = None, []
        self._late = QtCore.QTimer(self)
        self._late.setSingleShot(True)
        self._late.setInterval(120)
        self._late.timeout.connect(self.fill)
        self.search.textChanged.connect(lambda *_: self._late.start())
        self.search.returnPressed.connect(self._entered)
        self.search.installEventFilter(self)
        self.tree.currentItemChanged.connect(lambda now, _before: self._show(now))
        self.tree.itemActivated.connect(lambda item, _c: self.place())
        self.tree.itemClicked.connect(lambda item, _c: self.place() if item.data(0, ROLE) is not None and not self.instead else None)
        self.button.clicked.connect(self.place)
        _mine().on_new(self.fill)
        self.fill()

    def showEvent(self, event):
        super().showEvent(event)
        _mine().look()  # (what is new in the libraries on this computer; beside the window)

    def closing(self):
        _mine().forget(self.fill)

    def _libraries(self, *_):
        try:
            from . import electronics_my_library_ui

            electronics_my_library_ui.show_libraries(self)
        except Exception as exc:
            warn("libraries: %s" % exc)

    def eventFilter(self, _who, event):
        """The arrows in the search box go through the list."""
        try:
            if event.type() == QtCore.QEvent.KeyPress and event.key() in (QtCore.Qt.Key_Down, QtCore.Qt.Key_Up):
                item = self.tree.currentItem() or self.tree.topLevelItem(0)
                step = self.tree.itemBelow if event.key() == QtCore.Qt.Key_Down else self.tree.itemAbove
                item = step(item) if item is not None else None
                while item is not None and item.data(0, ROLE) is None:
                    item = step(item)
                if item is not None:
                    self.tree.setCurrentItem(item)
                return True
        except Exception as exc:
            warn("place panel: %s" % exc)
        return False

    def look(self):
        """The search box is ready to type in."""
        self.search.setFocus()
        self.search.selectAll()

    def found(self, text):
        """[(category, [Part or Symbol])] for what is typed."""
        words = text.lower().split()
        out, seen = {}, set()
        for library in libraries(self.page.design):
            own = library is self.page.design.library
            if library is parts.library():
                many = parts.find(text)
            else:
                many = [one for one in library.parts if all(word in _all_words(one) for word in words)]
                used = {part.symbol for part in library.parts}
                many += [
                    one for one in library.symbols
                    if one.id not in used and one.name not in used and all(word in _all_words(one) for word in words)
                ]
                many.sort(key=lambda one: _far(one.name, words))
            for one in many:
                if (type(one), one.name) in seen:
                    continue
                seen.add((type(one), one.name))
                group = "In this design" if own else (getattr(one, "category", "") or library.name or "Symbols")
                out.setdefault(group, []).append(one)
        mine, further = {}, {}
        for row in _mine().SHELVES.search(text, MOST_FOUND):
            if row.place.own:
                mine.setdefault("My Library", []).append(row)
            elif text:
                further.setdefault("%s: %s" % (row.place.title, row.library), []).append(row)
        first = [one for one in out.items() if one[0] == "In this design"]
        return first + list(mine.items()) + [one for one in out.items() if one[0] != "In this design"] + list(further.items())

    def _waiting(self, text):
        """What the further libraries have to say for themselves: that they are only searched, that they are being read."""
        if _mine().progress() is not None and not _mine().ready():
            return ["The libraries on this computer are being read..."]
        return [] if text else ["%s: %s. Type to search." % (one.title, "1 part" if len(one.rows) == 1 else "{:,} parts".format(len(one.rows))) for one in _mine().places() if one.on and not one.own and one.rows]

    def fill(self):
        """The list for what is typed: whole categories closed, a search's finds open."""
        self._late.stop()
        text = self.search.text().strip()
        self._filled = self._own()
        self.tree.blockSignals(True)
        try:
            self.tree.clear()
            groups = self.found(text)
            first = None
            for name, many in groups:
                head = QtWidgets.QTreeWidgetItem(["%s (%d)" % (name, len(many))])
                head.setFlags(QtCore.Qt.ItemIsEnabled)
                self.tree.addTopLevelItem(head)
                for one in many[:400]:
                    item = QtWidgets.QTreeWidgetItem([_name(one)])
                    item.setData(0, ROLE, one)
                    item.setToolTip(0, _words(one))
                    head.addChild(item)
                    first = first or item
                head.setExpanded(bool(text) or name == "In this design")
            for words in self._waiting(text):
                item = QtWidgets.QTreeWidgetItem([words])
                item.setFlags(QtCore.Qt.NoItemFlags)
                item.setToolTip(0, words)
                self.tree.addTopLevelItem(item)
        finally:
            self.tree.blockSignals(False)
        if text and first is not None:
            self.tree.setCurrentItem(first)
        else:
            self._show(None, "" if groups else "Nothing found for %s." % text)

    def _own(self):
        library = self.page.design.library
        return [(one.name, id(one)) for one in library.parts + library.symbols]

    def renew(self):
        """The design's own parts changed (the Library tab, an undo, a part placed): the list has them; what is open and chosen stays."""
        if self._own() == self._filled or self._late.isActive():
            return
        heads = [self.tree.topLevelItem(n) for n in range(self.tree.topLevelItemCount())]
        shut = {one.text(0).rsplit(" (", 1)[0]: one.isExpanded() for one in heads}
        chosen, spot = _name(self.part) if self.part is not None else "", self.tree.verticalScrollBar().value()
        self.fill()
        for n in range(self.tree.topLevelItemCount()):
            one = self.tree.topLevelItem(n)
            one.setExpanded(shut.get(one.text(0).rsplit(" (", 1)[0], one.isExpanded()))
        if chosen:
            self.choose(chosen)
        self.tree.verticalScrollBar().setValue(spot)

    def _show(self, item, words=""):
        part = item.data(0, ROLE) if item is not None else None
        self.part = part
        self.button.setEnabled(part is not None)
        if part is None:
            self.symbol.show_scene(None)
            self.footprint.show_scene(None)
            self.words.setText(words or "Choose a part: it hangs on the pointer until Esc.")
            return
        if isinstance(part, shelf.Row):
            try:
                loan = _mine().SHELVES.fetch(part)
            except (ValueError, OSError) as exc:
                self.button.setEnabled(False)
                self.symbol.show_scene(None, "No picture")
                self.footprint.show_scene(None)
                self.words.setText(str(exc))
                return
            shelves, said = [loan.library], part
            part = loan.thing
        else:
            shelves, said = libraries(self.page.design), part
        symbol, library = (part, None) if isinstance(part, m.Symbol) else sch_ops.find_symbol(shelves, part.symbol)
        try:
            self.symbol.show_scene(sch_draw.symbol_scene(sch_ops.flat(symbol, library)) if symbol is not None else None, "No symbol")
        except Exception as exc:
            warn("symbol preview: %s" % exc)
            self.symbol.show_scene(None, "No picture")
        name = m.field_value(part, "Footprint") if isinstance(part, m.Symbol) else part.footprint
        footprint = sch_ops.find_footprint(shelves, name) if name else None
        try:
            self.footprint.show_scene(footprint_scene(footprint) if footprint is not None else None, "No footprint" if not name else name)
        except Exception as exc:
            warn("footprint preview: %s" % exc)
            self.footprint.show_scene(None, "No picture")
        self.words.setText(_words(said))
        self.words.setToolTip(m.field_value(said, "Description") if isinstance(said, m.Symbol) else said.description)

    def _entered(self):
        if self._late.isActive():
            self.fill()
        self.place()

    def place(self, *_):
        if self.part is None:
            return None
        part = self.part
        if isinstance(part, shelf.Row):
            try:
                part = _mine().fetch(part)  # (with its 3D model)
            except ValueError as exc:
                return self.page.tell(str(exc))
        if self.instead:
            uids = self.instead
            self.replace(())
            return self.page.replace_with(uids, part)
        return self.page.place_component(part)

    def replace(self, uids):
        """The next part goes in the place of these (none: it is placed)."""
        self.instead = list(uids)
        names = [self.page.words_of(uid).split(" ")[0] for uid in self.instead]
        self.button.setText("Place" if not names else "Replace %s" % (names[0] if len(names) == 1 else "%d Components" % len(names)))

    def choose(self, name):
        """The part of that name in the list (tests, the search of the program)."""
        for n in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(n)
            for k in range(head.childCount()):
                if head.child(k).text(0) == name:
                    self.tree.setCurrentItem(head.child(k))
                    return True
        return False


MOST_FOUND = 300  # rows of the libraries on this computer


def _mine():
    from . import electronics_my_library

    return electronics_my_library


def _name(one):
    return one.title if isinstance(one, shelf.Row) else one.name


def _all_words(one):
    if isinstance(one, m.Symbol):
        return " ".join([one.name] + [f.value for f in one.fields]).lower()
    return " ".join([one.name, one.value, one.category, one.description, one.symbol, one.footprint] + [str(v) for v in one.fields.values()]).lower()


def _far(name, words):
    """How far a name is from what is typed: it is that, begins with it, has it, has none of it."""
    name = name.lower()
    return 0 if name == " ".join(words) else 1 if words and name.startswith(words[0]) else 2 if any(word in name for word in words) else 3


def _short(text):
    """A description in a few lines (EAGLE's libraries tell whole stories); the tooltip has all of it."""
    text = " ".join(text.split())
    return text if len(text) <= 200 else text[:200].rsplit(" ", 1)[0] + "..."


def _words(one):
    if isinstance(one, shelf.Row):
        lines = [_short(one.description) or one.title, "From %s" % one.place.title + ("" if one.place.own else ", library %s" % one.library)]
        lines += ["%s: %s" % (label, text) for label, text in (
            ("Footprint", one.footprint.split(":")[-1]), ("Maker", one.maker), ("Part number", one.number), ("License", one.license or "not stated")) if text]
        return "\n".join(lines)
    if isinstance(one, m.Symbol):
        return _short(m.field_value(one, "Description")) or one.name
    lines = [_short(one.description) or one.name]
    if one.footprint:
        lines.append("Footprint: %s" % one.footprint.split(":")[-1])
    lines += ["%s: %s" % (key, value) for key, value in list(one.fields.items())[:4]]
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------- Inspector
SHAPES = [("Plain", "passive"), ("Input", "input"), ("Output", "output"), ("Both ways", "bidirectional"), ("Three states", "tri_state")]
KINDS = [("On every sheet", "global"), ("On this sheet only", "local"), ("To the sheet above", "sheet")]
PAPERS = ["A5", "A4", "A3", "A2", "A1", "A0", "A", "B", "C", "D", "E", "USLetter", "USLegal"]


class InspectorPanel(QtWidgets.QScrollArea):
    """What is chosen, to read and to change; with several, what they share: one edit changes all."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setObjectName("Fission180ElecInspector")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.viewport().setAutoFillBackground(False)
        self.rows = {}  # {name: its editor}
        self._shown = None

    # -- building
    def _begin(self, title):
        self.body = QtWidgets.QWidget()
        self.body.setStyleSheet(STYLE)
        over = QtWidgets.QVBoxLayout(self.body)
        over.setContentsMargins(8, 8, 8, 8)
        over.setSpacing(6)
        self.title = _label(title, head=True)
        over.addWidget(self.title)
        self.form = QtWidgets.QFormLayout()
        self.form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        self.form.setLabelAlignment(QtCore.Qt.AlignLeft)
        layout_items.add_layout(over, self.form)
        self.over, self.rows = over, {}

    def _end(self):
        self.over.addStretch(1)
        old = self.takeWidget()
        self.setWidget(self.body)
        self.body.setAutoFillBackground(False)  # (setWidget turns it on: white in every look)
        if old is not None:
            old.deleteLater()

    def _line(self, name, text, take, hint=""):
        """A line to type in; `take(text)` when it was changed."""
        box = QtWidgets.QLineEdit("" if text == SEVERAL else text)
        box.setObjectName("Fission180ElecRow_" + name.replace(" ", ""))
        box.setPlaceholderText(SEVERAL if text == SEVERAL else hint)
        box.setProperty("was", box.text())

        def done():
            if box.text() != box.property("was"):
                box.setProperty("was", box.text())
                QtCore.QTimer.singleShot(0, lambda words=box.text(): self._guard(take, words))

        box.editingFinished.connect(done)
        self.form.addRow(name, box)
        self.rows[name] = box
        return box

    def _combo(self, name, entries, now, take):
        box = QtWidgets.QComboBox()
        box.setObjectName("Fission180ElecRow_" + name.replace(" ", ""))
        for text, value in entries:
            box.addItem(text, value)
        index = next((n for n, (_t, value) in enumerate(entries) if value == now), -1)
        box.setCurrentIndex(index)
        box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        box.setMinimumContentsLength(10)
        box.activated.connect(lambda n: QtCore.QTimer.singleShot(0, lambda: self._guard(take, entries[n][1])))
        self.form.addRow(name, box)
        self.rows[name] = box
        return box

    def _tick(self, name, state, take, tip=""):
        """`state`: True, False or None (the chosen ones differ)."""
        box = QtWidgets.QCheckBox(name)
        box.setObjectName("Fission180ElecRow_" + name.replace(" ", ""))
        box.setToolTip(tip)
        box.setTristate(state is None)
        box.setCheckState(QtCore.Qt.PartiallyChecked if state is None else QtCore.Qt.Checked if state else QtCore.Qt.Unchecked)
        box.clicked.connect(lambda *_: QtCore.QTimer.singleShot(0, lambda on=box.checkState() != QtCore.Qt.Unchecked: self._guard(take, on)))
        self.over.addWidget(box)
        self.rows[name] = box

    def _text(self, name, text):
        made = _label(text)
        made.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.form.addRow(name, made)
        self.rows[name] = made

    def _guard(self, take, value):
        try:
            if self.page.alive():
                take(value)
        except Exception as exc:
            warn("inspector: %s" % exc)
        self._shown = None
        self.refresh()

    def look(self, name):
        """The row is ready to type in."""
        box = self.rows.get(name)
        if box is not None:
            box.setFocus()
            if hasattr(box, "selectAll"):
                box.selectAll()

    # -- what there is
    def refresh(self):
        page = self.page
        try:
            keys = list(dict.fromkeys(key if isinstance(key, str) else key[1] for key in page.canvas.selection if key[0] != "finding"))
            things = [one for one in (page.thing(key) for key in keys) if one is not None]
            state = (page.path, [one.uid for one in things], [repr(one.to_dict()) for one in things[:60]], len(things) and id(page.design),
                     [page.net_name(one.uid) for one in things[:60] if not isinstance(one, (m.SheetSymbol, m.SheetBox, m.Graphic))])
            if not things:
                sheet = sch_ops.sheet_of(page.design, page.sheet)
                state = (page.path, sheet.paper, sheet.title.to_dict(), len(sheet.symbols), len(sheet.wires))
            if state == self._shown:
                return
            busy = self.widget() is not None and self.widget().isAncestorOf(QtWidgets.QApplication.focusWidget() or self)
            name = next((n for n, box in self.rows.items() if box is QtWidgets.QApplication.focusWidget()), None) if busy else None
            self._shown = state
            self._fill(things)
            if name:
                self.look(name)
        except Exception as exc:
            warn("inspector: %s" % exc)

    def _fill(self, things):
        kinds = {type(one) for one in things}
        if not things:
            self._sheet()
        elif kinds == {m.SheetSymbol}:
            self._parts(things)
        elif kinds == {m.Label}:
            self._labels(things)
        elif len(things) == 1 and isinstance(things[0], m.SheetBox):
            self._box(things[0])
        elif len(things) == 1 and isinstance(things[0], m.Graphic):
            self._graphic(things[0])
        elif kinds <= {m.Wire, m.Junction, m.BusEntry, m.Label, m.SheetPin, m.NoConnect}:
            self._net(things)
        else:
            counts = {}
            for one in things:
                counts[_NAMES.get(type(one), "thing")] = counts.get(_NAMES.get(type(one), "thing"), 0) + 1
            self._begin("%d chosen" % len(things))
            self.over.addWidget(_label("\n".join("%d %s%s" % (n, word, "" if n == 1 else "s") for word, n in counts.items()), quiet=True))
        self._end()

    @staticmethod
    def _shared(values):
        values = list(values)
        return values[0] if all(one == values[0] for one in values) else SEVERAL

    def _do(self, name, uids, change):
        """change(thing) for each, as one step."""

        def work(design):
            did = sch_ops.Did(self.page.sheet)
            for uid in uids:
                found = sch_ops.find(design, uid)
                if found is not None:
                    change(found[1])
                    did.changed.append(found[1])
            return did

        return self.page.do(name, work, connects=True)

    def _set(self, uids, name, value):
        def work(design):
            did = sch_ops.Did(self.page.sheet)
            for uid in uids:
                did.changed += sch_ops.set_field(design, uid, name, value).changed
            return did

        return self.page.do(name if name in ("Value", "Reference", "Footprint") else "Attribute", work, connects=True)

    def _parts(self, things):
        page = self.page
        design, uids = page.design, [one.uid for one in things]
        drawn = [netlist.drawing(design.schematic, one) for one in things]
        power = all(one is not None and one.power for one in drawn)
        names = [netlist.reference_of(one, page.path) for one in things]
        if power:
            self._begin("Power symbol" if len(things) == 1 else "%d power symbols" % len(things))
            self._line("Net", self._shared(m.field_value(one, "Value") for one in things), lambda text: text.strip() and self._set(uids, "Value", text.strip()))
            self.over.addWidget(_label("Everything with this name is one net, on every sheet.", quiet=True))
            return
        self._begin(names[0] if len(things) == 1 else "%d components" % len(things))
        if len(things) == 1:
            self._line("Name", names[0], lambda text: self._set(uids, "Reference", text.strip()))
        self._line("Value", self._shared(m.field_value(one, "Value") for one in things), lambda text: self._set(uids, "Value", text))
        self._footprint(things, uids)
        if len(things) == 1 and drawn[0] is not None and drawn[0].units > 1:
            now = netlist.unit_of(things[0], page.path)
            self._combo(
                "Unit", [(sch_draw.unit_name(n, drawn[0]), n) for n in range(1, drawn[0].units + 1)], now,
                lambda n: page.do("Gate Swap", sch_ops.swap_unit, uids[0], n, page.path, connects=True),
            )
        self._tick("Fitted", _same(one.fitted for one in things), lambda on: self._do("Fitted", uids, lambda one: setattr(one, "fitted", on)),
                   "Off: the part is not put on the board when it is made")
        self._tick("In the parts list", _same(one.in_bom for one in things), lambda on: self._do("In the Parts List", uids, lambda one: setattr(one, "in_bom", on)))
        self._tick("On the board", _same(one.on_board for one in things), lambda on: self._do("On the Board", uids, lambda one: setattr(one, "on_board", on)),
                   "Off: only in the schematic, without a footprint")
        self._attributes(things, uids)
        if len(things) == 1 and drawn[0] is not None:
            self._pins(things[0], drawn[0], names[0])

    def _footprint(self, things, uids):
        """The packages that fit: as many pads as the symbol has pins."""
        design = self.page.design
        now = self._shared(m.field_value(one, "Footprint") for one in things)
        drawn = netlist.drawing(design.schematic, things[0])
        numbers = {n for pin in drawn.pins for n in netlist.pin_numbers(pin.number)} if drawn is not None else set()
        fitting = []
        for library in libraries(design):
            for one in library.footprints:
                if numbers and numbers <= {pad.number for pad in one.pads} and len(one.pads) <= len(numbers) + 2:
                    fitting.append(one.id)
        if drawn is not None and m.field_value(drawn, "ki_fp_filters"):  # (KiCad's symbols say which ones fit)
            fitting += _mine().SHELVES.prints(m.field_value(drawn, "ki_fp_filters"))
        fitting = list(dict.fromkeys(fitting))
        fitting.sort(key=lambda name: (name.split(":")[-1].split("_")[0] != now.split(":")[-1].split("_")[0], name))
        entries = [("None", "")] + ([(now.split(":")[-1], now)] if now and now not in fitting else []) + [(name.split(":")[-1], name) for name in fitting[:300]]
        shelves = libraries(design)[1 if libraries(design)[0] is design.library else 0:]

        def take(name):
            _mine().prepare_footprint(design, name)

            def work(design_):
                did = sch_ops.Did(self.page.sheet)
                for uid in uids:
                    did.changed += sch_ops.change_footprint(design_, uid, name, shelves).changed
                return did

            self.page.do("Replace", work, connects=True)

        box = self._combo("Footprint", entries, now, take)
        box.setToolTip(now)

    def _attributes(self, things, uids):
        """The further fields, each with a tick that shows it on the sheet."""
        names = []
        for one in things:
            names += [f.name for f in one.fields if f.name not in ("Reference", "Value", "Footprint") and f.name not in names and not f.name.startswith("ki_")]
        self.over.addWidget(_label("Attributes", head=True))
        table = QtWidgets.QTableWidget(len(names) + 1, 3)
        table.setObjectName("Fission180ElecAttributes")
        table.setHorizontalHeaderLabels(["Name", "Value", "Show"])
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(24)
        head = table.horizontalHeader()
        head.setSectionResizeMode(0, QtWidgets.QHeaderView.Interactive)
        head.setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        head.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeToContents)
        table.setColumnWidth(0, 90)
        for row, name in enumerate(names):
            first = QtWidgets.QTableWidgetItem(name)
            first.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
            value = self._shared(m.field_value(one, name) for one in things)
            fields = [m.find_field(one, name) for one in things]
            tick = QtWidgets.QTableWidgetItem()
            tick.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsUserCheckable)
            tick.setCheckState(QtCore.Qt.Checked if all(f is not None and not f.hidden for f in fields) else QtCore.Qt.Unchecked)
            table.setItem(row, 0, first)
            table.setItem(row, 1, QtWidgets.QTableWidgetItem(value))
            table.setItem(row, 2, tick)
        for column, text in enumerate(("", "")):
            table.setItem(len(names), column, QtWidgets.QTableWidgetItem(text))
        last = table.item(len(names), 0)
        last.setToolTip("Type a name here for a new attribute")
        empty = QtWidgets.QTableWidgetItem()
        empty.setFlags(QtCore.Qt.NoItemFlags)
        table.setItem(len(names), 2, empty)
        table.setMinimumHeight(24 * (min(len(names), 7) + 2) + 10)

        def changed(row, column):
            if row < len(names):
                name = names[row]
                if column == 1:
                    text = table.item(row, 1).text()
                    QtCore.QTimer.singleShot(0, lambda: self._guard(lambda _: self._set(uids, name, text), None))
                elif column == 2:
                    on = table.item(row, 2).checkState() == QtCore.Qt.Checked
                    QtCore.QTimer.singleShot(0, lambda: self._guard(lambda _: self._show_field(uids, name, on), None))
                return
            name = table.item(row, 0).text().strip()
            text = table.item(row, 1).text()
            if name and column in (0, 1) and (text or column == 1):
                QtCore.QTimer.singleShot(0, lambda: self._guard(lambda _: self._set(uids, name, text), None))

        table.cellChanged.connect(changed)
        self.over.addWidget(table)
        self.rows["Attributes"] = table

    def _show_field(self, uids, name, on):
        def change(one):
            text = m.find_field(one, name)
            if text is not None:
                text.hidden = not on

        self._do("Show Attribute" if on else "Hide Attribute", uids, change)

    def _pins(self, one, drawn, reference):
        """Which pin is on which net."""
        nets = self.page.nets
        many = sorted({(pin.number, pin.name) for pin in drawn.pins}, key=lambda pin: netlist.natural(pin[0]))
        self.over.addWidget(_label("Pins", head=True))
        lines = []
        for number, name in many[:200]:
            net = nets.pads.get((reference, netlist.pin_numbers(number)[0]), "")
            net = "not connected" if not net or net.startswith("unconnected-") else net
            lines.append("%s%s: %s" % (number, "  " + name if name not in ("", "~") else "", net))
        words = _label("\n".join(lines), quiet=True)
        words.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.over.addWidget(words)
        self.rows["Pins"] = words

    def _labels(self, things):
        page, uids = self.page, [one.uid for one in things]
        self._begin("Label" if len(things) == 1 else "%d labels" % len(things))
        if all(one.kind == "class" for one in things):
            self._line("Net class", self._shared(m.field_value(one, "Netclass") or one.text for one in things), lambda text: self._set(uids, "Netclass", text))
            return
        self._line("Net", self._shared(one.text for one in things), lambda text: self._rename(uids, text))
        self._combo("Counts", KINDS, self._shared(one.kind for one in things), lambda kind: self._do("Label", uids, lambda one: _kind(one, kind)))
        self._combo("Shape", SHAPES, self._shared(one.shape for one in things), lambda shape: self._do("Label", uids, lambda one: setattr(one, "shape", shape)))
        if len(things) == 1:
            self._net_words(things[0].uid)

    def _rename(self, uids, text):
        text = text.strip()
        if not text:
            self.page.tell("A net name needs at least one character.")
            return
        self._do("Name", uids, lambda one: setattr(one, "text", text))

    def _net(self, things):
        page = self.page
        names = {page.net_name(one.uid) for one in things}
        bus = any(getattr(one, "bus", False) for one in things)
        self._begin(("Bus" if bus else "Net %s" % next(iter(names))) if len(names) == 1 else "%d nets" % len(names))
        if len(names) != 1:
            self.over.addWidget(_label("\n".join(sorted(names, key=netlist.natural)), quiet=True))
            return
        uid = things[0].uid
        group = page.nets.group_of(uid, page.path)
        if group is None:
            return
        given = [label.text for label in group.labels if label.kind != "class"]
        from . import electronics_sch_ui as ui

        self._line("Name", given[0] if given else "", lambda text: page.do("Name", sch_ops.name_net, uid, text, ui._keep["scope"], page.path, connects=True), "no name of its own")
        self._combo(
            "Name goes to", [("The whole net", "all"), ("This sheet", "sheet"), ("This piece", "segment")], ui._keep["scope"],
            lambda scope: ui._keep.update(scope=scope),
        )
        self._net_words(uid)

    def _net_words(self, uid):
        nets = self.page.nets
        name = nets.net_of(uid, self.page.path)
        group = nets.group_of(uid, self.page.path)
        if group is not None and group.bus:
            words = "Its nets: %s" % (", ".join(group.nets) or "none: give it a name such as D[0..7]")
        else:
            pins = nets.nets.get(name, [])
            words = "%d pin%s: %s" % (len(pins), "" if len(pins) == 1 else "s", ", ".join("%s.%s" % (pin[0], pin[1]) for pin in pins[:60])) if pins else "It is on no pin yet."
            classes = nets.classes.get(name)
            if classes:
                words += "\nNet class: %s" % ", ".join(classes)
        made = _label(words, quiet=True)
        self.over.addWidget(made)
        self.rows["Words"] = made

    def _box(self, one):
        page = self.page
        self._begin("Sheet %s" % one.name)
        self._line("Name", one.name, lambda text: page.do("Rename Sheet", sch_ops.rename_sheet, one.uid, text))
        self._text("Pins", ", ".join(pin.text for pin in one.pins) or "none")
        for text, run in (("Open Sheet", lambda: page.enter(one)), ("Update Sheet Pins", lambda: page.update_sheet_pins(one.uid))):
            button = QtWidgets.QPushButton(text)
            button.clicked.connect(lambda _=False, run=run: self._guard(lambda _v: run(), None))
            self.over.addWidget(button)

    def _graphic(self, one):
        page = self.page
        self._begin("Text" if one.kind in ("text", "textbox") else "Drawing")
        if one.kind in ("text", "textbox"):
            box = QtWidgets.QPlainTextEdit(one.text)
            box.setMaximumHeight(110)
            self.form.addRow("Text", box)
            self.rows["Text"] = box
            button = QtWidgets.QPushButton("Apply")
            button.clicked.connect(lambda *_: self._guard(lambda _v: self._do("Text", [one.uid], lambda t: setattr(t, "text", box.toPlainText())), None))
            self.over.addWidget(button)
            style = one.style or m.TextStyle()
            sizes = [("%.4g mm" % (n / 1e6), n) for n in (1_000_000, 1_270_000, 1_500_000, 2_000_000, 2_540_000, 3_500_000, 5_000_000, 7_000_000)]
            if style.height not in [n for _t, n in sizes]:
                sizes.append(("%.4g mm" % (style.height / 1e6), style.height))

            def size(value):
                def change(text):
                    text.style = text.style or m.TextStyle()
                    text.style.height, text.style.width = value, 0

                self._do("Text", [one.uid], change)

            self._combo("Height", sizes, style.height, size)
            return
        self.over.addWidget(_label("Decoration: it connects nothing. Net does.", quiet=True))
        lines = [("Solid", ""), ("Dashes", "dash"), ("Dots", "dot"), ("Dash and dot", "dash_dot")]
        self._combo("Line", lines, one.line, lambda kind: page.do("Line", self._change_of(one.uid, "line", kind)))
        fills = [("None", ""), ("Solid", "solid"), ("Background", "background")]
        if one.kind != "arc":
            self._combo("Filling", fills, one.fill, lambda kind: page.do("Filling", self._change_of(one.uid, "fill", kind)))

    def _change_of(self, uid, name, value):
        def work(design):
            _file, one, _many = sch_ops.find(design, uid)
            setattr(one, name, value)
            return sch_ops.Did(self.page.sheet, changed=[one])

        return work

    def _sheet(self):
        """Nothing is chosen: the sheet's own."""
        page = self.page
        sheet = sch_ops.sheet_of(page.design, page.sheet)
        self._begin("Sheet")

        def change(name, value):
            def work(design):
                here = sch_ops.sheet_of(design, page.sheet)
                if name == "paper":
                    here.paper = value
                else:
                    setattr(here.title, name, value)
                return sch_ops.Did(page.sheet, changed=[here])

            page.do("Sheet Settings", work)

        lying = [("%s" % name, name) for name in PAPERS] + [("%s upright" % name, "%s portrait" % name) for name in PAPERS[:6]]
        if sheet.paper not in [value for _t, value in lying]:
            lying.append((sheet.paper, sheet.paper))
        self._combo("Paper", lying, sheet.paper, lambda value: change("paper", value))
        for name, key in (("Title", "title"), ("Company", "company"), ("Date", "date"), ("Revision", "revision")):
            written = getattr(sheet.title, key)
            self._line(name, written, lambda text, key=key: change(key, text))
            if "${" in written:  # (what it says, under what is written)
                self.form.addRow("", _label(page.said("${%s}" % {"title": "TITLE", "company": "COMPANY", "date": "ISSUE_DATE", "revision": "REVISION"}[key]), quiet=True))
        design = page.design
        parts_ = len(page.nets.parts)
        self.over.addWidget(_label("%d component%s, %d net%s in %s." % (
            parts_, "" if parts_ == 1 else "s", len(page.nets.nets), "" if len(page.nets.nets) == 1 else "s", design.name), quiet=True))


_NAMES = {
    m.SheetSymbol: "component", m.Wire: "piece of net", m.Label: "label", m.Junction: "junction", m.NoConnect: "no-connect mark",
    m.SheetBox: "sheet", m.Graphic: "drawing", m.BusEntry: "bus entry", m.SheetPin: "sheet pin",
}


def _kind(one, kind):
    one.kind = kind
    one.style.vertical = "bottom" if kind == "local" else ""


def _same(values):
    values = set(values)
    return next(iter(values)) if len(values) == 1 else None


# ------------------------------------------------------------------------------------------------- Errors
class _Wrapped(QtWidgets.QStyledItemDelegate):
    """The lines of a tree with one column, whole: over several rows where they are long."""

    def __init__(self, tree):
        super().__init__(tree)
        self.wide = 0
        tree.viewport().installEventFilter(self)

    def eventFilter(self, thing, event):  # noqa: N802
        if event.type() == QtCore.QEvent.Resize and event.size().width() != self.wide:
            self.wide = event.size().width()
            self.parent().scheduleDelayedItemsLayout()
        return super().eventFilter(thing, event)

    def sizeHint(self, option, index):  # noqa: N802
        deep, up = 1, index.parent()
        while up.isValid():
            deep, up = deep + 1, up.parent()
        wide = max(60, self.parent().viewport().width() - deep * self.parent().indentation() - 8)
        box = self.parent().fontMetrics().boundingRect(QtCore.QRect(0, 0, wide, 10_000), QtCore.Qt.TextWordWrap, str(index.data() or ""))
        return QtCore.QSize(wide, box.height() + 4)


class ErrorsPanel(QtWidgets.QWidget):
    """What the ERC found: a click goes there, Approve takes it off the list for good."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.live = False
        self.setObjectName("Fission180ElecErrors")
        self.setStyleSheet(STYLE)
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(8, 8, 8, 8)
        top = QtWidgets.QHBoxLayout()
        self.run = QtWidgets.QPushButton("Run ERC")
        self.run.setObjectName("Fission180ElecErcRun")
        self.keep = QtWidgets.QCheckBox("Live")
        self.keep.setToolTip("Check again after every change and mark it on the sheet")
        top.addWidget(self.run)
        top.addWidget(self.keep)
        top.addStretch(1)
        layout_items.add_layout(over, top)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("Fission180ElecErrorList")
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(12)
        self.tree.setWordWrap(True)
        self.tree.setItemDelegate(_Wrapped(self.tree))
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.tree.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        over.addWidget(self.tree, 1)
        row = QtWidgets.QHBoxLayout()
        self.approve, self.disapprove = QtWidgets.QPushButton("Approve"), QtWidgets.QPushButton("Disapprove")
        self.approve.setToolTip("It is meant so: off the list, also in later checks")
        self.fix = QtWidgets.QPushButton("Fix")
        self.fix.setObjectName("Fission180ElecErcFix")
        self.fix.hide()
        over.addWidget(self.fix)
        row.addWidget(self.approve)
        row.addWidget(self.disapprove)
        layout_items.add_layout(over, row)
        self.words = _label("The check has not run yet.", quiet=True)
        over.addWidget(self.words)
        self.run.clicked.connect(lambda *_: self._run())
        self.keep.toggled.connect(self._live)
        self.tree.itemClicked.connect(lambda item, _c: self._go(item))
        self.tree.itemActivated.connect(lambda item, _c: self._go(item))
        self.tree.customContextMenuRequested.connect(self._menu)
        self.fix.clicked.connect(lambda *_: self._mend())
        self.tree.itemSelectionChanged.connect(self._fixes)
        self.approve.clicked.connect(lambda *_: self._accept(True))
        self.disapprove.clicked.connect(lambda *_: self._accept(False))
        self.refresh()

    def _run(self):
        self.keep.setChecked(True)
        self.page.check()

    def _live(self, on):
        self.live = on
        if on and not self.page.findings:
            self.page.check(show=False)

    def refresh(self):
        findings = self.page.findings
        accepted = set(self.page.design.rules.exclusions) if self.page.alive() else set()
        groups = {"Errors": [], "Warnings": [], "Approved": []}
        for one in findings:
            if one.severity == "ignore":
                continue
            groups["Approved" if one.key() in accepted else "Errors" if one.severity == "error" else "Warnings"].append(one)
        chosen = {item.data(0, ROLE) for item in self.tree.selectedItems()}
        self.tree.clear()
        palette = draw.Palette()
        for name, role in (("Errors", "error"), ("Warnings", "warning"), ("Approved", "accepted")):
            if not groups[name]:
                continue
            head = QtWidgets.QTreeWidgetItem(["%s (%d)" % (name, len(groups[name]))])
            head.setFlags(QtCore.Qt.ItemIsEnabled)
            head.setForeground(0, palette.colour(role))
            self.tree.addTopLevelItem(head)
            for one in groups[name]:
                words = draw.plain(one.text)
                item = QtWidgets.QTreeWidgetItem([words])
                item.setToolTip(0, "%s\n%s" % (words, one.rule))
                item.setData(0, ROLE, one.key())
                head.addChild(item)
                item.setSelected(one.key() in chosen)
            head.setExpanded(name != "Approved")
        self._fixes()
        ran = self.page.checked
        open_ = len(groups["Errors"]) + len(groups["Warnings"])
        self.words.setText("The check has not run yet." if not ran else "Nothing found: the schematic follows the rules." if not open_ else "Click a line to go there.")
        if ran and self.page.erc_notes:
            self.words.setText("%s Not checked: %s" % (self.words.text(), " ".join(self.page.erc_notes)))

    def old(self):
        """The list is of the drawing before the last change (a check that takes long does not run by itself)."""
        self.words.setText("The drawing has changed since. The check takes %.1f s here, so it does not run by itself: Run ERC." % self.page.erc_seconds)

    def _finding(self, item):
        key = item.data(0, ROLE)
        return next((one for one in self.page.findings if one.key() == key), None) if key else None

    def open(self, key):
        """Chooses the line of a finding and goes there; False when the check does not find it (any more)."""
        for n in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(n)
            for item in map(head.child, range(head.childCount())):
                if item.data(0, ROLE) == key:
                    self.tree.setCurrentItem(item)
                    self._go(item)
                    return True
        return False

    def _go(self, item):
        one = self._finding(item)
        if one is None:
            return
        uid = next((uid for uid in one.items if sch_ops.find(self.page.design, uid) is not None), None)
        self.page.go_to(uid, one.place, one.sheet or None, choose=uid is not None)

    def _fix_of(self, item):
        try:
            return self.page.fix_of(self._finding(item)) if item is not None else None
        except Exception as exc:
            warn("ERC, a fix: %s" % exc)
            return None

    def _fixes(self):
        """The button for what one click can put right, while such a line is chosen."""
        items = self.tree.selectedItems()
        fix = self._fix_of(items[0]) if len(items) == 1 else None
        self.fix.setVisible(fix is not None)
        if fix is not None:
            self.fix.setText(fix[0])

    def _mend(self):
        items = self.tree.selectedItems()
        fix = self._fix_of(items[0]) if len(items) == 1 else None
        if fix is not None:
            fix[1]()

    def _accept(self, yes):
        keys = [item.data(0, ROLE) for item in self.tree.selectedItems() if item.data(0, ROLE)]
        if keys:
            self.page.accept(keys, yes)

    def _menu(self, at):
        item = self.tree.itemAt(at)
        if item is None or item.data(0, ROLE) is None:
            return
        menu = QtWidgets.QMenu(self)
        fix = self._fix_of(item)
        fill_menu(menu, ([fix] if fix else []) + [
            ("Go There", lambda: self._go(item)), ("Approve", lambda: self._accept(True)), ("Disapprove", lambda: self._accept(False)), None,
            ("Approve All", lambda: self.page.accept([one.key() for one in self.page.findings], True)),
        ])
        menu.popup(self.tree.viewport().mapToGlobal(at))


# ------------------------------------------------------------------------------------------------- Find
class FindPanel(QtWidgets.QWidget):
    """Components and Nets of the whole design (Fusion's Design Manager): a click goes there and lights it."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setObjectName("Fission180ElecFind")
        self.setStyleSheet(STYLE)
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(8, 8, 8, 8)
        self.kind = QtWidgets.QComboBox()
        self.kind.addItems(["Components", "Nets"])
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("Fission180ElecFindText")
        self.search.setPlaceholderText("R1, 10k, GND...")
        self.search.setClearButtonEnabled(True)
        self.table = QtWidgets.QTreeWidget()
        self.table.setObjectName("Fission180ElecFindList")
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        over.addWidget(self.kind)
        over.addWidget(self.search)
        over.addWidget(self.table, 1)
        self._shown = None
        self.kind.currentIndexChanged.connect(lambda *_: self.refresh(True))
        self.search.textChanged.connect(lambda *_: self.refresh(True))
        self.search.returnPressed.connect(self._first)
        self.table.itemClicked.connect(lambda item, _c: self._go(item))
        self.table.itemActivated.connect(lambda item, _c: self._go(item))

    def showEvent(self, event):
        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self.refresh)

    def look(self):
        self.search.setFocus()
        self.search.selectAll()
        self.refresh(True)

    def refresh(self, anew=False):
        """Only while it is seen (it asks for the whole netlist)."""
        try:
            if not self.isVisible() and not anew or not self.page.alive():
                return
            nets, words = self.page.nets, self.search.text().lower().split()
            rows = []
            if self.kind.currentIndex() == 0:
                head = ["Name", "Value", "Footprint"]
                for name in sorted(nets.parts, key=netlist.natural):
                    one = nets.parts[name]
                    row = [name, one.value, one.footprint.split(":")[-1]]
                    if all(word in " ".join(row).lower() for word in words):
                        rows.append((row, ("part", name)))
            else:
                head = ["Net", "Pins"]
                for name in sorted(nets.nets, key=netlist.natural):
                    if all(word in name.lower() for word in words):
                        rows.append(([name, str(len(nets.nets[name]))], ("net", name)))
            if (head, rows) == self._shown:
                return
            self._shown = (head, rows)
            self.table.clear()
            self.table.setColumnCount(len(head))
            self.table.setHeaderLabels(head)
            for row, data in rows[:5000]:
                item = QtWidgets.QTreeWidgetItem(row)
                item.setData(0, ROLE, "%s:%s" % data)
                self.table.addTopLevelItem(item)
        except Exception as exc:
            warn("find: %s" % exc)

    def _first(self):
        item = self.table.topLevelItem(0)
        if item is not None:
            self.table.setCurrentItem(item)
            self._go(item)

    def _go(self, item):
        kind, _colon, name = (item.data(0, ROLE) or "").partition(":")
        self.go(kind, name)

    def go(self, kind, name):
        """Shows a part or a net. Again on a net: the next sheet it is on."""
        page = self.page
        if kind == "part":
            info = page.nets.parts.get(name)
            if info is None or not info.placed:
                return False
            use, symbol, _unit = info.placed[0]
            return page.go_to(symbol.uid, path=use.path)
        groups = [group for group in page.nets.groups if group.net == name and not group.bus]
        if not groups:
            return False
        here = [group for group in groups if group.use.path == page.path]
        paths = list(dict.fromkeys(group.use.path for group in groups))
        lit = any(page.net_name(key) == name for key in page.canvas.selection if isinstance(key, str))
        if not here or (lit and len(paths) > 1):
            path = paths[(paths.index(page.path) + 1) % len(paths)] if page.path in paths else paths[0]
            here = [group for group in groups if group.use.path == path]
            page.go_to(path=path)
        uids = [uid for group in here for uid in group.uids()]
        parts_ = [pin.symbol.uid for group in here for pin in group.pins]
        page.canvas.choose(uids or parts_)
        page.canvas.go_to(page.box_of(uids + parts_))
        return True


# ------------------------------------------------------------------------------------------------- the sheets
LONG = 26  # letters of a sheet's name on its tab


class SheetsBar(QtWidgets.QWidget):
    """The design's sheets as tabs under the picture, with + for a new one."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setObjectName("Fission180ElecSheets")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(4, 0, 4, 0)
        row.setSpacing(2)
        self.tabs = QtWidgets.QTabBar()
        self.tabs.setObjectName("Fission180ElecSheetTabs")
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.setSizePolicy(QtWidgets.QSizePolicy.Maximum, QtWidgets.QSizePolicy.Fixed)
        self.tabs.setUsesScrollButtons(True)  # (names stay whole: the row scrolls, _short cuts very long ones)
        self.tabs.setElideMode(QtCore.Qt.ElideNone)
        self.tabs.setFocusPolicy(QtCore.Qt.NoFocus)
        self.tabs.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.plus = QtWidgets.QToolButton()
        self.plus.setObjectName("Fission180ElecNewSheet")
        self.plus.setText("+")
        self.plus.setToolTip("New Sheet")
        self.plus.setAutoRaise(True)
        self.plus.setFocusPolicy(QtCore.Qt.NoFocus)
        self.all = QtWidgets.QToolButton()
        self.all.setObjectName("Fission180ElecAllSheets")
        self.all.setArrowType(QtCore.Qt.UpArrow)
        self.all.setToolTip("All sheets")
        self.all.setAutoRaise(True)
        self.all.setFocusPolicy(QtCore.Qt.NoFocus)
        self.all.clicked.connect(lambda *_: self.show_all())
        row.addWidget(self.all)
        row.addWidget(self.tabs)
        row.addWidget(self.plus)
        row.addStretch(1)
        self._shown, self._filling, self.editor = None, False, None
        self.tabs.currentChanged.connect(self._clicked)
        self.tabs.tabBarDoubleClicked.connect(self.rename_inline)
        self.tabs.customContextMenuRequested.connect(self._menu)
        self.plus.clicked.connect(lambda *_: QtCore.QTimer.singleShot(0, self.page.new_sheet))

    def refresh(self):
        page = self.page
        uses = netlist.by_page(netlist.uses(page.design.schematic))
        names = [self.name(use) for use in uses]
        state = [(use.path, use.name, use.page, name) for use, name in zip(uses, names)]
        if state != self._shown:
            self._shown, self._filling = state, True
            try:
                while self.tabs.count():
                    self.tabs.removeTab(0)
                for use, name in zip(uses, names):
                    index = self.tabs.addTab(name if len(name) <= LONG else name[: LONG - 1].rstrip() + "…")
                    self.tabs.setTabData(index, use.path)
                    where = use.name.strip("/").replace("/", " > ")
                    self.tabs.setTabToolTip(index, "%s%s\nRight click for more" % (
                        ("Page %s: " % use.page) if use.page else "", where if where and where != name else name))
            finally:
                self._filling = False
            self.all.setVisible(len(uses) > 1)
        now = next((n for n in range(self.tabs.count()) if self.tabs.tabData(n) == page.path), -1)
        if now >= 0 and now != self.tabs.currentIndex():
            self._filling = True
            try:
                self.tabs.setCurrentIndex(now)
            finally:
                self._filling = False

    def name(self, use):
        """What its tab says: its name on the box, of the first sheet its title."""
        return textvars.sheet_name(self.page.design, use)

    def tree(self):
        """[(the sheet's Use, its name, how deep)]: each sheet under the one its box stands on, side by side in the order of the pages."""
        uses = netlist.uses(self.page.design.schematic)
        inside = {}
        for use in uses[1:]:
            inside.setdefault(use.parent.path, []).append(use)

        def go(use, deep):
            yield use, self.name(use), deep
            for one in netlist.by_page(inside.get(use.path, [])):
                yield from go(one, deep + 1)

        return list(go(uses[0], 0))

    def all_entries(self):
        def go(use):
            return lambda: self.page.show_sheet(use.file, use.path)

        return [
            ("%s%s%s" % ("      " * deep, name.replace("&", "&&"), "\t%s" % use.page if use.page else ""), go(use), True, use.path == self.page.path)
            for use, name, deep in self.tree()
        ]

    def show_all(self):
        """The list of all sheets, the hierarchy as steps."""
        menu = QtWidgets.QMenu(self)
        menu.setObjectName("Fission180ElecSheetList")
        menu.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        fill_menu(menu, self.all_entries())
        menu.popup(self.all.mapToGlobal(QtCore.QPoint(0, -menu.sizeHint().height())))
        return menu

    def _clicked(self, index):
        if self._filling or index < 0:
            return
        path = self.tabs.tabData(index)

        def go():
            use = next((one for one in netlist.uses(self.page.design.schematic) if one.path == path), None)
            if use is not None and self.page.alive():
                self.page.show_sheet(use.file, use.path)

        QtCore.QTimer.singleShot(0, go)

    def rename_inline(self, index):
        """A box on the tab to type another name."""
        if index < 0:
            return None
        path = self.tabs.tabData(index)
        if self.editor is not None:
            self.editor.deleteLater()
        use = next((one for one in netlist.uses(self.page.design.schematic) if one.path == path), None)
        written = "" if use is None else use.box.name if use.box is not None else use.sheet.title.title  # (with its ${...})
        box = self.editor = QtWidgets.QLineEdit(written or self.tabs.tabText(index), self.tabs)
        box.setObjectName("Fission180ElecSheetName")
        box.setGeometry(self.tabs.tabRect(index).adjusted(0, 0, 30, 0))
        box.selectAll()
        box.show()
        box.setFocus()

        def done():
            if self.editor is not box:
                return
            self.editor = None
            text = box.text().strip()
            box.hide()
            box.deleteLater()
            if text:
                why = self.page.rename_sheet(path, text)
                if why:
                    self.page.tell(why)

        box.editingFinished.connect(lambda: QtCore.QTimer.singleShot(0, done))
        return box

    def _menu(self, at):
        menu = QtWidgets.QMenu(self)
        fill_menu(menu, self.entries(self.tabs.tabAt(at)))
        menu.popup(self.tabs.mapToGlobal(at))

    def entries(self, index):
        entries = [("New Sheet", self.page.new_sheet)]
        if index >= 0:
            path = self.tabs.tabData(index)
            first = path.count("/") == 1
            entries += [
                None, ("Rename...", lambda: self.rename_inline(index)),
                ("Delete Sheet", lambda: self.page.delete_sheet(path), "The first sheet stays" if first else True),
            ]
        return entries


class Strip(QtWidgets.QFrame):
    """A question that does not stop the work: a line with buttons under the picture. The next step takes it away."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setObjectName("Fission180ElecStrip")
        self.setStyleSheet("#Fission180ElecStrip { background: #3a4457; border-top: 1px solid #3fa9f5; } #Fission180ElecStrip QLabel { color: #f0f3f7; }")
        self.row = QtWidgets.QHBoxLayout(self)
        self.row.setContentsMargins(10, 4, 10, 4)
        self.hide()
        self.choices = []

    def ask(self, words, choices):
        """[(text, function or None)]"""
        while self.row.count():
            item = self.row.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.row.addWidget(QtWidgets.QLabel(words))
        self.choices = [text for text, _run in choices]
        for text, run in choices:
            button = QtWidgets.QPushButton(text)
            button.setFocusPolicy(QtCore.Qt.NoFocus)
            button.clicked.connect(lambda _=False, run=run: self._take(run))
            self.row.addWidget(button)
        self.row.addStretch(1)
        self.show()

    def take(self, text):
        """As if the button `text` was clicked."""
        for button in self.findChildren(QtWidgets.QPushButton):
            if self.row.indexOf(button) >= 0 and button.text() == text:
                button.click()
                return True
        return False

    def _take(self, run):
        self.hide()
        if run is not None:
            try:
                run()
            except Exception as exc:
                warn("electronics: %s" % exc)
