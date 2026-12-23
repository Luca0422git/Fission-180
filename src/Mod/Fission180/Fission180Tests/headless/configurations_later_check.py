# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configurations together with what came after them (track D, docs/fission180/dev/briefs/track-d.md):
a form body, a simulation study, a drawing. Run by
Fission180Tests/unit/test_configurations_freecad.py. Prints "configurations later BAD <what>" for every
failed check and "configurations later done <n>" at the end. The study is solved with CalculiX: without
it that part says "no solver" and is left out."""

import json
import math
import os
import tempfile

import FreeCAD as App

from fission180 import bodies
from fission180 import configurations as conf
from Fission180Tests.headless import configurations_matrix_check as m

_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("configurations later BAD %s %s" % (what, detail), flush=True)
    return ok


def near(got, wanted, what, part=1e-6):
    return check(
        abs(got - wanted) <= part * max(1.0, abs(wanted)), what, "%r, not %r" % (got, wanted)
    )


def activate(name):
    m.edit("activate", configuration=name)


# -- a form body -------------------------------------------------------------------------------
def form():
    """A smooth body from the FORM workspace, drilled: the hole's size, the hole, the form body
    itself, its material and its eye are columns like any other body's."""
    m.new("Pebble")
    m.call("create_form", name="Pebble", edits=[{"do": "box", "length": 60, "width": 40, "height": 20}])
    smooth = m.volume("Pebble")
    one = m.body("Pebble")
    made = one.Tip.Name
    top = one.Shape.BoundBox.ZMax
    m.call("set_parameter", name="bore", value="6 mm")
    m.call("create_sketch", plane="XY", geometry=[{"circle": [0, 0, "bore / 2"]}], name="Hole Sketch")
    through = dict(profile=m.last("Sketcher::SketchObject"), operation="cut")
    m.call("extrude", distance=100, direction="symmetric", **through)
    cut = [o for o in m.body("Pebble").Group if o.TypeId == "PartDesign::Pocket"][-1].Name
    drilled = m.volume("Pebble")
    check(0 < smooth - drilled < math.pi * 9 * 2 * top, "drilled", (smooth, drilled))
    m.edit("create")
    m.edit(
        "add_columns",
        columns=[
            {"kind": "parameter", "target": "bore"},
            {"kind": "suppress", "target": cut},
            {"kind": "suppress", "target": made},
            {"kind": "material", "target": one.Name},
            {"kind": "visibility", "target": one.Name},
        ],
    )
    by = {(c["kind"], c.get("target", "")): c["id"] for c in m.table()["columns"]}
    bore, no_cut, no_form = by["parameter", ""], by["suppress", cut], by["suppress", made]
    stuff, eye = by["material", one.Name], by["visibility", one.Name]
    m.edit("add", name="Wide", values={bore: 12, stuff: "Aluminium"})
    m.edit("add", name="Whole", values={no_cut: True})
    m.edit("add", name="Nothing", values={no_form: True})
    m.edit("add", name="Hidden", values={eye: False})
    # the same hole of 12 mm in the same form, built without a table
    fresh = _pebble("12 mm")
    wanted = {"Pebble": drilled, "Wide": fresh, "Whole": smooth, "Nothing": 0.0, "Hidden": drilled}

    def all_of_them(what):
        for name in ("Wide", "Nothing", "Whole", "Pebble", "Hidden", "Nothing", "Wide", "Pebble"):
            activate(name)
            near(m.volume("Pebble"), wanted[name], "form, %s: %s" % (what, name))
        activate("Wide")
        m.call("undo")
        near(m.volume("Pebble"), drilled, "form, %s: undone" % what)
        m.call("redo")
        near(m.volume("Pebble"), fresh, "form, %s: redone" % what)
        activate("Pebble")

    all_of_them("as made")
    m.reopened("Pebble")
    all_of_them("opened again")
    # the form itself changes: every configuration follows
    m.call("edit_form", edits=[{"do": "move", "pick": {"bodies": "all"}, "by": [0, 0, 5]}])
    activate("Whole")
    near(m.volume("Pebble"), smooth, "form, moved 5 mm up: as big as before", 1e-5)
    near(m.body("Pebble").Shape.BoundBox.ZMax, top + 5, "form, moved 5 mm up", 1e-3)


def _pebble(bore):
    front = App.ActiveDocument.Name
    m.new("Fresh")
    m.call("create_form", name="Pebble", edits=[{"do": "box", "length": 60, "width": 40, "height": 20}])
    m.call("set_parameter", name="bore", value=bore)
    m.call("create_sketch", plane="XY", geometry=[{"circle": [0, 0, "bore / 2"]}], name="Hole Sketch")
    through = dict(profile=m.last("Sketcher::SketchObject"), operation="cut")
    m.call("extrude", distance=100, direction="symmetric", **through)
    found = m.volume("Pebble")
    App.closeDocument(App.ActiveDocument.Name)
    App.setActiveDocument(front)
    return found


# -- a simulation study ------------------------------------------------------------------------
LENGTH, WIDE, FORCE = 100.0, 10.0, 100.0


def deflection(high, modulus):
    """The end of a beam clamped at one end (Timoshenko: bending and shear), in mm."""
    inertia = WIDE * high**3 / 12
    shear = modulus / (2 * (1 + 0.3))
    bending = FORCE * LENGTH**3 / (3 * modulus * inertia)
    return bending + FORCE * LENGTH / (5.0 / 6 * shear * WIDE * high)


def simulation():
    """A beam 10 mm deep, and in another configuration 20 mm: the study's supports and loads hold
    on to their faces, results of the other one are said to be out of date, and what is solved is
    the configuration the design shows."""
    from fission180 import material, simulation as sim

    try:
        sim._binary("ccx")
    except Exception as exc:
        print("configurations later: no solver: %s" % exc, flush=True)
        return
    m.new("Beam")
    m.call("set_parameter", name="deep", value="10 mm")
    outline = m.sketch([{"rect": [0, 0, LENGTH, WIDE]}])
    m.call("extrude", profile=outline, distance="deep", name="Beam Body")
    m.call("physical_material", body=m.body("Beam Body").Name, material="steel")
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "parameter", "target": "deep"}])
    m.edit("add", name="Deep", values={"deep": 20})
    m.call("create_study")
    end = lambda x: [{"face": {"normal": [x, 0, 0], "count": 1}}]
    m.call("add_constraint", kind="fixed", on=end(-1))
    m.call("add_load", kind="force", on=end(1), magnitude=FORCE, direction="vector", vector=[0, 0, -1])
    modulus = 1000 * float(material.value_of("steel", "YoungsModulus", "GPa"))

    def results():
        text = m.call("study_results", results=["displacement"])
        return json.loads(text[text.index("{") :])

    def bends(high, what):
        m.call("solve_study")
        found = results()
        check(not found["out_of_date"], "%s: not out of date" % what)
        got = found["results"]["displacement"]["max"]
        near(got, deflection(high, modulus), "%s: bends as the formula says" % what, 0.03)

    bends(10, "Beam")
    activate("Deep")
    check(results()["out_of_date"], "Deep: the results of Beam are out of date")
    bends(20, "Deep")
    activate("Beam")
    check(results()["out_of_date"], "Beam: the results of Deep are out of date")
    activate("Deep")
    check(not results()["out_of_date"], "back in Deep they are its own again")
    m.reopened("Beam")
    check(not results()["out_of_date"], "opened again: still its own")
    activate("Beam")
    bends(10, "opened again, Beam")


# -- a drawing ---------------------------------------------------------------------------------
def drawing():
    """A view of the design as it is follows a switch; one of a configuration that cannot be built
    is refused with the step that fails, and keeps what it shows when that comes later."""
    from fission180 import drawing as dr
    from fission180 import drawing_configuration as dc

    m.new("Drawn")
    m.call("set_parameter", parameters={"width": "60 mm", "corner": "3 mm"}, unit="mm")
    m.plate("width")
    m.call("fillet", edges={"type": "line", "parallel": [0, 0, 1], "count": 4}, radius="corner")
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "parameter", "target": n} for n in ("width", "corner")])
    m.edit("add", name="Long", values={"width": 90})
    m.edit("add", name="Bad", values={"corner": 35})
    doc = App.ActiveDocument
    ids = {r["name"]: r["id"] for r in conf.load(doc)["rows"]}
    page = dr.create_drawing(doc, dr.design_bodies(doc), contents="Full Assembly", sheet="A3")
    live = dr.add_base_view(page, dr.design_bodies(doc), 80, 100, "Top", scale=1.0)
    chosen = dr.add_base_view(page, dr.design_bodies(doc), 250, 100, "Top", scale=1.0)
    dc.set_configuration(chosen, ids["Long"])

    def wide(view):
        doc.recompute()
        dr.refresh(page)
        boxes = [e.BoundBox for e in view.getVisibleEdges()]
        return round(max(b.XMax for b in boxes) - min(b.XMin for b in boxes), 4)

    check((wide(live), wide(chosen)) == (60, 90), "60 and 90 mm", (wide(live), wide(chosen)))
    conf.activate(doc, ids["Long"])
    check(wide(live) == 90, "the view of the design as it is follows", wide(live))
    conf.activate(doc, ids["Drawn"])
    check((wide(live), wide(chosen)) == (60, 90), "and back", (wide(live), wide(chosen)))
    try:
        dc.set_configuration(chosen, ids["Bad"])
        check(False, "a view of Bad: not refused")
    except dr.DrawingError as exc:
        check("Bad" in str(exc) and "Fillet" in str(exc), "a view of Bad is refused", exc)
    check(wide(chosen) == 90, "the view still shows Long", wide(chosen))
    check(dc.configuration_of(chosen) == ids["Long"], "and says so", dc.configuration_of(chosen))
    # Long cannot be built any more: the view keeps what it shows, and follows again once it can
    conf.set_cell(doc, ids["Long"], _column(doc, "corner"), "35 mm")
    check(wide(chosen) == 90, "it broke: the view keeps its last state", wide(chosen))
    check("Long cannot be built" in chosen.Caption, "and it is written under it", chosen.Caption)
    check(live.Caption == "", "not under the other view", live.Caption)
    conf.set_values(doc, ids["Long"], {_column(doc, "corner"): "2 mm", _column(doc, "width"): "80 mm"})
    check(wide(chosen) == 80, "put right: it follows again", wide(chosen))
    check(chosen.Caption == "", "and nothing under it", chosen.Caption)
    # its row is deleted: the same, until Undo brings it back
    conf.delete_rows(doc, [ids["Long"]])
    check(wide(chosen) == 80, "deleted: the view keeps what it shows", wide(chosen))
    check("was deleted" in chosen.Caption, "and it is written under it", chosen.Caption)
    m.call("undo")
    check((wide(chosen), chosen.Caption) == (80, ""), "undone", (wide(chosen), chosen.Caption))
    # a view of the active one is the design as it stands: said when that breaks
    conf.activate(doc, ids["Long"])
    check((wide(live), wide(chosen), chosen.Caption) == (80, 80, ""), "Long is active", chosen.Caption)
    conf.set_values(doc, ids["Bad"], {_column(doc, "width"): "70 mm"})
    conf.activate(doc, ids["Bad"])
    try:
        dc.set_configuration(chosen, ids["Bad"])
        check(False, "a view of Bad, the active one: not refused")
    except dr.DrawingError as exc:
        check("Fillet" in str(exc), "a view of Bad is refused when it is active too", exc)
    check((wide(chosen), chosen.Caption) == (80, ""), "still Long", (wide(chosen), chosen.Caption))
    conf.set_cell(doc, ids["Bad"], _column(doc, "corner"), "2 mm")
    dc.set_configuration(chosen, ids["Bad"])
    check((wide(chosen), chosen.Caption) == (70, ""), "Bad put right", (wide(chosen), chosen.Caption))
    dc.set_configuration(chosen, "")
    conf.activate(doc, ids["Drawn"])
    check((wide(chosen), chosen.Caption) == (60, ""), "the design as it is", (wide(chosen), chosen.Caption))


def inserted():
    """A configuration that cannot be built is not inserted: the reason is said instead."""
    from fission180 import design_insert

    folder = tempfile.mkdtemp()
    m.new("Part")
    m.call("set_parameter", name="corner", value="3 mm")
    m.plate()
    m.call("fillet", edges={"type": "line", "parallel": [0, 0, 1], "count": 4}, radius="corner")
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "parameter", "target": "corner"}])
    m.edit("add", name="Bad", values={"corner": 35})
    path = os.path.join(folder, "Part.FCStd")
    m.call("save", path=path)
    m.new("Car")
    m.call("save", path=os.path.join(folder, "Car.FCStd"))
    m.refused("Fillet", "inserting Bad", "import_file", path=path, configuration="Bad")
    check(not design_insert.linked_components(App.ActiveDocument), "nothing was inserted")
    m.call("import_file", path=path, configuration="Part")
    (comp,) = design_insert.linked_components(App.ActiveDocument)
    held = lambda: sum(b.Shape.Volume for b in bodies.list_bodies(App.ActiveDocument) if bodies.has_solid(b))
    rounded = 24000 - (4 - math.pi) * 9 * 10
    near(held(), rounded, "the good one")
    m.refused("Fillet", "switching to Bad", "edit_configurations", action="switch",
              component=comp.Name, configuration="Bad")  # fmt: skip
    near(held(), rounded, "still the good one")
    check(design_insert.configuration_of(comp)[1] == "Part", "and it says so")


def _column(doc, name):
    from fission180 import configurations_core as core

    return [c["id"] for _t, c in core.places(conf.load(doc)) if c.get("name") == name][0]


PARTS = (form, simulation, drawing, inserted)


def main():
    only = os.environ.get("FISSION180_PARTS", "").split()
    for part in [p for p in PARTS if not only or p.__name__ in only]:
        try:
            part()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(False, part.__name__, exc)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("configurations later done %d" % (_count[0] + m._count[0]), flush=True)
