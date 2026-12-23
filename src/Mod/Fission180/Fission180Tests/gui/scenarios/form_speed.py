# SPDX-License-Identifier: LGPL-2.1-or-later
"""How many pictures a second Edit Form draws while a hand drags its manipulator, on boxes of about
100, 500 and 2,000 faces: written into the result, and at least 30 with 500 faces (Edit Form's own
work for one picture; the drawing itself has no graphics card here and is written beside it)."""

import time

from PySide import QtWidgets

from Fission180Tests.gui import form_steps as f
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

SIZES = (4, 9, 18)  # faces along each side: 96, 486, 1944


def make(n):
    def box():
        from fission180 import form_cage as fc

        s = f.session()
        s.edit("Box", fc.box(40, 40, 40, (n, n, n)))
        h.fit()
        h.ribbon("Edit Form")

    def drag():
        f.click("points", f.nearest("points", 0, 0, 20))
        panel, view = f.panel(), h.view()
        at = f.triad().center
        started = time.perf_counter()
        for k in range(40):
            panel._dragged("move", 2, 0.25 * k)
        work = (time.perf_counter() - started) / 40
        app = QtWidgets.QApplication.instance()
        started = time.perf_counter()
        for k in range(40):
            panel._dragged("move", 2, 10 - 0.25 * k)
            view.redraw()
            app.processEvents()
        whole = (time.perf_counter() - started) / 40
        started = time.perf_counter()
        for _k in range(20):
            view.redraw()
            app.processEvents()
        still = (time.perf_counter() - started) / 20
        panel._dragged("move", 2, 0.0)
        panel._released()
        count = len(f.cage().faces)
        print("[form_speed] %d faces: %.1f ms of work (%.0f a second), %.1f ms with the drawing (%.0f a second), "
              "%.1f ms to draw it again unchanged"
              % (count, work * 1e3, 1 / work, whole * 1e3, 1 / whole, still * 1e3))  # fmt: skip
        h.speed_check("%d faces: our own work fits in 30 pictures a second (drawing not counted)" % count, work < 1 / 30,
                      (count, "%.1f ms, %.1f ms drawn" % (work * 1e3, whole * 1e3), at))  # fmt: skip
        h.task_button("Cancel")

    return [box, drag]


h.run("form_speed", [i.new_design("FormSpeed"), lambda: h.ribbon("Create Form")]
      + [step for n in SIZES for step in make(n)], paced_by="state")  # fmt: skip
