# SPDX-License-Identifier: LGPL-2.1-or-later
"""Closing the undo step of a command that has no dialog (Break Link, Rename, Insert Design,
a script...).

FreeCAD's `doc.commitTransaction()` / `doc.abortTransaction()` only close a step the design
has changes in. A command that opened a step and then changed nothing (it was refused, or
there was nothing to change) left the step's name the application's open one: the next
change anywhere was filed under it, joined to whatever came after, and one Undo took both
(the book parity report's bug 11 class; found in these commands by the test harness's check
after every step, wave 7). `close(doc, abort)` closes the pending name too, as
`preview.end_transaction` does for the dialogs.

`step(doc, name, change, *args)` and `with undo_step(doc, name):` make a change one undo step
that is closed on every way out: kept at the end (also when nothing changed, or the block left
early with return), taken back when it raised (a refusal before the first change included).
"""

import contextlib

try:  # (pure-Python tests import modules that import this one: FreeCAD is only needed in a call)
    import FreeCAD as App
except ImportError:  # pragma: no cover
    App = None


def close(doc, abort=False):
    """Keep (or, abort=True, take back) what the open undo step holds, and leave none open."""
    try:
        if abort:
            doc.abortTransaction()
        else:
            doc.commitTransaction()
    finally:
        try:
            App.closeActiveTransaction(abort)
        except Exception:
            pass
        if abort:
            follow_again(doc)


def keeps_redo(doc):
    """True where a step that is taken back gives the Redo list back that it had emptied (a core patch of Fission
    180). In plain FreeCAD the first change of a step empties the list for good, also when Cancel takes the step
    back: Ctrl+Z, a look into any dialog, Esc, and Ctrl+Y brought nothing back."""
    return hasattr(doc, "clearRedos")


def clear_redo(doc):
    """Forget what could be redone, and nothing else: a refused or half-made step must not come back. False in plain
    FreeCAD, which has no call for it: there a throw-away step that is taken back empties the list (keeps_redo)."""
    if not keeps_redo(doc):
        return False
    doc.clearRedos()
    return True


def follow_again(doc):
    """After a step was taken back: what it had deleted is there again, but FreeCAD forgot which parameters that
    follows, as after an Undo (undo_links): changing one would do nothing until the file is opened again."""
    from . import undo_links

    try:
        undo_links.relink(doc)
    except Exception:
        pass


@contextlib.contextmanager
def undo_step(doc, name):
    """The block's changes are one undo step `name`; none is left open, whatever happens."""
    doc.openTransaction(name)
    try:
        yield
    except BaseException:
        close(doc, abort=True)
        raise
    close(doc)


def step(doc, name, change, *args):
    """change(*args) as one undo step `name` (undo_step); returns what change returned."""
    with undo_step(doc, name):
        return change(*args)
