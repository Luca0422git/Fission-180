# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is remembered under a shape's hashCode() (its address in memory) keeps that shape: real FreeCAD, no window;
run by unit/test_shape_caches_freecad.py. Prints "shape caches OK|BAD <what>", last "shape caches done <n> checks".

A shape made after another one was freed can get its address, and with it what was remembered of the old one
(shape_id_check.py). That happens now and then only, so each case looks into what was kept: is the shape in it?
Then no other shape can have its address as long as the entry is there."""

import types

import FreeCAD as App
import Part

V = App.Vector
CHECKS = []
Stand = types.SimpleNamespace


def check(ok, what, detail=""):
    CHECKS.append(bool(ok))
    print("\nshape caches %s %s %s" % ("OK" if ok else "BAD", what, "" if ok else detail), flush=True)


def holds(kept, shape):
    """True when `shape` itself (not a copy, not a face of it) is somewhere in `kept`."""
    from fission180 import shape_id

    if isinstance(kept, shape_id.ShapeId):
        kept = kept.shape
    if isinstance(kept, Part.Shape):
        return kept.isSame(shape)
    if isinstance(kept, dict):
        return holds(list(kept.items()), shape)
    return isinstance(kept, (list, tuple)) and any(holds(one, shape) for one in kept)


def plate(x=5.0, radius=2.0):
    """The same box, counts and volume wherever the hole is."""
    return Part.makeBox(20, 20, 20).cut(Part.makeCylinder(radius, 20, V(x, 10, 0)))


def hole_of(shape):
    return next("Face%d" % k for k, f in enumerate(shape.Faces, 1) if isinstance(f.Surface, Part.Cylinder))


def with_stand_ins(module, names, work):
    was = {name: getattr(module, name) for name in names}
    try:
        for name, fn in names.items():
            setattr(module, name, fn)
        return work()
    finally:
        for name, fn in was.items():
            setattr(module, name, fn)


def simulation_caches(doc):
    from fission180 import simulation as sim

    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = plate()
    sim._local_shape(obj)
    check(holds(sim._LOCAL_SHAPES, obj.Shape), "simulation: a body's local shape")


def simulation_answers(doc):
    """A hole that moves keeps the part's outer size, area, volume and counts. A pin stands in the hole's middle, or
    in the solid: are the contacts said to be another design's?"""
    from fission180 import simulation as sim

    block, pin = (doc.addObject("PartDesign::Body", name) for name in ("Block", "Pin"))
    solid, rod = (body.newObject("PartDesign::Feature", body.Name + "Solid") for body in (block, pin))
    solid.Shape, rod.Shape = plate(), Part.makeCylinder(1.0, 30, V(5, 10, -5))
    block.Tip, pin.Tip = solid, rod
    doc.recompute()
    study, wrong = sim.create_study(doc, "static_stress", None, [block, pin]), 0
    for i in range(300):
        free = bool(i % 2)
        solid.Shape = plate(5.0 if free else 7.0 + (i % 9))
        doc.recompute()
        touching, overlapping, _slight = sim._contact_data(study)
        wrong += bool(touching or overlapping) == free
    check(not wrong, "simulation: 300 designs' own contacts", "%d were another design's" % wrong)


def simulation_more(doc):
    from fission180 import shape_id
    from fission180 import simulation as sim
    from fission180 import simulation_primitives as primitives

    shape, moved = plate(), plate(7.0)
    sim._walls(shape, [shape.getElement(hole_of(shape))])
    check(holds(shape_id._SEEN, shape), "simulation: a body's walls")
    primitives.fit([shape], "cylinder")
    check(holds(primitives._FITS, shape), "simulation: the simple shape that holds a body")
    first, second = shape_id.number("Block", shape), shape_id.number("Block", moved)
    check(first != second, "a number for each shape", (first, second))
    check(shape_id.number("Block", shape) == first, "the same number when Undo brings the shape back")
    for k in range(20):
        shape_id.number("Block", plate(5.0 + 0.1 * k))
    check(len(shape_id._SEEN["Block"]) == shape_id.KEEP, "only the last shapes of a body are kept")
    check(shape_id.number("Block", shape) not in (first, second), "a forgotten shape gets a new number")


def drawing_caches(doc):
    from fission180 import drawing, drawing_cut, drawing_rounds, drawing_threads

    obj = doc.addObject("Part::Feature", "Drawn")
    obj.Shape = plate()
    drawing_rounds._RADII.of(obj)
    held = drawing_rounds._RADII._of[obj.Document.Name][obj.Name][0]
    check(held.isPartner(obj.Shape), "drawing: a part's radii")

    def cut():
        return drawing_cut._made_from(Stand(TypeId="Section"), None, "")

    names = {"_sources": lambda _s: [obj], "uncut_names": lambda _s: [], "hatched": lambda _s: True}
    views = {"_get": lambda _o, _n, default=None: default, "scale_of": lambda _v: 1.0}
    views.update(_view_sources=lambda _v: [obj], _shown_placement=lambda _v, _o: None, is_section=lambda _v: False)
    signs = with_stand_ins(drawing, views, lambda: with_stand_ins(drawing_cut, names, lambda: (cut(), cut())))
    check(holds(signs[0], obj.Shape) and signs[0] == signs[1], "drawing: what a section's lines come from")
    view = Stand(Direction=V(0, 0, 1), XDirection=V(1, 0, 0), HardHidden=False)
    signs = with_stand_ins(drawing, views, lambda: [drawing_threads._made_from(view, []) for _ in range(2)])
    check(holds(signs[0], obj.Shape) and signs[0] == signs[1], "drawing: what a view's thread lines come from")


def drawing_answers(doc):
    """The one that went wrong most often: 1 in 10 rounds were another part's."""
    from fission180 import drawing_rounds

    points = [V(12, 4, 0), V(15, 3, 0), V(16, 5, 0), V(14, 7, 0)]
    curve = Part.BSplineCurve()
    curve.interpolate(points, PeriodicFlag=True)
    free = Part.makeBox(20, 20, 20).cut(Part.Face(Part.Wire(curve.toShape())).extrude(V(0, 0, 20)))
    obj, wrong = doc.addObject("Part::Feature", "Rounds"), 0
    for i in range(300):
        radius = 1 + (i % 37) * 0.05
        obj.Shape = free.cut(Part.makeCylinder(radius, 20, V(5, 14, 0)))
        wrong += not any(abs(r - radius) < 1e-6 for r in drawing_rounds._RADII.of(obj) or [])
    check(not wrong, "drawing: 300 parts' own radii", "%d were another part's" % wrong)


def other_caches(doc):
    from fission180 import draft_walls, form_modify, lattice, rebuild, sketch3d_constrain
    from fission180 import presspull_blends, presspull_core, presspull_local
    from fission180.ai import out_of_date, window_safe

    obj = doc.addObject("Part::Feature", "Part")
    obj.Shape = plate()
    shape = obj.Shape
    draft_walls._wall(shape, hole_of(shape), V(), V(0, 0, 1), 0.05, 20.0)
    check(holds(draft_walls._CACHE, shape), "draft: a wall's part")
    for what, sign in (("form: a body to pull to", form_modify._looks), ("lattice: the body it fills", lattice._stamp)):
        check(holds(sign(obj), shape) and sign(obj) == sign(obj), what)

    line = Stand(Lines=[], PointTies=[], Splines=[])
    model = Stand(outside={"r0": ("surface", None)}, values={})
    names = {"references": lambda _o: [(obj, "Face1")], "texts": lambda _o: []}
    signs = with_stand_ins(
        sketch3d_constrain, names, lambda: [sketch3d_constrain._key(line, [], model) for _ in range(2)])
    check(holds(signs[0], shape) and signs[0] == signs[1], "3D sketch: a face it is held to")

    ref = Stand(Document=doc, Name="Reference", **{rebuild.SHAPE: shape})
    known = with_stand_ins(
        rebuild, {"reference_shape": lambda _r: shape.copy()}, lambda: rebuild._reference_facts(ref, App.Placement()))
    check(holds(known["stamp"], shape), "rebuild: the reference measured")

    step = Stand(TypeId="PartDesign::Fillet", Base=(obj, ["Edge1"]), Radius=30.0, UseAllEdges=False,
                 Document=doc, Name="Fillet")
    limit = out_of_date.largest_blend(step)
    check(limit and holds(out_of_date._LIMITS, shape), "AI: the largest fillet that fits", limit)
    for k in range(40):
        step.Name = "Fillet%d" % k
        out_of_date.largest_blend(step)
    check(len(out_of_date._LIMITS) <= 16, "AI: no more limits kept than allowed", len(out_of_date._LIMITS))

    body = doc.addObject("PartDesign::Body", "Body")
    check(window_safe._looks() == window_safe._looks(), "AI: a design with an empty body is as it was")
    feature = body.newObject("PartDesign::Feature", "Solid")
    feature.Shape = plate()
    body.Tip = feature
    doc.recompute()
    looks = window_safe._looks()
    check(holds(looks, body.Shape) and looks == window_safe._looks(), "AI: how the design looked")

    foreign = plate().getElement("Face1")  # (not a face of the part: only the entry can keep it)
    presspull_core._unmoved(shape, [foreign])
    presspull_local._prepared(shape, [foreign], 1.0)
    presspull_blends._prepared(shape, [foreign])
    for what, kept in (("faces that stay", presspull_core._UNMOVED), ("pieces", presspull_local._KEPT),
                       ("part without rounds", presspull_blends._KEPT)):
        check(holds(kept, shape) and holds(kept, foreign), "press pull: the part and its moved faces (%s)" % what)


def main():
    for case in (simulation_caches, simulation_answers, simulation_more, drawing_caches, drawing_answers, other_caches):
        doc = App.newDocument("ShapeCaches")
        try:
            case(doc)
        except Exception as exc:
            check(False, case.__name__, "%s: %s" % (type(exc).__name__, exc))
        finally:
            App.closeDocument(doc.Name)
    print("\nshape caches done %d checks" % len(CHECKS), flush=True)
