# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch pattern stays a pattern after OK (the known issue of 0.1.0-beta.4.5.0 and before:
"A sketch pattern cannot be edited after OK. Its copies stay tied to the original, but there is
no pattern to double-click and change").

Fusion: a sketch Rectangular / Circular Pattern shows a glyph next to the original; double-click
it (or right-click > Edit Pattern) and its dialog opens again with its objects and values;
change them, OK: the copies follow, one undo step. A double-click on a copy selects its chain,
as on any curve.

The double-clicks go through the X server (x_input: XTEST), as a person's mouse does.

A sketch on the XY plane: a 10 mm square, fully constrained, at (-60, -10).
  A  Rectangular Pattern with the square selected: Quantity 4, Distance 60 (Extent), OK:
     three copies 20 mm apart, the sketch still fully constrained; the pattern's glyph shows
     beside the square's lower left corner
  B  a double-click on the glyph: the pattern's panel opens again with the square as its
     Objects, Quantity 4 and Distance 60
  C  Quantity 6, OK: five copies 12 mm apart; the three there before are the same curves
  D  Ctrl+Z: the edit is one undo step (three copies 20 mm apart again); Ctrl+Y: five
  E  a right-click on the glyph: the menu has Edit Pattern; it opens the panel; Cancel leaves
     the pattern as it was
  F  a double-click on a copy selects its chain (the copy's four sides), no panel
  G  a Mirror of a circle about the Y axis: its glyph on the axis; a double-click on it
     opens the MIRROR panel with the circle and the axis; Cancel
"""

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st
from Fission180Tests.gui import x_input as x

V = App.Vector
s = st.s
SIZE = 10.0
X0, Y0 = -60.0, -10.0


def px(point):
    return h.screen_point(st.g(point))


def _box():
    return Gui.getMainWindow().findChild(QtWidgets.QFrame, "Fission180SketchPatternPanel")


def _child(name):
    from fission180 import sketch_panel_buttons

    return sketch_panel_buttons.find(_box(), name)


def _button(text):
    from fission180 import sketch_panel_buttons

    box = _box()
    if box is None:
        return None
    row = sketch_panel_buttons.row_of(box)
    found = box.findChildren(QtWidgets.QPushButton)
    found += row.findChildren(QtWidgets.QPushButton) if row is not None else []
    hits = [b for b in found if b.text().replace("&", "") == text]
    return hits[0] if hits else None


def _press(text):
    from PySide6 import QtTest

    button = _button(text)
    if h.check("the panel has %s" % text, button is not None and button.isEnabled()):
        QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
        QtWidgets.QApplication.processEvents()


def _records():
    from fission180 import sketch_pattern_record as records

    return records.records(s["sk"])


def _copies():
    """{instance: [geometry index]} of the sketch's pattern now."""
    from fission180 import sketch_pattern_record as records

    found = _records()
    return records.resolve(s["sk"], found[0])["instances"] if found else {}


def _starts():
    """The x of each copy's first line's start (its bottom left corner), by instance."""
    sk = s["sk"]
    return {k: round(sk.Geometry[geos[0]].StartPoint.x, 6) for k, geos in _copies().items()}


def _ids():
    sk = s["sk"]
    return {k: [sk.getGeometryId(g) for g in geos] for k, geos in _copies().items()}


def setup():
    import Part
    import Sketcher

    h.check("the X server takes test input (XTEST)", x.available())
    sk = s["sk"]
    pts = [(X0, Y0), (X0 + SIZE, Y0), (X0 + SIZE, Y0 + SIZE), (X0, Y0 + SIZE)]
    App.ActiveDocument.openTransaction("setup")
    lines = []
    for k in range(4):
        a, b = pts[k], pts[(k + 1) % 4]
        lines.append(sk.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)), False))
    cons = [Sketcher.Constraint("Coincident", lines[k], 2, lines[(k + 1) % 4], 1) for k in range(4)]
    cons += [
        Sketcher.Constraint("Horizontal", lines[0]),
        Sketcher.Constraint("Horizontal", lines[2]),
        Sketcher.Constraint("Vertical", lines[1]),
        Sketcher.Constraint("Vertical", lines[3]),
        Sketcher.Constraint("Equal", lines[0], lines[1]),
        Sketcher.Constraint("DistanceX", lines[0], 1, lines[0], 2, SIZE),
        Sketcher.Constraint("DistanceX", -1, 1, lines[0], 1, X0),
        Sketcher.Constraint("DistanceY", -1, 1, lines[0], 1, Y0),
    ]
    sk.addConstraint(cons)
    App.ActiveDocument.commitTransaction()
    sk.solve()
    s["square"] = lines
    s["dof"] = sk.DoF
    h.check("the square is fully constrained", sk.DoF == 0, sk.DoF)


# -- A ------------------------------------------------------------------------------------------
def a_pattern():
    Gui.Selection.clearSelection()
    sk = s["sk"]
    for g in s["square"]:
        Gui.Selection.addSelection(sk.Document.Name, sk.Name, "Edge%d" % (g + 1))
    si.menu_item("CREATE", "Rectangular Pattern")
    h.wait_for(lambda: _box() is not None and _box().isVisible(), "the pattern panel")


def a_values():
    t = st.tool()
    h.check("A the square is the Objects", t is not None and sorted(t.objects) == s["square"],
            t and t.objects)
    si.type_into(_child("Fission180PatternQuantity"), "4")
    si.type_into(_child("Fission180PatternDistance"), "60")
    _press("OK")


def a_made():
    h.wait_for(lambda: _box() is None or not _box().isVisible(), "the panel to close")
    h.settle("the pattern")
    h.check("A three copies", sorted(_copies()) == [0, 1, 2], sorted(_copies()))
    starts = _starts()
    h.check("A 20 mm apart", starts == {0: X0 + 20, 1: X0 + 40, 2: X0 + 60}, starts)
    h.check("A still fully constrained", s["sk"].DoF == s["dof"], s["sk"].DoF)
    s["ids"] = _ids()
    s["count"] = len(s["sk"].Geometry)
    st.sketch_ok("A")


# -- B ------------------------------------------------------------------------------------------
class _Doubles(QtCore.QObject):
    """Counts the double-clicks Qt makes of the clicks that reach the drawing area. Under a
    heavy load (a load average of 40 on 4 cores, 2026-12-18) the X server's two clicks came
    further apart than Qt's double-click time: Qt saw two single clicks (the copy selected,
    then deselected: nothing selected, nothing logged), no double-click at all."""

    def __init__(self):
        super().__init__()
        self.count = 0

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.MouseButtonDblClick:
                self.count += 1
        except Exception:
            pass
        return False


def _glyph(kind):
    """The sketch point at the middle of the drawn glyph of the first pattern of `kind`."""
    glyphs = getattr(st.session(), "pattern_glyphs", None)
    for _index, record, drawn_kind, centre in (glyphs.drawn if glyphs is not None else []):
        if drawn_kind == kind:
            return V(centre[0], centre[1], 0)
    return None


def _real_double(point, what):
    """A real double-click on the sketch point; again (at most twice) only when Qt made no
    double-click of the two clicks (_Doubles). Returns how many Qt saw."""
    widget = h.gl_widget()
    seen = _Doubles()
    widget.installEventFilter(seen)
    try:
        for attempt in range(3):
            x.double_click(px(point))
            if seen.count:
                break
            h.note("timing", "%s, attempt %d: Qt saw two single clicks, not a double-click"
                   % (what, attempt + 1))
            Gui.Selection.clearSelection()
    finally:
        widget.removeEventFilter(seen)
    h.check("%s: Qt saw a double-click" % what, seen.count >= 1, seen.count)
    return seen.count


def b_double():
    where = _glyph("rectangular")
    if not h.check("A the pattern's glyph is drawn", where is not None):
        return
    h.check("A beside the square's lower left corner", where.x < X0 and where.y < Y0, where)
    Gui.Selection.clearSelection()
    _real_double(where, "B the glyph")
    h.wait_for(lambda: _box() is not None and _box().isVisible(), "the pattern panel again")


def b_dialog():
    t = st.tool()
    h.check("B Rectangular Pattern runs again", st.tool_title() == "Rectangular Pattern",
            st.tool_title())
    editing = t is not None and getattr(t, "edit", None) is not None
    h.check("B it edits the pattern", editing)
    h.check("B with the square as its Objects", t is not None and sorted(t.objects) == s["square"],
            t and t.objects)
    quantity = _child("Fission180PatternQuantity")
    h.check("B Quantity 4", quantity is not None and quantity.value() == 4,
            quantity and quantity.value())
    h.check("B Distance 60", t is not None and abs(float(t.values["distance"]) - 60.0) < 1e-9,
            t and t.values)
    h.check("B the glyph steps aside while the panel is open",
            not st.session().pattern_glyphs.drawn)
    h.check("B nothing changed yet", len(s["sk"].Geometry) == s["count"])
    h.shot("B-edit-pattern")


# -- C ------------------------------------------------------------------------------------------
def c_six():
    si.type_into(_child("Fission180PatternQuantity"), "6")
    t = st.tool()
    n = len(t.copies()) if t is not None else 0
    h.check("C the preview shows 5 copies of 4 lines", n == 20, n)
    h.check("C the preview is no geometry yet", len(s["sk"].Geometry) == s["count"])
    _press("OK")


def c_made():
    h.wait_for(lambda: _box() is None or not _box().isVisible(), "the panel to close")
    h.settle("the edit")
    h.check("C five copies", sorted(_copies()) == [0, 1, 2, 3, 4], sorted(_copies()))
    starts = _starts()
    want = {k: X0 + 12.0 * (k + 1) for k in range(5)}
    h.check("C 12 mm apart", all(abs(starts.get(k, 1e9) - want[k]) < 1e-6 for k in want), starts)
    ids = _ids()
    same = all(ids.get(k) == s["ids"][k] for k in (0, 1, 2))
    h.check("C the first three are the same curves", same, ids)
    h.check("C still fully constrained", s["sk"].DoF == s["dof"], s["sk"].DoF)
    h.check("C one pattern", len(_records()) == 1, len(_records()))
    st.sketch_ok("C")


# -- D ------------------------------------------------------------------------------------------
def d_undo():
    st.undo()
    h.settle("Ctrl+Z")
    h.check("D Ctrl+Z: three copies again", sorted(_copies()) == [0, 1, 2], sorted(_copies()))
    starts = _starts()
    h.check("D 20 mm apart again", starts == {0: X0 + 20, 1: X0 + 40, 2: X0 + 60}, starts)
    h.check("D the edit was one undo step", len(s["sk"].Geometry) == s["count"],
            len(s["sk"].Geometry))


def d_redo():
    st.redo()
    h.settle("Ctrl+Y")
    h.check("D Ctrl+Y: five copies", sorted(_copies()) == [0, 1, 2, 3, 4], sorted(_copies()))
    s["count"] = len(s["sk"].Geometry)


# -- E ------------------------------------------------------------------------------------------
def e_menu():
    h.wait_for(lambda: _glyph("rectangular") is not None, "the glyph back after the panel")
    Gui.Selection.clearSelection()
    pos = px(_glyph("rectangular"))
    h.move(pos)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.RightButton, QtCore.Qt.NoModifier, pos)


e_menu.done = lambda: si.marking_menu() is not None
e_menu.done_what = "the sketch's right-click menu is open"


def e_choose():
    menu = si.marking_menu()
    listing = menu.findChild(QtWidgets.QListWidget, "Fission180MarkingList")
    rows = [listing.item(i).text() for i in range(listing.count())]
    h.check("E the right-click menu on the glyph has Edit Pattern",
            any("Edit Pattern" in r for r in rows), rows)
    for i in range(listing.count()):
        if "Edit Pattern" in listing.item(i).text():
            rect = listing.visualItemRect(listing.item(i))
            h.pointer_to(listing.viewport(), rect.center())
            QtTest.QTest.mouseClick(
                listing.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, rect.center()
            )
            break
    QtWidgets.QApplication.processEvents()
    h.wait_for(lambda: _box() is not None and _box().isVisible(), "the pattern panel")
    t = st.tool()
    h.check("E Edit Pattern opens it", t is not None and getattr(t, "edit", None) is not None)
    quantity = _child("Fission180PatternQuantity")
    h.check("E Quantity 6", quantity is not None and quantity.value() == 6,
            quantity and quantity.value())
    _press("Cancel")


def e_cancelled():
    h.wait_for(lambda: _box() is None or not _box().isVisible(), "the panel to close")
    h.check("E Cancel: nothing changed", len(s["sk"].Geometry) == s["count"])
    h.check("E five copies", sorted(_copies()) == [0, 1, 2, 3, 4])


# -- F ------------------------------------------------------------------------------------------
def f_chain():
    Gui.Selection.clearSelection()
    copy = _copies()[1]
    # the bottom line of the second copy: from (X0 + 24, Y0), 10 long
    _real_double(V(X0 + 29, Y0, 0), "F a copy")
    h.settle("the double-click")
    names = set()
    for sel in Gui.Selection.getSelectionEx():
        names.update(n.rsplit(".", 1)[-1] for n in sel.SubElementNames)
    want = {"Edge%d" % (g + 1) for g in copy}
    h.check("F a double-click on a copy selects its chain", names == want, sorted(names))
    h.check("F and opens no panel", _box() is None or not _box().isVisible())
    Gui.Selection.clearSelection()


# -- G ------------------------------------------------------------------------------------------
def g_mirror():
    import Part

    from fission180 import sketch_explain
    from fission180 import sketch_mirror_tool as mt
    from fission180.ai.actions import sketch_actions as sa

    sk = s["sk"]
    doc = sk.Document
    doc.openTransaction("Mirror")
    circle = sk.addGeometry(Part.Circle(V(-30, 30, 0), V(0, 0, 1), 4.0), False)
    tool = sa._tool(mt.SketchMirror, sk, mirror_line=-2, objects=[circle], landed={},
                    linked=None, pairs=[], edit=None)
    sketch_explain.add_checked(sk, mt.SketchMirror.build(tool, False) or [])
    doc.commitTransaction()
    sk.solve()
    s["circle"] = circle
    s["count"] = len(sk.Geometry)
    h.wait_for(lambda: _glyph("mirror") is not None, "the mirror's glyph")
    where = _glyph("mirror")
    h.check("G the mirror's glyph is on the Y axis", abs(where.x) < 1e-6, where)
    h.view_drawn()
    h.shot("G-glyphs")


def g_double():
    _real_double(_glyph("mirror"), "G the mirror's glyph")
    h.wait_for(lambda: st.tool_title() == "Mirror", "the MIRROR panel")
    t = st.tool()
    h.check("G the Mirror edits the mirror", t is not None and getattr(t, "edit", None) is not None)
    h.check("G its Objects: the circle", t is not None and t.objects == [s["circle"]],
            t and t.objects)
    h.check("G its Mirror Line: the Y axis", t is not None and t.mirror_line == -2,
            t and t.mirror_line)
    h.shot("G-edit-mirror")
    st.esc()


def g_cancelled():
    h.wait_for(lambda: st.tool() is None or not st.tool().active, "the Mirror to end")
    h.check("G Esc: nothing changed", len(s["sk"].Geometry) == s["count"])


def done():
    h.ribbon("Finish Sketch")
    h.check("left the sketch", h.in_sketch() is None)


h.run(
    "sketch_pattern_edit",
    st.start_steps("SketchPatternEdit")
    + [
        setup,
        a_pattern,
        a_values,
        a_made,
        b_double,
        b_dialog,
        c_six,
        c_made,
        d_undo,
        d_redo,
        e_menu,
        e_choose,
        e_cancelled,
        f_chain,
        g_mirror,
        g_double,
        g_cancelled,
        done,
    ],
    paced_by="state",
)
