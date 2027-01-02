# SPDX-License-Identifier: LGPL-2.1-or-later
"""Electronics files of other programs: which program a file is of, and its reader (no window: electronics_files.py).

    kind_of("Lamp.sch") -> "eagle"                   told apart by what is in it: KiCad 5 and EAGLE both end in .sch
    design, report = read("Lamp.kicad_pro", tell)    a whole design
    library, report = read_library("Mine.kicad_sym")

`tell(fraction, text)` is called between the steps of a long reading; what it raises stops the reading.

A new program is one line in READERS, with the names of two functions of its module: design(path) -> (model.Design, report)
and library(path) -> (model.Library, report), where `report.notes` are sentences for the person."""

import importlib
import time
from pathlib import Path
from ..i18n import tfmt, tjoin, tr, trn

DESIGN, LIBRARY = "design", "library"
READERS = {  # program: (its name for the person, the module, its function for a design, for a library)
    "kicad": ("KiCad", "kicad.project", "open_project", "open_library"),
    "eagle": ("EAGLE", "eagle", "open_design", "read_library"),
    "zip": (tr("A part's zip"), "zipped", "", "read_library"),
}
# ending: (design or library, the program when the ending alone says it)
ENDINGS = {
    ".kicad_pro": (DESIGN, "kicad"), ".kicad_sch": (DESIGN, "kicad"), ".kicad_pcb": (DESIGN, "kicad"),
    ".pro": (DESIGN, ""), ".sch": (DESIGN, ""), ".brd": (DESIGN, ""),
    ".kicad_sym": (LIBRARY, "kicad"), ".kicad_mod": (LIBRARY, "kicad"), ".pretty": (LIBRARY, "kicad"),
    ".lib": (LIBRARY, ""), ".lbr": (LIBRARY, ""), ".zip": (LIBRARY, ""),
}  # fmt: skip


class FileError(ValueError):
    """A file that cannot be read: its text is for the person."""


def ending(path):
    return Path(str(path).rstrip("/\\")).suffix.lower()


def is_ours(path):
    """By its ending: may this be an electronics file? A zip has all kinds of things: it is looked into."""
    return ending(path) in ENDINGS and (ending(path) != ".zip" or kind_of(path) == "zip")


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
    if ending(path) == ".zip":
        from . import zipped

        try:
            return "zip" if zipped.look(path).electronic else ""
        except zipped.ZipError:
            return ""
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


def reader(path, what=DESIGN):
    """The function that reads this file. Raises FileError with a sentence."""
    name = Path(str(path).rstrip("/\\")).name
    if not Path(path).exists():
        raise FileError(tr("There is no file {file}.", file=path))
    kind = kind_of(path)
    if not kind:
        raise FileError(tr("{file} is no electronics file that can be read here: KiCad's and EAGLE's can.", file=name))
    _title, module, design, library = READERS[kind]
    return getattr(importlib.import_module("." + module, __package__), design if what == DESIGN else library)


def _call(work, path):
    try:
        return work()
    except FileError:
        raise
    except (ValueError, OSError) as exc:
        name = Path(path).name
        said = str(exc)
        raise FileError(said if name in said else tfmt("{file}: {problem}", file=name, problem=said)) from exc


def read(path, tell=None):
    """(Design, report) of a design's file, of the project it belongs to, or of a KiCad project's folder. Raises FileError."""
    if Path(path).is_dir() and not is_library(path):
        path = project_in(path) or path
    if is_library(path):
        raise FileError(tr("{file} is a library, not a design.", file=Path(path).name))
    work = reader(path)
    if work.__name__ == "open_project":
        return _call(lambda: work(path, tell), path)
    if tell:
        tell(0.05, tr("The files"))
    design, report = _call(lambda: work(path), path)
    _pour(design, report, tell)
    return design, report


POUR_S = 60  # longer than this nobody waits for a file to open
_NOT_POURED = "An EAGLE file holds only the outlines"  # no-tr (eagle_brd's note: not true any more once they are poured)


def _pour(design, report, tell):
    """EAGLE's files say where copper is poured, not what it covers: worked out here, so that the board is as it was."""
    if not any(zone.keepout is None and not zone.filled for zone in design.board.zones):
        return
    from . import pour

    end = time.monotonic() + POUR_S

    def progress(done, steps, _text=""):
        if tell:
            tell(0.4 + 0.5 * done / max(steps, 1), tr("The copper pours"))

    try:
        stopped = pour.fill(design, progress=progress, cancel=lambda: time.monotonic() > end).stopped
    except Exception:
        stopped = True
    if not stopped:
        report.notes = [one for one in report.notes if not one.startswith(_NOT_POURED)]


def read_library(path):
    """(Library, report). Raises FileError."""
    if not is_library(path):
        raise FileError(tr("{file} is no library.", file=Path(path).name))
    work = reader(path, LIBRARY)
    return _call(lambda: work(path), path)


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
    said = [trn("{n} part", "{n} parts", parts)]
    if symbols:
        said.append(trn("{n} schematic sheet", "{n} schematic sheets", len(sheets)))
    if board.footprints or board.tracks or board.graphics:
        said.append(tr("a board of {count} copper layers", count="%d" % (len(board.copper)),))
    return tjoin(", ", said)
