# SPDX-License-Identifier: LGPL-2.1-or-later
"""Helpers of the FORM workspace's scenarios: where a point, an edge or a face of the open form is on
the screen, and clicks and drags there with the mouse."""

import numpy as np
from PySide import QtCore, QtWidgets

import FreeCAD as App

from Fission180Tests.gui import harness as h

V = App.Vector
SHIFT, CTRL, ALT = QtCore.Qt.ShiftModifier, QtCore.Qt.ControlModifier, QtCore.Qt.AltModifier


def ui():
    from fission180 import form_ui

    return form_ui


def session():
    return ui().current()


def cage():
    return session().cage


def panel():
    return session().panel


def tab():
    from fission180 import shell

    ribbon = shell.ribbon()
    return ribbon.current_tab(), [t for t, b in ribbon.tab_buttons.items() if b.isVisible()]


def box(size=40.0, faces=2):
    """Create Form and a box with real clicks."""
    def ok():
        field("direction").setCurrentText("Symmetric")
        for side in ("length", "width", "height"):
            type_in(side, "%g" % size)
            field(side + "_faces").setValue(faces)

    def done():
        h.task_button("OK")

    return [lambda: h.ribbon("Create Form"), lambda: h.ribbon("Box"), top_plane, ok, done, h.fit]


def top_plane():
    """The Top plane for the open dialog's Plane box, clicked."""
    from Fission180Tests.gui import plane_input

    plane_input.click_square("XY_Plane")


def plane_spot(role="XY"):
    """A place on one of the origin's squares while a tool waits for a plane."""
    picker = panel().outside.planes
    name = next(r for r in picker.objects if r.startswith(role))
    base, _normal, u, v = picker._frame(name)
    spots = [base + u * a + v * b for a in np.linspace(-80, 80, 161) for b in np.linspace(-80, 80, 161)
             if picker.on_square(name, u * a + v * b)]  # fmt: skip
    clear = [p for p in spots[:: max(1, len(spots) // 60)] if picker.plane_at(_coin(p)) == name]
    return (clear or spots)[len(clear or spots) // 2]


def _coin(p):
    x, y = h.view().getPointOnViewport(p)
    return int(x), int(y)


def make(label, values, plane="XY"):
    """Steps: a shape of CREATE on an origin plane, its values typed, OK."""
    def opened():
        from Fission180Tests.gui import bodies_steps as s

        s.menu("CREATE", label)

    def typed():
        for name, value in values.items():
            if isinstance(value, str):
                field(name).setCurrentText(value)
            elif isinstance(value, int):
                field(name).setValue(value)
            else:
                type_in(name, "%g" % value)

    return [opened, lambda: h.click(plane_spot(plane)), typed, lambda: h.task_button("OK")]


CUBE = {"length": 40.0, "width": 40.0, "height": 40.0, "direction": "Symmetric"}


def field(name):
    return panel().form.findChild(QtWidgets.QWidget, "Fission180Form_" + name)


def type_in(name, text):
    """A value typed in a row of the open tool."""
    from Fission180Tests.gui import mesh_steps

    row = panel().rows[name][3].__self__ if hasattr(panel(), "rows") else getattr(panel(), name)
    mesh_steps.type_field(row, text)


def place(kind, one):
    """Where a point, an edge's middle or a face's middle is drawn, in the design."""
    look = session().base.look
    if kind == "points":
        at = look.points[look.verts[one]]
    elif kind == "edges":
        from fission180 import form_cage as fc

        chain = look.chain_of[fc.edge(*one)]
        at = look.points[chain[len(chain) // 2]] if len(chain) > 2 else look.points[chain].mean(0)
    else:
        rows = np.nonzero(look.source == one)[0]
        corners = look.points[look.corner[np.isin(look.poly, rows)]]
        middle = corners.mean(0)
        at = corners[np.argmin(((corners - middle) ** 2).sum(1))]
        if len(rows) == 1:
            at = middle
    return session().placement.multVec(V(*[float(x) for x in at]))


def nearest(kind, *where):
    """The point, edge or face whose place on the screen's side is nearest to (x, y, z)."""
    c = cage()
    names = {"points": range(len(c.points)), "edges": list(c.edges()), "faces": range(len(c.faces))}[kind]
    return min(names, key=lambda n: (place(kind, n) - V(*where)).Length)


def pixel(kind, one):
    return h.screen_point(place(kind, one))


def click(kind, one, modifiers=QtCore.Qt.NoModifier):
    h.click(place(kind, one), modifiers)


def picked(kind):
    s = session()
    picks = s.panel.picks() if s.panel is not None else s.picks
    return list(picks[kind])


def steps_made():
    from fission180 import bodies

    return [o for o in App.ActiveDocument.Objects if bodies.kind(o) == "Form"]


def triad():
    return panel().triad


def drag_arrow(index, mm, modifiers=QtCore.Qt.NoModifier, steps=10):
    """Drag the manipulator's arrow `index` this far along its axis."""
    t = triad()
    grab = t.center + t.axes[index] * (t.size * 0.8)
    h.uncover(grab)
    h.drag(h.screen_point(grab), h.screen_point(grab + t.axes[index] * mm), steps, modifiers=modifiers)


def edit_box(name):
    return panel().form.findChild(QtWidgets.QWidget, "Fission180EditForm_" + name)


def choose(name, text):
    edit_box(name).setCurrentText(text)


def heights():
    return sorted({round(float(z), 2) for z in cage().points[:, 2]})
