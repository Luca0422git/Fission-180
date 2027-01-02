# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: what a tool picks outside the form: sketch curves, edges, faces and bodies of the design,
planes and axes. FreeCAD's own picking finds them (form_mouse lets the clicks beside the form
through); here they become form_tools.Outside, in the form's coordinates, and are drawn while the
dialog is open. read(...) is the same for the AI connector."""

import FreeCAD as App
import numpy as np

from . import log, warn
from . import form_cage as fc
from . import form_tools as ft
from .i18n import tr

V = App.Vector
STEPS = 48  # places along one curved edge
WORDS = {"curves": tr("Select a sketch curve or an edge."), "model faces": tr("Select a face of a body."),
         "models": tr("Select a body."), "model faces models": tr("Select a face of a body or a body."),
         "plane": tr("Select a plane or a flat face."), "axis": tr("Select an axis or a straight edge.")}  # fmt: skip


def _row(v):
    return (float(v.x), float(v.y), float(v.z))


def _frame(origin, z, x=None):
    from .form_edit import axes_from

    axes = axes_from(_row(z), None if x is None else _row(x))
    return np.c_[np.array(_row(origin)), axes.T]


def read(obj, sub, kinds, placement=None, chain=True):
    """The first of `kinds` that this object's element is, as an Outside, or None. placement: the
    form's own coordinates in the design."""
    into = (placement or App.Placement()).inverse()
    for kind in kinds:
        maker = {"curves": _curve, "model faces": _face, "models": _model, "plane": _plane,
                 "axis": _axis}.get(kind)  # fmt: skip
        try:
            found = maker(obj, sub, into, chain) if maker is not None else None
        except fc.FormError:
            raise
        except Exception as exc:
            log("Form: %s of %s is no %s: %s" % (sub, getattr(obj, "Label", "?"), kind, exc))
            found = None
        if found is not None:
            found.name = obj.Name
            found.sub = found.sub or sub
            return found
    return None


def _placed(shape, into):
    out = shape.copy()
    out.Placement = into.multiply(out.Placement)
    return out


def _label(obj, sub):
    from .move_ui import _ref_text

    return _ref_text(obj, sub).replace("_", " ")


def _ends(edge):
    first, last = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
    return (last, first) if edge.Orientation == "Reversed" else (first, last)


def _along(edge):
    """Places along an edge, the way it runs."""
    if edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment"):
        return [_row(p) for p in _ends(edge)]
    rows = [_row(p) for p in edge.discretize(Number=STEPS + 1)]
    start = np.array(_row(_ends(edge)[0]))
    if np.linalg.norm(np.array(rows[-1]) - start) < np.linalg.norm(np.array(rows[0]) - start):
        rows.reverse()
    return rows


def line_of(edges):
    """(places, numbers of the corners, closed) of edges joined end to end."""
    rows, joints = [], []
    for edge in edges:
        new = _along(edge)
        if rows:
            gap = [np.linalg.norm(np.subtract(rows[-1], new[i])) for i in (0, -1)]
            if len(joints) == 0 and min(gap) > 1e-6:  # (the first edge runs the wrong way round)
                rows.reverse()
                gap = [np.linalg.norm(np.subtract(rows[-1], new[i])) for i in (0, -1)]
            if gap[1] < gap[0]:
                new.reverse()
            joints.append(len(rows) - 1)
            new = new[1:]
        rows += new
    rows = np.array(rows)
    closed = len(rows) > 2 and np.linalg.norm(rows[0] - rows[-1]) < 1e-6
    if closed:
        rows = rows[:-1]
        if len(edges) > 1:
            joints.append(0)
    corners = []
    for j in joints:
        before, after = rows[j] - rows[j - 1], rows[(j + 1) % len(rows)] - rows[j]
        cos = before @ after / max(np.linalg.norm(before) * np.linalg.norm(after), 1e-300)
        if cos < np.cos(np.radians(1.0 + 360.0 / STEPS)):
            corners.append(j)
    return rows, sorted(corners), closed


def _curve(obj, sub, into, chain):
    import Part

    from . import curves, surface

    sketch = curves.is_sketch(obj)
    if not sub.startswith("Edge") and not (sketch and not sub):
        return None
    if sketch:
        every = [_placed(e, into) for e in surface.edges_of([(obj, "")])]
        rows = Part.sortEdges(every)
        if sub:
            mine = _placed(surface.element_of(obj, sub), into)
            middle = mine.valueAt((mine.FirstParameter + mine.LastParameter) / 2)
            here = Part.Vertex(middle)
            row = min(rows, key=lambda r: min(here.distToShape(e)[0] for e in r))
            edges = row if chain else [mine]
            if chain:  # (another curve of the same row is the same pick)
                sub = "Edge%d" % (1 + min(i for i, e in enumerate(every) if any(
                    _same(e, other) for other in row)))  # fmt: skip
        elif len(rows) == 1:
            edges, sub = rows[0], "Edge1"
        else:
            raise fc.FormError(tr("This sketch has several separate curves: click the one you mean."))
        place = into.multiply(obj.getGlobalPlacement())
        turn = place.Rotation
        frame = _frame(place.Base, turn.multVec(V(0, 0, 1)), turn.multVec(V(1, 0, 0)))
    else:
        edges, frame = [_placed(surface.element_of(obj, sub), into)], None
    points, corners, closed = line_of(edges)
    return ft.Outside("curves", Part.Wire(edges) if len(edges) > 1 else edges[0], _label(obj, ""),
                      points, corners, closed, frame, sub=sub)  # fmt: skip


def _same(a, b):
    if abs(a.Length - b.Length) > 1e-7 * max(a.Length, 1.0):
        return False
    middle = lambda e: e.valueAt((e.FirstParameter + e.LastParameter) / 2)  # noqa: E731
    return (middle(a) - middle(b)).Length < 1e-6


def _face(obj, sub, into, _chain):
    from . import surface

    if not sub.startswith("Face"):
        return None
    face = _placed(surface.element_of(obj, sub), into)
    flat = _plane(obj, sub, into, _chain) if face.Surface.TypeId == "Part::GeomPlane" else None
    return ft.Outside("model faces", face, _label(obj, sub), frame=flat.frame if flat else None)  # no-tr


def _model(obj, _sub, into, _chain):
    from . import bodies, mesh, surface

    if mesh.is_mesh(obj):
        shape = mesh.global_mesh(obj)
        shape.transform(into.toMatrix())
        return ft.Outside("models", shape, _label(obj, ""), sub="body")
    body = obj if bodies.is_body(obj) else bodies.body_of(obj)
    if body is None or body.Tip is None or obj.isDerivedFrom("Sketcher::SketchObject"):
        return None
    return ft.Outside("models", _placed(surface.whole_shape(body), into), _label(body, ""), sub="body")


def _plane(obj, sub, into, _chain):
    from . import surface

    try:
        origin, normal = surface.plane_of_ref(obj, sub)
    except surface.SurfaceError:
        return None
    x = None
    if obj.TypeId in surface.PLANE_TYPES:
        x = into.Rotation.multVec(obj.getGlobalPlacement().Rotation.multVec(V(1, 0, 0)))
    frame = _frame(into.multVec(origin), into.Rotation.multVec(normal), x)
    return ft.Outside("plane", None, _label(obj, sub), frame=frame)


def _axis(obj, sub, into, _chain):
    from . import surface

    try:
        origin, way = surface.axis_of_ref((obj, sub))[:2]
    except surface.SurfaceError:
        return None
    return ft.Outside("axis", None, _label(obj, sub),
                      frame=_frame(into.multVec(origin), into.Rotation.multVec(way)))  # fmt: skip


class Picker:
    """FreeCAD's picks for the dialog's active box; what was picked is drawn over the design."""

    def __init__(self, panel):
        import FreeCADGui as Gui

        from . import handles3d

        self.panel, self.gui = panel, Gui
        self.drawn = handles3d.Overlay(panel.session.view3d)
        self.planes = self.axes = self.made = None
        Gui.Selection.clearSelection()
        Gui.Selection.addObserver(self)
        self.show()

    def offer(self):
        """The origin's planes or axes to click while the active box waits for one."""
        need, panel = self.panel.need(), self.panel
        kinds = need.kinds if need is not None and not need.full(panel.boxes[need.name]) else ()
        if ("plane" in kinds) != (self.planes is not None):
            self._drop("planes")
            if "plane" in kinds:
                self.planes = self._offer_planes()
        if ("axis" in kinds) != (self.axes is not None):
            self._drop("axes")
            if "axis" in kinds:
                self.axes = self._offer_axes()

    def _drop(self, name):
        old = getattr(self, name)
        setattr(self, name, None)
        if old is not None:
            old.remove()

    def _body(self):
        from . import commands

        body = commands.find_body()
        if body is None:
            body = self.made = commands.ensure_body()
        return body

    def _offer_planes(self):
        from .compat import QtCore
        from .primitives_ui import design_plane_picker

        return design_plane_picker(self.panel.session.view3d, self._body(),
                                   lambda plane: QtCore.QTimer.singleShot(0, lambda: self.use(plane, "")))  # fmt: skip

    def _offer_axes(self):
        from .compat import QtCore
        from .pattern_ui import AxisPicker

        cage = self.panel.session.cage
        size = float(np.ptp(cage.points, axis=0).max()) if len(cage.points) else 50.0
        return AxisPicker(self.panel.session.view3d, self._body(),
                          lambda axis: QtCore.QTimer.singleShot(0, lambda: self.use(axis, "")),
                          size * 1.2)  # fmt: skip
    def addSelection(self, doc, obj, sub, _point):
        from .compat import QtCore

        QtCore.QTimer.singleShot(0, lambda: self._take(doc, obj, sub))

    def _take(self, doc, name, sub):
        panel = self.panel
        if panel is None or panel._closed or doc != panel.doc.Name:
            return
        try:
            from . import bodies, hole_common

            obj = panel.doc.getObject(name)
            if bodies.is_body(obj) and not sub and bodies.is_empty(obj):
                return  # (the empty body the origin's planes stand in was picked, by no hand)
            obj, short = hole_common.resolve(obj, sub)
            self.gui.Selection.clearSelection()
            self.use(obj, short)
        except Exception as exc:
            warn("Form, a pick in the design: %s" % exc)

    def use(self, obj, short):
        """This element for the active box."""
        panel = self.panel
        if panel is None or panel._closed:
            return
        try:
            need = panel.need()
            wanted = [k for k in need.kinds if k not in ft.OWN_KINDS] if need is not None else []
            if not wanted or obj is None:
                return
            chain = panel.values.get(need.chain, True) if isinstance(need.chain, str) else need.chain
            found = read(obj, short, wanted, panel.session.placement, chain)
            if found is None:
                panel._say("⚠ " + WORDS[" ".join(wanted)])
                return
            panel.picked({found.kind: [found]}, "set")
            self.show()
            self.offer()
        except fc.FormError as exc:
            panel._say("⚠ %s" % str(exc))
        except Exception as exc:
            warn("Form, a pick in the design: %s" % exc)

    def release(self):
        """Before OK's undo step closes: the empty body the planes were shown on goes again."""
        from . import bodies, commands, components

        self._drop("planes")
        self._drop("axes")
        made, self.made = self.made, None
        if made is not None and bodies.alive(made) and components.is_unused(made):
            commands._MADE_BODY.pop(made.Document.Name, None)
            bodies.remove_body(made)

    def show(self):
        from .form_view import PICK

        self.drawn.clear()
        stand = self.panel.session.placement
        for picks in self.panel.boxes.values():
            for one in picks["curves"]:
                rows = [stand.multVec(V(*map(float, p))) for p in one.points]
                self.drawn.polyline(rows + rows[:1] if one.closed else rows, PICK, 4.0)
            for one in picks["model faces"]:
                for edge in one.shape.Edges:
                    self.drawn.polyline([stand.multVec(p) for p in edge.discretize(24)], PICK, 3.0)

    def remove(self):
        self.panel = None
        try:
            self._drop("planes")
            self._drop("axes")
            self.gui.Selection.removeObserver(self)
            self.drawn.remove()
        except Exception as exc:
            warn("Form, picks in the design: %s" % exc)
