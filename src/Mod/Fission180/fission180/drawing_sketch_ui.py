# SPDX-License-Identifier: LGPL-2.1-or-later
"""DRAWING > CREATE > Create Sketch: lines, rectangles, circles and texts of a person's own on
the sheet or on a view. Click the view (or empty paper) first, choose a tool, click the points;
OK is one undo step. Double-click the sketch later to go on. The shapes are kept as an
annotation of kind "sketch" (drawing_annot; their maths: drawing_sketch_core)."""

import math

from . import drawing, drawing_annot, drawing_ui, warn
from . import drawing_annot_core as ac
from . import drawing_sketch_core as core
from .compat import QtCore, QtWidgets
from .drawing_ui import view_at

TOOLS = (
    ("line", "Line", "Click the points of a line one after the other; Enter or Esc ends it"),
    ("rect", "Rectangle", "Click two opposite corners"),
    ("circle", "Circle", "Click the centre, then a point of the circle"),
    ("text", "Text", "Type the text below, then click where it starts"),
    ("move", "Move", "Click a shape, then where that point of it goes"),
    ("delete", "Delete", "Click a shape to take it away"),
)
HINTS = {
    "line": ("Click where the line starts.", "Click its next point. Enter or Esc ends the line."),
    "rect": ("Click one corner of the rectangle.", "Click the opposite corner."),
    "circle": ("Click the centre of the circle.", "Click a point of the circle."),
    "text": ("Type the text, then click where it starts.",) * 2,
    "move": ("Click the shape to move.", "Click where it goes."),
    "delete": ("Click the shape to take away.",) * 2,
}


class SketchPanel(drawing_ui.DrawingPanel):
    title = "Sketch"
    icon = "sketch_create"
    last = None

    def __init__(self, page, obj=None):
        super().__init__(page, "Create Sketch" if obj is None else "Edit Sketch")
        SketchPanel.last = self
        self.obj = obj
        data = drawing_annot.annotation_data(obj) if obj is not None else {}
        self.view = drawing_annot.annotation_view(obj, data) if obj is not None else None
        self.placed = obj is not None  # the view or the sheet is chosen
        self.shapes = list(data.get("shapes") or [])
        self.tool = "line"
        self.start = None  # the first click of a shape (in the sketch's own numbers)
        self.moving = None  # Move: the shape picked
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(4)
        self.buttons = {}
        group = QtWidgets.QButtonGroup(self.form)
        for i, (key, title, tip) in enumerate(TOOLS):
            button = QtWidgets.QToolButton()  # (the themes show which one is pressed)
            button.setText(title)
            button.setCheckable(True)
            button.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            button.setToolTip(tip)
            button.setObjectName("Fission180DrawingSketch" + title)
            button.clicked.connect(lambda _on=False, k=key: self.choose(k))
            group.addButton(button)
            grid.addWidget(button, i // 3, i % 3)
            self.buttons[key] = button
        self.group = group
        self.layout.addRow(grid)
        self.text = QtWidgets.QLineEdit()
        self.text.setObjectName("Fission180DrawingSketchWords")
        self.height = drawing_ui.LengthBox(page, 0.5, 100.0, ac.TEXT)
        self.height.setObjectName("Fission180DrawingSketchHeight")
        self.layout.addRow("Text", self.text)
        self.layout.addRow("Height", self.height)
        self.finish_layout()
        self.choose("line")

    # -- the tools -------------------------------------------------------------------------
    def choose(self, tool):
        if self._closed:
            return
        self.tool = tool
        self.start = self.moving = None
        self.clear_overlay()
        self.message.setText("")
        self.buttons[tool].setChecked(True)
        for box in (self.text, self.height):
            box.setVisible(tool == "text")
            self.layout.labelForField(box).setVisible(tool == "text")
        self._hint()
        if tool == "text":
            self.text.setFocus()

    def _hint(self):
        if not self.placed:
            self.say("Click the view to draw on, or an empty place of the sheet.")
        else:
            self.say(HINTS[self.tool][0 if self.start is None else 1])

    # -- the sketch's own numbers and the sheet --------------------------------------------
    def _place(self, point):
        return drawing.local_to_page(self.view, point) if self.view is not None else tuple(point)

    def _own(self, point):
        return drawing.page_to_local(self.view, point) if self.view is not None else tuple(point)

    def _scale(self):
        return (drawing.scale_of(self.view) or 1.0) if self.view is not None else 1.0

    def _snapped(self, point):
        """The clicked point on an end, corner or centre near it (the sketch's, then the
        view's); a line's end level with its start when it nearly is."""
        own = self._own(point)
        tol = self.tolerance() / self._scale()
        others = core.snaps(self.shapes)
        if self.start is not None and self.tool == "line":
            others.append(self.start)
        found = core.snap(others, own, tol)
        if found is None and self.view is not None:
            try:
                found = drawing_ui.snap_point(self.view, own, self.tolerance())
                found = None if tuple(found) == tuple(own) else found
            except Exception:
                found = None  # (a view without edges of its own)
        if found is not None:
            return tuple(found)
        if self.start is not None and self.tool == "line":
            return core.straightened(self.start, own, tol)
        return own

    def _hit(self, point):
        """The number of the shape under a point of the sheet, or None."""
        best = None
        for i, one in enumerate(self.shapes):
            d = core.distance(core.prims_of(one, self._place, self._scale()), point)
            if d <= self.tolerance() and (best is None or d < best[0]):
                best = (d, i)
        return best[1] if best else None

    def _shape(self, a, b):
        if self.tool == "circle":
            return {"circle": [a[0], a[1], math.hypot(b[0] - a[0], b[1] - a[1])]}
        return {self.tool: [a[0], a[1], b[0], b[1]]}

    # -- the clicks ------------------------------------------------------------------------
    def on_press(self, point, event):
        self.message.setText("")
        if not self.placed:
            self.view = view_at(self.page, point)
            self.placed = True
            self._hint()
            return True
        try:
            self._click(point)
        except core.SketchError as exc:
            self.message.setText(str(exc))
        self._hint()
        return True

    def _click(self, point):
        if self.tool == "delete":
            i = self._hit(point)
            if i is None:
                raise core.SketchError("Click on a shape of this sketch.")
            self._store(self.shapes[:i] + self.shapes[i + 1 :])
        elif self.tool == "text":
            text = {"text": self.text.text(), "at": self._own(point), "size": self.height.mm()}
            self._store(self.shapes + [core.shape(text)])
        elif self.tool == "move":
            if self.moving is None:
                self.moving = self._hit(point)
                if self.moving is None:
                    raise core.SketchError("Click on a shape of this sketch.")
                self.start = self._snapped(point)
                return
            to = self._snapped(point)
            shapes = list(self.shapes)
            shapes[self.moving] = core.moved(
                shapes[self.moving], to[0] - self.start[0], to[1] - self.start[1]
            )
            self.start = self.moving = None
            self.clear_overlay()
            self._store(shapes)
        elif self.start is None:
            self.start = self._snapped(point)
        else:
            end = self._snapped(point)
            made = core.shape(self._shape(self.start, end))
            self.start = end if self.tool == "line" else None  # (a line goes on)
            self.clear_overlay()
            self._store(self.shapes + [made])

    def _store(self, shapes):
        self.shapes = shapes
        if self.obj is None:
            data = {"kind": "sketch", "off": [0.0, 0.0], "shapes": shapes}
            self.obj = drawing_annot.add_annotation(self.page, data, self.view)
        else:
            data = drawing_annot.annotation_data(self.obj)
            data["shapes"] = shapes
            drawing_annot.update_annotation(self.obj, data)
        self.schedule()

    def on_double(self, point, event):
        """A double-click ends a line (its first click was the last point)."""
        if self.tool == "line":
            self._end()
        return True

    def on_move(self, point, event):
        if self._closed or self.start is None:
            return
        self.clear_overlay()
        try:
            to = self._snapped(point)
            if self.moving is not None:
                one = core.moved(
                    self.shapes[self.moving], to[0] - self.start[0], to[1] - self.start[1]
                )
            else:
                one = self._shape(self.start, to)
            for p in core.prims_of(one, self._place, self._scale()):
                self._preview(p)
        except Exception as exc:
            warn("sketch preview: %s" % exc)

    def _preview(self, p):
        if p[0] == "line":
            self.overlay_line((p[1], p[2]), (p[3], p[4]), dashed=False)
        elif p[0] == "circle":
            self.overlay_circle((p[1], p[2]), p[3])
        elif p[0] == "poly":
            for a, b in zip(p[1], p[1][1:] + p[1][:1]):
                self.overlay_line(a, b, dashed=False)
        else:
            self.overlay_rect(*ac.bbox([p]))

    def _end(self):
        self.start = self.moving = None
        self.clear_overlay()
        self._hint()

    def on_key(self, key, event):
        if self.start is not None and key in (
            QtCore.Qt.Key_Return,
            QtCore.Qt.Key_Enter,
            QtCore.Qt.Key_Escape,
        ):
            self._end()
            return True
        return super().on_key(key, event)

    def escape(self):
        """Esc ends the shape begun; it never throws away what is drawn (Cancel does)."""
        if self.start is not None:
            self._end()
        elif self.shapes:
            self.message.setText("OK keeps the sketch, Cancel throws the changes away.")
        else:
            super().escape()

    def accept(self):
        if not self.shapes:
            self.message.setText("Nothing is drawn yet: draw something, or Cancel.")
            return False
        return super().accept()


class SketchCommand(drawing_ui._Base):
    title = "Create Sketch"
    tip = "Draw lines, rectangles, circles and texts on the sheet or on a view"
    icon = "sketch_create"

    def run(self):
        drawing_ui._start(SketchPanel)


COMMANDS = {"Fission180_DrawingSketch": SketchCommand}
