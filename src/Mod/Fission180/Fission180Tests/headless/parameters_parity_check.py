# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parameters, the parity round of 2026-12-22 (docs/fission180/dev/hunt-reports/parameters-and-speed.md),
in real FreeCAD without a window; run by Fission180Tests/unit/test_parameters_parity_freecad.py.
Prints "params BAD <what>" for every failed check and "params done <n>" at the end.
"""

import math
import os
import shutil
import tempfile
import traceback

import FreeCAD as App

_count = [0]
GROESSE = "Gr\u00f6\u00dfe"


def _print(ok, what, detail=""):
    _count[0] += 1
    text = "params %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else ascii(detail))
    print("\n" + text.encode("ascii", "backslashreplace").decode(), flush=True)


FORMULAS = {
    "QA": ("if(W > 30 mm; 5; 9 mm)", lambda w, n: 5 if w > 30 else 9),
    "QB": ("if(and(W > 30 mm; N < 9; N > 1); 25 mm; 9 mm)", lambda w, n: 25 if w > 30 and 1 < n < 9 else 9),
    "QC": ("if(or(N = 5; not(N > 2)); 1; if(N > 3; 2; 3))", lambda w, n: 1 if n == 5 or n <= 2 else 2 if n > 3 else 3),
    "QD": ("sign(N - 4) * 2 + 1", lambda w, n: (2 if n >= 4 else 0) + 1),
    "QE": ("if(N; 4; 6)", lambda w, n: 4 if n else 6),
    "QF": ("log(100) * 1 mm + ln(exp(N))", lambda w, n: 2 + n),
    "QG": (GROESSE + " * if(not(and(N > 3; W > 30)); 1; 2)", lambda w, n: 10 * (2 if n > 3 and w > 30 else 1)),
    "QH": ("min(W; if(N>3;100;1))", lambda w, n: min(w, 100 if n > 3 else 1)),
    "QI": ("if(or(and(N > 3; W > 30); N = 0); 7; 8)", lambda w, n: 7 if (n > 3 and w > 30) or n == 0 else 8),
}  # fmt: skip


def case_logic_means_the_same_after_opening():
    """Each formula worked out here in Python for seven pairs of values: as typed, after saving and
    opening the design, and typed again as it is shown."""
    from fission180 import parameters as p

    doc = App.newDocument("Logic")
    p.add_user(doc, "W", "mm", "40")
    p.add_user(doc, "N", "", "5")
    p.add_user(doc, GROESSE, "mm", "10")
    for name, (text, _f) in FORMULAS.items():
        p.add_user(doc, name, "mm", text)

    def shown():
        return {row["name"]: row["expression"] for row in p.user_parameters(doc)}

    def check(what):
        for w, n in ((40, 5), (10, 5), (40, 0), (10, 0), (40, 2), (40, 3), (25, 9)):
            p.set_user(doc, "W", "%s mm" % w)
            p.set_user(doc, "N", str(n))
            doc.recompute()
            bad = {
                name: (p.value_of(doc, name), f(w, n))
                for name, (_t, f) in FORMULAS.items()
                if abs(p.value_of(doc, name) - f(w, n)) > 1e-9
            }
            _print(not bad, "%s, W %s, N %s" % (what, w, n), bad)

    first = shown()
    check("as typed")
    folder = tempfile.mkdtemp(prefix="fission180_params_")
    path = os.path.join(folder, "Logic.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    check("opened again")
    _print(shown() == first, "the formulas read as before", (first, shown()))
    for name in FORMULAS:
        p.set_user(doc, name, first[name])
    check("typed as shown")
    shutil.rmtree(folder, ignore_errors=True)


def case_a_formula_with_log_made_before():
    """FreeCAD's log(x) in an older design is the natural logarithm: the same value, shown as ln."""
    from fission180 import parameters as p

    doc = App.newDocument("OldLog")
    p.add_user(doc, "Old", "", "1")
    p.container(doc).setExpression("Old", "log(100)")
    doc.recompute()
    _print(abs(p.value_of(doc, "Old") - math.log(100)) < 1e-12, "its value stays", p.value_of(doc, "Old"))
    row = p.user_parameters(doc)[0]
    _print(row["expression"] == "ln(100)", "it reads ln(100)", row)


def case_the_first_formula():
    """The first parameter with a formula has its value at once, and a division by 0 is refused
    (it was only looked at once another formula was there)."""
    from fission180 import parameters as p, parameters_core as core

    doc = App.newDocument("First")
    p.add_user(doc, "Wide", "mm", "5")
    p.add_user(doc, "Twice", "mm", "Wide * 2")
    _print(abs(p.value_of(doc, "Twice") - 10) < 1e-9, "10 at once", p.value_of(doc, "Twice"))
    doc = App.newDocument("Endless")
    p.add_user(doc, "Five", "", "5")
    try:
        p.add_user(doc, "Quotient", "mm", "100 mm / (Five - 5)")
        _print(False, "refused")
    except core.ParameterError as exc:
        _print("division by 0" in str(exc), "refused in words", exc)
    _print(p.user_names(doc) == ["Five"], "nothing left behind", p.user_names(doc))


def case_said_in_words():
    """What cannot be worked out is refused with its reason, and nothing changes."""
    from fission180 import parameters as p, parameters_core as core

    doc = App.newDocument("Words")
    for name, text in (("Aa", "10"), ("Bb", "Aa * 2"), ("Cc", "Bb + 1"), (GROESSE, "Cc")):
        p.add_user(doc, name, "mm", text)
    before = p.user_rows(doc)
    for name, text, words in (
        ("Aa", "Aa + 1", "'Aa' cannot be worked out from itself"),
        ("Aa", "Cc + 1", "Cc uses Bb, Bb uses Aa"),
        ("Aa", GROESSE + " / 2", GROESSE + " uses Cc, Cc uses Bb, Bb uses Aa"),
        ("Bb", "sqrt(Aa)", "a root needs a number or an area"),
        ("Bb", "Aa * Aa", "area"),
        ("Bb", "Aa +", "ends too early"),
        ("Bb", "(Aa", "')' is missing"),
        ("Bb", "Az", "Az"),
        ("Bb", "foo(3)", "not a function"),
        ("Bb", "1 / 0", "division by 0"),
        ("Bb", "random()", "random"),
    ):
        try:
            p.set_user(doc, name, text)
            _print(False, "refused: %s = %s" % (name, text))
        except core.ParameterError as exc:
            _print(words in str(exc), "%s = %s: %s" % (name, text, words), exc)
    try:
        p.add_user(doc, "Dd", "mm", " ")
        _print(False, "an empty value is refused")
    except core.ParameterError as exc:
        _print("Type a value" in str(exc), "an empty value: said", exc)
    _print(p.user_rows(doc) == before, "nothing changed", p.user_rows(doc))


def case_renamed_everywhere():
    """A rename reaches the parameters and the sketch (their formulas):
    a new name with accents, one FreeCAD reads as a unit (N), and back."""
    from fission180 import parameters as p

    builder = _design("Renamed")
    doc = builder.doc
    for old, new in (("Width", GROESSE), (GROESSE, "N"), ("N", "\u0394x"), ("\u0394x", "Width")):
        p.rename_user(doc, old, new)
        doc.recompute()
        rows = {r["name"]: r for r in p.user_rows(doc)}
        _print(rows["Depth"]["expression"] == new + " / 2", "Depth says %s" % new, rows["Depth"])
        _print(rows[new]["comment"] == "the long side" and rows[new]["favorite"], "comment and star")
        for size in (50, 40):
            p.set_user(doc, new, str(size))
            doc.recompute()
            volume = builder.body.Shape.Volume
            _print(abs(volume - size * size / 2 * 12.7) < 1e-6, "%s = %d: the box" % (new, size), volume)


def _design(name):
    """A box Width x Depth x Height; Depth = Width / 2, Angle and Count beside."""
    from fission180 import parameters as p
    from Fission180Tests.golden.builder import Builder

    builder = Builder(App.newDocument(name))
    doc = builder.doc
    p.add_user(doc, "Width", "mm", "40", "the long side")
    p.add_user(doc, "Depth", "mm", "Width / 2")
    p.add_user(doc, "Height", "in", "0.5", 'half an inch, "exactly"; see drawing')
    p.add_user(doc, "Angle", "deg", "30", favorite=False)
    p.add_user(doc, "Count", "", "3")
    builder.run(
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 40, 20], "name": "b"}]}
    )
    builder.run({"op": "extrude", "id": "e1", "profile": "s1", "distance": 12.7})
    builder.run(
        {"op": "edit", "target": "s1", "expressions": {"b.width": "Width", "b.height": "Depth"}}
    )
    builder.run({"op": "edit", "target": "e1", "expressions": {"distance": "Height"}})
    return builder


def case_csv_out_and_in():
    """Out of one design into an empty one: the same parameters. Changed in a spreadsheet and in again:
    the part follows (60 x 30 x 25.4)."""
    from fission180 import parameters as p, parameters_csv as c

    builder = _design("CsvOut")
    doc = builder.doc
    text = c.text_of(doc)
    _print(
        text.splitlines()[0] == "Name,Unit,Expression,Value,Comments,Favorite", "Fusion's columns", text
    )
    fresh = App.newDocument("CsvIn")
    items = c.plan(fresh, c.rows(text))
    _print([i["state"] for i in items] == ["new"] * 5, "all new in an empty design", items)
    c.apply(fresh, items)
    _print(p.user_rows(fresh) == p.user_rows(doc), "the same there", (p.user_rows(fresh), p.user_rows(doc)))
    _print(
        all(i["state"] == "same" for i in c.plan(doc, c.rows(text))), "in the first: nothing to do"
    )

    edited = (
        "Name;Unit;Expression;Value;Comments;Favorite\r\n"
        "Width;mm;Total - 40;;the long side;true\r\n"  # (Total comes further down)
        "Height;in;1;;;\r\n"
        "Total;mm;100;100;" + GROESSE + ";false\r\n"
        "Bad;mm;Nothing * 2;;;\r\n"
        "Angle;mm;3;;;\r\n"
        "Width;mm;5;;;\r\n"
        "sin;mm;5;;;\r\n"
        "Speed;km/h;5;;;\r\n"
    )
    items = c.plan(doc, c.rows(edited))
    states = [i["state"] for i in items]
    _print(states[:4] == ["changed", "changed", "new", "refused"], "what each row does", states)
    _print(all(i["why"] for i in items if i["state"] == "refused"), "each refused one says why", items)
    _print(states[5:] == ["refused"] * 3, "twice, a function's name, an unknown unit", states)
    doc.UndoMode = 1
    doc.openTransaction("Import")
    count = c.apply(doc, [i for i in items if i["name"] != "Angle"])
    doc.commitTransaction()
    doc.recompute()
    _print(count == 3, "three rows done", count)
    volume = builder.body.Shape.Volume
    _print(abs(volume - 60 * 30 * 25.4) < 1e-6, "the box is 60 x 30 x 25.4", volume)
    rows = {r["name"]: r for r in p.user_rows(doc)}
    _print(rows["Total"]["comment"] == GROESSE and not rows["Total"]["favorite"], "comment and star")
    doc.undo()
    doc.recompute()
    _print(abs(builder.body.Shape.Volume - 40 * 20 * 12.7) < 1e-6, "one Undo: the box as before")
    _print("Total" not in p.user_names(doc), "... and no Total")


def case_csv_that_would_break_the_part():
    """A Height of 0 would leave no solid: nothing is imported, not the good rows either."""
    from fission180 import parameters as p, parameters_core as core, parameters_csv as c

    builder = _design("CsvBreaks")
    doc = builder.doc
    before, volume = p.user_rows(doc), builder.body.Shape.Volume
    items = c.plan(doc, c.rows("Name,Unit,Expression\nCount,,7\nNew_One,mm,5\nHeight,in,0\n"))
    try:
        c.apply(doc, items)
        _print(False, "refused")
    except core.ParameterError as exc:
        _print("would break" in str(exc) or "Height" in str(exc), "refused, naming what", exc)
    _print(p.user_rows(doc) == before, "every parameter as before", p.user_rows(doc))
    _print(abs(builder.body.Shape.Volume - volume) < 1e-9, "the part as before")


def case_csv_files():
    """The files people have: Excel's marks and code pages, no header, no table at all."""
    from fission180 import parameters_csv as c

    folder = tempfile.mkdtemp(prefix="fission180_params_")
    path = os.path.join(folder, "p.csv")
    line = "Name;Unit;Expression\r\n%s;mm;2,5\r\n" % GROESSE
    for encoding in ("utf-8", "utf-8-sig", "cp1252", "utf-16"):
        with open(path, "wb") as handle:
            handle.write(line.encode(encoding))
        _print(c.load(path)[0]["name"] == GROESSE, "written as %s" % encoding, c.load(path))
    found = c.rows("Width,mm,40,long side\nDepth,mm,Width/2,\n")
    _print([r["text"] for r in found] == ["40", "Width/2"], "no header (Parameter I/O)", found)
    for data, words in (
        (b"", "empty"),
        (b"PK\x03\x04", "spreadsheet"),
        (b"hello\n", "No columns"),
        (b"a,b\n1,2\n", "no Name column"),
        (b"Name,Unit\nA,mm\n", "no Expression"),
        (b"Name,Unit,Expression\n", "no parameters"),
    ):
        with open(path, "wb") as handle:
            handle.write(data)
        try:
            c.load(path)
            _print(False, "refused: %r" % data)
        except c.CsvError as exc:
            _print(words in str(exc), "said in words: %s" % words, exc)
    shutil.rmtree(folder, ignore_errors=True)


CASES = [
    case_logic_means_the_same_after_opening,
    case_a_formula_with_log_made_before,
    case_the_first_formula,
    case_said_in_words,
    case_renamed_everywhere,
    case_csv_out_and_in,
    case_csv_that_would_break_the_part,
    case_csv_files,
]


def main():
    for case in CASES:
        try:
            case()
        except Exception as exc:
            print(traceback.format_exc().encode("ascii", "backslashreplace").decode())
            _print(False, "%s raised %s: %s" % (case.__name__, type(exc).__name__, exc))
        for name in list(App.listDocuments()):
            App.closeDocument(name)
    print("\nparams done %d" % _count[0], flush=True)
