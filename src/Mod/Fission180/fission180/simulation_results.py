# SPDX-License-Identifier: LGPL-2.1-or-later
"""The RESULTS tab of a Static Stress study, the document side (no Qt): a study's results as
arrays ready to draw (node places, the outer surface of the mesh, displacements, every result's
values), the numbers the legend and Results Details show, and the report.

Nothing here changes the document: the results come from the engine (simulation.results /
summary, the study's last solve) and everything made from them is kept in memory only. The
rules are simulation_results_core.py; the display and the commands simulation_results_ui.py.
Spec: docs/fission180/parity/simulation.md, section "Results".
"""

import base64
import os
import time

import FreeCAD as App

from . import shape_box, simulation, simulation_balance, warn
from . import simulation_core as sim
from . import simulation_molding_core as molding_core
from . import simulation_motion_core as motion
from . import simulation_nonlinear_core as nl
from . import simulation_results_core as core
from . import simulation_shake_core as shake_core
from . import simulation_steps_core as steps_core
from . import simulation_studies_core as rules
from . import simulation_time_core as time_core
from . import simulation_setup_core as setup_core
from . import simulation_simplify as simplify
from .i18n import known_text, shown as as_shown, tfmt, tjoin, tr, trn
from .saved_words import known_words

SimulationError = sim.SimulationError
_CACHE = {}  # (document, study) -> ResultData of its last solve
_STRAIN = ("strain_1", "strain_3", "exx", "eyy", "ezz", "exy", "eyz", "ezx")


def _mesh_of(result, places):
    """What tells the mesh of a result from every other one. Its name does not: FreeCAD gives a new mesh the name of one
    that is gone, in the same design and in a new one called like a closed one. None: it has none."""
    mesh = getattr(result, "Mesh", None)
    return None if mesh is None else (mesh.Document.Uid, mesh.Name, mesh.ID, places)


class ResultData:
    """A study's last results in arrays (numpy). points: (n, 3) node places in design
    coordinates, in the result's node order; tets: (m, 4 or 10) node indices of the
    tetrahedra; surface: simulation_results_core.surface() of them; displacement: (n, 3).
    like: another result set's data; its mesh is used again when the two share it."""

    def __init__(self, study, case=None, like=None):
        import numpy as np

        results = simulation.results(study, case)
        if results is None:
            raise SimulationError(core.NO_RESULTS)
        self.study = study
        self.case = case  # (None: the active load case's)
        self.results = results
        self.result = results.result
        self.stamp = stamp(study)
        self.solved = simulation.summary(study).get("solved")
        mesh = results.mesh
        if mesh is None:
            raise SimulationError(tr("The results have no mesh: solve the study again."))
        self.mesh_of = _mesh_of(self.result, len(results.node_ids))
        if like is not None and self.mesh_of and like.mesh_of == self.mesh_of:
            # (another mode of the same solve: they share one mesh)
            self.points, self.tets, self.surface = like.points, like.tets, like.surface
        else:
            self._read_mesh(mesh, results)
        vectors = list(self.result.DisplacementVectors)
        if len(vectors) == len(self.points):
            self.displacement = np.asarray([(v.x, v.y, v.z) for v in vectors], dtype=float)
        else:
            self.displacement = np.zeros_like(self.points)
        self.max_displacement = (
            float(np.linalg.norm(self.displacement, axis=1).max()) if len(self.points) else 0.0
        )
        if len(self.points):
            span = self.points.max(axis=0) - self.points.min(axis=0)
            self.diagonal = float(np.linalg.norm(span))
        else:
            self.diagonal = 0.0
        self._values = {}
        self._stats = {}
        self._straight = None
        self._boxes = None
        self._tet_bodies = None
        self._bodies = None
        self._subsets = {}  # tuple of body indices shown -> (rows, surface, straight)
        if like is not None and self.points is like.points:
            for name in ("_straight", "_boxes", "_tet_bodies", "_bodies", "_subsets"):
                setattr(self, name, getattr(like, name))

    def _read_mesh(self, mesh, results):
        """Fills in points, tets and surface."""
        import numpy as np

        index = {n: i for i, n in enumerate(results.node_ids)}
        points = []
        for p in results.points:
            points.append((p.x, p.y, p.z) if p is not None else (0.0, 0.0, 0.0))
        self.points = np.asarray(points, dtype=float).reshape((-1, 3))
        tets = []
        width = None
        for element in mesh.Volumes:
            nodes = mesh.getElementNodes(element)
            if width is None:
                width = 10 if len(nodes) >= 10 else 4
            if len(nodes) < 4:
                continue
            row = [index.get(n, -1) for n in nodes[:width]]
            if len(row) == width and min(row) >= 0:
                tets.append(row)
        self.tets = np.asarray(tets, dtype=np.int64).reshape((-1, width or 4))
        self.surface = core.surface(self.points, self.tets)

    def values(self, key):
        """numpy array of a result at every node (NaN where there is none)."""
        import numpy as np

        if key not in self._values:
            try:
                if key in _STRAIN:
                    raw = self._strain(key)
                else:
                    raw = self.results.values(key)
            except Exception as exc:
                raise SimulationError(tr("No {result} in these results: {error}", result=core.result_name(key), error=exc))
            out = np.asarray([float("nan") if v is None else float(v) for v in raw], dtype=float)
            if len(out) != len(self.points):
                raise SimulationError(
                    tr("The {result} values do not match the mesh: solve the study again.", result=sim.result_title(key))
                )
            self._values[key] = out
        return self._values[key]

    def _strain(self, key):
        """Strain components and principal strains from the solve's strain tensor (CalculiX's
        E, as FreeCAD reads it): normal strains as they are, principal ones its eigenvalues, shear
        ones as the angle a right corner changes by (twice the tensor's: shear stress / G)."""
        import numpy as np

        r = self.result
        comps = [
            np.asarray(list(getattr(r, "NodeStrain" + c)), dtype=float)
            for c in ("XX", "YY", "ZZ", "XY", "YZ", "XZ")
        ]
        if key == "exx":
            return comps[0].tolist()
        if key == "eyy":
            return comps[1].tolist()
        if key == "ezz":
            return comps[2].tolist()
        if key in ("exy", "eyz", "ezx"):
            return (2.0 * comps[3 + ("exy", "eyz", "ezx").index(key)]).tolist()
        largest, smallest = core.principal(*comps)
        return (largest if key == "strain_1" else smallest).tolist()

    def stats(self, key):
        """{"min", "max", "min_index", "max_index", "min_at", "max_at"} of a result: the
        engine's summary when it has it (the numbers Results Details and the report show),
        worked out from the values otherwise. Kept once worked out (these results do not
        change: a new solve makes a new ResultData)."""
        if key in self._stats:
            return dict(self._stats[key])
        done = simulation.summary(self.study, self.case).get("stats", {}).get(key)
        values = self.values(key)
        if done and done.get("count"):
            out = dict(done)
        else:
            out = sim.stats([None if v != v else v for v in values.tolist()])
            out["min_at"] = self.place(out["min_index"])
            out["max_at"] = self.place(out["max_index"])
        self._stats[key] = dict(out)
        return out

    def whole_range(self, key):
        """(lowest, highest) of a result over every moment of a solve that has several (one colour
        scale for all of them), None for other results."""
        span = (simulation.summary(self.study, self.case).get("spans") or {}).get(key)
        return tuple(span) if span else None

    def largest_movement(self):
        """The largest movement, of every moment together where there are several: the deformation is
        drawn to one scale over all of them."""
        span = self.whole_range("displacement")
        return span[1] if span else self.max_displacement

    def place(self, index):
        try:
            if index is None or index < 0:
                return None
            return [float(c) for c in self.points[int(index)]]
        except Exception:
            return None

    def deformed(self, factor):
        """(n, 3) node places with the displacement drawn `factor` times."""
        return self.points + float(factor) * self.displacement

    def straight(self):
        """The mesh as straight tetrahedra (for a slice)."""
        if self._straight is None:
            self._straight = core.straight_tets(self.tets)
        return self._straight

    def bodies(self):
        """The bodies these results are of (the solve's per-body rows; a body hidden since is
        still one of them: the engine's study_bodies() leaves hidden bodies out)."""
        if self._bodies is None:
            found = []
            try:
                doc = self.study.Document
                for key in simulation.summary(self.study, self.case).get("bodies") or {}:
                    body = _body_for_key(doc, key)
                    if body is not None and body not in found:
                        found.append(body)
                if not found:
                    found = list(simulation.study_bodies(self.study))
            except Exception:
                found = []
            self._bodies = found
        return self._bodies

    def tet_bodies(self):
        """Per tetrahedron the index (into bodies()) of the body it lies in, -1 when none was
        found: its centre tested in each body's shape (worked out once, on first use; one body:
        no test)."""
        import numpy as np

        if self._tet_bodies is not None:
            return self._tet_bodies
        owners = np.full(len(self.tets), -1, dtype=np.int64)
        found = self.bodies()
        if len(found) <= 1 or not len(self.tets):
            owners[:] = 0 if found else -1
            self._tet_bodies = owners
            return owners
        from . import bodies as body_tools

        centres = self.points[self.tets[:, :4]].mean(axis=1)
        size = float(self.diagonal or 1.0)
        for k, body in enumerate(found):
            try:
                shape = body_tools.global_shape(body, copy=False)
                box = shape_box.plain(shape)  # (never too small, as that of the drawn part is)
            except Exception:
                continue
            pad = 1e-6 * size
            near = np.flatnonzero(
                (owners < 0)
                & (centres[:, 0] >= box.XMin - pad)
                & (centres[:, 0] <= box.XMax + pad)
                & (centres[:, 1] >= box.YMin - pad)
                & (centres[:, 1] <= box.YMax + pad)
                & (centres[:, 2] >= box.ZMin - pad)
                & (centres[:, 2] <= box.ZMax + pad)
            )
            for i in near.tolist():
                try:
                    if shape.isInside(App.Vector(*centres[i]), pad, True):
                        owners[i] = k
                except Exception:
                    continue
        self._tet_bodies = owners
        return owners

    def subset(self, shown):
        """(tetrahedron rows, surface, straight tetrahedra) of the bodies `shown` (indices into
        bodies()); the elements of no body found count as shown."""
        import numpy as np

        key = tuple(sorted(int(k) for k in shown))
        if key not in self._subsets:
            owners = self.tet_bodies()
            rows = np.flatnonzero(np.isin(owners, list(key)) | (owners < 0))
            tets = self.tets[rows]
            self._subsets[key] = (rows, core.surface(self.points, tets), core.straight_tets(tets))
        return self._subsets[key]

    def locate(self, point):
        """Where a point of the unloaded part lies in the mesh: (straight tetrahedron row,
        barycentric weights) or None outside it (Point Probes)."""
        if self._boxes is None:
            self._boxes = core.tet_boxes(self.points, self.straight())
        return core.locate(self.points, self.straight(), point, self._boxes)

    def at(self, where, key):
        """A result's value at locate()'s place (NaN where it has none)."""
        return float(core.at_point(self.values(key), self.straight(), where))

    def moved(self, where):
        """The displacement (x, y, z) at locate()'s place."""
        return core.at_point(self.displacement, self.straight(), where)


def _body_for_key(doc, key):
    """The body a result summary's per-body key names: its label, or "label (component)"
    when two bodies of the study share a label (simulation.body_key)."""
    key = str(key)
    for obj in doc.getObjectsByLabel(key):
        if hasattr(obj, "Shape"):
            return obj
    if key.endswith(")") and " (" in key:
        label, parent = key[:-1].rsplit(" (", 1)
        for obj in doc.getObjectsByLabel(label):
            if not hasattr(obj, "Shape"):
                continue
            try:
                group = obj.getParentGeoFeatureGroup()
            except Exception:
                group = None
            if group is not None and parent in (group.Label, group.Name):
                return obj
            if group is None and parent == obj.Name:
                return obj
    return None


def stamp(study):
    """What identifies a study's last solve: a new solve gives a new stamp."""
    obj = simulation.result_object(study)
    done = simulation.summary(study)
    return (
        getattr(obj, "ID", None),
        done.get("solved"),
        done.get("seconds"),
        (done.get("mesh") or {}).get("nodes"),
    )


def kind_of(study):
    return simulation.study_data(study)["type"]


def shown_kind(study, case=None):
    """What the results shown (or those of `case`) are shown as: the study's type, or rules.SHAKE for
    how a part shakes at a frequency."""
    return rules.shown_kind(kind_of(study), case or simulation.shown_case(study))


def _shake_units(study):
    """(length unit, how many make 1 mm, stress unit, how many make 1 MPa) of the design."""
    length = core.design_unit("displacement", design_length_unit(study.Document))
    stress = core.design_unit("von_mises", design_length_unit(study.Document))
    return length, core.convert(1.0, length), stress, core.convert(1.0, stress)


def targets_of(study):
    """The safety factor targets a study's results start with."""
    from . import shape_study_body

    return shape_study_body.targets_of(study) or core.DEFAULT_TARGETS  # (the check of an optimized body: what was wanted)
def _step_units(study):
    """(length unit, stress unit) of the sentences on a study solved step by step."""
    length = design_length_unit(study.Document)
    return core.design_unit("displacement", length), core.design_unit("von_mises", length)


def _step_verdict(study, case=None):
    """verdict() of a study solved step by step: how far it came, moved and yielded. Its safety factor
    does not judge it: past the yield point the stress hardly rises any more."""
    done = simulation.summary(study, case)
    state, head, more = steps_core.verdict(kind_of(study), done, *_step_units(study))
    more += _solve_words(done)
    wrong = doubt(study, case)
    if wrong:
        return "doubt", wrong, [tr("As it was solved: {verdict}", verdict=head)] + more
    return state, head, more
def verdict(study, lower=None, upper=None, case=None, rows=None):
    """(state, headline, [sentences]) of a study's results: the safety factor against the
    targets, or for a study without one what its frequencies, load factors or temperatures mean
    (simulation_studies_core.headline)."""
    kind = kind_of(study)
    lower, upper = core.targets(*(targets_of(study) if lower is None and upper is None else (lower, upper)))
    if nl.stepped(kind):
        return _step_verdict(study, case)
    if rules.has_safety(kind):
        state, head, advice = core.verdict(
            min_safety(study, case),
            lower,
            upper,
            weakest_body(study, rows, case),
            doubt(study, case),
            breaks(study, case),
            lattice_words(study, case),
        )
        return state, head, advice + said(study, case)
    done = dict(simulation.summary(study, case), words=said(study, case), stale=_told_stale(study, kind))
    if done.get("shake"):
        return (shake_core.state(done["shake"]), done["words"][0], done["words"][1:])
    return rules.headline(kind, done)


def is_estimate(study, case=None):
    """Whether a 3D-printed body is in the results: their numbers are estimates."""
    from . import simulation_print_core as print_core

    rows = (simulation.summary(study, case).get("bodies") or {}).values()
    return any(print_core.MARK in str(row.get("material")) for row in rows)


def short_verdict(study, lower, upper, case=None):
    """(state, a few words) for the legend."""
    state, text = _short_verdict(study, lower, upper, case)
    if text and is_estimate(study, case):
        text = tr("{verdict} (3D-printed: an estimate)", verdict=text)
    return state, text


def _short_verdict(study, lower, upper, case=None):
    kind = kind_of(study)
    if nl.stepped(kind):
        if doubt(study, case):
            return core.short_verdict(None, lower, upper, doubt(study, case))
        length = _step_units(study)[0]
        return nl.short(kind, simulation.summary(study, case), steps_core.writers(length, "MPa")[0])
    if rules.has_safety(kind):
        return core.short_verdict(
            min_safety(study, case), lower, upper, doubt(study, case), breaks(study, case),
            lattice_words(study, case),
        )
    done = simulation.summary(study, case)
    if done.get("shake"):
        units = _shake_units(study)[:2]
        return shake_core.state(done["shake"]), shake_core.short(done["shake"], *units)
    if done.get("molding"):
        return rules.short_headline(kind, done)
    if done.get("moments"):
        return "none", time_core.short(done, heat_unit(study.Document))
    return rules.short_headline(kind, dict(done, words=said(study, case), stale=_told_stale(study, kind)))


def _told_stale(study, kind):
    """Whether the headline itself says that the results are out of date (a cooling study's: no green then)."""
    return kind == "electronics_cooling" and out_of_date(study)


def _kept(sentences):
    """The sentences a solve kept with the design (they are saved in English)."""
    return [known_words(str(s)) for s in sentences or [] if s]


def _solve_words(done):
    words = _kept(done.get("words"))
    words += [n for n in _kept(done.get("notes")) if "ESTIMATE" in n]
    first = [label for label, b in (done.get("bodies") or {}).items() if b.get("breaks_first")]
    if first:
        words.append(sim.BREAKS_FIRST % (", ".join(first), tr("The safety factor")))
    return words


def said(study, case=None):
    """What the solve said about its results in the design's units: the sentences of a mode
    study, the temperatures and the heat of a thermal one."""
    done = simulation.summary(study, case)
    if done.get("molding"):
        shown = molding_core.sentences(done["molding"], *mold_units(study.Document)[1:])
        return shown + _kept(done.get("notes"))
    words = _solve_words(done)
    if done.get("stepped"):
        mm, mpa = steps_core.writers(*_step_units(study))
        return nl.sentences(done["stepped"], done, mm, mpa) + words
    if done.get("shake"):
        return shake_core.sentences(done["shake"], *_shake_units(study)) + words
    words += simulation.own_solver.ask(study, "said", case, default=[])
    if done.get("moments"):
        words += time_core.sentences(done, heat_unit(study.Document))
    elif done.get("heat"):
        words += rules.heat_sentences(done, heat_unit(study.Document))
    return words


def mold_units(doc):
    """(say(°C), stress(MPa), length(mm)): the numbers of a fill estimate as the design shows them."""
    unit = design_length_unit(doc)
    heat, stress, length = heat_unit(doc), core.design_unit("von_mises", unit), core.design_unit(
        "displacement", unit
    )
    return (
        lambda t: "%s %s" % (sim.fmt(core.convert(t, heat), 3), heat),
        lambda v: "%s %s" % (sim.fmt(core.convert(v, stress), 2), stress),
        lambda v: "%s %s" % (sim.fmt(core.convert(v, length), 3), length),
    )


def mold_rows(study, case=None):
    """[[name, text]] of the numbers of a fill estimate, with a head; [] for other results."""
    fill = simulation.summary(study, case).get("molding")
    if not fill:
        return []
    return [["", molding_core.ESTIMATE]] + [
        list(row) for row in molding_core.rows(fill, *mold_units(study.Document))
    ]


def heat_unit(doc):
    """The design's unit of temperature: °C, or °F in an inch or foot design."""
    return core.design_unit("temperature", design_length_unit(doc))


def limits(study, case=None):
    """What the study leaves out: the sentence under its results and in its report."""
    if simulation.summary(study, case).get("moments") and not (
        nl.stepped(kind_of(study)) or kind_of(study) == rules.MOLDING
    ):
        return time_core.LIMITS
    if shown_kind(study, case) == rules.SHAKE:
        return shake_core.LIMITS
    return core.limits(kind_of(study))


# -- heat over time --------------------------------------------------------------------------------
_HISTORY = {}  # (document, study, load case) -> (stamp, times, values) of the result last asked for


def history(study, case=None, result="temperature"):
    """(times (s), a result's values: a row per moment, a column per node) of a study solved over
    several moments; case: a load case's (the active one's by default)."""
    import numpy as np

    case = case or simulation.active_case(study)
    key = (study.Document.Name, study.Name, case)
    ids = [
        i
        for i in simulation.solved_cases(study)
        if rules.is_moment(i) and rules.load_case_of(i) == case
    ]
    if not ids or kind_of(study) == rules.MOLDING:
        raise SimulationError(NO_HISTORY)
    mark = (simulation.summary(study).get("solved"), len(ids), result) + tuple(
        getattr(simulation.result_object(study, i), "ID", None) for i in (ids[0], ids[-1])
    )
    found = _HISTORY.get(key)
    if found is None or found[0] != mark:
        rows = simulation.summary(study, ids[0])["moments"]
        fields = []
        for i in ids:
            results = simulation.results(study, i)
            if results is None:
                raise SimulationError(DROPPED)
            fields.append(results.values(result))
        found = (mark, [r["seconds"] for r in rows], np.asarray(fields, dtype=float))
        _HISTORY[key] = found
    return found[1], found[2]


NO_HISTORY = (
    tr("This study has no temperatures over time: switch on Heat over Time in the Study Settings of a "
    "Thermal study and solve it.")
)


def history_at(study, data, where, result="temperature"):
    """[value per moment] at ResultData.locate()'s place, or at a node (its number)."""
    _times, fields = history(study, rules.load_case_of(data.case) if data.case else None, result)
    if isinstance(where, int):
        return fields[:, where].tolist()
    row, weights = where
    return (fields[:, data.straight()[row]] @ weights).tolist()


# -- how much it shakes, at any frequency ----------------------------------------------------------
_SWINGS = {}  # (document, study, load case) -> (stamp, Swings)
MOST_PLACES = 3000  # of the whole part that its curve looks at


class Swings:
    """How far the places of a shaking part swing at any frequency (the solve's modes and the push at
    rest added up again): the numbers of Shake Curve and the AI's at_hz."""

    def __init__(self, study, case):
        import numpy as np

        ids = [i for i in simulation.solved_cases(study) if rules.load_case_of(i) == case]
        rest = rules.set_id(rules.SHAKE_PREFIX, 0, case)
        if rest not in ids:
            raise SimulationError(NO_SWINGS)
        done = simulation.summary(study, rules.set_id(rules.SHAKE_PREFIX, 1, case))
        self.hz, self.damping = done["shake"]["hz"], done["shake"]["damping"]
        self.modes_hz = [r["hz"] for r in done["modes"]]
        self.gains = [r["gain"] for r in done["modes"]]

        def shape(i):
            found = simulation.results(study, i)
            if found is None:
                raise SimulationError(DROPPED)
            return np.asarray([(v.x, v.y, v.z) for v in found.displacements()], dtype=float)

        self.rest = shape(rest)
        self.shapes = np.array([shape(rules.mode_id(r["number"], case)) for r in done["modes"]])
        # (the places that move the most: of each shape and of the push at rest, and some all over)
        top = [int((f * f).sum(axis=1).argmax()) for f in list(self.shapes) + [self.rest]]
        step = max(1, len(self.rest) // MOST_PLACES)
        self.some = np.unique(np.concatenate([np.arange(0, len(self.rest), step), top]))

    def at(self, hz, nodes=None, weights=None):
        """How far (mm) places swing at `hz`: nodes: their numbers; weights: of one place between
        them (then one number); None: the place that swings the most of the whole part."""
        import numpy as np

        rows = self.some if nodes is None else np.asarray(nodes)
        fields, rest = self.shapes[:, rows], self.rest[rows]
        if weights is not None:
            fields = np.einsum("mnc,n->mc", fields, weights)[:, None, :]
            rest = (np.asarray(weights) @ rest)[None, :]
        u = shake_core.swing(fields, self.gains, rest, hz, self.modes_hz, self.damping)
        found = shake_core.reach(u)
        return float(found.max()) if nodes is None else found


NO_SWINGS = (
    tr("This study does not know how much the part shakes: switch on Shake at a Frequency in the Study "
    "Settings of a Modal Frequencies study and solve it.")
)


def swings(study, case=None):
    """The Swings of a study solved with Shake at a Frequency (of a load case: the active one)."""
    case = case or simulation.active_case(study)
    key = (study.Document.Name, study.Name, case)
    done = simulation.summary(study)
    mark = done.get("solved"), done.get("seconds"), len(done.get("modes") or ())
    found = _SWINGS.get(key)
    if found is None or found[0] != mark:
        found = _SWINGS[key] = (mark, Swings(study, case))
    return found[1]


def data(study, fresh=False, case=None):
    """The study's ResultData (kept until the study is solved again); raises SimulationError
    when it has no results. case: a load case's (not kept: the report draws it once)."""
    if case is not None and case != simulation.shown_case(study):
        return ResultData(study, case, _CACHE.get((study.Document.Name, study.Name)))
    key = (study.Document.Name, study.Name)
    current = stamp(study)
    found = _CACHE.get(key)
    if fresh or found is None or found.stamp != current:
        found = ResultData(study, like=None if fresh else _CACHE.pop(key, None))
        _CACHE[key] = found
    return found


def forget(doc_name=None):
    """Drop the kept results of a document (all documents when None)."""
    for key in list(_CACHE):
        if doc_name is None or key[0] == doc_name:
            _CACHE.pop(key, None)
    for kept in (_HISTORY, _SWINGS):
        for key in list(kept):
            if doc_name is None or key[0] == doc_name:
                kept.pop(key, None)


def has_results(study):
    """True when the study's last results are here to show (solved, and kept with the design
    if it was reopened: sim-core's keep_results)."""
    try:
        if study is None or simulation.result_object(study) is None:
            return False
        return not results_dropped(study)
    except Exception:
        return False


def results_dropped(study):
    """Solved, but its results were not saved with the design (the study's Keep results
    setting off): only the numbers are left; solve again to see them."""
    dropped = getattr(simulation, "results_dropped", None)
    try:
        return bool(dropped(study)) if dropped is not None else False
    except Exception:
        return False


DROPPED = (
    tr("The results of this study were not kept with the design (Study Settings: Keep the results "
    "in the design file): solve it again to see them.")
)


def out_of_date(study):
    try:
        return bool(simulation.out_of_date(study))
    except Exception as exc:
        warn("results: could not check whether the study changed: %s" % exc)
        return False


# -- what Results Details and the report show ------------------------------------------------------
# (what the other study types keep per body)
OTHER_BODY_KEYS = ("plastic_max", "breaks_first", "mode_max", "temperature_min", "temperature_max", "conductivity")
OTHER_BODY_KEYS += ("fill_time_max", "wall_thickness_max")


def body_rows(study, case=None):
    """Per body: {"body", "material", "basis", "strength", "von_mises_max", "safety_min",
    "displacement_max"} (the solve's numbers, and the strength the safety factor divides), of
    load case `case` (the active one by default)."""
    done = simulation.summary(study, case)
    basis = done.get("safety_basis") or simulation.settings(study)["safety_basis"]
    per_body = done.get("bodies") or {}
    rows = []
    found = {b.Label: b for b in simulation.study_bodies(study)}
    for label, entry in per_body.items():
        strength, breaks = None, {}
        material = simulation.material_label(entry.get("material"))
        body = found.get(label)
        used = entry.get("basis") or basis  # (a study solved before bodies had their own)
        if used not in sim.SAFETY_BASES:
            used = "yield"
        if entry.get("strength") is not None:
            strength = entry["strength"]
        elif entry.get("yield") and used == "yield":  # (Advanced Properties: a yield strength typed)
            strength = entry["yield"]
        elif body is not None:
            try:
                name, props, _source = simulation.study_material(study, body)
                strength = sim.strength(props, used)
                if used == "yield" and strength is not None and sim.breaks_first(props):
                    breaks = {"breaks_first": True}
            except Exception:
                strength = None
        rows.append(
            {
                "body": label,
                "material": material,
                "basis": used,
                "strength": strength,
                "von_mises_max": entry.get("von_mises_max"),
                "safety_min": entry.get("safety_min"),
                "displacement_max": entry.get("displacement_max"),
                **breaks,
                **{key: entry[key] for key in OTHER_BODY_KEYS if key in entry},
            }
        )
    return rows


def min_safety(study, case=None):
    stats = simulation.summary(study, case).get("stats", {}).get("safety") or {}
    value = stats.get("min")
    return value if isinstance(value, (int, float)) else None


def weakest_body(study, rows=None, case=None):
    """The name of the body with the lowest safety factor when the study has several bodies
    (Results Details and the report say where it is), else None."""
    try:
        rows = [r for r in (rows or body_rows(study, case)) if r.get("safety_min") is not None]
    except Exception:
        return None
    if len(rows) < 2:
        return None
    return min(rows, key=lambda r: r["safety_min"])["body"]


def breaks(study, case=None):
    """Whether the body with the lowest safety factor breaks there instead of yielding: it is judged
    by its ultimate tensile strength (chosen, or because that is the lower one)."""
    rows = [
        b
        for b in (simulation.summary(study, case).get("bodies") or {}).values()
        if b.get("safety_min") is not None
    ]
    weakest = min(rows, key=lambda b: b["safety_min"]) if rows else {}
    return bool(weakest.get("breaks_first")) or weakest.get("basis") == "ultimate"


def balance(study, case=None):
    """What was asked against what the constraints took (simulation_balance.compare), or None for
    a study solved before that was checked."""
    return simulation.summary(study, case).get("balance")


def force_unit(doc):
    """(unit, newtons in one) of the design: N, or lbf in an inch or foot design."""
    unit = setup_core.unit_set(design_length_unit(doc))["force"]
    return unit, setup_core.unit_factor("force", unit)


def moment_unit(doc):
    unit = setup_core.unit_set(design_length_unit(doc))["moment"]
    return unit, setup_core.unit_factor("moment", unit)


def doubt(study, case=None):
    """Why these results are not to be trusted yet: loads and reactions that do not add up, or
    more movement than a linear study is right for, 4-node elements ("" when none)."""
    found = balance(study, case)
    said = simulation_balance.sentence(found, *force_unit(study.Document)) if found else ""
    done = simulation.summary(study, case)
    return said or known_text(done.get("moves_far")) or sim.linear_doubt(done.get("mesh"))


def lattice_words(study, case=None):
    """What these results do not say of the lattices in the study ("" when there is none)."""
    rows = simulation.summary(study, case).get("lattice") or {}
    return tjoin(" ", [known_words(str(row.get("said") or "")) for row in rows.values()])


def reaction_moments(study, case=None):
    """{constraint: (mx, my, mz)} N mm, about the middle of what each holds ({} for a study
    solved before they were worked out)."""
    found = simulation.summary(study, case).get("reactions") or {}
    out = {}
    for label, row in found.items():
        if isinstance(row, dict) and row.get("moment"):
            out[str(label)] = tuple(float(c) for c in row["moment"])
    return core.clean_reactions(out) if out else out


def reactions(study, case=None):
    """The reaction force at each constraint, {label: (fx, fy, fz)} in N, when the engine
    worked them out at the solve (summary "reactions"); None when it did not."""
    found = simulation.summary(study, case).get("reactions")
    if not found:
        return None
    out = {}
    try:
        items = found.items() if isinstance(found, dict) else found
        for label, vector in items:
            if isinstance(vector, dict):
                vector = (vector.get("x", 0.0), vector.get("y", 0.0), vector.get("z", 0.0))
            out[str(label)] = tuple(float(c) for c in list(vector)[:3])
    except Exception as exc:
        warn("results: reaction forces unreadable: %s" % exc)
        return None
    return core.clean_reactions(out) if out else None


def bolts(study, case=None):
    """[(bolt connector's label, {"axial", "shear", "moment", "torsion" (N, N mm), "stress"
    (MPa), "preload" (N), "diameter" (mm)})] of the last solve, by name."""
    found = simulation.summary(study, case).get("bolts") or {}
    return sorted(found.items())


def reaction_places(study):
    """{constraint label: (x, y, z)} the middle of the faces each constraint holds, in design
    coordinates (where Reaction Force puts its tags)."""
    from . import bodies as body_tools

    out = {}
    for item in simulation.items(study, case="active"):
        try:
            if item.Suppressed or not simulation.is_holding(item):
                continue
            points = []
            for obj, subs in item.References or []:
                subs = [subs] if isinstance(subs, str) else list(subs or [])
                shape = body_tools.global_shape(obj, copy=False)
                for sub in subs or []:
                    try:
                        points.append(shape.getElement(sub).CenterOfMass)
                    except Exception:
                        continue
                if not subs:
                    points.append(shape.CenterOfMass)
            if points:
                n = float(len(points))
                out[item.Label] = (
                    sum(p.x for p in points) / n,
                    sum(p.y for p in points) / n,
                    sum(p.z for p in points) / n,
                )
        except Exception:
            continue
    return out


def _picks_text(item):
    """What a constraint or load is on, in plain words: "Bracket: 2 faces", "Beam: 1 edge,
    1 corner", "Block: whole body" (never FreeCAD's element names such as Face10)."""
    parts = []
    try:
        for obj, subs in item.References or []:
            subs = [subs] if isinstance(subs, str) else list(subs or [])
            subs = [s.split(".")[-1] for s in subs if s]
            counts = []
            faces, edges, corners = (
                sum(1 for s in subs if s.startswith(prefix)) for prefix in ("Face", "Edge", "Vertex")  # no-tr
            )
            if faces:
                counts.append(trn("{n} face", "{n} faces", faces))
            if edges:
                counts.append(trn("{n} edge", "{n} edges", edges))
            if corners:
                counts.append(trn("{n} corner", "{n} corners", corners))
            parts.append(
                tfmt("{body}: {picks}", body=obj.Label, picks=tjoin(", ", counts) if counts else tr("whole body"))
            )
    except Exception:
        pass
    return tjoin("; ", parts) or "-"


def report_data(
    study, title=None, author="", images=(), lower=None, upper=None, unit_of=None, case=None
):
    """The dict simulation_results_core.report_html() turns into the report, of load case
    `case` (the active one by default). unit_of(result) gives the unit of the results table
    (the legend's), else Fission 180's own (mm, MPa)."""
    from . import __version__

    case = case or simulation.shown_case(study)
    kind = kind_of(study)
    loads_of = rules.load_case_of(case)
    done = simulation.summary(study, case)
    settings = simulation.settings(study)
    mesh = settings["mesh"]
    gravity = simulation.case_gravity(study, loads_of)
    basis = simulation.study_basis(study)
    breaking = any(b.get("breaks_first") for b in (done.get("bodies") or {}).values())
    heat = heat_unit(study.Document)
    if unit_of is not None and core.unit_ok("temperature", unit_of("temperature")):
        heat = unit_of("temperature")
    weighs = tr("Off")
    if gravity["on"]:
        weighs = tr("On, {acceleration} m/s2 along {direction}", acceleration=core.fmt(gravity["g"] / 1000.0), direction=gravity["direction"])
    rows = [
        (tr("Average element size"), tr("{percent} % of the model size", percent=core.fmt(mesh["size_pct"]))),
        (tr("Element order"), tr("Parabolic") if mesh["order"] == "parabolic" else tr("Linear", about="elements with straight sides")),
        (tr("Curved elements"), tr("Yes") if mesh["curved"] else tr("No")),
        *([] if kind in rules.HEAT_ONLY + (rules.MOLDING,) else [(tr("Gravity"), weighs)]),
        *([(tr("Safety factor based on"), sim.basis_title(basis, breaking))] if rules.has_safety(kind) else []),
        *rules.setting_rows(kind, settings, core.convert, heat),
        *(
            time_core.setting_rows(settings, lambda t: rules.degrees(t, heat))
            if time_core.over_time(kind, settings)
            else []
        ),
        *steps_core.setting_rows(kind, settings),
        *(shake_core.setting_rows(settings) if shake_core.shakes(kind, settings) else []),
        *(
            []
            if kind == rules.MOLDING
            else [
                (
                    tr("Contacts"),
                    tr("Separation, unless a pair says otherwise")  # (motion.pair_type: not the static setting)
                    if motion.moving(kind)
                    else tr("{contact}, {tolerance} mm tolerance",
                        contact=sim.contact_title(settings.get("contacts", "bonded")),
                        tolerance=core.fmt(settings["contact_tolerance"]),
                    ),
                )
            ]
        ),
    ]
    rows = simulation.own_solver.ask(study, "report_rows", default=rows)
    simplified = simplify.describe(study)
    if simplified:
        rows.append((tr("Simplify"), simplified))
    materials = []
    for body in simulation.study_bodies(study):
        try:
            name, props, source = simulation.study_material(study, body)
        except Exception:
            continue
        label = simulation.material_label(name)
        if source == "study":
            label = tr("{material} (study only)", material=label)
        if kind == rules.MOLDING:
            from . import simulation_molding

            row = simulation_molding.plastic_of(study, body)[1]
            materials.append((body.Label, label, row["source"] if row else "-"))
            continue
        if kind in rules.HEAT_ONLY:
            materials.append((body.Label, label, core.fmt_plain(props.get("conductivity"))))
            continue
        materials.append(
            (
                body.Label,
                label,
                core.fmt_plain(props.get("youngs_mpa")),
                core.fmt_plain(props.get("poisson")),
                core.fmt_plain(props.get("density")),
                core.fmt_plain(props.get("yield_mpa")),
                core.fmt_plain(props.get("ultimate_mpa")),
                (
                    tr("Ultimate tensile strength (it is lower than the yield strength)")
                    if sim.breaks_first(props) and simulation.body_basis(study, body) == "yield"
                    else sim.basis_title(simulation.body_basis(study, body))
                ),
            )
            + (
                (core.fmt_plain(props.get("conductivity")), core.fmt_plain(props.get("expansion")))
                if kind == "thermal_stress"
                else ()
            )
        )
    constraints, loads = [], []
    for item in simulation.items(study, case=loads_of):
        info = simulation.item_data(item)
        if info.get("category") == "mesh":
            continue
        try:
            title_kind = sim.kind_info(info["category"], info["kind"])["title"]
            detail = sim.describe(info["category"], info["kind"], info["options"])
            detail += steps_core.curve_words(kind, info)
        except Exception:
            title_kind, detail = info.get("kind", "?"), ""
        if item.Suppressed:
            detail = tr("{details} (suppressed)", details=detail)
        where = _picks_text(item)
        if info["category"] == "load" and sim.kind_info("load", info["kind"]).get("family") == (
            "global"
        ):
            where = tr("Every body")
        row = (item.Label, title_kind, where, detail)
        (constraints if info["category"] == "constraint" else loads).append(row)
    mesh_done = done.get("mesh") or {}
    mesh_rows = [
        (tr("Nodes"), mesh_done.get("nodes", "-")),
        (tr("Elements"), mesh_done.get("elements", "-")),
        (tr("Average element size (mm)"), core.fmt(mesh_done.get("size"))),
        (tr("Element order"), tr("Parabolic") if mesh_done.get("order") == "parabolic" else tr("Linear", about="elements with straight sides")),
    ]
    results = []
    stats = done.get("stats") or {}
    shown = shown_kind(study, case)
    for key in core.result_keys(shown):
        st = stats.get(key)
        if not st or rules.has_modes(shown):  # (a shape has no size: the list of modes instead)
            continue
        unit = unit_of(key) if unit_of is not None else None
        if unit is None or not core.unit_ok(key, unit):
            results.append((key, st.get("min"), st.get("max"), sim.result_unit(key)))
        else:
            results.append(
                (key, core.convert(st.get("min"), unit), core.convert(st.get("max"), unit), unit)
            )
    stress = unit_of("von_mises") if unit_of is not None else None
    stress = stress if stress and core.unit_ok("von_mises", stress) else "MPa"
    length = unit_of("displacement") if unit_of is not None else None
    length = length if length and core.unit_ok("displacement", length) else "mm"
    speed = (unit_of("velocity") if unit_of is not None else None) or "m/s"
    columns, bodies_rows, _safety = core.body_table(
        shown, body_rows(study, case), stress, length, heat
    )
    reaction_rows = []
    force, per = force_unit(study.Document)
    for label, vector in sorted((reactions(study, case) or {}).items()):
        fx, fy, fz = [c / per for c in vector]
        total = (fx * fx + fy * fy + fz * fz) ** 0.5
        reaction_rows.append((label, core.fmt(fx), core.fmt(fy), core.fmt(fz), core.fmt(total)))
    convergence = None
    adaptive = done.get("adaptive") or {}
    if adaptive.get("passes"):
        try:
            plan = sim.adaptive_plan(simulation.settings(study).get("adaptive"))
        except Exception:
            plan = None
        key = adaptive.get("result")
        unit = unit_of(key) if unit_of is not None and core.is_result(key) else None
        convergence = core.convergence(adaptive, plan[1] if plan else None, unit)
    lower, upper = core.targets(lower, upper)
    notes = []
    if done.get("solved"):
        notes.append(
            tr(
                "Solved on this computer by Fission 180's own solver on {date} in {seconds} s.",
                date=done["solved"],
                seconds=core.fmt(done.get("seconds")),
            )
            if rules.own_solver(kind)
            else tr(
                "Solved on this computer by {program} (mesh by Gmsh) on {date} in {seconds} s.",
                program="Fission 180" if kind == rules.MOLDING else "CalculiX",  # no-tr
                date=done["solved"],
                seconds=core.fmt(done.get("seconds")),
            )
        )
    notes += _kept(done.get("notes"))  # (what the solve said)
    extra = {"thermal": [tr("Conductivity (W/(m K))")]}
    material_columns = list(core.MATERIAL_COLUMNS)
    if kind == rules.MOLDING:
        material_columns = material_columns[:2] + [tr("Where its numbers come from")]
    elif kind in rules.HEAT_ONLY:
        material_columns = material_columns[:2] + extra["thermal"]
    elif kind == "thermal_stress":
        material_columns += extra["thermal"] + [tr("Expansion (um/(m K))")]
    return {
        "title": title or tr("{study} report", study=study.Label),
        "author": author,
        "date": time.strftime("%Y-%m-%d %H:%M"),
        "version": __version__,
        "design": study.Document.Label,
        "study": (
            tfmt(
                "{study}, {load_case}",
                study=study.Label,
                load_case=simulation.case_label(
                    study, case if rules.is_moment(case) else rules.load_case_of(case)
                ),
            )
            if len(simulation.load_cases(study)) > 1 or rules.is_moment(case)
            else study.Label
        ),
        "study_type": sim.study_type_title(simulation.study_data(study).get("type")),
        "settings": rows,
        "materials": materials,
        "constraints": constraints,
        "loads": loads,
        "contacts": "" if kind == rules.MOLDING else _contacts_text(study),
        "mesh": mesh_rows,
        "convergence": convergence,
        "results": results,
        "modes": (
            rules.mode_rows(kind, done["modes"])
            if done.get("modes")
            else steps_core.moment_table(kind, done, length, stress, speed)
            if done.get("stepped")
            else (
                time_core.moment_rows(done["moments"], lambda t: rules.degrees(t, heat))
                if done.get("moments") and not done.get("molding")
                else None
            )
        ),
        "molding": mold_rows(study, case),
        "heat": rules.heat_rows(done.get("heat"), heat) if done.get("heat") else None,
        "limits": limits(study, case),
        "material_columns": material_columns,
        "bodies": bodies_rows,
        "body_columns": columns,
        "body_units": (stress, length),
        "reactions": reaction_rows,
        "reaction_unit": force,
        "bolts": [
            (label, core.fmt(b["diameter"]))
            + tuple(core.fmt(b[k]) for k in ("preload", "axial", "shear", "moment", "stress"))
            for label, b in bolts(study, case)
        ],
        "verdict": verdict(study, lower, upper, case),
        "out_of_date": out_of_date(study),
        "images": list(images),
        "notes": notes,
    }


def _contacts_text(study):
    """The report's sentence on the study's contacts: each touching pair with its type."""
    try:
        pairs = simulation.contacts(study)
    except Exception:
        pairs = []
    if not pairs:
        return tr("No bodies of the study touch.")
    return tr("Bodies that touch: {contacts}.", contacts=tjoin("; ", [
        tr("{body} and {other}, {contact}", body=a.Label, other=b.Label, contact=sim.contact_title(kind))
        for a, b, kind in pairs
    ]))  # fmt: skip


IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".webp": "image/webp",
}


def image_source(path):
    """A picture file as a data: URL (the report is one file that can be mailed)."""
    kind = IMAGE_TYPES.get(os.path.splitext(str(path))[1].lower(), "image/png")
    with open(path, "rb") as handle:
        return "data:%s;base64,%s" % (kind, base64.b64encode(handle.read()).decode("ascii"))


def write_report(
    study,
    path,
    title=None,
    author="",
    images=(),
    lower=None,
    upper=None,
    cover=None,
    more=(),
    unit_of=None,
):
    """Write the study's report to `path` (HTML). images: [(caption, png file)]; cover: the
    report's own fields {"summary", "logo" and "picture" (image files), "project",
    "approver", "revision"}; more: [(another study, its images)] in the same report. Returns
    the path."""
    entries = [(study, images)] + list(more)
    studies = []
    for one, pictures in entries:
        if not has_results(one):
            raise SimulationError(tfmt("{study}: {error}", study=one.Label, error=core.NO_RESULTS))
        # pictures: [(caption, png)] of the case shown, or {load case: [(caption, png)]}
        by_case = pictures if isinstance(pictures, dict) else {None: pictures}
        embedded_by = {}
        for case, rows in by_case.items():
            embedded_by[case] = []
            for caption, png in rows:
                try:
                    embedded_by[case].append((caption, image_source(png)))
                except Exception as exc:
                    warn("report: picture %s left out: %s" % (caption, exc))
        embedded = embedded_by.get(None, [])
        # a study with several load cases: a part per case (its pictures are the case shown)
        solved = simulation.solved_cases(one)
        if not solved:
            raise SimulationError(tfmt("{study}: {error}", study=one.Label, error=core.NO_RESULTS))
        shown = simulation.shown_case(one)
        if shown not in solved:  # (made after the solve: it has no results)
            shown = solved[0]
        if rules.is_set(shown):  # (a part per load case: its list of modes or moments, its pictures)
            of_case = {}
            for case in solved:
                own = rules.load_case_of(case)
                of_case.setdefault(own, simulation.shown_case(one, own))
            solved = [of_case.pop(rules.load_case_of(shown))] + list(of_case.values())
            pictured = {}
            for case, rows in embedded_by.items():
                own = rules.load_case_of(case or shown)
                pictured.setdefault(simulation.shown_case(one, own), []).extend(rows)
            embedded_by = pictured
        for case in [shown] + [c for c in solved if c != shown]:
            studies.append(
                report_data(
                    one,
                    title,
                    author,
                    embedded_by.get(case, embedded if case == shown else []),
                    lower,
                    upper,
                    unit_of,
                    case,
                )
            )
    data = dict(studies[0])
    data["studies"] = studies
    cover = dict(cover or {})
    for key in ("summary", "project", "approver", "revision"):
        if cover.get(key):
            data[key] = str(cover[key])
    for key, name in (("logo", "logo"), ("picture", "cover picture")):  # no-tr (the log)
        if cover.get(key):
            try:
                data[key] = image_source(cover[key])
            except Exception as exc:
                warn("report: %s left out: %s" % (name, exc))
    text = core.report_html(data)
    folder = os.path.dirname(os.path.abspath(path))
    if folder and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(as_shown(text))
    return path


def default_report_path(study):
    """Next to the design file when it was saved, else in the home folder."""
    doc = study.Document
    folder = os.path.dirname(doc.FileName) if doc.FileName else os.path.expanduser("~")

    def safe(text, default):  # (no character Windows refuses in a file name: ": ? * ...")
        out = "".join(c if c.isalnum() or c in " -_." else "_" for c in str(text)).strip(" .")
        return out or default

    return os.path.join(
        folder, "%s - %s.html" % (safe(doc.Label, "Design"), safe(study.Label, "Study"))
    )


def design_length_unit(doc):
    """The design's length unit (Document Settings > Units): "mm", "cm", "m", "in" or "ft"."""
    try:
        from . import browser_core

        schema = doc.getEnumerationsOfProperty("UnitSystem").index(doc.UnitSystem)
        return browser_core.unit_label(schema) or "mm"
    except Exception:
        return "mm"


def default_animation_path(study):
    """Like the report: next to the design file when it was saved, else in the home folder."""
    return default_report_path(study)[: -len(".html")] + " animation.gif"


def is_gui():
    return bool(App.GuiUp)
