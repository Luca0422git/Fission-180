# SPDX-License-Identifier: LGPL-2.1-or-later
"""The columns of track D2 (fission180/configurations_more.py) in real FreeCAD, no window; run by
Fission180Tests/unit/test_configurations_freecad.py. Each goes through the same mill as the older ones
(configurations_matrix_check.aspect: switched, undone, redone, typed into, saved, opened, by the AI
connector's tools), then what is special in it. What is measured is worked out by hand: where a part
stands, a drill's and a head's cylinder (ISO 2306, ISO 273 and DIN 974-1 say how wide). Prints
"configurations more BAD <what>" for every failed check and "configurations more done <n>" at the end.
"""

import json
import math
import traceback

import FreeCAD as App

from Fission180Tests.docs.tool_examples import ASM_HINGED, ASM_SLIDER
from Fission180Tests.headless import configurations_matrix_check as m
from fission180 import bodies, components, joints, parameters
from fission180 import configurations as conf
from fission180 import configurations_core as core

_count = [0]
TOP = {"normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
call, edit = m.call, m.edit


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("configurations more BAD %s %s" % (what, detail), flush=True)
    return ok


m.check = check  # (the mill counts here)


def cylinder(diameter, length):
    return math.pi * diameter**2 / 4 * length


def assembly(steps):
    for step in steps:
        call(step["tool"], **step.get("args", {}))
    return App.ActiveDocument


def middle(label):
    """Where the middle of a component's body is, in the design."""
    (part,) = [c for c in components.list_components(App.ActiveDocument) if c.Label == label]
    (one,) = components.present_bodies_in(App.ActiveDocument, part)
    box = bodies.global_shape(one).BoundBox
    return [round(v, 4) + 0.0 for v in (box.Center.x, box.Center.y, box.Center.z)]


def joint(kind="revolute"):
    return [j for j in joints.joints(App.ActiveDocument) if joints.fusion_type(j) == kind][0]


# The arm: from x -5 to 50, y -5 to 5, z 10 to 15, turning about Z at the origin: its middle at 22.5.
def joint_position():
    m.new("Hinge")
    assembly(ASM_HINGED)
    m.aspect(
        "a hinge's angle",
        {"kind": "joint_position", "target": joint().Name, "size": "angle"},
        "0 deg",
        "90 deg",
        lambda: middle("Arm"),
        [22.5, 0.0, 12.5],
        [0.0, 22.5, 12.5],
    )
    m.new("Rail")
    assembly(ASM_SLIDER)
    start = middle("Slide")
    check(start == [65, -25, 15], "the slide's middle", start)
    way = -1 if _slides_back() else 1
    m.aspect(
        "a slider's slide",
        {"kind": "joint_position", "target": joint("slider").Name, "size": "slide"},
        "0 mm",
        "2 cm",
        lambda: middle("Slide"),
        [65.0, -25.0, 15.0],
        [65.0 + 20 * way, -25.0, 15.0],
    )


def _slides_back():
    """Which way this joint's slide counts (its own axis points along +X or -X)."""
    call("drive_joint", joint=joint("slider").Name, slide=1)
    back = middle("Slide")[0] < 65
    call("undo")
    check(middle("Slide") == [65, -25, 15], "driven and undone", middle("Slide"))
    return back


def limits_of(name="revolute"):
    return joints.limits(joint(name))["angle"]


def joint_limits():
    m.new("Limits")
    assembly(ASM_HINGED)
    call("edit_joint", joint=joint().Name, limits={"angle": {"min": -30, "max": 60}})
    m.aspect(
        "a joint's maximum",
        {"kind": "joint_limit", "target": joint().Name, "size": "angle.max"},
        "60 deg",
        "45 deg",
        lambda: [float(limits_of()["min"]), float(limits_of()["max"]), round(joints.value(joint())[0], 4)],
        [-30.0, 60.0, 0.0],
        [-30.0, 45.0, 0.0],
    )


def pushed_by_a_limit():
    """The arm at 90 degrees, no limit; Half may turn to 45, Third to 30 only: it stands there, and at
    90 again in the first, whatever was shown between."""
    m.new("Pushed")
    doc = assembly(ASM_HINGED)
    turned = lambda: round(joints.value(joint())[0], 4)
    call("drive_joint", joint=joint().Name, angle=90)
    call("set_parameter", name="most", value=45, unit="deg")
    edit("create")
    edit("add_columns", columns=[
        {"kind": "joint_limit", "target": joint().Name, "size": "angle.max"},
        {"kind": "joint_limit", "target": joint().Name, "size": "angle.min"},
    ])  # fmt: skip
    first = m.table()["configurations"][0]["name"]
    values = m.table()["configurations"][0]["values"]
    check(list(values.values()) == ["", ""], "limits that are off", values)
    label = joint().Label + ": Maximum Angle"
    edit("add", name="Half", values={label: "most"})
    edit("add", name="Third", values={label: 30})
    check(turned() == 90, "adding moves nothing", turned())
    trail = [("Half", 45), (first, 90), ("Third", 30), ("Half", 45), ("Third", 30), (first, 90)]
    for name, angle in trail:
        edit("activate", configuration=name)
        check(turned() == angle, "pushed: %s" % name, turned())
    for _i in range(3):
        call("undo")
    check(turned() == 30, "pushed, undone to Third", turned())
    m.reopened("Pushed")
    doc = App.ActiveDocument
    edit("activate", configuration=first)
    check(turned() == 90, "pushed: opened again, the first", turned())
    edit("activate", configuration="Half")
    check(conf.load(doc)["rows"][1]["cells"], "cells")
    check(limits_of()["max"] == 45, "the limit follows its parameter", limits_of())
    call("rename", target="most", name="far")
    edit("activate", configuration=first)
    edit("activate", configuration="Half")
    check(turned() == 45 and "far" in json.dumps(m.table()), "the parameter renamed", m.table())
    m.refused("used by", "a parameter a limit uses", "delete_parameter", name="far")
    # moved by hand in a row: it belongs to that row, nothing jumps back later
    call("drive_joint", joint=joint().Name, angle=10)
    edit("activate", configuration=first)
    check(turned() == 10, "turned by hand after the push: it stays there", turned())
    # a minimum above the maximum
    edit("add", name="Wrong", values={label: 10, joint().Label + ": Minimum Angle": 20})
    m.refused("more than its maximum", "20 to 10", "edit_configurations", action="activate", configuration="Wrong")
    check(turned() == 10 and limits_of()["max"] is None, "refused: nothing changed", limits_of())
    App.closeDocument(doc.Name)


def limits_and_position():
    """Position and limit in one table: a position its limit does not allow is refused with the reason."""
    m.new("Both")
    doc = assembly(ASM_HINGED)
    edit("create")
    edit("add_columns", columns=[
        {"kind": "joint_position", "target": joint().Name, "size": "angle"},
        {"kind": "joint_limit", "target": joint().Name, "size": "angle.max"},
    ])  # fmt: skip
    where, most = joint().Label + ": Angle", joint().Label + ": Maximum Angle"
    first = m.table()["configurations"][0]["name"]
    edit("add", name="Open", values={where: 120, most: 130})
    edit("add", name="Shut", values={where: 5, most: 10})
    edit("add", name="Never", values={where: 50, most: 40})
    for name, angle in (("Open", 120), ("Shut", 5), ("Open", 120), (first, 0), ("Shut", 5)):
        edit("activate", configuration=name)
        check(abs(joints.value(joint())[0] - angle) < 1e-4, "both: %s" % name, joints.value(joint()))
    m.refused("40", "past its limit", "edit_configurations", action="activate", configuration="Never")
    check(abs(joints.value(joint())[0] - 5) < 1e-4, "refused: it stays at 5", joints.value(joint()))
    check(not joints.positions_dirty(doc), "no move waits to be captured")
    m.refused("not a formula", "a formula for a place", "edit_configurations", action="set",
              configuration="Open", values={where: "2 * 30 deg + most"[:10]})  # fmt: skip
    call("drive_joint", joint=joint().Name, lock=True)
    m.refused("locked", "a locked joint", "edit_configurations", action="activate", configuration="Open")
    # another kind of joint has no angle: the column goes
    App.closeDocument(doc.Name)


# -- holes: a plate 60 x 40 x 10 with one through it
def holed(**args):
    m.new("Holed")
    m.plate()
    call("hole", face=TOP, at=[30, 20, 10], through_all=True, **args)
    return m.last("PartDesign::Hole")


def tapped_hole():
    """ISO 2306: the drill for M6x1 is 5.0, for M8x1.25 6.8 mm (6.75 by nominal less pitch)."""
    name = holed(tap_type="tapped", designation="M6x1")
    small = m.volume()
    wide = App.ActiveDocument.getObject(name).Diameter.Value
    check(abs(wide - 5.0) <= 0.06, "M6x1 is drilled 5.0", wide)
    check(abs(small - (m.PLATE - cylinder(wide, 10))) < 1e-3, "one cylinder is gone", small)
    from fission180 import thread_tables

    other = thread_tables.find("iso", "M8x1.25")
    check(other is not None, "M8x1.25 is there")
    App.closeDocument(App.ActiveDocument.Name)
    name = holed(tap_type="tapped", designation="M8x1.25")
    large, drill = m.volume(), App.ActiveDocument.getObject(name).Diameter.Value
    check(abs(drill - 6.8) <= 0.06, "M8x1.25 is drilled 6.8", drill)
    App.closeDocument(App.ActiveDocument.Name)
    name = holed(tap_type="tapped", designation="M6x1")
    m.aspect("a tapped hole", {"kind": "hole_size", "target": name}, "M6x1", "M8x1.25", m.volume, small, large)


def headed_hole():
    """ISO 273, normal: 6.6 for M6, 9 for M8. The head by DIN 974-1 for ISO 4762: 11 for M6, 15 for
    M8; how deep is read from the design. Then a head typed over by hand: it comes back too."""
    from fission180 import hole

    def make(size):
        return holed(tap_type="clearance", size=size, hole_type="counterbore", fastener="socket_head",
                     fastener_head=True)  # fmt: skip

    def by_hand(size, drill, head):
        o = hole.read(App.ActiveDocument.getObject(m.last("PartDesign::Hole")))
        check(abs(o["cbore_diameter"] - head) < 1e-6, "head of M%s" % size, o["cbore_diameter"])
        deep = o["cbore_depth"]
        return m.PLATE - cylinder(head, deep) - cylinder(drill, 10 - deep)

    volumes = {}
    for size, drill, head in (("6", 6.6, 11), ("8", 9, 15)):
        make(size)
        volumes[size] = by_hand(size, drill, head)
        check(abs(m.volume() - volumes[size]) < 1e-3, "M%s by hand" % size, (m.volume(), volumes[size]))
        App.closeDocument(App.ActiveDocument.Name)
    name = make("6")
    m.aspect("a screw's hole", {"kind": "hole_size", "target": name}, "M6", "M8", m.volume, volumes["6"], volumes["8"])
    name = make("6")
    step = App.ActiveDocument.getObject(name)
    options = hole.read(step)
    options.update(cbore_diameter=13.5, cbore_depth=7.25)
    hole.apply(step, options)
    App.ActiveDocument.recompute()
    own = m.PLATE - cylinder(13.5, 7.25) - cylinder(6.6, 2.75)
    m.aspect("a head typed over", {"kind": "hole_size", "target": name}, "M6; head 13.5 x 7.25", "M8", m.volume, own,
             volumes["8"])  # fmt: skip
    name = make("6")
    edit("create")
    edit("add_columns", columns=[{"kind": "hole_size", "target": name}])
    m.refused("no size 'M7.5'", "no such size", "edit_configurations", action="add", name="x", values={"Hole 1": "M7.5"})
    App.closeDocument(App.ActiveDocument.Name)


def thread_size():
    """A 10 mm pin with M10x1.5; the row Thin is an 8 mm pin with M8x1.25, both at once; the thread is
    cut for real, so its volume is that of the same pin made fresh."""

    def pin(width, designation):
        m.new("Pin")
        call("set_parameter", name="across", value=width, unit="mm")
        call("primitive", kind="cylinder", plane="XY", diameter="across", height=12)
        call("thread", faces={"type": "cylinder", "count": 1}, designation=designation, modeled=True)
        (one,) = bodies.solid_bodies(App.ActiveDocument)
        return lambda: float(bodies.solid_bodies(App.ActiveDocument)[0].Shape.Volume)

    volumes = {}
    for width, designation in ((8, "M8x1.25"), (10, "M10x1.5"), (10, "M10x1")):
        volumes[designation] = pin(width, designation)()
        full = cylinder(width, 12)
        check(0.7 * full < volumes[designation] < full, "%s is cut" % designation, (volumes[designation], full))
        App.closeDocument(App.ActiveDocument.Name)
    measure = pin(10, "M10x1.5")
    (name,) = [o.Name for o in App.ActiveDocument.Objects if getattr(o, "Fission180Type", "") == "Thread"]
    column = {"kind": "thread_size", "target": name}
    m.aspect("a thread", column, "M10x1.5", "M10x1", measure, volumes["M10x1.5"], volumes["M10x1"])
    measure = pin(10, "M10x1.5")
    edit("create")
    edit("add_columns", columns=[{"kind": "parameter", "target": "across"}, column])
    first = m.table()["configurations"][0]["name"]
    title = m.table()["columns"][1]["name"]
    edit("add", name="Thin", values={"across": 8, title: "m8 x 1.25"})
    for row, designation in (("Thin", "M8x1.25"), (first, "M10x1.5"), ("Thin", "M8x1.25")):
        text = edit("activate", configuration=row)
        check("fails" not in text, "a thinner pin: nothing fails", text)
        check(abs(measure() - volumes[designation]) < 1e-3, "a thinner pin: %s" % row, (measure(), volumes[designation]))
    App.closeDocument(App.ActiveDocument.Name)


def words_of_a_text():
    """The letter raised on the plate, another in each row; a text with a parameter in it."""
    sizes = {}
    for letter in ("S", "L"):
        m.new("Letter")
        m._lettered("'%s'" % letter)
        sizes[letter] = m.volume()
        App.closeDocument(App.ActiveDocument.Name)
    m.new("Words")
    m._lettered("S")
    from fission180 import text

    (one,) = [o for o in App.ActiveDocument.Objects if text.is_text(o)]
    m.aspect("a sketch's text", {"kind": "text", "target": one.Name}, "S", "'L'", m.volume, sizes["S"], sizes["L"])
    m.new("Named")
    call("set_parameter", name="width", value="60 mm")
    m._lettered("S")
    doc = App.ActiveDocument
    (one,) = [o for o in doc.Objects if text.is_text(o)]
    edit("create")
    edit("add_columns", columns=[{"kind": "parameter", "target": "width"},
                                 {"kind": "text", "target": text.sketch_of(one).Name}])  # fmt: skip
    title = m.table()["columns"][1]["name"]
    first = m.table()["configurations"][0]["name"]
    edit("add", name="Wide", values={"width": 75, title: "'W ' + width"})
    edit("activate", configuration="Wide")
    check(one.ResolvedText.startswith("W 75"), "it names the parameter of its row", one.ResolvedText)
    table = conf.load(doc)
    told = conf.cell_words(doc, table, table["rows"][1]["id"], table["columns"][1])
    edit("activate", configuration=first)
    check(one.ResolvedText == "S", "and S again", one.ResolvedText)
    table = conf.load(doc)
    check(conf.cell_words(doc, table, table["rows"][1]["id"], table["columns"][1]) == told and "75" in told,
          "a drawing's table says 75 in either", told)  # fmt: skip
    call("rename", target="width", name="across")
    edit("activate", configuration="Wide")
    check(one.ResolvedText.startswith("W 75"), "its parameter renamed", one.ResolvedText)
    m.refused("empty text", "no words", "edit_configurations", action="set", configuration="Wide", values={title: " "})
    App.closeDocument(doc.Name)


def written_and_changed_by_hand():
    """A row's position is in its file; a joint, a hole changed by hand into what has no such size takes
    its column along, and Undo brings both back."""
    import os

    import Part

    from fission180 import hole

    m.new("Out")
    doc = assembly(ASM_HINGED)
    edit("create")
    edit("add_columns", columns=[{"kind": "joint_position", "target": joint().Name, "size": "angle"}])
    edit("add", name="Up", values={joint().Label + ": Angle": 90})
    folder = os.path.join(m.FOLDER, "out")
    call("export_configurations", folder=folder)
    reach = {}
    for name in os.listdir(folder):
        box = Part.read(os.path.join(folder, name)).BoundBox
        reach[name.split("-")[-1]] = round(box.YMax, 3)
    check(reach.get("Up.step") == 50 and sorted(reach.values())[0] == 40, "the arm stands up in its file", reach)
    check(middle("Arm") == [22.5, 0, 12.5], "the design stays")
    doc.openTransaction("Edit Joint")
    joints.set_type(joint(), "rigid")
    doc.commitTransaction()
    check(m.table()["columns"] == [], "a rigid joint has no angle", m.table()["columns"])
    call("undo")
    edit("activate", configuration="Up")
    check(middle("Arm") == [0, 22.5, 12.5], "undone: its column is back", middle("Arm"))
    App.closeDocument(doc.Name)
    name = holed(tap_type="tapped", designation="M6x1")
    doc = App.ActiveDocument
    edit("create")
    edit("add_columns", columns=[{"kind": "hole_size", "target": name}, {"kind": "suppress", "target": name}])
    size, off = [c["id"] for c in m.table()["columns"]]
    edit("add", name="None", values={off: True, size: "M8x1.25"})
    first = m.table()["configurations"][0]["name"]
    edit("activate", configuration="None")
    check(m.volume() == m.PLATE, "off", m.volume())
    edit("set", configuration="None", values={off: False})
    wide = doc.getObject(name).Diameter.Value
    check(abs(wide - 6.8) <= 0.06, "its size was set while it was off", wide)
    edit("activate", configuration=first)
    step = doc.getObject(name)
    options = hole.read(step)
    options.update(tap_type="simple", diameter=7)
    doc.openTransaction("Edit Hole")
    hole.apply(step, options)
    doc.commitTransaction()
    doc.recompute()
    check([c["kind"] for c in m.table()["columns"]] == ["suppress"], "a plain hole has no such size")
    doc.undo()
    check(len(m.table()["columns"]) == 2, "undone: the column too", m.table()["columns"])
    App.closeDocument(doc.Name)


def inserted_deeper():
    """Wheel (10 or 15 thick) stands in the component Axle of Cart; Cart's rows Light and Heavy pick
    Wheel's; Train takes Cart's rows: what stands in Train is the wheel of that row."""
    import os

    m.new("Wheel")
    step = m.plate()
    edit("create")
    edit("add_columns", columns=[{"kind": "size", "target": step, "size": "Distance"}])
    edit("add", name="Thick", values={"d1": 15})
    wheel = os.path.join(m.FOLDER, "DeepWheel.FCStd")
    call("save", path=wheel, overwrite=True)
    m.new("Cart")
    cart = os.path.join(m.FOLDER, "DeepCart.FCStd")
    call("save", path=cart, overwrite=True)
    call("new_component", label="Axle")
    call("import_file", path=wheel, configuration="Wheel")
    doc = App.ActiveDocument
    parts = {c.Label: c for c in components.list_components(doc)}
    (inside,) = [c for label, c in parts.items() if label != "Axle"]
    if not components.is_inside(inside, parts["Axle"]):
        call("move_to_component", targets=[inside.Name], component=parts["Axle"].Name)
    check(components.is_inside(inside, parts["Axle"]), "the wheel is in Axle")

    def held():
        there = bodies.list_bodies(App.ActiveDocument)
        return float(sum(b.Shape.Volume for b in there if bodies.has_solid(b)))

    m.aspect("inserted in a component", {"kind": "insert", "target": inside.Name}, "Wheel", "Thick", held,
             m.PLATE, m.PLATE * 1.5)  # fmt: skip
    call("open_design", path=cart)
    first = m.table()["configurations"][0]["name"]
    call("save", path=cart, overwrite=True)
    m.new("Train")
    train = os.path.join(m.FOLDER, "DeepTrain.FCStd")
    call("save", path=train, overwrite=True)
    call("import_file", path=cart, configuration=first)
    comp = [c for c in components.list_components(App.ActiveDocument) if conf._shown_row(c) is not None][0]
    m.aspect("two levels down", {"kind": "insert", "target": comp.Name}, first, "Other", held,
             m.PLATE, m.PLATE * 1.5)  # fmt: skip


def in_a_file_and_a_series():
    """The new columns in a spreadsheet and in a series."""
    from fission180 import configurations_series as series
    from fission180 import configurations_sheet as sheet

    m.new("Hinge")
    doc = assembly(ASM_HINGED)
    edit("create")
    edit("add_columns", columns=[
        {"kind": "joint_position", "target": joint().Name, "size": "angle"},
        {"kind": "joint_limit", "target": joint().Name, "size": "angle.max"},
    ])  # fmt: skip
    lines = sheet.lines_of(doc)[0]
    check(lines[0][1].endswith("(deg)") and lines[1][1:3] == [0, "Off"], "in a sheet", lines)
    from fission180 import sheet_files

    cells = [[sheet_files.Cell(str(c), c if isinstance(c, (int, float)) else None) for c in line] for line in lines]
    cells.append([sheet_files.Cell(t) for t in ("Up", "90", "off", "")])
    cells.append([sheet_files.Cell(t) for t in ("Half", "45", "60", "")])
    made = sheet.plan(doc, sheet_files.Sheet(cells, False))
    check(not made.unread and not made.changes and len(made.new) == 2, "read from a sheet", vars(made))
    sheet.apply(doc, made)
    by = {c.word: c for c in series.fields(doc)}
    column = next(c for c in by.values() if c.kind == "joint_value")
    values, _note = series.ranged(column, "0", "90", "30")
    plan = series.plan(doc, [(column, values)], "At {%s}" % column.word)
    check([r["name"] for r in plan.rows] == ["At 30", "At 60"], "a series: 0 and 90 are there", plan.words())
    series.make(doc, plan)
    for name, angle in (("Half", 45), ("At 60", 60), ("Up", 90)):
        conf.activate(doc, core.row_named(conf.load(doc), name)["id"])
        check(abs(joints.value(joint())[0] - angle) < 1e-4, "from a sheet or a series: %s" % name, joints.value(joint()))
    App.closeDocument(doc.Name)


JOINTS = (joint_position, joint_limits, pushed_by_a_limit, limits_and_position, in_a_file_and_a_series)
STEPS = (tapped_hole, headed_hole, thread_size, words_of_a_text, written_and_changed_by_hand, inserted_deeper)


def main(parts=JOINTS + STEPS):
    for part in parts:
        try:
            part()
        except Exception:
            check(False, part.__name__, traceback.format_exc())
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("configurations more done %d" % _count[0], flush=True)


def main_joints():
    main(JOINTS)


def main_steps():
    main(STEPS)
