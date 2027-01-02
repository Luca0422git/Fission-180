# SPDX-License-Identifier: LGPL-2.1-or-later
"""Simulating the drawn circuit (the ribbon's SIMULATE): the panel beside the schematic says what is asked, the curves show under it.

The settings are the design's (ecad/sim_setup.py: Design.simulation), so they are saved and undone with it; the solver is the program's own
(ecad/spice.py). It works in a thread; Stop ends it with what there is so far. A result belongs to the drawing it was made from: when the
schematic changes, the values on the sheet go and the panel says so.

Above the numbers stands the verdict (ecad/spice_verdict.py): each part against what it stands, and what the rule check finds about the
parts that took no part. A click on a line goes to the part or the finding."""

import os
import threading
import time

from . import electronics_ui, layout_items, theme, warn
from . import electronics_draw as draw
from .compat import QtCore, QtWidgets
from .ecad import model as m
from .ecad import netlist, sch_ops, sim_setup, spice, spice_design, spice_verdict, together
from .ecad.model import Fact
from .electronics_draw import Item
from .electronics_plot import Curve, Plot
from .electronics_sch_panels import _Wrapped
from .i18n import tfmt, tjoin, tr

KIND = "elec_schematic"
ROLE = QtCore.Qt.UserRole
TONE = ROLE + 1  # (the name of a line's colour)
_BEHIND = ("frame", "fill", "marks", "values")  # (layers a voltage may stand on)
# no-tr: begin (the parameters)
MODELS = [  # what a part can be: (words, Sim.Device, its ends, what the parameters look like)
    (tr("Resistor"), "R", ("+", "-"), "r=1k"), (tr("Capacitor"), "C", ("+", "-"), "c=100n"), (tr("Coil", about="the electronic part, an inductor"), "L", ("+", "-"), "l=10u"),
    (tr("Diode, LED"), "D", ("A", "K"), "is=1e-14 n=1.8 rs=2"), (tr("NPN transistor"), "NPN", ("C", "B", "E"), "is=1e-14 bf=200"),
    (tr("PNP transistor"), "PNP", ("C", "B", "E"), "is=1e-14 bf=200"), (tr("N-channel MOSFET"), "NMOS", ("D", "G", "S"), "vto=2 kp=0.5"),
    (tr("P-channel MOSFET"), "PMOS", ("D", "G", "S"), "vto=-2 kp=0.5"), (tr("SPICE subcircuit"), "SUBCKT", (), ""),
]
# no-tr: end


def _label(text="", quiet=False, head=False):
    made = QtWidgets.QLabel(text)
    made.setWordWrap(True)
    made.setProperty("quiet", quiet)
    made.setProperty("head", head)
    return made


def _combo(name):
    box = QtWidgets.QComboBox()
    box.setObjectName("Fission180ElecSim_" + name)
    box.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(8)
    return box


class Work:
    """The solver in a thread: `done()` is asked from the window's thread."""

    def __init__(self, ready):
        self.ready, self.result, self.error = ready, None, ""
        self.old = False  # the schematic changed while it worked
        self.began, self._stop = time.monotonic(), False
        self.thread = threading.Thread(target=self._run, name="Fission180Spice", daemon=True)
        self.thread.start()

    def _run(self):
        try:
            self.result = self.ready.work_out(lambda: self._stop)
        except spice.Problem as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("The simulation failed: {error}", error=str(exc))

    def stop(self):
        self._stop = True

    def done(self):
        return not self.thread.is_alive()


# ------------------------------------------------------------------------------------------------- the curves
class ResultPane(QtWidgets.QWidget):
    """Under the sheet: a switch for each curve, the plot, or at rest the list of values."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.setObjectName("Fission180ElecSimResults")
        over = QtWidgets.QVBoxLayout(self)
        over.setContentsMargins(6, 4, 6, 4)
        over.setSpacing(4)
        top = QtWidgets.QHBoxLayout()
        self.title = _label(head=True)
        self.title.setWordWrap(False)
        self.chips = QtWidgets.QHBoxLayout()
        self.chips.setSpacing(4)
        top.addWidget(self.title)
        layout_items.add_layout(top, self.chips)
        top.addStretch(1)
        self.buttons = {}
        for name, tip, run in (
            (tr("Fit"), tr("Show the whole axis (F6, double click)"), lambda: self.plot.show_all()), (tr("Save..."), tr("Write the values to a file"), panel.save_table),
            (tr("Close"), tr("Close the results"), self.close_),
        ):
            button = QtWidgets.QToolButton()
            button.setText(name)
            button.setToolTip(tip)
            button.setAutoRaise(True)
            button.setObjectName("Fission180ElecSim" + name.strip("."))
            button.clicked.connect(lambda _=False, run=run: run())
            top.addWidget(button)
            self.buttons[name] = button
        layout_items.add_layout(over, top)
        self.verdict = _label()
        self.verdict.hide()
        over.addWidget(self.verdict)
        self.stack = QtWidgets.QStackedWidget()
        self.plot = Plot()
        self.table = QtWidgets.QTreeWidget()
        self.table.setObjectName("Fission180ElecSimValues")
        self.table.setRootIsDecorated(False)
        self.table.setHeaderLabels([tr("Voltage or current"), tr("Value")])
        self.stack.addWidget(self.plot)
        self.stack.addWidget(self.table)
        over.addWidget(self.stack, 1)

    def close_(self):
        self.hide()
        self.panel.page.canvas.setFocus()

    def set_title(self, words):
        self.title.setText(words)

    def set_verdict(self, words):
        self.verdict.setText(words)
        self.verdict.setVisible(bool(words))

    def _no_chips(self):
        while self.chips.count():
            chip = self.chips.takeAt(0).widget()
            chip.hide()
            chip.deleteLater()

    def show_curves(self, curves, x, axis, log, keep):
        self._no_chips()
        self.plot.set_curves(x, curves, axis, log, keep)
        for one in curves:
            chip = QtWidgets.QToolButton()
            chip.setObjectName("Fission180ElecSimChip")
            chip.setText(one.name)
            chip.setCheckable(True)
            chip.setChecked(one.shown)
            chip.setToolTip(tr("Click: off and on. Right click: more"))
            chip.setStyleSheet(
                "QToolButton { border: 1px solid #5a6270; border-radius: 3px; padding: 1px 6px; color: #8a94a3; background: transparent; }"
                " QToolButton:checked { color: %s; border-color: %s; }" % (theme.TEXT or "palette(text)", self.plot.colour(one).name())
            )
            chip.toggled.connect(lambda on, one=one: self._switch(one, on))
            chip.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            chip.customContextMenuRequested.connect(lambda at, one=one, chip=chip: self._menu(one, chip.mapToGlobal(at)))
            self.chips.addWidget(chip)
        self.stack.setCurrentWidget(self.plot)
        self.buttons["Fit"].setEnabled(True)

    def _switch(self, curve, on):
        curve.shown = on
        self.plot.update()

    def _menu(self, curve, at):
        from .electronics_canvas import fill_menu

        menu = QtWidgets.QMenu(self)
        fill_menu(menu, [(tr("Remove {curve}", curve=curve.name), lambda: self.panel.probe(curve.name, on=False)), (tr("Show the Net"), lambda: self.panel.show_net(curve.name))])
        menu.popup(at)

    def show_values(self, rows):
        """[(name, words)]: the state at rest."""
        self._no_chips()
        self.table.clear()
        for name, words in rows:
            self.table.addTopLevelItem(QtWidgets.QTreeWidgetItem([name, words]))
        self.table.resizeColumnToContents(0)
        self.stack.setCurrentWidget(self.table)
        self.buttons["Fit"].setEnabled(False)


# ------------------------------------------------------------------------------------------------- the panel
class SimPanel(QtWidgets.QScrollArea):
    """What is asked: the kind of analysis with its fields, the supplies, the curves; Simulate and Stop."""

    def __init__(self, page):
        super().__init__()
        self.page, self.work, self.ready, self.result = page, None, None, None
        self.model_of = None  # the uid of the part whose model is being set
        self.setObjectName("Fission180ElecSim")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.viewport().setAutoFillBackground(False)
        body = QtWidgets.QWidget()
        over = QtWidgets.QVBoxLayout(body)
        over.setContentsMargins(8, 8, 8, 8)
        over.setSpacing(6)
        self.kind = _combo("kind")
        for key, words in sim_setup.KINDS.items():
            self.kind.addItem(words, key)
        self.kind.activated.connect(lambda n: self._set(lambda setup: setup.update(kind=self.kind.itemData(n))))
        over.addWidget(self.kind)
        self.form = QtWidgets.QFormLayout()
        self.form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        layout_items.add_layout(over, self.form)
        row = QtWidgets.QHBoxLayout()
        self.run_button, self.stop_button = QtWidgets.QPushButton(tr("Simulate")), QtWidgets.QPushButton(tr("Stop"))
        self.run_button.setObjectName("Fission180ElecSimRun")
        self.stop_button.setObjectName("Fission180ElecSimStop")
        self.stop_button.setEnabled(False)
        self.run_button.clicked.connect(lambda *_: self.run())
        self.stop_button.clicked.connect(lambda *_: self.stop())
        row.addWidget(self.run_button, 2)
        row.addWidget(self.stop_button, 1)
        layout_items.add_layout(over, row)
        self.said = _label(quiet=True)
        self.said.setObjectName("Fission180ElecSimSaid")
        self.said.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.verdict, self.at_part = None, {}
        self.verdict_head = _label(head=True)
        self.verdict_head.setObjectName("Fission180ElecSimVerdict")
        self.lines = QtWidgets.QTreeWidget()
        self.lines.setObjectName("Fission180ElecSimVerdictList")
        self.lines.setHeaderHidden(True)
        self.lines.setIndentation(12)
        self.lines.setWordWrap(True)
        self.lines.setItemDelegate(_Wrapped(self.lines))
        self.lines.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.lines.setToolTip(tr("Click a line: the part or the finding it is about shows on the sheet"))
        self.lines.itemClicked.connect(lambda item, _c: self._guard(self._line_clicked, item.data(0, ROLE)))
        for item in (self.lines.itemExpanded, self.lines.itemCollapsed):
            item.connect(lambda *_: self._fit())
        over.addWidget(self.verdict_head)
        over.addWidget(self.lines)
        self.verdict_head.hide()
        self.lines.hide()
        over.addWidget(self.said)
        self.switch_head = _label(tr("Switches"), head=True)
        self.switch_form = QtWidgets.QFormLayout()
        self.switch_form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        self.switch_rows = {}
        over.addWidget(self.switch_head)
        layout_items.add_layout(over, self.switch_form)
        over.addWidget(_label(tr("Supplies"), head=True))
        self.supplies = QtWidgets.QTreeWidget()
        self.supplies.setObjectName("Fission180ElecSimSupplies")
        self.supplies.setRootIsDecorated(False)
        self.supplies.setHeaderLabels([tr("Net"), tr("Source", about="a voltage or current source of a circuit")])
        self.supplies.setFixedHeight(110)
        self.supplies.itemClicked.connect(lambda item, _c: self.edit_supply(item.data(0, ROLE)))
        over.addWidget(self.supplies)
        self.add = _combo("add")
        self.add.activated.connect(lambda n: self._added(n))
        over.addWidget(self.add)
        self.source_form = QtWidgets.QFormLayout()
        self.source_form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        layout_items.add_layout(over, self.source_form)
        self.out_head = _label(tr("Not simulated"), head=True)
        self.out = QtWidgets.QListWidget()
        self.out.setObjectName("Fission180ElecSimLeftOut")
        self.out.setWordWrap(True)
        self.out.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.out.setResizeMode(QtWidgets.QListView.Adjust)
        self.out.setFixedHeight(96)
        self.out.setToolTip(tr("Click a part to say what it does (Add Model)"))
        self.out.itemClicked.connect(lambda item: self._out_clicked(item.data(ROLE)))
        over.addWidget(self.out_head)
        over.addWidget(self.out)
        self.model_head = _label(tr("Model"), head=True)
        self.model_form = QtWidgets.QFormLayout()
        self.model_form.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow)
        over.addWidget(self.model_head)
        layout_items.add_layout(over, self.model_form)
        over.addStretch(1)
        self.setWidget(body)
        body.setAutoFillBackground(False)
        self.net = None  # the net whose source is being edited
        self.rows, self.source_rows, self.model_rows = {}, {}, {}
        self._shown = None
        self.poll = QtCore.QTimer(self)
        self.poll.setInterval(60)
        self.poll.timeout.connect(self._look)
        self.refresh()

    # -- the settings
    def setup(self):
        return sim_setup.of(self.page.design)

    def _set(self, change):
        """change(setup) as one undo step."""

        def work(design):
            setup = sim_setup.of(design)
            change(setup)
            design.simulation = sim_setup.kept(design, setup)
            return sch_ops.Did(self.page.sheet)

        self.page.do(tr("Simulation Settings"), work)
        self.refresh()

    @staticmethod
    def _clear(form):
        while form.rowCount():
            form.removeRow(0)

    def _line(self, form, rows, name, words, text, take, hint=""):
        box = QtWidgets.QLineEdit(str(text))
        box.setObjectName("Fission180ElecSim_" + name)
        box.setPlaceholderText(hint)
        was = [str(text)]

        def done():
            if box.text() != was[0]:
                was[0] = box.text()
                QtCore.QTimer.singleShot(0, lambda text=box.text(): self._guard(take, text))

        box.editingFinished.connect(done)
        form.addRow(words, box)
        rows[name] = box
        return box

    def _guard(self, take, value):
        try:
            if self.page.alive():
                take(value)
        except Exception as exc:
            warn("simulation: %s" % exc)

    def refresh(self):
        """The fields for the settings as they are now."""
        page = self.page
        try:
            if not page.alive():
                return
            design = page.design
            setup, names = self.setup(), sorted(page.nets.nets, key=netlist.natural)
            switches = spice_design.switches(design, page.nets)
            state = (setup, names, self.net, self.model_of, repr(self._model_part()), switches)
            if state == self._shown:
                return
            self._shown = state
            if self.verdict is not None and self._asked(setup) != self._asked(self.ready.setup):
                self._no_verdict()
                self._say(tr("The settings have changed since: simulate again."))
            self._switches(switches)
            self.kind.setCurrentIndex(max(self.kind.findData(setup["kind"]), 0))
            self._fields(setup, names)
            given = sim_setup.supplies(design, setup, page.nets)
            self.supplies.clear()
            for net in sorted(given, key=netlist.natural):
                item = QtWidgets.QTreeWidgetItem([net.strip("/"), sim_setup.source_text(given[net])])
                item.setData(0, ROLE, net)
                self.supplies.addTopLevelItem(item)
                item.setSelected(net == self.net)
            self.add.clear()
            self.add.addItem(tr("Add a supply at..."), "")
            for net in sorted((one for one in names if one not in given and not one.startswith("unconnected-")), key=lambda one: (not sim_setup._plain(one), netlist.natural(one))):
                self.add.addItem(net.strip("/"), net)
            self._source(given)
            self._model()
        except Exception as exc:
            warn("simulation panel: %s" % exc)

    def _nets_box(self, name, now, take, first=""):
        box = _combo(name)
        if first:
            box.addItem(first, "")
        for net in sorted((one for one in self.page.nets.nets if not one.startswith("unconnected-")), key=lambda one: (not sim_setup._plain(one), netlist.natural(one))):
            box.addItem(net.strip("/"), net)
        box.setCurrentIndex(max(box.findData(now), 0))
        box.activated.connect(lambda n: QtCore.QTimer.singleShot(0, lambda: self._guard(take, box.itemData(n))))
        self.rows[name] = box
        return box

    def _fields(self, setup, names):
        self._clear(self.form)
        self.rows = {}
        kind = setup["kind"]

        def put(name):
            return lambda text: self._set(lambda made: made[kind].__setitem__(name, text.strip() if isinstance(text, str) else text))

        if kind == "tran":
            self._line(self.form, self.rows, "stop", tr("Length", about="how much time is simulated"), setup["tran"]["stop"], put("stop"), "5 ms")
            self._line(self.form, self.rows, "step", tr("Step", about="from one simulated point to the next"), setup["tran"]["step"], put("step"), tr("by itself"))
        elif kind == "ac":
            self.form.addRow(tr("Signal at"), self._nets_box("net", setup["ac"]["net"], put("net"), tr("the first supply")))
            self._line(self.form, self.rows, "from", tr("From", about="where a range begins"), setup["ac"]["from"], put("from"), "10 Hz")
            self._line(self.form, self.rows, "to", tr("To", about="where a range ends"), setup["ac"]["to"], put("to"), "1 MHz")
            self._line(self.form, self.rows, "points", tr("Points a decade"), setup["ac"]["points"], put("points"), "20")
        elif kind == "dc":
            self.form.addRow(tr("Supply at"), self._nets_box("net", setup["dc"]["net"], put("net"), tr("the first supply")))
            self._line(self.form, self.rows, "from", tr("From", about="where a range begins"), setup["dc"]["from"], put("from"), "0")
            self._line(self.form, self.rows, "to", tr("To", about="where a range ends"), setup["dc"]["to"], put("to"), "5")
            self._line(self.form, self.rows, "step", tr("Step", about="from one simulated point to the next"), setup["dc"]["step"], put("step"), "0.1")
        self.form.addRow(tr("0 V is"), self._nets_box("ground", setup["ground"], lambda net: self._set(lambda made: made.update(ground=net)), "GND"))  # no-tr (a net)

    # -- the switches
    def _switches(self, switches):
        """A row for each switch of the drawing: how it stands."""
        self._clear(self.switch_form)
        self.switch_rows = {}
        self.switch_head.setVisible(bool(switches))
        for reference, (now, ways) in switches.items():
            box = _combo("switch_" + reference)
            for way in ways:
                box.addItem({"open": tr("Open", about="state: not closed"), "closed": tr("Closed")}.get(way) or tr("At pin {way}", way=way), way)
            box.setCurrentIndex(box.findData(now))
            box.activated.connect(lambda n, reference=reference, box=box: QtCore.QTimer.singleShot(0, lambda: self._guard(lambda way: self.set_switch(reference, way), box.itemData(n))))
            self.switch_form.addRow(reference, box)
            self.switch_rows[reference] = box

    def set_switch(self, reference, way):
        """Puts a switch where the person wants it; what has been worked out is worked out again."""
        if spice_design.switches(self.page.design, self.page.nets).get(reference, (way,))[0] == way:
            return
        self._set(lambda setup: setup["switches"].__setitem__(reference, way))
        if self.result is not None:
            self.run()

    # -- the supplies
    def edit_supply(self, net):
        self.net = net
        self.refresh()

    def supply_at(self, net):
        """The source at a net, made when there is none, to change."""
        if net in sim_setup.supplies(self.page.design, None, self.page.nets):
            self.edit_supply(net)
        else:
            self._new_supply(net)

    def _added(self, index):
        self._new_supply(self.add.itemData(index))

    def _new_supply(self, net):
        if net:
            self.net = net
            self._set(lambda setup: setup["supplies"].__setitem__(net, dict(sim_setup.FIRST["dc"])))

    def _source(self, given):
        """The source of the chosen net, to change."""
        self._clear(self.source_form)
        self.source_rows = {}
        if self.net not in given:
            self.net = None
            return
        net, source = self.net, given[self.net]
        kind = _combo("source")
        for key, words in list(sim_setup.SOURCES.items()) + [("", tr("None", about="no supply at a net"))]:
            kind.addItem(words, key)
        kind.setCurrentIndex(max(kind.findData(source.get("kind", "dc") if source else ""), 0))
        kind.activated.connect(
            lambda n: QtCore.QTimer.singleShot(0, lambda: self._guard(lambda key: self._set(lambda setup: setup["supplies"].__setitem__(net, dict(sim_setup.FIRST[key]) if key else None)), kind.itemData(n)))
        )
        self.source_form.addRow(tr("{net} gets", about="label before a choice of supplies for a net", net=net.strip("/")), kind)
        self.source_rows["kind"] = kind
        if source is None:
            return
        for name, usual in sim_setup.FIRST[source.get("kind", "dc")].items():
            if name == "kind":
                continue
            words, unit = sim_setup.WORDS[name]

            def take(text, name=name):
                self._set(lambda setup: setup["supplies"].__setitem__(net, {**source, name: text.strip()}))

            self._line(self.source_form, self.source_rows, name, tfmt("{name} ({unit})", name=words, unit=unit) if unit else words, source.get(name, usual), take, usual)

    # -- a part's model
    def _model_part(self):
        found = sch_ops.find(self.page.design, self.model_of) if self.model_of else None
        return found[1] if found is not None and isinstance(found[1], m.SheetSymbol) else None

    def add_model(self, uid):
        self.model_of = uid
        self.refresh()
        QtCore.QTimer.singleShot(0, lambda: self.ensureWidgetVisible(self.model_head))

    def _out_clicked(self, reference):
        if reference:
            self._go_part(reference, model=True)

    def _model(self):
        self._clear(self.model_form)
        self.model_rows = {}
        one = self._model_part()
        self.model_head.setVisible(one is not None)
        if one is None:
            return
        get = lambda name: m.field_value(one, name)  # noqa: E731
        self.model_head.setText(tr("Model of {part}", part=netlist.reference_of(one, self.page.path)))
        kind = _combo("model")
        kind.addItem(tr("By itself"), "")
        for words, device, _ends, _hint in MODELS:
            kind.addItem(words, device)
        kind.addItem(tr("Leave it out"), "-")
        now = "-" if not one.in_simulation else get("Sim.Device").upper()
        kind.setCurrentIndex(max(kind.findData(now), 0))
        kind.activated.connect(lambda n: QtCore.QTimer.singleShot(0, lambda: self._guard(lambda key: self._put_model({"device": key}), kind.itemData(n))))
        self.model_form.addRow(tr("It is a"), kind)
        self.model_rows["model"] = kind
        entry = next((e for e in MODELS if e[1] == now), None)
        if entry is None:
            return
        _words, device, ends, hint = entry
        drawn = netlist.drawing(self.page.design.schematic, one)
        numbers = sorted({n for pin in drawn.pins for n in netlist.pin_numbers(pin.number)}, key=netlist.natural) if drawn else []
        named = {n: pin.name for pin in (drawn.pins if drawn else ()) for n in netlist.pin_numbers(pin.number)}
        pins = dict(pair.split("=", 1)[::-1] for pair in get("Sim.Pins").split() if "=" in pair)
        if device == "SUBCKT":
            self._line(self.model_form, self.model_rows, "name", tr("Name"), get("Sim.Name"), lambda text: self._put_model({"name": text.strip()}), tr("as in .subckt"))
            box = QtWidgets.QPlainTextEdit(get("Sim.Text"))
            box.setObjectName("Fission180ElecSim_text")
            box.setPlaceholderText(".subckt NAME 1 2 3\n...\n.ends")  # no-tr
            box.setMaximumHeight(120)
            self.model_form.addRow(box)
            self.model_rows["text"] = box
            button = QtWidgets.QPushButton(tr("Use This Text"))
            button.clicked.connect(lambda *_: self._guard(lambda _v: self._subcircuit(box.toPlainText()), None))
            self.model_form.addRow(button)
            ends = tuple(str(n) for n in range(1, len(self._ends_of(get("Sim.Text"), get("Sim.Name"))) + 1))
            shown = self._ends_of(get("Sim.Text"), get("Sim.Name"))
        else:
            shown = ends
        for end, words in zip(ends, shown):
            box = _combo("pin_" + end)
            for number in numbers:
                name = named.get(number, "")
                box.addItem("%s  %s" % (number, name) if name not in ("", "~", number) else number, number)
            box.setCurrentIndex(box.findData(pins.get(end, "")))
            box.activated.connect(lambda n, end=end, box=box: QtCore.QTimer.singleShot(0, lambda: self._guard(lambda number: self._put_model({"pin": (end, number)}), box.itemData(n))))
            self.model_form.addRow(tr("{end} is pin", about="label before a choice of pins", end=words), box)
            self.model_rows["pin_" + end] = box
        if device != "SUBCKT":
            self._line(self.model_form, self.model_rows, "params", tr("Parameters"), get("Sim.Params"), lambda text: self._put_model({"params": text.strip()}), hint)

    @staticmethod
    def _ends_of(text, name):
        """The nodes of a .subckt line."""
        for line in spice.lines_of(text) if text else ():
            words = line[1].split() if isinstance(line, tuple) else str(line).split()
            if len(words) > 2 and words[0].lower() == ".subckt" and (not name or words[1].lower() == name.lower()):
                return [word for word in words[2:] if "=" not in word and word.lower() != "params:"]
        return []

    def _subcircuit(self, text):
        found = next((line.split() for line in text.splitlines() if line.lower().startswith(".subckt")), None)
        if found is None or len(found) < 3:
            self.page.tell(tr("The text needs a line that begins with .subckt, a name and the nodes."))
            return
        self._put_model({"text": text, "name": found[1]})

    def _put_model(self, change):
        uid = self.model_of

        def work(design):
            _file, one, _many = sch_ops.find(design, uid)
            did = sch_ops.Did(self.page.sheet, changed=[one])
            drawn = netlist.drawing(design.schematic, one)
            if "device" in change:
                device = change["device"]
                one.in_simulation = device != "-"
                entry = next((e for e in MODELS if e[1] == device), None)
                if entry is None:
                    one.fields = [f for f in one.fields if f.name not in ("Sim.Device", "Sim.Pins", "Sim.Params", "Sim.Name", "Sim.Text", "Sim.Type")]
                    return did
                m.set_field(one, "Sim.Device", device)
                numbers = sorted({n for pin in drawn.pins for n in netlist.pin_numbers(pin.number)}, key=netlist.natural)
                names = {pin.name.upper(): n for pin in drawn.pins for n in netlist.pin_numbers(pin.number)}
                ends = entry[2]
                by_name = [names.get(end) for end in ends]
                chosen = by_name if all(by_name) and ends else numbers[: len(ends)]
                m.set_field(one, "Sim.Pins", " ".join("%s=%s" % (n, end) for end, n in zip(ends, chosen)))
                m.set_field(one, "Sim.Params", "")
            if "pin" in change:
                end, number = change["pin"]
                pins = dict(pair.split("=", 1)[::-1] for pair in m.field_value(one, "Sim.Pins").split() if "=" in pair)
                pins[end] = number
                m.set_field(one, "Sim.Pins", " ".join("%s=%s" % (n, e) for e, n in pins.items()))
            if "params" in change:
                m.set_field(one, "Sim.Params", change["params"])
            if "text" in change:
                m.set_field(one, "Sim.Text", change["text"])
                nodes = self._ends_of(change["text"], change["name"])
                numbers = sorted({n for pin in drawn.pins for n in netlist.pin_numbers(pin.number)}, key=netlist.natural)
                m.set_field(one, "Sim.Pins", " ".join("%s=%d" % (n, k) for k, n in enumerate(numbers[: len(nodes)], 1)))
            if "name" in change:
                m.set_field(one, "Sim.Name", change["name"])
            return did

        self.page.do(tr("Add Model"), work)
        self.refresh()

    # -- running
    def run(self):
        """Works it out; the results show when they are there."""
        if self.work is not None:
            return False
        focus = QtWidgets.QApplication.focusWidget()
        if focus is not None and self.isAncestorOf(focus):
            focus.clearFocus()  # (a field that is being typed in counts)
            QtWidgets.QApplication.sendPostedEvents(None, 0)
        try:
            self.ready = sim_setup.prepare(self.page.design, self.setup())
        except (spice.Problem, sch_ops.NotPossible) as exc:
            self._say(str(exc))
            return False
        except Exception as exc:
            warn("simulation: %s" % exc)
            self._say(tr("The simulation could not start: {error}", error=str(exc)))
            return False
        self._no_verdict()
        self._left_out(self.ready.deck.left_out)
        self.work = Work(self.ready)
        self.run_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self._say(tr("Working..."))
        self.poll.start()
        return True

    def stop(self):
        if self.work is not None:
            self.work.stop()
            self._say(tr("Stopping..."))

    def _say(self, words):
        self.said.setText(words)

    def _look(self):
        work = self.work
        if work is None:
            self.poll.stop()
            return
        if not work.done():
            seconds = time.monotonic() - work.began
            if seconds > 1 and not work._stop:
                self._say(tr("Working for {seconds} s...", seconds="%d" % seconds))
            return
        self.poll.stop()
        self.work = None
        self.run_button.setEnabled(True)
        self.stop_button.setEnabled(False)
        try:
            if work.error or work.result is None:
                self._say(work.error or tr("There is no result."))
                return
            self.result = work.result
            notes = [note for note in work.result.notes if "takes no part" not in note]
            if work.ready.lost:
                notes.append(tr("No longer in the drawing: {nets}.", nets=", ".join(work.ready.lost)))
            if work.old:
                notes = [tr("The schematic has changed since: simulate again.")]
            self._say(tjoin(" ", notes) or tr("Done."))
            self.show_result()
            if not work.old:
                self.judge()
        except Exception as exc:
            warn("simulation result: %s" % exc)

    def _left_out(self, many):
        self.out.clear()
        for reference, why in many:
            item = QtWidgets.QListWidgetItem(tfmt("{part}: {reason}", part=reference, reason=why))
            item.setToolTip(item.text())
            item.setData(ROLE, reference)
            self.out.addItem(item)
        self.out_head.setVisible(bool(many))
        self.out.setVisible(bool(many))

    # -- the verdict
    @staticmethod
    def _asked(setup):
        return {key: value for key, value in setup.items() if key != "probes"}

    def judge(self):
        """The verdict on the result that is there, of the drawing as it is now."""
        try:
            self.verdict = spice_verdict.verdict(self.page.design, self.ready.deck, self.result)
        except Exception as exc:
            warn("simulation verdict: %s" % exc)
            return
        self.at_part = {}
        self._left_out(())  # (they stand in the verdict, with their wiring)
        self.verdict_head.setText(self.verdict.head)
        self.verdict_head.show()
        self.page.results().set_verdict(self.verdict.head)
        self.lines.clear()
        for number, line in enumerate(self.verdict.lines):
            item = QtWidgets.QTreeWidgetItem([line.brief or line.text])
            item.setData(0, ROLE, ("line", number))
            item.setToolTip(0, line.text)
            item.setData(0, TONE, {"over": "error", "look": "warning"}.get(line.level))
            self.lines.addTopLevelItem(item)
            for one in line.findings:
                child = QtWidgets.QTreeWidgetItem([draw.plain(one.text)])
                child.setToolTip(0, draw.plain(one.text))
                child.setData(0, ROLE, ("finding", one.key()))
                child.setData(0, TONE, one.severity)
                item.addChild(child)
            item.setExpanded(len(line.findings) <= 4)
        self.lines.setVisible(bool(self.verdict.lines))
        self._colour()
        self._fit()

    def _colour(self):
        """The lines in the theme's red and orange."""
        palette, items = draw.Palette(), [self.lines.topLevelItem(n) for n in range(self.lines.topLevelItemCount())]
        for item in items + [one.child(n) for one in items for n in range(one.childCount())]:
            if item.data(0, TONE):
                item.setForeground(0, palette.colour(item.data(0, TONE)))

    def changeEvent(self, event):  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QtCore.QEvent.StyleChange, QtCore.QEvent.PaletteChange) and getattr(self, "verdict", None) is not None:
            QtCore.QTimer.singleShot(0, lambda: self._guard(lambda _v: (self._colour(), self._fit()), None))

    def _no_verdict(self):
        self.verdict = None
        self.lines.clear()
        self.lines.hide()
        self.verdict_head.hide()
        if self.page._results is not None:
            self.page.results().set_verdict("")

    def _fit(self):
        """The list as high as its lines (the panel round it scrolls); what stands below moves at once, not with the next event."""
        high, item = 4, self.lines.topLevelItem(0)
        while item is not None:
            high += self.lines.sizeHintForIndex(self.lines.indexFromItem(item)).height()
            item = self.lines.itemBelow(item)
        high = min(high, 440)
        if high != self.lines.height() or high != self.lines.maximumHeight():
            self.lines.setFixedHeight(high)
        self.widget().layout().invalidate()
        self.widget().layout().activate()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if self.verdict is not None:
            QtCore.QTimer.singleShot(0, lambda: self._guard(lambda _v: self._fit(), None))

    def _line_clicked(self, what):
        kind, which = what
        if kind == "finding":
            self.page.check()  # (of the drawing as it is now)
            if not self.page.errors.open(which):
                self.page.tell(Fact(tr("The check does not find that any more.")))
            return
        line = self.verdict.lines[which]
        if line.offer:  # (this run cannot show it: the one that does)
            QtCore.QTimer.singleShot(0, lambda: self._guard(self.offered, line.offer))  # (the list it stands in goes)
        elif line.references:  # (a line about several parts: each click goes to the next)
            turn = self.at_part[which] = (self.at_part.get(which, -1) + 1) % len(line.references)
            self._go_part(line.references[turn], model=line.level == "left" and not line.idle)

    def offered(self, offer):
        """The run a line of the verdict proposes: one step to undo, and it is worked out."""

        def change(setup):
            setup["kind"] = offer["kind"]
            setup[offer["kind"]].update({"stop": offer["stop"], "step": ""})

        self._set(change)
        self.run()

    def _go_part(self, reference, model=False):
        placed = sch_ops.symbol_called(self.page.design, reference)
        if placed:
            _file, path, one = placed[0]
            self.page.go_to(one.uid, path=path)
            self.page.show_panel(self)
            if model:
                self.add_model(one.uid)

    def show_result(self, keep=False):
        """The result under the sheet, and at rest at its nets."""
        result, page = self.result, self.page
        pane = page.results()
        kind = self.ready.setup["kind"]
        pane.set_title(sim_setup.KINDS[kind])
        if not result.axis:
            rows = sorted(result.values, key=lambda name: (not name.startswith("V("), netlist.natural(name)))
            pane.show_values([(self._said_name(name), sim_setup.words(result.values[name][0], "V" if name.startswith("V(") else "A")) for name in rows if not name[2:].startswith("open ")])
            page.show_net_values({name[2:-1]: sim_setup.words(values[0], "V") for name, values in result.values.items() if name.startswith("V(")})
        else:
            page.show_net_values({})
            names = sim_setup.probes(self.setup(), result, self.ready.deck)
            curves = []
            for n, name in enumerate(names):
                try:
                    unit, values = sim_setup.curve(result, name)
                except KeyError:
                    continue
                curves.append(Curve(name, unit, values, n))
            axis = {"time": (tr("Time"), "s"), "frequency": (tr("Frequency"), "Hz")}.get(result.axis, (tr("Supply"), "V"))
            pane.show_curves(curves, result.x, axis, result.axis == "frequency", keep)
        pane.show()

    def _said_name(self, name):
        """ "I(Vsupply1)" as "I(supply of +5V)"."""
        nets = list(self.ready.deck.supplies)
        for number, net in enumerate(nets, 1):
            if name == "I(Vsupply%d)" % number:
                return tr("I(supply of {net})", net=net.strip("/"))
        return name

    def stale(self):
        """The schematic changed: the values on it are of the drawing before."""
        if self.work is not None:
            self.work.old = True
        if self.result is not None and self.ready is not None:
            self._no_verdict()
            self._say(tr("The schematic has changed since: simulate again."))
            if not self.page.net_values:
                return
            self.page.show_net_values({}, draw=False)

    # -- the curves
    def probe(self, name, on=True):
        """A curve comes to the results, or goes."""
        now = self.setup()["probes"]
        if not now and self.result is not None and self.result.axis:
            now = sim_setup.probes(self.setup(), self.result, self.ready.deck)
        names = [one for one in now if one != name] + ([name] if on else [])
        self._set(lambda setup: setup.update(probes=names))
        if self.result is not None and self.result.axis:
            self.show_result(keep=True)

    def show_net(self, name):
        inner = sim_setup._inner(name)
        if inner.startswith("V("):
            net = next((one for one in self.page.nets.nets if one.strip("/") == inner[2:-1]), None)
            if net is not None:
                self.page.finder.go("net", net)
        else:
            self.page.finder.go("part", inner[inner.index("(") + 1:-1])

    def save_table(self):
        if self.result is None:
            return
        path, _kind = QtWidgets.QFileDialog.getSaveFileName(self, tr("Save the Values"), "simulation.csv", tr("Table (*.csv);;Text with tabs (*.txt)"))
        if path:
            self.write_table(path)

    def write_table(self, path):
        names = None if not self.result.axis else [one.name for one in self.page.results().plot.curves]
        text = sim_setup.table(self.result, names)
        try:
            text = text.replace("\t", ",") if path.lower().endswith(".csv") else text
            together.write({path: text.replace("\n", os.linesep).encode("utf-8")})
            self.page.tell(Fact(tr("Saved: {path}", path=path)))
        except OSError as exc:
            self.page.tell(tr("It could not be saved: {error}", error=str(exc)))

    def closing(self):
        self.poll.stop()
        if self.work is not None:
            self.work.stop()
            self.work = None


# ------------------------------------------------------------------------------------------------- on the sheet
def value_items(page, values):
    """The tags with the voltages at rest: one for each net on the sheet, beside its longest piece where nothing else stands."""
    pieces = {}
    for wire in page.sheet_things().wires:
        if wire.bus:
            continue
        name = page.net_name(wire.uid)
        if name.strip("/") not in values:
            continue
        for (x1, y1), (x2, y2) in zip(wire.points, wire.points[1:]):
            weight = (abs(x2 - x1) + abs(y2 - y1)) * (2 if y1 == y2 else 1)
            pieces.setdefault(name, []).append((-weight, x1, y1, x2, y2))
    taken = [item.box for item in page.canvas.scene.items if item.layer not in _BEHIND]
    items, size, high = [], 1_100_000, 1_700_000
    for name in sorted(pieces, key=netlist.natural):
        words = values[name.strip("/")]
        wide = int(len(words) * size * 0.86 + 700_000)
        first = None
        for _weight, x1, y1, x2, y2 in sorted(pieces[name]):
            for part in (0.5, 0.25, 0.75):
                x, y = int(x1 + (x2 - x1) * part), int(y1 + (y2 - y1) * part)
                if y1 == y2:
                    spots = ((x - wide // 2, y - high - 350_000), (x - wide // 2, y + 350_000))
                else:
                    spots = ((x + 350_000, y - high // 2), (x - wide - 350_000, y - high // 2))
                for left, top in spots:
                    box = (left, top, left + wide, top + high)
                    first = first or box
                    if not any(b[0] < box[2] and box[0] < b[2] and b[1] < box[3] and box[1] < b[3] for b in taken):
                        break
                else:
                    continue
                break
            else:
                continue
            break
        else:
            box = first
        taken.append(box)
        left, top, right, bottom = box
        ring = [(left, top), (right, top), (right, bottom), (left, bottom)]
        items.append(Item(("value", name), "values", [
            ("area", [ring], "probe"), ("text", (left + right) // 2, (top + bottom) // 2, words, size, "#1f2329", 0, "middle", "middle"),
        ], tip=tr("{net} at rest: {voltage}", net=name.strip("/"), voltage=words)))
    return items


# ------------------------------------------------------------------------------------------------- the commands
class _Command(electronics_ui.Command):
    needs = KIND

    def run(self):
        page = electronics_ui.editor(KIND)
        if page is not None:
            self.act(page)


class SimulateCommand(_Command):
    label, icon = tr("Simulate"), "elec_simulate"
    tip = tr("Work the circuit out: at rest, over time, over frequency, or while a supply is swept")

    def act(self, page):
        first = page.sim is None
        panel = page.simulation()
        page.show_panel(panel)
        if not first:
            panel.run()


class ProbeCommand(_Command):
    label, icon = tr("Voltage Probe"), "elec_probe_v"
    tip = tr("Click nets whose voltage you want to see, or parts for their current")
    phase = False

    def act(self, page):
        page.probe_tool(self.phase)


class PhaseCommand(ProbeCommand):
    label, icon = tr("Phase Probe"), "elec_probe_phase"
    tip = tr("Click nets whose phase you want to see (over frequency)")
    phase = True


class SourceCommand(_Command):
    label, icon = tr("Source Setup"), "elec_source"
    tip = tr("What supplies the circuit: steady, sine, square or your own SPICE text at a net")

    def act(self, page):
        panel = page.simulation()
        page.show_panel(panel)
        page.source_tool()


class ModelCommand(_Command):
    label, icon = tr("Add Model"), "elec_model"
    tip = tr("Say what a part does in the simulation: a kind with its parameters, or a SPICE subcircuit")

    def act(self, page):
        page.model_tool()


COMMANDS = {
    "Fission180_ElecSimulate": SimulateCommand,
    "Fission180_ElecSimVoltage": ProbeCommand,
    "Fission180_ElecSimPhase": PhaseCommand,
    "Fission180_ElecSimSource": SourceCommand,
    "Fission180_ElecSimModel": ModelCommand,
}
