# SPDX-License-Identifier: LGPL-2.1-or-later
"""Quasi-Static Event Simulation: the static solve, and when that finds no balance (a hook that jumps over
its catch has none for a moment) or gives a force that cannot be, the same movement from the start with
the parts' own mass, so slowly that the mass hardly matters.

The rules, what the ballast is and what was measured: simulation_contact_core.py."""

import os

from . import log
from . import simulation_contact_core as slow
from . import simulation_core as core
from . import simulation_io as sio
from . import simulation_motion
from . import simulation_nonlinear as steps
from . import simulation_nonlinear_core as nl
from . import simulation_studies as studies

STATIC, SWINGS, SLOW = "static", "swings", "slow"
BENDS = "SFBENDS"  # the elements of the parts that bend


class Quasi(simulation_motion.Moving):
    """The moments of parts that move and meet, without their speed."""

    def _fresh(self):
        super()._fresh()
        self.phase = STATIC
        self.period = None
        self.first_input = None  # of the static solve that was the last
        self.static = set()  # the inputs of the static solves
        self.even = None  # slow.even_steps()'s for the solve that runs
        self.alone = None  # the moments of a static solve with a force that cannot be
        self.wrong = None  # slow.judge()'s of the slow solve
        self.slopes = []
        self.lively = None  # the most kinetic energy, as a share of the strain energy

    # -- is the mesh fine enough
    def _contact_cards(self, cards):
        super()._contact_cards(cards)
        self.slopes = []
        try:
            for _label, a, b in self.contacts:
                for mine, other in ((a, b), (b, a)):
                    if mine not in self.rigid:
                        self.slopes += self._slopes(mine, other)
        except (KeyError, IndexError, ValueError) as exc:  # (only a note depends on it)
            log("simulation: could not look at the slopes of the parts: %s" % exc)

    def _slopes(self, mine, other):
        """[(label, its nodes, length along the way, size of its elements)] of a body's flat faces that
        stand at an angle to the way the other body comes."""
        import numpy as np

        ways = self._ways(mine), self._ways(other)
        if None in ways:
            return []
        far = [
            max(ways[0][k][1], -ways[0][k][0]) + max(ways[1][k][1], -ways[1][k][0])
            for k in range(3)
        ]
        far = np.array(far)
        if not far.any() or np.count_nonzero(far > 0.05 * far.max()) > 1:
            return []  # (one straight way only: along two axes at once it is not known which way)
        axis = int(far.argmax())
        plain, out = self.job._plain, []
        low, high = (np.sin(np.radians(a)) for a in slow.SLOPES)
        for index, solids in studies._sim()._face_solids(self.job._model_shape).items():
            if len(solids) != 1 or self.job._owners[solids[0] - 1].Name != mine:
                continue
            group = plain.groups["Face"].get(index)
            faces = sio.element_faces(plain, list(group[0])) if group else []
            if not faces:
                continue
            corners = [
                [plain.nodes[plain.volumes[v][k]] for k in sio.CCX_TET_FACES[n - 1]]
                for v, n in faces
            ]
            corners = np.array(corners, dtype=float)
            cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
            area = np.linalg.norm(cross, axis=1)
            normal = np.abs(cross / area[:, None])
            if np.ptp(normal, axis=0).max() > 0.01:
                continue  # (a round face)
            if not low < normal[0][axis] < high:
                continue
            along = corners[:, :, axis]
            size = 1.52 * float(
                np.sqrt(np.median(area) / 2.0)
            )  # (the side of a triangle of that area)
            label = next(o.Label for o in self.job._owners if o.Name == mine)
            out.append((label, set(group[1]), float(along.max() - along.min()), size))
        return out

    def gather(self):
        pressed = set()
        for row in self.fields:
            if row["contact"] is not None:
                ids, values = row["contact"]
                pressed.update(n for n, v in zip(ids, values) if len(v) >= 4 and v[3] > 0)
        touched = [row[:1] + row[2:] for row in self.slopes if len(row[1] & pressed) > 2]
        for label, count, size in slow.coarse(touched):
            self.note(slow.COARSE % (nl.fmt(count), label, "%s mm" % nl.fmt(slow.two_digits(size))))
        yield from super().gather()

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
            return super().step(inner, plastic, contact)
        equal, between = self.even if self.even else (None, 0)
        out = slow.slow_step(self.end, self.pace, nl.PATIENT, equal) + inner
        out += "*EL PRINT,ELSET=%s,%s,TOTALS=ONLY\nELSE,ELKE\n" % (BENDS, nl.OUTPUT)
        out += nl.results_asked(plastic, contact)
        return out.replace(nl.OUTPUT, "FREQUENCY=%d" % between) if equal else out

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
        if self.phase == STATIC:
            # (both static tries first, as they always were: a block that starts to slide needs shorter
            # increments than a hook that will never get over its catch, so the first try tells nothing)
            if not short or not self.tries or not self.touching:
                return super().solved()
            self._say_why(reached)
            self.tries.append((self.job._input, self.kept, reached))
            self._ask_swings("found no balance at %.4g of %.4g" % (reached, self.end))
            return True
        if short:
            self._say_why(reached)
            self.tries.append((self.job._input, self.kept, reached))
            if self.even:
                log("simulation: once more, with steps as the solver likes them")
                self.even = None
                self.run(self.first_input + "T", "Slowly, with the parts' mass", self._write)
                return True
            best = max(self.tries, key=lambda row: row[2])
            if not best[2]:
                raise core.SimulationError(steps.NO_START)
            if best[0] in self.static:  # (a static solve came further)
                self.phase, self.pace = STATIC, 1.0
            self.job._input, self.kept, reached = best
        return self._take(reached)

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
        self.static = {name for name, _kept, _reached in self.tries}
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
        self.even = slow.even_steps(self.kept)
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
        if self.phase == STATIC and self.touching:
            self.wrong = slow.judge((), (), self._forces())
            peaks = self.wrong["peaks"]
            if peaks and not self.tries:
                self.alone = ", ".join("%.4g" % self.fields[k]["seconds"] for k in peaks)
                self.ready = False  # (goes_on)
        if self.phase == SLOW:
            moments = [field["seconds"] * self.pace for field in self.fields]
            kinetic, strain = slow.at_moments(slow.energies(self.text(), BENDS), moments)
            self.wrong = slow.judge(kinetic, strain, self._forces())
            self.lively = max(kinetic + [0.0]) / max(strain + [1e-30])

    def _whole(self, load):
        super()._whole(load)
        if self.phase == SLOW:
            load["slow"] = {"period": self.period, "lively": self.lively}
            self.note(slow.NOTE)
        # (moment 0 is the start)
        labels = [row["label"].lower() for row in load["moments"][1:]]
        for key, text in slow.WRONG.items():
            at = [labels[k] for k in (self.wrong or {}).get(key, ()) if k < len(labels)]
            if at:
                self.note(text % ", ".join(at[:5] + ["..."] * (len(at) > 5)))
