# SPDX-License-Identifier: LGPL-2.1-or-later
"""Chinese, Japanese, Korean, Hindi and Arabic on a drawing's sheet, the part without Qt: the letters as a font
of the PDF (drawing_pdf_font.DrawnLetters), how wide they are, whose fonts they need, a DXF's text styles.
With Qt and FreeCAD: test_sheet_letters_freecad.py, the scenario drawing_pdf_scripts."""

import os
import sys
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import drawing_core, drawing_pdf_font, language_fonts, sheet_letters  # noqa: E402
from fission180 import drawing_pdf_core as pc  # noqa: E402
from fission180 import drawing_pdf_objects as po  # noqa: E402
from fission180 import drawing_pdf_plain as plain  # noqa: E402

JA = "穴 深さ"
AR = "سلام"


def letter(text, wide=1000.0):
    path = (("m", 0.0, 0.0), ("l", 500.0, 0.0), ("c", 600.0, 0.0, 600.0, 700.0, 500.0, 700.0))
    return sheet_letters.Letter(text, wide, () if text == " " else path)


def shape(text):
    """Stands in for Qt: every letter a small drawing; Arabic from the right, its lam-alef one letter."""
    parts = ["م", "لا", "س"] if text == AR else list(text)
    letters = [letter(part) for part in parts]
    return sheet_letters.Shape(1000.0 * len(letters), letters, text == AR)


class Letters(unittest.TestCase):
    def setUp(self):
        self.font = drawing_pdf_font.StandardFont()

    def built(self, *texts, shape=shape):
        drawn = drawing_pdf_font.DrawnLetters()
        ink = plain.SheetInk((297.0, 210.0), self.font, shape=shape, drawn=drawn)
        for i, (text, align) in enumerate(texts):
            ink.text(100.0, 50.0 + 20.0 * i, 3.5, text, "TEXT", align)
        doc = po.read(plain.build([ink], self.font, drawn))
        return doc, doc.pages()[0]

    def fonts(self, doc, page):
        fonts = doc.get(doc.get(doc.objects[page][b"Resources"])[b"Font"])
        return {bytes(k).decode(): doc.get(v) for k, v in fonts.items()}

    def test_the_letters_are_in_the_file_and_can_be_found(self):
        doc, page = self.built((JA, "center"), (AR, "left"))
        runs = pc.text_runs(doc, page)
        self.assertEqual([r["text"] for r in runs], [JA, "ملاس"])
        size = 3.5 / 0.7373
        self.assertAlmostEqual(runs[0]["boxes"][0][0] / pc.MM, 100.0 - 2.0 * size, delta=0.05)  # in the middle
        fonts = self.fonts(doc, page)
        self.assertEqual(sorted(fonts), ["F0", "FL0"])
        own = fonts["FL0"]
        self.assertEqual(own[b"Subtype"], b"Type3")
        self.assertEqual(own[b"LastChar"], 6)  # seven letters: 穴, a space, 深, さ and three Arabic ones
        drawing = doc.stream_data(doc.get(own[b"CharProcs"])[b"g0"].num)
        self.assertIn(b"600 0 600 700 500 700 c", drawing)
        self.assertTrue(drawing.rstrip().endswith(b"h f"))

    def test_each_letter_once_and_256_a_font(self):
        text = "".join(chr(0x4E00 + i) for i in range(300))
        doc, page = self.built((text, "left"), (text, "left"))
        self.assertEqual(sorted(self.fonts(doc, page)), ["F0", "FL0", "FL1"])
        self.assertEqual([r["text"] for r in pc.text_runs(doc, page)], [text, text])

    def test_latin_sheets_are_the_same_bytes(self):
        texts = (("GENERAL TOLERANCES", "center"), ("Ø20 é", "right"))
        ours, _page = self.built(*texts)
        ink = plain.SheetInk((297.0, 210.0), self.font)
        for i, (text, align) in enumerate(texts):
            ink.text(100.0, 50.0 + 20.0 * i, 3.5, text, "TEXT", align)
        self.assertEqual(ours.write(), po.read(plain.build([ink], self.font)).write())

    def test_without_a_font_as_before(self):
        doc, page = self.built((JA, "left"), shape=lambda _text: None)
        self.assertIn(b"/ActualText", pc.page_content(doc, page))
        self.assertEqual(sorted(self.fonts(doc, page)), ["F0"])

    def test_over_a_drawn_text_the_letters_have_no_outlines(self):
        blank = drawing_pdf_font.DrawnLetters("SFLetters", drawn=False)
        item = {"text": AR, "x": 10, "y": 10, "size": 5, "width": 30.0, "letters": shape(AR).letters}
        content, _links, _used = pc.overlay([item], self.font, (297.0, 210.0), [0, 0, 842, 595], blank)
        self.assertIn(b"/SFLetters0 ", content)
        self.assertNotIn(b"ActualText", content)
        self.assertIn(b"200 Tz", content)  # three letters of 5 mm on the 30 mm they are drawn
        doc = po.Document({}, {}, {}, b"1.5")
        font = doc.get(blank.objects(doc)[b"SFLetters0"])
        drawing = zlib.decompress(doc.streams[font[b"CharProcs"][b"g0"].num])
        self.assertEqual(drawing, b"1000.0 0 0.0 0.0 0.0 0.0 d1")

    def test_printed_hindi_says_what_it_is(self):
        drawn = drawing_pdf_font.DrawnLetters()
        # (Qt: "ि" before its letter, a joined letter says nothing)
        mixed = [letter(c) for c in "िकनारे ि"] + [letter("")]
        ink = plain.SheetInk((297.0, 210.0), self.font, shape=lambda _t: sheet_letters.Shape(9000.0, mixed, False), drawn=drawn)
        ink.text(10.0, 50.0, 3.5, "किनारे कि", "TEXT")
        doc = po.read(plain.build([ink], self.font, drawn))
        page = doc.pages()[0]
        content = pc.page_content(doc, page)
        said = pc.say_notes(content, doc, page, ["तीन", "M8 किनारे कि (2x)"])
        self.assertIn(b"/ActualText " + po.serialize(po.text_string("किनारे कि")) + b" >> BDC\nBT", said)
        self.assertEqual(said.count(b"BDC"), said.count(b"EMC"))
        self.assertEqual(pc.say_notes(content, doc, page, ["तीन"]), content)  # (another text: left as it is)
        self.assertEqual(pc.say_notes(content, doc, page, [JA]), content)


class Widths(unittest.TestCase):
    def test_wide_letters_count_double_and_signs_nothing(self):
        for text, count in (("GENERAL é Ж", 11), ("穴あけ", 6), ("모따기", 6), ("कि", 2), ("के", 1), ("M8 穴", 5), ("كَتَبَ", 3)):
            self.assertEqual(drawing_core.letter_count(text), count, text)

    def test_a_table_has_room_for_them(self):
        columns = drawing_core.fitted_columns([{"Description": "六角穴付きボルト呼び径長さ寸法表面処理"}])
        width = {c[0]: c[2] for c in columns}["Description"]
        self.assertGreater(width, 19 * drawing_core.TABLE_TEXT * drawing_core.FONT_SIZE * 0.95)

    def test_whose_font(self):
        self.assertEqual(language_fonts.codes_of("Plate Ø20 é Ж"), [])
        self.assertEqual(language_fonts.codes_of("直径")[0], "zh-CN")
        self.assertEqual(language_fonts.codes_of("直径", "ja")[0], "ja")
        self.assertEqual(language_fonts.codes_of("直径の", "zh-CN")[0], "ja")
        self.assertEqual(language_fonts.codes_of("모 直")[0], "ko")
        self.assertEqual(language_fonts.codes_of("किM8"), ["hi"])
        self.assertEqual(language_fonts.codes_of("حM8"), ["ar"])


class Notes(unittest.TestCase):
    def test_an_arabic_line_is_turned_and_comes_back(self):
        line = "إزالة الحواف M8"
        turned = drawing_core.note_line(line)
        self.assertEqual(turned, "\u202b" + line + "\u202c")
        self.assertEqual(drawing_core.note_line(turned), turned)
        self.assertEqual(drawing_core.said_line(turned), line)
        for other in ("M8 إزالة", "穴 M8", "किM8", "NOTE 1", "", "20"):
            self.assertEqual(drawing_core.note_line(other), other)
            self.assertEqual(drawing_core.said_line(other), other)


class Dxf(unittest.TestCase):
    def text(self, *values):
        dxf = drawing_core.DxfWriter()
        for value in values:
            dxf.text(1.0, 2.0, 3.5, value, "TEXT")
        return dxf.to_text()

    def test_foreign_texts_name_a_font(self):
        out = self.text("Plate", "穴あけ", "سلام")
        self.assertIn("  0\nSTYLE\n  2\nFONT_JA\n", out)
        self.assertIn("  3\narial.ttf\n", out)
        self.assertEqual(out.count("  7\nFONT_"), 2)
        texts = [codes[1][0] for kind, codes in drawing_core.read_dxf_entities(out) if kind == "TEXT"]
        self.assertEqual(texts, ["Plate", "穴あけ", "سلام"])

    def test_latin_ones_do_not(self):
        self.assertNotIn("STYLE", self.text("Plate", "Ø20 é Ж ″"))


if __name__ == "__main__":
    unittest.main()
