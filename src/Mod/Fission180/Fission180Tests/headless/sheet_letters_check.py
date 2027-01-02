# SPDX-License-Identifier: LGPL-2.1-or-later
"""Chinese, Japanese, Korean, Hindi and Arabic on a drawing, in its PDF made without the window: real FreeCAD;
run by Fission180Tests/unit/test_sheet_letters_freecad.py (once with this computer's fonts, once with DejaVu Sans only).
Prints "letters check BAD <what>" for every failed check and "letters check done <n>" at the end.

An A3 of the filleted block: each text as a note and as a leader note, in the title block, the parts list (the body's
name) and the revision table; one turned by 90 degrees; a long Japanese note 50 mm wide.

1 Every text a font here has the letters of can be found in the PDF, whole and in order, and no box is in it; one
  without a font is named in the export's report, with the package to install (Hindi and Arabic: never, we bring
  fonts for them).
2 The file stays small: outlines of the letters used, no whole font.
3 The picture an AI gets writes the same letters.
4 The long note breaks into lines of 50 mm.
5 A sheet with Latin letters only has no such font in it."""

import os
import re
import shutil
import subprocess
import tempfile

import FreeCAD as App

from Fission180Tests.gui import drawing_fixtures as fx
from fission180 import drawing, drawing_annot, drawing_pdf_core, drawing_pdf_export, drawing_revisions, drawing_sheets
from fission180 import drawing_pdf_objects as po

WORDS = {
    "zh-CN": "倒角去毛刺 直角",
    "ja": "バリ取り 深さ20 直径",
    "ko": "모따기 및 디버링",
    "hi": "किनारे चिकने करें क्षेत्र",
    "ar": "إزالة الحواف الحادة M8",
}
LONG = "この長い注記は五十ミリの幅で折り返されるはずですから確認してください"
NOTES_AT, LEADERS_AT = (300.0, 250.0), (200.0, 245.0)
STEP = 12.0
_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("letters check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def sheet(doc):
    """The drawing with all of them."""
    body = fx.block(doc)
    page = drawing.create_drawing(doc, [body], sheet="A3")
    view = drawing.add_base_view(page, [body], 130, 190, "Top", scale=1.0)
    for i, text in enumerate(WORDS.values()):
        drawing.add_text(page, [text], (NOTES_AT[0], NOTES_AT[1] - i * STEP))
        drawing_annot.add_annotation(page, {"kind": "leader", "lines": [text], "off": [LEADERS_AT[0], LEADERS_AT[1] - i * STEP]})
    keys = ("Material", "Title", "CheckedBy", "DrawnBy", "Description")
    drawing.set_title(page, dict(zip(keys, WORDS.values())))
    body.Label = WORDS["ja"]
    drawing.add_parts_list(page, view, (20, 285), balloons=False)
    table = drawing_revisions.add_revision_table(page)
    drawing_revisions.add_revision(table, WORDS["ar"], WORDS["zh-CN"])
    drawing_revisions.add_revision(table, WORDS["hi"], WORDS["ko"])
    drawing.add_text(page, [LONG], (60, 110), width=50)
    doc.recompute()
    return page


def wanted(code):
    """What has to be found of a text. (A reader takes the line as one from left to right: the "M8" that stands left
    of the Arabic words comes first.)"""
    return flat(WORDS[code].replace("M8", "") if code == "ar" else WORDS[code])


def words_of(path):
    """What another program finds in the PDF, without its spaces; None: no such program here."""
    if shutil.which("pdftotext") is None:
        return None
    found = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=60).stdout
    return flat(found.decode("utf-8", "replace"))


def flat(text):
    import unicodedata

    text = unicodedata.normalize("NFKC", text)  # (Arabic letters as they are joined: one text for both)
    return "".join(c for c in text if not c.isspace() and unicodedata.category(c) != "Cf")


def main():
    from fission180 import export_report, sheet_letters
    from fission180.ai import drawing_picture

    folder = tempfile.mkdtemp(prefix="fission180-letters-")
    doc = App.newDocument("Scripts")
    page = sheet(doc)
    path = os.path.join(folder, "scripts.pdf")
    drawing_sheets.export_pdf(page, path)
    have = {code: text for code, text in WORDS.items() if sheet_letters.shape(text) is not None}
    print("letters check: fonts here for %s" % ", ".join(have), flush=True)
    _print({"hi", "ar"} <= set(have), "fonts for Hindi and Arabic everywhere", have)
    with open(path, "rb") as handle:
        data = handle.read()
    read = po.read(data)
    content = drawing_pdf_core.page_content(read, read.pages()[0])
    runs = [r["text"] for r in drawing_pdf_core.text_runs(read, read.pages()[0])]
    for code, text in have.items():
        want = text if code != "ar" else None
        if want:
            _print(sum(want in r for r in runs) >= 3, "%s in the PDF" % code, runs)
    found = words_of(path)
    for code in have:
        if found is not None:
            _print(found.count(wanted(code)) >= 3, "%s found by another program" % code, ascii(found))
    boxes = len(re.findall(rb"/ActualText", content))
    _print(bool(boxes) == (len(have) < len(WORDS)), "no box for a letter with a font", boxes)
    _print(len(data) < 200000, "a small file", len(data))

    lost = [i for i in export_report.losses(doc, page, "drawing_pdf") if i["key"] == "boxes"]
    if len(have) == len(WORDS):
        _print(not lost, "nothing to say about fonts", lost)
    else:
        _print(len(lost) == 1 and "fonts-noto-cjk" in lost[0]["text"], "the report names the package", lost)
        _print("boxes" in (lost or [{"text": ""}])[0]["text"], "... and says what is wrong", lost)
    _print(not [i for i in export_report.losses(doc, page, "drawing_dxf") if i["key"] == "boxes"], "a DXF has the texts")

    from fission180 import drawing_pdf_font

    font, _why = drawing_pdf_font.load(drawing_pdf_export.font_path())
    for code, text in WORDS.items():
        drawn = drawing_picture.letters(text, 10.0, 10.0, 3.5, "center", 0.0, font)
        _print((drawn is not None) == (code in have), "%s in the AI's picture" % code, drawn)

    lines = drawing._wrapped(LONG, 3.5, 50.0)
    _print("".join(lines) == LONG and len(lines) >= 4, "a long note breaks", lines)
    _print(max(drawing.text_width(one, 3.5) for one in lines) <= 50.0, "... within its width", lines)

    plain = App.newDocument("Latin")
    other = drawing.create_drawing(plain, [fx.block(plain)], sheet="A4")
    drawing.add_text(other, ["GENERAL TOLERANCES Ø20 é Ж"], (60, 60))
    path = os.path.join(folder, "latin.pdf")
    drawing_sheets.export_pdf(other, path)
    with open(path, "rb") as handle:
        _print(b"/Type3" not in handle.read(), "Latin letters as before")
    shutil.rmtree(folder, ignore_errors=True)
    print("letters check done %d" % _count[0], flush=True)
