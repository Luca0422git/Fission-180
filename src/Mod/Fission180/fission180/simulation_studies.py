# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the study types besides Static Stress part from it in a solve (simulation.Job): what
they write into CalculiX's input, how many times it runs, what is read back and what the study
keeps. The rules and the sentences are in simulation_studies_core.py (no FreeCAD, no Qt).

A Job of such a study has a `side` (side_of): one object that lives as long as the job. The
model, the mesh, the constraints and the loads are made by the job as for a Static Stress study;
the side is asked at the places named in Side. What it does on the design runs in the job's
turns on the caller's thread, files are written and read in its background thread."""

import os
import time

from . import bodies, log, warn
from . import simulation_core as core
from . import simulation_extras_core as xcore
from . import simulation_io as sio
from . import simulation_studies_core as rules

SimulationError = core.SimulationError
SLICE_ITEMS = 2000


def _sim():
    from . import simulation

    return simulation


def _extras():
    from . import simulation_extras

    return simulation_extras


def kind_of(study):
    return _sim().study_data(study)["type"]


def side_of(job):
    """The Side of a job's study type, None for Static Stress."""
    kinds = {"modal": Modal, "buckling": Buckling}
    made = kinds.get(kind_of(job.study))
    return made(job) if made is not None and not job.mesh_only else None


class Side:
    """What a study type does at the places where it parts from Static Stress."""

    def __init__(self, job):
        self.job = job
        self.kind = kind_of(job.study)
        self.sets = []  # the results: [{"number", ..., "shape": array}]
        self.node_ids = []
        self.ready = False  # the results are read: slices() makes the objects

    # -- asked by the job
    def cards(self, cards):
        """(caller's thread) the constraints' and loads' cards of the load case, to change."""

    def write(self, path, plain, materials, faces, gravity, extra):
        """(background) the solver's input."""
        sio.write_input(path, plain, materials, faces, gravity, extra, self.job._cancelled_check)

    def solved(self):
        """(caller's thread) CalculiX has finished: True when the side took what it gave (it
        reads it, or starts another run), False for the job's own reading."""
        return False

    def static_done(self):
        """(caller's thread) the job read a static solve: True when the side goes on from it."""
        return False

    def slices(self):
        """(turns on the caller's thread) the result objects and the summary."""
        return None

    # -- helpers
    def base(self, name):
        return os.path.join(self.job.work, name)

    def ran_well(self, ext=".dat"):
        job = self.job
        path = self.base(job._input + ext)
        return job._returncode in (0, None) and os.path.isfile(path) and os.path.getsize(path) > 0

    def text(self):
        with open(self.base(self.job._input + ".dat"), encoding="utf-8", errors="replace") as f:
            return f.read()

    def run(self, name, message, before):
        """Another CalculiX run of the same study: before(path) writes its input in the
        background thread."""
        job = self.job
        job._input = name
        job._solve_attempts = 1
        job.message = message
        path = self.base(name + ".inp")

        def prepare():
            before(path)
            if job._spooles:
                _sim()._use_spooles(path)

        job._background(
            [_sim()._binary("ccx"), "-i", name], "solve", env=job._solve_env, before=prepare
        )

    def failed(self, output=None):
        """The solver stopped without a result: once more with SPOOLES, or the job stops with
        a sentence."""
        job = self.job
        if core.solve_again(job._solve_attempts, job._output, job._returncode):
            if job._solve_again_with_spooles():
                return True
        raise SimulationError(core.solver_failure(job._output, job._returncode))

    def read_shapes(self, count):
        """(background) the last `count` displacement fields: self.node_ids, [arrays]."""
        job = self.job
        fields = sio.read_fields(self.base(job._input + ".frd"), ("DISP",), job._cancelled_check)
        fields = fields[-count:] if count else []
        if len(fields) < count:
            raise SimulationError("The solver's result file has fewer shapes than modes.")
        plain = job._plain
        known = plain.nodes
        used = set()
        for nodes in plain.volumes.values():
            used.update(nodes)
        shapes = []
        self.node_ids = []
        for _name, _step, ids, values in fields:
            keep = [k for k, n in enumerate(ids) if n in used and n in known]
            if not self.node_ids:
                self.node_ids = [ids[k] for k in keep]
            shapes.append(values[keep][:, :3])
        return shapes

    def result_objects(self, sets):
        """(turns on the caller's thread) one FreeCAD result object per row of `sets` ({"case",
        "label", "vectors": (n, 3) array or None, "columns": {property: list}}), on one mesh
        they share. Returns nothing; self.objects has them."""
        import Fem
        import ObjectsFem

        import FreeCAD as App

        job, sim = self.job, _sim()
        doc = job.doc
        job.slice_step = "results: mesh"
        _new, nodes, volumes = sio.result_mesh(job._plain, self.node_ids)
        mesh = Fem.FemMesh()
        for k, (node, x, y, z) in enumerate(nodes):
            mesh.addNode(x, y, z, node)
            if not k % SLICE_ITEMS:
                yield
        for k, row in enumerate(volumes, 1):
            mesh.addVolume(list(row), k)
            if not k % SLICE_ITEMS:
                yield
        yield
        sim._close_open_transaction(doc)
        self.objects = []
        mesh_obj = ObjectsFem.makeMeshResult(doc, "SimResults_Mesh")
        made = [mesh_obj]
        job.slice_step = "results: objects"
        numbers = list(range(1, len(self.node_ids) + 1))
        try:
            bodies.mark(mesh_obj, sim.HELPER)
            bodies.hide_from_timeline(mesh_obj)
            sim._hide(mesh_obj)
            mesh_obj.FemMesh = mesh
            yield
            for row in sets:
                result = ObjectsFem.makeResultMechanical(doc, "SimResults")
                made.append(result)
                bodies.mark(result, sim.HELPER)
                bodies.hide_from_timeline(result)
                sim._hide(result)
                result.Mesh = mesh_obj
                result.NodeNumbers = numbers
                yield
                if row.get("vectors") is not None:
                    vectors = []
                    for k, (x, y, z) in enumerate(row["vectors"].tolist()):
                        vectors.append(App.Vector(x, y, z))
                        if not k % SLICE_ITEMS:
                            yield
                    result.DisplacementVectors = vectors
                    result.DisplacementLengths = (
                        (row["vectors"] ** 2).sum(axis=1) ** 0.5
                    ).tolist()
                    yield
                for name, values in (row.get("columns") or {}).items():
                    if name not in result.PropertiesList:
                        result.addProperty(
                            "App::PropertyFloatList", name, "Fission180", "per node"
                        )
                    setattr(result, name, values)
                    yield
                result.addProperty("App::PropertyString", sim.CASE_PROP, "Fission180", "result set")
                setattr(result, sim.CASE_PROP, row["case"])
                result.Label = "%s %s" % (job.study.Label, row["label"])
                job._analysis.addObject(result)
                self.objects.append(result)
                yield
        except BaseException:
            for obj in reversed(made):
                try:
                    if bodies.alive(obj):
                        doc.removeObject(obj.Name)
                except Exception:
                    pass
            raise

    def summary(self, more):
        """The part of a result summary every type has, with `more` on top."""
        job, sim = self.job, _sim()
        study = job.study
        data = sim.study_data(study)
        out = {
            "type": self.kind,
            "solved": time.strftime("%Y-%m-%d %H:%M:%S"),
            "signature": job._fingerprints[0] if job._fingerprints else sim.signature(study),
            "mesh": {
                "nodes": job._mesh.FemMesh.NodeCount,
                "elements": job._mesh.FemMesh.VolumeCount,
                "size": sim._global_size(study, job._model_shape),
                "order": data["settings"]["mesh"]["order"],
            },
            "stats": {},
            "bodies": {},
            "safety_basis": data["settings"]["safety_basis"],
            "reactions": {},
            "bolts": {},
            "balance": None,
            "notes": [],
            "results_kept": bool(data["settings"]["keep_results"]),
            "adaptive": None,
            "seconds": round(time.time() - job.started, 2),
            "timings": {k: round(v, 3) for k, v in job.timings.items()},
        }
        if job.mesh_info:
            for key in ("smallest", "largest", "worst_aspect", "over_limit", "mesher"):
                out["mesh"][key] = job.mesh_info.get(key)
        out.update(more)
        return out

    def body_rows(self, value):
        """{body key: {"name", "material", ...value(node rows)}} of the study's bodies."""
        import numpy as np

        job, sim = self.job, _sim()
        keys = sim._body_keys(job._owners)
        at = {n: k for k, n in enumerate(self.node_ids)}
        rows = {}
        for index, body in enumerate(job._owners, 1):
            nodes = job._solid_nodes.get(index)
            if nodes is None:
                nodes = self.node_ids if len(job._owners) == 1 else ()
            key = keys.get(body.Name, body.Label)
            rows.setdefault(key, (body, []))[1].extend(at[n] for n in nodes if n in at)
        out = {}
        for key, (body, found) in rows.items():
            if found:
                out[key] = {
                    "name": body.Name,
                    "material": sim.study_material(job.study, body)[0],
                    **value(np.array(sorted(set(found)), dtype=np.int64)),
                }
        return out

    def stats_of(self, columns):
        """{result key: simulation_core.stats with the places of the extremes}."""
        plain, sim = self.job._plain, _sim()
        out = {}
        for key, values in columns.items():
            st = sim._fast_stats(values)
            if st["count"]:
                st["min_at"] = sim._xyz(plain.nodes[self.node_ids[st["min_index"]]])
                st["max_at"] = sim._xyz(plain.nodes[self.node_ids[st["max_index"]]])
                out[key] = st
        return out


def shape_stats(side, shape):
    import numpy as np

    return side.stats_of(
        {
            "mode": np.sqrt((shape * shape).sum(axis=1)),
            "mode_x": shape[:, 0],
            "mode_y": shape[:, 1],
            "mode_z": shape[:, 2],
        }
    )


class _Modes(Side):
    """What Modal Frequencies and Structural Buckling share: their results are modes."""

    def cards(self, cards):
        """A tightened bolt keeps its stiffness, its tightening is left out."""
        connectors = cards["connectors"]
        if connectors is None or not connectors.preload:
            return
        title = core.study_type_title(self.kind)
        for bolt in connectors.bolts:
            if bolt.get("preload"):
                self.note(rules.TIGHTENED_LEFT_OUT % (bolt["label"], title))
        connectors.boundary += ["%d,1,1" % n for n in connectors.tightened]
        connectors.preload = []
        connectors.tightened = []

    def note(self, text):
        if text not in self.job.notes:
            self.job.notes.append(text)

    def normal(self, shape):
        """A mode's shape with its largest movement 1."""
        import numpy as np

        top = float(np.sqrt((shape * shape).sum(axis=1)).max()) if len(shape) else 0.0
        return shape / top if top > 0 else shape

    def slices(self):
        job, sim, kind = self.job, _sim(), self.kind
        yield from self.result_objects(
            [
                {
                    "case": rules.mode_id(row["number"]),
                    "label": rules.mode_label(kind, row),
                    "vectors": row["shape"],
                }
                for row in self.sets
            ]
        )
        by_case, rows = {}, []
        for row in self.sets:
            shape = row["shape"]
            sizes = (shape * shape).sum(axis=1) ** 0.5
            by_case[rules.mode_id(row["number"])] = {
                "stats": shape_stats(self, shape),
                "bodies": self.body_rows(lambda at, v=sizes: {"mode_max": float(v[at].max())}),
            }
            rows.append({k: v for k, v in row.items() if k != "shape"})
            yield
        first = rules.mode_id(rules.first_mode(rows))
        done = self.summary({"modes": rows, **self.words(rows)})
        done["notes"] += list(job.notes)
        done.update(by_case[first])
        done["by_case"] = by_case
        done["cases"] = {rules.mode_id(r["number"]): rules.mode_label(kind, r) for r in rows}
        data = sim.study_data(job.study)
        if data.pop("shown_mode", None) is not None:
            sim._save(job.study, sim.STUDY_PROP, data)  # (the first mode again)
        sim._save(job.study, sim.RESULT_PROP, done)
        job.summary = sim.summary(job.study)
        log(
            "simulation %s solved: %d nodes, %s"
            % (
                job.study.Label,
                done["mesh"]["nodes"],
                ", ".join(rules.mode_label(kind, r) for r in rows[:12]) or "no modes",
            )
        )
        job.keep_run()

    def words(self, rows):
        return {"notes": []}


class Modal(_Modes):
    """Modal Frequencies: the frequencies the model swings at by itself, and its shape at each."""

    def __init__(self, job):
        super().__init__(job)
        opts = _sim().settings(job.study)
        self.asked = rules.mode_count("modal", opts)
        self.preload = bool(opts["preload"])
        self.low, self.high = opts["frequency_min"], opts["frequency_max"]
        self.solving = self.asked
        self.masses = []  # [(label, tonnes, place, [nodes], [weights])] of the point masses
        self.deck = None

    def cards(self, cards):
        super().cards(cards)
        job, sim, extras = self.job, _sim(), _extras()
        mesh = sim._MeshData(job._mesh.FemMesh, job._plain.groups, job._plain)
        case = job._cases[job._case_index]
        self.masses = []
        for item in sim.items(job.study, "load", case):
            if item.Suppressed or extras.kind_of(item) not in ("point_mass", "point_mass_auto"):
                continue
            mass, place = extras.point_mass(job.study, item)
            subs = job._subs[item.Name]
            faces = subs.get("to", []) if isinstance(subs, dict) else subs
            weights, _owner = sim._weights_on(
                mesh, job._model_shape, [s for s in faces if s.startswith("Face")]
            )
            nodes = sorted(weights)
            if not nodes:
                raise SimulationError("%s found no mesh on its faces." % item.Label)
            self.masses.append(
                (item.Label, mass * 1e-3, tuple(place), nodes, [weights[n] for n in nodes])
            )
        if not cards["held"]:
            # (nothing holds it: six of its modes are the whole part moving)
            self.solving = min(self.asked + 6, rules.MOST_MODES)

    def write(self, path, plain, materials, faces, gravity, extra):
        self.deck = (plain, materials, faces, gravity, extra)
        self._write(path)

    def _write(self, path):
        plain, materials, faces, gravity, extra = self.deck
        extra = dict(extra)
        extra["density"] = True
        extra["preload"] = []
        extra["model"] = (extra.get("model") or "") + self.mass_cards(plain, extra)
        loads = {n: list(f) for n, f in (extra.get("loads") or {}).items()}
        round_faces = []
        if self.preload:
            for label, value, found in faces:
                push = sio.flat_push(plain, found, value) if found else {}
                if push is None:
                    round_faces.append((label, value, found))
                    continue
                for node, f in push.items():
                    acc = loads.setdefault(node, [0.0, 0.0, 0.0])
                    for k in range(3):
                        acc[k] += f[k]
        extra["loads"] = loads
        spc = extra.get("spc") or {}
        still = {n: {dof: 0.0 for dof in row} for n, row in spc.items()}
        solving = self.solving

        def steps(f):
            if self.preload:
                quiet = dict(extra, print="", step="")
                held = sio._boundary(spc, extra)
                sio._step(f, quiet, held, sio._cloads(extra), round_faces, gravity)
                f.write("*STEP, PERTURBATION, INC=2000\n")
            else:
                f.write("*STEP, INC=2000\n")
            f.write("*FREQUENCY\n%d\n" % solving)
            if not self.preload:
                held = sio._boundary(still, extra)
                if held:
                    f.write("\n".join(held) + "\n")
            f.write("*NODE FILE\nU\n*END STEP\n")

        extra["write_steps"] = steps
        sio.write_input(
            path, plain, materials, [], None, extra, self.job._cancelled_check
        )

    def mass_cards(self, plain, extra):
        """The point masses: a node with the mass at its place, that goes where the faces it is
        on go as a whole (moving and turning)."""
        if not self.masses:
            return ""
        job = self.job
        node = max(plain.nodes) + 1
        element = max(plain.volumes) + 1
        connectors = job._connectors
        if connectors is not None:
            node, element = connectors.next_node, connectors.next_element
        held = {
            (n, dof + 1) for n, row in (extra.get("spc") or {}).items() for dof in row
        } | {(n, dof) for n in job._equation_nodes for dof in (1, 2, 3)}
        held |= {(n, dof) for n in job._held for dof in (1, 2, 3)}
        lines, rows = ["** Fission 180: point masses"], []
        for number, (label, mass, place, nodes, weights) in enumerate(self.masses, 1):
            lines += ["*NODE", "%d,%.13g,%.13g,%.13g" % ((node,) + place)]
            name = "SFMASS%d" % number
            lines += ["*ELEMENT,TYPE=MASS,ELSET=%s" % name, "%d,%d" % (element, node)]
            lines += ["*MASS,ELSET=%s" % name, "%.10g" % mass]
            points = [plain.nodes[n] for n in nodes]
            moves, _turns = xcore.average_terms(nodes, points, weights, place)
            rows += [(label, moves[k] + [(node, k + 1, -1.0)]) for k in range(3)]
            node, element = node + 1, element + 1
        for terms in xcore.solve_equations(rows, held, plain.nodes):
            lines += xcore.equation(terms)
        return "\n".join(lines) + "\n"

    def solved(self):
        job = self.job
        if not self.ran_well():
            if "requested eigenvalue" in (job._output or "").lower() and self.solving > 1:
                self.solving = max(self.solving // 2, 1)  # (a very small mesh has few modes)
                self.asked = min(self.asked, self.solving)
                self.run(job._input, "Solving for fewer modes", self._write)
                return True
            return self.failed()
        job.stage, job.message = "results", "Reading the modes"
        job._curved_note()
        job._background_call(self._read, "results")
        return True

    def _read(self):
        import numpy as np

        text = self.text()
        found = rules.frequency_rows(text)
        masses, total = rules.effective_masses(text)
        shapes = self.read_shapes(len(found))
        plain = self.job._plain
        at = {n: k for k, n in enumerate(self.node_ids)}
        points = np.array([plain.nodes[n] for n in self.node_ids], dtype=float).reshape(-1, 3)
        table = np.array(
            [[at[n] for n in nodes] for nodes in plain.volumes.values()], dtype=np.int64
        )
        pieces = rules.pieces_of(table, len(points))
        rows = []
        for row, shape in zip(found, shapes):
            shape = self.normal(shape)
            rows.append(
                {
                    "mode": row["mode"],
                    "hz": row["hz"],
                    "rigid": rules.bends(points, shape, pieces) < rules.RIGID_SHARE,
                    "buckled": row["hz"] < 0,
                    "mass": rules.participation(masses, total, row["mode"]),
                    "shape": shape,
                }
            )
        for row in rows:
            if row["rigid"]:
                row["hz"], row["buckled"] = 0.0, False
        rows.sort(key=lambda r: (not r["rigid"], r["hz"]))
        self.sets, self.ready = rows, True

    def take(self):
        """The modes of the last solve: enough of them (False: another solve was started)."""
        job = self.job
        more = rules.more_modes(self.sets, self.solving, self.asked, self.low, self.high)
        if more > self.solving:
            self.solving = more
            self.run(job._input, "Solving for %d modes" % more, self._write)
            return False
        rows = [r for r in self.sets if rules.in_range(r, self.low, self.high)]
        real = [r for r in rows if not r["rigid"]][: self.asked]
        rows = [r for r in rows if r["rigid"]] + real
        for number, row in enumerate(rows, 1):
            row["number"] = number
        self.sets = rows
        return True

    def slices(self):
        if not self.take():
            return
        if not self.sets:
            raise SimulationError(
                "No vibration was found in the frequency range of the study: widen it in Study "
                "Settings."
                if self.low or self.high
                else rules.NO_MODES
            )
        yield from super().slices()

    def words(self, rows):
        return {
            "notes": rules.modal_sentences(rows, self.low, self.high),
            "preload": self.preload,
        }


class Buckling(_Modes):
    """Structural Buckling: how many times its loads the model carries before it gives way."""

    def __init__(self, job):
        super().__init__(job)
        self.asked = rules.mode_count("buckling", _sim().settings(job.study))
        self.phase = "static"
        self.deck = None
        self.scale = None
        self.stress = self.youngs = 0.0
        self.scan = self.reverse = None
        self.yields = None
        self.more = {}

    def write(self, path, plain, materials, faces, gravity, extra):
        self.deck = (plain, materials, faces, gravity, extra)
        self.youngs = max(m[1] for m in materials)
        super().write(path, plain, materials, faces, gravity, extra)

    def static_done(self):
        """The static solve under the real loads: held, balanced, and how big its stress is."""
        import numpy as np

        job, sim = self.job, _sim()
        arrays, job._arrays = job._arrays, None
        case = job._cases[job._case_index]
        job.check_held(case, arrays)
        reactions = job._reactions_now()
        balance = job._balance_now(case, reactions)
        vm = arrays["von_mises"]
        self.stress = float(np.nanmax(vm)) if len(vm) else 0.0
        at = {n: k for k, n in enumerate(arrays["old_node_ids"])}
        for index, body in enumerate(job._owners, 1):
            nodes = job._solid_nodes.get(index)
            nodes = arrays["old_node_ids"] if nodes is None else nodes
            values = [vm[at[n]] for n in nodes if n in at]
            limit = core.strength(sim.study_material(job.study, body)[1], "yield")
            top = float(np.nanmax(values)) if values else 0.0
            if limit and top > 0:
                self.yields = min(limit / top, self.yields or float("inf"))
        self.more = {"reactions": reactions, "balance": balance, "stress": self.stress}
        self.phase = "scan"
        self.scale = rules.scan_scale(self.stress, self.youngs)
        self.run("SimBuckle1", "Looking for the first load factor", self._scan)
        return True

    def _steps(self, f, signs, count, shapes):
        """The buckling steps: the loads times self.scale, one step per sign."""
        _plain, _materials, faces, gravity, extra = self.deck
        for number, sign in enumerate(signs):
            s = self.scale * sign
            new = ", OP=NEW" if number else ""
            spc = {
                n: {dof: value * s for dof, value in row.items()}
                for n, row in (extra.get("spc") or {}).items()
            }
            held = sio._boundary(spc, extra, (), new)
            loads = sio._cloads(
                {"loads": {n: [c * s for c in v] for n, v in (extra.get("loads") or {}).items()}}
            )
            if loads:
                loads[0] += new
            f.write("*STEP\n*BUCKLE\n%d,1e-5\n" % count)
            pushed = [(label, value * s, found) for label, value, found in faces]
            pull = (gravity[0] * s, gravity[1]) if gravity is not None else None
            text = _Lines()
            sio._step_loads(text, pushed, pull)
            f.write(text.once(new))
            f.write("\n".join(held + loads) + "\n")
            if shapes:
                f.write("*NODE FILE\nU\n")
            f.write("*END STEP\n")

    def _deck(self, path, signs, count, shapes):
        plain, materials, _faces, gravity, extra = self.deck
        extra = dict(extra, write_steps=lambda f: self._steps(f, signs, count, shapes))
        sio.write_input(path, plain, materials, [], gravity, extra, self.job._cancelled_check)

    def _scan(self, path):
        self._deck(path, (1.0, -1.0), 1, False)

    def _solve(self, path):
        self._deck(path, (1.0,), self.asked, True)

    def solved(self):
        job = self.job
        if self.phase == "static":
            return False
        if not self.ran_well():
            return self.failed()
        if self.phase == "scan":
            steps = rules.buckling_rows(self.text())
            if not steps:
                return self.failed()
            self.scan = rules.first_factor(steps[0], self.scale, self.stress, self.youngs)
            if len(steps) > 1:
                self.reverse = rules.first_factor(steps[1], self.scale, self.stress, self.youngs)
            if self.scan is None:
                raise SimulationError(
                    rules.buckling_sentences([], self.reverse, self.stress, self.yields)[0]
                    + " There is no shape to show."
                )
            self.phase = "solve"
            self.scale = self.scan / rules.FIRST_FACTOR
            self.run("SimBuckle2", "Solving for %d buckling modes" % self.asked, self._solve)
            return True
        job.stage, job.message = "results", "Reading the modes"
        job._background_call(self._read, "results")
        return True

    def _read(self):
        steps = rules.buckling_rows(self.text())
        rows = steps[-1] if steps else []
        shapes = self.read_shapes(len(rows))
        by_mode = {r["mode"]: s for r, s in zip(rows, shapes)}
        found = rules.load_factors(rows, self.scale, self.stress, self.youngs)
        self.sets = [
            {"number": k, "mode": mode, "factor": factor, "shape": self.normal(by_mode[mode])}
            for k, (mode, factor) in enumerate(found, 1)
        ]
        self.ready = True

    def slices(self):
        if not self.sets:
            raise SimulationError(rules.NO_MODES)
        yield from super().slices()

    def words(self, rows):
        notes = rules.buckling_sentences(rows, self.reverse, self.stress, self.yields)
        first = rows[0]["factor"]
        if not rules.agrees(first, self.scan):
            notes.insert(1, rules.DISAGREE % (core.fmt(first), core.fmt(self.scan)))
        from . import simulation_balance

        said = simulation_balance.sentence(self.more.get("balance"))
        if said:
            notes.append(said)
        return dict(self.more, notes=notes, reversed_factor=self.reverse, yields_at=self.yields)


class _Lines:
    """A file-like list of lines (simulation_io writes *DLOAD blocks into it)."""

    def __init__(self):
        self.parts = []

    def write(self, text):
        self.parts.append(text)

    def once(self, option):
        """The text with one *DLOAD card in place of one per load (OP=NEW belongs on the
        first only)."""
        text = "".join(self.parts)
        if option and "*DLOAD" in text:
            text = text.replace("*DLOAD", "*DLOAD" + option, 1)
        return text


# -- the pre-check ---------------------------------------------------------------------------------
def checks(study, case, touching, summary):
    """[(level, sentence)] a study type adds to simulation.precheck. touching: [(body, body,
    contact type)]; summary: simulation_core.precheck's."""
    sim = _sim()
    data = sim.study_data(study)
    kind, opts = data["type"], data["settings"]
    out = []
    pushed = [r for r in summary["loads"] if not r[2]] or summary.get("moved")
    on_mass = bool(summary["gravity"])
    if kind == "modal":
        for body, (name, props) in sorted(summary["materials"].items()):
            if not props.get("density") or props["density"] <= 0:
                out.append(("error", rules.NO_DENSITY % (body, name)))
        if opts["preload"] and summary["bodies"] and not pushed and not on_mass:
            out.append(("warning", rules.PRELOAD_NEEDS_LOADS))
        elif not opts["preload"] and pushed:
            out.append(("warning", rules.LOADS_IGNORED))
        elif not opts["preload"] and on_mass:
            out.append(("warning", rules.GRAVITY_IGNORED))
    elif kind == "buckling" and summary["bodies"] and not pushed and not on_mass:
        out.append(("error", rules.BUCKLING_NEEDS_LOADS))
    if kind == "buckling" or opts["preload"]:
        out += [("warning", rules.ROUND_PRESSURE % label) for label in _on_round(study, case)]
    if kind in rules.MODE_STUDIES:
        title = core.study_type_title(kind)
        for a, b, contact in touching:
            if contact in core.CONTACT_NONLINEAR:
                out.append(
                    (
                        "error",
                        rules.MOVES_THROUGH
                        % (a.Label, b.Label, core.contact_title(contact), title),
                    )
                )
    return out


def _on_round(study, case):
    """The labels of the pressures on round faces of a load case."""
    sim, out = _sim(), []
    for item in sim.items(study, "load", case):
        if item.Suppressed or sim.item_data(item)["kind"] not in ("pressure", "hydrostatic"):
            continue
        try:
            for obj, names, _moved in sim.resolve_picks(item):
                shape = bodies.global_shape(obj, copy=False)
                faces = [shape.getElement(n.split(".")[-1]) for n in names if "Face" in n]
                if any(not sim._flat(face) for face in faces):
                    out.append(item.Label)
                    break
        except Exception as exc:
            warn("simulation pre-check (round faces): %s" % exc)
    return out
