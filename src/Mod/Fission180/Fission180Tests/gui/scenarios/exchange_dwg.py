# SPDX-License-Identifier: LGPL-2.1-or-later
"""DWG in and out through a free converter program (gap G-32), and FBX chosen in Insert Mesh.

The program here is a stand-in for LibreDWG's dwg2dxf / dxf2dwg (they are not in the sandbox): it
takes their command line and copies the drawing, so the DWG "file" holds DXF text.

  1. Insert DXF of a DWG with no converter installed: the window says why, names the free programs
     and where to get them; Try Again without one says so; a program that is no converter is
     refused; dwg2dxf chosen: the Insert DXF dialog opens with the drawing (plate.dxf's size).
  2. OK: the sketch is there. File > Export, Type DWG, without a converter: the note and Get a DWG
     Converter; with one: the DWG is written and no DXF is left beside it.
  3. Insert Mesh of Blender's FBX: Unit Type starts at Centimeter (the file's), 170 mm long.
"""

import os
import shutil
import tempfile

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import polish2_steps as p2
from Fission180Tests.gui import widget_input as wi

FIXTURES = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "fixtures"
)
DRAFT = "User parameter:BaseApp/Preferences/Mod/Draft"
STAND_IN = '#!/bin/sh\n[ "$1" = "-y" ] && [ "$2" = "-o" ] || exit 2\ncat "$4" > "$3"\n'
s = {}


def asked():
    return p2.dialog("Fission180DwgDialog")


def panel():
    from fission180 import taskui

    return taskui.current()


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import dwg, insert_ui

    s["dir"] = tempfile.mkdtemp(prefix="fission180-dwg-")
    s["dwg"] = os.path.join(s["dir"], "Plate.dwg")
    shutil.copyfile(os.path.join(FIXTURES, "plate.dxf"), s["dwg"])
    os.mkdir(os.path.join(s["dir"], "libredwg"))
    for name in ("dwg2dxf", "dxf2dwg"):
        path = os.path.join(s["dir"], "libredwg", name)
        with open(path, "w") as handle:
            handle.write(STAND_IN)
        os.chmod(path, 0o755)
    s["program"] = os.path.join(s["dir"], "libredwg", "dwg2dxf")
    App.ParamGet(DRAFT).SetString("TeighaFileConverter", "")
    dwg._usual_places = lambda: []
    App.newDocument("Dwg")
    insert_ui.FILE_PICKER = lambda kind: s["dwg"]
    h.check("0 no converter here (the scenario's premise)", dwg.converter("dxf") is None)


def insert_it():
    Gui.runCommand("Fission180_InsertDXF")


insert_it.done = lambda: asked() is not None
insert_it.done_what = "the window that says what a DWG needs"


def words():
    text = p2.child(asked(), "Fission180DwgWords").text()
    for word in ("AutoCAD", "ODA File Converter", "LibreDWG", "DXF"):
        h.check("1 it names %s" % word, word in text, text)
    h.shot("dwg-needs")
    p2.click_child(asked(), "Fission180DwgTry")
    said = p2.child(asked(), "Fission180DwgMessage").text()
    h.check("1 Try Again without one says so", "No converter was found" in said, said)
    from fission180 import dwg_ui

    dwg_ui.PROGRAM_PICKER = lambda: "/usr/bin/env"
    p2.click_child(asked(), "Fission180DwgChoose")
    said = p2.child(asked(), "Fission180DwgMessage").text()
    h.check("1 another program is refused", "env is not one" in said, said)
    dwg_ui.PROGRAM_PICKER = lambda: s["program"]
    p2.click_child(asked(), "Fission180DwgChoose")


words.done = lambda: asked() is None and panel() is not None
words.done_what = "the Insert DXF dialog"


def drawing_in():
    from fission180 import insert

    layers = insert.read_curves(os.path.join(FIXTURES, "plate.dxf"))
    s["edges"] = sum(len(edges) for _n, edges in layers)
    h.check("1 the Insert DXF dialog", panel().title == "Insert DXF", panel().title)
    pl.click_on_plane(i.XY_CLICK)


drawing_in.done = lambda: bool(i.sketches())
drawing_in.done_what = "the sketch on the plane clicked"


def ok():
    h.shot("dwg-insert")
    h.task_button("OK")


ok.done = lambda: h.in_sketch() is not None
ok.done_what = "the sketch open for editing"


def finish():
    from fission180 import commands

    commands.finish_open_dialog()


finish.done = lambda: panel() is None and h.in_sketch() is None
finish.done_what = "the sketch to close"


def sketch_made():
    found = [o for o in App.ActiveDocument.Objects if o.TypeId == "Sketcher::SketchObject"]
    h.check("2 one sketch", len(found) == 1, found)
    if found:
        s["sketch"] = found[0]
        h.check("2 with every curve", len(found[0].Geometry) == s["edges"], len(found[0].Geometry))
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(found[0])
    App.ParamGet(DRAFT).SetString("TeighaFileConverter", "")
    from fission180 import export_ui

    s["export"] = export_ui.ExportDialog(App.ActiveDocument)
    s["export"].show()


def export_it():
    d = s["export"]
    d.type.setCurrentText("DWG")
    h.check("2 without a converter: the button", d.get_dwg.isVisible())
    h.check("2 ... and the note", "free program" in d.note.text(), d.note.text())
    wi.click(d.get_dwg)


export_it.done = lambda: asked() is not None
export_it.done_what = "the window that says what a DWG needs"


def get_one():
    p2.click_child(asked(), "Fission180DwgChoose")


get_one.done = lambda: asked() is None and not s["export"].get_dwg.isVisible()
get_one.done_what = "the Export dialog without the button"


def written():
    d = s["export"]
    d.open_folder.setChecked(False)
    d.name.setText("Out")
    d.folder.setText(s["dir"])
    with open(os.path.join(s["dir"], "Out.dxf"), "w") as handle:
        handle.write("a DXF of the person's own")
    wi.click(d.export_button)


written.done = lambda: os.path.isfile(os.path.join(s["dir"], "Out.dwg"))
written.done_what = "the DWG"


def looked_at():
    with open(os.path.join(s["dir"], "Out.dwg")) as handle:
        text = handle.read()
    h.check("2 the DWG holds the sketch's drawing", "ENTITIES" in text and "EOF" in text)
    with open(os.path.join(s["dir"], "Out.dxf")) as handle:
        h.check("2 a DXF of that name is left alone", handle.read() == "a DXF of the person's own")
    from fission180 import insert_ui

    insert_ui.FILE_PICKER = lambda kind: os.path.join(FIXTURES, "exchange", "blender_parts.fbx")
    Gui.runCommand("Fission180_InsertMesh")


looked_at.done = lambda: panel() is not None and panel().title == "Insert Mesh"
looked_at.done_what = "the Insert Mesh dialog"


def fbx():
    p = panel()
    h.check("3 Unit Type is the file's", p.unit.currentText() == "Centimeter", p.unit.currentText())
    box = p.feature().Mesh.BoundBox
    h.check("3 170 mm long, 525 high", p2.near(box.XLength, 170) and p2.near(box.ZLength, 525), box)
    h.shot("fbx-insert")
    h.task_button("OK")


fbx.done = lambda: panel() is None
fbx.done_what = "the dialog to close"


h.run(
    "exchange_dwg",
    [
        setup,
        insert_it,
        words,
        drawing_in,
        ok,
        finish,
        sketch_made,
        export_it,
        get_one,
        written,
        looked_at,
        fbx,
    ],
    paced_by="state",
)
