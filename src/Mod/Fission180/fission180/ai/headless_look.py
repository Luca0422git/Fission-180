# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a design made without a window looks like when it is opened in one.

In the window a sketch goes out of view as soon as a step uses it (Fusion's way); that is done by the dialogs and by
FreeCAD's view providers, and without a window nothing does it: every sketch lay over the finished part when the design
was opened (2026-12-24). So the sketches made in this session that a step uses are hidden when the design is saved, and
the shapes that a body made here begins with (a copy, an imported solid: the body itself draws them, and once it was cut
the whole shape lay over it). What was there before is left as the person has it. The hidden copies that the pictures and
the files of configurations are made in are no saving: the design stays as it is."""

import FreeCAD as App

CONTAINERS = ("PartDesign::Body", "App::Part", "Assembly::AssemblyObject", "App::DocumentObjectGroup")
_state = {"observer": None}


def used(sketch):
    """True when a step of the design is made from the sketch."""
    return any(o.TypeId not in CONTAINERS for o in sketch.InList)


class _Watch:
    def __init__(self):
        self.made = {}  # document name -> names of the sketches and bodies made here

    def slotCreatedObject(self, obj):
        try:
            if obj.isDerivedFrom("Sketcher::SketchObject") or obj.isDerivedFrom("PartDesign::Body"):
                self.made.setdefault(obj.Document.Name, set()).add(obj.Name)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            self.made.pop(doc.Name, None)
        except Exception:
            pass

    def slotStartSaveDocument(self, doc, filename):
        try:
            from .. import bodies, derive_core

            if derive_core.is_copy(filename):
                return
            for name in sorted(self.made.get(doc.Name, ())):
                obj = doc.getObject(name)
                if obj is None:
                    continue
                if obj.TypeId == "PartDesign::Body":
                    if obj.BaseFeature is not None:
                        bodies.set_shown(obj.BaseFeature, False)
                elif used(obj):
                    bodies.set_shown(obj, False)
            self.made.pop(doc.Name, None)  # (from now on they are as the person has them)
        except Exception as exc:
            from .. import warn

            warn("headless: what the steps used was not hidden: %s" % exc)


def install():
    if _state["observer"] is None and not App.GuiUp:
        _state["observer"] = _Watch()
        App.addDocumentObserver(_state["observer"])
