# SPDX-License-Identifier: LGPL-2.1-or-later
"""Real-input helpers for the sketch3d_* scenarios of 3D constraints, dimensions, fillets and
handles. Kept outside scenarios/ because every file there is run as a scenario."""

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import sketch_input as si
from Fission180Tests.gui import sketch_tools_steps as st

V = App.Vector
s = st.s


def curves():
    from fission180 import sketch3d

    return sketch3d.curves_of(s["sk"])


def points():
    from fission180 import sketch3d

    obj = curves()
    return sketch3d.resolved_points(obj, s["sk"]) if obj is not None else []


def cons():
    from fission180 import sketch3d_constrain

    obj = curves()
    return [c.text() for c in sketch3d_constrain.constraints(obj)] if obj is not None else []


def value(name):
    obj = curves()
    return getattr(obj, name).Value if obj is not None and name in obj.PropertiesList else None


def layer():
    from fission180 import sketch3d_ui

    return sketch3d_ui.layer(st.session(), create=False)


def near(p, q, tol=1e-6):
    return len(p) == len(q) and all(abs(a - b) <= tol for a, b in zip(p, q))


def undo_names():
    return list(App.ActiveDocument.UndoNames)


def pixel(point):
    """The widget pixel of a sketch point."""
    return h.screen_point(st.g(V(*point)))


def hover(pos):
    for f in (24, 12, 4, 0):
        h.move(pos + QtCore.QPoint(f, f // 2))
    h.view_drawn()


def click_pos(pos):
    hover(pos)
    QtTest.QTest.mouseClick(h.gl_widget(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
    QtWidgets.QApplication.processEvents()


def click(*point):
    """Hover, then click the sketch point (x, y, z)."""
    click_pos(pixel(point))


def middle(a, b, f=0.5):
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def click_manipulator(plane):
    t = st.tool()
    corners = t.manipulator.corners.get(plane) if t is not None else None
    if not corners:
        h.check("the manipulator shows its %s plane" % plane, False)
        return
    click(*[sum(c[i] for c in corners) / 4.0 for i in range(3)])


def mark_pixel(number):
    """The middle of a dimension's text or a constraint's sign, as a widget pixel."""
    from fission180 import sketch3d_marks

    marks = layer().marks
    marks.update()
    for n, kind, point, _half in marks.spots:
        if n == number:
            pos = pixel(point)
            return pos - QtCore.QPoint(0, sketch3d_marks.TEXT_PX // 2) if kind == "text" else pos
    h.check("mark %d is drawn" % number, False, marks.spots)
    return QtCore.QPoint(5, 5)


def look(height=90.0, at=V(5, 0, 10), way=V(1, -1, 1)):
    """An isometric view of the sketch, with a fine grid."""
    from fission180 import grid_ui

    grid_ui.put("Subdivisions", 10)
    grid_ui.apply_subdivisions()
    h.view().viewIsometric()
    cam = h.view().getCameraNode()
    try:
        cam.height.setValue(height)
    except Exception:
        pass
    cam.position.setValue(*(at + way * 100))
    QtWidgets.QApplication.processEvents()


def three_d_on():
    si.palette_click("Fission180Palette_sketch3d")


def drawn(lines=(), arcs=()):
    """3D curves put in directly (what a scenario does not test itself), one undo step."""
    from fission180 import sketch3d

    doc = App.ActiveDocument
    doc.openTransaction("curves")
    for line in lines:
        ties = [sketch3d.ORIGIN_TIE if near(p, (0, 0, 0)) else "" for p in line]
        sketch3d.add_line(s["sk"], line[0], line[1], *ties)
    for arc in arcs:
        sketch3d.add_arc(s["sk"], *arc)
    doc.commitTransaction()
    layer().changed()
