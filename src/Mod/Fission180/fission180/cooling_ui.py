# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs and commands of an Electronics Cooling study (SETUP > COOLING): the Cooling dialog
(Heat Source, Fan, Vent, Circuit Board, Temperature Limit, Surface: simulation_panels.ItemPanel with
this study's values) and Airflow Settings (the room, which way is down, what the case stands on).

The rules are cooling_core.py's, the document side cooling.py's, the pictures cooling_view.py's.
"""

import FreeCADGui as Gui

from . import bodies, commands, cooling, log, mirror, warn
from . import cooling_core as core
from . import simulation_core, simulation_panels
from .compat import QtCore, QtGui, QtWidgets
from .simulation_panels import HINT_STYLE, _number_field, _toggle, _value
from .i18n import tjoin, tr, trn

OPEN = {"window": None}  # the Cooling Results window


def _hint(text=""):
    label = QtWidgets.QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(HINT_STYLE)
    return label


class CoolingPanel(simulation_panels.ItemPanel):
    """Cooling: what makes heat, what moves air, what must stay cool."""

    def _offer_bodies(self):
        """Fans and vents start with faces (Heat Source, which takes only bodies, left Body
        Selection on: a click on a hole then took the whole case)."""
        if self.kind != getattr(self, "_offered", None) and not self.picks:
            self.whole = False
        elif "faces" in self.info()["targets"] and getattr(self, "_offered", self.kind) not in ("fan", "vent", self.kind):
            self.whole, self.picks = False, []
        self._offered = self.kind
        super()._offer_bodies()

    def _build_options(self):
        self._clear_options()
        form, opts, kind = self.options_layout, dict(self.opts), self.kind
        # Open Area: what the drawing has (self._drawn, measured from holes or assumed) until one is typed
        self._drawn, self._measured = (core.FREE_UNDRAWN if opts.get("free", 0.0) is None else None), False
        if self._drawn is not None:
            opts["free"] = self._drawn
        if kind == "fan":
            box = QtWidgets.QComboBox()
            box.setObjectName("Fission180Sim_given")
            box.addItem(tr("Always this much air"), "flow")
            box.addItem(tr("From the data sheet"), "curve")
            box.setCurrentIndex(max(0, box.findData(opts["given"])))
            box.setToolTip(tr("A data sheet names the free airflow and the highest static pressure"))
            box.currentIndexChanged.connect(lambda _i: self._show_rows())
            form.addRow(tr("Airflow is"), box)
            self.fields["given"] = box
        for key, label, family, tip in core.VALUES[kind]:
            if key == "limit" and kind == "part_heat":
                tick = QtWidgets.QCheckBox(tr("Has a highest temperature"))
                tick.setObjectName("Fission180Sim_limited")
                tick.setChecked(bool(opts["limited"]))
                tick.setToolTip(tr("The results then say whether the part stays cool enough"))
                tick.toggled.connect(lambda _on: self._show_rows())
                form.addRow(tick)
                self.fields["limited"] = tick
            field = _number_field(key, opts[key], family, tip, self.units.get(family))
            field.editingFinished.connect(self._value_typed)
            self._row(form, key, label, field, 110)
        if kind == "fan":
            flip = _toggle("flip", tr("Flip Direction"), opts["flip"], tr("Blow the other way"))
            flip.toggled.connect(lambda _on: self.schedule())
            form.addRow(flip)
            self.fields["flip"] = flip
        self.way = _hint()
        self.way.setObjectName("Fission180SimCoolingWay")
        form.addRow(self.way)
        form.addRow(_hint(core.NOTES[kind]))
        self._drawn_holes()
        self._show_rows()
        self._update_text()

    def _show_rows(self):
        try:
            opts, _problem = self.read_options(lenient=True)
            counted = {row[0] for row in core.shown_values(self.kind, opts)}
            for key, holder in self.rows.items():
                holder.setVisible(key in counted)
            self.schedule()
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))

    def read_options(self, lenient=False):
        opts = dict(self.opts)
        for key in ("given",):
            if key in self.fields:
                opts[key] = self.fields[key].currentData()
        for key in ("limited", "flip"):
            if key in self.fields:
                opts[key] = bool(self.fields[key].isChecked())
        problem = None
        for key, _label, _family, _tip in core.shown_values(self.kind, opts):
            if key not in self.fields:
                continue
            try:
                opts[key] = _value(self.fields[key])
            except simulation_core.SimulationError as exc:
                problem = problem or str(exc)
        if self.kind == "vent" and not problem and self._measured and abs(opts["free"] - self._drawn) < 1e-6:
            opts["free"] = None  # (as drawn: it follows the drawing)
        if self.kind == "circuit_board" and not problem:
            opts["layers"] = int(round(opts["layers"]))
        return simulation_core.options(self.category, self.kind, opts), problem

    def picks_changed(self, added, dropped):
        done = super().picks_changed(added, dropped)
        self._drawn_holes()
        return done

    def _drawn_holes(self):
        """A Vent on a wall whose holes are drawn: Open Area is what is drawn, until one is typed."""
        try:
            field = self.fields.get("free")
            if self.kind != "vent" or field is None or not self.picks:
                return
            if self._drawn is None or abs(_value(field) - self._drawn) > 1e-6:
                return  # (typed)
            share = cooling.drawn_share(self.picks)
            self._measured = share is not None
            self._drawn = float("%.3g" % share) if share is not None else core.FREE_UNDRAWN
            simulation_panels._put(field, self._drawn)
        except Exception as exc:
            log("Cooling: %s" % exc)

    def _preview(self):
        count = super()._preview()
        try:
            self.way.setText(self.way_words())
        except Exception as exc:
            log("Cooling: %s" % exc)
            self.way.setText("")
        self.way.setVisible(bool(self.way.text()))
        return count

    def way_words(self):
        """What the picks make, for a person: which way a fan blows, how big a vent is, a board's
        copper as the solver takes it."""
        if not self.picks:
            return ""
        opts, problem = self.read_options(lenient=True)
        if problem:
            return ""
        if self.kind in ("fan", "vent"):
            try:
                found = cooling.openings_at(self.picks, self.info()["title"], kind=self.kind)
            except simulation_core.SimulationError as exc:
                return str(exc)
            area = core.area_words(sum(o.area for o in found), self.units)
            if len(found) > 1:
                area = trn("{n} opening, {area}", "{n} openings, {area}", len(found), area=area)
            holes = [o for o in found if getattr(o, "holes", 0.0)]
            if self.kind == "vent" and holes and opts["free"] is None:
                open_area = core.area_words(sum(o.holes for o in holes), self.units)
                if opts["hole"]:
                    return tr("{area} around the holes, {open_area} of them holes.", area=area, open_area=open_area)
                return tr("{area} around the holes, {open_area} of them holes, for the air like round holes of {width}.",
                          area=area, open_area=open_area, width=core.width_words(min(o.hole for o in holes), self.units))
            if self.kind == "vent":
                return tr("{area}, of which {share} % is open.", area=area, share=simulation_core.fmt(opts["free"], 3))
            if opts["flip"]:
                return tr("{area}. It blows outwards, as the arrow shows.", area=area)
            return tr("{area}. It blows inwards, as the arrow shows.", area=area)
        if self.kind == "circuit_board":
            shape = bodies.global_shape(self.picks[0][0], copy=False)
            thin = min(cooling.sizes_of(shape))
            along, through = core.board_conductivity(opts, thin)
            return tr("Carries {along} W/(m K) along the board, {through} through it.", 
                along=simulation_core.fmt(along, 3),
                through=simulation_core.fmt(through, 2),
            )
        return ""


def open_cooling(study, item=None, kind=None):
    """The Cooling dialog for `study` (Edit when `item` is given)."""
    from . import simulation_dialogs

    doc = study.Document
    initial = simulation_panels._initial_picks(doc) if item is None else ()
    if not commands.finish_open_dialog() or simulation_dialogs._busy(study):
        return None
    try:
        panel = CoolingPanel(doc, study, "load", item=item, kind=kind or "part_heat", initial=initial)
    except Exception as exc:
        warn("Cooling: %s" % exc)
        return None
    Gui.Control.showDialog(panel)
    return panel


# -- Airflow Settings --------------------------------------------------------------------------------
WAYS = (
    ("-Z", [0.0, 0.0, -1.0]),
    ("+Z", [0.0, 0.0, 1.0]),
    ("-Y", [0.0, -1.0, 0.0]),
    ("+Y", [0.0, 1.0, 0.0]),
    ("-X", [-1.0, 0.0, 0.0]),
    ("+X", [1.0, 0.0, 0.0]),
)
AIR_NOTE = (
    tr("The inside of the case is found from the design: no air has to be drawn. Air comes and goes through the holes, "
    "vents and fans. The room around the case is still air at the room temperature.")
)


def _dialogs():
    from . import simulation_dialogs

    return simulation_dialogs


class AirPanel(_dialogs()._SimPanel):
    """Airflow Settings: the room, natural airflow, radiation and how fine the grid is."""

    title = tr("Airflow Settings")
    icon = "sim_airflow"
    last = None

    def __init__(self, doc, study):
        super().__init__(doc, tr("Airflow Settings"))
        AirPanel.last = self
        self.study = study
        now = cooling.settings(study)
        units = cooling.units(doc)
        self.form.setObjectName("Fission180SimAirflow")
        self.fields = {}
        self._number("room", tr("Room Temperature"), now["room"], "temperature", units, tr("The air around the case"))
        self.natural = self._tick("natural", tr("Natural airflow (warm air rises)"), now["natural"],
                                  tr("Off: only fans move the air (gravity left out)"))
        self.down = QtWidgets.QComboBox()
        self.down.setObjectName("Fission180Sim_air_down")
        for name, way in WAYS:
            self.down.addItem(name, name)
        self.other = None
        found = [i for i, (_n, way) in enumerate(WAYS) if max(abs(a - b) for a, b in zip(way, now["down"])) < 1e-6]
        if found:
            self.down.setCurrentIndex(found[0])
        else:  # (a direction an AI tool or a script gave)
            self.other = list(now["down"])
            self.down.addItem("(%s)" % ", ".join("%.3g" % c for c in self.other), "other")
            self.down.setCurrentIndex(len(WAYS))
        self.down.setToolTip(tr("How the case really stands: warm air rises the other way"))
        self.layout.addRow(tr("Down is"), self.down)
        self.stands = self._choice("stands", tr("The Case Stands"), core.STANDS, now["stands"],
                                   tr("On a table no air reaches its underside"))
        self.radiation = self._tick("radiation", tr("Heat radiation"), now["radiation"],
                                    tr("Surfaces glow heat away too: without a fan often half of it"))
        self._number("altitude", tr("Above the Sea"), now["altitude"], "altitude", units, tr("Thin mountain air cools less"))
        self.grid = self._choice("grid", tr("Grid", about="the cells a calculation works with"), [(k, w) for k, w, _n in core.GRIDS], now["grid"],
                                 tr("Finer: narrow gaps are seen better, and the solve takes longer"))
        self.cells = _hint()
        self.layout.addRow(self.cells)
        self.layout.addRow(_hint(AIR_NOTE))
        self.finish_layout()
        for signal in (self.down.currentIndexChanged, self.natural.toggled, self.grid.currentIndexChanged,
                       self.stands.currentIndexChanged):
            signal.connect(lambda *_a: self._changed())
        self._changed()

    def _number(self, key, label, value, family, units, tip):
        field = _number_field("air_" + key, value, family, tip, units.get(family))
        self.layout.addRow(label, field)
        self.fields[key] = field

    def _tick(self, key, label, on, tip):
        box = QtWidgets.QCheckBox(label)
        box.setObjectName("Fission180Sim_air_" + key)
        box.setChecked(bool(on))
        box.setToolTip(tip)
        self.layout.addRow(box)
        return box

    def _choice(self, key, label, rows, now, tip):
        box = QtWidgets.QComboBox()
        box.setObjectName("Fission180Sim_air_" + key)
        for name, words in rows:
            box.addItem(words, name)
        box.setCurrentIndex(max(0, box.findData(now)))
        box.setToolTip(tip)
        self.layout.addRow(label, box)
        return box

    def way(self):
        key = self.down.currentData()
        return list(self.other) if key == "other" else list(dict(WAYS)[key])

    def _changed(self):
        try:
            self.cells.setText(trn(
                "About {n} cell.",
                "About {n} cells.",
                core.cells_of(self.grid.currentData()), n="{:,}".format(core.cells_of(self.grid.currentData())).replace(",", " "),
            ))
            from . import cooling_view

            natural = self.natural.isChecked()
            cooling_view.preview_down(self.doc, self.way() if natural or self.stands.currentData() == "table" else None)
        except Exception as exc:
            warn("Airflow Settings: %s" % exc)

    def values(self):
        """What the dialog says (SimulationError with a sentence when a number is none)."""
        out = {key: _value(field) for key, field in self.fields.items()}
        out.update(
            natural=bool(self.natural.isChecked()),
            radiation=bool(self.radiation.isChecked()),
            down=self.way(),
            stands=self.stands.currentData(),
            grid=self.grid.currentData(),
        )
        return out

    def apply(self):
        if not bodies.alive(self.study):
            return tr("The study is gone (undone or deleted).")
        cooling.set_settings(self.study, self.values())
        log("airflow settings of %s changed" % self.study.Label)
        return None

    def cleanup(self):
        try:
            from . import simulation_glyphs

            simulation_glyphs.clear_preview()
        except Exception:
            pass
        super().cleanup()


def open_airflow(study):
    if not commands.finish_open_dialog() or _dialogs()._busy(study):
        return None
    panel = AirPanel(study.Document, study)
    Gui.Control.showDialog(panel)
    return panel


# -- the results' window -------------------------------------------------------------------------------
# (the same words beside every colour: nothing is told by colour alone)
LOOK = {
    "over": "#e5534b",
    "close": "#f39b2f",
    "ok": "#3cc46a",
    "none": "#8a929d",
    "unknown": "#8a929d",
    "rough": "#f39b2f",
    "stale": "#8a929d",
    "below": "#e5534b",
    "meets": "#f39b2f",
    "above": "#3cc46a",
}
STEPS = 200


class AirBar(QtWidgets.QWidget):
    """What the colours of the air mean: the scale, low left, high right."""

    def __init__(self):
        super().__init__()
        mirror.keep(self)  # (numbers run from left to right in every language)
        self.setObjectName("Fission180SimAirBar")
        self.setFixedHeight(34)
        self.ends = ("", "")

    def show_ends(self, low, high):
        self.ends = (low, high)
        self.update()

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        try:
            from . import simulation_results_core as rcore

            wide = max(1, self.width() - 2)
            for x in range(wide):
                painter.fillRect(1 + x, 2, 1, 12, QtGui.QColor.fromRgbF(*rcore.map_colour(x / float(wide))[:3]))
            painter.setPen(self.palette().color(QtGui.QPalette.WindowText))
            low, high = self.ends
            painter.drawText(QtCore.QRect(0, 16, wide, 18), QtCore.Qt.AlignLeft, low)
            painter.drawText(QtCore.QRect(0, 16, wide, 18), QtCore.Qt.AlignRight, high)
        except Exception as exc:
            log("cooling: %s" % exc)
        finally:
            painter.end()


def _dot(colour):
    picture = QtGui.QPixmap(14, 14)
    picture.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(picture)
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.setBrush(QtGui.QColor(colour))
    painter.setPen(QtCore.Qt.NoPen)
    painter.drawEllipse(2, 2, 10, 10)
    painter.end()
    return QtGui.QIcon(picture)


class CoolingWindow(QtWidgets.QDialog):
    """Cooling Results: is every part cool enough, what the fans and vents move, where the heat goes,
    how sure this is; and the air: a cut through it, arrows, and the way it takes."""

    def __init__(self, session):
        from .simulation_results_panels import PANEL_STYLE, _main

        super().__init__(_main())
        self.session = session
        self.setObjectName("Fission180SimCoolingResults")
        self.setWindowTitle(tr("Cooling Results"))
        self.setModal(False)
        self.setStyleSheet(PANEL_STYLE)
        self.setMinimumWidth(470)
        box = QtWidgets.QVBoxLayout(self)
        self.headline = QtWidgets.QLabel("")
        self.headline.setObjectName("Fission180SimCoolingVerdict")
        self.headline.setWordWrap(True)
        box.addWidget(self.headline)
        self.words = QtWidgets.QLabel("")
        self.words.setObjectName("Fission180SimCoolingWords")
        self.words.setWordWrap(True)
        box.addWidget(self.words)
        self.parts = self._table("Fission180SimCoolingParts")
        box.addWidget(self.parts, 1)
        self.moving = self._table("Fission180SimCoolingOpenings")
        box.addWidget(self.moving)
        self.air_box = QtWidgets.QGroupBox(tr("The air"))
        box.addWidget(self.air_box)
        air = QtWidgets.QFormLayout(self.air_box)
        self.what = QtWidgets.QComboBox()
        self.what.setObjectName("Fission180SimAirWhat")
        for key, name in (("nothing", tr("Not shown")), ("speed", tr("Air Speed")), ("temperature", tr("Air Temperature"))):
            self.what.addItem(name, key)
        air.addRow(tr("On a Cut"), self.what)
        self.axis = QtWidgets.QComboBox()
        self.axis.setObjectName("Fission180SimAirAxis")
        self.at = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.at.setObjectName("Fission180SimAirAt")
        self.at.setRange(0, STEPS)
        self.where = QtWidgets.QLabel("")
        self.where.setMinimumWidth(70)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.axis)
        row.addWidget(self.at, 1)
        row.addWidget(self.where)
        holder = QtWidgets.QWidget()
        holder.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        air.addRow(tr("Cut Across"), holder)
        self.arrows = QtWidgets.QCheckBox(tr("Arrows on the cut"))
        self.arrows.setObjectName("Fission180SimAirArrows")
        self.lines = QtWidgets.QCheckBox(tr("Airflow lines"))
        self.lines.setObjectName("Fission180SimAirLines")
        ticks = QtWidgets.QHBoxLayout()
        ticks.addWidget(self.arrows)
        ticks.addWidget(self.lines)
        ticks.addStretch(1)
        second = QtWidgets.QWidget()
        second.setLayout(ticks)
        ticks.setContentsMargins(0, 0, 0, 0)
        air.addRow(second)
        self.bar = AirBar()
        air.addRow(self.bar)
        self.sure = QtWidgets.QLabel("")
        self.sure.setObjectName("Fission180SimCoolingSure")
        self.sure.setWordWrap(True)
        self.sure.setProperty("role", "dim")
        box.addWidget(self.sure)
        self._filling = False
        self.fill()
        self.what.currentIndexChanged.connect(lambda _i: self._chosen())
        self.axis.currentIndexChanged.connect(lambda _i: self._chosen())
        self.at.valueChanged.connect(lambda _v: self._moved())
        self.arrows.toggled.connect(lambda _on: self._chosen())
        self.lines.toggled.connect(lambda _on: self._chosen())

    @staticmethod
    def _table(name):
        table = QtWidgets.QTableWidget()
        table.setObjectName(name)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        table.verticalHeader().hide()
        table.setWordWrap(False)
        return table

    @staticmethod
    def _fill(table, headers, rows, most=8):
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setRowCount(len(rows))
        for r, (colour, cells) in enumerate(rows):
            for c, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                item.setToolTip(text)
                if c == 0 and colour:
                    item.setIcon(_dot(colour))
                table.setItem(r, c, item)
        head = table.horizontalHeader()
        head.setStretchLastSection(False)
        table.resizeColumnsToContents()
        table.resizeRowsToContents()
        # (the window grows with the longest answer: a scroll bar would lie over the last row)
        table.setMinimumWidth(min(sum(table.columnWidth(c) for c in range(len(headers))) + 4, 680))
        head.setStretchLastSection(True)
        high = head.height() + sum(table.rowHeight(r) for r in range(min(len(rows), most))) + 6
        table.setMinimumHeight(high)
        table.setMaximumHeight(high if len(rows) <= most else 16777215)
        table.setVisible(bool(rows))

    def fill(self):
        """Everything from the study's results as they are now."""
        study = self.session.study
        if study is None:
            return
        self._filling = True
        try:
            done, units = cooling.shown_of(study), cooling.units(study.Document)
            rows = core.table_rows(done, units)
            sentences = core.sentences(done, units)
            self.headline.setText(sentences[0] if sentences else "")
            self.headline.setStyleSheet(
                "font-size: 14px; font-weight: bold; color: %s;" % LOOK.get(core.state_of(done), LOOK["none"])
            )
            self.words.setText(tjoin(" ", core.middle_words(done, units)))
            self._fill(self.parts, core.PART_HEADERS, [(LOOK[state], cells) for state, cells in rows["parts"]])
            self._fill(self.moving, core.OPENING_HEADERS, [(None, cells) for cells in rows["openings"]], 5)
            self.sure.setText(tjoin(" ", core.sure_words(done, units)))
            self._fill_air(units)
        finally:
            self._filling = False
        self.adjustSize()

    def _fill_air(self, units):
        from . import cooling_view

        self.layer = cooling_view.layer(self.session)
        self.air_box.setEnabled(self.layer is not None)
        if self.layer is None:
            self.air_box.setTitle(tr("The air: solve again to see it (it was not kept in the design file)"))
            return
        names = "XYZ" if [list(r) for r in self.layer.air.turn] == [list(r) for r in cooling.IDENTITY] else (
            tr("its X side"), tr("its Y side"), tr("its Z side"))
        self.axis.clear()
        for n, name in enumerate(names):
            self.axis.addItem(str(name), n)
        self.axis.setCurrentIndex(self.layer.axis)
        self.what.setCurrentIndex(max(0, self.what.findData(self.layer.what)))
        self.arrows.setChecked(self.layer.arrows)
        self.lines.setChecked(self.layer.lines)
        self._follow(units)

    def _follow(self, units=None):
        """The slider, its number and the colours' scale as the layer has them."""
        from . import simulation_setup_core as score

        layer = self.layer
        units = units or cooling.units(self.session.study.Document)
        lo, hi = layer.air.span(layer.axis)
        at = layer.at[layer.axis]
        self.at.blockSignals(True)
        self.at.setValue(int(round(STEPS * (at - lo) / max(hi - lo, 1e-9))))
        self.at.blockSignals(False)
        self.where.setText(score.format_quantity(at, "length", 3, units.get("length")))
        what = layer.what if layer.what != "nothing" else "speed"
        family = "temperature" if what == "temperature" else "air speed"  # no-tr
        self.bar.show_ends(*[score.format_quantity(v, family, 3, units.get(family)) for v in layer.scale(what)])
        if self.bar.isHidden() == layer.shows():  # (its line needs room: the window grows by it)
            self.bar.setVisible(layer.shows())
            self.layout().activate()
            self.resize(self.width(), max(self.height(), self.layout().totalHeightForWidth(self.width())))
        cut = layer.what != "nothing"
        for widget in (self.axis, self.at, self.arrows):
            widget.setEnabled(cut)

    def _chosen(self):
        if self._filling or self.layer is None:
            return
        try:
            self.layer.set(
                what=self.what.currentData(),
                axis=int(self.axis.currentData() or 0),
                arrows=self.arrows.isChecked(),
                lines=self.lines.isChecked(),
            )
            self._follow()
        except Exception as exc:
            warn("Cooling Results: %s" % exc)

    def _moved(self):
        if self._filling or self.layer is None:
            return
        try:
            lo, hi = self.layer.air.span(self.layer.axis)
            self.layer.move(lo + (hi - lo) * self.at.value() / float(STEPS))
            self._follow()
        except Exception as exc:
            warn("Cooling Results: %s" % exc)

    def closeEvent(self, event):
        OPEN["window"] = None
        super().closeEvent(event)


def open_results(session):
    """The Cooling Results window for the results shown."""
    window = OPEN["window"]
    try:
        if window is not None and window.isVisible() and window.session is session:
            window.fill()
            window.raise_()
            return window
        if window is not None:
            window.close()
    except RuntimeError:
        pass
    window = CoolingWindow(session)
    OPEN["window"] = window
    window.show()
    _beside(window, session)
    return window


def follow(session):
    """The air drawn was changed from elsewhere (an AI tool): the open window shows the same."""
    window = OPEN["window"]
    try:
        if window is not None and window.isVisible() and window.session is session:
            window.fill()
    except RuntimeError:
        pass


def _beside(window, session):
    """At the right edge of the 3D view: the model and the legend stay in sight."""
    try:
        gl = session.gl
        x = mirror.across(gl.width(), gl.width() - window.width() - 16, window.width())
        corner = gl.mapToGlobal(QtCore.QPoint(x, 16))
        window.move(corner)
    except Exception as exc:
        log("Cooling Results: %s" % exc)


def results_shown(session):
    """The results came on the screen (cooling_view.shown): the window opens with them."""

    def run():
        try:
            if session.active and session.study is not None:
                open_results(session)
        except Exception as exc:
            warn("Cooling Results: %s" % exc)

    QtCore.QTimer.singleShot(0, run)  # (once the results are drawn)


def results_hidden(session):
    window = OPEN["window"]
    try:
        if window is not None and window.session is session:
            window.close()
    except RuntimeError:
        pass
    OPEN["window"] = None
