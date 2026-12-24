# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a Quasi-Static Event Simulation is solved: with a stiff contact first, then with shorter steps, and
with a softer contact when that finds no balance either.

A stiff contact is right for blocks that are pressed together. A thin arm that touches one is thrown aside by
it and the solver never finds back. The rules and what was measured: simulation_contact_core.py."""

import math

from . import log
from . import simulation_contact_core as contact
from . import simulation_core as core
from . import simulation_motion
from . import simulation_nonlinear as steps
from . import simulation_nonlinear_core as nl


class Quasi(simulation_motion.Moving):
    """The moments of parts that move and meet, without their speed. self.tries: [[input name, the times it
    keeps, how far it came]], one for each stiffness of the contact."""

    def _fresh(self):
        super()._fresh()
        self.softness, self.shorter = contact.TRIES[0]
        self.soft = {}  # input name -> the softness of its contact

    # -- the inputs
    def _write(self, path):
        super()._write(path)
        if self.softness != 1.0:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(contact.softer(text, self.softness))

    def step(self, inner, plastic, touching):
        most = None
        if self.touching:
            gaps = [b - a for a, b in zip([0.0] + self.kept, self.kept) if b > a]
            most = contact.longest(self._speed(), min(map(max, self.touch_sizes)))
            most = min(max(gaps), most) if most else None
        return nl.static_step(self.kept, True, inner, self.shorter, most, plastic=plastic, contact=touching)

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
        super().watch()
        if self.tries:
            head = self.job.message.split(" (second try")[0]
            how = "shorter steps" if self.shorter else "a softer contact"
            self.job.message = head + " (try %d, with %s)" % (len(self.tries) + 1, how)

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
        return len(contact.TRIES) if self.touching else 2

    def _next(self):
        """Solve again, with shorter steps or a softer contact; False when nothing is left to try."""
        if len(self.tries) >= self._most():
            return False
        self.softness, self.shorter = contact.TRIES[len(self.tries)]
        many = min(steps.FINER * self.count, max(nl.MOST_RESULTS, self.count))
        self.kept = self.times(many) if self.shorter else self.shown
        name = self.first_input + "BCDEF"[len(self.tries) - 1]
        self.soft[name] = self.softness
        log(
            "simulation: once more, %s, contact %.4g of the usual stiffness"
            % ("shorter steps" if self.shorter else "steps as before", self.softness)
        )
        self.run(name, "Step by step, once more", self._write)
        return True

    def solved(self):
        job = self.job
        reached, _count = self._sta()
        reached = min(reached, self.end)
        if reached < self.end * (1 - 1e-6) and not reached and not self.tries and not nl.gave_up(job._output):
            return self.failed()  # (it never came to solving)
        if not self.tries:
            self.first_input = job._input
            self.soft[job._input] = 1.0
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
        self.job.message = "Reading the results"
        return True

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
