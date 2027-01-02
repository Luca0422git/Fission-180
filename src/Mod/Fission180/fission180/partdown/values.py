# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown's numbers, units and formulas. Pure logic.

Inside the reader a number is a Quantity: its value in the file's own units (mm, degrees, g), how
many times deg and g are in it (no other unit is remembered), and the formula it came from as a
small tree. In the plan it is a NUM: a bare number, or {"value", "formula"} when it depends on a
param or a `let`. No formula is ever given to Python to run:
grammar.py parses it and the functions here work it out."""

import math

from . import grammar, units
from .text import Trouble
from ..i18n import tr

MAX_COUNT = 5000  # copies, points of a row, parts of a set
MAX_FORMULA = 3000  # numbers and names in one formula, once all it uses is filled in

# kind of a param: (its unit in Fission, degrees in it, grams in it)
KINDS = {
    "length": ("mm", 0, 0),
    "angle": ("deg", 1, 0),
    "count": ("", 0, 0),
    "ratio": ("", 0, 0),
    "mass": ("g", 0, 1),
    "force": ("N", 0, 0),
    "torque": ("N*mm", 0, 0),
    "pressure": ("MPa", 0, 0),
    "stress": ("MPa", 0, 0),
    "area": ("mm^2", 0, 0),
    "volume": ("mm^3", 0, 0),
    "density": ("g/mm^3", 0, 1),
    "time": ("s", 0, 0),
    "speed": ("mm/s", 0, 0),
    "acceleration": ("mm/s^2", 0, 0),
    "spin": ("deg/s", 1, 0),
    "flow": ("mm^3/s", 0, 0),
    "power": ("N*mm/s", 0, 0),
    "frequency": ("1/s", 0, 0),
    "temperature": ("", 0, 0),
    "temperatureChange": ("", 0, 0),
    "stiffness": ("N/mm", 0, 0),
    "turnStiffness": ("N*mm/deg", -1, 0),
    "damping": ("N*s/mm", 0, 0),
    "turnDamping": ("N*mm*s/deg", -1, 0),
    "inertia": ("g*mm^2", 0, 1),
    "viscosity": ("MPa*s", 0, 0),
    "massFlow": ("g/s", 0, 1),
}

NUMBER, PI = "num", ("pi",)


class Quantity:
    """A number of a file. tree: ("num", v), ("pi",), ("name", id), ("sum", ((sign, tree), ...)),
    ("prod", ((sign, tree), ...)), ("call", function, (tree, ...)) or ("pick", tree, (tree, ...)).
    dims: all the units in it (units.py), known in files of version 3; None: not known, taken for right."""

    __slots__ = ("value", "deg", "gram", "tree", "guess", "size", "dims")

    def __init__(self, value, deg=0, gram=0, tree=None, guess=False, size=1, dims=None):
        self.value, self.deg, self.gram, self.dims = value, deg, gram, dims
        self.tree = tree if tree is not None else (NUMBER, value)
        self.guess, self.size = guess, size  # (size: numbers and names in the tree)

    @property
    def fixed(self):
        """Does it depend on nothing?"""
        return self.tree[0] in (NUMBER, "pi")

    def __repr__(self):
        return "<%g %s>" % (self.value, text(self.tree))


    @property
    def nothing(self):
        """A 0 that is written without a unit: it goes with every other number."""
        return self.dims == units.NONE and self.value == 0 and self.fixed


def plain(value):
    return Quantity(float(value), dims=units.NONE)


def length(value):
    return Quantity(float(value), dims=units.dims_of("mm"))


def named(name, value, kind="ratio", dims=None):
    """The value of a param or a scalar `let`, by its name."""
    _unit, deg, gram = KINDS[kind]
    return Quantity(float(value), deg, gram, ("name", name), dims=dims)


# ---- arithmetic


def unit_words(quantity):
    if quantity.dims is not None:
        return units.words(quantity.dims)
    if quantity.deg and quantity.gram:
        return tr("degrees and grams")
    if quantity.deg:
        return tr("degrees")
    return tr("grams") if quantity.gram else tr("a plain number")


def _made(value, deg, gram, tree, parts, dims=None):
    if isinstance(value, complex) or not math.isfinite(value):
        raise Trouble(tr("This formula has no usable result (it is too large or has none)."))
    guess = any(p.guess for p in parts)
    if all(p.fixed for p in parts):
        return Quantity(value, deg, gram, None, guess, dims=dims)
    size = sum(p.size for p in parts)
    if size > MAX_FORMULA:
        raise Trouble(tr("This formula grows to more than {count} numbers and names.", count=MAX_FORMULA))
    return Quantity(value, deg, gram, tree, guess, size, dims)


def _other_kind(values):
    """The first of these numbers that is of another kind than the ones before it, and one of those; else None."""
    first = None
    for value in values:
        if value.nothing:
            continue
        if first is None:
            first = value
        elif (value.deg, value.gram) != (first.deg, first.gram):
            return first, value
        elif None not in (value.dims, first.dims) and value.dims != first.dims:
            return first, value
    return None


def _like(values):
    """The one of them that says what kind they all are."""
    counts = [v for v in values if not v.nothing] or values
    return next((v for v in counts if v.dims is not None), counts[0])


def total(terms):
    """The sum of [(sign, Quantity)]."""
    parts = [term for _sign, term in terms]
    two, first = _other_kind(parts), _like(parts)
    if two:
        raise Trouble(
            tr(
                "This adds {first} and {second}. Write the unit behind the number, such as 30 deg or 5 g.",
                first=unit_words(two[0]),
                second=unit_words(two[1]),
            )
        )
    value = 0.0
    for sign, term in terms:
        value = value + term.value if sign == "+" else value - term.value
    tree = ("sum", tuple((sign, term.tree) for sign, term in terms))
    return _made(value, first.deg, first.gram, tree, parts, first.dims)


def product(factors):
    """The product of [("*" or "/", Quantity)]."""
    value, deg, gram = 1.0, 0, 0
    for sign, factor in factors:
        if sign == "*":
            value, deg, gram = value * factor.value, deg + factor.deg, gram + factor.gram
        else:
            if factor.value == 0:
                raise Trouble(tr("This formula divides by zero."))
            value, deg, gram = value / factor.value, deg - factor.deg, gram - factor.gram
    trees = [(sign, factor.tree) for sign, factor in factors]
    parts = [f for _s, f in factors]
    if any(p.dims is None for p in parts):
        return _made(value, deg, gram, ("prod", tuple(trees)), parts)
    dims, smaller = units.NONE, 0
    for sign, factor in factors:
        one = 1 if sign == "*" else -1
        dims = tuple(a + one * b for a, b in zip(dims, factor.dims))
        smaller += one * units.scaled(factor.dims)
    smaller -= units.scaled(dims)
    if smaller:  # (grams, mm and seconds make millionths of a newton)
        value *= 1e6**smaller
        trees.append(("*" if smaller > 0 else "/", (NUMBER, 1e6 ** abs(smaller))))
    deg, gram, _dims = units.old(dims)
    return _made(value, deg, gram, ("prod", tuple(trees)), parts, dims)


def minus(quantity):
    if quantity.tree[0] == "sum" and len(quantity.tree[1]) == 1 and quantity.tree[1][0][0] == "-":
        inner = quantity.tree[1][0][1]  # (minus minus)
    else:
        inner = ("sum", (("-", quantity.tree),))
    return _made(-quantity.value, quantity.deg, quantity.gram, inner, [quantity], quantity.dims)


def plus(a, b):
    """a + b, without a zero that says nothing."""
    if a.fixed and a.value == 0:
        return b
    if b.fixed and b.value == 0:
        return a
    return total([("+", a), ("+", b)])


def times(a, factor):
    """a times a bare number."""
    if factor == 1:
        return a
    if factor == -1:
        return minus(a)
    return product([("*", a), ("*", plain(factor))])


def _angle(quantity, name):
    if quantity.deg == 1 and quantity.gram == 0 and quantity.dims in (None, units.dims_of("deg")):
        return math.radians(quantity.value)
    if quantity.deg == 0 and quantity.value == 0:
        return 0.0
    raise Trouble(tr("{name}() needs an angle, such as 30 deg.", name=name))


def _alike(values, name):
    if _other_kind(values):
        raise Trouble(tr("The values in {name}() are of different kinds.", name=name))


def _round(value):  # (halves go up, as in most programs; Python's own round goes to even)
    return math.floor(value + 0.5)


def call(name, values):
    """One of the language's functions."""
    wanted = {"min": None, "max": None, "atan2": 2}.get(name, 1)
    if (wanted is None and not values) or (wanted is not None and len(values) != wanted):
        raise Trouble(tr("{name}() takes two values.", name=name) if wanted == 2 else tr("{name}() takes one value.", name=name))
    first, deg, gram = values[0], 0, 0
    known = first.dims is not None
    dims = units.NONE if known else None
    numbers = [v.value for v in values]
    try:
        if name in ("min", "max"):
            _alike(values, name)
            first = _like(values)
            value, deg, gram, dims = (min if name == "min" else max)(numbers), first.deg, first.gram, first.dims
        elif name in ("abs", "floor", "ceil", "round"):
            if known and name != "abs" and first.dims != units.NONE:
                raise Trouble(tr("{name}() takes a plain number, not {found}: divide by the unit it counts in.", name=name, found=unit_words(first)))
            dims = first.dims
            does = {"abs": abs, "floor": math.floor, "ceil": math.ceil, "round": _round}[name]
            value, deg, gram = float(does(numbers[0])), first.deg, first.gram
        elif name == "sqrt":
            if first.value < 0:
                raise Trouble(tr("This takes the square root of a number below 0."))
            if first.deg % 2 or first.gram % 2:
                raise Trouble(tr("This takes the square root of {quantity}.", quantity=unit_words(first)))
            value, deg, gram = math.sqrt(first.value), first.deg // 2, first.gram // 2
            if known:
                if any(d % 2 for d in first.dims):
                    raise Trouble(tr("This takes the square root of {quantity}.", quantity=unit_words(first)))
                dims = tuple(d // 2 for d in first.dims)
                if units.scaled(first.dims) != 2 * units.scaled(dims):
                    raise Trouble(tr("This square root of {quantity} is not converted.", quantity=unit_words(first)))
        elif name in ("sin", "cos", "tan"):
            value = getattr(math, name)(_angle(first, name))
        elif name == "atan2":
            _alike(values, name)
            value, deg = math.degrees(math.atan2(*numbers)), 1
            dims = units.dims_of("deg") if _like(values).dims is not None else None
        else:
            if first.deg or first.gram or first.dims not in (None, units.NONE):
                raise Trouble(tr("{name}() needs a plain number.", name=name))
            value, deg = math.degrees(getattr(math, name)(first.value)), 1
            dims = units.dims_of("deg") if known else None
    except (ValueError, OverflowError):
        raise Trouble(tr("{formula} has no result.", formula="%s(%g)" % (name, first.value)))
    return _made(value, deg, gram, ("call", name, tuple(v.tree for v in values)), values, dims)


FUNCTIONS = "min max abs sqrt sin cos tan asin acos atan atan2 floor ceil round".split()  # no-tr


def pick(items, index):
    """The value of a list of numbers at a place that a param may choose."""
    chosen = items[int(index.value)]
    if chosen.dims is not None and not _other_kind(items):
        kind = _like(items)
        chosen = Quantity(chosen.value, kind.deg, kind.gram, chosen.tree, dims=kind.dims)
    tree = ("pick", index.tree, tuple(i.tree for i in items))
    return _made(chosen.value, chosen.deg, chosen.gram, tree, list(items) + [index], chosen.dims)


# ---- how a tree is written


def digits(value):
    """The shortest text that says exactly this number (24, 0.1, 1e-07)."""
    value = float(value)
    if value == int(value) and abs(value) < 1e15:
        return "%d" % value
    short = "%.15g" % value
    return short if float(short) == value else repr(value)


def _bracket(done, level, wanted):
    return "(%s)" % done if level < wanted else done


def _written(tree):
    """(text, how tightly it binds: 1 sum, 2 product, 3 a single thing)"""
    kind = tree[0]
    if kind == NUMBER:
        return digits(tree[1]), 3 if tree[1] >= 0 else 1
    if kind == "pi":
        return "pi", 3
    if kind == "name":
        return tree[1], 3
    if kind == "call":
        return "%s(%s)" % (tree[1], ", ".join(text(t) for t in tree[2])), 3
    if kind == "pick":
        return "[%s][%s]" % (", ".join(text(t) for t in tree[2]), text(tree[1])), 3
    out, wanted = "", 1 if kind == "sum" else 2
    for i, (sign, part) in enumerate(tree[1]):
        done, level = _written(part)
        done = _bracket(done, level, wanted + (1 if sign in "-/" or (kind == "sum" and i) else 0))
        if i:
            out += " %s %s" % (sign, done)
        else:
            out = {"-": "-", "/": "1 / "}.get(sign, "") + done
    return out, wanted


def text(tree):
    """A formula as the language writes it, without units: angles are degrees."""
    return _written(tree)[0]


# ---- NUM, the plan's numbers


def num(quantity):
    """A Quantity as a NUM: a bare number, or {"value", "formula"}."""
    value = quantity.value
    value = int(value) if value == int(value) and abs(value) < 1e15 else value
    out = value if quantity.fixed else {"value": value, "formula": text(quantity.tree)}
    if quantity.guess:
        out = dict(out) if isinstance(out, dict) else {"value": value}
        out["guess"] = True
    return out


def number(num_):
    """The value of a NUM."""
    return num_["value"] if isinstance(num_, dict) else num_


def formula(num_):
    """The formula of a NUM, or None."""
    return num_.get("formula") if isinstance(num_, dict) else None


def is_num(thing):
    if isinstance(thing, bool):
        return False
    return isinstance(thing, (int, float)) or (isinstance(thing, dict) and "value" in thing)


_trees = {}


def tree_of(source):
    """The tree of a formula's text (as `num` writes it)."""
    if source not in _trees:
        if len(_trees) > 5000:
            _trees.clear()
        _trees[source] = _tree(grammar.expression(source))
    return _trees[source]


def _tree(node):
    if node.kind == "num":
        return (NUMBER, node.value)
    if node.kind == "name":
        return PI if node.value == "pi" else ("name", node.value)
    if node.kind == "attr":
        return ("name", "%s.%s" % (_tree(node.items[0])[1], node.value))
    if node.kind == "neg":
        return ("sum", (("-", _tree(node.items[0])),))
    if node.kind in ("sum", "prod"):
        return (node.kind, tuple((sign, _tree(part)) for sign, part in node.items))
    if node.kind == "call" and node.items[0].kind == "name" and node.items[0].value in FUNCTIONS:
        return ("call", node.items[0].value, tuple(_tree(n) for n in node.items[1:]))
    if node.kind == "index" and node.items[0].kind == "list":
        return ("pick", _tree(node.items[1]), tuple(_tree(n) for n in node.items[0].items))
    raise Trouble(tr("This is not a formula of numbers."))


def quantity(num_):
    """A NUM as a Quantity again (its degrees and grams are not known any more)."""
    if isinstance(num_, dict):
        source = num_.get("formula")
        tree = tree_of(source) if source else None
        return Quantity(float(num_["value"]), 0, 0, tree, bool(num_.get("guess")))
    return Quantity(float(num_))


def names_in(num_):
    """The params and lets that a NUM depends on, in the order they are met."""
    out = []

    def walk(tree):
        if tree[0] == "name":
            if tree[1] not in out:
                out.append(tree[1])
        elif tree[0] in ("sum", "prod"):
            for _sign, part in tree[1]:
                walk(part)
        elif tree[0] == "call":
            for part in tree[2]:
                walk(part)
        elif tree[0] == "pick":
            walk(tree[1])
            for part in tree[2]:
                walk(part)

    source = formula(num_)
    if source:
        walk(tree_of(source))
    return out


# ---- the expression of a Fission parameter


def _dims(unit):
    """{"mm": 1, "s": -2} of "mm/s^2"."""
    out, sign = {}, 1
    for piece in unit.replace("*", " * ").replace("/", " / ").split():
        if piece in "*/":
            sign = 1 if piece == "*" else -1
        elif piece != "1":
            atom, _hat, power = piece.partition("^")
            out[atom] = out.get(atom, 0) + sign * int(power or 1)
            sign = 1
    return {a: n for a, n in out.items() if n}


def _to(done, level, dims, wanted):
    """(text, level) of something with the units `dims` made into `wanted`."""
    for atom in sorted(set(dims) | set(wanted)):
        more = wanted.get(atom, 0) - dims.get(atom, 0)
        if more:
            power = "" if abs(more) == 1 else "^%d" % abs(more)
            done = "%s %s (1 %s%s)" % (_bracket(done, level, 2), "*" if more > 0 else "/", atom, power)
            level = 2
    return done, level


class _Expression:
    """A tree written for FreeCAD's expressions, which carry units: a length plus a bare number is
    an error there, so the units are put in. dims None: a bare number that takes any unit."""

    def __init__(self, rename, units):
        self.rename = rename if callable(rename) else (lambda name: rename.get(name, name))
        self.units = units if callable(units) else (lambda name: units.get(name, ""))

    def of(self, tree):
        """(text, level, dims)"""
        kind = tree[0]
        if kind in (NUMBER, "pi"):
            return _written(tree) + (None,)
        if kind == "name":
            return self.rename(tree[1]), 3, _dims(self.units(tree[1]))
        if kind == "sum":
            parts, dims = self.alike([part for _sign, part in tree[1]])
            out = ""
            for i, ((sign, _part), (done, level)) in enumerate(zip(tree[1], parts)):
                done = _bracket(done, level, 2)
                out += (" %s " % sign if i else sign.strip("+")) + done
            return out, 1, dims
        if kind == "prod":
            return self.product(tree)
        if kind == "pick":
            return self.pick(tree)
        return self.call(tree)

    def alike(self, trees):
        """([(text, level)], dims): all in one unit, bare numbers included."""
        done = [self.of(tree) for tree in trees]
        known = [dims for _t, _l, dims in done if dims is not None]
        if not known:
            return [d[:2] for d in done], None
        same = known[0] if all(k == known[0] for k in known) else {}
        out = []
        for said, level, dims in done:
            if dims is None and same:
                unit = "*".join("%s%s" % (a, "" if n == 1 else "^%d" % n) for a, n in sorted(same.items()))
                simple = level == 3 and len(same) == 1 and list(same.values()) == [1]
                out.append(("%s %s" % (said, unit), 3) if simple else _to(said, level, {}, same))
            else:
                out.append(_to(said, level, dims or {}, same))
        return out, same

    def product(self, tree):
        out, dims, known = "", {}, False
        for i, (sign, part) in enumerate(tree[1]):
            done, level, more = self.of(part)
            done = _bracket(done, level, 3 if sign == "/" else 2)
            known = known or more is not None
            for atom, n in (more or {}).items():
                dims[atom] = dims.get(atom, 0) + (n if sign == "*" else -n)
            out += (" %s " % sign if i else {"/": "1 / "}.get(sign, "")) + done
        return out, 2, {a: n for a, n in dims.items() if n} if known else None

    def pick(self, tree):
        index, level, dims = self.of(tree[1])
        index = _bracket(*_to(index, level, dims or {}, {}), 3)
        parts, same = self.alike(list(tree[2]))
        out = parts[-1][0]
        for i in range(len(parts) - 2, -1, -1):
            out = "(%s == %d ? %s : %s)" % (index, i, parts[i][0], out)
        return out, 3, same

    def call(self, tree):
        name, trees = tree[1], tree[2]
        if name in ("min", "max"):
            parts, dims = self.alike(list(trees))
            return "%s(%s)" % (name, "; ".join(p[0] for p in parts)), 3, dims
        parts = [self.of(t) for t in trees]
        dims = parts[0][2] or {}
        if name == "abs":
            return "abs(%s)" % parts[0][0], 3, parts[0][2]
        if name == "sqrt" and all(n % 2 == 0 for n in dims.values()):
            return "sqrt(%s)" % parts[0][0], 3, {a: n // 2 for a, n in dims.items()}
        if name in ("sin", "cos", "tan"):
            wanted = {"deg": 1} if dims else {}
            return "%s(%s)" % (name, _to(parts[0][0], parts[0][1], dims, wanted)[0]), 3, {}
        bare = "; ".join(_to(said, level, d or {}, {})[0] for said, level, d in parts)
        done = "%s(%s)" % (name, bare)
        if name in ("floor", "ceil", "round"):
            done, level = _to(done, 3, {}, dims)
            return done, level, dims
        return done, 3, {} if name == "sqrt" else {"deg": 1}


def expression(num_, unit, rename=None, units=None):
    """A NUM as the text of a Fission parameter or dimension with `unit` ("mm", "deg", "").

    rename: {own name: the parameter's name} or a function; units: {own name: its unit} or a
    function. A bare number gives "12.5 mm"."""
    source = formula(num_)
    if not source:
        return ("%s %s" % (digits(number(num_)), unit)).strip()
    said, level, dims = _Expression(rename or {}, units or {}).of(tree_of(source))
    if dims is None:
        return ("%s %s" % (_bracket(said, level, 3), unit)).strip()
    return _to(said, level, dims, _dims(unit))[0]


def dims_of(source, units):
    """{"mm": 1} for a formula that gives a length, by the units of its names; None when it is
    made of bare numbers only."""
    return _Expression({}, units).of(tree_of(source))[2]
