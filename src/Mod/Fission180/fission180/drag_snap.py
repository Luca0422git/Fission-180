# SPDX-License-Identifier: LGPL-2.1-or-later
"""A dragged arrow snaps to what the mouse is over (Fusion): a corner, an edge that lies at one
height, the middle of a slanted edge, a point or line of a shown sketch, a parallel flat face.
Shared by Press Pull, Offset Face, Shell and Offset Plane; Extrude, which has sides and extents
of its own, takes its edges and sketch points from here (extrude_ui._snap_under). The rules are
in drag_snap_core.py.

A dialog makes one DragSnap(panel), and asks it in its drag handler:

    found = self.snap.at(arrow, value, released)    # (exact value, words) or None

Sources: Autodesk Community, "How to pull face that it aligns / snaps with offset plane?" (Jeff
Strater, Autodesk: "once you start the drag, clicking a face will cause the face being dragged to
snap to the clicked face"; a parallel plane too) and "Extrude to Face / Edge / Vertex". Edges and
sketch points go further than what those threads say of Fusion (parity/extrude-presspull.md).
"""

import FreeCAD as App
import FreeCADGui as Gui

from . import drag_snap_core as core
from . import extrude, extrude_to_face, pointer, protractor, warn
from .compat import QtCore

MIDDLE_PX = 9  # the mouse this close to the middle of a slanted edge takes it


# -- how far along the arrow a thing lies -------------------------------------------------------
class Along:
    """An arrow that moves a flat thing: distances along `direction` from `origin`."""

    def __init__(self, origin, direction):
        self.origin = App.Vector(origin)
        self.direction = App.Vector(direction)
        self.direction.normalize()

    def point(self, p):
        return (App.Vector(p) - self.origin).dot(self.direction)

    def face(self, face):
        """The value that ends level with `face`, or None (not flat, not parallel)."""
        if face.Surface.TypeId != "Part::GeomPlane":
            return None
        if abs(abs(face.Surface.Axis.dot(self.direction)) - 1.0) > core.PARALLEL:
            return None
        return self.point(face.CenterOfMass)


class Radial:
    """An arrow on a round wall: the wall's radius is `radius` at 0 and grows (sign 1) or
    shrinks (sign -1, a hole: plus adds material) with the value."""

    def __init__(self, center, axis, radius, sign):
        self.center = App.Vector(center)
        self.axis = App.Vector(axis)
        self.axis.normalize()
        self.radius, self.sign = float(radius), sign

    def point(self, p):
        rel = App.Vector(p) - self.center
        return self.sign * ((rel - self.axis * rel.dot(self.axis)).Length - self.radius)

    def face(self, face):
        if face.Surface.TypeId != "Part::GeomCylinder":
            return None
        if abs(abs(face.Surface.Axis.dot(self.axis)) - 1.0) > core.PARALLEL:
            return None
        rel = face.Surface.Center - self.center
        if (rel - self.axis * rel.dot(self.axis)).Length > core.FLAT:
            return None
        return self.sign * (face.Surface.Radius - self.radius)


def ruler(origin, direction, face=None):
    """The way to measure for an arrow on `face` (global): Radial on a cylinder, else Along."""
    if face is not None and face.Surface.TypeId == "Part::GeomCylinder":
        rel = App.Vector(origin) - face.Surface.Center
        axis = App.Vector(face.Surface.Axis)
        out = rel - axis * rel.dot(axis)
        sign = 1 if out.dot(App.Vector(direction)) > 0 else -1
        return Radial(face.Surface.Center, axis, face.Surface.Radius, sign)
    return Along(origin, direction)


# -- what the mouse is over ---------------------------------------------------------------------
def _element(obj, short):
    try:
        return extrude._to_global(obj.Shape.getElement(short), obj)
    except Exception:
        return None


def _edge_level(edge, measure):
    """The value of an edge that lies at one height all along, or None."""
    a, b = edge.ParameterRange
    if not (abs(a) < 1e90 and abs(b) < 1e90):
        return None
    samples = 2 if edge.Curve.TypeId == "Part::GeomLine" and isinstance(measure, Along) else 9
    values = [measure.point(edge.valueAt(a + (b - a) * i / (samples - 1.0))) for i in range(samples)]
    return core.one_height(values)


def _middle(edge):
    try:
        return edge.valueAt(edge.getParameterByLength(edge.Length / 2.0))
    except Exception:
        return None


def level_of(obj, short, measure, near=None):
    """(value, what, shape to mark) of a face, edge or corner of a part or sketch, a plane, or
    None when it has no one height. near(point): is the mouse on that point (for the middle of
    a slanted edge; None: middles are left out)."""
    if obj is None:
        return None
    if obj.TypeId in extrude.PLANE_TYPES:
        plane = extrude._plane_of_ref((obj, ""))
        if plane is None or not isinstance(measure, Along):
            return None
        if abs(abs(plane[1].dot(measure.direction)) - 1.0) > core.PARALLEL:
            return None
        return measure.point(plane[0]), "plane", None
    drawn = extrude.is_sketch(obj)
    if not short.startswith(("Vertex", "Edge")) and (drawn or not short.startswith("Face")):
        return None
    shape = _element(obj, short)
    if shape is None or shape.isNull():
        return None
    return shape_level(shape, short, measure, near, drawn)


def shape_level(shape, short, measure, near=None, drawn=False):
    """level_of for the shape itself (global; `drawn`: it is a sketch's)."""
    if short.startswith("Vertex"):
        return measure.point(shape.Point), "sketch point" if drawn else "point", shape.Point  # no-tr
    if short.startswith("Face"):
        value = measure.face(shape)
        return None if value is None else (value, "face", shape)
    value = _edge_level(shape, measure)
    if value is not None:
        return value, "sketch line" if drawn else "edge", shape  # no-tr
    middle = _middle(shape) if near is not None else None
    if middle is not None and near(middle):
        return measure.point(middle), "middle", middle
    return None


def own_element(base, obj, short, point, shape=None):
    """For a hit on the part being changed: the element of the part BEFORE the change (`base`,
    a global shape) the hit lies on, or None (the moved face, a new corner: the arrow must not
    snap to what it moves itself)."""
    import Part

    shape = shape if shape is not None else _element(obj, short)
    if shape is None:
        return None
    if short.startswith("Vertex"):
        for vertex in base.Vertexes:
            if (vertex.Point - shape.Point).Length < 1e-5:
                return vertex
        return None
    probe = Part.Vertex(App.Vector(point))
    for candidate in base.Edges if short.startswith("Edge") else base.Faces:
        box = candidate.BoundBox
        box.enlarge(0.05)
        if box.isInside(App.Vector(point)) and candidate.distToShape(probe)[0] <= 0.05:
            if short.startswith("Edge") or candidate.Surface.TypeId == shape.Surface.TypeId:
                return candidate
    return None


class _Mouse(QtCore.QObject):
    """Notes where the mouse is over the 3D view (the event goes on unchanged)."""

    KINDS = (
        QtCore.QEvent.MouseMove,
        QtCore.QEvent.MouseButtonPress,
        QtCore.QEvent.MouseButtonRelease,
    )

    def __init__(self, widget):
        super().__init__()
        self.pos = None
        self.spot = None
        self.widget = widget
        widget.installEventFilter(self)

    def eventFilter(self, _obj, event):
        try:
            if event.type() in self.KINDS:
                where = event.position() if hasattr(event, "position") else event.pos()
                self.pos = (float(where.x()), float(where.y()))
                self.spot = pointer.spot()  # the camera it was seen with (the VR pointer)
        except Exception:
            pass
        return False


def pixel_of(widget, pos):
    ratio = widget.devicePixelRatioF() or 1.0
    return pos[0] * ratio, (widget.height() - pos[1]) * ratio


def scale_at(view, pixel):
    from . import taskui

    try:
        return taskui.mm_per_pixel(view, view.getPoint(int(pixel[0]), int(pixel[1])))
    except Exception:
        return 0.1


def nearer(view, pixel):
    """near(point) for level_of: is the point drawn within MIDDLE_PX of the mouse."""

    def near(point):
        try:
            x, y = view.getPointOnViewport(App.Vector(point))
        except Exception:
            return False
        return (x - pixel[0]) ** 2 + (y - pixel[1]) ** 2 <= MIDDLE_PX**2

    return near


def ordered(hits):
    """Corners before edges before faces: the smallest thing under the mouse is meant."""
    rank = {"V": 0, "E": 1, "F": 2}
    return sorted((h for h in hits if h[1][:1] in rank), key=lambda h: rank[h[1][:1]])


def mark_shape(what, thing, scale):
    """The shape SnapHighlight draws for a found thing."""
    import Part

    if what in ("point", "sketch point", "middle"):
        return extrude_to_face.point_mark(thing, scale)
    if what in ("edge", "sketch line"):
        try:
            points = thing.discretize(max(2, min(40, int(thing.Length / max(scale * 6, 1e-6)))))
            r = max(scale * 2.0, 1e-3)
            tubes = []
            for a, b in zip(points, points[1:]):
                if (b - a).Length > 1e-7:
                    tubes.append(Part.makeCylinder(r, (b - a).Length, a, b - a))
            return Part.makeCompound(tubes)
        except Exception:
            return None
    return thing


class DragSnap:
    """One per dialog. measure(arrow) -> Along / Radial of the arrow; own(obj) -> True for the
    dialog's own preview and the part it changes; base() -> that part before the change (a
    global shape, or None); allow(value) -> may the arrow stand there."""

    def __init__(self, own=None, base=None, measure=None, allow=None):
        self.own = own or (lambda obj: False)
        self.base = base or (lambda: None)
        self.measure = measure or (lambda arrow: Along(arrow.origin, arrow.direction))
        self.allow = allow or (lambda value: True)
        self.last = None  # (value, words) the arrow is on now
        self.note = None  # the same, kept until the value changes (what the dialog says)
        self.mark = None
        self.mouse = None
        try:
            from . import taskui

            widget = taskui.view_widget()
            if widget is not None:
                self.mouse = _Mouse(widget)
        except Exception as exc:
            warn("arrow snap: mouse tracking unavailable: %s" % exc)

    # -- asked by the dialogs
    def at(self, arrow, value, released=False):
        """(value, words) the dragged arrow snaps to, or None. Let go (`released`): what it was
        on, without looking again (the mark goes)."""
        if released:
            found, self.last = self.last, None
            self.clear_mark()
            return found
        try:
            found = self._look(arrow, value)
        except Exception as exc:
            warn("arrow snap: %s" % exc)
            found = None
        if found is None:
            self.last = self.note = None
            self.clear_mark()
            return None
        level, what, key, shape = found
        self.last = self.note = (level, core.words(what, level))
        self._show(key, shape)
        return self.last

    def click(self, arrow, obj, short, point=None):
        """(value, words) for a thing that was clicked while the arrow's value is dragged, or
        None when it is not at one height."""
        try:
            found = level_of(obj, short, self.measure(arrow))
        except Exception as exc:
            warn("arrow snap: %s" % exc)
            return None
        if found is None or not self.allow(core.clean(found[0])):
            return None
        level = core.clean(found[0])
        self.note = (level, core.words(found[1], level))
        return self.note

    def words(self, value):
        """What the last snap said, while the value is still the one it gave."""
        if self.note is not None and abs(self.note[0] - float(value)) < 1e-9:
            return self.note[1]
        return ""

    def _look(self, arrow, raw):
        if self.mouse is None or self.mouse.pos is None or protractor.ctrl_held():
            return None  # (Ctrl: the arrow goes free, as the angle handles do)
        with pointer.looking_as(self.mouse.spot):
            return self._under(arrow, raw)

    def _under(self, arrow, raw):
        view = Gui.ActiveDocument.ActiveView
        pixel = pixel_of(self.mouse.widget, self.mouse.pos)
        scale = scale_at(view, pixel)
        measure = self.measure(arrow)
        near = nearer(view, pixel)
        base = None
        for obj, short, point in ordered(extrude_to_face.hits_at(view, pixel, scale, True)):
            if self.own(obj):
                base = base if base is not None else self.base()
                if base is None:
                    continue
                shape = own_element(base, obj, short, point)
                found = None if shape is None else shape_level(shape, short, measure, near)
            else:
                found = level_of(obj, short, measure, near)
            if found is None:
                continue
            level = core.clean(found[0])
            if not core.reachable(found[1], level, raw) or not self.allow(level):
                continue
            return level, found[1], (obj.Name, short, found[1], level), mark_shape(
                found[1], found[2], scale
            )
        return None

    # -- the mark
    def _show(self, key, shape):
        if self.mark is None:
            self.mark = extrude_to_face.SnapHighlight(Gui.ActiveDocument.ActiveView)
        if shape is None:
            self.mark.clear()
        else:
            self.mark.show(key, shape)

    def clear_mark(self):
        if self.mark is not None:
            self.mark.clear()

    def remove(self):
        self.clear_mark()
        self.mark = None
        self.last = None
        mouse, self.mouse = self.mouse, None
        if mouse is not None:
            try:
                mouse.widget.removeEventFilter(mouse)
            except Exception:
                pass  # the view closed with its design
            mouse.widget = None

