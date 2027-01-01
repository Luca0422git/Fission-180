# SPDX-License-Identifier: LGPL-2.1-or-later
"""Starting tools one after the other (the scenarios tool_switch_any and tool_ends_running)."""
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from . import harness as h

state = {}


def session():
    from fission180 import sketch_mode

    return sketch_mode.current()


def freecad_tool_running():
    """FreeCAD's drawing tool: its cursor on the 3D view (sketch_mode.tool_running)."""
    from fission180 import sketch_cursor

    s = session()
    if s is None or s.gl is None:
        return False
    return not sketch_cursor.at_rest(s.gl.cursor()) and not s.line.active and not (
        s.tool is not None and s.tool.active
    )


def panel_open(kind):
    return kind.last is not None and not kind.last._closed


def run(label, tab_id):
    from fission180 import ribbon_config as cfg, ribbon_ui

    available = set(Gui.listCommands())
    for tab in cfg.TABS:
        if tab["id"] != tab_id:
            continue
        for grp in tab["groups"]:
            for entry in cfg.iter_items(grp["items"]):
                if entry["label"] == label:
                    resolved = ribbon_ui.resolve(entry["command"], available)
                    if resolved:
                        ribbon_ui.run(resolved, label)  # what its button or menu entry does
                        return True
    h.check("the command %s exists" % label, False)
    return False


def setup():
    """A box, and a second sketch with a rectangle beside it, open and seen from above."""
    from fission180 import commands, extrude, sketch_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ToolSwitch")
    body = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    block = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(block, 0, 0, 40, 30)
    extrude.make(body, block, {"distance": 10.0})
    sk = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sk, 50, 0, 80, 20)
    App.ActiveDocument.recompute()
    state["sketch"] = sk
    Gui.ActiveDocument.setEdit(sk.Name)
    h.fit(iso=False)
    h.gl_widget().setFocus()  # (the person's last click was in the 3D view: it has the keys)
