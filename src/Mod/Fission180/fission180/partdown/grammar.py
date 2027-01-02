# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown's grammar: the words of a file (text.py) into statements and expressions. Pure
logic, a hand-written parser: nothing of a file is ever run.

parse(name, source) gives a File. A statement that cannot be read keeps its place, with its
Trouble in `error`, and the next line is read as if nothing had happened."""

from . import text as text_
from . import units
from .text import FIRST_LINE, OWN_UNITS, UNITS, VERSIONS, Trouble, clean, together, unknown, words
from ..i18n import tr

MAX_DEPTH = 60  # brackets, signs and calls inside each other
MAX_STATEMENTS = 20000

# What a line of a part can begin with, besides `name = feature(...)`.
# no-tr: begin
PART_WORDS = (
    "material color mass com bought made or designation param let sketch frame use check datum tolerance"
).split()
ASSEMBLY_WORDS = (
    "use joint close pose physics fit arm frame param let check material color mass designation made or bought"
).split()
# no-tr: end
SKETCH_WORDS = ["keep", "let"]
# `word name = ...`
NAMED = {"frame", "use", "joint", "close", "pose", "physics", "fit", "arm", "datum", "tolerance"}
# Words that no statement may take as its name.
RESERVED = set("part assembly sketch param let use on in mass volume area min_wall".split())  # no-tr


class Node:
    """A piece of an expression.

    kind      value              items                        named
    num       the number         (degrees, grams) in it,      its unit or None
                                 all its units (version 3)
    str, name the text
    attr      the word           [what stands before the dot]
    index                        [list, index]
    call                         [called, value, ...]         [(name, Node), ...]
    list                         [Node, ...]                  [(key Node, Node), ...]
    sum       a bracket's bool   [("+" or "-", Node), ...]
    prod                         [("*" or "/", Node), ...]
    both (&)  neg  guess (~)     [Node, ...]
    range                        [from, to]
    compare   the sign           [left, right]"""

    __slots__ = ("kind", "value", "items", "named", "line", "start", "end")

    def __init__(self, kind, line, start, value=None, items=(), named=()):
        self.kind, self.value, self.items, self.named = kind, value, items, named
        self.line, self.start, self.end = line, start, start

    def __repr__(self):
        return "<%s %r %r %r>" % (self.kind, self.value, self.items, self.named)


class Statement:
    """A line of a file. word: "define" for `name = ...`, else the word it begins with.
    more: what else the line says ({"unit", "range", "label", "on", "at", ...}); body: the
    statements in its braces."""

    def __init__(self, word, line):
        self.word, self.line = word, line
        self.name = self.value = self.error = self.note = None
        self.text, self.off, self.more, self.body = "", False, {}, []

    def __repr__(self):
        return "<%s %s, line %d>" % (self.word, self.name, self.line)


class File:
    """A file that was read. kind: "part" or "assembly". error: the Trouble that refuses all
    of it, or None. size: how many words and numbers it has. version: of the language, "2" or "3"."""

    def __init__(self, name):
        self.name, self.kind, self.title, self.note = name, None, "", None
        self.version = VERSIONS[0]
        self.line, self.statements, self.error, self.size = 1, [], None, 0


def parse(name, source):
    """The File of a text. Never raises for what stands in it."""
    out = File(name)
    try:
        source = clean(source)
        said = text_.version(source)
        if said not in VERSIONS:
            raise Trouble(_version_words(said), 1, "refused")
        out.version = said
        _Parser(source, out).file()
    except Trouble as trouble:
        out.error = trouble.at(1)
        out.error.level = "refused"
    except RecursionError:
        out.error = Trouble(tr("Its formulas are nested too deeply."), 1, "refused")
    return out


def expression(source):
    """The Node of one formula (`(gap + 2) / 3`)."""
    parser = _Parser(clean(source), File(""))
    node = parser.expression()
    if parser.now.kind not in ("line", "end"):
        raise parser.surprised(tr("the end of the formula"))
    return node


def tidy(value):
    """A converted number without the dust of the conversion (19.05, not 19.049999999999997)."""
    return float("%.14g" % value)


def _version_words(said):
    if said is None:
        return tr("This is not a Partdown file: its first line has to be {first_line}.", first_line=FIRST_LINE)
    return tr("This file is written in Partdown {version}. Fission 180 reads Partdown {versions}.", version=said, versions=together(VERSIONS))


class _Parser:
    def __init__(self, source, out):
        self.source, self.out = source, out
        self.strict = out.version != "2"  # (every number has its unit)
        self.text = words(source, out.version)
        self.words, self.index, self.depth, self.count = self.text.words, 0, 0, 0
        self.now, out.size = self.words[0], len(self.words)

    # ---- words

    def step(self):
        """The word that stands here; the next one is `now` then."""
        word = self.now
        if self.index < len(self.words) - 1:
            self.index += 1
            self.now = self.words[self.index]
        return word

    def sees(self, *ops):
        return self.now.kind == "op" and self.now.value in ops

    def sees_name(self, *names):
        return self.now.kind == "name" and (not names or self.now.value in names)

    def after(self):
        return self.words[min(self.index + 1, len(self.words) - 1)]

    def take(self, op, wanted=None):
        if not self.sees(op):
            raise self.surprised(wanted or '"%s"' % op)
        return self.step()

    def name(self, what):
        if self.now.kind != "name":
            raise self.surprised(what)
        return self.step()

    def surprised(self, wanted):
        word = self.now
        if word.kind == "line" and word.value == "open":
            return Trouble(tr("A bracket is opened here and never closed."), word.line)
        if word.kind in ("line", "end"):
            return Trouble(tr("The line ends where {wanted} should be.", wanted=wanted), word.line)
        before = self.words[self.index - 1] if self.index else None
        if word.kind == "name" and before is not None and before.kind == "num" and before.line == word.line:
            return unknown(tr('Unknown unit "{word}".'), word.value, units.names() if self.strict else UNITS, word.line)
        if word.kind == "num":
            said = tr("There is the number {number} where {wanted} should be.", number="%g" % word.value, wanted=wanted)
        elif word.kind == "str":
            said = tr('There is the text "{text}" where {wanted} should be.', text=str(word.value)[:40], wanted=wanted)
        else:
            said = tr('There is "{word}" where {wanted} should be.', word=str(word.value)[:40], wanted=wanted)
        return Trouble(said, word.line)

    # ---- the file

    def file(self):
        out = self.out
        self.empty_lines()
        self.step(), self.step()  # (partdown 2)
        self.empty_lines()
        note = self.note_above(self.now.line)
        word = self.name(tr('"part" or "assembly"'))
        if word.value not in ("part", "assembly"):
            raise unknown(tr('Unknown kind of file "{word}".'), word.value, ("part", "assembly"), word.line, "refused")
        out.kind, out.line, out.note = word.value, word.line, note
        if self.now.kind != "str":
            raise self.surprised(tr("its title in quotes"))
        out.title = self.step().value
        self.take("{", tr('"{" (what the assembly is made of)') if out.kind == "assembly" else tr('"{" (what the part is made of)'))
        out.statements = self.block(PART_WORDS if out.kind == "part" else ASSEMBLY_WORDS, self.statement)
        self.empty_lines()
        if self.now.kind != "end":
            trouble = Trouble(tr("Something stands behind the last }. It is not read."), self.now.line, "note")
            extra = Statement("", self.now.line)
            extra.error, extra.text = trouble, self.row(self.now.line)
            out.statements.append(extra)

    def empty_lines(self):
        while self.now.kind == "line":
            self.step()

    def row(self, line):
        rows = self.source.split("\n", line)
        return rows[line - 1].strip()[:200] if line <= len(rows) else ""

    def note_above(self, line):
        """The comments that stand right above a line, blank lines between allowed."""
        found, at = [], line - 1
        rows = self.rows()
        while at > 0:
            if at in self.text.alone:
                found.insert(0, self.text.comments[at])
            elif rows[at - 1].strip():
                break
            at -= 1
        return "\n".join(f for f in found if f) or None

    def rows(self):
        if not hasattr(self, "_rows"):
            self._rows = self.source.split("\n")
        return self._rows

    def block(self, known, read):
        """The statements up to the closing }."""
        out = []
        while True:
            self.empty_lines()
            if self.now.kind == "end":
                self.missing_brace(out)
                return out
            if self.sees("}"):
                self.step()
                return out
            self.count += 1
            if self.count > MAX_STATEMENTS:
                raise Trouble(tr("There are more than {count} lines.", count=MAX_STATEMENTS), self.now.line, "refused")
            out.append(self.one(known, read))

    def missing_brace(self, out):
        last = Statement("", self.now.line)
        last.error = Trouble(tr("A closing } is missing at the end."), self.now.line, "note")
        out.append(last)

    def one(self, known, read):
        """One statement with its text, its note and, if it cannot be read, its trouble."""
        first, line = self.now, self.now.line
        before = self.words[self.index - 1] if self.index else None
        inside = before is not None and before.line == line and before.kind != "line"
        out = Statement("", line)
        out.off = first.off
        self.depth = 0
        try:
            read(out, known)
            if self.now.kind not in ("line", "end") and not self.sees("}"):
                raise self.surprised(tr("the end of the line"))
            if self.now.kind == "line" and self.now.value == "open":
                raise self.surprised("")
        except Trouble as trouble:
            out.error = trouble.at(line)
            self.skip()
        last = self.words[max(self.index - 1, 0)]
        out.text = self.source[first.start : max(last.end, first.end)]
        # (a statement behind its sketch's brace: the note above belongs to the sketch)
        above, beside = None if inside else self.note_above(line), None
        if line in self.text.comments and line not in self.text.alone and not out.body:
            beside = self.text.comments[line]
        elif last.line in self.text.comments and last.line not in self.text.alone:
            beside = self.text.comments[last.line]
        out.note = "\n".join(n for n in (above, beside) if n) or None
        return out

    def skip(self):
        """To the end of a statement that could not be read (its braces with it)."""
        deep = 0
        while self.now.kind != "end":
            if self.now.kind == "line" and deep == 0:
                return
            if self.sees("{"):
                deep += 1
            elif self.sees("}"):
                if deep == 0:
                    return
                deep -= 1
            self.step()

    # ---- statements

    def statement(self, out, known):
        word = self.name(tr("a name or a word such as {words}", words=", ".join(known[-3:])))
        if self.sees("="):
            self.step()
            out.word, out.name = "define", self.free_name(word)
            out.value = self.expression()
            return
        if word.value not in known:
            if self.sees_name() and self.after().value == "=":
                raise unknown(tr('Unknown word "{word}".'), word.value, known, word.line)
            raise unknown(tr('Unknown word at the beginning of a line: "{word}".'), word.value, known, word.line)
        out.word = word.value
        reader = getattr(self, "read_" + word.value, None)
        if reader is not None:
            reader(out)
        elif word.value in NAMED:
            out.name = self.free_name(self.name(tr("a name")))
            self.take("=")
            out.value = self.expression()
        else:
            out.value = self.compare()

    def free_name(self, word):
        if word.value in RESERVED:
            raise Trouble(tr('"{word}" is a word of the language and cannot be a name.', word=word.value), word.line)
        return word.value

    def read_param(self, out):
        out.name = self.free_name(self.name(tr("the param's name")))
        if self.sees(":") or not self.strict:
            self.take(":", tr('":" and the kind of the param'))
            out.more["kind"] = self.name(tr("the kind of the param (length, angle, count ...)")).value
        self.take("=")
        out.value = self.expression()
        if self.sees_name("in"):
            self.step()
            out.more["range"] = self.expression()
        if self.now.kind == "str":
            out.more["label"] = self.step().value

    def read_let(self, out):
        out.name = self.free_name(self.name(tr("a name")))
        self.take("=")
        out.value = self.expression()

    def read_sketch(self, out):
        out.name = self.free_name(self.name(tr("the sketch's name")))
        if not self.sees_name("on"):
            raise self.surprised(tr('"on" and a plane or a face'))
        self.step()
        out.more["on"] = self.expression()
        if self.sees_name("at"):
            self.step()
            out.more["at"] = self.expression()
        self.take("{", tr('"{" (the sketch\'s shapes)'))
        out.body = self.block(SKETCH_WORDS, self.statement)

    def read_color(self, out):
        if self.now.kind != "str":
            out.more["face"] = self.expression()
        out.value = self.string(tr("a color such as #8a8f98 in quotes"))

    def read_material(self, out):
        out.value = self.string(tr("the material's name in quotes"))
        if self.sees("("):
            self.step()
            word = self.name("density")
            if word.value != "density":
                raise unknown(tr('Unknown word "{word}".'), word.value, ["density"], word.line)
            self.take(":")
            out.more["density"] = self.expression()
            self.take(")")

    def read_designation(self, out):
        out.value = self.string(tr("the text in quotes"))

    def read_bought(self, out):
        if self.now.kind == "str":
            out.value = self.step().value

    def read_made(self, out):
        if not self.sees_name("by"):
            raise self.surprised('"by"')
        self.step()
        steps = [self.operation(out)]
        while self.sees_name("then"):
            self.step()
            steps.append(self.operation(out))
        out.value = steps
        if self.sees_name("as"):
            self.step()
            out.more["label"] = self.string(tr("the method's name in quotes"))
        while self.sees(","):
            self.step()
            word = self.name(tr('"material" or "warning"'))
            if word.value == "material":
                out.more["material"] = self.string(tr("a material in quotes"))
                if self.sees("("):
                    self.options_of(out)
            elif word.value == "warning":
                self.string(tr("the warning in quotes"))
                out.more["with"] = True
            else:
                raise unknown(tr('Unknown word "{word}".'), word.value, ["material", "warning"], word.line)

    def read_or(self, out):
        if not self.sees_name("made"):
            raise self.surprised(tr('"made by"'))
        self.step()
        self.read_made(out)

    def operation(self, out):
        found = self.step().value if self.now.kind == "str" else self.name(tr("how it is made")).value
        if self.sees("("):
            self.options_of(out)
        return found

    def options_of(self, out):
        """(walls: 4, infill: 60) behind a way to make something: read, and kept as text."""
        self.step()
        while True:
            self.name(tr("a word"))
            self.take(":")
            self.expression()
            if not self.sees(","):
                break
            self.step()
        self.take(")")
        out.more["with"] = True

    def string(self, wanted):
        if self.now.kind != "str":
            raise self.surprised(wanted)
        return self.step().value

    def read_check(self, out):
        out.value = self.compare()

    read_keep = read_check

    # ---- expressions

    def compare(self):
        left = self.expression()
        if not self.sees("==", "<", ">", "<=", ">="):
            return left
        word = self.step()
        out = Node("compare", word.line, left.start, word.value, [left, self.expression()])
        return out

    def expression(self):
        """The loosest binding: a..b, then & and + -, then * /, then signs."""
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise Trouble(tr("This is nested too deeply."), self.now.line)
        left = self.joined()
        if self.sees(".."):
            word = self.step()
            left = Node("range", word.line, left.start, None, [left, self.joined()])
        self.depth -= 1
        return left

    def joined(self):
        first = self.sum()
        if not self.sees("&"):
            return first
        items = [first]
        while self.sees("&"):
            word = self.step()
            items.append(self.product())
        if self.sees("+", "-") or (first.kind == "sum" and not first.value):
            raise Trouble(tr("Put brackets round one of them: + or - stands beside &."), word.line)
        return Node("both", word.line, first.start, None, items)

    def sum(self):
        first = self.product()
        if not self.sees("+", "-"):
            return first
        items = [("+", first)]
        while self.sees("+", "-"):
            sign = self.step().value
            items.append((sign, self.product()))
        return Node("sum", first.line, first.start, False, items)

    def product(self):
        first = self.signed()
        if not self.sees("*", "/"):
            return first
        items = [("*", first)]
        while self.sees("*", "/"):
            sign = self.step().value
            items.append((sign, self.signed()))
            self.fraction(items)
        if len(items) == 1:
            return items[0][1]
        return Node("prod", first.line, first.start, None, items)

    def fraction(self, items):
        """`3/4 inch` is three quarters of an inch, not 3 divided by 4 inches."""
        if len(items) < 2 or items[-1][0] != "/":
            return
        over, under = items[-2][1], items[-1][1]
        if over.kind != "num" or under.kind != "num" or over.named or not under.named:
            return
        if self.strict and under.named not in units.FRACTIONS:  # (`30 / 1 rev` divides by a turn)
            return
        if items[-2][0] == "/" or (under.named in OWN_UNITS and len(items) > 2):
            return
        if over.value != int(over.value) or under.value == 0:
            return
        times = units.unit(under.named).times if self.strict else UNITS[under.named][1]
        out = Node("num", over.line, over.start, tidy(over.value * times / (under.value / times)))
        out.items, out.named = under.items, under.named
        items[-2:] = [(items[-2][0], out)]

    def signed(self):
        if self.sees("-", "+", "~"):
            word = self.step()
            self.depth += 1
            if self.depth > MAX_DEPTH:
                raise Trouble(tr("This is nested too deeply."), word.line)
            inner = self.signed()
            self.depth -= 1
            if word.value == "+":
                return inner
            if word.value == "-" and inner.kind == "num":
                inner.value = -inner.value
                return inner
            return Node("neg" if word.value == "-" else "guess", word.line, word.start, None, [inner])
        return self.postfix()

    def postfix(self):
        out = self.primary()
        while True:
            if self.sees("."):
                self.step()
                word = self.name(tr("a word behind the dot"))
                out = Node("attr", word.line, out.start, word.value, [out])
            elif self.sees("(") and out.kind in ("name", "attr"):
                out = self.call(out)
            elif self.sees("["):
                word = self.step()
                out = Node("index", word.line, out.start, None, [out, self.expression()])
                self.take("]")
            else:
                return out

    def primary(self):
        word = self.now
        if word.kind == "num":
            self.step()
            if self.strict:
                unit = units.unit(word.unit) if word.unit else None
                value = word.value if unit is None or (unit.times == 1.0 and not unit.zero) else tidy(unit.value(word.value))
                return Node("num", word.line, word.start, value, units.old(unit.dims if unit else units.NONE), word.unit)
            unit = UNITS[word.unit] if word.unit else (None, 1.0, 0, 0)
            value = word.value if unit[1] == 1.0 else tidy(word.value * unit[1])
            return Node("num", word.line, word.start, value, (unit[2], unit[3]), word.unit)
        if word.kind == "str":
            self.step()
            return Node("str", word.line, word.start, word.value)
        if word.kind == "name":
            self.step()
            return Node("name", word.line, word.start, word.value)
        if self.sees("("):
            self.step()
            inner = self.expression()
            self.take(")")
            if inner.kind == "sum":
                inner.value = True
            return inner
        if self.sees("["):
            return self.list()
        raise self.surprised(tr("a value"))

    def list(self):
        word = self.take("[")
        out = Node("list", word.line, word.start, None, [], [])
        while not self.sees("]"):
            item = self.compare()
            if self.sees(":"):
                self.step()
                out.named.append((item, self.compare()))
            else:
                out.items.append(item)
            if not self.sees(","):
                break
            self.step()
        self.take("]", tr('"]" or a comma'))
        return out

    def call(self, called):
        word = self.take("(")
        out = Node("call", word.line, called.start, None, [called], [])
        seen = set()
        while not self.sees(")"):
            if self.now.kind == "name" and self.after().kind == "op" and self.after().value == ":":
                key = self.step()
                self.step()
                if key.value in seen:
                    raise Trouble(tr('"{word}:" stands twice in one line.', word=key.value), key.line)
                seen.add(key.value)
                out.named.append((key.value, self.compare()))
            else:
                if out.named:
                    raise Trouble(
                        tr("This value has no name: behind the first ones, every value needs its name."),
                        self.now.line,
                    )
                out.items.append(self.compare())
            if not self.sees(","):
                break
            self.step()
        self.take(")", tr('")" or a comma'))
        return out
