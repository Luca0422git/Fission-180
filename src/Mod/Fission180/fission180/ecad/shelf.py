# SPDX-License-Identifier: LGPL-2.1-or-later
"""Libraries on this computer that every design can search: folders of KiCad files (the person's own, a team's, those of an
installed KiCad) and single files. They are read where they are, and only what is asked for.

    place = Place("KiCad 9", "/usr/share/kicad", cache="/.../kicad9.json")
    place.refresh(tell)                     looks what is new; the first time 20,000 symbols in some seconds (no window needed)
    shelves = Shelves([place, ...])
    rows = shelves.search("lm317 to-220")   [Row], the closest first; some thousandths of a second
    loan = shelves.fetch(rows[0])           Loan: a small Library with that symbol, its footprint and the Part; loan.thing
    lib_ops.bring(design, loan)             a copy of it in the design

An index is a cache: {file: (size, time, rows)}. It can be deleted. What a symbol is called, its words and where it stands in its
file is found without reading the drawings; a file that is written otherwise than KiCad does it is read as a whole."""

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import model as m
from ..i18n import tjoin, tr

FORMAT = 2  # of the cache: another number and it is made again
_TOP = re.compile(rb'\n(?:\t|  )\(symbol "((?:[^"\\]|\\.)*)"')
_INSIDE = re.compile(
    rb'\n(?:\t\t|    )\((?:property "((?:[^"\\]|\\.)*)"\s+"((?:[^"\\]|\\.)*)"|extends "((?:[^"\\]|\\.)*)"|(power)|(symbol))'
)
_VERSION = re.compile(rb"\(version\s+(\d+)\)")
_FIELDS = {  # the field in the file, its lower case name without signs: what we call it
    "reference": "prefix", "value": "value", "footprint": "footprint", "description": "description", "kidescription": "description",
    "kikeywords": "keywords", "kifpfilters": "filters", "mpn": "number", "manufacturerpartnumber": "number", "mfrpartnumber": "number",
    "manufacturer": "maker", "manufacturername": "maker", "mfr": "maker", "license": "license", "source": "source",
    "supplier": "supplier", "suppliername": "supplier", "vendor": "supplier", "productpage": "link", "supplierlink": "link", "category": "category",
}  # fmt: skip
_KEEP = (
    "name", "prefix", "value", "footprint", "description", "keywords", "filters", "number", "maker", "license", "source", "extends", "power",
    "part", "category", "supplier", "link", "start", "end",
)  # fmt: skip


class ShelfError(ValueError):
    """Its text is for the person."""


class Row:
    """A symbol of a library (or one of EAGLE's devices: `part`), as the index knows it."""

    __slots__ = _KEEP + ("place", "library", "file", "said", "low")

    def __init__(self, values, place, library, file):
        for key in _KEEP:
            setattr(self, key, values.get(key, 0 if key in ("start", "end") else ""))
        self.place, self.library, self.file = place, library, file
        self.low = self.title.lower()
        self.said = " ".join((
            self.low, self.name, library, self.description, self.keywords, self.value, self.number, self.maker, self.footprint.split(":")[-1], self.category, self.supplier,
        )).lower()  # fmt: skip

    @property
    def title(self):
        return self.part or self.name

    @property
    def id(self):
        """ "Regulator_Linear:LM317_TO-220": what it is called in KiCad, and in the design's copy."""
        return "%s:%s" % (self.library, self.title)


@dataclass
class Loan:
    """A part of a library with all that belongs to it, to copy into a design."""

    library: m.Library
    thing: object  # the Part, or the Symbol for a power symbol
    id: str = ""  # Row.id
    title: str = ""  # of the Place it is from
    notes: list = field(default_factory=list)
    models: dict = field(default_factory=dict)  # {a 3D model's file on this computer: how the footprint's file names it}

    @property
    def solid(self):
        """A short text that is another one when a 3D model is another one ("": it has none)."""
        return solid_mark(self.models)

    @property
    def name(self):
        return self.thing.name


# ------------------------------------------------------------------------------------------------- reading an index
_ESCAPE = re.compile(r"\\(.)", re.S)


def _text(raw):
    text = raw.decode("utf-8", "replace")
    return _ESCAPE.sub(lambda f: {"n": "\n", "r": "", "t": " "}.get(f.group(1), f.group(1)), text) if "\\" in text else text


def _called(name):
    return _FIELDS.get("".join(c for c in name.lower() if c.isalnum()))


def scan(data):
    """[{...}] of a .kicad_sym file's bytes, or None when it is not laid out as KiCad writes it."""
    tops, out = list(_TOP.finditer(data)), []
    names = {}  # (the fields' names come again and again)
    for n, top in enumerate(tops):
        last = n + 1 == len(tops)
        end = len(data) if last else tops[n + 1].start()
        row = {"name": _text(top.group(1)), "start": top.start(), "end": 0 if last else end}
        known = False
        for found in _INSIDE.finditer(data, top.end(), end):
            key, value, extends, power, unit = found.groups()
            if unit:
                break
            if key is not None:
                known = known or key == b"Reference"
                if key not in names:
                    names[key] = _called(_text(key))
                if names[key] and value and value != b"~":
                    row.setdefault(names[key], _text(value))
            elif extends is not None:
                row["extends"] = _text(extends)
            elif power:
                row["power"] = "1"
        if not known:
            return None
        out.append(row)
    if len(out) != len({row["name"] for row in out}) or not out and b"(symbol" in data:
        return None
    return out


def _whole(library):
    """The rows of a library that was read as a whole."""
    out, parts = [], {}
    for part in library.parts:
        parts.setdefault(part.symbol, []).append(part)
    for one in library.symbols:
        row = {"name": one.name, "extends": one.extends, "power": "1" if one.power else ""}
        for each in one.fields:
            key = _called(each.name)
            if key and each.value and each.value != "~":
                row.setdefault(key, each.value)
        devices = [dict(row)] if one.id not in parts else []
        for part in parts.get(one.id, ()):  # (EAGLE's devices)
            more = {"part": part.name, "description": part.description or row.get("description", ""), "footprint": part.footprint, "value": part.value}
            more.update({_called(k): v for k, v in part.fields.items() if _called(k)})
            devices.append(dict(row, **more))
        out += [{k: v for k, v in each.items() if v} for each in devices]
    return out


class Place:
    """A folder (or one file) with libraries in it. `off`: names of libraries in it that are not searched. `own`: the person's
    own, whose finds come first."""

    def __init__(self, title, path, cache="", on=True, off=(), key="", own=False):
        self.title, self.path, self.cache, self.on, self.off = title, Path(path), cache, on, set(off)
        self.key, self.own = key or str(path), own
        self.lend = None  # function(file, self): told of every 3D model's file that is about to be used
        self.rows, self.files, self.prints, self.missing, self.ready = [], {}, {}, "", False
        self._read = {}  # {file: (stamp, Library)} of the few that were read as a whole
        self._broken = {}

    # -- what is there
    def _listing(self):
        """({library: its .kicad_sym or .lbr}, {library: its .pretty folder})."""
        path = self.path
        low = path.suffix.lower()
        if path.is_file():
            if low == ".kicad_mod":
                return {}, {path.parent.stem if path.parent.suffix.lower() == ".pretty" else path.stem: path}
            pretty = path.with_suffix(".pretty")
            return {path.stem: path}, {path.stem: pretty} if pretty.is_dir() else {}
        if not path.is_dir():
            raise ShelfError(tr("{path} is not there.", path=path))
        if low == ".pretty":
            return {}, {path.stem: path}
        symbols, prints = {}, {}
        for folder in (path, path / "symbols", path / "footprints"):
            for one in sorted(folder.iterdir()) if folder.is_dir() else ():
                low = one.suffix.lower()
                if one.name.startswith("."):
                    continue
                if low in (".kicad_sym", ".lbr") and one.is_file():
                    symbols.setdefault(one.stem, one)
                elif low == ".pretty" and one.is_dir():
                    prints.setdefault(one.stem, one)
        return symbols, prints

    def refresh(self, tell=None):
        """Reads what is new or changed; True when something is. A folder that is not there: `missing` says so, nothing stops."""
        try:
            symbols, prints = self._listing()
        except (ShelfError, OSError) as exc:
            said = str(exc) if isinstance(exc, ShelfError) else tr("{path} cannot be read ({error}).", path=self.path, error=exc.strerror)
            changed = self.missing != said or not self.ready
            self.missing, self.rows, self.files, self.prints, self.ready = said, [], {}, {}, True
            return changed
        old = self.files or self._load()
        files, broken, fresh = {}, {}, set(old) != {str(one) for one in symbols.values()}
        for n, (name, file) in enumerate(symbols.items()):
            if tell is not None:
                tell(n / len(symbols), name)
            key = str(file)
            try:
                stamp = _stamp(file)
                if key not in old or old[key]["stamp"] != stamp:
                    fresh = True
                    old[key] = dict(self._index(file), stamp=stamp, name=name)
                files[key] = old[key]
            except (OSError, ValueError) as exc:
                broken[name] = str(exc)
        changed = fresh or not self.ready or bool(self.missing) or prints != self.prints
        if changed:
            self.rows = [Row(values, self, one["name"], file) for file, one in files.items() for values in one["rows"]]
        self.files, self.prints, self._broken, self.missing, self.ready = files, prints, broken, "", True
        if fresh:
            self._save()
        return changed

    def gone(self):
        """The folder is not there, and the last time there were libraries in it."""
        return bool(self.missing and self._load())

    def _index(self, file):
        if file.suffix.lower() == ".lbr":
            return {"rows": _whole(self._library(file)), "version": 0}
        data = file.read_bytes()
        rows = scan(data)
        version = _VERSION.search(data, 0, 4000)
        return {"rows": _whole(self._library(file)) if rows is None else rows, "version": int(version.group(1)) if version else 0}

    def _load(self):
        try:
            with open(self.cache, encoding="utf-8") as file:
                said = json.load(file)
            if said["format"] == FORMAT and said["path"] == str(self.path):
                for one in said["files"].values():
                    one["stamp"], one["name"], one["version"] + 0
                    if any(type(value) is not str and key not in ("start", "end") for row in one["rows"] for key, value in row.items()):
                        return {}
                return said["files"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass  # (none yet, or not whole: it is made again)
        return {}

    def _save(self):
        if not self.cache:
            return
        beside = "%s.%d.new" % (self.cache, os.getpid())
        try:
            os.makedirs(os.path.dirname(self.cache), exist_ok=True)
            with open(beside, "w", encoding="utf-8") as file:
                json.dump({"format": FORMAT, "path": str(self.path), "files": self.files}, file, separators=(",", ":"))
            os.replace(beside, self.cache)
        except OSError:
            pass  # (only a cache: next time it is read again)

    @property
    def problems(self):
        return ([self.missing] if self.missing else []) + ["%s: %s" % one for one in self._broken.items()]

    def names(self):
        """The libraries in it, sorted."""
        return sorted({one["name"] for one in self.files.values()} | set(self.prints), key=str.lower)

    # -- one thing of it
    def _library(self, file):
        """A file read as a whole; the last few stay in memory."""
        from . import files

        file = Path(file)
        key, stamp = str(file), _stamp(file)
        if key not in self._read or self._read[key][0] != stamp:
            library, _report = files.read_library(file)
            while len(self._read) > 3:
                self._read.pop(next(iter(self._read)))
            self._read[key] = (stamp, library)
        return self._read[key][1]

    def symbol(self, row):
        """The Symbol of a row, whole (one that is drawn as another: with that drawing)."""
        from .kicad import sym

        here = self.files.get(row.file)
        if not row.start or here is None or here["stamp"] != _stamp(row.file):
            library = self._library(row.file)
            found = next((one for one in library.symbols if one.name == row.name), None)
            if found is None:
                raise ShelfError(tr("{symbol} is not in the library {library} any more.", symbol=row.name, library=row.library))
            made = sym.resolved(library.symbols, found).copy()
        else:
            rows, chain, name = {one["name"]: one for one in here["rows"]}, [], row.name
            while name and len(chain) < 50:
                if name not in rows:
                    raise ShelfError(tr("it is drawn as {name}, which is not in the library {library}", name=name, library=row.library))
                chain.append(self._cut(row, rows[name]))
                name = chain[-1].extends
            if here["version"] < sym.EMPTY:
                for one in chain:
                    sym.no_tilde(one)
            made = sym.resolved(chain, chain[0]).copy()
        made.library = row.library
        return made

    def _cut(self, row, values):
        """One symbol out of its file, without reading the rest."""
        from .kicad import sexpr, sym

        with open(row.file, "rb") as file:
            file.seek(values["start"])
            text = file.read(values["end"] - values["start"] if values.get("end") else -1).decode("utf-8", "replace")
        tree = sexpr.parse("(x " + text + (")" if values.get("end") else ""))  # (the last one brings the file's own ")" along)
        return sym.read_symbol(tree[1], row.library)

    def footprint(self, library, name):
        """The Footprint of that library and name, or None."""
        from .kicad import project

        folder = self.prints.get(library)
        if folder is not None:
            file = folder if folder.is_file() else folder / (name + ".kicad_mod")
            if file.stem == name and file.is_file():
                found = project.open_library(file)[0].footprints[0]
                found.library = library
                return found
        for file, one in self.files.items():
            if one["name"] == library and file.lower().endswith(".lbr"):
                return next((two.copy() for two in self._library(file).footprints if two.name == name), None)
        return None

    def print_names(self):
        """The ids of all footprints in folders: only the folders are read."""
        out = []
        for library, folder in self.prints.items():
            if library in self.off:
                continue
            try:
                names = [folder.name] if folder.is_file() else os.listdir(folder)
            except OSError:
                continue
            out += ["%s:%s" % (library, one[:-10]) for one in names if one.endswith(".kicad_mod")]
        return out

    def model_file(self, library, path):
        """The STEP file of a footprint's 3D model on this computer, "" when it is not there: where its path says, else beside the
        footprints (so a library folder can be moved)."""
        text = path.replace("\\", "/")
        name = text.rsplit("/", 1)[-1]
        names = [name] if name.lower().endswith((".step", ".stp")) else [name.rsplit(".", 1)[0] + one for one in (".step", ".stp", ".STEP")]
        root = self.path if self.path.is_dir() and self.path.suffix.lower() != ".pretty" else self.path.parent
        folders = []
        found = re.match(r"\$[{(](KICAD\d*_3DMODEL_DIR|KISYS3DMOD)[})]/(.*)", text)
        if found:
            folders.append((root / "3dmodels" / found.group(2)).parent)
        elif os.path.isabs(text):
            folders.append(Path(text).parent)
        elif not text.startswith("$"):
            folders.append((root / text).parent)
        folders += [root / (library + ".3dshapes"), root]
        return next((str(folder / one) for folder in folders if ".." not in folder.parts for one in names if (folder / one).is_file()), "")


    def find_models(self, footprint):
        """The 3D models' paths become files on this computer, where they are there: {file: how it was called}."""
        out = {}
        for one in footprint.models:
            file = self.model_file(footprint.library, one.path)
            if file:
                out[file], one.path = one.path, file
                if self.lend is not None:
                    self.lend(file, self)
        return out


def _stamp(file):
    said = os.stat(file)
    return [said.st_size, said.st_mtime_ns]


_SOLIDS = {}  # {(file, size, time): its mark}
_WRITER = re.compile(rb"Open ?CASCADE STEP translator [\d. ]*|\s+")


def solid_mark(files):
    """What is in these 3D models' files, without what a STEP file says about the program and the minute that wrote it."""
    import hashlib

    marks = []
    for file in files:
        try:
            key = (str(file), *_stamp(file))
            if key not in _SOLIDS:
                data = Path(file).read_bytes()
                if data.lstrip()[:12] == b"ISO-10303-21":
                    data = _WRITER.sub(b"", data[max(data.find(b"DATA;"), 0):])
                _SOLIDS[key] = hashlib.sha1(data).hexdigest()[:12]
            marks.append(_SOLIDS[key])
        except OSError:
            marks.append("?")
    return " ".join(marks)


# ------------------------------------------------------------------------------------------------- all of them
class Shelves:
    def __init__(self, places=()):
        self.places = list(places)

    def active(self):
        return [one for one in self.places if one.on]

    def rows(self):
        for place in self.active():
            for row in place.rows:
                if row.library not in place.off:
                    yield row

    def search(self, text, limit=200, library=""):
        """The rows with all the words, the person's own first, then the closest."""
        words = text.lower().split()
        whole, out = " ".join(words), []
        for place in self.active():
            off = place.off
            for row in place.rows:
                said = row.said
                for word in words:
                    if word not in said:
                        break
                else:
                    if row.library in off or library and library != row.library:
                        continue
                    low = row.low
                    rank = 0 if not words or low == whole else 1 if low.startswith(whole) else 2 + sum(word not in low for word in words)
                    out.append((not place.own, bool(row.power), rank, len(low) if words else 0, low, len(out), row))
        out.sort()
        return [one[-1] for one in out[:limit]]

    def find(self, name):
        """The Row of "Library:Name", or of a name alone (the person's own first, then one that only one library has); None."""
        rows = [row for row in self.rows() if row.id == name]
        if not rows and ":" not in name:
            rows = [row for row in self.rows() if row.title == name] or [row for row in self.rows() if row.low == name.lower()]
            if len({row.id for row in rows}) > 1 and not any(row.place.own for row in rows):
                return None
        return min(rows, key=lambda row: not row.place.own, default=None)

    def footprint(self, name, first=None):
        """(Footprint, the Place it is in) by "Library:Name", or (None, None). `first`: the Place to look in first."""
        library, _colon, short = name.partition(":")
        for place in ([first] if first is not None else []) + [one for one in self.active() if one is not first] if short else ():
            found = place.footprint(library, short)
            if found is not None:
                return found, place
        return None, None

    def prints(self, filters="", text="", limit=300):
        """The ids of footprints that fit KiCad's filters ("R_* SOT?23*") and the words."""
        wanted = [re.compile(_glob(each)) for each in filters.lower().split()]
        words, out = text.lower().split(), set()
        for place in self.active():
            for one in place.print_names():
                low = one.lower()
                if all(word in low for word in words) and (not wanted or any(each.fullmatch(low) or each.fullmatch(low.split(":")[-1]) for each in wanted)):
                    out.add(one)
        return sorted(out, key=lambda one: (len(one), one))[:limit]

    def fetch(self, row):
        """The part of a row with its symbol, footprint and 3D model's file, as a Loan. ShelfError in words."""
        from . import lib_ops

        place, notes, models = row.place, [], {}
        try:
            symbol = place.symbol(row)
            given = next((one for one in place._library(row.file).parts if one.name == row.part), None) if row.part else None
        except (ValueError, OSError, KeyError) as exc:
            raise ShelfError(tr("{name} cannot be read: {error}", name=row.title, error=str(exc))) from None
        mine = m.Library(name=row.library, symbols=[symbol])
        lib_ops.state_origin(symbol)
        if symbol.power:
            return Loan(mine, symbol, row.id, place.title, notes)
        part = given.copy() if given is not None else lib_ops.part_of(symbol)
        part.symbol, part.category = symbol.id, part.category or row.library
        wanted, part.footprint = part.footprint, ""
        if wanted:
            try:
                found, where = self.footprint(wanted, place)
            except (ValueError, OSError) as exc:
                raise ShelfError(tr("The footprint {footprint} of {part} cannot be read: {error}", footprint=wanted, part=row.title, error=str(exc))) from None
            if found is None:
                notes.append(tr("{part}: its footprint {footprint} is in no library that is switched on: choose one.", part=part.name, footprint=wanted))
            else:
                bad = [text for serious, text in lib_ops._pad_gaps(part, symbol, found) if serious]
                if bad:  # (as KiCad's own PZT3904: the footprint its library names has not all of its pins)
                    notes.append(tr("{part}: its footprint {footprint} does not fit ({reason}): choose another one.", part=part.name, footprint=wanted, reason=tjoin(" ", bad).rstrip(".")))
                else:
                    lib_ops.state_origin(found)
                    models = where.find_models(found)
                    mine.footprints.append(found)
                    part.footprint = found.id
        mine.parts.append(part)
        return Loan(mine, part, row.id, place.title, notes, models)


# ------------------------------------------------------------------------------------------------- an installed KiCad
def installed_kicads(folders=None):
    """[(title, folder with symbols/ and footprints/)] of the KiCads on this computer, the newest first; read where they are.
    FISSION180_KICAD: the tests' own folders (none when it is empty)."""
    if folders is None and "FISSION180_KICAD" in os.environ:
        folders = [one for one in os.environ["FISSION180_KICAD"].split(os.pathsep) if one]
    if folders is None:
        folders = []
        for name in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA"):
            base = os.environ.get(name)
            if base:
                folders += _inside(Path(base) / ("Programs/KiCad" if name == "LOCALAPPDATA" else "KiCad"), "*/share/kicad")
        folders += [Path("/Applications/KiCad/KiCad.app/Contents/SharedSupport"), Path.home() / "Applications/KiCad/KiCad.app/Contents/SharedSupport"]
        folders += [Path("/usr/share/kicad"), Path("/usr/local/share/kicad"), Path("/snap/kicad/current/usr/share/kicad")]
        for base in (Path("/var/lib/flatpak"), Path.home() / ".local/share/flatpak"):
            folders += [base / "app/org.kicad.KiCad/current/active/files/share/kicad"]
        for name, value in sorted(os.environ.items()):  # (KiCad's own way to say where they are)
            if re.fullmatch(r"KICAD\d*_SYMBOL_DIR", name) and value:
                folders.append(Path(value).parent)
    out, seen = [], set()
    for folder in folders:
        try:
            first = next(iter(sorted((Path(folder) / "symbols").glob("*.kicad_sym"))), None)
            real = os.path.realpath(folder)
            if first is None or real in seen:
                continue
            with open(first, "rb") as file:
                said = re.search(rb'generator_version "?(\d+(?:\.\d+)?)', file.read(2000))
        except OSError:
            continue
        seen.add(real)
        out.append(("KiCad %s" % said.group(1).decode() if said else "KiCad", str(folder)))  # no-tr
    out.sort(key=lambda one: [-float(n) for n in re.findall(r"\d+(?:\.\d+)?", one[0])] or [0])
    return out


def _inside(folder, pattern):
    try:
        return sorted(folder.glob(pattern))
    except OSError:
        return []


def _glob(text):
    return "".join(".*" if c == "*" else "." if c == "?" else re.escape(c) for c in text)


# ------------------------------------------------------------------------------------------------- the ones of this computer
_HERE = []  # the Shelves that the program has set up (electronics_my_library.py); a test or a plain script has none


def use(shelves):
    """These libraries are searched for a part or footprint that neither the design nor Fission 180 has. None: no more."""
    _HERE[:] = [] if shelves is None else [shelves]


def here():
    return _HERE[0] if _HERE else None


def lend(name):
    """The Loan of a part by "Library:Name" or its name, or None. ShelfError when it is there and cannot be read."""
    row = _HERE[0].find(name) if _HERE else None
    return _HERE[0].fetch(row) if row is not None else None


def lend_footprint(name):
    if not _HERE:
        return None
    found, place = _HERE[0].footprint(name)
    if found is not None:
        place.find_models(found)
    return found
