# SPDX-License-Identifier: LGPL-2.1-or-later
"""Dimension on the board: two places, then where the line with the arrows goes (ecad/dimension.py)."""

from . import electronics_draw as draw
from .compat import QtCore, QtGui
from .ecad import board_ops, dimension
from .electronics_pcb_draw import dimension_prims, title
from .electronics_pcb_tools import MeasureTool, _corner
from .i18n import tr

WAYS = [("parallel", tr("Straight from place to place")), ("horizontal", tr("Horizontal")), ("vertical", tr("Vertical"))]


class DimensionTool(MeasureTool):
    name = tr("Dimension")
    command = "Fission180_ElecPcbDimension"
    hint = tr("Click the first place")
    keys = ("Backspace",)

    def __init__(self, editor):
        super().__init__(editor)
        self.how = editor.dimensions
        if self.how["layer"] not in self.layers():
            self.how["layer"] = "Dwgs.User"

    def layers(self):
        named = [one.name for one in self.editor.board.layers]
        return [one for one in ("Dwgs.User", "Cmts.User", "F.SilkS", "B.SilkS", "F.Fab", "B.Fab") if one in named or one == "Dwgs.User"]

    def _made(self, to):
        unit = self.editor.unit if self.editor.unit in dimension.UNITS else "mm"
        return dimension.make(self.first, self.second, to, self.how["way"], self.how["layer"], unit)

    def press(self, x, y, mods=frozenset()):
        if self.first is None:
            self.first = self._spot(x, y, mods)
            return self.say(tr("Click the second place"))
        if self.second is None:
            spot = self._spot(x, y, mods)
            try:
                self.second = spot
                self._made(spot)
            except ValueError as exc:
                self.second = None
                return self.editor.say(str(exc))
            return self.say(tr("Click where the line goes"))
        a, b, to, how = self.first, self.second, self.snap(x, y, mods), dict(self.how)
        unit = self.editor.unit if self.editor.unit in dimension.UNITS else "mm"
        if self.editor.edit(tr("Dimension"), lambda design: board_ops.add_dimension(design, a, b, to, how["way"], how["layer"], unit)) is not None:
            self.first = self.second = None
            self.say(tr("Click the first place of the next one, Esc ends"))

    def move(self, x, y, mods=frozenset()):
        self.at = self.snap(x, y, mods) if self.second is not None else self._spot(x, y, mods)

    def key(self, name, mods=frozenset()):
        if name != "Backspace" or self.first is None:
            return False
        if self.second is not None:
            self.second = None
            self.say(tr("Click the second place"))
        else:
            self.cancel()
        return True

    def paint(self, painter, view, palette):
        if self.at is None:
            return
        if self.second is not None:
            try:
                prims = dimension_prims(self._made(self.at))
            except ValueError:
                return
            draw.paint_items(painter, [draw.Item(None, "x", prims)], palette, view.scale, "select", 0, 1)
            return
        if self.first is not None:
            painter.setPen(QtGui.QPen(palette.colour("select"), 1.2 / view.scale))
            painter.drawLine(QtCore.QLineF(*self.first, *self.at))
            _corner(painter, view, palette, self.first)
        _corner(painter, view, palette, self.at)

    def options(self):
        from .electronics_pcb_panels import Row

        def put(key):
            def do(value):
                self.how[key] = value
                self.editor.options_changed()
                self.update()

            return do

        return [Row(tr("Measure"), "choice", self.how["way"], put("way"), WAYS),
                Row(tr("Layer"), "choice", self.how["layer"], put("layer"), [(one, title(self.editor.board, one)) for one in self.layers()])]
