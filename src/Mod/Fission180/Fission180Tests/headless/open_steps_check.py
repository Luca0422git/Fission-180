# SPDX-License-Identifier: LGPL-2.1-or-later
"""No undo step is left open by a command that changed nothing, in real FreeCAD without a
window. FreeCAD's doc.commitTransaction() / abortTransaction() only close a step the design
has changes in: a command refused after it opened its step (or that found nothing to change)
left the step's name the application's open one, and the next action anywhere joined it
(one Ctrl+Z then took back too much). fission180/transactions.py closes the name too.

Each case drives a command through a path that changes nothing (refused, nothing to do, an
exception before the first change) and checks App.getActiveTransaction() and the design's
pending step afterwards. Run by Fission180Tests/unit/test_open_steps_freecad.py; prints
"open steps OK/BAD <case> ..." lines and "open steps done <count>"."""

import types

import FreeCAD as App

_count = [0]


def _check(name, ok, detail=""):
    _count[0] += 1
    print("open steps %s %s %s" % ("OK" if ok else "BAD", name, detail if not ok else ""))


def _left(doc):
    """What is left open: (the application's active step, the design's pending one)."""
    return App.getActiveTransaction(), bool(doc.HasPendingTransaction)


def _case(doc, name, run):
    try:
        run()
    except Exception as exc:  # (a refusal that raises is a path too: it must close)
        print("open steps note %s raised %s" % (name, exc))
    left = _left(doc)
    _check(name, left == (None, False), left)
    if App.getActiveTransaction():
        App.closeActiveTransaction(True)  # (the next case starts clean)


def main():
    import Part

    from fission180 import remove_ui, selection_sets_ui, transactions

    doc = App.newDocument("OpenSteps")
    doc.UndoMode = 1
    box = doc.addObject("Part::Feature", "Box")
    box.Shape = Part.makeBox(10, 10, 10)
    doc.recompute()

    # the shared helper: an empty change, an exception before any change, an early way out
    _case(
        doc, "transactions.step with no change", lambda: transactions.step(doc, "Nothing", len, [])
    )

    def raises():
        raise ValueError("refused before any change")

    _case(doc, "transactions.step refused", lambda: transactions.step(doc, "Refused", raises))

    def early_return():
        with transactions.undo_step(doc, "Early"):
            return None

    _case(doc, "transactions.undo_step left early", early_return)

    def kept():
        with transactions.undo_step(doc, "Move Box"):
            box.Placement.Base = App.Vector(1, 0, 0)

    _case(doc, "transactions.undo_step with a change", kept)
    _check("...its change is one undo step", list(doc.UndoNames)[:1] == ["Move Box"], doc.UndoNames)

    # commands refused after they opened their step
    _case(
        doc,
        "Create Selection Set of nothing that can be kept",
        lambda: selection_sets_ui.create(doc, [(None, "")]),
    )
    made = transactions.step(
        doc, "Create Selection Set", selection_sets_ui.sets.create, doc, [(box, "")]
    )
    _case(
        doc,
        "Update a selection set to nothing that can be kept",
        lambda: selection_sets_ui.update(made, [(None, "")]),
    )
    # (no window: Remove asks FreeCAD's task panel whether a dialog is open; none is)
    remove_ui.Gui = types.SimpleNamespace(Control=types.SimpleNamespace(activeDialog=lambda: None))
    _case(doc, "Remove of a body with no solid", lambda: remove_ui.remove_now([_no_solid(doc)]))
    App.closeDocument(doc.Name)
    _taken_back()
    print("open steps done %d" % _count[0])


def _taken_back():
    """A step that deleted something and is taken back: what is there again follows its parameters as before (FreeCAD
    forgets them: undo_links)."""
    from fission180 import bodies, parameters, transactions
    from fission180.ai import executor

    def deletes(body, pad):
        bodies.remove_step(pad)
        raise ValueError("failed after it deleted something")

    def by_ai(doc, change):
        ctx = object.__new__(executor.Context)
        ctx.tool, ctx.title, ctx.args = "", "Delete", {}
        ctx.need_doc = lambda *_a, **_k: doc
        ctx.change(change)

    for name, run in (("transactions.undo_step", lambda doc, change: transactions.step(doc, "Delete", change)),
                      ("an AI tool's change", by_ai)):  # fmt: skip
        doc = App.newDocument("TakenBack")
        doc.UndoMode = 1
        parameters.add_user(doc, "tall", text="10")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = 10
        parameters.set_expression(box, "Height", "Parameters.tall")
        doc.recompute()
        try:
            run(doc, lambda: deletes(body, box))
            _check("%s: it did not fail" % name, False)
        except ValueError:
            pass
        parameters.set_user(doc, "tall", "25 mm")
        doc.recompute()
        _check("%s taken back: the step is there and follows its parameter" % name, abs(body.Shape.Volume - 2500) < 1e-6,
               body.Shape.Volume)  # fmt: skip
        App.closeDocument(doc.Name)


def _no_solid(doc):
    obj = doc.addObject("Part::Feature", "Empty")
    doc.recompute()
    return obj
