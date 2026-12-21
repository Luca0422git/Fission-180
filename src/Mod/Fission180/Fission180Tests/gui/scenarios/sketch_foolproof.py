# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bug hunt 2026-12-21: sketch constraints and dimensions a beginner gets wrong. Each step
draws a small sketch, does one thing to it and looks at what is left:

- a formula or `Name = value` in an ANGLE's box (every one was refused: "Unit mismatch");
- a formula in a dimension that measures leftwards or downwards (the curve flipped over),
  whose box shows the size without FreeCAD's minus;
- a value that would shrink another line to nothing, 1/0, a size of kilometres by the million;
- Collinear on the top and bottom of a rectangle (it was flattened to a line);
- Symmetry about a line one of the points lies on (the sketch no longer solved);
- Fix: a fixed curve never moves; its length is a driven dimension;
- a value far from the one before, which the solver only reaches in steps.

A refusal has words and leaves the sketch and the undo list as they were."""

import math

import FreeCAD as App
import Part

from Fission180Tests.gui import book_sketch_b_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s


def line(a, c):
    return b.add(Part.LineSegment(V(a[0], a[1], 0), V(c[0], c[1], 0)))


def clear():
    session = st.session()
    if session.editor is not None:
        session.editor.discard()
    session.stop_tool()
    b.sk().deleteAllGeometry()
    b.sk().solve()
    b.forget_said()


def shape():
    out = []
    for g in b.sk().Geometry:
        for name in ("StartPoint", "EndPoint", "Center"):
            p = getattr(g, name, None)
            if p is not None:
                out += [p.x, p.y]
        out.append(getattr(g, "Radius", 0.0))
    return out


def same(before, tol=1e-5):
    now = shape()
    return len(now) == len(before) and all(abs(p - q) <= tol for p, q in zip(now, before))


def constrain(name, picks):
    """The constraint tool on these picks, as its last click runs it: (added, its words)."""
    from fission180 import sketch_constrain_tools as tools
    from fission180 import sketch_draw

    sketch_draw.run(tools.TOOLS["Fission180_Sketch" + name])
    count = len(b.undo_names())
    outcome = st.tool().apply([picks])
    st.session().stop_tool()
    added = outcome is None or outcome.ok
    if not added:
        h.check("%s refused: no undo step" % name, len(b.undo_names()) == count, b.undo_names())
    return added, "" if outcome is None else outcome.text or outcome.note


def dimension(picks, cursor):
    """Sketch Dimension on these picks, placed at `cursor`: its constraint index."""
    from fission180 import sketch_dimension_tool, sketch_draw

    sketch_draw.run(sketch_dimension_tool.Dimension)
    tool = st.tool()
    tool.picks = list(picks)
    tool.place(cursor)
    return tool.last_index


def value(text):
    """Type into the open value box, Enter. Its message ("" when it closed)."""
    editor = st.session().editor
    if not h.check("the value box is open for %s" % text, editor is not None):
        return "no box"
    editor.edit.selectAll()
    si.type_text(text)
    said = "" if editor.closed() else editor.message.text()
    if not editor.closed():
        editor.finish(False)
    return said


def change(index, text):
    st.session().stop_tool()
    st.session().edit_dimension(index)
    return value(text)


def size(index):
    return b.sk().Constraints[index].Value


def not_scaled():
    """(each value here changes one thing, not the whole sketch)"""
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180/SketchInference").SetBool(
        "ScaleAtFirstDimension", False
    )
    b.watch_modals()


def corner():
    clear()
    first, second = line((0, 0), (30, 0)), line((0, 0), (20, 20))
    b.con("Coincident", first, 1, -1, 1)
    b.con("Coincident", second, 1, first, 1)
    b.con("Horizontal", first)
    return first, second


def angle_formula():
    first, second = corner()
    i = dimension([(first, 0), (second, 0)], (20, 8))
    h.check("an angle takes a formula", value("120/4") == "")
    h.check("...30 deg", abs(math.degrees(size(i)) - 30) < 1e-6, math.degrees(size(i)))
    said = change(i, "Tilt = 60")
    h.check("an angle takes Name = value", said == "", said)
    h.check("...60 deg", abs(math.degrees(size(i)) - 60) < 1e-6, math.degrees(size(i)))
    for text in ("10-40", "180*2", "0*2"):
        before = shape()
        said = change(i, text)
        h.check("an angle of %s is refused in words" % text, "The angle must be" in said, said)
        h.check("...and nothing moved", same(before))
    b.clean("angles")


def leftwards():
    clear()
    leg = line((0, 0), (-30, -20))
    i = b.con("DistanceX", leg, 1, leg, 2, -30.0)
    st.session().edit_dimension(i)
    text = st.session().editor.edit.text()
    h.check("the box shows the size, not FreeCAD's minus", text == "30 mm", text)
    h.check("a formula is taken", value("10*2") == "")
    g = b.sk().Geometry[leg]
    h.check(
        "the line still runs to the left, 20 mm",
        abs((g.EndPoint.x - g.StartPoint.x) + 20) < 1e-6,
        (g.StartPoint, g.EndPoint),
    )
    h.check("Name = value is taken", change(i, "Reach = 33") == "")
    st.session().edit_dimension(i)
    text = st.session().editor.edit.text()
    h.check("the box shows the name as it was typed", text == "Reach", text)
    h.check("a number changes the name's value", value("40") == "")
    from fission180 import parameters

    reach = parameters.value_of(App.ActiveDocument, "Reach")
    h.check("...Reach is 40", abs(reach - 40) < 1e-6, reach)
    h.check("...the line 40 to the left", abs(size(i) + 40) < 1e-6, size(i))
    b.clean("leftwards")


def bad_values():
    clear()
    leg = line((0, 0), (30, 20))
    i = dimension([(leg, 0)], (14, 11))
    value("36")
    before = shape()
    for text in ("1/0", "1e400", "1e15"):
        said = change(i, text)
        h.check("%s is refused in plain words" % text, said and "syntax" not in said, said)
        h.check("...and nothing moved", same(before))


def shrinking():
    clear()
    p = [(0, 0), (40, 0), (40, 10), (25, 10), (25, 30), (0, 30)]
    edges = [line(p[k], p[(k + 1) % 6]) for k in range(6)]
    for k in range(6):
        b.con("Coincident", edges[k], 2, edges[(k + 1) % 6], 1)
        b.con("Vertical" if k % 2 else "Horizontal", edges[k])
    b.con("Coincident", edges[0], 1, -1, 1)
    b.con("Distance", edges[0], 40.0)
    i = b.con("Distance", edges[4], 25.0)
    b.sk().solve()
    before = shape()
    said = change(i, "40")
    h.check("a value that takes the step away names the line", "Line 3 would shrink" in said, said)
    h.check("...the shape stays", same(before))
    h.check("a value past it is fine", change(i, "50") == "")
    b.clean("shrinking")


def flat_rectangle():
    clear()
    p = [(0, 0), (40, 0), (40, 20), (0, 20)]
    edges = [line(p[k], p[(k + 1) % 4]) for k in range(4)]
    for k in range(4):
        b.con("Coincident", edges[k], 2, edges[(k + 1) % 4], 1)
        b.con("Vertical" if k % 2 else "Horizontal", edges[k])
    b.sk().solve()
    before = shape()
    added, said = constrain("Collinear", [(edges[0], 0), (edges[2], 0)])
    h.check("a rectangle's top cannot go onto its bottom", not added, said)
    h.check("...and says what would go", "would shrink to nothing" in said, said)
    h.check("...the rectangle is as it was", same(before), shape())
    b.clean("flat rectangle")


def own_mirror():
    clear()
    leg = line((-60, 10), (-30, 25))
    before = shape()
    for picks in ([(-1, 1), (leg, 1), (-1, 0)], [(leg, 1), (leg, 2), (leg, 0)]):
        added, said = constrain("Symmetry", picks)
        h.check("Symmetry about a line a point lies on is refused", not added, said)
        h.check("...in words", "its own mirror image" in said, said)
        h.check("...nothing moved", same(before))
        b.clean("own mirror")


def mirrored_arc():
    clear()
    arc = b.add(Part.ArcOfCircle(Part.Circle(V(-40, 50, 0), V(0, 0, 1), 10), 0.3, 2.5))
    for axis in (-1, -2):
        added, said = constrain("Symmetry", [(arc, 1), (arc, 2), (axis, 0)])
        g = b.sk().Geometry[arc]
        off = g.Center.y if axis == -1 else g.Center.x
        h.check("an arc's two ends mirror about an axis", added, said)
        h.check("...the arc keeps its size, centred on it", abs(off) < 1e-6 and abs(g.Radius - 10) < 1e-6, g)
        b.clean("mirrored arc")
        st.undo()
        b.sk().solve()


def fixed_line():
    clear()
    leg = line((0, 0), (30, 20))
    other = line((50, 5), (80, -20))
    constrain("Fix", [(leg, 0)])
    before = shape()
    added, said = constrain("HorizontalVertical", [(leg, 0)])
    h.check("a fixed line is not turned", not added and same(before), said)
    h.check("...the words name the Fix", "the Fix on Line 1" in said, said)
    i = dimension([(leg, 0)], (14, 12))
    h.check("a fixed line's length is a driven dimension", not b.sk().Constraints[i].Driving)
    h.check("...with no value box", st.session().editor is None)
    from fission180 import sketch_dimension_tool

    said = sketch_dimension_tool.toggle_driven(b.sk(), [i])
    h.check("...Toggle Driven leaves it driven", not b.sk().Constraints[i].Driving, said)
    h.check("...and says why", "the Fix on Line 1" in said, said)
    added, said = constrain("Parallel", [(leg, 0), (other, 0)])
    h.check("a free line still turns to a fixed one", added, said)
    h.check("...the fixed one stayed", all(abs(p - q) < 1e-6 for p, q in zip(shape(), before[:4])))
    b.clean("fixed line")


def fixed_after():
    clear()
    leg = line((0, 0), (30, 20))
    i = b.con("Distance", leg, b.sk().Geometry[leg].length())
    constrain("Fix", [(leg, 0)])
    before = shape()
    said = change(i, "50")
    h.check("a value that would move a fixed line names the Fix", "the Fix on Line 1" in said, said)
    h.check("...and the line stays", same(before), shape())


def fixed_corners():
    clear()
    leg = line((5, 5), (40, 5))
    b.con("Horizontal", leg)
    b.sk().solve()
    before = shape()
    for end in (1, 2):
        added, said = constrain("Fix", [(leg, end)])
        h.check("both ends of a level line can be fixed", added, said)
    h.check("...where they are", same(before), shape())
    h.check("...nothing left to define", b.dof() == 0, b.sk().DoF)
    b.clean("fixed corners")


def drag_nothing():
    clear()
    line((10, 10), (40, 30))
    constrain("Fix", [(0, 0)])
    App.ActiveDocument.recompute()
    h.view_drawn()
    s["steps"] = b.undo_names()
    s["before"] = shape()
    st.hover(V(40, 30, 0))
    st.press(V(40, 30, 0))
    st.release(st.drag_to(V(60, 40, 0)))


def dragged_nothing():
    h.check("a fixed line cannot be dragged", same(s["before"]), shape())
    h.check("...and there is no step to undo", b.undo_names() == s["steps"], b.undo_names()[:3])
    h.check("...nor to redo", not App.ActiveDocument.RedoNames, App.ActiveDocument.RedoNames)
    clear()
    line((10, 10), (40, 30))
    App.ActiveDocument.recompute()
    h.view_drawn()
    s["steps"] = b.undo_names()
    st.hover(V(40, 30, 0))
    st.press(V(40, 30, 0))
    st.release(st.drag_to(V(60, 40, 0)))


def dragged():
    end = b.sk().Geometry[0].EndPoint
    h.check("a free line's end is dragged", (end - V(60, 40, 0)).Length < 1.0, end)
    h.check("...one step to undo", len(b.undo_names()) == len(s["steps"]) + 1, b.undo_names()[:3])
    st.undo()


def drag_undone():
    end = b.sk().Geometry[0].EndPoint
    h.check("...undone", (end - V(40, 30, 0)).Length < 1e-6, end)


def delete_origin():
    import FreeCADGui as Gui

    from fission180 import commands, sketch_mode

    s["steps"] = b.undo_names()
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, b.sk().Name, "RootPoint")
    commands._TOLD["msg"] = ""
    sketch_mode.delete_in_sketch()
    told = commands._TOLD["msg"]
    h.check("Delete on the origin says it is always there", "always there" in told, told)
    h.check("...with no undo step", b.undo_names() == s["steps"], b.undo_names()[:3])
    Gui.Selection.clearSelection()


def far_value():
    clear()
    b.add(Part.Point(V(25, 5, 0)))
    arc = b.add(Part.ArcOfCircle(Part.Circle(V(-40, 60, 0), V(0, 0, 1), 10), 0.3, 2.5))
    i = dimension([(arc, 1), (0, 1)], (5, 100))
    value("72.08058")
    change(i, "33.268")
    said = change(i, "138.6165")
    h.check("a value the solver only reaches in steps is set", said == "", said)
    h.check("...138.6165 mm", abs(abs(size(i)) - 138.6165) < 1e-6, size(i))
    b.clean("far value")


def end():
    b.no_modal("the whole run")


h.run(
    "sketch_foolproof",
    st.start_steps("SketchFoolproof")
    + [
        not_scaled,
        angle_formula,
        leftwards,
        bad_values,
        shrinking,
        flat_rectangle,
        own_mirror,
        mirrored_arc,
        fixed_line,
        fixed_after,
        fixed_corners,
        drag_nothing,
        dragged_nothing,
        dragged,
        drag_undone,
        delete_origin,
        far_value,
        end,
    ],
    paced_by="state",
)
