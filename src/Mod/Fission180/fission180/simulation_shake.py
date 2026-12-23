# SPDX-License-Identifier: LGPL-2.1-or-later
"""How much a part shakes at a frequency: what a Modal Frequencies study solves and works out besides
its modes (simulation_studies.Modal calls it). The rules are in simulation_shake_core.py; spec:
docs/fission180/dev/briefs/track-e2.md, part 3.

The push that swings is written node by node. CalculiX gives the modes (shape and stress) and, in a
run of its own, the same push at rest; the swinging is added up here."""

from . import simulation_core as core
from . import simulation_extras as extras
from . import simulation_extras_core as xcore
from . import simulation_io as sio
from . import simulation_print_core as print_core
from . import simulation_shake_core as shake_core
from . import simulation_studies as studies
from . import simulation_studies_core as rules

SimulationError = core.SimulationError


class Shaking:
    """The shaking of one load case of a Modal study. side: simulation_studies.Modal."""

    def __init__(self, side):
        self.side = side
        self.opts = studies._sim().settings(side.job.study)
        self.hz = float(self.opts["shake_hz"])
        self.damping = float(self.opts["damping"]) / 100.0
        self.held = self.opts["shake_by"] == "holding"
        self.push = None  # {node: [fx, fy, fz]} N, the largest of the swing
        self.rest = None  # (movement (n, 3), stress (n, 6)) under it at rest
        self.found = None

    # -- the push
    def loads(self, mesh):
        """(caller's thread) the loads that swing, without the pressures: self.loads_now, and the
        acceleration (mm/s2) that every kilogram feels."""
        job, sim = self.side.job, studies._sim()
        study, case = job.study, job._cases[job._case_index]
        self.items, self.pressed = {}, not self.held
        if self.held:
            # (seen from the holding, every kilogram is pushed the other way)
            self.pull = [-c for c in shake_core.acceleration(self.opts)]
            return
        self.pull = [0.0, 0.0, 0.0]
        for item in extras._global_items(study, case, "linear_global"):
            opts = core.options("load", "linear_global", sim.item_data(item)["options"])
            for k, c in enumerate(extras.reference(item)[1]):
                self.pull[k] += float(opts["magnitude"]) * c
        for item in sim.items(study, "load", case):
            kind = sim.item_data(item)["kind"]
            if item.Suppressed or kind == "pressure" or core.kind_info("load", kind).get("family"):
                continue
            for node, f in sim._load_forces(item, job._model_shape, mesh, job._subs[item.Name]).items():
                self._add(self.items, node, f)

    @staticmethod
    def _add(out, node, f):
        acc = out.setdefault(node, [0.0, 0.0, 0.0])
        for k in range(3):
            acc[k] += f[k]

    def make_push(self, plain, materials, faces):
        """(background) self.push of all that swings: the loads, the pressures (element faces) and
        the acceleration of the material and of the point masses."""
        import numpy as np

        push = {n: list(f) for n, f in self.items.items()}
        if self.pressed:
            for _label, value, found in faces:
                if not found:
                    continue
                _s, pushes, _t, _f = sio.face_loads(plain, found, lambda p: np.full(len(p), 1.0))
                for node, v in pushes.items():
                    self._add(push, node, [-value * c for c in v])
        if any(self.pull):
            density = {}
            for _name, _youngs, _poisson, rho, elements in materials:
                for e in plain.volumes if elements is None else elements:
                    density[e] = rho * 1e-12
            field = ([[0.0] * 3] * 3, list(self.pull))
            pulled = xcore.field_forces(
                plain.nodes, plain.volumes, density, field, cancelled=self.side.job._cancelled_check
            )
            for node, f in pulled.items():
                self._add(push, node, f)
            for _label, mass, place, nodes, weights in self.side.masses:
                points = [plain.nodes[n] for n in nodes]
                middle = core.weighted_middle(points, weights)
                force = [mass * c for c in self.pull]
                turn = core._cross([place[k] - middle[k] for k in range(3)], force)
                for node, f in zip(nodes, core.distribute(points, weights, force, turn)):
                    self._add(push, node, f)
        self.push = push

    # -- the same push at rest
    def write_rest(self, path):
        """(background) the push at rest, on the stress of the study's own loads when the modes
        have it (Compute Preloaded Modes)."""
        side = self.side
        lines = core.inp_loads(self.push)
        if not lines:
            raise SimulationError(shake_core.NOTHING_SHAKES)

        def last(f, preloaded, held):
            f.write("*STEP, PERTURBATION\n" if preloaded else "*STEP\n")
            f.write("*STATIC\n")
            if held:
                f.write("\n".join(held) + "\n")
            f.write("*CLOAD%s\n" % (", OP=NEW" if preloaded else "") + "\n".join(lines) + "\n")
            f.write("*NODE FILE\nU\n*EL FILE\nS\n*END STEP\n")

        side.write_deck(path, last)

    def read_rest(self):
        """(background) the movement and the stress at rest."""
        self.rest = (self.side.read_shapes(1)[0], self.side.read_tensors(1)[0])

    # -- the swinging
    def work_out(self, modes):
        """(background) modes: the side's rows (all of them, none rigid) with "raw" (shape with a
        mass of 1) and "tensor" (its stress)."""
        import numpy as np

        ids = self.side.node_ids
        push = np.array([self.push.get(n, (0.0, 0.0, 0.0)) for n in ids])
        shapes = np.array([r["raw"] for r in modes])
        pushes = (shapes * push).sum(axis=(1, 2))
        hz = [r["hz"] for r in modes]
        moved, stress = self.rest
        u = shake_core.swing(shapes, pushes, moved, self.hz, hz, self.damping)
        s = shake_core.swing(
            np.array([r["tensor"] for r in modes]), pushes, stress, self.hz, hz, self.damping
        )
        for row, value in zip(modes, pushes):
            # (what the curve needs: the shape kept is this one with its largest movement 1)
            row["gain"] = float(value * row["top"])
        self.found = [
            {
                "vectors": moved,
                "reach": np.sqrt((moved * moved).sum(axis=1)),
                "stress": shake_core.highest_stress(stress.astype(complex)),
            },
            {
                "vectors": shake_core.moment_of(u),
                "reach": shake_core.reach(u),
                "stress": shake_core.highest_stress(s),
            },
        ]

    def _short_of(self, modes_hz, number):
        """{"looked_to", "modes"} when the vibrations found end too low for the frequency (more than
        rules.MOST_MODES of them, or more than the mesh has): others can be near it."""
        real = [f for f in modes_hz if f > 0]
        top = max(real or [0.0])
        if not number or top >= shake_core.REACH * self.hz:
            return {}
        return {"looked_to": top, "modes": len(real)}

    def part(self, case, modes_hz):
        """(caller's thread) ([result_objects' rows], {id: summary}, {id: label})."""
        import numpy as np

        side, sim = self.side, studies._sim()
        study = side.job.study
        strengths = {}
        for body in side.job._owners:
            name, props, _source = sim.study_material(study, body)
            strengths[body.Name] = print_core.weakest(props), core.breaks_first(props)
        sets, by_case, labels = [], {}, {}
        for number, row in enumerate(self.found):
            key = rules.set_id(rules.SHAKE_PREFIX, number, case)
            labels[key] = shake_core.label(number, self.hz)

            def of_body(at, r=row):
                return {
                    "von_mises_max": float(r["stress"][at].max()),
                    "displacement_max": float(r["reach"][at].max()),
                }

            found = side.body_rows(of_body)
            for b in found.values():
                b["strength"], breaks = strengths.get(b["name"], (None, False))
                if breaks:
                    b["breaks_first"] = True
                b["basis"] = "yield"
                top = b["von_mises_max"]
                b["safety_min"] = min(b["strength"] / top, core.SAFETY_CAP) if b["strength"] and top > 0 else None
            known = [
                (b["strength"] / b["von_mises_max"], bool(b.get("breaks_first")))
                for b in found.values()
                if b["strength"] and b["von_mises_max"] > 0
            ]
            by_case[key] = {
                "stats": side.stats_of(
                    {
                        "displacement": row["reach"],
                        "von_mises": row["stress"],
                        **{"d" + axis: row["vectors"][:, k] for k, axis in enumerate("xyz")},
                    }
                ),
                "bodies": found,
                "shake": {
                    "hz": self.hz if number else 0.0,
                    "damping": self.damping,
                    "most": float(row["reach"].max()),
                    "rest": float(self.found[0]["reach"].max()),
                    "stress": float(row["stress"].max()),
                    "safety": min(known)[0] if known else None,
                    **({"breaks_first": True} if known and min(known)[1] else {}),
                    "nearest": min(modes_hz, key=lambda f: abs(f - self.hz)) if number else None,
                    "against_holding": self.held,
                    **self._short_of(modes_hz, number),
                },
            }
            sets.append(
                {
                    "case": key,
                    "label": labels[key],
                    "vectors": np.asarray(row["vectors"], float),
                    "lengths": row["reach"],
                    "columns": {"vonMises": row["stress"]},
                }
            )
        return sets, by_case, labels
