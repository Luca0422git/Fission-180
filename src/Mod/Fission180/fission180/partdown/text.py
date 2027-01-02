# SPDX-License-Identifier: LGPL-2.1-or-later
"""The words, numbers and lines of a Partdown file (a small text language for CAD parts,
`.part.txt` / `.asm.txt`). Pure logic: a file is only ever read, never run.

words(text) cuts a text into Words; comments are kept apart by their line, so that a step can
carry the note that stands above it. Trouble is what a person must be told about a line."""

import difflib
import math
import re

from . import units
from ..i18n import tjoin, tr, trn

VERSIONS = ("2", "3")  # of the language, that are read here
VERSION = VERSIONS[-1]


def either(names):
    """'2 or 3'."""
    said = ""
    for name in names:
        said = tr("{names} or {last}", names=said, last=name) if said else name
    return said


def together(names):
    """'2 and 3'."""
    said = ""
    for name in names:
        said = tr("{names} and {last}", names=said, last=name) if said else name
    return said


FIRST_LINE = either('"partdown %s"' % v for v in VERSIONS)  # no-tr
MAX_TEXT = 2000000  # characters in one file (25,000 points of a skin are 0.6 million)
MAX_WORDS = 400000  # words, numbers and signs in one file (those 25,000 points are 0.2 million)
MAX_NESTING = 40  # brackets in brackets

INCH = 25.4
LB = 453.59237  # g
LBF = 4.4482216152605  # N
DEG_PER_RAD = 180.0 / math.pi

# unit: (its kind, times this makes the language's own unit, degrees in it, grams in it).
# Every other unit is turned into a plain number (mm, N, MPa, s) as it is read.
UNITS = {
    "mm": ("length", 1.0, 0, 0),
    "cm": ("length", 10.0, 0, 0),
    "m": ("length", 1000.0, 0, 0),
    "um": ("length", 0.001, 0, 0),
    "µm": ("length", 0.001, 0, 0),
    "inch": ("length", INCH, 0, 0),
    "inches": ("length", INCH, 0, 0),
    "ft": ("length", 12 * INCH, 0, 0),
    "feet": ("length", 12 * INCH, 0, 0),
    "yd": ("length", 36 * INCH, 0, 0),
    "thou": ("length", INCH / 1000.0, 0, 0),
    "deg": ("angle", 1.0, 1, 0),
    "°": ("angle", 1.0, 1, 0),
    "rad": ("angle", DEG_PER_RAD, 1, 0),
    "g": ("mass", 1.0, 0, 1),
    "kg": ("mass", 1000.0, 0, 1),
    "mg": ("mass", 0.001, 0, 1),
    "lb": ("mass", LB, 0, 1),
    "oz": ("mass", LB / 16.0, 0, 1),
    "N": ("force", 1.0, 0, 0),
    "kN": ("force", 1000.0, 0, 0),
    "lbf": ("force", LBF, 0, 0),
    "kgf": ("force", 9.80665, 0, 0),
    "Nmm": ("torque", 1.0, 0, 0),
    "Nm": ("torque", 1000.0, 0, 0),
    "MPa": ("pressure", 1.0, 0, 0),
    "kPa": ("pressure", 0.001, 0, 0),
    "Pa": ("pressure", 1e-6, 0, 0),
    "GPa": ("pressure", 1000.0, 0, 0),
    "bar": ("pressure", 0.1, 0, 0),
    "psi": ("pressure", LBF / INCH**2, 0, 0),
    "mm2": ("area", 1.0, 0, 0),
    "cm2": ("area", 100.0, 0, 0),
    "m2": ("area", 1e6, 0, 0),
    "inch2": ("area", INCH**2, 0, 0),
    "mm3": ("volume", 1.0, 0, 0),
    "cm3": ("volume", 1000.0, 0, 0),
    "m3": ("volume", 1e9, 0, 0),
    "inch3": ("volume", INCH**3, 0, 0),
    "mL": ("volume", 1000.0, 0, 0),
    "ml": ("volume", 1000.0, 0, 0),
    "L": ("volume", 1e6, 0, 0),
    "fl oz": ("volume", 231 * INCH**3 / 128, 0, 0),
    "g/mm3": ("density", 1.0, 0, 1),
    "g/cm3": ("density", 0.001, 0, 1),
    "kg/m3": ("density", 1e-6, 0, 1),
    "s": ("time", 1.0, 0, 0),
    "ms": ("time", 0.001, 0, 0),
    "min": ("time", 60.0, 0, 0),
    "h": ("time", 3600.0, 0, 0),
    "mm/s": ("speed", 1.0, 0, 0),
    "m/s": ("speed", 1000.0, 0, 0),
    "mm/min": ("speed", 1 / 60.0, 0, 0),
    "m/min": ("speed", 1000 / 60.0, 0, 0),
    "km/h": ("speed", 1000 / 3.6, 0, 0),
    "mm/s2": ("acceleration", 1.0, 0, 0),
    "m/s2": ("acceleration", 1000.0, 0, 0),
    "deg/s": ("spin", 1.0, 1, 0),
    "rad/s": ("spin", DEG_PER_RAD, 1, 0),
    "rpm": ("spin", 6.0, 1, 0),
    "mm3/s": ("flow", 1.0, 0, 0),
    "mL/s": ("flow", 1000.0, 0, 0),
    "L/min": ("flow", 1e6 / 60.0, 0, 0),
    "Nmm/s": ("power", 1.0, 0, 0),
    "W": ("power", 1000.0, 0, 0),
    "kW": ("power", 1e6, 0, 0),
    "Hz": ("frequency", 1.0, 0, 0),
    "°C": ("temperature", 1.0, 0, 0),
    "degC": ("temperature", 1.0, 0, 0),
    "N/mm": ("stiffness", 1.0, 0, 0),
    "N/m": ("stiffness", 0.001, 0, 0),
    "Nmm/deg": ("turnStiffness", 1.0, -1, 0),
    "Nm/deg": ("turnStiffness", 1000.0, -1, 0),
    "Nm/rad": ("turnStiffness", 1000.0 / DEG_PER_RAD, -1, 0),
    "Ns/mm": ("damping", 1.0, 0, 0),
    "Ns/m": ("damping", 0.001, 0, 0),
    "Nmms/deg": ("turnDamping", 1.0, -1, 0),
    "Nms/rad": ("turnDamping", 1000.0 / DEG_PER_RAD, -1, 0),
    "g*mm2": ("inertia", 1.0, 0, 1),
    "kg*m2": ("inertia", 1e9, 0, 1),
    "MPa*s": ("viscosity", 1.0, 0, 0),
    "Pa*s": ("viscosity", 1e-6, 0, 0),
    "g/s": ("massFlow", 1.0, 0, 1),
    "kg/s": ("massFlow", 1000.0, 0, 1),
}
# What the file's numbers are in anyway: `36 * 5 / 360 deg` divides by 360 degrees, while the
# 3/4 of `2 * 3/4 inch` is one number of inches.
OWN_UNITS = {"mm", "deg", "°", "g", "N", "Nmm", "MPa", "s"}


class Trouble(Exception):
    """What a person must know about one line. level: "stop" (this statement cannot be
    converted), "refused" (the whole file cannot be read) or "note"."""

    def __init__(self, reason, line=0, level="stop", meant=None, mesh=False):
        Exception.__init__(self, reason)
        self.reason, self.line, self.level = reason, line, level
        self.meant, self.mesh = meant, mesh

    def at(self, line):
        """Itself, with a line if it has none yet."""
        self.line = self.line or line
        return self


def near(word, known):
    """The known word that was probably meant, or None."""
    known = [str(k) for k in known]
    if word.lower() in known:
        return word.lower()
    found = difflib.get_close_matches(word, known, 1, 0.7)
    return found[0] if found else None


def unknown(said, word, known, line=0, level="stop"):
    """Trouble for a word that is not known: 'Unknown feature "filet". Did you mean "fillet"?'
    said: tr('Unknown feature "{word}".'); the word is put in here."""
    meant = near(word, known)
    said = said.replace("{word}", word[:60])
    if meant:
        said = tjoin(" ", [said, tr('Did you mean "{word}"?', word=meant)])
    return Trouble(said, line, level, meant)


class Word:
    """One word of a file. kind: "num", "str", "name", "op", "line" (a statement ends here;
    its value "open" says that a bracket above was never closed) or "end". unit: the unit
    written behind a number. off: on a line that the file has switched off."""

    __slots__ = ("kind", "value", "unit", "line", "start", "end", "off")

    def __init__(self, kind, value, line, start, end, unit=None, off=False):
        self.kind, self.value, self.unit = kind, value, unit
        self.line, self.start, self.end, self.off = line, start, end, off

    def __repr__(self):
        return "%s %r (line %d)" % (self.kind, self.value, self.line)  # no-tr


class Text:
    """A file cut into words: words, comments {line: text}, alone (the lines that hold only a
    comment), source."""

    def __init__(self, source):
        self.source = source
        self.words, self.comments, self.alone = [], {}, set()


_NUMBER = r"(?:\d+(?:\.(?!\.)\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_UNIT = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
_WORDS = r"""(?P<space>[ \t\f\v\u00a0]+)
      | (?P<comment>//[^\n]*)
      | (?P<line>\n)
      | (?P<num>NUMBER)(?:[ \t]*(?P<unit>UNITS)(?![A-Za-z0-9_]))?
      | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
      | (?P<str>"(?:[^"\\\n]|\\.)*")
      | (?P<op>\.\.|==|<=|>=|[-+*/&=<>:,.~(){}\[\]])""".replace("NUMBER", _NUMBER)
_WORD = re.compile(_WORDS.replace("UNITS", _UNIT), re.VERBOSE)
_WORD_3 = re.compile(_WORDS.replace("(?:[ \\t]*(?P<unit>UNITS)(?![A-Za-z0-9_]))?", ""), re.VERBOSE)
# A line that begins like this is never the inside of a bracket: something above is not closed.
_STARTS = re.compile(
    r"[ \t]*(?:[a-z_][a-z0-9_]*[ \t]*=(?!=)"
    r"|(?:param|let|sketch|frame|use|joint)[ \t]+[a-z_]\w*[ \t]*(?:=(?!=)|:|on\b))"
)
_OFF = re.compile(r"//off[ \t]")
_CLOSES = {")": "(", "]": "[", "}": "{"}


def clean(source):
    """The text with one kind of line end and no byte order mark; refuses what is no text."""
    if len(source) > MAX_TEXT:
        raise Trouble(
            trn(
                "This file is too long: {n} character; {most} are the limit.",
                "This file is too long: {n} characters; {most} are the limit.",
                len(source), most=MAX_TEXT,
            ),
            1,
            "refused",
        )
    if "\0" in source:
        line = source.count("\n", 0, source.index("\0")) + 1
        raise Trouble(tr("This is not a text file: there is a zero byte in it."), line, "refused")
    return source.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def words(source, said="2"):
    """The Text of a cleaned source in this version of the language. Raises Trouble where a character means
    nothing."""
    out = Text(source)
    add = out.words.append
    match = (_WORD if said == "2" else _WORD_3).match
    at, line, length, off = 0, 1, len(source), False
    open_ = []  # the brackets that are open
    begins = True  # nothing but blanks stood on this line yet
    while at < length:
        if len(out.words) > MAX_WORDS:
            raise Trouble(tr("This file has more than {count} words and numbers.", count=MAX_WORDS), line, "refused")
        found = match(source, at)
        if found is None:
            raise _strange(source, at, line)
        kind, end = found.lastgroup, found.end()
        if kind == "space":
            at = end
            continue
        if kind == "comment":
            if begins and _OFF.match(source, at):
                off, at = True, at + 6
                continue
            out.comments[line] = source[at + 2 : end].strip()
            if begins:
                out.alone.add(line)
        elif kind == "line":
            inside = open_ and open_[-1] != "{"
            if inside and _STARTS.match(source, end):
                while open_ and open_[-1] != "{":
                    open_.pop()
                add(Word("line", "open", line, at, at, off=off))
            elif not inside:
                add(Word("line", "", line, at, at, off=off))
            line += 1
            begins, off, at = True, False, end
            continue
        elif kind in ("num", "unit"):
            unit = found.groupdict().get("unit")
            if said != "2":  # (any combination of units: units.py)
                unit, end = units.read(source, end)
            add(Word("num", float(found.group("num")), line, at, end, unit, off))
        elif kind == "op":
            value = found.group()
            if value in "([{":
                open_.append(value)
                if len(open_) > MAX_NESTING:
                    raise Trouble(
                        tr("There are more than {count} brackets inside brackets.", count=MAX_NESTING), line, "refused"
                    )
            elif value in _CLOSES:
                while value == "}" and open_ and open_[-1] != "{":
                    open_.pop()
                if open_ and open_[-1] == _CLOSES[value]:
                    open_.pop()
            add(Word("op", value, line, at, end, off=off))
        elif kind == "str":
            add(Word("str", re.sub(r"\\(.)", r"\1", found.group()[1:-1]), line, at, end, off=off))
        else:
            add(Word("name", found.group(), line, at, end, off=off))
        begins, at = False, end
    add(Word("line", "", line, length, length))
    add(Word("end", "", line, length, length))
    return out


def _strange(source, at, line):
    if source[at] == '"':
        return Trouble(tr('This text has no closing ".'), line, "refused")
    return Trouble(tr("This character means nothing here: {sign}", sign=source[at]), line, "refused")


def version(source):
    """The version of the language when a text is Partdown (its first line that is not empty
    and no comment says so), else None. Only the beginning is looked at."""
    for row in str(source)[:20000].lstrip("\ufeff").splitlines():
        row = row.split("//")[0].strip()
        if row:
            said = re.match(r"partdown[ \t]+(\w+(?:\.\w+)*)$", row)
            return said.group(1) if said else None
    return None
