# SPDX-License-Identifier: LGPL-2.1-or-later
"""RENDER > SETUP > Lamps: soft boxes and spots placed in the scene (docs/fission180/dev/briefs/
track-f2.md, 3; the lamps themselves: render_light.py). A lamp is aimed at a point clicked on the
design. While the dialog is open its lamps are drawn over the 3D view (Drawing), and the small
picture, or the one in the 3D view, shows their light."""

import copy

import FreeCADGui as Gui

from . import render, render_light, render_panels, warn
from . import render_core as core
from .compat import QtCore, QtGui, QtWidgets
from .number_box import NumberBox
from .render_panels import PREFIX

NUMBERS = (  # (key, suffix (None: a length in the design's units), step, decimals)
    ("azimuth", " deg", 15.0, 1),
    ("elevation", " deg", 5.0, 1),
    ("distance", None, 10.0, 2),
    ("width", None, 10.0, 2),
    ("height", None, 10.0, 2),
    ("size", None, 1.0, 2),
    ("angle", " deg", 5.0, 1),
    ("brightness", " %", 10.0, 0),
)
ONLY = {"width": "box", "height": "box", "size": "spot", "angle": "spot"}
TIPS = {
    "azimuth": "Where the lamp stands, from the design's front to the right: 90 is its right side, 180 behind",
    "elevation": "How high it stands: 0 at the horizon, 90 straight above",
    "distance": "From the lamp to the point it is aimed at. Near: the light falls off fast",
    "width": "A large soft box gives soft shadows and a broad reflection",
    "size": "How big the spot's lamp is: small gives sharp shadows",
    "angle": "The spot's cone of light, from edge to edge",
    "brightness": "Where the lamp is aimed: 100 % alone makes white paper white there",
}


def open_lamps(doc):
    return render_panels._open(LampsPanel, doc)


class LampsPanel(render_panels.ScenePanel):
    title = "Lamps"
    icon = "render_lamps"

    def __init__(self, doc):
        super(render_panels.ScenePanel, self).__init__(doc, "Lamps")
        self.values = render.scene_settings(doc)
        self.picture_chosen = self._folder = None
        self._filling = False
        self._per = 25.4 if self._unit() == "in" else 1.0
        self.list = self.choice("lamp", [], None)
        self.list.currentIndexChanged.connect(lambda *_a: self._safely(self._picked_lamp))
        self.layout.addRow("Lamp", self.list)
        row = QtWidgets.QWidget()
        buttons = QtWidgets.QHBoxLayout(row)
        buttons.setContentsMargins(0, 0, 0, 0)
        for key, text, work in (
            ("add_box", "Add Soft Box", lambda: self.add("box")),
            ("add_spot", "Add Spot", lambda: self.add("spot")),
            ("remove", "Remove", self.remove),
        ):
            button = self.named(QtWidgets.QPushButton(text), key)
            button.clicked.connect(lambda *_a, w=work: self._safely(w))
            buttons.addWidget(button)
        self.layout.addRow(row)
        self.on = self.named(QtWidgets.QCheckBox(), "on")
        self.layout.addRow("On", self.on)
        self.aim = self.named(QtWidgets.QLabel(""), "aim")
        self.aim.setWordWrap(True)
        self.aim.setStyleSheet(render_panels.HINT_STYLE)
        self.layout.addRow("Aimed At", self.aim)
        self.boxes, self.labels = {}, {}
        for key, suffix, step, decimals in NUMBERS:
            length = suffix is None
            box = self.named(NumberBox(), key)
            low, high = render_light.LIMITS[key]
            box.setRange(low / (self._per if length else 1.0), high / (self._per if length else 1.0))
            box.setDecimals(3 if length and self._per > 1.0 else decimals)
            box.setSingleStep(step / 10.0 if length and self._per > 1.0 else step)
            box.setSuffix((" in" if self._per > 1.0 else " mm") if length else suffix)
            box.setKeyboardTracking(False)
            box.setToolTip(TIPS.get(key, ""))
            box.setProperty("fission180Length", length)
            box.valueChanged.connect(lambda *_a: self._safely(self._changed))
            self.boxes[key], self.labels[key] = box, QtWidgets.QLabel(render_light.WORDS[key])
            self.layout.addRow(self.labels[key], box)
        self.color = self.named(QtWidgets.QPushButton(), "lamp_color")
        self.color.clicked.connect(lambda *_a: self._safely(self._pick_color))
        self.layout.addRow("Color", self.color)
        self.on.toggled.connect(lambda *_a: self._safely(self._changed))
        self.hint = self.named(QtWidgets.QLabel(""), "hint")
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet(render_panels.HINT_STYLE)
        self.layout.addRow(self.hint)
        self._picture_row()
        self._start_preview()
        self.finish_layout()
        self.drawing = Drawing(self)
        self._observe()
        self._fill_list(0)
        self.poller.start()

    def _unit(self):
        from . import design_units

        return "in" if design_units.design_is_inch(self.doc) else "mm"

    # -- the lamps
    @property
    def lamps(self):
        return self.values["lamps"]

    def current(self):
        """The lamp the fields show, or None."""
        index = self.list.currentIndex()
        return self.lamps[index] if 0 <= index < len(self.lamps) else None

    def add(self, kind):
        """A new lamp, aimed at the design's middle from the front left, as large as the design."""
        box = render.box_of(render.visible(self.doc))
        if box is None:
            self.message.setText("⚠ There is nothing to light: no body of the design is visible.")
            return
        self.lamps.append(render_light.fitting(kind, box, len(self.lamps)))
        self.values["lamps"] = render_light.lamps(self.lamps)
        self._fill_list(len(self.lamps) - 1)

    def remove(self):
        index = self.list.currentIndex()
        if self.current() is not None:
            del self.lamps[index]
            self._fill_list(max(0, index - 1))

    def _fill_list(self, index):
        self._filling = True
        try:
            self.list.clear()
            for made in self.lamps:
                self.list.addItem(made["name"])
            self.list.setCurrentIndex(index if self.lamps else -1)
        finally:
            self._filling = False
        self._picked_lamp()

    def _picked_lamp(self):
        if self._filling:
            return
        made = self.current()
        self._filling = True
        try:
            for key, box in self.boxes.items():
                if made is not None:
                    box.setValue(made[key] / (self._per if box.property("fission180Length") else 1.0))
            if made is not None:
                self.on.setChecked(made["on"])
        finally:
            self._filling = False
        self._show()

    def _show(self):
        made = self.current()
        for key, box in self.boxes.items():
            fits = made is None or ONLY.get(key, made["kind"]) == made["kind"]
            box.setVisible(fits)
            self.labels[key].setVisible(fits)
            box.setEnabled(made is not None)
        for widget in (self.on, self.color, self.remove_button()):
            widget.setEnabled(made is not None)
        self.list.setEnabled(bool(self.lamps))
        if made is None:
            self.aim.setText("")
            self.hint.setText("No lamps yet: the light comes from the Environment alone. Add one.")
            return
        from . import design_units

        self.aim.setText(", ".join(design_units.length_text(c, self.doc) for c in made["at"]))
        self.hint.setText(
            "Click a point of the design to aim the lamp at it. The Environment shines too: set its "
            "Brightness in Scene Settings."
        )
        swatch = QtGui.QPixmap(48, 16)
        swatch.fill(QtGui.QColor.fromRgbF(*made["color"]))
        self.color.setIcon(QtGui.QIcon(swatch))
        self.color.setIconSize(QtCore.QSize(48, 16))
        self.color.setText(QtGui.QColor.fromRgbF(*made["color"]).name())

    def remove_button(self):
        return self.form.findChild(QtWidgets.QPushButton, PREFIX + "remove")

    def _changed(self):
        made = self.current()
        if self._filling or made is None:
            return
        for key, box in self.boxes.items():
            value = box.value() * (self._per if box.property("fission180Length") else 1.0)
            made[key] = render_light.lamp({key: value})[key]
        made["on"] = self.on.isChecked()
        self.message.setText("")
        self._show()

    def set_color(self, name):
        color, made = QtGui.QColor(name), self.current()
        if color.isValid() and made is not None:
            made["color"] = [round(c, 4) for c in (color.redF(), color.greenF(), color.blueF())]
            self._show()

    def _pick_color(self):
        made = self.current()
        before = list(made["color"])
        picker = QtWidgets.QColorDialog(QtGui.QColor.fromRgbF(*before), self.form)
        picker.setObjectName(PREFIX + "picker")
        picker.setAttribute(QtCore.Qt.WA_DeleteOnClose)
        picker.setOption(QtWidgets.QColorDialog.DontUseNativeDialog, True)
        picker.setWindowTitle("The Lamp's Color")
        picker.currentColorChanged.connect(lambda c: self._safely(self.set_color, c.name()))

        def done(result):
            if result != QtWidgets.QDialog.Accepted:
                made["color"] = before
                self._show()

        picker.finished.connect(lambda result: self._safely(done, result))
        self._picker = picker
        picker.open()

    # -- a click on the design
    def _observe(self):
        panel = self

        class Observer:
            def addSelection(self, doc, _obj, _sub, pnt):
                point = tuple(float(c) for c in pnt) if pnt is not None else None
                if doc == panel.doc.Name and point is not None:
                    QtCore.QTimer.singleShot(0, lambda: panel._safely(panel.aim_at, point))

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)

    def aim_at(self, point):
        if self._closed:
            return
        Gui.Selection.clearSelection()
        made = self.current()
        if made is not None:
            made["at"] = [round(float(c), 4) for c in point]
            self._show()

    # -- its end
    def _tick(self):
        super()._tick()
        self.drawing.follow()

    def _end_preview(self):
        super()._end_preview()
        observer, self.observer = getattr(self, "observer", None), None
        if observer is not None:
            Gui.Selection.removeObserver(observer)
        self.drawing.remove()

    def accept(self):
        self._changed()
        try:
            render.change_scene(self.doc, {"lamps": self.lamps}, step=None)
        except core.RenderError as exc:
            self.message.setText("⚠ %s" % exc)
            return False
        self._end_preview()
        return super(render_panels.ScenePanel, self).accept()


class Drawing(QtWidgets.QWidget):
    """The open dialog's lamps as lines over the 3D view (and over the picture in it): each lamp's
    outline, the line to the point it is aimed at; the chosen one brighter."""

    def __init__(self, panel):
        from . import render_canvas
        from . import simulation_results_view as overlays

        self.view = render_panels.view_of(panel.doc)
        self.gl = render_canvas._gl_of(self.view)
        super().__init__(overlays.overlay_parent(self.gl))
        self.setObjectName("Fission180RenderLampDrawing")
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(QtCore.Qt.WA_NoSystemBackground, True)
        self.panel, self.seen, self.lines = panel, None, []
        self.follow()
        self.show()

    def follow(self):
        """Drawn again when the view or a lamp changed."""
        from . import simulation_results_view as overlays

        try:
            camera = render.camera_of_view(self.view)
            size = (self.gl.width(), self.gl.height())
            state = [size, camera.kind, camera.extent, *map(tuple, (camera.position, camera.forward, camera.up))]
            key = repr((state, self.panel.lamps, self.panel.list.currentIndex()))
            if key == self.seen:
                return
            self.seen = key
            chosen = self.panel.list.currentIndex()
            self.lines = [
                (number == chosen, made["on"], render_light.outline(made))
                for number, made in enumerate(copy.deepcopy(self.panel.lamps))
            ]
            self.camera = camera
            self.setGeometry(QtCore.QRect(overlays.in_parent(self.gl, 0, 0), QtCore.QSize(*size)))
            self.raise_()
            self.update()
        except RuntimeError:
            pass  # (the view is gone)
        except Exception as exc:
            warn("Lamps: %s" % exc)

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            for chosen, on, lines in self.lines:
                color = QtGui.QColor(255, 196, 60) if chosen else QtGui.QColor(150, 160, 175)
                if not on:
                    color.setAlpha(110)
                painter.setPen(QtGui.QPen(color, 2.0 if chosen else 1.2))
                for line in lines:
                    self._line(painter, line)
        except Exception as exc:
            warn("Lamps: %s" % exc)
        finally:
            painter.end()

    def _line(self, painter, points):
        if self.camera.kind == "perspective" and min(self.camera.depth(p) for p in points) <= 1e-6:
            return  # (behind the eye)
        flat = self.camera.project(points, self.width(), self.height())
        if abs(flat).max() < 1e6:
            painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in flat]))

    def remove(self):
        try:
            self.hide()
            self.setParent(None)
            self.deleteLater()
        except RuntimeError:
            pass
