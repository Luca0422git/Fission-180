# SPDX-License-Identifier: LGPL-2.1-or-later
"""The three differences from Fusion the timeline and browser bug hunt left (2026-12-18), only
real input for what is tested.

  O  The design's Origin stays at the top of the browser. A box "Body1" at the root and a
     component A with a block (set-up through the modules). Body1's row > Move to Component >
     A: the root still shows its Origin (it went with the body: the root's Origin was a root
     body's); Undo: the body back, no extra body; Redo; saved and opened again: the Origin is
     there, the design not marked as changed, nothing left to recompute. Body1's row > Move to Component > the root,
     then Delete on its row: the Origin stays. A new design with one box, Create Components
     from Bodies on its row: the Origin stays. A design saved with all its bodies in
     components (made through the modules, as before this fix) opened: its Origin is there,
     the design not marked as changed, nothing left to recompute.
  S  A Hardware part (an M3 screw in a plate's three holes, set-up through the modules):
     Suppress Features is greyed on its component's step, and pointing at it says why (its
     Hardware step takes the part out); that entry of the Hardware step itself suppresses
     the screws, all three (the two in the other holes stayed: an occurrence kept its last
     shape when its original's steps were suppressed); Undo, Redo; Unsuppress brings them
     back.
  H  The marker never stands between the part's component step and its Hardware step:
     dragged there, it goes after the Hardware step (the screws stay); Roll History Marker
     Here on the component step: after the Hardware step too; one step back from the end
     (the playback's Previous) puts it before both, and the screws (all three) are hidden,
     not left in their holes; Next: back. Found on the way: the marker dragged before the
     joints (only joints after it), Go to End did nothing; now it goes to the end.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

V = App.Vector
S = {}
SCREW = "M3 x 12 Socket Head Cap Screw"


def doc():
    return App.ActiveDocument


def obj(key):
    return doc().getObject(S[key]) if S.get(key) else None


def root_rows():
    """The rows right under the design's own row of the browser."""
    return t.children(doc().Label) or []


def all_bodies():
    from fission180 import components

    return components.of_type(doc(), components.BODY)


def modified():
    return bool(Gui.getDocument(doc().Name).Modified)


def reopen(name):
    path = os.path.join(tempfile.mkdtemp(prefix="fission180_gaps_"), name + ".FCStd")
    doc().saveAs(path)
    App.closeDocument(doc().Name)
    App.openDocument(path)
    h.fit()


def move_row(label, target):
    tree, pos = t.row_point(label)
    ok = pos is not None and w.right_click_sub(tree.viewport(), pos, "Move to Component", target)
    h.check("O %s's menu > Move to Component > %s" % (label, target), ok)


def origin_shown(what, listed=False):
    """The root's Origin row; ``listed``: a body is listed at the root (else none is: the
    body that holds the Origin is empty, not listed)."""
    rows = root_rows()
    h.check("O %s: the root shows the design's Origin" % what, "Origin" in rows, rows)
    h.check("O %s: bodies listed at the root" % what, ("Bodies" in rows) == listed, rows)


# -- O ------------------------------------------------------------------------------------------
def o_setup():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("RootOrigin")
    body = k.add_box(None, (0, 0, 20, 20), 10)
    a = k.new_component("A")
    k.add_box(a, (40, 0, 60, 20), 10)
    k.settle_design()
    S.update(r=body.Name, r_label=body.Label)
    h.fit()


def o_move():
    h.check("O the root shows the design's Origin", "Origin" in root_rows(), root_rows())
    move_row(S["r_label"], "A")


o_move.done = lambda: k.container_label(obj("r")) == "A"
o_move.done_what = "the body is in A"


def o_moved():
    h.check("O the body is in A", k.container_label(obj("r")) == "A")
    origin_shown("its only body moved into A")
    h.check("O the Origin's planes", {"XY", "XZ", "YZ"} <= set(t.children("Origin") or ()))
    S["count"] = len(all_bodies())
    t.undo()


def o_undone():
    h.check("O Undo: the body back at the root", k.container_label(obj("r")) == "")
    h.check("O Undo: no body left over", len(all_bodies()) == S["count"] - 1, len(all_bodies()))
    origin_shown("Undo", listed=True)
    t.redo()


def o_redone():
    h.check("O Redo: the body in A again", k.container_label(obj("r")) == "A")
    origin_shown("Redo")
    reopen("moved")


def o_reopened():
    origin_shown("saved and opened again")
    h.check("O opened: not marked as changed", not modified())
    h.check("O opened: nothing left to recompute", not touched(), touched())
    h.check("O opened: no other body made", len(all_bodies()) == S["count"], len(all_bodies()))
    move_row(S["r_label"], doc().Label + " (root)")


o_reopened.done = lambda: obj("r") is not None and k.container_label(obj("r")) == ""
o_reopened.done_what = "the body is back at the root"


def o_back():
    h.check("O the body back at the root", k.container_label(obj("r")) == "")
    origin_shown("the body back at the root", listed=True)
    t.row_menu(S["r_label"], "Delete")


o_back.done = lambda: obj("r") is None
o_back.done_what = "the body is deleted"


def o_deleted():
    h.check("O Delete: the body is gone", obj("r") is None)
    origin_shown("the root's body deleted")
    App.newDocument("FromBodies")
    body = k.add_box(None, (0, 0, 20, 20), 10)
    k.settle_design()
    S.update(c=body.Name, c_label=body.Label)
    h.fit()


def o_from_bodies():
    h.check("O the root shows the design's Origin", "Origin" in root_rows(), root_rows())
    t.row_menu(S["c_label"], "Create Components from Bodies")


o_from_bodies.done = lambda: k.container_label(obj("c")) != ""
o_from_bodies.done_what = "the body is in a component"


def o_made():
    h.check("O the body is in a component", k.container_label(obj("c")) != "")
    origin_shown("Create Components from Bodies on its only body")
    # a design saved before: all its bodies in components, none at the root
    App.newDocument("BeforeFix")
    a = k.new_component("A")
    k.add_box(a, (0, 0, 20, 20), 10)
    k.settle_design()
    h.check("O (set-up) no body at the root", not k.all_bodies_of(""))
    reopen("before_fix")


def touched():
    return [o.Name for o in doc().Objects if "Touched" in o.State or "Invalid" in o.State]


def o_old_file():
    origin_shown("a design saved with all its bodies in components, opened")
    h.check("O opened: not marked as changed", not modified())
    h.check("O opened: nothing left to recompute", not touched(), touched())
    s_setup()


# -- S / H ----------------------------------------------------------------------------------------
def s_setup():
    import Part

    from fission180 import hardware, hardware_place

    d = App.newDocument("HardwarePair")
    d.openTransaction("Set-up")
    plate = d.addObject("PartDesign::Body", "Plate")
    shape = Part.makeBox(60, 20, 5, V(0, 40, 0))
    for x in (10, 30, 50):
        shape = shape.cut(Part.makeCylinder(1.7, 5, V(x, 50, 0)))
    source = d.addObject("Part::Feature", "PlateShape")
    source.Shape = shape
    base = plate.newObject("PartDesign::FeatureBase", "BaseFeature")
    base.BaseFeature = source
    d.recompute()
    rim = None
    for i, edge in enumerate(base.Shape.Edges):
        curve = getattr(edge, "Curve", None)
        if curve is not None and curve.TypeId == "Part::GeomCircle":
            if (V(curve.Center) - V(10, 50, 5)).Length < 1e-6:
                rim = "Edge%d" % (i + 1)
    pick = (base, rim, V(10, 50, 5))
    place = hardware.spot(*pick)
    more = [(base, sub, c) for sub, c in hardware_place.similar(base, place)]
    options = hardware.fit_to_place({"standard": "iso4762", "length": 12}, place)
    screw = hardware.make(d, pick, options, more=more)
    d.recompute()
    hardware.join(screw)
    d.commitTransaction()
    d.recompute()
    source.ViewObject.Visibility = False
    S["screw"] = screw.Name
    S["part"] = hardware.component_of(screw).Name
    S["more"] = [p.Name for p in hardware.occurrences(screw) if p.Name != S["part"]]
    h.fit()


def screws():
    """(the part shown, its other places shown, its solid there) for the three screws."""
    part = obj("part")
    others = [doc().getObject(n) for n in S["more"]]
    from fission180 import bodies

    body = bodies.body_of(obj("screw")) if obj("screw") is not None else None
    solid = bool(body is not None and bodies.has_solid(body))
    return (t.shown(part), [t.shown(o) for o in others], solid)


def _solid_shown(name):
    """An occurrence shows a solid (its linked part's)."""
    from fission180 import bodies, components

    part = doc().getObject(name)
    if not t.shown(part):
        return False
    return any(t.shown(b) and bodies.has_solid(b) for b in components.bodies_in(doc(), part))


def s_menu():
    t.report_problems()  # (from here on)
    h.check("S the steps", t.titles()[-5:-3] == [SCREW, "Hardware 1"], t.titles())
    h.check("S two more places", len(S["more"]) == 2, S["more"])
    h.check("S the screws shown", screws() == (True, [True, True], True), screws())
    seen = {}

    def read(menu):
        from Fission180Tests.gui import widget_input as wi

        action = wi._menu_action(menu, "Suppress Features")
        seen["enabled"] = action.isEnabled() if action is not None else None
        if action is None:
            return
        seen["tip"] = action.toolTip() if action.toolTip() != action.text() else ""
        # pointing at the entry: the menu shows its tip (what a hover sends it)
        point = menu.actionGeometry(action).center()
        event = QtGui.QHelpEvent(QtCore.QEvent.ToolTip, point, menu.mapToGlobal(point))
        QtWidgets.QApplication.sendEvent(menu, event)
        seen["shown"] = QtWidgets.QToolTip.text() if QtWidgets.QToolTip.isVisible() else ""
        QtWidgets.QToolTip.hideText()

    b = t.button(SCREW)
    h.choose_from(lambda: w._open_menu(b, w.center(b)), [], "the step's menu", read=read)
    h.check("S Suppress Features greyed on the part's component step", seen.get("enabled") is False)
    tip = seen.get("tip") or ""
    h.check("S ...and it says why", "Hardware 1" in tip and "suppress" in tip, tip)
    h.check("S ...when pointed at", seen.get("shown") == tip and bool(tip), seen.get("shown"))
    t.menu("Hardware 1", "Suppress Features")


def suppressed():
    return t.states().get("Hardware 1", ("", "", None))[2]


def others_shown():
    return [_solid_shown(n) for n in S["more"]]


s_menu.done = lambda: suppressed() is True
s_menu.done_what = "Hardware 1 suppressed"


def s_suppressed():
    h.check("S Suppress Features on Hardware 1: no screw solid", not screws()[2], screws())
    h.check("S ...nor the other two", others_shown() == [False, False], others_shown())
    t.undo()


s_suppressed.done = lambda: suppressed() is False
s_suppressed.done_what = "Hardware 1 back"


def s_undone():
    h.check("S Undo: the three screws back", screws() == (True, [True, True], True), screws())
    h.check("S ...the other two shown", others_shown() == [True, True], others_shown())
    t.redo()


s_undone.done = lambda: suppressed() is True
s_undone.done_what = "Hardware 1 suppressed again"


def s_redone():
    h.check("S Redo: the other two gone again", others_shown() == [False, False], others_shown())
    t.menu("Hardware 1", "Unsuppress Features")


s_redone.done = lambda: suppressed() is False
s_redone.done_what = "Hardware 1 unsuppressed"


def s_back():
    h.check("S Unsuppress: the screws back", screws() == (True, [True, True], True), screws())
    h.check("S ...the other two shown", others_shown() == [True, True], others_shown())
    t.drag_marker(before_title="Hardware 1")


def pair():
    states = t.states()
    return (states.get(SCREW, ("?",))[0], states.get("Hardware 1", ("?",))[0])


def h_dragged():
    h.check("H dropped between: after the part (not between)", pair() == ("done", "done"), pair())
    h.check("H ...the joints after the marker", t.states()["Rigid 1"][0] == "rolled_back")
    h.check("H ...the screws stay", screws() == (True, [True, True], True), screws())
    t.drag_marker(before_title="Rigid 1")


def h_before_joints():
    h.check("H the marker before the joints", t.states()["Rigid 1"][0] == "rolled_back")
    h.check("H ...after the part", pair() == ("done", "done"), pair())
    t.playback("end")


def h_end():
    # (Go to End did nothing with only joints, sketches or planes after the marker)
    h.check(
        "H Go to End: the marker at the end",
        all(s[0] == "done" for s in t.states().values()),
        t.states(),
    )
    t.menu(SCREW, "Roll History Marker Here")


def h_here():
    h.check(
        "H Roll History Marker Here on the part's component: after the part",
        pair() == ("done", "done"),
        pair(),
    )
    h.check("H ...the screws stay", screws() == (True, [True, True], True), screws())
    t.drag_marker(to_end=True)


def h_end_again():
    h.check(
        "H the marker at the end again",
        all(s[0] == "done" for s in t.states().values()),
        t.states(),
    )
    t.playback("prev")


def h_prev():
    h.check("H Previous: before the whole part", pair() == ("rolled_back", "rolled_back"), pair())
    h.check("H ...the screws hidden, all three", screws()[:2] == (False, [False, False]), screws())
    t.playback("next")


def h_next():
    h.check("H Next: the part back", pair() == ("done", "done"), pair())
    h.check("H ...the screws shown", screws() == (True, [True, True], True), screws())
    h.check("H nothing in the Report view", not t.report_problems(), t.report_problems())


h.run(
    "timeline_hunt_gaps",
    [o_setup, o_move, o_moved, o_undone, o_redone, o_reopened, o_back, o_deleted]
    + [o_from_bodies, o_made, o_old_file]
    + [s_menu, s_suppressed, s_undone, s_redone, s_back]
    + [h_dragged, h_before_joints, h_end, h_here, h_end_again]
    + [h_prev, h_next],
    paced_by="state",
)
