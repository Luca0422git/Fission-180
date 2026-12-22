# SPDX-License-Identifier: LGPL-2.1-or-later
"""Preferences written at once, and what a design in inches says outside its dialogs.

A  Settings chosen in Preferences and OK: they are in FreeCAD's settings file on the disk a
   moment later, so a restart (also after a crash) has them. Restore Defaults and OK: the file
   has the defaults again.
B  A block of 1 x 1 x 1 in in a design in inches: Physical Material writes its mass in pounds, the
   same as Properties (it said grams).

1 in3 of steel, 7.9 g/cm3: 16.387064 cm3 x 7.9 = 129.4578 g = 0.2854 lb.
"""

import re

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtWidgets

from Fission180Tests.gui import harness as h

s = {}
CHOICES = {"decimals": 4, "recovery_minutes": 7, "mouse_preset": "solidworks", "orbit_type": "free",
           "default_units": 3}


def prefs():
    from fission180 import preferences_ui

    return preferences_ui


def on_disk():
    """What the settings file says for each setting of CHOICES (as text), or None."""
    from fission180 import prefs_core

    with open(App.ConfigGet("UserParameter"), encoding="utf-8") as handle:
        text = handle.read()
    found = {}
    for key in CHOICES:
        name = prefs_core.option(key)["store"][2]
        match = re.search(r'Name="%s"[^>]*?(?:Value="([^"]*)"|>([^<]*)<)' % name, text)
        found[key] = (match.group(1) or match.group(2)) if match else None
    return found


def a_save():
    prefs().save(dict(CHOICES))


a_save.done = lambda: on_disk() == {k: str(v) for k, v in CHOICES.items()}
a_save.done_what = "the settings on the disk"


def a_same():
    now = {key: prefs().value(key) for key in CHOICES}
    h.check("A the settings are as chosen, also in the file", now == CHOICES, (now, on_disk()))


def b_design():
    from fission180 import commands, home_ui

    home_ui.new_design()
    doc = App.ActiveDocument
    body = commands.ensure_body()
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    h.draw_rectangle(sketch, 0, 0, 25.4, 25.4)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 25.4
    doc.recompute()
    s.update(doc=doc, body=body)
    Gui.Selection.clearSelection()
    h.fit()


def b_material():
    Gui.runCommand("Fission180_PhysicalMaterial")


def panel():
    from fission180 import taskui

    return taskui.current()


b_material.done = lambda: getattr(panel(), "masses", None) is not None and panel().masses.text() != ""
b_material.done_what = "the masses in the Physical Material dialog"


def b_mass():
    from fission180 import properties_core

    text = panel().masses.text()
    match = re.search(r": ([0-9.]+) lb \(", text)
    h.check("B the mass is in pounds", match is not None, text)
    if match:
        h.check("B 1 in3 of steel", abs(float(match.group(1)) - 0.2854) < 0.002, text)
        h.check("B written as Properties writes it",
                properties_core.mass_text(float(match.group(1)) * 0.45359237, "in") in text, text)
    h.check("B no grams", " g " not in text, text)
    h.task_button("Cancel")


def c_defaults():
    prefs().save({}, remove=list(CHOICES))


def c_same():
    now = {key: prefs().value(key) for key in CHOICES}
    h.check("A Restore Defaults: none is as it was chosen", not any(now[k] == CHOICES[k] for k in now), now)


h.run(
    "prefs_restart",
    [a_save, a_same, b_design, b_material, b_mass, c_defaults, c_same],
    paced_by="state",
)
