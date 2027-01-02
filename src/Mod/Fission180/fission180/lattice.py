# SPDX-License-Identifier: LGPL-2.1-or-later
"""Volumetric Lattice (SOLID > MODIFY): the step in the design (no Qt). The numbers behind it are
lattice_core's; spec: docs/fission180/dev/briefs/track-c.md.

The step is one of the MESH tab's (mesh.MeshStep, its kind "Lattice"): it reads a solid body (or a
closed mesh body) through its Source, uses it up as Tessellate does, and holds the body with the
lattice in it as one closed mesh. So the timeline, the browser, Export, 3D Print, undo and the MESH
tools treat it like every other mesh step. The lattice stands in the component's own coordinates: a
component that moves takes it along, and a body that grows gets more of the same cells."""

import math

import numpy as np

from . import bodies, lattice_core as core, lattice_cut_core as cut_core, log, shape_id
from .lattice_core import LatticeError
from .mesh_core import MeshError
from .i18n import tfmt, tjoin, tr, trn

KIND = "Lattice"
TITLE = tr("Volumetric Lattice")
SIZINGS = (tr("Uniform"), tr("Non Uniform"))
DENSITIES = (tr("Solidity"), tr("Thickness"))
EVEN, ALONG, INWARD, FACES = GRADINGS = (
    tr("Even"), tr("Along a Direction"), tr("From the Skin Inward"), tr("Between Faces"))
DIRECTIONS = ("X", "Y", "Z")
WHOLE, HOLLOW = FILLS = (tr("Whole Body"), tr("Closed Hollow"))
CLOSED, OPEN, BARE = SKINS = (tr("All Faces"), tr("With Open Faces"), tr("None", about="a lattice without a skin"))
REFINEMENTS = (tr("Low"), tr("Medium"), tr("High"))

DEFAULTS = {
    "CellShape": "Gyroid",
    "CellSize": 6.0,
    "Solidity": 30.0,
    "EndSolidity": 15.0,
    "Thickness": 0.8,
    "EndThickness": 0.4,
    "GradeLength": 10.0,
    "Skin": 1.2,
    "Blend": 0.0,
    "DrainDiameter": 3.0,
    "Refinement": "Medium",
}
LENGTHS = ("CellSize", "CellSizeX", "CellSizeY", "CellSizeZ", "Thickness", "EndThickness",
           "GradeLength", "Skin", "Blend", "DrainDiameter")
DRAFTS = set()  # "document/step" of the steps a dialog shows quickly, on a coarse grid (draft)


def ensure_properties(obj, group, add, enum):
    """The step's own properties (mesh.ensure_properties calls it; add and enum are its helpers)."""
    # no-tr: begin
    enum(obj, "CellShape", group, "The lattice's cell", core.SHAPES, DEFAULTS["CellShape"])
    enum(obj, "CellSizing", group, "One size, or one for X, Y and Z", SIZINGS, SIZINGS[0])
    add(obj, "App::PropertyLength", "CellSize", group, "Uniform: the cell's size", DEFAULTS["CellSize"])
    for axis in "XYZ":
        add(obj, "App::PropertyLength", "CellSize" + axis, group,
            "Non Uniform: the cell's size along " + axis, DEFAULTS["CellSize"])
        add(obj, "App::PropertyDistance", "Move" + axis, group, "The cells moved along " + axis, 0.0)
        add(obj, "App::PropertyAngle", "Turn" + axis, group, "The cells turned about " + axis, 0.0)
    enum(obj, "DensityBy", group, "Solidity or wall and strut thickness", DENSITIES, DENSITIES[0])
    add(obj, "App::PropertyFloat", "Solidity", group,
        "How much of the inside is filled, in percent", DEFAULTS["Solidity"])
    add(obj, "App::PropertyLength", "Thickness", group,
        "How thick the walls or struts are", DEFAULTS["Thickness"])
    enum(obj, "Grading", group, "The same everywhere, or changing through the body", GRADINGS, EVEN)
    add(obj, "App::PropertyFloat", "EndSolidity", group,
        "The solidity where the change ends, in percent", DEFAULTS["EndSolidity"])
    add(obj, "App::PropertyLength", "EndThickness", group,
        "The thickness where the change ends", DEFAULTS["EndThickness"])
    enum(obj, "GradeDirection", group, "Along a Direction: which", DIRECTIONS, "Z")
    add(obj, "App::PropertyLength", "GradeLength", group,
        "From the Skin Inward: how deep the change goes", DEFAULTS["GradeLength"])
    add(obj, "App::PropertyLinkSubListGlobal", "StartFaces", group, "Between Faces: where it starts")
    add(obj, "App::PropertyLinkSubListGlobal", "EndFaces", group, "Between Faces: where it ends")
    enum(obj, "Fill", group, "The whole body, or the closed hollow in it", FILLS, WHOLE)
    enum(obj, "SkinOn", group, "Which faces have a solid wall behind them", SKINS, CLOSED)
    add(obj, "App::PropertyLength", "Skin", group,
        "How thick the solid wall round the lattice is", DEFAULTS["Skin"])
    add(obj, "App::PropertyLinkSubListGlobal", "OpenFaces", group,
        "With Open Faces: the faces without a wall, which the lattice reaches")
    add(obj, "App::PropertyLength", "Blend", group,
        "The radius with which walls and struts run into the skin (0: a sharp corner)", DEFAULTS["Blend"])
    add(obj, "App::PropertyBool", "Drain", group,
        "A hole into each empty space that is closed all round, to let resin or powder out", False)
    add(obj, "App::PropertyLength", "DrainDiameter", group, "The drain holes' diameter",
        DEFAULTS["DrainDiameter"])
    add(obj, "App::PropertyLinkSubListGlobal", "DrainFaces", group,
        "The faces the drain holes go through (none: into the lowest places)")
    add(obj, "App::PropertyVectorList", "DrainNear", group,
        "Where the drain holes should be near to, in the component (none: the middle)")
    add(obj, "App::PropertyVector", "DrainUp", group,
        "Which way was up in the component when the drain holes were asked for (0: not asked yet)")
    enum(obj, "Refinement", group, "How fine the triangles are", REFINEMENTS, DEFAULTS["Refinement"])
    # no-tr: end


# ------------------------------------------------------------------ the body it fills
def can_fill(obj):
    """Whether a lattice can go into this body: a solid body or a mesh body."""
    from . import mesh

    if mesh.is_mesh(obj):
        return True
    try:
        return bodies.is_body(obj) and bodies.has_solid(obj)
    except Exception:
        return False


def _source(obj):
    source = getattr(obj, "Source", None)
    if source is None or not bodies.alive(source):
        raise MeshError(tr("Its body is gone (deleted?): edit the step and pick a body."))
    return source


def skin_mesh(obj):
    """The body the step fills, as triangles in the design: also one that cannot be filled."""
    from . import export, mesh

    try:
        return _skin(obj)[0]
    except MeshError:
        shape = bodies.global_shape(_source(obj), copy=False)
        return mesh.tessellate_shape(shape, *export.REFINEMENT[obj.Refinement])[0]


def _skin(obj):
    """(skin_mesh, which of the solid's faces each triangle is of (None: a mesh body), the solid)."""
    from . import export, mesh

    source = _source(obj)
    if mesh.is_mesh(source):
        return mesh.global_mesh(source), None, None
    shape = bodies.global_shape(source, copy=False)
    if shape.isNull() or not shape.Solids:
        raise MeshError(tr("{body} has no solid to put a lattice in.", body=source.Label))
    if is_draft(obj):
        return _tessellated(shape, "Low", False) + (shape,)
    return _tessellated(shape, obj.Refinement) + (shape,)


MANY = 100000  # triangles: a body of more is not looked over for triangles that cross


def _tessellated(shape, level, look_over=True):
    """The solid's triangles, and which of its faces each is of. Where faces meet at a very flat angle,
    FreeCAD's mesher can leave a gap, lay two sheets on one edge, or let triangles cross: then finer ones,
    or the gap closed."""
    from . import export, mesh, mesh_core, mesh_fast_core

    levels, best = list(export.REFINEMENT), None
    # (a little finer can do: it is a matter of where the points happen to be)
    tries = [tuple(part * v for v in export.REFINEMENT[name])
             for name in levels[levels.index(level) :] for part in (1.0, 0.8)]
    for turn, values in enumerate(tries):
        found, groups = _solid_by_solid(shape, values)
        points, faces = mesh._arrays(found)
        crowded = mesh_fast_core.check(points, faces)["crowded"]
        loops = [] if crowded else mesh_core.boundary_loops(faces)
        if loops:
            try:
                new = [three for loop in loops for three in mesh_core.fill_loop(points, loop)]
            except MeshError:
                continue
            found = mesh.from_topology(points, np.vstack([faces, np.array(new, dtype=np.int64)]))
            groups = list(groups) + [-1] * len(new)
            if len(groups) != found.CountFacets or not mesh.is_closed(found) or not _on(
                    shape, points[new].mean(axis=1), 2.0 * values[0]):
                continue
            points, faces = mesh._arrays(found)
        crossed = 0
        if look_over and not crowded and len(faces) <= MANY:
            crossed = len(cut_core.crossing_corners(points, faces))
        if best is None or (crowded, crossed) < best[0]:
            best = (crowded, crossed), found, groups
        if not crowded and not crossed:
            break
    if best is None:
        raise MeshError(NOT_CLOSED)
    if any(best[0]) or turn or loops:
        log("lattice: FreeCAD's triangles of the body were not clean at %s: %d tries, %d gaps closed, %d edges "
            "with two sheets, %d corners cross" % ((level, turn + 1, len(loops)) + best[0]))
    if best[0][0]:
        raise MeshError(TOUCHES)
    return best[1:]


def _solid_by_solid(shape, values):
    """The triangles and their faces' numbers. Solids of one body that touch along an edge only would come
    as one mesh with four triangles on that edge: each has its own points here."""
    from . import mesh

    if len(shape.Solids) < 2:
        return mesh.tessellate_shape(shape, *values)
    known, points, faces, groups, count = shape.Faces, [], [], [], 0
    for solid in shape.Solids:
        found, own = mesh.tessellate_shape(solid, *values)
        number = [next((k for k, f in enumerate(known) if f.isSame(face)), -1) for face in solid.Faces]
        p, f = mesh._arrays(found)
        points.append(p), faces.append(f + count)
        groups += [number[n] for n in own]
        count += len(p)
    return mesh.from_topology(np.concatenate(points), np.concatenate(faces)), groups


def _on(shape, places, near):
    """Whether all the places lie on the solid's faces (the middles of triangles that close a gap)."""
    import FreeCAD as App
    import Part

    if len(places) > 200:
        return False
    faces = Part.Compound(shape.Faces)
    return all(faces.distToShape(Part.Vertex(App.Vector(*map(float, p))))[0] <= near for p in places)


CROSSED = (tr("The body's own triangles cross each other somewhere, so the lattice cannot be cut off at its faces. "
           "Choose Skin: All Faces, or repair the body first (a mesh body: MESH > Repair)."))
TOUCHES = (tr("The body touches itself along an edge (more than two of its faces meet there), so it is not clear what "
           "is inside. Make it a little thicker or thinner there."))
NOT_CLOSED = (tr("FreeCAD leaves gaps in this body when it makes triangles of it, so it has no inside to fill. That "
              "comes from faces that meet at a very flat angle: change the body a little there. Or go by MESH: "
              "Tessellate, Repair (it closes the gaps flat), then fill the mesh body."))


def fills_hollow(obj):
    return obj.Fill == HOLLOW


def wall_of(obj):
    """How thick the wall is that the lattice gets; 0: none (or it is in a hollow: the body's own is
    round it)."""
    return 0.0 if obj.SkinOn == BARE or fills_hollow(obj) else float(obj.Skin)


def has_wall(obj):
    """Whether there is a wall round the lattice: its own skin, or that of the hollow it fills."""
    return obj.SkinOn != BARE or fills_hollow(obj)


def blend_of(obj):
    return float(obj.Blend) if has_wall(obj) else 0.0


def drain_of(obj, container):
    """What the step asks of drain holes (lattice_drain_core.Drain); None: nothing. `container`: the component's
    place in the design. Up is the design's Z as the part stood when the holes were asked for: a component turned
    later (in an assembly) keeps its holes where they are."""
    if not obj.Drain:
        if obj.DrainUp.Length > 0:
            obj.DrainUp = (0, 0, 0)
        return None
    if not has_wall(obj):
        return None
    from . import lattice_drain_core as draining

    import FreeCAD as App

    back = container.inverse()
    faces = None
    if any(True for _face in _faces(obj.DrainFaces)):
        faces = face_triangles(obj.DrainFaces, back)
        if faces is None:
            raise MeshError(tr("Some of the faces picked for the drain holes are gone from the body: edit the step and "
                            "pick them again."))
    near = [tuple(q) for q in obj.DrainNear][:1]
    if not obj.DrainUp.Length > 0:
        obj.DrainUp = back.Rotation.multVec(App.Vector(0, 0, 1))
    return draining.Drain(float(obj.DrainDiameter), faces, near[0] if near else None,
                          tuple(obj.DrainUp))


def _at(container, point):
    """A point of the component, in the design."""
    import FreeCAD as App

    return tuple(container.multVec(App.Vector(*point)))


def hollow_volume(body):
    """How much the closed hollows of a body hold, the box round them, their surface; (0.0, None, 0.0): it has
    none."""
    from . import mesh

    volume, box, area = 0.0, None, 0.0
    try:
        if mesh.is_mesh(body):
            found = core.hollows(*mesh._arrays(body.Mesh))
            if found is not None:
                points, faces = found[0]
                size = points.max(axis=0) - points.min(axis=0)
                volume, box = core._volume(points, faces), tuple(size)
                area = float(core._areas(points, faces).sum())
        else:
            for solid in body.Shape.Solids:
                outer = solid.OuterShell
                for shell in solid.Shells:
                    if not shell.isSame(outer):
                        import Part

                        volume += abs(Part.Solid(shell).Volume)
                        area += shell.Area
                        b = shell.BoundBox
                        size = (b.XLength, b.YLength, b.ZLength)
                        box = size if box is None else tuple(max(x) for x in zip(box, size))
    except Exception:
        return 0.0, None, 0.0
    return volume, box, area


def _skinned(obj, groups, solid):
    """Which of the triangles have a wall behind them; None: all of them."""
    if obj.SkinOn != OPEN:
        return None
    if solid is None:
        raise MeshError(tr("Open faces can be picked on a solid body only, not on a mesh body. Choose All "
                        "Faces or None, or plane-cut the mesh after the lattice."))
    picked = list(_faces(obj.OpenFaces))
    if not picked:
        raise MeshError(tr("Pick the faces that stay open (none was picked)."))
    if None in picked:
        raise MeshError(FACES_GONE)
    known = [(f.CenterOfMass, f.Area) for f in solid.Faces]
    opened = set()
    for face in picked:
        at, area = face.CenterOfMass, face.Area
        found = [n for n, (c, a) in enumerate(known)
                 if c.distanceToPoint(at) < 1e-5 and abs(a - area) <= 1e-6 * max(a, area)]
        if not found:
            raise MeshError(FACES_GONE)
        opened.update(found)
    if len(opened) == len(known):
        raise MeshError(tr("All the faces are open: choose Skin: None instead."))
    return ~np.isin(np.asarray(groups), sorted(opened))


FACES_GONE = tr("Some of the open faces are gone from the body: edit the step and pick them again.")


def _faces(links):
    """The faces (shapes in the design) of a link's picks; None for one that is gone."""
    import Part

    from . import mesh

    for obj, subs in links or []:
        place = mesh.container_placement(obj)  # (Part.getShape leaves out where the component stands)
        for sub in [subs] if isinstance(subs, str) else subs:
            if not sub.split(".")[-1].startswith("Face"):
                continue
            try:
                shape = Part.getShape(obj, sub, needSubElement=True)
            except Exception:
                shape = None
            if shape is None or shape.isNull() or shape.ShapeType != "Face":
                yield None
                continue
            shape.Placement = place.multiply(shape.Placement)
            yield shape


def source_stamp(obj):
    """What the bodies it reads are now: the same again, the same lattice."""
    read = [obj.Source]
    for prop in ("StartFaces", "EndFaces", "OpenFaces", "DrainFaces"):
        read += [o for o, _subs in getattr(obj, prop) or []]
    return tuple(_stamp(o) for o in read)


def _stamp(source):
    from . import mesh

    if source is None:
        return None
    if mesh.is_mesh(source):
        return source.Name, mesh.mesh_stamp(source), tuple(mesh.global_placement(source).toMatrix().A)
    shape = source.Shape
    if shape.isNull():
        return source.Name, None
    return source.Name, shape_id.of(shape), tuple(source.getGlobalPlacement().toMatrix().A)


# ------------------------------------------------------------------ the lattice
def cell_size(obj):
    if obj.CellSizing == SIZINGS[0]:
        return (float(obj.CellSize),) * 3
    return tuple(float(getattr(obj, "CellSize" + axis)) for axis in "XYZ")


def pattern_of(obj):
    """The cells in the component's coordinates: a corner of one at its origin, unless moved."""
    return core.Pattern(
        obj.CellShape,
        cell_size(obj),
        [float(getattr(obj, "Move" + axis)) for axis in "XYZ"],
        turned(*(float(getattr(obj, "Turn" + axis)) for axis in "XYZ")) if any(
            float(getattr(obj, "Turn" + axis)) for axis in "XYZ") else np.eye(3),
    )


def turned(x, y, z):
    """Turned about X, then about Y, then about Z (degrees), as a 3 x 3 rotation."""
    out = np.eye(3)
    for axis, angle in enumerate((x, y, z)):
        i, j = (axis + 1) % 3, (axis + 2) % 3
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        m = np.eye(3)
        m[i, i], m[i, j], m[j, i], m[j, j] = c, -s, s, c
        out = m @ out
    return out


def by_thickness(obj):
    return obj.DensityBy == "Thickness"


def values_of(obj):
    """(first, last) density: parts of 1, or mm."""
    if by_thickness(obj):
        return float(obj.Thickness), float(obj.EndThickness)
    return float(obj.Solidity) / 100.0, float(obj.EndSolidity) / 100.0


def density_of(obj, points, faces, inverse=None):
    """The density (lattice_core.Even and the others) in the component's coordinates, for a body of
    these points and faces there. `inverse`: from the design to the component."""
    first, last = values_of(obj)
    if obj.Grading == EVEN or first == last:
        return core.Even(first)
    lo, hi, skin = points.min(axis=0), points.max(axis=0), wall_of(obj)
    if obj.Grading == ALONG:
        axis = DIRECTIONS.index(obj.GradeDirection)
        return core.Along(first, last, [float(axis == i) for i in range(3)],
                          float(lo[axis]) + skin, float(hi[axis]) - skin)
    if obj.Grading == INWARD:
        return core.by_depth(points, faces, first, last, float(obj.GradeLength), skin)
    ends = []
    for prop in ("StartFaces", "EndFaces"):
        found = face_triangles(getattr(obj, prop), inverse)
        if found is None:
            raise MeshError(
                tr("Pick the faces where the change of density starts (their faces are gone, or none was picked).")
                if prop == "StartFaces" else
                tr("Pick the faces where the change of density ends (their faces are gone, or none was picked)."))  # fmt: skip
        ends.append(found)
    return core.between_faces(ends[0], ends[1], first, last, lo, hi)


def face_triangles(links, inverse=None):
    """(points, faces) of linked faces, in the component's coordinates; None: there are none."""
    points, faces, count = [], [], 0
    for shape in _faces(links):
        if shape is None:
            return None
        p, f = shape.tessellate(0.05)
        if inverse is not None:
            p = [inverse.multVec(q) for q in p]
        points.append(np.array([(q.x, q.y, q.z) for q in p]))
        faces.append(np.array(f, dtype=np.int64) + count)
        count += len(p)
    if not count:
        return None
    return np.concatenate(points), np.concatenate(faces)


def uses(obj, prop):
    """Whether one of the step's numbers has a part in the lattice as it is asked now."""
    graded, thick = obj.Grading != EVEN, by_thickness(obj)
    if prop.startswith("CellSize"):
        return (prop == "CellSize") == (obj.CellSizing == SIZINGS[0])
    if prop.startswith(("Move", "Turn")):
        return abs(float(getattr(obj, prop))) > 1e-12 or prop in dict(obj.ExpressionEngine)
    return {
        "Solidity": not thick, "Thickness": thick, "EndSolidity": graded and not thick,
        "EndThickness": graded and thick, "GradeLength": obj.Grading == INWARD,
        "Skin": obj.SkinOn != BARE and not fills_hollow(obj),
        "Blend": has_wall(obj) and (float(obj.Blend) > 0 or prop in dict(obj.ExpressionEngine)),
        "DrainDiameter": has_wall(obj) and bool(obj.Drain),
    }.get(prop, True)


def is_draft(obj):
    return _key(obj) in DRAFTS


def draft(obj, on):
    """A dialog shows the step quickly, on a coarse grid, until OK."""
    (DRAFTS.add if on else DRAFTS.discard)(_key(obj))


def _key(obj):
    return "%s/%s" % (obj.Document.Name, obj.Name)


def refinement_of(obj):
    return "Draft" if is_draft(obj) else obj.Refinement


def estimate(obj, refinement=None):
    """(triangles, seconds) the step comes to, about; None when it cannot be told."""
    found = _size(obj, refinement)
    return found[:2] if found else None


def too_big(obj, refinement=None):
    """Why the step is too big to be worked out ("": it is not, or that cannot be told)."""
    found = _size(obj, refinement)
    return found[2] if found else ""


def _size(obj, refinement=None):
    """(triangles, seconds, why that is too big or "")."""
    from . import mesh

    try:
        source = _source(obj)
        if mesh.is_mesh(source):
            volume, box, area = abs(source.Mesh.Volume), source.Mesh.BoundBox, float(source.Mesh.Area)
        else:
            volume, box, area = source.Shape.Volume, source.Shape.BoundBox, source.Shape.Area
        sides = (box.XLength, box.YLength, box.ZLength)
        bare = 1.0 if obj.SkinOn == BARE else 0.0
        if fills_hollow(obj):
            volume, sides, area = hollow_volume(source)
            bare = 1.0
            if not volume:
                return None
        elif obj.SkinOn == OPEN and area > 0:
            bare = min(1.0, sum(f.Area for f in _faces(obj.OpenFaces) if f is not None) / area)
        first, last = values_of(obj)
        low, high = (first, first) if obj.Grading == EVEN else sorted((first, last))
        points, triangles = core.estimate(
            pattern_of(obj), refinement or refinement_of(obj), low, high, by_thickness(obj),
            wall_of(obj), volume, sides, bare, fills_hollow(obj), area,
            first if obj.Grading == INWARD else None, blend_of(obj),
            _part_left(obj, low, high, volume, area, bare, box, sides, (refinement or refinement_of(obj)) == "Draft"))
        said = core.too_big(points, triangles, pattern_of(obj), bool(bare))
        if (refinement or refinement_of(obj)) == "Draft" and core.LOOK < triangles and not said:
            return core.LOOK, 1.5, ""  # (only a slice of it is made)
        draft = (refinement or refinement_of(obj)) == "Draft"
        inside = points * volume / max(sides[0] * sides[1] * sides[2], 1e-9)  # (the grid's points in the body)
        each = SECONDS_A_TRIANGLE[0 if not bare else 1 if draft else 2]
        took = 0.4 + SECONDS_A_POINT[0] * points + SECONDS_A_POINT[1] * inside + each * triangles
        if blend_of(obj) and not by_thickness(obj):
            step = core.first_step(pattern_of(obj), blend_of(obj), sides)
            took += SECONDS_A_GUESS * float(np.prod(sides)) / step**3
        if obj.Drain and has_wall(obj) and not draft:
            size = cell_size(obj)
            pipes = 2.0 * sides[0] * sides[1] / (size[0] * size[1]) if obj.CellShape == "2.5D X-Cell" else 2.0
            took += SECONDS_A_DRAIN[0] * triangles + SECONDS_A_DRAIN[1] * min(pipes, 400.0)
        return triangles, took, said
    except Exception:
        return None


def _asked(obj):
    """What decides how much of its solidity a blend leaves the lattice: the same again, the same part."""
    names = ["CellShape", "Fill", "SkinOn", "Skin", "Blend", "DensityBy", "Grading", "GradeDirection", "GradeLength",
             "Solidity", "EndSolidity"] + [w + axis for w in ("Move", "Turn") for axis in "XYZ"]
    faces = tuple((o.Name, tuple(subs)) for prop in ("StartFaces", "EndFaces", "OpenFaces")
                  for o, subs in getattr(obj, prop) or [])
    return (tuple(cell_size(obj)), faces, source_stamp(obj)) + tuple(
        getattr(v, "Value", v) for v in (getattr(obj, name) for name in names))


def _part_left(obj, low, high, volume, area, bare, box, sides, look):
    """How much of its solidity the blend leaves the lattice: what the last computing (the quick look too) found,
    else about, from a small block (lattice_core.part_left). `look`: before a quick look, which is to stay quick."""
    from . import mesh

    blend = blend_of(obj)
    if not blend or by_thickness(obj):
        return 1.0
    asked, facts = _asked(obj), facts_of(obj)
    if facts and facts.get("for") == asked:
        return facts["part"]
    if look:
        return 1.0
    known = mesh._cache(obj).get("lattice_part")
    if known is None or known[0] != asked:
        hollow = fills_hollow(obj)  # (`bare`: how much of the surface has no skin; all of a hollow's has one)
        middle = np.array([box.XMin + box.XMax, box.YMin + box.YMax, box.ZMin + box.ZMax]) / 2.0
        known = asked, core.part_left(pattern_of(obj), low, high, wall_of(obj), blend, volume,
                                      area * (1.0 if hollow else 1.0 - bare), middle - np.asarray(sides) / 2.0,
                                      sides, hollow)
        mesh._cache(obj)["lattice_part"] = known
    return known[1]


# Measured 2026-12-23 on 119 lattices, one at a time on one core. Right within a factor of 2: where the faces cut
# the lattice off it is worked out one to three times, until the solidity is right and no triangle is too thin.
SECONDS_A_POINT = (0.25e-6, 2e-6)  # of the grid, and once more for those in the body
SECONDS_A_DRAIN = (1.3e-6, 0.3)  # with drain holes: for each triangle (which space is where), and for each hole
SECONDS_A_GUESS = 6e-6  # of the first look at how much of the solidity the blend takes
SECONDS_A_TRIANGLE = (0.8e-6, 3e-6, 9e-6)  # with a skin all round; cut off by the faces: a quick look, the result


def seconds(obj):
    """About how long the step takes to work out (mesh.compute shows the progress from a second on)."""
    found = estimate(obj)
    return found[1] if found else None


def compute(obj):
    """(mesh in the design, None, what to say) of a step: called by mesh._compute."""
    try:
        return _compute(obj)
    except LatticeError as exc:
        raise MeshError(str(exc) + (" " + FILLED if _filled_before(obj) else ""))


STOPPED = (tr("Cancelled: the lattice is not worked out, and the body stays solid until it is. To do it, press OK in this "
           "step's dialog (a double-click on it in the timeline opens it)."))
def _without_noise(points):
    """Without what turning a body and turning it back left in the last digits (some 0.00001 mm): of two places as
    good as each other, a drain hole went into one or the other by it. As they are where points would meet."""
    even = np.round(np.asarray(points, dtype=float), 4) + 0.0
    return even if len(np.unique(even, axis=0)) == len(np.unique(points, axis=0)) else points


FILLED = tr("This body has a lattice already: to change that one, double-click its step in the timeline.")


def _filled_before(obj):
    """Whether the body it fills has a lattice in it already."""
    from . import mesh

    source = getattr(obj, "Source", None)
    return mesh.is_mesh(source) and any(mesh.kind(step) == KIND for step in mesh.history(source))


def _compute(obj):
    from . import mesh

    if bodies.is_suppressed(obj) or mesh.held(obj):
        return skin_mesh(obj), None, ""
    skin, groups, solid = _skin(obj)
    from . import mesh_fast_core

    container = mesh.container_placement(obj)
    moved = not container.isIdentity()
    if moved:
        skin = skin.copy()
        skin.transform(container.inverse().toMatrix())
    points, faces = mesh._arrays(skin)
    if moved:  # (there and back again: a part that stands elsewhere is the same part, not nearly)
        points = _without_noise(points)
    found = mesh_fast_core.check(points, faces)
    if not found["closed"]:
        raise MeshError(tr("The body is not closed (it has gaps), so it has no inside to fill. MESH > Repair "
                        "can close a mesh body."))
    if found["inside_out"]:
        raise MeshError(tr("The body's faces point inward: MESH > Reverse Normal, or Repair, first."))
    whole = abs(core._volume(points, faces))
    pattern = pattern_of(obj)
    thickness, wall, refinement = by_thickness(obj), wall_of(obj), refinement_of(obj)
    in_hollow = fills_hollow(obj)
    room = points, faces
    skinned = None
    if in_hollow:
        hollow = core.hollows(points, faces)
        if hollow is None:
            raise MeshError(core.NO_HOLLOW)
        room = hollow[0]
    else:
        if obj.SkinOn != BARE and not wall > 0:
            raise MeshError(tr("The skin must be thicker than 0 (or choose Skin: None)."))
        skinned = _skinned(obj, groups, solid)
    density = density_of(obj, *room, container.inverse() if moved else None)
    look = refinement == "Draft"  # (the dialog shows the lattice alone, in the see-through body)
    blend, drain = blend_of(obj), drain_of(obj, container)

    def work(report):  # (plain numbers only: it may run beside the window)
        if in_hollow:
            return core.fill_hollows(points, faces, pattern, density, refinement, thickness, report, look,
                                     blend, drain)
        return core.make(points, faces, pattern, density, wall, refinement, thickness, report,
                         skinned, look, blend, drain)

    body = points, faces
    try:
        points, faces, facts = mesh.aside(work)
    except LatticeError as exc:
        if str(exc) == cut_core.NOT_CLEAN and len(cut_core.crossing_corners(*body)):
            raise MeshError(CROSSED) from None
        raise
    result = mesh.from_topology(points, faces)
    if result.CountFacets != len(faces):
        raise MeshError(tr("The lattice's triangles could not all be kept: try another refinement."))
    if moved:
        result.transform(container.toMatrix())
    facts["lumps"] = core.lumps(*body)
    if in_hollow or skinned is None and wall > 0:  # (each in its skin, whole)
        facts["pieces"] = facts["lumps"]
    facts["whole"] = whole + (facts["region"] if in_hollow else 0.0)  # (solid through and through)
    facts["volume"] = facts["whole"] - facts["empty"] - facts.get("bored", 0.0)
    facts["triangles"], facts["thickness"] = len(faces), thickness
    facts["sizes"], facts["walls"] = core.thick(
        pattern, density, thickness, facts["step"], facts["part"]), pattern.walls
    facts["holes_at"] = [_at(container, q) for q in facts.get("holes_at", ())]
    facts["drain"] = None if drain is None else (2.0 * drain.radius, drain.faces is not None)
    facts["for"] = _asked(obj)
    mesh._cache(obj)["lattice"] = facts
    return result, None, words(facts, refinement == "Draft", obj.Document)


NOZZLE = 0.4  # mm: what most filament printers put down in one line


def size_words(facts, doc=None):
    """How thick the walls or struts are, in the design's units."""
    from . import design_units

    low, high = (design_units.length_text(v, doc) for v in facts["sizes"])
    if low == high:
        text = (
            tr("walls {thickness} thick", thickness=low)
            if facts["walls"]
            else tr("struts {thickness} thick", thickness=low)
        )
    else:
        text = (
            tr("walls {low} to {high} thick", low=low, high=high)
            if facts["walls"]
            else tr("struts {low} to {high} thick", low=low, high=high)
        )
    if facts["sizes"][0] < 0.95 * NOZZLE:
        text += " " + tr("(thinner than the {width} line of most filament printers)", width=design_units.length_text(NOZZLE, doc))
    return text


def words(facts, draft=False, doc=None):
    """The line under the dialog's options, and what the step keeps about itself."""
    drains = drain_words(facts, doc)
    if draft:
        thick = size_words(facts, doc)
        text = (
            tr("{thickness}; a quick look at one slice of the lattice, coarser than the result", thickness=thick)
            if facts.get("slice")
            else tr("{thickness}; a quick look, coarser than the result", thickness=thick)
        )
        return text + (drains and ". " + drains)
    text = trn(
        "{n} triangle, {filled} % of the inside filled, {volume} % of a solid body's volume, {thickness}",
        "{n} triangles, {filled} % of the inside filled, {volume} % of a solid body's volume, {thickness}",
        facts["triangles"], n=format(facts["triangles"], ","), filled="%.1f" % (100.0 * facts["share"]), volume="%.0f" % (100.0 * facts["volume"] / facts["whole"]), thickness=size_words(facts, doc),
    )
    if facts["pieces"] > 1:
        text += ", " + (
            trn("{n} separate piece, as many as the body has", "{n} separate pieces, as many as the body has", facts["pieces"])
            if facts["pieces"] == facts["lumps"]
            else trn("{n} separate piece", "{n} separate pieces", facts["pieces"])
        )
    if facts["loose"]:
        text += ", " + trn("{n} loose crumb left out", "{n} loose crumbs left out", facts["loose"])
    asked = facts["asked"]
    if not facts["thickness"] and abs(facts["share"] - asked) > 0.02:
        text += ". " + tr(
            "It is not the {asked} % asked for: the inside has room for only a few cells",
            asked="%.1f" % (100.0 * asked),
        )
    return text + (drains and ". " + drains)


def drain_words(facts, doc=None):
    """How many empty spaces there are, how many got a hole, how many stay closed and why; "": none is closed."""
    from . import design_units

    asked, spaces = facts.get("drain"), facts.get("spaces")
    if spaces is None:  # (only a slice was looked at)
        return tr("OK makes the drain holes") if asked else ""
    if not spaces:
        return tr("No empty space is closed all round, so no drain hole is needed") if asked else ""
    if not asked:
        return trn(
            "1 empty space, closed all round", "{n} separate empty spaces, closed all round", spaces
        )
    size, picked = design_units.length_text(asked[0], doc), asked[1]
    text = tjoin(", ", [
        trn("1 empty space", "{n} separate empty spaces", spaces),
        trn("{n} drain hole of {size}", "{n} drain holes of {size}", facts["holes"], size=size)
        if facts["holes"] else tr("no drain holes of {size}", size=size)])  # fmt: skip
    if facts.get("thin"):
        text += " " + (
            tr("(it cuts into a wall of the lattice; a smaller one may not)")
            if facts["thin"] == facts["holes"] == 1
            else trn(
                "({n} cuts into a wall of the lattice; a smaller one may not)",
                "({n} cut into a wall of the lattice; a smaller one may not)",
                facts["thin"],
            )
        )
    if not facts["left"]:
        return text
    why = {
        "narrow": tr("there is no room for a hole of that size that leaves the walls and the skin beside it whole"),
        "away": tr("no straight way leads in from the picked faces") if picked else tr("no straight way leads up into them"),
        "many": tr("more holes than that are not made in one body"),
    }
    parts = [tfmt("{count}: {reason}", count=n, reason=why[k]) for k, n in facts["why"].items()] if len(facts["why"]) > 1 else [
        why[k] for k in facts["why"]]
    text += "; " + trn("{n} stays closed", "{n} stay closed", facts["left"])
    return text + " (%s)" % tjoin("; ", parts) if parts else text


def facts_of(obj):
    """What the last computing of the step came to (None: not computed since the design was opened)."""
    from . import mesh

    return mesh._cache(obj).get("lattice")

