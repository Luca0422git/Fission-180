# SPDX-License-Identifier: LGPL-2.1-or-later
"""Bringing a changed Partdown file into a design that was made from an older one and worked on by
hand since: what does the file change, what did the hand change, where do both want something
else. Pure data in and out (docs/fission180/dev/briefs/partdown-plan.md, "The design now").

compare(before, new, now) -> a list of changes, each with a sentence. Nothing is changed here, and
nothing that a hand did is ever overwritten without being named: where both changed the same
thing, that is a conflict with all three values, for a person to decide."""

import bisect
import math

from . import step_parts, values
from .text import Trouble
from .values import formula, is_num, number
from .vocabulary import JOINTS
from ..i18n import Text, english, pair, shown, tfmt, tjoin, tr, trn

NEAR = 1e-5  # mm, degrees: closer than this is the same (a solved sketch is not exact to the last digit)
# Fields that say where a line stands, or repeat what other fields say: never a change of a step.
SAID = {"id", "key", "title", "file", "line", "note", "text", "off", "layout", "cannot", "op", "given", "never", "stands"}
ANGLES = {"angle", "turn", "draft", "point", "step", "start", "lean", "countersink_angle"}
QUIET = ("frame", "datum", "tolerance")  # lines that make no step
READ_BACK = ("turn", "z")  # the motions of a joint whose range and place Fission's own joints tell
COUNTS = {"count", "copies", "half", "solid", "ratio", "scale", "bulge", "turns"}
WORDS = {
    "d": tr("diameter"),
    "r": tr("radius"),
    "at": tr("place"),
    "by": tr("distance"),
    "size": tr("size"),
    "on": tr("plane"),
    "counterbore_d": tr("diameter of the counterbore"),
    "countersink_d": tr("diameter of the countersink"),
    "angle": tr("angle"),
    "axis": tr("axis"),
    "center": tr("center"),
    "corner": tr("corner"),
    "count": tr("count"),
    "depth": tr("depth"),
    "draft": tr("draft"),
    "edges": tr("edges"),
    "faces": tr("faces"),
    "height": tr("height"),
    "length": tr("length"),
    "pitch": tr("pitch"),
    "point": tr("point"),
    "points": tr("points"),
    "radius": tr("radius"),
    "scale": tr("scale"),
    "sketch": tr("sketch"),
    "thickness": tr("thickness"),
    "wall": tr("wall"),
    "width": tr("width"),
}
TEXTS = {"title": tr("title"), "color": tr("color"), "designation": tr("designation"), "material": tr("material")}
KINDS = {"line": tr("line"), "arc": tr("arc"), "spline": tr("spline")}  # of a path's pieces
SAID_WORDS = {
    "min": tr("lowest value"),
    "max": tr("highest value"),
    "note": tr("note"),
    "label": tr("label"),
    "kind": tr("kind"),
}


def compare(before, new, now=None):
    """The changes that bring a design up to date with a file, in the order of the timeline.

    before: the plan that was imported last; new: the plan of the file as it is now; now: {key:
    {"there", "values": {path: NUM or POINT}, "off", "stood_on_by": [names or keys], "formed":
    a hand changed more than numbers}}, what the design looks like. What `now` leaves out counts
    as unchanged. "called" is what a change is of. Where a hand changed something, "held" and "says"
    are what the person and the file have, in words."""
    return _Comparison(before, new, now or {}).all()


def values_of(thing):
    """{path: NUM, POINT or list of NUM} of all numbers in a step, use, joint or param, without
    those that follow from others (the start of a line that goes on from the last one)."""
    out = {}
    for key, part in _bare(thing).items():
        _walk(part, key, out)
    return out


# ---- what of a step counts


def _bare(thing):
    """A step without what says nothing new."""
    if _is_param(thing):
        return {"value": _param_value(thing)}
    out = {k: v for k, v in thing.items() if k not in SAID}
    if thing.get("op") == "joint":
        _motions(thing, out)
    if "plane" in out:
        out["plane"] = _plane(out["plane"])
    for key in ("across", "by", "above", "below", "from", "to"):
        if isinstance(out.get(key), dict) and "on" in out[key]:
            out[key] = _plane(out[key])
    if isinstance(out.get("place"), dict) and not out["place"].get("x_given"):
        out["place"] = {k: v for k, v in out["place"].items() if k not in ("x", "x_given")}
    if "shapes" in out:
        out["shapes"] = {s["id"]: _shape(s) for s in out["shapes"]}
    out.pop("keeps", None)
    if thing.get("keeps"):
        out["keeps"] = {str(i): {k: v for k, v in keep.items() if k not in SAID} for i, keep in enumerate(thing["keeps"])}
    return out


def _is_param(thing):
    return "let" in thing and "unit" in thing


def _param_value(param):
    said = param.get("formula")
    return {"value": param["value"], "formula": said} if said else param["value"]


def _motions(joint, out):
    """Its range and place for each motion, also where the file says none: a hand can give one. No limit is an
    endless number."""
    for motion in [m for m in JOINTS.get(joint["kind"], ()) if m in READ_BACK]:
        low, high = joint["limits"].get(motion) or (None, None)
        range_ = [-math.inf if low is None else low, math.inf if high is None else high]
        out["limits"] = dict(out["limits"], **{motion: range_})
        out["at"] = dict(out["at"], **{motion: joint["at"].get(motion, 0.0)})


def _plane(plane):
    if plane["on"] in ("xy", "xz", "yz"):  # (the four directions follow from these two)
        return {"on": plane["on"], "at": plane["at"]}
    return plane


def _shape(shape):
    out = {k: v for k, v in shape.items() if k not in ("id", "line", "note")}
    if "pieces" in out:
        out["pieces"] = {str(i): _piece(p, i) for i, p in enumerate(out["pieces"]) if not p.get("closing")}
    return out


def _piece(piece, i):
    """A piece of a path, without the point where the one before it ended."""
    out = {k: v for k, v in piece.items() if k not in ("id", "from", "points")}
    if i == 0 and "from" in piece:
        out["from"] = piece["from"]
    if "points" in piece:
        out["points"] = {str(k): p for k, p in enumerate(piece["points"]) if k or not i}
    if piece["kind"] == "arc":
        given = piece.get("given")
        for key in ("center", "radius", "through", "ccw"):
            if key != given and (key != "ccw" or given == "through"):
                out.pop(key, None)
    return out


def _is_num(thing):
    return is_num(thing) and not (isinstance(thing, dict) and set(thing) - {"value", "formula", "guess"})


def _is_point(thing):
    return isinstance(thing, list) and 2 <= len(thing) <= 3 and all(_is_num(v) for v in thing)


def _walk(thing, path, out):
    if _is_num(thing) or _is_point(thing):
        out[path] = thing
    elif isinstance(thing, (dict, list)):
        items = thing.items() if isinstance(thing, dict) else enumerate(thing)
        for key, part in items:
            _walk(part, "%s.%s" % (path, key), out)


def _form_of(thing):
    """A step with a mark in place of each number: equal forms differ in numbers only."""
    return {key: _form(part) for key, part in _bare(thing).items()}


def _form(thing):
    if _is_num(thing):
        return "#"
    if _is_point(thing):
        return "#%d" % len(thing)
    if isinstance(thing, dict):
        return {key: _form(part) for key, part in thing.items()}
    if isinstance(thing, list):
        return [_form(part) for part in thing]
    return thing


# ---- when two numbers are the same


def _numbers(value):
    return value if isinstance(value, list) else [value]


def _same(a, b):
    """Do two texts say the same? The same formula does, whatever its params are worth."""
    a, b = _numbers(a), _numbers(b)
    if len(a) != len(b):
        return False
    for p, q in zip(a, b):
        if formula(p) or formula(q):
            if formula(p) != formula(q):
                return False
        elif number(p) != number(q) and not abs(number(p) - number(q)) <= 1e-9:  # (endless less endless is no number)
            return False
    return True


def _close(a, b):
    """Is it the same place and size?"""
    a, b = _numbers(a), _numbers(b)
    return len(a) == len(b) and all(
        number(p) == number(q) or abs(number(p) - number(q)) <= NEAR for p, q in zip(a, b)
    )


def worth(num, table):
    """What a NUM is worth with other values of its params: table {"gap": 2.0}."""
    said = formula(num)
    if not said:
        return number(num)
    try:
        return _worked(values.tree_of(said), table).value
    except (Trouble, KeyError, OverflowError):
        return number(num)


def _worked(tree, table):
    """The Quantity of a formula's tree; an angle is in degrees."""
    kind = tree[0]
    if kind == "name":
        return table[tree[1]]
    if kind == "num":
        return values.plain(tree[1])
    if kind == "pi":
        return values.plain(3.141592653589793)
    if kind == "call":
        given = [_worked(t, table) for t in tree[2]]
        if tree[1] in ("sin", "cos", "tan"):
            given = [values.Quantity(given[0].value, 1)]
        elif tree[1] not in ("asin", "acos", "atan", "atan2"):
            given = [values.plain(q.value) for q in given]
        return values.plain(values.call(tree[1], given).value)
    if kind == "pick":
        return values.pick([_worked(t, table) for t in tree[2]], _worked(tree[1], table))
    parts = [(sign, _worked(t, table)) for sign, t in tree[1]]
    return values.total(parts) if kind == "sum" else values.product(parts)


# ---- the comparison


class _Comparison:
    def __init__(self, before, new, now):
        self.before, self.new, self.now = before or {}, new, now
        self.out, self.tables, self.file = [], {}, ""

    def all(self):
        lost = [f for f in self.new["findings"] if f["level"] == "refused"]
        if lost and not self.new["parts"] and not self.new["assemblies"]:
            for found in lost:
                self.say("blocked", None, found, tr("The new file cannot be read, so nothing changes: {reason}", reason=found["reason"]))
            return self.out
        old, fresh = _things(self.before), _things(self.new)
        self.freed = set()  # parts that stopped at a line which is gone now, or another
        self.staying = set()  # uses that stay though the file has them no more: so do their joints
        for key in old:
            self.table(old, key)
        self.gone = self.leaving(old, fresh)
        for key, thing in fresh.items():
            if key in old:
                self.thing(old[key], thing)
            else:
                self.say("add", key, dict(thing, line=1), tr("{name} is new.", name=_quoted(thing["title"])))
        for key, thing in old.items():
            if key not in fresh:
                self.lost_thing(key, thing)
        return self.out

    def leaving(self, old, fresh):
        """The keys of all that the new file does not have any more."""
        out = set()
        for key, thing in old.items():
            there = {s["key"] for s in _lines(fresh[key])} if key in fresh else set()
            out |= {s["key"] for s in _lines(thing) if s["key"] not in there}
            if key not in fresh:
                out.add(key)
        return out

    def table(self, old, key):
        """What the params of a part of the old plan are worth in the design now. (Those of a used
        part stand before: a part comes after the parts it uses.)"""
        table = self.tables[key] = {}
        for use in old[key].get("uses", []):
            for name, worth_ in self.tables.get(use.get("part"), {}).items():
                table["%s.%s" % (use["id"], name)] = worth_
        for param in old[key]["params"]:
            held = self.held(param["key"], "value")
            if held is not None:
                table[param["id"]] = values.plain(number(held))
            else:
                table[param["id"]] = values.plain(worth(_param_value(param), table))
        return table

    # ---- what the design says

    def held(self, key, path):
        return self.now.get(key, {}).get("values", {}).get(path)

    def is_there(self, key):
        return self.now.get(key, {}).get("there", True)

    def by_hand(self, key, path, was, table):
        """The value a hand gave, or None when it is still what the old file said."""
        held = self.held(key, path)
        if held is None:
            return None
        expected = [worth(v, table) for v in _numbers(was)]
        return None if _close(held, expected if isinstance(held, list) else expected[0]) else held

    # ---- one part or assembly

    def thing(self, old, new):
        table, key, self.file = self.tables[old["id"]], new["id"], new["file"]
        if not self.is_there(key):
            self.say("keep", key, dict(new, line=1), tr("{name}: you removed it, and it stays removed.", name=_quoted(old["title"])))
            return
        for word in ("title", "color", "designation"):
            self.word(key, word, old.get(word), new.get(word), new)
        material = [(t.get("material") or {}).get("name") for t in (old, new)]
        self.word(key, "material", material[0], material[1], new)
        stop = new.get("stop_at")
        end = old["stop_at"] if old.get("stop_at") is not None else len(old.get("steps", []))
        never = {s["key"]: s for s in old.get("steps", [])[end:] if s["op"] not in QUIET}
        never.update({s["key"]: s for s in _lines(old) if s.get("never")})  # (what Fission could not make)
        before = {s["key"]: s for s in _lines(old) if s["key"] not in never}
        lines = _lines(new)
        freed = self.is_freed(old, new, never)
        steps = {s["key"]: i for i, s in enumerate(new.get("steps", []))}
        after, last = {}, None  # (the lines of the old file that are gone, by the one above them)
        fresh = {s["key"] for s in lines}
        for step_key in before:
            if step_key in fresh:
                last = step_key
            else:
                after.setdefault(last, []).append(step_key)
        moved = _moved([k for k in before if k in steps], [k for k in steps if k in before])
        above = None
        for gone in after.pop(None, []):
            self.lost(before[gone], table, new)
        for line in lines:
            step_key = line["key"]
            if step_key in before:
                self.step(before[step_key], line, table)
                if step_key in moved:
                    self.say("move", step_key, line, tr("{name} stands elsewhere in the order.", name=_name(line)), after=above)
            elif step_key in never and _alike(never[step_key], line) and not freed:
                pass  # (it could not be built, and nothing about it changed)
            elif stop is not None and steps.get(step_key, -1) >= stop:
                why = line.get("cannot") or tr("the part stops at line {line} of the file", line=new["steps"][stop]["line"])
                self.say("blocked", step_key, line, tr("{name} cannot be added: {reason}", name=_name(line), reason=_ended(why)))
            else:
                said = (
                    tr("{name} could not be built before, and can be tried again.", name=_name(line))
                    if step_key in never
                    else tr("{name} is new.", name=_name(line))
                )
                self.say("add", step_key, line, said, after=above)
            above = step_key
            for gone in after.pop(step_key, []):
                self.lost(before[gone], table, new)

    def is_freed(self, old, new, never):
        """Is the line gone or changed at which a part (or one of the parts of an assembly) stopped?"""
        if "joints" in new:
            return any(use.get("part", use.get("assembly")) in self.freed for use in new["uses"])
        first = next((s["key"] for s in old.get("steps", []) if s["key"] in never), None)
        if first is None:
            return False
        line = next((s for s in new["steps"] if s["key"] == first), None)
        if line is None or not _alike(never[first], line):
            self.freed.add(new["id"])
        return new["id"] in self.freed

    def word(self, key, path, was, says, thing):
        """A text such as the color."""
        held = self.held(key, path)
        mine = held is not None and held != was
        if was == says and not mine or (mine and held == says):
            return
        where = dict(thing, line=1)
        three = {"path": path, "before": was, "new": says, "now": held if mine else was}
        name, what = _quoted(thing["title"]), TEXTS[path]
        three["called"] = tr("{name}: the {what}", name=name, what=what)
        if mine:
            three.update(held=str(held), says=str(says or tr("none")))
        if was == says:
            self.say("keep", key, where, tr("{name}: your {what} {value} stays.", name=name, what=what, value=held), **three)
        elif mine:
            said = tr(
                "{name}: you changed the {what} from {before} to {held}, and the file now says {new}.",
                name=name,
                what=what,
                before=was,
                held=held,
                new=says,
            )
            self.say("conflict", key, where, said, **three)
        else:
            said = tr(
                "{name}: the {what} {before} becomes {new}.",
                name=name,
                what=what,
                before=was or tr("(none)"),
                new=says or tr("(none)"),
            )
            self.say("set", key, where, said, **three)

    # ---- one line of the file

    def step(self, old, new, table):
        key = new["key"]
        if new.get("cannot"):
            said = tr(
                "{name} stays as it is, because its new line cannot be converted: {reason}",
                name=_name(new),
                reason=_ended(new["cannot"]),
            )
            self.say("blocked", key, new, said)
            return
        old_values, new_values = values_of(old), values_of(new)
        hands = {}
        for path, was in old_values.items():
            held = self.by_hand(key, path, was, table)
            if held is not None:
                hands[path] = held
        same_form = _form_of(old) == _form_of(new) and old.get("op") == new.get("op")
        changed = {p for p in new_values if p not in old_values or not _same(old_values[p], new_values[p])}
        if not self.is_there(key):
            if new.get("op") == "joint" and not all(self.is_there(k) for k in _uses_of(new)):
                return  # (it went with its part, which is said there)
            if same_form and not changed:
                said = tr("{name}: you removed it, and it stays removed.", name=_name(new))
                self.say("keep", key, new, said, held=tr("stays removed"), says=tr("is made again"))
            else:
                said = tr("{name}: you removed it, and the file changes it.", name=_name(new))
                self.say("conflict", key, new, said, held=tr("stays removed"), says=tr("is made again"))
            return
        self.switched(old, new)
        if self.now.get(key, {}).get("formed"):
            said = tr("{name}: you changed more in it than its numbers, and that stays.", name=_name(new))
            self.say("keep", key, new, said, path="form")
        if not same_form:
            self.remake(old, new, hands, old_values, new_values)
            return
        for path in new_values:
            self.value(old, new, path, old_values[path], new_values[path], hands.get(path), path in changed)
        self.said(old, new)

    def value(self, old, new, path, was, says, held, changed):
        """One number: from the file, from the hand, or from both."""
        three = {"path": path, "before": was, "new": says, "now": was if held is None else held}
        param, unit, key = _is_param(new), _unit(path, new), new["key"]
        what = _name(new) if param else tfmt("{name}: {what}", name=_name(new), what=_called(path, new))
        three["called"] = what
        was, says, held = (None if v is None else _told(path, v, unit) for v in (was, says, held))
        if held is not None:
            three.update(held=held, says=says)
        if held is None:
            if changed:
                self.say("set", key, new, tr("{what} becomes {new} instead of {before}.", what=what, new=says, before=was), **three)
        elif not changed:
            self.say("keep", key, new, tr("{what}: you made it {held}, and it stays so.", what=what, held=held), **three)
        elif not _close(three["now"], three["new"]):
            said = tr("{what}: you changed it from {before} to {held}, and the file now says {new}.", what=what, before=was, held=held, new=says)
            self.say("conflict", key, new, said, **three)

    def switched(self, old, new):
        """Suppressed in the file (//off), or by hand."""
        was, says = bool(old.get("off")), bool(new.get("off"))
        held = bool(self.now.get(new["key"], {}).get("off", was))
        three = {"path": "off", "before": was, "new": says, "now": held}
        if held != was:
            three.update(held=_switch(held), says=_switch(says))
        if was != says and held != says:
            said = (
                tr("{name}: the file switches it off.", name=_name(new))
                if says
                else tr("{name}: the file switches it on again.", name=_name(new))
            )
            self.say("set", new["key"], new, said, **three)
        elif was == says and held != was:
            said = (
                tr("{name}: you switched it off, and it stays so.", name=_name(new))
                if held
                else tr("{name}: you switched it on, and it stays so.", name=_name(new))
            )
            self.say("keep", new["key"], new, said, **three)

    def said(self, old, new):
        """What is written about a line: its note, and a param's label, kind and range."""
        for path in ("note", "label", "kind", "min", "max") if _is_param(new) else ("note",):
            was, says = old.get(path), new.get(path)
            if was == says or (path in ("min", "max") and None not in (was, says) and _same(was, says)):
                continue
            what = SAID_WORDS[path]
            three = {"path": path, "before": was, "new": says, "now": was}
            self.say("set", new["key"], new, tr("{name}: its {what} changes.", name=_name(new), what=what), **three)
        if step_parts.moved(old, new):
            three = {"path": "stands", "before": old["stands"], "new": new["stands"], "now": old["stands"]}
            self.say("set", new["key"], new, tr("{name} stands elsewhere in the STEP file now.", name=_name(new)), **three)

    def remake(self, old, new, hands, old_values, new_values):
        """More than numbers changed: other faces, another shape, one option more."""
        what = _differs(_form_of(old), _form_of(new))
        said = tr("{name} is made again, because this is different: {changes}.", name=_name(new), changes=tjoin(", ", what[:4]))
        self.say("remake", new["key"], new, said, what=what, stands=self.standing(new["key"]))
        for path, held in hands.items():
            unit = _unit(path, new)
            three = {"path": path, "before": old_values[path], "new": new_values.get(path), "now": held}
            if path not in new_values:
                said = tr(
                    "{name}: you changed {what} to {held}, and the new line does not have it any more.",
                    name=_name(new),
                    what=_called(path, old),
                    held=_told(path, held, unit),
                )
                self.say("conflict", new["key"], new, said, held=_told(path, held, unit), says=tr("does not have it"), **three)
            else:
                changed = not _same(old_values[path], new_values[path])
                self.value(old, new, path, old_values[path], new_values[path], held, changed)

    def standing(self, key):
        """What stands on a line and stays, by name."""
        return [name for name in self.now.get(key, {}).get("stood_on_by", []) if name not in self.gone]

    def lost(self, old, table, new):
        """A line that the new file does not have."""
        key = old["key"]
        if not self.is_there(key):
            return
        where = {"file": new["file"], "line": old["line"]}
        broken = [
            f for f in new["findings"] if f["step"] == old["id"] and f["level"] != "note" and f["file"] == new["file"]
        ]
        if broken:
            said = tr("{name} stays as it is, because its new line cannot be read: {reason}", name=_name(old), reason=_ended(broken[0]["reason"]))
            self.say("blocked", key, broken[0], said)
            return
        standing = self.standing(key)
        if standing:
            said = trn(
                "{name} is not in the file any more, but it cannot be removed: {others} stands on it.",
                "{name} is not in the file any more, but it cannot be removed: {others} stand on it.",
                len(standing),
                name=_name(old),
                others=_listed(standing),
            )
            self.say("blocked", key, where, said, stands=standing)
            self.staying.add(key)
            return
        if old.get("op") == "joint" and self.staying.intersection(_uses_of(old)):
            said = tr("{name} is not in the file any more, but it stays with the part that it holds.", name=_name(old))
            self.say("blocked", key, where, said, stands=sorted(self.staying.intersection(_uses_of(old))))
            return
        hands = [p for p, was in values_of(old).items() if self.by_hand(key, p, was, table) is not None]
        if hands:
            said = tr("{name} is not in the file any more, but you changed {what}.", name=_name(old), what=_called(hands[0], old))
            self.say("conflict", key, where, said, before=old_value(old, hands[0]), now=self.held(key, hands[0]),
                     path=hands[0], held=tr("stays, as you changed it"), says=tr("is removed"), called=_name(old))  # fmt: skip
            return
        self.say("remove", key, where, tr("{name} is not in the file any more.", name=_name(old)))

    def lost_thing(self, key, thing):
        """A whole part or assembly that the new design does not have."""
        if not self.is_there(key):
            return
        where = {"file": thing["file"], "line": 1}
        troubles = [f for f in self.new["findings"] if f["level"] != "note"]
        if troubles:
            said = tr(
                "{name} stays, because the new files cannot all be read ({file}, line {line}).",
                name=_quoted(thing["title"]),
                file=troubles[0]["file"],
                line=troubles[0]["line"],
            )
            self.say("blocked", key, where, said)
            return
        standing = self.standing(key)
        if standing:
            said = trn(
                "{name} is not in the design's files any more, but {others} needs it.",
                "{name} is not in the design's files any more, but {others} need it.",
                len(standing),
                name=_quoted(thing["title"]),
                others=_listed(standing),
            )
            self.say("blocked", key, where, said, stands=standing)
        else:
            self.say("remove", key, where, tr("{name} is not in the design's files any more.", name=_quoted(thing["title"])))

    def say(self, do, key, where, sentence, **more):
        out = {"do": do, "key": key, "path": None, "before": None, "new": None, "now": None, "after": None, "held": None, "says": None,
               "called": _name(where) if where.get("title") else ""}  # fmt: skip
        out.update(more)
        file = where.get("file") or self.file
        said = _with_place(sentence, tr("({file}, line {line})", file=file, line=where["line"]))
        out.update(file=file, line=where["line"], say=said)
        self.out.append(out)


def old_value(step, path):
    return values_of(step).get(path)


def _things(plan):
    """{id: PART or ASSEMBLY} in the order of the build."""
    return {t["id"]: t for t in plan.get("parts", []) + [worked_out(a) for a in plan.get("assemblies", [])]}


def worked_out(assembly):
    """An assembly in bare numbers: its own params are no parameters of the design, so what follows from them is
    compared, and changed, by its value."""

    def bare(thing):
        if _is_num(thing):
            return number(thing)
        if isinstance(thing, dict):
            return {key: bare(part) for key, part in thing.items()}
        return [bare(part) for part in thing] if isinstance(thing, list) else thing

    return dict(bare(assembly), params=[])


def _alike(old, new):
    """Does a line say the same as before, numbers and all?"""
    a, b = values_of(old), values_of(new)
    same = old.get("op") == new.get("op") and _form_of(old) == _form_of(new) and bool(old.get("off")) == bool(new.get("off"))
    return same and set(a) == set(b) and all(_same(a[p], b[p]) for p in a)


def _uses_of(joint):
    """The keys of the uses that a joint holds together."""
    thing = joint["key"].rpartition("#")[0]
    return ["%s#%s" % (thing, end["use"]) for end in (joint["a"], joint["b"]) if "use" in end]


def _lines(thing):
    """Every line of a part or an assembly that makes something, in the order of the timeline."""
    uses = thing.get("uses", []) if "joints" in thing else []
    return thing["params"] + uses + thing.get("steps", []) + thing.get("frames", []) + thing.get("joints", [])


def _moved(before, after):
    """The keys that stand elsewhere among the others: all but the longest run that kept its order."""
    place = {key: i for i, key in enumerate(before)}
    ends, last, above = [], [], {}  # (the smallest end of a rising run of each length, and its key)
    for key in after:
        at = bisect.bisect_left(ends, place[key])
        above[key] = last[at - 1] if at else None
        ends[at : at + 1], last[at : at + 1] = [place[key]], [key]
    kept, key = set(), last[-1] if last else None
    while key is not None:
        kept.add(key)
        key = above[key]
    return set(after) - kept


# ---- words for a person


def _quoted(title):
    return '"%s"' % title


def _name(line):
    """ "Rim holes", or for a param its label and name."""
    if _is_param(line):
        return '"%s"' % (line.get("label") or line["id"])
    return _quoted(line["title"])


def _with_place(sentence, place):
    """The sentence with the place in the file before its full stop, in English and as it is shown."""
    if isinstance(sentence, Text) or isinstance(place, Text):
        return pair(_with_place(english(sentence), english(place)), _with_place(shown(sentence), shown(place)))
    end = sentence[-1:] if sentence.endswith((".", "。", "।")) else ""
    return "%s %s%s" % (sentence[: len(sentence) - len(end)], place, end)


def _switch(off):
    return tr("off", about="a step that is switched off") if off else tr("on", about="a step that is switched on")


def _word(name):
    """An option of the language, such as counterbore_d, as a word."""
    return WORDS.get(name) or name.replace("_", " ")


def _ended(sentence):
    return sentence if sentence.endswith((".", "?")) else sentence + "."


def _listed(names):
    names = [_quoted(n.rsplit("#", 1)[-1]) for n in names]
    return names[0] if len(names) == 1 else tr("{names} and {last}", names=", ".join(names[:-1]), last=names[-1])


def _unit(path, thing):
    if _is_param(thing):
        return {"mm": " mm", "deg": " deg", "": ""}.get(thing["unit"], " " + thing["unit"])
    names = [n for n in path.split(".") if not n.isdigit()]
    name = names[-1] if names else ""
    if name in ANGLES and not (name == "point" and len(names) > 1):
        return " deg"
    return "" if name in COUNTS or name in ("z", "x") and "place" in names else " mm"


def _told(path, value, unit):
    return _range(value, unit) if path.startswith("limits.") else _shown(value, unit)


def _range(value, unit):
    low, high = (None if math.isinf(number(v)) else _shown(v, unit) for v in value)
    if low is None and high is None:
        return tr("without limits")
    if low is None:
        return tr("up to {high}", high=high)
    return tr("from {low}", low=low) if high is None else tr("{low} to {high}", low=low, high=high)


def _shown(value, unit):
    if isinstance(value, list):
        return "[%s]" % ", ".join(_shown(v, "") for v in value)
    said = "%.6g%s" % (number(value), unit)
    return "%s (%s)" % (formula(value), said) if formula(value) else said


def shape_of(path, step):
    """("rim", ["pieces", "2", "points", "1"]) of the path of a number in a sketch (the ids of
    shapes have dots too: whole.1), or (None, all of its names)."""
    if path.startswith("shapes."):
        inner = path[len("shapes.") :]
        for shape in sorted((s["id"] for s in step.get("shapes", [])), key=len, reverse=True):
            if inner.startswith(shape + "."):
                return shape, inner[len(shape) + 1 :].split(".")
    return None, path.split(".")


def _called(path, step):
    """shapes.rim.pieces.2.points.1 -> point 1 of the spline (piece 3) of "rim"."""
    shape, names = shape_of(path, step)
    if shape is not None:
        what = _inner(names, next(s for s in step["shapes"] if s["id"] == shape))
        return tr('{what} of "{shape}"', what=what, shape=shape)
    if names[0] == "plane":
        return tr("the place of its plane")
    if names[0] == "limits":
        return tr("the range of its motion")
    if names[0] == "at" and "joint" == step.get("op"):
        return tr("how far along it stands") if names[-1] == "z" else tr("how far it is turned")
    return _inner(names, step)


def _inner(names, shape):
    if names[0] == "pieces" and len(names) > 1:
        pieces = shape.get("pieces", [])
        k = int(names[1])
        kind = pieces[k]["kind"] if k < len(pieces) else tr("piece")
        kind = KINDS.get(kind, kind)
        if len(names) > 3 and names[2] == "points":
            return tr(
                "point {number} of the {kind} (piece {piece})",
                number=int(names[3]) + (0 if k else 1),
                kind=kind,
                piece=k + 1,
            )
        if names[2] == "to":
            return tr("the end of the {kind} (piece {piece})", kind=kind, piece=k + 1)
        if names[2] == "from":
            return tr("the start of the {kind} (piece {piece})", kind=kind, piece=k + 1)
        return tr("the {what} of the {kind} (piece {piece})", what=WORDS.get(names[2], names[2]), kind=kind, piece=k + 1)
    if names[-1].isdigit():
        words = {"points": tr("point"), "at": tr("place"), "size": tr("size"), "corner": tr("corner")}
        return tfmt("{what} {number}", what=words.get(names[0], names[0]), number=int(names[-1]) + 1)
    return tr("the {what}", what=_word(names[-1]))


def _differs(old, new):
    """In a few words: what of a step is there that was not, is gone, or is another one."""
    out = []
    for key in list(new) + [k for k in old if k not in new]:
        if old.get(key) == new.get(key):
            continue
        if key == "shapes":
            shapes = [old[key], new[key]] if key in old and key in new else [{}, {}]
            for name in list(shapes[1]) + [k for k in shapes[0] if k not in shapes[1]]:
                if shapes[0].get(name) != shapes[1].get(name):
                    out.append(_whether(tr('shape "{name}"', name=name), name, *shapes))
        elif key == "import" and key in old and key in new:
            same = old[key].get("step") == new[key].get("step")
            if same and old[key].get("stamp") != new[key].get("stamp"):
                out.append(tr("what is in {file}", file=new[key]["step"]))
            if dict(old[key], stamp="") != dict(new[key], stamp=""):
                out.append(tr("how it takes {file} in", file=new[key].get("step") or new[key].get("part")))
        elif key in ("names", "area"):
            joined = tr("how its shapes are joined")
            if joined not in out:
                out.append(joined)
        else:
            out.append(_whether(_word(key), key, old, new))
    return out or [tr("kind of line")]


def _whether(what, name, old, new):
    if name not in old:
        return tr("{what} (new)", what=what)
    return tr("{what} (gone)", what=what) if name not in new else what
