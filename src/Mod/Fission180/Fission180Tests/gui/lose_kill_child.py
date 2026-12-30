# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Fission 180 that is killed, for the scenario lose_kill_moments, which starts one for each
moment (LOSE_MOMENT) with a profile and a project folder (LOSE_ROOT) of its own.

It saves Bracket (40 x 10 x 5: v1), makes it 50 long, and is killed with SIGKILL (by itself, at
the exact place in the work: nothing gets to clean up) while it does what the moment says. Just
before, it writes facts.json: where its profile is. Never run on its own."""

import json
import os
import signal
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

ROOT = os.environ.get("LOSE_ROOT", "")
MOMENT = os.environ.get("LOSE_MOMENT", "")
PATH = os.path.join(ROOT, "Bracket.FCStd")
state = {"n": 0}


def die(*_args, **_kwargs):
    with open(os.path.join(ROOT, "facts.json"), "w", encoding="utf-8") as handle:
        json.dump({"user": App.getUserAppDataDir(), "pid": os.getpid()}, handle)
    os.kill(os.getpid(), signal.SIGKILL)


def half(path):
    with open(path, "r+b") as handle:
        handle.truncate(os.path.getsize(path) // 2)


class Deadly:
    """A step whose recompute is where Fission 180 goes down."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, _obj):
        die()


def new_box(name, length):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, 10, 5
    doc.recompute()
    return doc


def change(doc, length=50):
    doc.getObject("Box").Length = length
    doc.recompute()


def recovery_copies(vui):
    assert vui.recovery().save_all() >= 1, "no recovery copy"


# -- one function a moment: arranged, then done -------------------------------------------------
def stage_half(doc, vui):
    """while FreeCAD writes the design"""
    from fission180 import design_save

    def cut(path):
        half(path)
        die()

    recovery_copies(vui)
    design_save.whole = lambda path: cut(path) if design_save.is_stage(PATH) or "save-" in path else True
    vui.save_design(doc)


def stage_whole(doc, vui):
    """the design written whole, not in its place yet"""
    from fission180 import design_save

    design_save.publish = die
    vui.save_design(doc)


def between_names(doc, vui):
    """the older file kept as a backup, the new one not in its place yet"""
    from fission180 import design_save

    real = design_save._replace
    design_save._replace = lambda source, target, *a, **k: (die if target == PATH else real)(source, target, *a, **k)
    vui.save_design(doc)


def not_packed(doc, vui):
    """the design written whole, its packing begun"""
    from fission180 import design_save

    design_save._replace = die
    vui.save_design(doc)


def recovery_not_packed(doc, vui):
    """a recovery copy written over the one before beside the window, its packing begun"""
    from fission180 import design_save

    recovery_copies(vui)
    change(doc, 60)
    vui.set_modified(doc, True)
    design_save._replace = die
    vui.recovery().save_all(wait=False)


def saved_no_version(doc, vui):
    """saved, its version not recorded yet"""
    vui._record = die
    vui.save_design(doc)


def version_half(doc, vui):
    """while the version is copied"""
    from fission180 import design_save

    pieces = design_save.copy_in_pieces

    def cut(source, target, *_more):
        pieces(source, target)
        half(target)
        die()

    design_save.copy_in_pieces = cut
    vui.save_design(doc)


def version_no_index(doc, vui):
    """the version copied, not in the list yet"""
    from fission180 import versions

    versions.PlainStore._write_index = die
    vui.save_design(doc)


def recovery_half(doc, vui):
    """while a recovery copy is written over the one before"""
    recovery_copies(vui)
    change(doc, 60)
    vui.set_modified(doc, True)
    vui.os_files.replace_file = lambda source, _target: (half(source), die())
    vui.recovery().save_all()


def in_a_dialog(doc, vui):
    """a command's dialog open"""
    recovery_copies(vui)
    Gui.Selection.clearSelection()
    Gui.runCommand("Fission180_Extrude")
    when(lambda: Gui.Control.activeDialog(), die)


def in_a_sketch(doc, vui):
    """in a sketch being edited, a line drawn"""
    import Part

    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    doc.getObject("Body").addObject(sketch)
    doc.recompute()
    Gui.getDocument(doc.Name).setEdit(sketch.Name)
    sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(33, 0, 0)))
    vui.set_modified(doc, True)

    def later():
        recovery_copies(vui)
        die()

    when(lambda: Gui.ActiveDocument.getInEdit() is not None, later)


def in_a_recompute(doc, vui):
    """during a recompute"""
    recovery_copies(vui)
    Deadly(doc.addObject("Part::FeaturePython", "Deadly"))
    doc.recompute()


def linked_open(doc, vui):
    """another design inserted, both with unsaved work"""
    from fission180 import design_insert

    os.makedirs(os.path.join(ROOT, "Parts"))
    wheel = new_box("Wheel", 20)
    wheel.saveAs(os.path.join(ROOT, "Parts", "Wheel.FCStd"))
    design_insert.insert_linked(doc, wheel)
    doc.recompute()
    change(wheel, 30)
    # Bracket takes the Wheel of the window at its next compute. Whether that had come was a matter of time: the
    # recovery copy does first what waits its turn (turns.finish), and the compute after an opening may be among it.
    doc.recompute()
    vui.set_modified(wheel, True)
    vui.set_modified(doc, True)
    recovery_copies(vui)
    die()


def network_half(doc, vui):
    """the design half way to a network drive"""
    from fission180 import design_save, locations_ui

    locations_ui.REMOTE = lambda path: str(path).startswith(ROOT)
    design_save.CHUNK = 1000
    pieces = design_save.copy_in_pieces

    def cut(source, target, report=None, stopped=None):
        def told(done, total):
            if done > total // 2:
                die()

        return pieces(source, target, told, stopped)

    design_save.copy_in_pieces = cut
    vui.save_design(doc)


def moving(doc, vui):
    """a design moved in the Data Panel, the design that uses it not told yet"""
    from fission180 import design_insert, versions

    wheel = new_box("Wheel", 20)
    wheel.saveAs(os.path.join(ROOT, "Wheel.FCStd"))
    design_insert.insert_linked(doc, wheel)
    doc.recompute()
    vui._save_version(doc.Name, "")

    def move():
        for name in list(App.listDocuments()):
            if name in App.listDocuments():
                vui.close_without_asking(App.getDocument(name))
        os.makedirs(os.path.join(ROOT, "Parts"))
        versions._follow = die
        versions.write_design_xml = die
        vui.move_design(os.path.join(ROOT, "Wheel.FCStd"), os.path.join(ROOT, "Parts"))

    when(lambda: len(vui.store_of(PATH).versions()) == 2, move)


def when(ready, work):
    """Do `work` once ready() (looked at by the timer below)."""
    state["ready"], state["work"] = ready, work


def guarded(work):
    try:
        work()
    except Exception:
        print("[Fission 180] kill child: %s" % traceback.format_exc(), flush=True)
        with open(os.path.join(ROOT, "failed.txt"), "w", encoding="utf-8") as handle:
            handle.write(traceback.format_exc())
        os._exit(3)


def not_killed():
    raise AssertionError("the moment %s never came" % MOMENT)


def tick():
    guarded(_tick)


def _tick():
    from fission180 import versions_ui as vui

    if state["n"] == 0:
        if vui.recovery() is None or Gui.getMainWindow() is None:
            return
        state["n"] = 1
        Gui.activateWorkbench("Fission180Workbench")
        prefs = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180/Files")
        prefs.SetString("ProjectFolder", ROOT)
        prefs.SetBool("AskDescription", False)
        prefs.SetBool("UseGit", False)
        state["doc"] = new_box("Bracket", 40).Name
        assert vui._first_save(state["doc"], PATH)
    elif state["n"] == 1 and len(vui.store_of(PATH).versions()) == 1:
        state["n"] = 2
        doc = App.getDocument(state["doc"])
        change(doc)
        vui.set_modified(doc, True)
        state["since"] = time.monotonic()
        globals()[MOMENT](doc, vui)
    elif state["n"] == 2:
        if state.get("work") is not None and state["ready"]():
            work, state["work"] = state["work"], None
            work()
        elif time.monotonic() - state["since"] > 60:
            not_killed()


_timer = QtCore.QTimer()
_timer.timeout.connect(tick)
_timer.start(200)
