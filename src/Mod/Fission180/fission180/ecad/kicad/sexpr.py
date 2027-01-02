# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad's notation, "(name value (child ...))", as lists of texts.

parse() gives nested lists: ["at", "10", "20"]. A bare word is a str, a quoted text a Quoted (a str that remembers its
quotes), so write() gives back what was read. Numbers stay texts until somebody asks (num, nm)."""

import re

from ..units import nm as _nm
from ...i18n import tr

_TOKEN = re.compile(r'[()]|"((?:[^"\\]|\\.)*)"|[^\s()"]+', re.S)
_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", '"': '"'}
_ESCAPE = re.compile(r"\\(.)", re.S)
_DEEPEST = 200  # brackets in brackets: KiCad's files have about 12
_FARTHEST = 1e6  # mm: a kilometre; KiCad itself ends at 214 m
_WORD = re.compile(r"[A-Za-z0-9_+\-.*&%/]+\Z")


class SexprError(ValueError):
    """The text is not whole; says where."""


class Quoted(str):
    """A text that stands in quotes in the file."""

    __slots__ = ()


def parse(text):
    """The file's one expression as nested lists."""
    found = parse_all(text)
    if len(found) != 1 or not isinstance(found[0], list):
        raise SexprError(tr("not one of KiCad's files: it does not hold one (...)"))
    return found[0]


def parse_all(text):
    stack, now = [], []
    for match in _TOKEN.finditer(text):
        token = match.group()
        first = token[0]
        if first == "(":
            if len(stack) >= _DEEPEST:
                raise SexprError(tr("not one of KiCad's files: more than {count} ( inside each other", count="%d" % _DEEPEST))
            stack.append(now)
            now = []
        elif first == ")":
            if not stack:
                raise SexprError(tr("a ) too many in line {line}", line="%d" % (text.count("\n", 0, match.start()) + 1)))
            stack[-1].append(now)
            now = stack.pop()
        elif first == '"':
            inner = match.group(1)
            if "\\" in inner:
                inner = _ESCAPE.sub(lambda m: _ESCAPES.get(m.group(1), m.group(1)), inner)
            now.append(Quoted(inner))
        else:
            now.append(token)
    if stack:
        raise SexprError(tr("the file ends in the middle: {count} ( are still open", count="%d" % (len(stack)),))
    return now


def quote(text):
    return '"%s"' % text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def atom(value):
    """One value as it stands in the file."""
    if isinstance(value, Quoted):
        return quote(value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return ("%.6f" % value).rstrip("0").rstrip(".") if value else "0"
    return str(value)


def write(node, indent=0):
    """The text of an expression, children on lines of their own (points of a "pts" share one), tabs as KiCad."""
    out = []
    _write(node, indent, out)
    return "".join(out)


def _write(node, indent, out):
    pad = "\t" * indent
    out.append(pad + "(")
    inside, lines = [], False
    for one in node:
        if isinstance(one, list):
            if not lines:
                out.append(" ".join(inside))
                lines = True
            if node[:1] == ["pts"] and all(not isinstance(x, list) for x in one):
                out.append("\n%s\t(%s)" % (pad, " ".join(atom(x) for x in one)))
            else:
                out.append("\n")
                _write(one, indent + 1, out)
        elif lines:  # (a value after a child: rare, kept in its place)
            out.append("\n%s\t%s" % (pad, atom(one)))
        else:
            inside.append(atom(one))
    if node[:1] == ["data"] and len(inside) > 2 and not lines:  # a picture or an embedded file: lines of base64
        out.append(("\n%s\t" % pad).join([" ".join(inside[:2])] + inside[2:]) + "\n%s)" % pad)
    elif lines:
        out.append("\n%s)" % pad)
    else:
        out.append(" ".join(inside) + ")")


def one_line(node):
    """The text on one line: how `extra` keeps what is not understood."""
    return "(%s)" % " ".join(one_line(x) if isinstance(x, list) else atom(x) for x in node)


# -- reading a node: ["at", "1", "2", ["effects", ...]]
def name(node):
    return node[0] if isinstance(node, list) and node and not isinstance(node[0], list) else ""


def children(node, key=None):
    return [x for x in node[1:] if isinstance(x, list) and (key is None or name(x) == key)]


def child(node, key):
    for x in node[1:]:
        if isinstance(x, list) and x and x[0] == key:
            return x
    return None


def values(node):
    """The node's own values: what is no child."""
    return [x for x in node[1:] if not isinstance(x, list)]


def word(node, index=1):
    """The text at that place of the node, as a plain str. Raises SexprError where there is none."""
    if len(node) <= index or isinstance(node[index], list):
        raise SexprError(tr("a value is missing in ({key} ...)", key=name(node)))
    return str(node[index])


def value(node, key, default=None):
    """The first value of the child `key`: (width 0.5) -> "0.5"."""
    found = child(node, key)
    return default if found is None or len(found) < 2 or isinstance(found[1], list) else found[1]


def flag(node, key, default=False):
    """A yes / no: (hide yes), the older (hide) and a bare word `hide` are all True."""
    found = child(node, key)
    if found is not None:
        return len(found) < 2 or found[1] in ("yes", "true")
    return True if any(x == key and not isinstance(x, Quoted) for x in values(node)) else default


def num(text):
    return float(text)


def nm(text):
    """A length of the file (mm) in nanometres."""
    value = float(text)
    if not -_FARTHEST <= value <= _FARTHEST:  # (also what is no number)
        raise SexprError(tr("{found} mm is no length", found=text))
    return _nm(value)


def point(node):
    """(at 1 2 90) -> (1000000, 2000000)."""
    return nm(node[1]), nm(node[2])


# -- making one
def text(value):
    """A value that KiCad writes in quotes."""
    return Quoted(value)


def yes(value):
    return "yes" if value else "no"


def plain_word(value):
    """True where a text could stand without quotes."""
    return bool(_WORD.match(value))
