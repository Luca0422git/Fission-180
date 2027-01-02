# SPDX-License-Identifier: LGPL-2.1-or-later
"""The check of a part made by Shape Optimization or Generative Design: an ordinary Static Stress study (Gmsh and
CalculiX, simulation.Job) with the same loads, constraints and material. No optimized part is called finished without it.

What was held and loaded is found on the new body by geometry: its faces (edges, corners) that lie on the old ones. Names of
faces are never compared.

- `Check(shape, setup)`: solves in a hidden throw-away document, in stages like simulation.Job (poll, cancel); nothing of
  the person's design is touched.
- `check_part(shape, setup)`: the same, waiting.
- `make_study(doc, body, setup)`: the visible study on a body of the design."""

import json
import math
import os
import time
import traceback

import FreeCAD as App

from . import bodies, log, warn
from . import shape_study_core as score
from . import shape_study_creases as creases
from . import simulation_core as core
from .ai import geometry_facts
from .i18n import tr

SimulationError = core.SimulationError
GONE = tr("{item}: the face it was on is not in the new part, so it cannot be checked there.")
PARTLY = tr("{item}: only {percent} % of its face is left in the new part; it carries the same total.")
FAULT = tr("The check stopped with a fault of the program itself; the Report view has the details.")  # (what stopped it goes to the log)
OTHER_SIZES = (0.85, 2.0 / 3.0, 4.0 / 3.0)  # of the usual element size: tried when the mesher refuses a free-formed body
INSIDE = 0.58  # of the way round an edge: more material than this (210 degrees) is a sharp inside corner; a smooth edge has half
UNEVEN = tr("The check could only be meshed without evening out its elements: its numbers are a little less exact.")
OTHER_SIZE = tr("The check could not be meshed with elements of {size} mm; it was done with elements of {used} mm.")
# The stress at the rim of what is held rigidly may be no real number: held on one side and free on the other all at once, it grows with
# every finer mesh (theory, Poisson's ratio 0.3: 1.22 times with elements half as big). Measured with holes of 2, 4 and 10 mm radius
# loaded in nine directions, held flat ends of three sections and two free-formed bodies, on three to five meshes each
# (docs/fission180/dev/bench/held-rim-nodes.md on next/bench): one node's highest stress grows by chance (1.11, 1.22, 1.14 on one
# body), the mean along the rim does not: 1.004 to 1.03 where it settles, 1.17 to 1.26 where it does not. What is settled is there
# in the bore too, outside the band: at least nine tenths of it. So the rim counts with at most RIM_CAP times what is beside it, and
# in full only where the mean settles.
RIM_PART = 0.1  # the elements at a rim: this part of the hole's radius or length (the smaller), or of the flat held face's smaller side
RIM_LEAST = 0.05  # mm: no smaller than this
RIM_BAND, RIM_BAND_FLAT = 2.5, 2.0  # of these elements: what is nearer to a rim is the rim's
RIM_CAP = 1.10  # times the highest stress outside the bands: what a rim counts with at most, unless it settles
RIM_SETTLED, RIM_GROWS = 1.02, 1.10  # times higher the mean along the rim with elements half as big: up to the first the rim counts in full,
# from the second on not beyond RIM_CAP; evenly between
RIM_AWAY = 1.5  # times lower than elsewhere, with the big elements: no finer mesh makes it the highest (it grew by 1.35 at most)
RIM_NEXT = 2.0  # the elements get this much bigger one after the other away from the rim (a study's usual 1.5 took 112,000 nodes for 8 rims)
RIM_REACH = 1.0  # so many bands from the rim they keep their size
REACH_PROP = "SimReach"  # on a Local Mesh Control: that length (simulation.py reads it)
RIM_NODES = 70  # about so many nodes come with each element along a rim (measured: 61 to 67)
RIM_MOST = 40000  # nodes the rims may add; above it their elements, and with them the band, are bigger
# Free-formed bodies get a few elements without any height from the mesher (measured: 0.00008 of an even one). A second pass of
# Gmsh lifts the worst to about 0.003; a peak that still sits on one that is flatter than FLAT is no answer.
SMOOTH_PROP = "SimMeshSmooth"  # on the check's study: that pass (simulation.py reads it)
SPOTS_PROP = "SimSpots"  # on a finer check's study, JSON: [[x, y, z, radius, element size]] mm (spot_fields)
FINER_TO, FINER_BY = 0.4, 0.75  # times as long: what is asked for at a deciding place, and what it takes to say something new
CLOSE, NEAR_MOST, BLIND_MOST = creases.CLOSE, 30, 40  # near(): places near the highest stress; creases with too long elements
NOT_FINER = tr("The mesh did not get finer where the stress is highest.")
# A finer mesh has a size that a common computer can solve (2026-12-24: 40 creases at once made 252,809 nodes, and the solver took 5.4 GB beside
# 2.8 GB of FreeCAD's; another had 284,363 without any). finer_mesh() says what comes first, and what is left out stays too long, which is never
# green (score.UNSEEN).
MOST_NODES, OVER_NODES = 195000, score.OVER_NODES  # what a finer mesh is planned for; more than the second is never solved
MORE = 1.35  # times what Nodes counts did Gmsh make (2026-12-24: 1.34, 1.31, 1.39; 1.11 for the largest)
COARSER = 1.35  # times as long as asked for are the edges of the elements that Gmsh makes, on the average
free_memory = score.free_memory  # (the tests put their own here)
TOO_BIG = "too many nodes"  # no-tr (between Check and its job: nobody sees it)
NO_MEMORY = tr("The computer ran out of memory")  # (how simulation_core.solver_failure() begins it)
clock = time.monotonic  # (the tests put their own here)
# A mesher can go round for ever (2026-12-24: Gmsh's MeshAdapt on a closed spline face, 14 minutes at full load where the mesh before took
# 1 s). The first mesh of the largest parts so far took about two minutes.
STUCK = 600.0  # s, or this many times what the mesh before took, whichever is longer:
STUCK_TIMES = 20.0
OTHER_WAY = "Frontal"  # Gmsh's way to mesh the faces after that
HUNG = (
    tr("The check could not be meshed: the mesher got stuck on this body, twice. Nobody can say how strong it is. Try again with another "
    "Detail or a slightly different weight.")
)
READ = 0.1  # s at a time to look for the weakest place
FLAT = 0.001  # of the volume of an even element with the same longest side
FLAT_AGAIN = 0.85  # of the element size, once more
FLAT_NOTE = (
    tr("The highest stress{at} sits on an element of the mesh that has next to no height, in two meshes: the number is rough. The higher "
    "stress of the two counts.")
)
RIGID = ("fixed", "pin", "displacement")  # (a Frictionless face lets the material slide: no such peak on a flat one)
NO_MESH = (
    tr("The check could not be meshed (tried elements of {sizes} mm): the surface of the body has a bad spot. Try again with another "
    "Detail or a slightly different weight.")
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
                raise SimulationError(score.fill(GONE, item=item["label"]))
            if element.ShapeType == "Face":
                left = sum(shape.getElement(n).Area for n in names) / max(element.Area, 1e-12)
                if left < 0.98:
                    notes.append(score.fill(PARTLY, item=item["label"], percent="%d" % round(100.0 * left)))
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
    """(mm: the elements at the rim of a held face, how many of them wide its band is, mm along the rim its stress is averaged over)."""
    if face.Surface.TypeId == "Part::GeomCylinder":
        _u0, _u1, low, high = face.ParameterRange
        return RIM_PART * min(face.Surface.Radius, high - low), RIM_BAND, face.Surface.Radius
    half = 0.5 * sum(e.Length for e in face.Edges if not e.Degenerated)
    # (the smaller side of the rectangle with this area and this way round: right for a ring and an L as well)
    side = 0.5 * (half - max(half * half - 4.0 * face.Area, 0.0) ** 0.5)
    return RIM_PART * side, RIM_BAND_FLAT, 0.5 * side


def rims(shape, setup, usual=0.0):
    """Where the rigid holds of the setup stop on `shape`: [{"label", "face" (whose rim it is), "name" and "element" (an edge or a
    corner), "size" (mm: of the elements it needs), "band" (mm), "arc" (mm)}]. usual: the study's element size.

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
                seen[name] = {"label": item["label"], "face": name, "element": part, "size": size, "wide": RIM_BAND, "arc": 10 * size, "times": 1}
    for number, edge in enumerate(shape.Edges, 1):
        known.setdefault(edge.hashCode(), []).append(("Edge%d" % number, edge))
    for held, label in faces.items():
        face = shape.getElement(held)
        size, wide, arc = _rim_size(face)
        for edge in face.Edges:
            if edge.Degenerated or seam_edges.is_seam(edge, face):
                continue
            name = next(n for n, e in known[edge.hashCode()] if e.isSame(edge))
            row = seen.setdefault(name, {"label": label, "face": held, "element": edge, "size": max(size, RIM_LEAST), "wide": wide, "arc": arc, "times": 0})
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
    sizes, reach = {}, {}
    for row in found:
        if row["name"].startswith("Edge"):
            size = round(row["size"] * part, 4)
            sizes.setdefault(size, []).append((body, row["name"]))
            reach[size] = max(reach.get(size, 0.0), row["band"])
    if sizes:
        _sim().set_settings(study, {"mesh": {"adjacent_ratio": RIM_NEXT}})
    for size, picks in sizes.items():
        item = _sim().add_item(study, "mesh", "local", picks, {"size": size})
        bodies.add_prop(item, "App::PropertyFloat", REACH_PROP, "Fission180")
        setattr(item, REACH_PROP, reach[size] * RIM_REACH)


def spot_fields(study, lines, finals, n, usual):
    """Adds Gmsh's size fields for the places in SPOTS_PROP to `lines` and `finals`; the last field's number (simulation._size_fields)."""
    for x, y, z, radius, size in json.loads(getattr(study, SPOTS_PROP, "") or "[]"):
        n += 1
        values = {"XCenter": x, "YCenter": y, "ZCenter": z, "Radius": radius, "Thickness": max(usual - size, size) / (RIM_NEXT - 1.0),
                  "VIn": size, "VOut": usual}
        lines += ["Field[%d] = Ball;" % n] + ["Field[%d].%s = %r;" % (n, key, float(v)) for key, v in values.items()]
        finals.append(n)
    return n


def deciding(result):
    """[(place, how long the elements' edges are there, mm)] that a check's numbers came from."""
    return [(at, edge) for case in result.get("cases") or () for at, edge in case.get("places") or ()]


class Answer(dict):
    """The result of a check, and for the finer one after it: how long the edges of its elements were all over the body (sizes: SizesOf),
    close: near(), the other places that came close to deciding, spots: where its mesh was made finer (the next one keeps them), and
    meshing: s that its mesh took, other_way: made with OTHER_WAY, number: which mesh of its body it was, 1.. . weak: [[(place, length)]] the creases with too long elements that could
    still decide, the weakest first, and must: how many of them the verdict does not let pass (score.SEEN)."""

    sizes, close, spots, meshing, other_way, weak, must, number = None, (), (), 0.0, False, (), 0, 1


class SizesOf:
    """How long the edges of a mesh's elements are at any place: at(places) -> [mm]."""

    def __init__(self, mesh):
        import numpy as np

        ids, points, corners, edge, _even = _tets(mesh)
        total, times = np.zeros(len(ids)), np.zeros(len(ids))
        np.add.at(total, corners, edge[:, None])
        np.add.at(times, corners, 1)
        used = times > 0
        self.points, self.edge = points[used].astype("float32"), (total[used] / times[used]).astype("float32")

    def at(self, places):
        from scipy.spatial import cKDTree

        return [float(self.edge[n]) for n in cKDTree(self.points).query([list(p) for p in places])[1]] if len(places) else []


def finer_there(like, now):
    """True when the check `now` had elements at most FINER_BY as long as the earlier one (`like`) had at the same places: those that
    decide now. A load case far from the lowest safety factor decides nothing, and a place whose elements are as small as they get
    (RIM_LEAST) is let pass unless it is the one that decides."""
    allow = max(score.NEAR, like["safety"] / now["safety"] if like.get("safety") and now.get("safety") else 1.0)
    rows = [(c["safety"] / now["safety"] if c["safety"] and now.get("safety") else 1.0, at, edge)
            for c in now["cases"] for at, edge in c.get("places") or ()]
    olds = like.sizes.at([at for _n, at, _e in rows]) if getattr(like, "sizes", None) else [math.inf] * len(rows)  # (not known: no reason to refuse)
    good = True
    for (near, at, new), old in zip(rows, olds):
        # no-tr: begin (the log's)
        said = "finer" if new <= FINER_BY * old else "decides nothing" if near > allow else (
            "as fine as it gets" if near > 1.0 + 1e-9 and FINER_BY * old < 2.0 * RIM_LEAST else "not finer")
        # no-tr: end
        good &= said != "not finer"
        log("shape check: elements at %s: %s mm, before %s: %s" % (", ".join(score.fmt(v, 4) for v in at), score.fmt(new, 3), score.fmt(old, 3), said))
    return good


def near(rows, result, asked=None):
    """([(place, how long the edges are there)], [the same for one crease], how many of these the verdict does not let pass): the places near the highest stress (measured()'s "close") of the
    load cases that could decide, and the creases of every load case whose elements are too long and that could still decide ("blind", those
    beside the limit too: score.WATCH), the weakest first. On a finer mesh the highest is often one of these. asked: the safety factor that was asked for (None: the result's own)."""
    cases = {c["id"]: c["safety"] for c in result["cases"]}
    close = [spot for row in rows if cases.get(row["id"]) and cases[row["id"]] <= score.NEAR * result["safety"] for spot in row.get("close") or ()]
    blind, one, must, wanted = [], {}, 0, asked or result["safety"]
    for safety, name, spots in sorted((b for row in rows for b in row.get("blind") or () if b[0] <= score.WATCH * wanted), key=lambda b: b[0]):
        if name not in one:  # (a crease can be weak in more than one load case)
            one[name] = True
            blind.append(spots)
            must += safety < score.SEEN * wanted
    if must:
        count = must
        log("shape check: %d inside crease%s elements too long to see the stress there and could still decide" % (count, " has" if count == 1 else "s have"))
    return close, blind, must


class Nodes:
    """How many nodes a mesh will have that is finer at some places than the last one was: add() them, .count. size: the elements everywhere
    else, mm (0: as before)."""

    def __init__(self, sizes, nodes, size=0.0):
        import numpy as np
        from scipy.spatial import cKDTree

        self.tree, self.old = cKDTree(sizes.points), np.asarray(sizes.edge, float)
        self.anew = bool(size)
        self.nodes, self.now, self.longest = float(nodes), np.minimum(self.old, COARSER * size) if size else self.old.copy(), float(self.old.max())

    def add(self, spots):
        """The mesh with `spots` too ([x, y, z, radius, size] mm: spot_fields)."""
        import numpy as np

        for x, y, z, radius, size in spots:
            beside = self.tree.query_ball_point([x, y, z], radius + max(self.longest - size, 0.0) / (RIM_NEXT - 1.0))
            far = np.linalg.norm(self.tree.data[beside] - [x, y, z], axis=1)
            self.now[beside] = np.minimum(self.now[beside], COARSER * (size + np.maximum(far - radius, 0.0) * (RIM_NEXT - 1.0)))
        return self

    @property
    def count(self):
        """(Each old node stands for as much of the body as any other of its size: with edges n times as short it becomes n^3.)"""
        times = float(((self.old / self.now) ** 3).mean())
        return self.nodes * (MORE * times if self.anew else 1.0 + MORE * (times - 1.0))


def finer_mesh(like, size, also=(), most=MOST_NODES):
    """(element size, spots, nodes) of a mesh that is finer where it counts than the one of an earlier check of the body (its result: like),
    and at the places `also`; size: the elements everywhere else. A smaller size alone changes nothing where the held rims and the round
    faces set the mesh (2026-12-24, a bracket: 79,892 nodes both times). With more than `most` nodes everywhere else stays as it was, then
    the places near the highest stress do; what is left goes to the creases with too long elements, the weakest first. The place that
    decides always gets shorter ones, or there is no such mesh (SimulationError). After the last planned mesh only the creases with too long
    elements do, all that the verdict does not let pass. nodes: None where nobody knows."""
    def finer(places):
        return [list(at) + [2.0 * edge, max(FINER_TO * edge, RIM_LEAST)] for at, edge in places]

    before, close, last = like.get("element") or 0.0, list(getattr(like, "close", ())), getattr(like, "number", 1) >= score.MESHES
    first = [list(spot) for spot in getattr(like, "spots", ())] + ([] if last else finer(deciding(like) + list(also)))
    weak = [finer(p for p in places if last or p not in close) for places in getattr(like, "weak", ())][:BLIND_MOST]
    if getattr(like, "sizes", None) is None or not like.get("nodes"):
        return size, first + ([] if last else finer(close)) + [spot for places in weak for spot in places], None

    def plan(size, spots):
        return Nodes(like.sizes, like["nodes"], size if size != before else 0.0).add(spots)

    taken = len(weak)
    whole = first + ([] if last else finer(close))
    spots = whole + [spot for places in weak for spot in places]
    made = plan(size, spots)
    if made.count > most:
        size, taken = before, 0
        for spots in (whole, first):
            made = plan(size, spots)
            if made.count <= most:
                break
        else:
            raise SimulationError(score.TOO_MANY)
        for places in weak:
            kept = made.now.copy()
            if made.add(places).count > most:
                made.now = kept
                break
            spots, taken = spots + places, taken + 1
    if last and taken < getattr(like, "must", 0):
        raise SimulationError(score.TOO_MANY)
    if weak:
        log("shape check: the weakest %d of %d creases get shorter elements" % (taken, len(weak)))
    log("shape check: a finer mesh of about %d nodes, the last one had %d%s" % (
        round(made.count, -3), like["nodes"], "" if size != before else "; the elements stay as they are everywhere else"))
    return size, spots, made.count


def at_spots(study, spots):
    """The mesh of a check's study gets smaller elements at finer_mesh()'s spots."""
    mesh = _sim().settings(study)["mesh"]
    least = min([s[4] for s in spots], default=mesh["size_mm"])
    percent = min(mesh["min_pct"], 50.0 * least / mesh["size_mm"]) if mesh["size_mm"] else mesh["min_pct"]
    _sim().set_settings(study, {"mesh": {"max_turn": 0.5 * mesh["max_turn"], "min_pct": percent}})
    bodies.add_prop(study, "App::PropertyString", SPOTS_PROP, "Fission180")
    setattr(study, SPOTS_PROP, json.dumps(spots))


def inside_corner(shape, point, near=0.5):
    """True when `point` ([x, y, z], or None) lies within `near` mm of a sharp inside edge of the shape: the material goes more
    than INSIDE of the way round it. The stress there has no true highest value: every finer mesh finds a higher one."""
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
    """bool for each of the `points` ((n, 3) mm): inside the band of one of the rims() found (in mm, so that a finer mesh does not make
    the band narrower); the number of the rim that is nearest; bool: right on it."""
    import numpy as np
    from scipy.spatial import cKDTree

    points = np.asarray(points, float)
    inside, on, of = np.zeros(len(points), bool), np.zeros(len(points), bool), np.zeros(len(points), int)
    best = np.full(len(points), np.inf)
    for number, row in enumerate(found):
        element, width = row["element"], row["band"]
        rows = [element.Point] if element.ShapeType == "Vertex" else element.discretize(min(max(int(element.Length / (0.1 * width)) + 2, 24), 20000))
        line = np.array([(p.x, p.y, p.z) for p in rows])
        far, at = cKDTree(line).query(points, distance_upper_bound=width * 1.1)
        close = np.flatnonzero(np.isfinite(far))
        if len(line) > 1:  # (the distance to the pieces between the points)
            exact = np.full(len(close), np.inf)
            for first in (at[close] - 1, at[close]):
                a = np.clip(first, 0, len(line) - 2)
                way = line[a + 1] - line[a]
                share = np.clip(((points[close] - line[a]) * way).sum(1) / np.maximum((way * way).sum(1), 1e-30), 0.0, 1.0)
                exact = np.minimum(exact, np.linalg.norm(points[close] - line[a] - share[:, None] * way, axis=1))
            far[close] = exact
        nearer = (far <= width) & (far < best)
        inside |= nearer
        of[nearer], best[nearer] = number, far[nearer]
        on |= far <= 0.01 * row["size"]
    return inside, of, on


def along(points, stress, arc):
    """The highest mean of `stress` over the points within a stretch `arc` (mm) long, all of them on one rim."""
    import numpy as np
    from scipy.spatial import cKDTree

    if not len(points):
        return 0.0
    return max(float(np.mean(stress[near])) for near in cKDTree(points).query_ball_point(points, 0.5 * arc + 1e-6))


def _strength(study):
    """The strength (MPa) the study's safety factor divides, or None: several bodies, or a material without one."""
    sim = _sim()
    bodies = sim.study_bodies(study)
    if len(bodies) != 1:
        return None
    return core.strength(sim.study_material(study, bodies[0])[1], sim.body_basis(study, bodies[0]))


def measured(study, held=(), skin_of=None, asked=None):
    """What measuring() returns, at once."""
    return creases.finish(measuring(study, held, skin_of, asked))


def measuring(study, held=(), skin_of=None, asked=None):
    """What a solved Static Stress study says, load case by load case: [{"id", "label", "movement" mm, "away": the lowest safety
    factor and the highest stress away from the rims() `held`, "rims": {held face: the same inside its band, and "mean": along()}}],
    each {"safety", "stress" MPa, "at", "even": 0..1, how flat the element is it comes from, "edge": how long its edges are, mm}.
    skin_of(mesh): the body's shape_study_creases.Skin, or None. Then "away" is what counts by it, with "where" and "open" (why it is not
    settled) when it is at a crease, and "close" of a row is [(place, edge)]: the other places near the highest stress;
    "rough": the elements are too long for a crease there; "low": {"stress", "safety"} without the careful bound of an open crease."""
    import numpy as np

    sim = _sim()
    rows, inside, nearest, edge, mesh, places, skin, row_of = [], None, None, None, None, [], None, None
    holds = _strength(study)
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
        # (the study shows no more than its cap; a rim counted with a tenth more has to start from the true number, so judged() caps last)
        safety = np.where((safety >= core.SAFETY_CAP) & (stress > 0.0), np.maximum(safety, (holds or 0.0) / np.maximum(stress, 1e-9)), safety)
        if inside is None or len(inside) != len(points):  # (every load case has the same mesh)
            inside, nearest, edge = np.zeros(len(points), bool), np.zeros(len(points), int), np.zeros(len(points), bool)
            inside[used], nearest[used], edge[used] = near_rims(points[used], held) if held else (False, 0, False)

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
        if skin_of is not None and found.mesh is not None:
            if skin is None or row_of is None or len(row_of) != len(skin.ids):
                skin, number = skin_of(found.mesh), {n: k for k, n in enumerate(found.node_ids)}
                yield from skin.making
                row_of = np.array([number.get(n, -1) for n in skin.ids.tolist()], int)
            free = (row_of >= 0) & (used & ~inside)[row_of]
            every = yield from skin.highest_steps(np.where(free, np.nan_to_num(stress[row_of]), 0.0), free, score.WATCH, away["safety"] * away["stress"] / (score.WATCH * asked) if asked else 0.0)
            row["unjudged"] = min(({"at": at, "safety": away["safety"] * away["stress"] / most} for at, most in skin.unjudged if most > 0.0),
                                  key=lambda u: u["safety"], default=None)
            low = max(every, key=lambda t: t["low"])
            tops = [t for t in every if t["stress"] * CLOSE >= low["low"]]
            top = tops[0]
            # (a crease whose elements are too long to see its stress may be far below the highest here, and the highest on the next mesh:
            # 100 MPa, then 179, 2026-12-24)
            blind = [t for t in every if t["crease"] is not None and skin.rough(t, creases.BLIND)]
            row["low"] = {"stress": low["low"], "safety": away["safety"] * away["stress"] / low["low"], "at": low["at"], "edge": low["edge"],
                          "long": low["crease"] is not None and skin.rough(low)}
            row["points"] = [{"safety": away["safety"] * away["stress"] / t["stress"], "at": t["at"], "edge": skin.spots(t)[0][1],
                              "own": skin.beside_own(np.array(t["at"]), max(0.5, skin.spots(t)[0][1])),
                              "round": skin.beside_met(np.array(t["at"]), max(0.5, skin.spots(t)[0][1]))} for t in tops if t["crease"] is None]
            for key, corners in (("own", skin.own), ("cut", skin.cut), ("round", skin.met)):
                row[key] = [{"safety": away["safety"] * away["stress"] / u["stress"], "at": u["at"]}
                            for u in corners(np.nan_to_num(stress[row_of]), free) if u["stress"] > 0.0]
            if low["node"] is not None:
                row["low"]["node"] = found.node_ids[row_of[low["node"]]]
                places.append(row["low"])
            row["rough"] = any(skin.rough(t) for t in tops)
            row["blind"] = [(away["safety"] * away["stress"] / t["stress"], tuple(t["crease"].a) + tuple(t["crease"].b), skin.spots(t, creases.BLIND)) for t in blind]
            row["least"] = min((b[0] for b in row["blind"]), default=None)
            row["close"] = [spot for t in tops for spot in skin.spots(t)][:NEAR_MOST]
            if top["crease"] is not None:  # (a mean, or a careful number, not a node's; the same strength)
                places.remove(away)
                row["away"] = {
                    "stress": top["stress"], "safety": away["safety"] * away["stress"] / top["stress"], "at": top["at"],
                    "even": 1.0, "edge": top["edge"], "peak": top["peak"], "open": top["open"], "long": skin.rough(top),
                    "cut": skin.is_cut(top["crease"]),
                    # no-tr: begin ("where" goes to the log only)
                    "where": "in a crease, an inside corner of %.3g degrees %s (at one point there %.4g MPa)" % (
                        180.0 - top["crease"].turn, "between its skin and a round face" if top["crease"].round else "between its skin and a face that stays"
                        if top["crease"].joint else "that a body to be kept free, or the edge of the space, cut in"
                        if skin.is_cut(top["crease"]) else "between two faces of its skin", top["peak"])}
                    # no-tr: end
            else:
                n = row_of[top["node"]]
                away.update(stress=float(stress[n]), safety=float(safety[n]), at=top["at"], node=found.node_ids[n])
        for face in dict.fromkeys(r["face"] for r in held):
            own = np.isin(nearest, [n for n, r in enumerate(held) if r["face"] == face])
            there = worst_of(inside & own)
            if there is not None:
                ring = np.flatnonzero(used & inside & own & edge)
                there["mean"] = along(points[ring], stress[ring], next(r["arc"] for r in held if r["face"] == face))
                row["rims"][face] = there
        mesh = found.mesh or mesh
    if mesh is not None:
        known = elements_at(mesh, [p["node"] for p in places])
        for place in places:
            place["even"], place["edge"] = known.get(place.pop("node"), (1.0, 0.0))
    return rows


def _tets(mesh):
    """(node numbers, their places, the corners of its elements as rows of those, how long their edges are on the average, how flat they are)
    of a FemMesh. Flat: an element's volume against an even one's with the same longest side, 0..1."""
    import numpy as np

    where = mesh.Nodes
    ids = np.array(sorted(where), int)
    points = np.array([tuple(where[n]) for n in ids.tolist()], float)
    corners = np.searchsorted(ids, np.array([mesh.getElementNodes(e)[:4] for e in mesh.Volumes], int).reshape(-1, 4))
    p = points[corners]
    sides = np.stack([np.linalg.norm(p[:, i] - p[:, j], axis=1) for i in range(4) for j in range(i)], 1)
    volume = np.abs(np.einsum("ij,ij->i", p[:, 1] - p[:, 0], np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 0])))
    return ids, points, corners, sides.mean(1), volume * 2.0**0.5 / np.maximum(sides.max(1), 1e-12) ** 3


def elements_at(mesh, nodes):
    """{node: (how flat the flattest element at it is, 0..1, how long the edges of its elements are, mm)} of a FemMesh."""
    wanted, found = set(nodes), {}
    for element in mesh.Volumes if wanted else ():
        around = mesh.getElementNodes(element)
        touched = wanted.intersection(around)
        if not touched:
            continue
        p = [mesh.getNodeById(n) for n in around[:4]]
        sides = [p[i].distanceToPoint(p[j]) for i in range(4) for j in range(i)]
        even = abs((p[1] - p[0]).dot((p[2] - p[0]).cross(p[3] - p[0]))) * 2.0**0.5 / max(sides) ** 3
        for node in touched:
            found.setdefault(node, []).append((even, sum(sides) / 6.0))
    return {n: (round(min(e for e, _s in rows), 6), sum(s for _e, s in rows) / len(rows)) for n, rows in found.items()}


def _times(before, now):
    """How many times higher the mean along a rim is on the finer mesh (0: it cannot be told)."""
    return now["mean"] / before["mean"] if before and before.get("mean") and now.get("mean") else 0.0


def _counted(away, rim, share):
    """What a rim counts with: at most RIM_CAP times the highest stress elsewhere (`away`), and `share` (0..1) of all it is above that."""
    def part(low, high):
        return max(low + share * (high - low), min(high, RIM_CAP * low)) if high > low else high

    out = dict(rim, stress=part(away["stress"], rim["stress"]))
    if away["safety"] and rim["safety"]:
        out["safety"] = 1.0 / part(1.0 / away["safety"], 1.0 / rim["safety"])
    return out


def _capped(away, counted):
    """True when a rim counts with RIM_CAP times what is beside it: how fine its own elements are changes nothing."""
    return abs((counted["stress"] or 0.0) - RIM_CAP * (away["stress"] or 0.0)) <= 1e-9 * (counted["stress"] or 1.0)


def may_matter(rows):
    """True when the stress at a rim, measured with the big elements, could be the highest on a finer mesh."""
    return any(RIM_AWAY * rim["stress"] >= (row["away"]["stress"] or 0.0) for row in rows for rim in row["rims"].values())


def judged(rows, before=None, known=None, held=()):
    """The numbers of a check: {"safety", "movement" mm, "stress" MPa, "at", "cases": [...], "rims": [...]}, the worst of its load
    cases. rows: measured(); before: the same with elements twice as big at the rims; known: "rims" of an earlier check of
    this body, whose judgement stands.

    A held rim is held on one side and free on the other all at once. Some loads make a stress there that has no highest
    value: every finer mesh finds a higher one, and a verdict from it would be chance. Others do not, and then the part
    does break there. So each held face is looked at in each load case: it counts with at most RIM_CAP times the highest stress
    elsewhere, and in full where the mean along it settles ("share": 1 up to RIM_SETTLED, 0 from RIM_GROWS on, evenly between). What
    was not or could not be compared counts in full."""
    labels = {r["face"]: r for r in held}
    earlier = {row["id"]: row for row in before or ()}
    kept = {(r["case"], r["face"]): r for r in known or ()}
    cases, told = [], []
    for row in rows:
        away, counts, low = row["away"], [row["away"]], row.get("low") or row["away"]
        lows = [low]
        for face, now in row["rims"].items():
            old = kept.get((row["id"], face))
            if old is not None:
                times = old["times"]
            else:
                times = _times((earlier.get(row["id"]) or {"rims": {}})["rims"].get(face), now)
            share = min(max((RIM_GROWS - times) / (RIM_GROWS - RIM_SETTLED), 0.0), 1.0)
            of = labels.get(face) or {}
            # (against what is really there beside it, not against the careful bound of a crease somewhere else)
            counts.append(dict(_counted(low, now, share), where="at the edge of what %s holds (there %.4g MPa, grown %.3g times)" % (  # no-tr
                of.get("label", face), now["stress"], times)))
            lows.append(_counted(low, now, share))
            told.append(dict(now, case=row["id"], face=face, label=of.get("label", face), band=of.get("band", 0.0),
                             coarser=of.get("coarser", 1.0), times=times, share=share, counted=counts[-1]["stress"]))
        safety = [c["safety"] for c in counts if c["safety"] is not None]
        top = max(counts, key=lambda c: c["stress"] or 0.0)
        beside = low if low.get("edge") else away
        cases.append({"id": row["id"], "label": row["label"], "safety": min(min(safety), core.SAFETY_CAP) if safety else None,
                      "surely": min((min(c["safety"], core.SAFETY_CAP) for c in lows if c["safety"] is not None), default=None), "movement": row["movement"],
                      "stress": top["stress"], "at": top["at"], "even": top.get("even", 1.0),
                      "edge": top.get("edge", 0.0),
                      # (the place that sets the number: that of an edge at its cap is beside it)
                      "places": [[p["at"], p["edge"]] for p in [beside if top is not away and _capped(low, top) else top] if p.get("edge") and p.get("at")],
                      "where": top.get("where") or "away from held edges", "open": top.get("open", ""),  # no-tr
                      # (elements too long for a crease near the highest stress; the safety factor at the weakest crease with such elements; those
                      # for the very one whose mean sets the number)
                      "rough": bool(row.get("rough")), "least": row.get("least"), "long": bool((beside if top is not away and _capped(low, top) else top).get("long")), "peak": top.get("peak"),
                      "cut": bool(top.get("cut"))})
    worst = max(cases, key=lambda c: c["stress"] or 0.0)
    known_ = [c["safety"] for c in cases if c["safety"] is not None]
    return {
        "safety": min(known_) if known_ else None,
        "movement": max((c["movement"] or 0.0) for c in cases),
        "stress": worst["stress"],
        "at": worst["at"],
        "even": min(c["even"] for c in cases),  # (how flat the elements are that these numbers come from: FLAT)
        # (where the stress has no settled value it counts with a bound; "surely": the safety factor without that)
        "open": next((c["open"] for c in sorted(cases, key=lambda c: c["safety"] or 0.0) if c["safety"] is not None), ""),
        "surely": min((c["surely"] for c in cases if c["surely"] is not None), default=None),
        "rough": any(c["rough"] for c in cases),
        "unjudged": min((row["unjudged"] for row in rows if row.get("unjudged")), key=lambda u: u["safety"], default=None),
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
        self.number = getattr(like, "number", 1 if like else 0) + 1
        self.last = self.number > score.MESHES  # (finer_mesh(): only the creases that are not clear get shorter elements)
        self.shape, self.setup, self.element_size = shape, setup, like.get("element") or 0.0 if self.last else element_size
        self.like, self.part = like, part
        self.rims, self.before, self.elapsed = [], None, 0.0  # (before: measured() of the first of the two solves)
        self.first = None  # its job
        self.flat = None  # the result whose peak sat on a flat element, while the body is meshed again
        self.state, self.message, self.result = "running", tr("Preparing the check"), None
        self.also = []  # deciding() of a finer check whose deciding place had not got finer, for the next try
        self.notes = []
        self.sizes = list(OTHER_SIZES)  # still to try when the mesher refuses
        self.usual = 0.0  # mm: the size the first try had
        self.plain = False  # the last try: without the pass that evens out the elements (on one body Gmsh ended inside it)
        self.refused = ""  # what the mesher said to the first try
        self.reading = None  # measuring(), while it is at work
        self.other_way = getattr(like, "other_way", False)  # the mesher got stuck: another way to mesh the faces
        self.most, self.planned, self.made_again = MOST_NODES, None, False  # nodes: allowed, planned; made once more with fewer
        self.made = element_size  # mm, the elements of this mesh: element_size, or as before where that would be too many nodes
        self.watched, self.since = None, 0.0  # the mesher's thread, and when it was first seen
        self.meshing = like.meshing if isinstance(like, Answer) else 0.0  # s, the longest mesh so far
        self.job = self._doc = None
        self._known = []  # (the shapes remembered before the scratch document: what comes after goes with it)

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

        from . import insert, refind

        design = App.ActiveDocument
        active = design.Name if design is not None else None
        self._known = refind.pools_now()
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
            self.made, spots = self.element_size, []
            if self.like is not None:
                self.made, spots, self.planned = finer_mesh(self.like, self.element_size, self.also, self.most)
                if self.planned:
                    self._room(self.planned)
            study, self.notes = make_study(doc, body, self.setup, element_size=self.made)
            self.usual = self.usual or _sim()._global_size(study, self.shape)
            bodies.add_prop(study, "App::PropertyBool", SMOOTH_PROP, "Fission180")
            setattr(study, SMOOTH_PROP, not self.plain)
            self.rims = rims(bodies.global_shape(body, copy=False), self.setup, self.usual)
            part = self.part * (min(self.made / self.usual, 1.0) if self.made and self.like is not None else 1.0)
            refine(study, body, self.rims, part if self.like is not None or self.before is not None else 2.0 * part)
            if self.like is not None:
                at_spots(study, spots)
            self.job = _sim().Job(study)
            self._guard(self.job)
            if self.other_way:
                self._mesh_another_way(self.job)
        finally:
            insert.restore_active_document(active)

    def poll(self):
        if self.state != "running":
            return self.state
        try:
            if self.job is None:
                self._start()
                return self.state
            if self.reading is not None:
                state = "done"
            else:
                state = self._stuck() or self.job.poll()
                if state == "again":
                    return self.state
                self.message = self.job.message
                if state == "running":
                    return self.state
                self.elapsed += self.job.elapsed
            if state == "failed" and self._too_big():
                return self.state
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
                    self.result["notes"] = [score.fill(FLAT_NOTE, at=score._place(self.flat["at"]))] + self.flat["notes"]
                self._end("done", tr("Done"))
                return self.state
            if state == "done":
                rows = self._read()
                if rows is None:
                    return self.state
                if self.like is None and self.before is None and may_matter(rows):
                    self.before, self.first = rows, self.job
                    self.meshing = max(self.meshing, float(self.job.timings.get("mesh") or 0.0))
                    self._close()
                    self.job, self.message = None, tr("Once more with finer elements at the edge of what is held")
                    return self.state
                self._done(rows, self.job)
                if self.like is not None and not self.last and not finer_there(self.like, self.result):
                    if not self.also:  # (the highest stress is at another place now, which nobody asked to be finer: once more, with it)
                        self.also = deciding(self.result)
                        self._close()
                        self.job, self.message = None, tr("Once more with finer elements where the stress is highest now")
                        return self.state
                    self.result = None
                    self._end("failed", NOT_FINER)
                    return self.state
                if self._flat():
                    return self.state
            self._end(state, score.fill(NO_MESH, sizes=self._sizes_said()) if self.refused and state == "failed" else self.job.message)
        except SimulationError as exc:
            self._end("failed", str(exc))
        except Exception as exc:
            place = traceback.extract_tb(exc.__traceback__)[-1]
            warn("shape check: %s: %s (%s, line %d)" % (type(exc).__name__, exc, os.path.basename(place.filename), place.lineno))
            self._end("failed", FAULT)
        return self.state

    @staticmethod
    def _room(nodes):
        """SimulationError when a finer mesh of so many nodes does not fit into what is free of the computer's memory."""
        needs, free = score.memory_for(nodes), free_memory()
        if free is not None and needs > free:
            log("shape check: a finer mesh of about %d nodes needs about %.1f GB, %.1f GB are free" % (nodes, needs, free))
            raise SimulationError(score.fill(score.NO_ROOM, needed=score.fmt(needs, 2), free=score.fmt(free, 2)))

    def _guard(self, job):
        """The job does not begin to solve a mesh that came out too big, nor again what its solver just died of: no memory."""
        begin, again = job._stage_input, job._solve_again_with_spooles

        def beginning():
            nodes = job._plain.node_count
            if job._slices is None and job._case_index == 0:
                if nodes > OVER_NODES:
                    raise SimulationError(TOO_BIG)
                if self.like is not None:
                    if nodes in (self.like.get("nodes"), self.also and (self.result or {}).get("nodes")) and self.flat is None:  # (the same mesh again: three solves of 162,198 nodes, 31 minutes, 2026-12-24)
                        raise SimulationError(NOT_FINER)
                    self._room(nodes)
            begin()

        def once_again():
            if job._returncode in (-9, 137):  # (Linux ends a program that takes the last of the memory)
                raise SimulationError(NO_MEMORY)
            return again()

        job._stage_input, job._solve_again_with_spooles = beginning, once_again

    def _too_big(self):
        """After a job that failed: True when its mesh came out too big, and it is made once more with fewer small elements (the first one of a
        body: with bigger ones everywhere)."""
        nodes = (self.job.mesh_info or {}).get("nodes") or 0
        if self.job.message.startswith(NO_MEMORY):
            self.job.message = score.fill(score.RAN_OUT, count="%d" % nodes)
        if self.job.message != TOO_BIG:
            return False
        log("shape check: the mesh has %d nodes, too many" % nodes)
        self.job.message = score.TOO_MANY
        if self.made_again or self.before is not None or self.flat is not None:
            return False
        self.made_again = True
        if self.like is None:
            self.element_size = 1.4 * (self.element_size or self.usual)
        self.most = 0.95 * min(OVER_NODES * (self.planned or nodes) / nodes, MOST_NODES)  # (the plan was that far off)
        self._close()
        self.job, self.message = None, tr("Once more with fewer small elements")
        return True

    @staticmethod
    def _mesh_another_way(job):
        """The job's mesh gets OTHER_WAY as soon as there is one."""
        start = job._start_mesh

        def meshing():
            if "Algorithm2D" in job._mesh.PropertiesList:
                job._mesh.Algorithm2D = OTHER_WAY
            start()

        job._start_mesh = meshing

    def _stuck(self):
        """Ends a mesher that goes round for ever. None: it does not; "again": the body is meshed another way; "failed": stuck once more
        (the job's message says it)."""
        job, thread = self.job, getattr(self.job, "_thread", None)
        if getattr(job, "stage", "") != "mesh" or getattr(job, "_process", None) is None or thread is None:
            return None
        now = clock()
        if thread is not self.watched:
            self.watched, self.since = thread, now
        limit = max(STUCK, STUCK_TIMES * self.meshing)
        if now - self.since < limit:
            return None
        self.watched = None
        job.cancel()
        thread.join(20.0)
        job.poll()
        warn("shape check: the mesher was not done after %.0f s and was stopped%s" % (limit, "" if self.other_way else "; meshing another way"))
        self.elapsed += job.elapsed
        if self.other_way:
            job.message = HUNG
            self.refused = ""
            return "failed"
        self.other_way = True
        self._close()
        self.job, self.message = None, tr("The mesher got stuck: meshing another way")
        return "again"

    def _read(self):
        """measuring()'s rows, or None while there is more to look at: READ seconds at a time."""
        started = time.monotonic()
        if self.reading is None:
            self.reading, self.message = measuring(self.job.study, self.rims, lambda mesh: self._skin(mesh, True), self.setup.asked), tr("Looking for the weakest place")
        while time.monotonic() - started < READ:
            try:
                next(self.reading)
            except StopIteration as end:
                self.reading = None
                self.elapsed += time.monotonic() - started
                return end.value
        self.elapsed += time.monotonic() - started
        return None

    def _done(self, rows, job):
        """The result, from the rows of the last solve."""
        self.job = job
        self.meshing = max(self.meshing, float(job.timings.get("mesh") or 0.0))
        self.result = Answer(judged(rows, self.before, self.like and self.like.get("rims"), self.rims), volume=geometry_facts.as_given(self.shape, "Volume"))
        self.result["sharp"] = self._sharp(rows)
        for key in ("own", "cut", "round"):
            near_ = [{"safety": p["safety"], "at": p["at"]} for row in rows for p in row.get("points") or () if key == "round" and p["round"]]
            self.result[key] = min([u for row in rows for u in row.get(key) or ()] + near_, key=lambda u: u["safety"], default=None)
        self.result["mass"] = self.result["volume"] * float(self.setup.material.get("density") or 0.0) * 1e-9
        self.result["notes"] = score.at_rims(self.result["rims"], self.result, self.setup.asked) + score.at_crease(self.result) + ([score.at_corner(self.result["sharp"]["at"])] if self.result["sharp"] else []) + score.at_cut(self.result) + score.at_met(self.result) + self.notes + self._worth_saying()
        if self.refused:
            self.result["notes"].append(UNEVEN if self.plain else score.fill(OTHER_SIZE, size=score.fmt(self.usual, 2), used=score.fmt(self.element_size, 2)))
        self.result["element"] = self.made  # (0: the usual size)
        self.result["usual"] = self.usual
        self.result["seconds"] = round(self.elapsed, 1)
        mesh = (self.job.summary or {}).get("mesh") or {}
        self.result["nodes"] = mesh.get("nodes")
        found = _sim().results(job.study, self.result["cases"][0]["id"])
        self.result.sizes = SizesOf(found.mesh) if found is not None and found.mesh is not None else None
        self.result.meshing, self.result.other_way = self.meshing, self.other_way
        self.result.spots = json.loads(getattr(job.study, SPOTS_PROP, "") or "[]")
        self.result.number = self.number
        self.result.close, self.result.weak, self.result.must = near(rows, self.result, self.setup.asked) if self.result["safety"] else ((), (), 0)
        for case in self.result["cases"]:
            log("shape check: %s: safety factor %s, %s MPa at %s, %s; elements %s mm there, evenness %s" % (
                case["label"], score.fmt(case["safety"] or 0.0, 4), score.fmt(case["stress"] or 0.0, 4),
                ", ".join(score.fmt(v, 4) for v in case["at"] or ()), case["where"], score.fmt(case["edge"], 3), score.fmt(case["even"], 2)))

    def _sharp(self, rows):
        """{"safety", "at"} where the highest stress of a load case, or one within a tenth of it, lies within an element of a sharp
        inside corner that a person drew (the lowest of them), or None: of the part, or of a body to keep. What a held edge does is judged()
        already."""
        found = [dict(p, safety=min(p["safety"], core.SAFETY_CAP)) for row in rows for p in row.get("points") or ()]
        for place in sorted(found, key=lambda f: f["safety"]):
            near_ = max(0.5, place["edge"])
            if place["own"] or all(inside_corner(s, place["at"], near_) for s in (self.setup.shape, self.shape)):
                return place
        return None

    def _skin(self, mesh, later=False):
        """What the stress in the creases of a grown skin counts with: creases.Skin."""
        import Part

        kept = [r["shape"] for r in self.setup.regions if isinstance(r.get("shape"), Part.Shape)]  # (a study's own regions say "sphere" there)
        old = [s for s in [self.setup.shape] + kept if s is not None]
        return creases.Skin(self.shape, Part.Compound([f for s in old for f in s.Faces]), mesh, getattr(self.setup, "limits", None),
                            getattr(self.setup, "cube", 0.0), later)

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
            self.job, self.message = None, tr("Meshing again with elements of {size} mm", size=score.fmt(self.element_size, 2))
            return True
        if now["even"] < FLAT:
            self.result = first if (first["safety"] or 0.0) < (now["safety"] or 0.0) else now
            self.result["notes"] = [score.fill(FLAT_NOTE, at=score._place(self.result["at"]))] + self.result["notes"]
        return False

    def _again(self):
        """After a try that failed: True when the mesher refused the body and another element size is tried."""
        said = self.job.message
        if "could not mesh" not in said:
            self.refused = ""  # (with another size it was meshed, and something else went wrong)
            return False
        log("shape check: no mesh with elements of %.3g mm: %s" % (self.element_size or self.usual, said))
        self.refused = self.refused or said
        if self.plain:
            return False
        self._close()
        self.plain = not self.sizes
        self.element_size = self.usual * self.sizes.pop(0) if self.sizes else self.usual
        self.job, self.message = None, tr("Meshing again with elements of {size} mm", size=score.fmt(self.element_size, 2))
        return True

    def _sizes_said(self):
        tried = [1.0] + [f for f in OTHER_SIZES if f not in self.sizes]
        return ", ".join(score.fmt(self.usual * f, 2) for f in tried)

    def _end(self, state, message):
        self.state, self.message, self.reading = state, message, None
        self._close()
        self.job = None if state != "done" else self.job
        log("shape check %s: %s" % (state, message))

    def _close(self):
        """The scratch document goes."""
        name, self._doc = self._doc, None
        if name and name in App.listDocuments():
            from . import insert, refind, simulation

            design = App.ActiveDocument
            active = design.Name if design is not None and design.Name != name else None
            try:
                App.closeDocument(name)
            except Exception as exc:
                warn("shape check: %s" % exc)
            insert.restore_active_document(active)
            simulation.forget_shapes(name)
            refind.forget_since(self._known)
            self._known = []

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
        self._end("cancelled", tr("Cancelled."))

    def _worth_saying(self):
        """The solve's notes. A few stretched elements in a free-formed body are nothing a person can or need do something
        about; many are."""
        mesh = (self.job.summary or {}).get("mesh") or {}
        few = int(mesh.get("over_limit") or 0) * 50 < int(mesh.get("elements") or 0)
        return [n for n in self.job.notes if not (few and "mesh elements are stretched" in n)]

    def wait(self, timeout=None):
        end = None if timeout is None else time.time() + timeout
        while self.poll() == "running":
            if end is not None and time.time() > end:
                self.cancel()
                self.state, self.message = "failed", tr("The check took longer than {seconds} s.", seconds="%d" % (timeout),)
            elif self.busy is not None:
                self.busy.join(0.05)
        return self.state


def check_part(shape, setup, element_size=0.0, timeout=None, like=None, part=1.0):
    """Check.result, waiting; raises SimulationError with a sentence when the part cannot be checked."""
    check = Check(shape, setup, element_size, like, part)
    if check.wait(timeout) != "done":
        raise SimulationError(check.message)
    return check.result
