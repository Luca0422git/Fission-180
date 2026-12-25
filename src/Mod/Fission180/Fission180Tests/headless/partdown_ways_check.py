# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Partdown design brought into a design that has work in it, in FreeCAD without a window. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown ways done <n>".

- cancelled or failed at any of its steps: the design is as it was, also its undo list, and nothing is left open
- cancelled while a line builds a larger copy of another part (its gap): it stops there, and that is no failed line
- one undo step: Undo takes all of it out, Redo brings it back
- twice into the same design: two components that do not know each other
- the AI's call stopped on the way: no new design is left behind, the open one is in front again"""

import FreeCAD as App

from Fission180Tests.headless.partdown_build_check import _checks, say
from Fission180Tests.headless.partdown_calls import FILES, PIN, PIN_MM3, TRAY_MM3


class Trouble(Exception):
    pass


def with_work():
    """A design with a box of its own."""
    from fission180 import components

    doc = App.newDocument("work")
    doc.UndoMode = 1
    doc.openTransaction("Box")
    part = components.new_component(doc, "Mine")
    body = components.new_body_in(doc, part)
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    doc.recompute()
    doc.commitTransaction()
    return doc


def looks(doc):
    """All that has to be as it was."""
    objects = sorted((o.Name, o.Label, str(getattr(o, "Placement", "")), sorted(p.Name for p in o.InList)) for o in doc.Objects)
    shapes = sorted(round(o.Shape.Volume, 9) for o in doc.Objects if o.TypeId == "PartDesign::Body")
    return objects, shapes, list(doc.UndoNames), list(doc.RedoNames), App.getActiveTransaction()


def volumes(doc):
    from fission180 import bodies

    return sorted(round(b.Shape.Volume, 4) for b in bodies.solid_bodies(doc))


def bring(doc, texts, tell=None):
    from fission180 import transactions
    from fission180.partdown import intake

    source, result = intake.look(texts)
    with transactions.undo_step(doc, "Insert Partdown design"):
        return intake.build(doc, source, result, insert=True, tell=tell)


def given_up():
    from fission180.partdown import design

    doc = with_work()
    before = looks(doc)
    seen = []

    def count(_text, done, of):
        seen.append((done, of))
        return True

    bring(doc, FILES, count)
    steps = len(seen)
    way = [d for d, _of in seen]
    say(way == list(range(1, steps + 1)) and seen[-1][1] - 1 <= steps <= seen[-1][1], "it says how far it is (%d steps)" % steps)
    doc.undo()
    doc.recompute()
    say(volumes(doc) == before[1], "undo takes all of it out")
    doc.redo()
    doc.recompute()
    say(volumes(doc) == sorted(before[1] + [round(TRAY_MM3, 4), round(PIN_MM3, 4)]), "redo brings all of it back")
    doc.undo()
    doc.recompute()
    App.closeDocument(doc.Name)
    for how in ("cancelled", "failed"):
        for at in range(1, steps + 1):
            doc = with_work()
            before = looks(doc)
            left = [at]

            def stop(_text, _done, _of, left=left, how=how):
                left[0] -= 1
                if left[0] == 0 and how == "failed":
                    raise Trouble("on purpose")
                return left[0] > 0

            try:
                bring(doc, FILES, stop)
                raised = "nothing"
            except (design.Cancelled, Trouble) as exc:
                raised = type(exc).__name__
            doc.recompute()
            now = looks(doc)
            what = "%s at step %d of %d: the design is as it was" % (how, at, steps)
            say(raised == {"cancelled": "Cancelled", "failed": "Trouble"}[how] and now == before,
                what if now == before else "%s: %s" % (what, [n for n in now[0] if n not in before[0]][:4] or now[2:]))  # fmt: skip
            App.closeDocument(doc.Name)


# a line that builds the steps of another part again, larger all round (its curved walls cannot be moved together)
GAP = {
    "sign.part": """partdown 2
part "Sign" {
  sketch front on xz(-2) {
    plate = rect(30, 26, center: [0, 15])
    notch = spline([[4, 30], [6, 23], [9, 21], [12, 23], [14, 30]])
    board_face = plate - notch
  }
  board = extrude(front, 2, down: true)
}
""",
    "stand.part": """partdown 2
part "Stand" {
  sketch face on xy { block = rect(60, 40) }
  stand = extrude(face, 8)
  room = cut(import: "sign.part", gap: 0.2)
}
""",
}


def given_up_in_a_line():
    from fission180.partdown import build, design

    def go(stop):
        """(what was raised, how often it asked, how it left the design, what it logged)"""
        doc, asked, logged, real = with_work(), [], [], build.log
        before = looks(doc)

        def tell(text, _done, _of):
            asked.append(text)
            return stop is None or len(asked) != stop  # (False once: whoever goes on after it has not listened)

        build.log = logged.append
        try:
            bring(doc, GAP, tell)
            raised = "nothing"
        except design.Cancelled:
            raised = "Cancelled"
        finally:
            build.log = real
        doc.recompute()
        same = looks(doc) == before
        App.closeDocument(doc.Name)
        return raised, asked, same, logged

    raised, every, _same, logged = go(None)
    inside = [i for i, text in enumerate(every, start=1) if "larger by" in text]
    say(raised == "nothing" and len(inside) >= 2 and not logged, "a line builds a larger copy (%s) %s" % (inside, logged[:1]))
    for at in range(1, len(every) + 1):
        raised, asked, same, logged = go(at)
        say(raised == "Cancelled" and len(asked) == at and same and not logged,
            "cancelled at %d of %d (%s): %s, asked %d times, %s" % (at, len(every), every[at - 1], raised, len(asked), logged[:1]))  # fmt: skip


def twice():
    from fission180 import bodies

    doc = with_work()
    own = volumes(doc)
    first, second = bring(doc, FILES)[1], bring(doc, FILES)[1]
    say(len(first) == len(second) == 1 and first != second, "each one a component of its own")
    say(volumes(doc) == sorted(own + 2 * [round(TRAY_MM3, 4), round(PIN_MM3, 4)]), "both of them whole")
    top = doc.getObject(second[0])
    top.Placement = App.Placement(App.Vector(100, 0, 0), App.Rotation())
    doc.recompute()
    boxes = sorted((round(bodies.global_shape(b).BoundBox.Center.x, 3) for b in bodies.solid_bodies(doc)), key=abs)
    say(boxes[-2:] == [100.0, 100.0] and boxes[:2] == [0.0, 0.0], "moved as one, the first stays (%s)" % boxes)
    App.closeDocument(doc.Name)


def alone():
    """A single part needs no component around it."""
    doc = with_work()
    made = bring(doc, {"pin.part": PIN})[1]
    say(len(made) == 1 and doc.getObject(made[0]).Label == "Pin", "a single part is its own component")
    App.closeDocument(doc.Name)


def stopped():
    from fission180.ai import headless, progress
    from fission180.ai.actions import partdown_actions

    host = headless.HeadlessHost()
    doc = with_work()
    before = looks(doc)
    real = partdown_actions.progress.step
    for insert in (False, True):
        for at in (1, 4, 7):
            left = [at]

            def step(what=None, done=None, total=None, left=left):
                left[0] -= 1
                if left[0] == 0:
                    raise progress.Stopped("the test")
                real(what, done, total)

            App.setActiveDocument(doc.Name)
            partdown_actions.progress.step = step
            try:
                answer = headless.call("import_partdown", {"files": FILES, "insert": insert}, host)
            finally:
                partdown_actions.progress.step = real
            what = "the AI's call stopped at %d, %s" % (at, "into the open design" if insert else "a new design")
            say(answer["is_error"] and "Nothing was changed" in answer["text"], "%s: %s" % (what, answer["text"][:90]))
            say(list(App.listDocuments()) == [doc.Name] and App.ActiveDocument is doc and looks(doc) == before,
                "%s: nothing is left" % what)  # fmt: skip
    App.closeDocument(doc.Name)


def main():
    import traceback

    for check in (given_up, given_up_in_a_line, twice, alone, stopped):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-900:]))
    print("\npartdown ways done %d" % _checks["n"], flush=True)


if __name__ == "__main__":
    main()
