# SPDX-License-Identifier: LGPL-2.1-or-later
"""All that hangs on the step of an open dialog, computed a little at a time.

A value typed in Hole, Extrude, Revolve... is worked out in turns of the event loop: the step itself, then what is left
of each other body it cuts. The bodies, their copies in other components and the steps after them came behind that in
one recompute: on a big design the window stood still for half a second with every number typed (2026-12-30).

ahead() computes them with the engine of in_pieces.py and stops after each piece. FreeCAD's usual recompute of the design
comes after it. That computes what is left (the joints, what stands on a step in error) and decides as always; mostly
nothing is.

Between two pieces the person's next key comes in, and the design is half old, half new. So:
  * a value typed then drops the rest: the next preview computes everything that hangs on the step again;
  * OK brings the pieces to their end first, Cancel takes back what they computed with the undo step;
  * nothing takes the design for the finished one (Whole), and the 3D view, which can be turned meanwhile, shows the
    bodies that wait as they were until all of them are there (held_picture.py)."""

from . import doc_epoch, held_picture, in_pieces, picks, piecewise

PIECE_S = 0.05  # seconds of work a piece should take; a single step may take longer
FEWEST = 6  # steps: with fewer to compute, and no other body to cut, all of it is done in one call


class Whole:
    """The pieces of one preview. For what follows the picks they are ONE recompute (picks.one_recompute): a chamfer
    computed in a later piece is told which edges were numbered anew in an earlier one. What mends the design, saves it
    or gives keys typed ahead waits for the end (in_pieces.going), what is drawn beside the bodies too (doc_epoch.hold)."""

    def __init__(self, finish=None):
        self._blocks = []
        self.picture = held_picture.Held(finish or (lambda: None))

    def begin(self, doc):
        if not self._blocks:
            self._enter(in_pieces.run())
            self._enter(picks.one_recompute(doc))
            self._enter(doc_epoch.hold())

    def rest(self, doc, names, lead):
        """From here on what hangs on the dialog's own step `lead` is computed."""
        self.picture.hold(doc, names, but=lead)

    def last(self):
        """The recompute at the end follows, and what is drawn after it is right."""
        if len(self._blocks) > 2:
            self._leave()

    def end(self, shown=True):
        """`shown`: the design is as it will be. Else (another value was typed) the steps that wait keep their picture
        until the next preview is whole."""
        while self._blocks:
            self._leave()
        if shown:
            self.picture.release()

    def _enter(self, block):
        block.__enter__()
        self._blocks.append(block)

    def _leave(self):
        self._blocks.pop().__exit__(None, None, None)


def waiting(doc):
    """The names of the steps the next recompute of `doc` will compute, in its order, but for those that stand after the
    history marker while a step is edited (preview.hold), and for the joints."""
    from . import preview

    late = preview._waiting(doc) or ()
    return [name for name in in_pieces.waiting(doc) if name not in late]


def alone(doc, step):
    """`step` computed, what it is made of first (an extrusion's profile), and nothing that hangs on it: a generator, with
    a stop after each piece but the last. It returns False when something the step is made of waits further back, or a
    step failed (the recompute of the design tells it all)."""
    made_of, waits = [obj for obj in step.OutListRecursive if obj.Document == doc], []
    if any("Touched" in obj.State or obj.MustExecute for obj in made_of):
        names = {obj.Name for obj in made_of}
        waits = [name for name in waiting(doc) if name in names]
        yield
    yield from _pieces(doc, waits)
    if any("Touched" in obj.State or not obj.isValid() for obj in made_of):
        return False
    piecewise.finish(_pieces(doc, [step.Name]))
    return step.isValid()


def ahead(doc, whole=None, lead=None):
    """What hangs on the steps computed last (`lead`: the dialog's own among them): a generator, a piece at each step of
    it. A step that fails ends it: the recompute after it goes on from there."""
    names = waiting(doc)
    if whole is not None:
        whole.rest(doc, names, lead)
    yield from _pieces(doc, names)
    if whole is not None:
        whole.last()


def _pieces(doc, names):
    from . import preview

    pieces = in_pieces.steps(doc, names, first=1, piece_s=PIECE_S)
    while True:
        with preview.quiet(), preview.keys_wait(doc):
            if next(pieces, None) is None:
                return
        yield
