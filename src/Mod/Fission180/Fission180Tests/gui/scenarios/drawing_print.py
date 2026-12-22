# SPDX-License-Identifier: LGPL-2.1-or-later
"""Print a drawing with Ctrl+P (2026-12-22). The plate of the drawing2_* scenarios (80 wide) on an
ISO A3 sheet and a second sheet A4. The system's dialog is answered by the test and "prints" to a
PDF file; what it draws is measured there (with pdftocairo, when it is installed).

A  Ctrl+P: the dialog offers pages 1 to 2; all sheets: two pages, 420 x 297 and 297 x 210 mm, the
   plate's edge 80 mm long. Nothing on the sheet or in Undo changed.
B  Export > Print, pages 2 to 2: one page, 297 x 210.
C  A4 paper for the A3 sheet: asked; Fit: 0.707, the edge 56.6 mm; 1:1: the edge 80 mm; Cancel:
   nothing printed.
D  A computer whose Qt knows no printers (the Windows build): the PDF of both sheets opens in the
   PDF viewer.
"""

import os
import re
import shutil
import subprocess
import tempfile

from Fission180Tests.gui import drawing2_steps as w
from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from PySide import QtCore, QtGui

state = {"n": 0}
POINT = 25.4 / 72.0


def answer(which="all", paper=None):
    """The next print dialog's answer: a file, the pages and the paper."""
    from fission180 import drawing_print_ui

    support = drawing_print_ui._support()
    state["n"] += 1
    state["path"] = os.path.join(
        tempfile.gettempdir(), "print-%d-%d.pdf" % (os.getpid(), state["n"])
    )

    def dialog(asked):
        printer = asked.printer()
        state["offered"] = (asked.minPage(), asked.maxPage())
        printer.setOutputFormat(support.QPrinter.PdfFormat)
        printer.setOutputFileName(state["path"])
        if which != "all":
            printer.setPrintRange(support.QPrinter.PageRange)
            printer.setFromTo(*which)
        if paper:
            printer.setPageSize(QtGui.QPageSize(paper))
        return True

    drawing_print_ui.ASK["dialog"] = dialog


def pages():
    """[(width, height)] in mm of the printed file's pages."""
    if not os.path.isfile(state["path"]):
        return []
    with open(state["path"], "rb") as handle:
        raw = handle.read()
    boxes = re.findall(rb"/MediaBox\s*\[\s*([-\d. ]+)\]", raw)
    found = []
    for box in boxes:
        x0, y0, x1, y1 = (float(v) for v in box.split())
        found.append((round((x1 - x0) * POINT), round((y1 - y0) * POINT)))
    return found


def edge(page=1):
    """The longest level line 0.5 mm wide (or less by the scale) that is the plate's: its length."""
    tool = shutil.which("pdftocairo")
    if tool is None:
        return None
    done = subprocess.run(
        [tool, "-svg", "-f", str(page), "-l", str(page), state["path"], "-"],
        capture_output=True,
        text=True,
    )
    spans = []
    for path in re.findall(r"<path[^>]*/>", done.stdout):
        turn = re.search(r"matrix\(([^)]*)\)", path)
        k = abs(float(turn.group(1).split(",")[0])) if turn else 1.0
        wide = re.search(r'stroke-width="([\d.]+)"', path)
        nums = [
            float(v) for v in re.findall(r"-?\d+\.?\d*", re.search(r' d="([^"]*)"', path).group(1))
        ]
        if wide and len(nums) == 4 and abs(nums[1] - nums[3]) < 1e-3:
            spans.append((abs(nums[2] - nums[0]) * k * POINT, float(wide.group(1)) * k * POINT))
    # (the plate's lower edge is 80 long and 0.5 wide; the frame is 0.7 wide)
    wanted = [s for s, wide in spans if abs(wide / 0.5 - s / 80.0) < 0.03]
    return round(max(wanted), 1) if wanted else 0.0


def second_sheet():
    from fission180 import drawing_sheets, drawing_sheets_ui

    page = d.page()
    two = drawing_sheets.add_sheet(page)
    drawing_sheets.set_sheet_settings(two, sheet="A4")
    d.active_doc().recompute()
    drawing_sheets_ui._refresh_bars(page)
    state["undo"] = d.active_doc().UndoCount


def a_print():
    answer()
    d.move_to(200, 150)
    d.key(QtCore.Qt.Key_P, QtCore.Qt.ControlModifier)


def a_printed():
    h.wait_for(lambda: pages(), "Ctrl+P printed")
    h.check("pages 1 to 2 offered", state["offered"] == (1, 2), state["offered"])
    h.check("each sheet on its own paper", pages() == [(420, 297), (297, 210)], pages())
    h.check("80 mm are 80 mm", edge() in (80.0, None), edge())
    h.check("nothing changed", d.active_doc().UndoCount == state["undo"])
    answer((2, 2))
    w.menu("EXPORT", "Print")


def b_printed():
    h.wait_for(lambda: pages(), "EXPORT > Print printed")
    h.check("only the second sheet", pages() == [(297, 210)], pages())


def small(choice):
    def step():
        from fission180 import drawing_print_ui

        state["asked"] = []

        def small_answer(sheet, paper):
            state["asked"].append(tuple(round(v) for v in paper))
            return choice

        drawing_print_ui.ASK["small"] = small_answer
        answer((1, 1), QtGui.QPageSize.A4)
        w.menu("EXPORT", "Print")

    step.__name__ = "small_%s" % choice
    return step


def c_fit():
    h.wait_for(lambda: pages(), "A4 paper, Fit: printed")
    h.check("asked about the smaller paper", len(state["asked"]) == 1, state["asked"])
    h.check("on A4, lying", pages() == [(297, 210)], pages())
    h.check("80 mm at 0.707", edge() in (56.6, 56.5, None), edge())


def c_actual():
    h.wait_for(lambda: pages(), "A4 paper, 1:1: printed")
    h.check("80 mm are 80 mm, cut off", edge() in (80.0, None), edge())


def c_cancel():
    h.wait_for(lambda: state["asked"], "asked again")
    h.check("Cancel: nothing printed", not pages(), pages())


def d_no_plugin():
    from fission180 import drawing_print_ui

    drawing_print_ui.ASK.update(dialog=None, small=None)
    state["reach"] = drawing_print_ui.printers_reachable
    h.check("this computer's Qt has its printer plug-in", state["reach"]())
    # on Windows Qt is asked for the printers: there is no plug-in folder to look for
    from types import SimpleNamespace as Fake

    real, support = drawing_print_ui.sys, drawing_print_ui._support
    names = []
    info = Fake(availablePrinterNames=lambda: names)
    try:
        drawing_print_ui.sys = Fake(platform="win32")
        drawing_print_ui._support = lambda: Fake(QPrinterInfo=info)
        h.check("Windows without a printer: the PDF", not state["reach"]())
        names.append("Microsoft Print to PDF")
        h.check("Windows with one: the print dialog", state["reach"]())
    finally:
        drawing_print_ui.sys, drawing_print_ui._support = real, support
    drawing_print_ui.printers_reachable = lambda: False
    state["opened"] = d.record_opener()
    w.menu("EXPORT", "Print")


def d_viewer():
    from fission180 import drawing_print_ui

    h.wait_for(lambda: state["opened"], "the PDF viewer opened")
    drawing_print_ui.printers_reachable = state["reach"]
    state["path"] = state["opened"][0]
    h.check("both sheets in it", pages() == [(420, 297), (297, 210)], pages())


h.run(
    "drawing_print",
    [w.new_design("Print")]
    + w.sheet_steps()
    + [d.wait_geometry(1500), second_sheet, a_print, a_printed, b_printed]
    + [small("fit"), c_fit, small("actual"), c_actual, small(None), c_cancel, d_no_plugin, d_viewer],
    paced_by="state",
)
