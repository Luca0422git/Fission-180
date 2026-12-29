# SPDX-License-Identifier: LGPL-2.1-or-later
"""The history marker moves, a step is switched off or gets another name: the timeline keeps its row, only what
looks different is dressed anew, and it looks as a row made from scratch does. (On a large design half of
the buttons were made again and all of them laid out each time a step was opened for edit and closed.)"""
import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t

STEPS = 14
s = {"made": 0}


def setup():
    from fission180 import commands, sketch_ui, timeline_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("RowStays")
    body = commands.ensure_body()
    plane = sketch_ui.origin_planes(body)["XY_Plane"]
    s["steps"] = []
    for n in range(STEPS):
        sketch = sketch_ui.create_sketch(body, (plane, ""))
        h.draw_rectangle(sketch, 12 * n, 0, 12 * n + 10, 10)
        s["steps"].append(sketch.Name)
    App.ActiveDocument.recompute()
    made = timeline_ui._ItemButton.__init__

    def counted(button, *args):
        s["made"] += 1
        made(button, *args)

    timeline_ui._ItemButton.__init__ = counted
    s["init"] = made
    t.tl()


def _row(widget):
    """The row from left to right as a person sees it."""
    seen = []
    for at in range(widget._row.count()):
        one = widget._row.itemAt(at).widget()
        if one is None:
            seen.append("space")
            continue
        said = [one.property(p) for p in ("role", "state", "status", "suppressed", "locked", "selected")]
        icon = getattr(one, "icon", None)
        grey = icon().pixmap(16, 16).toImage() if icon is not None else None
        seen.append((one.objectName(), one.accessibleName(), one.toolTip(), one.isHidden(), said, grey))
    return seen


def _slots(widget):
    return [(w.objectName(), left, right) for w, left, right in widget._slots]


def _change(what, action, kept=True):
    """`action`, then: no button was made (`kept`), and the row is the one made from scratch."""
    widget = t.tl()
    before, s["made"] = {id(b) for b in widget._buttons}, 0
    action()
    widget = t.tl()
    if kept:
        h.check("%s: no button is made again" % what, s["made"] == 0, s["made"])
        h.check("%s: the same buttons stand there" % what, {id(b) for b in widget._buttons} <= before)
    places = [widget._row.itemAt(at).widget() for at in range(widget._row.count())]
    h.check("%s: one marker, in the row" % what, places.count(widget.marker()) == 1)
    seen, slots, x = _row(widget), _slots(widget), widget.marker().x()
    widget._row_plan = None  # (made from scratch)
    widget.refresh(force=True)
    h.check("%s: it looks as a new row does" % what, _row(widget) == seen, (seen, _row(widget)))
    h.check("%s: and takes a drop at the same places" % what, _slots(widget) == slots, (slots, _slots(widget)))
    h.check("%s: the marker stands where it does there" % what, abs(widget.marker().x() - x) <= 1)


def _to(slot):
    """The marker with `slot` steps before it, as a drop of it there does."""
    from fission180 import timeline_core as core
    from fission180 import timeline_ops as ops

    doc = App.ActiveDocument
    tips, before = core.marker_for_slot(ops.timeline(doc), slot)
    ops.roll(doc, tips, before=before)


def marker():
    from fission180 import timeline_ops as ops

    doc = App.ActiveDocument
    _change("the marker before a step", lambda: _to(5))
    _change("the marker further back", lambda: _to(2))
    _change("the marker at the start", lambda: _to(0))
    _change("the marker at the end", lambda: ops.roll_to_end(doc))


def looks():
    from fission180 import timeline_ops as ops

    doc, steps = App.ActiveDocument, s["steps"]
    _change("another name", lambda: ops.rename(doc, steps[3], "Outline"))
    _change("switched off", lambda: ops.suppress_many(doc, [steps[4]], True))
    _change("switched on", lambda: ops.suppress_many(doc, [steps[4]], False))


def groups():
    from fission180 import timeline_ops as ops

    doc, steps = App.ActiveDocument, s["steps"]
    _change("a closed group", lambda: ops.group(doc, steps[6:9], "Three"), kept=False)
    _change("the marker before a closed group", lambda: _to(6))
    _change("the marker in the group (it opens)", lambda: _to(7), kept=False)
    _change("the marker further on in it", lambda: _to(8))
    _change("the marker at the end again", lambda: ops.roll_to_end(doc), kept=False)


def closed_and_opened():
    """A closed group's buttons wait for it to be opened, another design's do not."""
    from fission180 import timeline_ops as ops

    doc, steps, widget = App.ActiveDocument, s["steps"], t.tl()
    _change("a group closed", lambda: ops.group(doc, steps[10:13], "Later"))
    button = widget.button(steps[10])
    h.check("a closed group shows no button of its steps", button is None)
    named = [w.objectName() for w in widget._inner.findChildren(type(widget._buttons[0]))]
    h.check("...nor is one found by the step's name", "Fission180Step_" + steps[10] not in named, named)
    gid = next(i.group for i in widget._items if i.name == steps[10])
    _change("the group opened", lambda: widget.toggle_group(gid), kept=False)
    h.check("the group opened: no button is made again", s["made"] == 0, s["made"])
    h.check("the steps of the open group are there", all(widget.button(n) for n in steps[10:13]))
    new = widget._item_button(widget.items()[0])
    h.check("a new button is styled as one not selected from the start", new.property("selected") == "false")
    widget._drop(new)
    ops.delete(doc, [steps[13]])
    widget = t.tl()
    h.check("a deleted step has no button left", steps[13] not in widget._aside and widget.button(steps[13]) is None)
    App.newDocument("Another")
    widget = t.tl()
    h.check("another design: nothing waits", not widget._aside, list(widget._aside))


def done():
    from fission180 import timeline_ui

    timeline_ui._ItemButton.__init__ = s["init"]


h.run("timeline_row_stays", [setup, marker, looks, groups, closed_and_opened, done], paced_by="state")
