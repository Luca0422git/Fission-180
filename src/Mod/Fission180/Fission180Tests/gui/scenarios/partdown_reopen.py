# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Partdown design saved and opened again in the window: a part whose sketch has three crossing shapes, all of them
taken (FreeCAD misses one of its areas, so Fission 180 makes them), beside a second part. All its bodies are in
components, so the window gives it its Origin and computes that; steps that take the areas of such a sketch were computed
too early then and stayed red (2026-12-24). So did they when something computed the design right after it opened, as
linked copies do (2026-12-29)."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

CROSS = """partdown 2
part "Cross" {
  param arm: length = 3
  sketch plan on xy {
    a = rect(10, 10, center: [5, 5])
    b = rect(10, arm, center: [10, 3.5])
    c = rect(6, 8, center: [15, 4])
  }
  body = extrude(plan, 5)
  sketch round on xy(5) { edge = circle(d: 2, center: [5, 5]) }
  knob = extrude(round, 3)
}
"""
REST = """partdown 2
part "Rest" {
  sketch plan on xy(-2) { edge = rect(40, 40) }
  body = extrude(plan, 2)
}
"""
BOTH = """partdown 2
assembly "Cross on a rest" {
  use rest = part("rest.part")
  use cross = part("cross.part")
}
"""
s = {}


def volume(arm):
    import math

    return 5 * (10 * 10 + 6 * 8 + 2 * arm) + 3 * math.pi


def cross():
    from fission180 import bodies

    return max(b.Shape.Volume for b in bodies.solid_bodies(App.ActiveDocument) if abs(b.Shape.Volume - 3200) > 1)


def bad():
    return [(o.Label, o.getStatusString()) for o in App.ActiveDocument.Objects if "Invalid" in o.State]


def formulas():
    return sorted((o.Name, path, text) for o in App.ActiveDocument.Objects for path, text in o.ExpressionEngine)


def setup():
    from fission180 import exchange_ui

    Gui.activateWorkbench("Fission180Workbench")
    folder = tempfile.mkdtemp(prefix="fission180-partdown-")
    for name, text in (("both.asm.txt", BOTH), ("cross.part.txt", CROSS), ("rest.part.txt", REST)):
        with open(os.path.join(folder, name), "w", encoding="utf-8") as out:
            out.write(text)
    exchange_ui.open_file(folder)


def thicker():
    from fission180 import parameters

    h.check("the part", abs(cross() - volume(3)) < 1e-6 and not bad(), (cross(), volume(3), bad()))
    parameters.set_user(App.ActiveDocument, "arm", "4 mm")
    App.ActiveDocument.recompute()


def saved():
    doc = App.ActiveDocument
    h.check("the part, its arm changed", abs(cross() - volume(4)) < 1e-6 and not bad(), (cross(), volume(4), bad()))
    s["formulas"], s["path"] = formulas(), os.path.join(tempfile.mkdtemp(prefix="fission180-partdown-"), "cross.FCStd")
    doc.saveAs(s["path"])
    App.closeDocument(doc.Name)


class Computed:
    names = []

    def slotRecomputedObject(self, obj):
        if "BaseFeature" in obj.PropertiesList and obj.TypeId != "PartDesign::Body":  # (its Origin: an empty body)
            self.names.append(obj.Label)


def opened():
    s["watch"] = Computed()
    App.addDocumentObserver(s["watch"])
    App.openDocument(s["path"])


def looked():
    h.check("no step is red", not bad(), bad())
    h.check("no step was computed again", not Computed.names, Computed.names)
    h.check("it has nothing to save", not Gui.ActiveDocument.Modified)
    h.check("each formula is there", s["formulas"] and formulas() == s["formulas"], (s["formulas"], formulas()))
    h.shot("reopened")
    App.closeDocument(App.ActiveDocument.Name)


def opened_and_computed():
    doc = App.openDocument(s["path"])
    lost = [o.Label for o in doc.Objects if "Touched" in o.State]
    h.check("FreeCAD lost areas while it read the file", lost, lost)
    doc.recompute()  # (at once: before any timer)
    h.check("no step fails that is computed at once", not bad(), bad())


def looked_again():
    from fission180 import parameters

    h.check("... nor later", not bad(), bad())
    parameters.set_user(App.ActiveDocument, "arm", "5 mm")
    App.ActiveDocument.recompute()


def changed():
    h.check("it follows its parameter", abs(cross() - volume(5)) < 1e-6 and not bad(), (cross(), volume(5), bad()))
    App.removeDocumentObserver(s["watch"])


h.run("partdown_reopen", [setup, thicker, saved, opened, looked, opened_and_computed, looked_again, changed], paced_by="state")
