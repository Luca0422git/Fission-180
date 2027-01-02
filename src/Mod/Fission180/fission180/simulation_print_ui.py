# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D-printed bodies in the window: the rows under the table of Study Materials (3D-printed, infill,
walls, top and bottom layers, which way the layers were stacked) and the layers drawn on the part.
The settings and the numbers are in simulation_print.py and simulation_print_core.py."""

import math

import FreeCAD as App
from PySide import QtCore, QtWidgets

from . import bodies, warn
from . import simulation_core as core
from . import simulation_print as printing
from . import simulation_print_core as print_core
from . import simulation_setup_core as core_setup
from .i18n import tr

AXES = (("X", [1.0, 0.0, 0.0]), ("Y", [0.0, 1.0, 0.0]), ("Z", [0.0, 0.0, 1.0]))
LAYERS = (0.62, 0.36, 0.12)  # the layers' outlines: brown
PLANES = 12  # outlines drawn on a body: which way the layers lie, not how many there are


class PrintRows:
    """The rows for the body chosen in the table. They hold every body's settings until OK (opts())."""

    def __init__(self, form, study, all_bodies, changed):
        from .simulation_dialogs import LengthSpin, _spin, design_units

        unit = design_units(study.Document)["length"]
        far = core_setup.unit_factor("length", unit) or 1.0  # mm per unit
        text = lambda mm: "%s %s" % (core.fmt(mm / far, 3), unit)  # noqa: E731

        first = form.rowCount()
        self.all = {b.Name: printing.options(study, b) for b in all_bodies}
        self._last = {}  # what a body had before 3D-printed was unticked
        self.name, self._changed, self._filling = None, changed, False
        self.on = QtWidgets.QCheckBox(tr("3D-printed (an estimate)"))
        self.on.setObjectName("Fission180SimPrinted")
        self.on.setToolTip(
            tr("The body is printed in layers with infill, not solid plastic: softer, lighter, and weaker "
            "between its layers. Worked out from published tests of other prints: an estimate")
        )
        form.addRow(self.on)
        self.infill = _spin(
            "Fission180SimPrintInfill", 0.0, 100.0, 20.0, 0, " %", 5.0,
            tr("The infill set in the slicer; 100 %: no hollow inside"),
        )  # fmt: skip
        form.addRow(tr("Infill"), self.infill)
        self.walls = _spin(
            "Fission180SimPrintWalls", 0, 100, 3, 0, tr(" walls", about="after a number in its field"), 1.0, tr("Walls (perimeters) round each layer")
        )
        self.width = LengthSpin(
            "Fission180SimPrintWidth", 0.05, 5.0, 0.45, unit, 0.05,
            tr("How wide one wall is (line width in the slicer; about {width} from the usual nozzle)", width=text(0.45)),
        )  # fmt: skip
        self._pair(form, tr("Walls"), self.walls, self.width)
        self.layers = _spin(
            "Fission180SimPrintLayers", 0, 1000, 5, 0, tr(" layers", about="after a number in its field"), 1.0,
            tr("Solid layers on top, and as many below"),
        )  # fmt: skip
        self.height = LengthSpin(
            "Fission180SimPrintHeight", 0.01, 5.0, 0.2, unit, 0.05, tr("Layer height in the slicer")
        )
        self._pair(form, tr("Top and Bottom"), self.layers, self.height)
        self.along = QtWidgets.QComboBox()
        self.along.setObjectName("Fission180SimPrintAlong")
        self.along.setToolTip(
            tr("Which way of the design was up on the printer. The brown outlines on the body show the "
            "layers: pulled apart across them, a print breaks first")
        )
        form.addRow(tr("Up on the Printer"), self.along)
        self._rows = (form, range(first, form.rowCount()))
        self.fields = (self.infill, self.walls, self.width, self.layers, self.height)
        self.on.toggled.connect(self._edited)
        self.along.currentIndexChanged.connect(self._edited)
        for box in self.fields:
            box.valueChanged.connect(self._edited)

    @staticmethod
    def _pair(form, label, first, second):
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(first)
        row.addWidget(second)
        holder = QtWidgets.QWidget()
        holder.setLayout(row)
        form.addRow(label, holder)

    def hide(self):
        """No rows for a study whose bodies are never printed."""
        form, rows = self._rows
        for k in rows:
            form.setRowVisible(k, False)

    def show(self, body):
        """The settings of this body in the rows."""
        self.name = body.Name
        opts = self.all.get(body.Name)
        shown = opts or self._last.get(body.Name) or print_core.options({})
        self._filling = True
        try:
            self.on.setChecked(opts is not None)
            for box, key in zip(self.fields, ("infill", "walls", "line_width", "layers", "layer_height")):
                (getattr(box, "set_mm", None) or box.setValue)(float(shown[key]))
                box.setEnabled(opts is not None)
            self.along.clear()
            at = None
            for k, (name, vector) in enumerate(AXES):
                self.along.addItem(name, vector)
                at = k if [abs(c) for c in shown["direction"]] == vector else at
            if at is None:  # (a slanted one, from the AI or a script: kept)
                words = ", ".join(core.fmt(c, 3) for c in shown["direction"])
                self.along.addItem("[%s]" % words, list(shown["direction"]))
                at = len(AXES)
            self.along.setCurrentIndex(at)
            self.along.setEnabled(opts is not None)
        finally:
            self._filling = False

    def _edited(self, *_args):
        if self._filling or self.name is None:
            return
        before = self.all.get(self.name)
        if not self.on.isChecked():
            self._last[self.name] = before
            self.all[self.name] = None
        elif before is None:  # (just ticked: as it was, else the usual settings)
            self.all[self.name] = self._last.get(self.name) or print_core.options({})
        else:
            self.all[self.name] = print_core.options(
                {
                    "infill": float(self.infill.value()),
                    "walls": int(self.walls.value()),
                    "line_width": self.width.mm(),
                    "layers": int(self.layers.value()),
                    "layer_height": self.height.mm(),
                    "direction": list(self.along.currentData()),
                }
            )
        for box in (*self.fields, self.along):
            box.setEnabled(self.on.isChecked())
        self._changed()

    def opts(self, body):
        return self.all.get(body.Name)


class TallLabel(QtWidgets.QLabel):
    """A wrapped text that is never cut off at the bottom (a form gives a label the height of its first
    text)."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # (not at once: the form is placing its rows now and would not hear of another height)
        QtCore.QTimer.singleShot(0, self._fit)

    def setText(self, text):
        super().setText(text)
        self._fit()

    def _fit(self):
        try:
            height = self.heightForWidth(self.width())
            if height > 0 and height != self.minimumHeight():
                self.setMinimumHeight(height)
                self.updateGeometry()
            form = self.parentWidget()
            rows = form.layout() if form is not None else None
            if rows is not None and form.width() > 0:  # (the task panel gave it too little for them all)
                rows.invalidate()
                form.setMinimumHeight(max(rows.totalHeightForWidth(form.width()), 0))
        except RuntimeError:
            pass  # (the dialog closed meanwhile)


def words(props):
    """Lines for the properties shown under the table, [] for a body that is not printed."""
    printed = props.get("printed")
    if not printed:
        return []
    return [
        tr("An estimate: about {percent} % of the body is solid walls and layers, the rest infill. The values "
        "above are its average along the layers; across them it has {across_stiff} times the stiffness and {across_strong} times "
        "the strength.", percent=round(100 * printed["share"]), across_stiff=print_core.ACROSS_STIFF, across_strong=printed["across"]),
        tr("Sources: {sources}.", sources=print_core.SOURCES),
    ]


# -- the layers on the part ------------------------------------------------------------------------
_OUTLINES = {}  # (shape, where it is, direction) -> [[points]]


def outlines(body, direction):
    """The outlines of some layers of a body: [[App.Vector]] in design coordinates."""
    from . import shape_id

    try:
        key = shape_id.of(body.Shape), str(bodies.global_box(body)), tuple(direction)
    except Exception:
        key = None
    if key is not None and key in _OUTLINES:
        return _OUTLINES[key]
    shape, up = bodies.global_shape(body, copy=False), App.Vector(*direction)
    low, high = reach(shape, up)
    out = []
    for k in range(PLANES):
        level = low + (high - low) * (k + 0.5) / PLANES
        for wire in shape.slice(up, level):
            for edge in wire.Edges:
                straight = edge.Curve.TypeId == "Part::GeomLine"
                out.append(edge.discretize(2 if straight else 24))
    if len(_OUTLINES) > 50:
        _OUTLINES.clear()
    if key is not None:
        _OUTLINES[key] = out
    return out


def reach(shape, up):
    """(lowest, highest) place of a shape along a direction, from its box turned that way."""
    box = shape.optimalBoundingBox(False) if max(abs(c) for c in up) > 1 - 1e-9 else shape.BoundBox
    middle, half = box.Center, (box.XLength / 2.0, box.YLength / 2.0, box.ZLength / 2.0)
    far = math.fsum(abs(c) * h for c, h in zip(up, half))
    points = [v.Point.dot(up) for v in shape.Vertexes]
    curved = any(f.Surface.TypeId != "Part::GeomPlane" for f in shape.Faces)
    if points and not curved:
        return min(points), max(points)
    return middle.dot(up) - far, middle.dot(up) + far


def draw(rows):
    """(Coin node, how many outlines) of printed bodies' layers, with an arrow for up on the printer.
    rows: [(body, settings)]."""
    from . import simulation_glyphs as glyphs

    coin = glyphs._coin()
    sep, count = coin.SoSeparator(), 0
    sep.setName("SimGlyph_layers")
    for body, opts in rows:
        try:
            lines = outlines(body, opts["direction"])
        except Exception as exc:
            warn("the layers of %s: %s" % (body.Label, exc))
            continue
        if not lines:
            continue
        sep.addChild(glyphs._material(LAYERS))
        style = coin.SoDrawStyle()
        style.lineWidth.setValue(2.0)
        sep.addChild(style)
        points = [tuple(p) for line in lines for p in line]
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), points)
        sep.addChild(coords)
        node = coin.SoLineSet()
        node.numVertices.setValues(0, len(lines), [len(line) for line in lines])
        sep.addChild(node)
        up = App.Vector(*opts["direction"])
        shape = bodies.global_shape(body, copy=False)
        top = reach(shape, up)[1]
        centre = shape.BoundBox.Center
        size = glyphs.size() or shape.BoundBox.DiagonalLength / 10.0
        tip = centre + up * (top - centre.dot(up) + size * 2.4)
        sep.addChild(glyphs._place(tip, up, glyphs._model("big_arrow")))
        count += len(lines)
    return sep, count
