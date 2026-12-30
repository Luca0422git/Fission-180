# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch only looked at leaves the design as it was saved; what else was done while it was open still counts
as not saved (sketch_ui.still_saved took that mark off too, and closing the design then lost it without a question).

Setup (in code): two blocks, each in its body, saved. Each time: the design is saved, a sketch opened from the browser,
nothing in it changed, Finish Sketch.

  A  nothing else done: not marked as changed
  B  meanwhile a named view (the browser's), another Front of the ViewCube, a step's and the design's name given by a
     script, the eye of a body made before the sketch shut: marked as changed, each of them
  C  nothing else done, once more: not marked
  D  a circle drawn, the design saved and the circle gone again, so that only the file has it: marked, saved with Ctrl+S
     (the sketch closes for it and opens again: nothing is left to undo in it, the circle is deleted) and by a script
     with the sketch open (undone)
  E  only Ctrl+S meanwhile; a circle drawn and Ctrl+S after it: not marked, the file has it all
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import widget_input as wi

s = {}


def doc():
    return App.ActiveDocument


def setup():
    from fission180 import commands, components, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("LookUnsaved")

    def block(body, x, y):
        base = sketch_ui.create_sketch(body, (sketch_ui.origin_planes(body)["XY_Plane"], ""))
        h.draw_rectangle(base, x, y, x + 40, y + 30)
        doc().recompute()
        s["step"] = extrude.make(body, base, {"distance": 20.0})
        doc().recompute()
        return base

    first = commands.ensure_body()
    s["first"] = block(first, 0, 0)
    s["box"] = s["step"]
    s["second"] = block(components.new_body_in(doc(), None), 0, 40)
    components.activate_body(first)
    h.fit()
    doc().saveAs(os.path.join(tempfile.mkdtemp(), "look.FCStd"))


def named_view():
    from fission180 import browser_ui

    s["view"] = browser_ui.widget().new_named_view()


def front():
    from fission180 import viewcube_ui

    viewcube_ui.set_front(h.view(), doc(), "top")


def step_name():
    s["step"].Label = "Another name"


def design_name():
    doc().Label = "Another design"


def eye():
    s["box"].ViewObject.Visibility = False


def save():
    """As a script does it: a sketch stays open."""
    Gui.runCommand("Std_Save")


save.done = lambda: not Gui.ActiveDocument.Modified
save.done_what = "the design saved"


def ctrl_s():
    Gui.runCommand("Fission180_Save")


ctrl_s.done = lambda: p2.dialog("Fission180VersionDialog") is not None
ctrl_s.done_what = "Save asks what the version is"


def save_ok():
    s["written"] = os.stat(doc().FileName).st_mtime_ns
    wi.click(p2.dialog("Fission180VersionDialog").save)


def saved_and_back():
    from fission180 import design_save

    written = os.stat(doc().FileName).st_mtime_ns != s["written"]
    return written and not design_save.saving() and h.in_sketch() is s["first"]


save_ok.done = saved_and_back
save_ok.done_what = "saved, and the sketch open again"
SAVE = [ctrl_s, save_ok]


def circle():
    s["count"] = len(s["first"].Geometry)
    doc().openTransaction("Circle")
    s["first"].addGeometry(Part.Circle(App.Vector(20, 15, 0), App.Vector(0, 0, 1), 5), False)
    doc().commitTransaction()


def undo():
    Gui.runCommand("Std_Undo")


undo.done = lambda: len(s["first"].Geometry) == s["count"]
undo.done_what = "the circle undone"


def delete():
    doc().openTransaction("Delete")
    s["first"].delGeometry(s["count"])
    doc().commitTransaction()


delete.done, delete.done_what = undo.done, "the circle deleted"


def round_of(what, meanwhile, changed, sketch="first"):
    def edit():
        si.browser_double_click(s[sketch].Label)

    edit.done = lambda: h.in_sketch() is s[sketch]
    edit.done_what = "%s: the sketch open" % what

    def finish():
        h.ribbon("Finish Sketch")

    def put_away():
        from fission180 import sketch_mode, sketch_ui

        return h.in_sketch() is None and sketch_mode.current() is None and not sketch_ui._SAVED_AT_OPEN

    finish.done = put_away
    finish.done_what = "%s: the sketch closed and put away" % what

    def check():
        words = "marked as changed" if changed else "not marked as changed"
        h.check("%s: %s" % (what, words), bool(Gui.ActiveDocument.Modified) == changed)

    return [save, edit, *meanwhile, finish, check]


STEPS = (
    [setup]
    + round_of("A nothing else", [], False)
    + round_of("B a named view", [named_view], True)
    + round_of("B another Front", [front], True)
    + round_of("B a step's name", [step_name], True)
    + round_of("B the design's name", [design_name], True)
    + round_of("B a body hidden", [eye], True, "second")
    + round_of("C nothing else", [], False)
    + round_of("C nothing else, the later sketch", [], False, "second")
    + round_of("D drawn, Ctrl+S, deleted", [circle, *SAVE, delete], True)
    + round_of("D drawn, saved by a script, undone", [circle, save, undo], True)
    + round_of("E only Ctrl+S", SAVE, False)
    + round_of("E drawn, Ctrl+S", [circle, *SAVE], False)
)
watched = si.watched(STEPS)
for watching, step in zip(watched, STEPS):
    for what in ("done", "done_what"):
        if hasattr(step, what):
            setattr(watching, what, getattr(step, what))
h.run("sketch_look_unsaved", watched, paced_by="state")
