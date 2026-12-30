# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is kept of a form's patches from step to step (face_facts) says the same as measuring them again, and the
shortcuts to the nearest patch (near_faces) say what the kernel says, in real FreeCAD without a window.

    freecadcmd -c "from Fission180Tests.headless import form_kept_check as c; c.main()"

Prints "kept BAD ..." for each miss and "kept done <checks>"."""

import random

import FreeCAD as App
import Part

from Fission180Tests.headless import form_steps_speed as parts

COUNT = [0]


def check(name, good, *say):
    COUNT[0] += 1
    if not good:
        print("kept BAD %s: %s" % (name, " ".join(str(s) for s in say)), flush=True)


def forget():
    from fission180 import face_facts, form_lines, seam_edges

    face_facts.forget()
    form_lines._JOINS.clear()
    seam_edges._CACHE.clear()
    seam_edges._TWINS.clear()
    del seam_edges._LAST[:]


def numbers(body):
    """What is asked of a body after every step."""
    from fission180 import form_lines, seam_edges, volume_exact

    shape = body.Shape
    whole = volume_exact.measure(shape.Solids[0])
    lines = form_lines.hidden(body, shape)
    corners = form_lines.sunk_corners(shape, lines)
    return dict(
        volume=whole.volume, area=whole.area, sane=whole.sane, joins=lines, seams=seam_edges.hidden(shape),
        corners={n: tuple(round(x, 6) for x in p) for n, p in corners.items()})  # fmt: skip


def steps(name):
    """Every step's numbers with what was kept, then with nothing kept."""
    from fission180 import face_facts

    doc, step = parts.made(name)
    body = step.getParentGeoFeatureGroup()
    forget()
    numbers(body)
    for what, tool, args in parts.steps(step):
        _text, bad = parts.after.call(tool, **args)
        if bad:
            continue
        before = face_facts.STATS["kept"]
        kept = numbers(body)
        used = face_facts.STATS["kept"] - before
        check("%s, %s: something was kept" % (name, what), used > len(body.Shape.Faces), used)
        forget()
        fresh = numbers(body)
        for key in fresh:
            same = kept[key] == fresh[key]
            if key in ("volume", "area"):
                same = abs(kept[key] - fresh[key]) < 1e-9 * max(1.0, fresh[key])
            check("%s, %s: %s" % (name, what, key), same, kept[key], fresh[key])
    shape = body.Shape
    App.closeDocument(doc.Name)
    return shape


def prints(shape):
    """A face's print: the same for a copy, another one for a face that was moved, cut or turned."""
    from fission180 import face_facts, form_shell_after

    for face, twin in zip(shape.Faces, shape.copy().Faces):
        name = face_facts.print_of(face)
        check("a print for each face", name is not None, type(face.Surface).__name__)
        check("a copy has the same print", name == face_facts.print_of(twin))
        moved = face.copy()
        moved.translate(App.Vector(0, 0, 1e-6))
        check("a moved face has another", name != face_facts.print_of(moved))
        check("a turned face has another", name != face_facts.print_of(face.reversed()))
    face = max(shape.Faces, key=lambda f: f.Area)
    ball = Part.makeSphere(0.1 * face.Area**0.5, form_shell_after._inner_spot(face))
    left = face.cut(ball)
    check("a face with a hole has another", all(face_facts.print_of(f) != face_facts.print_of(face) for f in left.Faces))
    check("(it was cut)", left.Faces and left.Area < face.Area - 1e-6, left.Area, face.Area)


def nearest(shape):
    """near_faces against the kernel, at places in and round the body and on it."""
    from fission180 import near_faces

    dice, box = random.Random(5), shape.BoundBox
    near, whole = near_faces.Near(shape.Faces, near_faces.padded), Part.Compound(shape.Faces)
    for _ in range(60):
        p = App.Vector(*(dice.uniform(low - 5, high + 5) for low, high in (
            (box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax))))  # fmt: skip
        far = [f.distToShape(Part.Vertex(p))[0] for f in near.faces]
        check("no bound is over the distance", all(b <= d for b, d in zip(near.bounds(p), far)), tuple(p))
        want = whole.distToShape(Part.Vertex(p))[0]
        check("the nearest distance", abs(near.distance(p) - want) < 1e-9, near.distance(p), want)
    for face in shape.Faces:
        if type(face.Surface).__name__ != "BSplineSurface":
            continue
        points, _triangles = face.tessellate(0.1)
        foot = near_faces.Foot(face)
        some = dice.sample(points, min(6, len(points))) + [face.Edges[0].valueAt(sum(face.Edges[0].ParameterRange) / 2)]
        for p in some:
            a, b = (face.Surface.value(*uv) for uv in (foot.parameter(p, 0.2), face.Surface.parameter(p)))
            check("the foot of a point", (a - p).Length <= (b - p).Length + 1e-6, (a - p).Length, (b - p).Length)


def boxes(shape):
    """The exact box with faces left out whose control points are inside it, against all faces measured."""
    from fission180.ai import geometry_facts

    box, whole = geometry_facts._exact_box(shape), App.BoundBox()
    for part in shape.Faces + shape.Edges:
        whole.add(part.optimalBoundingBox(False, False))
    for side in ("XMin", "YMin", "ZMin", "XMax", "YMax", "ZMax"):
        a, b = getattr(box, side), getattr(whole, side)
        check("the exact box, " + side, abs(a - b) < 1e-6, a, b)


def ellipses_and_extrusions():
    """A rod cut at a slant and an extruded spline, turned: their exact boxes ask the kernel about few edges only."""
    from fission180.ai import geometry_facts

    away = Part.makeBox(80, 80, 40, App.Vector(-40, -40, 0))
    away.Placement = App.Placement(App.Vector(0, 0, 25), App.Rotation(App.Vector(1, 0.3, 0), 35))
    spline = Part.BSplineCurve()
    spline.interpolate([App.Vector(*p) for p in ((8, 0, 0), (3, 7, 0), (-6, 5, 0), (-9, -4, 0), (4, -8, 0))], PeriodicFlag=True)
    solids = [Part.makeCylinder(6, 40), Part.Face(Part.Wire(spline.toShape())).extrude(App.Vector(0, 0, 40))]
    kinds = {type(f.Surface).__name__ for f in solids[1].Faces}
    check("an extruded face", "SurfaceOfExtrusion" in kinds, kinds)
    for number, solid in enumerate(solids):
        solid = solid.cut(away)
        for angle in (0, 20, 111):
            solid.Placement = App.Placement(App.Vector(3, 4, 5), App.Rotation(App.Vector(1, 2, 0.5), angle))
            before = geometry_facts.WORK["measured"]
            boxes(solid)
            asked = geometry_facts.WORK["measured"] - before
            check("the kernel measures no ellipse and no extruded face", asked <= 2 * number, asked)


def told_apart(name):
    """A step that changes nothing is still told from one that does, and a Shell with every face taken away gives no
    whole part back (its exact volume was four billionths off the part's, and that passed for a wall)."""
    from fission180 import shape_checks, shelling

    doc, step = parts.made(name)
    call, boss = parts.after.call, parts.steps(step)[1][2]
    for what, args in (
        ("a cut beside the part", dict(x=900, y=0, offset=0, diameter=3, height=5, operation="cut")),
        ("a rod inside it", dict(x=boss["x"], y=boss["y"], offset=boss["offset"] - 0.5, diameter=0.5, height=0.3, operation="join")),
    ):  # fmt: skip
        text, _bad = call("primitive", kind="cylinder", plane="XY", **args)
        check("%s, %s: said to change nothing" % (name, what), "no solid changed" in text, text[:200])
    solid = step.Shape.Solids[0]
    rim = [e for f in solid.Faces if type(f.Surface).__name__ == "Plane" for e in f.Edges]
    for shape in [solid] + [solid.makeFillet(r, rim).Solids[0] for r in (0.5, 1.0) if rim]:
        twin = shape.cut(Part.makeBox(1, 1, 1, App.Vector(500, 0, 0))).Solids[0]
        check("%s: nothing grown" % name, abs(shape_checks.grown(shape, twin)) <= 1e-9 * shape.Volume,
              shape_checks.grown(shape, twin))  # fmt: skip
        try:
            shelling.trial(shape, ["Face%d" % (i + 1) for i in range(len(shape.Faces))], {"inside": 1.0})
            check("%s: no Shell without a wall" % name, False)
        except shelling.ShellError:
            check("%s: no Shell without a wall" % name, True)
    App.closeDocument(doc.Name)


def main(names=("mouse", "grip")):
    for name in names:
        told_apart(name)
        shape = steps(name)
        prints(shape)
        nearest(shape)
        boxes(shape)
    ellipses_and_extrusions()
    print("kept done %d" % COUNT[0], flush=True)
