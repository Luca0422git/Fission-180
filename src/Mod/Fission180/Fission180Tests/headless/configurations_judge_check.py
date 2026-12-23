# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configurations, the judge of the checker's round (docs/fission180/dev/tracks/d-check.md): random
designs of 8 to 40 steps (sketches on faces, bosses, holes, rounds, patterns, mirrors, a shelled
box, a split block, a sheet with a flange, two jointed parts) get a random table and are switched
at random, with Undo, Redo, Save, open, wrong values, values typed, columns and rows added and
removed between. After each step the design must be the one built new from that row's values, with
the row's suppressed steps never made at all. Then the faults that were found, one by one.

    FISSION180_SEEDS="21 22" FISSION180_ROUNDS=330 freecadcmd -c "...configurations_judge_check as c; c.main()"

Prints "configurations judge BAD <what>" for every failed check, "configurations judge done <n>".
"""

import copy
import json
import os
import random
import tempfile
import time
import traceback

import FreeCAD as App
import Part

from fission180 import bodies, body_visibility, components, material, parameters, timeline_ops
from fission180 import configurations as conf
from fission180 import configurations_core as core
from fission180 import configurations_export
from fission180.ai import headless

HOST = headless.HeadlessHost()
_count = [0]


class Bad(Exception):
    """The program said no."""


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("configurations judge BAD %s %s" % (what, str(detail)[:1500]), flush=True)
    return ok


def call(tool_, **args):
    answer = headless.call(tool_, args, HOST)
    if answer["is_error"]:
        raise Bad("%s: %s" % (tool_, answer["text"]))
    return answer["text"]


UP = [0, 0, 1]


def TOP(z, near):
    return {"normal": UP, "at": {"axis": "z", "value": z}, "near": near, "count": 1}


BASE = dict(
    width=120.0,
    depth=80.0,
    thick=8.0,
    corner=5.0,
    bore=5.0,
    bossh=6.0,
    bossd=12.0,
    rim=1.0,
    pock=2.0,
    qty=3.0,
    boxw=50.0,
    boxh=20.0,
    wall=2.0,
    edge=2.0,
    sheet=40.0,
    flg=15.0,
    arm=30.0,
    cut=0.0,
)
RANGE = dict(
    width=(110, 120, 140, 155),
    depth=(76, 80, 90),
    thick=(6, 8, 11, 14),
    corner=(2, 5, 7),
    bore=(3, 5, 6.5),
    bossh=(4, 6, 9),
    bossd=(10, 12, 13),
    rim=(0.5, 1, 1.6),
    pock=(1, 2, 3),
    qty=(2, 3),
    boxw=(44, 50, 61),
    boxh=(15, 20, 28),
    wall=(1.2, 2, 3),
    edge=(1, 2, 4),
    sheet=(35, 40, 52),
    flg=(10, 15, 22),
    arm=(30, 36, 42),
)


class Design:
    """ops: [(key, deps, fn(self, v))]; `skip` keys are never made."""

    def __init__(self, name, v, skip=()):
        self.v = dict(BASE, **v)
        self.o = {}
        self.skip = set(skip)
        self.keys = []
        self.deps = {}
        call("new_design", name=name)
        self.doc = App.ActiveDocument
        self.doc.UndoMode = 1
        u = {k: ("%.10g" % x) for k, x in self.v.items() if k not in ("qty", "cut", "fits")}
        call("set_parameter", parameters=u, unit="mm")
        call("set_parameter", name="qty", value=str(self.v["qty"]), unit="")

    def done(self, key):
        return key in self.o

    def step(self, key, deps, tool_, **a):
        """One tool call that is one step `key`."""
        self.keys.append(key)
        self.deps[key] = tuple(deps)
        if key in self.skip or any(d in self.skip for d in deps):
            self.skip.add(key)
            return None
        before = {o.Name for o, _b in timeline_ops.steps(self.doc)}
        text = call(tool_, **a)
        new = [o for o, _b in timeline_ops.steps(self.doc) if o.Name not in before]
        if not new:
            raise Bad("%s %s made no step: %s" % (key, tool_, text))
        self.o[key] = new[-1].Name
        return new[-1].Name

    def sketch(self, key, deps, **a):
        return self.step(key, deps, "create_sketch", name=key, **a)


# -- regions of the plate: centres, relative to the middle; every feature has a place of its own
SPOTS = [
    (-40, -22),
    (-14, -22),
    (14, -22),
    (40, -22),
    (-40, 22),
    (-14, 22),
    (14, 22),
    (40, 22),
    (-27, 0),
    (27, 0),
]


def f_plate(d):
    v = d.v
    d.sketch(
        "S plate",
        [],
        plane="XY",
        geometry=[{"rect": ["-width/2", "-depth/2", "width/2", "depth/2"], "name": "plate"}],
    )
    d.step(
        "Plate", ["S plate"], "extrude", profile=d.o.get("S plate"), distance="thick", name="Plate"
    )


def f_corner(d, spot, r):
    d.step(
        "Corners",
        ["Plate"],
        "fillet",
        edges={
            "type": "line",
            "parallel": UP,
            "count": 4,
            "any_of": [
                {
                    "type": "line",
                    "parallel": UP,
                    "at": [
                        {"axis": "x", "value": sx * d.v["width"] / 2},
                        {"axis": "y", "value": sy * d.v["depth"] / 2},
                    ],
                }
                for sx in (1, -1)
                for sy in (1, -1)
            ],
        },
        radius="corner",
    )


def f_boss(d, spot, r):
    k = "Boss%d" % r
    x, y = SPOTS[spot]
    z = d.v["thick"]
    d.sketch(
        "S " + k,
        ["Plate"],
        face=TOP(z, [x, y, z]),
        geometry=[{"circle": [x, y, "bossd/2"], "name": "c"}],
    )
    d.step(k, ["S " + k], "extrude", profile=d.o.get("S " + k), distance="bossh", operation="join")
    if r % 2 == 0:
        d.step(
            "Rim%d" % r,
            [k],
            "fillet" if r % 4 == 0 else "chamfer",
            edges={
                "type": "circle",
                "radius": d.v["bossd"] / 2,
                "at": {"axis": "z", "value": z + d.v["bossh"]},
                "near": [x, y, z + d.v["bossh"]],
                "count": 1,
            },
            **({"radius": "rim"} if r % 4 == 0 else {"distance": "rim"})
        )
    if r % 3 == 0:
        zt = z + d.v["bossh"]
        d.step(
            "BossHole%d" % r,
            [k],
            "hole",
            face=TOP(zt, [x, y, zt]),
            at=[x, y, zt],
            diameter="bore",
            through_all=True,
        )


def f_hole(d, spot, r):
    x, y = SPOTS[spot]
    z = d.v["thick"]
    k = "Hole%d" % r
    a = dict(through_all=True) if r % 2 else dict(depth="thick/2")
    if r % 3 == 0:
        a.update(hole_type="counterbore", cbore_diameter="bore*2", cbore_depth="thick/4")
    d.step(k, ["Plate"], "hole", face=TOP(z, [x, y, z]), at=[x, y, z], diameter="bore", **a)
    if r % 4 == 1:
        d.step(
            "Mir%d" % r,
            [k],
            "mirror",
            features=[d.o.get(k)],
            plane="YZ" if (x * -1, y) not in d.used else "XZ",
        )


def f_row(d, spot, r):
    x, y = SPOTS[spot]
    z = d.v["thick"]
    k = "Seed%d" % r
    d.step(
        k,
        ["Plate"],
        "hole",
        face=TOP(z, [x - 9, y, z]),
        at=[x - 9, y, z],
        diameter=3,
        through_all=True,
    )
    d.step(
        "Row%d" % r,
        [k],
        "rectangular_pattern",
        features=[d.o.get(k)],
        direction="X",
        quantity=3,
        distance=8,
        distribution="spacing",
        expressions={"quantity": "qty"},
    )


def f_pocket(d, spot, r):
    x, y = SPOTS[spot]
    z = d.v["thick"]
    k = "Pocket%d" % r
    d.sketch(
        "S " + k,
        ["Plate"],
        face=TOP(z, [x, y, z]),
        geometry=[{"rect": [x - 7, y - 5, x + 7, y + 5], "name": "p"}],
    )
    d.step(k, ["S " + k], "extrude", profile=d.o.get("S " + k), distance="-pock", operation="cut")
    if r % 2:
        d.step(
            "PocketR%d" % r,
            [k],
            "fillet",
            edges={
                "type": "line",
                "parallel": UP,
                "count": 4,
                "any_of": [
                    {
                        "type": "line",
                        "parallel": UP,
                        "at": [{"axis": "x", "value": x + a}, {"axis": "y", "value": y + b}],
                    }
                    for a in (7, -7)
                    for b in (5, -5)
                ],
            },
            radius="rim",
        )


def f_ring(d, spot, r):
    # a pocket turned round the origin: fixed place, the middle
    z = d.v["thick"]
    k = "Ring"
    d.sketch("S Ring", ["Plate"], face=TOP(z, [0, 0, z]), geometry=[{"circle": [0, 8, 1.5]}])
    d.step(
        "Ring", ["S Ring"], "extrude", profile=d.o.get("S Ring"), distance="-pock", operation="cut"
    )
    d.step("RingP", ["Ring"], "circular_pattern", features=[d.o.get("Ring")], axis="Z", quantity=5)


def f_box(d, spot, r):
    """A shelled box in a component of its own."""
    v = d.v
    x0 = 200
    d.step("C box", [], "new_component", label="Box")
    d.sketch(
        "S box",
        ["C box"],
        plane="XY",
        geometry=[{"rect": [x0, 0, "200 mm + boxw", 40], "name": "box"}],
    )
    d.step("Box", ["S box"], "extrude", profile=d.o.get("S box"), distance="boxh", name="Box Body")
    if r % 2:
        d.step(
            "BoxR",
            ["Box"],
            "fillet",
            edges={"type": "line", "parallel": UP, "at": {"axis": "x", "value": "max"}, "count": 2},
            radius="edge",
        )
    d.step(
        "Shell",
        ["Box"],
        "shell",
        faces={"normal": UP, "at": {"axis": "z", "value": "max"}, "count": 1},
        thickness="wall",
    )
    if r % 3 == 0:
        d.step(
            "BoxHole",
            ["Box"],
            "hole",
            face={"normal": [-1, 0, 0], "at": {"axis": "x", "value": x0}, "count": 1},
            at=[x0, 20, 8],
            diameter="bore",
            depth=10,
        )
    if r % 5 < 3:
        d.step(
            "BoxMir",
            ["Box"],
            "mirror",
            body=True,
            plane="XZ",
            operation="new_body",
            name="Box Mirror",
        )


def f_split(d, spot, r):
    x0 = -200
    d.step("C block", [], "new_component", label="Block")
    d.sketch(
        "S block",
        ["C block"],
        plane="XZ",
        geometry=[{"rect": ["-200 mm - arm", 0, x0, "boxh"], "name": "b"}],
    )
    d.step(
        "Block", ["S block"], "extrude", profile=d.o.get("S block"), distance=25, name="Block Body"
    )
    if r % 2:
        d.step(
            "BlockE",
            ["Block"],
            "chamfer",
            edges={
                "type": "line",
                "parallel": [0, 1, 0],
                "at": [{"axis": "z", "value": "max"}, {"axis": "x", "value": "max"}],
                "count": 1,
            },
            distance="edge",
        )
    d.sketch("S cut", ["Block"], plane="XY", geometry=[{"line": [x0 - 14, -60, x0 - 14, 60]}])
    d.step(
        "Split",
        ["S cut", "Block"],
        "split_body",
        body=d.o.get("Block"),
        tool={"sketch": d.o.get("S cut"), "curve": 0},
        name="Piece",
    )


def f_sheet(d, spot, r):
    d.step("C sheet", [], "new_component", label="Sheet")
    d.sketch(
        "S sheet", ["C sheet"], plane="XY", geometry=[{"rect": [0, 200, "sheet", 230], "name": "s"}]
    )
    d.step(
        "Sheet", ["S sheet"], "flange", kind="base", profile=d.o.get("S sheet"), name="Sheet Body"
    )
    zt = [b for b in bodies.list_bodies(d.doc) if b.Label == "Sheet Body"] if "Sheet" in d.o else []
    t = zt[0].Shape.BoundBox.ZMax if zt else 1
    d.step(
        "Flange",
        ["Sheet"],
        "flange",
        kind="edge",
        edges={
            "type": "line",
            "parallel": [0, 1, 0],
            "at": [{"axis": "x", "value": "max"}, {"axis": "z", "value": "max"}],
            "count": 1,
        },
        height="flg",
    )
    if r % 2:
        d.step(
            "SheetHole",
            ["Sheet"],
            "hole",
            face={"normal": UP, "at": {"axis": "z", "value": t}, "count": 1},
            at=[10, 215, t],
            diameter="bore",
            through_all=True,
        )


def f_joint(d, spot, r):
    d.step("C arm", [], "new_component", label="Arm")
    d.sketch(
        "S arm", ["C arm"], plane="XY", geometry=[{"rect": [0, -200, "arm", -190], "name": "a"}]
    )
    d.step("Arm", ["S arm"], "extrude", profile=d.o.get("S arm"), distance=5, name="Arm Body")
    d.step("C post", [], "new_component", label="Post")
    d.sketch("S post", ["C post"], plane="XY", geometry=[{"circle": [100, -200, 6]}])
    d.step(
        "Post", ["S post"], "extrude", profile=d.o.get("S post"), distance="boxh", name="Post Body"
    )
    if any(k in d.skip for k in ("Arm", "Post")):
        return
    call("ground", component=d.o["C post"])
    call(
        "joint",
        type=["rigid", "revolute"][r % 2],
        first={
            "component": d.o["C arm"],
            "face": {"normal": [0, 0, -1], "count": 1},
            "snap": "centre",
        },
        second={
            "component": d.o["C post"],
            "face": {"normal": UP, "at": {"axis": "z", "value": "max"}, "count": 1},
            "snap": "centre",
        },
    )


FEATS = [f_corner, f_boss, f_hole, f_row, f_pocket, f_ring, f_box, f_split, f_sheet, f_joint]


def plan(rng, n):
    """[(fn, spot, r)]"""
    once = [f_corner, f_ring, f_box, f_split, f_sheet, f_joint]
    rng.shuffle(once)
    spots = list(range(len(SPOTS)))
    rng.shuffle(spots)
    out = []
    for i in range(n):
        if once and rng.random() < 0.4:
            out.append((once.pop(), None, rng.randrange(60)))
        elif spots:
            out.append(
                (
                    rng.choice([f_boss, f_hole, f_row, f_pocket]),
                    spots.pop(),
                    10 * i + rng.randrange(10),
                )
            )
    return out


def build(recipe, v=None, skip=(), name="Part"):
    d = Design(name, v or {}, skip)
    d.used = {SPOTS[s] for _f, s, _r in recipe if s is not None}
    f_plate(d)
    for fn, s, r in recipe:
        App.setActiveDocument(d.doc.Name)
        if fn not in (f_box, f_split, f_sheet, f_joint):
            call("activate", target=d.o["Plate"]) if d.in_comp else None
            d.in_comp = False
        fn(d, s, r)
        if fn in (f_box, f_split, f_sheet, f_joint):
            d.in_comp = True
        if fn is f_joint or fn is f_box or fn is f_split or fn is f_sheet:
            call("activate", target=d.o["Plate"])
            d.in_comp = False
    d.doc.recompute()
    return d


Design.in_comp = False


def seen(b):
    a = components.container_of(b)
    return bool(body_visibility.drawn(b)) and (a is None or seen(a))


def look(doc):
    out = {}
    for b in bodies.list_bodies(doc):
        if not bodies.has_solid(b) or bodies.in_suppressed_component(b):
            continue
        s = bodies.global_shape(b)
        n = 0
        key = b.Label
        while key in out:
            n += 1
            key = "%s#%d" % (b.Label, n)
        bb = []
        pts = [p.Point for p in s.Vertexes]
        for i in range(3):
            bb += [min(p[i] for p in pts), max(p[i] for p in pts)]
        vol = sum(x.Volume for x in s.Solids)
        cm = [sum(x.Volume * x.CenterOfMass[i] for x in s.Solids) / vol for i in range(3)]
        out[key] = dict(
            volume=vol,
            area=s.Area,
            faces=len(s.Faces),
            box=bb,
            centre=cm,
            mass=material.mass(b),
            valid=s.isValid(),
            mat=material.key_of(b) or material.default_key(),
            shown=seen(b),
        )
    return out


def same(a, b):
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        return abs(a - b) <= 2e-6 * max(1, abs(b))
    return a == b


def diff(g, w, skip=()):
    f = []
    for k in sorted(set(g) | set(w)):
        a, b = g.get(k), w.get(k)
        if a is None or b is None:
            f.append(
                "%s: %s"
                % (k, "missing" if a is None else "should not be there vol %.3f" % a["volume"])
            )
            continue
        for p in a:
            if p not in skip and not same(a[p], b[p]):
                f.append("%s.%s got %s want %s" % (k, p, a[p], b[p]))
    return f


def walk(seed, rounds, seconds=1e9):
    rng = random.Random(seed * 7919)
    FOLDER = tempfile.mkdtemp()

    def bad(*a):
        check(False, "seed %d" % seed, " ".join(str(x)[:900] for x in a))

    rec = plan(rng, rng.randint(4, 13))
    base = build(rec)
    keys = base.keys
    if parameters.broken_problems(base.doc):
        bad("base broken")
    # columns: what they can be
    PAR = [k for k in RANGE if k != "qty"] + ["qty"]
    SUP = [k for k in keys if k not in ("Plate", "S plate")]
    MATS = ["steel", "pla", "abs", "aluminium"]
    BODY = lambda doc, l: [b for b in bodies.list_bodies(doc) if b.Label == l][0]

    def closure(off):
        off = set(off)
        for k in keys:
            if any(x in off for x in base.deps[k]):
                off.add(k)
        return off

    cache = {}

    def fresh(spec):
        vals = {k: v for (t, k), v in spec.items() if t == "p"}
        off = closure(k for (t, k), v in spec.items() if t == "s" and v)
        key = json.dumps([sorted(vals.items()), sorted(off), spec[("m", "")], spec[("v", "")]])
        if key in cache:
            return cache[key]
        was = App.ActiveDocument.Name
        try:
            d = build(rec, vals, off, "Fresh")
            material.assign(BODY(d.doc, "Plate"), spec[("m", "")])
            conf.set_shown(BODY(d.doc, "Plate"), spec[("v", "")])
            b = parameters.broken_problems(d.doc)
            got = look(d.doc)
            if b:
                raise Bad("fresh broken %s" % b)

            cache[key] = got
        except Bad as e:
            cache[key] = None
        for n in list(App.listDocuments()):
            if n.startswith("Fresh"):
                App.closeDocument(n)
        App.setActiveDocument(was)
        return cache[key]

    def randval(c):
        t, k = c
        if t == "p":
            return float(rng.choice(RANGE[k]))
        if t == "s":
            return rng.random() < 0.35
        if t == "m":
            return rng.choice(MATS)
        return rng.random() < 0.7

    def text(c, v):
        if c[0] == "p" and c[1] != "qty" and rng.random() < 0.2:
            return "%.10g in" % (v / 25.4) if rng.random() < 0.5 else "%.10g cm + 0 mm" % (v / 10)
        return ("%.10g" % v) if c[0] == "p" else v

    doc = base.doc
    common = {("p", k): BASE[k] for k in PAR}
    common.update({("s", k): False for k in SUP})
    common[("m", "")] = "steel"
    common[("v", "")] = True
    material.assign(BODY(doc, "Plate"), "steel")

    def aspect(c):
        t, k = c
        if t == "p":
            return conf.aspect_for(doc, "parameter", name=k)
        if t == "s":
            return conf.aspect_for(doc, "suppress", doc.getObject(base.o[k]))
        return conf.aspect_for(doc, {"m": "material", "v": "visible"}[t], BODY(doc, "Plate"))

    allc = [("p", k) for k in PAR] + [("s", k) for k in SUP] + [("m", ""), ("v", "")]
    first = look(doc)
    w = fresh(common)
    if w is None or diff(first, w):
        bad("base differs from itself", w and diff(first, w))
    App.setActiveDocument(doc.Name)
    conf.create(doc)
    can = []
    for c in allc:
        try:
            aspect(c)
            can.append(c)
        except conf.Error:
            pass
    allc = can
    S = {"active": 0, "rows": [], "cols": {}, "common": common, "ids": []}
    cols = rng.sample(allc, min(len(allc), rng.randint(6, 20)))
    ids = conf.add_columns(doc, [aspect(c) for c in cols])
    S["cols"] = dict(zip(cols, ids))
    S["ids"] = [conf.load(doc)["rows"][0]["id"]]
    S["rows"] = [{c: common[c] for c in cols}]

    def spec(i):
        s = dict(S["common"])
        s.update(S["rows"][i])
        return s

    def snapshot():
        return copy.deepcopy(S)

    nrows = rng.randint(4, 7)
    S["ids"] += conf.add_rows(doc, nrows - 1)
    for i in range(1, nrows):
        for t in range(12):
            r = {c: randval(c) for c in cols}
            S["rows"].append(r)
            if len(S["rows"]) == i + 1 and fresh(spec(i)) is not None:
                break
            S["rows"].pop()
        else:
            S["rows"].append(dict(S["rows"][0]))
        conf.set_values(
            doc, S["ids"][i], {S["cols"][c]: text(c, v) for c, v in S["rows"][i].items()}
        )

    trail = []
    hist = []
    redo = []

    def stands(what):
        want = fresh(spec(S["active"]))
        got = look(doc)
        f = diff(got, want) if want is not None else []
        if ("s", "Post") in S["rows"][0] or 1:
            sp = closure(k for (t, k), v in spec(S["active"]).items() if t == "s" and v)
            if sp & {"Post", "C post", "S post"}:
                f = [x for x in f if not x.startswith(("Arm Body.box", "Arm Body.centre"))]
        tb = conf.load(doc)
        if tb["active"] != S["ids"][S["active"]]:
            f.append("active row is wrong")
        for i, rid in enumerate(S["ids"]):
            vals = core.resolve(tb, rid)
            for c, cid in S["cols"].items():
                v = vals.get(cid)
                w = S["rows"][i][c]
                if c[0] == "p":
                    try:
                        x = parameters.read(
                            doc,
                            v,
                            "number" if c[1] == "qty" else "length",
                            unit=None if c[1] == "qty" else "mm",
                        ).value
                    except Exception as e:
                        x = str(e)
                    ok = isinstance(x, float) and abs(x - w) < 1e-6 or x == w
                else:
                    ok = v == w
                if not ok:
                    f.append("cell %d %s says %r not %r" % (i, c, v, w))
        if set(c["id"] for _t, c in core.places(tb)) != set(S["cols"].values()):
            f.append("columns differ")
        b = conf.problems(doc)
        if b:
            f.append("problems: " + b)
        if f:
            bad(
                what,
                "row",
                S["active"],
                f[:6],
                "TRAIL",
                trail[-14:],
                "SPEC",
                {k[1]: v for k, v in spec(S["active"]).items() if k[0] == "p" and v != BASE[k[1]]},
                "OFF",
                [k[1] for k, v in spec(S["active"]).items() if k[0] == "s" and v],
                "REC",
                [(f.__name__, a, b) for f, a, b in rec],
            )
            return False
        return True

    def setS(x):
        nonlocal S
        S = x

    def do(name, fn, change):
        """a table edit; change(S) the model"""
        old = snapshot()
        fn()
        hist.append(old)
        redo.clear()
        change()
        trail.append(name)

    t0 = time.time()
    n = 0
    switches = 0
    good = stands("made")
    while good and n < rounds and time.time() - t0 < seconds:
        n += 1
        x = rng.random()
        try:
            if x < 0.55:
                i = rng.choice([i for i in range(len(S["ids"])) if i != S["active"]])
                switches += 1
                if fresh(spec(i)) is None:
                    continue
                do("->%d" % i, lambda: conf.activate(doc, S["ids"][i]), lambda: S.update(active=i))
            elif x < 0.70 and hist:
                for _ in range(rng.randint(1, min(4, len(hist)))):
                    App.setActiveDocument(doc.Name)
                    call("undo")
                    redo.append(snapshot())
                    setS(hist.pop())
                    trail.append("undo")
                    if not stands("undo"):
                        good = False
                        break
                for _ in range(rng.randint(0, len(redo))):
                    if not good:
                        break
                    App.setActiveDocument(doc.Name)
                    call("redo")
                    hist.append(snapshot())
                    setS(redo.pop())
                    trail.append("redo")
                    if not stands("redo"):
                        good = False
                        break
            elif x < 0.75:
                p = os.path.join(FOLDER, "J.FCStd")
                doc.saveAs(p)
                trail.append("save")
                if rng.random() < 0.7:
                    App.closeDocument(doc.Name)
                    doc = App.openDocument(p)
                    doc.UndoMode = 1
                    hist.clear()
                    redo.clear()
                    trail.append("reopen")
            elif x < 0.83:  # wrong values
                c = rng.choice(list(S["cols"]))
                i = rng.randrange(len(S["ids"]))
                if c[0] == "p":
                    v = rng.choice(
                        [
                            "",
                            "abc",
                            "1/0",
                            "12 kg",
                            "width *",
                            "nosuch + 1",
                            "-",
                            "5 5",
                            "1e999",
                            "12 deg",
                            "0/0",
                        ]
                    )
                    try:
                        conf.set_cell(doc, S["ids"][i], S["cols"][c], v)
                        bad("accepted", c, repr(v), "in row", i)
                        good = False
                    except conf.Error as e:
                        trail.append("wrong %s" % v)
            elif x < 0.91:  # typed
                c = rng.choice(list(S["cols"]))
                i = rng.randrange(len(S["ids"]))
                v = randval(c)
                s2 = snapshot()
                S["rows"][i][c] = v
                ok = fresh(spec(i)) is not None
                setS(s2)
                if ok and v != S["rows"][i][c]:
                    tx = text(c, v)
                    do(
                        "cell %d %s=%s" % (i, c, tx),
                        lambda: conf.set_values(doc, S["ids"][i], {S["cols"][c]: tx}),
                        lambda: S["rows"][i].__setitem__(c, v),
                    )
            elif x < 0.94 and len(S["cols"]) > 2:
                c = rng.choice(list(S["cols"]))
                s2 = snapshot()
                S["common"][c] = S["rows"][S["active"]][c]
                S["cols"].pop(c)
                [r.pop(c) for r in S["rows"]]
                ok = all(fresh(spec(i)) is not None for i in range(len(S["ids"])))
                new = S
                setS(s2)
                if ok:
                    do(
                        "remove %s" % (c,),
                        lambda: conf.remove_column(doc, S["cols"][c]),
                        lambda: setS(new),
                    )
            elif x < 0.97 and len(S["cols"]) < len(allc):
                c = rng.choice([c for c in allc if c not in S["cols"]])
                old = snapshot()
                (cid,) = conf.add_columns(doc, [aspect(c)])
                hist.append(old)
                redo.clear()
                trail.append("add %s" % (c,))
                S["cols"][c] = cid
                for r in S["rows"]:
                    r[c] = S["common"][c]
            elif len(S["ids"]) < 10:
                a = S["active"]
                old = snapshot()
                (rid,) = conf.add_rows(doc, 1)
                hist.append(old)
                redo.clear()
                trail.append("add row")
                S["ids"].append(rid)
                S["rows"].append(dict(S["rows"][a]))
        except Exception as e:
            bad("exception", trail[-10:], traceback.format_exc()[-900:])
            break
        good = good and stands("round %d" % n)
    if good:
        conf.activate(doc, S["ids"][0])
        S["active"] = 0
        trail.append("->0")
        stands("the first again")
    print(
        "configurations judge seed",
        seed,
        "rounds",
        n,
        "switches",
        switches,
        "designs built new",
        len(cache),
        flush=True,
    )


def _table(recipe, columns, rows):
    """A design with a table: (its Design, first row's id, the others' ids, the columns' ids)."""
    d = build(recipe)
    conf.create(d.doc)
    aspects = [
        (
            conf.aspect_for(d.doc, "parameter", name=c)
            if c in BASE
            else conf.aspect_for(d.doc, "suppress", d.doc.getObject(d.o[c]))
        )
        for c in columns
    ]
    ids = dict(zip(columns, conf.add_columns(d.doc, aspects)))
    made = conf.add_rows(d.doc, len(rows))
    for row, values in zip(made, rows):
        conf.set_values(d.doc, row, {ids[k]: v for k, v in values.items()})
    return d, conf.load(d.doc)["rows"][0]["id"], made, ids


def made_bodies_go():
    """A Mirror, a Pattern, a Split, a Move/Copy and an Extrude of two parts switched off, by hand and by a
    row: the bodies they made go, and come back."""

    def base(d, _spot, _r):
        d.sketch("S a", [], plane="XY", geometry=[{"rect": [200, 10, 220, 30]}])
        d.step("A", ["S a"], "extrude", profile=d.o["S a"], distance=10, name="A")

    def two(d):
        d.sketch(
            "S t",
            [],
            plane="XY",
            geometry=[{"rect": [300, 10, 320, 30]}, {"rect": [340, 10, 350, 30]}],
        )
        d.step(
            "X", ["S t"], "extrude", profile=d.o["S t"], distance=10, operation="new_body", name="T"
        )

    def step(tool, **args):
        return lambda d: d.step("X", ["A"], tool, **args)

    def split(d):
        top = {"normal": UP, "at": {"axis": "z", "value": 8.0}, "count": 1}
        d.step(
            "X",
            ["A"],
            "split_body",
            body=d.o["A"],
            tool={"face": top, "of": d.o["Plate"]},
            name="P",
        )

    def moved(d):
        call("move_copy", bodies=[d.o["A"]], move_type="translate", dz=40, copy=True)
        d.o["X"] = timeline_ops.steps(d.doc)[-1][0].Name

    along = dict(direction="X", quantity=3, distance=30, distribution="spacing")
    for name, make, alone in (  # (alone: volumes without the step; the plate is 76800, A 4000 mm3)
        ("two parts", two, [4000, 76800]),
        ("mirror", step("mirror", body=True, plane="XZ", operation="new_body"), [4000, 76800]),
        ("pattern", step("rectangular_pattern", body=True, **along), [4000, 76800]),
        ("split", split, [4000, 76800]),
        ("copy", moved, [4000, 76800]),
    ):
        d = build([(base, None, 0), (lambda d, _s, _r, make=make: make(d), None, 0)])
        doc, volumes = d.doc, lambda: sorted(round(v["volume"]) for v in look(d.doc).values())
        whole = volumes()
        check(len(whole) > 2, "%s: it makes bodies" % name, whole)
        timeline_ops.suppress(doc, [d.o["X"]])
        check(volumes() == alone, "%s off: its bodies go" % name, volumes())
        check(
            not parameters.broken_problems(doc).keys() & {"BaseFeature"},
            "%s off: nothing fails" % name,
        )
        timeline_ops.unsuppress(doc, [d.o["X"]])
        check(volumes() == whole, "%s on: they are back" % name, volumes())
        timeline_ops.suppress(doc, [d.o["X"]])
        App.setActiveDocument(doc.Name)
        call("undo")
        check(volumes() == whole, "%s: undone" % name, volumes())
        App.closeDocument(doc.Name)


def hole_goes_with_its_boss():
    d = build([(f_boss, 3, 39)])
    along = timeline_ops.suppress(d.doc, [d.o["Boss39"]])
    check(d.o["BossHole39"] in along, "a hole in a boss goes off with it", along)
    check(
        not parameters.broken_problems(d.doc),
        "and nothing fails",
        parameters.broken_problems(d.doc),
    )


def jointed_parts_in_every_row():
    """An arm on a post as high as `boxh`: the arm is on top of it in every row, and in its file."""
    rows = [{"boxh": "28 mm"}, {"boxh": "15 mm"}]
    d, first, made, _ids = _table([(f_joint, None, 0)], ["boxh"], rows)
    folder = tempfile.mkdtemp()
    wanted = dict(zip([first] + made, (20.0, 28.0, 15.0)))
    for row in made + [first]:
        conf.activate(d.doc, row)
        low = look(d.doc)["Arm Body"]["box"][4]
        check(abs(low - wanted[row]) < 1e-6, "the arm is on the post", (low, wanted[row]))
    done = configurations_export.export_configurations(d.doc, list(wanted), folder)
    check(len(done["files"]) == 3, "three files", done)
    for path, height in zip(done["files"], wanted.values()):
        arm = [s for s in Part.read(path).Solids if abs(s.Volume - 1500) < 1e-3]
        low = [round(s.BoundBox.ZMin, 4) for s in arm]
        check(low == [height], "in the file too", (os.path.basename(path), low, height))


def column_for_a_step_off_along():
    """Suppress ticked for a rim while its boss is off in this row: by itself the rim is on, and
    the rows with the boss keep it."""
    d, first, (row,), _ids = _table([(f_boss, 3, 32)], ["Boss32"], [{"Boss32": True}])
    whole = look(d.doc)
    conf.activate(d.doc, row)
    rim = d.doc.getObject(d.o["Rim32"])
    check(timeline_ops.is_suppressed(rim), "the rim is off along with its boss")
    conf.add_columns(d.doc, [conf.aspect_for(d.doc, "suppress", rim)])
    conf.activate(d.doc, first)
    check(not diff(look(d.doc), whole), "the first row has its rim", diff(look(d.doc), whole))


def zero_keeps_the_side():
    """A position left of the origin that is 0 in one row: the others stay on their side; a minus typed
    for such a position means that side."""
    d = build([])
    doc, box = d.doc, lambda: [round(x, 3) for x in look(d.doc)["Plate"]["box"][:2]]
    conf.create(doc)
    (aspect,) = [a["aspect"] for a in conf.aspects(doc) if a["label"].startswith("plate.x ")]
    (column,) = conf.add_columns(doc, [aspect])
    (row,) = conf.add_rows(doc)
    first = conf.load(doc)["rows"][0]["id"]
    for text, low in (
        ("60", -60),
        ("-55 mm", -55),
        ("-width / 2", -60),
        ("width / 3", -40),
        ("50", -50),
    ):
        conf.set_cell(doc, first, column, text)
        check(box() == [low, low + 120], "%s typed" % text, box())
        conf.set_cell(doc, row, column, "0")
        conf.activate(doc, row)
        check(box() == [0, 120], "0", box())
        conf.activate(doc, first)
        check(box() == [low, low + 120], "%s again after the row with 0" % text, box())


def a_part_nothing_holds():
    """The post an arm is jointed to is off in two rows: there the arm stands where the original has
    it, whatever row was shown before; moved by hand it keeps that place in that row only; an angle
    it was turned to is there again when the post is."""
    from fission180 import joints

    rows = [{"boxh": "28 mm"}, {"boxh": "15 mm"}, {"Post": True}, {"Post": True, "boxh": "28 mm"}]
    d, first, made, _ids = _table([(f_joint, None, 1)], ["boxh", "Post"], rows)
    doc, every = d.doc, [first] + made
    height = lambda: round(doc.getObject(d.o["C arm"]).Placement.Base.z, 4)
    rng = random.Random(1)
    for _n in range(25):
        at = rng.randrange(5)
        conf.activate(doc, every[at])
        check(height() == (20, 28, 15, 20, 20)[at], "row %d: where the arm stands" % at, height())
        if rng.random() < 0.3:
            App.setActiveDocument(doc.Name)
            call("undo")
            call("redo")
    conf.activate(doc, every[1])
    (joint,) = joints.joints(doc)
    joints.drive(joint, angle=33.0)
    conf.activate(doc, every[3])
    conf.activate(doc, every[1])
    check(abs(joints.value(joint)[0] - 33) < 1e-4, "the angle is kept", joints.value(joint))
    conf.activate(doc, every[3])
    place = App.Placement(App.Vector(5, 6, 70), App.Rotation())
    doc.getObject(d.o["C arm"]).Placement = place
    for at, wanted in ((0, 20), (4, 20), (3, 70), (1, 28), (3, 70)):
        conf.activate(doc, every[at])
        check(height() == wanted, "moved by hand in row 3, now row %d" % at, height())


def an_angle_while_the_joint_rests():
    """45 degrees; then a row at 0 without the post the arm is jointed to; then one at 0 with it: the arm
    came back at 45, and the cell said so too. With the arm's one body off its angle was refused, and
    the row could not be shown."""
    from fission180 import joints

    off = [{}, {"Post": True}, {}, {"Arm": True}]
    d, first, made, ids = _table([(f_joint, None, 1)], ["Post", "Arm"], off)
    doc = d.doc
    (joint,) = joints.joints(doc)
    angle = next(e["aspect"] for e in conf.aspects(doc) if e["aspect"]["kind"] == "joint_value")
    (column,) = conf.add_columns(doc, [angle])
    conf.set_cell(doc, made[0], column, "45")
    conf.set_cell(doc, made[3], column, "30")
    orders = ((0, 1, 2), (0, 1, -1), (2, 1, 0), (0, 3, 2), (2, 3, 0))
    for order in [[made[at] if at >= 0 else first for at in order] for order in orders]:
        for row in order:
            conf.activate(doc, row)
        wanted = 45 if order[-1] == made[0] else 0
        check(abs(joints.value(joint)[0] - wanted) < 1e-4, "at %d" % wanted, joints.value(joint))
        said = core.resolve(conf.load(doc), order[-1])[column]
        check(core.resolve(conf.load(doc), made[3])[column].split()[0] == "30", "the resting one's stays")
        check(said.split()[0] == str(wanted), "the cell: %d" % wanted, said)


def negative_sizes():
    """A width of -20 mm turns a sketch inside out: refused by the AI connector, Change Parameters and
    the table. An offset of -30 mm moves the part, and stays allowed in all three."""
    call("new_design", name="Negative")
    doc = App.ActiveDocument
    call("set_parameter", parameters={"width": "60 mm", "off": "10 mm"}, unit="mm")
    outline = {"rect": ["off", 0, "off + width", 40], "name": "r"}
    call("create_sketch", plane="XY", geometry=[outline], name="Outline")
    call("extrude", profile="Sketch1", distance=10, name="Block")
    box = lambda: [round(x, 3) for x in look(doc)["Block"]["box"][:2]]

    def by_ai(name, text):
        try:
            return call("set_parameter", name=name, value=text) and ""
        except Bad as exc:
            return str(exc)

    def by_window(name, text):
        holder, path = parameters.container(doc), parameters.core.prop_name(name)
        change = lambda: parameters.set_user(doc, name, text)
        return parameters.change_checked(doc, holder, path, change, "%s = %s" % (name, text))

    for way in (by_ai, by_window):
        said = way("width", "-20")
        check("must be more than 0" in said and box() == [10, 70], "%s: -20 wide" % way.__name__, (said, box()))
        check(way("off", "-30") == "" and box() == [-30, 30], "%s: 30 to the left" % way.__name__, box())
        way("off", "10")
    conf.create(doc)
    width, off = conf.add_columns(doc, [conf.aspect_for(doc, "parameter", name=n) for n in ("width", "off")])
    turned, left = conf.add_rows(doc, 2)
    first = conf.load(doc)["rows"][0]["id"]
    conf.set_cell(doc, turned, width, "-20")
    conf.set_cell(doc, left, off, "-30")
    for _n in range(2):
        check("must be more than 0" in conf.activate(doc, turned), "the table: -20 wide is said")
        check("must be more than 0" in conf.problems(doc), "and again when asked")
        check(conf.activate(doc, left) == "" and box() == [-30, 30], "the table: 30 to the left", box())
        check(conf.activate(doc, first) == "" and box() == [10, 70], "the first again", box())
    done = configurations_export.export_configurations(doc, [first, turned, left], tempfile.mkdtemp())
    check(len(done["files"]) == 2 and len(done["failed"]) == 1, "the turned one is no file", done)
    conf.activate(doc, turned)
    conf.set_cell(doc, turned, width, "25")
    check(box() == [10, 35] and conf.problems(doc) == "", "put right in the cell", box())


def cells_say_what_is_off_along():
    """Every step a Suppress column, rows at random: the cells that say a step is off along with another
    are those of the steps that are off, once a row was shown."""
    for seed in (1, 9):
        rng = random.Random(seed * 31)
        d = build(plan(rng, rng.randint(4, 6)))
        doc, keys = d.doc, [k for k in d.keys if k not in ("Plate", "S plate")]
        conf.create(doc)
        aspects = [conf.aspect_for(doc, "suppress", doc.getObject(d.o[k])) for k in keys]
        ids = conf.add_columns(doc, aspects)
        for row in conf.add_rows(doc, 5):
            conf.set_values(doc, row, {i: rng.random() < 0.2 for i in ids})
            conf.activate(doc, row)
            table = conf.load(doc)
            cells = core.resolve(table, row)
            off = {i for i, k in zip(ids, keys) if timeline_ops.is_suppressed(doc.getObject(d.o[k]))}
            said = set(conf.off_along(doc, table).get(row, {}))
            check(said == {i for i in off if not cells[i]}, "seed %d: off along" % seed, said)


FITS = {
    "Screw": ("M5", "M4", "M8", "M10"),
    "Tap": ("M6x1", "M8x1.25", "M10x1.5"),
    "words": ("'S'", "'XL'", "'LONG 12'", "'i'"),
    "Thread": ("M8x1.25", "M8x1"),
}


def fittings(d, _spot, _r):
    """A block with a hole for a screw, a tapped one and letters, and a pin with a thread."""
    from fission180 import text

    fits = d.v["fits"]
    d.sketch("S block", [], plane="XY", geometry=[{"rect": [0, 300, 80, 340], "name": "x"}])
    d.step("Block", ["S block"], "extrude", profile=d.o.get("S block"), distance=12, name="Block")
    at = lambda p: dict(face=TOP(12, p), at=p, through_all=True)
    d.step("Screw", ["Block"], "hole", tap_type="clearance", size=fits["Screw"], **at([15, 320, 12]))
    tap = dict(tap_type="tapped", designation=fits["Tap"])
    d.step("Tap", ["Block"], "hole", **tap, **at([35, 320, 12]))
    d.sketch("S text", ["S block"], plane="XY", offset=12, geometry=[])
    if "S text" in d.o:
        call("sketch_text", sketch=d.o["S text"], text=fits["words"], height=8, corner=[48, 315])
        d.o["words"] = text.texts_of(d.doc.getObject(d.o["S text"]))[0].Name
    d.step("Text", ["S text", "Block"], "extrude", profile=d.o.get("words"), distance=1, operation="join")
    d.sketch("S pin", [], plane="XY", geometry=[{"circle": [0, 400, 4]}])
    pin = dict(profile=d.o.get("S pin"), distance=10, name="Pin", operation="new_body")
    d.step("Pin", ["S pin"], "extrude", **pin)
    faces = {"type": "cylinder", "count": 1}
    d.step("Thread", ["Pin"], "thread", faces=faces, designation=fits["Thread"], modeled=True)


def holes_threads_and_letters():
    """Sizes of holes and threads and the words of a text, with steps off and on at the same switch: every
    row is the design made new. A longer word was broken over two lines in the frame of the first; a hole
    whose block came back in the same switch could not take its size at all; the letters stayed without
    the sketch they are in."""
    from fission180 import text

    first_of = {k: v[0] for k, v in FITS.items()}
    recipe, off_too = [(fittings, None, 0)], ("Block", "S text", "Tap", "Pin")
    d = build(recipe, {"fits": first_of})
    doc = d.doc
    conf.create(doc)
    kinds = {"words": "text", "Thread": "thread_size"}
    aspects = [
        next(
            e["aspect"]
            for e in conf.aspects(doc)
            if e["aspect"]["kind"] == kinds.get(k, "hole_size") and e["aspect"]["object"] == d.o[k]
        )
        for k in FITS
    ] + [conf.aspect_for(doc, "suppress", doc.getObject(d.o[k])) for k in off_too]
    ids = dict(zip(list(FITS) + ["off " + k for k in off_too], conf.add_columns(doc, aspects)))
    rng = random.Random(3)
    rows = {conf.load(doc)["rows"][0]["id"]: (first_of, set())}
    frame = lambda: text.read_frame(doc.getObject(d.o["S text"]), list(doc.getObject(d.o["words"]).FrameIds))
    was = frame()
    for number, row in enumerate(conf.add_rows(doc, 5)):
        fits = {k: rng.choice(v) for k, v in FITS.items()}
        off = {k for k in off_too if number and rng.random() < 0.3}
        off |= {"S text"} if "Block" in off else set()  # (letters can stand alone, and do)
        conf.set_values(doc, row, dict({ids[k]: v for k, v in fits.items()}, **{ids["off " + k]: True for k in off}))
        rows[row] = (fits, off)
    want = {}
    for row, (fits, off) in rows.items():
        new = build(recipe, {"fits": fits}, off, "Fresh")
        want[row] = look(new.doc)
        App.closeDocument(new.doc.Name)
    order = list(rows)[1:] + [rng.choice(list(rows)) for _n in range(5)] + list(rows)[:1]
    for row in order:
        conf.activate(doc, row)
        check(diff(look(doc), want[row]) == [], "fits %s without %s" % rows[row], diff(look(doc), want[row]))
    check(all(near(a, b) for a, b in zip(frame()[2:], was[2:])), "the first frame again", (frame(), was))


def a_thread_goes_through():
    """A modeled thread through a plate that is thicker in another row, or by Change Parameters: it ended
    7.5 mm deep in 20 mm. Another size, with the plate coming back in the same switch."""

    def made(thick, size="M10x1.5"):
        call("new_design", name="Tapped")
        call("set_parameter", parameters={"thick": "%g mm" % thick}, unit="mm")
        call("create_sketch", plane="XY", geometry=[{"rect": [0, 0, 60, 40], "name": "x"}], name="S")
        call("extrude", profile="S", distance="thick", name="B")
        at = [30, 20, thick]
        tap = dict(through_all=True, tap_type="tapped", designation=size, modeled=True)
        call("hole", face=TOP(thick, at), at=at, **tap)
        return App.ActiveDocument

    volume = lambda doc: sum(b.Shape.Volume for b in bodies.list_bodies(doc) if bodies.has_solid(b))
    thick = (6, 20, 12)
    want = [volume(made(6)), volume(made(20)), volume(made(12, "M8x1.25")), 0.0]
    doc = made(6)
    call("set_parameter", parameters={"thick": "20 mm"})
    check(abs(volume(doc) - want[1]) < 0.01, "Change Parameters", (volume(doc), want))
    call("set_parameter", parameters={"thick": "6 mm"})
    conf.create(doc)
    size = next(e["aspect"] for e in conf.aspects(doc) if e["aspect"]["kind"] == "hole_size")
    plate = next(b for b in bodies.list_bodies(doc)).Tip.BaseFeature
    aspects = [conf.aspect_for(doc, "parameter", name="thick"), size, conf.aspect_for(doc, "suppress", plate)]
    column, size, off = conf.add_columns(doc, aspects)
    rows = [conf.load(doc)["rows"][0]["id"]] + conf.add_rows(doc, 3)
    for row, t in zip(rows[1:], thick[1:]):
        conf.set_cell(doc, row, column, "%g mm" % t)
    conf.set_cell(doc, rows[2], size, "M8x1.25")
    conf.set_cell(doc, rows[3], off, True)
    for at in (1, 2, 0, 3, 2, 3, 1):
        conf.activate(doc, rows[at])
        check(abs(volume(doc) - want[at]) < 0.01, "row %d" % at, (volume(doc), want[at]))


def near(a, b):
    return abs(a - b) < 1e-6


def random_designs():
    seeds = os.environ.get("FISSION180_SEEDS", "5 12").split()
    for seed in seeds:
        walk(int(seed), int(os.environ.get("FISSION180_ROUNDS", "10")))
        for name in list(App.listDocuments()):
            App.closeDocument(name)


PARTS = (
    made_bodies_go,
    hole_goes_with_its_boss,
    jointed_parts_in_every_row,
    column_for_a_step_off_along,
    zero_keeps_the_side,
    a_part_nothing_holds,
    an_angle_while_the_joint_rests,
    negative_sizes,
    cells_say_what_is_off_along,
    holes_threads_and_letters,
    a_thread_goes_through,
    random_designs,
)


def main():
    only = os.environ.get("FISSION180_PARTS", "").split()
    for part in [p for p in PARTS if not only or p.__name__ in only]:
        started = time.time()
        try:
            part()
        except Exception as exc:
            check(False, part.__name__, "%s\n%s" % (exc, traceback.format_exc()[-1200:]))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        print("configurations judge %s %.1f s" % (part.__name__, time.time() - started), flush=True)
    print("configurations judge done %d" % _count[0], flush=True)
