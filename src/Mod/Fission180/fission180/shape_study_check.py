# SPDX-License-Identifier: LGPL-2.1-or-later
"""The check of a part made by Shape Optimization or Generative Design: an ordinary Static Stress study (Gmsh and
CalculiX, simulation.Job) with the same loads, constraints and material. No optimized part is called finished without it.

What was held and loaded is found on the new body by geometry: its faces (edges, corners) that lie on the old ones. Names of
faces are never compared.

- `Check(shape, setup)`: solves in a hidden throw-away document, in stages like simulation.Job (poll, cancel); nothing of
  the person's design is touched.
- `check_part(shape, setup)`: the same, waiting.
- `make_study(doc, body, setup)`: the visible study on a body of the design."""

import FreeCAD as App

from . import bodies, log, warn
from . import shape_study_core as score
from . import simulation_core as core

SimulationError = core.SimulationError
GONE = "%s: the face it was on is not in the new part, so it cannot be checked there."
PARTLY = "%s: only %d %% of its face is left in the new part; it carries the same total."
OTHER_SIZES = (2.0 / 3.0, 4.0 / 3.0)  # of the usual element size: tried when the mesher refuses a free-formed body
INSIDE = 0.58  # of the way round an edge: more material than this (210 degrees) is a sharp inside corner; a smooth edge has half
OTHER_SIZE = "The check could not be meshed with elements of %s mm; it was done with elements of %s mm."
NO_MESH = (
    "The check could not be meshed (tried elements of %s mm): the surface of the body has a bad spot. Try again with another "
    "Detail or a slightly different weight."
)


def _sim():
    from . import simulation

    return simulation


def on_shape(shape, element, index=None):
    """The names of the shape's faces (edges, corners) that lie on `element` (a Part face, edge or corner)."""
    sim = _sim()
    names = []
    kind = {"Face": "faces", "Edge": "edges", "Vertex": "vertices"}[element.ShapeType]
    sim._map_element(element, kind, index or sim._model_index(shape), names)
    return names


def make_study(doc, body, setup, label=None, kind="static_stress", element_size=0.0):
    """(study, [notes]) a Static Stress study of `body` with the setup's loads, constraints, load cases and material (the
    caller has the undo step)."""
    sim = _sim()
    study = sim.create_study(doc, kind, label, [body])
    if setup.key:
        sim.set_study_material(study, body, setup.key)
    if setup.basis != sim.body_basis(study, body):
        sim.set_settings(study, {"safety_basis": setup.basis})
    if element_size > 0:
        sim.set_settings(study, {"mesh": {"size_mm": float(element_size)}})
    shape = bodies.global_shape(body, copy=False)
    index = sim._model_index(shape)
    notes, ids = [], {}
    for number, row in enumerate(setup.cases):
        if number == 0:
            ids[row["id"]] = sim.load_cases(study)[0]["id"]
            if len(setup.cases) > 1:
                sim.rename_load_case(study, ids[row["id"]], row["label"])
        else:
            ids[row["id"]] = sim.add_load_case(study, row["label"])
        pull = row["pull"]
        size = sum(c * c for c in pull) ** 0.5 if pull else 0.0
        if size > 0:
            sim.set_case_gravity(study, ids[row["id"]], {"on": True, "direction": [c / size for c in pull], "g": size})
    for item in setup.items:
        groups = [(e, on_shape(shape, e, index)) for e in item["elements"]]
        for element, names in groups:
            if not names:
                raise SimulationError(GONE % item["label"])
            if element.ShapeType == "Face":
                left = sum(shape.getElement(n).Area for n in names) / max(element.Area, 1e-12)
                if left < 0.98:
                    notes.append(PARTLY % (item["label"], round(100.0 * left)))
        opts = dict(item["options"])
        if opts.get("per_entity") and any(len(names) > 1 for _e, names in groups):
            opts["per_entity"] = False  # (a face in two pieces is still one face: one load for each)
            sets = [names for _e, names in groups]
        else:
            sets = [[n for _e, names in groups for n in names]]
        for names in sets:
            names = list(dict.fromkeys(names))
            sim.add_item(study, item["category"], item["kind"], [(body, names)], opts, None, ids[item["case"]])
    sim.set_active_case(study, ids[setup.cases[0]["id"]])
    return study, list(dict.fromkeys(notes))


def inside_corner(shape, point, near=0.5):
    """True when `point` ([x, y, z], or None) lies within `near` mm of a sharp inside edge of the shape: the material goes more
    than INSIDE of the way round it. The stress there has no true highest value: every finer mesh finds a higher one."""
    import math

    if point is None or shape is None:
        return False
    spot = App.Vector(*point)
    if not shape.BoundBox.isValid() or not shape.Solids:
        return False
    import Part

    corner = Part.Vertex(spot)
    for edge in shape.Edges:
        box = edge.BoundBox
        box.enlarge(near)
        if edge.Degenerated or edge.Length < 1e-6 or not box.isInside(spot):
            continue
        far, pairs, _info = edge.distToShape(corner)
        if far > near:
            continue
        middle = pairs[0][0]
        try:
            along = edge.tangentAt(edge.Curve.parameter(middle))
        except Exception:
            continue
        across = along.cross(App.Vector(1, 0, 0) if abs(along.x) < 0.9 else App.Vector(0, 1, 0)).normalize()
        other = along.cross(across).normalize()
        # (an end of the edge is a corner of three faces: a step inwards is looked at)
        first, last = edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)
        small = min(0.05, edge.Length / 20.0)
        for end, way in ((first, 1.0), (last, -1.0)):
            if (middle - end).Length < 2 * small:
                middle = middle + along * (2 * small * way)
        angles = [2 * math.pi * (k + 0.5) / 24 for k in range(24)]
        full = sum(shape.isInside(middle + (across * math.cos(a) + other * math.sin(a)) * small, 1e-7, False) for a in angles)
        if full / 24.0 > INSIDE:
            return True
    return False


def numbers(study):
    """What a solved Static Stress study says: {"safety", "movement" mm, "stress" MPa, "at", "cases": [...]}: the worst
    of its load cases."""
    sim = _sim()
    rows = []
    for case in sim.load_cases(study):
        stats = (sim.summary(study, case["id"]) or {}).get("stats") or {}
        rows.append({
            "id": case["id"],
            "label": case["label"],
            "safety": (stats.get("safety") or {}).get("min"),
            "movement": (stats.get("displacement") or {}).get("max"),
            "stress": (stats.get("von_mises") or {}).get("max"),
            "at": (stats.get("von_mises") or {}).get("max_at"),
        })
    worst = max(rows, key=lambda r: r["stress"] or 0.0)
    known = [r["safety"] for r in rows if r["safety"] is not None]
    return {
        "safety": min(known) if known else None,
        "movement": max((r["movement"] or 0.0) for r in rows),
        "stress": worst["stress"],
        "at": worst["at"],
        "cases": rows,
    }


class Check:
    """One check, in stages: poll() until it is not "running" (a timer, the caller's thread); the slow programs run in
    the background. result: numbers() with "mass" (kg), "volume" (mm3), "notes" and "seconds"."""

    def __init__(self, shape, setup, element_size=0.0):
        self.shape, self.setup, self.element_size = shape, setup, element_size
        self.state, self.message, self.result = "running", "Preparing the check", None
        self.notes = []
        self.sizes = list(OTHER_SIZES)  # still to try when the mesher refuses
        self.usual = 0.0  # mm: the size the first try had
        self.refused = ""  # what the mesher said to the first try
        self.job = self._doc = None

    @property
    def share(self):
        return 1.0 if self.state == "done" else (self.job.progress if self.job is not None else 0.0)

    @property
    def busy(self):
        """The background thread that works now, or None."""
        thread = getattr(self.job, "_thread", None)
        return thread if thread is not None and thread.is_alive() else None

    def _start(self):
        import Part

        from . import insert

        design = App.ActiveDocument
        active = design.Name if design is not None else None
        doc = App.newDocument("Fission180ShapeCheck", "check", True, True)
        self._doc = doc.Name
        try:
            insert.same_units(doc, design)
            base = doc.addObject("Part::Feature", "Part")
            plain = Part.Shape()  # (without the design's names of its faces: they mean nothing here)
            plain.importBrepFromString(self.shape.exportBrepToString())
            base.Shape = plain
            body = doc.addObject("PartDesign::Body", "Body")
            body.BaseFeature = base
            doc.recompute()
            if self.setup.card is not None:
                body.ShapeMaterial = self.setup.card
            study, self.notes = make_study(doc, body, self.setup, element_size=self.element_size)
            self.usual = self.usual or _sim()._global_size(study, self.shape)
            self.job = _sim().Job(study)
        finally:
            insert.restore_active_document(active)

    def poll(self):
        if self.state != "running":
            return self.state
        try:
            if self.job is None:
                self._start()
                return self.state
            state = self.job.poll()
            self.message = self.job.message
            if state == "running":
                return self.state
            if state == "failed" and self._again():
                return self.state
            if state == "done":
                study = self.job.study
                self.result = dict(numbers(study), volume=self.shape.Volume)
                self.result["mass"] = self.shape.Volume * float(self.setup.material.get("density") or 0.0) * 1e-9
                self.result["notes"] = self.notes + self._worth_saying()
                if self.refused:
                    self.result["notes"].append(OTHER_SIZE % (score.fmt(self.usual, 2), score.fmt(self.element_size, 2)))
                self.result["element"] = self.element_size  # (0: the usual size)
                self.result["usual"] = self.usual
                self.result["seconds"] = round(self.job.elapsed, 1)
                mesh = (self.job.summary or {}).get("mesh") or {}
                self.result["nodes"] = mesh.get("nodes")
            self._end(state, NO_MESH % self._sizes_said() if self.refused and state == "failed" else self.job.message)
        except SimulationError as exc:
            self._end("failed", str(exc))
        except Exception as exc:
            warn("shape check: %s" % exc)
            self._end("failed", "The check failed: %s" % exc)
        return self.state

    def _again(self):
        """After a try that failed: True when the mesher refused the body and another element size is tried."""
        said = self.job.message
        if "could not mesh" not in said:
            self.refused = ""  # (with another size it was meshed, and something else went wrong)
            return False
        log("shape check: no mesh with elements of %.3g mm: %s" % (self.element_size or self.usual, said))
        self.refused = self.refused or said
        if not self.sizes:
            return False
        self._close()
        self.element_size = self.usual * self.sizes.pop(0)
        self.job, self.message = None, "Meshing again with elements of %s mm" % score.fmt(self.element_size, 2)
        return True

    def _sizes_said(self):
        tried = [1.0] + [f for f in OTHER_SIZES if f not in self.sizes]
        return ", ".join(score.fmt(self.usual * f, 2) for f in tried)

    def _end(self, state, message):
        self.state, self.message = state, message
        self._close()
        self.job = None if state != "done" else self.job
        log("shape check %s: %s" % (state, message))

    def _close(self):
        """The scratch document goes."""
        name, self._doc = self._doc, None
        if name and name in App.listDocuments():
            from . import insert

            design = App.ActiveDocument
            active = design.Name if design is not None and design.Name != name else None
            try:
                App.closeDocument(name)
            except Exception as exc:
                warn("shape check: %s" % exc)
            insert.restore_active_document(active)

    def cancel(self):
        """Stops Gmsh or CalculiX and closes the scratch document."""
        if self.state != "running":
            return
        job = self.job
        if job is not None:
            job.cancel()
            thread = job._thread
            if thread is not None:
                thread.join(20.0)
            job.poll()
        self._end("cancelled", "Cancelled.")

    def _worth_saying(self):
        """The solve's notes. A few stretched elements in a free-formed body are nothing a person can or need do something
        about; many are."""
        mesh = (self.job.summary or {}).get("mesh") or {}
        few = int(mesh.get("over_limit") or 0) * 50 < int(mesh.get("elements") or 0)
        return [n for n in self.job.notes if not (few and "mesh elements are stretched" in n)]

    def wait(self, timeout=None):
        import time

        end = None if timeout is None else time.time() + timeout
        while self.poll() == "running":
            if end is not None and time.time() > end:
                self.cancel()
                self.state, self.message = "failed", "The check took longer than %d s." % timeout
            elif self.busy is not None:
                self.busy.join(0.05)
        return self.state


def check_part(shape, setup, element_size=0.0, timeout=None):
    """Check.result, waiting; raises SimulationError with a sentence when the part cannot be checked."""
    check = Check(shape, setup, element_size)
    if check.wait(timeout) != "done":
        raise SimulationError(check.message)
    return check.result
