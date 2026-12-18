# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo, redo and cancel across the most-used tools, with real input through the X server
(x_input): the bug hunt of 2026-12-18 (scenarios hunt_undo*.py). Not a scenario itself.

A Tool says how to open a tool on the model (what is selected first, the ribbon button or the
key), which box takes its value and what each value should do to the model. tool_steps(tool)
gives the steps of the hunt for it:

  1. open, two values typed and the arrow dragged; Esc: nothing left behind (no dialog, no
     arrow, no new object or step, the selection as it was, the model, the timeline and the
     browser unchanged; no undo step). Again, closed with Cancel instead.
  2. open, a value, OK: one undo step, named after the tool. Ctrl+Z: the model, the timeline
     and the browser as before; Ctrl+Y: the result again; Ctrl+Z twice more: two steps
     further back; Ctrl+Y three times: the result again, and nothing left to redo (no ghost
     step on the redo list).
  3. the step edited from the timeline: a new value, OK: one undo step; Ctrl+Z: the model as
     with the first value.

The model is compared through numbers recorded before each action (the solids' volumes and
face counts, the objects, the timeline's titles, the browser's rows), never pictures."""

from PySide import QtCore, QtWidgets

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import x_input as xi

s = {}
VOLUME_TOL = 1e-6


# -- the state the model is in --------------------------------------------------------------------
def doc():
    return App.ActiveDocument


def solids():
    """(name, volume, faces) of every solid shown (bodies, loose solids), by name."""
    out = []
    for o in doc().Objects:
        if o.TypeId != "PartDesign::Body" and not (
            o.isDerivedFrom("Part::Feature") and o.getParentGeoFeatureGroup() is None
        ):
            continue
        try:
            if o.ViewObject is None or not o.ViewObject.Visibility:
                continue
            shape = o.Shape
            if shape.isNull() or not shape.Solids:
                continue
            out.append((o.Name, round(shape.Volume, 4), len(shape.Faces)))
        except Exception:
            continue
    return sorted(out)


def browser_rows():
    from fission180 import browser_ui

    tree = browser_ui.widget()
    rows = []

    def walk(item, depth):
        rows.append(("  " * depth) + item.text(0))
        for i in range(item.childCount()):
            walk(item.child(i), depth + 1)

    try:
        tree.refresh(force=True)
        for i in range(tree.topLevelItemCount()):
            walk(tree.topLevelItem(i), 0)
    except Exception as exc:
        rows.append("(browser: %s)" % exc)
    return rows


def selected():
    out = []
    for sel in Gui.Selection.getSelectionEx("", 0):
        out += [(sel.ObjectName, sub) for sub in (sel.SubElementNames or [""])]
    return sorted(out)


def state():
    """What must be the same before and after an action that leaves nothing behind."""
    return {
        "objects": sorted(o.Name for o in doc().Objects),
        "solids": solids(),
        "timeline": t.titles(),
        "browser": browser_rows(),
    }


def same(a, b):
    """'' when states a and b agree, else what differs (for a check's detail)."""
    out = []
    for key in a:
        if a[key] != b[key]:
            if key == "objects":
                out.append(
                    "objects: + %s - %s"
                    % (sorted(set(b[key]) - set(a[key])), sorted(set(a[key]) - set(b[key])))
                )
            else:
                out.append("%s: %s -> %s" % (key, a[key], b[key]))
    return "; ".join(out)


def undo_names():
    return list(doc().UndoNames)


def redo_names():
    return list(doc().RedoNames)


def dialog():
    from fission180 import taskui

    try:
        return taskui.current() or (Gui.Control.activeDialog() or None)
    except Exception:
        return None


def no_dialog():
    from fission180 import taskui

    try:
        return taskui.current() is None and not Gui.Control.activeDialog()
    except Exception:
        return False


def handles():
    from fission180 import taskui

    return taskui.live_handles()


def closed():
    """The dialog is gone with its arrows (an arrow polls while it lives)."""
    return no_dialog() and not handles()


# -- real input ---------------------------------------------------------------------------------------
KEYSYMS = {".": "period", "-": "minus", "+": "plus", " ": "space"}


def real_type(widget, text):
    """Click into a box (real pointer), select what is there, type `text` (real keys), Tab."""
    pos = QtCore.QPoint(min(12, widget.width() // 2), widget.height() // 2)
    xi.move_to(QtCore.QPoint(pos.x() + 2, pos.y()), widget)
    xi.click(pos, widget=widget, hover=False)
    xi.tap("a", held=("ctrl",))
    for ch in text:
        xi.tap(KEYSYMS.get(ch, ch))
    xi.tap("tab")


def into_view():
    """The real pointer over the 3D view (keys go to the window; a shortcut needs it)."""
    gl = h.gl_widget()
    xi.move_to(QtCore.QPoint(gl.width() // 6, gl.height() * 5 // 6))


def ctrl(letter):
    into_view()
    xi.tap(letter, held=("ctrl",))


def real_button(text):
    """Click OK / Cancel of the open dialog with the real pointer."""
    main = Gui.getMainWindow()
    for button in main.findChildren(QtWidgets.QPushButton):
        if button.isVisible() and button.text().replace("&", "").strip() == text:
            centre = button.rect().center()
            xi.move_to(QtCore.QPoint(centre.x() - 3, centre.y()), button)
            xi.click(centre, widget=button, hover=False)
            return True
    h.check("the dialog has a %s button" % text, False)
    return False


def drag_arrow(pixels=40):
    """Drag the first arrow of the dialog along itself (real pointer, button held)."""
    from fission180 import taskui

    found = [x for x in handles() if hasattr(x, "box_geometry")]
    if not found:
        return False
    gl = h.gl_widget()
    px = taskui.handle_pixels(found[0], gl)
    if px is None:
        return False
    tail, tip, _radius = px[0], px[1], px[2]
    tx, ty = float(tip[0]), float(tip[1])
    fx, fy = float(tail[0]), float(tail[1])
    length = max(1.0, ((tx - fx) ** 2 + (ty - fy) ** 2) ** 0.5)
    ux, uy = (tx - fx) / length, (ty - fy) / length
    grab = QtCore.QPoint(int(fx + (tx - fx) * 0.8), int(fy + (ty - fy) * 0.8))
    if not gl.rect().contains(grab):
        return False
    xi.move_to(grab)
    h.view_drawn()
    xi.button(True)
    for k in range(1, 7):
        step = pixels * k / 6.0
        xi.move_to(QtCore.QPoint(int(grab.x() + ux * step), int(grab.y() + uy * step)))
    xi.button(False)
    return True


# -- a tool ---------------------------------------------------------------------------------------
class Tool:
    """name: the tool's name (Fusion's undo step is named after it). select(): what is
    selected before it opens (returns nothing). open(): the ribbon button or the key.
    field: the dialog's box ("distance", "radius"...). values: (typed and dropped, typed and
    dropped, OK's, the timeline edit's). changes: True when OK changes the solids (False: a
    plane, a component, a look). after_open(panel): picks a tool needs once open."""

    def __init__(
        self,
        name,
        open_it,
        field,
        values,
        select=None,
        changes=True,
        after_open=None,
        undo_name=None,
        edit=True,
        arrow=True,
    ):
        self.name = name
        self.open_it = open_it
        self.field = field
        self.values = values
        self.select = select
        self.changes = changes
        self.after_open = after_open
        self.undo_name = undo_name or name
        self.edit = edit
        self.arrow = arrow


def _box(panel, field):
    if panel is None or not field:
        return None
    holder = getattr(panel, field, None)
    box = getattr(holder, "widget", holder)
    if box is None:
        h.check("the dialog has its %r box" % field, False, type(panel).__name__)
    return box


def tool_steps(tool):
    tag = tool.name

    def opener(label):
        def open_():
            Gui.Selection.clearSelection()
            h.fit()
            s["before_ok"] = state()
            s["undo_before_ok"] = undo_names()
            if tool.select is not None:
                tool.select()
            s["sel_before"] = selected()
            s["before"] = state()
            s["undo_before"] = undo_names()
            tool.open_it()

        open_.__name__ = "%s_open_%s" % (tag.lower().replace(" ", "_"), label)
        open_.done = lambda: dialog() is not None
        open_.done_what = "the %s dialog" % tag
        return open_

    def setup_values(label):
        def fill():
            panel = dialog()
            if tool.after_open is not None:
                tool.after_open(panel)
            box = _box(panel, tool.field)
            if box is not None:
                real_type(box, tool.values[0])
                real_type(box, tool.values[1])
            if tool.arrow:
                s["dragged"] = drag_arrow()

        fill.__name__ = "%s_values_%s" % (tag.lower().replace(" ", "_"), label)
        return fill

    def esc():
        into_view()
        xi.tap("escape")

    esc.__name__ = "%s_esc" % tag.lower().replace(" ", "_")
    esc.done = closed
    esc.done_what = "Esc to close %s and its arrows" % tag

    def cancel():
        real_button("Cancel")

    cancel.__name__ = "%s_cancel" % tag.lower().replace(" ", "_")
    cancel.done = closed
    cancel.done_what = "Cancel to close %s and its arrows" % tag

    def nothing_left(how):
        def check():
            now = state()
            h.check(
                "%s %s leaves the model, timeline and browser as they were" % (tag, how),
                not same(s["before"], now),
                same(s["before"], now),
            )
            h.check(
                "%s %s adds no undo step" % (tag, how),
                undo_names() == s["undo_before"],
                (undo_names()[:3], s["undo_before"][:3]),
            )
            h.check(
                "%s %s leaves no selection behind" % (tag, how),
                selected() in ([], s["sel_before"]),
                selected(),
            )

        check.__name__ = "%s_after_%s" % (tag.lower().replace(" ", "_"), how.lower())
        return check

    def ok_value():
        panel = dialog()
        if tool.after_open is not None:
            tool.after_open(panel)
        box = _box(panel, tool.field)
        if box is not None:
            real_type(box, tool.values[2])

    ok_value.__name__ = "%s_ok_value" % tag.lower().replace(" ", "_")

    def ok():
        real_button("OK")

    ok.__name__ = "%s_ok" % tag.lower().replace(" ", "_")
    ok.done = closed
    ok.done_what = "OK to close %s" % tag

    def after_ok():
        s["after_ok"] = state()
        names = undo_names()
        h.check(
            "%s OK is one undo step named %r" % (tag, tool.undo_name),
            names[:1] == [tool.undo_name] and names[1:] == s["undo_before_ok"][: len(names) - 1],
            (names[:3], s["undo_before_ok"][:3]),
        )
        if tool.changes:
            h.check(
                "%s OK changed the solids" % tag,
                s["after_ok"]["solids"] != s["before_ok"]["solids"],
                s["after_ok"]["solids"],
            )
        h.check(
            "%s OK made a timeline step" % tag,
            len(s["after_ok"]["timeline"]) == len(s["before_ok"]["timeline"]) + 1,
            (s["before_ok"]["timeline"], s["after_ok"]["timeline"]),
        )
        s["undo_after_ok"] = names
        ctrl("z")

    after_ok.__name__ = "%s_after_ok" % tag.lower().replace(" ", "_")
    after_ok.done = lambda: len(undo_names()) == len(s.get("undo_after_ok", [])) - 1
    after_ok.done_what = "Ctrl+Z"

    def undone():
        now = state()
        h.check(
            "%s Ctrl+Z: as before OK" % tag,
            not same(s["before_ok"], now),
            same(s["before_ok"], now),
        )
        h.check(
            "%s ...and %s waits on the redo list" % (tag, tool.undo_name),
            redo_names()[:1] == [tool.undo_name],
            redo_names()[:3],
        )
        ctrl("y")

    undone.__name__ = "%s_undone" % tag.lower().replace(" ", "_")
    undone.done = lambda: undo_names() == s.get("undo_after_ok")
    undone.done_what = "Ctrl+Y"

    def redone():
        now = state()
        h.check(
            "%s Ctrl+Y: the result again" % tag,
            not same(s["after_ok"], now),
            same(s["after_ok"], now),
        )
        h.check("%s ...nothing left to redo" % tag, not redo_names(), redo_names()[:3])
        s["three"] = undo_names()[:3]
        ctrl("z")
        ctrl("z")
        ctrl("z")

    redone.__name__ = "%s_redone" % tag.lower().replace(" ", "_")
    redone.done = lambda: len(undo_names()) == len(s.get("undo_after_ok", [])) - 3
    redone.done_what = "three Ctrl+Z"

    def three_back():
        # (the redo list starts with the step undone last)
        h.check(
            "%s three Ctrl+Z: exactly those three steps wait to be redone" % tag,
            redo_names() == list(reversed(s["three"])),
            (redo_names(), s["three"]),
        )
        ctrl("y")
        ctrl("y")
        ctrl("y")

    three_back.__name__ = "%s_three_back" % tag.lower().replace(" ", "_")
    three_back.done = lambda: undo_names() == s.get("undo_after_ok")
    three_back.done_what = "three Ctrl+Y"

    def three_again():
        now = state()
        h.check(
            "%s three Ctrl+Y: the result again" % tag,
            not same(s["after_ok"], now),
            same(s["after_ok"], now),
        )
        h.check("%s ...no ghost step to redo" % tag, not redo_names(), redo_names())
        Gui.Selection.clearSelection()

    three_again.__name__ = "%s_three_again" % tag.lower().replace(" ", "_")

    def edit_open():
        title = s["after_ok"]["timeline"][-1]
        s["edited"] = title
        s["before_edit"] = state()
        s["undo_before_edit"] = undo_names()
        t.double_click(title)

    edit_open.__name__ = "%s_edit_open" % tag.lower().replace(" ", "_")
    edit_open.done = lambda: dialog() is not None
    edit_open.done_what = "the %s dialog for editing" % tag

    def edit_value():
        box = _box(dialog(), tool.field)
        if box is not None:
            real_type(box, tool.values[3])

    edit_value.__name__ = "%s_edit_value" % tag.lower().replace(" ", "_")

    def edit_ok():
        real_button("OK")

    edit_ok.__name__ = "%s_edit_ok" % tag.lower().replace(" ", "_")
    edit_ok.done = closed
    edit_ok.done_what = "OK to close the edit"

    def edited():
        now = state()
        s["after_edit"] = now
        names = undo_names()
        h.check(
            "%s the edit is one undo step" % tag,
            len(names) == len(s["undo_before_edit"]) + 1 and names[1:] == s["undo_before_edit"],
            (names[:3], s["undo_before_edit"][:3]),
        )
        if tool.changes:
            h.check(
                "%s the edit changed the solids" % tag,
                now["solids"] != s["before_edit"]["solids"],
                now["solids"],
            )
        ctrl("z")

    edited.__name__ = "%s_edited" % tag.lower().replace(" ", "_")
    edited.done = lambda: undo_names() == s.get("undo_before_edit")
    edited.done_what = "Ctrl+Z of the edit"

    def edit_undone():
        now = state()
        h.check(
            "%s Ctrl+Z of the edit: the first value again" % tag,
            not same(s["before_edit"], now),
            same(s["before_edit"], now),
        )
        Gui.Selection.clearSelection()

    edit_undone.__name__ = "%s_edit_undone" % tag.lower().replace(" ", "_")

    steps = [
        opener("esc"),
        setup_values("esc"),
        esc,
        nothing_left("Esc"),
        opener("cancel"),
        setup_values("cancel"),
        cancel,
        nothing_left("Cancel"),
        opener("ok"),
        ok_value,
        ok,
        after_ok,
        undone,
        redone,
        three_back,
        three_again,
    ]
    if tool.edit:
        steps += [edit_open, edit_value, edit_ok, edited, edit_undone]
    return steps
