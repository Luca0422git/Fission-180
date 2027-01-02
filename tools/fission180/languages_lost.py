# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a translation gets lost on its way to the window (languages.py lost).

tr("Radius") is English that carries its translation along (fission180/i18n.py). "%s: %s" % (tr("Radius"), 5),
f"{tr('Radius')}", ", ".join([tr("Radius")]), .format(), a slice and .split() make a plain str of it: the person
sees English. tfmt("{name}: {value}", ...) and tjoin(", ", ...) keep it.

This follows the texts through a file's names, lists, tables, functions and `self.` fields, and from one file to the
next by what it imports. It does not follow what a function is given, nor the order in which a name gets its values.

One file is read at a time (all of them at once would take gigabytes); what depends on another file is kept as a small
note and decided at the end, when every file has said what its names hold. What a name holds:

    None                          nothing of ours
    TEXT                          a marked text
    ("seq", held)                 a list, set or generator of it
    ("tup", (held, ...))          one after the other
    ("map", held, held, by)       a dictionary's keys, its values, and ((key, held), ...) when all keys are written there
    ("fn", held)                  a function, and what it gives back
    ("or", (held, ...))           one of these
    ("ref", module, name)         what another file's name holds
    ("op", what, held, more)      a step that waits for a "ref"
    ("unless", held, held)        the second one, if the first is no text
"""

import ast
import os

import languages

TEXT = "T"
KEEPS_ENGLISH = "stays-english"  # the comment for a line where the English is what is wanted
_MAKES = {"tr", "trn", "tfmt", "tjoin", "known_text", "pair"}
_ENGLISH_IS_RIGHT = {"english", "shown", "isinstance", "len", "bool", "hash", "id", "repr", "type"}
_KEPT_METHODS = set("replace strip lstrip rstrip upper lower capitalize title expandtabs".split())
_LOSING_METHODS = set(
    "split rsplit splitlines partition rpartition center ljust rjust zfill removeprefix removesuffix swapcase "
    "translate format format_map".split()
)
_SAME_THINGS = {"list", "tuple", "sorted", "reversed", "set", "frozenset", "iter"}
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


# -- what a name holds -----------------------------------------------------------------------------
def either(values):
    found = []
    for value in values:
        for one in value[1] if type(value) is tuple and value[0] == "or" else (value,):
            if one is not None and one not in found:
                found.append(one)
    return None if not found else found[0] if len(found) == 1 else ("or", tuple(found[:8]))


def step(what, held, more=None):
    """What comes out of `held` by a step: "iter", "at" (more: the number, if it is written there), "items",
    "values", "call"."""
    if held is None or held == TEXT:
        return None
    kind = held[0]
    if kind == "or":
        return either([step(what, one, more) for one in held[1]])
    if kind in ("ref", "op", "unless"):
        return ("op", what, held, more)
    if what == "call":
        return held[1] if kind == "fn" else None
    if what == "items":
        return ("seq", ("tup", (held[1], held[2]))) if kind == "map" else None
    if what == "values":
        return ("seq", held[2]) if kind == "map" else None
    if kind == "seq":
        return held[1]
    if kind == "map":
        if what == "iter":
            return held[1]
        return dict(held[3]).get(more) if held[3] is not None and isinstance(more, (str, int)) else held[2]
    if kind == "tup":
        if what == "at" and isinstance(more, int):
            return held[1][more] if -len(held[1]) <= more < len(held[1]) else None
        return either(held[1])
    return None


def settle(held, exports, seen=()):
    """`held` with every "ref" looked up in the other files."""
    if held is None or held == TEXT:
        return held
    kind = held[0]
    if kind == "ref":
        if held in seen or len(seen) > 12:
            return None
        return settle(exports.get(held[1], {}).get(held[2]), exports, seen + (held,))
    if kind == "op":
        return settle(step(held[1], settle(held[2], exports, seen), held[3]), exports, seen)
    if kind == "unless":
        return None if is_text(settle(held[1], exports, seen)) else settle(held[2], exports, seen)
    if kind == "or":
        return either([settle(one, exports, seen) for one in held[1]])
    if kind == "tup":
        return ("tup", tuple(settle(one, exports, seen) for one in held[1]))
    if kind == "map":
        by = held[3] and tuple((key, settle(one, exports, seen)) for key, one in held[3])
        return ("map", settle(held[1], exports, seen), settle(held[2], exports, seen), by)
    return (kind, settle(held[1], exports, seen))


def is_text(held):
    return held == TEXT or type(held) is tuple and held[0] == "or" and TEXT in held[1]


def may_be_text(held):
    """A text, or what only another file can tell."""
    return is_text(held) or type(held) is tuple and (
        held[0] in ("ref", "op", "unless") or held[0] == "or" and any(may_be_text(one) for one in held[1])
    )


# -- one file --------------------------------------------------------------------------------------
def module_name(path):
    inside = os.path.relpath(path, languages.MODULE).replace(os.sep, "/")
    name = inside[:-3].replace("/", ".")
    return name[: -len(".__init__")] if name.endswith(".__init__") else name


class File:
    def __init__(self, source, modules):
        self.source, self.above = source, source.above
        self.name = module_name(source.path)
        self.package = self.name if source.path.endswith("__init__.py") else self.name.rpartition(".")[0]
        self.modules = modules  # the names of all files of the program
        self.imported = {}  # name: ("module", its name) or a "ref"
        self.given = {}  # (scope, name): [(the expression, the steps from it to the name)]
        self.fields = {}  # (class, name): the same for `self.name`
        self.functions = {}  # (scope or class, name): the function
        self.arguments = set()  # (scope, name)
        self.returns = {}  # function: [(expression, yielded)]
        self.known, self.busy = {}, set()
        for node in source.nodes:
            self._note(node)

    def scope(self, node):
        node = self.above.get(node)
        while node is not None and not isinstance(node, _FUNCTIONS + (ast.ClassDef, ast.Lambda)):
            node = self.above.get(node)
        return node

    def _class(self, node):
        while node is not None and not isinstance(node, ast.ClassDef):
            node = self.above.get(node)
        return node

    def _note(self, node):
        kind = type(node)
        if kind is ast.ImportFrom:
            self._imports(node)
        elif kind is ast.Import:
            for a in node.names:
                if a.name in self.modules and a.asname:
                    self.imported[a.asname] = ("module", a.name)
        elif kind is ast.Assign:
            for target in node.targets:
                self._give(target, node.value, ())
        elif kind in (ast.AnnAssign, ast.NamedExpr) and node.value is not None:
            self._give(node.target, node.value, ())
        elif kind is ast.AugAssign:
            self._give(node.target, node.value, ())
        elif kind in (ast.For, ast.AsyncFor, ast.comprehension):
            self._give(node.target, node.iter, (("iter", None),))
        elif kind in _FUNCTIONS:
            self.functions[(self.scope(node), node.name)] = node
            self._arguments(node)
        elif kind is ast.Lambda:
            self._arguments(node)
        elif kind in (ast.Return, ast.Yield, ast.YieldFrom) and node.value is not None:
            self.returns.setdefault(self.scope(node), []).append((node.value, kind))
        elif kind is ast.Call and type(node.func) is ast.Attribute and node.args:
            # (rows.append(x), rows.extend(xs), table.setdefault(key, x))
            name = node.func.attr
            if name in ("append", "add", "insert", "appendleft"):
                self._give(node.func.value, node.args[-1], (("put", None),))
            elif name == "extend":
                self._give(node.func.value, node.args[0], ())

    def _arguments(self, node):
        a = node.args
        for one in a.posonlyargs + a.args + a.kwonlyargs + [x for x in (a.vararg, a.kwarg) if x]:
            self.arguments.add((node, one.arg))

    def _imports(self, node):
        base = node.module or ""
        if node.level:
            parts = self.package.split(".")
            parts = parts[: len(parts) - node.level + 1]
            base = ".".join(parts + ([base] if base else []))
        for a in node.names:
            whole = "%s.%s" % (base, a.name)
            if whole in self.modules:
                self.imported[a.asname or a.name] = ("module", whole)
            elif base in self.modules:
                self.imported[a.asname or a.name] = ("ref", base, a.name)

    def _give(self, target, value, steps):
        kind = type(target)
        if kind is ast.Name:
            self.given.setdefault((self.scope(target), target.id), []).append((value, steps))
        elif kind is ast.Attribute:
            if type(target.value) is ast.Name and target.value.id in ("self", "cls"):
                self.fields.setdefault((self._class(target), target.attr), []).append((value, steps))
        elif kind is ast.Subscript:
            at = target.slice.value if type(target.slice) is ast.Constant else None
            self._give(target.value, value, steps + (("put in", at),))
        elif kind in (ast.Tuple, ast.List):
            if any(type(t) is ast.Starred for t in target.elts):
                return
            for i, one in enumerate(target.elts):
                self._give(one, value, steps + (("at", i),))

    # -- looking up
    def _all(self, rows):
        out = []
        for value, steps in rows:
            held = self.held(value)
            for what, more in steps:
                if what == "put":
                    held = held and ("seq", held)
                elif what == "put in":
                    held = held and ("map", None, held, ((more, held),) if more is not None else None)
                else:
                    held = step(what, held, more)
            out.append(held)
        return either(out)

    def _once(self, key, work):
        if key in self.known:
            return self.known[key]
        if key in self.busy:
            return None
        self.busy.add(key)
        try:
            self.known[key] = held = work()
        finally:
            self.busy.discard(key)
        return held

    def named(self, scope, name):
        """What a name holds, seen from `scope`."""
        first = True
        while True:
            if not isinstance(scope, ast.ClassDef) or first:
                if (scope, name) in self.given:
                    return self._once((scope, name), lambda: self._all(self.given[(scope, name)]))
                if (scope, name) in self.arguments:
                    return None
                if (scope, name) in self.functions:
                    return self.function(self.functions[(scope, name)])
            if scope is None:
                break
            scope, first = self.scope(scope), False
        held = self.imported.get(name)
        return held if held and held[0] == "ref" else None

    def function(self, node):
        def work():
            if any(not (type(d) is ast.Name and d.id in ("staticmethod", "classmethod")) for d in node.decorator_list):
                if not any(type(d) is ast.Name and d.id == "property" for d in node.decorator_list):
                    return None
            out = []
            for value, kind in self.returns.get(node, ()):
                held = self.held(value)
                out.append(held if kind is not ast.Yield else held and ("seq", held))
            held = either(out)
            return held and ("fn", held)

        return self._once(node, work)

    def of_self(self, node, name):
        cls = self._class(node)
        if (cls, name) in self.fields:
            return self._once((cls, "self." + name), lambda: self._all(self.fields[(cls, name)]))
        if (cls, name) in self.functions:
            made = self.functions[(cls, name)]
            held = self.function(made)
            if any(type(d) is ast.Name and d.id == "property" for d in made.decorator_list):
                return step("call", held)
            return held
        if (cls, name) in self.given:
            return self._once((cls, name), lambda: self._all(self.given[(cls, name)]))
        return None

    def held(self, node):
        kind = type(node)
        if kind is ast.Constant:
            return None
        if kind is ast.Name:
            return self.named(self.scope(node), node.id)
        if kind is ast.Call:
            return self._called(node)
        if kind is ast.Attribute:
            if type(node.value) is ast.Name:
                if node.value.id in ("self", "cls"):
                    return self.of_self(node, node.attr)
                module = self.imported.get(node.value.id)
                if module and module[0] == "module":
                    return ("ref", module[1], node.attr)
            return None
        if kind is ast.BinOp:
            left, right = self.held(node.left), self.held(node.right)
            if type(node.op) is ast.Add:
                return either([left, right])
            if type(node.op) is ast.Mod:
                return left if may_be_text(left) else right if type(node.right) is not ast.Tuple else None
            return None
        if kind is ast.IfExp:
            return either([self.held(node.body), self.held(node.orelse)])
        if kind is ast.BoolOp:
            return either([self.held(v) for v in node.values])
        if kind is ast.NamedExpr or kind is ast.Starred or kind is ast.Await:
            return self.held(node.value)
        if kind is ast.Tuple:
            return self._some("tup", [self.held(e) for e in node.elts])
        if kind in (ast.List, ast.Set):
            held = either([step("iter", self.held(e)) if type(e) is ast.Starred else self.held(e) for e in node.elts])
            return held and ("seq", held)
        if kind is ast.Dict:
            keys = either([self.held(k) for k in node.keys if k is not None])
            values = either([self.held(v) for k, v in zip(node.keys, node.values) if k is not None])
            by = None
            if all(type(k) is ast.Constant for k in node.keys):
                by = tuple((k.value, self.held(v)) for k, v in zip(node.keys, node.values))
            return ("map", keys, values, by) if keys or values else None
        if kind in (ast.ListComp, ast.SetComp, ast.GeneratorExp):
            held = self.held(node.elt)
            return held and ("seq", held)
        if kind is ast.DictComp:
            keys, values = self.held(node.key), self.held(node.value)
            return ("map", keys, values, None) if keys or values else None
        if kind is ast.Subscript:
            if type(node.slice) is ast.Slice:
                held = self.held(node.value)
                return held if held != TEXT or _cut_that_keeps(node.slice) else None
            at = node.slice
            if type(at) is ast.UnaryOp and type(at.op) is ast.USub and type(at.operand) is ast.Constant:
                return step("at", self.held(node.value), -at.operand.value)
            return step("at", self.held(node.value), at.value if type(at) is ast.Constant else None)
        if kind is ast.Lambda:
            held = self.held(node.body)
            return held and ("fn", held)
        return None

    @staticmethod
    def _some(kind, parts):
        return (kind, tuple(parts)) if any(p is not None for p in parts) else None

    def _called(self, node):
        func, args = node.func, node.args
        name = languages._called(node)
        if name in _MAKES and languages.is_ours(node):
            return TEXT
        if name in ("english", "shown"):
            return None
        if type(func) is ast.Name:
            if name == "str" and args:
                return self.held(args[0])
            if name in _SAME_THINGS and args:
                held = step("iter", self.held(args[0]))
                return held and ("seq", held)
            if name == "enumerate" and args:
                return self._some("seq", [self._some("tup", [None, step("iter", self.held(args[0]))])])
            if name == "zip":
                return self._some("seq", [self._some("tup", [step("iter", self.held(a)) for a in args])])
            if name in ("next", "max", "min") and args:
                return step("iter", self.held(args[0]))
            return step("call", self.named(self.scope(node), name))
        if type(func) is not ast.Attribute:
            return None
        if type(func.value) is ast.Name:
            held = self.held(func)
            if held is not None:
                return step("call", held)
            if func.value.id in self.imported:
                return None
        if name in _KEPT_METHODS:
            held = self.held(func.value)
            return held if may_be_text(held) else None
        if name in ("split", "rsplit", "splitlines", "partition", "rpartition") and name not in LOSING:
            held = self.held(func.value)
            return ("seq", held) if may_be_text(held) else None
        if name in ("get", "pop", "setdefault"):
            rest = [self.held(a) for a in args[1:2]] if name != "pop" else []
            return either([step("at", self.held(func.value), args[0].value if args and type(args[0]) is ast.Constant else None)] + rest)
        if name in ("items", "values", "copy", "keys"):
            held = self.held(func.value)
            if name == "copy":
                return held
            if name == "keys":
                held = step("iter", held)
                return held and ("seq", held)
            return step(name, held)
        return None

    # -- what is lost
    def _wanted_english(self, node):
        """A log line, a comparison, a design's name, a place of a person who knows."""
        source = self.source
        if source.silenced(node) or any(
            KEEPS_ENGLISH in source.lines[i - 1] for i in range(node.lineno, node.end_lineno + 1)
        ):
            return True
        child, above = node, self.above.get(node)
        while above is not None and not isinstance(above, (ast.stmt, ast.Lambda)):
            if isinstance(above, ast.Call) and child is not above.func:
                if languages.is_silent(above, child) or languages._called(above) in _ENGLISH_IS_RIGHT:
                    return True
                if type(above.func) is ast.Attribute and above.func.attr in ("append", "add") and child in above.args:
                    pass
            elif isinstance(above, ast.Compare):
                return True
            elif isinstance(above, ast.Subscript) and child is above.slice:
                return True
            elif isinstance(above, ast.Dict) and child in above.keys:
                return True
            child, above = above, self.above.get(above)
        if isinstance(above, (ast.Assign, ast.AnnAssign)):
            targets = above.targets if isinstance(above, ast.Assign) else [above.target]
            return any(isinstance(t, ast.Attribute) and t.attr in ("Label", "Name", "__doc__") for t in targets)
        if isinstance(above, (ast.If, ast.While, ast.Assert)):
            return True
        return False

    def lost(self):
        """[(line, what is wrong, the code, what is held: a text, or what another file has to tell)]"""
        out = []

        def look(node, held, what):
            if may_be_text(held) and not self._wanted_english(node):
                out.append((node.lineno, what, " ".join(ast.unparse(node).split())[:140], held))

        for node in self.source.mixes:
            kind = type(node)
            if kind is ast.JoinedStr:
                held = either([self.held(v.value) for v in node.values if type(v) is ast.FormattedValue])
                look(node, held, 'f"..." loses the translation: tfmt("{a}: {b}", a=..., b=...)')
            elif kind is ast.BinOp and type(node.op) is ast.Mod:
                values = node.right.elts if type(node.right) is ast.Tuple else ()
                if type(node.right) is ast.Dict:
                    values = node.right.values
                pattern, held = self.held(node.left), either([self.held(v) for v in values])
                if held and not is_text(pattern):
                    held = ("unless", pattern, held) if pattern else held
                    look(node, held, '% (a, b) loses the translation: tfmt("{a}: {b}", a=..., b=...)')
            elif kind is ast.Subscript and type(node.slice) is ast.Slice and not _cut_that_keeps(node.slice):
                look(node, self.held(node.value), "a slice of a text is English")
        for node in self.source.calls:
            func, name = node.func, languages._called(node)
            if type(func) is not ast.Attribute:
                continue
            if name == "join" and node.args and not languages.is_path_join(node):
                between = self.held(func.value)
                if not is_text(between) or "join" in LOSING:
                    look(node, either([step("iter", self.held(node.args[0])), between]), '"...".join() loses the translation: tjoin(", ", texts)')
            elif name == "format" and type(func.value) is ast.Constant:
                values = list(node.args) + [k.value for k in node.keywords]
                look(node, either([self.held(v) for v in values]), '.format() loses the translation: tfmt("{a}: {b}", a=..., b=...)')
            elif name in LOSING and name != "join":
                look(node, self.held(func.value), ".%s() of a text is English" % name)
            elif type(func.value) is ast.Name and (func.value.id, name) in (
                ("textwrap", "fill"),
                ("textwrap", "wrap"),
                ("textwrap", "shorten"),
                ("re", "sub"),
                ("re", "split"),
            ):
                at = 2 if name == "sub" else 1 if name == "split" else 0
                look(node, self.held(node.args[at]) if len(node.args) > at else None, "%s.%s() gives English back" % (func.value.id, name))
        return sorted(out, key=lambda row: row[:3])

    def exports(self):
        """{name: what it holds} of the names other files can import."""
        names = {name for scope, name in list(self.given) + list(self.functions) if scope is None}
        found = {name: self.named(None, name) for name in names}
        return {name: held for name, held in found.items() if held is not None}


def _losing():
    """The ways of str that fission180/i18n.py's Text has not learned to keep the translation in."""
    return {name for name in _LOSING_METHODS | {"join", "__getitem__"} if name not in vars(languages.text_class())}


LOSING = _losing()


def _cut_that_keeps(cut):
    """A slice that Text.__getitem__ (i18n.py) keeps the translation in, once it has one: the first letter, all but the
    first or the last one, the beginning of a long text."""
    if "__getitem__" in LOSING or cut.step is not None:
        return False
    try:
        first, last = (ast.literal_eval(one) if one is not None else None for one in (cut.lower, cut.upper))
    except ValueError:
        return False
    first = first or 0
    return first == 0 and (last in (None, 1, -1) or last >= 20) or first == 1 and last in (None, -1)


def read(source, modules):
    """(name, exports, rows) of one file: what decide() needs of it."""
    one = File(source, modules)
    return one.name, one.exports(), one.lost()


def decide(files):
    """{path: [(line, what, code)]} from {path: read()'s answer}."""
    exports = {name: said for name, said, _rows in files.values()}
    out = {}
    for path, (_name, _said, rows) in files.items():
        sure = [(line, what, code) for line, what, code, held in rows if is_text(settle(held, exports))]
        if sure:
            out[path] = sure
    return out
