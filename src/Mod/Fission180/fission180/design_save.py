# SPDX-License-Identifier: LGPL-2.1-or-later
"""Saving a design whole or not at all (files bug hunt, 2026-12-21).

FreeCAD 1.1.4's own save writes "<design>.FCStd.<uuid>" and renames it over the design. It does
not look whether everything was written: on a full disk (or a network drive that goes away) the
cut-off file took the design's place, save() raised nothing, and Fission 180 marked the design as
saved, threw its recovery copy away and kept the cut-off file as a version. A failed saveAs()
also left the design pointing at the place that had failed.

save() here does it in steps, each checked before the next:

  1. FreeCAD writes the design to a stage (Document.saveCopy, fast_writing): in a hidden
     folder beside the design, or on this computer's own disk when the design lives on a
     network drive (FreeCAD writes in tiny pieces: a 60 MB design took minutes there).
  2. The stage is checked: whole() reads the list at the end of the file and finds every part.
     FreeCAD wrote it unpacked, which holds the window for a third of the time; pack() packs it on
     the worker thread of the next step.
  3. publish() puts it in the design's place in one move. From this computer to a network
     drive it is first copied beside the design in big pieces, on a worker thread (`runner`)
     so the window can show how far it is and be told to stop.

Whatever goes wrong before that last move, the design on disk stays the one saved before, and
SaveError says in plain words what happened. No Qt here; FreeCAD only through the document given.
"""

import contextlib
import datetime
import errno
import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
import time
import uuid
import zipfile
import zlib

from . import crashlog_core, drawing_sign, save_picture, turns
from .i18n import tr

SUFFIX = ".FCStd"
STAGE_PREFIX = ".fission180-save-"
CHUNK = 1 << 20
REPLACE_TRIES = 40  # another program (a sync app, an antivirus) may hold the file a moment
REPLACE_PAUSE_S = 0.25

STATE = {"saving": None, "begun": 0}  # the name of the document being saved now; how many saves began
_STAGED = {}  # a stage's path -> the design it will be
_COPIES = set()  # the copies save_copy is writing


class SaveError(Exception):
    """The design was not saved; the message is for the person. `stage`: a whole copy of it
    on this computer, when there is one (the caller keeps or removes it)."""

    def __init__(self, message, stage=None):
        super().__init__(message)
        self.stage = stage


class Stopped(SaveError):
    """The person pressed Stop."""


def _key(path):
    return os.path.normcase(os.path.abspath(str(path)))


def is_stage(path):
    """FreeCAD tells its listeners about every file it writes: is this one only a stage (or a
    recovery copy), not the design?"""
    return bool(path) and _key(path) in _STAGED


def final_path(path):
    """The design a stage or recovery copy stands for (paths kept in it are relative to that
    design's folder); any other path as it is."""
    return _STAGED.get(_key(path), path) if path else path


def saving():
    return STATE["saving"] is not None


def finishes(path):
    """FreeCAD says it wrote this file: does finish_copy come to it by itself? (A script may have FreeCAD save a design.)"""
    return _key(path) in _STAGED or _key(path) in _COPIES


# -- is a file whole? -------------------------------------------------------------------------
def whole(path):
    """A design file with nothing cut off: the list of its parts at the end is there, names
    Document.xml, and each part begins where the list says. Reads little (a network drive)."""
    try:
        with zipfile.ZipFile(path) as archive:
            infos = archive.infolist()
            if "Document.xml" not in {info.filename for info in infos}:
                return False
            for info in infos:
                archive.fp.seek(info.header_offset)
                if archive.fp.read(4) != b"PK\x03\x04":
                    return False
        return True
    except Exception:  # (zipfile raises many kinds for a damaged file)
        return False


def note(path):
    """The words at the end of a design file, which no reader of designs looks at: FreeCAD writes "FreeCAD Document" there."""
    try:
        with zipfile.ZipFile(path) as archive:
            return archive.comment.decode("utf-8", "replace")
    except Exception:
        return ""


def add_note(path, text):
    """`text` after the words at the end of a design file that was just written. (They are gone with the next save.)"""
    with open(path, "r+b") as file:
        size = file.seek(0, 2)
        start = file.seek(max(0, size - 66000))
        tail = file.read()
        end = tail.rfind(b"PK\x05\x06")
        words_there = tail[end + 22 :] if end >= 0 else b""
        if end < 0 or struct.unpack("<H", tail[end + 20 : end + 22])[0] != len(words_there):
            raise ValueError("no list of its parts at the end")  # no-tr
        words_there += text.encode("utf-8")
        if len(words_there) > 65535:
            raise ValueError("too long for the end of a file")  # no-tr
        file.seek(start + end + 20)
        file.write(struct.pack("<H", len(words_there)) + words_there)


_PARTS = re.compile(r'\bfile="([^"/\\]+\.(?:brp|bin|bms))"')


def damage(path, full=True):
    """What is wrong with a design file, in words for a person, or "" when it is whole. FreeCAD
    opens a file that was cut off or has a hole without a word, with the parts it could not
    read empty. full: every part is read and its check number compared (seconds for a big
    file; not over a network)."""
    try:
        if not os.path.exists(path):
            return tr("it is not there any more")
        if os.path.getsize(path) == 0:
            return tr("it is empty (0 bytes)")
    except OSError as exc:
        return tr("it could not be read ({error})", error=words(exc))
    if not whole(path):
        return tr("a part of it is missing: it was cut off, or it is no design")
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            text = archive.read("Document.xml").decode("utf-8", "replace")
            lost = sorted({name for name in _PARTS.findall(text) if name not in names})
            if lost:
                return tr("{count} of its shapes are missing", count=len(lost))
            if full and archive.testzip() is not None:
                return tr("a part of it cannot be read")
    except OSError as exc:
        return tr("it could not be read ({error})", error=words(exc))
    except Exception:  # (zlib, zipfile: a hole in the file)
        return tr("a part of it cannot be read")
    return ""


def words(exc, folder=""):
    """Why a file could not be written, for a person."""
    code = getattr(exc, "errno", None)
    if code in (errno.ENOSPC, getattr(errno, "EDQUOT", -1), errno.EFBIG):
        return tr("the disk is full")
    if code == errno.EROFS:
        return tr("that place can only be read, not written to")
    if code in (errno.EACCES, errno.EPERM):
        return tr("Fission 180 may not write there, or another program holds the file")
    if code in (errno.ENOENT, errno.ENOTDIR):
        if folder:
            return tr("the folder is not there ({folder})", folder=folder)
        return tr("the folder is not there")
    if code in (errno.EIO, errno.ENOTCONN, getattr(errno, "ESTALE", -1), errno.ETIMEDOUT):
        return tr("the drive stopped answering (is the NAS or network still there?)")
    if code == errno.ENAMETOOLONG:
        return tr("the name is too long")
    return str(getattr(exc, "strerror", None) or exc)


# -- 1 and 2: the stage -------------------------------------------------------------------------
WRITING = "User parameter:BaseApp/Preferences/Document"  # no-tr
FREECADS_LEVEL = 7  # how hard FreeCAD packs a file when nobody chose
LEVEL = 1


def _chosen_level():
    """How hard to pack a design file: LEVEL, or what the person chose in FreeCAD's settings."""
    try:
        import FreeCAD as App

        level = App.ParamGet(WRITING).GetInt("CompressionLevel", FREECADS_LEVEL)
    except Exception:
        return LEVEL
    return LEVEL if level == FREECADS_LEVEL else min(9, max(0, level))


@contextlib.contextmanager
def fast_writing(packed=True):
    """FreeCAD writes the shapes of a design as they are in memory, not as text, and packs the file
    lightly: a large assembly took 14 s to write as text (the window stood still for that at
    every save and every recovery copy) and takes 2.6 s this way; the file is smaller
    and opens faster. The numbers are the ones in memory (text keeps about 15 digits of them); only
    where a shape is placed may the last digit change when FreeCAD reads it. A person's own choice of how hard to pack stays. packed=False: not
    packed at all (0.9 s of the 2.6), for a file that pack() packs afterwards."""
    group = None
    try:
        import FreeCAD as App

        group = App.ParamGet(WRITING)
        was = group.GetInt("CompressionLevel", FREECADS_LEVEL), group.GetBool("SaveBinaryBrep", False)
        chosen = "CompressionLevel" in group.GetInts(), "SaveBinaryBrep" in group.GetBools()
        if not packed:
            group.SetInt("CompressionLevel", 0)
        elif was[0] == FREECADS_LEVEL:
            group.SetInt("CompressionLevel", LEVEL)
        group.SetBool("SaveBinaryBrep", True)
    except Exception:
        group = None  # (written the slow way)
    try:
        yield
    finally:
        if group is not None:
            # (what nobody had chosen is taken away again: FreeCAD's own autosave writes shapes as they are in memory
            # when nothing is said, and as text, much slower, from the first "no" that was left here)
            group.SetInt("CompressionLevel", was[0]) if chosen[0] else group.RemInt("CompressionLevel")
            group.SetBool("SaveBinaryBrep", was[1]) if chosen[1] else group.RemBool("SaveBinaryBrep")


class _Changes:
    """The designs something was changed in while it listens."""

    def __init__(self):
        self.names = set()

    def slotChangedObject(self, obj, _prop):
        self.names.add(obj.Document.Name)

    def slotCreatedObject(self, obj):
        self.names.add(obj.Document.Name)

    slotDeletedObject = slotCreatedObject


def _unmarked_but(doc):
    """The windows' sides of the other open designs that are not marked as changed."""
    try:
        import FreeCAD as App
        import FreeCADGui as Gui

        others = [Gui.getDocument(name) for name in App.listDocuments() if name != doc.Name] if App.GuiUp else []
        return [other for other in others if other is not None and not other.Modified]
    except Exception:  # (no window, no marks)
        return []


@contextlib.contextmanager
def holders_as_they_are(doc):
    """While a copy of `doc` is written: FreeCAD marks the open designs it is inserted in as changed then, as if its own
    file had been saved. Those that were not marked are not afterwards, unless something really changed in them meanwhile
    (an AI's work: the person's waits, the window does not answer)."""
    unmarked = _unmarked_but(doc)
    if not unmarked:
        yield
        return
    import FreeCAD as App

    changes = _Changes()
    App.addDocumentObserver(changes)
    try:
        yield
    finally:
        App.removeDocumentObserver(changes)
        for other in unmarked:
            if other.Modified and other.Document.Name not in changes.names:
                other.Modified = False


def save_copy(doc, target):
    """doc.saveCopy(target), the fast way."""
    turns.finish()
    with holders_as_they_are(doc):
        _save_copy(doc, target)


def _save_copy(doc, target):
    key = _key(target)
    _COPIES.add(key)
    try:
        _write_and_finish(doc, target)
    finally:
        _COPIES.discard(key)


def _write_and_finish(doc, target):
    try:
        with fast_writing(packed=False):
            doc.saveCopy(target)
        if whole(target):
            finish_copy(target)
            return
    except Exception:
        pass  # (no room for the bigger file, say: the next one tells what is wrong)
    with fast_writing():
        doc.saveCopy(target)
    finish_copy(target)


def write_copy(doc, target, design="", packed=True, picture=False):
    """FreeCAD's copy of `doc` in the file `target`, checked to be whole. `design`: the file it
    stands for (final_path, is_stage). Raises SaveError; a broken copy is removed. packed=False:
    whole too, but not packed and maybe not on the disk itself yet: finish_copy() does both, on
    any thread (packed all the same when there is no room for the bigger file). picture=True: a copy
    for a person, with the design's picture where FreeCAD makes none (save_picture)."""
    look = save_picture.take(doc, doc.FileName) if picture else None
    with holders_as_they_are(doc):
        return _write_copy(doc, target, design, packed, look)


def _write_copy(doc, target, design, packed, look=None):
    if getattr(doc, "Partial", False):
        raise SaveError(
            tr("only a part of this design was read (for another design that uses it): open it "
            "from its file first")
        )
    if _written(doc, target, design, packed=False) is not None:
        problem = _written(doc, target, design, packed=True)
        if problem is not None:
            raise SaveError(problem)
    if packed:
        finish_copy(target, picture=look.png() if look is not None else None)
    return target


def _written(doc, target, design, packed):
    """FreeCAD writes the copy: what went wrong (the broken copy is gone then), or None."""
    key = _key(target)
    _STAGED[key] = design or target
    problem = None
    try:
        with fast_writing(packed):
            doc.saveCopy(target)  # (None in FreeCAD 1.1.4; may raise, may also say nothing)
    except Exception as exc:
        problem = words(exc) if getattr(exc, "errno", None) else str(exc)
    finally:
        _STAGED.pop(key, None)
    if problem is None and not whole(target):
        problem = tr("it could not be written whole: the disk is full, or the drive went away")
    if problem is not None:
        _remove(target)
    return problem


# -- packing, away from the window ---------------------------------------------------------------
MOST_BYTES = 0xF0000000  # what a plain zip file can hold (4 GB) and how many parts: a design
MOST_PARTS = 65000  # beyond them stays as FreeCAD wrote it
GROUP = 1024 * 1024  # so many bytes of parts are packed in one go (TINY)
# What FreeCAD's binary writer writes for "no shape". Asked to save an empty shape it writes nothing at
# all, and its reader then says "Reading failed from embedded file" at every opening (1.1.4: only its
# reader of shapes as text takes an empty part for an empty shape).
NO_SHAPE = (
    b"\nOpen CASCADE Topology V3 (c)\nLocations 0\nCurve2ds 0\nCurves 0\nPolygon3D 0\n"
    b"PolygonOnTriangulations 0\nSurfaces 0\nTriangulations 0\n\nTShapes 0\n" + b"\xff" * 12
)
TINY = 1000  # smaller parts stay unpacked: a big design has thousands of them, and a thread waits for
# the window at each call of zlib


def pack(source, target, level=None, report=None, stopped=None, threads=1, extra=None):
    """The design file `source`, which FreeCAD wrote unpacked, packed into `target`: the same parts in
    the same order (FreeCAD reads them in it), each checked against its check number on the way,
    NO_SHAPE for a shape that is none, and the sign on drawings that were not drawn yet (drawing_sign).
    `extra`: {name in the file: bytes}, parts put after them (the design's picture). It
    touches no design and lets the window go on, so any thread may do it. Raises Stopped, OSError or
    ValueError; what is in `target` is no design then."""
    from concurrent.futures import ThreadPoolExecutor

    level = _chosen_level() if level is None else level
    with zipfile.ZipFile(source) as archive, open(target, "wb") as out:
        extra = dict(extra or {})
        infos = [info for info in archive.infolist() if info.filename not in extra]
        total = sum(info.file_size for info in infos)
        if total > MOST_BYTES or len(infos) > MOST_PARTS:
            raise ValueError("too big for a packed file")  # no-tr
        done, listed, waiting = 0, [], []
        ending = archive.comment.decode("utf-8", "replace")
        signs = drawing_sign.views_of(ending)
        if signs:
            ending = ending.partition(drawing_sign.NOTE)[0]
        groups = _groups(infos)
        with ThreadPoolExecutor(max(1, threads), "Fission180Pack") as pool:
            while True:
                while len(waiting) <= threads:
                    group = next(groups, None)
                    if group is None:
                        if not extra:
                            break
                        group = [zipfile.ZipInfo(name, time.localtime()[:6]) for name in extra]
                        parts, extra = list(extra.values()), {}
                    else:
                        parts = [
                            archive.read(info) if info.file_size or not _is_shape(info) else NO_SHAPE
                            for info in group
                        ]
                    if signs and group[0].filename == "Document.xml":  # (FreeCAD writes it first)
                        parts[0] = _with_signs(parts[0], signs)
                    waiting.append((group, pool.submit(_squeezed, parts, level)))
                if not waiting:
                    break
                if stopped is not None and stopped():
                    raise Stopped(tr("it was stopped"))
                group, packing = waiting.pop(0)
                at, together = out.tell(), []
                for info, (method, check, size, data) in zip(group, packing.result()):
                    # (the bytes of the name as FreeCAD wrote them: it looks for the same ones)
                    known = info.flag_bits & 0x800
                    name = info.orig_filename.encode("utf-8" if known else "cp437")
                    year, month, day, hour, minute, second = info.date_time
                    facts = struct.pack(
                        "<HHHHHLLLHH", 20, known, method, hour << 11 | minute << 5 | second // 2,
                        (year - 1980) << 9 | month << 5 | day, check, len(data), size, len(name), 0,
                    )  # fmt: skip
                    listed.append((facts, info.external_attr, at, name))
                    together += (b"PK\x03\x04", facts, name, data)
                    at += 4 + len(facts) + len(name) + len(data)
                    done += info.file_size
                out.write(b"".join(together))
                if report is not None:
                    report(done, total)
        start = out.tell()
        for facts, attributes, at, name in listed:
            out.write(b"PK\x01\x02" + struct.pack("<H", 20) + facts)
            out.write(struct.pack("<HHHLL", 0, 0, 0, attributes, at) + name)
        size, note = out.tell() - start, ending.encode("utf-8")
        out.write(b"PK\x05\x06" + struct.pack("<HHHHLLH", 0, 0, len(listed), len(listed), size, start, len(note)))
        out.write(note)


def _with_signs(document, views):
    try:
        return drawing_sign.put(document, views)
    except ValueError as exc:
        from . import warn

        warn("a drawing in the file is not up to date and does not say so: %s" % exc)
        return document


def _is_shape(info):
    return info.filename.endswith(".bin")


def _groups(infos):
    """The parts in their order, about GROUP bytes at a time."""
    group, size = [], 0
    for info in infos:
        group.append(info)
        size += info.file_size
        if size >= GROUP:
            yield group
            group, size = [], 0
    if group:
        yield group


def _squeezed(parts, level):
    """For each part: (the zip's number of the way it is packed, its check number, its size, the
    bytes)."""
    found = []
    for data in parts:
        small = data
        if len(data) >= TINY:
            squeezer = zlib.compressobj(level, zlib.DEFLATED, -15)
            small = squeezer.compress(data) + squeezer.flush()
        method = 8 if len(small) < len(data) else 0
        found.append((method, zlib.crc32(data), len(data), small if method else data))
    return found


def finish_copy(path, report=None, stopped=None, threads=1, picture=None):
    """A copy that write_copy(packed=False) left is packed and on the disk itself afterwards, under
    the same name; at every moment that name is a whole design. Any thread. `picture`: the design's
    picture for Home, put in too (save_picture). When it cannot be packed
    (no room for a second file) it stays as it is. Raises Stopped."""
    level = _chosen_level()
    packed = path + ".packed"
    try:
        if picture or drawing_sign.views_of(note(path)) or level > 0 and not _is_packed(path):
            pack(path, packed, level, report, stopped, threads, {save_picture.ENTRY: picture} if picture else None)
            settle(packed)
            if whole(packed):
                _replace(packed, path, stopped, tries=4)  # (refused: it stays unpacked, no harm)
                return
    except Stopped:
        raise
    except Exception as exc:
        from . import log

        log("a design file stays unpacked: %s" % words(exc))
    finally:
        _remove(packed)
    settle(path)


def _is_packed(path):
    """FreeCAD packed it itself (write_copy had no room for the bigger file)."""
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        # (its lowest level still adds a few bytes to each part: nothing got smaller)
        return sum(i.compress_size for i in infos) < 0.95 * sum(i.file_size for i in infos)


def settle(path):
    """What was written is on the disk itself, not only on its way there: after a power cut a
    file that was given its name before that can be there with nothing in it."""
    try:
        with open(path, "r+b") as handle:
            os.fsync(handle.fileno())
    except OSError:
        pass  # (a drive that does not know it)


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


# -- 3: the stage becomes the design -------------------------------------------------------------
def copy_in_pieces(source, target, report=None, stopped=None):
    """Copy a file, telling report(done, total) after each piece; the SHA-1 of what was copied.
    What was written is on the disk when it returns."""
    total = os.path.getsize(source)
    done = 0
    digest = hashlib.sha1()
    with open(source, "rb") as src, open(target, "wb") as dst:
        while True:
            if stopped is not None and stopped():
                raise Stopped(tr("it was stopped"))
            piece = src.read(CHUNK)
            if not piece:
                break
            dst.write(piece)
            digest.update(piece)
            done += len(piece)
            if report is not None:
                report(done, total)
        dst.flush()
        try:
            os.fsync(dst.fileno())
        except OSError as exc:
            if exc.errno not in (errno.EINVAL, getattr(errno, "ENOTSUP", errno.EINVAL)):
                raise
    if os.path.getsize(target) != total:
        raise OSError(errno.EIO, "only a part of the file arrived")  # no-tr
    return digest.hexdigest()


def _replace(source, target, stopped=None, pause=time.sleep, tries=REPLACE_TRIES):
    """os.replace, tried for some seconds while another program holds the file (Windows)."""
    for attempt in range(tries):
        if stopped is not None and stopped():
            raise Stopped(tr("it was stopped"))
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == tries - 1:
                raise
            pause(REPLACE_PAUSE_S)


def _backup_name(design):
    stem = design[: -len(SUFFIX)] if design.lower().endswith(SUFFIX.lower()) else design
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(os.path.getmtime(design)))
    name = "%s.%s.FCBak" % (stem, stamp)
    start, taken = os.path.basename(name)[: -len(".FCBak")], []
    try:
        others = os.listdir(os.path.dirname(name) or ".")
    except OSError:  # (a folder that may be written but not listed)
        others = [os.path.basename(name)] if os.path.exists(name) else []
    for other in others:
        if other.startswith(start) and other.lower().endswith(".fcbak"):
            number = other[len(start) + 1 : -len(".FCBak")]
            taken.append(int(number) if number.isdigit() else 0)
    # (past the highest number, never a free one below it: the numbers tell the order)
    return "%s.%s-%d.FCBak" % (stem, stamp, max(taken) + 1) if taken else name


def _prune_backups(design, keep, newest=""):
    """FreeCAD's backup files of the design, the newest `keep` of them left. `newest`: the one
    just made, whatever the times say: two quick saves can carry the same time (a USB stick
    counts in steps of 2 s, Windows' clock in 15 ms), and the older one was kept."""
    folder, name = os.path.split(design)
    stem = name[: -len(SUFFIX)] if name.lower().endswith(SUFFIX.lower()) else name
    found = []
    try:
        for other in os.listdir(folder or "."):
            middle = other[len(stem) + 1 : -len(".FCBak")]
            if (
                other.startswith(stem + ".")
                and other.lower().endswith(".fcbak")
                and middle
                and "." not in middle
            ):
                full = os.path.join(folder, other)
                # (made in the same second: _backup_name counts them, -1, -2, ...)
                last = middle.rsplit("-", 1)[-1]
                number = int(last) if middle.count("-") == 2 and last.isdigit() else 0
                just_made = other == os.path.basename(newest)
                found.append((just_made, os.path.getmtime(full), number, full))
    except OSError:
        return
    for *_when, full in sorted(found, reverse=True)[max(0, keep) :]:
        _remove(full)


def _swap(new, design, backups, stopped):
    """`new` (in the design's folder) takes the design's place; the old file becomes a backup
    (FreeCAD's .FCBak) without a moment in which neither is there, where the drive can."""
    if backups <= 0 or not os.path.exists(design):
        _replace(new, design, stopped)
        return
    backup = _backup_name(design)
    try:
        os.link(design, backup)
        linked = True
    except (OSError, NotImplementedError, AttributeError):
        linked = False
    if linked:
        try:
            _replace(new, design, stopped)
        except BaseException:
            _remove(backup)
            raise
    else:
        _replace(design, backup, stopped)
        try:
            _replace(new, design)
        except BaseException:
            _replace(backup, design)  # the design saved before comes back
            raise
    _prune_backups(design, backups, backup)


def publish(stage, design, beside, direct=False, backups=0, report=None, stopped=None):
    """The checked `stage` becomes the file `design`. beside: the stage is in the design's own
    folder (moved, not copied). direct: files cannot be renamed in that folder, the design is
    written in place. Returns the SHA-1 of the design when it was read on the way, or None.
    Raises OSError or Stopped with the design as it was (only a design written in place can be
    left cut off: the stage is whole, and stays)."""
    if os.path.islink(design):
        design = os.path.realpath(design)
    if os.path.exists(design) and not os.access(design, os.W_OK):
        raise SaveError(tr("the file is marked as read-only"))
    if direct:
        return copy_in_pieces(stage, design, report, stopped)
    if beside:
        try:
            _swap(stage, design, backups, stopped)
            return None
        except PermissionError:
            return copy_in_pieces(stage, design, report)  # (renames refused: written in place)
    # The name FreeCAD gives such a file: Home finishes the move if this computer goes down
    # right before it (versions.finish_save).
    part = "%s.%s" % (design, uuid.uuid4())
    try:
        digest = copy_in_pieces(stage, part, report, stopped)
        if not whole(part):
            raise OSError(errno.EIO, "only a part of the file arrived")  # no-tr
        try:
            _swap(part, design, backups, stopped)
        except PermissionError:
            copy_in_pieces(stage, design, report)
        return digest
    finally:
        _remove(part)


def _sweep(folder, days=7, now=None):
    """Stages a computer that went down left behind, once they are a week old."""
    now = time.time() if now is None else now
    try:
        for name in os.listdir(folder):
            full = os.path.join(folder, name)
            if name.startswith(STAGE_PREFIX) and now - os.path.getmtime(full) > days * 86400.0:
                shutil.rmtree(full, ignore_errors=True)
    except OSError:
        pass


# -- saves a crash broke off ----------------------------------------------------------------------
def _note(scratch, doc, design, stage, base):
    """A line on this computer about the save now running: which design, where its stage is. It
    goes when the save ends, whichever way; one that is still there tells of a crash."""
    path = os.path.join(scratch, "save-%s.json" % uuid.uuid4())
    text = {
        "design": design,
        "label": doc.Label,
        "stage": stage,
        "pid": os.getpid(),
        "base": base,
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(text, handle)
    return path


def broken_off(scratch, alive):
    """The saves that programs now gone (`alive(pid)`) did not finish: their notes, with "note"
    (the note's own path) and "whole" (the stage is the whole design: the newest work)."""
    found = []
    try:
        names = os.listdir(scratch)
    except OSError:
        return found
    for name in sorted(names):
        if not (name.startswith("save-") and name.endswith(".json")):
            continue
        path = os.path.join(scratch, name)
        try:
            with open(path, "r", encoding="utf-8") as handle:
                entry = json.load(handle)
            if alive(int(entry["pid"])) and not crashlog_core.started_after(
                entry["pid"], os.path.getmtime(path)
            ):
                continue
            entry = {key: entry.get(key) for key in ("design", "label", "stage", "pid", "base")}
            entry["whole"] = bool(entry["stage"]) and whole(entry["stage"])
        except (OSError, ValueError, KeyError, TypeError):
            entry = {"stage": None, "whole": False}  # (the crash came while the note was written)
        entry["note"] = path
        found.append(entry)
    return found


def forget_broken_off(entry):
    """The stage of a save that was broken off, and its note, go."""
    stage = entry.get("stage")
    if stage and os.path.basename(os.path.dirname(stage)).startswith(STAGE_PREFIX):
        shutil.rmtree(os.path.dirname(stage), ignore_errors=True)
    _remove(entry["note"])


# -- all of it -----------------------------------------------------------------------------------
class Saved:
    """A finished save. `source`: a file on this computer with the same bytes (the design's
    version is copied from it, not from the network drive), or None; `sha1` of it, or None.
    done() removes it."""

    def __init__(self, path, source=None, sha1=None, folder=None):
        self.path, self.source, self.sha1, self._folder = path, source, sha1, folder

    def done(self):
        if self._folder:
            shutil.rmtree(self._folder, ignore_errors=True)
        self._folder = self.source = None


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _name_it(doc, path, label):
    old = doc.FileName
    doc.FileName = path
    doc.Label = label
    doc.Uid = doc.Uid  # (as saveAs does: its folder of included files gets a name of its own)
    here, there = os.path.dirname(old), os.path.dirname(path)
    if not old or not path or _key(here) == _key(there):
        return
    follow_from(doc, here)


def follow_from(doc, here):
    """The links of `doc` that led to other designs from the folder `here` lead to them from its
    own file's folder now."""
    path = doc.FileName
    there = os.path.dirname(path)
    # FreeCAD works a relative path out from the design's file only when that file is there (it
    # is not yet): a file of ours stands in for it.
    handle, stand_in = tempfile.mkstemp(prefix=STAGE_PREFIX, suffix=SUFFIX, dir=there)
    os.close(handle)
    try:
        doc.FileName = stand_in
        links_follow(doc, here, there)
    finally:
        doc.FileName = path
        _remove(stand_in)


def links_follow(doc, old, new):
    """The design goes from folder `old` to `new` (Save As): its links to other designs are
    kept relative to its own folder, and FreeCAD goes on writing the old ones ("../Wheel.FCStd"
    from the folder it is no longer in: every inserted design was "not found" when the design
    was opened again). A link taken off and put back is worked out from the new folder."""
    for obj in getattr(doc, "Objects", ()):
        try:
            touched = "Touched" in obj.State
            changed = False
            for prop in obj.PropertiesList:
                kind = obj.getTypeIdOfProperty(prop)
                if prop == "Fission180LinkedFile":  # (design_insert.LINKED_FILE)
                    value = getattr(obj, prop)
                    if value:
                        target = os.path.normpath(os.path.join(old, value))
                        setattr(obj, prop, os.path.relpath(target, new).replace(os.sep, "/"))
                elif kind.startswith("App::PropertyXLink"):
                    value = getattr(obj, prop)
                    if not value or not _outside(doc, value):
                        continue
                    setattr(obj, prop, [] if kind.endswith("List") else None)
                    setattr(obj, prop, value)
                    changed = True
            if changed and not touched:
                obj.purgeTouched()
        except Exception as exc:  # (another drive on Windows: no relative path there)
            from . import warn

            warn("the links of %s after Save As: %s" % (getattr(obj, "Label", "?"), exc))


def _outside(doc, value):
    """A link's value (an object, (object, names) or a list of those) is in another design."""
    if isinstance(value, list):
        return any(_outside(doc, item) for item in value)
    if isinstance(value, tuple):
        return bool(value) and _outside(doc, value[0])
    other = getattr(value, "Document", None)
    return other is not None and other.Name != doc.Name


def _backups():
    try:
        import FreeCAD as App

        group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        if not group.GetBool("CreateBackupFiles", True):
            return 0
        return max(0, group.GetInt("CountBackupFiles", 1))
    except Exception:
        return 0


def _straight(work):
    return work(None, None)


def save(
    doc,
    path=None,
    remote=False,
    direct=False,
    scratch=None,
    runner=_straight,
    backups=None,
    base=None,
):
    """Save `doc` where it is, or as `path` (the design is that file afterwards, as with
    saveAs). remote: `path` is on a network drive; direct: files cannot be renamed there;
    scratch: a folder on this computer for the stage of those two and for the notes of
    running saves (broken_off; base: the file the work began from, kept in the note); runner(work): calls
    work(report, stopped), on a worker thread if it likes. Returns a Saved (call its done()).
    Raises SaveError with the design on disk, its name and its file name as they were."""
    if saving():
        raise SaveError(tr("another save is still running"))
    turns.finish()
    design = str(path or doc.FileName or "")
    if not design:
        raise SaveError(tr("the design has no file yet"))
    if not design.lower().endswith(SUFFIX.lower()):
        design += SUFFIX
    folder = os.path.dirname(os.path.abspath(design))
    before = (doc.FileName, doc.Label, doc.LastModifiedDate)
    renamed = design != before[0]
    STATE["saving"] = doc.Name
    STATE["begun"] += 1
    stage_folder = stage = note = None
    beside = not remote and not direct
    try:
        os.makedirs(folder, exist_ok=True)
        if beside:
            try:
                stage_folder = tempfile.mkdtemp(prefix=STAGE_PREFIX, dir=folder)
            except OSError as exc:
                raise SaveError(words(exc, folder)) from exc
        else:
            if scratch:
                os.makedirs(scratch, exist_ok=True)
                _sweep(scratch)
            stage_folder = tempfile.mkdtemp(prefix=STAGE_PREFIX, dir=scratch)
        if renamed:
            _name_it(doc, design, os.path.basename(design)[: -len(SUFFIX)])
        tip = getattr(doc, "Tip", None)
        if tip is not None:
            doc.TipName = tip.Name
        doc.LastModifiedDate = _now()
        stage = os.path.join(stage_folder, "design" + SUFFIX)
        if scratch:
            try:
                os.makedirs(scratch, exist_ok=True)
                note = _note(scratch, doc, design, stage, base)
            except OSError:
                pass  # (this computer's own disk is full: the save itself may still go)
        look = save_picture.take(doc, before[0])  # (None: FreeCAD puts its picture in itself)
        stage = _write_copy(doc, stage, design, packed=False)  # (a real save: the designs that hold it are told)
        keep = _backups() if backups is None else backups

        def finish(report, stopped):
            picture = look.png() if look is not None else None
            finish_copy(stage, report, stopped, threads=min(4, os.cpu_count() or 1), picture=picture)
            return publish(stage, design, beside, direct, keep, report, stopped)

        digest = runner(finish)
        if not whole(design):
            raise OSError(errno.EIO, "only a part of the file arrived")  # no-tr
        if beside:
            shutil.rmtree(stage_folder, ignore_errors=True)
            return Saved(design)
        return Saved(design, stage, digest, stage_folder)
    except Exception as exc:
        try:
            if renamed:
                _name_it(doc, before[0], before[1])
            doc.LastModifiedDate = before[2]
        except Exception:
            pass  # (the design was closed meanwhile)
        left = stage if stage and whole(stage) else None
        if left is None and stage_folder:
            shutil.rmtree(stage_folder, ignore_errors=True)
        if isinstance(exc, SaveError):
            exc.stage = left
            raise
        text = words(exc, folder) if isinstance(exc, OSError) else str(exc)
        raise SaveError(text, left) from exc
    finally:
        STATE["saving"] = None
        if note:
            _remove(note)


def drop_stage(stage):
    """Remove the stage a SaveError left."""
    if stage:
        shutil.rmtree(os.path.dirname(stage), ignore_errors=True)
