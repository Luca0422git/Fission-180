# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: the timeline's step (no Qt). One visit to the FORM workspace makes one or more bodies; each
holds a step like the Mesh Base Feature's, first in a PartDesign body: the cage as text (`Cage`), from
which the smooth body is worked out again whenever it is asked for. So it survives save and open, undo,
copies and configurations as every step does. The steps of one visit are ONE entry of the timeline:
the first is the lead, the others follow it (`Source`, as a Shell over several bodies does it).

What the workspace (form_draft) and the AI connector call:

  make(doc, [(body's name, its step or None, cage), ...], component, gone) -> [step, ...]
        writes the bodies of one visit: a step that is there gets the new cage, the others a new body
        each; the steps in `gone` go with their bodies
  together(step)   all steps of the visit that made `step`, the timeline's first
  cage_of(step)    its Cage
  is_form(obj)

The solid's faces, edges and corners are named after the cage's faces and points under them
(`_named`), not counted: a sketch, a fillet or a hole that holds on to one keeps it when the cage's
points move, also when a face becomes flat or stops being so and the count changes."""

import FreeCAD as App

from . import bodies, components, warn
from . import form_brep, form_check, modify_bodies
from . import form_cage as fc
from .i18n import known_text, tr

TYPE = "PartDesign::FeaturePython"
KIND = "Form"  # its Fission180Type
WARNING = "Fission180Warning"  # the timeline shows it in yellow (timeline_ops.WARNING)


class FormStep:
    """Saved in files as "fission180.form.FormStep": keep the name and its properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj)

    @staticmethod
    def ensure_properties(obj):
        # no-tr: begin
        for kind, name, doc in (
            ("App::PropertyString", "Cage", "The cage of points the body follows"),
            ("App::PropertyLinkGlobal", "Source", "The first body's step of the same form"),
        ):
            # no-tr: end
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "Form", doc, 4)
        bodies.mark(obj, KIND)

    def onDocumentRestored(self, obj):
        try:
            self.ensure_properties(obj)
        except Exception as exc:
            warn("form %s: %s" % (obj.Label, exc))

    def execute(self, obj):
        if getattr(obj, "Suppressed", False):
            return
        try:
            obj.Shape, text = _of_the_cage(obj.Cage)
        except Exception:
            bodies.pass_through(obj)
            raise
        _note(obj, text)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


_LAST = {}  # a cage's text -> (its shape, what is wrong with it): the last few


def _of_the_cage(text):
    """The same shape again for a cage as it was (the step gets another material, a pull is taken back): what stands on it sees that
    nothing changed, and a cut to the original takes seconds."""
    if text not in _LAST:
        made, note = shaped(fc.Cage.from_text(text))
        _LAST[text] = _named(made), note
    _LAST[text] = found = _LAST.pop(text)  # (the last one used goes last)
    while len(_LAST) > 6:
        _LAST.pop(next(iter(_LAST)))
    return found


def shaped(cage):
    """(the cage's form_brep.Made, what a person should know about it or ""). A form that crosses itself is
    never made a solid, which would be a broken one: its faces are there for all to see."""
    made = form_brep.build(cage)
    text = _wrong(cage, made.shape)
    if text and made.shape.Solids:
        made = form_brep.build(cage, solid=False)
    return made, text


def _wrong(cage, shape):
    """What a person should know about a body that was made all the same."""
    try:
        text = form_check.note(cage)
        if not text and not shape.isValid():
            text = (tr("The form is folded somewhere, so it is no solid but a surface body. Edit the form "
                    "and smooth the place out."))  # fmt: skip
        return text
    except Exception as exc:
        warn("form not checked: %s" % exc)
        return ""


def _note(obj, text):
    if not text and WARNING not in obj.PropertiesList:
        return
    if WARNING not in obj.PropertiesList:
        obj.addProperty("App::PropertyString", WARNING, "Base", "Why the timeline shows a warning", 4)
    if getattr(obj, WARNING) != text:
        setattr(obj, WARNING, text)


def _named(made):
    """The shape with names of its own for its faces, edges and corners."""
    shape = made.shape
    try:
        shape.ElementMap = made.names
    except Exception as exc:  # (without names the steps after it go by number, as FreeCAD's do)
        warn("the form's faces have no names: %s" % exc)
    return shape


# -- finding ---------------------------------------------------------------------------------------
def is_form(obj):
    return bodies.kind(obj) == KIND


def cage_of(step):
    return fc.Cage.from_text(step.Cage)


def lead_of(step):
    lead = getattr(step, "Source", None)
    return lead if lead is not None and bodies.alive(lead) else step


def together(step):
    """All steps of the visit that made `step`, the one the timeline shows first."""
    lead = lead_of(step)
    return [lead] + [o for o in modify_bodies.followers_of(lead) if is_form(o)]


def problem(step):
    """What the timeline says about the step ('': nothing)."""
    return known_text(getattr(step, WARNING, "")) if step is not None else ""


# -- making ----------------------------------------------------------------------------------------
def make(doc, parts, component=None, gone=()):
    """The bodies of one visit (see above). Not recomputed; the caller opens the undo step."""
    for step in gone:
        _take_out(step)
    made = []
    for name, step, cage in parts:
        if step is None:
            step = _new_step(doc, component, name)
        text = cage.to_text()
        if step.Cage != text:
            step.Cage = text
        made.append(step)
    # (the lead can have gone, or an earlier body be the first now)
    lead = made[0] if made else None
    for step in made:
        _follow(step, None if step is lead else lead)
    return made


def spare_body(doc, component):
    """The component's body with nothing solid in it yet (a new design's first one, or one that only
    holds sketches): a new form goes into it, as an Extrude would, or None."""
    return next((b for b in components.bodies_in(doc, component) if bodies.is_empty(b)), None)


def _new_step(doc, component, name):
    body = spare_body(doc, component)
    if body is None:
        body = components.new_body_in(doc, component, name)
    elif body.Label != name:
        body.Label = name
    step = bodies.insert_after_tip(body, TYPE, "Form")
    FormStep(step)
    if App.GuiUp:
        try:
            from .bodies_gui import StepViewProvider

            StepViewProvider(step.ViewObject)
        except Exception as exc:
            warn("form view: %s" % exc)
    return step


def _follow(step, lead):
    role = modify_bodies.ROLE if lead is not None else ""
    if step.Source is not lead:
        step.Source = lead
    if role or modify_bodies.ROLE_PROP in step.PropertiesList:
        bodies.add_prop(step, "App::PropertyString", modify_bodies.ROLE_PROP, "Fission180")
        if getattr(step, modify_bodies.ROLE_PROP) != role:
            setattr(step, modify_bodies.ROLE_PROP, role)


def _take_out(step):
    """The step goes, and its body unless something else stands in it."""
    others = [o for o in together(step) if o is not step]
    for other in others:  # (else they would go with it, as a deleted step's followers do)
        _follow(other, None)
    for other in others[1:]:
        _follow(other, others[0])
    body = bodies.body_of(step)
    bodies.remove_step(step)
    if body is not None and bodies.alive(body) and not body.Group:
        bodies.remove_body(body)
