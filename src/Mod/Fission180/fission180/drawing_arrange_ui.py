# SPDX-License-Identifier: LGPL-2.1-or-later
"""DIMENSIONS > Arrange Dimensions: click the base dimension, then the ones to put in order; they
stack away from it at one spacing, or stand on its line. The sheet shows it at once; OK is one
undo step, Cancel puts every value back."""

from . import drawing, drawing_arrange, drawing_ui, drawing_tools_ui
from . import drawing_arrange_core as core
from .compat import QtWidgets
from .i18n import tr


class ArrangePanel(drawing_ui.DrawingPanel):
    title = tr("Arrange Dimensions")
    icon = "dw_dimension"
    last = None

    def __init__(self, page):
        super().__init__(page, self.title)
        ArrangePanel.last = self
        found = drawing_tools_ui._preselected(
            page, lambda o: o.TypeId == drawing.DIMENSION and drawing_arrange.row(o) is not None
        )
        self.base = found[0] if found else None
        self.picked = found[1:]
        self.before = {d.Name: _text_at(d) for d in self.picked}  # (where each value was)
        self.arranged = False
        self.type = QtWidgets.QComboBox()
        self.type.setObjectName("Fission180DrawingArrangeType")
        self.type.addItem(tr("Stack"), "stack")
        self.type.addItem(tr("Align"), "align")
        self.spacing = drawing_ui.LengthBox(page, 1.0, 100.0, drawing_arrange.SPACING)
        self.spacing.setKeyboardTracking(False)
        self.spacing.setObjectName("Fission180DrawingArrangeSpacing")
        self.layout.addRow(tr("Type"), self.type)
        self.layout.addRow(tr("Spacing"), self.spacing)
        self.type.currentIndexChanged.connect(self._changed)
        self.spacing.valueChanged.connect(self._changed)
        self.finish_layout()
        self._apply()

    def _changed(self, *_args):
        if self._closed:
            return
        stack = self.type.currentData() == "stack"
        self.spacing.setVisible(stack)
        self.layout.labelForField(self.spacing).setVisible(stack)
        self._apply()

    def _say(self):
        if self.base is None:
            self.say(tr("Click the base dimension: the one that stays where it is."))
        elif not self.picked:
            self.say(tr("Click the dimensions to arrange with it."))
        else:
            self.say(tr("{count} arranged. Click more, or one again to let it go.", count="%d" % (len(self.picked)),))

    def _back(self):
        """Every value where it was before the dialog."""
        for name, at in self.before.items():
            dim = self.doc.getObject(name)
            if drawing.alive(dim):
                drawing.place_dimension(dim, at)

    def _apply(self):
        """The picked dimensions arranged as the dialog says now; False when they cannot be
        (they stand where they were, and the message says why)."""
        self._back()
        self.arranged = False
        problem = ""
        self.picked = [d for d in self.picked if drawing.alive(d)]
        if self.base is not None and self.picked:
            try:
                drawing_arrange.arrange(
                    self.base, self.picked, self.type.currentData(), self.spacing.mm()
                )
                self.arranged = True
            except core.ArrangeError as exc:
                problem = str(exc)
        self.message.setText(problem)
        self._say()
        self._frame()
        self.schedule()
        return self.arranged

    def _frame(self):
        self.clear_overlay()
        for dim in ([self.base] if self.base is not None else []) + self.picked:
            x, y = _text_at(dim)
            self.overlay_rect(x - 6.0, y - 3.5, x + 6.0, y + 3.5)

    def on_press(self, point, event):
        if self._closed:
            return True
        dim = drawing_arrange.dimension_at(self.page, point)
        if dim is None:
            self.message.setText(tr("Click a length or an angle dimension."))
            return True
        if drawing.same(dim, self.base):
            self._back()
            self.base, self.picked, self.before = None, [], {}
            self._apply()
            return True
        if self.base is None:
            self.base = dim
            self._apply()
            return True
        if dim.Name in [d.Name for d in self.picked]:
            self._back()
            self.picked = [d for d in self.picked if d.Name != dim.Name]
            self.before.pop(dim.Name, None)
            self._apply()
            return True
        self.before.setdefault(dim.Name, _text_at(dim))
        self.picked.append(dim)
        if not self._apply():
            # (this one cannot join them: it is let go, the others stay arranged)
            why = self.message.text()
            self.picked.pop()
            self.before.pop(dim.Name, None)
            self._apply()
            self.message.setText(why)
        return True

    def accept(self):
        if not self.arranged:
            if not self.message.text():
                self.message.setText(tr("Click a base dimension, then the ones to arrange with it."))
            return False
        return super().accept()


def _text_at(dim):
    from . import drawing_annot

    return drawing_annot.dimension_line_offset(dim)


class ArrangeCommand(drawing_ui._Base):
    title = tr("Arrange Dimensions")
    tip = tr("Space dimensions evenly from a base dimension, or put them on one line")
    icon = "dw_dimension"

    def run(self):
        drawing_ui._start(ArrangePanel)


COMMANDS = {"Fission180_DrawingArrangeDimensions": ArrangeCommand}
