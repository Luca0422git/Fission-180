# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D view while a dialog's preview is computed over several turns (fission180/held_picture.py): it can be turned, the
bodies that wait show their old shape, and all of the new one comes at once.

Home, a block 40 x 40, its top at z 40; over it Low (z 45..55), High (z 57..70) and Roof (z 72..85), three more bodies. A
circle at z 42 is extruded: 45 goes through all three, 33 ends inside Roof, 20 inside High.

  A  33 typed: while the bodies are computed one after the other the view is turned: it draws the new camera, with the
     three bodies as they were; at the end all three are new. Nothing of it is left in the display
  B  45 typed, and 20 in the middle: the bodies are never shown with what belongs to 45
  C  33 typed, a click in the view in the middle: it finds the design whole
  D  45 typed, OK in the middle: the bodies are shown as they are
  E  a new one, 33 typed, Cancel in the middle: whole bodies, also in the view"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

V = App.Vector
UPPER = ("Low", "High", "Roof")
s = {"seen": [], "frames": 0, "between": None, "pieces": 0, "turned": 0}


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
    return body


def new_design():
    import Part

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("PreviewPicture").UndoMode = 1
    home = _block("Home", 0, 40.0)
    for name, z, height in (("Low", 45, 10.0), ("High", 57, 13.0), ("Roof", 72, 13.0)):
        _block(name, z, height)
    sketch = home.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 5.0), False)
    sketch.Placement = App.Placement(V(0, 0, 42), App.Rotation())
    doc().recompute()
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", home)
    h.fit()


def watch():
    """After each turn of a preview what the three bodies are and what the view shows of them is noted, and the view is
    turned a little. s["between"]: run once there, when the first of the bodies is computed."""
    from fission180 import proposed_operation, rest_in_turns

    h.gl_widget().frameSwapped.connect(_frame)
    s["was"] = proposed_operation.AT_ONCE, rest_in_turns.PIECE_S, rest_in_turns.ahead
    proposed_operation.AT_ONCE, rest_in_turns.PIECE_S = 0.0, 1e-9  # (a turn for each step)
    ahead, come_back = rest_in_turns.ahead, proposed_operation.Proposes._come_back

    def counted(*args):
        for number, _ in enumerate(ahead(*args)):
            s["pieces"] = number
            yield

    def noted(self):
        come_back(self)
        QtCore.QTimer.singleShot(0, _between)

    rest_in_turns.ahead, proposed_operation.Proposes._come_back = counted, noted


def _frame():
    s["frames"] += 1


def _between():
    from fission180 import in_pieces

    if not in_pieces.going():
        return  # (what it will be is still being asked, or all is there)
    s["seen"].append((is_now(), shown(), s["frames"]))
    turn_the_view()
    between = s["between"]
    if between is not None and s["pieces"]:
        s["between"] = None
        between()


def turn_the_view():
    s["turned"] += 1
    look = App.Rotation(V(0, 0, 1), 20 + 3 * s["turned"]) * App.Rotation(V(1, 0, 0), 60)
    h.view().setCameraOrientation(look)


def is_now():
    """How many faces each of the three has."""
    return tuple(len(doc().getObject(name).Shape.Faces) for name in UPPER)


def shown(name=None):
    """How many triangles the view draws of each of the three."""
    from pivy import coin

    found = []
    for each in UPPER if name is None else (name,):
        count = coin.SoGetPrimitiveCountAction()
        count.apply(doc().getObject(each).ViewObject.RootNode)
        found.append(count.getTriangleCount())
    return tuple(found)


def as_drawn_anew():
    """shown() when nothing is held: the triangles FreeCAD has made of each body's last step."""
    found = []
    for name in UPPER:
        tip = doc().getObject(name).Tip.ViewObject
        faces = {
            int(node.this): node
            for node in _nodes(tip.RootNode)
            if node.getTypeId().getName().getString() == "SoBrepFaceSet"
        }
        found.append(sum(1 for node in faces.values() for i in node.coordIndex.getValues() if i < 0))
    return tuple(found)


def _nodes(node):
    from pivy import coin

    yield node
    if node.isOfType(coin.SoGroup.getClassTypeId()):
        for i in range(node.getNumChildren()):
            yield from _nodes(node.getChild(i))


def displays():
    """How the displays of the three bodies and their steps are built (what holds a picture must leave nothing behind)."""
    found = {}
    for obj in (one for name in UPPER for one in [doc().getObject(name)] + doc().getObject(name).Group):
        root = obj.ViewObject.RootNode
        found[obj.Name] = [node.getTypeId().getName().getString() for node in _nodes(root)], bool(root.isNotifyEnabled())
    return found


def extrude_it():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc().getObject("Sketch"))
    Gui.runCommand("Fission180_Extrude")


def typed(text, between=None):
    def step():
        p = panel()
        if p is None:
            h.check("the dialog is open", False)
            return
        h.caught_up(p)
        s["seen"], s["between"], s["start"], s["pieces"] = [], between, shown(), 0
        w = p.distance.widget
        w.setFocus()
        QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(w, text)

    step.__name__ = "%s typed%s" % (text, ", %s" % between.__name__ if between else "")
    return step


def number(text):
    w = panel().distance.widget
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(w, text)


def nothing_held(letter):
    from fission180 import in_pieces

    h.check("%s: nothing goes on" % letter, not in_pieces.going() and s["between"] is None)
    h.check("%s: the view shows what the bodies are" % letter, shown() == as_drawn_anew(), (shown(), as_drawn_anew()))
    quiet = [name for name, (_nodes_of, notified) in displays().items() if not notified]
    h.check("%s: every display tells of its changes" % letter, not quiet, quiet)


def the_first_preview():
    h.caught_up(panel())
    h.check("20: the preview cuts two of them", is_now() == (7, 8, 6), is_now())
    nothing_held("20")
    s["20"] = shown()


def a_turned():
    h.caught_up(panel())
    states, pictures = [one[0] for one in s["seen"]], {one[1] for one in s["seen"]}
    h.check("A: the bodies change one after the other", len(set(states)) >= 2 and len(states) >= 5, sorted(set(states)))
    h.check("A: the view shows them as they were", pictures == {s["start"]}, (s["start"], pictures))
    frames = [one[2] for one in s["seen"]]
    h.check("A: and draws, turned, in between", len(set(frames)) >= 3, frames)
    h.check("A: then all of it", shown() != s["start"] and is_now() == (7, 7, 8), (shown(), is_now()))
    nothing_held("A")
    s["33"], s["displays"] = shown(), displays()


def twenty_instead():
    s["half"] = is_now()
    number("20")


def b_typed_over():
    h.caught_up(panel())
    pictures = {one[1] for one in s["seen"]}
    h.check("B: some of 45 was computed", s["half"] != (7, 8, 6) and len(s["seen"]) >= 3, (s["half"], len(s["seen"])))
    h.check("B: and nothing of it shown", pictures == {s["33"]}, (s["33"], pictures))
    h.check("B: then 20", shown() == s["20"] and is_now() == (7, 8, 6), (shown(), s["20"], is_now()))
    nothing_held("B")


def click_in_the_view():
    from fission180 import in_pieces

    going = in_pieces.going()
    QtTest.QTest.mousePress(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(4, 4))
    s["clicked"] = going, in_pieces.going(), is_now(), shown()
    QtTest.QTest.mouseRelease(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(4, 4))


def c_clicked():
    h.caught_up(panel())
    before, after, now, picture = s["clicked"]
    h.check("C: the preview was half computed", before)
    h.check("C: the click finds it whole", not after and now == (7, 7, 8) and picture == s["33"], (after, now, picture))
    h.check("C: the dialog goes on", panel() is not None and shown() == s["33"], shown())
    nothing_held("C")
    now = displays()
    h.check("C: the displays are built as at the end of A", now == s["displays"], [
        (name, [k for k in now.get(name, [[]])[0] if k not in was[0]], len(now.get(name, [[]])[0]), len(was[0]))
        for name, was in s["displays"].items() if now.get(name) != was])  # fmt: skip


def press_ok():
    h.task_button("OK")


def d_made():
    h.check("D: OK closes the dialog", panel() is None)
    h.check("D: all three are cut through", is_now() == (7, 7, 7), is_now())
    nothing_held("D")


def undo():
    doc().undo()


def undone():
    h.check("undone: whole again", is_now() == (6, 6, 6), is_now())
    s["whole"] = shown()
    nothing_held("undone")


def press_cancel():
    s["half"] = is_now()
    h.task_button("Cancel")


def e_cancelled():
    h.check("E: Cancel closes the dialog", panel() is None)
    h.check("E: some of it was computed", s["half"] != (6, 6, 6), s["half"])
    h.check("E: whole again, in the view too", is_now() == (6, 6, 6) and shown() == s["whole"], (is_now(), shown()))
    nothing_held("E")


def put_back():
    from fission180 import proposed_operation, rest_in_turns

    proposed_operation.AT_ONCE, rest_in_turns.PIECE_S, rest_in_turns.ahead = s["was"]
    h.gl_widget().frameSwapped.disconnect(_frame)


h.run(
    "preview_picture",
    [
        new_design,
        watch,
        extrude_it,
        typed("20"),
        the_first_preview,
        typed("33"),
        a_turned,
        typed("45", twenty_instead),
        b_typed_over,
        typed("33", click_in_the_view),
        c_clicked,
        typed("45", press_ok),
        d_made,
        undo,
        undone,
        extrude_it,
        typed("33", press_cancel),
        e_cancelled,
        put_back,
    ],
    paced_by="state",
)
