# SPDX-License-Identifier: LGPL-2.1-or-later
"""The whole way with a board that is more than a lamp: the 555 blinker of elec_session.py (two sheets, a relay stage), drawn as
there, then with mouse, ribbon and keys:

  1  Simulate: the verdict comes; ERC is empty
  2  the board: outline typed, twelve parts put on it one by one, undone and redone
  3  the Autorouter, the ground pour, DRC
  4  the 3D board, a case round it; a connector moved on the board: board, 3D part and case follow; Undo takes it all back
  5  the factory files, read back: every hole, every part
  6  saved, closed, opened again: the same design, board and case"""

import os
import re
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h

HERE = os.path.dirname(os.path.abspath(__file__))


def borrowed(name):
    """The steps and helpers of another scenario, without starting it."""
    text = open(os.path.join(HERE, name + ".py"), encoding="utf-8").read()
    space = {"__name__": "borrowed_" + name, "__file__": os.path.join(HERE, name + ".py")}
    exec(compile(re.sub(r"^h\.run\(.*\n?", "", text, flags=re.M), name, "exec"), space)  # noqa: S102 (our own file)
    return space


blinker, lamp = borrowed("elec_session"), borrowed("elec_page_walk")
page, canvas, pick, click, to, key, board, lib = (lamp[one] for one in ("page", "canvas", "pick", "click", "to", "key", "board", "lib"))
front, window, ok, pad, obj, files, MM = (lamp[one] for one in ("front", "window", "ok", "pad", "obj", "files", "MM"))
keep = lamp["keep"]
keep["folder"] = tempfile.mkdtemp(prefix="fission180-elec-walk-")
keep["file"] = os.path.join(tempfile.mkdtemp(prefix="fission180-elec-walk-"), "Blinker.FCStd")
WIDE, HIGH = 80, 60


# ------------------------------------------------------------------------------------------------- 1
def simulate():
    h.expect_no_errors("the schematic")
    pick("SIMULATE", "Simulate")


simulate.done = lambda: page().sim is not None and page().sim.isVisible()
simulate.done_what = "the simulation's panel"


def simulated():
    if page().sim.work is None and page().sim.result is None:
        QtTest.QTest.mouseClick(page().sim.run_button, QtCore.Qt.LeftButton)


simulated.done = lambda: page().sim.work is None and page().sim.verdict is not None
simulated.done_what = "the verdict"


def verdict():
    said = [page().sim.verdict_head.text()] + [one.text for one in page().sim.verdict.lines]
    h.note("verdict", said)
    h.check("1  no part gets too much", not any("more than" in one for one in said), said)
    h.check("1  the light blinks, said in words", any(one.startswith("D1 blinks") for one in said), said)
    h.check("1  the connectors share one line", sum("J1" in one for one in said) == 1 and any("J1, J2" in one for one in said), said)
    h.shot("1 verdict")
    pick("SWITCH", "Switch to PCB Document")


verdict.done = lambda: front() == "elec_pcb" and len(board().footprints) == 12
verdict.done_what = "twelve parts on the board"


# ------------------------------------------------------------------------------------------------- 2
def outline():
    canvas().go_to((-60 * MM, -10 * MM, 110 * MM, 80 * MM))
    h.settle()
    pick("PLACE", "Board Shape")
    click(0, 0)
    to(20 * MM, 15 * MM)
    key(QtCore.Qt.Key_8)
    QtTest.QTest.keyClicks(canvas().box, "0 x 60")
    QtTest.QTest.keyClick(canvas().box, QtCore.Qt.Key_Return)
    h.settle()
    size = lib("ecad.board_ops").outline_box(page().design)
    h.check("2  80 x 60 mm", size and [round(v / MM) for v in size] == [0, 0, WIDE, HIGH], size)


def spots():
    """Where a person would put them, roughly: the largest first, in rows, 4 mm between: {name: where its pin 1 goes}."""
    place = lib("ecad.place")
    rows, x, y, high = {}, 5 * MM, 5 * MM, 0
    sized = []
    for one in board().footprints:
        spots = [place.pad_position(one, p) for p in one.pads]
        reach = max(max(p.width, p.height) for p in one.pads) // 2 + 2 * MM
        x1, y1 = min(s[0] for s in spots) - reach, min(s[1] for s in spots) - reach
        x2, y2 = max(s[0] for s in spots) + reach, max(s[1] for s in spots) + reach
        sized.append((y2 - y1, x2 - x1, one.reference, spots[0][0] - x1, spots[0][1] - y1))
    for tall, wide, name, dx, dy in sorted(sized, reverse=True):
        if name == "J1":  # the screw terminal: at the front edge, its openings outwards
            rows[name] = (30 * MM, (HIGH - 5) * MM)
            continue
        if x + wide > (WIDE - 4) * MM:
            x, y, high = 5 * MM, y + high + 2 * MM, 0
        rows[name] = (x + dx, y + dy)
        x, high = x + wide + 2 * MM, max(high, tall)
    return rows


def placed():
    pick("PLACE", "Move")
    first = {one.reference: one.pads[0].number for one in board().footprints}
    for name, (x, y) in spots().items():
        click(*pad(name, first[name]))
        to(x, y)
        click(x, y)
    key(QtCore.Qt.Key_Escape)
    where = {fp.reference: (fp.x / MM, fp.y / MM) for fp in board().footprints}
    h.check("2  all on the board", all(0 < x < WIDE and 0 < y < HIGH for x, y in where.values()), where)
    h.shot("2 placed")
    for _n in range(3):
        key(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)
    h.check("2  three undone", sum(1 for fp in board().footprints if (fp.x / MM, fp.y / MM) != where[fp.reference]) == 3)
    for _n in range(3):
        key(QtCore.Qt.Key_Y, QtCore.Qt.ControlModifier)
    h.check("2  and done again", all((fp.x / MM, fp.y / MM) == where[fp.reference] for fp in board().footprints))
    pick("QUICK ROUTE", "Autorouter")


placed.done = lambda: window("Fission180ElecAutorouter") is not None
placed.done_what = "the Autorouter's window"


# ------------------------------------------------------------------------------------------------- 3
def routed():
    ok("Fission180ElecAutorouter")


routed.done = lambda: page().open_count == 0
routed.done_what = "every net is joined"


def pour():
    h.shot("3 routed")
    if window("Fission180ElecAutorouter") is not None:  # (it closes by itself when nothing is left open)
        window("Fission180ElecAutorouter").close()
    pick("COPPER POUR", "Copper Pour from Outline")


pour.done = lambda: window("Fission180ElecPour") is not None
pour.done_what = "the Copper Pour window"


def poured():
    ok("Fission180ElecPour")


poured.done = lambda: bool(board().zones) and all(one.fresh for one in board().zones)
poured.done_what = "the ground is poured"


def drc():
    canvas().setFocus()
    pick("RULES", "DRC")


drc.done = lambda: page().found is not None
drc.done_what = "the rule check has run"


def drc_seen():
    h.shot("3 drc")
    h.note("drc", [one.text for one in page().found])
    h.check("3  no error is left", not [one for one in page().found if one.severity == "error"], [one.text for one in page().found])
    h.expect_no_errors("the board")
    pick("SWITCH", "Push to 3D PCB")


# ------------------------------------------------------------------------------------------------- 4
drc_seen.done = lambda: front() is None and lib("electronics_board3d").component(obj()) is not None
drc_seen.done_what = "the 3D board"


def in_3d():
    h.fit()
    h.shot("4 board")
    pick("CREATE", "Create Enclosure from Board")


in_3d.done = lambda: getattr(lib("taskui").current(), "part", None) is not None
in_3d.done_what = "the case with its dialog"


def case_ok():
    h.shot("4 case dialog")
    lib("taskui").press_dialog_button("accept")


def case():
    found = lib("electronics_enclosure").enclosures(obj())
    return found[0] if len(found) == 1 else None


case_ok.done = lambda: lib("taskui").current() is None and case() is not None
case_ok.done_what = "the case"


def solids():
    """(volume, box) of the case's two halves and of the 3D board: what must follow, and come back."""
    from Fission180Tests.headless import elec_enclosure_check as ec

    out = []
    for half in ec.halves(case()):
        out.append((round(half.Volume, 2),) + tuple(round(v, 3) for v in (half.BoundBox.XMin, half.BoundBox.YMin, half.BoundBox.XMax, half.BoundBox.YMax)))
    out.append([round(v, 3) for half in ec.halves(case()) for v in half.CenterOfGravity])  # (a moved opening of the same size)
    return out


def waiting():
    return [one.Name for one in App.ActiveDocument.Objects if "Touched" in one.State]


def openings():
    return [name for _uid, name, connector in lib("electronics_enclosure").openings(obj()) if connector]


def shape():
    h.expect_no_errors("the case")
    h.fit()
    h.shot("4 case")
    keep["solids"] = solids()
    h.check("4  nothing waits to be built", not waiting(), waiting())
    h.check("4  an opening for the screw terminal", openings() == ["J1"], openings())
    size = lib("ecad.board_ops").outline_box(lamp["design"]())
    keep["place"] = {fp.reference: (fp.x, fp.y) for fp in lamp["design"]().board.footprints}
    h.check("4  the case is round the board", keep["solids"][0][3] - keep["solids"][0][1] > (size[2] - size[0]) / MM, keep["solids"])
    pick("PCB", "2D PCB")


shape.done = lambda: front() == "elec_pcb"
shape.done_what = "back on the board"


def moved():
    canvas().go_to((-10 * MM, -10 * MM, 95 * MM, 75 * MM))
    h.settle()
    pick("PLACE", "Move")
    x, y = pad("J1", "1")
    click(x, y)
    to(x + 3 * MM, y)
    click(x + 3 * MM, y)
    key(QtCore.Qt.Key_Escape)
    h.check("4  J1 has moved 3 mm", next(fp.x for fp in board().footprints if fp.reference == "J1") == keep["place"]["J1"][0] + 3 * MM)
    h.shot("4 moved")


moved.done = lambda: solids() != keep["solids"]
moved.done_what = "the case follows"


def back():
    canvas().setFocus()
    key(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)
    h.check("4  one Undo: the connector is back", {fp.reference: (fp.x, fp.y) for fp in board().footprints} == keep["place"])


back.done = lambda: solids() == keep["solids"]
back.done_what = "one Undo takes the case back too"


# ------------------------------------------------------------------------------------------------- 5
def make():
    h.expect_no_errors("moving a connector")
    h.check("4  nothing waits to be built after the Undo", not waiting(), waiting())
    pick("MANUFACTURING", "Export Gerber, NC Drill, Assembly and Drawing Outputs")


make.done = lambda: window("Fission180ElecFabrication") is not None
make.done_what = "the window with the files"
write, written = lamp["s15_look"], lambda: any(one.endswith("-gerbers.zip") for one in files())


def read_back():
    h.shot("5 files")
    window("Fission180ElecFabrication").close()
    h.expect_no_errors("the files")
    texts = {}
    for root, _dirs, names in os.walk(keep["folder"]):
        for name in names:
            if not name.endswith((".zip", ".pdf")):
                texts[name] = open(os.path.join(root, name), encoding="utf-8", errors="replace").read()
    h.note("files", sorted(texts))
    lists = {name: text for name, text in texts.items() if name.endswith(".csv")}
    want = [fp.reference for fp in board().footprints]
    for name, text in lists.items():
        h.check("5  every part stands in %s" % name, all(re.search(r"\b%s\b" % one, text) for one in want), text[:900])
    holes = sum(len(re.findall(r"^X-?[\d.]+Y-?[\d.]+", text, re.M)) for name, text in texts.items() if name.endswith(".drl"))
    mine = len([one for one in board().vias]) + sum(1 for fp in board().footprints for p in fp.pads if getattr(p, "drill", 0))
    h.check("5  every hole is in the drill files", holes == mine, (holes, mine))
    App.ActiveDocument.saveAs(keep["file"])
    keep["json"] = lib("ecad.model").dumps(lamp["design"]()) if hasattr(lib("ecad.model"), "dumps") else None
    App.closeDocument(App.ActiveDocument.Name)


read_back.done = lambda: not App.listDocuments() or all(d.FileName != keep["file"] for d in App.listDocuments().values())
read_back.done_what = "closed"


# ------------------------------------------------------------------------------------------------- 6
def again():
    h.expect_no_errors("closing")
    from fission180 import doc_opened  # noqa: F401  (the program's own way in)

    Gui.ActiveDocument and None
    App.openDocument(keep["file"])


again.done = lambda: App.ActiveDocument is not None and App.ActiveDocument.FileName == keep["file"] and bool(lib("electronics").designs(App.ActiveDocument))
again.done_what = "opened again"


def same():
    d = lamp["design"]()
    h.check("6  every part where it was", {fp.reference: (fp.x, fp.y) for fp in d.board.footprints} == keep["place"])
    h.check("6  the same case", solids() == keep["solids"], (solids(), keep["solids"]))
    h.check("6  the file has no step to undo and is not changed", not App.ActiveDocument.UndoNames and not Gui.ActiveDocument.Modified, App.ActiveDocument.UndoNames)
    h.fit()
    h.shot("6 opened again")
    h.expect_no_errors("opened again")


def follow_on():
    write.done, write.done_what = written, "the files are written"
    return [blinker[one] for one in ("a_new", "a_parts", "b_power", "b_names", "c_sheet", "c_parts", "d_erc", "d_fix")] + [
        simulate, simulated, verdict, outline, placed, routed, pour, poured, drc, drc_seen, in_3d, case_ok, shape, moved, back, make, write, read_back, again, same
    ]  # fmt: skip


h.run("elec_long_walk", follow_on(), paced_by="state")
