# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Partdown features that run along a path or through outlines, built as Fission designs (no window). Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown features done <n>".

Every solid is compared with one made here from cylinders, rings and prisms (never with another sweep), and after a change
of a parameter with a fresh import of the changed file."""

import math
import re

import FreeCAD as App
import Part

from Fission180Tests.headless.partdown_build_check import V, _checks, built, off, part, say, solid


def ran(name, *checks):
    """Runs the checks of a module and prints how many there were."""
    import traceback

    for check in checks:
        try:
            check()
        except Exception:
            traceback.print_exc()
            say(False, "%s raised an error" % check.__name__)
    print("partdown %s done %d" % (name, _checks["n"]), flush=True)


def close():
    for name in list(App.listDocuments()):
        App.closeDocument(name)


def follows(what, text, changes, limit=1e-4, notes=False):
    """The part of `text` with other parameters: the design changed by hand and the changed file imported again are the
    same solid. `changes`: {parameter: (the text of its value in the file, another)}. `notes`: it may say something."""
    from fission180 import parameters

    doc, made = built({"a.part": part(text)})
    if wrong(made, notes):
        close()
        return say(False, "%s: %s" % (what, "; ".join(f["reason"] for f in made.findings)))
    for name, (old, new) in changes.items():
        kind = re.search(r"param %s: (\w+) = " % name, text).group(1)
        line = "param %s: %s = " % (name, kind)
        assert line + old in text, name
        text = text.replace(line + old, line + new)
        unit = {"length": " mm", "angle": " deg"}.get(kind, "")
        parameters.set_user(doc, name, new if any(c.isalpha() for c in new) else new + unit)
    doc.recompute()
    broken = [o.Label for o in doc.Objects if "Invalid" in o.State or "Error" in o.State]
    if broken:
        close()
        return say(False, "%s: after the change %s fails" % (what, ", ".join(broken)))
    got = solid(made).copy()
    _doc, fresh = built({"b.part": part(text)})
    if wrong(fresh, notes):
        close()
        return say(False, "%s with the other numbers: %s" % (what, "; ".join(f["reason"] for f in fresh.findings)))
    left = apart(got, solid(fresh))
    say(left < limit, "%s follows %s (%.2e mm3 off)" % (what, ", ".join(changes), left))
    close()


def wrong(made, notes=False):
    return [f for f in made.findings if not notes or f["level"] != "note"]


def refused(what, text, word):
    """The line is refused, with a reason that says `word`."""
    _doc, made = built({"a.part": part(text)})
    reasons = [f["reason"] for f in made.findings]
    say(any(word in r for r in reasons), "%s is refused: %s" % (what, "; ".join(reasons)))
    close()


SEAMS = (0, 37, 73, 111, 158)  # where the circle of a rod begins: with some, OpenCASCADE's booleans lose pieces of it


def rod(points, bend, r, seam=0):
    """The solid round straight lines with round corners: cylinders and pieces of rings, one circle carried along."""
    for begin in SEAMS:
        out, pieces = _rod([V(*p) for p in points], bend, r, begin + seam)
        if abs(out.Volume - pieces) < 1e-6 * pieces:
            return out.removeSplitter()
    raise RuntimeError("the pieces of the rod to compare with cannot be joined")


def _rod(points, bend, r, seam):
    disc = Part.Face(Part.Wire(Part.makeCircle(r, points[0], points[1] - points[0])))
    disc.rotate(points[0], points[1] - points[0], seam)
    out, begin, pieces = None, points[0], 0.0
    for i in range(1, len(points)):
        way, end, bow = (points[i] - points[i - 1]).normalize(), points[i], None
        if i < len(points) - 1:
            on = (points[i + 1] - points[i]).normalize()
            turn = way.getAngle(on)
            end = points[i] - way * (bend * math.tan(turn / 2.0))
            middle = end + (on - way * on.dot(way)).normalize() * bend
            bow = (middle, way.cross(on).normalize(), math.degrees(turn))
        solids = [disc.extrude(end - begin)]
        disc = disc.translated(end - begin)
        if bow is not None:
            solids.append(disc.revolve(*bow))
            disc = disc.copy()
            disc.rotate(*bow)
            begin = points[i] + on * (points[i] - end).Length
        for one in solids:
            one = one if one.Volume > 0 else one.reversed()
            pieces += one.Volume
            out = one if out is None else out.fuse(one)
    return out, pieces


def apart(got, wanted):
    """mm3 by which two solids differ: what only one has, or their volumes, or (as large) their boxes."""
    one, other = (s.optimalBoundingBox(False, False) for s in (got, wanted))
    corners = [(getattr(one, k), getattr(other, k)) for k in ("XMin", "XMax", "YMin", "YMax", "ZMin", "ZMax")]
    if max(abs(a - b) for a, b in corners) > 0.05:
        return max(got.Volume, wanted.Volume)
    return max(off(got, wanted), abs(got.Volume - wanted.Volume))


def shown(what, text, wanted, limit=1e-3, notes=False):
    """The part is the solid `wanted` (or a function that makes it with its round pieces begun elsewhere). `notes`: it may
    say something."""
    _doc, made = built({"a.part": part(text)})
    if wrong(made, notes):
        say(False, "%s: %s" % (what, "; ".join(f["reason"] for f in made.findings)))
        return close()
    got, left = solid(made), None
    for seam in SEAMS if callable(wanted) else (0,):
        left = apart(got, wanted(seam) if callable(wanted) else wanted)
        if left < limit:
            break
    say(left < limit and got.isValid() and len(got.Solids) == 1, "%s (%.2e mm3 off)" % (what, left))
    close()


def tubes():
    ell = [[-20, 0, 5], [-20, 0, 40], [25, 0, 40], [25, 0, 12]]
    shown("a tube in xz", "t = tube(along: %s, d: 6, bend: 9)" % ell, lambda seam: rod(ell, 9, 3, seam))
    low = [[0, 0, 7], [30, 0, 7], [45, 25, 7]]
    shown("a hollow tube in xy", "t = tube(along: %s, d: 8, bend: 12, wall: 1.5)" % low,
          lambda seam: rod(low, 12, 4, seam).cut(rod(low, 12, 2.5, seam)))  # fmt: skip
    side = [[4, 0, 0], [4, 20, 0], [4, 30, 30]]
    shown("a tube in yz", "t = tube(along: %s, d: 5, bend: 7)" % side, lambda seam: rod(side, 7, 2.5, seam))
    space = [[0, 0, 0], [30, 0, 0], [30, 25, 10], [10, 40, 30]]
    shown("a tube in space", "t = tube(along: %s, d: 4, bend: 8)" % space, lambda seam: rod(space, 8, 2, seam))
    shown("a straight tube", "t = tube(along: [[1, 2, 3], [9, 12, 20]], d: 4)", rod([[1, 2, 3], [9, 12, 20]], 0, 2))
    # corners cut on the bevel
    half = Part.makeBox(200, 200, 200, V(-100, 0, -100))
    half.rotate(V(), V(0, 0, 1), 135)  # (where x + y is below 0)
    first = Part.makeCylinder(3, 60, V(-30, 0, 0), V(1, 0, 0))
    second = Part.makeCylinder(3, 60, V(0, 30, 0), V(0, -1, 0))
    corner = first.common(half).fuse(second.common(half.mirror(V(), V(1, 1, 0)))).removeSplitter()
    shown("a tube with a sharp corner", "t = tube(along: [[-30, 0, 0], [0, 0, 0], [0, 30, 0]], d: 6, bend: 0)", corner)
    # as a cut, and the names of its faces
    text = "sketch s on xy { r = rect(60, 50) }\nb = extrude(s, 20)\nc = cut(along: %s, d: 5, bend: 8%s)"
    way = [[-40, 5, 9], [5, 5, 9], [5, -40, 9]]
    block = Part.makeBox(60, 50, 20, V(-30, -25, 0))
    shown("a channel", text % (way, ""), block.cut(rod(way, 8, 2.5)))
    shown("what a channel leaves outside: true", text % (way, ", outside: true"), block.common(rod(way, 8, 2.5)))
    up = [[0, 0, 0], [0, 0, 30], [0, 25, 30]]
    more = "t = tube(along: %s, d: 10, bend: 9)\nsketch e on t.end { c = circle(d: 4, center: [0, 30]) }\nh = extrude(e, 6)"
    shown("a sketch on the end of a tube", more % up,
          rod(up, 9, 5).fuse(Part.makeCylinder(2, 6, V(0, 25, 30), V(0, 1, 0))).removeSplitter())  # fmt: skip
    refused("a tube with corners and no bend:", "t = tube(along: %s, d: 6)" % ell, "bend")
    refused("a bend with no room", "t = tube(along: %s, d: 6, bend: 30)" % ell, "stretch")
    follows("a flat tube", "param high: length = 40\nparam d: length = 6\nparam b: length = 9\n"
            "t = tube(along: [[-20, 0, 5], [-20, 0, high], [high - 15, 0, high], [high - 15, 0, 12]], d: d, bend: b)",
            {"high": ("40", "47"), "d": ("6", "7.5"), "b": ("9", "11")})  # fmt: skip
    follows("a tube in space", "param high: length = 10\nparam d: length = 4\nparam b: length = 8\n"
            "t = tube(along: [[0, 0, 0], [30, 0, 0], [30, 25, high], [10, 40, 3 * high]], d: d, bend: b)",
            {"high": ("10", "14"), "d": ("4", "5"), "b": ("8", "6")})  # fmt: skip


def wire(what, text, curve, long, r):
    """A round wire along a curve: its volume is its section times its length, and the curve runs in its middle, `r`
    from its skin. `curve(t)`: a point of it for t from 0 to 1."""
    _doc, made = built({"a.part": part(text)})
    if made.findings:
        say(False, "%s: %s" % (what, "; ".join(f["reason"] for f in made.findings)))
        return close()
    got = solid(made)
    want = math.pi * r * r * long
    skin = [f for f in got.Faces if type(f.Surface).__name__ != "Plane"]
    apart = [Part.Vertex(curve(k / 20.0)).distToShape(Part.makeCompound(skin))[0] for k in range(1, 20)]
    say(abs(got.Volume - want) < 2e-4 * want and got.isValid() and max(abs(a - r) for a in apart) < 1e-3 * r,
        "%s: %.4f mm3 of %.4f, its middle %.5f to %.5f mm inside" % (what, got.Volume, want, min(apart), max(apart)))  # fmt: skip
    close()


def helix(origin, x, z, radius, pitch, turns, left=False):
    """(curve(t), its length)"""
    origin, x, z = V(*origin), V(*x), V(*z)
    y = z.cross(x) * (-1.0 if left else 1.0)

    def curve(t):
        a = 2.0 * math.pi * turns * t
        return origin + x * (radius * math.cos(a)) + y * (radius * math.sin(a)) + z * (pitch * turns * t)

    return curve, turns * math.hypot(2.0 * math.pi * radius, pitch)


def springs():
    at = "about: place(origin: [30, 5, 10], z: [1, 0, 0], x: [0, 0, -1])"
    for what, words, one in (
        ("a spring", "pitch: 5, turns: 2.5", helix((0, 0, 0), (1, 0, 0), (0, 0, 1), 6, 5, 2.5)),
        ("a spring about x", "pitch: 4, turns: 2, about: x", helix((0, 0, 0), (0, 1, 0), (1, 0, 0), 6, 4, 2)),
        ("a spring about y", "pitch: 4, turns: 2.25, about: y", helix((0, 0, 0), (-1, 0, 0), (0, 1, 0), 6, 4, 2.25)),
        ("a left-hand spring", "pitch: 9, turns: 1.4, hand: left", helix((0, 0, 0), (1, 0, 0), (0, 0, 1), 6, 9, 1.4, True)),
        ("a spring at a place", "pitch: 5, turns: 1.3, " + at, helix((30, 5, 10), (0, 0, -1), (1, 0, 0), 6, 5, 1.3)),
        ("a spring at a place that looks back", "pitch: 5, turns: 1.3, about: place(origin: [1, 2, 3], z: [0, 1, 0], x: [1, 0, 0])",
         helix((1, 2, 3), (1, 0, 0), (0, 1, 0), 6, 5, 1.3)),
    ):
        wire(what, "t = tube(along: helix(d: 12, %s), d: 2)" % words, *one, 1.0)
    follows("a spring", "param p: length = 5\nparam at: length = 30\nparam w: length = 2\n"
            "t = tube(along: helix(d: 12, pitch: p, turns: 2, about: place(origin: [at, 0, p], z: [0, 1, 0], x: [1, 0, 0])), d: w)",
            {"p": ("5", "7"), "at": ("30", "33"), "w": ("2", "2.4")})  # fmt: skip
    refused("a spring with closed ends", "t = tube(along: helix(d: 12, pitch: [2.4, 2.4, 7], turns: [1, 3]), d: 2)", "one pitch")


def splined(points, closed=False):
    """(curve(t), its length) of the language's curve, from its definition: a cubic whose stretches are spaced by the
    square root of the distances."""
    from fission180.ai import spline_def, spline_fit

    curve = spline_def.build(spline_fit.through(points, closed=closed), lambda p: V(*p))
    first, last = curve.FirstParameter, curve.LastParameter
    return (lambda t: curve.value(first + (last - first) * t)), curve.length()


def bows():
    for what, points, closed in (
        ("a tube along a flat curve", [[-35, 0, 11], [-19, 0, 44], [17, 0, 53], [28, 0, 11]], False),
        ("a tube along a curve in space", [[-35, 0, 11], [-19, 7, 44], [17, -6, 53], [28, 0, 11]], False),
        ("a flat ring", [[20, 0, 3], [4, 22, 3], [-18, 5, 3], [0, -14, 3], [20, 0, 3]], True),
        ("a ring in space", [[20, 0, 0], [0, 22, 6], [-18, 0, 2], [0, -14, 9], [20, 0, 0]], True),
    ):
        wire(what, "t = tube(along: spline(%s), d: 5)" % points, *splined(points[:-1] if closed else points, closed), 2.5)
    for what, y in (("a tube along a flat curve", "0"), ("a tube along a curve in space", "high / 10")):
        follows(what, "param high: length = 44\nt = tube(along: spline([[-35, 0, 11], [-19, %s, high], [17, 0, 53], "
                "[high - 16, 0, 11]]), d: 5)" % y, {"high": ("44", "51")})  # fmt: skip


def frustum(low, high):
    """The solid between two outlines with as many corners, corner to corner."""
    low, high = [V(*p) for p in low], [V(*p) for p in high]
    n = len(low)
    sides = [[low[i], low[(i + 1) % n], high[(i + 1) % n], high[i]] for i in range(n)]
    solid_ = Part.makeSolid(Part.makeShell([Part.Face(Part.makePolygon(p + p[:1])) for p in [low, high] + sides]))
    return solid_ if solid_.Volume > 0 else solid_.reversed()


def box_at(w, h, x, y, z):
    return [[x - w / 2, y - h / 2, z], [x + w / 2, y - h / 2, z], [x + w / 2, y + h / 2, z], [x - w / 2, y + h / 2, z]]


def round_part(curve, about=(0, 0, 0)):
    """What a curve in xz makes, turned about z, closed by two flat ends."""
    a, b = curve.StartPoint, curve.EndPoint
    edges = [curve.toShape()]
    edges += [Part.makeLine(p, q) for p, q in ((b, V(0, 0, b.z)), (V(0, 0, b.z), V(0, 0, a.z)), (V(0, 0, a.z), a))
              if (p - q).Length > 1e-9]  # fmt: skip
    turned = Part.Face(Part.Wire(Part.sortEdges(edges)[0])).revolve(V(*about), V(0, 0, 1), 360)
    return turned if turned.Volume > 0 else turned.reversed()


def sweeps():
    way = [[0, 15, 0], [0, 15, 30], [30, 15, 30]]
    corner = Part.makeBox(10, 6, 20, V(-5, 12, 0))
    bow = Part.Face(Part.makePolygon([V(-5, 12, 20), V(5, 12, 20), V(5, 18, 20), V(-5, 18, 20), V(-5, 12, 20)]))
    bow = bow.revolve(V(10, 0, 20), V(0, 1, 0), 90)
    wanted = corner.fuse(bow if bow.Volume > 0 else bow.reversed()).fuse(Part.makeBox(20, 6, 10, V(10, 12, 25))).removeSplitter()
    text = "sketch s on xy { r = rect(10, 6, center: [0, 15]) }\nb = sweep(s, along: %s, bend: 10)" % way
    shown("a sweep", text, wanted)
    shown("a sketch on the side of a sweep", text + "\nsketch t on b.side(r.top) { c = circle(d: 2, center: [0, 5]) }\nk = extrude(t, 4)",
          wanted.fuse(Part.makeCylinder(1, 4, V(0, 18, 5), V(0, 1, 0))).removeSplitter())  # fmt: skip
    frame = Part.makeBox(64, 44, 6, V(-32, -22, 0)).cut(Part.makeBox(56, 36, 6, V(-28, -18, 0)))
    shown("a closed frame", "sketch s on yz(0) { r = rect(4, 6, center: [-20, 3]) }\n"
          "b = sweep(s, along: [[0, -20, 3], [30, -20, 3], [30, 20, 3], [-30, 20, 3], [-30, -20, 3], [0, -20, 3]], bend: 0)",
          frame)  # fmt: skip
    shown("a sweep that changes", "sketch a on xy { c = circle(d: 10) }\nsketch e on xy(24) { c = circle(d: 18) }\n"
          "b = sweep(a, along: [[0, 0, 0], [0, 0, 24]], to: e)", Part.makeCone(5, 9, 24), 0.05)  # fmt: skip
    shown("a sweep with a guide", "sketch a on xy { c = circle(d: 10) }\n"
          "b = sweep(a, along: [[0, 0, 0], [0, 0, 24]], guide: [[5, 0, 0], [9, 0, 24]])", Part.makeCone(5, 9, 24), 0.05)  # fmt: skip
    shown("a hollow sweep", "sketch a on xy { r = rect(10, 8) }\nb = sweep(a, along: [[0, 0, 0], [0, 0, 24]], wall: 1, open: both)",
          Part.makeBox(10, 8, 24, V(-5, -4, 0)).cut(Part.makeBox(8, 6, 24, V(-4, -3, 0))))  # fmt: skip
    refused("a sweep that does not start at its sketch",
            "sketch a on xy { r = rect(10, 8) }\nb = sweep(a, along: [[0, 0, 4], [0, 0, 24]])", "start")  # fmt: skip
    # screwed round z: its volume is its area times the way of its middle round the axis
    _doc, made = built({"a.part": part("sketch s on xz { r = rect(8, 2, center: [7, 10]) }\n"
                                       "b = sweep(s, along: helix(pitch: 12, turns: 1.5))")})  # fmt: skip
    if made.findings:
        say(False, "a screwed sketch: %s" % made.findings)
    else:
        got, want = solid(made), 16.0 * 2.0 * math.pi * 7.0 * 1.5
        skin = Part.makeCompound(got.Faces)
        apart = []
        for r, z in ((3, 9), (11, 9), (11, 11), (3, 11), (7, 9)):
            curve, _long = helix((0, 0, z), (1, 0, 0), (0, 0, 1), r, 12, 1.5)
            apart += [Part.Vertex(curve(k / 12.0)).distToShape(skin)[0] for k in range(13)]
        say(abs(got.Volume - want) < 1e-3 * want and max(apart) < 2e-3 and got.isValid(),
            "a screwed sketch: %.3f mm3 of %.3f, %.5f mm off at most" % (got.Volume, want, max(apart)))  # fmt: skip
    close()
    follows("a sweep", "param w: length = 10\nparam high: length = 30\nsketch s on xy { r = rect(w, 6, center: [0, 15]) }\n"
            "b = sweep(s, along: [[0, 15, 0], [0, 15, high], [high, 15, high]], bend: w)",
            {"w": ("10", "12"), "high": ("30", "36")})  # fmt: skip
    follows("a screwed sketch", "param p: length = 12\nsketch s on xz { r = rect(8, 2, center: [7, 10]) }\n"
            "b = sweep(s, along: helix(pitch: p, turns: 1.5))", {"p": ("12", "15")})  # fmt: skip


def lofts():
    two = "sketch a on xy { r = rect(30, 20) }\nsketch b on xy(25) { r = rect(10, 16, center: [3, 1]) }\n"
    wanted = frustum(box_at(30, 20, 0, 0, 0), box_at(10, 16, 3, 1, 25))
    shown("a loft", two + "l = loft([a, b])", wanted)
    shown("a sketch on the end of a loft", two + "l = loft([a, b])\nsketch c on l.end { c = circle(d: 4, center: [3, 1]) }\nk = extrude(c, 5)",
          wanted.fuse(Part.makeCylinder(2, 5, V(3, 1, 25))).removeSplitter())  # fmt: skip
    block = "sketch k on xy(-5) { r = rect(50, 40) }\nblock = extrude(k, 40)\n"
    whole = Part.makeBox(50, 40, 40, V(-25, -20, -5))
    shown("a cut with a loft", block + two + "l = cut(loft: [a, b])", whole.cut(wanted))
    shown("what a loft leaves outside: true", block + two + "l = cut(loft: [a, b], outside: true)", wanted)
    tri = "sketch a on xy { p = polygon([[12, 0], [-6, 10], [-6, -10]]) }\n"
    shown("a loft to a point", tri + "l = loft([a], to: [2, 1, 30])",
          Part.makeSolid(Part.makeShell([Part.Face(Part.makePolygon([V(*p) for p in f + f[:1]])) for f in (
              [[12, 0, 0], [-6, 10, 0], [-6, -10, 0]], [[12, 0, 0], [-6, 10, 0], [2, 1, 30]],
              [[-6, 10, 0], [-6, -10, 0], [2, 1, 30]], [[-6, -10, 0], [12, 0, 0], [2, 1, 30]])])))  # fmt: skip
    rounds = [Part.Wire(Part.makeCircle(r, V(0, 0, z))) for r, z in ((10, 0), (6, 15), (12, 40))]
    shown("a loft through three circles", "sketch a on xy { c = circle(d: 20) }\nsketch b on xy(15) { c = circle(d: 12) }\n"
          "sketch d on xy(40) { c = circle(d: 24) }\nl = loft([a, b, d])", Part.makeLoft(rounds, True, False), 0.5)  # fmt: skip
    from fission180.ai import spline_def, spline_fit

    side = [[25, 0, 0], [33, 0, 40], [18, 0, 90]]
    curve = spline_def.build(spline_fit.through(side), lambda p: V(*p))
    vase = round_part(curve)
    shown("a loft along two guides", "sketch a on xy { c = circle(d: 50) }\nsketch b on xy(90) { c = circle(d: 36) }\n"
          "l = loft([a, b], guides: [%s, %s])" % (side, [[-x, y, z] for x, y, z in side]), vase, 1e-3 * vase.Volume)  # fmt: skip
    follows("a loft", "param h: length = 25\nparam w: length = 10\nsketch a on xy { r = rect(30, 20) }\n"
            "sketch b on xy(h) { r = rect(w, 16) }\nl = loft([a, b])", {"h": ("25", "31"), "w": ("10", "14")})  # fmt: skip
    follows("a loft along a guide", "param h: length = 50\nsketch a on xy { r = rect(30, 20) }\n"
            "sketch b on xy(h) { r = rect(30, 20) }\nl = loft([a, b], guides: [[[15, 0, 0], [22, 0, h / 2], [15, 0, h]]])",
            {"h": ("50", "44")})  # fmt: skip


def shoulders():
    """`leave:` and `arrive:`: no crease where the loft goes on, straight out of the outline where a direction is told."""
    text = ("sketch a on xy { c = circle(d: 40) }\nbody = extrude(a, 30)\nsketch rim on xy(30) { c = circle(d: 40) }\n"
            "sketch top on xy(60) { c = circle(d: 16) }\nl = loft([rim, top], leave: tangent, arrive: [0, 0, 1])")
    _doc, made = built({"a.part": part(text)})
    notes = [f for f in made.findings if f["level"] == "note"]
    say(len(made.findings) == 1 and len(notes) == 1 and "weight" in notes[0]["reason"], "what the file does not say is told: %s" % (
        [f["reason"][:60] for f in made.findings]))  # fmt: skip
    got = solid(made)

    def radius(z):
        line = Part.makeLine(V(0, 0, z), V(100, 0, z))
        return max(v.X for e in got.common(line).Edges for v in e.Vertexes)

    say(abs(radius(30.01) - 20) < 1e-4 and abs(radius(59.99) - 8) < 1e-4 and 10 < radius(45) < 18 and got.isValid(),
        "a shoulder without a crease: %.6f %.4f %.6f" % (radius(30.01), radius(45), radius(59.99)))  # fmt: skip
    close()
    refused("a loft that leaves slanted", "sketch a on xy { c = circle(d: 40) }\nsketch b on xy(30) { c = circle(d: 20) }\n"
            "l = loft([a, b], leave: [1, 0, 1])", "square")  # fmt: skip
    _doc, made = built({"a.part": part("sketch a on xy { c = circle(d: 40) }\nl = loft([a], to: [0, 0, 30], arrive: [0, 0, 1])")})
    got = solid(made)
    say(len(made.findings) == 1 and radius(29.99) > 0.3 and got.isValid(), "a dome: %.3f mm wide just under its top" % radius(29.99))
    close()


def main():
    ran("features", tubes, springs, bows, sweeps, lofts, shoulders)
