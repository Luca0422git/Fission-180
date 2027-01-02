# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Code step's language: a program's text is read and walked here (spec: docs/fission180/dev/briefs/
track-g.md, the words: code_words.py, the shapes: code_shapes.py).

A design may come from a stranger, and its program with it. So the text is never given to Python's exec,
eval or import. Python's `ast` turns it into a tree; this file walks the tree itself and knows only the
kinds of nodes in Walker.EXPRESSIONS and Walker.STATEMENTS. A name is a variable of the program or a word of
the table. A method is a word of the table too: nothing is ever looked up on a Python object, so there is
no way from a value to Python's insides. Every number, text and list has a largest size, every step is
counted (Limits), and between two steps the time and the person's Stop are looked at.

What goes wrong is a CodeError: the line, and in plain words what to do.

Pure Python: no FreeCAD, no Qt (the shapes come in as `shapes`, anything with the methods of
code_shapes.Shapes).
"""

import ast
import math
import re
import time

from . import code_words as words
from .i18n import Text, tr, trn

LARGEST = 1e15  # numbers above this are refused
MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": 25.4, "ft": 304.8}
UNIT_NAMES = {"inch": "in", "inches": "in", '"': "in", "millimeter": "mm", "millimeters": "mm", "°": "deg",
              "degree": "deg", "degrees": "deg", "feet": "ft", "foot": "ft"}
FORMAT = re.compile(r"^[<>^]?[+]?0?\d{0,2},?(\.\d{1,2})?[dfgeE%s]?$")
PARAM_NAME = re.compile(r"^[^\W\d_][\w \-]{0,39}$", re.UNICODE)


def capital(text):
    """`text` with a capital letter in front, its translation too."""
    if isinstance(text, Text):
        return Text(capital(text.english), lambda: capital(text.shown))
    return text[:1].upper() + text[1:]


def one_line(text):
    """`text` with one space for every line's end and row of spaces, its translation too."""
    if isinstance(text, Text):
        return Text(one_line(text.english), lambda: one_line(text.shown))
    return " ".join(text.split())


def cut(text, most):
    """The first `most` letters of a text, of its translation too."""
    if isinstance(text, Text):
        return Text(text.english[:most], lambda: text.shown[:most])
    return text[:most]


class CodeError(Exception):
    """What is wrong with a program: `line` (0: not one line's fault) and `text`."""

    def __init__(self, text, line=0, calls=()):
        super().__init__(text)
        self.text, self.line, self.calls = text, line, tuple(calls)

    def __str__(self):
        told = tr("line {line}: {message}", line=self.line, message=self.text) if self.line else self.text
        if self.calls:
            told += " " + tr("(called from line {lines})", lines=", ".join(str(n) for n in self.calls[:3]))
        return told


class Stopped(CodeError):
    """The person pressed Stop."""


class Asked(Stopped):
    """Every value the run was to learn of has been asked for (Walker's `learn`)."""


class Limits:
    """How much a program may use."""

    def __init__(self, steps=3000000, seconds=60.0, items=100000, text=20000, depth=60, nesting=100,
                 source=60000, prints=200, shapes=5000):
        self.steps, self.seconds, self.items, self.text = steps, seconds, items, text
        self.depth, self.nesting, self.source = depth, nesting, source
        self.prints, self.shapes = prints, shapes


class Param:
    """One value a program asks for with param()."""

    def __init__(self, name, kind, unit, start, value, low, high, choices, note, line):
        self.name, self.kind, self.unit = name, kind, unit  # kind: length angle number truth text
        self.start, self.value = start, value  # a length in mm, an angle in degrees
        self.low, self.high, self.choices, self.note, self.line = low, high, choices, note, line

    def record(self):
        return dict(self.__dict__)


class Function:
    """A def of the program."""

    def __init__(self, node, starts, scope):
        self.node, self.starts, self.scope = node, starts, scope


class Arc:
    """arc(through, to) between the points of a line or polygon."""

    def __init__(self, through, to):
        self.through, self.to = through, to


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Return(Exception):
    def __init__(self, value):
        super().__init__()
        self.value = value


# What a person may have meant by something the language does not have.
NOT_THERE = {
    "Import": tr(
        "Import is not part of this language. Everything it knows is there already: sin, cos, sqrt, pi, box."),
    "Lambda": tr("Lambda is not part of this language. Write a small def instead."),
    "ClassDef": tr("Class is not part of this language. Use def."),
    "Try": tr("Try is not part of this language. Check with if first."),
    "With": tr("With is not part of this language, and there are no files."),
    "Global": tr("Global is not part of this language. Let the def return the value instead."),
    "Starred": tr("Leave out the star: union([...]) and the like take a list."),
    "SetComp": tr("Sets are not part of this language. Use a list [ ]."),
    "Set": tr("Sets are not part of this language. Use a list [ ]."),
    "DictComp": tr("Write the dict with a for loop instead."),
    "Delete": tr("Del is not part of this language."),
    "Assert": tr("Assert is not part of this language. Use if and stop(\"why\")."),
    "NamedExpr": tr(":= is not part of this language. Use a line of its own."),
    "Attribute": tr("Only shapes have words after a dot, and they are called: part.move(z=5), part.size()."),
    "AsyncFunctionDef": tr("Async is not part of this language."),
}
NOT_THERE["ImportFrom"] = NOT_THERE["Import"]
NOT_THERE["Nonlocal"] = NOT_THERE["Global"]
NOT_THERE["TryStar"] = NOT_THERE["Try"]
SIGNS = {
    "BitOr": tr("| is not used here: a + b joins two shapes, `or` joins two questions."),
    "BitXor": tr("^ is not used here: a power is written 2 ** 3."),
    "MatMult": tr("{sign} is not used here.", sign="@"),
    "LShift": tr("{sign} is not used here.", sign="<<"),
    "RShift": tr("{sign} is not used here.", sign=">>"),
    "Invert": tr("{sign} is not used here.", sign="~"),
}


LEAVE_MATH = tr("Leave out math: sin, cos, sqrt and pi are there (angles in degrees).")


def kind_of(value):
    """A value's kind in words."""
    if value is None:
        return tr("nothing (None)")
    if isinstance(value, bool):
        return tr("True or False")
    if isinstance(value, (int, float)):
        return tr("a number")
    if isinstance(value, str):
        return tr("a text")
    if isinstance(value, (list, range)):
        return tr("a list")
    if isinstance(value, tuple):
        return tr("a point or a row of values (tuple)")
    if isinstance(value, dict):
        return tr("a dict")
    if isinstance(value, Function):
        return tr("a def")
    if isinstance(value, Arc):
        return tr("an arc")
    return getattr(value, "words", tr("a shape"))


SHAPE_KINDS = {"solid": tr("a solid"), "flat": tr("a flat shape"), "path": tr("a path")}


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


# Every kind of piece a program may be made of; parse() refuses all others before anything runs.
# no-tr: begin (names of ast)
KINDS = frozenset(
    "Module Expr Assign AugAssign AnnAssign If For While FunctionDef Return Pass Break Continue arguments arg "
    "Constant Name List Tuple Dict UnaryOp BinOp BoolOp Compare IfExp Call keyword Attribute Subscript Slice "
    "ListComp GeneratorExp comprehension JoinedStr FormattedValue Load Store "
    "Add Sub Mult Div FloorDiv Mod Pow UAdd USub Not And Or Eq NotEq Lt LtE Gt GtE In NotIn Is IsNot BitAnd".split())
# no-tr: end


def parse(text, limits=None):
    """The program's tree, looked through for what the language does not have."""
    limits = limits or Limits()
    if len(text) > limits.source:
        raise CodeError(trn(
            "The program is too long ({n} character, at most {most}).",
            "The program is too long ({n} characters, at most {most}).",
            len(text), most=limits.source,
        ))
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        raise CodeError(_syntax(exc), exc.lineno or 0)
    except (RecursionError, MemoryError):
        raise CodeError(tr("The program is nested too deep. Split long lines into several."))
    except ValueError as exc:
        raise CodeError(tr("The program cannot be read: {error}", error=str(exc)))
    waiting = [(tree, 0, 0)]
    while waiting:  # (not a recursion: the tree may be deeper than Python can go)
        node, depth, line = waiting.pop()
        line = getattr(node, "lineno", line)
        if depth > limits.nesting:
            raise CodeError(tr("This is nested too deep. Split it into several lines."), line)
        kind = type(node).__name__
        if kind not in KINDS:  # (also in a def nobody calls)
            raise CodeError(NOT_THERE.get(kind) or SIGNS.get(kind)
                            or tr("{word} is not part of this language.", word=kind.capitalize()), line)
        for name in _names(node):
            if "__" in name:
                raise CodeError(tr("Names with two underscores ({name}) are not allowed.", name=name[:40]), line)
        for child in ast.iter_child_nodes(node):
            waiting.append((child, depth + 1, line))
    return tree


def _names(node):
    """Every name a node carries itself."""
    for field in ("id", "attr", "name", "arg"):
        value = getattr(node, field, None)
        if isinstance(value, str):
            yield value


def _syntax(exc):
    said = str(exc.msg or "").strip()
    plain = {
        "invalid syntax": tr("This line cannot be read: a comma, a bracket or an operator is missing or too much."),
        "unexpected indent": tr("This line is moved in too far. Lines that belong together start in the same column."),
        "unindent does not match any outer indentation level":
            tr("This line starts in a column no line above it starts in."),
        "invalid syntax. Perhaps you forgot a comma?": tr("A comma is missing on this line."),
        "invalid syntax. Maybe you meant '==' or ':=' instead of '='?": tr("To compare two values write ==, not =."),
        "invalid decimal literal": tr("A name cannot start with a digit, and a unit is not written behind a number: 5, not "
                                   "5mm."),
        "expected ':'": tr("A colon (:) is missing at the end of this line."),
    }
    odd = re.match(r"invalid character '(.)'", said)
    if odd:
        char = odd.group(1)
        told = tr("The character {character} is not used here.", character=char)
        advice = {
            "“": tr('Quotes are written ".'), "”": tr('Quotes are written ".'), "„": tr('Quotes are written ".'),
            "‘": tr("Quotes are written '."), "’": tr("Quotes are written '."), "–": tr("Minus is written -."),
            "−": tr("Minus is written -."), "×": tr("Times is written *."), "·": tr("Times is written *."),
            "÷": tr("Write / to divide."), "²": tr("Squared is written ** 2.")}.get(char)
        return told + " " + advice if advice else told
    if said == "invalid syntax" and re.search(r"\d\s*(mm|cm|deg\b|°|in(?=\s*($|[,)#])))", exc.text or ""):
        return tr("Numbers stand without a unit here: 5, not 5 mm (units(\"in\") at the top changes what they are).")
    return plain.get(said, said[:1].upper() + said[1:200] + ".")


class Walker:
    """One run of one program."""

    def __init__(self, tree, shapes, values=None, limits=None, stop=None, told=None, design=None, learn=()):
        """shapes: what makes and changes the shapes (code_shapes.Shapes). values: {param's name: the value
        it has now; a length in mm}. stop(): True to end the run. told(line): called as a shape word starts.
        design(kind, name): a shape of the design, as (kind of shape, shape, frame), or a text: why there is none.
        learn: names of values; the run ends as soon as the program has asked for all of them."""
        self.tree, self.shapes = tree, shapes
        shapes.look = self.look  # (between two steps of one long word)
        self.values = dict(values or {})
        self.limits = limits or Limits()
        self.stop, self.told, self.design = stop, told, design
        self.seen = {}  # what the program looked at in the design
        self.steps = 0
        self.until = time.monotonic() + self.limits.seconds
        self.next_look = 0
        self.line = 0
        self.calls = []  # the lines of the calls we are in
        self.unit, self.unit_name = 1.0, "mm"
        self.unit_used = False
        self.params, self.printed, self.made = [], [], []
        self.unused, self.learn = set(self.values), set(learn)

    # -- the run ----------------------------------------------------------------------------------------
    def run(self):
        """Walks the program; the shape it makes. Raises CodeError."""
        try:
            self._block(self.tree.body, [{}])
            if not self.made:
                raise CodeError(tr("The program makes no part yet. End it with make(your_shape)."))
            self.line = self.made[-1][1]
            return self._shape_call(self.shapes.finish, [shape for shape, _line in self.made])
        except CodeError as exc:
            if not exc.line and self.line:
                exc.line = self.line
            exc.calls = exc.calls or tuple(reversed(self.calls))
            raise
        except RecursionError:
            raise CodeError(tr("The program is nested too deep, or a def calls itself without an end."), self.line)
        except MemoryError:
            raise CodeError(tr("The program uses too much memory."), self.line)
        except _Return:
            raise CodeError(tr("return belongs in a def. The part itself is given with make(...)."), self.line)
        except (_Break, _Continue):
            raise CodeError(tr("break and continue belong in a for or while."), self.line)
        except (ArithmeticError, TypeError, ValueError, LookupError, AttributeError) as exc:
            # (a hole in our own checks, not in the program: said so, never more than a sentence)
            raise CodeError(tr("This cannot be worked out ({error}).", error=str(exc)[:120]), self.line)

    def spend(self, amount=1):
        """Counts steps; now and then looks at the clock and at Stop."""
        self.steps += amount
        if self.steps > self.limits.steps:
            raise CodeError(
                tr("The program is too long at work (over {steps} steps): is there a loop without an end?",
                   steps=format(self.limits.steps, ",")))
        if self.steps >= self.next_look:
            self.next_look = self.steps + 500
            self.look()

    def look(self):
        if self.stop is not None and self.stop():
            raise Stopped(tr("Stopped."))
        if time.monotonic() > self.until:
            raise CodeError(tr("The program takes longer than {seconds} seconds. Use fewer or simpler shapes.",
                               seconds="%d" % self.limits.seconds))

    def left(self):
        """Seconds the program still has."""
        return max(0.0, self.until - time.monotonic())

    # -- statements -------------------------------------------------------------------------------------
    def _block(self, body, scope):
        for node in body:
            self.line = getattr(node, "lineno", self.line)
            self.spend()
            how = self.STATEMENTS.get(type(node))
            if how is None:
                raise self._unknown(node)
            how(self, node, scope)

    def _unknown(self, node):
        name = type(node).__name__
        told = NOT_THERE.get(name) or tr("{word} is not part of this language.", word=capital(name))
        if name == "Attribute":
            if isinstance(node.value, ast.Name) and node.value.id == "math":
                told = tr("Leave out math: pi, sin, cos and sqrt are there (angles in degrees).")
            else:
                told = words.INSTEAD_OF.get(node.attr, told)
        return CodeError(told, getattr(node, "lineno", self.line))

    def _expression(self, node, scope):
        self._ev(node.value, scope)

    def _assign(self, node, scope):
        value = self._ev(node.value, scope)
        for target in node.targets:
            self._store(target, value, scope)

    def _annotated(self, node, scope):
        """width: float = 5 (what is said of its kind is passed over)"""
        if node.value is not None:
            self._store(node.target, self._ev(node.value, scope), scope)

    def _augmented(self, node, scope):
        if isinstance(node.target, (ast.Tuple, ast.List)):
            raise CodeError(tr("One name at a time can be changed like this."))
        name = getattr(node.target, "id", None)
        if self.calls and name is not None and name not in scope[-1] and any(name in names for names in scope):
            raise CodeError(tr("{name} belongs to the program outside this def, and a def cannot change it. Return the "
                               "new value instead.", name=name))
        load = self._ev(node.target, scope)
        self._store(node.target, self._binary(type(node.op).__name__, load, self._ev(node.value, scope)), scope)

    def _store(self, target, value, scope):
        if isinstance(target, ast.Name):
            if target.id in words.CONSTANTS:
                raise CodeError(tr("{name} has a fixed value; use another name.", name=target.id))
            scope[-1][target.id] = value
        elif isinstance(target, (ast.Tuple, ast.List)):
            values = self._items(value)
            if len(values) != len(target.elts):
                raise CodeError(trn(
                    "{n} name on the left, {values} values on the right.",
                    "{n} names on the left, {values} values on the right.",
                    len(target.elts), values=len(values),
                ))
            for one, item in zip(target.elts, values):
                self._store(one, item, scope)
        elif isinstance(target, ast.Subscript):
            whole, key = self._ev(target.value, scope), self._ev(target.slice, scope)
            if isinstance(whole, dict):
                whole[self._key(key)] = value
                self._room_one(len(whole))
            elif isinstance(whole, list):
                whole[self._index(whole, key)] = value
            else:
                raise CodeError(tr("Only a list or a dict can be changed at one place, and this is {kind}.",
                                   kind=kind_of(whole)))
        else:
            raise self._unknown(target)

    def _if(self, node, scope):
        self._block(node.body if self._truth(self._ev(node.test, scope)) else node.orelse, scope)

    def _for(self, node, scope):
        if node.orelse:
            raise CodeError(tr("else belongs to if, not to for."), node.orelse[0].lineno)
        for item in list(self._items(self._ev(node.iter, scope))):
            self.line = node.lineno
            self.spend()
            self._store(node.target, item, scope)
            try:
                self._block(node.body, scope)
            except _Break:
                break
            except _Continue:
                continue

    def _while(self, node, scope):
        if node.orelse:
            raise CodeError(tr("else belongs to if, not to while."), node.orelse[0].lineno)
        while self._truth(self._ev(node.test, scope)):
            try:
                self._block(node.body, scope)
            except _Break:
                break
            except _Continue:
                pass
            self.line = node.lineno
            self.spend()

    def _def(self, node, scope):
        given = node.args
        if node.decorator_list:
            raise CodeError(tr("@ above a def is not part of this language."))
        if given.vararg or given.kwarg or given.kwonlyargs or given.posonlyargs:
            raise CodeError(tr("A def takes plain names here: def rib(width, height=5):"))
        starts = [self._ev(one, scope) for one in given.defaults]
        scope[-1][node.name] = Function(node, starts, list(scope))

    def _return(self, node, scope):
        raise _Return(self._ev(node.value, scope) if node.value is not None else None)

    def _pass(self, _node, _scope):
        pass

    def _break(self, _node, _scope):
        raise _Break()

    def _continue(self, _node, _scope):
        raise _Continue()

    # -- expressions ------------------------------------------------------------------------------------
    def _ev(self, node, scope):
        self.steps += 1
        if self.steps >= self.next_look:
            self.spend(0)
        how = self.EXPRESSIONS.get(type(node))
        if how is None:
            raise self._unknown(node)
        return how(self, node, scope)

    def _constant(self, node, _scope):
        value = node.value
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return self._number(value)
        if isinstance(value, str):
            return self._text(value)
        raise CodeError(tr("{word} is not part of this language.", word=type(value).__name__))

    def _number(self, value):
        if isinstance(value, complex):
            raise CodeError(tr("The root of a negative number is not a number."))
        if value != value or abs(value) > LARGEST:
            raise CodeError(tr("A number got too large."))
        return value

    def _text(self, value):
        if len(value) > self.limits.text:
            raise CodeError(tr("A text got too long (at most {most} characters).", most=self.limits.text))
        self.steps += len(value) >> 3
        return value

    def _room(self, count):
        if count > self.limits.items:
            raise CodeError(tr("A list got too long (at most {most} items).", most=format(self.limits.items, ",")))
        self.spend(count >> 2)

    def _name(self, node, scope):
        name = node.id
        for names in reversed(scope):
            if name in names:
                return names[name]
        if name in words.CONSTANTS:
            return words.CONSTANTS[name]
        if name in words.BY_NAME or name in words.PLAIN:
            raise CodeError(tr("{name} is used with brackets: {name}(...).", name=name), node.lineno)
        raise CodeError(tr("{name} is not known here.", name=name) + self._like(name, scope), node.lineno)

    def _like(self, name, scope):
        """" Did you mean box?": a sentence with a space before it, or ""."""
        import difflib

        known = set(words.BY_NAME) | set(words.PLAIN) | set(words.CONSTANTS)
        for names in scope:
            known.update(names)
        near = () if name in words.INSTEAD else difflib.get_close_matches(name[:40], sorted(known), 1, 0.75)
        if near:
            return " " + tr("Did you mean {name}?", name=near[0])
        if name in words.INSTEAD:
            return " " + words.INSTEAD[name]
        if name in words.METHOD_OF:
            return " " + tr("It goes after a shape: {code}.", code="shape" + words.METHOD_OF[name].call())
        return "" if name != "math" else " " + LEAVE_MATH

    def _list(self, node, scope):
        self._room(len(node.elts))
        return [self._ev(one, scope) for one in node.elts]

    def _tuple(self, node, scope):
        self._room(len(node.elts))
        return tuple(self._ev(one, scope) for one in node.elts)

    def _dict(self, node, scope):
        found = {}
        for key, value in zip(node.keys, node.values):
            if key is None:
                raise CodeError(tr("** is not used here."))
            found[self._key(self._ev(key, scope))] = self._ev(value, scope)
        return found

    def _key(self, value):
        """What a dict can be asked by (not a tuple in a tuple: working out its place could take forever)."""
        flat = value if isinstance(value, tuple) else (value,)
        if len(flat) < 20 and all(one is None or isinstance(one, (int, float, str)) for one in flat):
            return value
        raise CodeError(tr("A dict is asked by a number or a text, not by {kind}.", kind=kind_of(value)))

    def _unary(self, node, scope):
        value = self._ev(node.operand, scope)
        if isinstance(node.op, ast.Not):
            return not self._truth(value)
        if isinstance(node.op, ast.Invert):
            raise CodeError(SIGNS["Invert"])
        if not is_number(value):
            raise CodeError(tr("A minus sign goes before a number, and this is {kind}.", kind=kind_of(value)))
        return -value if isinstance(node.op, ast.USub) else value

    def _truth(self, value):
        if value is None or isinstance(value, (bool, int, float, str, list, tuple, dict)):
            return bool(value)
        raise CodeError(tr("{kind} is neither true nor false. Compare something: part.volume() > 100.",
                           kind=capital(kind_of(value))))

    def _both(self, node, scope):
        value = None
        wants = isinstance(node.op, ast.And)
        for one in node.values:
            value = self._ev(one, scope)
            if self._truth(value) != wants:
                return value
        return value

    def _choice(self, node, scope):
        return self._ev(node.body if self._truth(self._ev(node.test, scope)) else node.orelse, scope)

    def _operation(self, node, scope):
        return self._binary(type(node.op).__name__, self._ev(node.left, scope), self._ev(node.right, scope))

    def _binary(self, op, a, b):
        if op in SIGNS:
            raise CodeError(SIGNS[op])
        if is_number(a) and is_number(b):
            return self._arithmetic(op, a, b)
        if self.shapes.is_shape(a) or self.shapes.is_shape(b):
            sign = {"Add": "+", "Sub": "-", "BitAnd": "&"}.get(op)
            if sign is None:
                told = tr("Shapes know a + b (join), a - b (cut) and a & b (common part).")
                raise CodeError(told + " " + tr("To make one bigger: part.scale(2).") if op == "Mult" else told)
            others = b if isinstance(b, (list, tuple)) else [b]
            if not others and self.shapes.is_shape(a) and sign != "&":
                return a
            if not self.shapes.is_shape(a) or not all(self.shapes.is_shape(one) for one in others):
                odd = a if not self.shapes.is_shape(a) else next(o for o in others if not self.shapes.is_shape(o))
                told = tr("{sign} works between shapes, and here is {kind}.", sign=sign, kind=kind_of(odd))
                if sign == "+" and (odd == 0 or odd == [] or isinstance(odd, list)):
                    told += " " + tr("Collect shapes in a list with .append(shape) and join them with union(list).")
                raise CodeError(told)
            return self._shape_call(self.shapes.binary, sign, a, list(others))
        if op == "Add":
            for kind in (str, list, tuple):
                if isinstance(a, kind) and isinstance(b, kind):
                    if kind is str:
                        return self._text(a + b)
                    self._room(len(a) + len(b))
                    return a + b
            if isinstance(a, str) or isinstance(b, str):
                raise CodeError(tr('A text and {kind} cannot be added. Put the value in the text: {code}.',
                                   kind=kind_of(b if isinstance(a, str) else a),
                                   code='f"{width} mm"'))  # no-tr
        if op == "Mult":
            if isinstance(b, (str, list, tuple)):
                a, b = b, a
            if isinstance(a, (str, list, tuple)) and isinstance(b, int) and not isinstance(b, bool):
                size = len(a) * max(b, 0)
                if isinstance(a, str) and size > self.limits.text:
                    raise CodeError(tr("A text got too long (at most {most} characters).", most=self.limits.text))
                self._room(size)
                return a * b
        if op == "Mod" and isinstance(a, str):
            raise CodeError(tr('% on a text is not used here. Write {code}.',
                               code='f"{value:.2f}"'))  # no-tr
        signs = {"Add": "+", "Sub": "-", "Mult": "*", "Div": "/", "FloorDiv": "//", "Mod": "%", "Pow": "**",
                 "BitAnd": "&"}
        raise CodeError(tr("{sign} does not go between {first} and {second}.",
                           sign=signs.get(op, op), first=kind_of(a), second=kind_of(b)))

    def _arithmetic(self, op, a, b):
        try:
            if op == "Add":
                return self._number(a + b)
            if op == "Sub":
                return self._number(a - b)
            if op == "Mult":
                return self._number(a * b)
            if op == "Div":
                return self._number(a / b)
            if op == "FloorDiv":
                return self._number(a // b)
            if op == "Mod":
                return self._number(a % b)
            if op == "Pow":
                if a and abs(b) * abs(math.log10(abs(a))) > 300:
                    if (abs(a) > 1) == (b > 0):
                        raise CodeError(tr("A number got too large."))
                    return 0.0
                return self._number(a ** b if isinstance(a, int) and isinstance(b, int) and b >= 0
                                    else float(a) ** b)
        except ZeroDivisionError:
            raise CodeError(tr("Divided by zero."))
        except OverflowError:
            raise CodeError(tr("A number got too large."))
        raise CodeError(tr("& is for shapes. Two questions are joined with `and`."))

    def _compare(self, node, scope):
        left = self._ev(node.left, scope)
        for op, one in zip(node.ops, node.comparators):
            right = self._ev(one, scope)
            if not self._holds(type(op).__name__, left, right):
                return False
            left = right
        return True

    def _holds(self, op, a, b):
        if op in ("Eq", "NotEq"):
            return self._equal(a, b) == (op == "Eq")
        if op in ("Is", "IsNot"):
            if a is None or b is None or (isinstance(a, bool) and isinstance(b, bool)):
                return (a is b) == (op == "Is")
            raise CodeError(tr("Compare with ==, not with is."))
        if op in ("In", "NotIn"):
            if isinstance(b, str):
                if not isinstance(a, str):
                    raise CodeError(tr("Only a text can be in a text, and this is {kind}.", kind=kind_of(a)))
                found = a in b
            elif isinstance(b, dict):
                found = self._key(a) in b
            else:
                found = any(self._equal(a, one) for one in self._items(b))
            return found == (op == "In")
        self._sortable([a, b])
        return {"Lt": a < b, "LtE": a <= b, "Gt": a > b, "GtE": a >= b}[op]

    def _equal(self, a, b, depth=0):
        """a == b, counted: two lists of lists of lists ... would keep Python's own == busy forever."""
        self.spend()
        if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
            if type(a) is not type(b) or len(a) != len(b):
                return False
            return all(self._equal(x, y, depth + 1) for x, y in zip(a, b))
        if isinstance(a, dict) and isinstance(b, dict):
            return len(a) == len(b) and all(k in b and self._equal(v, b[k], depth + 1) for k, v in a.items())
        if isinstance(a, (int, float, str, bool)) and isinstance(b, (int, float, str, bool)):
            return a == b
        return a is b

    def _sortable(self, values):
        """Numbers, or texts, or short rows of them: what can be put in an order without surprises."""
        def plain(value):
            return is_number(value) or isinstance(value, str)

        rows = all(isinstance(v, (tuple, list)) and all(plain(x) for x in v) for v in values)
        if rows:
            for column in zip(*values):
                self._one_kind(column)
            return
        if not all(plain(v) for v in values):
            odd = next(v for v in values if not plain(v))
            raise CodeError(tr("{kind} cannot be put in an order.", kind=capital(kind_of(odd))))
        self._one_kind(values)

    def _one_kind(self, values):
        self.spend(len(values) >> 2)
        if any(isinstance(v, str) for v in values) and not all(isinstance(v, str) for v in values):
            raise CodeError(tr("A number and a text cannot be compared."))

    def _items(self, value):
        """What a loop goes over."""
        if isinstance(value, dict):
            return list(value)
        if isinstance(value, (list, tuple, str)):
            return value
        if is_number(value):
            raise CodeError(tr("A loop goes over a list, and this is a number: use {code}.",
                               code="range(%s)" % (value if isinstance(value, int) else "...")))  # no-tr
        raise CodeError(tr("A list is needed here, and this is {kind}.", kind=kind_of(value)))

    def _index(self, whole, key):
        if isinstance(key, float) and key.is_integer():
            key = int(key)
        if not isinstance(key, int) or isinstance(key, bool):
            raise CodeError(tr("A place in a list is a whole number, not {kind}.", kind=kind_of(key)))
        if not -len(whole) <= key < len(whole):
            raise CodeError(trn("The list has {n} item, counted from 0: there is no [{index}].",
                                "The list has {n} items, counted from 0: there is no [{index}].", len(whole), index=key))
        return key

    def _subscript(self, node, scope):
        whole = self._ev(node.value, scope)
        if isinstance(node.slice, ast.Slice):
            if not isinstance(whole, (list, tuple, str)):
                raise CodeError(tr("Only a list or a text can be cut like this, not {kind}.", kind=kind_of(whole)))
            ends = []
            for one in (node.slice.lower, node.slice.upper, node.slice.step):
                value = None if one is None else self._ev(one, scope)
                if value is not None and (not isinstance(value, int) or isinstance(value, bool)):
                    raise CodeError(tr("Whole numbers go between [ : ]."))
                ends.append(value)
            if ends[2] == 0:
                raise CodeError(tr("The third number in [ : : ] cannot be 0."))
            self._room(len(whole))
            return whole[slice(*ends)]
        key = self._ev(node.slice, scope)
        if isinstance(whole, dict):
            key = self._key(key)
            if key not in whole:
                raise CodeError(tr("The dict has no {key}.", key=self.told_as(key)))
            return whole[key]
        if isinstance(whole, (list, tuple, str)):
            return whole[self._index(whole, key)]
        raise CodeError(tr("[ ] goes after a list, a dict or a text, not after {kind}.", kind=kind_of(whole)))

    def _comprehension(self, node, scope):
        inner, out = scope + [{}], []

        def go(rest):
            if not rest:
                out.append(self._ev(node.elt, inner))
                self._room_one(len(out))
                return
            first = rest[0]
            if getattr(first, "is_async", 0):
                raise CodeError(tr("{word} is not part of this language.",
                                   word="async"))  # no-tr
            for item in list(self._items(self._ev(first.iter, inner))):
                self.spend()
                self._store(first.target, item, inner)
                if all(self._truth(self._ev(test, inner)) for test in first.ifs):
                    go(rest[1:])

        go(node.generators)
        return out

    def _room_one(self, count):
        if count > self.limits.items:
            self._room(count)

    def _joined(self, node, scope):
        out = []
        for part in node.values:
            if isinstance(part, ast.Constant):
                out.append(self._text(str(part.value)))
            else:
                out.append(self._formatted(part, scope))
            self._text_room(out)
        return "".join(out)

    def _text_room(self, pieces):
        if sum(len(one) for one in pieces) > self.limits.text:
            raise CodeError(tr("A text got too long (at most {most} characters).", most=self.limits.text))
        self.steps += len(pieces)

    def _formatted(self, node, scope):
        """{value:.2f}: the format is a short pattern of our own, never one that asks for a value's insides."""
        value = self._ev(node.value, scope)
        spec = ""
        if node.format_spec is not None:
            spec = self._joined(node.format_spec, scope)
        if not FORMAT.match(spec):
            raise CodeError(tr("The format after : is not known. Use for example .2f (two decimals) or 03d."))
        if not spec:
            return self.told_as(value, quotes=node.conversion == 114)
        if is_number(value):
            if spec[-1] == "d":
                if not float(value).is_integer():
                    raise CodeError(tr("The format d is for whole numbers; use .2f."))
                value = int(value)
            if spec[-1] == "s":
                raise CodeError(tr("The format s is for texts; use .2f."))
            return format(value, spec)
        if isinstance(value, str) and re.match(r"^[<>^]?\d{0,2}(\.\d{1,2})?s?$", spec):
            return format(value, spec)
        raise CodeError(tr("The format {format} does not go with {kind}.", format=spec, kind=kind_of(value)))

    def told_as(self, value, quotes=True, depth=0, room=None):
        """A value as text, never longer than a text may be."""
        room = room if room is not None else [self.limits.text]
        self.spend()
        if isinstance(value, bool) or value is None or isinstance(value, int):
            told = str(value)
        elif isinstance(value, float):
            told = repr(round(value, 9))
        elif isinstance(value, str):
            told = '"%s"' % value if quotes else value
        elif isinstance(value, (list, tuple, dict)):
            told, ends = [], "[]" if isinstance(value, list) else "()" if isinstance(value, tuple) else "{}"
            for one in value:
                if room[0] <= 0 or depth > 20:
                    told.append("...")
                    break
                text = self.told_as(one, True, depth + 1, room)
                if isinstance(value, dict):
                    text += ": " + self.told_as(value[one], True, depth + 1, room)
                told.append(text)
            told = ends[0] + ", ".join(told) + ends[1]
            room[0] -= 2
        else:
            told = self.shapes.told_as(value) if self.shapes.is_shape(value) else kind_of(value)
        if not isinstance(value, (list, tuple, dict)):
            room[0] -= len(told)
        return self._text(cut(told, self.limits.text))

    # -- calls ------------------------------------------------------------------------------------------
    def _call(self, node, scope):
        line = self.line = node.lineno
        for one in node.keywords:
            if one.arg is None:
                raise CodeError(tr("** is not used here."))
        target = node.func
        if isinstance(target, ast.Attribute):
            if isinstance(target.value, ast.Name) and target.value.id == "math" and not any(
                    "math" in names for names in scope):
                if target.attr in ("radians", "degrees"):
                    raise CodeError(words.INSTEAD[target.attr])
                raise CodeError(LEAVE_MATH)
            owner = self._ev(target.value, scope)
            args, named = self._arguments(node, scope)
            self.line = getattr(target, "end_lineno", line) or line
            return self._method(owner, target.attr, args, named)
        if not isinstance(target, ast.Name):
            raise CodeError(tr("Only a name can be called: write the name of a def or a word before the brackets."))
        name = target.id
        found = next((names[name] for names in reversed(scope) if name in names), None)
        args, named = self._arguments(node, scope)
        self.line = line
        if isinstance(found, Function):
            return self._own(name, found, args, named)
        if name in words.PLAIN:
            if named and not (name == "sorted" and set(named) == {"reverse"}):
                raise CodeError(tr("{name} takes no named values.", name=name))
            return self._plain(name, args, named)
        word = words.BY_NAME.get(name)
        if word is not None:
            return self._word(word, args, named)
        if found is not None:
            raise CodeError(tr("{name} is {kind} here, so it cannot be called.", name=name, kind=kind_of(found)))
        raise CodeError(tr("{name} is not known here.", name=name) + self._like(name, scope))

    def _arguments(self, node, scope):
        args = [self._ev(one, scope) for one in node.args]
        named = {}
        for one in node.keywords:
            if one.arg in named:
                raise CodeError(tr("{name} is given twice.", name=one.arg))
            named[one.arg] = self._ev(one.value, scope)
        return args, named

    def _own(self, name, function, args, named):
        """A def of the program."""
        if len(self.calls) >= self.limits.depth:
            raise CodeError(tr("{name} calls itself without an end (more than {most} calls deep).",
                               name=name, most=self.limits.depth))
        names = [one.arg for one in function.node.args.args]
        if len(args) > len(names):
            raise CodeError(trn(
                "{name} takes {n} value, and {given} are given.",
                "{name} takes {n} values, and {given} are given.",
                len(names), name=name, given=len(args),
            ))
        local = dict(zip(names, args))
        for key, value in named.items():
            if key not in names:
                raise CodeError(tr("{name} has no {key}: it takes {names}.", name=name, key=key, names=", ".join(names))
                                if names else tr("{name} has no {key}: it takes nothing.", name=name, key=key))
            if key in local:
                raise CodeError(tr("{name} is given twice.", name=key))
            local[key] = value
        for key, value in zip(names[len(names) - len(function.starts):], function.starts):
            local.setdefault(key, value)
        for key in names:
            if key not in local:
                raise CodeError(tr("{code}: {key} is missing.", code=name, key=key))
        self.calls.append(self.line)
        line = self.line
        result = None
        try:
            self._block(function.node.body, function.scope + [local])
        except _Return as back:
            result = back.value
        except (_Break, _Continue):
            raise CodeError(tr("break and continue belong in a for or while."), self.line)
        except CodeError as exc:
            if not exc.line:
                exc.line = self.line
                exc.calls = tuple(reversed(self.calls))
            raise
        self.calls.pop()
        self.line = line
        return result

    # -- the words of the table ------------------------------------------------------------------------
    def bind(self, word, args, named):
        """The word's arguments by name, checked and in mm."""
        said = word.signature()
        if word.rest:
            if word.name == "print" and set(named) <= {"sep", "end"} and all(isinstance(v, str) for v in named.values()):
                return {"rest": args, "sep": named.get("sep", " ")}
            if named:
                raise CodeError(tr("{name} takes no named values.", name=word.name))
            return {"rest": args}
        given = {}
        if len(args) > len(word.args):
            why = ""
            if word.name in ("union", "intersection", "loft"):
                why = " " + tr("Put them in a list: {code}.", code=word.name + "([a, b, c])")
            elif word.name == "make":
                why = " " + tr("Join the pieces: make(a + b).")
            elif word.args and word.args[0].kind == "points":
                why = " " + tr("Put the points in a list: {code}.", code=word.name + "([(0, 0), (10, 0), (10, 5)])")
            elif any(isinstance(v, int) and is_number(v) for v in args):
                why = " " + tr("(A decimal is written with a point: 10.5, not 10,5.)")
            raise CodeError(tr("{code}: too many values.", code=said) + why)
        for arg, value in zip(word.args, args):
            given[arg.name] = value
        by_name = {arg.name for arg in word.args}
        for key, value in named.items():
            if key not in by_name:
                why = words.INSTEAD_ARG.get(key, "")
                if key in ("h", "amount", "length") and "height" not in by_name or key in ("r", "radius", "d") and (
                        "diameter" not in by_name):
                    why = ""
                raise CodeError(tr("{code}: there is no {key}; {advice}.", code=said, key=key, advice=why) if why
                                else tr("{code}: there is no {key}.", code=said, key=key))
            if key in given:
                raise CodeError(tr("{code}: {key} is given twice.", code=said, key=key))
            given[key] = value
        found = {}
        for arg in word.args:
            if arg.name in given:
                found[arg.name] = self._fit(word, arg, given[arg.name])
            elif arg.needed:
                raise CodeError(tr("{code}: {key} is missing.", code=said, key=arg.name))
            else:
                start = arg.start
                if arg.kind in ("length", "size", "point", "axis") and start is not None:
                    start = self._fit(word, arg, start)
                found[arg.name] = start
        return found

    def _fit(self, word, arg, value):
        """One argument's value as its kind asks (code_words.py), lengths in mm."""
        kind, where = arg.kind, "%s: %s" % (word.name, arg.name)
        if value is None and not arg.needed and arg.start is None:
            return None
        if kind == "any":
            return value
        if kind in ("length", "size", "number", "angle", "count"):
            if not is_number(value):
                told = tr("{where} must be a number, and it is {kind}.", where=where, kind=kind_of(value))
                if isinstance(value, (list, tuple)) and len(value) > 1:
                    told += " " + tr("Leave out the inner brackets: {code}.", code=word.call())
                raise CodeError(told)
            if kind == "count":
                if not float(value).is_integer() or not 1 <= value <= 10000:
                    raise CodeError(tr("{where} must be a whole number from 1 to 10,000, and it is {value}.",
                                       where=where, value=self.told_as(value)))
                return int(value)
            if kind == "size" and value <= 0:
                raise CodeError(tr("{where} must be larger than 0, and it is {value}.",
                                   where=where, value=self.told_as(value)))
            if kind in ("length", "size"):
                given, value = value, self.in_mm(value)
                if abs(value) > 1e6 or (kind == "size" and value < 1e-4):
                    raise CodeError(tr("{where}: {size} is no size for a part (0.0001 mm to 1 km).",
                                       where=where, size="%s %s" % (self.told_as(given), self.unit_name)))
            return float(value)
        if kind == "truth":
            if not isinstance(value, bool):
                raise CodeError(tr("{where} must be True or False.", where=where))
            return value
        if kind == "edges" and isinstance(value, (list, tuple)) and value and all(isinstance(v, str) for v in value):
            return ", ".join(value)  # (["top", "bottom"]: the comma that means or)
        if kind in ("text", "edges"):
            if not isinstance(value, str):
                raise CodeError(tr("{where} must be a text in quotes, and it is {kind}.", where=where, kind=kind_of(value)))
            return value
        if kind == "point":
            return self.point(value, where)
        if kind == "points":
            if not isinstance(value, (list, tuple)) or len(value) < 2 or is_number(value[0]):
                raise CodeError(tr("{where} must be a list of points: [(0, 0), (10, 0), (10, 5)].", where=where))
            self._room(len(value) * 4)
            return [one if isinstance(one, Arc) else self.point(one, where) for one in value]
        if kind == "axis":
            if isinstance(value, str) and value.lower() in ("x", "y", "z"):
                return tuple(1.0 if value.lower() == one else 0.0 for one in "xyz")
            if isinstance(value, (list, tuple)) and len(value) == 3 and all(is_number(v) for v in value):
                length = math.sqrt(sum(float(v) ** 2 for v in value))
                if length > 1e-9:
                    return tuple(v / length for v in value)
            raise CodeError(tr('{where} must be "x", "y", "z" or a direction (x, y, z).', where=where))
        if kind == "shapes":
            if self.shapes.is_shape(value):
                value = [value]
            if isinstance(value, (list, tuple)) and not value:
                raise CodeError(tr("{where}: the list is empty. (part - [] is part: nothing is cut.)", where=where))
            if not isinstance(value, (list, tuple)) or not all(self.shapes.is_shape(v) for v in value):
                raise CodeError(tr("{where} must be a list of shapes: [a, b, c].", where=where))
            return list(value)
        if kind in (words.SOLID, words.FLAT, words.PATH, "shape"):
            if not self.shapes.is_shape(value) or (kind != "shape" and value.kind != kind):
                raise CodeError(tr("{where} must be {wanted}, and it is {kind}.",
                                   where=where, wanted=SHAPE_KINDS.get(kind, tr("a shape")), kind=kind_of(value))
                                + self._hint(kind, value))
            return value
        raise CodeError(tr("{where}: unknown kind {kind}.", where=where, kind=kind))

    def _hint(self, kind, value):
        """What to do about it: a sentence with a space before it, or ""."""
        if isinstance(value, (list, tuple)) and value and all(self.shapes.is_shape(one) for one in value):
            return " " + tr("Join them first: union([a, b, c]).")
        if kind == words.FLAT and getattr(value, "kind", "") == words.PATH:
            return " " + tr("Make a strip of it with .thicken(3), or its outline with polygon([...]).")
        if kind == words.SOLID and getattr(value, "kind", "") == words.FLAT:
            return " " + tr("Make it solid first: .extrude(5).")
        if kind == words.SOLID and getattr(value, "kind", "") == words.PATH:
            return " " + tr("Send a flat shape along it: circle(4).sweep(path).")
        if kind == words.PATH and isinstance(value, (list, tuple)):
            return " " + tr("Write line([...]).")
        return ""

    def in_mm(self, value):
        self.unit_used = True
        return float(value) * self.unit

    def point(self, value, where):
        if (not isinstance(value, (list, tuple)) or len(value) not in (2, 3)
                or not all(is_number(one) for one in value)):
            raise CodeError(tr("{where}: a point is (x, y) or (x, y, z), and this is {value}.",
                               where=where, value=cut(self.told_as(value), 60)))
        found = tuple(self.in_mm(one) for one in value)
        if any(abs(one) > 1e6 for one in found):
            raise CodeError(tr("{where}: {point} is too far away (at most 1 km).",
                               where=where, point=cut(self.told_as(value), 60)))
        return found if len(found) == 3 else found + (0.0,)

    def _shape_call(self, function, *args, **named):
        """Every way into the shapes: the time, Stop, the count of shapes; and the line for whoever watches."""
        self.look()
        if self.told is not None:
            self.told(self.line)
        self.spend(20)
        found = function(*args, **named)
        if self.shapes.count > self.limits.shapes:
            raise CodeError(tr("The program makes too many shapes (over {most}).", most=format(self.limits.shapes, ",")))
        return found

    def _word(self, word, args, named):
        found = self.bind(word, args, named)
        own = getattr(self, "_word_" + word.name, None)
        if own is not None:
            return own(**found)
        return self._shape_call(self.shapes.call, word.name, found)

    def _word_param(self, name, value, unit, min, max, choices, note):  # noqa: A002
        if not PARAM_NAME.match(name):
            raise CodeError(tr("param: a name starts with a letter and has at most 40 letters, digits and spaces."))
        if any(one.name == name for one in self.params):
            raise CodeError(tr("param: there is already a value called {name}.", name=name))
        if len(self.params) >= 100:
            raise CodeError(tr("param: at most 100 values."))
        unit = UNIT_NAMES.get(unit.strip().lower(), unit.strip().lower())
        if unit and unit != "deg" and unit not in MM:
            raise CodeError(tr("param: the unit {unit} is not known. Use mm, cm, m, in, ft, deg or none.", unit=unit[:20]))
        if isinstance(value, bool):
            kind = "truth"
        elif isinstance(value, str):
            kind = "text"
        elif is_number(value):
            kind = "angle" if unit == "deg" else "length" if unit else "number"
        else:
            raise CodeError(tr("param: the value must be a number, a text, True or False, not {kind}.", kind=kind_of(value)))
        if unit and kind in ("truth", "text"):
            raise CodeError(tr("param: only a number has a unit."))
        by = MM.get(unit, 1.0)
        ends = []
        for end in (min, max):
            if end is not None and (not is_number(end) or kind in ("truth", "text")):
                raise CodeError(tr("param: min and max are numbers, for a number."))
            ends.append(None if end is None else end * by)
        if choices is not None:
            if kind in ("truth",) or not isinstance(choices, (list, tuple)) or not 1 < len(choices) <= 50 or not all(
                    isinstance(one, str) if kind == "text" else is_number(one) for one in choices):
                raise CodeError(tr('param: choices is a list like ["round", "square"], of the same kind as the value.'))
            if not any(self._equal(value, one) for one in choices):
                raise CodeError(tr("param: {value} is not one of the choices.", value=cut(self.told_as(value), 60)))
            choices = [one if kind == "text" else one * by for one in choices]
        start = value if kind in ("truth", "text") else value * by
        now = self.values.get(name, start)
        self.unused.discard(name)
        fits = {"truth": bool, "text": str}.get(kind)
        if fits is not None and not isinstance(now, fits) or fits is None and not is_number(now):
            now = start  # (the program asks for another kind of value now than when it was set)
        if fits is None:
            if not abs(now) <= LARGEST:
                now = start
            unit_told = " " + unit if unit else ""
            low, high = ends
            slack = 1e-9 * (1.0 + abs(now))
            if low is not None and now < low - slack or high is not None and now > high + slack:
                is_now, least, most = (
                    None if one is None else self.told_as(one / by) + unit_told for one in (now, low, high))
                self.params.append(Param(name, kind, unit, start, now, low, high, choices, note[:300], self.line))
                if least is None:
                    raise CodeError(tr("{name} is {value}; it must be at most {most}.", name=name, value=is_now, most=most))
                if most is None:
                    raise CodeError(tr("{name} is {value}; it must be at least {least}.",
                                       name=name, value=is_now, least=least))
                raise CodeError(tr("{name} is {value}; it must be at least {least} and at most {most}.",
                                   name=name, value=is_now, least=least, most=most))
        elif kind == "text":
            now = self._text(now)
        if choices is not None and not any(
                one == now if kind == "text" else abs(one - now) < 1e-9 for one in choices):
            now = start
        self.params.append(Param(name, kind, unit, start, now, ends[0], ends[1], choices, note[:300], self.line))
        if self.learn and self.learn <= {one.name for one in self.params}:
            raise Asked(tr("The values are known."))
        if kind == "length":
            self.unit_used = True
            now = now / self.unit
        if kind in ("length", "angle", "number"):
            now = self._number(now)
            if abs(now - round(now)) < 1e-9 * (1.0 + abs(now)):  # (18 / 25.4 * 25.4 is 18)
                now = int(round(now))
        return now

    def _word_units(self, name):
        unit = UNIT_NAMES.get(name.strip().lower(), name.strip().lower())
        if unit not in MM:
            raise CodeError(tr('units: {name} is not known. Use "mm", "cm", "m", "in" or "ft".', name=name[:20]))
        if self.unit_used:
            raise CodeError(tr("units(...) stands at the top, before the first size."))
        self.unit, self.unit_name, self.unit_used = MM[unit], unit, True
        self.shapes.unit, self.shapes.unit_name = self.unit, unit

    def _word_make(self, shape):
        self.made.append((shape, self.line))

    def _word_print(self, rest, sep=" "):
        if len(self.printed) < self.limits.prints:
            told = sep.join(self.told_as(one, quotes=False) for one in rest)
            self.printed.append((self.line, told[:500]))

    def _word_stop(self, why):
        raise CodeError(tr("The program says: {message}", message=why[:500]) if why.strip() else tr("The program stopped itself."))

    def _seen(self, kind, name):
        if self.design is None:
            raise CodeError(tr('{code} works in a Code step: here is no design to look at.', code=kind + '("...")'))
        if not name.strip():
            raise CodeError(tr('{word}: write its name in the quotes, as the browser shows it.', word=kind))
        if len(name) > 200:
            raise CodeError(tr("{word}: no name is that long.", word=kind))
        if (kind, name) not in self.seen:
            if len(self.seen) >= 100:
                raise CodeError(tr("A program can look at 100 bodies and sketches at most."))
            self.look()
            if self.told is not None:
                self.told(self.line)
            found = self.design(kind, name)
            if isinstance(found, str):
                raise CodeError(found)
            self.seen[kind, name] = found
        self.unit_used = True
        return self.seen[kind, name]

    def _word_body(self, name):
        return self._shape_call(self.shapes.from_design, self._seen("body", name), False)

    def _word_sketch(self, name, flat):
        return self._shape_call(self.shapes.from_design, self._seen("sketch", name), flat)

    def _word_arc(self, through, to):
        return Arc(through, to)

    def _method(self, owner, name, args, named):
        if self.shapes.is_shape(owner):
            word = words.METHOD_OF.get(name)
            if word is None:
                import difflib

                near = difflib.get_close_matches(name[:40], list(words.METHOD_OF), 1, 0.6)
                told = tr("A shape has no .{name}.", name=name[:40])
                if name in words.INSTEAD_OF:
                    raise CodeError(told + " " + words.INSTEAD_OF[name])
                raise CodeError(told + " " + tr("Did you mean {name}?", name="." + near[0]) if near else told)
            if owner.kind not in word.of:
                right = [SHAPE_KINDS[one] for one in word.of]
                told = (tr(".{name} goes with {wanted}, and this is {kind}.",
                           name=name, wanted=right[0], kind=kind_of(owner))
                        if len(right) == 1 else
                        tr(".{name} goes with {wanted} or {other}, and this is {kind}.",
                           name=name, wanted=right[0], other=right[1], kind=kind_of(owner)))
                raise CodeError(told + self._hint(word.of[0], owner))
            if name == "move" and len(args) == 1 and not named and isinstance(args[0], (tuple, list)):
                args = list(args[0])
            found = self._shape_call(self.shapes.method, owner, name, self.bind(word, args, named))
            return self._measured(name, found)
        if named:
            raise CodeError(tr(".{name} takes no named values.", name=name))
        if isinstance(owner, list) and name in ("insert", "pop", "index"):
            return self._list_method(owner, name, args)
        if isinstance(owner, list) and name in words.LIST_METHODS:
            if len(args) != 1:
                raise CodeError(tr(".{name} takes one value.", name=name))
            more = [args[0]] if name == "append" else list(self._items(args[0]))
            self._room_one(len(owner) + len(more))
            self.spend(len(more))
            owner.extend(more)
            return None
        if isinstance(owner, dict) and name in words.DICT_METHODS:
            if name == "get":
                if len(args) not in (1, 2):
                    raise CodeError(tr(".get takes the name, and what to give when it is not there."))
                return owner.get(self._key(args[0]), args[1] if len(args) == 2 else None)
            self.spend(len(owner))
            return {"keys": list(owner), "values": list(owner.values()),
                    "items": [(k, v) for k, v in owner.items()]}[name]
        if isinstance(owner, str) and name in words.TEXT_METHODS:
            return self._text_method(owner, name, args)
        there = words.LIST_METHODS if isinstance(owner, list) else words.DICT_METHODS if isinstance(owner, dict) else \
            words.TEXT_METHODS if isinstance(owner, str) else ()
        why = " " + tr("It has {names}.", names=", ".join("." + one for one in there)) if there else ""
        if name in ("sort", "reverse") and isinstance(owner, list):
            made = {"sort": "sorted", "reverse": "reversed"}[name]
            why = " " + tr("Write {code}.",
                            code="points = %s(points)" % made)  # no-tr
        raise CodeError(tr("{kind} has no .{name} here.", kind=capital(kind_of(owner)), name=name[:40]) + why)

    def _list_method(self, owner, name, args):
        if name == "index":
            if len(args) != 1:
                raise CodeError(tr(".index takes the value to look for."))
            for place, one in enumerate(owner):
                if self._equal(one, args[0]):
                    return place
            raise CodeError(tr(".index: the list has no {value}.", value=self.told_as(args[0])[:60]))
        self.spend(1 + (len(owner) >> 4))
        if name == "pop":
            if len(args) > 1:
                raise CodeError(tr(".pop takes a place in the list, or nothing for the last one."))
            return owner.pop(self._index(owner, args[0] if args else -1))
        if len(args) != 2 or not is_number(args[0]):
            raise CodeError(tr(".insert takes a place and a value: points.insert(0, (5, 5))."))
        self._room_one(len(owner) + 1)
        owner.insert(self._whole(".insert", args[0]), args[1])
        return None

    def _text_method(self, owner, name, args):
        if name in ("upper", "lower"):
            return self._text(owner.upper() if name == "upper" else owner.lower())
        if name == "split":
            by = args[0] if args else None
            if by is not None and (not isinstance(by, str) or not by):
                raise CodeError(tr('.split takes the text to split at: "a,b".split(",").'))
            pieces = owner.split(by)
            self._room(len(pieces) * 4)  # (many short texts take far more memory than the one they come from)
            return [self._text(one) for one in pieces]
        if len(args) != 1:
            raise CodeError(tr('.join takes a list of texts: ", ".join(names).'))
        pieces = list(self._items(args[0]))
        if not all(isinstance(one, str) for one in pieces):
            raise CodeError(tr(".join takes a list of texts."))
        if sum(len(one) + len(owner) for one in pieces) > self.limits.text + len(owner):
            raise CodeError(tr("A text got too long (at most {most} characters).", most=self.limits.text))
        return self._text(owner.join(pieces))

    def _measured(self, name, found):
        """A measurement comes in mm; the program counts in its own unit."""
        by = {"size": 1, "low": 1, "high": 1, "center": 1, "length": 1, "area": 2, "volume": 3}.get(name)
        if by is None:
            return found
        by = self.unit ** by
        if isinstance(found, tuple):
            return tuple(one / by for one in found)
        return found / by

    # -- numbers and lists ------------------------------------------------------------------------------
    def _plain(self, name, args, named):
        count = {"round": (1, 2), "range": (1, 3), "atan2": (2, 2), "hypot": (2, 3), "zip": (1, 9), "min": (1, 9999),
                 "max": (1, 9999), "enumerate": (1, 2), "list": (0, 1)}.get(name, (1, 1))
        if not count[0] <= len(args) <= count[1]:
            if count[1] == 1:
                raise CodeError(tr("{name} takes one value, and {given} are given.", name=name, given=len(args)))
            if count[0] != count[1]:
                raise CodeError(tr("{name} takes {least} to {most} values, and {given} are given.",
                                   name=name, least=count[0], most=count[1], given=len(args)))
            raise CodeError(trn(
                "{name} takes {n} value, and {given} are given.",
                "{name} takes {n} values, and {given} are given.",
                count[0], name=name, given=len(args),
            ))
        if name in ("min", "max", "sorted", "sum", "reversed", "enumerate", "len", "list", "any", "all"):
            values = args[0] if len(args) == 1 or name == "enumerate" else args
            if name == "len" and isinstance(values, dict):
                return len(values)
            values = list(self._items(values))
            self.spend(len(values))
            if name == "len":
                return len(values)
            if name == "reversed":
                return values[::-1]
            if name == "enumerate":
                self._all_numbers(name, args[1:])
                first = self._whole(name, args[1]) if len(args) > 1 else 0
                return list(enumerate(values, first))
            if name == "list":
                return values
            if name in ("any", "all"):
                found = [self._truth(one) for one in values]
                return any(found) if name == "any" else all(found)
            if name == "sum":
                if values and self.shapes.is_shape(values[0]):
                    raise CodeError(tr("Shapes are joined with union([...])."))
                self._all_numbers(name, values)
                return self._number(sum(values))
            self._sortable(values)
            if name == "sorted":
                return sorted(values, reverse=self._truth(named.get("reverse", False)))
            if not values:
                raise CodeError(tr("{name} of an empty list.", name=name))
            return min(values) if name == "min" else max(values)
        if name == "zip":
            lists = [self._items(one) for one in args]
            self._room(min(len(one) for one in lists) * len(lists))
            return list(zip(*lists))
        if name == "str":
            return self.told_as(args[0], quotes=False)
        if name in ("int", "float") and isinstance(args[0], str):
            try:
                if len(args[0]) > 40:
                    raise ValueError()
                return self._number(int(args[0]) if name == "int" else float(args[0]))
            except ValueError:
                raise CodeError(tr('"{typed}" is not a number.', typed=args[0][:40]))
        if name in ("int", "float") and isinstance(args[0], bool):
            return int(args[0])
        self._all_numbers(name, args)
        if name == "range":
            args = [self._whole(name, one) for one in args]
            if len(args) == 3 and args[2] == 0:
                raise CodeError(tr("range: the step cannot be 0."))
            found = range(*args)
            size = max(0, -(-(found.stop - found.start) // found.step))
            self._room(size)
            return list(found)
        return self._maths(name, args)

    def _whole(self, name, value):
        if not float(value).is_integer():
            raise CodeError(tr("{name} needs whole numbers, and {value} is none. round(...) or int(...) makes one.",
                               name=name, value=self.told_as(value)))
        return int(value)

    def _all_numbers(self, name, values):
        for one in values:
            if not is_number(one):
                raise CodeError(tr("{name} works on numbers, and here is {kind}.", name=name, kind=kind_of(one)))

    def _maths(self, name, args):
        x = args[0]
        if name == "round":
            digits = self._whole(name, args[1]) if len(args) == 2 else None
            return self._number(round(x) if digits is None else round(float(x), max(-15, min(15, digits))))
        if name == "abs":
            return abs(x)
        if name in ("int", "floor", "ceil"):
            return {"int": int, "floor": math.floor, "ceil": math.ceil}[name](x)
        if name == "float":
            return float(x)
        if name == "sqrt":
            if x < 0:
                raise CodeError(tr("sqrt of a negative number ({value}).", value=self.told_as(x)))
            return math.sqrt(x)
        if name in ("sin", "cos", "tan"):
            turn = math.fmod(x, 360.0)
            if name == "tan" and abs(math.fmod(turn, 180.0)) in (90.0,):
                raise CodeError(tr("tan of {value} degrees is endless.", value=self.told_as(x)))
            exact = {"sin": {0: 0.0, 30: 0.5, 90: 1.0, 150: 0.5, 180: 0.0, 210: -0.5, 270: -1.0, 330: -0.5},
                     "cos": {0: 1.0, 60: 0.5, 90: 0.0, 120: -0.5, 180: -1.0, 240: -0.5, 270: 0.0, 300: 0.5},
                     "tan": {0: 0.0, 45: 1.0, 135: -1.0, 180: 0.0, 225: 1.0, 315: -1.0}}[name]
            told = exact.get(turn % 360.0)
            return told if told is not None else getattr(math, name)(math.radians(turn))
        if name in ("asin", "acos"):
            if abs(x) > 1.0 + 1e-12:
                raise CodeError(tr("{name} takes a number from -1 to 1, and this is {value}.",
                                   name=name, value=self.told_as(x)))
            return math.degrees(getattr(math, name)(max(-1.0, min(1.0, x))))
        if name == "atan":
            return math.degrees(math.atan(x))
        if name == "atan2":
            return math.degrees(math.atan2(*args))
        return self._number(math.hypot(*args))

    STATEMENTS = {
        ast.Expr: _expression, ast.Assign: _assign, ast.AnnAssign: _annotated, ast.AugAssign: _augmented,
        ast.If: _if, ast.For: _for,
        ast.While: _while, ast.FunctionDef: _def, ast.Return: _return, ast.Pass: _pass, ast.Break: _break,
        ast.Continue: _continue,
    }
    EXPRESSIONS = {
        ast.Constant: _constant, ast.Name: _name, ast.List: _list, ast.Tuple: _tuple, ast.Dict: _dict,
        ast.UnaryOp: _unary, ast.BinOp: _operation, ast.BoolOp: _both, ast.Compare: _compare, ast.IfExp: _choice,
        ast.Call: _call, ast.Subscript: _subscript, ast.ListComp: _comprehension, ast.GeneratorExp: _comprehension,
        ast.JoinedStr: _joined,
    }
