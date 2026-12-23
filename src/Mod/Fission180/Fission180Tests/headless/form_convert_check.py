# SPDX-License-Identifier: LGPL-2.1-or-later
"""A solid's faces turned into a form, in real FreeCAD: sound, closed where the body is, within the
tolerance asked for, the volume worked out by hand. Run by unit/test_form_convert_freecad.py.

    freecadcmd -c "from Fission180Tests.headless import form_convert_check as c; c.main()" """

import math

import Part
from FreeCAD import Vector as V

from fission180 import form_cage as fc, form_convert as convert, form_modify_base as base
from fission180 import form_subdiv as fs

DONE = []


def check(name, good, more=""):
    DONE.append(name)
    print("form convert check %s %s %s" % ("ok" if good else "BAD", name, more), flush=True)


def one(name, shape, volume=None, most=1000, closed=True, **more):
    try:
        cage, found = convert.from_shape(shape, **more)
    except Exception as exc:
        check(name, False, repr(exc))
        return None, None
    good = not base.unsound(cage) and cage.is_closed() == closed and len(cage.faces) <= most
    good = good and found["off"] <= found["tolerance"]
    text = "%d faces, %.4f mm off" % (len(cage.faces), found["off"])
    if volume is not None:
        got = fs.Refined(cage, 3).volume()
        # (a skin that is off by the tolerance changes the volume by no more than this)
        good = good and abs(got - volume) <= shape.Area * found["tolerance"]
        text += ", %.1f of %.1f mm3" % (got, volume)
    check(name, good, text)
    return cage, found


def main():
    pi = math.pi
    box = Part.makeBox(30, 20, 10)
    cage, _ = one("box", box, 6000, 24)
    check("box: its edges are creases", len(cage.creases) == 24)
    check("box: exact", abs(fs.Refined(cage, 2).volume() - 6000) < 1e-6)
    one("cylinder", Part.makeCylinder(10, 30), 3000 * pi, 60)
    one("cone", Part.makeCone(10, 5, 20), pi * 20 / 3 * (100 + 50 + 25), 60)
    one("cone with a tip", Part.makeCone(10, 0, 20), pi * 20 / 3 * 100, 120)
    cage, _ = one("ball", Part.makeSphere(10), 4000 * pi / 3, 100)
    check("ball: smooth all over", not cage.creases)
    one("ring", Part.makeTorus(20, 5), 2 * pi**2 * 20 * 25, 200)
    one("hole", box.cut(Part.makeCylinder(4, 10, V(15, 10, 0))), 6000 - 160 * pi, 150)
    two = box.cut(Part.makeCylinder(3, 10, V(8, 10, 0))).cut(Part.makeCylinder(5, 10, V(21, 10, 0)))
    one("two holes", two, 6000 - 340 * pi, 500)
    corner = [
        V(0, 0, 0),
        V(30, 0, 0),
        V(30, 10, 0),
        V(10, 10, 0),
        V(10, 30, 0),
        V(0, 30, 0),
        V(0, 0, 0),
    ]
    angle = Part.Face(Part.makePolygon(corner)).extrude(V(0, 0, 8))
    one("angle", angle, 4000, 100)
    one("half a cylinder", Part.makeCylinder(10, 30, V(0, 0, 0), V(0, 0, 1), 180), 1500 * pi, 200)
    # one edge of 10 rounded by 3 takes (1 - pi / 4) * 9 * 10 away
    one("one round", box.makeFillet(3, [box.Edges[0]]), 6000 - (1 - pi / 4) * 90, 300)
    rounded = box.makeFillet(3, box.Edges)
    one("all round", rounded, rounded.Volume, 900)
    tee = Part.makeCylinder(10, 30).fuse(Part.makeCylinder(5, 30, V(0, 0, 15), V(1, 0, 0)))
    one("two tubes", tee, tee.Volume, 1200)
    one("a tighter tolerance", Part.makeCylinder(10, 30), 3000 * pi, 300, tolerance=0.001)
    # single faces: open
    cage, _ = one("the tube alone", Part.makeCylinder(10, 30), closed=False, faces=[0])
    check("the tube alone: two rims", len(cage.rim()) == 24)
    cage, _ = one("6 by 3", Part.makeCylinder(10, 30), closed=False, faces=[0], spacing=(6, 3))
    check("6 by 3: 18 faces", len(cage.faces) == 18)
    one("a flat face", box, closed=False, faces=[5], most=4)
    for name, words, more in (
        ("no tolerance", "more than 0", {"tolerance": 0}),
        ("no faces", "no faces", {"faces": []}),
    ):
        try:
            convert.from_shape(box, **more)
            check(name, False, "nothing was said")
        except fc.FormError as exc:
            check(name, words in str(exc), str(exc))
    print("form convert check done %d" % len(DONE), flush=True)
