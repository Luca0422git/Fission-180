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


def _rod(slot=0.0, flat=None, radius=8):
    """A round rod (30 long) with a slot of that width across its upper end, or cut flat there."""
    rod = Part.makeCylinder(radius, 30)
    if flat is not None:
        return rod.cut(Part.makeBox(20, 20, 10, V(-10, flat, 20))).Solids[0]
    return rod.cut(Part.makeBox(20, slot, 10, V(-10, -slot / 2.0, 20))).Solids[0]


def _cone():
    """A cone (8 to 4, 20 high), its upper half cut half way: OpenCASCADE never comes back from its 2 mm inside wall."""
    return Part.makeCone(8, 4, 20).cut(Part.makeBox(20, 20, 20, V(-10, 0, 10))).Solids[0]


def _wall(part, names, way, thick):
    from fission180 import shelling

    options = shelling.with_defaults({"direction": way, way: thick})
    try:
        return shelling.trial(part, names, options, explain=False)
    except shelling.ShellError as exc:
        return str(exc)


def _in_picture(shape):
    """What the triangles of `shape` hold (its picture, a 3MF), as a share of its volume."""
    corners, triangles = shape.copy().tessellate(0.01)
    held = sum(corners[a].dot(corners[b].cross(corners[c])) for a, b, c in triangles) / 6.0
    return held / shape.Volume


def _risky(work):
    from fission180 import tries_outside

    here = "Fission180Tests.headless.shell_tries_check"
    return tries_outside.vetted(work, [here, work, [Part.makeBox(1, 1, 1)], []], lambda: "made here")


def comes_back(_shapes):
    pass


def one_way_ends(_shapes, how):
    """A try with two ways: the first ends its program (or never ends), the other says why it does not fit."""
    from fission180 import tries_outside

    try:
        tries_outside.vetted("first way: " + how, None, lambda: globals()[how](None))
    except tries_outside.Fatal:
        raise ValueError("the other way does not fit either")


def vetted():
    """A call OpenCASCADE may crash on is made in the program beside this one first, and here only if it came back."""
    from fission180 import tries_outside

    tries_outside.close()
    if tries_outside.warm() is None:
        _print(False, "no command-line FreeCAD found beside this one")
        return
    state, here = tries_outside.STATE, "Fission180Tests.headless.shell_tries_check"
    box, kept = Part.makeBox(1, 1, 1), tries_outside.RISK_S[0]

    def fatal(work):
        try:
            return _risky(work) != "made here"
        except tries_outside.Fatal:
            return True

    try:
        asked = state["asked"]
        _print(not fatal("comes_back") and state["asked"] == asked + 1, "a call that comes back there is made here")
        _print(not fatal("comes_back") and state["asked"] == asked + 1, "again: not asked there once more")
        _print(fatal("ends_at_once"), "a call that ends the program there is not made here")
        asked = state["asked"]
        _print(fatal("ends_at_once") and state["asked"] == asked, "again: known")
        tries_outside.RISK_S[0] = 0.3
        late = state["too_long"]
        _print(fatal("never_ends") and state["too_long"] == late + 1, "nor one that never comes back")
        for how in ("ends_at_once", "never_ends"):
            again = state["again"]
            found = _wait(tries_outside.ask(here, "one_way_ends", [box], [how]))
            ok = found.fits is False and found.why == "the other way does not fit either"
            _print(ok and state["again"] == again + 1, "a try with two ways, the first %s: the other's answer" % how)
    finally:
        tries_outside.RISK_S[0] = kept


def two_boxes(shapes, how):
    """What brought() has made there."""
    if how:
        globals()[how](None)
        raise ValueError("no such luck")
    return shapes[0].fuse(Part.makeBox(1, 1, 1, V(0.5, 0.5, 0.5)))


def brought():
    """The shape itself comes from the program beside this one while a dialog waits, and is the one made here."""
    from fission180 import surface_geom, tries_outside

    tries_outside.close()
    if tries_outside.warm() is None:
        _print(False, "no command-line FreeCAD found beside this one")
        return
    state, here = tries_outside.STATE, "Fission180Tests.headless.shell_tries_check"
    box = Part.makeBox(1, 1, 1)

    def waited(work):
        """(what work() gave once all it asked for was heard, how often it was asked)"""
        for times in range(5):
            with tries_outside.no_wait() as asked:
                try:
                    return work(), times
                except Exception as exc:
                    return "%s: %s" % (type(exc).__name__, exc), times
            tries_outside.heard(asked[-1][0], _wait(asked[-1][1]))
        return "never", times

    def ask(how="", key="boxes"):
        return lambda: tries_outside.made(key + how, [here, "two_boxes", [box], [how]])

    asked = state["asked"]
    _print(ask()() is None and state["asked"] == asked, "no dialog waits: not asked, it is made here")
    found, times = waited(ask())
    want = two_boxes([box], "")
    ok = times == 1 and found.isValid() and found.Volume == want.Volume and len(found.Faces) == len(want.Faces)
    _print(ok, "made there: the same shape (%s after %d)" % (getattr(found, "Volume", found), times))
    _print(ok and found.ElementMap.keys() == want.ElementMap.keys(), "with the names of its faces and edges")
    _print(waited(ask())[1] == 0 and ask()() is not None and state["asked"] == asked + 1, "kept: not asked once more")
    found, times = waited(ask("comes_back"))
    _print((found, times) == ("NotMade: no such luck", 1), "refused there: its words (%s)" % found)
    _print(waited(ask("comes_back")) == (found, 0), "again: known")
    found, times = waited(ask("ends_at_once"))
    _print(found.startswith("Fatal") and times == 1, "a crash there is none here (%s)" % found)
    for n in range(tries_outside.KEPT):
        waited(ask(key="more %d" % n))
    _print(len(tries_outside._MADE) == tries_outside.KEPT, "%d are kept" % len(tries_outside._MADE))
    _print(waited(ask("comes_back")) == ("NotMade: no such luck", 1), "a forgotten refusal is no crash: asked again")
    tries_outside.heard("a call", tries_outside.Answer(False, "why", 0.0))
    kept = "a call" not in tries_outside._MADE and tries_outside._FATE["a call"] is False
    _print(kept, "a call that is only vetted is not among them")
    files = [name for name in os.listdir(tries_outside._NOW["program"].folder) if name.startswith("made")]
    _print(not files, "no file is left of them (%s)" % files)

    cone = Part.makeCone(12, 8, 15)
    faces = [f for f in cone.Faces if f.CenterOfMass.z > 1]
    want = surface_geom.thicken(faces, 2.0, "one_side", "rounded")
    with counted(surface_geom, "_round_corners") as rounded:
        found, times = waited(lambda: surface_geom.thicken(faces, 2.0, "one_side", "rounded"))
        _print(times == 1 and not rounded, "a rounded Thicken: its corners are never rounded here (%d)" % len(rounded))
    same = [a.Point == b.Point for a, b in zip(found.Vertexes, want.Vertexes)]
    ok = found.Volume == want.Volume and len(found.Faces) == len(want.Faces) and all(same)
    _print(ok, "and it is the one made here (%r, %r)" % (found.Volume, want.Volume))

    kept, surface_geom._ROUNDED = surface_geom._ROUNDED, ()
    try:
        box = Part.makeBox(30, 20, 10)
        flat = [f for f in box.Faces if f.normalAt(0, 0).dot(V(1, 1, 1)) > 0]
        asked = state["asked"]
        found, times = waited(lambda: surface_geom.thicken(flat, 2.0, "one_side", "rounded"))
    finally:
        surface_geom._ROUNDED = kept
    ok = "could not be rounded" in found and not times and state["asked"] == asked
    _print(ok, "a few flat faces: quick enough to be made here (%s)" % found)


def _left(part, inside, made):
    """Is `made` the part without `inside`?"""
    return not isinstance(made, str) and made.isValid() and abs(made.Volume - part.Volume + inside.Volume) < 1e-3


def crashes():
    """OpenCASCADE crashes on the sharp wall of a rod with a slot, and never comes back from a cone's (both took FreeCAD
    with them): this program goes on, and makes them piece by piece (shell_cells), here and in a search's try."""
    from fission180 import shelling, tries_outside

    slotted, cone = _rod(slot=4.0), _cone()
    inside = Part.makeCylinder(4.5, 13, V(0, 0, 3.5))  # (below the slot; beside it the walls fill the rod)
    _print(_left(slotted, inside, _wall(slotted, [_top(slotted)], "inside", 3.5)),
           "a slotted rod, a wall OpenCASCADE crashes on: this program is here, and the wall is right")
    thin = _wall(slotted, [_top(slotted)], "inside", 1.0)
    _print(not isinstance(thin, str) and abs(_in_picture(thin) - 1) < 2e-3, "its 1 mm wall is made as before")
    tries_outside.RISK_S[0], kept = 2.0, tries_outside.RISK_S[0]  # (the time limit of its own; the others take 0.1 s)
    try:
        lean = 2.0 * 1.04**0.5  # (the wall of a side that leans 1 in 5, measured level)
        inside = Part.makeCone(7.6 - lean, 4.0 - lean, 18, V(0, 0, 2)).cut(Part.makeBox(20, 20, 20, V(-10, -2, 8)))
        _print(_left(cone, inside, _wall(cone, [_top(cone)], "inside", 2.0)),
               "a cone's wall it never comes back from: this program goes on, and the wall is right")
        tries_outside._FATE.clear()  # (as if nobody had tried: now the search's own try ends on it)
        for name, part, wall in (("rod", slotted, 3.5), ("cone", cone, 2.0)):
            options = shelling.with_defaults({"inside": wall})
            found = _wait(tries_outside.ask("fission180.shelling", "fits", [part], [[[_top(part)]], options]))
            _print(found.fits is True, "a search's try of the %s: it fits (%s)" % (name, found.why))
    finally:
        tries_outside.RISK_S[0] = kept
    tries_outside.close()


def torn():
    """A wall whose edges end beside a corner is not taken, however valid: half of it was missing from its picture."""
    from fission180 import shelling

    for name, part in (("a rod cut half way", _rod(flat=0.0, radius=4)), ("a cone cut half way", _cone())):
        top = [part.getElement(_top(part))]
        cut, chosen = shelling._split_curved(part, top, shelling.SPLITS[1])
        made = shelling._split_wall(cut, chosen, 0.5, 2)
        whole = abs(_in_picture(made) - 1) < 2e-3
        _print(shelling._torn_corner(made) != whole, "%s: torn (%s) is what its picture lacks" % (name, not whole))
        said = _wall(part, [_top(part)], "outside", 0.5)
        _print(isinstance(said, str) or abs(_in_picture(said) - 1) < 2e-3, "%s: no torn wall is made" % name)
    part = _rod(flat=2.0)
    made = _wall(part, [_top(part)], "outside", 1.0)
    ok = not isinstance(made, str) and not shelling._torn_corner(made) and abs(_in_picture(made) - 1) < 2e-3
    _print(ok, "a rod cut beside its middle: its wall is whole, and made as before")


def inside_out():
    """A wall just thicker than half a round pipe's radius turns the inside out. Its triangles never came to an end."""
    from fission180 import shelling

    pipe = Part.makeTorus(12, 4).cut(Part.makeBox(60, 60, 30, V(-30, -30, 0))).Solids[0]

    drawn = []

    def not_drawn(shape):
        drawn.append(shape)
        raise ValueError("its triangles are not made here")

    real, shelling._drawn_box = shelling._drawn_box, not_drawn
    try:
        answers = [_wall(pipe, [_top(pipe)], "inside", thick) for thick in (4.0001, 4.001, 4.1)]
    finally:
        shelling._drawn_box = real
    _print(all(isinstance(a, str) for a in answers), "half a ring, a wall thicker than its pipe: refused")
    _print(not drawn, "without asking for its triangles (%d)" % len(drawn))
    _print(not isinstance(_wall(pipe, [_top(pipe)], "inside", 3.9), str), "3.9 mm of 4 fits")


def main():
    for part in (refusals, boxes, ends, outside, vetted, brought, crashes, torn, inside_out):
        try:
            part()
        except Exception as exc:
            _print(False, "%s stopped: %s: %s" % (part.__name__, type(exc).__name__, exc))
    print("shell tries done %d checks, %d bad" % (len(CHECKS), CHECKS.count(False)), flush=True)
