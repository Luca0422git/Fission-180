# SPDX-License-Identifier: LGPL-2.1-or-later
"""The electronic half of My Library (docs/fission180/dev/tracks/my-library.md), and the further libraries on this computer that
parts are placed from. No Qt when it is imported.

    <My Library>/Electronics/LM317.kicad_sym  LM317.pretty/  LM317.3dshapes/      ordinary KiCad files, a library for each part or
                                                                               for each library that was taken in
    places()                    [shelf.Place]: My Library first, an installed KiCad's libraries, what the person added; each on or off
    look(then)                  reads what is new beside the window, then() on the window's thread; the first time some seconds
    keep(obj, names)            "Copy to My Library": parts of a design; (entries, sentences)
    add_file(path, ...)         KiCad's, EAGLE's files and a part website's zip into My Library
    fetch(row), prepare(names)  a part of a library, its 3D model read, ready to be placed
    PROVIDER                    what My Library's window asks (my_library_core.py)

Only My Library is written to. A part that is placed is copied into the design, which then needs no library."""

import gc
import json
import os
import shutil
import tempfile
import threading

import FreeCAD as App

from . import electronics, electronics_library, log, my_library, warn
from . import my_library_core as core
from .ecad import lib_ops, parts, shelf
from .ecad import model as m
from .my_library_core import LibraryError
from .i18n import tfmt, tjoin, tr, trn

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Electronics"  # no-tr
MINE = "mine"  # the key of My Library's own place
FILES = (".kicad_sym", ".lbr", ".zip")  # what add_file takes
_state = {"places": {}, "folder": None, "busy": None, "at": (0.0, "")}
_lock = threading.Lock()
_told = []  # called when an index is new: on_new()


# ------------------------------------------------------------------------------------------------- which libraries
def _settings():
    """{"added": [folder or file], "off": {key: True or [names of libraries in it]}}, on this computer."""
    try:
        said = json.loads(App.ParamGet(PREFS).GetString("Libraries", "") or "{}")
        added = [str(one) for one in said.get("added", ())]
        return {"added": added, "off": {str(k): True if v is True else [str(one) for one in v] for k, v in said.get("off", {}).items()}}
    except (ValueError, TypeError, AttributeError):
        return {"added": [], "off": {}}


def _keep_settings(said):
    App.ParamGet(PREFS).SetString("Libraries", json.dumps(said))


def places():
    """My Library, KiCad's that are installed, and what the person added. Nothing is read here."""
    from . import versions

    said, out = _settings(), []
    wanted = [(MINE, core.FOLDER, my_library.electronics_folder())]
    wanted += [("kicad:" + path, title, path) for title, path in shelf.installed_kicads()]
    wanted += [(path, os.path.basename(path.rstrip("/\\")) or path, path) for path in said["added"]]
    titles = set()
    for key, title, path in wanted:
        place = _state["places"].get(key)
        if place is None or str(place.path) != path:
            cache = os.path.join(my_library.cache_folder(), "electronics-%s.json" % versions.path_key(path))
            place = _state["places"][key] = shelf.Place(title, path, cache=cache, key=key, own=key == MINE)
            place.lend = _lend
        if title in titles:  # (two folders of one name: the one it is in tells them apart)
            title = tfmt("{title} ({folder})", title=title, folder=os.path.basename(os.path.dirname(path)))
        titles.add(title)
        off = said["off"].get(key, ())
        place.title, place.on, place.off = title, off is not True, set() if off is True else set(off)
        out.append(place)
    return out


def switch(key, on, library=None):
    """A place, or one library in it, is searched or not."""
    said = _settings()
    if library is None:
        said["off"].pop(key, None) if on else said["off"].__setitem__(key, True)
    else:
        off = said["off"].get(key, ())
        names = set(_place(key).names()) if off is True else set(off)
        names.discard(library) if on else names.add(library)
        if names:
            said["off"][key] = sorted(names)
        else:
            said["off"].pop(key, None)
    _keep_settings(said)
    _tell()


def _place(key):
    found = next((one for one in places() if one.key == key), None)
    if found is None:
        raise LibraryError(tr("There is no such library here."))
    return found


def add_place(path):
    """A further library: read where it is, never written to. Its Place."""
    path = os.path.abspath(path)
    if not os.path.exists(path):
        raise LibraryError(tr("{path} is not there.", path=path))
    if os.path.isfile(path) and not path.lower().endswith((".kicad_sym", ".lbr")):
        raise LibraryError(tr("{file} is no library of KiCad's (.kicad_sym) or EAGLE's (.lbr).", file=os.path.basename(path)))
    said = _settings()
    if any(str(one.path) == path for one in places()):
        raise LibraryError(tr("{path} is in the list already.", path=path))
    trial = shelf.Place("", path)
    if os.path.isdir(path) and not any(trial._listing()):
        raise LibraryError(tr("There is no library of KiCad's (.kicad_sym, .pretty) or EAGLE's (.lbr) in {folder}.", folder=path))
    said["added"].append(path)
    _keep_settings(said)
    _tell()
    return _place(path)


def drop_place(key):
    """Off the list; the files stay as they are."""
    said = _settings()
    if key not in said["added"]:
        raise LibraryError(tr("Only libraries that you added can be taken off the list. Switch the others off."))
    said["added"].remove(key)
    said["off"].pop(key, None)
    _keep_settings(said)
    _state["places"].pop(key, None)
    _tell()


# ------------------------------------------------------------------------------------------------- reading them
def refresh(tell=None):
    """Reads what is new in the libraries that are on; True when something is. May run on a thread of its own."""
    changed = False
    aside = threading.current_thread() is not threading.main_thread()
    with _lock:
        collects = gc.isenabled()
        if aside:
            gc.disable()  # (a collection on another thread could take Qt's objects down there: Qt does not survive that)
        try:
            active = [one for one in places() if one.on]
            for n, place in enumerate(active):
                before = len(place.rows)
                if place.refresh(lambda part, name, n=n, title=place.title: _at((n + part) / len(active), "%s: %s" % (title, name), tell)):
                    changed = True
                    if len(place.rows) != before:
                        log("electronic parts: %d in %s" % (len(place.rows), place.title))
                    for words in place.problems if not (place.own and place.missing) else ():
                        log("electronic parts: %s" % words)
        finally:
            if aside and collects:
                gc.enable()
            _at(0.0, "", None)
    return changed


def _at(part, words, tell):
    _state["at"] = (part, words)
    if tell is not None:
        tell(part, words)


def ready():
    """True when every library that is on has been read once."""
    return all(one.ready for one in places() if one.on)


def progress():
    """(0..1, what is being read) while look() works, else None."""
    return _state["at"] if _state["busy"] is not None else None


def on_new(function):
    """function() on the window's thread whenever the libraries have something new, or one was switched."""
    if function not in _told:
        _told.append(function)


def forget(function):
    if function in _told:
        _told.remove(function)


def _tell():
    for function in list(_told):
        try:
            function()
        except Exception as exc:
            warn("electronic parts: %s" % exc)


def look():
    """refresh() beside the window; on_new()'s hear of it when something is new. Without a window at once."""
    if not App.GuiUp:
        if refresh():
            _tell()
        return
    if _state["busy"] is not None:
        return
    from .compat import QtCore

    result = []

    def work():
        try:
            result.append(refresh())
        except Exception as exc:
            warn("electronic parts: %s" % exc)

    thread = _state["busy"] = threading.Thread(target=work, daemon=True, name="Fission180ElectronicParts")
    timer = _state["timer"] = QtCore.QTimer()

    def check():
        try:
            if thread.is_alive():
                return
            timer.stop()
            _state["busy"] = _state["timer"] = None
            if result and result[0]:
                _tell()
        except Exception as exc:
            warn("electronic parts: %s" % exc)

    timer.timeout.connect(check)
    timer.start(40)
    thread.start()


class _Here(shelf.Shelves):
    """All of them as they are switched now; ecad's own steps ask it for a part they do not know (shelf.use)."""

    def __init__(self):
        pass

    @property
    def places(self):
        return places()

    def find(self, name):
        if not ready():
            refresh()
        return super().find(name)


SHELVES = _Here()
shelf.use(SHELVES)


# ------------------------------------------------------------------------------------------------- a part of them
def _lend(file, place):
    electronics_library.lend_file(file, tr("from {place}", place=place.title))


def fetch(row):
    """The shelf.Loan of a row with its 3D model read, to be placed. Not inside an undo step. LibraryError in words."""
    try:
        loan = SHELVES.fetch(row)
    except shelf.ShelfError as exc:
        raise LibraryError(str(exc)) from None
    loan.notes += electronics_library.read_lent(loan.library.footprints)
    return loan


def prepare(design, names):
    """Before an undo step that places parts by their names: the 3D models of those that only a library has are read."""
    known = {part.name.lower() for one in lib_ops.shelves(design) for part in one.parts}
    for name in dict.fromkeys(str(one) for one in names if one):
        if name.lower() in known:
            continue
        row = SHELVES.find(name)
        if row is not None and not any(part.came.get("id") == row.id for part in design.library.parts):
            fetch(row)


def prepare_footprint(design, name):
    """The same for a footprint alone."""
    if name and lib_ops.sch_ops.find_footprint([design.library, parts.library()], name) is None:
        found = shelf.lend_footprint(name)
        if found is not None:
            electronics_library.read_lent([found])


def renewals(design):
    """{id: Loan} for lib_ops.renew(): the parts of this design that came from a library, as the libraries have them now."""
    ids, out = lib_ops.came_ids(design), {}
    if ids:
        refresh()
    for one in ids:
        row = next((row for row in SHELVES.rows() if row.id == one), None)
        if row is not None:
            try:
                out[one] = fetch(row)
            except LibraryError as exc:
                log("electronic parts: %s" % exc)
    return out


# ------------------------------------------------------------------------------------------------- into My Library
def _own():
    place = _place(MINE)
    place.refresh()
    return place


def keep(obj, names, replace=False, **facts):
    """Copy to My Library: parts of a design, each a KiCad library of its own. (entries, sentences)"""
    design, entries, notes = electronics.read(obj), [], []
    for name in names:
        part = lib_ops.find(design, name)
        why = lib_ops.why_not(design, part)
        if why:
            raise LibraryError(why)
        entry, said = _put(lib_ops.to_write(design, [name], "x"), part.name, obj.Document, replace, facts)
        entries += entry
        notes += said
    my_library.changed()
    _tell()
    return entries, notes


def add_file(path, name="", replace=False, category="", **facts):
    """A library of KiCad's or EAGLE's, or a part website's zip, into My Library. (entries, sentences)"""
    if not can_take(path):
        raise LibraryError(tr("{file} is no part of KiCad's (.kicad_sym) or EAGLE's (.lbr), and no zip with one.", file=os.path.basename(path)))
    try:
        library, notes = electronics_library.open_files(path)
    except ValueError as exc:
        raise LibraryError(str(exc)) from None
    entries, more = add_library(library, name or os.path.splitext(os.path.basename(path))[0], None, replace, category, bool(name), **facts)
    return entries, notes + more


def add_library(library, title, ids=None, replace=False, category="", titled=False, **facts):
    """An opened library (electronics_library.open_files), or what is chosen of it, into My Library. A part alone is called as
    itself, not as its file, unless `titled`. (entries, sentences)"""
    facts = {key: core.clean_fact(key, value) for key, value in facts.items()}
    design, notes = m.new_design(), []
    try:
        did = lib_ops.take_in(design, library, ids, facts.pop("license", ""), facts.pop("source", ""))
    except ValueError as exc:
        raise LibraryError(str(exc)) from None
    made = [one for one in did.added if isinstance(one, m.Part)]
    if not made:
        raise LibraryError(tr("{part} has no symbol, only a footprint: import it into a design's library and make a part with it.", part=title))
    drawn = {one.symbol for one in made}
    left = [one for one in library.symbols if one.power and (ids is None or one.id in ids) and one.id not in drawn]
    if left:
        notes.append(trn("{n} power symbol left out: Fission 180 has its own.", "{n} power symbols left out: Fission 180 has its own.", len(left)))
    notes += [one for one in did.notes[1:] if "license" not in one]
    if category:
        for one in made:
            one.category = category
    title = made[0].name if len(made) == 1 and not titled else title
    entries, more = _put(lib_ops.to_write(design, [one.name for one in made], "x"), title, None, replace, facts)
    my_library.changed()
    _tell()
    return entries, notes + more


FIELDS = {"supplier": "Supplier", "number": "MPN", "link": "Product Page", "words": "ki_keywords", "license": "License", "source": "Source", "category": "Category"}  # no-tr (field names in the file)


def _put(library, title, doc, replace, facts):
    """Writes an ecad Library as My Library/Electronics/<title>...: first into a folder beside, looked at, then renamed into place."""
    nickname = lib_ops.clean(core.clean_name(title)) or "Part"
    said = {FIELDS[key]: value for key, value in facts.items() if key in FIELDS and value}
    for one in library.symbols:
        for key, value in said.items():
            m.set_field(one, key, value)
    _rename(library, nickname)
    folder = my_library.electronics_folder()
    my_library.reach()
    if _own().gone() and core.drive_away(my_library.root()):
        raise LibraryError(my_library.AWAY % my_library.root())
    scratch = ""
    try:
        os.makedirs(folder, exist_ok=True)
        scratch = tempfile.mkdtemp(prefix=".new-", dir=folder)
        _files, notes = electronics_library.write_library(library, scratch, nickname, doc, folder)
        notes = [one for one in notes if "full path" not in one]
        own, new = _own(), shelf.Place(core.FOLDER, scratch)
        new.refresh()
        if new.problems or len(new.rows) != len(library.symbols):
            if not new.problems:
                raise LibraryError(tr("{title} could not be written so that it can be read again: a part is missing", title=title))
            raise LibraryError(tr("{title} could not be written so that it can be read again: {problems}", title=title, problems=tjoin("; ", new.problems)))
        there = [row for row in own.rows if row.library == nickname]
        if there:
            if _marks(own, there, folder) == _marks(new, new.rows, scratch):
                return [entry_of(row) for row in there], notes + [tr("{title} was in My Library already.", title=title)]
            if not replace:
                raise Different(tr("There is another {title} in My Library already.", title=title))
        _swap(scratch, folder, nickname)
    except OSError as exc:
        raise LibraryError(tr("My Library's folder {folder} cannot be written to ({error}).", folder=folder, error=exc.strerror or str(exc))) from None
    finally:
        if scratch:
            shutil.rmtree(scratch, ignore_errors=True)
    own.refresh()
    log("My Library: %s %s" % ("replaced" if there else "added", os.path.join(folder, nickname + ".kicad_sym")))
    return [entry_of(row) for row in own.rows if row.library == nickname], notes


class Different(LibraryError):
    """There is one of that name, and it is not the same: replace=True puts the new one in its place."""


def _rename(library, nickname):
    old, library.name = library.name, nickname
    for one in library.symbols + library.footprints:
        one.library = nickname
    for one in library.symbols:
        name = m.field_value(one, "Footprint")
        if name.startswith(old + ":"):
            m.set_field(one, "Footprint", "%s:%s" % (nickname, name.split(":", 1)[1]))


def _marks(place, rows, folder):
    """What the parts are; their 3D models as they lie in `folder` (a new part's footprints name the place it will have)."""

    def here(file):
        beside = os.path.join(folder, os.path.basename(os.path.dirname(file)), os.path.basename(file))
        return beside if os.path.isfile(beside) else file

    out = {}
    for row in rows:
        loan = shelf.Shelves([place]).fetch(row)
        out[row.title] = lib_ops.mark_of(loan.thing, loan.library.symbols[0], next(iter(loan.library.footprints), None)), shelf.solid_mark([here(one) for one in loan.models]), row.license, row.source, row.supplier, row.category
    return out


ENDINGS = (".3dshapes", ".pretty", ".kicad_sym")  # (the symbols last: who looks in between finds a whole part or none)


def _swap(new, folder, nickname):
    """The new files into place, what was there into the trash folder. When one cannot be, the part is there as it was."""
    from . import os_files

    moved = []
    _to_trash(folder, nickname, moved)
    try:
        for ending in ENDINGS:
            if os.path.exists(os.path.join(new, nickname + ending)):
                here = os.path.join(folder, nickname + ending)
                os_files.move_path(os.path.join(new, nickname + ending), here)
                moved.append((None, here))
    except OSError:
        _back(moved)
        raise


def _back(moved):
    """What was moved ([(from where, to where)]) goes back, the last first; from None: it was not there before."""
    from . import os_files

    for old, now in reversed(moved):
        try:
            if old is None:
                (shutil.rmtree if os.path.isdir(now) else os.remove)(now)
            else:
                os_files.move_path(now, old)
        except OSError as exc:
            warn("My Library: %s could not be put back (it is %s): %s" % (os.path.basename(now), now, exc))


def _to_trash(folder, nickname, moved=None):
    """The files of a library into the trash folder (its path), all or none. `moved` gets [(from where, to where)]."""
    from . import os_files, versions

    there = [one for one in reversed(ENDINGS) if os.path.exists(os.path.join(folder, nickname + one))]
    if not there:
        return ""
    trash, n = os.path.join(my_library.root(), versions.TRASH_FOLDER, core.ELECTRONICS), 1
    while any(os.path.exists(os.path.join(trash, "%s %d%s" % (nickname, n, one))) for one in ENDINGS):
        n += 1
    os.makedirs(trash, exist_ok=True)
    moved = [] if moved is None else moved
    try:
        for one in there:
            place = os.path.join(folder, nickname + one), os.path.join(trash, "%s %d%s" % (nickname, n, one))
            os_files.move_path(*place)
            moved.append(place)
    except OSError:
        _back(moved)
        raise
    return trash


def remove(entry):
    """A part of My Library goes: its files into the library's trash folder. Of a library with several parts: only this one is
    taken out of it, the library as it was is in the trash folder."""
    if entry.origin != core.MINE or not entry.key.startswith("elec:"):
        raise LibraryError(tr("{part} cannot be removed here.", part=entry.name))
    own = _own()
    row = _row_of(entry)
    if row is None:
        raise LibraryError(tr("{part} is not in My Library any more.", part=entry.name))
    folder, nickname = my_library.electronics_folder(), row.library
    try:
        if len({one.name for one in own.rows if one.library == nickname}) == 1:
            trash = _to_trash(folder, nickname)
        else:
            trash = _without(own, row, folder, nickname)
    except OSError as exc:
        raise LibraryError(tr("{part} could not be removed: {folder} cannot be written to ({error}).", part=entry.name, folder=folder, error=exc.strerror or str(exc))) from None
    own.refresh()
    log("My Library: removed %s (it is in %s)" % (entry.name, trash))
    my_library.changed()
    _tell()
    return trash


def _without(own, row, folder, nickname):
    """The library file without one symbol; a copy of the whole library stays in the trash folder."""
    from . import versions
    from .ecad.kicad import project, sym

    if not row.file.lower().endswith(".kicad_sym"):
        raise LibraryError(tr("{part} is in the EAGLE library {file}, which is only read here: remove the whole file.", part=row.title, file=os.path.basename(row.file)))
    library, _report = project.open_library(row.file)
    gone = next(one for one in library.symbols if one.name == row.name)
    for n, one in enumerate(library.symbols):  # (one that is drawn as it gets the drawing itself)
        if one.extends == gone.name:
            library.symbols[n] = lib_ops.sch_ops.flat(one, library)
    library.symbols.remove(gone)
    trash = os.path.join(my_library.root(), versions.TRASH_FOLDER, core.ELECTRONICS)
    os.makedirs(trash, exist_ok=True)
    n = 1
    while os.path.exists(os.path.join(trash, "%s before %s went %d.kicad_sym" % (nickname, lib_ops.clean(row.name), n))):
        n += 1
    shutil.copyfile(row.file, os.path.join(trash, "%s before %s went %d.kicad_sym" % (nickname, lib_ops.clean(row.name), n)))
    core.write_beside(row.file, sym.write(library).encode("utf-8"))
    return trash


# ------------------------------------------------------------------------------------------------- the provider
def can_take(path):
    from .ecad import files

    low = path.lower()
    if low.endswith(".zip"):
        return files.is_ours(path)
    return low.endswith(FILES) and os.path.isfile(path)


def entry_of(row):
    place = row.place
    said = "" if row.category == "Own parts" else row.category  # (what a new part of a design begins with: it says nothing here)
    top = said or (row.library if row.library != row.title else "") or core.OTHER
    return core.Entry(
        key="elec:%s|%s" % (place.key, row.id), name=row.title, kind="electronic", category=core.clean_category(top if place.own else "%s/%s" % (place.title, row.library)),
        words=" ".join(one for one in (row.description, row.keywords) if one), supplier=row.supplier or row.maker, number=row.number, license=row.license,
        source=row.source, link=row.link, added="", origin=core.MINE if place.own else place.title, path=row.file, note=place.missing,
    )  # fmt: skip


def _row_of(entry):
    key, _bar, name = entry.key[len("elec:"):].partition("|")
    return next((row for place in places() if place.key == key for row in place.rows if row.id == name), None)


def _built_in():
    """Fission 180's own parts."""
    if "entries" not in _state:
        _state["entries"] = [
            core.Entry(key="elec:fission|" + one.name, name=one.name, kind="electronic", category=core.clean_category(one.category), words=" ".join([one.description, one.value]),
                       license=parts.LICENSE, source=parts.SOURCE, origin=core.FISSION)
            for one in parts.library().parts
        ]  # fmt: skip
    return _state["entries"]


class Electronic:
    kind = "electronic"

    def owns(self, entry):
        return entry.key.startswith("elec:")

    def can_take(self, path):
        return can_take(path)

    def refresh(self):
        return refresh()

    def search(self, words, category="", limit=200):
        if not words.strip() and not category:  # (one's own; thousands of others show when searched for, or in their category)
            own = _place(MINE) if ready() else _own()
            return sorted((entry_of(row) for row in own.rows if not row.power), key=lambda one: one.name.lower())[:limit] if own.on else []
        top = core.clean_category(category) if category else ""
        out = []
        for row in SHELVES.search(" ".join(core.words_of(words)), 1 << 30 if top else limit):
            entry = entry_of(row)
            if row.power or top and entry.category != top and not entry.category.startswith(top + "/"):
                continue
            out.append(entry)
            if len(out) >= limit:
                break
        return out + core.pick(_built_in(), words, category, limit)

    def categories(self):
        """My Library's and Fission 180's own; each further library is one."""
        found = {}
        for entry in _built_in():
            found[entry.category] = found.get(entry.category, 0) + 1
        for place in places():
            if not place.on:
                continue
            for row in place.rows:
                if row.power or row.library in place.off:
                    continue
                name = entry_of(row).category if place.own else core.clean_category(place.title)
                found[name] = found.get(name, 0) + 1
        return found

    def picture(self, entry, size=256):
        from . import electronics_my_library_ui

        return electronics_my_library_ui.picture(entry, size)

    def insert(self, entry, doc):
        if not App.GuiUp:
            if electronics.designs(doc):
                raise LibraryError(tr("{part} is placed on a sheet: electronics_schematic, do place, with this part's name.", part=entry.name))
            return as_component(doc, thing_of(entry), entry.name)
        from . import electronics_my_library_ui

        return electronics_my_library_ui.insert(entry, doc)

    def add_files(self, paths, category="", **facts):
        report = core.Report()
        for path in paths:
            try:
                entries, notes = add_file(path, category="" if category == core.OTHER else category, **facts)
                report.added += entries
                report.notes += notes
            except LibraryError as exc:
                report.refused.append((path, str(exc)))
            except Exception as exc:
                warn("My Library: %s: %s" % (path, exc))
                report.refused.append((path, str(exc)))
        return report

    def remove(self, entry):
        return remove(entry)


def thing_of(entry):
    """What is placed for an entry: a Part of Fission 180's own, else the Loan. LibraryError in words."""
    if entry.origin == core.FISSION:
        name = entry.key.split("|", 1)[1]
        return next(one for one in parts.library().parts if one.name == name)
    row = _row_of(entry)
    if row is None:
        refresh()
        row = _row_of(entry)
    if row is None:
        raise LibraryError(tr("{part} is not in {library} any more.", part=entry.name, library=core.FOLDER if entry.origin == core.MINE else entry.origin))
    return fetch(row)


def drawings(thing, shelves):
    """(Symbol whole, Footprint or None) of a Part, a Symbol or a Loan."""
    if isinstance(thing, shelf.Loan):
        return thing.library.symbols[0], next(iter(thing.library.footprints), None)
    symbol, library = (thing, None) if isinstance(thing, m.Symbol) else lib_ops.sch_ops.find_symbol(shelves, thing.symbol)
    name = m.field_value(thing, "Footprint") if isinstance(thing, m.Symbol) else thing.footprint
    return lib_ops.sch_ops.flat(symbol, library) if symbol is not None else None, lib_ops.sch_ops.find_footprint(shelves, name) if name else None


def as_component(doc, thing, name):
    """A part's 3D model as a component of the design: one undo step. LibraryError when it has none."""
    from . import components, transactions
    from . import electronics_board3d as board3d

    _symbol, footprint = drawings(thing, [parts.library()])
    if footprint is None or not footprint.models:
        raise LibraryError(tr("{part} has no 3D model. To use it in a circuit, start an electronics design first: Electronics > New Electronics Design.", part=name))
    files = {one.path: board3d.resolve(one.path, doc) for one in footprint.models if not one.path.startswith("fission:")}
    shape, colours, _words = board3d.package_shape(footprint, files)
    if shape is None:
        raise LibraryError(tr("The 3D model of {part} cannot be read on this computer.", part=name))
    with transactions.undo_step(doc, tr("Insert from My Library")):
        comp = components.new_component(doc, name, components.active_component(doc) if App.GuiUp else None)
        body, step = board3d._body(doc, name)
        board3d._put_shape(step, "my-library", shape, colours)
        board3d._show_shape(body, step)
        comp.addObject(body)
        doc.recompute([comp])
    board3d.paint(doc)
    return comp


PROVIDER = Electronic()
my_library.on_moved(lambda _folder: look())
