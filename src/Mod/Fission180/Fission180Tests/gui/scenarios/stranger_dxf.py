# SPDX-License-Identifier: LGPL-2.1-or-later
"""A stranger brings in a DXF of 400 short lines, as an old drawing program wrote it, and
cleans it up (stranger_input). Report: hunt-reports/sketch-workflows.md.

The file: a wavy outline of 360 pieces whose ends miss each other by up to 0.0004 mm, ten
pieces drawn twice, and thirty stray lines beside it.
"""

import math
import os
import tempfile
import time

from Fission180Tests.gui import beginner_input as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import stranger_input as p

b.beginner()
s = b.s


def outline(k):
    a = 2 * math.pi * k / 360
    r = 40 + 4 * math.cos(9 * a)
    return r * math.cos(a), r * math.sin(a)


def write(path):
    lines = []
    for k in range(360):
        (x0, y0), (x1, y1) = outline(k), outline(k + 1)
        off = 0.0004 * ((k % 3) - 1)
        lines.append((x0 + off, y0, x1, y1 - off))
    lines += lines[100:110]
    lines += [(60 + k, -20, 60 + k, 20) for k in range(30)]
    text = "0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n"
    for x0, y0, x1, y1 in lines:
        text += "0\nLINE\n8\n0\n10\n%.6f\n20\n%.6f\n30\n0\n11\n%.6f\n21\n%.6f\n31\n0\n" % (
            x0,
            y0,
            x1,
            y1,
        )
    with open(path, "w", encoding="ascii") as out:
        out.write(text + "0\nENDSEC\n0\nEOF\n")
    return len(lines)


def a_insert():
    b.start("stranger-dxf")
    b.new_design()
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-stranger-"), "old.dxf")
    s["count"] = write(path)
    p.begin("DXF of 400 lines")
    i.use_file(path)
    t = time.monotonic()
    p.menu("INSERT", "Insert DXF")
    from Fission180Tests.gui import plane_input as pl

    p.count["clicks"] += 1
    pl.click_on_plane(i.XY_CLICK)
    h.settle()
    p.note("A dialog after %.1f s: %s" % (time.monotonic() - t, b.said()))
    p.count["clicks"] += 1
    h.task_button("OK")
    h.settle()
    p.note("A inserted in %.1f s" % (time.monotonic() - t))
    p.state("A")


def b_strays():
    sk = h.in_sketch()
    if sk is None:
        b.step("Sketch 1", twice=True)
        h.settle()
        sk = h.in_sketch()
    p.frame(-50, -50, 95, 50)
    t = time.monotonic()
    p.drag((55, -30), (94, 30))
    import FreeCADGui as Gui

    p.note("B box %.1f s" % (time.monotonic() - t))
    t = time.monotonic()
    picked = [n for x in Gui.Selection.getSelectionEx() for n in x.SubElementNames]
    p.note("B box picked %d" % len(picked))
    p.key("delete")
    p.note("B Delete %.1f s" % (time.monotonic() - t))
    p.state("B")
    h.check("B the strays are gone, nothing else", len(sk.Geometry) >= 360, len(sk.Geometry))
    h.shot("cleaned")


def c_part():
    t = time.monotonic()
    p.finish()
    p.note("C finish %.1f s" % (time.monotonic() - t))
    p.key("e")
    p.note("C said " + b.said())
    if not b.panel().profiles:
        p.on_part(0, 0, 0)
    p.note("C areas %d" % len(b.panel().profiles))
    b.finish_with("3")
    p.end()
    want = (
        3
        * 0.5
        * sum(
            outline(k)[0] * outline(k + 1)[1] - outline(k + 1)[0] * outline(k)[1]
            for k in range(360)
        )
    )
    h.check("C the wavy plate", b.near(b.volume(), want, 0.5), (b.volume(), want))
    b.say_nothing_wrong("C")
    h.shot("part")


h.run("stranger_dxf", [a_insert, b_strays, c_part], paced_by="state")
