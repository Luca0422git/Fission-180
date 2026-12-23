# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's own 3D shape for a footprint that came without one (its STEP file is not on this computer).

A board from another program names its packages in the usual ways: KiCad's (R_0402_1005Metric, SOIC-8_3.9x4.9mm_P1.27mm,
QFN-32-1EP_5x5mm_P0.5mm_EP3.6x3.6mm) and IPC-7351's (RESC1005X40N, SOP65P640X120-24N). `recipe(name)` reads the
sizes out of the name and gives the package family and its values. `model(fp)` then puts that shape on the footprint: turned
and moved so that its feet stand on the footprint's own pads, whatever its origin is. When they do not fit, or the
name says nothing, there is None: a guess is not shown as the real thing."""

import math
import re
from collections import Counter

from .. import model as ecad_model
from . import packages

MM = 1_000_000

CHIPS = {"R": "resistor", "C": "capacitor", "CP": "capacitor", "L": "inductor", "FB": "inductor", "LED": "led", "D": "diode", "FUSE": "fuse", "F": "fuse"}
IPC_CHIPS = {"RES": "R", "CAP": "C", "IND": "L", "BEAD": "L", "DIO": "D", "LED": "LED", "FUS": "Fuse"}
CODES = {  # inch code: length, width in mm
    "01005": (0.4, 0.2), "0201": (0.6, 0.3), "0402": (1.0, 0.5), "0603": (1.6, 0.8), "0805": (2.0, 1.25), "1008": (2.5, 2.0),
    "1206": (3.2, 1.6), "1210": (3.2, 2.5), "1218": (3.2, 4.6), "1806": (4.5, 1.6), "1812": (4.5, 3.2), "2010": (5.0, 2.5),
    "2220": (5.7, 5.0), "2512": (6.35, 3.2),
}  # fmt: skip
TALL = {"R": 0.42, "C": 0.95, "L": 0.95, "LED": 0.7, "D": 0.9, "Fuse": 0.5}  # height over width, when the name does not say
SPANS = ((3.0, 4.9), (3.9, 6.0), (4.4, 6.4), (5.3, 7.9), (6.1, 8.1), (7.5, 10.3))  # a body's width: over the tips of its leads
SOTS = {  # pitch, length, width, height, span, foot, lead
    "23": (0.95, 2.9, 1.3, 1.1, 2.4, 0.4, 0.42), "25": (0.95, 2.9, 1.6, 1.1, 2.8, 0.45, 0.4), "323": (0.65, 2.0, 1.25, 0.95, 2.1, 0.33, 0.3),
    "363": (0.65, 2.0, 1.25, 0.95, 2.1, 0.33, 0.23), "416": (0.5, 1.6, 1.0, 0.8, 1.6, 0.2, 0.22), "563": (0.5, 1.6, 1.2, 0.55, 1.6, 0.2, 0.22),
}  # fmt: skip
SOT_NAMES = {
    "23": ("23", 3), "23-3": ("23", 3), "23-5": ("25", 5), "23-6": ("25", 6), "25": ("25", 5), "26": ("25", 6), "457": ("25", 6), "323": ("323", 3),
    "353": ("363", 5), "363": ("363", 6), "416": ("416", 3), "553": ("563", 5), "563": ("563", 6), "353-1": ("363", 5),
}  # fmt: skip
AXIAL = {"DO-34": (3.0, 1.6), "DO-35": (4.0, 2.0), "DO-41": (5.2, 2.7), "DO-15": (7.6, 3.6), "DO-201": (9.5, 5.3), "DO-201AD": (9.5, 5.3)}
SMX = {"DO-214AC": "SMA", "DO-214AA": "SMB", "DO-214AB": "SMC"}

NUMBER = r"(\d+(?:\.\d+)?)"
SIZE = NUMBER + "x" + NUMBER
_RULES = []


def _rule(pattern):
    def put(function):
        _RULES.append((re.compile(pattern, re.IGNORECASE), function))
        return function

    return put


def _named(name, **more):
    kind, values = packages.NAMED[name]
    return kind, {**values, **more}


def _chip(letter, length, width, height=None):
    letter = "LED" if letter.upper() == "LED" else "Fuse" if letter.upper() in ("F", "FUSE") else "L" if letter.upper() == "FB" else letter[0].upper()
    values = {"type": CHIPS[letter.upper()], "length": length, "width": width, "height": max(0.1, round(height or width * TALL[letter], 3))}
    near = min((v for k, v in packages.FAMILIES["chip"].presets.items() if k.startswith(letter + "_")),
               key=lambda v: abs(v["length"] - length) + abs(v["width"] - width))  # fmt: skip
    for key in ("length_tol", "width_tol", "foot", "foot_tol"):
        values[key] = near[key]
    if height is None and abs(near["length"] - length) < 0.11 and abs(near["width"] - width) < 0.11:
        values["height"] = near["height"]
    values["foot"] = min(values["foot"], round(length * 0.3, 3))
    return "chip", values


@_rule(r"^(?:GSG-|KISS_)?(R|C|CP|L|LED|D|FB|Fuse|F)_(\d{4,5})(?:_|$|-)")
def _r_0402(got, _reference):
    if got[2] in CODES:
        return _chip(got[1], *CODES[got[2]])


@_rule(r"^(\d{4,5})_(R|C|L|LED|D|Polar)$")
def _0402_r(got, _reference):
    if got[1] in CODES:
        return _chip("D" if len(got[2]) == 5 else got[2], *CODES[got[1]])


@_rule(r"^(?:[A-Z]+-)?(\d{4,5})$")
def _0402(got, reference):
    """A size and nothing else: what it is says the part's own name (R12, C3)."""
    letter = re.match(r"^(LED|FB|[RCLDF])\d", reference)
    if got[1] in CODES and letter:
        return _chip(letter[1], *CODES[got[1]])


@_rule(r"^(RES|CAP|IND|BEAD|DIO|LED|FUS)C(\d\d)(\d\d)X(\d+)")
def _resc(got, _reference):
    return _chip(IPC_CHIPS[got[1].upper()], int(got[2]) / 10, int(got[3]) / 10, int(got[4]) / 100)


@_rule(r"^(?:CP?_)?(?:EIA-|CAPMP|Tantalum_\w_)(\d\d)(\d\d)(?:-|X)(\d+)")
def _tantalum(got, _reference):
    length, width, tall = int(got[1]) / 10, int(got[2]) / 10, int(got[3]) / (100 if len(got[3]) == 3 else 10)
    near = min((v for v in packages.FAMILIES["tantalum"].presets.values() if v), key=lambda v: abs(v["length"] - length) + abs(v["width"] - width))
    return "tantalum", {**(near if length > 3.35 else {}), "length": length, "width": width, "height": tall, "span": length}


@_rule(r"^(?:D_)?(?:SOD-?|DFN|DSN|X\d-DFN)(882|1006)(?:-2|_|$)")
def _sod882(_got, _reference):
    return _chip("D", 1.0, 0.6, 0.5)


@_rule(r"^(?:D_)?SOD-?(123|323|523)")
def _sod(got, _reference):
    return _named("D_SOD-%s" % got[1])


@_rule(r"^(?:D_)?SOD-?128(?:_|$)")
def _sod128(_got, _reference):
    return "sod", {"length": 3.8, "width": 2.5, "height": 1.0, "span": 4.7, "foot": 0.6, "lead": 1.75}


@_rule(r"^SODFL(\d\d)(\d\d)X(\d+)")
def _sodfl(got, _reference):
    span, width, height = int(got[1]) / 10, int(got[2]) / 10, int(got[3]) / 100
    return "sod", {"length": round(span * 0.75, 2), "width": width, "height": height, "span": span, "foot": round(span * 0.12, 2), "lead": round(width * 0.4, 2)}


@_rule(r"^(?:D_|DO_)?(SMA|SMB|SMC|DO-214A[ABC])(?:_|$)")
def _smx(got, _reference):
    return _named("D_" + SMX.get(got[1].upper(), got[1].upper()))


@_rule(r"^(R|D)_(Mini|Micro)?MELF")
def _melf(got, _reference):
    if got[1].upper() == "D":
        return _named("D_MiniMELF" if got[2] else "D_MELF")
    return _named({"mini": "R_MiniMELF_0204", "micro": "R_MicroMELF_0102", "": "R_MELF_0207"}[(got[2] or "").lower()])


def _sot(size, pins, height=None):
    pitch, length, width, tall, span, foot, lead = SOTS[size]
    return "sot23", {"pins": pins, "pitch": pitch, "length": length, "width": width, "height": height or tall, "span": span, "foot": foot, "lead": lead}


@_rule(r"^(?:[DQU]_)?T?SOT-?(23-[356]|353-1|23|25|26|323|353|363|416|457|553|563)(?![\d-])")
def _sot23(got, _reference):
    return _sot(*SOT_NAMES[got[1]])


@_rule(r"^SOT(65|95|50)P(\d+)X(\d+)-([356])N?")
def _sot95(got, _reference):
    pins, span = int(got[4]), int(got[2]) / 100
    size = {"95": "23" if pins == 3 and span < 2.6 else "25", "65": "323" if pins == 3 else "363", "50": "416" if pins == 3 else "563"}[got[1]]
    kind, values = _sot(size, pins, int(got[3]) / 100)
    return kind, {**values, "span": span}


@_rule(r"^SOT-223(?:-|_|$)")
def _sot223(_got, _reference):
    return _named("SOT-223")


@_rule(r"^SOT-89(?:-|_|$)")
def _sot89(_got, _reference):
    return _named("SOT-89-3")


@_rule(r"^TO-(252|263)-(\d)")
def _dpak(got, _reference):
    if got[1] == "252":
        return _named("TO-252-2_DPAK")
    return _named("TO-263-5_D2PAK" if got[2] in "56" else "TO-263-2_D2PAK")


def _flat(pins, pitch, width, length, height=None, span=None, pad=None):
    """SOIC and its relatives: the body's width between the rows, its length along them."""
    fine = pitch < 1
    span = span or min(SPANS, key=lambda one: abs(one[0] - width))[1]
    values = {
        "pins": pins, "pitch": pitch, "width": width, "length": length, "span": span, "height": height or (1.2 if fine else 2.65 if width > 7 else 1.75),
        "foot": round(max(0.2, min(0.6 if fine else 0.835, (span - width) * 0.38)), 3), "lead": 0.41 if not fine else round(max(0.15, pitch * 0.4), 3),
    }  # fmt: skip
    if pad:
        values.update(thermal_width=min(pad[0], width - 0.3), thermal_length=min(pad[1], length - 0.3))
    return "soic", values


@_rule(r"^H?(?:SOIC|SOP|SO|SSOP|TSSOP|VSSOP|HTSSOP|HSOP|MSOP|QSOP|TSOP-I+)-(\d+)W?(-1EP)?_%s(?:x[\d.]+)?mm_P%smm(?:_EP%s)?" % (SIZE, NUMBER, SIZE))
def _soic(got, _reference):
    pad = (float(got[6]), float(got[7])) if got[6] else None
    return _flat(int(got[1]), float(got[5]), float(got[3]), float(got[4]), pad=pad)


@_rule(r"^(?:SOIC|SOP|SSOP|TSSOP|SOP)(\d+)P(\d+)X(\d+)-(\d+)N?")
def _sop(got, _reference):
    pins, pitch, span = int(got[4]), int(got[1]) / 100, int(got[2]) / 100
    pins -= pins % 2  # (the odd one is the pad under the body)
    width = min(SPANS, key=lambda one: abs(one[1] - span))[0]
    return _flat(pins, pitch, width, round((pins / 2 - 1) * pitch + max(0.6, pitch * 0.85), 2), int(got[3]) / 100, span)


def _leadless(pins, pitch, width, length, height=None, pad=None, sides=4):
    values = {"pins": pins, "pitch": pitch, "width": width, "length": length, "lead": round(min(0.42, pitch * 0.48), 3), "foot": 0.4 if min(width, length) > 3.5 else 0.3}
    if height:
        values["height"] = height
    if pad:
        values.update(thermal_width=pad[0], thermal_length=pad[1])
    return "qfn" if sides == 4 else "dfn", values


@_rule(r"^\w*?(QFN|DFN|SON|QFP)-(\d+)(-1EP)?_%s(?:x[\d.]+)?mm_P%smm(?:_EP%s)?" % (SIZE, NUMBER, SIZE))
def _qfn(got, _reference):
    kind, pins, width, length, pitch = got[1].upper(), int(got[2]), float(got[4]), float(got[5]), float(got[6])
    pad = (float(got[7]), float(got[8])) if got[7] else None
    if kind == "QFP":
        return _qfp(pins, pitch, width, length, pad)
    return _leadless(pins, pitch, width, length, pad=pad, sides=4 if kind == "QFN" else 2)


def _qfp(pins, pitch, width, length, pad=None, height=1.6):
    values = {"pins": pins, "pitch": pitch, "width": width, "length": length, "height": height, "span": width + 2, "lead": round(pitch * 0.45, 3)}
    if pad:
        values.update(thermal_width=pad[0], thermal_length=pad[1])
    return "qfp", values


@_rule(r"^(QFN|SON)(\d+)P(\d+)X(\d+)X(\d+)-(\d+)N(?:-S(\d+)|-R(\d+)X(\d+))?")
def _qfn50p(got, _reference):
    sides = 4 if got[1].upper() == "QFN" else 2
    pins = int(got[6]) // sides * sides
    pad = (int(got[7]) / 100,) * 2 if got[7] else (int(got[8]) / 100, int(got[9]) / 100) if got[8] else None
    return _leadless(pins, int(got[2]) / 100, int(got[3]) / 100, int(got[4]) / 100, int(got[5]) / 100, pad, sides)


@_rule(r"^QFP(\d+)P(\d+)X(\d+)X(\d+)-(\d+)N?")
def _qfp50p(got, _reference):
    span, high = int(got[2]) / 100, int(got[3]) / 100
    kind, values = _qfp(int(got[5]) // 4 * 4, int(got[1]) / 100, span - 2, high - 2, height=int(got[4]) / 100)
    return kind, values


def _bga(columns, rows, pitch, length, width, height=1.2, ball=None):
    """`width` across (x, the columns), `length` along (y, the rows)."""
    return "bga", {"columns": columns, "rows": rows, "pitch": pitch, "ball": ball or round(pitch * 0.55, 3), "length": length, "width": width, "height": height}


@_rule(r"^\w*?(BGA|WLCSP|CSP)-\d+_(?:(\d+)x(\d+)_)?%smm(?:_Layout(\d+)x(\d+))?_P%smm(?:_Ball%smm)?" % (SIZE, NUMBER, NUMBER))
def _bga_kicad(got, _reference):
    columns, rows = int(got[6] or got[2] or 0), int(got[7] or got[3] or 0)
    chip = got[1].upper() != "BGA"
    return _bga(columns, rows, float(got[8]), float(got[5]), float(got[4]), 0.6 if chip else 1.2, float(got[9]) if got[9] else None)


@_rule(r"^BGA\d+C(\d+)P(\d+)X(\d+)_(\d+)X(\d+)X(\d+)")
def _bga_ipc(got, _reference):
    return _bga(int(got[2]), int(got[3]), int(got[1]) / 100, int(got[5]) / 100, int(got[4]) / 100, int(got[6]) / 100)


@_rule(r"^DIP-(\d+)_W%smm" % NUMBER)
def _dip(got, _reference):
    pins, row = int(got[1]), float(got[2])
    return "dip", {"pins": pins, "row": row, "length": round(pins / 2 * 2.54 - 0.6, 2), "width": round(row - 1.27, 2)}


@_rule(r"^TO-92(_|$|-3)(.*)")
def _to92(got, _reference):
    return _named("TO-92_Inline_Wide" if "wide" in got[2].lower() else "TO-92_Inline")


@_rule(r"^TO-220-([235])_Vertical")
def _to220(got, _reference):
    return "to220", {"pins": int(got[1]), "pitch": 1.7 if got[1] == "5" else 5.08 if got[1] == "2" else 2.54}


@_rule(r"^CP_Radial_D%smm_P%smm" % (NUMBER, NUMBER))
def _can(got, _reference):
    wide = float(got[1])
    return "can_radial", {"diameter": wide, "pitch": float(got[2]), "height": 7.0 if wide <= 4 else 11.0 if wide <= 6.3 else 12.5 if wide <= 10 else 20.0,
                          "lead": 0.5 if wide < 8 else 0.6 if wide <= 12.5 else 0.8}  # fmt: skip


@_rule(r"^CP_Elec_%s(?:mm)?(?:_|$)" % SIZE)
def _can_smd(got, _reference):
    wide, high = float(got[1]), float(got[2])
    near = min(packages.FAMILIES["can_smd"].presets.values(), key=lambda v: abs(v.get("diameter", 6.3) - wide))
    return "can_smd", {**near, "diameter": wide, "height": high, "base": round(wide + 0.3, 2)}


@_rule(r"^(R|L|C|CP|D)_Axial_(?:\w+_)?L%smm_[DW]%smm(?:_W[\d.]+mm)?_P%smm_Horizontal" % (NUMBER, NUMBER, NUMBER))
def _axial(got, _reference):
    kind = {"D": "diode", "R": "resistor"}.get(got[1].upper(), "inductor")
    return "axial", {"type": kind, "length": float(got[2]), "diameter": float(got[3]), "pitch": float(got[4]), "lead": 0.6 if float(got[3]) < 4 else 0.8}


@_rule(r"^D_(DO-\d+(?:AD)?)_.*?P%smm_Horizontal" % NUMBER)
def _axial_diode(got, _reference):
    if got[1].upper() in AXIAL:
        length, wide = AXIAL[got[1].upper()]
        return "axial", {"type": "diode", "length": length, "diameter": wide, "pitch": float(got[2]), "lead": 0.5 if wide < 2.5 else 0.8 if wide < 5 else 1.25}


@_rule(r"^C_(Disc|Rect)_[DL]%smm_W%smm_P%smm" % (NUMBER, NUMBER, NUMBER))
def _disc(got, _reference):
    return "disc", {"style": "disc" if got[1].lower() == "disc" else "box", "length": float(got[2]), "width": float(got[3]), "pitch": float(got[4]), "height": float(got[2]) + 0.5}


@_rule(r"^LED_D(3|5|10)\.0mm(?:_Clear|_Diffused)?$")
def _led(got, _reference):
    return _named("LED_THT_%smm" % got[1])


@_rule(r"^Crystal_HC-?(49-?(US|U))_Vertical")
def _hc49(got, _reference):
    return _named("Crystal_HC-49%s_Vertical" % got[2].upper())


@_rule(r"^(?:Crystal|Oscillator)_SMD_.*?([24])Pin_%smm" % SIZE)
def _crystal(got, _reference):
    pins, length, width = int(got[1]), float(got[2]), float(got[3])
    near = min((v for v in packages.FAMILIES["crystal_smd"].presets.values() if v.get("pins", 4) == pins and v), key=lambda v: abs(v["length"] - length), default={})
    return "crystal_smd", {**({} if pins == 4 and abs(length - 3.2) < 0.2 else near), "pins": pins, "length": length, "width": width}


@_rule(r"^Pin(Header|Socket)_([12])x(\d+)_P%smm(?!.*(?:Horizontal|SMD))" % NUMBER)
def _header(got, _reference):
    rows, long, pitch = int(got[2]), int(got[3]), float(got[4])
    values = {"rows": rows, "pins": rows * long, "pitch": pitch, "wide": round(rows * pitch, 3)}
    if pitch < 2.2:
        values.update(square=0.4 if pitch < 1.5 else 0.5, drill=0.7, pad=1.0)
        values.update({"thick": 1.0, "tail": 2.3, "up": 3.0} if got[1].lower() == "header" else {"thick": 4.3, "tail": 2.3})
    return got[1].lower(), values


@_rule(r"^JST_(PH|XH)_B\d+B-(?:PH-K|XH-AM?)_1x(\d+)_P[\d.]+mm_Vertical")
def _jst(got, _reference):
    name = "JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical" if got[1].upper() == "PH" else "JST_XH_B2B-XH-A_1x02_P2.50mm_Vertical"
    return _named(name, pins=int(got[2]))


@_rule(r"^TerminalBlock_.*?1x(\d+)_P%smm(?!.*(?:Vertical|45))" % NUMBER)
def _terminal(got, _reference):
    return "terminal_block", {"pins": int(got[1]), "pitch": float(got[2])}


@_rule(r"^USB_C_Receptacle_")
def _usb_c(_got, _reference):
    return "usb_c", {}


@_rule(r"^BarrelJack_(?:CUI_PJ-102AH_)?Horizontal")
def _barrel(_got, _reference):
    return "barrel_jack", {}


@_rule(r"^SW_PUSH_6mm")
def _push(_got, _reference):
    return "tact", {}


@_rule(r"^Potentiometer_Bourns_3296W")
def _trimmer(_got, _reference):
    return _named("Potentiometer_Trimmer_3296W")


@_rule(r"^ESP32-WROOM-32")
def _esp32(_got, _reference):
    return "module_esp32", {}


_BARE = re.compile(
    r"test-?_?point|^mounting_?hole|fiducial|solder_?jumper|solder(?:wire)?_?pad|net-?tie|logo|stitching|^symbol|^sign_|^kibuzzard|^weee|oshw|tag-connect|^tc2030|^polarity|toolinghole",
    re.IGNORECASE,
)


def bare(name):
    """Whether a footprint of this name is only something on the board: a test point, a hole, a jumper, a logo."""
    return bool(_BARE.search(name.rsplit(":", 1)[-1]))


def recipe(name, reference=""):
    """(family, values) for a footprint's name, or None. The values are checked by the family. `reference`: the part's own
    name (R12), for a footprint that is called by its size alone."""
    name = name.rsplit(":", 1)[-1].strip()
    for pattern, function in _RULES:
        got = pattern.match(name)
        if got:
            made = function(got, reference)
            if made is not None:
                return made
    return None


def _spots(fp, back=False):
    """[(number, x, y)] mm, y up, as seen from the front. A footprint on the back is stored turned over already."""
    turned = 1 if back else -1
    return [(pad.number, pad.x / MM, turned * pad.y / MM) for pad in fp.pads if pad.number]


def _fit(ours, theirs, by_place=False):
    """(quarter turns, dx, dy, how far off the worst pad is) that puts `ours` on `theirs`, or None."""
    many, ours_many = Counter(n for n, _x, _y in theirs), Counter(n for n, _x, _y in ours)
    there = {n: (x, y) for n, x, y in theirs if many[n] == 1}
    pairs = [((x, y), there[n]) for n, x, y in ours if n in there and ours_many[n] == 1]
    by_number = not by_place and len(pairs) >= 2 and len(pairs) >= 0.6 * min(len(ours_many), len(many))
    if not by_number and (len(ours) != len(theirs) or len(ours) > (100 if by_place else 6)):
        return None
    best = None
    for quarter in range(4):
        cos, sin = ((1, 0), (0, 1), (-1, 0), (0, -1))[quarter]
        if by_number:
            turned = [((x * cos - y * sin, x * sin + y * cos), to) for (x, y), to in pairs]
        else:  # (pads called A and K, or S, G, D: only where they lie)
            left = [(x, y) for _n, x, y in theirs]
            middle = [sum(p[i] for p in left) / len(left) for i in (0, 1)]
            flat = [(x * cos - y * sin, x * sin + y * cos) for _n, x, y in ours]
            own = [sum(p[i] for p in flat) / len(flat) for i in (0, 1)]
            turned = []
            for x, y in flat:
                to = min(left, key=lambda p: math.hypot(p[0] - middle[0] - x + own[0], p[1] - middle[1] - y + own[1]))
                left.remove(to)
                turned.append(((x, y), to))
        dx = sum(to[0] - at[0] for at, to in turned) / len(turned)
        dy = sum(to[1] - at[1] for at, to in turned) / len(turned)
        off = max(math.hypot(to[0] - at[0] - dx, to[1] - at[1] - dy) for at, to in turned)
        if best is None or off < best[3] - 1e-6:
            best = (quarter, dx, dy, off)
    return best


_MADE = {}  # (family, values) -> (recipe text, its pads) or None


def _own(kind, values):
    key = (kind, tuple(sorted(values.items())))
    if key not in _MADE:
        try:
            fp = packages.FAMILIES[kind].make(values)
            _MADE[key] = (fp.models[0].path, _spots(fp))
        except (ValueError, IndexError, KeyError):
            _MADE[key] = None
    return _MADE[key]


def model(fp):
    """A Model3D with Fission 180's own shape for this footprint, standing on its pads, or None."""
    found = recipe(fp.name, getattr(fp, "reference", ""))
    if found is None:
        return None
    kind, values = found
    theirs = _spots(fp, getattr(fp, "side", "") == "back")
    if kind == "bga" and not values["columns"]:
        values = {**values, **_balls(theirs)}
    made = _own(kind, values)
    if made is None or not theirs:
        return None
    path, ours = made
    room = 1.0 if kind == "to92" else 0.3 + 0.12 * max(math.hypot(ours[0][1] - x, ours[0][2] - y) for _n, x, y in ours)
    got = _fit(ours, theirs)
    if kind in ("header", "socket") and (got is None or got[3] > room):  # (its pins may be counted in another way)
        got = _fit(ours, theirs, by_place=True)
    if got is None or got[3] > room:
        return None
    quarter, dx, dy, _off = got
    return ecad_model.Model3D(path=path, offset=[round(dx, 4), round(dy, 4), 0.0], rotate=[0.0, 0.0, float(-90 * quarter % 360)])


def _balls(theirs):
    """The rows and columns of a ball grid, from the names of its pads (A1 ... T16)."""
    names = [re.match(r"^([A-Z]{1,2})(\d+)$", n) for n, _x, _y in theirs]
    letters = {got[1] for got in names if got}
    return {"columns": max((int(got[2]) for got in names if got), default=0), "rows": max((packages_row(one) for one in letters), default=0)}


def packages_row(letters):
    """1 for A ... : the number of a ball grid's row."""
    return next((n + 1 for n in range(80) if packages.row_name(n) == letters), 0)
