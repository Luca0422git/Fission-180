# SPDX-License-Identifier: LGPL-2.1-or-later
"""Export, 3D Print and Export Everything without Qt (outline 7.12). Spec and sources:
docs/fission180/parity/insert-export.md.

Mesh files (STL, 3MF, OBJ) are made from the bodies' solids with Fusion's refinement idea:
Surface Deviation (how far the triangles may sit from the true surface, mm) and Normal
Deviation (the largest angle between neighbouring triangles, degrees). STEP keeps the solids
exact, with the bodies' names and colours.
"""

import contextlib
import errno
import os
import re
import shutil
import struct
import tempfile
import time
import zipfile

from . import change_log, log, os_files, turns, typed_number, warn
from .i18n import shown, tfmt, tjoin, tr, trn


class _LazyBodies:
    """bodies.py needs FreeCAD; the maths here is unit tested without it, so the module is
    looked up when a function first needs it."""

    def __getattr__(self, name):
        from . import bodies as module

        return getattr(module, name)


bodies = _LazyBodies()

# Fusion's refinement presets (Save As Mesh / 3D Print): Surface Deviation mm, Normal
# Deviation degrees. The numbers are what the dialog shows for a mm design (thousandths of
# an inch), see the parity doc; "Custom" takes the two fields as typed.
REFINEMENT = {
    "Low": (0.127, 30.0),
    "Medium": (0.0508, 15.0),
    "High": (0.0254, 10.0),
}
REFINEMENTS = [tr("Low"), tr("Medium"), tr("High"), tr("Custom", about="how fine a mesh is: own numbers")]
DEFAULT_REFINEMENT = "Medium"

# (label, file ending, kind)
FORMATS = [
    ("STEP", ".step", "step"),
    ("STL (Binary)", ".stl", "stl"),
    ("STL (ASCII)", ".stl", "stl_ascii"),
    ("3MF", ".3mf", "3mf"),
    ("OBJ", ".obj", "obj"),
    # (wave 7) for AR viewers: the bodies as meshes with their colours (export_usd.py)
    ("USDZ", ".usdz", "usdz"),
    ("USDA", ".usda", "usda"),
    ("FBX", ".fbx", "fbx"),
]
SCENE_KINDS = ("usdz", "usda", "fbx")  # bodies with their names and looks (_export_scene)
MESH_FORMATS = ["STL (Binary)", "STL (ASCII)", "3MF", "OBJ"]
PRINT_FORMATS = ["3MF", "STL (Binary)", "STL (ASCII)", "OBJ"]
STRUCTURES = [tr("One File"), tr("One File Per Body")]

# Unit Type of a mesh file: the file's numbers count in this unit (mm design -> factor).
UNITS = [
    (tr("Millimeter"), 1.0),
    (tr("Centimeter"), 10.0),
    (tr("Meter"), 1000.0),
    (tr("Inch"), 25.4),
    (tr("Foot"), 304.8),
]
UNIT_NAMES = [name for name, _ in UNITS]
_UNIT_OF_DESIGN = {"mm": "Millimeter", "cm": "Centimeter", "m": "Meter", "in": "Inch", "ft": "Foot"}


def unit_name_for(length_unit):
    """The Unit Type a mesh export starts at: the design's own length unit (an inch design's
    file counts in inches), Millimeter when the unit is not one of the choices."""
    return _UNIT_OF_DESIGN.get(str(length_unit or "").strip().lower(), "Millimeter")

EXPORT_FOLDER_SUFFIX = "-export"
PREF_PATH = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr


class ExportError(ValueError):
    """Something the user has to change (nothing to export, a bad name...)."""


# -- pure helpers -------------------------------------------------------------------------
def format_entry(label):
    for entry in FORMATS:
        if entry[0] == label:
            return entry
    raise ExportError(tr("Unknown format: {format}", format=label))


def extension_of(label):
    return format_entry(label)[1]


def is_mesh_format(label):
    return format_entry(label)[2] != "step"


def refinement_values(level, surface=None, normal=None):
    """(surface deviation mm, normal deviation degrees) for a preset, or the typed values
    for Custom (checked: both must be above 0)."""
    if level in REFINEMENT:
        return REFINEMENT[level]
    if surface is None or normal is None:
        raise ExportError(tr("Custom refinement needs a surface and a normal deviation."))
    surface, normal = float(surface), float(normal)
    if surface <= 0 or normal <= 0:
        raise ExportError(tr("Surface and normal deviation must be more than 0."))
    return (surface, min(normal, 90.0))


def unit_factor(unit):
    for name, factor in UNITS:
        if name == unit:
            return factor
    raise ExportError(tr("Unknown unit type: {unit}", unit=unit))


NAME_BYTES = 200  # of the 255 a file system takes: the rest is for endings and numbers


def _short(name):
    """`name` cut to NAME_BYTES, never inside a letter."""
    raw = name.encode("utf-8", "ignore")
    if len(raw) <= NAME_BYTES:
        return name
    return raw[:NAME_BYTES].decode("utf-8", "ignore").strip(" .")


def safe_name(text, fallback="design"):
    """A file name without the characters Windows and Linux refuse, not a Windows device
    (CON, COM1...) and not too long for a file."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (text or "").strip()).strip(". ")
    return _short(os_files.usable(cleaned)) or fallback


def with_extension(path, extension):
    base, ext = os.path.splitext(path)
    if ext.lower() == extension.lower():
        return path
    if os.path.basename(path).strip(". "):  # ("part." typed: part.stl, not part..stl)
        path = path.rstrip(". ")
    return path + extension


def body_file_names(labels, folder, base, extension):
    """One File Per Body: <folder>/<base>-<body>.<ext>, names kept apart."""
    used = set()
    out = []
    for label in labels:
        name = safe_name("%s-%s" % (base, safe_name(label, "body")))
        candidate, n = name, 1
        while candidate.lower() in used:
            n += 1
            candidate = "%s-%d" % (name, n)
        used.add(candidate.lower())
        out.append(os.path.join(folder, candidate + extension))
    return out


def export_everything_plan(folder, base):
    """The files Export Everything writes, by key (pure: nothing is written here)."""
    base = safe_name(base)
    return {
        "step": os.path.join(folder, base + ".step"),
        "stl": os.path.join(folder, base + ".stl"),
        "3mf": os.path.join(folder, base + ".3mf"),
        "obj": os.path.join(folder, base + ".obj"),
        "png": os.path.join(folder, base + ".png"),
        "readme": os.path.join(folder, "README.txt"),
    }


def export_folder_for(file_name, home):
    """Export Everything's folder: beside the design file (<name>-export), or in `home` for
    a design that was never saved."""
    if file_name:
        base = os.path.splitext(os.path.basename(file_name))[0]
        return os.path.join(os.path.dirname(file_name), safe_name(base) + EXPORT_FOLDER_SUFFIX)
    return os.path.join(home, "design" + EXPORT_FOLDER_SUFFIX)


def readme_text(design, files, body_labels):
    """What each exported file is, in plain words (for the README in the export folder)."""

    def line(key, what):
        return tfmt("  {file}  {what}", file=os.path.basename(files[key]), what=what)

    lines = [
        tr("Export of {design} (Fission 180)", design=design),
        "",
        tr("Every file here is an open format you can use in any other program:"),
        "",
    ]
    if "step" in files:  # a design of mesh bodies only has no STEP file
        lines.append(
            line("step", tr("the exact solids with names and colours (STEP); for other CAD programs"))
        )
    lines += [
        line("3mf", tr("all bodies as one triangle mesh (3MF, with the bodies' names); for slicers")),
        line("stl", tr("all bodies as one triangle mesh (STL); for slicers and mesh tools")),
        line("obj", tr("all bodies as one triangle mesh (OBJ, named groups); for mesh and 3D tools")),
        line("png", tr("a picture of the design as it was on screen")),
        "",
        tr("Bodies: {bodies}", bodies=", ".join(body_labels)) if body_labels else tr("Bodies: (none)"),
        "",
        tr(
            "Meshes use the Medium refinement ({deviation} mm surface deviation, {angle} degrees).",
            deviation="%.4f" % REFINEMENT["Medium"][0],
            angle="%g" % REFINEMENT["Medium"][1],
        ),
    ]
    return tjoin("\n", lines) + "\n"


def slicer_command(program, path):
    """The command that opens a file in the slicer the user chose."""
    program = (program or "").strip()
    if not program:
        raise ExportError(tr("Choose the slicer program first (its .exe or app)."))
    return [program, path]


def estimate_time_note(triangles):
    """A note for big meshes (slicers get slow above a few million triangles)."""
    if triangles > 2000000:
        return tr("That is a very big mesh; a lower refinement prints just as well.")
    return ""


# -- the shapes to export ------------------------------------------------------------------
def exportable_bodies(doc, selected_only=False, names=None, meshes=True):
    """The bodies that have a solid, then the mesh bodies (MESH tab; Fusion's 3D Print and
    Save As Mesh take them too): all shown ones of the design, or the chosen ones."""
    found = []
    for body in bodies.present_bodies(doc):  # (a Combine's used-up tools are not exported)
        if names is not None and body.Name not in names:
            continue
        if names is None and not bodies.on_screen(body):  # (also not in a hidden component)
            continue
        if bodies.has_solid(body):
            found.append(body)
    if meshes:
        try:
            from . import mesh

            found += mesh.exportable(doc, names)
        except Exception as exc:
            warn("export: mesh bodies left out (%s)" % exc)
    return found


def is_mesh_body(body):
    try:
        return body.TypeId in ("Mesh::Feature", "Mesh::FeaturePython")
    except Exception:
        return False


def can_export(body):
    """A body with a solid, or a mesh body with triangles."""
    if is_mesh_body(body):
        return body.Mesh.CountFacets > 0
    return bodies.has_solid(body)


def solid_bodies(body_list):
    return [b for b in body_list if not is_mesh_body(b)]


def shape_of(body):
    """The body's solid in design coordinates."""
    return bodies.global_shape(body)


def coloured_mesh(body, surface=None, normal=None, level=DEFAULT_REFINEMENT):
    """(mesh, colours, which): body_mesh's triangles, the colours the body is drawn with
    [((r, g, b), opacity)], and for faces with colours of their own which one each triangle has
    (None: the first for all)."""
    import numpy as np

    looks = body_looks(body)
    colours, of_face = [], []
    for look in looks:
        colour = (tuple(look["color"]), look.get("opacity", 1.0))
        if colour not in colours:
            colours.append(colour)
        of_face.append(colours.index(colour))
    if len(colours) > 1 and not is_mesh_body(body):
        if len(body.Shape.Faces) == len(looks):
            mesh = body_mesh(body, surface, normal, level, segments=True)
            if mesh.countSegments() == len(looks):
                which = np.zeros(mesh.CountFacets, dtype=np.int64)
                for index, colour in enumerate(of_face):
                    which[list(mesh.getSegment(index))] = colour
                return mesh, colours, which
    return body_mesh(body, surface, normal, level), colours[:1], None


def body_mesh(body, surface=None, normal=None, level=DEFAULT_REFINEMENT, segments=False):
    """The triangles a body is exported as: a solid meshed at the refinement, a mesh body's
    own triangles as they are (where it stands in the design). Only to be read: see Meshes."""
    if is_mesh_body(body):
        from . import mesh

        return mesh.global_mesh(body)
    if MESHES.holders:
        return MESHES.of(body, surface, normal, level, segments)
    return mesh_of(shape_of(body), surface, normal, level, segments)


class Meshes:
    """The triangles of the bodies, made once while somebody holds them (`held()`, `hold()`): the 3D Print dialog
    counts them, its button writes them; Export Everything writes the same ones to three files (a big design
    was turned into triangles four times). An answer goes by the body's shape and where it stands."""

    def __init__(self):
        self.holders = 0
        self._made = {}  # (design, body, refinement, faces apart) -> (shape, place, mesh)

    def hold(self):
        self.holders += 1

    def let_go(self):
        self.holders = max(0, self.holders - 1)
        if not self.holders:
            self._made.clear()

    @contextlib.contextmanager
    def held(self):
        self.hold()
        try:
            yield self
        finally:
            self.let_go()

    def forget(self, doc_name=None, names=None):
        """Of a design that is closed (change_log.closed); one that changes is seen by the shapes."""
        for key in [k for k in self._made if doc_name in (None, k[0]) and (names is None or k[1] in names)]:
            del self._made[key]

    def known(self, body, surface, normal, level, segments=False):
        """The body's triangles when they are there, or None."""
        fineness = refinement_values(level, surface, normal)
        for apart in (True,) if segments else (False, True):  # (the same triangles, and which face each is on)
            found = self._made.get((body.Document.Name, body.Name) + tuple(fineness) + (apart,))
            if found is not None and found[0].isSame(body.Shape) and found[1] == _stands(body):
                return found[2]
        return None

    def of(self, body, surface, normal, level, segments=False):
        mesh = self.known(body, surface, normal, level, segments)
        if mesh is None:
            mesh = mesh_of(shape_of(body), surface, normal, level, segments)
            key = (body.Document.Name, body.Name) + tuple(refinement_values(level, surface, normal)) + (bool(segments),)
            self._made[key] = (body.Shape, _stands(body), mesh)
        return mesh


MESHES = Meshes()
change_log._KEEPERS.append(MESHES)
held_meshes = MESHES.held


def _stands(body):
    parent = body.getParentGeoFeatureGroup()
    return tuple(parent.getGlobalPlacement().toMatrix().A) if parent is not None else None


def body_triangles(body_list, level=DEFAULT_REFINEMENT, surface=None, normal=None):
    return sum(body_mesh(b, surface, normal, level).CountFacets for b in body_list)


PUMP_S = 0.1  # so often at most the window gets its turn during an export (each turn costs a few ms)


class Steps:
    """How far a long export is: a window with Cancel once it takes a moment, `busy`'s line before that. One inside
    another shares the outer one's window. Cancel raises ExportError (or `stopped`) at the next step."""

    _open = []

    def __init__(self, text, stopped=None):
        self.text, self.stopped = text, stopped
        self.window, self.pumped = None, 0.0

    def __enter__(self):
        import FreeCAD as App

        if App.GuiUp and not Steps._open:
            try:
                from .progress_window import ProgressWindow

                self.window = ProgressWindow(self.text, name="Fission180ExportProgress", after_ms=500, width=380)
            except Exception as exc:
                log("export: no progress window (%s)" % exc)
        Steps._open.append(self)
        return self

    def __exit__(self, *_exc):
        Steps._open.remove(self)
        if self.window is not None:
            self.window.close()
        return False

    @staticmethod
    def step(what, done=None, total=None):
        from . import busy

        busy.step(what, done, total)
        outer = Steps._open[0] if Steps._open else None
        window = outer.window if outer is not None else None
        if window is None or time.monotonic() - outer.pumped < PUMP_S:
            return
        window.tell(tfmt("{job}: {step}", job=outer.text, step=what))
        if total:
            window.set(done / total)
        window.pump()
        outer.pumped = time.monotonic()
        if window.cancelled():
            raise outer.stopped or ExportError(tr("The export was stopped."))


# -- meshes --------------------------------------------------------------------------------
def mesh_of(shape, surface=None, normal=None, level=DEFAULT_REFINEMENT, segments=False):
    """Triangles of a shape at a refinement (preset name, or Custom with the two values).
    segments: the same triangles, and the mesh knows which face each is on (getSegment)."""
    from . import whole_mesh

    if shape is None or shape.isNull() or not shape.Solids:
        raise ExportError(tr("Nothing solid to export: the body is empty."))
    surface, normal = refinement_values(level, surface, normal)
    import math

    return whole_mesh.of(shape, surface, math.radians(float(normal)), segments)


def triangle_count(shapes, level=DEFAULT_REFINEMENT, surface=None, normal=None):
    return sum(mesh_of(shape, surface, normal, level).CountFacets for shape in shapes)


def _scaled(mesh, factor):
    if abs(factor - 1.0) < 1e-12:
        return mesh
    import FreeCAD as App

    copy = mesh.copy()
    s = 1.0 / factor
    copy.transform(App.Matrix(s, 0, 0, 0, 0, s, 0, 0, 0, 0, s, 0, 0, 0, 0, 1))
    return copy


def cut_off(path, triangles=None):
    """Is the end of this file missing? FreeCAD's writers (STL, 3MF, OBJ, DXF) do not notice a
    disk that fills up and say nothing (files bug hunt, 2026-12-21), so every format is asked
    for its own end mark; an OBJ has none: its triangles are counted when their number is
    given. False for a kind of file not known here."""
    kind = os.path.splitext(path)[1].lower()
    size = os.path.getsize(path)
    with open(path, "rb") as handle:
        head = handle.read(84)
        handle.seek(max(0, size - 400))
        tail = handle.read().rstrip()
    if kind == ".stl":
        count = struct.unpack("<I", head[80:84])[0] if len(head) == 84 else -1
        if size == 84 + 50 * count:
            return False
        return not (head.lstrip().startswith(b"solid") and b"endsolid" in tail[-300:])
    if kind in (".3mf", ".usdz"):
        try:
            with zipfile.ZipFile(path) as archive:
                return archive.testzip() is not None
        except Exception:
            return True
    if kind in (".step", ".stp"):
        return not tail.endswith(b"END-ISO-10303-21;")
    if kind in (".igs", ".iges"):  # the last line is the Terminate section
        return tail.splitlines()[-1][72:73] != b"T"
    if kind == ".dxf":
        return tail.splitlines()[-1].strip() != b"EOF"
    if kind == ".pdf":
        return b"%%EOF" not in tail
    if kind == ".fbx":
        from . import fbx_core

        return not tail.endswith(fbx_core.FOOT_END.rstrip())
    if kind == ".usda":
        return not tail.endswith(b"}")
    if kind == ".sat":
        return not tail.endswith(b"-data")
    if kind == ".obj" and triangles is not None:
        with open(path, "rb") as handle:
            return sum(1 for line in handle if line[:2] == b"f ") < triangles
    return False


@contextlib.contextmanager
def _whole(path, error=None, triangles=None):
    """Write `path` whole or not at all: the writer gets the same name in a hidden folder
    beside it, moved into place once it is written and its end is there (cut_off). A write
    that stops half-way (a full disk, an error, Fission 180 closed or killed) leaves no broken
    file under the final name, and an older file of that name stays until the new one is
    whole. error: the exception a problem is raised as (default ExportError)."""
    error = error or ExportError
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    temp = tempfile.mkdtemp(prefix=".fission180-part-", dir=folder)
    part = os.path.join(temp, os.path.basename(path))
    try:
        yield part
        if not os.path.isfile(part) or os.path.getsize(part) == 0:
            raise error(tr("The file could not be written: nothing came out. Nothing was saved."))
        if cut_off(part, triangles):
            raise OSError(errno.ENOSPC, "cut off")  # no-tr
        try:
            os_files.replace_file(part, path)
        except PermissionError as exc:
            # (the folder takes files, `part` was written there: it is the old file that is held)
            if os.path.isfile(path):
                raise error(os_files.held_text(path)) from exc
            raise
    except OSError as exc:
        raise error(write_problem(exc)) from exc
    finally:
        shutil.rmtree(temp, ignore_errors=True)


whole = _whole  # (the other modules' exports)


def write_problem(exc):
    """Words for a person for a file that could not be written."""
    code = getattr(exc, "errno", None)
    if code in (errno.ENOSPC, errno.EFBIG, getattr(errno, "EDQUOT", -1)):
        return (
            tr("The disk is full: free some space, or export to another place, and try again. "
            "Nothing was saved.")
        )
    if code in (errno.EACCES, errno.EPERM, errno.EROFS):
        return tr("That folder cannot be written to: choose another place.")
    return tr(
        "The file could not be written ({error}). Nothing was saved.",
        error=str(getattr(exc, "strerror", None) or exc),
    )


def _write_stl(union, path, kind):
    union.write(path, "AST" if kind == "stl_ascii" else "STL")


def write_meshes(named_meshes, path, fmt, unit="Millimeter", colours=None):
    """Write [(name, mesh)] to one file. STL holds one mesh (the union); 3MF and OBJ keep
    one object per body with its name, 3MF its `colours` too (coloured_mesh, one a body). Returns the number of triangles written. The file is
    written whole or not at all (_whole)."""
    if not named_meshes:
        raise ExportError(tr("There is nothing to export."))
    triangles = sum(mesh.CountFacets for _name, mesh in named_meshes)
    with _whole(path, triangles=triangles) as part:
        total = _write_meshes(named_meshes, part, fmt, unit, colours)
    return total


def _write_meshes(named_meshes, path, fmt, unit, colours=None):
    import Mesh

    factor = unit_factor(unit)
    kind = format_entry(fmt)[2]
    from . import export_big_core as big

    many = sum(m.CountFacets for _n, m in named_meshes) >= big.BIG
    if many and kind in ("stl", "3mf", "obj") and not (kind == "3mf" and colours):
        return _write_big(named_meshes, path, kind, unit, 1.0 / factor)
    total = 0
    if kind in ("stl", "stl_ascii"):
        union = Mesh.Mesh()
        for _name, mesh in named_meshes:
            union.addMesh(_scaled(mesh, factor))
            total += mesh.CountFacets
        _write_stl(union, path, kind)
        return total
    if kind == "3mf":
        return _write_3mf(named_meshes, path, unit, colours)
    # OBJ: through Mesh features in a throw-away document, one object per body.
    import FreeCAD as App

    design = App.ActiveDocument
    active = design.Name if design is not None else None
    doc = App.newDocument("Fission180Export", "export", True, True)
    try:
        from . import insert

        insert.same_units(doc, design)  # (FreeCAD carries a hidden document's units over)
        features = []
        for name, mesh in named_meshes:
            feature = doc.addObject("Mesh::Feature", "Body")
            feature.Label = name
            feature.Mesh = _scaled(mesh, factor)
            features.append(feature)
            total += mesh.CountFacets
        doc.recompute()
        Mesh.export(features, path)
    finally:
        try:
            App.closeDocument(doc.Name)
        except Exception:
            pass
        from . import insert

        insert.restore_active_document(active)
    _utf8_obj_names(path)
    return total


def _write_3mf(named_meshes, path, unit, colours):
    import numpy as np

    from . import mesh_files_core

    factor = unit_factor(unit)
    things = []
    for index, (name, mesh) in enumerate(named_meshes):
        points, facets = mesh.Topology
        thing = {
            "name": name,
            "points": np.array([(p.x, p.y, p.z) for p in points], dtype=float) / factor,
            "facets": facets,
        }
        if colours:
            thing["colours"], thing["facet_colours"] = colours[index]
        things.append(thing)
    mesh_files_core.write_3mf(path, things, unit.lower())
    return sum(mesh.CountFacets for _name, mesh in named_meshes)


def _write_big(named_meshes, path, kind, unit, scale):
    """The same files for a big mesh, written in pieces with a window that says how far it is
    and can be stopped (export_big_core, mesh_progress)."""
    from . import export_big_core as big
    from . import mesh as mesh_steps
    from .mesh_boolean_core import Cancelled

    bodies = [(name,) + tuple(mesh_steps._arrays(mesh)) for name, mesh in named_meshes]
    total = sum(len(f) for _n, _p, f in bodies)
    run = None
    import FreeCAD as App

    if App.GuiUp:
        from . import mesh_progress

        run = mesh_progress._Run()
        run.title = trn(
            "Writing {n} triangle to the file...",
            "Writing {n} triangles to the file...",
            total, n=typed_number.counted(total),
        )
    try:
        if kind == "stl":
            big.write_stl(path, bodies, scale, run)
        elif kind == "3mf":
            big.write_3mf(path, bodies, _UNIT_3MF.get(unit, "millimeter"), scale, run)
        else:
            big.write_obj(path, bodies, scale, run)
    except Cancelled as exc:
        raise ExportError(tr("The export was stopped.")) from exc
    finally:
        if run is not None:
            run.close()
    return total


_UNIT_3MF = {
    "Millimeter": "millimeter",
    "Centimeter": "centimeter",
    "Meter": "meter",
    "Inch": "inch",
    "Foot": "foot",
}


def _utf8_obj_names(path):
    """FreeCAD's OBJ writer writes each body's name in Python's escapes ("Pi\\xe8ce" for
    "Pièce", "\\u20ac" for the euro sign: Base::Tools::escapedUnicodeFromUtf8), which slicers
    and Blender show as they are; the names are written as they are, in UTF-8 (files bug
    hunt, 2026-12-18). Only the group / object lines are touched."""
    import codecs

    try:
        with open(path, "rb") as handle:
            lines = handle.read().split(b"\n")
        changed = False
        for i, line in enumerate(lines):
            if line[:2] not in (b"g ", b"o ") or b"\\" not in line:
                continue
            try:
                name = codecs.decode(line[2:].rstrip(b"\r").decode("ascii"), "unicode_escape")
            except (UnicodeDecodeError, ValueError):
                continue
            lines[i] = line[:2] + name.replace("\n", " ").replace("\r", " ").encode("utf-8")
            changed = True
        if changed:
            with open(path, "wb") as handle:
                handle.write(b"\n".join(lines))
    except Exception as exc:
        warn("OBJ: body names left as FreeCAD wrote them (%s)" % exc)


def export_mesh_files(
    doc,
    body_list,
    fmt,
    path,
    level=DEFAULT_REFINEMENT,
    surface=None,
    normal=None,
    unit="Millimeter",
    per_body=False,
    frame=None,
):
    """Export bodies as mesh files. One file at `path`, or one file per body beside it.
    `frame`: a placement whose coordinates the file is in (Fusion's Save As Mesh of a
    component: "the selected component defines the coordinate system"); None: the design's.
    Returns [(path, triangles)]."""
    turns.finish()
    GAPS.clear()
    if not body_list:
        raise ExportError(tr("Pick at least one body to export."))
    extension = extension_of(fmt)
    path = with_extension(path, extension)
    meshes = []
    inverse = frame.inverse().toMatrix() if frame is not None and not frame.isIdentity() else None
    kind = format_entry(fmt)[2]
    if kind in SCENE_KINDS:
        return _export_scene(
            doc, body_list, path, level, surface, normal, per_body, inverse, kind, unit
        )
    colours = [] if kind == "3mf" and has_colours(body_list) else None
    with Steps(tr("Exporting {file}", file=os.path.basename(path))) as steps:
        for index, body in enumerate(body_list):
            steps.step(tr("triangles of {body}", body=body.Label), index, len(body_list))
            if colours is None:
                mesh = body_mesh(body, surface, normal, level)
            else:
                mesh, own, which = coloured_mesh(body, surface, normal, level)
                colours.append((own, which))
            _look_for_gaps(body, mesh)
            if inverse is not None:
                mesh = mesh.copy()
                mesh.transform(inverse)
            meshes.append((body.Label, mesh))
        steps.step(tr("writing the file"), len(body_list), len(body_list))
    written = []
    if per_body and len(meshes) > 1:
        folder = os.path.dirname(path)
        base = os.path.splitext(os.path.basename(path))[0]
        files = body_file_names([name for name, _ in meshes], folder, base, extension)
        for index, (file_path, entry) in enumerate(zip(files, meshes)):
            own = [colours[index]] if colours else None
            written.append((file_path, write_meshes([entry], file_path, fmt, unit, own)))
    else:
        written.append((path, write_meshes(meshes, path, fmt, unit, colours)))
    for file_path, count in written:
        log("export: %s (%d triangles)" % (file_path, count))
    return written


GAPS = {}  # (design, body) -> where triangles are missing in the files written last (the export message says it)


def _look_for_gaps(body, mesh):
    """A body whose triangles leave something open (in the design's coordinates). Two solids that touch along an edge are open to
    FreeCAD's test as well, but nothing is missing there."""
    if _closed(mesh):
        return
    from . import whole_mesh

    ends = whole_mesh._gaps(mesh)
    if ends is not None and not len(ends):
        return
    GAPS[(body.Document.Name, body.Name)] = where = "" if ends is None else _place(ends.mean(axis=0), mesh.BoundBox)
    at = "" if ends is None else ", at %.3f, %.3f, %.3f mm" % tuple(ends.mean(axis=0))  # no-tr (the log)
    log("%s: the mesh is not watertight (open edges%s%s); a slicer may complain" % (body.Label, " " + where if where else "", at))


def _place(point, box):
    """Where on a body a point is, in words."""
    sides = (
        (tr("near its left side"), tr("near its right side"), box.XMin, box.XLength),
        (tr("near its front"), tr("near its back"), box.YMin, box.YLength),
        (tr("near its bottom"), tr("near its top"), box.ZMin, box.ZLength),
    )
    far, near = max((abs(p - low - size / 2.0) / size if size > 0 else 0.0, high_name if p > low + size / 2.0 else low_name)
                    for p, (low_name, high_name, low, size) in zip(point, sides))  # fmt: skip
    return near if far > 0.25 else tr("in its middle")


def _closed(mesh):
    """Watertight? (On a big mesh by numpy: FreeCAD's test takes a second for a million.)"""
    from . import export_big_core as big

    if mesh.CountFacets < big.BIG:
        return mesh.isSolid()
    from . import mesh as mesh_steps

    return mesh_steps.is_closed(mesh)


# -- USDZ (AR), USDA, FBX --------------------------------------------------------------------------------
def has_colours(body_list):
    """One of the bodies was given a look (the window is needed to know its colours)."""
    import FreeCAD as App

    if not App.GuiUp:
        return False
    try:
        from . import appearance

        for body in body_list:
            data = appearance.get(body)
            if any(data.get(key) for key in ("body", "material", "faces")):
                return True
    except Exception as exc:
        warn("3MF: the colours could not be read (%s)" % exc)
    return False


DEFAULT_LOOK = {"color": (0.8, 0.8, 0.8), "opacity": 1.0}


def _look_of(material):
    """{"color", "opacity", "metallic", "roughness"} of one of FreeCAD's view materials."""
    try:
        color = tuple(float(c) for c in material.DiffuseColor[:3])
        opacity = 1.0 - float(getattr(material, "Transparency", 0.0) or 0.0)
        shine = float(getattr(material, "Shininess", 0.0) or 0.0)
        return {
            "color": color,
            "opacity": max(0.0, min(1.0, opacity)),
            "metallic": 0.0,
            "roughness": max(0.05, min(1.0, 1.0 - shine)),
        }
    except Exception:
        return dict(DEFAULT_LOOK)


def body_looks(body):
    """The looks a body is drawn with: one for the whole body, or one per face when faces
    were given looks of their own (as many as the body's solid has faces). Without the
    window (a script): the default grey."""
    vobj = None
    try:
        vobj = body.ViewObject
        materials = list(vobj.ShapeAppearance) if vobj is not None else []
    except Exception:
        materials = []
    try:
        # A PartDesign body is drawn by its end step: Fission 180's looks (appearance.apply)
        # are written to the steps' views, not the body's, which keeps FreeCAD's grey (the
        # book's Saturn V came out of USDZ all grey, wave 7 replay)
        tip = getattr(body, "Tip", None) if body.TypeId == "PartDesign::Body" else None
        shown = list(tip.ViewObject.ShapeAppearance) if tip is not None and tip.ViewObject else []
        if shown:
            materials = shown
    except Exception:
        pass
    if materials:
        return [_look_of(m) for m in materials]
    try:  # a mesh body: one colour and a see-through share (0 - 100)
        color = tuple(float(c) for c in vobj.ShapeColor[:3])
        opacity = 1.0 - float(getattr(vobj, "Transparency", 0) or 0) / 100.0
        return [dict(DEFAULT_LOOK, color=color, opacity=max(0.0, min(1.0, opacity)))]
    except Exception:
        return [dict(DEFAULT_LOOK)]


def _look_key(look):
    return (
        tuple(round(c, 4) for c in look["color"]),
        round(look.get("opacity", 1.0), 4),
        round(look.get("roughness", 0.5), 4),
    )


def usd_parts(body, surface=None, normal=None, level=DEFAULT_REFINEMENT, inverse=None):
    """What a body is written to USDZ as: [{"name", "points", "triangles", "color",
    "opacity", ...}], one part for a body of one look, one per look for a body whose faces
    have looks of their own (the Donut's pink icing on a brown ring)."""

    def placed(point):
        if inverse is not None:
            point = inverse.multVec(point)
        return (point.x, point.y, point.z)

    looks = body_looks(body)
    distinct = {_look_key(look) for look in looks}
    if len(distinct) > 1 and not is_mesh_body(body):
        shape = shape_of(body)
        if len(shape.Faces) == len(looks):
            deviation = refinement_values(level, surface, normal)[0]
            groups, order = {}, []
            for face, look in zip(shape.Faces, looks):
                key = _look_key(look)
                if key not in groups:
                    groups[key] = dict(look, points=[], triangles=[])
                    order.append(key)
                group = groups[key]
                points, triangles = face.tessellate(float(deviation))
                base = len(group["points"])
                group["points"] += [placed(p) for p in points]
                flip = face.Orientation == "Reversed"
                for a, b, c in triangles:
                    tri = (a + base, c + base, b + base) if flip else (a + base, b + base, c + base)
                    group["triangles"].append(tri)
            parts = []
            for index, key in enumerate(order):
                name = body.Label if index == 0 else "%s (%d)" % (body.Label, index + 1)
                parts.append(dict(groups[key], name=name))
            return parts
    mesh = body_mesh(body, surface, normal, level)
    points, triangles = mesh.Topology
    part = dict(looks[0], name=body.Label)
    part["points"] = [placed(p) for p in points]
    part["triangles"] = [tuple(t) for t in triangles]
    return [part]


def print_parts(body, inverse=None):
    """What is printed on a circuit board (traces, pads, names) as parts of a scene: a picture just above each side."""
    import FreeCAD as App

    from . import electronics_board3d_look as look3d

    parts = []
    try:
        place = body.getGlobalPlacement()
        for one, side in zip(look3d.pictures_of(body), ("top", "underside")):
            points = [place.multVec(App.Vector(*p)) for p in one["points"]]
            points = [tuple(inverse.multVec(p) if inverse is not None else p) for p in points]
            # (its name in the file)
            parts.append(dict(name="%s print, %s" % (body.Label, side), points=points, triangles=one["triangles"], picture=one["file"], uvs=one["uvs"]))  # no-tr
    except Exception as exc:
        warn("export: the print on %s is left out (%s)" % (body.Label, exc))
    return parts


def _export_scene(
    doc, body_list, path, level, surface, normal, per_body, inverse, kind="usdz", unit="Millimeter"
):
    """USDZ, USDA (metres, Y up) or FBX (`unit`, Z up; the file says both)."""
    from . import export_usd, fbx_core

    def write(file_path, parts, label):
        if kind == "fbx":
            return fbx_core.write_fbx(file_path, parts, label, unit)
        return (export_usd.write_usdz if kind == "usdz" else export_usd.write_usda)(
            file_path, parts, label
        )

    extension = "." + kind
    name = os.path.splitext(os.path.basename(path))[0]
    per = []
    with Steps(tr("Exporting {file}", file=os.path.basename(path))) as steps:
        for index, body in enumerate(body_list):
            steps.step(tr("triangles of {body}", body=body.Label), index, len(body_list))
            parts = usd_parts(body, surface, normal, level, inverse)
            if kind == "usdz":  # (the others hold no pictures: export_report says so)
                parts += print_parts(body, inverse)
            per.append((body.Label, parts))
    written = []
    try:
        if per_body and len(per) > 1:
            folder = os.path.dirname(path)
            files = body_file_names([label for label, _p in per], folder, name, extension)
            for file_path, (label, parts) in zip(files, per):
                written.append((file_path, write(file_path, parts, label)))
        else:
            parts = [part for _label, group in per for part in group]
            written.append((path, write(path, parts, name)))
    except (export_usd.UsdError, fbx_core.FileError) as exc:
        raise ExportError(str(exc))
    for file_path, count in written:
        how = "%s, Z up" % unit if kind == "fbx" else "metres, Y up"  # no-tr (the log)
        log("export: %s (%d triangles, %s)" % (file_path, count, how))
    return written


# -- STEP ------------------------------------------------------------------------------------
def no_solid_for(kind, body_list, iges=False):
    """Why a file of solids cannot be made of these mesh bodies, and what to do instead. `iges`: it may be IGES."""
    from . import mesh_copies

    body_list = list({b.Name: b for b in map(mesh_copies.original, body_list)}.values())
    lattices = [b for b in body_list if getattr(b, "Fission180Type", "") == "Lattice"]
    if lattices and len(lattices) == len(body_list):
        names = ", ".join(b.Label for b in lattices)
        if iges:
            return tr(
                "{format} holds solid bodies only (IGES too), and {bodies} is filled with a lattice (triangles): "
                "export it as 3MF, STL or OBJ, or suppress the lattice step to export the solid part it was made of.",
                format=kind,
                bodies=names,
            )
        return tr(
            "{format} holds solid bodies only, and {bodies} is filled with a lattice (triangles): export it as "
            "3MF, STL or OBJ, or suppress the lattice step to export the solid part it was made of.",
            format=kind,
            bodies=names,
        )
    if iges:
        return tr(
            "{format} holds solid bodies only (IGES too): convert the mesh bodies first (MESH > Convert Mesh), or "
            "export them as STL, 3MF or OBJ.",
            format=kind,
        )
    return tr(
        "{format} holds solid bodies only: convert the mesh bodies first (MESH > Convert Mesh), or "
        "export them as STL, 3MF or OBJ.",
        format=kind,
    )


def _in_a_moved_component(body):
    around = body.getGlobalPlacement().multiply(body.Placement.inverse())
    return not around.isIdentity(1e-9)


def export_step(body_list, path):
    """STEP of the bodies (exact solids, names, colours when the GUI is up)."""
    import FreeCAD as App

    turns.finish()
    if not body_list:
        raise ExportError(tr("Pick at least one body to export."))
    given, body_list = body_list, solid_bodies(body_list)
    if not body_list:
        raise ExportError(no_solid_for("STEP", given))
    path = with_extension(path, ".step")
    if any(_in_a_moved_component(body) for body in body_list):
        # (FreeCAD's writer takes a body where it stands in its component: one a joint had turned
        # lay in the file as before the turn, 2026-12-23)
        from . import exchange

        return exchange.export_cad(body_list[0].Document, "step", path, scope="bodies", chosen=body_list)
    writer = None
    if App.GuiUp:
        try:
            import ImportGui

            writer = ImportGui
        except Exception:
            writer = None
    if writer is None:
        import Import

        writer = Import
    with _whole(path) as part:  # (whole or not at all; an older file stays until then)
        writer.export(list(body_list), part)
    log("export: %s (%d bodies)" % (path, len(body_list)))
    return path


# -- everything ------------------------------------------------------------------------------
def export_everything(doc, folder, body_list=None, screenshot=None, base=None):
    """Write the whole design to open formats in `folder`: STEP, STL, 3MF, OBJ, a PNG (made by
    `screenshot(path)` when given) and a README. Returns {key: path} of what was written."""
    if body_list is None:
        body_list = exportable_bodies(doc)
    if not body_list:
        raise ExportError(tr("There is no solid body or mesh body to export yet."))
    base = safe_name(base or os.path.splitext(os.path.basename(doc.FileName or ""))[0] or doc.Label)
    os.makedirs(folder, exist_ok=True)
    files = export_everything_plan(folder, base)
    written = {}
    with Steps(tr("Exporting everything")) as steps, held_meshes():  # (one set of triangles for all three)
        if solid_bodies(body_list):  # mesh bodies have no STEP form
            steps.step(tr("the exact solids (STEP)"))
            export_step(body_list, files["step"])
            written["step"] = files["step"]
        for key, fmt in (("stl", "STL (Binary)"), ("3mf", "3MF"), ("obj", "OBJ")):
            export_mesh_files(doc, body_list, fmt, files[key])
            written[key] = files[key]
    if screenshot is not None:
        try:
            screenshot(files["png"])
            if os.path.isfile(files["png"]):
                written["png"] = files["png"]
        except Exception as exc:
            warn("Export Everything: no picture (%s)" % exc)
    with open(files["readme"], "w", encoding="utf-8") as handle:
        listed = {k: v for k, v in files.items() if k != "step" or "step" in written}
        handle.write(shown(readme_text(doc.Label, listed, [b.Label for b in body_list])))
    written["readme"] = files["readme"]
    log("Export Everything: %d files in %s" % (len(written), folder))
    return written


# -- preferences (the slicer) ----------------------------------------------------------------
def slicer_program():
    try:
        import FreeCAD as App

        return App.ParamGet(PREF_PATH).GetString("SlicerProgram", "")
    except Exception:
        return ""


def set_slicer_program(path):
    try:
        import FreeCAD as App

        App.ParamGet(PREF_PATH).SetString("SlicerProgram", path or "")
    except Exception as exc:
        warn("slicer program not remembered (%s)" % exc)


def _pref_string(name, default=""):
    try:
        import FreeCAD as App

        return App.ParamGet(PREF_PATH).GetString(name, default)
    except Exception:
        return default


def _set_pref_string(name, value):
    try:
        import FreeCAD as App

        App.ParamGet(PREF_PATH).SetString(name, value or "")
    except Exception as exc:
        warn("3D Print: %s not remembered (%s)" % (name, exc))


def print_send_to():
    """3D Print's Send to choice last time (a slicer id, "other", "file"; "" = the first
    slicer found). Preferences > 3D Print shows the same value."""
    return _pref_string("PrintSendTo", "")


def set_print_send_to(key):
    _set_pref_string("PrintSendTo", key)


def print_format():
    fmt = _pref_string("PrintFormat", "3MF")
    return fmt if fmt in PRINT_FORMATS else "3MF"


def set_print_format(fmt):
    if fmt in PRINT_FORMATS:
        _set_pref_string("PrintFormat", fmt)


def print_save_copy():
    try:
        import FreeCAD as App

        return App.ParamGet(PREF_PATH).GetBool("PrintSaveCopy", False)
    except Exception:
        return False


def set_print_save_copy(on):
    try:
        import FreeCAD as App

        App.ParamGet(PREF_PATH).SetBool("PrintSaveCopy", bool(on))
    except Exception as exc:
        warn("3D Print: Save a copy not remembered (%s)" % exc)
