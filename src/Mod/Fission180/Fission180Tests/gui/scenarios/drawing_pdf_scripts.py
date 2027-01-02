# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export PDF of a sheet with Chinese, Japanese, Korean, Hindi and Arabic on it (sheet_letters.py), by its dialog.

The sheet of Fission180Tests/headless/sheet_letters_check.py: each text as a note (Qt prints it as text), a leader
note, in the title block, the parts list and the revision table (Qt prints outlines), made by script; Export PDF by
real clicks. The tests' computer has DejaVu Sans only: Hindi and Arabic come in the fonts Fission 180 brings. Chinese,
Japanese and Korean need a Noto font: where this machine has the file it is given to the program first, else the
export has to say that they are boxes.

A  The PDF is written; every text with a font is found in it, in its order (pdftotext), also the Hindi note whose
   vowels Qt writes in the order they are drawn; no marked-content is left open.
B  Rendered (pdftoppm): the joined Arabic note is drawn as in the PDF made without the window (the same words, the
   same place: about as much ink), and so is each other note: no boxes and nothing missing."""

import os
import re
import shutil
import subprocess

import FreeCAD as App
from PySide import QtCore, QtGui
from PySide6 import QtTest

from Fission180Tests.gui import drawing_input as d
from Fission180Tests.gui import harness as h
from Fission180Tests.headless import sheet_letters_check as letters

OUT = os.path.join(d.OUT, "pdf_scripts")
NOTO = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
DPI = 100
state = {}


def drawing_made():
    from fission180 import drawing_ui

    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT, exist_ok=True)
    state["opened"] = d.record_opener()
    if os.path.isfile(NOTO):
        QtGui.QFontDatabase.addApplicationFont(NOTO)
    doc = App.newDocument("Scripts")
    state["page"] = letters.sheet(doc)
    drawing_ui.open_drawing(state["page"])


def command():
    h.ribbon("Export PDF")


def dialog():
    from fission180 import drawing_ui

    dlg = drawing_ui.ExportDialog.last
    if not h.check("the Export PDF dialog", dlg is not None and dlg.isVisible()):
        return
    d.type_into(dlg.name, "scripts")
    d.type_into(dlg.folder, OUT)
    QtTest.QTest.mouseClick(dlg.export_button, QtCore.Qt.LeftButton)
    QtCore.QCoreApplication.processEvents()


def a_written():
    from fission180 import drawing_pdf_core, export_report, sheet_letters
    from fission180 import drawing_pdf_objects as po

    path = state["path"] = os.path.join(OUT, "scripts.pdf")
    if not h.check("the PDF is written", os.path.isfile(path), os.listdir(OUT)):
        return
    have = state["have"] = [c for c, t in letters.WORDS.items() if sheet_letters.shape(t) is not None]
    print("[Fission 180] fonts here for %s" % ", ".join(have), flush=True)
    h.check("Hindi and Arabic have a font everywhere", {"hi", "ar"} <= set(have), have)
    lost = [i for i in export_report.losses(App.ActiveDocument, state["page"], "drawing_pdf") if i["key"] == "boxes"]
    h.check("the report says it when there is no font", bool(lost) == (len(have) < len(letters.WORDS)), lost)
    with open(path, "rb") as handle:
        read = po.read(handle.read())
    ops = [o.op for o in po.operations(drawing_pdf_core.page_content(read, read.pages()[0]))]
    h.check("marked content closed", ops.count(b"BDC") == ops.count(b"EMC"), (ops.count(b"BDC"), ops.count(b"EMC")))
    # (a letter without a font is a small square for Qt, filled: the space TechDraw ends a Hindi note with was one)
    shapes = drawing_pdf_core.page_content(read, read.pages()[0]).split(b"\nf\n")
    real = QtGui.QFontInfo(QtGui.QFont()).family()
    h.check("the window's own font is still its own", "Devanagari" not in real, real)
    squares = [one for one in shapes if re.search(rb"(?:\n[-\d. ]+ [ml]){5}\nh$", one) and _square(one)]
    h.check("no square where a letter should be", not squares or len(have) < len(letters.WORDS), squares[:1])
    found = letters.words_of(path)
    if found is None:
        print("[Fission 180] pdftotext not installed: the PDF's text is not checked", flush=True)
        return
    for code in have:
        count = found.count(letters.wanted(code))
        h.check("%s found: the note, the leader, the title block, the tables" % code, count >= 4, (count, ascii(found[-1500:])))


def _square(path):
    spots = [tuple(float(v) for v in line.split()[:2]) for line in path.split(b"\n")[-6:-1]]
    wide, high = (max(p[i] for p in spots) - min(p[i] for p in spots) for i in (0, 1))
    return wide > 20.0 and abs(wide - high) < 0.01


def picture(path, name):
    prefix = os.path.join(OUT, name)
    subprocess.run(["pdftoppm", "-r", str(DPI), "-png", "-singlefile", path, prefix], capture_output=True, timeout=120)
    image = QtGui.QImage(prefix + ".png")
    return None if image.isNull() else image


def ink(image, x0, y0, x1, y1):
    k = DPI / 25.4
    return sum(
        255 - QtGui.qGray(image.pixel(px, py))
        for px in range(int(x0 * k), int(x1 * k))
        for py in range(int((297.0 - y1) * k), int((297.0 - y0) * k))
    )


def b_rendered():
    from fission180 import drawing_pdf_plain

    if not os.path.isfile(state.get("path") or "") or shutil.which("pdftoppm") is None:
        print("[Fission 180] pdftoppm not installed: the PDF's pictures are not checked", flush=True)
        return
    other = os.path.join(OUT, "without_window.pdf")
    drawing_pdf_plain.export([state["page"]], other)
    window, plain = picture(state["path"], "window"), picture(other, "without_window")
    for i, code in enumerate(letters.WORDS):
        if code not in state["have"]:
            continue
        for what, (x, y), wide in (("note", letters.NOTES_AT, 35.0), ("leader", letters.LEADERS_AT, 50.0)):
            y -= i * letters.STEP
            box = (x - (wide if what == "note" else 2.0), y - 4.0, x + wide, y + 6.0)
            a, b = ink(window, *box), ink(plain, *box)
            h.check("%s %s drawn alike in both PDFs" % (code, what), b > 2000 and 0.6 < a / max(b, 1) < 1.7, (a, b))


h.run("drawing_pdf_scripts", [drawing_made, command, dialog, a_written, b_rendered], paced_by="state")
