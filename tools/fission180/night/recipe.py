# SPDX-License-Identifier: LGPL-2.1-or-later
"""Random recipes for parts, and what the maths makes of them (README.md). Plain Python and numpy, no FreeCAD.

A recipe is {"seed", "number", "steps": [...], "edits": [...]}. Every step has an id, says what it does ("do") and
gives plain numbers; a place on another step is said by that step ("on": {"step": id, "end": "top"}), so that it goes
along when that step changes. states(recipe) gives the list of steps that must be in force after building and after
each edit; part(steps) the calculated solid of one state.

    extrude   shape, plane, on | offset, distance (above 0 out of the face it is on), op base | join | cut, through, taper
    hole      at [[u, v], ...], on, d, depth | through, head bore | sink with its sizes
    turn      shape (u: distance from the axis Z, v: height), op base
    corner    kind round | bevel, size, of (step), what upright (corners [..]) | top | bottom | mouth
    shell     thick, open [ends of the base] ([] = closed)
    row       of [steps], by [[dx, dy], n], and [[dx, dy], n]
    around    of [steps], n (a full turn round Z)
    mirror    of [steps], over XZ | YZ

Edits: {"set": id, "to": {field: number}} | {"undo": n} | {"redo": n} | {"off": id} | {"on": id} | {"reopen": 1} |
{"delete": id}."""

import copy
import math

import numpy as np

import sums
from sums import FAR, CannotSay

GRID = 0.5
OUTER = 1.05  # how far beyond a corner's size its two faces have to go on


# -- the state after each edit ---------------------------------------------------------------------
def by_id(steps, name):
    return next(step for step in steps if step["id"] == name)


def needs(steps, name):
    """The step and everything that hangs on it."""
    gone = {name}
    for step in steps:
        uses = set(step.get("uses", ()))
        if uses & gone:
            gone.add(step["id"])
    return gone


def apply(steps, edit):
    """The steps after one change (undo and redo are states()' business)."""
    steps = copy.deepcopy(steps)
    if "set" in edit:
        step = by_id(steps, edit["set"])
        for field, number in edit["to"].items():
            where, key = step, field
            while "." in key:
                head, key = key.split(".", 1)
                where = where[int(head) if isinstance(where, list) else head]
            where[int(key) if isinstance(where, list) else key] = number
    elif "off" in edit:
        for name in needs(steps, edit["off"]):
            by_id(steps, name)["off"] = True
    elif "on" in edit:
        for name in needs(steps, edit["on"]):
            by_id(steps, name).pop("off", None)
    elif "delete" in edit:
        steps = [step for step in steps if step["id"] not in needs(steps, edit["delete"])]
    return steps


def carries_along(steps, edit):
    """This change may move the outline of a later step that was drawn onto an edge of the part (lane_clicks: "tied"), as
    in Fusion: the calculated part would leave it where it is. An outline that touches an axis or an edge ("held") goes on
    touching it when its own size changes: a rectangle 22 wide whose side came to lie on the axis grows away from it."""
    name = next((edit[how] for how in ("set", "off", "on", "delete") if how in edit), None)
    names = [step["id"] for step in steps]
    if name not in names:
        return False
    k = names.index(name)
    if steps[k].get("shape", {}).get("held") and any(key.startswith("shape.") for key in edit.get("to", ())):
        return True
    tied = [step for step in steps[k + 1:] if step.get("tied") or step.get("shape", {}).get("tied")]
    if set(edit.get("to", ("",))) == {"distance"}:  # (an outline drawn from the same side does not see it)
        tied = [step for step in tied if step.get("plane", steps[k]["plane"]) != steps[k]["plane"]]
    return bool(tied)


def in_order(recipe):
    """There is something to undo or redo at every such edit. (A size "changed" to what it is leaves nothing to undo.)"""
    at, most, after = 0, 0, states(recipe)
    for k, edit in enumerate(recipe["edits"]):
        if "reopen" in edit:
            at = most = 0
        elif "undo" in edit or "redo" in edit:
            at += edit.get("redo", 0) - edit.get("undo", 0)
            if not 0 <= at <= most:
                return False
        elif "set" in edit and after[k] == after[k + 1]:
            return False
        else:
            at += 1
            most = at
    return True


def states(recipe):
    """[steps after building, after edit 1, after edit 2, ...]."""
    done, at = [recipe["steps"]], 0
    out = [recipe["steps"]]
    for edit in recipe.get("edits", ()):
        if "undo" in edit:
            at = max(0, at - edit["undo"])
        elif "redo" in edit:
            at = min(len(done) - 1, at + edit["redo"])
        elif "reopen" in edit:
            done, at = [done[at]], 0
        else:
            done = done[: at + 1] + [apply(done[at], edit)]
            at += 1
        out.append(done[at])
    return out


# -- a state as a solid ----------------------------------------------------------------------------
def span(steps, step):
    """(low, high, start, way) of an extrude along its w: way +1 / -1 is where a distance above 0 goes."""
    on = step.get("on")
    if on:
        low, high, _start, _way = span(steps, by_id(steps, on["step"]))
        start, way = (high, 1) if on["end"] == "top" else (low, -1)
    else:
        start, way = step.get("offset", 0.0), 1
    if step["op"] == "cut" and on:
        way = -way
    if step.get("through"):
        return (-FAR, start, start, way) if way < 0 else (start, FAR, start, way)
    if step.get("both"):
        return start - step["distance"] / 2.0, start + step["distance"] / 2.0, start, way
    end = start + way * step["distance"]
    return min(start, end), max(start, end), start, way


def profile(steps, step, stop=None):
    """g(u, v) of an extrude's outline with its upright corners rounded: the distance to its side faces. stop: only by
    the steps before that one."""
    g2 = sums.flat(step["shape"])
    outside, inside = [], {}
    for corner in steps:
        if corner["id"] == stop:
            break
        if corner["do"] == "corner" and corner["of"] == step["id"] and corner["what"] == "upright" and _on(corner):
            points = sums.outline(step["shape"])
            make = sums.corner_round if corner["kind"] == "round" else sums.corner_bevel
            for k in corner["corners"]:
                g, out, reach = make(points, k, corner["size"])
                if out:
                    outside.append(g)
                else:
                    inside[k] = (g, reach)
    others = {k: sums.but_corner(points, k, inside) for k in inside}

    def whole(u, v):
        value = g2(u, v)
        for k, (g, _reach) in inside.items():
            value = np.maximum(g.below(u, v, value, others[k](u, v)), g(u, v))
        for g in outside:
            value = np.minimum(value, g(u, v))
        return value

    return whole


def _inverse(back):
    """The move there of a move back (they turn, mirror and shift: nothing else)."""
    by = back(np.zeros((1, 3)))
    turn = back(np.eye(3)) - by
    return lambda Q: (Q - by) @ turn.T


def _sides(steps, step):
    """Places on the sides of a boss, from just over its foot to just under its top."""
    low, high, _start, _way = span(steps, step)
    corners = sums.outline(step["shape"])
    if corners is None:  # (round: found from its middle outwards)
        (x, y), inside = step["shape"]["at"], sums.flat(step["shape"])
        way = np.linspace(0.0, 2 * math.pi, 48, endpoint=False)
        near, far = np.zeros(48), np.full(48, 1e3)
        for _ in range(50):
            middle = (near + far) / 2.0
            there = inside(x + middle * np.cos(way), y + middle * np.sin(way)) > 0
            near, far = np.where(there, middle, near), np.where(there, far, middle)
        u, v = x + near * np.cos(way), y + near * np.sin(way)
    else:
        rim = np.array(corners, dtype=float)
        part = np.linspace(0.0, 1.0, 12, endpoint=False)[:, None, None]
        u, v = (rim + (np.roll(rim, -1, axis=0) - rim) * part).reshape(-1, 2).T
    return np.concatenate([
        sums.world(step["plane"], u, v, np.full(len(u), low + (high - low) * part)) for part in (0.03, 0.25, 0.5, 0.75, 0.97)])


def _on(step):
    return not step.get("off")


FEET = "feet"  # among open_ends: see Part._boss


def _open(step, end, ends):
    """That end of the step is no outside: a shell takes it away ("top" / "bottom": the first step's), or a boss is on it."""
    return (step["id"], end) in ends or (step.get("op") == "base" and end in ends)


def tool(steps, step, side=None):
    """The solid a step adds or takes away, before patterns: g(P). side: see sums.upright."""
    if step["do"] == "extrude":
        low, high, start, _way = span(steps, step)
        return sums.upright(step["plane"], step["shape"], low, high, step.get("taper", 0.0), start, side)
    if step["do"] == "hole":
        low, high, _s, _w = span(steps, by_id(steps, step["on"]["step"]))
        top, way = (high, -1) if step["on"]["end"] == "top" else (low, 1)
        plane = by_id(steps, step["on"]["step"])["plane"]
        each = [sums.drilled(plane, at, top, way, step) for at in step["at"]]
        return lambda P: np.max([g(P) for g in each], axis=0)
    if step["do"] == "turn":
        return sums.turned("XZ", "Z", step["shape"])
    raise CannotSay(step["do"])


def _copies(steps, step):
    """The moves back of a pattern's or a mirror's copies, the original first."""
    if step["do"] == "mirror":
        return [lambda P: P, sums.flipped(step["over"])]
    if step["do"] == "around":
        return [sums.turn("Z", 360.0 / step["n"] * k) for k in range(step["n"])]
    out = []
    second = step.get("and") or [[0.0, 0.0], 1]
    for i in range(step["by"][1]):
        for j in range(second[1]):
            (ax, ay), (bx, by) = step["by"][0], second[0]
            out.append(sums.shift((ax * i + bx * j, ay * i + by * j, 0.0)))
    return out


class Part:
    """The calculated solid of a state: call it with points; stop: only the steps before this one."""

    def __init__(self, steps, stop=None, corners=None):
        """corners: upright corners count up to this step (default: stop)."""
        self.steps, self.moves, self.stop = steps, [], corners or stop
        for step in steps:
            if step["id"] == stop:
                break
            if _on(step):
                self.moves.append(self._move(step))

    def __call__(self, P, open_ends=()):
        value = None
        for move in self.moves:
            value = move(value, P, open_ends)
        return value

    def _move(self, step):
        steps, do = self.steps, step["do"]
        if do in ("extrude", "hole", "turn"):
            g = tool(steps, step, profile(steps, step, self.stop) if do == "extrude" else None)
            if step.get("op", "cut") == "base":
                if do == "turn":
                    return lambda value, P, ends: g(P)
                return lambda value, P, ends: g(P, _open(step, "bottom", ends), _open(step, "top", ends))
            if step.get("op", "cut") == "cut":
                return lambda value, P, ends: np.minimum(value, -g(P))
            return self._boss(step, g)
        if do in ("row", "around", "mirror"):
            pairs = [(by_id(steps, name), tool(steps, by_id(steps, name))) for name in step["of"]]
            backs = _copies(steps, step)[1:]  # (the original is there already, with what was done to it since)
            bosses = [(one, g) for one, g in pairs if one.get("op", "cut") == "join"]
            put_on = [self._boss(one, g, back, step["id"]) for one, g in bosses for back in backs]
            there = [_inverse(back)(_sides(steps, one)) for one, _g in bosses for back in backs if any(
                other["do"] == "shell" for other in steps)]
            crossing = any((g(back(P)) > 1e-6).any() for i, P in enumerate(there)
                           for k, (g, back) in enumerate((g, back) for _one, g in bosses for back in backs) if k != i)

            def move(value, P, ends):
                if FEET in ends and bosses:
                    if crossing or len(bosses) < len(pairs):
                        raise CannotSay("the hollow of copies that run into each other")
                    for copy in put_on:
                        value = copy(value, P, ends)
                    return value
                for one, g in pairs:
                    for back in backs:
                        at = g(back(P))
                        value = np.maximum(value, at) if one.get("op", "cut") == "join" else np.minimum(value, -at)
                return value

            return move
        if do == "corner":
            return self._corner(step)
        if do == "shell":
            before = Part(steps, step["id"])
            ends = tuple(step["open"]) + (FEET, ("wall", step["thick"]))
            return lambda value, P, _ends: np.minimum(value, step["thick"] - before(P, ends))
        raise CannotSay(do)

    def _boss(self, step, g, back=None, until=None):
        """Put on. For a hollow (FEET in ends) also: how far the outside is from a spot in the body under it, where the
        face it stands on is no outside any more: the hollow goes on into the boss, with the boss's own wall. back,
        until: a copy of it, that the step `until` makes."""
        if step["do"] != "extrude" or not step.get("on"):
            return lambda value, P, ends: np.maximum(value, g(P))
        back = back or (lambda P: P)
        there = _inverse(back)
        before, side = self._under(step, until), profile(self.steps, step, self.stop)
        _low, _high, start, way = span(self.steps, step)
        lean = math.radians(step.get("taper", 0.0))
        beside = (Part(self.steps, until or step["id"])(there(_sides(self.steps, step))) > 1e-6).any()
        over_rim = until is None and self._over_rim(step, start, way)

        def move(value, P, ends):
            if over_rim and FEET in ends:  # (its wall goes on along the bevel, up into the boss)
                raise CannotSay("the hollow of a boss that stands out over a bevel")
            if beside and FEET in ends:  # (some of its sides are inside the part: no outside faces, but g() counts them)
                raise CannotSay("the hollow of a boss that stands half inside the part")
            low, high = _open(step, "bottom", ends), _open(step, "top", ends)
            own_P = back(P)
            both = np.maximum(value, g(own_P, low, high))
            if FEET not in ends:
                return both
            u, v, w = sums.frame(step["plane"], own_P)
            over = (w - start) * way >= 0
            if over.any():  # (of a boss that hangs over the edge, the part beside the body has that face for an outside)
                foot = there(sums.world(step["plane"], u[over], v[over], np.full(over.sum(), start)))
                deep = np.maximum((w[over] - start) * way, before(foot, ends))
                both[over] = np.maximum(both[over], np.minimum(g(own_P[over], low or way > 0, high or way < 0), deep))
            own = (side(u, v) + (w - start) * way * math.tan(lean)) * math.cos(lean)
            under = (own > 0) & ((w - start) * way < 0)
            if under.any():
                deep = np.minimum(own[under], before(P[under], ends))
                if not (high if way > 0 else low):  # (a boss lower than the wall is thick: its own end is nearer)
                    deep = np.minimum(deep, ((_high if way > 0 else _low) - w[under]) * way)
                both[under] = np.maximum(both[under], deep)
            return both

        return move

    def _over_rim(self, step, start, way):
        """Does a boss stand out over a rim that was bevelled or rounded before?"""
        on = step["on"]
        before = self.steps[: self.steps.index(step)]
        if not any(one["do"] == "corner" and (one["of"], one["what"]) == (on["step"], on["end"]) and _on(one) for one in before):
            return False
        u, v, _w = sums.frame(step["plane"], _sides(self.steps, step))
        just_under = sums.world(step["plane"], u, v, np.full(len(u), start - way * 1e-3))
        return bool((Part(self.steps, step["id"])(just_under) < 0).any())

    def _under(self, step, until=None):
        """What a boss stands on, without the face it stands on: g(P, open_ends)."""
        part, on = Part(self.steps, until or step["id"], self.stop), step["on"]
        return lambda P, ends: part(P, tuple(ends) + ((on["step"], on["end"]),))

    def _corner(self, step):
        steps, of, size, kind = self.steps, by_id(self.steps, step["of"]), step["size"], step["kind"]
        if step["what"] == "upright":  # (in the extrude's own outline: see profile)
            if of.get("taper"):
                raise CannotSay("a round on a leaning edge")
            return lambda value, P, ends: value
        a_of, b_of, fills = self.two_faces(step)
        under = self._under(of) if fills else None
        walls = [other["thick"] for other in steps if other["do"] == "shell"]

        def move(value, P, ends):
            if _open(of, step["what"], ends) and kind == "round" and any(("wall", w) in ends for w in walls if w > size):
                return value  # (a round smaller than the wall leaves no mark on the inside of an open rim)
            a, b = a_of(P), b_of(P)
            if fills:
                if FEET in ends:
                    others = np.where(b < 0, under(P, ends), of["distance"] - b)
                    value = sums.below_fill(kind, size, a, b, value, others)
                return np.maximum(value, sums.fill_corner(kind, size, a, b))
            return np.minimum(value, sums.cut_corner(kind, size, a, b))

        return move

    def two_faces(self, step):
        """(distance to the side face, distance to the level face, is it an inside corner) for a rim."""
        steps, of = self.steps, by_id(self.steps, step["of"])
        if step["what"] == "mouth":  # of a hole: the round one it is
            base = by_id(steps, of["on"]["step"])
            low, high, _s, _w = span(steps, base)
            top, way = (high, -1) if of["on"]["end"] == "top" else (low, 1)
            (x, y), r = of["at"][0], of["d"] / 2.0

            def side(P):
                u, v, _ = sums.frame(base["plane"], P)
                return np.hypot(u - x, v - y) - r

            return side, lambda P: (sums.frame(base["plane"], P)[2] - top) * way, False
        low, high, start, way = span(steps, of)
        g2 = profile(steps, of)
        plane = of["plane"]
        if step["what"] == "foot":  # where a boss stands on its face: filled
            return (
                lambda P: -g2(*sums.frame(plane, P)[:2]),
                lambda P: (sums.frame(plane, P)[2] - start) * way,
                True,
            )
        level, sign = (high, -1) if step["what"] == "top" else (low, 1)
        return lambda P: g2(*sums.frame(plane, P)[:2]), lambda P: (sums.frame(plane, P)[2] - level) * sign, False


def _all_round(count=2500):
    """Ways that point evenly in every direction."""
    k = np.arange(count) + 0.5
    height, turn = 1.0 - 2.0 * k / count, math.pi * (1.0 + math.sqrt(5.0)) * k
    flat = np.sqrt(1.0 - height**2)
    return np.stack([flat * np.cos(turn), flat * np.sin(turn), height], axis=1)


def may_be_hollow(steps, P):
    """For each point: is it a whole wall thickness from everything outside, so that a hollow that takes it is right too?
    Where a hole ate an inside corner away, the calculated walls still go on to where they met; Fission's end at the
    hole's own wall. Both keep the wall as thick as was asked."""
    out = np.zeros(len(P), dtype=bool)
    for step in steps:
        if step["do"] == "shell" and _on(step):
            before, ends = Part(steps, step["id"]), tuple(step["open"])
            for i, p in enumerate(P):
                out[i] |= bool((before(p + _all_round() * (0.997 * step["thick"]), ends) > 0).all())
    return out


def surface_of(steps, step):
    """A function that is 0 on the surface this step makes (its copies too), or None (a shell: the inside of others)."""
    if step["do"] in ("extrude", "hole", "turn"):
        return tool(steps, step)
    if step["do"] in ("row", "around", "mirror"):
        made = [(tool(steps, by_id(steps, name)), back) for name in step["of"] for back in _copies(steps, step)[1:]]
        return lambda P: np.max([g(back(P)) for g, back in made], axis=0)
    if step["do"] == "corner":
        size, kind = step["size"], step["kind"]
        if step["what"] == "upright":
            of = by_id(steps, step["of"])
            points = sums.outline(of["shape"])
            make = sums.corner_round if kind == "round" else sums.corner_bevel
            made = [make(points, k, size)[0] for k in step["corners"]]
            return lambda P: np.min([np.abs(g(*sums.frame(of["plane"], P)[:2])) for g in made], axis=0)
        a_of, b_of, fills = Part(steps, step["id"]).two_faces(step)
        make = sums.fill_corner if fills else sums.cut_corner
        return lambda P: make(kind, size, a_of(P), b_of(P))
    return None


def start_spot(steps, step):
    """(plane, w, sign, (u, v) of a spot of the level face it starts on that is really there; None: there is none)."""
    base = by_id(steps, step["on"]["step"])
    low, high, _s, _w = span(steps, base)
    w, sign = (high, 1) if step["on"]["end"] == "top" else (low, -1)
    plane = base["plane"]
    if step["do"] == "hole":
        (x, y), r = step["at"][0], 0.8 * max(step["d"], step.get("head_d", 0.0))
        spots = [(x, y)] + [(x + r * math.cos(t), y + r * math.sin(t)) for t in np.linspace(0, 6.2, 24)]
    else:
        box = flat_box(step["shape"])
        u, v = (a.ravel() for a in np.meshgrid(np.linspace(box[0], box[2], 11), np.linspace(box[1], box[3], 11)))
        order = np.argsort(np.hypot(u - (box[0] + box[2]) / 2, v - (box[1] + box[3]) / 2), kind="stable")
        inside = sums.flat(step["shape"])(u, v) > 0.05
        spots = [(u[i], v[i]) for i in order if inside[i]]
    U, V = np.array([s[0] for s in spots], float), np.array([s[1] for s in spots], float)
    part = Part(steps, step["id"])
    good = part(sums.world(plane, U, V, np.full(len(U), w - sign * 0.05))) > 0.04
    good &= part(sums.world(plane, U, V, np.full(len(U), w + sign * 0.05))) < -0.04
    k = np.flatnonzero(good)
    return plane, w, sign, (float(U[k[0]]), float(V[k[0]])) if len(k) else None


def level_face(steps, step, of, plane, w, sign):
    """The pieces of the level face at `w` of step `of` as they are when `step` comes: [(how far the best spot of it is
    from its outline in steps of the grid, [(u, v, that of this spot), ...])], the roomiest piece first. (A groove across
    a block leaves two faces to click, and a hollow part has nothing but a rim.)"""
    box = flat_box(of["shape"])
    cell = max(box[2] - box[0], box[3] - box[1]) / 80.0
    us, vs = np.arange(box[0] + cell / 2, box[2], cell), np.arange(box[1] + cell / 2, box[3], cell)
    u, v = np.meshgrid(us, vs)
    part = Part(steps, step["id"])

    def at(height):
        return part(sums.world(plane, u.ravel(), v.ravel(), np.full(u.size, height))).reshape(u.shape)

    there = np.pad((at(w - sign * 0.05) > 0.01) & (at(w + sign * 0.05) < -0.01), 1)
    room, left = np.zeros(there.shape, int), there.copy()
    while left.any():
        room += left
        left = _next_to(left, every=True)
    out, todo = [], there.copy()
    while todo.any():
        piece = np.zeros(there.shape, bool)
        piece[np.unravel_index(np.argmax(np.where(todo, room, 0)), room.shape)] = True
        while True:
            more = (_next_to(piece) | piece) & todo
            if (more == piece).all():
                break
            piece = more
        todo &= ~piece
        rows, columns = np.nonzero(piece)
        spots = [(float(us[j - 1]), float(vs[i - 1]), int(room[i, j])) for i, j in zip(rows, columns)]
        out.append((max(spot[2] for spot in spots), spots))
    return sorted(out, key=lambda piece: -piece[0])


def other_areas(steps, step):
    """[(u, v)]: a spot in each area of the shape that the outline of the face it is drawn on (Fission draws it into the
    sketch) cuts off from the area in its middle: a circle that hangs over an edge is two areas to click, not one."""
    if not step.get("on"):
        return []
    plane, w, sign, _spot = start_spot(steps, step)
    box = flat_box(step["shape"])
    n = 41
    us, vs = np.linspace(box[0], box[2], n), np.linspace(box[1], box[3], n)
    u, v = np.meshgrid(us, vs)
    inside = sums.flat(step["shape"])(u.ravel(), v.ravel()).reshape(n, n) > 0.05
    under = Part(steps, step["id"])(sums.world(plane, u.ravel(), v.ravel(), np.full(n * n, w - sign * 0.05))).reshape(n, n) > 0
    left = {(i, j): bool(under[i, j]) for i, j in zip(*np.nonzero(inside))}
    areas = []
    while left:
        first, kind = next(iter(left.items()))
        todo, area = [first], []
        del left[first]
        while todo:
            i, j = todo.pop()
            area.append((i, j))
            for near in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if left.get(near) is kind:
                    del left[near]
                    todo.append(near)
        areas.append(area)
    middle = (n // 2, n // 2)
    out = []
    for area in areas:
        if middle in area:
            continue
        mine = set(area)

        def room(one):
            return min((k for k in range(1, n) for di, dj in ((k, 0), (-k, 0), (0, k), (0, -k), (k, k), (-k, -k), (k, -k), (-k, k))
                        if (one[0] + di, one[1] + dj) not in mine), default=n)

        best = max(area, key=room)
        if room(best) > 1:  # (a sliver of less than two of the grid's steps is not hit by a click either)
            out.append((float(us[best[1]]), float(vs[best[0]])))
    return out


def box_of(steps, room=2.0):
    """A box the whole part is in for sure."""
    low, high = np.full(3, FAR), np.full(3, -FAR)

    def take(plane, u, v, w):
        nonlocal low, high
        P = sums.world(plane, np.array(u, float), np.array(v, float), np.array(w, float))
        low, high = np.minimum(low, P.min(axis=0)), np.maximum(high, P.max(axis=0))

    for step in steps:
        if step.get("op") not in ("base", "join") or not _on(step):
            continue
        reach = flat_box(step["shape"])
        if step["do"] == "turn":
            r = reach[2]
            low = np.minimum(low, (-r, -r, reach[1]))
            high = np.maximum(high, (r, r, reach[3]))
            continue
        a, b, _s, _w = span(steps, step)
        more = abs(math.tan(math.radians(step.get("taper", 0.0)))) * (b - a)
        corners = [(reach[0] - more, reach[1] - more, a), (reach[2] + more, reach[3] + more, b)]
        for u, v, w in corners:
            take(step["plane"], [u], [v], [w])
        if step["op"] == "join":  # (copies of it: round Z as far as it is away, mirrored, in a row)
            for more_step in steps:
                if step["id"] in more_step.get("of", ()) and more_step["do"] in ("row", "around", "mirror"):
                    u, v, w = np.array([(u, v, w) for u in (corners[0][0], corners[1][0])
                                        for v in (corners[0][1], corners[1][1]) for w in (a, b)], float).T
                    P = sums.world(step["plane"], u, v, w)
                    if more_step["do"] == "row":
                        second = more_step.get("and") or [[0.0, 0.0], 1]
                        P = np.concatenate([P + (more_step["by"][0][0] * i + second[0][0] * j,
                                                 more_step["by"][0][1] * i + second[0][1] * j, 0)
                                            for i in range(more_step["by"][1]) for j in range(second[1])])
                    else:  # (round Z or mirrored: the moves back are the same ones)
                        P = np.concatenate([back(P) for back in _copies(steps, more_step)])
                    low, high = np.minimum(low, P.min(axis=0)), np.maximum(high, P.max(axis=0))
    return low - room, high + room


def flat_box(shape):
    points = sums.outline(shape)
    if points:
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        return min(xs), min(ys), max(xs), max(ys)
    (x, y) = shape["at"]
    if shape["kind"] == "circle":
        r = shape["d"] / 2.0
        return x - r, y - r, x + r, y + r
    long, wide = shape["length"] / 2.0 + shape["width"] / 2.0, shape["width"] / 2.0
    a, b = (long, wide) if shape.get("along", "u") == "u" else (wide, long)
    return x - a, y - b, x + a, y + b


# -- is a state one that both ways can make? -------------------------------------------------------
def rim_points(steps, step, count=48):
    """(points on the edge(s) of a corner step, per edge: arrays (P, inward along face one, inward along face two))."""
    of = by_id(steps, step["of"])
    out = []
    if step["what"] == "upright":
        points = sums.outline(of["shape"])
        low, high, _s, _w = span(steps, of)
        for k in step["corners"]:
            here, _sides, outside = sums.upright_edge(points, k)
            one = sums._unit(here, points[k - 1])
            two = sums._unit(here, points[(k + 1) % len(points)])
            w = np.linspace(low, high, count + 2)  # (its ends too: a countersink opens the side only there)
            w[0], w[-1] = low + 0.01, high - 0.01
            out.append((of["plane"], here, one, two, w, outside))
    return out


def corner_fits(steps, step):
    """The two faces of every edge go on cleanly beyond the corner's size, over the whole edge."""
    before = Part(steps, step["id"])
    size = step["size"]
    near = (0.03, 0.35 * size, 0.7 * size, OUTER * size + 0.1)
    if step["what"] == "upright":
        if not _neighbours_fit(sums.outline(by_id(steps, step["of"])["shape"]), step):
            return False
        for plane, here, one, two, w, outside in rim_points(steps, step):
            half = math.acos(max(-1.0, min(1.0, one[0] * two[0] + one[1] * two[1]))) / 2.0
            along = size if step["kind"] == "bevel" else size / math.tan(half)
            for a in (0.03, 0.35 * along, 0.7 * along, OUTER * along + 0.1):
                for ray, other in ((one, two), (two, one)):
                    # a little beside the face, on both sides of it
                    normal = (-ray[1], ray[0])
                    if normal[0] * other[0] + normal[1] * other[1] < 0:
                        normal = (-normal[0], -normal[1])
                    for off, sign in ((0.02, 1), (-0.02, -1)):
                        u = here[0] + ray[0] * a + normal[0] * off
                        v = here[1] + ray[1] * a + normal[1] * off
                        value = before(sums.world(plane, np.full(len(w), u), np.full(len(w), v), w))
                        good = value > 0 if (sign > 0) == outside else value < 0
                        if not good.all():
                            return False
            # nothing else (a pocket, a hole) where the round itself will be
            reach = along
            for a, b in _inside_a_corner(along):
                u = here[0] + reach * (one[0] * a + two[0] * b)
                v = here[1] + reach * (one[1] * a + two[1] * b)
                value = before(sums.world(plane, np.full(len(w), u), np.full(len(w), v), w))
                if not (value > 0 if outside else value < 0).all():
                    return False
        return _takes_the_edge(steps, step)
    for other in before.steps:  # (a rim's round is smaller than the rounds of the corners it runs along)
        if other["id"] == step["id"]:
            break
        if other["do"] == "corner" and other["of"] == step["of"] and other["what"] == "upright" and _on(other):
            if size > (0.9 if other["kind"] == "round" else 1.4) * other["size"]:
                return False
    a_of, b_of, fills = before.two_faces(step)
    P, na, nb = _rim(steps, step)
    if P is None or not fills and size > 0.45 * _depth(steps, step):
        return False
    for t in near:
        for off, inside in ((0.02, True), (-0.02, False)):
            for along, beside in ((na, nb), (nb, na)):
                Q = P + along * t + beside * off
                value = before(Q)
                want = inside != fills
                if not ((value > 0) if want else (value < 0)).all():
                    return False
    if not fills:  # (the rounds of two sides that face each other do not meet: a pin of 9.7 mm has no round of 5)
        across = np.linspace(size, 2.0 * OUTER * size + 0.1, 5)
        if not all((before(P + na * t + nb * 0.02) > 0).all() for t in across):
            return False
        of = by_id(steps, step["of"])
        if of["do"] == "extrude" and of["shape"]["kind"] == "circle" and size > 0.45 * of["shape"]["d"]:
            return False
    for a, b in _inside_a_corner(size):
        value = before(P + na * a * size + nb * b * size)
        if not ((value < 0) if fills else (value > 0)).all():
            return False
    return True


def _takes_the_edge(steps, step):
    """The calculated edge is gone afterwards. A copy that lies on the original (a boss in the middle, half a turn round
    it) keeps its own sharp corners in the sums, where Fission 180 has one body with one edge, and that one is round."""
    after = Part(steps[: [one["id"] for one in steps].index(step["id"]) + 1])
    for plane, here, one, two, w, outside in rim_points(steps, step):
        half = math.acos(max(-1.0, min(1.0, one[0] * two[0] + one[1] * two[1]))) / 2.0
        along = 0.05 * (step["size"] if step["kind"] == "bevel" else step["size"] / math.tan(half))
        u, v = (here[i] + along * (one[i] + two[i]) for i in (0, 1))
        value = after(sums.world(plane, np.full(len(w), u), np.full(len(w), v), w))
        if not (value < 0 if outside else value > 0).all():
            return False
    return True


def _inside_a_corner(size):
    """Spots in the material that a corner's round or bevel takes or adds, as parts of its size: no more than half a
    millimetre from one to the next, the smallest hole (1.8 mm) is not missed."""
    n = max(4, int(math.ceil(size / 0.6)))
    return [(i / n, j / n) for i in range(1, n) for j in range(1, n) if i + j <= n] + [(0.95, 0.1), (0.1, 0.95), (0.65, 0.65)]


def _neighbours_fit(points, step):
    """Two corners of one side share it."""
    n, reach = len(points), {}
    for k in step["corners"]:
        make = sums.corner_round if step["kind"] == "round" else sums.corner_bevel
        reach[k] = make(points, k, step["size"])[2]
    return all(
        reach.get(k, 0.0) + reach.get((k + 1) % n, 0.0) < math.dist(points[k], points[(k + 1) % n]) - 0.1 for k in range(n))


def hole_fits(step):
    """A head is wider than its hole and not as deep."""
    if step.get("head") and step["head_d"] < step["d"] + 0.4:
        return False
    if step.get("head") == "sink":
        deep = (step["head_d"] - step["d"]) / 2.0 / math.tan(math.radians(step["head_angle"] / 2.0))
    else:
        deep = step.get("head_deep", 0.0)
    return bool(step.get("through")) or deep < step["depth"] - 0.2


def on_its_face(steps, step):
    """A single hole starts on the face that was clicked: the middle of it may not lie just beside, where a round of the
    rim took the face away. (The points of a sketch may.)"""
    base = by_id(steps, step["on"]["step"])
    low, high, _s, _w = span(steps, base)
    w, sign = (high, 1) if step["on"]["end"] == "top" else (low, -1)
    part = Part(steps, step["id"])
    U, V = (np.array(a, float) for a in zip(*step["at"]))
    under = part(sums.world(base["plane"], U, V, np.full(len(U), w - sign * 0.002)))
    over = part(sums.world(base["plane"], U, V, np.full(len(U), w + sign * 0.002)))
    return bool((under > 1e-4).all() and (over < -1e-4).all())


def _depth(steps, step):
    of = by_id(steps, step["of"])
    if step["what"] == "mouth":
        base = by_id(steps, of["on"]["step"])
        low, high, _s, _w = span(steps, base)
        return high - low if of.get("through") else of["depth"]
    low, high, _s, _w = span(steps, of)
    return high - low


SIDE = 120  # points on each side of a rim (a notch of 3.5 mm in a side of 93 lay between two of 20: part 22/192)


def _rim(steps, step, count=72):
    """Points round a rim, with the ways inward along the level face (na) and down the side face (nb)."""
    of = by_id(steps, step["of"])
    if step["what"] == "mouth":
        base = by_id(steps, of["on"]["step"])
        plane = base["plane"]
        low, high, _s, _w = span(steps, base)
        level, down = (high, -1.0) if of["on"]["end"] == "top" else (low, 1.0)
        (x, y), r, out = of["at"][0], of["d"] / 2.0, 1.0
    else:
        plane, shape = of["plane"], of["shape"]
        low, high, start, way = span(steps, of)
        if step["what"] == "foot":
            level, down, out = start, float(way), 1.0
        else:
            level, down = (high, -1.0) if step["what"] == "top" else (low, 1.0)
            out = -1.0
        if shape["kind"] != "circle":
            points = sums.outline(shape)
            if points is None or step["what"] == "foot" or not sums.is_convex(shape):
                return None, None, None
            made, na = [], []
            for a, b in zip(points, points[1:] + points[:1]):
                t = np.linspace(0.12, 0.88, SIDE)
                made.append(np.stack([a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t], axis=1))
                (dx, dy) = sums._unit(a, b)
                na.append(np.tile((-dy, dx), (SIDE, 1)))
            uv, nuv = np.concatenate(made), np.concatenate(na)
            P = sums.world(plane, uv[:, 0], uv[:, 1], np.full(len(uv), level))
            return P, sums.world(plane, nuv[:, 0], nuv[:, 1], np.zeros(len(uv))), sums.world(
                plane, np.zeros(len(uv)), np.zeros(len(uv)), np.full(len(uv), down))
        (x, y), r = shape["at"], shape["d"] / 2.0
    t = np.linspace(0, 2 * math.pi, count, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    P = sums.world(plane, x + r * c, y + r * s, np.full(count, level))
    return P, sums.world(plane, out * c, out * s, np.zeros(count)), sums.world(
        plane, np.zeros(count), np.zeros(count), np.full(count, down))


def taper_fits(step):
    """An outline that gets narrower does not close on the way."""
    if step.get("taper", 0.0) >= 0:
        return True
    shape = step["shape"]
    half = min(shape["size"]) / 2.0 if shape["kind"] == "rect" else shape["d"] / 2.0
    return math.tan(math.radians(-step["taper"])) * step["distance"] < half - 0.4


def coarse(steps, stop=None, cells=60_000, thinner=0.0):
    """(inside or not on a grid, volume of one cell). `thinner`: only what is this many cells deep in the material."""
    low, high = box_of(steps, 0.5)
    edge = ((high - low).prod() / cells) ** (1 / 3)
    lines = [np.arange(low[i] + edge * 0.47, high[i], edge) for i in range(3)]
    shape = tuple(len(line) for line in lines)
    P = np.stack([axis.ravel() for axis in np.meshgrid(*lines, indexing="ij")], axis=1)
    return (Part(steps, stop)(P) > thinner * edge).reshape(shape), edge**3


def in_one_piece(full):
    """The cells inside hang together (over their faces)."""
    left = full.copy()
    if not left.any():
        return False
    start = np.unravel_index(int(np.argmax(left)), left.shape)
    front = np.zeros_like(left)
    front[start] = True
    seen = front.copy()
    while front.any():
        grown = np.zeros_like(front)
        for axis in range(3):
            ahead, back = [slice(None)] * 3, [slice(None)] * 3
            ahead[axis], back[axis] = slice(1, None), slice(None, -1)
            grown[tuple(ahead)] |= front[tuple(back)]
            grown[tuple(back)] |= front[tuple(ahead)]
        front = grown & left & ~seen
        seen |= front
    return int(seen.sum()) == int(left.sum())


def _next_to(cells, every=False):
    """The cells with every neighbour (six; four on a flat grid) in `cells`, or with one of them; those in `cells` as
    well."""
    out = cells.copy()
    for axis in range(cells.ndim):
        for way in (1, -1):
            beside = np.zeros_like(cells)
            here, there = [slice(None)] * cells.ndim, [slice(None)] * cells.ndim
            here[axis], there[axis] = (slice(1, None), slice(None, -1)) if way == 1 else (slice(None, -1), slice(1, None))
            beside[tuple(here)] = cells[tuple(there)]
            out = out & beside if every else out | beside
    return out


def pieces(steps):
    """The shares of the calculated part that its pieces have, the largest first: [1.0] when it is in one. What hangs
    together over less than two fifths of a wall (a boss that touches a round rim along a line, the walls of a shell that
    miss the next one by 0.1 mm) counts as apart. Cells far smaller than coarse()'s, without the outermost ones."""
    wall = min([step["thick"] for step in steps if step["do"] == "shell" and _on(step)] or [2.0])
    low, high = box_of(steps, 0.5)
    cells = int(min(4e6, (high - low).prod() / (wall / 5.0) ** 3))
    whole, _cell = coarse(steps, cells=cells)
    # (a gap thinner than a cell can lie between two of them: what is next to it is not deep in the material)
    full = _next_to(whole, every=True) & coarse(steps, cells=cells, thinner=0.4)[0]
    rows = []  # for each axis: which cell is in which row of cells that are all inside, one after the other
    for axis in range(3):
        solid = np.moveaxis(full, axis, 2)
        rows.append(np.cumsum(~solid, axis=2) + (np.arange(solid.shape[0] * solid.shape[1]) * (solid.shape[2] + 1)).reshape(
            solid.shape[0], solid.shape[1], 1))
    found, left, total = [], full.copy(), float(max(int(whole.sum()), 1))
    while left.any() and len(found) < 8:
        seen = np.zeros_like(full)
        seen[np.unravel_index(int(np.argmax(left)), full.shape)] = True
        before = 0
        while int(seen.sum()) != before:  # (whole rows at once: a few rounds, where in_one_piece() goes cell by cell)
            before = int(seen.sum())
            for axis, row in enumerate(rows):
                there = np.moveaxis(seen, axis, 2)
                reached = np.zeros(int(row.max()) + 1, dtype=bool)
                reached[row[there]] = True
                there |= reached[row] & np.moveaxis(full, axis, 2)
        left &= ~seen
        share = int((_next_to(seen) & whole).sum()) / total
        if share > 1e-3:  # (else: a crumb of the cells, in a corner)
            found.append(share)
    return sorted(found, reverse=True)


def falls_apart(steps):
    """Is the calculated part in more than one piece?"""
    return len(pieces(steps)) > 1


def only_touches(steps):
    """Does a boss of these stand on its face along a line only (on the rim of a hollow part that is round at the top, for
    one)? Fission 180 makes that a body of its own, as there is nothing to join."""
    for step in steps:
        if step.get("op") != "join" or not step.get("on") or not _on(step):
            continue
        low, high, start, way = span(steps, step)
        side, before = profile(steps, step, step["id"]), Part(steps, step["id"])
        left, bottom, right, top = flat_box(step["shape"])
        u, v = (axis.ravel() for axis in np.meshgrid(np.linspace(left, right, 120), np.linspace(bottom, top, 120)))
        within = side(u, v) > 0
        u, v = u[within], v[within]
        under = before(sums.world(step["plane"], u, v, np.full(len(u), start - 1e-3 * way)), ((step["on"]["step"], step["on"]["end"]),))
        if not len(u) or under.max() > 0.05:
            continue
        if not any(before(sums.world(step["plane"], u, v, np.full(len(u), w))).max() > 0.05 for w in np.linspace(low, high, 9)[1:-1]):
            return True  # (nor do its sides stand in anything)
    return False


def makeable(steps):
    """Every step does something, corners and shell fit, one piece is left. The maths' own word on it."""
    try:
        for step in steps:
            if not _on(step):
                continue
            if step["do"] == "corner" and not corner_fits(steps, step):
                return False
            if step["do"] == "shell" and not shell_fits(steps, step):
                return False
            if step["do"] == "extrude" and not taper_fits(step):
                return False
            if step["do"] == "hole" and not hole_fits(step):
                return False
            if step.get("on") and start_spot(steps, step)[3] is None:
                return False
            if step["do"] == "hole" and len(step["at"]) == 1 and not on_its_face(steps, step):
                return False
        full, _cell = coarse(steps)
        return bool(full.sum() > 300) and in_one_piece(full) and all(
            _does_something(steps, at) for at, step in enumerate(steps) if _on(step) and at
        )
    except CannotSay:
        return False


def _does_something(steps, at):
    step = steps[at]
    if step["do"] in ("corner", "shell"):
        return True
    before, cell = coarse(steps, step["id"])
    after, _ = coarse(steps, steps[at + 1]["id"] if at + 1 < len(steps) else None)
    return abs(int(before.sum()) - int(after.sum())) * cell > 15.0


def shell_fits(steps, step):
    """The walls leave a hollow, no round is swallowed, and nothing stands on a face that is taken away."""
    before = Part(steps, step["id"])
    for other in steps:
        if other["id"] == step["id"]:
            break
        if other.get("op") == "join" and _on(other):
            first = other
            while first["on"]["step"] != steps[0]["id"]:
                first = by_id(steps, first["on"]["step"])
            if first["on"]["end"] in step["open"]:
                return False
    low, high = box_of(steps, 0.5)
    P = low + np.random.default_rng(3).random((40_000, 3)) * (high - low)
    value = before(P, tuple(step["open"]))
    deep = float(value.max())
    return deep > 1.6 * step["thick"] and all(
        other.get("size", FAR) > step["thick"] * 1.2 or other["size"] < step["thick"] * 0.8
        for other in steps
        if other["do"] == "corner" and _on(other)
    )
