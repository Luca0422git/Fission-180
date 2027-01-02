# SPDX-License-Identifier: LGPL-2.1-or-later
"""Print a drawing (Fusion: File > Print in a drawing; Ctrl+P): the system's print dialog, offering
all sheets, the current one or a range; then each sheet at its real size, 1:1, from the same scene
the screen shows. A paper smaller than the sheet is asked about: smaller to fit, or 1:1 cut off.

Qt reaches Linux' printers through a plug-in (printsupport); on Windows that code is inside its
print library, and there has never been a plug-in to find (Qt 6.8.3's files, 2026-12-22: looking for
one there sent every Windows computer to the PDF). Where Qt reaches no printer, all sheets open as
a PDF in the person's PDF viewer, which prints them."""

import os
import sys
import tempfile

from . import commands, drawing, drawing_sheets, drawing_ui, log, warn
from . import drawing_pdf_export as pdf
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr, trn

SLACK = 1.0  # mm a paper may be smaller than the sheet and still count as its size
# (tests: "dialog" and "small" answer instead of a person; None: ask)
ASK = {"dialog": None, "small": None}


def _support():
    # (FreeCAD's own PySide package hands on some of Qt's modules only, and not this one)
    try:
        from PySide6 import QtPrintSupport
    except ImportError:
        from PySide2 import QtPrintSupport
    return QtPrintSupport


def printers_reachable():
    """Qt can ask the system for its printers."""
    if sys.platform.startswith("win"):
        try:  # (Windows has at least its own "Microsoft Print to PDF")
            return bool(_support().QPrinterInfo.availablePrinterNames())
        except Exception as exc:
            warn("print: Qt cannot list the printers: %s" % exc)
            return False
    for folder in QtCore.QCoreApplication.libraryPaths():
        try:
            if os.listdir(os.path.join(folder, "printsupport")):
                return True
        except OSError:
            continue
    return False


def print_by_viewer(page):
    """All sheets as a PDF, opened in the person's PDF viewer to print from. The file's path."""
    main = drawing_sheets.main_page(page)
    name = "".join(c if c.isalnum() or c in " -_." else "_" for c in main.Label).strip(" .")
    folder = os.path.join(tempfile.gettempdir(), "Fission180-print")
    path = os.path.join(folder, (name or "Drawing") + ".pdf")
    drawing_sheets.export_pdf(page, path)
    drawing_ui.OPENER["open"](path)
    commands.tell(
        tr("The drawing opens in your PDF viewer: press Ctrl+P there and choose Actual size (100 %) "
        "to print it 1:1.")
    )
    return path


def _landscape(width, height):
    layout = QtGui.QPageLayout
    return layout.Landscape if width > height else layout.Portrait


def page_layout(width, height):
    """The paper of a sheet (mm), named as the printer knows it (A3, not 297 x 420)."""
    short, long = sorted((width, height))
    size = QtGui.QPageSize(
        QtCore.QSizeF(short, long), QtGui.QPageSize.Millimeter, "", QtGui.QPageSize.FuzzyMatch
    )
    none = QtCore.QMarginsF(0, 0, 0, 0)
    out = QtGui.QPageLayout(size, _landscape(width, height), none, QtGui.QPageLayout.Millimeter)
    out.setMode(QtGui.QPageLayout.FullPageMode)
    return out


def make_printer(page):
    support = _support()
    printer = support.QPrinter(support.QPrinter.HighResolution)
    printer.setDocName(drawing_sheets.main_page(page).Label)
    printer.setPageLayout(page_layout(*drawing.sheet_size_of(page)))
    return printer


def _paper(printer):
    """(width, height) of the chosen paper as it lies (mm)."""
    box = printer.pageLayout().fullRect(QtGui.QPageLayout.Millimeter)
    return box.width(), box.height()


def _fits(paper, sheet):
    a, b = sorted(paper), sorted(sheet)
    return a[0] >= b[0] - SLACK and a[1] >= b[1] - SLACK


def chosen_sheets(printer, page):
    """The sheets the print dialog's choice means, in the order they are printed."""
    support = _support()
    order = drawing_sheets.sheets(page)
    which = printer.printRange()
    if which == support.QPrinter.CurrentPage:
        order = [page]
    elif which == support.QPrinter.PageRange and printer.fromPage() > 0:
        first, last = printer.fromPage(), max(printer.fromPage(), printer.toPage())
        order = order[first - 1 : last]
    if printer.pageOrder() == support.QPrinter.LastPageFirst:
        order = order[::-1]
    return order


def print_sheets(printer, sheets, fit=False, own_paper=True):
    """Print sheets on a printer that is set up. own_paper: each on paper of its own size (a
    drawing's sheets can differ); else all on the printer's paper. fit: a sheet bigger than the
    paper is made smaller, in the middle; without it everything is 1:1, a bigger sheet cut off.
    Returns the scales used."""
    if not sheets:
        raise drawing.DrawingError(tr("There is no such sheet to print: look at the page range."))
    from . import drawing_sheets, sheet_letters

    drawing_sheets.caught_up(sheets)
    for sheet in sheets:
        sheet_letters.ready(pdf.foreign_texts(sheet))
    painter = QtGui.QPainter()
    scales = []
    try:
        for i, sheet in enumerate(sheets):
            width, height = drawing.sheet_size_of(sheet)
            if own_paper:
                printer.setPageLayout(page_layout(width, height))
            else:
                printer.setPageOrientation(_landscape(width, height))
            printer.setFullPage(True)
            if i == 0:
                if not painter.begin(printer):
                    raise drawing.DrawingError(
                        tr("The printer cannot be used now: look whether it is on and connected, "
                        "or choose another.")
                    )
            elif not printer.newPage():
                raise drawing.DrawingError(trn("The printer stopped after {n} sheet.", "The printer stopped after {n} sheets.", i))
            with pdf._opened(sheet):
                scene = pdf.scene_of(sheet)
                if scene is None:
                    raise drawing.DrawingError(tr("{sheet} cannot be drawn: open it once.", sheet=sheet.Label))
                scale = 1.0
                paper = _paper(printer)
                if fit:
                    scale = min(1.0, paper[0] / width, paper[1] / height)
                dot = printer.resolution() / 25.4  # dots in a mm
                size = QtCore.QSizeF(width * scale * dot, height * scale * dot)
                at = QtCore.QPointF(0.0, 0.0)
                if fit or not own_paper:
                    at = QtCore.QPointF(
                        max(0.0, (paper[0] - width * scale) / 2.0) * dot,
                        max(0.0, (paper[1] - height * scale) / 2.0) * dot,
                    )
                rez = pdf._rez(scene, sheet)
                source = QtCore.QRectF(0.0, -height * rez, width * rez, height * rez)
                painter.save()
                scene.render(painter, QtCore.QRectF(at, size), source, QtCore.Qt.IgnoreAspectRatio)
                painter.restore()
                scales.append(scale)
    finally:
        if painter.isActive():
            painter.end()
    log("printed %d sheet(s), scale %s" % (len(scales), ", ".join("%g" % s for s in scales)))
    return scales


def _ask_small(sheet, paper):
    """The paper is smaller than the sheet: "fit", "actual" or None (do not print)."""
    if ASK["small"] is not None:
        return ASK["small"](sheet, paper)
    from . import main_window

    width, height = drawing.sheet_size_of(sheet)
    box = QtWidgets.QMessageBox(main_window())
    box.setObjectName("Fission180PrintSmall")
    box.setWindowTitle(tr("Print"))
    box.setText(
        tr("The sheet is {width} x {height} mm, the paper {paper_width} x {paper_height} mm.", width="%g" % width, height="%g" % height, paper_width="%g" % round(paper[0]), paper_height="%g" % round(paper[1]))
    )
    box.setInformativeText(
        tr("Fit makes the sheet smaller: nothing can be measured on the paper at its scale then. "
        "1:1 keeps the size and leaves out what does not fit.")
    )
    fit = box.addButton(tr("Fit", about="make the sheet smaller, to the paper"), QtWidgets.QMessageBox.AcceptRole)
    actual = box.addButton("1:1", QtWidgets.QMessageBox.ActionRole)
    box.addButton(QtWidgets.QMessageBox.Cancel)
    box.setDefaultButton(fit)
    box.exec()
    return {fit: "fit", actual: "actual"}.get(box.clickedButton())


def run(page):
    """The print dialog for the drawing a sheet belongs to, then the printing. True when it
    was printed."""
    from . import main_window

    if not commands.finish_open_dialog():
        return False
    try:
        support = _support() if printers_reachable() else None
    except ImportError as exc:
        log("printing: %s" % exc)
        support = None
    if support is None:
        try:
            return bool(print_by_viewer(page))
        except Exception as exc:
            commands.tell(tr("The drawing could not be printed: {error}", error=str(exc)))
            warn("print: %s" % exc)
            return False
    order = drawing_sheets.sheets(page)
    printer = make_printer(page)
    printer.setFromTo(1, len(order))
    dialog = support.QPrintDialog(printer, main_window())
    dialog.setWindowTitle(tr("Print"))
    dialog.setOption(support.QAbstractPrintDialog.PrintPageRange, len(order) > 1)
    dialog.setOption(support.QAbstractPrintDialog.PrintCurrentPage, len(order) > 1)
    dialog.setMinMax(1, len(order))
    accepted = ASK["dialog"](dialog) if ASK["dialog"] is not None else dialog.exec()
    if not accepted:
        return False
    try:
        sheets = chosen_sheets(printer, page)
        paper = _paper(printer)
        first = drawing.sheet_size_of(page)
        # (the paper left as offered: every sheet on its own size)
        own = all(abs(a - b) <= SLACK for a, b in zip(sorted(paper), sorted(first)))
        fit = False
        if not own:
            big = [s for s in sheets if not _fits(paper, drawing.sheet_size_of(s))]
            if big:
                answer = _ask_small(big[0], paper)
                if answer is None:
                    return False
                fit = answer == "fit"
        scales = print_sheets(printer, sheets, fit, own)
        small = min(scales)
        if small == 1.0:
            sent = trn("Sent {n} sheet to the printer.", "Sent {n} sheets to the printer.", len(sheets))
        else:
            sent = trn(
                "Sent {n} sheet to the printer, made smaller to fit ({percent} %).",
                "Sent {n} sheets to the printer, made smaller to fit ({percent} %).",
                len(sheets),
                percent="%d" % round(small * 100),
            )
        commands.tell(sent)
        return True
    except drawing.DrawingError as exc:
        commands.tell(str(exc))
    except Exception as exc:
        commands.tell(tr("The drawing could not be printed: {error}", error=str(exc)))
        warn("print: %s" % exc)
    return False


class PrintCommand(drawing_ui._Base):
    title = tr("Print")
    tip = tr("Print the drawing's sheets at their real size (Ctrl+P)")
    icon = "dw_print"

    def run(self):
        page = drawing_ui._need_page()
        if page is not None:
            run(page)


COMMANDS = {"Fission180_DrawingPrint": PrintCommand}
