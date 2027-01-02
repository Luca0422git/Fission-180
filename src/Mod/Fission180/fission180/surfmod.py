# SPDX-License-Identifier: LGPL-2.1-or-later
"""SURFACE > MODIFY on surface bodies (wave 6, surface-4): the document side, no Qt. The
dialogs (surfmod_ui.py), the SOLID tools that now take surface bodies (split, delete, move,
align, pattern, scale, press pull) and the golden-model builder (ai/ops/surface3_ops.py) all
call this module. The rules without FreeCAD are in surfmod_core.py.

The steps (PartDesign::FeaturePython in the surface body, each with its Fission180Type):
  SurfaceBlendFeature   Fillet / Chamfer of edges between two faces of a surface body
  SurfaceDeleteFeature  faces removed without healing (Delete on the SURFACE tab)
  SurfaceMergeFeature   adjacent faces on one surface merged into one face
  SurfacePressPullFeature  a face moved along its normal (offset), the faces around follow

Shapes: a step's BaseFeature.Shape and its own Shape are in the body's coordinates (as every
PartDesign step); picks are element names of the step before ("Edge7", "Face3") kept in a
LinkSub property, so picks.py follows them when earlier steps change.
"""

import math

import FreeCAD as App
import Part

from . import blend_beside, edge_faces, kernel_blend, kernel_offset
from . import bodies, warn
from . import surfmod_core as core
from .surfmod_core import NeedsPick, SurfaceModifyError  # noqa: F401 (re-exported)
from . import merge_faces as face_merge
from .i18n import tr

TYPE = "PartDesign::FeaturePython"
META = "Fission180SurfaceModify"
SAME = 1e-6
# where each pick was (a point inside it, body coordinates), to find it again when the step
# it was picked on is deleted from the timeline (QA: a Press Pull after a deleted Fillet)
MEMORY = "Fission180PickPoints"


# -- shapes ----------------------------------------------------------------------------------
def has_faces(shape):
    # (counted, not listed: listing 8,500 faces took 0.15 s, Move asked on every rebuild)
    try:
        return shape is not None and not shape.isNull() and shape.countElement("Face") > 0
    except Exception:
        return False


def is_open_shape(shape):
    """Faces and no solid: what a surface body holds."""
    try:
        return has_faces(shape) and shape.countElement("Solid") == 0
    except Exception:
        return False


def body_has_faces(body):
    """A body with something in it (a solid or a surface): what Move, Scale, Align and the
    patterns of bodies can work on."""
    try:
        return bodies.alive(body) and has_faces(body.Shape)
    except Exception:
        return False


def is_surface_body(body):
    """Fusion's surface body (surface.py owns the rule: faces and no solid)."""
    try:
        from . import surface

        return surface.is_surface_body(body)
    except Exception:
        return False


def sew(faces, tolerance=0.0):
    from . import surface_geom

    return surface_geom.sew(list(faces), tolerance)


def _result(shape, what):
    if shape is None or shape.isNull() or not shape.Faces:
        raise SurfaceModifyError(tr("{command} leaves no face of the body.", command=what))
    if not shape.isValid():
        fixed = shape.copy()
        try:
            fixed.fix(1e-7, 1e-7, 1e-4)
        except Exception:
            pass
        if not fixed.isValid():
            raise SurfaceModifyError(
                tr("{command} makes a broken surface here. Try other values or other picks.", command=what)
            )
        shape = fixed
    return shape


def element(shape, name):
    try:
        return shape.getElement(name)
    except Exception:
        raise SurfaceModifyError(
            tr("{element} no longer exists (an earlier step changed the body). Edit the step and pick "
            "again.", element=name)
        )


def faces_of_edge(shape, edge):
    try:
        return list(shape.ancestorsOfType(edge, Part.Face))
    except Exception:
        return []


def _index(items, item):
    for i, other in enumerate(items, start=1):
        if other.isSame(item):
            return i
    return 0


def edge_name(shape, edge):
    i = _index(shape.Edges, edge)
    return "Edge%d" % i if i else ""


def face_name(shape, face):
    i = _index(shape.Faces, face)
    return "Face%d" % i if i else ""


# -- Fillet / Chamfer --------------------------------------------------------------------------
def _tangent_at(edge, vertex):
    """The edge's direction leaving `vertex`."""
    p = vertex.Point
    first = (edge.valueAt(edge.FirstParameter) - p).Length
    last = (edge.valueAt(edge.LastParameter) - p).Length
    if first <= last:
        return edge.tangentAt(edge.FirstParameter)
    return edge.tangentAt(edge.LastParameter) * -1.0


def tangent_chain(shape, edges):
    """The picked edges plus every edge between two faces that continues one of them
    smoothly (Fusion's Tangent Chain)."""
    found = [e for e in edges]
    queue = list(edges)
    while queue:
        edge = queue.pop()
        for vertex in edge.Vertexes:
            try:
                others = shape.ancestorsOfType(vertex, Part.Edge)
            except Exception:
                others = []
            for other in others:
                if any(other.isSame(f) for f in found):
                    continue
                if len(faces_of_edge(shape, other)) != 2:
                    continue
                try:
                    a = _tangent_at(edge, vertex)
                    b = _tangent_at(other, vertex)
                except Exception:
                    continue
                if a.Length < SAME or b.Length < SAME:
                    continue
                if a.getAngle(b) > math.pi - math.radians(1.0):  # one runs on into the other
                    found.append(other)
                    queue.append(other)
    return found


def blend_edges(shape, names, tangent=True):
    """The edges (of `shape`) a surface fillet / chamfer rounds; refused with the reason."""
    if not names:
        raise NeedsPick(tr("Select edges of a surface body: each between two of its faces."))
    edges = [element(shape, n) for n in names]
    for edge in edges:
        owners = faces_of_edge(shape, edge)
        if len(owners) < 2:
            raise SurfaceModifyError(
                tr("That edge is on the outside of the surface (it touches one face): there is "
                "nothing to round. Fillet an edge between two faces of one body; two separate "
                "surface bodies are stitched first (Stitch), as in Fusion.")
            )
    if tangent:
        edges = tangent_chain(shape, edges)
    return edges


def _blended(shape, edges, kind, options):
    sizes = _sizes(shape, edges, kind, options)
    items = [(edge_faces.edge_number(shape, edge), sizes[0], sizes[-1]) for edge in edges]
    if kind == "surface_fillet":
        return blend_beside.made("fillet", shape, items, lambda: shape.makeFillet(*sizes, edges))
    return blend_beside.made("chamfer", shape, items, lambda: shape.makeChamfer(*sizes, edges))


def _sizes(shape, edges, kind, options):
    """One radius or distance, or two."""
    if kind == "surface_fillet" and options.get("radius_type") == "variable":
        # Fusion's Variable radius: Radius at each edge's start, End Radius at its end
        return float(options["radius"]), float(options["radius2"])
    if kind == "surface_fillet" and options.get("radius_type") == "chord":
        r1, r2 = chord_radii(shape, edges, float(options["radius"]))
        return (r1,) if abs(r1 - r2) <= 1e-9 * max(1.0, r1) else (r1, r2)
    if kind == "surface_fillet":
        return (float(options["radius"]),)
    d1, d2 = core.chamfer_distances(options)
    return (d1,) if abs(d1 - d2) < 1e-9 else (d1, d2)


def blend_shape(shape, names, kind, options):
    """The surface `shape` with its edges `names` rounded (kind "surface_fillet") or
    bevelled ("surface_chamfer")."""
    options = core.with_defaults(kind, options)
    core.check_values(kind, options)
    edges = blend_edges(shape, names, bool(options.get("tangent_chain", True)))
    try:
        with kernel_blend.whole(shape):
            made = _blended(shape, edges, kind, options)
    except Exception as exc:
        warn("%s: the kernel refused it: %s" % (kind, _text(exc)))
        raise SurfaceModifyError(
            tr("The radius is too big for the faces around the edge. Try a smaller radius.")
            if kind == "surface_fillet"
            else tr("The distance is too big for the faces around the edge. Try a smaller distance.")
        )
    if made.isNull() or not made.Faces:
        raise SurfaceModifyError(tr("The edges could not be rounded here. Try a smaller size."))
    if len(made.Faces) <= len(shape.Faces) - 1:
        raise SurfaceModifyError(tr("The size is too big: faces would disappear. Try smaller."))
    result = sew(made.Faces) if not made.Shells or made.ShapeType == "Compound" else made
    return _result(result, core.TITLES[kind])


def chord_radii(shape, edges, chord):
    """Fusion's Chord Length fillet: the radius at the start and at the end of the edges
    that gives the round that chord there (from the angle between the two faces' normals,
    core.chord_radius). Edges whose faces meet at one angle (a box's) get one radius, so the
    chord is exact all along; one edge whose angle changes gets the radius changing evenly
    from its start to its end (exact at both ends). Several edges at different angles are
    refused: OpenCASCADE takes one radius law for all the edges of a fillet."""
    radii = []
    for edge in edges:
        ends = []
        for param in (edge.FirstParameter, edge.LastParameter):
            point = edge.valueAt(param)
            normals = []
            for face in faces_of_edge(shape, edge):
                u, v = face.Surface.parameter(point)
                normals.append(App.Vector(face.normalAt(u, v)))
            if len(normals) != 2:
                raise SurfaceModifyError(tr("Pick edges between two faces of the surface body."))
            ends.append(core.chord_radius(chord, normals[0].getAngle(normals[1])))
        radii.append(tuple(ends))
    first = radii[0]
    if all(abs(a - first[0]) <= 1e-7 * max(1.0, first[0]) for pair in radii for a in pair):
        return first[0], first[0]
    if len(radii) == 1:
        return first
    raise SurfaceModifyError(
        tr("With Chord Length the radius follows the angle between the faces, and these edges "
        "meet their faces at different angles. Round them in separate fillets, or use Constant.")
    )


def _text(exc):
    text = str(exc).strip()
    return text if text and "unknown" not in text.lower() else tr("no reason given")


# -- Delete without healing ---------------------------------------------------------------------
def remove_faces(shape, names):
    """Fusion's Delete on the SURFACE tab: the faces go, the hole stays (a solid becomes an
    open surface). The faces left are sewn where they still meet."""
    if not names:
        raise NeedsPick(tr("Select the faces to delete."))
    picked = [element(shape, n) for n in names]
    rest = [f.copy() for f in shape.Faces if not any(f.isSame(p) for p in picked)]
    if len(rest) == len(shape.Faces):
        raise SurfaceModifyError(tr("None of the picked faces is on the body."))
    if not rest:
        raise SurfaceModifyError(
            tr("That would delete every face of the body. Delete the body instead (select it in "
            "the browser, then Delete).")
        )
    return _result(sew(rest), tr("Delete Face"))


# -- Merge -------------------------------------------------------------------------------------
def _unify(shape):
    try:
        return face_merge._unify(shape)
    except Exception:
        return face_merge.refined(shape)


def merge_faces(shape, names):
    """Fusion's Merge: picked adjacent faces of one surface body become one face where they
    lie on one surface. Returns (shape, the dialog's message)."""
    picked = [element(shape, n) for n in names]
    if len(picked) < 2:
        raise NeedsPick(tr("Select two or more faces next to each other on one surface body."))
    from . import surface_geom

    group = sew(picked)
    if len(surface_geom.shells_or_faces(group)) > 1:
        raise SurfaceModifyError(tr("The picked faces must touch each other (share edges)."))
    merged = _unify(group)
    smooth = len(merged.Faces) >= len(picked) and _meet_smoothly(group)
    message = core.merge_outcome(len(picked), len(merged.Faces), smooth)
    if smooth:
        merged, deviation = _refit(group)
        message = core.merge_refit_message(len(picked), deviation, group.BoundBox.DiagonalLength)
    rest = [f.copy() for f in shape.Faces if not any(f.isSame(p) for p in picked)]
    result = sew(rest + [f.copy() for f in merged.Faces])
    return _result(result, tr("Merge")), message


def _meet_smoothly(group, degrees=1.0):
    """True when every edge two of the faces share is smooth: the faces' normals agree along
    it (tangent faces), so one surface can run through them."""
    limit = math.cos(math.radians(degrees))
    shared = 0
    for edge in group.Edges:
        owners = faces_of_edge(group, edge)
        if len(owners) != 2:
            continue
        shared += 1
        for frac in (0.2, 0.5, 0.8):
            point = edge.valueAt(
                edge.FirstParameter + frac * (edge.LastParameter - edge.FirstParameter)
            )
            normals = []
            for face in owners:
                try:
                    u, v = face.Surface.parameter(point)
                    normals.append(App.Vector(face.normalAt(u, v)).normalize())
                except Exception:
                    return False
            if abs(normals[0].dot(normals[1])) < limit:
                return False
    return shared > 0


def _refit(group):
    """One face through faces that meet smoothly: filled inside their outer boundary,
    through points sampled on them. Returns (face, how far it is from them at most)."""
    from . import surface_geom

    free = surface_geom.free_edges(group)
    points = []
    for face in group.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        for i in range(1, 6):
            for j in range(1, 6):
                point = face.valueAt(u0 + (u1 - u0) * i / 6.0, v0 + (v1 - v0) * j / 6.0)
                try:
                    if face.isInside(point, 1e-6, True):
                        points.append(point)
                except Exception:
                    continue
    try:
        filled = surface_geom.patch([(e, None) for e in free], "connected", points=points)
    except Exception as exc:
        raise SurfaceModifyError(
            tr("These faces cannot be refitted as one surface ({error}). Merge fewer faces.", error=_text(exc))
        )
    if len(filled.Faces) != 1:
        raise SurfaceModifyError(
            tr("These faces have a hole between them: Merge them in pieces around it.")
        )
    face = filled.Faces[0]
    deviation = 0.0
    for point in points:
        deviation = max(deviation, face.distToShape(Part.Vertex(point))[0])
    if group.Faces:  # keep the side the faces had
        ref = group.Faces[0]
        u0, u1, v0, v1 = ref.ParameterRange
        mid = ref.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        before = ref.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        u, v = face.Surface.parameter(mid)
        if App.Vector(face.normalAt(u, v)).dot(before) < 0:
            face.reverse()
    return face, deviation


# -- Press Pull on a surface face ---------------------------------------------------------------
def _plane_of(face):
    if not _is_flat(face):
        raise SurfaceModifyError(
            tr("Fission 180 pushes or pulls flat faces of a surface body. For a curved face use "
            "Offset (SURFACE > CREATE), or Move.")
        )
    u0, u1, v0, v1 = face.ParameterRange
    normal = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    return face.CenterOfMass, App.Vector(normal).normalize()


def _into(face, edge, point):
    """The direction from `point` on `edge` into `face` (in the face, square to the edge)."""
    from . import surface_geom

    u = edge.Curve.parameter(point)
    try:
        u = edge.parameterAt(Part.Vertex(point))
    except Exception:
        pass
    tangent = edge.tangentAt(u)
    return surface_geom.away_in_face(face, edge, point, tangent) * -1.0  # (away: out of it)


def _keep_side(pieces, origin, normal, sign):
    kept = []
    for piece in pieces:
        try:
            c = piece.CenterOfMass
        except Exception:
            c = piece.BoundBox.Center
        if (c - origin).dot(normal) * sign > SAME:
            kept.append(piece)
    return kept


def _trim(face, origin, normal, sign, around):
    """`face` cut back to the plane (origin, normal): the part on the `sign` side stays."""
    import BOPTools.SplitAPI as split_api

    size = max(around.BoundBox.DiagonalLength, 1.0) * 4.0
    plane = Part.Plane(origin, normal)
    u, v = plane.parameter(face.CenterOfMass)
    cutter = plane.toShape(u - size, u + size, v - size, v + size)
    try:
        pieces = split_api.slice(face, [cutter], "Split").Faces
    except Exception as exc:
        raise SurfaceModifyError(tr("A face next to it cannot be cut back ({error}).", error=_text(exc)))
    kept = _keep_side(pieces, origin, normal, sign)
    if not kept:
        raise SurfaceModifyError(
            tr("That is further than the faces next to it reach: they would disappear. Use a "
            "smaller distance.")
        )
    return kept


def press_pull(shape, names, distance):
    """The surface `shape` with its faces `names` moved by `distance` along their
    normals (Fusion's Press Pull / Offset Face on a surface body). The faces around a picked
    face follow it. Two ways, the first that applies:
      - flat polygons around it (a box, a tray with slanted walls): every corner of the face
        slides along the edge that leaves it until it reaches the moved plane, and the faces
        around are the same polygons with those corners moved (exact);
      - faces that run along the move (an extruded wall, round or flat, under a lid): each
        grows by a band or is cut back to the moved face.
    One curved face (a round wall) is offset by the distance, the faces around it that run
    along the move (the floor of a cup) grow or are cut back the same way.
    Refused with the reason otherwise (OpenCASCADE's Python API has no face offset for open
    bodies)."""
    core.check_values("surface_press_pull", {"distance": distance})
    d = float(distance)
    if not names:
        raise NeedsPick(tr("Select a face of a surface body."))
    picked = [element(shape, n) for n in names]
    if any(not _is_flat(f) for f in picked):
        if len(picked) > 1:
            raise SurfaceModifyError(tr("Push or pull one curved face at a time."))
        return _result(_offset_curved(shape, picked[0], d), tr("Press Pull"))
    planes = [_plane_of(f) for f in picked]
    normal0 = planes[0][1]
    if any(n.getAngle(normal0) > 1e-6 for _o, n in planes[1:]):
        try:
            return _result(_move_planes(shape, picked, planes, d), tr("Press Pull"))
        except _NotPolygons:
            raise SurfaceModifyError(
                tr("Faces that face different ways move together only among flat faces with "
                "straight edges (like the walls of a box). Push or pull them one at a time.")
            )
    try:
        return _result(_slide_corners(shape, picked, planes, d), tr("Press Pull"))
    except _NotPolygons:
        pass
    if len(picked) == 1 and _meets_at_angle(shape, picked[0], planes[0][1]):
        origin, n = planes[0]
        return _result(_retrim(shape, picked[0], origin, n, d), tr("Press Pull"))
    moved = []
    for face, (_origin, n) in zip(picked, planes):
        copy = face.copy()
        copy.translate(n * d)
        moved.append(copy)
    changed = {}  # index of a neighbour face -> its new faces
    order = []
    for face, (origin, n) in zip(picked, planes):
        for edge in face.Edges:
            owners = [
                f
                for f in faces_of_edge(shape, edge)
                if not f.isSame(face) and not any(f.isSame(p) for p in picked)
            ]
            for other in owners:
                key = _index(shape.Faces, other)
                current = changed.get(key)
                if current is None:
                    current = [other.copy()]
                    order.append(key)
                mid = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                for frac in (0.25, 0.5, 0.75):
                    p = edge.valueAt(
                        edge.FirstParameter + frac * (edge.LastParameter - edge.FirstParameter)
                    )
                    uv = other.Surface.parameter(p)
                    if abs(App.Vector(other.normalAt(*uv)).dot(n)) > 1e-4:
                        raise SurfaceModifyError(
                            tr("The faces around it do not run along the pull (they meet it at an "
                            "angle). Fission 180 can push or pull a surface face when the faces "
                            "next to it run along the move, like the walls under a lid. Use "
                            "Offset (SURFACE > CREATE) or Move instead.")
                        )
                into = _into(other, edge, mid)
                action = core.press_pull_action(into.dot(n), d)
                if action == "extend":
                    band = edge.copy().extrude(n * d)
                    current = _join_band(current, band)
                else:
                    sign = 1.0 if into.dot(n) > 0 else -1.0
                    target = origin + n * d
                    trimmed = []
                    for piece in current:
                        trimmed += _trim(piece, target, n, sign, shape)
                    current = trimmed
                changed[key] = current
    faces = []
    for i, f in enumerate(shape.Faces, start=1):
        if any(f.isSame(p) for p in picked):
            continue
        if i in changed:
            faces += changed[i]
        else:
            faces.append(f.copy())
    faces += moved
    result = sew(faces)
    from . import surface_geom

    if len(surface_geom.free_edges(result)) > len(surface_geom.free_edges(shape)) + 4 * len(picked):
        raise SurfaceModifyError(
            tr("The moved face no longer meets the faces around it. Try a smaller distance.")
        )
    return _result(result, tr("Press Pull"))


class _NotPolygons(Exception):
    """The faces around are not all flat polygons: the band / trim way is tried instead."""


def _is_line(edge):
    """A straight edge (a line, or a spline that runs straight: a tapered extrusion's)."""
    try:
        if edge.Curve.TypeId in ("Part::GeomLine", "Part::GeomLineSegment"):
            return True
        ends = [v.Point for v in edge.Vertexes]
        return len(ends) == 2 and abs(edge.Length - (ends[1] - ends[0]).Length) < 1e-7
    except Exception:
        return False


def _is_flat(face):
    if face.Surface.TypeId == "Part::GeomPlane":
        return True
    try:
        return face.findPlane(1e-7) is not None
    except Exception:
        return False


def _is_polygon(face):
    return len(face.Wires) == 1 and all(_is_line(e) for e in face.Edges) and _is_flat(face)


def _slide_corners(shape, picked, planes, d):
    """Press Pull of flat faces among flat polygons: each corner of a picked face slides
    along the one edge that leaves it (along the normal when none does) to the moved plane;
    every face with a moved corner is rebuilt as the same polygon. Raises _NotPolygons when
    the faces involved are not flat polygons."""
    picked_edges = [e for f in picked for e in f.Edges]
    moved = {}
    for face, (origin, n) in zip(picked, planes):
        if not _is_polygon(face):
            raise _NotPolygons()
        target = origin + n * d
        for vertex in face.Vertexes:
            leaving = [
                e
                for e in shape.ancestorsOfType(vertex, Part.Edge)
                if not any(e.isSame(x) for x in picked_edges)
            ]
            if len(leaving) > 1 or (leaving and not _is_line(leaving[0])):
                raise _NotPolygons()
            start = vertex.Point
            if not leaving:
                new = start + n * d
            else:
                ends = [v.Point for v in leaving[0].Vertexes]
                other = ends[1] if (ends[0] - start).Length < 1e-7 else ends[0]
                along = other - start
                across = along.dot(n)
                if abs(across) < 1e-9 * max(along.Length, 1.0):
                    raise _NotPolygons()  # an edge in the face's plane: the band way
                t = (target - start).dot(n) / across
                if t >= 1.0 - 1e-7:
                    raise SurfaceModifyError(
                        tr("That is further than the faces next to it reach: they would "
                        "disappear. Use a smaller distance.")
                    )
                new = start + along * t
            key = vertex.hashCode()
            if key in moved and (moved[key] - new).Length > 1e-7:
                raise SurfaceModifyError(tr("Two picked faces share a corner that cannot follow both."))
            moved[key] = new
    faces = []
    for face in shape.Faces:
        if not any(v.hashCode() in moved for v in face.Vertexes):
            faces.append(face.copy())
            continue
        if not _is_polygon(face):
            raise _NotPolygons()
        points = [moved.get(v.hashCode(), v.Point) for v in face.OuterWire.OrderedVertexes]
        try:
            new = Part.Face(Part.makePolygon(points + [points[0]]))
        except Exception:
            raise SurfaceModifyError(tr("A face around it would fold over. Use a smaller distance."))
        if new.Area < 1e-9 or not new.isValid():
            raise SurfaceModifyError(tr("A face around it would vanish. Use a smaller distance."))
        u0, u1, v0, v1 = face.ParameterRange
        before = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        u0, u1, v0, v1 = new.ParameterRange
        if new.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).dot(before) < 0:
            new.reverse()  # each face keeps its side (its normal)
        faces.append(new)
    return sew(faces)


TANGENT_NEIGHBOUR = (
    tr("A face next to it meets it smoothly (tangent), so it cannot follow the move. "
    "Change that face itself (a fillet: its radius), or use Offset (SURFACE > CREATE).")
)


def _tangent_neighbour(shape, face, n):
    """True when a face next to `face` meets it smoothly (a fillet): it runs on from the
    shared edge square to the normal `n`, so it cannot be carried on to the moved plane."""
    for edge in face.Edges:
        for other in faces_of_edge(shape, edge):
            if other.isSame(face):
                continue
            try:
                into = _into(other, edge, _edge_mid(edge))
                if abs(into.dot(n)) < 1e-3:
                    return True
            except Exception:
                continue
    return False


def _meets_at_angle(shape, face, n):
    """True when a face next to `face` does not run along its normal `n` at their shared
    edge (the band / trim way cannot be used)."""
    for edge in face.Edges:
        for other in faces_of_edge(shape, edge):
            if other.isSame(face):
                continue
            for frac in (0.25, 0.5, 0.75):
                p = edge.valueAt(
                    edge.FirstParameter + frac * (edge.LastParameter - edge.FirstParameter)
                )
                try:
                    uv = other.Surface.parameter(p)
                    if abs(App.Vector(other.normalAt(*uv)).dot(n)) > 1e-4:
                        return True
                except Exception:
                    return True
    return False


def _retrim(shape, face, origin, n, d):
    """Press Pull of one flat face whose neighbours meet it at an angle (the flat top of a
    cone, of a drafted wall): each neighbour is carried on past their shared edge (its own
    surface, `surface_geom.extend`) or cut back, to the moved plane; the moved face is the
    piece of that plane they close round. The face must be closed round by its neighbours
    (no open edge); a neighbour that meets it tangentially is refused (it would not follow)."""
    import BOPTools.SplitAPI as split_api

    from . import surface_geom

    target = origin + n * d
    size = max(shape.BoundBox.DiagonalLength, 1.0) * 4.0 + abs(d)
    plane = Part.Plane(target, n)
    u, v = plane.parameter(target)
    cutter = plane.toShape(u - size, u + size, v - size, v + size)
    neighbours = {}
    for edge in face.Edges:
        owners = [f for f in faces_of_edge(shape, edge) if not f.isSame(face)]
        if len(owners) != 1:
            if _tangent_neighbour(shape, face, n):  # the real reason (QA: a wall by a fillet)
                raise SurfaceModifyError(TANGENT_NEIGHBOUR)
            raise SurfaceModifyError(
                tr("That face has an open edge, and the faces next to it meet it at an angle: "
                "Fission 180 cannot tell where its open edge should go. Use Offset (SURFACE > "
                "CREATE) or Move instead.")
            )
        key = _index(shape.Faces, owners[0])
        neighbours.setdefault(key, (owners[0], []))[1].append(edge)
    rebuilt = {}
    rim = []
    for key, (other, edges) in neighbours.items():
        edge = edges[0]
        mid = _edge_mid(edge)
        into = _into(other, edge, mid)
        if abs(into.dot(n)) < 1e-3:
            raise SurfaceModifyError(TANGENT_NEIGHBOUR)
        grown = other
        if core.press_pull_action(into.dot(n), d) == "extend":
            reach = abs(d) / abs(into.dot(n)) * 1.5 + 1.0
            try:
                grown = _carry_on(other, edges, reach)
            except Exception as exc:
                raise SurfaceModifyError(
                    tr("A face next to it cannot be carried on that far ({error}).", error=_text(exc))
                )
        try:
            pieces = open_pieces(split_api.slice(grown, [cutter], "Split"))
        except Exception as exc:
            raise SurfaceModifyError(tr("A face next to it cannot be cut ({error}).", error=_text(exc)))
        # the neighbour keeps what lies on its own side of the moved plane (it runs from the
        # shared edge that way)
        kept = _keep_side(pieces, target, n, -1.0 if into.dot(n) < 0 else 1.0)
        if not kept:
            raise SurfaceModifyError(
                tr("That is further than the faces next to it reach: they would disappear. Use a "
                "smaller distance.")
            )
        rebuilt[key] = [f for p in kept for f in p.Faces]
        for f in rebuilt[key]:
            rim += [e for e in f.Edges if _on_plane(e, target, n)]
    try:
        groups = Part.sortEdges(rim, 1e-5)
        wires = [Part.Wire(g) for g in groups]
        top = Part.makeFace(wires, "Part::FaceMakerBullseye")
        top = top.Faces[0]
    except Exception as exc:
        raise SurfaceModifyError(
            tr("The faces next to it do not close round the moved face ({error}). Try a smaller "
            "distance.", error=_text(exc))
        )
    u0, u1, v0, v1 = top.ParameterRange
    if top.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).dot(n) < 0:
        top.reverse()
    faces = []
    for i, f in enumerate(shape.Faces, start=1):
        if f.isSame(face):
            continue
        faces += rebuilt.get(i, [f.copy()])
    faces.append(top)
    # (no UnifySameDomain here: it would also merge faces the user split on purpose; a
    # cone's or a cylinder's neighbour is carried on as one face already, _carry_on)
    result = sew(faces)
    if len(surface_geom.free_edges(result)) > len(surface_geom.free_edges(shape)):
        raise SurfaceModifyError(
            tr("The moved face no longer meets the faces around it. Try a smaller distance.")
        )
    return result


def replace_open(shape, sources, target):
    """Fusion's Replace Face on a surface body (SURFACE > MODIFY > Replace Face, surface-4):
    the source faces (one face, or touching faces: a floor with the fillets round it, Tangent
    Chain) go, each face round them is carried on along its own surface or cut back to the
    target's plane, and the piece of that plane they close round takes their place. A flat
    target is taken as its whole plane; a curved one as Replace Face takes it on solids (a
    cylinder or a ball whole, another surface a quarter bigger:
    replace_face.target_surface), see _replace_curved. The source faces must be closed round
    by other faces. Raises SurfaceModifyError with the reason."""
    import BOPTools.SplitAPI as split_api

    if not sources:
        raise NeedsPick(tr("Select the face to replace."))
    group = list(sources)
    face = group[0]
    neighbours = _ring(shape, group)
    if not _is_flat(target):
        return _replace_curved(shape, group, target, neighbours)
    origin, n = target.CenterOfMass, _plane_of(target)[1]
    size = max(shape.BoundBox.DiagonalLength, target.BoundBox.DiagonalLength, 1.0) * 4.0
    plane = Part.Plane(origin, n)
    u, v = plane.parameter(face.CenterOfMass)
    cutter = plane.toShape(u - size, u + size, v - size, v + size)
    if len(group) == 1 and _is_flat(face):
        if all(abs((p.Point - origin).dot(n)) < 1e-7 for p in face.Vertexes):
            raise SurfaceModifyError(tr("That face already lies on the target."))
    rebuilt, rim = {}, []
    for key, (other, edges) in neighbours.items():
        reach, crossing = 1.0, False
        for edge in edges:
            for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
                p = edge.valueAt(
                    edge.FirstParameter + frac * (edge.LastParameter - edge.FirstParameter)
                )
                into = _into(other, edge, p)
                if abs(into.dot(n)) < 1e-3:
                    continue  # (a round end that turns along the target)
                crossing = True
                reach = max(reach, abs((p - origin).dot(n)) / abs(into.dot(n)) * 1.5 + 1.0)
        if not crossing:
            raise SurfaceModifyError(
                tr("A face next to it runs along the target (or meets the face smoothly), so it "
                "can never meet the target. Pick a target across the faces round it, or the "
                "smooth faces too (Tangent Chain).")
            )
        try:
            grown = _carry_on(other, edges, reach)
            pieces = open_pieces(split_api.slice(grown, [cutter], "Split"))
        except Exception as exc:
            raise SurfaceModifyError(
                tr("A face next to it cannot be carried on to the target ({error}).", error=_text(exc))
            )
        shared = [v for e in edges for v in e.Vertexes]
        far = [x.Point for x in other.Vertexes if not any(x.isSame(y) for y in shared)] or [
            other.CenterOfMass
        ]
        side = max(far, key=lambda p: abs((p - origin).dot(n)))
        sign = 1.0 if (side - origin).dot(n) > 0 else -1.0
        kept = _keep_side(pieces, origin, n, sign)
        if not kept:
            raise SurfaceModifyError(
                tr("The target lies beyond the faces round it: they would disappear. Pick a "
                "target nearer the face.")
            )
        rebuilt[key] = [f for p in kept for f in p.Faces]
        for f in rebuilt[key]:
            rim += [e for e in f.Edges if _on_plane(e, origin, n)]
    try:
        wires = [Part.Wire(g) for g in Part.sortEdges(rim, 1e-5)]
        new = Part.makeFace(wires, "Part::FaceMakerBullseye").Faces[0]
    except Exception as exc:
        raise SurfaceModifyError(
            tr("The faces round it do not close round a piece of the target ({error}). Try another "
            "target.", error=_text(exc))
        )
    u0, u1, v0, v1 = face.ParameterRange
    before = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    u0, u1, v0, v1 = new.ParameterRange
    if new.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).dot(before) < 0:
        new.reverse()
    return _rebuilt(shape, group, rebuilt, new)


def _ring(shape, group):
    """The faces round a group of touching faces: {index: (face, [the edges it shares with
    the group])}. Raises when the group has an open edge (no face there to follow)."""
    neighbours = {}
    for face in group:
        for edge in face.Edges:
            inside = [f for f in faces_of_edge(shape, edge) if any(f.isSame(g) for g in group)]
            owners = [f for f in faces_of_edge(shape, edge) if not any(f.isSame(g) for g in group)]
            if len(inside) > 1 and not owners:
                continue  # between two of the picked faces
            if len(owners) != 1:
                raise SurfaceModifyError(
                    tr("That face has an open edge: Fission 180 cannot tell where it should go on "
                    "the target. Pick a face with faces all round it, or use Extend and Trim.")
                )
            key = _index(shape.Faces, owners[0])
            entry = neighbours.setdefault(key, (owners[0], []))
            if not any(edge.isSame(e) for e in entry[1]):
                entry[1].append(edge)
    if not neighbours:
        raise SurfaceModifyError(tr("Those faces have no faces round them to follow the target."))
    return neighbours


def _rebuilt(shape, group, rebuilt, new):
    """`shape` with the faces of `group` gone, the faces round them `rebuilt` (index ->
    faces) and the face `new` in their place, sewn; refused when it no longer closes."""
    from . import surface_geom

    faces = []
    for i, f in enumerate(shape.Faces, start=1):
        if any(f.isSame(g) for g in group):
            continue
        faces += rebuilt.get(i, [f.copy()])
    faces.append(new)
    result = sew(faces)
    if len(surface_geom.free_edges(result)) > len(surface_geom.free_edges(shape)):
        raise SurfaceModifyError(
            tr("The new face does not meet the faces round it. Try another target.")
        )
    return result


def _replace_curved(shape, group, target, neighbours):
    """Replace Face on a surface body onto a curved target: each face round the source face
    is carried on past their shared edges far enough to cross the target, cut by it and kept
    from its far side up to the target; the piece of the target they close round takes the
    source face's place."""
    import BOPTools.SplitAPI as split_api

    from . import replace_face

    face = group[0]
    size = max(shape.BoundBox.DiagonalLength, target.BoundBox.DiagonalLength, 1.0) * 3.0
    try:
        cutter = replace_face.target_surface(target, shape, size)
    except Exception as exc:
        raise SurfaceModifyError(tr("That target cannot be used ({error}).", error=_text(exc)))
    if cutter is None or cutter.isNull():
        raise SurfaceModifyError(tr("That target cannot be carried on far enough. Pick another."))
    rebuilt, kept_all = {}, []
    for key, (other, edges) in neighbours.items():
        gap = max(_gap(Part.Vertex(_edge_mid(e)), cutter) for e in edges)
        gap = max([gap] + [_gap(v, cutter) for e in edges for v in e.Vertexes])
        reach = gap * 3.0 + 1.0
        try:
            grown = _carry_on(other, edges, reach)
            pieces = open_pieces(split_api.slice(grown, [cutter], "Split"))
        except Exception as exc:
            raise SurfaceModifyError(
                tr("A face next to it cannot be carried on to the target ({error}).", error=_text(exc))
            )
        shared = [v for e in edges for v in e.Vertexes]
        far = [x for x in other.Vertexes if not any(x.isSame(y) for y in shared)]
        if not far:
            raise SurfaceModifyError(tr("A face next to it has no edge away from the face."))
        anchor = max(far, key=lambda x: min(_gap(x, g) for g in group))
        kept = [p for p in pieces if _gap(anchor, p) < 1e-6]
        if not kept:
            raise SurfaceModifyError(
                tr("The target lies beyond the faces round it: they would disappear. Pick a "
                "target nearer the face.")
            )
        rebuilt[key] = [f for p in kept for f in p.Faces]
        kept_all += rebuilt[key]
    new = _face_on(cutter, kept_all)
    u0, u1, v0, v1 = face.ParameterRange
    before = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    u0, u1, v0, v1 = new.ParameterRange
    if new.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).dot(before) < 0:
        new.reverse()
    return _rebuilt(shape, group, rebuilt, new)


def _face_on(cutter, walls):
    """The piece of the target surface `cutter` closed round by the faces `walls` (their
    edges that lie on it): a face made on the target's own surface through those edges."""
    rim = []
    for f in walls:
        for e in f.Edges:
            points = [Part.Vertex(v.Point) for v in e.Vertexes] + [Part.Vertex(_edge_mid(e))]
            if all(_gap(x, cutter) < 1e-6 for x in points):
                rim.append(e)
    try:
        groups = Part.sortEdges(rim, 1e-5)
    except Exception:
        groups = []
    if len(groups) != 1:
        raise SurfaceModifyError(
            tr("The faces round it do not close round one piece of the target. Pick a target "
            "that crosses all of them.")
        )
    wire = Part.Wire(groups[0])
    surface = cutter.Faces[0].Surface
    for candidate in (wire, wire.reversed()):
        try:
            made = Part.Face(surface, candidate)
            made.validate()
        except Exception:
            continue
        if made.isValid() and 1e-9 < made.Area < cutter.Area:
            return made
    raise SurfaceModifyError(
        tr("No face can be made on the target round the faces next to it. Try another target.")
    )


def _carry_on(face, edges, reach):
    """`face` carried on past its `edges` by `reach` along its own surface: exactly, as one
    face, when the face is its surface's parameter rectangle and the edges lie across its
    length (a cone's or a cylinder's circle, a flat rectangle's side); else
    `surface_geom.extend` (Natural, else Tangent bands)."""
    from . import surface_geom

    surface = face.Surface
    if surface.TypeId in (
        "Part::GeomCone",
        "Part::GeomCylinder",
        "Part::GeomPlane",
        "Part::GeomSurfaceOfExtrusion",
    ):
        try:
            u0, u1, v0, v1 = face.ParameterRange
            whole = surface.toShape(u0, u1, v0, v1)
            if abs(whole.Area - face.Area) < 1e-7 * max(1.0, face.Area):
                lo, hi = v0, v1
                for edge in edges:
                    _u, v = surface.parameter(_edge_mid(edge))
                    if abs(v - v0) < 1e-7:
                        lo = v0 - reach
                    elif abs(v - v1) < 1e-7:
                        hi = v1 + reach
                    else:
                        raise ValueError("not across")  # no-tr (caught here)
                if surface.TypeId == "Part::GeomCone":
                    apex = -surface.Radius / math.sin(surface.SemiAngle)
                    if v0 > apex:
                        lo = max(lo, apex + 1e-6)
                    else:
                        hi = min(hi, apex - 1e-6)
                grown = surface.toShape(u0, u1, lo, hi)
                if face.Orientation == "Reversed":
                    grown.reverse()
                return grown
        except Exception:
            pass
    return surface_geom.extend(face, edges, reach, "natural")


def _on_plane(edge, origin, n):
    try:
        points = [v.Point for v in edge.Vertexes] + [_edge_mid(edge)]
        return all(abs((p - origin).dot(n)) < 1e-6 for p in points)
    except Exception:
        return False


def _move_planes(shape, picked, planes, d):
    """Press Pull of flat faces that face different ways (two walls of a box at once), as
    Fusion's Offset Face: each picked plane moves `d` along its own normal and every corner
    of a picked face goes where the planes of its faces meet again. A corner on the open
    edge of a face that stays slides along that edge (as for one face); a corner between
    moved faces only stays in the plane of the open edges there (an open box's rim stays
    flat), else on their lines (each moves with its face). Every face with a moved corner is
    rebuilt as the same polygon. Raises _NotPolygons when a face involved is not a flat
    polygon or a corner is not fixed by its faces."""
    corners = {}
    for face in picked:
        if not _is_polygon(face):
            raise _NotPolygons()
        for vertex in face.Vertexes:
            corners[vertex.hashCode()] = vertex
    moved = {}
    for key, vertex in corners.items():
        rows, extra, open_dirs = [], [], []
        for f in shape.ancestorsOfType(vertex, Part.Face):
            if not _is_flat(f):
                raise _NotPolygons()
            origin, n = _plane_of(f)
            shift = d if any(f.isSame(p) for p in picked) else 0.0
            rows.append((n, n.dot(origin) + shift))
        for e in shape.ancestorsOfType(vertex, Part.Edge):
            owners = faces_of_edge(shape, e)
            if len(owners) != 1:
                continue
            if not _is_line(e):
                raise _NotPolygons()
            ends = [v.Point for v in e.Vertexes]
            open_dirs.append((ends[1] - ends[0]).normalize())
            square = _plane_of(owners[0])[1].cross(ends[1] - ends[0])
            if square.Length < 1e-12:
                raise _NotPolygons()
            square.normalize()
            # the plane through the open edge square to its face: it holds the face's
            # normal, so it stays where it is when the face moves
            moves = any(owners[0].isSame(p) for p in picked)
            (extra if moves else rows).append((square, square.dot(vertex.Point)))
        point = _meet(rows)
        rim = open_dirs[0].cross(open_dirs[1]) if len(open_dirs) == 2 else None
        if point is None and rim is not None and rim.Length > 1e-6:
            rim.normalize()
            point = _meet(rows + [(rim, rim.dot(vertex.Point))])
        if point is None:
            point = _meet(rows + extra)
        if point is None:
            raise _NotPolygons()
        moved[key] = point
    faces = []
    for face in shape.Faces:
        if not any(v.hashCode() in moved for v in face.Vertexes):
            faces.append(face.copy())
            continue
        if not _is_polygon(face):
            raise _NotPolygons()
        for edge in face.Edges:
            a, b = (v.Point for v in edge.Vertexes)
            na, nb = (moved.get(v.hashCode(), v.Point) for v in edge.Vertexes)
            if (nb - na).Length < 1e-7 or (nb - na).dot(b - a) <= 0:
                raise SurfaceModifyError(
                    tr("That is further than the faces next to it reach: they would disappear. "
                    "Use a smaller distance.")
                )
        points = [moved.get(v.hashCode(), v.Point) for v in face.OuterWire.OrderedVertexes]
        try:
            new = Part.Face(Part.makePolygon(points + [points[0]]))
        except Exception:
            raise SurfaceModifyError(tr("A face around it would fold over. Use a smaller distance."))
        if new.Area < 1e-9 or not new.isValid():
            raise SurfaceModifyError(tr("A face around it would vanish. Use a smaller distance."))
        u0, u1, v0, v1 = face.ParameterRange
        before = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
        u0, u1, v0, v1 = new.ParameterRange
        if new.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).dot(before) < 0:
            new.reverse()
        faces.append(new)
    return sew(faces)


def _meet(rows):
    """The point where the planes n . x = c of `rows` meet (three of them that cross, the
    others checked); None when they do not cross in one point (a line or more is left).
    Raises _NotPolygons when they cannot all hold."""
    import itertools

    best = None
    for a, b, c in itertools.combinations(rows, 3):
        det = a[0].dot(b[0].cross(c[0]))
        if best is None or abs(det) > abs(best[0]):
            best = (det, a, b, c)
    if best is None or abs(best[0]) < 1e-9:
        return None
    det, (n1, c1), (n2, c2), (n3, c3) = best
    point = (n2.cross(n3) * c1 + n3.cross(n1) * c2 + n1.cross(n2) * c3) * (1.0 / det)
    for n, c in rows:
        if abs(n.dot(point) - c) > 1e-6 * max(1.0, abs(c)):
            raise _NotPolygons()
    return point


def _offset_face(face, d):
    """`face` moved `d` along its normal (an offset surface): OpenCASCADE offsets a lone face
    along its surface's own normal, which may be the other way: checked at its middle."""
    u0, u1, v0, v1 = face.ParameterRange
    mid = face.valueAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    normal = App.Vector(face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)).normalize()
    for sign in (1.0, -1.0):
        try:
            made = kernel_offset.offset(face, sign * d, 1e-7)
        except Exception:
            continue
        if not made.Faces:
            continue
        moved = made.Faces[0]
        try:
            gap = moved.distToShape(Part.Vertex(mid + normal * d))[0]
        except Exception:
            continue
        if gap < 1e-5 * max(1.0, abs(d)):
            return moved
    raise SurfaceModifyError(
        tr("That curved face cannot be offset by this much (it would turn inside out). Try a "
        "smaller distance.")
    )


def _matching_edge(edges, point):
    best = None
    for edge in edges:
        try:
            gap = edge.distToShape(Part.Vertex(point))[0]
        except Exception:
            continue
        if best is None or gap < best[0]:
            best = (gap, edge)
    return best[1] if best is not None and best[0] < 1e-5 else None


def _edge_mid(edge):
    return edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)


def _offset_curved(shape, face, d):
    """Press Pull of one curved face: offset by `d`; each face next to it must contain the
    move at their shared edge (a cup's floor round its wall): it grows by the band between
    the edge and the moved edge, or is cut back to the moved face."""
    from . import surface_geom

    moved = _offset_face(face, d)
    changed = {}
    for edge in face.Edges:
        owners = [f for f in faces_of_edge(shape, edge) if not f.isSame(face)]
        if not owners:
            continue  # an open edge (or the face's own seam) just moves
        mid = _edge_mid(edge)
        u, v = face.Surface.parameter(mid)
        target = mid + App.Vector(face.normalAt(u, v)).normalize() * d
        new_edge = _matching_edge(moved.Edges, target)
        if new_edge is None:
            raise SurfaceModifyError(tr("The moved face lost an edge here. Try a smaller distance."))
        for other in owners:
            key = _index(shape.Faces, other)
            current = changed.get(key) or [other.copy()]
            between = (mid + target) * 0.5
            try:
                ou, ov = other.Surface.parameter(between)
                off = (other.Surface.value(ou, ov) - between).Length
            except Exception:
                off = 1.0
            if off > 1e-5 * max(1.0, abs(d)):
                raise SurfaceModifyError(
                    tr("A face next to it does not run along the move (it meets the face at an "
                    "angle or touches it smoothly), so it cannot follow. Use Offset (SURFACE > "
                    "CREATE) instead.")
                )
            inside = any(piece.isInside(_edge_mid(new_edge), 1e-6, True) for piece in current)
            if not inside:
                band = Part.makeRuledSurface(edge, new_edge)
                current = _join_band(current, band)
            else:
                shell = Part.Shell([moved])
                ends = [e for e in shell.Edges if e.isSame(new_edge)] or [new_edge]
                try:
                    grown = surface_geom.extend(
                        shell, ends, max(shape.BoundBox.DiagonalLength, 1.0), "natural"
                    )
                except Exception as exc:
                    raise SurfaceModifyError(
                        tr("The face next to it cannot be cut back to the moved face ({error}).", error=_text(exc))
                    )
                current = _cut_back(current, grown, mid)
            changed[key] = current
    faces = []
    for i, f in enumerate(shape.Faces, start=1):
        if f.isSame(face):
            continue
        faces += changed.get(i, [f.copy()])
    faces.append(moved)
    return sew(faces)


def _cut_back(pieces, cutter, gone_point):
    """The faces `pieces` split by `cutter`; the part holding `gone_point` (the old edge)
    goes."""
    import BOPTools.SplitAPI as split_api

    kept = []
    for piece in pieces:
        try:
            parts = split_api.slice(piece, [cutter], "Split").Faces
        except Exception as exc:
            raise SurfaceModifyError(tr("A face next to it cannot be cut back ({error}).", error=_text(exc)))
        for part in parts:
            if part.distToShape(Part.Vertex(gone_point))[0] > 1e-6:
                kept.append(part)
    if not kept:
        raise SurfaceModifyError(
            tr("That is further than the faces next to it reach: they would disappear. Use a "
            "smaller distance.")
        )
    return kept


def _join_band(faces, band):
    """A neighbour face grown by `band`: one face again where they lie on one surface."""
    joined = sew([f for f in faces] + list(band.Faces))
    try:
        joined = _unify(joined)
    except Exception:
        pass
    return [f.copy() for f in joined.Faces]


def blend_step_of_face(obj, short):
    """The surface Fillet / Chamfer step whose round (bevel) face `short` of `obj` is, or
    None: Press Pull on a fillet's face changes that fillet, as in Fusion."""
    body = obj if bodies.is_body(obj) else bodies.body_of(obj)
    if body is None:
        return None
    holder = body.Tip if obj is body else obj
    try:
        face = holder.Shape.getElement(short)
    except Exception:
        return None
    for step in reversed(list(getattr(body, "Group", []))):
        if kind_of(step) not in ("surface_fillet", "surface_chamfer"):
            continue
        base = getattr(step, "BaseFeature", None)
        if base is None or step.Shape.isNull() or base.Shape.isNull():
            continue
        made = [f for f in step.Shape.Faces if not any(_on_surface(f, g) for g in base.Shape.Faces)]
        if any(_same_face(f, face) for f in made):
            return step
    return None


def _same_face(a, b, tol=1e-6):
    try:
        return (
            abs(a.Area - b.Area) <= tol * max(1.0, a.Area)
            and (a.CenterOfMass - b.CenterOfMass).Length <= 1e-5
        )
    except Exception:
        return False


def _on_surface(face, other):
    """True when `face` lies on `other`'s surface (a face the fillet only trimmed, not one
    it made): its middle is on that surface, facing the same way."""
    try:
        if face.Surface.TypeId != other.Surface.TypeId:
            return False
        u0, u1, v0, v1 = face.ParameterRange
        u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
        point = face.valueAt(u, v)
        ou, ov = other.Surface.parameter(point)
        if (other.Surface.value(ou, ov) - point).Length > 1e-6:
            return False
        return abs(App.Vector(face.normalAt(u, v)).dot(other.Surface.normal(ou, ov))) > 1 - 1e-6
    except Exception:
        return False


# -- the steps ---------------------------------------------------------------------------------
class SurfaceModifyFeature:
    """Every surface-4 step. Saved in files as "fission180.surfmod.SurfaceModifyFeature": keep
    the name and the properties. Its Fission180Type says what it does (surfmod_core.TYPES)."""

    def __init__(self, obj, kind):
        obj.Proxy = self
        self.ensure_properties(obj, kind)

    @staticmethod
    def ensure_properties(obj, kind=None):
        # no-tr: begin (property descriptions stay English)
        def add(kind_, name, doc, group="Surface Modify", mode=0):
            if name not in obj.PropertiesList:
                obj.addProperty(kind_, name, group, doc, mode)
                return True
            return False

        if kind is not None:
            bodies.mark(obj, core.TYPES[kind])
        kind = kind_of(obj)
        add("App::PropertyLinkSub", "Picks", "The picked edges or faces (on the step before)")
        # hidden, and a change of it does not ask for a recompute (it is set in execute)
        add("App::PropertyString", MEMORY, "Where the picks were", "Base", 4 | 16)
        if kind == "surface_fillet":
            if add("App::PropertyLength", "Radius", "Radius"):
                obj.Radius = 1.0
            if add("App::PropertyEnumeration", "RadiusType", "Radius Type"):
                obj.RadiusType = [core.RADIUS_LABELS[k] for k in core.RADIUS_TYPES]
            if add("App::PropertyLength", "Radius2", "End Radius (Variable)"):
                obj.Radius2 = obj.Radius.Value
        if kind == "surface_chamfer":
            if add("App::PropertyEnumeration", "ChamferType", "Chamfer Type"):
                obj.ChamferType = [core.CHAMFER_LABELS[k] for k in core.CHAMFER_TYPES]
            if add("App::PropertyLength", "Distance", "Distance"):
                obj.Distance = 1.0
            if add("App::PropertyLength", "Distance2", "Distance 2"):
                obj.Distance2 = 1.0
            if add("App::PropertyAngle", "Angle", "Angle"):
                obj.Angle = 45.0
            add("App::PropertyBool", "Flip", "Flip the sides of the chamfer")
        if kind in ("surface_fillet", "surface_chamfer"):
            if add("App::PropertyBool", "TangentChain", "Tangent Chain"):
                obj.TangentChain = True
        if kind == "surface_press_pull":
            add("App::PropertyDistance", "Distance", "Distance (+ along the face's normal)")
        # no-tr: end

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def onChanged(self, obj, prop):
        """Suppressed in the timeline: FreeCAD's PartDesign passes the step before through as
        a solid, so a surface body's shell came out empty and the body (with every step
        after it) went blank. The step then shows the surface before it (QA)."""
        if prop != "Shape" or getattr(self, "_passing", False):
            return
        try:
            if not getattr(obj, "Suppressed", False) or not obj.Shape.isNull():
                return
            base = effective_base(obj)
            if base is not None and has_faces(base.Shape):
                self._passing = True
                obj.Shape = base.Shape.copy()
        except Exception:
            pass
        finally:
            self._passing = False

    def execute(self, obj):
        try:
            base = effective_base(obj) or obj.BaseFeature
            if base is None or base.Shape.isNull() or not base.Shape.Faces:
                raise SurfaceModifyError(tr("There is no body before this step."))
            # (the picks found once: compute changes neither them nor MEMORY, and finding them
            # on an earlier step's shape measures every face of the base for each pick)
            names = _names_on(obj, base.Shape)
            obj.Shape = compute(obj, base.Shape, names)
            remember_picks(obj, base.Shape, names)
        except Exception:
            bodies.pass_through(obj)  # the body as it was before it; the step shows red
            raise

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def effective_base(obj):
    """The step this one builds on: its BaseFeature, or, when that is suppressed in the
    timeline and holds nothing (a surface step suppressed by FreeCAD's PartDesign comes out
    empty), the first step before it that holds the surface."""
    base = getattr(obj, "BaseFeature", None)
    seen = set()
    while base is not None and base.Name not in seen:
        seen.add(base.Name)
        if has_faces(base.Shape) or not bodies.is_suppressed(base):
            return base
        base = getattr(base, "BaseFeature", None)
    return getattr(obj, "BaseFeature", None)


def kind_of(obj):
    return core.kind_of_type(bodies.kind(obj))


def is_step(obj):
    return kind_of(obj) is not None


def picks_of(obj):
    link = getattr(obj, "Picks", None)
    if not link or link[0] is None:
        return None, []
    return link[0], [s for s in link[1] if s]


def options_of(obj):
    kind = kind_of(obj)
    o = core.with_defaults(kind, {})
    if kind == "surface_fillet":
        o["radius"] = obj.Radius.Value
        labels = {v: k for k, v in core.RADIUS_LABELS.items()}
        o["radius_type"] = labels.get(str(getattr(obj, "RadiusType", "Constant")), "constant")
        o["radius2"] = obj.Radius2.Value if "Radius2" in obj.PropertiesList else o["radius"]
    if kind == "surface_chamfer":
        labels = {v: k for k, v in core.CHAMFER_LABELS.items()}
        o["chamfer_type"] = labels.get(str(obj.ChamferType), "equal")
        o["distance"] = obj.Distance.Value
        o["distance2"] = obj.Distance2.Value
        o["angle"] = obj.Angle.Value
        o["flip"] = bool(obj.Flip)
    if kind in ("surface_fillet", "surface_chamfer"):
        o["tangent_chain"] = bool(obj.TangentChain)
    if kind == "surface_press_pull":
        o["distance"] = obj.Distance.Value
    return o


def remember_picks(obj, shape, names):
    """Keep a point inside each pick (an edge's middle) in the step's MEMORY."""
    import json

    from . import drafting

    rows = []
    for name in names:
        try:
            elem = shape.getElement(name)
            point = drafting._inner_point(elem) if elem.ShapeType == "Face" else _edge_mid(elem)
        except Exception:
            rows = None  # not all of them are there: nothing is remembered (no wrong guess)
            break
        rows.append([elem.ShapeType, round(point.x, 9), round(point.y, 9), round(point.z, 9)])
    text = json.dumps(rows) if rows is not None else ""
    if MEMORY in obj.PropertiesList and getattr(obj, MEMORY) != text:
        setattr(obj, MEMORY, text)


def _memory(obj):
    import json

    try:
        rows = json.loads(getattr(obj, MEMORY, "") or "[]")
        return [(r[0], Part.Vertex(App.Vector(r[1], r[2], r[3]))) for r in rows]
    except Exception:
        return []


def _element_at(shape, kind, point):
    """The name of the face (edge) of `shape` through `point`, or ''."""
    items = shape.Faces if kind == "Face" else shape.Edges
    best = None
    for i, item in enumerate(items, start=1):
        try:
            gap = item.distToShape(point)[0]
        except Exception:
            continue
        if gap < 1e-6 and (best is None or gap < best[0]):
            best = (gap, i)
    return "%s%d" % (kind, best[1]) if best is not None else ""


def refound_picks(obj, shape):
    """The picks found again on `shape` where they were (MEMORY), after the step they were
    picked on was deleted (FreeCAD then empties the link), or [] when one is not there."""
    names = []
    for kind, point in _memory(obj):
        name = _element_at(shape, kind, point)
        if not name:
            return []
        if name not in names:
            names.append(name)
    return names


def _checked(obj, shape, names):
    """`names` on `shape`, each one that is no longer where its pick was (an earlier step
    was deleted or changed and the faces were numbered again: a Delete Face would take
    another wall) replaced by the element that is there now. A pick that moved with an
    edit (nothing else is where it was) keeps its name."""
    rows = _memory(obj)
    if len(rows) != len(names):
        return names
    out = []
    for name, (kind, point) in zip(names, rows):
        try:
            elem = shape.getElement(name)
            if elem.ShapeType == kind and (
                elem.distToShape(point)[0] < 1e-6 or _on_its_surface(elem, point.Point)
            ):
                out.append(name)  # where it was, or the same surface grown / cut back
                continue
        except Exception:
            pass
        other = _element_at(shape, kind, point)
        out.append(other if other and other not in out else name)
    return out


def _on_its_surface(elem, point):
    """True when `point` lies on the surface (curve) the face (edge) is a piece of: the pick
    is that piece still, only bigger or smaller (Split Face moved, a Press Pull edited)."""
    try:
        if elem.ShapeType == "Face":
            u, v = elem.Surface.parameter(point)
            return (elem.Surface.value(u, v) - point).Length < 1e-6
        t = elem.Curve.parameter(point)
        return (elem.Curve.value(t) - point).Length < 1e-6
    except Exception:
        return False


def _names_on(obj, base_shape):
    """The picked element names, on the shape this step builds on."""
    source, names = picks_of(obj)
    if source is None:  # the step they were picked on was deleted: where they were
        return refound_picks(obj, base_shape) or names
    if source is obj.BaseFeature:
        return _checked(obj, base_shape, names)
    found = []
    for name in names:  # picked on an earlier step: the same element on the base now
        try:
            elem = source.Shape.getElement(name)
        except Exception:
            raise SurfaceModifyError(tr("{element} no longer exists (an earlier step changed it).", element=name))
        found.append(_same_place(base_shape, elem) or name)
    return found


def _same_place(shape, elem):
    """The name of the element of `shape` where `elem` is (same middle and size), or ''."""
    face = elem.ShapeType == "Face"
    items = shape.Faces if face else shape.Edges
    prefix = "Face" if face else "Edge"
    mid = elem.CenterOfMass
    size = elem.Area if face else elem.Length
    for i, other in enumerate(items, start=1):
        try:
            if abs((other.Area if face else other.Length) - size) > 1e-6 * max(1.0, size):
                continue
            if (other.CenterOfMass - mid).Length < 1e-6:
                return "%s%d" % (prefix, i)
        except Exception:
            continue
    return ""


def compute(obj, base_shape, names=None):
    """The step's shape on `base_shape`; `names`: its picks there (_names_on), when known."""
    kind = kind_of(obj)
    if names is None:
        names = _names_on(obj, base_shape)
    o = options_of(obj)
    if kind in ("surface_fillet", "surface_chamfer"):
        return blend_shape(base_shape, names, kind, o)
    if kind == "surface_delete_face":
        return remove_faces(base_shape, names)
    if kind == "surface_merge":
        return merge_faces(base_shape, names)[0]
    if kind == "surface_press_pull":
        return press_pull(base_shape, names, o["distance"])
    raise SurfaceModifyError("Unknown step %r." % (kind,))  # no-tr


def check_picks(kind, base_shape, names):
    """Refuse picks the step cannot use, before its values are looked at (the dialog says
    why at the click: a free edge, a curved face for Press Pull)."""
    if kind in ("surface_fillet", "surface_chamfer"):
        blend_edges(base_shape, names, False)
    elif kind == "surface_press_pull":
        faces = [element(base_shape, name) for name in names]
        if len(faces) > 1 and any(not _is_flat(f) for f in faces):
            raise SurfaceModifyError(tr("Push or pull one curved face at a time."))


def preview(kind, base_shape, names, options):
    """The result without a step (the dialog's check before OK; raises with the reason)."""
    if kind in ("surface_fillet", "surface_chamfer"):
        return blend_shape(base_shape, names, kind, options)
    if kind == "surface_delete_face":
        return remove_faces(base_shape, names)
    if kind == "surface_merge":
        return merge_faces(base_shape, names)[0]
    if kind == "surface_press_pull":
        return press_pull(base_shape, names, options.get("distance", 0.0))
    raise SurfaceModifyError("Unknown step %r." % (kind,))  # no-tr


def apply(obj, base, names, options):
    """Set a step's picks and values (does not recompute)."""
    kind = kind_of(obj)
    options = core.with_defaults(kind, options)
    current = picks_of(obj)
    if current[0] is not base or current[1] != list(names):
        obj.Picks = (base, list(names))
        if base is not None and has_faces(base.Shape):
            remember_picks(obj, base.Shape, list(names))  # where the new picks are
    if kind == "surface_fillet":
        if abs(obj.Radius.Value - float(options["radius"])) > 1e-12:
            obj.Radius = float(options["radius"])
        label = core.RADIUS_LABELS[options.get("radius_type", "constant")]
        labels = [core.RADIUS_LABELS[k] for k in core.RADIUS_TYPES]
        if list(obj.getEnumerationsOfProperty("RadiusType") or []) != labels:
            current = str(obj.RadiusType)
            obj.RadiusType = labels  # a step saved before Chord Length was offered
            if current in labels:
                obj.RadiusType = current
        if str(obj.RadiusType) != label:
            obj.RadiusType = label
        radius2 = float(options.get("radius2", options["radius"]))
        if abs(obj.Radius2.Value - radius2) > 1e-12:
            obj.Radius2 = radius2
    if kind == "surface_chamfer":
        label = core.CHAMFER_LABELS[options["chamfer_type"]]
        if str(obj.ChamferType) != label:
            obj.ChamferType = label
        for prop, key in (("Distance", "distance"), ("Distance2", "distance2")):
            if abs(getattr(obj, prop).Value - float(options[key])) > 1e-12:
                setattr(obj, prop, float(options[key]))
        if abs(obj.Angle.Value - float(options["angle"])) > 1e-12:
            obj.Angle = float(options["angle"])
        if bool(obj.Flip) != bool(options["flip"]):
            obj.Flip = bool(options["flip"])
    if kind in ("surface_fillet", "surface_chamfer"):
        if bool(obj.TangentChain) != bool(options.get("tangent_chain", True)):
            obj.TangentChain = bool(options.get("tangent_chain", True))
    if kind == "surface_press_pull":
        if abs(obj.Distance.Value - float(options["distance"])) > 1e-12:
            obj.Distance = float(options["distance"])


def make(kind, body, base, names, options, name=None, check=True):
    """A new step of `kind` at the end of `body`, on `base` (normally body.Tip). With check
    (the default) it is refused with the reason before anything is added."""
    options = core.with_defaults(kind, options)
    if base is None or not has_faces(base.Shape):
        raise SurfaceModifyError(tr("There is nothing in {body} to work on yet.", body=body.Label))
    if check:
        preview(kind, base.Shape, names, options)
    step = bodies.insert_after_tip(body, TYPE, name or core.TYPES[kind])
    SurfaceModifyFeature(step, kind)
    _attach_view_provider(step)
    if step.BaseFeature is not base:
        try:
            step.BaseFeature = base
        except Exception:
            pass
    apply(step, base, names, options)
    return step


def read(step):
    """(base, names, options) of an existing step. Picks whose step was deleted are found
    again on the step before, where they were."""
    source, names = picks_of(step)
    base = step.BaseFeature
    if base is not None and has_faces(base.Shape):
        try:
            names = _names_on(step, base.Shape)  # on the step before, where they are now
        except SurfaceModifyError:
            pass
    return base or source, names, options_of(step)


def _attach_view_provider(step):
    if not App.GuiUp:
        return
    try:
        from .surfmod_ui import ViewProviderSurfaceModify

        ViewProviderSurfaceModify(step.ViewObject)
    except Exception:
        try:
            from .bodies_gui import StepViewProvider

            StepViewProvider(step.ViewObject)
        except Exception:
            pass


# -- Mirror / Pattern Join on surface bodies ----------------------------------------------------
def stitch_join(base_shape, copies, tolerance=core.STITCH_TOLERANCE):
    """Mirror (or a pattern) with Operation Join on a surface body: the copies stitched to the
    original (Fusion's Stitch Tolerance closes gaps up to `tolerance`). A result that closes
    is a solid."""
    from . import surface_geom

    shapes = [base_shape] + list(copies)
    joined, _open = surface_geom.stitch(shapes, float(tolerance))
    return joined


# -- Split Body with surfaces --------------------------------------------------------------------
def extended_tool(shape, around, clip=False):
    """A surface body as Split Body's tool, with Extend Splitting Tool: its open edges
    carried on (Natural where the surface allows it, else Tangent) far enough to cross
    `around`, so a sculpted surface smaller than the body still cuts it in two. The surface
    as it is when that cannot be done. clip: only the part of it near `around` (the
    dialog's red preview: just over the body, like a plane's).
    Only the open edges that touch or run inside `around` are carried on: a surface whose
    edges all lie outside the body already cuts it wherever it crosses it, and carrying a
    twisted surface (a loft) on would curl the new parts back into the body."""
    from . import surface_geom

    try:
        free = [e for e in surface_geom.free_edges(shape) if _gap(e, around) < 1e-6]
        if not free:
            return _clipped(shape, around) if clip else shape
        reach = max(around.BoundBox.DiagonalLength, 1.0) + _gap(shape, around)
        grown = surface_geom.extend(shape, free, reach, "natural")
        if grown is None or grown.isNull() or not grown.Faces:
            return shape
        return _clipped(grown, around) if clip else grown
    except Exception:
        pass
    return shape


def _clipped(shape, around):
    """`shape` cut down to the box round `around` plus a margin (split_core.margin)."""
    from . import split_core

    try:
        b = around.BoundBox
        box = (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)
        m = split_core.margin(box)
        cage = Part.makeBox(
            b.XLength + 2 * m,
            b.YLength + 2 * m,
            b.ZLength + 2 * m,
            App.Vector(b.XMin - m, b.YMin - m, b.ZMin - m),
        )
        inside = shape.common(cage)
        if not inside.isNull() and inside.Faces:
            return inside
    except Exception:
        pass
    return shape


def _gap(shape, around):
    try:
        return shape.distToShape(around)[0]
    except Exception:
        return 0.0


def open_pieces(result):
    """The surface pieces a split surface falls into: its connected shells and loose faces."""
    from . import surface_geom

    pieces = []
    for piece in surface_geom.shells_or_faces(result):
        try:
            if piece.Area > 1e-9:
                pieces.append(piece)
        except Exception:
            continue
    return pieces
