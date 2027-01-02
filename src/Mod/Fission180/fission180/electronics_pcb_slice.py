# SPDX-License-Identifier: LGPL-2.1-or-later
"""Slice in the 2D PCB: a line drawn across traces cuts them through (ecad/tidy.py, cut)."""

from .ecad import tidy
from .electronics_pcb_tools import MeasureTool
from .i18n import tr


class SliceTool(MeasureTool):
    name = tr("Slice")
    command = "Fission180_ElecPcbSlice"
    hint = tr("Click on one side of the traces")

    def __init__(self, editor):
        super().__init__(editor)
        self.how = editor.slicing

    def _spot(self, x, y, mods):
        return int(x), int(y)  # (a line across traces has nothing to snap to)

    def press(self, x, y, mods=frozenset()):
        spot = self._spot(x, y, mods)
        if self.first is None:
            self.first = spot
            return self.say(tr("Click on the other side: what the line crosses is cut"))
        editor, a, gap = self.editor, self.first, self.how["gap"]
        layers = [name for name in editor.board.copper if editor.look.shows(name)]
        got = editor.edit(tr("Slice"), lambda design: tidy.cut(design, a, spot, gap, layers))
        if got is not None:
            self.first = None
            self.say(tr("Click on one side of the next traces, Esc ends"))

    def _tell(self, to):
        pass

    def options(self):
        from .electronics_pcb_panels import Row

        def put(value):
            self.how["gap"] = value
            self.editor.options_changed()

        return [Row(tr("Gap", about="free room between traces"), "length", self.how["gap"], put, hint=tr("0: the traces stay joined and are two pieces from then on"))]
