# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Code step's words thread, screw_hole, nut_pocket, gear and snap (fission180/code_parts.py) in real FreeCAD
without a window (run by Fission180Tests/unit/test_code_freecad.py). Prints "code BAD <what>" for every failed check.

    freecadcmd -c "from Fission180Tests.headless import code_parts_check as c; c.main()"

Each is compared with the same thing made by the ordinary command (Thread, Hole, Gear, Snap Fit), and with numbers of
the standards typed in here by hand."""

import math

import FreeCAD as App
import Part

from fission180 import (
    bodies, code_run, code_step, gear, hole, picks, plastic_snap, plastic_snap_core, thread, thread_tables, timeline_ops,
)
from Fission180Tests.headless.code_check import V, near, ok, report, volume

pi = math.pi


def made(text, what=None):
    result = code_run.run(text)
    if not ok(result.shape is not None and result.shape.isValid(), what or text, result.message):
        return Part.makeBox(1e-3, 1e-3, 1e-3)
    return result.shape


def same_one(shape, other, what):
    """The same solid: volume, surface, where its middle is, how it is spread, and its section at three heights. (Not by
    cutting one out of the other: two threads that lie in each other take the kernel minutes.)"""
    shape, other = shape.Solids[0], other.Solids[0]
    a, b = shape.MatrixOfInertia, other.MatrixOfInertia
    ok(near(shape.Volume, other.Volume, 1e-5) and near(shape.Area, other.Area, 1e-4)
       and (shape.CenterOfMass - other.CenterOfMass).Length < 1e-3
       and all(near(a.A[i], b.A[i], 1e-4) for i in (0, 5, 10)), what, (shape.Volume, other.Volume, shape.Area, other.Area))
    high = shape.BoundBox.ZMax
    for part in (0.21, 0.5, 0.83):
        one, two = section(shape, high * part), section(other, high * part)
        ok(one.cut(two).Area + two.cut(one).Area < 1e-3 * one.Area, what + ", its section", (one.Area, two.Area))


def section(shape, z):
    return Part.makeFace(shape.slice(V(0, 0, 1), z), "Part::FaceMakerBullseye")


def face_of(shape, radius):
    return next("Face%d" % (i + 1) for i, f in enumerate(shape.Faces)
                if type(f.Surface).__name__ == "Cylinder" and abs(f.Surface.Radius - radius) < 1e-6)


def in_a_body(doc, text):
    step = code_step.build(doc, text)
    timeline_ops.recompute(doc)
    return step, bodies.body_of(step)


def threads():
    """Beside MODIFY > Thread, modeled."""
    doc = App.newDocument("Threads")
    for size, label, standard, across, length in (
            ("M6", "M6x1", "iso", 6, 9), ("m6 x 0.75", "M6x0.75", "iso", 6, 7), ("M3", "M3x0.5", "iso", 3, 5),
            ("1/4-20", "1/4-20 UNC", "ansi", 6.35, 10), ("M20", "M20x2.5", "iso", 20, 30)):
        options = {"standard": standard, "designation": label, "modeled": True}
        step, body = in_a_body(doc, "make(cylinder(%s, %s))" % (across, length))
        rod = thread.make(body, step, [face_of(step.Shape, across / 2)], options)
        doc.recompute()
        same_one(made('make(thread("%s", %s))' % (size, length)), rod.Shape, "thread %s, beside Thread" % size)
        step, body = in_a_body(doc, "make(box(40, 40, %s) - cylinder(%s, %s))" % (length, across, length))
        nut = thread.make(body, step, [face_of(step.Shape, across / 2)], options)
        doc.recompute()
        turned = nut.Shape.copy()  # (the word's stands half a turn on: code_parts._thread)
        turned.rotate(V(), V(0, 0, 1), 180)
        same_one(made('make(box(40, 40, %s) - thread("%s", %s, inside=True))' % (length, size, length)), turned,
              "a tapped hole %s, beside Thread" % size)
    App.closeDocument(doc.Name)


def outline(shape):
    """Its section along the axis: the edges on the +x side, away from its ends."""
    found = [e for wire in shape.slice(V(0, 1, 0), 0.0) for e in wire.Edges]
    return Part.makeCompound([e for e in found if e.CenterOfMass.x > 1 and 2.5 < e.CenterOfMass.z < 9.5])


def room_between(rod, nut):
    return outline(rod).distToShape(outline(nut))[0]


def thread_facts():
    """ISO 965-1 for M6 6g and 6H, and what a printed pair needs."""
    rod, nut = made('make(thread("M6", 12))'), made('make(thread("M6", 12, inside=True))')
    box = rod.optimalBoundingBox(False, False)
    ok(5.794 <= box.XLength <= 5.974 and near(box.ZLength, 12), "M6 6g is 5.794 to 5.974 over its crests", box)
    core = 2 * min(Part.Vertex(0, 0, z).distToShape(Part.makeCompound(section(nut, z).Edges))[0] for z in (4.1, 6.0, 7.7))
    ok(4.917 <= core <= 5.153, "M6 6H is 4.917 to 5.153 at its core", core)
    for z in (3.1, 6.4, 8.8):
        ok(section(rod, z).cut(section(nut, z)).Area < 1e-6, "the screw goes into the hole", z)
    loose = made('make(thread("M6", 12, room=0.1))')
    wide = made('make(thread("M6", 12, inside=True, room=0.1))')
    gap = room_between(loose, wide)
    plain = room_between(rod, nut)
    ok(near(gap, plain + 0.2, 0.02), "room on both sides is twice the room between them", (gap, plain))
    left = made('make(thread("M6", 12, left=True))')
    here, there = section(left, 6.2), section(rod.mirror(V(), V(0, 1, 0)), 6.2)
    turned = [there.rotated(V(), V(0, 0, 1), a) if a else there for a in range(0, 360, 10)]
    least = min(here.cut(one).Area for one in turned)
    ok(near(left.Volume, rod.Volume, 1e-5) and section(left, 6.2).cut(section(rod, 6.2)).Area > 0.1 and least < 0.2,
       "a left-hand thread is the mirror image", (left.Volume, rod.Volume, least))
    # used as one uses it: a bolt, a nut, cut in two, a fillet elsewhere, moved and turned
    head = "regular_polygon(6, 10, flats=True).extrude(4)"
    bolt = made('make(%s + thread("M6", 20).move(z=4))' % head)
    ok(near(bolt.Volume, 50 * math.sqrt(3) * 4 + made('make(thread("M6", 20))').Volume, 1e-5), "a bolt", bolt.Volume)
    half = made('make(thread("M6", 12) - box(20, 20, 12).move(x=10))')
    ok(near(half.Volume, rod.Volume / 2, 5e-3), "a thread cut in half", (half.Volume, rod.Volume / 2))
    plate = made('p = box(30, 30, 8).fillet(2, "upright")\nh = thread("M6", 8, inside=True)\n'
                 'make(p - [h.move(x=8), h.move(x=-8)])')
    hollow = made('make(thread("M6", 8, inside=True))').Volume
    ok(near(plate.Volume, 7200 - (4 - pi) * 4 * 8 - 2 * hollow, 1e-5), "two tapped holes in a rounded plate",
       (plate.Volume, 7200 - (4 - pi) * 4 * 8 - 2 * hollow))
    turned = made('make(box(20, 20, 20) - thread("M8", 20, inside=True).turn(90, "x").move(y=10, z=10))')
    ok(near(8000 - turned.Volume, made('make(thread("M8", 20, inside=True))').Volume, 1e-5), "a tapped hole on its side")
    inch = made('units("in")\nmake(thread("1/4-20", 0.5))')
    ok(near(inch.optimalBoundingBox(False, False).ZLength, 12.7), "half an inch of thread")


HEADS = (  # size, head, fastener of Hole, ISO 273 medium, (head's opening, depth or None: 90 degrees)
    ("M3", "socket", "socket_head", 3.4, (6.5, 3.4)), ("M4", "flat", "countersunk", 4.5, (8.96, None)),
    ("M5", "button", "button_head", 5.5, None), ("M6", "hex", "hex_head", 6.6, None),
    ("M4", "pan", "pan_head", 4.5, None), ("M8", "", "", 9.0, None))


def holes():
    """Beside CREATE > Hole, clearance with its fastener's head."""
    doc = App.newDocument("Holes")
    for size, head, fastener, across, opening in HEADS:
        text = 'make(box(40, 40, 15) - screw_hole("%s", 15, "%s"))' % (size, head)
        shape = made(text)
        step, body = in_a_body(doc, "make(box(40, 40, 15))")
        top = next("Face%d" % (i + 1) for i, f in enumerate(step.Shape.Faces) if f.CenterOfMass.z > 14.9)
        plain = 15 * pi * across**2 / 4
        if not head:
            ok(near(shape.Volume, 24000 - plain), text, (shape.Volume, 24000 - plain))
            continue
        cut = hole.with_fastener_head(dict(hole.DEFAULTS, tap_type="clearance", fastener=fastener, standard="iso",
                                           designation=thread_tables.designations("iso", size[1:])[0].label,
                                           size=size[1:], fit="normal", hole_type="counterbore"
                                           if head != "flat" else "countersink", extent="all"))
        made_hole = hole.make_single(body, step, top, V(0, 0, 15), cut)
        doc.recompute()
        same_one(shape, made_hole.Shape, text + ", beside Hole")
        if opening is None:
            continue
        wide, deep = opening
        if deep is None:
            high = (wide - across) / 2
            wanted = plain + pi * high / 12 * (wide**2 + wide * across + across**2) - pi * high * across**2 / 4
        else:
            wanted = plain + pi / 4 * (wide**2 - across**2) * deep
        ok(near(24000 - shape.Volume, wanted, 1e-4), text + ", by hand", (24000 - shape.Volume, wanted))
    for size, s, m in (("M3", 5.5, 2.4), ("M4", 7, 3.2), ("M8", 13, 6.8)):  # ISO 4032: across flats, height
        for room in (None, 0, 0.3):
            shape = made('make(nut_pocket("%s"%s))' % (size, "" if room is None else ", room=%s" % room))
            flats = s + 2 * (0.1 if room is None else room)
            ok(near(shape.Volume, math.sqrt(3) / 2 * flats**2 * m) and near(shape.BoundBox.YLength, flats),
               "the pocket of a nut %s, room %s" % (size, room), (shape.Volume, shape.BoundBox))
    deep = made('make(nut_pocket("1/4", 10, room=0))')  # ASME B18.2.2: 7/16 in across flats
    ok(near(deep.Volume, math.sqrt(3) / 2 * (25.4 * 7 / 16)**2 * 10), "the pocket of an inch nut", deep.Volume)
    App.closeDocument(doc.Name)


def gears():
    """Beside CREATE > Gear; and two of them that run in each other."""
    doc = App.newDocument("Gears")
    body = bodies.new_body(doc)
    doc.recompute()
    plane = next(o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane")
    for teeth, module, kind in ((24, 2, "spur"), (12, 1, "spur"), (40, 1.5, "internal"), (90, 0.5, "spur")):
        options = {"type": kind, "teeth": teeth, "module": module, "thickness": 8, "hole": 0, "fillet": 0.25 * module,
                   "rim": 5, "operation": "new_body"}
        step = gear.build((plane, ""), options)
        doc.recompute()
        if kind == "internal":
            across = module * (teeth + 2.5) + 10
            text = "make((circle(%s) - gear(%s, %s, inside=True)).extrude(8))" % (across, teeth, module)
        else:
            text = "make(gear(%s, %s).extrude(8))" % (teeth, module)
        shape = made(text)
        same_one(shape, step.Shape, "%d %s teeth, beside Gear" % (teeth, kind))
        if kind == "spur":
            reach = max(math.hypot(v.X, v.Y) for v in shape.Vertexes)
            ok(near(reach, module * (teeth + 2) / 2, 3e-4), "its tips lie on m (z + 2)", reach)
    App.closeDocument(doc.Name)
    pair = """a = gear(24, 2, room=%s)
b = gear(18, 2, room=%s).turn(%s).move(x=42)
print((a & b).area())
make(a.extrude(1))"""
    result = code_run.run(pair % (0.1, 0.1, 10))
    ok("nothing in common" in result.message, "two gears run in each other without touching", result.message or result.printed)
    result = code_run.run(pair % (0.1, 0.1, 0))
    ok(result.printed and float(result.printed[0][1]) > 5, "half a tooth on they would stand in each other", result.message)
    twist = made("make(gear(20, 1).extrude(10, twist=20))")
    ok(near(twist.Volume, made("make(gear(20, 1).extrude(10))").Volume, 1e-4), "slanted teeth", twist.Volume)


def snaps():
    """By hand, beside Snap Fit's own hook, and the hook in its pocket."""
    hook = made("make(snap(12, 6))")
    high = 1 / math.tan(math.radians(30)) + 1.2
    lead = 1 / math.tan(math.radians(30))
    wanted = 12 * 6 * 2 + 6 * (high - lead + lead / 2)
    box = hook.BoundBox
    ok(near(hook.Volume, wanted) and near(box.XMin, -2) and near(box.XMax, 1) and near(box.ZMax, 12), "a snap by hand",
       (hook.Volume, wanted, box))
    options = plastic_snap_core.defaults()
    options.update(draft=0.0, fillet=0.0, catch_length=high)
    same_one(hook, plastic_snap.hook_solid(V(), (V(1, 0, 0), V(0, 1, 0), V(0, 0, 1)), options, 0, 0), "beside Snap Fit")
    wall = made("make(box(5, 20, 20).move(x=2.6) - snap(12, 6, inside=True))")
    ok(hook.common(wall).Volume < 1e-9, "the hook has room in its pocket", hook.common(wall).Volume)
    up = hook.copy()
    up.translate(V(0, 0, -0.2))
    ok(up.common(wall).Volume > 0.01, "and holds against being pulled out", up.common(wall).Volume)


REFUSED = [
    ('make(thread("M7.3", 5))', "Near it: M7"), ('make(thread("X", 5))', "is no thread size"),
    ('make(thread("M6x0.9", 5))', "M6 comes as M6x1, M6x0.75"), ('make(thread("M3", 500))', "more than 200 turns"),
    ('make(thread("M6", 5, room=2))', "a quarter of the pitch"), ('make(thread("M6", 0))', "larger than 0"),
    ('make(screw_hole("M4", 6, "round"))', "Heads: button"), ('make(screw_hole("M4", 3, "socket"))', "the hole is only 3 mm"),
    ('make(screw_hole("M4", 6, fit="tight"))', '"close", "normal" or "loose"'),
    ('make(nut_pocket("M7"))', "nut_pocket: there is no M7"), ('make(nut_pocket("M4", room=-1))', "below 0"),
    ("make(gear(4, 1).extrude(1))", "at least 6 teeth"), ("make(gear(20, 0).extrude(1))", "module is between"),
    ("make(gear(20, 1, angle=33).extrude(1))", "14.5, 20 or 25"), ("make(gear(20, 1, room=3).extrude(1))", "gear: "),
    ("make(gear(20, 1))", ".extrude(5)"), ("make(snap(2, 5, thick=2))", "snap: the hook does not fit"),
    ("make(snap(12, 5, catch=0))", "larger than 0"),
    # (the second check: asked wrong and made something else, or said in the wrong words, or late)
    ('make(thread("1/4-0", 5))', "is no thread size"), ('make(thread("M%s", 5))' % ("9" * 400), "is no thread size"),
    ('make(screw_hole("M4", 6, "x" * 5000))', "Heads: button"), ("make(snap(12, 5, room=-1))", "room must not be below 0"),
    ("make(gear(10000, 1).extrude(1))", "at most 400 teeth"),
]


def refusals():
    for text, words in REFUSED:
        result = code_run.run(text)
        ok(result.shape is None and words in result.message, "refused: " + text, result.message or "it ran")


def main(only=""):
    picks.install()
    report([("threads", threads), ("facts", thread_facts), ("holes", holes), ("gears", gears), ("snaps", snaps),
            ("refusals", refusals)], only)
