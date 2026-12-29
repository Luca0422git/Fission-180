# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawings of many parts ask each part once (kept_shape.py, drawing_sight.py, drawing_box.py), in real FreeCAD without a
window: run by Fission180Tests/unit/test_drawing_parts_freecad.py. Prints "parts ok|BAD <what>", last "parts done <n>
checks, <m> bad". Work is counted, not timed."""

import math

import FreeCAD as App
import Part

from fission180 import drawing, drawing_box, drawing_core, drawing_light, drawing_sight, kept_shape

V = App.Vector
_count, _bad = [0], [0]


def ok(what, good, more=""):
    _count[0] += 1
    _bad[0] += not good
    print("parts %s %s%s" % ("ok" if good else "BAD", what, "" if good else ": %s" % (more,)), flush=True)


def body_of(doc, shape, name, component=None):
    body = doc.addObject("PartDesign::Body", name)
    if component is not None:
        component.addObject(body)
    base = body.newObject("PartDesign::Feature", "Base")
    base.Shape = shape
    body.Tip = base
    return body


def outline():
    """A closed free curve with one corner."""
    points = [V(20 * math.cos(t), 0, 14 * math.sin(t) + 3 * math.sin(2 * t)) for t in (i * math.pi / 6 for i in range(1, 12))]
    curve = Part.BSplineCurve()
    curve.interpolate([V(22, 0, 0)] + points + [V(22, 0, 0)])
    return Part.Face(Part.Wire(curve.toShape()))


def counted(kept):
    """kept.work, and how often it is called."""
    calls, work = [0], kept.work

    def once_more(shape):
        calls[0] += 1
        return work(shape)

    kept.work = once_more
    return calls


def keeping(doc):
    kept = kept_shape.Kept(lambda shape: len(shape.Faces))
    calls = counted(kept)
    part = doc.addObject("App::Part", "Arm")
    body = body_of(doc, Part.makeBox(10, 20, 30), "Kept", part)
    body.Placement = App.Placement(V(0, 7, 0), App.Rotation())
    doc.recompute()
    ok("the answer", kept.of(body) == 6 and kept.of(body) == 6 and calls[0] == 1, calls)
    part.Placement = App.Placement(V(5, 0, 0), App.Rotation(V(0, 0, 1), 30))
    doc.recompute()
    ok("a part that was moved is not looked at again", kept.of(body) == 6 and calls[0] == 1, calls)
    corner = kept_shape.place(body).multVec(V(0, 0, 0))
    ok("where its own coordinates stand", (corner - part.Placement.multVec(V(0, 7, 0))).Length < 1e-9, corner)
    body.Tip.Shape = Part.makeCylinder(5, 10)
    doc.recompute()
    ok("another shape is", kept.of(body) == 3 and calls[0] == 2, calls)
    empty = doc.addObject("PartDesign::Body", "Empty")
    ok("no shape, no answer", kept.of(empty) is None and calls[0] == 2, calls)


def halves(doc):
    """Two halves of a sculpted body that meet in a flat cut with a curved outline."""
    face = outline()
    left = body_of(doc, face.extrude(V(0, -8, 0)), "Left")
    lid = doc.addObject("App::Part", "Lid")
    right = body_of(doc, face.extrude(V(0, 6, 0)), "Right", lid)
    plates = [body_of(doc, Part.makeBox(5, 5, 5, V(40 + 8 * i, 0, 0)), "Plate%d" % i) for i in range(6)]
    doc.recompute()
    calls = counted(drawing_sight._RIMS)
    parts = [left, right] + plates
    across = {(0, -1, 0): (1, 0, 0), (0, 1, 0): (-1, 0, 0), (0, 0, 1): (1, 0, 0), (1, 0, 0): (0, 1, 0)}
    for way, x in across.items():
        beside = (drawing_sight.look(parts, way, x) - V(*way)).Length
        ok("seen along %s: %s" % (way, "a hair beside" if way[1] else "straight"), (beside > 1e-7) == bool(way[1]), beside)
    ok("each part was looked at once for all the views", calls[0] == len(parts), calls)
    lid.Placement = App.Placement(V(0, 1, 0), App.Rotation())
    ok("a gap: straight", not drawing_sight.meet(parts, V(0, -1, 0)))
    lid.Placement = App.Placement(V(100, 0, 0), App.Rotation())
    ok("beside each other: straight", not drawing_sight.meet(parts, V(0, -1, 0)))
    turn = App.Rotation(V(0, 0, 1), 90)
    lid.Placement = App.Placement(V(), turn)
    left.Placement = App.Placement(V(), turn)
    ok("both turned: seen along x", drawing_sight.meet(parts, V(1, 0, 0)) and not drawing_sight.meet(parts, V(0, 1, 0)))
    ok("and no part was looked at again", calls[0] == len(parts), calls)
    drawing_sight._RIMS.work = drawing_sight._rims_of
    heavy = counted(drawing_light.HEAVY)
    page = drawing.create_drawing(doc, parts)
    views = drawing.add_automatic_views(page, parts)
    drawing_light.refresh(page)
    ok("modeled threads: asked once a part, not once a view", heavy[0] <= len(parts), (heavy, len(views)))
    drawing_light.HEAVY.work = drawing_light.is_heavy


def boxes(doc):
    """The box of the whole is that of the parts that stick out."""
    around = doc.addObject("App::Part", "Around")
    parts = [body_of(doc, Part.makeSphere(3 + i % 3, V(9 * (i % 5) - 18, 9 * (i // 5) - 9, i)), "Ball%d" % i, around) for i in range(15)]
    parts.append(body_of(doc, outline().extrude(V(0, -8, 0)), "Free", around))
    around.Placement = App.Placement(V(3, 4, 5), App.Rotation(V(1, 2, 3), 40))
    doc.recompute()
    base = drawing_core.view_axes((0, -1, 0), (1, 0, 0))
    for name in ("", "FrontTopRight", "Top"):
        axes = drawing_core.view_axes(*drawing_core.projected_axes(base, name)) if name else base
        found = drawing_box.seen_along(parts, axes)
        shapes = []
        for part in parts:
            shape = part.Shape.copy()
            shape.Placement = part.getParentGeoFeatureGroup().getGlobalPlacement().multiply(shape.Placement)
            shapes.append(shape)
        true = Part.makeCompound(shapes).transformed(drawing_box.matrix_of(axes), True).optimalBoundingBox(False, False)
        off = max(abs(getattr(found, k) - getattr(true, k)) for k in ("XMin", "YMin", "ZMin", "XMax", "YMax", "ZMax"))
        ok("the box seen from %s" % (name or "the front"), off < 1e-5, off)
    before = drawing_box.WORK["measured"]
    ok("few of the parts were measured", 0 < before < 3 * len(parts) * 0.7, before)
    around.Placement = App.Placement(V(30, 4, 5), around.Placement.Rotation)
    moved = drawing_box.seen_along(parts, axes)
    ok("moved along: the box with it, nothing measured", drawing_box.WORK["measured"] == before
       and abs(moved.Center.sub(found.Center).Length - 27) < 1e-6, (drawing_box.WORK, moved.Center - found.Center))  # fmt: skip
    ok("nothing to see, no box", drawing_box.seen_along([], axes) is None)


def setups(doc):
    """A manufacturing setup asks for the same box: the stock is as big as it was, and few parts are measured."""
    from fission180 import bodies, manufacture

    parts = [body_of(doc, Part.makeSphere(3 + i % 3, V(9 * (i % 5) - 18, 9 * (i // 5) - 9, i)), "Ball%d" % i) for i in range(15)]
    top = body_of(doc, Part.makeBox(60, 40, 5, V(-30, -20, 20)), "Top")
    doc.recompute()
    before = drawing_box.WORK["measured"]
    setup = manufacture.create_setup(doc, {}, parts + [top])
    frame = manufacture.frame(setup)
    own = [manufacture._box_of([manufacture._oriented(bodies.global_shape(b), frame.rotation)]) for b in parts + [top]]
    whole = [min(b[i] for b in own) for i in range(3)] + [max(b[i] for b in own) for i in range(3, 6)]
    found = manufacture._model_box(parts + [top], frame.axes)
    ok("the setup's box round the parts", max(abs(a - b) for a, b in zip(whole, found)) < 2e-6, (whole, found))
    measured = drawing_box.WORK["measured"] - before
    ok("measured only what sticks out", 0 < measured <= 6, measured)
    manufacture.Frame(setup)
    ok("and nothing at the next look", drawing_box.WORK["measured"] - before == measured)


def lists(doc):
    """The studies, setups and NC programs of a design are not looked for among all its objects at each click."""
    from fission180 import doc_epoch, generative, manufacture, simulation

    doc_epoch.install()
    parts = [body_of(doc, Part.makeBox(5, 5, 5, V(9 * i, 0, 0)), "Box%d" % i) for i in range(12)]
    doc.recompute()
    asked = []
    for chosen in (manufacture._SETUPS, manufacture._NC_PROGRAMS, simulation._STUDIES, simulation._ITEMS, generative._OUTCOMES):
        test = chosen.test
        chosen.test = lambda obj, test=test: asked.append(obj.Name) or test(obj)
    ok("none", not manufacture.setups(doc) and not manufacture.nc_programs(doc) and not simulation.studies(doc))
    del asked[:]
    ok("none, again", not manufacture.setups(doc) and not manufacture.nc_programs(doc) and not simulation.studies(doc))
    ok("no object was asked again", not asked, len(asked))
    setup = manufacture.create_setup(doc, {}, parts[:1])
    study = simulation.create_study(doc)
    ok("a new one is there", manufacture.setups(doc) == [setup] and simulation.studies(doc) == [study])
    ok("only what is new was asked", not {b.Name for b in parts} & set(asked), asked)
    held = simulation.add_item(study, "constraint", "fixed", [(parts[0], "Face1")])
    there = simulation.items(study)
    ok("a study's constraint is there", there == [held] and not generative.outcomes(study), there)
    del asked[:]
    ok("and found again without a look", simulation.items(study) == [held] and not generative.outcomes(study) and not asked, asked)
    doc.removeObject(held.Name)
    ok("deleted, it is not there", simulation.items(study) == [])
    second = manufacture.create_setup(doc, {}, parts[1:2])
    ok("in their order", manufacture.setups(doc) == [setup, second])
    doc.removeObject(setup.Name)
    ok("one that is gone is not there", manufacture.setups(doc) == [second])


def sections(doc):
    """What a section asks of its parts: a part's shape is measured when it is a new one, and only a part the cut may
    touch is cut."""
    from fission180 import drawing_depth as depth

    arm = doc.addObject("App::Part", "SectionArm")
    made = [body_of(doc, Part.makeBox(10, 10, 10 + i), "S%d" % i, arm) for i in range(4)]
    doc.recompute()
    measured, work = [], depth._fingerprint

    def once_more(shape):
        measured.append(shape)
        return work(shape)

    depth._fingerprint = once_more
    try:
        first = depth._parts_mark(made)
        ok("section: the first look measures nothing", first and depth._parts_mark(made) == first and not measured, measured)
        made[1].Tip.Shape = Part.makeBox(10, 10, 11)
        doc.recompute()
        ok("section: the same part computed again is no change", depth._parts_mark(made) == first, first)
        ok("section: and only that part is measured", len(measured) == 2, len(measured))
        made[1].Tip.Shape = Part.makeBox(10, 10, 11.5)
        doc.recompute()
        second = depth._parts_mark(made)
        ok("section: another size is one", second != first and depth._parts_mark(made) == second, second)
        del measured[:]
        arm.Placement = App.Placement(V(0, 0, 0.01), App.Rotation())
        moved = depth._parts_mark(made)
        ok("section: a moved component is one, nothing measured", moved != second and not measured, moved)
        arm.Placement = App.Placement(V(0, 0, 0.01), App.Rotation(V(0, 1, 0), 0.01))
        ok("section: a turned one too", depth._parts_mark(made) != moved)
        ok("section: no parts, nothing to say", depth._parts_mark([]) == "")
    finally:
        depth._fingerprint = work

    turn = App.Placement(V(3, 4, 5), App.Rotation(V(1, 2, 3), 40))
    tool = Part.makeBox(200, 200, 100, V(-100, -100, 0))
    shapes = [
        Part.makeCylinder(5, 20, V(0, 0, 20)),  # behind the cut
        Part.makeCylinder(5, 20, V(30, 0, -40)),  # in front of it
        Part.makeCylinder(5, 20, V(0, 30, -8)),  # cut
        Part.makeBox(5, 5, 5, V(30, 30, 0)),  # lies in the cut: is cut, as before
        Part.makeSphere(6, V(-40, -40, 7)),
    ]
    whole = Part.makeCompound(shapes)
    for shape in (whole, tool):
        shape.transformShape(turn.toMatrix(), True)
    said, lies = [], depth._lies

    def look(solid, walls):
        said.append(lies(solid, walls))
        return said[-1]

    depth._lies = look
    try:
        quick = depth._common(whole, tool)
        ok("section: only what the cut may touch is cut", said.count("in") >= 1 and said.count("out") >= 1 and any(isinstance(s, list) for s in said), said)
        walls, depth._walls = depth._walls, lambda _tool: None
        try:
            slow = depth._common(whole, tool)
        finally:
            depth._walls = walls
    finally:
        depth._lies = lies

    def facts(shape):
        return sorted((round(s.Volume, 6), len(s.Faces), len(s.Edges), tuple(round(v, 6) for v in s.CenterOfMass)) for s in shape.Solids)

    ok("section: the same parts as with every part cut", facts(quick) == facts(slow), (facts(quick), facts(slow)))
    ok("section: a tool that is no box is used as it is", depth._walls(Part.makeCylinder(5, 5)) is None)
    one_look(doc, whole, tool, turn, facts)
    near_lines()


def one_look(doc, whole, tool, turn, facts):
    """While one section is looked at, a part is made, cut and measured once."""
    from fission180 import drawing_depth as depth

    source = body_of(doc, Part.makeBox(5, 5, 5), "Looked")
    deeper = Part.makeBox(300, 300, 150, V(-150, -150, 0))  # (the same wall in front, the others elsewhere)
    deeper.transformShape(turn.toMatrix(), True)

    def known(found, before):
        return all(any(a.isPartner(b) for b in before.Solids) for a in found.Solids)

    with depth.one_look():
        ok("look: a part's shape is made once", depth.shape_of(source).isSame(depth.shape_of(source)))
        first = depth._common(whole, tool)
        again = depth._common(whole, deeper)
        ok("look: a part cut by the same wall is not cut again", known(again, first))
        ok("look: and is the same", facts(again) == facts(first), (facts(again), facts(first)))
        across, up = V(1, 0, 0), V(0, 0.6, 0.8)
        told = depth.spans(first.Solids, (across, up))
        other = depth.spans(first.Solids, (-up, across))
        ok("look: measured once", len(depth._LOOK["spans"]) == 1)
        ok("look: the other way round is the same", other == [(-told[1][1], -told[1][0]), told[0]], (told, other))
    ok("look: nothing is kept afterwards", not any(depth._LOOK.values()), depth._LOOK)
    ok("look: cut again then", not known(depth._common(whole, tool), first))


def near_lines():
    """Lines as numbers: the same distances as FreeCAD measures, for a line, a circle and one seen from its end."""
    from fission180 import drawing_depth as depth

    class Frame:
        to_paper = App.Placement(V(1, 2, 3), App.Rotation(V(1, 1, 0), 30)).toMatrix()

    way = App.Placement(Frame.to_paper).inverse().Rotation.multVec(V(0, 0, 1))
    edges = [Part.makeLine(V(0, 0, 0), V(30, 5, 0)), Part.makeCircle(8, V(10, 0, 4)).Edges[0], Part.makeLine(V(5, 5, 5), V(5, 5, 5) + way * 20)]
    pieces = depth._flat_edges(edges, Frame)
    ok("lines: one piece of a line, 23 of a circle, none of one seen from its end", len(pieces) == 24, len(pieces))
    flat = Part.makeCompound([Part.makeLine(V(*row[:3]), V(*row[3:])) for row in pieces])
    asked, worst = depth._Near(pieces=(pieces,)), 0.0
    found = 0
    for n in range(24):
        for off in (0.0, 0.03, 0.2):
            x, y = pieces[n][:2] + (pieces[n][3:5] - pieces[n][:2]) * 0.4 + off
            true, told = Part.Vertex(V(x, y, 0)).distToShape(flat)[0], asked.gap(x, y)
            if true <= depth.TOLERANCE:
                found += 1
                worst = max(worst, abs(true - told))
            else:
                worst = max(worst, 0.0 if told > depth.TOLERANCE else 1.0)
    ok("lines: as near as FreeCAD says", worst < 1e-9 and found >= 40, (worst, found))
    ok("lines: nothing far away", depth._Near(pieces=(pieces,)).gap(1e6, -1e6) == float("inf"))
    ok("lines: none at all", not depth._Near(pieces=(pieces[:0],)).any and not depth._covered(edges[0], depth._Near(), 1.0))


def read_once(doc):
    """The lines of a view are read once for each drawing of it; the edge of a part a line shows is looked for only where
    it can be."""
    from fission180 import components, drawing, drawing_annot, drawing_check, drawing_drawn, drawing_rounds
    from fission180 import drawing_track as track

    plate = Part.makeBox(40, 30, 6)
    for x in (8, 20, 32):
        plate = plate.cut(Part.makeCylinder(3, 6, V(x, 15, 0)))
    arm = components.new_component(doc, "Turned")
    bodies_ = [body_of(doc, plate, "Plate"), body_of(doc, Part.makeCylinder(4, 12, V(60, 5, 0)), "Peg", arm)]
    bodies_ += [body_of(doc, Part.makeBox(5, 5, 5, V(9 * i, 60, 0)), "Far%d" % i) for i in range(5)]
    arm.Placement = App.Placement(V(3, 4, 0), App.Rotation(V(0, 0, 1), 25))
    page = drawing.create_drawing(doc, bodies_, label="Read")
    for hidden, turn in ((True, 0.0), (False, 30.0)):
        view = drawing.add_base_view(page, bodies_, 150, 150, orientation="Front" if hidden else "Top", scale=0.5)
        view.HardHidden, view.Rotation = hidden, turn
        doc.recompute()
        if hidden:
            drawing.cosmetic_line(view, V(-5, -5, 0), V(5, 5, 0), 1, 0.35)
        what = "read: a view with hidden lines" if hidden else "read: a turned view"
        ok(what + " has them", bool(view.getHiddenEdges(False)) is hidden, len(view.getHiddenEdges(False)))
        by_name = [("Edge%d" % i, drawing.edge_info(view, "Edge%d" % i)) for i in range(len(list(drawing_annot._lines_by_name(view))))]
        told = [e for e in drawing_annot.elements(view) if e[0].startswith("Edge")]
        ok(what + ": the same as one by one", _near(told, by_name), (told[:3], by_name[:3]))
        corners = drawing_drawn._one_by_one(view, 5000)
        ok(what + ": its corners the same as one by one", _near([("", {"kind": "", "p": p}) for p in drawing_drawn.points(view)],
                                                                [("", {"kind": "", "p": p}) for p in corners]) and corners)  # fmt: skip
        strokes = drawing_check._edges(view)
        real, drawing_drawn.lines = drawing_drawn.lines, lambda _view, _drawn: None
        try:
            by_names = drawing_check._strokes(view)
        finally:
            drawing_drawn.lines = real
        by_names = [(a, b) for s in by_names for a, b in zip(*([drawing.local_to_page(view, p) for p in s][k:] for k in (0, 1)))]
        ok(what + ": and what the letters keep clear of", len(strokes) == len(by_names) > 20 and all(
            math.dist(a, c) + math.dist(b, d) < 1e-6 for (a, b), (c, d) in zip(strokes, by_names)), len(by_names))  # fmt: skip
        asked, one = [], drawing.view_vertex
        drawing.view_vertex = lambda *a: asked.append(1) or one(*a)
        try:
            for _again in range(3):
                drawing_annot.elements(view)
                drawing._all_vertexes(view)
            ok(what + ": a corner is not asked for by its name again", not asked, len(asked))
        finally:
            drawing.view_vertex = one
        looks, work = [], drawing_annot._elements
        drawing_annot._elements = lambda *a: looks.append(1) or work(*a)
        try:
            again = drawing_annot.elements(view)
            again[0][1]["kind"] = "changed by who asked"
            ok(what + ": not read again", not looks and drawing_annot.elements(view)[0][1]["kind"] != "changed by who asked")
            view.Scale = 0.25
            doc.recompute()
            drawing_annot.elements(view)
            ok(what + ": but once it is drawn again", len(looks) == 1, looks)
        finally:
            drawing_annot._elements = work
        edges = drawing_drawn.edges(view)
        if turn:
            ok(what + ": a turned view's edges are asked one by one", edges is None)
        else:
            ends = lambda edge: [round(c, 6) for v in edge.Vertexes for c in v.Point]  # noqa: E731
            alike = [ends(edge) == ends(drawing.view_edge(view, name)) for name, edge in edges]
            ok(what + ": its edges too", len(alike) == len(by_name) and all(alike), alike)
        asked, real = [], track.projected
        track.projected = lambda *a: asked.append(1) or real(*a)
        may, short = track._may_be, []
        try:
            for quick in (True, False):
                if not quick:
                    track._may_be = lambda _view, obj, info, _centre: range(len(obj.Shape.Vertexes if info["kind"] == "vertex" else obj.Shape.Edges))
                del asked[:]
                found = {name: track.source_of(view, name) for name, _info in drawing_annot.elements(view)}
                short.append((found, len(asked)))
        finally:
            track.projected, track._may_be = real, may
        (quickly, few), (slowly, many) = short
        ok(what + ": the same edges of the parts found", quickly == slowly and any(quickly.values()), (quickly, slowly))
        ok(what + ": with a tenth of the looks", few * 10 < many, (few, many))
    rounds, work = [], drawing_rounds._RADII.work
    drawing_rounds._RADII.work = lambda shape: rounds.append(1) or work(shape)
    try:
        drawing_rounds._RADII.forget()
        for _again in range(3):
            for source in bodies_:
                drawing_rounds._RADII.of(source)
        ok("read: each part's rounds are looked for once", len(rounds) == len(bodies_), len(rounds))
    finally:
        drawing_rounds._RADII.work = work


def _near(some, others):
    def flat(value):
        return [x for v in value for x in flat(v)] if isinstance(value, (tuple, list)) else [value]

    if [n for n, _i in some] != [n for n, _i in others]:
        return False
    for (_n, a), (_m, b) in zip(some, others):
        a = {k: v for k, v in a.items() if k not in ("a0", "a1", "am")}
        if a.keys() != b.keys() or a["kind"] != b["kind"]:
            return False
        for key in a:
            for x, y in zip(flat(a[key]), flat(b[key])):
                if x != y and not (isinstance(x, float) and abs(x - y) < 1e-9):
                    return False
    return True


def main():
    for part in (keeping, halves, boxes, setups, lists, sections, read_once):
        doc = App.newDocument("Parts")
        try:
            part(doc)
        except Exception as exc:
            import traceback

            ok(part.__name__, False, traceback.format_exc())
            del exc
        App.closeDocument(doc.Name)
    print("parts done %d checks, %d bad" % (_count[0], _bad[0]), flush=True)
