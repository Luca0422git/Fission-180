# SPDX-License-Identifier: LGPL-2.1-or-later
"""A command's dialog dragged by its title (dialog_place.py, gap G-68), with the mouse.

Block 40 x 30 x 10.
A  Extrude on the top face. A click on the title folds the dialog, a second one opens it (as
   before). Dragged 500 to the left and 100 up it stands there, not folded, higher by those 100;
   where it stood the 3D view is under the mouse again.
B  5 mm and OK work there; the next dialog (Fillet) opens at the same place.
C  Dragged far beyond the window's corner it stops inside the 3D view; the window made smaller
   and larger again: still inside, then at the same place.
D  Let go near its usual place: it stands exactly there. Dragged again, Reset to Default Layout:
   there too.
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

s = {}
GRIP = QtCore.QPoint(20, 8)


def overlay():
    from fission180 import shell

    return shell._right_overlay()


def rect():
    return overlay().geometry().getRect()


def place():
    from fission180 import dialog_place

    return dialog_place


def panel():
    from fission180 import taskui

    return taskui.current()


def title():
    """The open dialog's title (the word itself, over its bar), once it can be dragged."""
    for area in overlay().findChildren(QtWidgets.QScrollArea):
        for bar in place().titles_in(area.widget()) if area.widget() else []:
            if bar.isVisible() and bar.property("fission180Moves") and hasattr(bar, "text"):
                return bar
    return None


def ready():
    return panel() is not None and title() is not None


def closed():
    return panel() is None and not Gui.Control.activeDialog()


def step(fn, done, what, name=None):
    def run():
        fn()

    run.__name__ = name or fn.__name__
    run.done, run.done_what = done, what
    return run


def drag(dx, dy):
    bar = title()
    w.drag(bar, GRIP, bar.mapToGlobal(GRIP) + QtCore.QPoint(dx, dy))


def setup():
    from fission180 import commands, home_ui

    home_ui.new_design()
    doc = App.ActiveDocument
    body = commands.ensure_body()
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    h.draw_rectangle(sketch, 0, 0, 40, 30)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 10
    doc.recompute()
    s.update(doc=doc, body=body)
    h.fit()


def start(name, pick):
    def run():
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(s["doc"].Name, s["body"].Name, pick)
        Gui.runCommand("Fission180_" + name)

    return step(run, ready, name + "'s dialog", "open_" + name)


def fold():
    s["home"], s["boxes"] = rect(), len(visible_boxes())
    w.click(title(), GRIP)


def visible_boxes():
    return [b for b in bl.task_spinboxes() if b.isVisible()]


def folded():
    """The fold is over (while it is drawn, FreeCAD's box takes no click on its title)."""
    bar = title().parentWidget()
    return not any(c.isVisible() for c in bar.parentWidget().children()
                   if isinstance(c, QtWidgets.QWidget) and c is not bar and c.height() > 1)


def unfold():
    w.click(title(), GRIP)


def a_drag():
    x, y, wide, high = s["home"]
    s["old"] = overlay().parentWidget().mapToGlobal(QtCore.QPoint(x + wide - 60, y + high // 2))
    drag(-500, -100)


def a_there():
    x, y, wide, high = s["home"]
    h.check("A it stands where it was dragged, down to the same end", rect() == (x - 500, y - 100, wide, high + 100),
            (s["home"], rect()))
    h.check("A it is not folded", len(visible_boxes()) >= s["boxes"] > 0, (s["boxes"], len(visible_boxes())))
    under = QtWidgets.QApplication.widgetAt(s["old"])
    h.check("A the 3D view is free where it stood", under is h.gl_widget(), str(under))
    h.shot("1-dragged")
    s["there"] = rect()


def b_ok():
    bl.type_into(bl.task_spinboxes()[0], "5")
    h.task_button("OK")


def b_volume():
    h.check("B OK made 40 x 30 x 15", bl.close(s["body"].Shape.Volume, 18000.0), s["body"].Shape.Volume)


def b_next():
    h.check("B the next dialog opens there", rect() == s["there"], rect())


def view_area():
    mdi = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    corner = mdi.mapTo(overlay().parentWidget(), QtCore.QPoint(0, 0))
    return QtCore.QRect(corner, mdi.size())


def c_far():
    drag(-4000, -4000)
    h.check("C it stops at the view's corner", rect()[:2] == view_area().topLeft().toTuple(), rect())
    drag(4000, 4000)
    h.check("C and at the other one", view_area().contains(overlay().geometry()), rect())
    drag(-300, -150)
    s["there"] = rect()


def smaller():
    main = Gui.getMainWindow()
    s["size"] = main.size()
    main.resize(main.width() - 400, main.height() - 200)


def inside_smaller():
    """(FreeCAD lays its panels out a moment after the window's own change)"""
    main = Gui.getMainWindow()
    return main.width() < s["size"].width() and view_area().contains(overlay().geometry())


def larger():
    Gui.getMainWindow().resize(s["size"])


def d_near():
    x, y = s["home"][:2]
    drag(x - rect()[0] + 9, y - rect()[1] - 11)
    h.check("D let go near its usual place it is there", at_home(), (s["home"], rect()))


def at_home():
    return rect() == s["home"]


def d_open():
    drag(-400, -60)
    h.check("D dragged again", rect() != s["home"], rect())


def d_reset():
    Gui.runCommand("Fission180_ResetLayout")


def cancel():
    h.task_button("Cancel")


h.run(
    "dialog_drag",
    [
        setup,
        start("Extrude", "Pad.Face6"),
        step(fold, folded, "the dialog folded"),
        step(unfold, lambda: len(visible_boxes()) >= s["boxes"], "the dialog open"),
        a_drag,
        a_there,
        step(b_ok, closed, "the extrude made"),
        b_volume,
        start("Fillet", "Pad.Edge3"),
        b_next,
        c_far,
        step(smaller, inside_smaller, "the dialog inside the smaller window"),
        step(larger, lambda: rect() == s["there"], "the dialog at its place in the larger window"),
        d_near,
        d_open,
        step(d_reset, at_home, "the usual place"),
        step(cancel, closed, "the dialog closed"),
    ],
    paced_by="state",
)
