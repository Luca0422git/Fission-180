# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quasi-Static Event Simulation: the static solve, and when that finds no balance (a hook that jumps over
its catch has none for a moment) or gives a force that cannot be, the same movement from the start with
the parts' own mass, so slowly that the mass hardly matters.

The rules, what the ballast is and what was measured: simulation_contact_core.py."""

import os

from . import log
from . import simulation_contact_core as slow
from . import simulation_core as core
from . import simulation_motion
from . import simulation_nonlinear as steps
from . import simulation_nonlinear_core as nl

STATIC, SWINGS, SLOW = "static", "swings", "slow"
BENDS = "SFBENDS"  # the elements of the parts that bend


class Quasi(simulation_motion.Moving):
    """The moments of parts that move and meet, without their speed."""

    def _fresh(self):
        super()._fresh()
        self.phase = STATIC
        self.period = None
        self.first_input = None
        self.alone = None  # the moments of a static solve with a force that cannot be
        self.wrong = None  # slow.judge()'s of the slow solve
        self.lively = None  # the most kinetic energy, as a share of the strain energy

    # -- the inputs
    def _write(self, path):
        if self.phase != SWINGS:
            return super()._write(path)
        # (without the contacts: parts that touch would hold each other and swing too fast)
        plain, faces, gravity, extra = self._given
        text = "\n".join(self.contact_lines)
        self._given = (
            plain,
            faces,
            gravity,
            dict(extra, model=extra["model"].replace(text, "** (contacts)")),
        )
        try:
            super()._write(path)
        finally:
            self._given = plain, faces, gravity, extra

    def _steps(self, f, faces, gravity, extra):
        if self.phase == SWINGS:
            rows = []
            for node, row in sorted((extra.get("spc") or {}).items()):
                rows += ["%d,%d,%d" % (node, dof + 1, dof + 1) for dof in sorted(row)]
            inner = (["*BOUNDARY"] + rows if rows else []) + slow.still(self.inside)
            f.write(slow.frequency_step("".join(line + "\n" for line in inner)))
            return
        if self.phase == SLOW:
            f.write("\n".join(self._ballast()) + "\n")
        super()._steps(f, faces, gravity, extra)

    def _bending(self):
        """[(Young's modulus, density, body, its elements)] of the parts that bend."""
        out = []
        groups = self.job._plain.groups.get("Solid") or {}
        for index, body in enumerate(self.job._owners, 1):
            if body.Name in self.rigid or index not in groups:
                continue
            own = [v for v in groups[index][0] if v in self.job._plain.volumes]
            for row, _text in self.materials:
                if row[4] is None or set(row[4]) & set(own):
                    out.append((row[1], row[3], body, own))
                    break
        return out

    def _ballast(self):
        import numpy as np

        plain = self.job._plain
        xyz = np.array(list(plain.nodes.values()), dtype=float)
        box = tuple(xyz.min(axis=0)) + tuple(xyz.max(axis=0))
        parts, elements = [], []
        for youngs, _density, _body, own in self._bending():
            corners = np.array([[plain.nodes[n] for n in plain.volumes[v][:4]] for v in own])
            edges = corners[:, 1:] - corners[:, :1]
            parts.append((youngs, float(np.abs(np.linalg.det(edges)).sum() / 6.0)))
            elements += own
        node = max(max(plain.nodes) + 1, self.next or 0)
        lines = ["*ELSET,ELSET=%s" % BENDS]
        for k in range(0, len(elements), 16):
            lines.append(",".join(str(v) for v in elements[k : k + 16]))
        return lines + slow.ballast_cards(
            node, max(plain.volumes) + 1, box, slow.ballast_energy(parts)
        )

    def step(self, inner, plastic, contact):
        if self.phase != SLOW:
            least = slow.LEAST_STATIC / self.end if self.touching else nl.SMALLEST
            return nl.static_step(
                self.kept, True, inner, False, plastic=plastic, contact=contact, least=least
            )
        out = slow.slow_step(self.end, self.pace, nl.PATIENT) + inner
        out += "*EL PRINT,ELSET=%s,%s,TOTALS=ONLY\nELSE,ELKE\n" % (BENDS, nl.OUTPUT)
        return out + nl.results_asked(plastic, contact)

    def watch(self):
        super().watch()
        if self.phase == SLOW and self.job.message.startswith("Step by step"):
            self.job.message = (
                "Slowly, with the parts' mass: "
                + self.job.message.split(": ", 1)[1].split(" (second")[0]
            )

    # -- from one solve to the next
    def solved(self):
        if self.phase == SWINGS:
            return self._start_slow()
        reached, _count = self._sta()
        short = reached < self.end * (1 - 1e-6)
        if self.phase == SLOW:
            if short:
                self._say_why(reached)
                self.tries.append((self.job._input, self.kept, reached))
                best = max(self.tries, key=lambda row: row[2])
                if not best[2]:
                    raise core.SimulationError(steps.NO_START)
                if best[0] == self.first_input:  # (the static solve came further)
                    self.phase, self.pace = STATIC, 1.0
                self.job._input, self.kept, reached = best
            return self._take(reached)
        if not short or not self.touching or (not reached and not nl.gave_up(self.job._output)):
            return super().solved()
        self._say_why(reached)
        self.tries.append((self.job._input, self.kept, reached))
        self._ask_swings("found no balance at %.4g of %.4g" % (reached, self.end))
        return True

    def _take(self, reached):
        self.reached = min(reached, self.end)
        self.job._background_call(self._read, "results")
        self.job.message = "Reading the results"
        return True

    def _say_why(self, reached):
        try:
            with open(
                self.base(self.job._input + ".cvg"), encoding="utf-8", errors="replace"
            ) as handle:
                why = slow.WHY[slow.why(handle.read())]
        except OSError:
            why = ""
        log("simulation: %s stopped at %.4g of %.4g. %s" % (self.phase, reached, self.end, why))

    def _ask_swings(self, why):
        log("simulation: the static solve %s: once more, slowly, with the parts' mass" % why)
        self.first_input = self.job._input
        self.phase = SWINGS
        self.run(self.first_input + "F", "Looking how the parts swing", self._write)

    def _start_slow(self):
        path = self.base(self.job._input + ".dat")
        text = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        self.period = slow.slowest(text)
        if not self.period:  # (a part that something else than its supports holds)
            self.period = max(self._guess(*row) for row in self._bending())
        self.phase, self.pace = SLOW, slow.stretch(self.period)
        log("simulation: slowest swing %.4g s, %.4g s for each step" % (self.period, self.pace))
        self.kept = self.shown
        self.run(self.first_input + "S", "Slowly, with the parts' mass", self._write)
        return True

    def _guess(self, youngs, density, body, _own):
        box = body.Shape.BoundBox
        sides = sorted((box.XLength, box.YLength, box.ZLength))
        return slow.beam_period(youngs, density, sides[2], sides[0])

    def goes_on(self):
        """The static solve came to its end, but has a force that stands alone (_read): the slow way."""
        if self.alone is None:
            return super().goes_on()
        self.tries.append((self.job._input, self.kept, self.reached))
        why, self.alone = "has a force that stands alone at %s" % self.alone, None
        self._ask_swings(why)
        return True

    def _forces(self):
        """[[N at each moment]] of every constraint."""
        rows = [self._reactions(field) for field in self.fields]
        labels = sorted({label for row in rows for label in row})
        return [[(row.get(label) or {}).get("total", 0.0) for row in rows] for label in labels]

    def _read(self):
        super()._read()
        if self.phase == STATIC and self.touching and not self.tries:
            peaks = slow.judge((), (), self._forces())["peaks"]
            if peaks:
                self.alone = ", ".join("%.4g" % self.fields[k]["seconds"] for k in peaks)
                self.ready = False  # (goes_on)
        if self.phase == SLOW:
            kinetic, strain = slow.energies(self.text(), BENDS)
            self.wrong = slow.judge(kinetic, strain, self._forces())
            self.lively = max(kinetic + [0.0]) / max(strain + [1e-30])

    def _whole(self, load):
        super()._whole(load)
        if self.phase != SLOW:
            return
        load["slow"] = {"period": self.period, "lively": self.lively}
        self.note(slow.NOTE)
        label = lambda k: load["moments"][k + 1][
            "label"
        ].lower()  # noqa: E731 (moment 0 is the start)
        last = len(load["moments"]) - 1
        for key in ("quick", "peaks"):
            at = [label(k) for k in self.wrong[key] if k < last]
            if at:
                self.note(slow.WRONG[key] % ", ".join(at[:5] + ["..."] * (len(at) > 5)))
