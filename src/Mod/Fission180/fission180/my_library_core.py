# SPDX-License-Identifier: LGPL-2.1-or-later
"""My Library: one library for mechanical and electronic parts. The rules, without Qt or FreeCAD (unit tested:
Fission180Tests/unit/test_my_library_core.py). The contract: docs/fission180/dev/tracks/my-library.md.

    <the folder>/Mechanical/<Category>/<Name>.FCStd     an ordinary Fission 180 design with one component
    <the folder>/Electronics/                           ordinary KiCad files (electronics_my_library.py reads those)

What is known about a mechanical part (FACTS) stands in the design's own properties (Document.Meta, keys "Fission180.Library.*")
and is read here without FreeCAD; its name is the file's, its category the folder's. A fact nobody gave is "" ("not stated").

    index = Index(root, cache_file); index.load(); index.refresh(); index.entries()     what lies in Mechanical
    search("socket m5", category, kind)          every provider's answer, the best first
    write_facts(path, {"supplier": "..."})       into the design file, whole or not at all

PROVIDERS: who has parts. A provider (a module or an object) has some of these; what it lacks is never asked:

    kind                                    "mechanical" or "electronic"
    search(words, category="", limit=200)   -> [Entry]      (may run on a worker thread: no Qt, no document)
    categories()                            -> [name] or {name: how many}
    picture(entry, size)                    -> QImage, PNG bytes or None
    insert(entry, doc)                      puts it into the design
    can_take(path)                          -> bool, and add_files(paths, ...) -> Report
    remove(entry)                           to the trash folder; set_facts(entry, facts), rename(entry, name)
    refresh()                               looks at its files again; True when something changed"""

import hashlib
import json
import os
import re
import threading
import time
import xml.etree.ElementTree as ElementTree
import zipfile
from dataclasses import dataclass, field

from . import find_words, versions
from .i18n import Text, english, known_text, tjoin, tr, trn

FOLDER = tr("My Library")
MECHANICAL, ELECTRONICS = "Mechanical", "Electronics"  # the two halves' folders
KINDS = ("mechanical", "electronic")
MINE, FISSION = "mine", "fission"  # Entry.origin; else the name of a further library (read only)
FACTS = ("words", "supplier", "number", "link", "license", "source", "added")
EDITABLE = ("supplier", "number", "link", "license", "words")
META = "Fission180.Library."
PICTURE = "thumbnails/Thumbnail.png"  # where FreeCAD keeps a design's picture in its file
DIGEST = "digest"  # of the file a part was made from: the same download is not kept twice
OTHER = tr("Other")  # the category of a part that has none
# Offered when a part is added; a person's own ones join them (a category is a folder)
CATEGORIES = (
    tr("Fasteners"),
    tr("Bearings"),
    tr("Shafts and Couplings"),
    tr("Gears, Belts and Chains"),
    tr("Motors and Actuators"),
    tr("Springs"),
    tr("Handles and Hinges"),
    tr("Profiles and Brackets"),
    tr("Pneumatics and Fluids"),
    tr("Seals", about="rings that keep oil or water in"),
    tr("Sensors and Switches"),
    OTHER,
)
MOST_PARTS = 20000
MOST_HEAD = 8 << 20  # bytes of a design's Document.xml read to find its facts
MOST_FACT = 500  # characters
CAD_SUFFIXES = versions.CAD_SUFFIXES
INDEX_VERSION = 1


class LibraryError(ValueError):
    """Said to the person as it is."""


@dataclass
class Entry:
    """A part as the lists show it. `origin`: MINE (it can be changed and removed), FISSION (Fission 180's own) or the name
    of a further library. `note`: what a person must know about it ("The file cannot be read"), else ""."""

    key: str
    name: str
    category: str = OTHER
    kind: str = "mechanical"
    words: str = ""
    supplier: str = ""
    number: str = ""
    license: str = ""
    source: str = ""
    origin: str = MINE
    path: str = ""
    link: str = ""
    added: str = ""
    note: str = ""


@dataclass
class Report:
    """What add_files did: the entries added, (path, why not) for the others, sentences for the person."""

    added: list = field(default_factory=list)
    refused: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    def join(self, other):
        self.added += other.added
        self.refused += other.refused
        self.notes += other.notes
        return self

    def text(self):
        """One line for the person."""
        said = []
        if len(self.added) == 1:
            said.append(tr("{part} is in My Library.", part=self.added[0].name))
        elif self.added:
            said.append(trn("{n} part is in My Library.", "{n} parts are in My Library.", len(self.added)))
        said += self.notes
        said += [tr("{file} was not added: {why}", file=os.path.basename(path), why=_sentence(why)) for path, why in self.refused]
        return tjoin(" ", said) or tr("Nothing was added.")


def _sentence(text):
    text = str(text or "").strip()
    return text if text.endswith((".", "!", "?")) else text + "."


# -- the folder ----------------------------------------------------------------------------------
def root_folder(project_folder, chosen=""):
    """The library's folder: the one the person chose, else "My Library" in the folder their designs are in."""
    return chosen or os.path.join(project_folder, FOLDER)


def mechanical_folder(root):
    return os.path.join(root, MECHANICAL)


def electronics_folder(root):
    return os.path.join(root, ELECTRONICS)


def refuse_folder(folder):
    """Why `folder` cannot be the library's folder ("" when it can). It is looked at: not on the window's thread for a
    network drive."""
    if not folder or not os.path.isabs(folder):
        return tr("Choose a folder first.")
    if os.path.isfile(folder):
        return tr("{folder} is a file, not a folder.", folder=folder)
    if not versions.writable_folder(folder):
        return tr("Fission 180 cannot write in {folder}.", folder=folder)
    return ""


def part_path(root, relative):
    """The file a key names, or LibraryError: nothing outside the library's folder is ever named by a key."""
    folder = mechanical_folder(root)
    path = os.path.normpath(os.path.join(folder, *str(relative).split("/")))
    if not relative or not versions.inside(folder, path) or not versions.is_design(path):
        raise LibraryError(tr("There is no such part in My Library."))
    return path


# -- names, categories and facts --------------------------------------------------------------------
def clean_name(text):
    """A part's name as a file can have it; what a file name cannot hold becomes "-" ("1/4-20" -> "1-4-20")."""
    text = re.sub(r'\s*[/\\|:]\s*', "-", str(text or ""))
    text = versions.clean_name(text.replace('"', " in "))[:120].strip(" .")
    return text


def clean_category(text):
    """A category is a folder; "Fasteners / Metric" is one in another. OTHER when nothing is left."""
    parts = [clean_name(p) for p in re.split(r"[/\\]", str(text or ""))]
    parts = [p for p in parts if p and p not in versions.HIDDEN_FOLDERS and not p.startswith(".")]
    return "/".join(parts[:3]) or OTHER


def category_text(name, between="/", kind=""):
    """A category as it is shown: ours in the window's language, the person's own as typed. kind "electronic": the libraries'
    own categories too ("Resistors")."""
    if isinstance(name, Text):
        return name
    ours = {str(c): c for c in CATEGORIES}
    return tjoin(between, [ours.get(part) or (known_text(part) if kind == "electronic" else part) for part in str(name).split("/")])


def clean_fact(name, value):
    """A fact in one line of sensible length; a link only when it is a web address."""
    text = "".join(c if c.isprintable() else " " for c in str(value or ""))
    text = re.sub(r"\s+", " ", text).strip()[:MOST_FACT]
    if name == "link" and not re.match(r"https?://[^\s/]", text, re.IGNORECASE):
        return ""
    return text


def name_of_file(path):
    """The name a part gets from a supplier's file: the file's, as Insert STEP names a component."""
    return clean_name(os.path.splitext(os.path.basename(path))[0]) or "Part"


def looks_like_a_number(text):
    """What was typed in a supplier's search is a part number ("91290A115", "HBN5-40"), not words ("m3 nut", "bearing")."""
    text = str(text or "").strip()
    return len(text) >= 3 and " " not in text and any(c.isdigit() for c in text)


def digest(path):
    """What tells one downloaded file from another."""
    found = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            found.update(block)
    return found.hexdigest()[:24]


# -- the facts in a design file, without FreeCAD --------------------------------------------------------
_META = re.compile(r'<Property name="Meta"[^>]*>.*?</Property>', re.DOTALL)
_END = re.compile(r"</Properties>")


def _head(path):
    """The design's own properties: Document.xml up to their end."""
    with zipfile.ZipFile(path) as archive, archive.open("Document.xml") as handle:
        text = b""
        while len(text) < MOST_HEAD:
            block = handle.read(1 << 16)
            if not block:
                break
            text += block
            end = text.find(b"</Properties>")
            if end >= 0:
                return text[: end + len(b"</Properties>")].decode("utf-8", "replace")
    raise LibraryError(tr("It is not a design of Fission 180."))


def _meta(head):
    """{key: value} of the document's Meta property."""
    found = _META.search(head)
    if not found:
        return {}
    try:
        tree = ElementTree.fromstring(found.group(0))
    except ElementTree.ParseError:
        return {}
    return {i.get("key", ""): i.get("value", "") for i in tree.iter("Item") if i.get("key")}


def read_facts(path):
    """{fact: text} of a part's file (FACTS and DIGEST, "" when not stated). LibraryError: it is no design."""
    try:
        meta = _meta(_head(path))
    except LibraryError:
        raise
    except Exception as exc:  # (no zip, no Document.xml, cut off, not readable now)
        raise LibraryError(tr("The file cannot be read ({error}).", error=str(exc)))
    facts = {name: clean_fact(name, meta.get(META + name)) for name in FACTS}
    facts[DIGEST] = clean_fact(DIGEST, meta.get(META + DIGEST))
    return facts


def content_stamp(path):
    """What tells one state of a part from another: everything in its file but its facts and its picture ("" when it cannot be
    read). A changed supplier leaves it as it was; a changed shape does not."""
    try:
        with zipfile.ZipFile(path) as archive:
            rows = ["%s %d %d" % (i.filename, i.CRC, i.file_size) for i in archive.infolist() if i.filename not in ("Document.xml", PICTURE)]
            xml = archive.read("Document.xml").decode("utf-8", "replace")
    except Exception:
        return ""
    return hashlib.sha256(("\n".join(sorted(rows)) + _META.sub("", xml, count=1)).encode("utf-8")).hexdigest()[:24]


def as_meta(facts, before=None):
    """The document's Meta with these facts in it: other keys stay, an empty fact goes."""
    meta = dict(before or {})
    for name, value in facts.items():
        if name not in FACTS and name != DIGEST:
            continue
        value = clean_fact(name, value)
        if value:
            meta[META + name] = value
        else:
            meta.pop(META + name, None)
    return meta


def _attribute(text):
    for one, other in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ('"', "&quot;"), ("'", "&apos;"), ("\n", "&#10;"), ("\r", "&#13;"), ("\t", "&#9;")):
        text = text.replace(one, other)
    return text


def write_facts(path, facts, picture=None):
    """Facts (and a PNG as the design's picture) into the design file, which is replaced whole or left as it was."""
    try:
        xml = versions.read_design_xml(path)
        head = _head(path)
        items = as_meta(facts, _meta(head))
        text = '<Property name="Meta" type="App::PropertyMap">\n            <Map count="%d">\n%s            </Map>\n        </Property>' % (
            len(items),
            "".join('                <Item key="%s" value="%s"/>\n' % (_attribute(k), _attribute(v)) for k, v in sorted(items.items())),
        )
        if _META.search(head):
            new = _META.sub(lambda _m: text, head, count=1)
        else:
            new = re.sub(r'(<Properties Count=")(\d+)"', lambda m: '%s%d"' % (m.group(1), int(m.group(2)) + 1), head, count=1)
            new = _END.sub(lambda m: text + "\n    " + m.group(0), new, count=1)
        if not xml.startswith(head):
            raise LibraryError(tr("It changed while it was written: try again."))
        versions.write_design_xml(path, new + xml[len(head) :], {PICTURE: picture} if picture else None)
    except LibraryError:
        raise
    except Exception as exc:
        raise LibraryError(tr("{file} could not be changed: {error}", file=os.path.basename(path), error=str(exc)))


def write_beside(path, data):
    """Bytes into a file: written to a new file beside it, then renamed (two computers may share the folder)."""
    from . import os_files

    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    temp = os.path.join(folder, ".sf-%d-%d.tmp" % (os.getpid(), threading.get_ident()))
    try:
        with open(temp, "wb") as handle:
            handle.write(data)
        os_files.replace_file(temp, path)
    except Exception:
        os_files.remove_file(temp)
        raise


# -- where a new part goes, and changing one ----------------------------------------------------------------
def free_path(root, category, name):
    """The file of a new part: "Screw", or "Screw 2" when there is one."""
    folder = os.path.join(mechanical_folder(root), *clean_category(category).split("/"))
    return versions.design_path(folder, versions.unique_name(folder, clean_name(name) or "Part", versions.DESIGN_SUFFIX))


def move_part(root, path, name=None, category=None):
    """Renames a part or puts it in another category; the new path. Its kept versions go along."""
    folder = mechanical_folder(root)
    if not versions.inside(folder, path) or not os.path.isfile(path):
        raise LibraryError(tr("The part is not in My Library any more."))
    old_name = versions.design_name(path)
    new_name = clean_name(old_name if name is None else name)
    if not new_name:
        raise LibraryError(tr("Give the part a name."))
    place = os.path.dirname(path) if category is None else os.path.join(folder, *clean_category(category).split("/"))
    target = versions.design_path(place, new_name)
    if target == path:
        return path
    if os.path.exists(target) and not versions.same_path(target, path):
        raise LibraryError(tr("There is already a part called {part} in {category}.", part=new_name, category=category_text(clean_category(os.path.relpath(place, folder)))))
    try:
        os.makedirs(place, exist_ok=True)
        from . import os_files

        os_files.move_path(path, target)
        kept = os.path.join(os.path.dirname(path), old_name + versions.VERSIONS_SUFFIX)
        if os.path.isdir(kept):
            os_files.move_path(kept, os.path.join(place, new_name + versions.VERSIONS_SUFFIX))
    except OSError as exc:
        raise LibraryError(tr("{part} could not be moved: {error}", part=old_name, error=str(exc)))
    _drop_empty(folder, os.path.dirname(path))
    return target


def _drop_empty(top, folder):
    """An empty category folder goes (never the library's own)."""
    while versions.inside(top, folder) and not versions.same_path(top, folder):
        try:
            os.rmdir(folder)
        except OSError:
            return
        folder = os.path.dirname(folder)


def trash_part(root, path):
    """To the library's trash folder, as the Data Panel does with designs; its new path."""
    if not versions.inside(mechanical_folder(root), path) or not os.path.isfile(path):
        raise LibraryError(tr("The part is not in My Library any more."))
    try:
        target = versions.trash_design(path, root)
    except OSError as exc:
        raise LibraryError(tr("{part} could not be removed: {error}", part=versions.design_name(path), error=str(exc)))
    _drop_empty(mechanical_folder(root), os.path.dirname(path))
    return target


# -- the index of Mechanical ----------------------------------------------------------------------------------
def _files(folder):
    """(relative path with "/", path, stat) of every design under the folder; links to other folders are not followed."""
    count = 0
    for here, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in versions.HIDDEN_FOLDERS and not d.startswith(".") and not d.endswith(versions.VERSIONS_SUFFIX))
        for name in sorted(names):
            if name.startswith(".") or not versions.is_design(name):
                continue
            path = os.path.join(here, name)
            try:
                stat = os.stat(path)
            except OSError:
                continue
            count += 1
            if count > MOST_PARTS:
                return
            yield os.path.relpath(path, folder).replace(os.sep, "/"), path, stat


def drive_away(root):
    """The library's folder is not there because its drive is not (a NAS that is off, an unplugged disk: the folder it is in is
    missing or empty), rather than thrown away."""
    if os.path.isdir(root):
        return False
    try:
        return not os.listdir(os.path.dirname(os.path.abspath(root)))
    except OSError:
        return True


class Index:
    """What lies in Mechanical. entries() answers from memory at once; refresh() looks at the folder (on a worker thread for
    a network drive) and reads only files that are new or changed. The cache file can be deleted at any time."""

    def __init__(self, root, cache_file=None):
        self.root = root
        self.cache_file = cache_file
        self.offline = False  # the folder was not there at the last look: what is known stays listed
        self.looked = False
        self._rows = {}  # relative path -> {"stamp": [mtime_ns, size], "facts": {...}, "note": str}
        self._lock = threading.Lock()
        self._looking = threading.Lock()

    def load(self):
        """The rows of the last time, so that something shows before the first look."""
        try:
            with open(self.cache_file, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if data.get("version") != INDEX_VERSION or data.get("root") != self.root:
                return self
            rows = {}
            for key, row in data["parts"].items():
                facts = {n: clean_fact(n, row["facts"].get(n)) for n in FACTS + (DIGEST,)}
                rows[str(key)] = {"stamp": list(row["stamp"]), "facts": facts, "note": clean_fact("note", row.get("note"))}
        except Exception:  # (none, or not ours: made again)
            return self
        with self._lock:
            self._rows = rows
        return self

    def _keep(self):
        if not self.cache_file:
            return
        with self._lock:
            data = {"version": INDEX_VERSION, "root": self.root, "parts": self._rows}
            text = json.dumps(data)
        try:
            versions.atomic_write_text(self.cache_file, text)
        except OSError:
            pass  # (no cache: read again next time)

    def refresh(self):
        """Looks at the folder; True when something is different from before."""
        with self._looking:
            folder = mechanical_folder(self.root)
            there = os.path.isdir(folder)
            if not there and self._rows and drive_away(self.root):
                changed, self.offline, self.looked = not self.offline, True, True
                return changed
            changed, self.offline, self.looked = self.offline or not self.looked, False, True
            with self._lock:
                before = dict(self._rows)
            rows = {}
            for key, path, stat in _files(folder) if there else ():
                stamp = [stat.st_mtime_ns, stat.st_size]
                row = before.get(key)
                if row is None or row["stamp"] != stamp:
                    try:
                        row = {"stamp": stamp, "facts": read_facts(path), "note": ""}
                    except LibraryError as exc:
                        row = {"stamp": stamp, "facts": {}, "note": str(exc)}
                rows[key] = row
            if rows != before:
                changed = True
                with self._lock:
                    self._rows = rows
                self._keep()
            return changed

    def _entry(self, key, row):
        facts = row["facts"]
        folder, _, name = key.rpartition("/")
        return Entry(
            key="mech:" + key,
            name=versions.design_name(name),
            category=folder or OTHER,
            kind="mechanical",
            origin=MINE,
            path=os.path.join(mechanical_folder(self.root), *key.split("/")),
            note=row["note"] or (tr("My Library's folder cannot be reached now.") if self.offline else ""),
            **{n: facts.get(n, "") for n in FACTS},
        )

    def entries(self):
        with self._lock:
            rows = list(self._rows.items())
        return [self._entry(key, row) for key, row in rows]

    def entry_of(self, path):
        """The entry of a part's file, or None."""
        try:
            key = os.path.relpath(path, mechanical_folder(self.root)).replace(os.sep, "/")
        except ValueError:  # (another drive)
            return None
        with self._lock:
            row = self._rows.get(key)
        return self._entry(key, row) if row else None

    def same(self, file_digest):
        """The entry made from the same file, or None."""
        with self._lock:
            keys = [k for k, row in self._rows.items() if file_digest and row["facts"].get(DIGEST) == file_digest]
        return self._entry(keys[0], self._rows[keys[0]]) if keys else None


# -- searching --------------------------------------------------------------------------------------------------
def words_of(text):
    """The words of a search or a text: "M5 x 16", "M5x16" and "m5×16" are the same, and 1/4-20 is the 1-4-20 of a file."""
    text = find_words.fold(str(text or "")).replace("×", "x").replace("/", "-").replace("_", " ")
    text = re.sub(r"(?<=\d)\s*x\s*(?=\d)", "x", text)
    return [w for w in re.split(r"[^\w\u0900-\u0963.\"%-]+", text) if w]  # (Hindi's vowel signs are no letters to \w)


def _points(word, texts):
    best = 0
    for text, weight in texts:
        at = text.find(word)
        while at >= 0:
            begins = at == 0 or not text[at - 1].isalnum()
            end = at + len(word)
            ends = end == len(text) or not text[end].isalnum()
            best = max(best, weight * (4 if begins and ends else 3 if begins else 1))
            at = text.find(word, at + 1)
    return best


def _ways(text):
    """The text, and its translation as it may be typed."""
    ways = find_words.ways(text)
    return (english(text), *ways) if isinstance(text, Text) else ways or ("",)


def score(entry, words):
    """How well an entry fits the words (a text or a list): 0 when one of them is nowhere in it. The part number and the name
    count most."""
    wanted = words_of(words) if isinstance(words, str) else list(words)
    if not wanted:
        return 1
    category = tjoin("/", [find_words.known(part) for part in entry.category.split("/")])  # (a folder's name: English)
    texts = [(" ".join(words_of(way)), weight) for text, weight in (
        (entry.number, 12), (entry.name, 10), (entry.words, 5), (category, 4), (entry.supplier, 4), (entry.source, 2), (entry.license, 1))
        for way in _ways(text)]
    total = 0
    for word in wanted:
        points = _points(word, texts)
        if not points:
            return 0
        total += points
    return total + (100 if texts[0][0] and texts[0][0] == " ".join(wanted) else 0)


def pick(entries, words="", category="", limit=200):
    """The entries that fit, the best first (without words: by name). A category holds what is in its sub-categories."""
    wanted = words_of(words)
    top = clean_category(category) if category else ""
    found = []
    for entry in entries:
        if top and entry.category != top and not entry.category.startswith(top + "/"):
            continue
        points = score(entry, wanted)
        if points:
            found.append((-points, entry.name.lower(), entry.key, entry))
    found.sort(key=lambda row: row[:3])
    return [row[3] for row in found[:limit]]


# -- the providers ------------------------------------------------------------------------------------------------
PROVIDERS = []
PROVIDER_MODULES = ["my_library", "electronics_my_library"]  # each has PROVIDER; read at the first search
_state = {"read": False, "warn": None}


def register(provider):
    if provider not in PROVIDERS:
        PROVIDERS.append(provider)
    return provider


def _warn(text):
    try:
        if _state["warn"] is None:
            from . import warn

            _state["warn"] = warn
        _state["warn"](text)
    except Exception:
        print("[Fission 180] " + text)


def providers(kind=None):
    """Everybody who has parts (of that kind). One whose module cannot be read is left out, and the log says so."""
    if not _state["read"]:
        _state["read"] = True
        import importlib

        for name in PROVIDER_MODULES:
            try:
                module = importlib.import_module("." + name, __package__)
                for provider in getattr(module, "MORE_PROVIDERS", ()):
                    register(provider)
                register(module.PROVIDER)
            except ModuleNotFoundError as exc:
                if name not in str(exc):  # (the module itself missing: this copy has no such half)
                    _warn("My Library: %s: %s" % (name, exc))
            except Exception as exc:
                _warn("My Library: %s: %s" % (name, exc))
    return [p for p in PROVIDERS if kind is None or getattr(p, "kind", None) == kind]


def search(words="", category="", kind=None, limit=200):
    """[Entry] of all providers, the best first. A provider that fails is left out, the others still answer."""
    found = []
    for provider in providers(kind):
        try:
            found += provider.search(words, category, limit=limit)
        except Exception as exc:
            _warn("My Library: a search failed: %s" % exc)
    order = {MINE: 0, FISSION: 2}
    wanted = words_of(words)
    # (a provider may know more words for a part than its entry shows: found stays found)
    found.sort(key=lambda e: (-score(e, wanted) if wanted else 0, order.get(e.origin, 1), e.name.lower(), e.key))
    return found[:limit]


def categories(kind=None):
    """{category: how many parts} of all providers, by name."""
    found = {}
    for provider in providers(kind):
        try:
            theirs = provider.categories()
            theirs = theirs if isinstance(theirs, dict) else {name: 0 for name in theirs}
            for name, count in theirs.items():
                found[name] = found.get(name, 0) + count
        except Exception as exc:
            _warn("My Library: categories: %s" % exc)
    return dict(sorted(found.items(), key=lambda row: (row[0] == OTHER, row[0].lower())))


def provider_of(entry):
    """Who an entry came from (by its kind and origin)."""
    for provider in providers(entry.kind):
        owns = getattr(provider, "owns", None)
        try:
            if owns is None or owns(entry):
                return provider
        except Exception as exc:
            _warn("My Library: %s" % exc)
    raise LibraryError(tr("{part} cannot be used on this computer.", part=entry.name))


def taker_of(path):
    """The provider that can add this file, or None."""
    for provider in providers():
        try:
            if getattr(provider, "can_take", None) and provider.can_take(path):
                return provider
        except Exception as exc:
            _warn("My Library: %s: %s" % (os.path.basename(path), exc))
    return None


def add_files(paths, **facts):
    """Files to whoever can take them; a Report."""
    report, groups = Report(), []
    for path in paths:
        taker = taker_of(path)
        if taker is None:
            report.refused.append((path, tr("My Library takes STEP and IGES files, Fission 180 designs, and KiCad or EAGLE parts")))
            continue
        for one, theirs in groups:
            if one is taker:
                theirs.append(path)
                break
        else:
            groups.append((taker, [path]))
    for taker, theirs in groups:
        try:
            report.join(taker.add_files(theirs, **facts))
        except LibraryError as exc:
            report.refused += [(path, str(exc)) for path in theirs]
        except Exception as exc:
            _warn("My Library: adding: %s" % exc)
            report.refused += [(path, str(exc)) for path in theirs]
    return report


def today():
    return time.strftime("%Y-%m-%d")
