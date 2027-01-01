# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sketch Offset's distance has a sign, with real clicks, drags and keys (the report of
2027-01-01: an inside offset could not be typed, and the arrow dragged past zero counted up
again).

A rectangle 50 x 30 ((-80, -15) to (-30, 15), its size and place set), a line
(10, -40)-(60, -40) and a circle r 10 at (30, 25) are put in the sketch first.

A  O, the rectangle, -3 and Tab: the offset is inside, both boxes say -3 mm, the arrow points
   inwards; Enter: a rectangle 3 mm in with a 3 mm dimension; one Ctrl+Z takes it back.
B  The arrow dragged from outside through the rectangle's side, in small steps: the number only
   ever gets smaller, goes through 0 into the negative and both boxes, the preview and the arrow
   agree at every step; back out again: it only gets bigger. Left inside, OK makes what was shown.
C  Flip: the number changes its sign and the offset its side; again: back.
D  0: no offset shown, OK is greyed, the panel says why, Enter makes nothing and the tool stays;
   the arrow drags out of it again.
E  A press off the curves dragged through the line: from above it to below it, one signed number.
F  The panel's Distance: -4 (typed twice: still inside), a sum below 0, another unit.
G  Symmetric: -2 is 2 on both sides; the arrow dragged past the circle stops at 0 and stays there.
H  A parameter with a minus in front: inside, and its dimension follows the parameter.
I  The dimension of a finished offset: -4 typed on it puts the offset 4 mm on the other side, one
   undo step; -40, which does not fit inside, is refused with the largest that does.
J  Less than 0 typed on any other dimension is refused as ever.
"""

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import widget_input as wi

V = App.Vector
s = st.s
LINE = "Part::GeomLineSegment"
RECT = (-80.0, -15.0, -30.0, 15.0)


def tool():
    from fission180 import sketch_offset_tool

    t = st.tool()
    return t if isinstance(t, sketch_offset_tool.SketchOffset) else None


def in_panel(name):
    from fission180 import sketch_panel_buttons

    return sketch_panel_buttons.find(tool().panel, name)


def _brightest(button):
    """How bright the word on a button is drawn (0 to 255; its frame left out)."""
    picture = button.grab().toImage()
    edge = 4
    return max(
        picture.pixelColor(x, y).lightness()
        for x in range(edge, picture.width() - edge)
        for y in range(edge, picture.height() - edge)
    )


def arrow():
    a = tool().arrows.items.get("distance")
    return a if a is not None and a.attached else None


def new(before=None):
    """The offset's curves (not its helper lines)."""
    sk = st.sketch()
    first = s["geo"] if before is None else before
    return [i for i in range(first, len(sk.Geometry)) if not sk.getConstruction(i)]


def box_of(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def box(ids):
    sk = st.sketch()
    return box_of([(p.x, p.y) for i in ids for p in (sk.getPoint(i, 1), sk.getPoint(i, 2))])


def grown(d):
    return (RECT[0] - d, RECT[1] - d, RECT[2] + d, RECT[3] + d)


def same(a, b, tol=1e-6):
    return len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def shown_in_boxes():
    """(the number of the box by the arrow, the number of the panel's Distance)."""
    texts = st.box_texts()
    panel = in_panel("Fission180OffsetDistance")
    return (
        float(texts[0].split()[0]) if texts else None,
        round(float(panel.property("rawValue")), 6) if panel is not None else None,
    )


def agree(what, d):
    """The boxes, the preview and the arrow of the rectangle's offset all say `d`. Returns what
    does not ("" when all is right)."""
    wrong = []
    boxes = shown_in_boxes()
    if boxes != (round(d, 2), round(d, 2)):
        wrong.append("the boxes say %s" % (boxes,))
    curves = st.preview().get("curves", [])
    a = arrow()
    if a is None:
        wrong.append("there is no arrow")
    if abs(d) < 1e-9:
        if curves:
            wrong.append("an offset is shown")
    else:
        if not curves or not same(box_of([p for c in curves for p in c]), grown(d)):
            wrong.append("the preview is %s" % (curves and box_of([p for c in curves for p in c]),))
        if a is not None:
            # (across the rectangle's side from its middle, pointing away from that side)
            base, out = s["side"]
            foot = (base[0] + out[0] * d, base[1] + out[1] * d)
            way = (out[0], out[1]) if d > 0 else (-out[0], -out[1])
            if not same(a.foot, foot) or not same(a.direction, way):
                wrong.append("the arrow is at %s along %s" % (a.foot, a.direction))
    return "; ".join("%s: %s" % (what, w) for w in wrong)


def mark():
    sk = st.sketch()
    s["geo"] = len(sk.Geometry)
    s["cons"] = len(sk.Constraints)
    s["undo"] = len(App.ActiveDocument.UndoNames)


def dimension():
    """(index, value) of the new offset's dimension."""
    sk = st.sketch()
    found = [
        (i, c.Value)
        for i, c in enumerate(sk.Constraints)
        if i >= s["cons"] and c.Type == "Distance" and not c.InVirtualSpace
    ]
    return found[0] if len(found) == 1 else (None, None)


def offset_on():
    mark()
    st.hover(V(0, 0, 0))
    h.press("o")


def pick_rectangle():
    h.check("O runs Offset", tool() is not None, st.tool_title())
    st.click(V(-80, 5, 0), towards=V(0, 0, 0))


def picked_rectangle():
    """The rectangle is picked; its arrow starts outside (kept: its foot's side)."""
    t = tool()
    h.check("the rectangle is picked", sorted(t.curves) == sorted(s["rect"]), t.curves)
    a, d = arrow(), t.distance()
    h.check("the distance starts above 0", d > 0, d)
    s["side"] = ((a.foot[0] - a.direction[0] * d, a.foot[1] - a.direction[1] * d), a.direction)
    h.check("the arrow starts outside", agree("at the start", d) == "", agree("at the start", d))


def reference():
    import Part
    import Sketcher

    sk = st.sketch()
    corners = [V(-80, -15, 0), V(-30, -15, 0), V(-30, 15, 0), V(-80, 15, 0)]
    rect = [sk.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4])) for i in range(4)]
    sk.addConstraint(
        [Sketcher.Constraint("Coincident", rect[i], 2, rect[(i + 1) % 4], 1) for i in range(4)]
        + [
            Sketcher.Constraint("Horizontal", rect[0]),
            Sketcher.Constraint("Horizontal", rect[2]),
            Sketcher.Constraint("Vertical", rect[1]),
            Sketcher.Constraint("Vertical", rect[3]),
        ]
    )
    first = len(sk.Constraints)
    sk.addConstraint(
        [
            Sketcher.Constraint("DistanceX", -1, 1, rect[0], 1, -80.0),
            Sketcher.Constraint("DistanceY", -1, 1, rect[0], 1, -15.0),
            Sketcher.Constraint("DistanceX", -1, 1, rect[2], 1, -30.0),
            Sketcher.Constraint("DistanceY", -1, 1, rect[2], 1, 15.0),
        ]
    )
    sk.setVirtualSpace(list(range(first, len(sk.Constraints))), True)
    s["rect"] = rect
    s["line"] = sk.addGeometry(Part.LineSegment(V(10, -40, 0), V(60, -40, 0)))
    s["circle"] = sk.addGeometry(Part.Circle(V(30, 25, 0), V(0, 0, 1), 10))
    s["length"] = sk.addConstraint(Sketcher.Constraint("Distance", s["line"], 50.0))
    App.ActiveDocument.recompute()


# == A: -3 typed by the arrow ===============================================================
def a_type():
    st.keys("-3\t")


def a_inside():
    said = agree("A", -3.0)
    h.check("A: -3: both boxes, the preview and the arrow are 3 mm inside", not said, said)
    h.check("A: OK can make it", in_panel("Fission180OffsetOK").isEnabled())
    s["ok bright"] = _brightest(in_panel("Fission180OffsetOK"))
    h.shot("A-inside")
    st.enter()


def a_made():
    h.check("A: Enter makes it", tool() is None)
    h.check("A: a rectangle 3 mm in", len(new()) == 4 and same(box(new()), grown(-3)), box(new()))
    h.check("A: its dimension is 3 mm", abs((dimension()[1] or 0) - 3.0) < 1e-9, dimension())
    h.check("A: one undo step", len(App.ActiveDocument.UndoNames) == s["undo"] + 1)
    st.sketch_ok("A")
    st.undo()


def a_undone():
    h.check("A: one Ctrl+Z takes it back", len(st.sketch().Geometry) == s["geo"])


# == B: the arrow dragged through zero ========================================================
def drag(stations, still=None):
    """The arrow dragged to each of `stations` (the distance to have there) in one press; what it
    said at each: [(station, distance, what does not agree)]."""
    a, d = arrow(), tool().distance()
    (bx, by), (ox, oy) = s["side"]
    sign = 1.0 if d >= 0 else -1.0
    hold = 0.5 * a.length() * sign  # (where on the arrow the hand is, along the way out)

    def at(distance):
        return V(bx + ox * (distance + hold), by + oy * (distance + hold), 0)

    st.press(at(d))
    seen, end = [], None
    for station in stations:
        end = st.drag_to(at(station), steps=1)
        now = tool().distance()
        seen.append((station, now, agree("at %g" % station, now) if still is None else still(now)))
    st.release(end)
    return seen


def b_in():
    d = tool().distance()
    s["mm"] = si.mm_per_pixel(st.sketch())
    steps = [d - 0.5 * i for i in range(1, int((d + 8) / 0.5) + 1)]
    seen = drag(steps)
    numbers = [now for _at, now, _said in seen]
    h.check("B: it follows the pointer all the way", all(abs(a - n) <= 3 * s["mm"] + 0.02 for a, n, _w in seen), seen)
    h.check("B: the number only gets smaller", all(a > b for a, b in zip([d] + numbers, numbers)), numbers)
    h.check("B: ... from above 0 into the negative", numbers[0] > 0 > numbers[-1], numbers)
    said = [w for _a, _n, w in seen if w]
    h.check("B: boxes, preview and arrow agree at every step", not said, said[:4])
    h.shot("B-dragged-inside")


def b_out():
    d = tool().distance()
    seen = drag([d + 0.5 * i for i in range(1, 25)])
    numbers = [now for _at, now, _said in seen]
    h.check("B: back out: it only gets bigger", all(a < b for a, b in zip([d] + numbers, numbers)), numbers)
    h.check("B: ... from the negative to above 0", numbers[0] < 0 < numbers[-1], numbers)
    said = [w for _a, _n, w in seen if w]
    h.check("B: ... and all agree again", not said, said[:4])


def b_in_again():
    drag([2.0, 0.0, -2.0, -6.0])
    s["kept"] = tool().distance()
    h.check("B: inside again", -7 < s["kept"] < -5, s["kept"])
    wi.click(in_panel("Fission180OffsetOK"))


def b_made():
    d = s["kept"]
    h.check("B: OK makes what was shown", len(new()) == 4 and same(box(new()), grown(d)), (box(new()), d))
    h.check("B: the dimension is that size", abs((dimension()[1] or 0) + d) < 1e-9, (dimension(), d))
    st.undo()


# == C: Flip ======================================================================================
def c_flip():
    st.keys("2.5\t")
    h.check("C: 2.5 is outside", not agree("C", 2.5), agree("C", 2.5))
    wi.click(in_panel("Fission180OffsetFlip"))


def c_flipped():
    h.check("C: Flip: -2.5, inside", not agree("C", -2.5), agree("C", -2.5))
    h.shot("C-flipped")
    wi.click(in_panel("Fission180OffsetFlip"))


def c_back():
    h.check("C: Flip again: 2.5, outside", not agree("C", 2.5), agree("C", 2.5))


# == D: zero ========================================================================================
def d_zero():
    st.keys("0\t")


def d_is_zero():
    h.check("D: 0: no offset, both boxes say 0", not agree("D", 0.0), agree("D", 0.0))
    h.check("D: OK is greyed", not in_panel("Fission180OffsetOK").isEnabled())
    h.check("D: ... and looks it", _brightest(in_panel("Fission180OffsetOK")) < s["ok bright"] - 60, s["ok bright"])
    message = tool().panel.message
    h.check("D: the panel says why", message.isVisible() and "distance is 0" in message.text(), message.text())
    h.shot("D-zero")
    st.enter()


def d_nothing():
    t = tool()
    h.check("D: Enter makes nothing and Offset goes on", t is not None and len(st.sketch().Geometry) == s["geo"])
    h.check("D: ... and says so by the pointer", "distance is 0" in t.hint_text(), t.hint_text())
    seen = drag([-1.0, -2.0, -4.0])
    h.check("D: the arrow drags out of it", -5 < seen[-1][1] < -3 and not seen[-1][2], seen)
    st.esc()


def d_ended():
    h.check("D: Esc makes nothing", tool() is None and len(st.sketch().Geometry) == s["geo"])


# == E: a press off the curves, dragged through =================================================
def e_pick():
    st.click(V(20, -40, 0), towards=V(0, 0, 0))


def e_drag():
    h.check("E: the line is picked", tool().curves == [s["line"]], tool().curves)
    st.press(V(25, -30, 0))
    seen, end = [], None
    for y in range(-31, -51, -1):
        end = st.drag_to(V(25, y - 0.5, 0), steps=1)
        d = tool().distance()
        curves = st.preview().get("curves", [])
        ok = len(curves) == 1 and all(abs(p[1] - (-40.0 - d)) < 1e-6 for p in curves[0])
        seen.append((y - 0.5, d, ok and shown_in_boxes() == (round(d, 2), round(d, 2))))
    st.release(end)
    numbers = [d for _y, d, _ok in seen]
    h.check("E: one number all the way, through 0", all(a < b for a, b in zip(numbers, numbers[1:])), numbers)
    h.check("E: above the line it is below 0, under it above", numbers[0] < 0 < numbers[-1], numbers)
    h.check("E: boxes and preview agree", all(ok for _y, _d, ok in seen), [x for x in seen if not x[2]])
    st.esc()


# == F: the panel's Distance ======================================================================
def in_distance(text):
    from PySide6 import QtTest

    w = in_panel("Fission180OffsetDistance")
    wi.click(w)
    QtTest.QTest.keyClick(w, QtCore.Qt.Key_A, QtCore.Qt.ControlModifier)
    QtTest.QTest.keyClicks(w, text)
    QtWidgets.QApplication.processEvents()


def inside_by(what, mm):
    curves = st.preview().get("curves", [])
    got = box_of([p for c in curves for p in c]) if curves else ()
    h.check("F: %s: %g mm inside" % (what, mm), same(got, grown(-mm), 1e-5), (got, tool().distance()))
    texts = st.box_texts()
    h.check("F: ... and the box by the arrow says so", texts[:1] == ["-%g mm" % mm], texts)


def f_typed():
    in_distance("-4")
    inside_by("-4", 4)
    in_distance("-4")
    inside_by("-4 once more", 4)
    in_distance("4")
    texts = st.box_texts()
    h.check("F: 4 is outside", tool().distance() == 4 and texts[:1] == ["4 mm"], texts)
    in_distance("-2*2.5")
    inside_by("-2*2.5", 5)
    in_distance("-0.1 in")
    inside_by("-0.1 in", 2.54)
    in_distance("-30")
    inside_by("-30 does not fit", 14.99)
    message = tool().panel.message.text()
    h.check("F: ... and the panel says so", "-30 mm does not fit: limited to -14.99 mm" in message, message)
    in_distance("-2.54")
    inside_by("-2.54", 2.54)
    h.shot("F-panel")
    wi.click(in_panel("Fission180OffsetOK"))


def f_made():
    h.check("F: OK makes it inside", len(new()) == 4 and same(box(new()), grown(-2.54)), box(new()))
    st.undo()


# == G: Symmetric ====================================================================================
def g_symmetric():
    di.choose(in_panel("Fission180OffsetDirection"), "Symmetric")
    st.click(V(37.0711, 32.0711, 0), towards=V(0, 0, 0))


def radii():
    return sorted(
        round(((c[0][0] - 30) ** 2 + (c[0][1] - 25) ** 2) ** 0.5, 4)
        for c in st.preview().get("curves", [])
    )


def g_minus():
    h.check("G: the circle is picked", tool().curves == [s["circle"]], tool().curves)
    st.keys("-2\t")
    h.check("G: -2 is 2 on both sides", radii() == [8.0, 12.0], radii())
    h.check("G: ... and the boxes say 2", shown_in_boxes() == (2.0, 2.0), shown_in_boxes())
    a = arrow()
    s["side"] = ((a.foot[0] - a.direction[0] * 2, a.foot[1] - a.direction[1] * 2), a.direction)
    seen = drag([1.5, 1.0, 0.5, -0.5, -2.0, -5.0], still=lambda now: shown_in_boxes() == (now, now))
    numbers = [n for _at, n, _w in seen]
    h.check(
        "G: dragged past the circle it stops at 0 and stays there",
        numbers[2] > 0 and numbers[3:] == [0.0, 0.0, 0.0] and all(w for _a, _n, w in seen),
        seen,
    )
    h.check("G: no offset at 0", radii() == [] and not in_panel("Fission180OffsetOK").isEnabled())
    st.keys("2\n")


def g_made():
    sk = st.sketch()
    got = sorted(round(sk.Geometry[i].Radius, 6) for i in new())
    h.check("G: circles of 8 and 12", got == [8.0, 12.0], got)
    st.undo()


# == H: a parameter ===================================================================================
def h_parameter():
    from fission180 import parameters

    parameters.add_user(App.ActiveDocument, "Gap", "mm", "2", "")
    di.choose(in_panel("Fission180OffsetDirection"), "One Side")
    st.click(V(-80, 5, 0), towards=V(0, 0, 0))


def h_type():
    st.keys("-Gap*2\n")


def h_made():
    from fission180 import parameters

    ids = new()
    h.check("H: -Gap*2 is 4 mm inside", len(ids) == 4 and same(box(ids), grown(-4)), box(ids) if ids else None)
    index, value = dimension()
    path = ".Constraints[%s]" % index
    formula = parameters.expressions_of(st.sketch()).get(path, "")
    h.check("H: its dimension follows the parameter", value is not None and abs(value - 4) < 1e-9 and "Gap" in formula, (value, formula))
    parameters.set_user(App.ActiveDocument, "Gap", "3")
    App.ActiveDocument.recompute()
    h.check("H: Gap 3: 6 mm inside", same(box(ids), grown(-6)), box(ids))
    st.sketch_ok("H")


# == I: the dimension of a finished offset ======================================================
def i_make():
    st.keys("3\n")


def edit_dimension(index):
    point = si.dimension_label(st.sketch(), index)
    h.move(h.screen_point(point + V(2, 1, 0)))
    h.move(h.screen_point(point))
    h.double_click(point)


def i_open():
    ids = new()
    h.check("I: an offset 3 mm out", len(ids) == 4 and same(box(ids), grown(3)), box(ids) if ids else None)
    s["ids"], s["dim"] = ids, dimension()[0]
    s["count"] = (len(st.sketch().Geometry), len(st.sketch().Constraints))
    s["undo"] = len(App.ActiveDocument.UndoNames)
    edit_dimension(s["dim"])


def i_type():
    h.check("I: a double-click opens the box", st.session().editor is not None)
    si.type_text("-4")


def i_flipped():
    sk = st.sketch()
    h.check("I: -4: the offset is 4 mm inside", same(box(s["ids"]), grown(-4)), box(s["ids"]))
    h.check("I: its dimension says 4", abs(sk.Constraints[s["dim"]].Value - 4) < 1e-9)
    h.check("I: nothing was made or lost", (len(sk.Geometry), len(sk.Constraints)) == s["count"])
    h.check("I: the rectangle stayed", same(box(s["rect"]), RECT), box(s["rect"]))
    h.check("I: one undo step", len(App.ActiveDocument.UndoNames) == s["undo"] + 1, App.ActiveDocument.UndoNames[:2])
    st.sketch_ok("I")
    h.shot("I-other-side")
    st.undo()


def i_undone():
    h.check("I: one Ctrl+Z: 3 mm outside again", same(box(s["ids"]), grown(3)), box(s["ids"]))
    edit_dimension(s["dim"])


def i_too_far():
    si.type_text("-40")


def i_refused():
    editor = st.session().editor
    said = editor.reason() if editor is not None else ""
    h.check("I: -40 is refused with the largest that fits", "at most 14.99 mm" in said, said)
    h.check("I: ... and nothing moved", same(box(s["ids"]), grown(3)), box(s["ids"]))
    h.shot("I-too-far")
    st.esc()


# == J: any other dimension =========================================================================
def j_open():
    edit_dimension(s["length"])


def j_type():
    h.check("J: the line's length opens", st.session().editor is not None)
    s["undo"] = len(App.ActiveDocument.UndoNames)
    si.type_text("-20")


def j_refused():
    editor = st.session().editor
    said = editor.reason() if editor is not None else ""
    h.check("J: -20 on a length is refused as ever", said.startswith("The value must be more than 0."), said)
    h.check("J: the line stays 50 mm", abs(st.sketch().Geometry[s["line"]].length() - 50) < 1e-9)
    h.check("J: no undo step", len(App.ActiveDocument.UndoNames) == s["undo"])
    st.esc()


def finish():
    h.check("no pop-up", not h.popups(), h.popups())
    h.ribbon("Finish Sketch")


def finished():
    h.check("the sketch closes", h.in_sketch() is None)


PICK = [offset_on, pick_rectangle, picked_rectangle]

h.run(
    "sketch_offset_sign",
    si.watched(
        st.start_steps("SketchOffsetSign")
        + [reference]
        + PICK + [a_type, a_inside, a_made, a_undone]
        + PICK + [b_in, b_out, b_in_again, b_made]
        + PICK + [c_flip, c_flipped, c_back, d_zero, d_is_zero, d_nothing, d_ended]
        + [offset_on, e_pick, e_drag]
        + PICK + [f_typed, f_made]
        + [offset_on, g_symmetric, g_minus, g_made]
        + [offset_on, h_parameter, h_type, h_made]
        + [offset_on, pick_rectangle, i_make, i_open, i_type, i_flipped, i_undone, i_too_far, i_refused]
        + [j_open, j_type, j_refused, finish, finished]
    ),
    paced_by="state",
)  # fmt: skip
