# SPDX-License-Identifier: LGPL-2.1-or-later
"""Opens EAGLE designs (EAGLE 6 and newer, and what Fusion exports as .sch and .brd).

    design, report = eagle.read_design("Board.sch", "Board.brd")     # or only one of them
    design, report = eagle.open_design("Board.brd")                  # finds the other one beside it, fills the pours
    library, report = eagle.read_library("Parts.lbr")

`Report.notes`: sentences for the person: what looks or works otherwise than in EAGLE. Raises EagleFileError (a ValueError) with
a sentence when a file cannot be read. From read_design the pours come without their copper, as in the file: pour.fill(design) makes it.

What our design has no place for is in design.extra["eagle"]: the design rules by their names in EAGLE, the autorouter's
settings, and what each net was called. Read after EAGLE's published eagle.dtd; how it is done: eagle_xml.py (the
file), eagle_draw.py (drawings, layers, rules), eagle_lib.py, eagle_sch.py, eagle_brd.py."""

from pathlib import Path

from . import eagle_brd, eagle_lib, eagle_sch, model, pour
from .eagle_xml import MOST_BYTES, EagleFileError, Report, parse, some
from ..i18n import tr, trn

ENDINGS = (".sch", ".brd", ".lbr")


def is_eagle(path):
    """Is this file one of EAGLE's (also one of the old binary ones, which read_design refuses with the reason)?"""
    path = Path(path)
    if path.suffix.lower() not in ENDINGS:
        return False
    try:
        with open(path, "rb") as file:
            start = file.read(600)
    except OSError:
        return False
    return start[:2] in (b"\x10\x00", b"\x10\x80") or b"<eagle" in start or b"eagle.dtd" in start


def _root(path, report):
    path = Path(path)
    if not path.is_file():
        raise EagleFileError(tr("{file} is not there.", file=path))
    if path.stat().st_size > MOST_BYTES:
        raise EagleFileError(tr("{file} is larger than {size} MB: that is no EAGLE file.", file=path.name, size="%d" % (MOST_BYTES // 1_000_000,)))
    root = parse(path.read_bytes(), path.name)
    report.files.append(path.name)
    for one in root.inside("compatibility", "note"):
        if one.get("severity") == "error":
            report.say(tr("{file} says of itself: {note}", file=path.name, note=" ".join(one.text.split())[:300]))
    return root


def _guarded(read, *given):
    """What a broken file makes our own code stumble over is said as a broken file."""
    try:
        return read(*given)
    except EagleFileError:
        raise
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError, RecursionError, ZeroDivisionError) as problem:
        raise EagleFileError(tr("The EAGLE file cannot be read: {problem} ({kind}).", problem=str(problem), kind=type(problem).__name__)) from problem


def partner(path):
    """(the .sch or None, the .brd or None): the file and the other one of the same name beside it."""
    path = Path(path)
    ending = {".sch": ".brd", ".brd": ".sch"}.get(path.suffix.lower())
    if ending is None:
        raise EagleFileError(tr("{file} is no EAGLE design: choose its .sch or .brd file.", file=path.name))
    other = None
    if path.parent.is_dir():
        other = next((one for one in path.parent.iterdir() if one.stem == path.stem and one.suffix.lower() == ending and is_eagle(one)), None)
    return (other, path) if ending == ".sch" else (path, other)


def open_design(path):
    """(Design, Report) of an EAGLE .sch or .brd file together with the other one of the same name beside it, its pours filled
    (an EAGLE file has only their outlines)."""
    design, report = read_design(*partner(path))
    if design.board.zones:
        done = pour.fill(design)
        report.notes = [one for one in report.notes if one != eagle_brd.NOT_POURED]
        for one in done.notes:
            report.say(one)
    return design, report


def read_design(sch_path=None, brd_path=None):
    """(Design, Report) of a schematic, a board, or both."""
    if sch_path is None and brd_path is None:
        raise EagleFileError(tr("No EAGLE file was given."))
    first = Path(sch_path or brd_path)
    report = Report(folder=str(first.parent), name=first.stem)
    design = model.new_design(first.stem)
    extra = design.extra["eagle"] = {}
    sch = brd = signals = None
    board = _root(brd_path, report) if brd_path is not None else None
    if board is not None:
        signals = eagle_brd.signals_of(board)
    if sch_path is not None:
        root = _root(sch_path, report)
        design.schematic, sch = _guarded(eagle_sch.read_schematic, root, Path(sch_path).stem, report, signals)
        extra["version"] = sch.version
        if sch.attributes:
            design.rules.project["text_variables"] = dict(sch.attributes)
    if board is not None:
        project = design.rules.project
        design.board, design.rules, brd = _guarded(eagle_brd.read_board, board, Path(brd_path).stem, report)
        design.rules.project = project
        extra.setdefault("version", brd.version)
        extra.update(eagle_brd.kept(brd.node))
        design.link.origin = list(design.board.origin)
    if sch is not None and brd is not None:
        _guarded(_join, design, sch, brd, report)
    elif sch is not None:
        names = eagle_sch.rename_classes(sch)
        _guarded(_classes_of, design, sch, names)
        _shelve(design, sch.shelf, [device for _part, device in sch.parts.values()])
        report.say(tr("There is no board with it: the design starts with an empty one."))
    else:
        report.say(tr("There is no schematic with it: the design starts with an empty one. Update from Schematic would find no parts in it, so leave the board as it is."))
    if sch is not None:
        extra["nets"] = {ours: name for name, ours in sch.names.items() if ours != name}
    return design, report


def read_library(path):
    """(Library, Report) of a .lbr file."""
    report = Report(folder=str(Path(path).parent), name=Path(path).stem)
    root = _root(path, report)
    return _guarded(eagle_lib.read_library, root, Path(path).stem, report), report


# ------------------------------------------------------------------------------------- schematic and board together
def _join(design, sch, brd, report):
    """The board's parts know their symbols, and its nets have the schematic's names."""
    board, nets = design.board, sch.netlist
    differ = _rename_nets(design, sch, brd)
    kinds = {(ref, number): (kind, name) for pins in nets.nets.values() for ref, number, kind, name in pins}
    here = {}
    for one in board.footprints:
        if one.board_only:
            continue
        here[one.reference] = one
        part = nets.parts.get(one.reference)
        if part is None or not part.on_board:
            continue
        one.path, one.sheet_name, one.sheet_file = part.path, part.sheet_name, part.sheet_file
        one.fitted, one.in_bom, one.in_positions = part.fitted, part.in_bom, part.in_positions
        if one.id != part.footprint and one.id.split("@")[0] == part.footprint.split("@")[0]:
            # the board got the package in a later version ("TSOP-6@1"): that one is meant
            part.footprint = one.id
            for _use, symbol, _unit in part.placed:
                model.set_field(symbol, "Footprint", one.id)
        for name, value in dict(part.fields, Datasheet=part.datasheet, Description=part.description).items():
            if value != model.field_value(one, name):
                made = model.set_field(one, name, value)
                made.layer = made.layer or ("F.Fab" if one.side == "front" else "B.Fab")
                made.uid = made.uid or model.new_uid()
        for pad in one.pads:
            pad.pin_kind, pad.pin_name = kinds.get((one.reference, pad.number), ("", "")) if pad.number else ("", "")
    missing = sorted(ref for ref, part in nets.parts.items() if part.on_board and ref not in here)
    loose = sorted(ref for ref, one in here.items() if not one.path)
    values = sorted(ref for ref, one in here.items() if one.path and one.value != nets.parts[ref].value)
    if missing:
        report.say(tr("On the schematic but not on the board: {parts}. Update from Schematic puts them there.", parts=some(missing)))
    if loose:
        report.say(tr("On the board but not on the schematic: {parts}.", parts=some(loose)))
        for ref in loose:
            here[ref].board_only = True
    if values:
        report.say(tr("Another value on the board than on the schematic: {parts}.", parts=some(
            tr("{part} ({board}, not {schematic})", part=ref, board=here[ref].value or tr("none", about="no value"),
               schematic=nets.parts[ref].value or tr("none", about="no value")) for ref in values)))
    if differ:
        report.say(trn("{n} pad is on another net on the board than on the schematic: {pads}. Update from Schematic gives them the schematic's.",
                       "{n} pads are on another net on the board than on the schematic: {pads}. Update from Schematic gives them the schematic's.",
                       len(differ), pads=some(tr("{part} pad {pad}", part=ref, pad=number) for ref, number in differ)))
    _shelve(design, brd.shelf, [device for _part, device in sch.parts.values()], sch.shelf)


def _rename_nets(design, sch, brd):
    """Our netlist's names for the board's nets. EAGLE has one name for both files, so it goes by name; what has no name of
    its own on the sheet is called after its pins with us. Returns the pads whose nets differ."""
    from .eagle_xml import barred

    board, rules = design.board, design.rules
    new, taken = {}, set(sch.names.values())
    for name, ours in sch.names.items():
        new[barred(name)] = ours
    for name in board.nets:  # (only the board has it)
        if name not in new:
            made, count = name, 1
            while made in taken:
                count += 1
                made = "%s_board%s" % (name, count if count > 2 else "")
            new[name] = made
            taken.add(made)
    board.nets = list(dict.fromkeys(new[name] for name in board.nets))
    copper = board.tracks + board.vias + board.zones + board.graphics
    for one in board.footprints:
        copper += one.pads + one.graphics
    for one in copper:
        if one.net:
            one.net = new.get(one.net, one.net)
    rules.assignments = {new.get(name, name): classes for name, classes in rules.assignments.items()}
    nets, differ = sch.netlist, []
    for one in board.footprints:
        for pad in one.pads:
            key = (one.reference, pad.number)
            if pad.number and one.reference in nets.parts and pad.net != nets.pads.get(key, ""):
                ours = nets.pads.get(key, "")
                alone = {two[0] for two in nets.nets.get(ours, ())} == {one.reference} and ours not in taken
                if pad.net or not alone:
                    differ.append(key)
                else:  # (a pin on nothing: our netlist gives it a net of its own)
                    pad.net = ours
                    if pad.net not in board.nets:
                        board.nets.append(pad.net)
    return sorted(set(differ))


def _classes_of(design, sch, names):
    """Without a board the net classes come from the schematic's file."""
    for node in sch.node.inside("classes", "class"):
        number = node.get("number")
        name = node.get("name")
        one = design.rules.classes[0]
        if number != "0":
            one = one.copy()
            one.name, one.priority = name or "class %s" % number, int(node.number("number"))  # no-tr
            design.rules.classes.append(one)
        one.track = node.nm("width", 0) or one.track
        one.via_drill = node.nm("drill", 0) or one.via_drill
        one.via = max(one.via, one.via_drill + 300_000)
        for clearance in node.all("clearance"):
            if clearance.get("class") == number:
                one.clearance = clearance.nm("value", 0) or one.clearance
    known = {one.name for one in design.rules.classes}
    design.rules.assignments = {net: [name] for net, name in names.items() if name in known}


def _shelve(design, shelf, devices, more=None):
    """The packages that the parts use, in the design's own library: the board can be made again from the schematic."""
    out = design.library
    known = {one.id for one in out.footprints}
    for device in devices:
        if not device.package:
            continue
        wanted = model.field_value(device.symbol, "Footprint")
        if wanted in known:
            continue
        for one in (shelf, more):
            if one is None:
                continue
            try:
                found, _key = one.footprint(device.key[0], device.key[1], device.package)
            except EagleFileError:
                continue
            if found is not None:
                made = found.copy()
                made.library, _colon, made.name = wanted.partition(":")
                out.footprints.append(made)
                known.add(wanted)
                break
