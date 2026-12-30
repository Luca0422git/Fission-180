# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design's triangles are made once for all that asks for them (export.Meshes), and a long export can be stopped
(export.Steps), in real FreeCAD without a window: run by Fission180Tests/unit/test_export_once_freecad.py. Prints
"once ok|BAD <what>", last "once done <n> checks, <m> bad". Work is counted, not timed."""

import os
import tempfile

import FreeCAD as App
import Part

from fission180 import export

V = App.Vector
_count, _bad = [0], [0]


def ok(what, good, more=""):
    _count[0] += 1
    _bad[0] += not good
    print("once %s %s%s" % ("ok" if good else "BAD", what, "" if good else ": %s" % (more,)), flush=True)


def _knob(radius):
    round_one = Part.makeCylinder(radius, 10)
    return round_one.makeFillet(1, round_one.Edges[:1])


def _bodies(doc):
    arm = doc.addObject("App::Part", "Arm")
    arm.Placement = App.Placement(V(50, 0, 0), App.Rotation(V(0, 0, 1), 30))
    made = []
    for i in range(5):
        body = doc.addObject("PartDesign::Body", "Knob%d" % i)
        if i % 2:
            arm.addObject(body)
        step = body.newObject("PartDesign::Feature", "Base")
        step.Shape = _knob(4 + i)
        body.Tip = step
        body.Placement = App.Placement(V(0, 30 * i, 0), App.Rotation())
        made.append(body)
    doc.recompute()
    return arm, made


def _counted():
    calls, work = [], export.mesh_of

    def once_more(*args, **kwargs):
        calls.append(1)
        return work(*args, **kwargs)

    export.mesh_of = once_more
    return calls, work


def _files(folder):
    """{ending: bytes} of what was written (a 3MF is a zip with the time in it: its size)."""
    found = {}
    for name in sorted(os.listdir(folder)):
        with open(os.path.join(folder, name), "rb") as handle:
            data = handle.read()
        found[os.path.splitext(name)[1]] = len(data) if name.endswith(".3mf") else data
    return found


def check(doc, folder):
    arm, made = _bodies(doc)
    calls, work = _counted()
    try:
        total = export.body_triangles(made, "Medium", None, None)
        ok("nobody holds them: made for each question", len(calls) == 5, len(calls))
        alone = {}
        for fmt, end in (("STL (Binary)", "stl"), ("3MF", "3mf"), ("OBJ", "obj")):
            path = os.path.join(folder, "alone." + end)
            export.export_mesh_files(doc, made, fmt, path)
        alone = _files(folder)
        for name in os.listdir(folder):
            os.unlink(os.path.join(folder, name))

        del calls[:]
        with export.held_meshes():
            again = export.body_triangles(made, "Medium", None, None)
            ok("held: the same number", again == total and total > 0, (again, total))
            ok("held: each body once", len(calls) == 5, len(calls))
            for fmt, end in (("STL (Binary)", "stl"), ("3MF", "3mf"), ("OBJ", "obj")):
                export.export_mesh_files(doc, made, fmt, os.path.join(folder, "alone." + end))
            first = len(calls)
            ok("the files are made of the triangles that were counted", first <= 10, first)
            ok("and hold the same", _files(folder) == alone, {k: len(v) if isinstance(v, bytes) else v for k, v in alone.items()})
            export.body_triangles(made, "High", None, None)
            ok("another refinement is made anew", len(calls) == first + 5, len(calls) - first)
            first = len(calls)
            before = export.body_mesh(made[1]).BoundBox.Center
            arm.Placement = App.Placement(V(80, 0, 0), arm.Placement.Rotation)
            ok("a component that was moved: at its new place",
               (export.body_mesh(made[1]).BoundBox.Center - before - V(30, 0, 0)).Length < 1e-3)  # fmt: skip
            export.body_mesh(made[0])
            ok("and the others are still there", len(calls) == first + 1, len(calls) - first)
            made[0].Tip.Shape = Part.makeBox(3, 3, 3)
            doc.recompute()
            ok("another shape: its own triangles", export.body_mesh(made[0]).CountFacets == 12)
        ok("nothing is kept afterwards", not export.MESHES._made and not export.MESHES.holders)

        del calls[:]
        for name in os.listdir(folder):
            os.unlink(os.path.join(folder, name))
        written = export.export_everything(doc, folder, made)
        ok("Export Everything: written", {"step", "stl", "3mf", "obj", "readme"} <= set(written), written)
        ok("and each body made once (twice with its faces apart)", len(calls) <= 10, len(calls))
    finally:
        export.mesh_of = work


class _Window:
    """A progress window whose Cancel is pressed at the third look."""

    def __init__(self):
        self.said, self.closed = [], 0

    def tell(self, text):
        self.said.append(text)

    def set(self, part):
        self.part = part

    def pump(self):
        pass

    def cancelled(self):
        return len(self.said) >= 3

    def close(self):
        self.closed += 1


def stopped(doc, folder):
    export.PUMP_S = 0.0  # (every look counts here)
    _arm, made = _bodies(doc)
    calls, work = _counted()
    window = _Window()
    path = os.path.join(folder, "stopped.stl")
    try:
        with export.Steps("Exporting") as outer:
            outer.window = window
            try:
                export.export_mesh_files(doc, made, "STL (Binary)", path)
                ok("Cancel stops it", False)
            except export.ExportError as exc:
                ok("Cancel stops it", "stopped" in str(exc), exc)
        ok("at once: two bodies were made", len(calls) == 2, len(calls))
        ok("nothing was written", not os.listdir(folder), os.listdir(folder))
        ok("it says which body", made[1].Label in window.said[1], window.said)
        ok("the window is closed once", window.closed == 1 and not export.Steps._open, window.closed)
        export.export_mesh_files(doc, made, "STL (Binary)", path)
        ok("the next export goes through", os.path.getsize(path) > 0)
    finally:
        export.mesh_of = work


def stopped_step(doc, folder):
    from fission180 import exchange

    _arm, made = _bodies(doc)
    window = _Window()
    path = os.path.join(folder, "stopped.step")
    open_before = set(App.listDocuments())
    with export.Steps("Exporting") as outer:
        outer.window = window
        try:
            exchange.export_cad(doc, "step", path, "bodies", chosen=made)
            ok("STEP: Cancel stops it", False)
        except export.ExportError as exc:
            ok("STEP: Cancel stops it", "stopped" in str(exc), exc)
    ok("STEP: it says which body", made[1].Label in window.said[1], window.said)
    ok("STEP: nothing was written", not os.listdir(folder), os.listdir(folder))
    ok("STEP: its throw-away document is closed", set(App.listDocuments()) == open_before, App.listDocuments())
    ok("STEP: the design is the active one", App.ActiveDocument is not None and App.ActiveDocument.Name == doc.Name)
    exchange.export_cad(doc, "step", path, "bodies", chosen=made)
    ok("STEP: the next export goes through", os.path.getsize(path) > 0)


def gaps(doc, folder):
    """A gap the mesher leaves in a solid's triangles is said after the export, with the body and the place."""
    from fission180 import export_report, whole_mesh
    from Fission180Tests.headless import whole_mesh_check

    arm = doc.addObject("App::Part", "Arm")
    arm.Placement = App.Placement(V(50, 0, 0), App.Rotation(V(0, 0, 1), 180))
    corner, touching = arm.newObject("PartDesign::Body", "Corner"), doc.addObject("PartDesign::Body", "Touching")
    corner.newObject("PartDesign::Feature", "Base").Shape = whole_mesh_check.cut_corner()
    two = Part.makeBox(5, 5, 5).fuse(Part.makeBox(5, 5, 5, V(5, 5, 0)))  # (they touch along an edge: nothing is missing)
    touching.newObject("PartDesign::Feature", "Base").Shape = two
    for body in (corner, touching):
        body.Tip = body.Group[-1]
    doc.recompute()
    path, asked = os.path.join(folder, "gap.stl"), {"level": "Custom", "surface": 0.127, "normal": 30}

    def said(chosen, **options):
        export.export_mesh_files(doc, chosen, "STL (Binary)", path, **options)
        return [e["text"] for e in export_report.losses(doc, chosen, "STL (Binary)", "print", **options) if e["key"] == "gaps"]

    tries, whole_mesh.GAP = whole_mesh.GAP, ()  # (else a finer mesh closes this one)
    try:
        text = said([corner, touching], **asked)
        ok("gaps: the body is named", len(text) == 1 and "closed surface of Corner: a small gap" in text[0], text)
        ok("gaps: the place, as it stands in the design", "near its front" in text[0], (text, export.GAPS))
        ok("gaps: the file is there all the same", os.path.getsize(path) > 1000)
    finally:
        whole_mesh.GAP = tries
    ok("gaps: closed at the next export: nothing said", said([corner, touching], **asked) == [], export.GAPS)
    whole = said([touching], level="Medium")
    ok("gaps: two blocks that touch along an edge miss nothing", whole == [] and not export.GAPS and not export.body_mesh(touching).isSolid(), whole)


def main():
    for part in (check, stopped, stopped_step, gaps):
        doc = App.newDocument("Once")
        try:
            with tempfile.TemporaryDirectory() as folder:
                part(doc, folder)
        except Exception:
            import traceback

            ok(part.__name__, False, traceback.format_exc())
        App.closeDocument(doc.Name)
    print("once done %d checks, %d bad" % (_count[0], _bad[0]), flush=True)
