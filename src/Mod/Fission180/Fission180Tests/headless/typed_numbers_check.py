# SPDX-License-Identifier: LGPL-2.1-or-later
"""Typed numbers in a real design (FreeCAD, no window), where FreeCAD's own reader stands behind
Fission 180's: a value box's reader, Change Parameters, a CSV file, a configuration's cell, the
AI's sizes. "1,000" was 1 in all of them. Run by unit/test_typed_numbers_freecad.py. Prints "typed
numbers BAD <what>" and "typed numbers done <n>"."""

import traceback

import FreeCAD as App

from fission180 import configurations as conf
from fission180 import parameters, parameters_file

REFUSED = ("1,000", "12,500 mm", "5 + 1,250", "1 000", "1,5,5", "1,00,000")
TAKEN = {
    "2,5": 2.5,
    "1.000,5": 1000.5,
    "1,000.5 mm": 1000.5,
    "1,234,567": 1234567.0,
    "1/2": 0.5,
    "1 1/2 in": 38.1,
    "2*(1 + 1,5)": 5.0,
    "1 in + 2,5 mm": 27.9,
}
_count = [0]


def check(ok, what, detail=""):
    _count[0] += 1
    if not ok:
        print("typed numbers BAD %s: %s" % (what, detail), flush=True)


def refused(work, what):
    try:
        got = work()
    except Exception as exc:
        text = str(exc)
        said = "type it" in text or "is not a" in text or "cannot" in text
        check(isinstance(exc, ValueError) and said, what + ": refused in words", repr(exc))
        return
    check(False, what, "taken as %r" % (getattr(got, "value", got),))


def value_boxes(doc):
    for text in REFUSED:
        refused(lambda t=text: parameters.read(doc, t, "length"), "a value box, %r" % text)
    for text, wanted in TAKEN.items():
        got = parameters.read(doc, text, "length").value
        check(abs(got - wanted) < 1e-6, "a value box, %r" % text, got)


def user_parameters(doc):
    parameters.add_user(doc, "width", "mm", "2,5")
    check(abs(parameters.read(doc, "width", "length").value - 2.5) < 1e-9, "a parameter of 2,5")
    refused(lambda: parameters.add_user(doc, "long", "mm", "1,000"), "a parameter of 1,000")
    check("long" not in parameters.user_names(doc), "and none is left behind")


def csv_file(doc):
    head = "Name,Unit,Expression,Comments\n"
    rows = parameters_file.rows_of(
        head + 'good,mm,"2,5",fine\nquoted,mm,"1,000",no\nbare,mm,1,000,no\nplain,mm,1000,"a, b"\n'
    )
    done, left = parameters_file.import_rows(doc, rows)
    check(sorted(done) == ["good", "plain"], "a CSV file: what comes in", (done, left))
    why = dict(left)
    check("1000 or 1" in why.get("quoted", ""), "CSV, quoted 1,000: both readings", why)
    check("quotes" in why.get("bare", ""), "CSV, 1,000 without quotes: said", why)
    rows = parameters_file.rows_of("Name;Unit;Expression\nitalian;mm;2,5\n")
    parameters_file.import_rows(doc, rows)
    got = parameters.read(doc, "italian", "length").value
    check(abs(got - 2.5) < 1e-9, "a file with ; and decimal commas", got)


def a_cell(doc):
    conf.create(doc)
    (width,) = conf.add_columns(doc, [conf.aspect_for(doc, "parameter", name="width")])
    row = conf.load(doc)["rows"][0]["id"]
    refused(lambda: conf.set_cell(doc, row, width, "1,000"), "a configuration's cell")
    conf.set_cell(doc, row, width, "3,5")
    got = parameters.read(doc, "width", "length").value
    check(abs(got - 3.5) < 1e-9, "a cell of 3,5", got)


def the_ai():
    from fission180.ai import headless

    for text, wanted in (("1,000", None), ("2,5", 2.5)):
        steps = [
            {"op": "sketch", "id": "s", "plane": "XY", "rectangle": {"size": [10, 10]}},
            {"op": "extrude", "id": "e", "sketch": "s", "distance": text},
        ]
        before = {d.Name for d in App.listDocuments().values()}
        App.newDocument("TypedAI")
        answer = headless.call("run_steps", {"steps": steps})
        solids = [
            o.Shape.BoundBox.ZLength
            for o in App.ActiveDocument.Objects
            if o.TypeId == "PartDesign::Body" and o.Shape.Solids
        ]
        if wanted is None:
            check(not any(abs(z - 1.0) < 1e-6 for z in solids), "the AI's 1,000 is no 1", solids)
            check(answer["is_error"], "the AI is told", answer["text"][:300])
        else:
            fine = answer["is_error"] or any(abs(z - wanted) < 1e-6 for z in solids)
            check(fine, "the AI's %s" % text, (solids, answer["text"][:300]))
        for name in {d.Name for d in App.listDocuments().values()} - before:
            App.closeDocument(name)


def main():
    doc = App.newDocument("TypedNumbers")
    for step in (value_boxes, user_parameters, csv_file, a_cell):
        try:
            step(doc)
        except Exception:
            check(False, "%s ran" % step.__name__, traceback.format_exc())
    App.closeDocument(doc.Name)
    try:
        the_ai()
    except Exception:
        check(False, "the_ai ran", traceback.format_exc())
    print("typed numbers done %d" % _count[0], flush=True)
