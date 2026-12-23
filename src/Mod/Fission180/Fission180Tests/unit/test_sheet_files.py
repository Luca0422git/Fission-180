# SPDX-License-Identifier: LGPL-2.1-or-later
"""CSV and XLSX files (fission180/sheet_files.py). fixtures/configurations_by_libreoffice.xlsx was
made by openpyxl and saved again by LibreOffice 24: shared texts, a worked out formula (=B3*2), a
date, a division by zero, a sheet of notes before the table."""

import io
import os
import tempfile
import unittest
import zipfile

from fission180 import sheet_files as sheets

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixtures", "configurations_by_libreoffice.xlsx")
GRID = [
    ["Configuration", "length (mm)", "Part Number"],
    ["Short", 50, "007"],
    ['A, "B" & <C>', 0.1 + 0.2, "1/2"],
    ["=1+1", -3.5, None],
    ["Zeile\nzwei ü €", 1e-7, "-x"],
]
READ = [
    ["Configuration", "length (mm)", "Part Number"],
    ["Short", "50", "007"],
    ['A, "B" & <C>', "0.3", "1/2"],
    ["=1+1", "-3.5", ""],
    ["Zeile\nzwei ü €", "1e-07", "-x"],
]


def texts(sheet):
    width = max(len(line) for line in sheet.lines)
    return [[c.text for c in line] + [""] * (width - len(line)) for line in sheet.lines]


def packed(**parts):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as pack:
        for name, text in parts.items():
            pack.writestr(name, text)
    return out.getvalue()


class RoundTrip(unittest.TestCase):
    def test_csv(self):
        text = sheets.csv_text(GRID)
        self.assertIn("'=1+1", text)  # (a spreadsheet would work it out)
        self.assertIn("'-x", text)
        self.assertNotIn("'-3.5", text)  # (a number stays one)
        self.assertEqual(texts(sheets.read_csv(text.encode("utf-8-sig"))), READ)

    def test_xlsx(self):
        self.assertEqual(texts(sheets.read_xlsx(sheets.xlsx_bytes(GRID))), READ)

    def test_an_apostrophe_of_the_text_itself_stays(self):
        for text in ("'S'", "'-5'", "'=x", "''", "'"):
            data = sheets.csv_text([["a"], [text]]).encode("utf-8")
            self.assertEqual(sheets.read_csv(data).lines[1][0].text, text)

    def test_files_are_told_by_what_is_in_them(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "t.csv")
            with open(path, "wb") as handle:
                handle.write(sheets.xlsx_bytes(GRID))
            self.assertEqual(texts(sheets.read_file(path)), READ)
            for name in ("a.csv", "a.xlsx"):
                path = os.path.join(folder, name)
                sheets.write_file(path, GRID)
                self.assertEqual(texts(sheets.read_file(path)), READ)
            self.assertEqual(sorted(os.listdir(folder)), ["a.csv", "a.xlsx", "t.csv"])

    @unittest.skipUnless(__import__("importlib.util").util.find_spec("openpyxl"), "openpyxl not here")
    def test_another_reader(self):
        import openpyxl

        data = sheets.xlsx_bytes(GRID, "a/b:c", {1: ["x", "y"], 2: ["no, list"]}, [0])
        sheet = openpyxl.load_workbook(io.BytesIO(data)).active
        got = [[c.value for c in row] for row in sheet.iter_rows()]
        self.assertEqual(got[1], ["Short", 50, "007"])
        self.assertEqual(got[2], ['A, "B" & <C>', 0.3, "1/2"])
        self.assertEqual(got[3][0], "=1+1")
        self.assertEqual(sheet["A4"].data_type, "s")
        self.assertEqual(len(sheet.data_validations.dataValidation), 1)


class ByOthers(unittest.TestCase):
    def lines(self):
        head = lambda lines: any(c.text == "Configuration" for line in lines for c in line)
        return sheets.read_file(FIXTURE, head).lines

    def test_libreoffice(self):
        lines = self.lines()
        self.assertEqual(lines[0][0].text, "Bracket sizes, March")
        self.assertEqual([c.text for c in lines[2]], ["Short", "50", "007", "Suppressed", "r1"])
        self.assertEqual(lines[3][1].number, 100)  # =B3*2
        self.assertEqual(lines[3][2].text, "1/2")
        self.assertEqual(lines[4][0].text, "Müller & <Söhne>")
        self.assertEqual(lines[4][3].text, "TRUE")
        self.assertIn("date", lines[5][1].problem)
        self.assertEqual(lines[5][1].text, "2026-02-01")
        self.assertIn("#DIV/0!", lines[6][1].problem)

    def test_german_excel(self):
        sheet = sheets.read_csv("Name;Länge\r\nA;1,5\r\n\"a;b\";2\r\n".encode("cp1252"))
        self.assertTrue(sheet.comma)
        self.assertEqual(texts(sheet), [["Name", "Länge"], ["A", "1,5"], ["a;b", "2"]])

    def test_utf16_with_tabs(self):
        sheet = sheets.read_csv("Name\tL\r\nÄ\t2\r\n".encode("utf-16"))
        self.assertEqual(texts(sheet), [["Name", "L"], ["Ä", "2"]])

    def test_a_german_sheet_copied_out_with_tabs(self):
        sheet = sheets.read_csv("Name\tl\nA\t77,5\nB\t1.250\n".encode("utf-16"))
        self.assertTrue(sheet.comma)
        self.assertFalse(sheets.read_csv(b"Name\tl\nA\t77.5\nB\t1,250\n").comma)

    def test_merged_cells_and_two_tables(self):
        """The tab in front is read, and it is said that another has a table too."""
        row = lambda n, a, b: '<row r="%d"><c r="A%d" t="inlineStr"><is><t>%s</t></is></c>%s</row>' % (
            n, n, a, '<c r="B%d"><v>%s</v></c>' % (n, b) if b else "")  # fmt: skip
        head = '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        rows = row(1, "Name", "1") + row(2, "A", "70") + row(3, "B", "")
        merged = '<mergeCells><mergeCell ref="B2:B3"/></mergeCells></worksheet>'
        links = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        data = packed(
            **{
                "xl/workbook.xml": '<workbook xmlns:r="%s"><bookViews><workbookView activeTab="1"/></bookViews>'
                '<sheets><sheet name="Old" r:id="a"/><sheet name="New" r:id="b"/></sheets></workbook>' % links,
                "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="a" Target="worksheets/1.xml"/>'
                '<Relationship Id="b" Target="worksheets/2.xml"/></Relationships>',
                "xl/worksheets/1.xml": head + row(1, "Name", "1") + "</sheetData></worksheet>",
                "xl/worksheets/2.xml": head + rows + "</sheetData>" + merged,
            }
        )
        sheet = sheets.read_xlsx(data, lambda lines: lines[0][0].text == "Name")
        self.assertEqual([line[0].text for line in sheet.lines], ["Name", "A", "B"])
        self.assertIn("merged with B2 (70)", sheet.lines[2][1].problem)
        self.assertEqual(sheet.lines[1][1].text, "70")
        self.assertIn("'New' is read, not 'Old'", sheet.note)

    def test_lines_keep_their_number(self):
        self.assertEqual(texts(sheets.read_csv(b"a,b\n\n\nc,d\n"))[3], ["c", "d"])

    def test_a_formula_never_worked_out(self):
        book = sheets.xlsx_bytes([["a"], [5]])
        with zipfile.ZipFile(io.BytesIO(book)) as pack:
            parts = {n: pack.read(n).decode() for n in pack.namelist()}
        parts["xl/worksheets/sheet1.xml"] = parts["xl/worksheets/sheet1.xml"].replace(
            "<v>5</v>", "<f>1+4</f>"
        )
        (cell,) = sheets.read_xlsx(packed(**parts)).lines[1]
        self.assertIn("not in the file", cell.problem)


class Refused(unittest.TestCase):
    def said(self, words, data):
        with self.assertRaises(sheets.SheetError) as caught:
            (sheets.read_xlsx if data[:2] in (b"PK", b"\xd0\xcf") else sheets.read_csv)(data)
        self.assertIn(words, str(caught.exception))

    def test_what_is_no_table(self):
        whole = sheets.xlsx_bytes(GRID)
        self.said("damaged", whole[: len(whole) // 2])
        self.said("no XLSX", packed(**{"word/document.xml": "<a/>"}))
        self.said("password", b"\xd0\xcf\x11\xe0" + b"\0" * 600)
        self.said("no CSV", b"abc\0def")
        self.said("no sheet", packed(**{"xl/workbook.xml": "<workbook/>"}))

    def test_a_file_that_blows_up(self):
        bomb = '<!DOCTYPE x [<!ENTITY a "aaaa">]><workbook>&a;</workbook>'
        self.said("plain XLSX", packed(**{"xl/workbook.xml": bomb}))

    def test_a_cell_far_out(self):
        whole = sheets.xlsx_bytes([["a"]])
        with zipfile.ZipFile(io.BytesIO(whole)) as pack:
            parts = {n: pack.read(n).decode() for n in pack.namelist()}
        parts["xl/worksheets/sheet1.xml"] = parts["xl/worksheets/sheet1.xml"].replace(
            '<c r="A1"', '<c r="A1048576"'
        )
        self.said("too big", packed(**parts))

    def test_nothing_is_left_of_a_file_that_cannot_be_written(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(sheets.SheetError):
                sheets.write_file(os.path.join(folder, "no", "a.xlsx"), GRID)
            self.assertEqual(os.listdir(folder), [])


if __name__ == "__main__":
    unittest.main()
