# SPDX-License-Identifier: LGPL-2.1-or-later
"""A component copied into another open design (G-16) and an assembly scaled as a whole (G-50):
real input on designs made by script.

Design "From": Assembly (a 40 x 30 x 10 plate, its length the parameter Long) with Pin (a 4 mm
cube on the plate, at 5, 5, 10) and its linked copy Pin:2 (at 30, 5, 10). Design "Into": a Long
of its own, 99.

  A  From: Assembly's row, Ctrl+C. Into in front: the design's row offers Paste New; Ctrl+V:
     Assembly with everything in it, Move opens on it; X Distance 60, OK. Its plate keeps 40
     (Long_1), the timeline has its steps. Two Ctrl+Z: nothing left; two Ctrl+Y: back.
  B  Ctrl+V, Esc: the paste is taken away.
  C  From in front: Assembly's row, MODIFY > Scale: every body picked, the Entities box says
     Assembly; Non Uniform: the reason; Uniform 2: the plate 80 x 60 x 20, the pins 8 mm at twice
     the distance. Cancel: as before, no step. Again, OK: one Scale step; Ctrl+Z, Ctrl+Y.
  D  Scale opened from the timeline reads 2; 0.5 typed: half of the first size.
  E  From saved, closed and opened: the same; From closed: Ctrl+V in Into says why not.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import component_steps as cs
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import modify2_steps as m
from Fission180Tests.gui import shell_draft_steps as sd
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {"told": []}


def _box(doc, part, size):
    from fission180 import components

    body = components.new_body_in(doc, part)
    step = body.newObject("PartDesign::AdditiveBox", "Box")
    step.Length, step.Width, step.Height = size
    return step


def setup():
    from fission180 import commands, components, instances, parameters

    Gui.activateWorkbench("Fission180Workbench")
    tell = commands.tell

    def heard(text, *args, **kwargs):
        state["told"].append(text)
        return tell(text, *args, **kwargs)

    commands.tell = heard
    into = App.newDocument("Into")
    parameters.add_user(into, "Long", "mm", "99")
    doc = App.newDocument("From")
    parameters.add_user(doc, "Long", "mm", "40")
    top = components.new_component(doc, "Assembly")
    _box(doc, top, (40, 30, 10)).setExpression("Length", "Parameters.Long")
    pin = components.new_component(doc, "Pin", top)
    pin.Placement.Base = V(5, 5, 10)
    _box(doc, pin, (4, 4, 4))
    doc.recompute()
    instances.make_instance(pin).Placement.Base = V(30, 5, 10)
    doc.recompute()
    components.set_active(None, doc)
    h.fit()


def front(name):
    def show():
        Gui.setActiveDocument(name)
        App.setActiveDocument(name)
        h.fit()

    show.__name__ = "front_" + name
    return show


def boxes(shift=0.0, factor=1.0):
    """What each part's box should be: Assembly's own origin at `shift`, scaled about it."""
    parts = {
        "plate": (0, 0, 0, 40, 30, 10),
        "Pin": (5, 5, 10, 9, 9, 14),
        "Pin:2": (30, 5, 10, 34, 9, 14),
    }
    return {
        k: [factor * v + (shift if i % 3 == 0 else 0) for i, v in enumerate(box)]
        for k, box in parts.items()
    }


def check_boxes(where, shift=0.0, factor=1.0):
    from fission180 import components

    top = c.part("Assembly")
    if not h.check("%s: Assembly is there" % where, top is not None, c.labels()):
        return
    wanted = boxes(shift, factor)
    plate = components.bodies_in(App.ActiveDocument, top)[0]
    c.box_is("%s: the plate" % where, plate, wanted["plate"])
    for label in ("Pin", "Pin:2"):
        c.box_is("%s: %s" % (where, label), c.part(label), wanted[label])


# -- A ---------------------------------------------------------------------------------------------
def a_select():
    t.click_row("Assembly")


def a_copy():
    h.press(QtCore.Qt.Key_C, QtCore.Qt.ControlModifier)


def a_menu():
    entries = [e for e, _ok in t.row_menu_entries("Into")]
    h.check("the design's row offers Paste and Paste New", {"Paste", "Paste New"} <= set(entries))
    state["objects"] = len(App.ActiveDocument.Objects)


def paste():
    h.press(QtCore.Qt.Key_V, QtCore.Qt.ControlModifier)


paste.done = lambda: c.component_panel() is not None
paste.done_what = "Move/Copy opened on the paste"


def a_pasted():
    p = c.component_panel()
    if h.check("Move opens on the paste", p is not None, c.panel()):
        h.check("Assembly picked", p.options.get("components") == [c.part("Assembly")])
        c.type_value(p, "dx", "60")
    h.shot("A-pasted")


def ok():
    h.task_button("OK")


def a_placed():
    from fission180 import instances, parameters

    check_boxes("A", 60.0)
    h.check("Pin:2 still repeats Pin", instances.source_of(c.part("Pin:2")) is c.part("Pin"))
    rows = {r["name"]: r["value"] for r in parameters.user_rows(App.ActiveDocument)}
    h.check("both lengths", rows == {"Long": 99.0, "Long_1": 40.0}, rows)
    titles = cs.all_timeline_titles()
    order = [x for x in titles if x in ("Assembly", "Pin")]
    h.check("its steps are in the timeline", len(titles) == 4, titles)
    h.check("each component before its box", order == titles[::2] == ["Assembly", "Pin"], titles)
    h.check("it said an independent copy", any("independent" in x for x in state["told"]))


def undo():
    s.undo()


def redo():
    s.redo()


def a_undone():
    h.check("Undo: nothing left", len(App.ActiveDocument.Objects) == state["objects"], c.labels())


def a_redone():
    check_boxes("A redo", 60.0)


# -- B ---------------------------------------------------------------------------------------------
def b_escape():
    h.check("a second one", c.part("Assembly (1)") is not None, c.labels())
    h.press(QtCore.Qt.Key_Escape)


def b_gone():
    h.check("Esc takes the paste away", c.part("Assembly (1)") is None, c.labels())
    h.check("the first stays", c.part("Assembly") is not None)


# -- C ---------------------------------------------------------------------------------------------
def _drawn(obj):
    """True when FreeCAD draws the object now (a dialog shows and hides steps by itself)."""
    switch = obj.ViewObject.SwitchNode
    return switch.whichChild.getValue() != -1


def scale_panel():
    return m.panel_of("scale_ui", "ScalePanel")


def c_scale():
    state["titles"] = list(cs.all_timeline_titles())
    sd.modify_menu("Scale")


def c_picked():
    p = scale_panel()
    if not h.check("Scale opens on the component", p is not None):
        return
    h.check("three bodies picked", p.base is not None and len(p.members) == 2, p.members)
    h.check("Entities says Assembly", p.entities.button.text() == "Assembly")
    h.check("choose Non Uniform", b.choose(p.scale_type, "Non Uniform"))


def c_refused():
    p = scale_panel()
    text = m.message(p)
    h.check("Non Uniform: the reason", "Components" in text and "Uniform" in text, text)
    h.check("choose Uniform", b.choose(p.scale_type, "Uniform"))
    sd.type_into(p.factor.widget, "2")


def c_preview():
    check_boxes("C preview", 0.0, 2.0)
    copy = c.part("Pin:2")
    drawn = [
        o.Name
        for body in m.bodies_list()
        if body.getParentGeoFeatureGroup() is copy
        for o in body.Group
        if hasattr(o, "Shape") and o.Shape.Solids and _drawn(o)
    ]
    h.check("one solid drawn for the linked copy", len(drawn) == 1, drawn)
    h.check("no message", not m.message(scale_panel()), m.message(scale_panel()))
    h.shot("C-scaled")


def cancel():
    h.task_button("Cancel")


def c_cancelled():
    check_boxes("C cancelled")
    h.check("no step left", list(cs.all_timeline_titles()) == state["titles"])
    h.check("no hidden step left", not m.followers(), m.followers())


def c_type():
    p = scale_panel()
    if h.check("Scale open again", p is not None):
        sd.type_into(p.factor.widget, "2")


def c_done():
    check_boxes("C", 0.0, 2.0)
    titles = [x for x in cs.all_timeline_titles() if x not in state["titles"]]
    h.check("one Scale step", len(titles) == 1 and titles[0].startswith("Scale"), titles)
    state["scale"] = titles[0] if titles else "?"


def c_undone():
    check_boxes("C undo")
    h.check("no hidden step left after Undo", not m.followers(), m.followers())


def c_redone():
    check_boxes("C redo", 0.0, 2.0)


# -- D ---------------------------------------------------------------------------------------------
def d_edit():
    sd.timeline_double_click(state["scale"])


def d_type():
    p = scale_panel()
    if h.check("the dialog opens on the step", p is not None and p.editing):
        h.check("it reads 2", abs(p.factor.value() - 2.0) < 1e-9, p.factor.value())
        h.check("choose Non Uniform", b.choose(p.scale_type, "Non Uniform"))


def d_refused():
    p = scale_panel()
    h.check("Non Uniform is refused here too", "Uniform" in m.message(p), m.message(p))
    h.check("choose Uniform", b.choose(p.scale_type, "Uniform"))
    sd.type_into(p.factor.widget, "0.5")


def d_done():
    check_boxes("D", 0.0, 0.5)


# -- E ---------------------------------------------------------------------------------------------
def e_reopen():
    path = os.path.join(tempfile.mkdtemp(), "From.FCStd")
    doc = App.getDocument("From")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    App.openDocument(path)
    h.fit()


def e_reopened():
    App.ActiveDocument.recompute(None, True)
    check_boxes("E", 0.0, 0.5)
    h.check("no errors in the Report view", not sd.report_errors(), sd.report_errors())


def e_copy_close():
    h.press(QtCore.Qt.Key_C, QtCore.Qt.ControlModifier)


def e_close():
    App.closeDocument("From")
    front("Into")()
    del state["told"][:]


def e_paste():
    h.press(QtCore.Qt.Key_V, QtCore.Qt.ControlModifier)


def e_told():
    h.check("it says the design is closed", any("closed" in x for x in state["told"]), state["told"])
    h.check("nothing opened", c.panel() is None, c.panel())


h.run(
    "components_between_designs",
    t.watched(
        [
            setup,
            a_select,
            a_copy,
            front("Into"),
            a_menu,
            paste,
            a_pasted,
            ok,
            a_placed,
            undo,
            undo,
            a_undone,
            redo,
            redo,
            a_redone,
            paste,
            b_escape,
            b_gone,
            front("From"),
            a_select,
            c_scale,
            c_picked,
            c_refused,
            c_preview,
            cancel,
            c_cancelled,
            a_select,
            c_scale,
            c_type,
            ok,
            c_done,
            undo,
            c_undone,
            redo,
            c_redone,
            d_edit,
            d_type,
            d_refused,
            ok,
            d_done,
            e_reopen,
            e_reopened,
            a_select,
            e_copy_close,
            e_close,
            e_paste,
            e_told,
        ]
    ),
    paced_by="state",
)
