#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's texts and their languages (docs/fission180/languages.md).

    languages.py check [FILES]     texts for people that nobody marked with tr(), and marks that cannot work
    languages.py lost [FILES]      texts whose translation is lost on the way to the window ("%s: %s" % (tr("A"), b), ...)
    languages.py maybe FILES       single words that may be texts too (a look by a person or an AI)
    languages.py mark FILES        put tr() / trn() round the clear ones, in the files
    languages.py update [CODES]    bring languages/<code>/*.po up to date with the program (new texts, gone ones)
    languages.py lint [CODES]      mistakes in the translations: a place lost, a glossary word not used, ...
    languages.py stats             how much of each language is there

A text for people: tr("..."), trn("one", "many", n), see fission180/i18n.py. A sentence that no person ever sees
(a program's source, a file format's words) says so: `# no-tr` at the end of its line, or `# no-tr: begin` and
`# no-tr: end` on lines of their own round a block. Where `lost` is wrong because English is what is wanted there:
`# stays-english` at the end of the line. "fine_names" in languages.json: texts whose {value} is clear as it is (or whose {} a person types).
The unit test test_languages.py holds the whole program to `check` and `lost`, and the translations to `lint`."""

import ast
import concurrent.futures
import gc
import io
import json
import keyword
import os
import re
import sys
import tokenize

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MODULE = os.path.join(REPO, "src", "Mod", "Fission180")
RULES = os.path.join(REPO, "tools", "fission180", "languages.json")

# calls whose arguments nobody but a log, a machine or a programmer reads
SILENT_CALLS = set(
    "log warn _log _warn PrintMessage PrintWarning PrintError PrintLog PrintCritical print debug addProperty compile match "
    "search fullmatch sub findall finditer split rsplit startswith endswith setStyleSheet setObjectName setProperty property "
    "getattr hasattr setattr delattr ParamGet GetString SetString GetBool SetBool GetInt SetInt GetFloat SetFloat "
    "getPropertyByName setExpression setEditorMode isDerivedFrom import_module __import__ encode decode "
    "findChild findChildren runCommand activateWorkbench addObject getObject strptime strftime QByteArray "
    "namedtuple TypeVar set_style register find index count removeprefix removesuffix QColor QFont environ "
    "getStyle _style check_output Popen run_command makedirs open join".split()
)
# (of these only the method is meant: " ".count("x"), not a function of ours with that name)
_METHODS = set("count index find search match split sub register set_style".split())
# calls whose single words are texts too
SHOWN_CALLS = set(
    "setText setToolTip setStatusTip setWhatsThis setWindowTitle setTitle setPlaceholderText setLabelText setLabel "
    "addItem addItems insertItem insertItems addRow insertRow addTab insertTab setTabText addAction addMenu addSection "
    "addButton setHeaderLabels setHeaderLabel setHorizontalHeaderLabels setVerticalHeaderLabels setInformativeText "
    "setSpecialValueText setAccessibleName showMessage showText "
    "QLabel QPushButton QToolButton QCheckBox QRadioButton QGroupBox QAction QMenu QDockWidget QCommandLinkButton "
    "QTreeWidgetItem QListWidgetItem QTableWidgetItem critical information question warning getText getItem getInt "
    "getOpenFileName getOpenFileNames getSaveFileName getExistingDirectory item sub tr drawText".split()
)
SHOWN_WORDS = set("label title tooltip tip hint note caption placeholder message heading MenuText ToolTip StatusTip".split())
_SHOWN_NAME = re.compile(r"(?i:(^|_)(title|label|tooltip|tip|hint|caption|heading|placeholder)$)")
MARKS = {"tr", "trn", "known_text"}
PATTERNS = {"tfmt"}

_WORD = re.compile(r"[A-Za-z][a-z']+")
_CODE = re.compile(
    r"^\s*(#|//|/\*|<\?|<!|import |from \w+ import|def |float |vec[234] |uniform |varying |attribute |precision |SELECT |"
    r"Part::|App::|Sketcher::|PartDesign::|TechDraw::|[\w.-]+/[\w./-]+$|--?\w)|[{};]\s*\n|\bvoid main\b|^\s*\w[\w:\[\]. ]* = [\"(\[<]|^\s*[\w-]+\s*:\s*[^ ]+;"
)
_COUNTED = re.compile(r"\x01 ([A-Za-z][a-z]+)|\b([A-Za-z][a-z]+):? \x01")
_SPEC = re.compile(r"%([#0\- +]*)(\*|\d+)?(?:\.(\*|\d+))?([diouxXeEfFgGcrsa%])")

# units and names that are the same in every language
_UNITS = set(
    "mm cm in ft mil deg rad kg lb oz mg min sec rpm Hz kHz MHz GHz MPa GPa kPa Pa kN Nm mN kW mW mV kV mA uF nF pF uH nH "
    "dB px pt dpi MB GB KB kB TB ms us ns fps am pm nbsp amp lt gt quot br ohm Ohm AWG CFM degC degF um NPT LED USB "
    "STEP IGES STL OBJ DXF DWG PDF SVG PNG JPEG KiCad EAGLE OpenSCAD CalculiX Gmsh Netgen Qt OCC OpenCASCADE OneDrive Dropbox "
    "Fission Fusion FreeCAD".split()
)


def rules():
    with open(RULES, encoding="utf-8") as stream:
        return json.load(stream)


def program_files():
    """Every file of the program with texts for people (languages.json names the folders and files without)."""
    skip = tuple(rules()["not_for_people"])
    found = []
    for folder in ("fission180",):
        for base, _dirs, names in os.walk(os.path.join(MODULE, folder)):
            for name in names:
                path = os.path.join(base, name)
                inside = os.path.relpath(path, MODULE).replace(os.sep, "/")
                if name.endswith(".py") and not inside.startswith(skip):
                    found.append(path)
    found += [os.path.join(MODULE, "InitGui.py")]
    return sorted(found)


def is_sentence(text):
    """Two words of a language, not a program's source."""
    plain = _SPEC.sub("X", text)
    if _CODE.search(plain) or len(plain) > 4000:
        return False
    bare = re.sub(r"<[^<>]*>|&[a-z]+;", " ", plain)
    words = [w for w in _WORD.findall(bare) if w not in _UNITS]
    # ("%d faces", "Radius: %s")
    if any((a or b) not in _UNITS for a, b in _COUNTED.findall(_SPEC.sub("\x01", text))):
        words += ["one more"]
    if len(words) < 2 or " " not in bare.strip():
        return False
    # (letters, spaces and ordinary punctuation make up a sentence; symbols make up something else)
    odd = sum(1 for c in bare if c in "{}[]=<>|\\^~`_$@*;")
    return odd * 6 <= len(bare)


def is_word(text):
    bare = re.sub(r"<[^<>]*>|&(?=\w)|[:.…?!]+$", "", _SPEC.sub("", text)).strip()
    if re.fullmatch(r"((Ctrl|Alt|Shift|Meta)\+)+\S+|(?=.*\d)[A-Z0-9+./-]+", bare):  # (a key, a part number)
        return False
    return any(w not in _UNITS for w in re.findall(r"[A-Za-z]{2,}", bare)) and not re.search(r"[_/\\]|::|^[a-z]+$|\.\w{2,4}$|^[a-z]+[A-Z]", bare)


_NOTHING_BELOW = (ast.expr_context, ast.operator, ast.cmpop, ast.boolop, ast.unaryop)


class Source:
    """One file, its strings, and what is said about them."""

    def __init__(self, path, text=None):
        self.path = path
        if text is None:
            with open(path, encoding="utf-8", newline="") as stream:
                text = stream.read()
        self.text = text
        self.lines = self.text.split("\n")
        self.starts, at = [], 0
        for line in self.lines:
            self.starts.append(at)
            at += len(line) + 1
        self.tree = ast.parse(self.text)
        self.above = above = {}
        self.calls, self._strings, self.mixes = [], [], []
        # (ast.walk's order; written out because it goes over millions of nodes)
        nodes = [self.tree]
        for node in nodes:
            kind = type(node)
            if kind is ast.Constant:
                if type(node.value) is str:
                    self._strings.append(node)
                continue
            if kind is ast.Name:
                continue
            if kind is ast.Call:
                self.calls.append(node)
            elif kind is ast.JoinedStr:
                self._strings.append(node)
                self.mixes.append(node)
            elif kind is ast.BinOp or kind is ast.Subscript:
                self.mixes.append(node)
            for field in kind._fields:
                value = getattr(node, field, None)
                if type(value) is list:
                    for child in value:
                        if isinstance(child, ast.AST):
                            above[child] = node
                            nodes.append(child)
                elif isinstance(value, ast.AST) and not isinstance(value, _NOTHING_BELOW):
                    above[value] = node
                    nodes.append(value)
        self.nodes = nodes
        self.off = self._off_lines()

    def _off_lines(self):
        off, inside = set(), False
        for i, line in enumerate(self.lines, 1):
            if "no-tr" not in line:
                if inside:
                    off.add(i)
                continue
            if re.search(r"# no-tr: begin", line):
                inside = True
            elif re.search(r"# no-tr: end", line):
                inside = False
            elif re.search(r"# no-tr\b", line):
                off.add(i)
        return off

    def at(self, line, column):
        text = self.lines[line - 1]
        if not text.isascii():
            column = len(text.encode("utf-8")[:column].decode("utf-8"))
        return self.starts[line - 1] + column

    def span(self, node):
        return self.at(node.lineno, node.col_offset), self.at(node.end_lineno, node.end_col_offset)

    def silenced(self, node):
        return any(line in self.off for line in range(node.lineno, node.end_lineno + 1))

    def strings(self):
        """(node, its text) of every string that is not a docstring or a part of an f-string."""
        for node in self._strings:
            if isinstance(node, ast.JoinedStr):
                yield node, "".join(v.value if isinstance(v, ast.Constant) else "%s" for v in node.values)
            elif not isinstance(self.above.get(node), (ast.JoinedStr, ast.Expr)):
                yield node, node.value

    def silent_there(self, node):
        return self.role(node) in ("silent", "key")

    def role(self, node):
        """How a string is used: "marked", "silent", "key", "word" (in a place that shows words), or ""."""
        child, above = node, self.above.get(node)
        shown = False
        first = True
        while above is not None and not isinstance(above, (ast.stmt, ast.Lambda)):
            if isinstance(above, ast.Call) and child is not above.func:
                name = _called(above)
                if name in MARKS | PATTERNS:
                    # (a value for a {place}, tr("{what} is gone", what="the body"), needs a mark of its own)
                    if not (isinstance(child, ast.keyword) and child.arg != "about") or name == "known_text":
                        return "marked"
                    shown = True
                if is_silent(above, child):
                    return "silent"
                if name in SHOWN_CALLS:
                    shown = True
                elif not shown and not first:
                    pass
            elif isinstance(above, ast.keyword) and above.arg in SHOWN_WORDS:
                shown = True
            elif isinstance(above, ast.Dict):
                if child in above.keys:
                    return "key"
                key = above.keys[above.values.index(child)] if child in above.values else None
                if isinstance(key, ast.Constant) and key.value in SHOWN_WORDS:
                    shown = True
            elif isinstance(above, (ast.Compare, ast.Subscript)):
                if first or isinstance(child, (ast.Tuple, ast.List, ast.Set)):
                    return "key"
            first = False
            child, above = above, self.above.get(above)
        if isinstance(above, (ast.Assign, ast.AnnAssign)):
            targets = above.targets if isinstance(above, ast.Assign) else [above.target]
            for target in targets:
                name = getattr(target, "attr", getattr(target, "id", ""))
                if isinstance(target, ast.Attribute) and name in ("Label", "Name", "__doc__"):
                    return "silent"
                if _SHOWN_NAME.search(name):  # (title = "Subdivide")
                    shown = True
        return "word" if shown else ""


def _called(call):
    func = call.func
    return func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""


def is_silent(call, child):
    """Nobody but a log, a machine or a programmer reads this argument of the call."""
    name, method = _called(call), isinstance(call.func, ast.Attribute)
    if name == "join":
        return is_path_join(call)
    if name == "getattr":  # (its third argument is what a person sees when there is no such thing)
        return child not in call.args[2:]
    return name in SILENT_CALLS and (method or name not in _METHODS)


def is_path_join(call):
    folder = call.func.value if isinstance(call.func, ast.Attribute) else None
    return "path" in (getattr(folder, "attr", ""), getattr(folder, "id", ""))


def is_ours(call):
    """tr(...) or i18n.tr(...), not some other object's method with that name."""
    func = call.func
    return isinstance(func, ast.Name) or (isinstance(func.value, ast.Name) and func.value.id == "i18n")


def text_class():
    if MODULE not in sys.path:
        sys.path.insert(0, MODULE)
    from fission180 import i18n

    return i18n.Text


def findings(source):
    """[(line, what, text)] of the strings that should be marked, and of marks that cannot work."""
    out = []
    for node, text in source.strings():
        if source.silenced(node):
            continue
        role = source.role(node)
        if role in ("marked", "silent", "key"):
            continue
        if is_sentence(text) or role == "word" and is_word(text):
            out.append((node.lineno, NOT_MARKED, text))
        else:
            wrong = _piece(source, node, text)
            if wrong:
                out.append((node.lineno, wrong, text))
    fine = set(rules().get("fine_names", ()))
    for node in source.calls:
        name = _called(node)
        if name not in MARKS | PATTERNS | {"tjoin"} or source.silenced(node) or not is_ours(node):
            continue
        if name == "known_text":
            continue
        if name in ("tfmt", "tjoin"):
            first = node.args[0] if node.args else None
            if isinstance(first, ast.Constant) and isinstance(first.value, str) and _has_words(first.value):
                out.append((node.lineno, "%s() with words in it: a translator never sees them, use tr()" % name, first.value))
            continue
        wanted = 1 if name == "tr" else 2
        given = node.args[:wanted]
        if len(given) < wanted or not all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in given):
            out.append((node.lineno, "%s() needs the text itself, not a variable" % name, ast.unparse(node)[:90]))
            continue
        out += [(node.lineno, wrong, given[0].value) for wrong in _wrong_mark(source, node, name, given, fine)]
    return sorted(out)


NOT_MARKED = "not marked"
_UNCLEAR = re.compile(r"(value|words|list|args?|[a-z])\d*|\d+")
_NOT_MANY = set("as is has was its his does goes comes needs stands lies makes gets holds".split())
_CLEAR_LETTERS = set("nxyzwhdr")


def _has_words(pattern):
    """A pattern for tfmt() or tjoin() that says something in English."""
    bare = re.sub(r"<[^<>]*>|&\w+;|\{\w*\}|%[a-z]|https?://\S+|\*\.\w+", " ", pattern)
    return any(w not in _UNITS for w in re.findall(r"[A-Za-z]{2,}", bare))


def _piece(source, node, text):
    """What is wrong with a small string that is a piece of a sentence, or ""."""
    above = source.above.get(node)
    if isinstance(above, ast.Attribute) and above.attr == "join" and re.search(r"[A-Za-z]{2,}", text):
        if not text.startswith((",", ";")) or re.search(r"\b(and|or)\b", text):
            call = source.above.get(above)
            if isinstance(call, ast.Call) and not source.silent_there(call) and not _CODE.search(text) and " " in text:
                return "an English word between the things of a list: tjoin(\", \", ...)"
    if isinstance(above, ast.keyword) or isinstance(above, ast.IfExp) and node is not above.test:
        call = above
        while isinstance(call, (ast.IfExp, ast.keyword, ast.BoolOp)):
            call = source.above.get(call)
        if isinstance(call, ast.Call) and _called(call) in ("tr", "trn") and is_ours(call):
            if re.fullmatch(r"\W*[a-z]{2,}\W*|e?s", text) and text.strip() not in _UNITS:
                return "an English word put into a translated sentence: a whole tr() or trn() for each case"
    if isinstance(above, ast.IfExp) and node is not above.test:
        pair = {getattr(above.body, "value", None), getattr(above.orelse, "value", None)}
        if text and pair in ({"", "s"}, {"", "es"}, {"y", "ies"}):
            return "a plural made by hand: trn(\"{n} face\", \"{n} faces\", n)"
    return ""


def _wrong_mark(source, node, name, given, fine):
    """What is wrong with one tr() or trn() whose text is there."""
    texts = [a.value for a in given]
    names = {k.arg for k in node.keywords} - {"about"}
    places = set()
    for text in texts:
        places |= set(re.findall(r"\{(\w+)\}", text))
        if "{}" in text and text not in fine:
            yield "a {} without a name: {file}, {count}, ..."
    if name == "trn":
        names.add("n")
        places.add("n")
    if None not in names:
        if names - places:
            yield "no {%s} in the text" % sorted(names - places)[0]
        # (a text with no values at all is filled later, and so is a place the file speaks of: .replace("{reason}", ...))
        for place in sorted(places - names) if names - {"n"} else ():
            if not re.search(r"""["']\{%s\}["']""" % place, source.text):
                yield "nothing is given for {%s}" % place
    for place in sorted(places):
        if place == "value" and re.search(r"\{value\} ?(%%|\S*[°Ω]|(?:%s)\b)" % "|".join(sorted(_UNITS)), texts[0]):
            continue  # ("{value} MB")
        if re.search(r"(?<!\{)\b%s\b" % place.upper(), texts[0]):
            continue  # (a constant's own name: "C10 {c10}")
        if _UNCLEAR.fullmatch(place) and place not in _CLEAR_LETTERS and texts[0] not in fine:
            yield "{%s} says nothing to a translator: {file}, {body}, {radius}, ..." % place
    above = source.above.get(node)
    if isinstance(above, ast.BinOp) and above.left is node and isinstance(above.op, ast.Mod) and "%" in texts[0]:
        yield "% after tr(): use named {places}"
    if name == "tr":
        counted = {
            k.arg
            for k in node.keywords
            if k.arg in ("n", "count") or isinstance(k.value, ast.Call) and _called(k.value) == "len"
        }
        for place in sorted(counted):
            # ("at most {count} faces", "one of {count} faces": the same form for every number but one)
            found = re.search(r"(?<!than )(?<!most )(?<!least )(?<!to )(?<!of )(?<!of its )(?<!the )(?<!about )\{%s\} (?:[a-z-]+ )?([a-z]+(?<![su])s)\b" % place, texts[0])
            if found and found.group(1) not in _NOT_MANY:
                yield "{%s} of something: trn(\"{n} face\", \"{n} faces\", n), some languages have six forms" % place
                break
    elif len(node.args) < 3:
        yield "trn() without its number"
    # (an about= tells the translator what stands beside it: " and ", " layers")
    if _is_glued(source, node, texts[0]) and "about" not in {k.arg for k in node.keywords}:
        yield "a piece of a sentence: one tr() for the whole sentence, with {places}"


def _is_glued(source, node, text):
    """The text begins or ends in the middle of a sentence and the program puts the rest beside it."""
    if not (re.match(r"[ ,;]+[a-z]|[a-z' ]+$", text) and text[:1] in " ,;" or re.search(r"[A-Za-z,] $", text)):
        return False
    return not source.silent_there(node)


def maybe(source):
    """[(line, text)]: single words and dictionary keys that the check says nothing about."""
    seen, out = set(), []
    for node, text in source.strings():
        if source.silenced(node) or text in seen or source.role(node) in ("marked", "silent"):
            continue
        if (is_word(text) and text[:1].isupper() and not is_sentence(text)) or (
            source.role(node) == "key" and is_sentence(text)
        ):
            seen.add(text)
            out.append((node.lineno, source.role(node) or "?", text))
    return sorted(out)


# -- marking ---------------------------------------------------------------------------------------
def _place_name(node, taken):
    """A name for a value's {place}, from how the program calls it."""
    name = "value"
    look = node
    for _i in range(6):
        if isinstance(look, ast.Name):
            name = look.id
            break
        if isinstance(look, ast.Attribute):
            if look.attr in ("Label", "Name", "text", "name", "label", "title", "value"):
                if isinstance(look.value, ast.Name) and look.value.id == "self":
                    name = look.attr
                    break
                look = look.value
                continue
            name = look.attr
            break
        if isinstance(look, ast.Call):
            called = _called(look)
            if called == "len":
                name = "count"
                break
            if called in ("join",):
                name = "list"
                break
            if look.args:
                look = look.args[0]
                continue
            look = look.func.value if isinstance(look.func, ast.Attribute) else look.func
            continue
        if isinstance(look, ast.Subscript):
            look = look.value
            continue
        break
    name = re.sub(r"\W", "", name).strip("_").lower() or "value"
    if keyword.iskeyword(name) or name in ("self", "about", "text", "exc", "e", "n", "i", "x", "s", "t", "a", "b", "v"):
        name = {"exc": "error", "e": "error", "text": "words", "n": "count"}.get(name, "value")
    base, i = name, 2
    while name in taken:
        name, i = "%s%d" % (base, i), i + 1
    taken.append(name)
    return name


_PLURAL_PAIR = re.compile(
    r"^(.*)\|\1e?s$|^s\|$|^(.*)y\|\2ies$|\b(is|was|has|does|it|this|that|its|a|an|one|the|lies|stands|needs)\b.*\|.*"
    r"\b(are|were|have|do|they|them|these|those|their|both|lie|stand|need|\w+s)\b|^x\|ces$|^ex\|ices$"
)


def _plural(node):
    """(the counted expression, word for one, word for many) of `"" if n == 1 else "s"`, or None."""
    if not isinstance(node, ast.IfExp) or not isinstance(node.test, ast.Compare) or len(node.test.ops) != 1:
        return None
    one, many = node.body, node.orelse
    right = node.test.comparators[0]
    if not all(isinstance(p, ast.Constant) and isinstance(p.value, str) for p in (one, many)):
        return None
    if not (isinstance(right, ast.Constant) and right.value == 1):
        return None
    if isinstance(node.test.ops[0], (ast.NotEq, ast.Gt)):
        one, many = many, one
    elif not isinstance(node.test.ops[0], ast.Eq):
        return None
    counted = isinstance(node.test.left, ast.Call) and _called(node.test.left) == "len"
    # ("Head" if side == 1 else "Thread" counts nothing)
    if not counted and not _PLURAL_PAIR.search("%s|%s" % (one.value, many.value)):
        return None
    return node.test.left, one.value, many.value


def _specs(literal):
    return [m for m in _SPEC.finditer(literal) if m.group(4) != "%"]


def _named(source_text, names):
    """A string's source with its %s, %d in turn replaced by the {names}; an int in `names` stays a plain word."""
    turn = iter(names)

    def one(m):
        return "%" if m.group(4) == "%" else next(turn)

    out, at = [], 0
    for token in tokenize.generate_tokens(io.StringIO("(" + source_text + ")").readline):
        if token.type != tokenize.STRING:
            continue
        row, column = token.start
        lines = ("(" + source_text + ")").split("\n")
        start = sum(len(l) + 1 for l in lines[: row - 1]) + column - 1
        end = start + len(token.string)
        out += [source_text[at:start], _SPEC.sub(one, token.string)]
        at = end
    return "".join(out) + source_text[at:]


def mark(source, everything=False):
    """The file's text with its clear texts marked, and [(line, text)] of those it left for a person."""
    edits, left, used = [], [], set()
    for node, text in source.strings():
        if source.silenced(node):
            continue
        role = source.role(node)
        if role in ("marked", "silent", "key"):
            continue
        if not (is_sentence(text) or role == "word" and is_word(text)):
            continue
        above = source.above.get(node)
        if isinstance(node, ast.JoinedStr):
            left.append((node.lineno, "f-string", text))
            continue
        if isinstance(above, ast.BinOp) and isinstance(above.op, ast.Add):
            left.append((node.lineno, "glued with +", text))
            continue
        if isinstance(above, ast.Attribute):
            left.append((node.lineno, "." + above.attr + "()", text))
            continue
        start, end = source.span(node)
        literal = source.text[start:end]
        if isinstance(above, ast.BinOp) and isinstance(above.op, ast.Mod) and above.left is node:
            made = _mark_formatted(source, node, above, literal, used)
            if made is None:
                left.append((node.lineno, "%", text))
            else:
                edits += made
            continue
        edits += [(start, start, "tr("), (end, end, ")")]
        used.add("tr")
    whole = [e for e in edits if e[0] < e[1] and e[2].startswith("trn(")]
    edits = [
        e
        for e in edits
        if not any(
            w[0] <= e[0] and e[1] <= w[1] and e is not w and not (e[0] == e[1] and e[0] in w[:2]) for w in whole
        )
    ]
    # (at one place: what closes comes first, the inner one before the outer one; then what opens, outer first)
    order = []
    for i, (start, end, new) in enumerate(edits):
        closes = start == end and new.strip(",)") == ""
        order.append((start, 0 if closes else 1 if start == end else 2, -i if closes else i, end, new))
    out, at = [], 0
    for start, _kind, _i, end, new in sorted(order):
        if start < at:
            raise ValueError("%s: two changes meet at %d" % (source.path, start))
        out += [source.text[at:start], new]
        at = end
    done = "".join(out) + source.text[at:]
    if used:
        done = with_import(done, used, source.path)
    ast.parse(done)
    return done, left


def _mark_formatted(source, node, mod, literal, used):
    specs = _specs(node.value)
    if any("*" in (m.group(2) or "", m.group(3) or "") for m in specs) or re.search(r"%\(\w+\)", node.value):
        return None
    right = mod.right
    many = isinstance(right, ast.Tuple)
    values = right.elts if many else [right]
    if not specs or len(specs) != len(values) or isinstance(right, (ast.Dict, ast.Starred)):
        return None
    start, end = source.span(node)
    mod_start, mod_end = source.span(mod)
    plurals = [_plural(v) for v in values]
    counted = {ast.dump(p[0]) for p in plurals if p}
    if len(counted) > 1:
        return None
    taken, names, edits = [], [], []
    n_source = None
    for value, plural, spec in zip(values, plurals, specs):
        if plural:
            n_source = ast.get_source_segment(source.text, plural[0])
            names.append(plural)
        elif counted and ast.dump(value) in counted and spec.group(4) in "sdi" and not spec.group(2):
            names.append("{n}")
        else:
            names.append("{%s}" % _place_name(value, taken))
    if counted:
        # the whole call is written anew: nested texts in its values would be lost
        for value in values:
            for inner in ast.walk(value):
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str) and not _plural(value):
                    if re.search(r"[A-Za-z]{3,}", inner.value):
                        return None
        one = _named(literal, [n[1] if isinstance(n, tuple) else n for n in names])
        more = _named(literal, [n[2] if isinstance(n, tuple) else n for n in names])
        rest = []
        for value, name, spec in zip(values, names, specs):
            if isinstance(name, tuple) or name == "{n}":
                continue
            rest.append("%s=%s" % (name[1:-1], _with_spec(ast.get_source_segment(source.text, value), spec)))
        used.add("trn")
        call = "trn(%s, %s, %s)" % (one, more, ", ".join([n_source] + rest))
        return [(mod_start, mod_end, call)]
    used.add("tr")
    edits += [(mod_start, start, "tr("), (start, end, _named(literal, names))]
    firsts = [source.span(v) for v in values]
    gap_end = source.span(right)[0] + 1 if many else firsts[0][0]
    gap = source.text[end:gap_end]
    if "#" in gap or (many and source.text[gap_end - 1] != "("):
        return None
    opened = "" if many else "(" * gap.split("%", 1)[1].count("(")
    at = gap_end
    for i, (value, name, spec) in enumerate(zip(values, names, specs)):
        v_start, v_end = firsts[i]
        if many and i:
            between = source.text[firsts[i - 1][1] : v_start]
            if "#" in between:
                return None
            at = firsts[i - 1][1] + between.index(",") + 1
        space = re.match(r"\s*", source.text[at:]).end() if many else 0
        put = at + space
        before = "%s=" % name[1:-1]
        plain = spec.group(4) == "s" and not spec.group(2) and not spec.group(3)
        if not plain:
            before += '"%s" %% (' % spec.group()
        if i == 0:
            edits.append((end, gap_end, ", " + ("" if many else before + opened)))
        if many or i:
            if put == gap_end and i == 0:
                edits[-1] = (end, gap_end, ", " + before)
            else:
                edits.append((put, put, before))
        if not plain:
            # (after the value and its own brackets)
            depth = source.text[put:v_start].count("(")
            stop = v_end
            for _i in range(depth):
                stop = source.text.index(")", stop) + 1
            edits.append((stop, stop, ",)"))
    if not many:
        edits.append((mod_end, mod_end, ")"))
    return edits


def _with_spec(text, spec):
    if spec.group(4) == "s" and not spec.group(2) and not spec.group(3):
        return text
    return '"%s" %% (%s,)' % (spec.group(), text)


def with_import(text, names, path):
    """`text` with `from .i18n import ...` among its first imports."""
    inside = os.path.relpath(path, os.path.join(MODULE, "fission180")).replace(os.sep, "/")
    dots = "." * (inside.count("/") + 1) if not inside.startswith("..") else ""
    start = "from %si18n import " % (dots or "fission180.")
    tree = ast.parse(text)
    have = [
        n for n in tree.body if isinstance(n, ast.ImportFrom) and (n.module or "") in ("i18n", "fission180.i18n")
    ]
    lines = text.split("\n")
    if have:
        all_names = sorted({a.name + (" as " + a.asname if a.asname else "") for a in have[0].names} | set(names))
        lines[have[0].lineno - 1 : have[0].end_lineno] = [start + ", ".join(all_names)]
        return "\n".join(lines)
    at = 0
    body = tree.body
    i = 0
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        at, i = body[0].end_lineno, 1
    last = None
    for node in body[i:]:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            break
        last = node.end_lineno
    if last is None:
        lines[at:at] = ["", start + ", ".join(sorted(names))] + ([] if at < len(lines) and not lines[at] else [""])
    else:
        lines[last:last] = [start + ", ".join(sorted(names))]
    return "\n".join(lines)


# -- the texts of the program ----------------------------------------------------------------------
def program_texts(paths=None):
    """{(about, English): {"many", "places", "notes"}} of every marked text."""
    found = {}
    for path in paths or program_files():
        source = Source(path)
        inside = os.path.relpath(path, os.path.join(MODULE)).replace(os.sep, "/")
        for node in source.calls:
            if _called(node) not in ("tr", "trn"):
                continue
            plural = _called(node) == "trn"
            given = node.args[: 2 if plural else 1]
            if not given or not all(isinstance(a, ast.Constant) and isinstance(a.value, str) for a in given):
                continue
            about = ""
            for k in node.keywords:
                if k.arg == "about" and isinstance(k.value, ast.Constant):
                    about = k.value.value
            one = found.setdefault((about, given[0].value), {"many": None, "places": []})
            if plural:
                one["many"] = given[1].value
            if inside not in one["places"]:
                one["places"].append(inside)
    return found


def one_file(path):
    """(what is wrong with its marks, what languages_lost needs of it)"""
    import languages_lost

    gc.disable()  # (a file's tree has a hundred thousand parts and no rings: half of the time went into looking)
    source = Source(path)
    return findings(source), languages_lost.read(source, _modules())


_program = {"modules": None}


def _modules():
    if _program["modules"] is None:
        import languages_lost

        _program["modules"] = {languages_lost.module_name(path) for path in program_files()}
    return _program["modules"]


def survey(paths=None):
    """({path: findings()}, {path: [(line, what, code)] of the translations that get lost}) of the program's files.
    All of them are read whatever `paths` says: a text can come from any of them."""
    every = program_files()
    every += [path for path in paths or () if path not in every]
    try:
        with concurrent.futures.ProcessPoolExecutor(max_workers=max(1, min(8, os.cpu_count() or 1))) as pool:
            rows = list(pool.map(one_file, every, chunksize=24))
    except (OSError, ImportError, concurrent.futures.process.BrokenProcessPool):  # (a system without processes)
        rows = [one_file(path) for path in every]
    import languages_lost

    lost = languages_lost.decide({path: row[1] for path, row in zip(every, rows)})
    marks = {path: row[0] for path, row in zip(every, rows) if row[0]}
    if paths:
        marks, lost = ({p: rows for p, rows in found.items() if p in paths} for found in (marks, lost))
    return marks, lost


def told(found):
    """The lines of one of survey()'s halves, as an editor can jump to them."""
    return [
        "%s:%d: %s: %s" % (os.path.relpath(path, REPO).replace(os.sep, "/"), line, why, repr(words[:110]) if len(words) < 111 else repr(words[:110]) + "...")
        for path in sorted(found)
        for line, why, words in found[path]
    ]


END = {
    "check": ("[Fission 180] texts: every one is marked", "[Fission 180] texts: %d to look at"),
    "lost": ("[Fission 180] translations: none gets lost", "[Fission 180] translations: %d get lost on their way"),
}


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    what, rest = argv[0], argv[1:]
    if what == "lost" or what == "check" and not rest:
        rows = told(survey([os.path.abspath(p) for p in rest])[what == "lost"])
        print("\n".join(rows + [""]) + END[what][bool(rows)].replace("%d", str(len(rows))))
        return 1 if rows else 0
    if what in ("check", "maybe", "mark"):
        paths = [os.path.abspath(p) for p in rest] or program_files()
        bad = 0
        for path in paths:
            source = Source(path)
            name = os.path.relpath(path, REPO)
            if what == "mark":
                text, left = mark(source)
                if text != source.text:
                    with open(path, "w", encoding="utf-8", newline="") as stream:
                        stream.write(text)
                for line, why, words in left:
                    print("%s: left (%s): %r" % (name, why, words[:110]))
                continue
            rows = findings(source) if what == "check" else maybe(source)
            bad += len(rows)
            for line, why, words in rows:
                print("%s:%d: %s: %r" % (name, line, why, words[:110]))
        if what == "check":
            print(END[what][bool(bad)].replace("%d", str(bad)))
            return 1 if bad else 0
        return 0
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import languages_files

    return languages_files.main(what, rest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
