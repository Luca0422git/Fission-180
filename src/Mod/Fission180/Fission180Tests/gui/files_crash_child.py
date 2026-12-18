# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Fission 180 that crashes, for the scenario files_crash_recover (which starts it with its
own profile, then kills it with SIGKILL: a real crash, nothing gets to clean up).

It makes two designs with unsaved work: "Lost Work", never saved (a 10 x 20 x 30 box), and
"Bracket", saved at 40 x 10 x 5 to FISSION180_CRASH_FILE and then made 50 long without
saving. Fission 180's own recovery timer (FISSION180's AutosaveTestSeconds, 2 s, set by the
scenario before this starts) writes their recovery copies. Then it writes what the designs
are (files_crash_child-facts.json in FISSION180_SMOKE_OUT) and keeps running until killed.
Never run on its own (it is no scenario: it never ends)."""

import json
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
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


def facts(doc):
    bodies = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"]
    return {
        "label": doc.Label,
        "file": doc.FileName,
        "volume": sum(b.Shape.Volume for b in bodies),
        "faces": sum(len(b.Shape.Faces) for b in bodies),
        "objects": sorted(o.Label for o in doc.Objects),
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
            state["docs"] = {"lost": lost.Name, "bracket": bracket.Name}
            state["written"] = rec.written
            _log("two designs with unsaved work; waiting for their recovery copies")
            return
        if state["stage"] == 1 and rec.written >= state["written"] + 2:
            state["stage"] = 2
            found = {key: facts(App.getDocument(name)) for key, name in state["docs"].items()}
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
