# SPDX-License-Identifier: LGPL-2.1-or-later
"""A part as a website hands it out: a zip with KiCad or EAGLE files and a STEP file, made into one part.

    look("LM317.zip") -> Found            what is in it, nothing unpacked: found.electronic, found.steps
    paths, notes = unpack("LM317.zip", folder)      the files we know, into an empty folder of our own
    opened = read("LM317.zip", folder)    opened.library (symbols and footprints joined, the STEP file as the footprint's
                                          3D model), opened.notes, opened.loose (footprints whose 3D model has no place yet)

A zip comes from outside: only files of the kinds below are unpacked, never through a path that leads out of the folder, no
links, not more than the limits, whatever its table of contents says; nothing in it is run."""

import re
import stat
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import model as m
from ..i18n import tjoin, tr, trn

SYMBOLS, PRINTS, EAGLE, STEPS = ".kicad_sym", ".kicad_mod", ".lbr", (".step", ".stp")
WANTED = (SYMBOLS, PRINTS, EAGLE) + STEPS
OLD = (".lib", ".mod", ".dcm")  # KiCad 5 and older
MOST_FILES = 5000  # entries of a zip
MOST_ONE, MOST_ALL = 150 << 20, 400 << 20  # bytes, unpacked
_BAD = re.compile(r'[\x00-\x1f<>:"|?*\\]')


class ZipError(ValueError):
    """Why this zip is not opened: its text is for the person."""


@dataclass
class Found:
    """The names of a zip's files that matter here."""

    names: list = field(default_factory=list)
    old: list = field(default_factory=list)

    def of(self, *endings):
        return [one for one in self.names if one.lower().endswith(endings)]

    @property
    def electronic(self):
        """A symbol or a footprint is in it, or files of an old KiCad that only we can say something about."""
        return bool(self.of(SYMBOLS, PRINTS, EAGLE) or self.old)

    @property
    def steps(self):
        return self.of(*STEPS)


@dataclass
class Opened:
    library: m.Library
    notes: list = field(default_factory=list)
    loose: set = field(default_factory=set)  # ids of the footprints whose 3D model has no place of its own yet


def _open(path):
    name = Path(path).name
    try:
        box = zipfile.ZipFile(path)
    except FileNotFoundError:
        raise ZipError(tr("{path} is not there.", path=path)) from None
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError) as exc:
        raise ZipError(tr("{name} is no zip file that can be read ({error}).", name=name, error=str(exc))) from None
    if len(box.infolist()) > MOST_FILES:
        count = len(box.infolist())
        box.close()
        raise ZipError(trn("{name} holds {n} file: that is no part from a website.", "{name} holds {n} files: that is no part from a website.", count, name=name))
    return box


def _safe(name):
    """The path inside the zip as parts of our own, or None when it leads out of the folder."""
    text = name.replace("\\", "/")
    if text.startswith("/") or re.match(r"[A-Za-z]:", text):
        return None
    parts = [one for one in PurePosixPath(text).parts if one not in ("", ".")]
    if not parts or ".." in parts or len(parts) > 20:
        return None
    return [_BAD.sub("_", one).rstrip(" .")[-120:] or "_" for one in parts]


def _hidden(parts):
    return any(one.startswith(("._", "__MACOSX")) for one in parts)


def look(path):
    """What is in a zip, from its table of contents. Raises ZipError."""
    out = Found()
    with _open(path) as box:
        for one in box.infolist():
            parts = _safe(one.filename)
            if one.is_dir() or parts is None or _hidden(parts):
                continue
            low = parts[-1].lower()
            if low.endswith(WANTED):
                out.names.append("/".join(parts))
            elif low.endswith(OLD):
                out.old.append("/".join(parts))
    return out


def unpack(path, folder):
    """The files of our kinds into `folder` (there, empty and ours): ([Path], [sentences])."""
    folder, out, notes, total = Path(folder), [], [], 0
    name = Path(path).name
    with _open(path) as box:
        for one in box.infolist():
            if one.is_dir() or not one.filename.lower().endswith(WANTED):
                continue
            parts = _safe(one.filename)
            if parts is None:
                notes.append(tr("Left out, because its path leads out of the zip: {file}.", file=one.filename[:80]))
                continue
            if _hidden(parts):
                continue
            if stat.S_ISLNK(one.external_attr >> 16):
                notes.append(tr("Left out, because it is only a link: {file}.", file=parts[-1]))
                continue
            if one.flag_bits & 1:
                raise ZipError(tr("{name} is locked with a password: unpack it yourself first.", name=name))
            place = folder.joinpath(*parts)
            if place.exists():
                continue
            size = 0
            try:
                place.parent.mkdir(parents=True, exist_ok=True)
                with box.open(one) as come, open(place, "wb") as go:
                    while True:
                        block = come.read(1 << 20)
                        if not block:
                            break
                        size += len(block)
                        total += len(block)
                        if size > MOST_ONE or total > MOST_ALL:  # (what comes out counts, not what the zip says of itself)
                            raise ZipError(tr("{name} is too big when unpacked (over {size} MB).", name=name, size=(MOST_ONE if size > MOST_ONE else MOST_ALL) >> 20))
                        go.write(block)
            except (zipfile.BadZipFile, OSError, EOFError, NotImplementedError, RuntimeError, zlib.error) as exc:
                raise ZipError(tr("{name} is damaged: {file} cannot be unpacked ({error}).", name=name, file=parts[-1], error=str(exc))) from None
            out.append(place)
    return out, notes


# --------------------------------------------------------------------------------------------- one part of many files
def read(path, folder):
    """The part (or parts) in a zip as Opened. Raises ZipError with a sentence."""
    name = Path(path).name
    found = look(path)
    paths, notes = unpack(path, folder)
    kicad = [one for one in paths if one.suffix.lower() in (SYMBOLS, PRINTS)]
    eagle = [one for one in paths if one.suffix.lower() == EAGLE]
    steps = [one for one in paths if one.suffix.lower() in STEPS]
    if not kicad and not eagle:
        if found.old:
            raise ZipError(tr("{name} has only files of KiCad 5 and older. Download the part for KiCad 6 or newer, or for EAGLE.", name=name))
        raise ZipError(tr("{name} holds no KiCad or EAGLE part, only a 3D model.", name=name) if steps else tr("{name} holds no KiCad or EAGLE part.", name=name))
    library = m.Library(name=Path(path).stem, source=name)
    broken = []
    _kicad(library, kicad, folder, broken)
    if eagle and not (library.symbols and library.footprints):
        _eagle(library, eagle, broken, notes)
    if not library.symbols and not library.footprints:
        raise ZipError(tr("{name} cannot be read: {error}", name=name, error=tjoin("; ", broken) or tr("its files are empty")))
    notes += [tr("Left out: {what}", what=one) for one in broken]
    opened = Opened(library, notes)
    _join(opened)
    _models(opened, steps)
    return opened


def read_library(path):
    """(Library, report) for files.read_library(): without the 3D model, whose file is gone with the folder."""
    import tempfile
    from types import SimpleNamespace

    with tempfile.TemporaryDirectory(prefix="fission180-part-") as folder:
        opened = read(path, folder)
    for one in opened.library.footprints:
        if one.models:
            opened.notes.append(tr("{name}: its 3D model is not taken along here.", name=one.name))
        one.models = []
    return opened.library, SimpleNamespace(notes=opened.notes)


def _newest_first(path, folder):
    """The part's file for the newest KiCad first: websites put one for each version into the zip."""
    inside = path.relative_to(folder)
    numbers = [int(n) for n in re.findall(r"(?i)kicad[ _-]*v?(\d+)", str(inside))]
    return -max(numbers, default=0), len(inside.parts), str(inside)


def _kicad(library, paths, folder, broken):
    from .kicad import project

    for path in sorted(paths, key=lambda one: _newest_first(one, folder)):
        try:
            one, _report = project.open_library(path)
        except ValueError as problem:
            broken.append("%s: %s" % (path.name, problem))
            continue
        have = {s.name.lower() for s in library.symbols}
        library.symbols += [s for s in one.symbols if s.name.lower() not in have]
        prints = {f.name.lower() for f in library.footprints}
        library.footprints += [f for f in one.footprints if f.name.lower() not in prints]
        library.version = max(library.version, one.version)
    for one in library.symbols + library.footprints:
        one.library = library.name


def _eagle(library, paths, broken, notes):
    from . import eagle

    for path in paths:
        try:
            one, report = eagle.read_library(path)
        except ValueError as problem:
            broken.append("%s: %s" % (path.name, problem))
            continue
        # (only a half of it was there for KiCad: the whole part is EAGLE's)
        library.symbols, library.footprints, library.parts = one.symbols, one.footprints, one.parts
        for each in one.symbols + one.footprints:
            each.library = library.name
        for each in one.parts:
            each.symbol = "%s:%s" % (library.name, each.symbol.split(":", 1)[-1])
            each.footprint = "%s:%s" % (library.name, each.footprint.split(":", 1)[-1]) if each.footprint else ""
        library.license = library.license or one.license
        notes += report.notes
        return


def _join(opened):
    """Every symbol gets its footprint out of the same zip."""
    library = opened.library
    prints = library.footprints
    if library.parts:
        return
    for one in library.symbols:
        if one.power:
            continue
        wanted = m.field_value(one, "Footprint").split(":")[-1].strip()
        fits = [f for f in prints if f.name.lower() == wanted.lower()] if wanted else []
        if not fits and len(prints) == 1:
            fits = prints
        if not fits and prints:
            pins = {pin.number for pin in one.pins}
            fits = [f for f in prints if pins and pins <= {pad.number for pad in f.pads}]
            if len(fits) > 1:
                opened.notes.append(trn("{part}: {n} footprint fits; it has {footprint} now, the others come along.", "{part}: {n} footprints fit; it has {footprint} now, the others come along.", len(fits), part=one.name, footprint=fits[0].name))
        if fits:
            m.set_field(one, "Footprint", fits[0].id)
        elif prints:
            opened.notes.append(tr("{part}: none of the zip's footprints has all of its pins.", part=one.name))


def _stem(text):
    return re.split(r"[/\\]", text)[-1].rsplit(".", 1)[0].lower()


def _models(opened, steps):
    """The STEP file becomes the footprint's 3D model, where the footprint's file puts it, if that says so."""
    library = opened.library
    by = {one.stem.lower(): one for one in steps}
    lost = 0
    for one in library.footprints:
        said = one.models[0] if one.models else None
        step = by.get(_stem(said.path)) if said is not None else None
        step = step or by.get(one.name.lower()) or (steps[0] if len(steps) == 1 else None)
        if step is None:
            lost += bool(steps)
            one.models = []
            continue
        if said is None:
            opened.loose.add(one.id)
            said = m.Model3D()
        said.path = str(step)
        one.models = [said]
    if library.footprints and not steps:
        opened.notes.append(tr("There is no STEP file in it: the part has no 3D model."))
    elif lost:
        opened.notes.append(trn("{n} footprint has no 3D model: which of the {count} STEP files belongs to it is not stated.", "{n} footprints have no 3D model: which of the {count} STEP files belongs to it is not stated.", lost, count=len(steps)))
