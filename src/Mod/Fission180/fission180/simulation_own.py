# SPDX-License-Identifier: LGPL-2.1-or-later
"""Study types solved by Fission 180's own solvers (Shape Optimization, Electronics Cooling), not by
Gmsh and CalculiX: the one place where the simulation's shared code asks for them. No Qt; FreeCAD
is only touched inside functions, so simulation_studies_core.py (no FreeCAD) can use it.

A type has two modules, named in MODULES:

- its rules (no FreeCAD, no Qt), a "..._core" module. Whatever function of
  simulation_studies_core.ANSWERS it has answers for its type in place of the shared one, called
  without the type: refuses(command), refused_item(category, family), next_step(held, pushed,
  heated), headline(done), short_headline(done), results_of(), default_result(), ... It may also have
  legend_of() (simulation_results_core's groups), FAMILIES {item family: the sentence other study
  types refuse it with} COMMANDS {"Fission180_Sim...": the same for a command}, GROUPS (toolbar groups only its studies show)
  and NO_GROUPS (the ones they do not).
- its document side: make_job(study) -> an OwnJob; precheck(study, case) -> [(level, sentence)];
  and, where it needs them: fingerprint(study) -> text, clone(study, copy), browser_rows(study) ->
  [nodes of the browser, browser_core._node], show(study) -> True when it shows its results itself,
  shown(study, session) and hidden(study, session) when the ordinary RESULTS display of its study
  comes and goes.

OwnJob is simulation.Job for such a solver: the same poll / wait / cancel, state, stage, message,
notes, summary, so the Solve dialog, the AI connector and the scripts treat both alike. simulation.Job
makes one by itself for a study of such a type."""

import importlib
import tempfile
import threading
import time
from .i18n import known_text, tr

# study type -> (its rules, its document side), both modules of this package
MODULES = {
    "shape_optimization": ("shape_study_core", "shape_study"),
    "electronics_cooling": ("cooling_core", "cooling"),
}
# the questions of simulation_studies_core.py a type's rules may answer for themselves
ANSWERS = (
    "refuses",
    "refused_item",
    "next_step",
    "no_rigid",
    "contact_note",
    "no_adaptive",
    "uses_loads",
    "needs_holding",
    "has_heat",
    "material_problems",
    "results_of",
    "default_result",
    "headline",
    "short_headline",
)
NO_MESH = tr("This study makes its own grid when it solves: there is no mesh to make. Use Solve.")
SLICE_SECONDS = 0.04  # (as simulation.SLICE_SECONDS: a turn on the window's thread)
_FOUND = {}


def _module(name):
    if name not in _FOUND:
        try:
            _FOUND[name] = importlib.import_module("." + name, __package__)
        except ModuleNotFoundError as exc:
            if not str(exc.name or "").endswith("." + name):
                raise  # (it is there and something it needs is not)
            _FOUND[name] = None  # (not built yet: its card is grey)
    return _FOUND[name]


def rules_of(kind):
    """The rules module of an own study type, None for every other type."""
    names = MODULES.get(kind)
    return _module(names[0]) if names else None


def kind_of(study):
    from . import simulation

    return simulation.study_data(study)["type"]


def of(study):
    """The document side of a study's type when it has its own solver, else None."""
    names = MODULES.get(kind_of(study))
    return _module(names[1]) if names else None


def ask(study, question, *args, default=None):
    """What a study's own module says to `question` (a function's name), `default` when the type is
    not one of ours or has no such function."""
    module = of(study)
    fn = getattr(module, question, None) if module is not None else None
    return fn(study, *args) if fn is not None else default


def answers(shared):
    """The shared rule `shared(kind, ...)`, answered by the type's own rules where they do."""
    name = shared.__name__

    def asked(kind, *args, **kwargs):
        module = rules_of(kind)
        own = getattr(module, name, None) if module is not None else None
        if own is not None:
            said = own(*args, **kwargs)
            if said or name not in ("refuses", "refused_item"):
                return said  # (what a type does not refuse itself, the rules of all types may: another type's loads and commands)
        if name == "refuses" and refused_command(kind, args[0]):
            return refused_command(kind, args[0])
        if name == "refused_item" and len(args) > 1:
            why = refused_family(kind, args[1])
            if why:
                return why
        return shared(kind, *args, **kwargs)

    asked.__name__, asked.__doc__ = name, shared.__doc__
    asked.shared = shared
    return asked


def show_groups(ribbon, kind):
    """The toolbar groups of our types (their rules' GROUPS) show in their own studies only; there, the groups it has no use
    for (NO_GROUPS) do not."""
    own = rules_of(kind)
    hidden = {g for other in MODULES if other != kind for g in getattr(rules_of(other), "GROUPS", ())}
    hidden = (hidden - set(getattr(own, "GROUPS", ()))) | set(getattr(own, "NO_GROUPS", ()))
    changed = False
    for widgets in (ribbon.page_groups.get("sim_setup", []), ribbon.page_groups.get("sim_results", [])):
        for i, widget in enumerate(widgets):
            hide = widget.group["id"] in hidden
            if widget.isHidden() == hide:
                continue
            widget.setHidden(hide)
            changed = True
            row = widget.parentWidget().layout()
            row.itemAt(row.indexOf(widget) + (-1 if i else 1)).widget().setHidden(hide)  # (the line beside it)
    if changed:
        ribbon._fit()


def refused_command(kind, command):
    """Why a command made for one of our types (its rules' COMMANDS {name: sentence}) is greyed in a study of another
    type, "" when it is not."""
    for other in MODULES:
        module = rules_of(other) if other != kind else None
        why = getattr(module, "COMMANDS", {}).get(command)
        if why:
            return why
    return ""


def refused_family(kind, family):
    """Why an item made for one of our types (its table entry's "family") cannot be in a study of
    another type, "" when it can."""
    for other in MODULES if family else ():
        module = rules_of(other) if other != kind else None
        why = getattr(module, "FAMILIES", {}).get(family) if module is not None else None
        if why:
            return why
    return ""


def _error():
    from .simulation_core import SimulationError

    return SimulationError


class Background:
    """What a stage yields to have `fn` run in the background thread; it goes on (with the
    returned value in job.given) when fn is done."""

    def __init__(self, fn):
        self.fn = fn


class OwnJob:
    """One solve of a study by a solver of our own. A subclass names its STAGES and has for each key
    a generator stage_<key>(): it runs on the caller's thread and touches the design; a plain
    `yield` ends the turn (when it has taken SLICE_SECONDS), `yield self.background(fn)` waits for
    fn() to run in the background thread, whose result `self.given` then is; `yield self.beside(function, ...)`
    has a long calculation done in a program of its own (always better than a thread: see there). fn calls
    self.tell(share, words) now and then: False means stop (Cancel). What fn raises is raised at its
    `yield`, so a stage can catch it. A SimulationError (from either side) stops the job with its sentence."""

    STAGES = (
        ("model", tr("Preparing the model")),
        ("solve", tr("Solving")),
        ("results", tr("Reading the results")),
    )

    def __init__(self, study):
        from . import simulation

        self.study = study
        self.doc = study.Document
        self.mesh_only = False
        self.state = "running"
        self.stage, self.message = self.STAGES[0]
        self.summary = None
        self.notes = []
        self.started = time.time()
        self.work = tempfile.mkdtemp(prefix="fission180_sim_")
        self.share = 0.0  # how far the stage is (0..1)
        self.given = None  # what the last background work returned
        self.turns = []
        self._thread = None
        self._cancel = False
        self._failed = None  # what the background thread raised, until the stage has been told
        self._steps = None  # the running stage's generator
        self._gone_text = None
        try:
            self._bodies = [(b, b.Label) for b in simulation.study_bodies(study)]
        except Exception:
            self._bodies = []

    # -- for the subclass
    def background(self, fn):
        return Background(fn)

    def beside(self, function, *args, progress=None, stopped=None, **more):
        """background(), with `function` (one of a module of ours that takes progress=) run in a program of its own: the
        window keeps answering and the solve does not wait for it (own_process.run; it says what can go in). After Cancel
        self.given is None."""
        from . import own_process

        def work():
            try:
                return own_process.run(function, *args, progress=progress or (lambda share, words=None, *_more: self.tell(share, words)),
                                       stopped=own_process.Stopped, **more)
            except (own_process.Stopped,) + ((stopped,) if stopped else ()):  # (`stopped`: its own, where it ran here)
                return None

        return Background(work)

    def tell(self, share=None, words=None):
        """(either thread) how far the stage is; False when the person cancelled."""
        if share is not None:
            self.share = min(max(float(share), 0.0), 1.0)
        if words:
            self.message = known_text(str(words))  # (words from a program of its own come as plain English)
        return not self._cancel

    def drop(self):
        """(caller's thread) a job that did not make it: what it made in the design goes."""

    # -- public, as simulation.Job
    def poll(self):
        """Advance as far as possible without waiting. Returns the state."""
        from . import simulation, warn

        if self.state != "running":
            return self.state
        if self._gone_text is None and not self._cancel:
            self._gone_text = simulation.Job._gone(self)
            if self._gone_text:
                self.cancel()
        try:
            if self._thread is not None:
                if self._thread.is_alive():
                    return self.state
                self._thread = None
            if self._cancel:
                return self._stop(*simulation.Job._stopped(self))
            simulation._close_open_transaction(self.doc)
            started = time.perf_counter()
            self._turn()
            self.turns.append((round(time.perf_counter() - started, 4), self.stage))
            self.turns = sorted(self.turns, reverse=True)[:8]
        except _error() as exc:
            return self._stop("failed", simulation.Job._disk_full(self) or known_text(str(exc)))
        except MemoryError:
            return self._stop("failed", tr("This computer has not enough memory for so fine a grid."))
        except Exception as exc:
            import traceback

            warn("simulation: %s" % traceback.format_exc())
            return self._stop(
                "failed", simulation.Job._disk_full(self) or tr("The solve failed: {error}", error=exc)
            )
        return self.state

    def _turn(self):
        end = time.perf_counter() + SLICE_SECONDS
        while self.state == "running" and not self._cancel:
            if self._steps is None:
                self._steps = getattr(self, "stage_" + self.stage)()
            failed, self._failed = self._failed, None
            try:
                step = next(self._steps) if failed is None else self._steps.throw(failed)
            except StopIteration:
                self._steps = None
                if not self._next_stage():
                    self._stop("done", tr("Done"))
                return
            if isinstance(step, Background):
                self._start(step.fn)
                return
            if time.perf_counter() >= end:
                return

    def _next_stage(self):
        keys = [key for key, _words in self.STAGES]
        at = keys.index(self.stage) + 1
        if at >= len(keys):
            return False
        self.stage, self.message = self.STAGES[at]
        self.share = 0.0
        return True

    def _start(self, fn):
        def run():
            try:
                self.given = fn()
            except BaseException as exc:  # (raised again on the caller's thread)
                self._failed = exc

        self.given = None
        self._thread = threading.Thread(target=run, name="Fission 180 solver", daemon=True)  # no-tr
        self._thread.start()

    def wait(self, timeout=None, idle=None):
        """Run to the end on this thread (scripts, tests, the AI), as simulation.Job.wait."""
        end = None if timeout is None else time.time() + timeout
        while self.poll() == "running":
            if end is not None and time.time() > end:
                self.cancel()
                if self._thread is not None:
                    self._thread.join(30.0)
                return self._stop("failed", tr("The solve took longer than {timeout} s.", timeout="%d" % (timeout),))
            if idle is not None:
                try:
                    idle()
                except Exception:
                    pass
            if self._thread is not None:
                self._thread.join(0.05)
        return self.state

    def cancel(self):
        self._cancel = True

    @property
    def progress(self):
        """0..1: the stages, and how far the running one is."""
        if self.state == "done":
            return 1.0
        keys = [key for key, _words in self.STAGES]
        return (keys.index(self.stage) + self.share) / float(len(keys))

    @property
    def elapsed(self):
        return time.time() - self.started

    def _stop(self, state, message):
        from . import log, simulation, warn

        self.state, self.message = state, message
        steps, self._steps = self._steps, None
        if steps is not None:
            try:
                steps.close()
            except Exception:
                pass
        if state != "done":
            log("simulation %s: %s" % (state, message))
            try:
                self.drop()
            except Exception as exc:
                warn("simulation: tidying up: %s" % exc)
        simulation._clear_folder(self.work, self._thread)
        return state
