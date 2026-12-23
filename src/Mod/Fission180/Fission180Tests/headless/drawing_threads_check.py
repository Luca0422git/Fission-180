# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawings of modeled threads (drawing_light.py, thread_turns.py), in real FreeCAD without a window: run by
Fission180Tests/unit/test_drawing_threads_freecad.py. Prints "threads ok|BAD <what>", last "threads done <n> checks, <m> bad".

Work is counted, not timed: how often a light copy is made, and how many faces one line search looks at. The lines are
compared with those of the part's own faces as points on lines; what should be seen, with rays to the viewer."""

import math
import os
import tempfile

import FreeCAD as App
import Part

from fission180 import drawing, drawing_light, thread, thread_turns

V = App.Vector
GAP = 0.06  # mm: a dashed line of the light solid has a gap this near its ends once a turn, here and there
_count, _bad = [0], [0]


def _print(ok, what):
    _count[0] += 1
    _bad[0] += not ok
    print("threads %s %s" % ("ok" if ok else "BAD", what), flush=True)


def _body(doc, shape, name, component=None):
    body = doc.addObject("PartDesign::Body", name)
    if component is not None:
        component.addObject(body)
    base = body.newObject("PartDesign::Feature", "Base")
    base.Shape = shape
    body.Tip = base
    return body, base


def _side(shape, radius):
    for number, face in enumerate(shape.Faces, 1):
        if type(face.Surface).__name__ == "Cylinder" and abs(face.Surface.Radius - radius) < 1e-6:
            return "Face%d" % number


def stud(doc, name, modeled=True, component=None):
    """A stud of 10 with a head like a brick, M10x1.5 on its last 9 mm: six turns."""
    shape = Part.makeCylinder(5, 16).fuse(Part.makeBox(16, 12, 5, V(-8, -6, -5))).removeSplitter()
    body, base = _body(doc, shape, name, component)
    step = thread.make(
        body, base, [_side(shape, 5)], {"modeled": modeled, "full_length": False, "length": 9.0, "from_end": True})  # fmt: skip
    return body, step


def _lines(view, hidden=False):
    """The view's lines as rows of points."""
    rows = []
    for edge in view.getHiddenEdges(True) if hidden else view.getVisibleEdges(True):
        row = edge.discretize(Deflection=0.002)
        long = [q for a, b in zip(row, row[1:]) for q in [a + (b - a) * (i / max(1, int((b - a).Length))) for i in range(max(1, int((b - a).Length)))]]
        rows.append(long + row[-1:])
    return rows


def _far(rows, others, off):
    """How many of the points of `rows` lie further than `off` from the lines `others`, and of how many."""
    cells = {}
    for row in others:
        for a, b in zip(row, row[1:]):
            for p in (a, b):
                cells.setdefault((round(p.x), round(p.y)), []).append((a, b))
    bad = total = 0
    for row in rows:
        for p in row:
            total += 1
            near = [s for i in (-1, 0, 1) for j in (-1, 0, 1) for s in cells.get((round(p.x) + i, round(p.y) + j), ())]
            bad += not any(_gap(p, a, b) < off for a, b in near)
    return bad, total


def _gap(p, a, b):
    way = b - a
    share = 0.0 if way.Length < 1e-12 else max(0.0, min(1.0, (p - a).dot(way) / way.dot(way)))
    return math.hypot(*(p - (a + way * share))[:2])


def _wrong(view, shapes):
    """Judged by rays: of points on the parts' edges that can be seen (nothing in front of them) how many are not drawn
    visible, of those clearly behind something how many are not drawn hidden, and how many points there were."""
    import MeshPart

    axes, centre, way = drawing.axes_of(view), drawing.centre_of(view), V(view.Direction)
    meshes = [MeshPart.meshFromShape(Shape=s, LinearDeflection=0.02, AngularDeflection=0.2) for s in shapes]
    seen, behind = [], []
    for shape in shapes:
        for edge in shape.Edges:
            if edge.Degenerated or len(shape.ancestorsOfType(edge, Part.Face)) < 2:
                continue  # (a seam is no line)
            first, last = edge.ParameterRange
            count = max(2, int(edge.Length / 1.3))
            for i in range(1, count):
                p = edge.valueAt(first + (last - first) * (i + 0.17) / count)
                hits = [(V(*h) - p).dot(way) for m in meshes for h in m.foraminate(tuple(p), tuple(way)).values()]
                flat = drawing.core.to_view(axes, centre, tuple(p))
                if not hits or max(hits) < 0.03:
                    seen.append(V(flat[0], flat[1], 0))
                elif max(hits) > 0.2:
                    behind.append(V(flat[0], flat[1], 0))
    visible, hidden = _lines(view), _lines(view, True)
    return (_far([[p] for p in seen], visible, 0.03)[0], _far([[p] for p in behind], hidden + visible, GAP)[0],
            len(seen), len(behind))  # fmt: skip


def _page(doc, parts):
    return drawing.create_drawing(doc, parts, sheet="A3")


def check_solid():
    """The light solid: the same body, cut in turns, and cut right."""
    doc = App.newDocument("Solid")
    _part, step = stud(doc, "Stud")
    doc.recompute()
    shape = step.Shape
    made = thread_turns.light(shape)
    _print(made is not shape and made.isValid() and len(made.Solids) == 1, "a light solid of it: %d faces for %d" % (
        len(made.Faces), len(shape.Faces)))  # fmt: skip
    _print(abs(made.Volume - shape.Volume) < 1e-5 * shape.Volume and abs(made.Area - shape.Area) < 1e-6 * shape.Area,
           "the same volume and surface: %.4f and %.4f mm3" % (made.Volume, shape.Volume))  # fmt: skip
    longest = max(f.ParameterRange[3] - f.ParameterRange[2] for f in made.Faces if type(f.Surface).__name__ == "BSplineSurface")
    _print(longest < 1.6, "no face goes on for more than a turn and a half: %.2f" % longest)
    box = shape.BoundBox
    for name, turn in (("along", App.Rotation()), ("slanted", App.Rotation(V(1, 2, 3), 40)), ("across", App.Rotation(V(0, 1, 0), 90))):
        block = Part.makeBox(90, 90, 90, V(0.2, -45, -45))
        block.Placement = App.Placement(box.Center, turn)
        a, b = made.cut(block), shape.cut(block)
        _print(a.isValid() and abs(a.Volume - b.Volume) < 1e-4 * b.Volume, "cut %s: %.3f and %.3f mm3" % (name, a.Volume, b.Volume))
    loose = max(v.Tolerance for v in shape.Vertexes)
    _print(loose < 2e-5, "the part's own corners are as they were: %g" % loose)
    plain = Part.makeBox(1, 2, 3)
    _print(thread_turns.light(plain) is plain and not drawing_light.is_heavy(plain), "a part without threads is left alone")
    App.closeDocument(doc.Name)


def check_views():
    """Side, section and end of a stud in a component that was moved and turned; the same lines as of its own faces."""
    doc = App.newDocument("Views")
    comp = doc.addObject("App::Part", "Comp")
    comp.Placement = App.Placement(V(30, -12, 7), App.Rotation(V(0, 0, 1), 90))
    part, step = stud(doc, "Stud", component=comp)
    other, _step = stud(doc, "Other")
    doc.recompute()
    calls, plain = [], thread_turns.rewritten
    thread_turns.rewritten = lambda text: calls.append(1) or plain(text)
    del thread_turns._LIGHT[:], drawing_light._MADE[:]
    try:
        page = _page(doc, [part, other])
        front = drawing.add_base_view(page, [part, other], 100, 150, "Front", scale=1.0)
        side = drawing.add_projected(front, "Right", 220, 150)
        doc.recompute()
        drawing.refresh(page)
        _print(len(calls) == 1, "two studs alike in two views: worked out %d time(s)" % len(calls))
        copies = [o for o in doc.Objects if drawing_light.is_copy(o)]
        _print(len(copies) == 2 and set(front.Source) == set(copies) == set(side.Source), "one copy for each part, for all views")
        _print(drawing._view_sources(front) == [part, other], "what the view shows is the parts themselves")
        _print(not any(drawing._get(c.ViewObject, "Visibility", False) for c in copies if c.ViewObject), "the copies do not show")
        from fission180 import bodies

        shapes = [bodies.global_shape(p) for p in (part, other)]
        for view in (front, side):
            light, now = _lines(view), _wrong(view, shapes)
            keep = list(view.Source)
            view.Source = [part, other]
            view.recompute()
            before, old = _wrong(view, shapes), _lines(view)
            view.Source = keep
            view.recompute()
            _print(now[0] <= 0.005 * now[2] and now[1] <= 0.005 * now[3] and min(now[2:]) > 200,
                   "%s, by rays: %d of %d seen and %d of %d hidden points not drawn (the part's own faces: %d and %d)" % (
                       view.Label, now[0], now[2], now[1], now[3], before[0], before[1]))  # fmt: skip
            off, n = _far(light, old, 0.01)
            _print(off < 0.01 * n, "%s: %d of %d visible points are not in the drawing of its own faces" % (view.Label, off, n))
        comp.Placement.Base = V(50, -12, 7)
        doc.recompute()
        before = _lines(front)
        drawing.refresh(page)
        (off, n) = _far(_lines(front), before, 0.5)
        left = min(c.Shape.BoundBox.Center.x for c in copies), max(c.Shape.BoundBox.Center.x for c in copies)
        _print(abs(left[1] - 50) < 0.5 and off > 0.05 * n, "the component moved: its copy and its lines went along: %.2f" % left[1])
        _print(len(calls) == 1, "and nothing was worked out again")
        section = drawing.add_section(front, (30.0, 0.0), (30.0, 20.0), (60.0, 0.0), (300.0, 150.0))
        doc.recompute()
        _print(bool(section.getVisibleEdges()), "a section view from it")
    finally:
        thread_turns.rewritten = plain
    App.closeDocument(doc.Name)


def check_section():
    """The section through the axis: by hand the outline of half a stud, the same as of the part's own faces."""
    doc = App.newDocument("Section")
    part, _step = stud(doc, "Stud")
    doc.recompute()
    page = _page(doc, [part])
    front = drawing.add_base_view(page, [part], 100, 150, "Front", scale=1.0)
    doc.recompute()
    section = drawing.add_section(front, (0.0, -40.0), (0.0, 40.0), (60.0, 0.0), (220.0, 150.0))
    doc.recompute()
    light = _lines(section)
    front.Source = [part]
    front.recompute()
    section.touch()
    section.recompute()
    (more, n), (less, m) = _far(light, _lines(section), 0.01), _far(_lines(section), light, 0.01)
    _print(more == less == 0 and n > 100, "section: %d of %d and %d of %d points off" % (more, n, less, m))
    xs = [p.x for row in light for p in row]
    ys = [p.y for row in light for p in row]
    wide, high = sorted((max(xs) - min(xs), max(ys) - min(ys)))
    _print(abs(wide - 12) < 1e-3 and abs(high - 21) < 1e-3, "12 wide and 21 high: %.3f, %.3f" % (wide, high))
    App.closeDocument(doc.Name)


def check_end():
    """Seen along the axis (this never came back: without the repair the test runs into its time limit)."""
    doc = App.newDocument("End")
    part, step = stud(doc, "Stud", modeled=False)
    doc.recompute()
    page = _page(doc, [part])
    top = drawing.add_base_view(page, [part], 100, 150, "Top", scale=1.0)
    doc.recompute()
    _print(top.Source == [part] and tuple(top.Direction) == (0, 0, 1), "a cosmetic thread: the part itself, exactly from above")
    doc.UndoMode = 1
    doc.openTransaction("Modeled")
    thread.apply(step, (step.Faces[0], list(step.Faces[1])), dict(thread.read(step), modeled=True))
    _print(drawing_light.is_copy(top.Source[0]), "Modeled on: the view has the light copy before it is drawn again")
    doc.recompute()
    doc.commitTransaction()
    drawing.refresh(page)
    beside = (V(top.Direction) - V(0, 0, 1)).Length
    _print(0 < beside < 1e-5, "it looks a hair beside the axis: %g" % beside)
    xs = [p.x for row in _lines(top) for p in row]
    _print(abs(max(xs) - min(xs) - 16) < 1e-3, "the brick's 16 mm: %.4f" % (max(xs) - min(xs)))
    major = step.Shape.Volume and max(
        math.hypot(v.Point.x, v.Point.y) for f in thread_turns.light(step.Shape).Faces if type(f.Surface).__name__ == "BSplineSurface"
        for v in f.Vertexes)  # fmt: skip
    rounds = [math.hypot(p.x, p.y) for row in _lines(top) for p in row]
    _print(any(abs(r - major) < 0.01 for r in rounds), "a circle at the crest, %.3f from the middle" % major)
    doc.undo()
    doc.recompute()
    _print(not step.Modeled and top.Source == [part], "undo: cosmetic again, and the part itself")
    doc.redo()
    doc.recompute()
    drawing.refresh(page)
    _print(step.Modeled and drawing_light.is_copy(top.Source[0]), "redo")
    path = os.path.join(tempfile.mkdtemp(), "end.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    top = next(o for o in doc.Objects if drawing.is_view(o) and drawing.kind(o) == "BaseView")
    part = doc.getObject("Stud")
    _print(drawing_light.is_copy(top.Source[0]) and drawing_light.part_of(top.Source[0]) is part and bool(top.getVisibleEdges()),
           "saved and opened: the view, its copy and its lines are there")  # fmt: skip
    drawing.delete_objects(doc, [top])
    _print(not any(drawing_light.is_copy(o) for o in doc.Objects), "the view deleted: its copy went along")
    App.closeDocument(doc.Name)


def check_plain():
    """Parts without modeled threads are drawn from the parts themselves, exactly as before."""
    doc = App.newDocument("Plain")
    shapes = {
        "Plate": Part.makeBox(40, 30, 6).cut(Part.makeCylinder(4, 6, V(12, 12, 0))),
        "Ball": Part.makeSphere(9, V(60, 0, 0)),
        "Loft": Part.makeLoft([Part.Wire(Part.makeCircle(r, V(-40, 0, z))) for r, z in ((8, 0), (5, 9), (9, 20))], True),
    }
    parts = [_body(doc, shape, name)[0] for name, shape in shapes.items()]
    cosmetic, _step = stud(doc, "Cosmetic", modeled=False)
    doc.recompute()
    page = _page(doc, parts + [cosmetic])
    made = []
    for number, side in enumerate(("Front", "Top", "Right")):
        made.append(drawing.add_base_view(page, parts + [cosmetic], 60 + 90 * number, 150, side, scale=1.0))
    doc.recompute()
    drawing.refresh(page)
    exact = {"Front": (0, -1, 0), "Top": (0, 0, 1), "Right": (1, 0, 0)}
    for view, side in zip(made, exact):
        _print(view.Source == parts + [cosmetic] and max(abs(a - b) for a, b in zip(view.Direction, exact[side])) < 1e-12,
               "%s: the parts themselves, exactly from there" % side)  # fmt: skip
    _print(not any(drawing_light.is_copy(o) for o in doc.Objects), "no copy is made")
    App.closeDocument(doc.Name)


def check_tapped():
    """A tapped hole on a drawing gets a modeled thread: seen from above it is worked out in the light way at once."""
    from fission180 import hole
    from fission180.ai import headless

    host = headless.HeadlessHost(allow_overwrite=True)

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        if answer["is_error"]:
            raise RuntimeError(answer["text"])

    call("new_design", name="Tapped")
    call("primitive", kind="box", length=30, width=30, height=9)
    top_face = {"type": "plane", "normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
    call("hole", face=top_face, at=[15, 15, 9], extent="all", tap_type="tapped", designation="M10x1.5")
    doc = App.ActiveDocument
    part = next(o for o in doc.Objects if o.TypeId == "PartDesign::Body")
    page = _page(doc, [part])
    top = drawing.add_base_view(page, [part], 100, 150, "Top", scale=1.0)
    doc.recompute()
    _print(top.Source == [part], "not modeled: the plate itself")
    step = next(o for o in doc.Objects if o.TypeId == "PartDesign::Hole")
    hole.apply(step, dict(hole.read(step), modeled=True))
    beside = (V(top.Direction) - V(0, 0, 1)).Length
    _print(drawing_light.is_copy(top.Source[0]) and 0 < beside < 1e-5, "Modeled on: its copy, a hair beside the axis, before it is drawn")
    doc.recompute()
    light = thread_turns.light(part.Shape)
    _print(light is not part.Shape and abs(light.Volume - part.Shape.Volume) < 1e-5 * part.Shape.Volume and light.isValid(),
           "the light plate: %.4f and %.4f mm3" % (light.Volume, part.Shape.Volume))  # fmt: skip
    xs = [p.x for row in _lines(top) for p in row]
    _print(len(top.getVisibleEdges()) > 5 and abs(max(xs) - min(xs) - 30) < 1e-3, "30 wide, with the thread: %.4f" % (max(xs) - min(xs)))
    App.closeDocument(doc.Name)


CASES = {"tapped": check_tapped, "solid": check_solid, "views": check_views, "section": check_section, "end": check_end, "plain": check_plain}


def main(names=None):
    for name in names or os.environ.get("THREADS_CASES", "").split() or CASES:
        print("\nthreads start %s" % name, flush=True)
        try:
            CASES[name]()
        except Exception:
            import traceback

            _print(False, "%s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
    print("\nthreads done %d checks, %d bad" % (_count[0], _bad[0]), flush=True)
