# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown's stroke() in FreeCAD without a window: against OpenCASCADE's own offset, after a changed parameter or text,
and as the sketch says its numbers. Run by Fission180Tests/unit/test_partdown_freecad.py. Prints
"partdown OK|BAD <what>" per check and "partdown strokes done <n>"."""

import traceback

import FreeCAD as App
import Part

from . import partdown_follow_check as follow_check
from .partdown_build_check import built, solid
from .partdown_follow_check import follows, new_text, read_back, say, text_of

LINES = "a = stroke([[0, 0], [p, 0], [p, 25]], width: 2)"


def strokes():
    """The straight ones have dimensions, the others stand fixed; both follow."""
    follows("a stroke, its points", LINES, 20, 30, back=True)
    follows("a stroke, its width", "a = stroke([[0, 0], [30, 0], [40, 25]], width: p)", 2, 3, back=True)
    follows("a slanted stroke", "a = stroke([[1, 2], [30, 5], [p, 25], [60, 25]], width: 4)", 40, 45)
    follows("a stroke that crosses itself", "a = stroke([[0, 0], [30, 0], [30, 20], [p, 20], [p, -20]], width: 4)", 12, 15)
    follows("a turned stroke", "a = turn(stroke([[0, 0], [20, 0], [20, 25]], width: 2), t)", 20, 30, "t")
    follows("a stroke and its mirror image", "b = stroke([[5, 0], [p, 0], [p, 25]], width: 2)\na = b + mirror(b, across: y)", 20, 30)
    follows("a stroke along an arc",
            "a = stroke([0, 0], line([p, 0]), arc([p, 10], center: [p, 5], way: ccw), line([0, 10]), width: 2)", 20, 26)  # fmt: skip
    follows("a stroke along a spline", "a = stroke([0, 0], spline([[15, p], [30, 0]]), width: 2)", 6, 9)
    follows("a stroke cut out of a plate", "b = stroke([[-10, 0], [p, 0]], width: 3)\nwhole = rect(40, 20) - b", 5, 8)


def pipe():
    """A stroke along a spline against a pipe of the same width, cut flat: OpenCASCADE's own offset."""
    doc, made = built({"a.part": text_of("a = stroke([0, 0], spline([[15, 9], [30, 0], [45, 12]]), width: 2)")})
    got, sketch = solid(made), follow_check.sketch_of(doc)
    line = next(g for g in sketch.Geometry if type(g).__name__ == "BSplineCurve")
    from fission180.partdown import sketches

    middle = sketches.spline([[0, 0], [15, 9], [30, 0], [45, 12]], False).toShape()
    exact = middle.Length * 2 * 5
    first, long = line.FirstParameter, line.LastParameter - line.FirstParameter
    points = [Part.Vertex(line.value(first + long * k / 40)) for k in range(41)]
    far = max(abs(middle.distToShape(point)[0] - 1.0) for point in points)
    say(got.isValid() and abs(got.Volume - exact) < 1e-2 and far < 1e-5,
        "a stroke along a spline: %.4f mm3 for %.4f, its side %.1e beside" % (got.Volume, exact, far))  # fmt: skip
    App.closeDocument(doc.Name)


def said():
    """It tells what the language does not write down, as a note; the sketch says its numbers; a changed text."""
    from fission180.partdown import plan

    found = plan.make({"files": {"a.part": text_of(LINES)}, "main": "a.part", "left_out": []})["findings"]
    say([f["level"] for f in found] == ["note"] and "stroke" in found[0]["reason"], "what a stroke() tells: %s" % found)
    read_back((("a stroke, its width", "a = stroke([[0, 0], [30, 0], [40, 25]], width: 2)", "a_width", 3, "width"),))
    new_text((
        ("a stroke", "a = stroke([[0, 0], [30, 0], [40, 25]], width: 2)", "[30, 0]", "[33, 4]"),
        ("a stroke with one more corner", "a = stroke([[0, 0], [30, 0], [40, 25]], width: 2)", "[30, 0]", "[30, 0], [35, 9]"),
        ("a stroke along a spline", "a = stroke([0, 0], spline([[15, 9], [30, 0]]), width: 2)", "[15, 9]", "[15, 6]"),
    ))  # fmt: skip


def written():
    """A point that a person moved is written into both pieces that meet there; round the end there is no other."""
    from fission180.partdown import plan, update, values

    source = {"files": {"a.part": text_of("a = stroke([[0, 0], [30, 0], [40, 25]], width: 3)")}, "main": "a.part"}
    step = plan.make(dict(source, left_out=[]))["parts"][0]["steps"][0]
    done = [update.write(step, "shapes.a.pieces." + path, point)
            for path, point in (("1.to", [50, 25]), ("0.from", [-5, 1]), ("0.to", [30, 2]))]  # fmt: skip
    ends = [[values.number(c) for c in piece[key]] for piece in step["shapes"][0]["pieces"] for key in ("from", "to")]
    say(all(done) and ends == [[-5, 1], [30, 2], [30, 2], [50, 25]], "moved points of a stroke: %s" % ends)


def main():
    for check in (strokes, pipe, said, written):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-1500:].replace("\n", " / ")))
        for doc in list(App.listDocuments().values()):
            App.closeDocument(doc.Name)
    print("partdown strokes done %d" % follow_check._checks["n"], flush=True)
