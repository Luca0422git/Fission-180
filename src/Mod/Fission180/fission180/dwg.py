# SPDX-License-Identifier: LGPL-2.1-or-later
"""DWG through a free program on this computer (gap G-32): AutoCAD's format is closed, so a DWG is
turned into a DXF before it is inserted, and a DXF into a DWG after it is exported. Three
programs do that, the ones FreeCAD knows too: the ODA File Converter, LibreDWG (dwg2dxf and
dxf2dwg) and QCAD (dwg2dwg). No Qt here (dwg_ui.py asks for the program); no FreeCAD is needed but
for its setting that names the program, so this is unit tested (test_dwg.py).

Nothing is ever renamed: no program, or one that writes nothing, is an error with the reason."""

import glob
import os
import shutil
import subprocess
import tempfile

from . import log, os_files
from .i18n import tr

ODA_PAGE = "https://www.opendesign.com/guestfiles/oda_file_converter"
LIBRE_PAGE = "https://github.com/LibreDWG/libredwg/releases"
WAIT = 180  # seconds a converter may take
PREFS = "User parameter:BaseApp/Preferences/Mod/Draft"  # no-tr
SETTING = "TeighaFileConverter"  # (FreeCAD's own, its Preferences > Import-Export > DWG)

NEEDED = (
    tr("DWG is AutoCAD's own format and is not published, so Fission 180 cannot read or write it by "
    "itself. A free program can do it for Fission 180: you install it once.")
)


class DwgError(ValueError):
    """The DWG cannot be read or written; the text says why."""


def _set_program():
    try:
        import FreeCAD as App

        return App.ParamGet(PREFS).GetString(SETTING, "") or ""
    except Exception:
        return ""


def set_program(path):
    """The converter the person chose (FreeCAD uses the same setting)."""
    import FreeCAD as App

    App.ParamGet(PREFS).SetString(SETTING, path.replace("\\", "/"))


def kind_of(path):
    """"oda", "libredwg" or "qcad" by the program's name; None for another program."""
    name = os.path.splitext(os.path.basename((path or "").replace("\\", "/")))[0].lower()
    if name.startswith("odafileconverter"):
        return "oda"
    if name in ("dwg2dxf", "dxf2dwg"):
        return "libredwg"
    if name == "dwg2dwg":
        return "qcad"
    return None


def _libredwg(path, wanted):
    """The other one of LibreDWG's two programs, beside `path`."""
    folder, name = os.path.split(path)
    found = os.path.join(folder, wanted + os.path.splitext(name)[1])
    return found if os.path.isfile(found) else None


def converter(to="dwg", setting=None, places=None):
    """(kind, program) that writes `to` ("dwg" or "dxf"), or None: the one that was chosen, else
    one installed in its usual place."""
    wanted = "dxf2dwg" if to == "dwg" else "dwg2dxf"
    chosen = _set_program() if setting is None else setting
    kind = kind_of(chosen)
    if kind and os.path.isfile(chosen):
        chosen = _libredwg(chosen, wanted) if kind == "libredwg" else chosen
        if chosen:
            return kind, chosen
    for pattern in _usual_places() if places is None else places:
        for path in sorted(glob.glob(pattern), reverse=True):  # (the newest version first)
            if kind_of(path) and os.path.isfile(path):
                return kind_of(path), path
    found = shutil.which(wanted)
    return ("libredwg", found) if found else None


def _usual_places():
    if os_files.WINDOWS:
        roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
        return [
            os.path.join(glob.escape(root), *rest)
            for root in roots
            if root
            for rest in (("ODA", "*", "ODAFileConverter.exe"), ("QCAD", "dwg2dwg.bat"))
        ]
    return [
        "/usr/bin/ODAFileConverter",
        "/usr/local/bin/ODAFileConverter",
        os.path.expanduser("~/Applications/ODAFileConverter*.AppImage"),
        "/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter",
    ]


def command(kind, program, source, target):
    """The command line that turns `source` into `target` (one is a .dwg, the other a .dxf)."""
    if kind == "libredwg":
        return [program, "-y", "-o", target, source]
    if kind == "qcad":
        return [program, "-f", "-o", target, source]
    to = "DWG" if target.lower().endswith(".dwg") else "DXF"
    # (folder in, folder out, version, type, recurse, audit, which files)
    folders = [os.path.dirname(source), os.path.dirname(target)]
    return [program] + folders + ["ACAD2000", to, "0", "1", os.path.basename(source)]


def _convert(source, to, found=None):
    """The converted file in a new folder of its own (the caller deletes the folder)."""
    found = found or converter(to)
    if found is None:
        raise DwgError(NEEDED)
    kind, program = found
    folder = tempfile.mkdtemp(prefix="fission180-dwg-")
    try:
        # plain names in folders of their own: the converters stumble over accents and spaces,
        # and ODA's takes a whole folder
        inside, outside = os.path.join(folder, "in"), os.path.join(folder, "out")
        os.mkdir(inside)
        os.mkdir(outside)
        copy = os.path.join(inside, "drawing." + ("dxf" if to == "dwg" else "dwg"))
        target = os.path.join(outside, "drawing." + to)
        shutil.copyfile(source, copy)
        name = os.path.basename(program)
        try:
            done = subprocess.run(
                command(kind, program, copy, target),
                cwd=os.path.dirname(program) or None,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                timeout=WAIT,
                **os_files.no_window(),
            )
        except subprocess.TimeoutExpired:
            raise DwgError(tr("{program} did not finish within {minutes} minutes.", program=name, minutes=WAIT // 60))
        except OSError as exc:
            raise DwgError(tr("{program} could not be started ({error}).", program=name, error=exc.strerror or str(exc)))
        if not os.path.isfile(target) or os.path.getsize(target) == 0:
            said = done.stdout.decode("utf-8", "replace").strip().splitlines()[-1:]
            log("DWG: %s wrote nothing (%s): %s" % (program, done.returncode, said))
            raise DwgError(
                tr("{program} did not write a {format} from {file}: the file is damaged, or of a version it does not "
                "know.", program=name, format=to.upper(), file=os.path.basename(source))
            )
        return folder, target
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


_READ = {}  # (path, size, date) -> the DXF made of it


def as_dxf(path):
    """The DXF of a DWG file (made once while the file does not change); another file as it is."""
    if os.path.splitext(path or "")[1].lower() != ".dwg" or not os.path.isfile(path):
        return path
    st = os.stat(path)
    key = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
    if key in _READ and os.path.isfile(_READ[key]):
        return _READ[key]
    folder, made = _convert(path, "dxf")
    for old in _READ.values():
        shutil.rmtree(os.path.dirname(os.path.dirname(old)), ignore_errors=True)
    _READ.clear()
    _READ[key] = made
    log("DWG: %s read through %s" % (path, os.path.basename(converter("dxf")[1])))
    return made


def write(dxf, path):
    """The DWG `path` made from a DXF: whole or not at all."""
    folder, made = _convert(dxf, "dwg")
    try:
        from . import export

        with export.whole(path, DwgError) as part:
            shutil.copyfile(made, part)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return path
