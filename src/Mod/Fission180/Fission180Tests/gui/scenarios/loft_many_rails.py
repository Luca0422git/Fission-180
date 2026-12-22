# SPDX-License-Identifier: LGPL-2.1-or-later
"""Lofts with four rails, and closed lofts with a centerline and with rails, clicked with the
mouse (the sketches are made by the design's steps).

Path A: circles of radius 10 at z 0 and 40, four arc rails bulging to radius 15 half way up (on
        x and on y). Loft, click both circles, the Rails box, the four rails one after the
        other: a barrel whose volume is the sum of its round sections. OK, edit, take the
        rails away with the box's X: a cylinder; Cancel: the barrel.
Path B: four circles of radius 5 round a ring of radius 30. Loft, Rails box, click the circle of
        radius 35; Guide Type Centerline, its box, click the circle of radius 30; the Profiles
        box, the four small circles in order, Closed: a torus, 2 pi^2 R r^2, along the
        centerline. Guide Type Rails (the rail is still picked): the torus again. OK."""

import math

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps
from Fission180Tests.gui import sweep_loft_steps as st

V = App.Vector
R = 42.5  # an arc through (10, 0), (15, 20), (10, 40)
HALF = math.degrees(math.asin(20.0 / R))
TORUS = 2 * math.pi**2 * 30 * 25
s = {}


def bulge(z):
    return 15.0 - R + math.sqrt(R * R - (z - 20.0) ** 2)


BARREL = st.simpson(lambda z: math.pi * bulge(z) ** 2, 0.0, 40.0)


def panel():
    return st.panel("loft")


def design(name, steps):
    from Fission180Tests.golden.builder import Builder

    doc = App.newDocument(name)
    builder = Builder(doc)
    for step in steps:
        builder.run(dict(step, op="sf_curves"))
    doc.recompute()
    doc.clearUndos()
    for step in steps:
        builder.objects[step["id"]].ViewObject.Visibility = True
    h.fit()


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    arcs = [
        {"arc": [15.0 - R, 20, R, -HALF, HALF]},
        {"arc": [R - 15.0, 20, R, 180 - HALF, 180 + HALF]},
    ]
    design(
        "ManyRails",
        [
            {"id": "low", "plane": "XY", "curves": [{"circle": [0, 0, 10]}]},
            {"id": "high", "plane": "XY", "offset": 40, "curves": [{"circle": [0, 0, 10]}]},
            {"id": "rx", "plane": "XZ", "curves": arcs},
            {"id": "ry", "plane": "YZ", "curves": arcs},
        ],
    )


def loft_start():
    st.menu("Loft")


def click_low():
    h.fit()
    h.click(V(4, -4, 0))


def click_high():
    h.click(V(4, -4, 40))


def rails_box():
    h.fit()
    ui.click(panel().fields["rails"].button)


def profiles_box():
    p = panel()
    h.check("four rails", p is not None and len(p.rails) == 4, p and p.rails)
    ui.click(p.fields["profiles"].button)


def rail(k, point):
    def click_rail():
        p = panel()
        h.check("%d rails so far" % k, p is not None and len(p.rails) == k, p and p.rails)
        h.check("clicked rail %d" % (k + 1), h.click_edge(point))

    return click_rail


def barrel():
    p = panel()
    h.caught_up(p)
    h.check("four rails", len(p.rails) == 4, p.rails)
    h.check("a barrel", st.near(st.total_volume(), BARREL, 1e-5), (st.total_volume(), BARREL))
    h.check("no complaint", not p.message.text(), p.message.text())
    h.shot("1-four-rails")
    h.task_button("OK")


def barrel_kept():
    h.check("dialog closed", not Gui.Control.activeDialog())
    h.check("double-click Loft 1", st.edit_in_timeline("Loft 1"))


def rails_cleared():
    p = panel()
    h.check("four rails read back", p is not None and len(p.rails) == 4, p and p.rails)
    ui.click(p.fields["rails"].clear)
    h.caught_up(p)


def cylinder():
    want = math.pi * 100 * 40
    h.check("without rails: a cylinder", st.near(st.total_volume(), want, 1e-5), st.total_volume())
    h.task_button("Cancel")


def barrel_again():
    h.check("Cancel: the barrel", st.near(st.total_volume(), BARREL, 1e-5), st.total_volume())
    App.closeDocument(App.ActiveDocument.Name)


def ring_setup():
    design(
        "Ring",
        [
            {"id": "p0", "plane": "XZ", "curves": [{"circle": [30, 0, 5]}]},
            {"id": "p1", "plane": "YZ", "curves": [{"circle": [30, 0, 5]}]},
            {"id": "p2", "plane": "XZ", "curves": [{"circle": [-30, 0, 5]}]},
            {"id": "p3", "plane": "YZ", "curves": [{"circle": [-30, 0, 5]}]},
            {"id": "mid", "plane": "XY", "curves": [{"circle": [0, 0, 30]}]},
            {"id": "out", "plane": "XY", "curves": [{"circle": [0, 0, 35]}]},
        ],
    )


def ring_click(k, point):
    def click_circle():
        p = panel()
        h.check("%d profiles so far" % k, p is not None and len(p.profiles) == k, p and p.profiles)
        h.click(point)

    return click_circle


def ring_closed():
    p = panel()
    h.check("four profiles", p is not None and len(p.profiles) == 4, p and p.profiles)
    hole_steps.click_checkbox(p.closed)


def on_ring(radius):
    """A place of the ring's circles away from the small ones."""
    a = math.radians(-45)
    return V(radius * math.cos(a), radius * math.sin(a), 0)


def rail_click():
    h.check("clicked the rail", h.click_edge(on_ring(35)))


def to_centerline():
    p = panel()
    h.check("a rail", len(p.rails) == 1, p.rails)
    h.check("choose Centerline", ui.choose(p.guide, "Centerline"))


def line_box():
    ui.click(panel().fields["centerline"].button)


def line_click():
    h.check("clicked the centerline", h.click_edge(on_ring(30)))


def to_profiles():
    p = panel()
    h.check("a centerline", len(p.centerline) == 1, p.centerline)
    ui.click(p.fields["profiles"].button)


def torus():
    p = panel()
    h.caught_up(p)
    h.check("no complaint", not p.message.text(), p.message.text())
    h.check("a torus", st.near(st.total_volume(), TORUS, 2e-5), (st.total_volume(), TORUS))
    h.shot("2-ring-line")
    h.check("choose Rails", ui.choose(p.guide, "Rails"))


def torus_rail():
    p = panel()
    h.caught_up(p)
    h.check("the rail is still picked", len(p.rails) == 1, p.rails)
    h.check("a torus with a rail", st.near(st.total_volume(), TORUS, 2e-5), st.total_volume())
    h.task_button("OK")


def done():
    h.check("dialog closed", not Gui.Control.activeDialog())
    h.check("kept", st.near(st.total_volume(), TORUS, 2e-5), st.total_volume())


h.run(
    "loft_many_rails",
    [
        setup,
        loft_start,
        rails_box,
        rail(0, V(bulge(20), 0, 20)),
        rail(1, V(0, bulge(20), 20)),
        rail(2, V(-bulge(20), 0, 20)),
        rail(3, V(0, -bulge(20), 20)),
        profiles_box,
        click_low,
        click_high,
        barrel,
        barrel_kept,
        rails_cleared,
        cylinder,
        barrel_again,
        ring_setup,
        loft_start,
        rails_box,
        rail_click,
        to_centerline,
        line_box,
        line_click,
        to_profiles,
        ring_click(0, V(31, 0, 1)),
        ring_click(1, V(0, 31, 1)),
        ring_click(2, V(-31, 0, 1)),
        ring_click(3, V(0, -31, 1)),
        ring_closed,
        torus,
        torus_rail,
        done,
    ],
    paced_by="state",
)
