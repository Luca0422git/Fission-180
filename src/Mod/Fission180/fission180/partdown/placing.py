# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the parts of a planned assembly stand, worked out from its frames and joints alone: a second
opinion on what the joints of a built assembly give. Pure logic, no FreeCAD.

Two joined frames share their origin and their x; their z are opposite (equal, with same_way).
Then come the motions that the joint's `at` states, measured on its frame a."""

import math

from . import step_parts, values
from .evaluate import right_angled
from .values import number
from .vocabulary import PLANES, X_OF_FACE

STILL = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0))
MIRRORS = {"yz": 0, "xz": 1, "xy": 2}  # the axis that each one turns around


def places(result, built=None):
    """{"lid": 12 numbers, "hand.palm": 12 numbers or None} for every part of the main assembly.

    The numbers are the three rows of a matrix [R | t] that takes a point as it is written in the
    part's file to its place in the design; on a mirror image it mirrors too (its determinant is
    -1). None: the frame lies on a face or an axis that only the built part knows.
    built(part's id, the frame's STEP) may tell: three rows of four numbers, or None."""
    if not result["assemblies"]:
        return {}
    things = {t["id"]: t for t in result["parts"] + result["assemblies"]}
    found = _all(result["assemblies"][-1], things, built, {})
    return {
        name: None if place is None else [v + 0.0 for row in place for v in row] for name, place in found.items()
    }


# ---- matrices: three rows of four numbers


def joined(a, b):
    """First b, then a."""
    out = []
    for row in a:
        made = [sum(row[k] * b[k][c] for k in range(3)) for c in range(4)]
        made[3] += row[3]
        out.append(tuple(made))
    return tuple(out)


def undone(a):
    """The way back (of turns and mirrors: the turned part is its own mirror along the diagonal)."""
    turned = [[a[r][c] for r in range(3)] for c in range(3)]
    return tuple(tuple(row) + (-sum(row[k] * a[k][3] for k in range(3)),) for row in turned)


def carried(place, point):
    return [sum(row[k] * point[k] for k in range(3)) + row[3] for row in place]


def _mirror(plane):
    """The mirror image across a plane through the origin."""
    if plane is None:
        return STILL
    return tuple(tuple(-v if r == MIRRORS[plane] else v for v in row) for r, row in enumerate(STILL))


def _axes(origin, x, z):
    """The matrix of a frame, or None when its x is not known."""
    found = right_angled(x, z) if x is not None else None
    if found is None:
        return None
    x, y, z = found
    return tuple((x[k], y[k], z[k], origin[k]) for k in range(3))


def _x_of(z):
    size = math.sqrt(sum(v * v for v in z))
    return X_OF_FACE.get(tuple(round(v / size, 9) + 0.0 for v in z))


# ---- frames


def _frame(step, part, mirror):
    """The matrix of a frame of a part, on the part's mirror image when there is one. Of a set of frames step["nth"]."""
    if "spin" in step:
        return _spun(step, part, mirror)
    origin = origin_nums(step, part)
    if origin is None:
        return None
    if "place" in step:
        place = step["place"]
        z, x = place["z"], place["x"] if place.get("x_given") else None
    else:
        z, x = _flat(step["face"], part)[2], step.get("x")
    return _mirrored(origin, z, x, mirror)


def _spun(step, part, mirror):
    """One of the frames that a spin() makes of one: turned with everything it has, its x too."""
    first = _frame({k: v for k, v in step.items() if k != "spin"}, part, None)
    if first is None or mirror:  # (the file does not say which way they go round on a mirror image)
        return None
    return joined(turn_of(step), first)


def turn_of(step):
    """What takes the first frame of a spin() to its step["nth"]."""
    about, k = step["spin"]["about"], step.get("nth") or 0
    angle = math.radians(k * (number(step["spin"]["step"]) if "step" in step["spin"] else 360.0 / number(step["spin"]["count"])))
    origin, way = (0.0, 0.0, 0.0), {"x": (1.0, 0.0, 0.0), "y": (0.0, 1.0, 0.0), "z": (0.0, 0.0, 1.0)}.get(
        about if isinstance(about, str) else "")  # fmt: skip
    if way is None:
        origin, way = ([number(v) for v in about["place"][word]] for word in ("origin", "z"))
        size = math.sqrt(sum(v * v for v in way))
        way = [v / size for v in way]
    c, s, (x, y, z) = math.cos(angle), math.sin(angle), way
    turn = (
        (c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s, 0.0),
        (y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s, 0.0),
        (z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c), 0.0),
    )
    back = tuple(tuple(row[:3]) + (-v,) for row, v in zip(STILL, origin))
    there = tuple(tuple(row[:3]) + (v,) for row, v in zip(STILL, origin))
    return joined(joined(there, turn), back)


def _mirrored(origin, z, x, mirror):
    """The matrix of a frame on the mirror image: what the file does not say about its x follows
    from the z that it has there."""
    turn = [row[:3] for row in _mirror(mirror)]
    origin, z, x = (
        None if v is None else [sum(row[k] * number(v[k]) for k in range(3)) for row in turn] for v in (origin, z, x)
    )
    return _axes(origin, _x_of(z) if x is None else x, z)


def origin_nums(step, part):
    """[NUM, NUM, NUM]: where the origin of a frame is in its part, with the formulas. None when
    only the built part knows it. Of a set of frames the one that step["nth"] says."""
    if "spin" in step:
        first = origin_nums({k: v for k, v in step.items() if k != "spin"}, part)
        turn = turn_of(step)
        if first is None or not (step.get("nth") or any(values.formula(v) for v in first)):
            return first
        return [values.num(values.total([("+", values.plain(row[3]))] + [
            ("+", values.times(values.quantity(v), k)) for v, k in zip(first, row) if abs(k) > 1e-12])) for row in turn]  # fmt: skip
    if "place" in step:
        return list(step["place"]["origin"])
    flat = _flat(step["face"], part) if "face" in step and part is not None else None
    return None if flat is None else [values.num(q) for q in _on_face(flat, [values.quantity(v) for v in step["at"]])]


def _flat(faces, part):
    """(how far along, the direction that is counted in, the way out) of the start or the end of a
    plain extrude, or None."""
    if len(faces) != 1 or set(faces[0]) != {"step", "face"}:
        return None
    steps = {s["id"]: s for s in part["steps"]}
    step = steps[faces[0]["step"]]
    plane = steps.get(step.get("sketch"), {}).get("plane", {})
    if step["op"] != "extrude" or "height" not in step or plane.get("on") not in PLANES:
        return None
    height, begin = values.quantity(step["height"]), values.quantity(step.get("from", 0))
    ends = [begin, values.plus(begin, height)]
    if step.get("both"):
        half = values.product([("*", height), ("/", values.plain(2))])
        ends = [values.plus(begin, values.minus(half)), values.plus(begin, half)]
    if step.get("down"):
        ends = [values.minus(q) for q in ends]
    way = 1 if ends[1].value > ends[0].value else -1
    looks = {"top": (0, 0, 1), "bottom": (0, 0, -1), "left": (-1, 0, 0), "right": (1, 0, 0)}
    looks.update(front=(0, -1, 0), back=(0, 1, 0))
    for word, far, sign in (("start", ends[0], -way), ("end", ends[1], way)):
        out = tuple(sign * v for v in plane["z"])
        if faces[0]["face"] in (word, next((k for k, v in looks.items() if v == out), None)):
            return values.plus(values.quantity(plane["at"]), far), plane["z"], out
    return None


def _on_face(flat, at):
    """Two numbers count from the foot of the perpendicular through the part's origin; of three
    numbers the foot of their own perpendicular is taken. (The face looks along an axis.)"""
    far, along, out = flat
    if len(at) == 2:
        x, y, _z = right_angled(_x_of(out), out)
        at = [_times(at[0], a) if a else _times(at[1], b) for a, b in zip(x, y)]
    return [_times(far, k) if k else q for q, k in zip(at, along)]


def _times(quantity, sign):
    """A number once, against its direction, or not at all."""
    return values.plain(0) if not sign else quantity if sign > 0 else values.minus(quantity)


# ---- joints


def _motion(joint):
    """What `at` does, along the first frame of a joint."""
    at = {k: number(v) for k, v in joint["at"].items()}
    turn = math.radians(at.get("turn", 0.0))
    c, s = math.cos(turn), math.sin(turn)
    return ((c, -s, 0.0, at.get("x", 0.0)), (s, c, 0.0, at.get("y", 0.0)), (0.0, 0.0, 1.0, at.get("z", 0.0)))


def offset(joint, end):
    """offset_a or offset_b, which count from their frame."""
    return STILL if "offset_" + end not in joint else _frame(joint["offset_" + end], None, None)


_offset = offset  # (as update.py calls it)


class Ends:
    """The frames that the joints of one assembly name. (built: see places.)"""

    def __init__(self, assembly, things, built=None, known=None):
        self.assembly, self.things, self.built = assembly, things, built
        self.uses = {u["id"]: u for u in assembly["uses"]}
        self.known = {} if known is None else known  # {an assembly's id: what hung() gave}

    def frame(self, end):
        """(the use it belongs to or None, its matrix there or None)"""
        if end.get("world"):
            return None, STILL
        if "use" not in end:
            return None, self.named(self.assembly, end["frame"], None, end.get("nth"))
        use = self.uses[end["use"]]
        return use["id"], self.inside(use, end.get("path", []), end["frame"], end.get("nth"))

    def inside(self, use, path, name, nth=None):
        thing = self.things[use.get("part") or use.get("assembly")]
        if "joints" not in thing:
            return self.named(thing, name, use["mirror"], nth)
        if use["mirror"]:  # (which way the frames of a mirrored assembly point is not written down)
            return None
        if not path:
            return self.named(thing, name, None, nth)
        within = Ends(thing, self.things, self.built, self.known)
        place = hung(thing, self.things, self.built, self.known).get(path[0])
        frame = within.inside(within.uses[path[0]], path[1:], name, nth)
        return None if place is None or frame is None else joined(place, frame)

    def named(self, thing, name, mirror, nth=None):
        step = next((s for s in thing.get("steps", thing.get("frames")) if s["id"] == name), None)
        if step is None:
            return None
        if nth is not None:
            step = dict(step, nth=nth)
        part = thing if "steps" in thing else None
        found = _frame(step, part, mirror)
        if found is None and part and self.built and "place" not in step and not (mirror and "spin" in step):
            rows = self.built(part["id"], step)
            if rows is not None:  # (of a spin() the built part gives the first one)
                found = _mirrored([r[3] for r in rows], [r[2] for r in rows], step.get("x"), mirror)
                found = joined(turn_of(step), found) if found is not None and "spin" in step else found
        return found


def hung(assembly, things, built=None, known=None):
    """{use: the matrix of its (mirrored) part or None}: from the first one along the joints."""
    known = {} if known is None else known
    if assembly["id"] not in known:
        known[assembly["id"]] = _hang(assembly, Ends(assembly, things, built, known))
    return known[assembly["id"]]


def _hang(assembly, ends):
    if "step" in assembly:  # (each part stands where the STEP file has it)
        return {use["id"]: step_parts.rows_of(use["stands"]) for use in assembly["uses"]}
    links = []
    for joint in assembly["joints"]:
        if joint.get("close") or joint.get("off") or joint.get("cannot"):
            continue
        (first, a), (second, b) = ends.frame(joint["a"]), ends.frame(joint["b"])
        between = None
        off_a, off_b = offset(joint, "a"), offset(joint, "b")
        if None not in (a, b, off_a, off_b):
            flip = STILL if joint["same_way"] else ((1.0, 0.0, 0.0, 0.0), (0.0, -1.0, 0.0, 0.0), (0.0, 0.0, -1.0, 0.0))
            between = joined(joined(joined(a, off_a), _motion(joint)), joined(flip, undone(joined(b, off_b))))
        links.append((first, second, between))
    # The first part is at the origin, unless a joint hangs it on the world; so is the first of others that hang together,
    # but on nothing that stands.
    out, roots = {None: STILL}, [None] + [use["id"] for use in assembly["uses"]]
    for root in roots:
        going = root not in out or root is None
        out.setdefault(root, STILL)
        while going:
            going = False
            for first, second, between in links:
                if (first in out) == (second in out):
                    continue
                known, other = (first, second) if first in out else (second, first)
                step = between if between is None or known == first else undone(between)
                out[other] = None if step is None or out[known] is None else joined(out[known], step)
                going = True
    return {use["id"]: out[use["id"]] for use in assembly["uses"]}


def _all(assembly, things, built, known):
    """{"use" or "use.inner": the matrix from the part's file to the design}"""
    out, stand = {}, hung(assembly, things, built, known)
    for use in assembly["uses"]:
        place = stand[use["id"]]
        if place is not None:
            place = joined(place, _mirror(use["mirror"]))
        if "part" in use:
            out[use["id"]] = place
            continue
        for name, inner in _all(things[use["assembly"]], things, built, known).items():
            full = None if place is None or inner is None else joined(place, inner)
            out["%s.%s" % (use["id"], name)] = full
    return out
