# SPDX-License-Identifier: LGPL-2.1-or-later
"""The FORM workspace in the Light, Neon Lights and Dark looks, switched while a form is open: pictures of
a symmetrical body with creases, a picked face and the manipulator, in the three display modes; the
body, its lines and what is picked never have nearly the same colour."""

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i


def a_box():
    from fission180 import form_cage as fc

    cage = fc.box(50, 40, 30, (4, 2, 2))
    cage.creases = {e for e in cage.edges() if all(cage.points[p][2] == 15 for p in e)
                    and any(all(abs(cage.points[p][k]) == v for p in e) for k, v in ((0, 25), (1, 20)))}  # fmt: skip
    cage.symmetry = [{"kind": "mirror", "origin": [0, 0, 0], "normal": [1, 0, 0], "on": [[25, 0, 0]]}]
    f.session().edit("Box", cage)
    h.fit()
    h.ribbon("Edit Form")


def a_pick():
    f.click("faces", f.nearest("faces", 6, -20, -7))
    f.click("edges", f.nearest("edges", 6, -10, 15), f.CTRL)


def look(name):
    def switch():
        from fission180 import theme

        theme.set_theme(name)

    def shot():
        h.shot(name)
        view = f.session().view
        colours = {n: tuple(p.rgb[0].getValue()) for n, p in (
            ("lines", view.lines.colour), ("picked", view.picked_lines.colour),
            ("other side", view.partner_lines.colour))}  # fmt: skip
        colours["body"] = tuple(view.paint.diffuseColor[0].getValue())
        names = sorted(colours)
        close = [(a, b) for a in names for b in names if a < b
                 and sum(abs(x - y) for x, y in zip(colours[a], colours[b])) < 0.35]  # fmt: skip
        h.check("%s: told apart" % name, not close, (close, colours))

    return [switch, shot]


def modes():
    f.session().set_mode("Control Frame")


def modes_shot():
    h.shot("frame")
    h.task_button("Cancel")


h.run("form_looks", [i.new_design("FormLooks"), lambda: h.ribbon("Create Form"), a_box, a_pick]
      + look("light") + look("neon") + look("dark") + [modes, modes_shot], paced_by="state")  # fmt: skip
