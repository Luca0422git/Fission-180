# SPDX-License-Identifier: LGPL-2.1-or-later
"""SAT files (ACIS text), read and written, for bodies with flat faces only. No FreeCAD, no Qt.
Unit tested (test_sat_core.py).

ACIS is a closed kernel. What is openly described (the ezdxf project's documentation of the
records in a DXF's 3D solids, MIT license) is the structure of a body (lumps, shells, faces,
loops, coedges, edges, vertices), the header, planes and straight lines. How curved surfaces are
written is not, so a body that has one is refused with the reason, never guessed at.

    read_sat(text)        [{"shells": [[face, ...], ...]}], a face is its loops, a loop its
                          corners in order (mm), the first loop the outside
    sat_text(bodies)      the same kind of bodies written as version 7.0, the version every
                          program that takes SAT reads
"""

import re
import time
from .i18n import tjoin, tr

MM = 1.0
END = "End-of-ACIS-data"
NOT_SAT = tr("this is not a SAT file")
MOST = 2000000


class SatError(ValueError):
    """The file cannot be read or written; the text says why."""


def curved_in(what):
    return tr("It has curved faces ({what}). Only SAT bodies with flat faces can be read: how the others are "
              "written is not published. Save the part as STEP in the other program.", what=what)


def curved_out(body):
    return tr("{body} has curved faces or edges. SAT can only be written for bodies with flat faces: how the "
              "others are written is not published. Export STEP instead: it keeps the curves exact.", body=body)


# ------------------------------------------------------------------------------------ reading
_WORD = re.compile(r"\s*(?:@(\d+) |([^\s]+))")


def _records(text):
    """[[word, ...]] of the records after the header, each ended by #. A text ("@7 unknown") is
    one word, whatever is in it."""
    records, words, pos = [], [], 0
    while True:
        match = _WORD.match(text, pos)
        if match is None:
            break
        pos = match.end()
        if match.group(1):
            size = int(match.group(1))
            words.append("@" + text[pos : pos + size])
            pos += size
            continue
        word = match.group(2)
        if not words and word.startswith("End-of-"):
            return records
        if word == "#":
            records.append(words)
            words = []
            if len(records) > MOST:
                raise SatError(tr("it is too big to be read"))
        else:
            words.append(word)
    raise SatError(tr("the file stops early"))


class _File:
    def __init__(self, text):
        lines = text.lstrip("\ufeff").replace("\r", "").split("\n", 3)
        try:
            self.version = int(lines[0].split()[0])
            self.mm = float(lines[2].split()[0])
            rest = lines[3]
        except (IndexError, ValueError):
            raise SatError(NOT_SAT)
        if not 100 <= self.version <= 40000:
            raise SatError(NOT_SAT)
        if self.mm <= 0:  # (-1: the unit is not said)
            self.mm = MM
        self.records = []
        for words in _records(rest):
            if words and re.fullmatch(r"-\d+", words[0]):  # (a record that says its number)
                words = words[1:]
            if not words:
                raise SatError(tr("the file is damaged (an empty record)"))
            self.records.append(words)

    def kind(self, number):
        return self.records[number][0]

    def links(self, number, want):
        """The numbers of the records this one names, after its attributes (and, since 7.0, its
        pattern)."""
        words = self.records[number]
        found = [int(w[1:]) for w in words[1:] if re.fullmatch(r"\$-?\d+", w)]
        found = found[2 if self.version >= 700 else 1 :]
        if len(found) < want:
            raise SatError(tr("the file is damaged (record {number})", number=number,))
        for n in found:
            if n >= len(self.records):
                raise SatError(tr("the file is damaged (record {number} names one that is not there)", number=number,))
        return found

    def numbers(self, number, count):
        """The first `count` numbers of a point's, plane's or transform's own data."""
        words = self.records[number]
        last = max([i for i, w in enumerate(words) if w.startswith("$")] or [0])
        if self.version >= 700 and last == 1:
            last += 1  # (no pattern: a number that is no part of the data comes first)
        try:
            return [float(w) for w in words[last + 1 : last + 1 + count]]
        except ValueError:
            raise SatError(tr("the file is damaged (record {number})", number=number,))

    def chain(self, first, kind):
        """A record and the ones after it (each names its next first)."""
        seen = {}  # (a dict keeps their order)
        while first >= 0:
            if first in seen or self.kind(first) != kind:
                raise SatError(tr("the file is damaged (its {records})", records=kind + "s"))
            seen[first] = True
            first = self.links(first, 1)[0]
        return list(seen)


def _placed(f, body, point):
    if body is None:
        return tuple(v * f.mm for v in point)
    m, scale = body
    return tuple(
        (sum(point[i] * m[3 * i + k] for i in range(3)) * scale + m[9 + k]) * f.mm for k in range(3)
    )


def read_sat(text):
    """The bodies of a SAT file (see the module). Raises SatError with the reason."""
    f = _File(text)
    curved = sorted(
        {
            w[0].rsplit("-", 1)[0]
            for w in f.records
            if w[0].endswith("-surface") and w[0] != "plane-surface"
        }
    )
    if curved:
        names = {"cone": tr("cylinders or cones"), "sphere": tr("spheres"), "torus": tr("tori")}
        names["spline"] = tr("free forms")
        raise SatError(curved_in(tjoin(", ", [names.get(c, c) for c in curved])))
    found = []
    for number, words in enumerate(f.records):
        if words[0] != "body":
            continue
        lump, _wire, transform = f.links(number, 3)[:3]
        place = None
        if transform >= 0:
            data = f.numbers(transform, 13)
            if len(data) < 12:
                raise SatError(tr("the file is damaged (a body's place)"))
            place = data[:12], (data[12] if len(data) > 12 else 1.0) or 1.0
        shells = []
        for piece in f.chain(lump, "lump"):
            for shell in f.chain(f.links(piece, 2)[1], "shell"):
                faces = _faces(f, shell, place)
                if faces:
                    shells.append((piece, faces))
        for piece in sorted({p for p, _s in shells}):  # (each lump is a solid of its own)
            found.append({"shells": [s for p, s in shells if p == piece]})
    if not found:
        raise SatError(tr("it holds no body with faces"))
    return found


def _faces(f, shell, place):
    _next, sub, first = f.links(shell, 3)[:3]
    if sub >= 0:
        raise SatError(tr("its faces are grouped in a way that is not published (subshells)"))
    faces = []
    for face in f.chain(first, "face"):
        loops = []
        for loop in f.chain(f.links(face, 2)[1], "loop"):
            start = f.links(loop, 2)[1]
            corners, at, steps = [], start, 0
            while at >= 0:
                if f.kind(at) not in ("coedge", "tcoedge") or steps > len(f.records):
                    raise SatError(tr("the file is damaged (a face's edges)"))
                links = f.links(at, 5)
                edge = links[3]
                a, b, _coedge, curve = f.links(edge, 4)[:4]
                if curve >= 0 and f.kind(curve) != "straight-curve":
                    raise SatError(curved_in(tr("curved edges")))
                backwards = "reversed" in f.records[at]
                corners.append(_point(f, b if backwards else a, place))
                at, steps = links[0], steps + 1
                if at == start:
                    break
            if len(corners) >= 3:
                loops.append(corners)
        if loops:
            loops.sort(key=lambda c: -_area(c))
            faces.append(loops)
    return faces


def _point(f, vertex, place):
    point = f.links(vertex, 2)[1]
    data = f.numbers(point, 3)
    if len(data) != 3:
        raise SatError(tr("the file is damaged (a point)"))
    return _placed(f, place, data)


def newell(corners):
    """The normal of a loop, as long as twice its area."""
    n = [0.0, 0.0, 0.0]
    x0, y0, z0 = corners[0]
    for (ax, ay, az), (bx, by, bz) in zip(corners, corners[1:] + corners[:1]):
        ax, ay, az, bx, by, bz = ax - x0, ay - y0, az - z0, bx - x0, by - y0, bz - z0
        n[0] += ay * bz - az * by
        n[1] += az * bx - ax * bz
        n[2] += ax * by - ay * bx
    return tuple(n)


def _area(corners):
    return 0.5 * sum(v * v for v in newell(corners)) ** 0.5


# ------------------------------------------------------------------------------------ writing
def _f(value):
    text = "%.15g" % value
    return "0" if text == "-0" else text


def _three(v):
    return " ".join(_f(x) for x in v)


def _unit(v):
    size = sum(x * x for x in v) ** 0.5
    if size <= 0:
        raise SatError(tr("A face or edge has no size."))
    return tuple(x / size for x in v)


def sat_text(bodies, when=None):
    """The text of a SAT file (version 7.0, mm) of bodies: each a list of shells of faces of
    loops of corners. The outer loop of a face runs anticlockwise seen from outside, its holes
    clockwise."""
    records = []

    def add(name):
        records.append([name])
        return len(records) - 1

    def fill(number, data):
        records[number].append(data)

    if not bodies:
        raise SatError(tr("There is nothing to export."))
    for body in bodies:
        me, lump = add("body"), add("lump")
        fill(me, "$%d $-1 $-1" % lump)
        shells = [add("shell") for _ in body["shells"]]
        fill(lump, "$-1 $%d $%d" % (shells[0], me))
        for index, (shell, faces) in enumerate(zip(shells, body["shells"])):
            after = shells[index + 1] if index + 1 < len(shells) else -1
            _write_shell(add, fill, shell, after, lump, faces)
    date = time.asctime(when or time.localtime())  # (strftime's days and months are the computer's language)
    maker, kernel = "Fission 180", "ACIS 32.0 NT"
    lines = [
        "700 0 %d 0 " % len(bodies),
        "@%d %s @%d %s @%d %s " % (len(maker), maker, len(kernel), kernel, len(date), date),
        "1 9.9999999999999995e-007 1e-010 ",
    ]
    lines += ["%s $-1 -1 $-1 %s #" % (name, data) for name, data in records]
    return "\n".join(lines) + "\n" + END + " \n"


def _write_shell(add, fill, shell, after, lump, faces):
    corners, edges, pairs = {}, {}, {}

    def key(p):
        return tuple(round(v, 6) + 0.0 for v in p)

    numbers = [add("face") for _ in faces]
    fill(shell, "$%d $-1 $%d $-1 $%d" % (after, numbers[0], lump))
    for index, (face, loops) in enumerate(zip(numbers, faces)):
        normal = _unit(newell(loops[0]))
        own = [add("loop") for _ in loops]
        plane = add("plane-surface")
        first = loops[0]
        along = _unit([b - a for a, b in zip(first[0], first[1])])
        fill(plane, "%s %s %s forward_v I I I I" % (_three(first[0]), _three(normal), _three(along)))  # no-tr
        beside = numbers[index + 1] if index + 1 < len(numbers) else -1
        fill(face, "$%d $%d $%d $-1 $%d forward single" % (beside, own[0], shell, plane))  # no-tr
        for place, (loop, points) in enumerate(zip(own, loops)):
            coedges = [add("coedge") for _ in points]
            next_loop = own[place + 1] if place + 1 < len(own) else -1
            fill(loop, "$%d $%d $%d" % (next_loop, coedges[0], face))
            for i, coedge in enumerate(coedges):
                a, b = points[i], points[(i + 1) % len(points)]
                ka, kb = key(a), key(b)
                backwards = (kb, ka) in edges and (ka, kb) not in edges
                name = (kb, ka) if backwards else (ka, kb)
                if name not in edges:
                    edges[name] = add("edge")
                    for k, p in ((ka, a), (kb, b)):
                        if k not in corners:
                            corners[k] = add("vertex"), edges[name], p
                    line = add("straight-curve")
                    step = [q - p for p, q in zip(a, b)]
                    fill(line, "%s %s I I" % (_three(a), _three(_unit(step))))
                    size = sum(v * v for v in step) ** 0.5
                    ends = corners[ka][0], corners[kb][0]
                    fill(
                        edges[name],
                        "$%d 0 $%d %s $%d $%d forward @7 unknown"  # no-tr
                        % (ends[0], ends[1], _f(size), coedge, line),
                    )
                pairs.setdefault(name, []).append(
                    (coedge, coedges[(i + 1) % len(coedges)], coedges[i - 1], backwards, loop)
                )
    for name, found in pairs.items():
        if len(found) != 2 or found[0][3] == found[1][3]:
            raise SatError(tr("The body is not closed, or faces meet along one edge more than twice."))
        for (coedge, following, before, backwards, loop), other in zip(found, found[::-1]):
            fill(
                coedge,
                "$%d $%d $%d $%d %s $%d $-1"
                % (
                    following,
                    before,
                    other[0],
                    edges[name],
                    "reversed" if backwards else "forward",
                    loop,
                ),
            )
    for number, edge, p in corners.values():
        point = add("point")
        fill(number, "$%d $%d" % (edge, point))
        fill(point, _three(p))
