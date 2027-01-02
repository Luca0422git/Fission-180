# SPDX-License-Identifier: LGPL-2.1-or-later
"""Injection Molding: an estimate of how molten plastic fills a part (simulation_studies.Side). No
CalculiX runs: the numbers are simulation_molding_flow.py's, on the study's mesh; the plastics, the
rules and the sentences are simulation_molding_core.py's. Spec:
docs/fission180/dev/briefs/track-h4-molding.md.

The fill is shown as moments ("t5", as Heat over Time's): each has its own Fill Time and Injection
Pressure; the other results stand once, in the last one (whole)."""

import importlib.util
import time

from . import bodies, mass_exact, warn
from . import simulation_core as core
from . import simulation_io as sio
from . import simulation_molding_core as molding
from . import simulation_studies as studies
from . import simulation_studies_core as rules
from . import simulation_time_core as time_core
from .i18n import tfmt, tjoin, tr

SimulationError = core.SimulationError
MOMENTS = 20
OWN = ("fill_time", "fill_pressure")  # what every moment has of its own
ALWAYS = ("eject_time", "wall_thickness")  # the same whether the melt is there yet or not


def _sim():
    from . import simulation

    return simulation


def works():
    """Whether numpy and SciPy are there."""
    try:
        return all(importlib.util.find_spec(name) is not None for name in ("numpy", "scipy"))
    except Exception:
        return False


# -- the study -------------------------------------------------------------------------------------------
def material_key(study, body):
    """The material library's key of what the study makes `body` of ("" for one it does not know)."""
    from . import material

    key = _sim().study_data(study)["materials"].get(body.Name)
    if key and material.entry(key) is not None:
        return key
    return material.key_of(body) or material.default_key()


def plastic_of(study, body):
    """(key, row of simulation_molding_core.PLASTICS), the row None when its flow is not known."""
    key = material_key(study, body)
    return key, molding.PLASTICS.get(key)


def begin(study):
    """A new study: a body whose own material has no flow data is taken as ABS in it."""
    sim = _sim()
    for body in sim.study_bodies(study):
        if plastic_of(study, body)[1] is None:
            sim.set_study_material(study, body, molding.DEFAULT_PLASTIC)


def material_text(doc, body, key):
    """The words under Study Materials for a body made of `key` (None: its own material)."""
    from . import material
    from . import simulation_results as results_data

    key = key or material.key_of(body) or material.default_key()
    say = results_data.mold_units(doc)[0]
    entry = material.entry(key) or {}
    return tjoin("\n", molding.material_lines(key, entry.get("label", str(key)), say))


def density(study, body):
    """kg/m3 of the cold plastic, None when its card has none."""
    from . import material

    _name, props = _sim().card(material.material_of(material.entry(material_key(study, body))))
    value = props.get("density")
    return float(value) if core._positive(value) else None


def locations(study, case=None):
    """The injection locations of a load case that count."""
    sim = _sim()
    return [
        item
        for item in sim.items(study, "load", case)
        if not item.Suppressed and sim.item_data(item)["kind"] == molding.LOCATION
    ]


def process(study):
    """The molding settings as a solve uses them (simulation_molding_core.process), None without a
    known plastic."""
    sim = _sim()
    for body in sim.study_bodies(study):
        plastic = plastic_of(study, body)[1]
        if plastic is not None:
            return molding.process(sim.settings(study)["molding"], plastic)
    return None


def checks(study, case):
    """[(level, sentence)] for simulation.precheck."""
    sim = _sim()
    found = sim.study_bodies(study)
    out = [] if works() else [("error", molding.NEEDS_SCIPY)]
    plastic = None
    for body in found:
        name = sim.material_label(sim.study_material(study, body)[0])
        plastic = plastic_of(study, body)[1]
        if plastic is None:
            out.append(("error", tfmt("{body}: {problem}", body=body.Label, problem=molding.no_data(name))))
    if found:
        out += molding.checks(
            sim.settings(study)["molding"], plastic, len(locations(study, case)), len(found)
        )
    return out


def missing(study):
    """What the solve dialog's Repair opens first (simulation_setup_core.repair_step)."""
    sim = _sim()
    out = {}
    for body in sim.study_bodies(study):
        if plastic_of(study, body)[1] is None:
            name = sim.material_label(sim.study_material(study, body)[0])
            out["no_flow"] = (body.Label, tfmt("{body}: {problem}", body=body.Label, problem=molding.no_data(name)))
            break
    if not locations(study, sim.active_case(study)):
        out["no_location"] = molding.NO_LOCATION
    return out


# -- where the plastic comes in --------------------------------------------------------------------------
def _element(obj, name):
    return bodies.global_shape(obj, copy=False).getElement(name.split(".")[-1])


def _nearest(element, point):
    """The point of an element that is nearest to `point`."""
    import Part

    return element.distToShape(Part.Vertex(point))[1][0][0]


def at_of(obj, sub, point):
    """Where on the element `point` (design coordinates) is, as the "at" of an Injection Location:
    shares of its range."""
    element = _element(obj, sub)
    if element.ShapeType == "Face":
        point = _nearest(element, point)
        u, v = element.Surface.parameter(point)
        u0, u1, v0, v1 = element.ParameterRange
        out = []
        for value, low, high, turn in ((u, u0, u1, 1), (v, v0, v1, 0)):
            wide = high - low
            if not low - 1e-9 <= value <= high + 1e-9:  # (a round face counts its angle on)
                value = low + (value - low) % 6.283185307179586
            out.append(round(min(max((value - low) / wide, 0.0), 1.0), 6) if wide > 0 else 0.5)
        return out
    if element.ShapeType == "Edge":
        value = element.Curve.parameter(_nearest(element, point))
        low, high = element.ParameterRange
        if not low - 1e-9 <= value <= high + 1e-9:
            value = low + (value - low) % 6.283185307179586
        return [round(min(max((value - low) / (high - low), 0.0), 1.0), 6)]
    return None


def place_on(obj, sub, at):
    """The point (design coordinates) of an Injection Location on an element."""
    element = _element(obj, sub)
    if element.ShapeType == "Vertex":
        return element.Point
    if element.ShapeType == "Edge":
        low, high = element.ParameterRange
        share = float(at[0]) if at else 0.5
        return element.valueAt(low + share * (high - low))
    if at is None or len(at) != 2:
        return _nearest(element, element.CenterOfMass)
    u0, u1, v0, v1 = element.ParameterRange
    point = element.valueAt(u0 + float(at[0]) * (u1 - u0), v0 + float(at[1]) * (v1 - v0))
    # (a place whose spot was cut away since is the nearest one that is left)
    return point if element.isInside(point, 1e-4, True) else _nearest(element, point)


def nearest(body, point):
    """((body, face name), shares) of the point of a body that is nearest to `point`."""
    import Part

    shape = bodies.global_shape(body, copy=False)
    spot = Part.Vertex(point)
    name = min(
        range(1, len(shape.Faces) + 1), key=lambda k: shape.Faces[k - 1].distToShape(spot)[0]
    )
    name = "Face%d" % name
    return (body, name), at_of(body, name, point)


def place_of(item):
    """The point (design coordinates) of an Injection Location, None when what it was on is gone."""
    sim = _sim()
    try:
        at = core.options("load", molding.LOCATION, sim.item_data(item)["options"])["at"]
        for obj, names, _moved in sim.resolve_picks(item):
            if names:
                return place_on(obj, names[0], at)
    except Exception as exc:
        warn("simulation: where %s is: %s" % (item.Label, exc))
    return None


# -- results ---------------------------------------------------------------------------------------------
def values(result, key):
    """The values of a result a moment's own object does not have: the last moment's, without the
    places the melt has not got to yet. None when there is none."""
    prop = _sim().HEAT_PROPS[key]
    for group in result.InList:
        for other in getattr(group, "Group", ()):
            if prop in other.PropertiesList and len(other.NodeNumbers) == len(result.NodeNumbers):
                got = list(getattr(other, prop))
                if key in ALWAYS:
                    return got
                here = getattr(result, _sim().HEAT_PROPS["fill_time"])
                return [v if t == t else float("nan") for v, t in zip(got, here)]
    return None


class Molding(studies.Side):
    """The estimate of one load case after the other (each its own injection locations)."""

    def __init__(self, job):
        super().__init__(job)
        self.found = None

    def begin(self):
        super().begin()
        self.found = None

    def input_slices(self):
        return self._prepare()

    def _prepare(self):
        """(turns on the caller's thread) what the estimate needs of the design, then its start."""
        job, sim = self.job, _sim()
        study = job.study
        job.slice_step = "input: molding"  # no-tr
        case = job._cases[job._case_index]
        body = job._owners[0]
        key, plastic = plastic_of(study, body)
        if plastic is None:
            raise SimulationError(molding.no_data(body.Label))
        places = []
        for item in locations(study, case):
            place = place_of(item)
            if place is None:
                raise SimulationError(
                    tr("{item} lost what it was on: edit it and pick again.", item=item.Label)
                )
            places.append([place.x, place.y, place.z])
        if not places:
            raise SimulationError(molding.NO_LOCATION)
        opts = sim.settings(study)["molding"]
        solid = density(study, body)
        volume = float(mass_exact.volume(job._model_shape))
        yield
        job.message = tr("Estimating how it fills")
        job._background_call(
            lambda: self._estimate(places, key, opts, solid, volume),
            "solve",
            tr("The fill could not be estimated"),
        )

    def _told(self, _share, words):
        self.job.message = tr("Estimate: {progress}", progress=words)

    def _estimate(self, places, key, opts, solid, volume):
        """(background) the whole estimate, and its values at every node of the mesh."""
        import numpy as np

        from . import simulation_molding_flow as flow

        job, plain = self.job, self.job._plain
        t = time.time()
        rows = np.array(list(plain.volumes.values()), dtype=np.int64)
        corners = np.unique(rows[:, :4])
        at = np.full(int(rows.max()) + 1, -1, dtype=np.int64)
        at[corners] = np.arange(len(corners))
        points = np.array([plain.nodes[n] for n in corners.tolist()], dtype=float)
        try:
            done, columns, fields = molding.estimate(
                points, at[rows[:, :4]], places, key, opts, solid, job._cancelled_check, self._told
            )
        except flow.Cancelled:
            raise sio.Cancelled()
        # (curved walls: the straight elements leave a little out)
        done["mass"] *= volume / done["volume"]
        done["volume"] = volume
        self.node_ids = [int(n) for n in np.unique(rows)]
        middle = {}  # node in the middle of an element's edge -> the corners at its ends
        if rows.shape[1] == 10:
            for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3)), 4):
                middle.update(
                    zip(rows[:, k].tolist(), zip(rows[:, a].tolist(), rows[:, b].tolist()))
                )
        ends = np.array([at[list(middle.get(n, (n, n)))] for n in self.node_ids])

        def every(column):
            return column[ends].mean(axis=1)

        self.columns_all = {name: every(column) for name, column in columns.items()}
        end = done["seconds"]
        self.times = [end * k / MOMENTS for k in range(MOMENTS + 1)]
        clock = np.array([row[0] for row in fields])
        self.pressures = []
        for now in self.times[:-1]:
            k = int(np.clip(np.searchsorted(clock, now), 1, max(len(clock) - 1, 1)))
            if len(clock) < 2:
                self.pressures.append(every(fields[0][1]))
                continue
            share = np.clip((now - clock[k - 1]) / max(clock[k] - clock[k - 1], 1e-12), 0.0, 1.0)
            self.pressures.append(every(fields[k - 1][1] * (1 - share) + fields[k][1] * share))
        self.found = done
        job.timings["estimate"] = time.time() - t

    def solved(self):
        """The background work is done: the results next (no result file to read)."""
        self.ready = self.found is not None
        if not self.ready:
            raise SimulationError(tr("The fill could not be estimated."))
        self.job.stage, self.job.message = "results", tr("Making the results")
        return True

    def _columns_at(self, k):
        """{result: values} of a moment."""
        import numpy as np

        whole = self.columns_all
        if k == MOMENTS:
            return whole
        there = whole["fill_time"] <= self.times[k] + 1e-12
        out = {
            name: column if name in ALWAYS else np.where(there, column, np.nan)
            for name, column in whole.items()
        }
        out["fill_pressure"] = np.where(there, self.pressures[k], np.nan)
        return out

    def _body_row(self, rows):
        import numpy as np

        times, thick = self.columns_all["fill_time"][rows], self.columns_all["wall_thickness"][rows]
        got = np.isfinite(times)
        return {
            "fill_time_max": float(times[got].max()) if got.any() else None,
            "wall_thickness_max": float(np.nanmax(thick)),
        }

    def gather(self):
        case = self.job._cases[self.job._case_index]
        names = _sim().HEAT_PROPS
        fill = self.found
        shares = {row[0]: row[1] for row in fill["history"]}
        moments = [{"number": k, "seconds": t} for k, t in enumerate(self.times)]
        ids = [rules.moment_id(k, case) for k in range(len(moments))]
        sets, by_case, spans = [], {}, {}
        body_rows = self.body_rows(self._body_row)
        clock = sorted(shares)
        for k, row in enumerate(moments):
            columns = self._columns_at(k)
            kept = columns if k == MOMENTS else {name: columns[name] for name in OWN}
            sets.append(
                {
                    "case": ids[k],
                    "label": time_core.moment_label(row),
                    "columns": {names[key]: column for key, column in kept.items()},
                }
            )
            stats = self.stats_of(columns)
            before = [t for t in clock if t <= row["seconds"] + 1e-12]
            row["filled"] = shares[before[-1]] if before else 0.0
            for key, st in stats.items():
                low, high = spans.get(key, (st["min"], st["max"]))
                spans[key] = (min(low, st["min"]), max(high, st["max"]))
            by_case[ids[k]] = {"moment": k, "stats": stats, "bodies": body_rows}
            yield
        words = molding.sentences(fill)
        self.part = {
            "sets": sets,
            "by_case": by_case,
            "labels": {i: time_core.moment_label(row) for i, row in zip(ids, moments)},
            "shown": ids[-1],
            "load": {
                "moments": moments,
                "spans": {key: list(span) for key, span in spans.items()},
                "molding": fill,
                "words": words,
            },
            "judged": None,
            "said": tjoin(" ", words),
        }
