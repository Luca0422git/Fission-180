# SPDX-License-Identifier: LGPL-2.1-or-later
"""DXF files read for Insert DXF (no FreeCAD, no Qt; unit tested, test_dxf_read_core.py).

FreeCAD's own reader (its compiled part) puts what AutoCAD mirrored on the wrong side (it does not
look at an entity's extrusion direction), brings every block in twice (once as it is defined, at the
origin), leaves out blocks without a name of their own ("*U7": every dynamic block) and all but the
first of a block array, and refuses files with a DOS code page (parity round, 2026-12-22). So a DXF
is read here, and by FreeCAD only when this reader cannot make sense of it.

    read(data)   Drawing: .curves [(layer, curve)], .counts {entity: how many}, .unsupported,
                 .lines [the line type of each curve], .layers {NAME: Entity}, .dashed {NAME: is it}

A curve is in the file's own numbers, one of
    ("line", p, q)
    ("conic", centre, u, v, t0, t1)              centre + u cos t + v sin t (circle, ellipse, arcs)
    ("spline", degree, knots, poles, weights)    weights None when they are all alike
    ("through", points)                          a spline of which only its fit points are known
Written from Autodesk's published DXF Reference."""

import math
import re
import struct
from .i18n import tr

BINARY = b"AutoCAD Binary DXF\r\n\x1a\x00"
FULL = 2.0 * math.pi
DEEPEST = 32
MOST = 2000000  # curves (blocks in blocks in blocks...)
CURVES = ("LINE", "CIRCLE", "ARC", "ELLIPSE", "LWPOLYLINE", "POLYLINE", "SPLINE")
SILENT = ("VIEWPORT", "SEQEND", "VERTEX", "ATTDEF", "ENDBLK", "ENDSEC")
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0, 0.0))


class DxfError(ValueError):
    """The file is no DXF, or damaged."""


class Entity:
    __slots__ = ("kind", "tags", "parts")

    def __init__(self, kind):
        self.kind, self.tags, self.parts = kind, [], []

    def get(self, code, default=None):
        for c, value in self.tags:
            if c == code:
                return value
        return default

    def number(self, code, default=0.0):
        value = self.get(code)
        return default if value is None else _number(value)

    def flags(self, code):
        return int(self.number(code, 0))

    def every(self, code):
        return [_number(v) for c, v in self.tags if c == code]

    def point(self, code, default=(0.0, 0.0, 0.0)):
        if self.get(code) is None:
            return default
        return (self.number(code), self.number(code + 10), self.number(code + 20))

    def points(self, code):
        found = []
        for c, value in self.tags:
            if c == code:
                found.append([_number(value), 0.0, 0.0])
            elif found and c in (code + 10, code + 20):
                found[-1][(c - code) // 10] = _number(value)
        return [tuple(p) for p in found]


def _plain(text):
    """A name with the letters that it writes as \\U+00E9."""
    return _ESCAPE.sub(lambda c: chr(int(c.group(1), 16)), str(text))


def _number(value):
    try:
        found = float(value)
    except ValueError:
        raise DxfError(tr("a number cannot be read ({text})", text=str(value)[:20]))
    if not math.isfinite(found):
        raise DxfError(tr("a number cannot be read ({text})", text=value))
    return found


# -- vectors and frames ------------------------------------------------------------------------
def _add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


def _times(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a):
    size = math.sqrt(_dot(a, a))
    return _times(a, 1.0 / size) if size > 1e-12 else (0.0, 0.0, 1.0)


def object_axes(normal):
    """The axes (x, y, z) of an entity's own coordinates (the DXF Reference's "arbitrary axis
    algorithm"); a normal of (0, 0, -1) is what Mirror leaves behind."""
    z = _unit(normal)
    if abs(z[0]) < 1.0 / 64.0 and abs(z[1]) < 1.0 / 64.0:
        x = _unit(_cross((0.0, 1.0, 0.0), z))
    else:
        x = _unit(_cross((0.0, 0.0, 1.0), z))
    return x, _unit(_cross(z, x)), z


def _way(m, v):
    """A direction through a transform (three axes and an origin)."""
    return _add(_add(_times(m[0], v[0]), m[1], v[1]), m[2], v[2])


def _at(m, p):
    return _add(_way(m, p), m[3])


def _both(m, n):
    """First n, then m."""
    return (_way(m, n[0]), _way(m, n[1]), _way(m, n[2]), _at(m, n[3]))


# -- the file as pairs -------------------------------------------------------------------------
_CODEPAGE = re.compile(rb"\$DWGCODEPAGE\s+3\s+([\w-]+)")
_VERSION = re.compile(rb"\$ACADVER\s+1\s+AC(\d+)")
_ESCAPE = re.compile(r"\\U\+([0-9A-Fa-f]{4})")


def _encoding(head):
    version = _VERSION.search(head)
    if version and int(version.group(1)) >= 1021:
        return "utf-8"
    page = _CODEPAGE.search(head)
    name = page.group(1).decode("ascii").lower() if page else ""
    match = re.fullmatch(r"(?:ansi_|dos|cp)?(\d+)", name)
    try:
        encoding = "cp" + match.group(1) if match else "cp1252"
        "".encode(encoding)
        return encoding
    except LookupError:
        return "cp1252"


def pairs(data):
    """[(code, value)] of a DXF's bytes, text or binary."""
    if data.startswith(BINARY):
        return _binary_pairs(data)
    if b"SECTION" not in data[:200000]:
        raise DxfError(tr("this is not a DXF file"))
    head = data[:100000]
    lines = data.decode(_encoding(head), "replace").lstrip("\ufeff").splitlines()
    found = []
    for i in range(0, len(lines) - 1, 2):
        try:
            code = int(lines[i])
        except ValueError:
            if found and found[-1] == (0, "EOF"):
                break
            raise DxfError(tr("line {number} is no DXF", number=i + 1))
        value = lines[i + 1]
        found.append((code, value.strip() if code != 1 else value))
        if code == 0 and found[-1][1] == "EOF":
            break
    return _whole(found)


def _whole(found):
    """The pairs of a file that has its end; one cut off is never taken for a smaller drawing."""
    if not found or found[-1] != (0, "EOF"):
        raise DxfError(tr("the file stops early"))
    return found


def _binary_kind(code):
    if code == 1004 or 310 <= code <= 319:
        return "chunk"
    if 10 <= code <= 59 or 110 <= code <= 149 or 210 <= code <= 239 or 460 <= code <= 469:
        return "<d"
    if 1010 <= code <= 1059:
        return "<d"
    if 290 <= code <= 299:
        return "<B"
    if 90 <= code <= 99 or 420 <= code <= 429 or 440 <= code <= 459 or code == 1071:
        return "<i"
    if 160 <= code <= 169:
        return "<q"
    if 60 <= code <= 79 or 170 <= code <= 179 or 270 <= code <= 289:
        return "<h"
    if 370 <= code <= 389 or 400 <= code <= 409 or 1060 <= code <= 1070:
        return "<h"
    return "text"


def _binary_pairs(data):
    pos = len(BINARY)
    wide = data[pos : pos + 2] == b"\0\0" and data[pos + 2 : pos + 3] != b"\0"  # (since R13)
    encoding = "cp1252"
    found = []
    try:
        while pos < len(data):
            if wide:
                code, pos = struct.unpack_from("<H", data, pos)[0], pos + 2
            else:
                code, pos = data[pos], pos + 1
                if code == 255:
                    code, pos = struct.unpack_from("<H", data, pos)[0], pos + 2
            kind = _binary_kind(code)
            if kind == "text":
                end = data.index(b"\0", pos)
                value, pos = data[pos:end].decode(encoding, "replace"), end + 1
            elif kind == "chunk":
                value, pos = "", pos + 1 + data[pos]
            else:
                value, pos = struct.unpack_from(kind, data, pos)[0], pos + struct.calcsize(kind)
            found.append((code, value))
            if code == 0 and value == "EOF":
                break
            if code == 1 and len(found) > 1 and found[-2] == (9, "$ACADVER") and value >= "AC1021":
                encoding = "utf-8"
    except (struct.error, ValueError, IndexError):
        raise DxfError(tr("the file stops early"))
    return _whole(found)


# -- entities ----------------------------------------------------------------------------------
class Drawing:
    def __init__(self):
        self.header = {}  # variable -> its first value
        self.blocks = {}  # name -> (base point, [Entity])
        self.entities = []
        self.curves = []
        self.lines = []  # the name of the line type of each curve, in capitals
        self.layers = {}  # name in capitals -> its Entity: 62 below 0 is off, 70 & 1 is frozen
        self.dashed = {}  # name of a line type in capitals -> does it have gaps
        self.counts = {}
        self.unsupported = {}

    def unit_code(self):
        """The $INSUNITS number (None when the file has none)."""
        try:
            return int(self.header["$INSUNITS"])
        except (KeyError, ValueError):
            return None

    # -- the sections
    def _load(self, tags):
        section, variable, entity, block = None, None, None, None
        waiting = None  # a POLYLINE or INSERT whose VERTEX or ATTRIB entities follow
        naming = False
        self._rows = []  # of the tables of layers and line types
        for code, value in tags:
            if code == 0:
                entity = None
                if value == "SECTION":
                    naming, section, block = True, None, None
                    continue
                if value == "ENDSEC":
                    section, waiting = None, None
                    continue
                if section == "BLOCKS" and value == "BLOCK":
                    entity = block = Entity("BLOCK")
                    waiting = None
                    continue
                if section == "BLOCKS" and value == "ENDBLK":
                    if block is not None:
                        name = str(block.get(2, "")).upper()
                        self.blocks[name] = (block.point(10), block.parts)
                    block = waiting = None
                    continue
                if section == "TABLES" and value in ("LAYER", "LTYPE"):
                    entity = Entity(value)
                    self._rows.append(entity)
                    continue
                if section not in ("BLOCKS", "ENTITIES"):
                    continue
                entity = Entity(value)
                if waiting is not None and value in ("VERTEX", "ATTRIB"):
                    waiting.parts.append(entity)
                    continue
                if value == "SEQEND":
                    waiting = None
                    continue
                waiting = entity if value in ("POLYLINE", "INSERT") else None
                if section == "ENTITIES":
                    self.entities.append(entity)
                elif block is not None:
                    block.parts.append(entity)
            elif naming and code == 2:
                section, naming = value, False
            elif section == "HEADER":
                if code == 9:
                    variable = value
                elif variable is not None:
                    self.header.setdefault(variable, value)
            elif entity is not None:
                entity.tags.append((code, value))

        for row in self._rows:
            name = _plain(row.get(2, "")).upper()
            if row.kind == "LAYER":
                self.layers[name] = row
            else:
                self.dashed[name] = any(_number(v) for code, v in row.tags if code == 49)

    def line_of(self, entity, layer, block):
        """The line type of an entity on a layer, in a block that has the line type `block`."""
        name = _plain(entity.get(6, "BYLAYER") or "BYLAYER").upper()
        if name == "BYBLOCK":
            return block
        if name == "BYLAYER":
            row = self.layers.get(layer.upper())
            name = _plain(row.get(6, "") or "").upper() if row is not None else ""
        return name or "CONTINUOUS"

    # -- what stands in the drawing
    def _take(self):
        model = [e for e in self.entities if not e.flags(67)]
        for entity in model or self.entities:  # (a sheet's own things only when that is all)
            self._place(entity, IDENTITY, None, 0)

    def _count(self, where, kind):
        where[kind] = where.get(kind, 0) + 1

    def _place(self, entity, m, layer, depth, line="CONTINUOUS"):
        kind = entity.kind
        if entity.flags(60) == 1:  # (invisible)
            return
        own = _plain(entity.get(8, "0") or "0")
        if layer is not None and own == "0":  # (in a block: the layer the block is put on)
            own = layer
        line = self.line_of(entity, own, line)
        if kind == "INSERT":
            self._insert(entity, m, own, depth, line)
        elif kind in CURVES:
            self._count(self.counts, kind)
            for curve in CURVE_OF[kind](entity) or []:
                moved = _moved(curve, m)
                if moved is not None:
                    self.curves.append((own, moved))
                    self.lines.append(line)
            if len(self.curves) > MOST:
                raise DxfError(tr("it holds more than {most} curves", most=MOST))
            if kind == "POLYLINE" and entity.flags(70) & 80:
                self._count(self.unsupported, "MESH")
        elif kind in ("TEXT", "MTEXT", "ATTRIB", "DIMENSION", "LEADER", "MLEADER", "MULTILEADER"):
            self._count(self.counts, "MLEADER" if kind == "MULTILEADER" else kind)
        elif kind in ("POINT", "TOLERANCE"):
            self._count(self.counts, kind)
        elif kind not in SILENT:
            self._count(self.unsupported, kind)

    def _insert(self, entity, m, layer, depth, line):
        for attribute in entity.parts:
            if attribute.kind == "ATTRIB" and not attribute.flags(70) & 1:
                self._count(self.counts, "ATTRIB")
        name = str(entity.get(2, "")).upper()
        base, inside = self.blocks.get(name, ((0.0, 0.0, 0.0), None))
        if inside is None:
            self._count(self.unsupported, "INSERT")  # (a block, or a file, that is not here)
            return
        if depth > DEEPEST:
            raise DxfError(tr("its blocks are in each other without an end"))
        x, y, z = object_axes(entity.point(210, (0.0, 0.0, 1.0)))
        frame = (x, y, z, (0.0, 0.0, 0.0))
        turn = math.radians(entity.number(50))
        c, s = math.cos(turn), math.sin(turn)
        along, up = (c, s, 0.0), (-s, c, 0.0)
        size = [entity.number(k, 1.0) or 1.0 for k in (41, 42, 43)]
        corner = entity.point(10)
        columns, rows = max(1, entity.flags(70)), max(1, entity.flags(71))
        for row in range(rows):
            for column in range(columns):
                at = _add(corner, along, column * entity.number(44))
                at = _add(at, up, row * entity.number(45))
                own = (
                    _times(along, size[0]),
                    _times(up, size[1]),
                    (0.0, 0.0, size[2]),
                    at,
                )
                place = _both(m, _both(frame, own))
                place = _both(place, IDENTITY[:3] + (_times(base, -1.0),))
                for child in inside:
                    self._place(child, place, layer, depth + 1, line)


def _moved(curve, m):
    kind = curve[0]
    if kind == "line":
        a, b = _at(m, curve[1]), _at(m, curve[2])
        return ("line", a, b) if max(abs(p - q) for p, q in zip(a, b)) > 1e-9 else None
    if kind == "conic":
        _k, centre, u, v, t0, t1 = curve
        return ("conic", _at(m, centre), _way(m, u), _way(m, v), t0, t1)
    if kind == "spline":
        _k, degree, knots, poles, weights = curve
        return ("spline", degree, knots, [_at(m, p) for p in poles], weights)
    return ("through", [_at(m, p) for p in curve[1]])


def _frame_of(entity):
    return object_axes(entity.point(210, (0.0, 0.0, 1.0))) + ((0.0, 0.0, 0.0),)


def _line(entity):
    return [("line", entity.point(10), entity.point(11))]


def _circle(entity):
    frame = _frame_of(entity)
    r = entity.number(40)
    if r <= 0:
        return []
    t0, t1 = 0.0, FULL
    if entity.kind == "ARC":
        t0, t1 = math.radians(entity.number(50)), math.radians(entity.number(51))
        t1 = t0 + ((t1 - t0) % FULL or FULL)
    u, v = _times(frame[0], r), _times(frame[1], r)
    return [("conic", _at(frame, entity.point(10)), u, v, t0, t1)]


def _ellipse(entity):
    u = entity.point(11)
    v = _times(_cross(_unit(entity.point(210, (0.0, 0.0, 1.0))), u), entity.number(40, 1.0))
    if _dot(u, u) < 1e-18 or _dot(v, v) < 1e-24:
        return []
    t0, t1 = entity.number(41, 0.0), entity.number(42, FULL)
    if abs(t1 - t0) < FULL - 1e-9:
        t1 = t0 + ((t1 - t0) % FULL or FULL)
    return [("conic", entity.point(10), u, v, t0, t1)]


def _path(corners, closed, frame):
    """The lines and arcs of a polyline: corners [(x, y, z, bulge)] in its own coordinates."""
    out = []
    if closed:
        corners = corners + corners[:1]
    for (ax, ay, az, bulge), (bx, by, bz, _b) in zip(corners, corners[1:]):
        dx, dy = bx - ax, by - ay
        if math.hypot(dx, dy) < 1e-12 and abs(bz - az) < 1e-12:
            continue
        a, b = (ax, ay, az), (bx, by, bz)
        if abs(bulge) < 1e-12:
            out.append(("line", _at(frame, a), _at(frame, b)))
            continue
        # (the bulge is the tangent of a quarter of the arc's angle, positive to the left)
        k = (1.0 / bulge - bulge) / 4.0
        cx, cy = (ax + bx) / 2.0 - k * dy, (ay + by) / 2.0 + k * dx
        r = math.hypot(ax - cx, ay - cy)
        start, end = math.atan2(ay - cy, ax - cx), math.atan2(by - cy, bx - cx)
        if bulge < 0:
            start, end = end, start
        end = start + ((end - start) % FULL or FULL)
        u, v = _times(frame[0], r), _times(frame[1], r)
        out.append(("conic", _at(frame, (cx, cy, az)), u, v, start, end))
    return out


def _lwpolyline(entity):
    height = entity.number(38)
    corners = []
    for code, value in entity.tags:
        if code == 10:
            corners.append([_number(value), 0.0, height, 0.0])
        elif corners and code == 20:
            corners[-1][1] = _number(value)
        elif corners and code == 42:
            corners[-1][3] = _number(value)
    return _path([tuple(c) for c in corners], bool(entity.flags(70) & 1), _frame_of(entity))


def _polyline(entity):
    flags = entity.flags(70)
    if flags & 80:  # (a mesh of faces, no curve)
        return []
    corners = []
    for vertex in entity.parts:
        if vertex.kind != "VERTEX" or vertex.flags(70) & 16:  # (16: a point of a spline's frame)
            continue
        corners.append(vertex.point(10) + (0.0 if flags & 8 else vertex.number(42),))
    frame = IDENTITY if flags & 8 else _frame_of(entity)
    if not flags & 8:  # (a flat one is all at the height of its own point)
        height = entity.number(30)
        corners = [(x, y, height, b) for x, y, _z, b in corners]
    return _path(corners, bool(flags & 1), frame)


def _spline(entity):
    degree = entity.flags(71) or 3
    knots, poles, weights = entity.every(40), entity.points(10), entity.every(41)
    if len(poles) >= 2 and len(knots) == len(poles) + degree + 1:
        if len(weights) != len(poles) or max(weights) - min(weights) < 1e-12 or min(weights) <= 0:
            weights = None
        return [("spline", degree, knots, poles, weights)]
    through = entity.points(11)
    if len(through) >= 2:
        return [("through", through)]
    raise DxfError(tr("a spline is not complete"))


CURVE_OF = {
    "LINE": _line,
    "CIRCLE": _circle,
    "ARC": _circle,
    "ELLIPSE": _ellipse,
    "LWPOLYLINE": _lwpolyline,
    "POLYLINE": _polyline,
    "SPLINE": _spline,
}


def read(data):
    """The Drawing of a DXF's bytes. DxfError when it is none, or damaged."""
    drawing = Drawing()
    drawing._load(pairs(data))
    drawing._take()
    return drawing


def main_axes(u, v):
    """(long half axis, short half axis, shift): the ellipse c + u cos t + v sin t is
    c + long cos(t - shift) + short sin(t - shift), the two at right angles."""
    shift = 0.5 * math.atan2(2.0 * _dot(u, v), _dot(u, u) - _dot(v, v))
    c, s = math.cos(shift), math.sin(shift)
    a, b = _add(_times(u, c), v, s), _add(_times(v, c), u, -s)
    if _dot(b, b) > _dot(a, a) * (1.0 + 1e-12):
        a, b, shift = b, _times(a, -1.0), shift + math.pi / 2.0
    return a, b, shift
