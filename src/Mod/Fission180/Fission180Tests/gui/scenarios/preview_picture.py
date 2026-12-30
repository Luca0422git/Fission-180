# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D view while a dialog's preview is computed over several turns (fission180/held_picture.py): it can be turned, the
bodies that wait show their old shape, and all of the new one comes at once.

Home, a block 40 x 40, its top at z 40; over it Low (z 45..55), High (z 57..70) and Roof (z 72..85), three more bodies. A
circle at z 42 is extruded: 45 goes through all three, 33 ends inside Roof, 20 inside High.

  A  33 typed: while the bodies are computed one after the other the view is turned: it draws the new camera, with the
     three bodies as they were; at the end all three are new. Nothing of it is left in the display
  B  45 typed, and 20 in the middle: the bodies are never shown with what belongs to 45
  C  33 typed, a click in the view in the middle: it finds the design whole
  C2 the same with the trigger of VR's laser (vr_pointer.py, no headset), which has gone over the old bodies before; C3 with
     the second press of a double click alone. (A 3D view in a window of its own counts as a view too)
  D  45 typed, OK in the middle: the bodies are shown as they are
  E  a new one, 33 typed, Cancel in the middle: whole bodies, also in the view
  F  a step behind Roof that fails while Roof is cut but not through: 33 typed: it is red, all else is as one recompute
     makes it; 45: it is well again; 33 and OK in the middle: red; Undo: well"""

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


def _camera():
    camera = h.view().getCameraNode()
    return camera.position.getValue().getValue(), camera.orientation.getValue().getValue()


def pull_the_trigger():
    from fission180 import in_pieces, vr_pointer

    def aim(start, at):
        laser.move(tuple(start), tuple((at - start).normalize()), 1.0)

    laser, picture, cameras = vr_pointer.Pointer(h.view()), panel()._one_preview.picture, []
    finish, own = picture.finish, _camera()

    def noted():
        cameras.append(_camera())
        finish()

    picture.finish = noted
    try:
        aim(V(100, -150, 200), V(10, 10, 85))
        h.check("C2: the laser hits the old Roof", laser.hit is not None, laser.hit)
        aim(V(300, -300, 300), V(200, 200, 60))  # (beside everything)
        going = in_pieces.going()
        laser.button("left", True)
        s["clicked"] = going, in_pieces.going(), is_now(), shown()
        laser.button("left", False)
        laser.leave()
    finally:
        picture.finish = finish
    h.check("C2: finished once, in the view's own camera", cameras == [own], (own, cameras))


def the_second_press():
    from PySide6 import QtGui, QtWidgets

    from fission180 import in_pieces

    going, gl, at = in_pieces.going(), h.gl_widget(), QtCore.QPointF(4, 4)
    kinds = QtCore.QEvent.MouseButtonDblClick, QtCore.QEvent.MouseButtonRelease
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoModifier
    for kind, held in zip(kinds, (left, QtCore.Qt.NoButton)):
        event = QtGui.QMouseEvent(kind, at, QtCore.QPointF(gl.mapToGlobal(at.toPoint())), left, held, none)
        QtWidgets.QApplication.sendEvent(gl, event)
        if kind == kinds[0]:
            s["clicked"] = going, in_pieces.going(), is_now(), shown()


def a_view_by_itself():
    from PySide6 import QtOpenGLWidgets, QtWidgets

    from fission180 import held_picture

    views = held_picture._in_a_view(QtOpenGLWidgets.QOpenGLWidget()), held_picture._in_a_view(QtWidgets.QLineEdit())
    h.check("C3: a view in a window of its own is one, a field is not", views == (True, False), views)


def clicked(letter):
    def step():
        h.caught_up(panel())
        before, after, now, picture = s["clicked"]
        h.check(letter + ": the preview was half computed", before)
        whole = not after and now == (7, 7, 8) and picture == s["33"]
        h.check(letter + ": the click finds it whole", whole, (after, now, picture))
        h.check(letter + ": the dialog goes on", panel() is not None and shown() == s["33"], shown())
        nothing_held(letter)

    step.__name__ = letter + " clicked"
    return step


def c_displays():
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


class Fussy:
    """A step that has the shape of the body it stands on, and fails while that has `Faces` faces."""

    def __init__(self, obj, of, faces):
        obj.addProperty("App::PropertyLink", "Of")
        obj.addProperty("App::PropertyInteger", "Faces")
        obj.Of, obj.Faces, obj.Proxy = of, faces, self
        obj.ViewObject.Proxy = 0

    def execute(self, obj):
        if len(obj.Of.Shape.Faces) == obj.Faces:
            raise ValueError("a body with %d faces" % obj.Faces)
        obj.Shape = obj.Of.Shape.copy()

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def fussy(name, of, faces):
    """Fussy on the body `of`, and another one on that."""
    first, then = (doc().addObject("Part::FeaturePython", name + end) for end in ("", "Behind"))
    Fussy(first, of, faces)
    Fussy(then, first, 0)
    for obj in (first, then):
        obj.ViewObject.Visibility = False
    doc().recompute()


def states():
    """What is in error, and the size of every shape there is. (A step in error keeps the last one it had.)"""
    red = [obj.Name for obj in doc().Objects if not obj.isValid()]
    shapes = {obj.Name: obj.Shape for obj in doc().Objects if getattr(obj, "Shape", None) is not None}
    return red, {name: (len(x.Faces), round(x.Area, 4)) for name, x in shapes.items() if not x.isNull() and x.Faces}


def in_one():
    """states() after one recompute of everything."""
    from fission180 import preview

    for obj in doc().Objects:
        obj.touch()
    with preview.quiet():  # (what fails is said in the Report view)
        doc().recompute()
    return states()


def fussy_there():
    fussy("Fussy", doc().Roof, 8)  # (so many Roof has at 33: neither whole, 6, nor cut through, 7)
    h.check("F: well while Roof is whole", states()[0] == [], states()[0])


def f_red():
    h.caught_up(panel())
    s["red"] = states()
    red = s["red"][0]
    h.check("F: it is red", "Fussy" in red and set(red) <= {"Fussy", "FussyBehind"}, red)
    h.check("F: all three are cut", is_now() == (7, 7, 8), is_now())
    nothing_held("F red")


def f_well():
    h.caught_up(panel())
    h.check("F: well again", states()[0] == [] and is_now() == (7, 7, 7), (states()[0], is_now()))
    behind = len(doc().FussyBehind.Shape.Faces)
    h.check("F: what stands on it too", behind == 7, behind)
    nothing_held("F well")


def f_made():
    h.check("F: OK closes the dialog", panel() is None and is_now() == (7, 7, 8), is_now())
    made, before = states(), s["red"]
    differ = [n for n in set(made[1]) | set(before[1]) if n[:5] != "Fussy" and made[1].get(n) != before[1].get(n)]
    h.check("F: red, as in the preview", made[0] == before[0] and not differ, (made[0], before[0], differ))
    nothing_held("F made")
    one = in_one()
    h.check("F: as one recompute makes it", one == made, (one, made))


def f_undone():
    h.check("F: undone: whole and well", is_now() == (6, 6, 6) and states()[0] == [], (is_now(), states()[0]))
    nothing_held("F undone")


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
        clicked("C"),
        c_displays,
        typed("45"),
        typed("33", pull_the_trigger),
        clicked("C2"),
        typed("45"),
        typed("33", the_second_press),
        clicked("C3"),
        a_view_by_itself,
        typed("45", press_ok),
        d_made,
        undo,
        undone,
        extrude_it,
        typed("33", press_cancel),
        e_cancelled,
        fussy_there,
        extrude_it,
        typed("33"),
        f_red,
        typed("45"),
        f_well,
        typed("33", press_ok),
        f_made,
        undo,
        f_undone,
        put_back,
    ],
    paced_by="state",
)
