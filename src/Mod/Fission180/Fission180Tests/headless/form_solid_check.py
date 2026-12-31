# SPDX-License-Identifier: LGPL-2.1-or-later
"""A form's cage as a real solid (fission180/form_brep), in real FreeCAD without a window
(Fission180Tests/unit/test_form_solid_freecad.py runs it). Prints "form solid OK|BAD <what>" and
"form solid done <n>".

  * every cage of form_shapes: valid, closed when the cage is, gaps below 1e-9 mm, no angle above
    0.03 degrees along a smooth edge, the volume within 1e-4 of the surface's own (measured from
    its small faces, two finenesses; most of the 1e-4 is the kernel's own sum: test_form_patches), creases real edges;
  * numbers by hand: a flat sheet 30 x 20 is 600 mm2 of true plane; a box with every edge creased is
    the box itself: 6 planes, 12 edges, 20 x 10 x 6 = 1200 mm3;
  * what a person does with it next: cut, joined, split, a section, a hole, rounded creases, the
    whole offset, hollowed through its flat bottom, STEP out and in;
  * FreeCAD's own volume (weight, centre of mass, print estimates ask it) of a mouse, a bottle, a mask,
    a knob, a ball, rings and a rough block within 0.05 % of a fine closed mesh's: over long bent
    faces it was 1.7 % off (form_patches.LONGEST);
  * forms cut through their middle, hollowed by Fission 180's Shell through the cut."""

import os
import tempfile

import numpy as np

DONE = [0]


def check(what, good, note=""):
    DONE[0] += 1
    print("form solid %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note else ""))


def shapes():
    from Fission180Tests import form_shapes
    from Fission180Tests.headless import form_solid_measure as m
    from fission180 import form_brep

    for name, cage in form_shapes.all_shapes().items():
        shape = form_brep.shape(cage)
        sharp = m.sharp_middles(form_brep.Builder(cage))
        gap, angle, where = m.measure(shape, sharp)
        check("%s valid" % name, shape.isValid())
        check("%s closed" % name, (shape.ShapeType == "Solid") == cage.is_closed())
        check("%s gap" % name, gap < 1e-9, gap)
        if name != "point held":  # (a point held sharp is a spike: no smoothness at its tip)
            check("%s smooth" % name, angle < 0.03, "%.4f at %s" % (angle, where))
        if cage.is_closed():
            true = m.volume_of(cage)
            check("%s volume" % name, abs(shape.Volume / true - 1) < 1e-4, shape.Volume / true - 1)


def by_hand():
    from fission180 import form_brep, form_cage as fc

    flat = form_brep.shape(fc.sheet(30, 20, (3, 2)))
    check("flat sheet is a plane", len(flat.Faces) == 1 and "Plane" in flat.Faces[0].Surface.TypeId)
    check("flat sheet 600 mm2", abs(flat.Area - 600) < 1e-9, flat.Area)
    cage = fc.box(20, 10, 6, (3, 2, 2))
    p, half = cage.points, (10, 5, 3)
    on = [[abs(abs(q[d]) - half[d]) < 1e-9 for d in range(3)] for q in p]
    cage.creases = {e for e in cage.edges()
                    if sum(a and b and p[e[0]][d] * p[e[1]][d] > 0
                           for d, (a, b) in enumerate(zip(on[e[0]], on[e[1]]))) == 2}  # fmt: skip
    box = form_brep.shape(cage)
    check("box of creases is the box", (len(box.Faces), len(box.Edges)) == (6, 12),
          (len(box.Faces), len(box.Edges)))  # fmt: skip
    check("box of creases 1200 mm3", abs(box.Volume - 1200) < 1e-8, box.Volume)
    check("its faces are planes", all("Plane" in f.Surface.TypeId for f in box.Faces))
    two = fc.box(10, 10, 10)
    n = len(two.points)
    both = fc.Cage(list(two.points) + list(two.points + (30, 0, 0)),
                   two.faces + [tuple(i + n for i in f) for f in two.faces])  # fmt: skip
    check("two pieces, two solids", len(form_brep.shape(both).Solids) == 2)


def used():
    import FreeCAD as App
    import Part

    from Fission180Tests import form_shapes
    from Fission180Tests.headless import form_solid_measure as m
    from fission180 import form_brep, form_cage as fc

    at = App.Vector
    for name, cage in (("mouse", form_shapes.mouse()), ("box", fc.box(20, 20, 20)),
                       ("star of 5", form_shapes.star(5))):  # fmt: skip
        s = form_brep.shape(cage)
        z = s.BoundBox.Center.z + 0.7
        over = Part.makeBox(300, 300, 300, at(-150, -150, z))
        low, high = s.cut(over), s.common(over)
        check("%s cut in two" % name, low.isValid() and high.isValid()
              and abs(low.Volume + high.Volume - s.Volume) < 1e-4 * s.Volume)  # fmt: skip
        plug = Part.makeCylinder(1.5, 300, at(1.1, 0.7, -150))
        hole = s.cut(plug)
        check("%s with a hole" % name, hole.isValid() and hole.Volume < s.Volume - 10)
        bar = s.fuse(Part.makeBox(s.BoundBox.XLength, 3, 3, at(0.3, 0.4, z)))
        check("%s with a bar" % name, bar.isValid() and len(bar.Solids) == 1)
        check("%s section" % name, len(s.slice(at(0, 0, 1), z)) == 1)
        flat = [f for f in low.Faces if f.BoundBox.ZLength < 1e-5 and abs(f.CenterOfMass.z - z) < 1e-4]
        rounded = low.makeFillet(0.4, flat[0].Edges)
        check("%s cut edge rounded" % name, rounded.isValid() and rounded.Volume < low.Volume)
        out = s.makeOffsetShape(0.5, 1e-3)
        check("%s made thicker" % name, out.isValid() and out.Volume > s.Volume + 0.45 * s.Area)
        path = os.path.join(tempfile.gettempdir(), "form_solid_%d.step" % os.getpid())
        s.exportStep(path)
        back = Part.Shape()
        back.read(path)
        os.remove(path)
        check("%s as STEP" % name, back.isValid() and abs(back.Volume / s.Volume - 1) < 1e-6)
    cage = form_shapes.mouse()
    s = form_brep.shape(cage)
    middles = m.sharp_middles(form_brep.Builder(cage))
    sharp = [e for e in s.Edges if any(
        (e.valueAt(sum(e.ParameterRange) / 2) - p).Length < 1e-9 for p in middles)]  # fmt: skip
    rounded = s.makeFillet(1.5, sharp)
    check("mouse creases rounded", rounded.isValid() and rounded.Volume < s.Volume, len(sharp))
    bottom = min(s.Faces, key=lambda f: f.CenterOfMass.z)
    hollow = s.makeThickness([bottom], -1.0, 1e-3)
    check("mouse hollow", hollow.isValid() and 11000 < hollow.Volume < 17000, hollow.Volume)


def things():
    from Fission180Tests import form_shapes, form_things
    from Fission180Tests.headless import form_solid_measure as m
    from fission180 import form_brep, form_cage as fc

    last = {name: list(getattr(form_things, name)())[-1][1] for name in ("mouse", "bottle", "mask")}
    knob = form_shapes.star(8, radius=20.0, height=18.0)
    rough = fc.box(100, 60, 40, (14, 10, 8))
    p = rough.points
    rough = rough.copy(p + 3.5 * np.stack([np.sin(p[:, 1] * 0.31 + p[:, 2] * 0.2), np.cos(p[:, 0] * 0.27),
                                           np.sin(p[:, 0] * 0.35 + p[:, 1] * 0.3)], axis=1))  # fmt: skip
    bent = form_shapes.ring(40, 10, 24, 8)
    q = bent.points
    bent = bent.copy(q + 2.5 * np.stack([np.sin(q[:, 1] * 0.9), np.cos(q[:, 0] * 0.8), np.sin(q[:, 0])], axis=1))
    last.update({"knob": knob, "ball": fc.box(40, 40, 40), "ring": form_shapes.ring(60, 12, 24, 6),
                 "bent ring": bent, "rough block": rough})  # fmt: skip
    for name, cage in last.items():
        shape = form_brep.shape(cage)
        off = shape.Volume / m.volume_of(cage) - 1
        check("volume of the %s" % name, shape.isValid() and abs(off) < 5e-4, "%.1e" % off)


def hollowed():
    import FreeCAD as App
    import Part

    from Fission180Tests import form_shapes, form_things
    from fission180 import form_brep, form_cage as fc, shelling

    for name, cage, wall in (("mouse", list(form_things.mouse())[-1][1], 1.0),
                             ("box", fc.box(20, 20, 20), 1.0), ("star of 5", form_shapes.star(5), 0.5),
                             ("line part way", form_shapes.line_part_way(), 1.0)):  # fmt: skip
        whole = form_brep.shape(cage)
        z = whole.BoundBox.ZMin + 0.55 * whole.BoundBox.ZLength
        low = whole.cut(Part.makeBox(400, 400, 400, App.Vector(-200, -200, z))).Solids[0]
        top = next(i for i, f in enumerate(low.Faces)
                   if abs(f.CenterOfMass.z - z) < 1e-4 and f.BoundBox.ZLength < 1e-5)  # fmt: skip
        skin = low.Area - low.Faces[top].Area
        try:
            made = shelling.build(low, ["Face%d" % (top + 1)], {"inside": wall, "direction": "inside"})
        except shelling.ShellError as err:
            check("%s cut and hollowed" % name, False, err)
            continue
        # (a wall bent round a body holds a little less than its outside times its thickness)
        share = made.Volume / (skin * wall)
        check("%s cut and hollowed" % name, made.isValid() and len(made.Solids) == 1 and 0.85 < share < 1,
              "%.3f" % share)  # fmt: skip
        folded(name, made.Solids[0])


def folded(name, solid):
    """The inside wall folds over past its outline, and what is summed there never settles: read anew it took all the
    memory there is (2026-12-30)."""
    from fission180 import volume_exact

    places, grid = [], volume_exact._Patch._grid
    volume_exact._Patch._grid = lambda self, u, v: places.append(len(u) * len(v)) or grid(self, u, v)
    try:
        origin = volume_exact._origin(solid, solid.Faces)
        shares = [volume_exact._share(face, origin) for face in solid.Faces]
    finally:
        volume_exact._Patch._grid = grid
    check("%s hollowed: its walls are read in few places" % name, 0 < sum(places) < 2e7 and max(places) < 2e6,
          "%.2f million, %.2f at once" % (sum(places) / 1e6, max(places) / 1e6))  # fmt: skip
    if name == "star of 5":  # (the others do not close to a hundred-thousandth: they keep FreeCAD's number)
        volume = float(sum(shares)[0])
        check("%s hollowed: its volume" % name, abs(volume / solid.Volume - 1) < 1e-3, "%.4f" % volume)


def main():
    for part in (shapes, by_hand, used, things, hollowed):
        try:
            part()
        except Exception as err:
            import traceback

            traceback.print_exc()
            check(part.__name__, False, err)
    print("form solid done %d" % DONE[0])
