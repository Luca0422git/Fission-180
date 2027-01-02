# SPDX-License-Identifier: LGPL-2.1-or-later
"""Everything a board house asks for, in one folder: Gerber files, drill files, the BOM, the places of the parts, and a zip
of what it wants uploaded. Before writing, the board is looked at; the Report says in words what is wrong and what was done.

    report = write_all(design, folder, Options(house="jlcpcb"))
    report.files, report.zip, report.problems, report.notes, report.summary, report.text()

make_all(design, options) gives the texts without writing anything; save(made, report, folder) writes them. A window that shows
the files before it writes them does the steps by itself: filled(), make_all(check=False), look_over(), save()."""

import io
import math
import os
import re
import time
import zipfile
from collections import Counter
from dataclasses import dataclass, field

from . import bom, connect, drc, drill, erc, geom, gerber, items, makeable, netlist, positions, pour, sync
from . import together as together_
from .model import field_value
from ..i18n import known_text, tfmt, tjoin, tr, trn


@dataclass
class House:
    title: str
    bom: str = "standard"
    positions: str = "standard"
    gerber: dict = field(default_factory=dict)
    drill: dict = field(default_factory=dict)


HOUSES = {
    "": House(tr("Any board house")),
    "jlcpcb": House("JLCPCB", "jlcpcb", "jlcpcb"),
    "pcbway": House("PCBWay", "pcbway", "pcbway"),
    "seeed": House("Seeed Fusion", "seeed", "seeed"),  # no-tr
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
    facts: bool = True  # the summary
    check_seconds: float = 60  # the rule check of a very big board is stopped then, and that is said; 0: never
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
    schematic_errors: int = 0  # of the check of the schematic (ERC)
    differences: int = 0  # places where the board does not do what the schematic says
    check_stopped: bool = False  # it did not come to its end
    upload: list = field(default_factory=list)  # the names that go into the zip

    def text(self):
        """The whole report as one plain English text."""
        # no-tr: begin
        out = []
        if self.problems:
            out += ["This board is not ready to be made:"] + ["  - " + one for one in self.problems] + [""]
        if self.notes:
            out += ["Please look at:"] + ["  - " + one for one in self.notes] + [""]
        out += ["The board:"] + ["  %s: %s" % one for one in self.summary]
        if self.files:
            out += ["", "Files:"] + ["  " + one for one in self.files]
        # no-tr: end
        return "\n".join(out) + "\n"


def _some(names, most):
    """The first ones, and how many more there are."""
    if len(names) <= most:
        return ", ".join(names)
    return tr("{names} and {count} more", names=", ".join(names[:most]), count="%d" % (len(names) - most))


def filled(design, report, fill=True):
    """The design with its copper areas filled (a copy when they had to be), and what is told about it."""
    stale = [zone for zone in design.board.zones if zone.keepout is None and not (zone.fresh and zone.filled)]
    if not stale:
        return design
    empty = [zone for zone in stale if not zone.filled]
    if fill:
        design = design.copy()
        told = pour.fill(design)
        report.notes.append(
            tr("The copper areas were filled anew for these files. Fill them in the design too, to see the same there.")
        )
        report.notes += told.notes
        return design
    if empty:
        report.problems.append(
            trn("{n} copper area is not filled: its copper is missing in the files.", "{n} copper areas are not filled: their copper is missing in the files.", len(empty))
        )
    return design


def look_over(design, report, state=None, seconds=0, progress=None, cancel=None):
    """What keeps the board from being made goes into the report: no outline, open connections, errors of the rule check
    (stopped after `seconds`, if any). `state`: an items.Items of the board."""
    state = state or items.Items(design.board)
    board = design.board
    until = time.monotonic() + seconds if seconds else None

    def stop():
        return bool(cancel and cancel()) or (until is not None and time.monotonic() > until)

    size = gerber.board_size(design)
    if not size[0] or not size[1]:
        report.problems.append(tr("The board has no outline: draw it with PLACE > Board Shape, or take it from a sketch."))
    else:
        polygons, wrong = items.outline(board)
        report.problems += [tr("The outline: {problem}", problem=one.text) for one in wrong]
        report.problems += makeable.problems(design, polygons if not wrong else [])
        if len(polygons) > 1:
            report.notes.append(_pieces(polygons))
    if not board.footprints and not board.tracks:
        report.notes.append(tr("There are no parts and no tracks on the board."))
    wires = connect.Connections(board, state)
    count = report.open_connections = wires.open_count
    if count:
        report.problems.append(
            trn("{n} connection is still open: the airwires show where.", "{n} connections are still open: the airwires show where.", count)
        )
    checked = drc.check(design, progress=progress, cancel=stop, wires=wires)
    # (a short is one, whatever a project's own settings call it)
    found = [one for one in checked if one.rule not in _TOLD and (one.severity == "error" or one.rule in _SHORTS)]
    if checked.stopped:
        report.check_stopped = True
        report.notes.append(
            tr("The rule check was stopped before its end, so there may be more errors than these files tell of: run DRC first.")
        )
    if found:
        report.rule_errors = len(found)
        report.problems.append(_errors(found, lambda n, worst: trn(
            "The rule check finds an error: {error}", "The rule check finds {n} errors, the worst one: {error}", n, error=worst)))
    _against_schematic(design, report)
    _not_counted(design, report, checked, found)
    if any(via.kind != "through" for via in design.board.vias):
        report.notes.append(tr("Some vias do not go through the whole board (blind, buried or micro vias): many makers do not make them, or for much more "
                            "money. Ask yours first."))


def _pieces(polygons):
    sizes = []
    for polygon in polygons:
        xs, ys = [x for x, _y in polygon[0]], [y for _x, y in polygon[0]]
        sizes.append(((max(xs) - min(xs)) / 1e6, (max(ys) - min(ys)) / 1e6))
    sizes.sort(key=lambda one: -one[0] * one[1])
    return (trn("There is {n} separate outline ({sizes}). A factory asks whether it is a different board, for which most want more money, and how to part them: "
            "say it in the order, or delete what does not belong here.",
            "There are {n} separate outlines ({sizes}). A factory asks whether they are different boards, for which most want more money, and how to part them: "
            "say it in the order, or delete what does not belong here.", len(sizes), sizes=_some(["%.4g x %.4g mm" % one for one in sizes], 4)))


_TOLD = {"unconnected_items", "invalid_outline"}  # said in words of their own
_SHORTS = {"shorting_items", "tracks_crossing"}
_WORST = (  # what kills a board before what is only untidy: one of them must not hide behind twenty texts that overlap
    "shorting_items", "tracks_crossing", "clearance", "hole_clearance", "copper_edge_clearance", "padstack_invalid", "padstack",
    "drill_out_of_range", "annular_width", "track_width", "holes_co_located", "hole_to_hole", "solder_mask_bridge", "starved_thermal", "connection_width", "zones_intersect",
    "different_unit_net", "duplicate_reference", "different_unit_footprint", "unannotated", "hier_label_mismatch", "bus_to_net_conflict", "pin_to_pin",
    "wire_dangling", "label_dangling", "pin_not_connected", "pin_not_driven",
)  # fmt: skip


def _worst_first(found):
    order = {rule: number for number, rule in enumerate(_WORST)}
    return sorted(found, key=lambda one: (order.get(one.rule, len(order) + ("silk" in one.rule or "text" in one.rule)),))


def _rule_name(rule):
    return erc.RULE_NAMES.get(rule) or known_text(rule.replace("_", " "))


def _rule_names(rules, most):
    return tjoin(", ", [_rule_name(one) for one in rules[:most]]) + ("..." if len(rules) > most else "")


def _errors(found, words):
    """What words(how many, the worst one's text) says, and for several how many of each kind: "Of these: 3 clearance, 4 courtyards overlap."."""
    found = _worst_first(found)
    said = words(len(found), found[0].text)
    kinds = Counter(one.rule for one in found).most_common()
    if len(kinds) < 2:
        return said
    counted = tjoin(", ", [tfmt("{count} {kind}", count=count, kind=_rule_name(rule)) for rule, count in kinds[:5]])
    return tjoin(" ", [said, tr("Of these: {kinds}.", kinds=counted + ("..." if len(kinds) > 5 else ""))])


def _against_schematic(design, report):
    """Is it the board of this schematic, and is the schematic itself in order?"""
    if not any(sheet.symbols for sheet in design.schematic.sheets.values()):
        return
    nets = netlist.build(design.schematic)
    differ = sync.differences(design, nets)
    report.differences = len(differ)
    report.problems += differ[:3]
    if len(differ) > 3:
        report.problems.append(trn("{n} more place where the board does not do what the schematic says.",
                                   "{n} more places where the board does not do what the schematic says.", len(differ) - 3))
    unfed = _unfed(nets)
    # (one chip's own regulator may have a named net with a capacitor alone: such a name is of one sheet, "/...")
    for where, names in ((report.problems, [n for n in unfed if n[0] != "/"]), (report.notes, [n for n in unfed if n[0] == "/"])):
        if names:
            nets_ = _some([name.rsplit("/", 1)[-1] for name in names], 4)
            where.append(tr("Nothing feeds {nets}: only chips and capacitors are there. Has the supply another name?", nets=nets_))
    # (a net that comes in by a connector has no power output either: _unfed() tells those apart)
    checked = erc.check(design, nets)
    wrong = [one for one in checked if one.severity == "error" and one.rule != "power_pin_not_driven"]
    report.problems += [tjoin(" ", [one.text, tr("Without them it gets no supply.")]) for one in checked if one.rule == "missing_power_pin"][:3]
    report.notes += makeable.other_packages(nets)[:3]
    names = [one for one in checked if one.rule in ("isolated_pin_label", "similar_labels", "similar_power", "similar_label_and_power")]
    if names:
        report.notes.append(tjoin(" ", [tr("A net's name may be mistyped: {problem}", problem=names[0].text)] + ([tr("And {count} more like it.", count="%d" % (len(names) - 1))] if len(names) > 1 else [])))
    report.schematic_errors = len(wrong) + len(unfed)
    if wrong:
        report.notes.append(_errors(wrong, lambda n, worst: trn(
            "The check of the schematic (ERC) finds an error: {error}", "The check of the schematic (ERC) finds {n} errors, the worst one: {error}", n, error=worst)))


def _unfed(nets):
    """[net]: with a name, with chips that want power, and nothing there could bring it: inputs and capacitors."""
    chips = re.compile(r"(U|IC|Q|D|LED)\d")
    out = []
    for net, pins in nets.nets.items():
        kinds = {kind.split("+")[0] for _part, _number, kind, _name in pins}
        if "power_in" in kinds and "power_out" not in kinds and not net.startswith(("Net-(", "unconnected-(")):
            if all(kind.split("+")[0] in ("power_in", "input") and chips.match(part) or part[:1] == "C" and part[1:].isdigit() for part, _number, kind, _name in pins):
                out.append(net)
    return out


def _not_counted(design, report, checked, found):
    """What the rule check knows and is not among the problems: it is said, or nobody would look."""
    rules = design.rules
    extra = [one for one in checked if one.rule in ("extra_footprint", "duplicate_footprints")]
    if extra:
        report.notes.append(tjoin(" ", [extra[0].text] + ([tr("And {count} more of these.", count="%d" % (len(extra) - 1))] if len(extra) > 1 else [])))
    values = [one for one in checked if one.rule == "footprint_symbol_mismatch" and ("the value is" in one.text or "fitted" in one.text)]
    if values:
        report.notes.append(
            trn("A part is another on the board than in the schematic (the parts list goes by the schematic, the places by the board): {difference}",
                "{n} parts are others on the board than in the schematic (the parts list goes by the schematic, the places by the board): {difference}",
                len(values), difference=values[0].text)
        )
    rest = [one for one in checked if one.rule not in _TOLD and one.rule not in drc.PARITY_RULES and one not in found]
    if rest:
        kinds = list(dict.fromkeys(one.rule for one in _worst_first(rest)))
        report.notes.append(
            trn("The rule check also has {n} warning ({kinds}): RULES > DRC in the 2D PCB shows them.",
                "The rule check also has {n} warnings ({kinds}): RULES > DRC in the 2D PCB shows them.", len(rest), kinds=_rule_names(kinds, 4))
        )
    taken = [one for one in checked.accepted if one.severity == "error" and one.rule not in _TOLD]
    if taken:
        report.notes.append(
            tjoin(" ", [trn("Not counted, because somebody accepted it before: {problem}", "Not counted, because somebody accepted them before: {problem}",
                            len(taken), problem=taken[0].text)] + ([tr("And {count} more.", count="%d" % (len(taken) - 1))] if len(taken) > 1 else []))
        )
    off = [rule for rule, level in drc.SEVERITIES.items() if level == "error" and rules.severities.get(rule) == "ignore" and rule not in _TOLD]
    if off:
        report.notes.append(tr("Switched off in this design's rules, so not looked for: {rules}.", rules=_rule_names(off, len(off))))


def summary(design, state=None):
    """[(what, value)]: what a board house's order form asks for."""
    board = design.board
    mm = lambda value: ("%.3f" % (value / 1e6)).rstrip("0").rstrip(".") + " mm"  # noqa: E731
    width, height = gerber.board_size(design)
    out = [
        (tr("Size"), "%s x %s" % (mm(width), mm(height)) if width and height else tr("no outline")),
        (tr("Copper layers"), str(len(board.copper))),
        (tr("Thickness"), mm(board.thickness)),
    ]
    if board.finish and board.finish != "None":
        out.append((tr("Surface", about="what covers a board's copper"), known_text(board.finish)))
    for title, kind in ((tr("Solder mask"), "mask"), (tr("Silkscreen"), "silk")):
        colours = []
        for one in board.stack:
            if kind in one.kind.lower() and one.color and one.color not in colours:
                colours.append(one.color)
        if colours:
            out.append((title, tjoin(" / ", [known_text(one) for one in colours])))
    outer = [one.thickness for one in board.stack if one.kind == "copper"]
    if outer:
        out.append((tr("Copper"), "%s um" % " / ".join("%g" % (t / 1000) for t in sorted(set(outer)))))
    tracks = [one.width for one in board.tracks]
    if tracks:
        out.append((tr("Narrowest track"), mm(min(tracks))))
    gap = smallest_gap(design, state)
    if gap is not None:
        out.append((tr("Smallest gap"), mm(gap[0])))
    found = drill.holes(board)
    if found:
        out.append((tr("Smallest drill"), mm(min(one.size for one in found))))
    ring = [(via.size - via.drill) // 2 for via in board.vias if via.drill]
    if ring:
        out.append((tr("Narrowest ring of a via"), mm(min(ring))))
    plated = sum(1 for one in found if one.plated)
    slots = sum(1 for one in found if one.slot)
    if slots:
        text = tr("{count} ({plated} plated, {bare} not plated, {slots} of them slots)", count=len(found), plated=plated, bare=len(found) - plated, slots=slots)
    else:
        text = tr("{count} ({plated} plated, {bare} not plated)", count=len(found), plated=plated, bare=len(found) - plated)
    out.append((tr("Holes"), text))
    pairs = sorted({one.layers for one in found if one.layers != (1, len(board.copper))})
    if pairs:
        out.append((tr("Blind and buried vias"), ", ".join("L%d-L%d" % pair for pair in pairs)))
    front, back = (
        sum(1 for one in board.footprints if one.side == side and one.in_positions and one.fitted and not bom.marked_unfitted(one))
        for side in ("front", "back")
    )
    out.append((tr("Parts to place"), tr("{front} on the front, {back} on the back", front=front, back=back)))
    return out


def smallest_gap(design, state=None):
    """(nm, layer, (x, y)) of the smallest gap between copper of two nets, or None when there is none below 3 mm.
    `state`: an items.Items of the board, where there is one already."""
    state = state or items.Items(design.board)
    for limit in (300_000, 3_000_000):  # (nearly every board has one below the first, and that is found much faster)
        best = None
        for layer in design.board.copper:
            there = sorted(state.on(layer), key=lambda one: one.kind == "zone")  # (areas last: most is known by then)
            order = {id(one): number for number, one in enumerate(there)}
            for number, one in enumerate(there):
                for two in state.near(layer, one.shape.bounds, math.ceil(limit)):
                    if order[id(two)] >= number or not _two_nets(one, two):
                        continue
                    gap = geom.closer(one.shape, two.shape, limit)
                    if gap is not None and 0 < gap < limit:
                        limit, best = gap, (gap, layer, one, two)
        if best:
            gap, layer, one, two = best
            return int(gap), layer, tuple(geom.nearest(one.shape, two.shape, gap))
    return None


def _two_nets(one, two):
    if one.uid == two.uid or (one.net == two.net and one.net):
        return False
    # (letters and drawings among themselves have no gap that matters)
    return bool(one.net or two.net) or (one.kind == two.kind == "pad" and one.owner is not two.owner)


def make_all(design, options=None, progress=None, cancel=None):
    """({file name: text}, Report): everything, nothing written. `progress(done, what)` and `cancel() -> bool` are the
    rule check's, the only part that can take long."""
    options = options or Options()
    if options.house not in HOUSES:
        raise ValueError(tr("no such board house: {house} (there are: {houses})", house=options.house, houses=", ".join(k for k in HOUSES if k)))
    house = HOUSES[options.house]
    report = Report()
    design = filled(design, report, options.fill)
    state = items.Items(design.board) if options.check or options.facts else None
    if options.check:
        look_over(design, report, state, options.check_seconds, progress, cancel)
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
        _tell_preset(report, bom.PRESETS[opts.preset], lambda house: tr(
            "The BOM's column names for {house} are our best guess: compare them with the sample on its website.", house=house))
    if "positions" in asked:
        opts = options.positions or positions.Options(preset=house.positions)
        made.update(positions.files(design, opts, name))
        _tell_preset(report, positions.PRESETS[opts.preset], lambda house: tr(
            "The position file's column names for {house} are our best guess: compare them with the sample on its website.", house=house))
        if options.house:
            report.notes.append(tr("If {house} solders the parts: their page shows them on the board before you pay. Look there that pin 1 of every chip, diode "
                                "and LED is at its mark: makers count the turn of a package differently.", house=house.title))
    if options.facts:
        report.summary = summary(design, state)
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
        report.notes.append(tr('Counted as not fitted, because their field "DNP" says so: {parts}.', parts=_some(names, 8)))


def _tell_preset(report, preset, words):
    if not preset.sure:
        report.notes.append(words(preset.title))


def zipped(made, names):
    """The files as the bytes of a zip."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as pack:
        for name in names:
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            pack.writestr(info, _bytes(made[name]))
    return out.getvalue()


def _bytes(content):
    return content if isinstance(content, bytes) else content.encode("utf-8")


def _older(folder, base, names):
    """What an earlier export of this board left in the folder and this one does not replace."""
    try:
        there = os.listdir(folder)
    except OSError:
        return []
    known = ("gbr", "gbrjob", "drl", "gtl", "gbl", "gto", "gbo", "gtp", "gbp", "gts", "gbs", "gm1", "gta", "gba")
    ours = lambda end: end in known or (end[:1] == "g" and end[1:].isdigit())  # noqa: E731
    return sorted(one for one in there if one.startswith(base + "-") and ours(one.rpartition(".")[2]) and one not in names)


def save(made, report, folder, name, together=False, upload=True):
    """Writes the files of make_all() into `folder` (made when it is not there) and tells the report. `name`: the files'
    first part. All or none: never some of this export and some of the one before. `upload`: the zip of what a board house wants uploaded, too; `together`: nothing but one zip with every file.
    Raises OSError as open() does."""
    base = gerber.safe_name(name)
    os.makedirs(folder, exist_ok=True)
    report.folder, report.files, out = str(folder), [], {}
    if together:
        report.zip = "%s-fabrication.zip" % base
        out[report.zip] = zipped(made, made)
    else:
        out.update((one, _bytes(content)) for one, content in made.items())
        report.zip = ""
        if upload and report.upload:
            report.zip = "%s-gerbers.zip" % base
            out[report.zip] = zipped(made, report.upload)
        left = _older(folder, base, out)
        if left:
            report.notes.append(
                tr("Still in the folder, from an earlier export and not of the board as it is now: {files}.", files=_some(left, 6))
            )
    together_.write({os.path.join(folder, one): content for one, content in out.items()})
    report.files += out
    return report


def write_all(design, folder, options=None, progress=None, cancel=None):
    """Writes the files into `folder` (made when it is not there) and returns the Report. Raises OSError as open() does."""
    options = options or Options()
    made, report = make_all(design, options, progress, cancel)
    return save(made, report, folder, options.name or design.name, upload="zip" in options.parts)
