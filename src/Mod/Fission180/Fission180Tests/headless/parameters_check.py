# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parameters in real FreeCAD without a window (wave 7, the book parity report): what
fission180/parameters.py does to a design, case by case. Run by
Fission180Tests/unit/test_parameters_freecad.py:

    freecadcmd -c "from Fission180Tests.headless import parameters_check as c; c.main()"

Prints one line per case, "params check <name>: ok" or "params check <name>: FAIL <what>",
and "params check done <count>" at the end.
"""

import os
import tempfile
import traceback

import FreeCAD as App

V = App.Vector
CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def near(a, b, tol=1e-9):
    return abs(float(a) - float(b)) <= tol


def expect(ok, what):
    if not ok:
        raise AssertionError(what)


def refused(fn, words):
    from fission180 import parameters_core

    try:
        fn()
    except parameters_core.ParameterError as exc:
        expect(words in str(exc), "refused with %r, wanted %r" % (str(exc), words))
        return
    raise AssertionError("not refused (wanted %r)" % words)


def holder(doc):
    from fission180 import parameters

    return parameters.container(doc)


def value(doc, name):
    from fission180 import parameters

    return [r["value"] for r in parameters.user_rows(doc) if r["name"] == name][0]


def rectangle(doc, width=40.0, height=20.0):
    """A rectangle with an angled construction line and three dimensions after it."""
    import Part
    import Sketcher

    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    pts = [V(0, 0, 0), V(width, 0, 0), V(width, height, 0), V(0, height, 0)]
    for i in range(4):
        sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]))
    for i in range(4):
        sk.addConstraint(Sketcher.Constraint("Coincident", i, 2, (i + 1) % 4, 1))
    sk.addConstraint(Sketcher.Constraint("Horizontal", 0))
    sk.addConstraint(Sketcher.Constraint("Horizontal", 2))
    sk.addConstraint(Sketcher.Constraint("Vertical", 1))
    sk.addConstraint(Sketcher.Constraint("Vertical", 3))
    sk.addConstraint(Sketcher.Constraint("Coincident", 0, 1, -1, 1))
    extra = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 10, 0)), True)
    sk.addConstraint(Sketcher.Constraint("Coincident", extra, 1, -1, 1))
    angle = sk.addConstraint(Sketcher.Constraint("Angle", 0, 1, extra, 1, 0.785398))
    w = sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, width))
    h = sk.addConstraint(Sketcher.Constraint("DistanceY", 1, 1, 1, 2, height))
    return sk, angle, w, h, extra


def size(sk):
    xs = [p for g in sk.Geometry[:4] for p in (g.StartPoint.x, g.EndPoint.x)]
    ys = [p for g in sk.Geometry[:4] for p in (g.StartPoint.y, g.EndPoint.y)]
    return max(xs) - min(xs), max(ys) - min(ys)


# == user parameters ===============================================================================
@case
def negative_length(doc):
    """Bug 4: a length parameter holds -2.5 (it became 0)."""
    from fission180 import parameters

    parameters.add_user(doc, "Thickness", "mm", "-2.5")
    expect(near(holder(doc).Thickness.Value, -2.5), holder(doc).Thickness)
    row = parameters.user_rows(doc)[0]
    expect(row["shown"] == "-2.5 mm" and row["kind"] == "length", row)
    parameters.set_user(doc, "Thickness", "-4")
    expect(near(holder(doc).Thickness.Value, -4), holder(doc).Thickness)


@case
def negative_length_in_an_older_design(doc):
    """A design made before wave 7 keeps its App::PropertyLength: -2.5 is held as a formula."""
    from fission180 import parameters

    obj = parameters.container(doc, create=True)
    obj.addProperty("App::PropertyLength", "old", parameters.GROUP, "")
    obj.old = 3
    parameters.set_user(doc, "old", "-2.5")
    doc.recompute()
    expect(near(obj.old.Value, -2.5), obj.old)
    parameters.set_user(doc, "old", "7")
    doc.recompute()
    expect(near(obj.old.Value, 7) and "old" not in dict(obj.ExpressionEngine), obj.ExpressionEngine)


@case
def every_unit(doc):
    """mm, cm, m, in, ft, deg, rad, no unit: a plain number is in the parameter's unit, a
    negative one is held, an angle past one turn too."""
    from fission180 import parameters

    for name, unit, text, base in (
        ("a_mm", "mm", "-3", -3.0),
        ("a_cm", "cm", "-3", -30.0),
        ("a_m", "m", "0.5", 500.0),
        ("a_in", "in", "-2", -50.8),
        ("a_ft", "ft", "1", 304.8),
        ("a_deg", "deg", "-720", -720.0),
        ("a_rad", "rad", "pi", 180.0),
        ("a_none", "", "-7.5", -7.5),
    ):
        parameters.add_user(doc, name, unit, text)
        doc.recompute()
        held = getattr(holder(doc), name)
        held = held.Value if hasattr(held, "Value") else float(held)
        expect(near(held, base, 1e-6), (name, held, base))
        expect(parameters.unit_of_parameter(doc, name) == unit, (name, unit))
    rows = {r["name"]: r for r in parameters.user_rows(doc)}
    expect(rows["a_in"]["shown"] == "-2 in" and rows["a_in"]["display"] == "-2", rows["a_in"])
    expect(rows["a_cm"]["shown"] == "-3 cm", rows["a_cm"])


@case
def the_books_limits(doc):
    """min(100;max(45;Arm_Length)) with bare numbers follows Arm_Length (it gave 0 mm)."""
    from fission180 import parameters

    parameters.add_user(doc, "Arm_Length", "mm", "53")
    parameters.add_user(doc, "Limits", "mm", "min(100;max(45;Arm_Length))")
    for typed, limit in (("53", 53), ("40", 45), ("110", 100)):
        parameters.set_user(doc, "Arm_Length", typed)
        doc.recompute()
        expect(near(holder(doc).Limits.Value, limit), (typed, holder(doc).Limits))
    row = [r for r in parameters.user_rows(doc) if r["name"] == "Limits"][0]
    expect(row["shown"].replace(" ", "") == "min(100mm;max(45mm;Arm_Length))", row["shown"])
    refused(lambda: parameters.set_user(doc, "Limits", "Limits + 1"), "from itself")
    refused(lambda: parameters.set_user(doc, "Limits", "Arm_Lenght"), "Did you mean Arm_Length?")
    refused(lambda: parameters.set_user(doc, "Limits", "30 deg"), "is an angle, not a length")


@case
def names_freecad_reads_as_units(doc):
    """W, h, t are fine as names (watt, hour, tonne to FreeCAD)."""
    from fission180 import parameters

    for name, text in (("W", "12"), ("h", "7"), ("t", "1.5")):
        parameters.add_user(doc, name, "mm", text)
    parameters.add_user(doc, "Sum", "mm", "W + h * 2 + t")
    doc.recompute()
    expect(near(holder(doc).Sum.Value, 27.5), holder(doc).Sum)
    known = {row["name"]: row["value"] for row in parameters.user_parameters(doc)}
    expect(known and parameters.own_values(doc, list(known) + ["not there"]) == known, (known, "own_values"))
    expect(parameters.own_names(doc) == ["W", "h", "t", "Sum"], parameters.own_names(doc))
    box = doc.addObject("Part::Box", "Box")
    from fission180 import parameters_core

    box.setExpression("Height", parameters_core.to_freecad("h * 2 + 1", parameters.user_names(doc)))
    doc.recompute()
    expect(near(box.Height.Value, 15), box.Height)  # (the 1 took the design's unit)


@case
def rename_and_delete(doc):
    from fission180 import parameters

    parameters.add_user(doc, "w", "mm", "30")
    parameters.add_user(doc, "half", "mm", "w / 2")
    box = doc.addObject("Part::Box", "Box")
    box.setExpression("Length", "Parameters.w * 2")
    doc.recompute()
    parameters.rename_user(doc, "w", "width")
    doc.recompute()
    expect(parameters.own_names(doc) == ["width", "half"], parameters.own_names(doc))
    rows = {r["name"]: r for r in parameters.user_rows(doc)}
    expect(rows["half"]["shown"] == "width / 2", rows["half"])
    parameters.set_user(doc, "width", "50")
    doc.recompute()
    expect(near(box.Length.Value, 100) and near(holder(doc).half.Value, 25), (box.Length,))
    refused(lambda: parameters.remove_user(doc, "width"), "is used by")
    refused(lambda: parameters.rename_user(doc, "width", "half"), "already exists")
    refused(lambda: parameters.rename_user(doc, "width", "mm"), "unit or function")
    box.setExpression("Length", None)
    parameters.remove_user(doc, "half")
    parameters.remove_user(doc, "width")
    expect(parameters.own_names(doc) == [], parameters.own_names(doc))


@case
def unit_change(doc):
    from fission180 import parameters

    parameters.add_user(doc, "gap", "mm", "25.4")
    parameters.set_unit(doc, "gap", "in")
    row = parameters.user_rows(doc)[0]
    expect(row["shown"] == "1 in" and near(row["value"], 25.4), row)
    parameters.set_unit(doc, "gap", "deg")  # another kind: its number stays
    doc.recompute()
    row = parameters.user_rows(doc)[0]
    expect(row["kind"] == "angle" and near(row["value"], 1.0), row)


@case
def favourites_and_reopen(doc):
    """Units, favourites, the order and names like h survive save, close and open."""
    from fission180 import parameters

    parameters.add_user(doc, "h", "in", "2")
    parameters.add_user(doc, "b", "mm", "5", favorite=False)
    parameters.add_user(doc, "c", "deg", "30")
    parameters.rename_user(doc, "h", "t")
    parameters.set_favorite(doc, "c", False)
    doc.recompute()
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-params-"), "p.FCStd")
    doc.saveAs(path)
    name = doc.Name
    App.closeDocument(name)
    again = App.openDocument(path)
    try:
        expect(parameters.own_names(again) == ["t", "b", "c"], parameters.own_names(again))
        rows = {r["name"]: r for r in parameters.user_rows(again)}
        expect(rows["t"]["shown"] == "2 in" and rows["t"]["favorite"], rows["t"])
        expect(not rows["b"]["favorite"] and not rows["c"]["favorite"], rows)
        expect(near(parameters.read(again, "t + 1", "length").value, 50.8 + 1), "t + 1")
    finally:
        App.closeDocument(again.Name)
    return "closed"


# == reading what was typed ========================================================================
@case
def read_values(doc):
    from fission180 import parameters

    parameters.add_user(doc, "Arm_Length", "mm", "53")
    parameters.add_user(doc, "Count", "", "4")
    for text, kind, value in (
        ("25", "length", 25.0),
        ("-2 * Arm_Length", "length", -106.0),
        ("Arm_Length + 5", "length", 58.0),
        ("=Arm_Length", "length", 53.0),
        ("Parameters.Arm_Length / 2", "length", 26.5),
        ("9 * 1.02", "length", 9.18),
        ("Count", "length", 4.0),
        ("Count + 1", "number", 5.0),
        ("30 + 15", "angle", 45.0),
        ("1 in", "length", 25.4),
    ):
        got = parameters.read(doc, text, kind)
        expect(near(got.value, value, 1e-9), (text, got.value, value))
    refused(lambda: parameters.read(doc, "Arm_Length", "number"), "is a length, not a number")
    refused(lambda: parameters.read(doc, "Width = 5", "length"), "cannot be made here")


@case
def read_in_an_inch_design(doc):
    from fission180 import parameters

    doc.UnitSystem = doc.getEnumerationsOfProperty("UnitSystem")[3]
    parameters.add_user(doc, "Bore", "in", "0.5")
    for text, value in (
        ("2", 50.8),
        ("Bore + 1", 38.1),
        ("9 * 1.02", 9.18 * 25.4),
        ("10 mm", 10.0),
    ):
        got = parameters.read(doc, text, "length")
        expect(near(got.value, value, 1e-9), (text, got.value, value))
    expect(parameters.read(doc, "Bore + 1", "length").formula == "Bore + 1 in", "formula")
    box = doc.addObject("Part::Box", "Box")
    rows = [r for r in parameters.model_parameters(doc)]
    expect(rows == [], rows)  # (a plain Part::Box is no step of Fission 180's)
    del box


@case
def name_equals_value(doc):
    from fission180 import parameters

    got = parameters.read(doc, "Thickness = -2.5 mm", "length", create=True)
    expect(got.created == "Thickness" and near(got.value, -2.5), got)
    expect(got.formula == "Thickness", got.formula)
    expect(near(holder(doc).Thickness.Value, -2.5), holder(doc).Thickness)
    expect("Thickness" in parameters.favorites(doc), parameters.favorites(doc))
    got = parameters.read(doc, "N = 6", "number", create=True)
    expect(parameters.unit_of_parameter(doc, "N") == "", "N has no unit")
    got = parameters.read(doc, "A = 30", "angle", create=True)
    expect(parameters.unit_of_parameter(doc, "A") == "deg", "A is an angle")
    refused(lambda: parameters.read(doc, "Thickness = 3", "length", create=True), "already exists")
    refused(lambda: parameters.read(doc, "mm = 3", "length", create=True), "unit or function")
    before = parameters.own_names(doc)
    refused(lambda: parameters.read(doc, "Depth = Thicknes", "length", create=True), "no parameter")
    expect(parameters.own_names(doc) == before, "a refused line made nothing")


@case
def name_equals_formula(doc):
    """`Hgt = Wid / 2` typed in a value box: the new parameter has its value at once (FreeCAD
    works a formula out at the next recompute: it read 0, so a sketch tool's box refused it
    with "The value must be more than 0" and a dimension bound to it would have been 0)."""
    from fission180 import parameters

    parameters.read(doc, "Wid = 20 mm", "length", create=True)
    got = parameters.read(doc, "Hgt = Wid / 2", "length", create=True)
    expect(got.created == "Hgt" and near(got.value, 10), (got.created, got.value))
    expect(near(holder(doc).Hgt.Value, 10), holder(doc).Hgt)
    got = parameters.read(doc, "Ang = 15 deg * 2", "angle", create=True)
    expect(near(got.value, 30), got.value)


@case
def name_equals_refused_value(doc):
    """`Len = 0 mm` typed into a sketch tool's box: the box refuses 0, and no parameter Len is
    left behind (it was: the parameter was made in its own step before the box looked at the
    value). The parameter and the value are one step; a value taken keeps the parameter."""
    from fission180 import parameters

    doc.UndoMode = 1

    def more_than_zero(got):
        if got.value <= 1e-7:
            raise ValueError("The value must be more than 0.")

    before = list(doc.UndoNames)
    try:
        parameters.read_typed(doc, "Len = 0 mm", "length", check=more_than_zero)
        expect(False, "Len = 0 mm was taken")
    except ValueError as exc:
        expect("more than 0" in str(exc), str(exc))
    expect("Len" not in parameters.user_names(doc), parameters.user_names(doc))
    expect(list(doc.UndoNames) == before, doc.UndoNames)
    got = parameters.read_typed(doc, "Len = 4 mm", "length", check=more_than_zero)
    expect(got.created == "Len" and near(got.value, 4), (got.created, got.value))
    expect(parameters.user_names(doc) == ["Len"], parameters.user_names(doc))
    expect(list(doc.UndoNames)[:1] == ["Add Parameter"], doc.UndoNames)
    refused(lambda: parameters.read_typed(doc, "Wid = Lenn", "length", check=more_than_zero), "")
    expect(parameters.user_names(doc) == ["Len"], parameters.user_names(doc))


@case
def name_equals_in_a_dialog(doc):
    """A dialog's value boxes (parameters.read_in_dialog): `Name = value` typed again for a name
    the dialog made takes the new value (its first was refused: the box said "already exists"
    and was stuck); OK removes one a box made and then replaced that nothing uses, keeps the
    others; Cancel removes every one it made that is still there."""
    from fission180 import parameters

    parameters.dialog_started(doc)
    got = parameters.read_in_dialog(doc, "Len = 5 mm", "length", box="radius")
    expect(got.created == "Len" and near(got.value, 5), (got.created, got.value))
    got = parameters.read_in_dialog(doc, "Len = 7 mm", "length", box="radius")
    expect(near(got.value, 7) and near(holder(doc).Len.Value, 7), (got.value, holder(doc).Len))
    refused(lambda: parameters.read(doc, "Len = 8 mm", "length", create=True), "already exists")
    parameters.read_in_dialog(doc, "Tmp = 2 mm", "length", box="depth")
    parameters.read_in_dialog(doc, "3 mm", "length", box="depth")  # (Tmp replaced)
    parameters.read_in_dialog(doc, "Used = 2 mm", "length", box="width")
    parameters.read_in_dialog(doc, "Used * 2", "length", box="height")
    parameters.read_in_dialog(doc, "1 mm", "length", box="width")  # (still named by height)
    gone = parameters.dialog_ended(doc, ok=True)
    expect(gone == ["Tmp"], gone)
    expect(parameters.user_names(doc) == ["Len", "Used"], parameters.user_names(doc))
    expect(parameters.dialog_ended(doc, ok=True) == [], "ended twice")
    parameters.dialog_started(doc)
    parameters.read_in_dialog(doc, "Gone = 4 mm", "length", box="radius")
    refused(lambda: parameters.read_in_dialog(doc, "Len = 9 mm", "length"), "already exists")
    expect(parameters.dialog_ended(doc, ok=False) == ["Gone"], parameters.user_names(doc))
    expect(parameters.user_names(doc) == ["Len", "Used"], parameters.user_names(doc))


# == sketch dimensions =============================================================================
@case
def delete_a_constraint(doc):
    """Bug 3: the formulas of later dimensions stay on their own dimensions."""
    from fission180 import parameters

    parameters.add_user(doc, "w", "mm", "30")
    parameters.add_user(doc, "hh", "mm", "12")
    sk, angle, w, h, extra = rectangle(doc)
    parameters.set_expression(sk, ".Constraints[%d]" % w, "Parameters.w")
    parameters.set_expression(sk, ".Constraints[%d]" % h, "Parameters.hh")
    doc.recompute()
    expect(size(sk) == (30.0, 12.0), size(sk))
    sk.delConstraint(angle)
    doc.recompute()
    held = parameters.expressions_of(sk)
    expect(
        held
        == {
            ".Constraints[%d]" % (w - 1): "Parameters.w",
            ".Constraints[%d]" % (h - 1): "Parameters.hh",
        },
        held,
    )
    parameters.set_user(doc, "w", "50")
    doc.recompute()
    expect(near(size(sk)[0], 50) and near(size(sk)[1], 12), size(sk))
    expect("Invalid" not in sk.State, sk.State)
    sk.delGeometry(extra)  # takes its coincidence with it: one more renumbering
    doc.recompute()
    parameters.set_user(doc, "hh", "8")
    doc.recompute()
    expect(near(size(sk)[0], 50) and near(size(sk)[1], 8), size(sk))
    rows = [r for r in parameters.model_parameters(doc) if r["object"] == sk.Name]
    expect(sorted(r["shown"] for r in rows) == ["hh", "w"], rows)


@case
def formulas_of_an_older_design(doc):
    """A design made before wave 7 holds '.Constraints[n]': re-bound, then renumbered."""
    from fission180 import parameters

    parameters.add_user(doc, "w", "mm", "30")
    sk, angle, w, h, extra = rectangle(doc)
    sk.setExpression(".Constraints[%d]" % w, "Parameters.w")  # the old spelling
    doc.recompute()
    expect(
        dict(sk.ExpressionEngine) == {".Constraints[%d]" % w: "Parameters.w"}, sk.ExpressionEngine
    )
    expect(parameters.fix_document(doc) == 1, "one formula re-bound")
    expect(
        dict(sk.ExpressionEngine) == {"Constraints[%d]" % w: "Parameters.w"}, sk.ExpressionEngine
    )
    sk.delConstraint(angle)
    parameters.set_user(doc, "w", "44")
    doc.recompute()
    expect(near(size(sk)[0], 44) and near(size(sk)[1], 20), size(sk))


@case
def an_older_design_opened(doc):
    """Saved with '.Constraints[n]', opened: the formulas are re-bound by themselves, the
    sketch is as it was, and a delete renumbers them."""
    from fission180 import parameters

    parameters.add_user(doc, "w", "mm", "30")
    sk, angle, w, h, extra = rectangle(doc)
    sk.setExpression(".Constraints[%d]" % w, "Parameters.w")  # the old spelling
    doc.recompute()
    path = os.path.join(tempfile.mkdtemp(prefix="fission180-params-"), "old.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    again = App.openDocument(path)
    try:
        sk = again.getObject("Sketch")
        held = dict(sk.ExpressionEngine)
        expect(held == {"Constraints[%d]" % w: "Parameters.w"}, held)
        expect("Touched" not in sk.State and "Invalid" not in sk.State, sk.State)
        expect(near(size(sk)[0], 30), size(sk))
        sk.delConstraint(angle)
        parameters.set_user(again, "w", "44")
        again.recompute()
        expect(near(size(sk)[0], 44) and near(size(sk)[1], 20), size(sk))
    finally:
        App.closeDocument(again.Name)
    return "closed"


@case
def scripts_work_in_millimetres(doc):
    """A number without a unit from a script or an AI tool is millimetres, also in an inch
    design (the Parameters dialog passes the design's unit; a value box reads it itself)."""
    from fission180 import parameters

    doc.UnitSystem = doc.getEnumerationsOfProperty("UnitSystem")[3]
    sk, angle, w, h, extra = rectangle(doc)
    doc.recompute()
    rows = {r["path"]: r for r in parameters.model_parameters(doc) if r["object"] == sk.Name}
    row = rows[".Constraints[%d]" % w]
    expect(row["shown"].endswith(" in") and near(row["value"], 40), row)
    parameters.set_model(doc, row, "50")
    doc.recompute()
    expect(near(size(sk)[0], 50), size(sk))
    parameters.set_model(doc, row, "2", unit="in")
    doc.recompute()
    expect(near(size(sk)[0], 50.8), size(sk))
    parameters._set(sk, ".Constraints[%d]" % h, "10 + 5", parameters.user_names(doc))
    doc.recompute()
    expect(near(size(sk)[1], 15), size(sk))


@case
def set_a_dimension(doc):
    from fission180 import parameters

    parameters.add_user(doc, "w", "mm", "30")
    sk, angle, w, h, extra = rectangle(doc)
    doc.recompute()
    rows = {r["path"]: r for r in parameters.model_parameters(doc) if r["object"] == sk.Name}
    parameters.set_model(doc, rows[".Constraints[%d]" % w], "w + 5")
    parameters.set_model(doc, rows[".Constraints[%d]" % h], "9 * 2")
    doc.recompute()
    expect(near(size(sk)[0], 35) and near(size(sk)[1], 18), size(sk))
    held = parameters.expressions_of(sk)
    expect(held[".Constraints[%d]" % w] == "Parameters.w + 5 mm", held)
    expect(held[".Constraints[%d]" % h] == "9 mm * 2", held)
    parameters.set_model(doc, rows[".Constraints[%d]" % h], "25")
    doc.recompute()
    expect(near(size(sk)[1], 25), size(sk))
    expect(".Constraints[%d]" % h not in parameters.expressions_of(sk), "plain number: no formula")


# == the design's units ===================================================================
@case
def units_are_held(doc):
    """Bug 2: a change of a design's units that nobody asked for is put back; the person's
    own (Change Active Units) and a script's own (`doc.UnitSystem = ...`) are kept.
    (FreeCAD's window code is what carries units over; here that is played by a write that
    is no assignment of the running Python statement.)"""
    from fission180 import design_units

    design_units.install()
    names = doc.getEnumerationsOfProperty("UnitSystem")
    design_units.set_units(doc, 3)
    expect(design_units.length_unit(doc) == "in" and design_units.design_is_inch(doc), "inch")
    before = design_units.put_back_count()
    type(doc).__setattr__(doc, "UnitSystem", names[0])  # nobody's statement: carried over
    expect(doc.UnitSystem == names[3], "put back to inch: %s" % doc.UnitSystem)
    expect(design_units.put_back_count() == before + 1, "counted")
    doc.UnitSystem = names[0]  # a script's own choice
    expect(doc.UnitSystem == names[0] and design_units.remembered(doc) == 0, doc.UnitSystem)
    design_units.set_units(doc, 3)  # the person's: Change Active Units
    expect(doc.UnitSystem == names[3] and design_units.remembered(doc) == 3, doc.UnitSystem)
    expect(design_units.hint(doc) == "Type a value (in), a parameter or a formula", "hint")
    expect(design_units.length_text(25.4, doc) == "1 in", design_units.length_text(25.4, doc))


@case
def no_endless_values(doc):
    """(2026-12-21 hunt) "1/0", "1e400" and "sqrt(-1)" were taken: the parameter became inf
    or nan. And a parameter another one divides by, set to 0, made that one infinite."""
    from fission180 import parameters

    parameters.add_user(doc, "w", "mm", "20")
    parameters.add_user(doc, "k", "", "2")
    parameters.add_user(doc, "h", "mm", "100 mm / k")
    doc.recompute()
    for text in ("1/0", "1e400", "sqrt(-1)", "1 mm / (k - k)"):
        refused(lambda: parameters.set_user(doc, "w", text), "no finite value")
        doc.recompute()
        expect(near(value(doc, "w"), 20.0), "w after %r: %s" % (text, value(doc, "w")))
    refused(lambda: parameters.set_user(doc, "w", "w + 1"), "from itself")
    refused(lambda: parameters.set_user(doc, "w", "w +"), "it ends too early")
    refused(lambda: parameters.set_user(doc, "k", "0"), "h would have no finite value")
    doc.recompute()
    expect(near(value(doc, "k"), 2.0) and near(value(doc, "h"), 50.0), (value(doc, "k"), value(doc, "h")))
    refused(lambda: parameters.read(doc, "1/0", "length"), "no finite value")
    parameters.set_user(doc, "k", "4")
    doc.recompute()
    expect(near(value(doc, "h"), 25.0), value(doc, "h"))

def solid(doc, inch=False):
    """The rectangle extruded 10 mm, in a millimetre or an inch design: (sketch, w, h, pad)."""
    from fission180 import design_units

    if inch:
        design_units.set_units(doc, 3)
    body = doc.addObject("PartDesign::Body", "Body")
    sk, _angle, w, h, _extra = rectangle(doc)
    body.addObject(sk)
    pad = doc.addObject("PartDesign::Pad", "Pad")
    body.addObject(pad)
    pad.Profile = sk
    pad.Length = 10
    doc.recompute()
    return sk, w, h, pad


def change(doc, name, text):
    """A user parameter changed the way Change Parameters does it: "" or why it was refused."""
    from fission180 import parameters, parameters_core

    return parameters.change_checked(
        doc,
        holder(doc),
        parameters_core.prop_name(name),
        lambda: parameters.set_user(doc, name, text),
        "%s = %s" % (name, text),
    )


@case
def inch_value_is_not_read_as_mm(doc):
    """(2026-12-21 hunt) An inch design, a side "W - 0.5": W = 2 was refused ("its dimension
    d2 would be -10.7 mm"): the check read the 2 typed as 2 mm. And the reason of a real
    refusal was in millimetres."""
    from fission180 import parameters

    sk, w, _h, _pad = solid(doc, inch=True)
    parameters.add_user(doc, "W", "in", "3")
    row = [r for r in parameters.model_parameters(doc) if r["path"] == ".Constraints[%d]" % w][0]
    parameters.set_model(doc, row, "W - 0.5", unit="in")
    doc.recompute()
    expect(change(doc, "W", "2") == "", "W = 2 in refused")
    expect(near(size(sk)[0], 1.5 * 25.4, 1e-6), size(sk))
    said = change(doc, "W", "0.25")
    expect("-0.25 in" in said and "mm" not in said, said)
    expect(near(value(doc, "W"), 50.8), value(doc, "W"))


@case
def words_that_are_no_value(doc):
    """(2026-12-21 hunt) "Label", "Shape", "Group", "None" typed in a value box named a
    property of whatever object came first in the design: a raw TypeError, or a value from
    nowhere ("Visibility" was 1 mm). They are refused like any unknown name."""
    from fission180 import parameters

    solid(doc)
    for _round in range(2):  # without, then with, user parameters in the design
        for text in ("Label", "Visibility", "Shape", "Group", "Tip * 2", "None"):
            refused(lambda: parameters.read(doc, text, "length"), "There is no parameter named")
        for text in ("str(5)", "list(1;2)", "Pad.Label", "Pad.Shape"):
            refused(lambda: parameters.read(doc, text, "length"), "'%s' is not" % text)
        parameters.add_user(doc, "w", "mm", "20") if _round == 0 else None
    # (FreeCAD's reader leaves out a sign it does not know: "w!" and "5 $" were w and 5)
    for text in ("w!", "!w", "5 $", "w ~", "5 @"):
        refused(lambda: parameters.read(doc, text, "length"), "cannot be part of a value")
    refused(lambda: parameters.read(doc, "w % 0", "length"), "divides by zero")


@case
def names_freecad_keeps(doc):
    """(2026-12-21 hunt) A parameter called Document or addProperty hid the design's own
    working: no parameter could be listed or changed any more. Label gave FreeCAD's raw
    "Property ... already exists". Refused, and nothing is left behind."""
    from fission180 import parameters

    parameters.add_user(doc, "w", "mm", "20")
    for name in ("Document", "Label", "Name", "Visibility", "addProperty", "Fission180Units"):
        refused(lambda: parameters.add_user(doc, name, "mm", "5"), "pick another name")
        refused(lambda: parameters.rename_user(doc, "w", name), "pick another name")
    expect([r["name"] for r in parameters.user_rows(doc)] == ["w"], parameters.user_rows(doc))


@case
def derive_lists_names_as_typed(doc):
    """(2026-12-21 hunt) A parameter called W was offered as "F180_W" in the Derive dialog (the
    name of its property: FreeCAD reads W as watts)."""
    from fission180 import derive, parameters

    parameters.add_user(doc, "W", "mm", "10")
    doc.recompute()
    rows = [r for r in derive.read_doc(doc)["rows"] if r["kind"] == "parameter"]
    expect([r["label"] for r in rows] == ["W"], rows)


@case
def comment_undone(doc):
    """(2026-12-21 hunt) A parameter's comment was no part of the undo step: Cancel kept it,
    and Undo took back the step before it instead."""
    from fission180 import parameters

    doc.UndoMode = 1
    parameters.add_user(doc, "w", "mm", "20", "first")
    comment = lambda: parameters.user_rows(doc)[0]["comment"]
    doc.openTransaction("Comment")
    parameters.set_comment(doc, "w", 'h\u00e9 "<&>" \'')
    doc.commitTransaction()
    expect(comment() == 'h\u00e9 "<&>" \'', comment())
    doc.undo()
    expect(comment() == "first", "after Undo: %r" % comment())
    doc.redo()
    expect(comment() == 'h\u00e9 "<&>" \'', "after Redo: %r" % comment())
    parameters.rename_user(doc, "w", "Width")
    expect(comment() == 'h\u00e9 "<&>" \'', "after a rename: %r" % comment())
    doc.openTransaction("Comment")
    parameters.set_comment(doc, "Width", "")
    doc.abortTransaction()
    expect(comment() == 'h\u00e9 "<&>" \'', "after Cancel: %r" % comment())
    path = os.path.join(tempfile.mkdtemp(), "comment.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    try:
        got = parameters.user_rows(doc)[0]["comment"]
        expect(got == 'h\u00e9 "<&>" \'', "opened again: %r" % got)
        parameters.remove_user(doc, "Width")
        parameters.add_user(doc, "Width", "mm", "1", "new")
        expect(parameters.user_rows(doc)[0]["comment"] == "new", "an old comment came back")
    finally:
        App.closeDocument(doc.Name)
    return "closed"


@case
def whole_quantities(doc):
    """(2026-12-21 hunt) A pattern's quantity typed as 0, -2 or 2.6 became 1, 1 and 3 without
    a word."""
    from fission180 import parameters

    solid(doc)
    pattern = doc.addObject("PartDesign::LinearPattern", "Pattern")
    doc.Body.addObject(pattern)
    pattern.Originals = [doc.Pad]
    pattern.Direction = (doc.Body.Origin.OriginFeatures[0], [""])
    pattern.Length = 100
    pattern.Occurrences = 3
    doc.recompute()
    row = [r for r in parameters.model_parameters(doc) if r["path"] == "Occurrences"][0]
    for text in ("2.6", "0", "-2"):
        refused(lambda: parameters.set_model(doc, row, text), "whole number")
        expect(pattern.Occurrences == 3, "%s: %s" % (text, pattern.Occurrences))
    parameters.set_model(doc, row, "4")
    expect(pattern.Occurrences == 4, pattern.Occurrences)



@case
def renamed_dimension_stays_its_parameter(doc):
    """(2026-12-21 hunt) `Width = 40` typed into a dimension makes the dimension that
    parameter. Renamed in Change Parameters, the sketch still knew only the old name: a number
    typed into the dimension later unlinked it instead of setting the parameter."""
    from fission180 import parameters, sketch_named_dimensions as named

    doc.UndoMode = 1
    sk, w, _h, _pad = solid(doc)
    parameters.add_user(doc, "Width", "mm", "40")
    parameters.set_expression(sk, ".Constraints[%d]" % w, "Parameters.Width")
    named.remember(sk, "Width")
    expect(named.owned(sk, w) == "Width", named.owned(sk, w))
    doc.openTransaction("Rename")
    parameters.rename_user(doc, "Width", "Wide")
    doc.commitTransaction()
    expect(named.owned(sk, w) == "Wide", "after the rename: %s" % named.owned(sk, w))
    doc.undo()
    expect(named.owned(sk, w) == "Width", "after Undo: %s" % named.owned(sk, w))


@case
def fixed_curve_stays(doc):
    """A size on a fixed line that follows a parameter: a new value would move the line, so the
    change is refused in words and the line stays; without the Fix it goes through."""
    import Part
    import Sketcher

    from fission180 import parameters

    parameters.add_user(doc, "w", "mm", "30")
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    V = App.Vector
    sk.addGeometry(Part.LineSegment(V(5, 0, 0), V(35, 0, 0)), False)
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 30))
    parameters.set_model(doc, parameters.model_parameters(doc)[0], "w")
    sk.addConstraint(Sketcher.Constraint("Block", 0))
    doc.recompute()
    said = change(doc, "w", "50")
    line = sk.Geometry[0]
    expect(said and "Fix" in said, said)
    expect(near(line.StartPoint.x, 5) and near(line.EndPoint.x, 35), (line, said))
    expect(near(parameters.container(doc).w.Value, 30), "w is put back")
    sk.delConstraint(1)
    expect(not change(doc, "w", "50"), "without the Fix")
    expect(near(sk.Geometry[0].length(), 50), sk.Geometry[0])


@case
def leftward_size(doc):
    """A dimension that measures leftwards is held as a negative number: its size is shown, a
    new one keeps its direction (40 flipped the line), and a formula reads its size ("d1 * 2"
    gave -66) and shows its name."""
    import Part
    import Sketcher

    from fission180 import parameters

    parameters.add_user(doc, "w", "mm", "12")
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    V = App.Vector
    sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(-33, 0, 0)), False)
    sk.addGeometry(Part.LineSegment(V(0, 10, 0), V(50, 10, 0)), False)
    sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, -33))
    sk.addConstraint(Sketcher.Constraint("DistanceX", 1, 1, 1, 2, 50))
    doc.recompute()

    def rows():
        return [r for r in parameters.model_parameters(doc) if r["object"] == sk.Name]

    left, right = rows()
    expect(left["shown"] == "33 mm" and left["display"] == "33 mm" and left["size"] == 33, left)
    parameters.set_model(doc, right, left["name"] + " * 2")
    doc.recompute()
    expect(near(sk.getDatum(1).Value, 66), sk.getDatum(1))
    expect(rows()[1]["shown"] == left["name"] + " * 2", rows()[1])
    parameters.set_model(doc, left, "40")
    doc.recompute()
    expect(near(sk.getDatum(0).Value, -40) and near(sk.getDatum(1).Value, 80), sk.Constraints)
    parameters.set_model(doc, left, "w * 2")
    doc.recompute()
    expect(near(sk.getDatum(0).Value, -24), sk.getDatum(0))
    expect(rows()[0]["shown"] == "w * 2" and rows()[0]["display"] == "24 mm", rows()[0])


@case
def deleted_step_leaves_values(doc):
    """(2026-12-21 hunt) An Extrude deleted while a parameter and another sketch were worked
    out from its size: their formulas named a step that was gone, the parameter was broken
    for good. They keep the values they had, as plain numbers; Undo brings all of it back."""
    from fission180 import delete, model_names, parameters

    doc.UndoMode = 1
    _sk, _w, _h, pad = solid(doc)
    model_names.keep_all(doc)
    parameters.add_user(doc, "twice", "mm", "d4 * 2")
    parameters.add_user(doc, "more", "mm", "twice + 1")
    doc.recompute()
    expect(near(value(doc, "twice"), 20.0), parameters.user_rows(doc))
    delete.run(doc, delete.plan([(pad, "")]))
    expect(doc.getObject("Pad") is None, "the Extrude is still there")
    rows = {r["name"]: r for r in parameters.user_rows(doc)}
    expect(rows["twice"]["shown"] == "20 mm" and rows["more"]["shown"] == "twice + 1 mm", rows)
    expect("Invalid" not in holder(doc).State, holder(doc).State)
    expect(near(value(doc, "more"), 21.0), rows)
    doc.undo()
    doc.recompute()
    rows = {r["name"]: r for r in parameters.user_rows(doc)}
    expect(rows["twice"]["expression"] == "d4 * 2", rows)


def one_of_each(doc):
    """A step of each kind that gives its sizes in its own way: {kind: step}."""
    import Part

    from fission180 import coil, construct, pattern, pipe, primitives

    def origin(body, role):
        return next(o for o in body.Origin.OriginFeatures if o.Name.startswith(role)), ""

    def body():
        return doc.addObject("PartDesign::Body", "Body")

    steps = {}
    for kind, sizes in (
        ("box", {"length": 30, "width": 20, "height": 10}), ("cylinder", {"diameter": 12, "height": 25}),
        ("sphere", {"diameter": 16}), ("torus", {"inner_diameter": 40, "torus_diameter": 6}),
    ):
        steps[kind] = primitives.make(kind, origin(body(), "XY_Plane"), dict(sizes, operation="new_body"))
    steps["coil"] = coil.make(origin(body(), "XY_Plane"), {"diameter": 40})
    doc.recompute()
    steps["plane"] = construct.make(steps["box"].getParentGeoFeatureGroup(), "OffsetPlane",
                                    [origin(steps["box"].getParentGeoFeatureGroup(), "XY_Plane")], {"distance": 60})
    path = body().newObject("Sketcher::SketchObject", "Path")
    path.addGeometry(Part.LineSegment(V(0, 0, 0), V(50, 0, 0)))
    doc.recompute()
    steps["pipe"] = pipe.make([(path, "Edge1")], {"section_size": 6.0, "hollow": True, "thickness": 1.0})
    sketch = rectangle(doc)[0]
    plate = body()
    plate.addObject(sketch)
    pad = steps["extrude"] = plate.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 10
    doc.recompute()
    steps["pattern"] = pattern.build("rectangular", {
        "objects": [(pad, "")], "direction": origin(plate, "X_Axis"), "quantity": 2, "distance": 25})
    doc.recompute()
    return steps


@case
def the_same_list_as_unkept(doc):
    """What Change Parameters keeps while it makes its list changes nothing in it: each kind of row, with a formula
    that names a size of another kind. (A box's Length showed "Cylinder.Fission180Diameter * 2" for "d3 * 2",
    2026-12-30.)"""
    from fission180 import model_names, parameters

    steps = one_of_each(doc)
    model_names.keep_all(doc)

    def rows():
        return {(r["owner"], r["label"]): r for r in parameters.model_parameters(doc)}

    def row(kind, label):
        return rows()[steps[kind].Label, label]

    ring = [("box", "Length"), ("cylinder", "Diameter"), ("sphere", "Diameter"), ("torus", "Inner Diameter"),
            ("coil", "Diameter"), ("pipe", "Section Size"), ("pattern", "Distance"), ("plane", "Distance"),
            ("extrude", "Distance")]
    typed = {}
    for (kind, label), (other, its) in zip(ring, ring[1:]):
        typed[kind, label] = "%s * 2" % row(other, its)["name"]
        parameters.set_model(doc, row(kind, label), typed[kind, label])
        doc.recompute()
    got = {key: row(*key)["expression"] for key in typed}
    expect(got == typed, [(key, got[key], typed[key]) for key in typed if got[key] != typed[key]])

    class Forgets(dict):
        def get(self, _key, default=None):
            return default

    kept, listed, shown = parameters.model_parameters(doc), parameters._LISTED, parameters._shown_rows
    parameters._LISTED = Forgets()
    parameters._shown_rows = lambda _doc, obj: parameters._object_rows(obj, parameters.expressions_of(obj))
    try:
        unkept = parameters.model_parameters(doc)
    finally:
        parameters._LISTED, parameters._shown_rows = listed, shown
    expect(len(kept) == len(unkept) > len(ring), (len(kept), len(unkept)))
    expect(kept == unkept, [pair for pair in zip(kept, unkept) if pair[0] != pair[1]])


@case
def each_step_asked_once(doc):
    """Change Parameters reads the sizes of each step once for its list (it read all of the design three times), and
    lists what it did."""
    from fission180 import model_names, parameters

    parameters.add_user(doc, "w", "mm", "30")
    sk, _angle, w, _h, _extra = rectangle(doc)
    body = doc.addObject("PartDesign::Body", "Body")
    body.addObject(sk)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sk, 10
    parameters.set_expression(pad, "Length", "Sketch.Constraints[%d] / 2 + Parameters.w" % w)
    doc.recompute()
    pocket = body.newObject("PartDesign::Pocket", "Pocket")
    pocket.Profile, pocket.Length = sk, 1
    parameters.set_expression(pocket, "Length", "Pad.Length / 10")
    doc.recompute()
    model_names.keep_all(doc)
    was, asked = parameters._object_rows, []
    parameters._object_rows = lambda obj, *args, **kwargs: asked.append(obj.Name) or was(obj, *args, **kwargs)
    try:
        rows = parameters.model_parameters(doc)
    finally:
        parameters._object_rows = was
    expect(len(asked) == len(set(asked)) and {"Pad", "Pocket"} <= set(asked), asked)
    expect(not parameters._LISTED and not parameters._ENTRIES, "nothing is kept after the list")
    named = {(r["object"], r["label"]): r for r in rows}
    deep, cut = named["Pad", "Distance"], named["Pocket", "Distance"]
    width = [r["name"] for r in rows if r["object"] == "Sketch" and near(r["value"], 40)]
    expect(deep["expression"] == "%s / 2 + w" % width[0], (deep, width))
    expect(cut["expression"] == "%s / 10" % deep["name"], (cut, deep["name"]))
    pad.Length = 12
    parameters.set_expression(pad, "Length", None)
    doc.recompute()
    again = {(r["object"], r["label"]): r for r in parameters.model_parameters(doc)}
    expect(again["Pad", "Distance"]["expression"] == "", "the next list is read anew")


@case
def names_wait_for_a_dialog(doc):
    """(2026-12-30) A design brought back in front while a dialog's undo step is open: the names its sizes had not got
    yet were written into that step. After rendering pictures of a design with configurations there was an undo step
    "Render" more."""
    from fission180 import model_names, parameters

    doc.UndoMode = 1
    _sk, _w, _h, pad = solid(doc)
    expect(not model_names.stored(pad), model_names.stored(pad))
    doc.clearUndos()
    opened = parameters._Opened()
    opened.seen.add(doc.Name)  # (it has been looked through once: the step was made after that)
    App.addDocumentObserver(opened)
    hidden = App.newDocument("ParamsHidden", hidden=True)
    hidden.UndoMode = 1
    try:
        doc.openTransaction("Render")
        App.setActiveDocument(doc.Name)
        App.setActiveDocument(hidden.Name)
        hidden.openTransaction("Activate Configuration")
        hidden.addObject("App::FeaturePython", "Row")
        hidden.commitTransaction()
        expect(doc.UndoCount == 0, doc.UndoNames)
        App.closeActiveTransaction(True)  # (the dialog is closed)
        App.setActiveDocument(doc.Name)
        expect(model_names.stored(pad) and doc.UndoCount == 0, (model_names.stored(pad), doc.UndoNames))
    finally:
        App.removeDocumentObserver(opened)
        App.closeDocument(hidden.Name)


def main():
    done = 0
    for fn in CASES:
        doc = App.newDocument("ParamsCheck")
        try:
            closed = fn(doc)
            print("params check %s: ok" % fn.__name__, flush=True)
        except AssertionError as exc:
            closed = None
            print("params check %s: FAIL %s" % (fn.__name__, exc), flush=True)
        except Exception:
            closed = None
            text = traceback.format_exc().strip().replace("\n", " | ")
            print("params check %s: FAIL (error) %s" % (fn.__name__, text), flush=True)
        done += 1
        if closed != "closed":
            try:
                App.closeDocument(doc.Name)
            except Exception:
                pass
    print("params check done %d" % done, flush=True)
