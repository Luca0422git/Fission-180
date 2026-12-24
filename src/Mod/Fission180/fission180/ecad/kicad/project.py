# SPDX-License-Identifier: LGPL-2.1-or-later
"""A whole KiCad project: opened as a Design and saved as a project again.

    design, report = project.open_project("some/folder")      # or its .kicad_pro, .kicad_sch or .kicad_pcb
    report = project.save_project(design, "other/folder", "name")
    library, report = project.open_library("Mine.kicad_sym")  # or a .pretty folder, or one .kicad_mod

`Report.notes`: sentences for the person, about what is missing or was changed. Raises KiCadFileError (a ValueError) with
a sentence where a file cannot be read, OSError where one cannot be written; the project is then as it was.

What the Design has no place for is in design.extra["kicad"]: the library tables as they were, where the project's own
libraries lie, files of further top sheets. Nothing is ever written outside the folder that was asked for."""

import json
import os
import posixpath
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .. import model
from . import kept, old, pieces, sch, sexpr, sym
from .pieces import KiCadFileError, q

MOST_BYTES = 200_000_000  # of one file
MOST_LIBRARY = 12_000_000  # of the project's own footprints together: more stays in its files
_TABLES = {"symbols": ("sym-lib-table", "sym_lib_table"), "footprints": ("fp-lib-table", "fp_lib_table")}
_HERE = re.compile(r"^\$[{(]KIPRJMOD[)}][/\\]")
_BAD = re.compile(r'[<>:"|?*\\\x00-\x1f]')
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?\Z", re.I)


@dataclass
class Report:
    """What was read or written, and what the person should know about it."""

    notes: list = field(default_factory=list)
    files: list = field(default_factory=list)  # names, from the project's folder
    folder: str = ""
    name: str = ""

    def text(self):
        return "\n".join(self.notes)


# ------------------------------------------------------------------------------------------------- reading files
class Folder:
    """The files of a project's folder, read when somebody asks for them. .get(name) as a dict's."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.names = []  # what was read
        self.changed = {}  # names that are written differently on the disk (capitals)

    def path(self, name):
        path = self.folder / name
        if path.is_file():
            return path
        try:  # made on Windows, where capitals do not matter
            found = [one for one in path.parent.iterdir() if one.name.lower() == path.name.lower() and one.is_file()]
        except OSError:
            return None
        if len(found) != 1:
            return None
        self.changed[name] = found[0].name
        return found[0]

    def get(self, name, default=None):
        path = self.path(name)
        if path is None:
            return default
        if path.stat().st_size > MOST_BYTES:
            raise KiCadFileError("%s is larger than %d MB: that is no file of a design" % (name, MOST_BYTES // 1_000_000))
        try:
            text = path.read_bytes().decode("utf-8-sig")
        except UnicodeDecodeError as problem:
            raise KiCadFileError("%s is not a text file (or damaged): %s" % (name, problem)) from problem
        self.names.append(name)
        return text


class _Sheets:
    """Folder for sch.read: a sheet's file has to be a schematic, whatever a project says."""

    def __init__(self, folder, ending=".kicad_sch"):
        self.folder, self.ending = folder, ending

    def get(self, name, default=None):
        return self.folder.get(name, default) if name.lower().endswith(self.ending) else default


def find(path):
    """(folder, the project's name) for what the person chose. Raises KiCadFileError."""
    path = Path(path)
    if path.is_file():
        if path.suffix.lower() not in (".kicad_pro", ".kicad_sch", ".kicad_pcb", ".pro", ".sch", ".kicad_dru", ".kicad_prl"):
            raise KiCadFileError("%s is no KiCad project: choose its .kicad_pro file or its folder" % path.name)
        return path.parent, _project_of(path)
    if not path.is_dir():
        raise KiCadFileError("%s is not there" % path)
    for ending in (".kicad_pro", ".kicad_sch", ".kicad_pcb", ".pro", ".sch"):
        found = sorted(one.stem for one in path.iterdir() if one.suffix.lower() == ending and one.is_file())
        if ending in (".kicad_sch", ".sch") and len(found) > 1 and path.name not in found:
            roots = _roots(path, found, ending)
            if len(roots) > 1:
                raise KiCadFileError(
                    "%s has no project file and more than one schematic (%s): choose one of them" % (path.name, ", ".join(roots))
                )
            found = roots or found
        if found:
            return path, path.name if path.name in found else found[0]
    raise KiCadFileError("there is no KiCad project in %s" % (path.name or path))


def _project_of(path):
    """The project's name for one of its files. A sheet of a project beside it belongs to that project."""
    ending = path.suffix.lower()
    if ending in (".kicad_sch", ".sch") and not path.with_suffix(".kicad_pro" if ending == ".kicad_sch" else ".pro").is_file():
        others = [one for one in path.parent.iterdir() if one.suffix.lower() in (".kicad_pro", ".pro") and one.is_file()]
        sheet = path.name.encode("utf-8")
        for one in others:
            root = one.with_suffix(ending)
            if len(others) == 1 and root.is_file() and any(
                sheet in other.read_bytes() for other in path.parent.glob("*" + ending) if other != path
            ):
                return one.stem
    return path.stem


def _roots(folder, names, ending):
    """The schematics that are no sheet of another one."""
    texts = {name: (folder / (name + ending)).read_bytes() for name in names}
    return [name for name in names if not any((name + ending).encode() in text for other, text in texts.items() if other != name)]


# ------------------------------------------------------------------------------------------------------- opening
def _quiet(_fraction, _text=""):
    pass


def open_project(path, tell=None):
    """(Design, Report) of a KiCad project: its folder, or one of its files. tell(fraction, text) hears how far it is; what
    it raises stops the reading."""
    tell = tell or _quiet
    folder, name = find(path)
    files = Folder(folder)
    report = Report(folder=str(folder), name=name)
    if Path(path).suffix.lower() in (".kicad_sch", ".sch") and Path(path).stem != name:
        report.notes.append("%s is a sheet of the project %s: the whole project is open." % (Path(path).name, name))
    tell(0.02, "The schematic")
    design = model.Design(name=name)
    kicad = design.extra["kicad"] = {}
    _open_rules(design, files, name, report)
    root = name + ".kicad_sch"
    blank = kicad["blank"] = []  # what there was no file of: while it is still empty, saving makes none either
    if files.path(root) is not None:
        design.schematic = sch.read(_Sheets(files), root, project=name, notes=report.notes)
        _other_tops(design, files, name, kicad, report)
        more = design.rules.project.get("schematic")
        aliases = more.pop("bus_aliases", None) if isinstance(more, dict) else None
        for alias, members in aliases.items() if isinstance(aliases, dict) else ():  # (KiCad 10 files them there)
            design.schematic.top.bus_aliases.setdefault(str(alias), [str(one) for one in members or ()])
    elif files.path(name + ".sch") is not None:
        design.schematic = _open_old(files, name, report)
    else:
        design.schematic = model.Schematic(root=root, sheets={root: model.Sheet()}, project=name)
        blank.append("schematic")
        report.notes.append("There is no schematic %s: the design starts with an empty one." % root)
    tell(0.4, "The board")
    text = files.get(name + ".kicad_pcb")
    if text is not None and "schematic" not in blank and _too_old(text):
        report.notes.append("The board %s.kicad_pcb is of KiCad 4 or older, which is not read here: only the schematic is open. "
                            "Saved once with KiCad 5 or newer, the board opens too." % name)  # fmt: skip
        text = None
    elif text is None:
        report.notes.append("There is no board %s.kicad_pcb: the design starts with an empty one." % name)
    if text is None:
        design.board = _blank_board()
        blank.append("board")
    else:
        from . import pcb

        found = _named(pcb.load, text, name + ".kicad_pcb")
        design.board = found.board
        report.notes += found.notes
        if found.rules is not None:  # (KiCad 5: they stood in the board's file)
            design.rules = found.rules
        if "schematic" not in blank and files.path(root) is None:
            old.board_bars(design.board, design.rules)
    tell(0.85, "The libraries")
    design.rules.custom = files.get(name + ".kicad_dru") or ""
    _open_libraries(design, files, kicad, report)
    for asked, found in files.changed.items():
        report.notes.append("The file %s was found as %s." % (asked, found))
    _say_newer(design, report)
    report.files = sorted(set(files.names))
    report.notes += kept.notes(design)
    return design, report


def _too_old(text):
    from . import pcb

    found = re.match(r"\s*\(kicad_pcb\s+\(version\s+(\d+)\)", text)
    return found is not None and int(found.group(1)) < pcb.OLDEST or text.startswith("PCBNEW")


def _open_old(files, name, report):
    """The schematic of a project of KiCad 5 or older."""
    try:
        rows = read_table(files.get(_TABLES["symbols"][0]) or "(sym_lib_table)")
    except ValueError:
        rows = []  # (_open_libraries says so)
    libraries = {row["name"]: _local(row["uri"]) for row in rows if row["type"].lower() == "legacy" and _local(row["uri"])}
    for one in sorted([*files.folder.glob("*.lib"), *files.folder.glob("*/*.lib")]):  # (KiCad 4 kept the list elsewhere)
        libraries.setdefault(one.stem, one.relative_to(files.folder).as_posix())
    drawings = old.Drawings(files.get, name, libraries)
    schematic = old.read(_Sheets(files, ".sch"), name + ".sch", drawings, name, report.notes)
    many = len(schematic.sheets)
    report.notes.insert(0, (
        "The schematic is of KiCad 5 or older. It is saved in today's format, in %s: the old file%s."
        % ("%s.kicad_sch" % name if many == 1 else "%d new files" % many, " stays as it is" if many == 1 else "s stay as they are")
    ))
    return schematic


def _blank_board():
    return model.Board(layers=model.default_layers(2), stack=model.default_stack(2))


def _still_blank(design, kicad):
    """Of what the project had no file of ("schematic", "board"), that which nobody has drawn anything in since."""
    blank = kicad.get("blank") or ()
    found = set()
    sheets = list(design.schematic.sheets.values())
    if "schematic" in blank and len(sheets) == 1 and sheets[0] == model.Sheet(uid=sheets[0].uid):
        found.add("schematic")
    if "board" in blank and design.board == _blank_board():
        found.add("board")
    return found


def _named(read, text, name):
    try:
        return read(text)
    except KiCadFileError as problem:
        said = str(problem)
        raise KiCadFileError(said if said.startswith(name) else "%s: %s" % (name, said)) from problem
    except (ValueError, IndexError, KeyError, TypeError, OverflowError, AttributeError, RecursionError) as problem:
        raise KiCadFileError("%s cannot be read: %s" % (name, problem)) from problem


def _open_rules(design, files, name, report):
    from . import pro

    text = files.get(name + ".kicad_pro")
    if text is None:
        if files.path(name + ".pro") is None:
            report.notes.append("There is no project file %s.kicad_pro: net classes and limits are the usual ones." % name)
    else:
        design.rules = _named(pro.read, text, name + ".kicad_pro")


def _other_tops(design, files, name, kicad, report):
    """KiCad 10 can have several top sheets side by side: we show the first, the others are kept as files."""
    tops = design.rules.project.get("schematic", {})
    tops = tops.get("top_level_sheets") if isinstance(tops, dict) else None
    others = []
    for top in tops if isinstance(tops, list) else ():
        file = sch.clean(top.get("filename", "")) if isinstance(top, dict) else ""
        if file and file not in design.schematic.sheets:
            others.append(file)
    waiting, kept = list(others), {}
    while waiting:
        file = waiting.pop()
        text = _Sheets(files).get(file) if file not in kept and file not in design.schematic.sheets else None
        if text is not None:
            kept[file] = text
            waiting += [sch.file_key(file, one) for one in re.findall(r'"Sheet ?file"\s+"((?:[^"\\]|\\.)*)"', text)]
    kicad.setdefault("files", {}).update(kept)
    if others:
        report.notes.append(
            "The project has %d top sheets. %s.kicad_sch is shown here; %s stay as they are and are saved with the project."
            % (len(others) + 1, name, ", ".join(others))
        )


def _say_newer(design, report):
    newest = max([sheet.version for sheet in design.schematic.sheets.values()] or [0])
    if newest > pieces.KICAD_10:
        report.notes.append(
            "The schematic was made with a KiCad newer than 10. What is new in it is kept, but not shown or checked here."
        )


# --------------------------------------------------------------------------------------------- the library tables
def read_table(text):
    """The rows of a sym-lib-table or fp-lib-table: [{"name", "type", "uri", "options", "descr", "disabled"}]."""
    rows = []
    for node in sexpr.children(sexpr.parse(text), "lib"):
        row = {key: str(sexpr.value(node, key, "")) for key in ("name", "type", "uri", "options", "descr")}
        row["disabled"] = sexpr.child(node, "disabled") is not None
        rows.append(row)
    return rows


def _local(uri):
    """A library's place inside the project's folder ("libs/x.kicad_sym"), "" when it is somewhere else."""
    if not _HERE.match(uri):
        return ""
    name = sch.clean(_HERE.sub("", uri))
    return "" if name.startswith("..") or name in ("", ".") or posixpath.isabs(name) else name


def _open_libraries(design, files, kicad, report):
    tables, local = kicad.setdefault("tables", {}), kicad.setdefault("local", {})
    asides = kicad.setdefault("asides", {})  # {place: library name} of what lies in the folder and is not loaded
    elsewhere, large = [], []
    for kind, (table, _tag) in _TABLES.items():
        text = files.get(table)
        local[kind] = {}
        if text is None:
            continue
        try:
            rows = read_table(text)
        except ValueError as problem:
            report.notes.append("The list of libraries %s cannot be read (%s): it is left as it is." % (table, problem))
            tables[kind] = text
            continue
        tables[kind] = text
        for row in rows:
            place = _local(row["uri"])
            if not place:
                if "KIPRJMOD" in row["uri"] or not row["uri"].startswith("$"):
                    elsewhere.append(row["name"])
                continue
            if kind == "symbols" and row["type"].lower() == "legacy":
                try:
                    _open_old_symbols(design, files, row["name"], place, local[kind], report)
                    tables[kind] = _todays(tables[kind], row["name"], local[kind][row["name"]]["file"])
                except ValueError as problem:
                    asides[place] = row["name"]
                    report.notes.append('The library "%s" cannot be read: %s' % (row["name"], problem))
                continue
            if row["type"].lower() != "kicad":
                report.notes.append('The library "%s" is of the kind %s, which is not read here.' % (row["name"], row["type"]))
                asides[place] = row["name"]
                continue
            read = _open_symbols if kind == "symbols" else _open_footprints
            try:
                read(design, files, row["name"], place, local[kind], large, report, asides)
            except ValueError as problem:
                asides[place] = row["name"]
                report.notes.append('The library "%s" cannot be read: %s' % (row["name"], problem))
    if large:
        report.notes.append("Not loaded, because large: %s. The board has its own copy of every footprint it uses." % ", ".join(large))
    if elsewhere:
        names = ", ".join(sorted(set(elsewhere)))
        report.notes.append("These libraries lie outside of the project and are not loaded: %s." % names)
    used = {symbol.library for symbol in design.schematic.symbols.values()}
    used |= {part.symbol.split(":", 1)[0] for sheet in design.schematic.sheets.values() for part in sheet.symbols}
    used |= {one.library for one in design.board.footprints}
    known = set(local["symbols"]) | set(local["footprints"])
    kicad["elsewhere"] = sorted(name for name in used - known if name)


def _open_old_symbols(design, files, name, place, local, report):
    """A library of KiCad 5 or older: it is saved in today's format beside the old file."""
    text = files.get(place)
    if text is None:
        raise KiCadFileError("%s is missing" % place)
    said = old.read_descriptions(files.get(re.sub(r"\.lib\Z", "", place) + ".dcm") or "")
    design.library.symbols += _named(lambda text: old.read_symbols(text, name, said, place, report.notes), text, place)
    local[name] = {"file": re.sub(r"\.lib\Z", "", place) + ".kicad_sym", "version": 0, "extra": []}


def _todays(table, name, file):
    """The list of libraries with this one in today's format."""
    tree = sexpr.parse(table)
    for node in sexpr.children(tree, "lib"):
        if str(sexpr.value(node, "name")) == name:
            node[:] = [part for part in node if sexpr.name(part) not in ("type", "uri")]
            node[2:2] = [["type", q("KiCad")], ["uri", q("${KIPRJMOD}/" + file)]]
    return _table_text(tree, tree[0])


def _open_symbols(design, files, name, place, local, _large, _report, _asides):
    text = files.get(place)
    if text is None:
        raise KiCadFileError("%s is missing" % place)
    library = _named(lambda text: sym.read(text, name), text, place)
    local[name] = {"file": place, "version": library.version, "extra": library.extra}
    design.library.symbols += library.symbols


def _open_footprints(design, files, name, place, local, large, report, asides):
    from . import mod

    folder = files.folder / place
    if not folder.is_dir():
        raise KiCadFileError("the folder %s is missing" % place)
    found = sorted(one for one in folder.iterdir() if one.suffix == ".kicad_mod" and one.is_file())
    if sum(one.stat().st_size for one in found) > MOST_LIBRARY:
        large.append(name)
        asides[place] = name
        return
    made = []
    for one in found:
        file = "%s/%s" % (place, one.name)
        try:
            footprint = _named(mod.read, files.get(file), file)
        except ValueError as problem:
            report.notes.append("One footprint is left out: %s" % problem)
            asides[file] = name
            continue
        footprint.name, footprint.library = one.stem, name
        made.append(footprint)
    design.library.footprints += made
    local[name] = {"file": place}


def open_library(path):
    """(Library, Report) of a .kicad_sym file, a .pretty folder, one .kicad_mod, or a folder of any of these."""
    path = Path(path)
    report = Report(folder=str(path.parent), name=path.stem)
    if not path.exists():
        raise KiCadFileError("%s is not there" % path)
    library = model.Library(name=path.stem, source=path.name)
    if path.suffix == ".kicad_sym":
        library = _named(lambda text: sym.read(text, path.stem), Folder(path.parent).get(path.name), path.name)
        library.source = path.name
    elif path.suffix == ".lib" and path.is_file():
        folder = Folder(path.parent)
        said = old.read_descriptions(folder.get(path.stem + ".dcm") or "")
        text = folder.get(path.name)
        library.symbols = _named(lambda text: old.read_symbols(text, path.stem, said, path.name, report.notes), text, path.name)
    elif path.suffix == ".kicad_mod" or path.suffix == ".pretty":
        from . import mod

        inside = path.parent.stem if path.suffix == ".kicad_mod" and path.parent.suffix == ".pretty" else path.stem
        for one in [path] if path.is_file() else sorted(path.glob("*.kicad_mod")):
            try:
                footprint = _named(mod.read, Folder(one.parent).get(one.name), one.name)
            except KiCadFileError as problem:
                if path.is_file():
                    raise
                report.notes.append("Left out: %s" % problem)
                continue
            footprint.name, footprint.library = one.stem, inside
            library.footprints.append(footprint)
        library.name = inside
    elif path.is_dir():
        found = sorted(path.glob("*.kicad_sym")) + sorted(path.glob("*.pretty"))
        for one in found:
            try:
                part, _said = open_library(one)
            except KiCadFileError as problem:
                report.notes.append("Left out: %s" % problem)
                continue
            library.symbols += part.symbols
            library.footprints += part.footprints
        if not found:
            raise KiCadFileError("there is no KiCad library in %s" % path.name)
    else:
        raise KiCadFileError("%s is no KiCad library: a .kicad_sym file or a .pretty folder is one" % path.name)
    return library, report


# -------------------------------------------------------------------------------------------------------- saving
def safe_name(name, ending=""):
    """A file name that is allowed on every system and stays in the folder: no "..", no drive, no reserved name."""
    parts = []
    for part in str(name).replace("\\", "/").split("/"):
        part = _BAD.sub("_", part).rstrip(" .").lstrip(" ")
        if part and part != "..":
            parts.append(("_" + part if _RESERVED.match(part) else part)[:120])
    made = "/".join(parts)
    if ending and not made.lower().endswith(ending):
        made = (made or "unnamed") + ending
    return made or "unnamed"


def _renamed_sheets(schematic, name, report):
    """A copy of the schematic with file names that are safe, the root's being the project's."""
    schematic = schematic.copy()
    new, taken = {}, set()
    for key in [schematic.root] + [one for one in schematic.sheets if one != schematic.root]:
        wanted = "%s.kicad_sch" % name if key == schematic.root else safe_name(key, ".kicad_sch")
        made, count = wanted, 1
        while made.lower() in taken:
            count += 1
            made = "%s_%d.kicad_sch" % (wanted[: -len(".kicad_sch")], count)
        taken.add(made.lower())
        new[key] = made
        if made != key and key != schematic.root:
            report.notes.append("The sheet file %s is saved as %s, inside the project's folder." % (key, made))
    schematic.sheets = {new[key]: sheet for key, sheet in schematic.sheets.items()}
    schematic.root, schematic.project = new[schematic.root], name
    for sheet in schematic.sheets.values():
        for box in sheet.sheets:
            box.file = new.get(box.file, box.file)
    return schematic


def save_project(design, folder, name="", version=0, look=False, tell=None):
    """Writes the design as a KiCad project into `folder` (made when it is not there); its Report. `version`:
    pieces.KICAD_9 for KiCad 9's notation whatever that costs (see sch.write). `look`: writes nothing; the Report's files
    are those that are there already and would be replaced (to ask the person first). tell(fraction, text) is called
    before each step and never once files are being put in their places: what it raises stops the saving with nothing done."""
    tell = tell or _quiet
    tell(0.02, "The schematic")
    folder = Path(folder)
    report = Report(folder=str(folder))
    name = report.name = safe_name(posixpath.basename(sch.clean(name or design.schematic.project or design.name)))
    kicad = design.extra.get("kicad") or {}
    schematic = _renamed_sheets(design.schematic, name, report)
    blank = _still_blank(design, kicad)
    texts = {} if "schematic" in blank else sch.write(schematic, version, report.notes)
    for file, text in (kicad.get("files") or {}).items():
        texts.setdefault(safe_name(file, ".kicad_sch"), text)
    _missing_sheets(schematic, folder, texts, report)
    from . import pcb, pro

    tell(0.3, "The board")
    if "board" not in blank:
        texts[name + ".kicad_pcb"], notes = pcb.save(design.board, design.rules)
        report.notes += notes
    texts[name + ".kicad_pro"] = _project_text(pro.write(design.rules, name), schematic, name, "schematic" in blank)
    if design.rules.custom:
        texts[name + ".kicad_dru"] = design.rules.custom
    tell(0.7, "The libraries")
    _library_texts(design, kicad, version, texts, report, Folder(folder))
    _leave_unchanged(design, folder, texts)
    _missing_models(design, folder, report)
    for place, library in sorted((kicad.get("asides") or {}).items()):
        if not (folder / place).exists():
            report.notes.append('%s (library "%s") was not loaded, so it is not in this folder: copy it from the old one.' % (place, library))
    tell(0.95, "The files")
    report.files = _write_all(folder, texts, look)
    return report


def _missing_sheets(schematic, folder, texts, report):
    for sheet in schematic.sheets.values():
        for box in sheet.sheets:
            if box.file and box.file not in texts and not (folder / box.file).is_file():
                report.notes.append('The sheet "%s" still has no file: %s.' % (box.name, box.file))


def _missing_models(design, folder, report):
    """3D models that lie in the project the design came from: we do not have them."""
    gone = set()
    for one in design.board.footprints + design.library.footprints:
        for shape in one.models:
            place = _local(shape.path)
            if place and not (folder / place).is_file():
                gone.add(place)
    if gone:
        shown = ", ".join(sorted(gone)[:5]) + (" and %d more" % (len(gone) - 5) if len(gone) > 5 else "")
        report.notes.append("3D models that belong in this folder too, to be copied from the old one: %s." % shown)


def _project_text(text, schematic, name, blank=False):
    """The .kicad_pro file with this project's name and sheets in it. `blank`: there is no schematic."""
    if blank:
        return text
    data = json.loads(text)
    old = data.get("sheets")
    first = old[0] if isinstance(old, list) and old and isinstance(old[0], list) and len(old[0]) == 2 else ["", "Root"]
    sheets = [[schematic.top.uid, first[1] if first[0] == schematic.top.uid else "Root"]]
    for path, _file, names in sch.paths(schematic)[1:]:
        sheets.append([path.rsplit("/", 1)[1], names.strip("/").rsplit("/", 1)[-1]])
    data["sheets"] = sheets
    more = data.get("schematic")
    tops = more.get("top_level_sheets") if isinstance(more, dict) else None
    if isinstance(tops, list) and tops and isinstance(tops[0], dict):
        old = next((top for top in tops if isinstance(top, dict) and top.get("uuid") == schematic.top.uid), tops[0])
        old.update(filename=schematic.root, name=name, uuid=schematic.top.uid)
    return json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


# ----------------------------------------------------------------------------------------- the project's libraries
def _off_the_board(one, copper):
    """A package of the board as it is in a library: without its place, its nets and its name on the parts list."""
    from .. import board_ops

    one = one.copy()
    if one.side == "back":
        board_ops.turn_over(one, copper)
    for pad in one.pads:
        pad.net = pad.pin_name = pad.pin_kind = ""
    for field, value in (("Reference", "REF**"), ("Value", one.name)):
        model.set_field(one, field, value)
    return one


def _used_footprints(design, footprints, known):
    """Adds the packages on the board that are in no library: a design made from our parts holds only the placed ones."""
    from .. import parts

    for one in design.board.footprints:
        if one.library and one.name and one.library not in known and one.name not in footprints.get(one.library, {}):
            made = parts.footprint(one.id) if one.library == parts.LIBRARY else None
            footprints.setdefault(one.library, {})[one.name] = made or _off_the_board(one, design.board.copper)


def _table(text, there, tag, rows, report):
    """A library table with the rows [(name, file)] added. `there`: the table that lies in the folder already. It is
    the person's: it only gets what is missing in it."""
    if there is not None:
        try:
            have = {row["name"] for row in read_table(there)}
            ours = [node for node in sexpr.children(sexpr.parse(text), "lib") if sexpr.value(node, "name") not in have] if text else []
        except ValueError:
            pass  # (it cannot be read: KiCad cannot either)
        else:
            text = _longer_table(there, tag, [], ours) if ours else there
    if not rows:
        return text
    places = {row["name"]: _local(row["uri"]) for row in read_table(text)} if text else {}
    for name, file in rows:
        if name in places and places[name] != file:
            report.notes.append('The list of libraries has a library "%s" at another place: ours is in %s, choose in KiCad which one counts.' % (name, file))
    return text if text and all(name in places for name, _file in rows) else _longer_table(text, tag, rows)


def _library_texts(design, kicad, version, texts, report, files):
    """The project's own libraries, and a library for every name that only this design knows (Fission 180's parts)."""
    from ..parts import LIBRARY

    local = {kind: dict((kicad.get("local") or {}).get(kind) or {}) for kind in _TABLES}
    tables = dict(kicad.get("tables") or {})
    elsewhere = set(kicad.get("elsewhere") or ()) - {LIBRARY}  # (ours is nowhere on a computer with only KiCad)
    symbols, footprints = {}, {}
    for one in design.library.symbols:
        symbols.setdefault(one.library, {})[one.name] = one
    for one in design.schematic.symbols.values():
        if one.library and one.library not in elsewhere and one.library not in local["symbols"]:
            symbols.setdefault(one.library, {}).setdefault(one.name, one)
    for one in design.library.footprints:
        footprints.setdefault(one.library, {})[one.name] = one
    _used_footprints(design, footprints, elsewhere | set(local["footprints"]))
    new = {"symbols": [], "footprints": []}
    for name, found in sorted(symbols.items()):
        if not name or name in elsewhere and name not in local["symbols"]:
            continue
        known = local["symbols"].get(name)
        if known is None:
            known = {"file": "libraries/%s.kicad_sym" % safe_name(name.replace("/", "_"))}
            new["symbols"].append((name, known["file"]))
        library = model.Library(name=name, symbols=list(found.values()), version=known.get("version", 0), extra=known.get("extra") or [])
        texts[safe_name(known["file"], ".kicad_sym")] = sym.write(library, version, report.notes)
    if footprints:
        from . import mod
    for name, found in sorted(footprints.items()):
        if not name or name in elsewhere and name not in local["footprints"]:
            continue
        known = local["footprints"].get(name)
        if known is None:
            known = {"file": "libraries/%s.pretty" % safe_name(name.replace("/", "_"))}
            new["footprints"].append((name, known["file"]))
        for one in found.values():
            file = "%s/%s.kicad_mod" % (safe_name(known["file"]), safe_name(one.name.replace("/", "_")))
            texts[file] = mod.write(one)
    for kind, (file, tag) in _TABLES.items():
        text = _table(tables.get(kind), files.get(file), tag, new[kind], report)
        if text:
            texts[file] = text


def _leave_unchanged(design, folder, texts):
    """Library files that are there and say the same as the design are not written anew in our words: saving a project
    does not touch the libraries nobody has changed (they may be shared, or of an older KiCad)."""
    from . import mod

    symbols, footprints = {}, {}
    for one in design.library.symbols:
        symbols.setdefault(one.library, []).append(one)
    for one in design.library.footprints:
        footprints[one.library, safe_name(one.name.replace("/", "_"))] = one
    local = (design.extra.get("kicad") or {}).get("local") or {}
    files = Folder(folder)
    for name, known in (local.get("symbols") or {}).items():
        file = safe_name(known["file"], ".kicad_sym")
        if file in texts and _says(files, file, lambda text, name=name: sym.read(text, name).symbols, symbols.get(name)):
            del texts[file]
    for name, known in (local.get("footprints") or {}).items():
        place = safe_name(known["file"]) + "/"
        for file in [one for one in texts if one.startswith(place) and one.endswith(".kicad_mod")]:
            stem = file[len(place) : -len(".kicad_mod")]

            def read(text, stem=stem, name=name):
                found = mod.read(text)
                found.name, found.library = stem, name
                return found

            if _says(files, file, read, footprints.get((name, stem))):
                del texts[file]


def _says(files, file, read, wanted):
    """Is the file there, and does it say what is wanted?"""
    try:
        text = files.get(file) if (files.folder / file).is_file() else None
        return text is not None and read(text) == wanted
    except (ValueError, OSError):
        return False


def _longer_table(text, tag, rows, nodes=()):
    try:
        tree = sexpr.parse(text) if text else [tag, ["version", "7"]]
    except ValueError:
        tree = [tag, ["version", "7"]]
    known = {sexpr.value(node, "name") for node in sexpr.children(tree, "lib")}
    for name, file in rows:
        if name not in known:
            uri = "${KIPRJMOD}/" + file
            more = [["type", q("KiCad")], ["uri", q(uri)], ["options", q("")], ["descr", q("Made with Fission 180")]]
            tree.append(["lib", ["name", q(name)]] + more)
    tree += nodes
    return _table_text(tree, tag)


def _table_text(tree, tag):
    lines = ["(%s" % tag] + ["  " + sexpr.one_line(node) if isinstance(node, list) else node for node in tree[1:]]
    return "\n".join(lines) + "\n)\n"


# ------------------------------------------------------------------------------------------------- writing files
def _write_all(folder, texts, look=False):
    """Writes the texts; the names of those that are new or different. All are written beside their places first and only
    then put there, so a full disk or a refused folder leaves the project as it was. `look`: writes nothing, the names of
    the files that would be replaced."""
    if not look:
        folder.mkdir(parents=True, exist_ok=True)
    top = folder.resolve()
    goals = {}
    for name, text in sorted(texts.items()):
        goal = top / name
        if not goal.parent.resolve().is_relative_to(top) or ".." in Path(name).parts or Path(name).is_absolute():
            raise KiCadFileError("%s would lie outside of the folder %s: nothing was saved" % (name, folder))
        data = text.encode("utf-8", "surrogatepass")
        try:
            if goal.is_file() and not goal.is_symlink() and goal.read_bytes() == data:
                continue
        except OSError:
            pass
        goals[goal] = data
    if look:
        return [goal.relative_to(top).as_posix() for goal in goals if goal.exists()]
    ready = {}
    try:
        for goal, data in goals.items():
            goal.parent.mkdir(parents=True, exist_ok=True)
            handle, made = tempfile.mkstemp(prefix=".fission180-", dir=goal.parent)
            ready[goal] = made
            with os.fdopen(handle, "wb") as file:
                file.write(data)
            os.chmod(made, 0o644)
            if goal.is_dir():
                raise KiCadFileError("%s is a folder, a file has to go there: nothing was saved" % goal.name)
        for goal, made in ready.items():
            os.replace(made, goal)
    finally:
        for made in ready.values():
            Path(made).unlink(missing_ok=True)
    return [goal.relative_to(top).as_posix() for goal in goals]
