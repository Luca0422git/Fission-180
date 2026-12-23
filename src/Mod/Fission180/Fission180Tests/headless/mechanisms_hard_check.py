# SPDX-License-Identifier: LGPL-2.1-or-later
"""Mechanisms picked to break the joints (G-05), in real FreeCAD without a window: three loops that
hang on each other (Theo Jansen's leg), more cranks than needed, a grounded frame inside a component
that is moved and turned, a linkage on a carriage on rails, planet gears, parts that push each other
to a wall, holes changed under the joints, and four-bar linkages with random lengths, put together in
a random order from random places. Every place is worked out by hand (circles cut with circles).

    freecadcmd -c "from Fission180Tests.headless import mechanisms_hard_check as c; c.main()"
    FISSION180_LINKAGES=200:7    200 random linkages, seed 7 (CI: 6 of seed 1)

Prints "mechanisms OK|BAD <check> <detail>" and "mechanisms done <count>".
Fission180Tests/unit/test_mechanisms_hard_freecad.py runs it."""

import math
import os
import random
import time
import traceback

import FreeCAD as App

from Fission180Tests.headless.mechanism_check import Drag, Eye
from Fission180Tests.headless.mechanisms_check import (
    COUNT, J, Mechanism, Z, _far, after_rebuild, apart, at, bar, body_of, called, check, design,
    disc, face, flat, heading, joint, named, plate, resize, rim, rocker_angle, sketch_of,
)  # fmt: skip

V = App.Vector
HEIGHT = 4.0


def meet(p, r, q, s, side):
    """The point r from p and s from q, left (+1) or right (-1) of the way from p to q."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    d = math.hypot(dx, dy)
    along = (r * r - s * s + d * d) / (2 * d)
    up = side * math.sqrt(max(0.0, r * r - along * along))
    return (p[0] + (dx * along - dy * up) / d, p[1] + (dy * along + dx * up) / d)


def inside(frame, part, x, y=0.0, z=0.0):
    """A point of `part` in the coordinates of `frame`."""
    return J().global_placement(frame).inverse().multVec(at(part, x, y, z))


def turned_in(frame, part):
    way = J().global_placement(part).Rotation.multVec(V(1, 0, 0))
    d = J().global_placement(frame).Rotation.inverted().multVec(way)
    return math.degrees(math.atan2(d.y, d.x))


def pinned(doc, one, x, other, u, levels, **more):
    """A pin through the hole at `x` of `one` and at `u` of `other`, each part at its level (4 mm
    each) so that all the loops close."""
    x, u = (x if isinstance(x, tuple) else (x, 0.0)), (u if isinstance(u, tuple) else (u, 0.0))
    gap = HEIGHT * (levels[one.Label] - levels[other.Label] - 1)
    return joint(
        doc, "revolute", rim(one, *x, top=False), rim(other, *u), offset={"z": gap}, **more
    )


# -- 1 three loops: a leg of Theo Jansen's beach animal ----------------------------------------------------
LEG = dict(a=38.0, b=41.5, c=39.3, d=40.1, e=55.8, f=39.4, g=36.7, h=65.7, i=49.0, j=50.0, k=61.9,
           l=7.8, m=15.0)  # fmt: skip


def leg_points(turn):
    """Where the pins are, by circles alone, the crank turned `turn` degrees."""
    n = LEG
    t = math.radians(turn)
    pivot = (-n["a"], -n["l"])
    x = (n["m"] * math.cos(t), n["m"] * math.sin(t))
    top = meet(pivot, n["b"], x, n["j"], 1)
    left = meet(pivot, n["d"], top, n["e"], 1)
    low = meet(pivot, n["c"], x, n["k"], -1)
    knee = meet(left, n["f"], low, n["g"], -1)
    foot = meet(knee, n["h"], low, n["i"], -1)
    return dict(pivot=pivot, x=x, top=top, left=left, low=low, knee=knee, foot=foot)


def _triangle(p, q, r):
    """`r` in the coordinates of a part whose origin is p and whose X goes to q."""
    ux, uy = q[0] - p[0], q[1] - p[1]
    size = math.hypot(ux, uy)
    dx, dy = r[0] - p[0], r[1] - p[1]
    return ((dx * ux + dy * uy) / size, (dy * ux - dx * uy) / size), size


def jansen_leg():
    joints = J()
    doc = design("JansenLeg")
    n, p = LEG, leg_points(30)
    levels = {
        "Base": 0,
        "Crank": 1,
        "Upper": 2,
        "Lower": 3,
        "Hip": 4,
        "Strut": 5,
        "Calf": 6,
        "Shin": 7,
    }

    def lay(point, to=None):
        """Near where it will be, never quite there."""
        turn = math.degrees(math.atan2(to[1] - point[1], to[0] - point[0])) if to else 0.0
        return (point[0] + 3.0, point[1] - 2.0), turn + 4.0

    base = plate(doc, "Base", -50, -20, 20, 12, [(0, 0), p["pivot"]])
    crank = bar(doc, "Crank", n["m"], *lay((0, 0), p["x"]), z=30)
    upper = bar(doc, "Upper", n["j"], *lay(p["x"], p["top"]), z=9)
    lower = bar(doc, "Lower", n["k"], *lay(p["x"], p["low"]), z=2)
    corner, _s = _triangle(p["pivot"], p["top"], p["left"])
    hip = plate(doc, "Hip", -6, -6, 48, corner[1] + 6, [(0, 0), (n["b"], 0), corner],
                *lay(p["pivot"], p["top"]), z=-7)  # fmt: skip
    strut = bar(doc, "Strut", n["c"], *lay(p["pivot"], p["low"]), z=50)
    calf = bar(doc, "Calf", n["f"], *lay(p["left"], p["knee"]), z=1)
    toe, _s = _triangle(p["low"], p["knee"], p["foot"])
    low_, high = sorted((toe[1], 0.0))
    shin = plate(doc, "Shin", min(0, toe[0]) - 6, low_ - 6, max(n["g"], toe[0]) + 6, high + 6,
                 [(0, 0), (n["g"], 0), toe], *lay(p["low"], p["knee"]), z=12)  # fmt: skip
    joints.ground(base)
    pinned(doc, calf, 0, hip, corner, levels)  # (loose pairs first, the frame in between)
    pinned(doc, shin, n["g"], calf, n["f"], levels)
    pinned(doc, crank, 0, base, 0, levels)
    pinned(doc, hip, 0, base, p["pivot"], levels)
    pinned(doc, upper, 0, crank, n["m"], levels)
    pinned(doc, hip, n["b"], upper, n["j"], levels)
    pinned(doc, lower, 0, crank, n["m"], levels)
    pinned(doc, strut, 0, base, p["pivot"], levels)
    pinned(doc, strut, n["c"], lower, n["k"], levels)
    pinned(doc, shin, 0, strut, n["c"], levels)

    def truth(d):
        want = leg_points(heading(called(d, "Crank")))
        got = {
            "foot": at(called(d, "Shin"), *toe),
            "knee": at(called(d, "Calf"), n["f"]),
            "left": at(called(d, "Hip"), *corner),
            "low": at(called(d, "Lower"), n["k"]),
            "top": at(called(d, "Upper"), n["j"]),
        }
        return [(k, math.hypot(q.x - want[k][0], q.y - want[k][1]), 0.0) for k, q in got.items()] + [
            ("level of %s" % k, at(called(d, k), 0).z, HEIGHT * v) for k, v in levels.items()]  # fmt: skip

    drive = next(j.Label for j in joints.joints(doc)
                 if {joints.part1(j), joints.part2(j)} == {crank, base})  # fmt: skip
    m = Mechanism("jansen leg", doc, truth, drive)
    m.stands("it goes together")
    m.drive([20, 95, 170, 260, 361, 700, -45, 0])
    m.drag(crank, (n["m"], 0, 4), [(-5, 5, 0), (-20, 10, 0), (-28, -4, 0)])
    m.drag(shin, toe + (4,), [(2, 2, 0), (5, 3, 0)])
    m.reopen()
    m.drive([130, 0])


# -- 2 more cranks than it needs -------------------------------------------------------------------------------
def coupled_wheels():
    """Three equal cranks on one rod: a joint more than it needs, driven through both dead points."""
    joints = J()
    doc = design("CoupledWheels")
    base = plate(doc, "Base", -10, -10, 90, 10, [(0, 0), (40, 0), (80, 0)])
    cranks = [bar(doc, "Crank %d" % (k + 1), 20, (90 - 60 * k, 60 + k), 70 + 9 * k, 5 * k)
              for k in range(3)]  # fmt: skip
    rod = bar(doc, "Rod", 80, (10, -50), 20, 30, middle=True)
    joints.ground(base)
    for k in (1, 0, 2):
        joint(doc, "revolute", rim(cranks[k], 0, top=False), rim(base, 40 * k))
        joint(doc, "revolute", rim(rod, 40 * k, top=False), rim(cranks[k], 20))

    def truth(d):
        turns = [heading(called(d, "Crank %d" % k)) for k in (1, 2, 3)]
        end = at(called(d, "Rod"), 80)
        t = math.radians(turns[0])
        return [
            ("crank 2", apart(turns[1], turns[0]), 0.0),
            ("crank 3", apart(turns[2], turns[0]), 0.0),
            ("rod", math.hypot(end.x - 80 - 20 * math.cos(t), end.y - 20 * math.sin(t)), 0.0),
            ("rod level", apart(heading(called(d, "Rod")), 0.0), 0.0),
        ]

    m = Mechanism("coupled wheels", doc, truth, "Revolute 1")
    m.stands("it goes together")
    m.drive([33, 90, 181, 270, 360, 540, 7, 0])
    m.drag(rod, (0, 0, 4), [(-4, 3, 0), (-15, 2, 0), (-30, -8, 0)])
    m.reopen()
    m.drive([179, 180, 181, 0])


# -- 3 a grounded frame inside a component, moved and turned with it ----------------------------------------
def machine_in_a_component():
    from fission180 import components

    joints = J()
    doc = design("Nested")
    parts = [bar(doc, "Base", 60), bar(doc, "Crank", 20, (-40, 50), 25, 11),
             bar(doc, "Rod", 50, (90, 40), -70, 3), bar(doc, "Rocker", 40, (60, 5), 95, 7)]  # fmt: skip
    machine = components.new_component(doc, "Machine")
    for part in parts:
        machine.addObject(part)
    machine.Placement = App.Placement(V(15, -40, 8), App.Rotation(V(0, 0, 1), 25))
    doc.recompute()
    base, crank, rod, rocker = parts
    joints.ground(base)
    joint(doc, "revolute", rim(rod, 0, top=False), rim(crank, 20))
    joint(doc, "revolute", rim(rocker, 0, top=False), rim(base, 60))
    joint(doc, "revolute", rim(crank, 0, top=False), rim(base, 0))
    joint(doc, "revolute", rim(rod, 50, top=False), rim(rocker, 40))
    side = [0.0]

    def truth(d):
        frame = called(d, "Base")
        turned = turned_in(frame, called(d, "Crank"))
        options = {s: rocker_angle(60, 20, 50, 40, turned, s)[0] for s in (1.0, -1.0)}
        now = turned_in(frame, called(d, "Rocker"))
        if not side[0]:
            side[0] = min(options, key=lambda s: apart(options[s], now))
        rod_ = inside(frame, called(d, "Rod"), 0)
        t = math.radians(turned)
        return [
            ("rocker", apart(now, options[side[0]]), 0.0),
            ("rod on the crank", math.hypot(rod_.x - 20 * math.cos(t), rod_.y - 20 * math.sin(t)), 0.0),
            ("levels", rod_.z, 8.0),
        ]  # fmt: skip

    m = Mechanism("nested", doc, truth, "Revolute 3")
    m.stands("it goes together inside its component")
    stood = joints.global_placement(base)
    m.drive([30, 90, 200, 360, 0])
    check("nested: the grounded base has not moved",
          (joints.global_placement(base).Base - stood.Base).Length < 1e-9)  # fmt: skip
    for name, place in (
        ("moved", App.Placement(V(-90, 45, 30), App.Rotation(V(0, 0, 1), 25))),
        ("turned", App.Placement(V(20, 10, 0), App.Rotation(V(0, 0, 1), 140))),
        ("tilted", App.Placement(V(20, 10, 0), App.Rotation(V(1, 2, 0), 50))),
    ):
        was = {p.Label: inside(machine, p, 7, 3, 1) for p in parts}
        reads = [joints.value(j)[0] for j in joints.joints(doc)]
        doc.openTransaction("Move")
        machine.Placement = place
        after_rebuild(doc)
        doc.commitTransaction()
        gone = max((inside(machine, p, 7, 3, 1) - was[p.Label]).Length for p in parts)
        check("nested, %s: all of it goes along" % name, gone < 1e-6, gone)
        now = [joints.value(j)[0] for j in joints.joints(doc)]
        check("nested, %s: the joints read the same" % name,
              max(apart(a, b) for a, b in zip(reads, now)) < 1e-6, (reads, now))  # fmt: skip
        m.drive([45, 170, 0])
    turn = joints.global_placement(machine).Rotation
    eye = Eye(turn.multVec(V(1, 0, 0)), turn.multVec(V(0, 1, 0)))
    way = [turn.multVec(turn_) for turn_ in (V(-5, 5, 0), V(-20, 10, 0), V(-30, 0, 0))]
    m.drag(crank, (20, 0, 4), way, eye)
    m.drag(rod, (25, 0, 4), [w * 0.4 for w in way], eye)
    doc.undo()
    check("nested: Undo of the last move", (machine.Placement.Base - V(20, 10, 0)).Length < 1e-6)
    m.stands("after Undo")
    m.reopen()
    m.drive([60, 0])


# -- 4 a linkage on a tower on a carriage on rails ------------------------------------------------------------
def crane():
    """Rails (grounded, tilted), a carriage that slides, a tower turning on it, an arm of two bars on
    the tower: every place from the four numbers of the joints."""
    joints = J()
    doc = design("Crane")
    rails = plate(doc, "Rails", -100, -15, 100, 15)
    rails.Placement = App.Placement(V(10, 20, 5), App.Rotation(V(1, 0, 0), 20))
    carriage = plate(doc, "Carriage", -20, -15, 20, 15, [(0, 0)], (60, 90), 15, 40, 6)
    tower = plate(doc, "Tower", -8, -8, 8, 8, [(0, 0)], (-60, 70), 0, 9, 60)
    boom = bar(doc, "Boom", 50, (100, 0), 0, 70)
    jib = bar(doc, "Jib", 30, (100, 50), 60, 70)
    doc.recompute()
    joints.ground(rails)
    joint(doc, "revolute", rim(jib, 0, top=False), rim(boom, 50))
    joint(doc, "slider", face(carriage, (0, 0, -1)), face(rails, (0, 0, 1)), axes={"slide": "x"})
    joint(doc, "revolute", rim(boom, 0, top=False), face(tower, (0, -1, 0)))
    joint(doc, "revolute", rim(tower, 0, top=False), rim(carriage, 0))
    names = ("Revolute 1", "Slider 1", "Revolute 2", "Revolute 3")

    def truth(d):
        rail, car, tow, boom_, jib_ = (
            called(d, n) for n in ("Rails", "Carriage", "Tower", "Boom", "Jib")
        )
        slide = joints.value(named(d, "Slider 1"))[1]
        c = inside(rail, car, 0)
        hinge, end = inside(tow, boom_, 0), inside(tow, boom_, 50)
        return [
            ("the carriage on its rail", math.hypot(c.y, c.z - 4.0), 0.0),
            ("how far it is", abs(c.x), abs(slide)),
            ("the tower on it", (at(tow, 0) - at(car, 0, 0, 6)).Length, 0.0),
            ("the tower upright on it", (inside(car, tow, 0, 0, 60) - V(0, 0, 66)).Length, 0.0),
            ("the boom at the tower's side", (hinge - V(0, -8, 30)).Length, 0.0),
            ("the boom in its plane", end.y, -8.0),
            ("the jib on the boom", (at(jib_, 0) - at(boom_, 50, 0, 4)).Length, 0.0),
            ("the jib in its plane", inside(tow, jib_, 30).y, -12.0),
        ]

    m = Mechanism("crane", doc, truth, "Slider 1")
    m.stands("it goes together")
    m.drive([25, -40, 0], slide=True)
    for name in ("Revolute 3", "Revolute 2", "Revolute 1"):
        m.driver = name
        m.drive([40, 120, -75])
    slide = named(doc, "Slider 1")
    joints.set_limits(slide, slide={"min": -30.0, "max": 30.0, "rest": None})
    turn = joints.global_placement(rails).Rotation
    eye = Eye(V(1, 0, 0), turn.multVec(V(0, 1, 0)))
    start = joints.global_placement(carriage).multVec(V(10, 10, 6))
    drag = Drag(carriage, start, eye)
    for far in (20, 90, 300):
        drag.to(start + V(far, 0, 0))
    drag.drop()
    got = joints.value(slide)[1]
    check("crane: dragged far past its end it stands at it", abs(abs(got) - 30) < 1e-3, got)
    m.stands("at the end of its rail")
    m.reopen()
    m.driver = "Slider 1"
    m.drive([10, 0], slide=True)


# -- 5 planet gears -----------------------------------------------------------------------------------------
def planet_gears():
    """Sun 10, planets 10, a fixed ring 30: the carrier turns a quarter of the sun, a planet 3 times
    back in the carrier."""
    joints = J()
    doc = design("Planets")
    base = plate(doc, "Base", -40, -40, 40, 40, [(0, 0)])
    sun = disc(doc, "Sun", 9.5, (50, 5), 20, 20)
    spots = [(20.0, 0.0), (-10.0, 17.32050808), (-10.0, -17.32050808)]
    carrier = plate(doc, "Carrier", -26, -26, 26, 26, [(0, 0)] + spots, (-60, 40), 12, 9)
    planets = [disc(doc, "Planet %d" % (k + 1), 9.5, (70, 30 * k), 35 * k, 9) for k in range(3)]
    joints.ground(base)
    joint(doc, "revolute", rim(carrier, 0, top=False), rim(base, 0))
    joint(doc, "revolute", rim(sun, 0, top=False), rim(base, 0), offset={"z": 4.0})
    for planet, spot in zip(planets, spots):
        joint(doc, "revolute", rim(planet, 0, top=False), rim(carrier, *spot))
    carried, sunny = named(doc, "Revolute 1"), named(doc, "Revolute 2")
    joints.create_motion_link(doc, sunny, carried, 360.0, 90.0)
    for k in range(3):
        joints.create_motion_link(doc, carried, named(doc, "Revolute %d" % (3 + k)), 360.0, 1080.0,
                                  reverse=True)  # fmt: skip
    zero = {p.Label: heading(p) for p in [sun, carrier] + planets}

    def truth(d):
        c = joints.value(named(d, "Revolute 1"))[0]
        rows = [("sun", joints.value(named(d, "Revolute 2"))[0], 4 * c),
                ("carrier", apart(heading(called(d, "Carrier")), zero["Carrier"] + c), 0.0),
                ("sun turned", apart(heading(called(d, "Sun")), zero["Sun"] + 4 * c), 0.0)]  # fmt: skip
        for k in range(3):
            part = called(d, "Planet %d" % (k + 1))
            t = math.radians(120 * k) + math.radians(heading(called(d, "Carrier")))
            place = at(part, 0)
            rows += [
                ("planet %d stands" % (k + 1),
                 math.hypot(place.x - 20 * math.cos(t), place.y - 20 * math.sin(t)), 0.0),
                ("planet %d turned" % (k + 1), apart(heading(part), zero[part.Label] - 2 * c), 0.0),
            ]  # fmt: skip
        return rows

    m = Mechanism("planet gears", doc, truth, "Revolute 2")
    m.stands("they go together")
    m.drive([90, 360, 1500, -720, 0])
    m.drag(planets[1], (0, 0, 6), [(-4, -5, 0), (-8, -15, 0), (0, -30, 0)])
    m.drag(sun, (9, 0, 6), [(-2, 5, 0), (-9, 9, 0)])
    joints.set_limits(carried, angle={"min": -30.0, "max": 45.0, "rest": None})
    got = joints.drive_until_contact(sunny, angle=720)[0]
    check("planet gears: the carrier's end stops the sun", abs(got - 180) < 1e-3, got)
    m.stands("at the carrier's end")
    m.reopen()
    m.drive([-100, 0])


# -- 6 parts that push each other to a wall --------------------------------------------------------------------
def pushed_to_the_wall():
    joints = J()
    doc = design("Pushed")
    rail = plate(doc, "Rail", -10, -10, 200, 10)
    blocks = [plate(doc, "Block %d" % (k + 1), -8, -8, 8, 8, [], (30.0 * k + 5, 40), 0, 9, 10)
              for k in range(3)]  # fmt: skip
    wall = plate(doc, "Wall", 0, -10, 5, 10, [], (120, 0), 0, 4, 20)
    joints.ground(rail)
    joints.ground(wall)
    slides = [joint(doc, "slider", face(b, (0, 0, -1)), face(rail, (0, 0, 1)), axes={"slide": "x"})
              for b in blocks]  # fmt: skip
    way = 1.0
    joints.drive(slides[0], slide=1.0)
    first = at(blocks[0], 0).x
    joints.drive(slides[0], slide=0.0)
    way = 1.0 if first > at(blocks[0], 0).x else -1.0
    middle = at(blocks[0], 0).x
    for slide, x in zip(slides, (0.0, 30.0, 60.0)):
        joints.drive(slide, slide=way * (x - middle))
    check("pushed: they stand 30 apart", max(abs(at(b, 0).x - 30.0 * k) for k, b in enumerate(blocks)) < 1e-6)  # fmt: skip
    joints.create_contact_set(doc, blocks + [wall])
    joints.set_contact_mode(doc, "sets")
    start = at(blocks[0], 0, 0, 10)
    before = joints.placements(doc)
    drag = Drag(blocks[0], start)
    for to, want in (
        (10, (10, 30, 60)),
        (25, (25, 41, 60)),
        (45, (45, 61, 77)),
        (400, (80, 96, 112)),
    ):
        drag.to(start + V(to, 0, 0))
        x = [at(b, 0).x for b in blocks]
        check("pushed %d: where the three stand" % to,
              max(abs(a - b) for a, b in zip(x, want)) < 0.06, (x, want))  # fmt: skip
        check("pushed %d: on their rail" % to,
              max(math.hypot(at(b, 0).y, at(b, 0).z - 4) for b in blocks) < 1e-6)  # fmt: skip
    drag.to(start + V(20, 0, 0))
    x = [at(b, 0).x for b in blocks]
    check("pushed: pulled back it leaves the others", abs(x[0] - 20) < 0.06 and x[1] > 95.9, x)
    drag.drop()
    doc.undo()
    check("pushed: one Undo brings all three back", _far(before, joints.placements(doc)) < 1e-6)


# -- 7 the holes under the joints changed ------------------------------------------------------------------------
def changed_under_the_joints():
    """The four-bar linkage standing at 130 degrees; steps added to and taken from its parts."""
    joints = J()
    doc = design("Changed")
    base = bar(doc, "Base", 60)
    crank = bar(doc, "Crank", 20, (-5, 5), 25, 11)
    rod = bar(doc, "Rod", 50, (10, 25), 40, 3)
    rocker = bar(doc, "Rocker", 40, (65, 5), 95, 7)
    joints.ground(base)
    joint(doc, "revolute", rim(crank, 0, top=False), rim(base, 0))
    joint(doc, "revolute", rim(rod, 0, top=False), rim(crank, 20))
    joint(doc, "revolute", rim(rocker, 0, top=False), rim(base, 60))
    joint(doc, "revolute", rim(rod, 50, top=False), rim(rocker, 40))
    side = [0.0]

    def truth(d):
        sizes = [
            sketch_of(called(d, n)).getDatum("length").Value
            for n in ("Base", "Crank", "Rod", "Rocker")
        ]
        turned = heading(called(d, "Crank"))
        options = {s: rocker_angle(*sizes, turned, s)[0] for s in (1.0, -1.0)}
        now = heading(called(d, "Rocker"))
        if not side[0]:
            side[0] = min(options, key=lambda s: apart(options[s], now))
        return [("rocker", apart(now, options[side[0]]), 0.0),
                ("the crank's level", at(called(d, "Crank"), 0).z, 4.0),
                ("the rod's level", at(called(d, "Rod"), 0).z, 8.0)]  # fmt: skip

    m = Mechanism("changed", doc, truth, "Revolute 1")
    m.stands("it goes together")
    turned = joints.value(named(doc, "Revolute 1"))[0] + 105
    joints.drive(named(doc, "Revolute 1"), angle=turned)
    m.stands("driven away from where it was made")

    def step(part, kind, name, edges, **values):
        body = body_of(part)
        tip = body.Tip
        doc.openTransaction(name)
        made = body.newObject("PartDesign::" + kind, name)
        made.Base = (tip, ["Edge%d" % i for i, e in enumerate(tip.Shape.Edges, 1) if edges(e)])
        for prop, value in values.items():
            setattr(made, prop, value)
        doc.recompute()
        ok = after_rebuild(doc)
        doc.commitTransaction()
        check("changed: %s is made" % name, made.isValid() and ok, made.State)
        return made

    def upright(e):
        return e.Curve.TypeId == "Part::GeomLine" and abs(e.tangentAt(e.FirstParameter).z) > 0.999

    def rims(e):
        return e.Curve.TypeId == "Part::GeomCircle" and abs(e.Curve.Radius - 2) < 1e-6

    step(crank, "Fillet", "Rounds", upright, Radius=1.5)
    m.stands("the crank's corners rounded")
    step(rod, "Chamfer", "Bevels", rims, Size=0.5)
    m.stands("the rod's hole rims bevelled (the joints were on them)")
    check("changed: the crank made longer", resize(doc, crank, length=24))
    m.stands("the crank made longer")
    doc.undo()
    after_rebuild(doc)
    m.stands("Undo of that")
    doc.openTransaction("Suppress")
    for name in ("Rounds", "Bevels"):
        next(o for o in doc.Objects if o.Label == name).Suppressed = True
    check("changed: both steps suppressed", after_rebuild(doc))
    doc.commitTransaction()
    m.stands("both steps suppressed")
    doc.undo()
    after_rebuild(doc)
    m.stands("Undo of that too")
    # the hole a joint is on, moved to another place of its bar, and made bigger
    doc.openTransaction("Edit Sketch")
    sk = sketch_of(rocker)
    sk.setDatum("length", App.Units.Quantity("37 mm"))
    for i, geo in enumerate(sk.Constraints):
        if geo.Type == "Radius":
            sk.setDatum(i, App.Units.Quantity("2.6 mm"))
    check("changed: the rocker's holes moved and bigger", after_rebuild(doc))
    doc.commitTransaction()
    m.stands("the rocker's holes moved and bigger")
    m.reopen()
    m.driver = "Revolute 1"
    m.drive([turned + 30, turned - 60])


# -- 8 a body from a file ---------------------------------------------------------------------------------------------
def joints_on_an_import():
    """A pin bolted into a hole of a bracket that came from a STEP file (no sketch made its faces);
    then the bracket is pressed, moved, scaled, cut, joined to a post and its hole bevelled."""
    from Fission180Tests.golden.builder import Builder
    from Fission180Tests.headless import hard_parts as h
    from fission180 import components, timeline_ops

    joints = J()
    doc = design("Imported")
    b = Builder(doc)
    h._import_bracket(b, None)
    casting = components.from_bodies(doc, [b.body], label="Casting")[0]
    joints.ground(casting)
    pin = disc(doc, "Pin", 3, (120, 90), 35, 30, 20)
    other = disc(doc, "Knob", 9, (-60, 90), 0, 10, 5)
    joint(doc, "rigid", rim(pin, 0, top=False), rim(casting, 60, 12, z=12))
    joint(doc, "revolute", rim(other, 0, top=False), rim(casting, 25, 25, z=26))
    body = b.body
    want = {"pin": [60.0, 12.0, 12.0], "knob": [25.0, 25.0, 26.0]}

    def stands(what, pin=None, knob=None):
        want.update({k: v for k, v in (("pin", pin), ("knob", knob)) if v})
        far = [(at(called(doc, n), 0) - V(*want[n.lower()])).Length for n in ("Pin", "Knob")]
        broken = [j.Label for j in joints.broken_joints(doc)] + [
            j.Label for j in joints.lost_joints(doc)] + sorted(timeline_ops._errors(doc))  # fmt: skip
        check("imported: %s" % what, max(far) < 0.01 and not broken, (far, want, broken))

    def step(what, one, **expected):
        doc.openTransaction(what)
        b.body = body
        b.run(one)
        after_rebuild(doc)
        doc.commitTransaction()
        stands(what, **expected)

    stands("bolted together")
    top, side = h.face(h.UP, z=12), h.face(h.X, x=80)
    step("its top pressed 3 up", {"op": "press_pull", "id": "p1", "distance": 3, "faces": top},
         pin=[60, 12, 15])  # fmt: skip
    step("its side pressed 25 out", {"op": "press_pull", "id": "p2", "distance": 25, "faces": side})
    step(
        "another hole deleted",
        {"op": "delete_face", "id": "d1", "faces": h.cylinder(3, x=60, y=38)},
    )
    step("moved 4 along", {"op": "move_bodies", "id": "m1", "bodies": ["imp"],
                           "move_type": "translate", "dx": 4}, pin=[64, 12, 15], knob=[29, 25, 26])  # fmt: skip
    step("made 1.25 times as big", {"op": "sf_scale", "id": "k1", "factor": 1.25},
         pin=[80, 15, 18.75], knob=[36.25, 31.25, 32.5])  # fmt: skip
    b.run(h.sketch("s1", "XY", [h.disc("post", 88, 44, 4)], 0))
    b.run(h.extrude("e1", "s1", 40, "new_body"))
    step("a post joined to it", {"op": "combine", "id": "c1", "target": "imp", "tools": ["e1"],
                                 "operation": "join"})  # fmt: skip
    b.body = body
    b.run(h.sketch("s2", "XY", [h.rect("saw", 100, -20, 200, 90)], 0))
    step("its end sawn off", {"op": "split_body", "id": "x1", "body": "imp",
                              "tool": {"sketch": "s2", "edge": 4}})  # fmt: skip
    step("the hole's rim bevelled", h.chamfer("b1", h.circle(3.75, x=80, z=18.75), 0.5))
    b.run({"op": "sf_scale_edit", "target": "k1", "set": {"factor": 1.1}})
    after_rebuild(doc)
    stands("only 1.1 times as big", pin=[70.4, 13.2, 16.5], knob=[31.9, 27.5, 28.6])

    def without(name, what, **expected):
        timeline_ops.suppress(doc, [b.objects[name].Name])
        after_rebuild(doc)
        stands("%s switched off" % what, **expected)

    without("b1", "the bevel")
    without("p1", "the press on its top", pin=[70.4, 13.2, 13.2])
    without("k1", "the scale", pin=[64, 12, 12], knob=[29, 25, 26])
    without("m1", "the move", pin=[60, 12, 12], knob=[25, 25, 26])
    timeline_ops.unsuppress(doc, [b.objects[n].Name for n in ("p1", "k1", "m1")])
    after_rebuild(doc)
    stands("all on again", pin=[70.4, 13.2, 16.5], knob=[31.9, 27.5, 28.6])


# -- 9 a part drawn in another design ------------------------------------------------------------------------------------
def tied_to_a_linked_design():
    """A bracket inserted from its own design (linked): a pin in one of its holes, a knob on its boss,
    and a post drawn here on its top, 12 mm from its right edge and 9 mm from its front one. The
    bracket is changed in its design and saved, then Get Latest."""
    from Fission180Tests.golden.builder import Builder
    from Fission180Tests.headless import hard_parts as h
    from Fission180Tests.headless.hard_edits import Bench
    from fission180 import components, design_insert, timeline_ops

    joints = J()
    there = Bench(h.DRAWN_THERE)
    there.path = ""
    base = {"w": 80, "h": 12, "r": 12, "there": ("e4",), "anew": False}
    h._save_there(there, base)
    doc = design("Assembly")
    doc.saveAs(os.path.join(os.path.dirname(there.path), "Assembly.FCStd"))
    casting = design_insert.insert_linked(doc, there.b.doc)
    joints.ground(casting)
    pin = disc(doc, "Pin", 3, (120, 90), 35, 30, 20)
    knob = disc(doc, "Knob", 9, (-60, 90), 0, 10, 5)
    joint(doc, "rigid", rim(pin, 0, top=False), rim(casting, 60, 12, z=12))
    joint(doc, "revolute", rim(knob, 0, top=False), rim(casting, 25, 25, z=26))
    b = Builder(doc)
    b.objects["e1"] = body_of(casting).Tip
    b.body = components.new_body_in(doc, None, "Post")
    edges = h.line(h.Y, 1, x=80, z=12), 12, 9
    h._sized_across("s1", "e1", 12, *edges)(b, {"id": "s1"})
    b.run(h.extrude("p1", "s1", 7, "join"))

    def stands(what, p, told=False):
        after_rebuild(doc)
        want = {"Pin": V(60, 12, p["h"]), "Knob": V(25, 25, p["h"] + 14)}
        far = {n: round((at(called(doc, n), 0) - w).Length, 6) for n, w in want.items()}
        box = b.objects["p1"].Shape.BoundBox
        far["Post"] = round((box.Center - V(p["w"] - 12, 9, p["h"] + 3.5)).Length, 6)
        broken = [j.Label for j in joints.broken_joints(doc) + joints.lost_joints(doc)]
        broken += sorted(timeline_ops._errors(doc))
        if told and "went with an edge" in timeline_ops.problem(b.objects["s1"])[1]:
            far["Post"] = 0.0  # (which edge it was measured from cannot be told, and it says so)
        check("linked: %s" % what, max(far.values()) < 0.01 and not broken, (far, broken))

    stands("put together", base)
    for what, values in (
        ("longer", {"w": 150}), ("a slot more", {"there": ()}), ("its corner whole", {"there": ("e4", "e3")}),
        ("shorter and thicker", {"w": 76, "h": 30}), ("a slim boss", {"r": 9.5}), ("as it was", {}),
        ("all of it", {"w": 120, "h": 20, "r": 10, "there": ("e3",)}),
        ("drawn again from nothing", {"anew": True}), ("and back", {}),
    ):  # fmt: skip
        p = dict(base, **values)
        h._save_there(there, p)
        App.setActiveDocument(doc.Name)
        names, body = {k: o.Name for k, o in there.b.objects.items()}, there.b.body.Name
        design_insert.get_latest(casting)
        other = next(d for d in App.listDocuments().values() if d.FileName == there.path)
        there.b.doc, there.b.body = other, other.getObject(body)  # (it was read again)
        there.b.objects = {k: other.getObject(n) for k, n in names.items()}
        stands(what, p, told=p["anew"] or what == "and back")
    doc.undo()
    stands("undone", dict(base, anew=True), told=True)
    there.close()


# -- 10 any four-bar linkage ----------------------------------------------------------------------------------------
def linkages():
    text = os.environ.get("FISSION180_LINKAGES", "6:1")
    many, seed = (int(x) for x in text.split(":"))
    for k in range(many):
        rnd = random.Random("%d %d" % (seed, k))
        try:
            _linkage(k, rnd)
        except Exception:
            check("linkage %d of seed %d ran" % (k, seed), False, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)


def _linkage(k, rnd):
    joints = J()
    # a crank that goes all the way round (the shortest, Grashof), or any lengths that close
    while True:
        ground, crank, rod, rocker = (float(rnd.randint(16, 70)) for _ in range(4))
        sizes = sorted((ground, crank, rod, rocker))
        whole = crank == sizes[0] and sizes[0] + sizes[3] < sizes[1] + sizes[2] - 2
        reach = [t for t in range(0, 360, 5)
                 if abs(rod - rocker) + 1.5 < math.hypot(ground - crank * math.cos(math.radians(t)),
                                                         crank * math.sin(math.radians(t))) < rod + rocker - 1.5]  # fmt: skip
        if whole or len(reach) > 25:
            break
    name = "linkage %d (%g %g %g %g)" % (k, ground, crank, rod, rocker)
    start, side = rnd.choice(reach), rnd.choice((1.0, -1.0))
    angle, (qx, qy) = rocker_angle(ground, crank, rod, rocker, start, side)
    t = math.radians(start)
    px, py = crank * math.cos(t), crank * math.sin(t)
    doc = design("Linkage")

    def lay(x, y, turn):
        return ((x + rnd.uniform(-4, 4), y + rnd.uniform(-4, 4)), turn + rnd.uniform(-6, 6),
                rnd.uniform(-20, 20))  # fmt: skip

    tilt = App.Rotation(V(rnd.uniform(-1, 1), rnd.uniform(-1, 1), 1), rnd.uniform(0, 360))
    parts = {
        "Base": bar(doc, "Base", ground),
        "Crank": bar(doc, "Crank", crank, *lay(0, 0, start)),
        "Rod": bar(doc, "Rod", rod, *lay(px, py, math.degrees(math.atan2(qy - py, qx - px)))),
        "Rocker": bar(doc, "Rocker", rocker, *lay(ground, 0, angle)),
    }
    for part in parts.values():  # (the whole of it anywhere in space)
        part.Placement = App.Placement(V(11, -7, 23), tilt).multiply(part.Placement)
    doc.recompute()
    joints.ground(parts["Base"])
    pins = [("Crank", 0, "Base", 0), ("Rod", 0, "Crank", crank), ("Rocker", 0, "Base", ground),
            ("Rod", rod, "Rocker", rocker)]  # fmt: skip
    rnd.shuffle(pins)
    levels = {"Base": 0, "Crank": 1, "Rocker": 1, "Rod": 2}
    made = {}
    for one, x, other, u in pins:
        made[one, other] = pinned(doc, parts[one], x, parts[other], u, levels)
    base = parts["Base"]
    kept = [0.0]

    def wrong():
        turned = turned_in(base, parts["Crank"])
        now = turned_in(base, parts["Rocker"])
        a = math.radians(turned)
        far = math.hypot(ground - crank * math.cos(a), crank * math.sin(a))
        options = {s: rocker_angle(ground, crank, rod, rocker, turned, s)[0] for s in (1.0, -1.0)}
        if not kept[0] or not whole:  # (one that has an end turns over there, as a real one)
            kept[0] = min(options, key=lambda s: apart(options[s], now))
        off = apart(now, options[kept[0]])
        near_end = min(rod + rocker - far, far - abs(rod - rocker)) < 0.05
        rod_ = inside(base, parts["Rod"], 0)
        gap = math.hypot(rod_.x - crank * math.cos(a), rod_.y - crank * math.sin(a))
        if off > (3.0 if near_end else 0.02) or gap > 0.01 or abs(rod_.z - 8) > 0.01:
            return "crank %.3f, rocker %.3f instead of %.3f, rod %.4f off, level %.4f" % (
                turned, now, options[kept[0]], gap, rod_.z)  # fmt: skip
        return "; ".join(j.Label for j in joints.broken_joints(doc))

    check("%s: it goes together" % name, not wrong(), wrong())
    hinge = made["Crank", "Base"]
    path = joints.loop_path(hinge)
    bad = []
    asked = [rnd.uniform(-400, 400) for _ in range(6)] + [0.0]
    for value in asked:
        got = joints.drive_until_contact(hinge, angle=value, path=path)[0]
        if whole and abs(got - value) > 1e-3:
            bad.append("asked for %.2f it reads %.2f" % (value, got))
        said = wrong()
        if said:
            bad.append("at %.2f: %s" % (value, said))
    check("%s: driven anywhere" % name, not bad, bad[:3])
    turn = joints.global_placement(base).Rotation
    eye = Eye(turn.multVec(V(1, 0, 0)), turn.multVec(V(0, 1, 0)))
    label = rnd.choice(("Crank", "Rod", "Rocker"))
    part = parts[label]
    grab = joints.global_placement(part).multVec(V({"Crank": crank, "Rod": rod / 2, "Rocker": rocker}[label], 0, 4))  # fmt: skip
    drag, bad = Drag(part, grab, eye), []
    before = joints.placements(doc)
    for _ in range(6):
        drag.to(grab + turn.multVec(V(rnd.uniform(-40, 40), rnd.uniform(-40, 40), 0)))
        said = wrong()
        if said:
            bad.append(said)
    drag.drop()
    check("%s: its %s dragged about" % (name, label.lower()), not bad, bad[:3])
    if _far(before, joints.placements(doc)) > 1e-6:
        doc.undo()
        check("%s: Undo" % name, _far(before, joints.placements(doc)) < 1e-6)


CASES = (jansen_leg, coupled_wheels, machine_in_a_component, crane, planet_gears, pushed_to_the_wall,
         changed_under_the_joints, joints_on_an_import, tied_to_a_linked_design, linkages)  # fmt: skip


def main(only=None):
    from fission180 import picks

    picks.install()  # (as the program does when it starts)
    only = only or [n for n in os.environ.get("FISSION180_MECHANISMS", "").split(",") if n]
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        began = time.time()
        try:
            case()
        except Exception:
            check(case.__name__ + " ran", False, traceback.format_exc())
        print("mechanisms time %s %.1f s" % (case.__name__, time.time() - began), flush=True)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("mechanisms done %d" % COUNT[0], flush=True)
