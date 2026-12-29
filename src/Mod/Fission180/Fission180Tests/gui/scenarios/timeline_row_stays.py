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


def done():
    from fission180 import timeline_ui

    timeline_ui._ItemButton.__init__ = s["init"]


h.run("timeline_row_stays", [setup, marker, looks, groups, done], paced_by="state")
