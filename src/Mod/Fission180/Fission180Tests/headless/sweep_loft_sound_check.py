# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sweep, Loft and Pipe make a sound solid or say why they cannot (the bug hunt of 2026-12-21,
features-create). Real FreeCAD, no window; run by
Fission180Tests/unit/test_sweep_loft_sound_freecad.py. Prints "sound check BAD <what>" for every
failed check and "sound check done <n>" at the end.

OpenCASCADE built all of these without a word: a tapered or twisted sweep round a sharp corner
(a broken solid of the wrong size), a sweep or pipe round a bend tighter than it is thick
(folded through itself), Parallel along the profile's plane (a leg of nothing), a loft whose
profiles were picked out of order (inside out: a volume below 0) and a closed loft of profiles
in one line. A loft in one plane was a step of volume 0, one along a centerline that stops short
ended with the line instead of at its last profile."""

import math

import FreeCAD as App
import Part

from fission180 import loft, pipe, sweep

V = App.Vector
_count = [0]
FRONT = App.Rotation(V(1, 0, 0), 90)


def _print(ok, what):
    _count[0] += 1
    print("sound check %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _sketch(body, geometry, z=0.0, rotation=None):
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.Placement = App.Placement(V(0, 0, z), rotation or App.Rotation())
    for g in geometry:
        sk.addGeometry(g, False)
    return sk


def _lines(points):
    return [Part.LineSegment(V(*a, 0), V(*b, 0)) for a, b in zip(points, points[1:])]


def _rect(a, b):
    return _lines([(-a, -b), (a, -b), (a, b), (-a, b), (-a, -b)])


def _circle(r, x=0.0):
    return [Part.Circle(V(x, 0, 0), V(0, 0, 1), r)]


def _bend(r):
    """Up 40, a bend of radius r, 40 to the right."""
    c = r * math.cos(math.pi / 4)
    return [
        Part.LineSegment(V(0, 0, 0), V(0, 40 - r, 0)),
        Part.Arc(V(0, 40 - r, 0), V(r - c, 40 - r + c, 0), V(r, 40, 0)),
        Part.LineSegment(V(r, 40, 0), V(40, 40, 0)),
    ]


CORNER = _lines([(0, 0), (0, 40), (30, 40)])


def _case(name, make, volume=None, says=None, tol=1e-4):
    doc = App.newDocument("sound")
    body = doc.addObject("PartDesign::Body", "Body")
    try:
        make(body)
        doc.recompute()
        shape = body.Shape
        if says is not None:
            _print(False, "%s: refused (made %.2f mm^3)" % (name, shape.Volume))
        else:
            ok = shape.isValid() and abs(shape.Volume - volume) < tol * volume
            _print(ok, "%s: valid, %.2f mm^3 (%.2f)" % (name, shape.Volume, volume))
    except (sweep.SweepError, loft.LoftError, pipe.PrimitiveError) as exc:
        _print(says is not None and says in str(exc), "%s: says %s" % (name, exc))
        steps = [o for o in doc.Objects if sweep.is_sweep(o) or loft.is_loft(o) or pipe.is_pipe(o)]
        _print(not steps, "...and nothing is left in the design")
    finally:
        App.closeDocument(doc.Name)


def _sweep(profile, path, **options):
    def make(body):
        section = _sketch(body, profile)
        line = _sketch(body, path, rotation=FRONT)
        body.Document.recompute()
        refs = [(line, "Edge%d" % (i + 1)) for i in range(len(path))]
        sweep.build([(section, "")], refs, [], dict({"operation": "new_body"}, **options))

    return make


def _pipe(size, path):
    def make(body):
        line = _sketch(body, path, rotation=FRONT)
        body.Document.recompute()
        refs = [(line, "Edge%d" % (i + 1)) for i in range(len(path))]
        pipe.build(refs, {"section_size": float(size), "operation": "new_body"})

    return make


def _loft(*profiles, **options):
    def make(body):
        refs = [(_sketch(body, shape, z), "") for z, shape in profiles]
        body.Document.recompute()
        loft.build(refs, [], [], dict({"operation": "new_body"}, **options))

    return make


def _along(line, *profiles):
    def make(body):
        refs = [(_sketch(body, shape, z), "") for z, shape in profiles]
        center = _sketch(body, line, rotation=FRONT)
        body.Document.recompute()
        options = {"operation": "new_body", "guide": "centerline"}
        loft.build(refs, [], [(center, "Edge1")], options)

    return make


def tapered(area, inner, length, degrees):
    """The volume of a sweep whose profile grows evenly along the path."""
    f = 1.0 + length * math.tan(math.radians(degrees)) / inner
    return area * length * (1.0 + f + f * f) / 3.0


def sweeps():
    rect = _rect(3, 2)
    _case("round a corner", _sweep(rect, CORNER), 24.0 * 70)
    for degrees in (2.0, -1.0):
        volume = tapered(24.0, 2.0, 70.0, degrees)
        _case("taper %g round a corner" % degrees, _sweep(rect, CORNER, taper=degrees), volume)
    ring = _circle(3) + _circle(1)
    # (the ring is ruled between a circle and the corner's ellipse: a little off the cone)
    _case(
        "a ring, taper 1 round a corner",
        _sweep(ring, CORNER, taper=1.0),
        tapered(8 * math.pi, 3.0, 70.0, 1.0),
        tol=0.03,
    )
    _case("twist round a corner", _sweep(rect, CORNER, twist=90.0), says="twist cannot go round")
    _case(
        "taper round a corner of a path with arcs",
        _sweep(rect, _bend(10) + _lines([(40, 40), (40, 70)]), taper=1.0),
        says="taper cannot go round",
    )
    _case("a wide bend", _sweep(rect, _bend(10)), 24.0 * (60 + 5 * math.pi), tol=1e-3)
    _case("a tight bend", _sweep(rect, _bend(2)), says="tighter than the profile is wide")
    _case(
        "Parallel along the profile's plane",
        _sweep(rect, CORNER, orientation="parallel"),
        says="along the profile's own plane",
    )
    slope = _lines([(0, 0), (0, 40), (20, 60)])
    _case("Parallel up a slope", _sweep(rect, slope, orientation="parallel"), 24.0 * 60)


def pipes():
    _case("a pipe round a corner", _pipe(6, CORNER), 9 * math.pi * 70)
    _case("a pipe, 3.9 mm round a 2 mm bend", _pipe(3.9, _bend(2)), 1.95**2 * math.pi * (76 + math.pi))
    _case("a pipe, 4 mm round a 2 mm bend", _pipe(4, _bend(2)), 4 * math.pi * (76 + math.pi))
    _case("a pipe, 6 mm round a 2 mm bend", _pipe(6, _bend(2)), says="tighter than the pipe is thick")
    _case("a pipe thicker than a leg", _pipe(70, CORNER), says="tighter than the pipe is thick")


def lofts():
    a, b, c = (0.0, _rect(3, 2)), (20.0, _circle(8)), (40.0, _circle(5))
    _case("profiles out of order", _loft(a, c, b), says="in the order they stand")
    cylinder = 16 * math.pi * 40
    same = [(z, _circle(4)) for z in (0.0, 20.0, 40.0)]
    _case("equal circles in order", _loft(*same), cylinder)
    _case(
        "equal circles out of order",
        _loft(same[0], same[2], same[1]),
        says="in the order they stand",
    )
    flat = (0.0, _circle(4, 30.0))
    _case("two in one plane", _loft((0.0, _circle(4)), flat), says="lie in one plane")
    ends = (0.0, _circle(4)), (30.0, _circle(4))
    _case("along a line", _along(_lines([(0, 0), (0, 30)]), *ends), 16 * math.pi * 30)
    _case("a line running on", _along(_lines([(0, 0), (0, 50)]), *ends), 16 * math.pi * 30)
    _case("a line too short", _along(_lines([(0, 0), (0, 20)]), *ends), says="does not reach")
    round_ = [Part.Arc(V(0, 0, 0), V(15, 15, 0), V(0, 30, 0))]
    _case("a line along the profiles", _along(round_, *ends), says="comes out flat")
    _case("closed, in one line", _loft(a, b, c, closed=True), says="cannot be Closed")


def main():
    for part in (sweeps, pipes, lofts):
        try:
            part()
        except Exception as exc:
            import traceback

            _print(False, "%s: %s %s" % (part.__name__, exc, traceback.format_exc()[-600:]))
    print("sound check done %d" % _count[0], flush=True)
