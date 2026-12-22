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


def case_texts():
    """Text parameters: in a sketch's Text and in each other; renamed, refused, out and in as CSV,
    saved and opened."""
    from fission180 import parameters as p, parameters_core as core, parameters_csv as c
    from fission180 import text

    builder = _design("Texts")
    doc = builder.doc
    p.add_user(doc, "Version", "", "7")
    p.add_user(doc, "Serial", "text", "Unit A", "on the label")
    p.add_user(doc, "Label_Text", "text", "Serial + ' / ' + Version")
    rows = {r["name"]: r for r in p.user_rows(doc)}
    _print(rows["Serial"]["expression"] == "'Unit A'", "plain words get quotes", rows["Serial"])
    _print(rows["Label_Text"]["value"] == "Unit A / 7", "joined", rows["Label_Text"])
    _print([r["name"] for r in p.user_rows(doc)][-2:] == ["Serial", "Label_Text"], "in order")
    spec = dict(text.default_spec(), text="'No. ' + Label_Text", width=90, frame_height=10)
    alone = dict(spec, text="Serial")
    builder.run({"op": "sketch", "id": "s2", "plane": "XY", "geometry": []})
    sketch = builder.objects["s2"]
    made, single = text.make(sketch, spec), text.make(sketch, alone)
    doc.recompute()
    wide = lambda o: round(o.Shape.BoundBox.XLength, 6)  # noqa: E731
    first = wide(made), wide(single)
    p.set_user(doc, "Serial", "'Unit ABCDEF'")
    doc.recompute()
    _print(wide(made) > first[0] and wide(single) > first[1], "both texts follow", (first, wide(made)))
    p.set_user(doc, "Serial", "'Unit A'")
    doc.recompute()
    _print((wide(made), wide(single)) == first, "and back")
    for name, words in (("Serial", "Label_Text"), ("Label_Text", "the text in"), ("Version", "Label_Text")):
        try:
            p.remove_user(doc, name)
            _print(False, "%s is used: not deleted" % name)
        except core.ParameterError as exc:
            _print(words in str(exc), "%s is used by %s" % (name, words), exc)
    for name, value, words in (
        ("Serial", "'a' + Label_Text", "itself"),
        ("Serial", "'a", "not closed"),
        ("Serial", "'a' + Nowhere", "not a parameter"),
        ("Width", "Serial * 2", "is a text"),
    ):
        try:
            p.set_user(doc, name, value)
            _print(False, "refused: %s = %s" % (name, value))
        except core.ParameterError as exc:
            _print(words in str(exc), "%s = %s: %s" % (name, value, words), exc)
    for name in ("Serial", "Version"):
        try:
            p.add_user(doc, name, "mm", "5")
            _print(False, "%s twice" % name)
        except core.ParameterError as exc:
            _print("exists" in str(exc), "%s exists" % name, exc)
    p.rename_user(doc, "Version", GROESSE)
    p.rename_user(doc, "Serial", "N")
    p.rename_user(doc, "Label_Text", "Plate_Text")
    doc.recompute()
    _print(p.parameters_text.source(doc, "Plate_Text") == "N + ' / ' + " + GROESSE, "a text follows the names")
    _print((made.Text, single.Text) == ("'No. ' + Plate_Text", "N"), "the sketch's texts too", made.Text)
    _print((wide(made), wide(single)) == first, "the same letters")
    fresh = App.newDocument("TextsIn")
    c.apply(fresh, c.plan(fresh, c.rows(c.text_of(doc))))
    _print(p.user_rows(fresh) == p.user_rows(doc), "out and in as CSV", p.user_rows(fresh))
    p.add_user(fresh, "Loose", "text", "12")
    p.set_unit(fresh, "Loose", "mm")
    _print(p.value_of(fresh, "Loose") == 12, "the text 12 made 12 mm")
    p.set_unit(fresh, "Loose", "text")
    _print(p.parameters_text.value(fresh, "Loose") == "12", "and a text again")
    folder = tempfile.mkdtemp(prefix="fission180_params_")
    path = os.path.join(folder, "Texts.FCStd")
    before = p.user_rows(doc)
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    _print(p.user_rows(doc) == before, "opened again: the same", p.user_rows(doc))
    p.set_user(doc, "N", "'Unit ABCDEF'")
    doc.recompute()
    grown = [wide(o) for o in doc.Objects if text.is_text(o)]
    _print(grown[0] > first[0] and grown[1] > first[1], "and they still follow", grown)
    shutil.rmtree(folder, ignore_errors=True)


def case_derived():
    """The parameters of a design derived into another: names with accents and N, inches, a text; used
    in formulas there, changed in the source, updated; the name already taken gets _1; Break Link."""
    from fission180 import derive, parameters as p, parameters_core as core

    folder = tempfile.mkdtemp(prefix="fission180_params_")
    path = os.path.join(folder, "Source.FCStd")
    source = App.newDocument("Source")
    for name, unit, value in (
        (GROESSE, "mm", "12"),
        ("N", "", "4"),
        ("Height", "in", "2"),
        ("Half", "mm", GROESSE + " / 2"),
        ("Serial", "text", "'Rev ' + N"),
        ("Width", "mm", "7"),
    ):
        p.add_user(source, name, unit, value)
    source.recompute()
    source.saveAs(path)
    doc = App.newDocument("Target")
    p.add_user(doc, "Width", "mm", "100")
    data = derive.read_source(path)
    keys = [key for key in data["items"] if key.startswith("parameter:")]
    _print(len(keys) == 6, "six to choose from", keys)
    labels = [r["label"] for r in data["rows"]]
    _print(GROESSE in labels and "N" in labels, "with their own names", labels)
    master = derive.derive(doc, data, keys)
    doc.recompute()
    names = [GROESSE, "N", "Height", "Half", "Serial", "Width_1"]
    _print(sorted(p.derived_names(doc)) == sorted(names), "all here", p.derived_names(doc))
    rows = {r["name"]: r for r in p.derived_rows(doc)}
    _print(rows["Height"]["display"] == "2" and rows["Height"]["unit"] == "in", "2 in", rows["Height"])
    _print(rows["Serial"]["value"] == "Rev 4", "the text", rows["Serial"])
    p.add_user(doc, "Sum", "mm", GROESSE + " * N + Half + Width_1 + Width")
    p.add_user(doc, "Plate", "text", "'No. ' + Serial")
    doc.recompute()
    _print(abs(p.value_of(doc, "Sum") - (48 + 6 + 7 + 100)) < 1e-9, "161 mm", p.value_of(doc, "Sum"))
    for change in (
        lambda: p.set_user(doc, GROESSE, "3"),
        lambda: p.rename_user(doc, "N", "M1"),
        lambda: p.remove_user(doc, "Serial"),
    ):
        try:
            change()
            _print(False, "a derived one is changed in its source")
        except core.ParameterError as exc:
            _print("comes from another design" in str(exc), "a derived one: changed there", exc)
    p.set_user(source, GROESSE, "20")
    p.set_user(source, "N", "5")
    source.recompute()
    source.save()
    derive.update(master)
    doc.recompute()
    _print(abs(p.value_of(doc, "Sum") - (100 + 10 + 7 + 100)) < 1e-9, "217 mm", p.value_of(doc, "Sum"))
    _print(p.parameters_text.value(doc, "Plate") == "No. Rev 5", "the text follows")
    derive.break_link(master)
    p.set_user(doc, GROESSE, "10")
    p.set_user(doc, "Serial", "'X'")
    doc.recompute()
    _print(abs(p.value_of(doc, "Sum") - (50 + 10 + 7 + 100)) < 1e-9, "its own after Break Link")
    _print(p.parameters_text.value(doc, "Plate") == "No. X", "the text too")
    shutil.rmtree(folder, ignore_errors=True)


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
    case_texts,
    case_derived,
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
