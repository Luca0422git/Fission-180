# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's 3D Sketch, the document side (no Qt): a sketch's lines and splines whose points
may leave the sketch plane.

FreeCAD's sketches are flat (every curve of a Sketcher::SketchObject lies in its plane),
so the 3D curves of a sketch live in a companion object of it, "3D Curves"
(Fission180Type Sketch3DCurves, sketch_companions.py): listed under the sketch in the
browser, shown and hidden with it, part of its timeline step, deleted with it. Its points
are kept in the sketch's own coordinates, so the curves move with the sketch (a sketch on
a face that moves takes them along). A point placed on a point of the flat sketch is tied
to it (it follows when that point moves); so is a point placed on a point of the
sketch's included geometry (Include 3D Geometry, sketch_include3d.py: an end, the middle
or the centre of an included edge, or an included corner), which then follows the model;
the others are where they were put (Fusion's 3D points keep their place unless
constrained).

The shape: one edge per line (in the order drawn), then one per spline (a curve through
its points), then one per arc or circle (through three of its points: what Break Link makes
of an included circle; Arcs, made when first needed): edges of a sketch can be a path
(Sweep picks "EdgeN" of it). A spline or arc stored with core.CLOSED_MARK closes on itself.
A curve can be deleted on its own (remove_curves: its points go when nothing else uses
them). Constraints, dimensions, fillets and tangent handles: sketch3d_constrain.py; a
recompute puts the points where they say (resolved_points).
"""

import FreeCAD as App

from . import log, warn
from . import sketch3d_core as core
from .i18n import tr

KIND = "Sketch3DCurves"
LABEL = "3D Curves"  # no-tr
TIED = "TiedTo"  # the Included Curves its points are tied to (made when first needed)
ARCS = "Arcs"  # arcs and circles through three points (made when first needed)
LONE = "LonePoints"  # points that stand alone, no curve through them (made when first needed)
PLACE = "Fission180Place"  # a vector property of the sketch (its numbers can have formulas)
PLACE_TIE = "w:"  # "w:Fission180Place3": a point that stands where that property says
ROOT = "RootSpaced"  # True: the splines are spaced by the square root of their points' distances
ORIGIN_TIE = "v:-1:1"  # a point on the sketch's origin: it does not move
BLUE = (0.36, 0.70, 1.0)  # the sketch's blue for curves that can still move


def _vec(p):
    return App.Vector(p[0], p[1], p[2])


def _tuple(v):
    return (v.x, v.y, v.z)


def _geometry_count(sketch):
    # GeometryCount, not len(sketch.Geometry): that copies every curve of the sketch to
    # count them (S12-16)
    count = getattr(sketch, "GeometryCount", None)
    return count if count is not None else len(sketch.Geometry)


def geo_index(sketch, geo_id):
    """The current index of the sketch geometry with id `geo_id`, or None."""
    try:
        for i in range(_geometry_count(sketch)):
            if sketch.getGeometryId(i) == geo_id:
                return i
    except Exception:
        pass
    return None


def geo_indexes(sketch):
    """{geometry id: its current index} of the whole sketch, read once: what geo_index finds
    for each id (the first index with it; up to an index whose id cannot be read)."""
    found = {}
    try:
        for i in range(_geometry_count(sketch)):
            found.setdefault(sketch.getGeometryId(i), i)
    except Exception:
        pass
    return found


def ref_of(sketch, geo, pos):
    """The stored tie of a point to sketch vertex (geo, pos): "v:<geometry id>:<pos>"."""
    if (geo, int(pos)) == (-1, 1):
        return ORIGIN_TIE  # (Fusion: a point drawn on the origin stays on it)
    if geo is None or geo < 0:
        return ""
    try:
        return "v:%d:%d" % (sketch.getGeometryId(geo), int(pos))
    except Exception:
        return ""


def resolve(sketch, ref, indexes=None):
    """The sketch point a tie names (sketch coordinates), or None. indexes: geo_indexes()
    of the sketch, when many ties are resolved at once. A tie to included geometry
    ("i:...", sketch_include3d) names a point of it where it is now."""
    if ref and ref.startswith(core.INCLUDE_PREFIX):
        from . import sketch_include3d

        return sketch_include3d.tie_point(sketch, ref)
    if ref and ref.startswith(PLACE_TIE):
        place = getattr(sketch, ref[len(PLACE_TIE) :], None)
        return _tuple(place) if place is not None else None
    if not ref or not ref.startswith("v:"):
        return None
    if ref == ORIGIN_TIE:
        return (0.0, 0.0, 0.0)
    try:
        _v, gid, pos = ref.split(":")
        if indexes is None:
            index = geo_index(sketch, int(gid))
        else:
            index = indexes.get(int(gid))
        if index is None:
            return None
        p = sketch.getPoint(index, int(pos))
        return (p.x, p.y, 0.0)
    except Exception:
        return None


class Curves3D:
    """FeaturePython proxy of a sketch's 3D curves. Saved documents store
    "fission180.sketch3d.Curves3D": keep the name and the property names stable."""

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        props = obj.PropertiesList

        def add(kind, name, doc):
            if name not in props:
                obj.addProperty(kind, name, "3D Sketch", doc)

        add("App::PropertyVectorList", "Points", "The points (sketch coordinates)")  # no-tr
        add("App::PropertyStringList", "PointTies", "Per point: tied to a sketch point, or ''")  # no-tr
        add("App::PropertyIntegerList", "Lines", "The lines: pairs of point numbers")  # no-tr
        add("App::PropertyStringList", "Splines", "The splines: their point numbers")  # no-tr
        obj.setEditorMode("Placement", 2)

    def onDocumentRestored(self, obj):
        self.setup(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def execute(self, obj):
        import Part

        from . import sketch3d_constrain as constrain
        from . import sketch3d_solve_core as solver
        from . import sketch_companions

        sketch = sketch_companions.owner(obj)
        if sketch is None:
            obj.Shape = Part.Shape()
            return
        self.failed = None
        _find_references(obj)
        try:
            points = constrain.solved(obj, sketch, tied_points(obj, sketch))
        except solver.SolveError as exc:
            self.failed = exc
            raise RuntimeError(tr("3D Sketch: {reason}", reason=constrain.why(obj, exc)))
        self.built = list(points)  # (follow_sketch: rebuilt when a tied point moves)
        shapes = [edge for edge, _owner in built(obj, sketch, points=points)]
        shapes += [vertex for vertex, _owner in lone_points(obj, sketch, points=points)]
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()


def _find_references(obj):
    """Faces and edges its constraints name whose name FreeCAD lost are found again where they
    were (curves.refind), and where they are now is remembered."""
    from . import sketch3d_constrain as constrain

    if constrain.REFS not in obj.PropertiesList:
        return
    from . import curves

    try:
        subs = [sub for _o, sub in constrain.references(obj)]
        if any(sub.startswith("?") for sub in subs):
            curves.refind(obj, (constrain.REFS,))
            subs = [sub for _o, sub in constrain.references(obj)]
        lost = [sub.lstrip("?") for sub in subs if sub.startswith("?")]
        if lost:
            warn(
                "3D Sketch: %s not found on the changed part: the constraints on it are left "
                "out (delete them, or add them again)" % ", ".join(lost)
            )
        elif subs:
            curves.remember(obj, (constrain.REFS,))
    except Exception as exc:
        warn("3D Sketch: %s" % exc)


class ViewCurves3D:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        from . import ui_icon_path

        return ui_icon_path("sk_spline")

    def dumps(self):
        return None

    def loads(self, state):
        return None


def built(obj, sketch, place=None, points=None):
    """[(edge, (kind, number))] of the 3D curves in the order of their shape: kind "line",
    "spline" or "arc", number its place in Lines (a pair), Splines or Arcs. A curve that
    cannot be made (two points in one place) is left out, as the shape leaves it out.
    place: sketch coordinates to the shape's (default: the companion's component); points:
    resolved_points() when the caller has them."""
    import Part

    from . import sketch_companions

    from . import sketch3d_constrain as constrain

    if points is None:
        points = resolved_points(obj, sketch)
    if place is None:
        place = sketch_companions.sketch_placement(sketch, obj)
    world = [place.multVec(_vec(p)) for p in points]
    out = []
    for n, (a, b) in enumerate(core.pairs(list(obj.Lines))):
        if a < len(world) and b < len(world) and (world[a] - world[b]).Length > 1e-9:
            out.append((Part.LineSegment(world[a], world[b]).toShape(), ("line", n)))
    for n, text in enumerate(obj.Splines):
        idx = [i for i in core.parse_spline(text) if i < len(world)]
        if len(idx) >= 2:
            try:
                curve = constrain.spline_curve(obj, world, n)
                out.append((curve.toShape(), ("spline", n)))
            except Exception as exc:
                warn("3D Sketch: spline %d: %s" % (n + 1, exc))
    for n, text in enumerate(getattr(obj, ARCS, []) or []):
        idx = [i for i in core.parse_spline(text) if i < len(world)]
        if len(idx) != 3:
            continue
        a, b, c = (world[i] for i in idx)
        try:
            if core.is_closed(text):
                edge = Part.Circle(a, b, c).toShape()
            else:
                edge = Part.Arc(a, b, c).toShape()
            out.append((edge, ("arc", n)))
        except Exception as exc:
            warn("3D Sketch: arc %d: %s" % (n + 1, exc))
    return out


def lone_points(obj, sketch, place=None, points=None):
    """[(vertex, ("point", number))] of the points that stand alone (what Break Link makes of
    an included corner), after the curves in the shape."""
    import Part

    from . import sketch_companions

    lone = list(getattr(obj, LONE, []) or [])
    if not lone:
        return []
    if points is None:
        points = resolved_points(obj, sketch)
    if place is None:
        place = sketch_companions.sketch_placement(sketch, obj)
    return [
        (Part.Vertex(place.multVec(_vec(points[i]))), ("point", n))
        for n, i in enumerate(lone)
        if 0 <= i < len(points)
    ]


def resolved_points(obj, sketch):
    """The points (sketch coordinates) where they are now: tied ones on their sketch point,
    the rest where the constraints put them. When those cannot be met: as last built."""
    from . import sketch3d_constrain as constrain
    from . import sketch3d_solve_core as solver

    points = tied_points(obj, sketch)
    try:
        return constrain.solved(obj, sketch, points)
    except solver.SolveError:
        kept = getattr(getattr(obj, "Proxy", None), "built", None)
        return list(kept) if kept is not None and len(kept) == len(points) else points


def tied_points(obj, sketch):
    """The stored points, tied ones where their sketch point is now (nothing solved)."""
    points = [_tuple(p) for p in obj.Points]
    ties = list(obj.PointTies)
    indexes = None  # the sketch's ids read once for all the ties, not once per tie (S12-16)
    for i, ref in enumerate(ties[: len(points)]):
        if indexes is None and ref and ref.startswith("v:"):
            indexes = geo_indexes(sketch)
        found = resolve(sketch, ref, indexes)
        if found is not None:
            points[i] = found
    return points


def curves_of(sketch):
    """The sketch's 3D curves object, or None."""
    from . import sketch_companions

    found = sketch_companions.companions(sketch, KIND)
    return found[0] if found else None


def ensure(sketch):
    """The sketch's 3D curves object, made when there is none (no transaction here)."""
    from . import components, sketch_companions

    obj = curves_of(sketch)
    if obj is not None:
        return obj
    doc = sketch.Document
    obj = doc.addObject("Part::FeaturePython", "Curves3D")
    Curves3D(obj)
    sketch_companions.adopt(obj, sketch, KIND)
    obj.Label = LABEL
    if App.GuiUp:
        try:
            ViewCurves3D(obj.ViewObject)
            obj.ViewObject.LineColor = BLUE
            obj.ViewObject.PointColor = BLUE
            obj.ViewObject.LineWidth = 2.0
            obj.ViewObject.PointSize = 6.0
        except Exception as exc:
            warn("3D Sketch: %s" % exc)
    try:
        holder = components.container_of(sketch)
        if holder is not None:
            holder.addObject(obj)
    except Exception as exc:
        warn("3D Sketch: %s" % exc)
    return obj


def _depend(obj, tie):
    """A point of the 3D curves `obj` tied to included geometry: they link its Included
    Curves object, so they are recomputed after it and follow the model. False (the point is
    then not tied) when that would be a loop: the included element is built on these curves
    (a sweep along them)."""
    from . import sketch_companions, sketch_include3d

    sketch = sketch_companions.owner(obj)
    target = sketch_include3d.owner_of_tie(sketch, tie) if sketch is not None else None
    if target is None:
        return False
    try:
        if obj in target.OutListRecursive:
            log("3D Sketch: not tied to %s (it is built on these curves)" % target.Label)
            return False
        if TIED not in obj.PropertiesList:
            obj.addProperty(
                "App::PropertyLinkListGlobal",
                TIED,
                "3D Sketch",
                "Included curves its points are tied to (they follow them)",
            )
            obj.setEditorMode(TIED, 2)
        linked = list(getattr(obj, TIED))
        if target not in linked:
            setattr(obj, TIED, linked + [target])
        return True
    except Exception as exc:
        warn("3D Sketch: %s" % exc)
        return False


def _store_point(obj, point, tie=""):
    """The index of `point` (a stored point there is shared), adding it if new."""
    from . import sketch3d_constrain as constrain

    points = constrain.current(obj)  # (where they are now, not where they were first put)
    index = core.join_index(points, point, 1e-7)
    if index is not None:
        return index
    if tie and core.is_include_tie(tie) and not _depend(obj, tie):
        tie = ""
    ties = list(obj.PointTies) + [""] * (len(points) - len(obj.PointTies))
    points.append(tuple(point))
    ties.append(tie)
    obj.Points = [_vec(p) for p in points]
    obj.PointTies = ties
    return len(points) - 1


def add_line(sketch, a, b, tie_a="", tie_b=""):
    """A 3D line from a to b (sketch coordinates); returns (object, its edge number)."""
    obj = ensure(sketch)
    ia = _store_point(obj, a, tie_a)
    ib = _store_point(obj, b, tie_b)
    lines = list(obj.Lines) + [ia, ib]
    obj.Lines = lines
    obj.recompute()
    log("3D Sketch: line (%.4g, %.4g, %.4g) - (%.4g, %.4g, %.4g)" % (tuple(a) + tuple(b)))
    return obj, len(lines) // 2


def add_spline(sketch, points, ties=None):
    """A 3D spline through the points; returns (object, its edge number)."""
    obj = ensure(sketch)
    ties = list(ties or [""] * len(points))
    idx = [_store_point(obj, p, t) for p, t in zip(points, ties)]
    splines = list(obj.Splines) + [",".join(str(i) for i in idx)]
    obj.Splines = splines
    obj.recompute()
    log("3D Sketch: spline through %d points" % len(points))
    return obj, len(obj.Lines) // 2 + len(splines)


def add_arc(sketch, a, b, c, closed=False, ties=None):
    """A 3D arc from a through b to c (sketch coordinates), or with `closed` the whole
    circle through the three; returns (object, its edge number)."""
    obj = ensure(sketch)
    ties = list(ties or ["", "", ""])
    idx = [_store_point(obj, p, tie) for p, tie in zip((a, b, c), ties)]
    arcs = list(getattr(obj, ARCS, []) or []) + [core.curve_text(idx, closed)]
    set_arcs(obj, arcs)
    obj.recompute()
    log("3D Sketch: %s through 3 points" % ("circle" if closed else "arc"))
    return obj, len(obj.Lines) // 2 + len(obj.Splines) + len(arcs)


def set_arcs(obj, arcs):
    """Store the arcs and circles (the property is made when first needed)."""
    if ARCS not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyStringList",
            ARCS,
            "3D Sketch",
            "The arcs and circles: three point numbers",
        )
    setattr(obj, ARCS, arcs)


def stand_alone(obj, index):
    """3D point `index` is shown and kept on its own (LONE)."""
    if LONE not in obj.PropertiesList:
        obj.addProperty(
            "App::PropertyIntegerList", LONE, "3D Sketch", "Points with no curve through them"
        )
    lone = list(getattr(obj, LONE))
    if index not in lone:
        setattr(obj, LONE, lone + [index])


def add_closed_spline(sketch, points, ties=None):
    """A 3D spline through the points that closes on itself, smooth all round; returns
    (object, its edge number)."""
    obj = ensure(sketch)
    ties = list(ties or [""] * len(points))
    idx = [_store_point(obj, p, t) for p, t in zip(points, ties)]
    splines = list(obj.Splines) + [core.curve_text(idx, closed=True)]
    obj.Splines = splines
    obj.recompute()
    log("3D Sketch: closed spline through %d points" % len(points))
    return obj, len(obj.Lines) // 2 + len(splines)


def space_by_root(obj):
    """The splines of these 3D curves run through their points as an imported spline does (ai/spline_fit.py), not
    as FreeCAD's own interpolation. Tangent handles go by FreeCAD's."""
    if ROOT not in obj.PropertiesList:
        obj.addProperty("App::PropertyBool", ROOT, "3D Sketch", "Splines spaced by the root of the distances")
    setattr(obj, ROOT, True)
    obj.recompute()


def add_point(sketch, point, tie=""):
    """A 3D point on its own (no curve through it); returns its point number."""
    obj = ensure(sketch)
    index = _store_point(obj, point, tie)
    stand_alone(obj, index)
    obj.recompute()
    log("3D Sketch: a point (%.4g, %.4g, %.4g)" % tuple(point))
    return index


def owner_of_edge(obj, sketch, number):
    """(kind, number) of the curve that is edge `number` (1-based, "Edge3" -> 3) of the 3D
    curves' shape, or None."""
    found = built(obj, sketch)
    if 1 <= number <= len(found):
        return found[number - 1][1]
    return None


def remove_curves(obj, owners, keep_empty=False):
    """Take the curves `owners` [(kind, number)] out of the 3D curves; points no other curve
    uses go too (their ties with them; core.without). The object is removed when nothing is
    left (kept, empty, with `keep_empty`). Returns how many curves went. No undo step of its
    own."""
    from . import sketch3d_constrain as constrain

    owners = set(owners)
    arcs = list(getattr(obj, ARCS, []) or [])
    lone = list(getattr(obj, LONE, []) or [])
    asked = len(owners)
    owners |= set(constrain.corners_gone(obj, owners))
    corners = len(owners) - asked
    before = len(obj.Lines) // 2 + len(obj.Splines) + len(arcs) + len(lone)
    count = len(obj.Points)
    kept, lines, splines, new_arcs, new_lone = core.without(
        count,
        list(obj.Lines),
        list(obj.Splines),
        arcs,
        lone,
        owners,
        constrain.handle_points(obj, {n for kind, n in owners if kind == "spline"}),
    )
    gone = before - (len(lines) // 2 + len(splines) + len(new_arcs) + len(new_lone)) - corners
    if not gone:
        return 0
    if not lines and not splines and not new_arcs and not new_lone and not keep_empty:
        obj.Document.removeObject(obj.Name)
        log("3D Sketch: the last 3D curve deleted")
        return gone
    points = [_vec(p) for p in constrain.current(obj)]  # (the rest stays where it is now)
    ties = list(obj.PointTies) + [""] * (count - len(obj.PointTies))
    follow = constrain.renumbered(obj, kept, owners)
    obj.Points = [points[i] for i in range(count) if kept[i] is not None]
    obj.PointTies = [ties[i] for i in range(count) if kept[i] is not None]
    obj.Lines = lines
    obj.Splines = splines
    if ARCS in obj.PropertiesList:
        setattr(obj, ARCS, new_arcs)
    if LONE in obj.PropertiesList:
        setattr(obj, LONE, new_lone)
    for prop, value in follow.items():
        setattr(obj, prop, value)
    constrain.tidy(obj)
    _untie_unused(obj)
    obj.recompute()
    log("3D Sketch: %d 3D curve(s) deleted" % gone)
    return gone


def drop_unused(obj):
    """Take out the points no curve, handle or lone point uses (a fillet's corner)."""
    from . import sketch3d_constrain as constrain

    count = len(obj.Points)
    arcs = list(getattr(obj, ARCS, []) or [])
    kept, lines, splines, new_arcs, lone = core.without(
        count,
        list(obj.Lines),
        list(obj.Splines),
        arcs,
        list(getattr(obj, LONE, []) or []),
        (),
        constrain.handle_points(obj),
    )
    if None not in kept:
        return
    points, ties = list(obj.Points), list(obj.PointTies) + [""] * (count - len(obj.PointTies))
    follow = constrain.renumbered(obj, kept, set())
    obj.Points = [points[i] for i in range(count) if kept[i] is not None]
    obj.PointTies = [ties[i] for i in range(count) if kept[i] is not None]
    obj.Lines, obj.Splines = lines, splines
    if arcs:
        setattr(obj, ARCS, new_arcs)
    if LONE in obj.PropertiesList:
        setattr(obj, LONE, lone)
    for prop, value in follow.items():
        setattr(obj, prop, value)
    _untie_unused(obj)


def _untie_unused(obj):
    """Drop the links to Included Curves no point is tied to any more."""
    if TIED not in obj.PropertiesList:
        return
    names = set()
    for tie in obj.PointTies:
        parsed = core.parse_include_tie(tie)
        if parsed is not None:
            names.add(parsed[0])
    linked = [o for o in getattr(obj, TIED) if o is not None and o.Name in names]
    if linked != list(getattr(obj, TIED)):
        setattr(obj, TIED, linked)


def retie(obj, sketch, change):
    """Ties of the 3D curves' points to included geometry after the Included Curves changed:
    change(tie) -> the new tie, or "" (the point keeps the place it has now and is free).
    `obj` may be None. No undo step of its own."""
    if obj is None:
        return
    points = resolved_points(obj, sketch)  # (where every point is now, before the change)
    ties = list(obj.PointTies) + [""] * (len(points) - len(obj.PointTies))
    new_points, new_ties, changed = list(points), list(ties), False
    for i, tie in enumerate(ties[: len(points)]):
        if not core.is_include_tie(tie):
            continue
        after = change(tie)
        if after == tie:
            continue
        new_ties[i] = after or ""
        changed = True
    if not changed:
        return
    obj.Points = [_vec(p) for p in new_points]
    obj.PointTies = new_ties
    _untie_unused(obj)


def tie_point(sketch, point, tie):
    """A 3D point stored at `point` that is tied to nothing gets tied to sketch point `tie`
    (a sketch line now starts where a 3D line ended: the 3D line follows it)."""
    obj = curves_of(sketch)
    if obj is None or not tie:
        return
    from . import sketch3d_constrain as constrain

    index = core.join_index(constrain.current(obj), point, 1e-7)
    if index is None:
        return
    ties = list(obj.PointTies) + [""] * (len(obj.Points) - len(obj.PointTies))
    if ties[index]:
        return
    if core.is_include_tie(tie) and not _depend(obj, tie):
        return
    ties[index] = tie
    obj.PointTies = ties


def move_point(obj, index, point):
    """Put point `index` at `point` (sketch coordinates); a tie to a sketch point is
    dropped (Fusion: dragging a point off what it sat on frees it). What is constrained to
    it follows; False when the constraints hold it where it is."""
    from . import sketch3d_constrain as constrain

    if not 0 <= index < len(obj.Points):
        raise ValueError(tr("there is no 3D point {number}", number="%d" % index))
    now = constrain.current(obj)
    ties = list(obj.PointTies)
    tied = index < len(ties) and bool(ties[index])
    if tied:
        constrain.write_points(obj, now)
        ties[index] = ""
        obj.PointTies = ties
    moved = constrain.move(obj, {index: tuple(point)})
    obj.recompute()
    return moved


def delete_curves(obj, lines=(), splines=(), point=None):
    """Delete 3D lines and splines (their numbers: lines first pair 0, splines 0...) or, with
    `point`, every curve through that point (lines, splines, arcs; the point itself when it
    stands alone); points no curve uses any more go too (their ties with them). No
    transaction here. Returns how many curves went (remove_curves does the work)."""
    owners = [("line", n) for n in lines] + [("spline", n) for n in splines]
    if point is not None:
        for n, (a, b) in enumerate(core.pairs(list(obj.Lines))):
            if point in (a, b):
                owners.append(("line", n))
        for n, text in enumerate(obj.Splines):
            if point in core.parse_spline(text):
                owners.append(("spline", n))
        for n, text in enumerate(getattr(obj, ARCS, []) or []):
            if point in core.parse_spline(text):
                owners.append(("arc", n))
        for n, i in enumerate(getattr(obj, LONE, []) or []):
            if i == point:
                owners.append(("point", n))
    return remove_curves(obj, owners, keep_empty=True)


def sync_ties(sketch):
    """Write each tied point's stored place where its sketch point is now, so a point whose
    sketch point is deleted later stays where it was last (not where it was first drawn).
    Called while the sketch's own change is still in its undo step (sketch_mode), so Undo
    and Redo bring the stored points back with the sketch; never while FreeCAD is undoing.
    Returns True when a point was written."""
    obj = curves_of(sketch)
    if obj is None or getattr(sketch.Document, "Transacting", False):
        return False
    ties = list(obj.PointTies)
    if not any(t.startswith("v:") for t in ties):
        return False
    points = [_tuple(p) for p in obj.Points]
    indexes = geo_indexes(sketch)
    changed = False
    for i, ref in enumerate(ties[: len(points)]):
        if not ref.startswith("v:"):
            continue
        found = resolve(sketch, ref, indexes)
        if found is not None and core.length(core.sub(found, points[i])) > 1e-9:
            points[i] = found
            changed = True
    if changed:
        obj.Points = [_vec(p) for p in points]
    return changed


def follow_sketch(sketch):
    """The open sketch changed (a dimension, a drag): 3D curves tied to its points (or to
    its included geometry, sketch_include3d) are rebuilt where those points are now. FreeCAD rebuilds the 3D curves object only when the
    whole design recomputes, which it does not while a sketch is open: a 3D line drawn from a
    sketch corner stayed where the corner had been until Finish Sketch (bug hunt 2026-12-17).
    Only when the points differ from those the shape was built from. Returns True when the
    curves were rebuilt."""
    obj = curves_of(sketch)
    if obj is None or not any(t.startswith("v:") or core.is_include_tie(t) for t in obj.PointTies):
        return False
    sync_ties(sketch)
    now = resolved_points(obj, sketch)
    built = getattr(getattr(obj, "Proxy", None), "built", None)
    if built is not None and len(built) == len(now):
        if all(core.length(core.sub(a, b)) <= 1e-9 for a, b in zip(built, now)):
            return False
    obj.recompute()
    return True


def global_points(obj):
    """The points in the coordinates of the 3D view (global)."""
    from . import sketch_companions

    sketch = sketch_companions.owner(obj)
    if sketch is None:
        return []
    place = sketch.getGlobalPlacement()
    return [place.multVec(_vec(p)) for p in resolved_points(obj, sketch)]
