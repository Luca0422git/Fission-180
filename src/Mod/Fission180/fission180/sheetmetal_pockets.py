# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a wall of the sheet carries besides cuts straight through it: pockets, counterbores,
countersinks, engraved text, tapered and slanted holes.

The unfolder (sheetmetal_unfold) lays a wall flat as its stationary-side face extruded through
the thickness. That is right for straight cuts only: until 2026-12-22 a pocket 0.2 mm deep in
that face became a hole through the flat pattern (and through the part, once the DXF was cut),
a countersink a hole of its big diameter, and a pocket in the other face was gone.

    wall_pockets(solid, faces, adj, index, normal, T, walked)
                                                the Pockets of one wall, None without any
    slab(face, normal, T, pockets)              the wall's solid with them (folded place)
    profiles(flat, top)                         the flat pattern's lines for its DXF: what goes
                                                through, and the outlines of what does not
"""

import FreeCAD as App
import Part

TOL = 1e-4
STRAIGHT = 1e-6


class Pockets:
    """The openings of a wall that are not cut straight through it."""

    def __init__(self):
        self.filled = None  # the wall's face without them
        self.void = None  # what they take from the sheet (folded place), None for nothing
        self.void_volume = 0.0
        self.near_area = 0.0  # the area they take from the wall's face
        self.far_area = 0.0  # ... and from the face behind it
        self.standing = False  # something stands on the wall there (a boss) instead


def _normal(face, point):
    u, v = face.Surface.parameter(point)
    n = face.normalAt(u, v)
    return n.normalize() if n.Length > 0 else n


def _mid(edge):
    return edge.valueAt(0.5 * (edge.FirstParameter + edge.LastParameter))


def _depths(face, origin, normal):
    """(nearest, deepest) distance of a side face below the plane at `origin`."""
    points = [v.Point for v in face.Vertexes]
    for edge in face.Edges:
        points.append(_mid(edge))
    depths = [(origin - p).dot(normal) for p in points]
    return min(depths), max(depths)


def _sides(wire, faces, adj, own):
    """[(edge, face, its index)] of the faces around an opening."""
    found = []
    for edge in wire.Edges:
        for i in adj.get(edge.hashCode(), ()):
            if i != own:
                found.append((edge, faces[i], i))
    return found


def _look(wire, faces, adj, own, normal, T, walked=()):
    """"straight" (cut straight through the sheet, or a bend starts at it), "through" (its
    sides reach the other face, but lean), "standing" (material on the sheet) or "blind"."""
    origin = wire.Edges[0].Vertexes[0].Point
    straight = reaches = True
    for edge, side, i in _sides(wire, faces, adj, own):
        if i in walked:
            return "straight"
        near, deep = _depths(side, origin, normal)
        try:
            across = _normal(side, _mid(edge)).dot(normal)
        except Exception:
            return "straight"
        if abs(across) > 1.0 - STRAIGHT:
            return "straight"  # (the round of a bend runs into the wall there)
        if near < -TOL and deep < TOL:
            return "standing"
        if deep < T - TOL:
            straight = reaches = False
        elif abs(across) > STRAIGHT or deep > T + TOL:
            straight = False
    return "straight" if straight else ("through" if reaches else "blind")


def _inner_wires(face):
    outer = face.OuterWire  # (found anew at each asking: 1.8 s for 500 holes)
    return [w for w in face.Wires if not w.isSame(outer)]


def _plane_face(wires):
    return Part.Face(list(wires)) if len(wires) == 1 else Part.Face(
        list(wires), "Part::FaceMakerBullseye"
    )


def _far_faces(faces, origin, normal, T, walked):
    """The flat faces a thickness behind the plane at `origin`, facing the other way."""
    for i, face in enumerate(faces):
        if i in walked or not isinstance(face.Surface, Part.Plane) or len(face.Wires) < 2:
            continue
        point = face.Vertexes[0].Point
        if abs((origin - point).dot(normal) - T) > TOL:
            continue
        if _normal(face, point).dot(normal) < -1.0 + STRAIGHT:
            yield i, face


def wall_pockets(solid, faces, adj, index, normal, T, walked):
    """The Pockets of the wall whose face is faces[index] (outward `normal`), or None."""
    face = faces[index]
    origin = face.Vertexes[0].Point
    keep, near = [], []
    out = Pockets()
    for wire in _inner_wires(face):
        look = _look(wire, faces, adj, index, normal, T, walked)
        if look == "standing":
            out.standing = True
        (keep if look in ("straight", "standing") else near).append(wire)
    far = []
    whole = None
    for i, other in _far_faces(faces, origin, normal, T, walked):
        for wire in _inner_wires(other):
            look = _look(wire, faces, adj, i, normal * -1.0, T)
            if look == "standing":
                out.standing = True
            if look in ("straight", "standing"):
                continue
            if whole is None:
                whole = _plane_face([face.OuterWire])
            if whole.isInside(wire.Edges[0].Vertexes[0].Point + normal * T, TOL, True):
                far.append(wire)
    if not near and not far:
        return out if out.standing else None
    out.filled = _plane_face([face.OuterWire] + keep) if near else face
    tools = []
    for wire in near:
        lid = _plane_face([wire])
        out.near_area += lid.Area
        tools.append(lid.extrude(normal * -T))
    for wire in far:
        lid = _plane_face([wire])
        out.far_area += lid.Area
        tools.append(lid.extrude(normal * T))
    void = tools[0] if len(tools) == 1 else tools[0].fuse(tools[1:])
    void = void.cut(solid)
    if void.Volume > 1e-9:
        out.void = void
        out.void_volume = void.Volume
    return out


def slab(face, normal, T, pockets):
    """The wall as a solid, in its folded place."""
    if pockets is None or pockets.filled is None:
        return face.extrude(normal * -T)
    made = pockets.filled.extrude(normal * -T)
    if pockets.void is None:
        return made
    cut = made.cut(pockets.void)
    if len(cut.Solids) != 1:
        raise ValueError("a pocket in it cannot be cut")
    return cut.Solids[0]


# -- the lines of a flat pattern -------------------------------------------------------------------
class Profiles:
    def __init__(self):
        self.through = []  # wires of the openings a cutter cuts out
        self.near = []  # outlines on the shown side of what does not go through as drawn there
        self.far = []  # ... on the other side


def _meets_material(solid, lid, T):
    """True when a few points under `lid` (flat, at z = 0) already are in the material: the
    floor of an engraved letter, which saves its boolean (a second each)."""
    u0, u1, v0, v1 = lid.ParameterRange
    for i in range(1, 6):
        for j in range(1, 6):
            u, v = u0 + (u1 - u0) * i / 6.0, v0 + (v1 - v0) * j / 6.0
            if not lid.isPartOfDomain(u, v):
                continue
            p = lid.Surface.value(u, v)
            for part in (0.02, 0.5, 0.98):
                if solid.isInside(App.Vector(p.x, p.y, -part * T), TOL, False):
                    return True
    return False


def _empty_below(solid, wire, T):
    """No material straight through the sheet inside `wire`: a cutter may cut along it."""
    lid = _plane_face([wire])
    z = wire.Edges[0].Vertexes[0].Point.z
    lid.translate(App.Vector(0, 0, -z))
    if _meets_material(solid, lid, T):
        return False
    plug = lid.extrude(App.Vector(0, 0, -T))
    return plug.common(solid).Volume <= max(1e-6, 1e-5 * lid.Area * T)


def _flat_loops(solid, box):
    """The closed loops of level edges of the solid inside `box`, each once."""
    levels = {}
    for edge in solid.Edges:
        b = edge.BoundBox
        if b.ZLength > TOL or b.XMin < box.XMin - TOL or b.XMax > box.XMax + TOL:
            continue
        if b.YMin < box.YMin - TOL or b.YMax > box.YMax + TOL:
            continue
        levels.setdefault(round(b.ZMin, 4), []).append(edge)
    for _z, edges in sorted(levels.items(), reverse=True):
        for chain in Part.sortEdges(edges):
            wire = Part.Wire(chain)
            if wire.isClosed():
                yield wire


def _openings(solid, wire, T):
    """The outlines of what goes straight through inside `wire` (the small hole of a
    counterbore), the largest where several levels have one."""
    loops = [w for w in _flat_loops(solid, wire.BoundBox) if _empty_below(solid, w, T)]
    loops.sort(key=lambda w: -_plane_face([w]).Area)
    found = []
    for loop in loops:
        c = _plane_face([loop]).BoundBox
        if not any(
            c.XMin >= k.XMin - TOL and c.XMax <= k.XMax + TOL
            and c.YMin >= k.YMin - TOL and c.YMax <= k.YMax + TOL
            for _w, k in found
        ):
            found.append((loop, c))
    return [w for w, _box in found]


def profiles(solid, top, T):
    """The Profiles of a flat pattern: `solid` lies with its shown face `top` at z = 0."""
    out = Profiles()
    adj = {}
    faces = solid.Faces
    for i, face in enumerate(faces):
        for edge in face.Edges:
            adj.setdefault(edge.hashCode(), set()).add(i)
    up = _normal(top, top.Vertexes[0].Point)
    own = next((i for i, f in enumerate(faces) if f.isSame(top)), -1)
    for wire in _inner_wires(top):
        look = _look(wire, faces, adj, own, up, T)
        if look in ("straight", "standing") or _empty_below(solid, wire, T):
            out.through.append(wire)
            continue
        openings = _openings(solid, wire, T)
        if look == "through" and not openings:  # a slanted hole
            out.through.append(wire)
            continue
        out.through.extend(openings)
        out.near.append(wire)
    for i, face in _far_faces(faces, top.Vertexes[0].Point, up, T, ()):
        for wire in _inner_wires(face):
            look = _look(wire, faces, adj, i, up * -1.0, T)
            if look in ("straight", "standing") or _empty_below(solid, wire, T):
                continue
            if look == "blind" or _openings(solid, wire, T):
                out.far.append(wire)
    # what stands in a pocket, as high as the sheet (the middle of an engraved O)
    level = [f for i, f in enumerate(faces) if i != own and f.BoundBox.ZLength < TOL]
    out.near.extend(f.OuterWire for f in level if abs(f.BoundBox.ZMax) < TOL)
    behind = [f for f in level if abs(f.BoundBox.ZMax + T) < TOL]
    for face in sorted(behind, key=lambda f: f.Area)[:-1]:
        out.far.append(face.OuterWire)
    return out
