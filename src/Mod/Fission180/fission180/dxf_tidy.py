# SPDX-License-Identifier: LGPL-2.1-or-later
"""What FreeCAD's DXF reader gets wrong, put right in the file's text before it reads it
(2026-12-22; the reader is C++, so a patch release cannot change it). No FreeCAD import.

  part of an ellipse   it draws the whole ellipse: written as a (rational) spline, exactly
  mirrored entities    AutoCAD's MIRROR leaves arcs, circles, polylines and blocks with the
                       extrusion direction (0, 0, -1), whose X runs the other way. The reader
                       does not look at it: they came in on the wrong side
  a block's base point it is left out: the block stood that far off
  a block in rows and columns (MINSERT)   only the first one came in

tidy(text) gives the text to read, or None when nothing had to change.
"""

import math

KEPT = ("8", "62", "6", "60", "67")  # layer, colour, line type, hidden, paper space
MAX_COPIES = 10000


def _number(entity, code, default=0.0):
    for c, v in entity:
        if c == code:
            try:
                return float(v)
            except ValueError:
                return default
    return default


def _text(entity, code):
    return next((v.strip() for c, v in entity if c == code), "")


def _put(entity, code, value):
    """The entity with `code` set to `value` (added when it is not there)."""
    text = repr(float(value))
    if any(c == code for c, _v in entity):
        return [(c, text if c == code else v) for c, v in entity]
    return entity + [(code, text)]


def _without(entity, codes):
    return [(c, v) for c, v in entity if c not in codes]


def _mirrored(entity):
    """Its extrusion direction is (0, 0, -1): its own X runs against the drawing's."""
    return (
        _number(entity, "230", 1.0) < -0.999999
        and abs(_number(entity, "210")) < 1e-6
        and abs(_number(entity, "220")) < 1e-6
    )


_UP = ("210", "220", "230")


def _negated(entity, codes):
    out = []
    for c, v in entity:
        if c in codes:
            try:
                v = repr(-float(v))
            except ValueError:
                pass
        out.append((c, v))
    return out


def _ellipse(entity):
    """[entity] of an ELLIPSE: itself when it goes all the way round, else a SPLINE."""
    start, end = _number(entity, "41"), _number(entity, "42", 2 * math.pi)
    span = (end - start) % (2 * math.pi)
    if span < 1e-9 or 2 * math.pi - span < 1e-9:
        return None
    centre = [_number(entity, c) for c in ("10", "20", "30")]
    major = [_number(entity, c) for c in ("11", "21", "31")]
    normal = [_number(entity, c, d) for c, d in zip(_UP, (0.0, 0.0, 1.0))]
    size = math.sqrt(sum(n * n for n in normal)) or 1.0
    normal = [n / size for n in normal]
    ratio = _number(entity, "40", 1.0)
    minor = [
        ratio * (normal[1] * major[2] - normal[2] * major[1]),
        ratio * (normal[2] * major[0] - normal[0] * major[2]),
        ratio * (normal[0] * major[1] - normal[1] * major[0]),
    ]
    pieces = max(1, math.ceil(span / (math.pi / 2) - 1e-9))
    half = span / pieces / 2
    weight = math.cos(half)

    def at(angle, stretch=1.0):
        a, b = math.cos(angle) * stretch, math.sin(angle) * stretch
        return [c + a * x + b * y for c, x, y in zip(centre, major, minor)]

    poles, weights = [at(start)], [1.0]
    knots = [0.0, 0.0, 0.0]
    for i in range(pieces):
        middle = start + (2 * i + 1) * half
        poles += [at(middle, 1 / weight), at(middle + half)]
        weights += [weight, 1.0]
        knots += [i + 1.0] * (3 if i == pieces - 1 else 2)
    out = [("0", "SPLINE")] + [(c, v) for c, v in entity[1:] if c in KEPT]
    out += [("70", "12"), ("71", "2"), ("72", str(len(knots))), ("73", str(len(poles)))]
    out += [("40", repr(k)) for k in knots] + [("41", repr(w)) for w in weights]
    for pole in poles:
        out += list(zip(("10", "20", "30"), (repr(x) for x in pole)))
    return [out]


def _insert(entity, bases):
    """[entities] of an INSERT, or None when it is fine as it is."""
    typed = _text(entity, "2")
    name, *base = bases.get(typed.lower(), (typed, 0.0, 0.0))
    columns = max(1, int(_number(entity, "70", 1)))
    rows = max(1, int(_number(entity, "71", 1)))
    if columns * rows > MAX_COPIES:
        columns = rows = 1
    mirrored = _mirrored(entity)
    if not any(base) and columns * rows == 1 and not mirrored and name == typed:
        return None
    entity = [(c, name if c == "2" else v) for c, v in entity]  # (B and b are one block)
    x, y = _number(entity, "10"), _number(entity, "20")
    sx, sy = _number(entity, "41", 1.0), _number(entity, "42", 1.0)
    turn = _number(entity, "50")
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    across, up = _number(entity, "44"), _number(entity, "45")
    plain = _without(entity, ("70", "71", "44", "45"))
    if mirrored:
        plain = _put(_put(_without(plain, _UP), "41", -sx), "50", -turn)
    out = []
    for row in range(rows):
        for column in range(columns):
            u = column * across - sx * base[0]
            v = row * up - sy * base[1]
            px, py = x + c * u - s * v, y + s * u + c * v
            out.append(_put(_put(plain, "10", -px if mirrored else px), "20", py))
    # (the texts that belong to a block follow the last one)
    return [_without(one, ("66",)) for one in out[:-1]] + out[-1:]


def _changed(entity, bases, polyline):
    """[entities] that take the entity's place, or None. `polyline`: the mirrored POLYLINE a
    VERTEX belongs to."""
    kind = entity[0][1].strip().upper()
    if kind == "ELLIPSE":
        return _ellipse(entity)
    if kind == "INSERT":
        return _insert(entity, bases)
    if kind == "VERTEX" and polyline:
        return [_negated(entity, ("10", "42"))]
    if not _mirrored(entity):
        return None
    if kind in ("CIRCLE", "ARC"):
        out = _negated(_without(entity, _UP), ("10",))
        if kind == "ARC":
            start, end = _number(entity, "50"), _number(entity, "51")
            out = _put(_put(out, "50", (180 - end) % 360), "51", (180 - start) % 360)
        return [out]
    if kind == "LWPOLYLINE":
        return [_negated(_without(entity, _UP), ("10", "42"))]
    if kind == "POLYLINE" and not int(_number(entity, "70")) & (8 | 16 | 64):
        return [_without(entity, _UP)]
    return None


def _entities(text):
    """[[(code, value), ...]]: each starts with its code 0."""
    lines = text.splitlines()
    out = []
    for i in range(0, len(lines) - 1, 2):
        code = lines[i].strip()
        if not code.lstrip("-").isdigit():
            return None  # (no DXF as text, or cut off: FreeCAD says so)
        if code == "0" or not out:
            out.append([])
        out[-1].append((code, lines[i + 1]))
    return out


def tidy(text):
    entities = _entities(text)
    if not entities:
        return None
    bases = {}
    for entity in entities:
        if entity[0][1].strip().upper() == "BLOCK":
            name = _text(entity, "2")
            bases[name.lower()] = (name, _number(entity, "10"), _number(entity, "20"))
    out, touched, section, polyline = [], False, "", False
    for entity in entities:
        kind = entity[0][1].strip().upper()
        if kind == "SECTION":
            section = _text(entity, "2").upper()
        new = None
        if kind == "BLOCK" and any(bases[_text(entity, "2").lower()][1:]):
            new = [_put(_put(entity, "10", 0), "20", 0)]  # (taken off where it is placed)
        elif section in ("ENTITIES", "BLOCKS"):
            new = _changed(entity, bases, polyline)
            if kind == "POLYLINE":
                polyline = new is not None
            elif kind != "VERTEX":
                polyline = False
        touched = touched or new is not None
        out += [entity] if new is None else new
    if not touched:
        return None
    return "".join("%s\n%s\n" % pair for entity in out for pair in entity)
