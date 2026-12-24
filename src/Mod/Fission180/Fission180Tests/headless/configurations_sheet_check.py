# SPDX-License-Identifier: LGPL-2.1-or-later
"""The configuration table to and from a spreadsheet (fission180/configurations_sheet.py, track D2) in
real FreeCAD, no window; run by Fission180Tests/unit/test_configurations_freecad.py. The design is
that of configurations_check.py: a block width x depth x 5 with a 4 x 4 hole, depth = width / 2, and
a second block 10 x 10 x 5; volumes by hand. Prints "configurations sheet BAD <what>" for every failed
check and "configurations sheet done <n>" at the end.
"""

import os
import tempfile

import FreeCAD as App

from Fission180Tests.headless import work_clock
from Fission180Tests.headless import configurations_check as cc
from fission180 import bodies, body_visibility, material, parameters, sheet_files
from fission180 import configurations as conf
from fission180 import configurations_core as core
from fission180 import configurations_sheet as cs

_count = [0]
FOLDER = tempfile.mkdtemp(prefix="fission180-sheet-")


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("configurations sheet BAD %s %s" % (what, detail), flush=True)
    return ok


def near(got, wanted, what):
    check(abs(got - wanted) < 1e-6 * max(1.0, abs(wanted)), what, "%r, not %r" % (got, wanted))


def refused(fn, words, what):
    try:
        fn()
    except ValueError as exc:
        check(words in str(exc), what, "said: %s" % exc)
        return
    check(False, what, "not refused")


def full():
    """The block with a column of every kind a design without inserted parts has, three rows."""
    doc, block, second = cc.design()
    parameters.add_user(doc, "Tag", "text", "'Rev A'")
    conf.create(doc)
    aspects = [
        conf.aspect_for(doc, "parameter", name="width"),
        conf.aspect_for(doc, "parameter", name="depth"),
        conf.aspect_for(doc, "model", doc.getObject("Pad"), "Length"),
        conf.aspect_for(doc, "suppress", doc.getObject("Pocket")),
        conf.aspect_for(doc, "visible", second),
        conf.aspect_for(doc, "material", block),
        conf.aspect_for(doc, "appearance", block),
        conf.aspect_for(doc, "property", name="part_number"),
        conf.aspect_for(doc, "parameter", name="Tag"),
    ]
    ids = conf.add_columns(doc, aspects)
    names = ("width", "depth", "height", "cut", "eye", "stuff", "look", "number", "tag")
    ids = dict(zip(names, ids))
    wide, plain = conf.add_rows(doc, 2)
    conf.rename_row(doc, wide, "Wide")
    conf.rename_row(doc, plain, "Plain")
    conf.set_values(doc, wide, {ids["width"]: "30", ids["number"]: "007", ids["height"]: "1 in"})
    conf.set_values(doc, plain, {ids["cut"]: True, ids["eye"]: False})
    doc.clearUndos()
    return doc, block, second, ids


def grid(doc):
    return [list(line) for line in cs.lines_of(doc)[0]]


def sheet_of(lines, name="t.xlsx"):
    path = os.path.join(FOLDER, name)
    sheet_files.write_file(path, lines)
    return cs.read_file(path)


def at(lines, row, heading):
    """(line, column) of a cell by its line's name and its heading's beginning."""
    (r,) = [i for i, line in enumerate(lines) if line[0] == row]
    (c,) = [i for i, h in enumerate(lines[0]) if h == heading or h.startswith(heading + " (")]
    return r, c


def put(lines, row, heading, value):
    r, c = at(lines, row, heading)
    lines[r][c] = value


def value(doc, name, column):
    table = conf.load(doc)
    return core.resolve(table, core.row_named(table, name)["id"])[column]


def written():
    doc, _block, _second, ids = full()
    lines = grid(doc)
    check(lines[0][0] == "Configuration" and lines[0][-1] == "ID", "the headings", lines[0])
    r, c = at(lines, "Bracket", "width")
    check(lines[0][c] == "width (mm)" and lines[r][c] == 20, "a size is a number", lines[r][c])
    r, c = at(lines, "Bracket", "depth")
    check(lines[r][c] == "width / 2", "a formula is a text", lines[r][c])
    r, c = at(lines, "Wide", "Tag")
    check(lines[r][c] == "Rev A", "a text without its quotes", lines[r][c])
    check("1 in" in lines[2], "a size in another unit stays as typed", lines[2])
    check("007" in lines[2], "a part number is a text")
    check("Suppressed" in lines[3] and "Hidden" in lines[3], "switches in words", lines[3])
    for name in ("same.xlsx", "same.csv"):
        path = os.path.join(FOLDER, name)
        done = cs.export_table(doc, path)
        check(done == {"path": path, "configurations": 3, "columns": 9}, "exported", done)
        plan = cs.plan(doc, cs.read_file(path))
        check(not plan.anything() and not plan.unread and not plan.missing, "%s: nothing changed" % name,
              [vars(plan)])  # fmt: skip
        refused(lambda: cs.apply(doc, plan), "nothing to change", "%s: said" % name)
    check(not doc.UndoNames, "looking at a file is no undo step", doc.UndoNames)
    done = cs.export_table(doc, os.path.join(FOLDER, "no ending"))
    check(done["path"].endswith("no ending.xlsx") and os.path.isfile(done["path"]), "an ending is added")
    refused(lambda: cs.export_table(doc, FOLDER + "/none/x.csv"), "could not be written", "no such folder")
    App.closeDocument(doc.Name)


def changed():
    """Every kind of cell changed in the file: what the plan says, what the design is after it."""
    doc, block, second, ids = full()
    alu = next(m for m in material.available() if m["label"].lower().startswith("alumin"))
    for kind in ("xlsx", "csv"):
        lines = grid(doc)
        put(lines, "Bracket", "width", 40)
        put(lines, "Bracket", "depth", "width / 4")
        put(lines, "Wide", "width", "2 in")
        put(lines, "Plain", "Second: Visibility", "shown")
        r, c = [(r, c) for r, line in enumerate(lines) for c, x in enumerate(line) if x == "Suppressed"][0]
        lines[r][c] = "no"
        put(lines, "Wide", "Block: Physical Material", alu["label"].upper())
        put(lines, "Wide", "Part Number", "-1-2")
        put(lines, "Plain", "Tag", "it's B")
        r, _c = at(lines, "Plain", "width")
        lines[r][0] = "Simple"  # (known by its ID)
        new = list(lines[1])
        new[0], new[1], new[-1] = "Huge", 100, None
        lines += [[], new]
        plan = cs.plan(doc, sheet_of(lines, "changed." + kind))
        check(not plan.unread, "%s: all read" % kind, plan.unread)
        check(len(plan.changes) == 8, "%s: 8 cells" % kind, plan.changes)
        check([(x["old"], x["new"]) for x in plan.renamed] == [("Plain", "Simple")], "renamed", plan.renamed)
        check([(x["name"], x["line"]) for x in plan.new] == [("Huge", 6)], "one new", plan.new)
        near(block.Shape.Volume, 920, "%s: the plan touches nothing" % kind)
        cs.apply(doc, plan)
        check(doc.UndoNames == ["Import Configuration Table"], "one undo step", doc.UndoNames)
        near(block.Shape.Volume, 40 * 10 * 5 - 80, "%s: the design follows" % kind)
        check(value(doc, "Wide", ids["width"]) == "2 in", "2 in", value(doc, "Wide", ids["width"]))
        check(value(doc, "Wide", ids["number"]) == "-1-2", "part number")
        check(value(doc, "Wide", ids["stuff"]) == alu["key"], "material by its name")
        check(value(doc, "Bracket", ids["stuff"]) != alu["key"], "the others keep theirs")
        check(value(doc, "Simple", ids["cut"]) is False and value(doc, "Simple", ids["eye"]) is True, "switches")
        check(value(doc, "Simple", ids["tag"]) == "'it\\'s B'", "a text", value(doc, "Simple", ids["tag"]))
        conf.activate(doc, core.row_named(conf.load(doc), "Huge")["id"])
        near(block.Shape.Volume, 100 * 25 * 5 - 80, "%s: Huge" % kind)
        conf.activate(doc, core.row_named(conf.load(doc), "Wide")["id"])
        near(block.Shape.Volume, 50.8 * 25.4 * 25.4 - 16 * 25.4, "%s: Wide" % kind)
        doc.undo(), doc.undo(), doc.undo()
        near(block.Shape.Volume, 920, "%s: undone" % kind)
        check(core.names(conf.load(doc)) == ["Bracket", "Wide", "Plain"], "undone: the names")
        doc.redo()
        near(block.Shape.Volume, 40 * 10 * 5 - 80, "%s: redone" % kind)
        check(core.names(conf.load(doc)) == ["Bracket", "Wide", "Simple", "Huge"], "redone: the names")
        if kind == "csv":
            path = os.path.join(FOLDER, "saved.FCStd")
            doc.saveAs(path)
            App.closeDocument(doc.Name)
            doc = App.openDocument(path)
            check(value(doc, "Huge", ids["width"]) == "100 mm", "opened again", value(doc, "Huge", ids["width"]))
            conf.activate(doc, core.row_named(conf.load(doc), "Huge")["id"])
            (block,) = [b for b in bodies.list_bodies(doc) if b.Label == "Block"]
            near(block.Shape.Volume, 100 * 25 * 5 - 80, "opened again: Huge")
        else:
            doc.undo()
            doc.clearUndos()
    App.closeDocument(doc.Name)


def not_readable():
    """What cannot be read is said with its line, its column and the reason; the rest is read."""
    doc, block, _second, ids = full()
    lines = grid(doc)
    put(lines, "Bracket", "width", "wdth * 2")
    put(lines, "Bracket", "depth", 8)
    put(lines, "Wide", "width", "1,000")
    put(lines, "Wide", "Block: Physical Material", "Unobtainium")
    put(lines, "Wide", "Second: Visibility", "perhaps")
    put(lines, "Plain", "Block: Appearance", "No Such Colour")
    put(lines, "Plain", "width", -5)
    lines[0].insert(3, "colour of the box")
    for line in lines[1:]:
        line.insert(3, "blue")
    bad = list(lines[1])
    bad[0], bad[1], bad[-1] = "New", "12 apples", None
    lines += [bad, [None, 5], list(lines[2][:2])]
    plan = cs.plan(doc, sheet_of(lines))
    said = {(u["line"], u["column"]): u["why"] for u in plan.unread}
    wanted = {
        (1, "colour of the box"): "no such column",
        (2, "width"): "wdth",
        (3, "width"): "1000",
        (3, "Block: Physical Material"): "no 'Unobtainium'",
        (3, "Second: Visibility"): "neither Shown nor Hidden",
        (4, "Block: Appearance"): "No Such Colour",
        (5, "width"): "",
        (5, "Configuration"): "not added",
        (6, "Configuration"): "no name",
        (7, "Configuration"): "twice (line 3",
    }
    for place, words in wanted.items():
        check(place in said and words in said[place], "said at %s, %s" % place, said.get(place))
    extra = {p: w for p, w in said.items() if p not in wanted}
    check(set(extra) <= {(4, "width")}, "nothing else", extra)
    check(all(u["configuration"] or u["line"] in (1, 6) for u in plan.unread), "the configuration is named")
    cs.apply(doc, plan)
    near(block.Shape.Volume, 20 * 8 * 5 - 80, "the readable part is there")
    check(value(doc, "Bracket", ids["width"]) == "20 mm", "what was not readable stays")
    check(core.names(conf.load(doc)) == ["Bracket", "Wide", "Plain"], "no half read configuration")
    App.closeDocument(doc.Name)
    for text, words in (("a,b\n1,2\n", "no column with the heading"), ("", "empty"), ("\n\n", "empty")):
        path = os.path.join(FOLDER, "x.csv")
        with open(path, "w") as handle:
            handle.write(text)
        refused(lambda: cs.read_file(path), words, "a file: %r" % text)


def broken_row():
    """A value that breaks the configuration the design shows: nothing is imported, and it says why.
    In another configuration it goes in (Activate and Check All say it)."""
    doc, block, _second, ids = full()
    lines = grid(doc)
    put(lines, "Bracket", "d3" if any(str(h).startswith("d3 ") for h in lines[0]) else lines[0][3], 0)
    put(lines, "Wide", "width", 33)
    plan = cs.plan(doc, sheet_of(lines))
    refused(lambda: cs.apply(doc, plan), "Nothing was imported", "a height of 0")
    near(block.Shape.Volume, 920, "a height of 0: as before")
    check(value(doc, "Wide", ids["width"]) == "30 mm", "a height of 0: the others too")
    check(not doc.UndoNames, "a height of 0: no undo step", doc.UndoNames)
    App.closeDocument(doc.Name)


def lines_gone():
    """Lines that are not in the file: they stay, or go when that is asked for; the first never goes."""
    doc, block, _second, ids = full()
    conf.activate(doc, core.row_named(conf.load(doc), "Wide")["id"])
    near(block.Shape.Volume, 30 * 15 * 25.4 - 16 * 25.4, "Wide")
    doc.clearUndos()
    lines = grid(doc)
    plan = cs.plan(doc, sheet_of([lines[0], lines[3]]))
    check([(m["name"], m["original"]) for m in plan.missing] == [("Bracket", True), ("Wide", False)],
          "missing", plan.missing)  # fmt: skip
    check(not plan.anything() and plan.anything(True), "only with the tick is there something to do")
    cs.apply(doc, plan, delete_missing=True)
    check(core.names(conf.load(doc)) == ["Bracket", "Plain"], "Wide is deleted")
    near(block.Shape.Volume, 920, "the active one was deleted: the original is active")
    doc.undo()
    check(core.names(conf.load(doc)) == ["Bracket", "Wide", "Plain"], "undone")
    near(block.Shape.Volume, 30 * 15 * 25.4 - 16 * 25.4, "undone: Wide again")
    App.closeDocument(doc.Name)


def names_swapped_and_copied():
    doc, _block, _second, ids = full()
    lines = grid(doc)
    copy = list(lines[2])  # (a line copied in the spreadsheet has the ID of the other)
    copy[0], copy[1] = "Wider", 60
    lines.append(copy)
    plan = cs.plan(doc, sheet_of(lines))
    check(not plan.renamed and [n["name"] for n in plan.new] == ["Wider"], "a copied line is new", vars(plan))
    lines = grid(doc)
    lines[2][0], lines[3][0] = "Eins", "Zwei"
    lines.append([None] * len(lines[0]))
    plan = cs.plan(doc, sheet_of(lines))
    cs.apply(doc, plan)
    check(core.names(conf.load(doc)) == ["Bracket", "Eins", "Zwei"], "two renamed")
    check(value(doc, "Eins", ids["number"]) == "007", "with their values")
    App.closeDocument(doc.Name)


def themes():
    """A theme's values stand in every line; changed in all of them the theme itself changes, changed
    in one that one gets a theme of its own."""
    doc, block, _second, ids = full()
    conf.set_values(doc, core.row_named(conf.load(doc), "Wide")["id"], {ids["width"]: "20 mm"})
    theme = conf.make_theme(doc, [ids["width"], ids["depth"]], "Size")
    held = lambda: core.theme(conf.load(doc), theme)["rows"]
    check(len(held()) == 1, "all share a theme", held())
    lines = grid(doc)
    for name in ("Bracket", "Wide", "Plain"):
        put(lines, name, "width", 24)
    cs.apply(doc, cs.plan(doc, sheet_of(lines)))
    check(len(held()) == 1, "changed in all: still one theme", held())
    near(block.Shape.Volume, 24 * 12 * 5 - 80, "changed in all: the design")
    lines = grid(doc)
    put(lines, "Wide", "width", 50)
    new = list(lines[2])
    new[0], new[-1] = "Wide too", None
    lines.append(new)
    cs.apply(doc, cs.plan(doc, sheet_of(lines)))
    check(len(held()) == 2, "changed in one, a new one like it: two themes", held())
    near(block.Shape.Volume, 24 * 12 * 5 - 80, "changed in one: not the design")
    check(value(doc, "Wide too", ids["width"]) == "50 mm", "the new one shares it")
    App.closeDocument(doc.Name)


def units():
    """Inches: the heading says in, 1 is an inch; a heading changed to mm is believed."""
    doc, block, _second, ids = full()
    from fission180 import design_units

    design_units.set_units(doc, 3)
    lines = grid(doc)
    heading = [h for h in lines[0] if h.endswith("(in)")]
    check(len(heading) == 1 and "width (mm)" in lines[0], "the height's heading says inches", lines[0])
    c = lines[0].index(heading[0])
    check([line[c] for line in lines[1:]] == ["5 mm", 1, "5 mm"], "as typed, 1 in is 1", lines)
    plan = cs.plan(doc, sheet_of(lines))
    check(not plan.anything() and not plan.unread, "nothing changed in inches", vars(plan))
    lines[1][c] = 1
    cs.apply(doc, cs.plan(doc, sheet_of(lines)))
    near(block.Shape.Volume, 20 * 10 * 25.4 - 16 * 25.4, "1 is an inch")
    design_units.set_units(doc, 0)
    lines = grid(doc)
    c = lines[0].index("width (mm)")
    lines[0][c] = "width (cm)"
    lines[1][c], lines[2][c], lines[3][c] = 3, "width_ + 5", "10 mm + 5"
    plan = cs.plan(doc, sheet_of(lines))
    check([(x["configuration"], x["new"]) for x in plan.changes] == [("Bracket", "3 cm")], "3 cm", plan.changes)
    whys = [u["why"] for u in plan.unread]
    check(len(whys) == 2 and "the unit after each number" in whys[1], "5 what?", whys)
    lines[0][c] = "width (kg)"
    plan = cs.plan(doc, sheet_of(lines))
    check(len(plan.unread) == 1 and "'kg' is no unit" in plan.unread[0]["why"], "kg", plan.unread)
    App.closeDocument(doc.Name)


def big():
    """100 configurations, a column of numbers and one of formulas: read and written in no time."""
    doc, _block, _second, ids = full()
    lines = grid(doc)
    for i in range(300):
        new = list(lines[2])
        new[0], new[1], new[-1] = "Row %d" % i, 21 + i, None
        lines.append(new)
    start = work_clock.start()
    plan = cs.plan(doc, sheet_of(lines))
    read = work_clock.since(start)
    cs.apply(doc, plan)
    took = work_clock.since(start)
    check(len(conf.load(doc)["rows"]) == 303, "300 new ones")
    print("configurations sheet 300 lines: read %.2f s, in the table %.2f s" % (read, took), flush=True)
    check(took < 30, "300 lines are quick", took)
    App.closeDocument(doc.Name)


def main():
    import traceback

    for part in (written, changed, not_readable, broken_row, lines_gone, names_swapped_and_copied, themes,
                 units, big):  # fmt: skip
        try:
            part()
        except Exception:
            check(False, part.__name__, traceback.format_exc())
    print("configurations sheet done %d" % _count[0], flush=True)
