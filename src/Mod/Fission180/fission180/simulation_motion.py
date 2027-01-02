# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quasi-Static Event Simulation and Event Simulation: parts that move and meet.

Built on simulation_nonlinear.Steps (the same moments, materials and results). What is new here:
- the bodies keep faces of their own where they touch (build_model), so they can part and slide; only a
  pair the Contact Manager says is Bonded shares its mesh;
- every two bodies that can meet get a contact between the faces that can come near each other;
- a rigid body (set_rigid) does not bend: held or moved whole every node of it is moved, else it is one
  stiff piece with a middle that moves and turns;
- Prescribed Translation and Rotation drive a body or a face along a curve.

The rules are simulation_motion_core.py's."""

import math

from . import bodies, log, mass_exact, shape_box
from . import simulation_core as core
from . import simulation_event_core as event
from . import simulation_io as sio
from . import simulation_meeting_core as meets
from . import simulation_motion_core as motion
from . import simulation_nonlinear as steps
from . import simulation_nonlinear_core as nl
from . import simulation_studies as studies
from .i18n import tfmt, tr

SimulationError = core.SimulationError

BOTH = (
    tr("%s is on a rigid body and on others: a rigid body is held and moved whole. Make one constraint for "
    "each.")
)
TWICE = tr("%s and %s both move %s in %s: suppress one of them.")
TWICE_TURNED = tr("%s and %s both move %s in its turn: suppress one of them.")
RIGID_ONLY = tr("%s turns rigid bodies only: make %s rigid (CONSTRAINTS > Rigid Bodies), or take it out.")
NOT_FACES = tr("%s can hold a rigid body only whole: use Fixed or Prescribed Translation on it.")
FREE_BODY = (
    tr("Nothing holds %s: in a Quasi-Static study each body is held or moved by something. Hold it in the "
    "directions it should not move, with a Fixed or a Prescribed Translation of 0.")
)
FREE_WAY = (
    tr("%s can still %s. That is fine when a contact stops it from the start on; if not, hold it there with a "
    "Prescribed Translation of 0.")
)
OVERLAP = (
    tr("%s and %s overlap at the start (%s mm3): they push each other apart from the first moment on, as a "
    "shrunk-on ring does. Move them apart if that is not what you meant.")
)
ALL_HELD = tr("Nothing moves in this study: add a Prescribed Translation or a load.")
BOTH_RIGID = (
    tr("%s and %s are both rigid: they do not feel each other and pass through. Let one of them bend if they "
    "are to meet.")
)
NOTHING_MEETS = tr("Every contact between the bodies is off: they pass through each other.")


# -- the study's data ------------------------------------------------------------------------------
def rigid_names(study, data=None):
    """The names of the study's rigid bodies."""
    data = studies._sim().study_data(study) if data is None else data
    return list(data.get("rigid") or []) if motion.moving(data["type"]) else []


def set_rigid(study, chosen):
    """Make these bodies the study's rigid ones (they move and turn but do not bend)."""
    sim = studies._sim()
    data = sim.study_data(study)
    if not motion.moving(data["type"]):
        raise SimulationError(motion.FOR_MOVING % tr("Rigid Bodies"))
    inside = {b.Name for b in sim.study_bodies(study)}
    names = []
    for body in chosen:
        if body.Name not in inside:
            raise SimulationError(tr("{body} is not in this study.", body=body.Label))
        if body.Name not in names:
            names.append(body.Name)
    data.pop("rigid", None)
    if names:
        data["rigid"] = sorted(names)
    sim._save(study, sim.STUDY_PROP, data)


def end_of(study):
    """How long an event study lasts: its duration (s), or its steps; None in the other studies."""
    sim = studies._sim()
    data = sim.study_data(study)
    if data["type"] == motion.EVENT:
        return float(data["settings"]["event_duration"])
    if data["type"] != motion.QUASI:
        return None
    curves = [steps.item_curve(i) for i in sim.items(study, "all") if not i.Suppressed]
    return motion.last_step([c for c in curves if c])


def pairs(study):
    """[(body, body, {"type", "friction"})] of every two bodies of the study, as they act on each other
    when they meet (No Contact ones too)."""
    sim = studies._sim()
    data = sim.study_data(study)
    found = sim.study_bodies(study)
    if len(found) < 2:
        return []
    saved = data.get("contacts") or {}
    touch = {(a.Name, b.Name) for a, b, _k in sim._contact_data(study)[0]}
    out = []
    for i, a in enumerate(found):
        for b in found[i + 1 :]:
            own = saved.get(core.contact_key(a.Name, b.Name))
            near = (a.Name, b.Name) in touch or (b.Name, a.Name) in touch
            out.append((a, b, motion.pair_type(own, data["settings"]["friction"], near)))
    return out


def held_whole(item, kind, opts, axes):
    """simulation._held_rows of an item on a rigid body or on whole bodies: [(body, point, or None for a
    turn, direction)]; None for one on faces, edges or corners of a body that bends."""
    sim = studies._sim()
    rigid, out = set(rigid_names(sim.study_of(item))), []
    for obj, sub in sim._picks(item.References):
        body = obj if bodies.is_body(obj) else (bodies.body_of(obj) or obj)
        if body.Name not in rigid and sub:
            return None
        middle = shape_box.plain(bodies.global_shape(body, copy=False)).Center
        at = (middle.x, middle.y, middle.z)
        if kind == "fixed":
            out += [(body, at, axes[k]) for k, a in enumerate("xyz") if opts.get(a)]
        elif kind == "prescribed_translation":
            out += [(body, at, axes[k]) for k, a in enumerate("xyz") if opts.get(a) is not None]
        out += [(body, None, axis) for axis in axes]  # (it does not turn unless it is told to)
    return out


# -- the model -------------------------------------------------------------------------------------
def build_model(study, pieces):
    """simulation.build_model for bodies that move: only those glued to each other share their faces."""
    import Part

    sim = studies._sim()
    names = list(dict.fromkeys(b.Name for b, _s, _f in pieces))
    group = {n: n for n in names}

    def root(name):
        while group[name] != name:
            name = group[name]
        return name

    for a, b, opts in pairs(study):
        if opts["type"] == "bonded":
            group[root(b.Name)] = root(a.Name)
    tol = float(sim.settings(study)["contact_tolerance"])
    solids, owners = [], sim.Owners()
    owners.apart = True
    for first in names:
        if root(first) != first:
            continue
        own = [p for p in pieces if root(p[0].Name) == first]
        if len({p[0].Name for p in own}) == 1:
            solids += [p[1] for p in own]
            owners.extend(p[0] for p in own)
            continue
        fused, history = own[0][1].generalFuse([p[1] for p in own[1:]], tol)
        for solid in fused.Solids:
            made = [p[0] for p, m in zip(own, history or []) if any(solid.isSame(x) for x in m)]
            owners.append(made[0] if made else sim._owner_by_geometry(solid, own))
            solids.append(solid)
    return Part.makeCompound(solids), owners


def map_picks(picked, model, owners, index, study):
    """simulation.map_picks where two bodies can have a face at the same place: a pick finds only the
    faces of its own body."""
    sim = studies._sim()
    out = []
    for obj, sub in picked:
        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
        own = [s for s, owner in zip(model.Solids, owners) if owner is body or owner is obj]
        for name in sim._map_onto([(obj, sub)], model, owners, index, study):
            if name in out:
                continue
            if not name.startswith("Solid") and own:
                element = model.getElement(name)
                kind = element.ShapeType + ("es" if element.ShapeType == "Vertex" else "s")
                if not any(element.isSame(e) for solid in own for e in getattr(solid, kind)):
                    continue
            out.append(name)
    return out


# -- the solve -------------------------------------------------------------------------------------
class Moving(steps.Steps):
    """An event study: the moments of parts that move and meet."""

    def __init__(self, job):
        super().__init__(job)
        quasi = self.kind == motion.QUASI
        self.count = int(
            self.opts["step_intervals"] * self.end if quasi else self.opts["event_intervals"]
        )
        self.rigid = set(rigid_names(job.study))

    def _fresh(self):
        super()._fresh()
        self.rigid_items = []  # the items that hold or move a rigid body
        self.contacts = []  # [(label, faces of one side, faces of the other, options)]
        self.contact_lines = []  # their cards
        self.touch_sizes = []  # [(mm, mm)] of the elements on the two sides of each contact

    def times(self, count):
        points = [p for _n, p in self.curves.values() if len(p) <= nl.MOST_POINTS]
        return nl.result_times(count, points, self.end, max(count, nl.MOST_RESULTS))

    def finer(self):
        """Rounded edges that a part runs over get small elements of their own (simulation_bends)."""
        if self.kind != motion.QUASI:
            return {}
        from . import simulation_bends

        return simulation_bends.finer(self)

    def unbent(self):
        return self.rigid

    # -- whether they met
    def gather(self):
        self.missed = self._missed(self._met())
        yield from super().gather()

    def _strengths(self):
        """(a safety factor of parts that met nothing would say "safe": there is none then)"""
        import numpy as np

        out = super()._strengths()
        if self.missed and (self.kind == motion.EVENT or self.missed["why"] != meets.APART):
            out = {basis: np.full(len(values), np.nan) for basis, values in out.items()}
        return out

    def _met(self):
        """The pairs of bodies (names) with a force between them at some moment."""
        rows = [r["contact"] for r in self.fields or () if r["contact"] is not None]
        volumes, out = self.job._plain.volumes, []
        still = {n for n, force in self._forces_on_held().items() if force <= meets.FORCE}
        for (_label, a, b), sides in zip(self.contacts, self.meet):
            if {a, b} & still:
                continue
            own = set()
            for v, f in (row for side in sides for row in side):
                turns = sio.CCX_TET_FACES[f - 1]
                if len(volumes[v]) == 10:
                    turns = turns + sio._TET10_MIDS[f - 1]
                own.update(volumes[v][c] for c in turns)
            for ids, values in rows:
                if values.shape[1] > 3 and any(
                    p > meets.PRESSURE and n in own for n, p in zip(ids, values[:, 3])
                ):
                    out.append((a, b))
                    break
        return out

    def _forces_on_held(self):
        """{name: the largest force on it, N} of the rigid bodies that are held still: only what touches them
        pushes on those, and their force is known at more moments than the pressures."""
        sim, out = studies._sim(), {}
        still = {i.Label for i in self.rigid_items if sim.item_data(i)["kind"] == "fixed"}
        for target, nodes in self.carried.items():
            label = self.pins.get(target)
            labels = {label} if isinstance(label, str) else set(label or ()) - {""}
            if not labels or not labels <= still:
                continue
            name = next((n for n in self.rigid if self.nodes_by_body.get(n) == nodes), None)
            sizes = [
                sum(c * c for c in force) ** 0.5
                for t, force in self.pin_forces.get(target) or ()
                if t <= self.reached * (1 + 1e-6)
            ]
            if name and sizes:
                out[name] = max(sizes)
        return out

    def _whole(self, load):
        super()._whole(load)
        load["missed"] = self.missed

    def _missed(self, met):
        """simulation_meeting_core.missed() of this solve, with the labels of the bodies. met: _met()'s."""
        found = studies._sim().study_bodies(self.job.study)
        labels = {b.Name: b.Label for b in found}
        every = [(a.Name, b.Name, opts["type"]) for a, b, opts in pairs(self.job.study)]
        missed = meets.missed([b.Name for b in found], every, met, self.rigid)
        if missed:
            missed["bodies"] = [[labels[n] for n in row] for row in missed["bodies"]]
        return missed

    # -- curves
    def cards(self, cards):
        self._own_curves()
        super().cards(cards)
        self._own_curves()
        for item in self.rigid_items:
            self._drive(item)
        self._rigid_cards(cards)
        self._contact_cards(cards)

    def _own_curves(self):
        """The curve of every item that has none, and the way of a speed."""
        sim, job = studies._sim(), self.job
        case = job._cases[job._case_index]
        self.curves = {}
        for item in sim.items(job.study, case=case):
            if item.Suppressed:
                continue
            data = sim.item_data(item)
            opts = core.options(data["category"], data["kind"], data["options"])
            how = "load"
            if core.kind_info(data["category"], data["kind"]).get("family") == motion.MOTION:
                how = opts["by"]
            own = steps.item_curve(item)
            points = own or motion.default_curve(self.kind, self.end, how)
            if how == "velocity":
                points = motion.way(points, self.end)
            elif not own and points == self.curve:
                continue
            self.curves[item.Label] = ("SFCURVE%d" % (len(self.curves) + 1), points)

    # -- rigid bodies
    def takes(self, item):
        data = studies._sim().item_data(item)
        found = self._bodies_of(item)
        stiff = [b for n, b in found.items() if n in self.rigid]
        if data["kind"] == "prescribed_rotation":
            soft = [b.Label for n, b in found.items() if n not in self.rigid]
            if soft:
                raise SimulationError(RIGID_ONLY % (item.Label, soft[0]))
        if not stiff:
            return super().takes(item)
        if len(stiff) < len(found):
            raise SimulationError(BOTH % item.Label)
        if data["kind"] not in ("fixed", "prescribed_translation", "prescribed_rotation"):
            raise SimulationError(NOT_FACES % item.Label)
        self.rigid_items.append(item)
        return True

    def stiffen(self, model, mesh, subs, held):
        self._mesh, self._model = mesh, model
        self._sort_nodes(mesh, model)
        for name in self.rigid:
            self.stiff |= self.nodes_by_body.get(name, set())
        super().stiffen(model, mesh, subs, held)

    def _drive(self, item):
        """What an item does to its rigid bodies: whole[name][direction 0..5] = (label, value)."""
        data = studies._sim().item_data(item)
        opts = core.options("constraint", data["kind"], data["options"])
        for name, body in self._bodies_of(item).items():
            row = self.whole.setdefault(name, {})
            if data["kind"] == "prescribed_rotation":
                axis = core.unit_vector(opts["axis"])
                turn = math.radians(opts["angle"]) if opts["by"] == "angle" else opts["velocity"]
                own = {3 + k: float(turn) * axis[k] for k in range(3)}
                if opts["point"]:
                    if row.get("point"):
                        raise SimulationError(TWICE_TURNED % (item.Label, row["point"][0], body.Label))
                    row["point"] = (item.Label, tuple(float(c) for c in opts["point"]))
            elif data["kind"] == "fixed":
                own = {k: 0.0 for k, a in enumerate("xyz") if opts.get(a)}
            else:
                own = {k: float(opts[a]) for k, a in enumerate("xyz") if opts.get(a) is not None}
            for k, value in own.items():
                if k in row and row[k][0] != item.Label:
                    both = item.Label, row[k][0], body.Label
                    raise SimulationError(TWICE % (*both, "XYZ"[k]) if k < 3 else TWICE_TURNED % both)
                row[k] = (item.Label, value)

    def middle_of(self, name):
        """The middle (of mass) of a body's solids."""
        parts = [
            mass_exact.solid_properties(s)
            for s, b in zip(self.job._model_shape.Solids, self.job._owners)
            if b.Name == name
        ]
        total = sum(part["volume"] for part in parts)
        return [sum(part["center"][k] * part["volume"] for part in parts) / total for k in range(3)]

    def _rigid_cards(self, cards):
        """Every rigid body: all its nodes moved, or one stiff piece."""
        before = len(self.lines)
        for number, name in enumerate(sorted(self.rigid), 1):
            nodes = sorted(self.nodes_by_body.get(name) or ())
            if not nodes:
                continue
            row = self.whole.get(name) or {}
            turned = any(row.get(k, ("", 0.0))[1] for k in (3, 4, 5))
            if all(k in row for k in range(3)) and not turned:
                target, held = "SFWHOLE%d" % number, (0, 1, 2)
                self.lines.append("*NSET,NSET=%s" % target)
                for i in range(0, len(nodes), 16):
                    self.lines.append(",".join(str(n) for n in nodes[i : i + 16]))
                places = {k: (target, k + 1) for k in held}
                self.pins[target] = tuple(row[k][0] for k in range(3))
                self.carried[target] = set(nodes)
            else:
                point = row["point"][1] if row.get("point") else self.middle_of(name)
                self.stiff -= set(nodes)
                middle, turn = self._rigid(self._mesh, nodes, point)
                places = {k: (middle, k + 1) for k in range(3)}
                places.update({k + 3: (turn, k + 1) for k in range(3)})
                if row:  # (held or moved in some way: it turns only when it is told to)
                    for k in (3, 4, 5):
                        row.setdefault(k, ("", 0.0))
                    target = "SFMID%d" % number
                    self.lines += ["*NSET,NSET=%s" % target, "%d" % middle]
                    self.pins[target] = tuple(row.get(k, ("",))[0] for k in range(3))
                    self.carried[target] = set(nodes)
                self.middles = getattr(self, "middles", {})
                self.middles[name] = (middle, turn)
            for k, place in places.items():
                if k not in row:
                    continue
                label, value = row[k]
                where = "%s,%d,%d" % (place[0], place[1], place[1])
                if value:
                    curve = self.curve_of(label)[0]
                    self.inside += ["*BOUNDARY,AMPLITUDE=%s" % curve, "%s,%.13g" % (where, value)]
                else:
                    self.lines += ["*BOUNDARY", where]
        cards["model"] += self.lines[before:]
        cards["stiff"] = self.stiff
        cards["print"] = []
        for name in self.pins:
            cards["print"] += ["*NODE PRINT,NSET=%s,%s,TOTALS=ONLY" % (name, nl.OUTPUT), "RF"]

    # -- contacts
    def _contact_cards(self, cards):
        """The pairs of faces that can meet, as the solver takes them."""
        job, plain = self.job, self.job._plain
        every = pairs(job.study)
        chosen = [p for p in every if p[2]["type"] == "separation"]
        chosen = [p for p in chosen if not (p[0].Name in self.rigid and p[1].Name in self.rigid)]
        if not chosen:
            return
        groups = plain.groups.get("Face")
        if not groups:
            raise SimulationError(core.MESH_NOT_TOLD % chosen[0][0].Label)
        outer = self._outer()
        boxes, sizes = {}, {}
        for name, faces in outer.items():
            boxes[name], sizes[name] = self._face_boxes(faces)
        young = {}
        for (row, _text), _solids in zip(self.materials, range(len(self.materials))):
            for index, body in enumerate(job._owners, 1):
                if row[4] is None or set(row[4]) & set(job._plain.groups["Solid"][index][0]):
                    young[body.Name] = max(row[1], young.get(body.Name, 0.0))
        self._look(cards)
        touch = [{a.Name, b.Name} for a, b, _k in studies._sim()._contact_data(job.study)[0]]
        lines = []
        for a, b, opts in chosen:
            if a.Name not in outer or b.Name not in outer:
                continue
            near_a, near_b = self._near(a.Name, b.Name, outer, boxes)
            if not near_a or not near_b:
                continue
            self.meet.append((near_a, near_b))
            self.contacts.append((core.both([a.Label, b.Label]), a.Name, b.Name))
            soft = [n for n in (a.Name, b.Name) if n not in self.rigid]
            self.touch_sizes.append((sizes[a.Name], sizes[b.Name]))
            lines += motion.contact_cards(
                len(self.contacts),
                (near_a, near_b),
                [young[n] for n in soft],
                [sizes[a.Name], sizes[b.Name]],
                opts["friction"],
                (a.Name in self.rigid, b.Name in self.rigid),
                self.kind,
                self._without_rims(a.Name, b.Name, near_a, near_b) if {a.Name, b.Name} in touch else None,
            )
        self.touching = bool(self.contacts)
        self.contact_lines = lines
        cards["model"] += lines


def _too_deep(study, a, b):
    """Whether two bodies that push on each other are further inside each other than the contact tolerance
    when an event starts: the solver loses them at once. (The shapes are asked, not the meshes: what only
    touches has nothing in common. A thin layer in common is 2 x volume / area thick; a thicker piece is
    thicker than that says, so nobody is refused for less than the tolerance.)"""
    sim = studies._sim()
    key = {a.Name, b.Name}
    if not any({x.Name, y.Name} == key and o["type"] == "separation" for x, y, o in pairs(study)):
        return False
    try:
        common = bodies.global_shape(a, copy=False).common(bodies.global_shape(b, copy=False))
        thick = 2.0 * common.Volume / common.Area if common.Area > 0 else 0.0
    except Exception as exc:  # (then the warning stays)
        log("simulation: how deep %s is in %s was not found: %s" % (a.Label, b.Label, exc))
        return False
    return thick > float(sim.settings(study)["contact_tolerance"])


def checks(study, case, touching):
    """[(level, sentence)] of what an event study lacks."""
    sim = studies._sim()
    kind = studies.kind_of(study)
    out, end = [], end_of(study)
    rigid = set(rigid_names(study))
    held, pushed, moves = set(), set(), False
    for item in sim.items(study, case=case):
        if item.Suppressed:
            continue
        data = sim.item_data(item)
        info = core.kind_info(data["category"], data["kind"])
        if data["category"] not in ("constraint", "load"):
            continue
        refused = motion.refused_item(kind, data["kind"], info["title"], info.get("family"))
        if refused:
            out.append(("error", tfmt("{item}: {problem}", item=item.Label, problem=refused)))
            continue
        opts = core.options(data["category"], data["kind"], data["options"])
        own = steps.item_curve(item)
        wrong = motion.curve_problem(kind, own, end) if own else ""
        if wrong:
            out.append(("error", tfmt("{item}: {problem}", item=item.Label, problem=wrong)))
        if kind == motion.QUASI and opts.get("by") == "velocity":
            out.append(("error", tfmt("{item}: {problem}", item=item.Label, problem=motion.ONLY_STEPS)))
        if data["category"] == "constraint":
            for obj, _sub in sim._picks(item.References):
                body = obj if bodies.is_body(obj) else bodies.body_of(obj)
                if body is not None:
                    held.add(body.Name)
                    if data["kind"] == "prescribed_rotation" and body.Name not in rigid:
                        out.append(("error", RIGID_ONLY % (item.Label, body.Label)))
        if data["category"] == "load" or info.get("family") == motion.MOTION:
            moves = True
            for obj, _sub in sim._picks(item.References):
                pushed.add((obj if bodies.is_body(obj) else bodies.body_of(obj) or obj).Name)
    if kind == motion.QUASI:
        glued = [(a.Name, b.Name) for a, b, t in touching if t == "bonded"]
        for _round in glued:
            held |= {n for pair in glued if set(pair) & held for n in pair}
        for body in sim.study_bodies(study):
            if body.Name not in held:
                out.append(("error", FREE_BODY % body.Label))
        for piece, free in sim.not_held(study, touching, case):
            if all(b.Name in held for b in piece):
                names = ", ".join(b.Label for b in piece)
                out.append(("warning", FREE_WAY % (names, core.either(free))))
        if not moves and not sim.settings(study)["gravity"]["on"]:
            out.append(("error", ALL_HELD))
    for a, b, volume in sim._contact_data(study)[1] if len(sim.study_bodies(study)) > 1 else ():
        if kind == motion.EVENT and _too_deep(study, a, b):
            out.append(("error", event.IN_EACH_OTHER % (a.Label, b.Label)))
            continue
        out.append(("warning", OVERLAP % (a.Label, b.Label, core.fmt(volume, 3))))
    for a, b, t in touching:
        if t == "separation" and {a.Name, b.Name} <= rigid and pushed & {a.Name, b.Name}:
            out.append(("warning", BOTH_RIGID % (a.Label, b.Label)))
    if touching and all(t == "no_contact" for _a, _b, t in touching):
        out.append(("warning", NOTHING_MEETS))
    return out
