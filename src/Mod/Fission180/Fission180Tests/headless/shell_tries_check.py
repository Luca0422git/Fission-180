# SPDX-License-Identifier: LGPL-2.1-or-later
"""A wall that does not fit is not worked out twice, and a try can be made in a program beside this one, where it can be
stopped (tries_outside.py). Run by Fission180Tests/unit/test_shell_tries_freecad.py. Counts calls, not seconds: each
check prints "shell tries OK|BAD <what>", the last line "shell tries done <n> checks, <m> bad"."""

import contextlib
import os
import time

import FreeCAD as App
import Part

V = App.Vector
CHECKS = []


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("shell tries %s %s" % ("OK" if ok else "BAD", what), flush=True)


@contextlib.contextmanager
def counted(module, name):
    calls, real = [], getattr(module, name)

    def count(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    setattr(module, name, count)
    try:
        yield calls
    finally:
        setattr(module, name, real)


def _top(shape):
    return "Face%d" % (1 + max(range(len(shape.Faces)), key=lambda i: shape.Faces[i].CenterOfMass.z))


def refusals():
    """Asked again, for its reason or when a search has ended, a refused wall needs no more tries than the reason does."""
    from fission180 import shelling

    box = Part.makeBox(40, 30, 10)
    names, options = [_top(box)], {"inside": 50.0}

    def said(explain):
        try:
            shelling.trial(box, names, options, explain=explain)
        except shelling.ShellError as exc:
            return str(exc)
        return "built"

    with counted(shelling, "_cut_walls") as tries:
        first = said(False)
        _print(len(tries) == 1 and "50 mm inside wall" in first, "refused after one try (%d: %s)" % (len(tries), first))
        said(False)
        _print(len(tries) == 1, "asked again: no try (%d)" % (len(tries) - 1))
        reason = said(True)
        looked = len(tries) - 1
        _print(looked <= 2, "its reason: %d more tries, not the wall once more" % looked)
        _print(said(True) == reason and len(tries) == 1 + looked, "the reason again: no try")
        same = Part.makeBox(40, 30, 10)
        try:
            shelling.trial(same, names, options, explain=False)
        except shelling.ShellError:
            pass
        _print(len(tries) == 2 + looked, "another part of the same size is tried")


def boxes():
    """The box of walls whose exact one OpenCASCADE cannot tell is looked for once."""
    from fission180 import shelling

    class Walls:
        BoundBox, asked = App.BoundBox(0, 0, 0, 1, 2, 3), 0

        def isSame(self, other):
            return other is self

        def optimalBoundingBox(self, *_how):
            Walls.asked += 1
            raise RuntimeError("Unable to calculate normal")

    shelling._BOXES[:] = []
    walls = Walls()
    found = [shelling._box(walls) for _ in range(5)]
    _print(Walls.asked == 1, "the exact box asked for %d times" % Walls.asked)
    _print(all(b.ZMax == 3 for b in found), "and FreeCAD's own taken")
    shelling._BOXES[:] = []


def ends():
    """The two ends of a body are looked for once, however many walls are tried, and are the right ones."""
    from fission180 import shell_between

    square = Part.makePolygon([V(0, 0, 0), V(20, 0, 0), V(20, 20, 0), V(0, 20, 0), V(0, 0, 0)])
    round_ = Part.Wire([Part.makeCircle(6, V(10, 10, 30), V(0, 0, 1), a, a + 90) for a in (225, 315, 45, 135)])
    duct = Part.makeLoft([Part.Wire(square), round_], True).Solids[0]
    comb = Part.makeBox(60, 10, 10)
    for k in range(14):
        comb = comb.cut(Part.makeBox(2, 10, 5, V(3 + 4 * k, 0, 5)))
    comb = comb.Solids[0]
    for name, part, length in (("a duct", duct, 30.0), ("a comb", comb, 10.0)):
        with counted(shell_between, "_find_ends") as looks:
            answers = [shell_between._ends(part) for _ in range(6)]
        _print(len(looks) == 1, "%s: its ends looked for %d times" % (name, len(looks)))
        found = answers[-1]
        ok = found is not None and abs(found[3] - length) < 1e-9
        _print(ok, "%s: its ends are %s apart" % (name, found and found[3]))
    ball = Part.makeSphere(5).Solids[0]
    _print(shell_between._ends(ball) is None and shell_between._ends(ball) is None, "a ball has none")
    _print(shell_between._ends(duct)[3] == 30.0, "the duct again, after another part")


def _wait(question):
    until = time.monotonic() + 600  # (against a hang of the check itself)
    while question.answer() is None and time.monotonic() < until:
        time.sleep(0.01)  # (the pace of looking, as the dialog's)
    return question.answer()


def ends_at_once(_shapes):
    os._exit(3)


def never_ends(_shapes):
    while True:
        pass


def outside():
    from fission180 import shelling, tries_outside

    if tries_outside.warm() is None:
        _print(False, "no command-line FreeCAD found beside this one")
        return
    box = Part.makeBox(40, 30, 10)
    top, here = [_top(box)], "Fission180Tests.headless.shell_tries_check"
    for wall in (3.0, 50.0, 9.99, 10.0):
        options = shelling.with_defaults({"inside": wall})
        try:
            shelling.trial(box, top, options)
            mine = True, ""
        except shelling.ShellError as exc:
            mine = False, str(exc)
        found = _wait(tries_outside.ask("fission180.shelling", "looked_into", [box], [[top], options]))
        _print(found is not None and (found.fits, found.why) == mine, "%g mm: the same answer there (%s)" % (wall, mine))
        if not mine[0]:
            said = shelling.refusal(box, top, options)
            found = _wait(tries_outside.ask("fission180.shelling", "look_into", [box], [[top], options, said]))
            _print((found.fits, found.why) == mine, "%g mm: and the same reason for the refusal" % wall)
    _print(tries_outside.STATE["programs"] == 1, "one program for all (%d)" % tries_outside.STATE["programs"])

    question = tries_outside.ask(here, "never_ends", [box], [])
    process = tries_outside._NOW["program"].process
    question.drop()
    _print(process.poll() is not None, "dropped: its program has ended")
    found = _wait(tries_outside.ask(here, "ends_at_once", [box], []))
    _print(found.fits is False, "a size OpenCASCADE crashes on does not fit (%s)" % (found,))
    options = shelling.with_defaults({"inside": 3.0})
    found = _wait(tries_outside.ask("fission180.shelling", "fits", [box], [[top], options]))
    _print(found.fits is True, "and the next one is answered")
    tries_outside.LIMIT_S[0], kept = 0.3, tries_outside.LIMIT_S[0]
    found = _wait(tries_outside.ask(here, "never_ends", [box], []))
    tries_outside.LIMIT_S[0] = kept
    _print(found.fits is False and tries_outside.STATE["too_long"] == 1, "nor does one it never comes back from")
    question = tries_outside.ask("fission180.shelling", "fits", [box], [[top], options])
    tries_outside._NOW["program"].process.kill()
    found = _wait(question)
    _print(found.fits is None, "ended from outside: it has to be tried here (%s)" % (found,))
    tries_outside.close()
    _print(tries_outside._NOW["program"] is None, "closed")


def main():
    for part in (refusals, boxes, ends, outside):
        try:
            part()
        except Exception as exc:
            _print(False, "%s stopped: %s: %s" % (part.__name__, type(exc).__name__, exc))
    print("shell tries done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
