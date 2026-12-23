"""How much two Gerber or drill files differ, and where.

    python3 tools/fission180/ecad/compare_gerbers.py ours.gtl kicads.gtl [--png difference.png]
    python3 tools/fission180/ecad/compare_gerbers.py ours/ kicads/ [--png folder/]

Two folders: files are paired by what they say they are for (the X2 attribute FileFunction, or
else by their name). Both files are read by our own reader (ecad/gerber_read.py) and drawn into
pictures; what one has and the other has not, further than --tolerance (0.02 mm) from the
other's edge, is a difference. The places are in the files' own millimetres, y upwards.

    --step 0.01       the size of a picture point in mm (grows by itself for a large board)
    --move 10,-5      the first file is moved by this first
    --align           move the first so that the lower left corners of both fall together
    --json            the answer as JSON
    --attributes      flashes and tracks must carry the same nets and pads too

The answer's exit code: 0 the same, 1 different, 2 it could not compare.

    import compare_gerbers
    answer = compare_gerbers.compare("a.gbr", "b.gbr")     answer.same, .only_a, .only_b, .places
"""

import argparse
import collections
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import raster  # noqa: E402
from raster import MM, gerber_read  # noqa: E402

TOLERANCE = 0.02


@dataclass
class Answer:
    a: str
    b: str
    area_a: float = 0.0  # mm2
    area_b: float = 0.0
    raw: float = 0.0  # mm2 that differ, edges and all
    only_a: float = 0.0  # mm2 beyond the tolerance
    only_b: float = 0.0
    step: float = 0.0  # mm
    places: list = field(default_factory=list)  # the biggest first
    problems: list = field(default_factory=list)  # what the reader did not understand
    attributes: list = field(default_factory=list)

    @property
    def same(self):
        return not self.only_a and not self.only_b and not self.attributes

    def text(self, most=8):
        line = "%s  %s | %s: %.3f and %.3f mm2" % (
            "same  " if self.same else "DIFFER",
            Path(self.a).name,
            Path(self.b).name,
            self.area_a,
            self.area_b,
        )
        line += ", %.4f mm2 of edges" % self.raw
        lines = [line]
        if self.only_a or self.only_b:
            lines.append("    only in A %.4f mm2, only in B %.4f mm2" % (self.only_a, self.only_b))
        for place in self.places[:most]:
            lines.append(
                "    only in %(in)s at %(x).3f, %(y).3f: %(area).4f mm2 in %(wide).3f x %(high).3f"
                % place
            )
        if len(self.places) > most:
            lines.append("    and %d more places" % (len(self.places) - most))
        lines += ["    " + one for one in self.attributes[:most]]
        lines += ["    note: " + one for one in self.problems[:most]]
        return "\n".join(lines)


def _clusters(image, frame, which):
    """The differing points as places: points that touch, or nearly, are one."""
    rows, columns = np.nonzero(image)
    if not len(rows):
        return []
    # Cells of 16 points; cells that touch belong together.
    size = 16
    cells = collections.defaultdict(list)
    for index, key in enumerate(zip((rows // size).tolist(), (columns // size).tolist())):
        cells[key].append(index)
    places, seen = [], set()
    for key in cells:
        if key in seen:
            continue
        seen.add(key)
        todo, mine = [key], []
        while todo:
            r, c = todo.pop()
            mine += cells[(r, c)]
            for near in ((r + i, c + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                if near in cells and near not in seen:
                    seen.add(near)
                    todo.append(near)
        r, c = rows[mine], columns[mine]
        x, y = frame.place((r.min() + r.max()) / 2, (c.min() + c.max()) / 2)
        places.append(
            {
                "in": which,
                "x": round(float(x), 4),
                "y": round(float(y), 4),
                "wide": round(float(c.max() - c.min() + 1) * frame.step / MM, 4),
                "high": round(float(r.max() - r.min() + 1) * frame.step / MM, 4),
                "area": round(len(mine) * frame.point, 6),
            }
        )
    return places


def _marks(layer, move):
    """{(kind, place): (net, pad)} of the flashes and tracks, for --attributes."""
    found = collections.Counter()
    for item in layer.items:
        net = ",".join(item.attributes.get(".N", ()))
        pad = "-".join(item.attributes.get(".P", ())[:2])
        if isinstance(item, gerber_read.Flash):
            found[("flash", item.x + move[0], item.y + move[1], net, pad)] += 1
        elif isinstance(item, gerber_read.Stroke):
            ends = sorted((x + move[0], y + move[1]) for x, y in (item.start, item.end))
            found[("track", *ends[0], *ends[1], net, pad)] += 1
    return found


def _marks_differ(a, b, move):
    one, two = _marks(a, move), _marks(b, (0, 0))
    lines = []
    for which, extra in (("A", one - two), ("B", two - one)):
        for mark in sorted(extra, key=str):
            place = " to ".join(
                "%.4f, %.4f" % (mark[n] / MM, mark[n + 1] / MM) for n in range(1, len(mark) - 2, 2)
            )
            lines.append(
                "only in %s: %s at %s, net %r, pad %r" % (which, mark[0], place, *mark[-2:])
            )
    return lines


def compare(
    a, b, step=0.01, tolerance=TOLERANCE, move=(0, 0), align=False, png=None, attributes=False
):
    """Compares two files, or two gerber_read.Layer. Lengths in mm."""
    names, layers = [], []
    for one in (a, b):
        if isinstance(one, gerber_read.Layer):
            names.append(one.function or one.kind)
            layers.append(one)
        else:
            names.append(str(one))
            layers.append(gerber_read.read_file(one))
    answer = Answer(*names)
    for which, layer in zip("AB", layers):
        answer.problems += ["%s: %s" % (which, one) for one in layer.problems]
    move = (round(move[0] * MM), round(move[1] * MM))
    boxes = [layer.bounds() for layer in layers]
    if boxes[0] and boxes[1] and align:
        move = (boxes[1][0] - boxes[0][0], boxes[1][1] - boxes[0][1])
    if boxes[0]:
        x1, y1, x2, y2 = boxes[0]
        boxes[0] = (x1 + move[0], y1 + move[1], x2 + move[0], y2 + move[1])
    boxes = [box for box in boxes if box]
    if attributes:
        answer.attributes = _marks_differ(*layers, move)
    if not boxes:
        return answer
    box = [min(b[n] for b in boxes) for n in (0, 1)] + [max(b[n] for b in boxes) for n in (2, 3)]
    frame = raster.Frame(box, round(step * MM))
    one, two = raster.draw(layers[0], frame, move), raster.draw(layers[1], frame)
    # At least one point: whether a point's middle is inside is a matter of luck at an edge.
    near = max(1, round(tolerance * MM / frame.step))
    answer.step = frame.step / MM
    answer.area_a, answer.area_b = (float(i.sum() * frame.point) for i in (one, two))
    answer.raw = float((one ^ two).sum() * frame.point)
    if answer.raw:
        more = one & ~raster.grown(two, near)
        less = two & ~raster.grown(one, near)
        answer.only_a, answer.only_b = (float(i.sum() * frame.point) for i in (more, less))
        answer.places = _clusters(more, frame, "A") + _clusters(less, frame, "B")
        answer.places.sort(key=lambda place: -place["area"])
    else:
        more = less = None
    if png:
        _picture(png, one, two, more, less)
    return answer


def _picture(path, one, two, more, less):
    """Grey: both. Red: only A, blue: only B, strong where it is beyond the tolerance."""
    pixels = np.full((*one.shape, 3), 255, dtype=np.uint8)
    pixels[one & two] = (190, 190, 190)
    pixels[one & ~two] = (255, 170, 170)
    pixels[two & ~one] = (170, 190, 255)
    if more is not None:
        pixels[raster.grown(more, 2)] = (220, 0, 0)
        pixels[raster.grown(less, 2)] = (0, 60, 220)
    smaller = max(1, max(one.shape) // 4000)
    raster.save_png(path, pixels[::-smaller, ::smaller])


def _function(path):
    """What a file is for, so that ours and KiCad's find each other."""
    try:
        layer = gerber_read.read_file(path)
    except (gerber_read.NotGerber, OSError):
        return None
    return layer.function or None


def pairs(folder_a, folder_b):
    """[(what, file or None, file or None)] of two folders."""
    sides = []
    for folder in (folder_a, folder_b):
        found = {}
        for path in sorted(Path(folder).rglob("*")):
            if not path.is_file() or path.suffix.lower() in (
                *(".gbrjob .json .csv .pos .zip .txt .pdf .png .svg .html".split()),
            ):
                continue
            what = _function(path)
            if what is None or what.startswith("Other,User") or what in found:
                what = path.stem.split("-")[-1]
            found[what] = path
        sides.append(found)
    names = list(sides[1]) + [name for name in sides[0] if name not in sides[1]]
    return [(name, sides[0].get(name), sides[1].get(name)) for name in names]


def compare_folders(folder_a, folder_b, png=None, **options):
    """[(what, Answer, or a text where only one side has the file)]"""
    answers = []
    for what, a, b in pairs(folder_a, folder_b):
        if a is None or b is None:
            answers.append((what, "only in %s: %s" % ("B" if a is None else "A", (a or b).name)))
            continue
        picture = Path(png) / (what.replace(",", "_") + ".png") if png else None
        answers.append((what, compare(a, b, png=picture, **options)))
    return answers


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("a")
    parser.add_argument("b")
    parser.add_argument("--step", type=float, default=0.01)
    parser.add_argument("--tolerance", type=float, default=TOLERANCE)
    parser.add_argument("--move", default="0,0")
    parser.add_argument("--align", action="store_true")
    parser.add_argument("--attributes", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--png")
    asked = parser.parse_args(argv)
    options = {
        "step": asked.step,
        "tolerance": asked.tolerance,
        "move": tuple(float(v) for v in asked.move.split(",")),
        "align": asked.align,
        "attributes": asked.attributes,
        "png": asked.png,
    }
    try:
        if Path(asked.a).is_dir() and Path(asked.b).is_dir():
            if asked.png:
                Path(asked.png).mkdir(parents=True, exist_ok=True)
            answers = compare_folders(asked.a, asked.b, **options)
        else:
            answers = [("", compare(asked.a, asked.b, **options))]
    except (OSError, gerber_read.NotGerber) as error:
        print("[Fission 180] %s" % error, file=sys.stderr)
        return 2
    if asked.json:
        shown = [
            {"what": what, **(asdict(one) if isinstance(one, Answer) else {"missing": one})}
            for what, one in answers
        ]
        print(json.dumps(shown, indent=1))
    else:
        for what, one in answers:
            print(one.text() if isinstance(one, Answer) else "DIFFER  %s: %s" % (what, one))
    return 0 if all(isinstance(one, Answer) and one.same for _, one in answers) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
