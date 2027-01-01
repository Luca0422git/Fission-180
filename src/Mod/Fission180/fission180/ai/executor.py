# SPDX-License-Identifier: LGPL-2.1-or-later
"""Runs AI tool calls in Fission 180 (needs FreeCAD; Qt only through the host).

One place does the work for every way an AI reaches Fission 180: the AI bridge inside the
running app (fission180/ai/bridge.py), the built-in chat panel (through the bridge) and the
headless backend under FreeCAD's command-line mode (fission180/ai/headless.py: the MCP server's
--headless mode and fission180-cli). What differs between them is the host: it answers
questions to the person (overwrite a file?), saves the Fission 180 way (version history in the
app, a plain save headless), knows the active body (the 3D view's, or remembered here) and
takes screenshots (only with a window).

A call is checked against the catalogue (fission180/ai/catalog: its schema, its rules, then
whether it can run now: availability), then either built as design steps with the ops layer
(fission180/ai/ops: the same code as the golden models and the dialogs) or done by an action
(fission180/ai/actions). Every call that changes the design is one Undo step ("AI: Extrude 10
mm"); a failure takes the half-made change back. Answers are bridge_core results: plain
sentences, JSON for the read-only tools, a PNG for screenshots. Never raises.
"""

import contextlib
import json
import math
import time

import FreeCAD as App

from .. import log, transactions, turns, value_limits, warn
from ..ecad import store
from . import (
    bridge_core,
    catalog,
    change_notes,
    formulas,
    geometry_facts,
    out_of_date,
    person_units,
    plain_errors,
    progress,
    value_fit,
    where_words,
)

DEFAULT_IDS = {
    "create_sketch": "Sketch",
    "create_curve_sketch": "Sketch",
    "extrude": "Extrude",
    "revolve": "Revolve",
    "fillet": "Fillet",
    "chamfer": "Chamfer",
    "hole": "Hole",
    "pattern": "Pattern",
    "shell": "Shell",
    "set_parameter": "Parameter",
}


MODIFIED = set()  # designs changed since they were last saved (headless; the window knows)


class UserError(Exception):
    """Something the AI has to change; the message is a plain sentence."""


class Ambiguous(UserError):
    """A name several things have (`found`: them)."""

    def __init__(self, text, found=()):
        super().__init__(text)
        self.found = list(found)


# -- hosts ------------------------------------------------------------------------------------
class Host:
    """Where the executor runs. The headless host is this class (headless.py adds the
    command-line conveniences); the bridge's GUI host overrides what needs the window."""

    gui = False
    allow_overwrite = False
    overwrite_option = "--allow-overwrite"  # how this host was told it may replace files
    relative_base = None  # the folder relative paths are read from (the command line's)

    def __init__(self):
        self._active = {}  # document name -> body name (the window keeps it otherwise)

    # bodies
    def find_body(self, doc):
        from .. import bodies

        name = self._active.get(doc.Name)
        body = doc.getObject(name) if name else None
        if body is not None and bodies.alive(body):
            return body
        try:  # (beta 3 QA) a design opened again with a rebuild going on carries on there
            from .. import rebuild

            working = rebuild.working_body(doc)
        except Exception:
            working = None
        return working if working is not None else bodies.find_body(doc)

    def solid_body(self, doc):
        """The body for a sketch or a solid step. As in the window (commands.find_body) a surface body takes
        none: an extrude became its next step, and an open form was gone without a word."""
        from .. import components, surface

        body = self.find_body(doc)
        if body is not None and surface.is_surface_body(body):
            there = components.bodies_in(doc, components.container_of(body))
            body = next((b for b in reversed(there) if not surface.is_surface_body(b)), None)
            body = body or self._new_body(doc)
            self.set_active_body(body)
        return body

    def _new_body(self, doc):
        """An empty one, in the component of the body that was worked in last."""
        from .. import bodies, components

        last = doc.getObject(self._active.get(doc.Name) or "")
        if last is None or not bodies.alive(last):
            return bodies.new_body(doc)
        return components.new_body_in(doc, components.container_of(last))

    def ensure_body(self, doc):
        body = self.find_body(doc)
        if body is None:
            body = self._new_body(doc)
        self.set_active_body(body)
        return body

    def set_active_body(self, body):
        from .. import bodies

        if body is not None:
            self._active[body.Document.Name] = body.Name
            bodies.set_active_body(body)

    # files
    def confirm_overwrite(self, path):
        """May the file (or the list of files: asked once) be replaced?"""
        return bool(self.allow_overwrite)

    def refuse_overwrite_text(self, path):
        if isinstance(path, (list, tuple)):
            what = "%s already exist" % ", ".join(path)
        else:
            what = "%s already exists" % path
        if self.overwrite_option != Host.overwrite_option:  # (fission180-cli: --force)
            return (
                "%s: give overwrite true (or add %s to the command) to replace it, or pick "
                "another path." % (what, self.overwrite_option)
            )
        return (
            "%s. Headless Fission 180 replaces a file only when the call gives overwrite true "
            "(or it was started with %s); give overwrite true or pick another path."
            % (what, self.overwrite_option)
        )

    def save(self, doc, path=None):
        """Save (path None: where it is). Returns the path saved."""
        from .. import design_save

        try:
            design_save.save(doc, path or None).done()
        except design_save.SaveError as exc:
            design_save.drop_stage(exc.stage)
            raise UserError("The design was not saved: %s." % exc)
        return doc.FileName

    def open_design(self, path):
        import os

        for doc in App.listDocuments().values():
            if doc.FileName and os.path.normcase(os.path.abspath(doc.FileName)) == (
                os.path.normcase(os.path.abspath(path))
            ):
                App.setActiveDocument(doc.Name)
                return doc
        doc = App.openDocument(path)
        # (the window does this itself. Left for the first change, that change began on a design that was
        # not up to date, and its Undo computed all of it again: two minutes for a large one, 2026-12-24)
        from .. import sketch_area_id

        sketch_area_id.heal(doc, opened=True)
        self._active.pop(doc.Name, None)  # (a design closed before had this name)
        App.setActiveDocument(doc.Name)
        return doc

    def new_document(self, name):
        doc = App.newDocument(_doc_name(name))
        doc.Label = name
        App.setActiveDocument(doc.Name)
        return doc

    def show_document(self, doc):
        """Make the design the active one (the window also brings its tab to the front)."""
        App.setActiveDocument(doc.Name)

    def ready(self, doc):
        """A document made or opened here: undo works (command-line FreeCAD has it off)."""
        try:
            if not doc.UndoMode:
                doc.UndoMode = 1
        except Exception:
            pass

    def busy(self):
        return ""

    def ask(self, title, text):
        return False

    # the window
    def view(self, doc):
        return None

    def selection(self, doc):
        """What the person has selected in the design: [{object, label, elements}] (none
        without the window)."""
        return []

    def push_highlight(self, doc, marked):
        """Show marked faces / edges (render's highlight) in the window; returns what to
        put back with pop_highlight. Nothing to do without the window."""
        return None

    def pop_highlight(self, doc, saved):
        """Put back what push_highlight changed; False when the marked faces / edges could
        not be drawn."""
        return None

    def screenshot(self, doc, width, height):
        raise UserError(catalog.NEEDS["gui"])

    def after_change(self, doc):
        """After a change: the design has unsaved changes (the window also refreshes its
        panels: the GUI host)."""
        if doc is None:
            return
        MODIFIED.add(doc.Name)
        if not self.gui:
            # (the window's own watch does this: a body a step used up is hidden, one that is free
            # again, its step suppressed or undone, shows and is exported)
            from .. import bodies

            bodies.sync_consumed(doc)


def _doc_name(label):
    import re

    name = re.sub(r"[^A-Za-z0-9_]", "_", label or "") or "Design"
    if name[0].isdigit():
        name = "D_" + name
    return name


# -- the state tools need ---------------------------------------------------------------------
class _State(dict):
    """What catalog.availability reads ("gui", "design", "solid", "mesh", "drawing", "reference", ...):
    "gui" and "design" at once, the others each worked out when first asked. Each of those
    read the whole design, on every AI call, and most tools need only "design" (a design of
    6,000 objects: tens of ms a call, sweep S02-09)."""

    def __init__(self, host, doc):
        super().__init__(gui=bool(host.gui), design=doc is not None)
        self._doc = doc

    def __missing__(self, key):
        doc = self._doc
        if key not in ("solid", "study_body", "lattice_refused", "mesh", "drawing", "reference"):
            raise KeyError(key)
        if doc is None:
            value = False
        elif key == "mesh":
            try:
                from .. import mesh

                value = bool(mesh.mesh_bodies(doc))
            except Exception:
                value = False
        elif key == "solid":
            try:
                from .. import bodies

                value = bool(bodies.solid_bodies(doc))
            except Exception:
                value = any(
                    o.TypeId == "PartDesign::Body" and not o.Shape.isNull() and o.Shape.Solids
                    for o in doc.Objects
                )
        elif key == "study_body":  # (a solid body, or one with a lattice in it)
            value = self["solid"]
            if not value and self["mesh"]:
                from .. import simulation_lattice

                value = bool(simulation_lattice.solid_bodies(doc))
        elif key == "lattice_refused":
            value = ""
            if self["mesh"]:
                from .. import simulation_lattice

                value = simulation_lattice.refused(doc)
        elif key == "drawing":
            value = any(o.TypeId == "TechDraw::DrawPage" for o in doc.Objects)
        else:  # (beta 3, at-tools: a rebuild going on: rebuild_tools)
            value = any(getattr(o, "Fission180Type", "") == "RebuildReference" for o in doc.Objects)
        self[key] = value
        return value

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default


def state(host):
    return _State(host, App.ActiveDocument)


def _whole(value):
    """The arguments without half characters ("\\ud83d" alone, a text cut in two): FreeCAD crashes when one is put into a name."""
    if isinstance(value, str):
        return store.whole(value)
    if isinstance(value, dict):
        return {_whole(key): _whole(one) for key, one in value.items()}
    if isinstance(value, (list, tuple)):
        return [_whole(one) for one in value]
    return value


# -- one call -------------------------------------------------------------------------------
def run(tool, args, host, call_id=None):
    """One tool call -> a bridge_core result. Never raises (a call inside another call lets
    a stop go up to the outer one, which answers it). call_id: the AI app's own id for the
    call (a cancel names it: progress.request_stop)."""
    if args is None:
        args = {}
    turns.finish()  # (what follows the last change of the design is done before the next one, or an answer about it)
    args = _whole(args)
    tool = catalog.registry.bare(tool)
    # (core before any other ops module: it registers every step on the builder. An action that
    # imported another one first left most steps unregistered for the whole session: opening a
    # saved design and editing it at once failed, 2026-12-22)
    from .ops import core  # noqa: F401
    # "Top" is XY, sketch is the profile, one selector is a list of one (catalog/spellings.py)
    args, read_as = catalog.spellings.read(tool, args)
    args, step_name = catalog.spellings.step_name(tool, args)
    # (units hunt) a length given as a text with its unit ("1 1/2 in", "3/4 in") is made mm
    # first, read the way a person's value box reads it (no unit: the design's units)
    given = {}
    try:
        args, problems = catalog.lengths_from_text(tool, args, _length_reader, given, _other_reader)
    except Exception as exc:
        warn("AI: lengths given as text: %s" % exc)
        problems = []
    if problems:
        return bridge_core.error_result("Not done: " + "; ".join(problems) + ".")
    redo = _redo_names()
    token = progress.begin(tool, call_id, catalog.is_read_only(tool))
    undo_before = _undo_names()
    labels_were = _window_labels()
    outer = not _TELLING["calls"]
    _TELLING["calls"] += 1
    try:
        answer = _run(tool, args, host, _formulas_of(given), step_name)
    except progress.Stopped as stop:
        if token is None:
            raise  # (the outer call answers it)
        answer = _stopped(tool, args, stop, token, undo_before)
    finally:
        _TELLING["calls"] -= 1
        _labels_back(labels_were)
        progress.end(token)
    if outer:
        _told(answer)
    if (catalog.tool(tool) or {}).get("category") in person_units.CATEGORIES:
        if not answer.get("is_error") and not catalog.is_read_only(tool):
            own = person_units.unit()
            answer = dict(answer, text=person_units.sentences(answer.get("text"), own))
    if tool in out_of_date.LOOKS_AT_SHAPES and isinstance(answer.get("text"), str):
        old = out_of_date.line(App.ActiveDocument, args) if App.ActiveDocument is not None else ""
        if old:
            answer = dict(answer, text=old + "\n" + answer["text"])
    if read_as and isinstance(answer.get("text"), str):
        answer = _with_words(answer, catalog.spellings.said(read_as))
    if answer.get("is_error") and redo:
        answer = _redo_note(answer, redo)
    return answer


def _with_words(answer, words):
    """The answer with a sentence more on its first line (JSON may follow on the next)."""
    first, line, rest = answer["text"].partition("\n")
    return dict(answer, text=first.rstrip() + words + line + rest)


# tools that change sizes of what is there: a cut of a fixed length may no longer go through
LOOKS_AT_CUTS = (
    "edit_step",
    "set_parameter",
    "set_model_parameter",
    "set_sketch_dimension",
    "sketch_dimension",
    "sketch_pattern",
    "press_pull",
)
# tools that move points of a sketch: what sat there in another sketch may stay behind
LOOKS_AT_PLACES = (
    "set_parameter",
    "set_model_parameter",
    "set_sketch_dimension",
    "sketch_dimension",
    "sketch_pattern",
)
LOST_SOLID = (
    "it left %s without any solid (the geometry kernel lost it, with no error of its own). Often "
    "two walls lie almost, not exactly, on each other: change the size or the place a little "
    "(0.01 mm)"
)
LABELS_GROUP = "User parameter:BaseApp/Preferences/Document"


def _window_labels():
    """Labels as the window gives them, also without it (the command line, the MCP server's
    headless mode, the docs' examples): every component has its own Body1. The window turns
    FreeCAD's DuplicateLabels on (theme.py); without it FreeCAD made the second component's
    Body1 "Body001". On for the call only; returns what to put back (_labels_back)."""
    try:
        group = App.ParamGet(LABELS_GROUP)
        if group.GetBool("DuplicateLabels", False):
            return None
        had = "DuplicateLabels" in group.GetBools()
        group.SetBool("DuplicateLabels", True)
        return (group, had)
    except Exception as exc:
        warn("AI: labels: %s" % exc)
        return None


def _labels_back(were):
    """The person's own DuplicateLabels again after a call (nothing of the call's kept in
    their settings)."""
    if were is None:
        return
    group, had = were
    try:
        if had:
            group.SetBool("DuplicateLabels", False)
        else:
            group.RemBool("DuplicateLabels")
    except Exception as exc:
        warn("AI: labels: %s" % exc)


def _length_reader(text):
    """A length typed as a text -> mm: a number without a unit is in the active design's
    units (millimetres with no design open)."""
    from .. import parameters, parameters_core

    doc = App.ActiveDocument
    if doc is None:
        return parameters_core.read(text, {}, "mm", "length", True, None, "deg").value
    return parameters.read(doc, text, "length").value


def _formulas_of(given):
    """{path: (formula, value)} of the texts that name a parameter (formulas.py)."""
    doc = App.ActiveDocument
    found = {}
    if doc is None:
        return found
    for path, (text, kind) in given.items():
        try:
            value, formula = formulas.read(doc, text, "number" if kind == "count" else kind)
        except Exception as exc:  # (it was read a moment ago)
            warn("AI: %s: %s" % (path, exc))
            continue
        if formula is not None:
            found[path] = (formula, value)
    return found


def _other_reader(text, kind):
    """An angle (degrees) or a count given as a text: a value or a parameter's formula."""
    from .. import parameters, parameters_core

    expect = "angle" if kind == "angle" else "number"
    doc = App.ActiveDocument
    if doc is None:
        value = parameters_core.read(text, {}, "mm", expect, True, None, "deg").value
    else:
        value = parameters.read(doc, text, expect).value
    if kind != "count":
        return value
    if abs(value - round(value)) > 1e-9:
        raise ValueError("it is %.6g" % value)
    return int(round(value))


def _undo_names():
    """(design name, its Undo list) of the active design, or None."""
    try:
        doc = App.ActiveDocument
        return (doc.Name, list(doc.UndoNames)) if doc is not None else None
    except Exception:
        return None


def _stopped(tool, args, stop, call, undo_before):
    """The answer of a call stopped at a safe point (progress.Stopped): the half-made change
    of a changing call is taken back (its one Undo step, still open), and the answer says
    what stopped it and what, if anything, was done before (steps already committed)."""
    seconds = time.monotonic() - call["started"]
    kept = []
    if not catalog.is_read_only(tool):
        try:
            active = App.getActiveTransaction()
            if active:
                if App.ActiveDocument is not None:
                    _joints_first(App.ActiveDocument)
                App.closeActiveTransaction(True)  # (taken back: nothing half-made stays)
        except Exception as exc:
            warn("AI: a stopped call's undo step: %s" % exc)
        try:
            doc = App.ActiveDocument
            if doc is not None:
                _right_again(doc)
                if undo_before is not None and undo_before[0] == doc.Name:
                    kept = progress.added_steps(list(doc.UndoNames), undo_before[1])
                if progress.for_undo(stop.reason) and kept:  # (Undo takes the whole call back)
                    for _name in kept:
                        doc.undo()
                    doc.recompute()
                    kept = []
        except Exception as exc:
            warn("AI: after a stopped call: %s" % exc)
    log("AI: %s stopped after %.1f s (%s)" % (tool, seconds, stop.reason))
    return bridge_core.error_result(progress.stopped_text(tool, stop.reason, seconds, kept))


def _recomputing():
    """True while a design recomputes: no safe point (progress.set_guard)."""
    try:
        for doc in App.listDocuments().values():
            if doc.Recomputing:
                return True
    except Exception:
        pass
    return False


progress.set_guard(_recomputing)


def _redo_names():
    """(design name, [what Redo would bring back]) of the active design, or None."""
    try:
        doc = App.ActiveDocument
        return (doc.Name, list(doc.RedoNames)) if doc is not None and doc.RedoNames else None
    except Exception:
        return None


def _redo_note(answer, redo):
    """A refused call changes nothing, but FreeCAD empties the Redo list whenever a change is
    tried (it opens a transaction, then takes it back): the answer says so, rather than
    leaving the person's Ctrl+Y doing nothing unexplained (review X5)."""
    try:
        doc = App.getDocument(redo[0]) if redo[0] in App.listDocuments() else None
        if doc is None or list(doc.RedoNames) == redo[1]:
            return answer
        text = answer["text"].rstrip()
        answer = dict(answer)
        answer["text"] = text + (
            "\n(The design is as it was, but trying this emptied the Redo list: %s can no "
            "longer be redone.)" % ", ".join("'%s'" % name for name in redo[1][:3])
        )
        log("AI: a refused call emptied the Redo list")
    except Exception:
        pass
    return answer


def _where_rebuild(why):
    """A refusal for want of a rebuild names the open design that has one (beta 3 QA)."""
    try:
        if why == catalog.NEEDS.get("reference"):
            from .actions import rebuild_actions

            return rebuild_actions.no_rebuild_here(App.ActiveDocument) or why
    except Exception:
        pass
    return why


def _note_used_up(doc):
    """Without a window: which bodies are used up before a change (after_change compares; what an
    earlier design of the same name left is no answer)."""
    from .. import bodies

    bodies.forget(doc.Name)
    bodies.sync_consumed(doc, initial=True)


def _run(tool, args, host, found=None, step_name=None):
    try:
        problems = catalog.validate(tool, args)
        if problems:
            return bridge_core.error_result("Not done: " + "; ".join(problems) + ".")
        entry = catalog.tool(tool)
        ok, why = catalog.availability(tool, state(host))
        if not ok and tool == "create_drawing" and args.get("configuration"):
            # (another configuration than the shown one, which may be all lattice)
            ok = bool(state(host).get("design"))
        if not ok:
            return bridge_core.error_result(_where_rebuild(why))
        args, left = formulas.into_arguments(entry, args, found or {})
        ctx = Context(host, tool, args)
        ctx.formulas, ctx.untied = left, left
        ctx.step_name = step_name
        from . import actions
        from .. import timeline_ops
        from .actions import verify_actions

        doc = App.ActiveDocument
        from . import naming

        if entry["changes_design"] and doc is not None and not host.gui:
            _note_used_up(doc)
        if entry["changes_design"] and tool not in naming.FREE_TOOLS and naming.enforced():
            owed = naming.owed(doc)
            if owed:
                return bridge_core.error_result(naming.refusal(owed))
        made_before = naming.snapshot(doc) if entry["changes_design"] else None
        ctx.made_before = made_before
        # (not for each step of a run: "last change" is the whole of it, and reading a design of
        # 60 parts before every one of its 180 steps was a third of the time)
        inner = _TELLING["calls"] > 1
        before = verify_actions.before_change(doc) if entry["changes_design"] and not inner else None
        handler = None
        if entry["kind"] != "steps":
            handler = actions.ACTIONS.get(tool)
            if handler is None:
                return bridge_core.error_result("Fission 180 cannot do %s yet." % tool)
        # the undo steps Fission 180's timeline and history operations open are named after
        # the call too ("AI: Suppress", not "Suppress Fillet 1"): Undo last AI step finds them
        failed = True
        try:
            with timeline_ops.undo_title(ctx.title):
                answer = ctx.build() if handler is None else handler(ctx, args)
            failed = bool(answer.get("is_error"))
        finally:
            if entry["changes_design"]:
                _close_left_transaction(ctx.title, failed)
        if ctx.formulas and entry["changes_design"] and not answer.get("is_error"):
            tied = formulas.tied_text(tool, ctx.formulas, ctx.untied)
            answer = dict(answer, text=answer["text"].rstrip() + tied) if tied else answer
        if ctx.untied and entry["changes_design"] and not answer.get("is_error"):
            answer = dict(answer, text=answer["text"].rstrip() + formulas.left_text(ctx.untied))
        if before is not None and not answer.get("is_error"):
            verify_actions.after_change(before["doc"], before)  # (diff_design last_change)
        if not answer.get("is_error") and entry["changes_design"]:
            if tool == "new_design" or ctx.began_design:
                made_before = set()  # its empty body is the AI's too
            elif App.ActiveDocument is not doc:
                made_before = None  # another design opened: nothing of it was made here
        if made_before is not None and not answer.get("is_error"):
            now = App.ActiveDocument
            made = naming.wait_for_solid(now, tool, naming.made_since(now, made_before))
            try:
                told = summary(now) if args.get("name") or tool in naming.FROM_FILE else ""
                naming.name_by_file(tool, made)
                naming.apply_name(tool, args.get("name"), made)
                known = ctx.named_step or naming.body_called(now, args.get("name"))
                unused = "" if known else naming.unused_note(tool, args.get("name"), made)
                unused += _name_twice(App.ActiveDocument, args.get("name"), made_before)
                if isinstance(answer.get("text"), str):  # (the name given, beside the id)
                    answer = dict(answer, text=naming.with_names(answer["text"], made))
                if unused and not told and isinstance(answer.get("text"), str):
                    answer = dict(answer, text=answer["text"].rstrip() + unused)
                if told and isinstance(answer.get("text"), str):  # ("Body2" has its name now)
                    text = answer["text"].replace(told, summary(now), 1) + unused
                    answer = dict(answer, text=text)
            except Exception as exc:
                warn("AI: naming: %s" % exc)
            note = (
                naming.note_made(App.ActiveDocument, made_before, made) if naming.enforced() else ""
            )
            if note and isinstance(answer.get("text"), str):
                answer = dict(answer)
                answer["text"] = answer["text"].rstrip() + note
        return answer
    except UserError as exc:
        return bridge_core.error_result(str(exc))
    except Exception as exc:  # never let a tool call end Fission 180
        if not _refusal(exc):  # (a selector or a step that cannot be built is a refusal)
            warn("AI tool %s: %s" % (tool, exc))
        return bridge_core.error_result(
            "Not done (%s): %s" % (tool, plain_errors.plain(exc, _plain(exc)))
        )


def _refusal(exc):
    """True for an error that is an answer to the AI (its arguments cannot be done here: a
    selector that picks another number of elements, a step that cannot be built), not a fault
    of Fission 180's: it is said to the AI, not logged as a warning."""
    from .. import parameters_core
    from .ops.core import BuildError
    from .ops.selectors import SelectionError

    return isinstance(
        exc, (BuildError, SelectionError, UserError, _NoChange, parameters_core.ParameterError)
    )


def _take_back(doc):
    """The call's open undo step is thrown away."""
    _joints_first(doc)
    doc.abortTransaction()


def _joints_first(doc):
    from .. import joints

    joints.before_taken_back(doc)


def _right_again(doc):
    """The design is right after a change was taken back: every shape is back as it was (undo_fast), or it is computed
    again. (A refused edit of an early step computed all the steps after it once more, 2026-12-30.)"""
    from .. import undo_fast

    try:
        if not undo_fast.after_cancel(doc):
            doc.recompute()
    except Exception as exc:
        warn("AI: the design after a change was taken back: %s" % exc)


def _close_left_transaction(title, failed):
    """FreeCAD keeps a transaction open after commitTransaction / abortTransaction when
    nothing was recorded in it yet (a Visibility change is not recorded, for one): the next
    change, made outside a transaction (a failed edit's search for the largest value that
    fits, the person's next click), would land in that step. Close ours (`title`): taken
    back when the call failed (a failed call changes nothing), kept otherwise. A transaction
    someone else opened (a dialog in the window) is left alone."""
    try:
        active = App.getActiveTransaction()
        if active and active[0] == title:
            App.closeActiveTransaction(bool(failed))
    except Exception as exc:
        warn("AI: closing an undo step left open: %s" % exc)


def settled_recompute(doc):
    """Recompute after a change as the window shows it (timeline_ops.recompute): a red step
    adds nothing and the steps after it still build. FreeCAD's own recompute stops at a red
    step, so an edit or a new step after one changed nothing in the body (the answer's
    volume and get_design were stale; without a window nothing settled it later)."""
    try:
        from .. import timeline_ops

        timeline_ops.recompute(doc)
        if not App.GuiUp:  # (with the window its watch does this: joints_ui.Watch)
            from .. import joints

            joints.after_rebuild(doc)
    except Exception as exc:
        warn("AI: settling the design after a change: %s" % exc)
        try:
            doc.recompute()
        except Exception:
            pass


def _plain(exc):
    text = str(exc).strip() or exc.__class__.__name__
    for prefix in ("Exception: ", "<Exception> "):
        if text.startswith(prefix):
            text = text[len(prefix) :]
    return text


class Context:
    """What one call works with: the host, the design, the step builder."""

    _missing = None  # the id the last steps did not find (a KeyError's)
    formulas = {}  # {path: (formula, value)}: the values given as a parameter (formulas.py)
    untied = {}  # the ones of them nothing follows: said in the answer
    _why_not = ""  # why the call's value did not fit, in the kernel's or the tool's words
    began_design = False  # the call (a step of run_steps) made the design it works in
    step_name = None  # the "name" given to a tool that makes a step (a hole, a pattern)
    made_before = None  # the bodies and sketches there were before the call (naming.snapshot)
    named_step = False  # the call's name went to its step

    def __init__(self, host, tool, args):
        self.host = host
        self.tool = tool
        self.args = args
        self.entry = catalog.tool(tool)
        self.title = person_units.sentences(catalog.step_title(tool, args), person_units.unit())

    # -- the design -------------------------------------------------------------------------
    @property
    def doc(self):
        return App.ActiveDocument

    def need_doc(self, create=False):
        doc = App.ActiveDocument
        if doc is None and create:
            doc = self.host.new_document("Untitled")
            self.host.ready(doc)
            self.host.ensure_body(doc)
            self.began_design = True
            log("AI: new design %s" % doc.Name)
        if doc is None:
            raise UserError(catalog.NEEDS["design"])
        self.host.ready(doc)
        return doc

    def builder(self, doc=None):
        from .ops import core

        doc = doc or self.need_doc()
        solid = (catalog.tool(self.tool) or {}).get("category") in ("sketch", "create")
        find = getattr(self.host, "solid_body", self.host.find_body) if solid else self.host.find_body
        body = find(doc) or self.host.ensure_body(doc)
        builder = _BUILDERS.get(doc.Name)
        if builder is None or builder.doc is not doc or not _alive(builder.body):
            builder = _BUILDERS[doc.Name] = core.Builder.attach(doc, body)
        else:
            builder.learn()
            builder.body = body
        for key in [k for k, obj in builder.objects.items() if not _alive(obj)]:
            builder.objects.pop(key, None)
            builder.ops.pop(key, None)
        for key, obj in builder.objects.items():  # every sketch is a sketch step (a sketch of
            if obj.TypeId == "Sketcher::SketchObject":  # open curves too: paths, rails)
                builder.ops[key] = "sketch"
        builder.measure_bodies = None
        builder.measure_components = None
        return builder

    def resolve(self, ident, what="step, body or component"):
        """The object an id names: its Name, its Label, or the timeline's name for it."""
        doc = self.need_doc()
        return resolve(doc, ident, what)

    def full_path(self, path):
        """A file path the AI gave: ~ is the home folder. A relative path is refused (the
        AI cannot know which folder Fission 180 runs in, so the file would land somewhere
        unexpected), except on the command line, where it is read from the folder the
        command was typed in (the host's relative_base)."""
        import os

        if not isinstance(path, str) or not path.strip():
            raise UserError("Give a full path for the file.")
        path = os.path.expanduser(path.strip())
        if not os.path.isabs(path):
            if not self.host.relative_base:
                raise UserError(
                    "%r is not a full path: give the whole path, like %s (Fission 180 does not "
                    "guess the folder)." % (path, os.path.join(os.path.expanduser("~"), path))
                )
            path = os.path.join(self.host.relative_base, path)
        return os.path.abspath(path)

    def body_of(self, ident):
        from .. import bodies

        obj = self.resolve(ident, "body or step")
        body = obj if bodies.is_body(obj) else bodies.body_of(obj)
        if body is None:
            from .ops.core import no_body_words

            raise UserError(no_body_words(ident, obj) + ".")
        return _in_design(body)  # (a step of a used-up body names that body)

    def new_id(self, base):
        doc = self.need_doc()
        objects = doc.Objects  # (read once: a new list of every object each time)
        taken = {o.Name for o in objects} | {o.Label for o in objects}
        builder = _BUILDERS.get(doc.Name)
        if builder is not None:
            taken |= set(builder.objects)
        n = 1
        while "%s%d" % (base, n) in taken:
            n += 1
        return "%s%d" % (base, n)

    # -- changing -----------------------------------------------------------------------------
    def change(self, fn, title=None):
        """Run fn() as one Undo step; a failure takes it back. Returns fn's value."""
        doc = self.need_doc()
        title = title or self.title
        if self.tool in LOOKS_AT_CUTS:
            self.through = change_notes.through(doc)
            self.pieces = change_notes.pieces(doc)
        if self.tool in LOOKS_AT_PLACES:
            self.places = change_notes.places(doc)
        looked = self.tool in LOOKS_AT_CUTS
        had = _bodies_with_solid(doc) if looked else {}
        broken = _broken(doc) if looked else {}
        doc.openTransaction(title)
        try:
            value = fn()
            if self.args.get("keep_through"):
                self._open_again(doc, self.through)
            settled_recompute(doc)  # (in this undo step: it can point later steps elsewhere)
            lost = _lost_solids(doc, broken, had) if looked else []
            if lost:
                raise UserError("Not done: " + LOST_SOLID % ", ".join(lost) + ".")
            doc.commitTransaction()
            _close_left_transaction(title, False)
        except BaseException:
            _take_back(doc)
            _close_left_transaction(title, True)  # (else the recompute below lands in it)
            transactions.follow_again(doc)
            _right_again(doc)
            raise
        self.host.after_change(doc)
        log(title)
        return value

    def build(self):
        """A tool that is design steps: built with fission180/ai/ops in one Undo step."""
        doc = self.need_doc(create="design" not in self.entry["needs"])
        builder = self.builder(doc)
        builder.notes = []  # (what this call's answer should also say: a spline that swings out)
        step_id = self.new_id(self.entry["id_base"] or DEFAULT_IDS.get(self.tool, "Step"))
        steps = catalog.to_steps(self.tool, self.args, step_id)
        steps = [_prepared(doc, builder, s) for s in steps]
        before = _broken(doc)
        shapes_before = shape_signature(doc) if self.tool not in KEEPS_SHAPES else None
        corners_before = corners(doc) if self.tool == "move_copy" else None
        through = change_notes.through(doc) if self.tool in LOOKS_AT_CUTS else None
        pieces = change_notes.pieces(doc) if self.tool in LOOKS_AT_CUTS else None
        places = change_notes.places(doc) if self.tool in LOOKS_AT_PLACES else None
        limited = bool(value_fit.candidates(self.tool, self.args))
        began = time.perf_counter()
        failed = self._run_steps(doc, builder, steps, step_id, before, shapes_before, limited, through)
        for _attempt in range(8):  # a step named as get_timeline shows it ("Sketch 1")
            args = _ids_for_names(doc, self.args, self._missing) if failed else None
            if args is None:
                break
            self.args = args
            steps = catalog.to_steps(self.tool, args, step_id)
            steps = [_prepared(doc, builder, s) for s in steps]
            began = time.perf_counter()  # (one try: the one with the ids)
            failed = self._run_steps(doc, builder, steps, step_id, before, shapes_before, limited, through)
        if failed is not None:
            text, no_change = failed
            if limited and (no_change or value_fit.is_limit(text)):
                self._why_not = text
                # (how long the refused call took: what one try of the search will take)
                took = time.perf_counter() - began
                found = {}
                extra = self._largest(doc, builder, step_id, before, shapes_before, took, found)
                if extra:
                    text = text.rstrip()
                    if not text.endswith("."):
                        text += "."
                    return bridge_core.error_result(
                        "Not done (%s): %s%s" % (self.title, text, extra)
                    )
                if found.get("nothing") and not no_change:
                    # not even the smallest value builds: the refusal must not tell the agent
                    # to use a smaller one (the independent verifier, 2026-12-16)
                    words, unit, smallest = found["nothing"]
                    return bridge_core.error_result(
                        "Not done (%s): %s"
                        % (self.title, value_limits.no_smaller(text, words, smallest, unit))
                    )
            if not no_change:
                return bridge_core.error_result("Not done (%s): %s" % (self.title, text))
            # changed nothing and no smaller value helps: built as asked, with the warning
            # below (as before value_fit)
            steps = catalog.to_steps(self.tool, self.args, step_id)
            steps = [_prepared(doc, builder, s) for s in steps]
            failed = self._run_steps(
                doc, builder, steps, step_id, before, shapes_before, False, through
            )
            if failed is not None:
                return bridge_core.error_result("Not done (%s): %s" % (self.title, failed[0]))
        if builder.body is not None and _alive(builder.body):
            self.host.set_active_body(builder.body)
        self.host.after_change(doc)
        made = builder.objects.get(step_id) if self.entry["own_id"] else None
        named = ""
        if made is not None and _alive(made):
            named = " Its id is %r." % made.Name
            if made.Label not in (made.Name, step_id):
                named = " Its id is %r (shown as %r)." % (made.Name, made.Label)
        log(self.title)
        tl = _timeline(doc)  # (one read of the timeline for all three questions: S02-09)
        broke = broke_text(doc, before, tl)
        unchanged = ""
        if (
            shapes_before is not None
            and not broke
            and _marker_at_end(doc, tl)
            and shape_signature(doc) == shapes_before
            and (corners_before is None or corners(doc) == corners_before)
        ):
            unchanged = NOTHING_CHANGED
            log("%s changed no solid" % self.title)
        facts = where_words.facts(made) if made is not None and _alive(made) else ""
        if facts:
            named = named.rstrip(".") + ": %s." % facts
        said = ""
        for note in dict.fromkeys(getattr(builder, "notes", None) or []):
            said += " " + note
        try:
            if made is not None and _alive(made):
                said += change_notes.pattern_words(made) + where_words.words(self.tool, made)
                if self.tool == "create_sketch":
                    said += where_words.size_words(made, said)
            if made is not None and _alive(made):  # (what the timeline shows in yellow at the new step)
                yellow = str(getattr(made, "Fission180Warning", "") or "").strip()
                if yellow and yellow.rstrip(".").lower() not in said.lower():
                    said += " Look at it: %s." % yellow.rstrip(".")
            if self.tool == "set_parameter":
                said += change_notes.own_value_words(doc, {s.get("name") for s in steps})
            said += _look(doc, through, places, pieces)
        except Exception as exc:  # (the step is made: never "Not done" for want of a sentence)
            warn("AI tool %s: the notes of its answer: %s" % (self.tool, exc))
        told = summary(doc, tl)
        if unchanged and told.endswith(AS_BEFORE):  # (said once, with what it may come from)
            told, unchanged = (told, "") if told.startswith("Changed: ") else ("", unchanged)
        text = (told + broke + unchanged + said).strip()
        return bridge_core.result(("Done: %s.%s %s" % (self.title, named, text)).rstrip())

    def _open_again(self, doc, through):
        """keep_through: the cuts and holes that went through before this change and stop inside
        the part now go through all of it (in the same Undo step)."""
        from .actions import timeline_actions

        doc.recompute()
        for name in change_notes.now_blind(doc, through):
            step = doc.getObject(name)
            if step.TypeId == "PartDesign::Hole":
                timeline_actions._edit_with(doc, step, {"extent": "all"}, "hole")
            else:
                timeline_actions._edit_extrude(doc, step, {"through_all": True})

    def _run_steps(self, doc, builder, steps, step_id, before, shapes_before, limited, through):
        """Build the steps as one Undo step. None when done; else (the reason in words,
        True when the steps built but changed no solid: only checked when `limited`, a
        call with a size value that may not fit). A failure takes everything back."""
        from .. import parameters
        from .ops.core import BuildError

        self._missing = None
        body = builder.body  # (a failed step that made a new body takes it with it)
        names_before = {o.Name for o in doc.Objects} if self.formulas else None
        solids_before = _bodies_with_solid(doc)
        builder.given, builder.tied = dict(self.formulas or {}), {}
        shots = parameters._sketch_shots(doc) if self.tool == "set_parameter" else {}
        signs = parameters.signs_of(doc) if shots else None
        doc.openTransaction(self.title)
        try:
            for n, step in enumerate(steps):
                if len(steps) > 1:  # (a safe point between two steps of the call: wave 8)
                    progress.step("building %s" % step.get("op", "a step"), n, len(steps))
                builder.run(step)
            self._follow_formulas(doc, builder, steps, step_id, names_before)
            self._link_to_rules(builder, steps)
            if self.args.get("keep_through"):
                self._open_again(doc, through)
            self._name_step(builder.objects.get(step_id))
            if limited and self._changed_nothing(doc, before, shapes_before):
                raise _NoChange(self.title)  # (a shell thicker than the part)
            settled_recompute(doc)  # (in this undo step: it can point later steps elsewhere)
            if shots:
                # (as Change Parameters: a fixed curve that a size pulled along was "Done")
                held = parameters.keep_sketches(doc, shots, signs)
                if held:
                    raise BuildError(held)
            lost = _lost_solids(doc, before, solids_before)
            if lost:
                raise BuildError(LOST_SOLID % ", ".join(lost))
            doc.commitTransaction()
            _close_left_transaction(self.title, False)
            return None
        except progress.Stopped:  # (the person's Stop: everything of the call taken back)
            _take_back(doc)
            _close_left_transaction(self.title, True)
            builder.objects.pop(step_id, None)
            raise
        except Exception as exc:
            _take_back(doc)
            _close_left_transaction(self.title, True)
            try:
                parameters._put_back_sketches(doc, shots)
            except Exception:
                pass
            _right_again(doc)
            builder.objects.pop(step_id, None)
            if _alive(body):
                builder.body = body
            text = _plain(exc)
            missing = getattr(exc, "missing", None)
            if isinstance(exc, KeyError) or missing:  # an id the design does not have
                self._missing = missing or (exc.args[0] if exc.args else None)
                text = (
                    "there is no step, sketch or body called %s here (get_design and "
                    "get_timeline list the ids)." % (repr(missing) if missing else text)
                )
                try:
                    text += _there_are(doc, self._missing, "step, body")
                except Exception as why:
                    warn("AI: the names like %r: %s" % (self._missing, why))
            elif not _refusal(exc):
                warn("AI %s: %s" % (self.tool, text))
                text = plain_errors.plain(exc, text)
            if text.startswith("There is no parameter named"):
                text = text.rstrip(".") + " (list_parameters lists the parameters there are)."
            return _clean(text), isinstance(exc, _NoChange)

    def _follow_formulas(self, doc, builder, steps, step_id, names_before):
        """Tie what the steps just made to the parameters its values were given as (in the
        call's own Undo step); what cannot be tied stays in self.untied and is said."""
        if not self.formulas:
            return
        left = dict(self.formulas)
        try:
            new = [o for o in doc.Objects if o.Name not in names_before]
            made = builder.objects.get(step_id)
            if made is not None and made not in new:
                new.append(made)
            tied = getattr(builder, "tied", None) or {}
            for step in steps:
                if step.get("id") in tied:
                    formulas.bind_tied(builder.objects[step["id"]], tied[step["id"]], left)
                if step.get("op") == "sketch" and step.get("geometry"):
                    formulas.bind_geometry(builder.objects[step["id"]], step["geometry"], left)
            formulas.bind_steps(doc, new, left)
            doc.recompute()
        except Exception as exc:  # (the step stands with its numbers; the answer says so)
            warn("AI %s: a value was not tied to its parameter: %s" % (self.tool, exc))
        self.untied = left

    def _link_to_rules(self, builder, steps):
        """What a dialog does at OK: a wall as thick as the body's plastic rule says follows the
        rule (a configuration's other rule changed nothing in a part an AI had shelled,
        2026-12-23), and one given another thickness no longer does."""
        from .. import plastic

        for step in steps:
            for key in ("id", "target"):
                name = step.get(key)
                made = builder.objects.get(name) if isinstance(name, str) else None
                tool = plastic.tool_of(made) if made is not None else None
                if tool is not None:
                    plastic.remember_links(made, tool)

    def _name_step(self, made):
        """The step called what the call's "name" says (in the call's own Undo step): the
        timeline shows it, and the next calls can use it for its id."""
        from . import naming

        name = self.step_name
        if not name and self.tool in naming.NAMEABLE and self.made_before is not None:
            # (an extrude joined to a body there was: "name" is the step's, not a body's)
            if not naming.fresh(self.doc, self.made_before):
                name = (self.args.get("name") or "").strip()
        if not name or made is None or not _alive(made):
            return
        if name != self.step_name and any(o.Label == name for o in self.doc.Objects):
            return  # (the body it went into has that name: two would answer to it)
        from .. import timeline_ops

        label = timeline_ops.STEP_LABEL
        setattr(made, label if label in made.PropertiesList else "Label", name)
        self.named_step = True

    def _changed_nothing(self, doc, before, shapes_before):
        """True when the steps just built left every solid's volume and size as they were
        (no step broke and the history marker is at the end, so the bodies show the
        result). For a call with a size value: a shell as thick as the part gives back a
        solid of the same volume with other faces, which is no shell either."""
        if shapes_before is None:
            return False
        tl = _timeline(doc)  # (one read for both questions; this is before the commit and the
        if not _marker_at_end(doc, tl):  # recompute after it, so not shared with build's)
            return False
        if breaks(doc, before, tl):
            return False
        return _same_volumes(shape_signature(doc), shapes_before)

    def _trial(self, doc, builder, step_id, args, before, shapes_before):
        """Build this call with other arguments in a transaction that is taken back: True
        when it builds, breaks no step and (for a tool that changes solids) changes one."""
        ok = False
        body = builder.body
        doc.openTransaction("AI: trying a value")
        try:
            if args.get("expressions"):  # (a formula would put the value being tried back)
                kept = {
                    k: v for k, v in args["expressions"].items() if args.get(k) == self.args.get(k)
                }
                args = dict(args, expressions=kept)
            steps = catalog.to_steps(self.tool, args, step_id)
            for step in [_prepared(doc, builder, s) for s in steps]:
                builder.run(step)
            ok = (
                not breaks(doc, before)
                and not self._changed_nothing(doc, before, shapes_before)
                and _solids_valid(doc, shapes_before)
            )
        except Exception:
            ok = False
        finally:
            _take_back(doc)
            _close_left_transaction("AI: trying a value", True)
            builder.objects.pop(step_id, None)
            # a try that made a new body (a gear, a primitive, a new-body extrude) took it with
            # it: the next try starts from the body the call started from (else every later
            # try failed on the deleted body, and "the largest value that fits" was the
            # search's first, smallest try)
            if _alive(body):
                builder.body = body
        return ok

    def _largest(self, doc, builder, step_id, before, shapes_before, per_try=0.0, found=None):
        """The sentence giving the largest value that fits (value_fit), or "" (`found`: see
        value_fit.largest). The design is left exactly as it was."""
        try:
            other = value_fit.other_choice(self.tool, self.args, self._why_not)
            if other is not None and self._trial(
                doc, builder, step_id, other[0], before, shapes_before
            ):
                return other[1]  # (the same value, another option: no search of 40 s and more)
            return value_fit.largest(
                self.tool,
                self.args,
                lambda args: self._trial(doc, builder, step_id, args, before, shapes_before),
                per_try=per_try,
                found=found,
            )
        except Exception as exc:
            warn("AI %s: the largest value that fits was not found (%s)" % (self.tool, exc))
            return ""
        finally:
            try:
                doc.recompute()
            except Exception:
                pass

    def done(self, text, doc=None, before=None):
        doc = doc or self.doc
        tail = ""
        if doc is not None:
            tail = " " + summary(doc) + (broke_text(doc, before) if before is not None else "")
            tail += _look(doc, *(getattr(self, n, None) for n in ("through", "places", "pieces")))
        return bridge_core.result(text.rstrip() + tail)


_BUILDERS = {}


def _same_volumes(one, other):
    """Two shape_signatures: every body's volume and box are the same."""
    if one is None or other is None:
        return one is other
    return one.keys() == other.keys() and all(solid.as_big(other[name]) for name, solid in one.items())


def _solids_valid(doc, shapes_before):
    """True when every body a trial changed is a valid shape (a trial is stricter than a
    real call, so the largest value it finds always builds)."""
    from .. import bodies

    try:
        found = bodies.solid_bodies(doc)
    except Exception:
        return True
    now = shape_signature(doc) or {}
    for body in found:
        if shapes_before is not None and now.get(body.Name) == shapes_before.get(body.Name):
            continue
        try:
            if not body.Shape.isValid():
                return False
        except Exception:
            return False
    return True


def _bodies_with_solid(doc):
    """{name: label} of the bodies that hold a solid."""
    from .. import bodies

    try:
        return {b.Name: b.Label for b in bodies.solid_bodies(doc)}
    except Exception:
        return {}


def _lost_solids(doc, broken_before, had):
    """The labels of bodies that held a solid and are still there without one, while no step
    is marked as failed: a kernel step that gave nothing back and called it valid."""
    out = []
    now = _bodies_with_solid(doc)
    gone = [name for name in had if name not in now]
    if not gone or not _marker_at_end(doc):
        return out
    if any(k not in (broken_before or {}) for k in _broken(doc)):
        return out  # (the answer names the steps that failed)
    from .. import bodies

    for name in gone:
        body = doc.getObject(name)
        tip = getattr(body, "Tip", None) if body is not None and bodies.is_body(body) else None
        try:
            if tip is not None and tip.TypeId.startswith("PartDesign::") and not (
                tip.Shape.Solids or tip.Shape.Faces
            ):
                out.append(had[name])
        except Exception:
            continue
    return out


class _NoChange(Exception):
    """A step with a size value built but changed no solid (the size does not fit)."""

    def __init__(self, title):
        Exception.__init__(
            self,
            "%s left every solid's volume as it was: the value does not fit here "
            "(OpenCASCADE gave the part back unchanged)." % title.replace("AI: ", ""),
        )


def forget(doc_name, closed=False):
    """Drop the step builder kept for a design (its steps changed under it); closed: the
    design was closed, so its snapshots for diff_design go too."""
    _BUILDERS.pop(doc_name, None)
    if not closed:
        return
    from .. import undo_groups

    undo_groups.forget(doc_name)
    _TELLING["seen"].pop(doc_name, None)
    try:
        from .actions import verify_actions

        verify_actions.forget(doc_name)
    except Exception:
        pass


def _alive(obj):
    try:
        return obj is not None and obj.isAttachedToDocument()
    except Exception:
        return False


def _clean(text):
    """A BuildError's text without the step-language prefix ("extrude 'Extrude1': ")."""
    import re

    return re.sub(r"^(?:[a-z_0-9]+ '[^']*'|sf_[a-z_0-9]+): ", "", text)


def _at_marker(doc, step):
    """A Fillet / Chamfer made while the history marker is rolled back goes in at the
    marker and keeps the later blends' edges (blend_insert, as the dialog does)."""
    if step.get("op") not in ("blend_fillet", "blend_chamfer"):
        return step
    try:
        from .. import timeline_ops

        if timeline_ops.timeline(doc).at_end:
            return step
    except Exception:
        return step
    out = dict(
        step, op="blend_insert", kind="fillet" if step["op"] == "blend_fillet" else "chamfer"
    )
    if "features" in out:
        raise UserError(
            "With the history marker rolled back, pick the edges with edges / faces (features "
            "only works at the end of the timeline)."
        )
    return out


def _prepared(doc, builder, step):
    """A step as the builder runs it: with the step language's newest rules (an AI call is
    new work: ops/step_rules.py), at the history marker (_at_marker), its edge picks given
    as selectors turned into points (_picked_points)."""
    from .ops import step_rules

    return _picked_points(builder, _at_marker(doc, step_rules.with_rules(step)))


# The sheet metal steps of fission180/ai/ops/sheetmetal_ops.py take each edge as a point on it
# ([x, y, z]); their AI tools also take a selector there, like every other tool's: it becomes
# the middle point of each edge it picks on the body the step works on, just before the step
# is built. op -> [(key, one edge only, the point in design coordinates (else the body's own,
# as sf_flange's edges are read))]; "sets": the rows' edges (sheet metal Fillet / Chamfer).
_POINT_PICKS = {
    "sf_flange": (("edges", False, False),),
    "sf_sm_hem": (("edges", False, True),),
    "sf_sm_corner_closure": (("dominant", True, True), ("submissive", True, True)),
    "sf_sm_join_bend": (("first", True, True), ("second", True, True)),
    "sf_sm_fillet": (("sets", False, True),),
    "sf_sm_chamfer": (("sets", False, True),),
}


def _picked_points(builder, step):
    """The step with every edge selector of _POINT_PICKS turned into points (a copy; the step
    itself when it has none). Raises UserError, in words, when a selector picks nothing or
    more than its one edge."""
    keys = _POINT_PICKS.get(step.get("op"))
    if not keys:
        return step
    out = dict(step)
    for key, one, design in keys:
        value = out.get(key)
        if key == "sets" and isinstance(value, list):
            rows = []
            for i, row in enumerate(value):
                if isinstance(row, dict) and isinstance(row.get("edges"), dict):
                    where = "sets[%d].edges" % i
                    row = dict(row, edges=_edge_points(builder.body, row["edges"], where, design))
                rows.append(row)
            out["sets"] = rows
        elif isinstance(value, dict):
            body = builder.body
            if key == "second":  # (Join by Bend: an edge of the other body)
                from .. import bodies

                other = builder.objects.get(step.get("other"))
                body = other if bodies.is_body(other) else bodies.body_of(other)
                if body is None:
                    raise UserError(
                        "Not done: other must name a step of the other sheet metal body."
                    )
            points = _edge_points(body, value, key, design)
            if one and len(points) != 1:
                raise UserError(
                    "Not done: %s must pick one edge; its selector picked %d (give count: 1)."
                    % (key, len(points))
                )
            out[key] = points[0] if one else points
    return out


def _edge_points(body, selector, where, design):
    """[[x, y, z]] the middle point of every edge the selector picks on the body's last step."""
    from .ops import selectors

    tip = getattr(body, "Tip", None) if body is not None else None
    if tip is None or tip.Shape.isNull():
        raise UserError("Not done: there is no sheet metal body here to pick %s on yet." % where)
    shape = tip.Shape
    try:
        names = selectors.select(shape, selector, "edges")
    except Exception as exc:
        raise UserError("Not done: %s: %s." % (where, _plain(exc).rstrip(".")))
    if not names:
        raise UserError("Not done: %s picks no edge of %s." % (where, body.Label))
    place = body.getGlobalPlacement() if design else None
    points = []
    for name in names:
        edge = shape.getElement(name)
        point = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
        if place is not None:
            point = place.multVec(point)
        points.append([point.x, point.y, point.z])
    return points


_NOT_IDS = ("label", "name", "text", "title", "comment", "description", "value", "expression")


# Arguments that name a sketch, and ones that name a body: "Handle" may be both.
_SKETCH_KEYS = ("profile", "sketch", "path", "guide", "guides", "rails", "curve", "sketches")
_BODY_KEYS = ("body", "bodies", "target", "tools", "of", "component", "components")


def _the_one(objs, key):
    """The one of these the argument `key` can mean, or None."""
    if len(objs) > 1 and key in _SKETCH_KEYS:
        objs = [o for o in objs if o.TypeId == "Sketcher::SketchObject"]
    elif len(objs) > 1 and key in _BODY_KEYS:
        objs = [o for o in objs if o.TypeId == "PartDesign::Body"]
    elif len(objs) > 1 and key in ("step", "steps", "features"):
        objs = [o for o in objs if o.TypeId not in ("PartDesign::Body", "App::Part")]
    return objs[0] if len(objs) == 1 else None


def _ids_for_names(doc, args, missing):
    """The arguments with `missing` (an id the steps did not find) replaced by the id of the
    step it names: the timeline's name for it ("Sketch 1", what get_timeline shows) or its
    label. None when it names nothing, or is already an id."""
    if not isinstance(missing, str) or not missing or doc.getObject(missing) is not None:
        return None
    several = [o for o in doc.Objects if o.Label == missing]
    try:
        one = [resolve(doc, missing)]
        why, several = None, several if len({o.TypeId for o in several}) > 1 else one
    except Ambiguous as exc:
        why, several = exc, exc.found  # (a sketch and a body of one name: the argument tells)
    except UserError:
        return None
    if several == [None] or several[:1] and several[0].Name == missing:
        return None
    found = []

    def swap(value, key=None):
        if isinstance(value, dict):
            return {k: (v if k in _NOT_IDS else swap(v, k)) for k, v in value.items()}
        if isinstance(value, list):
            return [swap(v, key) for v in value]
        if value == missing:
            obj = _the_one(several, key) or (one[0] if why is None else None)
            if obj is None:
                raise why
            found.append(key)
            return obj.Name
        return value

    out = swap(args)
    return out if found else None


def _name_twice(doc, name, before):
    """The sentence for a new thing whose name another one of its kind had already ("" when
    none has): a later call that gives the name could mean either."""
    if doc is None or not isinstance(name, str) or not name.strip():
        return ""
    same = [o for o in doc.Objects if o.Label == name.strip()]
    new = [o for o in same if o.Name not in before]
    old = [o for o in same if o.Name in before and new and o.TypeId == new[-1].TypeId]
    if not old:
        return ""
    return " %s is called %r too: use the ids to tell them apart." % (old[0].Name, name.strip())


def _like(ident, names, most=4):
    """The names most like `ident` (its kind first: "Revolute" -> "Revolute 1"), for a
    refusal that says what there is."""
    import difflib

    low = str(ident).lower()
    first = [n for n in names if n.lower().startswith(low) or low.startswith(n.lower())]
    close = difflib.get_close_matches(low, [n.lower() for n in names], n=most, cutoff=0.5)
    out = first + [n for n in names if n.lower() in close and n not in first]
    return list(dict.fromkeys(out))[:most]


def _there_are(doc, ident, what):
    """ " There are: Joint001 (Revolute 1), ..." of the kind asked for, the closest names first
    ("" when none is like it and there are too many to list)."""
    from .. import timeline_ops

    if "joint" in what:
        rows = [(o.Name, o.Label) for o in doc.Objects if hasattr(o, "JointType")]
    else:
        rows = [(i.name, i.display) for i in timeline_ops.timeline(doc).items]
        if "body" in what:
            rows += [(o.Name, o.Label) for o in doc.Objects if o.TypeId == "PartDesign::Body"]
        if "component" in what:
            rows += [(o.Name, o.Label) for o in doc.Objects if o.TypeId == "App::Part"]
    names = {}
    for name, label in rows:
        names.setdefault(name, name if label in (name, "") else "%s (%s)" % (name, label))
    if len(names) <= 6:
        shown = list(names.values())
    else:
        near = _like(ident, [n for row in rows for n in row if n])
        shown = [names[name] for name, label in rows if name in near or label in near]
    shown = list(dict.fromkeys(shown))[:6]
    if not shown:
        return ""
    return " %s %s." % ("There are:" if len(names) <= 6 else "Like it:", ", ".join(shown))


def _same_words(ident, text):
    """Equal but for case, spaces and _ ("base plate" for "Base_Plate")."""
    return "".join(c for c in str(text).lower() if c.isalnum()) == "".join(
        c for c in ident.lower() if c.isalnum()
    )


def resolve(doc, ident, what="step, body or component"):
    if not isinstance(ident, str) or not ident:
        raise UserError("Give the id of a %s." % what)
    obj = doc.getObject(ident)
    if obj is not None:
        return _in_design(obj)
    found = [o for o in doc.Objects if o.Label == ident]
    if len(found) > 1:  # (Tessellate and Volumetric Lattice give their mesh body the name of the solid)
        found = [o for o in found if not _gone(o)] or found
        from .. import mesh_copies  # (a mesh body in linked copies: the original is meant, they follow it)

        found = [o for o in found if not mesh_copies.is_copy(o)] or found
    if len(found) == 1:
        return _in_design(found[0])
    # A body by its name with its component, "Body1 (Bracket)": bodies are numbered per
    # component, so the design's first body and each component's first are all "Body1".
    # The plain "Body1" is the body at the top of the design when there is one.
    from .. import bodies

    named, why = bodies.named(doc, ident)
    if len(named) == 1:
        return named[0]
    if len(named) > 1 and all(bodies.is_body(o) for o in found):
        raise Ambiguous(why, named)
    try:
        from .. import timeline_ops

        items = [i for i in timeline_ops.timeline(doc).items if ident in (i.display, i.title)]
        steps = [o for o in (doc.getObject(i.name) for i in items) if o is not None]
    except Exception:
        steps = []
    if len(steps) == 1 and len(found) < 2:
        return steps[0]
    lister = _lister(what)
    if steps or len(found) > 1:  # (the first of two sketches was taken without a word: 2026-12-22)
        several = list({o.Name: o for o in steps + found}.values())
        one = _the_one(several, what.split()[0].rstrip(","))
        if one is not None:
            return _in_design(one)
        raise Ambiguous(
            "Several things are called %r: use its id (%s)."
            % (ident, ", ".join("%s: %s" % (o.Name, _kind_words(o)) for o in several[:6])),
            several,
        )
    near = [o for o in doc.Objects if ident.strip() and _same_words(ident, o.Label)]
    if len(near) == 1:  # ("base plate" for "Base Plate")
        return _in_design(near[0])
    there = ""
    try:
        there = _there_are(doc, ident, what)
    except Exception as exc:
        warn("AI: the names like %r: %s" % (ident, exc))
    raise UserError("There is no %s called %r (%s lists them).%s" % (what, ident, lister, there))


def _kind_words(obj):
    return obj.TypeId.rpartition("::")[2] or obj.TypeId


def _lister(what):
    """The tool that lists the things of a kind: get_drawing for a drawing's views,
    dimensions and tables (get_design does not list them), else get_design."""
    words = what.split()
    if "drawing" in words or words[-1] in ("dimension", "table", "dimensions", "tables"):
        return "get_drawing"
    return "get_design"


def _gone(obj):
    """Whether this is a body that a step used up."""
    from .. import bodies

    return bodies.is_body(obj) and bodies.used_up_by(obj) is not None


def _in_design(obj):
    """`obj`, unless it is a body a step used up (a Combine's tool, Keep Tools off): that body
    is not in the design (Fusion), so no tool takes it; the answer says which step used it up.
    A Combine's edit names its own tools through bodies.named(editing=) instead."""
    from .. import bodies

    if bodies.is_body(obj):
        step = bodies.used_up_by(obj)
        if step is not None:
            raise UserError(bodies.used_up_text(obj, step))
    return obj


# -- what a change answers ------------------------------------------------------------------
# What the AI was last told of each body, {design: {body: its numbers}}: a design of many
# bodies was told whole after every step (one screw put in: the enclosure, the lid and every
# other screw again). "calls": how deep the call running now is (a call inside a batch).
_TELLING = {"calls": 0, "seen": {}, "now": {}}
AS_BEFORE = " are as before."
LISTED = 3  # so many bodies are all told when one of them changed


def _told(answer):
    """The outermost call has answered: what it said of the bodies is known now."""
    now = _TELLING["now"]
    _TELLING["now"] = {}
    if not answer.get("is_error"):
        for name, bodies_of in now.items():
            _TELLING["seen"][name] = bodies_of


@contextlib.contextmanager
def told_at_the_end():
    """No summary() of the bodies until the run of steps is over (run_steps gives one), and no
    word on what a change did to other steps: looks() has it, of the whole run."""
    was, _TELLING["quiet"] = _TELLING.get("quiet", False), True
    if not was:
        _TELLING["first"] = {}
    try:
        yield
    finally:
        _TELLING["quiet"] = was


def _look(doc, through, places, pieces):
    """What a change did to other steps, in words; in a run of steps kept for its end (half way,
    a pocket whose block is not yet moved seems to go through)."""
    if _TELLING.get("quiet"):
        first = _TELLING["first"].setdefault(doc.Name, ({}, {}, {}))
        for kept, found in zip(first, (through, places, pieces)):
            for key, value in (found or {}).items():
                kept.setdefault(key, value)
        return ""
    return (
        change_notes.blind_words(doc, through)
        + change_notes.beside_words(doc, through)
        + change_notes.loose_words(doc, pieces)
        + change_notes.left_behind_words(doc, places)
    )


def looks(doc):
    """The words _look() kept back during a run of steps, as things stand after it."""
    first = _TELLING.get("first", {}).pop(doc.Name, None)
    return _look(doc, *first) if first else ""


def _place_of(body):
    """Where the component a body sits in stands (None: where the design's origin is)."""
    try:
        parent = body.getParentGeoFeatureGroup()
        return parent.getGlobalPlacement() if parent is not None else None
    except Exception:
        return None


def _names(found):
    """{body id: its name}, with the component's where two bodies share one: an imported STEP
    file has a "Body1" in each of its components."""
    from .. import components

    labels = [b.Label for b in found]
    names = {}
    for body in found:
        names[body.Name] = body.Label
        if labels.count(body.Label) > 1:
            try:
                holder = components.container_of(body)
            except Exception:
                holder = None
            if holder is not None:
                names[body.Name] = "%s of %s" % (body.Label, holder.Label)
    return names


def _corner(box):
    return ", ".join("%.4g" % (round(v, 6) + 0.0) for v in (box.XMin, box.YMin, box.ZMin))


def summary(doc, tl=None, meshes=True):
    """What bodies there are now. tl: the timeline just read (the design unchanged since).
    meshes: False where the answer has told of its mesh body already (the mesh tools)."""
    from .. import bodies, timeline_ops

    if _TELLING.get("quiet"):
        return ""
    parts, same = [], 0  # (what is told, how many bodies are as they were told last)
    inside = []  # (what moved in a body whose size and place stayed)
    seen = _TELLING["seen"].get(doc.Name) or {}
    now = {}
    try:
        # (not the copies of a pattern, mirror or paste the history marker stands before)
        found = timeline_ops.bodies_at_marker(doc, bodies.solid_bodies(doc), tl)
    except Exception:
        found = []
    own = person_units.unit(doc)
    unit, per = own
    names = _names(found)
    for k, body in enumerate(found):
        progress.look("measuring the bodies", k, len(found))  # (each solid once: half a minute, the first time)
        shape = body.Shape  # (its numbers kept per shape: geometry_facts, wave 8)
        box = geometry_facts.placed_box(shape, _place_of(body))  # (in the design: a hinge's leaf)
        volume = geometry_facts.volume(shape)
        size = (box.XLength, box.YLength, box.ZLength)
        corner = _corner(box)  # (where it stands: its lowest corner)
        if unit == "mm":
            text = "%.6g mm3, %.4g x %.4g x %.4g mm from (%s)" % (volume, *size, corner)
        else:  # (the design's own units, what the person reads and types)
            low = ", ".join(person_units.number(v, own) for v in (box.XMin, box.YMin, box.ZMin))
            size = " x ".join(person_units.number(v, own) for v in size)
            text = "%.6g %s3, %s %s from (%s) %s" % (volume / per**3, unit, size, unit, low, unit)
        tools = change_notes.tools_at(body)
        now[body.Name] = (text, tools)
        was, stood = seen.get(body.Name) or ("", {})
        known = was == text
        if known and tools != stood:
            changed = change_notes.inside_words(doc, stood, tools)
            inside += ["in %s, %s" % (names[body.Name], changed)] if changed else []
        same += known
        if not known or len(found) <= LISTED:
            parts.append("%s: %s" % (names[body.Name], text))
    _TELLING["now"][doc.Name] = now
    if same and same == len(found) == len(seen):  # (a sketch, a plane: the sizes told last still hold)
        # (size and place: a pin turned about its own axis did move, and is told so elsewhere)
        whose = "The body's size and place" if same == 1 else "The %d bodies' sizes and places" % same
        if inside:
            return "Changed: %s. %s%s" % ("; ".join(inside), whose, AS_BEFORE)
        return whose + AS_BEFORE
    if inside:
        parts.append("; ".join(inside))
    if same and len(found) > LISTED:
        parts.append("%d other%s as before" % (same, "" if same == 1 else "s"))
    if parts:
        return "Bodies now: " + "; ".join(parts) + "."
    return (meshes and _meshes_only(doc, own)) or "No solid body yet."


def _meshes_only(doc, own):
    """A design whose bodies are all meshes (a lattice, an opened STL): what there is, "" for none."""
    from .. import mesh

    unit, per = own
    try:
        found, parts = mesh.mesh_bodies(doc), []
        for body in found[:LISTED]:
            box = body.Mesh.BoundBox  # (its own placement built in)
            size = [person_units.number(v, own) for v in (box.XLength, box.YLength, box.ZLength)]
            text = "%s: %s triangles, %s %s" % (
                body.Label,
                format(body.Mesh.CountFacets, ","),
                " x ".join(size),
                unit,
            )
            if body.Mesh.CountFacets < 3e6:  # (a bigger one takes too long for every answer)
                text += ", %.6g %s3" % (mesh.volume(body.Mesh) / per**3, unit)
            parts.append(text)
    except Exception:
        return ""
    if not parts:
        return ""
    if len(found) > LISTED:
        parts.append("%d more" % (len(found) - LISTED))
    return "Mesh bodies now (no solid body): %s." % "; ".join(parts)




# Step tools that never change a solid's shape by themselves (sketches, parameters,
# construction geometry, surfaces, components): no "nothing changed" warning for them.
KEEPS_SHAPES = frozenset(
    (
        "create_sketch",
        "create_curve_sketch",
        "sketch_polygon",
        "sketch_trim",
        "set_parameter",
        "capture_design_history",
        "construct_plane",
        "construct_axis",
        "construct_point",
        "surface",
        "thread",  # (a cosmetic thread changes no geometry)
        "components_from_bodies",
        "copy_component",
        "pattern_components",
        "insert_hardware",
        "surface_modify",  # (surface bodies are no solids: their area and faces change)
        "convert_to_sheet_metal",  # (the solid stays as it is: it becomes sheet metal)
    )
)
NOTHING_CHANGED = (
    " Warning: no solid changed, so this step did nothing to the part. Usual causes: it points "
    "away from the part (a cut goes along its sketch's normal: from a sketch on the top face it "
    "needs flip: true; a hole goes into the part, with flip: true the way an extrude goes), a size that cannot "
    "fit (a wall thicker than the part), or a pick that missed. Undo takes it back."
)


def _timeline(doc):
    """timeline_ops.timeline(doc), or None when it cannot be read (each user then reads it
    again itself, as before)."""
    try:
        from .. import timeline_ops

        return timeline_ops.timeline(doc)
    except Exception:
        return None


def _marker_at_end(doc, tl=None):
    """True unless the timeline's history marker is rolled back (then a new feature goes in
    at the marker and the bodies show it only once the marker is at the end again). tl: the
    timeline just read (the design unchanged since)."""
    try:
        from .. import timeline_ops

        return bool((tl if tl is not None else timeline_ops.timeline(doc)).at_end)
    except Exception:
        return True


class Solid:
    """One body's solid as it was, to tell whether a step changed it. It is measured only once it is held against
    another shape: the bodies a step does not touch keep their shape itself, and in a big design measuring all of them
    before the first change after it was opened took longer than the change."""

    __slots__ = ("shape", "box", "_told")

    def __init__(self, shape):
        box = shape.BoundBox  # (read at once: FreeCAD's box can use the view's mesh, which comes with a recompute)
        self.shape = shape
        self.box = tuple(round(v, 6) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax))
        self._told = {}

    def _number(self, what, measure):
        if what not in self._told:
            self._told[what] = measure(self.shape)
        return self._told[what]

    def volume(self):
        # FreeCAD's plain numbers: the same shape always gives the same ones, which is all
        # this asks. (The exact ones cut a gear into slabs: 2.8 of the 3.1 s that
        # extruding a small key beside it took, 2026-12-21.)
        return self._number("volume", lambda shape: round(geometry_facts.quick(shape, "Volume"), 6))

    def moment(self):
        """Volume times centre of mass, of all its solids together."""
        return self._number("moment", lambda shape: sum((one.CenterOfMass * one.Volume for one in shape.Solids), App.Vector()))

    def _all(self):
        """The rest that tells two apart (a hole moved: all but the marks stay, 2026-12-24)."""
        return self._number(
            "all",
            lambda shape: (
                round(geometry_facts.quick(shape, "Area"), 6),
                geometry_facts.counts(shape)["faces"],
                geometry_facts.marks(shape),
            ),
        )

    def as_big(self, other):
        """The same volume in the same place, and the same box; what cannot be measured is another one. (In place: a bevel
        on an inside corner and one on an outside corner add and take the same. The night's part 125, seed 21.)"""
        try:
            return self.box == other.box and (
                self.shape.isSame(other.shape)
                or self.volume() == other.volume()
                and (self.moment() - other.moment()).Length <= 1e-5 * max(1.0, abs(self.volume()))
            )
        except Exception:
            return False

    def __eq__(self, other):
        if not isinstance(other, Solid):
            return NotImplemented
        try:
            same = self.shape.isSame(other.shape)
            return self.as_big(other) and (same or self._all() == other._all())
        except Exception:
            return False

    __hash__ = None


def shape_signature(doc):
    """What a step can change about the solids: per body its Solid (volume, area, number of faces, box and corners),
    and which bodies there are. Equal before and after a step means the step changed nothing (a cut that missed, a
    shell thicker than the part)."""
    from .. import bodies

    try:
        return {body.Name: Solid(body.Shape) for body in bodies.solid_bodies(doc)}
    except Exception:
        return None


def corners(doc):
    """Per body its corner points: a round part turned about its axis (a lid screwed on by half
    a turn) keeps its volume and its box, and has moved all the same. As they stand in the
    design: a moved component's bodies keep their own coordinates."""
    from .. import bodies

    try:
        out = {}
        for body in bodies.solid_bodies(doc):
            points, place = [v.Point for v in body.Shape.Vertexes], _place_of(body)
            points = points if place is None else [place.multVec(p) for p in points]
            out[body.Name] = {tuple(round(c, 4) for c in p) for p in points}
        return out
    except Exception:
        return None


def _broken(doc, tl=None):
    try:
        from .. import timeline_ops

        if tl is None:
            tl = timeline_ops.timeline(doc)
        # (and a joint that lost its face: a new size left the part where it was, and only
        # check_design said so)
        found = _Broken(
            {
                i.name: i.message
                for i in tl.items
                if i.status == "error"
                or (i.status == "warning" and (_lost_joint(doc, i.name) or _mesh_failed(doc, i.name)))
            }
        )
        found.steps = {i.name for i in tl.items}
        found.warned = {i.name: i.message for i in tl.items if i.status == "warning" and i.name not in found}
        return found
    except Exception:
        return {}


class _Broken(dict):
    """{step: why it fails}, with every step there is and what the others warn of."""

    steps, warned = (), {}


def _lost_joint(doc, name):
    from .. import joints

    obj = doc.getObject(name)
    return joints.is_joint(obj) and joints.lost_reference(obj)


def _mesh_failed(doc, name):
    """A mesh step that cannot be done: its body goes on without it (a lattice whose body got too thin
    is a solid block), and only the timeline's yellow mark said so."""
    from .. import mesh

    obj = doc.getObject(name)
    return mesh.is_step(obj) and bool(mesh.problem(obj))


def breaks(doc, before, tl=None):
    """Whether a step fails that did not before."""
    return any(k not in (before or {}) for k in _broken(doc, tl))


def broke_text(doc, before, tl=None, words="These steps now fail"):
    """ " These steps now fail: ..." for steps that broke with this change. tl: the timeline
    just read (the design unchanged since)."""
    now = _broken(doc, tl)
    new = {k: v for k, v in now.items() if k not in (before or {})}
    warned = ""
    if isinstance(now, _Broken) and isinstance(before, _Broken):
        # (a step made by this very call says so itself; one from before that cuts nothing any more, or
        # whose snap hooks find no wall now, was silent until check_design)
        fresh = ["%s (%s)" % (getattr(doc.getObject(k), "Label", k), v) for k, v in now.warned.items()
                 if k in before.steps and before.warned.get(k) != v]  # fmt: skip
        if fresh:
            warned = " Look at: %s." % "; ".join(w.rstrip(".") for w in fresh)
    if not new:
        return warned
    names = []
    for name, why in new.items():
        obj = doc.getObject(name)
        names.append("%s (%s)" % (obj.Label if obj is not None else name, why))
    return " %s: %s.%s" % (words, "; ".join(names), warned)


# -- JSON helpers -----------------------------------------------------------------------------
def jsonable(value, depth=0):
    """FreeCAD values as JSON: objects by Name, (object, sub) pairs, quantities as numbers,
    vectors as [x, y, z], placements as {base, rotation}."""
    if depth > 8:
        return str(value)
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return round(value, 9) if math.isfinite(value) else str(value)
    if hasattr(value, "Value") and hasattr(value, "Unit"):
        return round(float(value.Value), 9)
    if hasattr(value, "TypeId") and hasattr(value, "Name"):
        try:
            return value.Name
        except Exception:
            return "<deleted>"
    if hasattr(value, "x") and hasattr(value, "y") and hasattr(value, "z"):
        return [round(float(value.x), 9), round(float(value.y), 9), round(float(value.z), 9)]
    if hasattr(value, "Base") and hasattr(value, "Rotation"):
        return {
            "base": jsonable(value.Base),
            "axis": jsonable(value.Rotation.Axis),
            "angle": round(math.degrees(value.Rotation.Angle), 9),
        }
    if isinstance(value, dict):
        return {str(k): jsonable(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        if (
            len(items) == 2
            and hasattr(items[0], "TypeId")
            and isinstance(items[1], (str, list, tuple))
        ):
            subs = items[1] if isinstance(items[1], (list, tuple)) else [items[1]]
            subs = [s for s in subs if s]
            name = jsonable(items[0])
            return name if not subs else ["%s.%s" % (name, s) for s in subs]
        return [jsonable(v, depth + 1) for v in items]
    return str(value)


def json_result(data, text=None, compact=True):
    """A result whose text is the data as JSON (after a sentence when text is given).
    compact: short lists and objects stay on one line (a bounding box, a selector), so a
    long answer costs the AI far fewer tokens and stays easy to read."""
    if compact:
        body = bridge_core.compact_json(data)
    else:
        body = json.dumps(data, indent=1, ensure_ascii=False, default=str)
    return bridge_core.result(body if text is None else text + "\n" + body)
