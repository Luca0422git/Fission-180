# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's own DXF reader (dxf_read_core): a file ezdxf wrote with every case FreeCAD's reader
gets wrong, text and binary, and small files written by hand. Runs without FreeCAD."""

import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(HERE))

from Fission180Tests.fixtures.dxf_read_cases import SIZES  # noqa: E402
from fission180 import dxf_read_core as core  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures", "exchange")


def points_of(curve):
    if curve[0] == "line":
        return list(curve[1:3])
    if curve[0] == "conic":
        _k, c, u, v, a, b = curve
        turn = [a + (b - a) * i / 720.0 for i in range(721)]
        return [
            tuple(c[k] + u[k] * math.cos(t) + v[k] * math.sin(t) for k in range(3)) for t in turn
        ]
    if curve[0] == "spline":  # (de Boor is not needed: a cubic of four poles is a Bezier curve)
        _k, _degree, _knots, p, _w = curve
        out = []
        for i in range(101):
            t = i / 100.0
            w = [(1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t**3]
            out.append(tuple(sum(w[j] * p[j][k] for j in range(4)) for k in range(3)))
        return out
    return curve[1]


def sizes(drawing):
    found = {}
    for layer, curve in drawing.curves:
        points, count = found.get(layer, ([], 0))
        found[layer] = points + points_of(curve), count + 1
    return {
        layer: (
            (min(p[0] for p in pts), min(p[1] for p in pts))
            + (max(p[0] for p in pts), max(p[1] for p in pts)),
            count,
        )
        for layer, (pts, count) in found.items()
    }


def dxf(entities, header=""):
    return (
        "0\nSECTION\n2\nHEADER\n%s0\nENDSEC\n0\nSECTION\n2\nENTITIES\n%s0\nENDSEC\n0\nEOF\n"
        % (header, entities)
    ).encode("latin-1")


class DxfTests(unittest.TestCase):
    def fixture(self, name):
        with open(os.path.join(FIXTURES, name), "rb") as handle:
            return handle.read()

    def test_every_case_of_ezdxfs_file(self):
        for name in ("ezdxf_layers.dxf", "ezdxf_layers_binary.dxf"):
            drawing = core.read(self.fixture(name))
            found = sizes(drawing)
            self.assertEqual(sorted(found), sorted(SIZES), name)
            for layer, (box, count) in SIZES.items():
                self.assertEqual(found[layer][1], count, (name, layer))
                for got, want in zip(found[layer][0], box):
                    self.assertAlmostEqual(got, want, places=3, msg=(name, layer, found[layer]))
            self.assertEqual(drawing.unit_code(), 1)
            self.assertEqual((drawing.counts["TEXT"], drawing.counts["POINT"]), (1, 1))
            self.assertEqual(drawing.unsupported, {"HATCH": 1})

    def test_a_dos_code_page_and_accents_in_a_layer(self):
        page = "9\n$ACADVER\n1\nAC1012\n9\n$DWGCODEPAGE\n3\ndos850\n"
        line = "0\nLINE\n8\nPi\x8ace \\U+20AC\n10\n0\n20\n0\n11\n3\n21\n4\n"
        drawing = core.read(dxf(line, page))
        self.assertEqual(drawing.curves[0][0], "Pièce €")
        self.assertEqual(drawing.curves[0][1][2], (3.0, 4.0, 0.0))

    def test_the_line_type_of_each_curve(self):
        tables = (
            "0\nSECTION\n2\nTABLES\n0\nLTYPE\n2\nGaps\n73\n2\n49\n2.0\n49\n-1.0\n0\nLTYPE\n2\nPlain\n73\n0\n"
            "0\nLAYER\n2\nFold\n70\n0\n62\n-3\n6\nGaps\n0\nENDSEC\n0\nSECTION\n2\nBLOCKS\n0\nBLOCK\n2\nB\n10\n0\n20\n0\n%s"
            "0\nENDBLK\n0\nENDSEC\n"
        )
        line = "0\nLINE\n8\n%s\n%s10\n0\n20\n0\n11\n3\n21\n4\n"
        rows = line % ("Fold", "") + line % ("fold", "6\nPlain\n") + line % ("Cut", "") + line % ("Cut", "6\nGAPS\n")
        rows += "0\nINSERT\n8\nCut\n2\nB\n6\nGaps\n10\n0\n20\n0\n"
        drawing = core.read(tables.encode() % (line % ("0", "6\nBYBLOCK\n")).encode() + dxf(rows))
        self.assertEqual(drawing.lines, ["GAPS", "PLAIN", "CONTINUOUS", "GAPS", "GAPS"])
        self.assertEqual(drawing.dashed, {"GAPS": True, "PLAIN": False})
        self.assertLess(drawing.layers["FOLD"].number(62), 0)

    def test_a_block_that_is_not_there_is_said(self):
        drawing = core.read(dxf("0\nINSERT\n8\n0\n2\nGONE\n10\n0\n20\n0\n"))
        self.assertEqual((drawing.curves, drawing.unsupported), ([], {"INSERT": 1}))

    def test_a_block_inside_itself_ends(self):
        ring = (
            "0\nSECTION\n2\nBLOCKS\n0\nBLOCK\n2\nA\n10\n0\n20\n0\n0\nINSERT\n2\nA\n10\n1\n20\n0\n"
            "0\nENDBLK\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n0\nINSERT\n2\nA\n10\n0\n20\n0\n0\nENDSEC\n"
            "0\nEOF\n"
        )
        with self.assertRaisesRegex(core.DxfError, "without an end"):
            core.read(ring.encode())

    def test_files_that_are_none(self):
        for data in (b"", b"solid x", b"0\nSECTION\nHEADER", self.fixture("ezdxf_layers_binary.dxf")[:900]):
            with self.assertRaises(core.DxfError):
                core.read(data)

    def test_a_file_cut_off_is_not_taken_for_a_smaller_drawing(self):
        whole = self.fixture("ezdxf_layers.dxf")
        lines = whole.splitlines(True)
        for data in (whole[: len(whole) * 2 // 3], b"".join(lines[:-2])):
            with self.assertRaisesRegex(core.DxfError, "stops early"):
                core.read(data)

    def test_the_axes_of_a_skewed_ellipse(self):
        # c + (3, 1) cos t + (1, 2) sin t: the axes stand at right angles and give the same points
        u, v = (3.0, 1.0, 0.0), (1.0, 2.0, 0.0)
        a, b, shift = core.main_axes(u, v)
        self.assertAlmostEqual(core._dot(a, b), 0.0)
        self.assertGreaterEqual(core._dot(a, a), core._dot(b, b))
        for t in (0.0, 0.7, 2.0, 5.0):
            for k in range(2):
                old = u[k] * math.cos(t) + v[k] * math.sin(t)
                new = a[k] * math.cos(t - shift) + b[k] * math.sin(t - shift)
                self.assertAlmostEqual(old, new)


if __name__ == "__main__":
    unittest.main()
