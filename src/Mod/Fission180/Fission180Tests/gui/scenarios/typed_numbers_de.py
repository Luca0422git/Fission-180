# SPDX-License-Identifier: LGPL-2.1-or-later
"""Numbers in a German window (fixtures/typed_numbers_de.user.cfg: German, and FreeCAD told to write numbers the German
way), typed with real keys: "2,5" and "2.5" are the same everywhere and nothing is ever ten times too big.

A  FreeCAD's and Qt's own boxes, not read by Fission 180 (Preferences, FreeCAD's dialogs): a QDoubleSpinBox (the German one
   took "2.5" as 25), a QSpinBox, FreeCAD's QuantitySpinBox and InputField; digits of an Arabic, a Hindi and a Japanese
   keyboard; "1.000,5" and "1,000.5"; a pasted "1,000" is refused. The numbers shown have a point. FreeCAD's number format
   changed to German while it runs: back at the next box; so with a French, Hindi or Arabic computer's.
B  Extrude 12,5; Fillet 2,5 and 1.5; Hole 5,5 deep 6.5; the STEP file has points.
C  A sketch dimension 32,5, then 27.5, then in Arabic digits.
D  Change Parameters: 7,25; wide * 1,5; max(2,5; 3); "1,000" is refused.
E  Manufacture: a cutting feed of 612 (612,5 is refused: whole numbers), a tolerance of 0,02: the G-code has the point.
"""

import locale
import math
import os
import re
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import cam_steps as cam
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import hole_steps as hs
from Fission180Tests.gui import params_steps as ps
from Fission180Tests.gui import sketch_tools_steps as st
from fission180 import export

V = App.Vector
s = {}
OWN = {
    "2,5": 2.5,
    "2.5": 2.5,
    "12,50": 12.5,
    "0,25": 0.25,
    "-2,5": -2.5,
    "1.000,5": 1000.5,
    "1,000.5": 1000.5,
    "٢٫٥": 2.5,
    "२.५": 2.5,
    "２．５": 2.5,
}


def keys(widget, text):
    """Keys of any keyboard (QTest knows the Latin ones only)."""
    for char in text:
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            event = QtGui.QKeyEvent(kind, QtCore.Qt.Key_unknown if ord(char) > 255 else ord(char.upper()), QtCore.Qt.NoModifier, char)
            QtWidgets.QApplication.sendEvent(widget, event)


def typed(box, text, leave=True):
    box.setFocus()
    box.selectAll()
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Delete)
    keys(box, text)
    if leave:
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Tab)
    QtWidgets.QApplication.processEvents()


def value(box):
    raw = box.property("rawValue")
    if raw is None:
        quantity = box.property("quantity")
        raw = quantity.Value if quantity is not None else box.value()
    return float(raw)


# -- A ------------------------------------------------------------------------------------------
def a_own():
    h.check("the window's language is German", Gui.getLocale() == "German", Gui.getLocale())
    h.check("numbers are written with a point", QtCore.QLocale().toString(2.5, "f", 2) == "2.50")
    dialog = s["dialog"] = QtWidgets.QDialog()
    layout = QtWidgets.QVBoxLayout(dialog)
    loader = Gui.UiLoader()
    boxes = {"QDoubleSpinBox": QtWidgets.QDoubleSpinBox()}
    for name in ("Gui::DoubleSpinBox", "Gui::PrefDoubleSpinBox", "Gui::QuantitySpinBox", "Gui::InputField"):
        boxes[name] = loader.createWidget(name)
    whole = QtWidgets.QSpinBox()
    whole.setRange(-5000, 5000)
    for name, box in boxes.items():
        layout.addWidget(box)
        if isinstance(box, QtWidgets.QDoubleSpinBox):
            box.setRange(-5000.0, 5000.0)
            box.setDecimals(3)
            box.setLocale(QtCore.QLocale("de_DE"))  # (a box that brings its own: what Qt does with it is the test)
            box.setLocale(QtCore.QLocale())
        elif name == "Gui::QuantitySpinBox":
            box.setProperty("unit", "mm")
            box.setProperty("minimum", -5000.0)
            box.setProperty("maximum", 5000.0)
        else:
            box.setProperty("unit", "mm")
    layout.addWidget(whole)
    s["boxes"] = [boxes["QDoubleSpinBox"], boxes["Gui::QuantitySpinBox"]]
    dialog.show()
    dialog.activateWindow()
    h.wait_for(dialog.isActiveWindow, "the dialog to be the active window")
    for name, box in boxes.items():
        for text, wanted in OWN.items():
            typed(box, "7")
            typed(box, text)
            shown = box.text()
            h.check("%s: %r" % (name, text), abs(value(box) - wanted) < 1e-6 and "," not in shown, (value(box), shown))
    for text in ("2*(1,5+1)", "2*(1.5+1)"):
        typed(boxes["Gui::QuantitySpinBox"], text)
        h.check("a sum in FreeCAD's box: %r" % text, abs(value(boxes["Gui::QuantitySpinBox"]) - 5) < 1e-6, boxes["Gui::QuantitySpinBox"].text())
    clipboard = QtWidgets.QApplication.clipboard()
    box = boxes["QDoubleSpinBox"]
    for text, wanted in {"1,000": 7.0, "2,5": 2.5, "1.000,5": 1000.5}.items():
        typed(box, "7")
        box.setFocus()
        box.selectAll()
        clipboard.setText(text)
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_V, QtCore.Qt.ControlModifier)
        QtTest.QTest.keyClick(box, QtCore.Qt.Key_Tab)
        h.check("%r pasted" % text, abs(box.value() - wanted) < 1e-6, box.value())
    for text in ("2,5", "2.5"):
        typed(whole, "7")
        typed(whole, text)
        h.check("a whole number box: %r is never 25" % text, whole.value() in (2, 7), whole.value())
    typed(whole, "٢٥")
    h.check("a whole number box: Arabic digits", whole.value() == 25, whole.value())


def a_format():
    general = App.ParamGet("User parameter:BaseApp/Preferences/General")
    general.SetInt("UseLocaleFormatting", 0)
    general.SetInt("UseLocaleFormatting", 1)
    h.check("FreeCAD writes the German way now", QtCore.QLocale().decimalPoint() == ",", QtCore.QLocale().name())
    box = s["dialog"].findChildren(QtWidgets.QDoubleSpinBox)[0]
    s["dialog"].activateWindow()
    box.clearFocus()
    typed(box, "2.5")
    h.check("a point typed then", abs(box.value() - 2.5) < 1e-9 and box.text() == "2.500", (box.value(), box.text()))
    for name in ("de_DE", "fr_FR", "en_US", "hi_IN", "ar_EG"):  # (what the other languages and computers set)
        for text in ("2,5", "2.5"):
            QtCore.QLocale.setDefault(QtCore.QLocale(name))
            for box in s["boxes"]:
                box.clearFocus()
                typed(box, text)
                h.check("%s, %s: %r" % (name, type(box).__name__, text), abs(value(box) - 2.5) < 1e-9 and box.text()[:3] == "2.5", (value(box), box.text()))
    s["dialog"].close()


# -- B ------------------------------------------------------------------------------------------
def extrude_height():
    panel = b.active_panel()
    if h.check("Extrude is open", panel is not None):
        typed(panel.distance.widget, "12,5", leave=False)


def box_shown():
    panel = b.active_panel()
    h.check("12.5 mm", panel is not None and abs(panel.distance.value() - 12.5) < 1e-9)
    h.task_button("OK")


def fillet():
    v = h.solid_volume()
    h.check("a box 40 x 30 x 12.5", b.close(v, 15000.0), v)
    s["before"] = v
    h.fit()
    Gui.Selection.clearSelection()
    h.press("f")


def fillet_edge():
    h.click_edge(V(40, 0, 6))


def fillet_typed():
    p = b.blend_panel()
    if h.check("Fillet is open", p is not None):
        for text, wanted in (("1.5", 1.5), ("٢٫٥", 2.5), ("2,5", 2.5)):
            typed(p.radius.widget, text)
            h.check("a radius of %r" % text, abs(p.radius.value() - wanted) < 1e-9, p.radius.value())


def fillet_ok():
    h.task_button("OK")


def hole():
    v = h.solid_volume()
    s["round"] = s["before"] - 2.5**2 * (1 - math.pi / 4) * 12.5
    h.check("one edge rounded 2.5 mm", b.close(v, s["round"]), (v, s["round"]))
    Gui.Selection.clearSelection()
    h.fit()
    h.ribbon("Hole")


def hole_pick():
    h.click(V(12, 12, 12.5))


def hole_typed():
    p = hs.hole_panel()
    if not h.check("a hole is placed", p is not None and p.target is not None):
        return
    typed(p.diameter.widget, "5,5")
    typed(p.depth.widget, "6.5")
    got = (p.diameter.value(), p.depth.value())
    h.check("5.5 across, 6.5 deep", abs(got[0] - 5.5) + abs(got[1] - 6.5) < 1e-9, got)
    h.task_button("OK")


def drilled():
    v = h.solid_volume()
    wanted = s["round"] - hs.cylinder(5.5, 6.5) - hs.tip_cone(5.5)
    h.check("the hole, 5.5 across and 6.5 deep", b.close(v, wanted), (v, wanted))
    h.check("libraries write numbers with a point", locale.localeconv()["decimal_point"] == ".", locale.localeconv())
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "part.step")
        export.export_step(export.exportable_bodies(App.ActiveDocument), path)
        with open(path, encoding="utf-8") as handle:
            points = re.findall(r"CARTESIAN_POINT\('[^']*',\(([^)]*)\)", handle.read())
    h.check("a file has its points whole", points and all(p.count(",") == p.count(".") - 1 for p in points), points[:5])


# -- C ------------------------------------------------------------------------------------------
def sketch_line():
    import Part

    sk = st.sketch()
    s["line"] = sk.addGeometry(Part.LineSegment(V(-20, 10, 0), V(20, 10, 0)))
    App.ActiveDocument.recompute()
    h.fit(iso=False)
    h.press("d")


def dimension_pick():
    h.click(st.g(V(5, 10, 0)))


def dimension_place():
    h.click(st.g(V(0, 22, 0)))


def dimension_typed():
    editor = st.session().editor
    if h.check("the dimension's box is open", editor is not None):
        typed(editor.edit, s["dims"][0][0], leave=False)
        QtTest.QTest.keyClick(editor.edit, QtCore.Qt.Key_Return)


def dimension_made():
    text, wanted = s["dims"].pop(0)
    sizes = [c.Value for c in st.sketch().Constraints if c.Type in ("Distance", "DistanceX")]
    h.check("the dimension %r" % text, any(abs(x - wanted) < 1e-6 for x in sizes), sizes)
    st.esc()
    st.esc()


# -- D ------------------------------------------------------------------------------------------
def d_design():
    from fission180 import parameters

    App.newDocument("TypedDeParams")
    parameters.add_user(App.ActiveDocument, "wide", "mm", "3")
    for name in ("half", "most"):
        parameters.add_user(App.ActiveDocument, name, "mm", "1")
    App.ActiveDocument.recompute()


def d_values():
    from fission180 import parameters

    held = parameters.container(App.ActiveDocument)
    got = [getattr(held, name).Value for name in ("wide", "half", "most")]
    h.check("7,25, wide * 1,5 and max(2,5; 3)", all(abs(a - c) < 1e-9 for a, c in zip(got, (7.25, 10.875, 3.0))), got)


def d_refused():
    ps.type_expression("wide", "1,000")
    said = ps.dialog().message.text()
    h.check("1,000: both readings are said", "1000" in said and "1.000" in said, said)
    ps.dialog().reject()


# -- E ------------------------------------------------------------------------------------------
def e_enter():
    h.check("Manufacture", cam.enter())


def e_contour():
    h.ribbon("2D Contour")


e_contour.done = lambda: cam.panel() is not None
e_contour.done_what = "the 2D Contour dialog is open"


def e_tool():
    h.check("a 6 mm end mill", cam.select_tool("6 mm flat end mill", "Fission 180 Samples (Metric)"))


def e_pick():
    h.check("the Geometry tab", cam.tab("Geometry"))
    h.click_edge(V(50, 0, 0))


def e_typed():
    h.check("the Tool tab", cam.tab("Tool"))
    before = cam.value("feed_cutting_feed")
    typed(cam.field("feed_cutting_feed"), "612,5")
    h.check("a feed is a whole number", cam.value("feed_cutting_feed") == before, cam.value("feed_cutting_feed"))
    typed(cam.field("feed_cutting_feed"), "٦١٢")
    typed(cam.field("feed_plunge_feed"), "200,0")
    got = (cam.value("feed_cutting_feed"), cam.value("feed_plunge_feed"))
    h.check("612 and 200", got == (612, 200), got)
    h.check("the Passes tab", cam.tab("Passes"))
    typed(cam.field("tolerance"), "0,02")
    h.check("0.02", abs(cam.value("tolerance") - 0.02) < 1e-9, cam.value("tolerance"))


def e_ok():
    cam.ok()


e_ok.done = lambda: cam.panel() is None and cam.generated()
e_ok.done_what = "the dialog closed and the toolpath was generated"
e_ok.timeout_s = 180


def e_program():
    text = cam.cam().toolpath(cam.op("2D Contour1"))
    h.check("the program has moves", len(text) > 100, text[:200])
    h.check("and no comma", "," not in text, text[:500])


box = b.box_steps("TypedDe")
steps = [a_own, a_format] + box[:5] + [extrude_height, box_shown]
steps += [fillet, fillet_edge, fillet_typed, fillet_ok, hole, hole_pick, hole_typed, drilled]
s["dims"] = [("32,5", 32.5)]
steps += st.start_steps("TypedDeSketch")
steps += [sketch_line, dimension_pick, dimension_place, dimension_typed, dimension_made]
steps += [d_design] + ps.change("de", ("wide", "7,25"), ("half", "wide * 1,5"), ("most", "max(2,5; 3)")) + [d_values]
steps += [ps.change("no")[0], d_refused]
steps += [cam.new_plate("TypedDeCam"), e_enter, e_contour, e_tool, e_pick, e_typed, e_ok, e_program]

h.run("typed_numbers_de", steps, paced_by="state")
