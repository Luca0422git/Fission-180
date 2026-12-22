# SPDX-License-Identifier: LGPL-2.1-or-later
"""Something that is no value typed in a dialog's box, then OK clicked at once: the dialog stays
open and says why, in every dialog alike (2026-12-21: some closed, the step made with the number
from before). A 4 x 3 x 1 box with a sketch on it; each dialog is opened from its command, "7 5"
typed in its first number box that shows, OK clicked with the mouse, then Cancel.

Then a Fillet with Enter pressed again while OK still computes: made once, no error (the second
one closed the dialog under the first: "QLabel already deleted", 2026-12-22), and Esc there drops
it without an error. Then Extrude and that Fillet opened with Edit Feature in the timeline's
menu: a number and Enter typed at once count, without a click in the view first."""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps

s = {}
DIALOGS = (
    "Fission180_Extrude",
    "Fission180_Revolve",
    "Fission180_Sweep",
    "Fission180_Pipe",
    "Fission180_Emboss",
    "Fission180_Move",
    "Fission180_Hole",
    "Fission180_Shell",
    "Fission180_Coil",
    "Fission180_Scale",
)


def panel():
    from fission180 import taskui

    return taskui.current()


def fields(p):
    """The dialog's number boxes that show, top to bottom."""
    from fission180 import taskui

    found, seen = [], set()

    def look(value, depth=0):
        if isinstance(value, taskui.DistanceField):
            if id(value) not in seen:
                seen.add(id(value))
                try:
                    if value.widget.isVisible() and value.widget.isEnabled():
                        found.append(value)
                except RuntimeError:
                    pass
        elif isinstance(value, dict) and depth < 3:
            for v in value.values():
                look(v, depth + 1)
        elif isinstance(value, (list, tuple)) and depth < 3:
            for v in value:
                look(v, depth + 1)

    for value in list(vars(p).values()):
        look(value)
    return sorted(found, key=lambda f: f.widget.mapToGlobal(QtCore.QPoint(0, 0)).y())


def setup():
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("WrongThenOk")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sk, 0, 0, 40, 30)
    s["pad"] = extrude.make(body, sk, {"distance": 10.0})
    top = sketch_ui.create_sketch(body, (planes["XZ_Plane"], ""))
    h.draw_rectangle(top, 60, 20, 70, 30)
    s["sketch"] = top
    App.ActiveDocument.recompute()
    h.fit()


def opened(command):
    def step():
        if panel() is not None:
            panel().reject()
        Gui.Selection.clearSelection()
        if command in ("Fission180_Move", "Fission180_Scale", "Fission180_Shell"):
            Gui.Selection.addSelection(h.body())
        elif command in ("Fission180_Extrude", "Fission180_Emboss"):
            Gui.Selection.addSelection(s["sketch"])
        Gui.runCommand(command)

    step.__name__ = "open_" + command.split("_")[1].lower()
    return step


def wrong(command):
    def step():
        p = panel()
        if p is None:
            h.check("%s opened" % command, False)
            return
        found = fields(p)
        if not h.check("%s shows a number box" % type(p).__name__, bool(found)):
            return
        field = found[0]
        spot = QtCore.QPoint(10, field.widget.height() // 2)
        QtTest.QTest.mouseClick(field.widget, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)
        QtTest.QTest.keyClick(field.widget, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClicks(field.widget, "7 5")
        h.task_button("OK")
        name = type(p).__name__
        h.check("%s stays open" % name, panel() is p and not p._closed)
        h.check("%s says why" % name, "7 5" in p.message.text(), p.message.text())

    step.__name__ = "wrong_" + command.split("_")[1].lower()
    return step


def cancel():
    p = panel()
    if p is not None:
        h.task_button("Cancel")


def fillet_open():
    Gui.Selection.clearSelection()
    pad = s["pad"]
    upright = [
        (e.BoundBox.XMin + e.BoundBox.YMin, i + 1)
        for i, e in enumerate(pad.Shape.Edges)
        if abs(e.BoundBox.ZLength - 10) < 1e-6 and e.BoundBox.XLength < 1e-6
    ]
    corner = min(upright) if "first" not in s else max(upright)  # (never the round's own edge)
    s["first"] = True
    s["steps"] = len(h.body().Group)
    Gui.Selection.addSelection(App.ActiveDocument.Name, pad.Name, "Edge%d" % corner[1])
    Gui.runCommand("Fission180_Fillet")


def meanwhile(act):
    """`act` runs once, in the middle of what OK computes (where the window looks after the
    keys)."""
    p = panel()
    real, went = p._preview, []

    def busy(*args, **kwargs):
        done = real(*args, **kwargs)
        if not went:
            went.append(act(p))
        return done

    p._preview = busy
    return p, went


def enter_twice():
    p, went = meanwhile(lambda p: p._enter())
    p._enter()
    h.check("Enter again while OK computes", len(went) == 1, went)
    h.check("the Fillet is made", panel() is None and p._accepted, (panel(), p._accepted))
    h.check("once", len(h.body().Group) == s["steps"] + 1, [o.Name for o in h.body().Group])


def esc_open():
    s["pad"] = h.body().Tip
    fillet_open()


def esc_meanwhile():
    p, went = meanwhile(lambda p: p._escape())
    p._enter()
    h.check("Esc while OK computes came through", len(went) == 1, (went, p.groups))
    h.check("Esc while OK computes: nothing is made", len(h.body().Group) == s["steps"] and panel() is None,
            ([o.Name for o in h.body().Group], panel()))


steps = [setup]
for command in DIALOGS:
    steps += [opened(command), wrong(command), cancel]


def edited(title, number, read):
    """Edit Feature on the timeline's button, then `number` and Enter from the keyboard."""

    def menu():
        hole_steps.timeline_menu(title, "Edit Feature")

    menu.done = lambda: panel() is not None
    menu.done_what = "the dialog of %s" % title

    def typed():
        for letter in number:
            h.keyboard(getattr(QtCore.Qt, "Key_" + letter))
        h.settle()
        h.keyboard(QtCore.Qt.Key_Return)
        h.settle()

    typed.done = lambda: panel() is None
    typed.done_what = "Enter closed the dialog of %s" % title

    def made():
        h.check("%s: %s typed after Edit Feature in the timeline" % (title, number), abs(read() - float(number)) < 1e-6,
                read())

    return [menu, typed, made]


def height():
    return h.body().Shape.BoundBox.ZLength


def radius():
    return min(f.Surface.Radius for f in h.body().Shape.Faces if type(f.Surface).__name__ == "Cylinder")


steps += [fillet_open, enter_twice, esc_open, esc_meanwhile]
steps += edited("Extrude 1", "12", height) + edited("Fillet 1", "3", radius)
h.run("value_box_wrong_then_ok", steps, paced_by="state")
