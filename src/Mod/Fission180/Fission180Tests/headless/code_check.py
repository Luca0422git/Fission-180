# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Code step in real FreeCAD without a window (run by Fission180Tests/unit/test_code_freecad.py). Prints
"code BAD <what>" for every failed check and "code done <n>" at the end.

    freecadcmd -c "from Fission180Tests.headless import code_check as c; c.main()"

Every wanted number is worked out by hand here (a formula of the shape), comes from the exported file read back, or
from the same part made with the ordinary tools."""

import math
import os
import random
import shutil
import tempfile
import time
import zipfile

import FreeCAD as App
import Part

from fission180 import (
    bodies, code_examples, code_run, code_step, components, idle_steps, mass_exact, parameters, picks, primitives,
    timeline_core, timeline_ops,
)

pi = math.pi
CUT = 1 - pi / 4  # what a round of radius 1 takes off an edge, per mm
OFF = (10 - 3 * pi) / (12 - 3 * pi)  # and how far the middle of that is from the edge's two faces
V = App.Vector
_count = [0]


def ok(good, what, detail=""):
    _count[0] += 1
    if not good:
        print("\ncode BAD %s %s" % (what, detail), flush=True)
    return good


def near(value, wanted, by=1e-6):
    return abs(value - wanted) <= by * max(1.0, abs(wanted))


def volume(shape):
    return mass_exact.volume(shape)


def helix_length(d0, d1, pitch, height, steps=20000):
    """The length of a coil's line whose radius goes from d0/2 to d1/2 (Simpson)."""
    turn = 2 * pi / pitch

    def f(z):
        r = d0 / 2 + (d1 - d0) / 2 * z / height
        return math.sqrt((r * turn) ** 2 + ((d1 - d0) / 2 / height) ** 2 + 1)

    h = height / steps
    return h / 3 * sum(f(i * h) * (1 if i in (0, steps) else 4 if i % 2 else 2) for i in range(steps + 1))


TAN10 = math.tan(math.radians(10))
# (program, its volume by hand[, how near])
PARTS = [
    ("make(box(10, 20, 30))", 6000),
    ("make(cylinder(10, 20))", pi * 25 * 20),
    ("make(cone(10, 4, 9))", pi * 3 * (25 + 10 + 4)),
    ("make(cone(10, 0, 9))", pi * 3 * 25),
    ("make(sphere(10))", pi * 1000 / 6),
    ("make(torus(20, 6))", 2 * pi**2 * 10 * 9),
    ("make(rectangle(20, 10, round=2).extrude(3))", (200 - (4 - pi) * 4) * 3),
    ("make(rectangle(10, 20, round=5).extrude(3))", (100 + pi * 25) * 3),
    ("make(ellipse(10, 6).extrude(2))", pi * 15 * 2),
    ("make(ellipse(6, 10).extrude(2))", pi * 15 * 2),
    ("make(slot(20, 6).extrude(2))", (14 * 6 + pi * 9) * 2),
    ("make(regular_polygon(6, 10).extrude(2))", 1.5 * math.sqrt(3) * 25 * 2),
    ("make(regular_polygon(6, 10, flats=True).extrude(2))", 50 * math.sqrt(3) * 2),
    ("make(polygon([(0, 0), (10, 0), (10, 5)]).extrude(2))", 50),
    ("make(polygon([(0, 0), (10, 0), (10, 10), (0, 10)], round=1).extrude(2))", (100 - (4 - pi)) * 2),
    ("make(polygon([(0, 0), (10, 0), arc((15, 5), (10, 10)), (0, 10)]).extrude(2))", (100 + pi * 12.5) * 2),
    ("make((rectangle(20, 10) - circle(4)).extrude(10, twist=-200))", (200 - 4 * pi) * 10),
    ("make(rectangle(20, 10).extrude(10, taper=-10))", 2000 - 3000 * TAN10 + 4000 / 3 * TAN10**2),
    ("make(rectangle(20, 10).extrude(10, both=True))", 2000),
    ("make(rectangle(20, 10).extrude(-10))", 2000),
    ("make(rectangle(4, 2).move(x=10).revolve())", 8 * 2 * pi * 10),
    ("make(rectangle(4, 2).move(x=10).revolve(90))", 8 * 2 * pi * 10 / 4),
    ("make(circle(4).sweep(line([(0, 0, 0), (0, 0, 20)])))", pi * 4 * 20),
    ("make(circle(4).sweep(line([(0, 0), (20, 0), (20, 20)], round=5)))", pi * 4 * (30 + pi * 2.5)),
    ("make(circle(4).sweep(line([(0, 0), (20, 0), (20, 20)])))", pi * 4 * 40),  # (a mitre: as much out as in)
    ("make((circle(6) - circle(4)).sweep(line([(0, 0), (20, 0), (20, 0, 20)], round=8)))", pi * 5 * (24 + pi * 4)),
    ("make(circle(2).sweep(helix(20, 5, 30)))", pi * 6 * math.hypot(20 * pi, 5), 1e-4),
    ("make(rectangle(2, 1).sweep(helix(20, 5, 30)))", 2 * 6 * math.hypot(20 * pi, 5)),
    ("make(circle(2).sweep(helix(20, 5, 30, top=10)))", pi * helix_length(20, 10, 5, 30), 1e-3),
    ("make(rectangle(10, 10).offset(1).extrude(1))", 144),
    ("make(rectangle(10, 10).offset(-1).extrude(1))", 64),
    ("make(line([(0, 0), (10, 0)]).thicken(2).extrude(1))", 20 + pi),
    ("make(line([(0, 0), (10, 0)], smooth=True).thicken(2).extrude(1))", 20 + pi),
    ("make(line([(0, 0), (10, 0), (10, 10)], round=3).thicken(2).extrude(1))", (14 + pi * 1.5) * 2 + pi),
    ("make(loft([rectangle(10, 10), rectangle(5, 5).move(z=6)], straight=True))", 2 * (100 + 25 + 50)),
    ("make(loft([circle(10), circle(6).move(z=6)]))", pi * 2 * (25 + 9 + 15)),
    ("make(box(10, 10, 10) - cylinder(4, 10))", 1000 - 40 * pi),
    ("make(box(10, 10, 10) + box(10, 10, 10).move(x=5))", 1500),
    ("make(box(10, 10, 10) & box(10, 10, 10).move(x=5))", 500),
    ("make(union([box(10, 10, 10).move(x=10 * i) for i in range(5)]))", 5000),
    ("make(intersection([sphere(10), box(10, 10, 10)]))", pi * 1000 / 12),
    ("make(box(10, 10, 10).fillet(1, 'upright'))", 1000 - 4 * CUT * 10),
    ("make(box(10, 10, 10).chamfer(1, 'top left'))", 1000 - 5),
    ("make(box(10, 10, 10).chamfer(1, 'z=10 along x'))", 1000 - 2 * 5),
    ("make(box(10, 10, 10).chamfer(1, 'upright', near=(9, 9, 5)))", 1000 - 5),
    ("make(box(10, 10, 10).shell(1, 'top'))", 1000 - 8 * 8 * 9),
    ("make(box(10, 10, 10).shell(1))", 1000 - 512),
    ("make(cylinder(10, 10).fillet(1, 'top'))", 250 * pi - CUT * 2 * pi * (5 - OFF)),
    ("make(cylinder(10, 10).chamfer(1, 'all'))", 250 * pi - 2 * 0.5 * 2 * pi * (5 - 1 / 3)),
    ("l = box(20, 20, 2) + box(2, 20, 20).move(x=-9)\nmake(l.fillet(1, 'inside'))", 1520 + CUT * 20),
    ("make(box(40, 10, 2) - cylinder(3, 2).move(x=-15).repeat(4, x=10))", 800 - 4 * pi * 2.25 * 2),
    ("make(cylinder(40, 2) - cylinder(3, 2).move(x=15).repeat_round(6))", pi * (400 - 6 * 2.25) * 2),
    ("p = box(10, 10, 10)\nmake(p + p.mirror('x', at=5))", 2000),
    ("make(box(10, 10, 10).turn(30, 'x', about=(3, 4, 5)).scale(2))", 8000),
    ("make(cylinder(10, 10).scale(1, 2, 1))", pi * 500),
    ("units('in')\nmake(box(1, 1, 1))", 25.4**3),
    ("units('in')\nw = param('w', 50.8, 'mm')\nmake(box(w, 1, 1))", 2 * 25.4**3),
    ("units('cm')\nmake(cylinder(1, 1).fillet(0.1, 'top'))", 250 * pi - CUT * 2 * pi * (5 - OFF)),
    ("pts = [(10 * cos(a), 10 * sin(a)) for a in range(0, 360, 90)]\nmake(polygon(pts).extrude(1))", 200),
    ("b = box(10, 20, 30).move(x=5)\nx, y, z = b.size()\nmake(box(b.volume() / 600, b.high()[0], b.center()[2]))",
     10 * 10 * 15),
    ("make(box(rectangle(3, 4).area(), line([(0, 0), (3, 4)]).length(), 1))", 60),
]

# forty holes that all run through each other: a slot whose sides are arcs, 1/40 apart
_ARC = 1.5**2 * math.asin(1 / 80 / 1.5) + 1 / 80 * math.sqrt(1.5**2 - 1 / 80**2)
PARTS.append(("b = box(9, 9, 9)\nfor i in range(40):\n    b = b - cylinder(3, 9).move(x=i / 40)\nmake(b)",
              729 - 9 * (2.25 * pi + 39 * 2 * _ARC)))
_SIDE = 1.5**2 * math.asin(0.5 / 2 / 1.5) + 0.25 * math.sqrt(1.5**2 - 0.25**2)  # (1/2 apart)
PARTS.append(("make(union([circle(3).move(x=i / 2) for i in range(20)]).extrude(2))", 2 * (2.25 * pi + 19 * 2 * _SIDE)))
PARTS.append(("make(union([cylinder(3, 2).move(x=i / 2) for i in range(20)]))", 2 * (2.25 * pi + 19 * 2 * _SIDE)))
PARTS.append(("make(union([box(3, 3, 3).move(x=3 * i, y=3 * j) for i in range(12) for j in range(12)]))", 27 * 144))
PARTS.append(("make(box(100, 100, 4) - cylinder(2, 4).move(x=-45, y=-45).repeat(18, x=5).repeat(18, y=5))",
              40000 - 324 * pi * 4))

# a box 20 x 30 x 40 rounded by 5 all round, from 3 boxes, 12 cylinders and 8 balls: the kernel left some out (_right)
PARTS.append(("""size, r = [20, 30, 40], 5
rot = [[0, 0, 0], [90, 0, 90], [90, 90, 0]]
p = [box(20, 20, 30).move(z=-15), box(10, 30, 30).move(z=-15), box(10, 20, 40).move(z=-20)]
for a in range(3):
    b, c = (a + 1) % 3, (a + 2) % 3
    for x in [r - size[a] / 2, size[a] / 2 - r]:
        for y in [r - size[b] / 2, size[b] / 2 - r]:
            one = cylinder(2 * r, size[c] - 2 * r).move(z=r - size[c] / 2).move(x=x, y=y)
            p.append(one.turn(rot[a][0], "x").turn(rot[a][1], "y").turn(rot[a][2], "z"))
for x in [-5, 5]:
    for y in [-10, 10]:
        for z in [-15, 15]:
            p.append(sphere(2 * r).move(x=x, y=y, z=z))
make(union(p))""", 6000 + 11000 + 25 * pi * 60 + 500 * pi / 3))

# (program, words of what it says)
REFUSED = [
    ("make(box(10, 10, 10).fillet(6, 'upright'))", "line 1"),
    ("p = box(10, 10, 10)\nmake(p.fillet(1, 'round'))", "line 2: .fillet: no edge fits"),
    ("make(box(5, 5, 5) - box(9, 9, 9))", "Nothing is left"),
    ("make(box(5, 5, 5) & box(5, 5, 5).move(x=9))", "nothing in common"),
    ("make(rectangle(5, 5))", "extrude"),
    ("make(polygon([(0, 0), (10, 10), (10, 0), (0, 10)]).extrude(1))", "line 1"),
    ("make(rectangle(5, 5).revolve())", "line 1"),
    ("while True:\n    b = box(1, 1, 1)", "too many shapes"),
    ("make(box(1, 1, 1).repeat(10 ** 6, x=2))", "line 1"),
    ("b = box(1, 1, 1)\nfor i in range(12):\n    b = b + b.repeat(9000, x=0.1)\nmake(b)", "line 3"),
]


def parts():
    for row in PARTS:
        text, wanted = row[:2]
        result = code_run.run(text)
        if ok(result.shape is not None, "%r" % text, result.message):
            made = volume(result.shape)
            ok(near(made, wanted, row[2] if len(row) > 2 else 1e-6) and result.shape.isValid(), "%r" % text,
               "%r, by hand %r" % (made, wanted))
    for text, words in REFUSED:
        began = time.monotonic()
        result = code_run.run(text)
        ok(result.shape is None and words in result.message, "refused: %r" % text[:80], result.message or "it ran")
        ok(time.monotonic() - began < 70, "refused in time: %r" % text[:80])


    code_run.HERE[0] = True  # (as on a headset, which has no command-line program)
    try:
        before = code_run.STATE["here"]
        for text, wanted in [row[:2] for row in PARTS[::6]]:
            made = code_run.run(text).shape
            ok(made is not None and near(volume(made), wanted, 1e-3), "in this process: %r" % text)
        for text, words in REFUSED[:4]:
            ok(words in code_run.run(text).message, "refused in this process: %r" % text)
        ok(code_run.STATE["here"] == before + len(PARTS[::6]) + 4, "they ran here")
    finally:
        code_run.HERE[0] = False


def _gear_wheel():
    """The gear's own area (Gear's numbers), a hub on it, a shaft's hole with a flat side at 0.4 of its diameter."""
    from fission180 import gear_core

    area = gear_core.area({"type": "spur", "teeth": 24, "module": 1.5, "hole": 0, "fillet": 0.375, "backlash": 0.1})
    side = 2.5**2 * math.acos(0.8) - 2 * math.sqrt(2.5**2 - 4)
    return area * 8 + pi * 5.5**2 * 6 - (pi * 2.5**2 - side) * 14


def programs():
    """Sixty programs as people and AIs write them: each makes one sound piece, of the volume worked out by hand."""
    from Fission180Tests.headless.code_programs import PROGRAMS

    for name, text, wanted, by in PROGRAMS:
        result = code_run.run(text)
        if ok(result.shape is not None, name, result.message):
            made = volume(result.shape)
            ok(len(result.shape.Solids) == 1 and result.shape.isValid(), name + ": one sound piece")
            ok(wanted is None or near(made, wanted, by), name, "%r, by hand %r" % (made, wanted))


# (program, words of the refusal): each came back as a part before, without a word
SILENT = [
    ("make(circle(5).sweep(helix(20, 3, 15)))", "turns of the coil touch"),
    ("make(rectangle(1, 2).sweep(helix(10, 2, 20)))", "turns of the coil touch"),
    ("make(circle(4).sweep(line([(0, 0), (40, 40), (40, 0), (0, 40)], round=3)))", "runs through itself"),
    ("make(circle(10).sweep(line([(0, 0), (40, 0), (40, 8), (0, 8)], round=4)))", "runs through itself"),
    ("make(circle(10).sweep(line([(0, 0), (40, 0), (42, 4), (40, 8), (0, 8)], smooth=True)))", "runs through itself"),
    ("make(polygon([(0, 0), (20, 0), (20, 10), arc((10, -5), (0, 10))]).extrude(2))", "touches itself at (19.13, 0)"),
    ("make(polygon([(0, 0), arc((5, 5), (10, 0)), arc((5, 5), (0, 0))]).extrude(2))", "touches itself"),
    ("n = 2000\nmake(polygon([(20 * sin(360 * i / n + 1), 10 * sin(720 * i / n + 2)) for i in range(n)]).extrude(2))",
     "touches itself"),
    ("make(polygon([(0, 0), (10, 0), (5, 5), (10, 10), (0, 10), (5, 5)]).extrude(2))", "touches itself at (5, 5)"),
    ("make(polygon([(0, 0), (10, 0), (5, 0), (5, 5)]).extrude(2))", "turns straight back at (10, 0)"),
    ("make(polygon([(0, 0), (20, 0), (20, 20), (10, 0), (0, 20)]).extrude(2))", "touches itself at (10, 0)"),
    ("n = 3001\nmake(polygon([(50 * cos(360 * i / n), 50 * sin(360 * i / n)) for i in range(n)]).extrude(2))", "too many"),
]
# (program, its volume by hand): near the same edge, and right
STILL = [
    ("make(polygon([(0, 0), arc((5, 5), (10, 0)), arc((5, -5), (0, 0))]).extrude(2))", 50 * pi),
    ("make(polygon([(0, 0), arc((5, 5), (10, 0))]).extrude(2))", 25 * pi),
    ("make(polygon([(0, 0), (5, 0), (10, 0), (10, 5)]).extrude(2))", 50),
    ("make(circle(4).sweep(line([(0, 0), (40, 0), (40, 40), (0, 40), (0, 0)], round=6)))", 4 * pi * (112 + 12 * pi)),
    ("make(rectangle(2, 1).move(x=1).sweep(helix(20, 1.1, 5.5)))", 2 * 5 * math.hypot(22 * pi, 1.1), 1e-4),
    ("make(rectangle(2, 1).move(x=1).revolve())", 4 * pi),
]


def silent():
    """What came back as a good part and was none; and what must not be refused with it."""
    for text, words in SILENT:
        said = code_run.run(text)
        ok(said.shape is None and words in said.message, "refused: %r" % text[:90], said.message or "it ran")
    for row in STILL:
        made = code_run.run(row[0])
        ok(made.shape is not None and near(volume(made.shape), row[1], row[2] if len(row) > 2 else 1e-6),
           "%r" % row[0][:90], made.message or "%r, by hand %r" % (volume(made.shape), row[1]))
    # the tip of a thread is at +x: out from the axis, whichever way the coil goes
    for more in ("", ", left=True"):
        made = code_run.run("make(polygon([(0, -0.5), (3, 0), (0, 0.5)]).sweep(helix(20, 2, 10%s)))" % more).shape
        far = max(math.hypot(v.X, v.Y) for v in made.Vertexes)
        ok(near(far, 13, 1e-3), "a thread's tip points out%s" % more, far)
    for unit, words in (("in", "0.6 in inside wall"), ("mm", "0.6 mm inside wall")):
        said = code_run.run("units('%s')\nmake(box(1, 1, 1).shell(0.6))" % unit).message
        ok(words in said, "a message in the program's unit", said)


def letters():
    """Raised and engraved letters, thick and thin: a sound part of just the letters' volume more or less."""
    import string

    for words, bold in (("Ägypten Ø 7!", "True"), ("Ägypten Ø 7!", "False"), (string.ascii_lowercase, "True"),
                        (string.ascii_uppercase, "True"), (string.digits + "!?&%$#@()", "True")):
        text = "t = text(%r, 12, bold=%s)\nplate = box(400, 40, 3).move(x=0.33 + t.center()[0], y=1.7)\n" % (words, bold)
        ink = "h = %s\nprint(h.volume())\nmake(%s)"
        up = code_run.run(text + ink % ("t.extrude(1).move(z=3)", "plate + h"))
        down = code_run.run(text + ink % ("t.extrude(1).move(z=2)", "plate - h"))
        for what, one, sign in (("raised", up, 1), ("engraved", down, -1)):
            if ok(one.shape is not None, "%s %r bold=%s" % (what, words, bold), one.message):
                ok(near(volume(one.shape), 48000 + sign * float(one.printed[0][1]), 1e-6) and one.shape.isValid(),
                   "%s %r bold=%s" % (what, words, bold), (volume(one.shape), one.printed))
    tag = code_examples.text_of("Name tag")
    for name, sizes in (("Anna", (5.0, 12.0, 30.0)), ("Gordon Pym", (12.0,)), ("i", (5.0,))):
        for size in sizes:
            one = code_run.run(tag, {"name": name, "size": size}, PATIENT)
            ok(one.shape is not None and len(one.shape.Solids) == 1, "a tag for %r, %g" % (name, size), one.message)


ODD = [  # (example, values, words of the refusal or "")
    ("Block with a hole", dict(width=33.3, depth=12.0, height=0.5), ""),
    ("Box with a lid", dict(width=20.0, depth=300.0, height=5.0, wall=6.0, gap=0.0), ""),
    ("Box with a lid", dict(width=20.0, depth=20.0, height=200.0, wall=0.8, lid=True), ""),
    ("Shelf bracket", dict(leg=30.0, width=26.0, thick=8.0, screw=5.0, holes=3.0), ""),
    ("Shelf bracket", dict(leg=500.0, thick=3.0), ""),
    ("Knob for a bolt", dict(size=20.0, height=8.0, grips=16.0, bolt=8.0), ""),
    ("Knob for a bolt", dict(size=500.0), ""),
    ("Honeycomb plate", dict(width=30.0, depth=300.0, cell=4.0, wall=0.4, frame=1.0), ""),
    ("Honeycomb plate", dict(frame=40.0), ""),
    ("Twisted vase", dict(height=20.0, width=200.0, sides=3.0, twist=180.0, lean=15.0, hollow=True, wall=4.0), ""),
    ("Twisted vase", dict(height=500.0, width=20.0, lean=-5.0), "The sides meet before the top"),
    ("Jar with a lid", dict(inside=15.0, height=20.0, wall=5.0, gap=2.0), ""),
    ("Pulley", dict(size=40.0, groove=12.0, bore=16.0), "The groove reaches the bore"),
    ("Pulley", dict(size=40.0, width=8.0, groove=2.0, angle=45.0), "The groove is wider"),
    ("Pipe bend", dict(inside=35.0, wall=10.0, bend=30.0, bolts=12.0), ""),
    ("Name tag", dict(name=""), "there are no letters"),
]


def odd():
    """The examples with several values at the ends of what they allow at once."""
    for title, values, words in ODD:
        one = code_run.run(code_examples.text_of(title), values, PATIENT)
        if words:
            ok(words in one.message, "%s with %s" % (title, values), one.message or "it ran")
        else:
            ok(one.shape is not None and one.shape.isValid() and len(one.shape.Solids) == 1,
               "%s with %s" % (title, values), one.message)


def answers():
    """The other program's answer is not trusted: each of these is refused in words, and the next run works."""
    import hashlib
    import json

    block = os.path.join(tempfile.gettempdir(), "fission180-code-block-%d.bin" % os.getpid())
    Part.makeBox(1, 2, 3).exportBinary(block)
    with open(block, "rb") as handle:
        whole = handle.read()
    os.remove(block)
    half = whole[: len(whole) // 2]
    good = {"mark": hashlib.sha256(whole).hexdigest(), "error": None, "params": [], "printed": [], "unit": "mm",
            "seconds": 1, "line": 1}
    record = {"name": "w", "kind": "length", "unit": "mm", "start": 5, "value": 5, "low": None, "high": None,
              "choices": None, "note": "", "line": 1}

    def said(answer, shape):
        job = code_run.Job("while True:\n    pass")
        if job.number is None:
            return None
        if shape is not None:
            with open(code_run.OUTSIDE.path("result-%d.bin" % job.number), "wb") as out:
                out.write(shape)
        code_run.write(code_run.OUTSIDE.path("answer-%d.json" % job.number),
                       answer if isinstance(answer, str) else json.dumps(answer))
        return job.poll()

    first = said(good, whole)
    if first is None:
        return ok(False, "there is a command-line program")
    ok(first.shape is not None and near(volume(first.shape), 6), "a whole answer is read", first.message)
    first = said(dict(good, params=[record]), whole)
    ok(first.shape is not None and first.params == [record], "a whole answer with a value", first.message)
    for what, answer, shape in (
            ("half a shape file", good, half), ("no shape file", good, None), ("another shape", good, whole + b" "),
            ("half a file with its own mark", dict(good, mark=hashlib.sha256(half).hexdigest()), half),
            ("no text", "", whole), ("a list", [], whole), ("null", "null", whole), ("deep", "[" * 99999, whole),
            ("an error of another kind", dict(good, error={"text": 5}), whole),
            ("a param that is none", dict(good, params=[5]), whole),
            ("a param's name with a tag", dict(good, params=[dict(record, name="<b>w")]), whole),
            ("a param of an unknown kind", dict(good, params=[dict(record, kind="shape")]), whole),
            ("a param without a number", dict(good, params=[dict(record, value="5")]), whole),
            ("a line that is no number", dict(good, line="x"), whole)):
        found = said(answer, shape)
        ok(found.shape is None and "could not be read" in found.message, "refused: " + what, found.message)
    ok(near(volume(code_run.run("make(box(1, 2, 3))").shape), 6), "the next run works after them")
    try:
        with open("/proc/%d/limits" % code_run.OUTSIDE.process.pid, encoding="utf-8") as handle:
            row = next(line for line in handle if line.startswith("Max address space"))
        ok(0 < int(row.split()[3]) <= 8 * 1024**3, "its memory has a limit", row)
    except (OSError, ValueError, StopIteration) as exc:
        ok(not os.path.isdir("/proc/self"), "its memory has a limit", exc)


ORPHAN = """import os, time
from fission180 import code_run, code_worker
job = code_run.Job("make(regular_polygon(1000, 100).extrude(5).fillet(0.01, 'top'))", None, 1)
print("\\norphan %d" % code_run.OUTSIDE.process.pid, flush=True)
time.sleep(1.5)
os.kill(os.getpid(), 9)
"""


def orphan():
    """Fission 180 is killed while a run hangs in one calculation of the kernel: the other program ends itself."""
    if os.name == "nt":
        return
    import subprocess

    from fission180 import code_worker, kernel_outside

    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    run = subprocess.run([kernel_outside._command(), "-c", "import sys; sys.path.insert(0, %r); exec(%r)" % (root, ORPHAN)],
                         capture_output=True, text=True, timeout=120)
    found = [line for line in run.stdout.splitlines() if line.startswith("orphan ")]
    if not ok(bool(found), "the other Fission 180 ran", run.stdout[-300:] + run.stderr[-300:]):
        return
    process = int(found[0].split()[1])
    until = time.monotonic() + code_worker.OVER_S + 60

    def alive():
        try:
            with open("/proc/%d/stat" % process, encoding="utf-8") as handle:
                return handle.read().rsplit(")", 1)[1].split()[0] != "Z"
        except OSError:
            return False

    ok(alive() or time.monotonic() > until - 60, "it was at work")
    while alive() and time.monotonic() < until:
        time.sleep(0.2)
    ok(not alive(), "it ended by itself")


def inside():
    """In the window's own process (a headset): what would hold it up long is refused before it begins, and what
    takes longer than INSIDE_S is ended."""
    limit, code_run.HERE[0] = code_run.INSIDE_S, True
    try:
        for text in ("make(regular_polygon(1000, 100).extrude(5).fillet(0.01, 'top'))",
                     "make(regular_polygon(200, 30).extrude(20, twist=3600))",
                     "make(box(200, 200, 2) - cylinder(1, 2).repeat(40, x=2).repeat(40, y=2))",
                     "make(rectangle(1, 1).sweep(helix(20, 2, 1000)))", "make(text('Ag8&' * 125, 10).extrude(2))",
                     "make(loft([regular_polygon(1000, 30), regular_polygon(999, 20).move(z=5)]))",
                     "n = 3000\nmake(polygon([((50 + i % 2) * cos(360 * i / n), (50 + i % 2) * sin(360 * i / n)) "
                     "for i in range(n)]).extrude(2))"):
            began = time.thread_time()  # (its own work: other programs may be busy)
            said = code_run.run(text)
            ok(said.shape is None and "too much for one calculation" in said.message, "refused inside: %r" % text[:60],
               said.message or "it ran")
            took = time.thread_time() - began
            ok(took < 20, "at once: %r" % text[:60], took)
        code_run.INSIDE_S = 0.0
        said = code_run.run("make(box(1, 1, 1))")
        ok(said.shape is None and "takes longer than 0 seconds" in said.message, "ended past its time", said.message)
        code_run.INSIDE_S = PATIENT
        for _title, _what, text in code_examples.EXAMPLES:
            said = code_run.run(text, seconds=PATIENT)
            ok(said.shape is not None, "the example runs inside: %r" % text[:40], said.message)
    finally:
        code_run.HERE[0], code_run.INSIDE_S = False, limit


def changed_files():
    """A design's file somebody changed: the record of the values is not what it should be. No other property is
    touched, and the step can be changed as before."""
    from fission180 import parameters as params

    fine = {"name": "w", "prop": "Value_w", "kind": "length", "unit": "mm", "start": 5, "note": "", "choices": None,
            "low": None, "high": None}
    for meta in ("[]", "5", "null", '{"params": 5}', '{"params": [5, {}, {"prop": "Label"}]}', '{"options": 7}',
                 '{"options": {"operation": "explode"}}', "x" * 99, '{"params": [%s]}' % _json(dict(fine, prop="Code")),
                 '{"params": [%s]}' % _json(dict(fine, prop="Shape")), '{"params": [%s]}' % _json(dict(fine, kind="text")),
                 '{"params": [%s]}' % _json(dict(fine, name=["w"])), '{"params": [%s]}' % _json(dict(fine, start="x"))):
        doc = App.newDocument("Changed")
        step = code_step.build(doc, 'w = param("w", 5, "mm")\nmake(box(w, 5, 2))')
        doc.recompute()
        step.Fission180Code = meta
        try:
            step.touch()
            doc.recompute()
            params.feature_rows(doc)
            code_step.read(step)
            code_step.update(step, text='w = param("w", 7, "mm")\nmake(box(w, 5, 2))')
            doc.recompute()
            ok("Code" in step.PropertiesList and near(volume(step.Shape), 70), "a changed file: %s" % meta[:80],
               step.getStatusString())
        except Exception as exc:
            ok(False, "a changed file: %s" % meta[:80], "%s: %s" % (type(exc).__name__, exc))
        App.closeDocument(doc.Name)


def _json(value):
    import json

    return json.dumps(value)


# Seconds for a program that is good: the check waits for its answer, whether it is right is asked and not how quick this
# computer is just now (the bolt: 9 s of work, 24 s on a busy one, and INSIDE_S refused it, 2026-12-30)
PATIENT = 900.0


def examples(some=slice(0, 10)):
    """Each example at its own values and at the ends of each value; the plain ones by hand."""
    hexagon = math.sqrt(3) / 2 * 100
    by_hand = {
        "Block with a hole": 60 * 40 * 10 - (4 - pi) * 160 - 160 * pi,
        "Box with a lid": (4000 - (4 - pi) * 25) * 30 - (76 * 46 - (4 - pi) * 9) * 28,
        "Shelf bracket": 23250 + 51**2 / 2 * 5 - 8 * (
            pi / 4 * 4.5**2 * 5 + pi * 2.25 / 12 * (20.25 + 40.5 + 81) - pi / 4 * 20.25 * 2.25),
        "Honeycomb plate": (6000 - (4 - pi) * 16) * 3 - 26 * hexagon * 3,
        "Gear wheel": _gear_wheel(),
        "Jar with a lid": pi / 4 * (58**2 * 50 + 54**2 * 10 - 50**2 * 58) - CUT * 2 * pi * (29 - OFF),
    }
    for title, _what, text in code_examples.EXAMPLES[some]:
        first = code_run.run(text, seconds=PATIENT)
        if not ok(first.shape is not None and len(first.shape.Solids) == 1, title, first.message):
            continue
        if title in by_hand:
            ok(near(volume(first.shape), by_hand[title]), title, "%r, by hand %r" % (
                volume(first.shape), by_hand[title]))
        for one in first.params:
            tries = [one[end] for end in ("low", "high") if one.get(end) is not None] + list(one.get("choices") or [])
            tries += [True] if one["kind"] == "truth" else []
            for value in tries:
                other = code_run.run(text, {one["name"]: value}, PATIENT)
                good = other.shape is not None and other.shape.isValid() and len(other.shape.Solids) == 1
                ok(good or "The groove is wider" in other.message, "%s, %s = %s" % (title, one["name"], value),
                   other.message)


LIP = """w = param("width", 40, "mm")
part = box(w, 40, 6)
print("built")
if w > 50:
    part += box(w, 5, param("lip", 10, "mm")).move(y=30)
make(part)"""


def once():
    """The AI's code_part with values given: the part is worked out once, in the program of its own and in the
    window's process (a first run only learns which values there are). "built" stands after the part's first shape."""
    from fission180.ai import headless

    host, ran, real = headless.HeadlessHost(), [], code_run.run
    strip = PLATE.replace("make(", "print('built')\nmake(")

    def run(*args, **more):
        ran.append(real(*args, **more))
        return ran[-1]

    def call(what, args, built, words, error=False):
        ran.clear()
        answer = headless.call("code_part", args, host)
        ok(answer["is_error"] == error and all(word in answer["text"] for word in words), what, answer["text"])
        ok(len([one for one in ran if one.printed]) == built, "%s: worked out so often" % what,
           [(one.printed, one.message) for one in ran])
        return answer

    code_run.run = run
    try:
        for here in (False, True):
            code_run.HERE[0], where = here, "inside" if here else "outside"
            doc = App.newDocument("Once")
            made = "%.6g mm3" % (50 * 40 * 6 - 3 * HOLE)
            call(where + ", new", {"code": strip, "values": {"holes": 3, "width": "5 cm"}}, 1, [made, "width = 50 mm"])
            step = next(o.Name for o in doc.Objects if code_step.is_code(o))
            call(where + ", changed", {"step": step, "values": {"width": 70}}, 1,
                 ["%.6g mm3" % (70 * 40 * 6 - 3 * HOLE), "holes = 3"])
            call(where + ", the value it has", {"step": step, "values": {"width": 70}}, 1, ["width = 70 mm"])
            call(where + ", none given", {"code": strip, "check": True}, 1, ["%.6g mm3" % (60 * 40 * 6 - 4 * HOLE)])
            call(where + ", no such value", {"step": step, "values": {"wide": 3}}, 1, ["width, holes"], error=True)
            call(where + ", asked for after a shape", {"code": LIP.replace("40, \"mm\"", "60, \"mm\""), "check": True,
                 "values": {"lip": 20}}, 2, ["%.6g mm3" % (60 * 40 * 6 + 60 * 5 * 20), "lip = 20 mm"])
            call(where + ", not asked for", {"code": LIP, "values": {"lip": 20}}, 1, ["lip", "width"], error=True)
            # (a step has its values from its last run: nothing is to be learnt, however late the program asks for one)
            one = LIP.replace("y=30", "y=22.5")  # (the lip on the plate's side: one piece)
            call(where + ", a step that asks late", {"code": one, "values": {"width": 60}}, 1, ["lip = 10 mm"])
            late = [o.Name for o in doc.Objects if code_step.is_code(o)][-1]
            call(where + ", a late one changed", {"step": late, "values": {"lip": "2 cm"}}, 1,
                 ["%.6g mm3" % (60 * 40 * 6 + 60 * 5 * 20), "lip = 20 mm"])
            call(where + ", another program for it", {"step": late, "code": one.replace("box(w, 5", "box(w, 6"),
                 "values": {"lip": 30}}, 2, ["%.6g mm3" % (60 * 40 * 6 + 60 * (6 * 30 - 0.5 * 6)), "lip = 30 mm"])  # (half a mm of it is in the plate)
            App.closeDocument(doc.Name)
    finally:
        code_run.run, code_run.HERE[0] = real, False


def files(folder):
    """STEP and STL out, read back."""
    from fission180.ai import headless

    doc = App.newDocument("Files")
    text = code_examples.text_of("Shelf bracket")
    step = code_step.build(doc, text)
    doc.recompute()
    wanted = volume(step.Shape)
    host = headless.HeadlessHost()
    for kind in ("step", "stl"):
        path = os.path.join(folder, "out." + kind)
        answer = headless.call("export", {"path": path}, host)
        if not ok(not answer["is_error"] and os.path.isfile(path), "export " + kind, answer["text"]):
            continue
        if kind == "step":
            shape = Part.read(path)
            ok(near(volume(shape), wanted) and len(shape.Solids) == 1, "the STEP file", volume(shape))
        else:
            import Mesh

            mesh = Mesh.Mesh(path)
            ok(near(mesh.Volume, wanted, 2e-3) and mesh.isSolid(), "the STL file", (mesh.Volume, wanted))
    App.closeDocument(doc.Name)


def same_as_ordinary_tools(rounds=30):
    """Random parts, made by a program and by the Box, Cylinder and Fillet tools."""
    from fission180.ai import headless

    dice = random.Random(727)
    host = headless.HeadlessHost()
    compared = 0
    for number in range(rounds):
        w, d, h = [dice.randint(20, 60) for _ in range(3)]
        lines = ["part = box(%d, %d, %d)" % (w, d, h)]
        calls = [("primitive", {"kind": "box", "x": -w / 2, "y": -d / 2, "length": w, "width": d, "height": h,
                                "operation": "new_body", "name": "Part"})]
        radius = dice.choice([0, 2, 3])
        if radius:
            lines.append("part = part.fillet(%d, 'upright')" % radius)
            calls.append(("fillet", {"radius": radius, "edges": {
                "type": "line", "parallel": [0, 0, 1], "count": 4}}))
        for _ in range(dice.randint(2, 6)):
            sign = dice.choice("+--")
            size, high = dice.randint(3, 15), dice.randint(4, 30)
            x, y = [round(dice.uniform(-0.45, 0.45) * v, 2) for v in (w, d)]
            z = round(dice.uniform(-0.2, 0.9) * h, 2)
            args = {"offset": z, "height": high, "operation": "join" if sign == "+" else "cut"}
            if dice.random() < 0.5:
                lines.append("part %s= cylinder(%d, %d).move(x=%s, y=%s, z=%s)" % (sign, size, high, x, y, z))
                args.update(kind="cylinder", x=x, y=y, diameter=size)
            else:
                deep = dice.randint(3, 15)
                lines.append("part %s= box(%d, %d, %d).move(x=%s, y=%s, z=%s)" % (sign, size, deep, high, x, y, z))
                args.update(kind="box", x=x - size / 2, y=y - deep / 2, length=size, width=deep)
            calls.append(("primitive", args))
        text = "\n".join(lines) + "\nmake(part)"
        answers = [headless.call("new_design", {"name": "Ordinary%d" % number}, host)]
        answers += [headless.call(tool, args, host) for tool, args in calls]
        doc = App.ActiveDocument
        wrong = [a["text"] for a in answers if a["is_error"]]
        if wrong:  # (a cut that misses, a cut in two: the ordinary tool says no; not this check's matter)
            App.closeDocument(doc.Name)
            continue
        made = [body.Shape for body in bodies.solid_bodies(doc)]  # (a join that touches nothing: a body of its own)
        shape = made[0].fuse(made[1:]) if len(made) > 1 else made[0]
        compared += 1
        result = code_run.run(text)
        if ok(result.shape is not None, "random part %d" % number, result.message + "\n" + text):
            mine = result.shape
            ok(near(volume(mine), volume(shape)) and near(mine.Area, shape.Area)
               and (mine.CenterOfGravity - shape.CenterOfGravity).Length < 1e-5, "random part %d" % number,
               "%r and %r\n%s" % (volume(mine), volume(shape), text))
        App.closeDocument(doc.Name)
    print("\ncode compared %d of %d random parts" % (compared, rounds), flush=True)
    ok(compared >= rounds // 3, "enough random parts were compared", compared)


PLATE = """w = param("width", 60, "mm")
n = param("holes", 4)
part = rectangle(w, 40).extrude(6)
part -= cylinder(5, 6).move(x=14).repeat_round(int(n))
make(part)"""
HOLE = pi * 2.5**2 * 6


def _edges(shape, fits):
    return ["Edge%d" % (i + 1) for i, e in enumerate(shape.Edges) if fits(e)]


def _top_long(e):
    """The two long edges on top."""
    ends = [v.Point for v in e.Vertexes]
    return len(ends) == 2 and all(abs(p.z - 6) < 1e-9 and abs(abs(p.y) - 20) < 1e-9 for p in ends) \
        and abs(ends[0].x - ends[1].x) > 1


def later_steps():
    """A fillet and a hole behind the step; its values and its program change."""
    doc = App.newDocument("Later")
    doc.UndoMode = 1
    step = code_step.build(doc, PLATE)
    doc.recompute()
    body = bodies.body_of(step)
    ok(near(volume(step.Shape), 14400 - 4 * HOLE), "the plate", volume(step.Shape))
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (step, _edges(step.Shape, _top_long))
    fillet.Radius = 1
    doc.recompute()
    top = next("Face%d" % (i + 1) for i, f in enumerate(fillet.Shape.Faces)
               if abs(f.CenterOfMass.z - 6) < 1e-9 and f.normalAt(0, 0).z > 0.9)
    sketch = body.newObject("Sketcher::SketchObject", "Centre")
    sketch.AttachmentSupport = [(fillet, top)]
    sketch.MapMode = "FlatFace"
    sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 3), False)
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile = sketch
    pocket.Type = "ThroughAll"
    doc.recompute()

    def check(what, w, n, corner=0.0):
        long = [e for e in step.Shape.Edges if _top_long(e)]
        picked = [step.Shape.getElement(s) for s in fillet.Base[1]]
        wanted = w * 240 - n * HOLE - 2 * CUT * w - 9 * pi * 6 - corner
        ok(near(volume(pocket.Shape), wanted) and len(long) == 2 and all(_top_long(e) for e in picked), what, "%r, by hand %r, %s" % (
            volume(pocket.Shape), wanted, [o.getStatusString() for o in (step, fillet, pocket)]))

    check("a fillet and a hole after it", 60, 4)
    step.Value_width = 90
    doc.recompute()
    check("the width changed", 90, 4)
    for n in (7, 3, 12, 4):
        step.Value_holes = n
        doc.recompute()
        check("%d holes" % n, 90, n)
    code_step.update(step, text=PLATE.replace("make(part)", "part = part.chamfer(1, 'upright straight')\nmake(part)"))
    doc.recompute()
    # (each corner of the plate cut off under the fillet: the long edges are 2 shorter)
    long = [step.Shape.getElement(s) for s in fillet.Base[1]]
    ok(all(_top_long(e) and near(e.Length, 88) for e in long), "another program: the fillet kept its edges",
       [e.Length for e in long])
    code_step.update(step, text="make(cylinder(40, 6))")
    doc.recompute()
    ok("Invalid" in fillet.State or fillet.Shape.isNull(), "edges that are gone are said, not taken elsewhere",
       (fillet.State, fillet.Base))
    code_step.update(step, text=PLATE)
    doc.recompute()
    ok(near(step.Value_width.Value, 60) or near(step.Value_width.Value, 90), "the values are there again")
    App.closeDocument(doc.Name)


STEPPED = '''w = param("w", 60, "mm")
h = param("h", 10, "mm")
n = param("n", 3)
step = param("step", 5, "mm")
p = box(w, 40, h) + box(w / 3, 40, h + step).move(x=-w / 3)
for i in range(n):
    p -= cylinder(5, h + 20).move(x=(i - (n - 1) / 2) * 6 + w / 6, y=-10)
make(p)'''


def gone_and_back():
    """A sketch on a face, and a fillet on an edge, that a value makes go away and come again. The face's number went to
    another face: the sketch jumped to it, the fillet rounded a straight edge in place of a hole's rim, without a word."""
    def plane_at(shape, way, at, axis):
        return next("Face%d" % (i + 1) for i, f in enumerate(shape.Faces) if type(f.Surface).__name__ == "Plane"
                    and f.normalAt(0, 0).dot(way) > 0.999 and abs(f.CenterOfMass[axis] - at) < 1e-6)

    for what, way, axis, where in (("the high top", V(0, 0, 1), 2, lambda v: v["h"] + v["step"]),
                                   ("the ledge", V(1, 0, 0), 0, lambda v: -v["w"] / 6),
                                   ("the low top", V(0, 0, 1), 2, lambda v: v["h"])):
        doc = App.newDocument("Gone")
        step = code_step.build(doc, STEPPED)
        doc.recompute()
        now = {"w": 60, "h": 10, "n": 3, "step": 5}
        sketch = bodies.body_of(step).newObject("Sketcher::SketchObject", "On")
        sketch.AttachmentSupport = [(step, plane_at(step.Shape, way, where(now), axis))]
        sketch.MapMode = "FlatFace"
        sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 1), False)
        doc.recompute()
        for name, value in (("n", 5), ("h", 14), ("w", 90), ("n", 0), ("step", 0), ("step", 5), ("n", 4), ("w", 60)):
            before = sketch.getGlobalPlacement()
            now[name] = value
            setattr(step, "Value_" + name, value)
            doc.recompute()
            place = sketch.getGlobalPlacement()
            if now["step"] == 0 and what != "the low top":
                ok(place.isSame(before, 1e-7) and "is gone" in getattr(sketch, "Fission180Warning", ""),
                   "a sketch on %s that is gone stays and says so" % what, (place, sketch.AttachmentSupport))
                continue
            ok(near(place.Base[axis], where(now)) and place.Rotation.multVec(V(0, 0, 1)).dot(way) > 0.999
               and not getattr(sketch, "Fission180Warning", ""), "a sketch on %s with %s = %s" % (what, name, value),
               (place, sketch.AttachmentSupport, sketch.State))
        App.closeDocument(doc.Name)

    doc = App.newDocument("Rim gone")
    step = code_step.build(doc, STEPPED)
    doc.recompute()
    rims = _edges(step.Shape, lambda e: type(e.Curve).__name__ == "Circle" and near(e.Curve.Center.z, 10))
    fillet = bodies.body_of(step).newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (step, rims[:1])
    fillet.Radius = 0.5
    doc.recompute()
    step.Value_n = 0
    doc.recompute()
    ok("Invalid" in fillet.State, "a fillet on a rim that is gone is red, not on another edge", (fillet.Base, fillet.State))
    App.closeDocument(doc.Name)


def rim():
    """The honeycomb plate with a fillet round its top: the rim keeps it whatever value changes."""
    doc = App.newDocument("Rim")
    step = code_step.build(doc, code_examples.HONEYCOMB)
    doc.recompute()

    def outer(e):
        box = e.optimalBoundingBox(False, False)
        return abs(box.ZMin - 3) < 1e-6 and abs(box.ZMax - 3) < 1e-6 and (
            max(abs(box.XMin), abs(box.XMax)) > step.Value_width.Value / 2 - 0.1
            or max(abs(box.YMin), abs(box.YMax)) > step.Value_depth.Value / 2 - 0.1)

    fillet = bodies.body_of(step).newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (step, _edges(step.Shape, outer))
    fillet.Radius = 1
    doc.recompute()
    ok(len(fillet.Base[1]) == 8 and "Invalid" not in fillet.State, "eight edges round the plate", fillet.Base[1])
    for name, value in (("cell", 14), ("cell", 7), ("cell", 10), ("width", 120), ("width", 60), ("width", 200),
                        ("depth", 90), ("depth", 45), ("wall", 3)):
        setattr(step, "Value_" + name, value)
        doc.recompute()
        ok(sorted(fillet.Base[1]) == sorted(_edges(step.Shape, outer)) and "Invalid" not in fillet.State,
           "the rim's fillet with %s = %s" % (name, value), fillet.Base[1])
    App.closeDocument(doc.Name)


def life(folder):
    """Undo, redo, formulas, a wrong value, save and open, suppress, the history marker, copy of a design."""
    doc = App.newDocument("Life")
    doc.UndoMode = 1
    parameters.add_user(doc, "board", "mm", "30 mm")
    doc.recompute()
    doc.openTransaction("Code")
    step = code_step.build(doc, PLATE)
    doc.recompute()
    doc.commitTransaction()
    body = bodies.body_of(step)
    doc.openTransaction("Values")
    code_step.update(step, values={"width": 60.0, "holes": 6.0}, formulas={"width": "2 * board"})
    doc.recompute()
    doc.commitTransaction()
    ok(near(volume(step.Shape), 14400 - 6 * HOLE), "a formula and a value", volume(step.Shape))
    parameters.set_user(doc, "board", "40 mm")
    doc.recompute()
    ok(near(volume(step.Shape), 80 * 240 - 6 * HOLE), "the parameter drives it", volume(step.Shape))
    rows = str(parameters.feature_rows(doc))
    ok("width" in rows and "2 * Parameters.board" in rows, "Change Parameters lists its values", rows[:600])
    parameters.set_user(doc, "board", "-1 mm")
    doc.recompute()
    ok("Invalid" in step.State and "line 3" in step.getStatusString(), "a value that cannot be is said",
       step.getStatusString())
    parameters.set_user(doc, "board", "40 mm")
    doc.recompute()
    ok(near(volume(step.Shape), 80 * 240 - 6 * HOLE), "and it comes back", step.getStatusString())

    path = os.path.join(folder, "life.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    before = dict(code_run.STATE)
    doc = App.openDocument(path)
    step = doc.getObject("Code")
    ok(near(volume(step.Shape), 80 * 240 - 6 * HOLE), "saved and opened", volume(step.Shape))
    doc.recompute(None, True)
    ok(code_run.STATE["outside"] == before["outside"] and code_run.STATE["here"] == before["here"],
       "opening and rebuilding runs no program", (before, code_run.STATE))
    doc.UndoMode = 1
    doc.openTransaction("One more")
    code_step.update(step, values={"holes": 2.0}, formulas={"width": "2 * board"})
    doc.recompute()
    doc.commitTransaction()
    ok(near(volume(step.Shape), 80 * 240 - 2 * HOLE), "changed after opening", volume(step.Shape))
    doc.undo()
    doc.recompute()
    ok(near(volume(step.Shape), 80 * 240 - 6 * HOLE), "Undo", volume(step.Shape))
    doc.redo()
    doc.recompute()
    ok(near(volume(step.Shape), 80 * 240 - 2 * HOLE), "Redo", volume(step.Shape))

    body = bodies.body_of(step)
    cut = code_step.build(doc, "make(cylinder(3, 6).move(x=30, y=15))", options={"operation": "cut", "into": body.Name})
    doc.recompute()
    drill = pi * 1.5**2 * 6
    ok(bodies.body_of(cut) is bodies.body_of(step), "a cut goes into the body")
    ok(near(volume(cut.Shape), 80 * 240 - 2 * HOLE - drill), "a cut", volume(cut.Shape))
    timeline_ops.suppress(doc, [cut.Name])
    ok(near(volume(bodies.body_of(step).Shape), 80 * 240 - 2 * HOLE), "suppressed", volume(bodies.body_of(step).Shape))
    timeline_ops.unsuppress(doc, [cut.Name])
    timeline_ops.roll(doc, timeline_core.tips_for_step(timeline_ops.timeline(doc), "prev"))
    ok(near(volume(bodies.body_of(step).Shape), 80 * 240 - 2 * HOLE), "the marker before the cut",
       volume(bodies.body_of(step).Shape))
    timeline_ops.roll_to_end(doc)
    ok(near(volume(bodies.body_of(step).Shape), 80 * 240 - 2 * HOLE - drill), "the marker at the end",
       volume(bodies.body_of(step).Shape))
    App.closeDocument(doc.Name)

    # a FreeCAD (or an older Fission 180) that does not know the step: the shape is there
    other = os.path.join(folder, "other.FCStd")
    with zipfile.ZipFile(path) as old, zipfile.ZipFile(other, "w") as new:
        for entry in old.infolist():
            data = old.read(entry)
            if entry.filename == "Document.xml":
                ok(b"fission180.code_step" in data, "the file names our module")
                data = data.replace(b"fission180.code_step", b"fission180.no_such_module")
            new.writestr(entry.filename, data)
    doc = App.openDocument(other)
    step = doc.getObject("Code")
    ok(near(volume(step.Shape), 80 * 240 - 6 * HOLE), "without our code the shape is still there", volume(step.Shape))
    step.touch()
    doc.recompute()
    ok(near(volume(step.Shape), 80 * 240 - 6 * HOLE), "and after a rebuild there", volume(step.Shape))
    App.closeDocument(doc.Name)


def operations():
    """New bodies, joins, cuts through several bodies, a component that is moved and turned."""
    doc = App.newDocument("Operations")
    doc.UndoMode = 1
    one = code_step.build(doc, "make(box(20, 20, 10))")
    doc.recompute()
    two = code_step.build(doc, "make(box(20, 20, 10).move(x=30))")
    doc.recompute()
    ok(bodies.body_of(one) is not bodies.body_of(two) and len(bodies.solid_bodies(doc)) == 2, "two bodies")
    try:
        code_step.build(doc, "make(box(1, 1, 1).repeat(3, x=5))")
        ok(False, "three pieces are no body")
    except code_step.CodeStepError as exc:
        ok("3 separate pieces" in str(exc) and "line 1" in str(exc), "three pieces are no body", exc)
    cut = code_step.build(doc, "make(cylinder(4, 60).turn(90, 'y').move(x=-10, z=5))",
                          options={"operation": "cut", "bodies": "auto"})
    doc.recompute()
    whole = sum(volume(b.Shape) for b in bodies.solid_bodies(doc))
    ok(near(whole, 8000 - 4 * pi * 40), "a cut through both bodies", whole)
    code_step.update(cut, text="make(cylinder(6, 60).turn(90, 'y').move(x=-10, z=5))")
    doc.recompute()
    whole = sum(volume(b.Shape) for b in bodies.solid_bodies(doc))
    ok(near(whole, 8000 - 9 * pi * 40), "changed in both bodies", whole)
    both = code_step.build(doc, "make(cylinder(3, 20).move(x=5).repeat(2, x=0, y=5))",
                           options={"operation": "cut", "into": bodies.body_of(one).Name,
                                    "bodies": [bodies.body_of(one)]})
    doc.recompute()
    ok("Invalid" not in both.State and near(volume(bodies.body_of(one).Shape) + volume(
        bodies.body_of(two).Shape), whole - 2 * pi * 2.25 * 10 + _crossing(3, 1.5, (0, 5))),
       "two holes with one step", (volume(bodies.body_of(one).Shape), both.getStatusString()))
    try:
        code_step.build(doc, "make(box(1, 1, 1).move(x=500))", options={"operation": "cut", "bodies": "auto"})
        ok(False, "a cut that reaches nothing")
    except primitives.PrimitiveError:
        ok(True, "a cut that reaches nothing")
    App.closeDocument(doc.Name)

    doc = App.newDocument("Idle")
    code_step.build(doc, "make(box(20, 20, 10))")
    doc.recompute()
    drill = code_step.build(doc, "x = param('x', 0, 'mm')\nmake(cylinder(4, 10).move(x=x))",
                            options={"operation": "cut", "bodies": "auto"})
    doc.recompute()
    ok(not idle_steps.problem(drill), "a cut that cuts is not marked", idle_steps.problem(drill))
    drill.Value_x = 50
    doc.recompute()
    ok("cuts nothing" in idle_steps.problem(drill), "a cut that misses is marked", idle_steps.problem(drill))
    App.closeDocument(doc.Name)

    doc = App.newDocument("Component")
    part = components.new_component(doc, "Arm")
    part.Placement = App.Placement(V(100, 50, 7), App.Rotation(V(0, 0, 1), 90))
    doc.recompute()
    step = code_step.build(doc, "make(box(20, 10, 5).move(x=10))", component=part)
    doc.recompute()
    body = bodies.body_of(step)
    ok(components.container_of(body) is part, "it goes into the component")
    box = bodies.global_shape(body).BoundBox
    ok(near(box.XMin, 95) and near(box.XMax, 105) and near(box.YMin, 50) and near(box.YMax, 70)
       and near(box.ZMin, 7), "its numbers are the component's", box)
    hole = code_step.build(doc, "make(cylinder(4, 5).move(x=10))", options={"operation": "cut", "into": body.Name})
    doc.recompute()
    ok(near(volume(hole.Shape), 1000 - 20 * pi), "a cut in it", volume(hole.Shape))
    part.Placement = App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 45))
    doc.recompute()
    ok(near(volume(hole.Shape), 1000 - 20 * pi) and "Invalid" not in hole.State, "the component moved")
    App.closeDocument(doc.Name)


def copies():
    """A pasted component, a body pasted into another design, a body moved to a component, configurations, inches."""
    from fission180 import configurations, design_paste, design_units, instances

    doc = App.newDocument("Copies")
    doc.UndoMode = 1
    part = components.new_component(doc, "Plate")
    step = code_step.build(doc, PLATE, component=part)
    code_step.update(step, values={"width": 70.0})
    doc.recompute()
    body = bodies.body_of(step)
    other = instances.paste_new(part)
    doc.recompute()
    copied = next(o for o in other.OutListRecursive if code_step.is_code(o))
    copied.Value_width = 50
    doc.recompute()
    ok(copied is not step and near(volume(copied.Shape), 50 * 240 - 4 * HOLE), "Paste New", volume(copied.Shape))
    ok(near(volume(step.Shape), 70 * 240 - 4 * HOLE), "the original keeps its value", volume(step.Shape))

    second = App.newDocument("Second")
    made = design_paste.paste(second, [body])
    second.recompute()
    there = [o for o in second.Objects if code_step.is_code(o)]
    if ok(len(there) == 1, "pasted into another design", made):
        there[0].Value_holes = 3
        second.recompute()
        ok(near(volume(there[0].Shape), 70 * 240 - 3 * HOLE), "and it is a program there", volume(there[0].Shape))
    App.closeDocument(second.Name)

    App.setActiveDocument(doc.Name)
    configurations.create(doc)
    column = configurations.add_columns(doc, [
        configurations.aspect_for(doc, "model", step, "Value_width")])[0]
    row = configurations.add_rows(doc)
    row = row[0] if isinstance(row, (list, tuple)) else row
    configurations.set_values(doc, row, {column: "90 mm"})
    configurations.activate(doc, row)
    doc.recompute()
    ok(near(volume(step.Shape), 90 * 240 - 4 * HOLE), "a configuration changes a value", volume(step.Shape))
    App.closeDocument(doc.Name)

    doc = App.newDocument("Inches")
    design_units.set_units(doc, 3)
    step = code_step.build(doc, "w = param('w', 2)\nl = param('l', 25.4, 'mm')\nmake(box(w, l, 1))")
    doc.recompute()
    ok(near(volume(step.Shape), 2 * 25.4), "a bare number is a millimetre in an inch design too", volume(step.Shape))
    code_step.update(step, "units('in')\nw = param('w', 2, 'in')\nmake(box(w, 1, 1))")
    doc.recompute()
    ok(near(volume(step.Shape), 2 * 25.4**3) and near(step.Value_w.Value, 50.8), "units('in')", volume(step.Shape))
    params = code_step.params_of(step)
    typed, _formulas = code_step.typed_values(doc, params, {"w": "3"})
    ok(near(typed["w"], 76.2), "3 typed for a value in inches", typed)
    typed, _formulas = code_step.typed_values(doc, params, {"w": "10 mm"})
    ok(near(typed["w"], 10), "10 mm typed there", typed)
    design_units.set_units(doc, 0)
    App.closeDocument(doc.Name)


def _crossing(radius, small, places, steps=4000):
    """What cylinders of radius `small` along z share with one of `radius` along x (Simpson), at these y."""
    total = 0.0
    for y0 in places:
        h = 2 * small / steps
        for i in range(steps + 1):
            t = -small + i * h
            y = y0 + t
            if abs(y) >= radius:
                continue
            f = 2 * math.sqrt(max(0.0, small * small - t * t)) * 2 * math.sqrt(radius * radius - y * y)
            total += f * (1 if i in (0, steps) else 4 if i % 2 else 2) * h / 3
    return total


def running():
    """An endless calculation is stopped, a crash of the other program is said, both without harm to this one."""
    began = time.monotonic()
    job = code_run.Job("b = box(9, 9, 9)\nfor i in range(400):\n    b = (b - cylinder(3, 9).move(x=i / 100)).fillet(0.01)"
                       "\nmake(b)")
    while time.monotonic() - began < 0.5 and job.poll() is None:
        time.sleep(0.01)
    stopping = time.monotonic()
    job.cancel(wait=True)
    ok(time.monotonic() - stopping < 10 and job.result is not None and job.result.shape is None, "Stop",
       job.result and job.result.message)
    ok(near(volume(code_run.run("make(box(1, 2, 3))").shape), 6), "the next run works")
    # (one calculation of the kernel that takes much longer than its second: the other program is ended in the middle of it)
    began = time.monotonic()
    said = code_run.run("make(regular_polygon(1000, 100).extrude(5).fillet(0.01, 'top'))", seconds=1)
    took = time.monotonic() - began
    ok(said.shape is None and "takes longer than 1 seconds" in said.message, "one long calculation is ended", said.message)
    ok(took < 1 + code_run.GRACE_S + 10, "and not long after its time", took)
    job = code_run.Job("while True:\n    pass")
    ok(near(volume(code_run.run("make(box(1, 2, 3))").shape), 6) and (job.number is None or job.displaced)
       and not code_run.busy(), "a run that another one pushed aside knows it (the dialog begins it again)")
    job = code_run.Job("while True:\n    pass")
    if job.number is not None:
        code_run.OUTSIDE.process.kill()  # (as a crash of the geometry kernel would end it)
        code_run.OUTSIDE.process.wait()
        while job.poll() is None:
            time.sleep(0.01)
        ok("crashed" in job.result.message, "a crash is said", job.result.message)
        ok(near(volume(code_run.run("make(box(1, 2, 3))").shape), 6), "and the next run works")


def report(checks, only=""):
    """Runs the checks [(name, function)], or only those named ("parts,rim"), and prints how it went."""
    for name, check in checks:
        if only and name not in only.split(","):
            continue
        began = time.monotonic()
        try:
            check()
        except Exception as exc:
            import traceback

            ok(False, "a check stopped", "%s\n%s" % (exc, traceback.format_exc()[-1500:]))
        print("\ncode took %.1f s %s" % (time.monotonic() - began, name), flush=True)
    print("\ncode done %d" % _count[0], flush=True)


def main(only=""):
    folder = tempfile.mkdtemp(prefix="fission180-code-")
    picks.install()
    try:
        report([
            ("parts", parts), ("programs", programs), ("silent", silent), ("answers", answers), ("orphan", orphan),
            ("inside", inside), ("once", once), ("changed", changed_files), ("letters", letters), ("odd", odd),
            ("examples", examples), ("bolts", lambda: examples(slice(10, None))), ("files", lambda: files(folder)),
            ("ordinary", same_as_ordinary_tools), ("later", later_steps), ("gone", gone_and_back), ("rim", rim),
            ("life", lambda: life(folder)), ("operations", operations), ("copies", copies), ("running", running)], only)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
