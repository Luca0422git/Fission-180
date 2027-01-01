# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes the recipes up: ordinary tools in sensible sizes, in combinations nobody planned (README.md).

recipe(seed, number) is always the same recipe for the same two numbers. A step or a change that the maths says cannot
be made (a round wider than its face, a pocket that cuts the part in two) is drawn again: what is left has one right
answer, so every difference is somebody's mistake."""

import copy
import random

import numpy as np

import recipe as recipes
import sums

KIND = 2  # raised when what is made up changes: three more nights are worth it then (README.md)

# (diameters that never touch a straight side by a hair: sides are on a grid of 0.25)
ROUND_OFF = (0.14, 0.18, 0.22, 0.3, 0.34)


class Maker:
    def __init__(self, seed, number, size=None):
        self.r = random.Random("%s/%s" % (seed, number))
        self.seed, self.number = seed, number
        self.steps, self.count = [], 0
        self.size = size or self.r.choice([3, 4, 4, 5, 5, 6, 6, 7, 8, 9])

    # -- numbers -----------------------------------------------------------------------------------
    def grid(self, low, high, step=0.5):
        n = int((high - low) / step)
        return round(low + step * self.r.randint(0, max(0, n)), 4)

    def d(self, low, high):
        return round(self.grid(low, max(low, high), 0.5) + self.r.choice(ROUND_OFF), 2)

    def id(self, kind):
        self.count += 1
        return "%s%d" % (kind, self.count)

    # -- the first solid ---------------------------------------------------------------------------
    def corners(self, kind, w, h):
        r = self.r
        if kind == "L":
            a, b = self.grid(0.25 * w, 0.6 * w), self.grid(0.25 * h, 0.6 * h)
            return [[0, 0], [w, 0], [w, b], [a, b], [a, h], [0, h]]
        if kind == "T":
            a, b = self.grid(0.15 * w, 0.35 * w), self.grid(0.3 * h, 0.6 * h)
            return [[0, b], [a, b], [a, 0], [w - a, 0], [w - a, b], [w, b], [w, h], [0, h]]
        if kind == "U":
            a, b = self.grid(0.2 * w, 0.35 * w), self.grid(0.25 * h, 0.6 * h)
            return [[0, 0], [w, 0], [w, h], [w - a, h], [w - a, b], [a, b], [a, h], [0, h]]
        if kind == "slope":
            a, b = self.grid(0.1 * w, 0.35 * w), self.grid(0.0, 0.3 * w)
            return [[0, 0], [w, 0], [w - b, h], [a, h]]
        a, b = self.grid(0.15 * w, 0.4 * w), self.grid(0.15 * h, 0.4 * h)  # one corner cut away
        return [[0, 0], [w, 0], [w, h - b], [w - a, h], [0, h]]

    def base(self):
        r = self.r
        w, h, t = self.grid(24, 110), self.grid(20, 80), self.grid(5, 40)
        plane = r.choice(["XY"] * 6 + ["XZ", "YZ"])
        kind = r.choice(["rect"] * 5 + ["circle"] * 3 + ["L", "L", "T", "U", "slope", "cut", "slot", "turn"])
        step = {"id": self.id("base"), "do": "extrude", "op": "base", "plane": plane, "offset": 0.0, "distance": t}
        if kind == "rect":
            at = [0.0, 0.0] if r.random() < 0.7 else [self.grid(-20, 20), self.grid(-20, 20)]
            step["shape"] = {"kind": "rect", "at": at, "size": [w, h]}
        elif kind == "circle":
            step["shape"] = {"kind": "circle", "at": [0.0, 0.0], "d": self.grid(24, 90)}
        elif kind == "slot":
            step["shape"] = {"kind": "slot", "at": [0.0, 0.0], "length": w, "width": self.grid(16, 40), "along": r.choice("uv")}
        elif kind == "turn":
            r0, r1, r2 = self.grid(3, 10), self.grid(14, 26), self.grid(30, 45)
            a, b = self.grid(5, 15), self.grid(20, 45)
            low = r.choice([0.0, r0])
            step = {"id": step["id"], "do": "turn", "op": "base",
                    "shape": {"kind": "corners", "at": [0, 0],
                              "corners": [[low, 0], [r2, 0], [r2, a], [r1, a], [r1, b], [low, b]]}}
        else:
            corners = self.corners(kind, w, h)
            step["shape"] = {"kind": "corners", "at": [round(-w / 2, 3), round(-h / 2, 3)], "corners": corners}
        self.steps = [step]
        self.fixed = step["do"] == "turn"

    # -- one more step -----------------------------------------------------------------------------
    def spot(self, base, edge=0.0):
        """A place on the level faces of the first solid; edge: how far beyond its box it may be."""
        low_u, low_v, high_u, high_v = recipes.flat_box(base["shape"])
        return [self.grid(low_u - edge, high_u + edge), self.grid(low_v - edge, high_v + edge)]

    def free_end(self, on):
        """The end of a solid that one can build on: of a boss the one away from what it stands on."""
        return on["on"]["end"] if on.get("on") else "top" if self.r.random() < 0.75 else "bottom"

    def on_the_part(self, steps, step):
        """Does each hole start on the part's skin, not in the air and not somewhere inside?"""
        _low, _high, start, way = recipes.span(steps, dict(step, do="extrude", op="cut", distance=1.0, plane=self.steps[0]["plane"]))
        P = sums.world(self.steps[0]["plane"], *np.array([[u, v, start] for u, v in step["at"]], dtype=float).T)
        out = sums.world(self.steps[0]["plane"], *np.array([[0.0, 0.0, -way]]).T)
        part = recipes.Part(steps)
        return bool((part(P + 0.05 * out) < 0).all() and (part(P - 0.05 * out) > 0).all())

    def flat(self, base, small=0.12, big=0.55):
        r = self.r
        low_u, low_v, high_u, high_v = recipes.flat_box(base["shape"])
        w, h = high_u - low_u, high_v - low_v
        at = self.spot(base)
        if r.random() < 0.25:
            at = [round((low_u + high_u) / 2, 3), round((low_v + high_v) / 2, 3)]
        kind = r.choice(["rect", "rect", "circle", "circle", "slot"])
        if kind == "rect":
            return {"kind": "rect", "at": at, "size": [self.grid(max(3, small * w), big * w), self.grid(max(3, small * h), big * h)]}
        if kind == "circle":
            return {"kind": "circle", "at": at, "d": self.d(max(3, small * min(w, h)), big * min(w, h))}
        return {"kind": "slot", "at": at, "length": self.grid(max(3, small * w), big * w), "width": self.d(3, max(4, 0.3 * min(w, h))),
                "along": r.choice("uv")}

    def candidate(self):
        r, steps = self.r, self.steps
        base = steps[0]
        solids = [s for s in steps if s["do"] == "extrude" and s.get("op") in ("base", "join")]
        features = [s for s in steps if s.get("op") in ("cut", "join") or s["do"] == "hole"]
        features = [s for s in features if not any(s["id"] in p.get("of", ()) for p in steps if p["do"] in ("row", "around", "mirror"))]
        kinds = ["pocket"] * 4 + ["boss"] * 3 + ["hole"] * 5 + ["corner"] * 6 + ["cross"] * 2
        if not any(s["do"] == "shell" for s in steps):
            kinds += ["shell"] * 2
        if features:
            kinds += ["pattern"] * 4
        if not solids:  # (a turned part has no sketch plane of its own)
            kinds = ["cross"] * 3 + ["pattern"] * bool(features)
        kind = r.choice(kinds)
        if kind in ("pocket", "boss"):
            on = r.choice(solids)
            end = self.free_end(on)
            low, high, _s, _w = recipes.span(steps, base)
            step = {"id": self.id(kind), "do": "extrude", "op": "cut" if kind == "pocket" else "join", "plane": base["plane"],
                    "on": {"step": on["id"], "end": end}, "shape": self.flat(on if r.random() < 0.8 else base), "uses": [on["id"]]}
            if kind == "pocket" and r.random() < 0.3:
                step["through"] = True
                step["distance"] = 1.0
            else:
                step["distance"] = self.grid(2, max(3, 0.8 * (high - low))) if kind == "pocket" else self.grid(2, 25)
            if r.random() < 0.15 and step["shape"]["kind"] in ("rect", "circle") and not step.get("through"):
                step["taper"] = float(r.choice([-12, -8, -5, -3, 3, 5, 8]))
            return step
        if kind == "cross":  # through the part from the side, both ways from the middle plane
            plane = r.choice([p for p in ("XY", "XZ", "YZ") if p != base.get("plane", "XY")])
            low, high = recipes.box_of(steps, 0.0)
            a, b, _c = sums.AXES[plane]
            box = (low[a], low[b], high[a], high[b])
            size = min(box[2] - box[0], box[3] - box[1])
            at = [self.grid(box[0], box[2]), self.grid(box[1], box[3])]
            shape = {"kind": "circle", "at": at, "d": self.d(2, max(3, 0.5 * size))}
            if r.random() < 0.4:
                shape = {"kind": "rect", "at": at, "size": [self.grid(3, max(4, 0.5 * size)), self.grid(3, max(4, 0.5 * size))]}
            return {"id": self.id("cross"), "do": "extrude", "op": "cut", "plane": plane, "offset": 0.0, "shape": shape,
                    "both": True, "distance": 400.0, "uses": [base["id"]]}
        if kind == "hole":
            on = r.choice(solids)
            end = self.free_end(on)
            low, high, _s, _w = recipes.span(steps, base)
            deep = high - low
            step = {"id": self.id("hole"), "do": "hole", "on": {"step": on["id"], "end": end}, "at": [self.spot(on)],
                    "d": self.d(1.5, 11), "uses": [on["id"]]}
            if r.random() < 0.25:
                step["at"] += [self.spot(on) for _ in range(r.choice([1, 2, 3]))]
            if r.random() < 0.5:
                step["through"] = True
            else:
                step["depth"] = self.grid(2, max(3, 0.85 * deep))
                if r.random() < 0.5:
                    step["tip"] = r.choice([118.0, 90.0, 140.0])
            what = r.random()
            if what < 0.25:
                step.update(head="bore", head_d=round(step["d"] + self.grid(1.5, 7), 2),
                            head_deep=self.grid(1, max(1.5, 0.5 * step.get("depth", deep))))
            elif what < 0.5:
                step.update(head="sink", head_d=round(step["d"] + self.grid(1.5, 6), 2), head_angle=r.choice([82.0, 90.0, 120.0]))
            return step
        if kind == "corner":
            of = r.choice(solids + [s for s in features if s["do"] == "hole" and len(s["at"]) == 1 and not s.get("head")])
            size = r.choice([0.5, 1, 1, 1.5, 2, 2, 3, 4, 5, 6, 8])
            step = {"id": self.id("corner"), "do": "corner", "kind": r.choice(["round", "round", "bevel"]), "size": float(size),
                    "of": of["id"], "uses": [of["id"]]}
            points = sums.outline(of["shape"]) if of["do"] == "extrude" else None
            if of["do"] == "hole":
                step["what"] = "mouth"
            elif points and r.random() < 0.6:
                n = len(points)
                step["what"] = "upright"
                step["corners"] = list(range(n)) if r.random() < 0.4 else sorted(r.sample(range(n), r.randint(1, n)))
            else:
                step["what"] = r.choice(["top", "top", "bottom"] if of is base else [self.free_end(of)] * 2 + ["foot"])
            if any(s["do"] == "corner" and s["of"] == step["of"] and s["what"] == step["what"] for s in steps):
                return None
            return step
        if kind == "shell":
            if base["do"] != "extrude" or len(steps) > 4:
                return None
            return {"id": self.id("shell"), "do": "shell", "thick": r.choice([1.0, 1.5, 2.0, 2.5, 3.0]),
                    "open": r.choice([["top"]] * 4 + [["bottom"], ["top", "bottom"], []]), "uses": [base["id"]]}
        one = r.choice(features)
        step = {"id": self.id("pattern"), "of": [one["id"]], "uses": [one["id"]]}
        flat_xy = base["do"] == "extrude" and base["plane"] == "XY"
        what = r.choice(["row", "row", "around", "mirror"])
        if what == "row":
            if not flat_xy:
                return None
            step.update(do="row", by=[[self.grid(4, 25) * r.choice([1, -1]), 0.0], r.randint(2, 5)])
            if r.random() < 0.4:
                step["and"] = [[0.0, self.grid(4, 25) * r.choice([1, -1])], r.randint(2, 3)]
        elif what == "around":
            if not flat_xy or one.get("plane", "XY") != "XY":
                return None
            step.update(do="around", n=r.randint(2, 8))
        else:
            step.update(do="mirror", over=r.choice([p for p in ("XZ", "YZ") if p != base.get("plane")]))
        return step

    # -- changes -----------------------------------------------------------------------------------
    def changes(self, steps):
        """{step id: [(field, how to draw a new number)]}."""
        out = {}
        for step in steps:
            if step.get("off"):
                continue
            can = []
            shape = step.get("shape", {})
            if step["do"] == "extrude" and not step.get("through") and not step.get("both"):
                can.append("distance")
            if shape.get("kind") == "rect":
                can += ["shape.size.0", "shape.size.1"]
            if shape.get("kind") == "circle":
                can.append("shape.d")
            if step["do"] == "hole":
                can += ["d"] + ["depth"] * ("depth" in step) + ["head_d"] * ("head" in step)
            if step["do"] == "corner":
                can.append("size")
            if step["do"] == "shell":
                can.append("thick")
            if step["do"] == "around":
                can.append("n")
            if step["do"] == "row":
                can += ["by.1", "by.0.0"]
            if can:
                out[step["id"]] = can
        return out

    def new_number(self, step, field):
        r, where = self.r, step
        for key in field.split("."):
            where = where[int(key) if isinstance(where, list) else key]
        if field in ("n", "by.1"):
            return r.choice([n for n in range(2, 8) if n != where])
        if field == "size":
            return float(r.choice([s for s in (0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 7) if s != where]))
        if field == "thick":
            return r.choice([s for s in (0.8, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0) if s != where])
        by = r.choice([0.5, 0.7, 0.8, 0.9, 1.1, 1.25, 1.5, 2.0])
        number = max(1.0, round(abs(where) * by * 2) / 2.0) * (1 if where > 0 else -1)
        if field in ("d", "shape.d", "head_d") and step.get("op") != "base":
            number = round(number + r.choice(ROUND_OFF), 2)
        return round(number, 2)

    def edit(self, steps, done, at):
        """(an edit, the steps after it) or None."""
        r = self.r
        kind = r.choice(["set"] * 10 + ["undo"] * 3 + ["redo"] * 3 + ["off", "off", "on", "on", "on", "reopen", "delete"])
        if kind == "undo":
            return ({"undo": r.randint(1, at)}, None) if at else None
        if kind == "redo":
            return ({"redo": r.randint(1, len(done) - 1 - at)}, None) if at < len(done) - 1 else None
        if kind == "reopen":
            return {"reopen": 1}, None
        if kind == "set":
            can = self.changes(steps)
            if not can:  # (a hollow turned part with the wall switched off: nothing on it has a number)
                return None
            name = r.choice(sorted(can))
            step = recipes.by_id(steps, name)
            fields = r.sample(can[name], 1 if r.random() < 0.7 else min(2, len(can[name])))
            edit = {"set": name, "to": {field: self.new_number(step, field) for field in fields}}
        elif kind == "off":
            names = [s["id"] for s in steps[1:] if not s.get("off")]
            if not names:
                return None
            edit = {"off": r.choice(names)}
        elif kind == "on":
            names = [s["id"] for s in steps if s.get("off") and not any(
                recipes.by_id(steps, u).get("off") for u in s.get("uses", ()))]
            if not names:
                return None
            edit = {"on": r.choice(names)}
        else:
            names = [s["id"] for s in steps[1:]]
            if len(names) < 2:
                return None
            edit = {"delete": r.choice(names)}
        after = recipes.apply(steps, edit)
        return (edit, after) if after != steps and recipes.makeable(after) else None

    # -- a whole recipe ----------------------------------------------------------------------------
    def recipe(self, edits=None):
        self.base()
        tries = 0
        while len(self.steps) < self.size and tries < 60:
            tries += 1
            step = self.candidate()
            if step is not None and recipes.makeable(self.steps + [step]) and (
                    step["do"] != "hole" or self.on_the_part(self.steps, step)):
                self.steps.append(step)
        out = {"seed": self.seed, "number": self.number, "steps": copy.deepcopy(self.steps), "edits": []}
        want = self.r.choice([2, 3, 4, 5, 6]) if edits is None else edits
        done, at, tries = [out["steps"]], 0, 0
        while len(out["edits"]) < want and tries < 40:
            tries += 1
            found = self.edit(done[at], done, at)
            if found is None:
                continue
            edit, after = found
            out["edits"].append(edit)
            if "undo" in edit:
                at -= edit["undo"]
            elif "redo" in edit:
                at += edit["redo"]
            elif "reopen" in edit:
                done, at = [done[at]], 0
            else:
                done = done[: at + 1] + [after]
                at += 1
        return out


def recipe(seed, number):
    """Those of 1,000,000 and more are made by hand, which takes its time: shorter."""
    by_hand = number >= 1_000_000
    return Maker(seed, number, size=2 + number % 4 if by_hand else None).recipe(edits=2 + number // 4 % 4 if by_hand else None)


def words(recipe):
    """A recipe in short, for a report."""
    def one(step):
        shape = step.get("shape", {})
        size = {"rect": lambda: "%g x %g" % tuple(shape["size"]), "circle": lambda: "d %g" % shape["d"],
                "slot": lambda: "slot %g x %g" % (shape["length"], shape["width"]),
                "corners": lambda: "%d corners" % len(shape["corners"])}.get(shape.get("kind"), lambda: "")()
        rest = {k: v for k, v in step.items() if k not in ("id", "do", "shape", "uses", "op", "plane")}
        return "%s: %s %s %s" % (step["id"], step.get("op") or step["do"], size, " ".join("%s=%s" % i for i in rest.items()))

    return [one(s) for s in recipe["steps"]] + ["then " + str(e) for e in recipe["edits"]]


if __name__ == "__main__":
    import json
    import sys

    given = [int(a) for a in sys.argv[1:] if a != "--json"]
    seed, first, count = given + [1, 1, 3][len(given):]
    for number in range(first, first + count):
        made = recipe(seed, number)
        print(json.dumps(made) if "--json" in sys.argv else "\n".join(["-- %d/%d" % (seed, number)] + words(made)), flush=True)
