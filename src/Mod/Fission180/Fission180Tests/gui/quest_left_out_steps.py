# SPDX-License-Identifier: LGPL-2.1-or-later
"""Render is left out of the Quest (Luca, 2026-12-31: "render exists, but all the tools are greyed
out. its useless"; there is no renderer for Android): steps run in quest_mode_gui.py.

QL1 A design (one made-up box) with scene settings, a lamp and the Render workspace's store, saved,
    closed and opened again: it opens and keeps them, in DESIGN.
QL2 Every way into RENDER that is left (the workspace switch, the workspace's command, the AI's
    show_workspace) says where it is and leaves the design in DESIGN; so do Simulation and
    Generative Design. Ctrl+] (a keyboard) passes them by: from DESIGN to ANIMATION, Ctrl+[ back.
QL3 The command search (a keyboard's S) finds no command of theirs, nor Publish Video; the design's own
    Appearance and Decal stay.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import quest_journey_steps as qj

L = {}
NAME = "QuestScene"


def _core():
    from fission180 import quest_shell_core

    return quest_shell_core


def _ai(tool, args):
    from fission180.ai import bridge, executor

    return executor.run(tool, args, bridge.GuiHost())


def _scene():
    from fission180 import render

    data = render.scene_settings(App.getDocument(L["name"]))
    return data["environment"], data["brightness"], [(m["name"], m["kind"]) for m in data["lamps"]]


def _in_front():
    return App.ActiveDocument is not None and App.ActiveDocument.Name == L["name"] \
        and qj.vv().STATE.get("doc") == L["name"]


def ql1_make():
    from fission180 import bodies

    doc = App.newDocument(NAME)
    L["name"] = doc.Name
    body = bodies.new_body(doc, "Body1")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 30.0, 20.0, 10.0
    doc.recompute()
    answers = [_ai("scene_settings", {"environment": "evening", "brightness": 80}),
               _ai("render_lamp", {"action": "add", "kind": "spot", "name": "Key"})]
    h.check("QL1 scene settings and a lamp in a design", not any(a.get("is_error") for a in answers),
            [a.get("text") for a in answers])
    L["scene"] = _scene()
    L["path"] = os.path.join(h.OUT_DIR, "quest-scene.FCStd")
    doc.saveAs(L["path"])


ql1_make.done = _in_front
ql1_make.done_what = "the design with a scene in front"


def ql1_close():
    App.closeDocument(L["name"])


ql1_close.done = lambda: L["name"] not in App.listDocuments()
ql1_close.done_what = "closed"


def ql1_open():
    L["name"] = App.openDocument(L["path"]).Name


ql1_open.done = _in_front
ql1_open.done_what = "opened again, shown in VR"


def ql1_kept():
    from fission180 import workspace_switch

    h.check("QL1 it opens on the Quest and keeps them", _scene() == L["scene"] and len(L["scene"][2]) == 1,
            (_scene(), L["scene"]))
    h.check("QL1 ... in DESIGN", workspace_switch.current() == "design", workspace_switch.current())


def _told():
    return h.report_text().count(_core().QUEST_REFUSED)


def ql2_enter():
    from fission180 import ribbon_ui, workspace_switch

    L["told"] = _told()
    for name in ("render", "simulation", "generative"):
        ribbon_ui.switch_workspace(name)
    if "Fission180_RenderWorkspace" in Gui.listCommands():
        Gui.runCommand("Fission180_RenderWorkspace")
    answer = _ai("show_workspace", {"workspace": "render"})
    h.check("QL2 the AI is told that it could not show RENDER", answer.get("is_error")
            and "RENDER" in answer.get("text", ""), answer.get("text"))
    h.check("QL2 the design stays in DESIGN", workspace_switch.current() == "design", workspace_switch.current())


ql2_enter.done = lambda: _told() - L["told"] >= 5
ql2_enter.done_what = "the five refusals in the report view"


def ql2_told():
    h.check("QL2 each time one line says where they are", _told() - L["told"] == 5, _told() - L["told"])


def _step(by, workspace):
    def step():
        from fission180 import layout_ui

        layout_ui.step_workspace(by)

    def there():
        from fission180 import workspace_switch

        return workspace_switch.current() == workspace

    step.__name__ = "ql2_to_%s" % workspace
    step.done, step.done_what = there, "%s, past what is on the PC" % workspace
    return step


def ql3_search():
    from fission180 import search_ui

    names = {e["name"] for e in search_ui._build_entries()}
    gone = sorted(n for n in names if _core().SEARCH.left_out_command(n))
    h.check("QL3 the command search offers nothing that is on the PC", names and not gone, gone)
    h.check("QL3 ... no Render, no Publish Video", not {n for n in names if n.startswith("Fission180_Render")}
            and "Fission180_AnimPublishVideo" not in names)
    h.check("QL3 ... Appearance and Decal stay (the design's own)",
            {"Fission180_Appearance", "Fission180_Decal", "Fission180_AnimTransform"} <= names)
    App.closeDocument(L["name"])


ql3_search.done = lambda: L["name"] not in App.listDocuments()
ql3_search.done_what = "the design closed"

STEPS = [ql1_make, ql1_close, ql1_open, ql1_kept, ql2_enter, ql2_told, _step(1, "animation"), _step(-1, "design"), ql3_search]
