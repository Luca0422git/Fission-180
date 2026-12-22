# SPDX-License-Identifier: LGPL-2.1-or-later
"""A small assembly from part files, as a person builds it, with its clicks counted and its waits
timed (the stranger's test of 2026-12-22); and a mirrored component pasted into another design.
Real input (the Data Panel, the Move and Joint dialogs, the browser's menus, keys).

A project folder with Palm (60 x 40 x 10), Finger (10 x 10 x 50) and Pad (10 x 10 x 5), and an empty
Gripper.
  A  Insert each: right-click its card > Insert into Current Design, X Distance, OK (3 clicks).
  B  J: Finger's end onto the middle of the Palm's top, OK (3 clicks, J); Pad on the Finger's
     other end the same way.
  C  The Palm made 20 high in its own file by somebody else: right-click its row > Get Latest
     (2 clicks): Finger and Pad go up with it, the joints hold.
  D  A component Bracket with its Mirror (made by script): the mirrored row, Ctrl+C, an empty
     design in front, Ctrl+V, OK: the other hand of the part stands there, drawn once.
"""

import os
import shutil
import tempfile
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import exchange_steps as x
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import joints_steps as j
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import versions_input as vi
from Fission180Tests.gui import widget_input as w

V = App.Vector
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
PARTS = {"Palm": (60, 40, 10), "Finger": (10, 10, 50), "Pad": (10, 10, 5)}
WHERE = {"Palm": 0, "Finger": 100, "Pad": 150}
s = {"clicks": 0, "started": 0.0}


def clicked(n):
    s["clicks"] += n


def gripper():
    return App.getDocument("Gripper")


def comp(label):
    return x.comp(label, gripper())


def setup():
    from fission180 import components, versions_ui

    Gui.activateWorkbench("Fission180Workbench")
    s["project"] = tempfile.mkdtemp(prefix="fission180-gripper-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    for name, size in PARTS.items():
        doc = App.newDocument(name)
        body = components.new_body_in(doc, None, name)
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = size
        doc.recompute()
        doc.saveAs(os.path.join(s["project"], name + ".FCStd"))
        Gui.getDocument(doc.Name).Modified = False
        App.closeDocument(doc.Name)
    doc = App.newDocument("Gripper")
    doc.saveAs(os.path.join(s["project"], "Gripper.FCStd"))
    Gui.getDocument("Gripper").Modified = False
    versions_ui.show_panel()
    s["started"] = time.perf_counter()


# -- A ---------------------------------------------------------------------------------------------
def insert(name):
    def step():
        cards = vi.panel_list()
        item = next(
            (cards.item(k) for k in range(cards.count()) if cards.item(k).text().startswith(name)),
            None,
        )
        if h.check("a card %s" % name, item is not None):
            cards.scrollToItem(item)
            middle = cards.visualItemRect(item).center()
            w.right_click(cards.viewport(), middle, "Insert into Current Design")
            clicked(2)

    step.__name__ = "insert_" + name
    step.done = lambda: c.component_panel() is not None
    step.done_what = "Move opened on " + name
    return step


def put(name):
    def step():
        i.type_value(c.component_panel().distance_fields[0], str(WHERE[name]))

    step.__name__ = "put_" + name
    return step


def ok():
    h.task_button("OK")
    clicked(1)


def inserted():
    for name, size in PARTS.items():
        at = WHERE[name]
        c.box_is(name + " stands there", comp(name), [at, 0, 0, at + size[0], size[1], size[2]])
    h.fit()


# -- B ---------------------------------------------------------------------------------------------
def press_j():
    from fission180 import versions_ui

    versions_ui.hide_panel()
    h.fit()
    j.press_j()


def click_at(name, *point):
    def step():
        h.click(V(*point))
        clicked(1)

    step.__name__ = "click_" + name
    return step


def finger_on():
    c.box_is("Finger stands on the Palm", comp("Finger"), [25, 15, 10, 35, 25, 60])
    h.check("one joint", len(j.joint_list()) == 1, j.joint_list())
    h.fit()


def pad_on():
    c.box_is("Pad stands on the Finger", comp("Pad"), [25, 15, 60, 35, 25, 65])
    print(
        "[Fission 180] workflow gripper: %d clicks, %.1f s"
        % (s["clicks"], time.perf_counter() - s["started"]),
        flush=True,
    )
    h.check("3 clicks a part and 3 a joint", s["clicks"] == 3 * 3 + 2 * 3, s["clicks"])
    h.shot("B-joined")


# -- C ---------------------------------------------------------------------------------------------
def palm_changed():
    """Another program saves Palm.FCStd: a copy of it is changed and put in its place."""
    path = os.path.join(s["project"], "Palm.FCStd")
    aside = os.path.join(tempfile.mkdtemp(), "Aside.FCStd")
    shutil.copy(path, aside)
    doc = App.openDocument(aside, True)
    doc.getObject("Box").Height = 20
    doc.recompute()
    doc.save()
    App.closeDocument(doc.Name)
    shutil.copy(aside, path)
    Gui.setActiveDocument("Gripper")
    App.setActiveDocument("Gripper")


def get_latest():
    t.row_menu("Palm", "Get Latest")


def followed():
    from fission180 import joints, versions_ui

    c.box_is("the Palm is 20 high", comp("Palm"), [0, 0, 0, 60, 40, 20])
    c.box_is("the Finger went up with it", comp("Finger"), [25, 15, 20, 35, 25, 70])
    c.box_is("so did the Pad", comp("Pad"), [25, 15, 70, 35, 25, 75])
    tabs = [d.Label for d in App.listDocuments().values() if versions_ui._has_views(d)]
    h.check("no tab nobody opened", tabs == ["Gripper"], tabs)
    h.check("the joints hold", all(joints.satisfied(k) for k in joints.joints(gripper())))


# -- D ---------------------------------------------------------------------------------------------
def d_make():
    from fission180 import component_pattern, components

    doc = App.newDocument("Hands")
    part = components.new_component(doc, "Bracket")
    part.Placement.Base = V(20, 0, 0)
    body = components.new_body_in(doc, part)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 30, 20, 10
    foot = components.new_component(doc, "Foot")
    components.new_body_in(doc, foot).newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    plane = [f for f in foot.Origin.OriginFeatures if f.Role == "YZ_Plane"][0]
    options = {"pattern_type": "components", "objects": [(part, "")], "plane": (plane, "")}
    component_pattern.build("mirror", options)
    doc.recompute()
    components.set_active(None, doc)
    h.fit()


def d_copy_row():
    t.click_row("Bracket (Mirror)")


def d_copy():
    h.press(QtCore.Qt.Key_C, QtCore.Qt.ControlModifier)


def d_new():
    App.newDocument("Other")


def d_paste():
    h.press(QtCore.Qt.Key_V, QtCore.Qt.ControlModifier)


d_paste.done = lambda: c.component_panel() is not None
d_paste.done_what = "Move opened on the pasted mirrored part"


def _drawn(obj):
    return obj.ViewObject.SwitchNode.whichChild.getValue() != -1


def d_pasted():
    from fission180 import components

    part = c.part("Bracket (Mirror)")
    if not h.check("the mirrored part came in", part is not None, c.labels()):
        return
    c.box_is("the other hand: X -50..-20", part, [-50, 0, 0, -20, 20, 10])
    body = components.bodies_in(App.ActiveDocument, part)[0]
    drawn = [o.Name for o in body.Group if o.isDerivedFrom("PartDesign::Feature") and _drawn(o)]
    from fission180 import view_fit

    seen = view_fit._seen(view_fit.object_box(part), Gui.ActiveDocument.ActiveView)
    h.check("it can be seen (the design was empty, the view on nothing)", seen)
    h.check("drawn once", len(drawn) == 1, drawn)
    h.shot("D-mirrored")


def cleanup():
    for name in list(App.listDocuments()):
        try:
            Gui.getDocument(name).Modified = False
        except Exception:
            pass
        App.closeDocument(name)
    App.ParamGet(PREFS).RemString("ProjectFolder")
    shutil.rmtree(s["project"], ignore_errors=True)


STEPS = [setup]
for _name in PARTS:
    STEPS += [insert(_name), put(_name), ok]
STEPS += [
    inserted,
    press_j,
    click_at("finger", 105, 5, 50),
    click_at("palm", 30, 20, 10),
    ok,
    finger_on,
    press_j,
    click_at("pad", 155, 5, 5),
    click_at("finger_end", 30, 20, 60),
    ok,
    pad_on,
    palm_changed,
    get_latest,
    followed,
    d_make,
    d_copy_row,
    d_copy,
    d_new,
    d_paste,
    d_pasted,
    ok,
    cleanup,
]

h.run("assembly_from_files", STEPS, paced_by="state")
