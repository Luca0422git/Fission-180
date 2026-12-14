# SPDX-License-Identifier: LGPL-2.1-or-later
"""The look editor's colour wheel draws the same pixels with its disc worked out once
(fission180/appearance_edit_ui.py disc_pixels, efficiency S03-11) as it drew working each
pixel out again for every brightness: run in FreeCAD without a window (its Qt) by
Fission180Tests/unit/test_colour_wheel_freecad.py. Prints "wheel OK <name>" or
"wheel FAIL <name>: <what>" per check and "wheel done <count>" at the end."""

import math
import traceback
import types

RESULTS = []


def _out(name, ok, detail=""):
    RESULTS.append((name, ok))
    print(
        "wheel %s %s%s" % ("OK" if ok else "FAIL", name, "" if ok else ": %s" % detail), flush=True
    )


def _old_disc(value):
    """The wheel as it was drawn before (every pixel worked out for each value)."""
    from fission180 import appearance_edit_ui as ui
    from fission180.compat import QtCore, QtGui

    wheel = ui.WHEEL
    image = QtGui.QImage(wheel, wheel, QtGui.QImage.Format_ARGB32)
    image.fill(QtCore.Qt.transparent)
    centre = wheel / 2.0
    reach = centre - 2.0
    for y in range(wheel):
        for x in range(wheel):
            dx, dy = x + 0.5 - centre, centre - (y + 0.5)
            dist = math.hypot(dx, dy)
            if dist > reach:
                continue
            hue = (math.atan2(dy, dx) / (2.0 * math.pi)) % 1.0
            image.setPixelColor(x, y, QtGui.QColor.fromHsvF(hue, dist / reach, max(0.25, value)))
    return image


def _new_disc(value):
    from fission180 import appearance_edit_ui as ui

    holder = types.SimpleNamespace(value=value, _image=None, _image_value=None)
    return ui.ColourWheel._disc(holder)


def check_same_pixels():
    bad = []
    for value in (1.0, 0.73, 0.5, 0.26, 0.25, 0.1, 0.0):
        a, b = _old_disc(round(value, 2)), _new_disc(value)
        if a != b:
            bad.append(value)
    _out("the same pixels at every brightness", not bad, bad)


def check_dark_values_share_one_disc():
    from fission180 import appearance_edit_ui as ui

    holder = types.SimpleNamespace(value=0.2, _image=None, _image_value=None)
    first = ui.ColourWheel._disc(holder)
    holder.value = 0.05
    second = ui.ColourWheel._disc(holder)
    _out("values below 0.25 draw the one disc", first is second and first == _old_disc(0.05))


CHECKS = [check_same_pixels, check_dark_values_share_one_disc]


def main():
    for check in CHECKS:
        try:
            check()
        except Exception:
            _out(check.__name__, False, traceback.format_exc().replace("\n", " | "))
    print("wheel done %d" % len(CHECKS), flush=True)
