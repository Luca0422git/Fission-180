# SPDX-License-Identifier: LGPL-2.1-or-later
"""The PDF of a sheet made without the window (fission180/drawing_pdf_plain.py): plain Python,
read back with Fission 180's own PDF reader."""

import base64
import os
import struct
import sys
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from fission180 import drawing_pdf_core as pc  # noqa: E402
from fission180 import drawing_pdf_font, drawing_pdf_plain as plain  # noqa: E402
from fission180 import drawing_pdf_objects as po  # noqa: E402

MM = 72.0 / 25.4


def png(width, height, kind, rows, ways):
    """An 8 bit PNG whose rows are written with the given filters (0 to 4)."""
    count = {2: 3, 6: 4}[kind]
    out, before = b"", bytes(width * count)
    for row, way in zip(rows, ways):
        line = bytearray()
        for i, value in enumerate(row):
            left = row[i - count] if i >= count else 0
            up, corner = before[i], before[i - count] if i >= count else 0
            guess = left + up - corner
            near = min((left, up, corner), key=lambda v: abs(guess - v))
            line.append((value - (0, left, up, (left + up) // 2, near)[way]) & 255)
        out += bytes([way]) + bytes(line)
        before = row

    def chunk(name, body):
        return (
            struct.pack(">I", len(body)) + name + body + struct.pack(">I", zlib.crc32(name + body))
        )

    head = struct.pack(">IIBBBBB", width, height, 8, kind, 0, 0, 0)
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head)
    return data + chunk(b"IDAT", zlib.compress(out)) + chunk(b"IEND", b"")


class PlainPdf(unittest.TestCase):
    def setUp(self):
        self.font = drawing_pdf_font.StandardFont()

    def sheet(self):
        return plain.SheetInk((297.0, 210.0), self.font)

    def read(self, *inks):
        doc = po.read(plain.build(list(inks), self.font))
        return doc, doc.pages()

    def test_a_page_as_big_as_the_sheet(self):
        a, b = self.sheet(), plain.SheetInk((420.0, 297.0), self.font)
        doc, pages = self.read(a, b)
        self.assertEqual(len(pages), 2)
        boxes = [doc.objects[n][b"MediaBox"] for n in pages]
        for box, (w, h) in zip(boxes, ((297.0, 210.0), (420.0, 297.0))):
            self.assertAlmostEqual(box[2], w * MM, places=2)
            self.assertAlmostEqual(box[3], h * MM, places=2)

    def test_lines_true_to_size_on_their_layers(self):
        ink = self.sheet()
        ink.line(10.0, 20.0, 90.0, 20.0, "VISIBLE")
        ink.line(10.0, 30.0, 90.0, 30.0, "HIDDEN")
        ink.pen = 0.7
        ink.line(5.0, 5.0, 292.0, 5.0, "SHEET")
        doc, pages = self.read(ink)
        text = pc.page_content(doc, pages[0]).decode("latin-1")
        visible = text[text.index("/SFvisible BDC") : text.index("EMC")]
        self.assertIn("%.3f %.3f m %.3f %.3f l S" % (10 * MM, 20 * MM, 90 * MM, 20 * MM), visible)
        self.assertIn("%.3f w [] 0 d" % (0.5 * MM), visible)  # 0.5 mm
        hidden = text[text.index("/SFhidden BDC") :]
        self.assertIn("%.3f w [%.2f %.2f] 0 d" % (0.25 * MM, 3 * MM, 1.5 * MM), hidden)
        self.assertIn("%.3f w [] 0 d" % (0.7 * MM), text[text.index("/SFborder BDC") :])
        names = [
            po.decode_text_string(o[b"Name"])
            for o in doc.objects.values()
            if isinstance(o, dict) and o.get(b"Type") == b"OCG"
        ]
        self.assertEqual(names, ["Visible Edges", "Hidden Edges", "Border and Title Block"])

    def test_a_circle_is_round(self):
        ink = self.sheet()
        ink.circle(100.0, 100.0, 10.0, "VISIBLE")
        path = [
            float(v) / MM
            for v in ink.parts["visible"][1]
            .replace(" c", "")
            .replace(" m", "")
            .replace(" s", "")
            .split()
        ]
        points = list(zip(path[::2], path[1::2]))
        at = points[0]
        for i in range(1, len(points), 3):  # (each quarter's middle lies on the circle too)
            p1, p2, end = points[i : i + 3]
            mid = [(at[k] + 3 * p1[k] + 3 * p2[k] + end[k]) / 8.0 for k in (0, 1)]
            for x, y in (mid, end):
                self.assertAlmostEqual(((x - 100) ** 2 + (y - 100) ** 2) ** 0.5, 10.0, delta=0.01)
            at = end

    def test_texts_can_be_found_and_stand_where_asked(self):
        ink = self.sheet()
        ink.text(100.0, 50.0, 3.5, "GENERAL TOLERANCES", "TEXT", "center")
        ink.text(20.0, 60.0, 3.5, "80", "DIMENSIONS", "center", 90.0)
        doc, pages = self.read(ink)
        runs = {r["text"]: r["boxes"] for r in pc.text_runs(doc, pages[0])}
        # (the reader takes a turned text letter by letter)
        self.assertEqual(set(runs), {"GENERAL TOLERANCES", "8", "0"})
        wide = self.font.width("GENERAL TOLERANCES") / 1000.0 * 3.5 / 0.7373
        left = runs["GENERAL TOLERANCES"][0][0] / MM
        self.assertAlmostEqual(left, 100.0 - wide / 2.0, delta=0.05)
        self.assertLess(runs["8"][0][0] / MM, 20.0)  # turned: its foot is at x = 20

    def test_a_logo_with_a_clear_background(self):
        rows = [bytes([255, 0, 0, 255, 0, 255, 0, 128]), bytes([0, 0, 255, 0, 9, 8, 7, 255])]
        for ways in ((0, 0), (1, 2), (3, 4)):
            raw = png(2, 2, 6, rows, ways)
            width, height, colours, rgb, alpha = plain._png(raw)
            self.assertEqual((width, height, colours), (2, 2, 3))
            self.assertEqual(rgb, bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 9, 8, 7]), ways)
            self.assertEqual(alpha, bytes([255, 128, 0, 255]), ways)
        ink = self.sheet()
        ink.image(10.0, 10.0, 34.0, 20.0, "data:image/png;base64," + base64.b64encode(raw).decode())
        doc, pages = self.read(ink)
        images = [
            o for o in doc.objects.values() if isinstance(o, dict) and o.get(b"Subtype") == b"Image"
        ]
        self.assertEqual(len(images), 2)  # the picture and its mask
        self.assertTrue(any(b"SMask" in o for o in images))

    def test_a_picture_of_another_kind_does_no_harm(self):
        ink = self.sheet()
        ink.image(
            10.0, 10.0, 34.0, 20.0, "data:image/gif;base64," + base64.b64encode(b"GIF89a").decode()
        )
        ink.line(0.0, 0.0, 1.0, 1.0, "VISIBLE")
        _doc, pages = self.read(ink)
        self.assertEqual(len(pages), 1)

    def test_an_empty_sheet(self):
        _doc, pages = self.read(self.sheet())
        self.assertEqual(len(pages), 1)


if __name__ == "__main__":
    unittest.main()
