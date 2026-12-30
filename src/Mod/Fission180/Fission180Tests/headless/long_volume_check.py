# SPDX-License-Identifier: LGPL-2.1-or-later
"""The volume and mass of springs, hoses and bent rods, in real FreeCAD without a window (run by
Fission180Tests/unit/test_exact_volume_freecad.py). Prints "long volume OK|BAD <what>" and "long volume done <n>".

FreeCAD looks at a fixed number of places on a face, however long it is: the volume it gives for a hose that is one
face can be off by half, and mass_exact threw its own number away when that was more than 10 % from FreeCAD's. What is
right is known from outside: a round tube holds the area across times the length of its middle line (Pappus), as long
as it bends less than it is thick; and a tube whose section turns over at once where the bend changes sides, which is
no such tube, is summed here in stretches so fine that halving them changes nothing."""

import math

import FreeCAD as App
import numpy as np
import Part

V = App.Vector
DONE = [0]


def check(what, good, note=""):
    DONE[0] += 1
    print("long volume %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note else ""), flush=True)


def tube(wire, thick, frenet):
    edge = wire.Edges[0]
    first = edge.FirstParameter
    ring = Part.Wire(Part.makeCircle(thick, edge.valueAt(first), edge.tangentAt(first)))
    made = wire.makePipeShell([ring], not wire.isClosed(), frenet)
    solid = made.Solids[0] if made.Solids else Part.Solid(made.Shells[0])
    return solid if len(solid.Faces) == (1 if wire.isClosed() else 3) else None


def line(points, closed=False):
    curve = Part.BSplineCurve()
    if closed:
        curve.interpolate([V(*p) for p in points], PeriodicFlag=True)
    else:
        curve.interpolate([V(*p) for p in points])
    return Part.Wire(curve.toShape())


def wave(many=24, turn=0.7, rise=None, step=1.0):
    return [(k * step, 3 * math.sin(k * turn), 0 if rise is None else 2 * math.cos(k * rise)) for k in range(many)]


def ring(inner=2.0, times=5, many=40):
    out = []
    for k in range(many):
        t = 2 * math.pi * k / many
        far = 10 + inner * math.cos(times * t)
        out.append((far * math.cos(t), far * math.sin(t), inner * math.sin(times * t)))
    return out


def summed(solid, fine):
    """The volume from outside the program's own ways: each long face's surface looked at by its own value() and slopes,
    each stretch along it in `fine` pieces and the way round in 4, at eight places in each. (The ends are flat discs.)"""
    places, weights = np.polynomial.legendre.leggauss(8)

    def spread(knots, low, high, fine):
        knots = [k for k in knots if low <= k <= high]
        ends = np.unique(np.concatenate([np.linspace(a, b, fine + 1) for a, b in zip(knots, knots[1:])]))
        half = np.diff(ends) / 2
        return ((ends[:-1] + half)[:, None] + half[:, None] * places).ravel(), (half[:, None] * weights).ravel()

    total, middle = 0.0, solid.BoundBox.Center
    for face in solid.Faces:
        surface, sign = face.Surface, -1.0 if face.Orientation == "Reversed" else 1.0
        if type(surface).__name__ == "Plane":
            total += (face.CenterOfMass - middle).dot(face.normalAt(0, 0)) * face.Area / 3
            continue
        u0, u1, v0, v1 = face.ParameterRange
        (us, wu), (vs, wv) = spread(surface.getUKnots(), u0, u1, 4), spread(surface.getVKnots(), v0, v1, fine)
        for v, b in zip(vs.tolist(), wv.tolist()):
            for u, a in zip(us.tolist(), wu.tolist()):
                p, along = surface.value(u, v), surface.getDN(u, v, 1, 0).cross(surface.getDN(u, v, 0, 1))
                total += sign * a * b * (p - middle).dot(along) / 3
    return total


def _tubes():
    """Springs and hoses, open and closed, thick and thin: what a person sees is what Pappus says."""
    from fission180 import boolean_guard, mass_exact

    lines = {
        "a spring of 5 turns": Part.Wire(Part.makeHelix(2, 10, 4)),
        "a spring of 20 turns": Part.Wire(Part.makeHelix(2, 40, 4)),
        "a flat hose in waves": line(wave()),
        "a hose in waves both ways": line(wave(rise=0.45)),
        "a long hose": line(wave(40, 0.6, 0.45, 1.5)),
        "a closed hose": line(ring(), True),
        "a closed hose in tight waves": line(ring(1.5, 9, 90), True),
    }
    worst = 0.0
    for name, wire in lines.items():
        for thick in (0.6, 0.3, 0.1, 0.03):
            solid = tube(wire, thick, name.startswith("a spring"))
            what = "%s, %d times as long as thick" % (name, wire.Length / (2 * thick))
            if solid is None:
                check("%s is made" % what, False)
                continue
            volume = math.pi * thick**2 * wire.Length
            area = 2 * math.pi * thick * wire.Length + (0 if wire.isClosed() else 2 * math.pi * thick**2)
            worst = max(worst, abs(abs(solid.Volume) / volume - 1))
            got = mass_exact.solid_properties(solid)
            check("%s: its volume" % what, abs(got["volume"] / volume - 1) < 1e-4, got["volume"] / volume)
            check("%s: its area" % what, abs(got["area"] / area - 1) < 2e-3, got["area"] / area)
            check("%s: a boolean is judged by it" % what, abs(boolean_guard._volume(solid) / volume - 1) < 0.01)
    print("long volume: FreeCAD's own was up to %.1f %% off" % (100 * worst))


def _turned_over():
    """A section that turns over where the bend changes sides (the Frenet frame): FreeCAD's number is 12 % off and more."""
    from fission180 import boolean_guard, mass_exact

    for name, points in {
        "waves of 23 mm": wave(),
        "waves of 60 mm": wave(41, 0.7, None, 1.5),
        "waves in 28 steps": wave(28, 0.53, None, 1.1),
        "long waves both ways": wave(80, 0.7, 0.45, 2.0),
    }.items():
        for thick in (0.4, 0.1):
            solid = tube(line(points), thick, True)
            what = "%s, %.1f thick, turned over" % (name, 2 * thick)
            if solid is None:
                check("%s is made" % what, False)
                continue
            rough, want = summed(solid, 12), summed(solid, 24)
            check("%s: summed finely enough" % what, abs(rough / want - 1) < 1e-4, rough / want)
            want = abs(want)
            got = mass_exact.solid_properties(solid)
            check("%s: its volume (FreeCAD's: %.3f of it)" % (what, solid.Volume / want), abs(got["volume"] / want - 1) < 2e-4, got["volume"] / want)
            check("%s: a boolean is judged by it" % what, abs(boolean_guard._volume(solid) / want - 1) < 0.01)
            faces = sum(map(mass_exact.area, solid.Faces))
            check("%s: its faces, one by one (FreeCAD's: %.3f)" % (what, solid.Area / faces), abs(faces / got["area"] - 1) < 1e-6, faces / got["area"])
            check("%s: inside out it is below 0" % what, abs(mass_exact.signed(solid.reversed()) / want + 1) < 2e-4)


def _in_halves():
    """Cut in two, a long face is not all of its surface any more: the halves add up to the whole."""
    from fission180 import mass_exact

    for name, points, frenet in (("a flat hose", wave(), False), ("a hose", wave(rise=0.45), False),
                                 ("a hose turned over", wave(), True)):  # fmt: skip
        solid = tube(line(points), 0.4, frenet)
        half = Part.makeBox(500, 500, 500, V(solid.BoundBox.Center.x, -250, -250))
        parts = solid.cut(half), solid.common(half)
        want = abs(summed(solid, 12))
        got = sum(map(mass_exact.volume, parts))
        check("%s in two (%d and %d faces)" % (name, *(len(p.Faces) for p in parts)), all(p.Solids for p in parts) and abs(got / want - 1) < 1e-3, got / want)


def _asked_again():
    """Each boolean asks for the volumes of what goes in: read once, also a hose that cannot be read (its cap is gone)."""
    from fission180 import face_facts, mass_exact, volume_exact

    solid = tube(line(wave(31, 0.7, 0.3, 1.5)), 0.4, False)
    no_cap = Part.Solid(Part.Shell(sorted(solid.Faces, key=lambda f: -f.Area)[:-1]))
    asked, real = [], volume_exact.measure
    volume_exact.measure = lambda *a, **k: (asked.append(1), real(*a, **k))[1]
    try:
        for what, shape in (("a hose", solid), ("a hose inside out", solid.reversed()), ("a hose without a cap", no_cap)):
            face_facts.forget()
            del asked[:]
            first = mass_exact.signed(shape)
            moved = Part.Shape(shape)
            moved.Placement = App.Placement(V(5, 6, 7), App.Rotation(V(0, 0, 1), 30)).multiply(moved.Placement)
            again = mass_exact.signed(Part.Shape(shape).Solids[0]), mass_exact.signed(moved.Solids[0])
            check("%s is read once" % what, len(asked) == 1 and set(again) == {first}, (len(asked), first, again))
        check("what cannot be read has FreeCAD's number", mass_exact.signed(no_cap) == no_cap.Volume, no_cap.Volume)
    finally:
        volume_exact.measure = real


def _weights():
    """What shows a weight or uses one: the same, and right."""
    from fission180 import material, properties_ui, simulation
    from fission180.ai import geometry_facts

    solid = tube(line(wave(41, 0.7, None, 1.5)), 0.4, True)
    want = abs(summed(solid, 12))
    doc = App.newDocument("Hose")
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = solid
    body.BaseFeature = base
    doc.recompute()
    material.assign(body, "steel")
    study = simulation.create_study(doc, "static_stress", None, [body])
    kilos = want * material.effective(body)[1]
    (row,) = properties_ui.measure(body)
    given = float(simulation.study_material(study, body)[1]["density"]) * 1e-9
    shapes = {}
    pull = simulation.simulation_balance._gravity(study, {"g": 1000.0, "direction": [0, 0, -1]}, shapes)
    found = {
        "the material's": material.mass(body) / kilos,
        "Properties, the volume": row["volume"] / want,
        "Properties, the mass": row["mass"] / kilos,
        "the AI's volume": geometry_facts.volume(body.Shape) / want,
        "a point mass": simulation.extras.bodies_mass(study, [body])[0] / (want * given),
        "gravity": -pull["force"][2] / (want * given),
    }
    for name, share in found.items():
        check("weights: %s" % name, abs(share - 1) < 2e-4, share)
    middle = row["center"]
    check("weights: one middle", math.dist(middle, simulation.extras.bodies_mass(study, [body])[1]) < 1e-6, middle)
    App.closeDocument(doc.Name)


def _by_coil():
    """The springs of the Coil command and of a Code step: one face a turn, nothing long. FreeCAD's own number was right."""
    from fission180 import code_run, coil, mass_exact

    for turns in (3, 30):
        wound = code_run.run_here("make(circle(2).sweep(helix(20, 5, %d)))" % (5 * turns)).shape
        want = math.pi * turns * math.hypot(20 * math.pi, 5)
        check("code, %d turns: FreeCAD's own" % turns, abs(wound.Volume / want - 1) < 1e-3, wound.Volume / want)
        check("code, %d turns" % turns, abs(mass_exact.volume(wound) / want - 1) < 1e-6)
    doc = App.newDocument("Coils")
    body = doc.addObject("PartDesign::Body", "Body")
    doc.recompute()
    plane = next(o for o in body.Origin.OriginFeatures if o.Role == "XY_Plane")
    worst = 0.0
    for section in coil.SECTIONS:
        for more in ({}, {"angle": 10.0}, {"type": "spiral", "pitch": 4.0, "revolutions": 4.0}, {"diameter": 60.0, "revolutions": 12.5, "height": 50.0}):
            options = coil.with_defaults(dict(more, section=section, operation="new_body"))
            wound = coil.make((plane, ""), options)
            doc.recompute()
            want = coil.volume(options)
            own, got = wound.Shape.Volume, mass_exact.volume(wound.Shape)
            worst = max(worst, abs(own / got - 1))
            check("the Coil command, %s %s" % (section, more), abs(got / want - 1) < 1e-3, (got / want, own / want))
    check("the Coil command: FreeCAD's own was right", worst < 1e-3, worst)
    App.closeDocument(doc.Name)


def main():
    for part in (_tubes, _turned_over, _in_halves, _asked_again, _weights, _by_coil):
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(part.__name__, False, repr(exc))
    print("long volume done %d" % DONE[0], flush=True)
