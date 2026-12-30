# SPDX-License-Identifier: LGPL-2.1-or-later
"""Wrap Mesh through the AI connector, in real FreeCAD without a window: exact solids turned into meshes, clay laid
round them, finished, and the finished solid measured against the exact one with FreeCAD's own distance (neither the
mesh nor form_wrap has a say). Then a shell of it, undo, save and open.

    freecadcmd -c "from Fission180Tests.headless import form_wrap_check as c; c.main()"

prints "form wrap OK|BAD <what>" and "form wrap done <n>"."""

import json
import os
import tempfile

import FreeCAD as App
import MeshPart
import Part

from Fission180Tests.headless import form_after_check as after

DONE = [0]
V = App.Vector


def check(what, good, note=""):
    DONE[0] += 1
    print("form wrap %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note != "" else ""), flush=True)


def bottle():
    """A body with a neck, turned: rounded everywhere."""
    points = [V(0, 0, 0), V(14, 0, 0), V(20, 0, 5), V(20, 0, 30), V(9, 0, 44), V(9, 0, 55), V(0, 0, 58)]
    curve = Part.BSplineCurve()
    curve.interpolate(points)
    face = Part.Face(Part.Wire([curve.toShape(), Part.makeLine(points[-1], points[0])]))
    solid = face.revolve(V(0, 0, 0), V(0, 0, 1), 360)
    return solid if solid.Volume > 0 else solid.reversed()


SHAPES = {
    "ball": (lambda: Part.makeSphere(20), 0.25),
    "ring": (lambda: Part.makeTorus(30, 9), 0.4),
    "ring far from the middle": (lambda: Part.makeTorus(30, 9, V(200, -80, 40), V(1, 1, 0)), 0.5),
    "bottle": (bottle, 1.2),
}


def places(shape, many=220):
    """Places all over a shape's faces."""
    out = []
    for face in shape.Faces:
        points = face.tessellate(0.5)[0]
        out += points[:: max(1, len(points) * len(shape.Faces) // many)]
    return out


def wrapped(name):
    from fission180 import form, insert, volume_exact

    make, most = SHAPES[name]
    exact = make()
    exact = exact if exact.ShapeType == "Solid" else exact.Solids[0]
    after.call("new_design", name="Wrap " + name)
    doc = App.ActiveDocument
    mesh = insert.make_mesh_body(doc, MeshPart.meshFromShape(Shape=exact, LinearDeflection=0.05, AngularDeflection=0.2), "")
    text, bad = after.call("create_form", name="Clay", edits=[{"do": "wrap_mesh", "mesh": mesh.Name, "faces": 200}])
    check("%s: laid round it" % name, not bad and "on average" in text, text[:300])
    if bad:
        return None
    step = next(o for o in doc.Objects if form.is_form(o))
    solid = step.Shape
    check("%s: a sound solid" % name, solid.isValid() and len(solid.Solids) == 1 and solid.isClosed(), form.problem(step))
    skin = Part.Compound(exact.Faces)
    clay = Part.Compound(solid.Faces)
    far = max(max(skin.distToShape(Part.Vertex(p))[0] for p in places(solid)),
              max(clay.distToShape(Part.Vertex(p))[0] for p in places(exact)))  # fmt: skip
    check("%s: near the exact shape everywhere" % name, far < most, "%.3f" % far)
    said = float(text.split(" mm at most")[0].split()[-1])
    check("%s: and it said so" % name, far < 1.3 * said + 0.08, (said, far))
    volume = volume_exact.volume(solid.Solids[0])
    check("%s: its volume" % name, abs(volume / exact.Volume - 1) < 0.02, (volume, exact.Volume))
    return doc, step, text


def rest():
    """The thinnest wall in get_form, finer faces by a tolerance, a shell, undo, save and open."""
    from fission180 import form

    doc, step, _text = wrapped("ring")
    answer = after.call("get_form")[0]
    facts = json.loads(answer[answer.index("{"):])
    check("get_form: the ring's 18 mm", abs(facts["thinnest wall"]["mm"] - 18) < 0.4, facts["thinnest wall"])
    text, bad = after.call("shell", thickness=1.5, body=True)
    shape = step.getParentGeoFeatureGroup().Shape
    check("hollowed, 1.5 mm", not bad and shape.isValid() and len(shape.Shells) == 2, text[:200])
    want = 2 * 3.14159265**2 * 30 * (81 - 7.5**2)
    check("the wall's volume", abs(shape.Volume / want - 1) < 0.03, (shape.Volume, want))
    path = os.path.join(tempfile.mkdtemp(), "wrap.FCStd")
    doc.saveAs(path)
    cage, name = step.Cage, step.Name
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    check("saved and opened: the same clay", doc.getObject(name).Cage == cage)
    App.closeDocument(doc.Name)
    os.remove(path)
    doc, step, _text = wrapped("ball")
    after.call("undo")
    check("undone: only the mesh is left", not any(form.is_form(o) for o in doc.Objects))
    mesh = next(o for o in doc.Objects if hasattr(o, "Mesh"))
    text, bad = after.call("create_form", name="Clay", edits=[
        {"do": "wrap_mesh", "mesh": mesh.Name, "faces": 60, "start": "box", "fit": True, "tolerance": 0.06}])  # fmt: skip
    check("finer until 0.06 mm", not bad and float(text.split(" mm at most")[0].split()[-1]) <= 0.06, text[:300])
    text, bad = after.call("create_form", edits=[{"do": "wrap_mesh", "mesh": "Clay"}])
    check("a solid is refused in words", bad, text[:200])
    App.closeDocument(doc.Name)


def shapes():
    for name in ("ring far from the middle", "bottle"):
        found = wrapped(name)
        if found:
            App.closeDocument(found[0].Name)


def nearest():
    """The nearest places by a tree of them (SciPy) are those by asking each with each, which is what a headset does."""
    import sys

    import numpy as np
    from scipy import spatial

    from fission180 import form_wrap

    random, asked, tree = np.random.default_rng(5), [], spatial.cKDTree
    points, places = random.normal(size=(700, 3)) * 20, random.normal(size=(3000, 3)) * 22
    looks, ways = random.normal(size=(700, 3)), random.normal(size=(3000, 3))
    spatial.cKDTree = lambda *given: asked.append(1) or tree(*given)
    try:
        quick = form_wrap.nearest_of(points, places), form_wrap.nearest_of(points, places, ways, looks)
        few = form_wrap.nearest_of(points[:5], places, ways, looks[:5])
        check("the nearest places: a tree of them is asked", len(asked) == 3, len(asked))
        kept, sys.modules["scipy.spatial"] = sys.modules["scipy.spatial"], None
        try:
            slow = form_wrap.nearest_of(points, places), form_wrap.nearest_of(points, places, ways, looks)
            slow_few = form_wrap.nearest_of(points[:5], places, ways, looks[:5])
        finally:
            sys.modules["scipy.spatial"] = kept
    finally:
        spatial.cKDTree = tree
    check("the nearest places: the same without SciPy", len(asked) == 3 and all((a == b).all() for a, b in zip(quick, slow)) and (few == slow_few).all())
    check("the nearest places: none that looks the same way is said", (quick[1] == -1).any() or (few == -1).any(), int((few == -1).sum()))


def main(which=None):
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for part in (nearest, shapes, rest):
        if which and part.__name__ not in which:
            continue
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(part.__name__, False, repr(exc)[:300])
    print("form wrap done %d" % DONE[0], flush=True)
