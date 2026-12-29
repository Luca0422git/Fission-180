# SPDX-License-Identifier: LGPL-2.1-or-later
"""A STEP file that is opened or inserted is computed once (its bodies' steps got their mark afterwards, and all of them
were computed again), and reading it can be stopped, in real FreeCAD without a window: run by
Fission180Tests/unit/test_step_in_once_freecad.py. Prints "step in ok|BAD <what>", last "step in done <n> checks, <m> bad"."""

import os
import tempfile

import FreeCAD as App
import Part

from fission180 import bodies, components, exchange, export, insert, instances, step_import
from fission180 import exchange_core as core

V = App.Vector
_count, _bad = [0], [0]


def ok(what, good, more=""):
    _count[0] += 1
    _bad[0] += not good
    print("step in %s %s%s" % ("ok" if good else "BAD", what, "" if good else ": %s" % (more,)), flush=True)


def write(path):
    """A design of two components, one of them twice, with three bodies in all."""
    doc = App.newDocument("Out")
    try:
        for n, shapes in enumerate(([Part.makeBox(10, 20, 30)], [Part.makeCylinder(5, 10), Part.makeBox(4, 4, 4, V(20, 0, 0))])):
            part = components.new_component(doc, "Part%d" % n)
            for shape in shapes:
                body = components.new_body_in(doc, part)
                base = body.newObject("PartDesign::Feature", "Base")
                base.Shape = shape
                body.Tip = base
            part.Placement = App.Placement(V(50 * n, 0, 0), App.Rotation(V(0, 0, 1), 30 * n))
        instances.make_instance(part, placement=App.Placement(V(0, 90, 0), App.Rotation()))
        doc.recompute()
        exchange.export_cad(doc, "step", path)
    finally:
        App.closeDocument(doc.Name)


class _Computed:
    def __init__(self):
        self.names = []

    def slotRecomputedObject(self, obj):
        if not obj.Document.Temporary:
            self.names.append(obj.Name)


def once(path, mode):
    doc = App.newDocument("In")
    watch = _Computed()
    App.addDocumentObserver(watch)
    try:
        if mode == core.OPEN:
            made = step_import.import_file(doc, path, mode)
        else:  # (as Insert STEP does it for several files)
            made = step_import.import_file(doc, path, mode, tree=step_import.read(path), finish=False)
            doc.recompute()
            step_import.finish_made(made)
        doc.recompute()
    finally:
        App.removeDocumentObserver(watch)
    steps = [body.Tip for body in made.bodies]
    ok("%s: the bodies and the copy are there" % mode, len(made.bodies) == 3 and len(made.instances) == 1, (len(made.bodies), len(made.instances)))
    ok("%s: right" % mode, abs(sum(b.Shape.Volume for b in made.bodies) - 6000 - 250 * 3.14159265 - 64) < 0.01)
    ok("%s: their steps are Insert STEP steps of that file" % mode,
       all(bodies.kind(s) == insert.TYPE_STEP and getattr(s, step_import.SOURCE) == path for s in steps))
    ok("%s: each computed once" % mode, all(watch.names.count(s.Name) == 1 for s in steps), watch.names)
    waits = [o.Name for o in doc.Objects if "Touched" in o.State]
    ok("%s: nothing waits to be computed" % mode, not waits, waits)
    App.closeDocument(doc.Name)


class _Window:
    """A progress window whose Cancel is pressed at look `at`."""

    def __init__(self, at):
        self.at, self.said, self.closed = at, [], 0

    def tell(self, text):
        self.said.append(text)

    def set(self, part):
        pass

    def pump(self):
        pass

    def cancelled(self):
        return len(self.said) >= self.at

    def close(self):
        self.closed += 1


def stopped(path):
    pause, export.PUMP_S = export.PUMP_S, 0.0
    try:
        for at, where in ((1, "before it is read"), (2, "while the parts are made")):
            doc = App.newDocument("Stop")
            window = _Window(at)
            with export.Steps("Opening", core.Stopped("stopped")) as outer:
                outer.window = window
                try:
                    step_import.import_file(doc, path, core.OPEN)
                    ok("Cancel %s stops it" % where, False, window.said)
                except core.Stopped:
                    ok("Cancel %s stops it" % where, len(window.said) == at, window.said)
            left = [d.Name for d in App.listDocuments().values() if d.Temporary]
            ok("no throw-away document is left", not left and App.ActiveDocument.Name == doc.Name, left)
            App.closeDocument(doc.Name)
        with export.Steps("Exporting") as outer:
            outer.window = _Window(1)
            try:
                export.Steps.step("x")
                ok("an export says it in its own words", False)
            except export.ExportError as exc:
                ok("an export says it in its own words", "export" in str(exc), exc)
    finally:
        export.PUMP_S = pause


def main():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "Parts.step")
        for what in (lambda: write(path), lambda: once(path, core.OPEN), lambda: once(path, core.INSERT), lambda: stopped(path)):
            try:
                what()
            except Exception:
                import traceback

                ok("ran", False, traceback.format_exc())
    print("step in done %d checks, %d bad" % (_count[0], _bad[0]), flush=True)
