# SPDX-License-Identifier: LGPL-2.1-or-later
"""Configurations made in one go (fission180/configurations_series.py, track D2) in real FreeCAD, no
window; run by Fission180Tests/unit/test_configurations_freecad.py. The design of
configurations_check.py; volumes by hand. Prints "configurations series BAD <what>" for every failed
check and "configurations series done <n>" at the end."""

import traceback

import FreeCAD as App

from Fission180Tests.headless import work_clock
from Fission180Tests.headless import configurations_check as cc
from fission180 import configurations as conf
from fission180 import configurations_core as core
from fission180 import configurations_series as series
from fission180 import material, parameters

_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("configurations series BAD %s %s" % (what, detail), flush=True)
    return ok


def refused(fn, words, what):
    try:
        got = fn()
    except ValueError as exc:
        check(words in str(exc), what, "said: %s" % exc)
        return
    check(False, what, "not refused: %r" % (got,))


def configured(*more):
    doc, block, second = cc.design("Arm")
    conf.create(doc)
    conf.add_columns(
        doc,
        [
            conf.aspect_for(doc, "parameter", name="width"),
            conf.aspect_for(doc, "parameter", name="depth"),
            conf.aspect_for(doc, "model", doc.getObject("Pad"), "Length"),
            conf.aspect_for(doc, "suppress", doc.getObject("Pocket")),
            conf.aspect_for(doc, "material", block),
        ]
        + [conf.aspect_for(doc, "property", name=n) for n in more],
    )
    doc.clearUndos()
    return doc, block, {c.word: c for c in series.fields(doc)}


def names(doc):
    return core.names(conf.load(doc))


def row(doc, name):
    return core.row_named(conf.load(doc), name)["id"]


def a_range():
    """The task's own example: 50 to 200 in steps of 25 is 7 lengths."""
    doc, block, by = configured()
    width = by["width"]
    values, note = series.ranged(width, "50", "200", "25")
    check(values == ["%d mm" % n for n in (50, 75, 100, 125, 150, 175, 200)] and not note, "50 to 200", values)
    made = series.plan(doc, [(width, values)], "Arm {width}")
    check(len(made.rows) == 7 and made.words() == "7 new configurations.", "7 of them", made.words())
    check(names(doc) == ["Arm"] and not doc.UndoNames, "a plan changes nothing", names(doc))
    series.make(doc, made)
    check(names(doc) == ["Arm"] + ["Arm %d" % n for n in range(50, 201, 25)], "the names", names(doc))
    check(doc.UndoNames == ["Add Configuration Series"], "one undo step", doc.UndoNames)
    check(abs(block.Shape.Volume - 920) < 1e-6, "the design stays", block.Shape.Volume)
    for n in (50, 200, 125):
        conf.activate(doc, row(doc, "Arm %d" % n))
        check(abs(block.Shape.Volume - (n * n / 2 * 5 - 80)) < 1e-3, "Arm %d" % n, block.Shape.Volume)
    for _i in range(4):
        doc.undo()
    check(names(doc) == ["Arm"] and abs(block.Shape.Volume - 920) < 1e-6, "undone", names(doc))
    doc.redo()
    check(len(names(doc)) == 8, "redone")
    App.closeDocument(doc.Name)


def ranges():
    doc, _block, by = configured()
    width, height = by["width"], next(c for c in by.values() if c.kind == "model")
    values, note = series.ranged(width, "50", "210", "25")
    check(values[-1] == "200 mm" and "do not meet 210 mm" in note, "210 is not met", (values, note))
    values, note = series.ranged(width, "0.1", "0.7", "0.1")
    check(values == ["0.%d mm" % n for n in range(1, 8)] and not note, "tenths, all seven", (values, note))
    check(series.ranged(width, "30", "10", "10")[0] == ["30 mm", "20 mm", "10 mm"], "downwards")
    check(series.ranged(width, "30", "10", "-10")[0] == ["30 mm", "20 mm", "10 mm"], "downwards, step typed so")
    check(series.ranged(width, "5", "5", "1")[0] == ["5 mm"], "from 5 to 5 is one")
    got = series.ranged(width, "1 in", "2 in", "1/4 in")[0]
    check(got == ["1 in", "1.25 in", "1.5 in", "1.75 in", "2 in"], "inches in a mm design", got)
    got = series.ranged(width, "depth", "3 cm", "1 cm")[0]
    check(got == ["10 mm", "20 mm", "30 mm"], "a parameter as the start", got)
    check(series.ranged(width, "2,5", "5", "2,5")[0] == ["2.5 mm", "5 mm"], "a decimal comma")
    refused(lambda: series.ranged(width, "1", "5", "0"), "cannot be 0", "a step of 0")
    refused(lambda: series.ranged(width, "", "5", "1"), "Type the first value", "no start")
    refused(lambda: series.ranged(width, "1", "5000", "1"), "5000 values", "too many")
    refused(lambda: series.ranged(width, "1", "1e300", "1e-300"), "", "far too many")
    refused(lambda: series.ranged(width, "1", "5 deg", "1"), "last value", "degrees for a length")
    refused(lambda: series.ranged(by["material"], "1", "5", "1"), "no size", "a range of materials")
    check(series.ranged(height, "5", "6", "0.5")[0] == ["5 mm", "5.5 mm", "6 mm"], "a step's size")
    check(series.split_list("2,5; 3, 4\n 5 ;") == ["2,5", "3", "4", "5"], "a list", series.split_list("2,5; 3, 4\n 5 ;"))
    check(series.listed(width, ["25.4", "1 in", "2 * 3", "25.4 mm"]) == ["25.4 mm", "2 * 3"], "twice counts once",
          series.listed(width, ["25.4", "1 in", "2 * 3", "25.4 mm"]))  # fmt: skip
    refused(lambda: series.listed(width, ["1", "ten"]), "'ten'", "no size in a list")
    refused(lambda: series.listed(width, []), "at least one", "an empty list")
    App.closeDocument(doc.Name)


def combinations():
    """3 lengths x 2 materials, one of the six is the design as it is; masses by hand."""
    doc, block, by = configured("part_number")
    width, stuff = by["width"], by["material"]
    first = next(w for v, w in stuff.choices() if v == core.resolve(conf.load(doc), conf.load(doc)["active"])[stuff.id])
    other = next(m for m in material.available() if m["label"] != first and m["label"].startswith("Alum"))
    widths = series.listed(width, ["20", "40", "60"])
    stuffs = series.listed(stuff, [first, other["label"].lower()])
    made = series.plan(doc, [(width, widths), (stuff, stuffs)], "Arm {width} {Material}")
    check([r["name"] for r in made.rows][:2] == ["Arm 20 %s" % other["label"], "Arm 40 %s" % first], "their order",
          [r["name"] for r in made.rows])  # fmt: skip
    check(len(made.rows) == 5 and made.already == ["Arm"], "the sixth is there", (len(made.rows), made.already))
    check("1 is there already" in made.words(), "said", made.words())
    series.make(doc, made)
    held = [t for t in conf.load(doc)["themes"] if t["kind"] == "material"][0]
    check(len(held["rows"]) == 2, "two materials, two themes", len(held["rows"]))
    for name, volume in (("Arm 60 %s" % other["label"], 60 * 30 * 5 - 80), ("Arm 40 %s" % first, 40 * 20 * 5 - 80)):
        conf.activate(doc, row(doc, name))
        check(abs(block.Shape.Volume - volume) < 1e-3, name, block.Shape.Volume)
        label = material.entry(material.key_of(block) or material.default_key())["label"]
        check(name.endswith(label), "%s: its material" % name, label)
    made = series.plan(doc, [(width, widths), (stuff, stuffs)], "Arm {width} {Material}")
    check(not made.rows and len(made.already) == 6, "all there now", made.words())
    refused(lambda: series.make(doc, made), "nothing to add", "nothing to add is said")
    App.closeDocument(doc.Name)


def the_names():
    doc, _block, by = configured()
    width, cut = by["width"], by["Extrude 2"]
    plan = lambda pattern, values=("30", "40"): [
        r["name"] for r in series.plan(doc, [(width, series.listed(width, values))], pattern).rows
    ]
    check(plan("") == ["30", "40"], "no pattern", plan(""))
    check(plan("Arm") == ["Arm (2)", "Arm (3)"], "no place in it, and a name taken", plan("Arm"))
    check(plan("{n}: {WIDTH} x {depth}") == ["1: 30 x 15", "2: 40 x 20"], "a formula is worked out",
          plan("{n}: {WIDTH} x {depth}"))  # fmt: skip
    check(plan("{width}", ("2 in",)) == ["2 in"], "another unit is told", plan("{width}", ("2 in",)))
    refused(lambda: plan("{lenght}"), "no column {lenght}", "a wrong name")
    refused(lambda: plan("{width"), "partner", "an open brace")
    refused(lambda: series.plan(doc, [(width, ["1 mm"]), (width, ["2 mm"])]), "twice", "a column twice")
    refused(lambda: series.plan(doc, []), "Pick a column", "no column")
    many = ["%d mm" % n for n in range(1, 300)]
    refused(lambda: series.plan(doc, [(width, many), (cut, [True, False])]), "598 configurations", "too many")
    got = series.plan(doc, [(cut, [True, False]), (width, ["30 mm"])], "{Extrude 2} {width}")
    check([r["name"] for r in got.rows] == ["Suppressed 30", "Unsuppressed 30"], "a switch", got.rows)
    App.closeDocument(doc.Name)


def many():
    doc, _block, by = configured()
    width, height = by["width"], next(c for c in by.values() if c.kind == "model")
    start = work_clock.start()
    made = series.plan(
        doc,
        [(width, series.ranged(width, "21", "45", "1")[0]), (height, series.ranged(height, "1", "20", "1")[0])],
        "{width} x {depth} x {%s}" % height.word,
    )
    planned = work_clock.since(start)
    series.make(doc, made)
    took = work_clock.since(start)
    print("configurations series 500 rows: planned %.2f s, made %.2f s" % (planned, took), flush=True)
    check(len(names(doc)) == 501 and took < 20, "500 rows", (len(names(doc)), took))
    check("45 x 22.5 x 20" in names(doc), "the last name", names(doc)[-1])
    App.closeDocument(doc.Name)


def main():
    for part in (a_range, ranges, combinations, the_names, many):
        try:
            part()
        except Exception:
            check(False, part.__name__, traceback.format_exc())
    print("configurations series done %d" % _count[0], flush=True)
