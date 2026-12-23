# SPDX-License-Identifier: LGPL-2.1-or-later
"""Heat over time: how a Thermal study solves for the temperatures at moments after a start
(simulation_studies.Heat finds the steady ones). The rules are in simulation_time_core.py; spec:
docs/fission180/dev/briefs/track-e2.md, part 1.

CalculiX goes from the start to the end in even steps, twice: the second time with half of them.
Every moment is a result set of its own ("t5") on the mesh they share; the first is the start."""

import os
import time

from . import log
from . import simulation_core as core
from . import simulation_extras_core as xcore
from . import simulation_io as sio
from . import simulation_studies as studies
from . import simulation_studies_core as rules
from . import simulation_time_core as time_core

SimulationError = core.SimulationError
WATCH_SECONDS = 0.5


class HeatOverTime(studies.Heat):
    """The temperatures of a Thermal study at moments from its start on."""

    def __init__(self, job):
        super().__init__(job)
        opts = studies._sim().settings(job.study)
        self.start = float(opts["start_temperature"])
        self.times = time_core.moments(opts)
        self.stores = {}  # study material -> its density x specific heat, mJ/(mm3 K)
        self.solves = []  # [per solve: (temperatures K, fluxes, {set: heats})], a row per moment
        self.limits = None  # (coldest, hottest) of what heats and cools it, when nothing adds heat
        self._looked = 0.0

    # -- the input
    def starts_at(self, references):
        self.references = [t - rules.KELVIN for t in references]
        if not references and not self.watts:
            raise SimulationError(time_core.NEEDS_LOADS)
        return self.start + rules.KELVIN

    def _conductivities(self):
        job, sim = self.job, studies._sim()
        self.solid_stores, self.solid_elements = {}, {}
        for index, body in enumerate(job._owners, 1):
            name, props, _source = sim.study_material(job.study, body)
            self.stores[name] = (float(props["density"]), float(props["specific_heat"]))
            self.solid_stores[index] = props["density"] * props["specific_heat"] * 1e-6
        if len(set(self.solid_stores.values())) > 1:
            for index in self.solid_stores:
                self.solid_elements[index] = sim._volumes_of_solid(
                    job._plain, job._mesh.FemMesh, job._model_shape, index
                )
        return super()._conductivities()

    def material_cards(self, row):
        density, heat = self.stores[row[0]]
        # (t/mm3, and mJ/(t K): 1 J/(kg K) is 1e6 of them)
        return super().material_cards(row) + "*DENSITY\n%.13g\n*SPECIFIC HEAT\n%.13g\n" % (
            density * 1e-12,
            heat * 1e6,
        )

    def steps(self, f):
        every = time_core.STEPS[len(self.solves)]
        moments = len(self.times) - 1
        self.heat["time"] = {
            "duration": self.times[-1],
            "steps": every * moments,
            "every": every,
        }
        super().steps(f)

    # -- while it solves
    def watch(self):
        """How far CalculiX is, from the last line it wrote about its steps."""
        now = time.time()
        if now - self._looked < WATCH_SECONDS:
            return
        self._looked = now
        try:
            with open(self.base(self.job._input + ".sta"), encoding="utf-8") as handle:
                last = handle.read().strip().splitlines()[-1].split()
            done = float(last[4])
        except (OSError, IndexError, ValueError):
            return
        self.job.message = "Heat over time: %s of %s (solve %d of %d)" % (
            time_core.time_text(done),
            time_core.time_text(self.times[-1]),
            len(self.solves) + 1,
            len(time_core.STEPS),
        )

    # -- the results
    def _read(self):
        import numpy as np

        job = self.job
        plain, zero = job._plain, rules.KELVIN
        temps, fluxes, ids = [], [], None
        for name, _step, found, values in sio.read_fields(
            self.base(job._input + ".frd"), ("NDTEMP", "FLUX"), job._cancelled_check
        ):
            if ids is None:
                used = set()
                for nodes in plain.volumes.values():
                    used.update(nodes)
                keep = [k for k, n in enumerate(found) if n in used]
                ids = [found[k] for k in keep]
            (temps if name == "NDTEMP" else fluxes).append(
                values[keep][:, 0] if name == "NDTEMP" else values[keep][:, :3]
            )
        if len(temps) != len(self.times) - 1 or len(fluxes) != len(temps):
            raise SimulationError("the solver's result file has not every moment.")
        temps, fluxes = np.array(temps), np.array(fluxes)
        if not np.isfinite(temps).all() or (temps < -1.0).any():
            wrong = SimulationError(
                rules.TOO_COLD if np.isfinite(temps).all() else rules.NOT_SETTLED
            )
            wrong.whole = True
            raise wrong
        totals = rules.heat_totals_over(self.text()) if self.heat["sets"] else {}
        self.node_ids = ids
        self.solves.append((temps, fluxes, totals))
        if len(self.solves) < len(time_core.STEPS):
            self.phase = "again"
            return
        coarse, fine = self.solves
        self.solves = None  # (big)
        best = time_core.richardson(coarse[0], fine[0])
        self.unsteady = float(np.abs(fine[0] - coarse[0]).max())
        self.fluxes = [np.zeros_like(fine[1][0])] + list(
            time_core.richardson(coarse[1], fine[1])
        )
        begin = np.full(len(ids), self.start + zero)
        self.at = {n: k for k, n in enumerate(ids)}
        fixed = dict(self.heat["fixed"])
        fixed.update({n: fixed[o] for n, o in self.twins.items() if o in fixed})
        for node, value in fixed.items():
            if node in self.at:
                begin[self.at[node]] = value
                best[:, self.at[node]] = value
        self.fields = [begin - zero] + [row - zero for row in best]
        if not any(self.watts.values()):
            every = self.references + [self.start]
            self.limits = min(every), max(every)
            self.fields = [time_core.inside(field, *self.limits) for field in self.fields]
        self.slopes = []
        for field in self.fields:
            rise = sio.slopes(plain, ids, field, job._cancelled_check)
            self.slopes.append(np.sqrt((rise * rise).sum(axis=1)))
        self.flows = [None]
        for k in range(1, len(self.fields)):
            sums = {
                name: [time_core.richardson(coarse[2][name][k - 1], row[k - 1])]
                for name, row in fine[2].items()
            }
            self._totals = {name: rows[0] for name, rows in sums.items()}
            kelvin = dict(zip(ids, (self.fields[k] + zero).tolist()))
            self.flows.append(self._heat_through(kelvin))
        self._stored()
        self.ready = True

    def heat_sums(self):
        return self._totals

    def _stored(self):
        """The heat (J) the model has taken up at each moment."""
        import numpy as np

        job, plain = self.job, self.job._plain
        per = dict.fromkeys(plain.volumes, self.solid_stores[1])
        for index, elements in self.solid_elements.items():
            per.update(dict.fromkeys(elements, self.solid_stores[index]))
        shares = xcore.field_forces(
            plain.nodes,
            plain.volumes,
            per,
            ([[0.0] * 3] * 3, [1.0, 0.0, 0.0]),
            cancelled=job._cancelled_check,
        )
        weights = np.array([shares[n][0] if n in shares else 0.0 for n in self.node_ids])
        self.energy = [
            float(weights @ (field - self.start)) / 1000.0 for field in self.fields
        ]

    def goes_on(self):
        if self.phase != "again":
            return False
        self.phase = "heat"
        self.run("SimHeat2", self.job.message, self._write_heat)
        return True

    def _choose(self, k):
        """The moment that columns and stats are asked for."""
        self.temps, self.flux, self.slope = self.fields[k], self.fluxes[k], self.slopes[k]

    def slices(self):
        job, sim = self.job, studies._sim()
        case = job._cases[job._case_index]
        ids = [rules.moment_id(k, case) for k in range(len(self.times))]
        rows = [{"number": k, "seconds": t} for k, t in enumerate(self.times)]
        sets = []
        for k, row in enumerate(rows):
            self._choose(k)
            sets.append(
                {
                    "case": ids[k],
                    "label": time_core.moment_label(row),
                    "columns": {
                        sim.HEAT_PROPS[key]: values.tolist()
                        for key, values in self._columns().items()
                    },
                }
            )
            yield
        yield from self.result_objects(sets)
        by_case, spans = {}, {}
        for k, row in enumerate(rows):
            self._choose(k)
            stats = self._stats()
            row.update(
                min=stats["temperature"]["min"],
                max=stats["temperature"]["max"],
                energy=self.energy[k],
            )
            for key, st in stats.items():
                low, high = spans.get(key, (st["min"], st["max"]))
                spans[key] = (min(low, st["min"]), max(high, st["max"]))
            by_case[ids[k]] = {
                "moment": k,
                "stats": stats,
                "bodies": self._with_conductivity(self.body_rows(self._body_row)),
                "heat": self._heat_at(k),
            }
            yield
        self._notes(spans["temperature"])
        done = self.summary(
            {
                "moments": rows,
                "spans": {key: list(span) for key, span in spans.items()},
                "settling": time_core.settling(self.times, self.fields),
                "notes": list(job.notes),
                "by_case": by_case,
                "cases": {i: time_core.moment_label(row) for i, row in zip(ids, rows)},
            }
        )
        done.update({k: v for k, v in by_case[ids[-1]].items() if k != "moment"})
        yield
        data = sim.study_data(job.study)
        if data.pop("shown_mode", None) is not None:
            sim._save(job.study, sim.STUDY_PROP, data)  # (the last moment)
        sim._save(job.study, sim.RESULT_PROP, done)
        job.summary = sim.summary(job.study)
        log(
            "simulation %s solved: %d nodes, %d moments. %s"
            % (
                job.study.Label,
                done["mesh"]["nodes"],
                len(rows),
                " ".join(time_core.sentences(job.summary)),
            )
        )
        job.keep_run()

    def _heat_at(self, k):
        """What each load gives at a moment, and what of it stays in the model."""
        if not k:
            return None
        rows = list(self.flows[k])
        net = sum(r["watts"] for r in rows)
        rows.append({"label": "The model itself", "kind": "stored", "watts": -net})
        return rules.heat_balance(rows)

    def _notes(self, span):
        """What the steps and the mesh leave uncertain."""
        low, high = span
        size = high - low
        if size > 0 and self.unsteady > time_core.STEPS_MATTER * size:
            self._note(time_core.STEPS_COARSE % time_core.change_text(self.unsteady / 2.0))
        if self.limits is not None:
            off, until = time_core.outside(self.fields, *self.limits, self.times)
            if off:
                self._note(
                    time_core.MESH_COARSE
                    % (time_core.time_text(until), time_core.change_text(off))
                )
