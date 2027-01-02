# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Partdown sketch into the plan's form: every shape once, as drawn, with an id of its own, and
the area as a tree over those ids. Pure logic (the format: docs/fission180/dev/briefs/partdown-plan.md)."""

import math

from . import gears, letters
from .evaluate import called_name, word_of
from .text import Trouble, unknown
from .values import number
from .vocabulary import CONSTRAINTS, PATH_PIECES, SHAPE_CHANGES, SHAPES
from ..i18n import tr

NEAR = 1e-7  # mm: the same place
MAX_SHAPES = 3000
MAX_DRAWN = 20000  # with every copy counted


def fields(said):
    """[(name, kind, may be left out)] of "width:num height:num?"."""
    out = []
    for piece in said.split():
        name, _colon, kind = piece.partition(":")
        out.append((name, kind.rstrip("?"), kind.endswith("?")))
    return out


class Sketch:
    """Reads the body of one sketch. out: its shapes, names, area and keeps."""

    def __init__(self, reader, statement):
        self.reader, self.statement = reader, statement
        self.shapes, self.names, self.keeps = [], {}, []
        self.known = {}  # name in the file: its TREE
        self.used, self.prefix, self.made = set(), "", 0
        self.drawn = {}  # name or id: how many shapes stand there, with every copy
        self.line = statement.line

    def read(self):
        before, self.reader.sketch = self.reader.sketch, self
        try:
            return self.drawing()
        finally:
            self.reader.sketch = before

    def drawing(self):
        for line in self.statement.body:
            if line.error is not None:
                raise line.error
            if line.off:
                continue
            self.line = line.line
            if line.word == "keep":
                self.keeps.append(self.keep(line))
            elif line.word == "let":
                raise Trouble(tr("A let stands above the sketch, not inside it."), line.line)
            else:
                self.define(line)
        drawn = [name for name in self.known if name not in self.used]
        if not drawn:
            raise Trouble(tr("This sketch has no shape in it."), self.statement.line)
        area = drawn[0] if len(drawn) == 1 else {"+": drawn}
        return {"shapes": self.shapes, "names": self.names, "area": area, "keeps": self.keeps}

    def define(self, line):
        name = line.name
        if name in self.known:
            raise Trouble(tr('The name "{name}" is given twice in this sketch.', name=name), line.line)
        self.prefix, self.made, before = name, 0, len(self.shapes)
        tree = self.tree(line.value)
        if isinstance(tree, str) and tree.startswith(name + ".") and tree not in self.known:
            for shape in self.shapes[before:]:
                if shape["id"] == tree:  # (one shape: it has the name itself)
                    shape["id"] = tree = name
        else:
            self.names[name] = tree
        for shape in self.shapes[before:]:
            if line.note:
                shape.setdefault("note", line.note)
        self.known[name] = tree
        self.drawn[name] = self.many(tree)

    def many(self, tree):
        """How many shapes a TREE draws: copies of copies, and sums of sums, soon come to millions."""
        if isinstance(tree, dict):
            ((_sign, parts),) = tree.items()
            found = sum(self.many(part) for part in parts)
        elif tree in self.drawn:
            found = self.drawn[tree]
        else:
            shape = next(s for s in reversed(self.shapes) if s["id"] == tree)
            found = 1
            if "of" in shape:
                copies = len(shape.get("at", [0])) if shape["kind"] == "repeat" else number(shape.get("count", 1))
                found = self.many(shape["of"]) * max(int(copies), 1)
            self.drawn[tree] = found
        if found > MAX_DRAWN:
            raise Trouble(tr("This sketch has more than {most} shapes, with every copy counted.", most=MAX_DRAWN), self.line)
        return found

    # ---- trees

    def tree(self, node):
        """The TREE of an expression of shapes; new shapes are added to the sketch."""
        self.reader.pay()
        if self.reader.formula_of(node) is not None and word_of(node) not in self.known:
            return self.reader.expanded(node, self.tree)
        if node.kind == "name":
            if node.value not in self.known:
                raise unknown(tr('Unknown shape "{word}".'), node.value, list(self.known), node.line)
            self.used.add(node.value)
            return node.value
        if node.kind == "sum":
            return self.joined(node)
        if node.kind == "both":
            out = self.tree(node.items[0])
            for part in node.items[1:]:
                out = {"&": [out, self.tree(part)]}
            return out
        name = called_name(node)
        if name is None:
            raise Trouble(tr("Here a shape such as rect(40, 20) should stand."), node.line)
        self.made += 1
        given = "%s.%d" % (self.prefix, self.made)
        try:
            if name in SHAPE_CHANGES:
                return self.changed(name, node, given)
            if name in SHAPES:
                return self.add(self.shape(name, node), given, node)
        except Trouble as trouble:
            raise trouble.at(node.line)
        raise unknown(tr('Unknown shape "{word}".'), name, list(SHAPES) + list(SHAPE_CHANGES), node.line)

    def joined(self, node):
        out = self.tree(node.items[0][1])
        for sign, part in node.items[1:]:
            more = self.tree(part)
            if sign == "+" and isinstance(out, dict) and "+" in out:
                out["+"].append(more)
            else:
                out = {sign: [out, more]}
        return out

    def add(self, shape, given, node):
        if len(self.shapes) >= MAX_SHAPES:
            raise Trouble(tr("This sketch has more than {most} shapes.", most=MAX_SHAPES), node.line)
        self.shapes.append(dict({"id": given}, line=node.line, **shape))
        return given

    def changed(self, name, node, given):
        reader = self.reader
        words = fields(SHAPE_CHANGES[name])
        first = ["of"] + ([words[0][0]] if name in ("offset", "round", "turn") else [])
        options = reader.options(node, first, [w[0] for w in words])
        out = {"kind": name, "of": self.tree(reader.need(options, "of", node))}
        for word, kind, _may in words:
            if word not in options:
                continue
            out[word] = reader.read(kind, options[word])
            if word == "at" and name == "repeat":
                if isinstance(out["at"], dict):
                    raise Trouble(tr("from() names faces; a sketch has none."), node.line)
                if reader.layout is not None:
                    out["layout"] = reader.layout
        if name == "mirror":
            if out.get("across") not in ("x", "y"):
                raise Trouble(tr("mirror() of a shape goes across: x or across: y."), node.line)
            out.setdefault("at", 0)
        else:
            missing = [w for w in ("by", "angle", "count", "at") if w in [x[0] for x in words] and w not in out]
            if missing:
                raise Trouble(tr("{name}() needs its {option}.", name=name, option=missing[0]), node.line)
        return self.add(out, given, node)

    # ---- the shapes themselves

    def shape(self, name, node):
        if name in ("path", "stroke"):
            return self.path(node, name)
        reader = self.reader
        first, more = (fields(part) for part in SHAPES[name])
        options = reader.options(node, [f[0] for f in first], [f[0] for f in more])
        out = {"kind": name}
        for word, kind, _may in first:
            out[word] = reader.read(kind, reader.need(options, word, node))
        for word, kind, _may in more:
            if word in options:
                out[word] = reader.read(kind, options[word])
        check = getattr(self, "check_" + name, None)
        if check is not None:
            check(out, node)
        return out

    def positive(self, out, node, *words):
        for word in words:
            if word in out and number(out[word]) <= 0:
                raise Trouble(tr("{shape}: {option} has to be larger than 0.", shape=out["kind"], option=word), node.line)

    def corners(self, out, many, node):
        corner = out.get("corner")
        for value in corner if isinstance(corner, list) else [corner or 0]:
            if number(value) < 0:
                raise Trouble(tr("A corner's radius cannot be below 0."), node.line)
        if isinstance(corner, list) and len(corner) != many:
            raise Trouble(tr("There are {corners} corners and {radii} radii.", corners=many, radii=len(corner)), node.line)

    def check_rect(self, out, node):
        self.positive(out, node, "width", "height")
        self.corners(out, 4, node)
        if isinstance(out.get("corner"), list) and len({number(v) for v in out["corner"]}) > 1:
            raise Trouble(
                tr("Which radius belongs to which corner of a rect is not known for sure: draw it as a"
                " polygon, whose corners follow its points."),
                node.line,
            )

    def check_circle(self, out, node):
        if ("d" in out) == ("r" in out):
            raise Trouble(tr("circle() needs its d (or its r)."), node.line)
        self.positive(out, node, "d", "r")

    def check_slot(self, out, node):
        for word in ("from", "to", "width"):
            if word not in out:
                raise Trouble(tr("slot() needs its {option}.", option=word), node.line)
        self.positive(out, node, "width", "end_width")
        if _apart(out["from"], out["to"]) < NEAR:
            raise Trouble(tr("The two ends of this slot are in the same place."), node.line)

    def check_polygon(self, out, node):
        points = out["points"]
        if len(points) > 2 and _apart(points[0], points[-1]) < NEAR:
            points.pop()
        if len(points) < 3:
            raise Trouble(tr("A polygon needs at least 3 points."), node.line)
        self.corners(out, len(points), node)

    def check_ngon(self, out, node):
        if "across" not in out or number(out["count"]) < 3:
            raise Trouble(tr("ngon() needs 3 sides or more, and across: the size over its flats."), node.line)
        self.positive(out, node, "across")
        self.reader.remark(
            node.line, tr("Which way an ngon points is not written down; it is read with a corner on +x.")
        )

    def check_ellipse(self, out, node):
        self.positive(out, node, "width", "height")

    def check_spline(self, out, node):
        points = out["points"]
        if len(points) > 2 and _apart(points[0], points[-1]) < NEAR:
            points.pop()
        if len(points) < 3:
            raise Trouble(tr("A closed spline needs at least 3 points."), node.line)
        _no_twins(points + points[:1], node)

    def check_outline(self, out, node):
        if self.statement.more["on"].kind == "name":
            raise Trouble(tr("outline() is the edge of a face: this sketch is not on a face."), node.line)

    def path(self, node, name):
        """path(start, line(to), arc(to, ...), spline(points)); a stroke has a width besides."""
        reader = self.reader
        given = node.items[1:]
        known = ("width",) if name == "stroke" else ()
        for word, part in node.named:
            if word not in known:
                raise unknown(tr('Unknown option of {name}(): "{word}".', name=name), word, known or ("line", "arc", "spline"), part.line)
        if not given:
            raise Trouble(tr("{name}() begins with a point.", name=name), node.line)
        out = {"kind": name}
        if name == "stroke":
            named = dict(node.named)
            out["width"] = reader.read("num", reader.need(named, "width", node))
            self.positive(out, node, "width")
            if len(given) == 1:  # (a list of points instead of a start and pieces)
                points = reader.read("flats", given[0])
                pieces = [
                    {"id": "seg[%d]" % i, "kind": "line", "from": a, "to": b}
                    for i, (a, b) in enumerate(zip(points, points[1:]))
                ]
                if not pieces:
                    raise Trouble(tr("A stroke() needs two points or more."), node.line)
                for piece in pieces:
                    if _apart(piece["from"], piece["to"]) < NEAR:
                        raise Trouble(tr("Two points of this stroke are in the same place."), node.line)
                return self.stroked(dict(out, pieces=pieces), node)
        at, pieces = reader.read("flat", given[0]), []
        for part in given[1:]:
            pieces.append(self.piece(part, at, len(pieces)))
            at = pieces[-1]["to"] if "to" in pieces[-1] else pieces[-1]["points"][-1]
        if not pieces:
            raise Trouble(tr("{name}() has a start and no line, arc or spline behind it.", name=name), node.line)
        first = pieces[0].get("from") or pieces[0]["points"][0]
        if name == "path" and _apart(first, at) > NEAR:
            pieces.append(
                {"id": "seg[%d]" % len(pieces), "kind": "line", "from": at, "to": first, "closing": True}
            )
        if name == "path" and (len(pieces) < 2 and pieces[0]["kind"] == "line"):
            raise Trouble(tr("This path has no area."), node.line)
        out["pieces"] = pieces
        if name == "stroke":
            return self.stroked(out, node)
        if any(piece.get("smooth") for piece in pieces):
            from . import shapes  # (it needs this file)

            try:
                shapes.rows(out)  # (says what is wrong with it now, at its line)
            except Trouble as trouble:
                raise trouble.at(node.line)
        return out

    def stroked(self, out, node):
        from . import strokes  # (it needs shapes.py, which needs this file)

        self.reader.remark(node.line, strokes.TOLD)
        strokes.chain(out)  # (says what is wrong with it now, at its line)
        return out

    def check_text(self, out, node):
        self.reader.remark(node.line, letters.check(out))

    def check_import(self, out, node):
        from . import drawings  # (it needs shapes.py, which needs this file)

        name = out["file"]
        if not name.lower().endswith(drawings.ENDINGS):
            raise Trouble(tr("import() in a sketch takes an SVG or a DXF file, not {file}.", file=name), node.line)
        if self.reader.drawing is None:
            raise Trouble(tr('The file "{file}" is not among the files that came along.', file=name), node.line)
        self.reader.remark(node.line, drawings.check(out, name, self.reader.drawing(name, node.line)))

    def check_gear(self, out, node):
        if "module" not in out:
            raise Trouble(tr("gear() needs module:, the size of its teeth."), node.line)
        self.positive(out, node, "count", "module")
        why = gears.refuse(out)
        if why:
            raise Trouble(why, node.line)
        self.reader.remark(node.line, gears.TOLD)
        gears.flank(out)

    def piece(self, node, at, index):
        reader, name = self.reader, called_name(node)
        if reader.formula_of(node) is not None:
            return reader.expanded(node, lambda body: self.piece(body, at, index))
        if name not in PATH_PIECES:
            if name is None:
                raise Trouble(tr("Along a path stand line(...), arc(...) and spline(...)."), node.line)
            raise unknown(tr('Unknown piece of a path: "{word}".'), name, PATH_PIECES, node.line)
        out = {"id": "seg[%d]" % index, "kind": name}
        if name == "spline":
            options = reader.options(node, ["points"], ["smooth"])
            points = [at] + reader.read("flats", reader.need(options, "points", node))
            _no_twins(points, node)
            out["points"], out["smooth"] = points, None
            if "smooth" in options:
                out["smooth"] = reader.read("word:start end both", options["smooth"])  # no-tr
                reader.remark(node.line, SMOOTH)
            return out
        options = reader.options(node, ["to"], ["through", "center", "radius", "way"] if name == "arc" else [])
        out["from"], out["to"] = at, reader.read("flat", reader.need(options, "to", node))
        if name == "line":
            if _apart(at, out["to"]) < NEAR:
                raise Trouble(tr("This line ends where it begins."), node.line)
            return out
        for word, kind in (("through", "flat"), ("center", "flat"), ("radius", "num"), ("way", "word:cw ccw")):  # no-tr
            if word in options:
                out["by" if word == "center" else word] = reader.read(kind, options[word])
        return _arc(out, node)

    # ---- keep

    def keep(self, line):
        """A condition of the sketch: {"what": "length", "of": [...], "value": NUM, "text"}."""
        node, value = line.value, None
        if node.kind == "compare":
            if node.value != "==":
                raise Trouble(tr("keep says what is equal, with ==."), line.line)
            node, wanted = node.items
            value = self.reader.read("angle" if called_name(node) == "angle" else "num", wanted)
        name = called_name(node)
        if name not in CONSTRAINTS:
            raise unknown(tr('Unknown condition "{word}".'), name or line.text, CONSTRAINTS, line.line)
        out = {"what": name, "of": [self.held(n) for n in node.items[1:]], "line": line.line}
        out["text"] = line.text
        if value is not None:
            out["value"] = value
        return out

    def held(self, node):
        """triangle.edge[1]: {"shape": "triangle", "name": "edge", "index": 1}, or a point."""
        if node.kind == "list":
            return self.reader.read("flat", node)
        if node.kind == "name" and node.value in ("x", "y"):
            return {"axis": node.value}
        if node.kind == "name":
            if node.value not in self.known:
                raise unknown(tr('Unknown shape "{word}".'), node.value, list(self.known), node.line)
            return {"shape": node.value}
        return self.reader.piece(node)


SMOOTH = (
    tr("With smooth:, the file says which way a spline goes on, not how strongly. It leaves as fast as it would without:"
    " beside the points it runs through it can lie a little off.")
)


def _apart(a, b):
    return math.hypot(number(a[0]) - number(b[0]), number(a[1]) - number(b[1]))


def _no_twins(points, node):
    for i, (a, b) in enumerate(zip(points, points[1:])):
        if _apart(a, b) < NEAR:
            raise Trouble(tr("Points {first} and {second} of this spline are in the same place.", first=i + 1, second=i + 2), node.line)


def _arc(out, node):
    """Fills in center, radius and ccw of an arc from what the file gives."""
    ways = [w for w in ("through", "by", "radius") if w in out]
    if len(ways) != 1:
        raise Trouble(tr("arc() needs one of through:, center: or radius:."), node.line)
    if ways[0] != "through" and "way" not in out:
        raise Trouble(tr("This arc needs its way: cw (clockwise) or ccw."), node.line)
    if ways[0] == "through" and "way" in out:
        raise Trouble(tr("An arc through a point needs no way:."), node.line)
    out["given"] = {"by": "center"}.get(ways[0], ways[0])
    if ways[0] == "by":
        out["center"] = out.pop("by")
    try:
        return arc_again(out)
    except Trouble as trouble:
        raise trouble.at(node.line)


def arc_again(out):
    """The center, radius and direction of an arc worked out from its ends and what is given besides (again, when a
    parameter has moved them)."""
    a, b = ([number(v) for v in out[k]] for k in ("from", "to"))
    if out["given"] == "through":
        found = circle_through(a, [number(v) for v in out["through"]], b)
        if found is None:
            raise Trouble(tr("The three points of this arc lie on one line."))
        out["center"], out["ccw"] = found
        out["radius"] = math.dist(out["center"], a)
        return out
    out["ccw"] = out["way"] == "ccw"
    if out["given"] == "center":
        center = [number(v) for v in out["center"]]
        if abs(math.dist(center, a) - math.dist(center, b)) > 1e-4:
            raise Trouble(
                tr("This arc's start is {start} mm from its center and its end {end} mm.", start="%.4f" % (math.dist(center, a),), end="%.4f" % (math.dist(center, b),))
            )
        if math.dist(center, a) < NEAR:
            raise Trouble(tr("This arc begins in its own center."))
        out["radius"] = math.dist(center, a)
        return out
    size, half = number(out["radius"]), math.dist(a, b) / 2.0
    if half < NEAR or size < half - 1e-6:
        raise Trouble(tr("An arc of radius {radius} cannot reach from its start to its end.", radius="%g" % (size),))
    # the shorter arc: its center lies to the left of start -> end when it runs ccw
    far = math.sqrt(max(size * size - half * half, 0.0)) * (1 if out["ccw"] else -1)
    ux, uy = (b[0] - a[0]) / (2 * half), (b[1] - a[1]) / (2 * half)
    out["center"] = [(a[0] + b[0]) / 2.0 - uy * far, (a[1] + b[1]) / 2.0 + ux * far]
    return out


def circle_through(a, b, c):
    """([x, y] of the center, whether a -> b -> c runs counter-clockwise), None on one line."""
    ax, ay, bx, by = a[0] - c[0], a[1] - c[1], b[0] - c[0], b[1] - c[1]
    cross = ax * by - ay * bx
    if abs(cross) < 1e-12 * max(1.0, ax * ax + ay * ay, bx * bx + by * by):
        return None
    aa, bb = ax * ax + ay * ay, bx * bx + by * by
    x = (aa * by - bb * ay) / (2 * cross) + c[0]
    y = (bb * ax - aa * bx) / (2 * cross) + c[1]
    return [x, y], cross > 0

