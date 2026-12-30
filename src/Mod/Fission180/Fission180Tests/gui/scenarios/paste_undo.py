# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ctrl+Z and Ctrl+Y after something was copied into the design build nothing again.

FreeCAD makes copies of objects as it reads a file, and says that the design is being read. Fission 180 took that for
a Revert: it forgot what each undo step had changed, and from then on every Ctrl+Z and Ctrl+Y of the session built the
whole design again (found 2026-12-29).

Design "From": Assembly (a plate) with Pin and its linked copy Pin:2, saved. Design "Into": a plate of three steps,
the last thing done in it one edit of its first step. Then, with real keys, each of
  A  Assembly pasted from From (Ctrl+C, Ctrl+V, OK)
  B  Paste New of the plate beside it, OK; and Paste of it
  C  From inserted as a linked component
  D  From's Assembly derived
  E  another design opened from its file while Into is open, and back to Into
is followed by Ctrl+Z until it and the edit before it are gone, and Ctrl+Y until both are back: nothing is built, not
one step of Into is computed, and the shapes are those of a whole rebuild. After A and B the browser and the timeline
hold what a read of the whole design gives, and it is one step to undo: the plate is red, and the colour of a copy
was written into the undo step of the Move dialog that opens on it, so that after OK the first Ctrl+Z took back nothing
one could see. And nothing that follows the opening of a design runs for a paste: that is
what forgot the undo steps (in a small design such as this one they were kept all the same).
F  Copies made by a script outside any undo step: the next Ctrl+Z vouches for nothing and builds.
G  Into reverted to its file: that is still what forgets the steps, and what is asked for after an opening runs.
"""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import component2_steps as c
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

V = App.Vector
state = {"computed": []}


class Computed:
    def slotRecomputedObject(self, obj):
        state["computed"].append((obj.Document.Name, obj.Name))


def into():
    return App.getDocument("Into")


def stats():
    from fission180 import undo_fast

    return dict(undo_fast.stats)


def shapes():
    """{object: (volume, bounding box)} of every solid in Into."""
    out = {}
    for obj in into().Objects:
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull() and shape.Solids:
            box = shape.BoundBox
            out[obj.Name] = [round(v, 5) for v in (shape.Volume, box.XMin, box.XMax, box.YMax, box.ZMax)]
    return out


def _box(doc, part, size):
    from fission180 import components

    step = components.new_body_in(doc, part).newObject("PartDesign::AdditiveBox", "Box")
    step.Length, step.Width, step.Height = size


def setup():
    from fission180 import appearance, components, doc_opened, instances

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("From")
    top = components.new_component(doc, "Assembly")
    _box(doc, top, (40, 30, 10))
    pin = components.new_component(doc, "Pin", top)
    pin.Placement.Base = V(5, 5, 10)
    _box(doc, pin, (4, 4, 4))
    doc.recompute()
    instances.make_instance(pin).Placement.Base = V(30, 5, 10)
    doc.recompute()
    components.set_active(None, doc)
    state["folder"] = tempfile.mkdtemp()
    doc.saveAs(os.path.join(state["folder"], "From.FCStd"))

    doc = App.newDocument("Into")
    components.new_body_in(doc, None).Label = "Body"  # (a new design has one: it holds the design's Origin)
    body = components.new_body_in(doc, components.new_component(doc, "Plate"))
    appearance.set_body(body, {"name": "Red", "color": [1.0, 0.0, 0.0], "shininess": 0.5, "transparency": 0.0})
    for kind, size in (("AdditiveBox", (90, 30, 5)), ("AdditiveBox", (20, 30, 25)), ("SubtractiveBox", (8, 8, 40))):
        step = body.newObject("PartDesign::" + kind, "Step")
        step.Length, step.Width, step.Height = size
    doc.recompute()
    components.set_active(None, doc)
    doc.saveAs(os.path.join(state["folder"], "Into.FCStd"))
    state["own"] = {o.Name for o in doc.Objects}
    App.addDocumentObserver(state.setdefault("watch", Computed()))
    state["called"] = []
    doc_opened.on_opened(lambda doc: state["called"].append(("opened", doc.Name)))
    doc_opened.on_copied(lambda doc, objs: state["called"].append(("copied", doc.Name)))
    h.fit()


def front(name):
    def show():
        Gui.setActiveDocument(name)
        App.setActiveDocument(name)
        h.fit()

    show.__name__ = "front_" + name
    return show


def edit():
    """The step before: Ctrl+Z after what is copied in has to put this one back as well."""
    doc = into()
    doc.openTransaction("Edit")
    first = doc.getObject("Step")
    first.Length = first.Length.Value + 1
    doc.recompute()
    doc.commitTransaction()
    state["depth"] = doc.UndoCount - 1


# -- what is done, one after the other -------------------------------------------------------------
def select(label):
    def click():
        t.click_row(label)

    click.__name__ = "select_" + label
    return click


def copy():
    h.press(QtCore.Qt.Key_C, QtCore.Qt.ControlModifier)


def a_paste():
    h.press(QtCore.Qt.Key_V, QtCore.Qt.ControlModifier)


def b_paste_new():
    Gui.runCommand("Fission180_PasteNew")


for step in (a_paste, b_paste_new):
    step.done = lambda: c.component_panel() is not None
    step.done_what = "Move/Copy opened on the paste"


def ok():
    h.task_button("OK")


def _step(name, work):
    from fission180 import transactions

    def whole():
        work()
        into().recompute()

    transactions.step(into(), name, whole)


def c_insert():
    from fission180 import design_insert

    _step("Insert", lambda: design_insert.insert_linked(into(), App.getDocument("From")))


def d_derive():
    from fission180 import derive

    source = derive.read_source(App.getDocument("From").FileName)
    keys = [key for key, data in source["items"].items() if data.get("label") == "Assembly"]
    h.check("From offers its component", keys, list(source["items"]))
    _step("Derive", lambda: derive.derive(into(), source, keys))


def e_open():
    App.closeDocument("From")
    App.openDocument(os.path.join(state["folder"], "From.FCStd"))


# -- and what Ctrl+Z and Ctrl+Y compute after it ----------------------------------------------------
def same_lists():
    from Fission180Tests.headless import change_log_check as lists

    kept, anew = lists._read(into()), lists._anew(into())
    h.check("the browser holds what is there", kept[0] == anew[0], (len(kept[0]), len(anew[0])))
    h.check("the timeline holds what is there", kept[1] == anew[1], (len(kept[1].items), len(anew[1].items)))


def told(copied):
    def check():
        wanted = [("copied", "Into")] if copied else []
        got = [call for call in state["called"] if call[1] == "Into"]
        h.check("a paste is no opening", got == wanted, got)

    return check


def there():
    state["with"] = shapes()
    state["steps"] = into().UndoCount - state["depth"]
    h.check("it is one step to undo", state["steps"] == state["wanted"], into().UndoNames)
    h.check("it waits for nothing", not _waiting(), _waiting())


def _waiting():
    return [o.Name for o in into().Objects if "Touched" in o.State and o.Name in state["own"]]


def begin():
    state["stats"] = stats()
    del state["computed"][:]


def one(key, wanted):
    """That key once, as long as Into has more (or fewer) steps to undo than `wanted` says."""

    def press():
        if into().UndoCount != state["depth"] + (0 if wanted == "none" else state["steps"]):
            h.press(key, QtCore.Qt.ControlModifier)

    press.__name__ = "key_" + wanted
    return press


MOST = 4  # undo steps in one case


def _undo():
    return [begin] + [one(QtCore.Qt.Key_Z, "none"), h.idle_step()] * MOST


def _redo():
    return [begin] + [one(QtCore.Qt.Key_Y, "all"), h.idle_step()] * MOST


def nothing_built(what, copies):
    def check():
        was, now = state["stats"], stats()
        h.check("%s: it was looked at" % what, now != was and state["steps"] <= MOST, (now, state["steps"]))
        h.check("%s: nothing built again" % what, now["rebuilt"] == was["rebuilt"], (was, now))
        own = [name for doc, name in state["computed"] if doc == "Into" and name in state["own"]]
        h.check("%s: no step of the plate computed" % what, not own, own)
        if copies == "with":
            h.check("%s: all is back" % what, shapes() == state["with"], (shapes(), state["with"]))
        else:
            h.check("%s: only the plate is left" % what, {o.Name for o in into().Objects} == state["own"])
        _rebuilt_same(what)

    check.__name__ = "nothing_built_" + copies
    return check


def _rebuilt_same(what):
    now = shapes()
    into().recompute(None, True)
    h.check("%s: right (rebuilt, it is the same)" % what, shapes() == now, (now, shapes()))


def around(name, *steps, wanted=2, lists=False, copied=False):
    """wanted: undo steps, the edit before it among them."""

    def case():
        state["wanted"] = wanted
        del state["called"][:]

    case.__name__ = "case_" + name
    return [
        edit, h.idle_step(), case, *steps, h.idle_step(),
        there, told(copied), *([same_lists] if lists else []),
        *_undo(), nothing_built(name + ", Ctrl+Z", "without"),
        *_redo(), nothing_built(name + ", Ctrl+Y", "with"),
        *_undo(), nothing_built(name + ", Ctrl+Z again", "without"),
    ]  # fmt: skip


# -- F, G ------------------------------------------------------------------------------------------
def f_script():
    into().copyObject(into().getObject("Step"), False)


def f_undo():
    state["stats"] = stats()
    h.press(QtCore.Qt.Key_Z, QtCore.Qt.ControlModifier)


f_undo.done = lambda: h.idle_step().done() and stats() != state["stats"]
f_undo.done_what = "Undo has settled"


def f_built():
    h.check("copies outside an undo step: built", stats()["rebuilt"] > state["stats"]["rebuilt"], stats())


def g_revert():
    del state["called"][:]
    into().restore()


g_revert.done = lambda: bool(state["called"])
g_revert.done_what = "the work after a Revert"


def g_reverted():
    from fission180 import undo_fast

    h.check("a Revert is one", set(state["called"]) == {("opened", "Into")}, state["called"])
    h.check("and nothing is known of the steps before", not undo_fast._ledgers["Into"].undo)


h.run(
    "paste_undo",
    [
        setup,
        front("From"), select("Assembly"), copy, front("Into"),
        *around("a paste from another design", a_paste, ok, lists=True, copied=True),
        *around("Paste New", select("Plate"), copy, b_paste_new, ok, lists=True, copied=True),
        *around("Paste", select("Plate"), copy, a_paste, ok, lists=True),
        *around("Insert", c_insert),
        *around("Derive", d_derive),
        *around("another design opened", e_open, front("Into"), wanted=1),
        edit, h.idle_step(), f_script, h.idle_step(), f_undo, f_built,
        g_revert, g_reverted,
    ],
    paced_by="state",
)  # fmt: skip
