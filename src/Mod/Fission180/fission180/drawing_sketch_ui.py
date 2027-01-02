# SPDX-License-Identifier: LGPL-2.1-or-later
"""DRAWING > CREATE > Create Sketch: lines, rectangles, circles and texts of a person's own on
the sheet or on a view. Click the view (or empty paper) first, choose a tool, click the points;
OK is one undo step. Double-click the sketch later to go on. The shapes are kept as an
annotation of kind "sketch" (drawing_annot; their maths: drawing_sketch_core).

Sizes can be typed while a shape is drawn, in the same value boxes as in a design's sketch
(sketch_draw.Boxes): digits go into the box beside the shape, Tab to the next one, Enter or a
click places it. On a view they are the part's own millimetres, on the sheet the paper's."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import drawing, drawing_annot, drawing_ui, warn
from . import drawing_annot_core as ac
from . import drawing_sketch_core as core
from . import sketch_draw, sketch_draw_core, typed_number
from .compat import QtCore, QtWidgets
from .drawing_ui import view_at
from .i18n import tr

TOOLS = (
    ("line", tr("Line"), tr("Click the points of a line one after the other; Enter or Esc ends it")),
    ("rect", tr("Rectangle"), tr("Click two opposite corners")),
    ("circle", tr("Circle"), tr("Click the centre, then a point of the circle")),
    ("text", tr("Text"), tr("Type the text below, then click where it starts")),
    ("move", tr("Move"), tr("Click a shape, then where that point of it goes")),
    ("delete", tr("Delete"), tr("Click a shape to take it away")),
)
HINTS = {
    "line": (
        tr("Click where the line starts."),
        tr("Click its next point or type its length. Enter or Esc ends the line."),
    ),
    "rect": (
        tr("Click one corner of the rectangle."),
        tr("Click the opposite corner, or type the width, Tab, the height."),
    ),
    "circle": (
        tr("Click the centre of the circle."),
        tr("Click a point of the circle or type its diameter."),
    ),
    "text": (tr("Type the text, then click where it starts."),) * 2,
    "move": (tr("Click the shape to move."), tr("Click where it goes.")),
    "delete": (tr("Click the shape to take away."),) * 2,
}


class _Sheet:
    """What sketch_draw's value boxes ask of the sketch they lie on, answered for a sheet."""

    title = tr("Sketch")

    def __init__(self, panel):
        self.panel = panel
        self.session = self.sketch = self.view = self
        self.gl = panel.gv.viewport()

    def say(self, text):
        self.panel.message.setText(text)

    def getGlobalPlacement(self):  # noqa: N802
        return App.Placement()

    def getPointOnViewport(self, point):  # noqa: N802
        """Screen pixels from the bottom left, as FreeCAD's 3D view counts them."""
        panel = self.panel
        pos = drawing_ui.to_widget(panel.gv, panel.page, panel._place((point.x, point.y)))
        ratio = self.gl.devicePixelRatioF() or 1.0
        return pos.x() * ratio, (self.gl.height() - pos.y()) * ratio


class SketchPanel(drawing_ui.DrawingPanel):
    title = tr("Sketch")
    icon = "sketch_create"
    last = None

    def __init__(self, page, obj=None):
        super().__init__(page, tr("Create Sketch") if obj is None else tr("Edit Sketch"))
        SketchPanel.last = self
        self.obj = obj
        data = drawing_annot.annotation_data(obj) if obj is not None else {}
        self.view = drawing_annot.annotation_view(obj, data) if obj is not None else None
        self.placed = obj is not None  # the view or the sheet is chosen
        self.shapes = list(data.get("shapes") or [])
        self.tool = "line"
        self.start = None  # the first click of a shape (in the sketch's own numbers)
        self.moving = None  # Move: the shape picked
        self.mouse = None  # where the mouse is on the sheet
        self.boxes = sketch_draw.Boxes(_Sheet(self)) if self.gv is not None else None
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
        self.layout.addRow(tr("Text"), self.text)
        self.layout.addRow(tr("Height"), self.height)
        self.finish_layout()
        Gui.Selection.clearSelection()  # (a selected view is filled orange: the line is lost)
        self.choose("line")

    # -- the tools -------------------------------------------------------------------------
    def choose(self, tool):
        if self._closed:
            return
        self.tool = tool
        self._begin(None)
        self.moving = None
        self.clear_overlay()
        self.message.setText("")
        self.buttons[tool].setChecked(True)
        for box in (self.text, self.height):
            box.setVisible(tool == "text")
            self.layout.labelForField(box).setVisible(tool == "text")
        self._hint()
        if tool == "text":
            self.text.setFocus()

    # -- the value boxes -------------------------------------------------------------------
    def _begin(self, start):
        """The first point of a shape is set (or none): its value boxes come (or go)."""
        self.start = start
        if self.boxes is None:
            return
        field, length = sketch_draw.Field, sketch_draw.LENGTH
        fields = {
            "line": lambda: [field("length", length, "L"), field("angle", sketch_draw.ANGLE, "A")],
            "rect": lambda: [field("width", length, "W"), field("height", length, "H")],
            "circle": lambda: [field("diameter", length, "D")],
        }.get(self.tool if start is not None else "")
        self.boxes.set_fields(fields() if fields else [])

    def _typed(self, name):
        return self.boxes.typed(name) if self.boxes is not None else None

    def _end_point(self, point):
        """The second point of the shape begun, for the mouse at `point` of the sheet: what
        was typed holds, the mouse gives the rest."""
        if self.tool == "line":
            length, angle = self._typed("length"), self._typed("angle")
            if length is None and angle is None:
                return self._snapped(point)
            to = self._own(point) if angle is not None else self._snapped(point)
            end = sketch_draw_core.direction_point(self.start, to, length, angle)
            return tuple(end) if end is not None else self.start
        if self.tool == "rect":
            typed = self._typed("width"), self._typed("height")
            return core.rect_corner(self.start, self._snapped(point), *typed)
        diameter = self._typed("diameter")
        if diameter is not None:
            return (self.start[0] + diameter / 2.0, self.start[1])
        return self._snapped(point)

    def _show_sizes(self, end):
        """The value boxes follow the shape."""
        if self.boxes is None or not self.boxes.fields:
            return
        dx, dy = end[0] - self.start[0], end[1] - self.start[1]
        length = math.hypot(dx, dy)
        values = {
            "length": length,
            "angle": math.atan2(dy, dx) if length > 1e-9 else 0.0,
            "width": abs(dx),
            "height": abs(dy),
            "diameter": 2.0 * length,
        }
        for one in self.boxes.fields:
            one.value, one.anchor = values[one.name], end
        self.boxes.refresh()

    def wants_key(self, event):
        """A key for the value boxes (drawing_ui.PageInput asks)."""
        boxes = self.boxes
        if self._closed or self.start is None or boxes is None or not boxes.fields:
            return False
        key, text = event.key(), event.text()
        if key in (QtCore.Qt.Key_Tab, QtCore.Qt.Key_Backtab, QtCore.Qt.Key_Backspace):
            return True
        if key in sketch_draw.CARET_KEYS:
            return True
        if key == QtCore.Qt.Key_Delete or key in sketch_draw.UP_DOWN:
            return boxes.typing is not None
        mods = event.modifiers() & ~(QtCore.Qt.KeypadModifier | QtCore.Qt.ShiftModifier)
        if mods == QtCore.Qt.ControlModifier and key == QtCore.Qt.Key_V:
            return bool(boxes.pasted())
        if mods != QtCore.Qt.NoModifier or not text or not text.isprintable():
            return False
        if typed_number.begins_value(text, ".,-+*/()="):
            return True
        return boxes.typing is not None or boxes.starts_name(text)

    def typed_key(self, event):
        self.boxes.key(event)

    def _enter(self):
        """Enter: what was typed is taken and the shape is placed; with nothing typed it ends
        the line."""
        if self.boxes is None or not self.boxes.busy():
            self._end()
            return
        if self.boxes.fill_name():
            return
        point = self.mouse or self._place(self.start)
        self.on_press(point, None)

    def _hint(self):
        if not self.placed:
            self.say(tr("Click the view to draw on, or an empty place of the sheet."))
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
                raise core.SketchError(tr("Click on a shape of this sketch."))
            self._store(self.shapes[:i] + self.shapes[i + 1 :])
        elif self.tool == "text":
            text = {"text": self.text.text(), "at": self._own(point), "size": self.height.mm()}
            self._store(self.shapes + [core.shape(text)])
        elif self.tool == "move":
            if self.moving is None:
                self.moving = self._hit(point)
                if self.moving is None:
                    raise core.SketchError(tr("Click on a shape of this sketch."))
                self._begin(self._snapped(point))
                return
            to = self._snapped(point)
            shapes = list(self.shapes)
            shapes[self.moving] = core.moved(
                shapes[self.moving], to[0] - self.start[0], to[1] - self.start[1]
            )
            self._begin(None)
            self.moving = None
            self.clear_overlay()
            self._store(shapes)
        elif self.start is None:
            self._begin(self._snapped(point))
        else:
            if self.boxes is not None and not self.boxes.take():
                return  # (the box says what is wrong with it)
            end = self._end_point(point)
            made = core.shape(self._shape(self.start, end))
            self._begin(end if self.tool == "line" else None)  # (a line goes on)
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
        self.mouse = point
        if self._closed or self.start is None:
            return
        self.clear_overlay()
        try:
            to = self._snapped(point) if self.moving is not None else self._end_point(point)
            if self.moving is not None:
                one = core.moved(
                    self.shapes[self.moving], to[0] - self.start[0], to[1] - self.start[1]
                )
            else:
                one = self._shape(self.start, to)
                self._show_sizes(to)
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
        self._begin(None)
        self.moving = None
        self.clear_overlay()
        self._hint()

    def on_key(self, key, event):
        if self.start is not None and key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self._enter()
            return True
        if self.start is not None and key == QtCore.Qt.Key_Escape:
            if self.boxes is None or not self.boxes.close_names():
                self._end()
            return True
        return super().on_key(key, event)

    def cleanup(self):
        if self.boxes is not None:
            self.boxes.discard()
        super().cleanup()

    def escape(self):
        """Esc ends the shape begun; it never throws away what is drawn (Cancel does)."""
        if self.start is not None:
            self._end()
        elif self.shapes:
            self.message.setText(tr("OK keeps the sketch, Cancel throws the changes away."))
        else:
            super().escape()

    def accept(self):
        if not self.shapes:
            self.message.setText(tr("Nothing is drawn yet: draw something, or Cancel."))
            return False
        return super().accept()


class SketchCommand(drawing_ui._Base):
    title = tr("Create Sketch")
    tip = tr("Draw lines, rectangles, circles and texts on the sheet or on a view")
    icon = "sketch_create"

    def run(self):
        drawing_ui._start(SketchPanel)


COMMANDS = {"Fission180_DrawingSketch": SketchCommand}
