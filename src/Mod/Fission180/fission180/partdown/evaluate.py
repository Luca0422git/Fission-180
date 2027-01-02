# SPDX-License-Identifier: LGPL-2.1-or-later
"""Works out the expressions of a Partdown file: numbers, points, faces, edges, planes, places.
Pure logic; each read_<kind>() gives the plan's form (docs/fission180/dev/briefs/partdown-plan.md).

A name means what the file has said above the line; nothing else can be reached from a file. Work
is counted (Reader.pay), over all files of a design together, so that a formula which doubles
itself a thousand times is refused in seconds instead of filling the memory."""

from . import units, values
from .text import UNITS, Trouble, either, unknown
from .values import MAX_COUNT, Quantity, num, plain
from .vocabulary import EDGE_WORDS, FACE_WORDS, PLANES, SIDES, WITH_PIECE, X_OF_FACE
from ..i18n import tr, trn

MAX_WORK = 600000  # pieces of expressions worked out for one design
MAX_LIST = 200000  # numbers in one list, with all that is in the lists in it
MAX_DEEP = 30  # formulas that use formulas
LISTS = "row grid ring spread mirrored plot placed scaled".split()  # no-tr
COPIES = ("repeat", "spin", "mirror")


class Entry:
    """What a name means. kind: "number", "list", "text", "formula", "step", "sketch", "frame",
    "part", "assembly" or "broken" (its own line could not be read)."""

    __slots__ = ("kind", "value", "line", "op")

    def __init__(self, kind, value, line=0, op=None):
        self.kind, self.value, self.line, self.op = kind, value, line, op


class Points(list):
    """A list of points that remembers how the file made it (layout: a row, a ring ...) and how
    many numbers are in it and its lists (weight)."""

    layout = weight = None


def word_of(node):
    """The text of a node that is a plain name, or None."""
    return node.value if node.kind == "name" else None


def called_name(node):
    """The plain name that a call calls, or None."""
    return word_of(node.items[0]) if node.kind == "call" else None


class Reader:
    """The names of one file and what they mean.

    later: {name: line} of everything the file defines, for "is used above its line";
    source(file, node): finds an imported file; param(use, name): a param of a used part;
    spent: [the work done so far], one list for all files of a design; strict: a file of version 3 (or later), where
    every number has its unit."""

    def __init__(self, later=None, source=None, param=None, spent=None, strict=False):
        self.strict = strict
        self.names, self.local, self.later = {}, {}, later or {}
        self.sketch = None  # the Sketch that is being read
        self.source, self.param = source, param
        self.drawing = None  # drawing(name, line): the bytes of an SVG or DXF that came along
        self.spent, self.deep = [0] if spent is None else spent, 0
        self.remarks = []  # (line, sentence): worth telling, stops nothing
        self.layout = None  # how the last read_spots() was made
        self.placed, self.placing = [], ""  # frames written into the line of `placing` itself
        self.counted = set()  # lets that something counts with

    def pay(self, much=1):
        self.spent[0] += much
        if self.spent[0] > MAX_WORK:
            raise Trouble(tr("This design asks for more than {count} steps of arithmetic.", count=MAX_WORK))

    def weighed(self, found):
        """A list, once it is known to be no larger than it may be (one that holds another one
        many times over counts it as often)."""
        if not isinstance(found, Points) or found.weight is not None:
            return found
        found.weight = 0
        for item in found:
            found.weight += (self.weighed(item).weight or 1) if isinstance(item, Points) else 1
        if found.weight > MAX_LIST:
            raise Trouble(tr("This list has more than {count} numbers in it.", count=MAX_LIST))
        self.pay(found.weight // 8)
        return found

    # ---- names

    def entry(self, name, line=0):
        found = self.names.get(name)
        if found is None:
            if name in self.later:
                raise Trouble(
                    tr('"{name}" is used here, above the line that defines it (line {line}).', name=name, line=self.later[name]),
                    line,
                )
            raise unknown(tr('Unknown name "{word}".'), name, list(self.names) + list(self.later), line)
        if found.kind == "broken":
            raise Trouble(tr('It uses "{name}", which could not be read (line {line}).', name=name, line=found.line), line)
        return found

    def formula_of(self, node):
        """The Entry when a node uses a `let ... = formula(...)`, else None."""
        name = word_of(node) or called_name(node)
        if name is None or name in self.local:
            return None
        found = self.names.get(name)
        return found if found is not None and found.kind == "formula" else None

    def expanded(self, node, read):
        """read(the formula's own expression), with its values filled in."""
        names, body = self.formula_of(node).value
        given = node.items[1:] if node.kind == "call" else []
        name = word_of(node) or called_name(node)
        if node.kind == "call" and node.named:
            raise Trouble(tr('"{name}" takes its values without names.', name=name), node.line)
        if len(given) != len(names):
            raise Trouble(
                trn(
                    '"{name}" takes {n} value and gets {given}.',
                    '"{name}" takes {n} values and gets {given}.',
                    len(names), name=name, given=len(given),
                ), node.line
            )
        bound = {key: self.value(part) for key, part in zip(names, given)}
        return self.inside(bound, lambda: read(body))

    def inside(self, bound, work):
        """work() with some more names; formulas see their own values and the file's names."""
        self.deep += 1
        if self.deep > MAX_DEEP:
            raise Trouble(tr("Formulas use each other more than {count} deep.", count=MAX_DEEP))
        before, self.local = self.local, bound
        try:
            return work()
        finally:
            self.local = before
            self.deep -= 1

    # ---- values

    def value(self, node):
        """A Quantity, a list of them (of lists ...) or a text."""
        self.pay()
        kind = node.kind
        if kind == "num":
            deg, gram, *dims = node.items
            return Quantity(node.value, deg, gram, dims=dims[0] if dims else None)
        if kind == "list":
            if node.named:
                raise Trouble(tr("This list has names in it, where only values belong."), node.line)
            return self.weighed(Points(self.value(item) for item in node.items))
        if self.formula_of(node) is not None:
            return self.expanded(node, self.value)
        if kind == "name":
            return self.named(node)
        try:
            if kind in ("sum", "prod"):
                parts = [(sign, self.number(part)) for sign, part in node.items]
                return values.total(parts) if kind == "sum" else values.product(parts)
            if kind == "neg":
                return values.minus(self.number(node.items[0]))
            if kind == "guess":
                found = self.number(node.items[0])
                return Quantity(found.value, found.deg, found.gram, found.tree, True, dims=found.dims)
            if kind == "index":
                return self.indexed(node)
            if kind == "call":
                return self.called(node)
        except Trouble as trouble:
            raise trouble.at(node.line)
        if kind == "attr":
            return self.of_a_part(node)
        if kind == "str":
            return node.value
        raise Trouble(tr("Here a number should stand."), node.line)

    def named(self, node):
        name = node.value
        if name in self.local:
            return self.local[name]
        if name == "pi" and name not in self.names:
            return Quantity(3.141592653589793, 0, 0, values.PI, dims=units.NONE)
        if self.strict and name in units.CONSTANTS and name not in self.names:
            value, unit = units.CONSTANTS[name]
            deg, gram, dims = units.old(units.dims_of(unit))
            return Quantity(value, deg, gram, dims=dims)
        found = self.entry(name, node.line)
        if found.kind in ("number", "list", "text"):
            return found.value
        raise Trouble(tr('"{name}" is {found}, not a number.', name=name, found=_said(found)), node.line)

    def number(self, node):
        found = self.value(node)
        if not isinstance(found, Quantity):
            raise Trouble(tr("Here one number should stand, not {found}.", found=_what(found)), node.line)
        return found

    def of_a_part(self, node):
        base = word_of(node.items[0])
        if base is None or base not in self.names:
            raise Trouble(tr("Here a number should stand."), node.line)
        found = self.entry(base, node.line)
        if found.kind != "part" or self.param is None:
            raise Trouble(
                tr('"{name}" is a face or a frame, not a number.', name="%s.%s" % (base, node.value)), node.line
            )
        return self.param(base, node.value, node.line)

    def indexed(self, node):
        items, index = self.value(node.items[0]), self.number(node.items[1])
        if isinstance(items, Quantity) or isinstance(items, str):
            raise Trouble(tr("Only a list has a [number] behind it."), node.line)
        place = index.value
        if place != int(place) or not 0 <= place < len(items):
            raise Trouble(
                trn(
                    "The list has {n} item, from [0] to [{last}]; this asks for [{place}].",
                    "The list has {n} items, from [0] to [{last}]; this asks for [{place}].",
                    len(items), last=len(items) - 1, place="%g" % (place,),
                ),
                node.line,
            )
        if index.fixed or not all(isinstance(i, Quantity) for i in items):
            if not index.fixed:
                self.remark(
                    node.line, tr("Which point of the list is meant depends on a param: it is filled in once.")
                )
            return items[int(place)]
        return values.pick(items, index)

    def called(self, node):
        name = called_name(node)
        if name in values.FUNCTIONS:
            if node.named:
                raise Trouble(tr("{name}() takes values without names.", name=name), node.line)
            return values.call(name, [self.number(n) for n in node.items[1:]])
        if name in LISTS:
            return self.weighed(getattr(self, "list_" + name)(node))
        if name is None:
            raise Trouble(tr("Here a number should stand."), node.line)
        raise unknown(tr('Unknown formula "{word}".'), name, values.FUNCTIONS + LISTS + list(self.names), node.line)

    # ---- lists of points

    def options(self, node, first, known):
        """{name: Node} of a call: `first` names the values that stand alone, in order."""
        given = node.items[1:]
        if len(given) > len(first):
            raise Trouble(
                _too_many(len(first), name=called_name(node) or tr("This"), option=(known or ["at"])[0]),
                given[len(first)].line,
            )
        out = dict(zip(first, given))
        for name, part in node.named:
            if name not in known and name not in first:
                raise unknown(tr('Unknown option of {name}(): "{word}".', name=called_name(node)), name, list(known) + list(first), part.line)
            if name in out:
                raise Trouble(tr('"{name}" is given twice.', name=name), part.line)
            out[name] = part
        return out

    def need(self, options, name, node):
        if name not in options:
            raise Trouble(tr("{name}() needs its {option}.", name=called_name(node), option=name), node.line)
        return options[name]

    def count(self, node, least=1):
        found = self.number(node)
        self.is_plain(found, node, "count")
        if found.value != int(found.value):
            raise Trouble(tr("A count is a whole number, not {found}.", found="%g" % (found.value),), node.line)
        if found.value < least:
            raise Trouble(tr("This count is {found}; {least} is the least.", found="%g" % (found.value,), least=least), node.line)
        if found.value > MAX_COUNT:
            raise Trouble(tr("This count is {found}; {most} is the most.", found="%g" % (found.value,), most=MAX_COUNT), node.line)
        if found.tree[0] == "name":
            self.counted.add(found.tree[1])
        return found

    def spot(self, node, sizes=(2, 3)):
        """One point, as a list of plain Quantities."""
        found = self.value(node)
        if isinstance(found, (Quantity, str)) or not all(isinstance(q, Quantity) for q in found):
            raise Trouble(tr("Here a point such as [10, 5] should stand."), node.line)
        if len(found) not in sizes:
            raise Trouble(
                tr("A point has {wanted} numbers here, not {count}.", wanted=either(map(str, sizes)), count=len(found)), node.line
            )
        for quantity in found:
            self.is_length(quantity, node)
        return found

    def is_length(self, quantity, node):
        other = quantity.dims not in (None, units.dims_of("mm")) and not quantity.nothing
        if quantity.deg or quantity.gram or other:
            said = values.unit_words(quantity)
            if quantity.dims == units.NONE:
                raise Trouble(
                    tr("Here a length should stand, not {found}: write its unit, such as 5 mm.", found=said), node.line
                )
            raise Trouble(tr("Here a length should stand, not {found}.", found=said), node.line)
        return quantity

    def is_plain(self, quantity, node, what=None):
        if quantity.deg or quantity.gram or quantity.dims not in (None, units.NONE):
            said = values.unit_words(quantity)
            if what == "count":
                raise Trouble(tr("A count is a number without a unit, not {found}.", found=said), node.line)
            if what == "ratio":
                raise Trouble(tr("A ratio is a number without a unit, not {found}.", found=said), node.line)
            raise Trouble(tr("This is a number without a unit, not {found}.", found=said), node.line)
        return quantity

    def list_row(self, node):
        options = self.options(node, [], ["from", "to", "count"])
        a, b = (self.spot(self.need(options, k, node)) for k in ("from", "to"))
        count = self.count(self.need(options, "count", node), 2)
        if len(a) != len(b):
            raise Trouble(tr("Its two ends have to have as many numbers each."), node.line)
        self.pay(int(count.value))
        out = Points()
        less = values.total([("+", count), ("-", plain(1))])
        for i in range(int(count.value)):
            if i == 0 or i == count.value - 1:
                out.append(Points(b if i else a))
                continue
            out.append(
                Points(
                    values.plus(p, values.product([("*", _less(q, p)), ("*", plain(i)), ("/", less)]))
                    for p, q in zip(a, b)
                )
            )
        out.layout = {"kind": "row", "from": _nums(a), "to": _nums(b), "count": num(count)}
        return out

    def list_grid(self, node):
        options = self.options(node, [], ["center", "count", "step"])
        center = self.spot(options["center"], (2,)) if "center" in options else [plain(0), plain(0)]
        counts = [self.count(n) for n in self.pair(self.need(options, "count", node))]
        steps = [self.is_length(self.number(n), n) for n in self.pair(self.need(options, "step", node))]
        many = int(counts[0].value * counts[1].value)
        if many > MAX_COUNT:
            raise Trouble(trn(
                "This grid has {n} point; {most} is the most.",
                "This grid has {n} points; {most} is the most.",
                int(many), most=MAX_COUNT,
            ), node.line)
        self.pay(many)
        out, lines = Points(), []
        for middle, count, step in zip(center, counts, steps):
            half = values.product([("*", values.total([("+", count), ("-", plain(1))])), ("/", plain(2))])
            lines.append(
                [
                    values.plus(middle, values.product([("*", values.total([("+", plain(i)), ("-", half)])), ("*", step)]))
                    for i in range(int(count.value))
                ]
            )
        for y in lines[1]:
            out.extend(Points([x, y]) for x in lines[0])
        out.layout = {"kind": "grid", "center": _nums(center), "count": _nums(counts), "step": _nums(steps)}
        return out

    def pair(self, node):
        if node.kind == "list" and len(node.items) == 2 and not node.named:
            return node.items
        raise Trouble(tr("Here two values in brackets should stand, such as [3, 2]."), node.line)

    def list_ring(self, node):
        options = self.options(node, [], ["center", "d", "r", "count", "start", "step"])
        center = self.spot(options["center"], (2,)) if "center" in options else [plain(0), plain(0)]
        if "d" in options:
            radius = values.product([("*", self.is_length(self.number(options["d"]), node)), ("/", plain(2))])
        else:
            radius = self.is_length(self.number(self.need(options, "r", node)), node)
        count = self.count(self.need(options, "count", node))
        start = self.angle(options["start"]) if "start" in options else None
        if "step" in options:
            step = self.angle(options["step"])
        else:
            step = values.product([("*", Quantity(360.0, 1)), ("/", count)])
        self.pay(int(count.value))
        out = Points()
        for i in range(int(count.value)):
            turned = values.product([("*", step), ("*", plain(i))]) if i else Quantity(0.0, 1)
            if start is not None:
                turned = values.plus(start, turned) if i else start
            out.append(
                Points(
                    values.plus(middle, values.product([("*", radius), ("*", values.call(name, [turned]))]))
                    for middle, name in zip(center, ("cos", "sin"))
                )
            )
        out.layout = {"kind": "ring", "center": _nums(center), "radius": num(radius), "count": num(count)}
        out.layout["step"] = num(step)
        out.layout["start"] = num(start) if start is not None else 0
        return out

    def list_plot(self, node):
        options = self.options(node, ["of"], ["from", "to", "count", "at"])
        name = word_of(self.need(options, "of", node))
        if name is None:
            raise Trouble(tr("plot() begins with the name that its formula counts with."), node.line)
        low, high = (self.number(self.need(options, k, node)) for k in ("from", "to"))
        values.total([("+", low), ("-", high)])  # (they are of one kind)
        kind = high if low.nothing or low.dims is None else low
        count, body = self.count(self.need(options, "count", node), 2), self.need(options, "at", node)
        out = Points()
        for i in range(int(count.value)):
            share = Quantity(low.value + (high.value - low.value) * i / (count.value - 1), kind.deg, kind.gram, dims=kind.dims)
            out.append(self.inside(dict(self.local, **{name: share}), lambda: self.value(body)))
        return out

    def list_mirrored(self, node):
        options = self.options(node, ["points"], ["across"])
        points = [self.point_in(p, node) for p in self.value(self.need(options, "points", node))]
        across = word_of(self.need(options, "across", node)) or called_name(options["across"])
        if across in PLANES and across not in self.names:
            return self.mirrored_in_space(points, options["across"], node)
        if across not in ("x", "y", "both"):
            raise Trouble(tr("mirrored() goes across x, y or both, or a plane such as yz or yz(10 mm)."), node.line)
        out = Points(Points(p) for p in points)
        if across in ("y", "both"):
            out.extend([Points([values.minus(p[0])] + p[1:]) for p in out])
        if across in ("x", "both"):
            out.extend([Points([p[0], values.minus(p[1])] + p[2:]) for p in out])
        return out

    def mirrored_in_space(self, points, across, node):
        """The points and their mirror images on the other side of a plane; one that lies on it stays alone."""
        plane = self.read_plane(across)
        k, at = [abs(v) for v in plane["z"]].index(1), values.quantity(plane["at"])
        at = values.times(at, plane["z"][k])
        if any(len(p) != 3 for p in points):
            raise Trouble(tr("Points that are mirrored across a plane have three numbers each."), node.line)
        out = Points(Points(p) for p in points)
        for p in reversed(points):
            other = values.total([("+", values.times(at, 2)), ("-", p[k])]) if at.value or not at.fixed else values.minus(p[k])
            if abs(other.value - p[k].value) > 1e-9:
                out.append(Points(p[:k] + [other] + p[k + 1 :]))
        return out

    def point_in(self, found, node):
        if isinstance(found, (Quantity, str)) or not all(isinstance(q, Quantity) for q in found):
            raise Trouble(tr("Here a list of points should stand."), node.line)
        return list(found)

    def list_scaled(self, node):
        options = self.options(node, ["points", "by"], [])
        by = self.value(self.need(options, "by", node))
        found = self.value(self.need(options, "points", node))

        def scaled(item):
            if all(isinstance(q, Quantity) for q in item):
                sizes = [by] * len(item) if isinstance(by, Quantity) else by
                if len(sizes) != len(item):
                    raise Trouble(tr("scaled() needs one size for each number of a point."), node.line)
                return Points(values.product([("*", q), ("*", s)]) for q, s in zip(item, sizes))
            return Points(scaled(i) for i in item)

        return scaled(found)

    def list_placed(self, node):
        options = self.options(node, ["points"], ["on"])
        place = self.axes_of(self.need(options, "on", node))
        found = self.value(self.need(options, "points", node))

        def placed(item):
            if all(isinstance(q, Quantity) for q in item):
                if len(item) != 2:
                    raise Trouble(tr("placed() takes flat points, of two numbers."), node.line)
                out = Points(place[0])
                for q, axis in zip(item, place[1:]):
                    for k in range(3):
                        out[k] = values.plus(out[k], values.times(q, axis[k])) if axis[k] else out[k]
                return out
            return Points(placed(i) for i in item)

        return placed(found)

    def axes_of(self, node):
        """(origin as Quantities, x, y as numbers) of a plane or a place."""
        name = word_of(node) or called_name(node)
        if name in PLANES and name not in self.names:
            at = self.number(node.items[1]) if node.kind == "call" and len(node.items) == 2 else plain(0)
            x, y, z = PLANES[name]
            return [values.times(at, k) if k else plain(0) for k in z], x, y
        found = self.read_place(node)
        if "place" not in found or found["place"]["x"] is None:
            raise Trouble(tr("Points cannot be put on this place: its directions are not all given."), node.line)
        place = found["place"]
        z, x = ([values.number(v) for v in place[k]] for k in ("z", "x"))
        x, y, _z = right_angled(x, z)
        return [values.quantity(v) for v in place["origin"]], x, y

    def list_spread(self, node):
        from . import spreading  # (it needs the shapes, which need this file)

        return spreading.points(self, node)

    # ---- the plan's forms

    def read(self, kind, node):
        """What stands in an option of this kind (vocabulary.OPTION_KINDS)."""
        self.pay()
        if self.formula_of(node) is not None:
            return self.expanded(node, lambda body: self.read(kind, body))
        name, _colon, words = kind.partition(":")
        try:
            if name == "word":
                return self.read_word(node, words.split())
            return getattr(self, "read_" + name)(node)
        except Trouble as trouble:
            raise trouble.at(node.line)

    def remark(self, line, sentence):
        if (line, sentence) not in self.remarks:
            self.remarks.append((line, sentence))

    def read_num(self, node):
        return num(self.is_length(self.number(node), node))

    def angle(self, node):
        found = self.number(node)
        if found.deg == 1 and not found.gram and found.dims in (None, units.dims_of("deg")):
            return found
        if found.deg or found.gram or (found.dims is not None and not found.nothing):
            raise Trouble(tr("Here an angle should stand, not {found}.", found=values.unit_words(found)), node.line)
        if found.value:
            self.remark(node.line, tr("An angle has no unit here; it is read as degrees."))
        return Quantity(found.value, 1, 0, found.tree)

    def read_angle(self, node):
        return num(self.angle(node))

    def read_count(self, node):
        return num(self.count(node, 0))

    def read_nums(self, node):
        found = self.value(node)
        if isinstance(found, Quantity):
            return num(self.is_length(found, node))
        if isinstance(found, str):
            raise Trouble(tr("Here a number should stand."), node.line)
        return [num(self.is_length(self.one(q, node), node)) for q in found]

    def one(self, found, node):
        if not isinstance(found, Quantity):
            raise Trouble(tr("Here one number should stand, not {found}.", found=_what(found)), node.line)
        return found

    def read_ratio(self, node):
        found = self.number(node)
        return num(self.is_plain(found, node) if found.dims is not None else self.is_length(found, node))

    def read_ratios(self, node):
        """One number without a unit, or several."""
        found = self.value(node)
        if isinstance(found, Quantity):
            return self.read_ratio(node)
        if isinstance(found, str):
            raise Trouble(tr("Here a number should stand."), node.line)
        return [num(self.is_plain(self.one(q, node), node)) for q in found]

    def lead(self, found, node):
        """A pitch: a length for each turn, also when it is written so (3 mm/rev)."""
        if found.dims == units.dims_of("mm/rev"):
            turn = values.product([("*", found), ("*", Quantity(360.0, 1, dims=units.dims_of("deg")))])
            # (a bare number without the dust of a 360th: 6, not 6.00000000000012)
            return Quantity(float("%.12g" % turn.value), dims=turn.dims) if turn.fixed else turn
        return self.is_length(found, node)

    def read_pitch(self, node):
        return num(self.lead(self.number(node), node))

    def read_pitches(self, node):
        found = self.value(node)
        if isinstance(found, Quantity):
            return num(self.lead(found, node))
        if isinstance(found, str):
            raise Trouble(tr("Here a number should stand."), node.line)
        return [num(self.lead(self.one(q, node), node)) for q in found]

    def way(self, node, sizes):
        """A direction: numbers without a unit, or all of them lengths."""
        found = self.value(node)
        if isinstance(found, (Quantity, str)) or not all(isinstance(q, Quantity) for q in found) or len(found) not in sizes:
            raise Trouble(tr("Here a direction such as {example} should stand.", example="[0, 1]" if sizes == (2,) else "[0, 0, 1]"), node.line)
        if any(q.dims not in (None, units.NONE) for q in found):
            for quantity in found:
                self.is_length(quantity, node)
        elif any(q.deg or q.gram for q in found):
            raise Trouble(tr("Here a direction should stand, not {found}.", found=values.unit_words(found[0])), node.line)
        return _nums(found)

    def read_way(self, node):
        return self.way(node, (3,))

    def read_flat_way(self, node):
        return self.way(node, (2,))

    def read_angles(self, node):
        if node.kind == "list":
            return [self.read_angle(n) for n in node.items]
        return self.read_angle(node)

    def read_flat(self, node):
        return _nums(self.spot(node, (2,)))

    def read_point(self, node):
        return _nums(self.spot(node, (3,)))

    def points(self, node, sizes):
        found = self.value(node)
        if isinstance(found, (Quantity, str)) or not found or isinstance(found[0], (Quantity, str)):
            raise Trouble(tr("Here a list of points should stand, such as [[0, 0], [10, 5]]."), node.line)
        for point in found:
            if isinstance(point, (Quantity, str)) or len(point) not in sizes:
                raise Trouble(
                    tr("Each point of this list has {wanted} numbers.", wanted=either(map(str, sizes))), node.line
                )
            for quantity in point:
                self.is_length(self.one(quantity, node), node)
        return found

    def read_flats(self, node):
        return [_nums(p) for p in self.points(node, (2,))]

    def read_points(self, node):
        out = [_nums(p) for p in self.points(node, (2, 3))]
        self.layout = getattr(self.value(node), "layout", None)
        return out

    def read_spots(self, node):
        """One point, several, or `from(face, 20, other face, 10)`."""
        self.layout = None
        if called_name(node) == "from":
            given = node.items[1:]
            if len(given) not in (2, 4) or node.named:
                raise Trouble(tr("from() takes a face and a distance, twice."), node.line)
            out = []
            for i in range(0, len(given), 2):
                out += [self.read_faces(given[i]), self.read_num(given[i + 1])]
            return {"from": out}
        found = self.value(node)
        if not isinstance(found, (Quantity, str)) and found and isinstance(found[0], Quantity):
            return [_nums(self.spot(node))]
        out = [_nums(p) for p in self.points(node, (2, 3))]
        self.layout = getattr(found, "layout", None)
        return out

    def read_curves(self, node):
        found = self.value(node)
        if isinstance(found, (Quantity, str)) or not all(isinstance(c, list) for c in found):
            raise Trouble(tr("Here a list of curves should stand, each a list of points."), node.line)
        return [[_nums(self.place_in(p, node)) for p in curve] for curve in found]

    def read_surfaces(self, node):
        if node.kind == "list" and not node.named:
            return [self.read_curves(n) for n in node.items]
        found = self.value(node)
        return [[[_nums(self.place_in(p, node)) for p in c] for c in surface] for surface in found]

    def place_in(self, found, node):
        return [self.is_length(q, node) for q in self.point_in(found, node)]

    def read_yes(self, node):
        if word_of(node) in ("true", "false"):
            return node.value == "true"
        raise Trouble(tr("Here true or false should stand."), node.line)

    def read_yes_or_num(self, node):
        return self.read_yes(node) if word_of(node) in ("true", "false") else self.read_num(node)

    def read_word(self, node, allowed=()):
        name = word_of(node)
        if name is None:
            raise Trouble(
                tr("Here a word should stand: {words}.", words=", ".join(allowed)) if allowed else tr("Here a word should stand."),
                node.line,
            )
        if allowed and name not in allowed:
            raise unknown(tr('Unknown word "{word}".'), name, allowed, node.line)
        return name

    def read_string(self, node):
        found = self.value(node)
        if not isinstance(found, str):
            raise Trouble(tr("Here a text in quotes should stand."), node.line)
        return found

    def read_axis(self, node):
        name = word_of(node)
        if name in ("x", "y", "z"):
            return name
        if called_name(node) == "place":
            return self.read_place(node)
        raise Trouble(tr("Here an axis should stand: x, y or z."), node.line)

    def read_direction(self, node):
        if word_of(node) in ("tangent", "curvature"):
            return node.value
        return self.read_way(node)

    def read_nothing(self, node):
        raise Trouble(tr("This option is not converted yet."), node.line)

    # ---- faces and edges

    def read_faces(self, node):
        if node.kind == "sum":
            out = []
            for sign, part in node.items:
                if sign == "-":
                    raise Trouble(tr("Faces can be joined with +, not taken away with -."), part.line)
                out += self.read("faces", part)
            return out
        return [self.face(node)]

    def step_entry(self, node):
        name = word_of(node)
        if name is None:
            raise Trouble(tr("Here the name of a feature or a face should stand."), node.line)
        found = self.entry(name, node.line)
        if found.kind != "step":
            raise Trouble(tr('"{name}" is {found}, not a feature.', name=name, found=_said(found)), node.line)
        return found

    def face(self, node):
        if node.kind == "name":
            if self.part_of_flange(node.value):
                return self.part_of_flange(node.value)
            self.step_entry(node)
            return {"step": node.value}
        if node.kind == "attr":
            base = self.face(node.items[0])
            return self.face_word(base, node.value, node)
        if node.kind == "index":
            base = self.face(node.items[0])
            if "face" in base:
                raise Trouble(tr("A face has no number behind it; near([x, y, z]) picks one."), node.line)
            base["index"] = self.read_count(node.items[1])
            return base
        if node.kind == "call":
            return self.face_call(node)
        raise Trouble(tr("Here a face such as plate.top should stand."), node.line)

    def part_of_flange(self, name):
        """The faces that a name such as wall_bend or wall_relief means, behind a flange called wall; else None."""
        step, _line, part = name.rpartition("_")
        found = self.names.get(step) if name not in self.names and part in ("bend", "relief") else None
        return {"step": step, "face": part} if found is not None and found.op == "flange" else None

    def face_word(self, base, word, node):
        if "face" in base:
            raise Trouble(tr("{face} has nothing further behind it but near().", face="%s.%s" % (base["step"], base["face"])), node.line)
        op = self.names[base["step"]].op
        if word in self.names and self.names[word].kind == "step" and op in COPIES:
            copy = {"step": base.pop("step")}
            if "index" in base:
                copy["index"] = base.pop("index")
            base["copy"] = base.get("copy", []) + [copy]
            base["step"] = word
            return base
        known = SIDES + FACE_WORDS.get(op, "").split()
        if word not in known:
            raise unknown(tr('Unknown face of {step}: "{word}".', step=base["step"]), word, known, node.line)
        base["face"] = word
        return base

    def face_call(self, node):
        called = node.items[0]
        if word_of(called) == "local" and len(node.items) == 2:
            return dict(self.face(node.items[1]), local=True)
        if called.kind != "attr" or len(node.items) != 2 or node.named:
            raise Trouble(tr("Here a face such as plate.top should stand."), node.line)
        base = self.face(called.items[0])
        if called.value == "near":
            base["near"] = self.read_point(node.items[1])
            return base
        if called.value not in WITH_PIECE:
            raise unknown(tr('Unknown face of {step}: "{word}".', step=base["step"]), called.value, ["side", "wall", "near"], node.line)
        self.face_word(base, called.value, node)
        base["piece"] = self.piece(node.items[1])
        return base

    def piece(self, node):
        """side(rim.edge[2]): {"shape": "rim", "name": "edge", "index": 2}"""
        if node.kind == "name":
            return {"name": node.value}
        if node.kind == "attr":
            base = self.piece(node.items[0])
            out = {"shape": base["name"], "name": node.value}
            if "index" in base:
                out["copy"] = base["index"]
            return out
        if node.kind == "index":
            base = self.piece(node.items[0])
            if "index" not in base:
                base["index"] = self.read_count(node.items[1])
                return base
        raise Trouble(tr("Here a piece of the sketch should stand, such as edge[2] or rim.left."), node.line)

    def read_pieces(self, node):
        nodes = node.items if node.kind == "list" else [node]
        return [self.piece(n) for n in nodes]

    def read_edges(self, node):
        if called_name(node) != "edges":
            raise Trouble(tr("Here edges(...) should stand."), node.line)
        out, sets = {}, []
        for part in node.items[1:]:
            if word_of(part) in EDGE_WORDS and part.value not in self.names:
                out.setdefault("only", []).append(part.value)
            elif word_of(part) is not None and not self.part_of_flange(part.value) and (
                    part.value not in self.names and part.value not in self.later):
                raise unknown(tr('Unknown kind of edge "{word}".'), part.value, EDGE_WORDS + list(self.names), part.line)
            else:
                sets.append(self.read("faces", part))
        for name, part in node.named:
            if name != "near":
                raise unknown(tr('Unknown option of edges(): "{word}".'), name, ["near"], part.line)
            out["near"] = self.read_point(part)
        if len(sets) > 2:
            raise Trouble(tr("edges() takes two sets of faces at most."), node.line)
        if not sets and "near" not in out:
            raise Trouble(tr("edges() needs faces, or near: a point."), node.line)
        out["between"] = sets
        return out

    def read_face_sets(self, node):
        if node.kind != "list" or node.named or len(node.items) != 2:
            raise Trouble(tr("Here two faces in brackets should stand."), node.line)
        return [self.read("faces", n) for n in node.items]

    def read_face_values(self, node):
        out = []
        for part in node.items if node.kind == "list" else []:
            if part.kind != "list" or len(part.items) != 2:
                raise Trouble(tr("Each of these is a face and a thickness: [plate.bottom, 4]."), node.line)
            out.append([self.read("faces", part.items[0]), self.read_num(part.items[1])])
        return out

    def read_steps(self, node):
        if node.kind == "sum" and all(sign == "+" for sign, _n in node.items):
            return [name for _sign, part in node.items for name in self.read_steps(part)]
        self.step_entry(node)
        return [node.value]

    def read_sketch(self, node):
        name = word_of(node)
        if name is None:
            raise Trouble(tr("Here the name of a sketch should stand."), node.line)
        found = self.entry(name, node.line)
        if found.kind != "sketch":
            raise Trouble(tr('"{name}" is {found}, not a sketch.', name=name, found=_said(found)), node.line)
        return name

    def read_sketches(self, node):
        if node.kind != "list" or node.named:
            raise Trouble(tr("Here a list of sketches should stand."), node.line)
        return [self.read_sketch(n) for n in node.items]

    # ---- planes and places

    no_name = "%s.place%d"

    def read_plane(self, node):
        name = word_of(node) or called_name(node)
        if name in PLANES and name not in self.names:
            at = 0
            if node.kind == "call":
                if len(node.items) != 2 or node.named:
                    raise Trouble(tr("{name}() takes one number: how far away the plane lies.", name=name), node.line)
                at = self.read_num(node.items[1])
            x, y, z = PLANES[name]
            far = values.number(at)
            origin = [far * k if k else 0 for k in z]
            return {"on": name, "at": at, "origin": origin, "x": list(x), "y": list(y), "z": list(z)}
        if name == "mid" and node.kind == "call":
            if len(node.items) != 3 or node.named:
                raise Trouble(tr("mid() takes two faces."), node.line)
            return {"on": "mid", "faces": [self.read("faces", n) for n in node.items[1:]]}
        if node.kind == "name" and name in self.names and self.names[name].kind == "frame":
            return {"on": "frame", "frame": name}
        if node.kind == "call" and name in ("place", "axis") and name not in self.names:
            self.placed.append(self.read_place(node))  # (a frame without a name of its own: plan.py gives it one)
            return {"on": "frame", "frame": self.no_name % (self.placing, len(self.placed))}
        if node.kind == "name" and name not in self.names and name not in self.later:
            raise unknown(tr('Unknown plane or face "{word}".'), name, list(PLANES) + list(self.names), node.line)
        return {"on": "face", "face": self.read("faces", node)}

    def read_plane_or_faces(self, node):
        return self.read_plane(node)

    def read_target(self, node):
        """Where moved faces end: a plane, a flat face or a surface through points."""
        name = word_of(node)
        if name in self.local or (name in self.names and self.names[name].kind == "list"):
            return {"on": "surface", "curves": self.read_curves(node)}
        return self.read_plane(node)

    def read_place_to_drill(self, node):
        found = self.read_plane(node)
        if found["on"] == "frame":
            return {"frame": found["frame"]}
        if found["on"] != "face":
            raise Trouble(tr("A hole is drilled into a face or on a frame, not on a plane."), node.line)
        return {"faces": found["face"]}

    def read_origin(self, node):
        return self.read_place(node) if called_name(node) == "place" else self.read_point(node)

    def read_place(self, node):
        """place(...), axis(...) or spin(place(...), ...): the fields of a frame."""
        name = called_name(node)
        if name == "axis":
            return self.place_axis(node)
        if name == "spin":
            options = self.options(node, ["of"], ["count", "about", "step"])
            out = self.read_place(self.need(options, "of", node))
            out["spin"] = {
                "count": num(self.count(self.need(options, "count", node))),
                "about": self.read_axis(self.need(options, "about", node)),
            }
            if "step" in options:
                out["spin"]["step"] = self.read_angle(options["step"])
            return out
        if name == "track":
            raise Trouble(tr("track() (the rim of a cam) is not converted yet."), node.line)
        if name != "place":
            raise Trouble(tr("Here a place(...) or an axis(...) should stand."), node.line)
        if len(node.items) == 1:
            options = self.options(node, [], ["origin", "z", "x"])
            origin = self.read_point(self.need(options, "origin", node))
            z = self.read_way(self.need(options, "z", node))
            x = self.read_way(options["x"]) if "x" in options else None
            return {"place": self.directions(origin, z, x, node)}
        options = self.options(node, ["face"], ["at", "x"])
        out = {"face": self.read("faces", options["face"])}
        out["at"] = _nums(self.spot(options["at"])) if "at" in options else [0, 0]
        if "x" in options:
            out["x"] = self.read_way(options["x"])
        return out

    def place_axis(self, node):
        options = self.options(node, ["of"], ["at", "x"])
        out = {"axis": self.read_steps(self.need(options, "of", node))}
        if "at" in options:
            out["at"] = self.read("faces", options["at"])
        if "x" in options:
            out["x"] = self.read_way(options["x"])
        return out

    def directions(self, origin, z, x, node):
        bare = [values.number(v) for v in z]
        size = sum(v * v for v in bare) ** 0.5
        if size < 1e-9:
            raise Trouble(tr("The z of a frame cannot be [0, 0, 0]."), node.line)
        out = {"origin": origin, "z": z, "x": x, "x_given": x is not None}
        if x is None:
            out["x"] = X_OF_FACE.get(tuple(round(v / size, 9) + 0.0 for v in bare))
        elif right_angled([values.number(v) for v in x], bare) is None:
            raise Trouble(tr("The x and the z of a frame cannot point the same way."), node.line)
        return out

    # ---- paths, files, ranges

    def read_path(self, node):
        """The way of a tube or a sweep: points with corners, a spline, or a helix."""
        name = called_name(node)
        if name == "spline":
            if len(node.items) != 2 or node.named:
                raise Trouble(tr("Along a path, spline() takes its points only."), node.line)
            return {"spline": self.read_points(node.items[1])}
        if name == "helix":
            options = self.options(node, [], ["d", "pitch", "turns", "about", "hand"])
            out = {"pitch": self.read_pitches(self.need(options, "pitch", node))}
            out["turns"] = self.read_ratios(self.need(options, "turns", node))
            if "d" in options:
                out["d"] = self.read_num(options["d"])
            out["about"] = self.read_axis(options["about"]) if "about" in options else "z"
            if "hand" in options:
                out["hand"] = self.read_word(options["hand"], ("left", "right"))
            return {"helix": out}
        return {"points": self.read_points(node)}

    def read_source(self, node):
        """import("other.part") or a part that `use` has named."""
        if node.kind == "name" and node.value not in self.local:
            found = self.entry(node.value, node.line)
            if found.kind == "part":
                return {"part": found.value["part"]}
        return self.source(self.read_string(node), node)

    def read_bounds(self, node):
        if node.kind != "list" or not node.named:
            raise Trouble(tr("Here bounds such as [x: 20..60] should stand."), node.line)
        out = {}
        for key, part in node.named:
            out[self.read_word(key, ("x", "y", "z"))] = self.read_range(part)
        return out

    def read_range(self, node, angle=False):
        """10..40, -90..90 deg: the unit stands behind the second one and holds for both."""
        if node.kind != "range":
            raise Trouble(tr("Here two ends should stand, such as 0..90."), node.line)
        low, high = node.items
        read = self.angle if angle else self.number
        ends = [read(low) if _has_unit(low) or not _has_unit(high) else self.same_unit(low, high), read(high)]
        if not angle:
            values.total([("+", ends[0]), ("-", ends[1])])  # (they are of one kind)
        if ends[0].value > ends[1].value:
            raise Trouble(tr("The first end of this range is larger than the second."), node.line)
        return [num(q) for q in ends]

    def same_unit(self, low, high):
        """The first end in the unit of the second one."""
        first = self.number(low)
        if first.deg or first.gram or first.dims not in (None, units.NONE):
            return first
        if self.strict:
            unit = units.unit(_unit(high))
            value = first.value if unit.times == 1.0 and not unit.zero else float("%.14g" % unit.value(first.value))
            deg, gram, dims = units.old(unit.dims)
            return Quantity(value, deg, gram, None if first.fixed else first.tree, dims=dims)
        unit = UNITS[_unit(high)]
        value = first.value if unit[1] == 1 else float("%.14g" % (first.value * unit[1]))
        return Quantity(value, unit[2], unit[3], None if first.fixed else first.tree)


def _unit(node):
    while node.kind == "neg":
        node = node.items[0]
    return node.named if node.kind == "num" else None


def _has_unit(node):
    return bool(_unit(node))


def _nums(quantities):
    return [num(q) for q in quantities]


def _less(a, b):
    """a - b"""
    if b.fixed and b.value == 0:
        return a
    return values.total([("+", a), ("-", b)])


def _said(entry):
    words = {
        "number": tr("a number"),
        "list": tr("a list"),
        "text": tr("a text"),
        "step": tr("a feature"),
        "part": tr("a part"),
        "assembly": tr("an assembly"),
        "sketch": tr("a sketch"),
        "frame": tr("a frame"),
        "joint": tr("a joint"),
        "formula": tr("a formula"),
    }
    return words.get(entry.kind) or "a " + entry.kind


def _what(found):
    if isinstance(found, str):
        return tr("a text")
    return tr("a list") if isinstance(found, list) else tr("a number")


def _too_many(most, **said):
    if most == 0:
        return tr(
            "{name}() takes no value without a name; the others need their names (such as {option}:).", **said
        )
    if most == 1:
        return tr(
            "{name}() takes one value without a name; the others need their names (such as {option}:).", **said
        )
    return trn(
        "{name}() takes {n} value without a name; the others need their names (such as {option}:).",
        "{name}() takes {n} values without a name; the others need their names (such as {option}:).",
        most, **said,
    )


def right_angled(x, z):
    """(x, y, z) of length 1 at right angles, x as near as it can be; None when x is along z."""

    def unit(v):
        size = sum(k * k for k in v) ** 0.5
        return [k / size for k in v] if size > 1e-9 else None

    z = unit(z)
    if z is None:
        return None
    dot = sum(a * b for a, b in zip(x, z))
    x = unit([a - dot * b for a, b in zip(x, z)])
    if x is None:
        return None
    y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]]
    return x, y, z

