# SPDX-License-Identifier: LGPL-2.1-or-later
"""The windows of the board editor: Design Rules with the net classes, Layer Stack Manager, Copper Pour, Update from
Schematic, and small forms (array, stitching vias, a drawing's numbers). Each changes the design in one undo step, through
editor.edit(); a refusal stays in the window, in words."""

import threading

from . import layout_items, warn
from .compat import QtCore, QtWidgets
from .ecad import board_ops, drc, model, tidy
from .ecad.model import Fact
from .electronics_canvas import length_text, read_length
from .electronics_pcb_draw import title
from .electronics_pcb_panels import Inspector, Row, rule_name
from .progress_window import ProgressWindow
from .i18n import pair, shown, tfmt, tjoin, tr, trn

MM = 1_000_000


class Window(QtWidgets.QDialog):
    """OK takes it, Cancel leaves everything as it was."""

    def __init__(self, editor, name, words, ok=tr("OK")):
        super().__init__(editor.window())
        self.editor = editor
        self.setObjectName(name)
        self.setWindowTitle(words)
        self.over = QtWidgets.QVBoxLayout(self)
        self.wrong = QtWidgets.QLabel("")
        self.wrong.setObjectName(name + "Wrong")
        self.wrong.setWordWrap(True)
        self.wrong.setStyleSheet("color: #ef6f6c;")
        self.wrong.hide()
        self.buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        self.buttons.button(QtWidgets.QDialogButtonBox.Ok).setText(ok)
        self.buttons.accepted.connect(self._take)
        self.buttons.rejected.connect(self.reject)

    def finish(self):
        """After the window's own rows."""
        self.over.addWidget(self.wrong)
        self.over.addWidget(self.buttons)

    def say_wrong(self, text):
        self.wrong.setText(text)
        self.wrong.setVisible(bool(text))

    def _take(self):
        self.setFocus()  # (a value being typed is taken first)
        try:
            self.take()
        except ValueError as exc:
            self.say_wrong(str(exc))
            return
        except Exception as exc:
            warn("electronics, %s: %s" % (self.windowTitle(), exc))
            self.say_wrong(tr("That did not go: {error}", error=str(exc)))
            return
        self.accept()

    def take(self):
        pass

    def leave(self):
        """The editor goes: as Cancel, at once."""
        QtWidgets.QDialog.reject(self)

    def change(self, name, change, sections=None):
        """One undo step; a refusal is a ValueError again."""
        got = self.editor.edit(name, change, sections, quiet=True)
        if got is None:
            raise ValueError(self.editor.refused)
        return got


class Form(Window):
    """Rows (electronics_pcb_panels.Row) and OK: `rows()` gives them anew after each change; `done()` does it."""

    def __init__(self, editor, name, words, rows, done, ok=tr("OK")):
        super().__init__(editor, name, words, ok)
        self.rows, self.do_it = rows, done  # (`done` is Qt's own)
        self.box = Inspector(self)
        self.box.setMinimumSize(330, 60)
        self.over.addWidget(self.box, 1)
        self.finish()
        self.options_changed()
        high = self.box.widget().sizeHint().height() if self.box.widget() else 200
        self.resize(370, min(620, high + 90))

    # (what the Inspector asks its editor for)
    @property
    def unit(self):
        return self.editor.unit

    @property
    def canvas(self):
        return self

    def say(self, text):
        self.say_wrong(text)

    def options_changed(self):
        self.box.show_rows(self.windowTitle(), [self._watched(row) for row in self.rows()])

    def _watched(self, row):
        apply = row.apply
        if apply is not None:
            def run(*value):
                apply(*value)
                self.say_wrong("")
                QtCore.QTimer.singleShot(0, self._again)

            row.apply = run
        return row

    def _again(self):
        try:
            self.options_changed()
        except RuntimeError:
            pass  # (closed)

    def take(self):
        self.do_it()


def _setter(how, name):
    return lambda value: how.__setitem__(name, value)


# ------------------------------------------------------------------------------------------------- pours
def pour_form(editor, zone=None, from_outline=False):
    """Copper Pour: net, layers and settings, then the corners are drawn (or it takes the board's outline); of a pour that is
    there: its settings."""
    board = editor.design.board
    base = zone or model.Zone()
    names = editor.net_names()
    ground = next((n for want in ("GND", "/GND", "GNDD", "GNDA") for n in names if n == want), "")
    how = {
        "net": base.net if zone else ground, "layers": list(zone.layers) if zone else [editor.look.active], "outline": from_outline,
        "rank": board_ops.rank_of(base.priority) if zone else 1, "clearance": base.clearance if zone else 0, "min_width": base.min_width,
        "connect": base.connect, "thermal_gap": base.thermal_gap, "thermal_width": base.thermal_width, "orphans": base.islands == "keep",
    }

    def layer(name):
        def put(on):
            if on and name not in how["layers"]:
                how["layers"].append(name)
            elif not on and name in how["layers"]:
                how["layers"].remove(name)
        return put

    def rows():
        out = [Row(tr("Signal"), "choice", how["net"], _setter(how, "net"), [("", tr("none: it joins nothing"))] + [(n, n) for n in names])]
        out += [Row(title(board, n), "bool", n in how["layers"], layer(n)) for n in board.copper]
        if zone is None:
            out.append(Row(tr("As large as the board"), "bool", how["outline"], _setter(how, "outline"), hint=tr("Else you draw its corners")))
        out += [
            Row(tr("Rank"), "choice", how["rank"], _setter(how, "rank"), [(n, tr("1 (the strongest)") if n == 1 else str(n)) for n in range(1, 7)],
                tr("Where pours overlap the one with the low rank has the copper")),
            Row(tr("Isolate", about="free room round a copper pour"), "length", how["clearance"], _setter(how, "clearance"), hint=tr("The least distance to other copper. 0: what the rules ask for")),
            Row(tr("Width"), "length", how["min_width"], _setter(how, "min_width"), hint=tr("Nothing thinner than this is filled")),
            Row(tr("Pads"), "choice", how["connect"], _setter(how, "connect"),
                [("thermal", tr("Thermals")), ("thru_thermal", tr("Thermals for holes, SMD solid")), ("solid", tr("Solid", about="pads joined to a pour all round")), ("none", tr("Not joined"))]),
        ]
        if how["connect"] in ("thermal", "thru_thermal"):
            out += [Row(tr("Thermal gap"), "length", how["thermal_gap"], _setter(how, "thermal_gap")),
                    Row(tr("Thermal spokes"), "length", how["thermal_width"], _setter(how, "thermal_width"))]
        out.append(Row(tr("Orphans"), "bool", how["orphans"], _setter(how, "orphans"), hint=tr("Keep pieces of copper that reach no pad")))
        return out

    def settings():
        if not how["layers"]:
            raise ValueError(tr("Choose a copper layer."))
        return dict(
            layers=[n for n in board.copper if n in how["layers"]], net=how["net"], priority=board_ops.priority_of(how["rank"]),
            clearance=how["clearance"], min_width=how["min_width"], connect=how["connect"], thermal_gap=how["thermal_gap"],
            thermal_width=how["thermal_width"], islands="keep" if how["orphans"] else "remove",
        )

    def done():
        put = settings()
        if zone is not None:
            window.change(tr("Copper Pour"), lambda design: board_ops.set_zone(design, zone.uid, **put), None)
            editor.poured()
        elif how["outline"]:
            layers, net = put.pop("layers"), put.pop("net")
            window.change(tr("Copper Pour"), lambda design: board_ops.pour_from_outline(design, layers, net, **put), None)
            editor.poured()
        else:
            window.then = lambda: editor.start_pour(put)

    window = Form(editor, "Fission180ElecPour", tr("Copper Pour"), rows, done)
    window.then = None
    return window


def keepout_form(editor):
    board = editor.design.board
    how = {"layers": list(board.copper), "no": {"tracks": True, "vias": True, "pour": True, "pads": False, "footprints": False}}

    def layer(name, on):
        how["layers"] = [n for n in board.copper if (n in how["layers"] or n == name) and (on or n != name)]

    def rows():
        out = [Row(tr("On these layers"), "head")] + [Row(title(board, n), "bool", n in how["layers"], lambda on, n=n: layer(n, on)) for n in board.copper]
        out.append(Row(tr("Not allowed there"), "head"))
        for key, words in (("tracks", tr("Traces")), ("vias", tr("Vias")), ("pour", tr("Copper pours")), ("pads", tr("Pads")), ("footprints", tr("Parts"))):
            out.append(Row(words, "bool", how["no"][key], lambda on, key=key: how["no"].__setitem__(key, on)))
        return out

    def done():
        no = tuple(key for key, on in how["no"].items() if on)
        if not how["layers"] or not no:
            raise ValueError(tr("Choose a layer and what is not allowed there."))
        window.then = lambda: editor.start_pour({"layers": how["layers"]}, no)

    window = Form(editor, "Fission180ElecKeepout", tr("Keep-out Area"), rows, done)
    window.then = None
    return window


def array_form(editor, uids):
    how = {"round": False, "columns": 2, "rows": 1, "dx": 5 * MM, "dy": 5 * MM, "count": 4, "degrees": 360.0,
           "x": 0, "y": 0}
    box = board_ops.outline_box(editor.design)
    if box:
        how["x"], how["y"] = editor.shown_place((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)

    def rows():
        out = [Row(tr("Kind"), "choice", how["round"], _setter(how, "round"), [(False, tr("Rows and columns")), (True, tr("Round", about="copies round a point"))])]
        if how["round"]:
            return out + [Row(tr("Quantity"), "number", how["count"], _setter(how, "count")), Row(tr("Total angle"), "angle", how["degrees"], _setter(how, "degrees")),
                          Row(tr("Middle X"), "length", how["x"], _setter(how, "x")), Row(tr("Middle Y"), "length", how["y"], _setter(how, "y"))]
        return out + [Row(tr("Columns"), "number", how["columns"], _setter(how, "columns")), Row(tr("Distance across"), "length", how["dx"], _setter(how, "dx")),
                      Row(tr("Rows"), "number", how["rows"], _setter(how, "rows")), Row(tr("Distance down"), "length", how["dy"], _setter(how, "dy"))]

    def whole(name):
        if how[name] != int(how[name]):
            raise ValueError(tr("Type a whole number."))
        return int(how[name])

    def done():
        if how["round"]:
            x, y = editor.real_place(how["x"], how["y"])
            count = whole("count")
            window.change(tr("Array"), lambda design: board_ops.array_round(design, uids, count, x, y, how["degrees"]))
        else:
            columns, rows_ = whole("columns"), whole("rows")
            window.change(tr("Array"), lambda design: board_ops.array(design, uids, columns, rows_, how["dx"], how["dy"]))

    window = Form(editor, "Fission180ElecArray", tr("Array"), rows, done)
    return window


def fanout_form(editor, uids=None):
    """Fanout Device (of the chosen parts) and Fanout Signal (without them: a net is asked for)."""
    design = editor.design
    nets = sorted({pad.net for _fp, pad in tidy.pads_of(design)}, key=board_ops.natural)
    if not nets:
        raise ValueError(tr("Fanout gives surface pads a via: there is none with a signal on this board."))
    chosen = [net for net in editor._nets_chosen() if net in nets]
    how = {"net": (chosen or nets)[0], "far": 2_500_000}

    def rows():
        count = len(tidy.pads_of(design, uids, None if uids else how["net"]))
        first = Row(tr("Parts"), "info", board_ops._and([board_ops.title(*board_ops.find(design, uid)) for uid in uids])) if uids else (
            Row(tr("Signal"), "choice", how["net"], _setter(how, "net"), [(n, n) for n in nets]))
        return [first, Row(tr("Surface pads"), "info", str(count)),
                Row(tr("No farther than"), "length", how["far"], _setter(how, "far"), hint=tr("From the pad's edge to the via"))]

    def done():
        if how["far"] <= 0:
            raise ValueError(tr("The distance is more than 0."))
        wait, told = ProgressWindow(tr("Placing vias..."), cancel=tr("Stop"), name="Fission180ElecFanning", after_ms=400), []

        def tell(part):
            wait.set(part)
            wait.pump()
            return wait.cancelled()

        def change(design):
            made = tidy.fanout(design, tidy.pads_of(design, uids, None if uids else how["net"]), how["far"], tell)
            told.append(made.words())
            if not made.uids:
                raise board_ops.BoardError(made.words())
            return made.uids

        try:
            window.change(tr("Fanout"), change)
        finally:
            wait.close()
        editor.say(told[-1])

    window = Form(editor, "Fission180ElecFanout", tr("Fanout"), rows, done)
    return window


def stitch_form(editor, zone=None):
    nets = sorted({one.net for one in editor.design.board.zones if one.net and not one.keepout}, key=board_ops.natural)
    if not nets:
        raise ValueError(tr("Stitching vias join the pours of a net on two layers: make the pours first."))
    how = {"net": zone.net if zone is not None and zone.net in nets else nets[0], "pitch": 2_540_000, "size": 0, "drill": 0}

    def rows():
        size, drill = editor.nets.via(how["net"])
        return [Row(tr("Signal"), "choice", how["net"], _setter(how, "net"), [(n, n) for n in nets]),
                Row(tr("Distance"), "length", how["pitch"], _setter(how, "pitch")),
                Row(tr("Diameter"), "length", how["size"] or size, _setter(how, "size")), Row(tr("Hole"), "length", how["drill"] or drill, _setter(how, "drill"))]

    def done():
        from .ecad import stitch

        got = window.change(tr("Via Stitching"), lambda design: stitch.stitch(design, how["net"], how["pitch"], how["size"], how["drill"]))
        editor.say(Fact(trn("{n} via joined the pours of {net}.", "{n} vias joined the pours of {net}.", len(got), net=how["net"])))
        editor.poured()

    window = Form(editor, "Fission180ElecStitch", tr("Via Stitching"), rows, done)
    return window


# ------------------------------------------------------------------------------------------------- rules and classes
RULES = (
    (tr("Copper"), (("clearance", tr("Least distance between nets")), ("track", tr("Least width of a trace")), ("edge_clearance", tr("Copper to the board's edge")),
                ("connection", tr("Least width where a pour narrows")))),
    (tr("Holes"), (("drill", tr("Smallest hole")), ("via", tr("Smallest via")), ("annular", tr("Least ring of copper round a hole")),
               ("hole_to_hole", tr("Hole to hole")), ("hole_clearance", tr("Copper to a hole of another net")))),
    (tr("Silkscreen"), (("silk_clearance", tr("Silkscreen to the solder mask")), ("text_height", tr("Least height of a text")),
                    ("text_thickness", tr("Least thickness of its lines")))),
)
CLASS_COLUMNS = (("name", tr("Name")), ("clearance", tr("Clearance")), ("track", tr("Trace width")), ("via", tr("Via")), ("via_drill", tr("Via hole")),
                 ("pair_width", tr("Pair width")), ("pair_gap", tr("Pair gap")))


class LengthItem(QtWidgets.QTableWidgetItem):
    pass


class RulesWindow(Window):
    """Design Rules: what the board's maker can do, the net classes, and what the check reports."""

    def __init__(self, editor, tab=0):
        super().__init__(editor, "Fission180ElecRules", tr("Design Rules"))
        rules = editor.design.rules
        self.tabs = QtWidgets.QTabWidget()
        self.over.addWidget(self.tabs, 1)
        self.values = {}
        first = QtWidgets.QWidget()
        form = QtWidgets.QFormLayout(first)
        words = QtWidgets.QLabel(tr("What the board's maker can make. A finding is an error below these."))
        words.setWordWrap(True)
        form.addRow(words)
        for head, those in RULES:
            label = QtWidgets.QLabel(head)
            label.setStyleSheet("font-weight: bold; margin-top: 6px;")
            form.addRow(label)
            for key, text in those:
                box = QtWidgets.QLineEdit(length_text(getattr(rules, key), editor.unit))
                box.setObjectName("Fission180ElecRule_" + key)
                self.values[key] = (box, box.text())
                form.addRow(text, box)
        self.tabs.addTab(first, tr("Rules"))
        self._classes(rules)
        self._reports(rules)
        self.tabs.setCurrentIndex(tab)
        self.finish()
        self.resize(720, 620)

    # -- net classes
    def _classes(self, rules):
        page = QtWidgets.QWidget()
        over = QtWidgets.QVBoxLayout(page)
        self.classes = QtWidgets.QTableWidget(0, len(CLASS_COLUMNS))
        self.classes.setObjectName("Fission180ElecClasses")
        self.classes.setHorizontalHeaderLabels([text for _k, text in CLASS_COLUMNS])
        self.classes.verticalHeader().hide()
        self.classes.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)  # (no heading is cut off)
        self.classes.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.classes.setMinimumHeight(150)
        over.addWidget(self.classes)
        line = QtWidgets.QHBoxLayout()
        plus = QtWidgets.QPushButton(tr("New Class"))
        plus.setObjectName("Fission180ElecClassNew")
        plus.clicked.connect(lambda: self.new_class())
        minus = QtWidgets.QPushButton(tr("Remove Class"))
        minus.setObjectName("Fission180ElecClassRemove")
        minus.clicked.connect(lambda: self.remove_class())
        line.addWidget(plus)
        line.addWidget(minus)
        line.addStretch(1)
        layout_items.add_layout(over, line)
        words = QtWidgets.QLabel(tr("Each net is in one class; the first one is for all the others."))
        over.addWidget(words)
        self.nets = QtWidgets.QTableWidget(0, 2)
        self.nets.setObjectName("Fission180ElecNets")
        self.nets.setHorizontalHeaderLabels([tr("Net"), tr("Class", about="net class")])
        self.nets.verticalHeader().hide()
        self.nets.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.nets.setColumnWidth(1, 170)
        over.addWidget(self.nets, 1)
        self.tabs.addTab(page, tr("Net Classes"))
        self.before = [one.name for one in rules.classes]  # row -> the name it had
        for one in rules.classes:
            self._class_row(one)
        found = self.editor.nets
        names = self.editor.net_names()
        self.nets.setRowCount(len(names))
        self.old_class = {}
        for row, net in enumerate(names):
            item = QtWidgets.QTableWidgetItem(net)
            item.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
            self.nets.setItem(row, 0, item)
            box = QtWidgets.QComboBox()
            box.addItems(self._names())
            now = (found.classes(net) or [self._names()[0]])[0]
            box.setCurrentText(now)
            self.old_class[net] = now
            self.nets.setCellWidget(row, 1, box)
        self.classes.itemChanged.connect(self._renamed)

    def _class_row(self, one):
        row = self.classes.rowCount()
        self.classes.blockSignals(True)
        self.classes.insertRow(row)
        for column, (key, _text) in enumerate(CLASS_COLUMNS):
            value = getattr(one, key)
            item = QtWidgets.QTableWidgetItem(value if key == "name" else length_text(value, self.editor.unit) if value is not None and value >= 0 else "")
            if key == "name" and row == 0:
                item.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsSelectable)
            self.classes.setItem(row, column, item)
        self.classes.blockSignals(False)

    def _names(self):
        return [self.classes.item(row, 0).text().strip() for row in range(self.classes.rowCount())]

    def _renamed(self, item):
        if item.column() == 0:
            self._boxes()

    def _boxes(self):
        """The classes were changed: the nets' boxes offer them."""
        names = self._names()
        for row in range(self.nets.rowCount()):
            box = self.nets.cellWidget(row, 1)
            at = box.currentIndex()
            now = box.currentText()
            box.clear()
            box.addItems(names)
            box.setCurrentIndex(names.index(now) if now in names else at if at < len(names) else 0)

    def new_class(self, name=None):
        names = self._names()
        name = name or next("Class %d" % n for n in range(1, 999) if "Class %d" % n not in names)  # no-tr (a name in the design)
        base = self.editor.design.rules.classes[0]
        made = base.copy()
        made.name = name
        self.before.append(None)
        self._class_row(made)
        self._boxes()
        self.classes.setCurrentCell(self.classes.rowCount() - 1, 0)

    def remove_class(self):
        row = self.classes.currentRow()
        if row <= 0:
            self.say_wrong(tr("The first class stays: nets without another one are in it.") if row == 0 else tr("Choose a class first."))
            return
        self.say_wrong("")
        gone = self._names()[row]
        self.classes.removeRow(row)
        del self.before[row]
        for at in range(self.nets.rowCount()):
            box = self.nets.cellWidget(at, 1)
            if box.currentText() == gone:
                box.setCurrentIndex(0)
        self._boxes()

    # -- what is reported
    def _reports(self, rules):
        self.levels = QtWidgets.QTableWidget(len(drc.SEVERITIES), 2)
        self.levels.setObjectName("Fission180ElecSeverities")
        self.levels.setHorizontalHeaderLabels([tr("Finding"), tr("Report it as")])
        self.levels.verticalHeader().hide()
        self.levels.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        self.levels.setColumnWidth(1, 170)
        self.level_was = {}
        for row, rule in enumerate(sorted(drc.SEVERITIES)):
            item = QtWidgets.QTableWidgetItem(rule_name(rule, heading=True))
            item.setFlags(QtCore.Qt.ItemIsEnabled)
            item.setData(QtCore.Qt.UserRole, rule)
            self.levels.setItem(row, 0, item)
            box = QtWidgets.QComboBox()
            for value, text in (("error", tr("Error")), ("warning", tr("Warning")), ("ignore", tr("Nothing", about="a finding is not reported"))):
                box.addItem(text, value)
            now = drc.severity(rules, rule)
            box.setCurrentIndex(max(0, box.findData(now)))
            self.level_was[rule] = now
            self.levels.setCellWidget(row, 1, box)
        self.tabs.addTab(self.levels, tr("Findings"))

    # -- OK
    def _read(self, text, what):
        try:
            value = read_length(text, self.editor.unit)
        except ValueError as exc:
            raise ValueError(tfmt("{what}: {error}", what=what, error=str(exc)))
        return value

    def take(self):
        rules = self.editor.design.rules
        words = {key: text for _h, those in RULES for key, text in those}
        values = {key: self._read(box.text(), words[key]) for key, (box, was) in self.values.items() if box.text() != was}
        names = self._names()
        if "" in names or len(set(names)) != len(names):
            raise ValueError(tr("Each net class needs a name of its own."))
        table = []
        shown = {one.name: one for one in rules.classes}
        for row, name in enumerate(names):
            old = shown.get(self.before[row])
            these = {}
            for column, (key, text) in enumerate(CLASS_COLUMNS[1:], 1):
                typed = self.classes.item(row, column).text().strip()
                was = length_text(getattr(old, key), self.editor.unit) if old is not None and getattr(old, key) is not None else None
                if typed and typed != was:
                    these[key] = self._read(typed, tr("{what} of {net_class}", what=text, net_class=name))
            table.append((self.before[row], name, these))
        gone = [name for name in shown if name not in [before for before, _n, _v in table]]
        nets = {self.nets.item(row, 0).text(): self.nets.cellWidget(row, 1).currentText() for row in range(self.nets.rowCount())}
        renamed = {before: name for before, name, _v in table if before}
        nets = {net: name for net, name in nets.items() if renamed.get(self.old_class[net]) != name}
        levels = {}
        for row in range(self.levels.rowCount()):
            rule, value = self.levels.item(row, 0).data(QtCore.Qt.UserRole), self.levels.cellWidget(row, 1).currentData()
            if value != self.level_was[rule]:
                levels[rule] = value

        def change(design):
            rules = design.rules
            if values:
                board_ops.set_rules(design, **values)
            for name in gone:
                board_ops.remove_class(design, name)
            for before, name, these in table:
                if before and before != name:
                    one = next(one for one in rules.classes if one.name == before)
                    one.name = name
                    rules.assignments = {net: [name if c == before else c for c in those] for net, those in rules.assignments.items()}
                    rules.patterns = [[pattern, name if c == before else c] for pattern, c in rules.patterns]
                if these or before is None:
                    board_ops.set_class(design, name, **these)
            for net, name in nets.items():
                board_ops.assign_class(design, net, name)
            rules.severities.update(levels)
            return []

        if values or gone or nets or levels or any(before != name or these for before, name, these in table):
            self.change(tr("Design Rules"), change)


# ------------------------------------------------------------------------------------------------- the layer stack
class StackWindow(Window):
    """Layer Stack Manager: how many copper layers, what lies between, how thick it all is."""

    COLUMNS = (tr("Layer"), tr("Kind"), tr("Thickness"), tr("Material"))

    def __init__(self, editor):
        super().__init__(editor, "Fission180ElecStack", tr("Layer Stack Manager"))
        board = editor.design.board
        line = QtWidgets.QHBoxLayout()
        self.count = QtWidgets.QComboBox()
        self.count.setObjectName("Fission180ElecLayerCount")
        for n in sorted({2, 4, 6, 8, len(board.copper)}):
            self.count.addItem(trn("{n} copper layer", "{n} copper layers", n), n)
        self.count.setCurrentIndex(self.count.findData(len(board.copper)))
        self.count.activated.connect(lambda _n: self._other_count())
        line.addWidget(self.count)
        line.addStretch(1)
        line.addWidget(QtWidgets.QLabel(tr("Whole thickness")))
        self.total = QtWidgets.QLineEdit()
        self.total.setObjectName("Fission180ElecThickness")
        self.total.setMaximumWidth(110)
        self.total.editingFinished.connect(self._total_typed)
        line.addWidget(self.total)
        layout_items.add_layout(self.over, line)
        self.table = QtWidgets.QTableWidget(0, len(self.COLUMNS))
        self.table.setObjectName("Fission180ElecStackTable")
        self.table.setHorizontalHeaderLabels(self.COLUMNS)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.itemChanged.connect(self._typed)
        self.over.addWidget(self.table, 1)
        self.stack = [one.copy() for one in board.stack] or model.default_stack(len(board.copper), board.thickness)
        self.was = len(board.copper)
        self.finish()
        self.resize(560, 420)
        self._show()

    def _show(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.stack))
        for row, one in enumerate(self.stack):
            kind = {"copper": tr("Copper"), "core": tr("Core", about="layer of a circuit board"), "prepreg": tr("Prepreg")}.get(one.kind, one.kind)
            kind = pair(kind, shown(tr("Solder mask"))) if kind.endswith("Solder Mask") else kind  # (KiCad's name for it)
            name = title(self.editor.design.board, one.name) if "." in one.name else one.name.capitalize()
            if name.startswith("Dielectric "):
                name = tr("Dielectric {number}", number=name.partition(" ")[2])  # stays-english
            for column, text in enumerate((name, kind, length_text(one.thickness, "mm") if one.thickness else "", one.material)):
                item = QtWidgets.QTableWidgetItem(text)
                if column < 2:
                    item.setFlags(QtCore.Qt.ItemIsEnabled)
                self.table.setItem(row, column, item)
        self.table.blockSignals(False)
        self.total.setText(length_text(sum(one.thickness for one in self.stack), "mm"))

    def _typed(self, item):
        one = self.stack[item.row()]
        if item.column() == 3:
            one.material = item.text().strip()
            return
        try:
            value = read_length(item.text(), "mm")
            if value <= 0:
                raise ValueError(tr("Every layer has a thickness of more than 0."))
            one.thickness = value
            self.say_wrong("")
        except ValueError as exc:
            self.say_wrong(str(exc))
        self._show()

    def _total_typed(self):
        try:
            total = read_length(self.total.text(), "mm")
        except ValueError as exc:
            self.say_wrong(str(exc))
            self._show()
            return
        if total == sum(one.thickness for one in self.stack):
            return
        test = model.new_design("test", self.count.currentData())
        test.board.stack = self.stack
        try:
            board_ops.set_thickness(test, total)
            self.stack = test.board.stack
            self.say_wrong("")
        except ValueError as exc:
            self.say_wrong(str(exc))
        self._show()

    def _other_count(self):
        count = self.count.currentData()
        self.stack = model.default_stack(count, sum(one.thickness for one in self.stack) or MM * 16 // 10)
        self._show()

    def take(self):
        count, stack = self.count.currentData(), self.stack

        def change(design):
            if count != len(design.board.copper):
                board_ops.set_layer_count(design, count)
            board_ops.set_stack(design, stack)
            return []

        self.change(tr("Layer Stack"), change)


# ------------------------------------------------------------------------------------------------- from the schematic
class UpdateWindow(Window):
    """What the schematic has that the board has not yet: a list to look at, then OK."""

    WORDS = {"add": tr("New parts"), "remove": tr("Parts that are gone"), "replace": tr("Another package"), "rename": tr("Names"), "value": tr("Values"),
             "fields": tr("Other texts"), "nets": tr("Nets"), "problem": tr("Cannot be done")}

    def __init__(self, editor, changes):
        super().__init__(editor, "Fission180ElecUpdate", tr("Update from Schematic"), tr("Update"))
        self.changes = changes
        words = QtWidgets.QLabel(tr("This changes on the board. What you placed and routed stays where it is."))
        words.setWordWrap(True)
        self.over.addWidget(words)
        self.list = QtWidgets.QTreeWidget()
        self.list.setObjectName("Fission180ElecUpdateList")
        self.list.setHeaderHidden(True)
        self.over.addWidget(self.list, 1)
        groups = {}
        for one in changes.changes:
            groups.setdefault(one.kind, []).append(one)
        for kind, those in groups.items():
            head = QtWidgets.QTreeWidgetItem([tfmt("{group} ({count})", group=self.WORDS.get(kind, kind), count=len(those))])
            self.list.addTopLevelItem(head)
            for one in those:
                head.addChild(QtWidgets.QTreeWidgetItem([one.text]))
            head.setExpanded(True)
        self.finish()
        self.resize(480, 420)

    def take(self):
        update(self.editor, self)


def update(editor, window=None):
    """Does it (again worked out inside the undo step: the design there is the one that is changed)."""
    from .ecad import sync

    def change(design):
        done = sync.follow(design)
        editor.updated = done
        return [getattr(one, "uid", "") for one in list(done.added) + list(done.changed) + list(done.removed)]

    got = editor.edit(tr("Update from Schematic"), change, None, quiet=window is not None)
    if got is None and window is not None:
        raise ValueError(editor.refused)
    return got


# ------------------------------------------------------------------------------------------------- the autorouter
class Work(threading.Thread):
    """autoroute.propose() beside the window: it has a copy of the design of its own, and touches nothing of Qt."""

    def __init__(self, design, **how):
        super().__init__(name="Fission180Autorouter", daemon=True)
        self.design, self.how = design, how
        self.enough = threading.Event()
        self.dropped = threading.Event()  # nothing of it is wanted any more
        self.part, self.words, self.made, self.error = 0.0, "", None, None
        self.filled = {}  # {a pour's uid: its copper round the new traces}

    def run(self):
        from .ecad import autoroute, pour

        try:
            self.made = autoroute.propose(self.design, stopped=self.enough.is_set, progress=self._tell, **self.how)
            if self.made.runs and any(zone.keepout is None for zone in self.design.board.zones):
                self._tell(1.0, tr("Filling the copper pours..."))
                self.made.apply(self.design)  # (this thread's own copy)
                if not pour.fill(self.design, cancel=self.dropped.is_set).stopped:
                    self.filled = {zone.uid: zone.filled for zone in self.design.board.zones if zone.fresh}
        except Exception as exc:  # (told by the window: nothing may leave a thread)
            self.error = exc

    def _tell(self, part, words=""):
        self.part, self.words = part, words


class AutorouterWindow(Window):
    """Which nets and layers, then how far it is. Stop keeps what is found so far, Cancel nothing. When some stay open it
    says which, and what may help; a click on one goes there."""

    def __init__(self, editor, nets=(), ends=None, at_once=False):
        super().__init__(editor, "Fission180ElecAutorouter", tr("Autorouter"), tr("Route"))
        self.ends, self.work, self.dropped = ends, None, False
        board = editor.design.board
        self.which = QtWidgets.QComboBox()
        self.which.setObjectName("Fission180ElecAutorouterNets")
        self.which.addItem(tr("Everything that is open ({count})", count=editor.open_count), None)
        if nets:
            some = ", ".join(nets[:3])
            self.which.addItem(tr("Only {nets} and {count} more", nets=some, count=len(nets) - 3) if len(nets) > 3 else tr("Only {nets}", nets=some), list(nets))
            self.which.setCurrentIndex(1)
        form = QtWidgets.QFormLayout()
        form.addRow(tr("Signals"), self.which)
        layout_items.add_layout(self.over, form)
        self.layers = {}
        for name in board.copper:
            box = QtWidgets.QCheckBox(title(board, name))
            box.setChecked(True)
            self.layers[name] = box
            form.addRow(tr("Layers") if name == board.copper[0] else "", box)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setObjectName("Fission180ElecAutorouterBar")
        self.bar.setRange(0, 1000)
        self.bar.hide()
        self.said = QtWidgets.QLabel(tr("Traces and vias that are there stay as they are."))
        self.said.setWordWrap(True)
        self.over.addWidget(self.said)
        self.over.addWidget(self.bar)
        self.rest = QtWidgets.QListWidget()
        self.rest.setObjectName("Fission180ElecAutorouterOpen")
        self.rest.setMinimumHeight(110)
        self.rest.hide()
        self.rest.itemActivated.connect(self._go)
        self.rest.itemClicked.connect(self._go)
        self.over.addWidget(self.rest, 1)
        self.tips = QtWidgets.QLabel("")
        self.tips.setObjectName("Fission180ElecAutorouterTips")
        self.tips.setWordWrap(True)
        self.tips.hide()
        self.over.addWidget(self.tips)
        self.finish()
        self.ok = self.buttons.button(QtWidgets.QDialogButtonBox.Ok)
        self.resize(400, 220)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self._look)
        if at_once:
            QtCore.QTimer.singleShot(0, self._take)

    def _take(self):
        """Route, then the same button is Stop."""
        if self.work is not None:
            self.work.enough.set()
            self.ok.setEnabled(False)
            self.said.setText(tr("Stopping..."))
            return
        layers = [name for name, box in self.layers.items() if box.isChecked()]
        if not layers:
            self.say_wrong(tr("Choose a layer."))
            return
        self.say_wrong("")
        how = {"layers": layers if len(layers) < len(self.layers) else None}
        if self.ends is not None:
            how["ends"] = self.ends
        else:
            how["nets"] = self.which.currentData()
        for one in [self.which, *self.layers.values()]:
            one.setEnabled(False)
        for one in (self.rest, self.tips):
            one.hide()
        self.ok.setText(tr("Stop"))
        self.ok.setToolTip(tr("Keep what is found so far"))
        self.bar.show()
        self.said.setText(tr("Looking for ways..."))
        self.work = Work(self.editor.design.copy(), **how)
        self.work.start()
        self.timer.start()

    def _lay(self, design):
        uids = list(self.work.made.apply(design))
        for zone in design.board.zones:
            if zone.uid in self.work.filled:
                zone.filled, zone.fresh = self.work.filled[zone.uid], True
        return uids

    def _look(self):
        """How far it is; when it is through: its traces as one undo step."""
        try:
            work = self.work
            if work.is_alive():
                self.bar.setValue(int(1000 * work.part))
                if work.words and not work.enough.is_set():
                    self.said.setText(work.words)
                return
            self.timer.stop()
            if self.dropped:
                super().reject()
                return
            if work.error is not None:
                raise work.error
            made = work.made
            if made.runs:
                self.change(tr("Autorouter"), self._lay, None)
                if not work.filled:
                    self.editor.poured()
            self.editor.say(made.words())
            if made.left:
                self._rest(made)
            else:
                self.accept()
        except Exception as exc:
            self.timer.stop()
            self._ready(tr("Route"))
            self.said.setText("")
            self.say_wrong(str(exc) if isinstance(exc, ValueError) else tr("That did not go: {error}", error=str(exc)))
            if not isinstance(exc, ValueError):
                warn("electronics, the autorouter: %s" % exc)

    def _ready(self, word):
        """It can be started (again)."""
        self.work = None
        self.ok.setText(word)
        self.ok.setToolTip("")
        self.ok.setEnabled(True)
        self.bar.hide()
        for one in [self.which, *self.layers.values()]:
            one.setEnabled(True)

    def _rest(self, made):
        """What is routed is on the board; what is not: a list, and what to try."""
        self._ready(tr("Route Again"))
        self.buttons.button(QtWidgets.QDialogButtonBox.Cancel).setText(tr("Close"))
        self.which.setItemText(0, tr("Everything that is open ({count})", count=self.editor.open_count))
        self.said.setText(tr("{joined} of {asked} connections are routed. Still open (click one to see it):", joined=made.joined, asked=made.asked))
        self.rest.clear()
        for (net, *names), spots in zip(made.left, made.spots):
            ends = [self._place(*spot) if name.startswith("copper at") else name for name, spot in zip(names, spots)]
            shut = [name for name in names if name in made.closed]
            text = tr("{net}: {start} to {end}", net=net, start=ends[0], end=ends[1])
            if shut:
                shut = tr("{first} and {second}", first=shut[0], second=shut[1]) if len(shut) > 1 else shut[0]
                text = tr("{net}: {start} to {end}   (no way out of {pads})", net=net, start=ends[0], end=ends[1], pads=shut)
            item = QtWidgets.QListWidgetItem(text)
            item.setData(QtCore.Qt.UserRole, [float(v) for spot in spots for v in spot])
            self.rest.addItem(item)
        self.tips.setText(tjoin("\n", [tr("What to try:")] + ["\u2022 " + tip for tip in made.tips]))
        for one in (self.rest, self.tips):
            one.show()
        self.resize(max(self.width(), 460), max(self.height(), 520))

    def _place(self, x, y):
        x, y = self.editor.shown_place(x, y)
        return tr("the copper at {x}, {y}", x=length_text(x, self.editor.unit, False), y=length_text(y, self.editor.unit))

    def _go(self, item):
        try:
            x1, y1, x2, y2 = item.data(QtCore.Qt.UserRole)
            self.editor.canvas.go_to((min(x1, x2) - MM, min(y1, y2) - MM, max(x1, x2) + MM, max(y1, y2) + MM))
        except Exception as exc:
            warn("electronics, the autorouter: %s" % exc)

    def leave(self):
        self.timer.stop()
        self.dropped = True
        if self.work is not None:
            self.work.dropped.set()
            self.work.enough.set()
        super().leave()

    def reject(self):
        """Cancel, Esc, the window's cross: nothing of it is kept."""
        if self.work is None or not self.timer.isActive():
            super().reject()
            return
        self.dropped = True
        self.work.dropped.set()
        self.work.enough.set()
        self.said.setText(tr("Stopping..."))
