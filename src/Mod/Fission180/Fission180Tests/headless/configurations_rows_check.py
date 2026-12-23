# SPDX-License-Identifier: LGPL-2.1-or-later
"""Check All (fission180/configurations_rows.py, track D2) in real FreeCAD, no window; run by
Fission180Tests/unit/test_configurations_freecad.py. The design of configurations_sheet_check.full():
volumes, masses (steel, 7900 kg/m3) and sizes by hand. Prints "configurations rows BAD <what>" for
every failed check and "configurations rows done <n>" at the end."""

import glob
import os
import tempfile
import time
import traceback

import FreeCAD as App

from Fission180Tests.headless import configurations_sheet_check as sc
from fission180 import configurations as conf
from fission180 import configurations_core as core
from fission180 import configurations_rows as cr
from fission180 import parameters, timeline_ops

_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("configurations rows BAD %s %s" % (what, detail), flush=True)
    return ok


def run_out(one, each=lambda: None, limit=120):
    start = time.time()
    while one.poll():
        each()
        if time.time() - start > limit:
            one.stop()
            check(False, "it takes more than %d s" % limit)
        time.sleep(0.02)  # on purpose: the pace of looking whether the other program is done
    return time.time() - start


def row(doc, name):
    return core.row_named(conf.load(doc), name)["id"]


def same(got, wanted):
    return got is not None and abs(got - wanted) <= 1e-5 * max(1.0, abs(wanted))


def bad_table():
    """Bracket 20 x 10 x 5 less the hole, and the second block 10 x 10 x 5 at x 50; Wide 30 x 15 x
    25.4; Plain without hole and without the second block; Zero has no height."""
    doc, block, second, ids = sc.full()
    (zero,) = conf.add_rows(doc)
    conf.rename_row(doc, zero, "Zero")
    parameters.set_user(doc, "width", "20 mm")
    conf.set_values(doc, zero, {ids["width"]: "3 mm - 3 mm"})
    doc.clearUndos()
    return doc, block, ids


WANTED = {
    "Bracket": (920 + 500, [60, 10, 5]),
    "Wide": (30 * 15 * 25.4 - 16 * 25.4 + 500, [60, 15, 25.4]),
    "Plain": (1000, [20, 10, 5]),
}


def judged(one, doc, what):
    for name, (volume, size) in WANTED.items():
        got = one.results.get(row(doc, name)) or {}
        check(got.get("ok"), "%s: %s can be built" % (what, name), got)
        check(same(got.get("volume"), volume), "%s: %s, volume" % (what, name), (got.get("volume"), volume))
        check(same(got.get("mass"), volume * 7.9e-6), "%s: %s, mass" % (what, name), got.get("mass"))
        near = [same(a, b) for a, b in zip(got.get("size") or [], size)]
        check(near == [True] * 3, "%s: %s, size" % (what, name), (got.get("size"), size))
    got = one.results.get(row(doc, "Zero")) or {}
    said = got.get("why", "")
    check(got.get("ok") is False and "Zero" in said and "Sketch 1" in said, "%s: Zero fails, with why" % what, got)
    check("volume" not in got, "%s: no numbers of a part that is none" % what, got)
    check(one.words() == "3 of 4 configurations can be built.", "%s: in words" % what, one.words())


def every_way():
    doc, block, _ids = bad_table()
    before = (block.Shape.Volume, len(doc.Objects), conf.load(doc), sorted(App.listDocuments()))
    for here in (False, True):
        what = "here" if here else "outside"
        cr.HERE[0] = here
        one = cr.Check(doc)
        check(one.outside is not here, "%s: where it runs" % what, one.outside)
        took = run_out(one)
        check(not one.error, "%s: no error" % what, one.error)
        judged(one, doc, what)
        print("configurations rows 4 rows %s: %.1f s" % (what, took), flush=True)
        after = (block.Shape.Volume, len(doc.Objects), conf.load(doc), sorted(App.listDocuments()))
        check(after == before and not doc.UndoNames, "%s: the design is not touched" % what, (after, doc.UndoNames))
        check(one.outdated() == set(), "%s: up to date" % what, one.outdated())
    cr.HERE[0] = False
    # a switch changes nothing, another value of a row that row, a change of the design all of them
    conf.activate(doc, row(doc, "Wide"))
    check(one.outdated() == set(), "after a switch: up to date", one.outdated())
    conf.set_cell(doc, row(doc, "Plain"), conf.load(doc)["columns"][0]["id"], "25 mm")
    check(one.outdated() == {row(doc, "Plain")}, "a cell changed: that row", one.outdated())
    doc.openTransaction("Hole")
    doc.getObject("Cut").setDatum([i for i, c in enumerate(doc.getObject("Cut").Constraints) if c.Value == 4][0], 5)
    doc.commitTransaction()
    doc.recompute()
    check(one.outdated() == set(one.rows), "a size that is no column: all", one.outdated())
    App.closeDocument(doc.Name)
    check(one.outdated() == set(one.rows), "the design closed: all")


def stopped_and_broken_off():
    """Stop in the middle leaves nothing on the disk; a program that dies in a row is said at that row
    and the others are done."""
    folder = tempfile.mkdtemp()
    doc, _block, _ids = bad_table()
    doc.saveAs(os.path.join(folder, "Bracket.FCStd"))
    left = lambda: [f for f in os.listdir(folder) if f != "Bracket.FCStd"]
    one = cr.Check(doc)
    work = one._folder
    check(len(left()) == 1, "a copy beside the design while it runs", left())
    process = one._process
    one.stop()
    check(left() == [] and not os.path.isdir(work), "stopped: nothing is left", (left(), work))
    check(process.poll() is not None, "stopped: its program is gone")
    check(not one.poll() and "Stopped: 4 not checked" in one.words(), "stopped: said", one.words())
    one = cr.Check(doc)
    killed = []

    def kill():
        if one.now == row(doc, "Wide") and not killed:
            killed.append(one._process.pid)
            one._process.kill()

    run_out(one, kill)
    got = one.results.get(row(doc, "Wide")) or {}
    if check(killed, "it was caught in Wide"):
        check(got.get("why") == cr.BROKE_OFF or got.get("ok"), "broken off: said at Wide", got)
        check(one.results[row(doc, "Plain")]["ok"], "broken off: the next one is done", one.results)
    check(len(one.results) == 4 and left() == [], "all four, nothing left", (one.results, left()))
    one = cr.Check(doc, [row(doc, "Plain")])
    run_out(one)
    check(list(one.results) == [row(doc, "Plain")], "only the one asked for", one.results)
    App.closeDocument(doc.Name)


def unsaved_change():
    """What is checked is the design as it is in memory, not its file."""
    doc, block, _ids = bad_table()
    doc.saveAs(os.path.join(tempfile.mkdtemp(), "Bracket.FCStd"))
    parameters.set_user(doc, "width", "40 mm")
    timeline_ops.recompute_kept(doc)
    one = cr.Check(doc, [conf.load(doc)["active"]])
    run_out(one)
    got = one.results[conf.load(doc)["active"]]
    check(same(got.get("volume"), 40 * 20 * 5 - 80 + 500), "40 wide, not saved", (got, block.Shape.Volume))
    App.closeDocument(doc.Name)
    refused = ""
    empty = App.newDocument("Empty")
    try:
        cr.Check(empty)
    except ValueError as exc:
        refused = str(exc)
    check("no configurations" in refused, "a design without a table", refused)
    check(not glob.glob(os.path.join(tempfile.gettempdir(), "fission180_rows_*")), "no folder is left")


def the_design_stays_in_front():
    """Row by row in this window (a headset): between two rows a person works on. The hidden copy was the
    active design then, and what they did went into it."""
    doc, _block, _ids = bad_table()
    here, cr.HERE[0] = cr.HERE[0], True
    every = list(App.listDocuments())
    try:
        one = cr.Check(doc)
        fronts, rounds = {App.ActiveDocument.Name}, 0
        while one.poll() and rounds < 50:
            rounds += 1
            fronts.add(App.ActiveDocument.Name)
            check(list(App.listDocuments()) == every, "no copy between two rows", App.listDocuments())
        one.stop()
        check(fronts == {doc.Name}, "the design stays the active one", fronts)
        check(rounds > 1, "in more than one go", rounds)
    finally:
        cr.HERE[0] = here
    App.closeDocument(doc.Name)


def main():
    for part in (every_way, stopped_and_broken_off, unsaved_change, the_design_stays_in_front):
        try:
            part()
        except Exception:
            check(False, part.__name__, traceback.format_exc())
    print("configurations rows done %d" % _count[0], flush=True)
