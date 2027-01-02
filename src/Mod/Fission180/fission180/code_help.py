# SPDX-License-Identifier: LGPL-2.1-or-later
"""Help while a Code step's program is typed: which words fit at the keyboard's place, what the word there does and which
of its values is next, and which bracket belongs to which (spec: docs/fission180/dev/briefs/track-g2.md, part 3).
Everything comes from the table of words (code_words.py). The box that shows it: code_editor.py.

A program that is being typed is not whole, so it is not parsed: only cut into names, texts, numbers and brackets.
Pure Python: no FreeCAD, no Qt.
"""

import json
import re

from . import code_words as words
from .i18n import tr

MOST = 60  # rows of the list
TOKEN = re.compile(
    r"(?P<comment>#[^\n]*)|(?P<text>[fF]?(?:\"(?:[^\"\\\n]|\\.)*(?P<end1>\"?)|'(?:[^'\\\n]|\\.)*(?P<end2>'?)))"
    r"|(?P<number>\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+)|(?P<name>[^\W\d]\w*)|(?P<bracket>[()\[\]{}])|(?P<sign>[^\s\w])"
    r"|(?P<line>\n)")
PARTNER = {")": "(", "]": "[", "}": "{"}
KEYWORDS = ("if", "elif", "else:", "for", "while", "def", "return", "in", "and", "or", "not", "True", "False", "None",
            "break", "continue", "pass")
UNITS = ("mm", "cm", "m", "in", "ft", "deg")
SIZES = ("M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12", "M16", "M20", "#8", "#10", "1/4", "5/16", "3/8", "1/2")
HEADS = ("flat", "socket", "button", "hex", "pan", "low", "cheese", "flange")
FITS = ("close", "normal", "loose")


class Row:
    """One row of the list: what it shows, what it puts in, a word about it."""

    def __init__(self, shown, put, help="", detail=""):  # noqa: A002
        self.shown, self.put, self.help, self.detail = shown, put, help, detail

    def __repr__(self):
        return "<Row %s>" % self.shown


class Call:
    """A bracket that is open at the keyboard's place, and what stands before it."""

    def __init__(self, char, at, name="", method=False):
        self.char, self.at, self.name, self.method = char, at, name, method
        self.commas, self.named, self.last = 0, [], ""  # last: the value named right now (radius=)

    def word(self):
        return (words.METHOD_OF if self.method else words.BY_NAME).get(self.name)


class Place:
    """What there is at one place of a program."""

    def __init__(self, text, at):
        self.text, self.at = text, at
        self.inside = ""  # "comment", "text" or ""
        self.typed, self.start = "", at  # what is typed of a name (or of a text) so far, and where it starts
        self.calls = []
        self.dot, self.owner = False, ""  # a dot before the name; what is before the dot: "name", "text", "number"...
        self.after = ""  # the name or sign before what is typed
        self._look()

    def _look(self):
        before = []  # (kind, text, start) of the tokens before the place
        for found in TOKEN.finditer(self.text):
            kind, said, start, end = found.lastgroup, found.group(), found.start(), found.end()
            kind = "text" if kind in ("end1", "end2") else kind
            if start >= self.at:
                break
            if end >= self.at:
                if kind == "comment":
                    self.inside = "comment"
                    break
                closed = kind == "text" and (found.group("end1") or found.group("end2"))
                if kind == "text" and not (closed and end == self.at):
                    self.inside, quote = "text", start + (2 if said[0] in "fF" else 1)
                    if self.at < quote:
                        self.inside = ""
                        break
                    self.start, self.typed = quote, self.text[quote:self.at]
                    break
                if kind in ("name", "number"):
                    self.start, self.typed = start, self.text[start:self.at]
                    if kind == "number":
                        self.inside = "number"
                    break
            if kind == "comment":
                continue
            self._take(kind, said, start, before)
            before.append((kind, said, start))
        last = [one for one in before if one[0] != "line"][-3:]
        if last:
            self.after = last[-1][1]
            if self.after == "." and self.inside != "text":
                self.dot = True
                self.owner = last[-2][0] if len(last) > 1 else ""
        self.line_start = not before or before[-1][0] == "line"

    def _take(self, kind, said, start, before):
        last = [one for one in before[-3:]]
        call = self.calls[-1] if self.calls else None
        if kind == "bracket":
            if said in "([{":
                name = last[-1][1] if last and last[-1][0] == "name" and said == "(" and last[-1][1] not in KEYWORDS else ""
                method = bool(name) and len(last) > 1 and last[-2][1] == "."
                if name and len(last) > 1 and last[-2][1] == "def":
                    name = ""
                self.calls.append(Call(said, start, name, method))
            elif call is not None and call.char == PARTNER[said]:
                self.calls.pop()
        elif call is not None and call.char == "(":
            if said == ",":
                call.commas, call.last = call.commas + 1, ""
            elif said == "=" and last and last[-1][0] == "name" and len(last) > 1 and last[-2][1] in ("(", ","):
                call.last = last[-1][1]
                call.named.append(call.last)

    def call(self):
        """The innermost open call of a word (a list or a point in it does not count), or None."""
        for one in reversed(self.calls):
            if one.char == "(" and one.name:
                return one
        return None

    def argument(self):
        """(word, its argument that is typed now) or (word or None, None)."""
        call = self.call()
        word = call.word() if call is not None else None
        if word is None:
            return None, None
        if call.last:
            return word, next((a for a in word.args if a.name == call.last), None)
        if call.named or call.commas >= len(word.args):
            return word, None
        return word, word.args[call.commas]


# -- the program's own names ---------------------------------------------------------------------------------
_MADE = re.compile(r"^[ \t]*([^\W\d]\w*(?:[ \t]*,[ \t]*[^\W\d]\w*)*)[ \t]*[-+*/]?=(?!=)[ \t]*([^\n]*)", re.M)
_LOOP = re.compile(r"\bfor[ \t]+([^\W\d]\w*(?:[ \t]*,[ \t]*[^\W\d]\w*)*)[ \t]+in\b[ \t]*([^\n]*)")
_DEF = re.compile(r"^[ \t]*def[ \t]+([^\W\d]\w*)[ \t]*\(([^)\n]*)\)?", re.M)


def own_names(text, at):
    """{name: (what it is, True for a def)} of what the program makes above the line of the place."""
    above = text[:text.rfind("\n", 0, at) + 1]
    found = {}
    for pattern in (_MADE, _LOOP):
        for one in pattern.finditer(above):
            for name in re.split(r"[ \t]*,[ \t]*", one.group(1)):
                if name not in found:
                    found[name] = (one.group(2).strip()[:60], False)
    for one in _DEF.finditer(above):
        found[one.group(1)] = ("%s(%s)" % (one.group(1), one.group(2).strip()), True)
        for name in one.group(2).split(","):
            name = name.split("=")[0].strip()
            if name and name not in found:
                found[name] = (tr("a value of {function}", function=one.group(1)), False)
    return found


# -- the list ------------------------------------------------------------------------------------------------
def _fits(rows, typed):
    """The rows that start with what is typed, then those that have it further on ("nut": nut_pocket; "hole": screw_hole)."""
    if not typed:
        return rows[:MOST]
    small = typed.lower()
    first = [r for r in rows if r.shown.lower().startswith(small)]
    later = [r for r in rows if r not in first and len(small) > 1
             and any(part.startswith(small) for part in re.split(r"[^a-z0-9]+", r.shown.split("(")[0].lower()))]
    return (first + later)[:MOST]


def _word_row(word, called):
    """`called`: the brackets are there already."""
    shown = word.signature().lstrip(".")
    put = word.name if called else word.name + ("()" if not word.args and not word.rest else "(")
    return Row(shown, put, word.help)


def _in_quotes(place, names):
    """What goes into the quotes the keyboard is in."""
    call = place.call()
    word, arg = place.argument()
    if word is None or arg is None or arg.kind not in ("text", "edges", "axis"):
        return place.start, []
    rest = place.text[place.at:]
    close = "" if rest[:1] in ('"', "'") else place.text[place.start - 1]
    if arg.kind == "edges":
        start = place.at - len(re.split(r"[ ,]", place.typed)[-1])
        rows = []
        for names_, told in words.EDGE_WORDS:
            if "=" in names_:
                rows.append(Row("z=10", "z=", told))
            elif "(" in names_:
                rows += [Row("along " + axis, "along " + axis, tr("straight, in that direction")) for axis in "xyz"]
            else:
                rows += [Row(one, one, told) for one in names_.split(", ")]
        return start, rows
    told = ""
    if arg.kind == "axis":
        options = ("x", "y", "z")
    elif call.name in names:
        options, told = names[call.name](), tr("in the design") if call.name in ("body", "sketch") else ""
    elif arg.name == "unit" or call.name == "units":
        options = UNITS if arg.name == "unit" else UNITS[:-1]
    elif arg.name == "size" and call.name in ("thread", "screw_hole", "nut_pocket"):
        options = SIZES
    elif arg.name == "head":
        options = HEADS
    elif arg.name == "fit":
        options = FITS
    elif arg.name == "font":
        options = ("plain", "tech")
    else:
        options = ()
    return place.start, [Row(" ".join(one.split()), _written(one, place.text[place.start - 1]) + close, told) for one in options]


def _written(name, quote):
    """A name as it stands between these quotes (a body can be called It's, or have a line's end in its name)."""
    said = json.dumps(name, ensure_ascii=False)[1:-1]
    return said if quote == '"' else said.replace("'", "\\'")


def suggest(text, at, names=None, asked=False):
    """(where the typed part starts, [Row]) for the list at this place. names: {"body": f, "sketch": f}, what the design
    has. asked: the person asked for the list (Ctrl+Space); else it comes only when it helps."""
    place = Place(text, at)
    if place.inside in ("comment", "number") or place.after in ("def", "for") and not place.dot:
        return at, []
    if place.inside == "text":
        start, rows = _in_quotes(place, names or {})
        typed = text[start:at]
        found = _fits(rows, typed)
        return start, [] if not asked and len(found) == 1 and found[0].shown == typed else found
    called = text[at:at + 1] == "("
    if place.dot:
        if place.owner == "number":
            return at, []
        if place.owner == "text":
            rows = [Row(one, one + ("" if called else "("), tr("of a text")) for one in words.TEXT_METHODS]
        else:
            rows = [_word_row(word, called) for word in words.METHODS]
            rows += [Row(one, one + ("" if called else "("), tr("of a list")) for one in words.LIST_METHODS]
            rows += [Row(one, one + ("" if called else "("), tr("of a dict")) for one in words.DICT_METHODS]
        return place.start, _shown(rows, place.typed, asked)
    if not place.typed and not asked:
        return at, []
    rows = []
    word, _arg = place.argument()
    call = place.call()
    if word is not None and place.calls[-1] is call and place.after in ("(", ","):
        for i, arg in enumerate(word.args):
            if arg.name not in call.named and i >= call.commas:
                rows.append(Row(arg.shown() if not arg.needed else arg.name + "=", arg.name + "=", word.help, tr("a value")))
    own = own_names(text, at)
    for name, (told, is_def) in own.items():
        rows.append(Row(told if is_def else name, name + ("(" if is_def and not called else ""), "", "" if is_def else told))
    rows += [_word_row(word, called) for word in words.FUNCTIONS if word.name not in own]
    rows += [Row(one, one + ("" if called else "("), tr("of numbers and lists")) for one in words.PLAIN if one not in own]
    rows += [Row(one, one) for one in words.CONSTANTS]
    rows += [Row(one, one + ("" if one.endswith(":") else " ")) for one in KEYWORDS if len(one) > 2 or asked]
    return place.start, _shown(rows, place.typed, asked)


def _shown(rows, typed, asked):
    """No list for a name that is whole already: Enter then means a new line."""
    found = _fits(rows, typed)
    if not asked and typed and any(re.split(r"[(=]", r.put)[0].strip() == typed for r in found):
        return []
    return found


# -- the line of help ----------------------------------------------------------------------------------------
def about(text, at):
    """(signature, (from, to) of the value that is next in it, help) for the word at this place: the one the keyboard is
    on, else the call it is in. None: nothing to say."""
    place = Place(text, at)
    if place.inside == "comment":
        return None
    if place.inside != "text":
        end = at
        while end < len(text) and (text[end].isalnum() or text[end] == "_"):
            end += 1
        name = text[place.start:end] if place.inside != "number" else ""
        word = (words.METHOD_OF if place.dot else words.BY_NAME).get(name)
        if word is not None and not (not place.dot and name in own_names(text, at)):
            return word.signature(), None, word.help
    call = place.call()
    if call is None:
        return None
    word, arg = place.argument()
    if word is None:
        told, is_def = own_names(text, at).get(call.name, ("", False))
        return (told, None, "") if is_def else None
    said = word.signature()
    if arg is None:
        return said, None, word.help
    shown = arg.shown()
    start = said.index("(") + 1
    for one in word.args:
        if one is arg:
            break
        start += len(one.shown()) + 2
    return said, (start, start + len(shown)), word.help


# -- the brackets --------------------------------------------------------------------------------------------
def brackets(text):
    """({place: its partner's place}, [places of brackets without one])."""
    pairs, open_, alone = {}, [], []
    for found in TOKEN.finditer(text):
        said = found.group()
        if found.lastgroup != "bracket":
            continue
        if said in "([{":
            open_.append((said, found.start()))
        elif open_ and open_[-1][0] == PARTNER[said]:
            _char, start = open_.pop()
            pairs[start], pairs[found.start()] = found.start(), start
        else:
            alone.append(found.start())
    return pairs, sorted(alone + [start for _char, start in open_])


def marks(text, at):
    """([places of the bracket at the keyboard and its partner], [places of those without one]). A bracket opened on the
    line that is being typed is not wrong yet."""
    pairs, alone = brackets(text)
    here = next(([one, pairs[one]] for one in (at - 1, at) if one in pairs), [])
    line = text.rfind("\n", 0, at) + 1
    end = text.find("\n", at)
    end = len(text) if end < 0 else end
    return here, [one for one in alone if not (text[one] in "([{" and line <= one < end)]
