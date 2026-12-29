# SPDX-License-Identifier: LGPL-2.1-or-later
"""What follows a change waits for its turn (fission180/turns.py): a save, each export and a command of the AI find it
done; nothing of it gets into the undo step of whoever asks; a design that is closed takes its own with it.

    freecadcmd -c "from Fission180Tests.headless import turns_check; turns_check.main()"
"""

import os
import shutil
import tempfile
import traceback

import FreeCAD as App
import Part

_count = [0]


def _say(ok, what, detail=""):
    _count[0] += 1
    print("\nturns check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _design():
    doc = App.newDocument("Turns")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 10
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 5.0))
    doc.recompute()
    return doc, body, sketch


def _ways_out(doc, body, sketch, folder):
    """{what: how a design, or a part of it, gets into a file}. (What cannot be written here is asked all the same: what
    waits is done before it is looked at.)"""
    from fission180 import design_save, electronics_files, exchange, export, flatpattern, versions_ui

    def to(name):
        return os.path.join(folder, name)

    found = {
        "save": lambda: design_save.save(doc, to("saved.FCStd")).done(),
        "save a copy": lambda: design_save.save_copy(doc, to("copy.FCStd")),
        "a design file": lambda: exchange.export_design(doc, to("design.FCStd")),
        "a sketch as DXF": lambda: exchange.export_dxf((sketch, ""), to("sketch.dxf")),
        "STEP of bodies": lambda: export.export_step([body], to("bodies.step")),
        "a flat pattern as STEP": lambda: flatpattern.export_step(None, to("flat.step")),
        "a flat pattern as DXF": lambda: flatpattern.export_dxf(None, to("flat.dxf")),
        "KiCad": lambda: electronics_files.export_kicad(None, folder, lambda *_args: False),
        "a version": lambda: versions_ui._write_design(None),
    }
    for kind in ("step", "iges", "sat"):
        found[kind] = lambda kind=kind: exchange.export_cad(doc, kind, to("cad." + kind))
    for kind in ("3MF", "STL (Binary)", "OBJ", "USDZ"):
        found[kind] = lambda kind=kind: export.export_mesh_files(doc, [body], kind, to("mesh"))
    return found


def _before_each_way_out():
    from fission180 import turns
    from fission180.ai import executor

    doc, body, sketch = _design()
    folder = tempfile.mkdtemp()
    ran = []
    written = {"save", "save a copy", "a design file", "STEP of bodies", "step", "3MF", "STL (Binary)"}
    try:
        for what, way in _ways_out(doc, body, sketch, folder).items():
            turns.finish()
            ran.clear()
            before = set(os.listdir(folder))
            turns.soon(lambda: ran.append(sorted(set(os.listdir(folder)) - before)), doc=doc.Name)
            problem = ""
            try:
                way()
            except Exception as exc:
                problem = "%s: %s" % (type(exc).__name__, exc)
            _say(ran == [[]], "%s: what waited is done first" % what, (ran, problem))
            if what in written:
                _say(not problem and set(os.listdir(folder)) - before, "... and it is written", problem)
        for tool in ("get_design", "undo"):
            ran.clear()
            turns.soon(lambda: ran.append(tool), doc=doc.Name)
            executor.run(tool, {}, None)
            _say(ran == [tool], "the AI's %s: what waited is done first" % tool, ran)

        doc.openTransaction("of the one who exports")
        body.Label = "Called so"
        ran.clear()
        turns.soon(lambda: ran.append(1), doc=doc.Name)
        design = os.path.join(folder, "in_a_step.step")
        from fission180 import export

        export.export_step([body], design)
        _say(ran == [] and turns.waiting() and os.path.isfile(design), "with an undo step open it waits", ran)
        doc.commitTransaction()
        turns.finish()
        _say(ran == [1], "... until that is closed", ran)
    finally:
        App.closeDocument(doc.Name)
        shutil.rmtree(folder, ignore_errors=True)


def _closed_with_its_turns():
    from fission180 import doc_epoch, turns

    doc_epoch.install()
    ran = []
    one, two = App.newDocument("TurnsOne"), App.newDocument("TurnsTwo")
    turns.finish()
    for doc in (one, two):
        turns.soon(lambda name=doc.Name: ran.append(name), doc=doc.Name)
    names = one.Name, two.Name
    App.closeDocument(names[0])
    _say(turns.waiting() and ran == [], "one of two designs closed: nothing ran, the other's waits", ran)
    turns.finish()
    _say(ran == [names[1]] and not turns.waiting(), "... and is done", ran)
    turns.soon(lambda: ran.append("closed"), doc=names[1])
    App.closeDocument(names[1])
    _say(not turns.waiting(), "both closed: nothing waits")
    turns.finish()
    _say(ran == [names[1]], "... and nothing runs", ran)


def _the_program_ends():
    """(Qt tells it; last of all here: nothing more is taken into the line after that.)"""
    from fission180 import turns
    from fission180.compat import QtCore

    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
    ran = []
    turns.soon(lambda: ran.append("old"))
    app.aboutToQuit.emit()
    turns.soon(lambda: ran.append("new"))
    turns.finish()
    _say(ran == [] and not turns.waiting(), "the program ends: nothing is done any more", ran)


def main():
    for case in (_before_each_way_out, _closed_with_its_turns, _the_program_ends):
        try:
            case()
        except Exception:
            _say(False, "%s ran" % case.__name__, traceback.format_exc())
    print("\nturns check done %d" % _count[0], flush=True)
