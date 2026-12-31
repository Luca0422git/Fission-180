# SPDX-License-Identifier: LGPL-2.1-or-later
"""Post Process read line by line, as the controller would, for Grbl, LinuxCNC, Mach3 / Mach4 and
Marlin: two jobs each, in millimetres and inches.

    freecadcmd -c "from Fission180Tests.headless import manufacture_post_check as c; c.main()"

Job A: a 60 x 40 x 12 plate: 2D Pocket and 2D Contour (flood), then a drill (mist).
Job B: a sign: Trace and Slot with an end mill, Engrave with another tool.

The reader here is its own (not manufacture_core.check_gcode): what each controller knows, one
tool state, every line. Before manufacture_post: no coolant at all, the way to each operation's
beginning at the Retract Height, Marlin's comments in brackets and its rapid moves at the last
cutting feed, nothing about G94 / G91.1, the spindle started where the tool stood."""

import math
import os
import re
import tempfile

import FreeCAD as App

from . import manufacture_depth_check as depth

COUNT = [0]
MM_PER_IN = 25.4

# the words each controller knows (its own documentation), one number each
KNOWN = {
    "grbl": "G0 G1 G2 G3 G4 G10 G17 G18 G19 G20 G21 G28 G30 G40 G49 G53 G54 G55 G56 G57 G58 G59 "
    "G61 G80 G90 G91 G91.1 G93 G94 M0 M1 M2 M3 M4 M5 M7 M8 M9 M30",
    "linuxcnc": "G0 G1 G2 G3 G4 G17 G20 G21 G28 G30 G40 G41 G42 G43 G49 G53 G54 G55 G56 G57 G58 "
    "G59 G61 G64 G80 G81 G82 G83 G73 G85 G90 G91 G91.1 G94 G98 G99 M0 M1 M2 M3 M4 M5 M6 M7 M8 "
    "M9 M30",
    "mach3_mach4": "G0 G1 G2 G3 G4 G17 G20 G21 G28 G30 G40 G41 G42 G43 G49 G53 G54 G55 G56 G57 "
    "G58 G59 G61 G64 G80 G81 G82 G83 G73 G85 G90 G91 G91.1 G94 G98 G99 M0 M1 M2 M3 M4 M5 M6 M7 "
    "M8 M9 M30",
    # (G17 and G54 need options of its build; without them they are ignored)
    "marlin": "G0 G1 G2 G3 G4 G17 G21 G54 G55 G56 G57 G58 G59 G90 G91 M0 M3 M4 M5 M7 M8 M9 M117",
}
MOTION = ("G0", "G1", "G2", "G3", "G81", "G82", "G83", "G73", "G85")
WORD = re.compile(r"([A-Z])(-?\d+\.?\d*|-?\.\d+)")


def _print(ok, what, detail=""):
    COUNT[0] += 1
    if ok:
        print("post check ok %s" % what)
    else:
        print("post check BAD %s (%s)" % (what, str(detail)[:900]), flush=True)


def read(text, post, units):
    """Every line, one state: {"wrong": [what no controller of this kind should be given],
    "cuts": [(tool, spindle, coolant, feed, end in mm)], "first": per operation the height of its
    first way sideways, "rapid": the feeds of rapid moves, "end": the state at the end}."""
    scale = MM_PER_IN if units == "in" else 1.0
    known = KNOWN[post].split()
    at = [None, None, None]
    state = {"tool": None, "spin": 0.0, "coolant": "", "feed": None, "up": False, "wait": None}
    wrong, cuts, first, codes_seen = [], [], [], []
    absolute, sideways, started = True, False, False
    motion = None
    rapids = set()
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";")[0] if post == "marlin" else re.sub(r"\([^()]*\)", "", raw)

        def bad(what):
            wrong.append("line %d %r: %s" % (number, raw, what))

        if len(raw) > 80 and line.strip():
            bad("longer than Grbl's 80 characters")
        if not line.strip():
            said = re.search(r"T(\d+) ", raw)
            if said and ("Put in" in raw or "put in" in raw):
                state["tool"] = int(said.group(1))
            continue
        if line.startswith("M117"):
            continue
        rest = WORD.sub("", line).strip()
        if rest:
            bad("not understood: %r" % rest)
        words = WORD.findall(line)
        codes = [letter + ("%g" % float(value)) for letter, value in words if letter in "GM"]
        values = {letter: float(value) for letter, value in words if letter not in "GMN"}
        for code in codes:
            codes_seen.append(code)
            if code not in known:
                bad("%s does not know %s" % (post, code))
        if len([c for c in codes if c in MOTION]) > 1 or len([c for c in codes if c[0] == "M"]) > 1:
            bad("two commands of one kind in a line")
        if "G91" in codes:
            absolute = False
        if "G90" in codes:
            absolute = True
        if "M6" in codes:
            if state["spin"]:
                bad("tool change with the spindle turning")
            state["tool"] = int(values["T"])
        if "M3" in codes or "M4" in codes:
            if started and at[2] is None:
                bad("the spindle starts before the tool was sent up")
            state["spin"] = values.get("S", 0.0)
        if "M5" in codes:
            state["spin"] = 0.0
        if "M0" in codes and (state["spin"] or state["coolant"]):
            bad("a stop with the spindle or the coolant on")
        for code, kind in (("M7", "mist"), ("M8", "flood"), ("M9", "")):
            if code in codes:
                state["coolant"] = kind
        for code in codes:
            if code in MOTION:
                motion = code
        if "G80" in codes:
            motion = None
        axes = [a for a in "XYZ" if a in values]
        if not axes or "G4" in codes:
            continue
        if not absolute or "G53" in codes or "G28" in codes:
            at = [None, None, None]  # (up, away: not in the part's own coordinates)
            continue
        started = True
        end = [values[a] * scale if a in values else v for a, v in zip("XYZ", at)]
        if motion == "G0":
            if "F" in values:
                rapids.add(values["F"])
                state["feed"] = values["F"]
            elif post == "marlin" and state["feed"] is not None:
                rapids.add(state["feed"])
        elif motion is None:
            bad("a move with no command")
        else:
            state["feed"] = values.get("F", state["feed"])
            if not state["feed"]:
                bad("a cut with no feed")
            if not state["spin"]:
                bad("a cut with the spindle off")
            if None in at[:2]:
                bad("a cut from nobody knows where")
            if motion in ("G2", "G3"):
                centre = [
                    at[0] + values.get("I", 0.0) * scale,
                    at[1] + values.get("J", 0.0) * scale,
                ]
                a, b = (math.hypot(p[0] - centre[0], p[1] - centre[1]) for p in (at, end))
                if a < 1e-6 or abs(a - b) > 0.005 * (1.0 if scale == 1.0 else 1.6):
                    bad("an arc whose ends are %.4f and %.4f from its centre" % (a, b))
            cuts.append(
                (state["tool"], state["spin"], state["coolant"], state["feed"] * scale, tuple(end))
            )
        if ("X" in values or "Y" in values) and not sideways:
            first.append(at[2])
            sideways = True
        if motion == "G0" and axes == ["Z"] and end[2] is not None and end[2] >= 14.99:
            sideways = False  # (at the Clearance Height: another operation begins)
        at = end
    state["at"] = at
    return {
        "wrong": wrong,
        "cuts": cuts,
        "first": first,
        "rapid": rapids,
        "end": state,
        "codes": codes_seen,
    }


def job_a():
    import Part

    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    V = App.Vector
    plate = Part.makeBox(60, 40, 12).cut(Part.makeBox(24, 20, 6, V(8, 10, 6)))
    for y in (12, 28):
        plate = plate.cut(Part.makeCylinder(3, 12, V(45, y, 0)))
    doc, body = depth.make_doc(plate.removeSplitter(), "PostA")
    setup = cam.create_setup(doc, {"stock": {"side": 4, "top": 1, "bottom": 0}})
    mill = dict(core.make_tool("flat", 6), number=1)
    drill = dict(core.make_tool("drill", 6), number=2)
    holes = [
        (body, "Face%d" % (i + 1))
        for i, f in enumerate(body.Shape.Faces)
        if f.Surface.TypeId.endswith("Cylinder")
    ]
    ops = [
        cam.add_operation(setup, kind, refs, options)
        for kind, refs, options in (
            (
                "pocket2d",
                [(body, f) for f in depth.flat_at(body.Shape, 6)],
                {
                    "tool": mill,
                    "coolant": "flood",
                    "passes": {"multiple_depths": True, "stepdown": 3},
                },
            ),
            (
                "contour2d",
                [(body, f) for f in depth.flat_at(body.Shape, 0)],
                {
                    "tool": mill,
                    "coolant": "flood",
                    "passes": {"multiple_depths": True, "stepdown": 6},
                    "geometry": {"tabs": True},
                },
            ),
            (
                "drill",
                holes,
                {"tool": drill, "coolant": "mist", "passes": {"cycle": "deep_drilling"}},
            ),
        )
    ]
    return doc, setup, ops, {1: "flood", 2: "mist"}


def job_b():
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    doc, _body, sketch, _letters = depth.sign()
    setup = cam.create_setup(doc, {"stock": {"side": 3, "top": 1, "bottom": 0}})
    mill = dict(core.make_tool("flat", 3), number=4)
    vee = dict(core.make_tool("chamfer", 6), number=3)
    heights = {"bottom": {"from": "selection", "offset": -2}}
    ops = [
        cam.add_operation(setup, "trace", [(sketch, "Edge7")], {"tool": mill, "heights": heights}),
        cam.add_operation(setup, "slot", [(sketch, "Edge9")], {"tool": mill, "heights": heights}),
        cam.add_operation(setup, "engrave", [(sketch, "Edge7")], {"tool": vee}),
    ]
    return doc, setup, ops, {4: "", 3: ""}


def path_ends(cam, core, ops):
    """Where each cut of the operations' own toolpaths ends (drilling left out: a controller
    without G83 gets it as many moves)."""
    out = []
    for op in ops:
        at = [None, None, None]
        for command, params, _n in core.iter_gcode(cam.toolpath(op)):
            if command in ("G0", "G1", "G2", "G3"):
                at = [params.get(a, v) for a, v in zip("XYZ", at)]
                if command != "G0":
                    out.append(tuple(at))
    return out


def check_programs():
    from fission180 import manufacture as cam
    from fission180 import manufacture_core as core

    for name, make in (("A", job_a), ("B", job_b)):
        doc, setup, ops, wanted = make()
        errors = cam.generate(ops)
        _print(not errors, "job %s: generated" % name, errors)
        want = path_ends(cam, core, ops)
        for post in core.POSTS if name == "A" else ():  # (FreeCAD's posts: some write none)
            text = cam.post_process(setup, post, "mm", ops)["gcode"]
            words = [
                w for line in text.splitlines() for w in line.split("(")[0].split(";")[0].split()
            ]
            on = [
                w.replace("M0", "M") for w in words if w in ("M7", "M8", "M9", "M07", "M08", "M09")
            ]
            _print(on == ["M8", "M9", "M7", "M9"], "%s: coolant on and off" % post, on)
        for post in ("grbl", "linuxcnc", "mach3_mach4", "marlin"):
            for units in ("mm", "in") if post != "marlin" else ("mm",):
                what = "job %s, %s, %s" % (name, post, units)
                posted = cam.post_process(setup, post, units, ops)
                text = posted["gcode"]
                found = read(text, post, units)
                _print(not posted["check"]["problems"], what + ": checked", posted["check"])
                _print(not found["wrong"], what + ": every line understood", found["wrong"][:4])
                off = {
                    (tool, coolant)
                    for tool, _s, coolant, _f, _e in found["cuts"]
                    if coolant != wanted.get(tool)
                }
                _print(not off, what + ": the coolant asked for at every cut", off)
                low = [z for z in found["first"] if z is None or z < 14.99]
                _print(
                    not low and len(found["first"]) >= len(ops),
                    what + ": to each beginning at the Clearance Height",
                    found["first"],
                )
                end = found["end"]
                _print(
                    not end["spin"] and not end["coolant"] and end["at"][2] >= 14.99,
                    what + ": ends up, spindle and coolant off",
                    end,
                )
                # the same cuts, in the same order, as the toolpaths (units, rounding, arcs)
                ends = [e for _t, _s, _c, _f, e in found["cuts"]][: len(want)]
                far = max([abs(a - b) for p, q in zip(ends, want) for a, b in zip(p, q)] or [99.0])
                _print(
                    len(ends) == len(want) and far < 0.002, what + ": the toolpath's own cuts", far
                )
                head = text[: text.find("G0 ")]
                said = [c for c in ("G94", "G91.1", "G64 P") if c in head]
                need = {"marlin": [], "linuxcnc": ["G94", "G91.1", "G64 P"]}
                _print(
                    said == need.get(post, ["G94", "G91.1"]), what + ": the state it needs", said
                )
                if post == "marlin":
                    _print("(" not in text, what + ": no comments in brackets")
                    _print(found["rapid"] == {3000.0}, what + ": quick ways quick", found["rapid"])
                    _print("M117 " in text, what + ": the tool on its display")
                else:
                    _print(not found["rapid"], what + ": no feed on rapid moves", found["rapid"])
        App.closeDocument(doc.Name)


def check_files():
    """Split File and Safe Retracts."""
    from fission180 import manufacture as cam

    doc, setup, ops, _wanted = job_a()
    cam.generate(ops)
    folder = tempfile.mkdtemp(prefix="fission180_post_")
    path = os.path.join(folder, "1001.nc")
    one = cam.post_process(setup, "grbl", "mm", ops, path=path)
    _print(any("Split File" in n for n in one["check"]["notes"]), "two tools: told of Split File")
    out = cam.post_process(setup, "grbl", "mm", ops, path=path, split="tool")
    names = [os.path.basename(f) for f in out.get("files") or []]
    _print(names == ["1001_1_T1.nc", "1001_2_T2.nc"], "a file for each tool", names)
    for file, tool in zip(out["files"], (1, 2)):
        with open(file, encoding="utf-8") as handle:
            text = handle.read()
        found = read(text, "grbl", "mm")
        _print(not found["wrong"], "%s: every line understood" % file[-7:], found["wrong"][:4])
        _print({c[0] for c in found["cuts"]} == {tool}, "%s: its tool only" % file[-7:])
        _print("M0\n" not in text, "%s: no stop in it" % file[-7:])
    _print(not any("Split" in n for n in out["check"]["notes"]), "then nothing to tell")
    for post in ("grbl", "linuxcnc", "mach3_mach4"):
        for retract, line in (("G28", "G28 G91 Z0"), ("G53", "G53 G0 Z0")):
            text = cam.post_process(setup, post, "mm", ops, retract=retract)["gcode"]
            found = read(text, post, "mm")
            what = "%s, %s" % (post, retract)
            _print(not found["wrong"], what + ": every line understood", found["wrong"][:4])
            times = text.count(line + "\n")
            _print(times == 3, what + ": up at the start, at the change, at the end", times)
            if retract == "G28":
                after = text.count("G28 G91 Z0\nG90\n")
                _print(after == times, what + ": absolute again after it")
    try:
        cam.post_process(setup, "marlin", "mm", ops, retract="G28")
        _print(False, "Marlin's G28 refused")
    except cam.CamError as exc:
        _print("homes" in str(exc), "Marlin's G28 refused", exc)
    App.closeDocument(doc.Name)


def check_turned():
    """Two setups in one work offset: the spindle stands while the part is turned."""
    from fission180 import manufacture as cam

    doc, setup, ops, _wanted = job_a()
    other = cam.create_setup(doc, {"stock": {"side": 4, "top": 1, "bottom": 0}})
    body = [o for o in doc.Objects if getattr(o, "Shape", None) and o.Shape.Solids][0]
    tool = cam.op_data(ops[0])["options"]["tool"]
    more = cam.add_operation(
        other,
        "pocket2d",
        [(body, f) for f in depth.flat_at(body.Shape, 6)],
        {"tool": tool, "coolant": "flood"},
    )
    cam.generate(ops[:1] + [more])
    out = cam.post_groups([(setup, ops[:1]), (other, [more])], "linuxcnc", "mm")
    found = read(out["gcode"], "linuxcnc", "mm")
    _print(not found["wrong"], "two setups: nothing turns at the stop", found["wrong"][:4])
    _print(out["gcode"].count("M0\n") == 1, "two setups: one stop")
    _print({c[2] for c in found["cuts"]} == {"flood"}, "two setups: the coolant on again")
    App.closeDocument(doc.Name)


def check_without_window():
    """The Quest app's program has no FreeCADGui module, which FreeCAD's Custom operation imports at its top."""
    import sys

    from fission180 import manufacture_engine

    kept = {name: sys.modules.pop(name, None) for name in ("FreeCADGui", "Path.Op.Custom")}
    try:
        sys.modules["FreeCADGui"] = None  # (what "import FreeCADGui" fails with)
        manufacture_engine._window_module()
        import Path.Op.Custom as custom

        _print(callable(custom.Create), "no window module: Custom opens all the same")
    finally:
        for name, module in kept.items():
            sys.modules.pop(name, None)
            if module is not None:
                sys.modules[name] = module


GROUPS = (
    ("programs", check_programs),
    ("files", check_files),
    ("turned", check_turned),
    ("window", check_without_window),
)


def main():
    only = [w for w in os.environ.get("FISSION180_POST_FILTER", "").split(",") if w]
    for name, check in GROUPS:
        if only and name not in only:
            continue
        try:
            check()
        except Exception as exc:
            import traceback

            _print(False, name, "%s: %s" % (exc, traceback.format_exc()[-700:]))
    print("post check done %d" % COUNT[0], flush=True)
