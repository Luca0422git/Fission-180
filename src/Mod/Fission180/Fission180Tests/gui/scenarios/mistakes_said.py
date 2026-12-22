# SPDX-License-Identifier: LGPL-2.1-or-later
"""Mistakes of a first hour: each is said in plain words, in one place, and nothing is lost.

A  A new design with nothing in it: a tool's dialog opens and waits (Fusion) and says what to make
   first, Extrude, Revolve, Move, Combine, Trim... alike; a drawing's and a study's command say
   where they work.
B  A cut that would take the whole part away is refused in the dialog; OK keeps it open.
C  80 mm typed for a fillet and OK at once: the largest that fits is made, and that is said.
D  The sketch of an extrude deleted: which step cannot be built now, and that Ctrl+Z brings it
   back; Ctrl+Z does.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h

s = {"told": []}


def told():
    return s["told"][-1] if s["told"] else ""


def panel():
    from fission180 import taskui

    return taskui.current()


def closed():
    return panel() is None and not Gui.Control.activeDialog()


def start(name):
    """As a ribbon button, a key and the S box start a command."""
    from fission180 import commands

    s["told"].clear()
    if commands.make_way_for("Fission180_" + name):
        Gui.runCommand("Fission180_" + name)


def cancel():
    h.task_button("Cancel")


cancel.done = closed
cancel.done_what = "the dialog closed"


def opens(name, pick=None):
    def step():
        Gui.Selection.clearSelection()
        if pick:
            Gui.Selection.addSelection(s["doc"].Name, s["body"].Name, pick)
        start(name)

    step.__name__ = "open_" + name
    step.done = lambda: panel() is not None
    step.done_what = name + "'s dialog"
    return step


def types(text):
    def step():
        bl.type_into(bl.task_spinboxes()[0], text)

    step.__name__ = "type_" + text.lstrip("-")
    return step


def setup():
    from fission180 import commands, home_ui

    tell = commands.tell
    commands.tell = lambda text: (s["told"].append(text), tell(text))[1]
    home_ui.new_design()


def a_extrude():
    h.check("A Extrude: a sketch first", "Create a sketch first" in panel().message.text(), panel().message.text())


def first(name, words):
    """`name` opens, and its message line says `words`; then Cancel."""
    said = lambda: panel().message.text() if panel() is not None else ""

    def look():
        h.check("A %s opens and says what to make first" % name, words in said(), said())
        cancel()

    look.__name__ = "a_said_" + name
    look.done, look.done_what = closed, "the dialog closed"
    return [opens(name), look]


def a_others():
    for name, words in (
        ("DrawingBaseView", "File > New Drawing"),
        ("SimLoads", "SIMULATION"),
    ):
        start(name)
        h.check("A %s says what is missing" % name, words in told(), told())
        h.check("A %s opens no dialog" % name, closed())


def box():
    doc = App.ActiveDocument
    body = next(o for o in doc.Objects if o.TypeId == "PartDesign::Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    h.draw_rectangle(sketch, 0, 0, 40, 30)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 10
    doc.recompute()
    doc.clearUndos()
    s.update(doc=doc, body=body, sketch=sketch)
    h.fit()


def press_ok():
    h.task_button("OK")


def type_and_ok():
    bl.type_into(bl.task_spinboxes()[0], "80")
    h.task_button("OK")


def refused():
    return bool(told())


def b_said():
    words = "This cut would remove the whole body"
    h.check("B the dialog says it", words in panel().message.text(), panel().message.text())
    h.check("B and next to the pointer, once", sum(words in t for t in s["told"]) == 1, s["told"])


def b_kept():
    h.check("B Cancel: the part is there", bl.close(s["body"].Shape.Volume, 12000.0), s["body"].Shape.Volume)


def c_said():
    h.check("C the size that was made is said", told() == "80 mm does not fit: limited to 10.00 mm.", s["told"])
    s["told"].clear()


def undo():
    Gui.runCommand("Std_Undo")


def whole():
    return bl.close(s["body"].Shape.Volume, 12000.0) if not s["body"].Shape.isNull() else False


def d_delete():
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(s["doc"].Name, s["sketch"].Name)
    start("Delete")


def d_said():
    h.check("D what cannot be built now, and the way back",
            told() == "Extrude 1 cannot be built without Sketch 1 (red in the timeline). "
            "Ctrl+Z brings it back.", s["told"])


def d_back():
    h.check("D Ctrl+Z: the part is back", whole())


def step(fn, done, what, name=None):
    """`fn` as a step of its own that ends when done()."""

    def run():
        fn()

    run.__name__ = name or fn.__name__
    run.done, run.done_what = done, what
    return run


h.run(
    "mistakes_said",
    [
        setup,
        opens("Extrude"),
        a_extrude,
        cancel,
        *first("Revolve", "Create a sketch first"),
        *first("Loft", "Create a sketch first"),
        *first("Sweep", "Create a sketch first"),
        *first("Pipe", "Create a sketch first"),
        *first("Rib", "Create a sketch first"),
        *first("Move", "Make a body first"),
        *first("SurfaceOffset", "Make a body first"),
        *first("Combine", "Make two bodies first"),
        *first("Flange", "Create a sketch first"),
        *first("Trim", "Make a surface first"),
        a_others,
        box,
        opens("Extrude", "Pad.Face6"),
        types("-50"),
        step(press_ok, refused, "a reason", "b_ok"),
        b_said,
        cancel,
        b_kept,
        opens("Fillet", "Pad.Edge3"),
        step(type_and_ok, closed, "the fillet made", "c_ok"),
        c_said,
        step(undo, whole, "the fillet undone", "c_undo"),
        step(d_delete, refused, "a sentence", "d_delete"),
        d_said,
        step(undo, whole, "the part back", "d_undo"),
        d_back,
    ],
    paced_by="state",
    check_errors_each_step=False,
)
