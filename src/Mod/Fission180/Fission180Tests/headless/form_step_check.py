# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timeline's Form step (fission180/form.py), in real FreeCAD without a window
(Fission180Tests/unit/test_form_step_freecad.py runs it). Prints "form step OK|BAD <what>" and
"form step done <n>".

  * made, rebuilt from its text, undone and redone, saved, closed and opened, copied, in a component;
  * several bodies of one visit: one entry in the timeline, gone together, one of them taken out;
  * the steps after it keep their faces and edges when points move: a sketch on a flat face, a fillet
    on a creased edge, also when another face goes flat and the numbers of the faces change;
  * a form that crosses itself is made, kept and said; one that cannot be made says why and comes
    back with the next good cage;
  * an inside-out cage gives an ordinary solid."""

import os
import tempfile

import numpy as np

DONE = [0]


def check(what, good, note=""):
    DONE[0] += 1
    print("form step %s %s%s" % ("OK" if good else "BAD", what, " (%s)" % (note,) if note else ""))


def _new():
    import FreeCAD as App

    doc = App.newDocument("FormStep")
    doc.UndoMode = 1
    return doc


def _entries(doc):
    from fission180 import timeline_ops

    return [f["name"] for f in timeline_ops.snapshot(doc)[0]]


def names():
    """Every name stands for the element that lies where the cage's part lies."""
    from Fission180Tests import form_shapes
    from fission180 import form_brep

    for name, cage in form_shapes.all_shapes().items():
        if len(cage.faces) > 200:
            continue
        made = form_brep.build(cage)
        shape, wrong = made.shape, 0
        builder = form_brep.Builder(cage)
        for own, element in made.names.items():
            if own.startswith("cage_v"):
                at = builder.surface.spot[int(own[6:])]
                wrong += np.linalg.norm(np.array(shape.getElement(element).Point) - at) > 1e-7
            elif own.startswith("cage_e"):
                a = builder.surface.spot[int(own[6:].split("_")[0])]
                import FreeCAD as App
                import Part

                wrong += shape.getElement(element).distToShape(Part.Vertex(App.Vector(*a)))[0] > 1e-6
        count = len(shape.Faces) + len(shape.Edges) + len(shape.Vertexes)
        check("%s names" % name, not wrong and len(made.names) == count, (wrong, len(made.names), count))


def life():
    import FreeCAD as App

    from fission180 import bodies, form, form_cage as fc

    doc = _new()
    doc.openTransaction("Form")
    cage = fc.box(20, 20, 20)
    step = form.make(doc, [("Body1", None, cage)])[0]
    doc.recompute()
    doc.commitTransaction()
    first = step.Shape.Volume
    check("made", step.isValid() and len(step.Shape.Solids) == 1 and form.is_form(step))
    check("in the timeline", _entries(doc) == [step.Name], _entries(doc))
    doc.openTransaction("Edit Form")
    p = cage.points.copy()
    p[p[:, 2] > 9] += (0, 0, 10)
    form.make(doc, [("Body1", step, cage.copy(p))])
    doc.recompute()
    doc.commitTransaction()
    second = step.Shape.Volume
    check("edited", second > first * 1.3, (first, second))
    doc.undo()
    check("undo", abs(step.Shape.Volume - first) < 1e-9 and (form.cage_of(step).points == cage.points).all())
    doc.redo()
    check("redo", abs(step.Shape.Volume - second) < 1e-9)
    name = step.Name
    path = os.path.join(tempfile.gettempdir(), "form_step_%d.FCStd" % os.getpid())
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    step = doc.getObject(name)
    check("opened again", abs(step.Shape.Volume - second) < 1e-9 and form.is_form(step))
    step.touch()
    doc.recompute()
    check("worked out again", step.isValid() and abs(step.Shape.Volume - second) < 1e-9)
    body = bodies.body_of(step)
    copy = doc.copyObject(body, True)
    copied = [o for o in copy.Group if form.is_form(o)] if copy is not None else []
    check("copied", len(copied) == 1 and abs(copied[0].Shape.Volume - second) < 1e-9)
    App.closeDocument(doc.Name)
    os.remove(path)


def several():
    import FreeCAD as App

    from fission180 import bodies, form, form_cage as fc, timeline_ops

    doc = _new()
    part = doc.addObject("App::Part", "Component")
    part.Placement.Base = App.Vector(5, 0, 0)
    cages = [fc.box(10 + 5 * i, 10, 10, centre=(40 * i, 0, 0)) for i in range(3)]
    made = form.make(doc, [("Body%d" % (i + 1), None, c) for i, c in enumerate(cages)], part)
    doc.recompute()
    owned = [bodies.body_of(s) for s in made]
    check("three bodies in the component", all(b in part.Group for b in owned))
    check("one entry", [n for n in _entries(doc) if n != part.Name] == [made[0].Name], _entries(doc))
    check("together", form.together(made[2]) == made)
    form.make(doc, [("Body2", made[1], cages[1]), ("Body3", made[2], cages[2])], part, [made[0]])
    doc.recompute()
    check("the first taken out", len([o for o in doc.Objects if bodies.is_body(o)]) == 2)
    check("the second leads", form.together(made[2]) == made[1:], [o.Name for o in form.together(made[2])])
    check("still one entry", [n for n in _entries(doc) if n != part.Name] == [made[1].Name], _entries(doc))
    timeline_ops.suppress(doc, [made[1].Name])
    doc.recompute()
    empty = [s.Shape.isNull() or not s.Shape.Faces for s in made[1:]]
    check("suppressed together", empty == [True, True], empty)
    timeline_ops.unsuppress(doc, [made[1].Name])
    doc.recompute()
    check("and back", all(len(s.Shape.Solids) == 1 for s in made[1:]))
    timeline_ops.delete(doc, [made[1].Name])
    doc.recompute()
    left = [o.Name for o in doc.Objects if form.is_form(o)]
    check("deleted together", left == [], left)
    left = [o.Label for o in bodies.solid_bodies(doc)] + [
        o.Label for o in doc.Objects if bodies.is_body(o) and not bodies.is_bare(o)]
    check("their bodies too", left == [], left)
    App.closeDocument(doc.Name)


def after():
    import FreeCAD as App
    import Part

    from Fission180Tests import form_shapes
    from fission180 import bodies, form, form_cage as fc

    doc = _new()
    cage = form_shapes.creased_top()
    step = form.make(doc, [("Body1", None, cage)])[0]
    doc.recompute()
    body = bodies.body_of(step)
    top = next(i for i, f in enumerate(step.Shape.Faces) if abs(f.CenterOfMass.z - 10) < 1e-6)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [(step, "Face%d" % (top + 1))]
    sketch.MapMode = "FlatFace"
    sketch.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 2), False)
    doc.recompute()
    check("sketch on the flat top", abs(sketch.Placement.Base.z - 10) < 1e-9)
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile, pocket.Length = sketch, 3
    doc.recompute()
    before = step.Shape.Volume
    check("pocket 12 pi mm3", abs(before - pocket.Shape.Volume - 12 * np.pi) < 1e-3)
    edge = max(range(len(pocket.Shape.Edges)), key=lambda i: (
        pocket.Shape.Edges[i].BoundBox.ZMin > 9.999, pocket.Shape.Edges[i].Length))  # fmt: skip
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base, fillet.Radius = (pocket, ["Edge%d" % (edge + 1)]), 0.5
    doc.recompute()
    check("creased edge rounded", fillet.isValid() and fillet.Shape.Volume < pocket.Shape.Volume)
    # the top goes up by 4 and the box's sides out of true: the same faces, other numbers
    p = cage.points.copy()
    p[p[:, 2] > 9.9] += (0, 0, 4)
    p[abs(p[:, 0]) > 9.9] *= (1.2, 1, 1)
    count = len(step.Shape.Faces)
    low = p[:, 2] < -9.9
    p[low & (abs(p[:, 0]) < 6) & (abs(p[:, 1]) < 6)] -= (0, 0, 2)
    form.make(doc, [("Body1", step, cage.copy(p))])
    doc.recompute()
    check("the count of faces changed", len(step.Shape.Faces) != count, (count, len(step.Shape.Faces)))
    check("the sketch went up with the top", abs(sketch.Placement.Base.z - 14) < 1e-9, sketch.Placement.Base)
    check("pocket still 12 pi", abs(step.Shape.Volume - pocket.Shape.Volume - 12 * np.pi) < 1e-3)
    check("fillet still there", fillet.isValid() and fillet.Shape.Volume < pocket.Shape.Volume, fillet.State)
    App.closeDocument(doc.Name)


def flat_changes():
    """Faces that go flat become planes and the solid's faces are counted anew: names hold."""
    from fission180 import form_brep, form_cage as fc

    cage = fc.box(20, 20, 20, (6, 6, 6))
    one = form_brep.build(cage)
    p = cage.points.copy()
    p[:, 2] += 0.02 * p[:, 0] ** 2
    two = form_brep.build(cage.copy(p))
    check("faces counted anew", len(one.shape.Faces) != len(two.shape.Faces),
          (len(one.shape.Faces), len(two.shape.Faces)))  # fmt: skip
    kept = [n for n in one.names if n in two.names and n.startswith("cage_f")]
    check("some faces keep their names", len(kept) >= 6, len(kept))


def trouble():
    import FreeCAD as App

    from Fission180Tests import form_shapes
    from fission180 import form, form_cage as fc

    doc = _new()
    cage = fc.box(20, 20, 20, (4, 4, 4))
    step = form.make(doc, [("Body1", None, cage)])[0]
    doc.recompute()
    check("nothing to say about a box", form.problem(step) == "")
    p = cage.points.copy()
    top = (p[:, 2] > 9.9) & (abs(p[:, 0]) < 6) & (abs(p[:, 1]) < 6)
    p[top] -= (0, 0, 35)  # the top's middle pushed right through the bottom
    form.make(doc, [("Body1", step, cage.copy(p))])
    doc.recompute()
    check("crossing said", "crosses itself" in form.problem(step), form.problem(step))
    check("crossing kept", step.Shape.Faces and (form.cage_of(step).points == p).all())
    form.make(doc, [("Body1", step, cage)])
    doc.recompute()
    check("well again", form.problem(step) == "" and step.Shape.isValid())
    bad = cage.copy()
    bad.faces[0] = bad.faces[0][::-1]
    step.Cage = bad.to_text()
    doc.recompute()
    check("a broken cage is refused", not step.isValid(), step.getStatusString())
    check("and kept", form.cage_of(step).faces == bad.faces)
    step.Cage = cage.to_text()
    doc.recompute()
    check("and mended", step.isValid() and len(step.Shape.Solids) == 1)
    out = fc.Cage(cage.points * (-1, 1, 1), cage.faces)
    form.make(doc, [("Body1", step, out)])
    doc.recompute()
    check("inside out made right", step.Shape.Volume > 0 and step.Shape.isValid(), step.Shape.Volume)
    form.make(doc, [("Body1", step, form_shapes.dome())])
    doc.recompute()
    check("a surface body", step.isValid() and step.Shape.ShapeType in ("Shell", "Face"), step.Shape.ShapeType)
    App.closeDocument(doc.Name)


def main():
    for part in (names, life, several, after, flat_changes, trouble):
        try:
            part()
        except Exception as err:
            import traceback

            traceback.print_exc()
            check(part.__name__, False, err)
    print("form step done %d" % DONE[0])
