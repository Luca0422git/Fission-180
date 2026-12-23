# SPDX-License-Identifier: LGPL-2.1-or-later
"""A lattice's numbers as columns of the Configuration Table (track/together, part 2; spec:
docs/fission180/dev/briefs/track-together.md), with the AI connector's tools only. Every number a
Volumetric Lattice shows goes through the matrix's mill (configurations_matrix_check.aspect: a column,
a second row, switch, Undo, Redo, a value typed, Undo, Redo, Save, close, open, switch again), and each
time the lattice must be the one of a design made afresh with that row's value: the same volume and the
same area of its triangles. What the rows weigh is held against formulas, and the files of Export
Configurations are read again by a reader that is not FreeCAD's. Run by
Fission180Tests/unit/test_lattice_configurations_freecad.py. Prints "lattice sizes BAD <what>" for every
failed check, "lattice sizes done <n>" at the end; FISSION180_PARTS="skin export" runs only those."""

import json
import math
import os
import struct
import traceback
import xml.etree.ElementTree as ET
import zipfile

import FreeCAD as App

from fission180 import bodies, lattice, mesh

from . import configurations_matrix_check as m

SIDE = 20.0
CASES = []
_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("lattice sizes BAD %s %s" % (what, detail), flush=True)
    return ok


def near(what, wanted, got, percent):
    off = 100.0 * (got / wanted - 1.0)
    print("| %s | %.5g | %.5g | %+.2f %% |" % (what, wanted, got, off), flush=True)
    return check(abs(off) <= percent, what, "%r, not %r within %s %%" % (got, wanted, percent))


def case(run):
    CASES.append(run)
    return run


# ------------------------------------------------------------------ a block with a lattice in it
def block(name, length=SIDE, **options):
    """A new design: a block 20 mm wide and high, filled with a lattice of these options."""
    m.new(name)
    outline = m.sketch([{"rect": [0, 0, length, SIDE]}])
    m.call("extrude", profile=outline, distance=SIDE, name="Block")
    m.call("lattice", **dict({"refinement": "low", "name": "Light"}, **options))
    return App.ActiveDocument


def step(doc=None):
    found = [o for o in (doc or App.ActiveDocument).Objects if mesh.kind(o) == lattice.KIND]
    return found[-1]


def lump():
    """(volume, area) of the lattice's triangles."""
    one = step()
    return round(mesh.signed_volume(one.Mesh), 3), round(one.Mesh.Area, 2)


def made(**options):
    """What a design made afresh with these options comes to."""
    doc = block("Fresh", **options)
    found = lump()
    App.closeDocument(doc.Name)
    return found


def share(**options):
    """How much of a block without a skin these options fill."""
    return made(skin=0, **options)[0] / SIDE**3


# ------------------------------------------------------------------ every number through the mill
def through(size, first, second, name=None, unit=" mm", **options):
    """The column `size`, from the options with `first` to the options with `second`: dicts of the
    AI tool's words, {"skin": 1.2}; `name`: the option the column holds."""
    name = name or next(iter(first))

    def text(of):
        value = of[name]
        return "%g%s" % (value, unit)

    one, two = made(**dict(options, **first)), made(**dict(options, **second))
    check(one != two, "%s: the two rows differ" % size, (one, two))
    block("Sizes", **dict(options, **first))
    m.aspect(
        size,
        {"kind": "size", "target": step().Name, "size": size},
        text(first),
        text(second),
        lump,
        one,
        two,
    )


@case
def skin():
    through("Skin Thickness", {"skin": 1.2}, {"skin": 2.5}, cell_size=8, solidity=30)


@case
def cell_size():
    through("Cell Size", {"cell_size": 10}, {"cell_size": 7}, solidity=30)


@case
def solidity():
    through("Solidity", {"solidity": 30}, {"solidity": 45}, unit="", cell_size=10)


@case
def thickness():
    through("Thickness", {"thickness": 1.0}, {"thickness": 1.8}, cell_size=10)


@case
def cell_sizes():
    """Non Uniform: one column for each of X, Y and Z."""
    for k, axis in enumerate("XYZ"):
        wide = [8.0, 8.0, 8.0]
        wide[k] = 12.0
        first, second = {"cell_sizes": [8.0] * 3}, {"cell_sizes": wide}
        one, two = made(solidity=30, **first), made(solidity=30, **second)
        check(one != two, "Cell Size %s: the two rows differ" % axis)
        block("Sizes", solidity=30, **first)
        m.aspect(
            "Cell Size " + axis,
            {"kind": "size", "target": step().Name, "size": "Cell Size " + axis},
            "8 mm", "12 mm", lump, one, two,
        )  # fmt: skip


@case
def ends():
    """What a density that changes through the body ends with, and how deep it goes."""
    along = {"kind": "along", "axis": "z"}
    inward = {"kind": "from_skin"}
    for size, unit, common, first, second in (
        ("Solidity at the End", "", {"solidity": 45},
         dict(along, to_solidity=15), dict(along, to_solidity=30)),
        ("Thickness at the End", " mm", {"thickness": 2.0},
         dict(along, to_thickness=0.8), dict(along, to_thickness=1.4)),
        ("Change Within", " mm", {"solidity": 45},
         dict(inward, to_solidity=15, within=4), dict(inward, to_solidity=15, within=8)),
    ):  # fmt: skip
        option = {"": "to_solidity", " mm": "to_thickness"}[unit] if "End" in size else "within"
        one = made(cell_size=8, grade=first, **common)
        two = made(cell_size=8, grade=second, **common)
        check(one != two, "%s: the two rows differ" % size)
        block("Sizes", cell_size=8, grade=first, **common)
        m.aspect(
            size,
            {"kind": "size", "target": step().Name, "size": size},
            "%g%s" % (first[option], unit), "%g%s" % (second[option], unit), lump, one, two,
        )  # fmt: skip


@case
def moved_and_turned():
    for k, (axis, moved, turned) in enumerate((("X", 2.0, 30.0), ("Y", 1.5, 20.0), ("Z", 3.0, 45.0))):
        for word, option, first, second, unit in (
            ("Move %s", "move", 1.0, moved, " mm"),
            ("Turn about %s", "turn", 10.0, turned, " deg"),
        ):
            one, two = [0.0] * 3, [0.0] * 3
            one[k], two[k] = first, second
            was, then = made(cell_size=8, **{option: one}), made(cell_size=8, **{option: two})
            size = word % axis
            check(was != then, "%s: the two rows differ" % size)
            block("Sizes", cell_size=8, **{option: one})
            m.aspect(
                size,
                {"kind": "size", "target": step().Name, "size": size},
                "%g%s" % (first, unit), "%g%s" % (second, unit), lump, was, then,
            )  # fmt: skip


# ------------------------------------------------------------------ against formulas
def rows_of(column, values, **options):
    """The volumes of a table's rows with these values, and how big the triangles are in each."""
    block("Table", **options)
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "size", "target": step().Name, "size": column}])
    (made_,) = m.table()["columns"]
    found, steps = [], []
    for i, value in enumerate(values):
        name = "Row %d" % i
        m.edit("add", name=name, values={made_["id"]: value})
        m.edit("activate", configuration=name)
        found.append(mesh.signed_volume(step().Mesh))
        steps.append(lattice.facts_of(step())["step"])
    return found, steps


@case
def by_hand():
    """The volume of every row: the skin's walls and the inside at its solidity; straight round
    struts (three crossed cylinders in each cell); a gyroid's wall."""
    for wall, got in zip((1.0, 2.0, 3.5), rows_of("Skin Thickness", (1, 2, 3.5), cell_size=5, solidity=30)[0]):
        inside = (SIDE - 2 * wall) ** 3
        near("skin %g mm: volume" % wall, SIDE**3 - inside + 0.30 * inside, got, 1.5)
    for part, got in zip((20, 35, 60), rows_of("Solidity", (20, 35, 60), cell_size=5, skin=1)[0]):
        inside = (SIDE - 2) ** 3
        near("solidity %g %%: volume" % part, SIDE**3 - inside + part / 100.0 * inside, got, 1.5)
    # A round strut is drawn with flat triangles inside its circle, a gyroid's wall with flat ones
    # along its bends: what is missing falls with the square of the triangles' size. So each is
    # made twice, Medium and High, and led on to triangles without a size.
    # Struts of radius r along the edges of cells of size c: 3 pi r2 c - 8 sqrt(2) r3 in each cell.
    def struts(c, t):
        r = t / 2
        return (3 * math.pi * r**2 * c - 8 * math.sqrt(2) * r**3) * (SIDE / c) ** 3

    options = {"cell_shape": "cross", "skin": 0, "thickness": 1.5}
    for c, got in zip((5.0, 10.0, 4.0), led_on("Cell Size", (5, 10, 4), **options)):
        near("struts, cells of %g mm: volume" % c, struts(c, 1.5), got, 1.5)
    options = {"cell_shape": "cross", "skin": 0, "thickness": 1.5, "cell_size": 5}
    for t, got in zip((1.0, 2.0, 2.4), led_on("Thickness", (1, 2, 2.4), **options)):
        near("struts %g mm thick: volume" % t, struts(5.0, t), got, 1.5)
    # a wall t thick along the gyroid (3.0915 c2 in a cell, its curvature adds up to -16 pi)
    options = {"skin": 0, "thickness": 1.0, "cell_size": 10}
    for t, got in zip((0.8, 1.2, 2.0), led_on("Thickness", (0.8, 1.2, 2), **options)):
        near("gyroid walls %g mm thick: volume" % t, (309.15 * t - 16 * math.pi * t**3 / 12) * 8, got, 1.5)


def led_on(column, values, **options):
    """The volume of every row for triangles of no size, from Medium and High ones."""
    found = []
    for refinement in ("medium", "high"):
        rows, steps = rows_of(column, values, refinement=refinement, **options)
        found.append(list(zip(rows, steps)))
        App.closeDocument(App.ActiveDocument.Name)
    return [
        fine + (fine - coarse) * h2**2 / (h1**2 - h2**2)
        for (coarse, h1), (fine, h2) in zip(*found)
    ]


# ------------------------------------------------------------------ rows that cannot be made
@case
def impossible():
    """A row whose lattice cannot be made says which step and why, is not exported, and is no
    solid block without a word; a parameter that would do it is told too, and refused in the
    window. The row that was there before comes back as it was."""
    for size, options, wrong in (
        ("Skin Thickness", {"skin": 1.2}, (("10 mm", "no room"), ("14 mm", "no room"), ("0 mm", "thicker than 0"))),
        ("Solidity", {"solidity": 30}, ((0, "more than 0 %"), (100, "less than 100 %"), (-5, "more than 0 %"))),
        ("Cell Size", {}, (("0 mm", "more than 0"), ("0.05 mm", "million triangles"), ("500 mm", "Nothing inside"))),
        ("Thickness", {"thickness": 1.2}, (("0 mm", "more than 0"), ("50 mm", "Nothing inside"))),
    ):  # fmt: skip
        block("Wrong", **dict({"cell_size": 8}, **options))
        good = lump()
        m.edit("create")
        m.edit("add_columns", columns=[{"kind": "size", "target": step().Name, "size": size}])
        (column,) = m.table()["columns"]
        for i, (value, words) in enumerate(wrong):
            m.edit("add", name="No %d" % i, values={column["id"]: value})
            said = m.call("edit_configurations", action="activate", configuration="No %d" % i)
            check("a step that fails" in said and words in said, "%s %s: said" % (size, value), said)
            m.edit("activate", configuration="Wrong")
            check(lump() == good, "%s %s: and back" % (size, value), (lump(), good))
        folder = os.path.join(m.FOLDER, size)
        told = json.loads(m.call("export_configurations", folder=folder, format="STL (binary)"))
        check([os.path.basename(f["file"]) for f in told["files"]] == ["Wrong-Wrong.stl"]
              and [words in n["reason"] for (_v, words), n in zip(wrong, told["not_done"])] == [True] * len(wrong),
              "%s: only the row that can be made is exported" % size, told)  # fmt: skip
    m.new("Typed")
    m.call("set_parameter", name="wall", value="1.2 mm")
    outline = m.sketch([{"rect": [0, 0, SIDE, SIDE]}])
    m.call("extrude", profile=outline, distance=SIDE, name="Block")
    m.call("lattice", refinement="low", name="Light", cell_size=8, solidity=30, skin=1.2)
    m.call("set_model_parameter", step=step().Name, label="Skin Thickness", expression="wall")
    good, doc = lump(), App.ActiveDocument
    said = m.call("set_parameter", name="wall", value="14 mm")
    check("now fail" in said and "no room" in said, "a parameter that leaves no room is told", said)
    m.call("undo")
    check(lump() == good, "undone: the lattice is back", lump())
    from fission180 import parameters

    said = parameters.change_checked(
        doc, parameters.container(doc), "wall",
        lambda: parameters.set_user(doc, "wall", "14 mm"), "wall = 14 mm",
    )  # fmt: skip
    check("no room" in said, "Change Parameters refuses it and says why", said)
    check(lump() == good, "refused: the lattice is as it was", lump())


# ------------------------------------------------------------------ round about
@case
def round_about():
    """In a component that is moved and turned; in inches; two lattices, each with its own column;
    the lattice switched off in a row; a column for a number that is not in use for now."""
    fresh = {(c, s): made(cell_size=c, skin=s) for c, s in ((8, 1.2), (6, 2.0))}
    m.new("Part")
    m.call("new_component", label="Holder")
    outline = m.sketch([{"rect": [0, 0, SIDE, SIDE]}])
    m.call("extrude", profile=outline, distance=SIDE, name="Block")
    m.call("lattice", refinement="low", name="Light", cell_size=8, skin=1.2)
    part = bodies_component()
    if part is not None:
        part.Placement = App.Placement(App.Vector(30, -7, 11), App.Rotation(App.Vector(1, 2, 3), 40))
        App.ActiveDocument.recompute()
    check(part is not None and same_lump(fresh[(8, 1.2)]), "a component moved and turned", (part, lump()))
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "size", "target": step().Name, "size": s} for s in ("Cell Size", "Skin Thickness")])
    size, wall = (c["id"] for c in m.table()["columns"])
    m.edit("add", name="Fine", values={size: 6, wall: 2})
    m.edit("activate", configuration="Fine")
    check(same_lump(fresh[(6, 2.0)]), "a component: the other row", (lump(), fresh[(6, 2.0)]))
    m.edit("activate", configuration="Part")
    check(same_lump(fresh[(8, 1.2)]), "a component: and back", lump())
    # inches: a number typed without a unit is in inches
    block("Inches", cell_size=8, skin=1.2)
    m.call("design_units", units="in")
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "size", "target": step().Name, "size": "Skin Thickness"}])
    (column,) = m.table()["columns"]
    m.edit("add", name="Tenth", values={column["id"]: "0.1"})
    m.edit("activate", configuration="Tenth")
    check(abs(float(step().Skin) - 2.54) < 1e-9, "inches: 0.1 is 2.54 mm", step().Skin)
    # two lattices, and one switched off
    m.new("Two")
    for k in (0, 1):
        outline = m.sketch([{"rect": [40 * k, 0, 40 * k + SIDE, SIDE]}], name="Outline %d" % k)
        m.call("extrude", profile=outline, distance=SIDE, name="Block %d" % k, operation="new_body")
    blocks = [b.Name for b in bodies.list_bodies(App.ActiveDocument)]
    for k, name in enumerate(blocks):
        m.call("lattice", body=name, refinement="low", name="Light %d" % k, cell_size=8, skin=1.2)
    both = [o for o in App.ActiveDocument.Objects if mesh.kind(o) == lattice.KIND]
    was = [round(mesh.signed_volume(o.Mesh), 3) for o in both]
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "size", "target": both[0].Name, "size": "Solidity"},
                                   {"kind": "suppress", "target": both[1].Name}])  # fmt: skip
    solid, off = (c["id"] for c in m.table()["columns"])
    m.edit("add", name="Mixed", values={solid: 60, off: True})
    m.edit("activate", configuration="Mixed")
    now = [round(mesh.signed_volume(o.Mesh), 3) for o in both]
    check(now[0] > was[0] * 1.2 and abs(now[1] - SIDE**3) < 1e-6, "two: the one denser, the other solid", (was, now))
    from fission180 import timeline_ops

    check(timeline_ops.is_suppressed(both[1]) and not timeline_ops.is_suppressed(both[0]), "two: one is off")
    m.edit("activate", configuration="Two")
    check([round(mesh.signed_volume(o.Mesh), 3) for o in both] == was, "two: both as they were", was)
    # the solidity's column while the thickness counts: the values are kept for later
    m.call("lattice", lattice=both[0].Name, thickness=1.0)
    by_wall = round(mesh.signed_volume(both[0].Mesh), 3)
    m.edit("activate", configuration="Mixed")
    check(round(mesh.signed_volume(both[0].Mesh), 3) == by_wall, "not in use: it changes nothing", by_wall)
    m.call("lattice", lattice=both[0].Name, solidity=60)
    check(abs(mesh.signed_volume(both[0].Mesh) - now[0]) < 1e-2, "in use again: the row's own value", now)
    m.edit("activate", configuration="Two")
    check(abs(mesh.signed_volume(both[0].Mesh) - was[0]) < 1e-2, "in use again: the first row's", was)


def same_lump(wanted):
    """The lattice is that one (a turned one's numbers are rounded elsewhere)."""
    return all(abs(a - b) <= 1e-4 * b for a, b in zip(lump(), wanted))


def bodies_component():
    from fission180 import components

    found = components.list_components(App.ActiveDocument)
    return found[-1] if found else None


# ------------------------------------------------------------------ the files, by another reader
def read_stl(path):
    """(corners of the triangles, 3 x 3 each) of a binary STL, by hand."""
    data = open(path, "rb").read()
    (count,) = struct.unpack("<I", data[80:84])
    assert len(data) == 84 + 50 * count, (len(data), count)
    return [
        (n[3:6], n[6:9], n[9:12])
        for n in (struct.unpack("<12f", data[84 + 50 * i : 84 + 50 * i + 48]) for i in range(count))
    ]


def read_3mf(path):
    """The same of a 3MF: a zip file with a text of points and triangles in it."""
    space = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
    with zipfile.ZipFile(path) as box:
        name = [n for n in box.namelist() if n.endswith(".model")][0]
        root = ET.fromstring(box.read(name))
    assert root.get("unit", "millimeter") == "millimeter", root.get("unit")
    found = []
    for thing in root.iter(space + "mesh"):
        points = [tuple(float(v.get(a)) for a in "xyz") for v in thing.iter(space + "vertex")]
        found += [
            tuple(points[int(t.get(k))] for k in ("v1", "v2", "v3")) for t in thing.iter(space + "triangle")
        ]
    return found


def inside_of(triangles):
    """(volume, how many edges are not shared by two triangles, the box's sides)."""
    total, edges = 0.0, {}
    for a, b, c in triangles:
        total += (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        ) / 6.0
        for one, two in ((a, b), (b, c), (c, a)):
            edges[(one, two)] = edges.get((one, two), 0) + 1
    loose = sum(1 for (one, two), n in edges.items() if edges.get((two, one), 0) != n)
    corners = [p for t in triangles for p in t]
    sides = [max(p[k] for p in corners) - min(p[k] for p in corners) for k in range(3)]
    return total, loose, sides


@case
def export():
    """Every row to STL and 3MF, read by hand: closed, its own volume, the size of the block."""
    m.new("Sleeve")
    m.call("set_parameter", name="long", value="20 mm")
    outline = m.sketch([{"rect": [0, 0, "long", SIDE]}])
    m.call("extrude", profile=outline, distance=SIDE, name="Block")
    m.call("lattice", refinement="low", name="Light", cell_size=8, solidity=30, skin=1.2)
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "parameter", "target": "long"}] + [
        {"kind": "size", "target": step().Name, "size": s} for s in ("Cell Size", "Solidity", "Skin Thickness")
    ])  # fmt: skip
    by = {c["name"].split("Lattice")[-1].strip(): c["id"] for c in m.table()["columns"]}
    size, solid, wall = (
        [i for n, i in by.items() if word in n][0] for word in ("Cell Size", "Solidity", "Skin")
    )
    m.edit("add", name="Open", values={size: 10, solid: 20, wall: 1})
    m.edit("add", name="Strong", values={size: 6, solid: 50, wall: 2, "long": 30})
    m.edit("add", name="Never", values={wall: 14})
    before, steps = lump(), App.ActiveDocument.UndoCount
    folder = os.path.join(m.FOLDER, "files")
    known = {}
    for fmt, ending, read in (("STL (binary)", "stl", read_stl), ("3MF", "3mf", read_3mf)):
        told = json.loads(m.call("export_configurations", folder=folder, format=fmt))
        names = sorted(os.path.basename(f["file"]) for f in told["files"])
        check(names == ["Sleeve-%s.%s" % (n, ending) for n in ("Open", "Sleeve", "Strong")],
              "%s: a file for every row that can be made" % fmt, names)  # fmt: skip
        (gone,) = told["not_done"]
        check(gone["configuration"] == "Never" and "skin" in gone["reason"].lower(), "%s: the other says why" % fmt, gone)
        for one in told["files"]:
            name = os.path.basename(one["file"]).split("-")[1].split(".")[0]
            volume, loose, sides = inside_of(read(one["file"]))
            check(loose == 0, "%s of %s is closed" % (fmt, name), loose)
            long = 30.0 if name == "Strong" else 20.0
            check(all(abs(s - w) < 1e-3 for s, w in zip(sides, (long, SIDE, SIDE))), "%s of %s: its size" % (fmt, name), sides)
            known.setdefault(name, []).append(volume)
    check((lump(), App.ActiveDocument.UndoCount) == (before, steps), "the design itself is as it was")
    for name, long, solidity, wall in (("Sleeve", 20.0, 0.3, 1.2), ("Open", 20.0, 0.2, 1.0), ("Strong", 30.0, 0.5, 2.0)):
        inside = (long - 2 * wall) * (SIDE - 2 * wall) ** 2
        for fmt, got in zip(("STL", "3MF"), known[name]):
            near("%s of %s: volume" % (fmt, name), long * SIDE**2 - (1 - solidity) * inside, got, 2.5)
        check(abs(known[name][0] - known[name][1]) < 1e-2 * known[name][0] / 100, "%s: both files alike" % name, known[name])
        m.edit("activate", configuration=name)
        check(abs(lump()[0] - known[name][0]) < 1e-3 * known[name][0] / 100 + 0.05, "%s: the file is the row" % name, (lump(), known[name]))


def main():
    wanted = os.environ.get("FISSION180_PARTS", "").split()
    for run in CASES:
        if wanted and run.__name__ not in wanted:
            continue
        print("lattice sizes start %s" % run.__name__, flush=True)
        try:
            run()
        except Exception as exc:
            traceback.print_exc()
            check(False, run.__name__, exc)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("lattice sizes done %d" % (_count[0] + m._count[0]), flush=True)
