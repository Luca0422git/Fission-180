# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where each part sits, for the machine that places them (pick and place, "centroid" file).

KiCad's conventions, which the assembly houses know: x to the right and y UP seen from the front, for parts on the back too
(x is only turned over with `negate_x`); the angle is the footprint's own, counter-clockwise, -180 to 180; the place is the
footprint's origin.

    rows(design, options) -> [Row]        text(design, options) -> str        files(design, options) -> {file name: text}"""

from dataclasses import dataclass, field

from . import gerber
from .bom import Options as CsvOptions
from .bom import csv_text, marked_unfitted, natural
from .units import INCH
from ..i18n import tr


@dataclass
class Row:
    reference: str
    value: str
    package: str
    x: int  # nm, y up
    y: int
    angle: float
    side: str  # "top" or "bottom"
    fitted: bool = True
    kind: str = ""


@dataclass
class Options:
    preset: str = "standard"
    format: str = "csv"  # or "text"
    unit: str = "mm"  # or "inch"
    side: str = "both"  # "front", "back", "both", "split" (a file for each)
    origin: str = "page"  # or "drill"
    smd_only: bool = False
    without_through_hole: bool = False  # leaves out every part with a hole for a lead
    unfitted: bool = True  # also parts that are not fitted
    excluded: bool = False  # also what is kept out of position files (fiducials, holes)
    negate_x: bool = False
    safe: bool = True


@dataclass
class Preset:
    title: str
    columns: list  # [(what, heading)]
    sides: tuple = ("top", "bottom")
    suffix: str = "%s"  # how a length is written
    decimals: int = 6
    sure: bool = True
    options: dict = field(default_factory=dict)
    quote: bool = False


PRESETS = {
    "standard": Preset(
        tr("As KiCad writes it"),
        [("Reference", "Ref"), ("Value", "Val"), ("Package", "Package"), ("X", "PosX"), ("Y", "PosY"), ("Angle", "Rot"),
         ("Side", "Side")],
    ),
    "jlcpcb": Preset(
        "JLCPCB",
        [("Reference", "Designator"), ("X", "Mid X"), ("Y", "Mid Y"), ("Side", "Layer"), ("Angle", "Rotation")],
        sides=("Top", "Bottom"), suffix="%smm", decimals=4, options={"unfitted": False},
    ),
    "pcbway": Preset(
        "PCBWay",
        [("Reference", "Designator"), ("Package", "Footprint"), ("X", "Mid X"), ("Y", "Mid Y"), ("Side", "Layer"),
         ("Angle", "Rotation"), ("Value", "Comment")],
        sides=("Top", "Bottom"), decimals=4, sure=False, options={"unfitted": False},
    ),
    "seeed": Preset(
        "Seeed Fusion",  # no-tr
        [("Reference", "Designator"), ("X", "Mid X"), ("Y", "Mid Y"), ("Side", "Layer"), ("Angle", "Rotation")],
        sides=("Top", "Bottom"), decimals=4, sure=False, options={"unfitted": False},
    ),
}  # fmt: skip


def _settled(options):
    options = options or Options()
    made, standard = Options(**vars(options)), Options()
    for name, value in PRESETS[options.preset].options.items():
        if getattr(made, name) == getattr(standard, name):
            setattr(made, name, value)
    return made


def rows(design, options=None):
    """The parts for the file, sorted by reference."""
    options = _settled(options)
    out = []
    ox, oy = design.board.origin if options.origin == "drill" else (0, 0)
    for one in design.board.footprints:
        if not one.in_positions and not options.excluded:
            continue
        fitted = one.fitted and not marked_unfitted(one)
        if not fitted and not options.unfitted:
            continue
        if options.smd_only and one.kind != "smd":
            continue
        if options.without_through_hole and any(pad.kind == "thru" for pad in one.pads):
            continue
        back = one.side == "back"
        if (options.side == "front" and back) or (options.side == "back" and not back):
            continue
        x = one.x - ox
        angle = one.angle % 360
        angle = angle - 360 if angle > 180 else angle
        out.append(
            Row(one.reference, one.value, one.name, -x if back and options.negate_x else x, oy - one.y, angle,
                "bottom" if back else "top", fitted, one.kind)
        )  # fmt: skip
    return sorted(out, key=lambda row: (natural(row.reference), row.x, row.y))


def _length(value, options, preset, decimals=None):
    text = "%.*f" % (preset.decimals if decimals is None else decimals, value / (1e6 if options.unit == "mm" else INCH))
    return preset.suffix % text if options.unit == "mm" else text


def _cell(row, what, options, preset):
    if what == "X" or what == "Y":
        return _length(row.x if what == "X" else row.y, options, preset)
    if what == "Angle":
        return "%.*f" % (preset.decimals, row.angle)
    if what == "Side":
        return preset.sides[1 if row.side == "bottom" else 0]
    return {"Reference": row.reference, "Value": row.value, "Package": row.package, "Type": row.kind}[what]


def table(design, options=None):
    """[[cell]], the headings first."""
    options = _settled(options)
    preset = PRESETS[options.preset]
    made = [[heading for _what, heading in preset.columns]]
    return made + [[_cell(row, what, options, preset) for what, _heading in preset.columns] for row in rows(design, options)]


def text(design, options=None):
    """The file's text for the sides that `options` asks for."""
    options = _settled(options)
    if options.format == "text":
        return _plain(rows(design, options), options)
    return csv_text(table(design, options), CsvOptions(safe=options.safe))


def _plain(found, options):
    """Columns under each other, no blanks inside a cell."""
    preset = PRESETS["standard"]
    inch = options.unit != "mm"
    lines = [["# Ref", "Val", "Package", "PosX", "PosY", "Rot", "Side"]]
    for row in found:
        lines.append(
            [(cell.replace(" ", "_") or "~") for cell in (row.reference, row.value, row.package)]
            + [_length(row.x, options, preset, 4), _length(row.y, options, preset, 4), "%.4f" % row.angle, row.side]
        )
    wide = [max(len(line[i]) for line in lines) for i in range(7)]
    out = [
        "### Part positions, written by Fission 180 ###",
        "## Unit = %s, Angle = deg." % ("inches" if inch else "mm"),
        "## Side : %s" % {"front": "top", "back": "bottom"}.get(options.side, "All"),
    ]
    for line in lines:
        cells = [
            cell.rjust(size) if 3 <= i <= 5 else cell.ljust(size) for i, (cell, size) in enumerate(zip(line, wide))
        ]
        out.append("  ".join(cells).rstrip())
    return "\n".join(out + ["## End", ""])


def files(design, options=None, name=None):
    """{file name: text}: one file, or one for each side with side="split"."""
    options = options or Options()
    base = gerber.safe_name(name or design.name)
    ending = "csv" if options.format == "csv" else "pos"
    if options.side != "split":
        middle = {"front": "top", "back": "bottom"}.get(options.side, "all")
        return {"%s-%s-pos.%s" % (base, middle, ending): text(design, options)}
    out = {}
    for side, middle in (("front", "top"), ("back", "bottom")):
        made = Options(**dict(vars(options), side=side))
        out["%s-%s-pos.%s" % (base, middle, ending)] = text(design, made)
    return out
