# SPDX-License-Identifier: LGPL-2.1-or-later
"""Menu entries that had no test that clicks them (gaps G-11, G-88, G-90, G-91), with real clicks.

A round Post and a flat Plate at the root, a component Wall with a Ball in it, an empty component
Spare; on the Plate a canvas beside it, a decal and a joint origin.
  D1 Right-click Post > Display Detail Control: Adaptive is ticked; Fixed: High: it is drawn with
     more triangles, Plate as before, ticked in the menu, one undo step; Undo: as before.
  D2 Right-click Wall > ... > Fixed: Low: the Ball in it has fewer; a step added to the Ball is
     drawn the same way. High on the Ball itself wins; Medium on Wall is for the Ball again.
  D3 Spare has no body: the entry is greyed.
  D4 Saved, closed and opened: drawn as before the save.
  A1 Right-click the design's row > Appearance: a look clicked goes on every body, one
     undo step.
  F1 SELECT > Selection Filters > Canvases, Joint Origins unticked: a click on one selects nothing;
     ticked again it is selected. A click on the decal selects the face it lies on; with Body
     Faces off the decal itself, its browser row too; with Decals off as well, nothing.
  S1 SELECT > Selection Priority > Select Component Priority: a click on the Ball selects Wall.
     SELECT > Selection Tools > Invert Selection, Select By Size, Select By Boundary: each works.
  F2 The same for a decal on a box in a component Case, moved and turned after the decal was laid, and
     for a click on Case's copy: the decal, its row lit.
  K1 In a sketch, a line selected, right-click > Fix/Unfix: it is fixed; again: it is free.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import selection_input as sel
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import text_input
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
s = {}
DETAIL = "Display Detail Control"


def doc():
    return App.ActiveDocument


def named(label):
    return [o for o in doc().Objects if o.Label == label][0]


def triangles(label):
    """How many triangles the 3D view draws the body's end with."""
    from pivy import coin

    look = coin.SoSearchAction()
    look.setInterest(coin.SoSearchAction.ALL)
    look.setSearchingAll(True)
    look.setType(coin.SoType.fromName("SoBrepFaceSet"))
    look.apply(named(label).Tip.ViewObject.RootNode)
    paths = look.getPaths()
    counts = [paths[i].getTail().coordIndex.getNum() // 4 for i in range(paths.getLength())]
    return max(counts or [0])


def primitive(body, kind, **options):
    from fission180 import primitives

    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    step = primitives.make(kind, (plane, ""), options)
    doc().recompute()
    return step


def setup():
    Gui.runCommand("Std_New")
    d = doc()
    d.openTransaction("setup")
    from fission180 import components, decal, insert, sketch_ui

    s["folder"] = tempfile.mkdtemp(prefix="fission180-menus-")
    picture = os.path.join(s["folder"], "picture.png")
    image = QtGui.QImage(60, 40, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor("#d04020"))
    image.save(picture)
    s["picture"] = picture
    plate = k.add_box(None, (0, 0, 60, 40), 10)
    plate.Label = "Plate"
    post = components.new_body_in(d, None)
    primitive(post, "cylinder", x=0, y=80, diameter=40, height=30, operation="new_body")
    post.Label = "Post"
    wall = k.new_component("Wall", at=(120, 0, 0))
    ball = components.new_body_in(d, wall)
    primitive(ball, "sphere", x=0, y=0, diameter=40, operation="new_body")
    ball.Label = "Ball"
    k.new_component("Spare")
    face = [
        "Face%d" % n
        for n, f in enumerate(plate.Shape.Faces, 1)
        if f.BoundBox.ZMin > 9.99 and f.BoundBox.ZLength < 1e-6
    ][0]
    decal.make(plate, face, V(12, 10, 10), picture, (60, 40)).Label = "Sticker"
    place = App.Placement(V(0, -60, 0), App.Rotation())
    insert.make_canvas(d, picture, (60, 40), place, (45, 30), label="Photo")
    sketch = sketch_ui.create_sketch(plate, (plate.Tip, face))
    import Part

    sketch.Label = "Lines"
    sketch.addGeometry(Part.LineSegment(V(10, 30, 0), V(50, 30, 0)))
    d.recompute()
    d.commitTransaction()
    k.settle_design()
    h.fit()


# == Display Detail Control =======================================================================
def ticks(label):
    """{the submenu's entry: ticked}, read by opening it."""
    tree, pos = t.row_point(label)
    found = {}

    def read(menu):
        action = h.find_entry(menu, DETAIL)
        h.check("the menu of %s has %s" % (label, DETAIL), action is not None)
        if action is None or not action.isEnabled():
            found["enabled"] = False
            found["why"] = action.toolTip() if action is not None else ""
            return
        h.light_entry(menu, action)
        sub = h.submenu(menu, action)
        h.wait_for(lambda: sub is not None and sub.isVisible(), "the submenu to open")
        found.update({a.text(): a.isChecked() for a in sub.actions() if not a.isSeparator()})

    h.choose_from(
        lambda: w._open_menu(tree.viewport(), pos), [], "the menu of " + label, False, read
    )
    return found


def detail(label, entry):
    tree, pos = t.row_point(label)
    result = w.right_click_sub(tree.viewport(), pos, DETAIL, entry)
    h.check("%s > %s > %s" % (label, DETAIL, entry), result["ok"], result)


def ticked(label):
    return [text for text, on in ticks(label).items() if on]


def d1_before():
    s["post"], s["plate"], s["ball"] = triangles("Post"), triangles("Plate"), triangles("Ball")
    h.check("D1 drawn", s["post"] > 20 and s["plate"] == 12 and s["ball"] > 50, s)
    found = ticked("Post")
    h.check("D1 Adaptive is ticked", found == ["Adaptive"], found)


def d1_high():
    s["undo"] = doc().UndoCount
    detail("Post", "Fixed: High")


def d1_done():
    h.check("D1 far more triangles", triangles("Post") > 2 * s["post"], triangles("Post"))
    h.check("D1 the others as before", triangles("Ball") == s["ball"], triangles("Ball"))
    h.check("D1 one undo step", doc().UndoCount == s["undo"] + 1, doc().UndoCount)
    h.check("D1 it is ticked", ticked("Post") == ["Fixed: High"], ticked("Post"))
    h.shot("D1-high")
    t.undo()


def d1_undone():
    h.check("D1 Undo: as before", triangles("Post") == s["post"], (triangles("Post"), s["post"]))
    h.check("D1 ... in the menu too", ticked("Post") == ["Adaptive"], ticked("Post"))
    t.redo()


def d1_redone():
    h.check("D1 Redo: finer again", triangles("Post") > 2 * s["post"], triangles("Post"))


def d2_low():
    detail("Wall", "Fixed: Low")


def d2_step():
    s["low"] = triangles("Ball")
    h.check("D2 the ball in it has fewer", s["low"] < s["ball"], (s["low"], s["ball"]))
    d = doc()
    d.openTransaction("a step")
    primitive(named("Ball"), "cylinder", diameter=10, height=30, operation="join")
    d.commitTransaction()


def d2_new_step():
    tip = named("Ball").Tip
    h.check("D2 a new step is drawn the same way", tip.ViewObject.Deviation == 1.0, tip.Label)
    h.shot("D2-low")
    detail("Ball", "Fixed: High")


def d2_own():
    s["fine"] = triangles("Ball")
    h.check("D2 its own choice wins", s["fine"] > 3 * s["low"], (s["fine"], s["low"]))
    detail("Wall", "Fixed: Medium")


def d2_component():
    now = triangles("Ball")
    h.check("D2 Wall's new choice is for it again", s["low"] < now < s["fine"], now)
    h.check("D2 ... ticked on its own row", ticked("Ball") == ["Fixed: Medium"], ticked("Ball"))
    s["medium"] = now


def d3_empty():
    found = ticks("Spare")
    h.check("D3 greyed for an empty component", found.get("enabled") is False, found)
    h.check("D3 ... with the reason", "no body" in found.get("why", ""), found)


def d4_reopen():
    s["post_high"] = triangles("Post")
    path = os.path.join(s["folder"], "Menus.FCStd")
    doc().saveAs(path)
    App.closeDocument(doc().Name)
    App.openDocument(path)


def d4_opened():
    h.check("D4 opened: Post", triangles("Post") == s["post_high"], triangles("Post"))
    h.check("D4 opened: Ball", triangles("Ball") == s["medium"], triangles("Ball"))
    h.check("D4 ticked", ticked("Post") == ["Fixed: High"], ticked("Post"))
    detail("Post", "Adaptive")


def d4_adaptive():
    now = triangles("Post")
    h.check("D4 Adaptive: as at the start", now == s["post"], (now, s["post"]))


# == the design's own row =========================================================================
def panel():
    from fission180 import taskui

    return taskui.current()


def a1_appearance():
    t.row_menu(t.labels()[0], "Appearance")


def a1_open():
    p = panel()
    h.check("A1 the Appearance dialog opened", p is not None and "ppearance" in p.title, p)
    s["undo"] = doc().UndoCount
    item = p.library.item(1)
    s["look"] = item.text()
    w.click(p.library.viewport(), p.library.visualItemRect(item).center())


def a1_look():
    h.task_button("OK")


def looks():
    from fission180 import appearance

    found = [appearance.effective(named(label)) or {} for label in ("Plate", "Post", "Ball")]
    return [look.get("label") for look in found]


def a1_done():
    h.check("A1 every body has the look", looks() == [s["look"]] * 3, (s["look"], looks()))
    h.check("A1 one undo step", doc().UndoCount == s["undo"] + 1, (s["undo"], doc().UndoCount))
    h.shot("A1-appearance")
    t.undo()


def a1_undone():
    h.check("A1 Undo takes it from each", s["look"] not in looks(), looks())


def _selected():
    from fission180 import selection_tools_ui

    return selection_tools_ui._selected()


def names():
    return sorted("%s%s" % (o.Label, "." + e if e else "") for o, e in _selected())


# == the filters ==================================================================================
WHERE = {"Canvases": V(8, -52, 0)}
WHAT = {"Canvases": "Photo", "Joint Origins": "Joint Origin 1"}
ON_DECAL = V(12, 10, 10)


def f1_origin():
    """A joint origin on the Plate's top, by the Joint Origin command."""
    Gui.Selection.clearSelection()
    h.fit()
    Gui.runCommand("Fission180_JointOrigin")


def f1_place():
    h.click(k.face_point(named("Plate"), (0, 0, 1)))


def f1_ok():
    h.task_button("OK")


def f1_ready():
    from fission180 import joints

    found = joints.joint_origins(doc())
    h.check("F1 a joint origin is there", len(found) == 1, found)
    s["origin"] = found[0].getGlobalPlacement().multVec(V(0, 0, 5)) if found else V(0, 0, 0)
    Gui.Selection.clearSelection()


def filter_steps(kind):
    def spot():
        return WHERE.get(kind) or s["origin"]

    def off():
        result = sel.choose_select(["Selection Filters", kind])
        h.check("F1 %s could be clicked" % kind, result["ok"], result)
        h.click(spot())

    def refused():
        found = [n for n in names() if n.startswith(WHAT[kind])]
        h.check("F1 %s off: a click takes none" % kind, not found, names())
        h.click_empty()
        result = sel.choose_select(["Selection Filters", kind])
        h.check("F1 %s on again" % kind, result["ok"], result)
        h.click(spot())

    def taken():
        found = [n.split(".")[0] for n in names()]
        h.check("F1 %s on: it is selected" % kind, found == [WHAT[kind]], names())
        h.click_empty()

    out = []
    for fn in (off, refused, taken):
        fn.__name__ = "f1_%s_%s" % (kind.lower().replace(" ", "_"), fn.__name__)
        out.append(fn)
    return out


def f1_decal():
    h.click(ON_DECAL)


def f1_decal_face():
    h.check("F1 a click on the decal: its face", names() == ["Extrude.Face6"], names())
    h.click_empty()
    result = sel.choose_select(["Selection Filters", "Body Faces"])
    h.check("F1 faces off", result["ok"], result)
    h.click(ON_DECAL)


def f1_decal_itself():
    h.check("F1 faces off: the decal itself", names() == ["Sticker"], names())
    h.check("F1 ... its row in the browser", t.selected_rows() == ["Sticker"], t.selected_rows())
    h.click(V(45, 10, 10))


def f1_decal_beside():
    h.check("F1 beside the picture: nothing", "Sticker" not in names(), names())
    result = sel.choose_select(["Selection Filters", "Decals"])
    h.check("F1 Decals clicked", result["ok"], result)
    h.click(ON_DECAL)


def f1_decal_off():
    h.check("F1 Decals off too: nothing", names() == [], names())
    for kind in ("Decals", "Body Faces"):
        result = sel.choose_select(["Selection Filters", kind])
        h.check("F1 %s on again" % kind, result["ok"], result)


# == SELECT: priority and tools ===================================================================
def s1_priority():
    result = sel.choose_select(["Selection Priority", "Select Component Priority"])
    h.check("S1 Select Component Priority clicked", result["ok"], result)
    h.click(V(120, 0, 20))


def s1_component():
    h.check("S1 a click on the Ball selects Wall", names() == ["Wall"], names())
    sel.choose_select(["Selection Priority", "Select Component Priority"])
    h.click_empty()
    t.click_row("Plate")


def s1_invert():
    result = sel.choose_select(["Selection Tools", "Invert Selection"])
    h.check("S1 Invert Selection clicked", result["ok"], result)


def s1_inverted():
    h.check("S1 the others are selected", names() == ["Ball", "Post"], names())
    result = sel.choose_select(["Selection Tools", "Select By Size"])
    h.check("S1 Select By Size clicked", result["ok"], result)


def s1_size():
    h.check("S1 its dialog is open", panel() is not None and panel().title == "Select By Size")
    h.keyboard(QtCore.Qt.Key_Escape)


def s1_boundary():
    result = sel.choose_select(["Selection Tools", "Select By Boundary"])
    h.check("S1 Select By Boundary clicked", result["ok"], result)


def s1_boundary_open():
    h.check("S1 its dialog too", panel() is not None and panel().title == "Select By Boundary")
    h.keyboard(QtCore.Qt.Key_Escape)


# == Fix/Unfix in the sketch's right-click list ===================================================
def k1_edit():
    h.click_empty()
    h.check("K1 the sketch opens", t.double_click_row("Lines") is not False)


def fixed():
    return len([c for c in named("Lines").Constraints if c.Type == "Block"])


def k1_pick():
    h.fit(iso=False)
    h.click(V(30, 30, 10))


def k1_menu():
    chosen = [e for one in Gui.Selection.getSelectionEx() for e in one.SubElementNames]
    h.check("K1 the line is selected", chosen == ["Edge1"], chosen)
    h.click(V(50, 5, 10), button=QtCore.Qt.RightButton)
    h.wait_for(lambda: si.marking_menu() is not None, "the marking menu to open")
    text_input.marking_list_click("Fix/Unfix")


def k1_fixed():
    h.check("K1 the line is fixed", fixed() == 1, named("Lines").Constraints)
    h.shot("K1-fixed")
    h.keyboard(QtCore.Qt.Key_Escape)


# == a decal in a component =======================================================================
def f2_case():
    Gui.ActiveDocument.resetEdit()
    d = doc()
    from fission180 import decal, instances

    d.openTransaction("a case")
    case = k.new_component("Case")
    box = k.add_box(case, (0, 0, 40, 30), 10)
    box.Label = "Lid"
    face = [
        "Face%d" % n
        for n, f in enumerate(box.Shape.Faces, 1)
        if f.BoundBox.ZMin > 9.99 and f.BoundBox.ZLength < 1e-6
    ][0]
    label = decal.make(box, face, V(10, 10, 10), s["picture"], (60, 40))
    label.Label = "Badge"
    turned = App.Rotation(V(0, 0, 1), 90)
    case.Placement = App.Placement(V(-60, 100, 0), turned)
    copy = instances.make_instance(case, placement=App.Placement(V(-60, 200, 0), turned))
    d.recompute()
    d.commitTransaction()
    k.settle_design()
    Gui.Selection.clearSelection()
    s["on case"] = case.Placement.multVec(V(10, 10, 10))
    s["on copy"] = copy.Placement.multVec(V(10, 10, 10))
    result = sel.choose_select(["Selection Filters", "Body Faces"])
    h.check("F2 faces off", result["ok"], result)
    h.click(s["on case"])


def f2_there():
    found = [n.split(".")[0] for n in names()]
    h.check("F2 in the component: its decal", found == ["Badge"], names())
    rows = t.selected_rows()  # (listed under Case and under its copy)
    h.check("F2 ... its rows in the browser", rows == ["Badge", "Badge"], rows)
    h.click_empty()
    h.check("F2 cleared", names() == [], names())
    h.click(s["on copy"])


def f2_copy():
    found = [n.split(".")[0] for n in names()]
    h.check("F2 on the copy: the decal", found == ["Badge"], names())
    result = sel.choose_select(["Selection Filters", "Body Faces"])
    h.check("F2 faces on again", result["ok"], result)


def end():
    Gui.ActiveDocument.resetEdit()
    shutil.rmtree(s["folder"], ignore_errors=True)
    t.no_popups("K1")


STEPS = [
    setup,
    d1_before,
    d1_high,
    d1_done,
    d1_undone,
    d1_redone,
    d2_low,
    d2_step,
    d2_new_step,
    d2_own,
    d2_component,
    d3_empty,
    d4_reopen,
    d4_opened,
    d4_adaptive,
    a1_appearance,
    a1_open,
    a1_look,
    a1_done,
    a1_undone,
    f1_origin,
    f1_place,
    f1_ok,
    f1_ready,
]
for one in ("Canvases", "Joint Origins"):
    STEPS += filter_steps(one)
STEPS += [
    f1_decal,
    f1_decal_face,
    f1_decal_itself,
    f1_decal_beside,
    f1_decal_off,
    s1_priority,
    s1_component,
    s1_invert,
    s1_inverted,
    s1_size,
    s1_boundary,
    s1_boundary_open,
    k1_edit,
    k1_pick,
    k1_menu,
    k1_fixed,
    f2_case,
    f2_there,
    f2_copy,
    end,
]

h.run("menus_by_clicks", STEPS, paced_by="state")
