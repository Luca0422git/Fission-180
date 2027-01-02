# SPDX-License-Identifier: LGPL-2.1-or-later
"""Files and programs where Windows behaves differently from Linux. No Qt, no FreeCAD (unit
tested on any system: Fission180Tests/unit/test_windows_files.py).

  * replace_file(): Windows refuses to rename over, or rename, a file another program holds.
    An antivirus, OneDrive or Google Drive holds a new file for a moment; some folders refuse
    every rename (Luca's Documents, 2026-10-19) while new files can be written there.
  * remove_file(), read_json(): nor to delete, or open, a file another program of ours is just
    reading, replacing or deleting.
  * drop_folder(): nor to delete a folder a program just ended in.
  * reserved(): names Windows keeps for devices (CON, AUX, NUL, COM1...), also as "aux.stl".
  * no_window(): a console program (FreeCADCmd.exe, ccx.exe) started from the window opens a
    black console window unless it is told not to.
  * program_environment(): another program does not get the interface size Fission 180 set.
"""

import errno
import json
import os
import re
import shutil
import time
from .i18n import tr

WINDOWS = os.name == "nt"  # (tests set it)
WAITS = (0.05, 0.1, 0.2, 0.4)  # seconds between the tries for a file held for a moment
CREATE_NO_WINDOW = 0x08000000
_OTHER_DRIVE = 17  # Windows: ERROR_NOT_SAME_DEVICE

_refusing = set()  # folders that refused every try: no waiting there again


def forget():
    """Tests: no folder is known to refuse renames."""
    _refusing.clear()


def _folder_key(path):
    return os.path.normcase(os.path.dirname(os.path.abspath(path)))


def _rename(src, dst):
    """os.replace, tried again for a moment on Windows while the file is held."""
    key = _folder_key(dst)
    waits = WAITS if WINDOWS and key not in _refusing else ()
    for wait in waits:
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            time.sleep(wait)
    os.replace(src, dst)


def replace_file(src, dst):
    """The file `src` takes the name `dst` (os.replace). On Windows a file held for a moment is
    tried again, and where renaming stays refused the content is written under the name
    instead (`src` is whole and stays until that is done). Raises the refusal when neither
    works: `dst` is open in another program."""
    try:
        _rename(src, dst)
        return
    except PermissionError:
        if not WINDOWS or os.path.isdir(src) or os.path.isdir(dst):
            raise
        try:
            shutil.copyfile(src, dst)
        except OSError:
            copied = False
        else:
            copied = True
        if not copied:
            raise
        _refusing.add(_folder_key(dst))
    try:
        os.remove(src)
    except OSError:
        pass


def remove_file(path):
    """Delete a file another program of ours may be reading right now (Windows refuses for that
    moment). True when it is gone; never raises."""
    for wait in (WAITS if WINDOWS else ()) + (None,):
        try:
            os.remove(path)
            return True
        except FileNotFoundError:
            return True
        except OSError:
            if wait is not None:
                time.sleep(wait)
    return False


def read_json(path):
    """What a small file two of our programs share says, or None when it is not there (or is no
    JSON). Windows refuses to open one that is being replaced or deleted: tried again."""
    for wait in (WAITS if WINDOWS else ()) + (None,):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            if wait is None:
                return None
            time.sleep(wait)


def drop_folder(path):
    """Delete a folder of our own with all in it, a program that just ended there included:
    Windows (its virus scanner too) holds such a folder for a moment, and it stayed on the disk
    with the parts it was sent. True when it is gone; never raises."""
    for wait in (WAITS if WINDOWS else ()) + (None,):
        shutil.rmtree(path, ignore_errors=True)
        if wait is None or not os.path.isdir(path):
            break
        time.sleep(wait)
    return not os.path.isdir(path)


def _other_drive(exc):
    return exc.errno == errno.EXDEV or getattr(exc, "winerror", None) == _OTHER_DRIVE


def move_path(src, dst):
    """Move a file or a folder to a name that is free, also to another drive (os.replace cannot)
    and, on Windows, a folder something looks into (an Explorer window, a sync app): its
    files are copied and the old ones removed."""
    try:
        if os.path.isdir(src):
            _rename(src, dst)
        else:
            replace_file(src, dst)
        return
    except OSError as exc:
        held_folder = WINDOWS and isinstance(exc, PermissionError) and os.path.isdir(src)
        if not (_other_drive(exc) or held_folder):
            raise
    if os.path.isdir(src):
        try:
            shutil.copytree(src, dst)
        except Exception:
            shutil.rmtree(dst, ignore_errors=True)  # (half a copy: the folder stays where it was)
            raise
        shutil.rmtree(src, ignore_errors=True)
    else:
        shutil.copy2(src, dst)
        os.remove(src)


def free_name(path):
    """"Video 2.mp4" for a "Video.mp4" that is there already (3, 4...)."""
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.exists("%s %d%s" % (stem, n, ext)):
        n += 1
    return "%s %d%s" % (stem, n, ext)


def rename_folder(src, dst):
    """Rename a folder in place. Raises OSError with words for a person when Windows does not
    allow it: a file in it is open, or an Explorer window looks into it."""
    try:
        _rename(src, dst)
    except PermissionError as exc:
        if not WINDOWS:
            raise
        raise OSError(
            tr("Windows does not allow it now: something in {folder} is open in a program or shown in a "
            "File Explorer window. Close it and try again.", folder=os.path.basename(src))
        ) from exc


def held_text(path):
    """What to tell a person when `path` is there and cannot be written over."""
    return (
        tr("{file} could not be replaced: it is open in another program. Close it there, or choose "
        "another name. The old file was not changed.", file=os.path.basename(path))
    )


def problem(exc):
    """The words for a person of a file that could not be written: held_text when it is there
    and refused (a CSV open in Excel, a PDF in a viewer), else the error's own."""
    path = getattr(exc, "filename2", None) or getattr(exc, "filename", None)  # (a rename: 2)
    if isinstance(exc, PermissionError) and isinstance(path, str) and os.path.isfile(path):
        return held_text(path)
    return str(exc)


# -- names ---------------------------------------------------------------------------------
_RESERVED = re.compile(r"^(con|prn|aux|nul|conin\$|conout\$|(com|lpt)[1-9¹²³])\s*$", re.IGNORECASE)


def reserved(name):
    """Windows takes `name` for a device, whatever comes after its first dot."""
    return bool(_RESERVED.match(str(name or "").split(".")[0]))


def usable(name):
    """`name`, with "_" after the part Windows takes for a device ("aux.v2" -> "aux_.v2")."""
    if not reserved(name):
        return name
    stem, dot, rest = name.partition(".")
    return stem.rstrip() + "_" + dot + rest


MAX_PATH = 259  # Windows: characters of a whole path most programs (FreeCAD too) can open
MAX_NAME = 255  # one name, in bytes (Linux) or characters (Windows)
_WHILE_SAVING = 37  # FreeCAD writes "<name>.FCStd.<36 characters>" first


def too_long(folder, name, suffix=""):
    """What to tell a person whose design name (with this folder) is longer than the system
    takes, or "" when it fits."""
    left = MAX_NAME - _WHILE_SAVING - len(suffix)
    if WINDOWS:
        left = min(left, MAX_PATH - _WHILE_SAVING - len(suffix) - len(os.path.abspath(folder)) - 1)
        length = len(name)
    else:
        length = len(name.encode("utf-8"))
    if length <= left:
        return ""
    if left < 8:
        return tr("This folder's path is too long for Windows. Choose a folder nearer the drive.")
    return tr("This name is too long: use at most {count} characters here.", count=left)


# -- other programs --------------------------------------------------------------------------
def no_window():
    """Arguments for subprocess: a console program opens no console window (Windows)."""
    return {"creationflags": CREATE_NO_WINDOW} if WINDOWS else {}


def program_environment(environ):
    """The environment for another program (a slicer): without the interface size Fission 180
    set for itself (interface_scale), which every Qt program would take over."""
    env = dict(environ)
    if env.pop("FISSION180_SET_QT_SCALE", None):
        env.pop("QT_SCALE_FACTOR", None)
    return env
