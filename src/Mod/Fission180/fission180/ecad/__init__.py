# SPDX-License-Identifier: LGPL-2.1-or-later
"""The core of the ELECTRONICS workspace: netlists, board geometry, rule checks, file formats.

Plain Python (standard library only): nothing in this package imports FreeCAD, Qt, numpy or shapely, so all of
it is tested without the program and works on a headset or a phone too. What needs the program lives next door:
fission180/electronics*.py. The plan and the conventions: docs/fission180/dev/briefs/electronics.md.

All of it is Fission 180's own code. KiCad's files are read and written after the published description of the
format and by looking at files; no code of KiCad, LibrePCB or Freerouting (GPL) is in here.
"""
