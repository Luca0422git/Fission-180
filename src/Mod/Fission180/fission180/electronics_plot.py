# SPDX-License-Identifier: LGPL-2.1-or-later
"""The curves of a simulated circuit (electronics_sim_ui.py): volts on the left, amperes (or degrees) on the right, over time, frequency or a
swept voltage.

    plot = Plot()
    plot.set_curves(x, [Curve(name, unit, values, colour)], axis=(tr("Time"), "s"), log=False)

The wheel zooms along the axis at the pointer, a drag moves, a double click or F6 shows all; the pointer reads every curve. The names above
the picture switch their curves off and on."""

import bisect
import math

from . import mirror, warn
from .compat import QtCore, QtGui, QtWidgets
from .ecad import sim_setup
from .i18n import tr

COLOURS = ("#4fa8f0", "#f0a04f", "#6fd08c", "#e06f9a", "#b08cf0", "#d8d060", "#58c8c8", "#d08a6a")
PAPER = ("#1769b5", "#b85a00", "#1e8a45", "#b8326a", "#6b3fc0", "#8a7a00", "#0f8080", "#8f4a2a")


class Curve:
    __slots__ = ("name", "unit", "values", "colour", "shown")

    def __init__(self, name, unit, values, colour=0, shown=True):
        self.name, self.unit, self.values, self.colour, self.shown = name, unit, values, colour, shown


def ticks(low, high, count=5):
    """Round places from `low` to `high`, about `count` of them."""
    span = high - low
    if span <= 0 or not math.isfinite(span):
        return [low]
    raw = span / max(count, 1)
    size = 10.0 ** math.floor(math.log10(raw))
    step = next(size * k for k in (1, 2, 5, 10) if size * k >= raw * 0.999)
    first = math.ceil(low / step - 1e-9)
    return [n * step for n in range(first, int(math.floor(high / step + 1e-9)) + 1)]


class Plot(QtWidgets.QWidget):
    LEFT, RIGHT, TOP, BOTTOM = 66, 66, 12, 36

    def __init__(self, parent=None):
        super().__init__(parent)
        mirror.keep(self)  # (numbers run from left to right in every language)
        self.setObjectName("Fission180ElecPlot")
        self.setMinimumSize(200, 110)
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.ClickFocus)
        self.x, self.curves, self.axis, self.log = [], [], (tr("Time"), "s"), False
        self.window = None  # (first, last) that shows; None: all
        self.at = None  # the pointer, in x
        self.words = tr("Run a simulation: its curves show here.")
        self._drag = None

    # -- what it shows
    def set_curves(self, x, curves, axis=(tr("Time"), "s"), log=False, keep=False):
        """`keep`: the part of the axis that shows stays (the same run with other curves)."""
        self.x, self.curves, self.axis, self.log = list(x), list(curves), axis, bool(log and x and x[0] > 0)
        if not keep:
            self.window = None
        self.update()

    def clear(self, words=None):
        self.words = words or self.words
        self.set_curves([], [])

    def seen(self):
        return self.window or ((self.x[0], self.x[-1]) if self.x else (0.0, 1.0))

    def units(self):
        """(left, right): the units of the two upright axes."""
        found = list(dict.fromkeys(one.unit for one in self.curves if one.shown))
        return (found + ["", ""])[:2]

    def area(self):
        right = self.RIGHT if self.units()[1] else 16
        return QtCore.QRectF(self.LEFT, self.TOP, max(self.width() - self.LEFT - right, 10), max(self.height() - self.TOP - self.BOTTOM, 10))

    # -- places
    def _u(self, x):
        return math.log10(max(x, 1e-300)) if self.log else x

    def px(self, x, area=None):
        area = area or self.area()
        low, high = (self._u(v) for v in self.seen())
        return area.left() + (self._u(x) - low) / ((high - low) or 1.0) * area.width()

    def x_at(self, px, area=None):
        area = area or self.area()
        low, high = (self._u(v) for v in self.seen())
        u = low + (px - area.left()) / area.width() * (high - low)
        return 10.0**u if self.log else u

    def _part(self):
        """The indices of the points that show, one more at both ends."""
        low, high = self.seen()
        return max(bisect.bisect_left(self.x, low) - 1, 0), min(bisect.bisect_right(self.x, high) + 1, len(self.x))

    def reach(self, unit):
        """(lowest, highest) of the curves of a unit in the part that shows, with some air."""
        a, b = self._part()
        many = [one.values[a:b] for one in self.curves if one.shown and one.unit == unit]
        many = [values for values in many if values]
        if not many:
            return 0.0, 1.0
        low, high = min(min(values) for values in many), max(max(values) for values in many)
        if high - low < max(abs(high), abs(low)) * 1e-6 + 1e-15:
            extra = max(abs(high) * 0.1, 1e-12 if unit == "A" else 1e-3)
            return low - extra, high + extra
        air = (high - low) * 0.06
        return low - air, high + air

    # -- the mouse
    def show_all(self):
        self.window = None
        self.update()

    def zoom(self, factor, px=None):
        """Along the axis; `factor` > 1: nearer."""
        if len(self.x) < 2:
            return
        area = self.area()
        middle = self._u(self.x_at(px if px is not None else area.center().x()))
        low, high = (self._u(v) for v in self.seen())
        first, last = self._u(self.x[0]), self._u(self.x[-1])
        low, high = middle - (middle - low) / factor, middle + (high - middle) / factor
        if high - low < (last - first) * 1e-7:
            return
        self._window(low, high)

    def _window(self, low, high):
        first, last = self._u(self.x[0]), self._u(self.x[-1])
        if high - low >= last - first:
            self.window = None
        else:
            by = max(first - low, 0) or min(last - high, 0)
            low, high = low + by, high + by
            self.window = (10.0**low, 10.0**high) if self.log else (low, high)
        self.update()

    def wheelEvent(self, event):
        try:
            self.zoom(1.25 ** (event.angleDelta().y() / 120.0), event.position().x())
            event.accept()
        except Exception as exc:
            warn("curves: %s" % exc)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton and len(self.x) > 1:
            self._drag = (event.position().x(), [self._u(v) for v in self.seen()])

    def mouseMoveEvent(self, event):
        try:
            px, area = event.position().x(), self.area()
            if self._drag is not None and event.buttons() & QtCore.Qt.LeftButton and self.window is not None:
                began, (low, high) = self._drag
                by = (began - px) / area.width() * (high - low)
                self._window(low + by, high + by)
            self.at = self.x_at(px) if len(self.x) > 1 and area.left() - 4 <= px <= area.right() + 4 else None
            self.update()
        except Exception as exc:
            warn("curves: %s" % exc)

    def mouseReleaseEvent(self, _event):
        self._drag = None

    def mouseDoubleClickEvent(self, _event):
        self.show_all()

    def leaveEvent(self, _event):
        self.at = None
        self.update()

    def keyPressEvent(self, event):
        if event.key() in (QtCore.Qt.Key_F6, QtCore.Qt.Key_Home):
            self.show_all()
            event.accept()
        else:
            super().keyPressEvent(event)

    # -- painting
    def colour(self, curve, paper=False):
        from . import theme

        pale = paper or QtGui.QColor(theme.FIELD or "#2f3540").lightness() > 140
        many = PAPER if pale else COLOURS
        return QtGui.QColor(many[curve.colour % len(many)])

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        try:
            self._paint(painter)
        except Exception as exc:
            warn("curves: %s" % exc)
        finally:
            painter.end()

    def _line(self, curve, area, low, high):
        """The curve as points; where many lie on one pixel only its lowest and highest."""
        a, b = self._part()
        xs, values = self.x, curve.values
        up = area.height() / ((high - low) or 1.0)
        put = lambda k: (self.px(xs[k], area), area.bottom() - (values[k] - low) * up)  # noqa: E731
        if b - a <= 3 * area.width():
            return [QtCore.QPointF(*put(k)) for k in range(a, b)]
        out, step = [], (b - a) / (1.5 * area.width())
        k = a
        while k < b:
            end = min(int(k + step) + 1, b)
            part = values[k:end]
            lowest, highest = k + part.index(min(part)), k + part.index(max(part))
            out += [QtCore.QPointF(*put(n)) for n in sorted({lowest, highest})]
            k = end
        return out

    def _paint(self, painter):
        from . import theme

        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        text, base = QtGui.QColor(theme.TEXT or "#f5f5f5"), QtGui.QColor(theme.FIELD or "#2f3540")
        faint, soft = QtGui.QColor(text), QtGui.QColor(text)
        faint.setAlpha(34)
        soft.setAlpha(170)
        painter.fillRect(self.rect(), base)
        shown = [one for one in self.curves if one.shown]
        if len(self.x) < 2 or not shown:
            painter.setPen(soft)
            painter.drawText(self.rect().adjusted(12, 8, -12, -8), QtCore.Qt.AlignCenter | QtCore.Qt.TextWordWrap, self.words if len(self.x) < 2 else tr("No curve is switched on."))
            return
        area, high = self.area(), painter.fontMetrics().height()
        first, last = self.seen()
        # upright lines and their values
        if self.log:
            low_ten, high_ten = math.floor(math.log10(first)), math.ceil(math.log10(last))
            places = [10.0**n for n in range(low_ten, high_ten + 1)]
            fine = [k * 10.0**n for n in range(low_ten, high_ten + 1) for k in range(2, 10)] if high_ten - low_ten < 9 else []
            if sum(1 for value in places if first <= value <= last) < 2:
                places, fine = [value for value in sorted(places + fine)], []
        else:
            places, fine = ticks(first, last, max(int(area.width() / 90), 2)), []
        painter.setPen(QtGui.QPen(faint, 1))
        for value in places + fine:
            if first <= value <= last:
                x = self.px(value, area)
                painter.drawLine(QtCore.QPointF(x, area.top()), QtCore.QPointF(x, area.bottom()))
        painter.setPen(soft)
        end = -1e9
        for value in places:
            if first * (1 - 1e-9) - 1e-30 <= value <= last * (1 + 1e-9) + 1e-30:
                said, x = sim_setup.words(value, self.axis[1]), self.px(value, area)
                wide = painter.fontMetrics().horizontalAdvance(said)
                left = min(max(x - wide / 2, 2), self.width() - wide - 2)
                if left > end + 8:
                    painter.drawText(QtCore.QPointF(left, area.bottom() + 4 + painter.fontMetrics().ascent()), said)
                    end = left + wide
        painter.drawText(QtCore.QRectF(area.left(), area.bottom() + 3 + high, area.width(), high), QtCore.Qt.AlignHCenter, self.axis[0])
        # level lines: of the left unit; the right unit's values stand at their own places
        reaches = {}
        for side, unit in enumerate(self.units()):
            if not unit:
                continue
            low, top = reaches[unit] = self.reach(unit)
            for value in ticks(low, top, max(int(area.height() / 34), 2)):
                y = area.bottom() - (value - low) / (top - low) * area.height()
                if side == 0:
                    painter.setPen(QtGui.QPen(faint, 1))
                    painter.drawLine(QtCore.QPointF(area.left(), y), QtCore.QPointF(area.right(), y))
                painter.setPen(soft)
                span = max(abs(low), abs(top))
                said = sim_setup.words(0.0 if abs(value) < span * 1e-9 else value, unit)
                box = QtCore.QRectF(0, y - high / 2, area.left() - 6, high) if side == 0 else QtCore.QRectF(area.right() + 6, y - high / 2, self.RIGHT - 6, high)
                painter.drawText(box, (QtCore.Qt.AlignRight if side == 0 else QtCore.Qt.AlignLeft) | QtCore.Qt.AlignVCenter, said)
        painter.setPen(QtGui.QPen(soft, 1))
        painter.drawRect(area)
        painter.save()
        painter.setClipRect(area.adjusted(-1, -1, 1, 1))
        for one in shown:
            if one.unit in reaches:
                pen = QtGui.QPen(self.colour(one), 1.8)
                pen.setJoinStyle(QtCore.Qt.RoundJoin)
                painter.setPen(pen)
                painter.drawPolyline(QtGui.QPolygonF(self._line(one, area, *reaches[one.unit])))
        painter.restore()
        if self.at is not None and first <= self.at <= last:
            self._read(painter, area, reaches, text, base, soft)

    def value_at(self, curve, x):
        """Between the points on a straight line."""
        k = bisect.bisect_left(self.x, x)
        if k <= 0:
            return curve.values[0]
        if k >= len(self.x):
            return curve.values[-1]
        x1, x2 = self.x[k - 1], self.x[k]
        part = (x - x1) / (x2 - x1) if x2 > x1 else 1.0
        return curve.values[k - 1] + (curve.values[k] - curve.values[k - 1]) * part

    def reading(self, x):
        """[(curve, words)] at a place of the axis."""
        return [(one, "%s  %s" % (one.name, sim_setup.words(self.value_at(one, x), one.unit))) for one in self.curves if one.shown]

    def _read(self, painter, area, reaches, text, base, soft):
        x = self.px(self.at, area)
        painter.setPen(QtGui.QPen(soft, 1, QtCore.Qt.DashLine))
        painter.drawLine(QtCore.QPointF(x, area.top()), QtCore.QPointF(x, area.bottom()))
        rows = self.reading(self.at)
        metrics = painter.fontMetrics()
        high = metrics.height()
        head = sim_setup.words(self.at, self.axis[1])
        wide = max([metrics.horizontalAdvance(head)] + [metrics.horizontalAdvance(said) + 16 for _one, said in rows]) + 14
        left = x + 12 if x + 12 + wide < self.width() else x - 12 - wide
        box = QtCore.QRectF(max(left, 2), area.top() + 4, wide, high * (len(rows) + 1) + 10)
        painter.setPen(QtGui.QPen(soft, 1))
        back = QtGui.QColor(base)
        back.setAlpha(235)
        painter.setBrush(back)
        painter.drawRoundedRect(box, 3, 3)
        painter.setPen(text)
        y = box.top() + 5
        painter.drawText(QtCore.QRectF(box.left() + 7, y, wide, high), QtCore.Qt.AlignLeft, head)
        for one, said in rows:
            y += high
            painter.fillRect(QtCore.QRectF(box.left() + 7, y + high / 2 - 2, 10, 4), self.colour(one))
            painter.setPen(text)
            painter.drawText(QtCore.QRectF(box.left() + 23, y, wide, high), QtCore.Qt.AlignLeft, said)
            low, top = reaches.get(one.unit, (0, 1))
            spot = QtCore.QPointF(x, area.bottom() - (self.value_at(one, self.at) - low) / (top - low) * area.height())
            painter.setBrush(self.colour(one))
            painter.setPen(QtCore.Qt.NoPen)
            painter.drawEllipse(spot, 3.5, 3.5)
