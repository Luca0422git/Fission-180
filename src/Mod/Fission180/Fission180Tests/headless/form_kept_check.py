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


def main(names=("mouse", "grip")):
    for name in names:
        shape = steps(name)
        prints(shape)
        nearest(shape)
    print("kept done %d" % COUNT[0], flush=True)
