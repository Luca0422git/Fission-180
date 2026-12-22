# SPDX-License-Identifier: LGPL-2.1-or-later
"""Form: a STAND-IN for form.py and form_brep.py (helper A, form/solid) until they are there: the
surface's small faces sewn into a solid, flat face by flat face. To be deleted then.

What the workspace asks of the module that makes the steps (form_draft.steps):
  make(doc, [(body's name, the step it had or None, cage), ...], component, gone) -> [step, ...]
        writes the bodies of one visit: a step that is there gets the new cage, the others a new body
        each; the steps in `gone` go with their bodies. One entry in the timeline for all of them.
  together(step)   all steps of the visit that made `step`, the timeline's first
  cage_of(step)    its Cage
  is_form(obj)"""

import Part
import FreeCAD as App

from . import bodies, components
from . import form_cage as fc
from . import form_subdiv

TYPE = "PartDesign::FeaturePython"
KIND = "Form"


def shape(cage):
    fine = form_subdiv.Refined(cage, 1)
    points = [App.Vector(*p) for p in fine.points]
    faces = []
    for a, b, c, d in fine.quads:
        for three in ((a, b, c), (a, c, d)):
            wire = Part.makePolygon([points[i] for i in three] + [points[three[0]]])
            faces.append(Part.Face(wire))
    shell = Part.Shell(faces)
    if not cage.is_closed():
        return shell
    solid = Part.Solid(shell)
    if solid.Volume < 0:
        solid.reverse()
    return solid


class FormStep:
    def __init__(self, obj):
        obj.Proxy = self
        if "Cage" not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", "Cage", "Form", "The cage of the form", 4)
            obj.addProperty("App::PropertyLinkGlobal", "Source", "Form", "The visit's first step", 4)
        bodies.mark(obj, KIND)

    def execute(self, obj):
        obj.Shape = shape(fc.Cage.from_text(obj.Cage))

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def is_form(obj):
    return bodies.kind(obj) == KIND


def cage_of(step):
    return fc.Cage.from_text(step.Cage)


def together(step):
    lead = step.Source or step
    return [lead] + [o for o in step.Document.Objects if is_form(o) and o.Source is lead]


def _role(step, lead):
    step.Source = lead
    bodies.add_prop(step, "App::PropertyString", "Fission180Role", "Base")
    step.Fission180Role = "ExtrudeFollower" if lead is not None else ""


def make(doc, parts, component, gone=()):
    for step in gone:
        for other in together(step):
            _role(other, None)
        body = bodies.body_of(step)
        bodies.remove_step(step)
        if body is not None and not bodies.has_solid(body):
            bodies.remove_body(body)
    made = []
    for name, step, cage in parts:
        if step is None:
            body = components.new_body_in(doc, component, name)
            step = bodies.insert_after_tip(body, TYPE, "Form")
            FormStep(step)
            if App.GuiUp:
                from .bodies_gui import StepViewProvider

                StepViewProvider(step.ViewObject)
        text = cage.to_text()
        if step.Cage != text:
            step.Cage = text
        made.append(step)
    for step in made:
        _role(step, made[0] if step is not made[0] else None)
    return made
