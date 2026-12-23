# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configurations, the matrix (track D, docs/fission180/dev/briefs/track-d.md): every aspect a column
can hold goes through the same mill, with the AI connector's tools only: a column, a second
configuration, switch, Undo, Redo, a value typed, Undo, Redo, Save, close, open, switch again. What
is measured each time is worked out by hand (a volume, a mass, a sheet's thickness), not what the
table says. Then every change of the table itself (rows, columns, theme tables), each with Undo,
Redo, Save and open. Run by Fission180Tests/unit/test_configurations_freecad.py. Prints
"configurations matrix BAD <what>" for every failed check, "configurations matrix done <n>" at the end.
"""

import json
import math
import os
import tempfile

import FreeCAD as App

from fission180 import appearance, bodies, body_visibility, components
from fission180 import configurations as conf
from fission180.ai import headless

_count = [0]
HOST = headless.HeadlessHost()
FOLDER = tempfile.mkdtemp(prefix="fission180-matrix-")
STEEL, ALUMINIUM = 7.9e-6, 2.7e-6  # kg/mm3 (the cards of the library say 7900 and 2700 kg/m3)
PLATE = 60 * 40 * 10.0


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("configurations matrix BAD %s %s" % (what, detail), flush=True)
    return ok


def call(tool, **args):
    answer = headless.call(tool, args, HOST)
    if answer["is_error"]:
        raise RuntimeError("%s: %s" % (tool, answer["text"]))
    return answer["text"]


def refused(words, what, tool, **args):
    answer = headless.call(tool, args, HOST)
    check(answer["is_error"] and words in answer["text"], what, "said: %s" % answer["text"])


def edit(action, **args):
    return call("edit_configurations", action=action, **args)


def themes(action, **args):
    return call("edit_theme_tables", action=action, **args)


def table():
    """What the AI is told of the table."""
    return json.loads(call("list_configurations"))


def same(got, wanted):
    if isinstance(wanted, float):
        return isinstance(got, (int, float)) and abs(got - wanted) <= 1e-4 * max(1.0, abs(wanted))
    if isinstance(wanted, (tuple, list)):
        return len(got) == len(wanted) and all(same(g, w) for g, w in zip(got, wanted))
    return got == wanted


def reopened(name):
    """The design saved, closed and read again from its file."""
    path = os.path.join(FOLDER, "%s.FCStd" % name)
    call("save", path=path, overwrite=True)
    App.closeDocument(App.ActiveDocument.Name)
    call("open_design", path=path)
    return App.ActiveDocument


# -- the parts ---------------------------------------------------------------------------------
def last(type_id):
    return [o for o in App.ActiveDocument.Objects if o.TypeId == type_id][-1].Name


def new(name):
    call("new_design", name=name)
    return App.ActiveDocument


def sketch(geometry, name="Outline", plane="XY"):
    call("create_sketch", plane=plane, geometry=geometry, name=name)
    return last("Sketcher::SketchObject")


def plate(length=60, thick=10):
    outline = sketch([{"rect": [0, 0, length, 40]}])
    call("extrude", profile=outline, distance=thick, name="Plate")
    return last("PartDesign::Pad")


def body(label="Plate"):
    return [b for b in bodies.list_bodies(App.ActiveDocument) if b.Label == label][0]


def volume(label="Plate"):
    one = body(label)
    return float(one.Shape.Volume) if bodies.has_solid(one) else 0.0


# -- the mill ----------------------------------------------------------------------------------
def aspect(name, column, there, other, measure, first, second):
    """The open design gets a column for `column`; the configuration there is has the value
    `there` in it, a second one, Other, gets `other`. `measure()` must give `first` in the one and
    `second` in the other."""
    say = lambda what: "%s: %s" % (name, what)

    def is_like(wanted, what):
        try:
            got = measure()
        except Exception as exc:
            got = "%s: %s" % (exc.__class__.__name__, exc)
        return check(same(got, wanted), say(what), "%r, not %r" % (got, wanted))

    is_like(first, "before")
    edit("create")
    original = table()["configurations"][0]["name"]
    edit("add_columns", columns=[column])
    (made,) = table()["columns"]
    check(made["kind"] == column["kind"], say("listed as what it is"), made)
    edit("add", name="Other", values={made["id"]: other})
    is_like(first, "a new configuration changes nothing")

    def values():
        # (an inserted part's name, and so its column's, follows its configuration)
        data = table()
        title = [c["name"] for c in data["columns"] if c["id"] == made["id"]][0]
        return {c["name"]: c["values"][title] for c in data["configurations"]}

    wanted = {original: there, "Other": other}
    check(values() == wanted, say("both values are told"), values())
    edit("activate", configuration="Other")
    is_like(second, "switched")
    call("undo")
    is_like(first, "switched, undone")
    call("redo")
    is_like(second, "switched, redone")
    # a value typed while the configuration is the active one
    edit("set", configuration="Other", values={made["id"]: there})
    is_like(first, "typed")
    call("undo")
    is_like(second, "typed, undone")
    call("redo")
    is_like(first, "typed, redone")
    call("undo")
    check(values() == wanted, say("the values after all that"), values())
    reopened(App.ActiveDocument.Label)
    check(values() == wanted, say("the values after Save and open"), values())
    is_like(second, "opened again")
    edit("activate", configuration=original)
    is_like(first, "opened again, switched")
    edit("activate", configuration="Other")
    is_like(second, "opened again, switched back")
    call("undo")
    is_like(first, "opened again, undone")
    App.closeDocument(App.ActiveDocument.Name)


def parameter():
    new("Parameter")
    call("set_parameter", name="width", value="60 mm")
    plate("width")
    aspect(
        "parameter",
        {"kind": "parameter", "target": "width"},
        "60 mm",
        "3 in",
        volume,
        PLATE,
        76.2 * 40 * 10,
    )


def _lettered(text):
    """A plate with the text raised 1 mm on it."""
    plate()
    call("create_sketch", plane="XY", offset=10, geometry=[], name="Lettering")
    sketch = [o for o in App.ActiveDocument.Objects if o.Label == "Lettering"][-1].Name
    call("sketch_text", sketch=sketch, text=text, height=20, corner=[10, 5], font="DejaVu Sans")
    call("extrude", profile=sketch, distance=1, operation="join")


def text_parameter():
    """A parameter that holds a text: the letter raised on the plate, another in each row."""
    sizes = {}
    for letter in ("S", "L"):
        new("Letter %s" % letter)
        _lettered("'%s'" % letter)
        sizes[letter] = volume()
        App.closeDocument(App.ActiveDocument.Name)
    check(PLATE < sizes["L"] != sizes["S"] > PLATE, "text: letters of another size", sizes)
    new("Lettered")
    call("set_parameter", name="Size", value="'S'", unit="text")
    _lettered("Size")
    column = {"kind": "parameter", "target": "Size"}
    aspect("text", column, "'S'", "'L'", volume, sizes["S"], sizes["L"])


def text_formulas():
    """A text made of another one and of a size: a drawing's table spells it out for each row, a
    renamed parameter is followed, one that is used is not deleted, nonsense is refused."""
    new("Words")
    call("set_parameter", name="Size", value="'S'", unit="text")
    call("set_parameter", name="width", value="60 mm")
    call("set_parameter", name="plate", value="'Plate ' + Size", unit="text")
    plate("width")
    edit("create")
    edit("add_columns", columns=[{"kind": "parameter", "target": n} for n in ("width", "Size", "plate")])
    edit("add", name="Large", values={"width": 90, "Size": "'it\\'s L'"})
    edit("add", name="Sized", values={"width": 90, "plate": "'Size ' + width + ' mm'"})
    doc = App.ActiveDocument

    def told(name):
        data = conf.load(doc)
        found = {c["name"]: c for _t, c in conf.core.places(data) if c["kind"] == "parameter"}
        row = [r["id"] for r in data["rows"] if r["name"] == name][0]
        return conf.cell_words(doc, data, row, found["plate"])

    def all_told(what):
        got = [told(n) for n in ("Words", "Large", "Sized")]
        check(got == ["Plate S", "Plate it's L", "Size 90 mm"], "text, %s" % what, got)

    all_told("told in the original")
    edit("activate", configuration="Large")
    all_told("told in Large")
    from fission180 import parameters_text

    check(parameters_text.value(doc, "plate") == "Plate it's L", "text, Large is the design")
    call("rename", target="width", name="s")
    edit("activate", configuration="Sized")
    all_told("width renamed to s")
    check(parameters_text.value(doc, "plate") == "Size 90 mm", "text, Sized is the design")
    # a foot mark in a size opens no text: the parameter after it is found and followed
    call("set_parameter", name="more", value="5 mm")
    edit("set", configuration="Sized", values={"s": "0.25' + more"})
    check(told("Sized") == "Size 81.2 mm", "text, 0.25' + more", told("Sized"))
    call("rename", target="more", name="extra")
    edit("activate", configuration="Words")
    check(told("Sized") == "Size 81.2 mm", "text, 0.25' + extra", told("Sized"))
    refused("used by", "text: extra is used after a foot mark", "delete_parameter", name="extra")
    edit("activate", configuration="Sized")
    check(parameters_text.value(doc, "plate") == "Size 81.2 mm", "text, Sized is 81.2 mm wide")
    edit("set", configuration="Sized", values={"s": 90})
    edit("activate", configuration="Words")
    for name in ("s", "Size"):
        refused("used by", "text: %s is used" % name, "delete_parameter", name=name)
    refused("cannot be worked out from itself", "text, round in a circle", "edit_configurations",
            action="set", configuration="Large", values={"Size": "'x' + plate"})  # fmt: skip
    all_told("after what was refused")


def step_size():
    new("Size")
    step = plate()
    aspect(
        "size of a step",
        {"kind": "size", "target": step, "size": "Distance"},
        "10 mm",
        "1/2 in",
        volume,
        PLATE,
        60 * 40 * 12.7,
    )


def suppress():
    new("Suppress")
    plate()
    top = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
    call("hole", face=top, at=[30, 20, 10], diameter=8, through_all=True)
    drilled = PLATE - math.pi * 16 * 10
    aspect(
        "suppress",
        {"kind": "suppress", "target": last("PartDesign::Hole")},
        False,
        True,
        volume,
        drilled,
        PLATE,
    )


def visibility():
    new("Visibility")
    plate()
    aspect(
        "visibility",
        {"kind": "visibility", "target": body().Name},
        True,
        False,
        lambda: (bool(body_visibility.drawn(body())), volume()),
        (True, PLATE),
        (False, PLATE),
    )


def physical_material():
    new("Material")
    plate()
    call("physical_material", body=body().Name, material="steel")
    from fission180 import material

    other = [r["key"] for r in material.available() if r["key"].startswith("alumin")][0]
    aspect(
        "physical material",
        {"kind": "material", "target": body().Name},
        "steel",
        other,
        lambda: float(material.mass(body())),
        PLATE * STEEL,
        PLATE * ALUMINIUM,
    )


def look():
    new("Look")
    plate()
    call("appearance", body=body().Name, look="plastic_red")
    keys = [entry["key"] for entry in appearance.library()]
    other = [k for k in keys if k != "plastic_red"][0]

    def worn():
        return (appearance.get(body())["body"] or {}).get("key", "")

    aspect(
        "appearance",
        {"kind": "appearance", "target": body().Name},
        "plastic_red",
        other,
        worn,
        "plastic_red",
        other,
    )


def inserted():
    """The other design: 10 mm thick, and its configuration Thick 15 mm."""
    new("Wheel")
    step = plate()
    edit("create")
    edit("add_columns", columns=[{"kind": "size", "target": step, "size": "Distance"}])
    edit("add", name="Thick", values={"d1": 15})
    path = os.path.join(FOLDER, "Wheel.FCStd")
    call("save", path=path)
    App.closeDocument(App.ActiveDocument.Name)
    call("open_design", path=path)
    new("Car")
    call("save", path=os.path.join(FOLDER, "Car.FCStd"))
    call("import_file", path=path, configuration="Wheel")
    (comp,) = components.list_components(App.ActiveDocument)

    def held():
        there = bodies.list_bodies(App.ActiveDocument)
        return float(sum(b.Shape.Volume for b in there if bodies.has_solid(b)))

    aspect(
        "inserted design",
        {"kind": "insert", "target": comp.Name},
        "Wheel",
        "Thick",
        held,
        PLATE,
        PLATE * 1.5,
    )


def sheet_metal():
    """A flat plate of sheet: its area times the rule's thickness."""
    new("Sheet")
    call("sheet_metal_rule", rule="Thin", set={"units": "mm", "thickness": 1.5}, active=True)
    call("sheet_metal_rule", rule="Thick", set={"units": "mm", "thickness": 3})
    outline = sketch([{"rect": [0, 0, 60, 40]}])
    call("flange", kind="base", profile=outline, rule="Thin", name="Plate")
    aspect(
        "sheet metal rule",
        {"kind": "sheet_metal_rule", "target": body().Name},
        "Thin",
        "Thick",
        volume,
        60 * 40 * 1.5,
        60 * 40 * 3.0,
    )


def plastic_part():
    """A box shelled with the rule's thickness, open at the top."""
    new("Plastic")
    call("plastic_rule", rule="ABS 2 mm", component="design")
    plate()
    top = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
    call("shell", faces=top, thickness=2)
    hollow = lambda t: PLATE - (60 - 2 * t) * (40 - 2 * t) * (10 - t)
    aspect(
        "plastic rule",
        {"kind": "plastic_rule"},
        "ABS 2 mm",
        "ABS 1.5 mm",
        volume,
        hollow(2.0),
        hollow(1.5),
    )


def words(kind):
    new("Words")
    plate()

    def told():
        name = kind if kind == "description" else "part_number"
        return conf.property_of(App.ActiveDocument, None, name)

    aspect(kind, {"kind": kind}, "", "PL-60 x 40", told, "", "PL-60 x 40")


# -- the table itself --------------------------------------------------------------------------
def a_table():
    """width and thick differ in three configurations, and a hole that one has not."""
    new("Table")
    call("set_parameter", parameters={"width": "60 mm", "thick": "10 mm"}, unit="mm")
    plate("width", "thick")
    top = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
    call("hole", face=top, at=[30, 20, 10], diameter=8, through_all=True)
    edit("create")
    edit(
        "add_columns",
        columns=[
            {"kind": "parameter", "target": "width"},
            {"kind": "parameter", "target": "thick"},
            {"kind": "suppress", "target": last("PartDesign::Hole")},
        ],
    )
    edit("add", name="Long", values={"width": 80})
    edit("add", name="Heavy", values={"thick": 20, "Hole 1": True})


def columns(data):
    """The columns' names, short: "width", "thick", "Hole 1"."""
    return [c["name"].split(":")[0] for c in data["columns"]]


def table_volumes(left):
    """{configuration: the volume the design has as that one}, worked out from what is told;
    `left`: the sizes the design kept that are no columns (any more)."""
    found = {}
    for item in table()["configurations"]:
        values = {name.split(":")[0]: value for name, value in item["values"].items()}
        size = lambda name: float(str(values.get(name, left[name])).split()[0])
        thick = size("thick")
        drilled = 0 if values.get("Hole 1") else math.pi * 16 * thick
        found[item["name"]] = size("width") * 40 * thick - drilled
    return found


def both_ways(what, change, width=60, thick=10):
    """One change of the table: Undo gives back what was, Redo what became of it, Save and open
    keep it; and every configuration is still what its row says."""
    before = table()
    change()
    after = table()
    check(before != after, "%s: something changed" % what)
    call("undo")
    check(table() == before, "%s: undone" % what, (table(), before))
    call("redo")
    check(table() == after, "%s: redone" % what, (table(), after))
    reopened("Table")
    check(table() == after, "%s: saved and opened" % what, (table(), after))
    active = [c["name"] for c in after["configurations"] if c["active"]][0]
    for name, wanted in table_volumes({"width": width, "thick": thick}).items():
        edit("activate", configuration=name)
        check(same(volume(), float(wanted)), "%s: %s" % (what, name), (volume(), wanted))
    edit("activate", configuration=active)
    return after


def rows_and_columns():
    a_table()
    names = lambda data: [c["name"] for c in data["configurations"]]
    data = both_ways("add", lambda: edit("add", name="Short", values={"width": 50}))
    check(names(data) == ["Table", "Long", "Heavy", "Short"], "add: at the end", names(data))
    data = both_ways("duplicate", lambda: edit("duplicate", configuration="Long", name="Long 2"))
    check("Long 2" in names(data), "duplicate: its name", names(data))
    copies = [c["values"] for c in data["configurations"] if c["name"].startswith("Long")]
    check(copies[0] == copies[1], "duplicate: the same values", copies)
    data = both_ways("rename", lambda: edit("rename", configuration="Heavy", name="Block"))
    check("Block" in names(data) and "Heavy" not in names(data), "rename", names(data))
    data = both_ways("move", lambda: edit("move", configuration="Short", position=1))
    check(names(data)[1] == "Short", "move: right below the original", names(data))
    edit("activate", configuration="Long 2")
    data = both_ways("delete the active one", lambda: edit("delete", configuration="Long 2"))
    check([c["name"] for c in data["configurations"] if c["active"]] == ["Table"], "the original")
    data = both_ways("move a column", lambda: edit("move_column", column="Hole 1", position=1))
    check(columns(data) == ["Hole 1", "width", "thick"], "move a column", data["columns"])
    # (without the column every configuration has what the design has now)
    data = both_ways("remove a column", lambda: edit("remove_column", column="thick"))
    check(columns(data) == ["Hole 1", "width"], "remove a column", data["columns"])
    refused("cannot be deleted", "the original stays", "edit_configurations", action="delete",
            configuration="Table")  # fmt: skip
    App.closeDocument(App.ActiveDocument.Name)


def theme_tables():
    a_table()
    holder = lambda data: data["theme_tables"][0]
    used = lambda data: {t["name"]: t["used_by"] for t in holder(data)["themes"]}
    data = both_ways(
        "make a theme table", lambda: themes("make", columns=["width", "thick"], name="Size")
    )
    check(holder(data)["name"] == "Size" and len(holder(data)["columns"]) == 2, "Size", data)
    check(
        used(data) == {"Theme 1": ["Table"], "Theme 2": ["Long"], "Theme 3": ["Heavy"]},
        "a theme for each size",
        used(data),
    )
    both_ways("rename a theme table", lambda: themes("rename", theme_table="Size", name="Class"))
    both_ways(
        "rename a theme",
        lambda: themes("rename_theme", theme_table="Class", theme="Theme 2", name="Wide"),
    )
    data = both_ways(
        "add a theme",
        lambda: themes(
            "add_theme", theme_table="Class", name="Huge", values={"width": 100, "thick": 30}
        ),
    )
    check(used(data)["Huge"] == [], "nobody uses it yet")
    data = both_ways(
        "use a theme",
        lambda: themes("use", theme_table="Class", theme="Huge", configuration="Table"),
    )
    check(same(volume(), (100 * 40 - math.pi * 16) * 30), "the active one follows", volume())
    data = both_ways(
        "a value of a theme",
        lambda: themes("set_theme", theme_table="Class", theme="Huge", values={"thick": 25}),
    )
    check(same(volume(), (100 * 40 - math.pi * 16) * 25), "and again", volume())
    refused("used by Table", "a theme in use stays", "edit_theme_tables", action="delete_theme",
            theme_table="Class", theme="Huge")  # fmt: skip
    data = both_ways(
        "delete a theme",
        lambda: themes("delete_theme", theme_table="Class", theme="Theme 1"),
    )
    check("Theme 1" not in used(data), "it is gone", used(data))
    both_ways("a column out of it", lambda: themes("move_out", column="thick"))
    both_ways("and in again", lambda: themes("move_in", column="thick", theme_table="Class"))
    refused("no column", "no such column", "edit_theme_tables", action="move_out", column="depth")
    refused("no theme table", "no such table", "edit_theme_tables", action="rename",
            theme_table="Colour", name="X")  # fmt: skip
    refused("not in the theme table", "another table's column", "edit_theme_tables",
            action="set_theme", theme_table="Class", theme="Huge", values={"Hole 1": True})  # fmt: skip
    # (the design keeps what the active configuration had)
    remove = lambda: themes("remove", theme_table="Class")
    data = both_ways("remove a theme table", remove, width=100, thick=25)
    check(columns(data) == ["Hole 1"], "its columns are gone", data)
    App.closeDocument(App.ActiveDocument.Name)


def steps():
    return (
        parameter,
        text_parameter,
        text_formulas,
        step_size,
        suppress,
        visibility,
        physical_material,
        look,
        inserted,
        sheet_metal,
        plastic_part,
        lambda: words("part_number"),
        lambda: words("description"),
        rows_and_columns,
        theme_tables,
    )


def main():
    only = os.environ.get("FISSION180_PARTS", "").split()
    for step in steps():
        if only and step.__name__ not in only:
            continue
        try:
            step()
        except Exception as exc:
            import traceback

            traceback.print_exc()
            check(False, step.__name__, exc)
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("configurations matrix done %d" % _count[0], flush=True)
