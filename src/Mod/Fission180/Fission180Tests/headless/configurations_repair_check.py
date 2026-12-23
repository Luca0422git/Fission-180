# SPDX-License-Identifier: LGPL-2.1-or-later
"""A damaged table repaired (fission180/configurations_repair.py, track D2) in real FreeCAD, no window; run
by Fission180Tests/unit/test_configurations_freecad.py. What is left is held against the whole table and
against volumes by hand. Prints "configurations repair BAD <what>" for every failed check and
"configurations repair done <n>" at the end."""

import json
import os
import tempfile
import traceback

import FreeCAD as App

from Fission180Tests.headless import configurations_sheet_check as sc
from fission180 import bodies
from fission180 import configurations as conf
from fission180 import configurations_core as core
from fission180 import configurations_repair as cr

_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("configurations repair BAD %s %s" % (what, detail), flush=True)
    return ok


def refused(fn, words, what):
    try:
        fn()
    except ValueError as exc:
        check(words in str(exc), what, "said: %s" % exc)
        return
    check(False, what, "not refused")


def damaged(change):
    """The design of configurations_sheet_check.full() whose table's text went through change(text)."""
    doc, block, _second, ids = sc.full()
    store = conf.store(doc)
    store.Table = change(store.Table)
    doc.clearUndos()
    return doc, block, ids


def row(doc, name):
    return core.row_named(conf.load(doc), name)["id"]


def one_cell():
    """Three bytes in Wide's width: everything else is there, the width is the design's and that is said."""
    doc, block, ids = damaged(lambda t: t.replace('"30 mm"', '"30 '))
    check(not conf.is_configured(doc) and cr.is_damaged(doc), "it is damaged")
    refused(lambda: conf.need(doc), "it is damaged", "said where the table is needed")
    refused(lambda: conf.create(doc), "it is damaged", "Create does not write over it")
    before = conf.store(doc).Table
    found = cr.look(doc)
    check(conf.store(doc).Table == before and not doc.UndoNames, "looking changes nothing")
    said = " ".join(found.lost)
    check("Wide, width: lost, it has 20 mm now" in said, "the lost cell", found.lost)
    check(len(found.lost) == 2, "nothing else is lost", found.lost)
    cr.repair(doc)
    check(doc.UndoNames == ["Repair Configuration Table"], "one undo step", doc.UndoNames)
    check(core.names(conf.load(doc)) == ["Bracket", "Wide", "Plain"], "all three", core.names(conf.load(doc)))
    value = lambda name, key: core.resolve(conf.load(doc), row(doc, name))[ids[key]]
    check(value("Wide", "height") == "1 in" and value("Wide", "number") == "007", "Wide's others")
    check(value("Plain", "cut") is True and value("Plain", "eye") is False, "Plain's")
    conf.activate(doc, row(doc, "Wide"))
    sc.near(block.Shape.Volume, 20 * 10 * 25.4 - 16 * 25.4, "Wide with the design's width")
    doc.undo(), doc.undo()
    check(conf.store(doc).Table == before and cr.is_damaged(doc), "undone: damaged as before")
    doc.redo()
    path = os.path.join(tempfile.mkdtemp(), "Repaired.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    check(core.names(conf.load(doc)) == ["Bracket", "Wide", "Plain"], "saved and opened")
    check(conf.store(doc).DamagedTable == before, "the old text is kept in the design")
    conf.activate(doc, row(doc, "Plain"))
    (block,) = [b for b in bodies.list_bodies(doc) if b.Label == "Block"]
    sc.near(block.Shape.Volume, 1000, "opened: Plain")
    refused(lambda: cr.repair(doc), "Nothing is wrong", "a whole table")
    App.closeDocument(doc.Name)


def cut_off():
    """Cut off in the middle of the theme tables: the material's is lost, the configurations are not."""
    doc, _block, ids = damaged(lambda t: t[: t.index('"themes"') + 60])
    found = cr.repair(doc)
    check(core.names(conf.load(doc)) == ["Bracket", "Wide", "Plain"], "the rows", found.kept)
    check(any("theme table" in words for words in found.lost), "the theme tables are said", found.lost)
    kinds = {c["kind"] for _t, c in core.places(conf.load(doc))}
    check("material" not in kinds and "suppress" in kinds, "the columns that are left", kinds)
    check(core.resolve(conf.load(doc), row(doc, "Wide"))[ids["width"]] == "30 mm", "Wide is 30 wide")
    App.closeDocument(doc.Name)


def which_is_active():
    """The table forgot which configuration the design shows: it is found by its values; a design that is
    like none of them gets a configuration of its own, and no other loses its values to it."""
    forget = lambda t: json.dumps(dict(json.loads(t), active="r999"), sort_keys=True)
    doc, block, _second, ids = sc.full()
    conf.activate(doc, row(doc, "Wide"))
    conf.write_live(doc)
    conf.store(doc).Table = forget(conf.store(doc).Table)
    cr.repair(doc)
    check(core.active(conf.load(doc))["name"] == "Wide", "found by its values", core.active(conf.load(doc))["name"])
    App.closeDocument(doc.Name)
    doc, block, _second, ids = sc.full()
    conf.store(doc).Table = forget(conf.store(doc).Table)
    from fission180 import parameters

    parameters.set_user(doc, "width", "77 mm")
    doc.recompute()
    found = cr.repair(doc)
    names = core.names(conf.load(doc))
    check(len(names) == 4 and core.active(conf.load(doc))["name"] == names[3], "one of its own", (names, found.lost))
    conf.activate(doc, row(doc, "Bracket"))
    sc.near(block.Shape.Volume, 920, "Bracket kept its width")
    conf.activate(doc, row(doc, names[3]))
    sc.near(block.Shape.Volume, 77 * 38.5 * 5 - 80, "the design as it was")
    App.closeDocument(doc.Name)


def nonsense_and_gone():
    """A size that is none, and a column whose step was deleted since."""
    def change(text):
        data = json.loads(text)
        data["rows"][1]["cells"]["c2"] = "30 bananas"
        data["columns"].append({"id": "c98", "kind": "suppress", "object": "Ghost", "label": "Ghost: Suppress"})
        del data["rows"][2]["cells"]
        return json.dumps(data, sort_keys=True)

    doc, _block, ids = damaged(change)
    if not cr.is_damaged(doc):  # (what the table's own check lets through is no damage it sees)
        conf.store(doc).Table = conf.store(doc).Table[:-1]
    found = cr.repair(doc)
    said = " ".join(found.lost)
    check("30 bananas" in said and "Ghost" in said, "both said", found.lost)
    check(len(conf.load(doc)["rows"]) == 3, "three", found.kept)
    for name in core.names(conf.load(doc)):
        check(conf.activate(doc, row(doc, name)) == "", "each can be shown: %s" % name)
    App.closeDocument(doc.Name)


def reads_but_is_not_whole():
    """One value of another kind, one key gone: the text is still a table to a computer. It was used, and
    every command answered with an error of the program's own."""
    changes = (
        lambda t: t["rows"][1].update(name=5),
        lambda t: t["rows"][1].update(id=t["rows"][0]["id"]),
        lambda t: t["columns"][0].update(kind=["parameter"]),
        lambda t: t["columns"][0].pop("name", None) or t["columns"][0].pop("object", None),
        lambda t: t["rows"][1]["cells"].update({t["columns"][0]["id"]: 7}),
        lambda t: t.pop("next"),
    )
    for number, change in enumerate(changes):

        def damage(text, change=change):
            table = json.loads(text)
            change(table)
            return json.dumps(table)

        doc = damaged(damage)[0]
        check(cr.is_damaged(doc), "kind %d is found" % number)
        cr.repair(doc)
        conf.add_rows(doc, 1)
        rows = conf.load(doc)["rows"]
        check(conf.activate(doc, rows[-1]["id"]) == "" and len(rows) > 1, "kind %d can be used" % number)
        App.closeDocument(doc.Name)
    doc = damaged(lambda text: json.dumps(dict(json.loads(text), home=5, signs=[1], next=2)))[0]
    check(not cr.is_damaged(doc), "what is only remembered is not missed")
    check(len({r["id"] for r in conf.load(doc)["rows"]} | set(conf.add_rows(doc, 2))) >= 5, "new ids")
    App.closeDocument(doc.Name)


def nothing_and_newer():
    doc, block, _ids = damaged(lambda t: "\x01\x02 nothing")
    found = cr.repair(doc)
    check(len(conf.load(doc)["rows"]) == 1 and "No configuration" in found.lost[-1], "a new one", found.lost)
    sc.near(block.Shape.Volume, 920, "the design stays")
    App.closeDocument(doc.Name)
    doc, _block, _ids = damaged(lambda t: json.dumps(dict(json.loads(t), version=99)))
    text = conf.store(doc).Table
    check(cr.look(doc).newer != "", "a newer one is known")
    refused(lambda: cr.repair(doc), "newer Fission 180", "a newer one is not repaired")
    refused(lambda: conf.need(doc), "newer Fission 180", "nor called damaged")
    check(conf.store(doc).Table == text, "and left alone")
    App.closeDocument(doc.Name)
    doc = App.newDocument("Plain")
    check(cr.look(doc) is None and not cr.is_damaged(doc), "no table, no damage")
    App.closeDocument(doc.Name)


def make_fixture(path):
    """fixtures/configurations_damaged.FCStd: a 60 x 40 x 10 plate, its rows Plate, Thick (15 mm) and Thin
    (4 mm), the table with Thick's value overwritten and its last 20 letters gone."""
    from Fission180Tests.headless import configurations_matrix_check as m

    m.new("Plates")
    step = m.plate()
    m.edit("create")
    m.edit("add_columns", columns=[{"kind": "size", "target": step, "size": "Distance"}])
    m.edit("add", name="Thick", values={"d1": 15})
    m.edit("add", name="Thin", values={"d1": 4})
    store = conf.store(App.ActiveDocument)
    text = store.Table.replace('"15 mm"', '"15 m')[:-20]
    store.Table = text
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)


def from_a_file():
    """The fixture, opened and repaired by an AI's tools."""
    import shutil

    from Fission180Tests.headless import configurations_matrix_check as m

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(tempfile.mkdtemp(), "Plates.FCStd")
    shutil.copy(os.path.join(here, "fixtures", "configurations_damaged.FCStd"), path)
    m.call("open_design", path=path)
    check(m.table()["configured"] is False, "a damaged one, told as not configured")
    m.refused("it is damaged", "an edit says so", "edit_configurations", action="add")
    text = m.call("repair_configuration_table", preview=True)
    told = json.loads(text)
    check("Thick" in told["kept"] and told["done"] is False and not m.table()["configured"], "a preview", text)
    text = m.call("repair_configuration_table")
    names = [c["name"] for c in m.table()["configurations"]]
    check(names[1:] == ["Thick", "Thin"], "all three", (names, text))
    m.edit("activate", configuration="Thin")
    sc.near(m.volume(), 60 * 40 * 4, "Thin is 4 thick")
    m.edit("activate", configuration="Thick")
    sc.near(m.volume(), 60 * 40 * 10, "Thick has the design's 10, as it was said")
    App.closeDocument(App.ActiveDocument.Name)


sc.check = check  # (its near() counts here)


def main():
    for part in (one_cell, cut_off, which_is_active, nonsense_and_gone, reads_but_is_not_whole, nothing_and_newer, from_a_file):
        try:
            part()
        except Exception:
            check(False, part.__name__, traceback.format_exc())
    print("configurations repair done %d" % _count[0], flush=True)
