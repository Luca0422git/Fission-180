# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialog of a step opened and cancelled leaves a saved design saved: no star, no "Save changes?".

FreeCAD marks a design with every write, and never takes the mark back. Every dialog writes (the history marker goes to
the step and back, a preview shows and hides), so a look at any step made a saved design one with unsaved changes. Here
each kind of step is opened and cancelled, in a third of the golden models with one step of each kind (the others are in
dialog_left_saved_2 and _3; what has to keep the star is in dialog_really_changed): no star, the same undo and redo
steps, and the design's file would be the same, byte for byte."""

from Fission180Tests.gui import saved_steps

saved_steps.play("dialog_left_saved_3", saved_steps.DESIGNS[2::3])
