# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every setting of Preferences, through the window's own buttons (preferences hunt).

For every option Fission 180 keeps (available, with a place to keep it), in one pass of the
window each:
  1  a value other than its default is chosen in its row, OK: the setting holds it (what a
     restart reads: the parameter), and the row shows it when the window opens again;
  2  another value is chosen, Cancel: the setting is as it was;
  3  Restore Defaults, OK: the setting is its default again (or FreeCAD's own, removed).
Settings that would end the session or need a computer's program (a folder, a file, the
language, the interface scale, the AI's network) are left out of step 1 and listed in a note.
The row labels: none says FreeCAD where Fission 180 has its own words."""

import FreeCAD as App
from PySide import QtWidgets

from Fission180Tests.gui import harness as h

s = {}
SKIP_KINDS = ("folder", "file", "text")
# (changed only with care: they reach outside the window, or need a restart to mean anything)
SKIP_KEYS = {"language", "interface_scale", "update_line"}


def ui():
    from fission180 import preferences_ui

    return preferences_ui


def core():
    from fission180 import prefs_core

    return prefs_core


def other_value(opt, now):
    kind = opt["kind"]
    if kind == "bool":
        return not bool(now)
    if kind == "int":
        low = opt["minimum"] if opt["minimum"] is not None else 0
        high = opt["maximum"] if opt["maximum"] is not None else low + 100
        for candidate in (int(now or 0) + 1, int(now or 0) - 1, low, high):
            if low <= candidate <= high and candidate != now:
                return candidate
        return None
    if kind == "choice":
        for value, _label, available, _why in opt["choices"]:
            if available and value != now:
                return value
        return None
    return None


def sweepable():
    out = []
    for opt in core().options():
        if opt["store"] is None or not opt["available"]:
            continue
        if opt["kind"] in SKIP_KINDS or opt["key"] in SKIP_KEYS:
            continue
        out.append(opt)
    return out


def dialog():
    d = ui()._state.get("dialog")
    try:
        return d if d is not None and d.isVisible() else None
    except RuntimeError:
        return None


def open_prefs():
    ui().show()


open_prefs.done = lambda: dialog() is not None
open_prefs.done_what = "Preferences is open"


def step1_change():
    d = dialog()
    s["before"] = {o["key"]: ui().value(o["key"]) for o in sweepable()}
    s["wanted"] = {}
    for opt in sweepable():
        key = opt["key"]
        if key not in d.widgets or not d.widgets[key].isEnabled():
            continue
        new = other_value(opt, d.get_widget(key))
        if new is None:
            continue
        d.set_widget(key, new)
        if d.get_widget(key) == new:
            s["wanted"][key] = new
    h.check("1 many settings changed in their rows", len(s["wanted"]) > 10, len(s["wanted"]))
    d.ok_button.click()


step1_change.done = lambda: dialog() is None
step1_change.done_what = "Preferences closed with OK"


def step1_saved():
    wrong = {
        k: (v, ui().value(k)) for k, v in s["wanted"].items() if ui().value(k) != v
    }
    h.check("1 every setting holds what was chosen (what a restart reads)", not wrong, wrong)
    ui().show()


step1_saved.done = lambda: dialog() is not None
step1_saved.done_what = "Preferences open again"


def step1_shown():
    d = dialog()
    wrong = {k: (v, d.get_widget(k)) for k, v in s["wanted"].items() if d.get_widget(k) != v}
    h.check("1 every row shows it when the window opens again", not wrong, wrong)
    s["kept"] = {k: ui().value(k) for k in s["wanted"]}
    for key, value in s["wanted"].items():
        new = other_value(core().option(key), value)
        if new is not None:
            d.set_widget(key, new)
    d.cancel_button.click()


step1_shown.done = lambda: dialog() is None
step1_shown.done_what = "Preferences closed with Cancel"


def step2_cancelled():
    wrong = {k: (v, ui().value(k)) for k, v in s["kept"].items() if ui().value(k) != v}
    h.check("2 Cancel keeps every setting as it was", not wrong, wrong)
    ui().show()


step2_cancelled.done = lambda: dialog() is not None
step2_cancelled.done_what = "Preferences open again"


def step3_restore():
    d = dialog()
    d.restore_button.click()
    d.ok_button.click()


step3_restore.done = lambda: dialog() is None
step3_restore.done_what = "Preferences closed after Restore Defaults"


def step3_defaults():
    wrong = {}
    for key in s["wanted"]:
        opt = core().option(key)
        default = opt["default"]
        if default is None:
            default = ui()._fallback_default(opt)
        if ui().value(key) != default:
            wrong[key] = (default, ui().value(key))
    h.check("3 Restore Defaults puts every setting back to its default", not wrong, wrong)
    words = []
    for opt in core().options():
        for text in (opt["label"], opt["tip"], opt["why"]):
            if "FreeCAD" in (text or ""):
                words.append((opt["key"], text[:80]))
    h.note("prefs", "rows that name FreeCAD: %s" % words)
    h.note("prefs", "left out of the sweep: %s" % sorted(
        o["key"] for o in core().options()
        if o["store"] is not None and o["available"] and o not in sweepable()
    ))


h.run(
    "prefs_sweep",
    [open_prefs, step1_change, step1_saved, step1_shown, step2_cancelled, step3_restore,
     step3_defaults],
    paced_by="state",
)
