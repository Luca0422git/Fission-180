# SPDX-License-Identifier: LGPL-2.1-or-later
"""Hole command (H) with Fusion's dialog.

Single Hole: click a face and the hole goes where you clicked; click elsewhere to move it,
drag its blue centre point, or type its X / Y position on the face. Click up to two
straight edges of the part to measure the hole from them, and type the distances (Fusion's
references), or a round edge: the hole goes to its centre and stays there. From Sketch: click the points and circles of a sketch, one hole at each.

Fields as in Fusion: Placement, Extents (Distance / To / All), Hole Type (Simple /
Counterbore / Countersink), Hole Tap Type (Simple / Clearance with Standard, Fastener Type,
Size and Fit (the fastener's head sizes the counterbore or countersink) / Tapped with ISO
metric or ANSI sizes, Modeled / Taper Tapped with NPT or BSPT pipe threads), Drill Point
(Flat / Angle) and the sizes. The blue arrow above the
hole sets its depth (drag it down to drill deeper), the one at its rim its diameter.
Problems are shown in the dialog, which then stays open. One undo step; double-click the
hole in the timeline to edit it.
"""

import math
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import bodies, commands, drag_guard, extrude_bodies, hole, hole_bodies, log, preview, taskui
from . import design_units
from . import ui_icon_path, warn
from . import hole_common as common
from . import hole_tables, piecewise, proposed_operation, rest_in_turns, turns
from . import thread_tables as tables
from .compat import QtCore, QtWidgets
from .taskui import ArrowDragger, BoxCarrier, DistanceField, Panel, ValueBoxes, on_top_root
from .modify_common import part_text
from .neon_scene_core import Live
from .i18n import known_text, tfmt, tjoin, tr, trn

PLACEMENT_LABELS = [(tr("Single Hole"), "single"), (tr("From Sketch (Multiple Holes)"), "sketch")]
EXTENT_LABELS = [(tr("Distance"), "distance"), (tr("To", about="extent type: up to an object"), "to"),
                 (tr("All", about="how far: through everything"), "all")]
HOLE_TYPE_LABELS = [
    (tr("Simple", about="kind of hole: plain, no counterbore, no thread"), "simple"),
    (tr("Counterbore"), "counterbore"),
    (tr("Countersink"), "countersink"),
]
TAP_TYPE_LABELS = [
    (tr("Simple", about="kind of hole: plain, no counterbore, no thread"), "simple"),
    (tr("Clearance", about="a hole that a screw goes through"), "clearance"),
    (tr("Tapped"), "tapped"),
    (tr("Taper Tapped"), "taper"),
]
DRILL_LABELS = [(tr("Flat"), "flat"), (tr("Angle"), "angle")]
FIT_LABELS = [
    (tr("Close", about="how tight a screw sits in its hole"), "close"),
    (tr("Normal", about="how tight a screw sits in its hole"), "normal"),
    (tr("Loose", about="how tight a screw sits in its hole"), "loose"),
]
DIRECTION_LABELS = [(tr("Right hand"), "right"), (tr("Left hand"), "left")]
BLUE = Live((0.30, 0.62, 0.95), "arrow")
BLUE_ACTIVE = Live((0.55, 0.80, 1.0), "arrow_hot")  # the disc while dragged
LINE_TYPES = ("Part::GeomLine", "Part::GeomLineSegment")
ROUND_TYPES = ("Part::GeomCircle",)
MIN_DIAMETER = 0.1  # mm: the diameter arrow stops here
TO_WAITING = tr("Click the face or plane the hole goes to (in the 3D view or the browser).")
MISSES = tr("The hole misses the part. Drag it (or type X / Y) back onto a face of the part.")
# More modeled threads than this in one Hole step: the dialog's preview shows the drilled
# holes, and the threads are cut once, by OK.
LIGHT_THREADS = 1


class PointDragger(BoxCarrier):
    """Fusion's centre point: a blue dot you drag over the face. It moves in the plane of
    `placement` (global; the hole's sketch) and reports (x, y) in that plane. Watched with a
    Qt timer like taskui.ArrowDragger (Coin's dragger callbacks crashed FreeCAD).

    A BoxCarrier without a box: its poll keeps it among the live handles, so a press on the
    dot starts its drag and never a selection box (selection_ui._handle_under). It used to
    get that only by luck, from the depth arrow drawn next to it (the old arrow reached down
    to the dot); with the small arrows a drag on the dot drew a box and picked edges."""

    POLL_MS = 30

    def __init__(self, placement, xy, radius, on_drag=None, on_release=None):
        from pivy import coin

        self.view = Gui.ActiveDocument.ActiveView
        place = coin.SoTransform()
        base = placement.Base
        place.translation.setValue(base.x, base.y, base.z)
        place.rotation.setValue(*placement.Rotation.Q)
        self.root = on_top_root(coin, place)  # over the part and grabbable through it
        self.dragger = coin.SoTranslate2Dragger()
        self.dragger.setPart("translator", self._disc(coin, radius, BLUE))
        self.dragger.setPart("translatorActive", self._disc(coin, radius, BLUE_ACTIVE))
        for part in ("feedback", "feedbackActive", "xAxisFeedback", "yAxisFeedback"):
            try:
                self.dragger.setPart(part, coin.SoSeparator())
            except Exception:
                pass
        self.root.addChild(self.dragger)
        self.radius = radius
        self.placement = placement
        self.set_xy(xy)
        self.on_drag = on_drag
        self.on_release = on_release
        self._was_active = False
        self.view.getSceneGraph().addChild(self.root)
        self._timer = QtCore.QTimer()
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._timer.start()
        self._move_poll = taskui.poll_on_move(self._poll)  # dragged: polled on every mouse move

    @staticmethod
    def _disc(coin, radius, color):
        sep = coin.SoSeparator()
        material = coin.SoMaterial()
        material.diffuseColor.setValue(*color)
        material.emissiveColor.setValue(color[0] * 0.5, color[1] * 0.5, color[2] * 0.5)
        sep.addChild(material)
        hints = coin.SoShapeHints()
        hints.vertexOrdering = coin.SoShapeHints.COUNTERCLOCKWISE
        hints.shapeType = coin.SoShapeHints.UNKNOWN_SHAPE_TYPE
        sep.addChild(hints)
        lift = coin.SoTranslation()
        lift.translation.setValue(0, 0, radius * 0.05)
        sep.addChild(lift)
        steps = 24
        points = [(0.0, 0.0, 0.0)]
        for i in range(steps + 1):
            a = 2.0 * math.pi * i / steps
            points.append((radius * math.cos(a), radius * math.sin(a), 0.0))
        index = []
        for i in range(1, steps + 1):
            index += [0, i, i + 1, -1]
        coords = coin.SoCoordinate3()
        coords.point.setValues(0, len(points), points)
        faces = coin.SoIndexedFaceSet()
        faces.coordIndex.setValues(0, len(index), index)
        sep.addChild(coords)
        sep.addChild(faces)
        return sep

    def xy(self):
        t = self.dragger.translation.getValue()
        return float(t[0]), float(t[1])

    def point(self):
        """Where the dot is now (global)."""
        x, y = self.xy()
        return self.placement.multVec(App.Vector(x, y, 0))

    def set_xy(self, xy):
        self.dragger.translation.setValue(float(xy[0]), float(xy[1]), 0.0)
        self._last = self.xy()

    def dragging(self):
        return common.is_dragging(self)

    def box_geometry(self):
        """The dot (taskui.BoxCarrier): where a press takes it."""
        point = self.point()
        return point, point, point, self.radius

    def box_active(self):
        return self.dragging()

    def _poll(self):
        try:
            active = drag_guard.guard_coin_dragger(self.dragger, self.root, self.view)
            value = self.xy()
            if abs(value[0] - self._last[0]) + abs(value[1] - self._last[1]) > 1e-9:
                self._last = value
                if self.on_drag:
                    self.on_drag(value)
            if self._was_active and not active and self.on_release:
                self.on_release(value)
            self._was_active = active
            self.follow_box()  # a live handle (no value box)
        except Exception as exc:
            warn("hole centre drag: %s" % exc)

    def remove(self):
        try:
            self._timer.stop()
        except Exception:
            pass
        taskui.drop_poll_on_move(self)
        drag_guard.before_remove(self.dragger, self.root, self.view)
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass
        self.drop_box()


def _face_centre(face):
    """A point on the face near its middle (a face selected before H has no clicked point)."""
    point = face.CenterOfMass
    try:
        u, v = face.Surface.parameter(point)
        on = face.valueAt(u, v)
        if face.isInside(on, 1e-6, True):
            return on
    except Exception:
        pass
    u0, u1, v0, v1 = face.ParameterRange
    return face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)


# FreeCAD's failure texts, said the way a Fusion user needs them.
PLAIN = (
    (
        "Hole cut depth must be less than hole depth",  # no-tr
        tr("The counterbore is as deep as the hole or deeper. Make the hole deeper or the "
        "counterbore shallower."),
    ),
    (
        "Hole cut diameter too small",  # no-tr
        tr("The counterbore or countersink must be wider than the hole."),
    ),
    (
        "Invalid countersink",  # no-tr
        tr("This countersink does not fit the hole: make it wider or the hole deeper."),
    ),
    (
        "Diameter too small",  # no-tr
        tr("The diameter is too small."),
    ),
    (
        "Could not revolve sketch",  # no-tr
        tr("The hole narrows to nothing before its end. Make it shallower or pick a bigger size."),
    ),
    (
        "Invalid hole depth",  # no-tr
        tr("The depth must be more than 0."),
    ),
    (
        "Invalid drill point",  # no-tr
        tr("The drill point does not fit this hole."),
    ),
    (
        "multiple solids",  # no-tr
        tr("This hole would cut the part into separate pieces. Make it shallower or move it."),
    ),
    (
        "not a solid",  # no-tr
        tr("Nothing is left of the part here."),
    ),
    (
        "Thread could not be built",  # no-tr
        tr("This thread cannot be modeled here. Untick Modeled."),
    ),
    (
        "Boolean operation failed",  # no-tr
        tr("The hole cannot be cut here. Move it or make it smaller."),
    ),
)


def plain(text):
    for needle, said in PLAIN:
        if needle.lower() in (text or "").lower():
            return said
    return known_text(text)


def _is_solid_feature(obj):
    try:
        return (
            obj.isDerivedFrom("Part::Feature")
            and not obj.isDerivedFrom(hole.SKETCH_TYPE)
            and obj.TypeId not in hole.PLANE_TYPES
            and not obj.Shape.isNull()
            and bool(obj.Shape.Solids)
        )
    except Exception:
        return False


# The thread of a hole is remembered for each kind of units apart, as the Thread tool does
# (thread_ui.ThreadPanel.remembered_standard): "iso" / "ansi" design -> the thread type,
# size, designation and class of the last hole made in a design of those units.
_THREAD_KEYS = ("standard", "size", "designation", "thread_class")
_THREAD_OF_UNITS = {}


def _design_standard(doc):
    """ "ansi" for a design in inches or feet, else "iso" (thread_ui.design_standard)."""
    from . import design_units

    try:
        return "ansi" if design_units.design_is_inch(doc) else "iso"
    except Exception:
        return "iso"


def _thread_start(doc):
    """The thread type a new hole starts with: the one of the last hole made in a design of
    these units, else Unified in an inch design and ISO metric otherwise (Fusion follows the
    design's units; the book's Pizza Cutter is an inch design and its first tapped hole came
    up as "ISO Metric profile", M6x1). A first Unified hole starts at 1/4-20 UNC, as a
    first metric one starts at M6x1 (hole.DEFAULTS)."""
    units = _design_standard(doc)
    kept = _THREAD_OF_UNITS.get(units)
    if kept:
        return dict(kept)
    if units == "ansi":
        return {
            "standard": "ansi",
            "size": "1/4",
            "designation": "1/4-20 UNC",
            "thread_class": tables.default_class("ansi", True),
        }
    # (a millimetre design after an inch one starts metric again, not with the last hole's
    # Unified thread)
    return {k: hole.DEFAULTS[k] for k in _THREAD_KEYS}


LENGTHS = ("depth", "diameter", "cbore_diameter", "cbore_depth", "csink_diameter", "tap_depth")


MANY_BODIES = 20  # in a design with more the dialog does not wait for the other bodies in the hole's way


class HolePanel(proposed_operation.PreviewInTurns, Panel):
    title = tr("Hole")
    icon = "hole"
    last = None
    remembered = {}  # Fusion starts a hole with the settings of the last one

    def __init__(self, doc, feature=None, selection=None):
        super().__init__(doc, tr("Hole") if feature is None else tr("Edit Hole"))
        HolePanel.last = self
        self.escape = preview.EscapeCancels(self)
        # Ctrl+Z cancels the hole being made, Ctrl+S/N/O finish it first, closing the design
        # drops the dialog; Enter over the 3D view is OK (the same rules as every dialog).
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        self.formula_error = ""  # a formula typed in a field that is no value
        self._others_wait = False  # the preview shows the hole in its own body, the others are not looked at yet ...
        self._pieces = iter(())  # ... or are, piece by piece (_next_piece)
        self._alone = False  # the hole is computed for the value typed last, and nothing else is yet (_hole_first)
        self._told = False  # the pieces are done: the next preview is what follows them
        self._asked = False  # which other bodies the hole meets is asked for this preview, and its steps in them are there
        self._placed = False  # a face was clicked, and no preview shows the hole there yet
        self.place_formulas = {}  # formulas of the hole's place (hole.POSITION_FORMULAS)
        self.target = feature
        self.editing = feature is not None
        self.body = hole.owner_body(feature) if feature is not None else commands.find_body()
        self.base = feature.BaseFeature if feature is not None else self._tip()
        self.options = dict(hole.DEFAULTS)
        self.first_diameter = None
        if feature is None:
            self.options = design_units.start_values(
                hole.DEFAULTS, LENGTHS, doc, HolePanel.remembered
            )
            first = design_units.start_values(hole.DEFAULTS, LENGTHS, doc, {})
            self.first_diameter = first["diameter"]  # (nobody's choice: _tap_type_changed)
            self.options.update(_thread_start(doc))
            self.options["placement"] = "single"
            self.options["flip"] = False
            self.options["user_flip"] = False
            self.options["to"] = None
        self.error = ""
        self.dirty = False
        self._quiet = False
        self.active = "face"
        self.sketch = None  # From Sketch: the sketch and its picked points
        self.subs = []
        self.draggers = {}
        self.dragger = None  # the depth arrow (tests)
        # The value boxes next to the depth and diameter arrows; a number typed over the
        # view goes to the arrow used last, else to the depth.
        self.value_boxes = ValueBoxes(self, default="depth")
        self.observer = None
        self.gate = None
        self.depth_base = None
        if feature is not None:
            # A step clicked in the timeline (or a sketch row in the browser) stays selected
            # as a whole object; FreeCAD then took the first click on its edges as a click
            # on something already selected and picked nothing. The dialog starts clean.
            try:
                Gui.Selection.clearSelection()
            except Exception:
                pass
            try:
                self.options.update(hole.read(feature))
                self.place_formulas = hole.position_formulas(feature)
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
            if self.options["placement"] == "sketch":
                self.sketch, self.subs = hole.picked_targets(feature)
                self.active = "points"
                self._show_sketch()
        # Our own copy: the formulas typed in this dialog only.
        self.options["expressions"] = dict(self.options.get("expressions") or {})
        self._build_form()
        self._show_options()
        self.show_formulas()
        self._watch()
        if feature is not None:
            self.activate(self.active)
            self._refresh_fields()
            self._make_draggers()
            self.bodies_row.measure()
            self.bodies_row.look()
        else:
            self._start(selection)

    def _show_sketch(self):
        """Editing a From Sketch hole: its (hidden) sketch shows while the dialog is open, so
        its points can be clicked, like in Fusion."""
        self._shown_sketch = None
        try:
            vobj = self.sketch.ViewObject if self.sketch is not None else None
            if vobj is not None and not vobj.Visibility:
                vobj.Visibility = True
                self._shown_sketch = self.sketch
        except Exception:
            self._shown_sketch = None

    def _hide_shown_sketch(self):
        sketch = getattr(self, "_shown_sketch", None)
        self._shown_sketch = None
        try:
            if common.alive(sketch) and sketch.ViewObject is not None:
                sketch.ViewObject.Visibility = False
        except Exception:
            pass

    # -- form -----------------------------------------------------------------------------
    def _build_form(self):
        form = self.layout
        self.what = QtWidgets.QLabel("")
        self.what.setWordWrap(True)
        form.addRow(self.what)
        self.placement = common.combo(PLACEMENT_LABELS, self.options["placement"])
        form.addRow(tr("Placement"), self.placement)
        self.fields = {
            "face": common.SelectionField(self, "face", tr("Select a face")),
            "points": common.SelectionField(self, "points", tr("Select sketch points")),
            "reference": common.SelectionField(self, "reference", tr("Select edges (optional)")),
            "to": common.SelectionField(self, "to", tr("Select a face or plane")),
            "bodies": common.SelectionField(self, "bodies", tr("Select bodies")),
        }
        self.face_label = QtWidgets.QLabel(tr("Face / Point"))
        form.addRow(self.face_label, self.fields["face"].widget)
        self.points_label = QtWidgets.QLabel(tr("Sketch Points"))
        form.addRow(self.points_label, self.fields["points"].widget)
        self.reference_label = QtWidgets.QLabel(tr("Reference"))
        form.addRow(self.reference_label, self.fields["reference"].widget)
        self.ref_fields = []
        self.ref_labels = []
        for i in range(2):
            field = DistanceField(0.0, on_change=lambda v, i=i: self._ref_typed(i, v))
            label = QtWidgets.QLabel(tr("Distance 1") if i == 0 else tr("Distance 2"))
            form.addRow(label, field.widget)
            self.ref_fields.append(field)
            self.ref_labels.append(label)
        self.pos_x = DistanceField(0.0, on_change=lambda v: self._position_typed())
        self.pos_x_label = QtWidgets.QLabel("X")
        self.pos_x.widget.setToolTip(tr("Where the hole is on the face, from the body's origin"))
        form.addRow(self.pos_x_label, self.pos_x.widget)
        self.pos_y = DistanceField(0.0, on_change=lambda v: self._position_typed())
        self.pos_y_label = QtWidgets.QLabel("Y")
        self.pos_y.widget.setToolTip(tr("Where the hole is on the face, from the body's origin"))
        form.addRow(self.pos_y_label, self.pos_y.widget)
        self.extent = common.combo(EXTENT_LABELS, self.options["extent"])
        form.addRow(tr("Extents"), self.extent)
        self.to_label = QtWidgets.QLabel(tr("To Object"))
        form.addRow(self.to_label, self.fields["to"].widget)
        self.flip = QtWidgets.QCheckBox(tr("Flip"))
        self.flip.setToolTip(tr("Drill the other way"))
        self.flip_label = QtWidgets.QLabel(tr("Direction"))
        form.addRow(self.flip_label, self.flip)
        self.bodies_row = hole_bodies.make_row(self, form, self.fields["bodies"])
        if self.editing:
            self.bodies_row.read(extrude_bodies.stored_bodies(self.target), self.target)
        self.bodies_row.look()  # (none met yet: not shown)
        self.hole_type = common.combo(HOLE_TYPE_LABELS, self.options["hole_type"])
        form.addRow(tr("Hole Type"), self.hole_type)
        self.tap_type = common.combo(TAP_TYPE_LABELS, self.options["tap_type"])
        form.addRow(tr("Hole Tap Type"), self.tap_type)
        self.drill_point = common.combo(DRILL_LABELS, self.options["drill_point"])
        form.addRow(tr("Drill Point"), self.drill_point)
        self.standard = common.combo([(label, key) for key, label in tables.STANDARDS])
        self.standard_label = QtWidgets.QLabel(tr("Thread Type"))
        form.addRow(self.standard_label, self.standard)
        # Clearance: the fastener the hole is for (its head sizes a counterbore/countersink)
        self.fastener = QtWidgets.QComboBox()
        self.fastener.setToolTip(
            tr("The screw or bolt this hole is for: a counterbore or countersink takes its "
            "head's size")
        )
        self.fastener_label = QtWidgets.QLabel(tr("Fastener Type"))
        form.addRow(self.fastener_label, self.fastener)
        # Taper Tapped: a pipe thread (NPT / BSPT) and its size
        self.taper_kind = common.combo(
            [(label, key) for key, label in hole_tables.TAPER_KINDS], self.options["taper_kind"]
        )
        self.taper_kind_label = QtWidgets.QLabel(tr("Thread Type"))
        form.addRow(self.taper_kind_label, self.taper_kind)
        self.taper_size = QtWidgets.QComboBox()
        self.taper_size_label = QtWidgets.QLabel(tr("Size", about="of a standard part or a thread: M3, M4"))
        form.addRow(self.taper_size_label, self.taper_size)
        self.size = QtWidgets.QComboBox()
        self.size_label = QtWidgets.QLabel(tr("Size", about="of a standard part or a thread: M3, M4"))
        form.addRow(self.size_label, self.size)
        self.designation = QtWidgets.QComboBox()
        self.designation_label = QtWidgets.QLabel(tr("Designation"))
        form.addRow(self.designation_label, self.designation)
        self.fit = common.combo(FIT_LABELS, self.options["fit"])
        self.fit_label = QtWidgets.QLabel(tr("Fit", about="fit of a hole and a shaft"))
        form.addRow(self.fit_label, self.fit)
        self.thread_class = QtWidgets.QComboBox()
        self.class_label = QtWidgets.QLabel(tr("Class", about="tolerance class, like H7"))
        form.addRow(self.class_label, self.thread_class)
        self.direction = common.combo(DIRECTION_LABELS, self.options["direction"])
        self.direction_label = QtWidgets.QLabel(tr("Direction"))
        form.addRow(self.direction_label, self.direction)
        self.modeled = QtWidgets.QCheckBox(tr("Modeled"))
        self.modeled.setToolTip(tr("Cut the real thread (slower); off: the thread is recorded only"))
        form.addRow("", self.modeled)
        self.full_tap = QtWidgets.QCheckBox(tr("Full Tap Depth"))
        form.addRow("", self.full_tap)
        self.tap_depth = DistanceField(self.options["tap_depth"], on_change=self._typed)
        self.tap_depth_label = QtWidgets.QLabel(tr("Tap Depth"))
        form.addRow(self.tap_depth_label, self.tap_depth.widget)
        self.sizes_label = QtWidgets.QLabel(tr("<b>Hole</b>"))
        form.addRow(self.sizes_label)
        self.diameter = DistanceField(self.options["diameter"], on_change=self._diameter_typed)
        form.addRow(tr("Diameter"), self.diameter.widget)
        self.depth = DistanceField(self.options["depth"], on_change=self._depth_typed)
        self.depth_label = QtWidgets.QLabel(tr("Depth"))
        form.addRow(self.depth_label, self.depth.widget)
        self.cbore_diameter = DistanceField(self.options["cbore_diameter"], on_change=self._typed)
        self.cbore_diameter_label = QtWidgets.QLabel(tr("Counterbore Diameter"))
        form.addRow(self.cbore_diameter_label, self.cbore_diameter.widget)
        self.cbore_depth = DistanceField(self.options["cbore_depth"], on_change=self._typed)
        self.cbore_depth_label = QtWidgets.QLabel(tr("Counterbore Depth"))
        form.addRow(self.cbore_depth_label, self.cbore_depth.widget)
        self.csink_diameter = DistanceField(self.options["csink_diameter"], on_change=self._typed)
        self.csink_diameter_label = QtWidgets.QLabel(tr("Countersink Diameter"))
        form.addRow(self.csink_diameter_label, self.csink_diameter.widget)
        self.csink_angle = DistanceField(
            self.options["csink_angle"], unit="deg", on_change=self._typed
        )
        self.csink_angle_label = QtWidgets.QLabel(tr("Countersink Angle"))
        form.addRow(self.csink_angle_label, self.csink_angle.widget)
        self.drill_angle = DistanceField(
            self.options["drill_angle"], unit="deg", on_change=self._typed
        )
        self.drill_angle_label = QtWidgets.QLabel(tr("Tip Angle"))
        form.addRow(self.drill_angle_label, self.drill_angle.widget)
        self.formulas = QtWidgets.QLabel("")  # values that follow a parameter
        self.formulas.setWordWrap(True)
        self.formulas.setStyleSheet("color: #b8c7d9;")
        form.addRow(self.formulas)
        self.finish_layout()
        # Fusion takes a parameter or a formula in every value field.
        self.value_fields = {
            "depth": self.depth,
            "diameter": self.diameter,
            "cbore_diameter": self.cbore_diameter,
            "cbore_depth": self.cbore_depth,
            "csink_diameter": self.csink_diameter,
            "csink_angle": self.csink_angle,
            "drill_angle": self.drill_angle,
            "tap_depth": self.tap_depth,
        }
        self.place_fields = {
            "ref0": self.ref_fields[0],
            "ref1": self.ref_fields[1],
            "pos_x": self.pos_x,
            "pos_y": self.pos_y,
        }
        boxes = dict(self.value_fields, **self.place_fields)
        self.formula_inputs = [
            preview.FormulaInput(self, key, field) for key, field in boxes.items()
        ]
        for key, field in boxes.items():
            edit = field.widget.findChild(QtWidgets.QLineEdit)
            if edit is not None:
                edit.textEdited.connect(lambda text, key=key: self._text_edited(key, text))
        for box in (
            self.extent,
            self.drill_point,
            self.fit,
            self.thread_class,
            self.direction,
            self.taper_size,
        ):
            box.currentIndexChanged.connect(self._typed)
        self.hole_type.currentIndexChanged.connect(self._hole_type_changed)
        self.fastener.currentIndexChanged.connect(self._fastener_changed)
        self.taper_kind.currentIndexChanged.connect(self._taper_kind_changed)
        self.placement.currentIndexChanged.connect(self._placement_changed)
        self.tap_type.currentIndexChanged.connect(self._tap_type_changed)
        self.standard.currentIndexChanged.connect(self._standard_changed)
        self.size.currentIndexChanged.connect(self._size_changed)
        self.designation.currentIndexChanged.connect(self._typed)
        for box in (self.modeled, self.full_tap):
            box.toggled.connect(self._typed)
        self.flip.toggled.connect(self._flipped)

    def _show_options(self):
        """Put self.options into the widgets (without reacting)."""
        o = self.options
        self._quiet = True
        try:
            common.set_combo(self.placement, o["placement"])
            common.set_combo(self.extent, o["extent"])
            common.set_combo(self.hole_type, o["hole_type"])
            common.set_combo(self.tap_type, o["tap_type"])
            common.set_combo(self.standard, o["standard"])
            self._fill_fasteners(o["standard"], o["hole_type"], o.get("fastener"))
            self._fill_sizes(o["standard"], o["size"], o["designation"])
            common.set_combo(self.taper_kind, o["taper_kind"])
            self._fill_taper_sizes(o["taper_kind"], o["taper_size"])
            common.set_combo(self.fit, o["fit"])
            common.set_combo(self.direction, o["direction"])
            common.set_combo(self.drill_point, o["drill_point"])
            self.flip.setChecked(bool(o["flip"]))
            self.modeled.setChecked(bool(o["modeled"]))
            self.full_tap.setChecked(bool(o["full_tap"]))
            self.tap_depth.set_value(o["tap_depth"])
            self.diameter.set_value(o["diameter"])
            self.depth.set_value(o["depth"])
            self.cbore_diameter.set_value(o["cbore_diameter"])
            self.cbore_depth.set_value(o["cbore_depth"])
            self.csink_diameter.set_value(o["csink_diameter"])
            self.csink_angle.set_value(o["csink_angle"])
            self.drill_angle.set_value(o["drill_angle"])
            self.fields["to"].set_text(_ref_text(o.get("to")))
        finally:
            self._quiet = False
        self._update_visibility()

    def _fill_fasteners(self, standard, hole_type, wanted):
        found = hole_tables.fasteners(standard, hole_type)
        current = wanted if any(f.key == wanted for f in found) else None
        common.fill_combo(self.fastener, [(f.label, f.key) for f in found], current)

    def _fill_taper_sizes(self, kind, size):
        sizes = hole_tables.taper_sizes(kind)
        labels = [(hole_tables.taper_thread(kind, s).label, s) for s in sizes]
        common.fill_combo(self.taper_size, labels, size if size in sizes else "1/8")

    def _clearance_sizes(self, standard):
        """The sizes a clearance hole offers: those of the fastener when its head sizes a
        counterbore or countersink (Fusion lists the fastener's sizes), else every size."""
        sizes = tables.sizes(standard)
        if self.tap_type.currentData() != "clearance":
            return sizes
        if self.hole_type.currentData() == "simple":
            return sizes
        found = hole_tables.fastener(standard, self.fastener.currentData() or "")
        if found is None:
            return sizes
        mine = [s for s in sizes if s in found.heads]
        return mine or sizes

    def _fill_sizes(self, standard, size, designation):
        sizes = self._clearance_sizes(standard)
        if size not in sizes:
            size = "6" if standard == "iso" and "6" in sizes else sizes[0] if sizes else ""
            if standard == "ansi" and "1/4" in sizes:
                size = "1/4"
        common.fill_combo(self.size, [(s, s) for s in sizes], size)
        found = tables.designations(standard, self.size.currentData())
        common.fill_combo(self.designation, [(d.label, d.label) for d in found], designation)
        wanted = self.options.get("thread_class")
        if wanted not in tables.classes(standard, True):
            wanted = tables.default_class(standard, True)
        common.fill_combo(
            self.thread_class, [(c, c) for c in tables.classes(standard, True)], wanted
        )

    def _update_visibility(self):
        placement = self.placement.currentData()
        extent = self.extent.currentData()
        kind = self.hole_type.currentData()
        tap = self.tap_type.currentData()
        single = placement == "single"
        threaded = tap in ("clearance", "tapped")
        taper = tap == "taper"
        refs = hole.references(self.target) if self.target is not None and single else []
        held = self.target is not None and single and hole.concentric(self.target) is not None
        # X / Y move the point in the face's plane: only for a hole on a flat face.
        placed = not held and self.target is not None and single and hole.on_flat_face(self.target)
        # Through all: the hole has no bottom, so no drill point angle.
        angled = self.drill_point.currentData() == "angle" and extent != "all"
        for widget, show in (
            (self.fields["face"].widget, single),
            (self.face_label, single),
            (self.fields["points"].widget, not single),
            (self.points_label, not single),
            (self.fields["reference"].widget, single),
            (self.reference_label, single),
            (self.pos_x.widget, placed and not refs),
            (self.pos_x_label, placed and not refs),
            (self.pos_y.widget, placed and not refs),
            (self.pos_y_label, placed and not refs),
            (self.fields["to"].widget, extent == "to"),
            (self.to_label, extent == "to"),
            (self.flip, not single),
            (self.flip_label, not single),
            (self.standard, threaded),
            (self.standard_label, threaded),
            (self.fastener, tap == "clearance"),
            (self.fastener_label, tap == "clearance"),
            (self.taper_kind, taper),
            (self.taper_kind_label, taper),
            (self.taper_size, taper),
            (self.taper_size_label, taper),
            (self.size, threaded),
            (self.size_label, threaded),
            (self.designation, tap == "tapped"),
            (self.designation_label, tap == "tapped"),
            (self.fit, tap == "clearance"),
            (self.fit_label, tap == "clearance"),
            (self.thread_class, tap == "tapped"),
            (self.class_label, tap == "tapped"),
            (self.direction, tap == "tapped"),
            (self.direction_label, tap == "tapped"),
            (self.modeled, tap in ("tapped", "taper")),
            (self.full_tap, tap == "tapped"),
            (self.tap_depth.widget, tap == "tapped" and not self.full_tap.isChecked()),
            (self.tap_depth_label, tap == "tapped" and not self.full_tap.isChecked()),
            (self.depth.widget, extent != "all"),
            (self.depth_label, extent != "all"),
            (self.cbore_diameter.widget, kind == "counterbore"),
            (self.cbore_diameter_label, kind == "counterbore"),
            (self.cbore_depth.widget, kind == "counterbore"),
            (self.cbore_depth_label, kind == "counterbore"),
            (self.csink_diameter.widget, kind == "countersink"),
            (self.csink_diameter_label, kind == "countersink"),
            (self.csink_angle.widget, kind == "countersink"),
            (self.csink_angle_label, kind == "countersink"),
            (self.drill_angle.widget, angled),
            (self.drill_angle_label, angled),
        ):
            widget.setVisible(show)
        self.standard_label.setText(tr("Standard", about="a norm, like ISO or ASME") if tap == "clearance" else tr("Thread Type"))
        for i in range(2):
            self.ref_fields[i].widget.setVisible(i < len(refs))
            self.ref_labels[i].setVisible(i < len(refs))
        # Clearance and tapped holes take their diameter from the standard.
        self.diameter.widget.setEnabled(tap == "simple")
        self.diameter.widget.setToolTip(
            "" if tap == "simple" else self._set_by_thread(tap)
        )
        # "To" measures the depth itself.
        self.depth.widget.setEnabled(extent == "distance")

    @staticmethod
    def _set_by_thread(tap):
        if tap == "taper":
            return tr("Set by the thread size (pipe thread's minor diameter at the opening)")
        if tap == "clearance":
            return tr("Set by the thread size (clearance hole)")
        return tr("Set by the thread size (tap drill)")

    def _collect(self):
        o = self.options
        o["placement"] = self.placement.currentData()
        o["extent"] = self.extent.currentData()
        o["hole_type"] = self.hole_type.currentData()
        o["tap_type"] = self.tap_type.currentData()
        o["standard"] = self.standard.currentData()
        o["size"] = self.size.currentData() or o["size"]
        designations = tables.designations(o["standard"], o["size"])
        o["designation"] = self.designation.currentData() or o["designation"]
        if o["tap_type"] == "clearance" and designations:
            o["designation"] = designations[0].label  # a clearance hole is per size
        o["fit"] = self.fit.currentData()
        o["fastener"] = self.fastener.currentData() or ""
        o["taper_kind"] = self.taper_kind.currentData() or o["taper_kind"]
        o["taper_size"] = self.taper_size.currentData() or o["taper_size"]
        o["thread_class"] = self.thread_class.currentData() or o["thread_class"]
        o["direction"] = self.direction.currentData()
        o["modeled"] = self.modeled.isChecked()
        o["full_tap"] = self.full_tap.isChecked()
        o["tap_depth"] = self.tap_depth.value()
        o["drill_point"] = self.drill_point.currentData()
        o["diameter"] = self.diameter.value()
        o["depth"] = self.depth.value()
        o["cbore_diameter"] = self.cbore_diameter.value()
        o["cbore_depth"] = self.cbore_depth.value()
        o["csink_diameter"] = self.csink_diameter.value()
        o["csink_angle"] = self.csink_angle.value()
        o["drill_angle"] = self.drill_angle.value()
        o["flip"] = self.flip.isChecked()

    # -- what can be picked -----------------------------------------------------------------
    def allow(self, obj, name):
        """The selection gate: what lights up under the mouse while the dialog is open."""
        if self.active == "bodies" and obj.isDerivedFrom(hole.SKETCH_TYPE):
            return False
        if obj.isDerivedFrom(hole.SKETCH_TYPE):
            if hole.is_helper(obj):
                return False
            if self.active == "to":
                return False
            if not name:
                return True  # a sketch picked in the browser: all its points and circles
            if name.startswith("Vertex"):
                return True
            if name.startswith("Edge"):
                return hole.pick_target(obj, name) is not None
            return False
        if self.active == "bodies":
            return _is_solid_feature(obj)
        if obj.TypeId in hole.PLANE_TYPES:
            return self.active == "to"
        if not name or not _is_solid_feature(obj):
            return False
        if name.startswith("Face"):
            # From Sketch takes sketch points only (a face under a point must not win).
            return self.placement.currentData() == "single" or self.active == "to"
        if name.startswith("Edge"):
            if self.active == "to" or self.placement.currentData() != "single":
                return False
            try:
                # a straight edge to measure from, a round one to be concentric with
                return obj.Shape.getElement(name).Curve.TypeId in LINE_TYPES + ROUND_TYPES
            except Exception:
                return False
        return False

    # -- selection boxes -------------------------------------------------------------------
    def activate(self, name):
        self.active = name
        for key, field in self.fields.items():
            field.set_active(key == name)
        self.bodies_row.look()

    def clear_field(self, name):
        if name == "bodies":
            self.bodies_row.none_but_home()
            self._changed()
        if name == "reference":
            if self.target is not None and hole.placement_of(self.target) == "single":
                self._set_references([])
        elif name == "to":
            self.options["to"] = None
            self.fields["to"].set_text("")
            self._changed()
        elif name == "points":
            self.subs = []
            if self.target is not None and not self.editing:
                self._drop_target()
            elif self.target is not None:
                self.message.setText(tr("Pick at least one point or circle."))
            self._refresh_fields()
        elif name == "face":
            if self.target is not None and not self.editing:
                self._drop_target()
            self._refresh_fields()
        self.activate(name)

    def _refresh_fields(self):
        target = self.target
        single = self.placement.currentData() == "single"
        if single:
            spot = hole.placed_face(target) if target is not None else None
            self.fields["face"].set_text(_ref_text(spot) if spot else "")
            refs = hole.references(target) if target is not None else []
            round_edge = hole.concentric(target) if target is not None else None
            self.fields["reference"].set_text(
                tr("Concentric") if round_edge else tr("{count} edge(s)", count=len(refs)) if refs else ""
            )
            xy = hole.hole_xy(target) if target is not None else None
            self._quiet = True
            try:
                rows = [(self.ref_fields[i], distance) for i, (_ref, distance) in enumerate(refs[:2])]
                if xy is not None:
                    rows += [(self.pos_x, round(xy[0], 6)), (self.pos_y, round(xy[1], 6))]
                for field, value in rows:
                    # (not over somebody's typing: the preview of "12." came in the middle of 12.75, and the hole
                    # went to 12; the night runs, 2026-12-31)
                    if not field.being_typed():
                        field.set_value(value)
            finally:
                self._quiet = False
        else:
            count = len(hole.centres(target)) if target is not None else 0
            self.fields["points"].set_text(tr("{count} point(s)", count=count) if count else "")
        if single:
            text = (
                tr("Click a face to place the hole (click again to move it, or drag the blue "
                "dot). Click straight edges to measure from, or a round edge to centre it there.")
            )
        else:
            text = (
                tr("Click points and circles of a sketch: a hole at each. Click one again to drop it.")
            )
        if self.target is None and self.base is None and not common.has_solid(self.doc):
            text = commands.solid_words(tr("Make a solid first (Create Sketch, then Extrude)."))
        elif self.extent.currentData() == "to" and not self.options.get("to"):
            text = TO_WAITING  # what the dialog waits for, not a problem
        elif single and hole.on_freeform_face(target):
            text = text + "\n" + hole.FREEFORM_NOTE
        self.what.setText(text)
        self._update_visibility()

    # -- starting ------------------------------------------------------------------------
    def _tip(self):
        body = self.body
        if body is None:
            return None
        tip = body.Tip
        if tip is None or tip.Shape.isNull() or not tip.Shape.Solids:
            return None
        return tip

    def _start(self, selection=None):
        self.activate("face")
        found = list(selection) if selection is not None else common.picks(self.doc)
        try:
            Gui.Selection.clearSelection()
        except Exception:
            pass
        sketch_picks = [
            (obj, short)
            for obj, short, _p in found
            if obj.isDerivedFrom(hole.SKETCH_TYPE) and not hole.is_helper(obj)
        ]
        faces = [(o, s, p) for o, s, p in found if s.startswith("Face") and _is_solid_feature(o)]
        if self.base is None and faces:
            owner = hole.owner_body(faces[0][0])
            if owner is not None:
                self._use_body(owner)
        if self.base is None:
            self._refresh_fields()
            if not common.has_solid(self.doc):
                self.message.setText(commands.solid_words(tr("⚠ Make a solid first: Create Sketch, then Extrude.")))
            # else: the active body is empty, a face of another body can still be clicked
            return
        if sketch_picks:
            self._quiet = True
            common.set_combo(self.placement, "sketch")
            self._quiet = False
            self.options["placement"] = "sketch"
            self.activate("points")
            for obj, short in sketch_picks:
                self._sketch_clicked(obj, short, whole_ok=True)
        elif faces:
            obj, short, point = faces[0]
            self._face_clicked(obj, short, point)
        self._refresh_fields()
        if self.target is not None:
            # Started from a selection: the preview is there when the dialog appears. In a design with many
            # bodies the hole in its own body is; the others in its way follow once the dialog is open.
            self._timer.stop()
            self._recompute(others=not self._many_bodies())
            self._others_later()

    def _many_bodies(self):
        return len(bodies.list_bodies(self.doc)) > MANY_BODIES

    def _others_later(self):
        if self._others_wait and not self._closed:
            self._whole_begins()
            self._pieces = piecewise.in_turns(self._in_turns(self._one_preview), proposed_operation.AT_ONCE)
            self._piece_soon()

    def _in_turns(self, whole):
        """The hole is computed: which other bodies it goes through and what is left of each, its steps in them, and all
        that hangs on it but for the recompute at the end."""
        yield from self.bodies_row.pieces()
        self.bodies_row.refresh()
        self._asked = True
        yield
        yield from rest_in_turns.ahead(self.doc, whole, self.target)

    def _before_the_steps(self):
        """For OK (_built_at_ok): the hole, which other bodies it goes through and what is left of each, its steps in
        them. In this order nothing is computed twice."""
        if (yield from rest_in_turns.alone(self.doc, self.target)):
            yield
            yield from self.bodies_row.pieces()
            new = self.bodies_row.refresh()
            self._asked = True
            if new:  # (who asked for this does not know of them)
                yield from rest_in_turns.ahead(self.doc)

    def _piece_soon(self):
        # (before what follows a change of the design: that is not whole yet)
        turns.soon(self._next_piece, key=(self, "other bodies"), first=True, shows=True, doc=self.doc.Name)  # no-tr

    def _use_body(self, body):
        """Holes go into the body whose face was clicked (made the active one)."""
        self.body = body
        self.base = self._tip()
        try:
            Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
        except Exception:
            pass

    def _watch(self):
        panel = self

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                # Deferred: nothing is built inside FreeCAD's click handling.
                QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)
        self.gate = common.install_gate(self)
        self.pointer = common.note_pointer()

    def _unwatch(self):
        if self.observer is not None:
            Gui.Selection.removeObserver(self.observer)
            self.observer = None
        common.remove_gate(self.gate)
        self.gate = None
        common.forget_pointer(getattr(self, "pointer", None))
        self.pointer = None

    # -- clicks ---------------------------------------------------------------------------
    def _selection_changed(self):
        if self._closed:
            return
        try:
            found = common.picks(self.doc)
            if not found:
                return
            Gui.Selection.clearSelection()
            for obj, short, point in found:
                self._clicked(obj, short, point)
            self._refresh_fields()
        except Exception as exc:
            warn("hole pick: %s" % exc)

    def _clicked(self, obj, short, point):
        if self.active == "bodies":
            said = self.bodies_row.clicked(obj)
            if said:
                self.message.setText(said)
            else:
                self._changed()
            return
        if obj.isDerivedFrom(hole.SKETCH_TYPE):
            if hole.is_helper(obj) or self.active == "to":
                return
            if self.base is None and not common.has_solid(self.doc):
                return
            if self.placement.currentData() != "sketch":
                if self.editing:
                    self.message.setText(
                        tr("This hole is a single hole; make a new hole to drill at sketch points.")
                    )
                    return
                # A sketch point picked: Fusion's From Sketch placement.
                self._quiet = True
                common.set_combo(self.placement, "sketch")
                self._quiet = False
                self._placement_changed()
            self._sketch_clicked(obj, short, whole_ok=not short)
            return
        if self.active == "to":
            self._to_clicked(obj, short, point)
            return
        if obj.TypeId in hole.PLANE_TYPES:
            return
        if short.startswith("Edge"):
            self._edge_clicked(obj, short)
            return
        if short.startswith("Face"):
            if self.placement.currentData() != "single":
                self.message.setText(tr("From Sketch: click points or circles of a sketch."))
            elif self.active == "reference":
                self.message.setText(
                    tr("Reference is active: click an edge. Click Face / Point to move the hole.")
                )
            else:
                self._face_clicked(obj, short, point)

    def _face_clicked(self, obj, short, point):
        face = common.global_shape(obj, short)
        if face is None:
            return
        owner = hole.owner_body(obj)
        if owner is None:
            self.message.setText(tr("Click a face of a body."))
            return
        if owner is not self.body:
            if self.editing:
                self.message.setText(
                    tr("Click a face of {body}, the body this hole is in.", body=self.body.Label)
                    if self.body is not None
                    else tr("Click a face of its body, the body this hole is in.")
                )
                return
            if self.target is not None:
                self._drop_target()
            self._use_body(owner)
            if self.base is None:
                self.message.setText(tr("⚠ That body has no solid yet."))
                return
        if point is None:
            point = _face_centre(face)
        normal = hole.face_normal_at(face, point)
        local = hole.to_local(self.body, point)
        rotation = self.body.getGlobalPlacement().Rotation.inverted()
        if obj is self.base:
            name = short
        else:  # clicked on the preview: the same face of the part before the hole
            name = hole.base_face_at(self.base, local, rotation.multVec(normal))
        if name is None:
            self.message.setText(tr("That face is made by this hole. Click a face of the part."))
            return
        self.message.setText("")
        try:
            if self.target is None:
                self.target = hole.make_single(
                    self.body, self.base, name, local, self._apply_options(), name="Hole"
                )
            else:
                same = hole.placed_face(self.target) == (self.base, name)
                refs = [(r, None) for r, _d in hole.references(self.target)] if same else []
                self._drop_place_formulas()
                hole.set_position(self.target, self.base, name, local, refs)
            self.error = ""
        except hole.HoleError as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("The hole cannot be placed there: {error}", error=exc)
        self.activate("face")
        self._placed = True
        self._geometry_changed()

    def _edge_clicked(self, obj, short):
        if self.placement.currentData() != "single":
            self.message.setText(tr("From Sketch: click points or circles of a sketch."))
            return
        if self.target is None:
            # An edge is no use before the hole has a face: a click beside one is a click on the face under the
            # pointer (a pin's end a few millimetres wide is nearly all edge; random parts, 2026-12-31).
            found = common.face_at_pointer(self.pointer)
            if found is None or not _is_solid_feature(found[0]):
                self.message.setText(tr("Place the hole first: click a face."))
            else:
                self._face_clicked(*found)
            return
        try:
            edge = obj.Shape.getElement(short).copy()
        except Exception:
            return
        owner = hole.owner_body(obj)
        if owner is not None and owner is not self.body:
            self.message.setText(tr("Pick an edge of this body."))
            return
        name = hole.base_edge_like(self.base, edge)
        if name is None:
            self.message.setText(tr("That edge is made by this hole. Pick an edge of the part."))
            return
        ref = hole.earliest_edge(self.base, name)  # the step that made the edge
        sketch = hole.helper_sketch(self.target)
        if hole.is_round_edge(ref):
            self._concentric_with(sketch, ref)
            return
        why = hole.check_reference(sketch, ref)
        if why:
            self.message.setText(why)
            return
        refs = [r for r, _d in hole.references(self.target)]
        keys = [(r[0].Name, r[1]) for r in refs]
        if (ref[0].Name, ref[1]) in keys:
            refs = [r for r in refs if (r[0].Name, r[1]) != (ref[0].Name, ref[1])]
        else:
            refs = (refs + [ref])[-2:]  # Fusion measures from two edges at most
        self._set_references(refs)
        self.activate("reference")

    def _concentric_with(self, sketch, ref):
        """Fusion: a round edge clicked after the face puts the hole at its centre, and it stays
        there. The same edge again lets go of it."""
        now = hole.concentric(self.target)
        if now is not None and (now[0].Name, now[1]) == (ref[0].Name, ref[1]):
            self._set_references([])
            self.activate("reference")
            return
        why = hole.check_concentric(sketch, ref)
        if why:
            self.message.setText(why)
            return
        spot, point = hole.placed_face(self.target), hole.hole_point(self.target)
        if spot is None or point is None:
            return
        self._drop_place_formulas()
        try:
            hole.set_position(self.target, spot[0], spot[1], point, centre=ref)
            self.message.setText("")
        except hole.HoleError as exc:
            self.message.setText("⚠ " + str(exc))
        self._refresh_fields()
        self.activate("reference")
        self._geometry_changed()

    def _set_references(self, refs):
        old = dict(((r[0].Name, r[1]), d) for r, d in hole.references(self.target))
        spot = hole.placed_face(self.target)
        point = hole.hole_point(self.target)
        if spot is None or point is None:
            return
        self._drop_place_formulas()
        try:
            hole.set_position(
                self.target,
                spot[0],
                spot[1],
                point,
                [(r, old.get((r[0].Name, r[1]))) for r in refs],
            )
            got = len(hole.references(self.target))
            if got < len(refs):
                self.message.setText(tr("Pick an edge that is not parallel to the first one."))
            else:
                self.message.setText("")
        except hole.HoleError as exc:
            self.message.setText("⚠ " + str(exc))
        self._refresh_fields()
        self._geometry_changed()

    def _sketch_clicked(self, sketch, short, whole_ok=False):
        if short == "" and whole_ok:
            sub = None  # the whole sketch: every point and circle
        else:
            sub = hole.pick_target(sketch, short)
            if sub is None:
                self.message.setText(
                    tr("Click a point or a circle of the sketch (lines do not count).")
                )
                return
        if self.editing and self.sketch is not None and sketch is not self.sketch:
            self.message.setText(tr("This hole drills at points of {sketch}.", sketch=self.sketch.Label))
            return
        if hole.owner_body(sketch) is not self.body:
            owner = hole.owner_body(sketch)
            if self.editing or owner is None:
                self.message.setText(tr("Pick points of a sketch in this body."))
                return
            if self.target is not None:
                self._drop_target()
            self._use_body(owner)
            if self.base is None:
                self.message.setText(tr("⚠ That body has no solid yet."))
                return
        if self.sketch is not sketch:
            self.sketch, self.subs = sketch, []
        if sub is None:
            self.subs = []
        elif sub in self.subs:
            self.subs = [s for s in self.subs if s != sub]
            if not self.subs:
                if self.editing:
                    self.subs = [sub]
                    self.message.setText(tr("A hole needs at least one point."))
                    return
                self._drop_target()
                self._refresh_fields()
                return
        else:
            self.subs = self.subs + [sub]
        self.message.setText("")
        try:
            if self.target is None:
                self.target = hole.make_from_sketch(
                    self.body, sketch, self.subs, self._apply_options(auto_flip=True)
                )
                self._quiet = True
                self.flip.setChecked(bool(self.target.Reversed))
                self._quiet = False
                self.options["flip"] = bool(self.target.Reversed)
            else:
                hole.set_sketch_points(self.target, sketch, self.subs)
            self.error = ""
        except hole.HoleError as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("The holes cannot be made: {error}", error=exc)
        self.activate("points")
        self._geometry_changed()

    def _to_clicked(self, obj, short, point):
        if obj.TypeId in hole.PLANE_TYPES:
            ref = (obj, "")
        elif short.startswith("Face"):
            face = common.global_shape(obj, short)
            if face is None:
                return
            if point is None:
                point = _face_centre(face)
            owner = hole.owner_body(obj)
            if owner is self.body and self.base is not None:
                local = hole.to_local(self.body, point)
                name = hole.base_face_at(self.base, local)
                if name is None:
                    self.message.setText(tr("That face is made by this hole. Pick a face of the part."))
                    return
                ref = hole.earliest_face(self.base, name, local)  # the step that made it
            else:
                ref = (obj, short)
        else:
            self.message.setText(tr("Pick a face or a plane for the hole to go to."))
            return
        self.options["to"] = ref
        self.fields["to"].set_text(_ref_text(ref))
        self.activate("face" if self.placement.currentData() == "single" else "points")
        self._changed()

    def _drop_target(self):
        """The picks were cleared: the preview hole goes (a new hole only)."""
        if self.target is None or self.editing:
            return
        target, self.target = self.target, None
        self._told = False  # (a preview put off after the last piece: worked out for the hole that goes)
        self._remove_draggers()
        try:
            hole.remove(target)
        except Exception as exc:
            warn("hole: could not remove the preview: %s" % exc)
        self.error = ""
        self.schedule()

    # -- changes --------------------------------------------------------------------------
    def _placement_changed(self, *_):
        if self._quiet:
            return
        wanted = self.placement.currentData()
        if self.target is not None and hole.placement_of(self.target) != wanted:
            if self.editing:
                # An existing hole keeps its placement kind.
                self._quiet = True
                common.set_combo(self.placement, hole.placement_of(self.target))
                self._quiet = False
                self.message.setText(
                    tr("This hole stays a single hole; delete it and make a new one to change that.")
                    if wanted == "sketch"
                    else tr("This hole stays a sketch hole; delete it and make a new one to change that.")
                )
                return
            self._drop_target()
        self.sketch, self.subs = None, []
        self.options["placement"] = wanted
        self.activate("face" if wanted == "single" else "points")
        self._refresh_fields()
        self._changed()

    def _tap_type_changed(self, *_):
        if self._quiet:
            return
        tap = self.tap_type.currentData()
        self._quiet = True
        try:
            if tap in ("clearance", "tapped") and self.options.get("tap_type") in (
                "simple",
                "taper",
            ):
                # Start from the size nearest to the diameter the hole has now: a tapped
                # hole keeps its diameter as the tap drill (5 mm: M6x1), a clearance hole
                # takes the fastener of that diameter (hole_tables.size_for_drill).
                # The size every first hole opens with is nobody's choice: the thread stays the
                # one the dialog started with (0.25 in gave 5/16-18, not 1/4-20).
                now, first = self.diameter.value(), self.first_diameter
                if tap == "tapped" and first is not None and abs(now - first) < 1e-6:
                    d = None
                elif tap == "tapped":
                    d = hole_tables.size_for_drill(self.standard.currentData(), now)
                else:
                    d = tables.closest(self.standard.currentData(), self.diameter.value())
                if d is not None:
                    self._fill_sizes(d.standard, d.size, d.label)
            elif tap == "clearance":
                self._fill_sizes(self.standard.currentData(), self.size.currentData(), None)
        finally:
            self._quiet = False
        self._fastener_head()
        self._changed()

    def _hole_type_changed(self, *_):
        """Fusion offers the fasteners whose head the new hole type holds, and sizes the
        counterbore or countersink for the head."""
        if self._quiet:
            return
        self._quiet = True
        try:
            standard = self.standard.currentData()
            self._fill_fasteners(
                standard, self.hole_type.currentData(), self.fastener.currentData()
            )
            self._fill_sizes(standard, self.size.currentData(), self.designation.currentData())
        finally:
            self._quiet = False
        self._fastener_head()
        self._changed()

    def _fastener_changed(self, *_):
        if self._quiet:
            return
        self._quiet = True
        try:
            self._fill_sizes(
                self.standard.currentData(),
                self.size.currentData(),
                self.designation.currentData(),
            )
        finally:
            self._quiet = False
        self._fastener_head()
        self._changed()

    def _taper_kind_changed(self, *_):
        if self._quiet:
            return
        self._quiet = True
        try:
            self._fill_taper_sizes(self.taper_kind.currentData(), self.taper_size.currentData())
        finally:
            self._quiet = False
        self._changed()

    def _fastener_head(self):
        """A clearance hole's counterbore / countersink sized for the fastener's head (Fusion
        fills them in; typing over them afterwards keeps the typed value)."""
        if self.tap_type.currentData() != "clearance":
            return
        self._collect()
        sized = hole.with_fastener_head(self.options)
        fields = (
            ("cbore_diameter", self.cbore_diameter),
            ("cbore_depth", self.cbore_depth),
            ("csink_diameter", self.csink_diameter),
            ("csink_angle", self.csink_angle),
        )
        self._quiet = True
        try:
            for key, field in fields:
                if abs(sized[key] - self.options[key]) > 1e-12:
                    self.drop_formula(key)
                    field.set_value(sized[key])
                    self.options[key] = sized[key]
        finally:
            self._quiet = False

    def _standard_changed(self, *_):
        if self._quiet:
            return
        standard = self.standard.currentData()
        d = tables.closest(standard, self._thread_diameter())
        self._quiet = True
        try:
            self.options["thread_class"] = tables.default_class(standard, True)
            self._fill_fasteners(
                standard, self.hole_type.currentData(), self.fastener.currentData()
            )
            self._fill_sizes(standard, d.size if d else "", d.label if d else "")
        finally:
            self._quiet = False
        self._fastener_head()
        self._changed()

    def _size_changed(self, *_):
        if self._quiet:
            return
        standard = self.standard.currentData()
        found = tables.designations(standard, self.size.currentData())
        common.fill_combo(self.designation, [(d.label, d.label) for d in found], None)
        self._fastener_head()
        self._changed()

    def _thread_diameter(self):
        d = tables.find(self.options["standard"], self.options["designation"])
        return d.diameter if d is not None else self.diameter.value()

    def _flipped(self, *_):
        if self._quiet:
            return
        self.options["user_flip"] = True
        self._changed()

    def _typed(self, *_):
        if not self._quiet:
            self._changed()

    def _diameter_typed(self, value):
        if self._quiet:
            return
        handle = self.draggers.get("diameter")
        if handle is not None:
            handle.set_distance(value / 2.0)
        self._changed()

    def _depth_typed(self, value):
        if self._quiet:
            return
        self._changed()

    def _ref_typed(self, index, value):
        if self._quiet or self.target is None:
            return
        try:
            hole.set_reference_distance(self.target, index, value)
            self.message.setText("")
        except hole.HoleError as exc:
            self.message.setText("⚠ " + str(exc))
            return
        self._geometry_changed()

    def _position_typed(self):
        if self._quiet or self.target is None or hole.helper_sketch(self.target) is None:
            return
        try:
            hole.move_to(self.target, (self.pos_x.value(), self.pos_y.value()))
        except Exception as exc:
            self.message.setText("⚠ " + str(exc))
            return
        self._geometry_changed()

    # -- formulas (preview.FormulaInput calls the three below) ----------------------------------
    def formula_typed(self, key, text, value):
        self.formula_error = ""
        if key in self.place_fields:
            self.place_formulas[key] = text
            self._place_typed(key, value)
            self.show_formulas()
            return
        self.options.setdefault("expressions", {})[key] = text
        if key == "depth":
            self._depth_typed(value)
        elif key == "diameter":
            self._diameter_typed(value)
        else:
            self._typed()
        self.show_formulas()

    def formula_cleared(self, key):
        self.drop_formula(key)

    def formula_failed(self, key, text):
        # Kept until the field gets a value again (a preview rebuild must not wipe it).
        self.formula_error = text
        self.message.setText("⚠ " + text)

    def drop_formula(self, key):
        """A plain number typed or a handle dragged: the value no longer follows a formula."""
        self.formula_error = ""
        if key in self.place_fields:
            if self.place_formulas.pop(key, None) is not None:
                self.show_formulas()
                self._place_typed(key, self.place_fields[key].value())
            return
        if self.options.setdefault("expressions", {}).pop(key, None) is not None:
            self.show_formulas()
            self._changed()

    def _text_edited(self, key, text):
        """A plain number typed over a formula (or over a typo) wins at once: the preview and
        OK use it without waiting for the field to be left."""
        try:
            from . import parameters

            if self._closed or not text.strip() or not parameters.is_plain_number(text):
                return
            self.drop_formula(key)  # also forgets a typo made in a field before
        except Exception as exc:
            warn("hole value: %s" % exc)

    def show_formulas(self):
        names = {
            "depth": tr("Depth"),
            "diameter": tr("Diameter"),
            "cbore_diameter": tr("Counterbore Diameter"),
            "cbore_depth": tr("Counterbore Depth"),
            "csink_diameter": tr("Countersink Diameter"),
            "csink_angle": tr("Countersink Angle"),
            "drill_angle": tr("Tip Angle"),
            "tap_depth": tr("Tap Depth"),
            "ref0": tr("Distance 1"),
            "ref1": tr("Distance 2"),
            "pos_x": "X",
            "pos_y": "Y",
        }
        rows = [
            tfmt("{name} = {formula}", name=names.get(key, key), formula=text)
            for key, text in sorted(
                list((self.options.get("expressions") or {}).items())
                + list(self.place_formulas.items())
            )
            if text
        ]
        try:
            self.formulas.setText(tjoin("\n", rows))
            self.formulas.setVisible(bool(rows))
        except RuntimeError:
            pass  # the dialog is gone

    def _apply_options(self, auto_flip=False):
        self._collect()
        options = dict(self.options)
        if auto_flip and not options.get("user_flip"):
            options.pop("flip", None)
        return options

    def _changed(self):
        self._update_visibility()
        self._collect()
        if self.extent.currentData() == "to" and not self.options.get("to"):
            if self.active != "to":
                self.activate("to")
        self.dirty = True
        self.schedule()

    def _place_typed(self, key, value):
        """The hole moved by one of the boxes of its place (a number or a formula's value)."""
        if key.startswith("ref"):
            self._ref_typed(int(key[3:]), value)
        else:
            self._position_typed()

    def _keep_place_formulas(self):
        """The place's formulas on the hole's sketch, which a move makes anew."""
        if self.target is None:
            return
        try:
            hole.set_position_formulas(self.target, self.place_formulas)
        except hole.HoleError as exc:
            self.formula_error = str(exc)
            self.message.setText("⚠ " + str(exc))
            self.place_formulas = hole.position_formulas(self.target)
            self.show_formulas()

    def _drop_place_formulas(self):
        """The hole placed by hand (a click, a drag, other edges): it follows no parameter."""
        if self.place_formulas:
            self.place_formulas = {}
            self.show_formulas()

    def _geometry_changed(self):
        self._keep_place_formulas()
        self.dirty = True
        self.schedule()

    def _recompute(self, others=True):
        """others=False: only the hole in its own body for now (_others_wait); _next_piece follows, and comes back here
        once the rest is there (told)."""
        if self._closed:
            return
        if self.doc.Recomputing:
            # A long recompute lets Qt run timers meanwhile: never start a second one.
            self._timer.start()
            return
        told, self._told = self._told and not self.dirty, False
        if not told:
            self._took, self._asked = 0.0, False
        if self.dirty:
            self._whole_ends(shown=False)  # (what was begun was for another value)
        placed, self._placed = self._placed, False
        later = False
        try:
            if others and not told and not placed and self._hole_first():
                return  # (_next_piece comes back here, told)
            self._alone = False
            if others and not told and placed and self.target is not None:
                # (a face clicked in the open dialog: as when it starts from one, see _start)
                later = extrude_bodies.stored_bodies(self.target) is None and self._many_bodies()
                others = not later
            self._others_wait = not others
            if self.dirty:
                self.dirty = False
                self._apply()
            preview.recompute(self.doc)
            if others and not self._closed:
                self._other_bodies()
            if self._closed:
                return  # finished or cancelled while the (slow) recompute ran
            self.show_status()
            self._show_computed()
            self._refresh_fields()
            self._make_draggers()
            if later:
                self._others_later()
        except Exception as exc:
            if not self._closed:
                try:
                    self.message.setText("⚠ " + str(exc))
                except RuntimeError:
                    pass  # the dialog's widgets are gone
        finally:
            if not self._others_wait:
                self._whole_ends()

    def _next_piece(self):
        """The dialog is open: one more piece of the other bodies' share, then what the person does meanwhile. A
        value typed, OK... stop this: they begin anew."""
        try:
            if self._closed or self.dirty or not self._others_wait or self._timer.isActive():
                return
            if self.doc.Recomputing:
                self.schedule()  # (all at once, when that is over)
                return
            began = time.perf_counter()
            pieces, no_more = self._pieces, proposed_operation.NO_MORE
            left = next(pieces, self) is not self
            took = time.perf_counter() - began
            self._took += took
            if not left:
                self._pieces = no_more
                left = pieces is not no_more and took >= proposed_operation.AT_ONCE  # (long: the design in the next turn)
            if left:
                self._piece_soon()
            else:
                self._told = True
                self._tick()
        except Exception as exc:
            warn("hole through other bodies: %s" % exc)
            self.schedule()

    def _hole_first(self):
        """In a design with many bodies a value typed is worked out in turns of the event loop, for the window to
        live on in between: the hole itself, then what is left of each other body it goes through (_next_piece), then
        all that hangs on them, a few steps at a time. True: the first of these is done. (Dragging, while the preview
        keeps up with it, and OK do all at once, and so is a hole that waits for something else to be computed.)"""
        target = self.target
        if not self._in_tick or not self.dirty or target is None or not self._many_bodies():
            return False
        if taskui.button_held() and not self._slow():
            return False
        self.dirty = False
        extrude_bodies.forget_ahead()  # (worked out for the value before)
        self._picture_stays()
        self._apply()
        if self.error:
            return False
        self._whole_begins()
        if not piecewise.finish(rest_in_turns.alone(self.doc, target)):
            return False
        self._alone = self._others_wait = True
        self._others_later()
        return True

    def _preview_goes_on(self):
        return self._alone

    def _left_to_do(self):
        return self._others_wait

    _goes_on = _next_piece

    def _other_bodies(self):
        """The other bodies in the hole's way are cut too (hole_bodies.py), once the hole is computed."""
        if self.target is None or self.error:
            return
        try:
            asked, self._asked = self._asked, False
            if not asked and self.bodies_row.refresh():
                preview.recompute(self.doc)
        except Exception as exc:
            warn("hole through other bodies: %s" % exc)
        finally:
            extrude_bodies.forget_ahead()
        if not self._closed:
            self.bodies_row.built(self.target)
            self.bodies_row.look()

    def _busy(self):
        """True while FreeCAD recomputes (a modeled thread takes a moment). OK, Cancel and
        another command's key wait for it: finishing the dialog in the middle of a recompute
        removed the preview under FreeCAD's feet."""
        try:
            return bool(self.doc.Recomputing)
        except Exception:
            return False

    def _many_modeled(self, options):
        """True when the hole step would cut more than LIGHT_THREADS modeled threads."""
        try:
            if options.get("tap_type") not in ("tapped", "taper") or not options.get("modeled"):
                return False
            return len(hole.centres(self.target)) > LIGHT_THREADS
        except Exception:
            return False

    def _apply(self, final=False):
        if self.target is None:
            return
        self._collect()
        options = dict(self.options)
        if options["extent"] == "to" and not options.get("to"):
            # Fusion: the To box waits for its click, nothing is wrong yet; the hole keeps its
            # depth meanwhile (the dialog says what it waits for).
            options["extent"] = "distance"
        # Several modeled threads: the preview drills the holes and the threads are cut once,
        # by OK (book parity report, line 2192: five holes From Sketch took about 60 s. The
        # dialog starts with the last hole's settings; with Tapped + Modeled every click on a
        # circle and every key cut all the threads again, 1.3 s of kernel time for each).
        self.threads_later = not final and self._many_modeled(options)
        if self.threads_later:
            options["modeled"] = False
        try:
            hole.apply(self.target, options)
            self.error = ""
        except hole.HoleError as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("This hole cannot be built: {error}", error=exc)

    def _show_computed(self):
        """Values FreeCAD worked out: a clearance / tap drill diameter, a To depth."""
        if self.target is None:
            return
        self._quiet = True
        try:
            if self.tap_type.currentData() != "simple":
                self.diameter.set_value(self.target.Diameter.Value)
            if self.extent.currentData() == "to":
                self.depth.set_value(self.target.Depth.Value)
        finally:
            self._quiet = False

    def feature(self):
        return self.target

    def problem(self):
        """What keeps the hole from being made, in words, or ''."""
        if self.formula_error:
            return self.formula_error
        if self.error:
            return self.error
        text = plain(preview.failure(self.target))
        if text:
            return text
        if self.target is not None and hole.misses(self.target):
            return MISSES
        if self.target is not None:
            kind, text = extrude_bodies.follower_problem(self.target)
            if kind == "error":
                return text
        return ""

    def show_status(self):
        text = self.problem()
        if not text and getattr(self, "threads_later", False):
            self.message.setText(
                trn(
                    "The {n} thread is modeled when you press OK (the preview shows the hole).",
                    "The {n} threads are modeled when you press OK (the preview shows the holes).",
                    len(hole.centres(self.target)),
                )
            )
            return
        self.message.setText("⚠ " + text if text else "")

    # -- handles --------------------------------------------------------------------------
    def _remove_draggers(self):
        for handle in self.draggers.values():
            try:
                handle.remove()
            except Exception:
                pass
        self.draggers = {}
        self.dragger = None

    def _make_draggers(self):
        """Blue handles: the centre dot (Single Hole), the depth arrow above the hole and the
        diameter arrow at its rim. Never rebuilt while one is being dragged."""
        if self._closed:
            return
        if any(common.is_dragging(h) for h in self.draggers.values()):
            return
        self._remove_draggers()
        if self.target is None or not common.alive(self.target):
            return
        if preview.failure(self.target):
            return
        try:
            spots = hole.centres(self.target)
            if not spots:
                return
            centre, direction = spots[0]
            normal = direction * -1.0
            radius = max(self.target.Diameter.Value / 2.0, 0.1)
            box = self.base.Shape.BoundBox if self.base is not None else None
            size = max(3.0, min((box.DiagonalLength if box else 50.0) * 0.08, 20.0))
            self.handle_size = size
            if self.placement.currentData() == "single":
                sketch = hole.helper_sketch(self.target)
                xy = hole.hole_xy(self.target)
                if sketch is not None and xy is not None:
                    self.draggers["centre"] = PointDragger(
                        sketch.getGlobalPlacement(),
                        xy,
                        max(min(radius * 0.45, size * 0.25), 0.4),
                        on_drag=self._centre_dragged,
                        on_release=self._centre_released,
                    )
            if self.extent.currentData() == "distance":
                self.depth_base = self.depth.value()
                self.depth_origin = centre + normal * (size * 1.6)
                self.depth_direction = direction
                arrow = ArrowDragger(
                    self.depth_origin,
                    direction,
                    0.0,
                    size,
                    on_drag=self._depth_dragged,
                    on_release=self._depth_released,
                )
                common.on_top(arrow.root)
                self.dragger = self.draggers["depth"] = arrow
                self._attach_box("depth")
            if self.tap_type.currentData() == "simple":
                side = self._side(normal)
                # The arrow is drawn around its middle: its inner end sits on the rim, clear
                # of the centre dot.
                scale = size * 0.6
                self.diameter_origin = centre + normal * (size * 0.05) + side * (1.5 * scale)
                self.diameter_direction = side
                arrow = ArrowDragger(
                    self.diameter_origin,
                    side,
                    radius,
                    scale,
                    on_drag=self._diameter_dragged,
                    on_release=self._diameter_released,
                )
                common.on_top(arrow.root)
                self.draggers["diameter"] = arrow
                self._attach_box("diameter")
        except Exception as exc:
            warn("hole handles unavailable: %s" % exc)

    def _attach_box(self, key):
        """The value box next to the arrow `key` ("depth", "diameter"): the field's text,
        and a value or formula typed in it goes to that field."""
        field = self.value_fields[key]
        return self.value_boxes.attach(
            self.draggers.get(key),
            key,
            lambda: field.widget.text(),
            lambda text: self._box_typed(key, text),
        )

    def _box_typed(self, key, text):
        if self._closed:
            return
        for formula in self.formula_inputs:
            if formula.key == key:
                formula.take(text)
                return

    @staticmethod
    def _side(normal):
        """An in-plane direction that faces the viewer's right (the diameter arrow)."""
        try:
            look = App.Vector(Gui.ActiveDocument.ActiveView.getViewDirection())
        except Exception:
            look = App.Vector(0, 0, -1)
        side = look.cross(normal)
        if side.Length < 1e-6:
            side = normal.cross(App.Vector(1, 0, 0))
            if side.Length < 1e-6:
                side = normal.cross(App.Vector(0, 1, 0))
        side.normalize()
        return side * -1.0

    def _centre_dragged(self, xy):
        if self.target is None:
            return
        self._drop_place_formulas()
        try:
            if hole.on_flat_face(self.target):
                hole.move_to(self.target, self._drag_xy(xy))
            else:
                self._centre_on_curved_face()
        except Exception as exc:
            self.message.setText("⚠ " + str(exc))
            return
        self.dirty = True
        self.schedule()

    def _drag_xy(self, xy):
        """Where a drag of the blue dot leaves the hole: on clean values, as fine as the
        screen shows (hole_snaps_core.drag_step). It was rounded to a micrometre: a hole
        dragged back to an axis stood -0.055 mm beside it."""
        from . import design_units, handle_look, hole_snaps_core

        try:
            dot = self.draggers.get("centre")
            scale = handle_look.mm_per_px(Gui.ActiveDocument.ActiveView, dot.point())
            inch = design_units.design_is_inch(self.doc)
            return tuple(hole_snaps_core.drag_value(v, scale, inch) for v in xy[:2])
        except Exception:
            return (round(xy[0], 3), round(xy[1], 3))

    def _centre_released(self, xy):
        self._centre_dragged(xy)

    def _centre_on_curved_face(self):
        """On a curved face the dot moves on the plane touching the face where the hole was;
        the hole is placed again where the face is under the dot, square to it there."""
        dot = self.draggers.get("centre")
        spot = hole.placed_face(self.target)
        if dot is None or spot is None:
            return
        point = hole.to_local(self.body, dot.point())
        refs = [(r, None) for r, _d in hole.references(self.target)]
        hole.set_position(self.target, spot[0], spot[1], point, refs)

    def _depth_dragged(self, value):
        base = self.depth_base if self.depth_base is not None else self.depth.value()
        depth = max(round(base + value, 2), 0.1)
        self._quiet = True
        try:
            self.depth.set_value(depth)
        finally:
            self._quiet = False
        if self.options.get("expressions", {}).pop("depth", None) is not None:
            self.show_formulas()  # dragged: the depth no longer follows its formula
        self._changed()

    def _depth_released(self, value):
        self._depth_dragged(value)
        self.depth_base = self.depth.value()
        arrow = self.draggers.get("depth")
        if arrow is not None:
            arrow.set_distance(0.0)  # the arrow goes back above the hole

    def _diameter_dragged(self, value):
        # The arrow sits on the rim: pulled in through the centre the hole stays as small as
        # it gets (it used to grow again on the far side, as if the arrow were pushed out).
        diameter = max(round(value * 2.0, 2), MIN_DIAMETER)
        self._quiet = True
        try:
            self.diameter.set_value(diameter)
        finally:
            self._quiet = False
        if self.options.get("expressions", {}).pop("diameter", None) is not None:
            self.show_formulas()
        self._changed()

    def _diameter_released(self, value):
        self._diameter_dragged(value)
        arrow = self.draggers.get("diameter")
        if arrow is not None:
            arrow.set_distance(self.diameter.value() / 2.0)  # back on the rim

    # -- OK / Cancel ----------------------------------------------------------------------
    def finish(self):
        """Another command is starting: keep the hole if it is good, else drop it. Not in the
        middle of a recompute (the other command then says to finish this one first)."""
        if self._busy():
            return
        super().finish()

    def accept(self):
        if self._closed:
            return True
        if self._busy():
            self.message.setText(tr("⚠ Still working out the preview; press OK again in a moment."))
            return False
        if self.target is None:
            if self.placement.currentData() == "single":
                self.message.setText(tr("⚠ Click a face to place the hole first."))
            else:
                self.message.setText(tr("⚠ Click points or circles of a sketch first."))
            return False
        if self.formula_error:  # Enter right after a typo: Fusion keeps the dialog open
            self.message.setText("⚠ " + self.formula_error)
            return False
        if self.extent.currentData() == "to" and not self.options.get("to"):
            self.message.setText("⚠ " + TO_WAITING)
            return False
        self._timer.stop()
        begun = self._pieces if self._others_wait else iter(())
        self._others_wait = self._alone = False  # (all of it is done now; the dialog may stay open, for an error)
        anew = self.dirty or getattr(self, "threads_later", False) or self._steps_wait()
        if anew:
            self.dirty = self._asked = False
            self._apply(final=True)  # the threads the preview left out are cut now
        if self.error:
            self.message.setText("⚠ " + self.error)
            return False
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            if anew:
                if not self._built_at_ok(tr("Computing the hole"), self._before_the_steps()):
                    self.message.setText("⚠ " + proposed_operation.STOPPED)
                    return False
            else:
                self._whole_begins()
                try:  # (what was begun is brought to its end: a body half cut is not cut again by its step)
                    piecewise.finish(begun)
                except Exception as exc:
                    warn("hole through other bodies: %s" % exc)
                preview.recompute(self.doc)
            self._other_bodies()
        finally:
            self._whole_ends()
            QtWidgets.QApplication.restoreOverrideCursor()
        text = self.problem()
        if text:
            self.message.setText("⚠ " + text)
            return False
        if self.placement.currentData() == "sketch" and self.sketch is not None:
            try:
                self.sketch.ViewObject.Visibility = False  # Fusion hides a used sketch
            except Exception:
                pass
        self._collect()
        HolePanel.remembered = {
            k: v
            for k, v in self.options.items()
            # A formula is this hole's: the next hole starts with the plain values.
            if k not in ("placement", "to", "flip", "user_flip", "extent", "expressions")
        }
        if self.options["extent"] != "to":
            HolePanel.remembered["extent"] = self.options["extent"]
        HolePanel.remembered = design_units.remembering(HolePanel.remembered, self.doc)
        _THREAD_OF_UNITS[_design_standard(self.doc)] = {
            k: self.options[k] for k in _THREAD_KEYS if k in self.options
        }
        self.cleanup()
        # Also closes the step's name when nothing changed (else the next change anywhere
        # took that name and threw away the Redo list).
        preview.end_transaction(self.doc)
        self._close()
        log("%s done" % self.title)
        return True

    def reject(self):
        if self._closed:
            return True
        if self._busy():
            QtCore.QTimer.singleShot(200, self.reject)  # once the recompute is over
            return False
        self._timer.stop()
        body = self.body
        self.cleanup()
        preview.end_transaction(self.doc, abort=True)
        preview.recompute_changed(self.doc)
        hole.show_tip(body)
        self._close()
        return True

    def cleanup(self):
        self._hide_shown_sketch()
        self._unwatch()
        self.escape.remove()
        self.undo_guard.remove()
        self.enter.remove()
        self._remove_draggers()
        self.bodies_row.cleanup()
        extrude_bodies.forget_ahead()  # (closed between two pieces)
        self.value_boxes.discard()
        super().cleanup()


def _ref_text(ref):
    """What a selection box shows: "Face of Extrude 1" (the step's name in the timeline,
    not FreeCAD's internal label), or a plane's name."""
    if not ref or ref[0] is None:
        return ""
    obj, sub = ref
    try:
        if obj.TypeId in hole.PLANE_TYPES:
            return obj.Label
        name = hole.display_name(obj)
    except Exception:
        return ""  # the object went with an undo
    if sub:
        return part_text(sub, name)
    return name


class HoleCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Hole"),
            "ToolTip": tr("Drill a hole where you click on a face, or at sketch points: simple, "
            "counterbore or countersink, clearance or tapped, with a live preview (H)"),
            "Pixmap": ui_icon_path("hole"),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            install_guard()
            found = common.picks(App.ActiveDocument)  # a face or sketch points picked before H
            if not commands.finish_open_dialog():
                return
            Gui.Control.showDialog(HolePanel(App.ActiveDocument, selection=found))
            log("hole started")
        except Exception as exc:
            warn("Hole failed to start: %s" % exc)


def edit(feature):
    """Open the Hole dialog on an existing hole (timeline double-click)."""
    try:
        install_guard()
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        Gui.Control.showDialog(HolePanel(feature.Document, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


def edit_helper(sketch):
    """A Single Hole's sketch (browser double-click, timeline "Edit Profile Sketch"): the
    hole's own dialog, where the point is moved."""
    target = hole.hole_of(sketch)
    if target is None:
        commands.tell(tr("The hole this sketch placed was deleted."))
        return
    edit(target)


# -- helper sketches stay hidden ----------------------------------------------------------------
class _HelperGuard:
    """Deleting a hole in the timeline shows its sketch again (as for any feature made from a
    sketch). A Single Hole's sketch is only the hole's position, Fusion never shows it: the
    sketch of a deleted hole is hidden again. An App observer: FreeCAD passes the document
    object (a Gui observer gets view providers, which crash when read while being built)."""

    slotChangedObjectProperties = ("Visibility",)

    def slotChangedObject(self, obj, prop):
        try:
            if prop != "Visibility" or not hole.is_helper(obj) or not obj.Visibility:
                return
            QtCore.QTimer.singleShot(
                0, lambda name=obj.Name, doc=obj.Document.Name: _rehide(doc, name)
            )
        except Exception:
            pass


def _rehide(doc_name, name):
    try:
        doc = App.listDocuments().get(doc_name)
        obj = doc.getObject(name) if doc is not None else None
        if obj is None or hole.hole_of(obj) is not None:
            return
        gdoc = Gui.getDocument(doc_name)
        edit_vp = gdoc.getInEdit() if gdoc is not None else None
        if edit_vp is not None and getattr(edit_vp, "Object", None) is obj:
            return
        if obj.ViewObject is not None and obj.ViewObject.Visibility:
            obj.ViewObject.Visibility = False
    except Exception:
        pass


_GUARD = {"observer": None}


def install_guard():
    if _GUARD["observer"] is not None:
        return
    try:
        observer = _HelperGuard()
        App.addDocumentObserver(observer)
        _GUARD["observer"] = observer
    except Exception as exc:
        log("hole sketch guard unavailable: %s" % exc)


try:
    install_guard()
except Exception:
    pass

COMMANDS = {"Fission180_Hole": HoleCommand}
EDITORS = {"PartDesign::Hole": edit, "Fission180::HoleSketch": edit_helper}
