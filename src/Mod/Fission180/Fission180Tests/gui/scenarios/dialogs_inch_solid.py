# SPDX-License-Identifier: LGPL-2.1-or-later
"""The dialogs of the SOLID tab in a design in inches: nothing in them says millimetres, and
their value boxes start with round numbers of inches (inch_dialogs.py)."""

from Fission180Tests.gui import inch_dialogs

inch_dialogs.run("dialogs_inch_solid", ("solid",), ("nothing", "face", "edge", "sketch", "body"))
