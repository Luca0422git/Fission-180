# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Fission 180 that crashes, for the scenario files_crash_recover (which starts it with its
own profile, then kills it with SIGKILL: a real crash, nothing gets to clean up).

It makes four designs with unsaved work: "Lost Work", never saved (a 10 x 20 x 30 box), and
"Bracket", saved at 40 x 10 x 5 to FISSION180_CRASH_FILE and then made 50 long without
saving, and "Half Sketch", never saved: a 20 x 20 x 5 box and a sketch still open, with three
lines drawn since it was opened, and "Lamp", an electronics design with its 3D board, never saved, changed on the board while
its tab was in front. Fission 180's own recovery timer (FISSION180's AutosaveTestSeconds, 2 s, set by the
scenario before this starts) writes their recovery copies. Then it writes what the designs
are (files_crash_child-facts.json in FISSION180_SMOKE_OUT) and keeps running until killed.
Never run on its own (it is no scenario: it never ends)."""

import json
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

OUT = os.environ.get("FISSION180_SMOKE_OUT") or App.getUserAppDataDir()
FACTS = os.path.join(OUT, "files_crash_child-facts.json")
SAVED = os.environ.get("FISSION180_CRASH_FILE", "")
state = {"stage": 0, "written": 0, "docs": {}}


def _log(text):
    print("[Fission 180] crash child: %s" % text, flush=True)


def _box(doc, length, width, height):
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, width, height
    doc.recompute()
    return box


def _open_sketch(doc):
    """A sketch in the middle of being drawn: open, three lines in it, the profile not closed."""
    body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][0]
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    doc.recompute()
    Gui.getDocument(doc.Name).setEdit(sketch.Name)
    points = [App.Vector(x, y, 0) for x, y in ((1, 1), (15, 1), (15, 9), (4, 12))]
    for start, end in zip(points, points[1:]):
        sketch.addGeometry(Part.LineSegment(start, end))


def _lamp(doc):
    """A circuit with its 3D board; the last change is on the board, whose tab is in front."""
    from fission180 import electronics, electronics_board3d, electronics_pcb_ui
    from fission180.ecad import script_board, script_sch

    obj = electronics.create(doc, "Lamp")
    with electronics.edit(obj, "Draw") as design:
        script_sch.run(design, [{"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "A", "2": "B"}},
                                {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "A", "K": "B"}}])
    with electronics.edit(obj, "Arrange") as design:
        script_board.run(design, [{"do": "arrange"}])
    electronics_board3d.update(obj)
    electronics_pcb_ui.open_editor(obj)
    with electronics.edit(obj, "Text") as design:
        script_board.run(design, [{"do": "text", "text": "Unsaved", "at": [2, 2]}])


def circuits(doc):
    from fission180 import electronics

    return [electronics.texts_of(one) for one in electronics.designs(doc)]


def facts(doc):
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    return {
        "label": doc.Label,
        "file": doc.FileName,
        "volume": sum(b.Shape.Volume for b in bodies),
        "faces": sum(len(b.Shape.Faces) for b in bodies),
        "objects": sorted(o.Label for o in doc.Objects),
        "circuits": circuits(doc),
        "lines": sum(o.GeometryCount for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"),
    }


def tick():
    try:
        from fission180 import versions_ui

        rec = versions_ui.recovery()
        if rec is None or Gui.getMainWindow() is None:
            return  # Fission 180 is not up yet
        if state["stage"] == 0:
            state["stage"] = 1
            Gui.activateWorkbench("Fission180Workbench")
            lost = App.newDocument("LostWork")
            lost.Label = "Lost Work"
            _box(lost, 10, 20, 30)
            bracket = App.newDocument("Bracket")
            box = _box(bracket, 40, 10, 5)
            bracket.saveAs(SAVED)
            box.Length = 50  # the change after the save
            bracket.recompute()
            half = App.newDocument("HalfSketch")
            half.Label = "Half Sketch"
            _box(half, 20, 20, 5)
            _open_sketch(half)
            lamp = App.newDocument("Lamp")
            _lamp(lamp)
            state["docs"] = {"lost": lost.Name, "bracket": bracket.Name, "half": half.Name, "lamp": lamp.Name}
            state["written"] = rec.written
            _log("four designs with unsaved work; waiting for their recovery copies")
            return
        if state["stage"] == 1 and rec.written >= state["written"] + 4:
            state["stage"] = 2
            found = {key: facts(App.getDocument(name)) for key, name in state["docs"].items()}
            edited = Gui.getDocument(state["docs"]["half"]).getInEdit()
            found["sketch_open"] = edited is not None
            found["pid"] = os.getpid()
            found["session"] = rec.session
            with open(FACTS + ".tmp", "w", encoding="utf-8") as handle:
                json.dump(found, handle, indent=1)
            os.replace(FACTS + ".tmp", FACTS)
            _log("recovery copies written; waiting to be killed")
    except Exception:
        _log(traceback.format_exc())


_timer = QtCore.QTimer()
_timer.timeout.connect(tick)
_timer.start(300)
