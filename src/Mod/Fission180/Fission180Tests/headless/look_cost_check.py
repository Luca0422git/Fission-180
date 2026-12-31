# SPDX-License-Identifier: LGPL-2.1-or-later
"""What only looking at a design may cost (2026-12-28, a big assembly): a selection must not stop
the window. Counted, not timed: how often the kernel is asked, and how much of the work is done in one piece.
Run by test_look_cost_freecad.py; real FreeCAD without a window."""

import math
import random
import re

import FreeCAD as App
import Mesh
import Part

DONE = [0]
V = App.Vector


def check(name, ok, detail=""):
    DONE[0] += 1
    print("look cost %s %s%s" % ("OK" if ok else "BAD", name, "" if ok else ": %s" % (detail,)), flush=True)


def _hill(size=40.0, count=9, degree=3):
    """A wavy free-form patch of many stretches."""
    poles = [
        [V(size * i / (count - 1), size * j / (count - 1), 2.0 * math.sin(1.3 * i) * math.cos(0.9 * j)) for j in range(count)]
        for i in range(count)
    ]
    many = [degree + 1] + [1] * (count - degree - 1) + [degree + 1]
    knots = [k / (len(many) - 1) for k in range(len(many))]
    patch = Part.BSplineSurface()
    patch.buildFromPolesMultsKnots(poles, many, many, knots, knots, False, False, degree, degree)
    return patch


def _hilly_block(at=(0, 0, 0), points=60):
    """A block with a wavy top, its outline a spline of many pieces: the top's outline has thousands of
    places."""
    ring = []
    for k in range(points):
        turn = 2 * math.pi * k / points
        far = 13 + 1.5 * math.cos(7 * turn)
        ring.append(V(20 + far * math.cos(turn), 20 + far * math.sin(turn), -10))
    curve = Part.BSplineCurve()
    curve.interpolate(ring, PeriodicFlag=True)
    column = Part.Face(Part.Wire(curve.toShape())).extrude(V(0, 0, 30))
    under = Part.Face(_hill().toShape().Surface).extrude(V(0, 0, -30))
    shape = column.common(under).Solids[0]
    shape.translate(V(*at))
    return shape.copy()


def _outline_of_many_places():
    """volume_exact: a face whose outline has thousands of places is not summed along the whole patch for
    each of them (4 s for one face)."""
    import numpy as np

    from fission180 import face_facts, volume_exact

    solid = _hilly_block()
    top = max((f for f in solid.Faces if type(f.Surface).__name__ == "BSplineSurface"), key=lambda f: f.BoundBox.ZMax)
    grid, asked, places = volume_exact._Patch._grid, [], []
    along = volume_exact._Patch.along_u

    def counted(self, u, v):
        asked.append(len(v))
        return grid(self, u, v)

    def outline(self, u, v):
        places.append(len(v))
        return along(self, u, v)

    volume_exact._Patch._grid, volume_exact._Patch.along_u = counted, outline
    try:
        quick = volume_exact._share(top, np.zeros(3))
        few = sum(asked)
        smooth = volume_exact._Patch._before_smooth
        volume_exact._Patch._before_smooth = lambda self, *args: None
        try:
            slow = volume_exact._share(top, np.zeros(3))
        finally:
            volume_exact._Patch._before_smooth = smooth
    finally:
        volume_exact._Patch._grid, volume_exact._Patch.along_u = grid, along
    check("the outline has thousands of places", places[0] > 2000, places)
    check("... few of them are summed along the whole patch", 0 < few < 0.3 * places[0], (few, places))
    check("... with the same sums", np.abs(quick - slow).max() < 1e-12 * np.abs(slow).max(), (quick, slow))

    face_facts.forget()
    pieces = sum(1 for _ in volume_exact.read_ahead(solid))
    check("a solid is read in many small pieces", pieces > len(solid.Faces) + places[0] // volume_exact.CHUNK, pieces)
    share, read = volume_exact._share, []
    volume_exact._share = lambda *args: read.append(args) or share(*args)
    try:
        ahead = volume_exact.measure(solid).volume
    finally:
        volume_exact._share = share
    face_facts.forget()
    check("... and nothing is left to read then", not read, len(read))
    check("... with the same volume", abs(ahead - volume_exact.measure(solid).volume) < 1e-9 * ahead)


def _nearest_faces():
    """measure: the distance of two bodies from the faces that can hold the nearest places only."""
    from fission180 import measure

    dice = random.Random(7)
    near, faces, worst = measure._near_parts, [], (0.0, "")

    def looked(s1, s2):
        found = near(s1, s2)
        faces.append((len(s1.Faces) * len(s2.Faces), len(found[0].Faces) * len(found[1].Faces)))
        return found

    def part(kind):
        if kind == "plate":
            plate = Part.makeBox(40, 40, 4)
            return plate.cut([Part.makeCylinder(1.5, 6, V(5 + 6 * i, 5 + 6 * j, -1)) for i in range(6) for j in range(6)])
        if kind == "hill":
            return _hilly_block(points=16)
        return Part.makeBox(9, 9, 9).cut(Part.makeCylinder(3, 9, V(4, 4, 0))).fuse(Part.makeCone(4, 1, 6, V(4, 4, 9)))

    for number in range(14):
        kinds = dice.choice((("plate", "nut"), ("nut", "nut"), ("plate", "plate"), ("hill", "nut")))
        one, two = part(kinds[0]), part(kinds[1])
        way = V(dice.uniform(-1, 1), dice.uniform(-1, 1), 1)
        two.Placement = App.Placement(V(*[dice.uniform(-45, 45) for _ in range(3)]), App.Rotation(way, dice.uniform(0, 180)))
        pair = [measure.Entity("body", shape=s) for s in (one, two)]
        want = measure.relation(*pair)["distance"]
        measure._near_parts = lambda s1, s2: (s1, s2)
        try:
            whole = measure.relation(*pair)["distance"]
        finally:
            measure._near_parts = near
        measure._near_parts = looked
        try:
            measure.relation(*pair)
        finally:
            measure._near_parts = near
        # (never longer than by all the faces; the kernel's own misses can only be found more often)
        worst = max(worst, (want - whole, "%s, pair %d: %r for %r" % (kinds, number, want, whole)))
    check("the same distance as with every face", worst[0] < 1e-6, worst)
    before, after = (sum(f[k] for f in faces) for k in (0, 1))
    check("... from a few of the faces", after < 0.25 * before, (after, before))
    ball = Part.makeSphere(2, V(20, 20, 2)).fuse(Part.makeBox(1, 1, 1, V(19.5, 19.5, 3.5)))
    inside = measure.relation(measure.Entity("body", shape=Part.makeBox(60, 60, 60, V(-5, -5, -30)).cut(
        [Part.makeCylinder(1, 5, V(4 * i, 0, -30)) for i in range(9)]).Solids[0]), measure.Entity("body", shape=ball))
    check("one body inside the other: 0", inside["distance"] < 1e-9, inside)


def _printing():
    """check_print: the kernel is not asked whether each edge of a ceiling is held, and a wall is measured
    against the triangles near it, with the same answers."""
    import numpy as np

    from fission180.ai import print_facts

    # a block with slots of many widths cut into its side, holes and a ledge: ceilings held on two sides or on one
    block = Part.makeBox(80, 30, 40)
    cuts = [Part.makeBox(4 + 3 * k, 30, 4, V(-1 if k == 3 else 6 + 18 * k, 0, 6 + 7 * k)) for k in range(4)]
    cuts += [Part.makeCylinder(3, 12, V(12 + 14 * k, 15, 40), V(0, 0, -1)) for k in range(4)]
    cuts.append(Part.makeBox(30, 30, 0.6, V(40, 0, 38.8)))  # (leaves a wall of 0.6 mm over it)
    body = block.cut(cuts).Solids[0]
    up = V(0, 0, 1)
    skin = print_facts.Skin(body)
    wrong, places, asked = [], 0, []

    class Counted:
        def isInside(self, *args):
            asked.append(args)
            return body.isInside(*args)

    skin.shape = Counted()
    for i, face in enumerate(skin.faces, start=1):
        if face.Surface.TypeId != "Part::GeomPlane" or face.normalAt(0, 0).z > -0.99:
            continue
        for edge in face.OuterWire.OrderedEdges:
            t = sum(edge.ParameterRange) / 2
            out = edge.tangentAt(t).cross(up).normalize() * (1 if edge.Orientation == "Reversed" else -1)
            point = edge.valueAt(t)
            places += 1
            if skin._held(i, up, point, out, edge, t) != body.isInside(point + out * 0.05 - up * 0.05, 1e-6, True):
                wrong.append((i, tuple(point)))
    check("what holds a ceiling is told by the faces beside it", places > 20 and not wrong, (places, wrong))
    check("... without asking the kernel", not asked, len(asked))
    asked.clear()
    for way in print_facts.WAYS * 2:
        skin.supports(way[1], 45.0)
    check("... six ways up, twice", len(asked) < 6, len(asked))
    skin.supports((0, 0, 1), 45.0)
    check("... the slots print as bridges", len(skin.bridges) >= 3, skin.bridges)
    found = skin.thin(0.8)
    check("the thin wall is found", found and abs(found[0] - 0.6) < 0.002, found)
    check("... a wall as thick as asked is not thin", skin.thin(0.6) is None, skin.thin(0.6))

    dice = np.random.default_rng(3)
    corners = dice.uniform(-10, 10, (400, 1, 3)) + dice.uniform(-3, 3, (400, 3, 3))
    starts, ways = dice.uniform(-10, 10, (300, 3)), dice.normal(size=(300, 3))
    ways /= np.linalg.norm(ways, axis=1)[:, None]
    together, print_facts.TOGETHER = print_facts.TOGETHER, 50
    try:
        far, met = print_facts.nearest(starts, ways, corners, 6.0)
    finally:
        print_facts.TOGETHER = together
    whole, _met = print_facts.nearest(starts, ways, corners, 6.0)
    hits = np.isfinite(far)
    mesh = Mesh.Mesh([[tuple(p) for p in tri] for tri in corners])
    off = 0
    for n in range(len(starts)):
        seen = mesh.foraminate(tuple(starts[n]), tuple(ways[n]))
        along = [float((np.array(hit) - starts[n]) @ ways[n]) for hit in seen.values()]
        along = [x for x in along if print_facts.SKIN < x <= 6.0]
        off += abs(min(along, default=99.0) - (far[n] if hits[n] else 99.0)) > 1e-4
    check("rays meet the nearest triangle", hits.sum() > 50 and not off, (int(hits.sum()), off))
    check("... in small groups as all at once", np.array_equal(far, whole))


def _places_of_steps():
    """where_words.spot: where a step went is worked out once, and again when something it is built on changes."""
    from fission180 import doc_epoch
    from fission180.ai import where_words

    doc_epoch.install()
    doc = App.newDocument("Spots")
    boxes = []
    for k in range(4):
        if k in (0, 2):
            body = doc.addObject("PartDesign::Body", "Body")
        box = doc.addObject("PartDesign::AdditiveBox" if k < 3 else "PartDesign::SubtractiveBox", "Box%d" % k)
        body.addObject(box)
        box.Length, box.Width, box.Height = 20 + k, 20 - k, 10
        boxes.append(box)
    doc.recompute()
    spot, asked = where_words._spot, []
    where_words._spot = lambda obj: asked.append(obj.Name) or spot(obj)
    try:
        first = [where_words.spot(b) for b in boxes]
        again = [where_words.spot(b) for b in boxes]
        check("where a step went is worked out once", asked == [b.Name for b in boxes] and first == again, asked)
        asked.clear()
        boxes[1].Length = 50
        doc.recompute()
        now = [where_words.spot(b) for b in boxes]
        check("... again after a change", boxes[1].Name in asked and now[1] != first[1] and "50" in now[1], (asked, now))
        check("... of the steps it can reach", not {boxes[2].Name, boxes[3].Name} & set(asked), asked)
        check("... and always right", now == [where_words.person_units.sentences(spot(b), ("mm", 1.0)) for b in boxes], now)
    finally:
        where_words._spot = spot
        App.closeDocument(doc.Name)


def _the_same_part_elsewhere():
    """mass_exact: a part is measured once, however many of it stand in the design, with the numbers of each place."""
    from fission180 import mass_exact, volume_exact

    solid = _hilly_block(points=16)
    places = [App.Placement(V(7 * k, -3 * k, 11), App.Rotation(V(1, k, 2), 40 * k)) for k in range(4)]
    stand = []
    for place in places:
        one = Part.Shape(solid)
        one.Placement = place
        stand.append(one.Solids[0])
    measure, asked = volume_exact.measure, []
    volume_exact.measure = lambda own, **more: asked.append(own) or measure(own, **more)
    try:
        found = [mass_exact.solid_properties(one) for one in stand]
        numbers = {(mass_exact.volume(one), mass_exact.area(one)) for one in stand}
    finally:
        volume_exact.measure = measure
    check("a part and its copies are measured once", len(asked) == 1 and len(numbers) == 1, (len(asked), numbers))
    worst = 0.0
    for one, got in zip(stand, found):
        want = volume_exact.measure(one)
        worst = max(worst, abs(got["volume"] / want.volume - 1), abs(got["area"] / want.area - 1))
        worst = max([worst] + [abs(a - b) / 40 for a, b in zip(got["center"], want.center)])
        most = max(abs(x) for row in want.inertia for x in row)
        worst = max([worst] + [abs(a - b) / most for r, w in zip(got["inertia"], want.inertia) for a, b in zip(r, w)])
    check("... with what each comes to where it stands", worst < 1e-7, worst)


def _readout():
    """The read-out at the corner of the view measures only what it shows, a piece at a time."""
    from fission180 import mass_exact, measure, measure_outside
    from fission180 import properties_readout_ui as readout

    doc = App.newDocument("LookCost")
    asked = []
    volume, area = mass_exact.volume, mass_exact.area
    try:
        bodies = []
        for k in range(4):
            obj = doc.addObject("Part::Feature", "Hill%d" % k)
            obj.Shape = _hilly_block((50 * k, 0, 0), points=20)
            bodies.append(obj)
        mass_exact.volume = lambda s: asked.append("volume") or volume(s)
        mass_exact.area = lambda s: asked.append("area") or area(s)
        rows = readout.measure([(b, "") for b in bodies], doc)
        check("several bodies: how many", rows == [("Selected", "4")], rows)
        check("... and nothing is measured for it", not asked, asked)
        rows = dict(readout.measure([(bodies[0], "")], doc))
        check("one body: its volume and area", asked == ["volume", "area"] and set(rows) == {"Volume", "Area"}, (asked, rows))
        faces = [(b, "Face1") for b in bodies]
        rows = dict(readout.measure(faces, doc))
        want = sum(area(b.Shape.Faces[0]) for b in bodies)
        check("faces: their areas added up", abs(float(rows["Area"].split()[0]) - want) < 1e-3 * want, rows)

        # two parts that take the kernel long: never asked here
        pair = [measure.Entity("body", shape=b.Shape) for b in bodies[:2]]
        check("two free-form bodies are not light", not measure_outside.light(pair))
        boxes = [measure.Entity("body", shape=Part.makeBox(5, 5, 5, V(9 * k, 0, 0))) for k in range(2)]
        check("two boxes are", measure_outside.light(boxes))
        relation, here = measure.relation, []
        measure.relation = lambda *two: here.append(two) or relation(*two)
        possible, measure_outside.possible = measure_outside.possible, lambda: False
        try:
            steps = readout._steps([(b, "") for b in bodies[:2]], doc)
            rows = readout._all_of(steps)  # (as in the window)
        finally:
            measure.relation, measure_outside.possible = relation, possible
        check("no other program to ask: only how many", rows == [("Selected", "2")] and not here, (rows, len(here)))
        things = [(e.kind, e.shape.exportBrepToString()) for e in pair]
        told, want = measure_outside.relation(things), relation(*pair)
        check("the other program's answer is the same", abs(told["distance"] - want["distance"]) < 1e-9, (told, want["distance"]))
        flat = [measure.Entity("face", shape=b.shape.Faces[0]) for b in boxes]
        told, want = measure_outside.relation([(e.kind, e.shape.exportBrepToString()) for e in flat]), relation(*flat)
        check("... for two faces too", told == {"distance": want["distance"], "angle": want["angle"]}, (told, want))
    finally:
        mass_exact.volume, mass_exact.area = volume, area
        App.closeDocument(doc.Name)


def _ai_measures():
    """The AI tools that measure every body: a safe point after each face of a big body, not only after the body (the
    window stood still for the whole of physical_properties, and of the get_design an AI app begins with, 2026-12-30); Stop
    works there; the same answers as in one go; a cut asked for again is not made again."""
    from fission180 import components, face_facts, mass_exact, section
    from fission180.ai import executor, geometry_facts, headless, progress

    doc = App.newDocument("AiMeasures")
    part = components.new_component(doc, "Part")

    def body(name, shape, where):
        base = doc.addObject("Part::Feature", name + "Shape")
        base.Shape = shape
        made = doc.addObject("PartDesign::Body", name)
        if where is not None:
            where.addObject(made)
        made.BaseFeature = base
        return made

    block = Part.makeBox(10, 20, 30, V(-5, 60, -28))
    hill = body("Hill", _hilly_block(), None)
    body("Moved", _hilly_block((60, 0, 0)), part)
    small = body("Small", block, part)
    body("Far", Part.makeBox(4, 5, 6, V(0, 0, -200)), None)
    part.Placement = App.Placement(V(3, 4, 5), App.Rotation(V(1, 2, 3), 20))
    doc.recompute()
    host, ends = headless.HeadlessHost(), []
    host.doc = doc
    App.setActiveDocument(doc.Name)

    def forget():
        geometry_facts.forget()
        face_facts.forget()
        for kept in (mass_exact._SOLIDS, mass_exact._GRIDS, mass_exact._KNOTS):
            kept.clear()

    def ask(tool, **args):
        answer = executor.run(tool, args, host)
        return not answer.get("is_error"), re.sub(r"\bS\d+\b", "S1", answer["text"])  # (inspect_design counts its answers)

    def ended(event, call):
        if event == "end":
            ends.append(call["steps"])

    calls = [("get_design", {}), ("inspect_design", {}), ("physical_properties", {}), ("center_of_mass", {}),
             ("section_analysis", {"plane": "XY"}),
             ("section_analysis", {"plane": "XZ", "distance": 7.5, "x_angle": 11.0})]  # fmt: skip
    progress.add_listener(ended)
    ahead = mass_exact.read_ahead
    try:
        for tool, args in calls:
            forget()
            mass_exact.read_ahead = lambda shape: iter(())
            whole = ask(tool, **args)
            mass_exact.read_ahead = ahead
            forget()
            del ends[:]
            pieces = ask(tool, **args)
            check("%s in small pieces: the same answer" % tool, whole[0] and whole == pieces, (whole, pieces))
            read = []
            mass_exact.read_ahead = lambda shape: read.append(1) or ahead(shape)
            again = ask(tool, **args)
            mass_exact.read_ahead = ahead
            check("... asked again nothing is read again", again == whole and not read, len(read))
            if tool != "section_analysis":  # (there both big bodies are cut, not measured)
                forget()
                pieces = sum(1 for _ in ahead(hill.Shape))
                check("... with a safe point after each piece of a big body", pieces > 10 and ends[0] >= pieces + 4, (ends, pieces))
        forget()
        asked, every, pump = [], progress.PUMP_EVERY, progress._state["pump"]

        def stop(_call):
            asked.append(1)
            if len(asked) == 20:
                progress.request_stop("the person pressed Stop")

        progress.PUMP_EVERY = 0.0
        progress.set_pump(stop)
        begin = progress._new_call
        progress._new_call = lambda *args: dict(begin(*args), next_pump=0.0)
        try:
            stopped = ask("physical_properties")
        finally:
            progress._new_call, progress.PUMP_EVERY = begin, every
            progress.set_pump(pump)
        check("Stop within the first big body ends the call there", not stopped[0] and len(asked) == 20, (stopped, len(asked)))
        check("... and the next call has the whole answer", ask("physical_properties") == _whole(ask, forget, mass_exact), "")
    finally:
        mass_exact.read_ahead = ahead
        progress.remove_listener(ended)

    kept_volume, cuts = section.kept_volume, []
    section.kept_volume = lambda shape, place: cuts.append(1) or kept_volume(shape, place)

    def cut(**args):
        """(bodies cut for the answer, whether it is the one of a design that nothing is kept of)"""
        del cuts[:]
        got = ask("section_analysis", plane="XY", **args)
        many = len(cuts)
        kept = geometry_facts._KEPT.copy()
        forget()
        fresh = ask("section_analysis", plane="XY", **args)
        geometry_facts._KEPT.clear()
        geometry_facts._KEPT.update(kept)
        return many, got[0] and got == fresh

    try:
        forget()
        check("a section cuts what the plane goes through", *_is(cut(), (3, True)))
        check("... asked again it cuts nothing", *_is(cut(), (0, True)))
        check("... another plane: all of them", *_is(cut(distance=2.0), (3, True)))
        small.BaseFeature.Shape = Part.makeBox(10, 21, 30, V(-5, 60, -28))
        doc.recompute()
        check("... one body changed: that one", *_is(cut(), (1, True)))
        part.Placement = App.Placement(V(3, 4, 6), App.Rotation(V(1, 2, 3), 20))
        doc.recompute()
        check("... a component moved: its two", *_is(cut(), (2, True)))
        for k in range(12):
            ask("section_analysis", plane="XY", distance=0.25 * k)
        most = max(len(geometry_facts.shape_facts(o.Shape).get("cuts", ())) for o in doc.Objects if o.TypeId == "PartDesign::Body")
        check("... and no more planes are kept than a few", 0 < most <= 8, most)
    finally:
        section.kept_volume = kept_volume
    App.closeDocument(doc.Name)


def _is(got, wanted):
    return got == wanted, got


def _whole(ask, forget, mass_exact):
    """physical_properties with nothing kept and nothing read ahead."""
    ahead = mass_exact.read_ahead
    forget()
    mass_exact.read_ahead = lambda shape: iter(())
    try:
        return ask("physical_properties")
    finally:
        mass_exact.read_ahead = ahead


def _ai_measures_what_changed():
    """The first change an AI makes in a big design: the bodies it leaves alone are not measured to see that they are
    the same."""
    from fission180.ai import executor, geometry_facts as facts

    doc = App.newDocument("Untouched")
    for n in range(8):
        body = doc.addObject("PartDesign::Body", "Body%d" % n)
        box = body.newObject("PartDesign::AdditiveBox", "Box%d" % n)
        box.Length, box.Width, box.Height = 10 + n, 8, 6
        box.Placement.Base.x = 30 * n
    doc.recompute()
    facts.forget()
    asked, quick = [], facts.quick

    def counted(shape, name):
        asked.append((round(shape.BoundBox.XMin), name))
        return quick(shape, name)

    facts.quick = counted
    try:
        before = executor.shape_signature(doc)
        same = executor.shape_signature(doc) == before
        check("ai measures: nothing changed, nothing measured", same and not asked, asked)
        doc.Box3.Height = 7
        doc.recompute()
        check("... a changed body is told", executor.shape_signature(doc) != before)
        doc.Box3.Height = 6
        doc.recompute()
        now = executor.shape_signature(doc)
        another = not now["Body3"].shape.isSame(before["Body3"].shape)
        check("... and one that is as before again, by its numbers", now == before and another)
        check("... only that one is measured", {at for at, _name in asked} == {90}, asked)
        check("... the volumes too", executor._same_volumes(now, before))
    finally:
        facts.quick = quick
        App.closeDocument(doc.Name)


def _stacked(steps):
    """A plate with `steps` studs on it, each a sketch and an extrude, a chamfer round the plate's foot between them,
    an arm jointed to the plate's top and an Interference of the two. Returns the design, the plate's extrude and the
    joint."""
    import Sketcher

    from fission180 import analysis, components, joints

    doc = App.newDocument("AiComputes")
    doc.UndoMode = 1
    plate, arm = components.new_component(doc, "Plate"), components.new_component(doc, "Arm")
    body = components.new_body_in(doc, plate, "PlateBody")

    def pad(name, x, y, size, height):
        sketch = body.newObject("Sketcher::SketchObject", name + "Sketch")
        sketch.AttachmentSupport = (next(o for o in body.Origin.OutList if o.Role == "XY_Plane"), [""])
        sketch.MapMode = "FlatFace"
        ring = [V(x, y, 0), V(x + size, y, 0), V(x + size, y + size, 0), V(x, y + size, 0)]
        sketch.addGeometry([Part.LineSegment(a, b) for a, b in zip(ring, ring[1:] + ring[:1])], False)
        sketch.addConstraint([Sketcher.Constraint("Coincident", k, 2, (k + 1) % 4, 1) for k in range(4)])
        made = body.newObject("PartDesign::Pad", name)
        made.Profile, made.Length = sketch, height
        doc.recompute()
        return made

    first = pad("Base", 0, 0, 60, 10)
    for k in range(steps):
        pad("Stud%d" % k, 5 + 9 * (k % 6), 5 + 9 * (k // 6), 4, 12 + k)
        if k == steps // 2:
            tip = body.Tip
            low = [n for n, e in enumerate(tip.Shape.Edges, 1) if e.BoundBox.ZMax < 1e-6 and e.Length > 50]
            foot = body.newObject("PartDesign::Chamfer", "Foot")
            foot.Base, foot.Size = (tip, ["Edge%d" % n for n in low]), 3.0
            body.Tip = foot
            doc.recompute()
    other = components.new_body_in(doc, arm, "ArmBody")
    box = other.newObject("PartDesign::AdditiveBox", "ArmBox")
    box.Length, box.Width, box.Height = 30, 20, 5
    doc.recompute()
    joints.ground(plate)
    faces = body.Shape.Faces
    top = max(range(len(faces)), key=lambda i: faces[i].Area * (faces[i].BoundBox.ZMin > 1))
    picks = [joints.Pick(arm, other, "Face6"), joints.Pick(plate, body, "Face%d" % (top + 1))]
    joint = joints.create_joint(doc, "rigid", *[x for one in picks for x in (one, joints.snap_candidates(one)[0])])
    analysis.make_interference(doc, [body, other])
    doc.recompute()
    return doc, first, joint


def _ai_computes():
    """An AI app changes the first step of a long timeline: a safe point between the steps after it (the window stood
    still, and Stop waited for the last step, 2026-12-30); no step is computed twice for it, and the design is the one
    FreeCAD's single recompute makes. Stop, and a change that is refused, take it back without computing it again."""
    from fission180 import analysis, in_pieces, joints, picks, shell_rescue
    from fission180.ai import compute, executor, headless, progress

    host = headless.HeadlessHost()
    shell_rescue.install()  # (as with the window)
    doc, first, joint = _stacked(16)
    host.doc = doc
    App.setActiveDocument(doc.Name)
    seen = []

    class Watch:
        def slotRecomputedObject(self, obj):
            seen.append(obj.Name)

    def state():
        out = {}
        for obj in doc.Objects:
            shape = getattr(obj, "Shape", None)
            solid = shape is not None and not shape.isNull()
            facts = (len(shape.Faces), round(shape.Volume, 6), round(shape.Area, 6), str(shape.BoundBox)) if solid else None
            out[obj.Name] = (facts, tuple(obj.State), str(getattr(obj, "Placement", "")))
        return out

    def ask(tool, **args):
        del seen[:]
        answer = executor.run(tool, args, host)
        return not answer.get("is_error"), answer["text"]

    points, noted, stops, step = [], [], [], progress.step

    def counted(what=None, done=None, total=None):
        if what == compute.WHAT:
            points.append((done, total, len(seen)))
            noted.append(doc.Name in picks._ONE)
            if stops and len(points) == stops[0]:
                progress.request_stop("the person pressed Stop")
        return step(what, done, total)

    after, judges = [], [(analysis, "catch_up"), (joints, "computed_late"), (shell_rescue, "broken_native")]
    plain = [getattr(*one) for one in judges]

    def watched(name, fn):
        return lambda doc: after.append((name, in_pieces.unfinished(doc))) or fn(doc)

    watch, fewest, piece, pump = Watch(), in_pieces.FEWEST, in_pieces.PIECE_S, progress._state["pump"]
    App.addDocumentObserver(watch)
    progress.step = counted
    progress.set_pump(lambda call: None)  # (as with the window)
    for (where, name), fn in zip(judges, plain):
        setattr(where, name, watched(name, fn))
    try:
        in_pieces.PIECE_S = 0.0  # (each step a piece of its own after the first ones, however quick the machine is)
        start = state()
        for title, tool, args in (
            ("a new distance", "edit_step", {"step": first.Name, "set": {"distance": 11.0}}),
            ("a model parameter", "set_model_parameter", {"step": first.Name, "label": "Distance", "value": 9.0}),
            ("a step that breaks", "edit_step", {"step": first.Name, "set": {"distance": 2.0}}),
            ("a step switched off", "suppress_step", {"steps": ["Stud1"]}),
            ("a step deleted", "delete_step", {"steps": ["Stud2"]}),
        ):
            ends = []
            for few in (fewest, 10**9):  # (in pieces, in one go)
                in_pieces.FEWEST = few
                del points[:], after[:]
                said = ask(tool, **args)
                ends.append((said, state(), sorted(seen)))
                if few == fewest:
                    judged, pieces = list(after), list(points)
                if doc.UndoCount and said[0]:
                    ask("undo")
                check("ai computes: %s, taken back" % title, state() == start, _other(state(), start))
            cut, whole = ends
            check("ai computes: %s, the same answer" % title, whole[0] == cut[0], (whole[0], cut[0]))
            check("... and design", whole[1] == cut[1], _other(whole[1], cut[1]))
            check("... judged when it is whole, not after a piece",
                  not any(half for _name, half in judged) and {name for name, _half in judged} == {n for _w, n in judges},
                  judged)  # fmt: skip
            check("... with safe points on the way", len(pieces) > 5 and pieces[-1][2] > 5, pieces)
            again = [name for name in set(cut[2]) if cut[2].count(name) > whole[2].count(name)]
            check("... and no step more often", title == "a step that breaks" or not again, again)
        in_pieces.FEWEST = fewest
        for tool, args in (
            ("edit_step", {"step": first.Name, "set": {"distance": 11.0}}), ("delete_step", {"steps": ["Stud0"]}),
        ):  # fmt: skip
            del points[:]
            stops[:] = [5]
            undo = list(doc.UndoNames)
            said = ask(tool, **args)
            stops.clear()
            check("ai computes: Stop ends %s there" % tool, not said[0] and "Nothing was changed" in said[1] and len(points) == 5,
                  (said, len(points)))  # fmt: skip
            late = seen[points[-1][2] if points else 0 :]
            late = [name for name in late if name != "Interference"]  # (made of what was put back)
            check("... no step is computed after it", not late, late)
            check("... and the design is as it was", state() == start and list(doc.UndoNames) == undo, _other(state(), start))
            check("... no undo step is left open", not App.getActiveTransaction() and not doc.HasPendingTransaction, "")
        check("ai computes: what the picks learn on the way holds over all pieces", noted and all(noted), noted)
        said = ask("edit_step", step=first.Name, set={"distance": 11.0})
        check("ai computes: the next change is made", said[0] and abs(first.Length.Value - 11.0) < 1e-9, said)
        check("ai computes: the joint holds", joint.isValid(), joint.State)
    finally:
        progress.step, in_pieces.FEWEST, in_pieces.PIECE_S = step, fewest, piece
        progress.set_pump(pump)
        for (where, name), fn in zip(judges, plain):
            setattr(where, name, fn)
        App.removeDocumentObserver(watch)
        App.closeDocument(doc.Name)


def _other(a, b):
    return [(name, a.get(name), b.get(name)) for name in sorted(set(a) | set(b)) if a.get(name) != b.get(name)][:3]


def main():
    for part in (_outline_of_many_places, _nearest_faces, _printing, _places_of_steps, _the_same_part_elsewhere, _readout,
                 _ai_measures, _ai_measures_what_changed, _ai_computes):
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(part.__name__, False, repr(exc))
    print("look cost done %d" % DONE[0], flush=True)
