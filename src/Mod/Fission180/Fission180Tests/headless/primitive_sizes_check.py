# SPDX-License-Identifier: LGPL-2.1-or-later
"""The sizes of a box, cylinder, sphere, torus and coil as model parameters, in real FreeCAD
without a window; run by Fission180Tests/unit/test_primitive_sizes_freecad.py. Prints
"primitive sizes BAD <what>" for every failed check and "primitive sizes done <n>" at the end.

listed      each step's sizes as its dialog shows them, a name each (d1, d2...), never twice
set         a new number, a formula, a parameter: the solid follows, the step stays the same one
named       other steps' formulas name them (d2 * 2, a cylinder's Diameter, a height below 0)
kept        saved and opened: the same names, values and formulas; the formulas still follow
older       a step from before (no hidden properties) opens unchanged, and can be named
refused     0 and a text that is no size: said, nothing changed
rows        a configuration's column of a box's Height, a coil's Diameter
ai          list_parameters, set_model_parameter by the shown name, one undo step
"""

import math
import os
import shutil
import tempfile
import traceback

import FreeCAD as App

_count = [0]
HOST = [None]


def check(ok, what):
    _count[0] += 1
    if not ok:
        print("\nprimitive sizes BAD %s" % what, flush=True)


def near(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(b))


def _doc(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    return doc


def _make(doc, kind, plane="XY_Plane", **options):
    from fission180 import primitives

    body = doc.addObject("PartDesign::Body", "Body")
    origin = [o for o in body.Origin.OriginFeatures if o.Name.startswith(plane)][0]
    options.setdefault("operation", "new_body")
    step = primitives.make(kind, (origin, ""), options)
    doc.recompute()
    return step


def _rows(doc, step):
    from fission180 import parameters

    return {r["label"]: r for r in parameters.model_parameters(doc) if r["object"] == step.Name}


def _put(doc, step, label, text):
    from fission180 import parameters

    parameters.set_model(doc, _rows(doc, step)[label], text)
    doc.recompute()


def _values(doc, step):
    return {label: round(r["value"], 6) for label, r in _rows(doc, step).items()}


def _all(doc):
    return {
        "box": _make(doc, "box", length=30, width=20, height=-10),
        "cylinder": _make(doc, "cylinder", diameter=12, height=25),
        "sphere": _make(doc, "sphere", diameter=16),
        "torus": _make(doc, "torus", inner_diameter=40, torus_diameter=6, position="inside"),
    }


WANT = {
    "box": {"Length": 30, "Width": 20, "Height": -10},
    "cylinder": {"Diameter": 12, "Height": 25},
    "sphere": {"Diameter": 16},
    "torus": {"Inner Diameter": 40, "Torus Diameter": 6},
}


def listed():
    from fission180 import parameters

    doc = _doc("Listed")
    steps = _all(doc)
    for kind, step in steps.items():
        check(_values(doc, step) == WANT[kind], "%s: %s" % (kind, _values(doc, step)))
    names = [r["name"] for r in parameters.model_parameters(doc)]
    check(len(set(names)) == len(names) == 8, "a name each: %s" % names)
    high = _make(doc, "box", length=5, width=5, height=5, offset=12)
    check(_values(doc, high).get("Offset") == 12, "a start above the plane is listed too")
    for position in ("inside", "center", "outside"):
        ring = _make(doc, "torus", inner_diameter=50, torus_diameter=8, position=position)
        values = _values(doc, ring)
        shown = ring.Fission180InnerDiameter.Value, ring.Fission180TorusDiameter.Value
        check(values == {"Inner Diameter": 50, "Torus Diameter": 8}, "%s: %s" % (position, values))
        check(near(shown[0], 50) and near(shown[1], 8), "%s for formulas: %s" % (position, shown))
    App.closeDocument(doc.Name)


def set_():
    from fission180 import parameters

    doc = _doc("Set")
    steps = _all(doc)
    parameters.add_user(doc, "W", "mm", "14")
    names = {kind: step.Name for kind, step in steps.items()}
    _put(doc, steps["box"], "Length", "40")
    _put(doc, steps["box"], "Height", "-15")
    box = steps["box"].Shape.BoundBox
    check((round(box.XLength, 6), round(box.ZMin, 6), round(box.ZMax, 6)) == (40, -15, 0), "box")
    _put(doc, steps["cylinder"], "Diameter", "W + 1")
    check(near(steps["cylinder"].Radius.Value, 7.5), "a formula in a diameter")
    shown = _rows(doc, steps["cylinder"])["Diameter"]["expression"]
    check(shown in ("W + 1", "W + 1 mm"), "... is shown: %s" % shown)
    parameters.set_user(doc, "W", "19")
    doc.recompute()
    check(near(_values(doc, steps["cylinder"])["Diameter"], 20), "... and follows its parameter")
    check(near(steps["cylinder"].Shape.Volume, math.pi * 100 * 25), "... the solid too")
    _put(doc, steps["cylinder"], "Diameter", "10")
    row = _rows(doc, steps["cylinder"])["Diameter"]
    check((row["expression"], row["value"]) == ("", 10), "a number takes the formula away")
    _put(doc, steps["sphere"], "Diameter", "W")
    check(near(steps["sphere"].Shape.Volume, math.pi * 19**3 / 6), "a sphere by a parameter")
    _put(doc, steps["torus"], "Torus Diameter", "10")
    check(_values(doc, steps["torus"]) == {"Inner Diameter": 40, "Torus Diameter": 10}, "torus")
    _put(doc, steps["torus"], "Inner Diameter", "W * 3")
    check(near(_values(doc, steps["torus"])["Inner Diameter"], 57), "a torus by a formula")
    check(names == {kind: step.Name for kind, step in steps.items()}, "the steps are the same")
    high = _make(doc, "box", length=5, width=5, height=5, offset=12)
    _put(doc, high, "Offset", "W")
    check(near(high.Shape.BoundBox.ZMin, 19), "an offset by a parameter")
    parameters.set_user(doc, "W", "25")
    doc.recompute()
    check(near(high.Shape.BoundBox.ZMin, 25), "... follows")
    check(near(_values(doc, high)["Offset"], 25), "... and is listed as it is now")
    App.closeDocument(doc.Name)


def _named(doc, steps):
    """A box each whose Length is a formula with another step's size."""
    out = []
    for kind, label, formula, want in (
        ("cylinder", "Diameter", "%s * 2", 24),
        ("box", "Height", "%s * -3", 30),
        ("sphere", "Diameter", "%s + 1 mm", 17),
        ("torus", "Inner Diameter", "%s / 2", 20),
        ("box", "Width", "%s", 20),
    ):
        name = _rows(doc, steps[kind])[label]["name"]
        one = _make(doc, "box", length=1, width=2, height=3)
        _put(doc, one, "Length", formula % name)
        check(near(one.Length.Value, want), "%s %s in a formula: %s" % (kind, label, one.Length))
        shown = _rows(doc, one)["Length"]["expression"]
        check(shown == formula % name, "... shown as typed: %s" % shown)
        out.append((one, formula % name))
    return out


def named():
    doc = _doc("Named")
    steps = _all(doc)
    made = _named(doc, steps)
    _put(doc, steps["cylinder"], "Diameter", "30")
    _put(doc, steps["box"], "Height", "20")
    check(near(made[0][0].Length.Value, 60), "a changed diameter goes on: %s" % made[0][0].Length)
    check(near(steps["box"].Fission180Height.Value, 20), "a height turned up counts up")
    own = _make(doc, "cylinder", diameter=8, height=5)
    name = _rows(doc, own)["Diameter"]["name"]
    _put(doc, own, "Height", name + " * 2")
    check(near(own.Height.Value, 16), "a step's own size in its other one")
    high = _make(doc, "box", length=5, width=5, height=5, offset=12)
    _put(doc, high, "Offset", name + " + 1 mm")
    check(near(high.Shape.BoundBox.ZMin, 9), "an offset by another step's size")
    App.closeDocument(doc.Name)


def renamed():
    """A user parameter and a step's size get other names: the formulas typed in the steps'
    dialogs say the new one, and the step can still be changed."""
    from fission180 import coil, parameters, primitives

    doc = _doc("Renamed")
    parameters.add_user(doc, "W", "mm", "14")
    steps = _all(doc)
    _put(doc, steps["cylinder"], "Diameter", "W * 2")
    _put(doc, steps["torus"], "Inner Diameter", "W * 3")
    row = _rows(doc, steps["cylinder"])["Diameter"]
    parameters.rename_model(doc, row, "Post")
    _put(doc, steps["box"], "Length", "Post / 2")
    parameters.rename_user(doc, "W", "Wide")
    parameters.rename_model(doc, _rows(doc, steps["cylinder"])["Diameter"], "Pole")
    doc.recompute()
    said = [
        _rows(doc, steps[kind])[label]["expression"]
        for kind, label in (
            ("cylinder", "Diameter"),
            ("torus", "Inner Diameter"),
            ("box", "Length"),
        )
    ]
    check(said == ["Wide * 2", "Wide * 3", "Pole / 2"], "the new names are said: %s" % said)
    said = [
        primitives.read(steps["torus"])[2]["expressions"],
        primitives.read(steps["box"])[2]["expressions"],
    ]
    want = [{"inner_diameter": "Wide * 3"}, {"length": "Pole / 2"}]
    check(said == want, "in the dialogs too: %s" % said)
    _put(doc, steps["cylinder"], "Height", "9")
    _put(doc, steps["box"], "Width", "8")
    parameters.set_user(doc, "Wide", "20")
    doc.recompute()
    check(near(steps["cylinder"].Radius.Value, 20), "still follows after another edit")
    check(near(steps["box"].Length.Value, 20), "... the box too: %s" % steps["box"].Length)
    body = doc.addObject("PartDesign::Body", "Body")
    plane = [o for o in body.Origin.OriginFeatures if o.Name.startswith("XY_Plane")][0]
    wound = coil.make((plane, ""), {"diameter": 40, "expressions": {"diameter": "Wide * 2"}})
    doc.recompute()
    parameters.rename_user(doc, "Wide", "W")
    doc.recompute()
    said = coil.read(wound)[1]["expressions"] if len(coil.read(wound)) == 2 else coil.read(wound)
    check("W * 2" in str(said), "a coil's: %s" % (said,))
    App.closeDocument(doc.Name)


def _opened_again(doc, folder):
    path = os.path.join(folder, "%s.FCStd" % doc.Name)
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    return App.openDocument(path)


def kept():
    from fission180 import model_names, parameters

    folder = tempfile.mkdtemp(prefix="fission180_sizes_")
    doc = _doc("Kept")
    steps = _all(doc)
    _named(doc, steps)
    model_names.keep_all(doc)
    want = [
        (r["name"], r["label"], r["value"], r["expression"])
        for r in parameters.model_parameters(doc)
    ]
    doc = _opened_again(doc, folder)
    got = [
        (r["name"], r["label"], r["value"], r["expression"])
        for r in parameters.model_parameters(doc)
    ]
    check(got == want, "the same after opening: %s" % [p for p in zip(want, got) if p[0] != p[1]])
    post = [o for o in doc.Objects if "Fission180Diameter" in o.PropertiesList][0]
    _put(doc, post, "Diameter", "15")
    lengths = [round(o.Length.Value, 6) for o in doc.Objects if hasattr(o, "Width")]
    check(30 in lengths, "a formula still follows after opening: %s" % lengths)
    App.closeDocument(doc.Name)
    shutil.rmtree(folder, ignore_errors=True)


def older():
    from fission180 import parameters

    doc = _doc("Older")
    steps = _all(doc)
    for step in steps.values():  # (as a version before saved them)
        for prop in list(parameters.primitive_sizes.SHOWN.values()):
            if prop in step.PropertiesList:
                step.setExpression(prop, None)
                step.removeProperty(prop)
    doc.recompute()
    for kind, step in steps.items():
        check(_values(doc, step) == WANT[kind], "older %s is listed" % kind)
    check(
        not steps["sphere"].State or "Touched" not in steps["sphere"].State, "listing changes none"
    )
    check("Fission180Diameter" not in steps["sphere"].PropertiesList, "... and adds nothing")
    _named(doc, steps)
    App.closeDocument(doc.Name)


def refused():
    doc = _doc("Refused")
    steps = _all(doc)
    for kind, label, text in (("cylinder", "Diameter", "0"), ("box", "Length", "bread")):
        try:
            _put(doc, steps[kind], label, text)
        except Exception as exc:
            check(len(str(exc)) > 10 and "Traceback" not in str(exc), "said: %s" % exc)
        else:
            check(False, "%s taken for a %s" % (text, label))
    for kind, step in steps.items():
        check(_values(doc, step) == WANT[kind], "%s unchanged: %s" % (kind, _values(doc, step)))
    App.closeDocument(doc.Name)


def _tool(name, args, error=False):
    from fission180.ai import headless

    HOST[0] = HOST[0] or headless.HeadlessHost()
    answer = headless.call(name, args, HOST[0])
    check(bool(answer["is_error"]) == error, "%s: %s" % (name, answer["text"][:300]))
    return answer["text"]


def rows():
    _tool("new_design", {"name": "Rows"})
    _tool("primitive", {"kind": "cylinder", "diameter": 10, "height": 20, "operation": "new_body"})
    _tool(
        "coil",
        {
            "diameter": 30,
            "height": 20,
            "revolutions": 2,
            "section_size": 3,
            "operation": "new_body",
        },
    )
    _tool("edit_configurations", {"action": "create"})
    coil = [
        o.Name for o in App.ActiveDocument.Objects if getattr(o, "Fission180Type", "") == "Coil"
    ][0]
    columns = [
        {"kind": "size", "target": "Primitive1", "size": "Diameter"},
        {"kind": "size", "target": coil, "size": "Diameter"},
    ]
    _tool("edit_configurations", {"action": "add_columns", "columns": columns})
    from fission180 import configurations, parameters

    table = configurations.stored(App.ActiveDocument)
    ids = [c["id"] for c in table["columns"]]
    values = {ids[0]: 16, ids[1]: 50}
    _tool("edit_configurations", {"action": "add", "name": "Big", "values": values})
    _tool("edit_configurations", {"action": "activate", "configuration": "Big"})
    found = {
        r["object"]: r["value"]
        for r in parameters.model_parameters(App.ActiveDocument)
        if r["label"] == "Diameter"
    }
    check(sorted(found.values()) == [16, 50], "a row's diameters: %s" % found)


def ai():
    _tool("new_design", {"name": "Tools"})
    _tool("primitive", {"kind": "cylinder", "diameter": 10, "height": 20, "operation": "new_body"})
    text = _tool("list_parameters", {})
    check('"label":"Diameter"' in text and '"value":10' in text, "listed for an AI: %s" % text)
    text = _tool("set_model_parameter", {"step": "Primitive1", "label": "Diameter", "value": 30})
    check("30 x 30 x 20 mm" in text, "set by its name: %s" % text)
    text = _tool("undo", {})
    check("10 x 10 x 20 mm" in text, "one undo step: %s" % text)
    _tool("set_parameter", {"name": "size", "value": 12})
    arguments = {"step": "Primitive1", "label": "Diameter", "value": "size * 2"}
    text = _tool("set_model_parameter", arguments)
    check("24 x 24 x 20 mm" in text, "a formula: %s" % text)
    text = _tool("set_parameter", {"name": "size", "value": 15})
    check("30 x 30 x 20 mm" in text, "the size follows the parameter: %s" % text)


CASES = (listed, set_, named, renamed, kept, older, refused, rows, ai)


def main():
    import sys

    wanted = os.environ.get("CASES", "").split()
    for case in CASES:
        if wanted and case.__name__.strip("_") not in wanted:
            continue
        try:
            case()
        except Exception:
            check(False, "%s stopped: %s" % (case.__name__, traceback.format_exc()[-900:]))
    print("\nprimitive sizes done %d" % _count[0], flush=True)
    sys.stdout.flush()
    os._exit(0)
