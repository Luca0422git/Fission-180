# SPDX-License-Identifier: LGPL-2.1-or-later
"""The CONSTRUCT commands (Fission180_Construct_<Key>) and their Fusion-style dialog.

Each command opens a dialog with one selection box per input (blue while it takes the
clicks; click a box to make it the one, x to clear it). A click on something that fits the
blue box fills it and the next box turns blue; a click on a picked item drops it again.
Only what the blue box can take lights up under the mouse. Planes, axes and points of the
origin are drawn to click while a box waits for one (big squares, long X/Y/Z lines, a dot
at the origin), like Create Sketch. What is selected before the command starts is taken.

As soon as the inputs are complete the construction is shown (a real plane, axis or point
in the design, inside the dialog's undo step) with Fusion's handle: a blue arrow for Offset
Plane, a blue ball turning about the line for Plane at Angle and Tangent Plane, a ball
sliding along the path for Plane / Point Along Path. Values take parameters and formulas.
Problems are shown in the dialog, which then stays open. OK keeps it (one undo step),
Cancel / Esc / Ctrl+Z leave the design as it was. Double-click it in the timeline to edit.
"""

import math
import re

import FreeCAD as App
import FreeCADGui as Gui

from . import bodypick, commands, construct, curve_pick, design_units, handles3d, hole_common
from . import log, pickpanel, preview, warn
from . import drag_snap, marker_core, ui_icon_path
from .compat import QtCore, QtWidgets
from .taskui import DistanceField, ValueBoxes
from .neon_scene_core import Live
from .i18n import tfmt, tjoin, tr

ICONS = {
    "OffsetPlane": "offset_plane",
    "PlaneAtAngle": "plane_angle",
    "TangentPlane": "tangent_plane",
    "Midplane": "midplane",
    "PlaneTwoEdges": "plane_two_edges",
    "PlaneThreePoints": "plane_three_points",
    "PlaneAtPoint": "tangent_plane",
    "PlaneAlongPath": "plane_along_path",
    "AxisCylinder": "axis",
    "AxisNormal": "axis",
    "AxisTwoPlanes": "axis",
    "AxisTwoPoints": "axis_two_points",
    "AxisEdge": "axis_edge",
    "UCS": "ucs",
}
ORIGIN_DOT = Live((0.95, 0.85, 0.35), "marker")
DISTANCE_TYPES = [(tr("Proportional"), "proportional"), (tr("Physical", about="a distance in mm, not a share of the length"), "physical")]


def _safe(method):
    """Dialog reactions never let an exception out (it would print a traceback in the
    Report view): logged for Fission 180's Diagnostics and shown in the dialog."""
    import functools

    @functools.wraps(method)
    def wrapper(self, *args):
        try:
            return method(self, *args)
        except construct.ConstructError as exc:
            self.say(str(exc))
        except Exception as exc:
            warn("%s: %s" % (getattr(self, "title", "Construct"), exc))
            try:
                self.say("⚠ %s" % exc)
            except Exception:
                pass
        return None

    return wrapper


_SUM = re.compile(r"[+\-*/]")


class EnterAfterSum(QtCore.QObject):
    """Fusion: Enter in a value box finishes the command, also right after a sum ("70 + 5",
    "-15", "width / 2"). FreeCAD's number box takes that first Enter only to rewrite the
    text ("75 °") and keeps it from the dialog, so a second Enter was needed. Installed on
    the value boxes of a dialog: after such an Enter the box has its value, the formula is
    taken (preview.FormulaInput) and the dialog's OK runs. remove() when it closes."""

    def __init__(self, panel, fields):
        super().__init__()
        self.panel = panel
        self.widgets = []
        for field in fields:
            if field is None:
                continue
            try:
                field.widget.installEventFilter(self)
                self.widgets.append(field.widget)
            except Exception as exc:
                warn("%s: Enter in a value box: %s" % (getattr(panel, "title", ""), exc))

    def eventFilter(self, obj, event):
        try:
            if (
                self.panel is not None
                and event.type() == QtCore.QEvent.KeyPress
                and event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter)
            ):
                edit = obj.findChild(QtWidgets.QLineEdit)
                if edit is not None and _SUM.search(edit.text() or ""):
                    QtCore.QTimer.singleShot(0, self._finish)
        except Exception:
            pass
        return False

    def _finish(self):
        """After the box handled the Enter: if it kept it (the dialog is still open), take
        what was typed and press OK. OK that is not possible keeps the dialog open and says
        why, as for any Enter."""
        try:
            panel = self.panel
            if panel is None or getattr(panel, "_closed", True):
                return
            for formula in list(getattr(panel, "_formula_inputs", []) or []):
                if formula.raw is not None:
                    formula._finished()
            if not getattr(panel, "_closed", True):
                panel.accept()
        except Exception as exc:
            warn("Enter: %s" % exc)

    def remove(self):
        for widget in self.widgets:
            try:
                widget.removeEventFilter(self)
            except Exception:
                pass
        self.widgets = []
        self.panel = None


def _resolve_gate(obj, sub):
    """(object, element) of what a gate is asked about: FreeCAD names the top object (a
    Body) and a path ("Pad.Face6", "Plane001.Plane")."""
    leaf, short = obj, sub or ""
    if "." in short:
        path, short = short.rsplit(".", 1)
        try:
            inner = obj.getSubObject(path + ".", retType=1)
        except Exception:
            inner = None
        if inner is not None:
            leaf = inner
    if leaf is not None and leaf.TypeId == "PartDesign::Body" and short:
        leaf = leaf.Tip
    return construct.normalize_pick(leaf, short)


class _Gate:
    """Only what the blue selection box can take lights up and can be picked."""

    def __init__(self, panel):
        self.panel = panel

    def allow(self, doc, obj, sub):
        try:
            panel = self.panel
            if panel is None or panel._closed or obj is None:
                return True
            leaf, short = _resolve_gate(obj, sub)
            return bool(panel.allow(leaf, short))
        except Exception:
            return False


def _pick_under_mouse(view, position):
    """FreeCAD's pick at the mouse (view.getObjectInfo), or None."""
    try:
        return view.getObjectInfo(tuple(position))
    except Exception:
        return None


def _depth_under_mouse(view, position, info=False):
    """Distance along the mouse ray to the part (or anything FreeCAD can pick) under the
    mouse, or None. `info`: a pick already made at this position (_pick_under_mouse), so
    the scene is not picked twice."""
    from .profile_pick import mouse_ray

    if info is False:
        info = _pick_under_mouse(view, position)
    if not info or not info.get("Object"):
        return None
    try:
        hit = App.Vector(info["x"], info["y"], info["z"])
    except Exception:
        return 0.0
    point, direction = mouse_ray(view, tuple(position))
    return (hit - point).dot(direction)


def _part_under_mouse(view, position, info=False):
    """True when a face, edge or corner of a solid is under the mouse. `info`: a pick
    already made at this position (_pick_under_mouse)."""
    if info is False:
        info = _pick_under_mouse(view, position)
    if not info or not info.get("Object"):
        return False
    component = str(info.get("Component", "")).split(".")[-1]
    return component.startswith(("Face", "Edge", "Vertex"))


def _origin_planes_class():
    """sketch_ui.PlanePicker (the big origin squares, drawn bigger than the part) where the
    part under the mouse always takes the click, and otherwise the nearest of a square and
    whatever else is there (a construction plane) does."""
    from .profile_pick import ray_plane
    from .sketch_ui import PlanePicker

    class OriginPlanes(PlanePicker):
        def front_plane_at(self, position):
            best = None
            for role in self.objects:
                base, normal, u, v = self._frame(role)
                hit = ray_plane(self.view, position, base, normal)
                if hit is None:
                    continue
                point, t = hit
                if self.on_square(role, point - base):
                    if best is None or t < best[1]:
                        best = (role, t)
            if best is None:
                return None
            # What is under the mouse but cannot go into the blue box (an axis for a box
            # that waits for a plane, a round face...) does not take the click: Fusion picks
            # through it, so the square behind does.
            takes = getattr(self, "takes", None)
            if takes is not None and not takes(position):
                return best[0]
            # The part under the mouse takes the click, also where a square is drawn in
            # front of it or lies in one of its faces: the squares are drawn over the part
            # (the arrows' layer), and Fusion picks the face that was clicked (Luca
            # 2026-10-20). Squares are picked beside the part.
            # One pick serves both questions (nothing changes in the scene between them).
            info = _pick_under_mouse(self.view, position)
            if _part_under_mouse(self.view, position, info):
                return None
            depth = _depth_under_mouse(self.view, position, info)
            tol = 1e-4 * max(1.0, abs(best[1]))
            if depth is not None and depth <= best[1] + tol:
                return None  # a construction plane in front takes it
            return best[0]

        def _moved(self, info):
            try:
                role = self.front_plane_at(info["Position"])
                self.light(role)
            except Exception as exc:
                warn("plane hover: %s" % exc)

        def _button(self, info):
            try:
                if info.get("Button") != "BUTTON1" or info.get("State") != "DOWN":
                    return
                role = self.front_plane_at(info["Position"])
                if role is not None:
                    import time

                    from . import selection_ui

                    self.last_click = time.time()
                    selection_ui.press_used()
                    plane = self.objects[role]
                    QtCore.QTimer.singleShot(0, lambda: self.on_pick(plane))
            except Exception as exc:
                warn("plane pick: %s" % exc)

        def clicked_recently(self, seconds=0.6):
            import time

            return time.time() - getattr(self, "last_click", 0.0) < seconds

    return OriginPlanes


def _square_depth(picker, position):
    """Distance along the mouse ray to the nearest origin square of `picker` under the
    mouse (sketch_ui.PlanePicker), or None."""
    from .profile_pick import ray_plane

    best = None
    for role in picker.objects:
        base, normal, u, v = picker._frame(role)
        hit = ray_plane(picker.view, position, base, normal)
        if hit is None:
            continue
        point, t = hit
        if picker.on_square(role, point - base):
            if best is None or t < best:
                best = t
    return best


def construction_in_front(picker, position):
    """True when a construction plane is what the mouse points at, in front of the origin
    square behind it: the click is the construction plane's."""
    try:
        view = picker.view
        info = view.getObjectInfo(tuple(position))
        if not info or not info.get("Object"):
            return False
        doc = App.ActiveDocument
        top = doc.getObject(info["Object"]) if doc is not None else None
        if top is None:
            return False
        obj, _short = _resolve_gate(top, str(info.get("Component", "")))
        if obj is None or obj.TypeId not in construct.PLANE_TYPES:
            return False
        square = _square_depth(picker, tuple(position))
        if square is None:
            return True
        depth = _depth_under_mouse(view, tuple(position))
        return depth is not None and depth <= square + 1e-6
    except Exception as exc:
        warn("construction plane pick: %s" % exc)
        return False


def _install_sketch_plane_pick():
    """Create Sketch waits with the three origin squares (sketch_ui.PlanePicker), which leave
    a click to whatever is in front of them only when that is a face of the part. A
    construction plane in front of a square (an Offset Plane above the part, with the YZ
    square behind it) lost the click to the square: the sketch went onto the origin plane.
    While Create Sketch waits, a construction plane in front now takes the click like a face
    (FreeCAD's selection then hands it to Create Sketch). Installed once, from here, so the
    construction geometry this module makes is usable by Create Sketch."""
    try:
        from . import sketch_ui, taskui
    except Exception as exc:
        warn("Create Sketch on construction planes: %s" % exc)
        return
    picker = sketch_ui.PlanePicker
    if getattr(picker, "_fission180_construction_planes", False):
        return
    original = picker._geometry_at

    def _geometry_at(self, position):
        if original(self, position):
            return True
        if not isinstance(taskui.current(), sketch_ui.SketchPicker):
            return False
        return construction_in_front(self, position)

    picker._geometry_at = _geometry_at
    picker._fission180_construction_planes = True


def _origin_features(body):
    found = {}
    if body is None:
        return found
    try:
        for feature in body.Origin.OriginFeatures:
            found[getattr(feature, "Role", "") or feature.Name] = feature
    except Exception:
        pass
    return found


def _size_of(body):
    try:
        box = body.Shape.BoundBox
        if body.Shape.isNull() or not body.Shape.Solids:
            return 50.0
        return max(10.0, box.DiagonalLength)
    except Exception:
        return 50.0


class ConstructPanel(bodypick.Tones, pickpanel.PickPanel):
    """One CONSTRUCT entry's dialog (see the module text)."""

    last = None

    @property
    def field(self):
        """The dialog's value box (the name the first CONSTRUCT dialogs used; other dialogs'
        tests and code still type into `panel.field`)."""
        return self.distance if self.distance is not None else self.angle

    def __init__(self, doc, key, datum=None, initial=()):
        self.key = key
        self.spec = construct.SPECS[key]
        self.title = self.spec["label"]
        self.icon = ICONS.get(key, "point")
        name = tr("Edit {title}", title=datum.Label) if datum is not None else self.title
        super().__init__(doc, name)
        ConstructPanel.last = self
        self.datum = datum
        self.editing = datum is not None
        self.inputs = self.spec["inputs"]
        self.picks = [None] * len(self.inputs)
        self.active = 0
        start = construct.default_values(key)
        self.values = design_units.start_values(start, ("distance",), doc)
        self.values["extent"] = "distance"  # Offset Plane's Extent (Distance / To Object)
        if datum is None:
            # (extrude-2) a new Offset Plane counts Fusion's way on the Front plane: plus is
            # +Y (construct.offset_side); a plane being edited keeps what it was made with
            self.values["front"] = True
        self.formulas = {}
        self.formula_errors = {}  # value box -> why what was typed there is no value
        self.work_body = commands.find_body()
        self.handle = None
        self.handle_key = None
        self.snap = None  # drag_snap.DragSnap of Offset Plane's arrow
        # Fusion shows the value beside the blue handle (the offset, the angle, the place
        # along the path); typed there it is taken like the dialog's field.
        self.value_boxes = ValueBoxes(self)
        self.overlays = {}
        self.error = ""
        self.boxes = []
        self._formula_inputs = []
        self._repick = None
        if datum is not None:
            info = construct.read(datum)
            if info is not None:
                _key, refs, points, values, formulas = info
                boxes = list(range(len(self.picks)))
                if key == "UCS":  # (its axes are optional, each by itself)
                    boxes = [0] + [{"z": 1, "x": 2}[slot] for slot in values.get("slots", "")]
                for i, ref in zip(boxes, refs):
                    point = points[boxes.index(i)] if boxes.index(i) < len(points) else None
                    self.picks[i] = (ref[0], ref[1], point)
                self.values.update(values)
                self.formulas.update(formulas)
                if key == "OffsetPlane":
                    self.values["extent"] = construct.offset_extent(refs)
            self.work_body = construct.owner_body(datum) or self.work_body
        self._build()
        if datum is None:
            for obj, short, point in initial:
                self._place(obj, short, point, initial=True)
        self.active = self._first_empty()
        if self.active is None:
            self.active = max(i for i in range(len(self.inputs)) if self._live(i))
        self.start_picking()
        if self.editing:
            # The construction being edited never takes a click, also while it waits for a
            # new pick (it lost what it was on): it stands in front of the part, and the
            # origin square behind it got the click meant for the face under it.
            self._not_pickable()
        self._install_gate()
        self._show_boxes()
        self._update_overlays()
        self._prompt()
        self._apply_now()

    # -- the dialog ------------------------------------------------------------------------
    def _build(self):
        self.message.setObjectName("Fission180Construct_message")
        self.extent = None
        for i, spec in enumerate(self.inputs):
            if spec.get("when") and self.extent is None and self.spec.get("extents"):
                # Fusion's Extent row sits between the plane and what it reaches to.
                self.extent = pickpanel.combo(self.spec["extents"], self.values["extent"])
                self.extent.setObjectName("Fission180Construct_extent")
                self.extent.currentIndexChanged.connect(self._extent_changed)
                self.layout.addRow(tr("Extent"), self.extent)
            empty = tr("Select") if not spec["optional"] or spec.get("when") else tr("Select (optional)")
            box = hole_common.SelectionField(self, i, empty)
            box.button.setObjectName("Fission180Construct_input%d" % i)
            box.button.setToolTip(tr("Click {what} in the design", what=spec["hint"]))
            box.clear.setObjectName("Fission180Construct_clear%d" % i)
            self.boxes.append(box)
            self.layout.addRow(spec["name"], box.widget)
        self.distance = self.angle = self.fraction = self.path_type = None
        self.distance_stack = None
        self.sizes = {}  # a User Coordinate System's offsets and angles
        kind = self.spec["value"]
        if kind == "distance":
            self.distance = DistanceField(self.values["distance"], on_change=self._typed_distance)
            self.distance.widget.setObjectName("Fission180Construct_distance")
            self.layout.addRow(tr("Distance"), self.distance.widget)
            self._formula_inputs.append(preview.FormulaInput(self, "distance", self.distance))
            if self.formulas.get("distance"):
                self._show_formula(self.distance, self.formulas["distance"])
        elif kind == "angle":
            self.angle = DistanceField(
                self.values["angle"], unit="deg", on_change=self._typed_angle
            )
            self.angle.widget.setObjectName("Fission180Construct_angle")
            self.layout.addRow(tr("Angle"), self.angle.widget)
            self._formula_inputs.append(preview.FormulaInput(self, "angle", self.angle))
            if self.formulas.get("angle"):
                self._show_formula(self.angle, self.formulas["angle"])
        elif kind == "path":
            self.path_type = pickpanel.combo(DISTANCE_TYPES, self.values["distance_type"])
            self.path_type.setObjectName("Fission180Construct_distance_type")
            self.path_type.currentIndexChanged.connect(self._type_changed)
            self.layout.addRow(tr("Distance Type"), self.path_type)
            # (a parameter or a formula too: "share / 2")
            self.fraction = curve_pick.RatioBox(self.values["fraction"], formulas=True)
            self.fraction.setObjectName("Fission180Construct_fraction")
            self.fraction.valueChanged.connect(self._typed_fraction)
            self.distance = DistanceField(self.values["distance"], on_change=self._typed_distance)
            self.distance.widget.setObjectName("Fission180Construct_distance")
            self.distance_stack = QtWidgets.QStackedWidget()
            self.distance_stack.addWidget(self.fraction)
            self.distance_stack.addWidget(self.distance.widget)
            height = max(
                self.fraction.sizeHint().height(), self.distance.widget.sizeHint().height()
            )
            self.distance_stack.setFixedHeight(height)
            self.layout.addRow(tr("Distance"), self.distance_stack)
            self._formula_inputs += [
                preview.FormulaInput(self, "distance", self.distance),
                preview.FormulaInput(self, "fraction", curve_pick.RatioField(self.fraction)),
            ]
            self._show_path_type()
        elif kind == "frame":
            self.sizes = {}
            for name, label, prop, what in construct.FRAME_VALUES:
                unit = "deg" if what == "angle" else "mm"
                field = self.sizes[name] = DistanceField(
                    self.values[name],
                    unit=unit,
                    on_change=lambda value, name=name: self._typed_size(name, value),
                )
                field.widget.setObjectName("Fission180Construct_%s" % name)
                self.layout.addRow(label, field.widget)
                self._formula_inputs.append(preview.FormulaInput(self, name, field))
                if self.formulas.get(name):
                    self._show_formula(field, self.formulas[name])
        # Fusion shows a formula in its value box; FreeCAD's number box can only show the
        # value, so what follows a parameter is listed under the boxes (as in Revolve).
        self.formula_label = QtWidgets.QLabel("")
        self.formula_label.setObjectName("Fission180Construct_formulas")
        self.formula_label.setWordWrap(True)
        self.layout.addRow(self.formula_label)
        self._show_formulas()
        self._enter_sum = EnterAfterSum(self, [self.distance, self.angle, *self.sizes.values()])
        self.finish_layout()

    def _show_formula(self, field, text):
        try:
            from .compat import QtWidgets as W

            edit = field.widget.findChild(W.QLineEdit)
            if edit is not None:
                edit.setToolTip(tr("Formula: {formula}", formula=text))
        except Exception:
            pass

    FORMULA_NAMES = {"distance": tr("Distance"), "angle": tr("Angle"), "fraction": tr("Distance")}
    FORMULA_NAMES.update({name: label for name, label, _p, _k in construct.FRAME_VALUES})

    def _show_formulas(self):
        """List the values that follow a parameter or formula ("Distance = gap")."""
        label = getattr(self, "formula_label", None)
        if label is None:
            return
        rows = [
            tfmt("{name} = {formula}", name=self.FORMULA_NAMES.get(k, k), formula=v)
            for k, v in sorted(self.formulas.items())
            if v
        ]
        label.setText(tjoin("\n", rows))
        label.setVisible(bool(rows))

    def _show_path_type(self):
        if self.distance_stack is None:
            return
        physical = self.values["distance_type"] == "physical"
        self.distance_stack.setCurrentIndex(1 if physical else 0)

    def _show_boxes(self):
        for i, box in enumerate(self.boxes):
            pick = self.picks[i]
            box.set_text(construct.describe(pick[0], pick[1]) if pick else "")
            box.set_active(i == self.active and not self._closed)
            live = self._live(i)
            box.widget.setVisible(live)
            label = self.layout.labelForField(box.widget)
            if label is not None:
                label.setVisible(live)
        if self.extent is not None and self.distance is not None:
            by_distance = self.values.get("extent") != "object"
            self.distance.widget.setVisible(by_distance)
            label = self.layout.labelForField(self.distance.widget)
            if label is not None:
                label.setVisible(by_distance)

    def _live(self, index):
        """Whether selection box `index` is in use: Offset Plane's Object box only with
        Extent To Object."""
        when = self.inputs[index].get("when")
        return when is None or self.values.get("extent") == when

    def _needed(self, index):
        spec = self.inputs[index]
        return self._live(index) and (not spec["optional"] or bool(spec.get("when")))

    @_safe
    def _extent_changed(self, *_):
        extent = self.extent.currentData()
        if extent == self.values.get("extent"):
            return
        if extent == "distance":
            # Back to Distance: the plane stays where the point put it, the box shows how far.
            try:
                refs, _points = self.refs()
                if len(refs) > 1:
                    origin, normal = construct.plane_of(refs[0])
                    gap = (construct.point_of(refs[1]) - origin).dot(normal)
                    gap *= construct.offset_side(refs[:1], self.values)
                    self.values["distance"] = gap
                    self.formulas.pop("distance", None)
                    if self.distance is not None:
                        self.distance.set_value(gap)
            except Exception:
                pass
        self.values["extent"] = extent
        for i in range(len(self.inputs)):
            if not self._live(i):
                self.picks[i] = None  # To Object off: the point no longer counts
        self.error = ""
        following = self._first_empty()
        if following is not None:
            self.active = following
        self._remove_handle()
        self._sync()
        self._show_boxes()
        self._update_overlays()
        self._prompt()
        self.schedule()

    def _prompt(self):
        if self.formula_errors:
            self.say("⚠ %s" % next(iter(self.formula_errors.values())))
            return
        if self.error:
            self.say(self.error)
            return
        if not self._complete():
            spec = self.inputs[self.active] if self.active is not None else None
            if spec is not None:
                self.hint(tr("Click {what}.", what=spec["hint"]))
            return
        self.hint(self.snap.words(self.values["distance"]) if self.snap is not None else "")

    def _complete(self):
        return all(self.picks[i] is not None for i in range(len(self.inputs)) if self._needed(i))

    def _first_empty(self):
        for i, pick in enumerate(self.picks):
            if pick is None and self._needed(i):
                return i
        for i, pick in enumerate(self.picks):
            if pick is None and self._live(i):
                return i
        return None

    def refs(self):
        refs, points = [], []
        for i, pick in enumerate(self.picks):
            if pick is None or not self._live(i):
                continue
            refs.append((pick[0], pick[1]))
            points.append(pick[2])
        if self.key == "UCS":
            self.values["slots"] = "".join(s for i, s in ((1, "z"), (2, "x")) if self.picks[i])
        return construct.on_original(self.work_body, refs, points)

    # -- selection boxes (hole_common.SelectionField calls these) --------------------------
    @_safe
    def activate(self, index):
        self.active = int(index)
        self._repick = self.active
        self._show_boxes()
        self._update_overlays()
        self._prompt()

    @_safe
    def clear_field(self, index):
        index = int(index)
        self.picks[index] = None
        self.active = index
        self.error = ""
        self._sync()
        self._show_boxes()
        self._update_overlays()
        self.schedule()

    # -- picking -----------------------------------------------------------------------------
    def _install_gate(self):
        """PickPanel's gate only sees the last part of FreeCAD's path; a construction plane
        inside a body is reported as the body plus "Plane001.Plane": resolve it."""
        try:
            if self.gate is not None:
                hole_common.remove_gate(self.gate)
            self.gate = _Gate(self)
            Gui.Selection.addSelectionGate(self.gate)
        except Exception as exc:
            warn("%s: selection filter unavailable: %s" % (self.title, exc))
            self.gate = None

    def _own(self, obj):
        """The preview (or the construction being edited) and its helper: never a pick."""
        if obj is None or self.datum is None or not construct.alive(self.datum):
            return False
        if obj is self.datum:
            return True
        helper = construct.helper_of(self.datum)
        return helper is not None and obj is helper

    def _is_pick(self, obj, short):
        for pick in self.picks:
            if pick is not None and pick[0] is obj and pick[1] == short:
                return True
        return False

    def allow(self, obj, short):
        obj, short = construct.normalize_pick(obj, short)
        if obj is None or self._own(obj):
            return False
        if self._is_pick(obj, short):
            return True
        if self.active is None:
            return False
        if construct.is_helper(obj) or obj.TypeId == "PartDesign::Body":
            return False
        return construct.fits(self.key, self.active, obj, short)

    def shown(self):
        out = []
        for pick in self.picks:
            if pick is None or not construct.alive(pick[0]):
                continue
            out.append((pick[0], [pick[1]] if pick[1] else []))
        return out

    def _overlay_busy(self):
        for overlay in self.overlays.values():
            recent = getattr(overlay, "clicked_recently", None)
            if recent is not None and recent():
                return True
        return False

    def picks_changed(self, added, dropped):
        if handles3d.just_used() or (self.handle is not None and self.handle.busy()):
            return False  # the press or release was the handle's, not a pick
        changed = False
        for obj, short, _point in dropped:
            obj, short = construct.normalize_pick(obj, short)
            for i, pick in enumerate(self.picks):
                if pick is not None and pick[0] is obj and pick[1] == short:
                    self.picks[i] = None
                    self.active = i
                    changed = True
        if self._overlay_busy():
            added = []  # FreeCAD's selection of what is behind the origin square / axis
        for obj, short, point in added:
            if self._place(obj, short, point):
                changed = True
        if changed:
            self.error = ""
            self._repick = None
            self._show_boxes()
            self._update_overlays()
        return changed

    def _place(self, obj, short, point, initial=False):
        """Put a pick in the blue box (or the first empty box it fits). True if placed."""
        obj, short = construct.normalize_pick(obj, short)
        if obj is None or self._own(obj) or self._is_pick(obj, short):
            return False
        order = []
        if self.active is not None and self._live(self.active):
            order.append(self.active)
        order += [
            i for i, p in enumerate(self.picks) if p is None and i not in order and self._live(i)
        ]
        for i in order:
            fitted = construct.as_input(self.key, i, obj, short)
            if fitted is None:
                continue
            if self.picks[i] is not None and i != self.active:
                continue
            if self._is_pick(*fitted):
                return False
            point = App.Vector(point) if point is not None else None
            self.picks[i] = (fitted[0], fitted[1], point)
            following = self._first_empty()
            self.active = following if following is not None else i
            return True
        if not initial:
            commands.tell(tr("That does not fit {command}: pick {what}.", command=self.title, what=self._wanted()))
        return False

    def _wanted(self):
        if self.active is None:
            return tr("something else")
        return self.inputs[self.active]["hint"]

    @_safe
    def _overlay_pick(self, obj):
        if self._closed:
            return
        if self._place(obj, "", None):
            self.error = ""
            self._repick = None
            self._sync()
            self._show_boxes()
            self._update_overlays()
            self.schedule()

    # -- origin planes, axes and point to click --------------------------------------------
    def _update_overlays(self):
        """The origin planes / axes / point are drawn while the blue box waits for a pick
        (empty, or clicked to pick it again), like Fusion offers them then."""
        kinds = set()
        if self.active is not None and not self._closed:
            if self.picks[self.active] is None or self._repick == self.active:
                kinds = set(self.inputs[self.active]["kinds"])
        want = {
            "planes": "plane" in kinds,
            "axes": "line" in kinds,
            "point": "point" in kinds,
        }
        self._pick_through()
        for name, on in want.items():
            if on and name not in self.overlays:
                try:
                    self.overlays[name] = self._make_overlay(name)
                except Exception as exc:
                    warn("%s: origin %s unavailable: %s" % (self.title, name, exc))
            elif not on and name in self.overlays:
                overlay = self.overlays.pop(name)
                try:
                    overlay.remove()
                except Exception:
                    pass

    def _make_overlay(self, name):
        view = Gui.ActiveDocument.ActiveView
        body = self.work_body or commands.find_body()
        if name == "planes":
            cls = _origin_planes_class()
            picker = cls(view, body, self._overlay_pick)
            picker.takes = self._takes_under
            return picker
        origin = _origin_features(body)
        place = body.getGlobalPlacement() if body is not None else App.Placement()
        size = _size_of(body) * 0.75
        if name == "axes":
            from .revolve_ui import AxisPicker

            lines = []
            for role, key in (("X_Axis", "X"), ("Y_Axis", "Y"), ("Z_Axis", "Z")):
                feature = origin.get(role)
                if feature is None:
                    continue
                direction = feature.getGlobalPlacement().Rotation.multVec(App.Vector(1, 0, 0))
                lines.append(
                    (feature, key, place.Base - direction * size, place.Base + direction * size)
                )
            return AxisPicker(view, lines, self._overlay_pick, competing=self._takes_under)
        feature = origin.get("Origin")
        dots = [(feature, place.Base, ORIGIN_DOT)] if feature is not None else []
        # one size on the screen at every zoom (marker_core), as it is clicked
        return handles3d.PointDots(
            view, dots, self._overlay_pick, pixels=marker_core.BALL_RADIUS_PX
        )

    def _takes_under(self, position):
        """True when what FreeCAD picks under the mouse can go into the blue box (or is a
        pick, to drop it): it then gets the click. Anything else does not compete with the
        origin squares / axes drawn to click (Fusion picks through it)."""
        try:
            info = Gui.ActiveDocument.ActiveView.getObjectInfo(tuple(position))
            if not info or not info.get("Object"):
                return False
            top = self.doc.getObject(info["Object"])
            if top is None:
                return False
            obj, short = _resolve_gate(top, str(info.get("Component", "")))
            return bool(self.allow(obj, short))
        except Exception:
            return False

    def _pick_through(self):
        """Construction planes, axes and points the blue box cannot take let the clicks
        through to what is behind them, like Fusion (a big construction plane in front of
        the corner a Point at Vertex waits for, an axis in front of a plane). Put back when
        the box changes and when the dialog closes."""
        looks = getattr(self, "_through", None)
        if looks is None:
            looks = self._through = pickpanel.Looks()
        looks.restore()
        if self._closed or self.active is None:
            return
        try:
            for obj in self.doc.Objects:
                if obj.TypeId not in construct.DATUM_TYPES or self._own(obj):
                    continue
                vobj = obj.ViewObject
                if vobj is None or not vobj.Visibility or self.allow(obj, ""):
                    continue
                for node in pickpanel.nodes(vobj.RootNode, "SoPickStyle"):
                    looks.set(node, "style", node.UNPICKABLE)
        except Exception as exc:
            warn("%s: construction geometry stays in the way: %s" % (self.title, exc))

    def _remove_overlays(self):
        for overlay in self.overlays.values():
            try:
                overlay.remove()
            except Exception:
                pass
        self.overlays = {}
        looks = getattr(self, "_through", None)
        if looks is not None:
            looks.restore()

    # -- values ------------------------------------------------------------------------------
    @_safe
    def _typed_distance(self, value):
        self.values["distance"] = float(value)
        self.formulas.pop("distance", None)
        if self.handle_key == "distance" and self.handle is not None:
            self.handle.set_value(value)
        self._path_moved()
        self.schedule()

    @_safe
    def _typed_size(self, name, value):
        self.values[name] = float(value)
        self.formulas.pop(name, None)
        self.schedule()

    @_safe
    def _typed_angle(self, value):
        self.values["angle"] = float(value)
        self.formulas.pop("angle", None)
        if self.handle_key == "angle" and self.handle is not None:
            self.handle.set_angle(value)
        self.schedule()

    @_safe
    def _typed_fraction(self, value):
        self.values["fraction"] = float(value)
        self.formulas.pop("fraction", None)
        self._path_moved()
        self.schedule()

    @_safe
    def _type_changed(self, *_):
        kind = self.path_type.currentData()
        if kind == self.values["distance_type"]:
            return
        edge = self._path_edge()
        length = edge.Length if edge is not None else 0.0
        if kind == "physical":
            self.values["distance"] = self.values["fraction"] * length
            self.distance.set_value(self.values["distance"])
        elif length > 0:
            self.values["fraction"] = max(0.0, min(1.0, self.values["distance"] / length))
            self.fraction.blockSignals(True)
            self.fraction.setValue(self.values["fraction"])
            self.fraction.blockSignals(False)
        self.values["distance_type"] = kind
        for key in ("distance", "fraction"):
            self.formulas.pop(key, None)
            self.formula_errors.pop(key, None)
        self._attach_box()  # the box now shows the field of the new Distance Type
        self._show_path_type()
        self.schedule()

    # preview.FormulaInput calls these
    def formula_typed(self, key, text, value):
        self.formula_errors.pop(key, None)
        self.formulas[key] = text
        self.values[key] = float(value)
        if self.handle is not None and self.handle_key == key:
            if key == "angle":
                self.handle.set_angle(value)
            else:
                self.handle.set_value(value)
        if key == "fraction":
            self._path_moved()
        self.schedule()

    def formula_cleared(self, key):
        had_error = self.formula_errors.pop(key, None) is not None
        if self.formulas.pop(key, None) is not None:
            self.schedule()
        elif had_error:
            self._prompt()

    def formula_failed(self, key, message):
        """A value box holds something that is no value ("gap +"): Fusion keeps the dialog
        open (also on Enter or OK) until it is put right; the preview keeps the last good
        value. Before, Enter closed the dialog with that old value without a word."""
        self.formula_errors[key] = message
        self._prompt()

    # -- handles -----------------------------------------------------------------------------
    def _remove_handle(self):
        if self.handle is not None:
            try:
                self.handle.remove()
            except Exception:
                pass
        self.handle = None
        self.handle_key = None
        snap, self.snap = self.snap, None
        if snap is not None:
            snap.remove()

    def _handle_size(self):
        return max(4.0, 0.2 * _size_of(self.work_body))

    def _update_handle(self):
        """Make (or move) the blue handle for the inputs picked now."""
        kind = self.spec["value"]
        if kind in (None, "frame") or not self._complete() or self.error:
            self._remove_handle()
            return
        if self.values.get("extent") == "object":
            self._remove_handle()  # To Object: the point sets the distance, no arrow
            return
        refs, points = self.refs()
        signature = (kind, tuple((r[0].Name, r[1]) for r in refs))
        if self.handle is not None and getattr(self, "_handle_for", None) == signature:
            return
        self._remove_handle()
        self._handle_for = signature
        size = self._handle_size()
        if self.key == "OffsetPlane":
            origin, normal = construct.plane_of(refs[0])
            self.handle = handles3d.LinearHandle(
                origin,
                normal * construct.offset_side(refs, self.values),
                self.values["distance"],
                size,
                on_drag=self._dragged_distance,
                on_release=self._released_distance,
            )
            self.handle_key = "distance"
            self.snap = drag_snap.DragSnap(own=self._own)  # (its own picture is no target)
        elif kind == "angle":
            centre, axis, zero, radius = self._angle_frame(refs, points)
            self.handle = handles3d.angle_handle(
                centre,
                axis,
                zero,
                radius,
                self.values["angle"],
                size * 0.6,
                on_drag=self._dragged_angle,
                on_release=self._dragged_angle,
            )
            self.handle_key = "angle"
        elif kind == "path":
            edge = self._path_edge()
            if edge is None:
                return
            u = construct.path_parameter(edge, self.values)
            self.handle = handles3d.PathHandle(
                edge, u, size, on_drag=self._dragged_path, on_release=self._dragged_path
            )
            self.handle_key = "path"
        self._attach_box()

    def _attach_box(self):
        """The handle's value box: the Distance (or Angle) field's text, or the place along
        the path as a fraction while Distance Type is Proportional."""
        if self.handle is None or self._closed:
            return
        key = self.handle_key
        if key == "path" and self.values.get("distance_type") != "physical":
            spin = self.fraction
            self.value_boxes.attach(self.handle, "fraction", spin.text, self._box_fraction)
            return
        name = "angle" if key == "angle" else "distance"
        field = self.angle if name == "angle" else self.distance
        if field is None:
            return
        self.value_boxes.attach(
            self.handle,
            name,
            lambda: field.widget.text(),
            lambda text: self._box_typed(name, text),
        )

    def _box_typed(self, key, text):
        if self._closed:
            return
        for formula in self._formula_inputs:
            if formula.key == key:
                formula.take(text)
                return

    def _box_fraction(self, text):
        if self._closed or self.fraction is None:
            return
        self.message.setText("")
        self._box_typed("fraction", text)

    def _angle_frame(self, refs, points):
        """(centre, axis, zero direction, radius) of the angle handle: the ball stays in the
        plane (Plane at Angle) or just outside the round face (Tangent Plane)."""
        if self.key == "PlaneAtAngle":
            p, d, length = construct.angle_line(refs[0])
            d = construct.turned_axis(self.datum, d)
            n0 = construct.zero_normal(refs[0], d)
            zero = n0.cross(d)
            radius = max(self._handle_size() * 2.0, (length or 0.0) * 0.35)
            return p, d, zero, radius
        face = construct.face_of(refs[0])
        centre, axis, kind = construct.revolution_of(refs[0])
        axis = construct.turned_axis(self.datum, axis)
        u, v = construct._face_point(face, points[0] if points else None)
        p0 = face.valueAt(u, v)
        foot = centre + axis * (p0 - centre).dot(axis)
        radial = p0 - foot
        if radial.Length < 1e-9:
            radial = construct.any_perpendicular(axis)
        r = radial.Length
        radial.normalize()
        return foot, axis, radial, r + self._handle_size() * 1.2

    def _path_edge(self):
        refs, _points = self.refs()
        if not refs:
            return None
        try:
            return construct.edge_of(refs[0])
        except construct.ConstructError:
            return None

    @_safe
    def _released_distance(self, value):
        self._dragged_distance(value, True)

    @_safe
    def _dragged_distance(self, value, released=False):
        found = self.snap.at(self.handle, value, released) if self.snap is not None else None
        if found is not None:
            value = found[0]  # level with what the mouse is over, exactly
            self.handle.set_value(value)
        else:
            value = round(float(value), 3)
        self.values["distance"] = value
        self.formulas.pop("distance", None)
        self.formula_errors.pop("distance", None)  # the arrow gave the box a value
        if self.distance is not None:
            self.distance.set_value(value)
        self.schedule()

    @_safe
    def _dragged_angle(self, value):
        value = round(float(value), 2)
        self.values["angle"] = value
        self.formulas.pop("angle", None)
        self.formula_errors.pop("angle", None)
        if self.angle is not None:
            self.angle.set_value(value)
        self.schedule()

    @_safe
    def _dragged_path(self, parameter):
        edge = self._path_edge()
        if edge is None:
            return
        first = edge.FirstParameter
        try:
            s = edge.Curve.length(first, float(parameter)) if parameter > first else 0.0
        except Exception:
            s = 0.0
        length = edge.Length
        if self.values["distance_type"] == "physical":
            self.values["distance"] = design_units.dragged(s, self.doc)
            self.distance.set_value(self.values["distance"])
            self.formulas.pop("distance", None)
            self.formula_errors.pop("distance", None)
        else:
            self.values["fraction"] = round(s / length, 4) if length > 0 else 0.0
            self.formulas.pop("fraction", None)
            self.formula_errors.pop("fraction", None)
            self.fraction.blockSignals(True)
            self.fraction.setValue(self.values["fraction"])
            self.fraction.blockSignals(False)
        self.schedule()

    def _path_moved(self):
        if self.handle_key != "path" or self.handle is None:
            return
        edge = self._path_edge()
        if edge is None:
            return
        try:
            self.handle.set_value(construct.path_parameter(edge, self.values))
        except construct.ConstructError:
            pass

    # -- the construction itself -------------------------------------------------------------
    def schedule(self):
        if not self._closed:
            self._show_formulas()  # every change of a value comes through here
            # The shared pace (taskui.Panel.schedule): restarting the one-shot timer on every
            # 30 ms poll of a dragged arrow put the plane off until the mouse stopped (Luca:
            # "construction planes don't update in real time").
            super().schedule()

    def _preview(self):
        self._apply_now()

    def _apply_now(self):
        """Build or update the construction for what the dialog holds now."""
        if self._closed:
            return
        if self.doc.Recomputing:
            QtCore.QTimer.singleShot(200, self.schedule)
            return
        refs, points = self.refs()
        if not self._complete():
            self.error = ""
            self._remove_handle()
            if self.datum is not None and not self.editing and construct.alive(self.datum):
                self._looks.restore()
                construct.delete(self.datum)
                self.datum = None
                preview.recompute(self.doc)
            self._prompt()
            return
        try:
            construct.compute(self.key, refs, points, self.values)
        except construct.ConstructError as exc:
            self.error = str(exc)
            self._remove_handle()
            self._prompt()
            return
        self.error = ""
        if self.datum is None or not construct.alive(self.datum):
            self.datum = construct.make(self.work_body, self.key, refs, self.values, points)
            if self.formulas:
                construct.update(self.datum, self.key, refs, self.values, points, self.formulas)
        else:
            construct.update(self.datum, self.key, refs, self.values, points, self.formulas)
        preview.recompute(self.doc)
        self._not_pickable()
        problem = construct.failure(self.datum)
        if problem:
            self.error = problem
        self._update_handle()
        self._prompt()

    def _not_pickable(self):
        """The construction being made is drawn over the part: clicks go through it to what
        is behind (Fusion's preview never takes a click)."""
        if self.datum is None or self.datum.ViewObject is None:
            return
        tag = "unpickable:" + self.datum.Name
        if self._looks.done(tag):
            return
        try:
            for node in pickpanel.nodes(self.datum.ViewObject.RootNode, "SoPickStyle"):
                self._looks.set(node, "style", node.UNPICKABLE)
        except Exception as exc:
            warn("%s: preview stays clickable: %s" % (self.title, exc))

    # -- OK / Cancel -------------------------------------------------------------------------
    def accept(self):
        if self._closed:
            return True
        try:
            self._timer.stop()
            self._apply_now()
            if not self._complete() or self.formula_errors:
                self._prompt()
                return False
            if self.error or self.datum is None:
                self.say(self.error or tr("Select {what}.", what=self._wanted()))
                return False
            problem = construct.failure(self.datum)
            if problem:
                self.say(problem)
                return False
            datum = self.datum
            done = self.finish_ok()
            log("%s: %s made" % (self.title, datum.Label))
            return done
        except Exception as exc:
            warn("%s OK: %s" % (self.title, exc))
            self.say("⚠ %s" % exc)
            return False

    def feature(self):
        return self.datum

    def cleanup(self):
        self._remove_handle()
        self.value_boxes.discard()
        self._remove_overlays()
        enter = getattr(self, "_enter_sum", None)
        if enter is not None:
            enter.remove()
            self._enter_sum = None
        for fi in self._formula_inputs:
            fi.panel = None
        self._formula_inputs = []
        super().cleanup()
        self._show_boxes()


# -- commands -----------------------------------------------------------------------------------
def start(key, picks=None):
    """Open the dialog of CONSTRUCT entry `key` (picks: what was selected, or the
    selection now)."""
    if picks is None:
        picks = hole_common.picks()
    if not commands.finish_open_dialog():
        return None
    if App.ActiveDocument is None:
        App.newDocument("Design")
    commands.ensure_body()
    panel = ConstructPanel(App.ActiveDocument, key, initial=picks)
    Gui.Control.showDialog(panel)
    log("%s started" % panel.title)
    return panel


def edit(datum):
    """Timeline / browser double-click on a construction: its own dialog again. A datum
    Fission 180's CONSTRUCT did not make opens FreeCAD's attachment panel."""
    from . import construct_pattern

    step = construct_pattern.step_of(datum)
    if step is not None:  # a pattern's copy: the pattern is what can be changed
        from . import pattern_ui

        return pattern_ui.edit(step)
    info = construct.read(datum)
    if info is None:
        Gui.ActiveDocument.setEdit(datum.Name)
        return None
    body = construct.owner_body(datum)
    if body is not None:
        pickpanel.activate(body)
    panel = ConstructPanel(datum.Document, info[0], datum=datum)
    Gui.Control.showDialog(panel)
    log("editing %s" % datum.Label)
    return panel


def _command_class(key):
    label = construct.SPECS[key]["label"]

    class ConstructCommand:
        def GetResources(self):
            return {
                "MenuText": label,
                "ToolTip": tr("{command} (select geometry before or after)", command=label),
                "Pixmap": ui_icon_path(ICONS.get(key, "point")),
            }

        def IsActive(self):
            return True

        def Activated(self):
            try:
                commands.after_positions(lambda: start(key))
            except Exception as exc:
                warn("%s failed to start: %s" % (label, exc))

    return ConstructCommand


def command_classes():
    return {"Fission180_Construct_" + key: _command_class(key) for key in construct.SPECS}


COMMANDS = command_classes()
EDITORS = {"PartDesign::Plane": edit, "PartDesign::Line": edit, "PartDesign::Point": edit}
EDITORS[construct.UCS_TYPE] = edit
_install_sketch_plane_pick()
