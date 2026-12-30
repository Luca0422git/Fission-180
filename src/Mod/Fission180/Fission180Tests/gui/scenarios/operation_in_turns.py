# SPDX-License-Identifier: LGPL-2.1-or-later
"""The operation a dialog proposes is worked out body by body, each in a turn of the event loop of its own where
that takes long (proposed_operation.py): the window lives on in between. What a person does in between counts.

Home, a block 40 x 40, its top at z 40; over it, not touching, Low (z 45..55) and High (z 57..80), two more bodies.
A cylinder stands on Home's top. 40 high it is mostly inside Low and High: Cut, in both.
4 high it only stands on Home: Join.

  A  40 typed: the bodies are asked in several turns, the preview is built after them, and it is a Cut
  B  4 typed: a Join. Then 40, and 4 again while the bodies are being asked: a Join; the 40 is never built
  C  40 typed, High hidden meanwhile: a Join (only a quarter of the cylinder is in Low)
  D  40 typed, and the design changes in every turn: it comes to an end, and is a Cut
  E  4 again; 40 typed, OK pressed while the bodies are being asked: High and Low are cut (and whole after Undo)
  F  a new one, 40 typed, Cancel pressed in between: nothing is left, nothing waits
  G  where the answers are quick all of it happens in one turn
  H  the same while a mouse button is held and previews are quick; not where they are slow"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

V = App.Vector
s = {"turn": 0, "asked": [], "built": [], "between": None}
AREA = math.pi * (6.0**2 + 4.0**2)  # (the circle's, see placed)


def doc():
    return App.ActiveDocument


def panel():
    from fission180 import taskui

    return taskui.current()


def _block(name, z, height):
    body = doc().addObject("PartDesign::Body", name)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = 40.0, 40.0, height
    box.Placement = App.Placement(V(-20, -20, z), App.Rotation())
    s[name] = body.Name
    return body


def new_design():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("OperationInTurns").UndoMode = 1
    home = _block("Home", 0, 40.0)
    _block("Low", 45, 10.0)
    _block("High", 57, 23.0)
    doc().recompute()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", home)
    h.fit()
    watch()


def watch():
    """Notes in which turn a body is asked and a preview built. s["between"]: run once, in the turn after the first
    question of a change."""
    from fission180 import extrude_bodies, primitives_ui, proposed_operation

    QtCore.QAbstractEventDispatcher.instance().awake.connect(next_turn)
    s["at_once"], proposed_operation.AT_ONCE = proposed_operation.AT_ONCE, 0.0  # (every answer counts as slow)
    ask, build = extrude_bodies._shared_volume, primitives_ui.PlacedPanel._apply_now

    def asked(*args):
        s["asked"].append(s["turn"])
        between, s["between"] = s["between"], None
        if between is not None:
            QtCore.QTimer.singleShot(0, between)
        return ask(*args)

    def built(self):
        s["built"].append((s["turn"], round(self.options["height"], 3)))
        return build(self)

    extrude_bodies._shared_volume, primitives_ui.PlacedPanel._apply_now = asked, built


def next_turn():
    s["turn"] += 1


def cylinder():
    Gui.Selection.clearSelection()
    shape = doc().getObject(s["Home"]).Shape
    top = next("Face%d" % i for i, face in enumerate(shape.Faces, 1) if face.BoundBox.ZMin > 39.9)
    Gui.Selection.addSelection(doc().Name, s["Home"], top)
    Gui.runCommand("Fission180_Cylinder")


def placed():
    p = panel()
    h.check("the dialog is open", p is not None)
    if p is not None:
        for point in ((20.0, 20.0), (26.0, 24.0)):  # (from the box's corner: the middle of the top, a circle there)
            p._clicked(point)


def typed(text, between=None):
    def step():
        p = panel()
        if p is None:
            return
        h.caught_up(p)
        del s["asked"][:], s["built"][:]
        s["between"] = between
        w = p.fields["height"].widget
        w.setFocus()
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(w, text)

    step.__name__ = "%s typed%s" % (text, ", %s" % between.__name__ if between else "")
    return step


def told(letter, operation, height):
    """What the dialog shows once all is done, and what it built on the way."""
    p = panel()
    if p is None:
        h.check("%s: the dialog is there" % letter, False)
        return None
    h.caught_up(p)
    h.check("%s: what was to happen in between did" % letter, s["between"] is None)
    h.check("%s: the operation proposed" % letter, p.options["operation"] == operation, p.options["operation"])
    h.check("%s: only this height is built" % letter, {x for _turn, x in s["built"]} == {height}, s["built"])
    h.check("%s: no refusal" % letter, not p.error, p.error)
    return p


def a_cut():
    told("A", "cut", 40.0)
    h.check("A: the preview is built once", len(s["built"]) == 1, s["built"])
    turn = s["built"][0][0] if s["built"] else 0
    before = {one for one in s["asked"] if one < turn}  # (in the preview's own turn the dialog's list of bodies asks)
    h.check("A: the bodies are asked in several turns before it", len(before) >= 2, (s["asked"], turn))


def b_join():
    told("B", "join", 4.0)


def four_again():
    w = panel().fields["height"].widget
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(w, "4")


def b_typed_over():
    told("B, typed over", "join", 4.0)


def high_hidden():
    doc().getObject(s["High"]).ViewObject.Visibility = False


def c_hidden():
    told("C", "join", 40.0)
    doc().getObject(s["High"]).ViewObject.Visibility = True


def always_something():
    """The eye of a body that has nothing to do with it goes on and off, in every turn until a preview is built."""
    if s["built"]:
        return
    view = doc().getObject(s["Aside"]).ViewObject
    view.Visibility = not view.Visibility
    QtCore.QTimer.singleShot(0, always_something)


def aside():
    body = _block("Aside", 0, 40.0)
    body.Group[-1].Placement.Base = V(200, 0, 0)
    doc().recompute()


def d_changing():
    told("D", "cut", 40.0)


def press_ok():
    h.check("E: OK is pressed before the preview is built", not s["built"], s["built"])
    h.task_button("OK")


def e_made():
    h.check("E: OK closes the dialog", panel() is None)
    h.check("E: the height typed last is built", {x for _turn, x in s["built"]} == {40.0}, s["built"])
    for name, height in (("High", 23.0), ("Low", 10.0), ("Home", 0.0)):
        whole = 1600.0 * (height or 40.0)
        lost = whole - doc().getObject(s[name]).Shape.Volume
        h.check("E: %s has lost what the cylinder shares with it" % name, abs(lost - height * AREA) < 1e-3, (lost, height * AREA))
    h.check("E: nothing is broken", not [o.Label for o in doc().Objects if "Invalid" in o.State])
    s["objects"] = {o.Name for o in doc().Objects}


def press_cancel():
    h.check("F: Cancel is pressed before the preview is built", not s["built"], s["built"])
    h.task_button("Cancel")


def f_cancelled():
    from fission180 import turns

    h.check("F: Cancel closes the dialog", panel() is None)
    h.check("F: no preview is built any more", not s["built"], s["built"])
    h.check("F: nothing is left of it", {o.Name for o in doc().Objects} == s["objects"])
    h.check("F: nothing waits", not turns.waiting())


def e_undone():
    doc().undo()


def e_whole():
    for name, height in (("High", 23.0), ("Low", 10.0), ("Home", 40.0)):
        volume = doc().getObject(s[name]).Shape.Volume
        h.check("E: undone, %s is whole" % name, abs(volume - 1600.0 * height) < 1e-6, volume)


def quick():
    from fission180 import proposed_operation

    proposed_operation.AT_ONCE = 1e9


def g_quick():
    told("G", "cut", 40.0)
    turns = set(s["asked"]) | {turn for turn, _height in s["built"]}
    h.check("G: asked and built in one turn", s["asked"] and s["built"] and len(turns) == 1, (s["asked"], s["built"]))


def held(slow):
    """As while an arrow is dragged: the button is down, a preview takes long or not."""

    def step():
        from fission180 import proposed_operation, taskui

        proposed_operation.AT_ONCE = 0.0
        s["button"], taskui.button_held = s.get("button") or taskui.button_held, lambda: True
        panel()._slow = lambda: slow

    step.__name__ = "held, previews are %s" % ("slow" if slow else "quick")
    return step


def h_quick():
    told("H, quick", "cut", 40.0)
    turns = set(s["asked"]) | {turn for turn, _height in s["built"]}
    h.check("H: asked and built in one turn", s["asked"] and s["built"] and len(turns) == 1, (s["asked"], s["built"]))


def h_slow():
    from fission180 import proposed_operation, taskui

    told("H, slow", "cut", 40.0)
    turn = s["built"][0][0] if s["built"] else 0
    before = {one for one in s["asked"] if one < turn}
    h.check("H: asked in several turns before it is built", len(before) >= 2, (s["asked"], turn))
    taskui.button_held, proposed_operation.AT_ONCE = s["button"], s["at_once"]
    h.task_button("Cancel")


h.run(
    "operation_in_turns",
    [
        new_design,
        cylinder,
        placed,
        typed("40"),
        a_cut,
        typed("4"),
        b_join,
        typed("40", four_again),
        b_typed_over,
        typed("40", high_hidden),
        c_hidden,
        typed("4"),
        b_join,
        aside,
        typed("40", always_something),
        d_changing,
        typed("4"),
        b_join,
        typed("40", press_ok),
        e_made,
        cylinder,
        placed,
        typed("40", press_cancel),
        f_cancelled,
        e_undone,
        e_whole,
        cylinder,
        placed,
        typed("4"),
        quick,
        typed("40"),
        g_quick,
        typed("4"),
        held(slow=False),
        typed("40"),
        h_quick,
        typed("4"),
        held(slow=True),
        typed("40"),
        h_slow,
    ],
    paced_by="state",
)
