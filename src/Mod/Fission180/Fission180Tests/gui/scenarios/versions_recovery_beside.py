# SPDX-License-Identifier: LGPL-2.1-or-later
"""The timer's recovery copy does not hold the window (2026-12-28: a big assembly stood still for seconds
every few minutes while nobody did anything): FreeCAD writes it unpacked, a thread packs it, and only then
it takes the place of the copy before. The packing is held here for as long as each step needs:

  A  the window goes on meanwhile; the copy before is still there; a second one is not begun
  B  the design changes meanwhile: the copy is the design of the moment it was written, and the change
     gets a copy of its own at the next tick
  C  the design is saved meanwhile: no copy of it is left
  D  the disk refuses the finished copy: said once, the copy before stays
  E  Ctrl+Shift+S meanwhile: it returns with the copy in its place"""

import os
import tempfile
import threading

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h

S = {"go": threading.Event(), "held": 0}


def rec():
    from fission180 import versions_ui

    return versions_ui.recovery()


def width_in_copy():
    """The box's length in the recovery copy, as its file has it."""
    from fission180 import design_save, versions

    found = [e for e in versions.list_recovery(rec().folder) if e["label"] == "Beside"]
    if not found:
        return None
    if design_save.damage(found[0]["copy"]):
        return design_save.damage(found[0]["copy"])
    text = versions.read_design_xml(found[0]["copy"])
    at = text.index('name="Length"', text.index('<Object name="Crate"'))
    return float(text[at:].split('value="', 1)[1].split('"', 1)[0])


def others():
    """What lies beside the copies: files on their way."""
    return [n for n in os.listdir(rec().folder) if ".tmp" in n]


def change(length):
    from fission180 import versions_ui

    App.ActiveDocument.Crate.Length = length
    App.ActiveDocument.recompute()
    versions_ui.set_modified(App.ActiveDocument, True)


def setup():
    from fission180 import design_save

    Gui.activateWorkbench("Fission180Workbench")
    rec().timer.stop()  # the ticks are made by hand below
    doc = App.newDocument("Beside")
    doc.addObject("Part::Box", "Crate")
    change(10)
    S["real"] = design_save.finish_copy

    def held(path, *args, **kwargs):
        S["held"] += 1
        S["go"].wait(120)
        if S.get("refuse"):
            raise OSError(28, "No space left on device")
        return S["real"](path, *args, **kwargs)

    h.check("the first copy, waited for", rec().save_all() == 1 and width_in_copy() == 10, width_in_copy())
    design_save.finish_copy = held


def tick():
    """As the timer does, whatever the pointer did a moment ago."""
    rec().timer.start(10 ** 8)
    try:
        rec().tick()
    finally:
        rec().timer.stop()


def a_goes_on():
    change(20)
    S["written"] = rec().written
    tick()
    h.check("A the window has gone on, the copy before is there", width_in_copy() == 10, width_in_copy())
    tick()
    h.check("A no second one is begun", S["held"] <= 1 and len(rec()._packing) == 1, S["held"])
    h.check("A not counted as written yet", rec().written == S["written"])


def b_change():
    change(30)
    S["go"].set()


b_change.done = lambda: rec().written > S["written"]
b_change.done_what = "the copy to be put in its place"


def b_check():
    h.check("B the design of the moment it was written", width_in_copy() == 20, width_in_copy())
    h.check("B nothing left beside it", others() == [], others())
    S["written"] = rec().written
    tick()


b_check.done = lambda: rec().written > S["written"]
b_check.done_what = "the change's own copy"


def c_save():
    from fission180 import versions_ui

    h.check("B the change got its own copy", width_in_copy() == 30, width_in_copy())
    S["go"].clear()
    change(40)
    tick()
    h.check("C (a copy is on its way)", len(rec()._packing) == 1)
    S["file"] = os.path.join(tempfile.mkdtemp(prefix="fission180-beside-"), "Beside.FCStd")
    S["go"].set()  # (the save packs with the same function)
    versions_ui._write_design(App.ActiveDocument, S["file"])


c_save.done = lambda: not rec()._packing and width_in_copy() is None
c_save.done_what = "the copy on its way to be dropped"


def d_refused():
    h.check("C no copy and nothing on its way is left", others() == [] and width_in_copy() is None, others())
    h.check("C the design is saved", os.path.isfile(S["file"]))
    change(50)
    h.check("D (a copy)", rec().save_all() == 1 and width_in_copy() == 50, width_in_copy())
    change(60)
    S["refuse"] = True
    tick()


def given_up():
    if rec()._packing:
        return False
    # (this error is wanted and looked at in the next step. It is told twice: as it is printed, and in the Report view,
    # whose line comes a turn of the window later)
    S["errors"] = S.get("errors", []) + h.new_errors()
    return "No space left" in h.report_text()


d_refused.done = given_up
d_refused.done_what = "the refused copy to be given up"


def d_check():
    h.check("D said", "Beside" in rec().told and "No space left" in str(S["errors"]), S["errors"])
    h.check("D the copy before stays", width_in_copy() == 50 and others() == [], (width_in_copy(), others()))
    S["refuse"] = False


def e_now():
    tick()
    change(70)
    h.check("E in its place when it returns", rec().save_all(forced=True) >= 1 and width_in_copy() == 70, width_in_copy())
    h.check("E nothing on its way", not rec()._packing and others() == [], others())


def cleanup():
    from fission180 import design_save, versions_ui

    design_save.finish_copy = S["real"]
    versions_ui.set_modified(App.ActiveDocument, False)
    App.closeDocument("Beside")
    h.check("closed: no copy", width_in_copy() is None)
    rec().start()


h.run(
    "versions_recovery_beside",
    [setup, a_goes_on, b_change, b_check, c_save, d_refused, d_check, e_now, cleanup],
    paced_by="state",
)
