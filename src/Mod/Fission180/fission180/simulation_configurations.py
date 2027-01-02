# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which size is strong enough: a study solved for every configuration of the design (no Qt).
The rules are simulation_configurations_core.py, the window simulation_configurations_ui.py.
Spec: docs/fission180/dev/briefs/track-together.md, part 1.

    Run(study, row_ids)              solves them one after the other: poll() until it is done
    Run(study, row_ids, solve=False) only asks whether their results are still true
    rows(study)                      every configuration of the table with what the study keeps of it

The design itself is not touched: a hidden copy of it (configurations.Variants) is switched to a
configuration, and the study in that copy is solved by the ordinary simulation.Job. So the active
configuration stays the active one, whatever happens, and Undo has nothing to take back. What was
found is one JSON property of the study, saved with the design. As with a solve, writing it is no
undo step.

Whether a row is still true cannot be read off a design that shows another configuration, so
nothing is guessed: the copy is switched to the row again and the study's fingerprint there
(simulation.signature) is compared with the one it was solved with. What was found out is
remembered for as long as nothing changes (doc_epoch)."""

import time

import FreeCAD as App

from . import bodies, log, mass_exact, warn
from . import configurations as conf
from . import configurations_core
from . import simulation as sim
from . import simulation_configurations_core as core
from .simulation_core import after_colon
from . import simulation_meeting_core as meets
from . import simulation_nonlinear_core as nl
from .i18n import tfmt, tr

PROP = "Fission180SimConfigurations"  # on the study, JSON (saved in designs: keep the name)
_FRESH = {}  # (design, study) -> (doc_epoch's counter, {row id: whether its results are true})


# -- what the study keeps ----------------------------------------------------------------------
def kept(study):
    """{"rows": {configuration id: row (simulation_configurations_core)}, "target": number}."""
    data = bodies.load_meta(study, PROP)
    data = data if isinstance(data, dict) else {}
    if not isinstance(data.get("rows"), dict):
        data["rows"] = {}
    return data


def _keep(study, data):
    sim._close_open_transaction(study.Document)  # (no undo step, as a solve is none)
    bodies.add_prop(study, "App::PropertyString", PROP, "Fission180")
    sim._save(study, PROP, data)


def set_target(study, value):
    """The number asked for (core.wish), kept with the study. Raises ValueError."""
    value = core.checked_target(kind_of(study), value)
    data = kept(study)
    if "target" not in data or data["target"] != value:
        data["target"] = value
        _keep(study, data)
    return value


def target(study, default=None):
    data = kept(study)
    if "target" in data:
        return data["target"]
    return core.default_target(kind_of(study)) if default is None else default


def kind_of(study):
    return sim.study_data(study)["type"]


def rows(study):
    """The configurations in the table's order, each with what the study keeps of it: core's row
    with "name", "active" and "fresh" (None: not asked yet); only those when never solved."""
    table = conf.need(study.Document)
    saved, known = kept(study)["rows"], _known(study)
    out = []
    for item in table["rows"]:
        row = dict(saved.get(item["id"]) or {}, id=item["id"], name=item["name"])
        row["active"] = item["id"] == table["active"]
        row["fresh"] = known.get(item["id"]) if row.get("state") else None
        out.append(row)
    return out


def problem(doc):
    """Why no study can be solved for every configuration of this design ("" : it can)."""
    try:
        if conf.is_configured(doc):
            return ""
        conf._refuse_unreadable(doc)
    except configurations_core.ConfigurationError as exc:
        return str(exc)
    return (
        tr("This design has no configurations. DESIGN > SOLID > CONFIGURE > Create Configured Design makes "
        "a table of its sizes; then the study can be solved for each of them.")
    )


# -- whether they are still true ---------------------------------------------------------------
def _epoch():
    """The counter of everything that happens to a design, or None where nobody counts."""
    from . import doc_epoch

    return doc_epoch.value() if doc_epoch._observers["app"] is not None else None


def _known(study):
    epoch, found = _FRESH.get((study.Document.Name, study.Name), (None, {}))
    return found if epoch is not None and epoch == _epoch() else {}


def unknown(study):
    """[row id] of the kept rows nobody has looked at since the design changed."""
    return [r["id"] for r in rows(study) if r.get("state") and r["fresh"] is None]


def _remember(study, found):
    """(Called when the hidden copy is closed: opening and closing it moves the counter.)"""
    epoch = _epoch()
    if epoch is not None:
        _FRESH[(study.Document.Name, study.Name)] = (epoch, dict(found))


# -- solving -----------------------------------------------------------------------------------
class Run:
    """A study solved for configurations of its design, one after the other. Call poll() until
    state is no longer "running" (a timer of the window), or wait(). Every configuration is kept
    as soon as it is done, so Cancel loses only the one being solved.

    state: "running" | "done" | "cancelled" | "failed" (nothing could be done: message says why);
    row, name, number: the configuration it is at; count: how many; job: its solve now;
    fresh: {row id: whether its results are true}."""

    def __init__(self, study, row_ids=None, solve=True):
        self.study, self.doc = study, study.Document
        self.solve = bool(solve)
        table = conf.need(self.doc)
        known = {r["id"]: r["name"] for r in table["rows"]}
        wanted = list(known) if row_ids is None else [i for i in row_ids if i in known]
        if not solve:
            saved = kept(study)["rows"]
            wanted = [i for i in wanted if i in saved]
        self.names = known
        self.todo = wanted
        self.count = len(wanted)
        self.number = self.done = 0  # the one it is at (1 is the first), how many are finished
        self.row = self.name = None
        self.state = "running"
        self.message = tr("Making a copy of the design")
        self.fresh = dict(_known(study))
        self.solved, self.failed = [], []  # names
        self.job = None
        self.started = time.time()
        self._variants = None
        self._cancel = False
        self._since = None

    # -- public
    def poll(self):
        """The next short piece of the work. Returns the state."""
        if self.state != "running":
            return self.state
        front = App.ActiveDocument.Name if App.ActiveDocument else None
        try:
            if not bodies.alive(self.study):
                self._end("failed", tr("The study was deleted (or its design closed): the solve stopped."))
            elif self._cancel and self.job is None:
                self._end("cancelled", tr("Cancelled."))
            else:
                self._step()
        except Exception as exc:
            if not isinstance(exc, (sim.SimulationError, configurations_core.ConfigurationError)):
                warn("simulation, configurations: %s" % exc)
            self._end("failed", str(exc) or exc.__class__.__name__)
        finally:
            self._in_front(front)
        return self.state

    def wait(self, timeout=None, idle=None):
        """Run to the end on this thread (scripts, tests, the AI); as simulation.Job.wait."""
        end = None if timeout is None else time.time() + timeout
        while self.poll() == "running":
            if end is not None and time.time() > end:
                self.cancel()
                while self.poll() == "running":
                    pass
                self.message = tr("It took longer than {seconds} s: stopped at {name}.", seconds="%d" % timeout, name=self.name)
                break
            if idle is not None:
                idle()
            thread = self.job._thread if self.job is not None else None
            if thread is not None:
                thread.join(0.05)
        return self.state

    def cancel(self):
        self._cancel = True
        if self.job is not None:
            self.job.cancel()

    @property
    def progress(self):
        """0..1."""
        if self.state == "done" or not self.count:
            return 1.0
        part = self.job.progress if self.job is not None else 0.0
        return min(1.0, (self.done + part) / float(self.count))

    # -- its turns
    def _in_front(self, name):
        """(The hidden copy must not become the active design between two turns.)"""
        now = App.ActiveDocument.Name if App.ActiveDocument else None
        if name and name != now and name in App.listDocuments():
            App.setActiveDocument(name)

    def _step(self):
        if not self.todo and self.job is None:
            return self._end("done", tr("Done"))
        if self._variants is None:
            variants = conf.Variants(doc=self.doc)
            variants.__enter__()
            self._variants = variants
            return None
        if self.job is not None:
            return self._solving()
        self.row = self.todo.pop(0)
        self.name = self.names[self.row]
        self.number += 1
        self._since = time.time()
        self.message = tr("{name}: making it", name=self.name)
        study = self._variants.doc.getObject(self.study.Name)
        if study is None:
            raise sim.SimulationError(tr("The study is not in the copy of the design."))
        try:
            self._variants.use(self.row)
        except configurations_core.ConfigurationError as exc:
            return self._took({"state": "failed", "why": str(exc), "signature": None})
        if not self.solve:
            return self._asked(study)
        self.job = sim.Job(study)
        return None

    def _asked(self, study):
        """solve=False: is what the study keeps of this configuration still so? (The picks are
        found again first, as a solve does.)"""
        old = kept(self.study)["rows"].get(self.row) or {}
        try:
            sim.repair_picks(study)
            sim.refresh_signatures(study)
            same = sim.same_signature(study, old.get("signature"))
        except Exception as exc:
            warn("simulation, configurations: %s could not be compared: %s" % (self.name, exc))
            same = False
        self.fresh[self.row] = same
        self.done += 1

    def _solving(self):
        job = self.job
        state = job.poll()
        self.message = tfmt("{name}: {doing}", name=self.name, doing=after_colon(job.message))
        if state == "running":
            return None
        self.job = None
        if state == "cancelled":
            return self._end("cancelled", tr("Cancelled."))
        signature = job._fingerprints[0] if job._fingerprints else None
        if state != "done":
            return self._took({"state": "failed", "why": job.message, "signature": signature})
        return self._took(dict(_numbers(job.study), signature=signature))

    def _took(self, row):
        """What was found of the configuration it is at goes into the design's study."""
        self.done += 1
        if not self.solve:  # (it cannot be built: as when it was solved, or not)
            old = kept(self.study)["rows"].get(self.row) or {}
            self.fresh[self.row] = old.get("state") == "failed" and old.get("signature") is None
            return
        copy = self._variants.doc
        table = conf.load(copy)
        values = {}
        for _theme, column in configurations_core.places(table):
            values[column["id"]] = conf.cell_words(copy, table, self.row, column)
        row.update(
            id=self.row,
            values=values,
            solved=time.strftime("%Y-%m-%d %H:%M:%S"),
            seconds=round(time.time() - self._since, 2),
        )
        data = kept(self.study)
        known = {r["id"] for r in conf.stored(self.doc)["rows"]}
        data["rows"] = {k: v for k, v in data["rows"].items() if k in known}
        data["rows"][self.row] = row
        _keep(self.study, data)
        self.fresh[self.row] = True
        (self.failed if row["state"] == "failed" else self.solved).append(self.name)
        log(
            "simulation %s, configuration %s: %s"
            % (self.study.Label, self.name, row.get("why") or row.get("numbers"))
        )

    def _end(self, state, message):
        self.state, self.message = state, message
        job, self.job = self.job, None
        if job is not None:
            job.cancel()
            job.wait(20.0)
        variants, self._variants = self._variants, None
        if variants is not None:
            try:
                variants.__exit__(None, None, None)
            except Exception as exc:
                warn("simulation, configurations: closing the copy: %s" % exc)
        if bodies.alive(self.study):
            _remember(self.study, self.fresh)


def _numbers(study):
    """The row of a solved study (of the hidden copy)."""
    from . import simulation_results as results

    kind = kind_of(study)
    done = sim.summary(study)
    cases = done.get("cases") or {}
    summaries = [(label, sim.summary(study, case)) for case, label in cases.items()] or [("", done)]
    found, case, note = core.numbers(kind, summaries)
    doubt = ""
    for each in list(cases) or [None]:
        doubt = doubt or results.doubt(study, each) or _stopped(kind, sim.summary(study, each))
    if kind == "modal":
        doubt = ""  # (shapes without a size: how far it "moves" means nothing)
    return {
        "state": "done",
        "why": "",
        "doubt": doubt or "",
        "lattice": bool(results.lattice_words(study)),
        "note": note,
        "mass": mass(study),
        "numbers": found,
        "case": case,
        "nodes": (done.get("mesh") or {}).get("nodes"),
    }


def _stopped(kind, done):
    """Why a size a stepped study could not follow to the end is not called good enough ("" when it
    came there and its parts met)."""
    if not nl.stepped(kind) or not done.get("stepped"):
        return ""
    if done["reached"] >= done["end"] * (1.0 - 1e-6):
        return meets.missed_sentence(done["missed"], kind == nl.EVENT) if done.get("missed") else ""
    if done.get("crushed"):
        return nl.CRUSHED % nl.moment_label(kind, done["moments"][-1]).lower()
    if done.get("went_in"):
        return meets.WENT_IN % (nl.moment_label(kind, done["moments"][-1]).lower(), *done["went_in"])
    if done.get("stopped"):
        return nl.STOPPED_BY_HAND % nl.share_text(done["reached"] / done["end"])
    return nl.stopped_sentence(
        kind, done["reached"], done["end"], bool(done.get("yields_at")), bool(done.get("contact"))
    )


def mass(study):
    """kg of the study's bodies with its materials; None when one has no density."""
    total = 0.0
    for body in sim.chosen_bodies(study):
        density = sim.study_material(study, body)[1].get("density")
        if not density or density != density:
            return None
        shape = bodies.global_shape(body, copy=False)
        volume = sum(mass_exact.volume(solid) * part for solid, part in sim.lattices.weighed(study, body, shape))
        total += float(volume) * float(density) * 1e-9
    return total


def solve(study, row_ids=None, timeout=None, idle=None):
    """Solve and wait. Returns the finished Run; raises SimulationError when nothing was done."""
    run = Run(study, row_ids)
    try:
        run.wait(timeout, idle)
    except BaseException:  # (stopped by the person: no hidden design stays open)
        run.cancel()
        while run.poll() == "running":
            pass
        raise
    if run.state == "failed":
        raise sim.SimulationError(run.message)
    return run


def check(study, idle=None):
    """Find out which of the kept rows are still true (rows()["fresh"]). Returns rows()."""
    if unknown(study):
        run = Run(study, solve=False)
        try:
            run.wait(None, idle)
        except BaseException:
            run.cancel()
            while run.poll() == "running":
                pass
            raise
        found = rows(study)
        for row in found:  # (without a counter nothing is remembered: this answer has it)
            if row.get("state"):
                row["fresh"] = run.fresh.get(row["id"], False)
        return found
    return rows(study)


# -- showing them ------------------------------------------------------------------------------
def unit_words(doc):
    """{family: unit} the table shows in this design."""
    from . import simulation_results as results
    from . import simulation_setup_core as setup

    return setup.unit_set(results.design_length_unit(doc))


def _asked_unit(study):
    """(family, unit) of what is asked of the study's type: only a temperature and a pressure
    have one that differs between designs."""
    family = core.COLUMNS[core.wish(kind_of(study))[0]][1]
    if family in ("temperature", "pressure"):
        return family, unit_words(study.Document).get(family)
    return None, "Hz" if family == "frequency" else ""


def target_shown(study, value):
    """(the target as a field shows it, its unit)."""
    from . import simulation_setup_core as setup

    family, unit = _asked_unit(study)
    if family is None or value is None:
        return value, unit
    return float(setup.format_quantity(value, family, 9, unit).rsplit(" ", 1)[0]), unit


def target_typed(study, value):
    """target_shown the other way round: a number typed in the design's unit."""
    from . import simulation_setup_core as setup

    family, unit = _asked_unit(study)
    if family is None or value is None:
        return value
    return setup.parse_quantity("%.12g %s" % (value, unit), family)


def shown(doc, unit=True):
    """number(key, value): a number of the table in the design's units, with its unit or without."""
    from . import simulation_setup_core as setup
    from .simulation_studies_core import hz_text

    units = unit_words(doc)

    def number(key, value):
        if key == "hz":
            return hz_text(value) if unit else core.number_text(value)
        family = "mass" if key == "mass" else core.COLUMNS[key][1]
        if family is None:
            return core.number_text(value)
        text = setup.format_quantity(value, family, 4, units.get(family))
        return text if unit else text.rsplit(" ", 1)[0]

    return number


def answer(study, found, asked):
    return core.answer(kind_of(study), found, asked, shown(study.Document))


def write_csv(study, path, found=None):
    """The table as a CSV file (an Excel opens it: UTF-8 with its mark). Returns the path."""
    doc = study.Document
    found = rows(study) if found is None else found
    table = conf.need(doc)
    columns = [(c["id"], conf.column_label(doc, c)) for _t, c in configurations_core.places(table)]
    text = core.csv_text(kind_of(study), found, unit_words(doc), shown(doc, False), columns, target(study))
    from . import os_files

    part = path + ".part"
    try:
        with open(part, "w", encoding="utf-8-sig", newline="") as handle:
            handle.write(text)
        os_files.move_path(part, path)
    except OSError as exc:
        raise sim.SimulationError(tr("{path} could not be written: {error}", path=path, error=os_files.problem(exc)))
    return path
