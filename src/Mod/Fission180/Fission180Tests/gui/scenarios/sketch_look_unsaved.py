# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch only looked at leaves the design as it was saved; what else was done while it was open still counts
as not saved (sketch_ui.still_saved took that mark off too, and closing the design then lost it without a question).

Setup (in code): two blocks, each in its body, saved. Each time: the design is saved, a sketch opened from the browser,
nothing in it changed, Finish Sketch.

  A  nothing else done: not marked as changed
  B  meanwhile a named view (the browser's), another Front of the ViewCube, a step's and the design's name given by a
     script, the eye of a body made before the sketch shut: marked as changed, each of them
  C  nothing else done, once more: not marked
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si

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


def nothing():
    pass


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


def round_of(what, act, changed, sketch="first"):
    def save():
        Gui.runCommand("Std_Save")

    save.done = lambda: not Gui.ActiveDocument.Modified
    save.done_what = "%s: the design saved" % what

    def edit():
        si.browser_double_click(s[sketch].Label)

    edit.done = lambda: h.in_sketch() is s[sketch]
    edit.done_what = "%s: the sketch open" % what

    def meanwhile():
        act()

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

    return [save, edit, meanwhile, finish, check]


h.run(
    "sketch_look_unsaved",
    si.watched(
        [setup]
        + round_of("A nothing else", nothing, False)
        + round_of("B a named view", named_view, True)
        + round_of("B another Front", front, True)
        + round_of("B a step's name", step_name, True)
        + round_of("B the design's name", design_name, True)
        + round_of("B a body hidden", eye, True, "second")
        + round_of("C nothing else", nothing, False)
        + round_of("C nothing else, the later sketch", nothing, False, "second")
    ),
    paced_by="state",
)
