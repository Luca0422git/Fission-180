# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an AI's change did that its bare "Done" does not say, in words for the answer
(ai-solid, 2026-12-22): how far apart a pattern's copies stand, a cut that went through the
part and now stops inside it, the parts of a sketch that moved along with a dimension (what a
step is, the size a standard hole really got: step_words.py). Each was a wrong part reported as fine. Never raises: a note that
cannot be worked out is left out."""

import math
import types

import FreeCAD as App

from .. import change_log
from . import geometry_facts, progress
# no-tr: begin (an AI reads what follows, always in English)

MAX_CUTS = 24  # cuts looked at per change (each point asked costs a reading of the solid)
MAX_FACES = 1500  # faces of a part beyond which its cuts are not looked at
MAX_SKETCHES = 60  # sketches, and points of each, whose places are compared after a change
MAX_POINTS = 400
STEP = 0.01  # mm past a cut's end that is asked: material there means it stops inside


def _num(value):
    return "%.6g" % round(float(value), 4)


def sizes(obj):
    """{label: (size, "mm" / "deg" / "")} of a step, to say what an edit changed."""
    from .. import parameters

    try:
        rows = parameters._object_rows(obj, parameters.expressions_of(obj))
        return {r["label"]: (abs(r["value"]), r["unit"]) for r in rows}
    except Exception:
        return {}


def changed_words(was, now):
    """ " Changed: Distance 9.525 mm -> 12.7 mm." from sizes() before and after an edit ("Edit
    Extrude1" alone did not say which value moved: blind round 3)."""
    said = [
        "%s %s -> %s" % (label, with_unit(*was[label]), with_unit(*now[label]))
        for label in now
        if label in was and abs(was[label][0] - now[label][0]) > 1e-6
    ]
    return " Changed: %s." % ", ".join(said[:8]) if said else ""


def with_unit(value, unit):
    return ("%s %s" % (_num(value), unit)).rstrip()


def pattern_words(feature):
    """ " 6 copies along X, 1.1 mm apart (5.5 mm from the first to the last)." or "" for a
    step that is no rectangular pattern."""
    try:
        from .. import pattern

        if not pattern.is_pattern(feature):
            return ""
        kind, o = pattern.read(feature)
        if kind != "rectangular":
            return ""
        parts = []
        for tail in ("", "2"):
            count = int(o["quantity" + tail] or 1)
            if count < 2 or (tail and o.get("direction2") is None):
                continue
            distance = abs(float(o["distance" + tail]))
            gap = distance if o["distribution"] == "spacing" else distance / (count - 1)
            parts.append(
                "%d in %s, %s mm apart (%s mm from first to last)"
                % (
                    count,
                    "a row" if not tail else "the second direction",
                    _num(gap),
                    _num(gap * (count - 1)),
                )
            )
        if not parts:
            return ""
        text = " The pattern: %s." % " and ".join(parts)
        return text + _overlap_words(feature, o)
    except Exception:
        return ""


def _overlap_words(feature, o):
    """Said when neighbours of a row run into each other: spacing taken for the whole length
    (distribution extent, Fusion's default) is the usual cause."""
    picked = o.get("objects") or []
    if len(picked) != 1:
        return ""
    tool = getattr(picked[0][0], "AddSubShape", None)
    if tool is None or tool.isNull():
        return ""
    from .. import pattern

    _point, direction = pattern.option_direction(o, "direction", pattern.owner_body(feature))
    count = int(o["quantity"] or 1)
    if count < 2:
        return ""
    distance = abs(float(o["distance"]))
    gap = distance if o["distribution"] == "spacing" else distance / (count - 1)
    tool = pattern.add_sub_shape(picked[0][0])
    moved = tool.copy()
    moved.translate(direction * gap)
    if tool.common(moved).Volume <= 1e-6 * max(tool.Volume, 1e-9):
        return ""
    if o["distribution"] == "spacing":
        return " The copies overlap each other."
    return (
        " The copies overlap each other: distance is the whole row here (distribution extent); "
        "for that distance between neighbours set distribution to spacing."
    )


_ENDS = {}  # (a cut's own shape, the part before it) -> its End, as the design was looked at last
BESIDE = -1


def own_value_words(doc, names):
    """A program's value (SOLID > CREATE > Code) and a parameter of the same name are two things: a
    parameter `width` was set, answered "Done", and the part of the program with a `width` stayed as
    it was (2026-12-23)."""
    from .. import code_step

    said = []
    for step in doc.Objects:
        if not code_step.is_code(step):
            continue
        for record in code_step.params_of(step):
            name = record["name"]
            if name not in names or name in code_step.formulas_of(step):
                continue
            unit = {"length": "mm", "angle": "deg"}.get(record["kind"], "")
            value = code_step.value_of(step, record)
            now = with_unit(value, unit) if isinstance(value, (int, float)) and not isinstance(value, bool) else value
            said.append(
                "%s has a value of its own called %s (%s), which does not follow this parameter: code_part "
                "with step %r and values {%r: %r} ties them together." % (step.Label, name, now, step.Name, name, name))
    return "".join(" Look: " + one for one in said[:3])


class End:
    """How a cut or hole ends in the part there is before it. The shapes are held as they are now; `number` is worked
    out when it is asked for, once."""

    def __init__(self, key, cut, base):
        self.key = key
        self._now = cut.AddSubShape, App.Placement(cut.Placement), base.Shape, cut.Shape, _axis(cut)
        self._number = ()

    @property
    def number(self):
        """How many points of its ends lie inside the material there is before it (0: it goes all the way through;
        BESIDE: it cuts nothing); None when it cannot be told."""
        if self._number == ():
            try:
                self._number = self._count()
            except Exception:
                self._number = None
            self._now = None
        return self._number

    def _count(self):
        from .. import inside_solid, pattern

        shape, place, solid, after, axis = self._now
        # (its own shape is in the step's frame: a part begun on Front has it turned)
        tool = pattern.add_sub_shape(types.SimpleNamespace(AddSubShape=shape, Placement=place))
        # (kept per solid: what a cut leaves is what the next one of the body cuts)
        if _volume(solid) - _volume(after) <= 1e-6 * tool.Volume:
            return BESIDE
        box, within, count = solid.BoundBox, inside_solid.Inside(solid), 0
        for face in tool.Faces:
            if face.Surface.TypeId != "Part::GeomPlane":
                continue
            for point, normal in _inside(face):
                if abs(abs(normal.dot(axis)) - 1) > 1e-6:
                    break
                beyond = point + normal * STEP
                count += box.isInside(beyond) and within.holds(beyond, 1e-6, False)
        return count


def through(doc):
    """{name of a cut or hole: its End}. Nothing is measured here: only an End that a change left another than it was is
    asked how it ends, then and now (_changed). In a design of many bodies the first edit had to measure them all, for
    seconds, and most of them twice for nothing (2026-12-30)."""
    global _ENDS
    from .. import shape_id

    out, known, _ENDS = {}, _ENDS, {}
    try:
        cuts = [o for o in doc.Objects if o.TypeId in ("PartDesign::Pocket", "PartDesign::Hole")]
        for cut in cuts[-MAX_CUTS:]:
            try:
                base = getattr(cut, "BaseFeature", None)
                tool = getattr(cut, "AddSubShape", None)
                if base is None or tool is None or tool.isNull() or not cut.isValid():
                    continue
                solid = base.Shape
                if solid.isNull() or solid.countSubElements("Face") > MAX_FACES:
                    continue
                place = cut.Placement
                where = tuple(round(v, 9) for v in (*place.Base, *place.Rotation.Q))
                key = (shape_id.of(tool), where, shape_id.of(solid))
                out[cut.Name] = _ENDS[key] = known.get(key) or End(key, cut, base)
            except Exception:
                continue
    except Exception:
        pass
    return out


def _changed(doc, before):
    """[(name, how it ended, how it ends now)] of the cuts of `before` that end otherwise now."""
    now, out = through(doc), []
    asked = [(name, was, now[name]) for name, was in before.items() if name in now and now[name].key != was.key]
    for k, (name, was, ends) in enumerate(asked):
        progress.look("looking at the cuts", k, len(asked))
        if None not in (was.number, ends.number) and was.number != ends.number:
            out.append((name, was.number, ends.number))
    return out


def _volume(shape):
    return geometry_facts._kept(shape, "plain volume", lambda: shape.Volume)


def _axis(cut):
    profile = cut.Profile[0] if isinstance(cut.Profile, (tuple, list)) else cut.Profile
    return profile.Placement.Rotation.multVec(App.Vector(0, 0, 1))


def _inside(face):
    """[(a point on the face, its outward normal)], up to five spread over it (a round
    face's parameters are its box, so the corners fall outside it)."""
    out = []
    u0, u1, v0, v1 = face.ParameterRange
    for a, b in ((0.5, 0.5), (0.31, 0.27), (0.73, 0.62), (0.12, 0.55), (0.55, 0.1)):
        u, v = u0 + (u1 - u0) * a, v0 + (v1 - v0) * b
        if face.isPartOfDomain(u, v):
            out.append((face.valueAt(u, v), face.normalAt(u, v)))
    return out


def now_blind(doc, before):
    """The names of the cuts and holes that went through the part before and stop inside now."""
    if not before:
        return []
    return [name for name, was, now in _changed(doc, before) if was != BESIDE and now > was]


def beside_words(doc, before):
    """ " Look: Extrude 3 cuts nothing now: all of it lies beside the material." """
    if not before:
        return ""
    names = [doc.getObject(name).Label for name, _was, now in _changed(doc, before) if now == BESIDE]
    if not names:
        return ""
    return " Look: %s cut%s nothing now: no material is left where %s." % (
        ", ".join(names),
        "s" * (len(names) == 1),
        "it is" if len(names) == 1 else "they are",
    )


def pieces(doc):
    """{body name: how many separate solids it is}."""
    try:
        return {
            o.Name: len(o.Shape.Solids)
            for o in doc.Objects
            if o.TypeId == "PartDesign::Body" and not o.Shape.isNull()
        }
    except Exception:
        return {}


def loose_words(doc, before):
    """ " Look: Foot fell into 2 pieces: x 0 to 60...; x 17.5 to 42.5..." (a base made thinner
    leaves the block that stood on it in the air: the answer said "Done")"""
    try:
        said = []
        for name, count in pieces(doc).items():
            if count > max(1, (before or {}).get(name, count)):
                from . import where_words

                body = doc.getObject(name)
                spots = [where_words.ranges(s.BoundBox) for s in body.Shape.Solids[:3]]
                said.append("%s fell into %d pieces: %s" % (body.Label, count, "; ".join(spots)))
        return " Look: %s." % ". ".join(said) if said else ""
    except Exception:
        return ""


def blind_words(doc, before):
    """ " Look: Extrude 4 went through the part and now stops inside it..." """
    names = [doc.getObject(name).Label for name in now_blind(doc, before)]
    if not names:
        return ""
    one = len(names) == 1
    return (
        " Look: %s went through the part and now stop%s inside it. To keep %s through: edit_step "
        "with through_all true (a hole: extent all)%s."
        % (
            ", ".join(names),
            "s" * one,
            "it" if one else "them",
            "" if one else ", the others in also",
        )
    )


def text_words(obj, sketch):
    """ " Its letters lie from (-17.4, 27) to (17.4, 33)." (sketch coordinates)"""
    try:
        shape = obj.Shape.copy()
        shape.Placement = sketch.getGlobalPlacement().inverse().multiply(obj.getGlobalPlacement())
        box = shape.optimalBoundingBox(False)
        return " Its letters lie from (%s, %s) to (%s, %s) in the sketch." % tuple(
            "%.3g" % (round(v, 2) + 0.0) for v in (box.XMin, box.YMin, box.XMax, box.YMax)
        )
    except Exception:
        return ""


def sketch_points(sketch):
    """[(curve index, what, x, y)] of a sketch's ends and centres, construction left out."""
    rows = []
    try:
        for i, curve in enumerate(sketch.Geometry):
            if sketch.getConstruction(i):
                continue
            for what, name in (("start", "StartPoint"), ("end", "EndPoint"), ("centre", "Center")):
                p = getattr(curve, name, None)
                if p is not None:
                    rows.append((i, what, p.x, p.y))
    except Exception:
        return []
    return rows


_TOOLS = change_log.Kept(errors=False, eyes=False)  # body: its tools_at, until something it is made from changes


def tools_at(body):
    """{step: the box of what it adds or takes away} of a body's steps, in its coordinates."""
    kept = _TOOLS.values(body.Document)
    if body.Name not in kept:
        kept[body.Name] = _tools_at(body)
    return kept[body.Name]


def _tools_at(body):
    from .. import bodies, pattern

    out = {}
    for step in bodies.solid_steps(body)[:MOST_TOOLS]:
        try:
            if not pattern.is_add_sub(step) or not bodies.is_active_step(step):
                continue
            if step.AddSubShape.countSubElements("Face") > MAX_TOOL_FACES:
                continue
            box = pattern.add_sub_shape(step).BoundBox
            if box.isValid():
                out[step.Name] = tuple(
                    round(v, 4)
                    for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)
                )
        except Exception:
            continue
    return out


MAX_TOOL_FACES = 200  # (a relief or a text: copying it to measure it takes long)
MOST_TOOLS = 150  # (a body with more steps is told by its size and place only)


def inside_words(doc, before, now):
    """ " Inside it Hole1 moved [0, -10, 0] mm." for steps that went elsewhere in a body whose
    size and place stayed: a hole moved 10 mm was answered "as before" (blind round 2)."""
    said = []
    for name, box in now.items():
        was = before.get(name)
        if was is None or was == box:
            continue
        by = [round(b - a, 3) for a, b in zip(was, box)]
        label = getattr(doc.getObject(name), "Label", name)
        if all(abs(by[i] - by[i + 3]) < 1e-3 for i in range(3)):
            said.append("%s moved [%s] mm" % (label, ", ".join("%.6g" % (v + 0.0) for v in by[:3])))
        else:
            said.append("%s changed its size" % label)
    if len(said) > 6:
        said = said[:6] + ["%d more changed" % (len(said) - 6)]
    return "; ".join(said)


def places(doc):
    """{(sketch name, curve index, what): (global x, y, z)} of the sketches' ends and centres."""
    out = {}
    try:
        sketches = [o for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"]
        for sketch in sketches[-MAX_SKETCHES:]:
            put = sketch.getGlobalPlacement()
            for i, what, x, y in sketch_points(sketch)[:MAX_POINTS]:
                out[(sketch.Name, i, what)] = put.multVec(App.Vector(x, y, 0))
    except Exception:
        return {}
    return out


def left_behind_words(doc, before):
    """What sat exactly where a moved point was (seen along its own sketch) and did not come
    along: " Look: the centre of curve 1 of Feet stays at (98, 0)...". A dimension moves its own
    sketch; a hole drawn at the same numbers in another one does not know of it."""
    if not before:
        return ""
    try:
        now = places(doc)
        moved = [
            (key, was, now[key])
            for key, was in before.items()
            if key in now and now[key].distanceToPoint(was) > 1e-4
        ]
        if not moved:
            return ""
        gone = {key for key, _was, _to in moved}
        said, seen = [], set()
        for key, was in before.items():
            name, i, what = key
            if what != "centre" or key in gone or key not in now:
                continue
            sketch = doc.getObject(name)
            back = sketch.getGlobalPlacement().inverse()
            here = back.multVec(now[key])
            for other, old, to in moved:
                old, to = back.multVec(old), back.multVec(to)
                if other[0] == name or math.hypot(old.x - here.x, old.y - here.y) > 1e-4:
                    continue
                if math.hypot(to.x - here.x, to.y - here.y) < 1e-4:
                    continue
                spot = (name, round(here.x, 4), round(here.y, 4))
                if spot not in seen:
                    seen.add(spot)
                    said.append(_behind(sketch, i, here, to))
                break
        if not said:
            return ""
        more = " and %d more" % (len(said) - 4) if len(said) > 4 else ""
        return (
            " Look: not everything that sat at the place that moved came along: %s%s. Move it "
            "too if it belongs there (set_sketch_dimension)." % ("; ".join(said[:4]), more)
        )
    except Exception:
        return ""


def stayed_near_words(doc, before, sketch, index):
    """ " 4 centres of Posts stay: 8 from the moved side before, 13 now." A side of the sketch
    moved straight, its outermost one (a wall made thicker is no such side); what sat near it (within a quarter of the sketch's size) and stayed: centres
    of other sketches, corners of its own. Not what the dimension is measured from."""
    try:
        now = places(doc)
        if not before or set(before) != set(now):
            return ""
        own = [key for key in before if key[0] == sketch.Name]
        ways = {}
        for key in own:
            by = now[key] - before[key]
            if by.Length > 1e-4:
                ways.setdefault(tuple(round(v, 3) for v in by), []).append(key)
        c = sketch.Constraints[index]
        ends = {(c.First, c.FirstPos), (c.Second, c.SecondPos)}
        what = {"start": 1, "end": 2, "centre": 3}
        said = {}
        for by, keys in ways.items():
            by = App.Vector(*by)
            way = App.Vector(by).normalize()
            along = {k: before[k].dot(way) for k in before}
            side = max(along[k] for k in keys)
            if side < max(along[k] for k in own) - 1e-4:
                continue
            size = max(along[k] for k in own) - min(along[k] for k in own)
            fixed = [along[k] for k in own if (k[1], what[k[2]]) in ends and k not in keys]
            for key, was in before.items():
                gap = side - along[key]
                if key in own and (
                    key[2] == "centre" or any(abs(along[key] - f) < 1e-4 for f in fixed)
                ):
                    continue
                if key not in own and key[2] != "centre":
                    continue
                if not 1e-4 < gap <= size / 4 or (now[key] - was).Length > 1e-4:
                    continue
                spots = said.setdefault((key[0], round(gap, 3), round(gap + by.Length, 3)), set())
                spots.add(tuple(round(v, 4) for v in was))
        rows = []
        for (name, gap, wider), spots in list(said.items())[:3]:
            kind = "corner" if name == sketch.Name else "centre"
            rows.append(
                "%d %s%s of %s stay%s: %s from the moved side before, %s now"
                % (len(spots), kind, "s" * (len(spots) > 1), doc.getObject(name).Label,
                   "s" * (len(spots) == 1), _num(gap), _num(wider))
            )  # fmt: skip
        return " Look: %s." % "; ".join(rows) if rows else ""
    except Exception:
        return ""


def _behind(sketch, i, here, to):
    names = []
    for axis, kind in (("x", "DistanceX"), ("y", "DistanceY")):
        if abs(getattr(here, axis) - getattr(to, axis)) < 1e-4:
            continue
        for c in sketch.Constraints:
            if (
                c.Type == kind
                and c.Name
                and (i, 3) in ((c.First, c.FirstPos), (c.Second, c.SecondPos))
            ):
                names.append(c.Name)
    return "the centre of curve %d of %s stays at (%s, %s), it would be (%s, %s) now%s" % (
        i, sketch.Label, _num(here.x), _num(here.y), _num(to.x), _num(to.y),
        " (%s)" % ", ".join(names) if names else "",
    )  # fmt: skip


def _measured_curves(sketch, index):
    c = sketch.Constraints[index]
    return {n for n in (c.First, c.Second, c.Third) if n is not None and n >= 0}


def _shift(old, now, key):
    return (now[key][0] - old[key][0], now[key][1] - old[key][1])


def moved_words(sketch, before, index):
    """What else a dimension moved in a sketch that was free to move: " It also moved: the
    centre of curve 4 from (0, 34) to (0, 35.08)..."; "" when what moved went along with the
    one end of the measured curves that had to move, or when nothing was free: a fully defined
    sketch moves as its constraints say (a centred box grows both ways)."""
    try:
        if sketch.solve() == 0 and sketch.DoF == 0:
            return ""
        now = {(i, what): (x, y) for i, what, x, y in sketch_points(sketch)}
        old = {(i, what): (x, y) for i, what, x, y in before}
        if set(now) != set(old) or not old:
            return ""
        measured = _measured_curves(sketch, index)
        shifts = [_shift(old, now, k) for k in old if k[0] in measured]
        shifts.sort(key=lambda s: -math.hypot(*s))
        main = shifts[0] if shifts else (0.0, 0.0)
        seen, moved, groups, others = set(), [], [], False
        for key, was in old.items():
            to = now[key]
            by = _shift(old, now, key)
            if math.hypot(*by) < 1e-4:
                continue
            others = others or math.hypot(by[0] - main[0], by[1] - main[1]) >= 1e-4
            spot = (round(was[0], 4), round(was[1], 4))
            if spot in seen:
                continue
            seen.add(spot)
            way = (round(by[0], 3), round(by[1], 3))
            moved.append((groups.count(way), key, was, to))
            groups.append(way)
        if not moved or not others:
            return ""
        moved.sort(key=lambda row: row[0])  # (one point of every way it moved first)
        said = [
            "the %s of curve %d from (%s, %s) to (%s, %s)"
            % (k[1], k[0], _num(a[0]), _num(a[1]), _num(b[0]), _num(b[1]))
            for _n, k, a, b in moved[:4]
        ]
        if len(moved) > 4:
            said.append("%d more points" % (len(moved) - 4))
        return (
            " Look: the sketch was free there, so more moved than this dimension: %s. What should "
            "stay put must be held first: undo, sketch_constraint fix on that curve (or a "
            "sketch_dimension), then this again." % "; ".join(said)
        )
    except Exception:
        return ""
