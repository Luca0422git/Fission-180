# SPDX-License-Identifier: LGPL-2.1-or-later
"""The formulas steps keep as they were typed (a Coil's, Pipe's, Gear's, Box's: their hidden
options hold {"formulas": {"diameter": "W * 2"}}), and a parameter that gets another name.

FreeCAD's own formulas follow a rename by themselves; these texts did not: after W was renamed,
the step's dialog said "W * 2", and its next edit ended in a formula with an unknown name."""

import json

from . import parameters_core, warn

KEYS = ("formulas", "expressions")


def renamed(doc, old, new):
    """The parameter `old` is called `new` now (inside the rename's undo step). Never raises."""
    for obj in doc.Objects:
        try:
            for prop in obj.PropertiesList:
                if prop.startswith("Fission180") and _is_text(obj, prop):
                    _rename(obj, prop, old, new)
        except Exception as exc:
            warn("the formulas of %s kept the old name %s: %s" % (obj.Label, old, exc))


def _is_text(obj, prop):
    return obj.getTypeIdOfProperty(prop) == "App::PropertyString"


def _rename(obj, prop, old, new):
    text = getattr(obj, prop)
    if not text.startswith("{") or not any('"%s"' % key in text for key in KEYS):
        return
    meta = json.loads(text)
    changed = False
    for key in KEYS:
        found = meta.get(key)
        if not isinstance(found, dict):
            continue
        for name, formula in found.items():
            if not isinstance(formula, str):
                continue
            now = parameters_core._replace(formula, lambda word: new if word == old else word)
            changed = changed or now != formula
            found[name] = now
    if changed:
        setattr(obj, prop, json.dumps(meta, sort_keys=True))
