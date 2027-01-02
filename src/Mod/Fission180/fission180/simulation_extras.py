# SPDX-License-Identifier: LGPL-2.1-or-later
"""Global loads, point masses, connectors and Simplify of a simulation study, the document
side (no Qt): what they are on in the design, and what they put into CalculiX's input. The
numbers are in simulation_extras_core.py, the dialogs in simulation_extras_ui.py, the kinds and
their options in simulation_core.py. Spec: docs/fission180/parity/simulation.md, "Global loads,
point masses, connectors and Simplify".

They are study items like any other (simulation.ItemProxy), so undo, saving, load cases, Clone
and the browser come with them. An item whose picks are for different things (a bolt's head and
nut, a connector's anchor and what it joins, Point Mass (Auto)'s bodies and faces) keeps one
word per pick beside them ("roles", in the order of its picks)."""

import math

import FreeCAD as App

from . import bodies, mass_exact
from . import simulation_core as core
from . import simulation_extras_core as xcore
from .i18n import tr

SimulationError = core.SimulationError
CONNECTORS = ("rigid_connector", "bolt_connector")
BOLT_SET = "SFBOLT"  # the node set of the bolts' extra nodes (their movements are printed)
CONCENTRIC = 0.05  # mm (or 1 % of the hole): how far the nut's middle may be off the bolt's axis


def _sim():
    from . import simulation

    return simulation


def kind_of(item):
    return _sim().item_data(item).get("kind")


def is_connector(item):
    return kind_of(item) in CONNECTORS


def holding(study, case=None):
    """The study's constraints that hold something in place (connectors only join)."""
    return [i for i in _sim().items(study, "constraint", case) if not is_connector(i)]


# -- picks with roles ------------------------------------------------------------------------------
def ordered_roles(refs, roles):
    """The roles in the order FreeCAD keeps the picks (grouped by object: simulation._link_list),
    for `refs` with one role each. The same pick cannot have two."""
    sim = _sim()
    picks = sim._picks(refs)
    if len(roles or ()) != len(picks):
        raise SimulationError(tr("Every pick needs its role."))
    by_pick = {}
    for (obj, sub), role in zip(picks, roles):
        key = (obj.Name, sub)
        if by_pick.setdefault(key, role) != role:
            element = sub.split(".")[-1]
            raise SimulationError(
                tr("{element} of {body} is picked twice, for two different things: pick another one for one of them.",
                   element=element, body=obj.Label)
                if element
                else tr("All of {body} is picked twice, for two different things: pick another one for one of them.",
                        body=obj.Label)
            )
    return [by_pick[(obj.Name, sub)] for obj, sub in sim._picks(sim._link_list(refs))]


def roles_of(item):
    """One word per pick of the item, in the order of simulation._picks(item.References); the
    kinds without roles (and an item changed another way since): "to"."""
    count = len(_sim()._picks(item.References))
    roles = _sim().item_data(item).get("roles") or []
    return list(roles) if len(roles) == count else ["to"] * count


def picks_of(item, role):
    """[(object, element name)] of the item's picks with `role`, as the design is now."""
    out = []
    for word, (obj, names, _moved) in zip(roles_of(item), _sim().resolve_picks(item)):
        if word == role:
            out += [(obj, n) for n in names]
    return out


def map_roles(item, model, owners, index):
    """{role: [the simulation model's elements]} of an item with roles."""
    sim = _sim()
    out = {}
    for word, (obj, names, _moved) in zip(roles_of(item), sim.resolve_picks(item)):
        if names and names != [""]:
            out.setdefault(word, []).extend(
                sim._map_onto(
                    [(obj, n) for n in names], model, owners, index, sim.study_of(item)
                )
            )
    return out


LOST = {  # by the "word" of a role (simulation_core)
    "anchor point": tr("%s lost its anchor point: edit it and pick again."),
    "faces, edges or corners to join": tr("%s lost its faces, edges or corners to join: edit it and pick again."),
    "bolt head's edge": tr("%s lost its bolt head's edge: edit it and pick again."),
    "nut's edge or face": tr("%s lost its nut's edge or face: edit it and pick again."),
    "bodies to replace": tr("%s lost its bodies to replace: edit it and pick again."),
    "faces that carry them": tr("%s lost its faces that carry them: edit it and pick again."),
}


def map_item(item, model, owners, index):
    """simulation.map_picks for every kind: the model's elements an item acts on. Raises when
    what it needs is gone; a global load needs none."""
    sim = _sim()
    data = sim.item_data(item)
    info = core.kind_info(data["category"], data["kind"])
    if info.get("family") == "global":
        if data["options"].get("direction") == "normal":
            reference(item)  # (says so when the face is gone)
        return []
    if info.get("roles"):
        found = map_roles(item, model, owners, index)
        for role, rule in info["roles"].items():
            if "bodies" not in rule["targets"] and not found.get(role):
                raise SimulationError(
                    LOST[rule["word"]] % item.Label
                )
        return found
    return sim.map_picks(item, model, owners, index)


# -- directions ------------------------------------------------------------------------------------
def element_axis(element):
    """(point, direction) an element gives: a flat face its middle and the way into the body, a
    round face its axis, a straight edge along it, a round edge its axis; None for others."""
    try:
        if element.ShapeType == "Face":
            surface = element.Surface
            if surface.TypeId == "Part::GeomPlane":
                n = element.normalAt(*_sim()._middle_uv(element)) * -1.0
                c = element.CenterOfMass
                return (c.x, c.y, c.z), (n.x, n.y, n.z)
            if hasattr(surface, "Axis"):
                c = getattr(surface, "Center", None) or getattr(surface, "Apex", None)
                return (c.x, c.y, c.z), tuple(core.unit_vector(tuple(surface.Axis)))
        if element.ShapeType == "Edge":
            curve = element.Curve
            if hasattr(curve, "Axis") and hasattr(curve, "Center"):
                c = curve.Center
                return (c.x, c.y, c.z), tuple(core.unit_vector(tuple(curve.Axis)))
            if "Line" in curve.TypeId:
                a = element.valueAt(element.FirstParameter)
                b = element.valueAt(element.LastParameter)
                return (a.x, a.y, a.z), tuple(core.unit_vector(tuple(b - a)))
    except Exception:
        pass
    return None


def anchor_place(element):
    """Where a connector's anchor is on a picked edge or face: the middle of a round edge's
    circle, on the axis of a round face, the middle of a flat one."""
    centre = element.CenterOfMass
    found = element_axis(element)
    if found is None:
        return centre
    p, d = App.Vector(*found[0]), App.Vector(*found[1])
    if element.ShapeType == "Edge" and "Line" not in element.Curve.TypeId:
        return p
    if element.ShapeType == "Face" and element.Surface.TypeId != "Part::GeomPlane":
        return p + d * (centre - p).dot(d)
    return centre


def pick_element(obj, name):
    return bodies.global_shape(obj, copy=False).getElement(name.split(".")[-1])


def picks_axis(picks):
    """element_axis of the first pick that gives one, or None."""
    for obj, name in picks:
        try:
            found = element_axis(pick_element(obj, name))
        except Exception:
            continue
        if found is not None:
            return found
    return None


def reference(item):
    """(point, unit direction) of a global load: the picked face's or edge's (so it follows the
    design), or the point and vector typed; Flip turned round."""
    opts = core.options("load", kind_of(item), _sim().item_data(item)["options"])
    return reference_of(opts, picks_of(item, "to"), item.Label)


def reference_of(opts, picks, label="It"):
    if opts.get("direction") == "normal":
        found = picks_axis(picks)
        if found is None:
            raise SimulationError(
                tr("{label} lost the face or edge that gives its direction: edit it and pick again.", label=label)
            )
        point, direction = found
    else:
        point = tuple(float(c) for c in opts.get("point") or (0.0, 0.0, 0.0))
        direction = tuple(core.unit_vector(opts["vector"]))
    if opts.get("flip"):
        direction = tuple(-c for c in direction)
    return point, direction


# -- what every bit of mass feels --------------------------------------------------------------
def _global_items(study, case, kind):
    return [i for i in _sim().items(study, "load", case) if not i.Suppressed and kind_of(i) == kind]


def uniform_acceleration(study, case):
    """Gravity plus the Linear Global Loads of a load case (mm/s2), or None when there is none:
    the way the material is pushed, as gravity's arrow."""
    total, found = [0.0, 0.0, 0.0], False
    gravity = _sim().case_gravity(study, case)
    if gravity["on"] and gravity["g"]:
        found = True
        for k, c in enumerate(core.unit_vector(gravity["direction"])):
            total[k] += float(gravity["g"]) * c
    for item in _global_items(study, case, "linear_global"):
        found = True
        opts = core.options("load", "linear_global", _sim().item_data(item)["options"])
        for k, c in enumerate(reference(item)[1]):
            total[k] += float(opts["magnitude"]) * c
    return total if found else None


def turning_fields(study, case):
    """[(A, b)] of the Angular Global Loads of a load case (simulation_extras_core)."""
    out = []
    for item in _global_items(study, case, "angular_global"):
        opts = core.options("load", "angular_global", _sim().item_data(item)["options"])
        point, axis = reference(item)
        out.append(xcore.turning_field(point, axis, opts["velocity"], opts["acceleration"]))
    return out


def acts_on_mass(study, case):
    """Whether gravity or a global load acts in the load case: the materials need a density."""
    if _sim().case_gravity(study, case)["on"]:
        return True
    return any(_global_items(study, case, k) for k in ("linear_global", "angular_global"))


# -- point masses ----------------------------------------------------------------------------------
def replaced_bodies(study):
    """The names of the bodies a Point Mass (Auto) stands for: left out of the simulation model
    (Fusion: the picked bodies are replaced by their mass), in every load case (they share one
    model)."""
    names = set()
    for item in _sim().items(study, "load"):
        if item.Suppressed or kind_of(item) != "point_mass_auto":
            continue
        for word, (obj, _sub) in zip(roles_of(item), _sim()._picks(item.References)):
            if word == "body" and bodies.alive(obj):
                body = obj if bodies.is_body(obj) else bodies.body_of(obj)
                if body is not None:
                    names.add(body.Name)
    return names


def point_mass(study, item):
    """(mass kg, (x, y, z)) of a Point Mass: typed, or the picked bodies' at their common centre
    of mass (each body's volume x its study material's density)."""
    if kind_of(item) == "point_mass":
        opts = core.options("load", "point_mass", _sim().item_data(item)["options"])
        return float(opts["mass"]), tuple(float(c) for c in opts["point"])
    picked = [obj for obj, _n in picks_of(item, "body")]
    return bodies_mass(study, picked, item.Label)


def bodies_mass(study, picked, label=tr("Point Mass (Auto)")):
    total, moment = 0.0, [0.0, 0.0, 0.0]
    for obj in picked:
        body = obj if bodies.is_body(obj) else (bodies.body_of(obj) or obj)
        name, props, _source = _sim().study_material(study, body)
        density = props.get("density")
        if not density or density <= 0:
            raise SimulationError(
                tr("{label}: {material} has no density, so {body} has no mass: choose another material for it.",
                   label=label, material=name, body=body.Label)
            )
        shape = bodies.global_shape(body, copy=False)
        for solid, part in _sim().lattices.weighed(study, body, shape):
            found = mass_exact.solid_properties(solid)
            mass = found["volume"] * 1e-9 * float(density) * part
            total += mass
            for k, c in enumerate(found["center"]):
                moment[k] += mass * c
    if total <= 0:
        raise SimulationError(tr("{label}: pick the bodies it stands for.", label=label))
    return total, tuple(c / total for c in moment)


def mass_forces(study, item, case, mesh, model, subs):
    """{node: [fx, fy, fz]} of a point mass: its mass times what gravity and the global loads do
    at its place, carried to its faces as a remote force."""
    mass, point = point_mass(study, item)
    push = list(uniform_acceleration(study, case) or (0.0, 0.0, 0.0))
    for field in turning_fields(study, case):
        push = [p + f for p, f in zip(push, xcore.field_at(field, point))]
    force = [mass * 1e-3 * p for p in push]  # (kg -> t: t x mm/s2 = N)
    if not any(force):
        return {}
    faces = subs.get("to", []) if isinstance(subs, dict) else subs
    weights, _owner = _sim()._weights_on(mesh, model, [s for s in faces if s.startswith("Face")])
    nodes = sorted(weights)
    if not nodes:
        raise SimulationError(tr("{item} found no mesh on its faces.", item=item.Label))
    points, w = [mesh.point(n) for n in nodes], [weights[n] for n in nodes]
    moment = core.remote_moment(points, w, force, point)
    return dict(zip(nodes, core.distribute(points, w, force, moment)))


# -- what the connectors join ------------------------------------------------------------------
def _attachments(item):
    """[(body, [points])] of the bodies a connector is on, with the points it takes hold of."""
    sim = _sim()
    out = {}
    for role in ("anchor", "head", "nut", "to"):
        for obj, name in picks_of(item, role):
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            if body is None or not name:
                continue
            try:
                element = pick_element(obj, name)
            except Exception:
                continue
            if role == "anchor" and element.ShapeType != "Vertex":
                continue  # (a round edge's or a face's middle: a free point, on no body)
            points = [(p.x, p.y, p.z) for p in sim._sample_points(element)]
            out.setdefault(body.Name, (body, []))[1].extend(points)
    return list(out.values())


def links(study, case):
    """([(body, body)] joined completely, [(body, body, rows)] joined at points only) by the
    connectors of a load case; rows: [(point, direction)] where one keeps the other."""
    whole, partial = [], []
    for item in _sim().items(study, "constraint", case):
        if item.Suppressed or not is_connector(item):
            continue
        try:
            found = _attachments(item)
        except Exception:
            continue
        opts = core.options("constraint", kind_of(item), _sim().item_data(item)["options"])
        if kind_of(item) == "bolt_connector":
            whole += [(found[0][0], other) for other, _p in found[1:]] if found else []
            continue
        axes = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
        dirs = [axes[i] for i, a in enumerate("xyz") if opts.get(a)]
        rows = [(body, [(p, d) for p in points for d in dirs]) for body, points in found]
        firm = []
        for body, mine in rows:
            size = max((App.Vector(*mine[0][0]).distanceToPoint(App.Vector(*p)) for p, _d in mine),
                       default=0.0)
            centre = mine[0][0] if mine else (0.0, 0.0, 0.0)
            if mine and size > 0 and not core.free_modes(mine, centre, size):
                firm.append(body)
        if firm:
            whole += [(firm[0], other) for other in firm[1:]]
        first = firm[0] if firm else (rows[0][0] if rows else None)
        for body, mine in rows:
            if body is not first and body not in firm:
                partial.append((first, body, mine))
    return whole, partial


def joined_solids(study, case, owners):
    """[(model solid index, model solid index)] (from 0) the connectors of a load case join."""
    whole, partial = links(study, case)
    where = {}
    for index, body in enumerate(owners):
        where.setdefault(body.Name, index)
    pairs = [(a.Name, b.Name) for a, b in whole] + [(r[0].Name, r[1].Name) for r in partial]
    return [(where[a], where[b]) for a, b in pairs if a in where and b in where]


# -- the cards -------------------------------------------------------------------------------------
class _Cards:
    """The CalculiX lines of a load case's connectors, with the extra nodes and springs they
    need (numbered after the mesh's own)."""

    def __init__(self, mesh, model, held, youngs):
        plain = mesh.plain
        self.mesh, self.model, self.youngs = mesh, model, youngs
        self.next_node = self.first = max(plain.nodes) + 1 if plain is not None else 1
        self.next_element = max(plain.volumes) + 1 if plain is not None else 1
        self.nodes, self.lines, self.boundary = [], [], []
        self.used = set()  # (node, dof 1..3) an equation of ours works out
        self.mesh_nodes = set()  # the mesh's nodes in our equations
        self.passed = []  # (held node, set name) of connectors that pull at a held corner
        self.sets = []  # [(set name, nodes)] printed for them
        self.blocked = set()  # (node, dof 1..3) a constraint holds
        for node, rows in (held or {}).items():
            for _label, d in rows:
                self.blocked.update((node, i + 1) for i in range(3) if abs(d[i]) > 1e-9)
        self.moved = {}  # {(node, dof 1..3): mm} a constraint moves
        self.bolts, self.preload, self.tightened, self.notes = [], [], [], []

    def node(self, point):
        number, self.next_node = self.next_node, self.next_node + 1
        self.nodes.append((number, tuple(point)))
        return number

    def spring(self, node, dof, stiffness):
        number, self.next_element = self.next_element, self.next_element + 1
        self.lines += xcore.spring_cards("SFSP%d" % number, number, node, dof, stiffness)

    def equation(self, terms):
        self.lines += xcore.equation(terms)
        self.mesh_nodes.update(n for n, _d, _c in terms if n < self.first)

    def pulls_at(self, node, others):
        """A held corner a connector pulls at: the solver leaves that pull out of the corner's
        own force, so what the others feel is printed too (simulation._held_reactions)."""
        if any((node, d) in self.blocked for d in (1, 2, 3)):
            name = "SFRC%d" % (len(self.sets) + 1)
            self.sets.append((name, sorted(others)))
            self.passed.append((node, name))

    def model_lines(self):
        out = ["** Fission 180: connectors"]  # no-tr
        if self.nodes:
            out += ["*NODE"] + ["%d,%.13g,%.13g,%.13g" % ((n,) + p) for n, p in self.nodes]
        for name, nodes in self.sets + [
            (BOLT_SET, [n for b in self.bolts for n in b["nodes"]]),
        ]:
            if nodes:
                out.append("*NSET,NSET=%s" % name)
                out += [
                    ",".join(str(n) for n in nodes[i : i + 16]) for i in range(0, len(nodes), 16)
                ]
        return out + self.lines

    def print_lines(self):
        out = []
        for name, _nodes in self.sets:
            out += ["*NODE PRINT, NSET=%s" % name, "RF"]
        if self.bolts:
            out += ["*NODE PRINT, NSET=%s" % BOLT_SET, "U"]
        return out


def connector_cards(study, model, mesh, subs, case, held, spc=None, taken=0):
    """_Cards of the connectors of a load case, or None when it has none. held: {node: [(label,
    direction)]} of the constraints; spc: {node: {dof 0..2: mm}} what they keep them at; taken:
    how many numbers after the mesh's own are other extra nodes' already."""
    items = [
        i for i in _sim().items(study, "constraint", case) if not i.Suppressed and is_connector(i)
    ]
    if not items:
        return None
    youngs = max(
        float(_sim().study_material(study, b)[1].get("youngs_mpa") or 0.0)
        for b in _sim().study_bodies(study)
    )
    out = _Cards(mesh, model, held, youngs)
    out.next_node = out.first = out.first + taken
    out.moved = {
        (n, dof + 1): mm for n, row in (spc or {}).items() for dof, mm in row.items() if mm
    }
    for item in items:
        if kind_of(item) == "rigid_connector":
            _rigid(out, item, subs[item.Name])
        else:
            _bolt(out, item, subs[item.Name])
    return out


def _nodes_on(mesh, model, names):
    found = set()
    for name in names:
        found.update(mesh.nodes_of(model, name))
    return sorted(found)


def _rigid(out, item, subs):
    opts = core.options("constraint", "rigid_connector", _sim().item_data(item)["options"])
    mesh, model = out.mesh, out.model
    dofs = [i for i, a in enumerate("xyz") if opts.get(a)]
    nodes = _nodes_on(mesh, model, subs["to"])
    corner = [s for s in subs["anchor"] if s.startswith("Vertex")]
    if corner:
        anchor = mesh.nodes_of(model, corner[0])[0]
        at = mesh.point(anchor)
    else:
        at = tuple(anchor_place(pick_element(*picks_of(item, "anchor")[0])))
        anchor = None
    nodes = [n for n in nodes if n != anchor]
    if not nodes:
        raise SimulationError(tr("{item} found no mesh nodes on what it joins.", item=item.Label))
    points = [mesh.point(n) for n in nodes]
    if opts["subtype"] == "interpolation":
        faces = [s for s in subs["to"] if s.startswith("Face")]
        weights = None
        if faces and len(faces) == len(subs["to"]):
            weights, _owner = _sim()._weights_on(mesh, model, faces)
            weights.pop(anchor, None)
            nodes = sorted(weights)
            points = [mesh.point(n) for n in nodes]
        w = [weights[n] for n in nodes] if weights else [1.0] * len(nodes)
        moves, _turns = xcore.average_terms(nodes, points, w, at)
        for k in dofs:
            terms = [(anchor, k + 1, 1.0)] + xcore.combine([(-1.0, moves[k])])
            # (the anchor's movement is worked out from the picks'; an anchor something holds
            # already: the pick that counts most, from the others')
            free = [t for t in terms if (t[0], t[1]) not in out.blocked | out.used]
            if not free:
                continue
            first = free[0] if free[0][0] == anchor else max(free, key=lambda t: abs(t[2]))
            out.equation([first] + [t for t in terms if t is not first])
            out.used.add((first[0], first[1]))
        out.pulls_at(anchor, nodes)
        return
    if anchor is None:
        anchor = out.node(at)
    else:
        out.pulls_at(anchor, nodes)
    turn = out.node(at)
    equations, used = xcore.rigid_equations(
        anchor, at, turn, list(zip(nodes, points)), dofs, out.blocked | out.used
    )
    for terms in equations:
        out.equation(terms)
    out.used |= used
    for dof in (1, 2, 3):
        out.spring(turn, dof, xcore.turn_stiffness(out.youngs, points, at))
        if len(dofs) < 3 and dof - 1 not in dofs and anchor >= out.first:
            out.boundary.append("%d,%d,%d" % (anchor, dof, dof))
    if len(used) < len(nodes) * len(dofs):
        out.notes.append(
            tr("{item}: {count} of the {total} nodes it joins are held by a constraint too, which wins there.", 
                item=item.Label,
                count=len({n for n in nodes if any((n, k + 1) not in used for k in dofs)}),
                total=len(nodes),
            )
        )


def bolt_frame(item):
    """What a Bolt Connector is in the design: {"head": (x, y, z), "nut": (x, y, z), "axis"
    (head to nut), "hole" (diameter), "diameter", "head_diameter", "length"}; raises with a
    sentence when its picks do not make a bolt."""
    opts = core.options("constraint", "bolt_connector", _sim().item_data(item)["options"])
    return frame_of(opts, picks_of(item, "head"), picks_of(item, "nut"), item.Label)


def frame_of(opts, head_picks, nut_picks, label=tr("Bolt Connector")):
    if not head_picks or not nut_picks:
        raise SimulationError(tr("{label} needs its head's edge and its nut's edge or face.", label=label))
    edge = pick_element(*head_picks[0])
    try:
        centre, axis, radius = edge.Curve.Center, App.Vector(edge.Curve.Axis), edge.Curve.Radius
    except Exception:
        raise SimulationError(tr("{label}: the bolt head must sit on a round edge (a hole's rim).", label=label))
    axis.normalize()
    other = pick_element(*nut_picks[0])
    if other.ShapeType == "Edge":
        try:
            nut = other.Curve.Center
        except Exception:
            raise SimulationError(tr("{label}: the nut must sit on a round edge or a flat face.", label=label))
    elif other.Surface.TypeId == "Part::GeomPlane":
        n = other.normalAt(*_sim()._middle_uv(other))
        if abs(n.dot(axis)) < 1.0 - 1e-4:
            raise SimulationError(tr("{label}: the nut's face must be square to the bolt.", label=label))
        nut = centre + axis * (other.CenterOfMass - centre).dot(axis)
    else:
        surface = other.Surface
        if not hasattr(surface, "Radius"):
            raise SimulationError(tr("{label}: pick the round face of the threaded hole.", label=label))
        if abs(App.Vector(surface.Axis).dot(axis)) < 1.0 - 1e-4:
            raise SimulationError(tr("{label}: the threaded hole does not run along the bolt.", label=label))
        along = [(v.Point - centre).dot(axis) for v in other.Vertexes]
        nut = surface.Center + App.Vector(surface.Axis) * (
            (centre + axis * ((min(along) + max(along)) / 2.0) - surface.Center).dot(surface.Axis)
        )
    d = nut - centre
    length = d.dot(axis)
    if (d - axis * length).Length > max(CONCENTRIC, 0.02 * radius):
        raise SimulationError(tr("{label}: the head and the nut are not on the same axis.", label=label))
    if abs(length) < 1e-6:
        raise SimulationError(tr("{label}: the head and the nut are at the same place.", label=label))
    if length < 0:
        axis, length = axis * -1.0, -length
    diameter = float(opts["diameter"]) or 2.0 * radius
    if diameter > 2.0 * radius * 1.001:
        raise SimulationError(
            tr("{label}: a {diameter} mm bolt does not fit the {hole} mm hole.", label=label, diameter=core.fmt(diameter), hole=core.fmt(2.0 * radius))
        )
    start = centre - axis * float(opts["washer_head"])
    washer = float(opts["washer_nut"]) if other.ShapeType == "Edge" or opts["subtype"] == "nut" else 0.0
    end = nut + axis * washer
    return {
        "head": (start.x, start.y, start.z),
        "nut": (end.x, end.y, end.z),
        "axis": (axis.x, axis.y, axis.z),
        "hole": 2.0 * radius,
        "diameter": diameter,
        "head_diameter": max(float(opts["head_diameter"]) or 1.5 * diameter, 2.0 * radius),
        "length": (end - start).Length,
    }


def _under(out, names, frame, at):
    """({node: weight}) under a bolt head or nut: the flat faces round the hole, out to the
    head's rim; the hole's edge alone when the mesh there is too coarse."""
    mesh, model = out.mesh, out.model
    axis, centre = App.Vector(*frame["axis"]), App.Vector(*at)
    rim = frame["head_diameter"] / 2.0 * 1.001
    edges = [s for s in names if s.startswith("Edge")]
    faces = [s for s in names if s.startswith("Face")]
    if edges:
        mine = [model.getElement(s) for s in edges]
        for index, face in enumerate(model.Faces, 1):
            if not _sim()._flat(face) or abs(face.normalAt(0, 0).dot(axis)) < 1.0 - 1e-4:
                continue
            if any(e.isSame(m) for e in face.Edges for m in mine):
                faces.append("Face%d" % index)
    weights = {}
    if faces:
        every, _owner = _sim()._weights_on(mesh, model, faces)
        for node, w in every.items():
            d = App.Vector(*mesh.point(node)) - centre
            if (d - axis * d.dot(axis)).Length <= rim and w > 0:
                weights[node] = w
    if len(weights) < 6 and edges:
        weights, _owner = _sim()._weights_on(mesh, model, edges)
        weights = {n: w for n, w in weights.items() if w > 0}
    return weights


def _bolt(out, item, subs):
    label = item.Label
    opts = core.options("constraint", "bolt_connector", _sim().item_data(item)["options"])
    frame = bolt_frame(item)
    mesh = out.mesh
    threaded = opts["subtype"] == "threaded"
    ends, under = [], []
    for role, at in (("head", frame["head"]), ("nut", frame["nut"])):
        names = subs[role]
        if role == "nut" and threaded:
            weights, _owner = _sim()._weights_on(
                mesh, out.model, [s for s in names if s.startswith("Face")]
            )
        else:
            weights = _under(out, names, frame, at)
        nodes = sorted(weights)
        if len(nodes) < 3:
            raise SimulationError(
                tr("{label} found too little mesh under its head: make the mesh finer there.", label=label)
                if role == "head"
                else tr("{label} found too little mesh under its nut: make the mesh finer there.", label=label)
            )
        under.append(weights)
        ends.append(
            xcore.average_terms(nodes, [mesh.point(n) for n in nodes], [weights[n] for n in nodes], at)
        )
    _name, youngs, poisson = core.BOLT_MATERIALS[opts["material"]]
    length, diameter = frame["length"], frame["diameter"]
    stiffness = xcore.bolt_stiffness(youngs, poisson, diameter, length)
    modes = xcore.bolt_modes(ends[0], ends[1], frame["axis"], length)
    first, second = out.node(frame["head"]), out.node(frame["nut"])
    turned = out.node(frame["nut"])  # (how far the nut is turned on: the preload)
    slots = [(first, 1), (first, 2), (first, 3), (second, 1), (second, 2), (second, 3)]
    axial, twist, bend, sway = stiffness
    for number, (terms, k) in enumerate(zip(modes, (axial, twist, bend, sway, bend, sway))):
        node, dof = slots[number]
        extra = [(turned, 1, -1.0)] if number == 0 else []
        # (a corner that a constraint moves some way is left out here: in a linear solve
        # CalculiX got the springs' forces wrong for it, thousands of N for a bolted pair
        # moved as a whole; bolt_offset gives the bolt that movement as forces)
        terms = [t for t in terms if (t[0], t[1]) not in out.moved]
        out.equation([(node, dof, -1.0)] + terms + extra)
        out.spring(node, dof, k)
    force = xcore.bolt_force(opts, diameter)
    if force > 0:
        out.preload.append("%d,1,%.13g" % (turned, -force))
        out.tightened.append(turned)
    else:
        out.boundary.append("%d,1,1" % turned)
    out.bolts.append(
        {
            "label": label,
            "nodes": (first, second),
            "stiffness": stiffness,
            "length": length,
            "diameter": diameter,
            "preload": force,
            "material": opts["material"],
            "under": under,  # [{node: weight}] below the head and the nut
            "modes": modes,  # [(node, dof, coefficient)] of its six ways to stretch and turn
            "offset": [0.0] * 6,  # what of them the extra nodes do not show (bolt_offset)
            # what the bolt does at the nodes a constraint holds (their reactions need it)
            "at_held": [
                [t for t in terms if (t[0], t[1]) in out.blocked] for terms in modes
            ],
        }
    )


def heat_bolts(study, case, mesh, model, subs):
    """[{"label", "ends" ({node: weight} below the head and the nut), "places", "conductance"
    (W/K: k A / L of its shank)}] of the active Bolt Connectors: the ways heat has through them."""
    import types

    out = types.SimpleNamespace(mesh=mesh, model=model)
    found = []
    for item in _sim().items(study, "constraint", case):
        if item.Suppressed or kind_of(item) != "bolt_connector":
            continue
        opts = core.options("constraint", "bolt_connector", _sim().item_data(item)["options"])
        frame, mine = bolt_frame(item), subs[item.Name]
        ends = [_under(out, mine["head"], frame, frame["head"])]
        if opts["subtype"] == "threaded":
            threads = [s for s in mine["nut"] if s.startswith("Face")]
            ends.append(_sim()._weights_on(mesh, model, threads)[0])
        else:
            ends.append(_under(out, mine["nut"], frame, frame["nut"]))
        if any(not sum(w.values()) > 0 for w in ends) or not frame["length"] > 0:
            continue  # (the static solve says what is wrong with it)
        area = math.pi * frame["diameter"] ** 2 / 4.0
        found.append(
            {
                "label": item.Label,
                "ends": ends,
                "places": (tuple(frame["head"]), tuple(frame["nut"])),
                "conductance": core.BOLT_CONDUCTS[opts["material"]] * area / frame["length"] / 1000.0,
            }
        )
    return found


def bolt_offset(bolt, number, by, loads):
    """Stretch 0..5 of a bolt is `by` (mm) more than its extra nodes show: its springs' forces
    for that go into `loads` {node: [fx, fy, fz]}."""
    axial, twist, bend, sway = bolt["stiffness"]
    pull = (axial, twist, bend, sway, bend, sway)[number] * by
    bolt["offset"][number] += by
    for node, dof, coef in bolt["modes"][number]:
        loads.setdefault(node, [0.0, 0.0, 0.0])[dof - 1] -= pull * coef


def moved_bolts(connectors, loads):
    """The bolts whose ends a constraint moves some way: that movement as forces in `loads`."""
    for bolt in connectors.bolts:
        for number, terms in enumerate(bolt["modes"]):
            by = sum(coef * connectors.moved.get((node, dof), 0.0) for node, dof, coef in terms)
            if by:
                bolt_offset(bolt, number, by, loads)


def read_bolts(connectors, dat_path, steps=1):
    """bolt_results of a solve's .dat file ({} without bolts; never raises: it runs in the
    background)."""
    if connectors is None or not connectors.bolts:
        return {}
    try:
        with open(dat_path, encoding="utf-8", errors="replace") as handle:
            moves = xcore.moves_from_dat(handle.read(), BOLT_SET, steps)
        return bolt_results(connectors.bolts, moves)
    except Exception:
        return {}


def bolt_pulls(connectors, dat_path, steps=1):
    """{(node, dof 0..2): force (N)} the bolts put on nodes a constraint holds: the solver
    leaves them out of the node's own force (simulation._held_reactions)."""
    out = {}
    if connectors is None or not any(any(b["at_held"]) for b in connectors.bolts):
        return out
    with open(dat_path, encoding="utf-8", errors="replace") as handle:
        moves = xcore.moves_from_dat(handle.read(), BOLT_SET, steps)
    for bolt in connectors.bolts:
        axial, twist, bend, sway = bolt["stiffness"]
        slots = [c for n in bolt["nodes"] for c in moves.get(n, (0.0, 0.0, 0.0))]
        for move, k, terms in zip(slots, (axial, twist, bend, sway, bend, sway), bolt["at_held"]):
            for node, dof, coef in terms:
                key = (node, dof - 1)
                out[key] = out.get(key, 0.0) - k * move * coef
    return out


def bolt_results(bolts, moves):
    """{label: what the bolt carries} from the movements CalculiX printed for the extra nodes."""
    out = {}
    for bolt in bolts:
        first, second = bolt["nodes"]
        if first not in moves or second not in moves:
            continue
        ends = list(moves[first]) + list(moves[second])
        ends = [a + b for a, b in zip(ends, bolt["offset"])]
        row = xcore.bolt_result(
            ends,
            bolt["stiffness"],
            bolt["length"],
            bolt["diameter"],
        )
        row["preload"] = bolt["preload"]
        row["diameter"] = bolt["diameter"]
        out[bolt["label"]] = row
    return out


# -- pre-check -------------------------------------------------------------------------------------
def checks(study, case, touching):
    """[(level, sentence)] about the global loads, point masses and connectors of a load case."""
    sim = _sim()
    out = []
    # (in a vibration a mass swings along, with or without gravity)
    masses = acts_on_mass(study, case) or sim.study_data(study)["type"] == "modal"
    for item in sim.items(study, case=case):
        if item.Suppressed:
            continue
        data = sim.item_data(item)
        kind = data["kind"]
        try:
            if kind in ("linear_global", "angular_global"):
                reference(item)
            elif kind in ("point_mass", "point_mass_auto"):
                point_mass(study, item)  # (raises when a body has no density)
                if not masses:
                    out.append(
                        (
                            "warning",
                            tr("{item} weighs nothing: switch Gravity on, or add a global load.", item=item.Label),
                        )
                    )
            elif kind == "bolt_connector":
                frame = bolt_frame(item)
                opts = core.options("constraint", kind, data["options"])
                if xcore.bolt_force(opts, frame["diameter"]) > 0:
                    out += _preload_checks(item, touching)
        except SimulationError as exc:
            out.append(("error", str(exc)))
    if len(sim.load_cases(study)) > 1:
        out += _missing_masses(study, case)
    return out


def _preload_checks(item, touching):
    found = {body.Name for body, _p in _attachments(item)}
    if len(found) < 2:
        return []
    kinds = [k for a, b, k in touching if a.Name in found and b.Name in found]
    if not touching or not any(k != "no_contact" for _a, _b, k in touching):
        return [
            (
                "error",
                tr("{item} is tightened, but the bodies it joins touch nothing: there is nothing for "
                "the preload to press together.", item=item.Label),
            )
        ]
    if any(k in ("bonded", "offset_bonded") for k in kinds):
        return [
            (
                "warning",
                tr("{item} presses bodies together that are glued (Bonded), so the joint cannot open and "
                "the preload shows little: give them a Separation contact in the Contact Manager.", item=item.Label),
            )
        ]
    return []


def _missing_masses(study, case):
    """A Point Mass (Auto) takes its bodies out of the one model all load cases share: a case
    without it goes without their weight."""
    sim = _sim()
    here, elsewhere = set(), {}
    for item in sim.items(study, "load"):
        if item.Suppressed or kind_of(item) != "point_mass_auto":
            continue
        for obj, _n in picks_of(item, "body"):
            if sim.case_of(item) == case:
                here.add(obj.Name)
            else:
                elsewhere[obj.Name] = (obj.Label, item.Label)
    return [
        (
            "warning",
            tr("{body} is left out of the model ({item} of another load case stands for it) and weighs "
            "nothing here: add its Point Mass to this load case too.", body=label, item=item),
        )
        for name, (label, item) in elsewhere.items()
        if name not in here
    ]
