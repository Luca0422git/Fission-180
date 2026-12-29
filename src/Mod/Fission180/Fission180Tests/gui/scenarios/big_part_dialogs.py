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
  E  Unstitch of a part of a dozen faces: they leave the body at once where that is quick. Where making the bodies
     takes long (a clock the test drives) they are made at OK, nothing of the try stays, and the dialog says so; Undo.
     The same when the step is edited.
  F  Press Pull with a side of the plate selected: until it has a distance only its own step is
     computed, not the body and all that is built on it; a distance computes them; OK at 0 asks for one; Cancel.
  G  Scale with the plate selected: no step before there is a factor (it would change nothing);
     a factor makes it, and OK with the factor still 1 does too; one Undo.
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


class Computed:
    """The names of the objects FreeCAD computes."""

    names = []

    def slotRecomputedObject(self, obj):
        self.names.append(obj.Name)


def open_press_pull():
    S["watch"] = Computed()
    App.addDocumentObserver(S["watch"])
    S["volume"] = S["b"].body.Shape.Volume
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(S["b"].body.Tip, side_face())
    del Computed.names[:]
    Gui.runCommand("Fission180_PressPull")
    h.wait_for(lambda: panel() is not None and panel().target is not None, "the Press Pull dialog")
    h.settle("Press Pull")


def f_not_moved():
    p, body = panel(), S["b"].body
    h.check("F: a side is picked", len(p.names) == 1, p.names)
    h.check("F: only the step is computed", set(Computed.names) == {p.target.Name}, sorted(set(Computed.names)))
    h.check("F: it is the part as it was", abs(p.target.Shape.Volume - S["volume"]) < 1e-6, p.target.Shape.Volume)
    p.field.set_value(3.0)
    p._typed(3.0)
    h.settle("3 mm")
    h.check("F: a distance computes the body too", body.Name in Computed.names, sorted(set(Computed.names)))
    h.check("F: 3 mm longer", abs(body.Shape.Volume - S["volume"] - 3 * 100 * 8) < 1e-3, body.Shape.Volume)
    p.field.set_value(0.0)
    p._typed(0.0)
    h.settle("back to 0")
    h.check("F: back at 0 the body is as it was", abs(body.Shape.Volume - S["volume"]) < 1e-3, body.Shape.Volume)
    App.removeDocumentObserver(S["watch"])
    p.accept()
    h.check("F: OK at 0 asks for a distance", panel() is p and "must not be zero" in p.message.text(), p.message.text())
    h.task_button("Cancel")


f_not_moved.done = lambda: panel() is None


def open_scale():
    h.check("the design as it was", abs(S["b"].body.Shape.Volume - S["volume"]) < 1e-3)
    S["objects"] = len(App.ActiveDocument.Objects)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(S["b"].body.Tip)
    Gui.runCommand("Fission180_Scale")
    h.wait_for(lambda: panel() is not None, "the Scale dialog")
    h.settle("Scale")


def g_no_step():
    p, now = panel(), len(App.ActiveDocument.Objects)
    h.check("G: the plate is picked", p.base is not None and p.has_entities())
    h.check("G: no step yet", p.target is None and now == S["objects"], now - S["objects"])
    h.check("G: nothing is said to be wrong", not p.message.text(), p.message.text())


def g_factor():
    p = panel()
    p.factor.set_value(2.0)
    p._typed("factor", 2.0)
    h.settle("factor 2")
    volume = S["b"].body.Shape.Volume
    h.check("G: twice as big in the preview", abs(volume / S["volume"] - 8.0) < 1e-6, volume)
    h.task_button("Cancel")


g_factor.done = lambda: panel() is None


def g_ok_at_one():
    h.task_button("OK")


g_ok_at_one.done = lambda: panel() is None


def g_step():
    tip = S["b"].body.Tip
    h.check("G: OK at 1 makes the step", getattr(tip, "Fission180Type", "") == "Scale", tip.Name)
    h.check("G: ... which changes nothing", abs(tip.Shape.Volume - S["volume"]) < 1e-3, tip.Shape.Volume)
    Gui.runCommand("Std_Undo")
    h.settle("Undo")
    now = len(App.ActiveDocument.Objects)
    h.check("G: one Undo takes it back", now == S["objects"], now - S["objects"])


class Clock:
    """What Unstitch reads its own time from: `each` seconds more every time."""

    now, each = 0.0, 0.0

    def __call__(self):
        Clock.now += Clock.each
        return Clock.now


def e_small_part():
    from Fission180Tests.golden.builder import Builder
    from fission180 import surface

    S["clock"], surface.CLOCK[0] = surface.CLOCK[0], Clock()
    b = S["b"] = Builder(App.newDocument("Small"))
    b.run({"op": "sketch", "id": "s1", "plane": "XY",
           "geometry": [{"rect": [0, 0, 40, 20]}] + [{"circle": [5 + 5 * i, 10, 1]} for i in range(6)]})
    b.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 8})
    S["faces"] = len(b.body.Tip.Shape.Faces)
    h.check("E: a part of 12 faces", S["faces"] == 12, S["faces"])
    h.fit()
    open_unstitch()


def e_quick():
    p = panel()
    h.check("E: every face is picked", len(p.picks["faces"]) == 12, len(p.picks["faces"]))
    h.check("E: quick: each is a body at once", len(bodies()) == 12, len(bodies()))
    h.task_button("Cancel")


e_quick.done = lambda: panel() is None


def e_slow():
    a_after()
    Clock.each = 0.3
    open_unstitch()


def e_said():
    h.check("E: slow: no body made yet", len(bodies()) == 1, len(bodies()))
    h.check("E: the dialog says so", "12 faces" in panel().info.text(), panel().info.text())
    h.task_button("Cancel")


e_said.done = lambda: panel() is None


def e_again():
    a_after()
    S["tried"] = Clock.now
    open_unstitch()


def e_not_yet():
    p = panel()
    h.check("E: the next time none is made to find out", Clock.now == S["tried"], (Clock.now, S["tried"]))
    h.check("E: slow: no body made yet", len(bodies()) == 1, len(bodies()))
    h.check("E: nothing of the try stays", len(App.ActiveDocument.Objects) == S["objects"])
    text = p.info.text()
    h.check("E: the dialog says so, and not that it takes minutes", "12 faces" in text and "minutes" not in text, text)
    h.task_button("OK")


e_not_yet.done = lambda: panel() is None


def e_made():
    h.check("E: OK makes them", len(bodies()) == 12, len(bodies()))
    step = next(o for o in App.ActiveDocument.Objects if getattr(o, "Fission180Type", "") == "Unstitch")
    S["step"] = step.Name
    from fission180 import surface, taskui

    taskui.edit_object(step)
    h.wait_for(lambda: panel() is not None, "the Unstitch dialog of the step")
    p = panel()
    p.picks["faces"] = p.picks["faces"][:3]
    p.picks_changed("faces")
    h.settle("3 faces of 12")
    h.check("E: edited: three faces are three bodies", len(bodies()) == 4, len(bodies()))
    surface.EACH.clear()  # (it has to try)
    base = p.picks["faces"][0][0]
    p.picks["faces"] = [(base, "Face%d" % i) for i in range(1, 10)]
    p.picks_changed("faces")
    h.settle("9 faces of 12")
    h.check("E: edited: more of them wait for OK", len(bodies()) == 4, len(bodies()))
    h.check("E: ... and the dialog says so", "9 faces" in p.info.text(), p.info.text())
    h.task_button("OK")


e_made.done = lambda: panel() is None


def e_edited():
    from fission180 import surface

    h.check("E: OK makes those too", len(bodies()) == 10, len(bodies()))
    for _ in range(2):
        Gui.runCommand("Std_Undo")
        h.settle("Undo")
    h.check("E: two Undos take all of it back", len(bodies()) == 1, len(bodies()))
    surface.CLOCK[0] = S["clock"]


h.run(
    "big_part_dialogs",
    [setup, open_unstitch, a_all_faces, a_after, open_unstitch, b_one_face, b_undo, c_appearance, d_clicks]
    + [open_press_pull, f_not_moved, open_scale, g_no_step, g_factor, open_scale, g_no_step, g_ok_at_one, g_step]
    + [e_small_part, e_quick, e_slow, e_said, e_again, e_not_yet, e_made, e_edited],
    paced_by="state",
)
