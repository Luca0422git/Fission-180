# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every MANUFACTURE operation, every way it goes into the stock and leaves it, posted and
checked by cam_safety_lib (the program's text on 3D cubes; nothing of the module). A program that
would break a tool, the part or the machine must be refused or warned about before it is
written; one that would not should not be. In real FreeCAD without a window:

    from Fission180Tests.headless import cam_safety_hunt as h; h.main()

FISSION180_CAM_POST=fanuc and FISSION180_CAM_UNITS=in: another post, inches.
FISSION180_CAM_PART=1/4 runs every fourth case; FISSION180_CAM_ONLY=text the ones named so.
Prints "cam safety <verdict> <case>: ..." and "cam safety done <n>". Verdicts: safe; refused;
warned (a fault, and it was said); SILENT (a fault nobody told); alarm (warned, no fault)."""

import json
import os
import re
import tempfile

import FreeCAD as App
import Part

from Fission180Tests.headless import cam_safety_lib as lib

V = App.Vector


# -- the part, twice: for FreeCAD and as a formula ------------------------------------------------
def part_shape():
    s = Part.makeBox(60, 40, 12)
    pocket = Part.makeBox(20, 16, 6, V(8, 8, 7))
    pocket = pocket.makeFillet(3.5, [e for e in pocket.Edges if abs(e.BoundBox.ZLength - 6) < 1e-6])
    s = s.cut(pocket)
    s = s.cut(Part.makeBox(6, 40, 5, V(34, 0, 8)))  # a groove, open at both ends
    s = s.cut(Part.makeCylinder(4, 12, V(50, 10, 0)))  # a through hole
    s = s.cut(Part.makeCylinder(3, 9, V(50, 28, 4)))  # a blind hole
    s = s.fuse(Part.makeCylinder(4, 4, V(16, 33, 12)))  # a boss on top
    return s.removeSplitter()


def part_formula(x, y, z):
    s = (x > 0) & (x < 60) & (y > 0) & (y < 40) & (z > 0) & (z < 12)
    u = abs(x - 18) - 6.5  # (the pocket, 20 x 16 round 18, 16, its corners round 3.5)
    v = abs(y - 16) - 4.5
    import numpy as np

    round_ = np.hypot(np.maximum(u, 0), np.maximum(v, 0)) < 3.5
    s &= ~(round_ & (z > 7))
    s &= ~((x > 34) & (x < 40) & (z > 8))
    s &= ~(np.hypot(x - 50, y - 10) < 4)
    s &= ~((np.hypot(x - 50, y - 28) < 3) & (z > 4))
    return s | ((np.hypot(x - 16, y - 33) < 4) & (z > 0) & (z < 16))


# -- the cases ---------------------------------------------------------------------------------
STOCKS = {
    "loose": {"side": 3, "top": 2, "bottom": 2},
    "tight": {"side": 0, "top": 0, "bottom": 0},
    "tall": {"side": 3, "top": 12, "bottom": 2},
    "small": {"side": -1, "top": -1, "bottom": 0},  # (smaller than the part)
}


def _tool(kind, d, number=1, **more):
    from fission180 import manufacture_core as core

    return core.make_tool(kind, d, number=number, **more)


def _long(kind, d, **more):
    sizes = {"flute_length": 40, "shoulder_length": 41, "body_length": 50, "overall_length": 80}
    return _tool(kind, d, **dict(sizes, **more))


def cases():
    """[(name, kind, picks, tool, options, stock)]"""
    out = []

    def add(name, kind, picks, tool, options=None, stock="loose"):
        out.append((name, kind, picks, tool, options or {}, stock))

    flat = _long("flat", 6)
    small = _long("flat", 4)
    steps = {"passes": {"multiple_depths": True, "stepdown": 2}}
    basic = {
        "face": ("", _long("flat", 16)),
        "adaptive2d": ("pocket", flat),
        "pocket2d": ("pocket", flat),
        "contour2d": ("bottom", flat),
        "slot": ("groove mid", small),
        "trace": ("pocket rim", _tool("chamfer", 6)),
        "engrave": ("pocket rim", _tool("chamfer", 6)),
        "chamfer2d": ("pocket rim", _tool("chamfer", 6)),
        "bore": ("through", flat),
        "circular": ("through", small),
        "drill": ("through", _long("drill", 8)),
        "adaptive3d": ("", flat),
        "pocket3d": ("pocket", flat),
        "parallel": ("", _long("ball", 6)),
        "contour3d": ("", flat),
    }
    for kind, (picks, tool) in basic.items():
        for stock in STOCKS:
            add("%s, %s stock" % (kind, stock), kind, picks, tool, {}, stock)
        if kind not in ("face", "trace", "engrave", "chamfer2d", "drill", "parallel"):
            add("%s in steps" % kind, kind, picks, tool, steps)
        # heights: feed and retract under the stock's top; everything as low as it is allowed
        low = {
            "heights": {
                "clearance": {"from": "retract", "offset": 1},
                "retract": {"from": "feed", "offset": 1},
                "feed": {"from": "top", "offset": 0.5},
                "top": {"from": "model_top", "offset": -4},
            }
        }
        add("%s, heights from the plate's top" % kind, kind, picks, tool, low, "loose")
        add("%s, the same in tall stock" % kind, kind, picks, tool, low, "tall")
        deeper = {"heights": {"bottom": {"from": "stock_bottom", "offset": -1.5}}}
        add("%s to 1.5 mm under the stock" % kind, kind, picks, tool, deeper)
        add("%s, a tool with short flutes" % kind, kind, picks, _short(tool), {}, "tall")
    for stock in STOCKS:
        add(
            "thread in the through hole, %s stock" % stock,
            "thread",
            "through",
            _thread(6),
            M9,
            stock,
        )
    add("thread in the blind hole", "thread", "blind", _thread(4.5), M7)
    add(
        "thread in the blind hole to 1 mm under it",
        "thread",
        "blind",
        _thread(4.5),
        core_merge(M7, {"heights": {"bottom": {"from": "hole_bottom", "offset": -1}}}),
    )
    add(
        "thread, heights in tall stock",
        "thread",
        "through",
        _thread(6),
        core_merge(M9, low),
        "tall",
    )
    add(
        "thread, a neck wider than the hole",
        "thread",
        "through",
        dict(_thread(6), neck_diameter=5.9),
        M9,
    )
    add(
        "thread, a neck too short",
        "thread",
        "through",
        dict(_thread(6), shoulder_length=6.0, body_length=8.0, holder={"diameter": 20}),
        M9,
    )
    add("thread, a mill wider than the hole", "thread", "through", _thread(9), M9)
    for ramp in ("plunge", "helix", "profile", "zigzag"):
        for kind, picks in (
            ("pocket2d", "pocket"),
            ("pocket2d", "groove"),
            ("contour2d", "bottom"),
            ("contour2d", "pocket"),
        ):
            for lead in (True, False) if kind == "contour2d" else (None,):
                link = {"ramp": ramp, "ramp_angle": 3}
                if lead is not None:
                    link.update(lead_in=lead, lead_out=lead)
                add(
                    "%s of the %s, %s%s"
                    % (
                        kind,
                        picks,
                        ramp,
                        "" if lead is None else ", leads" if lead else ", no leads",
                    ),
                    kind,
                    picks,
                    flat if picks == "bottom" else small,
                    dict(steps, linking=link),
                )
    for kind in ("pocket2d", "adaptive2d", "adaptive3d", "contour2d"):
        picks = {"adaptive3d": "", "contour2d": "bottom"}.get(kind, "pocket")
        add(
            "%s, Keep Tool Down" % kind,
            kind,
            picks,
            small,
            dict(steps, linking={"keep_down": True}),
        )
    add("pocket2d, a face mill's size", "pocket2d", "pocket", _long("flat", 15))
    add("pocket2d, wider than the pocket", "pocket2d", "pocket", _long("flat", 20))
    add("adaptive2d of the groove", "adaptive2d", "groove", small)
    add("adaptive2d, wider than the groove", "adaptive2d", "groove", _long("flat", 8))
    add("pocket2d of the groove, wider", "pocket2d", "groove", _long("flat", 8))
    add("slot along the groove's edge", "slot", "groove edge", small)
    add("trace of the pocket's floor edges", "trace", "pocket floor edges", small)
    add("face with a face mill", "face", "", _tool("face", 40, shoulder_length=20, body_length=45))
    add("face, one way", "face", "", _long("flat", 16), {"passes": {"both_ways": False}})
    add("face at 30 degrees", "face", "", _long("flat", 16), {"passes": {"pass_angle": 30}})
    add(
        "face down to the plate",
        "face",
        "",
        _long("flat", 16),
        {"heights": {"bottom": {"from": "model_top", "offset": -4}}},
    )
    add("face in steps, tall", "face", "", _tool("face", 40), steps, "tall")
    for shape in ("rectangular", "triangular"):
        tabs = {"on": True, "shape": shape, "positioning": "count", "count": 3}
        add(
            "contour2d, %s tabs" % shape,
            "contour2d",
            "bottom",
            flat,
            dict(steps, geometry={"tabs": tabs}),
        )
    for side in ("climb", "conventional"):
        for comp in ("control", "wear"):
            add(
                "contour2d, %s, %s" % (side, comp),
                "contour2d",
                "bottom",
                flat,
                {"passes": {"direction": side, "compensation": comp, "multiple_depths": True}},
            )
    add(
        "contour2d, finishing passes",
        "contour2d",
        "bottom",
        flat,
        {"passes": {"finishing_passes": 2, "multiple_depths": True}},
    )
    # drilling
    for cycle in ("drilling", "counterboring", "chip_breaking", "deep_drilling", "reaming"):
        for hole, d in (("through", 8), ("blind", 6)):
            add(
                "drill %s, %s" % (hole, cycle),
                "drill",
                hole,
                _long("drill", d),
                {"passes": {"cycle": cycle}},
            )
        add(
            "drill through and out, %s" % cycle,
            "drill",
            "through",
            _long("drill", 8),
            {"passes": {"cycle": cycle, "tip_through": True, "break_through": 1}},
            "tight",
        )
    add("drill both holes", "drill", "both", _long("drill", 6))
    add("drill both holes, tall", "drill", "both", _long("drill", 6), {}, "tall")
    add(
        "drill blind, tip through",
        "drill",
        "blind",
        _long("drill", 6),
        {"passes": {"tip_through": True}},
    )
    add("drill too wide", "drill", "blind", _long("drill", 7))
    add(
        "tap not drilled",
        "drill",
        "blind",
        _long("tap", 7, pitch=1.0),
        {"passes": {"cycle": "tapping"}},
    )
    add("tap with a drilling cycle", "drill", "blind", _long("tap", 7, pitch=1.0))
    add(
        "drill with a tapping cycle",
        "drill",
        "blind",
        _long("drill", 6),
        {"passes": {"cycle": "tapping"}},
    )
    add("bore of the blind hole", "bore", "blind", small)
    add("bore, wide pitch", "bore", "through", small, {"passes": {"pitch": 8}})
    add(
        "circular, big stepover",
        "circular",
        "through",
        _long("flat", 3),
        {"passes": {"stepover": 3}},
    )
    add(
        "chamfer2d, 2 mm wide",
        "chamfer2d",
        "pocket rim",
        _tool("chamfer", 6),
        {"passes": {"chamfer_width": 2.0}},
    )
    add("chamfer2d of the plate's outline", "chamfer2d", "plate rim", _tool("chamfer", 6))
    add(
        "spot drill",
        "drill",
        "through",
        _tool("spot", 10),
        {"heights": {"bottom": {"from": "hole_top", "offset": -2}}},
    )
    add("no spindle speed", "pocket2d", "pocket", flat, {"feeds": {"spindle_speed": 0}})
    add("no feed", "pocket2d", "pocket", flat, {"feeds": {"cutting_feed": 0}})
    add(
        "no plunge feed",
        "pocket2d",
        "pocket",
        flat,
        {"feeds": {"plunge_feed": 0}, "linking": {"ramp": "plunge"}},
    )
    add(
        "a holder close to the tip",
        "pocket2d",
        "pocket",
        _tool("flat", 6, body_length=20, holder={"diameter": 30}),
        {},
        "loose",
    )
    return out


# (no standard thread needs an 8 or a 6 mm hole: custom, 1 mm pitch, 1.0 between the diameters)
_OWN = {"thread": "custom", "thread_pitch": 1.0, "pitch_diameter_offset": 1.0}
M9 = {"passes": dict(_OWN)}
M7 = {"passes": dict(_OWN)}


def core_merge(a, b):
    from fission180 import manufacture_core as core

    return core.merge(a, b)


def _thread(d):
    """A thread mill with a slim neck; `groove`: what its teeth take out of the wall, for the
    checker (half of the difference of the diameters and the rounding under it)."""
    sizes = {"neck_diameter": d - 2.0, "shoulder_length": 25, "body_length": 35}
    from fission180 import manufacture_core as core

    if "thread" not in core.OPERATIONS:
        return {"type": "thread", "diameter": d}
    made = _tool("thread", d, shaft_diameter=d, overall_length=60, **sizes)
    return dict(made, groove=0.7)


def _short(tool):
    out = dict(tool, flute_length=4.0, shoulder_length=4.0)
    out["shaft_diameter"] = float(tool["diameter"]) + 2.0
    return out


# -- running them ------------------------------------------------------------------------------
def picks_of(body, name):
    s = body.Shape

    def face(test):
        return [(body, "Face%d" % i) for i, f in enumerate(s.Faces, 1) if test(f, f.BoundBox)]

    def edge(test):
        return [(body, "Edge%d" % i) for i, e in enumerate(s.Edges, 1) if test(e, e.BoundBox)]

    def flat_at(b, z):
        return abs(b.ZMin - z) < 1e-6 and b.ZLength < 1e-6

    def hole(f, b, x, y):
        return (
            f.Surface.TypeId == "Part::GeomCylinder"
            and abs(b.Center.x - x) < 1e-3
            and abs(b.Center.y - y) < 1e-3
        )

    in_pocket = lambda b: 7.9 < b.XMin and b.XMax < 28.1 and b.YMax < 24.1  # noqa: E731
    return {
        "": lambda: [],
        "pocket": lambda: face(lambda f, b: flat_at(b, 7)),
        "groove": lambda: face(lambda f, b: flat_at(b, 8)),
        "bottom": lambda: face(lambda f, b: flat_at(b, 0)),
        "pocket rim": lambda: edge(lambda e, b: flat_at(b, 12) and in_pocket(b)),
        "pocket floor edges": lambda: edge(lambda e, b: flat_at(b, 7) and in_pocket(b)),
        "plate rim": lambda: edge(lambda e, b: flat_at(b, 12) and b.XMax < 0.01),
        "groove edge": lambda: edge(
            lambda e, b: flat_at(b, 8) and abs(b.XMin - 34) < 1e-6 and b.XLength < 1e-6
        ),
        "groove mid": lambda: edge(lambda e, b: flat_at(b, 8) and b.YLength < 1e-6),
        "through": lambda: face(lambda f, b: hole(f, b, 50, 10)),
        "blind": lambda: face(lambda f, b: hole(f, b, 50, 28)),
        "both": lambda: face(lambda f, b: hole(f, b, 50, 10) or hole(f, b, 50, 28)),
    }[name]()


def new_doc(name="CamSafety"):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    base = doc.addObject("Part::Feature", "Base")
    base.Shape = part_shape()
    body.BaseFeature = base
    doc.recompute()
    return doc, body


def block_of(setup, stock, cell=0.5):
    """The cubes of a setup: its stock worked out here from the numbers it was given (the part
    is 60 x 40 x 16), in the setup's coordinates (its placement is the machine's zero)."""
    import numpy as np

    from fission180 import manufacture as cam

    m = cam.frame(setup).placement
    base, turn = m.Base, m.Rotation
    ax = [turn.multVec(V(*c)) for c in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]

    def design(x, y, z):
        return [base[i] + ax[0][i] * x + ax[1][i] * y + ax[2][i] * z for i in range(3)]

    up = ax[2].z > 0
    low, high = (stock["bottom"], stock["top"]) if up else (stock["top"], stock["bottom"])
    side = stock["side"]
    lo, hi = (-side, -side, -low), (60 + side, 40 + side, 16 + high)
    back = m.inverse()
    a, b = back.multVec(V(*lo)), back.multVec(V(*hi))
    box = [min(a[i], b[i]) for i in range(3)] + [max(a[i], b[i]) for i in range(3)]
    made = lib.Block(
        box, lambda x, y, z: part_formula(*[np.asarray(c) for c in design(x, y, z)]), cell=cell
    )
    # (each cube's place in the design, and the way back: for the setup after this one)
    axes = [made.low[i] + (np.arange(made.n[i]) + 0.5) * made.cell for i in range(3)]
    made.where = design(*np.meshgrid(*axes, indexing="ij"))

    def back_to(x, y, z):
        d = [np.asarray(c) - base[i] for i, c in enumerate((x, y, z))]
        return [sum(ax[k][i] * d[i] for i in range(3)) for k in range(3)]

    made.back = back_to
    return made


def programs():
    """[(name, [setup options, [(kind, picks, tool, options)]] ...)]: whole programs. A setup's
    stock is worked out from the part and what the setups before it cut (cubes kept)."""
    mill6, mill4 = _long("flat", 6, number=1), _long("flat", 4, number=2)
    face, drill8 = _long("flat", 16, number=3), _long("drill", 8, number=4)
    drill6, ball = _long("drill", 6, number=5), _long("ball", 6, number=6)
    steps = {"passes": {"multiple_depths": True, "stepdown": 3}}
    up = {"stock": dict(STOCKS["loose"])}
    top = [
        ("face", "", face, steps),
        ("adaptive2d", "pocket", mill6, steps),
        ("pocket2d", "pocket", mill6, steps),
        ("pocket2d", "groove", mill4, steps),
        ("drill", "through", drill8, {"passes": {"cycle": "deep_drilling"}}),
        ("drill", "blind", drill6, {}),
        ("contour2d", "bottom", mill6, steps),
    ]
    low = {
        "heights": {
            "clearance": {"from": "retract", "offset": 1},
            "retract": {"from": "feed", "offset": 1},
            "feed": {"from": "top", "offset": 1},
            "top": {"from": "model_top", "offset": -4},
        }
    }
    slim = dict(up, wcs={"flip_z": True})
    out = [
        ("everything from the top", [(up, top)]),
        ("everything, last to first", [(up, list(reversed(top)))]),
        ("low heights after facing the plate", [(up, [
            ("face", "", face, {"heights": {"bottom": {"from": "model_top", "offset": -4}}}),
            ("pocket2d", "pocket", mill6, dict(steps, **low)),
        ])]),
        ("low heights, the boss still there", [(up, [
            ("pocket2d", "pocket", mill6, dict(steps, **low)),
            ("drill", "both", drill6, low),
        ])]),
        ("a low pocket, then across the boss", [(up, [
            ("adaptive3d", "", mill6, steps),
            ("pocket2d", "groove", mill4, dict(steps, **low)),
            ("trace", "groove edge", mill4, low),
        ])]),
        ("a drill, then a mill in its hole", [(up, [
            ("drill", "through", drill6, {}),
            ("bore", "through", mill6, {}),
        ])]),
        ("turned over: the hole and the outline", [(slim, [
            ("face", "", face, {}),
            ("drill", "through", drill8, {}),
        ])]),
        ("two setups in one program", [
            (up, top[:5]),
            (dict(slim, stock={"mode": "preceding"}), [("face", "", dict(face, number=8), dict(steps, coolant="flood"))]),
        ]),
        ("the same setup twice, its own offset", [
            (up, top[:1]),
            (dict(up, post={"wcs_offset": 2}), top[2:4]),
        ]),
        ("a hole drilled, then its thread", [(up, [
            ("face", "", face, {}),
            ("drill", "through", dict(drill8), {"passes": {"tip_through": True}}),
            ("thread", "through", dict(_thread(6), number=7), M9),
        ])]),
        ("a hole drilled, a thread mill with a short neck", [(up, [
            ("drill", "through", drill8, {"passes": {"tip_through": True}}),
            ("thread", "through", dict(_thread(6), number=7, shoulder_length=5.0, body_length=7.0,
                                       shaft_diameter=12.0), M9),
        ])]),
        ("two tools of one number", [(up, [
            ("pocket2d", "pocket", mill6, steps),
            ("pocket2d", "groove", dict(mill4, number=1), steps),
        ])]),
        ("a finish pass with a ball after clearing", [(up, [
            ("adaptive3d", "", mill6, steps),
            ("parallel", "", ball, {}),
        ])]),
        ("a finish pass with a ball, nothing cleared", [(up, [("parallel", "", ball, {})])]),
        ("a mist and a flood tool", [(up, [
            ("face", "", face, {"coolant": "flood"}),
            ("pocket2d", "pocket", mill6, dict(steps, coolant="mist")),
        ])]),
    ]  # fmt: skip
    return out


def _before_posting(groups):
    try:
        from fission180 import manufacture_check
    except ImportError:  # (the code before 2026-12-22, to compare with: nothing was said)
        return [], []
    return manufacture_check.before_posting(groups)


def told_of(cam, setup, ops, posted):
    """Every warning a person gets before running the program."""
    out = []
    for op in ops:
        out += (cam.result(op) or {}).get("warnings") or []
    out += (cam.frame(setup).warnings or []) if hasattr(cam.frame(setup), "warnings") else []
    wrong, said = _before_posting([(setup, ops)])
    return out + wrong + said + list(posted["check"]["problems"])


# what must be said for each kind of fault (the words of the module's own warnings)
TOLD = {
    "part": "into the part",
    "rapid": "at rapid speed",
    "dogleg": "at rapid speed",
    "shank": "flutes",
    "table": "below the stock",
    "deep": "in one pass|flutes",
    "chips": "one go",
    "plunge": "straight down",
    "tapsolid": "not drilled",
    "dry": "no coolant codes",
}
ALARM = (
    "into the part",
    "into the stock",
    "(is|are) .* long",
    "not drilled",
    "in one pass",
    "one go",
)


def judge(name, block, program, tools, told, margin=1.0):
    """(verdict, faults) of a program that was written."""
    offset = {int(t["number"]): 0.0 for t in tools} if "wear" in name else None
    faults = lib.check(program, tools, block, offset=offset, margin=margin)
    # (each fault needs a warning of its own: another one's is not enough)
    untold = [f for f in faults if not any(re.search(TOLD.get(f.kind, "$^"), t) for t in told)]
    if untold:
        return "SILENT", untold
    if faults:
        return "warned", faults
    alarms = [t for t in told if any(re.search(p, t) for p in ALARM) and "experimental" not in t]
    return ("alarm" if alarms else "safe"), faults


def play_programs(cam, doc, body, folder, only=""):
    """Every whole program: posted (one setup) or as an NC Program (several)."""
    count = 0
    for name, setups in programs():
        if only not in name:
            continue
        count += 1
        row = {"case": name}
        made, program, groups, tools, told = [], "", [], [], []
        try:
            for options, ops in setups:
                stock = dict(options.get("stock") or {})
                if "mode" not in stock:
                    stock.update(mode="relative", offset_mode="sides_top_bottom")
                setup = cam.create_setup(doc, dict(options, stock=stock))
                made.append(setup)
                mine = [
                    cam.add_operation(setup, k, picks_of(body, p), dict(o, tool=t))
                    for k, p, t, o in ops
                ]
                tools += [t for _k, _p, t, _o in ops]
                groups.append((setup, mine))
                errors = cam.generate(mine)
                if errors:
                    raise cam.CamError(" ".join(errors.values()))
            for setup, ops in groups:
                for op in ops:
                    told += (cam.result(op) or {}).get("warnings") or []
            wrong, said = _before_posting(groups)
            told += wrong + said
            post = os.environ.get("FISSION180_CAM_POST", "linuxcnc")
            posted = cam.post_groups(groups, post, os.environ.get("FISSION180_CAM_UNITS", "mm"))
            told += posted["check"]["problems"] + posted["check"]["notes"]
            program = posted["gcode"]
            wanted = {
                int(t["number"]): o["coolant"]
                for _opts, ops in setups
                for _k, _p, t, o in ops
                if o.get("coolant")
            }
            offsets = [
                "G%d" % (53 + int(cam.setup_options(st)["post"]["wcs_offset"])) for st, _o in groups
            ]
            blocks = [block_of(st, dict(STOCKS["loose"])) for st, _ops in groups]
            row["verdict"], faults = judge_program(program, blocks, tools, told, offsets, wanted)
            row.update(said=told, faults=[list(f) for f in faults])
        except cam.CamError as exc:
            row.update(verdict="refused", said=[str(exc)])
        except Exception as exc:
            import traceback

            traceback.print_exc()
            row.update(verdict="ERROR", said=["%s: %s" % (type(exc).__name__, exc)])
        if os.environ.get("FISSION180_CAM_KEEP") and program:
            safe = "".join(c if c.isalnum() else "_" for c in name)
            with open(os.path.join(os.environ["FISSION180_CAM_KEEP"], safe + ".ngc"), "w") as f:
                f.write(program)
        print("\ncam safety %s %s" % (row["verdict"], json.dumps(row)), flush=True)
        for setup in reversed(made):
            for o in list(cam.operations(setup)):
                cam.delete_operation(o)
            cam.delete_setup(setup)
    return count


def judge_program(program, blocks, tools, told, offsets, wanted=None):
    """A program of one or more setups. `offsets`: each setup's work offset ("G54"). The tool
    is over the next setup's cubes after an M0, or from the first move after its own offset;
    what one setup cut away is gone in the next."""
    run = lib.Run(blocks[0], _once(tools))
    run.wanted = dict(wanted or {})
    at = [0]

    def change(run, what):
        if at[0] + 1 >= len(blocks):
            return
        same = offsets[at[0] + 1] == offsets[at[0]]
        if what == ("M0" if same else offsets[at[0] + 1]):
            left = _seen_from(run.block, blocks[at[0] + 1])
            at[0] += 1
            run.block = blocks[at[0]]
            run.block.metal &= left

    run.next_block = change
    run.play(program)
    faults = list(run.faults.values())
    if at[0] + 1 != len(blocks):
        words = "only %d of %d setups" % (at[0] + 1, len(blocks))
        faults.append(lib.Fault("setups", 1, 0, words, 0))
    untold = [f for f in faults if not any(re.search(TOLD.get(f.kind, "$^"), t) for t in told)]
    if untold:
        return "SILENT", untold
    alarms = [t for t in told if any(re.search(p, t) for p in ALARM) and "experimental" not in t]
    return ("warned" if faults else "alarm" if alarms else "safe"), faults


def _once(tools):
    seen = {}
    for t in tools:
        seen.setdefault(int(t["number"]), t)
    return list(seen.values())


def _seen_from(block, other):
    """The metal of one setup's cubes over another's (both know the design's place of each
    cube)."""
    import numpy as np

    out = np.ones(other.metal.shape, dtype=bool)
    x, y, z = [c.ravel() for c in other.where]
    place = block.back(x, y, z)
    index = [np.floor((place[i] - block.low[i]) / block.cell).astype(int) for i in range(3)]
    ok = np.ones(x.shape, dtype=bool)
    for i in range(3):
        ok &= (index[i] >= 0) & (index[i] < block.n[i])
    flat = np.zeros(x.shape, dtype=bool)
    flat[ok] = block.metal[index[0][ok], index[1][ok], index[2][ok]]
    out[:] = flat.reshape(other.metal.shape)
    return out


def main():
    from fission180 import log
    from fission180 import manufacture as cam

    part = os.environ.get("FISSION180_CAM_PART", "1/1").split("/")
    only = os.environ.get("FISSION180_CAM_ONLY", "")
    folder = tempfile.mkdtemp()
    doc, body = new_doc()
    count = 0
    from fission180 import manufacture_core as core

    for index, (name, kind, picks, tool, options, stock) in enumerate(cases()):
        if kind not in core.OPERATIONS:  # (an older code, to compare with)
            continue
        if index % int(part[1]) != int(part[0]) - 1 or only not in name:
            continue
        count += 1
        given = STOCKS[stock]
        setup = cam.create_setup(
            doc, {"stock": dict(given, mode="relative", offset_mode="sides_top_bottom")}
        )
        row = {"case": name}
        program = ""
        try:
            op = cam.add_operation(setup, kind, picks_of(body, picks), dict(options, tool=tool))
            errors = cam.generate([op])
            if errors:
                row.update(verdict="refused", said=list(errors.values()))
            else:
                posted = cam.post_process(
                    setup,
                    os.environ.get("FISSION180_CAM_POST", "linuxcnc"),
                    os.environ.get("FISSION180_CAM_UNITS", "mm"),
                    path=os.path.join(folder, "p.ngc"),
                )
                program = posted["gcode"]
                told = told_of(cam, setup, [op], posted)
                verdict, faults = judge(name, block_of(setup, given), program, [tool], told)
                if verdict == "alarm":  # (looked at closer: a fault thinner than a cube)
                    fine = block_of(setup, given, 0.3)
                    verdict, faults = judge(name, fine, program, [tool], told, 0.7)
                row.update(verdict=verdict, said=told, faults=[list(f) for f in faults])
        except cam.CamError as exc:
            row.update(verdict="refused", said=[str(exc)])
        except Exception as exc:
            import traceback

            traceback.print_exc()
            row.update(verdict="ERROR", said=["%s: %s" % (type(exc).__name__, exc)])
        if os.environ.get("FISSION180_CAM_KEEP") and program:
            safe = "".join(c if c.isalnum() else "_" for c in name)
            with open(os.path.join(os.environ["FISSION180_CAM_KEEP"], safe + ".ngc"), "w") as f:
                f.write(program)
        print("\ncam safety %s %s" % (row["verdict"], json.dumps(row)), flush=True)
        for o in list(cam.operations(setup)):
            cam.delete_operation(o)
        cam.delete_setup(setup)
    if part[0] == "1" and not os.environ.get("FISSION180_CAM_NO_PROGRAMS"):
        count += play_programs(cam, doc, body, folder, only)
    log("cam safety hunt: %d cases" % count)
    print("\ncam safety done %d" % count, flush=True)
