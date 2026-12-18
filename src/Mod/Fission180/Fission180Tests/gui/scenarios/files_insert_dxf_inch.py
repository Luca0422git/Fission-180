# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert DXF into an inch design: a DXF that says nothing of its unit counts in inches
(files bug hunt, 2026-12-18). Fusion's help (Insert DXF): "if the DXF has no units
information, the design's units are used". FreeCAD reads such a file as millimetres, so a
1 x 2 rectangle drawn for an inch design came in as 1 x 2 mm.

Two DXF files, a 1 x 2 rectangle from (0, 0): plain.dxf declares no unit, inch.dxf declares
inches ($INSUNITS 1). Then only real input, in a design switched to inches:
  A  Browser > Units > Change Active Units: Inch, OK.
  B  INSERT > Insert DXF plain.dxf, Units "As in the file", click the XY square: the
     rectangle is 1 x 2 in (25.4 x 50.8 mm). Units Millimeter: 1 x 2 mm. Cancel.
  C  INSERT > Insert DXF inch.dxf: 1 x 2 in, as the file says. Cancel.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import timeline_input as ti

s = {}


def _dxf(path, units):
    head = "0\nSECTION\n2\nHEADER\n"
    if units is not None:
        head += "9\n$INSUNITS\n70\n%d\n" % units
    head += "0\nENDSEC\n0\nSECTION\n2\nENTITIES\n"
    corners = [(0, 0), (1, 0), (1, 2), (0, 2)]
    lines = ""
    for k in range(4):
        (x0, y0), (x1, y1) = corners[k], corners[(k + 1) % 4]
        lines += "0\nLINE\n8\n0\n10\n%g\n20\n%g\n30\n0\n11\n%g\n21\n%g\n31\n0\n" % (x0, y0, x1, y1)
    with open(path, "w") as handle:
        handle.write(head + lines + "0\nENDSEC\n0\nEOF\n")


def rect():
    """(width, height) in mm of the inserted rectangle, or None."""
    sks = i.sketches()
    if not sks:
        return None
    xs, ys = [], []
    for geo in sks[-1].Geometry:
        if geo.TypeId == "Part::GeomLineSegment":
            for p in (geo.StartPoint, geo.EndPoint):
                xs.append(p.x)
                ys.append(p.y)
    if not xs:
        return None
    return (round(max(xs) - min(xs), 4), round(max(ys) - min(ys), 4))


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    folder = tempfile.mkdtemp(prefix="fission180-dxf-inch-")
    s["plain"] = os.path.join(folder, "plain.dxf")
    s["inch"] = os.path.join(folder, "inch.dxf")
    _dxf(s["plain"], None)
    _dxf(s["inch"], 1)
    App.newDocument("DxfInch")
    h.fit()


# -- A ---------------------------------------------------------------------------------------
def a_units():
    ti.click_row("Units: mm")


def a_inch():
    from fission180 import browser_ui

    panel = browser_ui.UnitsPanel.last
    h.check("Change Active Units opens", panel is not None and not panel._closed)
    if panel is None:
        return
    combo = panel.form.findChild(QtWidgets.QComboBox, "Fission180UnitType")
    di.choose(combo, "Inch")
    h.task_button("OK")


def a_inches():
    h.check(
        "A the design is in inches",
        App.ActiveDocument.UnitSystem.startswith("Imperial decimal"),
        App.ActiveDocument.UnitSystem,
    )


# -- B ---------------------------------------------------------------------------------------
def b_open():
    i.use_file(s["plain"])
    h.fit()
    i.menu("INSERT", "Insert DXF")


def b_click_xy():
    p = i.panel()
    h.check("B Insert DXF dialog", p is not None and p.title == "Insert DXF", p)
    h.check("B Units: as in the file", p is not None and p.units.currentText() == "As in the file")
    pl.click_on_plane(i.XY_CLICK)


def b_inches():
    got = rect()
    h.check("B a unit-less file counts in inches: 1 x 2 in", got == (25.4, 50.8), got)
    di.choose(i.panel().units, "Millimeter")


def b_millimetres():
    got = rect()
    h.check("B Units Millimeter: 1 x 2 mm", got == (1.0, 2.0), got)
    h.task_button("Cancel")


# -- C ---------------------------------------------------------------------------------------
def c_open():
    h.check("B cancelled: no sketch", not i.sketches(), [o.Name for o in i.sketches()])
    i.use_file(s["inch"])
    h.fit()
    i.menu("INSERT", "Insert DXF")


def c_click_xy():
    pl.click_on_plane(i.XY_CLICK)


def c_inches():
    got = rect()
    h.check("C a file in inches: 1 x 2 in", got == (25.4, 50.8), got)
    h.task_button("Cancel")


h.run(
    "files_insert_dxf_inch",
    [
        setup,
        a_units,
        a_inch,
        a_inches,
        b_open,
        b_click_xy,
        b_inches,
        b_millimetres,
        c_open,
        c_click_xy,
        c_inches,
    ],
    paced_by="state",
)
