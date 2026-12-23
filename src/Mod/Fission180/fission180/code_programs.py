# SPDX-License-Identifier: LGPL-2.1-or-later
"""A person's own programs for the Code step: each a plain text file under its name in a folder of Fission 180's settings
(Fission180/programs), listed in "Start from" (code_ui.py) and for the AI tool. Nothing in that folder runs by itself: a
program that is picked is put into the box as any other text.

Import and export: the same text file anywhere (.f180code), and an OpenSCAD file (.scad), which is translated (code_scad.py).
No Qt; the folder is asked of FreeCAD only when nobody says which (unit tested).
"""

import os

from . import code_lang, os_files

SUFFIX = ".f180code"
NAME_MAX = 60
LARGEST = 2000000  # bytes of a file
FOLDER = [None]  # (tests set it)


class ProgramError(ValueError):
    """Why a program cannot be saved or read; the message says what to do."""


def folder():
    if FOLDER[0]:
        return FOLDER[0]
    import FreeCAD as App

    return os.path.join(App.getUserAppDataDir(), "Fission180", "programs")


def names():
    """The own programs, by name."""
    try:
        found = [one[:-len(SUFFIX)] for one in os.listdir(folder()) if one.endswith(SUFFIX) and not one.startswith(".")]
    except OSError:
        return []
    return sorted(found, key=str.lower)


def _path(name):
    return os.path.join(folder(), name + SUFFIX)


def checked(name):
    """The name as it is saved. Raises ProgramError."""
    name = " ".join((name or "").split())
    if not name:
        raise ProgramError("Give the program a name.")
    if len(name) > NAME_MAX:
        raise ProgramError("The name is too long (at most %d letters)." % NAME_MAX)
    if any(one in '\\/:*?"<>|' or ord(one) < 32 for one in name) or name[0] == "." or name[-1] == ".":
        raise ProgramError('A name cannot have \\ / : * ? " < > | in it, nor a dot at its start or end.')
    if os_files.reserved(name):
        raise ProgramError("%s is a name Windows keeps for itself. Take another one." % name)
    return next((one for one in names() if one.lower() == name.lower()), name)


def _text(text):
    if not text.strip():
        raise ProgramError("There is no program in the box.")
    if len(text) > code_lang.Limits().source:
        raise ProgramError("The program is too long.")
    return text if text.endswith("\n") else text + "\n"


def write(path, text):
    """The file whole, or as it was."""
    try:
        with open(path + ".part", "w", encoding="utf-8", newline="\n") as handle:
            handle.write(_text(text))
        os_files.replace_file(path + ".part", path)
    except (OSError, UnicodeError) as exc:  # (half of an emoji, pasted, is no text a file can hold)
        try:
            os.remove(path + ".part")
        except OSError:
            pass
        raise ProgramError("The file could not be written: %s" % (
            os_files.problem(exc) if isinstance(exc, OSError) else "there is a letter in the program that is none."))


def save(name, text):
    """Keeps the program under this name (one that is there is replaced). Returns the name."""
    name = checked(name)
    try:
        os.makedirs(folder(), exist_ok=True)
    except OSError as exc:
        raise ProgramError("The folder of your programs could not be made: %s" % os_files.problem(exc))
    write(_path(name), text)
    return name


def load(name):
    if name not in names():
        raise ProgramError("There is no program of yours called %s. There is: %s." % (
            (name or "")[:NAME_MAX], ", ".join(names()) or "none yet"))
    return read(_path(name))[0]


def remove(name):
    if name in names():
        try:
            os.remove(_path(name))
        except OSError as exc:
            raise ProgramError("It could not be deleted: %s" % os_files.problem(exc))


def read(path):
    """(the program, code_scad.Translation or None) of a text file or an OpenSCAD file."""
    scad = path.lower().endswith(".scad")
    try:
        if os.path.exists(path) and not os.path.isfile(path):  # (a device or a pipe never ends)
            raise ProgramError("This is no text file.")
        with open(path, "rb") as handle:
            raw = handle.read(LARGEST + 1)
        if len(raw) > LARGEST:
            raise ProgramError("This file is too large to be a program.")
    except OSError as exc:
        raise ProgramError("The file could not be read: %s" % os_files.problem(exc))
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        if b"\0" in raw:
            raise ProgramError("This is no text file.")
        text = raw.decode("cp1252", "replace")
    if "\0" in text:
        raise ProgramError("This is no text file.")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not scad:
        return _text(text), None
    return from_scad(text, os.path.basename(path))


def from_scad(text, name=""):
    from . import code_scad

    try:
        found = code_scad.translate(text, name)
    except code_scad.ScadError as exc:
        raise ProgramError("This OpenSCAD file cannot be used: %s" % exc)
    except Exception as exc:  # (a hole in our own reading: said, never past here)
        raise ProgramError("This OpenSCAD file cannot be used (%s)." % " ".join(str(exc).split())[:120])
    return _text(found.program), found


def told(translation):
    """What of an OpenSCAD file is not in the program, one row each."""
    return ["line %d: %s" % one for one in translation.missing] + translation.notes
