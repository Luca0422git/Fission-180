# SPDX-License-Identifier: LGPL-2.1-or-later
"""Dialogs that made a person wait on a part with many faces, or on any part (the performance
hunt of 2026-12-21). What is checked is the work done, not seconds.

  A  Unstitch with a face of a plate with 200 holes selected: Chain Selection takes all 206 faces,
     and each would be a body of its own: none is made before OK, and the dialog says so. (It
     froze for minutes on 1,700 faces.) Cancel leaves the design as it was. The faces drawn as
     picked are the body's own, with the triangles they have: copies of them were meshed again,
     7 s each time for the two sides with 200 holes.
  B  the same with Chain Selection off: the one face is shown leaving the body at once; OK; Undo.
  C  Appearance: the library lists every look, and only the pictures that show are painted (all
     200 were, 3 s before the dialog opened); a look further down gets its picture when it is
     scrolled to.
  D  a click on the plate remembers its corners: the next click does not read them again.
  E  Unstitch of a part of a dozen faces: they become bodies at OK too, not while the dialog opens; Undo.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h

S = {}


def panel():
    from fission180 import taskui

    return taskui.current()


def bodies():
    return [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body"]


def setup():
    from Fission180Tests.golden.builder import Builder

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Plate")
    b = S["b"] = Builder(doc)
    holes = [{"circle": [5 + 10 * i, 5 + 10 * j, 2]} for i in range(20) for j in range(10)]
    for step in (
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 200, 100]}]},
        {"op": "extrude", "id": "e1", "profile": "s1", "distance": 8},
        {"op": "sketch", "id": "s2", "plane": "XY", "geometry": holes},
        {"op": "extrude", "id": "e2", "profile": "s2", "distance": 8, "operation": "cut"},
    ):
        b.run(step)
    h.fit()
    S["faces"] = len(b.body.Tip.Shape.Faces)
    h.check("the plate has 206 faces", S["faces"] == 206, S["faces"])


def side_face():
    """"FaceN" of a small flat side of the plate."""
    faces = S["b"].body.Tip.Shape.Faces
    return "Face%d" % next(i for i, f in enumerate(faces, 1) if abs(f.CenterOfMass.x) < 1e-6)


def open_unstitch():
    S["objects"] = len(App.ActiveDocument.Objects)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(S["b"].body.Tip, side_face())
    Gui.runCommand("Fission180_Unstitch")
    h.wait_for(lambda: panel() is not None, "the Unstitch dialog")
    h.settle("Unstitch")


def a_all_faces():
    p = panel()
    picks = len(p.picks.get("faces") or [])
    h.check("A: Chain Selection took every face", picks == S["faces"], picks)
    h.check("A: no body made yet", len(bodies()) == 1, [b.Label for b in bodies()])
    text = p.info.text()
    h.check("A: the dialog says so", "206 faces" in text and "OK" in text, text)
    tip = S["b"].body.Tip
    copies = [s for o, s in p.picks["faces"]
              if not p._pick_shape(o, s).isPartner(tip.Shape.getElement(s))]
    h.check("A: the picked faces are drawn from the view's own triangles", not copies, copies[:3])
    h.task_button("Cancel")


a_all_faces.done = lambda: panel() is None


def a_after():
    now = len(App.ActiveDocument.Objects)
    h.check("A: Cancel leaves the design as it was", now == S["objects"], now)


def b_one_face():
    p = panel()
    p.rows["chain"][0].setChecked(False)
    p.picks["faces"] = []
    p.picks_changed("faces")
    p.take("faces", (S["b"].body.Tip, side_face()))
    h.settle("one face")
    h.check("B: one face is picked", len(p.picks["faces"]) == 1, p.picks["faces"])
    h.check("B: it left the body at once", len(bodies()) == 2, [b.Label for b in bodies()])
    h.task_button("OK")


b_one_face.done = lambda: panel() is None


def b_undo():
    h.check("B: OK keeps the two bodies", len(bodies()) == 2, len(bodies()))
    Gui.runCommand("Std_Undo")
    h.settle("Undo")
    h.check("B: Undo gives the one body back", len(bodies()) == 1, len(bodies()))


def c_appearance():
    from fission180 import appearance_ui

    appearance_ui._ICONS.clear()
    Gui.Selection.clearSelection()
    Gui.runCommand("Fission180_Appearance")
    h.wait_for(lambda: panel() is not None, "the Appearance dialog")
    h.settle("Appearance")
    p = panel()
    listed, painted = p.library.count(), len(appearance_ui._ICONS)
    h.check("C: the library lists its looks", listed > 150, listed)
    h.check("C: only the pictures that show are painted", 0 < painted < 60, painted)
    last = p.library.item(listed - 1)
    p.library.scrollToItem(last)
    h.settle("the end of the list")
    h.check("C: scrolled to, the others are", len(appearance_ui._ICONS) > painted, painted)
    h.check("C: the last look has its picture", not last.icon().isNull(), last.text())
    h.task_button("Cancel")


c_appearance.done = lambda: panel() is None


def d_clicks():
    from fission180 import selection_ui

    del selection_ui._CORNERS[:]
    tip = S["b"].body.Tip
    first = selection_ui._corner_points(tip.Shape)
    h.check("D: every corner", len(first) == len(tip.Shape.Vertexes), len(first))
    h.check("D: read once", selection_ui._corner_points(tip.Shape) is first)
    h.check("D: idle again", QtWidgets.QApplication.activeModalWidget() is None)


def e_small_part():
    from Fission180Tests.golden.builder import Builder

    b = S["b"] = Builder(App.newDocument("Small"))
    b.run({"op": "sketch", "id": "s1", "plane": "XY",
           "geometry": [{"rect": [0, 0, 40, 20]}] + [{"circle": [5 + 5 * i, 10, 1]} for i in range(6)]})
    b.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 8})
    S["faces"] = len(b.body.Tip.Shape.Faces)
    h.check("E: a part of 12 faces", S["faces"] == 12, S["faces"])
    h.fit()
    open_unstitch()


def e_not_yet():
    p = panel()
    h.check("E: every face is picked", len(p.picks["faces"]) == 12, len(p.picks["faces"]))
    h.check("E: no body made yet", len(bodies()) == 1, len(bodies()))
    text = p.info.text()
    h.check("E: the dialog says so, and not that it takes minutes", "12 faces" in text and "minutes" not in text, text)
    h.task_button("OK")


e_not_yet.done = lambda: panel() is None


def e_made():
    h.check("E: OK makes them", len([b for b in bodies() if b.Shape.Faces]) >= 12, len(bodies()))
    Gui.runCommand("Std_Undo")
    h.settle("Undo")
    h.check("E: one Undo takes them back", len(bodies()) == 1, len(bodies()))


h.run(
    "big_part_dialogs",
    [setup, open_unstitch, a_all_faces, a_after, open_unstitch, b_one_face, b_undo, c_appearance, d_clicks]
    + [e_small_part, e_not_yet, e_made],
    paced_by="state",
)
