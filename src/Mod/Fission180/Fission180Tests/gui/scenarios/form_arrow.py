# SPDX-License-Identifier: LGPL-2.1-or-later
"""A tool's number as an arrow in the 3D view (form_tools.Option handle="arrow"), with a tool made for
this test: the picked faces moved along their normal. The arrow dragged, the value typed in its box and
in the dialog are one value; it stops at the option's limit; Esc takes the arrow away."""

from PySide import QtCore

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

keep = {}


def a_tool():
    from fission180 import form_cage as fc
    from fission180 import form_edit as fe
    from fission180 import form_tools as ft

    def run(cage, picks, values, context):
        move = fe.Move(cage, picks, fe.frame(cage, picks, fe.SELECTION))
        return cage.copy(move.points({**fe.NONE, ("move", 2): values["far"]})), picks

    ft.TOOLS["Smooth"] = ft.Tool("Probe", ["faces"], [
        ft.number("far", "Distance", 0, high=20, handle="arrow")], run)  # fmt: skip
    f.session().edit("Box", fc.box(40, 40, 40))
    h.fit()


def a_open():
    from Fission180Tests.gui import bodies_steps as s

    s.menu("MODIFY", "Smooth")


def a_pick():
    h.check("no arrow before the pick", not f.panel().arrows)
    keep["face"] = f.nearest("faces", 12, -20, 12)
    f.click("faces", keep["face"])


def low():
    c = f.session().shown.cage
    return min(c.points[p][1] for p in c.faces[keep["face"]])


def drag(mm):
    arrow = f.panel().arrows["far"]
    a, b = arrow.base_point(), arrow.tip_point()
    grab = a + (b - a) * 0.6
    way = (b - a).normalize()
    h.uncover(grab)
    h.drag(h.screen_point(grab), h.screen_point(grab + way * mm))


def b_drag():
    h.check("the arrow", list(f.panel().arrows) == ["far"])
    h.shot("arrow")
    drag(8)


def b_dragged():
    far = f.panel().values["far"]
    h.check("dragged about 8", 6 < far < 10, far)
    h.check("the dialog shows it", abs(f.panel().rows["far"][3]() - far) < 1e-6)
    h.check("the faces follow", abs(low() - (-20 - far)) < 0.6, low())
    drag(60)


def b_limit():
    h.check("no further than 20", f.panel().values["far"] == 20, f.panel().values)
    h.check("one face still picked", f.picked("faces") == [keep["face"]], f.picked("faces"))
    f.type_in("far", "5")


def c_typed():
    h.check("5 typed: the arrow too", abs(f.panel().arrows["far"].value() - 5) < 1e-9)
    h.press(QtCore.Qt.Key_Escape)


def c_gone():
    h.check("Esc: as it was", f.panel() is None and f.heights() == [-20, 0, 20])
    h.shot("end")


h.run("form_arrow", [i.new_design("FormArrow"), lambda: h.ribbon("Create Form"), a_tool, a_open, a_pick,
                     b_drag, b_dragged, b_limit, c_typed, c_gone], paced_by="state")  # fmt: skip
