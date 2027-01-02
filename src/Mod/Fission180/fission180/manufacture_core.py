# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's MANUFACTURE workspace (milling), the rules: no FreeCAD, no Qt (unit tested in
Fission180Tests/unit/test_manufacture_core.py). Spec with sources:
docs/fission180/parity/manufacture.md.

What is here: the Setup's options (work coordinate system, stock), the operations with
Fusion's names and their options (Tool / Geometry / Heights / Passes / Linking), the heights
("from" a reference plus an offset), tools with their cutting data and FreeCAD's tool-bit file
format, the small sample tool library, the mapping of every operation and option onto
FreeCAD's CAM engine (engine_plan: which Path.Op module, which properties, which dress-ups),
reading toolpaths (G-code) into moves with their lengths and machining time, the G-code
checker, the setup sheet (HTML) and the browser's tree.

The document side is manufacture.py; FreeCAD's CAM itself runs in manufacture_engine.py.
"""

import hashlib
import html
import json
import math
import re

from . import design_units_core
from . import manufacture_thread as thread_mill
from .i18n import known_text, right_to_left, shown, tfmt, tjoin, tr, trn

SAFETY_NOTE = tr(
    "Check every program before it runs on a machine: simulate it, read the G-code, and make "
    "the first run above the part with a hand on the stop button. Fission 180 cannot know "
    "your machine, clamps or tool lengths."
)
MM_PER_IN = 25.4
EPS = 1e-6


class CamError(Exception):
    """Something the person can fix; the text is shown in the dialog."""


def fmt(value, digits=3):
    """A number as people write it: 12, 2.5, 0.125 (no trailing zeros)."""
    try:
        text = ("%." + str(int(digits)) + "f") % float(value)
    except (TypeError, ValueError):
        return str(value)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def digest(data):
    """A short fingerprint of JSON-able data (toolpaths out of date when it changes)."""
    text = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def and_list(names):
    """Names in a sentence: "A and B", "A and B and C"."""
    names = list(names)
    text = names[0] if names else ""
    for name in names[1:]:
        text = tr("{names} and {last}", names=text, last=name)
    return text


def merge(base, given):
    """`base` with `given` laid over it, dictionaries merged key by key (a copy)."""
    out = {}
    for key, value in (base or {}).items():
        out[key] = merge(value, None) if isinstance(value, dict) else _copy(value)
    for key, value in (given or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge(out[key], value)
        else:
            out[key] = merge(value, None) if isinstance(value, dict) else _copy(value)
    return out


def _copy(value):
    if isinstance(value, (list, tuple)):
        return [_copy(v) for v in value]
    return value


# -- what a new setup or operation starts with in a design in inches ---------------------------
# Round numbers of inches, as every dialog there (design_units_core.start_length): the heights
# started at 0.394 in and the feeds at 23.62 in/min.
FEED_KEYS = ("cutting_feed", "leadin_feed", "plunge_feed", "ramp_feed")
START_STOCK = ("side", "top", "bottom", "round_up", "x_offset", "y_offset", "z_offset", "width")
START_STOCK += ("depth", "height", "diameter", "inner_diameter")
START_LENGTHS = {
    "geometry": ("rest_diameter", "rest_corner", "rest_ignore", "boundary_offset"),
    "tabs": ("width", "height", "distance"),
    "passes": ("finishing_stepover", "radial_stock", "axial_stock", "pass_extension")
    + ("chamfer_width", "chamfer_tip_offset", "break_through", "thread_pitch"),
}


def is_inch(unit):
    return unit in design_units_core.INCH_UNITS


def _inches(value):
    return round(value * MM_PER_IN, 6)


def _start(values, keys, unit):
    return {
        k: design_units_core.start_length(values[k], unit)
        for k in keys
        if isinstance(values.get(k), (int, float))
    }


def tidy(mm, unit="in"):
    """A length worked out from another (0.95 x a diameter): thousandths of an inch in a design
    or for a tool in inches, unless it is a 1/64 already."""
    if not is_inch(unit):
        return round(mm, 3)
    size = float(mm) / MM_PER_IN
    part = round(size * 64.0) / 64.0
    return _inches(part if part and abs(size - part) < 1e-4 else max(0.001, round(size, 3)))


def inch_cutting(cutting):
    """Cutting data with whole inches a minute and tidy() steps."""
    out = dict(cutting)
    for key in FEED_KEYS:
        out[key] = _inches(max(1.0, round(float(out[key]) / MM_PER_IN)))
    for key in ("stepdown", "stepover"):
        out[key] = tidy(out[key])
    return out


def op_defaults(kind, unit="mm"):
    """What an operation starts with in a design in `unit`."""
    out = merge(OP_DEFAULTS, KIND_DEFAULTS.get(kind))
    if not is_inch(unit):
        return out
    out["geometry"].update(_start(out["geometry"], START_LENGTHS["geometry"], unit))
    out["geometry"]["tabs"].update(_start(out["geometry"]["tabs"], START_LENGTHS["tabs"], unit))
    for height in out["heights"].values():
        height.update(_start(height, ("offset",), unit))
    passes = out["passes"]
    passes.update(_start(passes, START_LENGTHS["passes"], unit))
    # (a tolerance is finer than the smallest round start: 0.0004 in for 0.01 mm, 0.004 for 0.1)
    passes["tolerance"] = _inches(round(passes["tolerance"] / 25.0, 4))
    if "pitch_diameter_offset" in passes:  # (it belongs to the pitch)
        ratio = KIND_DEFAULTS[kind]["passes"]
        ratio = ratio["pitch_diameter_offset"] / ratio["thread_pitch"]
        passes["pitch_diameter_offset"] = tidy(passes["thread_pitch"] * ratio)
    return out


# -- the Setup -------------------------------------------------------------------------------
ORIENTATIONS = (
    ("model", tr("Model orientation")),
    ("z_x", tr("Select Z axis/plane & X axis")),
    ("z_y", tr("Select Z axis/plane & Y axis")),
    ("x_y", tr("Select X & Y axes")),
)
ORIGINS = (
    ("model_origin", tr("Model origin")),
    ("stock_point", tr("Stock box point")),
    ("model_point", tr("Model box point")),
    ("selected", tr("Selected point")),
)
STOCK_MODES = (
    ("relative", tr("Relative size box"), True, ""),
    ("fixed", tr("Fixed size box"), True, ""),
    ("solid", tr("From solid"), True, ""),
    ("rel_cylinder", tr("Relative size cylinder"), True, ""),
    ("fix_cylinder", tr("Fixed size cylinder"), True, ""),
    ("fix_tube", tr("Fixed size tube"), True, ""),
    ("preceding", tr("From preceding setup"), True, ""),
)
OFFSET_MODES = (
    ("none", tr("No additional stock")),
    ("sides_top_bottom", tr("Add stock to sides and top-bottom")),
    ("all_sides", tr("Add stock to all sides")),
)
POSITIONS = (
    ("min", tr("Offset from the - side")),
    ("center", tr("Center")),
    ("max", tr("Offset from the + side")),
)
OPERATION_TYPES = (
    ("milling", tr("Milling"), True, ""),
    (
        "turning",
        tr("Turning or mill/turn"),
        False,
        tr("Turning is not in Fission 180: FreeCAD has no lathe engine."),
    ),
    ("cutting", tr("Cutting"), False, tr("Laser, plasma and waterjet cutting are not built yet.")),
    (
        "additive",
        tr("Additive"),
        False,
        tr("3D printing goes through File > 3D Print (your slicer)."),
    ),
)

SETUP_DEFAULTS = {
    "operation_type": "milling",
    "wcs": {
        "orientation": "model",
        "flip_z": False,
        "flip_x": False,
        "origin": "stock_point",
        "box_point": [0, 0, 1],  # -1 / 0 / 1 along X, Y, Z of the box: top centre
    },
    "stock": {
        "mode": "relative",
        "offset_mode": "sides_top_bottom",
        "side": 1.0,
        "top": 1.0,
        "bottom": 0.0,
        "all": {"xn": 1.0, "xp": 1.0, "yn": 1.0, "yp": 1.0, "zn": 0.0, "zp": 1.0},
        "round_up": 0.0,
        "width": 100.0,  # fixed size box: along X, Y, Z of the WCS
        "depth": 100.0,
        "height": 10.0,
        "x_position": "center",
        "x_offset": 0.0,
        "y_position": "center",
        "y_offset": 0.0,
        "z_position": "max",  # the model sits `z_offset` under the stock's top
        "z_offset": 1.0,
        "diameter": 100.0,  # fixed size cylinder / tube: across
        "inner_diameter": 50.0,  # fixed size tube: its bore
        "axis": "z",  # round stock: along the setup's Z, X or Y
    },
    "post": {"program": "1001", "comment": "", "wcs_offset": 1},
    # what the machine can do (0: no limit): fills the speeds of a picked tool, warns beyond it
    "machine": {"kind": "", "min_spindle": 0.0, "max_spindle": 0.0, "max_feed": 0.0},
}
# Setup > Machine: (key, title, slowest and fastest spindle rpm, fastest feed mm/min). Sizes
# common to hobby machines of each kind, no maker's data; the three numbers can be typed over.
MACHINES = (
    ("", tr("Not set"), 0.0, 0.0, 0.0),
    ("engraver", tr("Small engraver"), 1000.0, 10000.0, 1000.0),
    ("router", tr("Hobby router"), 10000.0, 30000.0, 4000.0),
    ("spindle_router", tr("Router with a spindle"), 6000.0, 24000.0, 8000.0),
    ("mill", tr("Small milling machine"), 100.0, 3000.0, 800.0),
    ("vmc", tr("Machining center"), 100.0, 10000.0, 10000.0),
)
MACHINE_KEYS = ("min_spindle", "max_spindle", "max_feed")


_STOCK_SIZE = {
    "width": tr("The stock's width must be more than 0."),
    "depth": tr("The stock's depth must be more than 0."),
    "height": tr("The stock's height must be more than 0."),
    "diameter": tr("The stock's diameter must be more than 0."),
}


def setup_options(given=None, unit="mm"):
    """A Setup's options, complete and checked. `unit`: a new one's in a design in that unit."""
    start = merge(SETUP_DEFAULTS, None)
    if is_inch(unit):
        stock = start["stock"]
        stock.update(_start(stock, START_STOCK, unit))
        stock["all"] = _start(stock["all"], tuple(stock["all"]), unit)
    opts = merge(start, given)
    wcs, stock = opts["wcs"], opts["stock"]
    if wcs["orientation"] not in [k for k, _t in ORIENTATIONS]:
        raise CamError(
            tr(
                "Unknown orientation {name}.",
                name="%r" % (wcs["orientation"],),
            )
        )
    if wcs["origin"] not in [k for k, _t in ORIGINS]:
        raise CamError(
            tr(
                "Unknown origin {name}.",
                name="%r" % (wcs["origin"],),
            )
        )
    point = [
        int(max(-1, min(1, round(float(v))))) for v in (list(wcs["box_point"]) + [0, 0, 1])[:3]
    ]
    wcs["box_point"] = point
    modes = {k: built for k, _t, built, _why in STOCK_MODES}
    if stock["mode"] not in modes:
        raise CamError(
            tr(
                "Unknown stock mode {name}.",
                name="%r" % (stock["mode"],),
            )
        )
    if not modes[stock["mode"]]:
        why = [w for k, _t, _b, w in STOCK_MODES if k == stock["mode"]][0]
        raise CamError(tr("That stock mode is not in Fission 180. {reason}", reason=why))
    for key in ("side", "top", "bottom", "round_up", "x_offset", "y_offset", "z_offset"):
        stock[key] = _number(stock[key], key)
    for key in ("width", "depth", "height", "diameter"):
        stock[key] = _number(stock[key], key)
        if stock["mode"] == "fixed" and key != "diameter" and stock[key] <= 0:
            raise CamError(_STOCK_SIZE[key])
        if (
            stock["mode"] in ("fix_cylinder", "fix_tube")
            and key in ("height", "diameter")
            and stock[key] <= 0
        ):
            raise CamError(_STOCK_SIZE[key])
    stock["inner_diameter"] = _number(stock["inner_diameter"], "inner_diameter")
    if stock["mode"] == "fix_tube" and not 0 < stock["inner_diameter"] < stock["diameter"]:
        raise CamError(tr("A tube's inner diameter is more than 0 and less than its diameter."))
    if stock.get("axis") not in ("x", "y", "z"):
        raise CamError(tr("Round stock lies along X, Y or Z."))
    for key in list(stock["all"]):
        stock["all"][key] = _number(stock["all"][key], key)
    if opts["operation_type"] != "milling":
        why = [w for k, _t, _b, w in OPERATION_TYPES if k == opts["operation_type"]]
        raise CamError(why[0] if why else tr("Only milling setups are in Fission 180."))
    opts["post"]["program"] = str(opts["post"].get("program") or "1001").strip() or "1001"
    opts["post"]["comment"] = str(opts["post"].get("comment") or "")
    try:
        opts["post"]["wcs_offset"] = max(1, min(6, int(opts["post"].get("wcs_offset") or 1)))
    except (TypeError, ValueError):
        opts["post"]["wcs_offset"] = 1
    machine = opts["machine"]
    known = {row[0]: row[2:] for row in MACHINES}
    if machine["kind"] not in known:
        raise CamError(
            tr(
                "Unknown machine {name}.",
                name="%r" % (machine["kind"],),
            )
        )
    asked = (given or {}).get("machine") or {}
    for key, usual in zip(MACHINE_KEYS, known[machine["kind"]]):
        value = usual if key not in asked else asked[key]
        machine[key] = max(0.0, _number(value, key))
    if 0 < machine["max_spindle"] < machine["min_spindle"]:
        raise CamError(tr("The machine's fastest spindle speed is less than its slowest."))
    return opts


def fit_machine(cutting, machine):
    """Cutting data a machine can run: the spindle speed inside its range, every feedrate with
    it (each tooth keeps its bite), and a feedrate over the machine's fastest brought down
    together with the spindle, so that the tool goes on cutting instead of rubbing."""
    out = dict(cutting)
    low, high, fastest = (float((machine or {}).get(k) or 0.0) for k in MACHINE_KEYS)
    speed = float(out["spindle_speed"])
    feeds_of = ("cutting_feed", "leadin_feed", "plunge_feed", "ramp_feed")
    if speed <= 0 or not (low or high or fastest):
        return out

    def turn(rpm):
        """The spindle at `rpm`, inside the machine's range."""
        rpm = max(rpm, low)
        return min(rpm, high) if high else rpm

    rpm = turn(speed)
    top = max(float(out[k]) for k in feeds_of)
    if fastest and top * rpm / speed > fastest:
        rpm = turn(speed * fastest / top)
    for key in feeds_of:
        feed = float(out[key]) * rpm / speed
        out[key] = min(feed, fastest) if fastest else feed
        if rpm != speed:
            out[key] = float(max(10.0, math.floor(out[key] / 10.0 + EPS) * 10.0))
    out["spindle_speed"] = round(rpm / 10.0) * 10.0
    return out


def machine_problems(f, machine):
    """What of an operation's speeds the setup's machine cannot do (sentences)."""
    machine = machine or {}
    low, high, fastest = (float(machine.get(k) or 0.0) for k in MACHINE_KEYS)
    out = []
    if high and f["spindle_speed"] > high + EPS:
        out.append(
            tr(
                "The spindle speed ({speed} rpm) is more than the setup's machine reaches ({most} rpm).",
                speed=fmt(f["spindle_speed"], 0),
                most=fmt(high, 0),
            )
        )
    if low and f["spindle_speed"] < low - EPS:
        out.append(
            tr(
                "The spindle speed ({speed} rpm) is less than the setup's machine can run ({least} rpm).",
                speed=fmt(f["spindle_speed"], 0),
                least=fmt(low, 0),
            )
        )
    top = max(float(f[k]) for k in ("cutting_feed", "leadin_feed", "plunge_feed", "ramp_feed"))
    if fastest and top > fastest + EPS:
        out.append(
            tr(
                "A feedrate ({feed} mm/min) is more than the setup's machine reaches ({most} mm/min).",
                feed=fmt(top, 0),
                most=fmt(fastest, 0),
            )
        )
    return out


def _number(value, what="value"):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise CamError(
            tr("{field} needs a number.", field=str(what).replace("_", " ").capitalize())
        )
    if math.isnan(number) or math.isinf(number):
        raise CamError(
            tr("{field} needs a number.", field=str(what).replace("_", " ").capitalize())
        )
    return number


def box(values):
    """(xmin, ymin, zmin, xmax, ymax, zmax) as floats."""
    b = [float(v) for v in values]
    if len(b) != 6:
        raise CamError(tr("A box needs six numbers."))
    return b


def box_size(b):
    return [b[3] - b[0], b[4] - b[1], b[5] - b[2]]


def box_point(b, index):
    """The point of box `b` at `index` (-1 / 0 / 1 along each axis): its corners, the middles
    of its edges and faces, its centre (Fusion's 27 white dots)."""
    out = []
    for axis in range(3):
        lo, hi = b[axis], b[axis + 3]
        i = int(index[axis])
        out.append(lo if i < 0 else hi if i > 0 else (lo + hi) / 2.0)
    return out


CYLINDER_MODES = ("rel_cylinder", "fix_cylinder", "fix_tube")
AXES = {"x": 0, "y": 1, "z": 2}


def round_stock(model_box, stock, reach=None):
    """A round stock (Relative / Fixed size cylinder, Fixed size tube) along the setup's
    `stock["axis"]` (Z, X or Y), through the middle of the model's box: {"axis": 0 / 1 / 2,
    "centre": [x, y, z] (the middle, on the axis), "radius", "inner" (a tube's bore radius,
    else 0), "lo", "hi" (where it starts and ends along the axis)}. `reach`: how far the model
    reaches from that axis (default: half its box's diagonal across it). Relative: that plus
    the Side Offset, the Top Offset past the model's + end and the Bottom Offset past its -
    end; Fixed: the Diameter and the Height (its length), placed along the axis as a fixed
    box is (that axis's Model Position and Offset)."""
    m = box(model_box)
    a = AXES[stock.get("axis") or "z"]
    others = [i for i in range(3) if i != a]
    centre = [(m[i] + m[i + 3]) / 2.0 for i in range(3)]
    if reach is None:
        reach = math.hypot(*[m[i + 3] - m[i] for i in others]) / 2.0
    out = {"axis": a, "centre": centre, "inner": 0.0}
    if stock.get("mode") in ("fix_cylinder", "fix_tube"):
        out["radius"] = float(stock["diameter"]) / 2.0
        if stock.get("mode") == "fix_tube":
            out["inner"] = float(stock["inner_diameter"]) / 2.0
        length = float(stock["height"])
        name = "xyz"[a]
        position = stock.get(name + "_position", "max" if a == 2 else "center")
        offset = float(stock.get(name + "_offset", 0.0))
        if position == "min":
            lo = m[a] - offset
        elif position == "max":
            lo = m[a + 3] + offset - length
        else:
            lo = centre[a] - length / 2.0
        out["lo"], out["hi"] = lo, lo + length
        return out
    out["radius"] = float(reach) + float(stock.get("side", 0.0))
    out["lo"] = m[a] - float(stock.get("bottom", 0.0))
    out["hi"] = m[a + 3] + float(stock.get("top", 0.0))
    if out["radius"] <= EPS or out["hi"] - out["lo"] <= EPS:
        raise CamError(tr("The stock offsets leave no stock: make them less negative."))
    return out


def round_box(r):
    """The box round a round_stock()."""
    lo = [c - r["radius"] for c in r["centre"]]
    hi = [c + r["radius"] for c in r["centre"]]
    lo[r["axis"]], hi[r["axis"]] = r["lo"], r["hi"]
    return lo + hi


def stock_cylinder(model_box, stock, reach=None):
    """A round stock (Relative / Fixed size cylinder; its axis the setup's Z, through the
    middle of the model's box): (x, y of the axis, radius, z bottom, z top). `reach`: how
    far the model reaches from that axis (default: half its box's diagonal). Relative: that
    plus the Stock Side Offset, the Top and Bottom Offsets above and under the model;
    Fixed: the Diameter and Height, placed in Z as a fixed box is."""
    m = box(model_box)
    cx, cy = (m[0] + m[3]) / 2.0, (m[1] + m[4]) / 2.0
    if reach is None:
        reach = math.hypot(m[3] - m[0], m[4] - m[1]) / 2.0
    if stock.get("mode") == "fix_cylinder":
        r = float(stock["diameter"]) / 2.0
        height = float(stock["height"])
        position = stock.get("z_position", "max")
        offset = float(stock.get("z_offset", 0.0))
        if position == "min":
            z0 = m[2] - offset
        elif position == "max":
            z0 = m[5] + offset - height
        else:
            z0 = (m[2] + m[5]) / 2.0 - height / 2.0
        return cx, cy, r, z0, z0 + height
    r = float(reach) + float(stock.get("side", 0.0))
    z0 = m[2] - float(stock.get("bottom", 0.0))
    z1 = m[5] + float(stock.get("top", 0.0))
    if r <= EPS or z1 - z0 <= EPS:
        raise CamError(tr("The stock offsets leave no stock: make them less negative."))
    return cx, cy, r, z0, z1


def stock_box(model_box, stock):
    """The stock's box around `model_box` (both in the setup's orientation) for the Stock
    tab's options (relative size box, fixed size box, the box round a cylinder). "From
    solid" has its own box."""
    m = box(model_box)
    mode = stock.get("mode", "relative")
    if mode in CYLINDER_MODES:
        return round_box(round_stock(model_box, stock))
    if mode == "relative":
        offset_mode = stock.get("offset_mode", "sides_top_bottom")
        if offset_mode == "none":
            xn = xp = yn = yp = zn = zp = 0.0
        elif offset_mode == "all_sides":
            a = stock.get("all") or {}
            xn, xp, yn, yp, zn, zp = [
                float(a.get(k, 0.0)) for k in ("xn", "xp", "yn", "yp", "zn", "zp")
            ]
        else:
            xn = xp = yn = yp = float(stock.get("side", 0.0))
            zp, zn = float(stock.get("top", 0.0)), float(stock.get("bottom", 0.0))
        out = [m[0] - xn, m[1] - yn, m[2] - zn, m[3] + xp, m[4] + yp, m[5] + zp]
        step = float(stock.get("round_up") or 0.0)
        if step > EPS:  # the size rounded up, the extra shared between both sides
            for axis in range(3):
                size = out[axis + 3] - out[axis]
                # (a size a hair over a whole step is that step: the part's box can come 1e-7 mm
                # too big)
                want = math.ceil(size / step - 1e-6) * step
                grow = (want - size) / 2.0
                if axis == 2:  # (the extra height goes on top: the bottom stays on the table)
                    out[5] += want - size
                else:
                    out[axis] -= grow
                    out[axis + 3] += grow
        if out[3] - out[0] <= EPS or out[4] - out[1] <= EPS or out[5] - out[2] <= EPS:
            raise CamError(tr("The stock offsets leave no stock: make them less negative."))
        return out
    if mode == "fixed":
        size = [float(stock["width"]), float(stock["depth"]), float(stock["height"])]
        out = [0.0] * 6
        for axis, name in enumerate(("x", "y", "z")):
            position = stock.get(name + "_position", "center")
            offset = float(stock.get(name + "_offset", 0.0))
            lo, hi = m[axis], m[axis + 3]
            if position == "min":
                start = lo - offset
            elif position == "max":
                start = hi + offset - size[axis]
            else:
                start = (lo + hi) / 2.0 - size[axis] / 2.0
            out[axis], out[axis + 3] = start, start + size[axis]
        return out
    raise CamError(tr("That stock mode has no box of its own."))


def stock_warnings(model_box, sbox):
    """Sentences when the model sticks out of the stock."""
    m, s = box(model_box), box(sbox)
    out = []
    names = ("-X", "-Y", "-Z", "+X", "+Y", "+Z")
    for i in range(6):
        over = (s[i] - m[i]) if i < 3 else (m[i] - s[i])
        if over > 1e-4:
            if i == 2:
                text = tr(
                    "The model sticks out of the stock by {over} mm at the bottom.", over=fmt(over)
                )
            elif i == 5:
                text = tr(
                    "The model sticks out of the stock by {over} mm at the top.", over=fmt(over)
                )
            else:
                text = tr(
                    "The model sticks out of the stock by {over} mm at {side}.",
                    over=fmt(over),
                    side=names[i],
                )
            out.append(text)
    return out


# -- the work coordinate system --------------------------------------------------------------
def _norm(v):
    length = math.sqrt(sum(float(c) ** 2 for c in v))
    if length < 1e-12:
        return None
    return [float(c) / length for c in v]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def wcs_axes(orientation="model", z=None, x=None, y=None, flip_z=False, flip_x=False):
    """The setup's X, Y, Z axes (unit vectors in design coordinates), right-handed. `z`, `x`,
    `y`: the picked directions the orientation asks for (None = the design's own)."""
    if orientation == "model" or (z is None and x is None and y is None):
        za, xa = [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]
    elif orientation == "x_y":
        xa = _norm(x or [1.0, 0.0, 0.0])
        ya = _norm(y or [0.0, 1.0, 0.0])
        if xa is None or ya is None or abs(_dot(xa, ya)) > 0.999:
            raise CamError(
                tr("The X and Y picks point the same way: pick two different directions.")
            )
        za = _norm(_cross(xa, ya))
    else:
        za = _norm(z or [0.0, 0.0, 1.0])
        if za is None:
            raise CamError(tr("The Z pick has no direction."))
        if orientation == "z_y" and y is not None:
            ya = _norm(y)
            if ya is None or abs(_dot(ya, za)) > 0.999:
                raise CamError(tr("The Y pick is along Z: pick an edge across it."))
            xa = _norm(_cross(ya, za))
        elif x is not None:
            xa = _norm(x)
            if xa is None or abs(_dot(xa, za)) > 0.999:
                raise CamError(tr("The X pick is along Z: pick an edge across it."))
        else:  # no second pick: the design axis most across Z
            xa = [1.0, 0.0, 0.0] if abs(za[0]) < 0.9 else [0.0, 1.0, 0.0]
    if flip_z:
        za = [-c for c in za]
    # X at right angles to Z (a pick only gives the rough direction)
    d = _dot(xa, za)
    xa = _norm([xa[i] - d * za[i] for i in range(3)])
    if xa is None:
        raise CamError(tr("The X direction is along Z: pick another edge."))
    if flip_x:
        xa = [-c for c in xa]
    ya = _norm(_cross(za, xa))
    return xa, ya, za


# -- heights ---------------------------------------------------------------------------------
HEIGHT_KEYS = ("clearance", "retract", "feed", "top", "bottom")
HEIGHT_TITLES = {
    "clearance": tr("Clearance Height"),
    "retract": tr("Retract Height"),
    "feed": tr("Feed Height"),
    "top": tr("Top Height"),
    "bottom": tr("Bottom Height"),
}
FROM_TITLES = {
    "retract": tr("Retract height"),
    "feed": tr("Feed height"),
    "top": tr("Top height"),
    "bottom": tr("Bottom height"),
    "model_top": tr("Model top"),
    "model_bottom": tr("Model bottom"),
    "stock_top": tr("Stock top"),
    "stock_bottom": tr("Stock bottom"),
    "selection": tr("Selected contour(s)"),
    "hole_top": tr("Hole top"),
    "hole_bottom": tr("Hole bottom"),
    "origin": tr("Origin (absolute)"),
}
_BASE_FROM = ["model_top", "model_bottom", "stock_top", "stock_bottom", "selection", "origin"]
HEIGHT_FROM = {
    "clearance": ["retract", "feed", "top", "bottom"] + _BASE_FROM,
    "retract": ["feed", "top", "bottom"] + _BASE_FROM,
    "feed": ["top", "bottom"] + _BASE_FROM,
    "top": ["bottom"] + _BASE_FROM,
    "bottom": list(_BASE_FROM),
}
# the colour of each height's plane in the view (Fission 180's own palette)
HEIGHT_COLORS = {
    "clearance": (0.95, 0.55, 0.15),
    "retract": (0.25, 0.75, 0.35),
    "feed": (0.95, 0.85, 0.20),
    "top": (0.30, 0.65, 0.95),
    "bottom": (0.20, 0.30, 0.85),
}
HEIGHT_DEFAULTS = {
    "clearance": {"from": "retract", "offset": 10.0},
    "retract": {"from": "stock_top", "offset": 5.0},
    "feed": {"from": "top", "offset": 5.0},
    "top": {"from": "stock_top", "offset": 0.0},
    "bottom": {"from": "selection", "offset": 0.0},
}


def resolve_heights(heights, refs):
    """Each height as a Z in the setup's coordinates. `heights`: {key: {"from", "offset"}};
    `refs`: {"model_top", "model_bottom", "stock_top", "stock_bottom", "selection" (None when
    nothing with a height is picked), "hole_top", "hole_bottom"}. Raises CamError when they
    are not in order (clearance >= retract >= feed >= top > bottom)."""
    known = {"origin": 0.0}
    for key in (
        "model_top",
        "model_bottom",
        "stock_top",
        "stock_bottom",
        "hole_top",
        "hole_bottom",
    ):
        if refs.get(key) is not None:
            known[key] = float(refs[key])
    selection = refs.get("selection")
    known["selection"] = (
        float(selection) if selection is not None else known.get("model_bottom", 0.0)
    )
    known.setdefault("hole_top", known.get("model_top", 0.0))
    known.setdefault("hole_bottom", known["selection"])
    out = {}
    pending = list(HEIGHT_KEYS)
    for _round in range(len(HEIGHT_KEYS) + 1):
        for key in list(pending):
            spec = heights.get(key) or HEIGHT_DEFAULTS[key]
            source = spec.get("from")
            if source in HEIGHT_KEYS:
                if source == key:
                    raise CamError(
                        tr("{height} cannot be measured from itself.", height=HEIGHT_TITLES[key])
                    )
                if source not in out:
                    continue
                base = out[source]
            elif source in known:
                base = known[source]
            else:
                raise CamError(
                    tr(
                        "{height}: unknown reference {name}.",
                        height=HEIGHT_TITLES[key],
                        name="%r" % (source,),
                    )
                )
            out[key] = base + _number(spec.get("offset", 0.0), HEIGHT_TITLES[key])
            pending.remove(key)
    if pending:
        raise CamError(
            tr(
                "{heights} are measured from each other in a circle: measure one from the stock or the model.",
                heights=and_list([HEIGHT_TITLES[k] for k in pending]),
            )
        )
    order = ("clearance", "retract", "feed", "top")
    for upper, lower in zip(order, order[1:]):
        if out[upper] < out[lower] - EPS:
            raise CamError(
                tr(
                    "{upper} ({upper_z} mm) is below {lower} ({lower_z} mm): raise it.",
                    upper=HEIGHT_TITLES[upper],
                    upper_z=fmt(out[upper]),
                    lower=HEIGHT_TITLES[lower],
                    lower_z=fmt(out[lower]),
                )
            )
    if out["bottom"] > out["top"] + EPS:
        raise CamError(
            tr(
                "Bottom Height ({bottom} mm) is above Top Height ({top} mm): there is nothing to cut.",
                bottom=fmt(out["bottom"]),
                top=fmt(out["top"]),
            )
        )
    return out


# The operations whose tool goes down to the Feed Height at rapid speed (measured in Simulate:
# hunt check, _low_heights). The others feed from the Retract Height, or come from over the stock.
RAPID_TO_FEED = (
    "face",
    "pocket2d",
    "adaptive2d",
    "contour2d",
    "pocket3d",
    "adaptive3d",
    "trace",
    "engrave",
    "chamfer2d",
)


def heights_inside(kind, heights, stock_top):
    """The heights the tool goes to at rapid speed that are lower than the stock's top."""
    keys = ["clearance", "retract"] + (["feed"] if kind in RAPID_TO_FEED else [])
    return [k for k in keys if heights[k] < stock_top - EPS]


def heights_inside_text(inside, heights, stock_top):
    """What heights_inside found, for people ("" for nothing)."""
    if not inside:
        return ""
    names = [tfmt("{height} ({z} mm)", height=HEIGHT_TITLES[k], z=fmt(heights[k])) for k in inside]
    return trn(
        "The {heights} is inside the stock (its top is at {top} mm): the tool goes there at rapid "
        "speed and can break, unless an operation before took that material away. Raise it over "
        "the stock (Heights tab).",
        "The {heights} are inside the stock (its top is at {top} mm): the tool goes there at rapid "
        "speed and can break, unless an operation before took that material away. Raise them over "
        "the stock (Heights tab).",
        len(names),
        heights=(
            names[0]
            if len(names) == 1
            else tr("{names} and {last}", names=tjoin(", ", names[:-1]), last=names[-1])
        ),
        top=fmt(stock_top),
    )


# -- tools -----------------------------------------------------------------------------------
# type -> (title, FreeCAD tool-bit shape file, FreeCAD shape type)
TOOL_TYPES = {
    "flat": (tr("Flat end mill"), "endmill.fcstd", "Endmill"),
    "ball": (tr("Ball end mill"), "ballend.fcstd", "Ballend"),
    "bull": (tr("Bull nose end mill"), "bullnose.fcstd", "Bullnose"),
    "face": (tr("Face mill"), "endmill.fcstd", "Endmill"),
    "chamfer": (tr("Chamfer mill"), "chamfer.fcstd", "Chamfer"),
    "drill": (tr("Drill", about="the cutting tool"), "drill.fcstd", "Drill"),
    "spot": (tr("Spot drill"), "drill.fcstd", "Drill"),
    "tap": (tr("Tap", about="the cutting tool that makes threads"), "tap.fcstd", "Tap"),
    "thread": (tr("Thread mill"), "thread-mill.fcstd", "ThreadMill"),
}
MILLS = ("flat", "ball", "bull", "face")
TOOL_MATERIALS = (tr("Carbide"), "HSS")
COOLANTS = (
    ("disabled", tr("Disabled", about="coolant")),
    ("flood", tr("Flood", about="coolant")),
    ("mist", tr("Mist", about="coolant")),
)
MAX_SPINDLE = 24000.0
TOOL_DEFAULTS = {
    "id": "",
    "name": "",
    "type": "flat",
    "unit": "mm",  # how its sizes are shown; every length is kept in mm
    "number": 1,
    "diameter": 6.0,
    "shaft_diameter": 6.0,
    "flute_length": 18.0,
    "shoulder_length": 20.0,
    "body_length": 30.0,
    "overall_length": 50.0,
    "flutes": 2,
    "corner_radius": 0.0,
    "taper_angle": 45.0,  # chamfer mill: the angle of one side from the axis
    "tip_angle": 118.0,  # drill
    "tip_diameter": 0.0,
    "pitch": 0.0,  # tap: mm a turn (the thread's pitch)
    "thread": "",  # tap: the thread's name ("M6 x 1", "1/4-20 UNC")
    "neck_diameter": 0.0,  # thread mill: the neck above its teeth (0: not known)
    "tip_width": 0.0,  # thread mill: how wide its teeth's flat tip is
    "hand": "right",  # tap: right hand (G84, spindle M3) or left hand (G74, M4)
    "material": "Carbide",
    "holder": {"name": "", "diameter": 0.0, "length": 0.0},
    "vendor": "",
    "product_id": "",
    "comment": "",
    "cutting": {
        "spindle_speed": 12000.0,  # rpm
        "cutting_feed": 600.0,  # mm/min
        "leadin_feed": 600.0,
        "plunge_feed": 200.0,
        "ramp_feed": 300.0,
        "stepdown": 3.0,
        "stepover": 2.4,
        "coolant": "disabled",
    },
    "presets": [],  # presets of one's own: [{"name", "cutting": like the one above}]
}


def no_tool(unit="mm"):
    """The tool whose numbers a dialog shows until one is picked: 6 mm, or 1/4 in."""
    if not is_inch(unit):
        return tool()
    made = make_tool("flat", MM_PER_IN / 4.0, unit="in")
    feeds = inch_cutting(TOOL_DEFAULTS["cutting"])
    return tool(merge(made, {"cutting": {k: feeds[k] for k in FEED_KEYS + ("spindle_speed",)}}))


def tool(given=None):
    """A tool, complete (missing values from TOOL_DEFAULTS and the diameter)."""
    out = merge(TOOL_DEFAULTS, given)
    if out["type"] not in TOOL_TYPES:
        raise CamError(
            tr(
                "Unknown tool type {name}.",
                name="%r" % (out["type"],),
            )
        )
    for key in (
        "diameter",
        "shaft_diameter",
        "flute_length",
        "shoulder_length",
        "body_length",
        "overall_length",
        "corner_radius",
        "taper_angle",
        "tip_angle",
        "tip_diameter",
        "pitch",
        "neck_diameter",
        "tip_width",
    ):
        out[key] = _number(out[key], key)
    for key in list(out["cutting"]):
        if key != "coolant":
            out["cutting"][key] = _number(out["cutting"][key], key)
    try:
        out["number"] = int(out["number"])
        out["flutes"] = int(out["flutes"])
    except (TypeError, ValueError, OverflowError):
        raise CamError(tr("The tool number and the number of flutes are whole numbers."))
    out["unit"] = "in" if str(out.get("unit")) in ("in", "inch", "inches") else "mm"
    out["presets"] = _presets_of(out.get("presets"))
    if not out["name"]:
        out["name"] = tool_size_name(out)
    return out


def _presets_of(given):
    """A tool's own presets, complete, each name once (a broken entry is left out)."""
    out, names = [], set()
    for row in given if isinstance(given, (list, tuple)) else []:
        name = str((row or {}).get("name") or "").strip() if isinstance(row, dict) else ""
        if not name or name.lower() in names or not isinstance(row.get("cutting"), dict):
            continue
        cutting = merge(TOOL_DEFAULTS["cutting"], row["cutting"])
        for key in cutting:
            if key != "coolant":
                cutting[key] = _number(cutting[key], key)
        names.add(name.lower())
        out.append({"name": name, "cutting": cutting})
    return out


def tool_problems(t):
    """What is wrong with a tool definition (sentences), [] when it can cut."""
    out = []
    if t["diameter"] <= 0:
        out.append(tr("The diameter must be more than 0."))
    if t["flute_length"] <= 0:
        out.append(tr("The flute length must be more than 0."))
    if t["overall_length"] < t["flute_length"] - EPS:
        out.append(tr("The overall length is shorter than the flute length."))
    if t["flutes"] < 1:
        out.append(tr("A tool has at least one flute."))
    if t["number"] < 0 or t["number"] > 9999:
        out.append(tr("The tool number is between 0 and 9999."))
    if t["type"] == "bull" and not (0 < t["corner_radius"] < t["diameter"] / 2.0):
        out.append(tr("The corner radius must be between 0 and half the diameter."))
    if t["type"] in ("drill", "spot") and not (30.0 <= t["tip_angle"] <= 180.0):
        out.append(tr("The tip angle is between 30 and 180 degrees."))
    if t["type"] == "chamfer" and not (5.0 <= t["taper_angle"] <= 85.0):
        out.append(tr("The taper angle is between 5 and 85 degrees."))
    if t["type"] == "chamfer" and t["tip_diameter"] >= t["diameter"]:
        out.append(tr("The tip diameter must be smaller than the diameter."))
    if t["type"] == "tap" and t.get("hand", "right") not in ("right", "left"):
        out.append(tr("A tap is right hand or left hand."))
    if t["type"] == "tap" and not (0.0 < t["pitch"] <= t["diameter"] / 2.0):
        out.append(
            tr("A tap needs its pitch (mm a turn), more than 0 and at most half its diameter.")
        )
    if t["type"] == "thread":
        if not 0.0 <= t["neck_diameter"] < t["diameter"]:
            out.append(tr("The neck of a thread mill must be thinner than its diameter."))
        if t["pitch"] < 0.0 or t["tip_width"] < 0.0:
            out.append(tr("The pitch and the tip width cannot be less than 0."))
    c = t["cutting"]
    if c["spindle_speed"] <= 0:
        out.append(tr("The spindle speed must be more than 0."))
    if c["cutting_feed"] <= 0 or c["plunge_feed"] <= 0:
        out.append(tr("The cutting and plunge feedrates must be more than 0."))
    return out


def length_text(mm, unit="mm"):
    if unit == "in":
        return "%s in" % fmt(float(mm) / MM_PER_IN, 4)
    return "%s mm" % fmt(mm, 3)


def tool_size_name(t):
    title = TOOL_TYPES[t["type"]][0].lower()
    return tfmt("{size} {kind}", size=length_text(t["diameter"], t.get("unit", "mm")), kind=title)


def tool_name(t):
    """A tool's name for a person: one that Fission 180 gave it (kept in English) in the window's
    language, one that a person gave as it is."""
    usual = tool_size_name(t)
    name = t.get("name") or usual
    if t["type"] == "tap" and t.get("thread") and name == "%s tap" % t["thread"]:  # no-tr
        return tr("{thread} tap", thread=t["thread"])
    return usual if name == usual else name


def tool_title(t):
    """How a tool is shown in lists: "#3 - 6 mm flat end mill"."""
    return tfmt("#{number} - {name}", number=int(t.get("number", 0)), name=tool_name(t))


# what makes two tools different cutters in the machine (their cutting data may differ)
TOOL_SHAPE = (
    "type",
    "diameter",
    "shaft_diameter",
    "flute_length",
    "shoulder_length",
    "body_length",
    "overall_length",
    "flutes",
    "corner_radius",
    "taper_angle",
    "tip_angle",
    "tip_diameter",
    "pitch",
    "hand",
    "neck_diameter",
    "tip_width",
)


# what TOOL_SHAPE's sizes are called inside a sentence
SHAPE_WORDS = {
    "type": tr("type"),
    "diameter": tr("diameter"),
    "shaft_diameter": tr("shaft diameter"),
    "flute_length": tr("flute length"),
    "shoulder_length": tr("shoulder length"),
    "body_length": tr("body length"),
    "overall_length": tr("overall length"),
    "flutes": tr("flutes"),
    "corner_radius": tr("corner radius"),
    "taper_angle": tr("taper angle"),
    "tip_angle": tr("tip angle"),
    "tip_diameter": tr("tip diameter"),
    "pitch": tr("pitch"),
    "hand": tr("hand", about="right or left hand thread"),
    "neck_diameter": tr("neck diameter"),
    "tip_width": tr("tip width"),
}


def same_cutter(a, b):
    """Are two tools the same cutter (every size that shapes it: TOOL_SHAPE)?"""
    a, b = tool(a), tool(b)
    return all(
        (
            round(float(a[k]), 4) == round(float(b[k]), 4)
            if isinstance(a[k], (int, float)) and isinstance(b[k], (int, float))
            else a[k] == b[k]
        )
        for k in TOOL_SHAPE
    )


def tool_number_clashes(uses):
    """Tool numbers given to different cutters in one program: `uses` are (tool, operation
    label) pairs. The machine loads one cutter for a number, so the other's toolpath would be
    cut with the wrong tool (Fusion's posts stop on it too). Returns one sentence a clash."""
    seen = {}
    for given, label in uses:
        t = tool(given)
        shape = tuple(
            round(float(t[k]), 4) if isinstance(t[k], (int, float)) else t[k] for k in TOOL_SHAPE
        )
        seen.setdefault(int(t["number"]), {}).setdefault(shape, (t, []))[1].append(label)
    out = []
    for number in sorted(seen):
        cutters = list(seen[number].values())
        if len(cutters) < 2:
            continue
        names = [tool_name(t) for t, _labels in cutters]
        if len(set(names)) < len(names):
            # two cutters of one name ("the 6 mm flat end mill and the 6 mm flat end mill"):
            # say what tells them apart
            differ = [
                k
                for k in TOOL_SHAPE
                if k != "type" and len({str(t.get(k)) for t, _l in cutters}) > 1
            ]
            if differ:
                key = differ[0]
                names = [
                    tfmt(
                        "{tool}, {measure} {size}",
                        tool=n,
                        measure=SHAPE_WORDS[key],
                        size=_shape_value(t, key),
                    )
                    for n, (t, _l) in zip(names, cutters)
                ]
        out.append(
            tr(
                "T{number} is {tools}: give each its own number (Tool Library > Edit > Post Processor).",
                number=number,
                tools=and_list(
                    tr("the {tool} ({operations})", tool=name, operations=", ".join(labels))
                    for name, (_t, labels) in zip(names, cutters)
                ),
            )
        )
    return out


def _shape_value(t, key):
    value = t.get(key)
    if key == "hand":
        return (
            tr("left", about="right or left hand thread")
            if value == "left"
            else tr("right", about="right or left hand thread")
        )
    if key in ("flutes",) or not isinstance(value, (int, float)):
        return str(value)
    if key.endswith("angle"):
        return "%s°" % fmt(value)
    return length_text(value, t.get("unit", "mm"))


def cutting_data(tool_type, diameter, flutes=2, material="Carbide", pitch=0.0):
    """Starting speeds and feeds for aluminium and hard woods from the usual formulas:
    spindle speed = 1000 x surface speed / (pi x diameter), feed = speed x flutes x feed per
    tooth. Surface speeds and chip loads are middle-of-the-road handbook values (carbide end
    mills 200 m/min and about 0.8 % of the diameter per tooth, HSS a third of that speed;
    drills 60 m/min and 2 % of the diameter per turn); the spindle is capped at 24 000 rpm.
    Always check a tool maker's own table."""
    d = max(float(diameter), 0.1)
    if tool_type == "tap":
        # HSS taps in aluminium about 12 m/min, at most 1000 rpm; the feed is the pitch a
        # turn (make_tool and tap_feed: speed x pitch)
        rpm = min(1000.0, 1000.0 * 12.0 / (math.pi * d))
        feed = plunge = 0.0
        teeth = max(1, int(flutes))
    elif tool_type in ("drill", "spot"):
        surface = 60.0 if material == "HSS" else 90.0
        rpm = min(MAX_SPINDLE, 1000.0 * surface / (math.pi * d))
        feed = rpm * 0.02 * d
        if tool_type == "spot":
            feed *= 0.5
        plunge = feed
        teeth = 2
    else:
        surface = 200.0 if material == "Carbide" else 70.0

        def rpm_of(speed):
            return min(MAX_SPINDLE, 1000.0 * speed / (math.pi * d))

        rpm = rpm_of(surface)
        teeth = max(1, int(flutes))
        per_tooth = min(0.12, 0.008 * d)
        if tool_type == "face":
            per_tooth = 0.08
        if tool_type == "thread":  # (thin teeth: half an end mill's speed)
            rpm = rpm_of(surface / 2.0)
        if tool_type in ("chamfer", "thread"):
            per_tooth = min(0.05, 0.004 * d)
        feed = rpm * teeth * per_tooth
        plunge = feed / 3.0
    rpm = round(rpm / 10.0) * 10.0
    if tool_type == "tap":
        # (a tap goes one pitch a turn: Tapping writes the spindle speed x the pitch)
        tap = round(rpm * float(pitch), 3) if pitch and float(pitch) > 0 else 10.0
        return {
            "spindle_speed": rpm,
            "cutting_feed": tap,
            "leadin_feed": tap,
            "plunge_feed": tap,
            "ramp_feed": tap,
            "stepdown": round(d, 3),
            "stepover": round(d * 0.4, 3),
            "coolant": "flood",
        }
    feed = max(10.0, round(feed / 10.0) * 10.0)
    plunge = max(10.0, round(plunge / 10.0) * 10.0)
    return {
        "spindle_speed": rpm,
        "cutting_feed": feed,
        "leadin_feed": feed,
        "plunge_feed": plunge,
        "ramp_feed": max(10.0, round(feed / 20.0) * 10.0),
        "stepdown": round(d * (0.25 if tool_type == "face" else 0.5), 3),
        "stepover": round(d * (0.6 if tool_type == "face" else 0.4), 3),
        "coolant": "disabled",
    }


# Presets: a tool's cutting data for what is being cut (Fusion's Tool tab > Preset, which a tool
# library fills). Fission 180 works them out for any tool, on the careful side for a light
# machine. Key: (title, surface speed m/min of a carbide mill, most rpm, chip a tooth as a part
# of the diameter, stepdown and stepover as parts of the diameter, drills: m/min in HSS and the
# feed a turn as a part of the diameter). Chip loads: the low end of published router charts
# (1/8 and 1/4 in cutters); metals: half to three quarters of handbook values for a rigid mill.
STOCK_MATERIALS = {
    "foam": (tr("Foam and wax"), 600.0, 18000.0, 0.018, 1.0, 0.5, 60.0, 0.03),
    "softwood": (tr("Softwood"), 500.0, 18000.0, 0.012, 0.5, 0.45, 60.0, 0.025),
    "hardwood": (tr("Hardwood"), 450.0, 18000.0, 0.009, 0.35, 0.4, 50.0, 0.02),
    "sheet": (tr("Plywood and MDF"), 450.0, 18000.0, 0.012, 0.5, 0.45, 60.0, 0.025),
    "plastic": (tr("Acrylic and plastics"), 300.0, 16000.0, 0.012, 0.35, 0.4, 30.0, 0.015),
    "aluminum": (tr("Aluminum"), 200.0, 24000.0, 0.006, 0.25, 0.35, 60.0, 0.018),
    "brass": (tr("Brass"), 150.0, 24000.0, 0.006, 0.2, 0.35, 45.0, 0.018),
    "steel": (tr("Mild steel"), 80.0, 24000.0, 0.005, 0.15, 0.3, 20.0, 0.012),
}
CUSTOM_PRESET = ""  # the tool's own cutting data, as its library has it
OWN_PRESET = "own:"  # a preset of one's own, by its name


def preset_choices(t):
    """[(title, key)] of a tool's Preset list: its own cutting data, the presets made for it,
    then the materials."""
    made = [(row["name"], OWN_PRESET + row["name"]) for row in (t or {}).get("presets") or []]
    return (
        [(tr("The tool's own"), CUSTOM_PRESET)]
        + made
        + [(row[0], key) for key, row in STOCK_MATERIALS.items()]
    )


def own_preset(t, key):
    """The tool's own preset of that key, or None."""
    name = str(key or "")[len(OWN_PRESET) :].lower() if str(key).startswith(OWN_PRESET) else None
    return next((r for r in t.get("presets") or [] if r["name"].lower() == name), None)


def add_preset(t, name, cutting):
    """Tool `t` with `cutting` kept as its preset `name` (one of that name is replaced)."""
    name = str(name or "").strip()
    if not name:
        raise CamError(tr("Give the preset a name, for example the material you cut."))
    if name.lower() in [row[0].lower() for row in STOCK_MATERIALS.values()] + [
        "the tool's own"  # no-tr
    ]:
        raise CamError(
            tr("{name} is one of Fission 180's own presets: choose another name.", name=name)
        )
    data = merge(TOOL_DEFAULTS["cutting"], cutting)
    if data["spindle_speed"] <= 0 or data["cutting_feed"] <= 0 or data["plunge_feed"] <= 0:
        raise CamError(tr("The spindle speed and the feedrates must be more than 0."))
    rows = list(t.get("presets") or [])
    at = [i for i, row in enumerate(rows) if row["name"].lower() == name.lower()]
    if at:
        rows[at[0]] = {"name": name, "cutting": data}
    else:
        rows.append({"name": name, "cutting": data})
    return tool(merge(t, {"presets": rows}))


def rename_preset(t, key, name):
    """Tool `t` with one of its own presets called something else."""
    row = own_preset(t, key)
    if row is None:
        raise CamError(tr("Pick a preset of your own first."))
    name = str(name or "").strip()
    if name.lower() != row["name"].lower() and own_preset(t, OWN_PRESET + name):
        raise CamError(tr("This tool has a preset called {name} already.", name=name))
    made = add_preset(tool(merge(t, {"presets": []})), name, row["cutting"])  # (checks the name)
    rows = [made["presets"][0] if r is row else r for r in t["presets"]]
    return tool(merge(t, {"presets": rows}))


def delete_preset(t, key):
    row = own_preset(t, key)
    if row is None:
        raise CamError(tr("Pick a preset of your own first."))
    return tool(merge(t, {"presets": [r for r in t["presets"] if r is not row]}))


def preset_data(t, key):
    """The cutting data of tool `t` for a preset of its own or one of STOCK_MATERIALS (a tap keeps
    its own: its feed is its pitch)."""
    made = own_preset(t, key)
    if made is not None:
        return dict(made["cutting"])
    out = _stock_data(t, key)
    return inch_cutting(out) if t.get("unit") == "in" and t["type"] != "tap" else out


def _stock_data(t, key):
    if key not in STOCK_MATERIALS:
        raise CamError(
            tr(
                "This tool has no preset {name}.",
                name="%r" % (str(key)[len(OWN_PRESET) :]),
            )
            if str(key).startswith(OWN_PRESET)
            else tr(
                "Unknown preset {name}.",
                name="%r" % (key,),
            )
        )
    out = dict(t["cutting"])
    if t["type"] == "tap":
        return out
    _title, surface, most, chip, down, over, drill_speed, drill_feed = STOCK_MATERIALS[key]
    d = max(float(t["diameter"]), 0.1)
    if t["type"] in ("drill", "spot"):
        speed = drill_speed * (1.5 if t["material"] == "Carbide" else 1.0)
        rpm = round(min(most, 1000.0 * speed / (math.pi * d)) / 10.0) * 10.0
        feed = rpm * drill_feed * d * (0.5 if t["type"] == "spot" else 1.0)
        plunge = feed
    else:
        if t["material"] != "Carbide":
            surface *= 0.35
        slow = 0.5 if t["type"] == "thread" else 1.0
        rpm = round(min(most, 1000.0 * surface * slow / (math.pi * d)) / 10.0) * 10.0
        part = 0.5 if t["type"] in ("chamfer", "thread") else 1.0
        # (a big cutter's teeth do not bite in proportion to it)
        feed = rpm * max(1, int(t["flutes"])) * min(0.15, chip * d) * part
        plunge = feed / 3.0
    feed = max(10.0, round(feed / 10.0) * 10.0)
    face = 0.5 if t["type"] == "face" else 1.0
    out.update(
        spindle_speed=rpm,
        cutting_feed=feed,
        leadin_feed=feed,
        plunge_feed=max(10.0, round(plunge / 10.0) * 10.0),
        ramp_feed=max(10.0, round(feed / 20.0) * 10.0),
        stepdown=round(d * down * face, 3),
        stepover=round(d * (0.6 if t["type"] == "face" else over), 3),
    )
    return out


def with_preset(t, key, machine=None):
    """Tool `t` with the cutting data of a preset (CUSTOM_PRESET: the tool's own), as far as the
    setup's machine reaches. The tool's own data is kept in it, for the way back."""
    out = merge(t, None)
    own = out.pop("own_cutting", None)
    if own:
        out["cutting"] = dict(own)
    kept = dict(out["cutting"])
    if key:
        out["cutting"] = preset_data(out, key)
    out["cutting"] = fit_machine(out["cutting"], machine) if t["type"] != "tap" else kept
    if out["cutting"] != kept:
        out["own_cutting"] = kept
    out["preset"] = key or CUSTOM_PRESET
    return out


def fit_tool(t, machine):
    """Tool `t` with its cutting data brought into the machine's reach (itself when it is)."""
    if t["type"] == "tap":
        return t
    fitted = fit_machine(t["cutting"], machine)
    if fitted == t["cutting"]:
        return t
    out = merge(t, None)
    out.setdefault("own_cutting", dict(t["cutting"]))
    out["cutting"] = fitted
    return out


def make_tool(tool_type, diameter, unit="mm", number=1, preset=None, **more):
    """A tool of sensible proportions for its diameter (mm), with cutting_data() or the data
    of a preset (STOCK_MATERIALS), the values given in `cutting` over them."""
    d = float(diameter)
    flutes = int(more.pop("flutes", 2 if tool_type != "face" else 4))
    material = more.pop("material", "HSS" if tool_type in ("drill", "spot") else "Carbide")
    base = {
        "type": tool_type,
        "unit": unit,
        "number": number,
        "diameter": d,
        "flutes": flutes,
        "material": material,
        "shaft_diameter": d if tool_type != "face" else min(d, 22.0),
        "flute_length": round(3.0 * d, 3),
        "shoulder_length": round(3.5 * d, 3),
        "body_length": round(4.5 * d, 3),
        "overall_length": round(max(38.0, 8.0 * d), 3),
        "cutting": cutting_data(tool_type, d, flutes, material),
    }
    if tool_type == "face":
        base.update(flute_length=8.0, shoulder_length=10.0, body_length=40.0, overall_length=50.0)
    if tool_type == "bull":
        base["corner_radius"] = round(min(1.0, d / 8.0), 3)
    if tool_type == "ball":
        base["corner_radius"] = d / 2.0
    if tool_type == "drill":
        base.update(
            tip_angle=118.0, flute_length=round(5.0 * d, 3), shoulder_length=round(5.5 * d, 3)
        )
        base.update(body_length=round(6.0 * d, 3), overall_length=round(max(40.0, 9.0 * d), 3))
    if tool_type == "spot":
        base.update(tip_angle=90.0, flute_length=round(1.0 * d, 3))
    if tool_type == "chamfer":
        base.update(taper_angle=45.0, tip_diameter=0.0, flute_length=round(d / 2.0, 3))
    if tool_type == "tap":
        base.update(
            material="HSS",
            flutes=3,
            tip_angle=90.0,
            flute_length=round(2.0 * d, 3),
            shoulder_length=round(2.5 * d, 3),
            body_length=round(3.5 * d, 3),
            overall_length=round(max(40.0, 7.0 * d), 3),
            shaft_diameter=round(0.8 * d, 3),  # (a tap's shank is narrower than its thread)
        )
    if tool_type == "thread":
        # one ring of teeth: any pitch. The neck is how deep it reaches into a hole
        base.update(
            flutes=3,
            flute_length=round(0.25 * d, 3),
            shoulder_length=round(3.0 * d, 3),
            neck_diameter=round(0.6 * d, 3),
            tip_width=round(0.01 * d, 3),
        )
        base["cutting"] = cutting_data(tool_type, d, 3, material)
    if unit == "in" and tool_type != "tap":  # (a tap's feed is its pitch a turn)
        base["cutting"] = inch_cutting(base["cutting"])
    given = more.pop("cutting", None)
    base.update(more)
    if preset:
        base["cutting"] = preset_data(tool(base), preset)
        base["preset"] = preset
    if given:
        base["cutting"] = merge(base["cutting"], given)
    made = tool(base)
    if tool_type == "tap" and made["pitch"] > 0:
        feed = round(made["cutting"]["spindle_speed"] * made["pitch"], 3)
        for key in ("cutting_feed", "leadin_feed", "plunge_feed", "ramp_feed"):
            made["cutting"][key] = feed
    return made


def tap_feed(spindle_speed, pitch):
    """A tap's feed (mm/min): one pitch a turn of the spindle."""
    return float(spindle_speed) * float(pitch)


# The sample tools' holders: ER collet chucks (DIN 6499 collets, the commonest on hobby and
# small industrial mills), the size by the tool's shank. The figures are assumed typical
# values, not one maker's: (largest shank mm, name, nut diameter mm (a standard round nut,
# not a slim one), collet length mm). A tool is gripped over 80 % of the collet's length,
# so its Length Below Holder is its overall length less that (never shorter than its
# shoulder + 2 mm); the holder is taken as 45 mm long above that.
ER_HOLDERS = (
    (7.0, "ER11", 19.0, 18.0),
    (10.0, "ER16", 28.0, 27.5),
    (13.0, "ER20", 34.0, 31.5),
    (16.0, "ER25", 42.0, 34.0),
    (20.0, "ER32", 50.0, 40.0),
    (26.0, "ER40", 63.0, 46.0),
)
HOLDER_LENGTH = 45.0


def er_holder(t):
    """The sample tool `t` in the ER collet chuck its shank needs: its holder and its Length
    Below Holder (the holder's face above the tip) filled in. Returns the tool."""
    if t["type"] == "face":
        return t  # (a face mill sits on a shell-mill arbor of its own size: not assumed)
    shank = float(t.get("shaft_diameter") or t["diameter"])
    found = [h for h in ER_HOLDERS if shank <= h[0] + EPS]
    if not found:
        return t
    _shank, name, nut, collet = found[0]
    kept = "%s collet chuck" % name  # no-tr (a name the design keeps)
    t["holder"] = {"name": kept, "diameter": nut, "length": HOLDER_LENGTH}
    grip = 0.8 * collet
    t["body_length"] = round(
        max(float(t["overall_length"]) - grip, float(t["shoulder_length"]) + 2.0), 3
    )
    t["overall_length"] = round(max(float(t["overall_length"]), t["body_length"]), 3)
    return t


SAMPLES = "Fission 180 samples"  # no-tr (kept with the tool)


def _sample(unit):
    scale = MM_PER_IN if unit == "in" else 1.0
    if unit == "in":
        sizes = {
            "flat": [1 / 16.0, 1 / 8.0, 3 / 16.0, 1 / 4.0, 3 / 8.0, 1 / 2.0, 3 / 4.0],
            "ball": [1 / 8.0, 1 / 4.0, 3 / 8.0, 1 / 2.0],
            "bull": [1 / 4.0, 1 / 2.0],
            "drill": [1 / 16.0, 1 / 8.0, 3 / 16.0, 1 / 4.0, 5 / 16.0, 3 / 8.0, 1 / 2.0],
            "spot": [1 / 4.0, 1 / 2.0],
            "chamfer": [1 / 4.0, 1 / 2.0],
            "face": [1.0, 2.0],
        }
        # (inch, threads an inch, name): UNC
        taps = [
            (0.138, 32, "#6-32 UNC"),
            (0.164, 32, "#8-32 UNC"),
            (0.190, 24, "#10-24 UNC"),
            (0.250, 20, "1/4-20 UNC"),
            (0.3125, 18, "5/16-18 UNC"),
            (0.375, 16, "3/8-16 UNC"),
            (0.500, 13, "1/2-13 UNC"),
        ]
        taps = [(dia, 1.0 / tpi, name) for dia, tpi, name in taps]
    else:
        sizes = {
            "flat": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 16.0, 20.0],
            "ball": [2.0, 3.0, 4.0, 6.0, 8.0, 10.0, 12.0],
            "bull": [6.0, 10.0, 12.0],
            "drill": [2.0, 2.5, 3.0, 3.3, 4.0, 4.2, 5.0, 6.0, 6.8, 8.0, 8.5, 10.0, 12.0],
            "spot": [6.0, 10.0],
            "chamfer": [6.0, 10.0, 12.0],
            "face": [25.0, 40.0, 50.0, 63.0],
        }
        # ISO metric coarse (ISO 261): (diameter, pitch, name)
        taps = [
            (3.0, 0.5, "M3"),
            (4.0, 0.7, "M4"),
            (5.0, 0.8, "M5"),
            (6.0, 1.0, "M6"),
            (8.0, 1.25, "M8"),
            (10.0, 1.5, "M10"),
            (12.0, 1.75, "M12"),
        ]
    # thread mills of one ring of teeth, narrower than the tap drills of M3 to M16 (1/4 to 5/8)
    threads = [0.156, 0.2, 0.25, 0.375, 0.5] if unit == "in" else [2.0, 3.0, 4.0, 6.0, 8.0, 12.0]
    out = []
    number = 1
    for tool_type in ("flat", "ball", "bull", "face", "chamfer", "spot", "drill"):
        for size in sizes[tool_type]:
            t = er_holder(make_tool(tool_type, size * scale, unit=unit, number=number))
            t["id"] = "sample-%s-%s-%s" % (unit, tool_type, fmt(size, 4).replace(".", "_"))
            t["vendor"] = SAMPLES
            out.append(t)
            number += 1
    for size, pitch, name in taps:
        t = er_holder(
            make_tool(
                "tap", size * scale, unit=unit, number=number, pitch=pitch * scale, thread=name
            )
        )
        t["name"] = "%s tap" % name  # no-tr (tool_name shows it)
        t["id"] = "sample-%s-tap-%s" % (
            unit,
            name.replace("/", "_").replace("#", "").replace(" ", "_"),
        )
        t["vendor"] = SAMPLES
        out.append(t)
        number += 1
    for size in threads:  # (last: the numbers of the others stay)
        t = er_holder(make_tool("thread", size * scale, unit=unit, number=number))
        t["id"] = "sample-%s-thread-%s" % (unit, fmt(size, 4).replace(".", "_"))
        t["vendor"] = SAMPLES
        out.append(t)
        number += 1
    return out


def sample_library(unit="mm"):
    """Fission 180's own small library of common tools (metric or inch), with starting cutting
    data from cutting_data(). No tool maker's data is copied."""
    return _sample("in" if unit == "in" else "mm")


def to_fctb(t):
    """A tool as FreeCAD's tool-bit file content (.fctb, JSON, version 2). Everything
    FreeCAD has no field for is kept under "attribute"/"fission180" (FreeCAD ignores it)."""
    t = tool(t)
    _title, shape, shape_type = TOOL_TYPES[t["type"]]

    def mm(value):
        return "%.4f mm" % float(value)

    params = {
        "Diameter": mm(t["diameter"]),
        "Length": mm(t["overall_length"]),
    }
    if t["type"] == "tap":
        params["TipAngle"] = "%.4f °" % t["tip_angle"]
        params["CuttingEdgeLength"] = mm(t["flute_length"])
        params["ShankDiameter"] = mm(t["shaft_diameter"])
        params["Flutes"] = int(t["flutes"])
        params["Pitch"] = mm(t["pitch"])
        # (right hand: G84 with the spindle forward; left hand: G74, the spindle reversed)
        params["SpindleDirection"] = "Reverse" if t.get("hand") == "left" else "Forward"
    elif t["type"] in ("drill", "spot"):
        params["TipAngle"] = "%.4f °" % t["tip_angle"]
    elif t["type"] == "thread":
        # (Crest 0: Fission 180 allows for the tip's width itself, manufacture_thread)
        params["Crest"] = mm(0.0)
        params["NeckDiameter"] = mm(t["neck_diameter"] or 0.6 * t["diameter"])
        params["NeckLength"] = mm(t["shoulder_length"])
        params["ShankDiameter"] = mm(t["shaft_diameter"])
        params["Flutes"] = int(t["flutes"])
    else:
        params["CuttingEdgeHeight"] = mm(t["flute_length"])
        params["ShankDiameter"] = mm(t["shaft_diameter"])
        params["Flutes"] = int(t["flutes"])
    if t["type"] == "bull":
        params["CornerRadius"] = mm(t["corner_radius"])
    if t["type"] == "chamfer":
        # taper_angle is one side's angle from the axis (Fusion's Taper angle: 45 for a 90
        # degree chamfer mill); FreeCAD's 2D Chamfer (Deburr) reads CuttingEdgeAngle as the
        # whole angle between the sides (tan(angle / 2)). Given the side's angle it drove a
        # 90 degree mill 0.7 mm too deep and too close: a chamfer three times as wide
        params["CuttingEdgeAngle"] = "%.4f °" % (2.0 * float(t["taper_angle"]))
        params["TipDiameter"] = mm(t["tip_diameter"])
    return {
        "version": 2,
        "id": t.get("id") or "",
        "name": t["name"],
        "shape": shape,
        "shape-type": shape_type,
        "parameter": params,
        "attribute": {"fission180": {k: v for k, v in t.items() if k != "id"}},
    }


def _mm_of(text, fallback):
    """A FreeCAD quantity string ("6.0000 mm", "0.25 in", "118 °") as a number (mm, degrees)."""
    if isinstance(text, (int, float)):
        return float(text)
    match = re.match(r"\s*(-?[\d.]+(?:[eE][-+]?\d+)?)\s*(\S*)", str(text or ""))
    if not match:
        return fallback
    value = float(match.group(1))
    unit = match.group(2).lower().strip('"')
    if unit in ("in", "inch", "inches", "''"):
        value *= MM_PER_IN
    elif unit == "cm":
        value *= 10.0
    elif unit == "m":
        value *= 1000.0
    return value


_FROM_SHAPE = {
    "endmill": "flat",
    "ballend": "ball",
    "bullnose": "bull",
    "chamfer": "chamfer",
    "vbit": "chamfer",
    "drill": "drill",
    "threadmill": "thread",
}


def from_fctb(data):
    """A tool from FreeCAD's tool-bit file content (Fission 180's own files carry the whole
    definition under "attribute"; a file FreeCAD wrote gives what its parameters say)."""
    if not isinstance(data, dict):
        raise CamError(tr("That is not a tool file."))
    attribute = data.get("attribute")
    own = (attribute.get("fission180") if isinstance(attribute, dict) else None) or None
    if own and isinstance(own, dict):
        t = tool(dict(own, id=data.get("id") or own.get("id") or ""))
        if data.get("name"):
            t["name"] = data["name"]
        return t
    shape_type = (
        str(data.get("shape-type") or data.get("shape") or "").lower().replace(".fcstd", "")
    )
    shape_type = shape_type.replace("-", "")
    tool_type = _FROM_SHAPE.get(shape_type)
    if tool_type is None:
        raise CamError(
            tr(
                "Fission 180 has no tool type for FreeCAD's {name}.",
                name="%r" % (data.get("shape-type"),),  # no-tr
            )
        )
    p = data.get("parameter") or {}
    if not isinstance(p, dict):
        raise CamError(tr("That tool file's parameters are not readable."))
    d = _mm_of(p.get("Diameter"), 6.0)
    given = {
        "id": data.get("id") or "",
        "name": data.get("name") or "",
        "diameter": d,
        "overall_length": _mm_of(p.get("Length"), 50.0),
        "flute_length": _mm_of(p.get("CuttingEdgeHeight"), 3.0 * d),
        "shaft_diameter": _mm_of(p.get("ShankDiameter"), d),
    }
    if "Flutes" in p:
        try:
            given["flutes"] = int(float(p["Flutes"]))
        except (TypeError, ValueError):
            pass
    if tool_type == "bull":
        given["corner_radius"] = _mm_of(p.get("CornerRadius"), d / 8.0)
    if tool_type == "drill":
        given["tip_angle"] = _mm_of(p.get("TipAngle"), 118.0)
    if tool_type == "chamfer":
        angle = _mm_of(p.get("CuttingEdgeAngle"), 90.0)
        # FreeCAD's V-bit gives the full angle between the edges, its chamfer the side's
        given["taper_angle"] = angle / 2.0 if shape_type == "vbit" else angle
        given["tip_diameter"] = _mm_of(p.get("TipDiameter"), 0.0)
    if tool_type == "thread":
        given["flute_length"] = round(0.25 * d, 3)
        given["tip_width"] = _mm_of(p.get("Crest"), 0.0)
        given["neck_diameter"] = _mm_of(p.get("NeckDiameter"), 0.6 * d)
        given["shoulder_length"] = _mm_of(p.get("NeckLength"), 3.0 * d)
    return make_tool(tool_type, d, **{k: v for k, v in given.items() if k != "diameter"})


# -- operations ------------------------------------------------------------------------------
GROUPS = (("2d", "2D"), ("3d", "3D"), ("drilling", tr("DRILLING")))
# kind -> what it is. "engine": FreeCAD's Path.Op module; "geometry": what can be picked;
# "needs": whether a pick is needed; "tools": tool types it cuts with; "bottom": where its
# Bottom Height is measured from by default; "curves": sketch curves and texts can be picked too.
OPERATIONS = {
    "face": {
        "title": tr("Face", about="machining operation"),
        "group": "2d",
        "engine": "MillFace",
        "geometry": ("faces",),
        "needs": False,
        "tools": ("face", "flat", "bull"),
        "bottom": "model_top",
        "what": tr("Stock Contours"),
    },
    "adaptive2d": {
        "curves": True,
        "title": tr("2D Adaptive Clearing"),
        "group": "2d",
        "engine": "Adaptive",
        "geometry": ("faces", "edges"),
        "needs": True,
        "tools": ("flat", "bull"),
        "bottom": "selection",
        "what": tr("Pocket Selection"),
    },
    "pocket2d": {
        "curves": True,
        "title": tr("2D Pocket"),
        "group": "2d",
        "engine": "PocketShape",
        "geometry": ("faces", "edges"),
        "needs": True,
        "tools": ("flat", "bull"),
        "bottom": "selection",
        "what": tr("Pocket Selection"),
    },
    "contour2d": {
        "curves": True,
        "title": tr("2D Contour"),
        "group": "2d",
        "engine": "Profile",
        "geometry": ("faces", "edges"),
        "needs": True,
        "tools": ("flat", "bull", "ball"),
        "bottom": "selection",
        "what": tr("Contour Selection"),
    },
    "slot": {
        "curves": True,
        "title": tr("Slot", about="machining operation"),
        "group": "2d",
        "engine": "Slot",
        "geometry": ("faces", "edges"),
        "needs": True,
        "tools": ("flat", "bull", "ball"),
        "bottom": "selection",
        "what": tr("Slot Selection"),
    },
    "trace": {
        "curves": True,
        "title": tr("Trace", about="machining operation"),
        "group": "2d",
        "engine": "Engrave",
        "geometry": ("edges",),
        "needs": True,
        "tools": ("flat", "ball", "bull", "chamfer"),
        "bottom": "selection",
        "what": tr("Curve Selection"),
    },
    "engrave": {
        "curves": True,
        "title": tr("Engrave"),
        "group": "2d",
        "engine": "Engrave",
        "geometry": ("edges", "faces"),
        "needs": True,
        "tools": ("chamfer", "ball", "flat"),
        "bottom": "selection",
        "what": tr("Contour Selection"),
    },
    "chamfer2d": {
        "curves": True,
        "title": tr("2D Chamfer"),
        "group": "2d",
        "engine": "Deburr",
        "geometry": ("edges", "faces"),
        "needs": True,
        "tools": ("chamfer",),
        "bottom": "selection",
        "what": tr("Contour Selection"),
    },
    "thread": {
        "title": tr("Thread", about="machining operation"),
        "group": "2d",
        "engine": "ThreadMilling",
        "geometry": ("holes",),  # (and round bosses: "bosses")
        "bosses": True,
        "needs": True,
        "tools": ("thread",),
        "bottom": "hole_bottom",
        "what": tr("Circular Face Selection"),
    },
    "bore": {
        "title": tr("Bore"),
        "group": "2d",
        "engine": "Helix",
        "geometry": ("holes",),
        "needs": True,
        "tools": ("flat", "bull"),
        "bottom": "hole_bottom",
        "what": tr("Circular Face Selection"),
    },
    "circular": {
        "title": tr("Circular", about="machining operation"),
        "group": "2d",
        "engine": "Helix",
        "geometry": ("holes",),
        "needs": True,
        "tools": ("flat", "bull"),
        "bottom": "hole_bottom",
        "what": tr("Circular Face Selection"),
    },
    "drill": {
        "title": tr("Drill"),
        "group": "drilling",
        "engine": "Drilling",
        "geometry": ("holes",),
        "needs": True,
        "tools": ("drill", "spot", "tap"),
        "bottom": "hole_bottom",
        "what": tr("Hole Faces"),
    },
    "adaptive3d": {
        "curves": True,  # (the Machining Boundary's)
        "title": tr("Adaptive Clearing"),
        "group": "3d",
        "engine": "Adaptive",
        "geometry": (),
        "needs": False,
        "tools": ("flat", "bull"),
        "bottom": "model_bottom",
        "what": tr("Machining Boundary"),
    },
    "pocket3d": {
        "title": tr("Pocket Clearing"),
        "group": "3d",
        "engine": "Pocket",
        "geometry": ("faces",),
        "needs": True,
        "tools": ("flat", "bull", "ball"),
        "bottom": "selection",
        "what": tr("Pocket Faces"),
    },
    "parallel": {
        "curves": True,  # (the Machining Boundary's)
        "title": tr("Parallel", about="machining operation"),
        "group": "3d",
        "engine": "Surface",
        "geometry": (),
        "needs": False,
        "tools": ("ball", "bull", "flat"),
        "bottom": "model_bottom",
        "what": tr("Machining Boundary"),
        "ocl": True,
    },
    "contour3d": {
        "curves": True,  # (the Machining Boundary's)
        "title": tr("Contour"),
        "group": "3d",
        "engine": "Waterline",
        "geometry": (),
        "needs": False,
        "tools": ("ball", "bull", "flat"),
        "bottom": "model_bottom",
        "what": tr("Machining Boundary"),
        "ocl": True,
    },
    "scallop": {
        "curves": True,  # (the Machining Boundary's)
        "title": tr("Scallop"),
        "group": "3d",
        "engine": "Surface",  # (Fission 180's own: manufacture_surface)
        "geometry": (),
        "needs": False,
        "tools": ("ball", "bull", "flat"),
        "bottom": "model_bottom",
        "what": tr("Machining Boundary"),
    },
    "pencil": {
        "curves": True,  # (the Machining Boundary's)
        "title": tr("Pencil"),
        "group": "3d",
        "engine": "Surface",  # (Fission 180's own: manufacture_surface)
        "geometry": (),
        "needs": False,
        "tools": ("ball", "bull", "flat"),
        "bottom": "model_bottom",
        "what": tr("Machining Boundary"),
    },
    "spiral": {
        "curves": True,  # (the Machining Boundary's)
        "title": tr("Spiral"),
        "group": "3d",
        "engine": "Surface",  # (Fission 180's own: manufacture_surface)
        "geometry": (),
        "needs": False,
        "tools": ("ball", "bull", "flat"),
        "bottom": "model_bottom",
        "what": tr("Machining Boundary"),
    },
    "radial": {
        "curves": True,  # (the Machining Boundary's)
        "title": tr("Radial"),
        "group": "3d",
        "engine": "Surface",  # (Fission 180's own: manufacture_surface)
        "geometry": (),
        "needs": False,
        "tools": ("ball", "bull", "flat"),
        "bottom": "model_bottom",
        "what": tr("Machining Boundary"),
    },
}
# the 3D strategies FreeCAD's CAM has not: Fission 180's own (manufacture_surface)
SURFACE_KINDS = ("scallop", "pencil", "spiral", "radial")
CENTER_KINDS = ("spiral", "radial")  # (with a Center Point)
# Fusion's entries Fission 180 lists greyed, with why (kind -> (title, group, reason))
NOT_BUILT = {
    "steep_shallow": (
        tr("Steep and Shallow"),
        "3d",
        tr("A Fusion extension; FreeCAD's engine has none."),
    ),
}
OCL_MISSING = tr(
    "This strategy needs the OpenCAMLib library, which this FreeCAD build does not include."
)
DRILL_CYCLES = (
    ("drilling", tr("Drilling - rapid out"), True),
    ("counterboring", tr("Counterboring - dwell and rapid out"), True),
    ("chip_breaking", tr("Chip breaking - partial retract"), True),
    ("deep_drilling", tr("Deep drilling - full retract"), True),
    ("tapping", tr("Tapping"), True),
    ("reaming", tr("Reaming - feed out"), True),
    ("boring", tr("Boring - dwell and feed out"), False),
)
# why the cycles that are not built are not (FreeCAD 1.1.4's drilling: G81, G82, G83, G73, G85)
DRILL_CYCLE_WHY = {
    "boring": tr("FreeCAD's drilling has no dwell before feeding out (G89)."),
}
CLIMB_ONLY = ("adaptive2d", "adaptive3d")  # (FreeCAD's Adaptive has no other way)
DIRECTIONS = (
    ("climb", tr("Left (climb milling)")),
    ("conventional", tr("Right (conventional milling)")),
)
RAMPS = (
    ("plunge", tr("Plunge")),
    ("helix", tr("Helix")),
    ("profile", tr("Profile", about="ramp type: down along the contour")),
    ("zigzag", tr("Zig-zag")),
)
TAB_SHAPES = (("rectangular", tr("Rectangular")), ("triangular", tr("Triangular")))
TAB_POSITIONING = (
    ("distance", tr("By distance")),
    ("count", tr("Number of tabs")),
    ("points", tr("At points")),
)
COMPENSATIONS = (
    ("computer", tr("In computer"), True),
    ("control", tr("In control"), True),
    ("wear", tr("Wear", about="cutter compensation type"), True),
    ("inverse_wear", tr("Inverse wear"), True),
    ("off", tr("Off"), True),
)
# the compensation types that write G41 / G42 for the machine (2D Contour only)
MACHINE_COMP = ("control", "wear", "inverse_wear")

# the 3D strategies that cut the whole part, and Fusion's Machining Boundary for them
BOUNDARY_KINDS = ("adaptive3d", "parallel", "contour3d") + SURFACE_KINDS
BOUNDARIES = (
    ("none", tr("None")),
    ("box", tr("Bounding Box")),
    ("silhouette", tr("Silhouette")),
    ("selection", tr("Selection")),
)
CONTAINMENTS = (
    ("inside", tr("Tool Inside")),
    ("center", tr("Tool Center On It")),
    ("outside", tr("Tool Outside")),
)
# Rest Machining: only what a tool before (or the operations before) left
REST_KINDS = ("pocket2d", "adaptive2d", "adaptive3d", "pocket3d", "parallel", "contour3d")
REST_KINDS += SURFACE_KINDS
REST_SOURCES = (("tool", tr("From Tool")), ("operations", tr("From Operations Before")))

# Scallop, Spiral, Radial: which end of the surface is cut first
ORDERS = (("outside_in", tr("Outside In")), ("inside_out", tr("Inside Out")))
# Scallop's passes lie closer than the ridge between two flat ones asks: where a pass turns a
# corner the way to the next one is longer (measured: 1.17 times at a right angle)
CUSP_CLOSER = 0.83

# Trace: where the tool runs, seen along the cut
SIDEWAYS = (("center", tr("Center")), ("left", tr("Left")), ("right", tr("Right")))

OP_DEFAULTS = {
    "tool": None,  # a tool() dictionary
    "feeds": {},  # values typed over the tool's cutting data (spindle_speed, cutting_feed...)
    "coolant": None,
    "geometry": {
        "flip_side": False,
        "same_diameter": False,
        "rest": False,  # Rest Machining: only what a bigger tool before it left
        "rest_diameter": 6.0,
        "rest_corner": 0.0,  # 3D: that tool's corner radius
        "rest_ignore": 0.5,  # 3D, from the operations before: thinner than this is no rest
        "rest_source": "tool",  # 3D: | "operations": what those before really left
        "boundary": "none",  # 3D: Machining Boundary (BOUNDARIES)
        "containment": "center",  # where the tool stays at it (CONTAINMENTS)
        "boundary_offset": 0.0,  # out from it; with the tool inside: in from it
        "center": [],  # Spiral, Radial: [x, y, z] in design coordinates; none: the part's middle
        "tabs": {
            "on": False,
            "shape": "rectangular",
            "width": 6.0,
            "height": 2.0,
            "positioning": "distance",
            "distance": 100.0,
            "count": 4,
            "points": [],  # "points": [x, y, z] in design coordinates, clicked on the contour
        },
    },
    "heights": HEIGHT_DEFAULTS,
    "passes": {
        "tolerance": 0.01,
        "direction": "climb",
        "compensation": "computer",
        "stepover": None,  # None: the tool's
        "optimal_load": None,  # adaptive: None = the tool's stepover
        "multiple_depths": False,
        "stepdown": None,  # None: the tool's
        "even_stepdowns": False,  # every step the same depth, none thin at the end
        "roughing_passes": False,  # 2D Contour: passes further off the contour, cut first
        "roughing_stepover": None,  # None: the tool's stepover
        "roughing_count": 1,
        "finishing_passes": 0,
        "finish_final": False,  # the finishing passes once, at the full depth
        "repeat_finish": False,  # the last pass once more
        "finishing_stepover": 0.5,
        "stock_to_leave": False,
        "radial_stock": 0.5,
        "axial_stock": 0.5,
        "pass_angle": 0.0,
        "pass_extension": 0.0,
        "both_ways": True,
        "chamfer_width": 0.5,
        "chamfer_tip_offset": 0.5,
        "sideways": "center",  # trace: Sideways Compensation, center | left | right
        "cycle": "drilling",
        "peck_depth": None,  # None: the tool's diameter
        "dwell": 0.5,
        "tip_through": False,
        "break_through": 1.0,
        "pitch": None,  # bore / circular: None = the tool's stepdown
        "v_carve": None,  # engrave: None = with a chamfer mill (op_options)
    },
    "linking": {
        "lead_in": False,
        "lead_out": False,
        "lead_radius": None,  # None: half the tool's diameter (In control: the diameter)
        "lead_sweep": 90.0,  # degrees of the lead arcs
        "lead_linear": None,  # None: 0 (with G41 / G42: the tool's diameter)
        "entry_points": [],  # [x, y, z] in design coordinates, clicked on the contour
        "ramp": "plunge",
        "ramp_angle": 2.0,
        "helix_diameter": None,  # None: 0.95 x the tool's diameter
        "keep_down": False,
    },
}
# what differs from OP_DEFAULTS per kind (Fusion's own defaults for that operation)
KIND_DEFAULTS = {
    "face": {"heights": {"bottom": {"from": "model_top", "offset": 0.0}}},
    "adaptive2d": {
        "passes": {"stock_to_leave": True, "multiple_depths": False, "tolerance": 0.1},
        "linking": {"ramp": "helix"},
    },
    "pocket2d": {"linking": {"ramp": "helix", "keep_down": True}},
    "contour2d": {"linking": {"lead_in": True, "lead_out": True}},
    "trace": {
        "passes": {"compensation": "off"},
        "heights": {"bottom": {"from": "selection", "offset": -1.0}},
    },
    "engrave": {
        "passes": {"compensation": "off"},
        "heights": {"bottom": {"from": "selection", "offset": -2.0}},
    },
    "slot": {"linking": {"ramp": "zigzag"}},
    "chamfer2d": {},
    "thread": {
        "passes": {
            "thread": "auto",  # | "custom" | a thread's name (manufacture_thread.choices)
            "hand": "right",
            "thread_pitch": 1.5,  # custom only
            "pitch_diameter_offset": 1.624,  # custom only: major less minor diameter
            "thread_passes": 1,
            "thread_stepover": 0.0,  # 0: every pass takes the same amount
            "repeat_finish": False,  # the last pass once more, for a thread that is not tight
            "multiple_threads": False,
            "thread_starts": 2,  # threads side by side: each turn climbs pitch x this
        },
        "heights": {
            "top": {"from": "hole_top", "offset": 0.0},
            "bottom": {"from": "hole_bottom", "offset": 0.0},
        },
    },
    "bore": {
        "heights": {
            "top": {"from": "hole_top", "offset": 0.0},
            "bottom": {"from": "hole_bottom", "offset": 0.0},
        }
    },
    "circular": {
        "heights": {
            "top": {"from": "hole_top", "offset": 0.0},
            "bottom": {"from": "hole_bottom", "offset": 0.0},
        }
    },
    "drill": {
        "heights": {
            "top": {"from": "hole_top", "offset": 0.0},
            "bottom": {"from": "hole_bottom", "offset": 0.0},
        }
    },
    "adaptive3d": {
        "passes": {"stock_to_leave": True, "multiple_depths": True, "tolerance": 0.1},
        "linking": {"ramp": "helix"},
        "heights": {"bottom": {"from": "model_bottom", "offset": 0.0}},
    },
    "pocket3d": {"passes": {"multiple_depths": True}},
    "parallel": {"heights": {"bottom": {"from": "model_bottom", "offset": 0.0}}},
    "contour3d": {
        "passes": {"multiple_depths": True},
        "heights": {"bottom": {"from": "model_bottom", "offset": 0.0}},
    },
    "scallop": {
        "passes": {"order": "outside_in", "cusp_height": None},  # (instead of the Stepover)
        "heights": {"bottom": {"from": "model_bottom", "offset": 0.0}},
    },
    "pencil": {
        "passes": {"bitangency": 20.0, "overthickness": 0.0, "pencil_stepovers": 0},
        "heights": {"bottom": {"from": "model_bottom", "offset": 0.0}},
    },
    "spiral": {
        "passes": {"order": "inside_out", "inner_limit": 0.0, "outer_limit": 0.0},
        "heights": {"bottom": {"from": "model_bottom", "offset": 0.0}},
    },
    "radial": {
        "passes": {
            "order": "inside_out",
            "angular_step": 2.0,
            "inner_limit": 0.0,
            "outer_limit": 0.0,  # 0: as far as the part goes
        },
        "heights": {"bottom": {"from": "model_bottom", "offset": 0.0}},
    },
}


# The operations whose toolpath follows the model within the Tolerance (FreeCAD: the accuracy
# of Path.Area's curves, Adaptive's Tolerance, the 3D operations' LinearDeflection). The others
# follow the picked edges and circles exactly: their Tolerance field is greyed.
TOLERANCE_KINDS = (
    "face",
    "adaptive2d",
    "pocket2d",
    "contour2d",
    "adaptive3d",
    "pocket3d",
    "parallel",
    "contour3d",
) + SURFACE_KINDS
TOLERANCE_MIN, TOLERANCE_MAX = 0.001, 1.0
# Operations whose FreeCAD engine FreeCAD itself calls experimental: the dialog and the
# browser say so, and point at Simulate (3D Adaptive Clearing: Adaptive's
# ModelAwareExperiment)
EXPERIMENTAL = {
    "adaptive3d": (
        tr(
            "3D Adaptive Clearing is made by a FreeCAD feature that FreeCAD itself calls "
            "experimental: run Simulate (ACTIONS > Simulate) and check for rapid moves into the "
            "stock and cuts into the part before you machine it."
        )
    )
}
RAMP_KINDS = (
    "pocket2d",
    "pocket3d",
    "contour2d",
    "slot",
    "trace",
)  # a Ramp Type on the Linking tab
HELIX_KINDS = ("adaptive2d", "adaptive3d")  # always enter on a helix


def v_carve(kind, options):
    """Does this Engrave carve the picked areas with a V bit (manufacture_vcarve), as Fusion's
    does? Off: the tip follows the picked lines at the Bottom Height."""
    return kind == "engrave" and bool(options["passes"].get("v_carve"))


def tolerance(kind, options):
    """The operation's Tolerance in mm, or None when its engine has none to set."""
    if kind not in TOLERANCE_KINDS and not v_carve(kind, options):
        return None
    value = options["passes"].get("tolerance")
    return float(value) if value is not None else 0.01  # (0 is refused, not taken as 0.01)


def own_leads(kind, options):
    """Does Fission 180 make this 2D Contour's way in and out itself (manufacture_leads:
    leads, the ramp at the lead's start, G41 / G42; tabs or not)? Everything but a contour
    with no lead and no compensation in the control and a ramp (FreeCAD's ramp dress-up
    along the contour, as before)."""
    if kind != "contour2d":
        return False
    linking = options["linking"]
    return bool(
        linking.get("ramp", "plunge") == "plunge"
        or linking.get("lead_in")
        or linking.get("lead_out")
        or options["passes"].get("compensation") in MACHINE_COMP
    )


def has_lead_in(kind, options):
    return bool(kind == "contour2d" and options["linking"].get("lead_in"))


def lead_values(options, diameter):
    """(radius, sweep in degrees, linear distance) of 2D Contour's leads, mm."""
    linking = options["linking"]
    comp = options["passes"].get("compensation")
    d = float(diameter)
    radius = linking.get("lead_radius")
    radius = float(radius) if radius is not None else (d if comp == "control" else d / 2.0)
    linear = linking.get("lead_linear")
    linear = float(linear) if linear is not None else (d if comp in MACHINE_COMP else 0.0)
    sweep = float(linking.get("lead_sweep") or 90.0)
    return radius, sweep, linear


def has_ramp(kind, options):
    if kind in HELIX_KINDS:
        return True
    return kind in RAMP_KINDS and options["linking"].get("ramp") != "plunge"


def unused_fields(kind, options):
    """{field: why it does nothing in this operation} of the fields a person can type that
    this operation's toolpath does not use: "tolerance", "leadin_feed", "ramp_feed". The
    dialog greys them with the reason; a field that is not listed reaches the toolpath."""
    out = {}
    if tolerance(kind, options) is None:
        out["tolerance"] = tr(
            "Not used here: this operation follows the picked edges and circles exactly."
        )
    if not has_lead_in(kind, options):
        if kind != "contour2d":
            why = tr("Not used here: this operation has no lead-in.")
        else:
            why = tr("Not used: Lead-In is off (Linking tab).")
        out["leadin_feed"] = why
    if not has_ramp(kind, options):
        if kind in RAMP_KINDS:
            why = tr(
                "Not used: Ramp Type is Plunge (Linking tab), the tool goes straight down at "
                "the Plunge Feedrate."
            )
        else:
            why = tr(
                "Not used here: this operation has no ramp, the tool goes down at the Plunge "
                "Feedrate."
            )
        out["ramp_feed"] = why
    return out


def op_info(kind):
    if kind not in OPERATIONS:
        if kind in NOT_BUILT:
            raise CamError(
                tr(
                    "{operation} is not in Fission 180. {reason}",
                    operation=NOT_BUILT[kind][0],
                    reason=NOT_BUILT[kind][2],
                )
            )
        raise CamError(
            tr(
                "Unknown operation {name}.",
                name="%r" % (kind,),
            )
        )
    return OPERATIONS[kind]


def op_title(kind):
    return op_info(kind)["title"]


def tab_points(value):
    """Tab positions as a list of [x, y, z] (design coordinates), or CamError."""
    out = []
    if value and not isinstance(value, (list, tuple)):
        raise CamError(tr("Tab positions are a list of points [x, y, z]."))
    for point in value or []:
        try:
            xyz = [float(c) for c in point]
        except (TypeError, ValueError):
            raise CamError(tr("A tab position is a point [x, y, z]."))
        if len(xyz) == 2:
            xyz.append(0.0)
        if len(xyz) != 3 or any(math.isnan(c) or math.isinf(c) for c in xyz):
            raise CamError(tr("A tab position is a point [x, y, z]."))
        out.append(xyz)
    return out


# the fields that may be left empty (None: the tool's own value), each a number when given
_OPTIONAL_NUMBERS = (
    "stepover",
    "optimal_load",
    "stepdown",
    "peck_depth",
    "pitch",
    "lead_radius",
    "lead_linear",
    "helix_diameter",
    "cusp_height",
)
_WHOLE_NUMBERS = ("finishing_passes", "roughing_count", "count", "pencil_stepovers")


def _numbers_of(values, base):
    """Each number field of an options group (`base`: its defaults) as a number, or CamError
    naming the field: an AI's JSON or an old file can carry text, NaN or a list there (before:
    a ValueError or TypeError deep in the plan)."""
    for key, default in base.items():
        if key not in values or isinstance(default, (bool, dict, list, str)):
            continue
        value = values[key]
        if value is None and (default is None or key in _OPTIONAL_NUMBERS):
            continue
        if default is None and key not in _OPTIONAL_NUMBERS:
            continue
        if isinstance(value, bool):
            raise CamError(tr("{field} needs a number.", field=key.replace("_", " ").capitalize()))
        number = _number(value, key)
        if key in _WHOLE_NUMBERS:
            if number != int(number):
                raise CamError(
                    tr("{field} is a whole number.", field=key.replace("_", " ").capitalize())
                )
            number = int(number)
        values[key] = number


def _center(value):
    """The middle of Spiral and Radial: [] or one point, [x, y, z] in design coordinates."""
    if value and not isinstance(
        value[0] if isinstance(value, (list, tuple)) else value, (list, tuple)
    ):
        value = [value]  # (a point by itself)
    try:
        found = tab_points(value)
    except CamError:
        found = [None, None]
    if len(found) > 1:
        raise CamError(tr("The center is one point [x, y, z]."))
    return found


def corner_of(t):
    """The corner radius a tool's ridges between two passes are round with (0: a flat one)."""
    radius = float(t["diameter"]) / 2.0
    return {"ball": radius, "bull": min(float(t.get("corner_radius") or 0.0), radius)}.get(
        t["type"], 0.0
    )


def cusp_of(t, over):
    """Scallop: how high the ridges between its passes are at the most, for a Stepover."""
    r, half = corner_of(t), float(over) / CUSP_CLOSER / 2.0
    return r - math.sqrt(max(r * r - half * half, 0.0))


def stepover_of_cusp(t, height):
    """Scallop: the Stepover that keeps the ridges under a height."""
    r, height = corner_of(t), float(height)
    if r <= 0:
        raise CamError(
            tr(
                "Cusp Height needs a ball or bull nose end mill: a flat one leaves steps. Set the "
                "Stepover instead."
            )
        )
    if not 0.0 < height <= r + EPS:
        raise CamError(
            tr(
                "The Cusp Height is between 0 and the tool's corner radius ({radius} mm).",
                radius=fmt(r),
            )
        )
    return CUSP_CLOSER * 2.0 * math.sqrt(max(2.0 * r * height - height * height, 0.0))


REST_NUMBERS = ("rest_diameter", "rest_corner", "rest_ignore", "boundary_offset")


def op_options(kind, given=None, unit="mm"):
    """An operation's options, complete: OP_DEFAULTS, the kind's own defaults, `given`. `unit`:
    a new operation's in a design in that unit (op_defaults)."""
    op_info(kind)
    given = dict(given or {})
    for group in ("geometry", "heights", "passes", "linking", "feeds"):
        if group in given and not isinstance(given[group], dict):
            raise CamError(tr("{group} is a group of options.", group=group.capitalize()))
    if isinstance((given.get("geometry") or {}).get("tabs"), bool):  # (true: tabs as they come)
        given["geometry"] = dict(given["geometry"], tabs={"on": given["geometry"]["tabs"]})
    defaults = op_defaults(kind, unit)
    out = merge(defaults, given)
    tabs = out["geometry"]["tabs"]
    for group, given_group, base in (
        ("passes", out["passes"], defaults["passes"]),
        ("linking", out["linking"], defaults["linking"]),
        ("tabs", tabs, defaults["geometry"]["tabs"]),
        ("geometry", out["geometry"], {k: OP_DEFAULTS["geometry"][k] for k in REST_NUMBERS}),
    ):
        _numbers_of(given_group, base)
    for key, choices, what in (
        ("boundary", BOUNDARIES, tr("Machining Boundary")),
        ("containment", CONTAINMENTS, tr("Tool Containment")),
        ("rest_source", REST_SOURCES, tr("Rest Machining source")),
    ):
        if out["geometry"][key] not in [k for k, _t in choices]:
            raise CamError(
                tr(
                    "Unknown {option} {name}: {choices}.",
                    option=what,
                    name="%r" % (out["geometry"][key],),
                    choices=", ".join(k for k, _t in choices),
                )
            )
    tabs["points"] = tab_points(tabs.get("points"))
    out["linking"]["entry_points"] = tab_points(out["linking"].get("entry_points"))
    if tabs.get("positioning") not in [k for k, _t in TAB_POSITIONING]:
        raise CamError(
            tr(
                "Unknown tab positioning {name}.",
                name="%r" % (tabs.get("positioning"),),
            )
        )
    if out.get("tool"):
        out["tool"] = tool(out["tool"])
    for key in HEIGHT_KEYS:
        spec = out["heights"].get(key) or {}
        if spec.get("from") not in HEIGHT_FROM[key] + ["hole_top", "hole_bottom"]:
            raise CamError(
                tr(
                    "{height} cannot be measured from {name}.",
                    height=HEIGHT_TITLES[key],
                    name="%r" % (spec.get("from"),),
                )
            )
        spec["offset"] = _number(spec.get("offset", 0.0), HEIGHT_TITLES[key])
    passes = out["passes"]
    if passes.get("v_carve") is None:
        passes["v_carve"] = bool(
            kind == "engrave" and (out.get("tool") or {}).get("type") in (None, "chamfer")
        )
    if passes["direction"] not in ("climb", "conventional"):
        raise CamError(tr("The cut direction is climb or conventional."))
    if kind in CLIMB_ONLY:  # (a design kept while the dialog still offered it)
        passes["direction"] = "climb"
    if passes.get("order", "inside_out") not in [k for k, _t in ORDERS]:
        raise CamError(tr("Order is outside_in or inside_out."))
    out["geometry"]["center"] = _center(out["geometry"].get("center"))
    if passes.get("cusp_height") is not None and out.get("tool"):
        passes["stepover"] = stepover_of_cusp(out["tool"], passes["cusp_height"])
        passes["cusp_height"] = None
    if passes["sideways"] not in [k for k, _t in SIDEWAYS]:
        raise CamError(tr("Sideways Compensation is center, left or right."))
    if passes["cycle"] not in [k for k, _t, _b in DRILL_CYCLES]:
        raise CamError(
            tr(
                "Unknown drilling cycle {name}.",
                name="%r" % (passes["cycle"],),
            )
        )
    if out["linking"]["ramp"] not in [k for k, _t in RAMPS]:
        raise CamError(
            tr(
                "Unknown ramp type {name}.",
                name="%r" % (out["linking"]["ramp"],),
            )
        )
    return out


def feeds(options):
    """The operation's speeds and feeds: the tool's cutting data with the values typed in the
    operation laid over it."""
    t = options.get("tool")
    if not t:
        raise CamError(tr("Pick a tool first (Tool tab > Select)."))
    out = dict(t["cutting"])
    for key, value in (options.get("feeds") or {}).items():
        if value is not None and key in out:
            out[key] = _number(value, key)
    if options.get("coolant"):
        out["coolant"] = options["coolant"]
    return out


def stepover(options):
    t = options["tool"]
    value = options["passes"].get("stepover")
    if value is None:
        value = t["cutting"].get("stepover") or 0.4 * t["diameter"]
    return float(value)


def optimal_load(options):
    value = options["passes"].get("optimal_load")
    return (
        float(value)
        if value is not None
        else min(stepover(options), 0.4 * options["tool"]["diameter"])
    )


def stepdown(options):
    t = options["tool"]
    value = options["passes"].get("stepdown")
    if value is None:
        value = t["cutting"].get("stepdown") or 0.5 * t["diameter"]
    return float(value)


def even_steps(total, down):
    """The step down that takes `total` in steps of one depth, none deeper than `down`."""
    if down <= EPS or total <= down:
        return down
    return total / math.ceil(total / down - 1e-6)


ONE_STEP = 10000.0  # mm: a step down deeper than any cut (one pass at the final depth)


def wall_passes(options):
    """The passes along a wall, in the order they are cut: [{"extra": stock left on the wall
    (on top of Stock to Leave), "passes", "over": how far each is off the next, "full": at the
    final depth only}]. The last ones finish it."""
    p = options["passes"]
    deep = bool(p.get("multiple_depths"))
    final = bool(p.get("finish_final")) and deep
    finishing = max(0, int(p.get("finishing_passes") or 0))
    over = float(p.get("finishing_stepover") or 0.0)
    if final:
        finishing = max(1, finishing)
    rough = max(0, int(p.get("roughing_count") or 0)) if p.get("roughing_passes") else 0
    wide = p.get("roughing_stepover")
    wide = float(wide) if wide is not None else stepover(options)
    if not (rough or final or p.get("repeat_finish")):  # (all of them on every level)
        return [{"extra": 0.0, "passes": 1 + finishing, "over": over, "full": False}]
    out = [{"extra": finishing * over, "passes": 1 + rough, "over": wide, "full": False}]
    if finishing:
        out.append({"extra": 0.0, "passes": finishing, "over": over, "full": final})
    if p.get("repeat_finish"):
        out.append({"extra": 0.0, "passes": 1, "over": 0.0, "full": final})
    return out


def pocket_walls(options):
    """2D Pocket's finishing passes: (the stock the clearing leaves on the walls for them, their
    wall_passes())."""
    p = options["passes"]
    finishing = max(0, int(p.get("finishing_passes") or 0))
    if not finishing:
        return 0.0, []
    over = float(p.get("finishing_stepover") or 0.0)
    final = bool(p.get("finish_final")) or not p.get("multiple_depths")
    out = [{"extra": 0.0, "passes": finishing, "over": over, "full": final}]
    if p.get("repeat_finish"):
        out.append({"extra": 0.0, "passes": 1, "over": 0.0, "full": final})
    return finishing * over, out


def selects_boundary(kind, options):
    return kind in BOUNDARY_KINDS and options["geometry"].get("boundary") == "selection"


def rests(kind, options):
    """Rest Machining by manufacture_limits (2D Pocket's is manufacture_regions')."""
    return kind in REST_KINDS and kind != "pocket2d" and bool(options["geometry"].get("rest"))


def boundary_off(options):
    """How far inside the Machining Boundary the tool's middle stays (less than 0: outside)."""
    geometry = options["geometry"]
    radius = float(options["tool"]["diameter"]) / 2.0
    more = float(geometry.get("boundary_offset") or 0.0)
    where = geometry.get("containment") or "center"
    return {"inside": radius + more, "center": -more, "outside": -radius - more}[where]


def limits_of(kind, options, h, speeds, source, stock_top=None):
    """What manufacture_limits does with the finished toolpath: its boundary (3D Adaptive's
    engine gets it as the area it clears), its rest, which way its rounds go (3D Contour), and
    how the tool goes between the pieces."""
    geometry, passes = options["geometry"], options["passes"]
    # (Fission 180's own 3D strategies begin at their boundary: nothing to take away)
    own = kind in SURFACE_KINDS
    rest = rests(kind, options)
    if own and not rest:
        return None
    loops = source.get("boundary") if kind != "adaptive3d" and not own else None
    flat = kind == "parallel"
    if not loops and not rest and not flat and kind != "contour3d":
        return None
    down = stepdown(options) if passes.get("multiple_depths") else None
    highest = h["top"] if stock_top is None else max(h["top"], float(stock_top))
    out = {
        "loops": loops,
        "off": boundary_off(options),
        # (FreeCAD's Surface knows no Top Height: what is over it is left out after)
        "under": h["top"] if flat and h["top"] < highest - EPS else None,
        "climb": passes["direction"] == "climb" if kind == "contour3d" else None,
        "rest": None,
        "lift": h["feed"] if h["feed"] > highest + EPS else h["retract"],
        "top": highest,
        "hop": 1.6 * stepover(options) if flat else float(options["tool"]["diameter"]) * own,
        "link": flat or own,
        "deep": down if flat else None,  # (each level lies right under the one before)
        "ramp": float(options["linking"].get("ramp_angle") or 2.0) if flat and down else None,
        "ramp_over": down,
        "plunge": float(speeds["plunge_feed"]),  # mm/min
        "ramp_feed": float(speeds["ramp_feed"]),
    }
    if rest:
        out["rest"] = {
            "source": geometry["rest_source"] if kind != "adaptive2d" else "tool",
            "diameter": float(geometry["rest_diameter"]),
            "corner": float(geometry["rest_corner"]) if kind != "adaptive2d" else 0.0,
            "ignore": float(geometry["rest_ignore"]),
            "floors": source.get("floors"),
            "bottom": source.get("bottom"),
        }
    return out


def surface_spec(kind, options, env, source, speeds):
    """What manufacture_surface.path makes the toolpath of Scallop, Pencil, Spiral or Radial
    from (lengths in mm, feeds in mm/s, places in the setup's coordinates)."""
    h, passes, t = env["heights"], options["passes"], options["tool"]
    leave = passes.get("stock_to_leave")
    highest = max([h["top"]] + list(env.get("stock") or [])[-1:])
    order, climb = passes.get("order") or "inside_out", passes["direction"] == "climb"
    outward, both = order == "inside_out", bool(passes.get("both_ways", True))
    return {
        "kind": kind,
        "tool": {k: t.get(k) for k in ("type", "diameter", "corner_radius")},
        "tolerance": tolerance(kind, options),
        "loops": source.get("boundary"),
        "off": boundary_off(options),
        "bottom": h["bottom"],
        "top": h["top"],
        "radial": float(passes["radial_stock"]) if leave else 0.0,
        "axial": float(passes["axial_stock"]) if leave else 0.0,
        "lift": h["feed"] if h["feed"] > highest + EPS else max(h["retract"], highest + 1.0),
        "feed": float(speeds["cutting_feed"]) / 60.0,
        "plunge": float(speeds["plunge_feed"]) / 60.0,
        "stepover": stepover(options),
        "order": order,
        "direction": passes["direction"],
        # (climb: what is still to cut on the right. Spiral: outside the turns when it goes
        # outwards. Radial: where the next pass will be)
        "left": climb == outward if kind == "spiral" else climb != outward or both,
        "both_ways": both,
        "center": env.get("center"),
        "angle": float(passes.get("angular_step") or 2.0),
        "inner": float(passes.get("inner_limit") or 0.0),
        "outer": float(passes.get("outer_limit") or 0.0),
        "bitangency": float(passes.get("bitangency") or 20.0),
        "thick": float(passes.get("overthickness") or 0.0),
        "stepovers": int(passes.get("pencil_stepovers") or 0),
    }


def _surface_problems(kind, options):
    passes = options["passes"]
    d = float((options.get("tool") or {}).get("diameter") or 0.0)
    out = []
    if kind != "radial" and (kind != "pencil" or passes["pencil_stepovers"]):
        over = stepover(options) if d else 1.0
        if d and not 0.001 <= over <= d + EPS:
            out.append(
                tr(
                    "The Stepover is between 0 and the tool's diameter ({diameter} mm).",
                    diameter=fmt(d),
                )
            )
    if kind == "radial" and not 0.05 - EPS <= passes["angular_step"] <= 90.0 + EPS:
        out.append(tr("The Angular Step is between 0.05 and 90 degrees (Passes tab)."))
    if kind in ("radial", "spiral"):
        inner, outer = passes["inner_limit"], passes["outer_limit"]
        if inner < 0 or outer < 0:
            out.append(tr("The Inner and the Outer Limit cannot be less than 0 (Passes tab)."))
        elif 0 < outer <= inner:
            out.append(tr("The Outer Limit must be bigger than the Inner Limit (Passes tab)."))
    if kind == "pencil":
        if not 1.0 - EPS <= passes["bitangency"] <= 90.0 + EPS:
            out.append(tr("The Bitangency Angle is between 1 and 90 degrees (Passes tab)."))
        if not 0.0 <= passes["overthickness"] <= max(d, 1.0) * 5.0:
            out.append(
                tr("The Overthickness is between 0 and {most} mm (Passes tab).", most=fmt(5.0 * d))
            )
        if not 0 <= passes["pencil_stepovers"] <= 20:
            out.append(tr("The Number of Stepovers is between 0 and 20 (Passes tab)."))
    return out


def _nothing_picked(kind, info):
    geometry = info["geometry"]
    if kind in ("pocket2d", "adaptive2d", "pocket3d"):
        if "edges" in geometry:
            return tr(
                "Nothing is selected: click the floor of the pocket or its edge (Geometry tab)."
            )
        return tr("Nothing is selected: click the floor of the pocket (Geometry tab).")
    if "holes" in geometry:
        if info.get("bosses"):
            return tr(
                "Nothing is selected: click the round face of a hole or a boss (Geometry tab)."
            )
        return tr("Nothing is selected: click the round faces of the holes (Geometry tab).")
    if geometry == ("edges",):
        return tr("Nothing is selected: click an edge of the contour (Geometry tab).")
    if geometry == ("faces",):
        return tr("Nothing is selected: click a face (Geometry tab).")
    if geometry[0] == "edges":
        return tr("Nothing is selected: click an edge of the contour or a face (Geometry tab).")
    return tr("Nothing is selected: click a face or an edge of the contour (Geometry tab).")


def op_problems(kind, options, picks=None):
    """Why the operation cannot be made yet (sentences), [] when it can. `picks`: {"faces":
    n, "edges": n, "holes": n} of what is selected."""
    info = op_info(kind)
    out = []
    t = options.get("tool")
    if not t:
        out.append(tr("Pick a tool: Tool tab > Select."))
    else:
        if t["type"] not in info["tools"]:
            names = tjoin(", ", [TOOL_TYPES[k][0].lower() for k in info["tools"]])
            out.append(
                tr(
                    "{operation} cannot cut with a {tool}: pick a {tools}.",
                    operation=info["title"],
                    tool=TOOL_TYPES[t["type"]][0].lower(),
                    tools=names,
                )
            )
        out.extend(tool_problems(t))
        f = feeds(options)
        if f["spindle_speed"] <= 0 or f["cutting_feed"] <= 0 or f["plunge_feed"] <= 0:
            out.append(tr("The spindle speed and the feedrates must be more than 0."))
    picks = picks or {}
    count = sum(int(picks.get(k, 0)) for k in ("faces", "edges", "holes"))
    if selects_boundary(kind, options) and count == 0:
        out.append(
            tr(
                "Nothing is selected for the Machining Boundary: click a flat face, the edges round an "
                "area or a closed sketch curve (Geometry tab)."
            )
        )
    if info["needs"] and count == 0:
        out.append(_nothing_picked(kind, info))
    passes = options["passes"]
    if t and not out:
        f = feeds(options)
        if has_lead_in(kind, options) and f["leadin_feed"] <= 0:
            out.append(tr("The Lead-In Feedrate must be more than 0."))
        if has_ramp(kind, options) and f["ramp_feed"] <= 0:
            out.append(tr("The Ramp Feedrate must be more than 0."))
        tol = tolerance(kind, options)
        if tol is not None and not TOLERANCE_MIN - EPS <= tol <= TOLERANCE_MAX + EPS:
            out.append(
                tr(
                    "The Tolerance is between {least} and {most} mm.",
                    least=fmt(TOLERANCE_MIN),
                    most=fmt(TOLERANCE_MAX),
                )
            )
        if stepover(options) <= 0 or stepover(options) > t["diameter"] + EPS:
            out.append(
                tr(
                    "The stepover is between 0 and the tool's diameter ({diameter} mm).",
                    diameter=fmt(t["diameter"]),
                )
            )
        if passes.get("multiple_depths") and stepdown(options) <= 0:
            out.append(tr("The maximum stepdown must be more than 0."))
        tabs = options["geometry"]["tabs"]
        if kind == "contour2d" and tabs.get("on") and picks.get("open"):
            out.append(
                tr(
                    "Tabs hold a part that is cut free all the way round: untick Tabs, a picked "
                    "sketch curve does not close."
                )
            )
        if kind == "contour2d" and tabs.get("on"):
            if tabs["width"] <= 0 or tabs["height"] <= 0:
                out.append(tr("A tab's width and height must be more than 0."))
            if tabs["positioning"] == "distance" and tabs["distance"] <= tabs["width"]:
                out.append(tr("The distance between tabs must be more than a tab's width."))
            if tabs["positioning"] == "count" and int(tabs["count"]) < 1:
                out.append(tr("At least one tab."))
            if tabs["positioning"] == "points" and not tabs.get("points"):
                out.append(
                    tr(
                        "No tab position yet: click on the contour where each tab goes (Geometry "
                        "tab > Tab Positions)."
                    )
                )
        if kind == "drill":
            cycle = [c for c in DRILL_CYCLES if c[0] == passes["cycle"]][0]
            if not cycle[2]:
                out.append(
                    tr(
                        "{cycle} is not in Fission 180 yet: {reason}",
                        cycle=cycle[1],
                        reason=DRILL_CYCLE_WHY.get(
                            cycle[0], tr("FreeCAD's drilling has no such cycle.")
                        ),
                    )
                )
            tapping = passes["cycle"] == "tapping"
            if tapping and t["type"] != "tap":
                out.append(
                    tr("Tapping needs a tap: pick one in the Tool tab (a Tool Library tap).")
                )
            if not tapping and t["type"] == "tap":
                out.append(tr("A tap only taps: set the Cycle Type to Tapping (Passes tab)."))
            if tapping and t["type"] == "tap" and t["pitch"] <= 0:
                out.append(
                    tr("The tap has no pitch: give it one in the Tool Library (Cutter tab).")
                )
            if tapping and t["type"] == "tap" and passes.get("tip_through"):
                out.append(
                    tr("A tap does not go through the bottom: untick Drill Tip Through Bottom.")
                )
        out += lead_problems(kind, options)
        out += comp_problems(kind, options)
        out += value_problems(kind, options)
    return out


def value_problems(kind, options):
    """The numbers this operation uses that cannot be made (before: a ramp angle of 0 became
    2 degrees, a peck depth of -1 a 0.05 mm peck, a Bore pitch of 0 a 0.05 mm helix, without a
    word)."""
    passes, linking = options["passes"], options["linking"]
    d = float((options.get("tool") or {}).get("diameter") or 0.0)
    out = []
    if kind in HELIX_KINDS or (kind in RAMP_KINDS and linking.get("ramp", "plunge") != "plunge"):
        angle = float(linking.get("ramp_angle") if linking.get("ramp_angle") is not None else 2.0)
        if not 0.5 - EPS <= angle <= 89.0 + EPS:
            out.append(tr("The Ramping Angle is between 0.5 and 89 degrees (Linking tab)."))
        helix = linking.get("helix_diameter")
        uses_helix = kind in HELIX_KINDS or linking.get("ramp") == "helix"
        if uses_helix and helix is not None and float(helix) <= 0.0 and kind not in HELIX_KINDS:
            out.append(tr("The Helical Ramp Diameter must be more than 0 (Linking tab)."))
        if uses_helix and helix is not None and float(helix) < 0.0 and kind in HELIX_KINDS:
            out.append(tr("The Helical Ramp Diameter cannot be less than 0 (0: no limit)."))
    if kind in HELIX_KINDS:
        load = optimal_load(options)
        if load <= 0.0 or load > d + EPS:
            out.append(
                tr(
                    "The Optimal Load is between 0 and the tool's diameter ({diameter} mm).",
                    diameter=fmt(d),
                )
            )
    if rests(kind, options) and (
        kind == "adaptive2d" or options["geometry"]["rest_source"] == "tool"
    ):
        before = float(options["geometry"]["rest_diameter"])
        corner = float(options["geometry"]["rest_corner"])
        if before < d - EPS:
            out.append(
                tr(
                    "Rest Machining is for a smaller tool than the one before: that was {before} mm and this "
                    "one is {now} mm (Geometry tab).",
                    before=fmt(before),
                    now=fmt(d),
                )
            )
        elif not -EPS <= corner <= before / 2.0 + EPS:
            out.append(
                tr(
                    "The Corner Radius of the tool before is between 0 and half its diameter ({radius} mm; "
                    "a ball end mill's).",
                    radius=fmt(before / 2.0),
                )
            )
    if rests(kind, options) and float(options["geometry"]["rest_ignore"]) < 0.0:
        out.append(tr("Ignore Less Than (Rest Machining, Geometry tab) cannot be less than 0."))
    if kind == "contour2d":
        finishing = passes.get("finishing_passes") or 0
        if finishing < 0:
            out.append(tr("The number of finishing passes cannot be less than 0."))
        elif finishing > 0 and not (0.0 < float(passes.get("finishing_stepover") or 0.0) <= d):
            out.append(
                tr(
                    "The Finishing Stepover is between 0 and the tool's diameter ({diameter} mm).",
                    diameter=fmt(d),
                )
            )
    if v_carve(kind, options) and options["tool"]["type"] != "chamfer":
        out.append(
            tr(
                "V-Carve needs a chamfer mill (a V bit): pick one on the Tool tab, or untick V-Carve "
                "(Passes tab) to follow the lines with this tool."
            )
        )
    if kind in SURFACE_KINDS:
        out += _surface_problems(kind, options)
    if kind == "chamfer2d":
        if float(passes.get("chamfer_width") or 0.0) <= 0.0:
            out.append(tr("The Chamfer Width must be more than 0."))
        if float(passes.get("chamfer_tip_offset") or 0.0) < 0.0:
            out.append(tr("The Chamfer Tip Offset cannot be less than 0."))
    if kind in ("bore", "circular"):
        pitch = passes.get("pitch")
        if pitch is not None and float(pitch) <= 0.0:
            out.append(tr("The Pitch (how far down each turn) must be more than 0."))
    if (
        kind == "thread"
        and not 1 <= int(passes.get("thread_passes") or 0) <= thread_mill.MAX_PASSES
    ):
        out.append(tr("The Number of Passes is between 1 and {most}.", most=thread_mill.MAX_PASSES))
    if kind == "thread" and float(passes.get("thread_stepover") or 0.0) < 0.0:
        out.append(tr("The Stepover cannot be less than 0."))
    if (
        kind == "thread"
        and passes.get("multiple_threads")
        and not 2 <= int(passes.get("thread_starts") or 0) <= thread_mill.MAX_STARTS
    ):
        out.append(
            tr("The Number of Threads is between 2 and {most}.", most=thread_mill.MAX_STARTS)
        )
    if kind == "drill":
        cycle = passes.get("cycle")
        peck = passes.get("peck_depth")
        if cycle in ("chip_breaking", "deep_drilling") and peck is not None and float(peck) <= 0:
            out.append(tr("The Pecking Depth must be more than 0."))
        if cycle == "counterboring" and float(passes.get("dwell") or 0.0) < 0.0:
            out.append(tr("The Dwelling Period cannot be less than 0 seconds."))
        if passes.get("tip_through") and float(passes.get("break_through") or 0.0) < 0.0:
            out.append(tr("The Break-Through Depth cannot be less than 0."))
    if kind == "face" and float(passes.get("pass_extension") or 0.0) < 0.0:
        out.append(tr("The Pass Extension cannot be less than 0: the stock's edge would be left."))
    return out


def comp_problems(kind, options):
    """What stops the Compensation Type from being written for the machine (G41 / G42)."""
    passes, linking = options["passes"], options["linking"]
    comp = passes.get("compensation") or "computer"
    found = [c for c in COMPENSATIONS if c[0] == comp]
    if not found:
        return [
            tr(
                "Unknown compensation type {name}.",
                name="%r" % (comp,),
            )
        ]
    if comp not in MACHINE_COMP:
        return []
    title = found[0][1]
    if kind != "contour2d":
        return [tr("Compensation {type} is for 2D Contour; pick In computer or Off.", type=title)]
    out = []
    t = options.get("tool") or {}
    d = float(t.get("diameter") or 0.0)
    radius, sweep, linear = lead_values(options, d)
    if not (linking.get("lead_in") and linking.get("lead_out")):
        out.append(
            tr(
                "Compensation {type} needs Lead-In and Lead-Out on (Linking tab): the machine turns "
                "its compensation on along the lead-in and off along the lead-out.",
                type=title,
            )
        )
    if linear < d / 2.0 - EPS:
        out.append(
            tr(
                "Compensation {type} needs a Linear Lead-In Distance of at least the tool's radius "
                "({radius} mm): the machine moves the tool out along it.",
                type=title,
                radius=fmt(d / 2.0),
            )
        )
    if comp == "control" and radius <= d / 2.0 + EPS:
        out.append(
            tr(
                "Compensation In control needs a Lead Radius larger than the tool's radius ({radius} "
                "mm): the machine's own arc is that much smaller.",
                radius=fmt(d / 2.0),
            )
        )
    return out


def lead_problems(kind, options):
    """2D Contour's lead sizes that cannot be made."""
    linking = options["linking"]
    if kind != "contour2d" or not (linking.get("lead_in") or linking.get("lead_out")):
        return []
    d = float((options.get("tool") or {}).get("diameter") or 0.0)
    radius, sweep, linear = lead_values(options, d)
    out = []
    if radius <= EPS:
        out.append(tr("The Lead Radius must be more than 0."))
    if linear < -EPS:
        out.append(tr("The Linear Lead-In Distance cannot be less than 0."))
    if not 1.0 - EPS <= sweep <= 180.0 + EPS:
        out.append(tr("The Lead Sweep is between 1 and 180 degrees."))
    return out


FACE_CLEAR = 2.0  # mm between a face mill's edge and the stock where it goes down


def thread_cut(options, diameter, internal):
    """manufacture_thread.cut() of a Thread operation's options, its refusals as CamError."""
    try:
        width = float((options.get("tool") or {}).get("tip_width") or 0.0)
        return thread_mill.cut(options["passes"], diameter, internal, width)
    except thread_mill.ThreadError as exc:
        raise CamError(str(exc))


def thread_depths(options, depth):
    try:
        return thread_mill.pass_depths(options["passes"], depth)
    except thread_mill.ThreadError as exc:
        raise CamError(str(exc))


def percent(part, whole):
    return int(max(1, min(100, round(100.0 * float(part) / max(float(whole), EPS)))))


def engine_plan(kind, options, env):
    """How FreeCAD's CAM makes this operation: a list of parts, each {"module": the Path.Op
    module, "props": {property: value} (lengths in mm), "base": [[model index, [element
    names]]], "locations": [[x, y]], "dressups": [{"module", "props"}], "label"}. Their
    toolpaths are joined in order.

    `env`: {"heights": resolve_heights(), "parts": [{"base", "side" ("outside" / "inside"),
    "locations", "diameter", "top", "bottom"}] from the picked geometry (manufacture.py),
    "stock": box, "model": box}."""
    info = op_info(kind)
    t = options["tool"]
    if not t:
        raise CamError(tr("Pick a tool first (Tool tab > Select)."))
    h = env["heights"]
    passes, linking, geometry = options["passes"], options["linking"], options["geometry"]
    d = float(t["diameter"])
    depth = max(h["top"] - h["bottom"], 0.0)
    down = min(stepdown(options), depth) if passes.get("multiple_depths") else depth
    if down <= EPS:
        down = max(depth, 0.1)
    climb = passes["direction"] == "climb"
    radial = float(passes["radial_stock"]) if passes.get("stock_to_leave") else 0.0
    axial = float(passes["axial_stock"]) if passes.get("stock_to_leave") else 0.0
    common = {
        "ClearanceHeight": h["retract"],
        "SafeHeight": h["feed"],
        "StartDepth": h["top"],
        "FinalDepth": h["bottom"]
        + (axial if kind in ("adaptive2d", "pocket2d", "adaptive3d", "pocket3d") else 0.0),
        "CoolantMode": {"flood": "Flood", "mist": "Mist"}.get(
            feeds(options).get("coolant"), "None"
        ),
    }
    parts = []
    given = env.get("parts") or [{}]
    speeds = feeds(options)
    tol = tolerance(kind, options)

    def part(props, source, dressups=None, module=None):
        merged = dict(common)
        merged.update(props)
        if source.get("top") is not None and options["heights"]["top"]["from"] == "hole_top":
            merged["StartDepth"] = float(source["top"]) + float(options["heights"]["top"]["offset"])
        if source.get("bottom") is not None and options["heights"]["bottom"]["from"] in (
            "hole_bottom",
            "selection",
        ):
            merged["FinalDepth"] = float(source["bottom"]) + float(
                options["heights"]["bottom"]["offset"]
            )
            if kind in ("adaptive2d", "pocket2d", "pocket3d"):
                merged["FinalDepth"] += axial
        if passes.get("multiple_depths") and passes.get("even_stepdowns"):
            if kind not in ("parallel", "contour3d", "bore", "circular") and "StepDown" in merged:
                total = float(merged["StartDepth"]) - float(merged["FinalDepth"])
                if merged["StepDown"] < total:
                    merged["StepDown"] = even_steps(total, float(merged["StepDown"]))
        made = {
            "module": module or info["engine"],
            "props": merged,
            "base": source.get("base") or [],
            "areas": list(source.get("areas") or []),  # shapes made for it (manufacture.py)
            "curves": bool(source.get("curves")),  # (they are a sketch's curves)
            "locations": source.get("locations") or [],
            "dressups": dressups or [],
            "label": info["title"],
        }
        if tol is not None:
            # the Tolerance: the accuracy of the engine's curves (Path.Area, the job's
            # geometry tolerance); Adaptive and the 3D operations have a property of their own
            made["tolerance"] = tol
        if kind in HELIX_KINDS:
            # FreeCAD's Adaptive goes down its helix at the plunge feed and has no property
            # for it: the Ramp Feedrate is written onto those moves after (with_feeds)
            made["ramp_feed"] = float(speeds["ramp_feed"])
        parts.append(made)

    def ramped():
        """The Ramp Type of the last part made: down along the path itself, not straight
        (manufacture_pocket.ramped, on the finished toolpath. FreeCAD's own ramp went down a
        circle at 45 degrees when 3 were asked, and never came to an end on a round slot)."""
        if linking.get("ramp", "plunge") == "plunge":
            return
        parts[-1]["ramped"] = {
            "kind": linking["ramp"],
            "angle": max(0.5, min(89.0, float(linking.get("ramp_angle") or 2.0))),
            "feed": float(speeds["ramp_feed"]),  # mm/min
            "diameter": d,
            "top": parts[-1]["props"]["StartDepth"],
            # (a clearing round beside one cut at this depth: in from there, sideways)
            "near": min(1.5 * stepover(options), 0.9 * d) if kind == "pocket3d" else 0.0,
        }

    def own(source, props, offs, left, back=False, at=None):
        """A path beside a curve that Fission 180 makes itself (manufacture_side)."""
        part(props, source, module="Side")
        made = parts[-1]["props"]
        parts[-1]["own"] = {
            "curve": source["curve"],
            "left": bool(left),
            "offs": [float(o) for o in offs],
            "back": bool(back),
            "top": float(made["StartDepth"]) if at is None else float(at),
            "bottom": float(made["FinalDepth"]) if at is None else float(at),
            "down": float(made["StepDown"]) if at is None else ONE_STEP,
            "lift": h["feed"],
            "feed": float(speeds["cutting_feed"]) / 60.0,  # mm/s, as the engine's paths
            "plunge": float(speeds["plunge_feed"]) / 60.0,
        }

    if kind == "face":
        over = percent(stepover(options), d)
        for source in given:
            part(
                {
                    "BoundaryShape": "Stock",
                    "ClearingPattern": "ZigZag" if passes.get("both_ways", True) else "Line",
                    "ZigZagAngle": float(passes.get("pass_angle") or 0.0),
                    "StepOver": over,
                    "StepDown": down,
                    "CutMode": "Climb" if climb else "Conventional",
                    # FreeCAD keeps the whole tool inside the stock's outline, so its
                    # corners (and, with a tool near the stock's width, its sides) were left
                    # uncut and a wider tool gave no toolpath. As Fusion, the tool's middle
                    # runs out to the stock's edge: the outline grows by the tool's radius,
                    # plus the Pass Extension
                    "ExtraOffset": d / 2.0 + float(passes.get("pass_extension") or 0.0),
                },
                source,
            )
            if env.get("stock"):
                # (down beside the stock, not into it: manufacture_leads.from_outside)
                parts[-1]["from_outside"] = {
                    "box": list(env["stock"]),
                    "reach": d / 2.0 + FACE_CLEAR,
                }
    elif kind in ("adaptive2d", "adaptive3d"):
        helix = linking.get("helix_diameter")
        for source in given:
            props = {
                "OperationType": "Clearing",
                "Side": "Outside" if source.get("side") == "outside" else "Inside",
                "StepOver": percent(optimal_load(options), d),
                "StepDown": down,
                "StockToLeave": radial,
                "HelixAngle": max(0.5, min(89.0, float(linking.get("ramp_angle") or 2.0))),
                "HelixDiameterLimit": float(helix) if helix is not None else 0.0,
                "FinishingProfile": True,
                # links between cuts: FreeCAD's adaptive crosses cleared areas at rapid speed
                # at the cutting depth, and leaves the material at it (fed_links); off (Keep
                # Tool Down unticked) every link retracts
                "KeepToolDownRatio": 3.0 if linking.get("keep_down") else 0.0,
                "UseHelixArcs": False,
                "ForceInsideOut": False,
                "Tolerance": max(TOLERANCE_MIN, tol),
            }
            if kind == "adaptive3d":
                props["ModelAwareExperiment"] = True
                # (a Machining Boundary: the area to clear, less the part at each depth)
                props["Side"] = "Inside" if source.get("areas") else "Outside"
                props["UseOutline"] = False
            part(props, source)
            if linking.get("keep_down"):
                parts[-1]["fed_links"] = {"z": h["top"], "cut": float(speeds["cutting_feed"])}
            if kind == "adaptive3d":
                # (FreeCAD's gives no toolpath while the stock is less than about a sixth of
                # the tool wider than the part: manufacture_engine._wide_scan)
                parts[-1]["scan_margin"] = adaptive_margin(d)
    elif kind in ("pocket2d", "pocket3d"):
        left, walls = pocket_walls(options) if kind == "pocket2d" else (0.0, [])
        for source in given:
            part(
                {
                    "ClearingPattern": "Offset",
                    "StepOver": percent(stepover(options), d),
                    "StepDown": down,
                    "CutMode": "Climb" if climb else "Conventional",
                    "ExtraOffset": radial + left,
                    "StartAt": "Center",
                    "KeepToolDown": bool(linking.get("keep_down")) and kind != "pocket2d",
                },
                source,
            )
            if kind == "pocket3d":
                ramped()
            else:
                # (down and from round to round: manufacture_pocket, on the finished toolpath)
                helix = linking.get("helix_diameter")
                parts[-1]["link"] = {
                    "floors": source.get("floors") or [],
                    "cleared": source.get("cleared") or [],  # (by the bigger tool before)
                    "off": d / 2.0 + radial + left,
                    "step": stepover(options),
                    "keep": bool(linking.get("keep_down")),
                    "lift": h["feed"],
                    "top": h["top"],
                    "turn": "G3" if climb else "G2",
                    "diameter": d,
                    "ramp": {
                        "kind": linking.get("ramp", "plunge"),
                        "angle": max(0.5, min(89.0, float(linking.get("ramp_angle") or 2.0))),
                        "size": float(helix) / 2.0 if helix is not None else 0.475 * d,
                        "feed": float(speeds["ramp_feed"]),  # mm/min
                    },
                }
            # Finishing Passes: along the walls, then round the islands, each with its leads
            for wall in walls:
                for island in (False, True) if source.get("islands") else (False,):
                    part(
                        {
                            "Side": "Inside",
                            "Direction": "CCW" if climb else "CW",
                            "UseComp": True,
                            "OffsetExtra": radial + wall["extra"],
                            "StepDown": ONE_STEP if wall["full"] else down,
                            "NumPasses": wall["passes"],
                            "Stepover": wall["over"] if wall["passes"] > 1 else 0.0,
                            "processPerimeter": not island,
                            "processHoles": island,
                            "processCircles": island,
                            "HandleMultipleFeatures": "Individually",
                        },
                        source,
                        module="Profile",
                    )
                    parts[-1]["leads"] = {
                        "inside": not island,
                        "lead_in": True,
                        "lead_out": True,
                        "radius": d / 4.0,
                        "sweep": 90.0,
                        "linear": 0.0,
                        "lift": h["feed"],
                        "comp": "computer",
                        "tool_radius": d / 2.0,
                        "lead_feed": float(speeds["leadin_feed"]),
                        "register": int(t.get("number") or 1),
                        "top": h["top"],
                        "entries": [],
                        "entry_reach": d,
                    }
    elif kind == "contour2d":
        tabs = geometry["tabs"]
        for source in given:
            if source.get("open"):
                # an open sketch line: beside it, on its left as it was drawn (Machine the
                # Other Side: right); climb milling keeps the material on the tool's right
                left = not geometry.get("flip_side")
                for wall in wall_passes(options):
                    near = radial + wall["extra"]
                    if passes.get("compensation") != "off":
                        near += d / 2.0
                    count = int(wall["passes"])
                    own(
                        source,
                        {"StepDown": ONE_STEP if wall["full"] else down},
                        [near + wall["over"] * i for i in range(count - 1, -1, -1)],
                        left,
                        back=left != climb,
                    )
                    if own_leads(kind, options):
                        radius, sweep, linear = lead_values(options, d)
                        parts[-1]["leads"] = {
                            "free": "left" if climb else "right",
                            "inside": False,
                            "lead_in": bool(linking.get("lead_in")),
                            "lead_out": bool(linking.get("lead_out")),
                            "radius": radius,
                            "sweep": sweep,
                            "linear": linear,
                            "lift": h["feed"],
                            "comp": passes.get("compensation") or "computer",
                            "tool_radius": d / 2.0,
                            "lead_feed": float(speeds["leadin_feed"]),
                            "register": int(t.get("number") or 1),
                            "top": h["top"],
                        }
                    ramped()
                continue
            inside = source.get("side") == "inside"
            if geometry.get("flip_side"):
                inside = not inside
            # holding tabs and FreeCAD's lead dress-up do not go together (tabs find no contour
            # in a path with lead-ins; lead-ins put on a path with tabs retract at every tab):
            # Fission 180 adds the leads itself on the finished path (manufacture_leads, after
            # the engine), with tabs or without, the ramp down at the lead's start, and the
            # G41 / G42 of compensation in the control. FreeCAD's ramp dress-up is left for a
            # contour without leads or compensation.
            dressups = []
            if tabs.get("on"):
                dressups.append(
                    {
                        "module": "Tags",
                        "props": {
                            "Width": float(tabs["width"]),
                            "Height": float(tabs["height"]),
                            "Angle": 90.0 if tabs["shape"] == "rectangular" else 45.0,
                        },
                        "tabs": {
                            "positioning": tabs["positioning"],
                            "distance": float(tabs["distance"]),
                            "count": int(tabs["count"]),
                            # the clicked points in the setup's coordinates, and how far
                            # from the toolpath a click on the model's edge may be
                            "points": [list(xy) for xy in env.get("tab_points") or []],
                            "reach": d / 2.0 + abs(radial) + 1.0,
                        },
                    }
                )
            ours = own_leads(kind, options)
            # outside, climb milling goes clockwise around the part (spindle turning
            # clockwise); inside a pocket or hole it goes anticlockwise
            clockwise = climb != inside
            comp = passes.get("compensation") or "computer"
            leads = None
            if ours:
                radius, sweep, linear = lead_values(options, d)
                leads = {
                    "inside": inside,
                    "lead_in": bool(linking.get("lead_in")),
                    "lead_out": bool(linking.get("lead_out")),
                    "radius": radius,
                    "sweep": sweep,
                    "linear": linear,
                    "lift": h["feed"],  # (between passes the tool goes up to the Feed Height)
                    "comp": comp,
                    "tool_radius": d / 2.0,
                    "lead_feed": float(speeds["leadin_feed"]),  # mm/min
                    "register": int(t.get("number") or 1),  # D: the tool's own number
                    "top": h["top"],  # (where the material starts: a ramp begins there)
                    # Fusion's Entry positions: the clicked points (setup coordinates); each
                    # contour starts at the place nearest one within reach of it
                    "entries": [list(xy) for xy in env.get("entry_points") or []],
                    "entry_reach": d / 2.0 + abs(radial) + 2.0,
                }
                ramp_kind = linking.get("ramp", "plunge")
                if ramp_kind != "plunge":
                    helix = linking.get("helix_diameter")
                    leads["ramp"] = {
                        "kind": ramp_kind,
                        "angle": max(0.5, min(89.0, float(linking.get("ramp_angle") or 2.0))),
                        # helix: its radius; zig-zag / profile: how far it goes back and forth
                        "size": (
                            (float(helix) / 2.0 if helix is not None else 0.475 * d)
                            if ramp_kind == "helix"
                            else d
                        ),
                        "feed": float(speeds["ramp_feed"]),  # mm/min
                    }
            for wall in wall_passes(options):
                part(
                    {
                        "Side": "Inside" if inside else "Outside",
                        "Direction": "CW" if clockwise else "CCW",
                        "UseComp": passes.get("compensation") != "off",
                        "OffsetExtra": radial + wall["extra"],
                        "StepDown": ONE_STEP if wall["full"] else down,
                        "NumPasses": wall["passes"],
                        "Stepover": wall["over"] if wall["passes"] > 1 else 0.0,
                        "processPerimeter": True,
                        "processHoles": False,
                        "processCircles": False,
                        "HandleMultipleFeatures": "Individually",
                    },
                    source,
                    dressups,
                )
                if leads is not None:
                    parts[-1]["leads"] = leads
                else:
                    ramped()
    elif kind == "slot":
        for source in given:
            part(
                {"StepDown": down, "LayerMode": "Multi-pass", "CutPattern": "ZigZag"},
                source,
            )
            ramped()
    elif v_carve(kind, options):
        for source in given:
            part({"StepDown": down}, source)
            made = parts[-1]
            made["vcarve"] = {
                "bottom": made["props"]["FinalDepth"],
                "half_angle": float(t["taper_angle"]),
                "tip_radius": float(t.get("tip_diameter") or 0.0) / 2.0,
                "tool_radius": d / 2.0,
                "tolerance": max(TOLERANCE_MIN, tol),
                "stepdown": made["props"]["StepDown"] if passes.get("multiple_depths") else 0.0,
                "safe": h["feed"],
                "clearance": h["retract"],
                "feed": float(speeds["cutting_feed"]) / 60.0,  # mm/s, as the engine's paths
                "plunge": float(speeds["plunge_feed"]) / 60.0,
            }
    elif kind in ("trace", "engrave"):
        for source in given:
            if kind == "trace" and source.get("curve"):
                own(source, {"StepDown": down}, [d / 2.0], passes["sideways"] == "left")
            else:
                part({"StepDown": down}, source)
            if kind == "trace":
                ramped()
    elif kind == "chamfer2d":
        for source in given:
            if source.get("curve"):
                # a sketch's curve: its tip this far under it and beside it, so that the
                # cutting edge takes off the Chamfer Width at the curve's height
                tip = float(passes["chamfer_tip_offset"])
                lean = math.tan(math.radians(float(t["taper_angle"])))
                left = source.get("side") != "outside"  # (a closed one runs anticlockwise)
                if geometry.get("flip_side"):
                    left = not left
                own(
                    source,
                    {"StepDown": ONE_STEP},
                    [float(t.get("tip_diameter") or 0.0) / 2.0 + tip * lean],
                    left,
                    back=left != climb,
                    at=float(source["bottom"]) - float(passes["chamfer_width"]) / lean - tip,
                )
                continue
            props = {
                "Width": float(passes["chamfer_width"]),
                "ExtraDepth": float(passes["chamfer_tip_offset"]),
                "Direction": "CW" if climb else "CCW",
                "Join": "Round",
            }
            props.pop("StartDepth", None)
            part(props, source)
            for key in ("StartDepth", "FinalDepth"):  # (Deburr works its depth out itself)
                parts[-1]["props"].pop(key, None)
    elif kind == "thread":
        for source in given:
            inside = source.get("internal", True)
            size = float(source["diameter"])
            found = thread_cut(options, size, inside)
            starts = thread_mill.starts(passes)
            count = int(passes["thread_passes"])
            depths = thread_depths(options, found["depth"])
            if count > 1 and not float(passes.get("thread_stepover") or 0.0):
                # (passes of one amount each: FreeCAD's own rule, in one go)
                rounds = [(count, found["depth"])] + [(1, d_) for d_ in depths[count:]]
            else:
                rounds = [(1, d_) for d_ in depths]
            # several threads: hole by hole, each thread turned on from the one before it
            singles = source.get("singles") if starts > 1 else None
            for one in singles or [None]:
                for start in range(starts if one else 1):
                    for times, deep in rounds:
                        major, minor = thread_mill.freecad_diameters(size, deep, inside)
                        part(
                            {
                                "ThreadType": "CustomInternal" if inside else "CustomExternal",
                                "ThreadOrientation": "LeftHand" if found["left"] else "RightHand",
                                "MajorDiameter": major,
                                "MinorDiameter": minor,
                                "Pitch": found["pitch"] * starts,
                                "TPI": 0,
                                "Passes": times,
                                "Direction": "Climb" if climb else "Conventional",
                                "LeadInOut": True,
                            },
                            dict(source, base=one["base"]) if one else source,
                        )
                        # (as bore: FreeCAD goes down beside the thread at rapid speed)
                        parts[-1]["feed_below"] = {
                            "z": h["feed"],
                            "plunge": float(speeds["plunge_feed"]),  # mm/min
                            "cut": float(speeds["cutting_feed"]),
                        }
                        if start:
                            parts[-1]["turned"] = {
                                "center": list(one["center"]),
                                "angle": 360.0 * start / starts,
                            }
    elif kind in ("bore", "circular"):
        pitch = passes.get("pitch")
        pitch = float(pitch) if pitch is not None else stepdown(options)
        for source in given:
            part(
                {
                    "StepDown": max(0.05, pitch),
                    "StepOver": 100 if kind == "bore" else percent(stepover(options), d),
                    "StartSide": "Inside",
                    "CutMode": "Climb" if climb else "Conventional",
                    # (FreeCAD takes it off the hole's radius: more is a smaller hole. It adds
                    # it to the inner radius too: the engine takes that back, _helix_middle)
                    "OffsetExtra": radial,
                },
                source,
            )
            # FreeCAD's Helix goes down to the hole's top and across to the helix's start at
            # rapid speed: with stock above the hole's top (or the top of a blind hole's
            # material) that was a rapid move into material. Below the Feed Height they are
            # fed (feeds_below, after the engine), as Fusion feeds down from there
            parts[-1]["feed_below"] = {
                "z": h["feed"],
                "plunge": float(speeds["plunge_feed"]),  # mm/min
                "cut": float(speeds["cutting_feed"]),
            }
    elif kind == "drill":
        cycle = passes["cycle"]
        peck = passes.get("peck_depth")
        peck = float(peck) if peck is not None else d
        start = drill_start(h, env.get("stock"))
        if cycle == "tapping":
            # FreeCAD's Tapping (G84; G98: back to where it began). The feed is one pitch a
            # turn: Fission 180 writes it onto the cycle after the engine (tap_feeds), as FreeCAD
            # puts the tool controller's own feed there
            speed = float(speeds["spindle_speed"])
            for source in given:
                part(
                    {
                        "RetractHeight": start,
                        "SafeHeight": start,
                        "ReturnLevel": "G98",
                        "DwellEnabled": False,
                        "ExtraOffset": "None",
                    },
                    source,
                    module="Tapping",
                )
                parts[-1]["rapids_above"] = start
                parts[-1]["tap"] = {
                    "pitch": float(t["pitch"]),
                    "feed": tap_feed(speed, t["pitch"]),  # mm/min
                    "spindle": speed,
                }
            return parts
        for source in given:
            props = {
                "PeckEnabled": cycle in ("chip_breaking", "deep_drilling"),
                "chipBreakEnabled": cycle == "chip_breaking",
                "PeckDepth": max(0.05, peck),
                "DwellEnabled": cycle == "counterboring",
                # reaming: G85, the tool fed back out (FreeCAD's feedRetractEnabled)
                "feedRetractEnabled": cycle == "reaming",
                "DwellTime": float(passes.get("dwell") or 0.0),
                "RetractHeight": start,
                "SafeHeight": start,  # (FreeCAD goes down to it at rapid speed before the cycle)
                "RetractMode": "G98",
                "ExtraOffset": "Drill Tip" if passes.get("tip_through") else "None",  # no-tr
                "KeepToolDown": bool(linking.get("keep_down")),
            }
            part(props, source)
            if passes.get("tip_through"):
                parts[-1]["props"]["FinalDepth"] -= float(passes.get("break_through") or 0.0)
    elif kind == "parallel":
        for source in given:
            part(
                {
                    "BoundBox": "Stock",
                    "CutPattern": "ZigZag" if passes.get("both_ways", True) else "Line",
                    "CutPatternAngle": float(passes.get("pass_angle") or 0.0),
                    "StepOver": percent(stepover(options), d),
                    "LayerMode": "Multi-pass" if passes.get("multiple_depths") else "Single-pass",
                    "StepDown": down,
                    "DepthOffset": axial,
                    "SampleInterval": parallel_sample(d),
                    "LinearDeflection": tol,
                    "CutMode": "Climb" if climb else "Conventional",
                },
                source,
            )
            parts[-1]["wall_steps"] = parallel_sample(d)
    elif kind == "contour3d":
        for source in given:
            part(
                {
                    "Algorithm": "OCL Dropcutter",
                    "BoundBox": "Stock",
                    # (FreeCAD's default is one pass at the bottom: the whole wall at once)
                    "LayerMode": "Multi-pass" if passes.get("multiple_depths") else "Single-pass",
                    "StepDown": max(0.1, stepdown(options)),
                    "SampleInterval": waterline_sample(d),
                    "LinearDeflection": tol,
                    "CutMode": "Climb" if climb else "Conventional",
                },
                source,
            )
            parts[-1]["scan_margin"] = waterline_margin(d)
    elif kind in SURFACE_KINDS:
        for source in given:
            part({}, source)
            parts[-1]["surface"] = surface_spec(kind, options, env, source, speeds)
    else:
        raise CamError(tr("{operation} has no engine yet.", operation=info["title"]))
    if kind in REST_KINDS and kind != "pocket2d":
        for made, source in zip(parts, given):
            made["limits"] = limits_of(
                kind, options, h, speeds, source, (env.get("stock") or [None])[-1]
            )
    return parts


# 3D Contour (FreeCAD's Waterline with OpenCAMLib) finds the walls on a grid of drop-cutter
# points inside the stock's outline (measured 2026-11-13, a 60 x 40 x 12 block):
# - it finds no wall at all unless the tool can stand clear of the part all round, about one
#   tool diameter plus 1 mm outside it (a 6 mm tool: nothing with 5 mm of stock at the sides,
#   a full contour from 7 mm; 10 mm: from 11; 3 mm: from 4). Fusion's tool goes round the
#   walls whatever the stock, so the engine scans that much further for its computing only;
# - its passes stand up to one grid step off the walls, always outside (never a gouge): a
#   1 mm grid left 0.99 mm, 0.25 mm left 0.24 (0.6 s), 0.1 mm left 0.09 (2.4 s; a round boss
#   7 s). The tool's diameter / 24 (0.25 mm for a 6 mm tool), kept between 0.1 and 0.5 mm.
WATERLINE_SAMPLE = (0.1, 0.5)


DRILL_ABOVE_STOCK = 1.0  # mm: a drilling cycle starts this far over the stock it would be in


def drill_start(heights, stock=None):
    """The height a drilling cycle starts feeding from (its R plane): the Feed Height, or
    just over the stock's top when the Feed Height is inside the stock. A canned cycle goes
    down to R and from hole to hole at rapid speed: below the stock's top (a hole lower than
    the part's top, under the stock still there) that was a rapid move into material. Never
    above the Retract Height."""
    start = float(heights["feed"])
    if stock is not None and start < float(stock[5]) - EPS:
        start = min(float(stock[5]) + DRILL_ABOVE_STOCK, float(heights["retract"]))
    return start


def parallel_sample(diameter):
    """How far apart Parallel (FreeCAD's 3D Surface, a drop cutter) finds the cutter's height
    along a pass (mm). The cut goes straight from one height to the next: where the cutter
    drops over a sharp convex edge (a dish's rim) that straight line cut the corner. At d / 6
    (1 mm for a 6 mm tool) a flat or bull nose mill cut 0.09 mm into a dish's rim; at d / 12
    nothing measurable, in the same time."""
    return max(0.1, min(0.5, float(diameter) / 12.0))


def waterline_margin(diameter):
    """How far beyond the part (mm) 3D Contour's engine looks for its walls."""
    return 1.5 * float(diameter) + 2.0


def adaptive_margin(diameter):
    """How far beyond the part (mm) 3D Adaptive Clearing's engine is given stock."""
    return 0.5 * float(diameter) + 1.0


def waterline_sample(diameter):
    """3D Contour's grid step (mm): its passes stand up to this far off the walls."""
    lo, hi = WATERLINE_SAMPLE
    return max(lo, min(hi, float(diameter) / 24.0))


def tab_positions(length, positioning, distance, count):
    """How many holding tabs a contour of `length` mm gets."""
    if positioning == "count":
        return max(1, int(count))
    return max(2, int(round(float(length) / max(float(distance), 1.0))))


def describe_op(kind, options):
    """One line for the browser's tool tip."""
    t = options.get("tool")
    if not t:
        return tr("{operation}: no tool yet", operation=op_title(kind))
    f = feeds(options)
    return tr(
        "{operation} with {tool}, {speed} rpm, {feed} mm/min",
        operation=op_title(kind),
        tool=tool_title(t),
        speed=fmt(f["spindle_speed"], 0),
        feed=fmt(f["cutting_feed"], 0),
    )


# -- toolpaths: G-code text into moves -------------------------------------------------------
_WORD = re.compile(r"([A-Za-z])\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")


def strip_comment(line):
    """A G-code line without its comments ("(...)" and after ";") and without a control's
    own formulas ("[#[2000+#4120]]": their word then has no number and is left out)."""
    line = re.sub(r"\([^)]*\)", " ", line)
    while "[" in line and "]" in line:
        shorter = re.sub(r"\[[^\[\]]*\]", " ", line)
        if shorter == line:
            break
        line = shorter
    return line.split(";", 1)[0].strip()


def parse_gcode(text):
    """[(command, {letter: number}, line number)] of a G-code text: every G or M word is a
    command with the line's other words as its parameters; a line of coordinates alone
    repeats the motion before it (command "" there: the reader fills it in)."""
    return list(iter_gcode(text))


def iter_gcode(text):
    """parse_gcode's commands one at a time, for a reader that goes through them once
    (moves): the whole list is never held (about 0.5 KB a line, 52 MB for 100,000)."""
    for number, raw in enumerate(str(text).splitlines(), 1):
        line = strip_comment(raw)
        if not line or line.startswith("%"):
            continue
        words = [(m.group(1).upper(), float(m.group(2))) for m in _WORD.finditer(line)]
        params = {}
        commands = []
        for letter, value in words:
            if letter in ("G", "M"):
                code = "%s%s" % (letter, fmt(value, 1))
                commands.append(code)
            elif letter != "N":
                params[letter] = value
        if not commands and params:
            commands = [""]
        for command in commands:
            yield (command, params, number)


MOTION = ("G0", "G1", "G2", "G3")
CYCLES = ("G73", "G81", "G82", "G83", "G85", "G84", "G74")
FEED_OUT = ("G85", "G84", "G74")  # cycles that feed back out (ream; tap: the spindle reverses)


def _arc_points(p0, p1, centre, clockwise, tol=0.02):
    """Points along an arc in the XY plane from p0 to p1 about `centre` (Z goes evenly from
    p0 to p1: a helix), without p0."""
    r = math.hypot(p0[0] - centre[0], p0[1] - centre[1])
    if r < 1e-9:
        return [p1], 0.0
    a0 = math.atan2(p0[1] - centre[1], p0[0] - centre[0])
    a1 = math.atan2(p1[1] - centre[1], p1[0] - centre[0])
    sweep = a1 - a0
    if clockwise:
        if sweep >= -1e-9:
            sweep -= 2.0 * math.pi
    else:
        if sweep <= 1e-9:
            sweep += 2.0 * math.pi
    step = 2.0 * math.acos(max(-1.0, min(1.0, 1.0 - tol / r))) if r > tol else math.pi / 4.0
    step = max(step, math.radians(3.0))
    n = max(2, int(math.ceil(abs(sweep) / step)))
    out = []
    for i in range(1, n + 1):
        a = a0 + sweep * i / float(n)
        out.append(
            (
                centre[0] + r * math.cos(a),
                centre[1] + r * math.sin(a),
                p0[2] + (p1[2] - p0[2]) * i / float(n),
            )
        )
    out[-1] = tuple(p1)
    return out, math.hypot(r * sweep, p1[2] - p0[2])


def way_in(commands, start):
    """The rapid moves of a toolpath before its place is fully known (moves() leaves them out:
    "G0 Z-14.5", then "G0 X20 Y-10"), from the place `start` the tool is at before it: the
    operation before it ended there."""
    first, seen = [], set()
    for command, params, line in commands:
        first.append((command, params, line))
        if command in MOTION or command in CYCLES or command == "":
            seen |= {a for a in "XYZ" if a in params}
        if len(seen) == 3 or command in CYCLES:
            break
    return [m for m in moves(first, start=start) if m["kind"] == "rapid"]


def moves(commands, feed_scale=1.0, start=None):
    """The tool's moves of a parsed program: [{"kind": "rapid" | "cut" | "plunge" | "lead",
    "points": [(x, y, z), ...] (the first is where the move starts), "feed": mm/min (None
    for a rapid), "line": line number, "dwell": seconds, "length": mm (an arc's own length:
    its points are a polygon, a little shorter)}]. Drilling cycles (G81, G82, G83,
    G73) become the moves the machine makes. `feed_scale`: 60 for FreeCAD's own paths (their
    feeds are mm/s). Moves before the tool's place is fully known are left out.
    "lead": a cutting move that also changes height (ramps, helixes, lead-ins); "plunge":
    straight down."""
    pos = [None, None, None] if start is None else list(start)
    feed = None
    mode = None
    retract_initial = True
    cycle_z = None
    out = []

    def known(p):
        return all(c is not None for c in p)

    def add(kind, points, f, line, dwell=0.0, length=None):
        if len(points) >= 2 and all(known(p) for p in points):
            points = [tuple(p) for p in points]
            out.append(
                {
                    "kind": kind,
                    "points": points,
                    "feed": f,
                    "line": line,
                    "dwell": dwell,
                    "length": _length(points) if length is None else length,
                }
            )

    def classify(p0, p1):
        dz = p1[2] - p0[2]
        dxy = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        if abs(dz) < 1e-7:
            return "cut"
        if dxy < 1e-7:
            return "plunge" if dz < 0 else "lead"
        return "lead"

    for command, params, line in commands:
        if command == "":
            command = mode or ""
        if "F" in params and params["F"] > 0:
            feed = params["F"] * feed_scale
        if command == "G98":
            retract_initial = True
            continue
        if command == "G99":
            retract_initial = False
            continue
        if command == "G80":
            cycle_z = None
            mode = None
            continue
        if command in MOTION:
            mode = command
            target = [params.get(a, pos[i]) for i, a in enumerate("XYZ")]
            if not known(pos):
                pos = target
                continue
            if command == "G0":
                if target != pos:
                    add("rapid", [pos, target], None, line)
            elif command == "G1":
                if target != pos:
                    add(classify(pos, target), [pos, target], feed, line)
            else:
                centre = (pos[0] + params.get("I", 0.0), pos[1] + params.get("J", 0.0))
                arc, exact = _arc_points(pos, target, centre, command == "G2")
                kind = "cut" if abs(target[2] - pos[2]) < 1e-7 else "lead"
                add(kind, [tuple(pos)] + arc, feed, line, length=exact)
            pos = target
        elif command in CYCLES:
            mode = command
            x, y = params.get("X", pos[0]), params.get("Y", pos[1])
            if cycle_z is None:
                cycle_z = pos[2]
            if cycle_z is None or x is None or y is None:
                continue
            r = params.get("R", cycle_z)
            z = params.get("Z", r)
            here = [x, y, pos[2] if pos[2] is not None else cycle_z]
            if known(pos) and (pos[0] != x or pos[1] != y):
                add("rapid", [pos, here], None, line)
            if here[2] != r:
                add("rapid", [here, [x, y, r]], None, line)
            peck = params.get("Q", 0.0)
            if command in ("G83", "G73") and peck > EPS and r - z > peck:
                at = r
                while at - peck > z + EPS:
                    nxt = at - peck
                    add("plunge", [[x, y, at], [x, y, nxt]], feed, line)
                    back = r if command == "G83" else min(r, nxt + 0.5)
                    add("rapid", [[x, y, nxt], [x, y, back]], None, line)
                    add("rapid", [[x, y, back], [x, y, nxt]], None, line)
                    at = nxt
                add("plunge", [[x, y, at], [x, y, z]], feed, line)
            else:
                dwell = params.get("P", 0.0) if command in ("G82", "G84", "G74") else 0.0
                add("plunge", [[x, y, r], [x, y, z]], feed, line, dwell)
            if command in FEED_OUT:  # (reaming, tapping: fed back out to the R plane)
                add("lead", [[x, y, z], [x, y, r]], feed, line)
                bottom = r
            else:
                bottom = z
            up = cycle_z if retract_initial else r
            if up != bottom:
                add("rapid", [[x, y, bottom], [x, y, up]], None, line)
            pos = [x, y, up]
    return out


def _length(points):
    total = 0.0
    for a, b in zip(points, points[1:]):
        total += math.sqrt(sum((b[i] - a[i]) ** 2 for i in range(3)))
    return total


def path_stats(segments, rapid_rate=5000.0):
    """Lengths (mm), machining time (s) and the box of a list of moves()."""
    cut = rapid = seconds = 0.0
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    cut_lo = float("inf")
    for seg in segments:
        length = seg.get("length")
        if length is None:
            length = _length(seg["points"])
        for p in seg["points"]:
            for i in range(3):
                lo[i] = min(lo[i], p[i])
                hi[i] = max(hi[i], p[i])
        if seg["kind"] == "rapid":
            rapid += length
            seconds += 60.0 * length / max(rapid_rate, 1.0)
        else:
            cut += length
            cut_lo = min(cut_lo, min(p[2] for p in seg["points"]))
            if seg.get("feed"):
                seconds += 60.0 * length / seg["feed"]
        seconds += float(seg.get("dwell") or 0.0)
    if not segments:
        lo = hi = [0.0, 0.0, 0.0]
    return {
        "cut_length": round(cut, 3),
        "rapid_length": round(rapid, 3),
        "time_s": round(seconds, 2),
        "bounds": [round(v, 4) for v in lo + hi],
        "min_cut_z": round(cut_lo, 4) if cut_lo != float("inf") else None,
        "moves": len(segments),
    }


_F_WORD = re.compile(r"\s*F\s*[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _motions(text):
    """[(line index, command, parameters, start, end)] of the G0 - G3 lines of a toolpath's
    G-code (FreeCAD's own: one command a line), with the tool's place before and after."""
    pos = [None, None, None]
    mode = None
    out = []
    for command, params, number in parse_gcode(text):
        if command in MOTION:
            mode = command
        elif command != "" or mode is None:
            continue
        start = tuple(pos)
        for i, letter in enumerate("XYZ"):
            if letter in params:
                pos[i] = params[letter]
        out.append((number - 1, mode, params, start, tuple(pos)))
    return out


def _point_key(point, digits=3):
    return tuple(None if c is None else round(c, digits) + 0.0 for c in point)


def with_feeds(gcode, ramp=None, leadin=None, before_leads=None):
    """A toolpath's G-code with the feed rates FreeCAD's engine has no setting for written
    onto their moves; returns (the G-code, {"ramp": moves changed, "leadin": moves changed}).
    Feeds are in the G-code's own unit (FreeCAD's paths: mm/s).

    `ramp`: the Ramp Feedrate, put on every cutting move that goes down while it moves
    sideways (the turns of a helix, a ramp): for operations whose engine ramps by itself.
    `leadin`: the Lead-In Feedrate, put on the lead-in moves: the sideways cutting moves that
    start at a place `before_leads` (the same toolpath before the lead-ins were added) never
    visits. A lead-out starts on the contour and keeps the cutting feed. The move after a
    changed one gets its own feed written again."""
    lines = str(gcode).splitlines()
    counts = {"ramp": 0, "leadin": 0}
    known = None
    if leadin is not None and before_leads:
        known = set()
        for _i, command, _params, start, end in _motions(before_leads):
            if command != "G0":
                known.add(_point_key(start))
                known.add(_point_key(end))
    if ramp is None and known is None:
        return gcode, counts
    modal = None  # the feed the engine's own program has at this point
    written = None  # the feed the program has as it is written out
    for index, command, params, start, end in _motions(gcode):
        if "F" in params:
            modal = params["F"]
        if command == "G0":
            if "F" in params:
                written = params["F"]
            continue
        want = modal
        if None not in start and None not in end:
            sideways = command in ("G2", "G3") or (
                abs(end[0] - start[0]) > 1e-6 or abs(end[1] - start[1]) > 1e-6
            )
            if known is not None and sideways and _point_key(start) not in known:
                want = float(leadin)
                counts["leadin"] += 1
            elif ramp is not None and sideways and end[2] < start[2] - 1e-6:
                want = float(ramp)
                counts["ramp"] += 1
        if want is None:
            continue
        own = params.get("F")
        if (own is None and written is not None and abs(written - want) < 1e-9) or (
            own is not None and abs(own - want) < 1e-9
        ):
            written = want
            continue
        lines[index] = _F_WORD.sub("", lines[index]).rstrip() + " F%.6f" % want
        written = want
    return "\n".join(lines), counts


def time_text(seconds):
    seconds = int(round(float(seconds or 0.0)))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return "%d:%02d:%02d" % (hours, minutes, secs)
    return "%d:%02d" % (minutes, secs)


# Posts for controllers without the canned cycles G73 and G85 (Grbl, Marlin: FreeCAD's posts
# turn G81 - G83 into moves themselves, not these; Smoothieware knows G81 - G83 only;
# RepRapFirmware none): Fission 180 writes those as plain moves first (expand_cycles)
EXPAND_CYCLES_POSTS = ("grbl", "marlin", "smoothie", "rrf")
EXPANDED_CYCLES = ("G73", "G85")
CHIP_BREAK_RETRACT = 0.5  # mm a chip-breaking peck backs off (as moves() reads G73)


# Tapping: the posts that write it for their controller (G84, the feed a pitch a turn), and
# LinuxCNC, which has no G84: Fission 180 writes its rigid tapping (G33.1 Z K) instead
# (tap_to_g331). The others are refused: a tap needs the spindle and the feed kept together,
# which plain moves on a controller without it cannot do
TAP_POSTS = ("fanuc", "centroid", "linuxcnc")
TAP_REFUSED = {
    "grbl": tr("Grbl cannot tap (no spindle-synchronised feed)"),
    "marlin": tr("Marlin cannot tap (no spindle-synchronised feed)"),
    "smoothie": tr("Smoothieware cannot tap (no spindle-synchronised feed)"),
    "rrf": tr("RepRapFirmware cannot tap (no spindle-synchronised feed)"),
    # (FreeCAD 1.1.4's posts for these have no tapping of their own: they write G84 / G74 as
    # they get them, with nothing for the spindle's synchronisation, M29 or a floating
    # holder; their controllers' tapping could not be confirmed from that, 2026-12-18)
    "mach3_mach4": tr(
        "FreeCAD's Mach3 / Mach4 post has no tapping of its own and Mach3 / "
        "Mach4's G84 depends on how the machine is set up"
    ),
    "refactored_masso_g3": tr(
        "FreeCAD's Masso G3 post has no tapping of its own and Masso's "
        "G84 could not be confirmed"
    ),
}


# FreeCAD 1.1.4's posts that write millimetres only (no --inches: given it, the post stops
# with a usage message and, in this process, ends the program: argparse's SystemExit)
METRIC_ONLY_POSTS = ("marlin", "rrf")


def units_refusal(post, units):
    """Why `post` cannot write the program in `units` (None when it can)."""
    if units == "in" and post in METRIC_ONLY_POSTS:
        return tr(
            "FreeCAD's {post} post writes millimetres only (G21): pick Millimeters, or another post "
            "for inches.",
            post=post_title(post),
        )
    return None


# FreeCAD 1.1.4's posts for controllers without a tool changer, which write the tool change
# as a comment only ("( M6 T2 )"): the machine went on with the cutter it had (a 50 mm face
# mill into a 20 mm pocket). Each tool change after the first is made a stop instead.
NO_TOOL_CHANGE_POSTS = ("grbl", "marlin")
_TOOL_CHANGE_COMMENT = re.compile(r"^\s*\(\s*M0?6\s+T\s*(\d+)(?:\.0*)?\s*\)\s*$", re.IGNORECASE)


def tool_change_stops(gcode, names=None):
    """A posted program whose tool changes written as comments ("( M6 T2 )") stop the machine:
    the spindle off (M5), what to put in, M0 (wait for Cycle Start); the post's own M3 that
    follows starts the spindle again. The first tool is the one put in before the program
    starts, as on any machine. `names`: {number: "6 mm flat end mill"}."""
    out = []
    first = True
    for line in str(gcode).splitlines():
        found = _TOOL_CHANGE_COMMENT.match(line)
        if not found:
            out.append(line)
            continue
        if first:
            first = False
            out.append(line)
            continue
        number = int(found.group(1))
        what = (names or {}).get(number)
        out.append("M5")
        out.append(
            "(Tool change: put in T%d%s, then Cycle Start)"  # no-tr
            % (number, (" " + "".join(c for c in what if c not in "()")) if what else "")
        )
        out.append("M0")
    return "\n".join(out) + ("\n" if str(gcode).endswith("\n") else "")


def tap_refusal(post):
    """Why the post `post` is not given a tapping cycle (None when it is)."""
    if post in TAP_POSTS:
        return None
    return TAP_REFUSED.get(post, tr("this post processor was not checked with tapping"))


def has_tapping(gcode):
    return any(c in ("G84", "G74") for c, _p, _n in iter_gcode(gcode))


def tap_feeds(gcode, feed):
    """A tapping toolpath with the feed of its G84 / G74 cycles one pitch a turn (`feed`,
    the toolpath's own unit: FreeCAD's mm/s): FreeCAD puts the tool controller's feed there."""
    out = []
    for raw in str(gcode).splitlines():
        cmds = [c for c, _p, _n in iter_gcode(raw)]
        if any(c in ("G84", "G74") for c in cmds):
            raw = _F_WORD.sub("", raw).rstrip() + " F%.6f" % float(feed)
        out.append(raw)
    return "\n".join(out)


def feeds_below(gcode, z, plunge, cut):
    """A toolpath (FreeCAD's G-code) with no rapid move below the height `z`: a G0 that goes
    down below it, or moves there, is fed instead: straight down at `plunge` (None: left as it
    is), otherwise at `cut` (the toolpath's own feed unit)."""
    out = []
    pos = [None, None, None]
    mode = None
    for raw in str(gcode).splitlines():
        cmd = None
        params = {}
        for c, prm, _n in iter_gcode(raw):
            params = prm
            if c in MOTION or c in CYCLES:
                cmd = c
            elif c == "" and mode is not None:
                cmd = mode
        if cmd is not None:
            mode = cmd
        start = list(pos)
        for i, letter in enumerate("XYZ"):
            if letter in params and cmd in MOTION:
                pos[i] = params[letter]
        if cmd == "G0" and pos[2] is not None and pos[2] < z - 1e-9 and None not in start:
            sideways = any(abs(pos[i] - start[i]) > 1e-9 for i in range(2))
            feed = cut if sideways else plunge
            if feed is not None:
                raw = "G1 F%.6f X%.6f Y%.6f Z%.6f" % (feed, pos[0], pos[1], pos[2])
                mode = "G1"
        out.append(raw)
    return "\n".join(out)


def turn_path(gcode, center, angle):
    """A toolpath (FreeCAD's G-code: G0 to G3, arcs in the XY plane) turned by `angle` degrees
    round `center`: the second thread of a double one starts half a turn on."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    out = []
    pos = [None, None]
    for raw in str(gcode).splitlines():
        for cmd, params, _n in iter_gcode(raw):
            if cmd not in MOTION or not any(k in params for k in "XYIJ"):
                break
            pos = [params.get("X", pos[0]), params.get("Y", pos[1])]
            if None in pos:
                break
            dx, dy = pos[0] - center[0], pos[1] - center[1]
            words = [cmd]
            words.append("X%.6f" % (center[0] + c * dx - s * dy))
            words.append("Y%.6f" % (center[1] + s * dx + c * dy))
            if "Z" in params:
                words.append("Z%.6f" % params["Z"])
            if cmd in ("G2", "G3"):
                i, j = params.get("I", 0.0), params.get("J", 0.0)
                words.append("I%.6f J%.6f" % (c * i - s * j, s * i + c * j))
                if "K" in params:
                    words.append("K%.6f" % params["K"])
            if "F" in params:
                words.append("F%.6f" % params["F"])
            raw = " ".join(words)
        out.append(raw)
    return "\n".join(out)


def lift_rapids(gcode, z):
    """A toolpath (FreeCAD's G-code) whose rapid moves (G0) that end below the height `z` end
    at `z` instead. FreeCAD's Tapping goes to 3 mm over the hole's top at rapid speed, whatever
    its Safe Height: under stock still there (a hole lower than the part's top) that was a
    rapid move into material; the tapping cycle itself starts at its R plane."""
    out = []
    for raw in str(gcode).splitlines():
        cmd = None
        params = {}
        for c, prm, _n in iter_gcode(raw):
            params = prm
            if c in MOTION or c in CYCLES:
                cmd = c
        if cmd == "G0" and "Z" in params and params["Z"] < z - 1e-9:
            raw = re.sub(r"Z\s*-?[\d.]+(?:[eE][-+]?\d+)?", "Z%.6f" % z, raw, count=1)
        out.append(raw)
    return "\n".join(out)


WALL_SLOPE = 4.0  # a move between two samples this steep (dz / dxy) is a wall's edge
WALL_JUMP = 2.0  # ... or this many times steeper than the moves before and after it


def wall_steps(gcode, sample):
    """Parallel's toolpath (FreeCAD's 3D Surface, a drop cutter) with no straight cut across a
    wall's edge. The cutter's height is found every `sample` mm and the cut goes straight from
    one to the next: where a wall lies between them (a pocket's edge, a step) that straight
    line went down (or up) through the top of the wall, up to the wall's whole height deep. A
    cut between two samples that is very steep, or much steeper than the cuts before and after
    it (a smooth slope changes gently), now stays at the higher of its two heights: across
    first and then straight down, or straight up first and then across. Longer cuts (FreeCAD
    joins the samples of a flat slope into one) are left as they are."""
    lines = str(gcode).splitlines()
    pos = [None, None, None]
    mode = None
    moves = []  # (line index, start, end, feed) of each G1
    for index, raw in enumerate(lines):
        cmd = None
        params = {}
        for c, prm, _n in iter_gcode(raw):
            params = prm
            if c in MOTION or c in CYCLES:
                cmd = c
            elif c == "" and mode is not None:
                cmd = mode
        if cmd is not None:
            mode = cmd
        start = list(pos)
        for i, letter in enumerate("XYZ"):
            if letter in params and cmd in MOTION:
                pos[i] = params[letter]
        if cmd == "G1" and None not in start and None not in pos:
            moves.append((index, start, list(pos), params.get("F")))
        elif cmd is not None:
            moves.append(None)  # (anything else breaks a run of cuts)

    def slope(m):
        if m is None:
            return None
        dxy = math.hypot(m[2][0] - m[1][0], m[2][1] - m[1][1])
        dz = abs(m[2][2] - m[1][2])
        if dxy < 1e-9:
            return None
        return dz / dxy, dxy, dz

    reach = 1.5 * float(sample)
    replace = {}
    for k, m in enumerate(moves):
        here = slope(m)
        if here is None:
            continue
        steep, dxy, dz = here
        if dxy > reach or dz < 0.01:
            continue
        near = [slope(moves[j]) for j in (k - 1, k + 1) if 0 <= j < len(moves)]
        near = [n[0] for n in near if n is not None]
        if steep < WALL_SLOPE and not (steep > 0.3 and steep > WALL_JUMP * max(near or [0.0])):
            continue
        index, a, b, feed = m
        f = (" F%.6f" % feed) if feed is not None else ""
        if b[2] < a[2]:  # down: across at the start's height, then down
            corner = (b[0], b[1], a[2])
        else:  # up: up first, then across
            corner = (a[0], a[1], b[2])
        replace[index] = [
            "G1%s X%.6f Y%.6f Z%.6f" % (f, corner[0], corner[1], corner[2]),
            "G1%s X%.6f Y%.6f Z%.6f" % (f, b[0], b[1], b[2]),
        ]
    if not replace:
        return str(gcode)
    out = []
    for index, raw in enumerate(lines):
        out.extend(replace.get(index, [raw]))
    return "\n".join(out)


def tap_pitch_feeds(gcode, pitch):
    """A tapping toolpath for FreeCAD's Fanuc post, which multiplies the F of a G84 by the
    spindle speed itself (it takes F as the pitch): F is the pitch (mm) there."""
    return tap_feeds(gcode, pitch)


def fix_g331(text, pitches):
    """A posted LinuxCNC program's G33.1 lines with their pitch (K): FreeCAD's post leaves
    the K word out. `pitches`: the pitch of each G33.1 line in order, in the program's units."""
    out = []
    i = 0
    for line in str(text).splitlines():
        words = strip_comment(line).split()
        if "G33.1" in words:
            if i < len(pitches) and not any(w.startswith("K") for w in words):
                line = line.rstrip() + " K%.4f" % float(pitches[i])
            i += 1
        out.append(line)
    return "\n".join(out) + ("\n" if str(text).endswith("\n") else "")


def tap_to_g331(gcode, pitch):
    """A tapping toolpath for LinuxCNC (no G84): each hole as G0 to it at the height the tool
    is at, G0 down to the R plane, G33.1 Z<bottom> K<pitch> (LinuxCNC's rigid tapping: in and
    back out with the spindle, to where it began), and G0 up to the height before the cycle
    (G98) or R (G99)."""
    out = []
    pos = [None, None, None]
    initial = None
    retract_initial = True
    mode = None
    for raw in str(gcode).splitlines():
        cmd = None
        params = {}
        for c, prm, _n in iter_gcode(raw):
            params = prm
            if c in MOTION or c in CYCLES or c in ("G80", "G98", "G99"):
                cmd = c
            elif c == "" and mode is not None:
                cmd = mode
        if cmd == "G98":
            retract_initial = True
        elif cmd == "G99":
            retract_initial = False
        if cmd in ("G84", "G74"):
            mode = cmd
            x, y = params.get("X", pos[0]), params.get("Y", pos[1])
            if initial is None:
                initial = pos[2]
            r = params.get("R", initial)
            zb = params.get("Z", r)
            at = pos[2] if pos[2] is not None else r
            out.append("G0 X%.6f Y%.6f Z%.6f" % (x, y, at))
            if abs(at - r) > 1e-9:
                out.append("G0 X%.6f Y%.6f Z%.6f" % (x, y, r))
            out.append("G33.1 Z%.6f K%.6f" % (zb, float(pitch)))
            up = initial if retract_initial and initial is not None else r
            if abs(up - r) > 1e-9:
                out.append("G0 X%.6f Y%.6f Z%.6f" % (x, y, up))
            pos = [x, y, up]
            continue
        if cmd == "G80":
            initial = None
            if mode in ("G84", "G74"):
                mode = None
                continue
            mode = None
        elif cmd is not None and cmd not in ("G98", "G99"):
            mode = cmd
        for i, letter in enumerate("XYZ"):
            if letter in params and cmd not in CYCLES:
                pos[i] = params[letter]
        out.append(raw)
    return "\n".join(out)


def expand_cycles(gcode, which=EXPANDED_CYCLES):
    """A toolpath (FreeCAD's G-code, one command a line) with the drilling cycles `which`
    written as the G0 / G1 moves the machine would make: to the hole at the height the tool
    is at, down to the R plane at rapid speed, then G85 (reaming) fed to the bottom and fed
    back out to R, G73 (chip breaking) fed down a peck (Q) at a time backing off
    CHIP_BREAK_RETRACT between; then up to the height before the cycle (G98) or R (G99)."""
    out = []
    pos = [None, None, None]
    initial = None
    retract_initial = True
    mode = None
    feed = None
    for raw in str(gcode).splitlines():
        found = list(iter_gcode(raw))
        cmd = None
        params = {}
        for c, prm, _n in found:
            params = prm
            if c in MOTION or c in CYCLES or c in ("G80", "G98", "G99"):
                cmd = c
            elif c == "" and mode is not None:
                cmd = mode
        if "F" in params and params["F"] > 0:
            feed = params["F"]
        if cmd == "G98":
            retract_initial = True
        elif cmd == "G99":
            retract_initial = False
        if cmd in which:
            mode = cmd
            x, y = params.get("X", pos[0]), params.get("Y", pos[1])
            if initial is None:
                initial = pos[2]
            r = params.get("R", initial)
            zb = params.get("Z", r)
            f = feed or 1.0
            at = pos[2] if pos[2] is not None else r
            out.append("G0 X%.6f Y%.6f Z%.6f" % (x, y, at))
            if abs(at - r) > 1e-9:
                out.append("G0 X%.6f Y%.6f Z%.6f" % (x, y, r))
            if cmd == "G85":
                out.append("G1 F%.6f X%.6f Y%.6f Z%.6f" % (f, x, y, zb))
                out.append("G1 F%.6f X%.6f Y%.6f Z%.6f" % (f, x, y, r))
            else:
                q = float(params.get("Q") or 0.0)
                z = r
                while True:
                    nxt = zb if q <= EPS else max(z - q, zb)
                    out.append("G1 F%.6f X%.6f Y%.6f Z%.6f" % (f, x, y, nxt))
                    if nxt <= zb + 1e-9:
                        break
                    back = min(r, nxt + CHIP_BREAK_RETRACT)
                    out.append("G0 X%.6f Y%.6f Z%.6f" % (x, y, back))
                    z = nxt
                out.append("G0 X%.6f Y%.6f Z%.6f" % (x, y, r))
            up = initial if retract_initial and initial is not None else r
            if abs(up - r) > 1e-9:
                out.append("G0 X%.6f Y%.6f Z%.6f" % (x, y, up))
            pos = [x, y, up]
            continue
        if cmd == "G80":
            initial = None
            if mode in which:
                mode = None
                continue
            mode = None
        elif cmd is not None and cmd not in ("G98", "G99"):
            mode = cmd
            if cmd in CYCLES:
                initial = pos[2] if initial is None else initial
        for i, letter in enumerate("XYZ"):
            if letter in params and cmd not in CYCLES:
                pos[i] = params[letter]
        out.append(raw)
    return "\n".join(out)


def with_clearance(gcode, clearance, retract):
    """An operation's toolpath (FreeCAD's own G-code) starting and ending at the Clearance
    Height (FreeCAD only knows one travel height: Fusion's Retract Height)."""
    lines = [ln for ln in str(gcode).splitlines() if ln.strip()]
    if not lines:
        return ""
    if clearance > retract + EPS:
        lines = ["G0 Z%.6f" % clearance] + lines + ["G0 Z%.6f" % clearance]
    return "\n".join(lines) + "\n"


# -- post processors and the G-code checker --------------------------------------------------
# FreeCAD's post processor -> (name shown, file extension, what it is for)
POSTS = {
    "grbl": (
        "Grbl",
        ".nc",
        tr("Hobby routers and mills running Grbl (Shapeoko, X-Carve, 3018...)"),
    ),
    "linuxcnc": ("LinuxCNC (EMC2)", ".ngc", tr("Machines controlled by LinuxCNC")),
    "mach3_mach4": (tr("Mach3 / Mach4 Mill"), ".tap", tr("Machines controlled by Mach3 or Mach4")),
    "fanuc": ("Fanuc", ".nc", tr("Fanuc-style industrial controls (also Haas-like dialects)")),
    "marlin": ("Marlin", ".gcode", tr("3D-printer boards used as routers (Marlin firmware)")),
    "centroid": ("Centroid", ".nc", tr("Centroid CNC controls")),
    "smoothie": ("Smoothieware", ".gcode", tr("Smoothieboard controllers")),
    "rrf": (tr("RepRapFirmware (Duet)"), ".gcode", tr("Duet boards running RepRapFirmware")),
    "refactored_masso_g3": ("Masso G3", ".nc", tr("Masso G3 controllers")),
}
# FreeCAD 1.1.4's other post processors and why Fission 180 does not offer them (each was run
# on a contour and a drilling operation, 2026-11-11: docs/fission180/parity/manufacture.md)
POSTS_LEFT_OUT = {
    "heidenhain": tr("fails in FreeCAD 1.1.4 itself (it looks for an operation type that is gone)"),
    "dynapath": tr("writes an empty program"),
    "generic": tr("writes an empty program"),
    "snapmaker": tr("ends FreeCAD without writing a program"),
    "opensbp": tr("refuses any program with more than one tool"),
    "uccnc": tr("never states the units (G20 / G21)"),
    "estlcam": tr("never states the units (G20 / G21)"),
}
DEFAULT_POST = "grbl"
POST_UNITS = (("mm", tr("Millimeters (G21)")), ("in", tr("Inches (G20)")))


def post_title(name):
    return POSTS.get(name, (name, ".nc", ""))[0]


NC_DEFAULTS = {
    "name": "1001",  # Name / number: the program's number, and the file's name by default
    "comment": "",
    "post": "grbl",
    "units": "mm",
    "folder": "",  # the output folder
    "file": "",  # the file's name ("": from the name and the post's extension)
    "retract": "clearance",  # Safe Retracts (manufacture_post.SAFE_RETRACTS)
    "split": "none",  # Split File: "tool" makes a file for each tool
    "operations": [],  # the operations' object names, in any order (posted in browser order)
}


def nc_options(given=None):
    """An NC Program's settings (Fusion's NC Program dialog), complete and checked."""
    out = merge(NC_DEFAULTS, given or {})
    out["name"] = str(out["name"] or "").strip()
    if not out["name"]:
        raise CamError(tr("Give the NC program a name or number."))
    if out["post"] not in POSTS:
        raise CamError(
            tr(
                "Unknown post processor {name}.",
                name="%r" % (out["post"],),
            )
        )
    if out["units"] not in ("mm", "in"):
        raise CamError(tr("The unit is mm or in."))
    refused = units_refusal(out["post"], out["units"])
    if refused:
        raise CamError(refused)
    from . import manufacture_post

    refused = manufacture_post.retract_refusal(out["post"], out["retract"])
    if refused:
        raise CamError(refused)
    if out["split"] not in [k for k, _t in manufacture_post.SPLITS]:
        raise CamError(tr("Split File is none or tool."))
    out["operations"] = [str(n) for n in out.get("operations") or []]
    out["file"] = str(out.get("file") or "").strip()
    out["folder"] = str(out.get("folder") or "").strip()
    return out


def nc_file_name(options):
    """The file an NC Program writes: its File name, or its name with the post's extension."""
    if options.get("file"):
        name = re.sub(r"[\\/:*?\"<>|]+", "_", options["file"]).strip()
        if name:
            return name if "." in name else name + POSTS.get(options["post"], ("", ".nc", ""))[1]
    return post_file_name(options["name"], options["post"])


def post_file_name(program, post):
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", str(program or "1001")).strip("_") or "1001"
    return safe + POSTS.get(post, ("", ".nc", ""))[1]


def post_args(post, units="mm", comments=True, line_numbers=False):
    """The arguments FreeCAD's post processor gets."""
    args = ["--no-show-editor"]
    if units == "in":
        args.append("--inches")
    if not comments and post not in ("heidenhain", "opensbp"):
        args.append("--no-comments")
    if line_numbers and post not in ("opensbp",):
        args.append("--line-numbers")
    return " ".join(args)


def check_gcode(text, expect=None):
    """Read a posted program the way a controller would and look for what would hurt:
    {"problems": [sentences], "notes": [...], "units", "min_z", "max_z", "bounds" (x, y of
    every move), "lines", "tools", "spindle_line", "ended"}.

    `expect`: {"units": "mm" | "in", "min_z": the lowest height any move may reach,
    "safe_z": sideways rapids must be at or above it, "bounds": [xmin, ymin, xmax, ymax]
    the moves must stay in, "stay_down": True when an operation keeps the tool down between
    cuts (such rapids are then a note, not a problem)} (all in the program's units; each
    optional). Moves in the machine's own coordinates (G28, G53) and by an amount (G91) are
    not followed. Cutter compensation (G41 / G42) must be turned on with a D register on a
    straight move, never cross a rapid move, a drilling cycle or a tool change, and be turned
    off (G40) on a straight move (manufacture_leads.check_comp)."""
    expect = expect or {}
    tol = 1e-3
    problems, notes = [], []
    units = None
    units_line = None
    spindle = False
    spindle_speed = 0.0
    spindle_line = None
    feed = None
    pos = {"X": None, "Y": None, "Z": None}
    lo = {"X": None, "Y": None, "Z": None}
    hi = {"X": None, "Y": None, "Z": None}
    mode = None
    first_move = None
    tools = []
    ended = False
    stopped = True
    turning = None  # "forward" (M3), "reverse" (M4), None: not known (rigid tapping, M29)
    cycle_r = None
    flagged = set()

    def say(key, text_):
        if key not in flagged:
            flagged.add(key)
            problems.append(text_)

    def reach(axis, value):
        lo[axis] = value if lo[axis] is None else min(lo[axis], value)
        hi[axis] = value if hi[axis] is None else max(hi[axis], value)

    absolute = True
    lines = []
    for command, params, line in parse_gcode(text):
        if lines and lines[-1][0] == line:
            lines[-1][1].append(command)
        else:
            lines.append((line, [command], params))
    from . import manufacture_leads  # (cutter compensation: G41 / G42 on, G40 off)

    for text_ in manufacture_leads.check_comp(lines):
        problems.append(text_)
        flagged.add(text_)
    for line, codes, params in lines:
        if "S" in params:
            spindle_speed = params["S"]
        if "F" in params and params["F"] > 0:
            feed = params["F"]
        if "G20" in codes or "G21" in codes:
            units = "in" if "G20" in codes else "mm"
            units_line = line
        if "G90" in codes:
            absolute = True
        if "G91" in codes:
            absolute = False
        if "M3" in codes or "M4" in codes:
            turning = "forward" if "M3" in codes else "reverse"
            spindle = spindle_speed > 0
            stopped = False
            if spindle and spindle_line is None:
                spindle_line = line
            if not spindle:
                say("s0", tr("Line {line} turns the spindle on without a speed (S).", line=line))
        if "M29" in codes and spindle_speed > 0:
            # (Fanuc's rigid tapping: the spindle turns with the tap's feed from here, the
            # way the cycle says: G84 forward, G74 reversed)
            turning = None
            spindle = True
            stopped = False
            if spindle_line is None:
                spindle_line = line
        if "M5" in codes:
            spindle = False
            stopped = True
        if "M6" in codes and "T" in params:
            tools.append(int(params["T"]))
        if "M2" in codes or "M30" in codes:
            ended = True
        if "G80" in codes:
            mode = None
            cycle_r = None
        if "G33.1" in codes:  # (LinuxCNC's rigid tapping: in and back out where it began)
            if not spindle:
                say(
                    "spindle",
                    tr(
                        "Line {line} taps before the spindle is turned on (M3 with a speed).",
                        line=line,
                    ),
                )
            if "K" not in params or params["K"] <= 0:
                say(
                    "g331k",
                    tr("Line {line} taps (G33.1) without the thread's pitch (K).", line=line),
                )
            if "Z" in params:
                reach("Z", params["Z"])
            continue
        command = None
        for code in codes:
            if code in MOTION or code in CYCLES:
                command = code
        if command is None and codes == [""]:
            command = mode
        if command in ("G84", "G74") and turning is not None:
            want = "forward" if command == "G84" else "reverse"
            if turning != want:
                say(
                    "taphand",
                    (
                        tr(
                            "Line {line} taps right hand (G84) with the spindle turning reverse (M4): "
                            "the tap would be driven the wrong way.",
                            line=line,
                        )
                        if command == "G84"
                        else tr(
                            "Line {line} taps left hand (G74) with the spindle turning forward (M3): "
                            "the tap would be driven the wrong way.",
                            line=line,
                        )
                    ),
                )
        if command in ("G84", "G74") and spindle_speed > 0 and feed:
            # a tap goes one pitch a turn: the feed over the spindle speed is the pitch
            turn = feed / spindle_speed
            least, most = (0.1, 7.0) if units != "in" else (0.004, 0.28)
            if not least <= turn <= most:
                say(
                    "tapfeed",
                    tr(
                        "Line {line} taps at F{feed} with the spindle at {speed} rpm: {turn} a turn is no tap's "
                        "pitch (the feed must be the pitch times the spindle speed).",
                        line=line,
                        feed=fmt(feed),
                        speed=fmt(spindle_speed, 0),
                        turn=fmt(turn, 4),
                    ),
                )
        if command is None:
            continue
        mode = command
        is_cycle = command in CYCLES
        axes = [a for a in "XYZ" if a in params]
        if not axes:
            continue  # (a motion word alone only sets the mode: "G53 G00 G17")
        if "G28" in codes or "G30" in codes or "G53" in codes or not absolute:
            # a move in the machine's own coordinates (home, tool change) or by an amount:
            # where the tool is afterwards is not known here (a home move goes up, away)
            for axis in axes:
                pos[axis] = None
            continue
        if first_move is None:
            first_move = line
            if units is None:
                say(
                    "units",
                    tr("Line {line} moves before the units are set (G20 or G21).", line=line),
                )
        target = {a: params.get(a, pos[a]) for a in "XYZ"}
        cutting = command in ("G1", "G2", "G3") or is_cycle
        if cutting and not spindle:
            say(
                "spindle",
                tr(
                    "Line {line} cuts before the spindle is turned on (M3 with a speed).", line=line
                ),
            )
        if cutting and feed is None:
            say("feed", tr("Line {line} cuts before a feedrate (F) is set.", line=line))
        if is_cycle:
            cycle_r = params.get("R", cycle_r)
            z_low = params.get("Z", pos["Z"])
            target["Z"] = cycle_r if cycle_r is not None else pos["Z"]
            if z_low is not None:
                reach("Z", z_low)
        sideways = any(
            target[a] is not None and pos[a] is not None and abs(target[a] - pos[a]) > tol
            for a in "XY"
        )
        safe_z = expect.get("safe_z")
        if command == "G0" and sideways and safe_z is not None:
            heights = [v for v in (pos["Z"], target["Z"]) if v is not None]
            z_here = min(heights) if heights else None
            if z_here is not None and z_here < safe_z - tol:
                text_ = tr(
                    "Line {line} moves sideways at rapid speed at Z {z}, below the top of the stock "
                    "({top}).",
                    line=line,
                    z=fmt(z_here),
                    top=fmt(safe_z),
                )
                if expect.get("stay_down"):
                    if "rapid" not in flagged:
                        flagged.add("rapid")
                        notes.append(
                            tjoin(
                                " ",
                                [
                                    text_,
                                    tr("(Keep Tool Down is on: it crosses what is already cut.)"),
                                ],
                            )
                        )
                else:
                    say("rapid", text_)
        for axis in "XYZ":
            if target[axis] is not None:
                reach(axis, target[axis])
        pos = target
    if first_move is None:
        problems.append(tr("The program has no moves."))
    want = expect.get("units")
    if want and units and units != want:
        problems.append(
            tr("The program is in {units} but {wanted} was asked for.", units=units, wanted=want)
        )
    if units_line and first_move and units_line > first_move:
        say(
            "units",
            tr(
                "The units (line {line}) are set after the first move (line {first}).",
                line=units_line,
                first=first_move,
            ),
        )
    min_z = expect.get("min_z")
    if min_z is not None and lo["Z"] is not None and lo["Z"] < min_z - tol:
        problems.append(
            tr(
                "The program goes down to Z {z}, below the lowest height asked for ({lowest}).",
                z=fmt(lo["Z"]),
                lowest=fmt(min_z),
            )
        )
    bounds = expect.get("bounds")
    if bounds and lo["X"] is not None and lo["Y"] is not None:
        if (
            lo["X"] < bounds[0] - tol
            or lo["Y"] < bounds[1] - tol
            or hi["X"] > bounds[2] + tol
            or hi["Y"] > bounds[3] + tol
        ):
            problems.append(
                tr(
                    "The program moves outside the area asked for: X {x_from} to {x_to}, Y {y_from} to {y_to}.",
                    x_from=fmt(lo["X"]),
                    x_to=fmt(hi["X"]),
                    y_from=fmt(lo["Y"]),
                    y_to=fmt(hi["Y"]),
                )
            )
    if not stopped:
        problems.append(tr("The spindle is never stopped (M5) at the end."))
    if not ended:
        notes.append(tr("The program has no end word (M2 or M30); some controllers want one."))
    return {
        "problems": problems,
        "notes": notes,
        "units": units,
        "min_z": lo["Z"],
        "max_z": hi["Z"],
        "bounds": [lo["X"], lo["Y"], hi["X"], hi["Y"]],
        "lines": len(str(text).splitlines()),
        "tools": tools,
        "spindle_line": spindle_line,
        "ended": ended,
    }


# -- the setup sheet -------------------------------------------------------------------------
def setup_sheet_html(data):
    """Fusion's Setup Sheet as one HTML page. `data`: {"design", "setup", "program",
    "comment", "wcs", "stock": [dx, dy, dz], "model": [dx, dy, dz], "units", "tools": [{
    "number", "name", "type", "diameter", "flute_length", "flutes"}], "operations": [{"label",
    "strategy", "tool", "spindle", "feed", "plunge", "stepdown", "stepover", "min_z", "max_z",
    "cut_length", "rapid_length", "time_s", "state"}]}."""

    def e(value):
        return html.escape(str(shown(value) if value is not None else ""))

    def n(value, digits=2):
        return e(fmt(value, digits)) if value is not None else ""

    total = sum(float(o.get("time_s") or 0.0) for o in data.get("operations", []))
    cut = sum(float(o.get("cut_length") or 0.0) for o in data.get("operations", []))
    rows = []
    for i, op in enumerate(data.get("operations", []), 1):
        rows.append(
            "<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td>"
            "<td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
            % (
                i,
                e(op.get("label")),
                e(op.get("strategy")),
                e(op.get("tool")),
                n(op.get("spindle"), 0),
                n(op.get("feed"), 0),
                n(op.get("plunge"), 0),
                n(op.get("stepdown")),
                n(op.get("stepover")),
                n(op.get("min_z")),
                e(time_text(op.get("time_s"))),
                e(op.get("state") or ""),
            )
        )
    tools = []
    for t in data.get("tools", []):
        tools.append(
            "<tr><td>T%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>"
            % (
                e(t.get("number")),
                e(t.get("name")),
                e(t.get("type")),
                n(t.get("diameter"), 3),
                n(t.get("flute_length"), 3),
                e(t.get("flutes")),
            )
        )
    stock = data.get("stock") or [0, 0, 0]
    model = data.get("model") or [0, 0, 0]

    def head(*titles):
        return "".join("<th>%s</th>" % e(title) for title in titles)

    return """<!DOCTYPE html>
<html%(direction)s><head><meta charset="utf-8"><title>%(tab)s</title>
<style>
body { font-family: sans-serif; margin: 24px; color: #222; }
h1 { font-size: 20px; } h2 { font-size: 15px; margin-top: 22px; }
table { border-collapse: collapse; width: 100%%; font-size: 12px; }
th, td { border: 1px solid #bbb; padding: 4px 6px; text-align: %(side)s; }
th { background: #eee; }
.note { border: 1px solid #c80; background: #fff6e0; padding: 8px; font-size: 12px; }
</style></head><body>
<h1>%(title)s</h1>
<table id="job">
<tr>%(h_design)s<td>%(design)s</td>%(h_program)s<td>%(program)s</td></tr>
<tr>%(h_comment)s<td>%(comment)s</td>%(h_units)s<td>%(units)s</td></tr>
<tr>%(h_wcs)s<td>%(wcs)s</td>%(h_count)s<td>%(count)d</td></tr>
<tr>%(h_stock)s<td>%(stock)s</td>%(h_model)s<td>%(model)s</td></tr>
<tr>%(h_time)s<td>%(time)s</td>%(h_cut)s<td>%(cut)s mm</td></tr>
</table>
<h2>%(tools_title)s</h2>
<table id="tools"><tr>%(tools_head)s</tr>
%(tools)s
</table>
<h2>%(rows_title)s</h2>
<table id="operations"><tr>%(rows_head)s</tr>
%(rows)s
</table>
<p class="note">%(note)s</p>
</body></html>
""" % {
        "direction": ' dir="rtl"' if right_to_left() else "",
        "side": "right" if right_to_left() else "left",
        "tab": e(tr("Setup Sheet - {setup}", setup=data.get("setup") or "")),
        "title": e(tr("Setup Sheet: {setup}", setup=data.get("setup") or "")),
        "h_design": head(tr("Design")),
        "h_program": head(tr("Program")),
        "h_comment": head(tr("Comment")),
        "h_units": head(tr("Units")),
        "h_wcs": head(tr("Work coordinate system")),
        "h_count": head(tr("Operations")),
        "h_stock": head(tr("Stock (X x Y x Z)")),
        "h_model": head(tr("Part (X x Y x Z)")),
        "h_time": head(tr("Machining time")),
        "h_cut": head(tr("Cutting distance")),
        "tools_title": e(tr("Tools")),
        "tools_head": head(
            tr("Number"),
            tr("Name"),
            tr("Type"),
            tr("Diameter (mm)"),
            tr("Flute length (mm)"),
            tr("Flutes"),
        ),
        "rows_title": e(tr("Operations")),
        "rows_head": head(
            "#",
            tr("Operation", about="one step of machining"),
            tr("Strategy"),
            tr("Tool"),
            tr("Spindle (rpm)"),
            tr("Feed (mm/min)"),
            tr("Plunge (mm/min)"),
            tr("Stepdown (mm)"),
            tr("Stepover (mm)"),
            tr("Lowest Z (mm)"),
            tr("Time"),
            tr("State"),
        ),
        "design": e(data.get("design")),
        "program": e(data.get("program")),
        "comment": e(data.get("comment")),
        "units": e(data.get("units") or "mm"),
        "wcs": e(data.get("wcs") or ""),
        "count": len(data.get("operations", [])),
        "stock": " x ".join(fmt(v, 2) for v in stock) + " mm",
        "model": " x ".join(fmt(v, 2) for v in model) + " mm",
        "time": e(time_text(total)),
        "cut": e(fmt(cut, 0)),
        "tools": "\n".join(tools),
        "rows": "\n".join(rows),
        "note": e(SAFETY_NOTE),
    }


# -- the browser's tree ------------------------------------------------------------------------
STATE_TEXT = {
    "valid": tr("The toolpath is up to date"),
    "stale": tr(
        "Needs regenerating: the design, the setup or the operation changed (right-click: "
        "Generate)"
    ),
    "empty": tr("No toolpath yet (right-click: Generate)"),
    "error": tr("The toolpath could not be made"),
    "suppressed": tr("Suppressed: left out of Generate, Simulate and Post Process"),
    "running": tr("Generating the toolpath..."),
}


def kept_text(text):
    """An error or warning kept with a toolpath (its English), sentence by sentence as the window's
    language has it."""
    lead = "The toolpath could not be made: "  # no-tr (what the kept text starts with)
    if not isinstance(text, str) or not text:
        return text
    if text.startswith(lead):
        reason, more, said = text[len(lead) :].rstrip(".").partition(" (FreeCAD says: ")  # no-tr
        out = tr("The toolpath could not be made: {reason}", reason=known_text(reason))
        if more:
            out = tjoin(" ", [out, tr("(FreeCAD says: {messages})", messages=said[:-1])])
        return out + "."
    parts = re.split(r"(?<=[.)]) ", text)
    out = []
    at = 0
    while at < len(parts):
        for end in range(at + 1, len(parts) + 1):
            piece = " ".join(parts[at:end])
            found = known_text(piece)
            if found is not piece:
                break
        else:
            found, end = parts[at], at + 1
        out.append(found)
        at = end
    return tjoin(" ", out)


STATE_STATUS = {
    "valid": "ok",
    "stale": "warning",
    "empty": "warning",
    "error": "error",
    "suppressed": "suppressed",
    "running": "warning",
}
MENUS = {
    "sim_cam_setup": [
        tr("Edit"),
        tr("Generate"),
        "-",
        tr("Simulate"),
        tr("Post Process"),
        tr("Setup Sheet"),
        "-",
        tr("New from Template..."),
        tr("Suppress"),
        tr("Duplicate"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "sim_cam_op": [
        tr("Edit"),
        tr("Generate"),
        "-",
        tr("Simulate"),
        tr("Post Process"),
        "-",
        tr("Save as Template..."),
        tr("Suppress"),
        tr("Duplicate"),
        tr("Move Up"),
        tr("Move Down"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "sim_cam_setups": [tr("New Setup"), "-", tr("Generate All")],
    "sim_cam_program": [
        tr("Edit"),
        tr("Post", about="write the program for the machine"),
        "-",
        tr("Rename"),
        tr("Delete"),
    ],
    "sim_cam_programs": [tr("New NC Program")],
    "sim_cam_document": [tr("Rename")],
    "sim_cam_model": [],
    "sim_cam_body": ["Show/Hide"],
    "sim_cam_sketch": ["Show/Hide"],
}


def menu_for(node):
    entries = list(MENUS.get(node.get("kind"), []))
    if node.get("suppressed"):
        entries = [tr("Unsuppress") if e == "Suppress" else e for e in entries]
    return entries


def tree_nodes(
    doc_label,
    units,
    setups,
    views=(),
    node=None,
    folder=None,
    named_views=(),
    programs=(),
    model_bodies=(),
    sketches=(),
):
    """The MANUFACTURE browser: Document Settings, Named Views, then Setups with their
    operations in order. `setups`: [{"name", "label", "suppressed", "state", "tip",
    "operations": [{"name", "label", "kind", "state", "tip", "tool_number"}]}]; `node`:
    browser_core._node (passed in: this module imports nothing of the browser), `folder` its
    _folder. `model_bodies`, `sketches`: [{"name", "label", "visible"}], Fusion's Models: each
    with its eye (a sketch the design used is hidden there: shown here to pick its curves)."""
    settings = node(
        "settings",
        tr("Document Settings"),
        "tl_settings",
        "settings",
        children=[
            node(
                "settings:units",
                tr("Units: {units}", units=units),
                "units",
                "units",
                tip=tr("Click to change the units of this design"),
            )
        ],
    )
    named = [
        node("view:" + label, label.upper(), "nav_lookat", "view", command)
        for label, command in named_views
    ]
    named += [node("saved_view:" + v, v, "nav_lookat", "saved_view", v) for v in views or ()]
    rows = []
    for setup in setups or []:
        ops = []
        for op in setup.get("operations", []):
            state = op.get("state", "empty")
            number = op.get("tool_number")
            label = tfmt("[T{number}] {name}", number=number, name=op["label"]) if number is not None else op["label"]
            ops.append(
                node(
                    "sim_cam_op:" + op["name"],
                    label,
                    "cam_" + op["kind"],
                    "sim_cam_op",
                    op["name"],
                    None,
                    object_label=op["label"],
                    status=STATE_STATUS.get(state, "ok"),
                    state=state,
                    suppressed=state == "suppressed",
                    setup=setup["name"],
                    tip=op.get("tip") or STATE_TEXT.get(state, ""),
                )
            )
        state = setup.get("state", "valid")
        rows.append(
            node(
                "sim_cam_setup:" + setup["name"],
                setup["label"],
                "cam_setup",
                "sim_cam_setup",
                setup["name"],
                None,
                children=ops,
                object_label=setup["label"],
                status=STATE_STATUS.get(state, "ok"),
                state=state,
                suppressed=state == "suppressed",
                tip=setup.get("tip") or "",
            )
        )
    setups_node = node(
        "sim_cam_setups",
        tr("Setups"),
        "cam_setup",
        "sim_cam_setups",
        children=rows,
        tip=tr("Each setup holds the part one way on the machine; its operations run in order"),
    )
    children = [
        settings,
        node("views", tr("Named Views"), "folder", "views", children=named),
        setups_node,
    ]
    model = []
    for key, title, icon, items in (
        ("body", tr("Bodies"), "box", model_bodies),
        ("sketch", tr("Sketches"), "sk_rectangle", sketches),
    ):
        if items and folder is not None:
            model.append(
                folder(
                    "sim_cam_%s_rows" % key,
                    title,
                    [
                        node(
                            "sim_cam_%s:%s" % (key, item["name"]),
                            item["label"],
                            icon,
                            "sim_cam_" + key,
                            item["name"],
                            item.get("visible"),
                            object_label=item["label"],
                        )
                        for item in items
                    ],
                )
            )
    if model:
        children.insert(
            2,
            node(
                "sim_cam_model",
                tr("Models"),
                "folder",
                "sim_cam_model",
                children=model,
                tip=tr(
                    "The design: click an eye to show a body, or a sketch whose curves you want "
                    "to machine"
                ),
            ),
        )
    if programs:
        # (Fusion: NC Programs, each the operations of one or more setups and its post)
        children.append(
            node(
                "sim_cam_programs",
                tr("NC Programs"),
                "folder",
                "sim_cam_programs",
                children=[
                    node(
                        "sim_cam_program:" + p["name"],
                        p["label"],
                        "cam_post",
                        "sim_cam_program",
                        p["name"],
                        None,
                        object_label=p["label"],
                        tip=p.get("tip") or "",
                    )
                    for p in programs
                ],
                tip=tr("Each NC program posts the operations it holds into one file"),
            )
        )
    return node("document", doc_label, "document", "sim_cam_document", children=children)
