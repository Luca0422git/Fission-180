# SPDX-License-Identifier: LGPL-2.1-or-later
"""boolean_guard.run in pieces, in real FreeCAD without a window: run by
Fission180Tests/unit/test_boolean_pieces_freecad.py. Each check prints "boolean pieces OK|BAD <what>", the last line
"boolean pieces done <n> checks, <m> bad".

A dialog takes a boolean and the look at its answer in small steps, so that the window lives (2026-12-30: 0.4 s of
looking came on top of the boolean in one block). Whatever is done between two steps, the answer is the one run() gives:
taken step by step, two at once, and after one that was dropped half way. Between two steps there is never more than one
of the calls that take long."""

import traceback

import FreeCAD as App
import Part

from fission180 import boolean_guard, mass_exact, shape_checks
from fission180.piecewise import in_pieces

V = App.Vector
CHECKS = []
LONG = ((boolean_guard, ("_volumes", "_lost")), (shape_checks, ("is_valid",)), (mass_exact, ("volume",)))


def _print(ok, what):
    CHECKS.append(bool(ok))
    print("boolean pieces %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _copies(cube):
    """Six copies of a cube, a little aside: the faces of each lie on faces of others."""
    found = []
    for way in ((0.2, 0, 0), (-0.2, 0, 0), (0, 0.2, 0), (0, -0.2, 0), (0, 0, 0.2), (0, 0, -0.2)):
        copy = cube.copy()
        copy.translate(V(*way))
        found.append(copy)
    return found


def _egg():
    """A free-form body: an egg of splines, turned."""
    curve = Part.BSplineCurve()
    curve.interpolate([V(0, 0, -12), V(8, 0, -4), V(6, 0, 6), V(0, 0, 11)])
    wire = Part.Wire([curve.toShape(), Part.makeLine(V(0, 0, 11), V(0, 0, -12))])
    solid = Part.Solid(Part.Face(wire).revolve(V(0, 0, 0), V(0, 0, 1), 360))
    solid.fix(1e-7, 1e-7, 1e-7)
    return solid if solid.Volume > 0 else solid.reversed()


def _cases():
    """[(what, target, tools, operation)]"""
    plate = Part.makeBox(60, 40, 6)
    pins = [Part.makeCylinder(2, 20, V(8 + 11 * i, 10 + 20 * (i % 2), -5)) for i in range(5)]
    cube = Part.makeBox(10, 10, 10)
    egg, box = _egg(), Part.makeBox(30, 30, 30, V(2, -15, -15))
    combs = [Part.makeBox(1, 50, 20, V(3 * i + 1, -5, -5)) for i in range(19)]
    found = []
    for operation in boolean_guard.OPERATIONS:
        found.append(("a plate and five pins", plate, pins, operation))
        found.append(("a cube and six copies beside it", cube, _copies(cube), operation))
        found.append(("a free-form egg and a box", egg, [box], operation))
        found.append(("two bodies apart", cube, [Part.makeBox(5, 5, 5, V(50, 0, 0))], operation))
    found.append(("a plate cut into many pieces", plate, combs, "cut"))
    return found


def _told(result):
    return "%d solids, %d faces" % (len(result.Solids), len(result.Faces)), result.exportBrepToString()


def _answer(work):
    """What `work()` gives, to compare: the shape to its last digit, or the refusal."""
    try:
        return _told(work())
    except Exception as exc:
        return type(exc).__name__, str(exc)


def _ended(pieces):
    """(ended, what it gave) after one more step of `pieces`."""
    try:
        next(pieces)
        return False, None
    except StopIteration as end:
        return True, _told(end.value)
    except Exception as exc:
        return True, (type(exc).__name__, str(exc))


def _through(pieces):
    steps, ended, answer = 0, False, None
    while not ended:
        ended, answer = _ended(pieces)
        steps += 1
    return steps, answer


def the_same_answers():
    cases = _cases()
    whole = [_answer(lambda: boolean_guard.run(base, tools, how)) for _what, base, tools, how in cases]
    for (what, base, tools, how), wanted in zip(cases, whole):
        steps, answer = _through(boolean_guard.run.pieces(base, tools, how))
        _print(answer == wanted and steps > 5, "%s, %s: the same in %d steps (%s)" % (what, how, steps, answer[0]))
    # two at a time, a step of one, a step of the other
    differ = []
    for k in range(len(cases) - 1):
        pair = [boolean_guard.run.pieces(base, tools, how) for _what, base, tools, how in cases[k : k + 2]]
        answers = [None, None]
        while None in answers:
            for i in (0, 1):
                if answers[i] is None:
                    ended, answer = _ended(pair[i])
                    answers[i] = answer if ended else None
        differ += [cases[k + i][0] for i in (0, 1) if answers[i] != whole[k + i]]
    _print(not differ, "two at once: each as alone %s" % differ)


def dropped_half_way():
    """At every step of a join: dropped there, the bodies are as they were, and the next one comes out right."""
    cube = Part.makeBox(10, 10, 10)
    tools = _copies(cube)
    before = [shape.exportBrepToString() for shape in [cube] + tools]
    wanted, counts = _answer(lambda: boolean_guard.run(cube, tools, "join")), dict(boolean_guard._COUNTS)
    steps, _same = _through(boolean_guard.run.pieces(cube, tools, "join"))
    counts = dict(boolean_guard._COUNTS)
    for stop in range(steps):
        pieces = boolean_guard.run.pieces(cube, tools, "join")
        for _k in range(stop):
            next(pieces)
        pieces.close()
    _print(boolean_guard._COUNTS == counts, "dropped at each of %d steps: nothing counted" % steps)
    _print(before == [shape.exportBrepToString() for shape in [cube] + tools], "... the bodies as they were")
    _print(_answer(lambda: boolean_guard.run(cube, tools, "join")) == wanted, "... and the next one right")


def one_long_call_at_a_time():
    """Counted, not timed: the booleans, volumes and checks between two steps."""
    calls, kept = [], []

    def noted(place, name):
        real = getattr(place, name)
        kept.append((place, name, real))
        setattr(place, name, lambda *args, **options: calls.append(name) or real(*args, **options))

    class Counted:
        """A body whose booleans are counted."""

        def __init__(self, shape):
            self._shape = shape

        def __getattr__(self, name):
            found = getattr(self._shape, name)
            if name not in ("cut", "fuse", "common"):
                return found

            def do(*args):
                calls.append(name)
                return Counted(found(*args))

            return do

    do = boolean_guard._do

    @in_pieces
    def booleans(*args):
        """_do, each of its steps counted as the one boolean it is (that it is one: Counted)."""
        pieces = do.pieces(*args)
        while True:
            calls.append("boolean")
            try:
                next(pieces)
            except StopIteration as end:
                return end.value
            yield

    for place, names in LONG:
        for name in names:
            noted(place, name)
    boolean_guard._do = booleans
    try:
        for what, base, tools, how in _cases():
            most, all_of_them = 0, 0
            pieces = do.pieces(Counted(base), tools, how, 0.0, True)
            looks = boolean_guard.run.pieces(base, tools, how)
            for work in (pieces, looks):
                ended = False
                while not ended:
                    del calls[:]
                    try:
                        next(work)
                    except Exception:  # (the end, a refusal, or a target cut away whole: a "Null shape")
                        ended = True
                    most, all_of_them = max(most, len(calls)), all_of_them + len(calls)
            _print(
                most == 1 and all_of_them > 3,
                "%s, %s: %d long calls, at most %d in a step" % (what, how, all_of_them, most),
            )
    finally:
        boolean_guard._do = do
        for place, name, real in kept:
            setattr(place, name, real)


def main():
    for case in (the_same_answers, dropped_half_way, one_long_call_at_a_time):
        try:
            case()
        except Exception as exc:
            traceback.print_exc()
            _print(False, "%s raised %s" % (case.__name__, exc))
    print("boolean pieces done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
