# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawing dimensions keep measuring the same edge of the part when it moves or changes
(bug hunt 2026-12-18; the matching itself: drawing_track_core.py).

Each reference of a TechDraw dimension ("Edge6" of a view) gets a source: the body and its
element ("Edge12") the view element shows, with where the body stood. After the view is
drawn again (a part driven, jointed, dragged or moved, an undo, a design edit, a file
opened), a reference that no longer shows its source goes to the view element that does.
The same for the anchors of Fission 180's own annotations (ordinate dimensions). Dimensions
of a view whose elements are not the bodies' own (an exploded view, a breakout's trimmed
copy, a section's cut faces) find no source and keep TechDraw's own behaviour.
Never lets an exception out of follow_page / follow_anchor (warn() and carry on)."""

import FreeCAD as App

from . import log, warn
from . import drawing_track_core as core

PROP = "Fission180Sources3D"


def _place(obj):
    p = obj.getGlobalPlacement()
    return [p.Base.x, p.Base.y, p.Base.z] + list(p.Rotation.Q)


def _global_shape(obj):
    """The object's shape where it is in the design (its components' placements too)."""
    shape = obj.Shape.copy()
    parent = obj.getGlobalPlacement().multiply(obj.Placement.inverse())
    shape.Placement = parent.multiply(obj.Shape.Placement)
    return shape


def _sources(view):
    from . import drawing

    return [o for o in drawing._view_sources(view) if hasattr(o, "Shape")]


def _xy(view, centre, point):
    q = view.projectPoint(point - centre)
    return (q.x, q.y)


def projected(view, sub, centre=None):
    """How the 3D vertex or edge `sub` (global) is seen in the view, as drawing.edge_info
    describes view elements; None when it is no single element there."""
    import Part

    centre = view.getGeometricCenter() if centre is None else centre
    if sub.ShapeType == "Vertex":
        return {"kind": "vertex", "point": _xy(view, centre, sub.Point)}
    if sub.ShapeType != "Edge":
        return None
    try:
        curve = sub.Curve
    except Exception:  # a degenerated edge (a pole): no curve
        return None
    if isinstance(curve, (Part.Line, Part.LineSegment)):
        a, b = sub.Vertexes[0].Point, sub.Vertexes[-1].Point
        return {"kind": "line", "p1": _xy(view, centre, a), "p2": _xy(view, centre, b)}
    if isinstance(curve, Part.Circle):
        d = view.Direction
        axis = curve.Axis
        if abs(abs(axis.dot(d)) - d.Length * axis.Length) > 1e-9:
            return None  # seen at a slant: an ellipse
        full = sub.isClosed()
        found = {
            "kind": "circle" if full else "arc",
            "center": _xy(view, centre, curve.Center),
            "radius": curve.Radius,
        }
        if not full:
            found["ends"] = [_xy(view, centre, v.Point) for v in (sub.Vertexes[0], sub.Vertexes[-1])]
        return found
    return None


def _elements_of(shape, kind):
    if kind == "vertex":
        return [("Vertex%d" % (i + 1), v) for i, v in enumerate(shape.Vertexes)]
    return [("Edge%d" % (i + 1), e) for i, e in enumerate(shape.Edges)]


def _seen(view, name):
    from . import drawing

    info = drawing.edge_info(view, name)
    if info is None or info.get("kind") not in ("line", "circle", "arc", "vertex"):
        return None
    if info["kind"] == "arc":
        try:
            edge = view.getEdgeBySelection(name)
            info["ends"] = [(v.Point.x, v.Point.y) for v in (edge.Vertexes[0], edge.Vertexes[-1])]
        except Exception:
            pass
    return info


def source_of(view, name):
    """The stored source (drawing_track_core.encode) of view element `name`, or ""."""
    info = _seen(view, name)
    if info is None:
        return ""
    centre = view.getGeometricCenter()
    for obj in _sources(view):
        try:
            shape = _global_shape(obj)
        except Exception:
            continue
        for element, sub in _elements_of(shape, info["kind"]):
            seen = projected(view, sub, centre)
            if seen is None or core.degenerate(seen) or not core.same(info, seen):
                continue
            size = sub.Length if sub.ShapeType == "Edge" else None
            flip = core.flipped(info, seen)
            return core.encode(obj.Name, element, seen["kind"], size, _place(obj), flip)
    return ""


def wanted(view, src):
    """How the source is seen in the view now, or None (its body is gone, or its element
    is no longer of its kind)."""
    obj = view.Document.getObject(src["body"])
    if obj is None or not hasattr(obj, "Shape"):
        return None
    try:
        sub = _global_shape(obj).getElement(src["element"])
    except Exception:
        return None
    seen = projected(view, sub)
    if seen is None or core.degenerate(seen):
        return None
    kinds = {"line": ("line",), "vertex": ("vertex",), "circle": ("circle",), "arc": ("arc",)}
    if seen["kind"] not in kinds.get(src.get("kind"), ()):
        return None
    return seen


def _flat(refs):
    out = []
    for obj, subs in refs:
        for sub in subs if isinstance(subs, (list, tuple)) else (subs,):
            out.append((obj, sub))
    return out


def _all_elements(view):
    from . import drawing_annot

    return drawing_annot.elements(view)


def _follow(view, name, src, elems):
    """(the element name the reference should have, the source stored now) for one
    reference with a source; elems: a one-item list caching the view's elements."""
    seen = wanted(view, src)
    if seen is None:  # the element is gone or another kind now: what the reference shows
        return name, (source_of(view, name) or core.encode(**_fields(src)))
    now = _seen(view, name)
    if core.same(now, seen):
        return name, _updated(view, src, now, seen)
    if not elems:
        elems.append(_all_elements(view))
    names = core.find(elems[0], seen)
    if not names:
        return name, core.encode(**_fields(src))  # not drawn yet: look again later
    return names[0], _updated(view, src, _seen(view, names[0]), seen)


def _fields(src):
    return {k: src.get(k) for k in ("body", "element", "kind", "size", "place", "flip")}


def _updated(view, src, now=None, seen=None):
    fields = _fields(src)
    obj = view.Document.getObject(src["body"])
    if obj is not None:
        fields["place"] = _place(obj)
    flip = core.flipped(now, seen)
    if flip is not None:
        fields["flip"] = flip
    return core.encode(**fields)


def record_dimension(dim):
    """Note the source of each reference of a dimension just made (its view is drawn)."""
    try:
        enable()
        flat = _flat(dim.References2D)
        sources = [source_of(view, name) for view, name in flat]
        if PROP not in dim.PropertiesList:
            dim.addProperty("App::PropertyStringList", PROP, "Fission 180", "What each reference measures")
            dim.setEditorMode(PROP, 2)
        setattr(dim, PROP, sources)
    except Exception as exc:
        warn("dimension %s: %s" % (getattr(dim, "Label", "?"), exc))


def follow_dimension(dim):
    """Put each reference of a dimension back on the element its source is seen as now.
    True when a reference moved."""
    flat = _flat(dim.References2D)
    if not flat:
        return False
    stored = list(getattr(dim, PROP, []) or [])
    if len(stored) != len(flat):
        stored = [""] * len(flat)
    new_flat, new_stored, cache = [], [], {}
    for (view, name), text in zip(flat, stored):
        src = core.decode(text)
        if src is None:
            new_flat.append((view, name))
            new_stored.append(source_of(view, name))  # an older dimension: from now on
            continue
        elems = cache.setdefault(view.Name, [])
        name2, text2 = _follow(view, name, src, elems)
        new_flat.append((view, name2))
        new_stored.append(text2)
    moved = new_flat != flat
    if new_stored != stored:
        if PROP not in dim.PropertiesList:
            dim.addProperty("App::PropertyStringList", PROP, "Fission 180", "What each reference measures")
            dim.setEditorMode(PROP, 2)
        setattr(dim, PROP, new_stored)
    if moved:
        dim.References2D = [(view, name) for view, name in new_flat]
        dim.recompute()
        log(
            "dimension %s follows its part: %s"
            % (dim.Label, ", ".join(n for _v, n in new_flat))
        )
    return moved


def follow_page(page):
    """follow_dimension for every dimension of a drawing sheet. True when one moved."""
    from . import drawing

    doc = getattr(page, "Document", None)
    if doc is None or getattr(doc, "Transacting", False) or getattr(doc, "Restoring", False):
        return False
    enable()
    changed = False
    for obj in list(getattr(page, "Views", [])):
        if obj.TypeId != drawing.DIMENSION:
            continue
        try:
            refs = obj.References2D
            if not refs or not all(drawing.has_geometry(v) for v, _s in refs):
                continue
            changed |= follow_dimension(obj)
        except Exception as exc:
            warn("dimension %s: %s" % (getattr(obj, "Label", "?"), exc))
    return changed


def follow_anchor(view, anchor, elems):
    """An annotation's anchor (drawing_annot.make_anchor) on its source: the anchor with
    its source noted or moved to where the source is seen now, or None (nothing to do:
    drawing_annot's own likeness search then decides)."""
    try:
        name = anchor.get("ref")
        if not name or anchor.get("kind") == "point":
            return None
        src = core.decode(anchor.get("src") or "")
        if src is None:
            text = source_of(view, name)
            if not text:
                return None
            new = dict(anchor)
            new["src"] = text
            return new
        seen = wanted(view, src)
        if seen is None:
            return None
        if core.same(_seen(view, name), seen):
            return None
        names = core.find(elems, seen)
        if not names:
            return None
        from . import drawing_annot

        info = dict(elems)[names[0]]
        new = dict(anchor)
        new["ref"] = names[0]
        new["sig"] = drawing_annot._sig(info)
        point = drawing_annot.anchor_point(new)
        if point is not None:
            new["local"] = list(point)
        new["src"] = _updated(view, src)
        return new
    except Exception as exc:
        warn("drawing anchor: %s" % exc)
        return None


def _canonical(seen):
    """TechDraw's saved form of a view element seen as `seen` (unscaled, y down)."""
    import Part

    def v(p):
        return App.Vector(p[0], -p[1], 0)

    kind = seen["kind"]
    if kind == "vertex":
        return Part.Vertex(v(seen["point"]))
    if kind == "line":
        if seen.get("flip"):
            return Part.makeLine(v(seen["p2"]), v(seen["p1"]))
        return Part.makeLine(v(seen["p1"]), v(seen["p2"]))
    if kind == "circle":
        return Part.makeCircle(seen["radius"], v(seen["center"]))
    if kind == "arc" and seen.get("ends"):
        import math

        c = seen["center"]
        a0, a1 = [math.degrees(math.atan2(-(e[1] - c[1]), e[0] - c[0])) for e in seen["ends"]]
        return Part.makeCircle(seen["radius"], v(c), App.Vector(0, 0, 1), a0, a1)
    return None


def prepare_views(views):
    """Before `views` are drawn again because a part moved: each dimension on them that
    knows its sources is told where those will be drawn (its SavedGeometry, without making
    it recompute), so TechDraw's own exact-match correction puts the reference there while
    it redraws: the dimension never computes with an edge of another kind (TechDraw then
    logged "2d reference is a Line"). follow_page afterwards checks it. Never raises."""
    names = {v.Name for v in views}
    for view in views:
        try:
            page = view.findParentPage()
        except Exception:
            page = None
        if page is None or getattr(view, "Rotation", 0) not in (0, 0.0):
            continue
        for dim in list(getattr(page, "Views", [])):
            try:
                if dim.TypeId != "TechDraw::DrawViewDimension" or PROP not in dim.PropertiesList:
                    continue
                flat = _flat(dim.References2D)
                if not flat or not all(v.Name in names for v, _n in flat):
                    continue
                stored = list(getattr(dim, PROP))
                if len(stored) != len(flat):
                    continue
                shapes = []
                for (v, _name), text in zip(flat, stored):
                    src = core.decode(text)
                    seen = wanted(v, src) if src is not None else None
                    if seen is not None and src.get("flip") is not None:
                        seen["flip"] = src["flip"]
                    shape = _canonical(seen) if seen is not None else None
                    if shape is None:
                        break
                    shapes.append(shape)
                else:
                    dim.setPropertyStatus("SavedGeometry", "NoRecompute")
                    dim.SavedGeometry = shapes
            except Exception as exc:
                warn("dimension %s: %s" % (getattr(dim, "Label", "?"), exc))


# -- Undo / Redo ------------------------------------------------------------------------------
# An Undo / Redo of a move puts back references meant for the drawing to come (TechDraw's
# own correction while a part was driven was recorded in that step), and FreeCAD then
# recomputes the dimensions before TechDraw has drawn the view again: TechDraw reported
# "2d reference is a Line" once (bug hunt 2026-12-18). So the references a tracked dimension
# had just before the Undo / Redo (right on the drawing still shown) are put back when it
# ends, and TechDraw is told where the sources will be drawn (prepare_views); its redraw
# then re-attaches them, and follow_page checks after.
_BEFORE = {}  # (document, dimension) -> [(view name, element)] before the Undo / Redo


class _UndoObserver:
    def slotBeforeChangeObject(self, obj, prop):
        try:
            if prop != "References2D" or obj.TypeId != "TechDraw::DrawViewDimension":
                return
            doc = obj.Document
            if not getattr(doc, "Transacting", False) or PROP not in obj.PropertiesList:
                return
            key = (doc.Name, obj.Name)
            if key not in _BEFORE:
                _BEFORE[key] = [(v.Name, n) for v, n in _flat(obj.References2D)]
        except Exception:
            pass

    def slotUndoDocument(self, doc):
        self._ended(doc)

    def slotRedoDocument(self, doc):
        self._ended(doc)

    # A step taken back (Esc, a refused edit) sets Transacting too, but ends with neither
    # Undo's signal nor Redo's: its notes waited for the next Undo of anything, which then
    # gave the dimension the edge of the change taken back (hunt 2026-12-21).
    def slotAbortTransaction(self, doc):
        self._forget(doc)

    def slotDeletedDocument(self, doc):
        self._forget(doc)

    def _forget(self, doc):
        try:
            for key in [k for k in _BEFORE if k[0] == doc.Name]:
                _BEFORE.pop(key, None)
        except Exception:
            pass

    def _ended(self, doc):
        try:
            put_back(doc)
        except Exception as exc:
            warn("dimensions after Undo / Redo: %s" % exc)


def put_back(doc):
    """After an Undo / Redo: the references noted before it, then prepare_views."""
    keys = [k for k in _BEFORE if k[0] == doc.Name]
    views = {}
    for key in keys:
        refs = _BEFORE.pop(key)
        dim = doc.getObject(key[1])
        if dim is None or not refs:
            continue
        pairs = []
        for view_name, element in refs:
            view = doc.getObject(view_name)
            if view is None:
                break
            pairs.append((view, element))
            views[view.Name] = view
        else:
            if [(v.Name, n) for v, n in _flat(dim.References2D)] != refs:
                dim.References2D = pairs
    if views:
        prepare_views(list(views.values()))


_OBSERVER = {"undo": None}


def enable():
    """Watch Undo / Redo for the tracked dimensions (once)."""
    if _OBSERVER["undo"] is not None:
        return
    try:
        observer = _UndoObserver()
        App.addDocumentObserver(observer)
        _OBSERVER["undo"] = observer
    except Exception as exc:
        warn("dimensions: cannot watch Undo / Redo: %s" % exc)
