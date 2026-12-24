# SPDX-License-Identifier: LGPL-2.1-or-later
"""A lattice in a study as a softer solid (fission180/simulation_lattice.py, docs/fission180/dev/briefs/
track-together.md, part 4). What it is held against comes from elsewhere: lattices that were really
meshed (REAL: every wall and strut in small cubes, two sizes of them carried on to endless fine, no
softer solid anywhere; how: docs/fission180/dev/tracks/together.md), textbook formulas for a bar and a
beam of two materials, and the weight of the lattice's own triangles. Then what a person does with it:
turned cells, two bodies, a component, inches, a suppressed lattice, Undo, save and open, rows of a
Configuration Table, and every lattice a study must refuse. With the AI connector's tools and the engine
the window uses. Real FreeCAD with Gmsh and CalculiX, no window; run by
unit/test_sim_lattice_freecad.py.

Prints "| case | elsewhere | Fission 180 | off |" rows, "softer BAD <what>" for what is wrong and
"softer done <n>"."""

import json
import os
import time
import traceback

import FreeCAD as App

from fission180 import lattice, lattice_stiffness, mesh
from fission180 import simulation as sim
from fission180 import simulation_lattice as softer
from fission180 import simulation_results as results
from Fission180Tests.headless import configurations_matrix_check as m
from Fission180Tests.headless import lattice_check as lattices

_count = [0]
CASES = []
CELL = 8.0


def case(function):
    CASES.append(function)
    return function


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("\nsofter BAD %s %s" % (what, detail), flush=True)
    return ok


def near(what, elsewhere, found, tolerance=3.0):
    """found against a number from elsewhere, tolerance in %."""
    off = 100.0 * (found - elsewhere) / elsewhere if elsewhere and found is not None else 0.0
    print("| %s | %.5g | %s | %+.2f %% |" % (what, elsewhere, found, off), flush=True)
    return check(found is not None and abs(off) <= tolerance, what, "%s is not %s" % (found, elsewhere))


# ------------------------------------------------------------------ what a design needs
def at(x=0, y=0, z=0, of=None):
    pick = {"face": {"normal": [x, y, z], "count": 1}}
    return [dict(pick, of=m.body(of).Name) if of else pick]


def block(name, size, corner=(0, 0), label="Block", material="steel", **options):
    """A new design (name None: the open one) with a block, its corner on the ground at `corner`, and a
    lattice in it when options are given."""
    if name:
        m.new(name)
    x, y = corner
    outline = m.sketch([{"rect": [x, y, x + size[0], y + size[1]]}], name="Outline " + label)
    m.call("extrude", profile=outline, distance=size[2], name=label, operation="new_body")
    m.call("physical_material", body=solid(label).Name, material=material)
    if options:
        fill(label, **options)
    return App.ActiveDocument


def fill(label="Block", **options):
    m.call("lattice", **dict({"refinement": "low", "body": solid(label).Name, "name": label + " Light"}, **options))


def solid(label="Block"):
    return [o for o in App.ActiveDocument.Objects if o.TypeId == "PartDesign::Body" and o.Label == label][0]


def light():
    return [o for o in App.ActiveDocument.Objects if mesh.kind(o) == lattice.KIND][-1]


def study():
    return sim.studies(App.ActiveDocument)[-1]


def steel():
    return sim.study_material(study(), sim.study_bodies(study())[0])[1]


def held(**bottom):
    m.call("create_study", name="Bend")
    m.call("add_constraint", kind="fixed", on=at(**bottom))


def solve():
    said = m.call("solve_study")
    return sim.summary(study()), said


def table_of(text):
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def pressed(down=0.01, along=0.0):
    """The block between two plates that do not give, pressed by `down` and pushed aside by `along` (mm):
    the force that takes, along z and along x (N)."""
    held(z=-1)
    m.call("add_constraint", kind="displacement", on=at(z=1), x=along, y=0, z=-down)
    done, _said = solve()
    row = max((r for r in done["reactions"].values()), key=lambda r: abs(r["z"]) + abs(r["x"]))
    return abs(row["z"]), abs(row["x"])


# ------------------------------------------------------------------ against elsewhere
# (shape, asked solidity, skin mm, cells across): (share the triangles fill, (pressed, pushed aside) with
# every wall of the lattice there, the same two for the softer solid), the force in N of a solid of
# 2000 MPa and Poisson's ratio 0.3 moved 0.01 mm. Not FreeCAD's nor CalculiX's: a program of small cubes
# (two sizes of cube, 0.53 and 0.32 mm, and where the two lead to), itself checked against CalculiX with
# tetrahedra (docs/fission180/dev/tracks/together.md, "How the numbers of a real lattice were made")
REAL = {
    ("gyroid", 30, 1.6, 2): (0.30004, (162.49, 36.44), (161.14, 35.74)),
    ("cross", 30, 1.6, 2): (0.30028, (168.76, 28.11), (170.98, 26.00)),
    ("x_cell", 30, 1.6, 3): (0.3, (153.87, 42.02), (145.24, 42.01)),
    ("schwarz_p", 30, 1.6, 2): (0.30009, (157.98, 38.16), (152.47, 38.43)),
    ("schwarz_d", 30, 1.6, 2): (0.30007, (167.48, 35.54), (168.04, 34.99)),
    ("octet", 30, 1.6, 2): (0.30146, (150.51, 34.87), (147.94, 34.94)),
    ("x_cell_2_5d", 30, 1.6, 2): (0.28903, (208.7, 38.54), (212.81, 39.17)),
    ("cross", 30, 0.8, 2): (0.29790, (111.66, 17.22), (112.08, 15.15)),
    ("gyroid", 12, 1.6, 2): (0.11808, (136.65, 26.19), (136.16, 25.88)),
}
# The same with a Blend Distance and drain holes, the real one of the step's own triangles; and flat blocks, with
# the cells moved to where they are worst: (shape, solidity, skin, cells along x, y, z, what else is asked)
MORE_REAL = (
    (("gyroid", 30, 1.6, (2, 2, 2), {"blend": 1}), (0.2984, (165.05, 35.74), (160.86, 35.63))),
    (("gyroid", 30, 1.6, (2, 2, 2), {"blend": 1, "drain": {"diameter": 3}}),
     (0.2925, (165.04, 35.72), (159.91, 35.27))),
    (("octet", 30, 1.6, (3, 3, 1), {"blend": 1, "move": [1.6, 1.6, 5.6]}),
     (0.2971, (471.90, 124.58), (448.53, 130.38))),
    (("schwarz_p", 30, 0.8, (3, 3, 1), {"blend": 1, "move": [0.8, 0.8, 0.8], "turn": [0, 45, 0]}),
     (0.2994, (407.22, 88.00), (402.09, 77.81))),
    (("x_cell", 55, 0.8, (3, 3, 3), {"move": [0.8, 0.8, 0.8], "turn": [0, 45, 0]}),
     (0.55, (202.02, 40.86), (193.01, 37.27))),
)


@case
def really_meshed():
    """Blocks of 2 or 3 cells of 8 mm each way in a skin, against the same lattices with every wall meshed."""
    against([((shape, asked, skin, (across,) * 3, {}), numbers)
             for (shape, asked, skin, across), numbers in REAL.items()])


@case
def blended_drained_and_flat():
    against(MORE_REAL)


def against(rows):
    for (shape, asked, skin, cells, more), (share, real, soft) in rows:
        block("Real", [n * CELL + 2 * skin for n in cells], cell_shape=shape, cell_size=CELL, solidity=asked,
              skin=skin, **more)
        what = " ".join(["%s %g %%, skin %g" % (shape, asked, skin), "x".join(map(str, cells))] + sorted(more))
        force = pressed(0.01, 0.01)
        props = steel()
        facts = softer.inside(study(), solid())
        found = facts["share"]
        near(what + ": cells across", min(cells), facts["cells"], 4.0)
        if "blend" in more:
            # (the step itself remembers it until the design is closed; the study reads it off the triangles)
            left, told = softer.own_walls(study(), solid(), light()) / found, lattice.facts_of(light())["part"]
            check(abs(left - told) < 0.07, what + ": what the blend leaves the walls", (left, told))
        said = " ".join(row[1] for row in softer.checks(study(), sim.study_bodies(study())))
        check(("drain holes are not in the study" in said) == ("drain" in more), what + ": drain holes said", said)
        near(what + ": share filled", share, found, 1.5)
        for n, way in enumerate(("pressed", "pushed aside")):
            stiffer = props["youngs_mpa"] / 2000.0
            near("%s: %s (N), a real lattice" % (what, way), real[n] * stiffer, force[n], 15.0)
            near("%s: %s (N), another program" % (what, way), soft[n] * stiffer, force[n], 2.0)
        App.closeDocument(App.ActiveDocument.Name)


def parts(size, skin, share, shape, turn45=False):
    """(area of the skin, area of the inside, Young's modulus of the inside along the bar, shear modulus)
    for a solid of 1 MPa: the textbook's formulas for a stiffness the same along x, y and z."""
    numbers = lattice_stiffness.constants(lattice_stiffness.moduli(shape, share, steel()["poisson"]))
    e, g, nu = numbers["E"][0], numbers["G"][0], numbers["nu"][0]
    if turn45:  # (Lekhnitskii: a direction halfway between two axes)
        e = 1.0 / (0.25 * (2.0 / e + 1.0 / g - 2.0 * nu / e))
    deep = (size[1] - 2 * skin) * (size[2] - 2 * skin)
    return size[1] * size[2] - deep, deep, e, g


@case
def pulled_bar():
    """A long bar pulled at its end: skin and inside side by side. Struts along the bar, and turned 45
    degrees about its y, where the same lattice is four times softer."""
    size = (60.0, 16.0, 16.0)
    for turned in (False, True):
        block("Bar", size, cell_shape="cross", cell_size=7, solidity=40, skin=1.0,
              **({"turn": [0, 45, 0]} if turned else {}))
        held(x=-1)
        m.call("add_load", kind="force", on=at(x=1), magnitude=1000, direction="vector", vector=[1, 0, 0])
        done, said = solve()
        share = softer.inside(study(), solid())["share"]
        skin, deep, e, _g = parts(size, 1.0, share, "Cross", turned)
        stiff = steel()["youngs_mpa"] * (skin + deep * e)
        # (the end is not a plate: the inside bulges a little there; its middle is what the formula says)
        data = results.data(study())
        import numpy as np

        # (a straight line through every node of the middle: the same whatever the mesh)
        x, ux = data.points[:, 0], data.displacement[:, 0]
        middle = (x > 15.0) & (x < 45.0)
        near("bar%s, longer by (mm)" % (", cells turned 45" if turned else ""),
             1000.0 * 20.0 / stiff, 20.0 * float(np.polyfit(x[middle], ux[middle], 1)[0]), 3.0)
        stress = data.values("von_mises")
        middle = (np.abs(data.points[:, 0] - 30.0) < 4) & np.isfinite(stress)
        near("bar%s, stress in the skin (MPa)" % (", cells turned 45" if turned else ""),
             1000.0 * steel()["youngs_mpa"] / stiff, float(np.median(stress[middle])), 5.0)
        check("NOT OF THE LATTICE" in said, "the answer says what is not known", said)
        check("nan" not in said.lower(), "no nan in the answer", said)
        App.closeDocument(App.ActiveDocument.Name)


@case
def bent_beam():
    """A beam of skin and lattice held at one end and pushed down at the other: the textbook's beam of
    two materials, with its shear (the two side walls carry nearly all of it)."""
    size, skin = (100.0, 14.0, 14.0), 1.5
    block("Beam", size, cell_shape="gyroid", cell_size=5.5, solidity=30, skin=skin)
    held(x=-1)
    m.call("add_load", kind="force", on=at(x=1), magnitude=50, direction="vector", vector=[0, 0, -1])
    done, _said = solve()
    share = softer.inside(study(), solid())["share"]
    _skin, _deep, e, g = parts(size, skin, share, "Gyroid")
    props = steel()
    young, solid_g = props["youngs_mpa"], props["youngs_mpa"] / 2 / (1 + props["poisson"])
    whole, core = 14.0**4 / 12, (14.0 - 2 * skin) ** 4 / 12
    bends = young * (whole - core + core * e)
    # Zhuravskii: the shear flow q(z) = V S(z) / I across the part's width, energy added up over z
    steps, energy = 400, 0.0
    high = 7.0
    for k in range(steps):
        z = -high + (k + 0.5) * 2 * high / steps
        ring = lambda half: max(half**2 - z**2, 0.0) / 2.0 if abs(z) < half else 0.0
        inner = high - skin
        s = 14.0 * ring(high) - (1 - e) * 2 * inner * ring(inner)
        wide = (2 * skin + 2 * inner * g * (2 * (1 + props["poisson"]))) if abs(z) < inner else 14.0
        energy += s * s / wide * 2 * high / steps
    shear = 50.0 * 100.0 * energy / solid_g / (whole - core + core * e) ** 2
    near("beam, movement (mm)", 50.0 * 100.0**3 / 3 / bends + shear,
         done["stats"]["displacement"]["max"], 4.0)
    import numpy as np

    data = results.data(study())
    stress = data.values("sxx")
    top = (np.abs(data.points[:, 0] - 50.0) < 3) & (data.points[:, 2] > 14 - 1e-6)
    wanted = 50.0 * (100.0 - data.points[top][:, 0]) * high * young / bends
    near("beam, stress on top halfway (MPa)", float(np.mean(wanted)), float(np.mean(stress[top])), 4.0)


@case
def weight():
    """Gravity: what the support carries is what the lattice's own triangles weigh, and so says the
    study's mass."""
    size, skin = (30.0, 20.0, 20.0), 1.2
    for more in ({}, {"blend": 1, "drain": {"diameter": 5}}):
        block("Weight", size, material="aluminium_6061", cell_shape="gyroid", cell_size=8, solidity=35, skin=skin, **more)
        held(z=-1)
        m.call("study_settings", gravity=True)
        done, _said = solve()
        volume = mesh.signed_volume(light().Mesh)
        near(" ".join(["weight on the support (N)"] + sorted(more)), volume * 2700e-9 * 9.80665,
             abs(sum(r["z"] for r in done["reactions"].values())), 0.5)
        check((done.get("balance") or {}).get("ok"), "the loads arrive", done.get("balance"))
        App.closeDocument(App.ActiveDocument.Name)


# ------------------------------------------------------------------ what a person does
def small(name, **options):
    """A quick one: a plate-like block with one layer of cells, held at one end, pushed at the other."""
    block(name, (30.0, 12.0, 12.0), **dict({"cell_shape": "gyroid", "cell_size": 8, "solidity": 30,
                                            "skin": 1.5}, **options))
    held(x=-1)
    m.call("add_load", kind="force", on=at(x=1), magnitude=100, direction="vector", vector=[0, 0, -1])


def moved(done=None):
    return (done or sim.summary(study()))["stats"]["displacement"]["max"]


@case
def suppressed_undone_saved():
    """The lattice's number changed, Undo, Redo, the lattice suppressed and back, save and open again:
    each time the study knows whether its results are of this design, and solves what is there."""
    small("Kept")
    first = moved(solve()[0])
    check(not sim.out_of_date(study()), "solved: up to date")
    m.call("lattice", lattice=light().Name, solidity=60)
    check(sim.out_of_date(study()), "another solidity: out of date")
    stiff = moved(solve()[0])
    check(stiff < 0.97 * first, "denser is stiffer", (first, stiff))
    m.call("undo")  # (the solve is no step of the design)
    check(abs(float(light().Solidity) - 30) < 1e-9, "undone", light().Solidity)
    check(sim.out_of_date(study()), "undone: out of date again")
    near("undone and solved again", first, moved(solve()[0]), 0.01)
    m.call("suppress_step", steps=[light().Name], suppress=True)
    check(sim.out_of_date(study()), "suppressed: out of date")
    done, said = solve()
    check("LATTICE" not in said and not done.get("lattice"), "a solid again: not a word of a lattice", said)
    check(moved(done) < stiff, "the solid is the stiffest", (moved(done), stiff))
    m.call("suppress_step", steps=[light().Name], suppress=False)
    near("back and solved again", first, moved(solve()[0]), 0.01)
    m.reopened("Kept")
    check(not sim.out_of_date(study()), "saved and opened: up to date")
    words = m.call("study_results")
    check("NOT OF THE LATTICE" in words, "opened: it still says what is not known", words)
    near("opened, solved again", first, moved(solve()[0]), 0.01)


@case
def in_a_component_beside_another():
    """The lattice's body in a component that is moved and turned, on a solid block of the design."""
    small("Alone", blend=0.5)
    alone, walls = moved(solve()[0]), softer.own_walls(study(), solid(), light())
    App.closeDocument(App.ActiveDocument.Name)
    m.new("Moved")
    m.call("new_component", label="Turned")
    block(None, (30.0, 12.0, 12.0), cell_shape="gyroid", cell_size=8, solidity=30, skin=1.5, blend=0.5)
    part = solid().getParentGeoFeatureGroup()
    check(part is not None and part.Label == "Turned", "it is in the component", part)
    part.Placement = App.Placement(App.Vector(5, 7, 9), App.Rotation(App.Vector(0, 0, 1), 90))
    App.ActiveDocument.recompute()
    m.call("create_study", name="Bend")
    m.call("add_constraint", kind="fixed", on=picks(solid(), -1))
    m.call("add_load", kind="force", on=picks(solid(), 1), magnitude=100, direction="vector", vector=[0, 0, -1])
    near("in a component turned 90 degrees (mm)", alone, moved(solve()[0]), 0.5)
    near("and what its walls fill", walls, softer.own_walls(study(), solid(), light()), 1.0)


def picks(body, end):
    """The face of a body at its own -x or +x end."""
    return [{"of": body.Name, "face": {"normal": [end, 0, 0], "count": 1}}]


@case
def two_bodies():
    """A block with a lattice glued on a solid one, pressed: two springs in a row."""
    size = (20.0, 20.0, 20.0)
    options = {"cell_shape": "gyroid", "cell_size": 8, "solidity": 30, "skin": 1.6}
    block("One", size, **options)
    single = pressed()[0]
    App.closeDocument(App.ActiveDocument.Name)
    block("Two", size, **options)
    outline = m.sketch([{"rect": [0, 0, 20, 20]}], name="Under")
    m.call("extrude", profile=outline, distance=-20, name="Under", operation="new_body")
    m.call("physical_material", body=solid("Under").Name, material="steel")
    m.call("create_study", name="Both")
    check(len(sim.study_bodies(study())) == 2, "both are in the study", sim.study_bodies(study()))
    m.call("add_constraint", kind="fixed", on=at(z=-1, of="Under"))
    m.call("add_constraint", kind="displacement",
           on=[{"of": solid().Name, "face": {"normal": [0, 0, 1], "count": 1}}], x=0, y=0, z=-0.01)
    done, said = solve()
    force = max(abs(r["z"]) for r in done["reactions"].values())
    App.closeDocument(App.ActiveDocument.Name)
    block("Under", size)
    under = pressed()[0]
    # (a plate that does not give, laid between the two, would only make them stiffer)
    most = 1.0 / (1.0 / single + 1.0 / under)
    print("| on a solid block, pressed (N) | at most %.5g | %.5g | |" % (most, force), flush=True)
    check(0.9 * most < force < most, "on a solid block: just softer than two springs in a row", (force, most))
    rows = done["bodies"]
    check(len(rows) == 2, "a row for each body", rows)
    check(list(done.get("lattice") or {}) != [], "the lattice is named", done.get("lattice"))


@case
def inches():
    small("Inch")
    first = moved(solve()[0])
    m.call("design_units", units="in")
    check(not sim.out_of_date(study()), "inches: still up to date")
    near("inch design (mm)", first, moved(solve()[0]), 0.01)
    check("nan" not in m.call("study_results").lower(), "no nan in inches")


@case
def rows_of_a_table():
    """Solve Configurations with the solidity as a column: each row's weight and movement are those of a
    study solved by itself, and no row is called strong enough."""
    small("Rows")
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "size", "target": light().Name, "size": "Solidity"}])
    m.edit("rename", configuration=m.table()["configurations"][0]["name"], name="Light")
    m.edit("add", name="Heavy", values={m.table()["columns"][0]["id"]: 60})
    text = m.call("solve_configurations", target=2)
    rows = {r["configuration"]: r for r in table_of(text)["configurations"]}
    for name in ("Light", "Heavy"):
        m.edit("activate", configuration=name)
        done = solve()[0]
        near("row %s, movement (mm)" % name, moved(done), rows[name]["max_movement_mm"], 0.1)
        near("row %s, mass (kg)" % name, mesh.signed_volume(light().Mesh) * 7900e-9, rows[name]["mass_kg"], 0.5)
    check("strong enough" not in rows["Light"]["status"] or "not" in rows["Light"]["status"],
          "no row is strong enough", rows)
    check("lattice" in text, "the answer names the lattice", text)


@case
def probes():
    """A probe in the lattice says that there is no stress there; one on the skin has it."""
    small("Probe")
    solve()
    text = m.call("study_probe", points=[[15, 6, 6], [15, 6, 12]], results=["von_mises", "displacement"])
    deep, skin = table_of(text)["points"]
    check(deep["values"]["von_mises"] is None and "lattice" in deep.get("note", ""), "inside: no stress, and why", deep)
    check(deep["values"]["displacement"] > 0, "inside: it moves", deep)
    check(skin["values"]["von_mises"] > 0, "on the skin: stress", skin)


@case
def refused():
    """What a study cannot take says so before the solve and at the solve."""
    size = (30.0, 20.0, 20.0)
    good = {"cell_shape": "gyroid", "cell_size": 8, "solidity": 30, "skin": 1.5}
    for what, change, words in (
        ("too light", {"solidity": 6}, "buckle"),
        ("open faces", {"open_faces": {"normal": [0, 0, 1], "count": 1}}, "open"),
        ("a density that changes", {"grade": {"kind": "along", "axis": "x", "to_solidity": 60}}, "solidity changes"),
        ("no skin", {"skin": 0}, "no skin"),
        ("a skin like paper", {"skin": 0.5}, "tenth of a cell"),
        ("a Cross with a blend", {"cell_shape": "cross", "cell_size": 6, "blend": 0.5}, "up to a fifth stiffer"),
        ("a big blend", {"solidity": 45, "blend": 1.5}, "more than an eighth of a cell"),
        ("a blend that takes the walls' material", {"cell_shape": "schwarz_d", "solidity": 18, "blend": 1},
         "rounds of its Blend Distance"),
        ("a Cross less than two cells thick", {"cell_shape": "cross", "cell_size": 10}, "from 2 cells on"),
        ("an X-Cell less than three cells thick", {"cell_shape": "x_cell", "cell_size": 7}, "from 3 cells on"),
        ("a blend less than a cell thick", {"cell_size": 20, "skin": 2, "blend": 1}, "from 1 cell on"),
        ("long cells", {"cell_sizes": [8, 8, 12], "cell_size": None}, "not the same size"),
    ):
        options = {k: v for k, v in dict(good, **change).items() if v is not None}
        block("No", size, **options)
        refuses(what, words)
        App.closeDocument(App.ActiveDocument.Name)
    block("Modes", size, **good)
    m.call("create_study", name="Modes", type="modal")
    m.call("add_constraint", kind="fixed", on=at(x=-1))
    says("a modal study", "Static Stress study only")
    # an L of two walls, each thin, in a big box: it is the walls that count
    m.new("Thin")
    outline = m.sketch([{"polyline": [[0, 0], [40, 0], [40, 9], [9, 9], [9, 40], [0, 40], [0, 0]]}])
    m.call("extrude", profile=outline, distance=30, name="Block", operation="new_body")
    m.call("physical_material", body=solid().Name, material="steel")
    fill(cell_shape="x_cell", cell_size=5, solidity=30, skin=1)
    said = m.headless.call("create_study", {"name": "Thin"}, m.HOST)["text"]
    found = " ".join(row[1] for row in softer.checks(study(), sim.study_bodies(study())))
    check("from 3 cells on" in found, "an L of thin walls", said + found)
    block("Printed", size, **good)
    held(x=-1)
    m.call("add_load", kind="force", on=at(x=1), magnitude=100, direction="vector", vector=[0, 0, -1])
    m.call("set_study_material", body=solid().Name, material="petg", printed={"infill": 30, "walls": 4})
    says("a lattice in a body that is 3D-printed", "Untick 3D-printed")


def refuses(what, words):
    """The study of the one body there is: refused when it is made, or by its pre-check and its solve."""
    answer = m.headless.call("create_study", {"name": "No"}, m.HOST)
    if answer["is_error"]:
        check(words in answer["text"], what, answer["text"])
        return
    if not sim.study_bodies(study()):
        found = " ".join(row[1] for row in softer.checks(study(), []))
        check(words in found, what, found)
        return
    m.call("add_constraint", kind="fixed", on=at(x=-1))
    m.call("add_load", kind="force", on=at(x=1), magnitude=100, direction="vector", vector=[0, 0, -1])
    says(what, words)


def says(what, words):
    text = m.call("precheck_study")
    check(words in text and "cannot solve" in text, what + ": the pre-check", text)
    m.refused(words, what + ": the solve", "solve_study")


@case
def other_parts():
    """Parts that are no blocks, by hand: a cylinder, a part with rounded edges, one with a hole through
    it. What they weigh is the lattice's own triangles; the lattice never makes them stiffer than solid."""
    import Part

    V = App.Vector
    whole = Part.makeBox(40, 20, 14)
    for what, shape in (
        ("cylinder", Part.makeCylinder(10, 30)),
        ("rounded all over", whole.makeFillet(2, whole.Edges)),
        ("with a hole", whole.cut(Part.makeCylinder(4, 14, V(20, 10, 0)))),
        ("an L", Part.makeBox(40, 14, 14).fuse(Part.makeBox(14, 14, 40)).removeSplitter()),
    ):
        moves = []
        for filled in (False, True):
            doc = App.newDocument("Other")
            body = lattices.solid(doc, shape)
            if filled:
                lattices.fill(doc, body, CellSize=6.0, Solidity=30.0, Skin=1.2)
            one = sim.create_study(doc)
            faces = body.Shape.Faces
            flat = [n for n, f in enumerate(faces, 1) if f.Surface.TypeId == "Part::GeomPlane"]
            low = min(flat, key=lambda n: faces[n - 1].CenterOfMass.z)
            high = max(flat, key=lambda n: faces[n - 1].CenterOfMass.z)
            sim.add_item(one, "constraint", "fixed", [(body, "Face%d" % low)])
            sim.add_item(one, "load", "force", [(body, "Face%d" % high)],
                         {"magnitude": 100.0, "direction": "vector", "vector": [1.0, 0.0, 0.0]})
            start = time.time()
            done = sim.solve(one, timeout=300)
            moves.append(moved(done))
            check((done.get("balance") or {}).get("ok"), what + ": the loads arrive", done.get("balance"))
            check(time.time() - start < 120, what + ": in a fair time", time.time() - start)
            if filled:
                weighs = sum(s.Volume * part for s, part in softer.weighed(one, body, body.Shape))
                # (the lattice's triangles cut the corners of a round side, the study does not)
                near(what + ": what it weighs (mm3)", mesh.signed_volume(light().Mesh), weighs,
                     2.5 if what == "cylinder" else 1.0)
            App.closeDocument(doc.Name)
        check(moves[0] < moves[1], what + ": softer than solid", moves)
    doc = App.newDocument("Thin")
    tongue = whole.fuse(Part.makeBox(20, 20, 2, V(40, 0, 0))).removeSplitter()
    body = lattices.solid(doc, tongue)
    lattices.fill(doc, body, CellSize=6.0, Solidity=30.0, Skin=1.2)
    found = " ".join(row[1] for row in softer.checks(sim.create_study(doc), [body]))
    check("thinner than two skins" in found, "a tongue thinner than two skins", found)


@case
def an_older_design():
    """A study of before lattices were taken: its results are still those of its design."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "static_study_v1.FCStd")
    m.call("open_design", path=path)
    for one in sim.studies(App.ActiveDocument):
        for body in sim.study_bodies(one):
            check(softer.key(body) is None, "no lattice in it", body.Label)
            check(softer.weighed(one, body, body.Shape) == [(s, 1.0) for s in body.Shape.Solids] or
                  len(softer.weighed(one, body, body.Shape)) == 1, "weighed as it was")
        done, said = solve()
        check("LATTICE" not in said, "no word of a lattice", said)


def main():
    only = os.environ.get("FISSION180_PARTS", "").split()
    for step in CASES:
        if only and step.__name__ not in only:
            continue
        m.HOST.allow_overwrite = False
        print("softer case %s" % step.__name__, flush=True)
        try:
            step()
        except Exception as exc:
            traceback.print_exc()
            check(False, step.__name__, exc)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("softer done %d" % _count[0], flush=True)
