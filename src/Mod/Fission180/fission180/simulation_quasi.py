# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a Quasi-Static Event Simulation is solved: with a stiff contact first, then with shorter steps, and
with a softer contact when that finds no balance either.

A stiff contact is right for blocks that are pressed together. A thin arm that touches one is thrown aside by
it and the solver never finds back. The rules and what was measured: simulation_contact_core.py."""

import math

from . import log, mass_exact
from . import simulation_bends as bends
from . import simulation_contact_core as contact
from . import simulation_core as core
from . import simulation_meeting_core as meets
from . import simulation_motion
from . import simulation_nonlinear as steps
from . import simulation_nonlinear_core as nl
from .i18n import tr


class Quasi(simulation_motion.Moving):
    """The moments of parts that move and meet, without their speed. self.tries: [[input name, the times it
    keeps, how far it came]], one for each stiffness of the contact."""

    def _fresh(self):
        super()._fresh()
        self.ladder = contact.TRIES
        self.softness, self.shorter = self.ladder[0]
        self.soft = {}  # input name -> the softness of its contact
        self.forces_seen = []  # [(time, forces at the nodes)] between the moments shown too

    # -- the inputs
    def _contact_cards(self, cards):
        super()._contact_cards(cards)
        if self.touching and (self._gives_way(cards) or bends.small(self.job.study)):
            self.ladder = contact.SOFT_TRIES
        self.softness, self.shorter = self.ladder[0]

    def _gives_way(self, cards):
        """Whether a part that touches another is an arm that bends (contact.gives_way)."""
        import numpy as np

        job, plain = self.job, self.job._plain
        axes = {}  # node -> the directions in which it is held
        for node, rows in (cards.get("held") or {}).items():
            axes[node] = {k for _label, way in rows for k in range(3) if abs(way[k]) > 0.1}
        for node, k in self.moved:
            axes.setdefault(node, set()).add(k)
        still = {n for n, held in axes.items() if len(held) > 1} | set(self.stiff)
        for nodes in self.carried.values():
            still |= set(nodes)
        faces = {}  # body name -> the nodes of its faces that can touch
        for (_label, one, other), sides in zip(self.contacts, self.meet[-len(self.contacts) :]):
            for name, side in ((one, sides[0]), (other, sides[1])):
                for volume, number in side:
                    nodes = plain.volumes[volume]
                    corners = (nodes[k] for k in steps.sio.CCX_TET_FACES[number - 1])
                    faces.setdefault(name, set()).update(corners)
        solids = job._model_shape.Solids
        for name, nodes in faces.items():
            own = self.nodes_by_body.get(name) or set()
            held = np.array([plain.nodes[n] for n in own & still], dtype=float).reshape(-1, 3)
            if name in self.rigid or not len(held):
                continue
            far = 0.0
            for n in nodes:
                far = max(far, float(((held - np.array(plain.nodes[n])) ** 2).sum(axis=1).min()) ** 0.5)
            mine = [solids[k - 1] for k, body in enumerate(job._owners, 1) if body.Name == name]
            size = sum(map(mass_exact.volume, mine)), sum(map(mass_exact.area, mine))
            log("simulation: %s can touch %.4g mm from where it is held, 2 V / A %.4g mm"
                % (name, far, 2.0 * size[0] / size[1]))  # fmt: skip
            if contact.gives_way(far, *size):
                return True
        return False

    def _write(self, path):
        if not self.tries:
            self.kept = self._between(self.shown)
        super()._write(path)
        if self.softness != 1.0:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(contact.softer(text, self.softness))

    def step(self, inner, plastic, touching):
        most = self._longest()
        if most:
            most = min(most, max(b - a for a, b in zip([0.0] + self.kept, self.kept) if b > a))
        return nl.static_step(self.kept, True, inner, self.shorter, most, plastic=plastic, contact=touching)

    def _longest(self):
        """The longest increment, None: any."""
        if not self.touching:
            return None
        return contact.longest(self._speed(), min(map(max, self.touch_sizes)))

    def _between(self, times):
        """`times` with moments between them at which the forces are written too (contact.looks)."""
        most = self._longest()
        return (contact.looks(times, most) if most else None) or times

    def _speed(self):
        """The most mm that a Prescribed Translation moves something in a step of the study."""
        ways = {}  # item label -> its way per axis
        for row in self.whole.values():
            for k in range(3):
                if k in row:
                    ways.setdefault(row[k][0], [0.0] * 3)[k] = row[k][1]
        for (node, k), value in self.values.items():
            if value:
                ways.setdefault(self.moved.get((node, k)), [0.0] * 3)[k] = value
        speeds = [
            math.dist(way, (0.0, 0.0, 0.0)) * contact.steepest(list(self.curve_of(label)[1]))
            for label, way in ways.items()
        ]
        return max(speeds + [0.0])

    def watch(self):
        looked = self._looked
        super().watch()
        if not self.tries or self._looked == looked:
            return
        reached, count = self._sta()
        said = {"try": len(self.tries) + 1, "share": nl.share_text(reached / self.end), "count": count}
        if not count:
            self.job.message = (
                tr("Step by step, once more (try {try}, with shorter steps)", **said)
                if self.shorter
                else tr("Step by step, once more (try {try}, with a softer contact)", **said)
            )
        elif self.shorter:
            self.job.message = tr("Step by step: {share} of the way, {count} steps done (try {try}, with shorter steps)", **said)
        else:
            self.job.message = tr("Step by step: {share} of the way, {count} steps done (try {try}, with a softer contact)", **said)

    def stop_early(self):
        if self.stopped:
            return False
        reached, _count = self._sta()
        done = [row[2] for row in self.tries] + [reached]
        self.stopped = max(done) >= min(t for t in self.shown if t > 0) * (1 - 1e-6)
        return self.stopped

    # -- from one solve to the next
    def _most(self):
        """How many tries there are: a softer contact is none where nothing touches."""
        if self.stopped:
            return len(self.tries)
        return len(self.ladder) if self.touching else 2

    def _next(self):
        """Solve again, with shorter steps or a softer contact; False when nothing is left to try."""
        if len(self.tries) >= self._most():
            return False
        self.softness, self.shorter = self.ladder[len(self.tries)]
        many = min(steps.FINER * self.count, max(nl.MOST_RESULTS, self.count))
        self.kept = self._between(self.times(many) if self.shorter else self.shown)
        name = self.first_input + "BCDEF"[len(self.tries) - 1]
        self.soft[name] = self.softness
        log(
            "simulation: once more, %s, contact %.4g of the usual stiffness"
            % ("shorter steps" if self.shorter else "steps as before", self.softness)
        )
        self.run(name, tr("Step by step, once more"), self._write)
        return True

    def solved(self):
        job = self.job
        reached, _count = self._sta()
        if (self.flew or (not reached and self.flies_off())) and not any(row[2] for row in self.tries):
            raise core.SimulationError(steps.THROWN)
        self.flew = False
        reached = min(reached, self.end)
        if reached < self.end * (1 - 1e-6) and not reached and not self.tries and not nl.gave_up(job._output):
            return self.failed()  # (it never came to solving)
        if not self.tries:
            self.first_input = job._input
            self.soft[job._input] = self.softness
        self.tries.append([job._input, self.kept, reached])
        if reached < self.end * (1 - 1e-6):
            log("simulation: no balance found after %.4g of %.4g" % (reached, self.end))
            if self._next():
                return True
        return self._take()

    def _take(self):
        """Read the try that came the farthest."""
        self.job._input, self.kept, self.reached = max(self.tries, key=lambda row: row[2])
        if not self.reached:
            raise core.SimulationError(steps.NO_START)
        self.job._background_call(self._read, "results")
        self.job.message = tr("Reading the results")
        return True

    def _blocks(self, path, times):
        """All tables of the moments shown and of the last one, and the forces of those between."""
        whole = [t for t in self.kept if 0 < t <= self.reached + 1e-6 * self.end][-1:] + self.shown

        def keep(name, now):
            return name == "FORC" or any(abs(now - t) <= 1e-4 * self.end for t in whole)

        blocks = steps.sio.read_fields(path, self.TABLES, self.job._cancelled_check, times, keep)
        self.forces_seen = [(t, b[2:]) for b, t in zip(blocks, times) if b[0] == "FORC"]
        return blocks

    def _look_over(self):
        """The moments shown whose force jumps and comes back: self.strayed [(time, label)]."""
        looked, self.forces_seen, self.strayed = self.forces_seen, [], []
        most = self._longest()
        if not most or max(b - a for a, b in zip([0.0] + self.kept, self.kept)) > most * (1 + 1e-6):
            return
        rows = [(0.0, {})]
        for t in self.kept:
            near = [table for when, table in looked if abs(when - t) <= 1e-4 * self.end]
            if near and 0 < t <= self.reached + 1e-6 * self.end:
                found = self._reactions({"seconds": t, "forces": near[0]})
                rows.append((t, {label: (v["x"], v["y"], v["z"]) for label, v in found.items()}))
        for t, label, share in meets.strays(rows):
            log("simulation: at %.4g the force of %s jumps by %.2g of the largest" % (t, label, share))
            if any(abs(f["seconds"] - t) <= 1e-6 * self.end for f in self.fields):
                self.strayed.append((t, label))

    def _read(self):
        """The moments of a try; when some had to be left out, it is held against the others again."""
        mine = next(row for row in self.tries if row[0] == self.job._input)
        others = [row for row in self.tries if row is not mine]
        left = len(self.tries) < self._most()
        self.crushed, self.went_in = False, None
        try:
            super()._read()
        except core.SimulationError as exc:
            if not getattr(exc, "whole", False) or not (left or any(row[2] for row in others)):
                raise
            log("simulation: %s" % exc)
            mine[2], self.ready = 0.0, False
            return
        mine[2] = min(mine[2], self.reached)
        cut = self.crushed or self.went_in
        self.ready = not (cut and (left or any(row[2] > mine[2] for row in others)))
        if self.ready:
            self._overlap()
            self._look_over()

    def goes_on(self):
        if not self.tries:
            return super().goes_on()
        return self._next() or self._take()

    def _overlap(self):
        """Say so when a softer contact let the parts sink into each other by more than a little."""
        if self.soft.get(self.job._input, 1.0) == 1.0:
            return
        tables = [f["contact"] for f in self.fields if f["contact"] is not None]
        deep = max([-float(values[:, 0].min()) for _ids, values in tables if len(values)] + [0.0])
        way = max(float(abs(f["displacement"]).max()) for f in self.fields)
        log("simulation: the softer contact let the parts overlap by %.3g mm at most" % deep)
        if contact.sank(deep, way, min(map(min, self.touch_sizes))):
            self.note(contact.SANK % core.fmt(deep, 2))
