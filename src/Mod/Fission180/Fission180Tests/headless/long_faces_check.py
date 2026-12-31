# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawings of springs, hoses and bent rods whose surface is one long face or two (long_faces.py, drawing_light.py), in
real FreeCAD without a window: run by Fission180Tests/unit/test_drawing_threads_freecad.py. Prints "long ok|BAD <what>",
last "long done <n> checks, <m> bad". Work is counted, not timed: how much of a face one line search looks at."""

import math
import os

import FreeCAD as App
import Part

from fission180 import drawing, drawing_light, long_faces

from . import drawing_threads_check as threads

V = App.Vector
_count, _bad = [0], [0]


def _print(ok, what):
    _count[0] += 1
    _bad[0] += not ok
    print("long %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _tube(wire, thick):
    edge = wire.Edges[0]
    first = edge.FirstParameter
    ring = Part.Wire(Part.makeCircle(thick, edge.valueAt(first), edge.tangentAt(first)))
    return wire.makePipeShell([ring], True, True)


def spring(turns=7):
    """A spring that is one tube: 8 mm across, 1.5 mm a turn, of a wire of 0.8."""
    return _tube(Part.Wire(Part.makeHelix(1.5, 1.5 * turns, 4)), 0.4)


def hose(points):
    line = Part.BSplineCurve()
    line.interpolate([V(*p) for p in points])
    return _tube(Part.Wire(line.toShape()), 0.4)


def rod():
    """The spring as another program's file has it: two halves along the wire, each stretch a spline of its own."""
    solid = spring()
    tube = next(f for f in solid.Faces if type(f.Surface).__name__ == "BSplineSurface")
    a, b, low, high = tube.ParameterRange
    faces = []
    for one, other in ((a, (a + b) / 2), ((a + b) / 2, b)):
        half = tube.Surface.copy()
        half.segment(one, other, low, high)
        for number in range(2, half.NbVKnots):
            half.increaseVMultiplicity(number, half.VDegree)
        faces.append(half.toShape())
    for end in (0, 1):
        rims = [f.Surface.vIso(f.ParameterRange[2 + end]).toShape() for f in faces[:2]]
        faces.append(Part.Face(Part.Wire(rims)))
    sewn = Part.makeShell(faces)
    sewn.sewShape()
    out = Part.Solid(sewn.Shells[0])
    if out.Volume < 0:
        out.reverse()
    return out


def _long(shape):
    return [f for f in shape.Faces if type(f.Surface).__name__ == "BSplineSurface"]


def check_solid():
    """The light solid: the same one, a face for each stretch, and cut right."""
    for name, shape, halves in (("spring", spring(), 1), ("rod", rod(), 2)):
        stretches = _long(shape)[0].Surface.NbVKnots - 1
        light = long_faces.light(shape)
        _print(shape.isValid() and light is not shape and light.isValid() and len(light.Solids) == 1, "%s: a light solid" % name)
        _print(stretches >= long_faces.SPANS and len(_long(light)) == halves * stretches,
               "%s: a face for each of its %d stretches: %d" % (name, stretches, len(_long(light))))  # fmt: skip
        _print(abs(light.Volume - shape.Volume) < 1e-4 * shape.Volume and abs(light.Area - shape.Area) < 1e-5 * shape.Area,
               "%s: the same volume and surface: %.4f, %.4f" % (name, light.Volume, shape.Volume))  # fmt: skip
        for way in (V(0, 0, 1), V(1, 2, 3), V(1, 0, 0)):
            block = Part.makeBox(40, 40, 40, V(0.2, -20, -20))
            block.Placement = App.Placement(shape.BoundBox.Center, App.Rotation(V(1, 0, 0), way))
            a, b = light.cut(block), shape.cut(block)
            _print(a.isValid() and b.Volume > 1 and abs(a.Volume - b.Volume) < 5e-3 * b.Volume,
                   "%s: cut across %s: %.3f and %.3f mm3" % (name, tuple(way), a.Volume, b.Volume))  # fmt: skip


def check_plain():
    """What is quick as it is stays as it is."""
    wave = [(k, 3 * math.sin(k * 0.7), 0) for k in range(24)]
    _print(long_faces.is_long(hose(wave)), "a hose in waves is long")
    straight = hose([(k * 2, 0.2 * math.sin(k * 0.2), 0) for k in range(24)])
    _print(long_faces.light(straight) is straight and not drawing_light.is_heavy(straight), "one that lies nearly straight is not")
    box = Part.makeBox(1, 2, 3)
    _print(long_faces.light(box) is box, "nor is a box")
    axes = long_faces.coils(spring())
    _print(len(axes) == 1 and abs(axes[0].z) > 1 - 1e-6, "the spring's axis: %s" % [tuple(a) for a in axes])
    _print(not long_faces.coils(hose(wave)) and not long_faces.coils(rod()), "a hose has none, nor has a tube in two halves")


def check_views():
    """What a drawing shows of them, and what it draws it from. (The lines of the faces in one piece are no measure: in
    the views from the side FreeCAD draws turns through one another there, and leaves out bits of others.)"""
    doc = App.newDocument("Long")
    parts = []
    for name, shape in (("Spring", spring()), ("Rod", rod())):
        parts.append(threads._body(doc, shape, name)[0])
    doc.recompute()
    page = drawing.create_drawing(doc, parts, sheet="A3")
    views = [drawing.add_base_view(page, [part], 60 + 60 * n, 150, "Front", scale=1.0, tangent="Off") for n, part in enumerate(parts)]
    both = drawing.add_base_view(page, parts, 200, 150, "Right", scale=1.0)
    top = drawing.add_projected(views[0], "Top", 60, 220)
    doc.recompute()
    drawing.refresh(page)
    copies = {drawing_light.part_of(o).Name: o for o in doc.Objects if drawing_light.is_copy(o)}
    _print(sorted(copies) == sorted(p.Name for p in parts), "one copy for each part: %s" % sorted(copies))
    copies = [copies.get(p.Name) for p in parts]
    _print([list(v.Source) for v in views] == [[c] for c in copies] and list(both.Source) == copies, "views from the side draw the copies")
    _print(drawing._view_sources(both) == parts and drawing._view_sources(top) == parts[:1], "what they show is the parts themselves")
    _print(list(top.Source) == parts[:1], "along its axis the spring is drawn as it is: %s" % [s.Name for s in top.Source])
    tilt = (V(top.Direction).normalize() - V(0, 0, 1)).Length
    _print(1e-7 < tilt < 1e-5, "... from a hair beside it: %g" % tilt)

    # seven turns: each its two outlines and the round ends, what lies behind the turn before it left out
    found = []
    for view in views:
        found.append((threads._lines(view), sum(e.Length for e in view.getVisibleEdges(True))))
        _print(abs(found[-1][1] - 185.6) < 1.5, "%s: %.2f mm of lines" % (view.Source[0].Label, found[-1][1]))
    # (0.2: TechDraw takes a bend for a part of a circle that is up to 0.18 mm beside it)
    away, n = threads._far(found[0][0], found[1][0], 0.2)
    _print(n > 200 and away <= 0.02 * n, "both show the same: %d of %d points of the one are not in the other" % (away, n))

    drawing.set_base_orientation(views[0], "Top")
    _print(list(views[0].Source) == parts[:1], "the view turned to its axis: drawn as it is")
    drawing.set_base_orientation(views[0], "Front")
    _print(list(views[0].Source) == copies[:1], "... and turned back: the copy")
    App.closeDocument(doc.Name)


CASES = {"solid": check_solid, "plain": check_plain, "views": check_views}


def main(names=None):
    for name in names or os.environ.get("LONG_CASES", "").split() or CASES:
        print("\nlong start %s" % name, flush=True)
        try:
            CASES[name]()
        except Exception:
            import traceback

            _print(False, "%s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
    print("\nlong done %d checks, %d bad" % (_count[0], _bad[0]), flush=True)
