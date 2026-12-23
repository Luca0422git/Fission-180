# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configurations, tried to break (track D, docs/fission180/dev/briefs/track-d.md): random
switching on real parts, compared with designs built fresh without a table; run by
Fission180Tests/unit/test_configurations_freecad.py. Prints "configurations search BAD <what>"
for every failed check and "configurations search done <n>" at the end.

    FISSION180_SEED=7 FISSION180_ROUNDS=200 freecadcmd -c "...configurations_search_check as c; c.main()"
"""

import os
import random
import tempfile
import time

import FreeCAD as App

from fission180 import bodies, body_visibility, components
from fission180 import configurations as conf
from fission180 import configurations_core as core
from fission180 import material, parameters, timeline_ops
from fission180.ai import headless

_count = [0]
HOST = headless.HeadlessHost()
SEED = int(os.environ.get("FISSION180_SEED", "20261223"))
ROUNDS = int(os.environ.get("FISSION180_ROUNDS", "50"))
TOP = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
UPRIGHT = {"type": "line", "parallel": [0, 0, 1], "count": 4}


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("configurations search BAD %s %s" % (what, detail), flush=True)
    return ok


def near(got, wanted, what):
    return check(
        abs(got - wanted) < 1e-6 * max(1.0, abs(wanted)), what, "%r, not %r" % (got, wanted)
    )


def refused(fn, words, what):
    try:
        fn()
    except (conf.Error, parameters.core.ParameterError, ValueError) as exc:
        return check(words in str(exc), what, "said: %s" % exc)
    return check(False, what, "not refused")


def call(tool, **args):
    answer = headless.call(tool, args, HOST)
    if answer["is_error"]:
        raise RuntimeError("%s: %s" % (tool, answer["text"]))
    return answer["text"]


def back(doc, tool="undo"):
    """Ctrl+Z / Ctrl+Y (with what the program does after them)."""
    App.setActiveDocument(doc.Name)
    call(tool)


# -- the part ----------------------------------------------------------------------------------
SIZES = {"width": "60 mm", "depth": "40 mm", "thick": "8 mm", "bore": "5 mm", "wall": "thick / 4"}
NAMES = ("Fillet1", "HoleSeat", "Pattern", "Boss", "Chamfer")


def housing(sizes=None, name="Housing"):
    """A real part: a plate with rounded corners, a row of holes, a boss, and a lid in a component
    of its own. {name: object} of what a configuration can change."""
    values = dict(SIZES, **(sizes or {}))
    call("new_design", name=name)
    doc = App.ActiveDocument
    call("set_parameter", parameters=values, unit="mm")
    plate = [{"rect": [0, 0, "width", "depth"], "name": "plate"}]
    call("create_sketch", plane="XY", geometry=plate, name="Plate Sketch")
    sketch = _last(doc, "Sketcher::SketchObject")
    call("extrude", profile=sketch.Name, distance="thick", name="Plate")
    found = {"Plate": _step(doc)}
    call("fillet", edges=UPRIGHT, radius="thick / 2")
    found["Fillet"] = _step(doc)
    call("hole", face=TOP, at=[12, 12, 8], diameter="bore", through_all=True)
    found["Hole"] = _step(doc)
    call(
        "rectangular_pattern",
        features=[found["Hole"].Name],
        direction="X",
        quantity=3,
        distance=12,
        distribution="spacing",
    )
    found["Pattern"] = _step(doc)
    call("create_sketch", face=TOP, geometry=[{"circle": [20, 28, 5]}], name="Boss Sketch")
    call("extrude", profile=_last(doc, "Sketcher::SketchObject").Name, distance=6)
    found["Boss"] = _step(doc)
    call("new_component", label="Lid")
    lid = [{"rect": [100, 0, "100 mm + width", "depth"], "name": "lid"}]
    call("create_sketch", plane="XY", geometry=lid, name="Lid Sketch")
    call(
        "extrude",
        profile=_last(doc, "Sketcher::SketchObject").Name,
        distance="wall",
        name="Lid Body",
    )
    found["LidPlate"] = _step(doc)
    call("chamfer", edges=dict(UPRIGHT), distance=1.5)
    found["Chamfer"] = _step(doc)
    return doc, found


def _last(doc, type_id):
    return [o for o in doc.Objects if o.TypeId == type_id][-1]


def _step(doc):
    """The step made last."""
    steps = [obj for obj, _b in timeline_ops.steps(doc) if not components.is_component(obj)]
    return max((o for o in steps if o.TypeId != "Sketcher::SketchObject"), key=lambda o: o.ID)


def body(doc, label):
    return [b for b in bodies.list_bodies(doc) if b.Label == label][0]


def _seen(b):
    """On the screen: its own eye, and those of the components around it."""
    around = components.container_of(b)
    return bool(body_visibility.drawn(b)) and (around is None or _seen(around))


def look(doc):
    """What a person can see and measure of the design, for a comparison."""
    out = {}
    for b in bodies.list_bodies(doc):
        solid = bodies.has_solid(b)
        shape = bodies.global_shape(b) if solid else None
        box = shape.BoundBox if solid else None
        out[b.Label] = {
            "volume": shape.Volume if solid else 0.0,
            "area": shape.Area if solid else 0.0,
            "faces": len(shape.Faces) if solid else 0,
            "box": (
                [getattr(box, k) for k in ("XMin", "YMin", "ZMin", "XMax", "YMax", "ZMax")]
                if solid
                else []
            ),
            "centre": _centre(shape) if solid else [],
            "mass": material.mass(b) if solid else 0.0,
            "valid": bool(shape.isValid()) if solid else True,
            "material": material.key_of(b) or material.default_key(),
            "shown": _seen(b) if solid else None,
        }
    for name in parameters.own_names(doc):
        value = getattr(parameters.container(doc), parameters.core.prop_name(name))
        out["= " + name] = float(getattr(value, "Value", value))
    return out


def _centre(shape):
    found = [(s.Volume, s.CenterOfMass) for s in shape.Solids]
    whole = sum(v for v, _c in found)
    return [sum(v * c[i] for v, c in found) / whole for i in range(3)]


def differences(got, wanted):
    found = []
    for key in sorted(set(got) | set(wanted)):
        a, b = got.get(key), wanted.get(key)
        if isinstance(a, dict) and isinstance(b, dict):
            for part in a:
                if not _same(a[part], b[part]):
                    found.append("%s %s %s, not %s" % (key, part, a[part], b[part]))
        elif not _same(a, b):
            found.append("%s %s, not %s" % (key, a, b))
    return found


def _same(a, b):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-6 * max(1.0, abs(b))
    return a == b


# -- fifty switches ----------------------------------------------------------------------------
# what each configuration is: sizes, the steps that are off, material of the plate, the lid's eye
ROWS = {
    "First": ({}, (), "steel", True),
    "Wide": ({"width": "90 mm"}, (), "pla", True),
    "Thick": ({"thick": "12 mm", "bore": "6 mm"}, ("Boss",), "steel", False),
    "Plain": ({}, ("Fillet", "Hole", "Boss"), "abs", True),
    "Small": ({"width": "44 mm", "depth": "36 mm", "thick": "4 mm"}, ("Chamfer",), "steel", True),
    "Formula": ({"wall": "thick / 2", "depth": "width / 2 + 10 mm"}, ("Fillet",), "pla", False),
    "Inch": ({"width": "2 1/2 in", "bore": "1/4 in"}, ("LidPlate",), "aluminium", True),
}


def fresh(row):
    """The configuration built as a design of its own, no table."""
    sizes, off, stuff, shown = ROWS[row]
    doc, found = housing(sizes, "Fresh%s" % row)
    if off:
        timeline_ops.suppress(doc, [found[n].Name for n in off])
    material.assign(body(doc, "Plate"), stuff)
    lid = [c for c in components.list_components(doc) if c.Label == "Lid"][0]
    conf.set_shown(lid, shown)
    doc.recompute()
    got = look(doc)
    App.closeDocument(doc.Name)
    return got


def configured(doc, found, names):
    """The table for ROWS, `names` in order. {name: row id}"""
    conf.create(doc)
    lid = [c for c in components.list_components(doc) if c.Label == "Lid"][0]
    wanted = [conf.aspect_for(doc, "parameter", name=n) for n in SIZES]
    steps = ("Fillet", "Hole", "Boss", "LidPlate", "Chamfer")
    wanted += [conf.aspect_for(doc, "suppress", found[n]) for n in steps]
    wanted += [
        conf.aspect_for(doc, "material", body(doc, "Plate")),
        conf.aspect_for(doc, "visible", lid),
    ]
    ids = conf.add_columns(doc, wanted)
    keys = list(SIZES) + list(steps) + ["material", "shown"]
    column = dict(zip(keys, ids))
    first = conf.load(doc)["rows"][0]["id"]
    conf.rename_row(doc, first, names[0])
    made = {names[0]: first}
    for name, row_id in zip(names[1:], conf.add_rows(doc, len(names) - 1)):
        conf.rename_row(doc, row_id, name)
        made[name] = row_id
    for name in names:
        sizes, off, stuff, shown = ROWS[name]
        values = {column[k]: v for k, v in sizes.items()}
        values.update({column[k]: k in off for k in steps})
        values.update({column["material"]: stuff, column["shown"]: shown})
        conf.set_values(doc, made[name], values)
    return made, column


def fifty_switches():
    rng = random.Random(SEED)
    wanted = {name: fresh(name) for name in ROWS}
    doc, found = housing()
    material.assign(body(doc, "Plate"), "steel")
    names = list(ROWS)
    ids, _column = configured(doc, found, names)
    folder = tempfile.mkdtemp()
    now, history = names[0], []
    trail = []

    def cells():
        table = conf.load(doc)
        return {r["name"]: core.resolve(table, r["id"]) for r in table["rows"]}

    typed = cells()

    def stands(what):
        bad = differences(look(doc), wanted[now])
        active = core.active(conf.load(doc))["name"]
        ok = check(not bad and active == now, "%s: %s" % (what, now), (active, bad[:6]))
        same = cells()
        moved = [
            (n, k, same[n][k], typed[n][k])
            for n in typed
            for k in typed[n]
            if same[n][k] != typed[n][k]
        ]
        ok = check(not moved, "%s: %s: every cell says what was typed" % (what, now), moved) and ok
        if not ok:
            print("  trail:", " ".join(trail[-12:]), flush=True)
        return ok

    stands("the table made")
    for n in range(ROUNDS):
        does = rng.random()
        if does < 0.62 or not history:
            before, now = now, rng.choice([x for x in names if x != now])
            history.append(before)
            said = conf.activate(doc, ids[now])
            trail.append("->%s" % now)
            check(said == "", "switch %d to %s says nothing is wrong" % (n, now), said)
        elif does < 0.86:
            steps = rng.randint(1, min(3, len(history)))
            undone = []
            for _s in range(steps):
                back(doc)
                undone.append(now)
                now = history.pop()
                trail.append("undo:%s" % now)
                stands("%d: undo" % n)
            for _s in range(rng.randint(0, steps)):
                back(doc, "redo")
                history.append(now)
                now = undone.pop()
                trail.append("redo:%s" % now)
                stands("%d: redo" % n)
        elif does < 0.93:
            path = os.path.join(folder, "Housing.FCStd")
            doc.saveAs(path) if not doc.FileName else doc.save()
            trail.append("save")
        else:
            path = os.path.join(folder, "Housing.FCStd")
            doc.saveAs(path)
            App.closeDocument(doc.Name)
            doc = App.openDocument(path)
            doc.UndoMode = 1
            history = []
            trail.append("reopen")
        if not stands("round %d" % n):
            break
    print("configurations search trail", " ".join(trail), flush=True)
    App.closeDocument(doc.Name)


# -- random tables -----------------------------------------------------------------------------
def tower(sizes=None, name="Tower"):
    """Steps that hang on each other: a plate, its top pressed up, a corner cut off, a boss on that top, a round at
    its foot, a hole down from its top, a pattern of a pocket, and a second plate."""
    values = dict(
        {"width": "50 mm", "thick": "6 mm", "press": "3 mm", "bore": "4 mm"}, **(sizes or {})
    )
    call("new_design", name=name)
    doc = App.ActiveDocument
    call("set_parameter", parameters=values, unit="mm")
    found = {}

    def sketch(key, **args):
        call("create_sketch", name=key, **args)
        found[key] = _last(doc, "Sketcher::SketchObject")
        return found[key].Name

    def step(key, tool, **args):
        call(tool, **args)
        found[key] = _step(doc)
        return found[key].Name

    base = sketch("Base Sketch", plane="XY", geometry=[{"rect": [0, 0, "width", 40]}])
    step("Plate", "extrude", profile=base, distance="thick", name="Tower Body")
    step("Press", "press_pull", faces=TOP, distance="press")
    far = [{"axis": "x", "value": "max"}, {"axis": "y", "value": "max"}]
    corner = {"type": "line", "parallel": [0, 0, 1], "at": far, "count": 1}
    step("Corner", "chamfer", edges=corner, distance=5)  # (every later edge has another number)
    foot = sketch("Boss Sketch", face=TOP, geometry=[{"circle": [30, 20, 8]}])
    step("Boss", "extrude", profile=foot, distance=10)
    rim = {"type": "circle", "radius": 8, "at": {"axis": "z", "value": "max"}, "count": 1}
    step("Round", "fillet", edges=rim, radius=1)
    step("Hole", "hole", face=TOP, at=[30, 20, 19], diameter="bore", through_all=True)
    slot = sketch("Slot Sketch", plane="XY", geometry=[{"rect": [5, 5, 9, 11]}])
    step("Slot", "extrude", profile=slot, distance=2, operation="cut")
    step(
        "Slots",
        "rectangular_pattern",
        features=[found["Slot"].Name],
        direction="Y",
        quantity=2,
        distance=12,
        distribution="spacing",
    )
    other = sketch(
        "Other Sketch", plane="XY", geometry=[{"rect": [80, 0, "80 mm + width / 2", 10]}]
    )
    step(
        "Other", "extrude", profile=other, distance="thick", operation="new_body", name="Other Body"
    )
    return doc, found


TOWER_SIZES = {
    "width": ("50 mm", "64 mm", "thick * 8"),
    "thick": ("6 mm", "9 mm", "1/4 in"),
    "press": ("3 mm", "5 mm"),
    "bore": ("4 mm", "5.5 mm"),
}
TOWER_STEPS = (  # (every step but its first sketch: tower()'s names, in order)
    *("Plate", "Press", "Corner", "Boss Sketch", "Boss", "Round"),
    *("Hole", "Slot Sketch", "Slot", "Slots", "Other Sketch", "Other"),
)


_ALONE = {}  # {(sizes, steps off): what _alone() measured}: the first row is in every table


def _alone(rows):
    """{row: (look, steps told as failing)}: each row as a design of its own, with the row's
    sizes and those steps suppressed, no table."""
    wanted = {}
    for name, (sizes, off) in rows.items():
        row = (tuple(sorted(sizes.items())), tuple(off))
        if row in _ALONE:
            wanted[name] = _ALONE[row]
            continue
        other, there = tower(sizes, "Fresh")
        if off:
            timeline_ops.suppress(other, [there[k].Name for k in off])
        other.recompute()
        broken = parameters.broken_problems(other)
        on = [n for n in broken if conf._told_at(other, other.getObject(n), True)]
        wanted[name] = _ALONE[row] = look(other), on
        App.closeDocument(other.Name)
    return wanted


def _tower_table(rows):
    """A tower with `rows` ({name: (sizes, suppressed steps)}, "R0" first: as it was drawn) as its
    configurations: (design, {row: id}, {what: column id})."""
    doc, found = tower()
    steps = list(TOWER_STEPS)
    conf.create(doc)
    aspects = [conf.aspect_for(doc, "parameter", name=n) for n in TOWER_SIZES]
    aspects += [conf.aspect_for(doc, "suppress", found[k]) for k in steps]
    column = dict(zip(list(TOWER_SIZES) + steps, conf.add_columns(doc, aspects)))
    ids = {"R0": conf.load(doc)["rows"][0]["id"]}
    ids.update(zip(list(rows)[1:], conf.add_rows(doc, len(rows) - 1)))
    for name, (sizes, off) in rows.items():
        if name != "R0":
            values = {column[k]: v for k, v in sizes.items()}
            values.update({column[k]: k in off for k in steps})
            conf.set_values(doc, ids[name], values)
    return doc, ids, column


# (tables and trails the random ones found, 2026-12-23: a round came back on a corner of the
# plate, a boss at the height of another row, a bevel that was there or not by the row before)
FOUND = [
    (
        {
            "R0": ("", ""),
            "R1": ("64 mm|9 mm|3 mm|4 mm", "Boss Sketch|Other Sketch|Other"),
            "R3": ("50 mm|1/4 in|5 mm|5.5 mm", "Plate|Boss|Round"),
            "R4": ("thick * 8|6 mm|5 mm|4 mm", "Hole|Other Sketch"),
            "R5": ("64 mm|1/4 in|3 mm|4 mm", "Plate|Press|Hole|Slot Sketch|Other"),
        },
        "R3 R1 R5 R4",
    ),
    (
        {
            "R0": ("", ""),
            "R2": ("64 mm|9 mm|3 mm|4 mm", "Press|Boss Sketch"),
            "R3": ("50 mm|9 mm|5 mm|4 mm", "Round"),
        },
        "R3 R2 R0",
    ),
    (
        {
            "R0": ("", ""),
            "R1": ("50 mm|6 mm|3 mm|4 mm", "Corner"),
            "R2": ("64 mm|1/4 in|5 mm|4 mm", "Slots"),
            "R5": ("64 mm|1/4 in|5 mm|5.5 mm", "Press|Boss|Slot Sketch|Slot|Other"),
        },
        "R1 R5 R2 R5 R1 R5",
    ),
    (
        {
            "R0": ("", ""),
            "R1": ("64 mm|6 mm|3 mm|5.5 mm", "Slot Sketch|Slot"),
            "R2": ("thick * 8|1/4 in|5 mm|4 mm", "Corner|Boss Sketch|Slot|Slots|Other"),
            "R4": ("thick * 8|9 mm|3 mm|4 mm", "Plate|Hole"),
            "R5": ("64 mm|9 mm|3 mm|4 mm", "Press|Boss Sketch|Slot|Other Sketch"),
            "R6": ("64 mm|9 mm|5 mm|5.5 mm", "Plate|Press|Boss Sketch|Slot Sketch|Other"),
        },
        "R1 R2 R5 R0 R5 R2 R6 R4",
    ),
    (
        {
            "R0": ("", ""),
            "R1": ("50 mm|1/4 in|3 mm|5.5 mm", "Corner|Slots|Other Sketch"),
            "R4": ("64 mm|9 mm|3 mm|4 mm", "Plate|Boss|Slots|Other Sketch"),
        },
        "R1 R4 R0",
    ),
    (
        {
            "R0": ("", ""),
            "R2": ("64 mm|1/4 in|5 mm|5.5 mm", "Other"),
            "R5": ("thick * 8|9 mm|5 mm|5.5 mm", "Press|Hole|Other Sketch"),
        },
        "R2 R5",
    ),
]


def trails_found():
    """FOUND: every row is the part it is alone, and its cells stay as typed."""
    for number, (rows, trail) in enumerate(FOUND):
        split = lambda text: text.split("|") if text else []
        rows = {n: (dict(zip(TOWER_SIZES, split(s))), split(off)) for n, (s, off) in rows.items()}
        wanted = _alone(rows)
        doc, ids, column = _tower_table(rows)
        for name in trail.split():
            conf.activate(doc, ids[name])
            bad = differences(look(doc), wanted[name][0])
            check(
                not bad, "found %d: %s in %s is what it is alone" % (number, name, trail), bad[:5]
            )
            table = conf.load(doc)
            cells = {n: core.resolve(table, i) for n, i in ids.items()}
            off = {n: [k for k in TOWER_STEPS if cells[n][column[k]]] for n in rows}
            same = all(set(off[n]) == set(rows[n][1]) for n in rows)
            check(same, "found %d: every cell as typed after %s" % (number, name), off)
        App.closeDocument(doc.Name)


def random_tables():
    """Tables made at random, every step a column, also those that hang on each other; each row
    compared with the same design with the row's sizes and those steps suppressed, no table."""
    for table_no in range(int(os.environ.get("FISSION180_TABLES", "2"))):
        rng = random.Random(SEED * 100 + table_no)
        rows = {}
        for number in range(6):
            off = [k for k in TOWER_STEPS if rng.random() < 0.22] if number else []
            sizes = {k: rng.choice(v) for k, v in TOWER_SIZES.items()} if number else {}
            rows["R%d" % number] = (sizes, off)
        wanted = _alone(rows)
        doc, ids, column = _tower_table(rows)
        table = conf.load(doc)
        typed = {n: core.resolve(table, i) for n, i in ids.items()}
        trail, now = ["R0"], "R0"

        def stands(what, name, said=None):
            shape, broken = wanted[name]
            bad = differences(look(doc), shape)
            good = check(
                not bad, "table %d, %s is what it is alone (%s)" % (table_no, name, what), bad[:5]
            )
            if said is not None:
                good &= check(
                    bool(said) == bool(broken), "%s says what fails" % name, (said, broken)
                )
            table = conf.load(doc)
            moved = [
                (n, k, core.resolve(table, i)[column[k]], typed[n][column[k]])
                for n, i in ids.items()
                for k in column
                if core.resolve(table, i)[column[k]] != typed[n][column[k]]
            ]
            good &= check(not moved, "table %d: every cell says what was typed" % table_no, moved)
            if not good:
                print("  trail:", trail[-6:], rows, flush=True)
            return good

        for _n in range(ROUNDS // 2):
            before, now = now, rng.choice([n for n in ids if n != now])
            said = conf.activate(doc, ids[now])
            trail.append(now)
            good = stands("switched", now, said)
            if good and rng.random() < 0.25:
                back(doc)
                good = stands("undone", before)
                back(doc, "redo")
                trail.append("undo, redo")
                good = stands("redone", now) and good
            if not good:
                break
        App.closeDocument(doc.Name)


def its_own_edge_or_none():
    """By hand, against volumes worked out: a bevel on a corner that a Press Pull raised stays on
    the shorter corner; a round whose boss is off says so, and rounds nothing else."""
    doc, found = tower()
    others = [k for k in TOWER_STEPS if k not in ("Plate", "Press", "Corner")]
    timeline_ops.suppress(doc, [found[k].Name for k in others])
    near(
        body(doc, "Tower Body").Shape.Volume,
        (50 * 40 - 12.5) * 9,
        "the plate, raised, its corner off",
    )
    timeline_ops.suppress(doc, [found["Press"].Name])
    near(body(doc, "Tower Body").Shape.Volume, (50 * 40 - 12.5) * 6, "the Press Pull off")
    check(not timeline_ops.is_suppressed(found["Corner"]), "its corner still cut off")
    timeline_ops.unsuppress(doc, [found["Press"].Name, *(found[k].Name for k in others)])
    whole = look(doc)
    timeline_ops.suppress(doc, [found["Boss"].Name])
    without = body(doc, "Tower Body").Shape.Volume
    timeline_ops.unsuppress(doc, [found["Round"].Name])
    near(body(doc, "Tower Body").Shape.Volume, without, "the round alone rounds nothing")
    told = parameters.broken_problems(doc)
    check(found["Round"].Name in told, "and says so", told)
    timeline_ops.unsuppress(doc, [found["Boss"].Name])
    check(
        not differences(look(doc), whole),
        "with its boss: as before",
        differences(look(doc), whole)[:5],
    )
    for word in ("off Plate", "on Press", "off Press", "on Boss", "on Plate", "on Press"):
        step = found[word.split()[1]].Name
        (timeline_ops.suppress if word[:3] == "off" else timeline_ops.unsuppress)(doc, step)
    off = [k for k in TOWER_STEPS if timeline_ops.is_suppressed(found[k])]
    bad = differences(look(doc), whole)
    check(
        not bad and not off, "the plate off and on around the Press Pull: as before", (off, bad[:5])
    )
    App.closeDocument(doc.Name)


def by_hand_and_back():
    """Steps switched off and on by hand, in any order: with all of them on again it is the part
    it was, every bevel and round on its own edge."""
    rng = random.Random(SEED + 3)
    doc, found = tower()
    whole = look(doc)
    steps = list(TOWER_STEPS)
    for run in range(ROUNDS // 5):
        trail = []
        for _n in range(rng.randint(2, 7)):
            some = [found[k].Name for k in rng.sample(steps, rng.choice([1, 1, 2]))]
            off = [n for n in some if timeline_ops.is_suppressed(doc.getObject(n))]
            if off:
                timeline_ops.unsuppress(doc, off)
            else:
                timeline_ops.suppress(doc, some)
            trail.append(("on " if off else "off ") + "+".join(off or some))
            if rng.random() < 0.2:
                back(doc)
                back(doc, "redo")
                trail.append("undo, redo")
        order = [o.Name for o in found.values() if timeline_ops.is_suppressed(o)]
        rng.shuffle(order)
        if rng.random() < 0.5:
            timeline_ops.unsuppress(doc, order)
        else:
            for name in order:
                timeline_ops.unsuppress(doc, name)  # (one by one)
        trail.append("all on: " + "+".join(order))
        bad = differences(look(doc), whole)
        if not check(not bad, "run %d: all on again by hand: the part it was" % run, bad[:5]):
            print("  trail:", trail, flush=True)
            App.closeDocument(doc.Name)
            doc, found = tower()
    App.closeDocument(doc.Name)


def deleted_and_taken_back():
    """A step or a parameter that a column switches is deleted: the column goes with it, and
    comes back with Undo, whatever happened in between; what is made next takes nothing over."""
    folder = tempfile.mkdtemp()
    doc, found = housing()
    ids, column = configured(doc, found, ["First", "Plain", "Wide"])
    path = os.path.join(folder, "Deleted.FCStd")
    doc.saveAs(path)
    wanted = core.resolve(conf.load(doc), ids["Plain"])

    def intact(what):
        got = core.resolve(conf.load(doc), ids["Plain"])
        lost = {k: v for k, v in wanted.items() if got.get(k) != v}
        check(not lost, what, "lost %s" % lost)

    timeline_ops.delete(doc, [found["Boss"].Name])
    check(column["Boss"] not in core.resolve(conf.load(doc), ids["First"]), "its column is gone")
    back(doc)
    intact("deleted and undone")
    timeline_ops.delete(doc, [found["Boss"].Name])
    doc.save()
    back(doc)
    intact("deleted, saved and undone")
    timeline_ops.delete(doc, [found["Boss"].Name])
    conf.activate(doc, ids["Wide"])
    conf.activate(doc, ids["First"])
    for _n in range(3):
        back(doc)
    intact("deleted, switched twice and undone")
    # another step gets the FreeCAD name of the deleted one
    old = found["Boss"].Name
    timeline_ops.delete(doc, [old])
    sketch = [o for o in doc.Objects if o.Label == "Boss Sketch"][0]
    call("extrude", profile=sketch.Name, distance=9)
    new = _step(doc)
    table = conf.load(doc)
    mine = [c for _t, c in core.places(table) if c.get("object") == new.Name]
    print("  the new step is %s, the old one was %s" % (new.Name, old))
    check(not mine, "a new step takes no column of a deleted one over", [c["label"] for c in mine])
    said = conf.activate(doc, ids["Plain"])
    check(not timeline_ops.is_suppressed(new), "nor is it switched off with it", said)


def parameters_changed():
    folder = tempfile.mkdtemp()
    doc, found = housing()
    material.assign(body(doc, "Plate"), "steel")
    ids, column = configured(doc, found, ["First", "Formula", "Wide", "Inch"])
    want = {n: fresh(n) for n in ("Formula", "Wide", "Inch", "First")}
    App.setActiveDocument(doc.Name)

    def right(what):
        for name in ("Formula", "Inch", "Wide", "First"):
            said = conf.activate(doc, ids[name])
            got = look(doc)
            for old, new in renamed.items():
                if "= " + new in got:
                    got["= " + old] = got.pop("= " + new)
            check(
                not said and not differences(got, want[name]),
                "%s: %s" % (what, name),
                (said, differences(got, want[name])[:4]),
            )

    renamed = {}
    right("as made")
    with timeline_ops.joined(doc, "Rename"):  # (as Change Parameters does)
        parameters.rename_user(doc, "width", "breadth")
    renamed["width"] = "breadth"
    right("width renamed")
    conf.activate(doc, ids["Formula"])
    with timeline_ops.joined(doc, "Rename"):
        parameters.rename_user(doc, "thick", "height")
    renamed["thick"] = "height"
    right("thick renamed in Formula")
    for name in ("height", "breadth"):
        refused(lambda: parameters.remove_user(doc, name), "", "%s is used" % name)
    while "height" in parameters.own_names(doc):
        back(doc)
    renamed.pop("thick")
    check(core.active(conf.load(doc))["name"] == "Formula", "undone up to the rename")
    right("undone")
    # a parameter nothing uses but its column
    with timeline_ops.joined(doc, "Add"):
        parameters.add_user(doc, "spare", "mm", "3 mm")
    spare = conf.add_columns(doc, [conf.aspect_for(doc, "parameter", name="spare")])[0]
    conf.set_cell(doc, ids["Wide"], spare, "7 mm")
    doc.saveAs(os.path.join(folder, "Parameters.FCStd"))
    call("delete_parameter", name="spare")
    check(spare not in core.resolve(conf.load(doc), ids["Wide"]), "its column goes")
    doc.save()
    back(doc)
    got = core.resolve(conf.load(doc), ids["Wide"]).get(spare)
    check(got == "7 mm", "deleted, saved, undone: the parameter's column", got)
    call("delete_parameter", name="spare")
    call("set_parameter", name="spare", value=1)
    got = core.resolve(conf.load(doc), ids["Wide"]).get(spare)
    check(got is None, "a new parameter of that name takes nothing over", got)
    # spelled in inches in a mm design
    check(
        core.resolve(conf.load(doc), ids["Inch"])[column["width"]] == "2 1/2 in", "2 1/2 in stays"
    )
    conf.set_cell(doc, ids["Wide"], column["bore"], "1/2 in")
    conf.activate(doc, ids["Wide"])
    value = parameters.container(doc).getPropertyByName(parameters.core.prop_name("bore"))
    near(value.Value, 12.7, "1/2 in is 12.7 mm")


def cannot_be_built():
    """A round too big for its plate in one row: that row says which step and why, and no other
    row is changed by it."""
    from fission180 import configurations_export as ce

    doc, found = housing()
    material.assign(body(doc, "Plate"), "steel")
    ids, column = configured(doc, found, ["First", "Wide", "Thick", "Plain", "Small"])
    want = {n: fresh(n) for n in ("First", "Wide", "Thick", "Plain", "Small")}
    App.setActiveDocument(doc.Name)
    bad, worse = conf.add_rows(doc, 2)
    conf.rename_row(doc, bad, "Bad")
    conf.rename_row(doc, worse, "Worse")
    radius = conf.add_columns(doc, [_size(doc, found["Fillet"], "Radius")])[0]
    print("  the fillet's radius:", core.resolve(conf.load(doc), bad)[radius])
    conf.set_cell(doc, bad, radius, "35 mm")
    conf.set_cell(doc, worse, column["width"], "3 mm")
    folder = tempfile.mkdtemp()
    rng = random.Random(SEED)
    order = ["First", "Wide", "Thick", "Plain", "Small"]
    for n in range(12):
        row, name = rng.choice([(bad, "Bad"), (worse, "Worse")])
        said = conf.activate(doc, row)
        check("Fillet" in said and name in said, "%s says which step fails" % name, said)
        if n in (3, 7):
            path = os.path.join(folder, "Bad.FCStd")
            doc.saveAs(path)
            App.closeDocument(doc.Name)
            doc = App.openDocument(path)
        name = rng.choice(order)
        said = conf.activate(doc, ids[name])
        got = differences(look(doc), want[name])
        check(not said and not got, "%d: %s after a broken one" % (n, name), (said, got[:5]))
    check("Worse" in conf.activate(doc, worse), "Worse")
    check("Bad" in conf.activate(doc, bad), "Bad right after Worse says it too")
    check("Bad" in conf.activate(doc, bad), "and once more when it is active already")
    todo = [bad, worse, ids["Wide"], ids["Plain"], ids["Small"]]  # (bad is the active one)
    done = ce.export_configurations(doc, todo, folder)
    check(len(done["files"]) == 3, "the three that can be built are exported", done)
    check([n for n, _w in done["failed"]] == ["Bad", "Worse"], "the two others are named", done)
    check(all("Fillet" in why for _n, why in done["failed"]), "with their step", done["failed"])


def _size(doc, step, label):
    rows = [r for r in parameters.model_parameters(doc) if r["object"] == step.Name]
    path = [r["path"] for r in rows if label in r["label"]]
    if not path:
        raise RuntimeError("no %s in %s" % (label, [r["label"] for r in rows]))
    return conf.aspect_for(doc, "model", step, path[0])


def moved_and_rolled_back():
    doc, found = housing()
    material.assign(body(doc, "Plate"), "steel")
    ids, column = configured(doc, found, ["First", "Wide", "Thick", "Plain"])
    want = {n: fresh(n) for n in ("First", "Wide", "Thick", "Plain")}
    App.setActiveDocument(doc.Name)
    names = [o.Name for o, _b in timeline_ops.steps(doc)]
    print("  order", names)
    sketch = [o for o in doc.Objects if o.Label == "Boss Sketch"][0]
    slot = names.index(found["Hole"].Name)
    timeline_ops.move(doc, sketch.Name, slot)
    timeline_ops.move(doc, found["Boss"].Name, slot + 1)
    print("  moved", [o.Name for o, _b in timeline_ops.steps(doc)])
    for name in ("Wide", "Plain", "Thick", "Plain", "First", "Thick", "Wide", "First"):
        said = conf.activate(doc, ids[name])
        got = differences(look(doc), want[name])
        check(not said and not got, "boss moved before the hole: %s" % name, (said, got[:5]))
    # the marker stands in the middle while the configuration changes
    tl = timeline_ops.timeline(doc)
    for name in ("Wide", "Plain", "First", "Thick"):
        from fission180 import timeline_core

        tl = timeline_ops.timeline(doc)
        cut = [i for i, it in enumerate(tl.items) if it.name == found["Fillet"].Name][0] + 1
        timeline_ops.roll(doc, timeline_core.tips_for_count(tl, cut))
        said = conf.activate(doc, ids[name])
        timeline_ops.roll_to_end(doc)
        got = differences(look(doc), want[name])
        check(not said and not got, "switched with the marker back: %s" % name, (said, got[:5]))


def changed_by_hand():
    """What a person does to the design outside the table belongs to the active configuration, and
    to no other."""
    doc, found = housing()
    material.assign(body(doc, "Plate"), "steel")
    names = ["First", "Wide", "Thick", "Plain"]
    ids, column = configured(doc, found, names)
    want = {n: fresh(n) for n in names}
    # Wide without its holes, and 9 mm thick
    sizes, off, stuff, shown = ROWS["Wide"]
    ROWS["Wide by hand"] = (dict(sizes, thick="9 mm"), off + ("Hole",), "abs", False)
    try:
        want["Wide"] = fresh("Wide by hand")
    finally:
        ROWS.pop("Wide by hand")
    App.setActiveDocument(doc.Name)
    conf.activate(doc, ids["Wide"])
    timeline_ops.suppress(doc, [found["Hole"].Name])
    call("set_parameter", name="thick", value=9)
    call("physical_material", body=body(doc, "Plate").Name, material="abs")
    lid = [c for c in components.list_components(doc) if c.Label == "Lid"][0]
    call("show_hide", targets=[lid.Name], visible=False)
    for name in ("Wide", "Thick", "Wide", "Plain", "First", "Wide", "First"):
        said = conf.activate(doc, ids[name])
        got = differences(look(doc), want[name])
        check(not said and not got, "changed by hand in Wide: %s" % name, (said, got[:5]))
    # taken back step by step, up to the table as it was made
    want["Wide"] = fresh("Wide")
    App.setActiveDocument(doc.Name)
    while "Activate Configuration" in doc.UndoNames:
        back(doc)
    call("show_hide", targets=[lid.Name], visible=True)  # (an eye is no undo step)
    for name in names[1:] + names[:1]:
        said = conf.activate(doc, ids[name])
        got = differences(look(doc), want[name])
        check(not said and not got, "taken back: %s" % name, (said, got[:5]))


def two_designs():
    """Two configured designs open: what is done to one leaves the other alone, and the one that
    is in front stays in front."""
    first, found = housing()
    material.assign(body(first, "Plate"), "steel")
    names = ["First", "Wide", "Thick"]
    ids, _column = configured(first, found, names)
    second, there = housing(None, "Second")
    material.assign(body(second, "Plate"), "steel")
    others, _column = configured(second, there, names)
    want = {n: fresh(n) for n in names}
    rng = random.Random(SEED)
    now = {first.Name: "First", second.Name: "First"}
    for n in range(12):
        doc, row = rng.choice([(first, ids), (second, others)])
        front = rng.choice([first, second])
        App.setActiveDocument(front.Name)
        now[doc.Name] = rng.choice([k for k in names if k != now[doc.Name]])
        conf.activate(doc, row[now[doc.Name]])
        check(App.ActiveDocument.Name == front.Name, "%d: the same design in front" % n)
        for one in (first, second):
            got = differences(look(one), want[now[one.Name]])
            check(not got, "%d: %s is %s" % (n, one.Label, now[one.Name]), got[:5])
    from fission180 import configurations_export as ce

    before = len(App.listDocuments())
    App.setActiveDocument(second.Name)
    done = ce.export_configurations(first, list(ids.values()), tempfile.mkdtemp())
    check(len(done["files"]) == 3 and not done["failed"], "exported", done)
    check(App.ActiveDocument.Name == second.Name, "in front after an export")
    check(len(App.listDocuments()) == before, "no copy stays open", list(App.listDocuments()))
    for one in (first, second):
        got = differences(look(one), want[now[one.Name]])
        check(not got, "after the export: %s is %s" % (one.Label, now[one.Name]), got[:5])


def a_component():
    """A whole component is off in one configuration, and hidden in another; a body made later
    goes into it."""
    doc, found = housing()
    (lid,) = components.list_components(doc)
    full = body(doc, "Lid Body").Shape.Volume
    conf.create(doc)
    off, eye = conf.add_columns(
        doc, [conf.aspect_for(doc, "suppress", lid), conf.aspect_for(doc, "visible", lid)]
    )
    without, hidden = conf.add_rows(doc, 2)
    original = conf.load(doc)["rows"][0]["id"]
    conf.set_cell(doc, without, off, True)
    conf.set_cell(doc, hidden, eye, False)

    def lid_is(there, shown, what):
        one = body(doc, "Lid Body")
        away = bodies.in_suppressed_component(one) or not bodies.has_solid(one)
        check(away != there, "%s: the lid is %sthere" % (what, "" if there else "not "))
        if there:
            near(one.Shape.Volume, full, "%s: its volume" % what)
            check(body_visibility.drawn(lid) == shown, "%s: its eye" % what)

    def all_three(what):
        for _n in range(2):
            conf.activate(doc, without)
            lid_is(False, False, "%s, without" % what)
            conf.activate(doc, hidden)
            lid_is(True, False, "%s, hidden" % what)
            conf.activate(doc, original)
            lid_is(True, True, "%s, original" % what)

    all_three("as made")
    call("move_to_component", targets=[body(doc, "Plate").Name], component=lid.Name)
    all_three("the plate moved into it")
    conf.activate(doc, without)
    plate = body(doc, "Plate")
    check(bodies.in_suppressed_component(plate) or not bodies.has_solid(plate), "the plate too")
    folder = tempfile.mkdtemp()
    from fission180 import configurations_export as ce

    done = ce.export_configurations(doc, [without], folder)
    check(done["failed"] and not done["files"], "nothing in it: no empty file", done)
    conf.activate(doc, original)
    components_before = len(components.list_components(doc))
    timeline_ops.delete(doc, [lid.Name])
    check(len(components.list_components(doc)) < components_before, "deleted")
    check(not core.places(conf.load(doc)), "its columns go with it", core.places(conf.load(doc)))
    back(doc)
    all_three("deleted and undone")


def older_designs():
    """A design from before the table opens, saves and takes a table; a table that cannot be read (a
    newer program's, a damaged one) is said and left as it is."""
    import json

    folder = tempfile.mkdtemp()
    doc, _found = housing()
    path = os.path.join(folder, "Old.FCStd")
    doc.saveAs(path)
    check(conf.store(doc) is None, "a save makes no table")
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    check(json.loads(call("list_configurations")) == {"configured": False}, "it has none")
    for tool, args in (
        ("edit_configurations", {"action": "add", "name": "X"}),
        ("edit_theme_tables", {"action": "make", "columns": ["width"]}),
        ("export_configurations", {"folder": folder}),
    ):
        answer = headless.call(tool, args, HOST)
        check(
            answer["is_error"] and "no configurations yet" in answer["text"], tool, answer["text"]
        )
    call("edit_configurations", action="create")
    check(conf.is_configured(doc), "it takes one")
    good = conf.store(doc).Table
    newer = dict(json.loads(good), version=99)
    strange = json.loads(good)
    strange["columns"].append({"id": "c9", "kind": "thread", "object": "Hole1"})
    for name, text in (
        ("damaged", good[:-9]),
        ("newer", json.dumps(newer)),
        ("strange", json.dumps(strange)),
        ("empty rows", json.dumps(dict(json.loads(good), rows=[]))),
    ):
        conf.store(doc).Table = text
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        check(not conf.is_configured(doc), "%s: no table to show" % name)
        refused(lambda: conf.create(doc), "cannot be read", "%s: not written over" % name)
        refused(lambda: conf.add_rows(doc), "cannot be read", "%s: and said" % name)
        call("set_parameter", name="width", value=70)
        doc.save()
        check(conf.store(doc).Table == text, "%s: left as it is" % name)
    conf.store(doc).Table = good
    check(conf.is_configured(doc), "and the good one works again")


PARTS = (
    its_own_edge_or_none,
    by_hand_and_back,
    trails_found,
    fifty_switches,
    random_tables,
    deleted_and_taken_back,
    parameters_changed,
    cannot_be_built,
    moved_and_rolled_back,
    changed_by_hand,
    two_designs,
    a_component,
    older_designs,
)


def main():
    only = os.environ.get("FISSION180_PARTS", "").split()
    for part in [p for p in PARTS if not only or p.__name__ in only]:
        started = time.time()
        try:
            part()
        except Exception as exc:
            import traceback

            check(False, part.__name__, "%s\n%s" % (exc, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        print(
            "configurations search %s %.1f s" % (part.__name__, time.time() - started), flush=True
        )
    print("configurations search done %d" % _count[0], flush=True)
