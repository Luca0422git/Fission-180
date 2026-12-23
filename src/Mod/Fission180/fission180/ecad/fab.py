# SPDX-License-Identifier: LGPL-2.1-or-later
"""Everything a board house asks for, in one folder: Gerber files, drill files, the BOM, the places of the parts, and a zip
of what it wants uploaded. Before writing, the board is looked at; the Report says in words what is wrong and what was done.

    report = write_all(design, folder, Options(house="jlcpcb"))
    report.files, report.zip, report.problems, report.notes, report.summary, report.text()

make_all(design, options) gives the texts without writing anything."""

import io
import os
import zipfile
from dataclasses import dataclass, field

from . import bom, connect, drc, drill, geom, gerber, index, items, positions, pour
from .model import field_value


@dataclass
class House:
    title: str
    bom: str = "standard"
    positions: str = "standard"
    gerber: dict = field(default_factory=dict)
    drill: dict = field(default_factory=dict)


HOUSES = {
    "": House("Any board house"),
    "jlcpcb": House("JLCPCB", "jlcpcb", "jlcpcb"),
    "pcbway": House("PCBWay", "pcbway", "pcbway"),
    "seeed": House("Seeed Fusion", "seeed", "seeed"),
}


@dataclass
class Options:
    house: str = ""  # a key of HOUSES: sets the columns of the BOM and the position file
    gerber: object = field(default_factory=lambda: gerber.Options())
    drill: object = field(default_factory=lambda: drill.Options())
    bom: object = None  # a bom.Options; None: the house's
    positions: object = None  # a positions.Options; None: the house's
    parts: tuple = ("gerber", "drill", "bom", "positions", "zip")  # what is written
    name: str = ""  # the files' first part; "": the design's name
    fill: bool = True  # areas that are not up to date are filled anew for the files (the design is not changed)
    check: bool = True
    date: str = ""  # as in gerber.Options


@dataclass
class Report:
    files: list = field(default_factory=list)  # names, in the folder
    folder: str = ""
    zip: str = ""  # the name of the zip
    notes: list = field(default_factory=list)  # sentences for the person: what to look at
    problems: list = field(default_factory=list)  # the same, but the board cannot be made like this
    summary: list = field(default_factory=list)  # [(what, value)]
    open_connections: int = None  # None: not counted
    rule_errors: int = 0  # of the design rule check
    upload: list = field(default_factory=list)  # the names that go into the zip

    def text(self):
        """The whole report for reading."""
        out = []
        if self.problems:
            out += ["This board is not ready to be made:"] + ["  - " + one for one in self.problems] + [""]
        if self.notes:
            out += ["Please look at:"] + ["  - " + one for one in self.notes] + [""]
        out += ["The board:"] + ["  %s: %s" % one for one in self.summary]
        if self.files:
            out += ["", "Files:"] + ["  " + one for one in self.files]
        return "\n".join(out) + "\n"


def _with_fill(design, report, fill):
    """The design with its copper areas filled (a copy when they had to be), and what is told about it."""
    stale = [zone for zone in design.board.zones if zone.keepout is None and not (zone.fresh and zone.filled)]
    if not stale:
        return design
    empty = [zone for zone in stale if not zone.filled]
    if fill:
        design = design.copy()
        told = pour.fill(design)
        report.notes.append(
            "The copper areas were filled anew for these files. Fill them in the design too, to see the same there."
        )
        report.notes += told.notes
        return design
    if empty:
        report.problems.append(
            "%d copper area%s not filled: %s copper is missing in the files."
            % (len(empty), " is" if len(empty) == 1 else "s are", "its" if len(empty) == 1 else "their")
        )
    return design


def _check(design, report):
    board = design.board
    size = gerber.board_size(design)
    if not size[0] or not size[1]:
        report.problems.append("The board has no outline: draw one on Edge.Cuts, or take it from a sketch.")
    else:
        report.problems += ["The outline: %s" % one.text for one in items.outline(board)[1]]
    if not board.footprints and not board.tracks:
        report.notes.append("There are no parts and no tracks on the board.")
    wires = connect.Connections(board)
    count = report.open_connections = wires.open_count
    if count:
        report.problems.append(
            "%d connection%s still open: the airwires show where." % (count, " is" if count == 1 else "s are")
        )
    told = {"unconnected_items", "invalid_outline"}
    found = [one for one in drc.check(design, wires=wires) if one.severity == "error" and one.rule not in told]
    if found:
        report.rule_errors = len(found)
        report.problems.append(
            "The rule check finds %s: %s"
            % ("an error" if len(found) == 1 else "%d errors, the first one" % len(found), found[0].text)
        )


def summary(design):
    """[(what, value)]: what a board house's order form asks for."""
    board = design.board
    mm = lambda value: ("%.3f" % (value / 1e6)).rstrip("0").rstrip(".") + " mm"  # noqa: E731
    width, height = gerber.board_size(design)
    out = [
        ("Size", "%s x %s" % (mm(width), mm(height)) if width and height else "no outline"),
        ("Copper layers", str(len(board.copper))),
        ("Thickness", mm(board.thickness)),
    ]
    if board.finish and board.finish != "None":
        out.append(("Surface", board.finish))
    for title, kind in (("Solder mask", "mask"), ("Silkscreen", "silk")):
        colours = []
        for one in board.stack:
            if kind in one.kind.lower() and one.color and one.color not in colours:
                colours.append(one.color)
        if colours:
            out.append((title, " / ".join(colours)))
    outer = [one.thickness for one in board.stack if one.kind == "copper"]
    if outer:
        out.append(("Copper", "%s um" % " / ".join("%g" % (t / 1000) for t in sorted(set(outer)))))
    tracks = [one.width for one in board.tracks]
    if tracks:
        out.append(("Narrowest track", mm(min(tracks))))
    gap = smallest_gap(design)
    if gap is not None:
        out.append(("Smallest gap", mm(gap[0])))
    found = drill.holes(board)
    if found:
        out.append(("Smallest drill", mm(min(one.size for one in found))))
    ring = [(via.size - via.drill) // 2 for via in board.vias if via.drill]
    if ring:
        out.append(("Narrowest ring of a via", mm(min(ring))))
    plated = sum(1 for one in found if one.plated)
    slots = sum(1 for one in found if one.slot)
    text = "%d (%d plated, %d not plated%s)" % (
        len(found), plated, len(found) - plated, ", %d of them slots" % slots if slots else "",
    )  # fmt: skip
    out.append(("Holes", text))
    pairs = sorted({one.layers for one in found if one.layers != (1, len(board.copper))})
    if pairs:
        out.append(("Blind and buried vias", ", ".join("L%d-L%d" % pair for pair in pairs)))
    sides = [
        (name, sum(1 for one in board.footprints if one.side == side and one.in_positions and one.fitted and not bom.marked_unfitted(one)))
        for name, side in (("front", "front"), ("back", "back"))
    ]
    out.append(("Parts to place", ", ".join("%d on the %s" % (count, name) for name, count in sides)))
    return out


def smallest_gap(design):
    """(nm, layer, (x, y)) of the smallest gap between copper of two nets, or None."""
    best = None
    for layer in design.board.copper:
        grid, found = index.Grid(), items.copper(design.board, layer)
        limit = best[0] if best else 1_000_000
        for number, one in enumerate(found):
            grid.add(number, one.shape.bounds)
        for a, b in grid.pairs(limit):
            one, two = found[a], found[b]
            if one.uid == two.uid or (one.net == two.net and one.net):
                continue
            if not one.net and not two.net and not (one.kind == two.kind == "pad" and one.owner is not two.owner):
                continue  # (letters and drawings among themselves)
            gap = geom.closer(one.shape, two.shape, limit)
            if gap is not None and 0 < gap < limit:
                limit = gap
                best = (int(gap), layer, tuple(geom.nearest(one.shape, two.shape)))
    return best


def make_all(design, options=None):
    """({file name: text}, Report): everything, nothing written."""
    options = options or Options()
    if options.house not in HOUSES:
        raise ValueError("no such board house: %s (there are: %s)" % (options.house, ", ".join(k for k in HOUSES if k)))
    house = HOUSES[options.house]
    report = Report()
    design = _with_fill(design, report, options.fill)
    if options.check:
        _check(design, report)
    name = options.name or design.name
    made = {}
    asked = set(options.parts)
    if "gerber" in asked:
        opts = gerber.Options(**dict(vars(options.gerber), **house.gerber))
        opts.date = opts.date or options.date
        made.update(gerber.files(design, opts, name, report.notes))
    if "drill" in asked:
        opts = drill.Options(**dict(vars(options.drill), **house.drill))
        opts.origin = options.gerber.origin if opts.origin == "page" else opts.origin
        opts.date = opts.date or options.date
        made.update(drill.files(design, opts, name, report.notes))
    upload = list(made)
    if asked & {"bom", "positions"}:
        _tell_marked(design, report)
    if "bom" in asked:
        opts = options.bom or bom.Options(preset=house.bom)
        ending = "csv" if opts.format == "csv" else "txt"
        made["%s-bom.%s" % (gerber.safe_name(name), ending)] = bom.text(design, opts)
        _tell_preset(report, bom.PRESETS[opts.preset], "BOM")
    if "positions" in asked:
        opts = options.positions or positions.Options(preset=house.positions)
        made.update(positions.files(design, opts, name))
        _tell_preset(report, positions.PRESETS[opts.preset], "position file")
    report.summary = summary(design)
    report.upload = upload
    return made, report


def _tell_marked(design, report):
    """Parts that only a field "DNP" says are not to be fitted: a person must know that it is taken seriously."""
    owners = [one for sheet in design.schematic.sheets.values() for one in sheet.symbols] + design.board.footprints
    names = set()
    for one in owners:
        if one.fitted and bom.marked_unfitted(one):  # (a sheet used twice: its parts have a name for each)
            own = [each[0] for each in getattr(one, "instances", {}).values()]
            names.update(own or [field_value(one, "Reference")])
    if names:
        names = sorted(names, key=bom.natural)
        shown = ", ".join(names[:8]) + (" and %d more" % (len(names) - 8) if len(names) > 8 else "")
        report.notes.append('Counted as not fitted, because their field "DNP" says so: %s.' % shown)


def _tell_preset(report, preset, what):
    if not preset.sure:
        report.notes.append(
            "The %s's column names for %s are our best guess: compare them with the sample on its website."
            % (what, preset.title)
        )


def zipped(made, names):
    """The files as the bytes of a zip."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as pack:
        for name in names:
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            pack.writestr(info, made[name].encode("utf-8"))
    return out.getvalue()


def write_all(design, folder, options=None):
    """Writes the files into `folder` (made when it is not there) and returns the Report. Raises OSError as open() does."""
    options = options or Options()
    made, report = make_all(design, options)
    os.makedirs(folder, exist_ok=True)
    report.folder = str(folder)
    for name, text in made.items():
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as out:
            out.write(text)
        report.files.append(name)
    if "zip" in options.parts and report.upload:
        report.zip = "%s-gerbers.zip" % gerber.safe_name(options.name or design.name)
        with open(os.path.join(folder, report.zip), "wb") as out:
            out.write(zipped(made, report.upload))
        report.files.append(report.zip)
    return report
