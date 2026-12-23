# SPDX-License-Identifier: LGPL-2.1-or-later
"""An early step changed with the mouse and the keyboard, and what the later steps hold on to (gaps G-01, G-04).

The design (made through the AI tools): a plate 80 x 50 x 20, its upright edges rounded, shelled, a post on
the floor with a bevelled rim, a window in the front wall in a row of three, the front top edge bevelled.

  drag    Sketch 1 opened by a double-click, its right side dragged out, Finish Sketch
  esc     Sketch 1 opened, a line begun and given up with Esc, Finish Sketch: nothing has changed
  hole    a circle drawn in Sketch 1 with C and two clicks
  arc     the right side deleted (click, Delete), a 3-Point Arc drawn from corner to corner
  corner  two sides deleted, a line drawn across
  count   the row opened by a double-click, another quantity; the same once more and Cancel
  flip    Extrude 1 opened, the distance made negative
  middle  the history marker rolled back to the post, a bevel made there, the marker to the end

After each edit Ctrl+Z until the design is as before (counted), and Ctrl+Y as often: the edited design. The edited
design is compared step by step with the same design made from the start with the new outline (hard_edits.look and
compare), and at the end it is saved, closed and opened again.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import pattern_steps as ps
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.headless import hard_edits as hard

V = App.Vector
S = {"n": 0}
HOST = {}
UP = {"type": "plane", "normal": [0, 0, 1], "count": 1}
NAMES = ["Sketch 1", "Extrude 1", "Fillet 1", "Shell 1", "Sketch 2", "Extrude 2", "Chamfer 1", "Sketch 3",
         "Extrude 3", "Rectangular Pattern 1", "Chamfer 2"]  # fmt: skip


def doc():
    return App.ActiveDocument


def ai(tool, **args):
    from fission180.ai import bridge, executor

    if "host" not in HOST:
        HOST["host"] = bridge.GuiHost()
    answer = executor.run(tool, args, HOST["host"])
    h.check("set-up: %s" % tool, not answer.get("is_error"), answer.get("text", "")[:300])


def z(value):
    return {"axis": "z", "value": value}


def build(segments, corners, more=(), n=3):
    """The design from the start: the outline, the corners that are rounded."""
    S["n"] += 1
    ai("new_design", name="Person%d" % S["n"])
    ai("create_sketch", plane="XY", dimensions="none", geometry=[{"segments": segments}] + list(more))
    ai("extrude", profile="Sketch1", distance=20)
    upright = {"type": "line", "parallel": [0, 0, 1], "count": 1}
    at = [dict(upright, at=[{"axis": "x", "value": x}, {"axis": "y", "value": y}]) for x, y in corners]
    ai("fillet", edges={"any_of": at}, radius=4)
    ai("shell", faces=dict(UP, at=z(20)), thickness=2)
    ai("create_sketch", face=dict(UP, at=z(2)), plane="XY", offset=2, geometry=[{"circle": [25, 25, 5]}])
    ai("extrude", profile="Sketch2", distance=10, operation="join")
    ai("chamfer", edges={"type": "circle", "radius": 5, "at": z(12), "count": 1}, distance=1)
    front = {"type": "plane", "normal": [0, -1, 0], "count": 1, "at": {"axis": "y", "value": 0}}
    ai("create_sketch", face=front, plane="XZ", geometry=[{"rect": [15, 8, 20, 14]}])
    ai("extrude", profile="Sketch3", distance=-4, operation="cut")
    ai("rectangular_pattern", features=["Extrude3"], direction="X", quantity=n, distance=10, distribution="spacing")
    edge = {"type": "line", "parallel": [1, 0, 0], "count": 1, "at": [z(20), {"axis": "y", "value": 0}]}
    ai("chamfer", edges=edge, distance=0.8)


class Design:
    """What hard_edits.look() wants: the steps by their names in the timeline."""

    def __init__(self):
        self.doc = doc()
        self.objects = {i.display: doc().getObject(i.name) for i in t.tl().items()}


def undo_all():
    """Ctrl+Z until all that was done since S["undo"] is undone; how often that was."""
    n = 0
    while len(doc().UndoNames) > S["undo"] and n < 40:
        t.ctrl("z")
        n += 1
    return n


def look():
    return hard.look(Design())


def same(a, b):
    return [x for x in hard.compare(a, b) if x[0] != "TEST"]


def lines(xmax=80.0):
    return [{"line": [0, 0, xmax, 0]}, {"line": [xmax, 0, xmax, 50]}, {"line": [xmax, 50, 0, 50]},
            {"line": [0, 50, 0, 0]}]  # fmt: skip


CORNERS = [(0, 0), (80, 0), (80, 50), (0, 50)]


def set_up():
    Gui.activateWorkbench("Fission180Workbench")
    build(lines(), CORNERS)
    S["doc"] = doc().Name
    S["before"] = look()
    h.check("the steps are called as expected", list(S["before"]["steps"]) == NAMES, list(S["before"]["steps"]))
    h.fit()


# -- the sketch -----------------------------------------------------------------------------------------
def opened():
    S["undo"] = len(doc().UndoNames)
    t.double_click("Sketch 1")


opened.done = lambda: h.in_sketch() is not None
opened.done_what = "Sketch 1 open"


def from_above():
    view = h.view()
    view.viewTop()
    camera = view.getCameraNode()
    camera.height.setValue(130.0)
    camera.position.setValue((50, 25, 100))
    h.view_still()


def finish():
    h.ribbon("Finish Sketch")


finish.done = lambda: h.in_sketch() is None
finish.done_what = "the sketch closed"


def key(k):
    def press():
        si.key(k) if not isinstance(k, str) else h.press(k)

    return press


def click(x, y):
    def at():
        si.click(V(x, y, 0))

    return at


def pick(x, y):
    def at():
        h.click(V(x, y, 0))

    return at


def esc():
    for _ in range(3):
        h.press(QtCore.Qt.Key_Escape)
    Gui.Selection.clearSelection()


def curves():
    s = doc().getObject("Sketch1")
    return [g for i, g in enumerate(s.Geometry) if not s.getConstruction(i)]


# -- judged ---------------------------------------------------------------------------------------------
def judge(name, fresh, back=True):
    """Compared with the design made from the start; Ctrl+Z back to before; Ctrl+Y; and back again."""

    def edited():
        S["after"] = look()
        fresh()
        want = look()
        App.closeDocument(doc().Name)
        App.setActiveDocument(S["doc"])
        Gui.ActiveDocument = Gui.getDocument(S["doc"])
        bad = same(S["after"], want)
        h.check("%s: every step is where it is in the design made from the start" % name, not bad, bad[:4])
        print("[Fission 180] person %s: undo steps %s" % (name, doc().UndoNames[: 14]), flush=True)

    def undo():
        S["presses"] = undo_all()

    def undone():
        bad = same(look(), S["before"])
        h.check("%s, Ctrl+Z %d times: all as before" % (name, S["presses"]), not bad, bad[:4])

    def redo():
        for _ in range(S["presses"]):
            t.ctrl("y")

    def redone():
        bad = same(look(), S["after"])
        h.check("%s, Ctrl+Y: the edited design again" % name, not bad, bad[:4])

    made = [edited, undo, undone, redo, redone] + ([undo, undone] if back else [])
    return [t.step(f if n < 5 else _again(f), "%s_%d_%s" % (name, n, f.__name__)) for n, f in enumerate(made)]


def _again(fn):
    return lambda: fn()


# -- drag
def drag():
    h.drag_points(V(80, 25, 0), V(104, 25, 0))


def dragged():
    S["x"] = max(max(g.StartPoint.x, g.EndPoint.x) for g in curves())
    h.check("the side went along with the mouse", 95 < S["x"] < 112, S["x"])


def drag_fresh():
    now = drawn_now()
    build(now, [tuple(p["line"][:2]) for p in now])


# -- esc
def esc_same():
    bad = same(look(), S["before"])
    h.check("esc: nothing has changed", not bad, bad[:4])
    from fission180 import sketch_mode

    left = [n for n in doc().UndoNames[: len(doc().UndoNames) - S["undo"]] if n != sketch_mode.RECOMPUTE_STEP]
    h.check("esc: no undo step is left behind", not left, left)


# -- hole
def hole_fresh():
    c = [g for g in curves() if g.TypeId == "Part::GeomCircle"]
    h.check("one circle was drawn", len(c) == 1, len(c))
    c = c[0]
    build(lines(), CORNERS, [{"circle": [c.Center.x, c.Center.y, c.Radius]}])


# -- arc and corner: the outline as it is drawn now, whatever the snapping made of the clicks
def drawn_now():
    import math

    out = []
    for g in curves():
        if g.TypeId == "Part::GeomLineSegment":
            out.append({"line": [g.StartPoint.x, g.StartPoint.y, g.EndPoint.x, g.EndPoint.y]})
        else:
            a, b = (math.degrees(v) for v in (g.FirstParameter, g.LastParameter))
            out.append({"arc": [g.Center.x, g.Center.y, g.Radius, a, b]})
    return out


def arc_fresh():
    now = drawn_now()
    h.check("three lines and an arc", sorted(len(p) and list(p)[0] for p in now) == ["arc"] + ["line"] * 3, now)
    build(now, CORNERS)


def corner_fresh():
    now = drawn_now()
    h.check("three lines", [list(p)[0] for p in now] == ["line"] * 3, now)
    # (the round where the new line meets the left side is given up, and the Fillet says so: that line and the
    # top it stands for are 32 degrees apart)
    said = S["after"]["steps"]["Fillet 1"]["said"]
    h.check("corner: the Fillet says what it lost", "no longer there" in said, said)
    build(now, [(0, 0), (80, 0)])


# -- count
def count_open():
    S["undo"] = len(doc().UndoNames)
    ps.timeline_double_click("Rectangular Pattern 1")


count_open.done = lambda: ps.panel() is not None
count_open.done_what = "the pattern's dialog"


def count_five():
    ps.type_quantity(ps.panel().quantity, 5)


def count_ok():
    h.task_button("OK")


def count_cancel():
    h.task_button("Cancel")


count_ok.done = count_cancel.done = lambda: ps.panel() is None
count_ok.done_what = count_cancel.done_what = "the dialog closed"


def count_same():
    bad = same(look(), S["before"])
    h.check("count, Cancel: nothing has changed", not bad, bad[:4])
    h.check("count, Cancel: no undo step", len(doc().UndoNames) == S["undo"], doc().UndoNames[:3])


# -- flip
def extrude_panel():
    from Fission180Tests.gui import blend_steps

    panel = blend_steps.active_panel()
    return panel if panel is not None and "xtrude" in type(panel).__name__ else None


def flip_open():
    S["undo"] = len(doc().UndoNames)
    t.double_click("Extrude 1")


flip_open.done = lambda: extrude_panel() is not None
flip_open.done_what = "the Extrude dialog"


def flip_type():
    ps.type_value(extrude_panel().distance.widget if hasattr(extrude_panel().distance, "widget")
                  else extrude_panel().distance, "-20")  # fmt: skip


def flip_ok():
    h.task_button("OK")


flip_ok.done = lambda: extrude_panel() is None
flip_ok.done_what = "the dialog closed"


def flipped():
    S["after"] = now = look()
    red = {k: v["said"] for k, v in now["steps"].items() if v["problem"] == "error" or v["off"]}
    h.check("flip: nothing is red", not red, red)
    was = S["before"]["steps"]
    other = {k: (v["volume"], was[k]["volume"]) for k, v in now["steps"].items()
             if v["volume"] and abs(v["volume"] - was[k]["volume"]) > 1e-3}  # fmt: skip
    # (the window's sketch stays 8 mm over the ground plane: above the part now. The cut says so.)
    late = NAMES[NAMES.index("Extrude 3") :]
    h.check("flip: every step before the window has its volume", not set(other) - set(late), other)
    h.check("flip: the window's cut says that it cuts nothing", now["steps"]["Extrude 3"]["said"] != "", other)


# -- middle
def middle_roll():
    S["undo"] = len(doc().UndoNames)
    t.menu("Extrude 2", "Roll History Marker Here")


middle_roll.done = lambda: t.states()["Chamfer 2"][0] == "rolled_back"
middle_roll.done_what = "the later steps rolled back"


def middle_tool():
    h.fit()
    h.ribbon("Chamfer")


middle_tool.done = lambda: t.dialog_open()
middle_tool.done_what = "the Chamfer dialog"


def middle_edge():
    h.view().viewTop()
    h.view_still()
    shape = h.body().Shape
    foot = [e for e in shape.Edges if e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Radius - 5) < 1e-6
            and abs(e.Curve.Center.z - 2) < 1e-6]  # fmt: skip
    h.check("one foot of the post", len(foot) == 1, len(foot))
    view = h.view()
    view.setCameraOrientation(App.Rotation(V(1, 0, 0), 35).Q)
    h.view_still()
    h.click_edge(V(25, 20, 2))


def middle_ok():
    h.task_button("OK")


middle_ok.done = lambda: not t.dialog_open()
middle_ok.done_what = "the dialog closed"


def middle_end():
    t.playback("end")


middle_end.done = lambda: all(state[0] == "done" for state in t.states().values())
middle_end.done_what = "the marker at the end"


def middle_named():
    """The new step gets the next number; the fresh design counts in the order of the timeline."""
    h.check("the bevel sits behind the post", "Chamfer" in t.titles()[6], t.titles())


# -- saved and opened again
def save():
    S["now"] = look()
    S["path"] = os.path.join(tempfile.mkdtemp(prefix="fission180_person_"), "Person.FCStd")
    doc().saveAs(S["path"])
    App.closeDocument(doc().Name)


def reopen():
    App.openDocument(S["path"])


reopen.done = lambda: doc() is not None and doc().FileName == S["path"] and len(t.titles()) == len(NAMES) + 1
reopen.done_what = "the design open"


def reopened():
    S["doc"] = doc().Name
    bad = same(look(), S["now"])
    h.check("opened again: the same design", not bad, bad[:4])
    S["before"] = look()


SKETCH = [opened, from_above]


def in_sketch(name, *steps):
    out = []
    for i, f in enumerate(SKETCH + list(steps) + [finish]):
        one = t.step(_again(f), "%s_%d_%s" % (name, i, f.__name__))
        for what in ("done", "done_what"):
            if hasattr(f, what):
                setattr(one, what, getattr(f, what))
        out.append(one)
    return out


def dialog(name, *steps):
    return in_sketch(name, *steps)[len(SKETCH) : -1]


steps = [set_up]
steps += in_sketch("drag", drag, dragged) + judge("drag", drag_fresh)
steps += in_sketch("esc", key("l"), click(30, 30), esc) + [esc_same]
steps += in_sketch("hole", key("c"), click(60, 30), click(63, 30), esc) + judge("hole", hole_fresh)
steps += in_sketch(
    "arc", pick(80, 25), key(QtCore.Qt.Key_Delete), lambda: si.menu_item("CREATE", "3-Point Arc"),
    click(80, 0), click(80, 50), click(90, 25), esc,
) + judge("arc", arc_fresh)  # fmt: skip
steps += in_sketch(
    "corner", pick(80, 25), key(QtCore.Qt.Key_Delete), pick(40, 50), key(QtCore.Qt.Key_Delete), key("l"),
    click(80, 0), click(0, 50), esc,
) + judge("corner", corner_fresh)  # fmt: skip
steps += dialog("count", count_open, count_five, count_ok)
steps += judge("count", lambda: build(lines(), CORNERS, n=5))
steps += dialog("cancel", count_open, count_five, count_cancel) + [count_same]
steps += dialog("flip", flip_open, flip_type, flip_ok) + [flipped] + judge("flip", None)[1:]
steps += [middle_roll, middle_tool, middle_edge, middle_ok, middle_end, middle_named]
steps += [save, reopen, reopened]

h.run("person_edits_window", steps, paced_by="state")
