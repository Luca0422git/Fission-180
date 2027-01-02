# SPDX-License-Identifier: LGPL-2.1-or-later
"""A table of cells written to and read from a spreadsheet's file: CSV and XLSX. Pure Python, with
nothing but csv, zipfile and xml of Python itself (track D2).

A grid is a list of lines, a line a list of cells. To write, a cell is a str, a number or None. What
is read is a list of `Cell`s: the text as the spreadsheet shows or keeps it, the number when it is
one, and `problem`, why the cell cannot be used (a date Excel made of "1/2", "#REF!", a formula
that was never worked out). Nothing is guessed.
"""

import csv
import datetime
import io
import os
import re
import zipfile
from collections import namedtuple
from xml.etree import ElementTree
from xml.sax.saxutils import escape
from .i18n import tr

MAX_BYTES = 20_000_000
MAX_PART = 100_000_000  # one part of an XLSX once unpacked
MAX_LINES, MAX_COLUMNS = 20_000, 2_000
Cell = namedtuple("Cell", "text number problem", defaults=(None, ""))
# comma: numbers in it have a decimal comma; note: what the person should know of the choice of sheet
Sheet = namedtuple("Sheet", "lines comma note", defaults=("",))
EMPTY = Cell("")


class SheetError(ValueError):
    """The file cannot be used, in words for the person."""


# -- CSV ---------------------------------------------------------------------------------------
# a table program works out a text that begins like a formula ("-width / 2"): an apostrophe in front
# says it is a text, and it is taken off again
_LIKE_A_FORMULA = re.compile(r"'*[=+\-@\t\r]")
_GUARDED = re.compile(r"'+[=+\-@\t\r]")


def number_words(number):
    """60.0 as "60", 0.1 + 0.2 as "0.3"."""
    text = "%.12g" % number
    return "0" if text == "-0" else text


def csv_text(lines):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    for line in lines:
        cells = []
        for cell in line:
            if cell is None:
                cells.append("")
            elif isinstance(cell, str):
                cells.append("'" + cell if _LIKE_A_FORMULA.match(cell) else cell)
            else:
                cells.append(number_words(cell))
        writer.writerow(cells)
    return out.getvalue()


def _decoded(data):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def _delimiter(text):
    """What stands between the cells of the first line that has any (outside quotes)."""
    line = next((x for x in text.splitlines() if x.strip(' ,;\t"')), "")
    bare = re.sub(r'"[^"]*"', "", line)
    counts = {d: bare.count(d) for d in (",", ";", "\t")}
    best = max(counts, key=counts.get)
    return best if counts[best] else ","


def read_csv(data):
    if b"\x00" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise SheetError(tr("This is no CSV file: save the table as CSV or as XLSX first."))
    text = _decoded(data)
    delimiter = _delimiter(text)
    lines = []
    try:
        for line in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            _check_size(len(lines), len(line))
            cells = [c.strip() for c in line]
            lines.append([Cell(c[1:] if _GUARDED.match(c) else c) for c in cells])
    except csv.Error as exc:
        raise SheetError(tr("The file could not be read: {error}", error=str(exc)))
    return Sheet(lines, delimiter == ";" or _has_decimal_commas(lines))


def _has_decimal_commas(lines):
    """Some number in it can only have a decimal comma ("77,5") and none a decimal point: "1.250" is
    1250 there, not 1.25 (a German sheet copied out with tabs)."""
    commas = points = False
    for line in lines:
        for cell in line:
            if cell.number is None and cell.text:
                commas = commas or bool(re.fullmatch(r"[-+\u2212]?[\d.]*\d,(\d{1,2}|\d{4,})", cell.text))
                points = points or bool(re.fullmatch(r"[-+\u2212]?[\d,]*\d\.(\d{1,2}|\d{4,})", cell.text))
    return commas and not points


def _check_size(line, columns):
    if line > MAX_LINES or columns > MAX_COLUMNS:
        raise SheetError(tr("The table in the file is too big (over {max_lines} lines or {max_columns} columns).", max_lines="%d" % (MAX_LINES,), max_columns="%d" % (MAX_COLUMNS,)))


# -- XLSX, written -----------------------------------------------------------------------------
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_PACK = "http://schemas.openxmlformats.org/package/2006"
_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml."
_PARTS = {
    "[Content_Types].xml": _HEAD + '<Types xmlns="%s/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" ContentType="%ssheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="%sworksheet+xml"/>'
    '<Override PartName="/xl/styles.xml" ContentType="%sstyles+xml"/>'
    "</Types>" % (_PACK, _TYPE, _TYPE, _TYPE),
    "_rels/.rels": _HEAD + '<Relationships xmlns="%s/relationships">'
    '<Relationship Id="rId1" Type="%s/officeDocument" Target="xl/workbook.xml"/>'
    "</Relationships>" % (_PACK, _REL),
    "xl/_rels/workbook.xml.rels": _HEAD + '<Relationships xmlns="%s/relationships">'
    '<Relationship Id="rId1" Type="%s/worksheet" Target="worksheets/sheet1.xml"/>'
    '<Relationship Id="rId2" Type="%s/styles" Target="styles.xml"/>'
    "</Relationships>" % (_PACK, _REL, _REL),
    # style 0: as it comes; 1: the headings, bold; 2: a text (Excel leaves "1/2" typed there alone)
    "xl/styles.xml": _HEAD + '<styleSheet xmlns="%s">'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="49" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyNumberFormat="1"/>'
    '<xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    "</styleSheet>" % _MAIN,
}  # fmt: skip
_NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def column_letters(index):
    """0 is A, 26 is AA."""
    letters = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def _text_xml(text):
    return escape(_NOT_XML.sub("", text).replace("\r", ""))


def xlsx_bytes(lines, title="Sheet", choices=None, texts=()):
    """An XLSX file with one sheet: the first line is its headings (bold, always in view).
    choices: {column index: [text]}, a list to pick from below the heading. texts: columns in which
    whatever is typed stays a text (a name "1-2", a part number "007")."""
    rows, widths = [], {}
    for r, line in enumerate(lines):
        cells = []
        for c, cell in enumerate(line):
            if cell is None or cell == "":
                continue
            ref = "%s%d" % (column_letters(c), r + 1)
            words = cell if isinstance(cell, str) else number_words(cell)
            widths[c] = max(widths.get(c, 8), min(50, len(words) + 2))
            if isinstance(cell, str):
                cells.append(
                    '<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                    % (ref, 1 if r == 0 else 2, _text_xml(cell))
                )
            else:
                cells.append('<c r="%s"><v>%s</v></c>' % (ref, words))
        rows.append('<row r="%d">%s</row>' % (r + 1, "".join(cells)))
    cols = "".join(
        '<col min="%d" max="%d" width="%d" customWidth="1"%s/>'
        % (c + 1, c + 1, w, ' style="2"' if c in texts else "")
        for c, w in sorted(widths.items())
    )
    lists = []
    for c, words in sorted((choices or {}).items()):
        joined = ",".join(words)
        if any("," in w or '"' in w for w in words) or len(joined) > 250:
            continue  # (Excel's list of words has no way to write these)
        lists.append(
            '<dataValidation type="list" allowBlank="1" sqref="%s2:%s1000">'
            "<formula1>%s</formula1></dataValidation>"
            % (column_letters(c), column_letters(c), escape('"%s"' % joined))
        )
    sheet = (
        _HEAD + '<worksheet xmlns="%s"><sheetViews><sheetView workbookViewId="0">'
        '<pane xSplit="1" ySplit="1" topLeftCell="B2" activePane="bottomRight" state="frozen"/>'
        "</sheetView></sheetViews>%s<sheetData>%s</sheetData>%s</worksheet>"
        % (
            _MAIN,
            "<cols>%s</cols>" % cols if cols else "",
            "".join(rows),
            '<dataValidations count="%d">%s</dataValidations>' % (len(lists), "".join(lists))
            if lists
            else "",
        )
    )
    name = re.sub(r"[\[\]:*?/\\']", " ", _NOT_XML.sub("", title)).strip()[:31] or "Sheet"
    book = (
        _HEAD + '<workbook xmlns="%s" xmlns:r="%s"><sheets><sheet name="%s" sheetId="1" r:id="rId1"/>'
        "</sheets></workbook>" % (_MAIN, _REL, escape(name, {'"': "&quot;"}))
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as pack:
        for part, text in _PARTS.items():
            pack.writestr(part, text)
        pack.writestr("xl/workbook.xml", book)
        pack.writestr("xl/worksheets/sheet1.xml", sheet)
    return out.getvalue()


# -- XLSX, read --------------------------------------------------------------------------------
def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _part(pack, name):
    """An XML part, or None when the file has none of that name."""
    try:
        info = pack.getinfo(name)
    except KeyError:
        return None
    if info.file_size > MAX_PART:
        raise SheetError(tr("The file is too big to be a configuration table."))
    data = pack.read(info)
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:  # (no spreadsheet program writes one)
        raise SheetError(tr("The file is not a plain XLSX file."))
    return ElementTree.fromstring(data)


def _kids(node, name):
    return [k for k in node if _local(k.tag) == name] if node is not None else []


def _kid(node, name):
    return next(iter(_kids(node, name)), None)


def _attribute(node, name):
    """An attribute by its name without the namespace ("id" of r:id, whichever r is)."""
    for key, value in node.attrib.items():
        if _local(key) == name and key != name:
            return value
    return node.attrib.get(name)


def _words(node):
    """The text of a shared or inline string: its runs, without the readings above them (rPh)."""
    if node is None:
        return ""
    return "".join(
        (part.text or "") if _local(part.tag) == "t" else "".join(t.text or "" for t in _kids(part, "t"))
        for part in node
        if _local(part.tag) in ("t", "r")
    )


_DATE_IDS = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))


def _date_styles(root):
    """The numbers of the cell styles that show a number as a date or a time."""
    if root is None:
        return set()
    own = {}
    for fmt in _kids(_kid(root, "numFmts"), "numFmt"):
        code = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]|_.|\*.', "", fmt.get("formatCode", ""))
        own[fmt.get("numFmtId")] = bool(re.search(r"[ymdhs]", code, re.I)) and "general" not in code.lower()
    found = set()
    for i, xf in enumerate(_kids(_kid(root, "cellXfs"), "xf")):
        number = xf.get("numFmtId", "0")
        if own.get(number, number.isdigit() and int(number) in _DATE_IDS):
            found.add(i)
    return found


def _position(ref, line, column):
    """(line, column) from 0 of "B7"; where it would stand when a cell does not say."""
    found = re.fullmatch(r"([A-Z]{1,3})(\d{1,7})", ref or "")
    if found is None:
        return line, column
    index = 0
    for letter in found.group(1):
        index = index * 26 + ord(letter) - 64
    return int(found.group(2)) - 1, index - 1


def _date_words(number, from_1904):
    try:
        start = datetime.datetime(1904, 1, 1) if from_1904 else datetime.datetime(1899, 12, 30)
        day = start + datetime.timedelta(days=number)
        return day.strftime("%Y-%m-%d") if number >= 1 else day.strftime("%H:%M")
    except (OverflowError, ValueError):
        return number_words(number)


def _cell(node, strings, dates, from_1904):
    kind = node.get("t", "n")
    if kind == "inlineStr":
        return Cell(_words(_kid(node, "is")).strip())
    value = _kid(node, "v")
    text = (value.text or "") if value is not None else ""
    if not text and _kid(node, "f") is not None and kind != "str":
        return Cell("", None, tr("it is a formula whose result is not in the file: open the file in the "
                    "spreadsheet program and save it once"))  # fmt: skip
    if kind == "s":
        try:
            return Cell(strings[int(text)].strip())
        except (ValueError, IndexError):
            return Cell("", None, tr("the file is damaged there"))
    if kind == "e":
        return Cell(text, None, tr("the spreadsheet says {error} there", error=text))
    if kind == "b":
        return Cell("TRUE" if text.strip() == "1" else "FALSE")
    if kind == "d":
        return Cell(text, None, tr("the spreadsheet made a date of it: format the cell as Text and type it again"))
    if kind == "str" or not text.strip():
        return Cell(text.strip())
    try:
        number = float(text)
    except ValueError:
        return Cell(text.strip())
    style = node.get("s", "0")
    if style.isdigit() and int(style) in dates:
        return Cell(
            _date_words(number, from_1904),
            None,
            tr("the spreadsheet made a date of it: format the cell as Text and type it again"),
        )
    return Cell(number_words(number), number)


def _sheet_lines(root, strings, dates, from_1904):
    lines, line_at = [], -1
    for row in _kids(_kid(root, "sheetData"), "row"):
        number = row.get("r", "")
        line_at = int(number) - 1 if number.isdigit() and int(number) else line_at + 1
        column_at = -1
        for node in _kids(row, "c"):
            at, column_at = _position(node.get("r"), line_at, column_at + 1)
            cell = _cell(node, strings, dates, from_1904)
            if cell == EMPTY:
                continue
            _check_size(at, column_at)
            while len(lines) <= at:
                lines.append([])
            line = lines[at]
            line += [EMPTY] * (column_at + 1 - len(line))
            line[column_at] = cell
    _mark_merged(root, lines)
    return lines


def _mark_merged(root, lines):
    """Cells merged into one have one value, in the first of them; what the others are meant to have is
    not in the file. Said, in the lines that have something of their own."""
    for merged in _kids(_kid(root, "mergeCells"), "mergeCell"):
        ends = (merged.get("ref", "") + ":").split(":")[:2]
        (top, left), (bottom, right) = _position(ends[0], -1, -1), _position(ends[1], -1, -1)
        if min(top, left, bottom, right) < 0 or top >= len(lines):
            continue
        first = lines[top][left] if left < len(lines[top]) else EMPTY
        if first == EMPTY:
            continue
        for at in range(top, min(bottom + 1, len(lines))):
            line = lines[at]
            if at > top and not any(cell.text for cell in line):
                continue
            for column in range(left, min(right + 1, MAX_COLUMNS)):
                if (at, column) == (top, left):
                    continue
                line += [EMPTY] * (column + 1 - len(line))
                if line[column] == EMPTY:
                    line[column] = Cell(
                        "",
                        None,
                        tr("it is merged with {cell} ({content}): split the cells and fill each one", cell=ends[0], content=first.text),
                    )


def _sheet_parts(pack, book):
    """[(part, name)] of the workbook's sheets: the one in front when it was saved, the others in the
    order of their tabs, hidden ones last."""
    targets = {}
    for rel in _kids(_part(pack, "xl/_rels/workbook.xml.rels"), "Relationship"):
        target = rel.get("Target", "")
        full = target.lstrip("/") if target.startswith("/") else "xl/" + target
        targets[rel.get("Id")] = os.path.normpath(full).replace("\\", "/")
    front = _kid(_kid(book, "bookViews"), "workbookView")
    front = front.get("activeTab", "0") if front is not None else "0"
    opened, shown, hidden = [], [], []
    for at, sheet in enumerate(_kids(_kid(book, "sheets"), "sheet")):
        part = targets.get(_attribute(sheet, "id"))
        if part:
            visible = sheet.get("state", "visible") == "visible"
            place = opened if visible and str(at) == front else shown if visible else hidden
            place.append((part, sheet.get("name", "")))
    return opened + shown + hidden


def read_xlsx(data, wanted=None):
    """The first sheet for which wanted(lines) is true, else the first one. When more than one is, the
    note says which one it is."""
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise SheetError(tr("This is an old Excel file (.xls) or one with a password: save it as XLSX without one."))
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as pack:
            book = _part(pack, "xl/workbook.xml")
            if book is None:
                raise SheetError(tr("This is no XLSX file: save the table as XLSX or as CSV first."))
            strings = [_words(s) for s in _kids(_part(pack, "xl/sharedStrings.xml"), "si")]
            dates = _date_styles(_part(pack, "xl/styles.xml"))
            props = _kid(book, "workbookPr")
            from_1904 = props is not None and props.get("date1904", "0") in ("1", "true")
            first, hits = None, []
            for part, name in _sheet_parts(pack, book):
                root = _part(pack, part)
                if root is None:
                    continue
                lines = _sheet_lines(root, strings, dates, from_1904)
                first = lines if first is None else first
                if wanted is None:
                    break
                if wanted(lines):
                    hits.append((name, lines))
            if hits:
                (name, lines), more = hits[0], ", ".join("'%s'" % n for n, _l in hits[1:])
                note = tr("The sheet '{name}' is read, not {others}, which has a table too.", name=name, others=more) if more else ""
                return Sheet(lines, _has_decimal_commas(lines), note)
    except SheetError:
        raise
    except (zipfile.BadZipFile, ElementTree.ParseError, NotImplementedError, RuntimeError, OSError, EOFError,
            ValueError) as exc:  # fmt: skip
        raise SheetError(tr("The file is damaged, or no XLSX file: {error}", error=str(exc)))
    except Exception as exc:  # (zlib.error)
        raise SheetError(tr("The file is damaged: {error}", error=str(exc)))
    if first is None:
        raise SheetError(tr("The file has no sheet."))
    return Sheet(first, False)


# -- the files ---------------------------------------------------------------------------------
def read_file(path, wanted=None):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise SheetError(tr("The file is too big to be a configuration table."))
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        why = exc.strerror or str(exc)
        if isinstance(exc, PermissionError):
            raise SheetError(tr("The file could not be read: {error} (is it open in the spreadsheet program? Close it there first)", error=why))
        raise SheetError(tr("The file could not be read: {error}", error=why))
    if data.startswith((b"PK", b"\xd0\xcf\x11\xe0")):  # (whatever it is called)
        return read_xlsx(data, wanted)
    if path.lower().endswith(".xlsx"):
        raise SheetError(tr("The file is damaged, or no XLSX file."))
    return read_csv(data)


def write_file(path, lines, title="Sheet", choices=None, texts=()):
    """`lines` into `path`, by its ending; whole or not at all."""
    if path.lower().endswith(".csv"):
        data = csv_text(lines).encode("utf-8-sig", "replace")  # (Excel reads accents right)
    else:
        data = xlsx_bytes(lines, title, choices, texts)
    part = path + ".part"
    try:
        with open(part, "wb") as handle:
            handle.write(data)
        os.replace(part, path)
    except OSError as exc:
        try:
            os.remove(part)
        except OSError:
            pass
        why = exc.strerror or str(exc)
        if isinstance(exc, PermissionError):
            raise SheetError(tr("The file could not be written: {error} (is it open in the spreadsheet program?)", error=why))
        raise SheetError(tr("The file could not be written: {error}", error=why))
