# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE: flat areas made for the toolpath engine, in a setup's coordinates (Z along the
tool).

open_region(): a pocket's floor that is open on a side (a step along the part's edge, a slot
that runs out of it). FreeCAD keeps the tool inside the picked face, so on such a floor 2D
Pocket left the corners at the open side, 2D Adaptive found no place to go down, and 2D Contour
took the floor for an outline and ran round it: through the wall behind it. Fusion's tool goes
out over an open side; here the floor grows past its open sides (never into material)."""

import FreeCAD as App

from . import manufacture_core as core
from . import merge_faces
from .i18n import tr

V = App.Vector
NEAR = 1e-4  # mm
UP = 0.02  # mm above a floor: where its walls are looked for


def _faces_of(wires):
    import Part

    if not wires:
        return []
    made = Part.makeFace(wires, "Part::FaceMakerBullseye")
    return list(made.Faces)


def slice_faces(shape, z):
    """The solid `shape` cut level at height z: its section as flat faces at that height."""
    bb = shape.BoundBox
    if not bb.ZMin + 1e-6 < z < bb.ZMax - 1e-6:
        return []
    return _faces_of(shape.slice(V(0, 0, 1), float(z)))


def material_above(shapes, z, near=None):
    """Everything the parts have above height z, seen from above, as flat faces at height z:
    one section between each two heights where something starts or ends. `near`: a BoundBox;
    parts beside it are not looked at."""
    found = []
    for shape in shapes:
        bb = shape.BoundBox
        if near is not None and not bb.intersect(near):
            continue
        levels = sorted({round(v.Z, 4) for v in shape.Vertexes if v.Z > z + 1e-3})
        cuts = [z + UP]
        last = z
        for level in levels:
            if level - last > 2 * UP:
                cuts.append((level + last) / 2.0)
            last = level
        for height in sorted(set(cuts)):
            for face in slice_faces(shape, height):
                moved = face.copy()
                moved.translate(V(0, 0, z - height))
                found.append(moved)
    return found


def _cut_all(face, tools):
    out = face
    for tool in tools:
        if not out.Faces:  # (nothing left: it has no bounding box to ask for)
            break
        if not out.BoundBox.intersect(tool.BoundBox):
            continue
        out = out.cut(tool)
    return out


def open_sides(wire, walls):
    """(open length, length along a wall) of a floor's outline: a piece of it is along a wall
    when there is material right outside it (walls: material_above())."""
    import Part

    opened = walled = 0.0
    near = Part.makeCompound(walls) if walls else None
    for edge in wire.Edges:
        steps = max(3, min(24, int(edge.Length / 2.0)))
        first, last = edge.FirstParameter, edge.LastParameter
        for i in range(steps):
            point = edge.valueAt(first + (last - first) * (i + 0.5) / steps)
            touches = near is not None and near.distToShape(Part.Vertex(point))[0] < 0.01
            if touches:
                walled += edge.Length / steps
            else:
                opened += edge.Length / steps
    return opened, walled


def open_region(shapes, wire, reach, bottom=None):
    """The floor inside the closed, level loop `wire`, grown by `reach` over its open sides and
    kept out of every wall and boss: (face, open length, walled length). With no side open the
    face is the floor less the bosses on it. `bottom`: how deep the tool goes, for a loop picked
    at a pocket's rim (its walls are below the loop, not above it)."""
    import Part

    z = wire.BoundBox.ZMin
    floor = Part.Face(wire)
    near = App.BoundBox(wire.BoundBox)
    near.enlarge(reach + 1.0)
    near.ZMin, near.ZMax = z - 1.0, 1e6
    walls = material_above(shapes, z, near)
    opened, walled = open_sides(wire, walls)
    if walled < 0.05 and bottom is not None and bottom < z - 1e-3:
        near.ZMin = bottom - 1.0
        lower = material_above(shapes, bottom, near)
        for wall in lower:
            wall.translate(V(0, 0, z - bottom))
        if _cut_all(floor, lower).Area > 0.01 * floor.Area:
            walls = lower
            opened, walled = open_sides(wire, walls)
    grown = floor
    if opened >= 0.05:
        grown = floor.makeOffset2D(float(reach), 0, False, False)  # (round corners)
        grown = Part.Face((grown.Faces[0].OuterWire if grown.Faces else grown.Wires[0]))
    left = _cut_all(grown, walls)
    inside = _point_in(_cut_all(floor, walls) if walls else floor)
    best = None
    for face in left.Faces:
        if inside is not None and face.distToShape(Part.Vertex(inside))[0] < NEAR:
            best = face
            break
    if best is None and left.Faces:
        best = max(left.Faces, key=lambda f: f.Area)
    if best is not None and best.Area > 1e-9:
        cleaned = merge_faces.splitter(best)
        if cleaned.Faces:
            best = cleaned.Faces[0]
    return best, opened, walled


def _grown(shape, by):
    """A flat shape's outline moved out by `by`, its holes left out of it."""
    import Part

    made = shape.makeOffset2D(float(by), 0, False, False)
    if made.Faces:
        return made
    return Part.makeCompound(_faces_of(made.Wires))


def inset(face, by):
    """What is left of a flat face `by` inside its outline and off its holes: a list of faces."""
    import Part

    try:
        # (each outline by itself: FreeCAD moves a hole's the same way as the outside's)
        left = _grown(Part.Face(face.OuterWire), -float(by))
        for wire in face.Wires:
            if not wire.isSame(face.OuterWire):
                left = left.cut(_grown(Part.Face(wire), by))
        return list(left.Faces)
    except Exception:
        return []  # (nothing of the face is that far from its outline)


def rest_region(face, before, now):
    """What a round tool of diameter `before` leaves of a pocket's floor, for a tool of diameter
    `now`: (flat faces, each reaching far enough into the cleared part for the smaller tool to
    stand in, never past the floor's outline; what the bigger tool cleared, as flat faces)."""
    radius = float(before) / 2.0
    left = face
    cleared = []
    for piece in inset(face, radius):
        cleared += _grown(piece, radius).Faces
    for piece in cleared:
        left = left.cut(piece)
    out = []
    for piece in left.Faces:
        # (slivers of the geometry's own accuracy along a wall are no material)
        length = sum(e.Length for e in piece.Edges)
        if length <= 0 or 2.0 * piece.Area / length < 0.02:
            continue
        # (a corner a tool of `now` cannot get into either is not worth a visit)
        room = _grown(piece, float(now) + 0.1).common(face)
        out += [f for f in room.Faces if inset(f, float(now) / 2.0 - 1e-3)]
    if len(out) > 1:
        joined = merge_faces.splitter(out[0].multiFuse(out[1:]))
        out = list(joined.Faces) or out
    return out, cleared


def _flat_wire(wire):
    """A closed outline as it is seen from above, at height 0 (None: a line, no area)."""
    import Part

    points = []
    for p in wire.discretize(QuasiDeflection=0.005):
        q = V(p.x, p.y, 0.0)
        if not points or (q - points[-1]).Length > 1e-5:
            points.append(q)
    while len(points) > 1 and (points[0] - points[-1]).Length < 1e-5:
        points.pop()
    if len(points) < 3:
        return None
    made = Part.makePolygon(points + [points[0]])
    try:
        return made if Part.Face(made).Area > 1e-6 else None
    except Exception:
        return None


def _one_area(faces):
    """Flat faces as one shape, neighbours joined."""
    if len(faces) == 1:
        return faces[0]
    joined = faces[0].multiFuse(faces[1:])
    try:
        return merge_faces.splitter(joined)
    except Exception:
        return joined


def picked_area(chosen, drawn):
    """The Machining Boundary that is picked, seen from above, at height 0: the picked faces, and
    the areas inside the picked edges and sketch curves (a loop in a loop is an island).
    `chosen`: [(name, face or edge)], `drawn`: manufacture_curves.Picked."""
    import Part

    faces, loops = [], []
    for name, element in chosen:
        if element.ShapeType != "Face":
            continue
        wires = [w for w in (_flat_wire(w) for w in element.Wires) if w is not None]
        if not wires:
            raise core.CamError(
                tr(
                    "{face} stands upright, so it is no area seen from above: click a flat face, or the edges "
                    "round the area (Machining Boundary).",
                    face=name,
                )
            )
        faces += _faces_of(wires)
    edges = [(n, e) for n, e in chosen if e.ShapeType == "Edge"]
    for group in Part.sortEdges([e for _n, e in edges]) if edges else []:
        wire = Part.Wire(group)
        if not wire.isClosed():
            raise core.CamError(
                tr(
                    "The edges picked for the Machining Boundary do not close: pick the whole way round "
                    "the area."
                )
            )
        loops.append(_flat_wire(wire))
    for picked in drawn:
        closed, opened = picked.loops()
        if opened:
            raise core.CamError(
                tr(
                    "A sketch curve picked for the Machining Boundary does not close: close it in the "
                    "sketch, or pick another."
                )
            )
        loops += [_flat_wire(w) for w in closed]
        for letter in picked.letters:
            faces += _faces_of([w for w in (_flat_wire(w) for w in letter.Wires) if w])
    faces += _faces_of([w for w in loops if w is not None])
    if not faces:
        raise core.CamError(tr("The picked Machining Boundary has no area seen from above."))
    return _one_area(faces)


def box_area(box):
    """A box seen from above, at height 0."""
    import Part

    return Part.Face(
        Part.makePolygon(
            [V(box[i], box[j], 0.0) for i, j in ((0, 1), (3, 1), (3, 4), (0, 4), (0, 1))]
        )
    )


def shadow(shapes):
    """The outline of the parts seen from above, at height 0."""
    import Part
    import TechDraw

    faces = []
    for shape in shapes:
        for solid in shape.Solids or [shape]:
            wire = _flat_wire(TechDraw.findShapeOutline(solid, 1, V(0, 0, 1)))
            if wire is not None:
                faces.append(Part.Face(wire))
    return _one_area(faces) if faces else None


def moved_out(area, by):
    """The faces of a flat area grown by `by` (less than 0: shrunk), its islands shrunk (grown)."""
    import Part

    found = []
    for face in area.Faces:
        if by < 0:
            found += inset(face, -by)
            continue
        grown = _grown(Part.Face(face.OuterWire), by) if by > 1e-9 else Part.Face(face.OuterWire)
        for wire in face.Wires:
            if wire.isSame(face.OuterWire):
                continue
            try:
                hole = _grown(Part.Face(wire), -by) if by > 1e-9 else Part.Face(wire)
            except Exception:
                continue  # (nothing of the island is left)
            grown = grown.cut(hole)
        found += grown.Faces
    return list(_one_area(found).Faces) if found else []


def _point_in(shape):
    """A point on the largest face of a flat shape."""
    faces = sorted(shape.Faces, key=lambda f: -f.Area)
    if not faces:
        return None
    points, triangles = faces[0].tessellate(0.5)
    best = None
    for a, b, c in triangles:
        area = (points[b] - points[a]).cross(points[c] - points[a]).Length
        if best is None or area > best[0]:
            best = (area, (points[a] + points[b] + points[c]) / 3.0)
    return best[1] if best else None
