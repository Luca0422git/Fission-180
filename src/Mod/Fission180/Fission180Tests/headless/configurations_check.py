# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configurations (gap G-66) in real FreeCAD, no window; run by
Fission180Tests/unit/test_configurations_freecad.py. Prints "configurations check BAD <what>"
for every failed check and "configurations check done <n>" at the end.

The design: a block 20 x 10 x 5 mm (user parameters width = 20 mm, depth = width / 2; the
height 5 mm is the Pad's own size) with a 4 x 4 mm hole through it (a Pocket), and a second
block 10 x 10 x 5 mm beside it. Volumes by hand:

    the block                 20 x 10 x 5  = 1000 mm3, less the hole 4 x 4 x 5 = 80: 920
    width 30 (depth 15)       30 x 15 x 5  = 2250 - 80 = 2170
    height 8 (20 x 10)        20 x 10 x 8  = 1600 - 128 = 1472
"""

import math
import os
import tempfile

import FreeCAD as App
import Part
import Sketcher

from fission180 import appearance, bodies, body_visibility, components
from fission180 import configurations as conf
from fission180 import configurations_core as core
from fission180 import design_insert, material, parameters, timeline_ops

_count = [0]
V = App.Vector


def check(ok, what, detail=""):
    _count[0] += 1
    print(
        "configurations check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def near(got, wanted, what):
    check(abs(got - wanted) < 1e-6 * max(1.0, abs(wanted)), what, "%r, not %r" % (got, wanted))


def refused(fn, words, what):
    try:
        fn()
    except (conf.Error, parameters.core.ParameterError, ValueError) as exc:
        check(words in str(exc), what, "said: %s" % exc)
        return
    check(False, what, "not refused")


def rectangle(body, name, x, y, w, h):
    sketch = body.newObject("Sketcher::SketchObject", name)
    plane = [f for f in body.Origin.OriginFeatures if f.Role == "XY_Plane"][0]
    sketch.AttachmentSupport = [(plane, "")]
    sketch.MapMode = "FlatFace"
    pts = [V(x, y, 0), V(x + w, y, 0), V(x + w, y + h, 0), V(x, y + h, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    for i in range(4):
        sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
    for i in (0, 2):
        sketch.addConstraint(Sketcher.Constraint("Horizontal", i))
    for i in (1, 3):
        sketch.addConstraint(Sketcher.Constraint("Vertical", i))
    sketch.addConstraint(Sketcher.Constraint("DistanceX", -1, 1, 0, 1, x))
    sketch.addConstraint(Sketcher.Constraint("DistanceY", -1, 1, 0, 1, y))
    across = sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, w))
    up = sketch.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, h))
    return sketch, ".Constraints[%d]" % across, ".Constraints[%d]" % up


def design(name="Bracket"):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    parameters.add_user(doc, "width", "mm", "20 mm")
    parameters.add_user(doc, "depth", "mm", "width / 2")
    block = components.new_body_in(doc, None, label="Block")
    sketch, across, up = rectangle(block, "Base", 0, 0, 20, 10)
    parameters.set_model(doc, {"object": sketch.Name, "path": across}, "width")
    parameters.set_model(doc, {"object": sketch.Name, "path": up}, "depth")
    pad = block.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 5
    block.Tip = pad
    cut, _a, _u = rectangle(block, "Cut", 3, 3, 4, 4)
    hole = block.newObject("PartDesign::Pocket", "Pocket")
    hole.Profile, hole.Type, hole.Midplane = cut, 1, True
    block.Tip = hole
    second = components.new_body_in(doc, None, label="Second")
    other, _a, _u = rectangle(second, "Other", 50, 0, 10, 10)
    pad2 = second.newObject("PartDesign::Pad", "Pad2")
    pad2.Profile, pad2.Length = other, 5
    second.Tip = pad2
    doc.recompute()
    doc.clearUndos()
    return doc, block, second


def rows(doc):
    return conf.load(doc)["rows"]


def value(doc, row, column):
    return core.resolve(conf.load(doc), row)[column]


def table_and_sizes():
    doc, block, _second = design()
    near(block.Shape.Volume, 920, "the design as made")
    refused(lambda: conf.add_rows(doc), "no configurations yet", "no table: said plainly")
    conf.create(doc)
    check(conf.is_configured(doc), "configured")
    check(len(doc.UndoNames) == 1, "Create is one undo step", doc.UndoNames)
    refused(lambda: conf.create(doc), "already", "a second table is refused")
    check(
        conf.STORE not in [o.Name for o, _b in timeline_ops.steps(doc)], "no step in the timeline"
    )
    width, depth, height = conf.add_columns(
        doc,
        [
            conf.aspect_for(doc, "parameter", name="width"),
            conf.aspect_for(doc, "parameter", name="depth"),
            conf.aspect_for(doc, "model", doc.getObject("Pad"), "Length"),
        ],
    )
    first = rows(doc)[0]["id"]
    check(
        [value(doc, first, c) for c in (width, depth, height)] == ["20 mm", "width / 2", "5 mm"],
        "the cells start with what the design has",
        [value(doc, first, c) for c in (width, depth, height)],
    )
    wide, tall = conf.add_rows(doc, 2)
    conf.set_cell(doc, wide, width, "30")
    check(value(doc, wide, width) == "30 mm", "a number gets its unit")
    near(block.Shape.Volume, 920, "a cell of another configuration leaves the design alone")
    conf.set_cell(doc, tall, height, "4 mm * 2")
    steps = len(doc.UndoNames)
    check(conf.activate(doc, wide) == "", "activate Wide")
    check(len(doc.UndoNames) == steps + 1, "one undo step to activate", doc.UndoNames)
    near(block.Shape.Volume, 2170, "Wide: 30 x 15 x 5 less the hole")
    conf.activate(doc, tall)
    near(block.Shape.Volume, 1472, "Tall: 20 x 10 x 8 less the hole")
    check(dict(doc.getObject("Pad").ExpressionEngine) != {}, "a formula of a cell is a formula")
    doc.undo()
    near(block.Shape.Volume, 2170, "Undo: Wide again")
    check(conf.load(doc)["active"] == wide, "Undo: and active")
    doc.redo()
    near(block.Shape.Volume, 1472, "Redo: Tall again")
    conf.activate(doc, first)
    near(block.Shape.Volume, 920, "the first one is what it was")

    # changed outside the table: the active configuration's own
    parameters.set_user(doc, "width", "40 mm")
    doc.recompute()
    check(value(doc, first, width) == "40 mm", "Change Parameters changes the active one")
    check(value(doc, tall, width) == "20 mm", "and no other one")
    conf.activate(doc, tall)
    near(block.Shape.Volume, 1472, "Tall did not change")
    conf.activate(doc, first)
    near(block.Shape.Volume, 40 * 20 * 5 - 80, "40 x 20 x 5 was kept")

    # typed in the active row: the design follows; what it cannot be is refused
    conf.set_cell(doc, first, width, "2 cm")
    near(block.Shape.Volume, 920, "typed in the active row: 2 cm")
    check(value(doc, first, width) == "2 cm", "and stays spelled 2 cm")
    refused(lambda: conf.set_cell(doc, first, width, "nothing_like_it"), "nothing_like_it", "name")
    refused(lambda: conf.set_cell(doc, wide, width, "30 deg"), "", "an angle is no length")
    refused(lambda: conf.set_cell(doc, wide, width, "width * 2"), "itself", "not from itself")
    steps = len(doc.UndoNames)
    refused(lambda: conf.set_cell(doc, first, height, "0 mm"), "", "a height of 0 is refused")
    near(block.Shape.Volume, 920, "a refused value changes nothing")
    check(len(doc.UndoNames) == steps, "and leaves no undo step", doc.UndoNames)
    check(value(doc, first, height) == "5 mm", "the cell is as it was", value(doc, first, height))

    # width from depth in one configuration, depth from width in the other: no circle on the way
    conf.set_cells(doc, [(wide, width, "depth * 2"), (wide, depth, "12 mm")])
    conf.activate(doc, wide)
    near(block.Shape.Volume, 24 * 12 * 5 - 80, "width = depth * 2 with depth 12")
    conf.activate(doc, first)
    near(block.Shape.Volume, 920, "and back to depth = width / 2")

    # rename, delete, order
    parameters.rename_user(doc, "depth", "deep")
    check(value(doc, wide, width) == "deep * 2", "a rename reaches the cells")
    parameters.add_user(doc, "extra", "mm", "1 mm")
    conf.set_cell(doc, tall, height, "extra * 8")
    refused(lambda: parameters.remove_user(doc, "extra"), "configuration table", "used by a cell")
    conf.activate(doc, tall)
    near(block.Shape.Volume, 1472, "8 x 1 mm high")
    conf.delete_rows(doc, [tall])
    check([r["id"] for r in rows(doc)] == [first, wide], "the active one deleted")
    near(block.Shape.Volume, 920, "the original one is active then")
    refused(lambda: conf.delete_rows(doc, [first]), "original", "the original one stays")

    # a sketch dimension keeps its column when the constraints before it go
    sketch = doc.getObject("Other")
    spot = conf.aspect_for(doc, "model", sketch, ".Constraints[10]")
    size = conf.add_columns(doc, [spot])[0]
    conf.set_cell(doc, wide, size, "25 mm")
    sketch.delConstraint(8)
    conf.activate(doc, wide)
    near(doc.getObject("Pad2").Shape.Volume, 25 * 10 * 5, "found again")
    conf.activate(doc, first)

    # saved with another value than was last written, opened again
    parameters.set_user(doc, "width", "22 mm")
    doc.recompute()
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "Bracket.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    check(value(doc, first, width) == "22 mm", "saved")
    check(conf.stored(doc) == conf.load(doc), "the file holds what the design had")
    conf.activate(doc, wide)
    near(doc.getObject("Pocket").Shape.Volume, 24 * 12 * 5 - 80, "works after opening")


def what_fails_is_told_once():
    """A sketch with a size of 0: the sketch says it. The Extrude made from it is not blamed as well ("a curve
    was deleted" was no help: nobody had deleted one)."""
    doc, _block, _second = design()
    conf.create(doc)
    (width,) = conf.add_columns(doc, [conf.aspect_for(doc, "parameter", name="width")])
    first = rows(doc)[0]["id"]
    (none,) = conf.add_rows(doc)
    conf.set_cell(doc, none, width, "3 mm - 3 mm")
    words = conf.activate(doc, none)
    check("Sketch 1: " in words and "more than 0" in words, "the sketch says its size is 0", words)
    check("Extrude" not in words, "the Extrudes that follow from it are not blamed", words)
    check(conf.activate(doc, first) == "", "back to the first: nothing fails", conf.problems(doc))
    sizes = [e for e in conf.aspects(doc) if e["aspect"]["kind"] == "model" and e["aspect"]["object"] == "Cut"]
    check(sizes and all(e["now"] for e in sizes), "Configure shows each size's value", sizes)


def each_step_is_looked_at_once():
    """Whether a step has nothing solid left takes its volume: only steps with another shape are asked again."""
    doc, _block, _second = design("Looked At")
    conf.create(doc)
    first = rows(doc)[0]["id"]
    (hole,) = conf.add_columns(doc, [conf.aspect_for(doc, "suppress", doc.getObject("Pocket"))])
    (plain,) = conf.add_rows(doc)
    conf.set_cell(doc, plain, hole, True)
    asked, look = [], conf._EMPTY.work
    conf._EMPTY.work = lambda shape: asked.append(shape) or look(shape)
    try:
        for _seen in conf.look_ahead(doc):
            pass
        check(len(asked) == 3, "ahead: every solid step is looked at", len(asked))
        del asked[:]
        check(conf.activate(doc, plain) == "" and len(asked) <= 1, "only the step that changed is looked at", len(asked))
        conf._EMPTY.forget(doc.Name, ["Pad2"])
        conf._EMPTY.work = lambda shape: shape.isPartner(doc.getObject("Pad2").Shape) or look(shape)
        words = conf.activate(doc, first)
        check("its solid would be empty" in words, "a step with nothing solid left is told", words)
        check(conf.problems(doc) == words, "... and told again", conf.problems(doc))
    finally:
        conf._EMPTY.work = look
        conf._EMPTY.forget(doc.Name)


def one_object_configured():
    """Configure on one body or step lists what the whole list has for it, without reading every size."""
    doc, block, _second = design("One")
    conf.create(doc)
    everything = conf.aspects(doc)
    for name in ("Pad", "Pocket", "Base", block.Name):
        wanted = [e for e in everything if e["aspect"].get("object") == name]
        got = conf.aspects(doc, {name})
        check(wanted and got == wanted, "only %s" % name, (len(got), len(wanted)))
    read, sizes = [], parameters.model_parameters
    parameters.model_parameters = lambda doc: read.append(doc) or sizes(doc)
    try:
        conf.aspects(doc, {block.Name})
    finally:
        parameters.model_parameters = sizes
    check(not read, "a body has no sizes: none are read")


def suppression():
    doc, block, second = design("Plates")
    conf.create(doc)
    first = rows(doc)[0]["id"]
    hole, lone = conf.add_columns(
        doc,
        [
            conf.aspect_for(doc, "suppress", doc.getObject("Pocket")),
            conf.aspect_for(doc, "suppress", doc.getObject("Pad2")),
        ],
    )
    plain, single = conf.add_rows(doc, 2)
    conf.set_cell(doc, plain, hole, True)
    conf.set_cell(doc, single, lone, True)
    steps = len(doc.UndoNames)
    check(conf.activate(doc, plain) == "", "activate Plain")
    check(len(doc.UndoNames) == steps + 1, "one undo step", doc.UndoNames)
    near(block.Shape.Volume, 1000, "no hole: 20 x 10 x 5")
    check(conf.activate(doc, single) == "", "a body's only step off is no failure")
    near(block.Shape.Volume, 920, "the hole is back")
    check(timeline_ops.is_suppressed(doc.getObject("Pad2")), "the second block is off")
    check(not bodies.has_solid(second), "and its body has no solid")
    conf.activate(doc, first)
    near(second.Shape.Volume, 500, "the second block is back")

    # by hand in the timeline: the active configuration's own
    timeline_ops.suppress(doc, ["Pocket"])
    check(value(doc, first, hole) is True, "Suppress in the timeline")
    check(value(doc, single, hole) is False, "leaves the others alone")
    conf.activate(doc, single)
    near(block.Shape.Volume, 920, "and their hole")
    conf.activate(doc, first)
    near(block.Shape.Volume, 1000, "kept suppressed")
    conf.set_column(doc, hole, "invert")
    check([value(doc, r, hole) for r in (first, plain, single)] == [False, False, True], "invert")
    near(block.Shape.Volume, 920, "the active one followed the bulk change")
    conf.set_column(doc, hole, "off")
    check(not any(value(doc, r, hole) for r in (first, plain, single)), "Unsuppress All")

    # a step taken along by the one before it keeps what its own cell says
    pad = conf.add_columns(doc, [conf.aspect_for(doc, "suppress", doc.getObject("Pad"))])[0]
    conf.set_cell(doc, plain, pad, True)
    conf.set_cell(doc, single, hole, True)
    conf.activate(doc, plain)
    check(timeline_ops.is_suppressed(doc.getObject("Pocket")), "the Pocket went with its Pad")
    check(value(doc, plain, hole) is False, "but its own cell still says on")
    conf.activate(doc, single)
    near(block.Shape.Volume, 1000, "Pad on, Pocket off by its own cell")
    conf.activate(doc, first)
    near(block.Shape.Volume, 920, "both on")

    # sizes and suppression together: the hole does not fit the small one, where it is off
    width = conf.add_columns(doc, [conf.aspect_for(doc, "parameter", name="width")])[0]
    conf.set_cells(doc, [(single, width, "6 mm"), (single, hole, True)])
    check(conf.activate(doc, single) == "", "small without the hole builds")
    near(block.Shape.Volume, 6 * 3 * 5, "6 x 3 x 5")
    check(conf.activate(doc, first) == "", "and back")
    near(block.Shape.Volume, 920, "with the hole")

    # the step is deleted: its column goes
    timeline_ops.delete(doc, ["Pocket"])
    check(hole not in core.resolve(conf.load(doc), first), "the column of a deleted step goes")


def looks():
    doc, block, second = design("Colours")
    part = components.new_component(doc, "Lid", None)
    inner = components.new_body_in(doc, part, label="Inner")
    third, _a, _u = rectangle(inner, "Third", 0, 50, 10, 10)
    pad3 = inner.newObject("PartDesign::Pad", "Pad3")
    pad3.Profile, pad3.Length = third, 5
    inner.Tip = pad3
    doc.recompute()
    conf.create(doc)
    first = rows(doc)[0]["id"]
    mat, look, eye, lid = conf.add_columns(
        doc,
        [
            conf.aspect_for(doc, "material", block),
            conf.aspect_for(doc, "appearance", block),
            conf.aspect_for(doc, "visible", second),
            conf.aspect_for(doc, "visible", part),
        ],
    )
    table = conf.load(doc)
    check(
        [t["name"] for t in table["themes"]] == ["Material Theme", "Appearance Theme"],
        "materials and looks have their theme tables",
    )
    (other,) = conf.add_rows(doc)
    mats, paints = table["themes"]
    mat_row = conf.add_theme_row(doc, mats["id"])
    conf.set_cell(doc, mat_row, mat, "pla")
    look_row = conf.add_theme_row(doc, paints["id"])
    own = appearance.custom((1.0, 0.0, 0.5))
    refused(lambda: conf.set_cell(doc, look_row, look, own["key"]), "no appearance", "unknown look")
    appearance.keep_look(doc, own)
    conf.set_cell(doc, look_row, look, own["key"])
    head = {t["id"]: core.theme_column(table, t["id"])["id"] for t in (mats, paints)}
    conf.set_cells(doc, [(other, head[mats["id"]], mat_row), (other, head[paints["id"]], look_row)])
    conf.set_cells(doc, [(other, eye, False), (other, lid, False)])
    before = material.mass(block)
    steel = material.effective(block)[1]
    conf.activate(doc, other)
    check(material.key_of(block) == "pla", "PLA")
    near(material.mass(block) / before, material.density_of("pla") / steel, "its mass follows")
    check(appearance.effective(block)["key"] == own["key"], "the own colour")
    check(not body_visibility.drawn(second), "Second is hidden")
    check(not body_visibility.drawn(part) and not body_visibility.drawn(inner), "Lid is hidden")
    conf.activate(doc, first)
    near(material.mass(block), before, "steel again")
    check(appearance.get(block)["body"] is None, "no appearance of its own again")
    check(body_visibility.drawn(second), "Second shows")
    check(body_visibility.drawn(part) and body_visibility.drawn(inner), "Lid shows with its body")

    # by hand: only the active configuration, with a theme of its own
    material.assign(block, "abs")
    check(value(doc, first, mat) == "abs", "a material given by hand")
    check(value(doc, other, mat) == "pla", "leaves the other configuration's")
    body_visibility.set_shown(second, False)
    check(value(doc, first, eye) is False and value(doc, other, lid) is False, "an eye by hand")
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, "Colours.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    conf.activate(doc, other)
    block = [b for b in bodies.list_bodies(doc) if b.Label == "Block"][0]
    check(appearance.effective(block)["key"] == own["key"], "the own colour survives a save")


def themes():
    doc, block, _second = design("Themes")
    conf.create(doc)
    first = rows(doc)[0]["id"]
    width, hole = conf.add_columns(
        doc,
        [
            conf.aspect_for(doc, "parameter", name="width"),
            conf.aspect_for(doc, "suppress", doc.getObject("Pocket")),
        ],
    )
    wide, _same = conf.add_rows(doc, 2)
    conf.set_cells(doc, [(wide, width, "30 mm"), (wide, hole, True)])
    theme = conf.make_theme(doc, [width, hole], "Size")
    table = conf.load(doc)
    holder = core.theme(table, theme)
    check([r["name"] for r in holder["rows"]] == ["Theme 1", "Theme 2"], "two themes for three")
    near(block.Shape.Volume, 920, "moving columns changes nothing")
    conf.activate(doc, wide)
    near(block.Shape.Volume, 30 * 15 * 5, "the theme's width and no hole")
    big = holder["rows"][1]["id"]
    conf.set_cell(doc, big, width, "40 mm")
    near(block.Shape.Volume, 40 * 20 * 5, "a cell of the theme in use changes the design")
    head = core.theme_column(table, theme)["id"]
    conf.set_cell(doc, wide, head, holder["rows"][0]["id"])
    near(block.Shape.Volume, 920, "another theme picked for the active configuration")
    refused(
        lambda: conf.delete_theme_row(doc, theme, holder["rows"][0]["id"]), "is used by", "in use"
    )
    conf.delete_theme_row(doc, theme, big)
    conf.move_to_top(doc, width)
    conf.move_to_top(doc, hole)
    check(conf.load(doc)["themes"] == [], "a theme table without columns goes")
    conf.activate(doc, first)
    near(block.Shape.Volume, 920, "all as it was")
    doc.undo()
    doc.undo()
    check(len(conf.load(doc)["themes"]) == 1, "Undo brings the theme table back")


def _volumes(comp):
    return sorted(round(b.Shape.Volume, 6) for b in _bodies(comp))


def _bodies(comp):
    """(An inserted design's own components keep their bodies: recursive.)"""
    return components.bodies_in(comp.Document, comp, recursive=True)


def _boxes(comp):
    """Where its bodies stand in the design: [x min, x max] of each, smallest first."""
    boxes = [bodies.global_shape(b).BoundBox for b in _bodies(comp)]
    return sorted((round(b.XMin, 3), round(b.XMax, 3)) for b in boxes)


def _source(folder):
    """Bracket.FCStd, saved with Bracket active: Bracket (920 and 500 mm3), Wide (width 30, in PLA:
    2170 and 500), Single (no hole, Second off: 1000)."""
    doc, block, second = design()
    conf.create(doc)
    ids = conf.add_columns(
        doc,
        [
            conf.aspect_for(doc, "parameter", name="width"),
            conf.aspect_for(doc, "suppress", doc.getObject("Pocket")),
            conf.aspect_for(doc, "visible", second),
            conf.aspect_for(doc, "material", block),
        ],
    )
    wide, single = conf.add_rows(doc, 2)
    conf.rename_row(doc, wide, "Wide")
    conf.rename_row(doc, single, "Single")
    theme = conf.load(doc)["themes"][0]["id"]
    pla = conf.add_theme_row(doc, theme)
    head = core.theme_column(conf.load(doc), theme)["id"]
    conf.set_cells(
        doc,
        [
            (wide, ids[0], "30 mm"),
            (pla, ids[3], "pla"),
            (wide, head, pla),
            (single, ids[1], True),
            (single, ids[2], False),
        ],
    )
    doc.saveAs(os.path.join(folder, "Bracket.FCStd"))
    return doc, ids, wide, single


def inserted():
    folder = tempfile.mkdtemp()
    source, ids, wide, single = _source(folder)
    doc = App.newDocument("Frame")
    doc.UndoMode = 1
    doc.saveAs(os.path.join(folder, "Frame.FCStd"))
    one = design_insert.insert_linked(doc, source, configuration=wide)
    two = design_insert.insert_linked(doc, source)
    doc.recompute()
    check(one.Label == "Bracket - Wide" and two.Label == "Bracket", "names", (one.Label, two.Label))
    check(_volumes(one) == [500, 2170], "Wide came in", _volumes(one))
    check(_volumes(two) == [500, 920], "and the active one beside it", _volumes(two))
    near(components.bodies_in(source, None)[0].Shape.Volume, 920, "the source is left alone")
    check(conf.load(source)["active"] != wide, "and its active configuration")
    held = [b for b in components.bodies_in(doc, one) if b.Shape.Volume > 1000][0]
    check(material.key_of(held) == "pla", "in PLA", material.key_of(held))
    check(len(App.listDocuments()) == 2, "no copy left open", list(App.listDocuments()))
    check(sorted(os.listdir(folder)) == ["Bracket.FCStd", "Frame.FCStd"], "nor left in the folder")

    doc.clearUndos()
    one.Placement = App.Placement(V(0, 0, 100), App.Rotation())
    doc.recompute()
    design_insert.switch_configuration(one, single)
    check(_volumes(one) == [1000], "Switch Configuration: Single has one body", _volumes(one))
    check(one.Label == "Bracket - Single", "its name follows", one.Label)
    near(one.Placement.Base.z, 100, "it stays in its place")
    check(_volumes(two) == [500, 920], "the other one stays", _volumes(two))
    check(len(doc.UndoNames) == 1, "one undo step", doc.UndoNames)
    doc.undo()
    doc.recompute()
    check(_volumes(one) == [500, 2170], "Undo: Wide again", _volumes(one))
    check(design_insert.configuration_of(one) == (wide, "Wide"), "and it says so")

    # another configuration made active in the source, and a changed one: Get Latest
    conf.activate(source, single)
    conf.rename_row(source, wide, "Broad")
    conf.set_cell(source, wide, ids[0], "40 mm")
    source.save()
    design_insert.refresh(doc)
    doc.recompute()
    check(_volumes(two) == [500, 920], "the source's active one is not taken over", _volumes(two))
    check(design_insert.out_of_date(one), "out of date")
    check(design_insert.get_latest(one), "Get Latest changes it")
    check(_volumes(one) == [500, 40 * 20 * 5 - 80], "40 x 20 x 5 less the hole", _volumes(one))
    check(design_insert.configuration_of(one)[1] == "Broad", "with its new name")
    check(_volumes(two) == [500, 920], "the original is what it was", _volumes(two))
    check(not design_insert.out_of_date(one), "up to date")

    # opened again without the source's help
    doc.save()
    path = doc.FileName
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    doc = App.openDocument(path)
    doc.recompute()
    one = [c for c in components.list_components(doc) if c.Label.startswith("Bracket - ")][0]
    check(_volumes(one) == [500, 3920], "after opening", _volumes(one))

    # Break Link brings the steps of that configuration
    design_insert.break_link(one)
    check(not design_insert.is_linked(one), "no longer linked")
    check(design_insert.configuration_of(one) is None, "nor a configuration")
    check(_volumes(one) == [500, 3920], "the same solids", _volumes(one))
    pads = [o for o in doc.Objects if o.TypeId == "PartDesign::Pad"]
    check(len(pads) == 2, "with their steps", [o.Name for o in pads])

    # the row it shows is deleted in the source
    three = [c for c in components.list_components(doc) if design_insert.is_linked(c)][0]
    source = App.openDocument(os.path.join(folder, "Bracket.FCStd"))
    design_insert.switch_configuration(three, wide)
    conf.delete_rows(source, [wide])
    source.save()
    App.setActiveDocument(doc.Name)
    refused(lambda: design_insert.get_latest(three), "Switch Configuration", "its row is gone")
    check(_volumes(three) == [500, 3920], "it stays as it was", _volumes(three))


def joints_of_a_body_that_comes_and_goes():
    """Switch Configuration to one without a jointed body and back: the joint is there again."""
    from fission180 import joints

    folder = tempfile.mkdtemp()
    source, _ids, wide, single = _source(folder)
    doc = App.newDocument("Frame")
    doc.UndoMode = 1
    path = os.path.join(folder, "Frame.FCStd")
    doc.saveAs(path)
    one = design_insert.insert_linked(doc, source, configuration=wide)
    post = components.new_component(doc, "Post")
    box = components.new_body_in(doc, post, "P").newObject("PartDesign::AdditiveBox", "PB")
    box.Length = box.Width = box.Height = 10
    doc.recompute()
    joints.ground(post)
    small = [b for b in _bodies(one) if b.Shape.Volume < 1000][0]
    joints.create_as_built_joint(doc, "rigid", small, post)

    def shown(comp):
        found = components.present_bodies_in(comp.Document, comp, recursive=True)
        return sorted(round(b.Shape.Volume) for b in found)

    def resting(d):
        return [bool(j.Suppressed) for j in joints.joints(d)]

    design_insert.switch_configuration(one, single)
    check(shown(one) == [1000] and resting(doc) == [True], "the joint rests", resting(doc))
    doc.undo()
    check(shown(one) == [500, 2170] and resting(doc) == [False], "Undo wakes it", resting(doc))
    doc.redo()
    doc.save()
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    one = design_insert.linked_components(doc)[0]
    design_insert.switch_configuration(one, wide)
    joint = (joints.joints(doc) or [None])[0]
    check(shown(one) == [500, 2170] and resting(doc) == [False], "saved, opened and back", resting(doc))
    check(joint is not None and not joints.lost_reference(joint), "it holds the body again")
    design_insert.switch_configuration(one, single)
    design_insert.break_link(one)
    check(resting(doc) == [], "Break Link: nothing left to come back", resting(doc))


def copies_of_a_jointed_part():
    """An arm stands on a plate, rigidly joined to its top; a Mirror and a row of copies of the arm. A configuration
    with a thicker plate lifts the arm, and its copies go along at once (they stayed where they were until something
    else was computed)."""
    from fission180 import component_pattern, edit_marker, joints

    joints.own_solver_off()  # (as in Fission itself: red in a fresh profile, where FreeCAD's own solve is still on)
    doc = App.newDocument("Arms")
    doc.UndoMode = 1
    parameters.add_user(doc, "thick", "mm", "5 mm")
    parts, made = [], []
    for name, size, place in (("Plate", (60, 20, 5), (0, 0, 0)), ("Arm", (4, 4, 10), (10, 5, 5))):
        parts.append(components.new_component(doc, name))
        made.append(components.new_body_in(doc, parts[-1], name + "Body"))
        box = made[-1].newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length, box.Width, box.Height = size
        parts[-1].Placement.Base = V(*place)
        doc.recompute()
    plate, arm = parts
    doc.PlateBox.setExpression("Height", "Parameters.thick")
    doc.recompute()
    joints.ground(plate)
    sides = [joints.Pick(made[1], arm, "Face5"), joints.Pick(made[0], plate, "Face6")]
    joints.create_joint(doc, "rigid", *[x for side in sides for x in (side, joints.snap_candidates(side)[0])])
    doc.recompute()
    lines = {f.Role: f for f in plate.Origin.OriginFeatures}
    component_pattern.build("mirror", {"pattern_type": "components", "objects": [(arm, "")], "plane": (lines["YZ_Plane"], "")})
    row = {"pattern_type": "components", "objects": [(arm, "")], "direction": (lines["X_Axis"], ""), "quantity": 3}
    component_pattern.build("rectangular", dict(row, distance=30.0, distribution="extent"))
    doc.recompute()
    conf.create(doc)
    thick = conf.add_columns(doc, [conf.aspect_for(doc, "parameter", name="thick")])[0]
    first = rows(doc)[0]["id"]
    (heavy,) = conf.add_rows(doc)
    conf.set_cell(doc, heavy, thick, "8 mm")

    def feet():
        found = [b for b in bodies.present_bodies(doc) if b is not made[0]]
        return sorted(round(bodies.global_shape(b).BoundBox.ZMin, 6) + 0.0 for b in found)

    check(feet() == [5.0] * 4, "the arm and its three copies stand on the plate", feet())
    for row, foot in ((heavy, 8.0), (first, 5.0), (heavy, 8.0)):
        conf.activate(doc, row)
        check(feet() == [foot] * 4, "the plate %g thick: they all stand on it" % foot, feet())
        waiting = [o.Name for o in edit_marker._to_compute(doc)]
        check(not waiting, "and nothing is left to compute", waiting)
    doc.undo()
    check(feet() == [5.0] * 4, "Undo: all of them down again", feet())
    doc.redo()
    check(feet() == [8.0] * 4, "Redo: and up", feet())


def material_of_a_component():
    """A Physical Material column for a component: every body in it, but one with its own column."""
    doc = App.newDocument("Box")
    doc.UndoMode = 1
    part = components.new_component(doc, "Case")
    made = []
    for name in ("Lid", "Bottom", "Clip"):
        body = components.new_body_in(doc, part, name)
        box = body.newObject("PartDesign::AdditiveBox", name + "Box")
        box.Length = box.Width = box.Height = 10
        made.append(body)
    doc.recompute()
    for body in made:
        material.assign(body, "steel")
    conf.create(doc)
    whole, clip = conf.add_columns(
        doc, [conf.aspect_for(doc, "material", part), conf.aspect_for(doc, "material", made[2])]
    )
    first = conf.load(doc)["active"]
    printed, soft = conf.add_rows(doc, 2)
    theme = conf.load(doc)["themes"][0]["id"]
    head = core.theme_column(conf.load(doc), theme)["id"]
    pla, petg = conf.add_theme_row(doc, theme), conf.add_theme_row(doc, theme)
    conf.set_cells(doc, [(pla, whole, "pla"), (petg, whole, "pet"), (petg, clip, "pla")])
    conf.set_cells(doc, [(printed, head, pla), (soft, head, petg)])

    def keys():
        return [material.key_of(b) for b in made]

    for row, want in (
        (printed, ["pla", "pla", "steel"]),
        (soft, ["pet", "pet", "pla"]),
        (first, ["steel", "steel", "steel"]),
        (soft, ["pet", "pet", "pla"]),
        (printed, ["pla", "pla", "steel"]),
    ):
        conf.activate(doc, row)
        check(keys() == want, "the case of a row", (keys(), want))
    check(value(doc, printed, whole) == "pla" and value(doc, soft, whole) == "pet", "its cells stay")


def linked_material():
    """A plain linked design (no configurations) in PLA weighs what PLA weighs."""
    folder = tempfile.mkdtemp()
    source, block, _second = design()
    material.assign(block, "pla")
    source.saveAs(os.path.join(folder, "Part.FCStd"))
    doc = App.newDocument("Holder")
    doc.saveAs(os.path.join(folder, "Holder.FCStd"))
    comp = design_insert.insert_linked(doc, source)
    held = [b for b in components.bodies_in(doc, comp) if b.Shape.Volume > 600][0]
    near(material.mass(held), material.mass(block), "a linked body weighs what its source does")


def exported():
    """Every configuration to a file, read back; the design stays as it is, saved or not."""
    from fission180 import configurations_export as ce

    folder = tempfile.mkdtemp()
    doc, ids, wide, single = _source(folder)
    first = rows(doc)[0]["id"]
    conf.set_cell(doc, wide, ids[0], "36 mm")  # (not saved)
    before = conf.load(doc)
    out = os.path.join(folder, "out")
    done = ce.export_configurations(doc, [first, wide, single], out)
    names = sorted(os.listdir(out))
    wanted = ["Bracket-Bracket.step", "Bracket-Single.step", "Bracket-Wide.step"]
    check(names == wanted and not done["failed"], "a file each", (names, done["failed"]))
    got = {n: Part.read(os.path.join(out, n)).Volume for n in names}
    near(got["Bracket-Bracket.step"], 920 + 500, "Bracket: both blocks")
    near(got["Bracket-Wide.step"], 36 * 18 * 5 - 80 + 500, "Wide as it is now, not as saved")
    near(got["Bracket-Single.step"], 1000, "Single: no hole, Second hidden")
    check(conf.load(doc) == before, "the design is as it was")
    near(components.bodies_in(doc, None)[0].Shape.Volume, 920, "and shows what it showed")
    check(len(ce.replaced(doc, [first, wide], out, "STEP")) == 2, "two would be replaced")
    done = ce.export_configurations(doc, [single], out, "STL (Binary)")
    import Mesh

    near(Mesh.Mesh(done["files"][0]).Volume, 1000, "an STL of one of them")
    refused(lambda: ce.export_configurations(doc, [], out), "at least one", "none ticked")
    # one that cannot be built does not stop the others
    height = conf.add_columns(doc, [conf.aspect_for(doc, "model", doc.getObject("Pad"), "Length")])
    conf.set_cell(doc, wide, height[0], "0 mm")
    done = ce.export_configurations(doc, [wide, single], os.path.join(folder, "two"))
    check(len(done["files"]) == 1 and done["failed"][0][0] == "Wide", "Wide says why", done)
    check(len(App.listDocuments()) == 1, "no copy is left open")


def exported_with_a_gap():
    """What the mesher leaves open in one configuration's file is told with the configuration, the body and the place."""
    from fission180 import configurations_export as ce, whole_mesh
    from Fission180Tests.headless import whole_mesh_check

    doc = design("Gaps")[0]
    corner = doc.addObject("PartDesign::Body", "Corner")
    corner.newObject("PartDesign::Feature", "Base").Shape = whole_mesh_check.cut_corner()
    corner.Tip = corner.Group[-1]
    doc.recompute()
    conf.create(doc)
    first, name = rows(doc)[0]["id"], rows(doc)[0]["name"]
    fine = {"level": "Custom", "surface": 0.127, "normal": 30}
    tries, whole_mesh.GAP = whole_mesh.GAP, ()  # (else a finer mesh closes this one)
    try:
        done = ce.export_configurations(doc, [first], tempfile.mkdtemp(), "STL (Binary)", **fine)
        after = ce.export_configurations(doc, [first], tempfile.mkdtemp(), "STEP")
    finally:
        whole_mesh.GAP = tries
    check(done["gaps"] == [(name, "Corner", "near its back")] and len(done["files"]) == 1, "a gap: which configuration, body and place", done)
    told = ce.gaps_said(done["gaps"] * 5)
    check("%s: Corner near its back; " % name in told and "2 more)" in told, "... in the closing message, three of them at most", told)
    check(after["gaps"] == [] and ce.gaps_said([]) == "", "a STEP has no triangles", after)
    App.closeDocument(doc.Name)


def drawn():
    """A drawing of a configuration that is not active. The lengths come from the view's own
    lines: the front view of Bracket is 20 x 5 with the second block (to x = 60)."""
    from fission180 import drawing
    from fission180 import drawing_configuration as dc

    folder = tempfile.mkdtemp()
    doc, ids, wide, single = _source(folder)
    first = rows(doc)[0]["id"]
    page = drawing.create_drawing(
        doc, drawing.design_bodies(doc), contents="Full Assembly", sheet="A3"
    )
    view = drawing.add_base_view(page, drawing.design_bodies(doc), 100, 100, "Top", scale=1.0)
    side = drawing.add_projected(view, "Right", 200, 100)
    doc.recompute()

    def size(what):
        boxes = [e.BoundBox for e in what.getVisibleEdges()]
        return (
            round(max(b.XMax for b in boxes) - min(b.XMin for b in boxes), 4),
            round(max(b.YMax for b in boxes) - min(b.YMin for b in boxes), 4),
        )

    check(size(view) == (60, 10), "as it is: 60 x 10", size(view))
    check(dc.set_configuration(view, single), "Single chosen for the view")
    doc.recompute()
    check(size(view) == (20, 10), "Single has only the first block", size(view))
    check(size(side)[0] in (5, 10), "its projected view follows", size(side))
    near(components.bodies_in(doc, None)[0].Shape.Volume, 920, "the design stays as it is")
    dc.set_configuration(view, wide)
    doc.recompute()
    check(size(view) == (60, 15), "Wide is 15 deep", size(view))

    # it follows a change made while another one is active...
    conf.set_cell(doc, wide, ids[0], "44 mm")
    drawing.refresh(page)
    check(size(view) == (60, 22), "a changed cell of it: 22 deep", size(view))
    other = doc.getObject("Other")
    parameters.set_model(doc, {"object": other.Name, "path": ".Constraints[10]"}, "14 mm")
    doc.recompute()
    drawing.refresh(page)
    check(size(view) == (64, 22), "a change of all of them: to x = 64", size(view))
    # ...and is not disturbed when the active one changes
    conf.activate(doc, single)
    drawing.refresh(page)
    check(size(view) == (64, 22), "another one active: the view stays", size(view))
    conf.activate(doc, wide)
    drawing.refresh(page)
    parameters.set_user(doc, "width", "30 mm")
    doc.recompute()
    drawing.refresh(page)
    check(size(view) == (64, 15), "while it is active it follows the design", size(view))
    conf.activate(doc, first)
    doc.recompute()
    drawing.refresh(page)
    check(size(view) == (64, 15), "and keeps that afterwards", size(view))

    doc.save()
    path, name = doc.FileName, view.Name
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    page, view = drawing.all_pages(doc)[0], doc.getObject(name)
    doc.recompute()
    drawing.refresh(page)
    check(dc.configuration_of(view) == wide and size(view) == (64, 15), "opened again", size(view))
    dc.set_configuration(view, "")
    doc.recompute()
    check(size(view) == (64, 10), "back to the design as it is", size(view))
    check(not [o for o in doc.Objects if dc.is_copy(o)], "the stand-in is gone")
    check(len(App.listDocuments()) == 1, "no copy is left open")


def by_ai():
    """The three AI tools, and configuration on import_file and the drawing tools."""
    import json

    from fission180.ai import headless

    host = headless.HeadlessHost()

    def call(tool, **args):
        answer = headless.call(tool, args, host)
        return answer["text"], bool(answer["is_error"])

    folder = tempfile.mkdtemp()
    doc, block, _second = design("Arm")
    parameters.set_favorite(doc, "width")
    check(json.loads(call("list_configurations")[0]) == {"configured": False}, "AI: none yet")
    text, wrong = call("edit_configurations", action="add", name="Long")
    check(wrong and "no configurations yet" in text, "AI: add before create says why", text)
    doc.clearUndos()
    columns = [
        {"kind": "parameter", "target": "width"},
        {"kind": "size", "target": "Pad", "size": "Distance"},
        {"kind": "suppress", "target": "Pocket"},
        {"kind": "material", "target": block.Name},
    ]
    for args in (
        {"action": "create"},
        {"action": "add_columns", "columns": columns},
        {
            "action": "add",
            "name": "Long",
            "values": {"width": 30, "Pocket": True, "Block: Physical Material": "PLA"},
        },
    ):
        text, wrong = call("edit_configurations", **args)
        check(not wrong, "AI: %s" % args["action"], text)
    check(len(doc.UndoNames) == 3, "AI: one undo step a call", doc.UndoNames)
    data = json.loads(call("list_configurations")[0])
    long = data["configurations"][1]
    check(long["name"] == "Long" and not long["active"], "AI: listed", data)
    check(long["values"]["width"] == "30 mm", "AI: 30 is 30 mm", long)
    check(long["values"]["Block: Physical Material"] == "pla", "AI: PLA for it only", long)
    check(data["configurations"][0]["values"]["Block: Physical Material"] == "steel", "AI: steel")
    near(block.Shape.Volume, 920, "AI: the design did not change")
    text, wrong = call("edit_configurations", action="activate", configuration="Long")
    near(block.Shape.Volume, 30 * 15 * 5, "AI: Long is active")
    text, wrong = call(
        "edit_configurations", action="set", configuration="Long", values={"Extrude 1 Diameter": 0}
    )
    check(wrong and "column" in text, "AI: an unknown column says which there are", text)
    height = [c["name"] for c in data["columns"] if c["kind"] == "size"][0]
    text, wrong = call(
        "edit_configurations", action="set", configuration="Long", values={height: 0}
    )
    check(wrong, "AI: a height of 0 is refused", text)
    near(block.Shape.Volume, 30 * 15 * 5, "AI: and changes nothing")
    for name in ("Distance", "Extrude 1 Distance"):
        text, wrong = call("edit_configurations", action="set", configuration="Long", values={name: 0})
        check(wrong and "column" not in text, "AI: the size by its own name, %s" % name, text)
    text, wrong = call("export_configurations", folder=os.path.join(folder, "out"))
    files = sorted(os.listdir(os.path.join(folder, "out"))) if not wrong else text
    check(files == ["Arm-Arm.step", "Arm-Long.step"], "AI: exported", files)
    text, wrong = call("create_drawing", configuration="Arm")
    view = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawViewPart"]
    check(not wrong and len(view) == 1, "AI: a drawing", text)
    from fission180 import drawing_configuration as dc

    first = rows(doc)[0]["id"]
    check(bool(view) and dc.configuration_of(view[0]) == first, "AI: of the other configuration")
    text, wrong = call("edit_drawing_view", view=view[0].Name, configuration="")
    check(not wrong and dc.configuration_of(view[0]) == "", "AI: back to the active one", text)
    doc.saveAs(os.path.join(folder, "Arm.FCStd"))
    holder = App.newDocument("Holder")
    holder.saveAs(os.path.join(folder, "Holder.FCStd"))
    text, wrong = call("import_file", path=doc.FileName, configuration="Arm")
    comp = design_insert.linked_components(holder)
    check(not wrong and _volumes(comp[0]) == [500, 920], "AI: Arm inserted, Long active", text)
    text, wrong = call(
        "edit_configurations", action="switch", component=comp[0].Name, configuration="Long"
    )
    check(not wrong and _volumes(comp[0]) == [500, 2250], "AI: switched to Long", text)
    columns = [
        {"kind": "insert", "target": comp[0].Name},
        {"kind": "part_number"},
    ]
    for args in (
        {"action": "create"},
        {"action": "add_columns", "columns": columns},
        {"action": "add", "name": "Small", "values": {"Part Number": "H-1", comp[0].Name: "Arm"}},
    ):
        text, wrong = call("edit_configurations", **args)
        check(not wrong, "AI: assembly: %s" % args["action"], text)
    steps = len(holder.UndoNames)
    text, wrong = call("edit_configurations", action="activate", configuration="Small")
    check(not wrong and _volumes(comp[0]) == [500, 920], "AI: Small has Arm in it", text)
    check(len(holder.UndoNames) == steps + 1, "AI: one undo step", holder.UndoNames)
    small = json.loads(call("list_configurations")[0])["configurations"][1]["values"]
    check(sorted(small.values()) == ["Arm", "H-1"], "AI: listed by name", small)
    text, wrong = call("create_drawing")
    text, wrong = call("add_drawing_annotation", kind="configuration_table")
    check(not wrong and "2 rows" in text, "AI: a configuration table on the drawing", text)


def edited_into_another_kind():
    """A step whose edit makes a new object of it (a taper on an extrude with a hole in its
    profile, a FreeCAD fillet made a set) keeps its columns and every configuration's values."""
    from fission180 import extrude, fillet_sets

    doc = App.newDocument("Kinds")
    doc.UndoMode = 1
    body = components.new_body_in(doc, None, label="Plate")
    sketch, _a, _u = rectangle(body, "Outer", 0, 0, 30, 20)
    pts = [V(10, 5, 0), V(20, 5, 0), V(20, 15, 0), V(10, 15, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    doc.recompute()
    pad = extrude.build([(sketch, "")], {"operation": "new_body", "distance": 10})
    doc.recompute()
    edge = [
        "Edge%d" % i
        for i, e in enumerate(pad.Shape.Edges, 1)
        if all(abs(v.X) < 1e-6 and abs(v.Y) < 1e-6 for v in e.Vertexes)
    ]
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base, fillet.Radius = (pad, edge), 2
    body.Tip = fillet
    doc.recompute()
    near(body.Shape.Volume, (600 - 100 - (4 - math.pi)) * 10, "a plate with a hole and a round")
    conf.create(doc)
    conf.add_columns(
        doc,
        [
            conf.aspect_for(doc, "model", pad, "Length"),
            conf.aspect_for(doc, "suppress", fillet),
        ],
    )
    (thin,) = conf.add_rows(doc)
    distance, off = [c["id"] for c in conf.load(doc)["columns"]]
    conf.set_cells(doc, [(thin, distance, "4 mm"), (thin, off, True)])

    doc.openTransaction("Edit Extrude")
    old = pad.Name
    new = extrude.build([(sketch, "")], {"operation": "new_body", "distance": 10, "taper": 2}, feature=pad)
    doc.recompute()
    doc.commitTransaction()
    check(doc.getObject(old) is None and new.Name != old, "the taper made a new extrude")
    values = core.resolve(conf.load(doc), thin)
    check(values.get(distance) == "4 mm", "its Distance column kept its values", values)
    doc.openTransaction("Edit Fillet")
    made, _expr = fillet_sets.replace(
        doc.getObject("Fillet"), lambda b: b.newObject("PartDesign::Fillet", "FilletNew")
    )
    doc.commitTransaction()
    values = core.resolve(conf.load(doc), thin)
    check(values.get(off) is True, "the fillet's column too", (made.Name, values))
    doc.undo()
    doc.undo()
    check(len(conf.load(doc)["columns"]) == 2, "and Undo leaves both columns")


def undo_across_switches():
    """A stranger's test, 2026-12-22: Undo several switches back, one of them with a suppressed
    step. The suppression ended the undo step: the table and the sizes stayed, and the part
    was no configuration of the table any more."""
    doc = App.newDocument("Steps")
    doc.UndoMode = 1
    parameters.add_user(doc, "Long", "mm", "40")
    body = bodies.new_body(doc)
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Width, box.Height = 20, 10
    box.setExpression("Length", "Parameters.Long")
    hole = body.newObject("PartDesign::SubtractiveBox", "Slot")
    hole.Length, hole.Width, hole.Height = 5, 4, 10
    doc.recompute()
    conf.create(doc)
    columns = conf.add_columns(
        doc,
        [conf.aspect_for(doc, "parameter", name="Long"), conf.aspect_for(doc, "suppress", hole)],
    )
    first = rows(doc)[0]["id"]
    longer, plain = conf.add_rows(doc, 2)
    conf.set_cells(doc, [(longer, columns[0], "100"), (plain, columns[1], True)])
    volumes = {first: 7800, longer: 19800, plain: 8000}  # L x 20 x 10, less 5 x 4 x 10
    order = [longer, plain, first, plain, longer]

    def stands(row_id, what):
        doc.recompute()
        check(conf.load(doc)["active"] == row_id, "%s: the active row" % what)
        near(body.Shape.Volume, volumes[row_id], "%s: its part" % what)

    for number, row_id in enumerate(order):
        conf.activate(doc, row_id)
        stands(row_id, "switch %d" % number)
    for number, row_id in reversed(list(enumerate([first] + order[:-1]))):
        doc.undo()
        stands(row_id, "undo %d" % number)
    for number, row_id in enumerate(order):
        doc.redo()
        stands(row_id, "redo %d" % number)
    # the same without a table: a size changed after a suppression, in one undo step
    conf.activate(doc, first)
    with timeline_ops.joined(doc, "Both"):
        timeline_ops.suppress(doc, ["Slot"])
        parameters.set_user(doc, "Long", "50")
    doc.recompute()
    near(body.Shape.Volume, 10000, "both changed")
    doc.undo()
    stands(first, "one Undo takes both back")


def sketch_sizes_and_counts():
    """A stranger's test, 2026-12-22: -5 in the cell of a sketch's width turned the sketch to
    the other side, and it stayed there in every other row: the holes missed the plate."""
    from fission180 import pattern

    doc = App.newDocument("Plate")
    doc.UndoMode = 1
    body = bodies.new_body(doc)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    points = [V(0, 0, 0), V(100, 0, 0), V(100, 40, 0), V(0, 40, 0)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(points[i], points[(i + 1) % 4]))
    for i in range(4):
        sketch.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
        kind = "Vertical" if i % 2 else "Horizontal"
        sketch.addConstraint(Sketcher.Constraint(kind, i))
    sketch.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
    wide = sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 100))
    sketch.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, 40))
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 5
    hole = body.newObject("PartDesign::SubtractiveCylinder", "Hole")
    hole.Radius, hole.Height = 2, 5
    hole.Placement = App.Placement(V(10, 20, 0), App.Rotation())
    doc.recompute()
    axis = [o for o in body.Origin.OriginFeatures if o.Role == "X_Axis"][0]
    options = {"pattern_type": "features", "objects": [(hole, "")], "direction": (axis, "")}
    step = pattern.build("rectangular", dict(options, quantity=3, distance=20, distance_type="spacing"))
    doc.recompute()
    one = math.pi * 4 * 5
    near(body.Shape.Volume, 20000 - 3 * one, "the plate with its three holes")
    conf.create(doc)
    width, count = conf.add_columns(
        doc,
        [
            conf.aspect_for(doc, "model", sketch, ".Constraints[%d]" % wide),
            conf.aspect_for(doc, "model", step, "Occurrences"),
        ],
    )
    first = rows(doc)[0]["id"]
    (other,) = conf.add_rows(doc)
    for text in ("-5", "-5 mm", "2 - 7"):
        refused(lambda: conf.set_cell(doc, other, width, text), "less than 0", "width %s" % text)
    for text, words in (("0", "at least 1"), ("-2", "at least 1"), ("2.5", "whole number")):
        refused(lambda: conf.set_cell(doc, other, count, text), words, "count %s" % text)
    conf.set_cells(doc, [(other, width, "150"), (other, count, "5")])
    conf.activate(doc, other)
    near(body.Shape.Volume, 30000 - 5 * one, "the long plate")
    conf.activate(doc, first)
    near(body.Shape.Volume, 20000 - 3 * one, "and the first again")
    # one copy left out: FreeCAD's own pattern cannot, another step takes its place and its columns
    (off,) = conf.add_columns(doc, [conf.aspect_for(doc, "suppress", step)])
    conf.set_cell(doc, other, off, True)
    kind, now = pattern.read(step)
    new = pattern.build(kind, dict(now, suppressed=[1]), step)
    doc.recompute()
    near(body.Shape.Volume, 20000 - 2 * one, "one copy left out")
    objects = [c.get("object") for _theme, c in conf.core.places(conf.stored(doc))]
    check(new.TypeId != "PartDesign::LinearPattern" and objects.count(new.Name) == 2, "its columns go along", objects)
    conf.activate(doc, other)
    near(body.Shape.Volume, 30000 - one, "the pattern switched off by its column")
    conf.activate(doc, first)
    near(body.Shape.Volume, 20000 - 2 * one, "and on again")


def copies_and_circles():
    from fission180 import instances

    doc = App.newDocument("Copies")
    doc.UndoMode = 1
    arm = components.new_component(doc, "Arm")
    body = components.new_body_in(doc, arm, "Bar")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 10, 5
    doc.recompute()
    instances.make_instance(arm, placement=App.Placement(V(0, 100, 0), App.Rotation()))
    doc.recompute()

    def volume():
        found = [bodies.global_shape(b) for b in bodies.list_bodies(doc)]
        return sum(s.Volume for s in found if not s.isNull())

    conf.create(doc)
    off = conf.add_columns(doc, [conf.aspect_for(doc, "suppress", arm)])[0]
    first = rows(doc)[0]["id"]
    without = conf.add_rows(doc, 1)[0]
    conf.set_cell(doc, without, off, True)
    said = conf.activate(doc, without)
    check(said == "", "a component with a copy suppressed: no step fails", said)
    near(volume(), 0, "both are gone")
    conf.activate(doc, first)
    near(volume(), 4000, "both are back")

    folder = tempfile.mkdtemp()
    doc.saveAs(os.path.join(folder, "Copies.FCStd"))
    top = App.newDocument("Top")
    top.saveAs(os.path.join(folder, "Top.FCStd"))
    design_insert.insert_linked(top, doc, configuration=first)
    top.save()
    above = App.newDocument("Above")
    above.saveAs(os.path.join(folder, "Above.FCStd"))
    design_insert.insert_linked(above, top)
    above.save()
    for other, words in ((doc, "itself"), (top, "is built with"), (above, "is built with")):
        refused(lambda: design_insert.insert_linked(doc, other), words, "%s into Copies" % other.Name)
    check(not design_insert.linked_components(doc), "nothing came in")


def assembly_rows():
    """An assembly whose rows pick the configuration of an inserted part, with the part numbers
    of the part's own table; the assembly drawn, exported and inserted in turn."""
    from fission180 import configurations_export as ce
    from fission180 import instances

    folder = tempfile.mkdtemp()
    source, _ids, wide, _single = _source(folder)
    number, words = conf.add_columns(
        source,
        [
            conf.aspect_for(source, "property", name="part_number"),
            conf.aspect_for(source, "property", name="description"),
        ],
    )
    first = rows(source)[0]["id"]
    conf.set_cells(source, [(first, number, "BR-20"), (wide, number, "BR-30"), (wide, words, "wide")])
    source.save()
    doc = App.newDocument("Frame")
    doc.UndoMode = 1
    doc.saveAs(os.path.join(folder, "Frame.FCStd"))
    comp = design_insert.insert_linked(doc, source, configuration=first)
    check(instances.part_number(comp) == "BR-20", "the part number came along", instances.part_number(comp))
    conf.create(doc)
    column = conf.add_columns(doc, [conf.aspect_for(doc, "insert", comp)])[0]
    small = rows(doc)[0]["id"]
    (large,) = conf.add_rows(doc)
    conf.rename_row(doc, large, "Large")
    refused(lambda: conf.set_cell(doc, large, column, "r99"), "no such configuration", "unknown row")
    conf.set_cell(doc, large, column, wide)
    check(_volumes(comp) == [500, 920], "nothing changes yet", _volumes(comp))
    steps = len(doc.UndoNames)
    conf.activate(doc, large)
    check(_volumes(comp) == [500, 2170], "Large has the wide bracket", _volumes(comp))
    check(len(doc.UndoNames) == steps + 1, "one undo step", doc.UndoNames)
    doc.undo()
    doc.recompute()
    check(_volumes(comp) == [500, 920], "Undo: the small bracket again", _volumes(comp))
    check(conf.load(doc)["active"] == small, "Undo: and its row")
    doc.redo()
    doc.recompute()
    check((instances.part_number(comp), comp.Label2) == ("BR-30", "wide"), "with its number and words")
    design_insert.switch_configuration(comp, first)
    check(value(doc, large, column) == first, "Switch Configuration is the active row's own")
    check(value(doc, small, column) == first, "the other row has what it had")
    conf.set_cell(doc, large, column, wide)
    conf.activate(doc, small)
    doc.save()
    out = os.path.join(folder, "out")
    done = ce.export_configurations(doc, [small, large], out)
    got = [round(Part.read(p).Volume, 3) for p in done["files"]]
    check(got == [1420, 2670] and not done["failed"], "both assemblies exported", (got, done))
    left = [n for n in os.listdir(folder) if n.startswith(".")]
    check(left == [], "no copy is left in the folder", left)
    outer = App.newDocument("Outer")
    outer.saveAs(os.path.join(folder, "Outer.FCStd"))
    comp.Placement = App.Placement(App.Vector(100, 0, 0), App.Rotation())  # (away from the origin)
    doc.recompute()
    doc.save()
    whole = design_insert.insert_linked(outer, doc, configuration=large)
    check(_volumes(whole) == [500, 2170], "the assembly inserted as Large", _volumes(whole))
    rows_in = design_insert.linked_rows(whole)
    check(len(rows_in) == 1, "with a row for the bracket", [r.Label for r in rows_in])
    stand = _boxes(whole)
    there = _boxes(comp)  # (the small one: Large is wider, and starts at the same x)
    check([b[0] for b in stand] == [b[0] for b in there], "standing as there", (stand, there))
    outer.recompute()
    design_insert.refresh(outer)
    outer.recompute()
    check(_boxes(whole) == stand, "and after an update", _boxes(whole))
    design_insert.switch_configuration(whole, small)
    check(_volumes(whole) == [500, 920], "switched to the small one", _volumes(whole))
    check(_boxes(whole) == there, "in the same place", (_boxes(whole), there))
    comp.Placement = App.Placement(App.Vector(300, 0, 0), App.Rotation())
    doc.recompute()
    doc.save()
    path, name = doc.FileName, comp.Name
    design_insert.get_latest(whole)  # (reads the file again: `doc` and `comp` are gone after it)
    moved = [(low + 200, high + 200) for low, high in there]
    check(_boxes(whole) == moved, "Get Latest: moved with it", (_boxes(whole), moved))
    doc = [d for d in App.listDocuments().values() if d.FileName == path][0]
    comp = doc.getObject(name)
    App.setActiveDocument(doc.Name)
    design_insert.break_link(comp)
    check(column not in core.resolve(conf.load(doc), small), "Break Link: the Insert column goes")


def rules():
    """Sheet metal and plastic rules as columns, in theme tables of their own."""
    from fission180 import plastic, sheetmetal, sheetmetal_rules

    doc, block, _second = design("Rules")
    names = [r["name"] for r in sheetmetal_rules.library_rules()][:2]
    sheetmetal.make_sheet_metal_body(block, names[0])
    plastics = [r["name"] for r in plastic.library_rules()][:2]
    plastic.assign_rule(doc, plastics[0])
    doc.recompute()
    conf.create(doc)
    sheet, mould = conf.add_columns(
        doc, [conf.aspect_for(doc, "sheet_rule", block), conf.aspect_for(doc, "plastic_rule")]
    )
    check(
        [t["name"] for t in conf.load(doc)["themes"]]
        == ["Sheet Metal Rule Theme", "Plastic Rule Theme"],
        "their own theme tables",
    )
    (other,) = conf.add_rows(doc)
    conf.set_values(doc, other, {sheet: names[1], mould: plastics[1]})
    refused(lambda: conf.set_values(doc, other, {sheet: "Nothing"}), "no rule", "unknown rule")
    conf.activate(doc, other)
    check(sheetmetal.body_rule_name(block) == names[1], "the other sheet metal rule")
    check(plastic.assigned_rule_name(doc) == plastics[1], "the other plastic rule")
    conf.activate(doc, rows(doc)[0]["id"])
    check(
        (sheetmetal.body_rule_name(block), plastic.assigned_rule_name(doc))
        == (names[0], plastics[0]),
        "and back",
    )


def tabulated():
    """A drawing's configuration table, and one configuration for the whole drawing."""
    from fission180 import drawing, drawing_configtable, drawing_sheets
    from fission180 import drawing_configuration as dc
    from fission180 import drawing_export

    folder = tempfile.mkdtemp()
    doc, ids, wide, _single = _source(folder)
    depth = conf.add_columns(doc, [conf.aspect_for(doc, "parameter", name="depth")])[0]
    page = drawing.create_drawing(doc, drawing.design_bodies(doc), contents="Full Assembly")
    view = drawing.add_base_view(page, drawing.design_bodies(doc), 100, 100, "Top", scale=1.0)
    table = drawing_configtable.add(page, [depth, ids[0], ids[1]], (20.0, 280.0))
    doc.recompute()
    cells = drawing_export.table_cells(table)
    check(
        cells
        == [
            ["CONFIGURATION", "DEPTH", "WIDTH", "EXTRUDE 2: SUPPRESS"],
            ["Bracket", "10 mm", "20 mm", "Unsuppressed"],
            ["Wide", "15 mm", "30 mm", "Unsuppressed"],
            ["Single", "10 mm", "20 mm", "Suppressed"],
        ],
        "a formula shows its value in each row",
        cells,
    )
    conf.set_cell(doc, wide, ids[0], "50 mm")
    drawing.refresh(page)
    check(drawing_export.table_cells(table)[2][1:3] == ["25 mm", "50 mm"], "it follows the design")
    drawing_configtable.set_columns(table, [ids[0]])
    check(drawing_export.table_cells(table)[0] == ["CONFIGURATION", "WIDTH"], "other columns")
    dxf = os.path.join(folder, "t.dxf")
    drawing.export_dxf(page, dxf)
    check("CONFIGURATION" in open(dxf).read(), "in the DXF")

    second = drawing_sheets.add_sheet(page)
    more = drawing.add_base_view(second, drawing.design_bodies(doc), 100, 100, "Top", scale=1.0)
    doc.recompute()
    check(dc.set_for_drawing(page, wide) == 2, "both sheets' views")
    check(dc.configuration_of(view) == dc.configuration_of(more) == wide, "show Wide")
    check(dc.set_for_drawing(page, "") == 2 and dc.configuration_of(more) == "", "and back")


def a_surface_is_not_empty():
    """2026-12-30: a surface has no volume. With an open wall and a flat patch in the design every configuration "has a
    step that fails ... its solid would be empty", and Change Parameters refused a wall that goes down as breaking its
    own step. A solid that is cut away whole is refused as ever."""
    from fission180 import surface

    doc, _block, second = design("Surfaces")
    paper = doc.addObject("Sketcher::SketchObject", "Paper")
    corners = [V(0, 0, 0), V(20, 0, 0), V(20, 20, 0), V(0, 20, 0)]
    paper.addGeometry([Part.LineSegment(a, b) for a, b in zip(corners, corners[1:])])
    doc.recompute()
    wall = surface.build("extrude", {"refs": [(paper, "Edge%d" % n) for n in (1, 2, 3)]}, {"distance": 10})
    doc.recompute()
    ring = [(wall, "Edge%d" % (n + 1)) for n, e in enumerate(second.Shape.Edges) if e.BoundBox.ZMin > 5 - 1e-6]
    lid = surface.build("patch", {"refs": [(second.Tip, sub) for _step, sub in ring]}, {})
    doc.recompute()
    check(wall.Shape.Volume < 0 and abs(lid.Shape.Volume) < 1e-6 and lid.Shape.Faces, "an open wall and a flat patch")
    conf.create(doc)
    (height,) = conf.add_columns(doc, [conf.aspect_for(doc, "model", wall, "Distance")])
    (low,) = conf.add_rows(doc)
    conf.set_cell(doc, low, height, "4 mm")
    said = conf.activate(doc, low)
    check(said == "" and wall.Distance.Value == 4, "no step of the row fails", said)
    for size in (-10, 10):
        said = parameters.change_checked(doc, wall, "Distance", lambda: setattr(wall, "Distance", size), "Distance")
        check(said == "" and wall.Distance.Value == size, "the wall %g mm high" % size, said)

    gone = components.new_body_in(doc, None, label="Gone")
    base, _a, _u = rectangle(gone, "Whole", 0, 50, 10, 10)
    pad = gone.newObject("PartDesign::Pad", "Pad3")
    pad.Profile, pad.Length = base, 5
    gone.Tip = pad
    knife, across, _u = rectangle(gone, "Knife", -1, 49, 5, 12)
    cut = gone.newObject("PartDesign::Pocket", "Pocket3")
    cut.Profile, cut.Type, cut.Midplane = knife, 1, True
    gone.Tip = cut
    doc.recompute()
    volume = gone.Shape.Volume
    check(0 < volume < 500, "a cut that leaves a piece", volume)
    number = int(across[len(".Constraints[") : -1])
    wide = App.Units.Quantity("40 mm")
    said = parameters.change_checked(doc, knife, across, lambda: knife.setDatum(number, wide), "Width = 40 mm")
    check(said and gone.Shape.Volume == volume, "a cut that takes all of it is refused", (said, gone.Shape.Volume))
    kept = parameters._EmptyLater()
    kept.keep(cut, Part.makeBox(1, 1, 1))
    check(kept.new_empty(cut, Part.makePlane(1, 1)), "only a face left of a solid step: told")
    kept.keep(wall, Part.makePlane(2, 2))
    check(not kept.new_empty(wall, Part.makePlane(1, 1)), "another face where there was one: not told")


def main():
    for part in (table_and_sizes, what_fails_is_told_once, a_surface_is_not_empty, each_step_is_looked_at_once, one_object_configured, suppression, looks, themes, inserted, joints_of_a_body_that_comes_and_goes, copies_of_a_jointed_part, linked_material, material_of_a_component, exported, exported_with_a_gap, drawn, by_ai, edited_into_another_kind, assembly_rows, rules, tabulated, undo_across_switches, sketch_sizes_and_counts, copies_and_circles):
        try:
            part()
        except Exception as exc:
            import traceback

            check(False, part.__name__, "%s\n%s" % (exc, traceback.format_exc()))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("configurations check done %d" % _count[0], flush=True)
