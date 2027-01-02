# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a study asks of a part, apart from its document, and that on a grid of cubes. Shape Optimization and Generative
Design both start here. The rules are in shape_study_core.py. No Qt.

- `setup_of(study)` (the caller's thread): the part, its material, what holds and pushes it in each load case, sampled as
  points on the true faces, the areas that stay. Any study with constraints and loads.
- `cases_of(setup, grid, solid)`, `keep_of(...)`, `problem_of(...)`: for voxel_core's solvers. NumPy and SciPy only: may
  run in a thread."""

import FreeCAD as App

from . import bodies
from . import shape_study_core as score
from . import simulation_core as core
from . import simulation_extras as extras
from .i18n import tr

SimulationError = core.SimulationError
STRAIGHT = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]


def _sim():
    from . import simulation

    return simulation


# -- what cannot be used -------------------------------------------------------------------------------
_ONE = tr("connectors join bodies, and a shape is worked out for one")
_MASS = tr("point masses are not worked out yet: use a Remote Force of their weight")
REFUSED = {
    ("constraint", "remote"): tr("a shape cannot be worked out with a Remote constraint yet: hold faces with Fixed or Pin"),
    ("constraint", "rigid_connector"): _ONE,
    ("constraint", "bolt_connector"): _ONE,
    ("load", "angular_global"): tr("a turning part loads itself by where its material is, which is not worked out yet"),
    ("load", "point_mass"): _MASS,
    ("load", "point_mass_auto"): _MASS,
}
MOVED = tr("a movement other than 0 is no load that a shape can be made for: use a Force")
NOT_USED = tr("{item} cannot be used: {reason}. Suppress it or delete it.")


def refusal(category, kind, opts):
    """Why a constraint or load cannot be used, "" when it can."""
    if kind == "displacement" and any(opts.get(a) for a in "xyz"):
        return MOVED
    return REFUSED.get((category, kind), "")


# -- the true faces as points --------------------------------------------------------------------------
class _Surface:
    """What simulation._load_forces and _constraint_rows ask of a mesh, answered with points sampled on the true faces
    and edges (no mesh is made): a "node" is such a point, its weight the area or length it stands for."""

    plain = None
    MOST = 40000  # points on one face

    def __init__(self, model, step):
        self.model, self.step = model, step
        self.points, self._known = [], {}

    def point(self, node):
        return self.points[node]

    def _add(self, sub, points, weights, normals=None):
        first = len(self.points)
        self.points += [tuple(p) for p in points]
        self._known[sub] = (list(range(first, len(self.points))), list(weights), normals)
        return self._known[sub]

    def sample(self, sub):
        """([node], [weight], normals or None) of a face, edge or corner."""
        if sub in self._known:
            return self._known[sub]
        element = self.model.getElement(sub)
        if element.ShapeType == "Vertex":
            return self._add(sub, [tuple(element.Point)], [1.0])
        if element.ShapeType == "Edge":
            count = max(int(element.Length / self.step) + 1, 2)
            points = element.discretize(2 * count + 1)
            return self._add(sub, [tuple(p) for p in points[1::2]], [element.Length / count] * count)
        middles, areas, normals = sample_face(element, max(self.step, 2.0 * (element.Area / self.MOST) ** 0.5))
        return self._add(sub, middles.tolist(), areas.tolist(), normals)

    def nodes_of(self, _model, sub):
        return self.sample(sub)[0]

    def face_weights(self, _model, sub):
        nodes, weights, _n = self.sample(sub)
        return dict(zip(nodes, weights))

    edge_weights = face_weights


def sample_face(face, step):
    """(points, areas, outward normals) of points spread over a face, about `step` mm apart."""
    import numpy as np

    sim = _sim()
    size = max(face.BoundBox.DiagonalLength, 1e-6)
    corners, triangles = face.tessellate(min(max(0.02 * step, 1e-4 * size), size))
    points, areas, normals = score.split_triangles([tuple(p) for p in corners], triangles, step)
    if len(points):
        # (the way FreeCAD turns a face's triangles is not always the face's own)
        some = range(0, len(points), max(len(points) // 7, 1))
        votes = sum(1 if np.dot(normals[i], sim._face_normal_at(face, points[i])) > 0 else -1 for i in some)
        if votes < 0:
            normals = -normals
        areas = areas * (face.Area / areas.sum())
    return points, areas, normals


# -- the setup -----------------------------------------------------------------------------------------
class Setup:
    """What a study asks. Everything in design coordinates (mm); `frame`: the grid's own axes as rows (a part that stands
    askew is turned straight for the cubes)."""

    def __init__(self):
        self.label = ""
        self.shape = None  # Part compound of the study's solids
        self.names = []  # the bodies' names
        self.material = {}  # name, youngs_mpa, poisson, density (kg/m3), yield_mpa, ultimate_mpa
        self.card = None  # the first body's ShapeMaterial: the check gives it to the new body
        self.key = None  # the study material's key in material.LIBRARY, when the study has its own
        self.basis = "yield"  # what the safety factor divides
        self.cases = []  # {"id", "label", "weight", "pull" (mm/s2 or None), "pushes", "holds"}
        self.items = []  # {"case", "category", "kind", "options", "label", "elements"}: for the check
        self.kept = []  # [(label, Part face, its points)] what is held or loaded
        self.regions = []  # the Preserve Regions: {"label", "shape", ...}
        self.limits = None  # Part shape of all the room there is (Generative Design): its sharp corners cut into the new skin
        self.asked = None  # the safety factor that was asked for: the check looks closer at what could come under 1.5 times that
        self.cube = 0.0  # mm, the cubes that the new shape is made of: the check takes nothing much smaller for a face of the form
        self.refused = []  # sentences: what a grid of cubes cannot take
        self.frame = [list(row) for row in STRAIGHT]
        self.volume = self.area = 0.0  # mm3, mm2

    @property
    def mass(self):
        """kg of the part as it is."""
        return self.volume * float(self.material.get("density") or 0.0) * 1e-9

    @property
    def straight(self):
        return self.frame == STRAIGHT

    def local(self, points):
        """Points or directions (n, 3) in the grid's own axes."""
        import numpy as np

        return np.asarray(points, float).reshape(-1, 3) @ np.asarray(self.frame, float).T

    def placement(self):
        """The App.Placement that takes the grid's axes back into the design."""
        r = self.frame
        return App.Placement(App.Matrix(r[0][0], r[1][0], r[2][0], 0, r[0][1], r[1][1], r[2][1], 0,
                                        r[0][2], r[1][2], r[2][2], 0, 0, 0, 0, 1))

    def local_shape(self, shape=None):
        """The part (or another shape of the design) in the grid's axes."""
        shape = shape or self.shape
        if self.straight:
            return shape
        return shape.transformed(self.placement().inverse().toMatrix(), True)


def frame_of(shape):
    """The axes the part is square to, as rows, by its largest flat faces: each near X, Y, Z of the design."""
    import numpy as np

    sim, found = _sim(), []  # [[normal, area]]
    for face in shape.Faces:
        if not sim._flat(face):
            continue
        n = np.array(tuple(face.normalAt(*sim._middle_uv(face))))
        row = next((r for r in found if abs(r[0] @ n) > 1 - 1e-7), None)
        if row is None:
            found.append([n, face.Area])
        else:
            row[1] += face.Area
    found.sort(key=lambda r: -r[1])
    if not found or found[0][1] < 0.1 * shape.Area:
        return [list(row) for row in STRAIGHT]
    first = found[0][0]
    second = next((n for n, _a in found[1:] if abs(n @ first) < 1e-6), None)
    if second is None:
        if np.abs(first).max() > 1 - 1e-9:
            return [list(row) for row in STRAIGHT]
        second = np.cross(first, np.eye(3)[int(np.argmin(np.abs(first)))])
        second /= np.linalg.norm(second)
    axes = np.array([first, second, np.cross(first, second)])
    if (np.abs(axes).max(axis=1) > 1 - 1e-9).all():
        return [list(row) for row in STRAIGHT]
    out, left = [], [0, 1, 2]
    for want in np.eye(3):  # (each named after the design's axis it is nearest to)
        k = max(left, key=lambda i: abs(axes[i] @ want))
        left.remove(k)
        out.append(axes[k] * (1.0 if axes[k] @ want >= 0 else -1.0))
    if np.linalg.det(np.array(out)) < 0:
        out[2] = -out[2]
    return [row.tolist() for row in out]


def picked(item):
    """[Part element in design coordinates] of what an item is on now."""
    out, shapes = [], {}
    for obj, names, _moved in _sim().resolve_picks(item):
        if obj.Name not in shapes:
            shapes[obj.Name] = bodies.global_shape(obj, copy=False)
        out += [shapes[obj.Name].getElement(n) for n in names if n]
    return out


def setup_of(study, bodies_=None, material=None, step=None, square=True):
    """The Setup of a study (caller's thread). bodies_: instead of the study's; material: a key of material.LIBRARY
    instead of the first body's study material; step: how far apart (mm) the faces are sampled, about half a cube; square: a part that stands
    askew is turned straight for the cubes."""
    import Part

    sim = _sim()
    out = Setup()
    out.label = study.Label
    found = list(bodies_ if bodies_ is not None else sim.study_bodies(study))
    if not found:
        raise SimulationError(tr("The study has no solid body."))
    out.names = [b.Name for b in found]
    out.cube = 2.0 * (step or 0.0)
    solids = [s for b in found for s in bodies.global_shape(b, copy=False).Solids]
    out.shape = Part.makeCompound(solids)
    out.volume, out.area = sum(s.Volume for s in solids), sum(s.Area for s in solids)
    out.card, out.key = getattr(found[0], "ShapeMaterial", None), material
    out.basis = sim.body_basis(study, found[0])
    if material is None:
        name, props, _source = sim.study_material(study, found[0])
        out.key = sim.study_data(study)["materials"].get(found[0].Name)
    else:
        from . import material as library

        row = library.entry(material)
        if row is None:
            raise SimulationError(tr("Unknown material {material}.", material="%r" % (material),))
        name, props = sim.card(library.material_of(row))
    out.material = dict(props, name=name)
    if square:
        out.frame = frame_of(out.shape)
    if step is None:
        step = 0.5 * (out.volume / score.DETAILS["fine"]) ** (1.0 / 3.0)
    mesh = _Surface(out.shape, step)
    index = sim._model_index(out.shape)
    kept = {}
    for row in sim.load_cases(study):
        case = {"id": row["id"], "label": row["label"], "weight": 1.0, "pushes": [], "holds": []}
        case["pull"] = extras.uniform_acceleration(study, row["id"])
        out.cases.append(case)
        for item in sim.items(study, None, row["id"]):
            data = sim.item_data(item)
            category, kind = data["category"], data["kind"]
            if item.Suppressed or category not in ("constraint", "load"):
                continue
            opts = sim.current_options(item)
            why = refusal(category, kind, opts)
            if why:
                out.refused.append(score.fill(NOT_USED, item=item.Label, reason=why))
                continue
            if core.kind_info(category, kind).get("family") == "global":
                continue  # (in "pull")
            subs = sim.map_picks(item, out.shape, None, index)
            if not subs:
                raise SimulationError(tr("{item} is not on a face, edge or corner of the study's body.", item=item.Label))
            out.items.append({"case": row["id"], "category": category, "kind": kind, "options": opts,
                              "label": item.Label, "elements": picked(item)})
            if category == "constraint":
                case["holds"] += _holds(item, out.shape, mesh, subs)
            else:
                case["pushes"].append(_push(item, kind, opts, out.shape, mesh, subs))
            for sub in subs:
                if sub.startswith("Face"):
                    kept.setdefault(sub, item.Label)
    for sub, label in kept.items():
        out.kept.append((label, out.shape.getElement(sub), [mesh.points[n] for n in mesh.sample(sub)[0]]))
    out.regions = [region_of(item, step) for item in sim.items(study, score.CATEGORY) if not item.Suppressed]
    return out


def _holds(item, model, mesh, subs):
    """[{"label", "points", "axes" (3 bool) or "along" (a direction for each point)}] of a constraint."""
    rows, _nodes = _sim()._constraint_rows(item, model, mesh, subs)
    axes, along = {}, []
    for node, _label, kind, what in rows:
        if kind == "spc":
            axes.setdefault(node, [False] * 3)[what[0]] = True
        else:
            along.append((node, what))
    groups, turns, order = {}, {}, []
    for node, on in axes.items():
        groups.setdefault(tuple(on), []).append(mesh.points[node])
    out = [{"label": item.Label, "points": points, "axes": on} for on, points in groups.items()]
    for node, direction in along:  # (a point held along two directions is in two entries)
        n = turns[node] = turns.get(node, -1) + 1
        if len(order) <= n:
            order.append(([], []))
        order[n][0].append(mesh.points[node])
        order[n][1].append(list(direction))
    return out + [{"label": item.Label, "points": p, "along": d} for p, d in order]


def _push(item, kind, opts, model, mesh, subs):
    """{"label", "points", "forces"} of a load."""
    import numpy as np

    faces = [s for s in subs if s.startswith("Face")]
    limited = kind == "force" and float(opts.get("limit") or 0) > 0
    if kind in ("pressure", "hydrostatic") or limited:
        rows = [mesh.sample(s) for s in faces]
        points = np.array([mesh.points[n] for r in rows for n in r[0]]).reshape(-1, 3)
        areas = np.array([w for r in rows for w in r[1]])
        normals = np.concatenate([r[2] for r in rows]) if rows else np.zeros((0, 3))
        size = float(opts["magnitude"]) * (-1.0 if opts.get("flip") else 1.0)
        if kind == "pressure":
            forces = -size * areas[:, None] * normals
        elif kind == "hydrostatic":
            down = np.array(core.unit_vector(opts.get("vector") or [0, 0, -1]))
            depth = np.maximum((points - np.array([float(c) for c in opts["point"]])) @ down, 0.0)
            if not depth.any():
                raise SimulationError(core.NOTHING_UNDER_WATER % item.Label)
            forces = -(core.hydrostatic_mpa(size, 1.0) * depth * areas)[:, None] * normals
        else:
            middle = np.array([float(c) for c in opts["point"]])
            inside = np.linalg.norm(points - middle, axis=1) <= float(opts["limit"])
            if not inside.any():
                raise SimulationError(core.LIMIT_MISSES % item.Label)
            shares = np.where(inside, areas, 0.0)
            forces = (size / shares.sum()) * shares[:, None] * np.array(core.unit_vector(opts["vector"]))
        return {"label": item.Label, "points": points, "forces": forces}
    found = _sim()._load_forces(item, model, mesh, subs)
    if not found:
        raise SimulationError(tr("{item} found nothing to push on.", item=item.Label))
    nodes = list(found)
    return {"label": item.Label, "points": np.array([mesh.points[n] for n in nodes]),
            "forces": np.array([found[n] for n in nodes])}


# -- preserve regions ----------------------------------------------------------------------------------
def region_of(item, step=1.0):
    """A Preserve Region as plain data: {"label", "shape", "faces", "points", "depth"} or cells_in's geometry."""
    opts = core.options(score.CATEGORY, "region", _sim().item_data(item)["options"])
    elements = picked(item)
    if not elements:
        raise SimulationError(tr("{item} lost what it was on: edit it and pick again.", item=item.Label))
    if opts["shape"] != "faces":
        return dict(region_shape(opts, elements[0]), label=item.Label)
    points = [p for face in elements for p in sample_face(face, step)[0].tolist()]
    return {"label": item.Label, "shape": "faces", "points": points, "depth": float(opts["depth"]), "faces": elements}


def region_shape(opts, element):
    """A box, cylinder or sphere region about a picked face, edge or corner: {"shape", "centre", "axes", "sizes" or
    "radius" and "length"}."""
    centre, axis, radius, length = about(element)
    out = {"shape": opts["shape"], "centre": list(centre), "axes": _frame_on(axis)}
    if opts["shape"] == "box":
        given = [float(s) for s in opts["sizes"]]
        if any(given):  # (typed sizes are along X, Y and Z of the design)
            out["axes"] = [list(row) for row in STRAIGHT]
        out["sizes"] = [g or s for g, s in zip(given, (3.0 * radius, 3.0 * radius, length))]
    else:
        out["radius"] = float(opts["radius"]) or 1.5 * radius
        out["length"] = float(opts["length"]) or length
    return out


def _frame_on(axis):
    """Three unit rows, the third along `axis`."""
    a = App.Vector(*axis)
    a.normalize()
    u = a.cross(App.Vector(1, 0, 0) if abs(a.x) < 0.9 else App.Vector(0, 1, 0))
    u.normalize()
    return [[c.x, c.y, c.z] for c in (u, a.cross(u), a)]


def about(element):
    """(middle, axis, radius, length) of a picked face, edge or corner."""
    if element.ShapeType == "Vertex":
        return tuple(element.Point), (0.0, 0.0, 1.0), 2.0, 4.0
    size = max(element.optimalBoundingBox(False, False).DiagonalLength, 1e-3)
    if element.ShapeType == "Face":
        surface = element.Surface
        if "Cylinder" in surface.TypeId:
            axis, centre = surface.Axis, surface.Center
            along = [(p - centre).dot(axis) for p in element.tessellate(size / 50.0)[0]]
            middle = centre + axis * ((min(along) + max(along)) / 2.0)
            return tuple(middle), tuple(axis), surface.Radius, max(along) - min(along)
        u, v = _sim()._middle_uv(element)
        return tuple(element.CenterOfMass), tuple(element.normalAt(u, v)), size / 4.0, size / 4.0
    curve = element.Curve
    if "Circle" in curve.TypeId:
        return tuple(curve.Center), tuple(curve.Axis), curve.Radius, curve.Radius
    middle = element.valueAt((element.FirstParameter + element.LastParameter) / 2.0)
    axis = element.valueAt(element.LastParameter) - element.valueAt(element.FirstParameter)
    return tuple(middle), tuple(axis if axis.Length > 1e-9 else App.Vector(0, 0, 1)), size / 10.0, size


# -- on the cubes (any thread) -------------------------------------------------------------------------
def cases_of(setup, grid, solid):
    """[voxel_core.Case] of a Setup on the cells `solid` (bool) of `grid`."""
    import numpy as np

    from . import voxel_core

    snap = score.Snapper(grid, solid)
    out = []
    for row in setup.cases:
        case = voxel_core.Case(row["label"], row["weight"])
        if row["pull"]:
            case.pull = setup.local([row["pull"]])[0]
        for push in row["pushes"]:
            nodes, forces = snap.forces(setup.local(push["points"]), setup.local(push["forces"]))
            case.nodes = np.concatenate([case.nodes, nodes])
            case.forces = np.vstack([case.forces, forces])
        for hold in row["holds"]:
            nodes, nearest = snap.on(setup.local(hold["points"]))
            if "along" in hold:
                case.guide(nodes, setup.local(hold["along"])[nearest])
            elif all(hold["axes"]) or setup.straight:
                case.hold(nodes, hold["axes"])
            else:
                for axis in range(3):
                    if hold["axes"][axis]:
                        case.guide(nodes, np.tile(setup.local([STRAIGHT[axis]])[0], (len(nodes), 1)))
        out.append(case)
    return out


def keep_of(setup, grid, solid, keep_loaded=True, depth=0.0, notes=None):
    """bool cells that stay: under what is held and loaded, and the Preserve Regions. depth: mm, 0 = two cubes. notes: a list
    that gets a sentence for each that is thinner than a cube (one layer stays) or has no material in it."""
    import numpy as np

    keep = np.zeros(grid.shape, bool)
    said, fmt = [], score.fmt

    def thin(label, deep):
        if deep < grid.step * (1.0 - 1e-6):
            said.append(score.fill(score.THIN_KEEP, item=label, depth=fmt(deep, 3), cube=fmt(grid.step, 3)))

    depth = depth or score.KEEP_CUBES * grid.step
    if keep_loaded and setup.kept:
        thin(tr("What is held or loaded"), depth)
        for _label, _face, points in setup.kept:
            keep |= score.cells_near(grid, solid, setup.local(points), depth)
    for region in setup.regions:
        if region["shape"] == "faces":
            deep = region["depth"] or depth
            thin(region["label"], deep)
            cells = score.cells_near(grid, solid, setup.local(region["points"]), deep)
        else:
            turned = dict(region, centre=setup.local([region["centre"]])[0], axes=setup.local(region["axes"]))
            turned, grown = score.at_least_a_cube(turned, grid.step)
            cells = score.cells_in(grid, solid, turned)
            if grown and cells.any():
                said.append(score.fill(score.SMALL_KEEP, item=region["label"], cube=fmt(grid.step, 3)))
        if not cells.any():
            said.append(score.fill(score.EMPTY_KEEP, item=region["label"]))
        keep |= cells
    if notes is not None:
        notes += said
    return keep


def problem_of(setup, grid, solid, keep=None):
    """voxel_core.Problem: material may stay or go in the cells `solid`, less the ones that stay."""
    from . import voxel_core

    card = setup.material
    return voxel_core.Problem(
        grid, solid, keep_of(setup, grid, solid) if keep is None else keep, e=float(card["youngs_mpa"]),
        nu=float(card["poisson"]), density=float(card.get("density") or 0.0) * 1e-12, yield_=core.strength(card, setup.basis),
        cases=cases_of(setup, grid, solid),
    )
