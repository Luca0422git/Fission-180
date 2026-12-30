# SPDX-License-Identifier: LGPL-2.1-or-later
"""An optimized body as an editable form, the way a person goes (fission180/voxel_form.py), in real FreeCAD without a window:
the form made in a design, one face pulled out by 3 mm with the FORM workspace's own steps, the cut to the original following by
itself, undo and redo of each step, save, open, edited again; then a Static Stress study on it next to one on the solid.
Run by unit/test_voxel_form_freecad.py. Prints "form voxel OK|BAD <what>" and "form voxel done <n>".

What it is held against is the original bracket (made here of boxes and cylinders): where its bolt holes are, how round, how
deep, by OpenCASCADE's own cylinders. The two stress studies are Gmsh and CalculiX, as a person solves them."""

import os
import tempfile

import FreeCAD as App
import numpy as np
import Part

from fission180 import form, transactions, voxel_form, voxel_solid
from Fission180Tests.headless import configurations_matrix_check as m
from Fission180Tests.headless import voxel_body_check as bodies_of
from Fission180Tests.headless.form_after_check import call

DONE, V = [0], App.Vector


def check(what, good, note=""):
    DONE[0] += 1
    print("\nform voxel %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note != "" else ""), flush=True)
    return good


def same_again():
    """The running program gives a step's shape as it was made: with core patch #29. Plain FreeCAD 1.1.4 (the unit tests on GitHub)
    puts a "no move" on it, a new one with every recompute, so that nothing can be known by its shape there."""
    doc = App.newDocument("SameAgain", hidden=True, temp=True)
    try:
        step, shape = doc.addObject("Part::Feature", "Step"), Part.makeBox(1, 2, 3)
        step.Shape = shape
        doc.recompute()
        return step.Shape.isSame(shape)
    finally:
        App.closeDocument(doc.Name)


def made():
    from Fission180Tests.unit.test_voxel_body_core import bracket

    original = bodies_of.bracket_shape()
    grid, density, _inside, _holes, known = bracket(2.0)
    return voxel_solid.solid(grid, density, original, bodies_of.round_faces(original), known=known), original


def put(doc, solid):
    got = voxel_solid.form(solid)
    return transactions.step(doc, "Create Form", voxel_form.make, doc, "Bracket form", got)


def holes(body, original):
    """What is wrong with the bolt holes ("": nothing): one round face each, same axis, radius and depth."""
    faces, wrong = bodies_of.round_faces(body.Shape), []
    for hole in bodies_of.round_faces(original):
        a = hole.Surface
        same = [f for f in faces if abs(f.Surface.Radius - a.Radius) < 1e-7 and f.Surface.Axis.cross(a.Axis).Length < 1e-7
                and (f.Surface.Center - a.Center).cross(a.Axis).Length < 1e-6]
        if len(same) != 1 or abs(same[0].Area - hole.Area) > 1e-3 * hole.Area:
            wrong.append("radius %g: %d faces, %.2f of %.2f mm2" % (a.Radius, len(same), sum(f.Area for f in same), hole.Area))
    return "; ".join(wrong)


def sound(what, body, original, volume=None):
    s = body.Shape
    ok = s.isValid() and len(s.Solids) == 1 and s.Solids[0].isClosed()
    check("%s: one valid closed solid" % what, ok, "%d faces, %.1f mm3" % (len(s.Faces), s.Volume))
    check("%s: the bolt holes round and in place" % what, not holes(body, original), holes(body, original))
    check("%s: inside the original" % what, s.cut(original).Volume < 1e-4 * s.Volume)
    if volume is not None:
        check("%s: as it was" % what, abs(s.Volume - volume) < 1e-6 * volume, (s.Volume, volume))
    return s.Volume


def open_face(body, original):
    """The middle and the way of the cage's face that lies deepest in the open, away from the original's faces."""
    step = next(o for o in body.Group if form.is_form(o))
    cage, skin = form.cage_of(step), Part.Compound(original.Faces)
    best = None
    for face in cage.faces:
        middle = V(*np.mean([cage.points[i] for i in face], axis=0))
        if original.isInside(middle, 1e-6, False):
            far = skin.distToShape(Part.Vertex(middle))[0]
            if best is None or far > best[0]:
                best = far, middle
    return best[1]


def pull(place, out):
    return call("edit_form", edits=[{"do": "move", "pick": {"faces": [[round(x, 4) for x in place]]}, "out": out}])


def way(solid=None, original=None):
    """The way a person goes with it."""
    m.new("Form of an outcome")
    doc = App.ActiveDocument
    if solid is None:
        solid, original = made()
    body = put(doc, solid)
    name = body.Name
    first = sound("made", body, original)
    check("two steps in the body", [getattr(o, "Fission180Type", "") for o in body.Group][-2:] == ["Form", "FormCut"],
          [o.Label for o in body.Group])
    place = open_face(body, original)
    text, bad = pull(place, 3.0)
    check("a face pulled out by 3 mm", not bad, text[:300])
    body = doc.getObject(name)
    pulled = sound("pulled", body, original)
    skin = Part.Compound(body.Shape.Faces)
    top = skin.distToShape(Part.Vertex(place))[0]
    check("pulled: the surface followed", pulled - first > 5 and top > 1.0, "%.1f mm3 more, %.2f mm there" % (pulled - first, top))
    text, bad = pull(open_face(body, original), -2.0)
    sound("pulled again", doc.getObject(name), original)
    check("the second pull", not bad, text[:300])
    call("undo")
    sound("one undone", doc.getObject(name), original, pulled)
    call("undo")
    sound("both undone", doc.getObject(name), original, first)
    call("undo")
    check("the form undone: no body of it", doc.getObject(name) is None or not doc.getObject(name).Shape.Solids)
    call("redo")
    sound("form redone", doc.getObject(name), original, first)
    call("redo")
    sound("pull redone", doc.getObject(name), original, pulled)
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-form-"), "form.FCStd")
    call("save", path=path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    App.setActiveDocument(doc.Name)
    body = doc.getObject(name)
    sound("opened", body, original, pulled)
    body.Group[-1].touch()
    doc.recompute()
    sound("opened, worked out again", body, original, pulled)
    cuts, cut = [], voxel_form.cut
    voxel_form.cut = lambda *given: cuts.append(1) or cut(*given)
    try:
        for _turn in range(2):  # (the first time after opening the form is made)
            before = len(cuts)
            for step in body.Group:  # (as another material does)
                step.touch()
            doc.recompute()
    finally:
        voxel_form.cut = cut
    sound("and once more", body, original, pulled)
    if same_again():
        check("the same form is not cut again", len(cuts) == before, (before, len(cuts)))
    else:  # (nor kept by mistake: what is cut anew is right too, see "and once more")
        check("without core patch #29 the form is cut each time", len(cuts) == before + 1, (before, len(cuts)))
    text, bad = pull(open_face(body, original), 2.0)
    check("opened: edited again", not bad, text[:300])
    again = sound("edited again", doc.getObject(name), original)
    check("edited again: it changed", abs(again - pulled) > 5, again - pulled)
    # pulled right out of the part and apart it is said in words, and undo brings it back
    text, _bad = call("edit_form", edits=[{"do": "move", "pick": {"faces": "all"}, "by": [0, 0, 500]}])
    step = doc.getObject(name).Group[-1]
    check("pulled out of the original altogether: said", not step.isValid(), step.getStatusString()[:200])
    call("undo")
    sound("that undone", doc.getObject(name), original, again)
    App.closeDocument(doc.Name)
    os.remove(path)


def stress(solid=None, original=None):
    """The study of the solid and of the form's part: both holes in the back held, 500 N down on the foot's hole."""
    from fission180 import simulation as sim
    from fission180 import simulation_results as results

    if solid is None:
        solid, original = made()
    found = {}
    for kind in ("solid", "form"):
        m.new("Stress of the %s" % kind)
        doc = App.ActiveDocument
        if kind == "form":
            body = put(doc, solid)
        else:
            base = doc.addObject("Part::Feature", "Solid")
            base.Shape = solid.shape
            body = doc.addObject("PartDesign::Body", "Body")
            body.Label = "Bracket solid"
            body.BaseFeature = base
            doc.recompute()
        m.call("physical_material", body=body.Name, material="aluminium_6061")
        m.call("create_study", name="Check")
        study = sim.studies(doc)[-1]
        m.call("add_constraint", kind="fixed", on=[{"face": {"type": "cylinder", "radius": 4, "count": 2}}])
        m.call("add_load", kind="force", on=[{"face": {"type": "cylinder", "radius": 6, "count": 1}}], magnitude=500, direction="vector", vector=[0, 0, -1])
        said = m.call("solve_study")
        done, row = sim.summary(study), results.body_rows(study)[0]
        size = sim.mesh_facts(study) if hasattr(sim, "mesh_facts") else {}
        found[kind] = row
        check("%s: solved" % kind, bool(done), "%s %s" % (said[:200].replace("\n", " "), size))
        App.closeDocument(doc.Name)
    a, b = found["solid"], found["form"]
    for what in ("safety_min", "displacement_max", "von_mises_max"):
        print("form voxel info %s: solid %.4g, form %.4g (%+.1f %%)" % (what, a[what], b[what], 100 * (b[what] / a[what] - 1)), flush=True)
    check("the form's part bends as the solid does, within 5 %", abs(b["displacement_max"] / a["displacement_max"] - 1) < 0.05)
    check("the safety factor near the solid's, within 15 %", abs(b["safety_min"] / a["safety_min"] - 1) < 0.15)


def limits():
    """What may not come out as a form, and what the look at the distances finds, on bodies with known answers."""
    from fission180 import voxel_core

    def facets(shape):
        points, triangles = shape.tessellate(0.02)
        return np.array([tuple(p) for p in points])[np.array(triangles)]

    def far(one, other):
        away, at = voxel_solid._far_off(facets(one), facets(other), 1.0)
        return float(away.max()), at[away.argmax()]

    plate = Part.makeBox(20, 10, 4)
    more = Part.makeCompound([plate, Part.makeBox(2, 10, 4, V(30, 0, 0))])
    drilled = plate.cut(Part.makeCylinder(2, 4, V(5, 5, 0)))
    check("the same body: no distance", far(plate, plate)[0] < 1e-3)
    check("a piece that is gone: seen from the body, as 4 cubes or more", far(more, plate)[0] >= 4.0, far(more, plate))
    check("... and not from the form alone", far(plate, more)[0] < 1e-3)
    check("a filled hole of radius 2: nearly 2 at its middle", 1.6 < far(plate, drilled)[0] <= 2.0, far(plate, drilled))
    check("a filled hole: seen from its wall too", far(drilled, plate)[0] > 1.6, far(drilled, plate))

    grid = voxel_core.Grid((0, 0, 0), 1.0, (14, 10, 4))
    density = np.zeros(grid.shape)
    density[1:13] = 1.0
    density[5:9, 3:7] = 0.0
    solid = voxel_solid.solid(grid, density, Part.makeBox(14, 10, 4))
    got = voxel_solid.form(solid, 150)
    check("a small plate with an opening: a form", got.shape.isValid() and got.facts["largest"] < 1.0, got.facts)

    def refused(what, name, other, word):
        own = getattr(voxel_solid, name)
        setattr(voxel_solid, name, other)
        try:
            voxel_solid.form(solid, 150)
            check(what, False, "a form came out")
        except voxel_solid.VoxelError as exc:
            check(what, word in str(exc) and "Take the solid" in str(exc), exc)
        finally:
            setattr(voxel_solid, name, own)

    cut = voxel_solid.cut
    pit = Part.makeCylinder(1.15, 1.2, V(2.5, 5, 0))  # (1.2 % of it: too little for the look at the volume)
    refused("a form with a pit the body has not: refused, with the place", "cut", lambda *a: cut(*a).cut(pit), "mm away from the body near")
    refused("a form no strength check could mesh: refused", "FLAT", 2.0, "strength check")


def beside():
    """Cut in the other program before the step is made (generative_explore.make): the same part, with nothing cut here. (To the last
    digit, but in a turned component: a shape that a step keeps there is another in its 16th.)"""
    from types import SimpleNamespace

    from fission180 import form_cage, generative_form, own_process

    m.new("Cut beside")
    doc = App.ActiveDocument
    space, pin = (doc.addObject("Part::Feature", name) for name in ("Space", "Pin"))
    space.Shape = Part.makeBox(40, 30, 20, V(-20, -15, -10)).cut(Part.makeCylinder(5, 30, V(8, 0, -15)))
    pin.Shape = Part.makeBox(6, 30, 20, V(-20, -15, -10))
    cage = form_cage.box(44, 26, 24, (4, 3, 3)).to_text()
    turned, like = doc.addObject("App::Part", "Turned"), doc.addObject("PartDesign::Body", "Like")
    turned.Placement = App.Placement(V(3, 4, 5), App.Rotation(V(1, 2, 3), 40))
    turned.addObject(like)
    cuts, cut, runs = [], voxel_form.cut, own_process.STATE["runs"]
    voxel_form.cut = lambda *given: cuts.append(1) or cut(*given)
    try:
        for where, near in (("in the design", None), ("in a turned component", like)):
            found = []
            for first in (False, True):
                if first:
                    generative_form.ahead(cage, space.Shape, pin.Shape, near)(lambda share, words: True)
                    cuts.clear()
                body = transactions.step(doc, "Form", generative_form.make, doc, SimpleNamespace(Label="One"), cage, space.Shape, pin.Shape, near)
                s = body.Shape
                found.append((len(cuts), (s.Volume, s.Area, *s.CenterOfMass), (len(s.Faces), len(s.Edges))))
            check("%s: cut beside, nothing is cut here" % where, found[0][0] == 1 and found[1][0] == 0, found)
            one, other = found
            same = one[1] == other[1] if near is None else np.allclose(one[1], other[1], rtol=1e-13, atol=1e-11)
            check("%s: the same part" % where, same and one[2] == other[2] and body.Shape.isValid(), found)
        body.Group[-1].Kept = Part.Shape()
        doc.recompute()
        check("another original: cut anew", len(cuts) == 1 and body.Shape.isValid(), len(cuts))
    finally:
        voxel_form.cut = cut
    check("the other program did it", own_process.STATE["runs"] == runs + 2 and not generative_form._AHEAD, own_process.STATE)
    try:
        generative_form.ahead(cage, Part.makeBox(5, 5, 5, V(100, 0, 0)), Part.Shape())(lambda share, words: True)
        check("nothing left of it: said", False)
    except voxel_form.VoxelError as exc:
        check("nothing left of it: said", "Nothing is left" in str(exc), exc)


CASES = {"beside": beside, "way": way, "stress": stress, "limits": limits}


def main(which=None):
    os.environ.setdefault("FISSION180_AI_NAMES", "off")
    for name in which or CASES:
        try:
            CASES[name]()
        except Exception:
            import traceback

            check(name, False, traceback.format_exc().replace("\n", " | ")[-1500:])
    print("form voxel done %d" % DONE[0], flush=True)
