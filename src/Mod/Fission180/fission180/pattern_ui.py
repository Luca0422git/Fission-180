# SPDX-License-Identifier: LGPL-2.1-or-later
"""Rectangular Pattern, Circular Pattern and Pattern on Path with Fusion's dialogs
(Mirror, which shares this dialog, is in mirror_ui.py).

How it is used, like in Fusion:
  * Pattern Type: Bodies (the default, like every body tool: a click anywhere on the part
    takes its body; Luca, 2026-11-09: "when working with bodies, selections should always
    default to body"), Features (click steps in the timeline, or a face of the part: the
    step that made it is taken) or Faces (click every face of a hole or a boss). A step
    clicked in the timeline while the type is Bodies switches it to Features (a timeline
    step is a feature, never a body). Things selected before the command starts are taken
    at once (features, faces or a body: the type follows them).
  * A selection box is blue while it takes the clicks; click a box to make it the one.
    Directions and axes: click an edge, a flat face (its normal), a round face (its axis)
    or one of the origin axes, which are drawn while such a box waits.
  * The copies are previewed live. The blue arrows drag the distances (Rectangular: the
    Distance of each direction, Extent or Spacing as the Distance Type says; Pattern on
    Path), the curved handle (a white disc on an arc) the Total Angle (Circular, every
    Type: dragged off 360 in Full it becomes an Angle pattern, as far round as it is
    dragged: 360, 180, 90...). Typed values move the handles.
  * Values take parameters and formulas. Problems are said in the dialog; OK waits for a
    fix. Esc / Cancel leave the model as it was; the whole pattern is one undo step.
  * Double-click the pattern in the timeline to change it.
Geometry and the FreeCAD features behind each choice: pattern.py.
"""

import math
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import commands, log, origin_look, pattern, pattern_core, pattern_light, pattern_progress
from . import design_units
from . import shape_id, transactions
from . import preview, ui_icon_path, warn
from . import hole_common as common
from . import edge_kind, profile_pick, selection_ui, surface_analysis
from . import typed_number
from .compat import QtCore, QtGui, QtWidgets
from .pattern_core import PatternError, default_distance
from .taskui import ArrowDragger, DistanceField, Panel, ValueBoxes
from .neon_scene_core import Live
from . import curve_pick
from .i18n import known_text, shown, tfmt, tjoin, tr, trn

PATTERN_TYPES = [
    (tr("Faces"), "faces"),
    (tr("Bodies"), "bodies"),
    (tr("Features"), "features"),
    (tr("Components"), "components"),
    (tr("Construction Geometry"), "construction"),
]
DEFAULT_TYPE = "bodies"  # a new pattern / mirror starts with Bodies (Luca, 2026-11-09)
DISTRIBUTIONS = [(tr("Extent"), "extent"), (tr("Spacing"), "spacing")]
# Pattern on Path also: a copy at every point of the path (its points say how many and where)
PATH_DISTRIBUTIONS = DISTRIBUTIONS + [(tr("Path Points"), "points")]
DIRECTION_TYPES = [(tr("One Direction"), "one"), (tr("Symmetric"), "symmetric")]
CIRCULAR_TYPES = [(tr("Full", about="extent type: a full turn"), "full"), (tr("Angle"), "angle"), (tr("Symmetric"), "symmetric")]
ORIENTATIONS = [(tr("Identical", about="copies that all stand the same way"), "identical"), (tr("Path Direction"), "path")]
OPERATIONS = [(tr("Join"), "join"), (tr("New Body"), "new_body")]
COMPUTE = [(tr("Optimized"), "optimized"), (tr("Identical"), "identical"), (tr("Adjust"), "adjust")]
COMPUTE_TIPS = {
    "optimized": tr("Identical copies, fastest"),
    "identical": tr("Identical copies of the feature's result"),
    "adjust": tr("Every copy computed again where it lands (an extrude, a hole or a "
    "revolve To Object ends on the object at every copy, its rounds go with it); slowest"),
}
AXES = ("X_Axis", "Y_Axis", "Z_Axis")
AXIS_COLORS = {key: origin_look.axis_colour(key) for key in AXES}  # X red, Y green, Z blue
PICKED = Live((0.12, 0.53, 0.90), "pick")
REF = Live((1.0, 0.62, 0.15), "rail")  # the picked direction / axis, drawn orange over the part
OVERLAY_CLICK_S = 0.6  # a click the axis/plane overlay took: the selection it makes is ignored
CROWDED_NOTE = tr("They lie over each other: building them can take minutes.")

pattern_progress.install()  # a long build of copies shows its progress


def _construction(obj, sub):
    """The construction plane, axis, point or coordinate system a pick means, or None."""
    from . import construct

    leaf, _short = construct.normalize_pick(obj, sub)
    return leaf if leaf is not None and leaf.TypeId in construct.DATUM_TYPES else None


def _combo(pairs, current=None, disabled=()):
    box = common.combo(pairs, current)
    model = box.model()
    for i in range(box.count()):
        if box.itemData(i) in disabled and hasattr(model, "item"):
            item = model.item(i)
            item.setEnabled(False)
            item.setToolTip(disabled[box.itemData(i)])
    return box


def _bold(text):
    label = QtWidgets.QLabel("<b>%s</b>" % text)
    return label


def _same_edge(a, b, tol=1e-6, known=None):
    """True when edges a and b are the same line, arc... `known`: a dict that keeps what is
    read of `a` (its curve type, length, corners and middle) for the next b, when a is
    compared with every edge of a part (efficiency sweep S09-13)."""
    known = {} if known is None else known
    if "type" not in known:
        known["type"] = edge_kind.type_id(a)
    if known["type"] != edge_kind.type_id(b):  # (a degenerated pole edge has none: "")
        return False
    if "length" not in known:
        known["length"] = a.Length
    length = known["length"]
    if abs(length - b.Length) > tol * max(1.0, length):
        return False
    if "corners" not in known:
        known["corners"] = sorted((v.Point.x, v.Point.y, v.Point.z) for v in a.Vertexes)
    pa = known["corners"]
    pb = sorted((v.Point.x, v.Point.y, v.Point.z) for v in b.Vertexes)
    if len(pa) != len(pb):
        return False
    for p, q in zip(pa, pb):
        if (App.Vector(*p) - App.Vector(*q)).Length > 1e-5:
            return False
    if "middle" not in known:
        known["middle"] = a.CenterOfMass
    return (known["middle"] - b.CenterOfMass).Length < 1e-5


def _local(shape, body):
    copy = shape.copy()
    if body is not None:
        place = body.getGlobalPlacement()
        if not place.isIdentity():
            copy.transformShape(place.inverse().toMatrix())
    return copy


def _global(shape, body):
    copy = shape.copy()
    if body is not None:
        place = body.getGlobalPlacement()
        if not place.isIdentity():
            copy.transformShape(place.toMatrix())
    return copy


def _is_dragging(handle):
    return common.is_dragging(handle)


# -- overlays in the 3D view -------------------------------------------------------------------
class Marks:
    """Picked faces shaded blue and the picked direction/axis drawn orange, over the part.
    Not clickable: clicks go through to the part."""

    def __init__(self, view):
        from pivy import coin

        self.coin = coin
        self.view = view
        self.root = coin.SoSeparator()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        offset = coin.SoPolygonOffset()
        offset.factor = -1.0
        offset.units = -1.0
        self.root.addChild(offset)
        self.content = coin.SoSeparator()
        self.root.addChild(self.content)
        view.getSceneGraph().addChild(self.root)
        self._drawn = None  # (the faces, the lines' ends) drawn now

    def show(self, faces=(), lines=()):
        coin = self.coin
        faces = list(faces)
        ends = [((a.x, a.y, a.z), (b.x, b.y, b.z)) for a, b in lines]
        drawn = self._drawn
        if (
            drawn is not None
            and len(drawn[0]) == len(faces)
            and all(old is new for old, new in zip(drawn[0], faces))
            and drawn[1] == ends
        ):
            # the very same faces and lines are drawn already: a value dragged in the dialog
            # asked for them again at every step, and every face was meshed again each time
            return
        self._drawn = None
        self.content.removeAllChildren()
        for face in faces:
            try:
                points, triangles = surface_analysis.drawn_mesh(face, 0.1)
            except Exception:
                continue
            if not triangles:
                continue
            sep = coin.SoSeparator()
            material = coin.SoMaterial()
            material.diffuseColor.setValue(*PICKED)
            material.emissiveColor.setValue(*[c * 0.5 for c in PICKED])
            material.transparency.setValue(0.3)
            coords = coin.SoCoordinate3()
            coords.point.setValues(0, len(points), [(p.x, p.y, p.z) for p in points])
            index = []
            for a, b, c in triangles:
                index += [a, b, c, -1]
            mesh = coin.SoIndexedFaceSet()
            mesh.coordIndex.setValues(0, len(index), index)
            sep.addChild(material)
            sep.addChild(coords)
            sep.addChild(mesh)
            self.content.addChild(sep)
        for start, end in ends:
            sep = coin.SoSeparator()
            common.on_top(sep)
            material = coin.SoMaterial()
            material.diffuseColor.setValue(*REF)
            material.emissiveColor.setValue(*REF)
            style = coin.SoDrawStyle()
            style.lineWidth = 4
            coords = coin.SoCoordinate3()
            coords.point.setValues(0, 2, [start, end])
            line = coin.SoLineSet()
            line.numVertices.setValue(2)
            sep.addChild(material)
            sep.addChild(style)
            sep.addChild(coords)
            sep.addChild(line)
            self.content.addChild(sep)
        self._drawn = (faces, ends)  # (held: a face is never mistaken for a new one)

    def remove(self):
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass


class AxisPicker:
    """The body's origin axes, drawn as long lines while a direction or axis box waits for a
    click (FreeCAD keeps them hidden; Fusion's origin axes can be clicked). The one under the
    mouse lights up; a click picks it: on_pick(axis object)."""

    def __init__(self, view, body, on_pick, size):
        from pivy import coin

        self.coin = coin
        self.view = view
        self.on_pick = on_pick
        self.last_click = 0.0
        self.axes = {}
        place = body.getGlobalPlacement()
        for feature in body.Origin.OriginFeatures:
            role = getattr(feature, "Role", "") or feature.Name
            for key in AXES:
                if role.startswith(key):
                    base, direction = pattern._line_of_datum(feature)
                    start = place.multVec(base - direction * size)
                    end = place.multVec(base + direction * size)
                    self.axes[key] = (feature, start, end)
        self.root = coin.SoSeparator()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        self.looks = {}
        for key, (_feature, start, end) in self.axes.items():
            sep = coin.SoSeparator()
            material = coin.SoMaterial()
            material.diffuseColor.setValue(*AXIS_COLORS[key])
            material.emissiveColor.setValue(*[c * 0.6 for c in AXIS_COLORS[key]])
            style = coin.SoDrawStyle()
            style.lineWidth = 2
            coords = coin.SoCoordinate3()
            coords.point.setValues(0, 2, [(start.x, start.y, start.z), (end.x, end.y, end.z)])
            line = coin.SoLineSet()
            line.numVertices.setValue(2)
            sep.addChild(material)
            sep.addChild(style)
            sep.addChild(coords)
            sep.addChild(line)
            colour = origin_look.lighter(AXIS_COLORS[key], 0.45)  # "X" on the + half
            spot = origin_look.axis_label_spot(start, end)
            sep.addChild(origin_look.label_node(coin, spot, key[0], colour))
            self.root.addChild(sep)
            self.looks[key] = (material, style)
        self.hovered = None
        view.getSceneGraph().addChild(self.root)
        self.callbacks = [
            ("SoMouseButtonEvent", view.addEventCallback("SoMouseButtonEvent", self._button)),
            ("SoLocation2Event", view.addEventCallback("SoLocation2Event", self._moved)),
        ]

    def axis_at(self, position, reach=6.0):
        """Origin axis within `reach` pixels of the mouse and not behind the part, or None
        (where the part hides an axis, the click is the part's)."""
        best = None
        px, py = float(position[0]), float(position[1])
        for key, (_feature, start, end) in self.axes.items():
            try:
                ax, ay = self.view.getPointOnViewport(start)
                bx, by = self.view.getPointOnViewport(end)
            except Exception:
                continue
            dx, dy = bx - ax, by - ay
            length = dx * dx + dy * dy
            t = 0.0 if length < 1e-9 else ((px - ax) * dx + (py - ay) * dy) / length
            t = min(max(t, 0.0), 1.0)
            dist = math.hypot(ax + t * dx - px, ay + t * dy - py)
            if dist <= reach and (best is None or dist < best[1]):
                best = (key, dist)
        if best is None or self._hidden(best[0], position):
            return None
        return best[0]

    def _hidden(self, key, position):
        """True if a face or edge of the part is in front of the axis under the mouse."""
        try:
            info = self.view.getObjectInfo(tuple(position))
        except Exception:
            info = None
        if not info or not str(info.get("Component", "")).startswith(("Face", "Edge")):
            return False
        try:
            origin, direction = profile_pick.mouse_ray(self.view, position)
            _feature, start, end = self.axes[key]
            axis = end - start
            axis.normalize()
            # the point of the axis nearest to the mouse ray
            w0 = start - origin
            b = axis.dot(direction)
            denom = 1.0 - b * b
            if abs(denom) < 1e-9:
                return False
            s_axis = (b * direction.dot(w0) - axis.dot(w0)) / denom
            point = start + axis * s_axis
            hit = App.Vector(info["x"], info["y"], info["z"])
            return (hit - origin).dot(direction) < (point - origin).dot(direction) - 1e-6
        except Exception:
            return False

    def clicked_recently(self):
        return time.time() - self.last_click < OVERLAY_CLICK_S

    def _moved(self, info):
        try:
            key = self.axis_at(info["Position"])
            if key != self.hovered:
                for name, (material, style) in self.looks.items():
                    lit = name == key
                    color = AXIS_COLORS[name]
                    material.emissiveColor.setValue(*[c * (1.0 if lit else 0.6) for c in color])
                    style.lineWidth = 5 if lit else 2
                self.hovered = key
        except Exception as exc:
            warn("axis hover: %s" % exc)

    def _button(self, info):
        try:
            if info.get("Button") != "BUTTON1" or info.get("State") != "DOWN":
                return
            position = tuple(info["Position"])
            if profile_pick.handle_at(self.view, position):
                return  # a press on a drag arrow drags it
            key = self.axis_at(position)
            if key is not None:
                self.last_click = time.time()
                selection_ui.press_used()
                self.on_pick(self.axes[key][0])  # the panel defers the work
        except Exception as exc:
            warn("axis pick: %s" % exc)

    def remove(self):
        for kind, callback in self.callbacks:
            try:
                self.view.removeEventCallback(kind, callback)
            except Exception:
                pass
        self.callbacks = []
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass


def _part_depth(view, position):
    """Distance along the mouse ray to the part (or a construction plane) under the mouse,
    or None. A construction plane in front of an origin square takes the click too: it is
    a Mirror Plane like any other (found by the inspect QA, `inspect_qa3` path M)."""
    try:
        info = view.getObjectInfo(tuple(position))
    except Exception:
        return None
    component = str((info or {}).get("Component", "")).split(".")[-1]
    if not info or not (component.startswith(("Face", "Edge", "Vertex")) or component == "Plane"):
        return None
    origin, direction = profile_pick.mouse_ray(view, position)
    return (App.Vector(info["x"], info["y"], info["z"]) - origin).dot(direction)


def front_planes():
    """sketch_ui.PlanePicker (the three big origin squares) that also takes a click on a
    square in front of the part, like Fusion (the original leaves any click over the part to
    the part, which suits Create Sketch but made the Mirror Plane unpickable from most
    views). Made on demand: sketch_ui is imported only when the box waits."""
    from .sketch_ui import PlanePicker

    class FrontPlanePicker(PlanePicker):
        yields = None  # yields(position): the part in front of a square leaves it the click

        def front_plane_at(self, position):
            best = None
            for role in self.objects:
                base, normal, u, v = self._frame(role)
                hit = profile_pick.ray_plane(self.view, position, base, normal)
                if hit is None:
                    continue
                point, t = hit
                if self.on_square(role, point - base):
                    if best is None or t < best[1]:
                        best = (role, t, point.Length)
            if best is None:
                return None
            depth = _part_depth(self.view, position)
            if origin_look.part_takes_click(depth, best[1], best[2]):
                # the part is in front of the square, or lies in its plane (a face made by
                # a split with that plane): the click is the part's
                if self.yields is None or not self.yields(position):
                    return None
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
                position = tuple(info["Position"])
                if profile_pick.handle_at(self.view, position):
                    return
                role = self.front_plane_at(position)
                if role is not None:
                    selection_ui.press_used()
                    self.on_pick(self.objects[role])
            except Exception as exc:
                warn("plane pick: %s" % exc)

    return FrontPlanePicker


class InstanceDots:
    """Fusion's Suppression: a dot on every copy. Click a dot to leave that copy out (the dot
    turns grey) or to put it back: on_toggle(index). Drawn over the part, not selectable."""

    ON = (0.30, 0.62, 0.95)
    OFF = (0.55, 0.55, 0.55)

    def __init__(self, view, points, suppressed, on_toggle, radius):
        from pivy import coin

        self.view = view
        self.points = list(points)
        self.on_toggle = on_toggle
        self.root = coin.SoSeparator()
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        common.on_top(self.root)
        for i, point in enumerate(self.points):
            sep = coin.SoSeparator()
            material = coin.SoMaterial()
            color = self.OFF if i in suppressed else self.ON
            material.diffuseColor.setValue(*color)
            material.emissiveColor.setValue(*[c * 0.6 for c in color])
            move = coin.SoTranslation()
            move.translation.setValue(point.x, point.y, point.z)
            ball = coin.SoSphere()
            ball.radius = radius
            sep.addChild(material)
            sep.addChild(move)
            sep.addChild(ball)
            self.root.addChild(sep)
        view.getSceneGraph().addChild(self.root)
        self.callback = view.addEventCallback("SoMouseButtonEvent", self._button)

    def dot_at(self, position, reach=10.0):
        best = None
        px, py = float(position[0]), float(position[1])
        for i, point in enumerate(self.points):
            try:
                x, y = self.view.getPointOnViewport(point)
            except Exception:
                continue
            dist = math.hypot(x - px, y - py)
            if dist <= reach and (best is None or dist < best[1]):
                best = (i, dist)
        return best[0] if best else None

    def _button(self, info):
        try:
            if info.get("Button") != "BUTTON1" or info.get("State") != "DOWN":
                return
            position = tuple(info["Position"])
            if profile_pick.handle_at(self.view, position):
                return
            index = self.dot_at(position)
            if index is not None:
                selection_ui.press_used()
                self.on_toggle(index)  # the panel defers the work
        except Exception as exc:
            warn("suppression dot: %s" % exc)

    def remove(self):
        try:
            self.view.removeEventCallback("SoMouseButtonEvent", self.callback)
        except Exception:
            pass
        try:
            self.view.getSceneGraph().removeChild(self.root)
        except Exception:
            pass


def _TurnDragger(*args, **kwargs):
    """extrude_ui.AngleDragger (the taper handle, -180..180 deg) that keeps counting past half
    a turn, so Total Angle can be dragged up to a full 360 deg as in Fusion. (Its disc
    faces the viewer, so it can be grabbed also where its circle is seen edge-on.)"""
    from .extrude_ui import AngleDragger

    class TurnDragger(AngleDragger):
        def angle(self):
            raw = AngleDragger.angle(self)
            last = getattr(self, "_last", None)
            if last is None:
                return raw
            step = (raw - last + 180.0) % 360.0 - 180.0  # the short way from the last reading
            return max(-360.0, min(360.0, last + step))

    return TurnDragger(*args, **kwargs)


class CountBox(QtWidgets.QSpinBox):
    """The Quantity field: a whole number, or a parameter / formula typed over it (Fusion's
    fields take both; preview.FormulaInput evaluates the text when the field is left)."""

    def validate(self, text, pos):
        return (QtGui.QValidator.Acceptable, text, pos)

    on_step = None  # called before the arrows / wheel / Up-Down change the count

    def __init__(self, *args):
        super().__init__(*args)
        # The count is taken when the field is left (Tab / Enter / a click elsewhere), not at
        # every key: typing 1000 must not build 1, 10 and 100 copies on the way.
        self.setKeyboardTracking(False)

    def valueFromText(self, text):
        try:
            return max(self.minimum(), min(self.maximum(), int(round(typed_number.plain(text)))))
        except (TypeError, ValueError):
            return self.value()  # a formula: FormulaInput puts its value in

    def stepBy(self, steps):
        # A count set with the arrows is a plain number again (no formula behind it).
        if self.on_step is not None:
            try:
                self.on_step()
            except Exception as exc:
                warn("quantity step: %s" % exc)
        super().stepBy(steps)


class _CountAdapter:
    """CountBox seen as a value field by preview.FormulaInput."""

    unit = ""  # a count: a formula with a unit (a length) is no count

    def __init__(self, spin):
        self.widget = spin

    def set_value(self, value):
        self.widget.blockSignals(True)
        try:
            self.widget.setValue(max(1, int(round(float(value)))))
        finally:
            self.widget.blockSignals(False)


class ViewProviderPattern:
    """View provider of Fission 180's own pattern feature (pattern.PatternFeature)."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        kind = pattern.kind_of(getattr(self, "Object", None))
        return ui_icon_path(ICONS.get(kind, "pattern_rect"))

    def setEdit(self, vobj, mode=0):
        if mode != 0:
            return None
        edit(vobj.Object)
        return True

    def unsetEdit(self, vobj, mode=0):
        return None

    def doubleClicked(self, vobj):
        edit(vobj.Object)
        return True

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class ViewProviderBodyCopy:
    """View provider of a pattern of bodies' hidden copy feature (pattern.BodyCopyFeature,
    the base feature of a copy's body). Without a Python view provider FreeCAD showed the
    copy feature again whenever the design was opened (it is saved hidden): a click on a
    copy then picked it instead of the copy's body, so Move/Copy could not take the copy,
    and a copy moved later left its old shape drawn where it was (2026-10-16)."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ui_icon_path("pattern_rect")

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def keep_copy_features_hidden(doc):
    """Give every copy feature of a pattern of bodies its view provider and hide it (a design
    saved before 2026-10-16 has none, and FreeCAD showed them when it was opened). The
    design does not count as changed for that. Never raises."""
    try:
        gdoc = Gui.getDocument(doc.Name)
        was_modified = bool(gdoc.Modified)
    except Exception:
        return
    for obj in doc.Objects:
        try:
            if not pattern.is_body_copy(obj) or obj.ViewObject is None:
                continue
            if not isinstance(getattr(obj.ViewObject, "Proxy", None), ViewProviderBodyCopy):
                ViewProviderBodyCopy(obj.ViewObject)
            if obj.ViewObject.Visibility:
                obj.ViewObject.Visibility = False
        except Exception:
            continue
    try:
        if not was_modified and gdoc.Modified:
            gdoc.Modified = False
    except Exception:
        pass


ICONS = {
    "rectangular": "pattern_rect",
    "circular": "pattern_circ",
    "path": "pattern_rect",
    "mirror": "mirror",
}


# -- the dialog -----------------------------------------------------------------------------------
class PatternPanel(Panel):
    """Rectangular / Circular Pattern, Pattern on Path (kind) and, in mirror_ui, Mirror."""

    kind = "rectangular"
    last = None  # the most recent panel (tests and diagnostics)

    def __init__(self, doc, kind=None, feature=None, preselection=None):
        self.kind = kind or self.kind
        self.title = pattern.TITLES[self.kind]
        self.icon = ICONS[self.kind]
        super().__init__(doc, self.title if feature is None else tr("Edit {title}", title=self.title))
        PatternPanel.last = self
        self.target = feature
        self.editing = feature is not None
        self.error = ""
        self.waiting = ""
        self.formula_error = ""
        self.dirty = False
        self._geometry_changed = False
        self._quiet = False
        self._syncing = False
        self.handles = {}
        # The value box next to each handle (distance, distance 2, angle); a number typed
        # over the view goes to the handle used last, else to the distance.
        self.value_boxes = ValueBoxes(self, default="distance")
        self._count_field = None
        self.dots = None
        self.marks = None
        # Heavy copies (the book's knurl) are previewed light: shaded faces at every copy,
        # the step itself built once, by OK (pattern_light.py)
        self.light = False
        self.crowded = False  # ... or copies that lie over each other
        self.ghosts = None
        self.axis_picker = None
        self.plane_picker = None
        self.observer = None
        self.gate = None
        self.watch = None
        self.view = Gui.ActiveDocument.ActiveView
        # A new pattern (or mirror) starts with Pattern Type Bodies, as every body tool does
        # (Move/Copy, Align, Combine, Scale, Split take bodies); pattern.DEFAULTS stays
        # Features for the document side (scripts and old files that name no type).
        self.options = design_units.start_values(
            pattern.with_defaults(
                {"quantity": 3 if self.kind == "circular" else 2, "pattern_type": DEFAULT_TYPE}
            ),
            ("distance", "distance2", "stitch_tolerance"),
            doc,
        )
        if feature is not None:
            self.body = pattern.feature_body(feature)
            self.base = pattern.base_of(feature)
            try:
                _kind, read = pattern.read(feature)
                self.options.update(read)
            except Exception as exc:
                warn("could not read %s: %s" % (feature.Label, exc))
        else:
            self.body = (
                _surface_body(preselection or [])
                or commands.find_body()
                or _shown_surface(self.doc)
            )
            self.base = self.body.Tip if self.body is not None else None
        self.active = "objects"
        # Fusion's Directions box takes two edges in a row: the first is Direction 1, the
        # next Direction 2. Here the two are boxes of their own: after Direction 1 the
        # Direction 2 box takes the next click, until a second direction was chosen (an
        # edited pattern's own counts as chosen when it is used, Quantity 2 more than 1; the
        # one offered at right angles does not)
        self._direction2_chosen = (
            self.editing
            and self.options.get("direction2") is not None
            and int(self.options.get("quantity2") or 1) > 1
        )
        self.escape = preview.EscapeCancels(self)
        self.undo_guard = preview.UndoCancels(self)
        self.enter = preview.EnterFinishes(self)
        self._build_form()
        self._show_options()
        try:
            self.marks = Marks(self.view)
        except Exception as exc:
            warn("%s: no highlight: %s" % (self.title, exc))
        self._watch()
        if feature is None:
            self._start(preselection or [])
        else:
            self._refresh()
            self._make_handles()
            self._update_dots()
        self._show_active()

    # -- form ---------------------------------------------------------------------------------
    def _selection(self, name, empty, label):
        field = common.SelectionField(self, name, empty)
        caption = QtWidgets.QLabel(label)
        self.layout.addRow(caption, field.widget)
        self.fields[name] = field
        self.captions[name] = caption
        return field

    def _build_form(self):
        form = self.layout
        self.fields = {}
        self.captions = {}
        # (wave 7) Mirror takes components too: component_pattern.py
        self.pattern_type = _combo(PATTERN_TYPES, self.options["pattern_type"])
        form.addRow(tr("Pattern Type"), self.pattern_type)
        self._selection("objects", tr("Select"), tr("Objects"))
        self.objects_label = QtWidgets.QLabel("")
        self.objects_label.setWordWrap(True)
        self.objects_label.setStyleSheet("color: #b8c7d9;")
        form.addRow(self.objects_label)
        self._kind_fields()
        self.compute = _combo(COMPUTE, self.options.get("compute", "optimized"))
        for i in range(self.compute.count()):
            tip = shown(COMPUTE_TIPS.get(self.compute.itemData(i), ""))
            self.compute.setItemData(i, tip, QtCore.Qt.ToolTipRole)
        self.compute.currentIndexChanged.connect(self._typed)
        self.compute_label = QtWidgets.QLabel(tr("Compute Option"))
        form.addRow(self.compute_label, self.compute)
        self.info = QtWidgets.QLabel("")  # what the dialog waits for (not a problem)
        self.info.setWordWrap(True)
        self.info.setStyleSheet("color: #8cc4ff;")
        form.addRow(self.info)
        self.formulas = QtWidgets.QLabel("")
        self.formulas.setWordWrap(True)
        self.formulas.setStyleSheet("color: #b8c7d9;")
        form.addRow(self.formulas)
        self.finish_layout()
        self.formula_inputs = [
            preview.FormulaInput(self, key, field) for key, field in self._value_fields().items()
        ]
        for key in ("quantity", "quantity2"):
            spin = getattr(self, key, None)
            if spin is not None:  # a count can follow a parameter too (Fusion)
                self.formula_inputs.append(preview.FormulaInput(self, key, _CountAdapter(spin)))
                spin.on_step = lambda key=key: self._forget_formula(key)
        if getattr(self, "start_point", None) is not None:
            self.formula_inputs.append(
                preview.FormulaInput(self, "start_point", curve_pick.RatioField(self.start_point))
            )
        self.pattern_type.currentIndexChanged.connect(self._type_changed)

    def _value_fields(self):
        """{options key: DistanceField} of the value fields that take formulas."""
        fields = {}
        for key in ("distance", "distance2", "angle"):
            field = getattr(self, key + "_field", None)
            if field is not None:
                fields[key] = field
        return fields

    def _suppression(self):
        box = QtWidgets.QCheckBox()
        box.setChecked(bool(self.options.get("suppressed")))
        box.setToolTip(
            tr("Show a dot on every copy: click a dot to leave that copy out, again to put it back")
        )
        box.toggled.connect(self._suppression_toggled)
        self.layout.addRow(tr("Suppression"), box)
        return box

    def _quantity(self, value, on_change):
        spin = CountBox()
        spin.setRange(1, 99999)  # too many is refused with the reason (pattern.check)
        spin.setValue(int(value))
        spin.valueChanged.connect(on_change)
        return spin

    # -- a number typed over the 3D view ---------------------------------------------------
    def _count_first(self):
        """A full circle asks only how many, unless its handle was used (it makes an angle of
        it): the axis picked and "4" typed made an Angle pattern of 4 degrees, four holes in one."""
        return (
            self.kind == "circular"
            and self.options.get("circular_type") == "full"
            and self.value_boxes.last is None
        )

    def typing_box(self):
        return None if self._count_first() else super().typing_box()

    def typing_field(self):
        if not self._count_first():
            return super().typing_field()
        if self._count_field is None:  # (one and the same: taskui follows a burst of keys by it)
            self._count_field = _CountAdapter(self.quantity)
        return self._count_field

    def _kind_fields(self):
        form = self.layout
        if self.kind == "rectangular":
            self.distribution = _combo(DISTRIBUTIONS, self.options["distribution"])
            form.addRow(tr("Distance Type"), self.distribution)  # Fusion's name (as the sketch's)
            self.suppression = self._suppression()
            form.addRow(_bold(tr("Direction 1")))
            self._selection("direction", tr("Select"), tr("Direction"))
            self.quantity = self._quantity(self.options["quantity"], self._typed)
            form.addRow(tr("Quantity"), self.quantity)
            self.distance_field = DistanceField(
                self.options["distance"], on_change=self._distance_typed
            )
            form.addRow(tr("Distance"), self.distance_field.widget)
            self.direction_type = _combo(DIRECTION_TYPES, self.options["direction_type"])
            form.addRow(tr("Direction Type"), self.direction_type)
            form.addRow(_bold(tr("Direction 2")))
            self._selection("direction2", tr("Select"), tr("Direction"))
            self.quantity2 = self._quantity(self.options["quantity2"], self._typed)
            form.addRow(tr("Quantity"), self.quantity2)
            self.distance2_field = DistanceField(
                self.options["distance2"], on_change=self._distance2_typed
            )
            form.addRow(tr("Distance"), self.distance2_field.widget)
            self.direction_type2 = _combo(DIRECTION_TYPES, self.options["direction_type2"])
            form.addRow(tr("Direction Type"), self.direction_type2)
            for box in (self.distribution, self.direction_type, self.direction_type2):
                box.currentIndexChanged.connect(self._typed)
        elif self.kind == "circular":
            self._selection("axis", tr("Select"), tr("Axis"))
            self.circular_type = _combo(CIRCULAR_TYPES, self.options["circular_type"])
            form.addRow(tr("Type"), self.circular_type)
            self.quantity = self._quantity(self.options["quantity"], self._typed)
            form.addRow(tr("Quantity"), self.quantity)
            self.angle_field = DistanceField(
                self.options["angle"], unit="deg", on_change=self._angle_typed
            )
            self.angle_label = QtWidgets.QLabel(tr("Total Angle"))
            form.addRow(self.angle_label, self.angle_field.widget)
            self.suppression = self._suppression()
            self.circular_type.currentIndexChanged.connect(self._circular_type_changed)
        elif self.kind == "path":
            self._selection("path", tr("Select"), tr("Path"))
            # (a parameter or a formula too: "share / 2")
            self.start_point = curve_pick.RatioBox(0.0, formulas=True)
            self.start_point.setToolTip(
                tr("Where along the path the distance is counted from: 0 is the path's start, 1 "
                "its end (it starts at the point nearest the objects)")
            )
            self.start_point.valueChanged.connect(self._start_point_typed)
            form.addRow(tr("Start Point"), self.start_point)
            self.distance_field = DistanceField(
                self.options["distance"], on_change=self._distance_typed
            )
            form.addRow(tr("Distance"), self.distance_field.widget)
            self.quantity = self._quantity(self.options["quantity"], self._typed)
            form.addRow(tr("Quantity"), self.quantity)
            self.distribution = _combo(PATH_DISTRIBUTIONS, self.options["distribution"])
            form.addRow(tr("Distance Type"), self.distribution)  # Fusion's name (as the sketch's)
            self.direction_type = _combo(DIRECTION_TYPES, self.options["direction_type"])
            form.addRow(tr("Direction Type"), self.direction_type)
            self.orientation = _combo(ORIENTATIONS, self.options["orientation"])
            form.addRow(tr("Orientation"), self.orientation)
            self.suppression = self._suppression()
            for box in (self.distribution, self.direction_type, self.orientation):
                box.currentIndexChanged.connect(self._typed)
        elif self.kind == "mirror":
            self._selection("plane", tr("Select"), tr("Mirror Plane"))
            self.operation = _combo(OPERATIONS, self.options["operation"])
            self.operation_label = QtWidgets.QLabel(tr("Operation"))
            form.addRow(self.operation_label, self.operation)
            self.operation.currentIndexChanged.connect(self._typed)
            # Join of a surface body stitches the copy to it (Fusion's Stitch Tolerance)
            self.stitch_field = DistanceField(
                self.options.get("stitch_tolerance", 1.0), on_change=lambda v: self._typed()
            )
            self.stitch_label = QtWidgets.QLabel(tr("Stitch Tolerance"))
            form.addRow(self.stitch_label, self.stitch_field.widget)

    def _show_options(self):
        """Put self.options into the widgets (without reacting)."""
        self._quiet = True
        try:
            common.set_combo(self.pattern_type, self.options["pattern_type"])
            for name in (
                "distribution",
                "direction_type",
                "direction_type2",
                "orientation",
                "operation",
            ):
                box = getattr(self, name, None)
                if box is not None:
                    common.set_combo(box, self.options[name])
            if getattr(self, "circular_type", None) is not None:
                common.set_combo(self.circular_type, self.options["circular_type"])
            common.set_combo(self.compute, self.options.get("compute", "optimized"))
            self._show_start_point()
            if getattr(self, "suppression", None) is not None:
                self.suppression.blockSignals(True)
                self.suppression.setChecked(bool(self.options.get("suppressed")))
                self.suppression.blockSignals(False)
            for name in ("quantity", "quantity2"):
                spin = getattr(self, name, None)
                if spin is not None:
                    spin.setValue(int(self.options[name]))
            for key, field in self._value_fields().items():
                value = float(self.options[key])
                if (
                    key == "angle"
                    and self.options.get("circular_type") == "full"
                    and not self.options["expressions"].get("angle")
                ):
                    value = 360.0  # Full: the box beside the disc says the whole way round
                field.set_value(value)
        finally:
            self._quiet = False
        self._update_visibility()
        self._refresh()
        self.show_formulas()

    def _update_visibility(self):
        features = self.options["pattern_type"] == "features"
        self.compute.setVisible(features)
        self.compute_label.setVisible(features)
        if self.kind == "circular":
            full = self.circular_type.currentData() == "full"
            self.angle_field.widget.setVisible(not full)
            self.angle_label.setVisible(not full)
        if self.kind == "path":
            counted = self.distribution.currentData() != "points"
            for widget in (self.distance_field.widget, self.quantity, self.direction_type):
                widget.setVisible(counted)
                label = self.layout.labelForField(widget)
                if label is not None:
                    label.setVisible(counted)
        if self.kind == "mirror":
            bodies = self.options["pattern_type"] == "bodies"
            self.operation.setVisible(bodies)
            self.operation_label.setVisible(bodies)
            stitch = bodies and self._surface_join()
            self.stitch_field.widget.setVisible(stitch)
            self.stitch_label.setVisible(stitch)

    def _surface_join(self):
        """Mirror of a surface body with Operation Join: the Stitch Tolerance shows."""
        try:
            from . import surfmod

            joined = self.operation.currentData() == "join"
            picked = [o for o, _s in self.options.get("objects") or [] if o is not None]
            return joined and bool(picked) and surfmod.is_surface_body(picked[0])
        except Exception:
            return False

    def _collect(self):
        options = self.options
        options["pattern_type"] = self.pattern_type.currentData()
        for name in (
            "distribution",
            "direction_type",
            "direction_type2",
            "orientation",
            "operation",
        ):
            box = getattr(self, name, None)
            if box is not None:
                options[name] = box.currentData()
        if self.kind == "path":
            self._update_visibility()
        if getattr(self, "circular_type", None) is not None:
            options["circular_type"] = self.circular_type.currentData()
        if getattr(self, "stitch_field", None) is not None:
            options["stitch_tolerance"] = max(self.stitch_field.value(), 1e-4)
            self._update_visibility()
        options["compute"] = self.compute.currentData() or "optimized"
        for name in ("quantity", "quantity2"):
            spin = getattr(self, name, None)
            if spin is not None:
                options[name] = int(spin.value())
        for key, field in self._value_fields().items():
            options[key] = field.value()

    # -- formulas (preview.FormulaInput calls these) --------------------------------------------
    NAMES = {
        "distance": tr("Distance"),
        "distance2": tr("Distance (direction 2)"),
        "angle": tr("Total Angle"),
        "quantity": tr("Quantity"),
        "quantity2": tr("Quantity (direction 2)"),
        "start_point": tr("Start Point"),
    }

    def show_formulas(self):
        rows = [
            tfmt("{name} = {value}", name=self.NAMES.get(k, k), value=v)
            for k, v in sorted(self.options.get("expressions", {}).items())
            if v
        ]
        self.formulas.setText(tjoin("\n", rows))

    def _forget_formula(self, key):
        """Drop the formula of a field without rebuilding (the new value rebuilds)."""
        had_error = bool(self.formula_error)
        self.formula_error = ""
        if self.options["expressions"].pop(key, None) is not None:
            self.show_formulas()
        if had_error:
            self.show_status()

    def drop_formula(self, key):
        had_error = bool(self.formula_error)
        self.formula_error = ""
        if self.options["expressions"].pop(key, None) is not None:
            self.show_formulas()
            self._changed()
        elif had_error:
            # a number typed over a typo: the warning goes even when the number is the one
            # the field had (no value change, so nothing else would refresh the message)
            self.show_status()

    def formula_typed(self, key, text, value):
        self.formula_error = ""
        if key.startswith("quantity"):
            problem = ""
            if value < 0.5:
                problem = tr("'{typed}' is less than 1: the quantity must be 1 or more.", typed=text)
            if problem:
                _CountAdapter(getattr(self, key)).set_value(self.options[key])  # as it was
                self.formula_failed(key, problem)
                return
        self.options["expressions"][key] = text
        handler = {
            "distance": self._distance_typed,
            "distance2": self._distance2_typed,
            "angle": self._angle_typed,
            "quantity": self._typed,
            "quantity2": self._typed,
            "start_point": self._start_point_set,
        }.get(key)
        if handler is not None:
            handler(value)
        self.show_formulas()

    def formula_cleared(self, key):
        self.drop_formula(key)

    def formula_failed(self, key, text):
        self.formula_error = _plain_formula_error(text)
        self.message.setText("⚠ " + self.formula_error)

    # -- selection boxes --------------------------------------------------------------------------
    def picks_bodies(self):
        """Objects with Pattern Type Bodies: the body under the pointer lights up whole
        (body_hover.py)."""
        return self.active == "objects" and self.options.get("pattern_type") == "bodies"

    def takes_body(self, body):
        """A copy this pattern made is not picked (it stays dark under the pointer)."""
        base = getattr(body, "BaseFeature", None)
        return not (
            self.target is not None
            and pattern.is_body_copy(base)
            and getattr(base, "Pattern", None) is self.target
        )

    def activate(self, name):
        if name not in self.fields:
            return
        self.active = name
        self._show_active()

    def _show_active(self):
        for name, field in self.fields.items():
            field.set_active(name == self.active)
        self._update_pickers()

    def clear_field(self, name):
        if name == "objects":
            self.options["objects"] = []
        else:
            self.options[name] = None
        if name == "direction2":
            self._direction2_chosen = False
        self.activate(name)
        self._changed(new_geometry=True)

    def _update_pickers(self):
        """Origin axes while a direction/axis box waits, origin planes for the mirror plane."""
        wants_axes = self.active in ("direction", "direction2", "axis") and not self._closed
        wants_planes = self.active == "plane" and not self._closed
        if wants_axes and self.axis_picker is None and self.body is not None:
            try:
                self.axis_picker = AxisPicker(
                    self.view, self.body, self._axis_clicked, self._size()
                )
            except Exception as exc:
                warn("%s: origin axes unavailable: %s" % (self.title, exc))
        elif not wants_axes and self.axis_picker is not None:
            self.axis_picker.remove()
            self.axis_picker = None
        if wants_planes and self.plane_picker is None and self.body is not None:
            try:
                self.plane_picker = front_planes()(self.view, self.body, self._plane_clicked)
            except Exception as exc:
                warn("%s: origin planes unavailable: %s" % (self.title, exc))
        elif not wants_planes and self.plane_picker is not None:
            self.plane_picker.remove()
            self.plane_picker = None

    def _size(self):
        """Length of the drawn origin axes: a bit more than the part."""
        try:
            shape = self.base.Shape if self.base is not None else None
            if shape is not None and not shape.isNull():
                box = shape.BoundBox
                return max(20.0, 0.75 * box.DiagonalLength + (box.Center.Length))
        except Exception:
            pass
        return 50.0

    def _axis_clicked(self, axis):
        """An origin axis was pressed (inside FreeCAD's mouse handling: work comes later)."""
        self._overlay_time = time.time()
        if self._closed:
            return
        QtCore.QTimer.singleShot(0, lambda: self._reference_later((axis, "")))

    def _reference_later(self, ref):
        if self._closed:
            return
        try:
            self._reference_picked(ref)
        except Exception as exc:
            warn("%s pick: %s" % (self.title, exc))

    def _plane_clicked(self, plane):
        self._overlay_time = time.time()
        if self._closed:
            return
        try:
            QtCore.QTimer.singleShot(0, lambda: self._reference_later((plane, "")))
        except Exception as exc:
            warn("%s plane: %s" % (self.title, exc))

    def _overlay_clicked_recently(self):
        """True right after a click on a drawn origin axis or plane: the face behind it that
        FreeCAD selects on the same click is not a pick."""
        return time.time() - getattr(self, "_overlay_time", 0.0) < OVERLAY_CLICK_S

    # -- start ------------------------------------------------------------------------------------
    def _start(self, preselection):
        objects, ptype = self._from_selection(preselection)
        if ptype == "bodies" and objects and self.target is None:
            first = objects[0][0]  # the first picked body frames the references
            if getattr(first, "TypeId", "") == "PartDesign::Body" and first.Tip is not None:
                self.body = first
                self.base = first.Tip
        if ptype == "construction":
            self._use_design_frame()
        elif ptype == "components" or (objects == [] and self._components_only()):
            self._use_design_frame()  # a pattern of components: the design's origin axes
            if not objects:  # (wave 7) nothing else can be repeated here: Components
                ptype = "components"
                self.options["pattern_type"] = ptype
                self._quiet = True
                common.set_combo(self.pattern_type, ptype)
                self._quiet = False
                self._update_visibility()
        elif self.body is None or self.base is None or self.base.Shape.isNull():
            self.message.setText(tr("⚠ Make a solid first (Create Sketch, then Extrude)."))
            return
        if objects:
            self.options["pattern_type"] = ptype
            self.options["objects"] = objects
            self._quiet = True
            common.set_combo(self.pattern_type, ptype)
            self._quiet = False
            self._update_visibility()
            self.active = self._next_box()
            self._changed(new_geometry=True)
            self._timer.stop()
            self._recompute()  # the preview is there when the dialog appears
        else:
            self.info.setText(self._hint())
        self._refresh()

    def _from_selection(self, preselection):
        """(objects, pattern type) from what was selected before the command started."""
        features, faces, bodies = [], [], []
        parts, planes = [], []
        if any(sub.startswith("Edge") for _obj, sub in preselection if sub):
            # Faces and edges together came from a box round bodies (a click picks one face
            # or one edge): the box means those bodies, all of them (Fusion; a box round two
            # bodies made a Faces pattern of the first one's faces)
            for obj, sub in preselection:
                if obj is None or obj.Document is not self.doc:
                    continue
                body = obj if obj.TypeId == "PartDesign::Body" else pattern.owner_body(obj)
                surface = _surface_body([(obj, sub)])
                body = surface or body
                if body is not None and (body, "") not in bodies:
                    bodies.append((body, ""))
            if bodies:
                return bodies, "bodies"
        for obj, sub in preselection:
            if obj is None or obj.Document is not self.doc:
                continue
            datum = _construction(obj, sub)
            if datum is not None:
                if (datum, "") not in planes:
                    planes.append((datum, ""))
                continue
            if obj.TypeId == "App::Part" and not sub:  # a component row (components-2)
                parts.append((obj, ""))
                continue
            if obj.TypeId == "PartDesign::Body":
                if not sub:
                    bodies.append((obj, ""))
                    continue
                obj = obj.Tip
            surface = _surface_body([(obj, sub)])
            if surface is not None:  # a surface body is patterned as a body (surface-4)
                if (surface, "") not in bodies:
                    bodies.append((surface, ""))
                continue
            if sub.startswith("Face"):
                ref = self._base_face(obj, sub)
                if ref is not None and ref not in faces:
                    faces.append(ref)
            elif not sub and self._usable_feature(obj):
                if (obj, "") not in features:
                    features.append((obj, ""))
        if features:
            return features, "features"
        if faces:
            return faces, "faces"
        if bodies:
            return bodies, "bodies"  # every selected body (Fusion patterns them all)
        if parts:
            return parts[:1], "components"
        if planes:
            return planes, "construction"
        return [], self.options["pattern_type"]

    def _next_box(self):
        for name in ("direction", "axis", "plane", "path"):
            if name in self.fields and self.options.get(name) is None:
                return name
        return "objects"

    def _hint(self):
        ptype = self.options["pattern_type"]
        if ptype == "features":
            return tr("Click the features to repeat in the timeline (or a face they made).")
        if ptype == "faces":
            return tr("Click the faces to repeat: every face of a hole, a pocket or a boss.")
        if ptype == "components":
            return tr("Click the component to repeat (in the window, or its browser row).")
        if ptype == "construction":
            if self.kind == "mirror":
                return tr("Click the construction planes, axes or points to mirror.")
            return tr("Click the construction planes, axes or points to repeat.")
        if self.kind == "mirror":
            return (
                tr("Click the bodies to mirror (on the part, or in the browser; a box takes "
                "several). To mirror features instead, click them in the timeline.")
            )
        return (
            tr("Click the bodies to repeat (a box takes several): each copy becomes a new body. "
            "To repeat features instead, click them in the timeline.")
        )

    # -- watching clicks ----------------------------------------------------------------------------
    def _watch(self):
        panel = self

        class Observer:
            def addSelection(self, doc, obj, sub, pnt):
                if not panel._syncing:
                    QtCore.QTimer.singleShot(30, panel._selection_changed)

        self.observer = Observer()
        Gui.Selection.addObserver(self.observer)
        self._handle_press = False
        self._press_callback = None
        try:
            self._press_callback = self.view.addEventCallback("SoMouseButtonEvent", self._button)
        except Exception as exc:
            warn("%s: handle guard unavailable: %s" % (self.title, exc))

    def _button(self, info):
        """A press on a drag handle (blue arrow, curved handle) is never a pick of the part
        behind it, also when the handle does not take the press: before, the face under the
        handle was picked on release and its whole feature joined the objects."""
        try:
            if info.get("Button") != "BUTTON1":
                return
            if info.get("State") == "DOWN":
                self._handle_press = bool(
                    self.handles and profile_pick.handle_at(self.view, tuple(info["Position"]))
                )
                if self._handle_press:
                    self._overlay_time = time.time()
            elif info.get("State") == "UP" and self._handle_press:
                self._handle_press = False
                self._overlay_time = time.time()  # the selection made on this release
        except Exception as exc:
            warn("%s handle press: %s" % (self.title, exc))

    def _unwatch(self):
        if self.observer is not None:
            try:
                Gui.Selection.removeObserver(self.observer)
            except Exception:
                pass
            self.observer = None
        if getattr(self, "_press_callback", None) is not None:
            try:
                self.view.removeEventCallback("SoMouseButtonEvent", self._press_callback)
            except Exception:
                pass
            self._press_callback = None
        for picker in (self.axis_picker, self.plane_picker):
            if picker is not None:
                try:
                    picker.remove()
                except Exception:
                    pass
        self.axis_picker = self.plane_picker = None

    def _selection_changed(self):
        if self._closed:
            return
        try:
            picks = [p for p in common.picks() if p[0].Document is self.doc]
            if not picks:
                return
            self._syncing = True
            try:
                Gui.Selection.clearSelection()
            finally:
                self._syncing = False
            if self._overlay_clicked_recently():
                return  # the origin axis/plane drawn over the part took this click
            if getattr(self, "_handle_press", False):
                self._handle_press = False
                return  # released after a press on a drag handle: not a pick
            # One click, one box: each body taken once, and a box adds bodies, never drops
            # one already picked (a box gave every face and edge of each body: they
            # toggled it on and off; body_hover.take_batch)
            from . import body_hover

            body_hover.take_batch(
                picks,
                lambda obj, short, point: self._picked(obj, short, point),
                self._pick_body_of,
                self.picks_bodies,
                self._has_body,
            )
        except Exception as exc:
            warn("%s pick: %s" % (self.title, exc))

    def _pick_body_of(self, obj):
        try:
            if obj.TypeId == "PartDesign::Body":
                return obj
            return pattern.owner_body(obj)
        except Exception:
            return None

    def _has_body(self, body):
        return any(o is body for o, _s in self.options.get("objects") or [])

    def _picked(self, obj, short, point=None):
        if self.active == "objects":
            self._object_picked(obj, short)
        else:
            if self.active in ("direction", "direction2", "axis"):
                short = self._edge_meant(obj, short, point)
            self._reference_picked((obj, short))

    EDGE_REACH_PX = 12  # a click this near a straight edge of the face it hit means the edge

    def _edge_meant(self, obj, short, point):
        """The straight edge a click for a direction was aimed at. FreeCAD gives the face
        when the click lands a few pixels beside the edge (its own reach is about 5 px);
        the direction then became the face's normal and the copies were stacked upwards
        (the book's Play Brick: "clicking the brick's edges picked the faces next to them").
        A click well inside the face still means the face (its normal). An axis: the same
        for a round face's rim, which is no axis (the face's own axis stays)."""
        if point is None or not short.startswith("Face"):
            return short
        try:
            import Part

            shape = obj.Shape
            face = shape.getElement(short)
            if self.active == "axis" and face.Surface.TypeId != "Part::GeomPlane":
                return short  # a round face is an axis itself
            view = self.view
            place = pattern.owner_body(obj)
            local = point
            if place is not None:
                local = place.getGlobalPlacement().inverse().multVec(point)
            here = view.getPointOnViewport(point)
            best = None
            for edge in face.Edges:
                if not pattern._is_line(edge):
                    continue
                found = edge.distToShape(Part.Vertex(local))
                near = found[1][0][0] if found[1] else None
                if near is None:
                    continue
                if place is not None:
                    near = place.getGlobalPlacement().multVec(near)
                there = view.getPointOnViewport(near)
                gap = math.hypot(there[0] - here[0], there[1] - here[1])
                if gap <= self.EDGE_REACH_PX and (best is None or gap < best[0]):
                    best = (gap, edge)
            if best is None:
                return short
            for i, candidate in enumerate(shape.Edges, start=1):
                if candidate.isSame(best[1]):
                    return "Edge%d" % i
        except Exception as exc:
            warn("%s: could not look for the edge under the click: %s" % (self.title, exc))
        return short

    # -- objects --------------------------------------------------------------------------------
    def _usable_feature(self, obj):
        """A solid step of this body before the pattern."""
        body = self.body
        if body is None or not pattern.is_solid_feature(obj):
            return False
        if pattern.owner_body(obj) is not body or obj is self.target:
            return False
        if self.base is None:
            return False
        return obj is self.base or pattern.before(body, self.base, obj)

    def _timeline_feature(self, obj, short):
        """True for a whole solid step (a timeline click), not a body or a face of one: with
        Pattern Type Bodies it means the user wants that feature repeated. Not while editing
        a pattern (its type stays what it was made with)."""
        if self.editing or short or obj is None:
            return False
        if obj.TypeId in ("PartDesign::Body", "Sketcher::SketchObject"):
            return False
        try:
            if _surface_body([(obj, short)]) is not None:
                return False  # a surface body's step: patterned as a body (surface-4)
        except Exception:
            pass
        return pattern.is_solid_feature(obj) and not pattern.is_body_copy(obj)

    def _object_picked(self, obj, short):
        ptype = self.options["pattern_type"]
        if ptype == "components":
            self._component_picked(obj)
            return
        if ptype == "construction":
            self._construction_picked(obj, short)
            return
        if obj.TypeId == "PartDesign::Body" and short:
            obj = obj.Tip
        if ptype in ("features", "faces") and _surface_body([(obj, short)]) is not None:
            # a surface body is patterned as a body (Fusion; surface-4): the type follows
            self.options["pattern_type"] = ptype = "bodies"
            self._quiet = True
            common.set_combo(self.pattern_type, ptype)
            self._quiet = False
            self._update_visibility()
        elif ptype == "bodies" and self._timeline_feature(obj, short):
            # A step clicked in the timeline is a feature, never a body: the type follows
            # (Fusion clears the objects when the type changes; so does this).
            self.options["pattern_type"] = ptype = "features"
            self.options["objects"] = []
            self._quiet = True
            common.set_combo(self.pattern_type, ptype)
            self._quiet = False
            self._update_visibility()
            log("%s: a timeline step was clicked: Pattern Type Features" % self.title)
        if ptype == "bodies":
            if obj.TypeId == "Sketcher::SketchObject" and not short:
                # a sketch's row in the timeline is no pick of the body it is in
                self.message.setText(
                    tr("⚠ A sketch cannot be patterned here: click the body, or the feature "
                    "made from the sketch in the timeline.")
                )
                return
            body = pattern.owner_body(obj)
            if body is None:
                self.message.setText(tr("⚠ Pick a body."))
                return
            base_feature = getattr(body, "BaseFeature", None)
            if (
                self.target is not None
                and pattern.is_body_copy(base_feature)
                and base_feature.Pattern is self.target
            ):
                self.message.setText(tr("⚠ {name} is a copy made by this pattern.", name=body.Label))
                return
            # Several bodies (Fusion): a click adds a body, a click on a picked one drops it
            picked = [o for o, _s in self.options.get("objects") or [] if o is not None]
            if any(o is body for o in picked):
                picked = [o for o in picked if o is not body]
            else:
                picked.append(body)
            self.options["objects"] = [(o, "") for o in picked]
            if picked:
                if self.body is None or not any(o is self.body for o in picked):
                    self.body = picked[0]
                    if self.target is None:
                        self.base = picked[0].Tip
            self._changed(new_geometry=True)
            return
        if ptype == "features":
            feature = None
            if not short:
                if obj.TypeId == "Sketcher::SketchObject":
                    self.message.setText(
                        tr("⚠ A sketch cannot be patterned here: pick the feature made from it.")
                    )
                    return
                if not self._adopt_body(obj):
                    return
                if not self._usable_feature(obj):
                    self.message.setText(
                        tr("⚠ Pick a feature of {body} that comes before this pattern.", body=self.body.Label)
                        if self.body
                        else tr("⚠ Pick a feature of the body that comes before this pattern.")
                    )
                    return
                feature = obj
            elif short.startswith("Face"):
                if not self._adopt_body(obj):
                    return
                feature = self._feature_of_face(obj, short)
                if feature is None:
                    self.message.setText(
                        tr("⚠ No feature to repeat made that face. Click a feature in the timeline.")
                    )
                    return
            else:
                return
            self._toggle((feature, ""))
            return
        if ptype == "faces":
            if not short.startswith("Face"):
                if not short:
                    self.message.setText(tr("⚠ Pattern Type is Faces: click faces of the part."))
                return
            if not self._adopt_body(obj):
                return
            ref = self._base_face(obj, short)
            if ref is None:
                self.message.setText(tr("⚠ That face is one of the copies. Click an original face."))
                return
            self._toggle(ref)

    def _objects_center(self):
        """pattern.objects_center, for a pattern of components whose original was deleted
        (handover: it repeats another occurrence, placed as the original stood) at that
        place: the arrows, the dots and the path's start match what the step builds."""
        center, box = pattern.objects_center(self.options, self.base)
        shift = self._seed_shift()
        if shift is None:
            return center, box
        moved = None
        if box is not None:
            moved = App.BoundBox()
            for x in (box.XMin, box.XMax):
                for y in (box.YMin, box.YMax):
                    for z in (box.ZMin, box.ZMax):
                        moved.add(shift.multVec(App.Vector(x, y, z)))
        return shift.multVec(center), moved

    def _seed_shift(self):
        try:
            if self.options.get("pattern_type") != "components" or self.target is None:
                return None
            from . import component_pattern, components

            if not component_pattern.is_component_pattern(self.target):
                return None
            found = [o for o, _s in self.options.get("objects") or [] if components.is_component(o)]
            return component_pattern.seed_shift(self.target, found[0]) if found else None
        except Exception:
            return None

    # -- Pattern Type Components (components-2: component_pattern.py) ----------------------------
    def _components_only(self):
        """True when the design has components but no body to pattern features of."""
        from . import components

        # (wave 7) also when the active component has only an empty body: the book's Mirror
        # with a subassembly or the design's row active said "needs a solid to repeat"
        try:
            empty = self.base is None or self.base.Shape.isNull() or not self.base.Shape.Solids
        except Exception:
            empty = True
        return (self.body is None or empty) and bool(components.list_components(self.doc))

    def _use_design_frame(self):
        """A pattern of components works in design coordinates: the origin axes drawn are
        the design's (a root body's or a component's at the origin)."""
        from . import component_move

        frame = component_move.frame_object(self.doc)
        if frame is not None and frame is not self.body:
            self.body = frame
            self.base = None
            for picker in (self.axis_picker, self.plane_picker):
                if picker is not None:
                    picker.remove()
            self.axis_picker = self.plane_picker = None

    def _construction_picked(self, obj, short):
        from . import construct_pattern

        datum = _construction(obj, short)
        if datum is None:
            self.message.setText(tr("⚠ Click a construction plane, axis or point."))
            return
        if self.target is not None and construct_pattern.step_of(datum) is self.target:
            self.message.setText(tr("⚠ {name} is a copy made by this pattern.", name=datum.Label))
            return
        self._use_design_frame()
        self._toggle((datum, ""))

    def _component_picked(self, obj):
        from . import components, components_core, instances

        if components.is_component(obj):
            part = obj
        else:
            chain = components.ancestors(obj)
            active = components.active_component(self.doc)
            name = components_core.component_to_pick(
                [c.Name for c in chain], active.Name if active is not None else None
            )
            part = self.doc.getObject(name) if name else None
        if part is None:
            self.message.setText(
                tr("⚠ That is in no component. Pick a component, or Pattern Type Bodies.")
            )
            return
        pattern_step = instances.pattern_of(part)
        if pattern_step is not None and pattern_step is self.target:
            self.message.setText(tr("⚠ {name} is a copy made by this pattern.", name=part.Label))
            return
        if instances.is_instance(part):
            source = instances.source_of(part)
            self.message.setText(
                tr(
                    "⚠ {part} is a copy of {source}: pick the original component.",
                    part=part.Label,
                    source=source.Label,
                )
                if source is not None
                else tr(
                    "⚠ {part} is a copy of another component: pick the original component.", part=part.Label
                )
            )
            return
        self.message.setText("")
        self._use_design_frame()
        self.options["objects"] = [(part, "")]
        self._changed(new_geometry=True)

    def _adopt_body(self, obj):
        """Fusion has no "active body": a feature or face of any body can be picked, and the
        pattern goes into that body. FreeCAD's dialog only took the active body's steps, so
        after an Extrude to a New Body the first body's hole could not be patterned at all.
        False (with the reason in the dialog) when another body's objects are picked already."""
        body = pattern.owner_body(obj)
        if body is None or body is self.body:
            return True
        if self.editing and self.body is not None:
            self.message.setText(
                tr("⚠ This pattern is in {body}: pick features of {body}.", body=self.body.Label)
            )
            return False
        if self.options["objects"]:
            self.message.setText(
                tr("⚠ One body per pattern: features of {body} are picked already. Clear the Objects "
                "box (x) to pattern {other} instead.", body=self.body.Label, other=body.Label)
            )
            return False
        tip = body.Tip
        if tip is None or tip.Shape.isNull():
            self.message.setText(tr("⚠ {body} has no solid to pattern yet.", body=body.Label))
            return False
        old = self.body
        self.body = body
        self.base = tip
        self._move_references(old, body)
        try:
            Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
        except Exception as exc:
            warn("could not activate %s: %s" % (body.Label, exc))
        for picker in (self.axis_picker, self.plane_picker):  # drawn for the other body
            if picker is not None:
                picker.remove()
        self.axis_picker = self.plane_picker = None
        self._update_pickers()
        return True

    def _move_references(self, old, new):
        """Directions, axis, plane picked on the other body: its origin axes / planes become
        the new body's; its own edges and faces cannot be used in this body and are cleared."""
        for name in ("direction", "direction2", "axis", "plane", "path"):
            ref = self.options.get(name)
            if ref is None or old is None or pattern.owner_body(ref[0]) is not old:
                continue
            role = getattr(ref[0], "Role", "")
            twin = None
            if role and ref[0] in old.Origin.OriginFeatures:
                for feature in new.Origin.OriginFeatures:
                    if getattr(feature, "Role", "") == role:
                        twin = (feature, "")
            elif ref[0].TypeId == "Sketcher::SketchObject" and name == "path":
                twin = ref  # a sketch curve can be followed from any body
            self.options[name] = twin

    def _toggle(self, ref):
        objects = list(self.options["objects"])
        if ref in objects:
            objects.remove(ref)
        else:
            objects.append(ref)
        self.options["objects"] = objects
        self.message.setText("")
        self._changed(new_geometry=True)

    def _feature_of_face(self, obj, short):
        face = profile_pick.global_face(obj, short)
        if face is None or self.body is None:
            return None
        local = _local(face, self.body)
        found = pattern.feature_of_face(self.body, local, until=self.target)
        if found is not None and self._usable_feature(found):
            return found
        return None

    def _base_face(self, obj, short):
        """(base feature, "FaceN") for a face clicked on whatever is shown (the preview)."""
        if self.base is None:
            return None
        if obj is self.base:
            return (obj, short)
        face = profile_pick.global_face(obj, short)
        if face is None:
            return None
        name = profile_pick.face_name_in(self.base, face)
        return (self.base, name) if name else None

    def _base_ref(self, obj, short):
        """A clicked edge/face of the shown part, as an element of the base feature (the
        pattern itself or later steps cannot be its own reference)."""
        if not short or self.base is None or obj is self.base:
            return (obj, short)
        body = pattern.owner_body(obj)
        if body is not self.body or not pattern.is_solid_feature(obj):
            return (obj, short)
        if self._usable_feature(obj):
            return (obj, short)
        if short.startswith("Face"):
            return self._base_face(obj, short)
        if short.startswith("Edge"):
            try:
                edge = obj.Shape.getElement(short)  # same body: same coordinates as the base
            except Exception:
                return None
            known = {}  # the picked edge's facts, read once for all candidates
            for i, candidate in enumerate(self.base.Shape.Edges, start=1):
                if _same_edge(edge, candidate, known=known):
                    return (self.base, "Edge%d" % i)
        return None

    # -- references (directions, axis, plane, path) ------------------------------------------------
    def _reference_picked(self, ref):
        name = self.active
        if name == "objects" or name not in self.fields:
            return
        obj, short = ref
        if obj.TypeId == "PartDesign::Body" and short:
            obj = obj.Tip
        if obj.TypeId in pattern.LINE_TYPES + pattern.PLANE_TYPES:
            short = ""  # a datum axis or plane is used whole, wherever it was clicked
        if short.startswith("Vertex"):
            self.message.setText(tr("⚠ Pick an edge, a face or an axis, not a point."))
            return
        if obj.TypeId == "PartDesign::Body" and not short:
            self.message.setText(tr("⚠ Pick an edge, a face, an axis or a plane, not a whole body."))
            return
        ref = self._base_ref(obj, short)
        if ref is None:
            if self.options.get("pattern_type") == "bodies" and self.body is not None:
                # the copies are of the body as it stands at the pattern (Fusion): an edge a
                # later step made or moved (a Move of the original) did not exist there
                self.message.setText(
                    tr("⚠ That was made after this pattern: the copies are of {body} as it was here. "
                    "Pick an origin axis or plane, or an edge that was there already.", body=self.body.Label)
                )
                return
            self.message.setText(tr("⚠ That belongs to the copies. Pick an edge of the original part."))
            return
        try:
            if name in ("direction", "direction2"):
                pattern.direction_of(ref)
            elif name == "axis":
                pattern.axis_of(ref)
            elif name == "plane":
                pattern.plane_of(ref)
            elif name == "path":
                if ref[0].TypeId == "Sketcher::SketchObject" and short.startswith("Edge"):
                    ref = (ref[0], short)
                pattern.path_edges(ref)
        except PatternError as exc:
            self.message.setText("⚠ " + str(exc))
            return
        self.options[name] = ref
        self.message.setText("")
        if name == "direction" and self.options.get("direction2") is None:
            self.options["direction2"] = self._perpendicular(ref)
        if name == "direction2":
            self._direction2_chosen = True
            self._second_quantity()
        self._default_distances(name)
        self.activate(self._box_after(name))
        self._changed(new_geometry=True)

    def _second_quantity(self):
        """A second direction picked by hand: Quantity 2 takes Direction 1's quantity while it
        is still the 1 it starts with (pattern_core.second_quantity)."""
        try:
            kept = bool((self.options["expressions"].get("quantity2") or "").strip())
            wanted = pattern_core.second_quantity(
                self.options["quantity"], self.options["quantity2"], kept
            )
            if wanted is None:
                return
            trial = dict(self.options, quantity2=wanted)
            try:
                pattern_core.check_total(pattern.total_instances(self.kind, trial))
            except PatternError:
                wanted = 2
            self.options["quantity2"] = wanted
            _CountAdapter(self.quantity2).set_value(wanted)
        except Exception as exc:
            warn("%s: Quantity 2: %s" % (self.title, exc))

    def _box_after(self, name):
        """The box that takes the next click once `name` was picked. Fusion's Directions box
        takes two edges in a row: after Direction 1 the next edge is Direction 2 (the one
        offered at right angles is replaced), unless a second direction was chosen already.
        With nothing picked to repeat yet, the Objects box comes first."""
        if (
            name == "direction"
            and "direction2" in self.fields
            and not self._direction2_chosen
            and self.options.get("objects")
        ):
            return "direction2"
        return "objects"

    def _perpendicular(self, ref):
        """Fusion offers the second direction at right angles to the first, in the floor plane
        (an origin axis or an edge of the part that runs that way)."""
        try:
            _p, d1 = pattern.option_direction({"direction": ref}, "direction", self.body)
        except PatternError:
            return None
        up = App.Vector(0, 0, 1)
        d2 = up.cross(d1)
        if d2.Length < 1e-6:
            d2 = App.Vector(1, 0, 0)
        d2.normalize()
        for feature in self.body.Origin.OriginFeatures:
            role = getattr(feature, "Role", "")
            if role in AXES:
                _b, axis = pattern._line_of_datum(feature)
                if abs(abs(axis.dot(d2)) - 1.0) < 1e-9:
                    return (feature, "")
        if self.base is not None:
            for i, edge in enumerate(self.base.Shape.Edges, start=1):
                if pattern._is_line(edge):
                    t = pattern._unit(edge.tangentAt(edge.FirstParameter))
                    if abs(abs(t.dot(d2)) - 1.0) < 1e-9:
                        return (self.base, "Edge%d" % i)
        return None

    def _default_distances(self, name):
        """A new direction starts with copies that clear the original (like Fusion), unless
        a distance was typed, dragged or given as a formula already."""
        if self.editing or self.kind != "rectangular":
            return
        for suffix in {"direction": ("", "2"), "direction2": ("2",)}.get(name, ()):
            ref = self.options.get("direction" + suffix)
            if ref is None or self.options["expressions"].get("distance" + suffix):
                continue
            if getattr(self, "_distance%s_set" % suffix, False):
                continue
            size = self._size_along(ref)
            quantity = self.options["quantity" + suffix]
            if self.options["distribution"] == "spacing":
                value = default_distance(size, 2)
            else:
                value = default_distance(size, max(quantity, 2))
            self.options["distance" + suffix] = value
            getattr(self, "distance%s_field" % suffix).set_value(value)

    def _size_along(self, ref):
        try:
            _p, d = pattern.option_direction({"direction": ref}, "direction", self.body)
            _c, box = self._objects_center()
            if box is None:
                return 10.0
            corners = [
                App.Vector(x, y, z)
                for x in (box.XMin, box.XMax)
                for y in (box.YMin, box.YMax)
                for z in (box.ZMin, box.ZMax)
            ]
            values = [c.dot(d) for c in corners]
            return max(values) - min(values)
        except Exception:
            return 10.0

    # -- values ----------------------------------------------------------------------------------
    def _type_changed(self, *_):
        if self._quiet:
            return
        # Fusion clears the objects when the pattern type changes (they are another kind).
        self.options["objects"] = []
        self.options["pattern_type"] = self.pattern_type.currentData()
        if self.options["pattern_type"] in ("components", "construction"):
            self._use_design_frame()
        self.activate("objects")
        self.info.setText(self._hint())
        self._update_visibility()
        self._changed(new_geometry=True)

    def _suppression_toggled(self, on):
        """Fusion: Suppression on shows the dots; off makes every copy again."""
        if self._quiet or self._closed:
            return
        try:
            if not on and self.options.get("suppressed"):
                self.options["suppressed"] = []
                self._changed(new_geometry=True)
            self._update_dots()
        except Exception as exc:
            warn("%s suppression: %s" % (self.title, exc))

    def _dot_clicked(self, index):
        """A suppression dot was pressed (inside FreeCAD's mouse handling: work comes later)."""
        self._overlay_time = time.time()
        if not self._closed:
            QtCore.QTimer.singleShot(0, lambda: self._toggle_instance(index))

    def _toggle_instance(self, index):
        if self._closed:
            return
        try:
            suppressed = set(pattern.left_out(self.kind, self.options))
            suppressed ^= {index}
            self.options["suppressed"] = sorted(suppressed)
            self._changed(new_geometry=True)
            self._update_dots()
        except Exception as exc:
            warn("%s suppression: %s" % (self.title, exc))

    def _instance_points(self):
        """Global position of every copy (suppressed ones too), at the objects' centre."""
        center, box = self._objects_center()
        if self.options["pattern_type"] in ("components", "construction"):  # (design coordinates)
            return self._component_points(center, box)
        moves = pattern.all_placements(self.kind, self.options, center=center)
        if box is not None:  # on top of what is patterned, like the arrows
            center = App.Vector(center.x, center.y, box.ZMax)
        return [pattern.to_global(self.body, move.multVec(center)) for move in moves]

    def _component_points(self, center, box):
        from . import component_pattern

        source = self.options["objects"][0][0]
        if box is not None:
            center = App.Vector(center.x, center.y, box.ZMax)
        here = pattern.to_global(self.body, center)
        if self.options["pattern_type"] == "construction":
            from . import construct_pattern

            sources = construct_pattern.picked_sources(self.options)
            moves = construct_pattern.all_moves(self.kind, self.options, sources)
            return [move.multVec(center) for move in moves]
        moves = component_pattern.all_moves(self.kind, self.options, source, self._seed_shift())
        return [move.multVec(here) for move in moves]

    def _update_dots(self):
        if self.dots is not None:
            self.dots.remove()
            self.dots = None
        box = getattr(self, "suppression", None)
        if box is None or not box.isChecked() or self._closed or self.body is None:
            return
        if not self.options["objects"] or self.error or self.waiting:
            return
        try:
            points = self._instance_points()
            count = len(points)
            kept = [i for i in pattern.left_out(self.kind, self.options) if i < count]
            if kept != list(self.options.get("suppressed") or []):
                self.options["suppressed"] = kept  # fewer copies now
            _center, objects_box = self._objects_center()
            radius = max(0.6, self._arrow_size(objects_box) * 0.12)
            self.dots = InstanceDots(self.view, points, set(kept), self._dot_clicked, radius)
        except PatternError:
            return
        except Exception as exc:
            warn("%s suppression dots unavailable: %s" % (self.title, exc))

    def _start_point_typed(self, value):
        """Fusion's Start Point: a typed share of the path fixes where it starts."""
        if self._quiet or self._closed:
            return
        self._forget_formula("start_point")
        self._start_point_set(round(float(value), 4))

    def _start_point_set(self, value):
        self.options["start_point"] = float(value)
        self._changed(new_geometry=True)

    def _show_start_point(self):
        """The Start Point box shows the stored share, else where the pattern starts by
        itself (the point of the path nearest the objects)."""
        box = getattr(self, "start_point", None)
        if box is None:
            return
        value = self.options.get("start_point")
        if value is None:
            try:
                value = pattern.auto_start_point(
                    self.options, self.base, center=self._objects_center()[0]
                )
            except Exception:
                value = None
        if value is None:
            return
        was = self._quiet
        self._quiet = True
        try:
            box.blockSignals(True)
            box.setValue(float(value))
        finally:
            box.blockSignals(False)
            self._quiet = was

    def _circular_type_changed(self, *_):
        if self._quiet:
            return
        ctype = self.circular_type.currentData()
        if ctype != "full" and abs(self.angle_field.value() - 360.0) < 1e-9:
            # an angle pattern over the whole circle is a Full one: start at a quarter
            self._quiet = True
            self.angle_field.set_value(180.0 if ctype == "angle" else 90.0)
            self._quiet = False
        elif ctype == "full" and not self.options["expressions"].get("angle"):
            # Full goes the whole way round: the box beside the disc says so (360)
            self._quiet = True
            self.angle_field.set_value(360.0)
            self._quiet = False
        self._update_visibility()
        self._changed(new_geometry=True)

    def _typed(self, *_):
        if not self._quiet:
            self._changed(new_geometry=True)

    def _distance_typed(self, value):
        if self._quiet:
            return
        self._distance_set = True
        handle = self.handles.get("distance")
        if handle is not None:
            handle.set_distance(value)
        self._changed()

    def _distance2_typed(self, value):
        if self._quiet:
            return
        self._distance2_set = True
        handle = self.handles.get("distance2")
        if handle is not None:
            handle.set_distance(value)
        self._changed()

    def _angle_typed(self, value):
        if self._quiet:
            return
        if self.circular_type.currentData() == "full" and abs(abs(value) - 360.0) > 1e-9:
            # an angle typed in the box beside the disc of a Full pattern: an Angle pattern
            self._quiet = True
            try:
                common.set_combo(self.circular_type, "angle")
            finally:
                self._quiet = False
        handle = self.handles.get("angle")
        if handle is not None:
            # the curved handle turns past half a turn (_TurnDragger): a typed 270 puts it at
            # 270, not at 180 (dragging it then jumped the angle back to 180)
            handle.set_angle(max(-360.0, min(360.0, value)))
        self._changed()

    def _dragged(self, key, value):
        if self._closed:
            return
        self._handle_press = False  # the handle took the press: no selection follows
        value = design_units.dragged(value, self.doc)
        field = self._value_fields().get(key)
        if field is not None and abs(value - round(field.value(), 2)) < 1e-9:
            return  # a click on the arrow without moving it: the value (and its formula) stays
        self.drop_formula(key)
        if key == "distance":
            self._distance_set = True
        elif key == "distance2":
            self._distance2_set = True
        field = self._value_fields().get(key)
        if field is not None:
            self._quiet = True
            try:
                field.set_value(value)
            finally:
                self._quiet = False
        self._changed()

    def _angle_dragged(self, value):
        if self._closed:
            return
        self._handle_press = False
        value = round(value, 1)
        full = self.circular_type.currentData() == "full"
        shown = 360.0 if full else round(self.angle_field.value(), 1)
        if abs(value - shown) < 1e-9 or (full and abs(abs(value) - 360.0) < 1e-9):
            return  # a click on the handle without turning it: the angle (and its formula) stays
        self.drop_formula("angle")
        if abs(value) < 1.0:
            value = 1.0 if value >= 0 else -1.0
        self._quiet = True
        try:
            if full:
                # Fusion: dragging the angle of a full circle makes an Angle pattern that goes
                # as far round as the handle (Luca: "how far you want it to revolve")
                common.set_combo(self.circular_type, "angle")
            self.angle_field.set_value(value)
        finally:
            self._quiet = False
        if full:
            log("%s: the angle handle was dragged: Type Angle, %.1f deg" % (self.title, value))
        self._changed()

    def _changed(self, new_geometry=False):
        if self._closed:
            return
        self._update_visibility()
        self._collect()
        self.dirty = True
        if new_geometry:
            self._geometry_changed = True
        self._refresh()
        self.schedule()

    # -- preview ---------------------------------------------------------------------------------
    def schedule(self):
        if not self._closed:
            super().schedule()

    def _recompute(self):
        if self._closed:
            return
        try:
            if getattr(self.doc, "Recomputing", False):
                self.schedule()  # a long recompute is still running: try again shortly
                return
            if self.dirty:
                self.dirty = False
                self._apply()
            preview.recompute(self.doc)
            self._show_ghosts()
            self.show_status()
            self._refresh()
            self._show_start_point()
            if self._geometry_changed or self._handles_stale():
                self._geometry_changed = False
                self._make_handles()
            self._update_dots()
        except Exception as exc:
            self.message.setText("⚠ " + str(exc))

    def _apply(self):
        self.waiting = ""
        self.error = ""
        try:
            pattern.check(self.kind, self.options)
        except pattern.NeedsPick as exc:
            self.waiting = str(exc)
            if not self.options["objects"] and self.target is not None and not self.editing:
                self._drop_preview()
            return
        except PatternError as exc:
            self.error = str(exc)
            return
        before = self.target
        self.crowded = self._is_crowded()
        options = dict(self.options, crowded=True) if self.crowded else self.options
        try:
            self.target = pattern.build(self.kind, options, feature=self.target)
        except PatternError as exc:
            self.error = str(exc)
        except Exception as exc:
            self.error = tr("This pattern cannot be built: {error}", error=str(exc))
        if before is not None and before is not self.target:
            try:
                pattern.set_light(before, False)  # replaced by another kind of step
            except Exception:
                pass
        self._set_light(not self.error and self._wants_light())

    # -- the light preview of heavy copies ---------------------------------------------------
    def _copies(self):
        """How many copies the pattern makes (the original not counted)."""
        total = pattern.total_instances(self.kind, self.options) - 1
        if self.kind != "mirror":
            total -= len(pattern.left_out(self.kind, self.options))
        return max(0, total)

    def _ghost_faces(self):
        """The faces a light preview repeats: what the picked features made, or the picked
        faces (global coordinates)."""
        faces = []
        for obj, sub in self.options["objects"]:
            if sub.startswith("Face"):
                face = profile_pick.global_face(obj, sub)
                if face is not None:
                    faces.append(face)
            elif not sub:
                faces.extend(self._picked_faces(obj))
        return faces

    def _is_crowded(self):
        """Many copies over each other (pattern_light.crowded)."""
        try:
            if self.kind == "path" or self.options["pattern_type"] not in ("features", "faces"):
                return False
            if self._copies() <= 20 or pattern.adjusts(self.options):
                return False
            moves = [pattern_light.move_matrix(m) for m in pattern.placements(self.kind, self.options)]
            return pattern_light.crowded(self._ghost_faces(), moves)
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            return False

    def _wants_light(self):
        try:
            target = self.target
            if target is None or target.TypeId != pattern.ENGINE:
                return False
            if self.kind == "path" or self.options["pattern_type"] not in ("features", "faces"):
                return False
            if pattern.adjusts(self.options):
                return False  # every copy differs: only the real build shows them
            return self.crowded or pattern_light.heavy(self._ghost_faces(), self._copies())
        except Exception as exc:
            warn("%s: %s" % (self.title, exc))
            return False

    def _set_light(self, on):
        target = self.target
        if target is None or not pattern.alive(target):
            self.light = False
            return
        if pattern.is_light(target) != bool(on):
            pattern.set_light(target, on)
            target.touch()
        self.light = bool(on)
        if on:
            self._went_light = True

    def _show_ghosts(self):
        if not self.light or self.body is None or self._closed:
            if self.ghosts is not None:
                self.ghosts.clear()
            return
        try:
            if self.ghosts is None:
                self.ghosts = pattern_light.Ghosts(self.view)
            moves = pattern.placements(self.kind, self.options)
            matrices = pattern_light.global_matrices(moves, self.body.getGlobalPlacement())
            self.ghosts.show(self._ghost_faces(), matrices)
        except Exception as exc:
            warn("%s preview: %s" % (self.title, exc))

    def _build_now(self):
        """OK on a light preview: the copies are built, once, with a progress window and
        Cancel. False (and the reason in the dialog) when they could not be."""
        target = self.target
        pattern.set_light(target, False)
        target.touch()
        pattern.CANCELLABLE[0] = True
        try:
            preview.recompute(self.doc)
        finally:
            pattern.CANCELLABLE[0] = False
        text = pattern_core.plain_failure(preview.failure(target))
        if not text:
            self.light = False
            return True
        self._set_light(True)  # back to the preview: nothing half-built stays in the design
        preview.recompute(self.doc)
        self.message.setText("⚠ " + text)
        return False

    def _drop_preview(self):
        body = pattern.owner_body(self.target)
        pattern.remove(self.target)
        self.target = None
        self._remove_handles()
        if body is not None:
            pattern.show_tip(body)

    def feature(self):
        return self.target

    def show_status(self):
        taken = ""
        light = ""
        if self.light and not self.waiting:
            copies = self._copies()
            light = trn(
                "Preview: {n} copy. Built when you press OK.",
                "Preview: {n} copies. Built when you press OK.",
                copies,
            )
            if self.crowded:
                light += "\n" + CROWDED_NOTE
        self.info.setText(tjoin("\n", [t for t in (self.waiting, taken, light) if t]))
        if self.formula_error:
            self.message.setText("⚠ " + self.formula_error)
            return
        if self.waiting:
            self.message.setText("")
            return
        if self.error:
            self.message.setText("⚠ " + self.error)
            return
        text = pattern_core.plain_failure(preview.failure(self.target))
        self.message.setText("⚠ " + text if text else "")

    def _refresh(self):
        """Selection boxes, the list of picks, the highlight in the 3D view."""
        if self._closed:
            return
        objects = [ref for ref in self.options["objects"] if pattern.alive(ref[0])]
        self.options["objects"] = objects
        count = len(objects)
        self.fields["objects"].set_text(tr("{count} selected", count=count) if count else "")
        names = []
        refs = [self.options.get(n) for n in ("direction", "direction2", "axis", "plane", "path")]
        titles = self._titles() if objects or any(refs) else {}
        for obj, sub in self._listed(objects):
            title = titles.get(obj.Name, obj.Label)
            text = title
            if sub:
                element = known_text(sub.rstrip("0123456789"))
                text = tr("{element} of {name}", element=element, name=title)
            if text not in names:
                names.append(text)
        self.objects_label.setText(tjoin(", ", names[:6]) + (" ..." if len(names) > 6 else ""))
        for name in ("direction", "direction2", "axis", "plane", "path"):
            if name in self.fields:
                self.fields[name].set_text(self._ref_text(self.options.get(name), titles))
        self._show_marks()

    @staticmethod
    def _listed(objects):
        """The picks in timeline order (they are repeated in that order too)."""
        order = {}
        for obj, _sub in objects:
            body = pattern.owner_body(obj)
            if body is not None and body.Name not in order:
                order[body.Name] = {o.Name: i for i, o in enumerate(body.Group)}

        def key(ref):
            body = pattern.owner_body(ref[0])
            index = order.get(body.Name, {}) if body is not None else {}
            return index.get(ref[0].Name, len(index))

        return sorted(objects, key=key)

    @staticmethod
    def _ref_text(ref, titles):
        """A picked reference as the user knows it: "X Axis", "Edge of Extrude 1"."""
        text = pattern.ref_label(ref)
        if not ref or not pattern.alive(ref[0]):
            return text
        title = titles.get(ref[0].Name)
        if not ref[1]:
            return title or text  # a whole sketch as the path: "Sketch 3", as in the browser
        if title:
            element = known_text(ref[1].rstrip("0123456789") or ref[1])
            return tr("{element} of {name}", element=element, name=title)
        return text

    def _titles(self):
        """{object name: its title in the timeline} ("Extrude 2"), as the user knows them."""
        try:
            from . import timeline_ops

            timeline = timeline_ops.timeline(self.doc, deps=False)
            return {item.name: item.display for item in timeline.items}
        except Exception:
            return {}

    def _show_marks(self):
        if self.marks is None or self.body is None:
            return
        faces, lines = [], []
        try:
            picked = list(self.options["objects"])
            plane = self.options.get("plane")
            if plane is not None and plane[1].startswith("Face"):
                picked.append(plane)  # a flat face picked as the mirror plane is shown too
            for obj, sub in picked:
                if sub.startswith("Face"):
                    face = profile_pick.global_face(obj, sub)
                    if face is not None:
                        faces.append(face)
                elif not sub:  # a feature or a body: its faces light up, as in Fusion
                    faces.extend(self._picked_faces(obj))
            size = self._size()
            for name in ("direction", "direction2", "axis", "path"):
                ref = self.options.get(name)
                if ref is None or name not in self.fields:
                    continue
                try:
                    if name == "path":
                        for edge in pattern.option_path(self.options, self.body):
                            pts = edge.discretize(24)
                            for a, b in zip(pts, pts[1:]):
                                lines.append(
                                    (
                                        pattern.to_global(self.body, a),
                                        pattern.to_global(self.body, b),
                                    )
                                )
                        continue
                    if name == "axis":
                        point, d = pattern.option_axis(self.options, self.body)
                    else:
                        point, d = pattern.option_direction(self.options, name, self.body)
                    if name != "axis":
                        center, _box = self._objects_center()
                        if self.options["objects"]:
                            point = center
                    lines.append(
                        (
                            pattern.to_global(self.body, point - d * (size * 0.15)),
                            pattern.to_global(self.body, point + d * (size * 0.6)),
                        )
                    )
                except Exception:
                    continue
            self.marks.show(faces, lines)
        except Exception as exc:
            warn("%s highlight: %s" % (self.title, exc))

    MAX_LIT_FACES = 400  # a body with more faces is not shaded (it would slow every change)

    def _picked_faces(self, obj):
        """Faces of the part that show a picked feature (the faces it made) or a picked body
        (all of it), global coordinates. Fusion shades what is picked blue; before, a feature
        picked in the timeline showed nowhere in the view. Cached: the part before the
        pattern does not change while the dialog is open."""
        cache = getattr(self, "_lit_cache", None)
        if cache is None:
            cache = self._lit_cache = {}
        try:
            if obj.TypeId == "PartDesign::Body":
                key = ("body", obj.Name, shape_id.of(obj.Shape))
                if key not in cache:
                    shape = obj.Shape
                    faces = list(shape.Faces) if len(shape.Faces) <= self.MAX_LIT_FACES else []
                    cache[key] = faces
                return cache[key]
            base = self.base
            if base is None or base.Shape.isNull() or not pattern.is_solid_feature(obj):
                return []
            key = ("feature", obj.Name, base.Name, shape_id.of(base.Shape), shape_id.of(obj.Shape))
            if key not in cache:
                cache[key] = [
                    pattern.to_global_shape(self.body, f)
                    for f in pattern.faces_made_by(obj, base.Shape, self.MAX_LIT_FACES)
                ]
            return cache[key]
        except Exception:
            return []

    # -- handles ---------------------------------------------------------------------------------
    def _remove_handles(self):
        for handle in self.handles.values():
            try:
                handle.remove()
            except Exception:
                pass
        self.handles = {}

    def _arrow_size(self, box=None):
        """Arrows about an eighth of the part's size (Fusion's are about that on screen)."""
        try:
            part = self.base.Shape.BoundBox
            return max(3.0, min(part.DiagonalLength * 0.12, 25.0))
        except Exception:
            diag = box.DiagonalLength if box is not None else 30.0
            return max(3.0, min(diag * 0.5, 25.0))

    def _wanted_handles(self):
        wanted = set()
        if self.target is None or self.error:
            return wanted
        if self.kind == "rectangular":
            wanted.add("distance")
            if self.options["direction2"] is not None:
                wanted.add("distance2")
        elif self.kind == "circular":
            # every Type: in Full the disc stands at 360 and a drag makes it an Angle pattern
            wanted.add("angle")
        elif self.kind == "path" and self.options["distribution"] != "points":
            wanted.add("distance")
        return wanted

    def _handles_stale(self):
        if any(_is_dragging(h) for h in self.handles.values()):
            return False
        return self._wanted_handles() != set(self.handles)

    def _make_handles(self):
        if self._closed or any(_is_dragging(h) for h in self.handles.values()):
            return
        self._remove_handles()
        wanted = self._wanted_handles()
        if not wanted or self.body is None:
            return
        try:
            center, box = self._objects_center()
            size = self._arrow_size(box)
            # The arrows start on top of what is patterned (a hole's centre would be inside
            # the part, where it can be neither seen nor grabbed), a little above it.
            if box is not None:
                center = App.Vector(center.x, center.y, box.ZMax + size * 0.15)
            if self.kind == "rectangular":
                for suffix in ("", "2"):
                    key = "distance" + suffix
                    if key not in wanted:
                        continue
                    _p, d = pattern.option_direction(
                        self.options, "direction" + suffix, self.body
                    )
                    origin = pattern.to_global(self.body, center)
                    direction = pattern.to_global(self.body, vector=d)
                    self.handles[key] = ArrowDragger(
                        origin,
                        direction,
                        float(self.options[key]),
                        size,
                        on_drag=lambda v, k=key: self._dragged(k, v),
                        on_release=lambda v, k=key: self._dragged(k, v),
                    )
                    common.on_top(self.handles[key].root)  # Fusion never hides its arrows
                    self.handles[key].origin = origin  # tests aim at the arrow
                    self.handles[key].direction = direction
                    self._attach_box(key)
            elif self.kind == "path":
                path = pattern._Path(pattern.option_path(self.options, self.body))
                start = path.locate(center)
                point, tangent = path.at(start)
                origin = pattern.to_global(self.body, point)
                direction = pattern.to_global(self.body, vector=tangent)
                self.handles["distance"] = ArrowDragger(
                    origin,
                    direction,
                    float(self.options["distance"]),
                    size,
                    on_drag=lambda v: self._dragged("distance", v),
                    on_release=lambda v: self._dragged("distance", v),
                )
                common.on_top(self.handles["distance"].root)
                self.handles["distance"].origin = origin
                self.handles["distance"].direction = direction
                self._attach_box("distance")
            elif self.kind == "circular":
                point, axis = pattern.option_axis(self.options, self.body)
                offset = center - point
                radial = offset - axis * offset.dot(axis)
                if radial.Length < 1e-6:
                    radial = axis.cross(App.Vector(1, 0, 0))
                    if radial.Length < 1e-6:
                        radial = axis.cross(App.Vector(0, 1, 0))
                radius = max(radial.Length, 5.0)
                radial.normalize()
                pivot = point + axis * offset.dot(axis)
                if self.options["circular_type"] == "full":
                    angle = 360.0  # the whole way round: the disc stands on the original
                else:
                    angle = max(-360.0, min(360.0, float(self.options["angle"])))
                self.handles["angle"] = _TurnDragger(
                    pattern.to_global(self.body, pivot),
                    pattern.to_global(self.body, vector=axis),
                    pattern.to_global(self.body, vector=radial),
                    angle,
                    radius,
                    size * 0.3,
                    on_drag=self._angle_dragged,
                    on_release=self._angle_dragged,
                )
                common.on_top(self.handles["angle"].root)
                self._attach_box("angle")
        except Exception as exc:
            warn("%s handles unavailable: %s" % (self.title, exc))

    def _attach_box(self, key):
        """The value box next to the handle `key`: its field's text, and a value or formula
        typed in it goes to that field."""
        field = self._value_fields().get(key)
        if field is None:
            return None
        return self.value_boxes.attach(
            self.handles.get(key),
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

    # -- OK / Cancel -----------------------------------------------------------------------------
    def accept(self):
        if self._closed:
            return True
        if self.formula_error:
            self.message.setText("⚠ " + self.formula_error)
            return False
        self._timer.stop()
        self._collect()
        self.dirty = False
        self._apply()
        if self.waiting or self.target is None:
            self.message.setText("⚠ " + (self.waiting or tr("Select what to pattern first.")))
            self.info.setText("")
            return False
        if self.error:
            self.message.setText("⚠ " + self.error)
            return False
        if self.light:
            if not self._build_now():
                self._show_ghosts()
                return False
        else:
            preview.recompute(self.doc)
        text = pattern_core.plain_failure(preview.failure(self.target))
        if text:
            self.message.setText("⚠ " + text)
            return False
        body = pattern.owner_body(self.target)
        self.cleanup()
        preview.end_transaction(self.doc)
        self._close()
        if body is not None:
            pattern.show_tip(body)
        log("%s done" % self.title)
        return True

    def reject(self):
        if self._closed:
            return True
        self._timer.stop()
        body = self.body
        edited = self.target if self.editing else None
        self.cleanup()
        preview.end_transaction(self.doc, abort=True)
        if edited is not None and getattr(self, "_went_light", False):
            # An edit that was previewed light: Cancel put the step's values and its solid
            # back as they were before the dialog, so there is nothing to build again (the
            # knurl would be built for half a minute to give the same solid).
            try:
                if pattern.alive(edited) and not edited.Shape.isNull():
                    edited.purgeTouched()
            except Exception as exc:
                warn("%s: %s" % (self.title, exc))
        preview.recompute_changed(self.doc)
        self._close()
        if body is not None and pattern.alive(body):
            pattern.show_tip(body)
        return True

    def cleanup(self):
        self._closed = True
        self._unwatch()
        for guard in (self.escape, self.undo_guard, self.enter):
            try:
                guard.remove()
            except Exception:
                pass
        self._remove_handles()
        self.value_boxes.discard()
        if self.dots is not None:
            self.dots.remove()
            self.dots = None
        if self.marks is not None:
            self.marks.remove()
            self.marks = None
        if self.ghosts is not None:
            self.ghosts.remove()
            self.ghosts = None
        try:
            if self.target is not None and pattern.alive(self.target):
                pattern.set_light(self.target, False)
        except Exception:
            pass
        super().cleanup()


def _plain_formula_error(text):
    """A value typed in a field that is no number, said without FreeCAD's expression jargon
    ("Property 'abc' not found in 'abc'")."""
    text = str(text or "")
    if " is not a value here: " not in text:
        return text
    typed, why = text.split(" is not a value here: ", 1)
    low = why.lower()
    if "not found" in low:
        return (
            tr("{typed} is not a number or a parameter name. Type a number, a parameter "
            "(Change Parameters) or a formula.", typed=typed)
        )
    if "unit" in low:
        return tr("{typed} has the wrong unit for this field.", typed=typed)
    return tr("{typed} is not a number or a formula that can be worked out.", typed=typed)


# -- commands ---------------------------------------------------------------------------------------
def _selection_now():
    found = []
    for sel in Gui.Selection.getSelectionEx():
        for name in list(sel.SubElementNames) or [""]:
            obj, short = common.resolve(sel.Object, name)
            if obj is not None:
                found.append((obj, short))
    return found


def _selected_body(selection):
    for obj, _sub in selection:
        body = pattern.owner_body(obj)
        if body is not None:
            return body
    return None


def _surface_body(selection):
    """The surface body picked before the command (Fusion patterns and mirrors surface bodies
    as bodies: SURFACE > CREATE > Pattern, Mirror; surface-4), or None."""
    try:
        from . import surfmod

        for obj, _sub in selection:
            body = obj if obj.TypeId == "PartDesign::Body" else pattern.owner_body(obj)
            if body is not None and surfmod.is_surface_body(body):
                return body
    except Exception:
        pass
    return None


def _shown_surface(doc):
    """With no solid to repeat: a shown surface body (it is repeated as a body), or None."""
    try:
        from . import surfmod_ui

        return surfmod_ui.shown_surface_body(doc)
    except Exception:
        return None


def start(kind, panel_class=None):
    """Run a pattern command; things selected before it starts are its objects."""
    panel_class = panel_class or PatternPanel
    selection = _selection_now()
    if not commands.finish_open_dialog():
        return None
    doc = App.ActiveDocument
    if doc is None:
        commands.tell(tr("Open or start a design first."))
        return None
    body = _selected_body(selection)
    if body is not None and body is not commands.active_body():
        try:
            Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
        except Exception as exc:
            warn("could not activate %s: %s" % (body.Label, exc))
    surface = _surface_body(selection)
    body = surface or commands.find_body()  # a surface body is patterned as a body (surface-4)
    tip = body.Tip if body is not None else None
    if surface is None and (tip is None or tip.Shape.isNull() or not tip.Shape.Solids):
        surface = _shown_surface(doc)
    from . import components as _components  # (wave 7) components can be repeated too

    has_parts = any(
        _components.has_solids(part, doc, recursive=True)
        for part in _components.list_components(doc)
    )
    no_solid = tip is None or tip.Shape.isNull() or not tip.Shape.Solids
    if surface is None and no_solid and not has_parts:
        commands.tell(
            tr("{command} needs a solid to repeat: make one first (Create Sketch, then Extrude).", command=pattern.TITLES[kind])
        )
        return None
    panel = None
    try:
        panel = panel_class(doc, kind=kind, preselection=selection)
        Gui.Control.showDialog(panel)
    except Exception:
        if panel is not None and not panel._closed:
            try:
                panel.reject()
            except Exception:
                pass
        raise
    log("%s started" % pattern.TITLES[kind].lower())
    return panel


class _PatternCommand:
    kind = "rectangular"
    tip = ""

    def GetResources(self):
        return {
            "MenuText": pattern.TITLES[self.kind],
            "ToolTip": self.tip,
            "Pixmap": ui_icon_path(ICONS[self.kind]),
        }

    def IsActive(self):
        return App.ActiveDocument is not None

    def Activated(self):
        try:
            start(self.kind)
        except Exception as exc:
            warn("%s could not start: %s" % (pattern.TITLES[self.kind], exc))


class RectangularPatternCommand(_PatternCommand):
    kind = "rectangular"
    tip = (
        tr("Repeat features, faces or a body in rows and columns: quantity and distance in one "
        "or two directions, with a live preview and drag arrows")
    )


class CircularPatternCommand(_PatternCommand):
    kind = "circular"
    tip = tr("Repeat features, faces or a body around an axis: full circle, an angle or symmetric")


class PatternOnPathCommand(_PatternCommand):
    kind = "path"
    tip = tr("Repeat features, faces or a body along an edge or a sketch curve")


def edit(feature):
    """Open the pattern's dialog on an existing pattern (timeline double-click)."""
    try:
        if Gui.Control.activeDialog() and not commands.finish_open_dialog():
            return
        kind = pattern.kind_of(feature)
        if kind == "mirror":
            from .mirror_ui import MirrorPanel

            Gui.Control.showDialog(MirrorPanel(feature.Document, kind=kind, feature=feature))
        else:
            Gui.Control.showDialog(PatternPanel(feature.Document, kind=kind, feature=feature))
    except Exception as exc:
        warn("could not edit %s: %s" % (feature.Label, exc))


class _DeleteWatch:
    """Deleting a pattern of bodies (the timeline's Delete) also deletes the bodies it made, as
    in Fusion. The copies are removed a moment later, as their own undo step: nothing is
    removed inside FreeCAD's delete."""

    def slotDeletedObject(self, obj):
        try:
            if pattern.is_body_pattern(obj):
                name = obj.Document.Name
                QtCore.QTimer.singleShot(0, lambda: _remove_orphans(name))
        except Exception:
            pass


def keep_hidden_later(doc_name, delay_ms=500):
    """keep_copy_features_hidden() once more a moment later (upgrade.after_open runs it as
    soon as the opened design is ready; FreeCAD shows the copy features while opening it)."""

    def run():
        try:
            if doc_name in App.listDocuments():
                keep_copy_features_hidden(App.getDocument(doc_name))
        except Exception as exc:
            warn("pattern copies: %s" % exc)

    QtCore.QTimer.singleShot(delay_ms, run)


def _remove_orphans(doc_name):
    try:
        if doc_name not in App.listDocuments():
            return
        doc = App.getDocument(doc_name)
        if not pattern.orphan_copies(doc):
            return  # an undo took the copies away with their pattern
        doc.openTransaction("Delete pattern copies")  # no-tr
        try:
            pattern.remove_orphans(doc)
        except Exception:
            transactions.close(doc, abort=True)
            raise
        transactions.close(doc)
        preview.recompute(doc)
        log("copies of a deleted pattern removed")
    except Exception as exc:
        warn("could not remove the copies of a deleted pattern: %s" % exc)


_WATCH = {"observer": None}


def install_delete_watch():
    if _WATCH["observer"] is None:
        _WATCH["observer"] = _DeleteWatch()
        App.addDocumentObserver(_WATCH["observer"])


try:
    install_delete_watch()
    pattern.install_orphan_watch()
except Exception as _exc:  # never let an import fail the commands
    warn("pattern delete watch unavailable: %s" % _exc)


COMMANDS = {
    "Fission180_RectangularPattern": RectangularPatternCommand,
    "Fission180_CircularPattern": CircularPatternCommand,
    "Fission180_PatternOnPath": PatternOnPathCommand,
}
EDITORS = {
    "PartDesign::LinearPattern": edit,
    "PartDesign::PolarPattern": edit,
    "Fission180::RectangularPattern": edit,
    "Fission180::CircularPattern": edit,
    "Fission180::PatternOnPath": edit,
}
