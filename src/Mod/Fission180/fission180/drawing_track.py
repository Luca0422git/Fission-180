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

from . import kept_shape, log, shape_read, warn
from . import drawing_track_core as core

PROP = "Fission180Sources3D"


def _place(obj):
    p = obj.getGlobalPlacement()
    return [p.Base.x, p.Base.y, p.Base.z] + list(p.Rotation.Q)


KEPT = 6  # shapes, and views, whose worked out facts are kept (a sheet of 150 dimensions asks
# 150 times for the same part: copied and counted each time, a look at it took a minute)
_PLACED_SHAPES = []  # [(a part's shape, its place, the shape there)], the last few


def _global_shape(obj):
    """The object's shape where it is in the design (its components' placements too); the same
    one while the part and its place are."""
    import Part

    now, place = obj.Shape, _place(obj)
    for kept, where, placed in _PLACED_SHAPES:
        if where == place and kept.isSame(now):
            return placed
    placed = Part.Shape(now)
    parent = obj.getGlobalPlacement().multiply(obj.Placement.inverse())
    placed.Placement = parent.multiply(now.Placement)
    _PLACED_SHAPES.append((now, place, placed))
    del _PLACED_SHAPES[:-KEPT]
    return placed


def _sources(view):
    from . import drawing

    return [o for o in drawing._view_sources(view) if hasattr(o, "Shape")]


_CENTRES = {}  # (document, view) -> ([(a part's shape, its place)], the view's way, its centre)


def _centre(view):
    """The model point in the middle of the view (drawing.centre_of), kept while its parts and
    its way of looking are the same. (TechDraw's getGeometricCenter measures the 3D window's
    mesh: on a part with a round outline it was off by the mesh's sag, no edge of the view was
    found on the part, and its dimensions followed nothing.)"""
    from . import drawing

    parts = [(o.Shape, _place(o)) for o in _sources(view)]
    way = [view.Direction, view.XDirection]
    key = (view.Document.Name, view.Name)
    old = _CENTRES.get(key)
    if old is not None and old[1] == way and len(old[0]) == len(parts):
        if all(a.isSame(b) and p == q for (a, p), (b, q) in zip(old[0], parts)):
            return old[2]
    centre = App.Vector(*drawing.centre_of(view))
    if view.TypeId not in (drawing.SECTION, drawing.COMPLEX):  # (a section's also changes with its cut)
        _CENTRES[key] = (parts, way, centre)
    return centre


def _xy(view, centre, point):
    q = view.projectPoint(point - centre)
    return (q.x, q.y)


def projected(view, sub, centre=None):
    """How the 3D vertex or edge `sub` (global) is seen in the view, as drawing.edge_info
    describes view elements; None when it is no single element there."""
    import Part

    centre = _centre(view) if centre is None else centre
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
        if abs(axis.dot(d)) < 1e-9 * d.Length * axis.Length:
            return _from_the_side(view, centre, sub)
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


def _from_the_side(view, centre, edge):
    """A circle or an arc seen from the side: the line it is in the view (drawing.edge_info
    says the same of it)."""
    curve = edge.Curve
    way = curve.Axis.cross(view.Direction)
    way.normalize()
    spots = [curve.Center + way * curve.Radius * s for s in (-1.0, 1.0)]
    if not edge.isClosed():
        import Part

        on = [p for p in spots if edge.distToShape(Part.Vertex(p))[0] < 1e-6]
        spots = on + [v.Point for v in edge.Vertexes]
    spots.sort(key=lambda p: (p - curve.Center).dot(way))
    return {
        "kind": "line",
        "p1": _xy(view, centre, spots[0]),
        "p2": _xy(view, centre, spots[-1]),
    }


def _seen(view, name):
    from . import drawing

    info = drawing.edge_info(view, name)
    if info is None or info.get("kind") not in ("line", "circle", "arc", "vertex"):
        return None
    if info["kind"] == "arc":
        try:
            edge = drawing.view_edge(view, name)
            info["ends"] = [(v.Point.x, v.Point.y) for v in (edge.Vertexes[0], edge.Vertexes[-1])]
        except Exception:
            pass
    return info


def _reaches(shape):
    """Boxes (low and high corner) round every edge and every corner of a part, in its own coordinates: never too small
    (an edge's own box is that of its points on the screen; a round one goes past them by less than 0.3 of its size)."""
    import numpy

    box_of, curve_of = shape_read.of("BoundBox"), shape_read.of("Curve", "Edge")
    boxes = []
    for edge in shape.Edges:
        box = box_of(edge)
        try:
            straight = type(curve_of(edge)).__name__ in ("Line", "LineSegment")
        except Exception:  # (a pole)
            straight = True
        more = 1e-6 if straight else 1e-3 + 0.3 * box.DiagonalLength
        boxes.append((box.XMin - more, box.YMin - more, box.ZMin - more, box.XMax + more, box.YMax + more, box.ZMax + more))
    corners = [(*p, *p) for p in (tuple(v.Point) for v in shape.Vertexes)]
    return {
        "edge": numpy.array(boxes).reshape(-1, 6),
        "vertex": numpy.array(corners).reshape(-1, 6),
    }


_REACHES = kept_shape.Kept(_reaches)


def _spots(info):
    """Points of the view a thing described so goes through (none: it may be anywhere)."""
    kind = info["kind"]
    if kind == "vertex":
        return [info["point"]]
    if kind == "line":
        return [info["p1"], info["p2"]]
    if kind == "circle":
        (x, y), r = info["center"], info["radius"]
        return [(x - r, y), (x + r, y), (x, y - r), (x, y + r)]
    return list(info.get("ends") or [])


def _may_be(view, obj, info, centre):
    """The numbers of the edges (of the corners) of a part that a line (a corner) of the view may be, by their boxes: all
    others lie elsewhere in the view. (Each edge of each part of a big design was projected for one line, 2 s.)"""
    import numpy

    from . import drawing_box

    part = drawing_box._PARTS.of(obj)
    spots = numpy.array(_spots(info)).reshape(-1, 2)
    if part is None:
        return []
    kind = "vertex" if info["kind"] == "vertex" else "edge"
    if not len(spots) or getattr(view, "Perspective", False):
        return range(len(_REACHES.of(obj)[kind]))
    m = kept_shape.place(obj).toMatrix().A
    turn, move = numpy.array([m[0:3], m[4:7], m[8:11]]), numpy.array([m[3], m[7], m[11]]) - numpy.array(tuple(centre))
    # (projectPoint is a linear map: what it does to the three axes says it all)
    flat = numpy.array([_xy(view, App.Vector(), App.Vector(*axis)) for axis in numpy.eye(3)]).T
    onto = flat @ turn

    def round_them(boxes):
        middle = (boxes[:, :3] + boxes[:, 3:]) / 2.0 @ onto.T + flat @ move
        reach = (boxes[:, 3:] - boxes[:, :3]) / 2.0 @ abs(onto).T + 2.0 * core.TOL
        inside = (middle - reach <= spots.min(0)) & (middle + reach >= spots.max(0))
        return numpy.flatnonzero(inside.all(1)).tolist()

    box = part["loose"]
    if not round_them(numpy.array([(box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)])):
        return []
    return round_them(_REACHES.of(obj)[kind])


def source_of(view, name):
    """The stored source (drawing_track_core.encode) of view element `name`, or ""."""
    info = _seen(view, name)
    if info is None or view.TypeId == "TechDraw::DrawBrokenView":
        return ""  # (a broken view's points are not where the part has them)
    centre = _centre(view)
    kind = "Vertex" if info["kind"] == "vertex" else "Edge"
    for obj in _sources(view):
        try:
            numbers = _may_be(view, obj, info, centre)
            if not numbers:
                continue
            shape = _global_shape(obj)
            subs = shape.Vertexes if kind == "Vertex" else shape.Edges
        except Exception:
            continue
        for number in numbers:
            element, sub = "%s%d" % (kind, number + 1), subs[number]
            seen = projected(view, sub, centre)
            if seen is None or core.degenerate(seen) or not core.same(info, seen):
                continue
            size = sub.Length if sub.ShapeType == "Edge" else None
            flip = core.flipped(info, seen)
            return core.encode(
                obj.Name, element, seen["kind"], size, _place(obj), flip, **identify(obj, element)
            )
    return ""


# -- the same element of the part, whatever number it has now ---------------------------------
_OWN = []  # [(a part's shape, the same where it was modelled)], the last few


def _own_shape(obj):
    """The object's shape where it was modelled (moving the part changes nothing in it); the
    same one while the part is (what refind works out about it is then kept)."""
    import Part

    now = obj.Shape
    for kept, own in _OWN:
        if kept.isSame(now):
            return own
    own = Part.Shape(now)  # (obj.Shape itself cannot be changed)
    own.Placement = App.Placement()
    _OWN.append((now, own))
    del _OWN[:-KEPT]
    return own


def _geo(sub):
    """Where an edge or vertex is, as numbers (its ends and middle; a circle's centre)."""
    if sub.ShapeType == "Vertex":
        points = [sub.Point]
    else:
        ends = sorted((v.Point.x, v.Point.y, v.Point.z) for v in (sub.Vertexes[0], sub.Vertexes[-1]))
        points = [App.Vector(*p) for p in ends]
        points.append(sub.valueAt((sub.FirstParameter + sub.LastParameter) / 2.0))
    return [round(c, 7) for p in points for c in (p.x, p.y, p.z)]


_COUNTS = []  # [(a shape of _own_shape, its count)]


def _count(shape):
    """How many faces, edges and vertices a part (_own_shape) has."""
    for kept, count in _COUNTS:
        if kept is shape:
            return count
    count = [len(shape.Faces), len(shape.Edges), len(shape.Vertexes)]
    _COUNTS.append((shape, count))
    del _COUNTS[:-KEPT]
    return count


_ROOTS = []  # [(a shape of _own_shape, kind, {name: root}, {place: name})]


def _names(shape, kind):
    """({name: its history name's root}, {its place: name}) of a part's elements of a kind."""
    for kept, kept_kind, roots, places in _ROOTS:
        if kept is shape and kept_kind == kind:
            return roots, places
    roots, places = {}, {}
    for i, sub in enumerate(shape.Vertexes if kind == "Vertex" else shape.Edges):
        name = "%s%d" % (kind, i + 1)
        roots[name] = core.root(shape.getElementMappedName(name))
        try:
            places.setdefault(_place_key(_geo(sub)), name)
        except Exception:  # (a degenerated edge)
            continue
    _ROOTS.append((shape, kind, roots, places))
    del _ROOTS[:-KEPT]
    return roots, places


def _place_key(geo):
    return tuple(round(c, 5) + 0.0 for c in geo)


OTHERS_KEPT = 40  # alike elements noted with a source (refind), beyond that only counted


def identify(obj, element):
    """What tells `element` of a part apart from its others (core.KNOWN_BY): its history name,
    where it is, how many elements there were, and what it is like (refind.describe). {} when
    the part cannot say."""
    from . import refind

    try:
        shape = _own_shape(obj)
        known = {
            "root": core.root(shape.getElementMappedName(element)),
            "geo": _geo(shape.getElement(element)),
            "count": _count(shape),
        }
        rec = refind.describe(refind.pool_of(shape), element)
        if rec and len(rec.get("o") or []) > OTHERS_KEPT:
            rec["oc"] = rec.get("oc") or len(rec["o"])
            rec["o"] = rec["o"][:OTHERS_KEPT]
        known["rec"] = rec
        return known
    except Exception as exc:
        log("drawing source %s of %s: %s" % (element, getattr(obj, "Label", "?"), exc))
        return {}


def locate(obj, src):
    """The name the source's element has in the part now, or None when it is gone (its hole
    deleted, its edge cut in two): never another element that got its number."""
    from . import refind

    element = src["element"]
    kind = refind.kind_of(element)
    shape = _own_shape(obj)
    try:
        here = _geo(shape.getElement(element))
    except Exception:
        here = None
    geo = src.get("geo")
    if geo is None:  # (noted before 2026-12-21: only its number is known)
        return element if here is not None else None
    if core.same_numbers(here, geo):
        return element
    roots, places = _names(shape, kind)
    found = core.by_root(src.get("root"), roots) or places.get(_place_key(geo))
    if found:
        return found
    named = src.get("root") and any(roots.values())
    if here is not None and not named and src.get("count") == _count(shape):
        return element  # (a part without history names, the same elements elsewhere)
    rec = src.get("rec")
    return refind.find_again(refind.pool_of(shape), rec).name if rec else None


ROUND = ("circle", "arc")


def wanted(view, src):
    """How the source is seen in the view now, or None (its body or its element is gone, or
    it is seen as something else). src's "element" becomes the element's name now. (An error
    goes to the caller, who leaves things as they are: it does not mean "gone".)"""
    obj = view.Document.getObject(src["body"])
    if obj is None or not hasattr(obj, "Shape"):
        return None
    element = locate(obj, src)
    if element is None:
        return None
    seen = projected(view, _global_shape(obj).getElement(element))
    if seen is None or core.degenerate(seen):
        return None
    was = src.get("kind")
    if seen["kind"] != was and not (seen["kind"] in ROUND and was in ROUND):
        return None
    src["element"] = element
    src["kind"] = seen["kind"]
    return seen


def _as_it_was(view, src):
    """How the source was seen while its element was there, with the view as it is now."""
    geo = src.get("geo")
    obj = view.Document.getObject(src["body"])
    if not geo or obj is None or obj not in _sources(view):
        return None
    place = obj.getGlobalPlacement()
    points = [place.multVec(App.Vector(*geo[i : i + 3])) for i in range(0, len(geo), 3)]
    centre = _centre(view)
    seen = [_xy(view, centre, p) for p in points]
    kind = src.get("kind")
    if kind == "vertex":
        return {"kind": "vertex", "point": seen[0]}
    if kind == "line":
        return {"kind": "line", "p1": seen[0], "p2": seen[1]}
    if kind == "circle":  # (a full circle's ends are one point, its middle is opposite)
        (x1, y1), (x2, y2) = seen[0], seen[2]
        return {
            "kind": "circle",
            "center": ((x1 + x2) / 2.0, (y1 + y2) / 2.0),
            "radius": ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 / 2.0,
        }
    return None


def _flat(refs):
    out = []
    for obj, subs in refs:
        for sub in subs if isinstance(subs, (list, tuple)) else (subs,):
            out.append((obj, sub))
    return out


_LOOK = {"elements": None}  # view name -> its elements, while one sheet is looked at


def _all_elements(view):
    from . import drawing_annot

    known = _LOOK["elements"]
    if known is None:
        return drawing_annot.elements(view)
    key = (view.Document.Name, view.Name)
    if key not in known:
        known[key] = drawing_annot.elements(view)
    return known[key]


def _instead(view, src, elems):
    """[the view's element that shows what a source showed, now that its own is gone from the
    part]: another edge just there (the far rim of a hole whose near rim has a counterbore), or
    the circle round the same centre (the rim was cut in pieces); [] when there is none."""
    was = _as_it_was(view, src)
    if was is None:
        return []
    names = core.find(elems, was)
    if not names and was["kind"] == "circle":
        name = core.changed_into([e for e in elems if e[1]["kind"] == "circle"], was)
        info = dict(elems).get(name)
        if info is not None and 0.5 <= info["radius"] / was["radius"] <= 2.0:
            names = [name]
    return names


def _follow(view, name, src, elems):
    """(the element name the reference should have, the source stored now) for one
    reference with a source, or None when what it measured is gone from the part; elems: a
    one-item list caching the view's elements."""
    seen = wanted(view, src)
    if not elems:
        elems.append(_all_elements(view))
    if seen is None:
        # the view may show another edge just there (a counterbore on top of a hole: the
        # hole's own circle is still seen, further down)
        names = _instead(view, src, elems[0])
        text = source_of(view, names[0]) if names else ""
        return (names[0], text) if text else None
    now = _seen(view, name)
    if core.same(now, seen):
        return name, _updated(view, src, now, seen)
    names = core.find(elems[0], seen)
    if not names:
        return name, core.encode(**_fields(src))  # not drawn yet: look again later
    return names[0], _updated(view, src, _seen(view, names[0]), seen)


def _fields(src):
    keys = ("body", "element", "kind", "size", "place", "flip") + core.KNOWN_BY
    return {k: src.get(k) for k in keys}


def _updated(view, src, now=None, seen=None):
    fields = _fields(src)
    obj = view.Document.getObject(src["body"])
    if obj is not None:
        fields["place"] = _place(obj)
        known = _known_now(obj, src)
        if known:
            fields.update(known)
    flip = core.flipped(now, seen)
    if flip is not None:
        fields["flip"] = flip
    return core.encode(**fields)


def _known_now(obj, src):
    """identify() again when the part is another one than when the source was noted (None
    when it is not: nothing to work out, nothing to save)."""
    from . import refind

    try:
        shape = _own_shape(obj)
        if src.get("geo") is not None and src.get("count") == _count(shape):
            if core.same_numbers(_geo(shape.getElement(src["element"])), src["geo"]):
                box = refind.pool_of(shape).box()
                if core.same_numbers(box, (src.get("rec") or {}).get("b"), 1e-4):
                    return None
    except Exception:
        pass
    return identify(obj, src["element"])


def _save_sources(dim, stored):
    if PROP not in dim.PropertiesList:
        dim.addProperty("App::PropertyStringList", PROP, "Fission 180", "What each reference measures")
        dim.setEditorMode(PROP, 2)
    setattr(dim, PROP, stored)


def record_dimension(dim):
    """Note the source of each reference of a dimension just made (its view is drawn)."""
    try:
        enable()
        flat = _flat(dim.References2D)
        sources, elems = [], {}
        for view, name in flat:
            text = source_of(view, name)
            if not text:
                if view.Name not in elems:
                    elems[view.Name] = _all_elements(view)
                text = flat_source(view, name, elems[view.Name])
            sources.append(text)
        _save_sources(dim, sources)
    except Exception as exc:
        warn("dimension %s: %s" % (getattr(dim, "Label", "?"), exc))


# -- a dimension whose edge is gone ------------------------------------------------------------
# Deleting a hole left its dimension on whatever got the hole's number: 10 mm on a line (an
# error on every update) or another hole's size. Such a dimension is put aside: hidden, with no
# reference (TechDraw then has nothing to complain about), what it measured kept here. It comes
# back by itself when its edge does (Undo). A length whose edge was cut in two goes on between
# the edge's two corners. (Drawings bug hunt 2026-12-21.)
ASIDE = "Fission180Aside"


def aside(dim):
    """What a dimension measured before its edge was gone: {"refs": [[view name, element]],
    "sources": [...], "hidden": it is put aside (else: taken between corners)}, or {}."""
    import json

    try:
        return json.loads(getattr(dim, ASIDE, "") or "{}")
    except ValueError:
        return {}


def is_aside(dim):
    """True for a dimension hidden because what it measured is gone from the design."""
    return bool(aside(dim).get("hidden"))


def _put_aside(dim, flat, stored, hidden, early=False):
    import json

    from . import drawing

    data = {"refs": [[v.Name, n] for v, n in flat], "sources": stored, "hidden": hidden}
    if early:
        data["early"] = True  # (hide_gone: nobody was told yet)
    drawing._add(dim, "App::PropertyString", ASIDE, json.dumps(data, sort_keys=True))
    dim.setEditorMode(ASIDE, 2)


_HIDDEN = {}  # document -> {object: the drawing's label}: hidden, and nobody told yet


def note_hidden(obj):
    """An object was hidden because what it measured is gone: said once for all of them
    (tell_hidden)."""
    from . import drawing

    label = getattr(drawing.page_of(obj), "Label", "")
    _HIDDEN.setdefault(obj.Document.Name, {})[obj.Name] = label
    log("drawing %s: what %s measured is gone from the part: hidden" % (label, obj.Label))


_EMPTIED = {}  # document -> {view: the drawing's label}: hidden, its part deleted


def note_emptied(view):
    from . import drawing

    label = getattr(drawing.page_of(view), "Label", "")
    _EMPTIED.setdefault(view.Document.Name, {})[view.Name] = label
    log("drawing %s: the part %s showed is deleted: hidden" % (label, view.Label))


def tell_hidden(doc_name):
    """One plain sentence about what note_hidden collected (with the window next to the mouse)."""
    hidden, views = _HIDDEN.pop(doc_name, None), _EMPTIED.pop(doc_name, None)
    if not (hidden or views):
        return ""
    sheets = sorted(set((views or hidden).values()))
    many = len(views or hidden) > 1
    if views:  # (their dimensions went with them)
        return _tell(
            "%s on %s %s hidden: the part %s showed was deleted. Undo brings %s back."
            % (
                "%d views" % len(views) if many else "A view",
                ", ".join(sheets),
                "are" if many else "is",
                "they" if many else "it",
                "them" if many else "it",
            )
        )
    text = "%s on %s %s hidden: what %s measured is gone from the part. Undo brings %s back." % (
        "%d dimensions" % len(hidden) if many else "A dimension",
        ", ".join(sheets),
        "are" if many else "is",
        "they" if many else "it",
        "them" if many else "it",
    )
    return _tell(text)


def _tell(text):
    if App.GuiUp:
        from . import commands

        commands.tell(text)
    else:
        log(text)
    return text


GONE_HIDDEN = "Fission180HiddenGone"  # (_hide hid it: outside the undo step that removed the edge)


def _show_again(dim):
    from . import drawing

    if drawing._get(dim, GONE_HIDDEN, False):
        setattr(dim, GONE_HIDDEN, False)
        drawing._set_shown(dim, True)
        _HIDDEN.get(dim.Document.Name, {}).pop(dim.Name, None)


def _hide(dim, flat, stored):
    from . import drawing

    _put_aside(dim, flat, stored, True)
    # (still the view's: deleting the view takes it along)
    drawing._add(dim, "App::PropertyLink", "Fission180View", flat[0][0])
    dim.References2D = []
    drawing._set_shown(dim, False)
    drawing._add(dim, "App::PropertyBool", GONE_HIDDEN, True)
    dim.recompute()
    note_hidden(dim)


# -- a reference that is no edge of a body -----------------------------------------------------
# A section's cut edges, an exploded view's or a breakout's copy: what is noted is what the
# view showed, in the model's own place (the view's centre moves when the part grows). Such
# a reference only had its number: a boss next to the cut made a 10 mm slot read 22.
def _placed(view, info, back=False):
    """An element's description moved from the view's coordinates to the model's as this view
    sees it (back: the other way)."""
    o = view.projectPoint(_centre(view))
    sign = -1.0 if back else 1.0

    def move(p):
        return [p[0] + sign * o.x, p[1] + sign * o.y]

    out = {"kind": info["kind"]}
    for key in ("p1", "p2", "center", "point"):
        if key in info:
            out[key] = move(info[key])
    if "radius" in info:
        out["radius"] = info["radius"]
    if info.get("ends"):
        out["ends"] = [move(p) for p in info["ends"]]
    return out


def _numbers(elems):
    edges = sum(1 for name, _i in elems if name.startswith("Edge"))
    return [edges, len(elems) - edges]


def flat_source(view, name, elems):
    """What is noted of a reference that is no edge of a body ("" for a kind not followed)."""
    import json

    info = _seen(view, name)
    if info is None:
        return ""
    return json.dumps({"flat": _placed(view, info), "n": _numbers(elems)}, sort_keys=True)


def _flat_record(text):
    import json

    try:
        data = json.loads(text) if text else None
    except ValueError:
        return None
    return data if isinstance(data, dict) and data.get("flat") else None


def _follow_flat(view, name, rec, elems):
    """_follow for a reference noted by flat_source."""
    was = _placed(view, rec["flat"], back=True)
    if core.same(_seen(view, name), was):
        found = name
    else:
        names = core.find(elems, was)
        if names:
            found = names[0]
        elif rec.get("n") == _numbers(elems) and core.kin(_seen(view, name), was):
            found = name  # (the same elements, of another size or elsewhere)
        else:
            found = core.changed_into(elems, was)
    return (found, flat_source(view, found, elems)) if found else None


def _corners(view, src, elems, flat=None):
    """[(vertex name, source)] of the two corners a line source ran between, when the view
    still shows both; None otherwise."""
    was = _placed(view, flat["flat"], back=True) if flat else _as_it_was(view, src)
    if was is None or was.get("kind") != "line":
        return None
    found = []
    for point in (was["p1"], was["p2"]):
        names = core.find(elems, {"kind": "vertex", "point": point})
        text = (source_of(view, names[0]) or flat_source(view, names[0], elems)) if names else ""
        if not text:
            return None
        found.append((names[0], text))
    return found


def _follow_all(flat, stored, cache):
    """[(element name, source) or None (gone)] for the references of a dimension."""
    found = []
    for (view, name), text in zip(flat, stored):
        src = core.decode(text)
        elems = cache.setdefault(view.Name, [])
        if src is None:
            if not elems:
                elems.append(_all_elements(view))
            rec = _flat_record(text)
            if rec is not None:
                found.append(_follow_flat(view, name, rec, elems[0]))
            else:  # an older dimension: from now on
                found.append((name, source_of(view, name) or flat_source(view, name, elems[0])))
            continue
        found.append(_follow(view, name, src, elems))
    return found


def _drawn(flat, found):
    """Every reference followed is really on its element in the view (not "look later")."""
    for (view, _name), (name, text) in zip(flat, found):
        src = core.decode(text)
        if src is None and _flat_record(text) is not None:
            continue  # (found on the view itself)
        if src is None or not core.same(_seen(view, name), wanted(view, src)):
            return False
    return True


def follow_dimension(dim):
    """Put each reference of a dimension back on the element its source is seen as now, and
    put the dimension aside when that is gone from the part (or take it out again when it is
    back). True when something changed."""
    from . import drawing, drawing_carry

    carried = drawing_carry.follow_dimension(dim)  # (onto the view's broken view, or back)
    if carried is not None:
        return carried
    cache = {}
    kept = aside(dim)
    if kept:
        doc = dim.Document
        flat = [(doc.getObject(v), n) for v, n in kept.get("refs", [])]
        if not flat or not all(v is not None and drawing.has_geometry(v) for v, _n in flat):
            return False
        found = _follow_all(flat, kept.get("sources", []), cache)
        if None not in found and _drawn(flat, found):
            setattr(dim, ASIDE, "")
            _save_sources(dim, [text for _name, text in found])
            dim.References2D = [(view, name) for (view, _n), (name, _t) in zip(flat, found)]
            _show_again(dim)
            dim.recompute()
            log("dimension %s measures its edge again" % dim.Label)
            return True
        if kept.get("early") or (kept.get("hidden") and dim.Visibility):  # (a Redo shows it)
            _hide(dim, flat, kept["sources"])
            return True
        if kept.get("hidden"):
            return False
    flat = _flat(dim.References2D)
    if not flat:
        return False
    stored = list(getattr(dim, PROP, []) or [])
    if len(stored) != len(flat):
        stored = [""] * len(flat)
    found = _follow_all(flat, stored, cache)
    if None in found:
        # (an edge taken between its corners before, and now a corner is gone too)
        first = [(dim.Document.getObject(v), n) for v, n in kept["refs"]] if kept else flat
        first_stored = kept["sources"] if kept else stored
        view = flat[0][0]
        src, rec = core.decode(stored[0]), _flat_record(stored[0])
        was = src.get("kind") if src else rec["flat"]["kind"] if rec else None
        corners = None
        if not kept and len(flat) == 1 and core.corners_do(dim.Type, [was]):
            corners = _corners(view, src, cache[view.Name][0], rec)
        if corners is None:
            _hide(dim, first, first_stored)
            return True
        _put_aside(dim, flat, stored, False)
        _save_sources(dim, [text for _n, text in corners])
        dim.References2D = [(view, name) for name, _t in corners]
        dim.recompute()
        log("dimension %s goes on between the corners of its edge" % dim.Label)
        return True
    if not kept and _drawn(flat, found):
        _show_again(dim)  # (an Undo gave it its references back by itself)
    new_stored = [text for _name, text in found]
    new_flat = [(view, name) for (view, _n), (name, _t) in zip(flat, found)]
    moved = new_flat != flat
    if new_stored != stored:
        _save_sources(dim, new_stored)
    if moved:
        dim.References2D = new_flat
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
    from . import drawing_carry

    changed = False
    drawing_carry._KNOWN["page"], _LOOK["elements"] = {}, {}
    try:
        for obj in list(getattr(page, "Views", [])):
            if obj.TypeId != drawing.DIMENSION:
                continue
            try:
                refs = obj.References2D
                if not all(drawing.has_geometry(v) for v, _s in refs):
                    continue
                changed |= follow_dimension(obj)
            except Exception as exc:
                warn("dimension %s: %s" % (getattr(obj, "Label", "?"), exc))
    finally:
        drawing_carry._KNOWN["page"] = _LOOK["elements"] = None
    from . import drawing_dim_place

    return drawing_dim_place.follow_page(page) or changed  # (their texts beside them)


def edge_at(view, info, elems=None):
    """The source of the view's edge that is `info` (a line, circle or arc described as
    drawing.edge_info does), or "" (an edge that is not a body's own)."""
    names = core.find(elems if elems is not None else _all_elements(view), info)
    return source_of(view, names[0]) if names else ""


GONE, LATER = "gone", "later"  # (what now() answers when there is no element)


def now(view, text, elems):
    """Where a source (its text) is in the view now, for what Fission 180 draws on a view's edges
    itself: (the element's description, the source to store); (None, GONE) when the element is
    gone from the part; (None, LATER) when the view does not show it (not drawn yet)."""
    src = core.decode(text)
    if src is None:
        return None, LATER
    seen = wanted(view, src)
    if seen is None:
        names = _instead(view, src, elems)
        again = source_of(view, names[0]) if names else ""
        return (dict(elems)[names[0]], again) if again else (None, GONE)
    names = core.find(elems, seen)
    if not names:
        return None, LATER
    return dict(elems)[names[0]], _updated(view, src)


def anchor_gone(view, anchor):
    """True when an anchor's own element is gone from the part (not only drawn elsewhere)."""
    try:
        src = core.decode((anchor or {}).get("src") or "")
        if src is None or wanted(view, src) is not None:
            return False
        return not _instead(view, src, _all_elements(view))
    except Exception as exc:
        log("drawing anchor: %s" % exc)
        return False


def follow_anchor(view, anchor, elems):
    """An annotation's anchor (drawing_annot.make_anchor) on its source: the anchor with
    its source noted or moved to where the source is seen now; the same anchor when what it
    was on is gone from the part (it stays put: never on the most alike other edge); or None
    (nothing to do: drawing_annot's own likeness search then decides)."""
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
            names = _instead(view, src, elems)
            text = source_of(view, names[0]) if names else ""
            return dict(anchor, ref=names[0], src=text) if text else dict(anchor)
        names = [name] if core.same(_seen(view, name), seen) else core.find(elems, seen)
        if not names:
            return None
        from . import drawing_annot

        info = dict(elems).get(names[0])
        if info is None:
            return None
        new = dict(anchor)
        new["ref"] = names[0]
        new["kind"] = info["kind"]
        new["sig"] = drawing_annot._sig(info)
        if drawing_annot._same_sig(new["sig"], anchor.get("sig") or []):
            new["sig"] = anchor["sig"]
        else:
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


def hide_gone(doc, body=None):
    """Before TechDraw works its dimensions out again: a radius or diameter whose circle is
    gone from the part (of `body`, or any) is put aside already, because TechDraw reports an
    error for it ("2d reference is a Line") before follow_page can look at the sheet.
    follow_page then has the last word: it says so, or finds the dimension another circle."""
    for dim in doc.findObjects("TechDraw::DrawViewDimension"):
        if dim.Type not in ("Radius", "Diameter") or not dim.References2D:
            continue
        if is_aside(dim):  # (a Redo: put aside again, its references came back before)
            dim.References2D = []
            continue
        stored = list(getattr(dim, PROP, []) or [])
        flat = _flat(dim.References2D)
        src = core.decode(stored[0]) if len(stored) == 1 == len(flat) else None
        if src is None or (body is not None and src["body"] != body.Name) or aside(dim):
            continue
        part = doc.getObject(src["body"])
        if part is not None and hasattr(part, "Shape") and locate(part, src) is not None:
            continue
        _put_aside(dim, flat, stored, True, early=True)
        dim.References2D = []


class _UndoObserver:

    slotChangedObjectProperties = ("Shape",)

    def slotChangedObject(self, obj, prop):
        try:
            if prop != "Shape" or obj.TypeId != "PartDesign::Body":
                return
            doc = obj.Document
            if getattr(doc, "Recomputing", False) and not getattr(doc, "Transacting", False):
                hide_gone(doc, obj)
        except Exception as exc:
            log("dimensions of %s: %s" % (getattr(obj, "Label", "?"), exc))

    slotBeforeChangeObjectProperties = ("References2D",)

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
        try:
            from . import drawing_dim_place

            drawing_dim_place.forget(doc.Name)
        except Exception:
            pass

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
    _references_before(doc)
    hide_gone(doc)


def _references_before(doc):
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
