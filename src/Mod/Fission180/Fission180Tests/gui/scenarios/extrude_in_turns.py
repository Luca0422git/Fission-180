# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extrude asks the bodies in its way in turns of the event loop too (as operation_in_turns.py for the cylinder).

Home, a block 40 x 40, its top at z 40; over it Low (z 45..55), High (z 57..70) and Roof (z 72..80), three more
bodies. A circle of radius 5 is drawn in the air at z 42, so what Extrude proposes depends on how far it goes:

  A  40 typed: into all three: Cut. They are asked in several turns, the preview is built once, after them
  B  2 typed: it meets nothing: New Body. 3 typed: it ends on Low: Join
  C  40 typed, and 2 while the bodies are being asked: New Body; the 40 is never built
  D  40 typed, OK pressed while the bodies are being asked: all three are cut; Undo makes them whole
  E  a new one, 40 typed, Cancel pressed in between: nothing is left, nothing waits
  F  where the answers are quick, and the preview before was, all of it happens in one turn
  G  the person picks Join: 40 and 2 typed leave it; the bodies to join are asked in turns as well
  H  what it does in several bodies comes in turns too: the extrusion first (it sits in Low), then High and Roof, each
     once, then the bodies and all else that hangs on them, a few steps in each turn; 2 typed over that, OK and Cancel in the middle of it, each as it must be
  I  the profile cleared in the middle of it: the extrusion goes, and all four bodies are whole
  J  a new one, the digits and Enter straight after them, before anything was asked or shown: 40 cuts, 3 joins Low,
     2 is a body of its own, as when the preview was there first"""

import math

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

V = App.Vector
AREA = math.pi * 25.0
s = {"turn": 0, "asked": [], "built": [], "between": None, "cut": [], "computed": [], "steps": [], "at_cut": None, "hidden": []}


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
    import Part

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ExtrudeInTurns").UndoMode = 1
    home = _block("Home", 0, 40.0)
    _block("Low", 45, 10.0)
    _block("High", 57, 13.0)
    _block("Roof", 72, 8.0)
    sketch = home.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5.0), False)
    sketch.Placement = App.Placement(V(0, 0, 42), App.Rotation())
    s["Sketch"] = sketch.Name
    doc().recompute()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", home)
    h.fit()
    watch()


def watch():
    """Notes in which turn a body is asked and an extrusion built. s["between"]: run once, in the turn after the
    first question of a change."""
    from fission180 import extrude, extrude_bodies, extrude_ui, piecewise, proposed_operation

    QtCore.QAbstractEventDispatcher.instance().awake.connect(next_turn)
    s["at_once"], proposed_operation.AT_ONCE = proposed_operation.AT_ONCE, 0.0  # (every answer counts as slow)
    way = extrude_bodies.Way
    overlaps, touches, build = way.overlaps, way.touches, extrude.build

    def asked(question):
        def ask(self, met):
            s["asked"].append(s["turn"])
            between, s["between"] = s["between"], None
            if between is not None:
                QtCore.QTimer.singleShot(0, between)
            return question(self, met)

        return ask

    def built(profiles, options, *args, **named):
        s["built"].append((s["turn"], round(options["distance"], 3)))
        return build(profiles, options, *args, **named)

    way.overlaps, way.touches, extrude.build = asked(overlaps), asked(touches), built
    cut = extrude_bodies._cut_or_kept

    @piecewise.in_pieces
    def one_cut(*args):
        s["cut"].append(s["turn"])
        between, s["at_cut"] = s["at_cut"], None
        if between is not None:
            QtCore.QTimer.singleShot(0, between)
        return (yield from cut.pieces(*args))

    extrude_bodies._cut_or_kept = one_cut
    hide = extrude_ui.ExtrudePanel.live_hide

    def hidden(self):
        s["hidden"].append(s["turn"])
        return hide(self)

    extrude_ui.ExtrudePanel.live_hide = hidden
    s["observer"] = Computed()
    App.addDocumentObserver(s["observer"])


class Computed:
    """Notes in which turn the extrusion itself, and any other step, is computed."""

    def slotRecomputedObject(self, obj):
        from fission180 import extrude, extrude_bodies

        if extrude.is_extrude(obj) and not extrude_bodies.is_follower(obj):
            s["computed"].append(s["turn"])
        else:
            s["steps"].append((s["turn"], obj.Name))


def next_turn():
    s["turn"] += 1


def extrude_it():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc().getObject(s["Sketch"]))
    s["objects"] = {o.Name for o in doc().Objects}
    Gui.runCommand("Fission180_Extrude")


def number(text):
    w = panel().distance.widget
    w.setFocus()
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(w, text)


def typed(text, between=None, at_cut=None):
    """`between` is run while the bodies are asked, `at_cut` in the middle of the first cut."""

    def step():
        p = panel()
        if p is None:
            h.check("the dialog is open", False)
            return
        h.caught_up(p)
        del s["asked"][:], s["built"][:], s["cut"][:], s["computed"][:], s["hidden"][:], s["steps"][:]
        s["between"], s["at_cut"] = between, at_cut
        number(text)

    meanwhile = between or at_cut
    step.__name__ = "%s typed%s" % (text, ", %s" % meanwhile.__name__ if meanwhile else "")
    return step


def told(letter, operation, *distances):
    p = panel()
    if p is None:
        h.check("%s: the dialog is there" % letter, False)
        return
    h.caught_up(p)
    h.check("%s: what was to happen in between did" % letter, s["between"] is s["at_cut"] is None)
    h.check("%s: the operation" % letter, p.options["operation"] == operation, p.options["operation"])
    found = sorted({x for _turn, x in s["built"]}, key=[x for _turn, x in s["built"]].index)
    h.check("%s: what is built for it" % letter, found == list(distances), s["built"])
    h.check("%s: no refusal" % letter, not p.error, p.error)


def in_turns(letter):
    turn = s["built"][0][0] if s["built"] else 0
    before = {one for one in s["asked"] if one < turn}
    h.check("%s: the bodies are asked in several turns before it is built" % letter, len(before) >= 2, (s["asked"], turn))


def nothing_kept(letter):
    from fission180 import extrude_bodies, turns

    h.check("%s: nothing worked out is kept" % letter, not extrude_bodies._AHEAD, len(extrude_bodies._AHEAD))
    h.check("%s: nothing waits" % letter, not turns.waiting())


def cut_in_turns(letter):
    """The extrusion computed once, then High and Roof cut once, each in a turn of its own."""
    first = s["computed"][0] if s["computed"] else 0
    h.check("%s: the extrusion is computed once" % letter, len(s["computed"]) == 1, s["computed"])
    h.check("%s: then each of two bodies is cut, once, in its own turn" % letter,
            len(s["cut"]) == 2 and first < s["cut"][0] < s["cut"][1], (s["computed"], s["cut"]))  # fmt: skip
    h.check("%s: a drag's picture would stay until all of it is there" % letter,
            s["hidden"] and min(s["hidden"]) > s["cut"][-1], (s["cut"], s["hidden"]))  # fmt: skip
    names = [name for _turn, name in s["steps"]]
    bodies = {s[name] for name in ("Low", "High", "Roof")}
    h.check("%s: what hangs on them is computed, each step once" % letter,
            bodies <= set(names) and len(names) == len(set(names)), names)  # fmt: skip
    made_of = {obj.Name for obj in panel().target.OutListRecursive}  # (its profile comes before it)
    turns = [turn for turn, name in s["steps"] if name not in made_of]
    h.check("%s: in several turns, after the cuts" % letter,
            len(set(turns)) >= 3 and s["cut"][-1] <= turns[0], (s["cut"], s["steps"]))  # fmt: skip
    nothing_kept(letter)


def lost(letter, *wanted):
    """What Home, Low, High and Roof have lost to it, as heights of the extrusion."""
    for name, height, gone in zip(("Home", "Low", "High", "Roof"), (40.0, 10.0, 13.0, 8.0), wanted, strict=True):
        found = 1600.0 * height - doc().getObject(s[name]).Shape.Volume
        h.check("%s: what %s has lost" % (letter, name), abs(found - gone * AREA) < 1e-3, (found, gone * AREA))


def a_cut():
    told("A", "cut", 40.0)
    h.check("A: built once", len(s["built"]) == 1, s["built"])
    in_turns("A")
    cut_in_turns("A")
    lost("A", 0.0, 10.0, 13.0, 8.0)


def b_new_body():
    told("B, 2", "new_body", 2.0)


def b_join():
    told("B, 3", "join", 3.0)


def two_instead():
    number("2")


def c_typed_over():
    told("C", "new_body", 2.0)


def press_ok():
    h.check("D: OK is pressed before the preview is built", not s["built"], s["built"])
    h.task_button("OK")


def d_made():
    h.check("D: OK closes the dialog", panel() is None)
    h.check("D: the distance typed last is built", {x for _turn, x in s["built"]} == {40.0}, s["built"])
    h.check("D: nothing is broken", not [o.Label for o in doc().Objects if "Invalid" in o.State])
    lost("D", 0.0, 10.0, 13.0, 8.0)


def undo():
    doc().undo()


def d_whole():
    lost("D, undone", 0.0, 0.0, 0.0, 0.0)


def press_cancel():
    h.check("E: Cancel is pressed before the preview is built", not s["built"], s["built"])
    h.task_button("Cancel")


def e_cancelled():
    from fission180 import turns

    h.check("E: Cancel closes the dialog", panel() is None)
    h.check("E: no preview is built any more", not s["built"], s["built"])
    h.check("E: nothing is left of it", {o.Name for o in doc().Objects} == s["objects"])
    h.check("E: nothing waits", not turns.waiting())
    lost("E", 0.0, 0.0, 0.0, 0.0)


def quick():
    from fission180 import proposed_operation

    proposed_operation.AT_ONCE = 1e9


def f_quick():
    from fission180 import proposed_operation

    told("F", "cut", 40.0)
    turns = set(s["asked"]) | {turn for turn, _distance in s["built"]}
    h.check("F: asked and built in one turn", s["asked"] and s["built"] and len(turns) == 1, (s["asked"], s["built"]))
    h.check("F: and cut", len(s["cut"]) == 2 and turns == set(s["cut"]), s["cut"])
    proposed_operation.AT_ONCE = 0.0


def h_again():
    told("H, 35", "cut", 35.0)
    cut_in_turns("H, 35")
    lost("H, 35", 0.0, 10.0, 13.0, 5.0)


def h_typed_over():
    told("H, typed over", "new_body", 40.0, 2.0)
    h.check("H: the first of the two was cut before", len(s["cut"]) == 1, s["cut"])
    nothing_kept("H, typed over")
    lost("H, typed over", 0.0, 0.0, 0.0, 0.0)


def ok_at_the_cut():
    h.task_button("OK")


def h_made():
    h.check("H: OK closes the dialog", panel() is None)
    h.check("H: each body is cut once: OK brings the first to its end, and cuts the second", len(s["cut"]) == 2, s["cut"])
    h.check("H: nothing is broken", not [o.Label for o in doc().Objects if "Invalid" in o.State])
    nothing_kept("H, OK")
    lost("H, OK", 0.0, 10.0, 13.0, 8.0)


def cancel_at_the_cut():
    h.task_button("Cancel")


def h_cancelled():
    h.check("H: Cancel closes the dialog", panel() is None)
    h.check("H: the second body is not cut any more", len(s["cut"]) == 1, s["cut"])
    h.check("H: nothing is left of it", {o.Name for o in doc().Objects} == s["objects"])
    nothing_kept("H, Cancel")
    lost("H, Cancel", 0.0, 0.0, 0.0, 0.0)


def cleared_at_the_cut():
    panel().clear_field("profiles")


def i_cleared():
    p = panel()
    h.check("I: the dialog is there", p is not None)
    if p is None:
        return
    h.caught_up(p)
    h.check("I: it was cleared after the first cut, and the second is not made", len(s["cut"]) == 1, s["cut"])
    h.check("I: the extrusion is gone", p.target is None and {o.Name for o in doc().Objects} == s["objects"])
    nothing_kept("I")
    lost("I", 0.0, 0.0, 0.0, 0.0)
    h.task_button("Cancel")


def typed_and_enter(text):
    def step():
        s["bodies"] = [o.Name for o in doc().Objects if o.TypeId == "PartDesign::Body"]
        del s["asked"][:], s["built"][:], s["cut"][:]
        turn = s["turn"]
        number(text)
        h.check("J, %s: nothing was asked before Enter" % text, not s["asked"] and not s["built"], (s["asked"], s["built"]))
        QtTest.QTest.keyClick(QtWidgets.QApplication.focusWidget(), QtCore.Qt.Key_Return)
        h.check("J, %s: Enter closes the dialog, in the same turn" % text, panel() is None and s["turn"] == turn)

    step.__name__ = "%s_and_enter" % text
    return step


def j_made(text, new_bodies, *wanted):
    def step():
        found = [o.Name for o in doc().Objects if o.TypeId == "PartDesign::Body" and o.Name not in s["bodies"]]
        h.check("J, %s: new bodies" % text, len(found) == new_bodies, found)
        h.check("J, %s: nothing is broken" % text, not [o.Label for o in doc().Objects if "Invalid" in o.State])
        nothing_kept("J, " + text)
        lost("J, " + text, *wanted)

    step.__name__ = "j_%s" % text
    return step


def join_picked():
    p = panel()
    at = p.operation.findData("join")
    p.operation.setCurrentIndex(at)
    p.operation.activated.emit(at)  # (as a click in the list does)
    h.check("G: the person's own", p.user_picked_operation)


def g_far():
    told("G, 40", "join", 40.0)
    in_turns("G")


def g_near():
    from fission180 import proposed_operation

    told("G, 2", "join", 2.0)
    proposed_operation.AT_ONCE = s["at_once"]
    h.task_button("Cancel")


h.run(
    "extrude_in_turns",
    [
        new_design,
        extrude_it,
        typed("40"),
        a_cut,
        typed("35"),
        h_again,
        typed("40", at_cut=two_instead),
        h_typed_over,
        typed("2"),
        b_new_body,
        typed("3"),
        b_join,
        typed("40", two_instead),
        c_typed_over,
        typed("40", press_ok),
        d_made,
        undo,
        d_whole,
        extrude_it,
        typed("40", press_cancel),
        e_cancelled,
        extrude_it,
        typed("40", at_cut=cancel_at_the_cut),
        h_cancelled,
        extrude_it,
        typed("40", at_cut=ok_at_the_cut),
        h_made,
        undo,
        d_whole,
        extrude_it,
        typed("40", at_cut=cleared_at_the_cut),
        i_cleared,
        extrude_it,
        typed_and_enter("40"),
        j_made("40", 0, 0.0, 10.0, 13.0, 8.0),
        undo,
        d_whole,
        extrude_it,
        typed_and_enter("3"),
        j_made("3", 0, 0.0, -3.0, 0.0, 0.0),
        undo,
        d_whole,
        extrude_it,
        typed_and_enter("2"),
        j_made("2", 1, 0.0, 0.0, 0.0, 0.0),
        undo,
        d_whole,
        extrude_it,
        quick,
        typed("2"),
        b_new_body,
        typed("40"),
        f_quick,
        typed("2"),
        join_picked,
        typed("40"),
        g_far,
        typed("2"),
        g_near,
    ],
    paced_by="state",
)
