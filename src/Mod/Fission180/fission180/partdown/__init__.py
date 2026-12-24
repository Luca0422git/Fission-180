# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown designs (`.part.txt`, `.asm.txt`: a small text language for CAD parts) into Fission 180.

The reading half is pure logic: files.py (folder, zip, texts) > text.py (words) > grammar.py
(statements) > evaluate.py, sketching.py (values, shapes) > plan.py (the steps to build), with
shapes.py (sketch shapes as geometry) and merge.py (an update compared with the design). The
building half makes the design from the plan."""
