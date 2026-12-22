# SPDX-License-Identifier: LGPL-2.1-or-later
"""A shape drawn exactly on top of itself (the open list of the sketch reports, 2026-12-22): a
circle, arc, slot, ellipse or polygon drawn again with the same clicks was there twice, which
nobody sees, and areas, Trim and dimensions trip over it (lines and rectangles were merged
already). Now nothing is added, it is said, there is no undo step for it, and the tool goes on.
A circle one step bigger is another circle and stays.

Then the ellipse whose third click is on its first axis or its middle, and the arc slot clicked
twice on one spot: no shape comes of it, and that is said (FreeCAD's tools waited in silence).
"""

import FreeCAD as App

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s

# menu entry, clicks
SHAPES = [
    ("Center Diameter Circle", [(-20, 10), (0, 10)]),
    ("3-Point Circle", [(-30, 0), (10, 0), (-10, 20)]),
    ("2-Point Circle", [(-30, 0), (10, 0)]),
    ("3-Point Arc", [(-30, 10), (10, 21), (-10, -6)]),
    ("Center Point Arc", [(0, 0), (20, 0), (0, 20)]),
    ("Center to Center Slot", [(-20, 10), (20, 10), (20, 20)]),
    ("Center Point Arc Slot", [(0, 0), (30, 0), (0, 30), (0, 35)]),
    ("Ellipse", [(0, 0), (30, 0), (0, 15)]),
    ("Inscribed Polygon", [(0, 0), (30, 0)]),
    ("Circumscribed Polygon", [(0, 0), (30, 0)]),
]


def click(at):
    def step():
        st.click(V(at[0], at[1], 0))

    step.__name__ = "click"
    return step


def clear():
    st.esc()
    st.esc()
    sk = st.sketch()
    App.ActiveDocument.openTransaction("Clear")
    sk.deleteAllGeometry()
    App.ActiveDocument.commitTransaction()


def said():
    """The note by the pointer: FreeCAD's tools have commands.tell, Fission 180's own their hint."""
    tool = st.session().tool
    return tool.hint_text() if tool is not None and tool.active else si.tooltip()


def twice(name, clicks):
    def start():
        si.menu_item("CREATE", name)

    def once():
        s["n"] = st.sketch().GeometryCount
        s["undo"] = list(App.ActiveDocument.UndoNames)
        h.check("%s: drawn" % name, s["n"] > 0, s["n"])

    def again():
        sk = st.sketch()
        h.check(
            "%s: drawn again on top of itself adds nothing" % name,
            sk.GeometryCount == s["n"],
            [g.TypeId for g in sk.Geometry],
        )
        h.check("%s: it says so" % name, "already there" in said(), said())
        names = list(App.ActiveDocument.UndoNames)
        h.check("%s: no undo step for it" % name, names == s["undo"], names[:4])
        h.check("%s: nothing to Redo" % name, not App.ActiveDocument.RedoNames)
        h.check("%s: the tool goes on" % name, st.session().tool_running())
        st.sketch_ok(name)

    draw = [click(at) for at in clicks]
    more = [click(at) for at in clicks]
    # (FreeCAD notes its redundant constraints in its quiet list before the shape is taken back)
    more[-1].notes_ok = ("Redundant constraint is not an autoconstraint", "redundant constraints")
    return [start] + draw + [once] + more + [again, clear]


def bigger():
    si.menu_item("CREATE", "Center Diameter Circle")


def both():
    count = st.sketch().GeometryCount
    h.check("a bigger circle round the same middle stays", count == 2, count)


def ellipse():
    si.menu_item("CREATE", "Ellipse")


def slot():
    si.menu_item("CREATE", "Center Point Arc Slot")


def silent(where):
    def step():
        h.check("%s: nothing drawn" % where, not st.sketch().GeometryCount)
        h.check("%s: and it says why" % where, "Click" in si.tooltip() or "click" in si.tooltip(),
                si.tooltip())
        h.check("%s: the tool goes on" % where, st.session().tool_running())

    step.__name__ = "silent"
    return step


def finish():
    st.esc()
    h.ribbon("Finish Sketch")


steps = st.start_steps("SketchTwiceThere")
for _name, _clicks in SHAPES:
    steps += twice(_name, _clicks)
steps += [bigger] + [click(at) for at in ((0, 0), (20, 0), (0, 0), (30, 0))] + [both, clear]
for _where, _third in (("the middle", (0, 0)), ("the first axis", (15, 0))):
    steps += [ellipse, click((0, 0)), click((30, 0)), click(_third)]
    steps += [silent("Ellipse, third click on " + _where), clear]
steps += [slot, click((0, 0)), click((0, 0)), silent("Arc slot, two clicks on one spot"), finish]

h.run("sketch_twice_there", si.watched(steps), paced_by="state")
