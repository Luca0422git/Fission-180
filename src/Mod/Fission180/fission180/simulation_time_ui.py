# SPDX-License-Identifier: LGPL-2.1-or-later
"""Results at several moments in the RESULTS tab: the time slider at the bottom of the view (heat over
time, and the studies solved step by step: simulation_steps_ui.py has their curve), and Heat Curve, the
temperatures of picked points drawn over the time with when they reach a temperature. The rules
are simulation_time_core.py; the numbers simulation_results.history(). Nothing here changes the
document but which moment is shown."""

import math

from PySide import QtCore, QtGui, QtWidgets

from . import layout_items, log, mirror, simulation, warn
from . import simulation_core as sim
from . import simulation_nonlinear_core as nl
from . import simulation_results as results_data
from . import simulation_results_core as core
from . import simulation_results_panels as panels
from . import simulation_results_view as view_mod
from . import simulation_studies_core as rules
from . import simulation_time_core as time_core
from .number_box import NumberBox
from .i18n import tfmt, tjoin, tr

PLAY_MS = 220  # one moment of the time to the next while it plays


def rows_of(session):
    """The moments of the results a session shows ([]: they are not over time)."""
    try:
        study = session.study
        case = session.data.case if session.data is not None else None
        return simulation.summary(study, case).get("moments") or [] if study is not None else []
    except Exception:
        return []


def label_of(kind, row):
    """The name of a moment of a study of this type."""
    return nl.moment_label(kind, row) if nl.stepped(kind) else time_core.moment_label(row)


def shown_number(session):
    """The number of the moment drawn."""
    case = session.data.case or simulation.shown_case(session.study)
    return rules.set_parts(case)[2]


# -- the time slider -------------------------------------------------------------------------------
class TimeBar(QtWidgets.QFrame):
    """Play / Stop, the slider over the moments and the time drawn, where the animation bar of the
    other study types is."""

    def __init__(self, session):
        super().__init__(view_mod.overlay_parent(session.gl))
        self.setObjectName("Fission180SimTime")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        self.setStyleSheet(view_mod.BAR_STYLE.replace("Fission180SimAnimation", self.objectName()))
        self.session, self.gl = session, session.gl
        self._filling = False
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(8, 4, 8, 4)
        row.setSpacing(6)
        stepped = nl.stepped(session.kind)
        load = session.kind == nl.NONLINEAR
        quasi = session.kind == nl.QUASI
        row.addWidget(QtWidgets.QLabel(tr("Load", about="noun: a force on the part") if load else tr("Step", about="one step of a solution, in which the load changes") if quasi else tr("Time")))
        self.play_button = QtWidgets.QToolButton()
        self.play_button.setObjectName("Fission180SimTimePlay")
        self.play_button.clicked.connect(self.toggle)
        row.addWidget(self.play_button)
        self.slider = mirror.keep(QtWidgets.QSlider(QtCore.Qt.Horizontal))
        self.slider.setObjectName("Fission180SimTimeSlider")
        self.slider.setMinimumWidth(220)
        self.slider.setPageStep(1)
        self.slider.setToolTip(
            tr("Drag to see the parts at another step of the load")
            if load
            else tr("Drag to see the parts at another step")
            if quasi
            else tr("Drag to see the parts at another time")
            if stepped
            else tr("Drag to see the temperatures at another time")
        )
        self.slider.valueChanged.connect(self._moved)
        self.slider.sliderReleased.connect(self.keep)
        row.addWidget(self.slider)
        self.said = QtWidgets.QLabel("")
        self.said.setObjectName("Fission180SimTimeShown")
        row.addWidget(self.said)
        self.curve_button = QtWidgets.QToolButton()
        self.curve_button.setObjectName("Fission180SimTimeCurve")
        self.curve_button.setText(tr("Step Curve...") if stepped else tr("Heat Curve..."))
        self.curve_button.setToolTip(
            tr("The result shown at points you click, or what holds a constraint, drawn over the time")
            if session.kind == nl.EVENT
            else tr("The result shown at points you click, or what holds a constraint, drawn over the steps")
            if stepped
            else tr("The temperature of points you click, drawn over the time")
        )
        self.curve_button.clicked.connect(lambda: open_curve(self.session))
        if session.kind == rules.MOLDING:
            self.slider.setToolTip(tr("Drag to see how far the plastic has got"))
            self.curve_button.hide()
        row.addWidget(self.curve_button)
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(PLAY_MS)
        self.timer.timeout.connect(self.step)
        self.gl.installEventFilter(self)
        self.fill()
        self.show()
        self.place()

    def fill(self):
        """The slider and the time as the session shows them."""
        rows = rows_of(self.session)
        self._filling = True
        try:
            number = shown_number(self.session)
            self.slider.setRange(0, max(len(rows) - 1, 0))
            if self.slider.value() != number:
                self.slider.setValue(number)
            # (as wide as the longest time, so that the bar does not jump about)
            metrics = self.said.fontMetrics()
            texts = [label_of(self.session.kind, r) for r in rows] or [""]
            self.said.setMinimumWidth(max(metrics.horizontalAdvance(t) for t in texts) + 8)
            self.said.setText(texts[min(number, len(texts) - 1)])
            self.play_button.setText(tr("Stop") if self.playing() else tr("Play"))
        finally:
            self._filling = False

    def playing(self):
        return self.timer.isActive()

    def _moved(self, number):
        """The slider was moved (by the mouse, the wheel or an arrow key)."""
        if self._filling:
            return
        try:
            show_moment(self.session, number)
            if not self.slider.isSliderDown():
                self.keep()
        except Exception as exc:
            warn("results over time: %s" % exc)

    def keep(self):
        """The moment drawn is the study's shown one from now on (the report, the AI's answers)."""
        try:
            keep_moment(self.session)
        except Exception as exc:
            warn("results over time: %s" % exc)

    def toggle(self):
        if self.playing():
            self.stop()
            return
        if self.slider.value() >= self.slider.maximum():
            show_moment(self.session, 0)  # (from the start again)
        self.timer.start()
        self.fill()
        log("results: the moments playing")

    def stop(self):
        if self.playing():
            self.timer.stop()
            self.keep()
        self.fill()

    def step(self):
        """The next moment while it plays; it stops at the end."""
        try:
            number = shown_number(self.session) + 1
            if number <= self.slider.maximum():
                show_moment(self.session, number)
            if number >= self.slider.maximum():
                self.stop()
        except Exception as exc:
            self.timer.stop()
            warn("results over time: %s" % exc)

    def eventFilter(self, obj, event):
        try:
            if obj is self.gl and event.type() in (QtCore.QEvent.Resize, QtCore.QEvent.Show):
                QtCore.QTimer.singleShot(0, self.place)
        except Exception:
            pass
        return False

    def place(self):
        try:
            if not view_mod._alive(self) or not view_mod._alive(self.gl):
                return
            self.adjustSize()
            top = max(0, self.gl.height() - self.height() - 64)
            self.move(view_mod.in_parent(self.gl, mirror.across(self.gl.width(), 12, self.width()), top))
            self.raise_()
        except Exception as exc:
            warn("results over time: %s" % exc)

    def remove(self):
        try:
            self.timer.stop()
            if view_mod._alive(self.gl):
                self.gl.removeEventFilter(self)
            self.hide()
            self.setParent(None)
            self.deleteLater()
        except RuntimeError:
            pass


def show_moment(session, number):
    """Draw a moment (the study remembers it with keep_moment)."""
    case = session.data.case or simulation.shown_case(session.study)
    session.show_set(rules.moment_id(number, rules.load_case_of(case)))


def keep_moment(session):
    case = session.data.case
    if case and case != simulation.shown_case(session.study):
        simulation.set_active_case(session.study, case)
        session.refresh_details()


def time_bar(session):
    """The bar for a session just put on the screen, None when its results are not over time."""
    return TimeBar(session) if rows_of(session) and session.gl is not None else None


# -- the chart -------------------------------------------------------------------------------------
# one colour per point in this order, on a light and a dark surface (checked for colour blindness)
LIGHT = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
DARK = ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263")
MOST_CURVES = len(LIGHT)
MOST_DECADES = 6  # of an upright axis in powers of ten


def colours(paper=False):
    from . import theme

    try:
        light = paper or theme.is_light()
    except Exception:
        light = paper
    return LIGHT if light else DARK


class CurveChart(QtWidgets.QWidget):
    """Lines over a shared bottom axis, read with the mouse: a hairline finds the nearest place on
    the axis and lists every line's value there.

    data: {"x": [...], "x_text": function (a value in words), "x_unit": (name, size), "unit",
    "log": True for an upright axis in powers of ten, "band": (lows, highs, name) or None, "series": [{"name", "colour", "values"}], "line": (value,
    text) or None, "marks": [(x, y)], "now": x or None}, y values in `unit`."""

    MARGINS = (58, 16, 40, 40)  # left, top, right, bottom (px)

    def __init__(self, data, parent=None, paper=False):
        super().__init__(parent)
        mirror.keep(self)  # (numbers run from left to right in every language)
        self.setObjectName("Fission180SimCurveChart")
        self.data, self.paper, self.hover = data, paper, None
        self.setMinimumSize(260, 230)
        self.setMouseTracking(True)

    def set_data(self, data):
        self.data = data
        self.update()

    def _range(self):
        values = [v for s in self.data["series"] for v in s["values"]]
        if self.data.get("band"):
            values += list(self.data["band"][0]) + list(self.data["band"][1])
        if self.data.get("line"):
            values.append(self.data["line"][0])
        if self.data.get("log"):
            values = [v for v in values if v > 0]
            if not values:
                return []
            high = math.ceil(math.log10(max(values)) - 1e-9)
            low = max(math.floor(math.log10(min(values)) + 1e-9), high - MOST_DECADES)
            return [10.0**k for k in range(int(low), int(max(high, low + 1)) + 1)]
        return core.nice_ticks(min(values), max(values), 5) if values else []

    def area(self):
        left, top, right, bottom = self.MARGINS
        return QtCore.QRectF(
            left, top, max(self.width() - left - right, 1), max(self.height() - top - bottom, 1)
        )

    def place(self, x, y, ticks=None):
        """Where a point of the chart is in the widget."""
        ticks = ticks or self._range()
        area, xs = self.area(), self.data["x"]
        across = (x - xs[0]) / ((xs[-1] - xs[0]) or 1.0)
        if self.data.get("log"):
            y, low, high = (math.log10(max(v, ticks[0])) for v in (y, ticks[0], ticks[-1]))
        else:
            low, high = ticks[0], ticks[-1]
        up = (y - low) / ((high - low) or 1.0)
        return QtCore.QPointF(area.left() + across * area.width(), area.bottom() - up * area.height())

    def mouseMoveEvent(self, event):
        try:
            area, xs = self.area(), self.data["x"]
            at = event.pos().x()
            inside = area.left() - 6 <= at <= area.right() + 6 and len(xs) > 1
            x = xs[0] + (at - area.left()) / area.width() * (xs[-1] - xs[0])
            self.hover = min(range(len(xs)), key=lambda k: abs(xs[k] - x)) if inside else None
            self.update()
        except Exception as exc:
            warn("curve: %s" % exc)

    def leaveEvent(self, _event):
        self.hover = None
        self.update()

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        try:
            self._paint(painter)
        except Exception as exc:
            warn("curve: %s" % exc)
        finally:
            painter.end()

    def _paint(self, painter):
        from . import theme

        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        text = QtGui.QColor("#1f2329" if self.paper else (theme.TEXT or "#f5f5f5"))
        base = QtGui.QColor("#ffffff" if self.paper else (theme.FIELD or "#2f3540"))
        faint = QtGui.QColor(text)
        faint.setAlpha(38)
        soft = QtGui.QColor(text)
        soft.setAlpha(150)
        area, data, ticks = self.area(), self.data, self._range()
        painter.fillRect(self.rect(), base)
        if not ticks or len(data["x"]) < 2:
            painter.setPen(text)
            painter.drawText(self.rect(), QtCore.Qt.AlignCenter, tr("Nothing to draw."))
            return
        high = painter.fontMetrics().height()
        put = lambda x, y: self.place(x, y, ticks)  # noqa: E731
        for value in ticks:
            y = put(data["x"][0], value).y()
            painter.setPen(QtGui.QPen(faint, 1))
            painter.drawLine(QtCore.QPointF(area.left(), y), QtCore.QPointF(area.right(), y))
            painter.setPen(soft)
            painter.drawText(
                QtCore.QRectF(0, y - high / 2, area.left() - 6, high),
                QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter,
                core.fmt(value),
            )
        painter.drawText(QtCore.QRectF(4, 0, 120, high), QtCore.Qt.AlignLeft, data["unit"])
        name, size = data["x_unit"]
        shown = [t for t in core.nice_ticks(data["x"][0] / size, data["x"][-1] / size, 4)]
        for value in shown:
            if not data["x"][0] - 1e-9 <= value * size <= data["x"][-1] * (1 + 1e-9):
                continue
            x = put(value * size, ticks[0]).x()
            painter.drawText(
                QtCore.QRectF(x - 40, area.bottom() + 4, 80, high),
                QtCore.Qt.AlignHCenter,
                core.fmt(value),
            )
        painter.drawText(
            QtCore.QRectF(area.left(), area.bottom() + 5 + high, area.width(), high),
            QtCore.Qt.AlignHCenter,
            name,
        )
        painter.setPen(QtGui.QPen(soft, 1))
        painter.drawLine(area.bottomLeft(), area.bottomRight())
        band = data.get("band")
        if band:
            outline = [put(x, y) for x, y in zip(data["x"], band[1])]
            outline += [put(x, y) for x, y in zip(reversed(data["x"]), reversed(band[0]))]
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(faint)
            painter.drawPolygon(QtGui.QPolygonF(outline))
        if data.get("now") is not None:
            x = put(data["now"], ticks[0]).x()
            painter.setPen(QtGui.QPen(soft, 1))
            painter.drawLine(QtCore.QPointF(x, area.top()), QtCore.QPointF(x, area.bottom()))
        if data.get("line"):
            value, said = data["line"]
            y = put(data["x"][0], value).y()
            painter.setPen(QtGui.QPen(soft, 1, QtCore.Qt.DashLine))
            painter.drawLine(QtCore.QPointF(area.left(), y), QtCore.QPointF(area.right(), y))
            painter.setPen(text)
            painter.drawText(
                QtCore.QRectF(area.left() + 4, y - high - 1, area.width() - 8, high),
                QtCore.Qt.AlignRight,
                said,
            )
        painter.setBrush(QtCore.Qt.NoBrush)
        ends = []
        for row in data["series"]:
            pen = QtGui.QPen(QtGui.QColor(row["colour"]), 2)
            pen.setJoinStyle(QtCore.Qt.RoundJoin)
            painter.setPen(pen)
            line = QtGui.QPolygonF([put(x, y) for x, y in zip(data["x"], row["values"])])
            painter.drawPolyline(line)
            ends.append((put(data["x"][-1], row["values"][-1]).y(), row["name"]))
        painter.setPen(text)  # (each line named at its end, where the names do not collide)
        last = -1e9
        for y, said in sorted(ends):
            if y - last >= high:
                painter.drawText(
                    QtCore.QRectF(area.right() + 4, y - high / 2, 100, high),
                    QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter,
                    said,
                )
                last = y
        painter.setPen(QtGui.QPen(base, 2))
        painter.setBrush(text)
        for x, y in data.get("marks") or []:
            painter.drawEllipse(put(x, y), 5, 5)
        if self.hover is not None and self.hover < len(data["x"]):
            self._readout(painter, put, area, text, base, soft)

    def readout_rows(self, k):
        """[(colour or None, value, name)] of what the hairline lists at place k."""
        data = self.data
        rows = [
            (s["colour"], core.with_unit(s["values"][k], data["unit"]), s["name"])
            for s in data["series"]
        ]
        if data.get("band"):
            low, high = data["band"][0][k], data["band"][1][k]
            said = core.with_unit(high, data["unit"])
            if not data.get("log"):
                said = tr("{lowest} to {highest}", lowest=core.fmt(low), highest=said)
            rows.append((None, said, data["band"][2]))
        return rows

    def _readout(self, painter, put, area, text, base, soft):
        data, k = self.data, self.hover
        ticks = self._range()
        x = put(data["x"][k], ticks[0]).x()
        painter.setPen(QtGui.QPen(soft, 1))
        painter.drawLine(QtCore.QPointF(x, area.top()), QtCore.QPointF(x, area.bottom()))
        rows = self.readout_rows(k)
        metrics = painter.fontMetrics()
        high = metrics.height()
        lines = [data["x_text"](data["x"][k])] + [tfmt("{value}  {name}", value=v, name=n) for _c, v, n in rows]
        wide = max(metrics.horizontalAdvance(t) for t in lines) + 28
        left = x + 10 if x + 10 + wide < self.width() else x - 10 - wide
        box = QtCore.QRectF(max(left, 2), area.top() + 2, wide, high * len(lines) + 10)
        painter.setPen(QtGui.QPen(soft, 1))
        painter.setBrush(base)
        painter.drawRoundedRect(box, 4, 4)
        for i, line in enumerate(lines):
            y = box.top() + 5 + i * high
            if i and rows[i - 1][0]:
                painter.setPen(QtGui.QPen(QtGui.QColor(rows[i - 1][0]), 2))
                painter.drawLine(
                    QtCore.QPointF(box.left() + 6, y + high / 2),
                    QtCore.QPointF(box.left() + 16, y + high / 2),
                )
            painter.setPen(text)
            painter.drawText(
                QtCore.QRectF(box.left() + 21, y, wide, high), QtCore.Qt.AlignLeft, line
            )


# -- what the curves show --------------------------------------------------------------------------
def places_of(session):
    """[(name, simulation_results.history_at()'s place)] of the probes of a session: P1, P2...
    (points inside the part keep the names their tags have, surface probes come after them)."""
    out = []
    for number, point in enumerate(session.points, 1):
        where = session.point_where(point)
        if where is not None:
            out.append(("P%d" % number, where))
    for number, probe in enumerate(session.probes, len(session.points) + 1):
        if "node" in probe:
            out.append(("P%d" % number, int(probe["node"])))
        elif probe.get("at") is not None:
            where = session.data.locate(probe["at"])
            if where is not None:
                out.append(("P%d" % number, where))
    return out


def curves(session, asked=None, paper=False):
    """(chart data, [sentences]) of a session's probes; asked: the temperature (°C) whose times are
    asked for."""
    study, data = session.study, session.data
    case = rules.load_case_of(data.case or simulation.shown_case(study))
    times, fields = results_data.history(study, case)
    unit = session.unit("temperature")
    shown = lambda values: [core.convert(v, unit) for v in values]  # noqa: E731
    series, marks, said = [], [], []
    if asked is not None:
        said.append(
            time_core.reached_sentence(time_core.reached(times, fields, asked), asked, unit)
        )
    for k, (name, where) in enumerate(places_of(session)):
        values = results_data.history_at(study, data, where)
        if k < MOST_CURVES:
            series.append(
                {"name": name, "colour": colours(paper)[k], "values": shown(values)}
            )
        if asked is not None:
            when = float(time_core.reach_times(times, [[v] for v in values], asked)[0])
            said.append(time_core.point_sentence(name, when, asked, values, times[-1], unit))
            if when == when and k < MOST_CURVES:
                marks.append((when, core.convert(asked, unit)))
    number = rules.set_parts(data.case or simulation.shown_case(study))[2]
    longest = times[-1]
    axis = next((u for u in reversed(time_core.UNITS) if longest >= 2 * u[1]), time_core.UNITS[0])
    return (
        {
            "x": list(times),
            "x_text": lambda t: time_core.time_text(t) if t else tr("Start"),
            "x_unit": axis,
            "unit": unit,
            "band": (
                shown(fields.min(axis=1).tolist()),
                shown(fields.max(axis=1).tolist()),
                tr("whole part"),
            ),
            "series": series,
            "line": (
                (core.convert(asked, unit), rules.degrees(asked, unit))
                if asked is not None
                else None
            ),
            "marks": marks,
            "now": times[number] if number < len(times) else None,
        },
        said,
    )


def first_question(fields):
    """The temperature the panel asks for at first: a round one half way."""
    low, high = float(fields.min()), float(fields.max())
    middle = (low + high) / 2.0
    step = 10.0 ** math.floor(math.log10((high - low) / 2.0)) if high - low > 1e-6 else 1.0
    return round(middle / step) * step


def fill_listing(panel, texts):
    """The list of a curve panel: each point with the colour of its line."""
    listing, session = panel.listing, panel.session
    chosen = listing.currentRow()
    listing.clear()
    for k, text in enumerate(texts):
        item = QtWidgets.QListWidgetItem(text)
        swatch = QtGui.QPixmap(12, 12)
        swatch.fill(QtGui.QColor(colours()[k]) if k < MOST_CURVES else QtGui.QColor(0, 0, 0, 0))
        item.setIcon(QtGui.QIcon(swatch))
        listing.addItem(item)
    listing.setCurrentRow(min(chosen, listing.count() - 1))
    some = bool(session.probes or session.points)
    panel.clear_button.setEnabled(some)
    panel.remove_button.setEnabled(some)


# -- Heat Curve ------------------------------------------------------------------------------------
class CurvePanel(panels.ProbePanel):
    """Heat Curve: click points of the part, their temperatures are drawn over the time; type a
    temperature to read when each point, and the whole part, reaches it."""

    title = tr("Heat Curve")

    def __init__(self, session):
        self.chart = None
        super().__init__(session)
        self.form.setObjectName("Fission180SimHeatCurve")
        self.form.setWindowTitle(self.title)
        box = self.form.layout()
        hint = self.form.findChildren(QtWidgets.QLabel)[0]
        hint.setText(
            tr("Click on the part: the temperature of each point is drawn over the time. The grey "
            "area is the whole part, from its coldest to its hottest place.")
        )
        self.listing.setMaximumHeight(84)
        self.unit = session.unit("temperature")
        times, fields = results_data.history(session.study)
        del times
        self.chart = CurveChart(curves(session)[0], self.form)
        box.addWidget(self.chart, 1)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(tr("When does it reach", about="stands before a field for a temperature")))
        self.asked = NumberBox()
        self.asked.setObjectName("Fission180SimCurveAsked")
        self.asked.setRange(core.convert(sim.ABSOLUTE_ZERO, self.unit), 1e5)
        self.asked.setDecimals(1)
        self.asked.setSingleStep(5.0)
        self.asked.setSuffix(" " + self.unit)
        self.asked.setKeyboardTracking(False)
        first = session.curve_asked
        if first is None:
            first = first_question(fields)
        self.asked.setValue(core.convert(first, self.unit))
        self.asked.valueChanged.connect(self._asked)
        row.addWidget(self.asked, 1)
        layout_items.add_layout(box, row)
        self.answer = QtWidgets.QLabel("")
        self.answer.setObjectName("Fission180SimCurveAnswer")
        self.answer.setWordWrap(True)
        self.answer.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        box.addWidget(self.answer)
        self.refresh()

    def _asked(self, _value):
        self.refresh()

    def refresh(self):
        if self.chart is None:  # (the parent class' constructor)
            return
        session = self.session
        unit = session.unit("temperature")
        if unit != self.unit:  # (another unit chosen in the legend)
            value = core.to_base(self.asked.value(), self.unit)
            self.unit = unit
            self.asked.blockSignals(True)
            self.asked.setRange(core.convert(sim.ABSOLUTE_ZERO, unit), 1e5)
            self.asked.setSuffix(" " + unit)
            self.asked.setValue(core.convert(value, unit))
            self.asked.blockSignals(False)
        asked = session.curve_asked = core.to_base(self.asked.value(), unit)
        data, said = curves(session, asked)
        self.chart.set_data(data)
        self.answer.setText(tjoin("\n", said))
        number = rules.set_parts(session.data.case or simulation.shown_case(session.study))[2]
        texts = []
        for name, where in places_of(session):
            value = results_data.history_at(session.study, session.data, where)[number]
            texts.append("%s: %s" % (name, rules.degrees(value, unit)))
        fill_listing(self, texts)

    def remove(self):
        """Remove the point chosen in the list (the newest when none is)."""
        try:
            session, inside = self.session, len(self.session.points)
            row = self.listing.currentRow()
            if row < 0:
                row = inside + len(session.probes) - 1
            if row < inside:
                session.remove_point(row)
            else:
                session.remove_probe(row - inside)
            self.refresh()
        except Exception as exc:
            warn("Heat Curve: %s" % exc)

    def clear(self):
        self.session.clear_points()
        super().clear()


def open_curve(session):
    from . import commands

    if nl.stepped(session.kind):
        from . import simulation_steps_ui

        return simulation_steps_ui.open_curve(session)
    if not rows_of(session):
        commands.tell(results_data.NO_HISTORY)
        return None
    if not panels._finish_open():
        return None
    panel = CurvePanel(session)
    panels.Gui.Control.showDialog(panel)
    log("Heat Curve opened")
    return panel


def curve_picture(session, study, folder, size):
    """[(caption, picture file)] of the report: the coldest and the hottest place over the time, with
    the session's probes when it shows this study."""
    import os

    if not simulation.summary(study).get("moments"):
        return []
    if nl.stepped(results_data.kind_of(study)):
        from . import simulation_steps_ui

        return simulation_steps_ui.curve_picture(session, study, folder, size)
    try:
        if study is session.study:
            data = curves(session, None, paper=True)[0]
        else:
            times, fields = results_data.history(study)
            unit = core.design_unit("temperature", results_data.design_length_unit(study.Document))
            lows, highs = (
                [core.convert(v, unit) for v in f(axis=1).tolist()] for f in (fields.min, fields.max)
            )
            axis = next(
                (u for u in reversed(time_core.UNITS) if times[-1] >= 2 * u[1]), time_core.UNITS[0]
            )
            data = {
                "x": list(times),
                "x_text": time_core.time_text,
                "x_unit": axis,
                "unit": unit,
                "band": (lows, highs, tr("whole part")),
                "series": [],
            }
        data["now"] = None
        chart = CurveChart(data, paper=True)
        chart.resize(max(460, int(size[0] * 0.8)), max(250, int(size[1] * 0.5)))
        path = os.path.join(folder, "heat_curve.png")
        chart.grab().save(path)
        chart.deleteLater()
        return [(tr("Temperature over the time (grey: the whole part)"), path)]
    except Exception as exc:
        warn("report: the heat curve left out: %s" % exc)
        return []
