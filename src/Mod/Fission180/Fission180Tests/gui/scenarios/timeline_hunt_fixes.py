# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a bug hunt in the timeline and the browser found (2026-12-18), only real input for what
is tested.

A box 40 x 30 x 10 (Create Sketch, E), a 3 mm round on its front top edge (F). Then (set-up
through the modules) a component A with a 20 x 20 x 10 block and a pasted occurrence of it,
"A:2". Timeline: Sketch 1, Extrude 1, Fillet 1, A, Sketch 2, Extrude 2.

  P  The marker dragged before A: A and its occurrence A:2 are hidden and out of the browser
     (A:2 stayed on show: it has no step of its own, and it cannot exist before A); the marker
     to the end: both back (every occurrence without a step of its own follows its original:
     the screws Hardware puts in more holes too).
  U  Ctrl+Z after the marker went from before A to the end: the marker is before A again (it
     came back before Extrude 2 with A and Sketch 2 done: the note of where the marker stands
     before a sketch or a component was in Document.Meta, which Undo does not cover); Ctrl+Y:
     at the end. The marker from before Sketch 2 to before Extrude 2 (only a sketch changes
     sides) is an undo step too (it had none: Ctrl+Z undid the drag before it).
  N  Right-click the design > New Component, then the marker dragged while its dialog is open:
     the dialog is finished, the component made and active, no warning (its Activate box was
     read after the dialog was gone: "could not close the open dialog", the component left
     inactive).
  D  Delete Sketch 1 in the timeline: Extrude 1 and the round go red, the reason on hover;
     Undo (the quick-access bar): all three back, the round as it was, nothing in the Report
     view. (FreeCAD writes "missing element reference" to its console while the undo puts the
     round's link back; the Report view does not show it.)
  E  A construction plane 15 mm over the box (set-up through the modules), Suppress Features
     from its timeline menu: its browser eye clicked shows nothing and says it is suppressed
     (the eye showed it, frozen where it stood); Unsuppress: shown again. The marker before
     it: the eye shows nothing and says it is after the marker; the marker to the end: shown.
  F  Remove on A's block in the browser: a Remove step; Find in Browser on it says that only
     the timeline lists it (the click did nothing, without a word); Undo.
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import book_components_steps as k
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

V = App.Vector
S = {}
FRONT_TOP = V(20, 0, 10)
ROUNDED = 12000 - 40 * 9 * (1 - 3.141592653589793 / 4)


def doc():
    return App.ActiveDocument


def part(name):
    return doc().getObject(S[name]) if S.get(name) else None


def shown(name):
    p = part(name)
    return bool(p is not None and p.ViewObject.Visibility)


def rows():
    return t.labels()


def root_volume():
    """The box's body (the round's)."""
    fillet = t.obj("Fillet 1")
    return k.volume(k.owner(fillet)) if fillet is not None else 0.0


def closed():
    return not Gui.Control.activeDialog()


# -- set-up: the round by real input, the component through the modules -----------------------
def f_start():
    Gui.Selection.clearSelection()
    h.ribbon("Fillet")


def f_edge():
    h.fit()
    h.click_edge(FRONT_TOP)


def f_radius():
    p = b.blend_panel()
    if h.check("Fillet open, an edge picked", p is not None and len(p.refs) == 1):
        b.type_into(p.radius.widget, "3")
    h.settle()


def f_ok():
    h.task_button("OK")


f_ok.done = closed
f_ok.done_what = "the Fillet dialog to close"


def component():
    from fission180 import instances

    a = k.new_component("A")
    k.add_box(a, (60, 0, 80, 20), 10)
    copy = instances.make_instance(a, placement=App.Placement(V(0, 40, 0), App.Rotation()))
    k.settle_design()
    S.update(a=a.Name, copy=copy.Name, copy_label=copy.Label)
    h.check(
        "set-up: the timeline",
        t.titles() == ["Sketch 1", "Extrude 1", "Fillet 1", "A", "Sketch 2", "Extrude 2"],
        t.titles(),
    )
    h.check("set-up: the round", k.close(root_volume(), ROUNDED, 1e-3), root_volume())


# == P ========================================================================================
def p_back():
    h.check("P A:2 shown at first", shown("copy") and S["copy_label"] in rows(), rows())
    t.drag_marker(before_title="A")


def p_rolled():
    st = t.states()
    h.check("P the marker before A: A rolled back", st.get("A", ("",))[0] == "rolled_back", st)
    h.check("P ...A hidden", not shown("a"))
    h.check("P ...its occurrence A:2 hidden too", not shown("copy"))
    h.check(
        "P ...and both out of the browser",
        not {"A", "A:1", S["copy_label"]} & set(rows()),
        [r for r in rows() if r.startswith("A")],
    )
    t.drag_marker(to_end=True)


def p_end():
    h.check("P the marker at the end: A and A:2 shown", shown("a") and shown("copy"))
    h.check("P ...and listed", {"A:1", S["copy_label"]} <= set(rows()), rows())
    t.drag_marker(before_title="A")


# == U ========================================================================================
def u_to_end():
    h.check("U before A again", t.states()["A"][0] == "rolled_back", t.states())
    t.drag_marker(to_end=True)


def u_undo():
    h.check("U at the end", all(s[0] == "done" for s in t.states().values()), t.states())
    t.ctrl("z")


def u_undone():
    st = t.states()
    h.check(
        "U Ctrl+Z: the marker is before A again",
        [x for x, s in st.items() if s[0] == "rolled_back"] == ["A", "Sketch 2", "Extrude 2"],
        st,
    )
    h.check("U ...A and A:2 hidden", not shown("a") and not shown("copy"))
    t.ctrl("y")


def u_redone():
    st = t.states()
    h.check("U Ctrl+Y: at the end again", all(s[0] == "done" for s in st.values()), st)
    h.check("U ...A and A:2 shown", shown("a") and shown("copy"))
    t.drag_marker(before_title="Sketch 2")


def u_before_sketch():
    st = t.states()
    h.check(
        "U the marker before Sketch 2",
        [x for x, s in st.items() if s[0] == "rolled_back"] == ["Sketch 2", "Extrude 2"],
        st,
    )
    S["undo_count"] = len(doc().UndoNames)
    t.drag_marker(before_title="Extrude 2")


def u_sketch_side():
    st = t.states()
    h.check(
        "U the marker before Extrude 2: Sketch 2 done",
        [x for x, s in st.items() if s[0] == "rolled_back"] == ["Extrude 2"],
        st,
    )
    h.check(
        "U ...one undo step",
        len(doc().UndoNames) == S["undo_count"] + 1,
        (doc().UndoNames[:3], S["undo_count"]),
    )
    t.ctrl("z")


def u_sketch_undone():
    st = t.states()
    h.check(
        "U Ctrl+Z: the marker before Sketch 2 again",
        [x for x, s in st.items() if s[0] == "rolled_back"] == ["Sketch 2", "Extrude 2"],
        st,
    )
    t.drag_marker(to_end=True)


# == N ========================================================================================
def n_held():
    """The design changes while the marker is held: it is not taken out of the hand."""
    from PySide import QtCore
    from PySide6 import QtTest

    marker = t.tl().marker()
    QtTest.QTest.mousePress(marker, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, marker.rect().center())
    sketch = doc().getObject([o.Name for o in doc().Objects if "Sketch" in o.TypeId][0])
    name = sketch.Label
    sketch.Label = "Held"
    t.tl().refresh()
    h.check("N the marker held stays the marker while the design changes", t.tl().marker() is marker)
    sketch.Label = name
    QtTest.QTest.mouseRelease(
        marker, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, marker.rect().center()
    )


def n_menu():
    S["parts"] = {o.Name for o in doc().Objects if o.TypeId == "App::Part"}
    t.row_menu(doc().Label, "New Component")


n_menu.done = lambda: not closed()
n_menu.done_what = "the New Component dialog"


def n_drag():
    t.drag_marker(before_title="Fillet 1")


def n_made():
    from fission180 import components

    made = [o for o in doc().Objects if o.TypeId == "App::Part" and o.Name not in S["parts"]]
    h.check("N the dialog was finished", closed())
    h.check("N ...the component made", len(made) == 1, [o.Label for o in made])
    # (the marker now stands before the new component: at the marker it does not exist yet, so
    # the design itself takes new work, timeline_undo_hunt C; until 2026-12-21 the hidden
    # component stayed the active one)
    active = components.active_component(doc())
    h.check("N ...it is after the marker: the root takes new work", active is None, active)
    S["made"] = made[0].Name if made else "?"
    t.drag_marker(to_end=True)


def n_active():
    from fission180 import components

    active = components.active_component(doc())
    h.check(
        "N the marker at the end: it is active (Activate was ticked)",
        active is not None and active.Name == S["made"],
        active and active.Label,
    )
    components.set_active(None, doc())


# == D ========================================================================================
def d_delete():
    t.report_problems()  # (what the Report view had so far)
    t.menu("Sketch 1", "Delete")


def d_red():
    st = t.states()
    h.check("D Sketch 1 deleted: Extrude 1 red", st.get("Extrude 1", ("", ""))[1] == "error", st)
    t.undo()  # (the quick-access bar's Undo)


def d_undone():
    found = t.report_problems()
    h.check("D Undo: nothing in the Report view", not found, found)
    st = t.states()
    h.check(
        "D ...Sketch 1, Extrude 1 and the round back",
        all(st.get(x, ("", ""))[1] == "ok" for x in ("Sketch 1", "Extrude 1", "Fillet 1")),
        st,
    )
    h.check("D ...the round as it was", k.close(root_volume(), ROUNDED, 1e-3), root_volume())


# == E ========================================================================================
def e_plane():
    from fission180 import construct

    fillet = t.obj("Fillet 1")
    body = k.owner(fillet)
    top = None
    for i, face in enumerate(fillet.Shape.Faces):
        if abs(face.CenterOfMass.z - 10) < 1e-6 and face.Area > 100:
            top = "Face%d" % (i + 1)
    d = doc()
    d.openTransaction("Plane")
    plane = construct.make(body, "OffsetPlane", [(fillet, top)], {"distance": 15.0})
    d.commitTransaction()
    d.recompute()
    k.settle_design()
    S["plane"] = plane.Name
    S["plane_title"] = [x for x in t.titles() if x.startswith("Plane")][-1]
    h.check("E the plane shown", doc().getObject(S["plane"]).ViewObject.Visibility)
    t.menu(S["plane_title"], "Suppress Features")


def plane_shown():
    return bool(doc().getObject(S["plane"]).ViewObject.Visibility)


def e_eye():
    from fission180 import commands

    commands._TOLD["msg"] = None
    h.check("E suppressed: hidden", not plane_shown())
    t.click_eye(S["plane_title"])


def e_eye_refused():
    from Fission180Tests.gui import sketch_input as si

    h.check("E its eye shows nothing while it is suppressed", not plane_shown())
    said = si.tooltip()
    h.check("E ...and says it is suppressed", "suppressed" in said, said)
    t.menu(S["plane_title"], "Unsuppress Features")


def e_back():
    h.check("E Unsuppress: shown again", plane_shown())
    t.drag_marker(before_title=S["plane_title"])


def e_rolled():
    from fission180 import commands

    commands._TOLD["msg"] = None
    h.check("E the marker before it: hidden", not plane_shown())
    t.click_eye(S["plane_title"])


def e_rolled_eye():
    from Fission180Tests.gui import sketch_input as si

    h.check("E its eye shows nothing while it is after the marker", not plane_shown())
    said = si.tooltip()
    h.check("E ...and says so", "after the history marker" in said, said)
    t.drag_marker(to_end=True)


def e_end():
    h.check("E the marker at the end: shown", plane_shown())


# == F ========================================================================================
def row_of(tree, name):
    """The browser row of object `name` (two bodies have the same name here)."""
    from fission180 import browser_ui
    from PySide import QtWidgets

    found = QtWidgets.QTreeWidgetItemIterator(tree)
    while found.value() is not None:
        item = found.value()
        node = item.data(1, browser_ui.ROLE_NODE)
        if node and node.get("object") == name:
            return item
        found += 1
    return None


def f_remove():
    from fission180 import components
    from Fission180Tests.gui import widget_input as w

    body = components.bodies_in(doc(), part("a"))[0]
    tree = t.tree()
    item = row_of(tree, body.Name)
    if h.check("F the row of A's body", item is not None):
        tree.scrollToItem(item)
        S["remove_ok"] = w.right_click(tree.viewport(), tree.label_point(item), "Remove")


def f_find():
    from fission180 import commands

    rem = [x for x in t.titles() if x.startswith("Remove")]
    h.check("F a Remove step", bool(rem) and S.get("remove_ok"), (t.titles(), S.get("remove_ok")))
    if rem:
        commands._TOLD["msg"] = None
        S["rem"] = rem[0]
        t.menu(rem[0], "Find in Browser")


def f_said():
    from Fission180Tests.gui import sketch_input as si

    said = si.tooltip()
    h.check("F Find in Browser says only the timeline lists it", "only the timeline" in said, said)
    t.undo()


def f_undone():
    h.check("F Undo: no Remove step", not [x for x in t.titles() if x.startswith("Remove")])


h.run(
    "timeline_hunt_fixes",
    b.box_steps("TimelineHuntFixes")
    + [f_start, f_edge, f_radius, f_ok, component]
    + [p_back, p_rolled, p_end]
    + [u_to_end, u_undo, u_undone, u_redone, u_before_sketch, u_sketch_side, u_sketch_undone]
    + [n_held, n_menu, n_drag, n_made, n_active]
    + [d_delete, d_red, d_undone]
    + [e_plane, e_eye, e_eye_refused, e_back, e_rolled, e_rolled_eye, e_end]
    + [f_remove, f_find, f_said, f_undone],
    paced_by="state",
)
