# SPDX-License-Identifier: LGPL-2.1-or-later
"""Takes the files of a Partdown design in: a folder, a .zip, one file (with the files it uses,
found beside it) or texts by name, as an AI tool sends them. Pure logic, standard library only. An SVG or DXF comes
along when a file of the design names it: its bytes as a text, one letter for each (bytes_of).

They can come from a stranger, so they are data: read as text and nothing else, never from outside
the folder or the zip, never through a link, and never more than the limits below. What cannot be
taken as a whole raises Refused with a sentence for a person; a single file that is left out is
listed with its reason."""

import hashlib
import os
import re
import stat
import zipfile

from . import text as text_
from .text import FIRST_LINE, MAX_TEXT, Trouble
from ..i18n import tfmt, tjoin, tr

MAX_ALL = 5000000  # bytes of all files together
MAX_ENTRIES = 2000  # files looked at in a folder or a zip
MAX_TAKEN = 300  # files of one design
MAX_FOLDERS = 8  # folders in folders
ENDINGS = (".part.txt", ".asm.txt", ".part", ".asm")
FINISHED = (".step", ".stp")  # the finished shapes of a design
DRAWINGS = (".svg", ".dxf")  # what an import() in a sketch can name
MAX_DRAWING = 2000000  # bytes of one of them
SKIPPED = (".git", "__MACOSX", "node_modules")  # folders that hold no design
MESH = tr("It holds the numbers of a mesh, which the design itself does not need.")

_USES = re.compile(r'"([^"\n]{1,200}?\.(?:part|asm|step|stp))(?:\.txt)?"', re.IGNORECASE)
_DRAWS = re.compile(r'"([^"\n]{1,200}?\.(?:svg|dxf))"', re.IGNORECASE)
_DRIVE = re.compile(r"[A-Za-z]:")


class Refused(Trouble):
    """These files cannot be taken; reason says why."""

    def __init__(self, reason):
        Trouble.__init__(self, reason, 0, "refused")


def read(source):
    """{"files": {"lid.part": text, ...}, "main": name or None, "left_out": [{"file", "reason"}]}
    of a path (folder, .zip, one file) or of {name: text}. plan.make() takes this."""
    if isinstance(source, dict):
        return _texts(source)
    path = os.fspath(source)
    if "\0" in path:
        raise Refused(tr("This is not a path."))
    if os.path.isdir(path):
        return _folder(path)
    if not os.path.exists(path):
        raise Refused(tr("There is no such file: {path}", path=path))
    if not os.path.isfile(path):
        raise Refused(tr("This is not a file that can be read: {path}", path=path))
    if zipfile.is_zipfile(path):
        return _zip(path)
    return _one(path)


def looks_like(path):
    """Is this a Partdown file, or a folder or .zip with one in it? Says no instead of raising."""
    try:
        if os.path.isdir(path) or zipfile.is_zipfile(path):
            return bool(read(path)["files"])
        return text_.version(_decoded(_bytes(path, 20000, cut=True), path, cut=True)) is not None
    except (Trouble, OSError, ValueError):
        return False


def steps_named(texts):
    """The names, without their folders, of the STEP files that these texts name."""
    named = {name for source in texts for name in _USES.findall(source)}
    return {name.replace("\\", "/").rsplit("/", 1)[-1] for name in named if name.lower().endswith(FINISHED)}


def stamp(row):
    """What tells one version of a STEP file from another: a digest of its bytes ("" when it cannot be read)."""
    if "stamp" not in row:
        digest = hashlib.sha1()
        try:
            if "entry" in row:
                with zipfile.ZipFile(row["path"]) as packed, packed.open(row["entry"]) as opened:
                    for block in iter(lambda: opened.read(1 << 20), b""):
                        digest.update(block)
            else:
                with open(row["path"], "rb") as opened:
                    for block in iter(lambda: opened.read(1 << 20), b""):
                        digest.update(block)
            row["stamp"] = digest.hexdigest()[:20]
        except (OSError, RuntimeError, NotImplementedError, KeyError, zipfile.BadZipFile):
            row["stamp"] = ""
    return row["stamp"]


def plain_name(name):
    """ "project\\lid.part.txt" as "project/lid.part"; refuses a name that leads elsewhere."""
    said = str(name)[:200]
    name = str(name).replace("\\", "/")
    parts = name.split("/")
    if "\0" in name or any(ord(c) < 32 for c in name) or len(name) > 400:
        raise Refused(tr("A file has a name that cannot be used: {name}", name="%r" % (said),))
    if name.startswith("/") or _DRIVE.match(name):
        raise Refused(tr("This name leads outside the design's own folder: {name}", name=said))
    if ".." in parts:
        raise Refused(tr("This name climbs out of the design's own folder: {name}", name=said))
    parts = [p for p in parts if p not in ("", ".")]
    if not parts:
        raise Refused(tr("A file has no name."))
    name = "/".join(parts)
    return name[:-4] if name.lower().endswith((".part.txt", ".asm.txt")) else name


def leads_out(name):
    """Is this the name of a file outside the design's own folder?"""
    try:
        plain_name(name)
        return False
    except Refused:
        return True


def bytes_of(drawing):
    """The bytes of an SVG or DXF as read() gives it."""
    try:
        return drawing.encode("latin-1")
    except UnicodeEncodeError:  # (a text that did not come through read())
        return drawing.encode("utf-8")


# ---- what is taken


class _Taken:
    """The files taken so far, with the limits watched over all of them."""

    def __init__(self):
        self.files, self.left_out, self.size = {}, [], 0
        self.steps = []  # STEP files that came along: {"name", "path"}, and "entry" when `path` is a zip
        self.drawings = {}  # name of an SVG or DXF that is there -> what gives its bytes

    def leave(self, name, reason):
        self.left_out.append({"file": name, "reason": reason})

    def add(self, name, source):
        """One text by its plain name. A text that is no Partdown is left out."""
        source = source.replace("\r\n", "\n").replace("\r", "\n")  # (the same files saved on Windows are the same)
        said = text_.version(source)
        if said is None:
            self.leave(name, tr("It is not a Partdown file: its first line is not {line}.", line=FIRST_LINE))
            return
        if not name.lower().endswith((".part", ".asm")):
            kind = re.search(r"^[ \t]*(part|assembly)\b", source, re.MULTILINE)
            name = re.sub(r"\.txt$", "", name) + (".asm" if kind and kind.group(1) == "assembly" else ".part")
        if name in self.files:
            raise Refused(tr("Two files have the same name: {name}", name=name))
        self.size += len(source)
        if self.size > MAX_ALL:
            raise Refused(tr("These files are too large together: more than {size} MB.", size=MAX_ALL // 1000000))
        if len(self.files) >= MAX_TAKEN:
            raise Refused(tr("These are more than {most} files.", most=MAX_TAKEN))
        self.files[name] = source

    def draw(self):
        """Takes the drawings that the files name, and no others."""
        for user, source in list(self.files.items()):
            for wanted in _drawn_by(user, source):
                here = [name for name in wanted if name in self.drawings]
                if not here or here[0] in self.files:
                    continue
                try:
                    data = self.drawings[here[0]]()
                except Refused as refused:
                    self.leave(here[0], refused.reason)
                    continue
                except OSError as error:
                    self.leave(here[0], tr("It could not be read ({reason}).", reason=(error.strerror or tr("no access"))))
                    continue
                self.size += len(data)
                if self.size > MAX_ALL:
                    raise Refused(tr("These files are too large together: more than {size} MB.", size=MAX_ALL // 1000000))
                if len(self.files) >= MAX_TAKEN:
                    raise Refused(tr("These are more than {most} files.", most=MAX_TAKEN))
                self.files[here[0]] = data.decode("latin-1")

    def done(self, main=None):
        self.draw()
        if not self.files:
            known = [tfmt("{file}: {reason}", file=o["file"], reason=o["reason"]) for o in self.left_out[:3]]
            if known:
                raise Refused(tr("There is no Partdown file here. ({files})", files=tjoin("; ", known)))
            raise Refused(tr("There is no Partdown file here."))
        files, top = self.files, _common(self.files)
        if top:  # (a zip of a folder: the folder's own name says nothing)
            files = {name[len(top) :]: source for name, source in files.items()}
            main = main[len(top) :] if main and main.startswith(top) else main
            inner = [dict(s, name=s["name"][len(top) :]) for s in self.steps if s["name"].startswith(top)]
            self.steps = [s for s in self.steps if not s["name"].startswith(top)] + inner
        out = {"files": files, "main": main, "left_out": self.left_out}
        return dict(out, steps=self.steps) if self.steps else out


def _common(names):
    """ "project/" when every name begins with it, else ""."""
    folders = [name.split("/")[:-1] for name in names]
    same = []
    for level in zip(*folders):
        if len(set(level)) != 1:
            break
        same.append(level[0])
    return "/".join(same) + "/" if same else ""


def _drawn_by(user, source):
    """[the names that each SVG or DXF can have that the file `user` names: beside it, or from the top]"""
    beside = user.rsplit("/", 1)[0] + "/" if "/" in user else ""
    names = [plain_name(name) for name in dict.fromkeys(_DRAWS.findall(source)) if not leads_out(name)]
    return [list(dict.fromkeys((beside + name, name))) for name in names]


def _a_drawing(data, name):
    if len(data) > MAX_DRAWING:
        raise Refused(tr("{file} is too large: more than {size} MB.", file=name.rsplit("/", 1)[-1], size=MAX_DRAWING // 1000000))
    return data


def _wanted(name):
    """(is it worth a look, the reason when it is left out for its name)"""
    low = name.lower()
    base = low.rsplit("/", 1)[-1]
    if base.startswith("."):
        return False, None
    if low.endswith((".mesh.txt", ".mesh")):
        return False, MESH
    return low.endswith(ENDINGS) or low.endswith(".txt") or "." not in base, None


def _decoded(data, name, cut=False):
    """Bytes as text: UTF-8, or UTF-16 with its mark."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        coding = "utf-16"
    else:
        coding = "utf-8-sig"
        if b"\0" in data:
            raise Refused(tr("This is not a text file: {name}", name=name))
    try:
        return data.decode(coding, "ignore" if cut else "strict")
    except UnicodeDecodeError as error:
        line = data.count(b"\n", 0, error.start) + 1
        raise Refused(tr("{name} is not saved as UTF-8 text (line {line}).", name=name, line="%d" % (line,)))


def _bytes(path, limit, cut=False):
    """The bytes of one regular file, never through a link and never more than the limit."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    handle = os.open(path, flags)
    with os.fdopen(handle, "rb") as opened:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            raise Refused(tr("This is not a plain file: {path}", path=path))
        data = opened.read(limit + (0 if cut else 1))
    if len(data) > limit:
        raise Refused(tr("{file} is too large: more than {size} MB.", file=os.path.basename(path), size=limit // 1000000))
    return data


# ---- the ways in


def _texts(source):
    out = _Taken()
    if len(source) > MAX_ENTRIES:
        raise Refused(tr("These are more than {most} files.", most=MAX_ENTRIES))
    for name, content in source.items():
        name = plain_name(name)
        _look, reason = _wanted(name)
        if reason:
            out.leave(name, reason)
            continue
        if not isinstance(content, str):
            raise Refused(tr("{name} has to come as a text.", name=name))
        if len(content) > MAX_TEXT:
            raise Refused(tr("{name} is too large: more than {most} characters.", name=name, most=MAX_TEXT))
        if name.lower().endswith(DRAWINGS):
            out.drawings[name] = lambda name=name, content=content: _a_drawing(content.encode("utf-8"), name)
            continue
        out.add(name, content)
    return out.done()


def _folder(path):
    out, seen = _Taken(), 0
    top = os.path.abspath(path)
    for folder, folders, names in os.walk(top, followlinks=False):
        inner = os.path.relpath(folder, top).replace(os.sep, "/")
        inner = "" if inner == "." else inner + "/"
        folders[:] = sorted(
            f for f in folders if f not in SKIPPED and not f.startswith(".") and inner.count("/") < MAX_FOLDERS
        )
        for name in sorted(names):
            seen += 1
            if seen > MAX_ENTRIES:
                raise Refused(
                    tr("This folder holds more than {most} files. Choose the folder of the design itself.", most=MAX_ENTRIES)
                )
            _look_at(out, os.path.join(folder, name), inner + name)
    return out.done()


def _look_at(out, path, name):
    """One file of a folder: taken when it is Partdown, else passed over (of a STEP file: that it is there)."""
    look, reason = _wanted(name)
    if reason:
        out.leave(name, reason)
    if name.lower().endswith(DRAWINGS):
        out.drawings[name] = lambda: _drawing_at(path)
        return
    if not look and not name.lower().endswith(FINISHED):
        return
    named = name.lower().endswith(ENDINGS)
    try:
        if not stat.S_ISREG(os.stat(path, follow_symlinks=False).st_mode):
            if named:
                out.leave(name, tr("It is a link to another place, and links are not followed."))
            return
        if name.lower().endswith(FINISHED):
            out.steps.append({"name": name, "path": path})
            return
        if not named and text_.version(_decoded(_bytes(path, 20000, True), name, True)) is None:
            return
        source = _decoded(_bytes(path, MAX_TEXT * 4), name)
    except Refused as refused:
        if named:
            out.leave(name, refused.reason)
        return
    except OSError as error:
        out.leave(name, tr("It could not be read ({reason}).", reason=(error.strerror or tr("no access"))))
        return
    out.add(plain_name(name), source)


def _drawing_at(path):
    if os.path.islink(path):
        raise Refused(tr("It is a link to another place, and links are not followed."))
    return _bytes(path, MAX_DRAWING)


def _zip(path):
    out = _Taken()
    out.path = os.path.abspath(path)
    try:
        with zipfile.ZipFile(path) as packed:
            entries = packed.infolist()
            if len(entries) > MAX_ENTRIES:
                raise Refused(tr("This zip holds more than {most} files.", most=MAX_ENTRIES))
            for entry in entries:  # (all names first: one that climbs out refuses the whole zip)
                plain_name(entry.filename)
                if stat.S_ISLNK(entry.external_attr >> 16):
                    raise Refused(tr("This zip has a link to another place in it: {name}", name=entry.filename[:200]))
            left = MAX_ALL * 2
            for entry in entries:
                left -= _unpacked(out, packed, entry, left)
            out.draw()  # (as long as the zip is open)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, EOFError, OSError) as error:
        raise Refused(tr("This zip cannot be read ({reason}).", reason=(str(error)[:100] or tr("it is damaged"))))
    except RuntimeError:
        raise Refused(tr("This zip is locked with a password."))
    except Exception as error:
        if isinstance(error, Trouble):
            raise
        raise Refused(tr("This zip cannot be read: it is damaged ({error}).", error=type(error).__name__))
    return out.done()


def _unpacked(out, packed, entry, left):
    """Takes one entry; how many bytes it was. What the zip says about its size is not believed."""
    if entry.is_dir() or any(p in SKIPPED for p in entry.filename.split("/")):
        return 0
    name = plain_name(entry.filename)
    look, reason = _wanted(entry.filename)
    if reason:
        out.leave(name, reason)
    if name.lower().endswith(DRAWINGS):
        out.drawings[name] = lambda: _a_drawing(_read_entry(packed, entry), name)
        return 0
    if name.lower().endswith(FINISHED):
        out.steps.append({"name": name, "path": out.path, "entry": entry.filename})
    if not look:
        return 0
    limit = min(MAX_TEXT * 4, left)
    named = entry.filename.lower().endswith(ENDINGS)
    with packed.open(entry) as opened:
        data = opened.read(20000)
        if not named and text_.version(_decoded(data, name, True)) is None:
            return len(data)
        data += opened.read(limit - len(data) + 1) if limit > len(data) else b"x"
    if len(data) > limit:
        raise Refused(tr("{name} in this zip is too large when it is unpacked.", name=name))
    try:
        out.add(name, _decoded(data, name))
    except Refused as refused:
        if name in out.files or out.size > MAX_ALL:
            raise
        out.leave(name, refused.reason)
    return len(data)


def _read_entry(packed, entry):
    with packed.open(entry) as opened:
        return opened.read(MAX_DRAWING + 1)


def _one(path):
    """One file, and those that it uses, from its own folder and the folders in it."""
    out, folder = _Taken(), os.path.dirname(os.path.abspath(path))
    base = os.path.basename(path)
    source = _decoded(_bytes(os.path.realpath(path), MAX_TEXT * 4), base)
    if text_.version(source) is None:
        raise Refused(tr("{file} is not a Partdown file: its first line is not {line}.", file=base, line=FIRST_LINE))
    first = plain_name(base)
    out.add(first, source)
    main = next(iter(out.files))
    todo, asked = [(first, source)], {first}
    while todo:
        user, source = todo.pop()
        beside = user.rsplit("/", 1)[0] + "/" if "/" in user else ""
        for name in dict.fromkeys(_USES.findall(source)):
            try:
                name = plain_name(name)
            except Refused:
                if name.lower().endswith(FINISHED):  # (the line that names it says that it did not come along)
                    continue
                raise
            for wanted in dict.fromkeys((beside + name, name)):
                if wanted in asked:
                    break
                found = _beside(folder, wanted)
                if found is None:
                    continue
                asked.add(wanted)
                before = len(out.files)
                _look_at(out, found, wanted + ".txt" if found.lower().endswith(".txt") else wanted)
                if len(out.files) > before:
                    todo.append((wanted, out.files[wanted]))
                break
        for names in _drawn_by(user, source):
            for name in names:
                found = _beside(folder, name)
                if found is not None and found.lower().endswith(DRAWINGS):
                    _look_at(out, found, name)
    for ending in FINISHED:  # (beside one file only its own: a folder of downloads has others)
        beside = os.path.join(folder, re.sub(r"\.(part|asm)$", "", first) + ending)
        if any(step["path"] == beside for step in out.steps):
            break
        if os.path.isfile(beside) and not os.path.islink(beside):
            out.steps.append({"name": os.path.basename(beside), "path": beside})
            break
    return out.done(main)


def _beside(folder, name):
    """The path of a used file in a folder, with or without .txt, or None. No folder on the way
    may be a link."""
    at = folder
    for part in name.split("/")[:-1]:
        at = os.path.join(at, part)
        if os.path.islink(at) or not os.path.isdir(at):
            return None
    base = name.rsplit("/", 1)[-1]
    for ending in (".txt", ""):
        path = os.path.join(at, base + ending)
        if os.path.lexists(path):
            return path
    return None


# ---- in several portions


def _begins(name, content):
    """Is this the beginning of a file, not more of one?"""
    if name.lower().endswith(".svg"):
        return re.match(r"\ufeff?\s*<(\?xml|!DOCTYPE|!--|svg)", content) is not None
    if name.lower().endswith(".dxf"):
        return re.match(r"\s*(0\s+SECTION|999)\s", content) is not None
    return text_.version(content) is not None


class Portions:
    """A design that comes in several calls, because its text is too long for one."""

    def __init__(self):
        self.texts, self.size = {}, 0

    def add(self, files):
        """Some files by name. A text for a name that is here already goes on where that one stopped,
        unless it begins as a file does: then it takes the old one's place. Returns all names."""
        for name, content in files.items():
            name = plain_name(name)
            if not isinstance(content, str):
                raise Refused(tr("{name} has to come as a text.", name=name))
            before = self.texts.get(name, "")
            whole = content if _begins(name, content) else before + content
            size = self.size + len(whole) - len(before)
            if size > MAX_ALL:
                raise Refused(tr("These files are too large together: more than {size} MB.", size=MAX_ALL // 1000000))
            if name not in self.texts and len(self.texts) >= MAX_TAKEN:
                raise Refused(tr("These are more than {most} files.", most=MAX_TAKEN))
            self.size, self.texts[name] = size, whole
        return sorted(self.texts)

    def read(self):
        return read(self.texts)
