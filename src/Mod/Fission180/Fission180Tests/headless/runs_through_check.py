# SPDX-License-Identifier: LGPL-2.1-or-later
"""Thicken and Offset results that OpenCASCADE calls valid and that are wrong: walls that run through each other
(runs_through.py), corners beside their place, a rounded solid that has lost its walls. Run by
Fission180Tests/unit/test_runs_through_freecad.py. Each check prints "runs through OK|BAD <what>", the last line
"runs through done <n> checks, <m> bad"."""

import contextlib
import math

import FreeCAD as App
import Part

V = App.Vector
CHECKS = []


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("\nruns through %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _refused(make):
    """The words it is refused with, or ""."""
    from fission180.surface_core import SurfaceError

    try:
        make()
    except SurfaceError as exc:
        return str(exc)
    return ""


@contextlib.contextmanager
def replaced(module, name, value):
    real = getattr(module, name)
    setattr(module, name, value)
    try:
        yield real
    finally:
        setattr(module, name, real)


def hook():
    """Three sides, 10 high: two that come as near as 4 mm to each other at their free ends, and the one between."""
    return Part.makePolygon([V(0, 0, 0), V(40, 0, 0), V(40, 30, 0), V(0, 4, 0)]).extrude(V(0, 0, 10))


def inwards(shell):
    """1 or -1: the thickness that goes between the sides."""
    side = max(shell.Faces, key=lambda f: -f.CenterOfMass.y)
    return 1.0 if side.normalAt(0, 0).y > 0 else -1.0


def coil(gap):
    """A free-form band, 8 high, whose ends pass each other `gap` mm apart."""
    line = Part.BSplineCurve()
    line.interpolate([V(20, 0, 0), V(0, 20, 0), V(-20, 0, 0), V(0, -20, 0), V(20 + gap, 0, 0), V(18, 14 + gap, 0)])
    return Part.Shell(line.toShape().extrude(V(0, 0, 8)).Faces)


def places():
    """runs_through.place on solids whose answer is known."""
    from fission180 import runs_through

    shell = hook()
    way = inwards(shell)
    for thick, crossed in ((1.5, False), (2.17, False), (2.2, True), (3.0, True)):
        solid = shell.makeOffsetShape(way * thick, 1e-6, fill=True, join=2)
        solid = solid.Solids[0] if solid.Solids else Part.Solid(solid.Shells[0])
        at = runs_through.place(solid, thick)
        _print(solid.isValid() and bool(at) == crossed, "%g mm into 4 mm: valid by its word, looked at: %s" % (thick, at))
        if at:
            _print(-1 < at[0] < 12 and 0 < at[1] < 8, "and it is where the walls meet")
    # not through itself: faces that touch, lie in one plane or are close beside each other
    touching = Part.makeBox(10, 10, 10).fuse(Part.makeBox(10, 10, 10, V(10, 10, 0)))
    both = Part.makeBox(20, 10, 10).fuse(Part.makeBox(5, 10, 5, V(0, 0, 10)))
    tubes = Part.makeCylinder(10, 20).cut(Part.makeCylinder(9.9, 20)).fuse(Part.makeBox(5, 1, 20, V(9.95, 0, 0)))
    for name, shape in (("two boxes along an edge", touching), ("faces in one plane", both), ("a thin tube", tubes)):
        found = [runs_through.place(solid, 0.1) for solid in shape.Solids]
        _print(found and not any(found), "%s: %s" % (name, found))
    turned = shell.makeOffsetShape(way * 3.0, 1e-6, fill=True, join=2)
    turned = turned.Solids[0] if turned.Solids else Part.Solid(turned.Shells[0])
    turned.reverse()
    _print(runs_through.place(turned, 3.0), "a solid with its faces inwards is looked at as well")


def thickened():
    from fission180 import runs_through, surface_geom

    shell = hook()
    way = inwards(shell)
    for kind in ("sharp", "rounded"):
        made = surface_geom.thicken(shell.Faces, way * 1.8, "one_side", kind)
        _print(len(made.Solids) == 1, "%s, 1.8 mm into 4 mm: made" % kind)
        why = _refused(lambda: surface_geom.thicken(shell.Faces, way * 3.0, "one_side", kind))
        _print("run through each other" in why and "3 mm" in why, "%s, 3 mm: %s" % (kind, why))
    why = _refused(lambda: surface_geom.thicken(shell.Faces, 5.0, "symmetric"))
    _print("run through each other" in why, "symmetric, 2.5 mm each way: %s" % why)
    made = surface_geom.thicken(shell.Faces, -way * 3.0)
    _print(len(made.Solids) == 1, "3 mm the other way: made")
    band = coil(3.0)
    looked = [bool(_refused(lambda: surface_geom.thicken(band.Faces, t))) for t in (2.0, -2.0, 4.0, -4.0)]
    _print(looked[:2] == [False, False] and any(looked[2:]), "a free-form band 3 mm from itself: refused %s" % looked)
    doubts = []
    made = surface_geom.thicken(shell.Faces, way * 3.0, doubts=doubts)
    _print(len(made.Solids) == 1 and len(doubts) == 1, "for a step from before: made, with the words %s" % doubts)
    asked = []
    with replaced(runs_through, "place", lambda *args: asked.append(args)):
        surface_geom.thicken(Part.makeCylinder(10, 5).Faces[:1], -2.0)
        surface_geom.thicken(Part.makePlane(10, 10).Faces, 2.0)
        _print(not asked, "one flat or round face is not looked at")
        surface_geom.thicken(shell.Faces, 1.0)
        _print(len(asked) == 1, "faces side by side are, once")


def _ends_apart(shape):
    """How far the ends of the edges are from their corners, at most."""
    most = 0.0
    for edge in shape.Edges:
        for t, vertex in zip((edge.FirstParameter, edge.LastParameter), (edge.firstVertex(), edge.lastVertex())):
            most = max(most, (edge.Curve.value(t) - vertex.Point).Length)
    return most


def _hexagon():
    turn, corners = App.Rotation(V(0, 0, 1), 60), [V(12, 0, 0)]
    for _ in range(5):
        corners.append(turn.multVec(corners[-1]))
    return Part.Face(Part.makePolygon(corners + corners[:1])).extrude(V(0, 0, 10)).Solids[0]


def offset_corners():
    """The top and a side of a hexagon, offset together: their corners at the rim."""
    from fission180 import kernel_offset, surface_geom, thick_rim

    solid = _hexagon()
    top = max(solid.Faces, key=lambda f: f.CenterOfMass.z)
    side = max(solid.Faces, key=lambda f: f.CenterOfMass.y)
    piece = surface_geom.shells_or_faces(surface_geom.sew([top, side]))[0]
    for d in (3.0, -3.0):
        theirs = kernel_offset.sharp(piece, d)
        _print(thick_rim.loose(theirs, piece) > 0.5, "%g mm, by FreeCAD: a corner %.3f mm loose" % (d, thick_rim.loose(theirs, piece)))
        made = surface_geom.offset_faces([top, side], d)
        apart = _ends_apart(made)
        _print(not thick_rim.loose(made) and apart < 1e-5, "%g mm: each corner where its edges end (%.2g)" % (d, apart))
        _print(len(made.Faces) == 2 and len(made.Shells) == 1 and made.isValid(), "and the two hang together")
        # the moved top: the hexagon as far as the moved side, its other edges where they were
        straight = 12.0 * 3**0.5 / 2.0
        want = _top_area(straight + d) + 0.0
        got = max(made.Faces, key=lambda f: f.CenterOfMass.z).Area
        _print(abs(got - want) < 1e-6, "the top is as big as it has to be: %.4f, %.4f" % (got, want))
    with replaced(thick_rim, "opened", lambda *args: 1 / 0):
        why = _refused(lambda: surface_geom.offset_faces([top, side], 3.0))
        _print("beside its place" in why, "where that cannot be: %s" % why)
        _print(not _refused(lambda: surface_geom.offset_faces([top, side], 0.01)), "but not for a hundredth of a mm")
    doubts = []
    made = surface_geom.offset_faces([top, side], 3.0, "sharp", doubts)
    _print(thick_rim.loose(made) and len(doubts) == 1, "a step from before is made as it was, with the words %s" % doubts)
    straight = Part.makeBox(10, 10, 10).Faces
    with replaced(thick_rim, "opened", lambda *args: 1 / 0):
        _print(not _refused(lambda: surface_geom.offset_faces(straight[:3], 2.0)), "a box: nothing to do")


def _top_area(far):
    """The part of the hexagon's six half planes with the one side `far` mm from the middle."""
    slab = 12.0 * 3**0.5 / 2.0
    corner = lambda y: 24.0 - 2.0 * abs(y) / 3**0.5  # (its width at y)
    if far <= slab:
        return 6 * 12.0 * slab / 2.0 - (corner(far) + 12.0) * (slab - far) / 2.0
    return 6 * 12.0 * slab / 2.0 + (corner(far) + 12.0) * (far - slab) / 2.0


def rounded():
    """What OpenCASCADE's booleans leave of a rounded solid."""
    from fission180 import surface_geom, thick_rim

    box = Part.makeBox(30, 20, 10)
    faces = [f for f in box.Faces if f.normalAt(0, 0).dot(V(1, 1, 1)) > 0]
    walls = 2.0 * (30 * 20 + 30 * 10 + 20 * 10)
    want = walls + math.pi * (30 + 20 + 10) + 4.0 / 3.0 * math.pi  # (quarter bars and an eighth of a ball, 2 mm)
    ways, real = [], surface_geom._ROUNDED

    def made(value, how, before=False):
        """(the solid, the numbers of the ways that were tried); a way in `how` that is None is OpenCASCADE's own."""
        del ways[:]

        def watched(number, way):
            return lambda *args: ways.append(number) or way(*args)

        tried = tuple(watched(n, own if way is None else way) for n, (own, way) in enumerate(zip(real, how)))
        with replaced(surface_geom, "_ROUNDED", tried):
            return surface_geom.thicken(faces, value, "one_side", "rounded", True, [] if before else None).Solids[0]

    own = [None] * len(real)
    for number in range(len(real)):
        nothing = lambda *args: Part.makeBox(1, 1, 1, V(30, 5, 5))  # (a sliver of it: valid)
        solid = made(2.0, [nothing] * number + own[number:])
        right = abs(solid.Volume - want) < 1e-6 and solid.isValid()
        _print(right and ways == list(range(number + 1)), "way %d: %.4f, %.4f, tried %s" % (number, solid.Volume, want, ways))
    why = _refused(lambda: made(2.0, [nothing] * len(real)))
    _print("could not be rounded" in why, "none of them: %s" % why)
    half = lambda sharp, parts: sharp.common(Part.makeBox(100, 100, 100, V(-50, -50, 6)))
    _print(made(2.0, [half] + own[1:]).Volume > want - 1e-6 and len(ways) == 2, "half of a wall gone: seen")
    hole = lambda sharp, parts: real[0](sharp, parts).cut(Part.makeBox(4, 6, 9, V(29, 7, 0.5)))
    _print(made(2.0, [hole] + own[1:]).Volume > want - 1e-6 and len(ways) == 2, "a piece of one wall gone: seen")
    _print(made(2.0, [lambda sharp, parts: sharp] + own[1:]).Volume < want + 1e-6, "nothing rounded: seen")
    solid = made(-2.0, own)
    inside = 30 * 20 * 10 - 28 * 18 * 8
    _print(abs(solid.Volume - inside) < 1e-6 and not ways, "inwards no corner has an outside: as sharp (%.4f), no boolean" % solid.Volume)
    solid = made(2.0, own, True)
    _print(abs(solid.Volume - want) < 1e-6 and ways == [0], "a step from before: the first way alone")
    doubts = []
    with replaced(surface_geom, "_ROUNDED", (nothing,)):
        surface_geom.thicken(faces, 2.0, "one_side", "rounded", True, doubts)
    _print(len(doubts) == 1 and "could not be rounded" in doubts[0], "and what is wrong with it goes into its words: %s" % doubts)

    shell = hook()
    way = inwards(shell)
    right = surface_geom.thicken(shell.Faces, -way * 2.0, "one_side", "rounded").Solids[0]
    wide = right.copy()
    wide.fixTolerance(1.5, Part.Vertex)
    with replaced(surface_geom, "_round_corners", lambda *args: wide):
        made = surface_geom.thicken(shell.Faces, -way * 2.0, "one_side", "rounded")
        off = thick_rim.loose(made)
        _print(not off and abs(made.Volume - right.Volume) < 1e-9, "corners that are only said to be loose: tightened (%g)" % off)
    beside = surface_geom.kernel_offset.sharp(_piece_of_hexagon(), 3.0)
    _print(thick_rim.loose(surface_geom._tightened(shell, beside)[0]) > 0.5, "corners that are: left as they are")


def _piece_of_hexagon():
    from fission180 import surface_geom

    solid = _hexagon()
    faces = [max(solid.Faces, key=lambda f: f.CenterOfMass.z), max(solid.Faces, key=lambda f: f.CenterOfMass.y)]
    return surface_geom.shells_or_faces(surface_geom.sew(faces))[0]


def steps():
    """The steps: new, from a design from before, edited."""
    from fission180 import bodies, surface

    doc = App.newDocument("RunsThrough")
    try:
        source = doc.addObject("Part::Feature", "Hook")
        source.Shape = hook()
        way = inwards(source.Shape)
        picks = {"refs": [(source, "Face%d" % n) for n in (1, 2, 3)]}

        def build(value, step=None, kind="sharp"):
            options = {"thickness": way * value, "thicken_type": kind, "operation": "new_body"}
            made = surface.build("thicken", picks, options, step)
            doc.recompute()
            return made

        def said(step):
            return getattr(step, surface.WARNING, "")

        def before(step, thick):
            """The step as an earlier version would have left it."""
            bodies.save_meta(step, surface.META, dict(bodies.load_meta(step, surface.META), looked_at=None))
            step.Distance = way * thick
            doc.recompute()

        step = build(1.8)
        _print(step.isValid() and not said(step), "a new step: %s" % step.State)
        build(3.0, step)
        _print(not step.isValid() and "run through each other" in step.getStatusString(), "changed to 3 mm: refused, %s" % step.getStatusString())
        before(step, 3.0)
        _print(step.isValid() and "run through each other" in said(step) and "press OK" in said(step), "from before: %s, %s" % (step.State, said(step)))
        volume = step.Shape.Volume
        build(3.0, step)
        _print(step.isValid() and "until you change it" in said(step), "closed with OK as it was: %s, %s" % (step.State, said(step)))
        _print(abs(step.Shape.Volume - volume) < 1e-6, "and it is as it was")
        build(2.9, step)
        _print(not step.isValid(), "changed: refused")
        build(1.5, step)
        _print(step.isValid() and not said(step), "changed to one that fits: no note (%s)" % said(step))
        before(step, 1.5)
        _print(step.isValid() and not said(step), "from before, and right: no note")

        block = doc.addObject("Part::Feature", "Hexagon")
        block.Shape = _hexagon()
        faces = sorted(range(8), key=lambda n: (block.Shape.Faces[n].CenterOfMass.z, block.Shape.Faces[n].CenterOfMass.y))
        side = max(range(8), key=lambda n: block.Shape.Faces[n].CenterOfMass.y)
        picks = {"refs": [(block, "Face%d" % (faces[-1] + 1)), (block, "Face%d" % (side + 1))]}
        options = {"distance": 3.0, "offset_type": "sharp"}
        step = surface.build("offset", picks, options)
        doc.recompute()
        right = _ends_apart(step.Shape)
        _print(step.isValid() and right < 1e-5 and not said(step), "Offset, new: %.2g" % right)
        before(step, way * 3.0)
        _print(step.isValid() and _ends_apart(step.Shape) > 0.5 and "beside its place" in said(step), "from before: as it was, %s" % said(step))
        surface.build("offset", picks, options, step)
        doc.recompute()
        _print(step.isValid() and _ends_apart(step.Shape) < 1e-5 and not said(step), "closed with OK as it was: made anew")
    finally:
        App.closeDocument(doc.Name)


def main():
    for check in (places, thickened, offset_corners, rounded, steps):
        try:
            check()
        except Exception as exc:
            import traceback

            _print(False, "%s: %r %s" % (check.__name__, exc, traceback.format_exc().splitlines()[-3:]))
    print("\nruns through done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
