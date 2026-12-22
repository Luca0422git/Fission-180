# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: a visit to the workspace in the document (no Qt).

While the FORM workspace is open the design holds one hidden object, the draft: the visit's cage and
bodies as text (form_visit). The workspace is open exactly while a draft is there. So every tool is
one undo step like any other command's, Ctrl+Z past Create Form leaves the workspace, Ctrl+Z after
Finish Form comes back into it, and a design saved (or recovered) in the middle of a form opens in
the middle of that form.

  start(doc)            Create Form: an empty draft
  open_step(step)       Edit Feature on a finished form: a draft with its bodies, the timeline
                        rolled to the step, the finished bodies hidden meanwhile
  write(draft, visit)   what a tool made (the caller opens the undo step)
  finish(draft)         every body of the visit becomes a Form step in a body of its own
  cancel(draft)         the design as it was before the visit

The steps themselves are form.py's."""

import json

import FreeCAD as App

from . import bodies, components, log, transactions
from . import form
from . import form_cage as fc
from . import form_visit

NAME = "FormDraft"
KIND = "FormDraft"


class Draft:
    """Saved as "fission180.form_draft.Draft": keep the name."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure(obj)

    @staticmethod
    def ensure(obj):
        for kind, name, doc in (
            ("App::PropertyString", "Visit", "The form bodies being edited"),
            ("App::PropertyString", "Back", "What Finish Form puts back"),
            ("App::PropertyString", "Component", "The component the form is in"),
        ):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Form", doc, 4)
        bodies.mark(obj, KIND)
        bodies.hide_from_timeline(obj)

    def onDocumentRestored(self, obj):
        self.ensure(obj)

    def execute(self, obj):
        return None

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def of(doc):
    """The design's draft, or None."""
    try:
        obj = doc.getObject(NAME) if doc is not None else None
        return obj if obj is not None and bodies.kind(obj) == KIND else None
    except Exception:
        return None


def visit_of(draft):
    return form_visit.Visit.from_text(draft.Visit) if draft.Visit else form_visit.Visit()


def component_of(draft):
    return draft.Document.getObject(draft.Component) if draft.Component else None


def placement(draft):
    """Where the form's own coordinates stand in the design (its component's place)."""
    home = component_of(draft)
    try:
        return home.getGlobalPlacement() if home is not None else App.Placement()
    except Exception:
        return App.Placement()


def write(draft, visit):
    text = visit.to_text()
    if draft.Visit != text:
        draft.Visit = text
    draft.purgeTouched()  # (nothing in the design is worked out from it)


def _new(doc, component):
    draft = doc.addObject("App::FeaturePython", NAME)
    Draft(draft)
    draft.Label = "Form"
    draft.Component = component.Name if component is not None else ""
    return draft


def start(doc):
    if of(doc) is not None:
        raise fc.FormError("A form is open already: finish it first.")
    with transactions.undo_step(doc, "Create Form"):
        draft = _new(doc, components.active_component(doc))
        draft.Back = json.dumps({})
        draft.purgeTouched()
    return draft


def open_step(step):
    """Edit Feature: all bodies of the visit that made `step`."""
    from . import edit_rollback

    doc = step.Document
    if of(doc) is not None:
        raise fc.FormError("A form is open already: finish it first.")
    members = form.together(step)
    found = [bodies.body_of(m) for m in members]
    parts = [(b.Label, m.Name, form.cage_of(m)) for m, b in zip(members, found)]
    with transactions.undo_step(doc, "Edit Form"):
        draft = _new(doc, bodies.body_of(step).getParentGeoFeatureGroup())
        back = {"marker": None, "shown": [b.Name for b in found if bodies.is_shown(b)],
                "opened": [m.Name for m in members]}  # fmt: skip
        rolled = edit_rollback.roll_to(members[-1])
        if rolled is not None:
            back["marker"] = rolled[0]
        for body in found:
            bodies.set_shown(body, False)
        visit = form_visit.Visit.of(parts)
        for body in visit.bodies:
            body.shown = bodies.body_of(doc.getObject(body.step)).Name in back["shown"]
        draft.Back = json.dumps(back)
        write(draft, visit)
    return draft


def _put_back(draft):
    from . import timeline_core
    from . import timeline_ops as ops

    doc = draft.Document
    back = json.loads(draft.Back or "{}")
    for name in back.get("shown", ()):
        body = doc.getObject(name)
        if body is not None:
            bodies.set_shown(body, True)
    return back.get("marker"), ops, timeline_core


def _roll(doc, marker, ops, core):
    if marker:
        count, note = marker
        ops.set_marker_untracked(doc, core.tips_for_count(ops.timeline(doc, deps=False), count), note)


def finish(draft):
    """Finish Form, one undo step. Returns the steps ([]: the form was empty: nothing is made)."""
    doc, visit = draft.Document, visit_of(draft)
    home = component_of(draft)
    parts = visit.parts()
    with transactions.undo_step(doc, "Finish Form"):
        opened = json.loads(draft.Back or "{}").get("opened", [])
        kept = {b.step for b in visit.bodies}
        gone = [doc.getObject(n) for n in opened if n not in kept]
        made = form.make(
            doc, [(b.name, doc.getObject(b.step) if b.step else None, cage) for b, cage in parts],
            home, [g for g in gone if g is not None])  # fmt: skip
        hidden = [bodies.body_of(s) for s, (b, _c) in zip(made, parts) if not b.shown]
        marker, ops, core = _put_back(draft)
        for step in made:
            bodies.set_shown(bodies.body_of(step), bodies.body_of(step) not in hidden)
        doc.removeObject(draft.Name)
        doc.recompute()
        _roll(doc, marker, ops, core)
    log("Form finished: %d bod%s" % (len(made), "y" if len(made) == 1 else "ies"))
    return made


def cancel(draft):
    """The design as it was before the visit (one undo step: Ctrl+Z brings the visit back)."""
    doc = draft.Document
    with transactions.undo_step(doc, "Cancel Form"):
        marker, ops, core = _put_back(draft)
        doc.removeObject(draft.Name)
        _roll(doc, marker, ops, core)
    log("Form cancelled")


def _unlisted(draft):
    """The bodies of the form's component that hold no body yet (only sketches, or nothing): the
    browser does not list them, so their numbers are free for a form body."""
    found = components.bodies_in(draft.Document, component_of(draft))
    return [b for b in found if bodies.is_empty(b)], [b for b in found if not bodies.is_empty(b)]


def _free_names(draft, names):
    """A finished body takes the name it had in the form: a body that is not listed gives way."""
    empty, others = _unlisted(draft)
    taken = {b.Label for b in others} | set(names)
    for body in empty:
        if body.Label in names:
            body.Label = components.core.body_label(sorted(taken))
        taken.add(body.Label)


def next_name(draft):
    """A function giving the next free body name (Body1, Body2... as the component counts them)."""
    spare = form.spare_body(draft.Document, component_of(draft))
    first = spare.Label if spare is not None else components.body_label_in(
        draft.Document, component_of(draft))  # fmt: skip
    word = first.rstrip("0123456789") or "Body"
    start_at = int(first[len(word):] or 1)

    def name(taken):
        return components.core.body_label(sorted({b.Label for b in others} | set(taken)))

    return name
