# SPDX-License-Identifier: LGPL-2.1-or-later
"""Pick edges or faces of a shape by geometric rules instead of by name.

Golden models must not say "Edge7": names change between FreeCAD versions and
are exactly what reference-stability work is about. They describe *which*
geometry a user would click, e.g. "the 4 straight edges at the top":

    {"type": "line", "at": {"axis": "z", "value": "max"}, "count": 4}

Filters (all optional, combined with AND, applied in this order):
    type         line | circle | ellipse | bspline            (edges)
                 plane | cylinder | cone | sphere | torus | bspline | extrusion (faces;
                 extrusion: the side of a sketch curve extruded, e.g. a spline or ellipse)
    normal       [x, y, z]  planar faces whose outward normal points this way
    parallel     [x, y, z]  straight edges parallel to this direction (either sense)
    along        [x, y, z]  faces that run along this direction (their normal square to it
                            everywhere: the side walls of a part extruded that way)
    radius       number     circles / cylinders / spheres with this radius
    on_faces     selector   edges that bound the faces this selector picks
    not_on_faces selector   edges that do NOT bound those faces
    at           {"axis": "x|y|z", "value": "max" | "min" | number}, or a list of them
                 keeps elements whose centre lies at the extreme (or given value)
                 along that axis, among the elements that survived the filters above
                 (a list applies each condition in turn)
    all          true       no filtering (combine with nothing else)
    count        integer    the selection must contain exactly this many, or the
                            model fails loudly (protects against silent drift)
    any_of       [selector, ...]   union of several selectors (each may have count)
    body         string     the id of the body the selector was made for (the refs of the
                            AI tool query_geometry carry it): picking on another body's
                            solid fails loudly instead of changing that other body

Degenerated edges (a point kept as an edge where a revolved curve meets its axis: a sphere's
poles, a cone's tip) are never picked, not even by "all": nothing can be rounded or measured
there (left_out names them). An edge whose curve FreeCAD cannot name ("undefined curve type")
is classified from points along it (fission180/edge_kind.py), so it never stops a selector.
"""

from ... import edge_kind

TOL = 1e-6

# FreeCAD's curve class -> the type a selector names (edge_kind.KINDS reads edges by it; a
# unit test keeps the two the same)
_EDGE_TYPES = {
    "Line": "line",
    "LineSegment": "line",
    "Circle": "circle",
    "ArcOfCircle": "circle",
    "Ellipse": "ellipse",
    "ArcOfEllipse": "ellipse",
    "BSplineCurve": "bspline",
    "BezierCurve": "bspline",
}
_FACE_TYPES = {
    "Plane": "plane",
    "Cylinder": "cylinder",
    "Cone": "cone",
    "Sphere": "sphere",
    "Toroid": "torus",
    "BSplineSurface": "bspline",
    "BezierSurface": "bspline",
    "SurfaceOfExtrusion": "extrusion",
}
_AXIS = {"x": 0, "y": 1, "z": 2}


class SelectionError(ValueError):
    pass


def _xyz(v):
    return (v.x, v.y, v.z)


def _unit(vec):
    x, y, z = vec
    n = (x * x + y * y + z * z) ** 0.5
    if n < TOL:
        raise SelectionError("zero-length direction %r" % (vec,))
    return (x / n, y / n, z / n)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def edge_type(edge):
    """line | circle | ellipse | bspline | other, or "degenerate" (never picked). Never raises:
    an edge whose curve FreeCAD cannot name is classified from points along it."""
    return edge_kind.kind(edge)


def face_type(face):
    try:  # ("undefined surface type": a surface FreeCAD has no Python type for)
        return _FACE_TYPES.get(type(face.Surface).__name__, "other")
    except Exception:
        return "other"


def face_normal(face):
    u0, u1, v0, v1 = face.ParameterRange
    return _xyz(face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0))


def _center(element):
    return _xyz(element.CenterOfMass)


def _radius(element, kind):
    """The radius of a circle edge or a cylinder / sphere face, else None. Never raises."""
    if kind == "circle":
        return edge_kind.describe(element).radius()
    if kind in ("cylinder", "sphere"):
        try:
            return element.Surface.Radius
        except Exception:
            return None
    return None


def _edge_direction(edge):
    """Unit direction of a straight edge (between its ends), else None."""
    return edge_kind.describe(edge).direction()


def left_out(shape):
    """[(name, why)] of the shape's edges no selector picks: the degenerated ones."""
    out = []
    for i, edge in enumerate(shape.Edges, start=1):
        if edge_kind.is_degenerate(edge):
            out.append(("Edge%d" % i, edge_kind.WHY_DEGENERATE))
    return out


def _edge_numbers(shape, edges):
    """The numbers (1 for Edge1) the shape gives these edges: one map look-up per edge,
    the same edges a.isSame(b) against every edge of the shape finds."""
    found = set()
    for edge in edges:
        kind, number = shape.findSubShape(edge)
        if kind == "Edge" and number > 0:
            found.add(number)
    return found


def select(shape, spec, element="edges"):
    """Return sorted element names (e.g. ["Edge3", "Edge9"]) matching spec."""
    if not isinstance(spec, dict):
        raise SelectionError("selector must be an object, got %r" % (spec,))
    if "body" in spec:
        _check_body(shape, spec["body"])
    if "any_of" in spec:
        names = set()
        for sub in spec["any_of"]:
            names.update(select(shape, sub, element))
        result = sorted(names, key=_natural)
        _check_count(spec, result, element, shape)
        return result

    items = list(enumerate(shape.Edges if element == "edges" else shape.Faces, start=1))
    prefix = "Edge" if element == "edges" else "Face"
    classify = edge_type if element == "edges" else face_type
    if element == "edges":  # (a degenerated edge is a point: never picked, see left_out)
        items = [(i, e) for i, e in items if not edge_kind.is_degenerate(e)]

    if spec.get("all"):
        result = ["%s%d" % (prefix, i) for i, _ in items]
        _check_count(spec, result, element, shape)
        return result

    if "type" in spec:
        items = [(i, e) for i, e in items if classify(e) == spec["type"]]
    if "normal" in spec:
        if element != "faces":
            raise SelectionError("'normal' only applies to faces")
        want = _unit(spec["normal"])
        items = [
            (i, f)
            for i, f in items
            if face_type(f) == "plane" and _dot(_unit(face_normal(f)), want) > 1 - 1e-6
        ]
    if "parallel" in spec:
        want = _unit(spec["parallel"])
        kept = []
        for i, e in items:
            if element == "edges":
                d = _edge_direction(e)
                if d is None:  # (not straight, or a closed line: no direction)
                    continue
            else:
                if face_type(e) != "plane":
                    continue
                d = _unit(face_normal(e))
            if abs(_dot(d, want)) > 1 - 1e-6:
                kept.append((i, e))
        items = kept
    if "along" in spec:
        if element != "faces":
            raise SelectionError("'along' only applies to faces")
        import FreeCAD as App

        from fission180 import draft_walls

        want = App.Vector(*_unit(spec["along"]))
        items = [(i, f) for i, f in items if draft_walls.is_wall(f, want)]
    if "radius" in spec:
        kept = []
        for i, e in items:
            if element == "edges":  # (one reading of the edge for its kind and its radius)
                r = edge_kind.describe(e).radius()
            else:
                r = _radius(e, classify(e))
            if r is not None and abs(r - spec["radius"]) < 1e-6:
                kept.append((i, e))
        items = kept
    if "on_faces" in spec or "not_on_faces" in spec:
        if element != "edges":
            raise SelectionError("'on_faces' only applies to edges")
        key = "on_faces" if "on_faces" in spec else "not_on_faces"
        face_names = select(shape, spec[key], "faces")
        face_edges = [e for name in face_names for e in shape.getElement(name).Edges]
        # The shape's own edge numbers of those face edges, looked up in OpenCASCADE's edge
        # map (findSubShape matches like isSame: same edge, orientation ignored; (None, 0)
        # when not found), instead of comparing every edge with every face edge.
        inside_ids = _edge_numbers(shape, face_edges)
        if key == "on_faces":
            items = [(i, e) for i, e in items if i in inside_ids]
        else:
            items = [(i, e) for i, e in items if i not in inside_ids]
    if "at" in spec:
        conditions = spec["at"] if isinstance(spec["at"], list) else [spec["at"]]
        for at in conditions:
            axis = _AXIS[at["axis"].lower()]
            coords = [_center(e)[axis] for _, e in items]
            if not coords:
                break
            if at["value"] == "max":
                target = max(coords)
            elif at["value"] == "min":
                target = min(coords)
            else:
                target = float(at["value"])
            items = [(i, e) for (i, e), c in zip(items, coords) if abs(c - target) < 1e-4]

    result = ["%s%d" % (prefix, i) for i, _ in items]
    _check_count(spec, result, element, shape)
    return result


def select_in_design(shape, spec, element, place):
    """(names, note) of what a selector picks on a part that stands elsewhere than where it was
    drawn (`place`, its placement in the design). inspect_design gives design coordinates, and
    at, point and vertex of the same calls are design coordinates, but a selector looked at the
    part as drawn: on an arm turned over by its joint "the lowest y" was the other side, and the
    screw went in from there without a word. So the selector's numbers are the design's; a ref of
    query_geometry (it names its body) is the part's own, and so is a selector that finds exactly
    its element only that way (its numbers read off query_geometry)."""
    if isinstance(spec, dict) and spec.get("body"):
        return select(shape, spec, element), ""
    if place is None or place.isIdentity():
        return select(shape, spec, element), ""
    moved = shape.copy(False)
    moved.Placement = place.multiply(shape.Placement)
    failed = None
    try:
        names = select(moved, spec, element)
        if len(names) == 1:
            return names, ""
    except SelectionError as exc:
        names, failed = [], exc
    try:
        own = select(shape, spec, element)
    except SelectionError:
        own = []
    if len(own) == 1:
        return own, "The selector was read in the part's own coordinates (as query_geometry's)."
    if failed is not None:
        raise failed
    return names, ""


def _holds(body, shape):
    """Whether `shape` is the solid of the body or of one of its steps (the same OCC shape,
    wherever it is placed)."""
    for obj in [body] + list(getattr(body, "Group", []) or []):
        try:
            own = obj.Shape
            if not own.isNull() and own.isPartner(shape):
                return True
        except Exception:
            continue
    return False


def _check_body(shape, name):
    """A selector made for one body ("body", from query_geometry) used on another body's
    solid: refused, saying which body the tool works on. The tools pick on the active body,
    so without this a ref of Body2 rounded the matching edge of Body1, or picked nothing
    with no reason given. A shape that belongs to no body (a moved copy) is not refused."""
    if not isinstance(name, str) or not name:
        raise SelectionError("'body' must be the id of a body, got %r" % (name,))
    try:
        import FreeCAD as App

        docs = list(App.listDocuments().values())
    except Exception:  # (plain Python: nothing to check against)
        return
    bodies = []
    for doc in docs:
        named = doc.getObject(name)
        if named is not None and _holds(named, shape):
            return
        bodies += [o for o in doc.Objects if o.TypeId == "PartDesign::Body" and o.Name != name]
    owner = next((b for b in bodies if _holds(b, shape)), None)
    if owner is None:
        return
    raise SelectionError(
        'this selector was made for body %s (its "body"), but the tool works on body %s '
        '(%s): activate %s first (activate {"target": "%s"}), or query_geometry %s for '
        "a ref of its own" % (name, owner.Name, owner.Label, name, name, owner.Name)
    )


def _natural(name):
    digits = "".join(ch for ch in name if ch.isdigit())
    return (name.rstrip("0123456789"), int(digits) if digits else 0)


def count_hint(found, wanted, element, all_ok=True):
    """What to do when a selector picks `found` elements where `wanted` were asked (all_ok:
    the tool can take all of them too, with count)."""
    if not found:
        return (
            ". Nothing on the part matches it: query_geometry with fewer filters lists the %s "
            "there are (their type, size and where they are)" % element
        )
    take_all = (", or give count %d to take all of them" % found) if all_ok else ""
    return (
        ". Narrow it to %d (at, on_faces, radius, parallel or normal)%s: query_geometry with "
        "this selector lists each one with where it is" % (wanted, take_all)
    )


MOST_NAMES = 12  # (a gear's rim: 82 names in a refusal told an agent nothing)


def _shown(names):
    """The picked elements' names, the first few of a long list."""
    if len(names) <= MOST_NAMES:
        return ", ".join(names)
    return "%s and %d more" % (", ".join(names[:MOST_NAMES]), len(names) - MOST_NAMES)


def grouped_reasons(failed, most=4):
    """[(element, reason)] in words, one reason once with the elements it stopped ("Edge1,
    Edge2 and 3 more: Extrude2 is made after this sketch..."), at most `most` reasons."""
    order, by_reason = [], {}
    for sub, reason in failed:
        if reason not in by_reason:
            order.append(reason)
            by_reason[reason] = []
        by_reason[reason].append(sub)
    parts = []
    for reason in order[:most]:
        subs = by_reason[reason]
        names = ", ".join(subs[:3])
        if len(subs) > 3:
            names += " and %d more" % (len(subs) - 3)
        parts.append("%s: %s" % (names, reason))
    if len(order) > most:
        parts.append("%d more with other reasons" % sum(len(by_reason[r]) for r in order[most:]))
    return "; ".join(parts)


def _check_count(spec, result, element, shape=None):
    if "count" in spec and len(result) != spec["count"]:
        message = "selector %r picked %d %s, expected %d: %s" % (
            {k: v for k, v in spec.items() if k != "count"},
            len(result),
            element,
            spec["count"],
            _shown(result) or "nothing",
        )
        skipped = []
        if element == "edges" and shape is not None:
            try:
                skipped = [name for name, _why in left_out(shape)]
            except Exception:
                skipped = []
        if skipped:
            message += " (never picked: %s, degenerated edge%s: a point with no length)" % (
                ", ".join(skipped[:8]) + (", ..." if len(skipped) > 8 else ""),
                "" if len(skipped) == 1 else "s",
            )
        raise SelectionError(message + count_hint(len(result), spec["count"], element))
