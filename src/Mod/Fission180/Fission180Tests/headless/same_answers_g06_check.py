# SPDX-License-Identifier: LGPL-2.1-or-later
"""Faster code gives the same answers as the code it replaced, in real FreeCAD without a window
(Fission180Tests/unit/test_same_answers_g06_freecad.py runs it).

Each check builds a small design, runs today's (faster) function and a copy of the old one kept
here, and compares what they return: the same objects, in the same order, with the same values.
Where the speed-up is "do less work", the check also counts the work (how often a slow call ran).

Prints "same answers check BAD <what>" for a failure and "same answers check done <n>" at the
end."""

import traceback

import FreeCAD as App

V = App.Vector
COUNT = [0]


def check(name, ok, detail=""):
    COUNT[0] += 1
    if not ok:
        print("[Fission 180] same answers check BAD %s %s" % (name, detail), flush=True)


def new_doc(name):
    return App.newDocument(name)


def close(doc):
    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass


# --- sketch_mode._broken_after (Finish Sketch's message about features it broke) ------------


def _old_broken_after(sketch):
    broken = []
    for obj in sketch.Document.Objects:
        if obj is sketch or sketch not in obj.OutListRecursive:
            continue
        state = list(obj.State)
        if "Invalid" in state or "Error" in state:
            broken.append(obj.Label)
    return broken


def _rectangle(sketch, x0, y0, x1, y1):
    import Part

    pts = [V(x0, y0, 0), V(x1, y0, 0), V(x1, y1, 0), V(x0, y1, 0)]
    return [sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4])) for i in range(4)]


def check_broken_after():
    from fission180 import sketch_mode

    doc = new_doc("SameBroken")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        base = body.newObject("Sketcher::SketchObject", "Base")
        _rectangle(base, 0, 0, 20, 10)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = base
        pad.Length = 5
        hole = body.newObject("Sketcher::SketchObject", "Hole")
        hole.AttachmentSupport = [(pad, "Face6")]
        hole.MapMode = "FlatFace"
        lines = _rectangle(hole, 2, 2, 6, 6)
        pocket = body.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile = hole
        pocket.Length = 2
        other = doc.addObject("Part::Box", "Other")
        doc.recompute()
        for sketch in (base, hole):
            got = sketch_mode._broken_after(sketch)
            check("broken_after nothing broken %s" % sketch.Name, got == [], got)
        # The pocket's profile left open: the pocket and what follows break
        hole.delGeometry(lines[-1])
        doc.recompute()
        for sketch in (base, hole):
            old = _old_broken_after(sketch)
            new = sketch_mode._broken_after(sketch)
            check("broken_after %s" % sketch.Name, new == old, "%r != %r" % (new, old))
        check("broken_after finds the pocket", "Pocket" in sketch_mode._broken_after(hole))
        # The base profile open too: everything after it breaks, in the design's order
        base.delGeometry(0)
        doc.recompute()
        old = _old_broken_after(base)
        new = sketch_mode._broken_after(base)
        check("broken_after base", new == old and len(new) >= 1, "%r != %r" % (new, old))
        check("broken_after other", other.Label not in new)
    finally:
        close(doc)


# --- simulate_actions._contacts_at (Automatic Contacts at a tolerance) ----------------------


def _old_contacts_at(shapes, tolerance):
    rows = []
    for i, (a, sa) in enumerate(shapes):
        box = sa.BoundBox
        box.enlarge(tolerance + 1e-6)
        for b, sb in shapes[i + 1 :]:
            if not box.intersect(sb.BoundBox):
                continue
            try:
                gap = sa.distToShape(sb)[0]
            except Exception:
                continue
            if gap <= tolerance + 1e-9:
                rows.append(
                    {"bodies": [a.Label, b.Label], "type": "bonded", "gap_mm": round(gap, 4)}
                )
    return rows


def check_contacts_at():
    import Part

    from fission180 import bodies
    from fission180.ai.actions import simulate_actions

    doc = new_doc("SameContacts")
    try:
        found = []
        # Boxes in a row with gaps 0, 0.3, 0.8 and 2 mm, a box far away and one touching two
        x = 0.0
        for i, gap in enumerate((0.0, 0.3, 0.8, 2.0)):
            box = doc.addObject("Part::Feature", "B%d" % i)
            box.Shape = Part.makeBox(10, 10, 10, V(x, 0, 0))
            found.append(box)
            x += 10 + gap
        far = doc.addObject("Part::Feature", "Far")
        far.Shape = Part.makeBox(5, 5, 5, V(200, 200, 200))
        found.append(far)
        top = doc.addObject("Part::Feature", "Top")
        top.Shape = Part.makeCylinder(4, 3, V(10, 5, 10.2))
        found.append(top)
        doc.recompute()

        class FakeSim:
            def study_bodies(self, _study):
                return list(found)

            def contact_options(self, _study, _a, _b):
                return {"type": "bonded", "friction": 0.0}  # (the study's automatic type)

        keep = simulate_actions._sim
        simulate_actions._sim = lambda: FakeSim()
        try:
            shapes = [(b, bodies.global_shape(b, copy=False)) for b in found]
            for tolerance in (0.0, 0.25, 0.5, 1.0, 5.0, 500.0):
                old = _old_contacts_at(shapes, tolerance)
                new = simulate_actions._contacts_at(None, tolerance)
                check("contacts_at %s" % tolerance, new == old, "%r != %r" % (new, old))
                if tolerance == 1.0:
                    check("contacts_at finds the near pairs", len(new) >= 4, new)
        finally:
            simulate_actions._sim = keep
    finally:
        close(doc)


# --- pattern: patterns of bodies found by type (settle after every recompute) ---------------


def _cube_body(doc, name, x, y, size=10.0):
    body = doc.addObject("PartDesign::Body", name)
    box = body.newObject("PartDesign::AdditiveBox", name + "Box")
    box.Length = box.Width = box.Height = size
    box.Placement = App.Placement(V(x, y, 0), App.Rotation())
    return body


def _origin(body, role):
    for feature in body.Origin.OriginFeatures:
        if getattr(feature, "Role", "") == role:
            return feature
    raise RuntimeError("no %s" % role)


def check_body_patterns_found():
    from fission180 import pattern

    doc = new_doc("SamePatterns")
    try:
        a = _cube_body(doc, "A", 0, 0)
        b = _cube_body(doc, "B", 0, 20)
        doc.recompute()
        plain = doc.addObject("Part::FeaturePython", "PlainPython")  # not a pattern
        rect = pattern.build(
            "rectangular",
            {
                "pattern_type": "bodies",
                "objects": [(a, ""), (b, "")],
                "direction": (_origin(a, "X_Axis"), ""),
                "quantity": 3,
                "distance": 15.0,
                "distribution": "spacing",
            },
        )
        doc.recompute()
        circ = pattern.build(
            "circular",
            {
                "pattern_type": "bodies",
                "objects": [(a, "")],
                "axis": (_origin(a, "Z_Axis"), ""),
                "quantity": 4,
                "circular_type": "full",
            },
        )
        doc.recompute()
        old = [o.Name for o in doc.Objects if pattern.is_body_pattern(o)]
        new = [o.Name for o in pattern._copy_typed(doc) if pattern.is_body_pattern(o)]
        check("body patterns found", new == old, "%r != %r" % (new, old))
        check("body patterns both", new == [rect.Name, circ.Name], new)
        check("body patterns plain", plain.Name not in new)
        check(
            "body patterns fewer objects",
            len(pattern._copy_typed(doc)) < len(doc.Objects),
            (len(pattern._copy_typed(doc)), len(doc.Objects)),
        )
        check("resolve_sources steady", pattern.resolve_sources(doc) is False)
        check("follow_counts steady", pattern.follow_counts(doc) is False)
    finally:
        close(doc)


# --- pattern: copies of a pattern of bodies (each copy body bakes only its own) -------------


def _old_body_copy_shapes(definition):
    import Part

    from fission180 import pattern

    kind = pattern.kind_of(definition)
    options = pattern.read_body_pattern(definition)
    sources = pattern.source_bodies(definition)
    shapes = []
    for index in range(len(sources)):
        step = pattern.source_step_at(definition, index)
        shapes.append(pattern._source_shape(step) if step is not None else None)
    shapes = [s if s is not None and not s.isNull() else None for s in shapes]
    if all(s is None for s in shapes):
        return []
    frame = next((b for b in sources if b is not None), None)
    place = frame.getGlobalPlacement() if frame is not None else App.Placement()
    locals_ = []
    for shape in shapes:
        if shape is None:
            continue
        local = shape.copy()
        local.transformShape(place.inverse().toMatrix(), True)
        locals_.append(local)
    center = Part.makeCompound(locals_).BoundBox.Center if kind == "path" else None
    moves = pattern.placements(kind, options, [(local, "add") for local in locals_], center)
    copies = []
    for move in moves:
        for shape in shapes:
            if shape is None:
                copies.append(None)
            elif isinstance(move, tuple):
                _tag, point, normal = move
                copies.append(shape.mirror(place.multVec(point), place.Rotation.multVec(normal)))
            else:
                whole = place.multiply(move).multiply(place.inverse())
                copy = shape.copy()
                copy.transformShape(whole.toMatrix(), True)
                copies.append(copy)
    return copies


def _old_computed_copies(definition):
    from fission180 import pattern

    try:
        state = set(definition.State)
        shape = definition.Shape
        complete = all(
            pattern.source_step_at(definition, i) is not None
            for i in range(pattern.source_count(definition))
        )
        if complete and not shape.isNull() and not state & {"Touched", "Invalid", "Error"}:
            children = [pattern._baked(c) for c in shape.childShapes()]
            if children:
                return children
    except Exception:
        pass
    return _old_body_copy_shapes(definition)


def _shape_key(shape):
    """What must be equal between two copies made the old and the new way."""
    if shape is None:
        return None
    box = shape.BoundBox
    return (
        shape.ShapeType,
        round(shape.Volume, 6) if shape.Solids else round(shape.Area, 6),
        tuple(round(v, 6) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)),
        tuple(round(v, 6) for v in shape.Placement.Base) + tuple(shape.Placement.Rotation.Q),
        len(shape.Faces),
        tuple(tuple(round(c, 6) for c in v.Point) for v in shape.Vertexes),
        tuple(sorted(shape.ElementMap.items())),
    )


def _same_shapes(name, new, old):
    check(name + " count", len(new) == len(old), (len(new), len(old)))
    for i, (a, b) in enumerate(zip(new, old)):
        ka, kb = _shape_key(a), _shape_key(b)
        check("%s copy %d" % (name, i), ka == kb, "%s != %s" % (str(ka)[:300], str(kb)[:300]))


def _filleted_body(doc, name, x, y):
    """A body with a fillet and a hole: a shape with a real element map."""
    body = _cube_body(doc, name, x, y, 12.0)
    doc.recompute()
    fillet = body.newObject("PartDesign::Fillet", name + "Fillet")
    fillet.Base = (body.Group[-2], ["Edge1", "Edge3"])
    fillet.Radius = 2.0
    cyl = body.newObject("PartDesign::SubtractiveCylinder", name + "Hole")
    cyl.Radius = 2.0
    cyl.Height = 30.0
    cyl.Placement = App.Placement(V(x + 6, y + 6, -5), App.Rotation())
    doc.recompute()
    return body


def check_body_pattern_copies():
    import Part

    from fission180 import pattern

    doc = new_doc("SameBodyCopies")
    try:
        a = _filleted_body(doc, "A", 0, 0)
        b = _cube_body(doc, "B", 0, 30)
        doc.recompute()
        check("pattern source has an element map", len(a.Shape.ElementMap) > 0)
        line = doc.addObject("Part::Feature", "PathLine")
        line.Shape = Part.makePolygon([V(0, -20, 0), V(80, -20, 0), V(120, 20, 0)])
        doc.recompute()
        made = {}
        made["rectangular"] = pattern.build(
            "rectangular",
            {
                "pattern_type": "bodies",
                "objects": [(a, ""), (b, "")],
                "direction": (_origin(a, "X_Axis"), ""),
                "quantity": 4,
                "distance": 20.0,
                "distribution": "spacing",
            },
        )
        doc.recompute()
        made["circular"] = pattern.build(
            "circular",
            {
                "pattern_type": "bodies",
                "objects": [(a, "")],
                "axis": (_origin(a, "Z_Axis"), ""),
                "quantity": 3,
                "circular_type": "full",
            },
        )
        doc.recompute()
        made["mirror"] = pattern.build(
            "mirror",
            {
                "pattern_type": "bodies",
                "operation": "new_body",
                "objects": [(a, ""), (b, "")],
                "plane": (_origin(a, "YZ_Plane"), ""),
            },
        )
        doc.recompute()
        made["path"] = pattern.build(
            "path",
            {
                "pattern_type": "bodies",
                "objects": [(b, "")],
                "path": (line, "Edge1"),
                "quantity": 3,
                "distance": 15.0,
                "distribution": "spacing",
            },
        )
        doc.recompute()
        for kind, feature in made.items():
            check("pattern %s built" % kind, "Invalid" not in feature.State, feature.State)
            old = _old_body_copy_shapes(feature)
            _same_shapes("body_copy_shapes %s" % kind, pattern.body_copy_shapes(feature), old)
            check(
                "copy count %s" % kind,
                pattern._copy_count(feature) == len(old) and len(old) > 0,
                (pattern._copy_count(feature), len(old)),
            )
            olds = _old_computed_copies(feature)
            for index in range(len(olds) + 1):
                count, copy = pattern._computed_copy(feature, index)
                check("computed copy %s %d count" % (kind, index), count == len(olds))
                want = olds[index] if index < len(olds) else None
                check(
                    "computed copy %s %d" % (kind, index),
                    _shape_key(copy) == _shape_key(want),
                )
            # Each copy body as the pattern made it
            for copy_obj in pattern._copies_of(feature):
                want = olds[copy_obj.Index]
                body = pattern._body_of_copy(copy_obj)
                check(
                    "copy body %s %d" % (kind, copy_obj.Index),
                    body is not None
                    and round(body.Shape.Volume, 6) == round(want.Volume, 6)
                    and body.Shape.BoundBox.isInside(want.BoundBox.Center),
                )

        # One rebuild after a change to A: each copy bakes its own copy only (was N x N)
        rect = made["rectangular"]
        copies = len(pattern._copies_of(rect)) + len(pattern._copies_of(made["circular"]))
        copies += len(pattern._copies_of(made["mirror"]))
        baked = [0]
        keep = pattern._baked

        def counting(shape):
            baked[0] += 1
            return keep(shape)

        pattern._baked = counting
        try:
            a.Group[0].Length = 13.0
            doc.recompute()
        finally:
            pattern._baked = keep
        check("one bake per copy body", baked[0] == copies, (baked[0], copies))
        for kind, feature in made.items():
            olds = _old_computed_copies(feature)
            for copy_obj in pattern._copies_of(feature):
                want = olds[copy_obj.Index]
                body = pattern._body_of_copy(copy_obj)
                check(
                    "copy body follows %s %d" % (kind, copy_obj.Index),
                    body is not None and round(body.Shape.Volume, 6) == round(want.Volume, 6),
                )

        # A copied body deleted: its places stay (None), the count is the same
        doc.removeObject(b.Name)  # (the body only: its features stay, as in a plain delete)
        doc.recompute()
        for kind in ("rectangular", "mirror", "path"):
            feature = made[kind]
            old = _old_body_copy_shapes(feature)
            _same_shapes("deleted body %s" % kind, pattern.body_copy_shapes(feature), old)
            check(
                "deleted body count %s" % kind,
                pattern._copy_count(feature) == len(old),
                (pattern._copy_count(feature), len(old)),
            )
            olds = _old_computed_copies(feature)
            for index in range(len(olds)):
                count, copy = pattern._computed_copy(feature, index)
                check(
                    "deleted body computed %s %d" % (kind, index),
                    count == len(olds) and _shape_key(copy) == _shape_key(olds[index]),
                )
    finally:
        close(doc)


# --- scale: counts instead of lists; the step takes the dialog's trial part ------------------


def _old_keep_names(shape, result):
    try:
        if (
            len(result.Faces) == len(shape.Faces)
            and len(result.Edges) == len(shape.Edges)
            and len(result.Vertexes) == len(shape.Vertexes)
        ):
            names = shape.ElementMap
            if names:
                result.ElementMap = names
                result.Tag = shape.Tag
    except Exception:
        pass


def _named_key(shape):
    return _shape_key(shape) + (shape.Tag,)


def check_scale():
    import Part

    from fission180 import scale

    doc = new_doc("SameScale")
    try:
        body = _filleted_body(doc, "Plate", 0, 0)
        tip = body.Tip
        shapes = [tip.Shape, Part.makeBox(5, 6, 7), Part.makeBox(5, 6, 7).Faces[0]]
        for i, shape in enumerate(shapes):
            for factors in ((2.0, 2.0, 2.0), (1.0, 1.5, 0.5)):
                point = V(1, 2, 3)
                new = scale.scaled(shape, point, factors)
                keep = scale._keep_names
                scale._keep_names = _old_keep_names
                try:
                    old = scale.scaled(shape, point, factors)
                finally:
                    scale._keep_names = keep
                check(
                    "scaled %d %s" % (i, factors),
                    _named_key(new) == _named_key(old),
                    "%s != %s" % (str(_named_key(new))[:200], str(_named_key(old))[:200]),
                )
        # A part with no faces is refused with the same message
        try:
            scale.scaled(Part.makeLine(V(0, 0, 0), V(1, 0, 0)), V(), (2.0, 2.0, 2.0))
            check("scaled no faces refused", False)
        except scale.ScaleError as exc:
            check("scaled no faces refused", "Make a solid or a surface first" in str(exc))

        # The dialog's trial part, then the step's recompute with the same inputs. The step's
        # shape is compared with the one the step builds itself (recomputed with no trial):
        # FreeCAD tags a feature's names with the feature, so compare step with step.
        calls = [0]
        real = scale.scaled

        def counting(*args):
            calls[0] += 1
            return real(*args)

        def rebuilt_alone():
            scale._TRIAL.clear()
            step.touch()
            doc.recompute()
            return _named_key(step.Shape)

        step = scale.make(body, tip, None, {"uniform": True, "factor": 1.5})
        doc.recompute()
        check("scale step built", "Invalid" not in step.State and step.Shape.Volume > 0)
        scale._TRIAL.clear()
        scale.scaled = counting
        try:
            for factor, point_ref in ((2.0, None), (0.5, None), (0.75, (tip, "Vertex1"))):
                options = {"uniform": True, "factor": factor}
                calls[0] = 0
                scale.trial(tip.Shape, point_ref, options)
                scale.apply(step, tip, point_ref, options)
                doc.recompute()
                check("trial part taken %s" % factor, calls[0] == 1, calls[0])
                check("trial part given up %s" % factor, not scale._TRIAL)
                taken = _named_key(step.Shape)
                alone = rebuilt_alone()
                check(
                    "trial part as built %s" % factor,
                    taken == alone,
                    "%s != %s" % (str(taken)[-300:], str(alone)[-300:]),
                )
            # A trial with other factors than the step's: the step builds its own
            options = {"uniform": True, "factor": 3.0}
            calls[0] = 0
            scale.trial(tip.Shape, None, {"uniform": True, "factor": 2.5})
            scale.apply(step, tip, None, options)
            doc.recompute()
            check("other trial not taken", calls[0] == 2, calls[0])
            check("other trial kept", bool(scale._TRIAL))
            taken = _named_key(step.Shape)
            check("other trial step as built", taken == rebuilt_alone())
            # The part before it changed after the trial: the step builds its own
            options = {"uniform": True, "factor": 1.25}
            scale.trial(tip.Shape, None, options)
            tip.Radius = 1.5
            scale.apply(step, tip, None, options)
            calls[0] = 0
            doc.recompute()
            check("changed part trial not taken", calls[0] == 1, calls[0])
            taken = _named_key(step.Shape)
            check("changed part step as built", taken == rebuilt_alone())
        finally:
            scale.scaled = real
            scale._TRIAL.clear()
    finally:
        close(doc)


# --- decal: the body's volume and middle, weighed once per shape ----------------------------


def _old_mass(shape):
    try:
        solids = list(shape.Solids)
        total = sum(s.Volume for s in solids)
        if not solids or total <= 1e-12:
            return None
        middle = App.Vector()
        for s in solids:
            middle = middle + s.CenterOfMass * (s.Volume / total)
        return total, middle
    except Exception:
        return None


def _mass_key(mass):
    return None if mass is None else (mass[0], tuple(mass[1]))


def check_decal_mass():
    import Part

    from fission180 import decal

    doc = new_doc("SameDecalMass")
    try:
        body = _filleted_body(doc, "Holder", 0, 0)
        two = Part.makeCompound([Part.makeBox(4, 5, 6), Part.makeSphere(3, V(20, 0, 0))])
        moved = body.Shape.copy()
        moved.Placement = App.Placement(V(5, 0, 0), App.Rotation(V(0, 0, 1), 30))
        shapes = [body.Shape, two, moved, Part.makeBox(1, 2, 3).Faces[0], Part.Shape()]
        weighed = [0]
        real = decal._weigh

        def counting(shape):
            weighed[0] += 1
            return real(shape)

        decal._MASSES[:] = []
        decal._weigh = counting
        try:
            for i, shape in enumerate(shapes):
                old = _mass_key(_old_mass(shape))
                first = _mass_key(decal._mass(shape))
                check("mass %d" % i, first == old, "%r != %r" % (first, old))
            # Read again (a new read of the body's shape too): the kept values, not weighed
            weighed[0] = 0
            again = [body.Shape, two, moved]
            for i, shape in enumerate(again):
                got = decal._mass(shape)
                check("mass kept %d" % i, _mass_key(got) == _mass_key(_old_mass(shape)))
                got[1].x += 1000.0  # a caller changing the middle changes nothing kept
            check("mass not weighed again", weighed[0] == 0, weighed[0])
            check("mass kept unchanged", _mass_key(decal._mass(two)) == _mass_key(_old_mass(two)))
            # The body moved (same geometry, another place): weighed again
            body.Placement = App.Placement(V(0, 0, 7), App.Rotation())
            doc.recompute()
            weighed[0] = 0
            got = _mass_key(decal._mass(body.Shape))
            check("mass moved body", got == _mass_key(_old_mass(body.Shape)) and weighed[0] == 1)
        finally:
            decal._weigh = real
            decal._MASSES[:] = []
    finally:
        close(doc)


# --- follow.find: the lost element measured once ---------------------------------------------


def _old_find(shape, element, fuzzy=True):
    from fission180 import follow as F

    kind = F._kind(element)
    candidates = {"Face": shape.Faces, "Edge": shape.Edges, "Vertex": shape.Vertexes}.get(kind, [])
    for i, other in enumerate(candidates, start=1):
        if F.same(element, other):
            return "%s%d" % (kind, i)
    if not fuzzy:
        return None
    surface = F._surface(element)
    direction = F._direction(element)
    size = F._size(element)
    center = F._center(element)
    best = None
    for i, other in enumerate(candidates, start=1):
        if F._surface(other) != surface:
            continue
        if direction is not None:
            other_dir = F._direction(other)
            if other_dir is None:
                continue
            dot = direction.dot(other_dir)
            if kind == "Face" and surface == "Plane":
                if dot < 1.0 - 1e-6:
                    continue
            elif abs(dot) < 1.0 - 1e-6:
                continue
        if size > 0:
            ratio = F._size(other) / size
            if ratio < 0.2 or ratio > 5.0:
                continue
        distance = (F._center(other) - center).Length
        if best is None or distance < best[0] - 1e-9:
            best = (distance, i)
    return "%s%d" % (kind, best[1]) if best is not None else None


def check_follow_find():
    import random

    import Part

    from fission180 import follow

    # A plate with pockets, round holes and fillets; and the same plate drilled again, moved
    # and scaled non-uniformly (B-spline faces that are flat)
    plate = Part.makeBox(120, 80, 12)
    cuts = [
        Part.makeBox(10, 8, 8, V(8 + i * 18, 8 + j * 20, 5)) for i in range(6) for j in range(3)
    ]
    cuts += [Part.makeCylinder(2.5, 20, V(10 + i * 25, 72, -2)) for i in range(4)]
    plate = plate.cut(Part.makeCompound(cuts)).removeSplitter()
    plate = plate.makeFillet(1.0, [e for e in plate.Edges if abs(e.Length - 12.0) < 1e-6][:4])
    thicker = Part.makeBox(120, 80, 13).cut(Part.makeCompound(cuts)).removeSplitter()
    stretched = plate.transformGeometry(App.Matrix(1.2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0.9, 0))
    random.seed(7)
    picks = []
    for kind, items in (("Face", plate.Faces), ("Edge", plate.Edges), ("Vertex", plate.Vertexes)):
        picks += [items[i].copy() for i in random.sample(range(len(items)), min(8, len(items)))]
    moved = []
    for element in picks:
        m = element.copy()
        m.translate(V(0.013, 0.0, 0.0))
        moved.append(m)
        far = element.copy()
        far.translate(V(3.0, -2.0, 1.0))
        moved.append(far)
    for target_name, target in (("plate", plate), ("thicker", thicker), ("stretched", stretched)):
        for n, element in enumerate(picks + moved):
            for fuzzy in (True, False):
                old = _old_find(target, element, fuzzy)
                new = follow.find(target, element, fuzzy)
                check(
                    "find %s %d %s" % (target_name, n, fuzzy),
                    new == old,
                    "%r != %r" % (new, old),
                )
    # A kind find() does not look for, and an empty shape
    check("find a solid", follow.find(plate, plate.Solids[0]) is None)
    check(
        "find in nothing", follow.find(Part.Shape(), picks[0]) == _old_find(Part.Shape(), picks[0])
    )


# --- sketch_dimension_tool.dimension_at: the sketch's lists read once ------------------------


def _old_dimension_at(session, pos):
    import math

    from fission180 import sketch_dimension_tool as t

    sketch = session.sketch
    best = None
    try:
        px, py = float(pos.x()), float(pos.y())
    except Exception:
        return None
    placement = sketch.getGlobalPlacement()
    gl, view = session.gl, session.view
    ratio = gl.devicePixelRatioF() or 1.0

    def pixel(p):
        x, y = view.getPointOnViewport(placement.multVec(App.Vector(p[0], p[1], 0)))
        return x / ratio, gl.height() - y / ratio

    for index, c in enumerate(sketch.Constraints):
        if c.Type in ("Radius", "Diameter"):
            try:
                from fission180 import sketch_mode

                where = sketch_mode.label_point(sketch, index)
                g = sketch.Geometry[c.First]
                spot = (where.x, where.y)
                pair = ((g.Center.x, g.Center.y), spot)
            except Exception:
                continue
        else:
            spot = t.label_point(sketch, index)
            pair = t.measured_points(sketch, index)
        if spot is None or pair is None:
            continue
        p1, p2 = t.core.level_stretch(c.Type, pair[0], pair[1])
        try:
            cx, cy = pixel(spot)
            ax, ay = pixel(p1)
            bx, by = pixel(p2)
        except Exception:
            continue
        ux, uy = bx - ax, by - ay
        n = math.hypot(ux, uy)
        if n < 1e-6:
            continue
        ux, uy = ux / n, uy / n
        text = t._fmt(abs(c.Value))
        half = max(12.0, len(text) * t.CHAR_PIXELS / 2.0 + 4.0)
        along = (px - cx) * ux + (py - cy) * uy
        across = abs(-(px - cx) * uy + (py - cy) * ux)
        if abs(along) <= half and across <= t.HIT_PIXELS:
            score = across + abs(along) * 0.1
            if best is None or score < best[0]:
                best = (score, index)
    return best[1] if best else None


def _dimensioned_sketch(doc):
    """A sketch with every kind of dimension a double-click can hit: a line's length,
    horizontal / vertical / aligned distances between points, a point to a line, from the
    origin, to a projected edge, radius and diameter (circle and arc), and an angle."""
    import Part
    import Sketcher

    box = doc.addObject("Part::Box", "Edges")
    box.Placement = App.Placement(V(60, -40, 0), App.Rotation())
    doc.recompute()
    sk = doc.addObject("Sketcher::SketchObject", "Dims")
    g = sk.addGeometry
    line = g(Part.LineSegment(V(0, 0, 0), V(30, 10, 0)))
    up = g(Part.LineSegment(V(40, 0, 0), V(40, 25, 0)))
    slant = g(Part.LineSegment(V(-10, 20, 0), V(5, 45, 0)))
    circle = g(Part.Circle(V(-30, -20, 0), V(0, 0, 1), 6))
    arc = g(Part.ArcOfCircle(Part.Circle(V(20, -30, 0), V(0, 0, 1), 9), 0.3, 2.4))
    point = g(Part.Point(V(-20, 30, 0)))
    ellipse = g(Part.Ellipse(V(0, -50, 0), 12, 5))
    sk.addExternal(box.Name, "Edge1")
    C = Sketcher.Constraint
    cons = [
        C("Distance", line, 36.0),
        C("DistanceX", line, 1, up, 1, 40.0),
        C("DistanceY", up, 1, up, 2, 25.0),
        C("Distance", slant, 1, slant, 2, 29.15),
        C("Distance", point, 1, line, 9.0),
        C("DistanceX", -1, 1, circle, 3, -30.0),
        C("DistanceY", -1, 1, point, 1, 30.0),
        C("Distance", line, 2, -3, 1, 40.0),
        C("Radius", circle, 6.0),
        C("Diameter", arc, 18.0),
        C("Angle", line, up, 1.2),
        C("Distance", ellipse, 3, arc, 3, 30.0),
        C("DistanceX", -3, 1, -3, 2, 10.0),
    ]
    for c in cons:
        try:
            index = sk.addConstraint(c)
            sk.setDriving(index, False)  # a reference: nothing moves when solved
        except Exception:
            pass
    for i, c in enumerate(sk.Constraints):
        try:
            sk.setLabelDistance(i, 3.0 + i)
            sk.setLabelPosition(i, (i % 5) - 2.0)
        except Exception:
            pass
    doc.recompute()
    return sk


def check_dimension_at():
    from fission180 import sketch_dimension_tool as t
    from fission180 import sketch_mode

    doc = new_doc("SameDimensionAt")
    try:
        sk = _dimensioned_sketch(doc)
        check("dimensions made", len(sk.Constraints) >= 12, len(sk.Constraints))
        once = t._ReadOnce(sk)
        for i in range(len(sk.Constraints)):
            check("label_point %d" % i, t.label_point(once, i) == t.label_point(sk, i))
            check("measured_points %d" % i, t.measured_points(once, i) == t.measured_points(sk, i))
            a, b = sketch_mode.label_point(once, i), sketch_mode.label_point(sk, i)
            check(
                "sketch_mode.label_point %d" % i,
                (a is None and b is None) or (a is not None and b is not None and a == b),
                (a, b),
            )

        class GL:
            def devicePixelRatioF(self):
                return 1.0

            def height(self):
                return 1200

        class View:
            def __init__(self, zoom, turn):
                self.zoom, self.turn = zoom, App.Rotation(V(0, 0, 1), turn)

            def getPointOnViewport(self, p):
                q = self.turn.multVec(p)
                return (q.x * self.zoom + 600, q.y * self.zoom + 600)

        class Pos:
            def __init__(self, x, y):
                self._x, self._y = x, y

            def x(self):
                return self._x

            def y(self):
                return self._y

        class Session:
            pass

        hits = 0
        for zoom, turn in ((6.0, 0.0), (2.5, 35.0)):
            session = Session()
            session.sketch, session.gl, session.view = sk, GL(), View(zoom, turn)
            for x in range(0, 1200, 9):
                for y in range(0, 1200, 9):
                    old = _old_dimension_at(session, Pos(x, y))
                    new = t.dimension_at(session, Pos(x, y))
                    if old is not None:
                        hits += 1
                    if new != old:
                        check("dimension_at %s %s %d %d" % (zoom, turn, x, y), False, (new, old))
        check("dimension_at same answers", True)
        check("dimension_at hits dimensions", hits > 50, hits)
    finally:
        close(doc)


# --- timeline_hover.made_by: each face read once, compared at its place first ----------------


def _old_made_by(obj):
    from fission180 import timeline_hover as th

    try:
        shape = obj.Shape
        if shape.isNull():
            return []
        base = getattr(obj, "BaseFeature", None)
        base_faces = [] if base is None or base.Shape.isNull() else base.Shape.Faces
    except Exception:
        return []
    found = []
    for face in shape.Faces:
        if not any(th._same_surface(face, old) for old in base_faces):
            found.append(face)
    return found


def _face_numbers(shape, faces):
    all_faces = shape.Faces
    out = []
    for face in faces:
        out.append(next((i for i, f in enumerate(all_faces) if f.isSame(face)), None))
    return out


class _Step:
    """Stands in for a step: made_by reads only Shape and BaseFeature."""

    def __init__(self, shape, base=None):
        self.Shape, self.BaseFeature = shape, base


HOVER_MODELS = (
    "blend_fillet_boss_feature",
    "blend_chamfer_angle",
    "bracket_inner_fillet",
    "chamfer_top_edges",
    "edit_extrude_then_shell",
    "edit_width_after_fillet_and_hole",
    "extrude_taper_cut",
    "extrude_thin_tube",
    "extrude_to_cylinder_face",
    "comp_pattern_circular_6",
    "book_thread_m6_in_6mm_hole",
    "hole_countersink",
    "hole_taper_npt",
    "modify2_draft_fixed_two_side",
    "emboss_cylinder_rect",
    "fillet2_full_round_rib",
    "direct_silhouette_body_sphere",
    "pattern_rect_hole_grid_fusion",
)


def _hover_cases():
    """(name, step) pairs: a plate with 360 holes and bosses on it, round and free-form
    surfaces, and every step with a base of some golden models."""
    import Part

    plate = Part.makeBox(190, 210, 5)
    holes = [
        Part.makeCylinder(3, 5, V(5 + i * 10, 5 + j * 10, 0)) for i in range(18) for j in range(20)
    ]
    base = plate.cut(Part.makeCompound(holes))
    extra = [Part.makeBox(4, 4, 3, V(2 + i * 20, 200, 5)) for i in range(9)]
    yield "plate", _Step(base.fuse(Part.makeCompound(extra)).removeSplitter(), _Step(base))
    block = Part.makeBox(40, 40, 20)
    round_ = block.fuse(Part.makeSphere(8, V(20, 20, 20))).fuse(
        Part.makeCone(6, 2, 10, V(5, 5, 20))
    )
    round_ = round_.fuse(Part.makeTorus(10, 2, V(20, 20, 0))).removeSplitter()
    yield "round", _Step(round_, _Step(block))
    yield "round back", _Step(block.cut(Part.makeSphere(8, V(20, 20, 20))), _Step(round_))
    wire1 = Part.makePolygon([V(0, 0, 0), V(30, 0, 0), V(30, 30, 0), V(0, 30, 0), V(0, 0, 0)])
    wire2 = Part.Wire(Part.makeCircle(10, V(15, 15, 25)))
    loft = Part.makeLoft([wire1, wire2], True)
    lofted = block.fuse(loft.translated(V(5, 5, 20))).removeSplitter()
    yield "loft", _Step(lofted, _Step(block))
    yield "loft on loft", _Step(lofted.cut(Part.makeBox(5, 5, 50, V(18, 18, 0))), _Step(lofted))
    yield "no base", _Step(block)
    yield "null", _Step(Part.Shape(), _Step(block))

    from Fission180Tests.golden import runner
    from Fission180Tests.golden.builder import Builder

    for model in runner.load_models():
        if model["id"] not in HOVER_MODELS:
            continue
        doc = App.newDocument("hover_" + model["id"])
        try:
            builder = Builder(doc)
            for step in model["steps"]:
                if step["op"] != "check":
                    builder.run(step)
        except Exception as exc:
            check("hover model %s built" % model["id"], False, exc)
        for d in {doc, getattr(builder, "doc", doc)}:
            for obj in d.Objects:
                if "BaseFeature" in obj.PropertiesList:
                    yield "%s %s" % (model["id"], obj.Name), obj
        for d in {doc, getattr(builder, "doc", doc)}:
            close(d)


def check_made_by():
    from fission180 import timeline_hover as th

    steps = 0
    lit = 0
    for name, step in _hover_cases():
        try:
            old = _face_numbers(step.Shape, _old_made_by(step)) if not step.Shape.isNull() else []
        except Exception as exc:
            old = "raised %s" % type(exc).__name__
        try:
            new = th.made_by(step)
            new = _face_numbers(step.Shape, new) if not step.Shape.isNull() else []
        except Exception as exc:
            new = "raised %s" % type(exc).__name__
        check("made_by %s" % name, new == old, "%s != %s" % (str(new)[:300], str(old)[:300]))
        steps += 1
        lit += len(old) if isinstance(old, list) else 0
    check("made_by steps compared", steps > 60, steps)
    check("made_by faces lit", lit > 100, lit)


def _box_of(points):
    xs, ys, zs = zip(*((p[0], p[1], p[2]) for p in points))
    return tuple(round(f(c), 3) for f in (min, max) for c in (xs, ys, zs))


def _stored_triangles(shape):
    copy = shape.copy(True, True)  # keeps a stored mesh; a coarse request reuses a finer one
    return sum(len(f.tessellate(1000.0)[1]) for f in copy.Faces)


def check_hover_mesh_not_stored():
    """Lighting up a step's faces meshes copies of them: the design's own shape keeps the
    mesh it had (a 0.1 mm mesh of a detailed part stayed on it until the view re-meshed)."""
    import Part
    from pivy import coin

    import MeshPart

    from fission180 import hover_ghost
    from fission180 import surface_analysis as sa
    from fission180 import timeline_hover as th

    doc = new_doc("SameHoverMesh")
    try:
        plate = Part.makeBox(120, 120, 6)
        holes = [
            Part.makeCylinder(2, 6, V(6 + i * 12, 6 + j * 12, 0))
            for i in range(9)
            for j in range(9)
        ]
        base = doc.addObject("Part::Feature", "Base")
        base.Shape = plate.cut(Part.makeCompound(holes))
        step = doc.addObject("Part::Feature", "Step")
        step.Shape = base.Shape.fuse(Part.makeCylinder(10, 8, V(60, 60, 6))).removeSplitter()
        doc.recompute()
        before = _stored_triangles(step.Shape)
        faces = th.made_by(_Step(step.Shape, base))
        check("hover mesh faces lit", len(faces) >= 2, len(faces))
        root = coin.SoSeparator()
        th.HoverLook._faces(coin, root, faces)
        check("hover mesh drawn", root.getNumChildren() == 3, root.getNumChildren())
        coords = root.getChild(1)
        made = len(sum((sa.drawn_mesh(f.copy(False), 0.1)[0] for f in faces), []))
        check("hover mesh points", coords.point.getNum() == made, (coords.point.getNum(), made))
        after = _stored_triangles(step.Shape)
        check("hover mesh not stored", after == before, (before, after))
        # A part that is drawn is lit up, and its ghost made, with the triangles it is drawn with (a
        # finer mesh of its own for each: seconds on a detailed part)
        whole = step.Shape
        MeshPart.meshFromShape(Shape=whole, LinearDeflection=1.0, AngularDeflection=0.5, Relative=False)
        shown = sum(f.countTriangles() for f in whole.Faces)
        root = coin.SoSeparator()
        lit = th.made_by(_Step(whole, base))
        th.HoverLook._faces(coin, root, lit)
        count = root.getChild(2).coordIndex.getNum() // 4
        check("hover: a drawn part's own triangles", count == sum(f.countTriangles() for f in lit), count)
        points, triangles = hover_ghost._faces(whole.copy(False, True))
        check("ghost: a drawn part's own triangles", len(triangles) == shown, (len(triangles), shown))
        check("ghost: at its place", _box_of(points) == _box_of(sa.drawn_shape(whole, 1.0)[0]))
        # one that is hidden and was never drawn: made as the view would, where it stands
        far = Part.makeCylinder(10, 8, V(300, 0, 0))
        points, triangles = sa.drawn_shape(far, 0.1)
        box = _box_of(points)
        check("ghost: of a part never drawn", triangles and box[0] > 289 and box[3] < 311, box)
        finer = len(far.copy(False).tessellate(0.1)[1])  # (what it was made with before)
        check("ghost: not finer than drawn", len(triangles) < 0.7 * finer, (len(triangles), finer))
    finally:
        close(doc)


# --- rebuild._merge: each piece's faces listed once ------------------------------------------


def _old_merge(pairs):
    from fission180 import rebuild

    def touch(a, box_a, b, box_b):
        if not rebuild._boxes_near(box_a, box_b, 1e-7):
            return False
        try:
            for fa in a.Faces:
                for fb in b.Faces:
                    if fa.isSame(fb):
                        return True
        except Exception:
            pass
        return False

    if len(pairs) < 2:
        return pairs
    boxes = [solid.BoundBox for solid, _v in pairs]
    groups = []
    for i, (solid, _v) in enumerate(pairs):
        joined = [
            g for g in groups if any(touch(solid, boxes[i], pairs[j][0], boxes[j]) for j in g)
        ]
        merged = [i]
        for g in joined:
            merged.extend(g)
            groups.remove(g)
        groups.append(merged)
    out = []
    for g in groups:
        if len(g) == 1:
            out.append(pairs[g[0]])
            continue
        solids = [pairs[j][0] for j in g]
        try:
            fused = solids[0].fuse(solids[1:]).removeSplitter()
            if fused.Solids:
                out.extend((s, s.Volume) for s in fused.Solids)
            else:
                out.extend(pairs[j] for j in g)
        except Exception:
            out.extend(pairs[j] for j in g)
    return out


def _old_on_full(row, p, tol):
    import math

    surface = row.face.Surface
    u, v = surface.parameter(p)
    if (surface.value(u, v) - p).Length > tol:
        return False
    u0, u1, v0, v1 = row.range
    du = tol
    if row.kind == "cylinder":
        du = tol / max(surface.Radius, 1e-12)
        turn = 2.0 * math.pi
        while u < u0 - du:
            u += turn
        while u > u1 + du and u - turn >= u0 - du:
            u -= turn
    return u0 - du <= u <= u1 + du and v0 - tol <= v <= v1 + tol


def _pieces_key(pairs):
    out = []
    for solid, volume in pairs:
        box = solid.BoundBox
        out.append(
            (round(volume, 6), len(solid.Faces))
            + tuple(
                round(v, 6) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
            )
        )
    return out


def check_rebuild_merge():
    import Part

    from fission180 import rebuild

    a = Part.makeBox(20, 20, 10)
    cases = {
        "overlap": [Part.makeBox(20, 20, 10, V(10, 5, 0))],
        "inside": [Part.makeCylinder(4, 30, V(10, 10, -10))],
        "several": [Part.makeBox(5, 5, 20, V(2 + i * 6, 2, -5)) for i in range(3)],
        "apart": [Part.makeBox(5, 5, 5, V(40, 0, 0)), Part.makeSphere(3, V(10, 10, 5))],
    }
    for name, tools in cases.items():
        _fused, _map = a.generalFuse(tools)
        pieces = [(s, s.Volume) for s in _fused.Solids]
        old = _pieces_key(_old_merge(pieces))
        new = _pieces_key(rebuild._merge(pieces))
        check("merge %s" % name, new == old and len(pieces) > 1, "%s != %s" % (new, old))
    # Faces read through the kept surface: the same answers on every sample point
    shape = a.cut(Part.makeCylinder(3, 10, V(10, 10, 0)))
    for i, face in enumerate(shape.Faces):
        row = rebuild._FaceRow(i, face)
        check("face row keeps its surface %d" % i, row.surface.TypeId == face.Surface.TypeId)
        if not row.full:
            continue
        for p in row.points() + [V(30, 30, 30), V(10, 10, 5), V(0, 0, 0), V(20, 20, 10)]:
            new = rebuild._on_full(row, p, 1e-6)
            check("on_full %d" % i, new == _old_on_full(row, p, 1e-6))


CHECKS = [
    check_broken_after,
    check_contacts_at,
    check_body_patterns_found,
    check_body_pattern_copies,
    check_scale,
    check_decal_mass,
    check_follow_find,
    check_dimension_at,
    check_made_by,
    check_hover_mesh_not_stored,
    check_rebuild_merge,
]


def main(only=None):
    for fn in CHECKS:
        if only and fn.__name__ not in only:
            continue
        try:
            fn()
        except Exception:
            check(fn.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("[Fission 180] same answers check done %d" % COUNT[0], flush=True)
