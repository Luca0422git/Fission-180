# SPDX-License-Identifier: LGPL-2.1-or-later
"""Did the study carry what was asked? After a solve the loads as the person gave them, worked out
here from the design's own faces and masses, are held against what the constraints took. The two
come from different sides (nothing of the mesh or the solver's input is used here), so a load that
was dropped, counted twice, half covered by another body or in the wrong unit shows, where the
stresses alone look fine.

    meant(study, case)      [{"label", "kind", "force", "moment"}] about the design's origin
    compare(loads, took)    what is missing, and whether that matters ({"ok": bool, ...})
    sentence(found)         what to tell the person ("" when it balances)

Forces in N, moments in N mm. compare and sentence are pure Python."""

from . import mass_exact
from . import simulation_core as core
from . import simulation_motion_core as motion
from .i18n import tr

# CalculiX prints one force at a node: where a held face meets a face glued across a gap, the
# glue's pull on that node cannot be told from the constraint's (3342 N on a wall nothing pushed)
GLUE_NOTE = (
    tr("A constraint meets a face that is glued across a gap (Offset Bonded): its reaction force "
    "includes part of the glue's force, so it is not exact, and the loads were not checked "
    "against the reactions. The stresses and displacements are not affected.")
)
TOLERANCE = 0.02  # of the loads: a coarse mesh of a round face is off by a per cent
ROUNDED = 1e-5  # of the bolts' forces: a preload alone left 0.0005 N at the constraints
LOOSE = 0.002  # of the reactions: large ones that cancel each other are rounded


def _length(v):
    return sum(c * c for c in v) ** 0.5


def _add(a, b):
    return [x + y for x, y in zip(a, b)]


def compare(loads, took, size, balanced_only=False, inside=0.0):
    """`loads`: rows of meant(); `took`: {constraint: {"force": [3], "moment": [3]}} about the
    same point; `size`: the model's, to weigh moments against forces. `balanced_only`: Remove
    rigid body modes (nothing holds the model: the loads must cancel by themselves). `inside`:
    forces that stay inside the model (tightened bolts), whose rounding shows in the reactions."""
    total, turn = [0.0] * 3, [0.0] * 3
    scale = 0.0
    for row in loads:
        total, turn = _add(total, row["force"]), _add(turn, row["moment"])
        scale += max(_length(row["force"]), row.get("own_moment", 0.0) / (size or 1.0))
    held, held_turn, strain = [0.0] * 3, [0.0] * 3, 0.0
    for part in took.values():
        held, held_turn = _add(held, part["force"]), _add(held_turn, part["moment"])
        strain += _length(part["force"])
    missing, missing_turn = _add(total, held), _add(turn, held_turn)
    allowed = TOLERANCE * scale + LOOSE * strain + ROUNDED * inside + 1e-6
    ok = _length(missing) <= allowed and _length(missing_turn) <= allowed * (size or 1.0)
    return {
        "loads": total,
        "loads_moment": turn,
        "reactions": held,
        "missing": missing,
        "missing_moment": missing_turn,
        "ok": bool(ok),
        "balanced_only": bool(balanced_only),
        "rows": [dict(row) for row in loads],
    }


def sentence(found, force="N", per=1.0):
    """What does not add up, in plain words ("" when it does). `force`, `per`: the unit to say
    it in and how many newtons it is."""
    if not found or found.get("ok", True):
        return ""

    def say(vector):
        return "%s %s" % (core.fmt(_length(vector) / per), force)

    turning = _length(found["missing"]) <= 0.02 * max(_length(found["loads"]), 1e-9)
    if found.get("balanced_only"):
        if turning:
            return tr("The loads do not balance: they still turn the model, and nothing holds the model. These results "
                      "are wrong: add the load that is missing, or a constraint.")
        x, y, z = (core.fmt(c / per) for c in found["missing"])
        return tr("The loads do not balance: {force} is left over (X {x}, Y {y}, Z {z}), and nothing holds the model. "
                  "These results are wrong: add the load that is missing, or a constraint.",
                  force=say(found["missing"]), x=x, y=y, z=z)
    if turning:
        return (
            tr("The constraints do not take all the turning the loads give: check each load's place "
            "and direction, and solve with a finer mesh.")
        )
    return (
        tr("The model carries {carried} of the {loads} you put on it: part of a load does not act (a face "
        "partly covered by another body, or a load right on a constraint). Look at Reaction Force "
        "and check the loads before you trust these results.", carried=say(found["reactions"]), loads=say(found["loads"]))
    )


# -- what was asked, from the design ----------------------------------------------------------------
def meant(study, case=None, densities=None):
    from . import simulation, simulation_simplify

    # (the bodies as the study has them: without what Simplify takes off, so a pressure on a face
    # with a hole taken off covers the hole too)
    # (densities: the kg/m3 of 3D-printed bodies as the solve's mesh has them)
    shapes, rows = {"simplified": simulation_simplify.taken_off(study)}, []
    shapes["densities"] = densities or {}
    for item in simulation.items(study, "load", case):
        if item.Suppressed:
            continue
        data = simulation.item_data(item)
        if core.kind_info("load", data["kind"]).get("family") == "thermal":
            continue  # (heat: simulation_studies_core.heat_balance)
        if core.kind_info("load", data["kind"]).get("family") == motion.START:
            continue  # (a speed at the start pushes nothing)
        if data["kind"] in ("linear_global", "angular_global"):
            rows.append(_global_load(study, item, data["kind"], shapes))
            continue
        if data["kind"] in ("point_mass", "point_mass_auto"):
            case_now = case or simulation.active_case(study)
            rows.append(_point_mass(study, item, data["kind"], case_now))
            continue
        opts = simulation.current_options(item)
        force, moment, own = _of_item(item, data["kind"], opts, shapes)
        rows.append(_row(item.Label, data["kind"], force, moment, own))
    gravity = simulation.case_gravity(study, case or simulation.active_case(study))
    if gravity["on"]:
        rows.append(_gravity(study, gravity, shapes))
    return rows


def _row(label, kind, force, moment, own=0.0):
    return {
        "label": label,
        "kind": kind,
        "force": [float(c) for c in force],
        "moment": [float(c) for c in moment],
        "own_moment": float(own),
    }


def _picked(item, shapes):
    """[[element, ...]] per pick, in design coordinates (a split face: its pieces)."""
    from . import simulation, simulation_simplify

    found = []
    for obj, names, _moved in simulation.resolve_picks(item):
        shape = simulation._global_once(obj, shapes)
        elements = [shape.getElement(n) if n else shape for n in names]
        if shapes.get("simplified") and names and names[0]:
            study = simulation.study_of(item)
            elements = [
                e
                for n, whole in zip(names, elements)
                for e in simulation_simplify.elements(
                    study, obj, whole, simulation._element_kind(n)
                )
            ]
        found.append(elements)
    return found


def _middle(elements):
    """(size, middle) of faces, edges or corners together."""
    import FreeCAD as App

    total, middle = 0.0, App.Vector()
    for e in elements:
        if e.ShapeType == "Vertex":
            size, at = 1.0, e.Point
        else:
            size, at = (e.Area if e.ShapeType == "Face" else e.Length), e.CenterOfMass
        total, middle = total + size, middle + at * size
    return total, middle * (1.0 / total) if total else middle


def _outward(face):
    return face.normalAt(*face.Surface.parameter(face.CenterOfMass))


def _pressed(face):
    """(the sum of n dA, the sum of r x n dA) of a face, n outward: from its triangles, which
    follow its edges, where a curved face's sum is decided."""
    import FreeCAD as App

    points, triangles = face.tessellate(max(face.BoundBox.DiagonalLength, 1e-3) * 2e-4)
    area, turn = App.Vector(), App.Vector()
    for i, j, k in triangles:  # (wound so that the normal looks out of the solid)
        a, b, c = points[i], points[j], points[k]
        n = (b - a).cross(c - a) * 0.5
        area += n
        turn += ((a + b + c) * (1.0 / 3.0)).cross(n)
    return area, turn


def _of_item(item, kind, opts, shapes):
    """(force, moment about the origin, the size of a moment load itself)."""
    import FreeCAD as App

    V = App.Vector
    size = float(opts["magnitude"]) * (-1.0 if opts.get("flip") else 1.0)
    picks = [p for p in _picked(item, shapes) if p]
    everything = [e for p in picks for e in p]
    entities = picks if opts.get("per_entity") else [everything]
    force, moment, own = V(), V(), 0.0
    if kind == "pressure":
        for face in everything:
            area, turn = _pressed(face)
            force -= area * size
            moment -= turn * size
        return force, moment, own
    if kind == "hydrostatic":
        return _under_water(everything, size, opts) + (own,)
    if kind == "force":
        for elements in entities:
            total, middle = _middle(elements)
            if opts.get("direction") == "normal":
                for face in elements:
                    part = _outward(face) * (-size * face.Area / total)
                    force += part
                    moment += face.CenterOfMass.cross(part)
            else:
                part = V(*core.unit_vector(opts.get("vector") or [0, 0, -1])) * size
                if float(opts.get("limit") or 0) > 0:
                    middle = _circle_middle(elements[0], V(*opts["point"]), float(opts["limit"]))
                force += part
                moment += middle.cross(part)
        return force, moment, own
    if kind == "moment":
        for elements in entities:
            if opts.get("direction") == "normal":
                axis = _outward(elements[0])
            else:
                axis = V(*core.unit_vector(opts.get("vector") or [0, 0, 1]))
            moment += axis * size
            own += abs(size)
        return force, moment, own
    force = V(*core.unit_vector(opts.get("vector") or [0, 0, -1])) * size
    if kind == "remote_moment":
        return V(), force, abs(size)
    if kind == "remote_force":
        at = V(*[float(c) for c in opts["point"]])
    else:  # (a bearing load acts through the middle of its hole)
        _total, at = _middle(everything)
        surface = everything[0].Surface
        axis = V(surface.Axis)
        at = surface.Center + axis * (at - surface.Center).dot(axis)
    return force, at.cross(force), own


def _under_water(faces, density, opts):
    """(force, moment about the origin) of a fluid on faces: the triangles of each, cut off at
    the surface; the depth is even along a triangle, so the middles of its sides give the
    moment exactly."""
    import FreeCAD as App

    down, top = App.Vector(*core.unit_vector(opts["vector"])), App.Vector(*opts["point"])
    force, moment = App.Vector(), App.Vector()
    for face in faces:
        points, triangles = face.tessellate(max(face.BoundBox.DiagonalLength, 1e-3) * 2e-4)
        for corners in triangles:
            for a, b, c in _wet([points[i] for i in corners], top, down):
                n = (b - a).cross(c - a) * 0.5
                for p in ((a + b) * 0.5, (b + c) * 0.5, (c + a) * 0.5):
                    part = n * (-core.hydrostatic_mpa(density, (p - top).dot(down)) / 3.0)
                    force += part
                    moment += p.cross(part)
    return force, moment


def _wet(corners, top, down):
    """The part of a triangle below the surface, as triangles."""
    depth = [(p - top).dot(down) for p in corners]
    ring = []
    for i in range(3):
        j = (i + 1) % 3
        if depth[i] >= 0:
            ring.append(corners[i])
        if (depth[i] < 0) != (depth[j] < 0):
            ring.append(corners[i] + (corners[j] - corners[i]) * (depth[i] / (depth[i] - depth[j])))
    return [(ring[0], ring[i], ring[i + 1]) for i in range(1, len(ring) - 1)]


def _circle_middle(face, middle, radius):
    """The middle of the part of a circle (Limit Target) that lies on the face."""
    import math

    import FreeCAD as App

    import Part

    normal = _outward(face)
    across = normal.cross(App.Vector(1, 0, 0))
    if across.Length < 0.1:
        across = normal.cross(App.Vector(0, 1, 0))
    across.normalize()
    other, inside = normal.cross(across), []
    for ring in range(12):  # (rings of even area)
        r = radius * math.sqrt((ring + 0.5) / 12)
        for k in range(24):
            turn = 2 * math.pi * (k + 0.5 * (ring % 2)) / 24
            p = middle + across * (r * math.cos(turn)) + other * (r * math.sin(turn))
            if face.distToShape(Part.Vertex(p))[0] < 1e-4 * radius:
                inside.append(p)
    if not inside:
        return middle
    return sum(inside, App.Vector()) * (1.0 / len(inside))


def _gravity(study, gravity, shapes):
    """The weight of the bodies: density (t/mm3 in the engine's units) x volume x g."""
    pull = [c * float(gravity["g"]) for c in core.unit_vector(gravity["direction"])]
    return _on_mass(study, tr("Gravity"), "gravity", (NO_TURN, pull), shapes)


NO_TURN = ((0.0,) * 3,) * 3


def _on_mass(study, label, kind, field, shapes):
    """What a force per mass f = b + A x (`field` = (A, b), mm/s2: gravity, a global load) gives
    on the bodies: m (b + A c) in all, and its moment about the origin from the bodies' second
    moments P (the sum of x x^T dm)."""
    from . import simulation

    a, b = field
    axes = range(3)
    force, moment = [0.0] * 3, [0.0] * 3
    for body in simulation.study_bodies(study):
        _name, props, _source = simulation.study_material(study, body)
        shape = shapes.get("simplified", {}).get(body.Name)
        shape = shape if shape is not None else simulation._global_once(body, shapes)
        found = shapes.get("densities", {}).get(body.Name)
        props = props if found is None else dict(props, density=found)
        for solid, part in simulation.lattices.weighed(study, body, shape):
            found = mass_exact.solid_properties(solid)
            density, c = _tonnes(props) * part, list(found["center"])
            mass = density * found["volume"]
            own = found["inertia"]  # (about its middle, for a density of 1)
            half = (own[0][0] + own[1][1] + own[2][2]) / 2.0
            p = [
                [
                    density * ((half if r == k else 0.0) - own[r][k]) + mass * c[r] * c[k]
                    for k in axes
                ]
                for r in axes
            ]
            for r in axes:
                force[r] += mass * (b[r] + sum(a[r][k] * c[k] for k in axes))
            # t[j][k]: the sum of x_j f_k dm
            t = [
                [mass * c[r] * b[k] + sum(a[k][n] * p[n][r] for n in axes) for k in axes]
                for r in axes
            ]
            for r, (j, k) in enumerate(((1, 2), (2, 0), (0, 1))):
                moment[r] += t[j][k] - t[k][j]
    return _row(label, kind, force, moment)


def _global_load(study, item, kind, shapes):
    """A Linear or Angular Global Load on the bodies (a point mass feels it in its own row)."""
    from . import simulation, simulation_extras, simulation_extras_core

    opts = simulation.current_options(item)
    point, axis = simulation_extras.reference(item)
    if kind == "linear_global":
        field = (NO_TURN, [float(opts["magnitude"]) * c for c in axis])
    else:
        field = simulation_extras_core.turning_field(
            point, axis, opts["velocity"], opts["acceleration"]
        )
    return _on_mass(study, item.Label, kind, field, shapes)


def _point_mass(study, item, kind, case):
    """What gravity and the global loads do to a point mass, at its place."""
    import FreeCAD as App

    from . import simulation_extras, simulation_extras_core

    mass, point = simulation_extras.point_mass(study, item)
    push = App.Vector(*(simulation_extras.uniform_acceleration(study, case) or (0.0,) * 3))
    for field in simulation_extras.turning_fields(study, case):
        push += App.Vector(*simulation_extras_core.field_at(field, point))
    force = push * (mass * 1e-3)  # (kg -> t)
    return _row(item.Label, kind, force, App.Vector(*point).cross(force))


def _tonnes(props):
    """A card's density (kg/m3) in t/mm3: with mm and MPa a force in newtons."""
    return float(props.get("density") or 0.0) * 1e-12
