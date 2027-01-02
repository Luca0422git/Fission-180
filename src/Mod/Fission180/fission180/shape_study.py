# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shape Optimization, the document side (no Qt): the study's criteria and Preserve Regions, its pre-check, its solve and
what is kept of it. Spec: docs/fission180/dev/briefs/next-shape.md; rules: shape_study_core.py; what the part is asked for:
shape_setup.py; the check of the new body: shape_study_check.py. simulation_own.py calls this module.

A study is an ordinary simulation study of type "shape_optimization". Its criteria are JSON in CRITERIA_PROP, its Preserve
Regions study items of category "preserve". What a solve found is on the study too: the numbers in its result summary
("shape"), the body in SOLID_PROP and its surface with colours in MESH_PROP. A solve is no undo step; Create Body
(shape_study_body.py) is one."""

import hashlib
import json
import time

import FreeCAD as App

from . import bodies, log, shape_setup, shape_study_make, warn
from . import shape_study_check as checking
from . import shape_study_core as score
from . import simulation_core as core
from . import simulation_extras as extras
from . import simulation_own as own
from .i18n import tfmt, tjoin, tr, trn
from .saved_words import known_all, known_words

SimulationError = core.SimulationError
CRITERIA_PROP = "Fission180ShapeCriteria"  # JSON, shape_study_core.options
SOLID_PROP = "Fission180ShapeSolid"  # Part shape, design coordinates
MESH_PROP = "Fission180ShapeMesh"  # shape_study_core.pack_mesh
_ORIGINALS = {}  # (what the part and its loads are) -> the numbers of its check


def _sim():
    from . import simulation

    return simulation


def optimize(problem, options, progress):
    """The engine, in a program of its own: the window keeps answering (a place for the tests to put another one)."""
    from . import own_process, shape_opt_core, voxel_core

    return own_process.run(shape_opt_core.optimize, problem, options, progress=progress, stopped=voxel_core.Stopped)


# -- criteria and regions ------------------------------------------------------------------------------
def is_shape(study):
    return study is not None and _sim().study_data(study)["type"] == score.KIND


def criteria(study):
    return score.options(bodies.load_meta(study, CRITERIA_PROP))


def set_criteria(study, new):
    """Change some of the criteria (inside the caller's undo step)."""
    data = dict(criteria(study), **(new or {}))
    bodies.add_prop(study, "App::PropertyString", CRITERIA_PROP, "Fission180")
    bodies.save_meta(study, CRITERIA_PROP, score.options(data))
    _sim()._clean(study)
    return criteria(study)


def regions(study):
    return _sim().items(study, score.CATEGORY)


def add_region(study, refs, opts=None, label=None):
    return _sim().add_item(study, score.CATEGORY, "region", refs, opts, label)


def the_body(study):
    """The one body the study works on: the only one it has, else the one its constraints and loads are on."""
    sim = _sim()
    found = sim.study_bodies(study)
    if not found:
        raise SimulationError(tr("The study has no solid body."))
    if len(found) == 1:
        return found[0]
    names = set()
    for item in sim.items(study, "all"):
        if item.Suppressed:
            continue
        for obj, _sub in sim._picks(item.References):
            body = obj if bodies.is_body(obj) else bodies.body_of(obj)
            if body is not None:
                names.add(body.Name)
    on = [b for b in found if b.Name in names]
    if len(on) == 1:
        return on[0]
    if not on:
        raise SimulationError(tr("Hold the part first (Structural Constraints): the study works on the body that is held and loaded."))
    raise SimulationError(tr("A Shape Optimization study works on one body, and its constraints and loads are on {bodies}. Make a "
                          "study for each, or join them (Combine).", bodies=core.both(b.Label for b in on)))


def problem():
    """Why no shape can be worked out on this computer, "" when it can."""
    try:
        import numpy  # noqa: F401
        import scipy.sparse.linalg  # noqa: F401
    except Exception:
        return tr("Shape Optimization needs SciPy, which this copy of Fission 180 does not have (a headset or a phone).")
    try:
        for name in ("gmsh", "ccx"):
            _sim()._binary(name)
    except Exception as exc:
        return tr("Every new shape is checked with a Static Stress study, and that cannot run here: {error}", error=exc)
    return ""


# -- what simulation_own.py asks -----------------------------------------------------------------------
def clone(study, copy):
    set_criteria(copy, criteria(study))


def fingerprint(study):
    return json.dumps(criteria(study), sort_keys=True)


def fingerprint_bodies(study):
    """The body a solve depends on: a study of the whole design goes on when another body comes (its own new one, by Create
    Body, too). None while that is not clear."""
    try:
        return [the_body(study)]
    except SimulationError:
        return None


ONLY_WEIGHT = (
    tr("Only its own weight acts on the part, so whatever carries nothing but itself goes away, whole ends too. Keep what must stay "
    "with Preserve Region, or add the load it is there for."))


def spoken(doc):
    """A function that puts a sentence's lengths in the unit the design shows."""
    from . import simulation_browser as browser
    from . import simulation_setup_core as setup_core

    unit = browser._units(doc).get("length") or "mm"
    factor = setup_core.unit_factor("length", unit)
    return lambda text: score.in_units(text, unit, factor)


def _imperial(doc):
    from . import simulation_browser as browser

    return browser._units(doc).get("mass") == "lb"


def precheck(study, case="active"):
    """[(level, sentence)]: "error" (cannot solve) or "warning"."""
    say = spoken(study.Document)
    return [(level, say(text)) for level, text in _precheck(study, case)]


def _precheck(study, case):
    sim = _sim()
    out = [("error", why) for why in (problem(),) if why]
    opts = criteria(study)
    try:
        body = the_body(study)
    except SimulationError as exc:
        return out + [("error", str(exc))]
    name, props, _source = sim.study_material(study, body)
    out += [("error", tfmt("{name}: {text}", name=body.Label, text=t)) for t in core.material_problems(name, props)]
    density = float(props.get("density") or 0.0)
    if density <= 0:
        out.append(("error", tr("{name} has no density, so its weight is not known: choose another study material.", name=name)))
    if not core.strength(props, sim.body_basis(study, body)):
        level = "error" if opts["goal"] == "light" else "warning"
        out.append((level, tr("{name} has no strength, so nobody can say whether the new shape holds: choose another study material.", name=name)))
    if props.get("printed"):
        out.append(("error", tr("{body} is 3D printed with an infill in this study: a shape is worked out for solid material. Set it "
                    "to solid in Study Materials.", body=body.Label)))
    if sim.lattices.key(body) is not None:
        out.append(("error", tr("{body} has a lattice: a shape is worked out for solid material.", body=body.Label)))
    shape = bodies.global_shape(body, copy=False)
    volume, area, box = shape.Volume, shape.Area, shape.BoundBox
    if len(shape.Solids) > 1:
        out.append(("error", tr("{body} is made of {count} separate pieces: join them, or make a study for each.", body=body.Label, count="%d" % (len(shape.Solids),))))
    out += [("error", t) for t in score.problems(opts, volume * density * 1e-9, _imperial(study.Document))]
    if volume > 0:
        thin = score.too_coarse(volume, area, score.cube_size(volume, (box.XLength, box.YLength, box.ZLength), opts))
        if thin:
            out.append(("warning", thin))
    lost = [i.Label for i in sim.lost_items(study)]
    if lost:
        out.append(("error", trn("{list} lost what it was on: edit and pick again.", "{list} lost what they were on: edit and pick again.", len(lost), list=tjoin(", ", lost))))
    held = loaded = False
    for item in sim.items(study, case=case):
        if item.Suppressed:
            continue
        data = sim.item_data(item)
        category, kind = data["category"], data["kind"]
        why = shape_setup.refusal(category, kind, data["options"]) if category in ("constraint", "load") else ""
        if why:
            out.append(("error", score.fill(shape_setup.NOT_USED, item=item.Label, reason=why)))
        held = held or category == "constraint"
        loaded = loaded or category == "load"
    if not held:
        out.append(("error", tr("Nothing holds the part: add a constraint (a Fixed face is the simplest).")))
    if not loaded and not extras.acts_on_mass(study, case) and not sim.case_gravity(study, sim.active_case(study) if case == "active" else case)["on"]:
        out.append(("error", tr("Nothing pushes on the part: add a load. The shape follows the loads.")))
    elif not loaded and not regions(study):
        out.append(("warning", ONLY_WEIGHT))
    if held:
        for piece, free in sim.not_held(study, [], case):
            if body in piece:
                out.append(("error", tr("{body} is not held enough: it could still {motions}. Add a constraint that stops it (a Fixed face is "
                            "the simplest).", body=body.Label, motions=core.either(free))))
    return out


def browser_handlers(study):
    """{menu entry: function} for the rows of browser_rows."""
    from . import shape_study_ui as ui

    return {
        "Shape Criteria": lambda: ui.open_criteria(study),
        "Symmetry": lambda: ui.open_symmetry(study),
        "Preserve Region": lambda: ui.open_region(study),
    }


def has_result(study):
    return bool(found(study))


def browser_rows(study):
    from . import simulation_browser as browser
    from . import simulation_setup_core as setup_core

    units = browser._units(study.Document)
    lost = {i.Name for i in _sim().lost_items(study)}
    name = study.Name
    rows = [setup_core._item_node(name, browser._item_row(i, lost, units)) for i in regions(study)]
    words = score.words(criteria(study), lambda kg: score.weight_text(kg, units.get("mass") == "lb"),
                        lambda mm: setup_core.format_quantity(mm, "length", 3, units.get("length")))
    node = setup_core.bcore._node
    return [
        node("shape_criteria:" + name, words, "sim_shape_criteria", "sim_shape_criteria", name, None, study=name,
             tip=tr("What the shape is worked out for (double-click: Shape Criteria)")),
        node("shape_preserve:" + name, tr("Preserve Regions"), "folder", "sim_shape_regions", name, None, children=rows, study=name,
             tip=tr("Areas that stay as they are; what is held or loaded stays by itself")
             if criteria(study)["keep_loaded"] else tr("Areas that stay as they are")),
    ]


def show(study):
    if not App.GuiUp:
        return False
    from . import shape_study_view

    return shape_study_view.show(study)


def make_job(study):
    return ShapeJob(study)


# -- what is kept of a solve ---------------------------------------------------------------------------
def found(study):
    """The "shape" of the last solve's summary ({} when there is none): "state", "text", "advice", "original", "target",
    "new" (the three columns of the table), "wanted", "cube", "facts", ..."""
    shape = _sim().summary(study).get("shape") or {}
    if not shape:
        return shape
    # (kept in English, shown in the language of now)
    out = dict(shape, text=known_words(shape.get("text")), doubt=known_words(shape.get("doubt")), notes=known_all(shape.get("notes")))
    if out.get("advice"):
        out["advice"] = dict(out["advice"], text=known_words(out["advice"].get("text")))
    return out


def solid_of(study):
    """The body the last solve found (design coordinates), or None."""
    shape = getattr(study, SOLID_PROP, None)
    return shape if shape is not None and not shape.isNull() else None


def mesh_of(study):
    """(points, triangles, stress for each point in MPa) of its surface, or None."""
    text = getattr(study, MESH_PROP, "")
    return score.unpack_mesh(text) if text else None


def _keep(study, solid, mesh_text, summary):
    sim = _sim()
    bodies.add_prop(study, "Part::PropertyPartShape", SOLID_PROP, "Fission180")
    bodies.add_prop(study, "App::PropertyString", MESH_PROP, "Fission180")
    setattr(study, SOLID_PROP, solid)
    setattr(study, MESH_PROP, mesh_text)
    sim._save(study, sim.RESULT_PROP, summary)


def _original_key(study, body):
    """What the check of the part as it is depends on (not the criteria: another target solves it only once)."""
    sim = _sim()
    name, props, _source = sim.study_material(study, body)
    rows = [sim._shape_facts(body), name, props, sim.body_basis(study, body)]
    rows += [sim._item_key(i) for i in sim.items(study, "all") if sim.item_data(i)["category"] in ("constraint", "load")]
    rows += [[c, extras.uniform_acceleration(study, c["id"])] for c in sim.load_cases(study)]
    return hashlib.sha1(json.dumps(rows, sort_keys=True, default=str).encode()).hexdigest()


# -- the solve -----------------------------------------------------------------------------------------
class ShapeJob(own.OwnJob):
    """density, grid, setup: the shape as it is now, for the preview (shape_study_view.py)."""

    STAGES = (
        ("model", tr("Reading the part")),
        ("shape", tr("Working out the shape")),
        ("body", tr("Making the body")),
        ("check", tr("Checking the body with a Static Stress study")),
        ("results", tr("Keeping the result")),
    )

    def __init__(self, study):
        super().__init__(study)
        self.setup = self.grid = self.density = None
        self.check = None
        self.original = None
        self.timings = {}
        self.say = spoken(study.Document)

    def poll(self):
        state = super().poll()
        self.message = self.say(self.message)
        if App.GuiUp:
            from . import shape_study_view

            shape_study_view.preview(self)
        return state

    # -- the part
    def stage_model(self):
        sim = _sim()
        try:  # (as simulation.Job: a face with another name after an edit is found again by its shape)
            repaired = sim.repair_picks(self.study)
            sim.refresh_signatures(self.study)
        except Exception as exc:
            warn("shape optimization: finding picks again: %s" % exc)
            repaired = []
        if repaired:
            self.notes.append(tr("The design changed, so Fission 180 found again the faces of {list} by their shape.", list=", ".join(repaired)))
        errors = [t for level, t in sim.precheck(self.study, "every") if level == "error"]
        if errors:
            raise SimulationError(tjoin(" ", errors))
        yield
        # (all in one turn: a design changed later on makes the result out of date, and never gets another one's numbers)
        self.opts = criteria(self.study)
        self.body = the_body(self.study)
        self.setup = setup = shape_setup.setup_of(self.study, [self.body])
        setup.asked = self.opts["safety"]
        self.signature = sim.signature(self.study)
        self.key = _original_key(self.study, self.body)
        if setup.refused:
            raise SimulationError(tjoin(" ", setup.refused))
        yield
        local = setup.local_shape()
        box = local.BoundBox
        h = setup.cube = score.cube_size(setup.volume, (box.XLength, box.YLength, box.ZLength), self.opts)
        points, triangles = local.tessellate(0.05 * h)
        points = [tuple(p) for p in points]
        self.middle = score.middle_of(points)
        self.text = local.exportBrepToString()
        faces = [f for _l, f, _p in setup.kept] if self.opts["keep_loaded"] else []
        faces += [f for r in setup.regions if r["shape"] == "faces" for f in r["faces"]]
        self.kept = [setup.local_shape(f).exportBrepToString() for f in faces]
        yield self.background(lambda: self._cubes(points, triangles, h))

    def _cubes(self, points, triangles, h):
        import numpy as np

        from . import voxelize_core

        self.tell(0.2, tr("Dividing the part into cubes"))
        self.grid, filled = voxelize_core.voxelize(points, triangles, h)
        solid = filled >= 0.5
        if not solid.any():
            raise SimulationError(tr("The part is thinner than the cubes: choose a finer detail in Shape Criteria."))
        keep = shape_setup.keep_of(self.setup, self.grid, solid, self.opts["keep_loaded"], self.opts["depth"], self.notes)
        self.problem = shape_setup.problem_of(self.setup, self.grid, solid, keep)
        self.solid = solid
        self.density = solid.astype(np.float32)
        if not (solid & ~keep).any():
            raise SimulationError(score.all_kept(self.opts["depth"] or score.KEEP_CUBES * self.grid.step, score.finer(self.opts)))
        if self.opts["goal"] == "stiff":
            asked = score.share(self.opts, self.setup.mass)
            least = score.least_share(self.problem, self.opts["thinnest"])
            if asked < least:
                raise SimulationError(score.too_little(asked, least, self.grid.step, score.finer(self.opts), self.opts["thinnest"]))

    # -- the shape
    def stage_shape(self):
        self.lighter = False
        self.tries, self.asked, self.allowed = 1, self.opts["safety"], self.opts["movement"]
        yield from self._shape()

    def _shape(self):
        started = time.time()
        yield self.background(self._optimize)
        self.found = self.given
        self.density = self.found.density
        self.timings["shape"] = self.timings.get("shape", 0.0) + time.time() - started

    def _optimize(self):
        options = score.engine_options(self.opts, self.setup.mass, self.asked, self.middle, self.allowed)

        def progress(share, words="", density=None, *_more):
            if density is not None:
                self.density = density
            words = known_words(words) or tr("Working out the shape")
            if self.tries > 1:
                words = (tr("Try {number}, a little lighter: {doing}", number=self.tries, doing=words) if self.lighter
                         else tr("Try {number}, a little stronger: {doing}", number=self.tries, doing=words))
            return self.tell(share, words)

        try:
            return optimize(self.problem, options, progress)
        except Exception as exc:
            if self._cancel:
                return None  # (Stopped)
            raise SimulationError(known_words(str(exc))) if isinstance(exc, ValueError) else exc

    # -- the body
    def stage_body(self):
        yield from self._make()

    def _make(self):
        import os

        started = time.time()
        folder = os.path.join(self.work, "body%d" % self.tries)
        os.makedirs(folder)
        volume = float(self.found.part) * self.setup.volume
        yield self.background(lambda: shape_study_make.made(
            folder, self.grid, self.found.density, self.text, keep=self.kept, volume=volume,
            known=self.solid, tell=self.tell))
        if self._cancel or self.given is None:
            return
        self.made = self.given
        solid = shape_study_make.read_solid(self.made["solid"])
        self.new = solid if self.setup.straight else solid.transformed(self.setup.placement().toMatrix(), True)
        self.timings["body"] = self.timings.get("body", 0.0) + time.time() - started

    # -- the check
    def stage_check(self):
        started = time.time()
        self.original = _ORIGINALS.get(self.key)
        if self.original is None:
            yield from self._checked(self.setup.shape, tr("The part as it is"), 0.0, 0.3)
            self.original = self.answer
            if self.original is not None:
                _ORIGINALS[self.key] = self.original
            elif not self._cancel:
                self.notes.append(score.fill(score.ORIGINAL_UNCHECKED, reason=self.unchecked))
        yield from self._checked_well(tr("The new body"))
        rows, bodies = [self._row()], [self._kept()]
        while not self._cancel:
            # (the estimate on cubes was kinder than the real check: ask the engine for that much more)
            more = score.next_try(rows, self.original, self.opts) if self.opts["goal"] == "light" else None
            if more is None:
                break
            self.lighter = more[0] < 1.0 or more[1] < 1.0  # (between one that holds and one that does not)
            self.asked, self.allowed = self.asked * more[0], self.allowed / more[1]
            self.tries += 1
            try:
                yield from self._shape()
                yield from self._make()
                same = self._same(bodies)
                if same is None:
                    yield from self._checked_well(tr("The new body, try {number}", number="%d" % (self.tries,)))
                else:  # (its check would say the same after the same minutes)
                    self.answer, self.unchecked = bodies[same][3:]
                    log("%s, try %d: the same body as try %d, not checked again" % (self.study.Label, self.tries, same + 1))
            except Exception as exc:  # (it cannot be made stronger: the last one stays, with its verdict)
                if not isinstance(exc, SimulationError):
                    warn("shape optimization, try %d: %r" % (self.tries, exc))
                self.tries -= 1
                if not self.lighter:
                    self.notes.append(tr("A stronger shape could not be found: {error}", error=exc))
                break
            rows.append(dict(self._row(), same=same is not None))
            bodies.append(self._kept())
        if not self._cancel:
            self.found, self.made, self.new, self.answer, self.unchecked = bodies[score.best_try(rows, self.opts)]
            self.density = self.found.density
        self.timings["check"] = time.time() - started

    def _kept(self):
        return self.found, self.made, self.new, self.answer, self.unchecked

    def _same(self, bodies):
        """The number of the earlier try whose body is this one once more (the engine may not find another), or None."""
        from . import shape_print

        for k, (_found, _made, old, _answer, _unchecked) in enumerate(bodies):
            if abs(self.new.Volume / max(old.Volume, 1e-9) - 1.0) < 1e-5 and abs(self.new.Area / max(old.Area, 1e-9) - 1.0) < 1e-5 and shape_print.alike(self.new, old):
                return k
        return None

    def _row(self):
        """This try for score.next_try() and best_try()."""
        row = {"part": self.new.Volume / max(self.setup.volume, 1e-9), "found": self.answer, "asked": self.asked, "allowed": self.allowed}
        if self.opts["goal"] == "light" and self.answer:
            log("%s, try %d: %.3g %% of the weight, safety factor %s" % (
                self.study.Label, self.tries, 100.0 * row["part"], score.said_of(self.answer)))
        return row

    def _checked_well(self, words):
        """The new body's check; a narrow pass is checked again on a finer mesh."""
        yield from self._checked(self.new, words, 0.3, 0.4)
        answers, failed = [self.answer], None
        while not self._cancel and self.answer and score.once_more(answers, self.opts["safety"], self.opts["movement"]):
            last, number = answers[-1], len(answers)
            size = score.FINER * (last["element"] or last["usual"])
            yield from self._checked(self.new, tjoin(", ", [
                words, tr("once more with a finer mesh") if number == 1 else tr("with a still finer mesh") if number < score.MESHES
                else tr("finer at the corners that are not clear yet")]), 0.7 + 0.1 * (number - 1), 0.1, size, last)
            if self.answer is None or self.answer["safety"] is None:
                failed = self.unchecked
                break
            answers.append(self.answer)
        if answers[0] and answers[0]["safety"] is not None and not self._cancel:
            self.answer = score.together(answers, self.opts["safety"], self.opts["movement"], failed)
            self.unchecked = ""

    def _checked(self, shape, words, start, share, element_size=0.0, like=None):
        """self.answer: the check's numbers, or None (self.unchecked says why). like: those of the first check of this body."""
        self.answer, self.unchecked = None, ""
        self.check = check = checking.Check(shape, self.setup, element_size, like)
        while check.poll() == "running":
            if not self.tell(start + share * check.share, tfmt("{part}: {doing}", part=words, doing=check.message)):
                return
            if check.busy is not None:
                yield self.background(lambda thread=check.busy: thread.join(0.2))
            else:
                yield
        self.check = None
        if check.state == "done":
            self.answer = check.result
        else:
            self.unchecked = check.message

    # -- the result
    def stage_results(self):
        import numpy as np

        self.summary = self._summary()
        points = self.made["points"]
        stress = score.at_points(self.grid, self.found.stress, points)
        placed = points if self.setup.straight else points @ np.asarray(self.setup.frame)
        text = score.pack_mesh(placed, self.made["triangles"], stress)
        yield
        _keep(self.study, self.new, text, self.summary)
        shape = self.summary["shape"]
        log("%s: %s %s" % (self.study.Label, shape["text"], shape["facts"]))

    def _summary(self):
        import numpy as np

        opts, setup, new = self.opts, self.setup, dict(self.answer or {})
        density = float(setup.material["density"]) * 1e-9
        new["mass"], new["volume"] = self.new.Volume * density, self.new.Volume
        share = score.share(opts, setup.mass) if opts["goal"] == "stiff" else None
        target = {"mass": setup.mass * share if share is not None else None, "safety": opts["safety"], "movement": opts["movement"]}
        state, text = score.verdict(self.answer, opts["safety"], opts["movement"])
        if self.answer is None and self.unchecked:
            text = tjoin(" ", [text, tr("The Static Stress study said: {words}", words=self.unchecked)])
        part = self.new.Volume / max(setup.volume, 1e-9)
        estimate = {"safety": self.found.safety, "movement": self.found.movement}
        at = (self.answer or {}).get("at")
        corner = ((self.answer or {}).get("sharp") or {}).get("at") == at and at is not None
        doubt = score.disagree(self.answer, estimate, corner)
        damaged = score.damaged(self.answer, estimate)
        if damaged and state == score.GOOD:
            state = score.UNKNOWN
            text = tr("The check says safety factor {safety}, wanted {wanted}, but do not rely on it yet.",
                safety=score.shown(self.answer["safety"], opts["safety"]), wanted=core.fmt(opts["safety"], 3))
        if state == score.GOOD and not self.found.met:
            text = score.not_met(text, getattr(self.found, "notes", []) or [])
        advice = None
        if state == score.WEAK or damaged:
            advice = score.advice(part, self.answer, self.original, opts["safety"], opts["goal"], score.finer(opts) if damaged else None,
                                  opts["movement"])
        elif state == score.UNKNOWN and (self.answer or {}).get("rising") and opts["goal"] == "stiff" and not corner:
            left = dict(self.answer, safety=self.answer["safety"] / (1.0 + float(self.answer["rising"]) / 100.0))
            advice = score.advice(part, left, self.original, opts["safety"], movement=opts["movement"])
        if opts["goal"] == "light" and state != score.GOOD and self.tries > 1 and not damaged and any(score.missed(self.answer, self.original, opts)):
            text = tjoin(" ", [text, score.none_enough(self.tries, part, self.answer, self.original, opts)])
        # (what the same part under the same loads did with other weights, the last ten)
        tried = [t for t in (found(self.study).get("tried") or []) if t["of"] == self.key and t["wanted"] == [opts["safety"], opts["movement"]]]
        if opts["goal"] == "stiff" and not damaged and state != score.UNKNOWN:
            advice = score.between(tried, part, self.answer, opts["safety"], opts["movement"]) or advice
        if self.answer and self.answer.get("safety"):
            tried = [t for t in tried if abs(t["part"] - part) > 1e-3][-9:] + [{
                "of": self.key, "wanted": [opts["safety"], opts["movement"]], "part": part, "safety": self.answer["safety"],
                "movement": self.answer["movement"]}]
        facts = dict(self.made["facts"])
        notes = ([doubt] if doubt else []) + list(self.notes) + known_all(getattr(self.found, "notes", [])) + known_all(facts.pop("notes", []))
        thin_at = [float(v) for v in (np.asarray(facts.get("thinnest_at") or (0, 0, 0)) @ np.asarray(setup.frame, float))]
        thin = score.too_thin(facts.get("thinnest"), thin_at, opts["thinnest"] or score.THIN_CUBES * self.grid.step)
        if self.answer:
            notes = [n for n in notes if "estimate on cubes" not in n]  # ("so check it": it has been checked)
        if any("thinner than the" in n for n in notes):
            thin = ""  # (the engine has said it already: three sentences about one thing read like an alarm)
        notes += ([thin] if thin else []) + score.not_twice((self.answer or {}).get("notes", []), text + (doubt if corner else ""))
        hollow = score.hollow(int(facts.get("hollows") or 0))
        notes += [hollow] if hollow else []
        notes, text, doubt = [self.say(n) for n in notes], self.say(text), self.say(doubt)
        if advice:
            advice = dict(advice, text=self.say(advice["text"]))
        shape = {
            "state": state, "text": text, "advice": advice, "body": self.body.Name, "body_label": self.body.Label,
            "original": dict(self.original or {}, mass=setup.mass, volume=setup.volume), "target": target, "new": new,
            "part": part, "wanted": opts["safety"], "criteria": opts, "material": setup.material.get("name"),
            "cube": self.grid.step, "cubes": int(self.solid.sum()), "tries": self.tries, "facts": facts,
            "efficiency": self.found.efficiency, "estimate": estimate, "doubt": doubt, "met": bool(self.found.met), "tried": tried,
            "imperial": _imperial(self.study.Document),
        }
        return {
            "solved": time.strftime("%Y-%m-%d %H:%M:%S"),
            "signature": self.signature,
            "stats": {},
            "bodies": {},
            "notes": list(dict.fromkeys(notes)),
            "shape": shape,
            "seconds": round(time.time() - self.started, 2),
            "timings": {k: round(v, 2) for k, v in self.timings.items()},
        }

    def drop(self):
        check, self.check = self.check, None
        if check is not None:
            check.cancel()
