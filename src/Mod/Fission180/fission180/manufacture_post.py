# SPDX-License-Identifier: LGPL-2.1-or-later
"""MANUFACTURE > Post Process: what FreeCAD's post processors leave out of a program.

FreeCAD's posts write the moves; read line by line for Grbl, LinuxCNC, Mach3 and Marlin
(2026-12-22, two jobs each) these things were missing or wrong, and are put right here:

- the coolant was never turned on or off (`coolant`: M7 mist, M8 flood, M9 off);
- each operation went down to its Retract Height where the last one ended, and sideways there:
  into a clamp that the Clearance Height was meant for (`start_high`);
- the spindle started where the tool stood: after setting Z zero that is on the stock's top;
- nothing said that feeds are per minute (G94) and arc centres incremental (G91.1): a Mach3 set
  to absolute centres cuts huge circles; LinuxCNC rounds corners off at speed without G64 P;
- Marlin got its comments in brackets, which it reads as unknown commands, and rapid moves with
  no feed, which it runs at the last cutting feed;
- an arc shorter than the program's last decimal begins and ends at the same place there: a
  controller cuts a whole circle (`short_arcs`).

Text in, text out: no FreeCAD here."""

import math
import re

from . import manufacture_core as core
from .i18n import tr

# Fusion's Safe Retracts and Split File (its posts' own settings)
SAFE_RETRACTS = (
    ("clearance", tr("Clearance Height")),
    ("G28", tr("G28 (the machine's stored position)")),
    ("G53", tr("G53 (the machine's top)")),
)
SPLITS = (("none", tr("One file")), ("tool", tr("One file for each tool")))
READ_THROUGH = ("grbl", "linuxcnc", "mach3_mach4", "marlin")  # (what `dress` was checked with)
SEMICOLON = ("marlin", "rrf", "smoothie", "snapmaker")  # comments after a ";"
MARLIN_RAPID = 3000.0  # mm/min: Marlin slows each axis to its own limit

_NOISE = re.compile(
    r"^\s*\(\s*(begin |finish |end |path:|machine|opcamop|exported by|post processor|output time"
    r"|default configuration|tool type|compensated tool path|g98|g99|g80|g8[0-9] |g73 |\))",
    re.IGNORECASE,
)
_COMMENT = re.compile(r"^\s*\((.*)\)\s*$")
_CHANGE = re.compile(r"^\s*\(\s*M0?6\s+T\s*(\d+)(?:\.0*)?\s*\)\s*$", re.IGNORECASE)
_WORD = re.compile(r"([A-Z])\s*(-?\d*\.?\d+)")
_RISE = re.compile(r"^\s*G0?0\s+Z(-?[\d.]+)\s*$")
_SPIN = re.compile(r"^\s*(?:N\d+\s+)?M0?[34]\b")


# -- one operation's toolpath (FreeCAD's units, before posting) ----------------------------------
def start_high(gcode):
    """A toolpath that goes sideways to its beginning at the Clearance Height (the height of its
    first rapid move) and only there down to the Retract Height. (FreeCAD's 3D Contour goes down
    to the Feed Height and up again before that, wherever the tool is: into the stock when that
    height is inside it.)"""
    lines = str(gcode).splitlines()
    high = low = top = None  # (top: the line that goes the highest)
    downs = []
    for i, raw in enumerate(lines):
        found = list(core.iter_gcode(raw))
        if not found:
            continue
        command, params, _n = found[-1]
        if command not in core.MOTION and command not in core.CYCLES:
            continue
        if command != "G0":
            return gcode
        if "X" in params or "Y" in params:
            at = params.get("Z", low)
            if high is None or at is None:
                return gcode
            before = [line for k, line in enumerate(lines[:i]) if k not in downs]
            if at > high - 1e-6:
                return "\n".join(before + lines[i:]) if downs else gcode
            aside = "G0 " + " ".join("%s%.6f" % (a, params[a]) for a in "XY" if a in params)
            return "\n".join(before + [aside, "G0 Z%.6f" % at] + lines[i + 1 :])
        if "Z" in params:
            low = params["Z"]
            if high is None or low > high:
                downs += [] if high is None else [top]
                high, top = low, i
            else:
                downs.append(i)
    return gcode


def short_arcs(gcode, least=0.003):
    """A toolpath whose arcs shorter than `least` mm are straight: rounded to the program's
    decimals such an arc begins and ends at the same place, which means a whole circle."""
    out = []
    at = [None, None, None]
    for raw in str(gcode).splitlines():
        for command, params, _n in core.iter_gcode(raw):
            end = [params.get(a, v) for a, v in zip("XYZ", at)]
            if command in ("G2", "G3") and None not in at:
                i, j = params.get("I", 0.0), params.get("J", 0.0)
                a = math.atan2(-j, -i)
                b = math.atan2(end[1] - at[1] - j, end[0] - at[0] - i)
                turn = (a - b if command == "G2" else b - a) % (2.0 * math.pi)
                gap = math.hypot(end[0] - at[0], end[1] - at[1])
                if 0.0 < gap < least and turn < math.pi:
                    feed = " F%.6f" % params["F"] if "F" in params else ""
                    raw = "G1 X%.6f Y%.6f Z%.6f%s" % (end[0], end[1], end[2], feed)
            if command in core.MOTION or command in core.CYCLES:
                at = end
        out.append(raw)
    return "\n".join(out)


def coolant(steps):
    """[(lines before, lines after)] for each operation of `steps` [(coolant "disabled" |
    "flood" | "mist", tool number, True when the program stops before it)]: on before the first
    one that wants it, off after it unless the next goes on with the same."""
    on = {"flood": "M8", "mist": "M7"}
    out = []
    for i, (kind, tool, stop) in enumerate(steps):
        code = on.get(kind)

        def same(a, b):
            return a[0] == b[0] and a[1] == b[1] and not b[2]

        begins = code and (i == 0 or not same(steps[i - 1], steps[i]))
        ends = code and (i == len(steps) - 1 or not same(steps[i], steps[i + 1]))
        out.append(([code] if begins else [], ["M9"] if ends else []))
    return out


def by_tool(groups, tool_of):
    """`groups` [(setup, [operations])] cut where the tool changes: [(tool number, groups)]."""
    out = []
    for setup, ops in groups:
        for op in ops:
            number = tool_of(op)
            if not out or out[-1][0] != number:
                out.append((number, []))
            parts = out[-1][1]
            if not parts or parts[-1][0] is not setup:
                parts.append((setup, []))
            parts[-1][1].append(op)
    return out


# -- the posted program -------------------------------------------------------------------------
def retract_refusal(post, retract):
    """Why `post` cannot go up with `retract` between tools (None when it can)."""
    if retract not in [k for k, _t in SAFE_RETRACTS]:
        return tr("Safe Retracts is Clearance Height, G28 or G53.")
    if retract != "clearance" and post not in READ_THROUGH[:3]:
        return (
            tr(
                "{post} goes up to the Clearance Height only (its G28 homes the machine): set Safe "
                "Retracts to Clearance Height.",
                post=core.post_title(post),
            )
            if post == "marlin"
            else tr(
                "{post} goes up to the Clearance Height only: set Safe Retracts to Clearance Height.",
                post=core.post_title(post),
            )
        )
    return None


def _up(retract):
    return {"G28": ["G28 G91 Z0", "G90"], "G53": ["G53 G0 Z0"]}.get(retract, [])


def dress(gcode, post, units="mm", names=None, retract="clearance", rapid=None):
    """A program FreeCAD's `post` wrote, put right (see the top of this file). `names`: {tool
    number: its name}; `retract`: SAFE_RETRACTS; `rapid`: the feed of Marlin's rapid moves."""
    if post not in READ_THROUGH:
        return gcode
    names = names or {}
    lines = []
    for raw in str(gcode).splitlines():
        line = raw.rstrip()
        if not line or _NOISE.match(line) or line.strip() in ("G0", "G00"):
            continue
        change = _CHANGE.match(line)
        if change:  # (Grbl, Marlin: the first tool; tool_change_stops made the others stops)
            number = int(change.group(1))
            name = _plain(names.get(number, ""))
            line = "(Put in T%d %s before you start)" % (number, name)  # no-tr
            if line == (lines[-1] if lines else None):
                continue
        lines.append(line)
    out = []
    started = False
    moved = True  # (since the tool was last sent up with G28 or G53)
    for i, line in enumerate(lines):
        if _SPIN.match(line):
            # the tool goes up before the spindle turns, to where the operation begins anyway
            for later in lines[i + 1 :]:
                rise = _RISE.match(later)
                if rise:
                    out.append(later)
                    break
                if re.match(r"^\s*G0?[0123]\b", later):
                    break
        words = line.split()
        if _up(retract) and started:
            next_ = " ".join(lines[i + 1 : i + 4])
            stop = words[0] in ("M5", "M05") and (
                "M6" in next_ or "M06" in next_ or "M0" in next_ or _ends(lines[i + 1 :])
            )
            if stop and moved:
                out += _up(retract)
                moved = False
        moved = moved or bool(re.match(r"^\s*(?:N\d+\s+)?G0?[0123]\b", line))
        out.append(line)
        if not started and ("G20" in words or "G21" in words):
            started = True
            if post != "marlin":
                out.append("G94 G91.1")
            if post == "linuxcnc":
                out.append("G64 P%s" % ("0.001" if units == "in" else "0.025"))
            out += _up(retract)
            moved = not _up(retract)
    if post == "marlin":
        out = _marlin(out, float(rapid or MARLIN_RAPID))
    return "\n".join(out) + "\n"


def _ends(lines):
    """True when nothing moves in `lines` any more."""
    return not any(re.match(r"^\s*(?:N\d+\s+)?G0?[0123]\b", line) for line in lines)


def _plain(text):
    return "".join(c for c in str(text) if c not in "()\r\n;").strip()


def _marlin(lines, rapid):
    out = []
    feed = cut = None
    for line in lines:
        said = _COMMENT.match(line)
        if said:
            text = said.group(1).strip()
            out.append("; " + text)
            if text.startswith(("Tool change:", "Stop:")):  # (M117: shown on its display)
                out.append("M117 " + text.split(":", 1)[1].split(", then")[0].strip()[:40])
            continue
        words = dict(_WORD.findall(line))
        code = line.split()[0]
        if code in ("G0", "G00") and "F" not in words and set(words) & set("XYZ"):
            if feed != rapid:
                line += " F%.0f" % rapid
                feed = rapid
        elif code in ("G1", "G2", "G3", "G01", "G02", "G03"):
            if "F" in words:
                feed = cut = float(words["F"])
            elif cut is not None and feed != cut:
                line += " F%s" % core.fmt(cut)
                feed = cut
        out.append(line)
    return out


def tool_lines(tools):
    """The header's list of tools: [(number, name, lowest Z in the program's unit or None)]."""
    out = []
    for number, name, low in tools:
        down = "" if low is None else ", down to Z%s" % core.fmt(low)  # no-tr
        out.append("T%d %s%s" % (number, _plain(name), down))
    return out


def notes(post, tools, coolants, split="none"):
    """What the person should know about `post` and this program, in plain sentences."""
    out = []
    if post in core.NO_TOOL_CHANGE_POSTS and len(set(tools)) > 1 and split != "tool":
        out.append(
            tr(
                "The program stops (M0) for each tool, but {post} does not know how long a tool is: the "
                "next one must reach exactly as low as the one before. Easier: Split File > One file "
                "for each tool, and set Z zero before each file.",
                post=core.post_title(post),
            )
        )
    if post == "grbl" and "mist" in coolants:
        out.append(
            tr(
                "Grbl knows mist (M7) only when it was built with it, otherwise it stops there with "
                "error 20: then set Coolant to Flood."
            )
        )
    if post == "marlin" and set(coolants) - {"disabled"}:
        out.append(tr("Marlin knows the coolant (M7, M8, M9) only when it was built with it."))
    return out
