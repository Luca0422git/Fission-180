# SPDX-License-Identifier: LGPL-2.1-or-later
"""Designs of Partdown 3 built as Fission designs (no window): units, curves that go on smoothly, holes and sketches on a
place written into their own line. Run by Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>"
per check and "partdown three done <n>".

Sizes are worked out by hand here, solids to compare with are made from boxes and cylinders."""

import math

import FreeCAD as App
import Part

from Fission180Tests.headless.partdown_build_check import V, built, say, solid
from Fission180Tests.headless.partdown_features_check import apart, close, ran

BLOCK = "sketch base on xy { r = rect(60 mm, 40 mm) }\nblock = extrude(base, 20 mm)\n"


def part(text, title="Test"):
    return 'partdown 3\npart "%s" {\n%s\n}\n' % (title, text)


def drill(d, depth, at, way=(0, 0, -1)):
    return Part.makeCylinder(d / 2.0, depth, V(*at), V(*way))


def block():
    return Part.makeBox(60, 40, 20, V(-30, -20, 0))


def is_like(what, text, wanted, limit=1e-3, notes=False):
    _doc, made = built({"a.part": part(text)})
    said = [f["reason"] for f in made.findings if not notes or f["level"] != "note"]
    if said:
        say(False, "%s: %s" % (what, "; ".join(said)))
    else:
        left = apart(solid(made), wanted)
        say(left < limit, "%s (%.2e mm3 off)" % (what, left))
    close()


def volume(made):
    from fission180 import mass_exact

    return mass_exact.volume(solid(made))


def set_to(doc, name, text):
    from fission180 import parameters

    parameters.set_user(doc, name, text)
    doc.recompute()
    return [o.Label for o in doc.Objects if "Invalid" in o.State]


def unit_by_unit():
    text = ("param long = 2 inch in 1..3 inch\nparam thick = 4 mm\nlet arc = 90 deg\nlet run = 40 mm * arc / 1 rad\n"
            "sketch s on xy { r = rect(long, run) }\nplate = extrude(s, thick + 1/2 inch)\n"
            "h = hole(plate.top, at: [0, 0], d: 1/4 inch)")  # fmt: skip
    doc, made = built({"a.part": part(text)})
    wide, high = 20 * math.pi, 4 + 12.7

    def size(long):
        return (long * wide - math.pi * 3.175**2) * high

    say(not made.findings, "inches and radians: %s" % [f["reason"] for f in made.findings])
    say(abs(volume(made) - size(50.8)) < 1e-3, "2 inch by 40 mm * 90 deg: %.4f of %.4f mm3" % (volume(made), size(50.8)))
    say(not set_to(doc, "long", "3 inch") and abs(volume(made) - size(76.2)) < 1e-3, "it follows its parameter in inches")
    close()


# Half a lens beside a rectangle of 30 x 20 mm: from (30, 0) to (30, 20), leaving along +x and arriving along -x. With
# handles of h = 20 / 3 mm it is x = 30 + 3 h t (1 - t), y = 20 (3 t^2 - 2 t^3), and the area beside x = 30 is 12 h.
LENS = "sketch s on xy { a = path([0, 0], line([w, 0]), spline([[w, 20 mm]], smooth: both), line([0, 20 mm])) }\nb = extrude(s, 5 mm)"


def smooth():
    doc, made = built({"a.part": part("param w = 30 mm\n" + LENS)})
    say(not made.findings, "a smooth end is made: %s" % [f["reason"] for f in made.findings])
    say(abs(volume(made) - 5 * (600 + 80)) < 1e-3, "its solid: %.4f of 3400 mm3" % volume(made))
    say(not set_to(doc, "w", "42 mm") and abs(volume(made) - 5 * (840 + 80)) < 1e-3, "it follows a parameter: %.4f of 4600 mm3" % volume(made))
    close()
    # the line before it turns with a parameter: the curve turns with it, and is the one of a fresh import
    text = ("param rise = 6 mm\nsketch s on xy { a = path([0, 0], line([20 mm, rise]), spline([[34 mm, 12 mm], [30 mm, 24 mm]], "
            "smooth: start), line([0, 24 mm])) }\nb = extrude(s, 5 mm)")  # fmt: skip
    doc, made = built({"a.part": part(text)})
    broken = set_to(doc, "rise", "-5 mm")
    got = solid(made).copy()
    kink = _kink(got, V(20, -5, 0))
    _doc, fresh = built({"b.part": part(text.replace("rise = 6 mm", "rise = -5 mm"))})
    left = apart(got, solid(fresh))
    say(not broken and left < 1e-3, "a curve that follows a line turns with it (%.2e mm3 off a fresh import)" % left)
    say(kink < 1e-4, "... and runs on without a corner (%.1e deg)" % kink)
    close()
    # copies and mirror images of it
    leaf = "path([4 mm, 0], line([14 mm, 0]), spline([[14 mm, 6 mm]], smooth: both), line([4 mm, 6 mm]))"
    for what, shape, count in (("a mirror image", "mirror(%s, across: y)" % leaf, 1),
                               ("four turned copies", "spin(%s, count: 4)" % leaf.replace("[4 mm, 0]", "[8 mm, 0]").replace("[4 mm, 6 mm]", "[8 mm, 6 mm]"), 4)):  # fmt: skip
        _doc, made = built({"a.part": part("sketch s on xy { a = %s }\nb = extrude(s, 5 mm)" % shape)})
        flat = (10 if count == 1 else 6) * 6 + 6 * 6 / 5.0  # (12 h of a lens 20 mm high is a fifth of its height squared)
        wrong = [f["reason"] for f in made.findings if f["level"] != "note"]
        say(not wrong and abs(volume(made) - 5 * count * flat) < 1e-3, "%s of a smooth shape: %.4f of %.4f mm3 %s" % (
            what, volume(made) if made.bodies else 0, 5 * count * flat, wrong))  # fmt: skip
        close()


def _kink(shape, at):
    """The angle in degrees between the two edges that lie in the plane z = 0 and meet at `at`."""
    ways = []
    for edge in shape.Edges:
        ends = [edge.valueAt(p) for p in edge.ParameterRange]
        if any(abs(p.z) > 1e-6 for p in ends):
            continue
        for k, p in enumerate(ends):
            if (p - at).Length < 1e-5:
                ways.append(edge.tangentAt(edge.ParameterRange[k]) * (1 if k == 0 else -1))
    if len(ways) != 2:
        return 180.0
    return math.degrees(math.pi - ways[0].getAngle(ways[1]))


def places():
    text = BLOCK + "h = hole(place(origin: [30 mm, 0, 7 mm], z: [1, 0, 0]), at: [[0, 0], [5 mm, 2 mm]], d: 5 mm, depth: 14 mm)"
    doc, made = built({"a.part": part(text)})
    say(not made.findings, "a hole on a place of its own: %s" % [f["reason"] for f in made.findings])
    got = solid(made)
    first = block().cut(drill(5, 14, (30, 0, 7), (-1, 0, 0)))
    # (x of that place is not given: the second hole is 5 and 2 mm from the first one, one way or the other)
    off = [apart(got, first.cut(drill(5, 14, (30, y, z), (-1, 0, 0))))
           for y, z in ((5, 9), (-5, 9), (5, 5), (-5, 5), (2, 12), (-2, 12), (2, 2), (-2, 2))]  # fmt: skip
    say(min(off) < 1e-3, "... with two holes (%.2e mm3 off)" % min(off))
    close()
    named = text.replace("h = hole(place(origin: [30 mm, 0, 7 mm], z: [1, 0, 0])", "frame side = place(origin: [30 mm, 0, 7 mm], z: [1, 0, 0])\nh = hole(side")
    _doc, made = built({"a.part": part(named)})
    left = apart(solid(made), got)
    say(left < 1e-3, "it is the hole on a frame with a name (%.2e mm3 off)" % left)
    close()
    is_like("a hole on the axis of another", BLOCK + "h = hole(block.top, at: [6 mm, 5 mm], d: 4 mm)\n"
            "k = hole(axis(h, at: block.top), at: [0, 0], d: 9 mm, depth: 3 mm)",
            block().cut(drill(4, 20, (6, 5, 20))).cut(drill(9, 3, (6, 5, 20))))  # fmt: skip
    text = "param high = 25 mm\n" + BLOCK + "sketch s on place(origin: [0, 0, high], z: [0, 0, -1], x: [1, 0, 0]) { r = rect(8 mm, 6 mm, center: [10 mm, 4 mm]) }\n" + "p = extrude(s, 5 mm + 1 mm)"  # fmt: skip
    doc, made = built({"a.part": part(text)})
    # (z down and x to the right: y of that sketch runs to -y; it goes down from 25 to 19)
    wanted = block().fuse(Part.makeBox(8, 6, 6, V(6, -7, 19)))
    left = apart(solid(made), wanted)
    say(not made.findings and left < 1e-3, "a sketch on a place of its own (%.2e mm3 off)" % left)
    broken = set_to(doc, "high", "24 mm")
    left = apart(solid(made), block().fuse(Part.makeBox(8, 6, 6, V(6, -7, 18))))
    say(not broken and left < 1e-3, "... which a parameter moves (%.2e mm3 off)" % left)
    close()


def pieces():
    text = "wire = tube(along: helix(d: 14 mm, pitch: 6 mm%s, turns: 3), d: 2 mm)"
    sizes = []
    for word in ("", "/rev"):
        _doc, made = built({"a.part": part(text % word)})
        sizes.append(volume(made) if not made.findings else 0)
        close()
    # a wire's volume is its cross-section times the length of its middle
    wanted = math.pi * math.hypot(3 * math.pi * 14, 3 * 6)
    say(max(abs(s - wanted) for s in sizes) < 2e-3 * wanted, "a coil, 6 mm and 6 mm/rev: %s of %.2f mm3" % (sizes, wanted))
    high = 10 * math.sqrt(3) / 2
    wanted = block()
    for x, y in [(-10, 0), (0, 0), (10, 0)] + [(x, y) for x in (-5, 5) for y in (-high, high)]:
        wanted = wanted.cut(drill(3, 20, (x, y, 20)))
    is_like("a staggered grid of holes", BLOCK + "h = hole(block.top, at: spread(rect(20.5 mm, 20.5 mm), step: 10 mm, stagger: true), d: 3 mm)",
            wanted, notes=True)  # fmt: skip


def only_touching():
    """A bar that meets the block along one edge only: two solids, which is said at its line."""
    text = BLOCK + "sketch t on xy(20 mm) { r = rect(10 mm, 10 mm, center: [35 mm, 0]) }\nbar = extrude(t, 9 mm)"
    _doc, made = built({"a.part": part(text)})
    said = [(f["line"], f["reason"]) for f in made.findings]
    say(len(solid(made).Solids) == 2 and len(said) == 1 and said[0][0] == 6 and "touches" in said[0][1], "a bar that only touches: %s" % said)
    close()
    _doc, made = built({"a.part": part(text.replace("center: [35 mm", "center: [34 mm"))})
    say(not made.findings and len(solid(made).Solids) == 1, "one that overlaps is one solid, and nothing is said")
    close()
    _doc, made = built({"a.part": part(text.replace("center: [35 mm", "center: [55 mm"))})
    say(not made.findings and len(solid(made).Solids) == 2, "one that stands apart is meant to")
    close()


# A torsion spring: its first leg only touches the flat end of the coil, along a line; the second one runs into the coil.
SPRING = ("param out = 7 mm\ncoil = tube(along: helix(d: 9 mm, pitch: 1 mm, turns: 3.5), d: 0.8 mm)\n%s"
          "rise = tube(along: [[-4.5 mm, 0, 3.5 mm], [-4.5 mm, 0, 7 mm]], d: 0.8 mm)")  # fmt: skip
LEG = "leg = tube(along: [[4.5 mm, -0.4 mm, 0], [out, -0.4 mm, 0]], d: 0.8 mm)\n"


def in_error(doc):
    return [o.Label for o in doc.Objects if "Invalid" in o.State]


def spring():
    import os
    import tempfile

    _doc, made = built({"a.part": part(SPRING % "")})
    rest = volume(made)
    say(not made.findings, "a coil with one leg: %s" % [f["reason"] for f in made.findings])
    close()
    doc, made = built({"a.part": part(SPRING % LEG)})
    said = [(f["level"], f["line"]) for f in made.findings]
    say(said == [("note", 5)] and "touches" in made.findings[0]["reason"], "the leg that only touches is said: %s" % made.findings)
    wanted = rest + math.pi * 0.16 * 2.5

    def right(when):
        body = next(o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body")
        got = sum(s.Volume for s in body.Shape.Solids)
        say(not in_error(App.ActiveDocument) and len(body.Shape.Solids) == 1 and abs(got - wanted) < 1e-3 * wanted,
            "the spring, %s: %s in error, %d solids, %.4f of %.4f mm3" % (
                when, in_error(App.ActiveDocument), len(body.Shape.Solids), got, wanted))  # fmt: skip

    right("made")
    for obj in doc.Objects:
        obj.touch()
    doc.recompute(None, True)
    right("all computed again")
    wanted += math.pi * 0.16 * 2
    set_to(doc, "out", "9 mm")
    right("with a longer leg")
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-partdown-"), "spring.FCStd")
    doc.saveAs(path)
    close()
    doc = App.openDocument(path)
    for obj in doc.Objects:
        obj.touch()
    doc.recompute(None, True)
    right("opened again")
    close()


def taken_back():
    """A step that is made and then does not compute goes out of the timeline again, with its path: it stayed there in
    error, hidden, and every change in the design tried it once more."""
    from fission180.partdown import build, touching

    look, touching.look = touching.look, lambda *_args: False
    compute = build.Part_._compute

    def none_for_rise(self, obj):
        """(FreeCAD 1.1.4 cannot join this pipe to a leg it only touches; Fission 180's own build can)"""
        if obj.Label == "Rise":
            raise build.Cannot("the step does not build.")
        compute(self, obj)

    build.Part_._compute = none_for_rise
    try:
        doc, made = built({"a.part": part(SPRING % LEG)})
    finally:
        touching.look, build.Part_._compute = look, compute
    stops = [f["line"] for f in made.findings if f["level"] == "stop"]
    body = list(made.bodies.values())[0]
    say(stops == [6], "the step that cannot be joined is said at its line: %s" % made.findings)
    say(not in_error(doc) and not [o.Label for o in doc.Objects if "rise" in o.Label.lower()], "nothing of it is left: %s" % in_error(doc))
    say(body.Tip is not None and body.Tip.Label == "Leg" and len(body.Shape.Solids) == 2, "the part ends before it")
    # one that fails later (here by hand) is said with its part and line
    made.findings.clear()
    from fission180 import parameters

    parameters.set_user(doc, "out", "4.5 mm")  # (a path without a length)
    doc.recompute()
    made._in_error()
    say(bool(in_error(doc)) and [f["line"] for f in made.findings] == [5] and "Test" in made.findings[0]["reason"],
        "a step in error is said: %s" % [(f["line"], f["reason"]) for f in made.findings])  # fmt: skip
    close()


def both_versions():
    """A part of version 2 and one of version 3 in one assembly, joined."""
    old = 'partdown 2\npart "Old" {\n  sketch s on xy { r = rect(20, 10) }\n  b = extrude(s, 5)\n  frame up = place(origin: [4, 1, 5], z: [0, 0, 1], x: [1, 0, 0])\n}\n'
    new = 'partdown 3\npart "New" {\n  sketch s on xy { r = rect(6 mm, 8 mm) }\n  b = extrude(s, 3 mm)\n  frame down = place(origin: [0, 0, 0], z: [0, 0, -1], x: [1, 0, 0])\n}\n'
    main = 'partdown 3\nassembly "Both" {\n  use old = part("old.part")\n  use new = part("new.part")\n  joint j = prismatic(old.up, new.down, limit: 0..1 inch, at: 2 mm)\n}\n'
    _doc, made = built({"old.part": old, "new.part": new, "main.asm": main}, main="main.asm")
    say(not made.findings, "both versions in one design: %s" % [f["reason"] for f in made.findings])
    left = off_place(made)
    say(left < 1e-6, "the new part stands 2 mm above the old one's frame (%.1e mm off)" % left)
    close()


def off_place(made):
    box = solid(made, "new.part").BoundBox
    wanted = App.BoundBox(1, -3, 7, 7, 5, 10)  # (6 x 8 x 3 mm about (4, 1), from 5 + 2 mm)
    return max(abs(getattr(box, k) - getattr(wanted, k)) for k in ("XMin", "XMax", "YMin", "YMax", "ZMin", "ZMax"))


def main():
    ran("three", unit_by_unit, smooth, places, pieces, only_touching, spring, taken_back, both_versions)
