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
        # a tray's corners (golden sheetmetal_edge_flange_tray, sheetmetal_plastic_tools): by hand
        # the relief takes the plate's corner past both bends' ends, 0.25 mm3 where the 4 mm circle
        # alone took 0.15104 and left a tooth; a tray saved before keeps its four teeth
        _call("new_design")
        _sheet((0, 0), (50, 0), (50, 30), (0, 30))
        _edge((25, 0, 1), (25, 30, 1), (0, 15, 1), (50, 15, 1), height=10)
        _near("a tray", _shape().Volume, 2867.24422, 1e-4)
        for step in _doc().Objects:
            if since.PROP in step.PropertiesList:
                step.removeProperty(since.PROP)
        reopened()
        _near("...one saved before", _shape().Volume, 2867.24422 + 4 * (0.25 - 0.151043), 1e-4)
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
    # (0.09896 a corner less than until 2026-12-22, by hand: no_teeth_in_a_corner)
    _near("...and all four are cut", _shape().Volume, 36161.649, 0.01)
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


def _rule(**values):
    """The design's sheet rule, 2 mm steel bent round 2 mm, as the rules' dialog changes it."""
    if "Steel 2 mm" in _state.get("rules", ()):
        return _call("sheet_metal_rule", rule="Steel 2 mm", set=values)
    values = dict({"thickness": 2, "bend_radius": "Thickness"}, **values)
    _state["rules"] = ("Steel 2 mm",)
    return _call("sheet_metal_rule", rule="Steel 2 mm", set=values, active=True,
                 **{"from": "Steel (mm)"})


def _corner(gap, relief, angle=90.0, size=8, placement="intersection"):
    """A shelf's web with a flange down its back and one along its top, mitred at the corner."""
    _state["rules"] = ()
    _call("new_design")
    _rule(miter_gap=gap, corner_relief_2bend_shape=relief, corner_relief_2bend_size=size,
          corner_relief_2bend_placement=placement)
    _sheet((0, 0), (0, -120), (-20, -120), (-150, -20), (-150, 0))
    return _edge((0, -60, 2), (-75, 0, 2), height=35, angle=angle, datum="outer",
                 position="inside")


def flat_folds_back():
    """The two flanges of a mitred corner are cut at a slant in the part and square in the flat
    piece: made from the side outside the bends it was too long, and bent up its flanges ran into
    each other (2 mm steel, the rule's own gap: 0.6 mm). The flat's outline is bent back here:
    no two flanges may share room, and nothing may stick out of the part."""
    import itertools

    from fission180 import flatpattern
    from fission180 import sheetmetal_unfold as unfolder

    rows = [(90.0, gap, relief) for gap in (1, 2, 4) for relief in ("round", "square")]
    rows += [(45.0, 1, "round"), (45.0, 4, "square"), (135.0, 1, "square"), (135.0, 2, "square")]
    # (reliefs that leave a scrap of the bend at a wall's end, or stop within the bend)
    rows += [(90.0, 0.5, "round", 3, "tangent"), (60.0, 4, "square", 3, "tangent"),
             (120.0, 4, "round", 8, "intersection")]
    for angle, gap, relief, *more in rows:
        what = "%g degrees, gap %g mm, %s relief %s" % (angle, gap, relief, more or "")
        if _corner(gap, relief, angle, *more) is None:
            _print(False, "%s: %s" % (what, _state["text"][:200]))
            continue
        body = [o for o in _doc().Objects if o.TypeId == "PartDesign::Body"][0]
        solid = body.Tip.Shape.Solids[0]
        volumes = []
        for side, height in ((-1, 0.0), (1, 2.0)):
            faces = body.Tip.Shape.Faces
            lie = [i for i, f in enumerate(faces) if f.normalAt(0, 0).z * side > 0.999
                   and abs(f.CenterOfMass.z - height) < 1e-6]
            face = max(lie, key=lambda i: faces[i].Area)
            _folded, flat = flatpattern.unfolded(body, "Face%d" % (face + 1))
            bent = []
            for fmap, slab in flat.slabs:
                piece = flat.shape.common(slab)
                bent += [(fmap, t) for t in unfolder._fold_piece(fmap, piece, flat.thickness, 0.0)]
            shared = max([a.common(b).Volume for (i, a), (j, b) in itertools.combinations(bent, 2)
                          if i is not j] or [0.0])
            _print(shared < 1e-3, "%s: folded back, %.3f mm3 in two flanges" % (what, shared))
            outside = sum(piece.cut(solid).Volume for _i, piece in bent)
            _print(outside < 0.5, "...%.3f mm3 outside the part" % outside)
            volumes.append(flat.shape.Volume)
        _near("...the same piece from either side", volumes[0], volumes[1], 0.05)


def hole_across_a_bend():
    """A screw hole in a box's lip that reaches into the lip's bend: its wall slants through the
    bend, and folded back that slant lies on the part itself. It was taken for a flange running
    into another one, with a warning, and the hole was laid by another outline."""
    from fission180 import flatpattern

    _plate()
    _edge((100, 30, 1), height=20)
    top = _shape().BoundBox.ZMax
    _edge((99, 30, top), height=8)
    top = _shape().BoundBox.ZMax
    for middle, reach in ((96.4, 2.5), (96.0, 3.0), (95.5, 3.5)):
        _call("extrude", profile=_sketch({"circle": [middle, 30, reach]}, offset=top),
              distance=-3.2, operation="cut")
        body = [o for o in _doc().Objects if o.TypeId == "PartDesign::Body"][0]
        faces = body.Tip.Shape.Faces
        lie = [i for i, f in enumerate(faces) if f.normalAt(0, 0).z < -0.999
               and abs(f.CenterOfMass.z) < 1e-6]
        _sub, flat = flatpattern.unfolded(body, "Face%d" % (lie[0] + 1))
        _print(not flat.clash, "a hole %g mm into the lip's bend: %r" % (reach, flat.clash))
        _print(len(flat.bends) == 2, "...%d bends" % len(flat.bends))
        _call("undo")


def _saved_and_opened():
    """The design saved, closed and opened again, everything computed anew."""
    import FreeCAD as App

    path = os.path.join(tempfile.mkdtemp(prefix="sm_tab_saved_"), "saved.FCStd")
    _doc().saveAs(path)
    App.closeDocument(_doc().Name)
    App.openDocument(path)
    for obj in _doc().Objects:
        obj.touch()
    _doc().recompute()


def front_plane_flange():
    """A flange of a sketch on the Front plane goes to +Y, as an extrude of that sketch: it went
    to -Y. One made before, or by an older step list, stays where it is."""
    from fission180 import sheetmetal_flange as flange
    from fission180.ai.ops import step_rules

    def box():
        found = _shape().BoundBox
        return [round(found.YMin, 6), round(found.YMax, 6)]

    plate = _sketch({"rect": [0, 0, 60, 40]}, plane="XZ")
    said = _state["text"]
    base = _call("flange", kind="base", profile=plate)
    _print("goes +Y" in said and box() == [0, 1], "a plate on XZ: y %s (%s)" % (box(), said[-90:]))
    _call("extrude", profile=plate, distance=5, operation="new_body")
    other = [o for o in _doc().Objects if o.TypeId == "PartDesign::Body"][-1].Shape.BoundBox
    _print(abs(other.YMin) < 1e-6 and abs(other.YMax - 5) < 1e-6,
           "...an extrude of its sketch: y %.3f to %.3f" % (other.YMin, other.YMax))
    _saved_and_opened()
    _print(box() == [0, 1], "...saved and opened again: y %s" % box())
    step = [o for o in _doc().Objects if flange.is_flange(o)][0]
    step.setPropertyStatus(flange.FRONT, "-LockDynamic")
    step.removeProperty(flange.FRONT)  # (a design saved before)
    step.touch()
    _doc().recompute()
    _print(base is not None and box() == [-1, 0], "...a flange without the note: y %s" % box())
    flange.update(step, options={"orientation": "side2"})
    _doc().recompute()
    _print(box() == [0, 1], "...its other side, edited: y %s" % box())

    for flip, want in ((False, [0, 25]), (True, [-25, 0])):
        _call("new_design")
        line = _call("create_curve_sketch", plane="XZ",
                     curves=[{"polyline": [[0, 0], [30, 0], [30, 20]]}])
        _call("flange", kind="contour", profile=line, distance=25, flip=flip)
        _print(box() == want, "a contour flange on XZ, flip %s: y %s" % (flip, box()))
    _call("new_design")
    plate = _sketch({"rect": [0, 0, 60, 40]}, plane="XZ")
    now, step_rules.FLANGE_AWAY = step_rules.FLANGE_AWAY, 99  # (as an older step list is built)
    try:
        _call("flange", kind="base", profile=plate)
    finally:
        step_rules.FLANGE_AWAY = now
    _print(box() == [-1, 0], "...by step rules 10: y %s" % box())


def answers_for_an_ai():
    """What a fresh AI missed (a folded shelf bracket, 2026-12-22): the sheet edges near a point
    with none, the flat pattern in inspect_design, a rule's answer without its 20 fields."""
    _call("sheet_metal_rule", rule="Thin", **{"from": "Steel (mm)"},
          set={"thickness": 1.5, "miter_gap": 0.4}, active=True)
    rule = _data()["rule"]
    _print(sorted(rule) == ["bend_radius", "in_mm", "k_factor", "miter_gap", "name", "thickness",
                            "units"], "the rule's answer: %s" % sorted(rule))
    _print(rule["in_mm"] == {"thickness": 1.5, "bend_radius": 1.5, "miter_gap": 0.4},
           "...%s" % rule["in_mm"])
    _call("sheet_metal_rule", rule="Thin")
    _print(len(_data()["rule"]) == 17, "...looked at: %d fields" % len(_data()["rule"]))
    _plate()
    done = _edge((50, 2, 0), height=20)
    said = _state["text"]
    _print(done is None and "[50, 0, 0] (2 mm away)" in said and said.count("mm away)") == 3,
           "no edge there: %s" % said[:260])
    _print(_edge((50, 0, 0), height=20) is not None and _shape().BoundBox.ZMin < -19,
           "...the edge it names is one, and the underside's edge bends down")
    _call("inspect_design", snapshot=False)
    _print("flat_patterns" not in _data(), "no flat pattern: nothing is said")
    size = _flat(dict(BOTTOM, normal=[0, 0, 1], at={"axis": "z", "value": "max"}))
    _call("inspect_design", snapshot=False)
    line = _data().get("flat_patterns", [""])[0]
    _print(line.startswith("Flat") and ": %g x " % size[1] in line and "1 bend, up to date" in line,
           "inspect_design: %s" % line)


def flat_square_to_the_fold():
    """A triangular web with flanges on its two legs lay on its slanted edge: 176.5 x 146.5 mm of
    sheet became a tilted, bigger blank. A flat pattern saved before stays as it was."""
    from fission180 import flatpattern

    _sheet((0, 0), (150, 0), (0, 120))
    _edge((60, 0, 1), (0, 50, 1), height=25)
    # by hand: a flange of 25 inside the sheet adds 25 + 1 - 2 - 2 + the allowance of the bend
    more = 25.0 + 1.0 - 2.0 - 2.0 + _allowance()
    found = _flat()
    _near("a triangular web, laid square: long side", found[1], 150 + more, 1e-3)
    _near("...short side", found[0], 120 + more, 1e-3)
    _print("%.4f" % found[1] in _state["text"].split("{")[0], "...the answer says the blank's size")
    _saved_and_opened()
    fp = flatpattern.all_of(_doc())[0]
    size = (fp.FlatLength.Value, fp.FlatWidth.Value)
    _near("...saved and opened again", max(size), 150 + more, 1e-3)
    setattr(fp, flatpattern.SQUARE, False)  # (one saved before)
    _doc().recompute()
    _print(fp.FlatLength.Value > 200, "...one saved before stays: %.3f" % fp.FlatLength.Value)
    for old in flatpattern.all_of(_doc()):
        _doc().removeObject(old.Name)
    _call("new_design")
    _sheet((0, 0), (150, 0), (0, 120))
    found = _flat()
    slant = math.hypot(150, 120)
    _near("no fold: along the longest edge", found[1], slant, 1e-3)


def no_teeth_in_a_corner():
    """A miter gap wider than the corner relief reaches left the corner of the plate standing
    between the two bends, one or two teeth of 0.4 to 1.8 mm. By hand, 2 mm sheet and radius,
    flanges inside the edges: the bends start at x = -4 and y = -4, and end where the gap crosses
    that, gap / sqrt 2 further: no sheet is left between those two points and the corner."""
    import FreeCAD as App
    import Part

    V = App.Vector
    for relief, gap in (("round", 2), ("round", 4), ("square", 4), ("square", 2)):
        _corner(gap, relief)
        leg = gap / math.sqrt(2.0)
        points = [V(-4, -4, 0), V(-4, -4 - leg, 0), V(-4 - leg, -4, 0), V(-4, -4, 0)]
        between = Part.Face(Part.makePolygon(points)).extrude(V(0, 0, 2))
        left = _shape().common(between).Volume
        _print(left < 1e-3, "%s relief, gap %g: %.4f mm3 of the corner left" % (relief, gap, left))
        beside = max(4 + leg, 8.2)
        _print(_shape().isInside(V(-4.05 - beside, -4.05 - beside, 1), 1e-6, False),
               "...and the plate beside it stays")
    # a design saved before keeps its teeth until its flange is edited
    from fission180 import sheetmetal_since as since

    said, log = [], since.log
    since.log = said.append
    try:
        _corner(4, "round")
        now = _shape().Volume
        for step in _doc().Objects:
            if since.PROP in step.PropertiesList:
                step.removeProperty(since.PROP)
        path = os.path.join(tempfile.mkdtemp(prefix="sm_teeth_"), "saved.FCStd")
        _doc().saveAs(path)
        App.closeDocument(_doc().Name)
        App.openDocument(path)
        step = [o for o in _doc().Objects if o.Name.startswith("Flange")][1]
        step.touch()
        _doc().recompute()
        kept = _shape().Volume
        _print(kept > now + 1.0 and len(said) == 1,
               "a design from before keeps its corner (%.3f, new %.3f): %s" % (kept, now, said))
        _call("edit_step", step=step.Name, set={"height": 35})
        _near("...edited, it is made the new way", _shape().Volume, now)
    finally:
        since.log = log


def _shelf():
    """The 2 mm shelf bracket of 2026-12-22: web, two flanges, holes in both, rounded corners."""
    _state["rules"] = ()
    _call("new_design")
    _rule()
    _call("flange", kind="base", orientation="side1", profile=_sketch({"polyline": [
        [0, 0], [0, -120], [-20, -120], [-150, -20], [-150, 0]]}, plane="YZ"))
    _edge((2, 0, -60), (2, -75, 0), height=35, datum="outer", position="inside")
    for plane, axis, normal, circles, size in (
            ("XZ", "y", [0, 1, 0], ([20, -30, 1], [20, -100, 1]), 5.5),
            ("XY", "z", [0, 0, 1], ([20, -40, 1], [20, -130, 1]), 4.5)):
        sketch = _call("create_sketch", plane=plane, geometry=[{"circle": c} for c in circles],
                       face={"type": "plane", "normal": normal, "count": 1,
                             "at": {"axis": axis, "value": "max"}})
        _print("does not follow" not in _state["text"] and "It is on the face" in _state["text"],
               "a sketch on %s with a face lies on that face" % plane)
        _call("hole", sketch=sketch, diameter=size, extent="all")
    _call("sheet_metal_fillet", sets=[
        {"edges": [[35, -1, -120], [35, -150, -1]], "radius": 8},
        {"edges": [[1, -150, -20], [1, -20, -120]], "radius": 8}])
    _call("flat_pattern", face={"type": "plane", "normal": [-1, 0, 0], "count": 1,
                                "at": {"axis": "x", "value": "min"}})


def _rounded():
    """Whether the four corners of the shelf are round and its four holes open."""
    import FreeCAD as App

    shape = _shape()
    points = [(34.5, -1, -119.5), (34.5, -149.5, -1), (1, -149.7, -20.2), (1, -20.2, -119.7),
              (20, -1, -30), (20, -1, -100), (20, -40, -1), (20, -130, -1)]
    return not any(shape.isInside(App.Vector(*p), 1e-6, True) for p in points)


def later_steps_follow_a_corner():
    """A corner relief of another size or shape gives the sheet's faces new numbers: a sketch on
    a flange ("No planar face in AttachEngine3D...") and the corner fillet ("Pick the corner
    edges to round.") lost what they were on, and stayed red with the old size put back."""
    from fission180 import flatpattern

    _shelf()
    _print(_errors() == [] and _rounded(), "a shelf bracket: %s" % _errors())
    flat = flatpattern.all_of(_doc())[0]
    for shape, size in (("round", 10), ("round", 12), ("square", 8), ("round", 8), ("round", 16),
                        ("square", 12)):
        _rule(corner_relief_2bend_size=size, corner_relief_2bend_shape=shape)
        red = _errors()
        _print(red == [] and _rounded(),
               "...corner relief %s %g mm: the holes and corners follow: %s" % (shape, size, red))
        _doc().recompute()
        off = abs(flat.Shape.Solids[0].Volume - _shape().Volume)
        _print(off < 260 and not flatpattern.trouble(flat), "...and the flat pattern: %.1f" % off)


def flat_says_what_is_wrong():
    """With a step in red the flat pattern stayed the one from before, without a word."""
    from fission180 import flatpattern, timeline_ops

    _shelf()
    flat = flatpattern.all_of(_doc())[0]
    fillet = [o for o in _doc().Objects if o.Name.startswith("SheetMetalFillet")][0]
    fillet.Size = 400
    _rule(corner_relief_2bend_size=12)
    timeline_ops.recompute(_doc())
    off = _shape().Volume - flat.Shape.Solids[0].Volume
    _call("check_design")
    _print("is laid flat without" in _state["text"] and "NOT OK" in _state["text"],
           "...check_design says so: %s" % _state["text"][:80])
    path = os.path.join(tempfile.mkdtemp(prefix="sm_dxf_"), "red.dxf")
    _call("export_flat_pattern", path=path)
    _print("is laid flat without" in _state["text"], "...and its export: %s" % _state["text"][-150:])
    fillet.Size = 8
    timeline_ops.recompute(_doc())
    well = _shape().Volume - flat.Shape.Solids[0].Volume
    _near("...it was the part without that step", off, well, 1e-2)
    _call("check_design")
    _print("laid flat without" not in _state["text"] and flatpattern.trouble(flat) == "",
           "...put right: nothing to say")
    # an end that cannot be cut back is said too
    from fission180 import sheetmetal_foldback as foldback

    cut_back, foldback._down = foldback._down, lambda fmap: 1 / 0
    try:
        flatpattern._LAST.clear()
        flat.touch()
        _doc().recompute()
        _call("check_design")
        _print("bent up could not be checked" in _state["text"].replace("it is ", ""),
               "a flat that may not fold back says so: %s" % flatpattern.trouble(flat))
    finally:
        foldback._down = cut_back
        flatpattern._LAST.clear()


def sketch_on_the_far_side():
    """A sketch on XZ looks to -Y: on a face that looks to +Y it stayed on the plane ("no face it
    picked lies in that plane") and did not follow the part."""
    box = _call("extrude", distance=10, profile=_sketch({"rect": [0, 0, 40, 20]}))
    _print(box is not None, "a plate 40 x 20 x 10")
    sketch = _call(
        "create_sketch", plane="XZ", offset=20, geometry=[{"rect": [5, 2, 10, 5]}],
        face={"type": "plane", "normal": [0, 1, 0], "count": 1,
              "at": {"axis": "y", "value": "max"}})
    _print("does not follow" not in _state["text"], "a sketch on its back")
    _call("extrude", distance=3, profile=sketch)
    _near("...its extrude goes out of the part", _shape().BoundBox.YMax, 23)
    _near("...in the plane's axes", _shape().Volume, 40 * 20 * 10 + 5 * 3 * 3)
    # the plate made deeper: what is on its back goes with it
    first = [o for o in _doc().Objects if o.TypeId == "Sketcher::SketchObject"][0]
    long = [i for i, c in enumerate(first.Constraints)
            if c.Type in ("Distance", "DistanceY") and abs(abs(c.Value) - 20) < 1e-6]
    first.setDatum(long[0], first.Constraints[long[0]].Value * 1.5)
    _doc().recompute()
    _near("...and follows the face", _shape().BoundBox.YMax, 33)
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


def lid_from_either_side():
    """A shoe box lid laid flat from its outside came out with side walls 121.39 mm wide, from its
    inside 119.39 (an agent's box, 2026-12-22); get_step did not say which face it lay on, and the
    flat was deleted and made again to change it."""
    from fission180 import flatpattern

    _call("create_sketch", plane="XY", offset=40.2, geometry=[{"center_rect": [0, 0, 122.8, 82.8]}])
    _call("flange", kind="base", profile="Sketch1")
    _call("flange", kind="edge", height=12, datum="outer", position="inside",
          edges={"type": "line", "at": {"axis": "z", "value": "min"}, "count": 4})
    top = {"type": "plane", "normal": [0, 0, 1], "at": {"axis": "z", "value": "max"}, "count": 1}
    under = dict(top, normal=[0, 0, -1])

    def walls():
        """The widths of the four side walls at their free ends."""
        flat = flatpattern.flat_solid(flatpattern.all_of(_doc())[0])
        box = flat.BoundBox
        return sorted(round(e.Length, 4) for e in flat.Edges if len(e.Vertexes) == 2 and any(
            all(abs(getattr(v, axis) - at) < 1e-6 for v in e.Vertexes) for axis, at in (
                ("X", box.XMin), ("X", box.XMax), ("Y", box.YMin), ("Y", box.YMax)))
            and abs(e.Vertexes[0].Z) < 1e-6 and abs(e.Vertexes[1].Z) < 1e-6)

    sizes, wide = [], []
    for face in (top, under):
        sizes.append(_flat(face))
        wide.append(walls())
    bend = math.pi / 2 * 1.44
    want = (82.8 - 4 + 2 * bend + 20, 122.8 - 4 + 2 * bend + 20, 4)
    _print(all(all(abs(a - b) < 1e-3 for a, b in zip(got, want)) for got in sizes),
           "a lid laid flat from either side: %s (by hand %s)" % (sizes, want))
    # (the inside of the corner, and half the 1 mm gap across it, at each end)
    ends = [round(v - 2 * (1 + math.sqrt(0.5)), 4) for v in (82.8, 82.8, 122.8, 122.8)]
    _print(wide == [ends, ends], "...its side walls too: %s (by hand %s)" % (wide, ends))
    _call("get_step", step="FlatPattern1")
    face = _data().get("definition", {}).get("face", {})
    _print(face.get("normal") == [0, 0, -1] and bool(face.get("pick")),
           "...get_step says the face: %s" % face)
    ok = _call("edit_step", step="FlatPattern1", set={"face": top})
    _print(ok is not None and walls() == ends, "...laid from the other side by edit_step")
    _call("edit_step", step="FlatPattern1", set={"face": face["pick"]})
    _call("get_step", step="FlatPattern1")
    _print(_data()["definition"]["face"]["normal"] == [0, 0, -1], "...and back, by what it said")
    _call("undo")
    _call("get_step", step="FlatPattern1")
    _print(_data()["definition"]["face"]["normal"] == [0, 0, 1], "...one Undo step")
    ok = _call("edit_step", step="FlatPattern1", set={"height": 3})
    _print(ok is None and "face" in _state["text"], "...what it takes: %s" % _state["text"][:90])
    _call("edit_step", step="FlatPattern1", set={"face": dict(top, normal=[1, 0, 0], at={
        "axis": "x", "value": "max"})})
    side = [round(v, 3) for v in _data()["flat_size_mm"]]
    _print(sorted(side) == [round(v, 3) for v in want[:2]], "...from a side wall: %s" % side)


def rule_follows_a_parameter():
    """A parameter's name given as a rule's thickness was worked out once: the parameter changed,
    the sheet stayed 1 mm (an agent's box with a lid, 2026-12-22)."""
    from fission180 import parameters, params_recompute, sheetmetal, sheetmetal_rules

    def rule(**fields):
        return _call("sheet_metal_rule", rule="Steel (mm)", set=fields)

    def tray(flange):
        """The tray's volume with `sheet` thick walls, its bend radius and gap as given."""
        _doc().recompute()
        return _shape().Volume if flange else None

    _call("set_parameter", parameters={"sheet": 1, "gap": 0.5})
    _call("sheet_metal_rule", rule="Steel (mm)", active=True)
    _plate()
    _edge((50, 0, 1), (0, 30, 1), height=15)
    one = tray(True)
    rule(thickness="sheet", miter_gap="gap * 2")
    _print(_data()["rule"]["thickness"] == "sheet" and _data()["rule"]["in_mm"]["thickness"] == 1,
           "a rule's thickness is a parameter: %s" % _data()["rule"]["thickness"])
    _near("...the same part so far", tray(True), one, 1e-6)
    _call("set_parameter", name="sheet", value=2)
    two = tray(True)
    _print(_errors() == [] and two > one * 1.9, "...2 mm: %.4f, %s" % (two, _errors()))
    _call("undo")
    _near("...undone", tray(True), one, 1e-6)
    _call("set_parameter", name="sheet", value=2)
    _call("set_parameter", name="gap", value=1)
    held = sheetmetal.rule_for_body(sheetmetal.sheet_metal_bodies(_doc())[0])
    _print((held["thickness"], held["miter_gap"]) == (2, 2), "...the gap follows its own")
    wide = tray(True)
    # the same with plain numbers
    rule(thickness=2, miter_gap=1)
    _near("...as with plain numbers", two, tray(True), 1e-6)
    left = [p for p in sheetmetal.rules_object(_doc()).PropertiesList
            if p.endswith(("_thickness", "_miter_gap"))]
    _print(not left and not parameters.users_of(_doc(), "sheet"),
           "...a number put in ends it: %s" % left)
    rule(miter_gap=2)
    _near("...and the gap", wide, tray(True), 1e-6)
    # renamed (the parameter, and the rule), saved, opened again
    rule(thickness="sheet / 2")
    parameters.rename_user(_doc(), "sheet", "steel")
    own = sheetmetal.find_rule(_doc(), "Steel (mm)")
    sheetmetal_rules.save_design_rule(_doc(), dict(own, name="Mine"), old_name="Steel (mm)")
    path = os.path.join(tempfile.mkdtemp(prefix="sm_rule_"), "rule.FCStd")
    _call("save_as", path=path)
    _call("close_design")
    _call("open_design", path=path)
    _call("set_parameter", name="steel", value=3)
    _call("sheet_metal_rule", rule="Mine", active=True)
    found = _data()["rule"]
    _print(found["thickness"].replace(" ", "") == "steel/2" and found["in_mm"]["thickness"] == 1.5
           and _errors() == [], "...renamed, saved and opened: %s" % found["thickness"])
    _near("...the sheet too", min(e.Length for e in _shape().Edges
                                  if abs(e.tangentAt(e.FirstParameter).z) > 0.999), 1.5, 1e-6)
    # what cannot be followed is refused with the reason
    ok = _call("sheet_metal_rule", rule="Mine", set={"miter_gap": "Thickness * 2 + gap"})
    _print(ok is None and "both Thickness and a parameter" in _state["text"],
           "...Thickness and a parameter in one: %s" % _state["text"][:120])
    ok = _call("sheet_metal_rule", rule="Mine", set={"thickness": "shet"})
    _print(ok is None and "shet" in _state["text"], "...no such name: %s" % _state["text"][:120])
    # a bend in a part made sheet metal, with no flange that brings the rule in
    _call("new_design")
    _call("set_parameter", parameters={"bend_r": 1})
    _call("extrude", profile=_sketch({"rect": [0, 0, 60, 20]}), distance=1)
    _call("convert_to_sheet_metal", face=BOTTOM)
    name = sheetmetal.body_rule_name(sheetmetal.sheet_metal_bodies(_doc())[0])
    _call("sheet_metal_rule", rule=name, set={"bend_radius": "bend_r"})
    line = _sketch({"line": [30, -5, 30, 25]}, offset=1)
    _call("bend", lines=line, stationary=[5, 10, 1])
    parameters.set_user(_doc(), "bend_r", "4 mm")
    params_recompute.settle(_doc())  # (the window does, before each recompute)
    _doc().recompute()
    radii = sorted({round(f.Surface.Radius, 6) for f in _shape().Faces
                    if hasattr(f.Surface, "Radius")})
    _print(radii == [4, 5], "...a bend with no flange before it: %s" % radii)


def plastic_rule_follows_a_parameter():
    """The same for a plastic rule's wall thickness."""
    from fission180 import parameters, params_recompute, plastic

    _call("set_parameter", parameters={"wall": 2})
    _call("plastic_rule", rule="ABS 2 mm", set={"thickness": "wall"})
    row = _data()["rule"]
    _print((row["thickness"], row["values"]["thickness"]) == ("wall", 2),
           "a plastic rule's thickness is a parameter: %s" % row["thickness"])
    _call("extrude", profile=_sketch({"rect": [0, 0, 60, 40]}), distance=20)
    _call("shell", faces={"normal": [0, 0, 1], "count": 1}, thickness=2)
    body = [o for o in _doc().Objects if o.TypeId == "PartDesign::Body"][0]
    plastic.remember_links(body.Tip, "shell", body)  # (the dialog's OK does)
    parameters.set_user(_doc(), "wall", "3 mm")
    params_recompute.settle(_doc())
    _doc().recompute()
    _print(plastic.rule_for_body(body)["thickness"] == 3, "...3 mm: the rule follows")
    _near("...and the shell made with it", _shape().Volume, 60 * 40 * 20 - 54 * 34 * 17, 1e-3)


def converted_and_drawn_anew():
    """Convert to Sheet Metal stays right when the sketch under it is drawn anew, so that FreeCAD loses the picked face: its
    number can be an edge of the sheet by then, and the step was red. Another thickness, or no sheet, is still said."""
    import FreeCAD as App
    import Part
    from fission180 import sm_convert, timeline_ops

    def bent(wide, high, thick=2.0, corner=5.0):  # an L of sheet with a round bend, outside radius `corner`
        inner, zero = corner - thick, App.Vector(0, 0, 1)
        middle, half = App.Vector(corner, corner, 0), math.pi
        line = lambda *p: Part.LineSegment(App.Vector(p[0], p[1], 0), App.Vector(p[2], p[3], 0))  # noqa: E731
        return [line(corner, 0, wide, 0), line(wide, 0, wide, thick), line(wide, thick, corner, thick),
                Part.ArcOfCircle(Part.Circle(middle, zero, inner), half, 1.5 * half), line(thick, corner, thick, high),
                line(thick, high, 0, high), line(0, high, 0, corner),
                Part.ArcOfCircle(Part.Circle(middle, zero, corner), half, 1.5 * half)]  # fmt: skip

    doc = _doc()
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Bent")
    sketch = body.newObject("Sketcher::SketchObject", "Lines")
    sketch.Geometry = bent(60, 40)
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile, pad.Length = sketch, 30
    doc.recompute()
    face = next("Face%d" % i for i, f in enumerate(pad.Shape.Faces, 1) if abs(f.CenterOfMass.y) < 1e-6)
    step = sm_convert.make(body, pad, face)
    timeline_ops.recompute(doc)
    timeline_ops.remember_references(doc)

    def drawn(curves):
        """New curves first, then the old ones go: else FreeCAD gives them the old numbers and finds the face itself."""
        count = sketch.GeometryCount
        for curve in curves:
            curve.translate(App.Vector(0.3, 0.2, 0))
        sketch.addGeometry(curves)
        sketch.delGeometries(list(range(count)))
        timeline_ops.recompute(doc)
        timeline_ops.settle(doc)

    turned = bent(60, 40)
    for what, curves in (("from another corner", turned[1:] + turned[:1]), ("the other way round", bent(60, 40)[::-1]),
                         ("longer", bent(80, 30)[2:] + bent(80, 30)[:2])):  # fmt: skip
        drawn(curves)
        seen = pad.Shape.getElement(step.Face[1][0]) if not step.Face[1][0].startswith("?") else None
        wide = seen is not None and seen.Area > 500
        same = abs(step.Shape.Volume - pad.Shape.Volume) < 1e-6
        _print(step.isValid() and wide and same,
               "drawn anew %s: still sheet metal (%s, %s)" % (what, step.Face[1], step.getStatusString()[:80]))
    drawn(bent(60, 40, thick=1.5))
    _print("1.500 mm thick now" in step.getStatusString(), "...thinner: %s" % step.getStatusString()[:90])
    drawn([Part.LineSegment(App.Vector(*a, 0), App.Vector(*b, 0)) for a, b in
           (((0, 0), (60, 0)), ((60, 0), (0, 40)), ((0, 40), (0, 0)))])  # fmt: skip
    _print("Invalid" in step.State, "...a wedge is no sheet: %s" % step.getStatusString()[:90])
    drawn(bent(60, 40))
    _print(step.isValid(), "...and right again: %s" % step.getStatusString()[:90])


CASES = [corner_closure_picks, steps_in_between, trimmed_edge_again, its_own_wall_gone,
         copies_are_sheet_metal, pockets_in_the_flat, pocket_unfolded_and_refolded,
         plate_of_holes, why_it_is_no_sheet, flange_in_a_notch, hem_in_a_notch,
         one_boss_on_a_big_plate, saved_before_the_reliefs, many_flanges_at_once,
         every_face_free_form, mirrored_component, flat_folds_back, hole_across_a_bend,
         front_plane_flange, answers_for_an_ai,
         flat_square_to_the_fold, no_teeth_in_a_corner,
         later_steps_follow_a_corner, flat_says_what_is_wrong, sketch_on_the_far_side,
         two_radii_converted, converted_and_drawn_anew, rule_follows_a_parameter,
         plastic_rule_follows_a_parameter, lid_from_either_side]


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
