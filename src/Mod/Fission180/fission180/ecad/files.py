# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics files of other programs: which program a file is of, and its reader (no window: electronics_files.py).

    kind_of("Lamp.sch") -> "eagle"                   told apart by what is in it: KiCad 5 and EAGLE both end in .sch
    design, report = read("Lamp.kicad_pro", tell)    a whole design
    library, report = read_library("Mine.kicad_sym")

`tell(fraction, text)` is called between the steps of a long reading; what it raises stops the reading.

A new program is one line in READERS: its module has open_project(path, tell=None) -> (model.Design, report) and
open_library(path) -> (model.Library, report), where `report.notes` are sentences for the person."""

import importlib
from pathlib import Path

DESIGN, LIBRARY = "design", "library"
READERS = {  # program: (its name for the person, the module)
    "kicad": ("KiCad", "kicad.project"),
    "eagle": ("EAGLE", "eagle"),
}
# ending: (design or library, the program when the ending alone says it)
ENDINGS = {
    ".kicad_pro": (DESIGN, "kicad"), ".kicad_sch": (DESIGN, "kicad"), ".kicad_pcb": (DESIGN, "kicad"),
    ".pro": (DESIGN, ""), ".sch": (DESIGN, ""), ".brd": (DESIGN, ""),
    ".kicad_sym": (LIBRARY, "kicad"), ".kicad_mod": (LIBRARY, "kicad"), ".pretty": (LIBRARY, "kicad"),
    ".lib": (LIBRARY, ""), ".lbr": (LIBRARY, ""),
}  # fmt: skip


class FileError(ValueError):
    """A file that cannot be read: its text is for the person."""


def ending(path):
    return Path(str(path).rstrip("/\\")).suffix.lower()


def is_ours(path):
    """By its ending alone: may this be an electronics file?"""
    return ending(path) in ENDINGS


def is_library(path):
    return ENDINGS.get(ending(path), ("", ""))[0] == LIBRARY


ORDER = (".kicad_pro", ".pro", ".kicad_sch", ".sch", ".kicad_pcb", ".brd")


def one_each(paths):
    """The files to open of those that were dropped: a design's schematic, board and project file are one design."""
    best = {}
    for path in paths:
        if ending(path) in ORDER:
            key = str(Path(path).with_suffix(""))
            if key not in best or ORDER.index(ending(path)) < ORDER.index(ending(best[key])):
                best[key] = path
    return [path for path in paths if ending(path) not in ORDER or best[str(Path(path).with_suffix(""))] == path]


def project_in(folder):
    """The project file in a folder that was dropped, or "" (none, or several: the person says which)."""
    try:
        found = [one for one in Path(folder).iterdir() if one.suffix.lower() == ".kicad_pro" and one.is_file()]
    except OSError:
        return ""
    return str(found[0]) if len(found) == 1 else ""


def kind_of(path):
    """ "kicad", "eagle", or "" when the file is of neither (another program's .sch, a SPICE .lib, a Qt .pro)."""
    path = Path(path)
    known = ENDINGS.get(ending(path))
    if known is None:
        return ""
    if known[1]:
        return known[1]
    if ending(path) == ".pro":  # (KiCad 5's: plain settings; what stands beside it tells)
        return "kicad" if any(path.with_suffix(one).is_file() for one in (".sch", ".kicad_sch", ".kicad_pcb")) else ""
    try:
        with open(path, "rb") as file:
            start = file.read(4096)
    except OSError:
        return ""
    if start.lstrip(b"\xef\xbb\xbf \t\r\n").startswith((b"EESchema", b"PCBNEW")):
        return "kicad"
    if b"<eagle" in start or b"eagle.dtd" in start or start[:1] == b"\x10" and start[1:2] in (b"\x00", b"\x80"):
        return "eagle"  # (0x10: EAGLE 5 and older, not XML: the reader says what to do with it)
    return ""


def reader(path):
    """(the program's name, its module) for a file. Raises FileError with a sentence."""
    name = Path(str(path).rstrip("/\\")).name
    if not Path(path).exists():
        raise FileError("There is no file %s." % path)
    kind = kind_of(path)
    if not kind:
        raise FileError("%s is no electronics file that can be read here: KiCad's and EAGLE's can." % name)
    title, module = READERS[kind]
    try:
        return title, importlib.import_module("." + module, __package__)
    except ModuleNotFoundError as exc:
        raise FileError("%s is a file of %s: those cannot be opened yet." % (name, title)) from exc


def _call(work, path):
    try:
        return work()
    except FileError:
        raise
    except (ValueError, OSError) as exc:
        name = Path(path).name
        said = str(exc)
        raise FileError(said if name in said else "%s: %s" % (name, said)) from exc


def read(path, tell=None):
    """(Design, report) of a design's file, or of the project it belongs to. Raises FileError."""
    if is_library(path):
        raise FileError("%s is a library, not a design." % Path(path).name)
    module = reader(path)[1]
    return _call(lambda: module.open_project(path, tell), path)


def read_library(path):
    """(Library, report). Raises FileError."""
    if not is_library(path):
        raise FileError("%s is no library." % Path(path).name)
    module = reader(path)[1]
    return _call(lambda: module.open_library(path), path)


def board_first(path, design):
    """Which editor to show: the board for a board's file, or when there is no schematic to show."""
    sheets = design.schematic.sheets.values()
    empty = not any(sheet.symbols or sheet.wires or sheet.sheets or sheet.graphics or sheet.labels for sheet in sheets)
    return ending(path) in (".kicad_pcb", ".brd") or empty and bool(design.board.footprints or design.board.graphics)


def add_library(design, library):
    """Puts a library's symbols, footprints and parts into the design's own, over those of the same name: (new, replaced)."""
    new = replaced = 0
    for mine, theirs in ((design.library.symbols, library.symbols), (design.library.footprints, library.footprints),
                         (design.library.parts, library.parts)):  # fmt: skip
        place = {_name(one): n for n, one in enumerate(mine)}
        for one in theirs:
            if _name(one) in place:
                mine[place[_name(one)]] = one.copy()
                replaced += 1
            else:
                place[_name(one)] = len(mine)
                mine.append(one.copy())
                new += 1
    return new, replaced


def _name(one):
    return getattr(one, "id", "") or one.name


def summary(design):
    """ "320 parts on 17 sheets, a board of 4 copper layers" """
    sheets, board = design.schematic.sheets.values(), design.board
    symbols = {one.uid for sheet in sheets for one in sheet.symbols if not one.symbol.startswith("power:")}
    parts = max(len(board.footprints), 0) or len(symbols)
    said = ["%d part%s" % (parts, "" if parts == 1 else "s")]
    if symbols:
        said.append("%d schematic sheet%s" % (len(sheets), "" if len(sheets) == 1 else "s"))
    if board.footprints or board.tracks or board.graphics:
        said.append("a board of %d copper layers" % len(board.copper))
    return ", ".join(said)
