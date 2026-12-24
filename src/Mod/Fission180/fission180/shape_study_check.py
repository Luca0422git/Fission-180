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
OTHER_SIZES = (0.85, 2.0 / 3.0, 4.0 / 3.0)  # of the usual element size: tried when the mesher refuses a free-formed body
INSIDE = 0.58  # of the way round an edge: more material than this (210 degrees) is a sharp inside corner; a smooth edge has half
OTHER_SIZE = "The check could not be meshed with elements of %s mm; it was done with elements of %s mm."
# The stress at the rim of what is held rigidly may be no real number (see Check.judged). Measured with holes of 2, 4 and 10 mm radius
# and with a flat held end, each on five meshes (docs/fission180/dev/bench/generative-3.md, next/bench), elements at the rim halved:
# it settled within 1.5 % where the load lies in the plate's plane, and grew by 23 % and more, each time, where it goes across. Loads
# between the two are between them, so it goes over gradually: with one limit a plate loaded at 30 degrees got a better number
# than at 20. Not measured: moments, twist, two holes that share a load, plates that are not 10 mm thick.
RIM_PART = 0.1  # the elements at a rim: this part of the hole's radius, or of the flat held face's smaller side
RIM_LEAST = 0.05  # mm: no smaller than this
RIM_BAND, RIM_BAND_FLAT = 2.5, 2.0  # of these elements: what is nearer to a rim that does not settle does not count
RIM_SETTLED, RIM_GROWS = 1.10, 1.20  # times higher with elements half as big: up to the first it counts, from the second on it does not
RIM_AWAY = 1.5  # times lower than elsewhere, with the big elements: no finer mesh makes it the highest (it grew by 1.35 at most)
RIM_NEXT = 2.0  # the elements get this much bigger one after the other away from the rim (a study's usual 1.5 took 112,000 nodes for 8 rims)
RIM_NODES = 70  # about so many nodes come with each element along a rim (measured: 61 to 67)
RIM_MOST = 40000  # nodes the rims may add; above it their elements, and with them the band, are bigger
# Free-formed bodies get a few elements without any height from the mesher (measured: 0.00008 of an even one). A second pass of
# Gmsh lifts the worst to about 0.003; a peak that still sits on one that is flatter than FLAT is no answer.
SMOOTH_PROP = "SimMeshSmooth"  # on the check's study: that pass (simulation.py reads it)
FLAT = 0.001  # of the volume of an even element with the same longest side
FLAT_AGAIN = 0.85  # of the element size, once more
FLAT_NOTE = (
    "The highest stress%s sits on an element of the mesh that has next to no height, in two meshes: the number is rough. The higher "
    "stress of the two counts."
)
RIGID = ("fixed", "pin", "displacement")  # (a Frictionless face lets the material slide: no such peak on a flat one)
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


def _rim_size(face):
    """(mm: the elements at the rim of a held face, how many of them wide its band is)."""
    if face.Surface.TypeId == "Part::GeomCylinder":
        return RIM_PART * face.Surface.Radius, RIM_BAND
    half = 0.5 * sum(e.Length for e in face.Edges if not e.Degenerated)
    # (the smaller side of the rectangle with this area and this way round: right for a ring and an L as well)
    return RIM_PART * 0.5 * (half - max(half * half - 4.0 * face.Area, 0.0) ** 0.5), RIM_BAND_FLAT


def rims(shape, setup, usual=0.0):
    """Where the rigid holds of the setup stop on `shape`: [{"label", "face" (whose rim it is), "name" and "element" (an edge or a
    corner), "size" (mm: of the elements it needs), "band" (mm)}]. usual: the study's element size.

    The rim only, not the whole held face: a section that is too weak right at the hold counts whatever the rim does."""
    from . import seam_edges

    index = _sim()._model_index(shape)
    faces, seen, known = {}, {}, {}
    for item in setup.items:
        if item["category"] != "constraint" or item["kind"] not in RIGID:
            continue
        for element in item["elements"]:
            for name in on_shape(shape, element, index):
                if name.startswith("Face"):
                    faces.setdefault(name, item["label"])
                    continue
                part = shape.getElement(name)  # (held along a line or at a point)
                size = 0.5 * RIM_PART * part.Length if name.startswith("Edge") else 0.0
                size = max(min(size or usual or 1.0, 0.25 * (usual or 4.0)), RIM_LEAST)
                seen[name] = {"label": item["label"], "face": name, "element": part, "size": size, "wide": RIM_BAND, "times": 1}
    for number, edge in enumerate(shape.Edges, 1):
        known.setdefault(edge.hashCode(), []).append(("Edge%d" % number, edge))
    for held, label in faces.items():
        face = shape.getElement(held)
        size, wide = _rim_size(face)
        for edge in face.Edges:
            if edge.Degenerated or seam_edges.is_seam(edge, face):
                continue
            name = next(n for n, e in known[edge.hashCode()] if e.isSame(edge))
            row = seen.setdefault(name, {"label": label, "face": held, "element": edge, "size": max(size, RIM_LEAST), "wide": wide, "times": 0})
            row["times"] += 1  # (twice: an edge between two held faces is inside what is held)
    out = [dict(row, name=name) for name, row in seen.items() if row["times"] == 1]
    nodes = RIM_NODES * sum(r["element"].Length / r["size"] for r in out if r["element"].ShapeType == "Edge")
    for row in out:
        row["coarser"] = max(nodes / RIM_MOST, 1.0)
        row["size"] *= row["coarser"]
        row["band"] = row.pop("wide") * row["size"]
        del row["times"]
    return out


def refine(study, body, found, part=1.0):
    """Local Mesh Controls on the rims() of a check's study. part: elements that much smaller (or bigger) than theirs."""
    sizes = {}
    for row in found:
        if row["name"].startswith("Edge"):
            sizes.setdefault(round(row["size"] * part, 4), []).append((body, row["name"]))
    if sizes:
        _sim().set_settings(study, {"mesh": {"adjacent_ratio": RIM_NEXT}})
    for size, picks in sizes.items():
        _sim().add_item(study, "mesh", "local", picks, {"size": size})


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




def near_rims(points, found):
    """bool for each of the `points` ((n, 3) mm): inside the band of one of the rims() found. Measured in mm, so that a finer mesh
    does not make the band narrower. With it, the number of the rim that is nearest."""
    import numpy as np
    from scipy.spatial import cKDTree

    points = np.asarray(points, float)
    inside, of, best = np.zeros(len(points), bool), np.zeros(len(points), int), np.full(len(points), np.inf)
    for number, row in enumerate(found):
        element, width = row["element"], row["band"]
        if element.ShapeType == "Vertex":
            rows = [element.Point]
        else:
            rows = element.discretize(min(max(int(element.Length / (0.2 * width)) + 2, 12), 20000))
        far, _i = cKDTree(np.array([(p.x, p.y, p.z) for p in rows])).query(points, distance_upper_bound=width * 1.01)
        nearer = (far <= width) & (far < best)
        inside |= nearer
        of[nearer], best[nearer] = number, far[nearer]
    return inside, of


def measured(study, held=()):
    """What a solved Static Stress study says, load case by load case: [{"id", "label", "movement" mm, "away": the lowest safety
    factor and the highest stress away from the rims() `held`, "rims": {held face: the same inside its band}}], each {"safety",
    "stress" MPa, "at"}."""
    import numpy as np

    sim = _sim()
    rows, inside, nearest, mesh, places = [], None, None, None, []
    for case in sim.load_cases(study):
        stats = (sim.summary(study, case["id"]) or {}).get("stats") or {}
        row = {
            "id": case["id"],
            "label": case["label"],
            "movement": (stats.get("displacement") or {}).get("max"),
            "away": {
                "safety": (stats.get("safety") or {}).get("min"),
                "stress": (stats.get("von_mises") or {}).get("max"),
                "at": (stats.get("von_mises") or {}).get("max_at"),
            },
            "rims": {},
        }
        rows.append(row)
        found = sim.results(study, case["id"])
        if found is None or row["away"]["safety"] is None:
            continue
        points = np.array([tuple(p) if p is not None else (np.nan,) * 3 for p in found.points], float)
        safety, stress = (np.array([np.nan if v is None else v for v in found.values(k)], float) for k in ("safety", "von_mises"))
        used = np.isfinite(points).all(1) & np.isfinite(safety) & np.isfinite(stress)
        if inside is None or len(inside) != len(points):  # (every load case has the same mesh)
            inside, nearest = np.zeros(len(points), bool), np.zeros(len(points), int)
            inside[used], nearest[used] = near_rims(points[used], held) if held else (False, 0)

        def worst_of(which):
            there = np.flatnonzero(used & which)
            if not len(there):
                return None
            top = there[np.argmax(stress[there])]
            places.append({"safety": float(safety[there].min()), "stress": float(stress[top]), "at": [round(float(c), 4) for c in points[top]],
                           "node": found.node_ids[top]})
            return places[-1]

        away = worst_of(~inside)
        if away is None:
            continue  # (nothing but rims: all of it counts)
        row["away"] = away
        for face in dict.fromkeys(r["face"] for r in held):
            there = worst_of(inside & np.isin(nearest, [n for n, r in enumerate(held) if r["face"] == face]))
            if there is not None:
                row["rims"][face] = there
        mesh = found.mesh or mesh
    if mesh is not None:
        even = flatness(mesh, [p["node"] for p in places])
        for place in places:
            place["even"] = round(even.get(place.pop("node"), 1.0), 6)
    return rows


def flatness(mesh, nodes):
    """{node: the flattest element at it, 0..1} of a FemMesh: an element's volume against an even one's with the same longest side."""
    import numpy as np

    wanted, found = set(nodes), {}
    for element in mesh.Volumes if wanted else ():
        corners = mesh.getElementNodes(element)
        touched = wanted.intersection(corners)
        if not touched:
            continue
        p = np.array([tuple(mesh.getNodeById(n)) for n in corners[:4]])
        longest = max(np.linalg.norm(p[i] - p[j]) for i in range(4) for j in range(i))
        even = abs(np.dot(p[1] - p[0], np.cross(p[2] - p[0], p[3] - p[0]))) * 2.0**0.5 / longest**3
        for node in touched:
            found[node] = min(found.get(node, 1.0), float(even))
    return found


def _times(before, now):
    """How many times worse a place is on the finer mesh (0: it cannot be told)."""
    if not before or not now or not before["stress"] or not now["safety"]:
        return 0.0
    return max(now["stress"] / before["stress"], before["safety"] / now["safety"])


def _between(away, rim, share):
    """The numbers `share` of the way from the highest stress elsewhere to a rim's (which counts only where it is higher)."""
    stress = away["stress"] + share * max(rim["stress"] - away["stress"], 0.0)
    if not away["safety"] or not rim["safety"]:
        return dict(rim, stress=stress)
    return dict(rim, stress=stress, safety=1.0 / (1.0 / away["safety"] + share * max(1.0 / rim["safety"] - 1.0 / away["safety"], 0.0)))


def may_matter(rows):
    """True when the stress at a rim, measured with the big elements, could be the highest on a finer mesh."""
    return any(RIM_AWAY * rim["stress"] >= (row["away"]["stress"] or 0.0) for row in rows for rim in row["rims"].values())


def judged(rows, before=None, known=None, held=()):
    """The numbers of a check: {"safety", "movement" mm, "stress" MPa, "at", "cases": [...], "rims": [...]}, the worst of its load
    cases. rows: measured(); before: the same with elements twice as big at the rims; known: "rims" of an earlier check of
    this body, whose judgement stands.

    A held rim is held on one side and free on the other all at once. Some loads make a stress there that has no highest
    value: every finer mesh finds a higher one, and a verdict from it would be chance. Others do not, and then the part
    does break there. So each held face is looked at in each load case: by how much its stress grew on the finer mesh says how
    much of it counts ("share": 1 up to RIM_SETTLED, 0 from RIM_GROWS on, evenly between): that much of what it is above
    the highest stress elsewhere. What was not or could not be compared counts."""
    labels = {r["face"]: r for r in held}
    earlier = {row["id"]: row for row in before or ()}
    kept = {(r["case"], r["face"]): r for r in known or ()}
    cases, told = [], []
    for row in rows:
        away, counts = row["away"], [row["away"]]
        for face, now in row["rims"].items():
            old = kept.get((row["id"], face))
            if old is not None:
                times = old["times"]
            else:
                times = _times((earlier.get(row["id"]) or {"rims": {}})["rims"].get(face), now)
            share = min(max((RIM_GROWS - times) / (RIM_GROWS - RIM_SETTLED), 0.0), 1.0)
            if share > 0:
                counts.append(now if share == 1.0 else _between(away, now, share))
            of = labels.get(face) or {}
            told.append(dict(now, case=row["id"], face=face, label=of.get("label", face), band=of.get("band", 0.0),
                             coarser=of.get("coarser", 1.0), times=times, share=share))
        safety = [c["safety"] for c in counts if c["safety"] is not None]
        top = max(counts, key=lambda c: c["stress"] or 0.0)
        cases.append({"id": row["id"], "label": row["label"], "safety": min(safety) if safety else None, "movement": row["movement"],
                      "stress": top["stress"], "at": top["at"], "even": top.get("even", 1.0)})
    worst = max(cases, key=lambda c: c["stress"] or 0.0)
    known_ = [c["safety"] for c in cases if c["safety"] is not None]
    return {
        "safety": min(known_) if known_ else None,
        "movement": max((c["movement"] or 0.0) for c in cases),
        "stress": worst["stress"],
        "at": worst["at"],
        "even": min(c["even"] for c in cases),  # (how flat the elements are that these numbers come from: FLAT)
        "cases": cases,
        "rims": told,
    }


def numbers(study):
    """judged() of a solved Static Stress study with nothing left out: its own highest stress and lowest safety factor."""
    return judged(measured(study))

class Check:
    """One check, in stages: poll() until it is not "running" (a timer, the caller's thread); the slow programs run in
    the background. result: judged() with "mass" (kg), "volume" (mm3), "notes" and "seconds".

    Solved twice, with elements at the rims of what is held twice as big as they shall be and then with those (judged()), unless
    no rim comes near the highest stress. like: the result of an earlier check of this body (element_size: a finer one now): what
    it found out about the rims stands, one solve is enough. part: elements at the rims that much smaller than usual."""

    def __init__(self, shape, setup, element_size=0.0, like=None, part=1.0):
        self.shape, self.setup, self.element_size = shape, setup, element_size
        self.like, self.part = like, part
        self.rims, self.before, self.elapsed = [], None, 0.0  # (before: measured() of the first of the two solves)
        self.first = None  # its job
        self.flat = None  # the result whose peak sat on a flat element, while the body is meshed again
        self.state, self.message, self.result = "running", "Preparing the check", None
        self.notes = []
        self.sizes = list(OTHER_SIZES)  # still to try when the mesher refuses
        self.usual = 0.0  # mm: the size the first try had
        self.refused = ""  # what the mesher said to the first try
        self.job = self._doc = None

    @property
    def share(self):
        now = self.job.progress if self.job is not None else 0.0
        return 1.0 if self.state == "done" else now if self.like is not None else 0.5 * (now + (self.before is not None))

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
            bodies.add_prop(study, "App::PropertyBool", SMOOTH_PROP, "Fission180")
            setattr(study, SMOOTH_PROP, True)
            self.rims = rims(bodies.global_shape(body, copy=False), self.setup, self.usual)
            part = self.part * (min(self.element_size / self.usual, 1.0) if self.element_size and self.like is not None else 1.0)
            refine(study, body, self.rims, part if self.like is not None or self.before is not None else 2.0 * part)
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
            self.elapsed += self.job.elapsed
            if state == "failed" and self.flat is None and self._again():
                self.before = None  # (the two solves are compared: both with the same elements)
                return self.state
            if state == "failed" and (self.before is not None or self.flat is not None):
                log("shape check: once more: %s" % self.job.message)
                if self.before is not None:  # (the finer rims cannot be solved: nothing to compare)
                    rows, self.before = self.before, None
                    self._done(rows, self.first)
                    if self._flat():
                        return self.state
                else:
                    self.result = self.flat
                    self.result["notes"] = [FLAT_NOTE % score._place(self.flat["at"])] + self.flat["notes"]
                self._end("done", "Done")
                return self.state
            if state == "done":
                rows = measured(self.job.study, self.rims)
                if self.like is None and self.before is None and may_matter(rows):
                    self.before, self.first = rows, self.job
                    self._close()
                    self.job, self.message = None, "Once more with finer elements at the edge of what is held"
                    return self.state
                self._done(rows, self.job)
                if self._flat():
                    return self.state
            self._end(state, NO_MESH % self._sizes_said() if self.refused and state == "failed" else self.job.message)
        except SimulationError as exc:
            self._end("failed", str(exc))
        except Exception as exc:
            warn("shape check: %s" % exc)
            self._end("failed", "The check failed: %s" % exc)
        return self.state

    def _done(self, rows, job):
        """The result, from the rows of the last solve."""
        self.job = job
        self.result = dict(judged(rows, self.before, self.like and self.like.get("rims"), self.rims), volume=self.shape.Volume)
        self.result["mass"] = self.shape.Volume * float(self.setup.material.get("density") or 0.0) * 1e-9
        self.result["notes"] = score.at_rims(self.result["rims"], self.result) + self.notes + self._worth_saying()
        if self.refused:
            self.result["notes"].append(OTHER_SIZE % (score.fmt(self.usual, 2), score.fmt(self.element_size, 2)))
        self.result["element"] = self.element_size  # (0: the usual size)
        self.result["usual"] = self.usual
        self.result["seconds"] = round(self.elapsed, 1)
        mesh = (self.job.summary or {}).get("mesh") or {}
        self.result["nodes"] = mesh.get("nodes")

    def _flat(self):
        """True when the number comes from a flat element and the body is meshed again. After that the new number counts, unless it
        is no better: then the higher stress of the two, and it is said."""
        first, now = self.flat, self.result
        if first is None:
            if now["even"] >= FLAT:
                return False
            log("shape check: the highest stress is on a flat element (%.2g): meshed again" % now["even"])
            self.flat, self.before = now, None
            self._close()
            self.element_size = FLAT_AGAIN * (self.element_size or self.usual)
            self.job, self.message = None, "Meshing again with elements of %s mm" % score.fmt(self.element_size, 2)
            return True
        if now["even"] < FLAT:
            self.result = first if (first["safety"] or 0.0) < (now["safety"] or 0.0) else now
            self.result["notes"] = [FLAT_NOTE % score._place(self.result["at"])] + self.result["notes"]
        return False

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


def check_part(shape, setup, element_size=0.0, timeout=None, like=None, part=1.0):
    """Check.result, waiting; raises SimulationError with a sentence when the part cannot be checked."""
    check = Check(shape, setup, element_size, like, part)
    if check.wait(timeout) != "done":
        raise SimulationError(check.message)
    return check.result
