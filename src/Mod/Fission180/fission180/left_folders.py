# SPDX-License-Identifier: LGPL-2.1-or-later
"""The temporary folders that designs of a crashed program left behind are taken away.

FreeCAD gives every open design a folder in its cache, {program}_Doc_{id}_{hash}_{number}, and removes it when the design is
closed; the number is the same for all of one run of the program (App::Application::applicationPid: drawn by lot, not the
system's process number). A run that ends by a crash leaves them, and FreeCAD's own look for such folders at the start is
off with its recovery dialog (versions_ui.FREECAD_SETTINGS). `clear` does it, in a thread, a while after the start.

A folder goes only when all of this is true; whatever cannot be told for sure keeps it:
* its name is one this program gives, and the run with that number is over: a running program holds a lock on its
  {program}_{number}.lock, which can be taken once it ended, however it ended;
* that run began, and the last thing in the folder was written, more than DAYS days ago;
* no copy of the design by FreeCAD's autosave in it could be the only one: the design's own file or Fission 180's
  recovery copy of it is newer. A design that was never saved has no file to compare with: its copy stays.

Pure Python (Fission180Tests/unit/test_left_folders.py)."""

import os
import re
import shutil
import time

DAYS = 7
DAY = 86400  # seconds
SAVED = "fc_recovery_file"  # what FreeCAD's autosave writes: this .fcstd or a folder of this name with an s, and .xml


def clear(cache, program, own, copy_of, now=None):
    """(how many were removed, their bytes, how many old ones were kept for the copy in them). own: folders of this
    program's open designs; copy_of: the design's file -> Fission 180's recovery copy of it (a path, there or not)."""
    now = time.time() if now is None else now
    ours = {os.path.basename(folder.rstrip("/\\")).rpartition("_")[2] for folder in own}
    removed = size = kept = 0
    for number, folders in _by_program(cache, program).items():
        lock = os.path.join(cache, "%s_%s.lock" % (program, number))
        # (this program's own is never opened: closing it again would let go of its lock)
        hold = None if number in ours or not _older(lock, now) else _take(lock)
        if hold is None:
            continue
        left = 0
        try:
            for folder in folders:
                newest, bytes_ = _look(folder)
                if newest > now - DAYS * DAY:
                    left += 1
                elif _only_copy(folder, copy_of):
                    left, kept = left + 1, kept + 1
                else:
                    shutil.rmtree(folder, ignore_errors=True)
                    if os.path.exists(folder):
                        left += 1
                    else:
                        removed, size = removed + 1, size + bytes_
        finally:
            hold.close()
        if not left:
            try:
                os.remove(lock)
            except OSError:
                pass
    return removed, size, kept


def _by_program(cache, program):
    """{number of the run: [folders]}"""
    found = {}
    name = re.compile(r"%s_Doc_[0-9a-fA-F-]+_[0-9a-fA-F]+_(\d+)" % re.escape(program))
    with os.scandir(cache) as entries:
        for entry in entries:
            match = name.fullmatch(entry.name)
            if match and entry.is_dir(follow_symlinks=False):
                found.setdefault(match.group(1), []).append(entry.path)
    return found


def _older(path, now):
    try:
        return os.path.getmtime(path) <= now - DAYS * DAY
    except OSError:
        return False


def _take(lock):
    """The run's lock file, open and locked by us: it is over. None: it goes on, or there is no such file to tell by."""
    try:
        file = open(lock, "r+b")
    except OSError:
        return None
    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.lockf(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        file.close()
        return None
    return file


def _look(path):
    """(when a file, or anything in a folder, was written last, the bytes)"""
    there = os.lstat(path)
    newest, size = there.st_mtime, 0 if os.path.isdir(path) else there.st_size
    for where, folders, files in os.walk(path):
        for name in folders + files:
            there = os.lstat(os.path.join(where, name))
            newest = max(newest, there.st_mtime)
            size += there.st_size if name in files else 0
    return newest, size


def _only_copy(folder, copy_of):
    """Whether FreeCAD's autosave left a copy of the design in it that is newer than all others."""
    paths = (os.path.join(folder, SAVED + end) for end in (".fcstd", "s"))
    looks = [_look(path) for path in paths if os.path.lexists(path)]
    if not any(size for _when, size in looks):
        return False
    written = max(when for when, _size in looks)
    try:
        with open(os.path.join(folder, SAVED + ".xml"), encoding="utf-8") as file:
            design = re.search(r"<FileName>(.*?)</FileName>", file.read(), re.S).group(1)
    except (OSError, ValueError, AttributeError):
        return True
    return not design or not any(_newer(path, written) for path in (design, copy_of(design)))


def _newer(path, when):
    """A whole file, written after `when`."""
    from . import versions

    try:
        return os.path.getmtime(path) > when and versions.complete_save(path)
    except (OSError, TypeError, ValueError):
        return False
