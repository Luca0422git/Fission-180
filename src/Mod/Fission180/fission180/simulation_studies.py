# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the study types besides Static Stress part from it in a solve (simulation.Job): what
they write into CalculiX's input, how many times it runs, what is read back and what the study
keeps. The rules and the sentences are in simulation_studies_core.py (no FreeCAD, no Qt).

A Job of such a study has a `side` (side_of): one object that lives as long as the job. The
model, the mesh, the constraints and the loads are made by the job as for a Static Stress study;
the side is asked at the places named in Side. What it does on the design runs in the job's
turns on the caller's thread, files are written and read in its background thread."""

import collections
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
    kinds = {"modal": Modal, "buckling": Buckling, "thermal": Heat, "thermal_stress": Heat}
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
    def contact_pairs(self, pairs):
        """(caller's thread) the contacts the mesh is cut apart at (simulation._contact_plan)."""
        return pairs

    def input_slices(self):
        """(caller's thread) turns that write the solver's input in place of the job's, or
        None."""
        return None

    def goes_on(self):
        """(caller's thread) a background read is done and the side goes on to another solve."""
        return False

    def columns(self, node_ids):
        """{property: values at the job's result nodes} the result object gets besides."""
        return {}

    def finish(self, done, rows, arrays):
        """What the type adds to the job's own result summary. rows: {body key: node rows}."""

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

        mesh = _sim().settings(job.study)["mesh"]
        curved = mesh["order"] == "parabolic" and mesh["curved"] and not job._straight

        def prepare():
            if curved:
                self.straighten()
            before(path)
            if job._spooles:
                _sim()._use_spooles(path)

        job._background(
            [_sim()._binary("ccx"), "-i", name], "solve", env=job._solve_env, before=prepare
        )

    def straighten(self):
        """(background) the mesh's curved elements that turned inside out made straight: in the
        mesh itself, since every solve of the study and what is added up after it use it."""
        job = self.job
        if job._plain.curves is not None:
            return
        try:
            job._curved = sio.straighten_mesh(job._plain) + (None,)
        except Exception as exc:
            job._curved = (0, 0, str(exc))

    def failed(self, output=None):
        """The solver stopped without a result: once more with SPOOLES or with a mesh of
        straight-sided elements, or the job stops with a sentence."""
        job = self.job
        if job._mesh_again_straight():
            return True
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
                    result.DisplacementLengths = ((row["vectors"] ** 2).sum(axis=1) ** 0.5).tolist()
                    yield
                for name, values in (row.get("columns") or {}).items():
                    if name not in result.PropertiesList:
                        result.addProperty("App::PropertyFloatList", name, "Fission180", "per node")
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
            "safety_basis": None,
            "words": [],  # (what the results mean: simulation_studies_core.headline)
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
        for text in _half_model(self.job.study, self.kind, self.job._cases[self.job._case_index]):
            self.note(text)  # (with the numbers too, and in the report)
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
        done = self.summary({"modes": rows, "notes": list(job.notes), **self.words(rows)})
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
        """What the modes mean and what else the summary keeps."""
        return {}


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
        self.sums = cards["sums"]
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
        sio.write_input(path, plain, materials, [], None, extra, self.job._cancelled_check)

    def mass_cards(self, plain, extra):
        """The point masses: a node with the mass at its place, that goes where the faces it is
        on go as a whole (moving and turning)."""
        if not self.masses:
            return ""
        job = self.job
        node = max(plain.nodes) + 1 + len(self.sums)
        element = max(plain.volumes) + 1
        connectors = job._connectors
        if connectors is not None:
            node, element = connectors.next_node, connectors.next_element
        held = {(n, dof + 1) for n, row in (extra.get("spc") or {}).items() for dof in row} | {
            (n, dof) for n in job._equation_nodes for dof in (1, 2, 3)
        }
        held |= {(n, dof) for n in job._held for dof in (1, 2, 3)}
        lines, rows, big = ["** Fission 180: point masses"], [], []
        on = collections.Counter(n for mass in self.masses for n in mass[3])
        shared = {n for n, count in on.items() if count > 1}
        for number, (label, mass, place, nodes, weights) in enumerate(self.masses, 1):
            lines += ["*NODE", "%d,%.13g,%.13g,%.13g" % ((node,) + place)]
            name = "SFMASS%d" % number
            lines += ["*ELEMENT,TYPE=MASS,ELSET=%s" % name, "%d,%d" % (element, node)]
            lines += ["*MASS,ELSET=%s" % name, "%.10g" % mass]
            points = [plain.nodes[n] for n in nodes]
            moves, _turns = xcore.average_terms(nodes, points, weights, place)
            if len(nodes) > xcore.MANY_TIED and not shared.intersection(nodes):
                big.append((nodes, points, moves, [[(node, k + 1, -1.0)] for k in range(3)]))
            else:
                rows += [(label, moves[k] + [(node, k + 1, -1.0)]) for k in range(3)]
            node, element = node + 1, element + 1
        for nodes, points, moves, tails in big:
            split = xcore.small_sums(nodes, points, moves, held, node, tails)
            if split is None:
                rows += [("", moves[k] + tails[k]) for k in range(3)]
                continue
            lines += ["*NODE"] + ["%d,%.13g,%.13g,%.13g" % ((n,) + p) for n, p in split[0]]
            for terms in split[1]:
                lines += xcore.equation(terms)
            node += len(split[0])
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
            "words": rules.modal_sentences(rows, self.low, self.high),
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
        self.low = None  # the first factor, looked for a second time
        self.tries = 0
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

    def _steps(self, f, steps):
        """The buckling steps: one per (what the loads are multiplied by, how many modes,
        whether their shapes are written)."""
        _plain, _materials, faces, gravity, extra = self.deck
        for number, (s, count, shapes) in enumerate(steps):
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

    def _deck(self, path, steps):
        plain, materials, _faces, gravity, extra = self.deck
        extra = dict(extra, write_steps=lambda f: self._steps(f, steps))
        sio.write_input(path, plain, materials, [], gravity, extra, self.job._cancelled_check)

    def _scan(self, path):
        self._deck(path, [(self.scale, 1, False), (-self.scale, 1, False)])

    def _solve(self, path):
        # (among tiny loads CalculiX can miss the first factor, 112 in place of 72: it is looked
        # for again a little below the one it found)
        steps = [(self.scan / rules.BELOW, 1, False)]
        if self.reverse is not None:
            steps.append((-self.reverse / rules.BELOW, 1, False))
        self._deck(path, steps + [(self.scale, self.asked, True)])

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
        size = self.stress, self.youngs
        if len(steps) > 1:
            self.low = rules.first_factor(steps[0], self.scan / rules.BELOW, *size)
        if len(steps) > 2:
            back = rules.first_factor(steps[1], self.reverse / rules.BELOW, *size)
            self.reverse = min(self.reverse, back or self.reverse)
        shapes = self.read_shapes(len(rows))
        by_mode = {r["mode"]: s for r, s in zip(rows, shapes)}
        found = rules.load_factors(rows, self.scale, self.stress, self.youngs)
        self.sets = [
            {"number": k, "mode": mode, "factor": factor, "shape": self.normal(by_mode[mode])}
            for k, (mode, factor) in enumerate(found, 1)
        ]
        self.ready = True

    def slices(self):
        found = [f for f in (self.low, self.sets[0]["factor"] if self.sets else None) if f]
        if found and self.tries < rules.MOST_TRIES:
            first = min(found)
            if not self.sets or not all(rules.agrees(first, f) for f in found + [self.scan]):
                self.tries += 1  # (solved again round the smallest)
                self.scan, self.scale = first, first / rules.FIRST_FACTOR
                self.ready = False
                message = "Solving again: the first load factor is %s" % core.fmt(first)
                self.run("SimBuckle%d" % (2 + self.tries), message, self._solve)
                return
        if not self.sets:
            raise SimulationError(rules.NO_MODES)
        yield from super().slices()

    def words(self, rows):
        words = rules.buckling_sentences(rows, self.reverse, self.stress, self.yields)
        first = rows[0]["factor"]
        other = min(self.scan, self.low or self.scan)
        if not rules.agrees(first, other):
            words.insert(1, rules.DISAGREE % (core.fmt(first), core.fmt(other)))
        from . import simulation_balance

        said = simulation_balance.sentence(self.more.get("balance"))
        if said:
            words.append(said)
        return dict(self.more, words=words, reversed_factor=self.reverse, yields_at=self.yields)


class Heat(Side):
    """Thermal: the steady temperatures. Thermal Stress: those first, then the static solve with
    them on every node."""

    def __init__(self, job):
        super().__init__(job)
        self.phase = "heat"
        self.conducts = {}  # study material -> its conductivity, W/(m K)
        self.rows = []  # what each thermal load gives (simulation_studies_core.heat_balance)
        self.temps = self.flux = self.slope = None  # °C, kW/m2, °C/mm per node of node_ids
        self.at = {}  # node -> its row
        self.warm = []  # [(label, °C, um/(m K))] of the bolts
        self.paths = []  # the bolts heat goes through (simulation_extras.heat_bolts)
        self.unsure = False  # (glue across a gap at a kept temperature: its heat is not known)

    def contact_pairs(self, pairs):
        # (heat passes wherever two bodies touch, whatever their contact, except No Contact; the
        # static solve of Thermal Stress needs them all)
        if self.kind == "thermal":
            return [p for p in pairs if p["type"] == "no_contact"]
        return pairs

    def failed(self, output=None):
        if self.phase == "heat" and rules.cannot_settle(self.job._output):
            raise SimulationError(rules.NOT_SETTLED)
        return super().failed(output)

    # -- the temperatures
    def input_slices(self):
        return self._heat_slices() if self.phase == "heat" else None

    def _heat_slices(self):
        job, sim = self.job, _sim()
        study, plain, model = job.study, job._plain, job._model_shape
        t = time.time()
        job.slice_step = "input: heat"
        mesh = sim._MeshData(job._mesh.FemMesh, plain.groups, plain)
        zero = rules.KELVIN
        fixed, owner, films, glows, sources, sets, bodies_heat = {}, {}, [], [], {}, {}, []
        self.watts = {}  # label -> W put in
        open_faces = {
            "Face%d" % k for k, solids in sim._face_solids(model).items() if len(solids) == 1
        }
        references = []
        given = {}  # item -> the faces of the model it is on itself (not by its whole body)
        for item in sim.items(study, "load"):
            if not item.Suppressed and sim.is_thermal(item):
                kind = sim.item_data(item)["kind"]
                given[item.Name] = kind, {s for s in job._subs[item.Name] if s.startswith("Face")}
        for item in sim.items(study, "load"):
            if item.Suppressed or not sim.is_thermal(item):
                continue
            data = sim.item_data(item)
            kind, opts = data["kind"], core.options("load", data["kind"], data["options"])
            subs = job._subs[item.Name]
            if kind == "applied_temperature":
                nodes = []
                for sub in subs:
                    nodes += mesh.nodes_of(model, sub)
                if not nodes:
                    raise SimulationError(
                        "%s found no mesh nodes on what it is on: make the mesh finer there."
                        % item.Label
                    )
                value, mine = opts["temperature"] + zero, []
                references.append(value)
                for node in sorted(set(nodes)):
                    if node in fixed:
                        if abs(fixed[node] - value) > 1e-9:
                            self._note(
                                rules.TEMPERATURES_AGREE % (owner[node], item.Label, owner[node])
                            )
                        continue
                    fixed[node], owner[node] = value, item.Label
                    mine.append(node)
                sets["SHT%d" % (len(sets) + 1)] = (item.Label, mine)
            elif kind in ("convection", "radiation"):
                faces = [s for s in subs if s in open_faces]
                whole = [int(s[5:]) for s in subs if s.startswith("Solid")]
                if whole:
                    # (its whole outside, but for what has a load of its own: the heated foot of a
                    # heat sink, a side in stronger wind)
                    others = set()
                    for name, (other, on) in given.items():
                        if other in ("applied_temperature", "heat_source", kind):
                            others |= on - (set(faces) if name == item.Name else set())
                    faces += [
                        s
                        for s in _outside_faces(model, whole)
                        if s in open_faces and s not in others and s not in faces
                    ]
                if not faces:
                    raise SimulationError(rules.COVERED % item.Label)
                ambient = opts["ambient"] + zero
                references.append(ambient)
                size = opts["film"] * 1e-3 if kind == "convection" else opts["emissivity"]
                surface = sim._mesh_on_faces(faces, model, plain, job._mesh)
                (films if kind == "convection" else glows).append(
                    (item.Label, surface, size, ambient)
                )
            else:
                groups = (
                    sim.map_pick_groups(item, model, job._owners) if opts["per_entity"] else [subs]
                )
                self.watts[item.Label] = 0.0
                for group in groups:
                    if kind == "internal_heat":
                        elements = []
                        for sub in group:
                            elements += sim._volumes_of_solid(
                                plain, job._mesh.FemMesh, model, int(sub[5:])
                            )
                        bodies_heat.append((item.Label, elements, opts["magnitude"]))
                        continue
                    self._spread(item, opts, group, mesh, model, sources)
            yield
        if not references:
            raise SimulationError(rules.NO_THERMAL_LOADS % core.study_type_title(self.kind))
        materials = self._conductivities()
        yield
        lines = ["**", "** Fission 180: node sets, contacts and the temperature it starts from"]
        self._contacts(lines, fixed)
        start = sum(references) / len(references)
        self._bolts(lines, mesh, model, start)
        for name, (_label, nodes) in sets.items():
            lines.append("*NSET,NSET=%s" % name)
            nodes = nodes + [n for n in self.twins if self.twins[n] in set(nodes)]
            for i in range(0, len(nodes), 16):
                lines.append(",".join(str(n) for n in nodes[i : i + 16]))
        lines += ["*INITIAL CONDITIONS, TYPE=TEMPERATURE", "Nall,%.13g" % start, "**"]
        self.heat = {
            "fixed": fixed,
            "films": films,
            "radiation": glows,
            "sources": sources,
            "sets": sets,
        }
        if self.kind == "thermal_stress":
            self._expansions()
        cancelled = job._cancelled_check

        def before(path):
            for key in ("films", "radiation"):
                self.heat[key] = [
                    (
                        label,
                        sorted(set(sio.element_faces(plain, elements) + found)),
                        size,
                        ambient,
                    )
                    for label, (elements, found), size, ambient in self.heat[key]
                ]
            for label, elements, heat in bodies_heat:
                shares = xcore.field_forces(
                    plain.nodes,
                    {e: plain.volumes[e] for e in elements},
                    {e: 1.0 for e in elements},
                    ([[0.0] * 3] * 3, [1.0, 0.0, 0.0]),
                    cancelled=cancelled,
                )
                self._add(label, {n: f[0] for n, f in shares.items()}, heat, sources)
            sio.write_input(
                path,
                plain,
                materials,
                [],
                None,
                {
                    "model": "\n".join(lines) + "\n",
                    "material": lambda row: "*CONDUCTIVITY\n%.13g\n" % row[1],
                    "write_steps": lambda f: sio.heat_step(f, self.heat),
                },
                cancelled,
            )

        job.timings["input"] = job.timings.get("input", 0.0) + time.time() - t
        job._solve_env = sim._solver_env()
        nodes = "{:,}".format(plain.node_count).replace(",", " ")
        job.stage = "solve"
        self.run(
            "SimHeat",
            "Solving %s nodes for %sthe temperatures with CalculiX"
            % (nodes, "" if self.kind == "thermal" else "stress: first "),
            before,
        )

    def _note(self, text):
        if text not in self.job.notes:
            self.job.notes.append(text)

    def _spread(self, item, opts, subs, mesh, model, sources):
        """A Heat Source on picks (one pick, or all of them together) as heat at the nodes."""
        sim = _sim()
        surfaces = [s for s in subs if s.startswith(("Face", "Edge"))]
        if surfaces:
            weights, _owner = sim._weights_on(mesh, model, surfaces)
        else:
            weights = {}
            for sub in subs:
                for node in mesh.nodes_of(model, sub):
                    weights[node] = 1.0
        if not sum(weights.values()) > 0:
            raise SimulationError(
                "%s found no mesh nodes on what it is on: make the mesh finer there." % item.Label
            )
        heat = opts["magnitude"]
        if opts["spread"] == "area":  # (W/m2 x mm2)
            heat = opts["flux"] * sum(weights.values()) * 1e-6
        self._add(item.Label, weights, heat, sources)

    def _add(self, label, weights, heat, sources):
        """`heat` W spread over nodes as their weights, added to `sources` (mW)."""
        whole = sum(weights.values())
        if not whole:
            raise SimulationError("%s: no mesh was found in the body it heats." % label)
        for node, weight in weights.items():
            sources[node] = sources.get(node, 0.0) + heat * 1000.0 * weight / whole
        self.watts[label] += heat

    def _conductivities(self):
        """[(name, W/(m K), None, None, volume ids or None)] per study material."""
        job, sim = self.job, _sim()
        groups = {}
        for index, body in enumerate(job._owners, 1):
            name, props, _source = sim.study_material(job.study, body)
            groups.setdefault((name, props["conductivity"]), []).append(index)
            self.conducts[name] = props["conductivity"]
        out = []
        for (name, value), indexes in groups.items():
            elements = None
            if len(groups) > 1:
                elements = []
                for index in indexes:
                    elements += sim._volumes_of_solid(
                        job._plain, job._mesh.FemMesh, job._model_shape, index
                    )
            out.append((name, float(value), None, None, elements))
        return out

    def _contacts(self, lines, fixed):
        """Heat passes where the mesh is cut apart (Thermal Stress: Separation, Sliding...) and
        across Offset Bonded gaps."""
        job = self.job
        self.twins = {}  # node -> the node its temperature is kept equal to
        for info in job._contact_info or ():
            if info["type"] == "no_contact":
                continue
            for node, twin in info["pairs"]:
                first, second = (twin, node) if twin not in fixed else (node, twin)
                if first in fixed or first in self.twins:
                    continue  # (both kept at a temperature)
                self.twins[first] = second
                lines += ["*EQUATION", "2", "%d,11,1.,%d,11,-1." % (first, second)]
        if job._offset and job._plain.groups.get("Face"):
            others = set()
            cards, counts = sio.tie_cards(job._plain, job._offset, fixed, set(self.twins), others)
            lines += cards
            self.unsure = bool(others & set(fixed))
            for label, count in counts:
                if not count and self.kind == "thermal":
                    self._note(
                        "Offset Bonded %s: no faces within the search distance were found, so no "
                        "heat passes there." % label
                    )

    def _bolts(self, lines, mesh, model, start):
        """Heat goes through the shank of each Bolt Connector (simulation_extras_core.conductor)."""
        job = self.job
        self.paths = []
        if self.kind != "thermal_stress":
            return  # (a Thermal study has no connectors)
        case = job._cases[job._case_index]
        node, element = max(job._plain.nodes) + 1, max(job._plain.volumes) + 1
        for number, path in enumerate(
            _extras().heat_bolts(job.study, case, mesh, model, job._subs), 1
        ):
            cards, own = xcore.conductor(
                path["ends"], path["places"], path["conductance"], node, element, "SFHB%d" % number
            )
            lines += cards + ["%d,%.13g" % (n, start) for n in own]
            node, element = node + 8, element + 1
            self.paths.append(path)

    def solved(self):
        job = self.job
        if self.phase != "heat":
            return False
        if not self.ran_well(".frd"):
            return self.failed()
        job._curved_note()
        job.stage, job.message = "results", "Reading the temperatures"
        job._background_call(self._read, "results")
        return True

    def _read(self):
        import numpy as np

        job = self.job
        plain, zero = job._plain, rules.KELVIN
        found = {}
        for name, _step, ids, values in sio.read_fields(
            self.base(job._input + ".frd"), ("NDTEMP", "FLUX"), job._cancelled_check
        ):
            found[name] = (ids, values)  # (the last increment's)
        if "NDTEMP" not in found or "FLUX" not in found:
            raise SimulationError("the solver's result file has no temperatures.")
        used = set()
        for nodes in plain.volumes.values():
            used.update(nodes)
        ids, temps = found["NDTEMP"]
        keep = [k for k, n in enumerate(ids) if n in used]
        self.node_ids = [ids[k] for k in keep]
        kelvin = temps[keep][:, 0]
        if not np.isfinite(kelvin).all() or (kelvin < -1.0).any():
            wrong = SimulationError(
                rules.TOO_COLD if np.isfinite(kelvin).all() else rules.NOT_SETTLED
            )
            wrong.whole = True
            raise wrong
        self.at = {n: k for k, n in enumerate(self.node_ids)}
        self.temps = kelvin - zero
        ids, flux = found["FLUX"]
        rows = {n: k for k, n in enumerate(ids)}
        self.flux = flux[[rows[n] for n in self.node_ids]][:, :3]  # (mW/mm2 = kW/m2)
        rise = sio.slopes(plain, self.node_ids, self.temps, job._cancelled_check)
        self.slope = np.sqrt((rise * rise).sum(axis=1))
        self.rows = self._heat_through(dict(zip(self.node_ids, kelvin.tolist())))
        if self.kind == "thermal":
            self.ready = True
        else:
            self.phase = "read"

    def _heat_through(self, kelvin):
        """[{"label", "kind", "watts"}] of what every thermal load gives or takes."""
        import numpy as np

        plain, heat = self.job._plain, self.heat
        out, there = [], dict(heat["sources"])  # node -> mW that loads put in there
        for key, kind in (("films", "convection"), ("radiation", "radiation")):
            for label, faces, size, ambient in heat[key]:
                if kind == "convection":
                    law = lambda t, h=size, a=ambient: h * (a - t)  # noqa: E731
                else:
                    law = lambda t, e=size, a=ambient: (  # noqa: E731
                        e * core.STEFAN_BOLTZMANN * (a**4 - np.maximum(t, 0.0) ** 4)
                    )
                shares, total = sio.face_heat(plain, faces, kelvin, law)
                for node, value in shares.items():
                    there[node] = there.get(node, 0.0) + value
                out.append({"label": label, "kind": kind, "watts": total / 1000.0})
        for path in self.paths:
            means = [
                sum(kelvin[n] * w for n, w in end.items()) / sum(end.values())
                for end in path["ends"]
            ]
            path["watts"] = path["conductance"] * (means[0] - means[1])  # (head to nut)
            for end, sign in zip(path["ends"], (-1.0, 1.0)):
                for n, w in end.items():
                    share = sign * path["watts"] * 1000.0 * w / sum(end.values())
                    there[n] = there.get(n, 0.0) + share
        out += [
            {"label": label, "kind": "source", "watts": watts}
            for label, watts in self.watts.items()
        ]
        totals = rules.heat_totals(self.text()) if heat["sets"] else {}
        for name, (label, nodes) in heat["sets"].items():
            mine = set(nodes)
            mine |= {n for n, other in self.twins.items() if other in mine}
            given = totals.get(name.upper(), 0.0) - sum(there.get(n, 0.0) for n in mine)
            out.append({"label": label, "kind": "applied_temperature", "watts": given / 1000.0})
        order = {i.Label: k for k, i in enumerate(_sim().items(self.job.study, "load"))}
        return sorted(out, key=lambda r: order.get(r["label"], 0))

    # -- the results
    def _columns(self):
        return {
            "temperature": self.temps,
            "heat_flux_x": self.flux[:, 0],
            "heat_flux_y": self.flux[:, 1],
            "heat_flux_z": self.flux[:, 2],
            "gradient": self.slope,
        }

    def _stats(self):
        import numpy as np

        columns = self._columns()
        size = np.sqrt((self.flux * self.flux).sum(axis=1))
        return self.stats_of({**columns, "heat_flux": size})

    def _body_row(self, rows):
        return {
            "temperature_min": float(self.temps[rows].min()),
            "temperature_max": float(self.temps[rows].max()),
            "heat_flux_max": float((self.flux[rows] ** 2).sum(axis=1).max() ** 0.5),
        }

    def _with_conductivity(self, rows):
        """The conductivity the solve used in each body's row."""
        for row in rows.values():
            row["conductivity"] = self.conducts.get(row.get("material"))
        return rows

    def _balance(self):
        heat = rules.heat_balance(self.rows)
        heat["ok"] = heat["ok"] or self.unsure
        return heat

    def slices(self):
        """The results of a Thermal study."""
        job, sim = self.job, _sim()
        yield from self.result_objects(
            [
                {
                    "case": sim.FIRST_CASE,
                    "label": "",
                    "columns": {
                        sim.HEAT_PROPS[key]: values.tolist()
                        for key, values in self._columns().items()
                    },
                }
            ]
        )
        done = self.summary(
            {
                "stats": self._stats(),
                "bodies": self._with_conductivity(self.body_rows(self._body_row)),
                "heat": self._balance(),
                "notes": list(job.notes),
            }
        )
        yield
        sim._save(job.study, sim.RESULT_PROP, done)
        job.summary = sim.summary(job.study)
        log(
            "simulation %s solved: %d nodes. %s"
            % (job.study.Label, done["mesh"]["nodes"], " ".join(rules.heat_sentences(done)))
        )
        job.keep_run()

    # -- Thermal Stress: the static solve with the temperatures
    def goes_on(self):
        if self.phase != "read":
            return False
        self.phase = "stress"
        self.job.stage, self.job.message = "input", "Writing the solver input"
        return True

    def _expansions(self):
        """The thermal expansion (1/K) of each study material, by its name."""
        sim, study = _sim(), self.job.study
        self.free = float(sim.settings(study)["stress_free"])
        self.growth = {}
        for body in self.job._owners:
            name, props, _source = sim.study_material(study, body)
            self.growth[name] = float(props["expansion"]) * 1e-6

    def write(self, path, plain, materials, faces, gravity, extra):
        zero = rules.KELVIN
        free = self.free + zero
        extra = dict(
            extra,
            model=extra["model"] + "*INITIAL CONDITIONS, TYPE=TEMPERATURE\nNall,%.13g\n" % free,
            expansion=lambda row: "*EXPANSION, ZERO=%.13g\n%.13g\n" % (free, self.growth[row[0]]),
            step="*TEMPERATURE\n"
            + "".join(
                "%d,%.13g\n" % (n, t + zero) for n, t in zip(self.node_ids, self.temps.tolist())
            ),
        )
        connectors = self.job._connectors
        # (the nodes that are not the mesh's need a temperature too)
        own = self.sums + (connectors.nodes if connectors is not None else [])
        extra["model"] += "".join("%d,%.13g\n" % (n, free) for n, _p in own)
        super().write(path, plain, materials, faces, gravity, extra)

    def cards(self, cards):
        """A warm bolt gets longer, by the temperature it has: the middle between the faces under its
        head and its nut (simulation_extras.bolt_offset)."""
        connectors = cards["connectors"]
        self.sums = cards["sums"]
        self.warm = []
        for bolt in connectors.bolts if connectors is not None else ():
            ends = [
                sum(self.temps[self.at[n]] * w for n, w in weights.items()) / sum(weights.values())
                for weights in bolt["under"]
            ]
            warm = float(sum(ends)) / 2.0
            grows = core.BOLT_EXPANSION[bolt["material"]]
            longer = grows * 1e-6 * (warm - self.free) * bolt["length"]
            _extras().bolt_offset(bolt, 0, -longer, cards["loads"])
            self.warm.append((bolt["label"], warm, grows))

    def columns(self, node_ids):
        sim = _sim()
        rows = [self.at[n] for n in node_ids]
        return {sim.HEAT_PROPS[key]: values[rows] for key, values in self._columns().items()}

    def finish(self, done, rows, arrays):
        import numpy as np

        done["type"] = self.kind
        done["stats"].update(self._stats())
        done["heat"] = self._balance()
        done["stress_free"] = self.free
        from . import simulation_results

        unit = simulation_results.heat_unit(self.job.doc)
        flows = {path["label"]: path["watts"] for path in self.paths}
        for label, warm, grows in self.warm:
            flow = flows.get(label, 0.0)
            ends = ("head", "nut") if flow >= 0 else ("nut", "head")
            told = rules.BOLT_HEAT % ((rules.watts(abs(flow), unit),) + ends)
            done["notes"].append(
                rules.WARM_BOLT % (label, rules.degrees(warm, unit), core.fmt(grows), told)
            )
        ids = arrays["old_node_ids"]
        for key, found in rows.items():
            if found and key in done["bodies"]:
                here = np.array([self.at[ids[k]] for k in found], dtype=np.int64)
                done["bodies"][key].update(self._body_row(here))
        self._with_conductivity(done["bodies"])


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
        if opts["preload"] and summary["bodies"] and not pushed and not on_mass:
            out.append(("warning", rules.PRELOAD_NEEDS_LOADS))
        elif not opts["preload"] and pushed:
            out.append(("warning", rules.LOADS_IGNORED))
        elif not opts["preload"] and on_mass:
            out.append(("warning", rules.GRAVITY_IGNORED))
        low, high = opts["frequency_min"], opts["frequency_max"]
        if high and high <= low:
            out.append(("error", rules.RANGE_BACKWARDS % (rules.hz_text(high), rules.hz_text(low))))
    elif kind == "buckling" and summary["bodies"] and not pushed and not on_mass:
        out.append(("error", rules.BUCKLING_NEEDS_LOADS))
    if kind in rules.HEAT_STUDIES and summary["bodies"]:
        out += _heat_checks(study, kind, touching)
    if kind == "buckling" or opts["preload"]:
        out += [("warning", rules.ROUND_PRESSURE % label) for label in _on_round(study, case)]
    if kind in rules.MODE_STUDIES:
        out += [("warning", text) for text in _half_model(study, kind, case)]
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


def _outside_faces(model, solids):
    """The model's faces ("Face3") on the outside of its solids of these numbers: a closed hollow
    inside one has no air to cool it."""
    numbers = {}
    for k, face in enumerate(model.Faces, 1):
        numbers.setdefault(face.hashCode(), []).append((k, face))
    out = []
    for n in solids:
        for face in model.Solids[n - 1].OuterShell.Faces:
            out += [
                "Face%d" % k for k, own in numbers.get(face.hashCode(), ()) if own.isSame(face)
            ]
    return out


def _heat_checks(study, kind, touching):
    """What a thermal study's loads leave open: every part that is not joined to the others needs
    something that sets how hot it gets."""
    sim = _sim()
    active = [i for i in sim.items(study, "load") if not i.Suppressed and sim.is_thermal(i)]
    kinds = {i.Name: sim.item_data(i)["kind"] for i in active}
    settles = ("applied_temperature", "convection", "radiation")
    title = core.study_type_title(kind)
    if not any(k in settles for k in kinds.values()):
        return [("error", rules.NO_THERMAL_LOADS % title)]
    out = []
    for item in active:
        if kinds[item.Name] in sim.SURFACES:
            for body, more in sim.new_faces(item):
                many = more != 1
                out.append(
                    (
                        "warning",
                        rules.MORE_FACES
                        % (body.Label, more, "s" if many else "", item.Label,
                           "they are" if many else "it is", item.Label),
                    )
                )
    set_on = set()  # {(body name, solid number)} with a load that settles its temperature
    solids = {}
    for body in sim.study_bodies(study):
        solids[body.Name] = (body, sim.simplify.shape_of(study, body).Solids)
    shapes = {}
    for item in active:
        if kinds[item.Name] not in settles:
            continue
        for obj, names, _moved in sim.resolve_picks(item):
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            if body is None or body.Name not in solids:
                continue
            own = solids[body.Name][1]
            for name in names:
                if len(own) == 1 or not name:
                    set_on |= {(body.Name, k) for k in range(len(own))}
                    continue
                element = sim._global_once(obj, shapes).getElement(name.split(".")[-1])
                set_on |= {
                    (body.Name, k)
                    for k, solid in enumerate(own)
                    if element.distToShape(solid)[0] <= 1e-5
                }
    links = [(a.Name, b.Name) for a, b, contact in touching if contact != "no_contact"]
    links += [(name, name) for name, (_body, own) in solids.items() if len(own) > 1]
    for item in sim.items(study, "constraint") if kind == "thermal_stress" else ():
        if not item.Suppressed and sim.item_data(item)["kind"] == "bolt_connector":
            ends = []  # (heat goes through a bolt)
            for obj, _sub in sim._picks(item.References):
                body = obj if bodies.is_body(obj) else bodies.body_of(obj)
                if body is not None and body.Name in solids:
                    ends.append(body.Name)
            if len(set(ends)) == 2 and all(len(solids[n][1]) == 1 for n in ends):
                links.append(tuple(ends))
    joined = []
    for a, b in links:
        for i, one in enumerate(solids[a][1]):
            for k, other in enumerate(solids[b][1]):
                if a == b and k <= i:
                    continue
                alone = len(solids[a][1]) == len(solids[b][1]) == 1
                if alone or one.distToShape(other)[0] <= 1e-5:
                    joined.append(((a, i), (b, k)))
    grown = True
    while grown:
        grown = False
        for one, other in joined:
            if (one in set_on) != (other in set_on):
                set_on |= {one, other}
                grown = True
    for name, (body, own) in solids.items():
        left = [k for k in range(len(own)) if (name, k) not in set_on]
        if left:
            label = body.Label if len(left) == len(own) else "a separate piece of %s" % body.Label
            out.append(("error", rules.NO_WAY_OUT % label))
    if kind == "thermal" and not any(k in ("heat_source", "internal_heat") for k in kinds.values()):
        given = set()
        for item in active:
            opts = core.options("load", kinds[item.Name], sim.item_data(item)["options"])
            given.add(round(opts.get("temperature", opts.get("ambient", 0.0)), 6))
        if len(given) == 1:
            unit = "°C"
            try:
                from . import simulation_results

                unit = simulation_results.heat_unit(study.Document)
            except Exception:
                pass
            out.append(("warning", rules.SAME_EVERYWHERE % rules.degrees(given.pop(), unit)))
    return out


def _half_model(study, kind, case):
    """What a constraint that may be a symmetry plane hides from a study of modes."""
    words = ("swings", "frequency") if kind == "modal" else ("folds", "load factor")
    return [rules.HALF_MODEL % ((label,) + words) for label in _on_a_cut(study, case)]


def _on_a_cut(study, case):
    """The labels of the constraints that only keep flat faces in their plane, as a symmetry
    plane does: Frictionless, and Fixed or Prescribed Displacement in the face's normal alone."""
    sim, out = _sim(), []
    for item in sim.items(study, "constraint", case):
        data = sim.item_data(item)
        kind = data["kind"]
        if item.Suppressed or kind not in ("frictionless", "fixed", "displacement"):
            continue
        opts = core.options("constraint", kind, data["options"])
        held = [
            k for k, a in enumerate("xyz") if opts.get(a) is not None and opts.get(a) is not False
        ]
        if kind != "frictionless" and len(held) != 1:
            continue
        try:
            for obj, names, _moved in sim.resolve_picks(item):
                shape = bodies.global_shape(obj, copy=False)
                faces = [shape.getElement(n.split(".")[-1]) for n in names if "Face" in n]
                flat = [f for f in faces if sim._flat(f)]
                if kind != "frictionless":
                    flat = [f for f in flat if abs(f.normalAt(0, 0)[held[0]]) > 0.999]
                if flat:
                    out.append(item.Label)
                    break
        except Exception as exc:
            warn("simulation pre-check (symmetry): %s" % exc)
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
