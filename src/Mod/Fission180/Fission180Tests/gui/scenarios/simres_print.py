# SPDX-License-Identifier: LGPL-2.1-or-later
"""A 3D-printed part in a study, in the window (track E, second version): a PLA bar of 60 x 20 x 12 mm
held at one end, 20 N at the other.

A  Study Materials: 3D-printed is off and its rows greyed; ticked: on, the properties say that they are
   an estimate and where they come from, the layers are drawn on the bar, stacked along Z.
B  Infill 40, 2 walls typed, Up on the Printer X: the drawn layers turn. Esc: nothing kept, nothing drawn.
C  Again, then OK: kept, the layers stay on the part; Undo takes them away, Redo brings them back.
D  Solved: the legend says that it is an estimate; the report too. Study Materials again: the settings
   are there, a change of the infill makes the results out of date; unticked: solid again.
E  The design in inches: the line width is in inches, "0.6 mm" typed is 0.6 mm, the others keep their
   exact value.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import dialog_input as ui
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simres_steps as s
from Fission180Tests.gui import simsetup_steps as setup_steps

PATH = os.path.join(s.OUT, "simres_print.html")
state = {}


def setup():
    from fission180 import material, simulation

    if os.path.isfile(PATH):
        os.remove(PATH)
    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Print")
    bar = s.beam(doc, size=(60.0, 20.0, 12.0))
    material.assign(bar, "pla")
    study = simulation.create_study(doc, "static_stress")
    near, far = s.face_at_x(bar, 0.0), s.face_at_x(bar, 60.0)
    simulation.add_item(study, "constraint", "fixed", [(bar, near)])
    push = {"magnitude": 20.0, "direction": "vector", "vector": [0, 0, -1]}
    simulation.add_item(study, "load", "force", [(bar, far)], push)
    h.fit()


def enter():
    s.workspace("Simulation")


def _opts():
    from fission180 import simulation_print

    return simulation_print.options(s.study(), s.body())


def _drawn():
    return setup_steps.glyph_counts().get("layers", 0)


def _tick():
    on = s.panel_field("Fission180SimPrinted", QtWidgets.QCheckBox)
    spot = QtCore.QPoint(10, on.height() // 2)
    QtTest.QTest.mouseClick(on, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, spot)


# -- A ------------------------------------------------------------------------------------------
def a_open():
    s.close_new_study_dialog()
    h.ribbon("Study Materials")


def a_tick():
    on = s.panel_field("Fission180SimPrinted", QtWidgets.QCheckBox)
    if not h.check("3D-printed is there", on is not None):
        return
    h.check("off", not on.isChecked())
    names = ("Infill", "Walls", "Width", "Layers", "Height", "Along")
    fields = [s.panel_field("Fission180SimPrint" + n) for n in names]
    h.check("its rows greyed", not any(f.isEnabled() for f in fields))
    h.check("no layers drawn", setup_steps.preview_count() == 0)
    _tick()
    h.check("ticked: they can be used", on.isChecked() and all(f.isEnabled() for f in fields))
    text = s.panel_field("Fission180SimMaterialProps", QtWidgets.QLabel).text()
    for what in ("3D-printed, 20 %", "An estimate", "Prusament"):
        h.check("the properties say %s" % what, what in text, text)
    h.check("layers drawn on the bar", setup_steps.preview_count() >= 12, setup_steps.preview_count())


def a_look():
    label = s.panel_field("Fission180SimMaterialProps", QtWidgets.QLabel)
    h.check("its text is not cut off", label.height() >= label.heightForWidth(label.width()))
    mine = label.geometry()
    over = [
        w.text()[:40]
        for w in label.parentWidget().findChildren(QtWidgets.QLabel)
        if w is not label and w.parentWidget() is label.parentWidget() and w.isVisible()
        and w.text() and w.geometry().intersects(mine)
    ]
    h.check("nothing is written over it", not over, over)
    h.shot("dialog")


# -- B ------------------------------------------------------------------------------------------
def _type():
    ui.type_into(s.panel_field("Fission180SimPrintInfill"), "40")
    ui.type_into(s.panel_field("Fission180SimPrintWalls"), "2")
    ui.choose(s.panel_field("Fission180SimPrintAlong", QtWidgets.QComboBox), "X")


def b_type():
    from fission180 import simulation_print_ui

    _type()
    lines = simulation_print_ui.outlines(s.body(), [1.0, 0.0, 0.0])
    flat = all(max(p.x for p in line) - min(p.x for p in line) < 1e-6 for line in lines)
    h.check("outlines at one X each", flat and len(lines) >= 12, len(lines))
    h.shot("along_x")
    s.esc()


def b_check():
    h.check("Esc keeps nothing", _opts() is None, _opts())
    h.check("and draws nothing", setup_steps.preview_count() == 0 and _drawn() == 0)
    h.ribbon("Study Materials")


# -- C ------------------------------------------------------------------------------------------
def c_ok():
    _tick()
    _type()
    setup_steps.ok()


def c_check():
    found = _opts() or {}
    kept = [found.get(k) for k in ("infill", "walls", "line_width", "direction")]
    h.check("kept", kept == [40.0, 2, 0.45, [1.0, 0.0, 0.0]], kept)
    h.check("the layers stay on the part", _drawn() >= 12, _drawn())
    h.shot("on_the_part")
    setup_steps.undo()


def c_undone():
    h.check("Undo: not printed, no layers", _opts() is None and _drawn() == 0, (_opts(), _drawn()))
    setup_steps.redo()


def c_redone():
    h.check("Redo: both back", (_opts() or {}).get("infill") == 40.0 and _drawn() >= 12, _drawn())
    s.solve(s.study())


# -- D ------------------------------------------------------------------------------------------
def d_open():
    from fission180 import simulation_ui

    h.check("the results opened", simulation_ui.open_results(s.study()))


def d_check():
    from fission180 import simulation_results

    verdict = s.legend_text("Fission180SimLegendVerdict")
    h.check("the legend says: an estimate", "an estimate" in verdict, verdict)
    h.shot("results")
    simulation_results.write_report(s.study(), PATH)
    with open(PATH, encoding="utf-8") as handle:
        text = handle.read()
    h.check("the report too", "ESTIMATE" in text and "3D-printed, 40 %" in text)
    s.click_tab("sim_setup")
    h.ribbon("Study Materials")


def d_change():
    box = s.panel_field("Fission180SimPrintInfill")
    if not h.check("Study Materials opened over the results", box is not None):
        return
    h.check("the settings are there", abs(box.value() - 40) < 1e-9, box.value())
    ui.type_into(box, "60")
    setup_steps.ok()


def d_old():
    from fission180 import simulation

    h.check("out of date", bool(simulation.out_of_date(s.study())))
    h.ribbon("Study Materials")


def d_off():
    _tick()
    h.check("no layers in the dialog", setup_steps.preview_count() == 0)
    setup_steps.ok()


def d_solid():
    h.check("solid again", _opts() is None and _drawn() == 0, (_opts(), _drawn()))
    s.doc().UnitSystem = "Imperial decimal (in, lb)"
    h.ribbon("Study Materials")


# -- E ------------------------------------------------------------------------------------------
def e_inches():
    _tick()
    box = s.panel_field("Fission180SimPrintWidth")
    h.check("the line width in inches", box.text() == "0.0177 in", box.text())
    ui.type_into(box, "0.6 mm")
    setup_steps.ok()


def e_kept():
    found = _opts() or {}
    kept = [found.get("line_width"), found.get("layer_height")]
    near = abs((kept[0] or 0) - 0.6) < 0.002 and kept[1] == 0.2
    h.check("0.6 mm and the exact layer height kept", near, kept)


h.run(
    "simres_print",
    [
        setup, enter,
        a_open, a_tick, a_look,
        b_type, b_check,
        c_ok, c_check, c_undone,
        s.wait_until(lambda: _drawn() >= 12, "the layers drawn again"), c_redone,
        d_open, d_check, d_change, d_old, d_off, d_solid,
        e_inches, e_kept,
    ],
    paced_by="state",
)  # fmt: skip
