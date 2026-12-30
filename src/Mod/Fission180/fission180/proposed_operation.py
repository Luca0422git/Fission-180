# SPDX-License-Identifier: LGPL-2.1-or-later
"""The operation a dialog proposes until the person picks one, worked out without holding up the window.

Extrude, Revolve, Sweep, Loft, Pipe, the primitives, Coil and Gear ask every body in the way of the new solid whether it
goes into it, before each preview. In a big design that took longer than the preview itself, all in one block: no
key, no mouse and in VR no movement of the head came through. Now the bodies are asked in turns of Qt's event
loop, and the preview is built in the one after the last. The order is as it was, so is what comes out:

  * a change in between drops the question; its own preview asks anew;
  * the design changed in between: asked anew too;
  * OK, or a dialog that opens with its picks: what is left is asked at once;
  * so it is while an arrow is dragged and the preview keeps up with it (taskui.Panel._slow says so): else each move
    would drop the question, and the preview stood still until the mouse did.

Where the answer is quick (a small design) all of it happens in one turn, as before.

What Extrude, Revolve, Sweep and Loft do in other bodies (a cut through three of them) comes in turns too: the step
itself, then what is left of each other body, then all that hangs on them, a few steps in each (Proposes._others_wait,
rest_in_turns.py)."""

import time

from . import change_log, extrude_bodies, in_pieces, in_pieces_ui, piecewise, preview, rest_in_turns, taskui, turns, warn

AT_ONCE = 0.05  # seconds: once the questions of a turn took so long, the rest waits for the next one
NO_MORE = iter(())  # the pieces of a preview, all of them done
STOPPED = "Stopped. The steps after this one still have their old shape: OK builds them, Cancel takes the change back."


class TestSolid:
    """The solid a change is tested with, for the operation proposed and for the bodies in its way: built once for
    both while the change is worked in (`with`), its triangles too (reach_look keeps them by the solid)."""

    def __init__(self):
        self._open, self._of, self._solid = False, None, None

    def start(self):
        self._open, self._of, self._solid = True, None, None

    def close(self):
        self._open, self._of, self._solid = False, None, None

    def __enter__(self):
        if not self._open:  # (else a question has made it already)
            self.start()
        return self

    def __exit__(self, *_exc):
        self.close()

    def of(self, made_of, build):
        """The solid made of these picks and values; build() makes it."""
        if not self._open:
            return build()
        if self._solid is None or made_of != self._of:
            self._solid = build()
            self._of = made_of
        return self._solid


class _Question:
    def __init__(self, panel):
        self.number = change_log.number(panel.doc)  # (None: nobody watches the design)
        self.made_of = panel._made_of()
        self._steps = panel._proposal()
        self.done, self._answer = False, None

    def holds(self, panel):
        """Neither the dialog nor the design changed since it was asked."""
        return (
            self.number is not None
            and self.number == change_log.number(panel.doc)
            and self.made_of == panel._made_of()
        )

    def step(self):
        """Asks one more; True when all are."""
        if not self.done:
            try:
                next(self._steps)
            except StopIteration as end:
                self.done, self._answer = True, end.value
            except Exception as exc:  # (the preview comes all the same, with the operation there is)
                self.done = True
                warn("the operation proposed: %s" % exc)
        return self.done

    def finish(self):
        while not self.step():
            pass
        return self._answer


class PreviewInTurns:
    """For a dialog whose preview can take several turns, before Panel among its bases. How long a preview takes
    decides how it follows a drag: here that is all its turns together, and only a whole one counts."""

    _in_tick = False  # the preview's timer runs it (not OK, nor a dialog that opens with its picks)
    _one_preview = None  # a rest_in_turns.Whole while the design is computed in turns
    _took = 0.0  # seconds, the turns before this one

    def _preview_goes_on(self):
        """The preview is not whole yet: the rest follows in later turns."""
        return False

    def _whole_begins(self):
        """Until _whole_ends() all that is computed is one preview."""
        if self._one_preview is None:
            self._one_preview = rest_in_turns.Whole(self._rest_now)
        self._one_preview.begin(self.doc)

    def _picture_stays(self):
        """What the step does in other bodies is about to change: these are shown as they are now until the preview is
        whole."""
        if self._one_preview is None:
            self._one_preview = rest_in_turns.Whole(self._rest_now)
        followers = extrude_bodies.followers_of(self.target)
        self._one_preview.picture.hold(self.doc, [step.Name for step in followers], but=self.target)

    def _whole_ends(self, shown=True):
        """`shown` False: another preview follows, and until that is whole the 3D view shows what it did."""
        if self._one_preview is not None:
            self._one_preview.end(shown)

    def _rest_now(self):
        """A click in the 3D view comes: what is still computed in turns is brought to its end first."""
        if self._closed or self.doc.Recomputing:
            return
        if self._timer.isActive():
            self._timer.stop()
            self._tick()
        for _turn in range(10000):
            if self._closed or self._timer.isActive() or not self._left_to_do():
                break
            self._goes_on()
        if not self._closed and self._one_preview is not None and len(self._one_preview.picture):
            preview.recompute(self.doc)  # (the value typed last was refused, the one before is half computed)
            self._whole_ends()

    def _left_to_do(self):
        return self._preview_goes_on()

    def _goes_on(self):
        """The next turn's share of the preview."""

    def _built_at_ok(self, words, first):
        """OK right after a value was typed: the design is computed now. `first`: a generator, what goes before its steps.
        When that takes long the person sees how far it is (`words`) and can stop it (in_pieces_ui.py). False: that was
        done; the dialog stays open with STOPPED, its next OK goes on from there."""
        from .ai import progress

        # (the steps after the history marker are built with its way back; no window in VR, nor in an AI's call)
        if preview._waiting(self.doc) or progress.working() or not in_pieces_ui._can(self.doc):
            self._whole_begins()
            try:
                piecewise.finish(first)
            except Exception as exc:  # (the design is computed all the same)
                warn("before the steps: %s" % exc)
            try:
                preview.recompute(self.doc)
            finally:
                self._whole_ends()
            return True
        self._whole_ends()
        with preview.quiet():
            return in_pieces_ui.recompute(self.doc, words, first, self._was_stopped)

    def _was_stopped(self, undo):
        """The turn after a Stop (`undo`: it was Ctrl+Z, which takes the change back)."""
        if undo and not self._closed:
            self.reject()

    def _stopped(self):
        """A Stop left steps that wait."""
        return in_pieces.stopped(self.doc)

    def cleanup(self):
        self._whole_ends()  # (closed between two turns)
        super().cleanup()

    def _tick(self):
        costs = getattr(self, "_preview_cost", None), getattr(self, "_held_cost", None)
        began = time.perf_counter()
        self._in_tick = True
        try:
            super()._tick()
        finally:
            self._in_tick = False
        took = time.perf_counter() - began
        if self._preview_goes_on():
            self._took += took
            self._preview_cost, self._held_cost = costs
        elif self._took:
            self._preview_cost, self._took = self._took + took, 0.0
            if taskui.button_held():
                self._held_cost = self._preview_cost


class Proposes(PreviewInTurns):
    """For such a dialog, before Panel among its bases. The dialog has

      self._solid     a TestSolid (None: it keeps what it asks with by itself)
      _picks()        what is picked, as something that can be compared
      _proposal()     a generator: asks one body at each step, returns what it found
      _proposed(found)    shows it

    and calls _propose_anew() at each change, _proposal_waits() before its timer takes a change in, _propose()
    when it does."""

    _solid = None
    _to_propose = False  # a change waits whose operation is not worked out yet
    _question = None
    _asked_again = False
    _others = None  # the step, what it does in other bodies and what hangs on them, being worked out (_in_turns)
    _others_due = False

    def _made_of(self):
        """All the new solid is made of (it does not depend on the operation)."""
        values = {k: v for k, v in self.options.items() if k not in ("operation", "into", "bodies")}
        return self._picks(), values

    def _propose_anew(self):
        self._to_propose, self._question = True, None
        self._asked_again, self._took = False, 0.0
        self._others, self._others_due = None, True
        self._whole_ends(shown=False)
        if self._solid is not None:
            self._solid.close()

    def _ask(self):
        if self._solid is not None:
            self._solid.start()
        self._question = _Question(self)
        return self._question

    def _propose(self):
        """The operation for the change that waits: what is still to be asked is asked now. Once for each change (a
        value held at the largest that works keeps the operation of the value typed)."""
        if not self._to_propose:
            return
        question = self._question
        if question is None or not question.holds(self):
            question = self._ask()
        self._to_propose, self._question = False, None
        self._proposed(question.finish())

    def _proposal_waits(self):
        """Asked by the preview's timer before a change is taken in: True while bodies are left to ask. That goes on
        in the next turn, which comes back here."""
        if not self._in_tick or not self._to_propose:
            return False
        if taskui.button_held() and not self._slow():
            return False  # (a preview quick enough to follow the drag: the next move would drop the question each time)
        began = time.perf_counter()
        question = self._question
        if question is None or not question.holds(self):
            if question is not None:
                if self._asked_again:
                    return False  # (something changes the design all the time: in one go, _propose)
                self._asked_again = True
            question = self._ask()
            if question.number is None:
                return False
        if question.done:
            return False
        while True:
            done = question.step()
            if time.perf_counter() - began >= AT_ONCE:
                break  # (the preview too in a turn of its own)
            if done:
                return False
        self._come_back()
        return True

    def _others_wait(self):
        """Asked by the preview's timer when a change is taken in, before the design is computed: True while the step,
        what it does in other bodies and what hangs on them are worked out. That goes on in the next turn, which comes
        back here."""
        due, self._others_due = self._others_due, False
        if not self._in_tick or self.target is None or getattr(self, "error", ""):
            # (no target: the picks were cleared, and the step went in between)
            self._others_dropped() if due else self._others_now()
            if not self._in_tick:
                self._whole_ends()  # (OK: the design is computed before anything is drawn)
            return False
        waits = False
        try:
            if due:
                self._others_dropped()
                if self._takes_turns():
                    others = bool(extrude_bodies.followers_of(self.target))
                    waits = others or len(rest_in_turns.waiting(self.doc)) >= rest_in_turns.FEWEST
                if waits:
                    self._picture_stays()  # (also of a body whose step is new)
                    self._whole_begins()
                    self._others = self._in_turns()
            else:
                waits = self._others is not None and self._others_go_on()
        except Exception as exc:  # (the design is computed all the same, at once)
            warn("what it does in other bodies: %s" % exc)
        if waits:
            self._come_back()
        else:
            self._others = None
        return waits

    def _takes_turns(self):
        """The preview is not so quick that all of it fits in one turn."""
        cost = getattr(self, "_preview_cost", None)
        return (cost is None or cost >= AT_ONCE) and not (taskui.button_held() and not self._slow())

    def _in_turns(self, rest=True):
        """All of the preview but the recompute at its end; without the `rest`, what hangs on the step, for OK."""
        if (yield from rest_in_turns.alone(self.doc, self.target)):
            yield
            yield from extrude_bodies.ahead_in_steps(self.target)
            if rest:
                yield from rest_in_turns.ahead(self.doc, self._one_preview, self.target)

    def _others_go_on(self):
        """At least one step more; False once all is done, and quickly: the design is computed in the same turn."""
        began = time.perf_counter()
        for _done in self._others:
            if time.perf_counter() - began >= AT_ONCE:
                return True
        last, self._others = self._others, NO_MORE
        return last is not NO_MORE and time.perf_counter() - began >= AT_ONCE  # (a long one: the design in the next turn)

    def _others_dropped(self):
        self._others = None
        self._whole_ends(shown=False)

    def _others_now(self, words=""):
        """OK, before it computes the design: what is being worked out is brought to its end. Dropped, a body half cut would
        be cut a second time, by its step. With `words` (_built_at_ok) a change nothing was begun for is computed too; False:
        the person stopped that."""
        others, self._others = self._others, None
        due, self._others_due = self._others_due, False
        if words and self.target is not None and (due or others is None and self._stopped()):
            return self._built_at_ok(words, self._in_turns(rest=False))
        try:
            if others is not None and self.target is not None and not getattr(self, "error", ""):
                piecewise.finish(others)
                preview.recompute(self.doc)
        except Exception as exc:  # (the design is computed all the same)
            warn("what it does in other bodies: %s" % exc)
        finally:
            self._whole_ends()
        return True

    def _come_back(self):
        # (before what follows a change of the design: that is not whole yet)
        turns.soon(self._goes_on, key=(self, "preview"), first=True, shows=True, doc=self.doc.Name)

    def _goes_on(self):
        if not self._closed and not self._timer.isActive() and self._preview_goes_on():  # (else a change came)
            self._tick()

    def _preview_goes_on(self):
        return self._question is not None or self._others is not None

    def _tick(self):
        if self.dirty and extrude_bodies.lead_kind(self.target) and self._takes_turns():
            self._picture_stays()
        super()._tick()
        if self._others is None:
            extrude_bodies.forget_ahead()
            self._whole_ends(shown=not (self.dirty or self._preview_goes_on()))  # (dirty: it waits for the mouse to rest)

    def cleanup(self):
        extrude_bodies.forget_ahead()  # (closed between two turns)
        super().cleanup()
