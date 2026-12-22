# SPDX-License-Identifier: LGPL-2.1-or-later
"""The SHEET METAL tab used as a person builds, in real FreeCAD without a window
(Fission180Tests/unit/test_sheet_metal_tab_freecad.py runs it): every case builds its part with
the AI tools (the dialogs' own code) and compares it with sizes worked out here by hand, for
sheet 1 mm thick, bend radius 1 mm, K factor 0.44. FISSION180_SM_TAB_CASES runs some cases only.

Prints "sm tab OK|BAD <what>" and "sm tab done <n>"."""

import json
import math
import os
import tempfile
import traceback

os.environ.setdefault("FISSION180_AI_NAMES", "off")

BOTTOM = {"type": "plane", "normal": [0, 0, -1], "at": {"axis": "z", "value": "min"}, "count": 1}
_state = {"n": 0, "run": None, "text": ""}


def _print(ok, what):
    _state["n"] += 1
    print("sm tab %s %s" % ("OK" if ok else "BAD", what), flush=True)


def _near(what, got, want, tol=2e-3):
    ok = got is not None and abs(got - want) <= tol
    _print(ok, "%s: %s (by hand %.4f)" % (what, got if got is None else round(got, 4), want))


def _call(tool, **args):
    """The id the tool made (True without one), None when it refused."""
    from fission180.ai import headless
    from Fission180Tests.headless import runner

    answer = headless.call(tool, args, _state["run"].host)
    _state["text"] = answer["text"]
    return None if answer["is_error"] else (runner._ids_from(answer) or True)


def _data():
    return json.loads(_state["text"][_state["text"].find("{"):])


def _doc():
    import FreeCAD as App

    return App.ActiveDocument


def _shape():
    """The solid of the design's first body."""
    return [o for o in _doc().Objects if o.TypeId == "PartDesign::Body"][0].Shape


def _errors():
    _doc().recompute()
    return ["%s: %s" % (o.Label, o.getStatusString()) for o in _doc().Objects
            if "Invalid" in o.State]


def _sketch(*geometry, **where):
    return _call("create_sketch", plane=where.get("plane", "XY"),
                 offset=where.get("offset", 0), geometry=list(geometry))


def _sheet(*points):
    return _call("flange", kind="base", profile=_sketch({"polyline": [list(p) for p in points]}))


def _plate():
    return _sheet((0, 0), (100, 0), (100, 60), (0, 60))


def _edge(*points, **options):
    """An edge flange on the edges nearest to `points`."""
    return _call("flange", kind="edge", edges=[[float(v) for v in p] for p in points], **options)


def _flat(face=BOTTOM):
    """The flat pattern made anew: (short side, long side, area, bends)."""
    from fission180 import flatpattern

    for old in flatpattern.all_of(_doc()):
        _doc().removeObject(old.Name)
    if _call("flat_pattern", face=face) is None:
        return None
    data = _data()
    return tuple(sorted(data["flat_size_mm"])) + (len(data["bends"]),)


def _ring(angle=90.0):
    """The cross section of a bend: a ring from radius 1 to 2."""
    return math.radians(angle) / 2.0 * 3.0


def _allowance(angle=90.0):
    return math.radians(angle) * 1.44


# -- Corner Closure ------------------------------------------------------------------------------
def corner_closure_picks():
    """Which of the two long edges of a flange's end was picked changed the part: an inside edge
    gave a sliver and a third bend, or a corner that could not be laid flat."""

    def end_edges(axis, value):
        """The long edges of a wall's end, the one nearest the plate first."""
        found = []
        for edge in _shape().Edges:
            ends = [getattr(v.Point, axis) for v in edge.Vertexes]
            if edge.Length > 10 and edge.CenterOfMass.z > 4 and max(abs(p - value) for p in ends) < 1e-3:
                found.append(edge.CenterOfMass)
        other = "x" if axis == "y" else "y"
        return [list(c) for c in sorted(found, key=lambda c: getattr(c, other))]

    for angle in (90, 60):
        found = set()
        for one, two in ((0, 0), (1, 0), (0, 1), (1, 1)):
            _call("new_design")
            _sheet((0, 0), (100, 0), (100, 55), (95, 55), (95, 60), (0, 60))
            _edge((100, 20, 1), height=20, angle=angle)
            _edge((50, 60, 1), height=20, angle=angle)
            if not _call("corner_closure", dominant=end_edges("y", 55)[one],
                         submissive=end_edges("x", 95)[two], alignment="overlap", gap=0.5, overlap=1):
                found.add(_state["text"][:200])
                continue
            volume = round(_shape().Volume, 3)
            flat = _flat()
            found.add((volume, flat[2] if flat else _state["text"][:200]))
        _print(len(found) == 1 and min(found)[1] == 2,
               "%d degrees: one corner, whichever edges are picked: %s" % (angle, sorted(found, key=str)))
        if angle == 90 and len(found) == 1:
            # the plate, two bends, two walls 19 high: one to the outside of the corner, the
            # other a sheet and the gap shorter
            _near("...its volume", min(found)[0], 98 * 58 + _ring() * 156 + 19 * (60 + 100 - 1.5))


# -- edit chains ---------------------------------------------------------------------------------
HOLE = math.pi * 25


def _hole():
    """A hole of radius 5 in the plate, away from everything the later steps pick."""
    return _call("extrude", profile=_sketch({"circle": [30, 20, 5]}), distance=10,
                 operation="cut", direction="symmetric")


def _slot():
    return _call("extrude", profile=_sketch({"rect": [90, 20, 110, 25]}), distance=10,
                 operation="cut", direction="symmetric")


def steps_in_between():
    """A sheet metal step picks its edges and faces on the step before it. Another step there (a
    hole the flange never touches) took the flange with it: suppressed together, red once the
    hole was deleted, and not to be moved before it."""
    bend_line = {"line": [60, -5, 60, 65]}

    def unfold():
        return _call("unfold", face=BOTTOM, all=True) and _slot() and _call("refold")

    steps = {
        "a flange": lambda: _edge((0, 30, 1), height=15),
        "a hem": lambda: _call("hem", edges=[[100, 20, 21]], type="open"),
        "a bend": lambda: _call("bend", stationary=[10, 30, 1], lines=_call(
            "create_curve_sketch", plane="XY", offset=1, curves=[bend_line])),
        "a corner round": lambda: _call(
            "sheet_metal_fillet", edges=[[0, 0, 0.5], [0, 60, 0.5]], radius=5),
        "a corner closure": lambda: _call(
            "corner_closure", dominant=[100, 55, 12], submissive=[95, 60, 12], gap=0.5),
        "an unfold, slot and refold": unfold,
    }
    for name, make in steps.items():
        for tool, does in (("suppress_step", "suppressed"), ("delete_step", "deleted"),
                           ("move_step", "moved after it")):
            if tool == "move_step" and name in ("a bend", "an unfold, slot and refold"):
                continue  # (their own sketch comes after the hole; three steps)
            _call("new_design")
            if name == "a corner closure":
                _sheet((0, 0), (100, 0), (100, 55), (95, 55), (95, 60), (0, 60))
            else:
                _plate()
            if name != "a bend":
                _edge((100, 20, 1), height=20)
            if name == "a corner closure":
                _edge((50, 60, 1), height=20)
            hole = _hole()
            step = make()
            if not step:
                _print(False, "%s: %s" % (name, _state["text"][:200]))
                continue
            before = _shape().Volume
            if tool == "move_step":
                _call(tool, step=step, before=hole)
            else:
                _call(tool, steps=[hole])
            text, errors = _state["text"][:160].split("Bodies now")[0], _errors()
            _print(not errors, "%s, the hole before it %s: no step fails %s" % (name, does, errors))
            _near("...%s" % text, _shape().Volume, before + (0 if tool == "move_step" else HOLE))


def trimmed_edge_again():
    """A notch takes the end off the flange's edge: with the notch off, the flange runs along
    the whole edge, and back."""
    _plate()
    notch = _call("extrude", profile=_sketch({"rect": [90, 40, 110, 70]}), distance=10,
                  operation="cut", direction="symmetric")
    _edge((100, 20, 1), height=20)
    short, whole = _shape().Volume, 98 * 60 + _ring() * 60 + 19 * 60
    _call("suppress_step", steps=[notch])
    _near("the notch suppressed, the flange along the whole edge", _shape().Volume, whole)
    _call("suppress_step", steps=[notch], suppress=False)
    _near("the notch back", _shape().Volume, short)
    _call("delete_step", steps=[notch])
    _near("the notch deleted", _shape().Volume, whole)


def its_own_wall_gone():
    """The hem on a wall goes with the wall, the steps after it that need nothing of it stay
    (an Unfold and a Refold went off too: they rested on a face of the part)."""
    _plate()
    wall = _edge((100, 30, 1), height=20)
    _edge((50, 60, 1), height=15, width_type="symmetric", width=40)
    _call("hem", edges=[[100, 30, 21]], type="open")
    _hole()
    _call("unfold", face=BOTTOM, all=True)
    _call("extrude", profile=_sketch({"circle": [20, 40, 4]}), distance=10, operation="cut",
          direction="symmetric")
    _call("refold")
    _call("suppress_step", steps=[wall])
    said = _state["text"].split("Bodies now")[0]
    _print("Hem" in said and "fold" not in said, "the wall suppressed: " + said)
    _print(not _errors(), "...and no step fails: %s" % _errors())


def copies_are_sheet_metal():
    """Flat Pattern asked to convert a copy of a sheet metal body to sheet metal first."""
    from fission180 import sheetmetal

    ways = {
        "Create Copy": lambda body: _call("move_copy", bodies=[body], dy=100, rz=30, copy=True),
        "Mirror": lambda body: _call("mirror", body=True, plane="YZ", operation="new_body"),
        "Rectangular Pattern": lambda body: _call(
            "rectangular_pattern", body=True, direction="Y", quantity=2, distance=100),
        "Split Body": lambda body: _split(body),
    }

    def _split(body):
        from fission180.ai import headless

        answer = headless.call("split_body", {"body": body, "tool": "XZ"}, _state["run"].host)
        _state["text"] = answer["text"]

    for name, make in ways.items():
        _call("new_design")
        plate = _sheet((0, -20), (100, -20), (100, 40), (0, 40))
        _edge((100, 10, 1), height=20)
        make(plate)
        found = [o for o in _doc().Objects if o.TypeId == "PartDesign::Body"]
        rules = [sheetmetal.body_rule_name(b) for b in found]
        _print(rules == ["Steel (mm)"] * 2, "%s: both bodies are sheet metal %s" % (name, rules))
        made = _call("activate", target=found[-1].Name) and _flat()
        _near("...and the new one is laid flat", made and made[1], 98 + _allowance() + 19)


# -- pockets, counterbores, text on the flat pattern ----------------------------------------------
def _layers():
    """{DXF layer: entities on it} of the flat pattern's file, the profiles only."""
    from fission180 import flatpattern, flatpattern_dxf

    path = os.path.join(_state["run"].folder, "flat.dxf")
    flatpattern.export_dxf(flatpattern.all_of(_doc())[0], path)
    with open(path, encoding="ascii") as handle:
        found = flatpattern_dxf.count_by_layer(handle.read())
    return {k.replace("_PROFILES", ""): sum(v.values()) for k, v in found.items() if "PROF" in k}


def _cut(shape, offset=0, **options):
    return _call("extrude", profile=_sketch(*shape, offset=offset), distance=5, operation="cut",
                 **options)


def pockets_in_the_flat():
    """A pocket 0.5 mm deep in the stationary face was a hole through the flat pattern and its
    DXF, a countersink a hole of its big diameter, and a pocket in the other face was gone."""
    through = {"direction": "symmetric"}
    disc = lambda r: ({"circle": [20, 20, r]},)  # noqa: E731
    cases = {
        # name: (cuts, what they take, layers from below, layers from above)
        "a pocket 0.5 deep": (
            [(disc(4), 0.5, {})], 8 * math.pi, {"FEATURE_DOWN": 1}, {"FEATURE_UP": 1}),
        "a pocket from below": (
            [(disc(4), 0.5, {"flip": True})], 8 * math.pi, {"FEATURE_UP": 1}, {"FEATURE_DOWN": 1}),
        "a ring 0.3 deep": (
            [(disc(8) + disc(6), 0.7, {})], 28 * math.pi * 0.3, {"FEATURE_DOWN": 2}, None),
        "a counterbored hole": (
            [(disc(8), 0.7, {}), (disc(4), 0, through)], math.pi * (64 * 0.3 + 16 * 0.7),
            {"INTERIOR": 1, "FEATURE_DOWN": 1}, {"INTERIOR": 1, "FEATURE_UP": 1}),
        "a hole counterbored on both sides": (
            [(disc(8), 0.7, {}), (disc(8), 0.3, {"flip": True}), (disc(4), 0, through)],
            math.pi * (64 * 0.6 + 16 * 0.4),
            {"INTERIOR": 1, "FEATURE_UP": 1, "FEATURE_DOWN": 1},
            {"INTERIOR": 1, "FEATURE_UP": 1, "FEATURE_DOWN": 1}),
        "a plain hole": ([(disc(4), 0, through)], 16 * math.pi, {"INTERIOR": 1}, {"INTERIOR": 1}),
    }
    top = {"type": "plane", "normal": [0, 0, 1], "at": {"axis": "z", "value": 1}, "count": 1}
    whole = (98 + _allowance() + 29) * 60
    for name, (cuts, taken, below, above) in cases.items():
        for face, side, want in ((BOTTOM, "below", below), (top, "above", above)):
            if want is None:
                continue
            _call("new_design")
            _plate()
            _edge((100, 30, 1), height=30)
            for shape, offset, options in cuts:
                _cut(shape, offset, **options)
            flat = _flat(face)
            if flat is None:
                _print(False, "%s, seen from %s: %s" % (name, side, _state["text"][:200]))
                continue
            _near("%s, seen from %s, laid flat" % (name, side), _data()["volume_mm3"], whole - taken)
            layers = _layers()
            _print(layers == dict(want, OUTER=4), "...and in its DXF: %s" % layers)


def pocket_unfolded_and_refolded():
    """An Unfold step shows the pocket as deep as it is, and the Refold gives the part back."""
    _plate()
    _edge((100, 30, 1), height=30)
    _cut(({"circle": [20, 20, 4]},), 0.5)
    before = _shape().Volume
    _call("unfold", face=BOTTOM, all=True)
    _near("a pocket 0.5 deep, unfolded", _shape().Volume,
          (98 + _allowance() + 29) * 60 - 8 * math.pi)
    _call("refold")
    _near("...and folded back", _shape().Volume, before)


def plate_of_holes():
    """A plate with a hole every 10 mm: the 81 points tried to measure its thickness all lay in
    holes ("the thickness could not be measured at that face")."""
    _sheet((0, 0), (100, 0), (100, 100), (0, 100))
    _edge((100, 50, 1), height=20)
    hole = _cut(({"circle": [10, 10, 3]},), direction="symmetric")
    _call("rectangular_pattern", features=[hole], direction="X", quantity=9, distance=10,
          distribution="spacing", direction2="Y", quantity2=9, distance2=10)
    flat = _flat()
    _near("a plate with 81 holes is laid flat" if flat else _state["text"][:200],
          flat and _data()["volume_mm3"], (98 + _allowance() + 19) * 100 - 81 * 9 * math.pi)


def why_it_is_no_sheet():
    """The reason named a sharp corner to fillet where the part has walls of two thicknesses, or
    a boss standing on it."""
    def angle(wall):
        """An angle of two walls 1 mm and `wall` mm thick, its bend rounded."""
        _call("extrude", distance=40, profile=_sketch({"polyline": [
            [0, 0], [50, 0], [50, 30], [50 - wall, 30], [50 - wall, 1], [0, 1]]}, plane="XZ"))
        for x, z, radius in ((50 - wall, 1, 1), (50, 0, 2)):
            _call("fillet", radius=radius, edges={
                "type": "line", "parallel": [0, 1, 0], "count": 1,
                "at": [{"axis": "x", "value": x}, {"axis": "z", "value": z}]})
        return _call("convert_to_sheet_metal", face=BOTTOM)

    _print(angle(1.0) is not None, "an angle 1 mm thick is sheet metal: " + _state["text"][:100])
    _call("new_design")
    made = angle(1.5)
    _print(made is None and "1.500 mm thick" in _state["text"],
           "an angle of 1 and 1.5 mm: " + _state["text"][:200])
    _call("new_design")
    _plate()
    _edge((100, 30, 1), height=30)
    _call("extrude", profile=_sketch({"circle": [20, 20, 8]}, offset=1), distance=5,
          operation="join")
    _print(_flat() is None and "stands on the sheet" in _state["text"],
           "a boss on the sheet: " + _state["text"][:200])
    from fission180 import sheetmetal_unfold

    _call("new_design")
    _plate()
    _cut(({"circle": [20, 20, 8]}, {"circle": [20, 20, 4]}), direction="symmetric")
    try:
        sheetmetal_unfold.unfold(_shape(), "Face1", 0.44)
        reason = "none"
    except sheetmetal_unfold.UnfoldError as exc:
        reason = str(exc)
    _print("2 separate pieces" in reason, "a loose piece in the sheet: " + reason)


# -- a flange beside sheet that stays --------------------------------------------------------------
def _outline():
    """How many edges the flat pattern's outline has."""
    from fission180 import flatpattern

    outer, _interior, _bends = flatpattern.dxf_entities(flatpattern.all_of(_doc())[0])
    return len(outer)


def flange_in_a_notch():
    """A flange along the whole bottom of a notch, or on an edge that ends at an L's inside
    corner: its bend was joined to the sheet beside it, and laid flat the flange and that sheet
    were one piece, with nothing in the DXF to cut along."""
    from fission180 import flatpattern

    # round relief 1 wide, 0.5 past the bend, along the whole bend as it lies flat (+ 0.01)
    relief = 0.5 + _allowance() + 0.01 - 0.5 + math.pi / 8
    bent = _ring() + 19 - 2  # per mm of edge: the bend, the wall, the strip it replaces
    ell = [(0, 0), (100, 0), (100, 60), (60, 60), (60, 100), (0, 100)]
    notch = [(0, 0), (100, 0), (100, 60), (70, 60), (70, 30), (30, 30), (30, 60), (0, 60)]
    for name, points, edge, sheet, ends in (
            ("an L", ell, (80, 60, 1), 8400, 1), ("a notch", notch, (50, 30, 1), 4800, 2)):
        _call("new_design")
        _sheet(*points)
        _edge(edge, height=20)
        folded = sheet + 40 * bent - ends * relief
        _near("a flange in %s has its bend reliefs" % name, _shape().Volume, folded)
        plain = len(points)
        flat = _flat()
        _print(flat is not None and _outline() == plain + 8 * ends,
               "...and its flat pattern a line to cut along: %s edges (%d without)"
               % (flat and _outline(), plain))
    _call("unfold", face=BOTTOM, all=True)
    _cut(({"rect": [45, 25, 55, 35]},), direction="symmetric")
    _call("refold")
    # the cut takes 10 mm of the edge: 3 of sheet, the bend, and of the wall what is left of 10
    wall = 10 - 3 - _allowance()
    _near("...a cut across the bend folds back", _shape().Volume,
          folded - 10 * (3 + _ring() + wall))
    _call("new_design")
    _sheet(*notch)
    _call("flange", kind="contour", operation="join", profile=_call(
        "create_curve_sketch", plane="YZ", offset=30, curves=[{"line": [30, 1, 30, 15]}]))
    _print(_flat() is not None and _outline() == 24, "a contour flange there too: %s" % _outline())
    _call("new_design")
    _plate()
    _edge((100, 30, 1), height=20)
    _call("hem", edges=[[50, 60, 1]], type="open")
    interior = _flat() and flatpattern.dxf_entities(flatpattern.all_of(_doc())[0])[1]
    _print(interior == [], "a hem beside a flange is cut free up to the edge: %s" % interior)
    _call("new_design")
    _sheet((0, 0), (100, 0), (100, 60), (70, 60), (70, 30), (1.2, 30), (1.2, 60), (0, 60))
    _edge((50, 30, 1), height=20)
    _near("a tab narrower than the relief is not cut off", _shape().BoundBox.YMax, 60)


def hem_in_a_notch():
    """A hem beside sheet that stays was joined to it along its bend, as a flange once was."""
    _sheet((0, 0), (100, 0), (100, 60), (60, 60), (60, 40), (0, 40))
    _call("hem", edges=[[30, 40, 1]], type="open", length=4, gap=0.5)
    # the bend, half a turn at 0.25 to 1.25 mm, lies in the 1.25 mm before the edge
    plain = 4800 + 60 * (math.pi * 0.75 + 4 - 2 * 1.25)
    # round relief 1 wide, 0.5 past the bend, along the whole bend as it lies flat (+ 0.01)
    relief = 0.5 + math.pi * (0.25 + 0.44) + 0.01 - 0.5 + math.pi / 8
    _near("a hem beside standing sheet is cut free of it", _shape().Volume, plain - relief)
    flat = _flat()
    _print(flat is not None and _outline() == 6 + 8,
           "...with a line to cut along: %s edges (6 without)" % (flat and _outline()))


def one_boss_on_a_big_plate():
    """A boss smaller than a five hundredth of the plate was left out of the flat pattern
    without a word."""
    for what, radius, height in (("6 mm wide", 3, 2), ("1 mm wide, 0.3 mm high", 0.5, 0.3)):
        _call("new_design")
        _sheet((0, 0), (300, 0), (300, 200), (0, 200))
        _call("extrude", distance=height, operation="join",
              profile=_sketch({"circle": [100, 100, radius]}, offset=1))
        _near("a boss %s on a big plate" % what, _shape().Volume - 60000,
              math.pi * radius**2 * height)
        _print(_flat() is None and "stands on the sheet" in _state["text"],
               "...is told, not left out of the flat pattern: %s" % _state["text"][:90])


def saved_before_the_reliefs():
    """A design saved before flanges and hems got a relief beside standing sheet: its next
    recompute, whatever for, cut into the part. It keeps its shape, that is said once, and
    editing the flange brings it up to date."""
    import FreeCAD as App

    from fission180 import sheetmetal_since as since

    said, log = [], since.log
    since.log = said.append

    def reopened():
        path = os.path.join(tempfile.mkdtemp(prefix="sm_since_"), "saved.FCStd")
        _doc().saveAs(path)
        App.closeDocument(_doc().Name)
        App.openDocument(path)
        steps = [o for o in _doc().Objects if o.Name.startswith(("Flange", "Hem"))][1:]
        for step in steps:
            step.touch()
        _doc().recompute()
        return steps

    try:
        _sheet((0, 0), (100, 0), (100, 60), (60, 60), (60, 100), (0, 100))
        _edge((80, 60, 1), height=20)
        folded = _shape().Volume
        _near("a flange in an L", reopened() and _shape().Volume, folded)
        _print(not said, "...saved and opened again: nothing to say")
        for step in _doc().Objects:
            if since.PROP in step.PropertiesList:
                step.removeProperty(since.PROP)  # (as a design saved before has it)
        relief = 0.5 + _allowance() + 0.01 - 0.5 + math.pi / 8
        reopened()
        _near("...from before the reliefs: as it was", _shape().Volume, folded + relief)
        _print(len(said) == 1 and "earlier version" in said[0], "...said once: %s" % said)
        reopened()
        _near("...and the next time", _shape().Volume, folded + relief)
        _print(len(said) == 1, "...not said again: %d" % len(said))
        step = [o for o in _doc().Objects if o.Name.startswith("Flange")][1]
        _call("edit_step", step=step.Name, set={"height": 25})
        _near("...edited: with its relief", _shape().Volume, folded + 40 * 5)
        _print(_errors() == [], "...no step is red")
    finally:
        since.log = log


def many_flanges_at_once():
    """Four walls of a box took 3 s and twenty tabs 2 s: the same corner was worked out four
    times, and every pair of tabs was intersected. The tools of a corner are kept now; the box
    must be the one it was."""
    from fission180 import sheetmetal_relief as relief

    _sheet((0, 0), (200, 0), (200, 120), (0, 120))
    before = set(relief._KEPT)
    _edge((100, 0, 1), (100, 120, 1), (0, 60, 1), (200, 60, 1), height=20)
    made = len(set(relief._KEPT) - before)
    _print(made <= 1, "the four corners of a box are worked out once: %d" % made)
    _near("...and all four are cut", _shape().Volume, 36162.045, 0.01)
    corners = []
    for x, y in ((0, 0), (200, 0), (0, 120), (200, 120)):
        import FreeCAD as App
        import Part

        box = Part.makeBox(8, 8, 30, App.Vector(x - 4, y - 4, -2))
        corners.append(_shape().common(box).Volume)
    _print(max(corners) - min(corners) < 1e-3,
           "...the same way: %s" % [round(v, 4) for v in corners])
    _print(_shape().isValid() and _flat() is not None, "...a solid that lies flat")


def every_face_free_form():
    """Some CAD programs write a STEP file with every face a free-form surface: no flat wall and
    no bend was found in it."""
    import Part

    def parts():
        hole = {"circle": [40, 20, 5]}
        for name, edges, bends in (
                ("one flange", [(40, 0, 1)], 1), ("two walls that meet", [(40, 0, 1), (0, 20, 1)], 2)):
            _call("new_design")
            _call("flange", kind="base", profile=_sketch({"rect": [0, 0, 80, 40]}, hole))
            _edge(*edges, height=15)
            yield name, _shape().copy(), bends
        _call("new_design")
        _call("flange", kind="base", profile=_sketch({"rect": [0, 0, 80, 40]}, hole))
        _call("hem", edges=[[40, 0, 1]], type="open", length=4, gap=0.5)
        yield "a hem", _shape().copy(), 1

    for name, shape, bends in parts():
        path = os.path.join(tempfile.mkdtemp(prefix="sm_step_"), "part.step")
        shape.toNurbs().exportStep(path)
        kinds = {f.Surface.__class__.__name__ for f in Part.read(path).Faces}
        _call("new_design")
        _call("import_file", path=path)
        body = [o for o in _doc().Objects if o.TypeId == "PartDesign::Body" and o.Shape.Solids][0]
        _call("activate", target=body.Name)
        done = _call("convert_to_sheet_metal", face=BOTTOM)
        _print(done is not None and kinds == {"BSplineSurface"},
               "%s, all free-form surfaces, is made sheet metal: %s" % (name, _state["text"][:120]))
        _near("...the same part", body.Shape.Volume, shape.Volume)
        flat = _flat()
        _print(flat is not None and flat[2] == bends, "...it lies flat: %s" % (flat,))
        from fission180 import flatpattern

        pattern = flatpattern.all_of(_doc())
        inside = flatpattern.dxf_entities(pattern[0])[1] if pattern else []
        _print([e[0] for e in inside] == ["circle"], "...its hole a circle in the DXF: %s" % inside)


def mirrored_component():
    """The other hand of a sheet metal component was no sheet metal."""
    from fission180 import component_pattern, components, flatpattern, pattern, sheetmetal

    profile = _sketch({"polyline": [[0, 0], [80, 0], [80, 40], [50, 40], [50, 30], [0, 30]]})
    _call("flange", kind="base", profile=profile, operation="new_component")
    _edge((40, 0, 1), height=15)
    _edge((80, 20, 1), height=25, angle=60)
    doc = _doc()
    source = components.list_components(doc)[0]
    plane = [o for o in doc.Objects if getattr(o, "Role", "") == "YZ_Plane"][0]
    step = component_pattern.build("mirror", pattern.with_defaults(
        {"pattern_type": "components", "objects": [(source, "")], "plane": (plane, "")}))
    doc.recompute()
    flats = []
    for part in [source] + component_pattern.copies(step):
        body = [b for b in components.bodies_in(doc, part, True) if b.Shape.Solids][0]
        _print(sheetmetal.is_sheet_metal_body(body), "%s is sheet metal" % part.Label)
        shape = body.Shape
        face = next("Face%d" % (i + 1) for i, f in enumerate(shape.Faces)
                    if f.CenterOfMass.z < 1e-6 and f.Area > 1000)
        try:
            flats.append(flatpattern.create(body, face))
        except Exception as exc:
            _print(False, "...it does not lie flat: %s" % exc)
    doc.recompute()
    _print(len(flats) == 2 and abs(flats[0].Shape.Volume - flats[1].Shape.Volume) < 1e-6,
           "...both lie flat, the same size")
    if len(flats) == 2:
        # (each flat pattern lies along its own first edge: turned over in x or in y)
        off = [f.Shape.Solids[0].CenterOfMass - f.Shape.BoundBox.Center for f in flats]
        turned = [abs(off[0][k] + off[1][k]) < 1e-6 < abs(off[0][k]) for k in (0, 1)]
        same = [abs(off[0][k] - off[1][k]) < 1e-6 for k in (0, 1)]
        _print(turned in ([True, False], [False, True]) and same == [not t for t in turned],
               "...one the other way round: %s" % (off,))
    _print(_errors() == [], "...no step is red")


def two_radii_converted():
    """A second part converted, as thick as the first but bent tighter, took its rule over."""
    from fission180 import sheetmetal

    def angle(radius):
        _call("extrude", distance=40, profile=_sketch({"polyline": [
            [0, 0], [50, 0], [50, 30], [49, 30], [49, 1], [0, 1]]}, plane="XZ"))
        for x, z, r in ((49, 1, radius), (50, 0, radius + 1)):
            _call("fillet", radius=r, edges={
                "type": "line", "parallel": [0, 1, 0], "count": 1,
                "at": [{"axis": "x", "value": x}, {"axis": "z", "value": z}]})
        _call("convert_to_sheet_metal", face=BOTTOM)

    for i, radius in enumerate((3, 1.5, 3)):
        _call("new_component", label="Part %d" % (i + 1))
        angle(radius)
    found = [sheetmetal.rule_for_body(b)["bend_radius"] for b in _doc().Objects
             if b.TypeId == "PartDesign::Body" and sheetmetal.is_sheet_metal_body(b)]
    names = [r["name"] for r in sheetmetal.design_rules(_doc()) if "Converted" in r["name"]]
    _print(found == [3, 1.5, 3] and len(names) == 2,
           "three parts converted keep their own bend radius: %s, rules %s" % (found, names))


CASES = [corner_closure_picks, steps_in_between, trimmed_edge_again, its_own_wall_gone,
         copies_are_sheet_metal, pockets_in_the_flat, pocket_unfolded_and_refolded,
         plate_of_holes, why_it_is_no_sheet, flange_in_a_notch, hem_in_a_notch,
         one_boss_on_a_big_plate, saved_before_the_reliefs, many_flanges_at_once,
         every_face_free_form, mirrored_component, two_radii_converted]


def main():
    from Fission180Tests.headless import runner

    _state["run"] = runner.Run(tempfile.mkdtemp(prefix="sm_tab_"))
    only = [n for n in os.environ.get("FISSION180_SM_TAB_CASES", "").split(",") if n]
    for case in CASES:
        if only and case.__name__ not in only:
            continue
        try:
            _call("new_design")
            case()
        except Exception:
            _print(False, "%s raised: %s" % (case.__name__, traceback.format_exc()[-600:]))
    print("sm tab done %d" % _state["n"], flush=True)
