# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design in inches, end to end (units hunt), with real input.

  A  Browser > Units: mm > Change Active Units: Inch, OK.
  B  A rectangle sketched, E, Distance typed "1 1/2", OK clicked (an inch design's mixed
     number: FreeCAD's box read it as 1, Fission 180's reader refused it): 1.5 in high. The
     click moves the focus to OK first, so the box finishes as it does for a person (the
     harness's click left the focus in the box, and FreeCAD's part reading was taken).
  C  E on the top face, Distance typed "3/4 in" and one Enter (the unit belongs to the whole
     fraction: it was read as 3 / (4 in), "a value with another unit"; and FreeCAD's box spent
     the first Enter rewriting it, so the dialog stayed open): 0.75 in more, dialog closed.
  P  Right-click the body > Properties: volume, bounding box and centre of mass in inches
     (a mass in pounds).
  D  UTILITIES > Export: Unit Type starts at Inch, the design's unit (it always started at
     Millimeter). STL written: its numbers are inches (2.25 in high). 3MF: unit="inch" and
     the same numbers. STEP: read back, the part is 57.15 mm high (STEP keeps real sizes).
  E  Units changed to mm and back to inch: nothing changes size (only the display does)."""

import os
import re
import struct
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import plane_input as pl
from Fission180Tests.gui import timeline_input as ti

V = App.Vector
IN = 25.4
OUT = os.path.join(h.OUT_DIR, "units-inch-hunt")
s = {}


def design():
    return App.getDocument(s["design"])


def a_new():
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("InchHunt")
    s["design"] = App.ActiveDocument.Name
    os.makedirs(OUT, exist_ok=True)
    for name in os.listdir(OUT):
        os.remove(os.path.join(OUT, name))
    h.fit()


def a_units():
    ti.click_row("Units: mm")


def _units_to(text):
    from fission180 import browser_ui

    panel = browser_ui.UnitsPanel.last
    h.check("the units panel opens", panel is not None and not panel._closed)
    if panel is None:
        return
    di.choose(panel.form.findChild(QtWidgets.QComboBox, "Fission180UnitType"), text)
    h.task_button("OK")


def a_inch():
    _units_to("Inch")


a_inch.done = lambda: design().UnitSystem.startswith("Imperial decimal")
a_inch.done_what = "the design is in inches"


def b_sketch():
    h.ribbon("Create Sketch")


def b_plane():
    pl.click_on_plane(V(12, -8, 0))


def b_draw():
    sk = h.in_sketch()
    h.check("B sketch open", sk is not None)
    if sk:
        h.draw_rectangle(sk, 0, 0, 40, 30)


def b_finish():
    h.ribbon("Finish Sketch")


def b_extrude():
    h.fit()
    h.press("e")


def _distance(text):
    panel = b.active_panel()
    field = getattr(getattr(panel, "distance", None), "widget", None)
    h.check("Extrude's Distance field", field is not None)
    if field is not None:
        b.type_into(field, text)
        s["field"] = field


def _enter():
    """Enter in the box: what a person presses after typing (Fusion finishes with it)."""
    b.press_enter(s["field"])


def b_distance():
    _distance("1 1/2")


def b_ok():
    h.task_button("OK")  # (a real click: the box finishes first, as for a person)


b_ok.done = lambda: h.solid_volume() > 1.0 and b.active_panel() is None
b_ok.done_what = "the extrude is made and its dialog closed"


def b_made():
    box = h.solid_bound_box() if hasattr(h, "solid_bound_box") else None
    v = h.solid_volume()
    h.check("B '1 1/2' is 1.5 in high (38.1 mm)", b.close(v, 40 * 30 * 1.5 * IN), (v, box))
    h.fit()
    h.click(V(20, 15, 1.5 * IN))  # the top face
    h.press("e")


b_made.done = lambda: b.active_panel() is not None
b_made.done_what = "Extrude on the top face"


def c_distance():
    _distance("3/4 in")


def c_ok():
    _enter()


c_ok.done = lambda: h.solid_volume() > 40 * 30 * 2.0 * IN and b.active_panel() is None
c_ok.done_what = "the second extrude is made and its dialog closed (one Enter, as in Fusion)"


def c_made():
    v = h.solid_volume()
    h.check("C '3/4 in' adds 0.75 in (2.25 in high)", b.close(v, 40 * 30 * 2.25 * IN), v)
    s["volume"] = v
    h.fit()
    body = [o for o in design().Objects if o.TypeId == "PartDesign::Body"][0]
    h.press(QtCore.Qt.Key_Escape)  # (the top face clicked for the extrude is let go)
    Gui.Selection.clearSelection()
    ti.row_menu(body.Label, "Properties")


def props():
    from fission180 import properties_ui

    return properties_ui.dialog()


c_made.done = lambda: props() is not None
c_made.done_what = "the Properties dialog"


def p_check():
    """Properties in an inch design: the numbers in inches (and pounds)."""
    d = props()
    want = {
        ("Physical", "Volume"): ("in^3", 40 * 30 * 2.25 * IN / IN**3),
        ("Bounding Box", "Length"): (" in", 40 / IN),
        ("Bounding Box", "Width"): (" in", 30 / IN),
        ("Bounding Box", "Height"): (" in", 2.25),
    }
    for (section, name), (unit, number) in want.items():
        text = str(d.value(section, name) or "").replace("³", "^3").replace("²", "^2")
        value = float(text.split()[0]) if text else None
        h.check(
            "P %s %s is %.4g%s" % (section, name, number, unit),
            unit.strip() in text and value is not None and abs(value - number) < 2e-3 * max(1, number),
            text,
        )
    centre = str(d.value("Center of Mass", "X, Y, Z") or "")
    h.check("P the centre of mass is in inches", centre.endswith(" in") and centre.startswith("0.7874"), centre)
    mass = str(d.value("Physical", "Mass") or "")
    h.check("P a mass, when known, is in pounds", mass == "-" or mass.endswith(" lb"), mass)
    d.close()
    i.ribbon_tab("UTILITIES")
    h.ribbon("Export")


def dialog():
    from fission180 import export_ui

    d = export_ui.ExportDialog.last
    return d if d is not None and d.isVisible() else None


p_check.done = lambda: dialog() is not None
p_check.done_what = "the Export dialog"


def _export(name, kind):
    d = dialog()
    b.choose(d.type, kind)
    b.type_into(d.folder, OUT)
    b.type_into(d.name, name)
    b.click_widget(d.export_button)


def d_stl():
    d = dialog()
    h.check("D Unit Type starts at Inch (the design's unit)", d.unit.currentText() == "Inch", d.unit.currentText())
    _export("part", "STL (Binary)")


d_stl.done = lambda: os.path.isfile(os.path.join(OUT, "part.stl")) and dialog() is None
d_stl.done_what = "part.stl written"


def _stl_z(path):
    with open(path, "rb") as handle:
        data = handle.read()
    (count,) = struct.unpack("<I", data[80:84])
    zs = []
    for k in range(count):
        at = 84 + 50 * k + 12
        for corner in range(3):
            zs.append(struct.unpack("<3f", data[at + 12 * corner : at + 12 * corner + 12])[2])
    return min(zs), max(zs)


def d_stl_check():
    low, high = _stl_z(os.path.join(OUT, "part.stl"))
    h.check("D the STL counts in inches: 2.25 high", abs((high - low) - 2.25) < 1e-3, (low, high))
    h.ribbon("Export")


d_stl_check.done = lambda: dialog() is not None
d_stl_check.done_what = "the Export dialog again"


def d_3mf():
    h.check("D Unit Type again starts at Inch", dialog().unit.currentText() == "Inch")
    _export("part", "3MF")


d_3mf.done = lambda: os.path.isfile(os.path.join(OUT, "part.3mf")) and dialog() is None
d_3mf.done_what = "part.3mf written"


def d_3mf_check():
    with zipfile.ZipFile(os.path.join(OUT, "part.3mf")) as z:
        model = z.read("3D/3dmodel.model").decode("utf-8", "replace")
    h.check('D the 3MF says unit="inch"', 'unit="inch"' in model, model[:300])
    zs = [float(v) for v in re.findall(r'\bz="([-0-9.eE+]+)"', model)]
    h.check("D its numbers are inches (2.25 high)", zs and abs(max(zs) - min(zs) - 2.25) < 1e-3, zs[:6])
    h.ribbon("Export")


d_3mf_check.done = lambda: dialog() is not None
d_3mf_check.done_what = "the Export dialog again"


def d_step():
    _export("part", "STEP")


d_step.done = lambda: os.path.isfile(os.path.join(OUT, "part.step")) and dialog() is None
d_step.done_what = "part.step written"


def d_step_check():
    import Part

    shape = Part.read(os.path.join(OUT, "part.step"))
    z = shape.BoundBox.ZLength
    h.check("D the STEP keeps the real size: 57.15 mm high", abs(z - 2.25 * IN) < 1e-3, z)
    ti.click_row("Units: in")


def e_mm():
    _units_to("Millimeter")


e_mm.done = lambda: design().UnitSystem.startswith("Standard")
e_mm.done_what = "the design is in mm"


def e_same():
    h.check("E in mm nothing changed size", b.close(h.solid_volume(), s["volume"]), h.solid_volume())
    ti.click_row("Units: mm")


def e_inch():
    _units_to("Inch")


e_inch.done = lambda: design().UnitSystem.startswith("Imperial decimal")
e_inch.done_what = "inches again"


def e_back():
    h.check("E back in inches nothing changed size", b.close(h.solid_volume(), s["volume"]))


h.run(
    "units_inch_hunt",
    [
        a_new, a_units, a_inch,
        b_sketch, b_plane, b_draw, b_finish, b_extrude, b_distance, b_ok, b_made,
        c_distance, c_ok, c_made, p_check,
        d_stl, d_stl_check, d_3mf, d_3mf_check, d_step, d_step_check,
        e_mm, e_same, e_inch, e_back,
    ],
    paced_by="state",
)
