# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a person types is never silently another number, typed with real keys.

A  A plain number box (number_box.NumberBox) and a whole number box, with the computer speaking
   English, Italian and "C": "1,5" is 1.5 (it was 15), "12,50" is 12.5 (it was 1250), "1/2" is
   0.5 (it was 12), "1.000,5" and "1,000.5" are 1000.5; "1,000", "1 000", "abc" and what is out of
   range leave the number from before, with the reason said; units: "1 1/2 in" in a mm box.
B  Study Settings: an Average Element Size of "7,5" is 7.5; "1,000" puts it back, and OK keeps 7.5.
C  The value box of the DESIGN dialogs (taskui.DistanceField): "1,000" is refused and says
   both readings, "1 1/2 in" is 38.1 mm.
"""

import FreeCAD as App
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as s

state = {}
BEFORE = 7.0
DECIMAL = {
    "1,5": 1.5,
    "1.5": 1.5,
    "12,50": 12.5,
    "0,125": 0.125,
    "1000": 1000.0,
    "1,000.5": 1000.5,
    "1.000,5": 1000.5,
    "1/2": 0.5,
    "2*3": 6.0,
    "-2,5": -2.5,
    "2,5 mm": 2.5,
    "1 1/2 in": 38.1,
    "1,000": None,
    "1 000": None,
    "abc": None,
    "": None,
    "99999": None,
}
WHOLE = {"12": 12, "6/2": 3, "1.000.000": None, "2,5": None, "1,000": None, "1000": 1000}


def typed(box, text):
    box.setFocus()
    box.selectAll()
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Delete)
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, QtCore.Qt.Key_Tab)
    QtWidgets.QApplication.processEvents()


def shown(dialog):
    """(Leaving a box counts only in the active window.)"""
    dialog.show()
    dialog.activateWindow()
    h.wait_for(dialog.isActiveWindow, "the dialog to be the active window")


def a_boxes():
    from fission180.number_box import NumberBox, WholeBox

    default = QtCore.QLocale()
    for language in ("en_US", "it_IT", "C"):
        QtCore.QLocale.setDefault(QtCore.QLocale(language))
        dialog = QtWidgets.QDialog()
        layout = QtWidgets.QVBoxLayout(dialog)
        number, whole = NumberBox(), WholeBox()
        number.setDecimals(3)
        number.setRange(-5000.0, 5000.0)
        number.setSuffix(" mm")
        whole.setRange(0, 5000)
        for box in (number, whole):
            layout.addWidget(box)
        shown(dialog)
        try:
            for box, table in ((number, DECIMAL), (whole, WHOLE)):
                for text, wanted in table.items():
                    box.setValue(BEFORE)
                    heard = []
                    box.valueChanged.connect(heard.append)
                    typed(box, text)
                    box.valueChanged.disconnect(heard.append)
                    want = BEFORE if wanted is None else wanted
                    h.check(
                        "%s: %r typed in a %s" % (language, text, type(box).__name__),
                        abs(box.value() - want) < 1e-6
                        and (not heard or abs(heard[-1] - want) < 1e-6)
                        and bool(box.refused) == (wanted is None),
                        (box.value(), heard, box.refused),
                    )
            number.setValue(BEFORE)
            typed(number, "3")
            number.stepBy(1)
            h.check("%s: an arrow after typing counts on" % language, number.value() == 4.0)
        finally:
            dialog.close()
            QtCore.QLocale.setDefault(default)


# -- B ------------------------------------------------------------------------------------------
def b_design():
    s.new_bracket("TypedNumbers")()
    s.sim().create_study(App.ActiveDocument)


def b_enter():
    s.workspace("Simulation")


def b_settings():
    s.menu_item("MANAGE", "Settings")


def b_type():
    from fission180 import simulation_dialogs

    p = simulation_dialogs.SettingsPanel.last
    if not h.check("Study Settings opened", p is not None and not p._closed):
        return
    p.tabs.setCurrentIndex(1)
    box = p.tabs.size
    typed(box, "7,5")
    h.check("7,5 is 7.5", abs(box.value() - 7.5) < 1e-9, box.value())
    typed(box, "1,000")
    h.check("1,000: 7.5 again", abs(box.value() - 7.5) < 1e-9, box.value())
    h.check("and why", "1000" in box.refused and "or 1:" in box.refused, box.refused)
    typed(box, "7.5")
    s.ok()


def b_check():
    size = s.sim().settings(s.active_study())["mesh"]["size_pct"]
    h.check("the study has 7.5 %", abs(size - 7.5) < 1e-9, size)


# -- C ------------------------------------------------------------------------------------------
def c_design():
    s.workspace("Design")


def c_offset():
    from fission180 import taskui

    dialog = QtWidgets.QDialog()
    layout = QtWidgets.QVBoxLayout(dialog)
    field = taskui.DistanceField(BEFORE)
    layout.addWidget(field.widget)
    layout.addWidget(QtWidgets.QLineEdit())
    shown(dialog)
    try:
        table = {"2,5": 2.5, "1 1/2 in": 38.1, "1,000.5": 1000.5, "1.000,5 mm": 1000.5, "1/2": 0.5}
        table.update(dict.fromkeys(("1,00,000", "1,5,5", "1.5,5", "1 000", "5 + 1,250", "1,000 mm", "1,000")))
        for text, wanted in table.items():
            field.set_value(BEFORE)
            typed(field.widget, text)
            want = BEFORE if wanted is None else wanted
            h.check("%r in a value box" % text, abs(field.value() - want) < 1e-6, field.value())
            h.check("%r: refused or not" % text, bool(field.refused) == (wanted is None), field.refused)
        h.check("both readings said", "can mean 1000 or 1:" in field.refused, field.refused)
    finally:
        dialog.close()


h.run(
    "typed_numbers",
    [a_boxes, b_design, b_enter, b_settings, b_type, b_check, c_design, c_offset],
    paced_by="state",
)
