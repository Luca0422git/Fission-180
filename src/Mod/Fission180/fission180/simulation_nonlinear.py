# SPDX-License-Identifier: LGPL-2.1-or-later
"""Nonlinear Static Stress in a solve (simulation.Job): the load comes on in steps, and every moment
that is kept is a result set of its own ("t4") on the mesh they share, as Heat over Time's are. The
rules and the sentences are in simulation_nonlinear_core.py; spec: docs/fission180/dev/briefs/track-h.md.

What a small-movement solve writes as equations in the directions of the start is wrong once a face
turns, so here such a face is one stiff piece (*RIGID BODY) with a middle that moves and turns:
- a Pin's face turns about its axis; what a Remote constraint holds, moves and turns with its point;
- a Moment turns its face however far it went (forces that keep their direction would push less and
  less; measured: 70 % off after a quarter turn); a Remote Force pulls at its point.

When the solver stops before the end, the solve is tried once more with shorter steps and wider limits
on what may be left over; if it stops again, the study keeps what it reached and says so."""

import os
import time

from . import log
from . import simulation_core as core
from . import simulation_io as sio
from . import simulation_meeting as meeting
from . import simulation_meeting_core as meets
from . import simulation_motion_core as motion
from . import simulation_nonlinear_core as nl
from . import simulation_studies as studies
from . import simulation_studies_core as rules
from . import simulation_touch_core as touch
from .i18n import tfmt, tjoin, tr

SimulationError = core.SimulationError
WATCH_SECONDS = 0.5
OWN_SHARE = 0.5  # of a face's nodes that nothing else holds, for it to move as one stiff piece
ROUND_STIFF = 1000.0  # how stiffly a round face is kept on its axis: x Young's modulus x the element size
FINER = 4  # the second try stops at so many times as many moments
STUDY_CURVE = "SFSTUDY"  # the amplitude of everything without a curve of its own


NO_START = (
    tr("The solver found no balance even for a small part of the load. Usually a body can still move or spin "
    "freely: hold every body in X, Y and Z. Or the load is far too big: try a hundredth of it.")
)
THROWN = (
    tr("A part flies off as soon as the load begins: nothing holds it in the way of the load until it touches another "
    "part, so there is no balance to find. Move it by a distance instead of a force (a prescribed movement), "
    "place it so that it touches from the start, or hold it in that direction.")
)
FACE_STIFF = tr("The face of %s moves and turns as one stiff piece: it does not bend or stretch itself.")
KEEPS_DIRECTION = (
    tr("%s is put on as forces that keep their direction, because most of its face is held or turned by "
    "something else too, or because each of its faces is pushed by itself: once a face turns more than "
    "about 10 degrees they push less than it says.")
)
TURNED_FAR = 5.0  # degrees
TURNED = (
    tr("%s holds a cone or a free-form face along the directions it had at the start, and the face turned by %s "
    "degrees: it is held back and the stresses there are too high. On a cylinder, a ball or a flat face it is "
    "right however far the part turns.")
)
PRINTED = tr("%s is set as 3D-printed: this study takes solid material only (Study Materials).")
# What is carried by equations or beams in the directions of the start
LEFT_OUT = ("rigid_connector", "bolt_connector")
TURNS_WRONG = (
    tr("a %s cannot be in this study yet: it keeps the directions of the start, which is wrong once parts "
    "turn. Suppress it.")
)


# -- the study's data ------------------------------------------------------------------------------
def choice_of(study, body, data=None):
    """What the person chose for a body's behaviour: {"model", "numbers", "table"}, {} for "from the
    material"."""
    data = data if data is not None else studies._sim().study_data(study)
    found = (data.get("behaviours") or {}).get(body.Name)
    return dict(found) if isinstance(found, dict) else {}


def set_choice(study, body, choice):
    """Choose what a body's material does in this study; None: from its material again."""
    sim = studies._sim()
    data = sim.study_data(study)
    rows = dict(data.get("behaviours") or {})
    if not choice or choice.get("model", "auto") == "auto":
        rows.pop(body.Name, None)
    else:
        name, props, _source = sim.study_material(study, body)
        wrong = nl.material_problem(name, props, choice)
        if wrong:
            raise SimulationError(wrong)
        rows[body.Name] = {k: v for k, v in choice.items() if k in ("model", "numbers", "table") and v}
    data.pop("behaviours", None)
    if rows:
        data["behaviours"] = rows
    sim._save(study, sim.STUDY_PROP, data)


def behaviour_of(study, body):
    from . import simulation_results, simulation_steps_core

    sim = studies._sim()
    name, props, _source = sim.study_material(study, body)
    name = sim.material_label(name)
    # (the sentences in the design's units)
    stress = simulation_steps_core.stress_text(simulation_results._step_units(study)[1])
    wrong = nl.material_problem(name, props, choice_of(study, body), stress)
    if wrong:
        raise SimulationError(wrong)
    return nl.behaviour(name, props, choice_of(study, body), stress)


def item_curve(item):
    """The load curve of an item of its own (points), None when it follows the study's."""
    points = studies._sim().item_data(item).get("curve")
    if nl.curve_problem(points or ()):
        return None
    return tuple((float(t), float(m)) for t, m in points) if points else None


def set_item_curve(item, points):
    """Give a load or a Prescribed Displacement a curve of its own; None: the study's."""
    sim = studies._sim()
    data = sim.item_data(item)
    data.pop("curve", None)
    if points:
        wrong = nl.curve_problem(points, end_of(sim.study_of(item)))
        if wrong:
            raise SimulationError(wrong)
        data["curve"] = [[float(t), float(m)] for t, m in points]
    sim._save(item, sim.ITEM_PROP, data)


def end_of(study):
    """When the study's last step ends."""
    from . import simulation_motion

    end = simulation_motion.end_of(study)
    return 1.0 if end is None else end


def study_curve(study, opts=None):
    opts = opts or studies._sim().settings(study)
    kind = studies.kind_of(study)
    if motion.moving(kind):
        return motion.default_curve(kind, opts["event_duration"], "load")
    return nl.curve_points(opts["load_curve"], opts["load_table"])


class Steps(meeting.Meeting, studies.Side):
    """The moments of a study that follows its model step by step."""

    TABLES = ("DISP", "STRESS", "TOSTRAIN", "PE", "FORC", "CONTACT")  # of the solver's result file
    bends = True

    def __init__(self, job):
        super().__init__(job)
        self.opts = studies._sim().settings(job.study)
        self.end = end_of(job.study)
        self.curve = study_curve(job.study, self.opts)
        self.count = int(self.opts["steps"])  # how many moments its results are kept at
        self.tries = []  # [(input name, the times it keeps, time reached)]
        self._looked = 0.0
        self._fresh()

    def _fresh(self):
        self.curves = {}  # item label -> (amplitude name, points)
        self.groups = []  # [(amplitude name, points, {node: force})]
        self.moved = {}  # (node, dof) -> item label
        self.later = []  # constraints that become stiff pieces once the others are known
        self.round = []  # [(item, [faces])]: Frictionless on cylinders and balls (hold_rounds)
        self.bent = {}  # label of a Frictionless -> its other curved faces, then their nodes
        self.stiff = set()  # the nodes of stiff pieces
        self.pins = {}  # node set of a pin's middle -> its label
        self.carried = {}  # the same set -> the nodes that middle carries
        self.lines = []  # *RIGID BODY and what holds it
        self.inside = []  # what the step itself holds of them
        self.touching = False  # whether bodies can meet
        self.next = None  # number of the next node that is only the solver's
        self.next_element = None  # and of the next element
        self.fields = None
        self.crushed = False  # whether moments were left out: a mesh element lost its volume there
        self.reached = 0.0
        self.strayed = []  # [(time, label)] of the moments shown whose force is not to be trusted
        self.stopped = False  # the person stopped it, and wants what it has solved
        self._fresh_meeting()
        self.flew = False  # a part thrown away by its load (watch)

    def begin(self):
        super().begin()
        self.tries = []
        self._fresh()

    def note(self, text):
        if text and text not in self.job.notes:
            self.job.notes.append(text)

    # -- the input: asked by simulation._solver_cards
    def takes(self, item):
        """The constraints written here (stiffen), after all the others."""
        data = studies._sim().item_data(item)
        opts = core.options("constraint", data["kind"], data["options"])
        # (a Pin held along its axis only: a plane, right however far it moves)
        if data["kind"] != "remote" and not (data["kind"] == "pin" and opts["radial"]):
            return False
        self.later.append(item)
        return True

    def rounds(self, item, model, faces):
        """A Frictionless on a cylinder or a ball: the part can turn a long way there."""
        sim, own = studies._sim(), []
        if sim.item_data(item)["kind"] != "frictionless":
            return own
        for sub in faces:
            kind = sim._model_element(model, sub).Surface.TypeId if sub.startswith("Face") else ""
            if kind in ("Part::GeomCylinder", "Part::GeomSphere"):
                own.append(sub)
            elif kind and kind != "Part::GeomPlane":
                self.bent.setdefault(item.Label, []).append(sub)
        if own:
            self.round.append((item, own))
        return own

    def hold_rounds(self, model, mesh):
        """Each node of a round face keeps its distance to the axis (a ball's: to the middle): a very stiff
        spring goes from it to a point of its own on the axis, which moves along the axis with it. So the
        face can turn, slide and stretch, and only what pushes it off the axis is held."""
        sim, job = studies._sim(), self.job
        size = float(job.mesh_info.get("size") or 1.0)
        solids = sim._face_solids(model)
        for item, faces in self.round:
            done, points = set(), []
            for sub in faces:
                face = sim._model_element(model, sub)
                young = max(
                    float(sim.study_material(job.study, job._owners[k - 1])[1]["youngs_mpa"])
                    for k in solids[int(sub[4:])]
                )
                springs = []
                if face.Surface.TypeId == "Part::GeomSphere":
                    c = face.Surface.Center
                    centre, axis = (c.x, c.y, c.z), (0.0, 0.0, 0.0)
                else:
                    centre, axis, _sign = sim._cylinder_frame(face)
                for node in mesh.nodes_of(model, sub):
                    if node in done:
                        continue
                    done.add(node)
                    at = mesh.point(node)
                    far = sum((at[k] - centre[k]) * axis[k] for k in range(3))
                    point = self._new_nodes(mesh, [centre[k] + far * axis[k] for k in range(3)], 1)[0]
                    for k in range(3):
                        if abs(axis[k]) < 1e-9:
                            self.lines += ["*BOUNDARY", "%d,%d" % (point, k + 1)]
                            continue
                        terms = [(point, k + 1, -1.0)]
                        terms += [(node, m + 1, axis[k] * axis[m]) for m in range(3) if abs(axis[m]) > 1e-9]
                        self.lines += sio._equation(terms)
                    points.append(point)
                    springs.append((node, point))
                self._springs(mesh, springs, ROUND_STIFF * young * size)
            name = "SFROUND%d" % self.next_element
            self.lines += ["*NSET,NSET=%s" % name] + ["%d," % n for n in points]
            self.pins[name] = item.Label
        for label, faces in self.bent.items():
            self.bent[label] = {n for sub in faces for n in mesh.nodes_of(model, sub)}

    def _springs(self, mesh, pairs, stiff):
        """Springs (N/mm) between pairs of nodes, along the line between them wherever they are."""
        if not pairs:
            return
        if self.next_element is None:
            self.next_element = max(mesh.plain.volumes) + 1
        first, self.next_element = self.next_element, self.next_element + len(pairs)
        self.lines.append("*ELEMENT,TYPE=SPRINGA,ELSET=SFSPRING%d" % first)
        self.lines += ["%d,%d,%d" % ((first + k,) + pair) for k, pair in enumerate(pairs)]
        # (without a decimal point CalculiX takes the number for a direction)
        self.lines += ["*SPRING,ELSET=SFSPRING%d" % first, "", "%.6f" % stiff]

    def _new_nodes(self, mesh, point, count):
        if self.next is None:
            self.next = max(mesh.plain.nodes) + 1
        made = list(range(self.next, self.next + count))
        self.next += count
        self.lines += ["*NODE"] + ["%d,%.13g,%.13g,%.13g" % ((n,) + tuple(point)) for n in made]
        return made

    def _rigid(self, mesh, nodes, point):
        """(middle, turn): the two nodes that move and turn `nodes` as one stiff piece."""
        middle, turn = self._new_nodes(mesh, point, 2)
        name = "SFSTIFF%d" % middle
        self.lines.append("*NSET,NSET=%s" % name)
        ordered = sorted(nodes)
        for k in range(0, len(ordered), 16):
            self.lines.append(",".join(str(n) for n in ordered[k : k + 16]))
        self.lines.append("*RIGID BODY,NSET=%s,REF NODE=%d,ROT NODE=%d" % (name, middle, turn))
        self.stiff |= set(nodes)
        return middle, turn

    @staticmethod
    def _across(axis):
        """Two directions square to `axis` and to each other."""
        k = min(range(3), key=lambda i: abs(axis[i]))
        a = [0.0, 0.0, 0.0]
        a[k] = 1.0
        dot = sum(p * q for p, q in zip(a, axis))
        u = core.unit_vector([p - dot * q for p, q in zip(a, axis)])
        v = (
            axis[1] * u[2] - axis[2] * u[1],
            axis[2] * u[0] - axis[0] * u[2],
            axis[0] * u[1] - axis[1] * u[0],
        )
        return u, v

    def _hold(self, node, directions):
        """Cards that keep `node` from moving along these directions."""
        whole = [k for k in range(3) if all(abs(d[k]) < 1e-9 for d in directions)]
        if len(directions) == 3 or len(whole) == 3 - len(directions):
            for k in range(3):
                if k not in whole:
                    self.lines += ["*BOUNDARY", "%d,%d,%d" % (node, k + 1, k + 1)]
            return
        used = set()
        for d in directions:
            order = sorted((k for k in range(3) if k not in used), key=lambda k: -abs(d[k]))
            used.add(order[0])
            terms = [(node, order[0] + 1, d[order[0]])]
            terms += [
                (node, k + 1, d[k]) for k in range(3) if k != order[0] and abs(d[k]) > 1e-12
            ]
            self.lines += sio._equation(terms)

    def stiffen(self, model, mesh, subs, held):
        """held: the nodes the other constraints hold (one on a shared edge stays theirs)."""
        sim = studies._sim()
        if not self.nodes_by_body:
            self._sort_nodes(mesh, model)
        self.busy = set(held)
        for item in self.later:
            data = sim.item_data(item)
            opts = core.options("constraint", data["kind"], data["options"])
            faces = [s for s in subs[item.Name] if s.startswith("Face")]
            if data["kind"] == "remote":
                self._remote(item, opts, self._own_nodes(item, model, mesh, faces), mesh)
                continue
            for group, centre, axis in self._around(model, mesh, faces):
                self._pin(item, opts, self._own_nodes(item, model, mesh, group), mesh, centre, axis)

    def _own_nodes(self, item, model, mesh, faces):
        nodes = set()
        for sub in faces:
            nodes.update(mesh.nodes_of(model, sub))
        nodes -= self.busy | self.stiff
        if len(nodes) < 3:
            raise SimulationError(
                tr("{item} found no mesh nodes of its own to hold: make the mesh finer there, or take away what "
                "else holds that face.", item=item.Label)
            )
        return nodes

    def _around(self, model, mesh, faces):
        """[([faces], point on the axis, axis)] of a Pin's faces: the parts of one bore together, two
        lugs on one axis each by itself (they may turn apart)."""
        sim, out = studies._sim(), []
        for sub in faces:
            centre, axis, _sign = sim._cylinder_frame(sim._model_element(model, sub))
            nodes = set(mesh.nodes_of(model, sub))
            for row in out:
                to = [centre[k] - row[1][k] for k in range(3)]
                along = sum(to[k] * row[2][k] for k in range(3))
                aside = sum((to[k] - along * row[2][k]) ** 2 for k in range(3)) ** 0.5
                turned = abs(abs(sum(axis[k] * row[2][k] for k in range(3))) - 1.0)
                if nodes & row[3] and aside < 1e-4 and turned < 1e-9:
                    row[0].append(sub)
                    row[3].update(nodes)
                    break
            else:
                out.append([[sub], centre, axis, nodes])
        return [row[:3] for row in out]

    def _held_middle(self, item, middle, nodes):
        name = "SFPIN%d" % middle
        self.lines += ["*NSET,NSET=%s" % name, "%d" % middle]
        self.pins[name] = item.Label
        self.carried[name] = set(nodes)

    def _pin(self, item, opts, nodes, mesh, centre, axis):
        points = [mesh.point(n) for n in nodes]
        along = [sum((p[k] - centre[k]) * axis[k] for k in range(3)) for p in points]
        mean = (min(along) + max(along)) / 2.0
        middle, turn = self._rigid(mesh, nodes, [centre[k] + mean * axis[k] for k in range(3)])
        across = list(self._across(axis))
        self._hold(middle, across + [axis] if opts["axial"] else across)
        self._hold(turn, across + [axis] if opts["tangential"] else across)
        self._held_middle(item, middle, nodes)

    def _remote(self, item, opts, nodes, mesh):
        middle, turn = self._rigid(mesh, nodes, opts["point"])
        for node, names in ((middle, ("x", "y", "z")), (turn, ("rx", "ry", "rz"))):
            for k, name in enumerate(names):
                if opts[name]:
                    self.lines += ["*BOUNDARY", "%d,%d,%d" % (node, k + 1, k + 1)]
        self._held_middle(item, middle, nodes)
        self.note(FACE_STIFF % item.Label)

    def forces(self, item, model, mesh, subs):
        """A moment, or a force from a point away from the part, on a face that moves as one stiff
        piece."""
        sim = studies._sim()
        kind = sim.item_data(item)["kind"]
        if kind not in ("moment", "remote_moment", "remote_force"):
            return None
        opts = sim.current_options(item)
        faces = [s for s in subs if s.startswith("Face")]
        nodes = set()
        for sub in faces:
            nodes.update(mesh.nodes_of(model, sub))
        # (what else holds a corner or an edge of the face keeps it: the rest of the face moves as one)
        own = nodes - self.busy - self.stiff
        if (opts.get("per_entity") and len(faces) > 1) or len(own) < max(OWN_SHARE * len(nodes), 3):
            self.note(KEEPS_DIRECTION % item.Label)
            return None
        size = float(opts["magnitude"]) * (-1.0 if opts.get("flip") else 1.0)
        if opts.get("direction") == "normal":
            face = sim._model_element(model, faces[0])
            if not sim._flat(face):
                raise SimulationError(tfmt("{item}: {problem}", item=item.Label, problem=core.NORMAL_NEEDS_FLAT["moment"]))
            n = face.normalAt(*sim._middle_uv(face))
            axis = core.unit_vector((n.x, n.y, n.z))
        else:
            axis = core.unit_vector(opts.get("vector") or [0, 0, 1])
        if kind == "remote_force":
            point = opts["point"]
        else:
            points = [mesh.point(n) for n in nodes]
            point = [sum(p[k] for p in points) / len(points) for k in range(3)]
        middle, turn = self._rigid(mesh, own, point)
        self.note(FACE_STIFF % item.Label)
        return {middle if kind == "remote_force" else turn: [size * c for c in axis]}

    def cards(self, cards):
        sim, job = studies._sim(), self.job
        case = job._cases[job._case_index]
        self.curves = {}
        self.groups = []
        for item in sim.items(job.study, case=case):
            points = item_curve(item)
            if points and not item.Suppressed:
                self.curves[item.Label] = ("SFCURVE%d" % (len(self.curves) + 1), points)
        by_item = cards.get("loads_by") or {}
        for label, forces in by_item.items():
            self.groups.append(self.curve_of(label) + (forces,))
        self.moved = cards.get("moved") or {}
        cards["model"] += self.lines
        # (what the static study prints at its end is not asked for: the forces come with every moment)
        cards["print"] = []
        for name in self.pins:
            cards["print"] += ["*NODE PRINT,NSET=%s,%s,TOTALS=ONLY" % (name, nl.OUTPUT), "RF"]
        cards["stiff"] = self.stiff
        self.held = cards.get("held") or {}
        self.behaviours, self.materials, found = {}, [], {}
        for index, body in enumerate(job._owners, 1):
            name, props, _source = sim.study_material(job.study, body)
            made = self.behaviours[body.Name] = behaviour_of(job.study, body)
            if body.Name not in getattr(self, "rigid", ()):  # (a rigid floor does not yield)
                self.note(made["said"])
            key = (name, props.get("density"), made["cards"])
            found.setdefault(key, (props, []))[1].append(index)
        for (name, density, text), (props, solids) in found.items():
            elements = None
            if len(found) > 1:  # (two bodies of one steel can behave differently here)
                elements = []
                for index in solids:
                    elements += sim._volumes_of_solid(
                        job._plain, job._mesh.FemMesh, job._model_shape, index
                    )
                if not elements:
                    raise SimulationError(core.MESH_NOT_TOLD % name)
            density = float(density if density and density > 0 else 1000.0)
            row = (name, float(props["youngs_mpa"]), float(props["poisson"]), density, elements)
            self.materials.append((row, text + "*DENSITY\n%.13g\n" % (density * 1e-12)))

    def reaching(self, contacts, cards):
        """The contacts (simulation_io.split_contacts) with all the faces that can come to touch, not only
        those that touch at the start: a part can slide off its place, or bend onto the other. A Sliding
        contact, which also pulls, keeps to the surface it is on."""
        outer, out = self._outer(), []
        self._look(cards)
        for c in contacts:
            slides = c["type"] == "sliding"
            if not (slides or c["type"] in core.CONTACT_NONLINEAR) or not (c["a_faces"] and c["b_faces"]):
                out.append(c)
                continue
            skins, touching = {}, (c["a_faces"], c["b_faces"])
            for solids, faces in zip((c["a"], c["b"]), touching):
                names = tuple(dict.fromkeys(self.job._owners[k - 1].Name for k in solids))
                skins[names] = sorted(set(faces).union(*(outer.get(n, ()) for n in names)))
            along = [self._surface_of(f, skin) for f, skin in zip(touching, skins.values())]
            share = self._curved_contact(c)
            if slides:
                c = dict(c, share=share)
                sides = [on for on, _round in along]
            else:
                boxes = {names: self._face_boxes(skin)[0] for names, skin in skins.items()}
                sides = [
                    sorted(set(found).union(on).difference(beyond))
                    for found, (on, beyond) in zip(self._near(*skins, skins, boxes), along)
                ]
            self.meet.append(tuple(sides))
            out.append(dict(c, a_faces=sides[0], b_faces=sides[1]))
        return out

    def finer(self):
        return {} if motion.moving(self.kind) else self._finer()

    def curve_of(self, label):
        return self.curves.get(label, (STUDY_CURVE, self.curve))

    def times(self, count):
        points = [self.curve] + [p for _n, p in self.curves.values()]
        return nl.result_times(count, points, self.end)

    # -- the input, in the background
    def write(self, path, plain, materials, faces, gravity, extra):
        self.kept = self.shown = self.times(self.count)
        self._given = (plain, faces, gravity, extra)
        self._write(path)

    def _write(self, path):
        plain, faces, gravity, extra = self._given
        cards = {id(row): text for row, text in self.materials}
        extra = dict(extra, material=lambda row: cards[id(row)])
        extra["write_steps"] = lambda f: self._steps(f, faces, gravity, extra)
        rows = [row for row, _text in self.materials]
        sio.write_input(path, plain, rows, faces, gravity, extra, self.job._cancelled_check)

    def _steps(self, f, faces, gravity, extra):
        groups = list(self.groups)
        whole = {n: list(v) for n, v in (extra.get("loads") or {}).items()}
        for _name, _points, forces in groups:
            for node, force in forces.items():
                acc = whole.setdefault(node, [0.0, 0.0, 0.0])
                for k in range(3):
                    acc[k] -= force[k]
        size = max([abs(c) for v in (extra.get("loads") or {}).values() for c in v] + [0.0])
        rest = {n: v for n, v in whole.items() if max(abs(c) for c in v) > 1e-9 * size}
        if rest:  # (a part that turns: along the study's curve)
            groups.append((STUDY_CURVE, self.curve, rest))
        lines = nl.amplitude(STUDY_CURVE, self.curve)
        for name, points in self.curves.values():
            lines += nl.amplitude(name, points)
        before, loads = nl.load_cards(groups)
        lines += before + nl.time_points(nl.TIMES, self.kept)
        f.write("\n".join(lines) + "\n")
        inner = []
        spc = extra.get("spc") or {}
        still = {n: {d: v for d, v in row.items() if not v} for n, row in spc.items()}
        still = {n: row for n, row in still.items() if row}
        if still:
            inner += ["*BOUNDARY"] + core.inp_boundaries(still)
        by_curve = {}
        for node, row in spc.items():
            for dof, value in row.items():
                if value:
                    name = self.curve_of(self.moved.get((node, dof)))[0]
                    by_curve.setdefault(name, {}).setdefault(node, {})[dof] = value
        for name, rows in by_curve.items():
            inner += ["*BOUNDARY,AMPLITUDE=%s" % name] + core.inp_boundaries(rows)
        inner += self.inside + loads
        for label, value, rows in faces:
            if rows:
                inner.append("*DLOAD,AMPLITUDE=%s" % self.curve_of(label)[0])
                inner += ["%d,P%d,%.13g" % (v, n, value) for v, n in rows]
        if gravity is not None:
            g, (dx, dy, dz) = gravity
            inner.append("*DLOAD,AMPLITUDE=%s" % STUDY_CURVE)
            inner.append("Eall,GRAV,%.13g,%.13g,%.13g,%.13g" % (float(g), dx, dy, dz))
        inner.append(extra.get("print", "").rstrip("\n"))
        text = "\n".join(line for line in inner if line) + "\n"
        plastic = any(b["yield"] for b in self.behaviours.values())
        f.write(self.step(text, plastic, self.touching or bool(extra.get("contact_output"))))

    def step(self, inner, plastic, contact):
        """The solver's step. inner: what is in it; contact: whether bodies touch."""
        return nl.static_step(self.kept, True, inner, bool(self.tries), plastic=plastic, contact=contact)

    # -- while it solves
    def _sta(self):
        try:
            with open(self.base(self.job._input + ".sta"), encoding="utf-8") as handle:
                reached, count = nl.progress(handle.read())
                return reached, count
        except OSError:
            return 0.0, 0

    def watch(self):
        now = time.time()
        if now - self._looked < WATCH_SECONDS:
            return
        self._looked = now
        reached, count = self._sta()
        if count:
            how_far = {"share": nl.share_text(reached / self.end), "count": count}
            self.job.message = (
                tr("Step by step: {share} of the way, {count} steps done (second try, with shorter steps)", **how_far)
                if self.tries
                else tr("Step by step: {share} of the way, {count} steps done", **how_far)
            )
        elif not self.flew:
            self.flew = self.flies_off()
            if self.flew and self.job._process is not None:
                self.job._process.kill()

    def flies_off(self):
        """Whether a part is thrown away by its load, from this try and those before it."""
        tables = []
        for name in [row[0] for row in self.tries] + [self.job._input]:
            try:
                with open(self.base(name + ".cvg"), encoding="utf-8") as handle:
                    tables.append(handle.read())
            except OSError:
                pass
        return nl.flew_off(*tables)

    # -- the results
    def solved(self):
        job = self.job
        reached, _count = self._sta()
        if self.flew or (not reached and self.flies_off()):  # (its last attempts may be newer than the last look)
            raise SimulationError(THROWN)
        if reached < self.end * (1 - 1e-6):
            if not reached and not self.tries and not nl.gave_up(job._output):
                return self.failed()  # (it never came to solving)
            self.tries.append((job._input, self.kept, reached))
            if len(self.tries) == 1:
                self.kept = self.times(min(FINER * self.count, max(nl.MOST_RESULTS, self.count)))
                self.run(job._input + "B", job.message, self._write)
                return True
            job._input, self.kept, reached = max(self.tries, key=lambda row: row[2])
            if not reached:
                raise SimulationError(self.no_start())
        self.reached = min(reached, self.end)
        job._background_call(self._read, "results")
        job.message = tr("Reading the results")
        return True

    def _blocks(self, path, times):
        """The tables of the solver's result file; times: gets the time of each."""
        return sio.read_fields(path, self.TABLES, self.job._cancelled_check, times)

    def _moments(self, stamps):
        """[(index into `stamps`, time)] of the solver's result sets that are kept."""
        moments = nl.kept_moments(stamps, self.kept, self.reached)
        if len(self.kept) > len(self.shown):
            # (the times asked for, and the last one it came to)
            asked = [t for _k, t in moments if any(abs(t - s) < 1e-9 * self.end for s in self.shown)]
            moments = [(k, t) for k, t in moments if t in asked or t == moments[-1][1]]
        return moments

    def _more(self, row, tables, at):
        """(background) what else a study keeps of a moment. at: {node: its row}."""

    def _read(self):
        import numpy as np

        job, plain = self.job, self.job._plain
        times = []
        blocks = self._blocks(self.base(job._input + ".frd"), times)
        found = {}  # time -> {name: (ids, values)}
        for (name, _step, ids, values), t in zip(blocks, times):
            found.setdefault(t, {}).setdefault(name, (ids, values))
        stamps = sorted(found)
        used = set()
        for nodes in plain.volumes.values():
            used.update(nodes)
        self.fields, self.node_ids = [], []
        whole = max(map(len, found.values()), default=0)
        for k, t in self._moments(stamps):
            tables = found[stamps[k]]
            if "DISP" not in tables or "STRESS" not in tables:
                continue
            if self.stopped and len(tables) < whole:
                continue  # (it was stopped while it wrote this one)
            ids, values = tables["DISP"]
            keep = [i for i, n in enumerate(ids) if n in used]
            if not self.node_ids:
                self.node_ids = [ids[i] for i in keep]
            at = {n: i for i, n in enumerate(self.node_ids)}
            row = {"seconds": t, "displacement": values[keep][:, :3]}
            for name, key, width in (("STRESS", "stress", 6), ("TOSTRAIN", "strain", 6), ("PE", "plastic", 1)):
                table = np.zeros((len(self.node_ids), width))
                if name in tables:
                    n_ids, n_values = tables[name]
                    where = [(at[n], i) for i, n in enumerate(n_ids) if n in at]
                    if where:
                        to, frm = zip(*where)
                        table[list(to)] = n_values[list(frm)][:, :width]
                row[key] = table
            if not np.isfinite(row["displacement"]).all():
                continue
            row["forces"] = tables.get("FORC")
            row["contact"] = tables.get("CONTACT")
            self._more(row, tables, at)
            self.fields.append(row)
        if not self.fields:
            wrong = SimulationError(self.no_start())
            wrong.whole = True
            raise wrong
        self._leave_out_crushed()
        self._leave_out_inside()
        self.pin_forces = {
            name: list(rows)
            for name, rows in nl.reactions_over(self.text()).items()
        }
        self._applied()
        self._slid()
        self._turned()
        self._went_past()
        self.ready = True

    def no_start(self):
        """What is said when there is not one moment of results."""
        return NO_START

    def _turned(self):
        """A note for every curved face held along the directions of the start that turned away from them."""
        import numpy as np

        for label, nodes in self.bent.items():
            rows = [k for k, n in enumerate(self.node_ids) if n in nodes]
            start = np.array([self.job._plain.nodes[self.node_ids[k]] for k in rows], dtype=float)
            most = max(nl.turned_by(start, start + f["displacement"][rows]) for f in self.fields)
            if most > TURNED_FAR:
                self.note(TURNED % (label, core.fmt(round(most))))

    def _leave_out_crushed(self):
        """The moments from the first one on where an element lost its volume are no results."""
        import numpy as np

        plain = self.job._plain
        at = {n: i for i, n in enumerate(self.node_ids)}
        xyz = np.array([plain.nodes[n] for n in self.node_ids], dtype=float)
        rows = [[at.get(n, -1) for n in nodes[:4]] for nodes in plain.volumes.values()]
        elements = np.array([r for r in rows if min(r) >= 0], dtype=int).reshape(-1, 4)
        if not len(elements):
            return
        for k, row in enumerate(self.fields):
            left = float(nl.volumes_left(xyz, row["displacement"], elements).min())
            if left >= nl.LEAST_VOLUME:
                continue
            log(
                "simulation: at %.4g a mesh element has %.3g of its volume: left out from there"
                % (row["seconds"], left)
            )
            if not k:
                wrong = SimulationError(nl.CRUSHED_AT_ONCE)
                wrong.whole = True
                raise wrong
            self.crushed = True
            self.fields = self.fields[:k]
            self.reached = self.fields[-1]["seconds"]
            return

    def _applied(self):
        """[(curve, {node: force})] of the loads that act right at held nodes, and at those a held middle
        carries: the solver's force there is the reaction plus those."""
        with open(self.base(self.job._input + ".inp"), encoding="utf-8", errors="replace") as f:
            text = f.read()
        wanted = set(self.held).union(*self.carried.values())
        self.at_held = [
            (points, core.inp_loads_at(text, wanted, name))
            for name, points in nl.amplitudes(text).items()
        ]

    def _applied_to(self, nodes, t):
        """The sum of the loads that act right at these nodes at a time."""
        total = [0.0, 0.0, 0.0]
        for points, table in self.at_held:
            share = nl.share_at(points, t)
            for node in table.keys() & nodes if share else ():
                for k in range(3):
                    total[k] += share * table[node][k]
        return total

    def _reactions(self, row):
        """{constraint label: {"x", "y", "z", "total"}} at a moment."""
        t = row["seconds"]
        out = {}
        if row["forces"] is not None and self.held:
            ids, values = row["forces"]
            forces = {n: values[i][:3].tolist() for i, n in enumerate(ids) if n in self.held}
            applied = {}
            for points, table in self.at_held:
                share = nl.share_at(points, t)
                for node, force in table.items():
                    acc = applied.setdefault(node, [0.0, 0.0, 0.0])
                    for k in range(3):
                        acc[k] += share * force[k]
            split = core.split_reactions(forces, applied, self.held, self.job._equation_nodes, {})
            for label, (x, y, z) in split.items():
                out[label] = [x, y, z]
        for name, label in self.pins.items():
            near = [f for when, f in self.pin_forces.get(name, ()) if abs(when - t) < 1e-5 * self.end]
            # (loads right on the held piece, a bearing load in a pin's bore: the solver's force has them)
            there = self._applied_to(self.carried.get(name) or (), t) if near else None
            for k in range(3) if near else ():
                # (a rigid body can be held by one constraint in X and moved by another in Z)
                whose = label if isinstance(label, str) else label[k]
                if whose:
                    out.setdefault(whose, [0.0, 0.0, 0.0])[k] += near[0][k] - there[k]
        return {
            label: {"x": v[0], "y": v[1], "z": v[2], "total": sum(c * c for c in v) ** 0.5}
            for label, v in out.items()
        }

    def _strengths(self):
        """{basis: strength per node}: as Static Stress' safety factor takes them."""
        import numpy as np

        job, sim = self.job, studies._sim()
        data = sim.study_data(job.study)
        at = {n: k for k, n in enumerate(self.node_ids)}
        out = {b: np.full(len(self.node_ids), np.nan) for b in core.SAFETY_BASES}
        for index, body in enumerate(job._owners, 1):
            basis = sim.body_basis(job.study, body, data)
            _name, props, _source = sim.study_material(job.study, body)
            made = self.behaviours[body.Name]
            strength = core.strength(props, basis)
            if basis == "yield" and made["yield"]:
                strength = made["yield"]
            if strength is None or made["model"] in nl.RUBBER_MODELS:
                continue
            nodes = job._solid_nodes.get(index)
            if nodes is None:
                nodes = self.node_ids if len(job._owners) == 1 else ()
            rows = np.array([at[n] for n in nodes if n in at], dtype=np.int64)
            if rows.size:
                out[basis][rows] = np.fmin(out[basis][rows], strength)
        return out

    def _curves(self):
        """[(rows of a body that yields, its stresses, its plastic strains)]. A node that a body which
        does not yield shares is left out: its stress is the mean of both."""
        import numpy as np

        at, out, owned = {n: k for k, n in enumerate(self.node_ids)}, [], []
        plain = np.zeros(len(self.node_ids), dtype=bool)
        for index, body in enumerate(self.job._owners, 1):
            nodes = self.job._solid_nodes.get(index)
            if nodes is None:
                nodes = self.node_ids if len(self.job._owners) == 1 else ()
            rows = np.array([at[n] for n in nodes if n in at], dtype=np.int64)
            curve = self.behaviours[body.Name].get("curve")
            if curve:
                owned.append((rows, curve))
            else:
                plain[rows] = True
        for rows, curve in owned:
            out.append((rows[~plain[rows]], [s for s, _p in curve], [p for _s, p in curve]))
        return out

    def _within(self, row):
        """The stress of a moment, on the curve of the material where that yields."""
        import numpy as np

        limit = np.full(len(self.node_ids), np.nan)
        for rows, stresses, strains in self._yielding:
            # (where two bodies that yield share a node: the stronger one's)
            limit[rows] = np.fmax(limit[rows], np.interp(row["plastic"][rows, 0], strains, stresses))
        return nl.within_curve(row["stress"], limit)

    def columns_of(self, row, strengths):
        """({result property: values}, {result key: values}) of a moment."""
        import numpy as np

        sim = studies._sim()
        s, e, d = self._within(row), row["strain"], row["displacement"]
        # (the file has XX YY ZZ XY YZ ZX; FreeCAD's objects XX YY ZZ XY XZ YZ)
        order = [0, 1, 2, 3, 5, 4]
        s, e = s[:, order], e[:, order]
        vm, big, _mid, small, _shear = sio._of_stress(s)
        safety = np.fmin(
            sim._safety_array(vm, strengths["yield"], core.SAFETY_CAP),
            sim._safety_array(np.maximum(big, -small), strengths["ultimate"], core.SAFETY_CAP),
        )
        lengths = np.sqrt((d * d).sum(axis=1))
        plastic = np.maximum(row["plastic"][:, 0], 0.0)
        strain = sio.equivalent_strain(e)
        # (the strain's components are left out: a moment is a result set of its own, and there are many)
        props = {"vonMises": vm, "PrincipalMax": big, "PrincipalMin": small, "UserDefined": safety}
        props.update({"Peeq": plastic, sim.STRAIN_PROP: strain})
        for k, name in enumerate(("XX", "YY", "ZZ", "XY", "XZ", "YZ")):
            props["NodeStress" + name] = s[:, k]
        keys = {
            "safety": safety,
            "von_mises": vm,
            "principal_1": big,
            "principal_3": small,
            "sxx": s[:, 0],
            "syy": s[:, 1],
            "szz": s[:, 2],
            "sxy": s[:, 3],
            "syz": s[:, 5],
            "szx": s[:, 4],
            "displacement": lengths,
            "dx": d[:, 0],
            "dy": d[:, 1],
            "dz": d[:, 2],
            "strain": strain,
            "plastic_strain": plastic,
        }
        if self._touches:
            pressure = np.zeros(len(self.node_ids))
            if row["contact"] is not None:
                at = self._at
                ids, values = row["contact"]
                for i, n in enumerate(ids):
                    if n in at and values.shape[1] >= 4:
                        pressure[at[n]] = max(values[i][3], 0.0)
                pressure = touch.pressure(self._points + row["displacement"], pressure, self._meet)
            props[sim.CONTACT_PRESSURE_PROP] = keys["contact_pressure"] = pressure
        return props, keys

    def sides_that_meet(self):
        """[(element faces of one side, of the other)] of the contacts that can carry a pressure."""
        return self.meet

    def _face_rows(self, faces):
        """The rows (in node_ids) of the nodes of element faces [(volume, CalculiX face number)]."""
        out = []
        for volume, number in faces:
            nodes = self.job._plain.volumes[volume]
            turns = sio.CCX_TET_FACES[number - 1]
            if len(nodes) == 10:
                turns = turns + sio._TET10_MIDS[number - 1]
            if all(nodes[k] in self._at for k in turns):
                out.append([self._at[nodes[k]] for k in turns])
        return out

    def unbent(self):
        """The names of the bodies that do not bend."""
        return ()

    def _at_start(self, start):
        """What else the start has (its field, before any load)."""

    def _whole(self, load):
        """What else the summary says of the whole solve."""

    def gather(self):
        import numpy as np

        job, sim = self.job, studies._sim()
        case = job._cases[job._case_index]
        self._at = {n: k for k, n in enumerate(self.node_ids)}
        self._touches = any(r["contact"] is not None for r in self.fields)
        if self._touches:
            self._points = np.array([job._plain.nodes[n] for n in self.node_ids], dtype=float)
            self._meet = [tuple(self._face_rows(s) for s in sides) for sides in self.sides_that_meet()]
        strengths = self._strengths()
        self._yielding = self._curves()
        count = len(self.node_ids)
        start = {"seconds": 0.0, "forces": None, "contact": None, "displacement": np.zeros((count, 3))}
        start.update(stress=np.zeros((count, 6)), strain=np.zeros((count, 6)), plastic=np.zeros((count, 1)))
        self._at_start(start)
        fields = [start] + self.fields
        self.fields = None
        full = max(abs(m) for _t, m in self.curve) or 1.0
        rows, sets, by_case, spans = [], [], {}, {}
        for k, field in enumerate(fields):
            t = field["seconds"]
            share = nl.share_at(self.curve, t)
            row = {
                "number": k,
                "seconds": t,
                "share": share,
                "falling": bool(k) and nl.falls(self.curve, fields[k - 1]["seconds"], t),
                "off": bool(k and self._all_off(t, full)),
            }
            row["label"] = nl.moment_label(self.kind, row)
            props, keys = self.columns_of(field, strengths)
            stats = self.stats_of(keys)
            row.update(
                displacement=stats["displacement"]["max"],
                von_mises=stats["von_mises"]["max"],
                plastic=stats["plastic_strain"]["max"],
                safety=(stats.get("safety") or {}).get("min"),
            )
            if "velocity" in stats:
                row["velocity"] = stats["velocity"]["max"]
            for key, st in stats.items():
                low, high = spans.get(key, (st["min"], st["max"]))
                spans[key] = (min(low, st["min"]), max(high, st["max"]))
            reactions = self._reactions(field) if k else {}
            row["reactions"] = {label: [v["x"], v["y"], v["z"]] for label, v in reactions.items()}
            key = rules.moment_id(k, case)
            sets.append(
                {
                    "case": key,
                    "label": row["label"],
                    "vectors": field["displacement"],
                    "columns": props,
                }
            )
            by_case[key] = {
                "moment": k,
                "stats": stats,
                "bodies": self.body_rows(lambda at, keys=keys: self._body_row(at, keys)),
                "reactions": reactions,
            }
            rows.append(row)
            yield
        for key, body_rows in ((i, by_case[i]["bodies"]) for i in by_case):
            for body in body_rows.values():
                made = self.behaviours.get(body["name"]) or {}
                body["model"], body["yield"] = made.get("model"), made.get("yield")
                if not made.get("yield"):  # (a node it shares with a body that yields has that one's)
                    body["plastic_max"] = 0.0
        first = next((r["seconds"] for r in rows if (r["plastic"] or 0.0) > nl.PERMANENT), None)
        load = {
            "moments": rows,
            "spans": {key: list(span) for key, span in spans.items()},
            "stepped": self.kind,
            "reached": self.reached if self.reached < self.end * (1 - 1e-6) else self.end,
            "end": self.end,
            "yields_at": first,
            # (a rigid body has no stress: with a steel floor alone a rubber part would "not yield")
            "can_yield": any(b["yield"] for n, b in self.behaviours.items() if n not in self.unbent()),
            "contact": self._touches,
            "tries": len(self.tries),
            "crushed": self.crushed and not self.went_in,
            "went_in": list(self.went_in or ()),
            "stopped": self.stopped,
            "strayed": [list(row) for row in self.strayed],
            "safety_basis": sim.study_basis(job.study),
        }
        self._whole(load)
        ids = list(by_case)
        self.part = {
            "sets": sets,
            "by_case": by_case,
            "labels": {i: row["label"] for i, row in zip(ids, rows)},
            "shown": ids[-1],
            "load": load,
            "judged": None,
            "said": tjoin(" ", nl.sentences(self.kind, load)),
        }

    def _all_off(self, t, full):
        """Whether no load pushes any more at a time."""
        curves = [self.curve] + [p for _n, p in self.curves.values()]
        return all(abs(nl.share_at(p, t)) <= 1e-9 * full for p in curves)

    @staticmethod
    def _body_row(at, keys):
        import numpy as np

        safety = keys["safety"][at]
        safety = safety[~np.isnan(safety)]
        return {
            "von_mises_max": float(np.nanmax(keys["von_mises"][at])),
            "displacement_max": float(keys["displacement"][at].max()),
            "plastic_max": float(keys["plastic_strain"][at].max()),
            "safety_min": float(safety.min()) if safety.size else None,
        }


def checks(study, case):
    """[(level, sentence)] of what a study that follows large movements cannot take."""
    from . import simulation_lattice as lattices
    from . import simulation_print as printing

    sim = studies._sim()
    out = []
    opts = sim.settings(study)
    own = opts["load_curve"] == "table" and not motion.moving(studies.kind_of(study))
    wrong = nl.curve_problem(opts["load_table"], end_of(study)) if own else ""
    if wrong:
        out.append(("error", wrong))
    printed = {b.Name for b in printing.printed_bodies(study)}
    for body in sim.chosen_bodies(study):
        if lattices.key(body) is not None:
            out.append(("error", tr("{body} has a lattice inside: this study cannot follow one.", body=body.Label)))
        if body.Name in printed:
            out.append(("error", PRINTED % body.Label))
        name, props, _source = sim.study_material(study, body)
        wrong = nl.material_problem(name, props, choice_of(study, body))
        if wrong:
            out.append(("error", wrong))
    for item in sim.items(study, case=case):
        info = sim.item_data(item)
        if not item.Suppressed and info["kind"] in LEFT_OUT:
            title = core.kind_info(info["category"], info["kind"])["title"]
            out.append(("error", tfmt("{item}: {problem}", item=item.Label, problem=TURNS_WRONG % title)))
    if not motion.moving(studies.kind_of(study)):
        linear = sim.settings(study)["mesh"]["order"] != "parabolic"
        for row in meeting.round_plan(study):
            names, size, own = (row["a"].Label, row["b"].Label), row["size"], row["own"]
            most = row["face"].Surface.Radius
            if linear:
                out.append(("warning", meets.STRAIGHT % names))
            elif own is None and row["many"]:
                out.append(("warning", meets.MANY % (names + (core.fmt(size, 3),))))
            elif own is None and row["work"] > meets.LONG_ROUND:
                out.append(("warning", meets.LONG % (names + (core.fmt(size, 3), meets.how_long(row["work"])))))
            elif own is not None and own > most / meets.OWN_COARSE:
                sizes = core.fmt(own, 3), core.fmt(most / meets.ROUND_PARTS, 3)
                out.append(("warning", meets.OWN % (names + sizes)))
    return out
