# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is what is worked out from a part the same however finely the part is drawn (fission180/shape_box.py)? FreeCAD's
BoundBox is the box of the display triangles: a ring, a ball and an egg are drawn coarsely and finely, and study
results, meshes, toolpaths, linked and inserted parts and drawings must not take that for a change; what an older
version kept is still in date, whichever detail it was drawn with then; a real change of 0.01 mm is still seen; and the
element size of a part does not depend on it either. Run by Fission180Tests/unit/test_shape_box_freecad.py. Prints
"shape box BAD <what>" and "shape box done <n>"."""

import math
import traceback

import FreeCAD as App
import MeshPart
import Part

_count = [0]
DETAILS = ((0.5, 28.5), (0.2, 28.65), (0.05, 15.0), (0.02, 5.0))  # (deviation, degrees)


def check(ok, what, detail=""):
    _count[0] += 1
    print("\nshape box %s %s%s" % ("ok" if ok else "BAD", what, "" if ok else " (%s)" % (detail,)), flush=True)


def make(kind):
    doc = App.newDocument("Drawn")
    body = doc.addObject("PartDesign::Body", "Body")
    if kind == "ring":
        step = body.newObject("PartDesign::AdditiveCylinder", "Step")
        step.Radius, step.Height = 9.0, 20.0
        turn = App.Rotation(App.Vector(0, 0, 1), 20)
    elif kind == "ball":
        step = body.newObject("PartDesign::AdditiveSphere", "Step")
        step.Radius = 12.0
        turn = App.Rotation(App.Vector(1, 1, 0), 33)
    else:  # (free-form: undrawn, its box is that of its control points)
        step = body.newObject("PartDesign::AdditiveEllipsoid", "Step")
        step.Radius1, step.Radius2, step.Radius3 = 10.0, 20.0, 14.0
        turn = App.Rotation(App.Vector(1, 2, 0), 20)
    step.Placement = App.Placement(App.Vector(3, 2, 1), turn)
    body.Tip = step
    doc.recompute()
    return doc, body, step


def grow(step):
    name = "Radius" if hasattr(step, "Radius") else "Radius1"
    setattr(step, name, getattr(step, name).Value + 0.01)
    step.Document.recompute()


def draw(shape, deviation, degrees):
    """As the 3D view does."""
    box = shape.BoundBox
    away = (box.XLength + box.YLength + box.ZLength) / 300.0 * deviation
    MeshPart.meshFromShape(Shape=shape, LinearDeflection=away, AngularDeflection=math.radians(degrees), Relative=False)


def compared(body, bare):
    """{what: its value} of everything that is kept or compared."""
    from fission180 import bodies, design_insert, design_sync, drawing_depth, manufacture
    from fission180 import simulation as sim

    shape = bodies.global_shape(body, copy=False)
    study = sim.studies(body.Document)[0]
    return {
        "a study's results": sim.signature(study),
        "a study's mesh": sim.mesh_signature(study),
        "a toolpath": manufacture._shape_sig(shape),
        "a linked part": design_sync._shape_says(shape),
        "a drawing's section lines": drawing_depth._fingerprint(shape),
        "a linked part, compared": design_sync.same_shape(shape, bare),
        "an inserted part, compared": design_insert._same(shape, bare),
    }


def same_drawn():
    from fission180 import simulation as sim

    for kind in ("ring", "ball", "egg"):
        doc, body, step = make(kind)
        sim.create_study(doc)
        bare = body.Shape.copy(True, False)
        first = compared(body, bare)
        for what in ("a linked part, compared", "an inserted part, compared"):
            check(first[what], "%s, %s: the same as itself" % (kind, what))
        boxes = set()
        for detail in DETAILS:
            draw(body.Shape, *detail)
            boxes.add(round(body.Shape.BoundBox.DiagonalLength, 9))
            now = compared(body, bare)
            for what in now:
                check(now[what] == first[what], "%s, %s: drawn %s, no change" % (kind, what, detail), now[what])
        check(len(boxes) > 1, "%s: FreeCAD's own box does change with the detail" % kind, boxes)
        grow(step)
        now = compared(body, bare)
        for what in now:
            check(now[what] != first[what], "%s, %s: 0.01 mm larger, seen" % (kind, what), now[what])
        App.closeDocument(doc.Name)


def saved_before():
    """What 0.1.0-beta.6.0.1 and older kept: worked out from the box as the part was drawn at that moment."""
    from fission180 import design_sync, shape_box, shape_print
    from fission180 import simulation as sim

    for kind in ("ring", "ball", "egg"):
        doc, body, step = make(kind)
        study = sim.create_study(doc)
        kept = {"not drawn": sim._fingerprint(study)[0]}
        meshes = {"not drawn": sim._mesh_signatures(study)[0]}
        linked = {"not drawn": design_sync._shape_says(body.Shape)}
        look = shape_box._as_it_is
        for detail in ((0.2, 28.65),):
            draw(body.Shape, *detail)
            kept[detail] = sim._fingerprint(study, look)[0]
            meshes[detail] = sim._mesh_signatures(study, look)[0]
            linked[detail] = design_sync._shape_says(body.Shape, look)
        doc.recompute()
        step.touch()
        doc.recompute()  # (a new shape, not drawn: as in a file that was just opened)
        for how in kept:
            check(sim.same_signature(study, kept[how]), "%s, results kept while %s: in date" % (kind, how))
            sim._save(study, sim.MESH_PROP, {"signature": meshes[how], "nodes": 9})
            check(not sim.mesh_summary(study)["stale"], "%s, a mesh kept while %s: in date" % (kind, how))
            marks = design_sync._digest(repr(shape_print.marks(body.Shape)))
            then = shape_print.joined(design_sync._digest(linked[how]), marks)
            now = design_sync.read(body, {}, {}).get("Shape")
            if now is None:  # (a body's shape is worked out: the digest of the fixed copy of one is asked for)
                now = shape_print.joined(
                    shape_print.joined(design_sync._digest(design_sync._shape_says(body.Shape)), marks), shape_box.NOW
                )
            check(design_sync._is_as(then, body, "Shape", now), "%s, a linked part kept while %s: no change" % (kind, how))
        sim._save(study, sim.RESULT_PROP, {"signature": kept[(0.2, 28.65)], "min_safety": 2.0})
        sim._save(study, sim.MESH_PROP, {"signature": meshes[(0.2, 28.65)], "nodes": 9})
        sim.catch_up(doc)
        from fission180 import bodies

        for prop, now in ((sim.RESULT_PROP, sim.signature(study)), (sim.MESH_PROP, sim.mesh_signature(study))):
            check(bodies.load_meta(study, prop)["signature"] == now, "%s: kept as today's at opening" % kind)
        grow(step)
        check(not sim.same_signature(study, sim._fingerprint(study)[0] + "x"), "%s: nonsense is never in date" % kind)
        for how in kept:
            check(not sim.same_signature(study, kept[how]), "%s, results kept while %s: larger now, out of date" % (kind, how))
        App.closeDocument(doc.Name)


def toolpaths_before():
    """Toolpaths of an older version that build on one another: Rest Machining from the operations before it, and a
    second setup that starts from what the first leaves. All kept as today's when the design is opened."""
    from fission180 import manufacture as cam
    from fission180 import manufacture_core, shape_box, shape_print

    doc, body, step = make("ring")
    draw(body.Shape, 0.2, 28.65)
    first = cam.create_setup(doc, None, [body])
    second = cam.create_setup(doc, {"stock": {"mode": "preceding"}}, [body])
    tool = manufacture_core.make_tool("flat", 6)
    rest = {"rest": True, "rest_source": "operations"}
    ops = [
        (first, cam.add_operation(first, "face", [], {"tool": tool})),
        (first, cam.add_operation(first, "adaptive3d", [], {"tool": tool, "geometry": rest})),
        (second, cam.add_operation(second, "face", [], {"tool": tool})),
    ]
    look = shape_box._as_it_is
    for setup, op in ops:  # (as they were made then: each after the one before)
        then = shape_print.joined(cam._fingerprint(op, setup, look), cam.shape_mark(setup))
        cam.bodies.save_meta(op, cam.RESULT_PROP, {"fingerprint": then, "generated": 1})
    for (_setup, op), what in zip(ops, ("the first", "rest machining", "the second setup")):
        check(cam.is_fresh(op, _setup, cam.result(op)["fingerprint"]), "%s: in date before it is kept anew" % what)
    cam.catch_up(doc)
    for (setup, op), what in zip(ops, ("the first", "rest machining", "the second setup")):
        now = cam.fingerprint(op, setup)
        check(cam.result(op)["fingerprint"] == now, "%s: kept as today's at opening" % what, (cam.result(op), now))
    grow(step)
    for (setup, op), what in zip(ops, ("the first", "rest machining", "the second setup")):
        check(not cam.is_fresh(op, setup, cam.result(op)["fingerprint"]), "%s: the part changed, out of date" % what)
    App.closeDocument(doc.Name)


def sizes():
    """The element size, the dialog's and the mesher's, is that of the true size, drawn or not."""
    from fission180 import bodies, simulation_core
    from fission180 import simulation as sim
    from fission180 import simulation_panels as panels

    for kind in ("ring", "egg"):
        doc, body, step = make(kind)
        study = sim.create_study(doc)
        opts = sim.settings(study)["mesh"]
        box = body.Shape.optimalBoundingBox(False, False)
        true = (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
        loose = body.Shape.BoundBox.DiagonalLength
        if kind == "egg":
            check(loose > 1.1 * box.DiagonalLength, "egg: undrawn, FreeCAD's own box is too large", loose)
        wanted = simulation_core.element_size(true, opts["size_pct"], opts["size_mm"])
        for how in ("not drawn", "drawn"):
            said = panels._global_size(study)
            taken = sim._global_size(study, Part.makeCompound([bodies.global_shape(body)]))
            check(abs(said - wanted) < 1e-3, "%s, %s: the dialog's element size" % (kind, how), (said, wanted))
            check(abs(taken - wanted) < 1e-3, "%s, %s: the mesher's element size" % (kind, how), (taken, wanted))
            draw(body.Shape, 0.5, 28.5)
        App.closeDocument(doc.Name)


def moving_studies():
    """What an Event or Quasi-Static study tells before its solve: how short a hit is, how far apart two parts are,
    where a held part turns, which rounded edges the other part runs over."""
    from fission180 import simulation as sim
    from fission180 import simulation_bends, simulation_event, simulation_motion

    turn = App.Rotation(App.Vector(1, 2, 0.3), 37)
    for kind in ("egg", "ball", "rounded"):
        doc = App.newDocument("Meets")
        if kind == "egg":  # (free-form: undrawn, FreeCAD's own box is that of its control points)
            one = Part.makeSphere(10.0)
            stretch = App.Matrix()
            stretch.scale(1.0, 2.0, 1.4)
            one = one.transformGeometry(stretch)
        elif kind == "ball":
            one = Part.makeSphere(10.0)
        else:
            box = Part.makeBox(20, 20, 20, App.Vector(-10, -10, -10))
            one = box.makeFillet(3.0, box.Edges)
        one.Placement = App.Placement(App.Vector(0, 0, 40), turn if kind != "rounded" else App.Rotation())
        parts = []
        for name, shape in (("One", one), ("Floor", Part.makeBox(60, 60, 5, App.Vector(-30, -30, -5)))):
            body = doc.addObject("PartDesign::Body", name)
            step = body.newObject("PartDesign::Feature", name + "Step")
            step.Shape = shape
            body.Tip = step
            parts.append(body)
        doc.recompute()
        body, floor = parts
        study = sim.create_study(doc, "event")
        sim.add_item(study, "constraint", "fixed", [(floor, "Face1")])
        simulation_motion.set_rigid(study, [body] if kind == "ball" else [])
        held = sim.add_item(study, "constraint", "fixed", [(body, "Face1")])

        def told():
            gap = simulation_event._gap([(body, floor)], math.inf)
            bends = [(b.Name, k, round(size, 6)) for b, _face, size, *_ in simulation_bends.plan(study) for k in (0,)]
            return {
                "the shortest hit": round(simulation_event._shortest_hit(study), 12),
                "how far apart": [round(gap((0.0, 0.0, z)), 6) for z in (0.0, -5.0)],
                "its middle": [
                    [round(c, 6) for c in at]
                    for b, at, _way in simulation_motion.held_whole(held, "fixed", {"x": True}, [(1, 0, 0), (0, 1, 0), (0, 0, 1)]) or []
                    if at is not None
                ],
                "the rounded edges": sorted(bends),
            }

        first = told()
        check(first["the shortest hit"] > 0, "%s: the shortest hit is known" % kind, first)
        true = body.Shape.optimalBoundingBox(False, False).ZMin
        check(first["how far apart"][0] <= true + 1e-6, "%s: never told further apart than it is" % kind, (first, true))
        for detail in DETAILS:
            for b in parts:
                draw(b.Shape, *detail)
            now = told()
            for what in now:
                check(now[what] == first[what], "%s, %s: drawn %s, no change" % (kind, what, detail), (now[what], first[what]))
        App.closeDocument(doc.Name)


def guards():
    """The guards of cuts and patterns take a right step for right, also when the part it was made in has been drawn."""
    from fission180 import cut_guard, pattern_guard, shape_box

    disc = Part.makeCylinder(22.5, 24.0)
    rod = Part.makeCylinder(5.65, 40.0, App.Vector(-20, -5.04, 13.37), App.Vector(1, 0, 0))
    for deviation, degrees in DETAILS:
        base = disc.copy()
        draw(base, deviation, degrees)
        check(shape_box.roomy(base).isInside(App.Vector(-22.5, 0, 13)), "the roomy box holds all of a part drawn at %g" % deviation)
        for what, cut, made in (("cut", True, base.cut(rod)), ("join", False, base.fuse(rod))):
            check(not cut_guard.misplaced(made, base, [rod], cut), "a right %s of a part drawn at %g" % (what, deviation))
            check(not cut_guard.left_wrong(made, [rod], base.BoundBox, cut), "it is all there, %s, %g" % (what, deviation))
        check(pattern_guard._same_place(base.cut(rod).copy(), base.cut(rod)), "one place, drawn at %g or not" % deviation)


def main():
    for part in (same_drawn, saved_before, toolpaths_before, sizes, moving_studies, guards):
        try:
            part()
        except Exception:
            check(False, part.__name__, traceback.format_exc())
    print("\nshape box done %d" % _count[0], flush=True)
