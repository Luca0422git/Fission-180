# SPDX-License-Identifier: LGPL-2.1-or-later
"""Curves an open sketch keeps beside it, picked one by one: its included curves (Include 3D
Geometry, sketch_include3d.py), its Project to Surface and Isoparametric curves
(sketch_surface_curves.py) and its 3D curves (3D Sketch, sketch3d.py).

Fusion: a click on one curve of a sketch selects it (Ctrl toggles, Shift adds), Delete deletes
that curve only, and right-click > Break Link turns included (linked) curves into the sketch's
own. FreeCAD's open sketch selects nothing but its own curves (a click on another object is a
click on empty space: it clears the selection), so these curves could only go all at once,
with their row in the browser. Here a click on one of them is taken before FreeCAD sees it
(when nothing of the sketch itself is under the pointer) and selects it through
Gui.Selection, where Delete (sketch_mode.delete_in_sketch) and Break Link (the sketch's
marking menu, Fission180_SketchBreakLink) find it. A right-click on an unselected one selects
it first, as Fusion's right-click does. With 3D Sketch on, 3D lines, splines and points are
picked by sketch3d_ui.Layer instead (its highlight; Delete takes the key there).

Picks are worked out on the screen (the curves' points drawn into pixels): the part's own
edge lies exactly under an included curve and FreeCAD's picking gives that edge first.
Only while no tool runs. Never lets an exception out (warn() and carry on)."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from . import log, warn
from . import transactions
from .compat import QtCore
from .i18n import tr

CLICK_PIXELS = 4  # a press and release further apart were a drag, not a click
SAMPLES = 24  # points along a curve to measure the pointer's distance to it


def _tuple(v):
    return (float(v.x), float(v.y), float(v.z))


def _segment_distance(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    den = dx * dx + dy * dy
    if den <= 1e-12:
        return math.hypot(p[0] - ax, p[1] - ay)
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / den))
    return math.hypot(p[0] - (ax + t * dx), p[1] - (ay + t * dy))


# -- what can be picked ----------------------------------------------------------------------
def _shown(obj):
    """Drawn now (Show Projected Geometries off hides projected curves: nothing to click)."""
    try:
        return obj.ViewObject is None or bool(obj.ViewObject.Visibility)
    except Exception:
        return False


def candidates(sketch, layer_on=False):
    """[(object, element name, kind, global points)] of the curves the sketch keeps beside
    it: kind "edge" (points along it) or "point" (one point). Included curves and corners
    (sketch_include3d), Project to Surface's and Isoparametric curves
    (sketch_surface_curves), 3D curves and 3D points that stand alone (sketch3d). With 3D
    Sketch on (layer_on), 3D lines, splines and points are left to sketch3d_ui.Layer (its
    own pick and Delete): only arcs and circles of the 3D curves are offered here. Curves
    not drawn now (Show Projected Geometries off) are not offered."""
    from . import sketch3d, sketch_companions, sketch_include3d, sketch_surface_curves

    out = []
    inc = sketch_include3d.curves_of(sketch)
    if inc is not None and _shown(inc):
        try:
            built = sketch_include3d._built_pieces(inc)
            for k in sorted(built):
                for j, piece in enumerate(built[k]):
                    name = sketch_include3d.name_of(inc, k, j)
                    if name is None:
                        continue
                    out.append((inc, name) + _points_of(piece))
        except Exception as exc:
            warn("sketch curves: %s" % exc)
    for obj in sketch_companions.companions(sketch, "ProjectedCurves"):
        if not sketch_surface_curves.is_surface_curves(obj) or not _shown(obj):
            continue
        try:
            for i, piece in enumerate(sketch_surface_curves.curves(obj)):
                name = sketch_surface_curves.name_of(obj, i)
                if name is not None:
                    out.append((obj, name) + _points_of(piece))
        except Exception as exc:
            warn("sketch curves: %s" % exc)
    cur = sketch3d.curves_of(sketch)
    if cur is not None:
        try:
            place = sketch.getGlobalPlacement()
            for n, (edge, owner) in enumerate(sketch3d.built(cur, sketch, place), start=1):
                if layer_on and owner[0] in ("line", "spline"):
                    continue
                out.append((cur, "Edge%d" % n) + _points_of(edge))
            for vertex, owner in [] if layer_on else sketch3d.lone_points(cur, sketch, place):
                name = lone_name(cur, sketch, owner[1])
                if name is not None:
                    out.append((cur, name) + _points_of(vertex))
        except Exception as exc:
            warn("sketch curves: %s" % exc)
    return out


def _points_of(shape):
    if shape.ShapeType == "Vertex":
        return ("point", [_tuple(shape.Point)])
    try:
        return ("edge", [_tuple(p) for p in shape.discretize(Number=SAMPLES)])
    except Exception:
        return ("edge", [_tuple(v.Point) for v in shape.Vertexes])


def lone_name(obj, sketch, number):
    """ "VertexN" of the 3D point that stands alone `number` (sketch3d.LONE) in the 3D curves'
    shape, or None."""
    from . import sketch3d

    try:
        edges = len(sketch3d.built(obj, sketch))
        subs = obj.Shape.SubShapes
        target = subs[edges + number]
        for i, v in enumerate(obj.Shape.Vertexes, start=1):
            if v.isSame(target):
                return "Vertex%d" % i
    except Exception:
        pass
    return None


class _Screen:
    def __init__(self, session):
        self.view = session.view
        self.gl = session.gl
        self.ratio = self.gl.devicePixelRatioF() or 1.0

    def __call__(self, p):
        x, y = self.view.getPointOnViewport(App.Vector(*p))
        return (x / self.ratio, self.gl.height() - y / self.ratio)


def pick(session, pos):
    """(object, element name) of the kept curve under widget pixel `pos`, or None: a point
    within the pick radius first, else the nearest curve within it."""
    from . import sketch_draw

    reach = sketch_draw.pick_pixels()
    screen = _Screen(session)
    at = (pos.x(), pos.y())
    best_point = best_edge = None
    layer_on = False
    try:
        from . import sketch3d_ui

        found = sketch3d_ui.layer(session, create=False)
        layer_on = bool(found is not None and found.on)
    except Exception:
        pass
    for obj, name, kind, points in candidates(session.sketch, layer_on):
        pixels = [screen(p) for p in points]
        if kind == "point":
            d = math.hypot(pixels[0][0] - at[0], pixels[0][1] - at[1])
            if d <= reach and (best_point is None or d < best_point[0]):
                best_point = (d, obj, name)
            continue
        d = min(
            (_segment_distance(at, pixels[i], pixels[i + 1]) for i in range(len(pixels) - 1)),
            default=None,
        )
        if d is not None and d <= reach and (best_edge is None or d < best_edge[0]):
            best_edge = (d, obj, name)
    best = best_point or best_edge
    return (best[1], best[2]) if best is not None else None


def box(session, start, end, plan):
    """The kept curves (3D ones too, with 3D Sketch on as well) the box dragged from widget pixel
    `start` to `end` takes: left to right those fully inside, right to left those it touches.
    plan (sketch_select_core.box_plan): "toggle" lets go of the ones selected, else added. The
    box took the sketch's own curves only, so select everything and Delete left the 3D lines."""
    from . import sketch_mirror_core

    screen = _Screen(session)
    found = candidates(session.sketch)
    lines = {i: [screen(p) for p in points] for i, (_o, _n, _k, points) in enumerate(found)}
    taken = sketch_mirror_core.boxed(lines, (start.x(), start.y()), (end.x(), end.y()))
    held = selected(session.doc) if plan == "toggle" else []
    for i in taken:
        obj, name = found[i][:2]
        select(obj, name, (obj, name) not in held)
    return len(taken)


# -- the selection ---------------------------------------------------------------------------
def _path(obj):
    """(top object, sub path) to select `obj` by: through the components it is in."""
    sub = obj.Name + "."
    top = obj
    try:
        parent = obj.getParentGeoFeatureGroup()
        while parent is not None:
            sub = parent.Name + "." + sub
            top = parent
            parent = parent.getParentGeoFeatureGroup()
    except Exception:
        pass
    if top is obj:
        return obj, ""
    return top, sub[len(top.Name) + 1 :]


def is_selected(obj, name):
    return (obj, name) in selected(obj.Document)


def select(obj, name, add=True):
    top, path = _path(obj)
    if add:
        Gui.Selection.addSelection(obj.Document.Name, top.Name, path + name)
    else:
        Gui.Selection.removeSelection(obj.Document.Name, top.Name, path + name)


def selected(doc=None):
    """[(object, element name)] selected of the curves kept beside sketches (included
    curves and 3D curves)."""
    from . import sketch_companions

    out = []
    try:
        for sel in Gui.Selection.getSelectionEx():
            obj = sel.Object
            if doc is not None and obj.Document is not doc:
                continue
            if not sketch_companions.is_companion(obj):
                continue
            for sub in sel.SubElementNames:
                name = sub.rsplit(".", 1)[-1]
                if name and (obj, name) not in out:
                    out.append((obj, name))
    except Exception:
        pass
    return out


def selected_of(sketch):
    """[(object, element name)] selected of the curves `sketch` keeps beside it."""
    from . import sketch_companions

    return [(o, n) for o, n in selected(sketch.Document) if sketch_companions.owner(o) is sketch]


def included_picks(sketch):
    """{Included Curves object: {(link number, piece number)}} selected in `sketch`."""
    from . import sketch_include3d

    out = {}
    for obj, name in selected_of(sketch):
        if not sketch_include3d.is_included(obj):
            continue
        found = sketch_include3d.piece_of(obj, name)
        if found is not None:
            out.setdefault(obj, set()).add(found)
    return out


def surface_picks(sketch):
    """{Project to Surface / Isoparametric curves object: [curve numbers]} selected in
    `sketch`."""
    from . import sketch_surface_curves

    out = {}
    for obj, name in selected_of(sketch):
        if not sketch_surface_curves.is_surface_curves(obj):
            continue
        found = sketch_surface_curves.index_of(obj, name)
        if found is not None:
            out.setdefault(obj, []).append(found)
    return out


def drop_from_selection(items):
    for obj, name in items:
        try:
            select(obj, name, add=False)
        except Exception:
            pass


# -- Delete and Break Link -------------------------------------------------------------------
def delete_selected(sketch):
    """Delete the selected kept curves of `sketch` (one undo step). Returns (how many went,
    something else is still selected)."""
    from . import sketch3d, sketch_include3d, sketch_surface_curves

    items = selected_of(sketch)
    if not items:
        return 0, True
    doc = sketch.Document
    gone = 0
    doc.openTransaction(tr("Delete Sketch Curves"))
    try:
        for obj, picks in included_picks(sketch).items():
            gone += sketch_include3d.remove_pieces(sketch, obj, picks)
        for obj, indexes in surface_picks(sketch).items():
            gone += sketch_surface_curves.remove(sketch, obj, indexes)
        cur = sketch3d.curves_of(sketch)
        owners = []
        if cur is not None:
            for obj, name in items:
                if obj is not cur:
                    continue
                owner = _curve_owner(cur, sketch, name)
                if owner is not None:
                    owners.append(owner)
        if owners:
            gone += sketch3d.remove_curves(cur, owners)
    except Exception:
        transactions.close(doc, abort=True)
        raise
    if gone:
        transactions.close(doc)
    else:
        transactions.close(doc, abort=True)
    drop_from_selection(items)
    others = bool(Gui.Selection.getSelectionEx())
    log("sketch: %d kept curve(s) deleted" % gone)
    return gone, others


def _curve_owner(obj, sketch, name):
    """(kind, number) of 3D curve element `name` ("EdgeN"; "VertexN" of a point that stands
    alone), or None."""
    from . import sketch3d

    if name.startswith("Edge"):
        try:
            return sketch3d.owner_of_edge(obj, sketch, int(name[4:]))
        except ValueError:
            return None
    if name.startswith("Vertex"):
        for _vertex, owner in sketch3d.lone_points(obj, sketch):
            if lone_name(obj, sketch, owner[1]) == name:
                return owner
    return None


def projected_picks(sketch):
    """Places in the projected list of the selected projected (purple) curves of `sketch`
    (FreeCAD's external geometry: Project's, Include 3D Geometry's in the sketch plane)."""
    from . import sketch_external, sketch_select

    found = []
    for name in sketch_select.selected_names(sketch):
        index = sketch_external.external_index(name)
        if index is not None:
            found.append(index)
    return found


def can_break(sketch):
    """Something Break Link works on is selected in `sketch`."""
    return bool(included_picks(sketch) or surface_picks(sketch) or projected_picks(sketch))


def break_selected(sketch):
    """Break Link on the selected included curves, Project to Surface / Isoparametric curves
    and projected curves of `sketch` (one undo step "Break Link"): included and surface ones
    become the sketch's own 3D curves, projected ones its own curves
    (sketch_external.take_curves). Returns how many curves became the sketch's own."""
    from . import sketch_external, sketch_include3d, sketch_surface_curves

    picks = included_picks(sketch)
    surface = surface_picks(sketch)
    flat = projected_picks(sketch)
    if not picks and not surface and not flat:
        return 0
    doc = sketch.Document
    made = 0
    doc.openTransaction(tr("Break Link"))
    try:
        for obj, chosen in picks.items():
            made += sketch_include3d.break_links(sketch, obj, chosen)
        for obj, indexes in surface.items():
            made += sketch_surface_curves.break_links(sketch, obj, indexes)
        if flat:
            _gone, own = sketch_external.take_curves(sketch, flat, keep_as_own=True)
            made += len(own)
    except Exception:
        transactions.close(doc, abort=True)
        raise
    if made:
        transactions.close(doc)
    else:
        transactions.close(doc, abort=True)
    Gui.Selection.clearSelection()
    return made


# -- the clicks ------------------------------------------------------------------------------
class CurvePicks(QtCore.QObject):
    """A click on a kept curve of the open sketch selects it (Fusion's rule: plain replaces,
    Ctrl toggles, Shift adds); a right-click on one selects it before the menu opens."""

    def __init__(self, session):
        super().__init__()
        self.session = session
        self.gl = session.gl
        self.press = None  # (pos, (object, name), modifiers) of a press taken here
        self.last = None  # what the last click selected (the tests)
        if self.gl is not None:
            self.gl.installEventFilter(self)  # after the session's: asked first

    def remove(self):
        try:
            if self.gl is not None:
                self.gl.removeEventFilter(self)
        except Exception:
            pass

    def _idle(self):
        session = self.session
        if session.closed or session.editor is not None:
            return False
        tool = getattr(session, "tool", None)
        if tool is not None and getattr(tool, "active", False):
            return False
        try:
            if session.tool_running():
                return False
            from . import sketch_tools_ui

            if sketch_tools_ui.watched_tool() is not None:
                return False
        except Exception:
            return False
        return True

    def _on_sketch(self):
        """FreeCAD has something of the sketch under the pointer (its curves come first)."""
        try:
            pre = Gui.Selection.getPreselection()
            return bool(getattr(pre, "ObjectName", ""))
        except Exception:
            return False

    def _on_3d_point(self, pos):
        """A 3D point of the sketch is under the pointer with 3D Sketch on: its triad first."""
        try:
            from . import sketch3d_ui

            found = sketch3d_ui.layer(self.session, create=False)
            return found is not None and found.on and found.point_at(pos) is not None
        except Exception:
            return False

    def _found(self, pos):
        if not self._idle() or self._on_sketch() or self._on_3d_point(pos):
            return None
        return pick(self.session, pos)

    def eventFilter(self, obj, event):
        try:
            if obj is not self.gl:
                return False
            kind = event.type()
            presses = (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick)
            if kind in presses and event.button() == QtCore.Qt.RightButton:
                found = self._found(event.position().toPoint())
                if found is not None and not is_selected(*found):
                    Gui.Selection.clearSelection()
                    select(*found)
                elif found is None:
                    self._right_on_projected()
                return False  # (the sketch opens its menu)
            if kind in presses and event.button() == QtCore.Qt.LeftButton:
                pos = event.position().toPoint()
                found = self._found(pos)
                if found is None:
                    self.press = None
                    return False
                self.press = (pos, found, event.modifiers())
                return True
            if kind == QtCore.QEvent.MouseButtonRelease and event.button() == QtCore.Qt.LeftButton:
                press, self.press = self.press, None
                if press is None:
                    return False
                pos, found, mods = press
                if (event.position().toPoint() - pos).manhattanLength() <= CLICK_PIXELS:
                    self._clicked(found, mods)
                return True
        except Exception as exc:
            warn("sketch curves: %s" % exc)
        return False

    def _right_on_projected(self):
        """A right-click on a projected (purple) curve that is not selected selects it, as
        Fusion's right-click does (the menu then offers Break Link for it)."""
        if not self._idle():
            return
        try:
            # names only: the object of a preselection left by a step since deleted cannot
            # be read ("Object already deleted": a right-click must not report that)
            pre = Gui.Selection.getPreselection()
            owner = str(pre.ObjectName or "")
            subs = list(pre.SubElementNames or [])
        except Exception:
            return
        try:
            sketch = self.session.sketch
            path = str(subs[0]) if subs else ""
            name = path.rsplit(".", 1)[-1]
            # (FreeCAD names a sketch element through the body it is edited in: "Sketch.X")
            mine = owner == sketch.Name or (sketch.Name + ".") in path
            if not mine or not name.startswith("ExternalEdge"):
                return
            from . import sketch_select

            if name in sketch_select.selected_names(sketch):
                return
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(sketch.Document.Name, sketch.Name, name)
        except Exception as exc:
            warn("sketch curves: %s" % exc)

    def _clicked(self, found, mods):
        obj, name = found
        ctrl = bool(mods & QtCore.Qt.ControlModifier)
        shift = bool(mods & QtCore.Qt.ShiftModifier)
        if ctrl:
            select(obj, name, add=not is_selected(obj, name))
        elif shift:
            select(obj, name)
        else:
            Gui.Selection.clearSelection()
            select(obj, name)
        self.last = (obj.Name, name, "toggle" if ctrl else "add" if shift else "replace")
        log("sketch: %s %s of %s" % ("toggled" if ctrl else "selected", name, obj.Label))
