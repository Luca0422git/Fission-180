# SPDX-License-Identifier: LGPL-2.1-or-later
"""The GENERATIVE DESIGN workspace in the window (docs/fission180/generative-design.md), with real input. The optimizer, the
mesher and the Static Stress check are the quick stand-ins of generative_check.py: this is about the window.

W  The workspace menu's Generative Design: its tab alone, no timeline, no design keys; Undo works; Design and back.
S  New Study; Keep: two bodies clicked in the 3D view; Avoid: one; Preview Space; Objective, Ways of Making and Study
   Materials changed in their dialogs; Undo takes each back, Redo gives it back.
G  Generate: the outcomes to come are listed; each one's bar moves; they are in the browser at the end.
E  Explore: the pictures, the table and the chart; two outcomes chosen show side by side in the 3D view; Close: the design.
I  The same windows in an inch design show inches and pounds."""

import os

os.environ["FISSION180_GENERATIVE"] = "1"

import FreeCAD as App
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import blend_steps as bl
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import simsetup_steps as st
from Fission180Tests.gui import workspaces_steps as ws

keep = {}


def gen():
    from fission180 import generative

    return generative


def ui():
    from fission180 import generative_ui

    return generative_ui


def explore():
    from fission180 import generative_explore

    return generative_explore


def check_module():
    from Fission180Tests.headless import generative_check

    return generative_check


def study():
    return ui().active_study()


def field(name, kind=QtWidgets.QWidget):
    return st.task_panel().findChild(kind, "Fission180Gen" + name)


# -- the design ------------------------------------------------------------------------------------
def design():
    gc = check_module()
    keep["doc"], keep["left"], keep["right"], keep["away"] = gc.design("Bosses")
    gc.stand_in()
    h.fit()


def run(name):
    ui().COMMANDS[name]().Activated()


def look_study():
    gc = check_module()
    made = gen().create_study(keep["doc"], keep=[keep["left"], keep["right"]], avoid=[keep["away"]])
    gc.loaded(made, keep["left"], keep["right"])
    ui().refresh()
    keep["study"] = made
    h.fit()


def shoot(name):
    def step():
        h.shot(name)

    step.__name__ = "shot_" + name.replace(" ", "_")
    return step


def show(command, name):
    def step():
        run(command)

    step.__name__ = command

    def shot():
        h.shot(name)
        if st.task_panel() is not None:
            h.task_button("OK")

    shot.__name__ = "shot_" + name.replace(" ", "_")
    return [step, shot]


def space():
    run("Fission180_GenPreviewSpace")
    h.shot("space")


def more_ways():
    gen().change_settings(
        study(),
        {"ways": {"print": {"on": True}, "mill": {"on": True}}, "materials": ["aluminium_6061", "titanium"]},
    )
    ui().refresh()


def generate():
    run("Fission180_GenGenerate")


def go():
    h.shot("generate")
    explore().window("generate").go.click()


go.done = lambda: gen().run_of(study()) is None or gen().run_of(study()).state != gen().WORKING
go.done_what = "the outcomes"


def after():
    h.shot("generated")
    explore().window("generate").explore.click()


def compare():
    h.shot("explore pictures")
    dialog = explore().window("explore")
    dialog.choose([r["name"] for r in dialog.rows[1:5]])
    dialog.tabs.setCurrentIndex(1)


def table():
    h.shot("explore table")
    explore().window("explore").tabs.setCurrentIndex(2)


def chart():
    h.shot("explore chart")
    explore().window("explore").reject()


steps = [design] + ws.leg("menu", lambda: ws.menu("generative"), "generative") + [look_study, shoot("workspace")]
for command, name in (
    ("Fission180_GenKeep", "design space"),
    ("Fission180_GenSymmetry", "symmetry"),
    ("Fission180_GenObjective", "objective"),
    ("Fission180_GenWays", "ways"),
    ("Fission180_GenMaterials", "materials"),
    ("Fission180_GenSettings", "settings"),
):
    steps += show(command, name)
steps += [space, more_ways, generate, go, after, compare, table, chart]
h.run("generative_workspace", steps, paced_by="state")
