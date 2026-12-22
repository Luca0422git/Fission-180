# SPDX-License-Identifier: LGPL-2.1-or-later
"""DIMENSIONS > Arrange Dimensions in real FreeCAD without a window; run by
Fission180Tests/unit/test_drawing_arrange_freecad.py. Prints "drawing arrange check BAD <what>"
for every failed check and "drawing arrange check done <n>" at the end.

The plate (drawing_fixtures.plate, 80 x 50 x 10, holes at (20, 15) and (60, 35)) in a Top view
at 1:1 at (150, 170), so its bottom edge is at y 145 and its left edge at x 110. Lengths 20,
60 and 80 from the left edge stand at y 133, 100 and 118: stacked at 8 mm they come to 133,
125 and 117; the same values in the AI tool, one undo step, saved and opened again."""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.gui import drawing_fixtures as fx
from fission180 import drawing, drawing_annot, drawing_arrange
from fission180 import drawing_arrange_core as core

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    line = "drawing arrange check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail)
    print(line.encode("ascii", "backslashreplace").decode(), flush=True)


def heights(dims):
    return [round(drawing_annot.dimension_line_offset(d)[1], 6) for d in dims]


def refused(work):
    try:
        work()
    except core.ArrangeError as exc:
        return str(exc)
    return ""


def make(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = fx.plate(doc)
    page = drawing.create_drawing(doc, [body], label=name)
    view = drawing.add_base_view(page, [body], 150.0, 170.0, orientation="Top", scale=1.0)
    doc.recompute()
    corner = drawing_annot.vertex_at(view, (-40.0, -25.0))
    right = drawing_annot.vertex_at(view, (40.0, -25.0))
    first = drawing.center_vertex(view, (-20.0, -10.0))
    second = drawing.center_vertex(view, (20.0, 10.0))
    add = drawing.add_dimension
    dims = {
        "20": add(view, [corner, first], "DistanceX", (120, 133)),
        "60": add(view, [corner, second], "DistanceX", (140, 100)),
        "80": add(view, [corner, right], "DistanceX", (150, 118)),
        "last": add(view, [second, right], "DistanceX", (180, 111)),
        "up": add(view, [corner, first], "DistanceY", (95, 152)),
    }
    doc.recompute()
    return doc, page, view, dims


def check_engine():
    doc, _page, _view, dims = make("Arrange")
    three = [dims["20"], dims["80"], dims["60"]]
    values = [drawing.dimension_value(d) for d in three]
    _print([round(v, 6) for v in values] == [20.0, 80.0, 60.0], "the lengths", values)
    _print(heights(three) == [133.0, 118.0, 100.0], "where they stand", heights(three))

    doc.openTransaction("Arrange Dimensions")
    moved = drawing_arrange.arrange(three[0], three[1:], "stack", 8.0)
    doc.commitTransaction()
    doc.recompute()
    _print(moved == 2, "two moved", moved)
    _print(heights(three) == [133.0, 117.0, 125.0], "stacked 8 mm apart", heights(three))
    _print(
        [round(drawing.dimension_value(d), 6) for d in three] == [20.0, 80.0, 60.0],
        "the lengths are the same",
    )
    doc.undo()
    doc.recompute()
    _print(heights(three) == [133.0, 118.0, 100.0], "one undo", heights(three))
    doc.redo()
    doc.recompute()
    _print(heights(three) == [133.0, 117.0, 125.0], "redo", heights(three))

    drawing_arrange.arrange(dims["20"], [dims["last"]], "align")
    _print(heights([dims["last"]]) == [133.0], "aligned", heights([dims["last"]]))
    said = refused(lambda: drawing_arrange.arrange(dims["20"], [dims["80"]], "align"))
    _print("Stack" in said, "overlapping lengths cannot stand on one line", said)
    said = refused(lambda: drawing_arrange.arrange(dims["20"], [dims["up"]]))
    _print("parallel" in said and dims["up"].Label in said, "an upright one is refused", said)
    said = refused(lambda: drawing_arrange.arrange(dims["20"], [dims["80"]], "stack", 2.0))
    _print("touch" in said, "too close is refused", said)
    _print(heights(three) == [133.0, 117.0, 125.0], "refused: nothing moved", heights(three))

    path = os.path.join(tempfile.mkdtemp(prefix="fission180_arrange_"), "arrange.FCStd")
    names = [d.Name for d in three]
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    doc.recompute()
    again = [doc.getObject(n) for n in names]
    _print(heights(again) == [133.0, 117.0, 125.0], "saved and opened again", heights(again))
    App.closeDocument(doc.Name)


def check_angles():
    """Two wedges with one corner: edges at 0, 30 and 90 degrees from it (at 1:1). The angles
    0-30, 30-90 and 0-90, their arcs 20, 45 and 21 mm out: stacked, 0-90 goes to 28 mm; aligned,
    30-90 comes to 20 mm beside 0-30."""
    import math

    import Part

    from Fission180Tests.headless import sim_benchmarks as helpers

    V = App.Vector
    doc = App.newDocument("ArrangeAngles")
    far = V(60, 60 * math.tan(math.radians(30)), 0)

    def wedge(points, height):
        return Part.Face(Part.makePolygon(points + points[:1])).extrude(V(0, 0, height))

    low = wedge([V(0, 0, 0), V(60, 0, 0), far], 10)
    high = wedge([V(0, 0, 0), far, V(0, 60, 0)], 20)
    body = helpers.make_body(doc, low.fuse(high), "Wedges")
    page = drawing.create_drawing(doc, [body], label="Angles")
    view = drawing.add_base_view(page, [body], 150.0, 150.0, orientation="Top", scale=1.0)
    doc.recompute()
    corner = (-30.0, -30.0)  # (the view's own middle is the 60 x 60 box's)

    def edge(degrees):
        for name, info in drawing_annot.elements(view):
            if info["kind"] != "line":
                continue
            ends = sorted((info["p1"], info["p2"]), key=lambda p: math.dist(p, corner))
            if math.dist(ends[0], corner) > 1e-3:
                continue
            way = math.atan2(ends[1][1] - corner[1], ends[1][0] - corner[0])
            if abs(math.degrees(way) - degrees) < 0.01:
                return name
        return None

    def add(a, b, middle, radius):
        x, y = drawing.local_to_page(view, corner)
        at = (
            x + radius * math.cos(math.radians(middle)),
            y + radius * math.sin(math.radians(middle)),
        )
        return drawing.add_dimension(view, [edge(a), edge(b)], "Angle", at)

    def radius(dim):
        x, y = drawing_annot.dimension_line_offset(dim)
        cx, cy = drawing.local_to_page(view, corner)
        return round(math.hypot(x - cx, y - cy), 4)

    base, beside, whole = add(0, 30, 15, 20), add(30, 90, 60, 45), add(0, 90, 45, 21)
    doc.recompute()
    values = [round(drawing.dimension_value(d), 4) for d in (base, beside, whole)]
    _print(values == [30.0, 60.0, 90.0], "the angles", values)
    drawing_arrange.arrange(base, [whole], "stack", 8.0)
    _print(radius(whole) == 28.0, "an angle stacks 8 mm out", radius(whole))
    drawing_arrange.arrange(base, [beside], "align")
    _print(radius(beside) == 20.0, "an angle comes onto the arc", radius(beside))
    doc.recompute()
    values = [round(drawing.dimension_value(d), 4) for d in (base, beside, whole)]
    _print(values == [30.0, 60.0, 90.0], "the angles are the same", values)
    said = refused(lambda: drawing_arrange.arrange(base, [whole], "align"))
    _print("Stack" in said, "overlapping angles cannot share an arc", said)
    App.closeDocument(doc.Name)


def check_ai():
    from fission180.ai import headless

    doc, _page, _view, dims = make("ArrangeAI")
    ids = [dims[k].Name for k in ("20", "80", "60")]

    host = headless.HeadlessHost()

    def call(**args):
        return headless.call("edit_drawing_dimension", args, host)["text"]

    answer = call(dimensions=ids, arrange="stack", spacing=10)
    three = [dims[k] for k in ("20", "80", "60")]
    _print(heights(three) == [133.0, 113.0, 123.0], "the AI tool stacks them", (heights(three), answer))
    answer = call(dimensions=ids, arrange="align")
    _print("Stack" in answer, "the AI tool says why not", answer)
    _print(heights(three) == [133.0, 113.0, 123.0], "and nothing moved", heights(three))
    App.closeDocument(doc.Name)


def main():
    for check in (check_engine, check_angles, check_ai):
        try:
            check()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            _print(False, check.__name__, repr(exc))
    print("drawing arrange check done %d" % _count[0], flush=True)
