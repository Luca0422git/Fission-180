# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a design made without a window looks like when it is opened in one.

In the window a sketch goes out of view as soon as a step uses it (Fusion's way); that is done by the dialogs and by
FreeCAD's view providers, and without a window nothing does it: every sketch lay over the finished part when the design
was opened (2026-12-24). So the sketches made in this session that a step uses are hidden when the design is saved, and
the shapes that a body made here begins with (a copy, an imported solid: the body itself draws them, and once it was cut
the whole shape lay over it). What was there before is left as the person has it.

A copy of the design (doc.saveCopy: what a render, a check of the configurations or My Library reads) looks the same,
but the design itself is as it was once the copy is written: rendering hid its sketches (2026-12-25)."""

import os

import FreeCAD as App

CONTAINERS = ("PartDesign::Body", "App::Part", "Assembly::AssemblyObject", "App::DocumentObjectGroup")
_state = {"observer": None}


def used(sketch):
    """True when a step of the design is made from the sketch."""
    return any(o.TypeId not in CONTAINERS for o in sketch.InList)


def _is_the_design(doc, filename):
    """FreeCAD writes the design's own file (or the stage of it, design_save.py), not a copy."""
    from .. import design_save

    same = lambda path: os.path.normcase(os.path.abspath(path))  # noqa: E731
    return bool(doc.FileName and filename) and same(design_save.final_path(filename)) == same(doc.FileName)


class _Watch:
    def __init__(self):
        self.made = {}  # document name -> names of the sketches and bodies made here
        self.back = {}  # document name -> what is hidden only while a copy of it is written

    def slotCreatedObject(self, obj):
        try:
            if obj.isDerivedFrom("Sketcher::SketchObject") or obj.isDerivedFrom("PartDesign::Body"):
                self.made.setdefault(obj.Document.Name, set()).add(obj.Name)
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            self.made.pop(doc.Name, None)
            self.back.pop(doc.Name, None)
        except Exception:
            pass

    def _show_again(self, doc):
        from .. import bodies

        for name in self.back.pop(doc.Name, ()):
            obj = doc.getObject(name)
            if obj is not None:
                bodies.set_shown(obj, True)

    def slotFinishSaveDocument(self, doc, _filename):
        try:
            self._show_again(doc)
        except Exception as exc:
            from .. import warn

            warn("headless: what a copy of the design hid was not shown again: %s" % exc)

    def slotStartSaveDocument(self, doc, filename):
        try:
            from .. import bodies, derive_core

            if derive_core.is_copy(filename):  # (one to work in, never seen)
                return
            self._show_again(doc)  # (of a copy that could not be written)
            hide = []
            for name in sorted(self.made.get(doc.Name, ())):
                obj = doc.getObject(name)
                if obj is None:
                    continue
                if obj.TypeId == "PartDesign::Body":
                    if obj.BaseFeature is not None:
                        hide.append(obj.BaseFeature)
                elif used(obj):
                    hide.append(obj)
            if _is_the_design(doc, filename):
                self.made.pop(doc.Name, None)  # (from now on they are as the person has them)
            else:
                self.back[doc.Name] = [obj.Name for obj in hide if obj.Visibility]
            for obj in hide:
                bodies.set_shown(obj, False)
        except Exception as exc:
            from .. import warn

            warn("headless: what the steps used was not hidden: %s" % exc)


def install():
    if _state["observer"] is None and not App.GuiUp:
        _state["observer"] = _Watch()
        App.addDocumentObserver(_state["observer"])
