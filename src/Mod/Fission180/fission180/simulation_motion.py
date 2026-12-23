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

from . import bodies
from . import simulation_core as core
from . import simulation_io as sio
from . import simulation_motion_core as motion
from . import simulation_nonlinear as steps
from . import simulation_nonlinear_core as nl
from . import simulation_studies as studies

SimulationError = core.SimulationError

BOTH = (
    "%s is on a rigid body and on others: a rigid body is held and moved whole. Make one constraint for "
    "each."
)
TWICE = "%s and %s both move %s in %s: suppress one of them."
RIGID_ONLY = "%s turns rigid bodies only: make %s rigid (CONSTRAINTS > Rigid Bodies), or take it out."
NOT_FACES = "%s can hold a rigid body only whole: use Fixed or Prescribed Translation on it."
FREE_BODY = (
    "Nothing holds %s: in a Quasi-Static study each body is held or moved by something. Hold it in the "
    "directions it should not move, with a Fixed or a Prescribed Translation of 0."
)
FREE_WAY = (
    "%s can still %s. That is fine when a contact stops it from the start on; if not, hold it there with a "
    "Prescribed Translation of 0."
)
OVERLAP = (
    "%s and %s overlap at the start (%s mm3): they push each other apart from the first moment on, as a "
    "shrunk-on ring does. Move them apart if that is not what you meant."
)
ALL_HELD = "Nothing moves in this study: add a Prescribed Translation or a load."
WENT_PAST = (
    "%s and %s bent farther than Fission 180 looked for faces that could meet: look whether they pass through "
    "each other in the results."
)
BOTH_RIGID = (
    "%s and %s are both rigid: they do not feel each other and pass through. Let one of them bend if they "
    "are to meet."
)
NOTHING_MEETS = "Every contact between the bodies is off: they pass through each other."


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
        raise SimulationError(motion.FOR_MOVING % "Rigid Bodies")
    inside = {b.Name for b in sim.study_bodies(study)}
    names = []
    for body in chosen:
        if body.Name not in inside:
            raise SimulationError("%s is not in this study." % body.Label)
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
        middle = bodies.global_shape(body, copy=False).BoundBox.Center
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
        self.whole = {}  # rigid body name -> its driven directions (_drive)
        self.rigid_items = []  # the items that hold or move a rigid body
        self.looked = []  # [((body name, its ways), the same of the other, mm looked at beyond them)]
        self.contact_lines = []  # their cards
        self.meet = []  # [(element faces of one side, of the other)]
        self.contacts = []  # [(label, faces of one side, faces of the other, options)]

    def times(self, count):
        points = [p for _n, p in self.curves.values() if len(p) <= nl.MOST_POINTS]
        return nl.result_times(count, points, self.end, max(count, nl.MOST_RESULTS))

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
    def _bodies_of(self, item):
        """The bodies an item is on."""
        found = {}
        for sub in self.job._subs[item.Name]:
            for index in self._solids_of(sub):
                body = self.job._owners[index - 1]
                found[body.Name] = body
        return found

    def _solids_of(self, sub):
        if sub.startswith("Solid"):
            return [int(sub[5:])]
        model = self.job._model_shape
        element = model.getElement(sub)
        kind = element.ShapeType + ("es" if element.ShapeType == "Vertex" else "s")
        return [
            k
            for k, solid in enumerate(model.Solids, 1)
            if any(element.isSame(e) for e in getattr(solid, kind))
        ]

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
        self.nodes_by_body = {}
        for index, body in enumerate(self.job._owners, 1):
            nodes = self.nodes_by_body.setdefault(body.Name, set())
            nodes.update(mesh.nodes_of(model, "Solid%d" % index))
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
                        raise SimulationError(TWICE % (item.Label, row["point"][0], body.Label, "its turn"))
                    row["point"] = (item.Label, tuple(float(c) for c in opts["point"]))
            elif data["kind"] == "fixed":
                own = {k: 0.0 for k, a in enumerate("xyz") if opts.get(a)}
            else:
                own = {k: float(opts[a]) for k, a in enumerate("xyz") if opts.get(a) is not None}
            for k, value in own.items():
                if k in row and row[k][0] != item.Label:
                    where = ("X", "Y", "Z", "its turn", "its turn", "its turn")[k]
                    raise SimulationError(TWICE % (item.Label, row[k][0], body.Label, where))
                row[k] = (item.Label, value)

    def middle_of(self, name):
        """The middle (of mass) of a body's solids."""
        parts = [
            (s.CenterOfMass, s.Volume)
            for s, b in zip(self.job._model_shape.Solids, self.job._owners)
            if b.Name == name
        ]
        total = sum(v for _c, v in parts)
        return [sum(c[k] * v for c, v in parts) / total for k in range(3)]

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
    def _ways(self, name):
        """[(least, most) per axis] a body goes when its way is given in all three directions (a held
        face's body too), None when it can go anywhere."""
        row = self.whole.get(name)
        if name in self.rigid:
            if not row or not all(k in row for k in range(3)) or any(row.get(k, ("", 0))[1] for k in (3, 4, 5)):
                return None
            out = []
            for k in range(3):
                label, value = row[k]
                shares = [value * m for _t, m in self.curve_of(label)[1]] if value else [0.0]
                out.append((min(shares + [0.0]), max(shares + [0.0])))
            return out
        ways = [None, None, None]
        nodes = self.nodes_by_body.get(name) or ()
        for node in set(nodes) & set(self.held):
            for label, direction in self.held[node]:
                for k in range(3):
                    if abs(direction[k]) > 0.999:
                        value = self.values.get((node, k), 0.0)
                        shares = [value * m for _t, m in self.curve_of(label)[1]] if value else [0.0]
                        low, high = ways[k] or (0.0, 0.0)
                        ways[k] = (min(shares + [low]), max(shares + [high]))
        return ways if all(ways) else None

    def sides_that_meet(self):
        return self.meet

    def _contact_cards(self, cards):
        """The pairs of faces that can meet, as the solver takes them."""
        job, plain = self.job, self.job._plain
        self.values = {(n, d): v for n, row in cards["spc"].items() for d, v in row.items()}
        every = pairs(job.study)
        chosen = [p for p in every if p[2]["type"] == "separation"]
        chosen = [p for p in chosen if not (p[0].Name in self.rigid and p[1].Name in self.rigid)]
        if not chosen:
            return
        groups = plain.groups.get("Face")
        if not groups:
            raise SimulationError(core.MESH_NOT_TOLD % chosen[0][0].Label)
        by_face = studies._sim()._face_solids(job._model_shape)
        outer = {}  # body name -> [(volume, face number)] of its skin
        for index, solids in by_face.items():
            if len(solids) == 1 and index in groups:
                name = job._owners[solids[0] - 1].Name
                outer.setdefault(name, []).extend(sio.element_faces(plain, list(groups[index][0])))
        boxes, sizes = {}, {}
        for name, faces in outer.items():
            boxes[name], sizes[name] = self._face_boxes(faces)
        young = {}
        for (row, _text), _solids in zip(self.materials, range(len(self.materials))):
            for index, body in enumerate(job._owners, 1):
                if row[4] is None or set(row[4]) & set(job._plain.groups["Solid"][index][0]):
                    young[body.Name] = max(row[1], young.get(body.Name, 0.0))
        self.reach = self._reach()
        lines = []
        for a, b, opts in chosen:
            if a.Name not in outer or b.Name not in outer:
                continue
            near_a, near_b = self._near(a.Name, b.Name, outer, boxes)
            if not near_a or not near_b:
                continue
            self.meet.append((near_a, near_b))
            self.contacts.append(("%s and %s" % (a.Label, b.Label), a.Name, b.Name))
            soft = [n for n in (a.Name, b.Name) if n not in self.rigid]
            lines += motion.contact_cards(
                len(self.contacts),
                (near_a, near_b),
                [young[n] for n in soft],
                [sizes[a.Name], sizes[b.Name]],
                opts["friction"],
                (a.Name in self.rigid, b.Name in self.rigid),
                self.kind,
            )
        self.touching = bool(self.contacts)
        self.contact_lines = lines
        cards["model"] += lines

    def _face_boxes(self, faces):
        """(numpy array of the element faces' boxes, their size): what can come near is told by them."""
        import numpy as np

        plain = self.job._plain
        corners = np.array(
            [
                [plain.nodes[plain.volumes[v][k]] for k in sio.CCX_TET_FACES[number - 1]]
                for v, number in faces
            ]
        )
        area = np.linalg.norm(
            np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1
        )
        box = np.concatenate([corners.min(axis=1), corners.max(axis=1)], axis=1)
        return box, float(np.sqrt(np.median(area)))

    def _near(self, a, b, outer, boxes):
        """The element faces of two bodies that can come near each other: all of them when one of the
        two can go or bend anywhere."""
        ways = self._ways(a), self._ways(b)
        bends = a not in self.rigid or b not in self.rigid
        if None in ways or (bends and self.reach is None):
            return outer[a], outer[b]
        # (how b moves as a sees it; the room is for what bends out of its way)
        seen = [(ways[1][k][0] - ways[0][k][1], ways[1][k][1] - ways[0][k][0]) for k in range(3)]
        back = [(-high, -low) for low, high in seen]
        out, rooms = [], []
        for mine, other, moves in ((a, b, seen), (b, a, back)):
            box = boxes[other]
            whole = tuple(box[:, :3].min(axis=0)) + tuple(box[:, 3:].max(axis=0))
            size = max(whole[k + 3] - whole[k] for k in range(3))
            rooms.append(ROOM * size + (self.reach if bends else 0.0))
            grown = motion.swept(whole, moves, rooms[-1])
            mine_box = boxes[mine]
            keep = (mine_box[:, :3] <= grown[3:]).all(axis=1) & (mine_box[:, 3:] >= grown[:3]).all(axis=1)
            out.append([f for f, k in zip(outer[mine], keep) if k])
        self.looked.append(((a, ways[0]), (b, ways[1]), min(rooms)))
        return out

    def _reach(self):
        """How far (mm) a body that bends can be pushed out of its place: as far as anything is moved.
        None: any distance, since a load pushes one that bends or is free, or a body turns. (A load on a
        rigid body whose way is given moves nothing.)"""
        sim, job = studies._sim(), self.job
        case = job._cases[job._case_index]
        given = {n for n in self.rigid if self._ways(n) is not None}
        if sim.case_gravity(job.study, case)["on"]:
            return None
        for item in sim.items(job.study, "load", case):
            if not item.Suppressed and not set(self._bodies_of(item) or ("",)) <= given:
                return None
        driven = {}  # item label -> its movement per axis
        for row in self.whole.values():
            if any(row.get(k, ("", 0.0))[1] for k in (3, 4, 5)):
                return None
            for k in range(3):
                if k in row:
                    driven.setdefault(row[k][0], [0.0] * 3)[k] = row[k][1]
        for (node, k), value in self.values.items():
            if value:
                driven.setdefault(self.moved.get((node, k)), [0.0] * 3)[k] = value
        return max(
            [
                math.dist(way, (0.0, 0.0, 0.0)) * max(abs(m) for _t, m in self.curve_of(label)[1])
                for label, way in driven.items()
            ]
            + [0.0]
        )

    def _read(self):
        super()._read()
        self._went_past()

    def _went_past(self):
        """A note for every two bodies that bent farther than _near looked for faces that could meet."""
        at = {n: i for i, n in enumerate(self.node_ids)}
        names = {b.Name: b.Label for b in self.job._owners}
        far = {}

        def past(name, ways):
            if name in self.rigid:
                return 0.0
            if name not in far:
                rows = [at[n] for n in self.nodes_by_body[name] if n in at]
                far[name] = max(
                    max(ways[k][0] - f["displacement"][rows, k].min(), f["displacement"][rows, k].max() - ways[k][1])
                    for f in self.fields
                    for k in range(3)
                )
            return max(far[name], 0.0)

        for one, other, room in self.looked:
            if past(*one) + past(*other) > room:
                self.note(WENT_PAST % (names[one[0]], names[other[0]]))


ROOM = 0.1  # of the other body's size: how far past its way faces are still looked at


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
            out.append(("error", "%s: %s" % (item.Label, refused)))
            continue
        opts = core.options(data["category"], data["kind"], data["options"])
        own = steps.item_curve(item)
        wrong = motion.curve_problem(kind, own, end) if own else ""
        if wrong:
            out.append(("error", "%s: %s" % (item.Label, wrong)))
        if kind == motion.QUASI and opts.get("by") == "velocity":
            out.append(("error", "%s: %s" % (item.Label, motion.ONLY_STEPS)))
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
                out.append(("warning", FREE_WAY % (names, " or ".join(free))))
        if not moves and not sim.settings(study)["gravity"]["on"]:
            out.append(("error", ALL_HELD))
    for a, b, volume in sim._contact_data(study)[1] if len(sim.study_bodies(study)) > 1 else ():
        out.append(("warning", OVERLAP % (a.Label, b.Label, core.fmt(volume, 3))))
    for a, b, t in touching:
        if t == "separation" and {a.Name, b.Name} <= rigid and pushed & {a.Name, b.Name}:
            out.append(("warning", BOTH_RIGID % (a.Label, b.Label)))
    if touching and all(t == "no_contact" for _a, _b, t in touching):
        out.append(("warning", NOTHING_MEETS))
    return out
