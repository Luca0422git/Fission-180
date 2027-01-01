# SPDX-License-Identifier: LGPL-2.1-or-later
"""In Electronics too, every command of the ribbon ends the tool in hand (tool_ends_running has the design's; Luca,
2027-01-01: "that needs to happen with ALL tools").

A sweep of the 2D PCB and SCHEMATIC tabs: only a command that is a tool itself ended the one in hand. 33 of the
board's 71 left it: with Ripup in hand, Delete or Align Left said what it needs and the next click ripped up a wire.

A  A new design's board: Ripup, then Delete: Ripup is not in hand any more. Ripup, then Info: it is, Info only looks.
B  Measure: its pointer is the crosshair with the ruler; Ratsnest ends it, and the pointer is the arrow again.
C  The schematic: Junction, then Rotate: Rotate is in hand (it did nothing at all: it took the Junction for a part
   that hangs on the pointer and turned that). ERC ends it.
"""
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import tool_switch_steps as t


def page():
    from fission180 import electronics_ui

    return electronics_ui.editor()


def tool():
    """The name of the tool in hand, or ""."""
    canvas = page().canvas
    return "" if canvas.tool is canvas.idle else canvas.tool.name


def board(label):
    t.run(label, "elec_pcb")
    h.settle(label)


def schematic(label):
    t.run(label, "elec_schematic")
    h.settle(label)


def setup():
    from fission180 import electronics_ui

    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("ElecTools")
    electronics_ui.new_design("Board")
    electronics_ui.enter_workspace()
    electronics_ui.open_editor("elec_pcb")


def a_ripup():
    from fission180 import electronics_ui

    h.check("the board is in front", electronics_ui.editor_in_front("elec_pcb"))
    board("Ripup")
    h.check("A: Ripup is in hand", tool() == "Ripup", tool())
    board("Delete")
    h.check("Delete ends Ripup", tool() == "", tool())
    board("Ripup")
    board("Info")
    h.check("Info leaves Ripup in hand", tool() == "Ripup", tool())


def b_measure():
    from fission180 import sketch_cursor

    board("Measure")
    pointer = page().canvas.cursor()
    h.check("B: Measure is in hand", tool() == "Measure", tool())
    h.check("...with a picture beside the crosshair",
            pointer.shape() == QtCore.Qt.BitmapCursor and sketch_cursor.is_own(pointer), pointer.shape())
    h.shot("B-board-measure")
    board("Ratsnest")
    h.check("Ratsnest ends Measure", tool() == "", tool())
    h.check("...and the pointer is the arrow", page().canvas.cursor().shape() == QtCore.Qt.ArrowCursor)


def c_schematic():
    from fission180 import electronics_ui

    electronics_ui.open_editor("elec_schematic")


def c_rotate():
    schematic("Junction")
    h.check("C: Junction is in hand", tool() == "Junction", tool())
    schematic("Rotate")
    h.check("Rotate takes its place", tool() == "Rotate", tool())
    schematic("ERC")
    h.check("ERC ends Rotate", tool() == "", tool())


h.run("elec_tool_ends", [setup, a_ripup, b_measure, c_schematic, c_rotate], paced_by="state")
