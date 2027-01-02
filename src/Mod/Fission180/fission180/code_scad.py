# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reads an OpenSCAD file as far as it goes and writes it as a program of the Code step (spec: docs/fission180/dev/briefs/
track-g2.md, part 4). Written from what the language does; no line of OpenSCAD is used.

translate(text) gives a Translation: the program, and what of the file is not in it: [(line, what)]. A thing that cannot be
said in the Code step's language is left out, named in that list and as a comment in the program. Nothing is guessed at
silently: where the two languages would work out another number from the same line, the line is written another way.

What is different and handled here:
  sizes      cylinders and spheres by radius or diameter; ours are diameters. A cube stands on a corner, a box is centred
  round      a circle is round; only with $fn from 3 to 8 it is meant as a polygon
  names      a name has one value in a scope, the last one written, from the start of the scope; ours go line by line
  lists      a + b adds two vectors, ours joins two lists: which names hold lists is worked out first (Kinds)
  nothing    a loop or an if may make no shape at all: such a piece is a list of shapes here, that may be empty

Pure Python: no FreeCAD, no Qt.
"""

import re
import time

from . import code_lang, code_words
from .i18n import tfmt, tjoin, tr, trn

LONGEST = 200000  # characters of a file
DEEPEST = 60
SECONDS = 10.0  # it is read in the window's own process: longer than this and it stands still too long
_UNTIL = [0.0]


def _look():
    """Ends the reading of a file that takes too long (a stranger's: thousands of modules that call each other)."""
    if time.monotonic() >= _UNTIL[0]:  # (Windows' clock stands still for 15 ms at a time)
        raise ScadError(tr("the file is too involved to be read (over {seconds} seconds).", seconds="%d" % SECONDS))


TOKEN = re.compile(
    r"(?P<space>[ \t\r\n]+)|(?P<comment>//[^\n]*|/\*.*?(?:\*/|\Z))|(?P<text>\"(?:[^\"\\]|\\.)*\")"
    r"|(?P<number>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)|(?P<name>\$?[A-Za-z_]\w*)"
    r"|(?P<sign><=|>=|==|!=|&&|\|\||[-+*/%^!<>=?:;,.(){}\[\]#])", re.S)
FILE = re.compile(r"\b(include|use)\s*<([^>\n]*)>\s*;?")
RESERVED = set(code_words.BY_NAME) | set(code_words.PLAIN) | set(code_words.CONSTANTS) | {
    "and", "or", "not", "if", "else", "elif", "for", "while", "in", "is", "def", "return", "pass", "break", "continue",
    "True", "False", "None", "lambda", "class", "import", "from", "as", "try", "except", "finally", "raise", "with", "global",
    "nonlocal", "del", "assert", "yield", "async", "await", "math"}
SAME = {"sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sqrt", "abs", "floor", "ceil", "round"}
ONE, MANY = "one", "many"  # one shape, or a list of shapes that may be empty


class ScadError(ValueError):
    """The file cannot be read at all; `line`: where."""

    def __init__(self, text, line=0):
        super().__init__(tr("line {line}: {message}", line=line, message=text) if line else text)
        self.line = line


class Unread(Exception):
    """One thing of the file has no word here."""


class Translation:
    def __init__(self, program, missing, notes):
        self.program, self.missing, self.notes = program, missing, notes  # missing: [(line, what)]


# -- reading -------------------------------------------------------------------------------------------------
class Node:
    def __init__(self, kind, line, **more):
        self.kind, self.line = kind, line
        self.__dict__.update(more)


def _tokens(text, missing):
    def left(found):
        line = text.count("\n", 0, found.start()) + 1
        missing.append((line, tr("{command} <{file}>: another file is not read",
                                 command=found.group(1), file=found.group(2)[:60])))
        return " " * 0 + "\n" * found.group().count("\n")

    # (not in a comment or a text: those are cut out first and put back as they were)
    found, at, line = [], 0, 1
    while at < len(text):
        file = FILE.match(text, at)
        if file:
            left(file)
            line += file.group().count("\n")
            at = file.end()
            continue
        one = TOKEN.match(text, at)
        if one is None:
            raise ScadError(tr("the sign {sign} cannot be read.", sign=text[at]), line)
        kind = one.lastgroup
        if kind not in ("space", "comment"):
            found.append((kind, one.group(), line))
        line += one.group().count("\n")
        at = one.end()
    found.append(("end", "", line))
    return found


class Reader:
    """The file's text as a tree."""

    def __init__(self, text, missing):
        self.tokens, self.at, self.depth = _tokens(text, missing), 0, 0

    def peek(self, ahead=0):
        return self.tokens[min(self.at + ahead, len(self.tokens) - 1)][1]

    @property
    def line(self):
        return self.tokens[self.at][2]

    def next(self):
        found = self.tokens[self.at]
        self.at = min(self.at + 1, len(self.tokens) - 1)
        return found

    def take(self, sign):
        if self.tokens[self.at][0] == "text" or self.peek() != sign:
            said = self.peek()[:20]
            raise ScadError(tr("{sign} is missing before {word}.", sign=sign, word=said) if said
                            else tr("{sign} is missing before the end.", sign=sign), self.line)
        self.next()

    def has(self, sign):
        if self.tokens[self.at][0] != "text" and self.peek() == sign:
            self.next()
            return True
        return False

    def name(self):
        kind, said, line = self.next()
        if kind != "name":
            raise ScadError(tr("a name is missing before {word}.", word=said[:20]) if said
                            else tr("a name is missing before the end."), line)
        return said

    # statements
    def file(self):
        found = []
        while self.tokens[self.at][0] != "end":
            found += self.statement()
        return found

    def deeper(self):
        _look()
        self.depth += 1
        if self.depth > DEEPEST:
            raise ScadError(tr("this is nested too deep."), self.line)

    def block(self):
        """{ ... } or one statement: its statements."""
        if self.has("{"):
            found = []
            while not self.has("}"):
                if self.tokens[self.at][0] == "end":
                    raise ScadError(tr("} is missing at the end."), self.line)
                found += self.statement()
            return found
        return self.statement()

    def statement(self):
        self.deeper()
        try:
            return self._statement()
        finally:
            self.depth -= 1

    def _statement(self):
        line, mark = self.line, ""
        while self.tokens[self.at][0] == "sign" and self.peek() in "*#%!" and self.peek():
            mark += self.next()[1]
        if self.has(";"):
            return []
        if self.tokens[self.at][0] == "sign" and self.peek() == "{":
            return [Node("call", line, name="union", args=[], kids=self.block(), mark=mark)]
        name = self.name()
        if name == "module":
            name = self.name()
            return [Node("module", line, name=name, params=self.params(), body=self.block())]
        if name == "function":
            name = self.name()
            params = self.params()
            self.take("=")
            value = self.expression()
            self.take(";")
            return [Node("function", line, name=name, params=params, value=value)]
        if name == "if":
            self.take("(")
            test = self.expression()
            self.take(")")
            body, other = self.block(), []
            if self.peek() == "else" and self.tokens[self.at][0] == "name":
                self.next()
                other = self.block()
            return [Node("if", line, test=test, body=body, other=other, mark=mark)]
        if self.has("="):
            value = self.expression()
            self.take(";")
            return [Node("set", line, name=name, value=value)]
        args = self.args()
        if self.has(";"):
            kids = []
        else:
            kids = self.block()
        return [Node("call", line, name=name, args=args, kids=kids, mark=mark)]

    def params(self):
        self.take("(")
        found = []
        while not self.has(")"):
            name = self.name()
            found.append((name, self.expression() if self.has("=") else None))
            if not self.has(","):
                self.take(")")
                break
        return found

    def args(self):
        self.take("(")
        found = []
        while not self.has(")"):
            name = None
            if self.tokens[self.at][0] == "name" and self.peek(1) == "=":
                name = self.name()
                self.next()
            found.append((name, self.expression()))
            if not self.has(","):
                self.take(")")
                break
        return found

    # expressions
    LEVELS = (("||",), ("&&",), ("==", "!="), ("<", "<=", ">", ">="), ("+", "-"), ("*", "/", "%"))

    def expression(self):
        self.deeper()
        try:
            line = self.line
            if self.peek() in ("let", "assert", "echo") and self.tokens[self.at][0] == "name" and self.peek(1) == "(":
                word = self.name()
                args = self.args()
                return Node("let" if word == "let" else "checked", line, args=args, value=self.expression(), word=word)
            if self.peek() == "function" and self.peek(1) == "(":
                raise ScadError(tr("a function as a value is not read."), line)
            test = self.level(0)
            if self.has("?"):
                yes = self.expression()
                self.take(":")
                return Node("choice", line, test=test, yes=yes, no=self.expression())
            return test
        finally:
            self.depth -= 1

    def level(self, number):
        if number == len(self.LEVELS):
            return self.unary()
        found = self.level(number + 1)
        while self.tokens[self.at][0] == "sign" and self.peek() in self.LEVELS[number]:
            line, sign = self.line, self.next()[1]
            found = Node("binary", line, sign=sign, a=found, b=self.level(number + 1))
        return found

    def unary(self):
        self.deeper()
        try:
            line = self.line
            if self.tokens[self.at][0] == "sign" and self.peek() in ("-", "+", "!"):
                sign = self.next()[1]
                return Node("unary", line, sign=sign, a=self.unary())
            found = self.postfix()
            if self.has("^"):
                return Node("binary", line, sign="^", a=found, b=self.unary())
            return found
        finally:
            self.depth -= 1

    def postfix(self):
        kind, said, line = self.next()
        if kind == "number":
            found = Node("number", line, value=said)
        elif kind == "text":
            found = Node("text", line, value=re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m[1], m[1]), said[1:-1]))
        elif kind == "name":
            if self.tokens[self.at][0] == "sign" and self.peek() == "(":
                found = Node("ask", line, name=said, args=self.args())
            else:
                found = Node("name", line, name=said)
        elif said == "(":
            found = self.expression()
            self.take(")")
        elif said == "[":
            found = self.list(line)
        else:
            raise ScadError(tr("a value is missing before {word}.", word=said[:20]) if said
                            else tr("a value is missing before the end."), line)
        while True:
            line = self.line
            if self.has("["):
                found = Node("index", line, a=found, at=self.expression())
                self.take("]")
            elif self.has("."):
                name = self.name()
                if name not in ("x", "y", "z"):
                    raise ScadError(tr(".{name} is not known.", name=name), line)
                found = Node("index", line, a=found, at=Node("number", line, value=str("xyz".index(name))))
            else:
                return found

    def list(self, line):
        items = []
        while not self.has("]"):
            if self.peek() in ("for", "if", "each", "let") and self.tokens[self.at][0] == "name":
                items.append(self.element())
            else:
                items.append(self.expression())
                if len(items) == 1 and self.has(":"):
                    second = self.expression()
                    third = self.expression() if self.has(":") else None
                    self.take("]")
                    return Node("range", line, start=items[0], step=second if third is not None else None,
                                end=third if third is not None else second)
            if not self.has(","):
                self.take("]")
                break
        return Node("list", line, items=items)

    def element(self):
        """for (...) x, if (...) x, each x, let (...) x within [ ]."""
        self.deeper()
        try:
            line = self.line
            if self.has("("):
                found = self.element()
                self.take(")")
                return found
            word = self.peek()
            if self.tokens[self.at][0] != "name" or word not in ("for", "if", "each", "let"):
                return self.expression()
            self.next()
            if word == "each":
                return Node("each", line, value=self.element())
            if word == "if":
                self.take("(")
                test = self.expression()
                self.take(")")
                value = self.element()
                other = None
                if self.peek() == "else" and self.tokens[self.at][0] == "name":
                    self.next()
                    other = self.element()
                return Node("only", line, test=test, value=value, other=other)
            args = self.args()
            return Node("each_of" if word == "for" else "let", line, args=args, value=self.element(), word=word)
        finally:
            self.depth -= 1


# -- which names hold lists ------------------------------------------------------------------------------------
NUMBER, LIST, TEXT, TRUTH, NONE, MIXED = "number", "list", "text", "truth", "none", "mixed"


def _join(a, b):
    if a is None or a == NONE:
        return b if b is not None else a
    return a if b is None or b == NONE or a == b else MIXED


class Scope:
    """The names of one { } of the file. `inner`: a def of ours starts here."""

    def __init__(self, parent, inner=False):
        self.parent, self.inner = parent, inner
        self.vars, self.functions, self.modules = {}, {}, {}  # scad's name -> Var, Function, Module
        self.fn = parent.fn if parent is not None else None
        self.taken = set() if inner or parent is None else parent.taken  # our names used in this def

    def find(self, kind, name):
        scope = self
        while scope is not None:
            found = getattr(scope, kind).get(name)
            if found is not None and getattr(found, "ready", True):
                return found
            scope = scope.parent
        return None


class Var:
    def __init__(self, ours, value=None):
        self.ours, self.value, self.kind, self.counts = ours, value, None, False
        self.ready = True  # False while the lines above it are worked out: it has no value there yet
        self.omitted = False  # a module's value that some call leaves out


class Def:
    def __init__(self, node, ours, scope):
        self.node, self.ours, self.scope = node, ours, scope
        self.args = [Var(None) for _ in node.params]
        self.kind = None  # what a function gives; a module: ONE or MANY
        self.kids = False  # a module that uses children()


# -- writing -----------------------------------------------------------------------------------------------------
ATOM, POWER, MINUS, TIMES, PLUS, COMPARE, NOT, AND, OR, CHOICE = range(10, 0, -1)


class Said:
    """An expression of ours: its text, how tight it holds together, what kind of value it is."""

    def __init__(self, text, tight=ATOM, kind=NUMBER, value=None):
        self.text, self.tight, self.kind, self.value = text, tight, kind, value  # value: a number known now

    def __str__(self):
        return self.text

    def at(self, tight):
        return self.text if self.tight >= tight else "(%s)" % self.text


def number(value):
    text = "%.12g" % value
    return Said(text, ATOM if value >= 0 else MINUS, NUMBER, float(value))


class Writer:
    def __init__(self, tree, missing):
        self.tree, self.missing, self.notes = tree, missing, []
        self.lines, self.indent = [], 0
        self.quiet = 0  # above 0: only the kinds are worked out
        self.count, self.params = 0, 0
        self.changed = False
        self.busy = set()

    # -- small things --
    def note(self, text):
        if not self.quiet and text not in self.notes:
            self.notes.append(text)

    def left(self, line, what):
        if self.quiet:
            return
        if (line, what) not in self.missing:
            self.missing.append((line, what))
        self.out("# not read, line %d: %s" % (line, " ".join(what.split())))

    def out(self, text):
        if not self.quiet:
            self.lines.append("    " * self.indent + text)

    def fresh(self, scope, wanted):
        """A name of ours that nothing in reach has."""
        base = re.sub(r"_{2,}", "_", wanted.lstrip("$")).strip("_") or "v"
        if base[0].isdigit():
            base = "v" + base
        name, number_ = base, 2
        used, one = set(), scope
        while one is not None:
            used |= one.taken
            one = one.parent
        while name in used or name in RESERVED or name in self.globals:
            name, number_ = "%s_%d" % (base, number_), number_ + 1
        scope.taken.add(name)
        return name

    # -- the whole --
    def run(self):
        self.globals = set()
        top = Scope(None)
        self.declare(self.tree, top)
        for _round in range(8):  # (what a name holds depends on what others hold)
            self.changed, self.quiet = False, 1
            self.block(self.tree, top, top_level=True)
            self.quiet = 0
            if not self.changed:
                break
        self.count = 0
        made = self.block(self.tree, top, top_level=True)
        if made is None:
            told = tjoin("; ", [tr("line {line}: {message}", line=line, message=what)
                                for line, what in sorted(set(self.missing))[:3]])
            raise ScadError(tr("nothing in this file could be read as a part ({reasons}).", reasons=code_lang.cut(told, 300))
                            if self.missing else tr("this file makes no part."))
        self.out("")
        self.out("make(%s)" % self.one(made))
        return "\n".join(self.lines).strip() + "\n"

    def declare(self, body, scope):
        """The names of a scope, all at once: they count from its start."""
        for node in body:
            if node.kind == "set" and node.name.startswith("$"):
                if node.name == "$fn":
                    scope.fn = (node.value, scope)
            elif node.kind == "set":
                if node.name in scope.vars:
                    scope.vars[node.name].value = node.value
                else:
                    scope.vars[node.name] = Var(self.fresh(scope, node.name), node.value)
            elif node.kind in ("module", "function"):
                table = scope.modules if node.kind == "module" else scope.functions
                table[node.name] = Def(node, self.fresh(scope, node.name), scope)
        for found in list(scope.functions.values()) + list(scope.modules.values()):
            if not hasattr(found, "inside"):
                inside = found.inside = Scope(scope, inner=True)
                for (name, _start), var in zip(found.node.params, found.args):
                    var.ours = self.fresh(inside, name)
                    inside.vars[name] = var
                if found.node.kind == "module":
                    found.kids = _uses_children(found.node.body)
                    if found.kids:
                        found.kid_name = self.fresh(inside, "shapes")
                    self.declare(found.node.body, inside)

    def saw(self, var, kind):
        new = _join(var.kind, kind)
        if new != var.kind:
            var.kind, self.changed = new, True

    def block(self, body, scope, top_level=False):
        """Writes a scope's names, then its shapes; gives them: (ONE, text), (MANY, text) or None."""
        # the last value of a name counts, at the place of the first
        done, values = set(), []
        for node in body:
            if node.kind == "set" and not node.name.startswith("$") and node.name not in done:
                done.add(node.name)
                values.append(node)
            elif node.kind == "set" and node.name.startswith("$") and node.name not in ("$fn", "$fa", "$fs"):
                self.left(node.line, "%s = ..." % node.name)
        functions = [scope.functions[n.name] for n in body if n.kind == "function" and scope.functions[n.name].node is n]
        modules = [scope.modules[n.name] for n in body if n.kind == "module" and scope.modules[n.name].node is n]
        for found in functions:
            self.function(found)
        for node in values:
            scope.vars[node.name].ready = False
        for node in values:
            var = scope.vars[node.name]
            try:
                said = self.value(var.value, scope)
            except Unread as exc:
                self.left(var.value.line, tfmt("{name} = ...: {error}", name=node.name, error=str(exc)))
                var.ready = var.dead = True
                continue
            var.ready, var.dead = True, False
            self.saw(var, said.kind)
            var.known = said.value
            if top_level and self.is_plain(var.value) and self.params < 90 and var.ours[0].isalpha():
                self.params += not self.quiet
                self.out('%s = param("%s", %s)' % (var.ours, var.ours, said))
            else:
                self.out("%s = %s" % (var.ours, said))
        for found in modules:
            self.module(found)
        if top_level and (values or functions or modules):
            self.out("")
        shapes = []
        for node in body:
            if node.kind in ("call", "if"):
                made = self.shape(node, scope)
                if made is not None:
                    shapes.append(made)
        return self.together(shapes)

    @staticmethod
    def is_plain(node):
        if node.kind == "unary" and node.sign == "-":
            node = node.a
        return node.kind in ("number", "text") or node.kind == "name" and node.name in ("true", "false")

    # -- defs --
    def head(self, found, more=()):
        """(the names with their start values, the lines that fill in the others)."""
        said, later = [], []
        needed_after = False
        for (name, start), var in zip(found.node.params, found.args):
            if start is None and not needed_after and not var.omitted:
                said.append(var.ours)
                continue
            needed_after = True  # (behind a value with a start all have one)
            if start is None:
                said.append(var.ours + "=None")
                continue
            try:
                value = self.value(start, found.scope)
            except Unread as exc:
                self.left(start.line, tfmt("{name} = ...: {error}", name=name, error=str(exc)))
                said.append(var.ours + "=None")
                continue
            self.saw(var, value.kind)
            if self.is_plain(start):
                said.append("%s=%s" % (var.ours, value))
            else:
                said.append(var.ours + "=None")
                later.append((var.ours, str(value)))
        return ", ".join(said + list(more)), later

    def function(self, found):
        head, later = self.head(found)
        try:
            value = self.value(found.node.value, found.inside)
        except Unread as exc:
            self.left(found.node.line, tr("function {name}: {error}", name=found.node.name, error=str(exc)))
            found.dead = True
            return
        found.dead = False
        kind = _join(found.kind, value.kind)
        if kind != found.kind:
            found.kind, self.changed = kind, True
        self.out("")
        self.out("def %s(%s):" % (found.ours, head))
        self.indent += 1
        self.fill(later)
        self.out("return %s" % value)  # no-tr
        self.indent -= 1
        self.out("")

    def fill(self, later):
        for name, value in later:
            self.out("if %s is None:" % name)  # no-tr
            self.out("    %s = %s" % (name, value))

    def module(self, found):
        self.out("")
        head, later = self.head(found, [found.kid_name + "=[]"] if found.kids else [])
        self.out("def %s(%s):" % (found.ours, head))
        self.indent += 1
        self.fill(later)
        made = self.block(found.node.body, found.inside)
        if made is None:
            made = (MANY, "[]")
        kind = MANY if found.ours in self.recursive or made[0] == MANY else ONE
        if found.kind != kind:
            found.kind, self.changed = kind, True
        self.out("return %s" % ("[%s]" % made[1] if kind == MANY and made[0] == ONE else made[1]))  # no-tr
        self.indent -= 1
        self.out("")

    recursive = frozenset()

    # -- shapes --
    def together(self, shapes):
        """Several shapes as one piece."""
        if not shapes:
            return None
        if len(shapes) == 1:
            return shapes[0]
        if all(kind == ONE for kind, _text in shapes):
            if len(shapes) <= 3:
                return ONE, "(%s)" % " + ".join(text for _kind, text in shapes)
            return ONE, "union([%s])" % ", ".join(text for _kind, text in shapes)
        sure = next((text for kind, text in shapes if kind == ONE), None)
        if sure is not None:
            rest = self.as_list([one for one in shapes if one[1] is not sure])
            return ONE, "(%s + %s)" % (sure, rest)
        return MANY, "(%s)" % self.as_list(shapes)

    @staticmethod
    def as_list(shapes):
        parts, now = [], []
        for kind, text in shapes:
            if kind == ONE:
                now.append(text)
                continue
            if now:
                parts.append("[%s]" % ", ".join(now))
                now = []
            parts.append(text)
        if now or not parts:
            parts.append("[%s]" % ", ".join(now))
        return " + ".join(parts)

    @staticmethod
    def one(made):
        return made[1] if made[0] == ONE else "union(%s)" % made[1]

    def each(self, made, tail):
        """A word put to every shape: a.move(x=5), or [s.move(x=5) for s in a]."""
        if made is None:
            return None
        if not tail:
            return made
        kind, text = made
        if kind == ONE:
            return ONE, text + tail
        self.count += 1
        name = "s%d" % self.count
        return MANY, "[%s%s for %s in %s]" % (name, tail, name, text)  # no-tr

    def shape(self, node, scope):
        """Writes what a statement needs before it; gives its shape."""
        _look()
        mark = getattr(node, "mark", "")
        if "*" in mark or "%" in mark:
            return None  # (switched off, or only shown: not part of the thing)
        if "!" in mark:
            self.note(tr("line {line}: ! (show only this) is taken as if it were not there", line=node.line))
        at, count, missing = len(self.lines), self.count, len(self.missing)
        try:
            if node.kind == "if":
                return self.choice(node, scope)
            return self.call(node, scope)
        except Unread as exc:
            del self.lines[at:]
            if not self.quiet:
                del self.missing[missing:]
                self.count = count
            name = node.name if node.kind == "call" else node.kind
            self.left(node.line, str(exc) if str(exc).startswith(name + ":")
                      else tfmt("{name}: {error}", name=name, error=str(exc)))
            return None

    def inner(self, body, scope):
        inside = getattr(self, "_scopes", None)
        if inside is None:
            inside = self._scopes = {}
        key = (id(body), id(scope))
        if key not in inside:
            inside[key] = Scope(scope)
            self.declare(body, inside[key])
        return inside[key]

    def collect(self, name, made):
        if made is None:
            self.out("pass")
        elif made[0] == ONE:
            self.out("%s.append(%s)" % (name, made[1]))
        else:
            self.out("%s.extend(%s)" % (name, made[1]))

    def pieces(self, scope):
        """A new list for the shapes of a loop or an if."""
        return self.fresh_piece(scope)

    def fresh_piece(self, scope):
        table = self.__dict__.setdefault("_pieces", {})
        number_ = self.count = self.count + 1
        if number_ not in table:
            table[number_] = self.fresh(scope, "pieces")
        return table[number_]

    def choice(self, node, scope):
        test = self.truth(node.test, scope)
        name = self.pieces(scope)
        self.out("%s = []" % name)
        self.out("if %s:" % test)  # no-tr
        self.indent += 1
        self.collect(name, self.block(node.body, self.inner(node.body, scope)))
        self.indent -= 1
        if node.other:
            self.out("else:")
            self.indent += 1
            self.collect(name, self.block(node.other, self.inner(node.other, scope)))
            self.indent -= 1
        return MANY, name

    def loop(self, node, scope):
        name = self.pieces(scope)
        self.out("%s = []" % name)
        inside, depth = self.inner(node.kids, scope), 0
        for var_name, values in node.args:
            if var_name is None:
                raise Unread(tr("a loop needs a name"))
            if var_name not in inside.vars:
                inside.vars[var_name] = Var(self.fresh(inside, var_name))
            text = self.items(values, inside, inside.vars[var_name])
            self.out("for %s in %s:" % (inside.vars[var_name].ours, text))  # no-tr
            self.indent += 1
            depth += 1
        self.collect(name, self.block(node.kids, inside))
        self.indent -= depth
        return MANY, name

    def children(self, node, scope):
        return self.block(node.kids, self.inner(node.kids, scope))

    def pairs(self, node, scope):
        """The children one by one (a difference takes the others from the first)."""
        inside = self.inner(node.kids, scope)
        rest = [n for n in node.kids if n.kind not in ("call", "if")]
        self.block(rest, inside)
        return [made for made in (self.shape(n, inside) for n in node.kids if n.kind in ("call", "if")) if made is not None], [
            n for n in node.kids if n.kind in ("call", "if") and not set(n.mark) & set("*%")]

    def call(self, node, scope):
        name = node.name
        if name == "for":
            return self.loop(node, scope)
        module = scope.find("modules", name)
        if module is not None:
            return self.own(node, module, scope)
        way = getattr(self, "s_" + name, None)
        if way is None:
            raise Unread({
                "hull": tr("hull has no exact way in the geometry kernel; loft or fillet may do"),
                "minkowski": tr("minkowski has no exact way in the geometry kernel; fillet may do"),
                "import": tr("another file is not read (File > Open or Insert does)"), "surface": tr("another file is not read"),
                "polyhedron": tr("a shape made of single triangles is not read"), "projection": tr("not read"), "resize": tr("not read"),
                "multmatrix": tr("a matrix is not read")}.get(name, tr("there is no such module in this file")))
        return way(node, scope)

    def own(self, node, module, scope):
        given = self.fit(node, [name for name, _start in module.node.params], scope, module.args)
        said = [given[name] for name in given]
        if module.kids:
            inside = self.inner(node.kids, scope)
            self.block([n for n in node.kids if n.kind not in ("call", "if")], inside)
            kids = [self.shape(n, inside) for n in node.kids if n.kind in ("call", "if")]
            kids = [one for one in kids if one is not None]
            if kids:
                said.append("%s=%s" % (module.kid_name, self.as_list(kids)))
        if module.ours in self.busy or module.kind is None:
            return MANY, "%s(%s)" % (module.ours, ", ".join(said))
        return module.kind, "%s(%s)" % (module.ours, ", ".join(said))

    def fit(self, node, names, scope, seen=None):
        """{name: "text" or "name=text"} of the arguments of an own module or function, in their order."""
        found, place = {}, 0
        for name, value in node.args:
            if name is not None and name.startswith("$"):
                if name != "$fn":
                    self.note(tr("line {line}: {name} is taken as if it were not there", line=node.line, name=name))
                continue
            named = name is not None
            if not named:
                if place >= len(names):
                    continue  # (one too many: left aside there too)
                name, place = names[place], place + 1
            if name not in names:
                self.note(tr("line {line}: {module} has no value called {name}", line=node.line, module=node.name, name=name))
                continue
            said = self.value(value, scope)
            if seen is not None:
                var = seen[names.index(name)]
                self.saw(var, said.kind)
                found[name] = "%s=%s" % (var.ours, said) if named else str(said)
            else:
                found[name] = said
        for name, var in zip(names, seen or ()):
            if name not in found and not var.omitted:
                var.omitted = self.changed = True
        return found

    def given(self, node, scope, *names):
        """The values of a built-in word by name: {name: Said}; $fn too."""
        found = self.fit(node, list(names), scope)
        return found

    def sides(self, node, scope):
        """3 to 8 when $fn asks for a polygon, else None (round)."""
        value, where = next(((v, scope) for n, v in node.args if n == "$fn"), (None, None))
        if value is None and scope.fn is not None:
            value, where = scope.fn
        if value is None:
            return None
        try:
            known = self.value(value, where).value
        except Unread:
            known = None
        if known is None:
            self.note(tr("line {line}: how many corners $fn asks for is not known beforehand: it is round here", line=node.line))
            return None
        if 0 < known < 9:
            return max(3, int(known))
        if known:
            self.note(tr("circles, cylinders and spheres are truly round here, not polygons with $fn corners"))
        return None

    def across(self, given, r="r", d="d", start=1.0):
        """A diameter from a radius or a diameter."""
        if d in given:
            return given[d]
        if r in given:
            return self.times(given[r], number(2.0))
        return number(2.0 * start) if start is not None else None

    def truly(self, given, name):
        return name in given and given[name].text == "True"

    def centred(self, given, node):
        said = given.get("center")
        if said is None or said.text in ("False", "None"):
            return False
        if said.text != "True":
            raise Unread(tr("center must be true or false written there"))
        return True

    # the words
    def s_union(self, node, scope):
        return self.children(node, scope)

    s_group = s_render = s_union

    def s_color(self, node, scope):
        self.note(tr("colours are left out: the part takes the look of its body"))
        return self.children(node, scope)

    def s_echo(self, node, scope):
        try:
            self.out("print(%s)" % ", ".join(str(self.value(v, scope)) for _n, v in node.args))
        except Unread:
            pass  # (it only says something: no part of the thing)

    def s_assert(self, node, scope):
        if node.args:
            self.out("if not %s:" % self.truth(node.args[0][1], scope, NOT))  # no-tr
            why = self.value(node.args[1][1], scope) if len(node.args) > 1 else Said('"The file\'s assert fails."', kind=TEXT)  # no-tr
            self.out("    stop(%s)" % (why if why.kind == TEXT else "str(%s)" % why))
        return self.children(node, scope) if node.kids else None

    def s_let(self, node, scope):
        inside = self.inner(node.kids, scope)
        for name, value in node.args:
            if name is None or name.startswith("$"):
                continue
            if name not in inside.vars:
                inside.vars[name] = Var(self.fresh(inside, name))
            said = self.value(value, inside)
            self.saw(inside.vars[name], said.kind)
            self.out("%s = %s" % (inside.vars[name].ours, said))
        return self.block(node.kids, inside)

    def s_assign(self, node, scope):
        return self.s_let(node, scope)

    def s_children(self, node, scope):
        names, one = None, scope
        while one is not None and names is None:
            owner = next((m for m in self.all_modules() if m.inside is one), None)
            names = owner.kid_name if owner is not None and owner.kids else None
            one = one.parent
        if names is None:
            raise Unread(tr("children() outside a module"))
        if not node.args:
            return MANY, names
        at = self.value(node.args[0][1], scope)
        if at.kind != NUMBER:
            raise Unread(tr("children() with a list"))
        return ONE, "%s[%s]" % (names, at)

    def all_modules(self):
        found, waiting = [], [self.top]
        while waiting:
            scope = waiting.pop()
            for module in scope.modules.values():
                found.append(module)
                waiting.append(module.inside)
        return found

    def s_difference(self, node, scope):
        made, nodes = self.pairs(node, scope)
        if not made or not nodes:
            return None
        if len(made) < len(nodes):
            self.note(tr("line {line}: a piece of this difference is missing (see the list)", line=node.line))
        first, rest = made[0], made[1:]
        if len(made) < len(nodes) and self.gone_first(nodes[0], scope):
            raise Unread(tr("difference: its first shape could not be read"))
        if not rest:
            return first
        if len(rest) == 1 and rest[0][0] == ONE:
            tail = " - " + rest[0][1]
        else:
            tail = " - (%s)" % self.as_list(rest) if " + " in self.as_list(rest) else " - " + self.as_list(rest)
        if first[0] == ONE:
            return ONE, "(%s%s)" % (first[1], tail)
        self.count += 1
        name = "s%d" % self.count
        return MANY, "[%s%s for %s in %s]" % (name, tail, name, first[1])  # no-tr

    def gone_first(self, node, scope):
        """Is the first shape the one that could not be read?"""
        self.quiet += 1
        try:
            return self.shape(node, self.inner_of(node, scope)) is None
        finally:
            self.quiet -= 1

    def inner_of(self, node, scope):
        return next((s for s in getattr(self, "_scopes", {}).values() if s.parent is scope), scope)

    def s_intersection(self, node, scope):
        made, nodes = self.pairs(node, scope)
        if len(made) < len(nodes):
            raise Unread(tr("intersection: one of its shapes could not be read"))
        if len(made) < 2:
            return made[0] if made else None
        if len(made) == 2:
            return ONE, "(%s & %s)" % (self.one(made[0]), self.one(made[1]))
        return ONE, "intersection([%s])" % ", ".join(self.one(one) for one in made)

    def s_intersection_for(self, node, scope):
        kind, name = self.loop(node, scope)
        return ONE, "intersection(%s)" % name

    # place
    def parts(self, said, node, least=2):
        """The three numbers of a vector: Said each."""
        if said.kind == LIST and getattr(said, "items", None) is not None:
            if len(said.items) < least or any(one.kind != NUMBER for one in said.items):
                raise Unread(trn("{n} numbers are needed in [ ]", "{n} numbers are needed in [ ]", least))
            return list(said.items)
        if said.kind == LIST:
            text = said.at(ATOM)
            return [Said("%s[%d]" % (text, i)) for i in range(3)]
        raise Unread(tr("a vector [x, y, z] is needed"))

    def s_translate(self, node, scope):
        v = self.given(node, scope, "v").get("v")
        made = self.children(node, scope)
        if v is None or made is None:
            return made
        if v.kind != LIST:
            raise Unread(tr("a vector [x, y, z] is needed"))
        items = getattr(v, "items", None)
        if items is None:
            return self.each(made, ".move(%s)" % v)
        said = ["%s=%s" % (axis, one) for axis, one in zip("xyz", items) if one.value != 0.0]
        return self.each(made, ".move(%s)" % ", ".join(said) if said else "")

    def s_rotate(self, node, scope):
        given = self.given(node, scope, "a", "v")
        made = self.children(node, scope)
        a = given.get("a")
        if a is None or made is None:
            return made
        if a.kind != LIST:
            if a.kind != NUMBER:
                raise Unread(tr("an angle or [x, y, z] is needed"))
            if a.value == 0.0:
                return made
            axis = '"z"' if "v" not in given else str(given["v"])
            return self.each(made, ".turn(%s, %s)" % (a, axis))
        tail = "".join('.turn(%s, "%s")' % (one, axis) for axis, one in zip("xyz", self.parts(a, node)) if one.value != 0.0)
        return self.each(made, tail)

    def s_scale(self, node, scope):
        v = self.given(node, scope, "v").get("v")
        made = self.children(node, scope)
        if v is None or made is None:
            return made
        if v.kind == NUMBER:
            return self.each(made, ".scale(%s)" % v)
        items = self.parts(v, node)
        if getattr(v, "items", None) is None:
            self.note(tr("line {line}: three numbers are expected in scale", line=node.line))
        return self.each(made, ".scale(%s)" % ", ".join(str(one) for one in (items + [number(1), number(1)])[:3]))

    def s_mirror(self, node, scope):
        v = self.given(node, scope, "v").get("v")
        made = self.children(node, scope)
        if v is None or made is None:
            return made
        items = self.parts(v, node)
        known = [one.value for one in items]
        if known == [0.0] * len(known):
            return made
        way = next((axis for i, axis in enumerate("xyz") if i < len(known) and known[i] not in (None, 0.0)
                    and all(k == 0.0 for j, k in enumerate(known) if j != i)), None)
        return self.each(made, ".mirror(%s)" % (
            '"%s"' % way if way else "(%s)" % ", ".join(str(one) for one in (items + [number(0)])[:3])))

    # solids
    def s_cube(self, node, scope):
        given = self.given(node, scope, "size", "center")
        size = given.get("size", number(1))
        items = [size] * 3 if size.kind == NUMBER else self.parts(size, node)
        if len(items) < 3:
            raise Unread(tr("three sizes are needed"))
        text = "box(%s)" % ", ".join(str(one) for one in items[:3])
        if self.centred(given, node):
            return ONE, "%s.move(z=%s)" % (text, self.half(items[2], True))
        return ONE, "%s.move(x=%s, y=%s)" % (text, self.half(items[0]), self.half(items[1]))

    def half(self, said, minus=False):
        found = self.over(said, number(-2.0 if minus else 2.0)) if said.value is not None else \
            Said("%s%s / 2" % ("-" if minus else "", said.at(TIMES if not minus else ATOM)), TIMES)
        return found

    def s_sphere(self, node, scope):
        given = self.given(node, scope, "r", "d")
        if self.sides(node, scope):
            self.note(tr("line {line}: a sphere with few corners ($fn) is a round ball here", line=node.line))
        return ONE, "sphere(%s)" % self.across(given)

    def s_cylinder(self, node, scope):
        given = self.given(node, scope, "h", "r1", "r2", "center", "r", "d", "d1", "d2")
        high = given.get("h", number(1))
        plain = "r" in given or "d" in given
        ends = [self.across(given, "r1", "d1", None), self.across(given, "r2", "d2", None)]
        if ends == [None, None]:
            ends = [self.across(given)] * 2
        else:
            both = self.across(given) if plain else number(2)
            ends = [one if one is not None else both for one in ends]
        same = ends[0] is ends[1] or ends[0].text == ends[1].text
        sides = self.sides(node, scope)
        if sides and same:
            text = "regular_polygon(%d, %s).extrude(%s)" % (sides, ends[0], high)  # no-tr
        elif sides:
            if ends[0].value is None or ends[1].value is None:
                self.note(tr("line {line}: a pyramid whose top or bottom becomes 0 needs a small number there", line=node.line))
            if 0.0 in (ends[0].value, ends[1].value):
                self.note(tr("line {line}: the point of the pyramid is 0.001 wide", line=node.line))
            rims = ["regular_polygon(%d, %s)" % (sides, one if one.value != 0.0 else "0.001") for one in ends]  # no-tr
            text = "loft([%s, %s.move(z=%s)], straight=True)" % (rims[0], rims[1], high)  # no-tr
        elif same:
            text = "cylinder(%s, %s)" % (ends[0], high)
        else:
            text = "cone(%s, %s, %s)" % (ends[0], ends[1], high)
        if self.centred(given, node):
            text += ".move(z=%s)" % self.half(high, True)
        return ONE, text

    # flat shapes
    def s_square(self, node, scope):
        given = self.given(node, scope, "size", "center")
        size = given.get("size", number(1))
        items = [size] * 2 if size.kind == NUMBER else self.parts(size, node)[:2]
        text = "rectangle(%s, %s)" % tuple(items)
        if self.centred(given, node):
            return ONE, text
        return ONE, "%s.move(x=%s, y=%s)" % (text, self.half(items[0]), self.half(items[1]))

    def s_circle(self, node, scope):
        given = self.given(node, scope, "r", "d")
        sides = self.sides(node, scope)
        if sides:
            return ONE, "regular_polygon(%d, %s)" % (sides, self.across(given))  # no-tr
        return ONE, "circle(%s)" % self.across(given)

    def s_polygon(self, node, scope):
        given = self.given(node, scope, "points", "paths", "convexity")
        points = given.get("points")
        if points is None or points.kind != LIST:
            raise Unread(tr("polygon without a list of points"))
        paths = given.get("paths")
        if paths is None or paths.text == "None":
            return ONE, "polygon(%s)" % points
        rows = getattr(paths, "items", None)
        if rows is None:
            raise Unread(tr("polygon: paths must be written there"))
        if rows and rows[0].kind != LIST:
            rows = [paths]
        made = ["polygon([%s[i] for i in %s])" % (points.at(ATOM), row) for row in rows]  # no-tr
        if len(made) == 1:
            return ONE, made[0]
        self.note(tr("line {line}: the first path of the polygon is its outside, the others are holes", line=node.line))
        return ONE, "(%s - [%s])" % (made[0], ", ".join(made[1:]))

    def s_text(self, node, scope):
        given = self.given(node, scope, "text", "size", "font", "halign", "valign", "spacing", "direction", "language",
                           "script")
        if "text" not in given:
            raise Unread(tr("text without letters"))
        self.note(tr("letters are of another font here: their width differs a little"))
        said = given["text"]
        text = "text(%s, %s)" % (said if said.kind == TEXT else "str(%s)" % said, given.get("size", number(10)))
        moves = []
        for key, axis, i in (("halign", "x", 0), ("valign", "y", 1)):
            way = given[key].text.strip('"') if key in given else ""
            if way == "center":
                moves.append("%s=-letters.center()[%d]" % (axis, i))
            elif way in ("right", "top"):
                moves.append("%s=-letters.high()[%d]" % (axis, i))
        if moves:
            name = self.pieces(scope)
            self.out("%s = %s" % (name, text))
            return ONE, "%s.move(%s)" % (name, ", ".join(moves).replace("letters", name))
        return ONE, text

    def s_offset(self, node, scope):
        given = self.given(node, scope, "r", "delta", "chamfer")
        made = self.children(node, scope)
        if made is None:
            return None
        if self.truly(given, "chamfer"):
            raise Unread(tr("offset with chamfer"))
        by = given.get("delta") or given.get("r") or number(1)
        return ONE, "%s.offset(%s%s)" % (self.one(made), by, "" if "delta" in given else ", round=True")  # no-tr

    # flat to solid
    def s_linear_extrude(self, node, scope):
        given = self.given(node, scope, "height", "center", "convexity", "twist", "slices", "scale")
        if "file" in given or any(n in ("file", "layer") for n, _v in node.args):
            raise Unread(tr("another file is not read"))
        made = self.children(node, scope)
        if made is None:
            return None
        high = given.get("height", number(100))
        twist, scale = given.get("twist"), given.get("scale")
        if twist is not None and twist.value == 0.0:
            twist = None
        if scale is not None and (scale.value == 1.0 or [getattr(one, "value", None) for one in getattr(
                scale, "items", None) or [None]] == [1.0, 1.0]):
            scale = None
        if scale is not None:
            if twist is not None:
                raise Unread(tr("linear_extrude with twist and scale at once"))
            if scale.value == 0.0:
                raise Unread(tr("linear_extrude that ends in a point (scale = 0)"))
            if scale.kind == LIST:
                two = self.parts(scale, node)
                tail = ".scale(%s, %s, 1)" % (two[0], two[1])
            else:
                tail = ".scale(%s)" % scale
            name = self.pieces(scope)
            self.out("%s = %s" % (name, self.one(made)))
            found = ONE, "loft([%s, %s%s.move(z=%s)], straight=True)" % (name, name, tail, high)  # no-tr
        else:
            found = self.each(made, ".extrude(%s%s)" % (
                high, "" if twist is None else ", twist=%s" % self.negative(twist)))
        if self.centred(given, node):
            found = self.each(found, ".move(z=%s)" % self.half(high, True))
        return found

    def s_rotate_extrude(self, node, scope):
        given = self.given(node, scope, "angle", "convexity")
        self.sides(node, scope)
        made = self.children(node, scope)
        angle = given.get("angle")
        return self.each(made, ".revolve(%s)" % ("" if angle is None or angle.value == 360.0 else angle))

    # -- values --
    def value(self, node, scope):
        _look()
        return getattr(self, "v_" + node.kind)(node, scope)

    def truth(self, node, scope, tight=0):
        return self.value(node, scope).at(tight)

    def v_number(self, node, _scope):
        return number(float(node.value))

    def v_text(self, node, _scope):
        said = node.value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")
        return Said('"%s"' % said, kind=TEXT)

    def v_name(self, node, scope):
        fixed = {"true": Said("True", kind=TRUTH), "false": Said("False", kind=TRUTH), "undef": Said("None", kind=NONE),
                 "PI": Said("pi", value=3.141592653589793)}.get(node.name)
        if fixed is not None and scope.find("vars", node.name) is None:
            return fixed
        if node.name == "$t":
            return number(0)
        if node.name == "$preview":
            return Said("False", kind=TRUTH)
        if node.name == "$children":
            return Said("len(%s)" % self.s_children(Node("call", node.line, args=[]), scope)[1])
        if node.name.startswith("$"):
            raise Unread(tr("{name} is not read", name=node.name))
        var = scope.find("vars", node.name)
        if var is None:
            raise Unread(tr("{name} has no value", name=node.name))
        if getattr(var, "dead", False):
            raise Unread(tr("{name} could not be read", name=node.name))
        if var.kind == MIXED:
            self.note(tr("{name} is a number in one place and a list in another: look at the lines with it", name=node.name))
        return Said(var.ours, kind=var.kind if var.kind is not None else NUMBER, value=getattr(var, "known", None)
                    if var.value is not None else None)

    def v_list(self, node, scope):
        if any(one.kind in ("each_of", "only", "each", "let") for one in node.items):
            parts, now = [], []
            for one in node.items:
                if one.kind in ("each_of", "only", "each") or one.kind == "let" and self.many(one):
                    if now:
                        parts.append("[%s]" % ", ".join(now))
                        now = []
                    parts.append(self.element(one, scope))
                else:
                    now.append(str(self.value(one, scope)))
            if now:
                parts.append("[%s]" % ", ".join(now))
            return Said(" + ".join(parts), ATOM if len(parts) == 1 else PLUS, LIST)
        items = [self.value(one, scope) for one in node.items]
        found = Said("[%s]" % ", ".join(str(one) for one in items), kind=LIST)
        found.items = items
        return found

    @staticmethod
    def many(node):
        while node.kind == "let":
            node = node.value
        return node.kind in ("each_of", "only", "each")

    def element(self, node, scope):
        """A list for one for / if / each within [ ]."""
        if node.kind == "each":
            if self.many(node.value) or node.value.kind in ("each_of", "only"):
                raise Unread(tr("each before a for"))
            said = self.value(node.value, scope)
            return said.at(PLUS + 1) if said.kind == LIST else "[%s]" % said
        loops, inside = "", scope
        while node.kind in ("each_of", "only", "let"):
            if node.kind == "only":
                if node.other is not None or not loops:
                    raise Unread(tr("an if with else, or without a for, within [ ]"))
                loops += " if %s" % self.truth(node.test, inside, OR)  # no-tr
                node = node.value
                continue
            inside = self.bound(node, inside)
            if node.kind == "each_of":
                for name, values in node.args:
                    if name is None:
                        raise Unread(tr("a for without a name"))
                    var = inside.vars.get(name) or Var(self.fresh(inside, name))
                    text = self.items(values, inside, var)
                    inside.vars[name] = var
                    loops += " for %s in %s" % (var.ours, text)  # no-tr
            node = node.value
        if node.kind == "each":
            raise Unread(tr("each within a for"))
        return "[%s%s]" % (self.value(node, inside).at(CHOICE), loops)

    def bound(self, node, scope):
        """The scope of a let or a for in an expression. A let's names are written out where they are used."""
        table = self.__dict__.setdefault("_bound", {})
        key = (id(node), id(scope))
        if key not in table:
            table[key] = Scope(scope)
        inside = table[key]
        if node.kind == "let":
            for name, value in node.args:
                if name is None or name.startswith("$"):
                    continue
                said = self.value(value, inside)
                if len(said.text) > 400:
                    raise Unread(tr("a let that is used too often"))
                inside.vars[name] = Written(said)
        return inside

    def v_let(self, node, scope):
        return self.value(node.value, self.bound(node, scope))

    def v_checked(self, node, scope):
        return self.value(node.value, scope)

    def v_range(self, node, scope):
        return Said(self.items(node, scope, Var("")), kind=LIST)

    def items(self, node, scope, var):
        """What a loop goes over. A range goes up to its end and takes the end in."""
        if node.kind != "range":
            said = self.value(node, scope)
            if said.kind != LIST:
                if said.kind == NUMBER:
                    self.saw(var, NUMBER)
                    return "[%s]" % said
                raise Unread(tr("a loop over something that is no list"))
            items = getattr(said, "items", None)
            if items is not None:
                for one in items:
                    self.saw(var, one.kind)
            else:
                self.saw(var, self.inside_of(node, scope))
            return str(said)
        self.saw(var, NUMBER)
        start, end = self.value(node.start, scope), self.value(node.end, scope)
        step = self.value(node.step, scope) if node.step is not None else number(1)
        if step.value == 0.0:
            raise Unread(tr("a range with the step 0"))
        whole = start.value is not None and start.value.is_integer() and step.value is not None and step.value.is_integer() \
            and self.is_plain(node.start) and (node.step is None or self.is_plain(node.step))
        if node.step is None and start.value is not None and end.value is not None and end.value < start.value:
            self.note(tr("line {line}: a range that runs backwards without a step is turned round, as OpenSCAD 2021 does", line=node.line))
            start, end, whole = end, start, False
        if whole and step.value > 0:
            var.counts = start.value >= 0
            if end.value is not None and self.is_plain(node.end):
                last = str(number(float(int(end.value // 1)) + 1))
            else:
                last = "%s + 1" % ("floor(%s)" % end)
            if step.value == 1.0:
                return "range(%s)" % last if start.value == 0.0 else "range(%s, %s)" % (start, last)
            return "range(%s, %s, %s)" % (start, last, step)
        name = self.fresh_name(scope, node)
        steps = "floor((%s - %s) / %s + 0.000001) + 1" % (end.at(PLUS), start.at(TIMES), step.at(ATOM))
        return "[%s + %s * %s for %s in range(%s)]" % (start.at(PLUS), name, step.at(ATOM), name, steps)  # no-tr

    def fresh_name(self, scope, node):
        table = self.__dict__.setdefault("_steps", {})
        if id(node) not in table:
            table[id(node)] = self.fresh(scope, "n")
        return table[id(node)]

    def inside_of(self, node, scope):
        """What the items of a list of the file are."""
        seen = 0
        while node.kind == "name" and seen < 9:
            var = scope.find("vars", node.name)
            if var is None or getattr(var, "value", None) is None:
                return None if var is None or not self.quiet else None
            node, seen = var.value, seen + 1
        if node.kind == "list" and node.items:
            kind = None
            for one in node.items:
                if one.kind in ("each", "only"):
                    return None
                while one.kind in ("each_of", "let"):
                    one = one.value
                kind = _join(kind, {"list": LIST, "range": LIST, "text": TEXT}.get(one.kind, NUMBER))
            return kind
        return NUMBER if node.kind == "range" else None

    def v_index(self, node, scope):
        a, at = self.value(node.a, scope), self.value(node.at, scope)
        items = getattr(a, "items", None)
        if items is not None and at.value is not None and 0 <= at.value < len(items):
            return items[int(at.value)]
        kind = self.inside_of(node.a, scope) or NUMBER
        if a.kind == TEXT:
            kind = TEXT
        return Said("%s[%s]" % (a.at(ATOM), at), kind=kind)

    def v_choice(self, node, scope):
        yes, no = self.value(node.yes, scope), self.value(node.no, scope)
        return Said("%s if %s else %s" % (yes.at(OR), self.truth(node.test, scope, OR), no.at(CHOICE)), CHOICE,  # no-tr
                    _join(yes.kind, no.kind))

    def v_unary(self, node, scope):
        said = self.value(node.a, scope)
        if node.sign == "!":
            return Said("not %s" % said.at(NOT), NOT, TRUTH)  # no-tr
        return said if node.sign == "+" else self.negative(said)

    def negative(self, said):
        if said.kind == LIST:
            items = getattr(said, "items", None)
            if items is None:
                return self.over_list("-{0}", said)
            return self.listed([self.negative(one) for one in items])
        if said.value is not None and re.match(r"^-?[\d.e+-]+$", said.text):
            return number(-said.value)
        return Said("-%s" % said.at(POWER), MINUS, NUMBER, None if said.value is None else -said.value)

    @staticmethod
    def listed(items):
        found = Said("[%s]" % ", ".join(str(one) for one in items), kind=LIST)
        found.items = items
        return found

    def over_list(self, how, *lists):
        """[p + q for p, q in zip(a, b)]"""
        self.letters = getattr(self, "letters", 0) + 1
        names = ["p%d" % self.letters, "q%d" % self.letters][:len(lists)]
        said = how.format(*names)
        if len(lists) == 1:
            return Said("[%s for %s in %s]" % (said, names[0], lists[0].at(OR)), kind=LIST)  # no-tr
        return Said("[%s for %s in zip(%s, %s)]" % (said, ", ".join(names), lists[0], lists[1]), kind=LIST)  # no-tr

    def v_binary(self, node, scope):
        a, b, sign = self.value(node.a, scope), self.value(node.b, scope), node.sign
        if sign in ("&&", "||"):
            tight = AND if sign == "&&" else OR
            return Said("%s %s %s" % (a.at(tight), "and" if sign == "&&" else "or", b.at(tight + 1)), tight, TRUTH)
        if sign in ("==", "!=", "<", "<=", ">", ">="):
            return Said("%s %s %s" % (a.at(COMPARE + 1), sign, b.at(COMPARE + 1)), COMPARE, TRUTH)
        if MIXED in (a.kind, b.kind):
            raise Unread(tr("{sign} between a number and what may be a list", sign=sign))
        if TEXT in (a.kind, b.kind):
            raise Unread(tr("{sign} with a text", sign=sign))
        if LIST in (a.kind, b.kind):
            return self.vectors(sign, a, b)
        if sign == "%":
            if node.a.kind == "name" and getattr(scope.find("vars", node.a.name), "counts", False):
                return Said("%s %% %s" % (a.at(TIMES), b.at(TIMES + 1)), TIMES)
            return Said("%s - %s * int(%s / %s)" % (a.at(PLUS), b.at(TIMES), a.at(TIMES), b.at(TIMES + 1)), PLUS)
        if sign == "^":
            return Said("%s ** %s" % (a.at(ATOM), b.at(MINUS)), POWER)
        if sign == "*":
            return self.times(a, b)
        if sign == "/":
            return self.over(a, b)
        return Said("%s %s %s" % (a.at(PLUS), sign, b.at(PLUS if sign == "+" else TIMES)), PLUS, NUMBER,
                    None if a.value is None or b.value is None else a.value + b.value if sign == "+" else a.value - b.value)

    def vectors(self, sign, a, b):
        ia, ib = getattr(a, "items", None), getattr(b, "items", None)
        if a.kind == b.kind:
            if any(one.kind != NUMBER for one in (ia or []) + (ib or [])):
                raise Unread(tr("{sign} between lists of lists", sign=sign))
            if sign == "*":
                return Said("sum(%s)" % self.over_list("{0} * {1}", a, b))
            if sign not in "+-":
                raise Unread(tr("{sign} between two lists", sign=sign))
            if ia is not None and ib is not None:
                return self.listed([self.plus(p, sign, q) for p, q in zip(ia, ib)])
            return self.over_list("{0} %s {1}" % sign, a, b)
        if sign == "*" or sign == "/" and a.kind == LIST:
            row, by = (a, b) if a.kind == LIST else (b, a)
            items = getattr(row, "items", None)
            if any(one.kind != NUMBER for one in items or []):
                raise Unread(tr("{sign} with a list of lists", sign=sign))
            if items is not None:
                return self.listed([self.times(one, by) if sign == "*" else self.over(one, by) for one in items])
            return self.over_list("{0} %s %s" % (sign, by.at(TIMES + 1).replace("{", "{{").replace("}", "}}")), row)
        raise Unread(tr("{sign} between a number and a list", sign=sign))

    def plus(self, a, sign, b):
        return Said("%s %s %s" % (a.at(PLUS), sign, b.at(PLUS if sign == "+" else TIMES)), PLUS)

    @staticmethod
    def is_written(said):
        return said.value is not None and re.match(r"^-?[\d.e+-]+$", said.text) is not None

    def times(self, a, b):
        if self.is_written(a) and self.is_written(b):
            return number(a.value * b.value)
        if b.value == 2.0 and a.text.endswith(" / 2") and a.tight == TIMES and a.text.count("/") == 1 and "*" not in a.text:
            return Said(a.text[:-4], ATOM if re.match(r"^\w+$", a.text[:-4]) else TIMES)
        return Said("%s * %s" % (a.at(TIMES), b.at(TIMES + 1)), TIMES, NUMBER,
                    None if a.value is None or b.value is None else a.value * b.value)

    def over(self, a, b):
        if self.is_written(a) and self.is_written(b) and b.value:
            return number(a.value / b.value)
        return Said("%s / %s" % (a.at(TIMES), b.at(TIMES + 1)), TIMES, NUMBER,
                    None if a.value is None or not b.value else a.value / b.value)

    def v_ask(self, node, scope):
        """A call in an expression."""
        name = node.name
        found = scope.find("functions", name)
        if found is not None and getattr(found, "dead", False):
            raise Unread(tr("the function {name} could not be read", name=name))
        if found is not None:
            said = self.fit(node, [n for n, _s in found.node.params], scope, found.args)
            return Said("%s(%s)" % (found.ours, ", ".join(said.values())), kind=found.kind or NUMBER)
        args = [self.value(v, scope) for _n, v in node.args]
        if name in SAME and all(one.kind == NUMBER for one in args) and args:
            if name == "round":  # (theirs goes away from 0 at .5, ours to the even number)
                return Said("floor(abs(%s) + 0.5) * (1 if %s >= 0 else -1)" % (args[0], args[0].at(COMPARE + 1)), TIMES)  # no-tr
            return Said("%s(%s)" % (name, ", ".join(str(one) for one in args)))
        if name in ("min", "max") and args:
            return Said("%s(%s)" % (name, ", ".join(str(one) for one in args)))
        if name == "pow" and len(args) == 2:
            return Said("%s ** %s" % (args[0].at(ATOM), args[1].at(MINUS)), POWER)
        if name == "exp" and len(args) == 1:
            return Said("2.718281828459045 ** %s" % args[0].at(MINUS), POWER)
        if name == "sign" and len(args) == 1:
            x = args[0].at(COMPARE + 1)
            return Said("(1 if %s > 0 else -1 if %s < 0 else 0)" % (x, x))  # no-tr
        if name == "len" and len(args) == 1:
            return Said("len(%s)" % args[0])
        if name == "str":
            if any(one.kind not in (TEXT, NUMBER) for one in args):
                raise Unread(tr("str of a list"))
            return Said("(%s)" % " + ".join(str(one) if one.kind == TEXT else "str(%s)" % one for one in args)
                        if len(args) != 1 else "str(%s)" % args[0], kind=TEXT)
        if name == "concat":
            parts = [one.at(PLUS + 1) if one.kind == LIST else "[%s]" % one for one in args]
            return Said(" + ".join(parts) or "[]", PLUS if len(parts) > 1 else ATOM, LIST)
        if name == "norm" and len(args) == 1 and args[0].kind == LIST:
            return Said("sqrt(sum(%s))" % self.over_list("{0} * {0}", args[0]))
        if name in ("is_undef",) and len(args) == 1:
            return Said("%s is None" % args[0].at(COMPARE + 1), COMPARE, TRUTH)  # no-tr
        raise Unread(tr("{name}(...) is not read", name=name))


class Written(Var):
    """A name of a let in an expression: its value stands where the name was."""

    def __init__(self, said):
        super().__init__(said.text)
        self.said = said


def _uses_children(body):
    waiting = list(body)
    while waiting:
        one = waiting.pop()
        if isinstance(one, Node):
            if one.kind == "module":
                continue
            if one.kind in ("call", "name") and one.name in ("children", "$children"):
                return True
            waiting += list(one.__dict__.values())
        elif isinstance(one, (list, tuple)):
            waiting += list(one)
    return False


def _recursive(tree):
    """Names of modules that call themselves, also by way of others."""
    calls = {}

    def walk(body, owner):
        waiting = list(body)
        while waiting:
            one = waiting.pop()
            if isinstance(one, Node):
                if one.kind == "module":
                    calls.setdefault(one.name, set())
                    walk(one.body, one.name)
                    continue
                if one.kind == "call" and owner:
                    calls[owner].add(one.name)
                waiting += list(one.__dict__.values())
            elif isinstance(one, (list, tuple)):
                waiting += list(one)

    walk(tree, "")
    return _in_circles(calls)


def _in_circles(calls):
    """The names that come back to themselves: {name: the names it calls}. (Tarjan's way, each call looked at once: every
    module's calls joined to every other's took minutes for 1,500 modules in a row.)"""
    number, low, stack, on, found = {}, {}, [], set(), set()
    for start in calls:
        if start in number:
            continue
        work = [(start, iter(calls[start]))]
        number[start] = low[start] = len(number)
        stack.append(start)
        on.add(start)
        while work:
            name, rest = work[-1]
            for other in rest:
                if other not in calls:
                    continue
                if other not in number:
                    number[other] = low[other] = len(number)
                    stack.append(other)
                    on.add(other)
                    work.append((other, iter(calls[other])))
                    break
                if other in on:
                    low[name] = min(low[name], number[other])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[name])
                if low[name] == number[name]:
                    group = []
                    while not group or group[-1] != name:
                        group.append(stack.pop())
                    on.difference_update(group)
                    if len(group) > 1 or name in calls[name]:
                        found.update(group)
    return found


def translate(text, name=""):
    """A Translation of an OpenSCAD file's text. Raises ScadError when nothing of it can be read."""
    if len(text) > LONGEST:
        raise ScadError(trn(
            "the file is too long ({n} character, at most {most}).",
            "the file is too long ({n} characters, at most {most}).",
            len(text), most=LONGEST,
        ))
    missing = []
    _UNTIL[0] = time.monotonic() + SECONDS
    try:
        tree = Reader(text.replace("\ufeff", ""), missing).file()
        writer = Program(tree, missing)
        program = writer.run()
        top = ["# From the OpenSCAD file %s." % (" ".join(name.split())[:80] or "that was imported")]  # no-tr
        if missing:
            top.append("# %d thing%s of it could not be read: look for \"not read\"." % (
                len(missing), "" if len(missing) == 1 else "s"))  # no-tr
        program = "\n".join(top) + "\n" + re.sub(r"\n{3,}", "\n\n", program)
        code_lang.parse(program)
    except RecursionError:
        raise ScadError(tr("the file is nested too deep."))
    except code_lang.CodeError as exc:
        raise ScadError(tr("the file could not be turned into a program ({error}).", error=str(exc)))
    return Translation(program, sorted(set(missing)), writer.notes)


class Program(Writer):
    def __init__(self, tree, missing):
        super().__init__(tree, missing)
        self.again = _recursive(tree)

    def declare(self, body, scope):
        _look()
        if scope.parent is None:
            self.top = scope
        super().declare(body, scope)
        self.recursive = {one.ours for one in self.all_modules() if one.node.name in self.again and hasattr(one, "inside")}

    def v_name(self, node, scope):
        var = scope.find("vars", node.name)
        if isinstance(var, Written):
            return var.said
        return super().v_name(node, scope)

    def all_modules(self):
        found, waiting = [], [self.top] + list(self.__dict__.get("_scopes", {}).values())
        while waiting:
            for module in waiting.pop().modules.values():
                if hasattr(module, "inside"):
                    found.append(module)
                    waiting.append(module.inside)
        return found
