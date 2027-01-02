# SPDX-License-Identifier: LGPL-2.1-or-later
"""Event Simulation in a solve: parts with mass and speed, followed moment by moment.

Built on simulation_motion.Moving (bodies that keep faces of their own, contacts, rigid bodies, driven
movements). What is new here:
- the step is a dynamic one: CalculiX's implicit way or its explicit one (simulation_event_core.plan says
  which, and how long its steps are); when the implicit one loses its balance it is tried again with
  shorter steps, then the explicit way;
- the speeds bodies start with, damping;
- every moment has the speed and the acceleration of each place; the forces on what holds the parts and
  the energies are kept over the whole event, finer than the moments.

The rules are simulation_event_core.py's; spec: docs/fission180/dev/briefs/track-h.md (H3); what CalculiX
does with each card: docs/fission180/dev/research/calculix-dynamics.md."""

import io
import os
import re
import time

from . import bodies, log, mass_exact, shape_box, shape_id
from . import simulation_core as core
from . import simulation_event_core as event
from . import simulation_io as sio
from . import simulation_meeting_core as meets
from . import simulation_motion as moving
from . import simulation_motion_core as motion
from . import simulation_nonlinear as steps
from . import simulation_nonlinear_core as nl
from . import simulation_studies as studies
from .i18n import tjoin, tr

SimulationError = core.SimulationError

NO_NODES = tr("%s found no mesh of the body it is on: make the mesh finer.")
TAIL = 6000  # bytes at the end of the solver's output file, looked at for how far it is


class Event(moving.Moving):
    """The moments of a short event."""

    TABLES = steps.Steps.TABLES + ("VELO",)

    def _fresh(self):
        super()._fresh()
        self.probing = False  # only the first few steps, to see how long the solver makes them
        self.real = None  # that length, s
        self.touching_spot = None  # _spot()'s
        self.begun, self.step_cost = 0.0, 0.0  # when the solver's input was written; s a step took in the probe
        self.paced, self.since = None, 0.0  # the input that is solved, and since when
        self.other = 0.0  # s the next way would take, should the first one stop
        self.rough = None  # _rough()'s
        self.forced = None  # the way that is left after the other one stopped
        self.plan = None  # how it is followed (simulation_event_core.plan)
        self.speeds = {}  # node -> (vx, vy, vz) at the start
        self.spin = 0.0  # the fastest turning, rad/s
        self.hit = 0.0  # s: how long the shortest hit of these parts lasts
        self.first = None  # s: when the first one comes, if that is known
        self.dense = False  # the moments are written often while it lasts
        self.loaded = False  # something pushes on a body or moves it (besides a speed at the start)
        self.watched = {}  # node set whose force is written -> label

    # -- the input
    def forces(self, item, model, mesh, subs):
        kind = studies._sim().item_data(item)["kind"]
        if core.kind_info("load", kind).get("family") == motion.START:
            return {}  # (_start_speeds)
        return super().forces(item, model, mesh, subs)

    def cards(self, cards):
        super().cards(cards)
        self._start_speeds(cards)
        if self.touching:
            self.hit = _shortest_hit(self.job.study)
            self.first = first_touch(self.job.study, self.job._cases[self.job._case_index])
        self.watched = {name: label for name, label in (cards.get("reactions") or {}).items()}
        for name in self.watched:
            cards["print"] += ["*NODE PRINT,NSET=%s,%s,TOTALS=ONLY" % (name, nl.OUTPUT), "RF"]
        # (CalculiX says the energies while it runs only when one of them is asked for)
        cards["print"] += ["*EL PRINT,ELSET=Eall,%s,TOTALS=ONLY" % nl.OUTPUT, "ELSE,ELKE"]
        # (a starting speed has a group too, without a force)
        forces = any(table for _name, _points, table in self.groups)
        self.loaded = forces or bool(self.moved)
        self.pushed = forces or bool(cards.get("spc")) or bool(self.inside)

    def _start_speeds(self, cards):
        """The speeds the bodies start with: of the items, and of the rigid bodies that are driven (one
        that is told to go 1 m/s goes that fast from the start, so that it does not shake)."""
        sim, job = studies._sim(), self.job
        plain, rows = job._plain, []
        for item in sim.items(job.study, "load", job._cases[job._case_index]):
            data = sim.item_data(item)
            if item.Suppressed or data["kind"] not in ("linear_velocity", "angular_velocity"):
                continue
            opts = core.options("load", data["kind"], data["options"])
            for name in self._bodies_of(item):
                nodes = self.nodes_by_body.get(name)
                if not nodes:
                    raise SimulationError(NO_NODES % item.Label)
                middle, turn = getattr(self, "middles", {}).get(name, (None, None))
                if data["kind"] == "linear_velocity":
                    vector = tuple(float(c) for c in opts["vector"])
                    rows.append((name, "linear", vector, nodes, middle, turn))
                    continue
                axis = core.unit_vector(opts["axis"])
                speed = float(opts["velocity"])
                point = tuple(float(c) for c in opts["point"] or self.middle_of(name))
                rows.append((name, "angular", (speed, axis, point), nodes, middle, turn))
                self.spin = max(self.spin, abs(speed))
        points = plain.nodes
        speeds = event.start_speeds([(k, v, nodes) for _b, k, v, nodes, _m, _t in rows], points)
        for name, kind, value, _nodes, middle, turn in rows:
            if middle is None:
                continue
            place = {middle: self.middle_of(name)}
            for node, v in event.start_speeds([(kind, value, [middle])], place).items():
                was = speeds.get(node, (0.0, 0.0, 0.0))
                speeds[node] = tuple(a + b for a, b in zip(was, v))
            if kind == "angular":
                was = speeds.get(turn, (0.0, 0.0, 0.0))
                speeds[turn] = tuple(a + value[0] * c for a, c in zip(was, value[1]))
        for name, row in self.whole.items():  # (driven in all its directions: its nodes go along)
            middle, turn = getattr(self, "middles", {}).get(name, (None, None))
            own, spin = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
            for k, (label, value) in ((k, v) for k, v in row.items() if k != "point"):
                points_ = self.curve_of(label)[1]
                at = value * (points_[1][1] - points_[0][1]) / (points_[1][0] - points_[0][0])
                (own if k < 3 else spin)[k % 3] = at if value else 0.0
            if middle is None:
                speeds.update({n: tuple(own) for n in self.nodes_by_body[name]})
                continue
            speeds[middle] = tuple(own)
            speeds[turn] = tuple(spin)
            self.spin = max(self.spin, max(abs(c) for c in spin))
        self.speeds = speeds
        if speeds:
            cards["model"] += event.speed_cards(speeds)

    def _made(self, way=None):
        """How this event is followed."""
        import numpy as np

        job, plain = self.job, self.job._plain
        model = job._model_shape
        young = {}
        for row, _text in self.materials:
            for index, body in enumerate(job._owners, 1):
                groups = plain.groups.get("Solid") or {}
                own = groups.get(index, ((),))[0]
                if row[4] is None or set(row[4]) & set(own):
                    young[index] = row
        parts = []
        for index, solid in enumerate(model.Solids, 1):
            body = job._owners[index - 1]
            if body.Name in self.rigid or index not in young:
                continue
            _name, e, nu, density, _elements = young[index]
            ids = (plain.groups.get("Solid") or {}).get(index)
            ids = list(ids[0]) if ids else list(plain.volumes)
            corners = np.array([[plain.nodes[n] for n in plain.volumes[v][:4]] for v in ids])
            box = solid.BoundBox
            parts.append(
                (
                    max(box.XLength, box.YLength, box.ZLength),
                    event.wave_speed(e, density),
                    event.least_height(corners),
                    event.wave_speed(e, density, nu),
                )
            )
        calm = self.calm = not self.touching and not self.pushed
        return event.plan(
            self.end,
            self.count,
            parts,
            len(plain.volumes),
            plain.node_count,
            self.touching,
            calm=calm,
            spin=self.spin,
            way=way or self.forced or self.opts.get("event_way"),
            driven=any(v for row in self.whole.values() for k, (_l, v) in row.items() if k != "point")
            or bool(self.moved),
            real=self.real,
        )

    def write(self, path, plain, materials, faces, gravity, extra):
        self.loaded = self.loaded or any(rows for _label, _value, rows in faces)
        self.pushed = self.pushed or any(rows for _label, _value, rows in faces)
        self.plan = self._made()
        self.probing = self.plan["way"] == event.EXPLICIT
        self.other = 0.0
        if self.touching and not self.probing:
            other = self._made(event.EXPLICIT)
            self.other = other["seconds"] if event.worth_it(other, self.plan) else 4 * self.plan["seconds"]
        self._damp()
        self.shown = self.times(self.count)
        self.kept = self._finer(self.shown)
        self._given = (plain, faces, gravity, extra)
        self._write(path)

    def _damp(self):
        o = self.opts
        self.damping, said = event.damping_cards(
            o["rayleigh"], o["rayleigh_alpha"], o["rayleigh_beta"], self.plan["way"]
        )
        self.note(said)

    def _write(self, path):
        self.begun = time.time()
        plain, given = self.materials, self._given
        self.materials = [(row, text + self.damping) for row, text in plain]
        extra = given[3]
        lines = event.sticking(extra["model"].split("\n"), self.plan["way"])
        self._given = given[:3] + (dict(extra, model="\n".join(lines)),)
        try:
            super()._write(path)
        finally:
            self.materials, self._given = plain, given

    def _finer(self, times):
        """`times` with moments between them, for the curves."""
        if self.calm:
            return times  # (nothing pushes on anything)
        parts = event.finer(self.count, self.job._plain.node_count)
        out = [times[0]]
        for a, b in zip(times, times[1:]):
            out += [a + (b - a) * k / parts for k in range(1, parts)] + [b]
        return out

    def step(self, inner, plastic, contact):
        output = nl.OUTPUT
        self.plan = event.rounded(self.plan, len(self.kept) - 1)
        self.dense = False
        if self.plan["way"] == event.EXPLICIT and not self.probing:
            rows = event.windows(
                self.end, len(self.kept) - 1, self.count, self.plan["step"], self.hit, self.first
            )
            if len(rows) > 1 or rows[0][1] < self.plan["steps"] // (len(self.kept) - 1):
                self.dense = True
                out = []
                for length, every in rows:
                    output = "FREQUENCY=%d" % every
                    own = inner.replace(nl.OUTPUT, output)
                    out.append(event.dynamic_step(self.plan, length, own, output, plastic, contact))
                return "".join(out)
        if self._counted():
            # (the explicit way does not keep to *TIME POINTS, even steps may not have them)
            every = max(1, self.plan["steps"] // (len(self.kept) - 1))
            output = "FREQUENCY=%d" % (event.PROBE_WRITES if self.probing else every)
            inner = inner.replace(nl.OUTPUT, output)
        most = {"most": event.PROBE} if self.probing else {}
        return event.dynamic_step(self.plan, self.end, inner, output, plastic, contact, **most)

    def _steps(self, f, *args):
        """(the curves go by the time of the event, however many of the solver's steps it has)"""
        text = io.StringIO()
        super()._steps(text, *args)
        f.write(re.sub(r"(?m)^(\*AMPLITUDE,NAME=[^,\n]+)$", r"\1,TIME=TOTAL TIME", text.getvalue()))

    def _counted(self):
        """The results are written every so many steps, not at given times."""
        return self.plan["way"] == event.EXPLICIT or bool(self.plan.get("even"))

    # -- while it solves
    def _sta(self):
        if self.plan is None or self.plan["way"] != event.EXPLICIT:
            return super()._sta()
        try:
            with open(self.base(self.job._input + ".dat"), "rb") as handle:
                handle.seek(0, os.SEEK_END)
                handle.seek(max(0, handle.tell() - TAIL))
                found = re.findall(rb"time\s+([0-9.E+-]+)\s", handle.read())
            return (float(found[-1]), int(self.plan["steps"] * float(found[-1]) / self.end)) if found else (0.0, 0)
        except (OSError, ValueError):
            return 0.0, 0

    def watch(self):
        # (not Steps.watch: with mass and speed no part "flies off" for want of a balance)
        now = time.time()
        if self.plan is None or now - self._looked < steps.WATCH_SECONDS:
            return
        self._looked = now
        if self.paced != self.job._input:
            self.paced, self.since = self.job._input, now
        reached, _count = self._sta()
        self.job.message = event.progress_text(
            self.plan, self.probing, reached / self.end, len(self.tries), now - self.since, self.step_cost,
            0.0 if self.tries else self.other,
        )  # fmt: skip

    # -- the results
    def _probed(self):
        """The first steps are done: the whole event now, the way that is quicker with steps that long."""
        times = [t for rows in nl.reactions_over(self.text()).values() for t, _f in rows]
        times = times or [float(t) for t in re.findall(r"energy.*time\s+([0-9.E+-]+)", self.text())]
        self.probing = False
        self.real = event.real_step(sorted(set(times)))
        soft = [n for n, made in self.behaviours.items() if made["model"] in nl.RUBBER_MODELS and n not in self.rigid]
        elements = sum(
            len(((self.job._plain.groups.get("Solid") or {}).get(k) or (self.job._plain.volumes,))[0])
            for k, body in enumerate(self.job._owners, 1)
            if body.Name in soft
        )
        self.step_cost = event.step_cost(time.time() - self.begun, elements)
        self.plan = self._made()
        self._damp()
        self.run(self.job._input + "A", self.job.message, self._write)
        return True

    def solved(self):
        job = self.job
        out = job._output or ""
        if self.probing:
            return self._probed()
        reached, count = self._sta()
        if self.plan["way"] == event.EXPLICIT and "Job finished" in out:
            reached = self.end
        if reached < self.end * (1 - 1e-6):
            if not reached and not self.tries and not nl.gave_up(out) and not count:
                if self.plan["way"] != event.EXPLICIT and not self.plan.get("even"):
                    return self.failed()  # (it never came to solving)
            self.tries.append((job._input, self.kept, reached, self.plan, out))
            other = self._made(event.EXPLICIT) if self.plan["way"] != event.EXPLICIT else None
            if other is not None and event.worth_it(other, self.plan):
                self.forced, self.probing = event.EXPLICIT, True
            else:
                other = event.shorter(self.plan, len(self.tries))
            if other is not None:
                self.plan = other
                self._damp()
                self.run(job._input + "B", job.message, self._write)
                return True
            job._input, self.kept, reached, self.plan, out = max(self.tries, key=lambda row: row[2])
            if not reached:
                raise SimulationError(self.no_start())
        self.reached = min(reached, self.end)
        self.told = out
        job._background_call(self._read, "results")
        job.message = tr("Reading the results")
        return True

    def no_start(self):
        study = self.job.study
        rows = studies._sim().overlaps(study) if len(studies._sim().study_bodies(study)) > 1 else ()
        return event.no_start([(a.Label, b.Label) for a, b, _volume in rows])

    def _blocks(self, path, times):
        """Only the moments kept, and the speeds right before and after each."""
        stamps = sio.frd_times(path)
        if self._counted():
            shown = self.shown
            if self.dense:  # (so that the stress of the hit is among the results)
                forces = nl.reactions_over(self.text())
                own = max(forces.values(), key=lambda f: event.peak(f)[0], default=[])
                shown = sorted(set(shown) | set(event.in_hit(own)))
            self._chosen = event.nearest(stamps, shown, self.end, self.reached)
        else:
            self._chosen = [(k, t) for k, t in super()._moments(stamps)]
        whole = {stamps[k] for k, _t in self._chosen}
        beside = {stamps[k + d] for k, _t in self._chosen for d in (-1, 1) if 0 <= k + d < len(stamps)}
        beside = {t for t in beside if event.balanced(t, self.reached)}
        self.stamps, self.velocities = stamps, {}

        def wanted(name, t):
            return t in whole or (name == "VELO" and t in beside)

        blocks = sio.read_fields(path, self.TABLES, self.job._cancelled_check, times, wanted)
        for (name, _step, ids, values), t in zip(blocks, times):
            if name == "VELO":
                self.velocities[stamps.index(t)] = (ids, values[:, :3])
        return blocks

    def _moments(self, stamps):
        """(the tables read hold neighbours of the moments too: their places in that list)"""
        at = {t: k for k, t in enumerate(stamps)}
        return [(at[self.stamps[k]], t) for k, t in self._chosen if self.stamps[k] in at]

    def _more(self, row, tables, at):
        import numpy as np

        count = len(self.node_ids)
        near = [i for i, (_k, t) in enumerate(self._chosen) if t == row["seconds"]]
        k = self._chosen[near[0]][0]
        made, times = {}, {}
        for j in (k - 1, k, k + 1):
            if j not in self.velocities and not (j == -1 and k == 0):
                continue
            table = np.zeros((count, 3))
            if j == -1:  # (the start)
                for n, v in self.speeds.items():
                    if n in at:
                        table[at[n]] = v
                made[j], times[j] = table, 0.0
                continue
            ids, values = self.velocities[j]
            where = [(at[n], i) for i, n in enumerate(ids) if n in at]
            to, frm = zip(*where)
            table[list(to)] = values[list(frm)]
            made[j], times[j] = table, self.stamps[j]
        row["velocity"] = made.get(k, np.zeros((count, 3)))
        row["acceleration"] = event.acceleration(times, made, k) if k in made else row["velocity"] * 0

    def _at_start(self, start):
        import numpy as np

        table = np.zeros((len(self.node_ids), 3))
        for n, v in self.speeds.items():
            if n in self._at:
                table[self._at[n]] = v
        start["velocity"] = table
        first = self.fields[0]
        start["acceleration"] = (first["velocity"] - table) / first["seconds"]

    def columns_of(self, row, strengths):
        import numpy as np

        sim = studies._sim()
        props, keys = super().columns_of(row, strengths)
        for key in ("velocity", "acceleration"):
            size = np.sqrt((row[key] ** 2).sum(axis=1))
            props[sim.EVENT_PROPS[key]] = keys[key] = size
        return props, keys

    def _kinetic(self):
        """([(time, mJ)], mJ at the start) with the mass where the explicit way has it, or None."""
        import numpy as np

        plain = self.job._plain
        index = {n: i for i, n in enumerate(plain.nodes)}
        points = np.array([plain.nodes[n] for n in plain.nodes], float)
        dense = {}
        for row, _text in self.materials:
            for v in plain.volumes if row[4] is None else row[4]:
                dense[v] = row[3] * 1e-12
        mass = np.zeros(len(points))
        for size in {len(nodes) for nodes in plain.volumes.values()}:
            if size not in event.NODE_SHARES:
                return None
            own = [v for v, nodes in plain.volumes.items() if len(nodes) == size]
            if any(v not in dense for v in own):
                return None
            table = [[index[n] for n in plain.volumes[v]] for v in own]
            mass += event.node_masses(points, table, [dense[v] for v in own])

        def energy(ids, speeds):
            where = [(index[n], i) for i, n in enumerate(ids) if n in index]
            to, frm = (list(x) for x in zip(*where))
            return float(0.5 * (mass[to] * (np.asarray(speeds)[frm] ** 2).sum(axis=1)).sum())

        start = energy(list(self.speeds), list(self.speeds.values())) if self.speeds else 0.0
        return [(self.stamps[k], energy(*v)) for k, v in self.velocities.items()], start

    def _read(self):
        super()._read()
        try:  # (now: the moments are not kept)
            self.touching_spot = self._spot()
        except Exception as exc:  # (a hint: the results do not depend on it)
            log("simulation: how wide the touching spot is was not found: %s" % exc)
        try:
            self.rough = self._rough()
        except Exception as exc:
            log("simulation: whether rough parts slid was not found: %s" % exc)

    def _rough(self):
        """{"bodies", "friction"} of the roughest contact that slid, or None (only the explicit way needs it)."""
        if self.plan["way"] != event.EXPLICIT:
            return None
        plain, worst = self.job._plain, None
        much = {frozenset((a.Name, b.Name)): o["friction"] for a, b, o in moving.pairs(self.job.study)}
        for (label, a, b), sides in zip(self.contacts, self.meet):
            friction = much.get(frozenset((a, b)), 0.0)
            if friction < event.ROUGH or (worst and friction <= worst["friction"]):
                continue
            own = {plain.volumes[v][c] for s in sides for v, f in s for c in sio.CCX_TET_FACES[f - 1]}
            rows = []
            for row in self.fields:
                if row["contact"] is None or row["contact"][1].shape[1] < 6:
                    continue
                rows.append([tuple(v[3:6]) for n, v in zip(*row["contact"]) if n in own and v[3] > 0])
            if event.slid(rows, friction):
                worst = {"bodies": label, "friction": friction}
        return worst

    def _spot(self):
        """The round contact with the fewest elements across it when it presses hardest: {"bodies", "across",
        "size"}, or None."""
        import numpy as np

        job, plain, least = self.job, self.job._plain, None
        index = {n: i for i, n in enumerate(self.node_ids)}
        round_, flat, groups = set(), set(), plain.groups.get("Face") or {}
        for k, face in enumerate(job._model_shape.Faces, 1):
            if k in groups:
                elements, nodes = groups[k][:2]
                kind = flat if face.Surface.TypeId == "Part::GeomPlane" else round_
                kind.update(nodes or [n for e in elements or () for n in plain.element_nodes(e)])
        for (label, a, b), sides in zip(self.contacts, self.meet):
            faces = [[plain.volumes[v][c] for c in sio.CCX_TET_FACES[f - 1][:3]] for s in sides for v, f in s]
            own = {n for face in faces for n in face}
            best, top = [], 0.0
            for row in self.fields:
                if row["contact"] is None or row["contact"][1].shape[1] < 4:
                    continue
                press = {n: v[3] for n, v in zip(*row["contact"]) if n in own and n in index and v[3] > 0}
                if sum(press.values()) > top:
                    top, most = sum(press.values()), max(press.values())
                    best = [n for n, p in press.items() if p > 0.01 * most]
            if not best or not round_ & set(best):
                continue
            # (a cylinder that lands on its end presses with the rim too, but not on its round face)
            mine = [set(best) & set(self.nodes_by_body.get(name) or ()) for name in (a, b)]
            if not any(len(own & round_ - flat) >= max(1, len(own & flat - round_)) for own in mine):
                continue
            there = [face for face in faces if set(face) & set(best) & round_]
            points = np.array([[plain.nodes[n] for n in face] for face in there], float)
            size = float(np.median(np.linalg.norm(points - np.roll(points, 1, axis=1), axis=2)))
            width, across = event.spot([plain.nodes[n] for n in best], size)
            if least is None or across < least["across"]:
                least = {"bodies": label, "across": across, "size": event.finer_spot(width, size)}
        return least

    def _missed(self, met):
        out = super()._missed(met)
        rows = [r for r in event.energies(self.told) if event.balanced(r["seconds"], self.reached)] if out else []
        if max([abs(r["contact"]) for r in rows] or [0.0]) > meets.SPENT:
            return None  # (a touch between two of the moments kept: something was pressed there)
        if out and out["why"] == meets.NEVER and not self.loaded and event.bent(rows):
            out = dict(out, why=meets.BETWEEN)
        if not out and self.calm and len({b.Name for b in self.job._owners}) == 1:
            return {"why": meets.ALONE, "bodies": [[self.job._owners[0].Label]]}
        return out

    def _whole(self, load):
        super()._whole(load)
        rows = [r for r in event.energies(self.told) if event.balanced(r["seconds"], self.reached)]
        if self.plan["way"] == event.EXPLICIT:
            found = self._kinetic()
            if found:
                rows = event.lumped(rows, found[0], found[1], 0.6 * self.plan["step"]) or rows
        share, at = event.losing(rows)
        load["energy"] = {
            "rows": event.thinned(rows),
            "drift": share,
            "at": at,
            "rubs": event.rubbing(rows),
        }
        load["forces"], load["hits"], best = {}, {}, None
        floors = {i.Label for i in self.rigid_items if studies._sim().item_data(i)["kind"] == "fixed"}
        for name, label in {**self.watched, **self.pins}.items():
            own = self.pin_forces.get(name) or []
            if not own:
                continue
            label = label if isinstance(label, str) else next((x for x in label if x), "")
            if not label:
                continue
            load["forces"][label] = [[t] + list(f) for t, f in event.thinned(own)]
            if label in floors and self.touching:
                found = event.hit([[t] + list(f) for t, f in own])
                if found:
                    load["hits"][label] = found
            size, when = event.peak(own)
            if best is None or size > best["force"]:
                best = {"label": label, "force": size, "seconds": when}
        load["peak"] = best
        load["hardly"] = None
        if best and best["label"] in floors and self.touching:
            own = [f for f in self.pin_forces.values() if f and event.peak(f)[0] == best["force"]]
            if own and event.caught(own[0]) < event.HARDLY:
                load["hardly"] = best["label"]
        load["spot"] = self.touching_spot
        load["rough"] = self.rough
        load["coarse"] = self.plan["coarse"]
        load["way"] = self.plan["way"]
        load["time_step"] = self.plan["step"]


# -- Drop Test -------------------------------------------------------------------------------------
DROP = "drop"  # in the study's data: {"height", "floor", "own", "items": [names]}


def drop_of(study):
    """What the last Drop Test of this study made ({} when there was none)."""
    return dict(studies._sim().study_data(study).get(DROP) or {})


def drop_test(study, height, floor=None):
    """Set the study up as a fall from `height` mm: only the hit is followed, never the fall. Every body
    of the study starts with the speed sqrt(2 g height) in the direction of gravity, just above a rigid
    floor that is held; gravity is on. floor: a body to use as the floor (None: a plate is made under the
    lowest point). One undo step; done again, it replaces what it made before. Returns the floor."""
    sim = studies._sim()
    data = sim.study_data(study)
    if data["type"] != motion.EVENT:
        raise SimulationError(motion.FOR_EVENT % tr("Drop Test"))
    wrong = event.drop_problem(height)
    if wrong:
        raise SimulationError(wrong)
    doc, before = study.Document, drop_of(study)
    old = doc.getObject(before.get("floor") or "")
    falling = [b for b in sim.chosen_bodies(study) if b is not floor and b is not old]
    if not falling:
        raise SimulationError(event.DROP_NOTHING)
    if floor is not None:  # (before anything is made: a design without undo keeps what was)
        level, wrong = _drop_misses(study, float(height), floor, falling, before)
        if level == "error":
            raise SimulationError(wrong)
    own = not doc.HasPendingTransaction  # (inside a command: its undo step)
    if own:
        doc.openTransaction("Drop Test")  # no-tr
    try:
        found = _drop(study, float(height), floor, falling, before, old)
    except Exception:
        if own:
            doc.abortTransaction()
        raise
    if own:
        doc.commitTransaction()
    return found


def _drop(study, height, floor, falling, before, old):
    sim = studies._sim()
    doc = study.Document
    for name in before.get("items") or ():
        item = doc.getObject(name)
        if item is not None:
            sim.delete_item(item)
    gravity = dict(sim.settings(study)["gravity"])
    down = core.unit_vector(gravity["direction"])
    speed = motion.drop(height, float(gravity["g"]))
    made = False
    if floor is None:
        plate = event.floor_under(
            [_extent(b, down) for b in falling], speed * moving.end_of(study)
        )
        made = True
        floor = old if old is not None and before.get("own") else None
        floor = _plate(doc, plate, down, floor)
    elif old is not None and before.get("own"):
        _forget(study, old)
    chosen = list(getattr(study, "SimBodies", []) or [])
    if chosen and floor not in chosen:
        study.SimBodies = chosen + [floor]
    rigid = [doc.getObject(n) for n in moving.rigid_names(study)]
    if floor not in rigid:
        moving.set_rigid(study, [b for b in rigid if b is not None] + [floor])
    hold = sim.add_item(study, "constraint", "fixed", [(floor, _under(floor, down))], {})
    fall = sim.add_item(
        study,
        "load",
        "linear_velocity",
        [(b, "") for b in falling],
        {"vector": [speed * c for c in down]},
    )
    sim.set_settings(study, {"gravity": {"on": True}})
    data = sim.study_data(study)
    data[DROP] = {
        "height": height,
        "floor": floor.Name,
        "own": made,
        "items": [hold.Name, fall.Name],
    }
    sim._save(study, sim.STUDY_PROP, data)
    return floor


def _under(floor, down):
    """The name of a floor's face to hold: the one furthest down (a rigid body is held as a whole)."""
    faces = bodies.global_shape(floor).Faces
    far = [sum(f.CenterOfMass[k] * down[k] for k in range(3)) for f in faces]
    return "Face%d" % (1 + far.index(max(far)))


def _turned(down):
    """The rotation that turns -Z into `down`."""
    import FreeCAD as App

    return App.Rotation(App.Vector(0, 0, -1), App.Vector(*down))


def _extent(body, down):
    """A body's box (x0, y0, z0, x1, y1, z1) where `down` is -Z."""
    import FreeCAD as App

    shape = bodies.global_shape(body).copy()
    shape.Placement = App.Placement(App.Vector(), _turned(down).inverted()).multiply(shape.Placement)
    box = shape.optimalBoundingBox(False, False)
    return (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)


def _plate(doc, plate, down, body):
    """The floor: a Box in a body of its own, or the one of before moved there."""
    import FreeCAD as App

    from . import components

    (x, y, z), (length, width, thick) = plate
    box = None
    if body is not None:
        box = next((o for o in body.Group if o.TypeId == "PartDesign::AdditiveBox"), None)
    if box is None:
        body = components.new_body_in(doc, None, "Floor")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = length, width, thick
    turn = _turned(down)
    box.Placement = App.Placement(turn.multVec(App.Vector(x, y, z)), turn)
    doc.recompute()
    return body


def _forget(study, body):
    """The plate an earlier Drop Test made leaves the study (the body stays in the design)."""
    sim = studies._sim()
    chosen = list(getattr(study, "SimBodies", []) or [])
    if not chosen:
        chosen = sim.design_bodies(study.Document)
    study.SimBodies = [b for b in chosen if b is not body]
    doc = study.Document
    rigid = [doc.getObject(n) for n in moving.rigid_names(study)]
    moving.set_rigid(study, [b for b in rigid if b is not None and b is not body])


# -- whether anything is hit at all ------------------------------------------------------------------
NEAR = 0.01  # mm: that close is a touch
TOUCH = 1e-5  # mm: closer than that is a touch when the time of it counts
MOST_FACES = 4000  # faces of one side x faces of the other: more takes too long before a solve
MOST_TIME = 2.0  # s for looking
_WAYS = {}  # (document, study) -> (what it was worked out for, no_hit()'s answer)


def _meetings(study, case):
    """[(way, way, [(body, body)])]: which of _ways() can meet; None when a body's way is not known."""
    ways = _ways(study, case)
    if ways is None:
        return None
    rigid = set(moving.rigid_names(study))
    apart = {(a.Name, b.Name) for a, b, opts in moving.pairs(study) if opts["type"] != "separation"}
    rows = []
    for k, one in enumerate(ways):
        for other in ways[k + 1 :]:
            met = [
                (a, b)
                for a in one["bodies"]
                for b in other["bodies"]
                if not {(a.Name, b.Name), (b.Name, a.Name)} & apart
                and not {a.Name, b.Name} <= rigid
            ]
            if met:
                rows.append((one, other, met))
    return rows


def no_hit(study, case):
    """("error" or "warning", sentence) when the bodies cannot come together in this event, ("", "") when they
    can or when it cannot be told: something pushes or drives a body that is free, the shapes are too many.
    """
    rows = _meetings(study, case)
    if not rows:
        return "", ""
    rigid, end = set(moving.rigid_names(study)), moving.end_of(study)
    ways = [w for one, other, _met in rows for w in (one, other)]
    key = (
        end,
        tuple(sorted(rigid)),
        tuple(
            (
                a.Name,
                b.Name,
                shape_id.of(bodies.global_shape(a, copy=False)),
                shape_id.of(bodies.global_shape(b, copy=False)),
            )
            for _one, _other, met in rows
            for a, b in met
        ),
        tuple((w["speed"], w["pull"], w["turns"]) for w in ways),
    )
    at = (study.Document.Name, study.Name)
    if at in _WAYS and _WAYS[at][0] == key:
        return _WAYS[at][1]
    _WAYS[at] = (key, _no_hit(rows, end, time.monotonic() + MOST_TIME))
    return _WAYS[at][1]


def _shortest_hit(study):
    """event.shortest_hit() of the parts that bend, 0.0 when it is not known."""
    rigid, least = set(moving.rigid_names(study)), 0.0
    for body in studies._sim().study_bodies(study):
        if body.Name in rigid:
            continue
        shape = bodies.global_shape(body, copy=False)
        box = shape_box.exact(shape)
        try:
            _name, props, _source = studies._sim().study_material(study, body)
            speed = event.wave_speed(props["youngs_mpa"], props["density"])
            size = min(box.XLength, box.YLength, box.ZLength)
            hit = event.shortest_hit(mass_exact.volume(shape), mass_exact.area(shape), size, speed)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
        least = min(least or hit, hit)
    return least


def first_touch(study, case):
    """When the first of the bodies meet (s), None when it cannot be told."""
    rows = _meetings(study, case)
    until, first = time.monotonic() + MOST_TIME, None
    for one, other, met in rows or ():
        found = meets.meeting_time(_gap(met, until), *_against(one, other), event.LONGEST, TOUCH)
        if found is False or one["turns"] or other["turns"]:
            return None
        if found is not None and (first is None or found < first):
            first = found
    return first


def _against(one, other):
    """How `one` moves as `other` sees it: its speed at the start and what pulls it."""
    return (
        [a - b for a, b in zip(one["speed"], other["speed"])],
        [a - b for a, b in zip(one["pull"], other["pull"])],
    )


def _drop_misses(study, height, floor, falling, before):
    """no_hit() of a Drop Test on a floor of the person's own, before it is set up."""
    sim = studies._sim()
    case = sim.active_case(study)
    ways = _ways(study, case, set(before.get("items") or ()))
    if ways is None:
        return "", ""
    gravity = sim.case_gravity(study, case)
    down, g = core.unit_vector(gravity["direction"]), float(gravity["g"])
    names, rest = {b.Name for b in falling}, (0.0, 0.0, 0.0)
    if any(w["held"] and names & {b.Name for b in w["bodies"]} for w in ways):
        return "", ""  # (something else holds a part: the checks before the solve see to it)
    speed, rows = motion.drop(height, g), []
    for w in ways:
        own = [b for b in w["bodies"] if b.Name in names]
        if own:
            one = dict(
                w,
                bodies=own,
                speed=[v + speed * c for v, c in zip(w["speed"], down)],
                pull=[g * c for c in down],
            )
            met = [(b, floor) for b in own]
            rows.append(
                (
                    one,
                    {"bodies": [floor], "speed": rest, "pull": rest, "turns": False, "held": True},
                    met,
                )
            )
    return _no_hit(rows, moving.end_of(study), time.monotonic() + MOST_TIME) if rows else ("", "")


def _no_hit(rows, end, until):
    late = None
    for one, other, met in rows:
        speed, pull = _against(one, other)
        found = meets.meeting_time(_gap(met, until), speed, pull, event.LONGEST, NEAR)
        if found is False:
            return "", ""
        if found is not None and found <= end:
            return _flies_long(one, other, found, end, [v + g * found for v, g in zip(speed, pull)])
        if found is not None and (late is None or found < late[0]):
            late = (found, one, other)
    turns = any(w["turns"] for row in rows for w in row[:2])
    one, other = late[1:] if late else rows[0][:2]
    if one["held"]:
        one, other = other, one
    names = [", ".join(b.Label for b in w["bodies"]) for w in (one, other)]
    if late:
        text = event.TOO_LATE % (*names, event.time_text(late[0]), event.time_text(end))
    else:
        text = event.NEVER_THERE % tuple(names)
    return ("warning", tjoin(" ", [text, event.PERHAPS])) if turns else ("error", text)


def _flies_long(one, other, found, end, speed):
    """("warning", sentence) when bodies that meet after `found` s, `speed` fast, fly too long before it."""
    if one["held"]:
        one, other = other, one
    boxes = [shape_box.exact(bodies.global_shape(b, copy=False)) for b in one["bodies"]]
    size = min(min(b.XLength, b.YLength, b.ZLength) for b in boxes)
    if not event.flies_long(found, end, sum(c * c for c in speed) ** 0.5, size):
        return "", ""
    names = [", ".join(b.Label for b in w["bodies"]) for w in (one, other)]
    return "warning", event.FLIES_LONG % (names[0], event.time_text(found), names[1])


def _gap(met, until):
    """apart(way) for simulation_meeting_core.meeting_time: how far the nearest two of the pairs `met` are from
    each other when the first of each has gone `way`: by their boxes, and by their shapes where those meet.
    """
    import FreeCAD as App

    shapes = {b.Name: bodies.global_shape(b, copy=False) for pair in met for b in pair}
    boxes = {}
    for name, shape in shapes.items():
        box = shape_box.plain(shape)  # (never too small, as that of the drawn part is)
        boxes[name] = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)

    def apart(way):
        least = None
        for a, b in met:
            gap = meets.boxes_apart(boxes[a.Name], boxes[b.Name], way)
            if gap <= NEAR:
                one, other = shapes[a.Name], shapes[b.Name]
                if len(one.Faces) * len(other.Faces) > MOST_FACES or time.monotonic() > until:
                    return None
                one = one.copy(False)
                one.translate(App.Vector(*way))
                gap = one.distToShape(other)[0]
            least = gap if least is None else min(least, gap)
        return least

    return apart


def _ways(study, case, without=()):
    """[{"bodies", "speed", "pull", "turns", "held"}]: the bodies that go the same way until they hit
    something; None when a body goes a way that is not known beforehand. without: names of items to
    leave out."""
    sim = studies._sim()
    found = sim.study_bodies(study)
    held, pushed, turning = set(), set(), set()
    speeds = {b.Name: [0.0, 0.0, 0.0] for b in found}
    for item in sim.items(study, case=case):
        data = sim.item_data(item)
        if (
            item.Suppressed
            or item.Name in without
            or data["category"] not in ("constraint", "load")
        ):
            continue
        opts = core.options(data["category"], data["kind"], data["options"])
        names = set()
        for obj, _sub in sim._picks(item.References):
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            if body is not None:
                names.add(body.Name)
        if data["kind"] == "fixed" and all(opts.get(a) for a in "xyz"):
            held |= names
        elif data["kind"] == "prescribed_translation" and all(opts.get(a) == 0 for a in "xyz"):
            held |= names
        elif data["kind"] == "linear_velocity":
            for name in names & set(speeds):
                speeds[name] = [a + float(b) for a, b in zip(speeds[name], opts["vector"])]
        elif data["kind"] == "angular_velocity":
            turning |= names
        elif names:
            pushed |= names
        else:
            return None  # (it acts on everything)
    glued = [(a.Name, b.Name) for a, b, opts in moving.pairs(study) if opts["type"] == "bonded"]
    gravity = sim.case_gravity(study, case)
    pull = (0.0, 0.0, 0.0)
    if gravity["on"] and gravity["g"]:
        pull = tuple(float(gravity["g"]) * c for c in core.unit_vector(gravity["direction"]))
    by_name, out = {b.Name: b for b in found}, {}
    for group in meets.groups([b.Name for b in found], glued):
        still = bool(held & set(group))
        if not still and pushed & set(group):
            return None
        ways = {tuple(speeds[n]) for n in group}
        if not still and len(ways) > 1:
            return None
        turns = not still and bool(turning & set(group))
        key = ("held",) if still else (ways.pop(), turns)
        row = out.setdefault(key, {
            "bodies": [], "held": still, "turns": turns,
            "speed": (0.0, 0.0, 0.0) if still else key[0], "pull": (0.0, 0.0, 0.0) if still else pull,
        })  # fmt: skip
        row["bodies"] += [by_name[n] for n in group]
    return list(out.values())


def _spins_too_fast(study, item, opts):
    """[("error", sentence)] for the bodies whose outermost point goes faster than event.FASTEST."""
    out, axis = [], core.unit_vector(opts["axis"])
    for obj, _sub in studies._sim()._picks(item.References):
        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
        if body is None:
            continue
        shape = bodies.global_shape(body, copy=False)
        box = shape_box.plain(shape)
        at = [float(c) for c in opts["point"] or shape.CenterOfGravity]
        reach = event.reach([(x, y, z) for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax)
                             for z in (box.ZMin, box.ZMax)], at, axis)  # fmt: skip
        if event.speed_problem("", reach * float(opts["velocity"])):  # (a box reaches further than a round part)
            reach = event.reach([tuple(p) for p in shape.tessellate(0.01 * box.DiagonalLength)[0]], at, axis)
            said = event.speed_problem(tr("The outermost point of {body}", body=body.Label), reach * float(opts["velocity"]))
            out += [("error", said)] if said else []
    return out


def _is_rubber(study, body):
    if steps.choice_of(study, body).get("model") in nl.RUBBER_MODELS:
        return True
    try:
        return float(studies._sim().study_material(study, body)[1]["poisson"]) >= event.RUBBER
    except (KeyError, TypeError, ValueError):
        return False


def checks(study, case):
    """[(level, sentence)] of what an Event Simulation lacks, besides what every event study does."""
    sim = studies._sim()
    out, happens = [], bool(sim.settings(study)["gravity"]["on"])
    rigid = set(moving.rigid_names(study))
    for item in sim.items(study, case=case):
        if item.Suppressed:
            continue
        data = sim.item_data(item)
        if data["category"] == "load":
            happens = True
        elif core.kind_info(data["category"], data["kind"]).get("family") == motion.MOTION:
            happens = True
        if data["kind"] == "angular_velocity":
            out += _spins_too_fast(study, item, core.options("load", data["kind"], data["options"]))
        if data["kind"] != "linear_velocity":
            continue
        opts = core.options("load", data["kind"], data["options"])
        speed = sum(float(c) ** 2 for c in opts["vector"]) ** 0.5
        for obj, _sub in sim._picks(item.References):
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            if body is None:
                continue
            _name, props, _source = sim.study_material(study, body)
            try:
                c = event.wave_speed(props["youngs_mpa"], props["density"])
            except (KeyError, TypeError, ValueError, ZeroDivisionError):
                continue
            if speed > event.SHARE_OF_SOUND * c:
                out.append(("warning", event.FAST_SAID % body.Label))
    for a, b, opts in moving.pairs(study):
        if opts["type"] == "separation" and opts["friction"] > event.TOO_ROUGH:
            names = core.both([a.Label, b.Label])
            out.append(("warning", event.TOO_ROUGH_SAID % (names, core.fmt(opts["friction"], 3))))
    if not happens:
        out.append(("error", event.NOTHING_HAPPENS))
        return out
    for body in sim.study_bodies(study):
        if body.Name not in rigid and _is_rubber(study, body):
            out.append(("warning", event.RUBBER_LONG % body.Label))
    level, text = no_hit(study, case)
    if level:
        out.append((level, text))
    elif _meetings(study, case) and first_touch(study, case) is None:
        many = event.FINER * sim.settings(study)["event_intervals"]
        text = event.may_miss(_shortest_hit(study), moving.end_of(study), many)
        out += [("warning", text)] if text else []
    return out
