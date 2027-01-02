# SPDX-License-Identifier: LGPL-2.1-or-later
"""The files of EAGLE 6 and newer (.sch, .brd, .lbr: XML after its published eagle.dtd) as a tree of nodes, and the small
notations in them: lengths, turns, names with a bar over them, arcs given by their angle.

The files are a stranger's: no entity may be declared in them, nothing outside of them is opened, and size, depth and
number of nodes are limited. EagleFileError (a ValueError) says in a sentence what is wrong."""

import math
import re
from dataclasses import dataclass, field
from xml.parsers import expat

from .units import INCH, MIL, MM, angle
from ..i18n import tjoin, tr

MOST_BYTES = 200_000_000
MOST_NODES = 8_000_000
MOST_DEPTH = 60
MOST_LENGTH = 20_000 * MM  # (20 m: a coordinate beyond it is damage)


class EagleFileError(ValueError):
    """The file cannot be read; the text is a sentence for the person."""


@dataclass
class Report:
    """What was read, and what the person should know about it. `counts`: {"parts": 65, ...}."""

    notes: list = field(default_factory=list)
    files: list = field(default_factory=list)
    folder: str = ""
    name: str = ""
    counts: dict = field(default_factory=dict)

    def text(self):
        return tjoin("\n", self.notes)

    def say(self, text):
        if text not in self.notes:
            self.notes.append(text)


class Node:
    """One element: `tag`, attributes by get(), children by iterating; `text`: what is written in it."""

    __slots__ = ("tag", "attributes", "children", "text", "line")

    def __init__(self, tag, attributes, line=0):
        self.tag, self.attributes, self.children, self.text, self.line = tag, attributes, [], "", line

    def __iter__(self):
        return iter(self.children)

    def __len__(self):
        return len(self.children)

    def __bool__(self):
        return True

    def get(self, name, default=""):
        return self.attributes.get(name, default)

    def child(self, tag):
        for one in self.children:
            if one.tag == tag:
                return one
        return None

    def all(self, tag):
        return [one for one in self.children if one.tag == tag]

    def inside(self, *path):
        """The children of the last element of the path ("layers", "layer"): inside("libraries", "library") are all libraries."""
        here = [self]
        for tag in path:
            here = [two for one in here for two in one.children if two.tag == tag]
        return here

    def yes(self, name, default=False):
        value = self.attributes.get(name)
        return default if value is None else value == "yes"

    def nm(self, name, default=None):
        """A length (the files hold millimetres, whatever the grid is) in nanometres."""
        text = self.attributes.get(name)
        if text is None or text == "":
            if default is None:
                raise EagleFileError(tr("Line {line}: a <{tag}> has no {name}.", line="%d" % (self.line,), tag=self.tag, name=name))
            return default
        return int(math.floor(self._number(name, text) * MM + 0.5))

    def number(self, name, default=0.0):
        text = self.attributes.get(name)
        return default if text is None or text == "" else self._number(name, text)

    def _number(self, name, text):
        try:
            value = float(text)
        except ValueError:
            value = math.nan
        if not math.isfinite(value) or abs(value) * MM > MOST_LENGTH:
            raise EagleFileError(tr('Line {line}: the {name} of a <{tag}> is "{found}": that is no usable number.', line="%d" % (self.line,), name=name, tag=self.tag, found=text[:40]))
        return value

    def point(self, x="x", y="y"):
        return self.nm(x), self.nm(y)

    def ends(self):
        return (self.nm("x1"), self.nm("y1")), (self.nm("x2"), self.nm("y2"))


def parse(data, name=tr("The file")):
    """The root <eagle> Node of a file's bytes."""
    if len(data) > MOST_BYTES:
        raise EagleFileError(tr("{file} is larger than {size} MB: that is no EAGLE file.", file=name, size="%d" % (MOST_BYTES // 1_000_000,)))
    start = data[:400].lstrip(b"\xef\xbb\xbf \t\r\n")
    if not start:
        raise EagleFileError(tr("{file} is empty.", file=name))
    if data[:1] == b"\x10" and data[1:2] in (b"\x00", b"\x80"):
        raise EagleFileError(tr(
            "{file} is a file of EAGLE 5 or older (a binary file), which cannot be read here. Open it once in EAGLE 6 or newer, or in "
            "Fusion (File > Open, or Upload in the Data Panel), and save it there: then the new file can be opened here.", file=name))
    if start.startswith((b"(kicad", b"EESchema", b"PCBNEW", b"(module", b"(footprint")):
        raise EagleFileError(tr("{file} is a file of KiCad, not of EAGLE.", file=name))
    utf16 = start[:2] in (b"\xff\xfe", b"\xfe\xff")
    if not start.startswith(b"<") and not utf16:
        raise EagleFileError(tr("{file} is no EAGLE file (EAGLE 6 and newer write XML).", file=name))
    reader = _Reader(name)
    try:
        reader.parser.Parse(data, True)
    except expat.ExpatError as problem:
        raise EagleFileError(tr("{file} is damaged: line {line}, {problem}.", file=name, line="%d" % problem.lineno, problem=expat.errors.messages.get(problem.code, problem))) from problem
    except EagleFileError:
        raise
    except (LookupError, ValueError) as problem:  # (an encoding that there is none of, or that expat does not take)
        raise EagleFileError(tr("{file} cannot be read: {problem}.", file=name, problem=str(problem))) from problem
    root = reader.root
    if root is None or root.tag != "eagle":
        raise EagleFileError(tr("{file} is no EAGLE file: it is XML, but its first element is not <eagle>.", file=name))
    return root


class _Reader:
    def __init__(self, name):
        self.name, self.root, self.stack, self.count = name, None, [], 0
        self.parser = parser = expat.ParserCreate()
        parser.buffer_text = True
        parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
        parser.StartElementHandler = self.start
        parser.EndElementHandler = self.end
        parser.CharacterDataHandler = self.text
        parser.EntityDeclHandler = self.entity
        parser.ExternalEntityRefHandler = self.outside
        parser.SkippedEntityHandler = self.skipped

    def start(self, tag, attributes):
        node = Node(tag, attributes, self.parser.CurrentLineNumber)
        self.count += 1
        if self.count > MOST_NODES:
            raise EagleFileError(tr("{file} has more than {count} elements: it is not read.", file=self.name, count="%d" % MOST_NODES))
        if self.stack:
            if len(self.stack) > MOST_DEPTH:
                raise EagleFileError(tr("{file} is nested too deep: that is no EAGLE file.", file=self.name))
            self.stack[-1].children.append(node)
        elif self.root is None:
            self.root = node
        self.stack.append(node)

    def end(self, _tag):
        self.stack.pop()

    def text(self, text):
        if self.stack and self.stack[-1].tag in _WITH_TEXT:
            self.stack[-1].text += text

    def entity(self, name, *_more):
        raise EagleFileError(tr("{file} declares an entity ({entity}) of its own. EAGLE's files have none; for safety it is not read.", file=self.name, entity=name[:40]))

    def outside(self, *_more):
        raise EagleFileError(tr("{file} wants to read another file. EAGLE's files do not; for safety it is not read.", file=self.name))

    def skipped(self, name, parameter):
        if not parameter:
            raise EagleFileError(tr("{file} uses the entity &{entity};, which is not declared: it is damaged.", file=self.name, entity=name[:40]))


_WITH_TEXT = {"text", "description", "note", "setting"}


# -------------------------------------------------------------------------------------------- small notations
_ROT = re.compile(r"^([SM]*)R([-+]?\d+(?:\.\d+)?)$")


@dataclass(frozen=True)
class Turn:
    """EAGLE's rot: "MR90" is turned by 90 degrees counter-clockwise, then turned over (left <-> right). `spin`: a text may
    stand on its head."""

    angle: float = 0
    mirror: bool = False
    spin: bool = False

    @property
    def after(self):
        """The turn that does the same after the turning over: "MR90" is also turned over first, then turned by -90."""
        return angle(-self.angle) if self.mirror else self.angle

    def on(self, owner):
        """This turn inside of something that is turned by `owner`."""
        turned = owner.after - self.after if owner.mirror else owner.after + self.after
        mirror = self.mirror != owner.mirror
        return Turn(angle(-turned if mirror else turned), mirror, self.spin or owner.spin)

    def apply(self, x, y):
        """A point (y up) turned so about (0, 0)."""
        from .place import cos_sin

        c, s = cos_sin(self.angle)
        x, y = x * c - y * s, x * s + y * c
        return (-x if self.mirror else x), y


def turn_of(node, name="rot"):
    text = node.get(name)
    if not text:
        return Turn()
    found = _ROT.match(text)
    if not found:
        raise EagleFileError(tr('Line {line}: the turn "{found}" is not understood.', line="%d" % (node.line,), found=text[:20]))
    return Turn(angle(float(found.group(2))), "M" in found.group(1), "S" in found.group(1))


_LENGTH = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(mm|mic|mil|inch|in)?\s*$")
_UNITS = {"mm": MM, "mic": 1000, "mil": MIL, "inch": INCH, "in": INCH, None: MM}


def length_of(text, default=0):
    """A design rule's length: "8mil", "0.15mm"."""
    found = _LENGTH.match(text or "")
    if not found:
        return default
    value = float(found.group(1)) * _UNITS[found.group(2)]
    return int(math.floor(value + 0.5)) if abs(value) < MOST_LENGTH else default


def lengths_of(text):
    return [length_of(one) for one in (text or "").split()]


def barred(text):
    """EAGLE's bar over a name ("!RESET", "R/!W!") in our notation: "~{RESET}", "R/~{W}"."""
    if "!" not in text:
        return text
    out, bar, at = [], False, 0
    while at < len(text):
        char = text[at]
        if char == "\\" and text[at + 1 : at + 2] == "!":
            out.append("!")
            at += 2
            continue
        if char == "!":
            out.append("}" if bar else "~{")
            bar = not bar
        else:
            out.append(char)
        at += 1
    if bar:
        out.append("}")
    return "".join(out).replace("~{}", "") or text


def middle_of_arc(start, end, curve):
    """The point in the middle of an arc that turns by `curve` degrees (above zero: counter-clockwise), y up, not rounded."""
    (x1, y1), (x2, y2) = start, end
    bulge = math.tan(math.radians(curve) / 4)
    return (x1 + x2) / 2 + bulge * (y2 - y1) / 2, (y1 + y2) / 2 - bulge * (x2 - x1) / 2


_TAG = re.compile(r"<[^<>]*>")
_BREAK = re.compile(r"<\s*(?:br|p|/p|li|/h\d|tr)\b[^<>]*>", re.I)


def plain(text):
    """A description (HTML in EAGLE) as plain lines."""
    if not text:
        return ""
    text = _TAG.sub("", _BREAK.sub("\n", text))
    for word, sign in (("&nbsp;", " "), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&amp;", "&")):
        text = text.replace(word, sign)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def some(names, most=6):
    """"A, B, C and 4 more"."""
    names = list(names)
    said = tjoin(", ", names[:most])
    return tr("{names} and {count} more", names=said, count="%d" % (len(names) - most)) if len(names) > most else said
