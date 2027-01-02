# SPDX-License-Identifier: LGPL-2.1-or-later
"""The panels beside the board: Inspector (what is chosen, or the tool in hand, as rows to change), Layers (what shows, the
active layer, what a click may take) and Errors (what the rule check found). The editor (electronics_pcb_ui.BoardEditor)
gives them what they show; a change goes back through a Row's `apply` or the editor's own functions."""

from dataclasses import dataclass, field

from . import layout_items, warn
from .compat import QtCore, QtGui, QtWidgets
from .electronics_canvas import length_text, read_length
from .electronics_pcb_draw import title
from .i18n import Text, english, pair, shown, tfmt, tjoin, tr, trn


@dataclass
class Row:
    """One line of the Inspector. `kind`: "head", "info", "length" (nm), "angle", "number", "text", "choice", "bool", "button".
    `apply(value)` may raise ValueError with words for the person; None: it only shows."""

    label: str
    kind: str = "info"
    value: object = ""
    apply: object = None
    choices: list = field(default_factory=list)  # [(value, text)]
    hint: str = ""

    def shape(self):
        return self.label, self.kind, self.apply is None, tuple(self.choices), self.hint


MIXED = object()  # the chosen things do not agree

# what the check calls its rules, for a person (KiCad's names of them)
RULE_NAMES = {
    "annular_width": tr("annular width"),
    "clearance": tr("clearance"),
    "connection_width": tr("connection width"),
    "copper_edge_clearance": tr("copper edge clearance"),
    "courtyards_overlap": tr("courtyards overlap"),
    "diff_pair_gap_out_of_range": tr("diff pair gap out of range"),
    "diff_pair_uncoupled_length_too_long": tr("diff pair uncoupled length too long"),
    "drill_out_of_range": tr("drill out of range"),
    "duplicate_footprints": tr("duplicate footprints"),
    "extra_footprint": tr("extra footprint"),
    "footprint_symbol_field_mismatch": tr("footprint symbol field mismatch"),
    "footprint_symbol_mismatch": tr("footprint symbol mismatch"),
    "footprint_type_mismatch": tr("footprint type mismatch"),
    "hole_clearance": tr("hole clearance"),
    "hole_to_hole": tr("hole to hole"),
    "holes_co_located": tr("holes co located"),
    "invalid_outline": tr("invalid outline"),
    "isolated_copper": tr("isolated copper"),
    "item_on_disabled_layer": tr("item on disabled layer"),
    "items_not_allowed": tr("items not allowed"),
    "length_out_of_range": tr("length out of range"),
    "malformed_courtyard": tr("malformed courtyard"),
    "microvia_drill_out_of_range": tr("microvia drill out of range"),
    "mirrored_text_on_front_layer": tr("mirrored text on front layer"),
    "missing_courtyard": tr("missing courtyard"),
    "missing_footprint": tr("missing footprint"),
    "net_conflict": tr("net conflict"),
    "nonmirrored_text_on_back_layer": tr("nonmirrored text on back layer"),
    "npth_inside_courtyard": tr("npth inside courtyard"),
    "padstack": tr("padstack"),
    "padstack_invalid": tr("padstack invalid"),
    "pth_inside_courtyard": tr("pth inside courtyard"),
    "shorting_items": tr("shorting items"),
    "silk_edge_clearance": tr("silk edge clearance"),
    "silk_over_copper": tr("silk over copper"),
    "silk_overlap": tr("silk overlap"),
    "skew_out_of_range": tr("skew out of range"),
    "solder_mask_bridge": tr("solder mask bridge"),
    "starved_thermal": tr("starved thermal"),
    "text_height": tr("text height"),
    "text_on_edge_cuts": tr("text on edge cuts"),
    "text_thickness": tr("text thickness"),
    "too_many_vias": tr("too many vias"),
    "track_dangling": tr("track dangling"),
    "track_segment_length": tr("track segment length"),
    "track_width": tr("track width"),
    "tracks_crossing": tr("tracks crossing"),
    "unconnected_items": tr("unconnected items"),
    "unresolved_variable": tr("unresolved variable"),
    "via_dangling": tr("via dangling"),
    "via_diameter": tr("via diameter"),
    "zones_intersect": tr("zones intersect"),
}


def rule_name(rule, heading=False):
    """ "text height"; as a heading "Text height"."""
    name = RULE_NAMES.get(rule, rule.replace("_", " "))
    if not heading:
        return name
    return pair(english(name).capitalize(), shown(name)[:1].upper() + shown(name)[1:]) if isinstance(name, Text) else name.capitalize()


class ValueEdit(QtWidgets.QLineEdit):
    """A value: Enter or leaving it takes it; a wrong one stays, red, with why; Esc gives the old one back."""

    def __init__(self, panel, row):
        super().__init__()
        self.panel, self.row, self.shown = panel, row, None
        self.editingFinished.connect(self._take)
        self.put(row)

    def put(self, row):
        self.row = row
        text = self.panel.text_of(row)
        if text != self.shown or not self.hasFocus():
            self.shown = text
            self.setText(text)
            self.setCursorPosition(0)
            self._mark("")

    def _mark(self, why):
        self.setStyleSheet("QLineEdit { border: 1px solid #ef6f6c; }" if why else "")
        self.setToolTip(why or self.row.hint)

    def _take(self):
        if self.text() == self.shown:
            self._mark("")
            return
        try:
            value = self.panel.read(self.row, self.text())
            before, self.shown = self.shown, self.text()
            try:
                self.row.apply(value)
            except ValueError:
                self.shown = before
                raise
            self._mark("")
        except ValueError as exc:
            self._mark(str(exc))
            self.panel.editor.say(str(exc))
        except RuntimeError:
            pass  # (the row is gone: what it did changed the selection)
        except Exception as exc:
            warn("electronics, %s: %s" % (self.row.label, exc))

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self.setText(self.shown or "")
            self._mark("")
            self.panel.editor.canvas.setFocus()
            event.accept()
            return
        super().keyPressEvent(event)

    def event(self, event):
        if event.type() == QtCore.QEvent.ShortcutOverride:
            event.accept()  # (no letter typed here is a command)
            return True
        return super().event(event)


def _see_through(area):
    """A scroll area without a ground of its own: the panel's shows, in every look. (After each setWidget(), which gives
    the widget a ground.)"""
    for one in (area.viewport(), area.widget()):
        if one is not None:
            one.setAutoFillBackground(False)
            one.setAttribute(QtCore.Qt.WA_StyledBackground, False)
    area.setStyleSheet("QScrollArea { background: transparent; }")


class Inspector(QtWidgets.QScrollArea):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setObjectName("Fission180PcbInspector")
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.rows, self.boxes, self.shape = [], [], None

    def text_of(self, row):
        if row.value is MIXED:
            return tr("(different)") if row.kind != "bool" else ""
        if row.kind == "length":
            return length_text(row.value, self.editor.unit)
        if row.kind == "angle":
            return ("%.3f" % row.value).rstrip("0").rstrip(".") + "\u00b0"
        if row.kind == "number":
            return "%g" % row.value
        return str(row.value)

    def read(self, row, text):
        if row.kind == "length":
            return read_length(text, self.editor.unit)
        if row.kind in ("angle", "number"):
            from . import typed_number

            text = text.replace("\u00b0", "").strip()
            if not text:
                raise ValueError(tr("Type a number."))
            return typed_number.worked_out(text)
        return text

    def show_rows(self, name, rows):
        shape = (name, tuple(row.shape() for row in rows))
        self.rows = rows
        if shape == self.shape:
            for box, row in zip(self.boxes, rows):
                self._put(box, row)
            return
        self.shape = shape
        inner = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(inner)
        form.setContentsMargins(10, 8, 10, 8)
        form.setVerticalSpacing(5)
        form.setRowWrapPolicy(QtWidgets.QFormLayout.WrapLongRows)  # (a narrow panel: the box goes below its name)
        form.setLabelAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        head = QtWidgets.QLabel(name)
        head.setObjectName("Fission180PcbInspectorHead")
        head.setWordWrap(True)
        head.setStyleSheet("font-weight: bold;")
        form.addRow(head)
        self.boxes = [self._box(form, row) for row in rows]
        old = self.takeWidget()
        self.setWidget(inner)
        _see_through(self)
        if old is not None:
            old.hide()
            old.deleteLater()

    def _box(self, form, row):
        if row.kind == "head":
            box = QtWidgets.QLabel(row.label)
            box.setStyleSheet("font-weight: bold; margin-top: 6px;")
            form.addRow(box)
            return box
        if row.kind == "button":
            box = QtWidgets.QPushButton(row.label)
            box.setToolTip(row.hint)
            box.setProperty("fission180Row", row.label)
            box.clicked.connect(lambda _=False, box=box: self._click(box))
            box._row = row
            form.addRow(box)
            return box
        if row.kind == "bool":
            box = QtWidgets.QCheckBox(row.label)
            box.toggled.connect(lambda on, box=box: self._changed(box, on))
            form.addRow(box)
        else:
            if row.kind == "choice":
                box = QtWidgets.QComboBox()
                for value, text in row.choices:
                    box.addItem(text, value)
                box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
                box.setMinimumContentsLength(6)
                box.activated.connect(lambda _n, box=box: self._changed(box, box.currentData()))
            elif row.kind == "info" or row.apply is None:
                box = QtWidgets.QLabel()
                box.setWordWrap(True)
                box.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
            else:
                box = ValueEdit(self, row)
            label = QtWidgets.QLabel(row.label)
            label.setToolTip(row.hint)
            form.addRow(label, box)
        box.setProperty("fission180Row", row.label)
        box.setToolTip(row.hint)
        box._row = row
        self._put(box, row)
        return box

    def _put(self, box, row):
        box._row = row
        if isinstance(box, ValueEdit):
            box.put(row)
        elif isinstance(box, QtWidgets.QCheckBox):
            box.blockSignals(True)
            box.setTristate(row.value is MIXED)
            box.setCheckState(QtCore.Qt.PartiallyChecked if row.value is MIXED else QtCore.Qt.Checked if row.value else QtCore.Qt.Unchecked)
            box.setEnabled(row.apply is not None)
            box.blockSignals(False)
        elif isinstance(box, QtWidgets.QComboBox):
            box.blockSignals(True)
            at = -1 if row.value is MIXED else next((n for n, (value, _t) in enumerate(row.choices) if value == row.value), -1)
            box.setCurrentIndex(at)
            box.setEnabled(row.apply is not None)
            box.blockSignals(False)
        elif isinstance(box, QtWidgets.QLabel) and row.kind != "head":
            box.setText(self.text_of(row))

    def _click(self, box):
        try:
            box._row.apply()
        except ValueError as exc:
            self.editor.say(str(exc))
        except Exception as exc:
            warn("electronics, %s: %s" % (box._row.label, exc))

    def _changed(self, box, value):
        row = box._row
        try:
            row.apply(value)
        except ValueError as exc:
            self.editor.say(str(exc))
            self._put(box, row)
        except Exception as exc:
            warn("electronics, %s: %s" % (row.label, exc))

    def box(self, label):
        """The widget of the row with this label (tests)."""
        return next((box for box, row in zip(self.boxes, self.rows) if row.label == label), None)

    def type_into(self, label, text):
        """As a person: into the row, then Enter (tests)."""
        box = self.box(label)
        box.setText(text)
        box.editingFinished.emit()


# ------------------------------------------------------------------------------------------------- layers
class Swatch(QtWidgets.QToolButton):
    def __init__(self, call):
        super().__init__()
        self.setFixedSize(18, 14)
        self.setFocusPolicy(QtCore.Qt.NoFocus)
        self.clicked.connect(call)

    def show_colour(self, name):
        self.setStyleSheet("QToolButton { background: %s; border: 1px solid #7a828e; border-radius: 2px; }" % name)


class Layers(QtWidgets.QScrollArea):
    FILTER = (("footprint", tr("Parts")), ("field", tr("Names and values")), ("track", tr("Traces")), ("via", tr("Vias")), ("zone", tr("Pours and keep-outs")),
              ("edge", tr("Board outline")), ("graphic", tr("Drawings and texts")), ("locked", tr("Locked things")))

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setObjectName("Fission180PcbLayers")
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.names, self.rows, self.checks, self.filters = None, {}, {}, {}
        self.refresh()

    def _build(self, names):
        self.names, self.rows = names, {}
        editor = self.editor
        inner = QtWidgets.QWidget()
        over = QtWidgets.QVBoxLayout(inner)
        over.setContentsMargins(10, 8, 10, 8)
        over.setSpacing(3)
        shows = QtWidgets.QComboBox()
        shows.setObjectName("Fission180PcbLayerSets")
        for text in (tr("Show..."), tr("Usual layers"), tr("Top side only"), tr("Bottom side only"), tr("Copper only"), tr("Everything")):
            shows.addItem(text)
        shows.activated.connect(lambda n: self._set(shows, n))
        over.addWidget(shows)
        copper = [n for n in names if n.endswith(".Cu")]
        groups = [(tr("Copper (click a name: the active layer)"), copper), (tr("Board"), [n for n in names if n in ("Edge.Cuts", "Margin")]),
                  (tr("Top side"), [n for n in names if n.startswith("F.") and n not in copper]),
                  (tr("Bottom side"), [n for n in names if n.startswith("B.") and n not in copper])]
        there = {n for _t, those in groups for n in those}
        groups.append((tr("Others"), [n for n in names if n not in there]))
        group = QtWidgets.QButtonGroup(inner)
        for text, those in groups:
            if not those:
                continue
            head = QtWidgets.QLabel(text)
            head.setWordWrap(True)
            head.setStyleSheet("font-weight: bold; margin-top: 6px;")
            over.addWidget(head)
            for name in those:
                line = QtWidgets.QHBoxLayout()
                line.setSpacing(6)
                see = QtWidgets.QCheckBox()
                see.setObjectName("Fission180PcbSee_" + name)
                see.setToolTip(tr("Show or hide this layer"))
                see.setFocusPolicy(QtCore.Qt.NoFocus)
                see.toggled.connect(lambda on, name=name: editor.show_layer(name, on))
                swatch = Swatch(lambda _=False, name=name: self._colour(name))
                swatch.setToolTip(tr("Another colour"))
                line.addWidget(see)
                line.addWidget(swatch)
                if name in copper:
                    label = QtWidgets.QRadioButton(title(editor.design.board, name))
                    label.setObjectName("Fission180PcbActive_" + name)
                    label.setToolTip(tr("{layer}: new traces and pours go on the active layer", layer=name))
                    label.setFocusPolicy(QtCore.Qt.NoFocus)
                    group.addButton(label)
                    label.clicked.connect(lambda _=False, name=name: editor.set_active(name))
                else:
                    label = QtWidgets.QLabel(title(editor.design.board, name))
                    label.setToolTip(name)
                line.addWidget(label, 1)
                layout_items.add_layout(over, line)
                self.rows[name] = (see, swatch, label)
        head = QtWidgets.QLabel(tr("Show"))
        head.setStyleSheet("font-weight: bold; margin-top: 6px;")
        over.addWidget(head)
        self.checks = {}
        for key, text in (("dim", tr("Other copper layers fainter")), ("fills", tr("Copper of the pours")), ("airwires", tr("Airwires")),
                          ("names", tr("Numbers and nets on pads")), ("live", tr("Rule check while moving"))):
            box = QtWidgets.QCheckBox(text)
            box.setObjectName("Fission180PcbShow_" + key)
            box.setFocusPolicy(QtCore.Qt.NoFocus)
            box.toggled.connect(lambda on, key=key: editor.set_look(key, on))
            over.addWidget(box)
            self.checks[key] = box
        head = QtWidgets.QLabel(tr("A click takes"))
        head.setStyleSheet("font-weight: bold; margin-top: 6px;")
        head.setObjectName("Fission180PcbFilterHead")
        over.addWidget(head)
        self.filters = {}
        for key, text in self.FILTER:
            box = QtWidgets.QCheckBox(text)
            box.setObjectName("Fission180PcbFilter_" + key)
            box.setFocusPolicy(QtCore.Qt.NoFocus)
            box.toggled.connect(lambda on, key=key: editor.set_filter(key, on))
            over.addWidget(box)
            self.filters[key] = box
        over.addStretch(1)
        self.setWidget(inner)
        _see_through(self)

    def refresh(self):
        editor = self.editor
        names = [one.name for one in editor.design.board.layers] or list(editor.design.board.copper)
        names = [n for n in names if n.endswith(".Cu")] + [n for n in names if not n.endswith(".Cu")]
        names.sort(key=lambda n: editor.design.board.copper.index(n) if n in editor.design.board.copper else 999)
        titles = [title(editor.design.board, n) for n in names]
        if (names, titles) != self.names:
            self._build((names, titles)[0])
            self.names = (names, titles)
        look, palette = editor.look, editor.canvas.palette_
        for name, (see, swatch, label) in self.rows.items():
            see.blockSignals(True)
            see.setChecked(look.shows(name))
            see.blockSignals(False)
            swatch.show_colour(palette.hex(look.colours.get(name) or name)[:7])
            if isinstance(label, QtWidgets.QRadioButton):
                label.blockSignals(True)
                label.setChecked(name == look.active)
                label.blockSignals(False)
        for key, box in self.checks.items():
            box.blockSignals(True)
            box.setChecked(editor.live_on if key == "live" else getattr(look, "fainter" if key == "dim" else key))
            box.blockSignals(False)
        for key, box in self.filters.items():
            box.blockSignals(True)
            box.setChecked(key not in editor.filtered)
            box.blockSignals(False)

    def _set(self, box, number):
        box.setCurrentIndex(0)
        names = self.names[0]
        from .electronics_pcb_draw import Look

        usual = Look().hidden
        hidden = {
            1: usual,
            2: usual | {n for n in names if n.startswith("B.") or n.startswith("In")},
            3: usual | {n for n in names if n.startswith("F.") or n.startswith("In")},
            4: {n for n in names if not n.endswith(".Cu") and n != "Edge.Cuts"},
            5: set(),
        }.get(number)
        if hidden is not None:
            if number in (2, 3):
                self.editor.set_active("F.Cu" if number == 2 else "B.Cu")
            self.editor.set_hidden(hidden)

    def _colour(self, name):
        editor = self.editor
        now = QtGui.QColor(editor.canvas.palette_.hex(editor.look.colours.get(name) or name)[:7])
        got = QtWidgets.QColorDialog.getColor(now, self, tr("Colour of {layer}", layer=title(editor.design.board, name)))
        if got.isValid():
            editor.set_colour(name, got.name())


# ------------------------------------------------------------------------------------------------- errors
class Errors(QtWidgets.QWidget):
    """What the rule check found; a click goes there."""

    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.setObjectName("Fission180PcbErrors")
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(6, 6, 6, 6)
        line = QtWidgets.QHBoxLayout()
        self.run = QtWidgets.QPushButton(tr("Check Design Rules"))
        self.run.setObjectName("Fission180PcbRunDrc")
        self.run.clicked.connect(lambda: editor.check())
        line.addWidget(self.run)
        line.addStretch(1)
        layout_items.add_layout(over, line)
        self.count = QtWidgets.QLabel(tr("Not checked yet."))
        self.count.setObjectName("Fission180PcbErrorCount")
        self.count.setWordWrap(True)
        over.addWidget(self.count)
        self.list = QtWidgets.QTreeWidget()
        self.list.setObjectName("Fission180PcbErrorList")
        self.list.setHeaderHidden(True)
        self.list.setRootIsDecorated(True)
        self.list.setWordWrap(True)
        self.list.setUniformRowHeights(False)
        self.list.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.currentItemChanged.connect(lambda now, _before: self._go(now))
        self.list.itemActivated.connect(lambda item, _n: self._go(item))
        over.addWidget(self.list, 1)
        self.notes = QtWidgets.QLabel("")
        self.notes.setWordWrap(True)
        self.notes.hide()
        over.addWidget(self.notes)
        self.found = None

    def show_found(self, found):
        """An ecad.drc.Found."""
        self.found = found
        self.list.blockSignals(True)
        self.list.clear()
        palette = self.editor.canvas.palette_
        errors = [one for one in found if one.severity == "error"]
        warnings = [one for one in found if one.severity != "error"]
        for text, those, role in ((tr("Errors"), errors, "error"), (tr("Warnings"), warnings, "warning"), (tr("Accepted"), found.accepted, "accepted")):
            if not those:
                continue
            head = QtWidgets.QTreeWidgetItem([tfmt("{group} ({count})", group=text, count=len(those))])
            self.list.addTopLevelItem(head)
            for one in those:
                item = QtWidgets.QTreeWidgetItem([one.text])
                item.setIcon(0, _dot(palette.colour(role)))
                item.setData(0, QtCore.Qt.UserRole, one)
                item.setToolTip(0, tfmt("{text}\n{rule}", text=one.text, rule=rule_name(one.rule)))
                head.addChild(item)
            head.setExpanded(role != "accepted")
        self.list.blockSignals(False)
        self.stale(False)
        self.notes.setText(tjoin("\n", found.notes))
        self.notes.setVisible(bool(found.notes))

    def stale(self, on):
        """The board was changed since."""
        found = self.found
        if found is None:
            return
        errors = sum(one.severity == "error" for one in found)
        warnings = len(found) - errors
        words = [trn("{n} error", "{n} errors", errors), trn("{n} warning", "{n} warnings", warnings)] if found else [tr("Nothing found: the board keeps its rules.")]
        if found.accepted:
            words.append(trn("{n} accepted", "{n} accepted", len(found.accepted), about="findings of a check"))
        self.count.setText(tjoin(" ", [tjoin(", ", words)] + ([tr("(the board was changed since: check again)")] if on else [])))

    def _go(self, item):
        one = item.data(0, QtCore.Qt.UserRole) if item is not None else None
        if one is not None:
            self.editor.go_to_finding(one)

    def entries(self, one):
        """The right-click menu of a finding."""
        if one is None:
            return []
        editor = self.editor
        accepted = self.found is not None and any(one is other for other in self.found.accepted)
        return [
            (tr("Go There"), lambda: editor.go_to_finding(one, True)),
            (tr("Not Accepted Any More"), lambda: editor.accept(one, False)) if accepted else (tr("Accept This"), lambda: editor.accept(one, True)),
            None,
            (tr("Do Not Report \"{rule}\" at All", rule=rule_name(one.rule)), lambda: editor.set_severity(one.rule, "ignore")),
            (tr("Report It as a Warning"), lambda: editor.set_severity(one.rule, "warning"), one.severity != "warning" or tr("It is reported as a warning already.")),
            (tr("Report It as an Error"), lambda: editor.set_severity(one.rule, "error"), one.severity != "error" or tr("It is reported as an error already.")),
        ]

    def _menu(self, spot):
        try:
            from .electronics_canvas import fill_menu

            item = self.list.itemAt(spot)
            entries = self.entries(item.data(0, QtCore.Qt.UserRole) if item is not None else None)
            if entries:
                menu = QtWidgets.QMenu(self)
                fill_menu(menu, entries)
                menu.exec_(self.list.viewport().mapToGlobal(spot))
                menu.deleteLater()
        except Exception as exc:
            warn("electronics, errors: %s" % exc)


def _dot(colour):
    image = QtGui.QPixmap(12, 12)
    image.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(image)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(colour)
    painter.drawEllipse(2, 2, 8, 8)
    painter.end()
    return QtGui.QIcon(image)
