# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert (Fusion's INSERT menu) without Qt: mesh bodies, Convert Mesh, STEP files, SVG and
DXF curves into sketches, canvases (reference images). Spec and sources:
docs/fission180/parity/insert-export.md. The maths here is unit tested outside FreeCAD; the
functions that touch a document need FreeCAD (headless is enough).

Objects made here (all found again by their Fission180Type):
  InsertMesh   a Mesh::Feature (mesh body) at document level, like a body in Fusion's
               Bodies folder; its kernel holds the file's triangles in design units.
  ConvertMesh  a PartDesign::FeaturePython step, the first step of a new body, that
               builds a solid from a mesh body (faceted, or prismatic = flat faces merged).
  InsertSTEP   the first step (PartDesign::FeatureBase) of each body made from a STEP or
               IGES file (step_import.py: the file's components and copies).
  Canvas       an Image::ImagePlane with the image kept inside the design file.
"""

import contextlib
import math
import os
import re
import shutil
import tempfile

from . import log, warn
from . import merge_faces
from .i18n import tjoin, tr, trn


class _LazyBodies:
    """bodies.py needs FreeCAD; the maths here is unit tested without it, so the module is
    looked up when a function first needs it."""

    def __getattr__(self, name):
        from . import bodies as module

        return getattr(module, name)


bodies = _LazyBodies()

MESH_TYPE = "Mesh::Feature"
CANVAS_TYPE = "Image::ImagePlane"
CONVERT_TYPE = "PartDesign::FeaturePython"
TYPE_MESH = "InsertMesh"
TYPE_CONVERT = "ConvertMesh"
TYPE_STEP = "InsertSTEP"
TYPE_CANVAS = "Canvas"

MESH_EXTENSIONS = (".stl", ".obj", ".3mf", ".ply", ".fbx", ".usdz", ".usda", ".usdc", ".usd")
# (Fusion takes no PLY; 3D scanners write it)
OWN_READERS = (".3mf", ".fbx", ".usdz", ".usda", ".usdc", ".usd")  # their files name their unit
STEP_EXTENSIONS = (".step", ".stp")
IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff")

# Fusion's Unit Type choices for a mesh (its MeshUnits order), the file's unit -> mm.
UNITS = [
    (tr("Centimeter"), 10.0),
    (tr("Millimeter"), 1.0),
    (tr("Meter"), 1000.0),
    (tr("Inch"), 25.4),
    (tr("Foot"), 304.8),
]
UNIT_NAMES = [name for name, _ in UNITS]
UNIT_BY_SHORT = {"mm": "Millimeter", "cm": "Centimeter", "m": "Meter", "in": "Inch", "ft": "Foot"}  # no-tr

# DXF $INSUNITS codes -> mm (the file says what its numbers mean; 8 microinches, 9 mils: they
# counted a thousand times too big until 2026-12-22).
DXF_UNITS = {1: 25.4, 2: 304.8, 3: 1609344.0, 4: 1.0, 5: 10.0, 6: 1000.0, 7: 1e6, 8: 2.54e-5}
DXF_UNITS.update({9: 0.0254, 10: 914.4, 11: 1e-7, 12: 1e-6, 13: 1e-3, 14: 100.0, 15: 1e4, 16: 1e5})

METHODS = [tr("Faceted"), tr("Prismatic"), tr("Organic")]
OPERATIONS = [tr("Parametric"), tr("Base Feature")]
FACET_WARNING = 10000  # Fusion warns above this many faces (conversion gets slow)

# A canvas starts about this big (longest side, mm) in an empty design; with bodies it is
# sized to the design, as Fusion sizes it "to the target plane" (approximate by design).
CANVAS_EMPTY_SIZE = 100.0


class InsertError(ValueError):
    """Something the user has to change (a missing file, an unreadable mesh...)."""


# -- units -----------------------------------------------------------------------------------
def unit_scale(unit):
    """mm per file unit for a Unit Type name ("Millimeter" -> 1, "Inch" -> 25.4)."""
    for name, factor in UNITS:
        if name == unit:
            return factor
    raise InsertError(tr("Unknown unit type: {unit}", unit=unit))


def design_unit(doc):
    """The Unit Type that matches the design's units ("Millimeter" for a mm design)."""
    # (wave 7) read through browser_core.doc_length_unit: this called int() on the unit
    # system's NAME ("Imperial decimal (in, lb)"), which always failed, so every design
    # counted as millimetres and Insert Mesh started on Millimeter in an inch design too
    # (found by the hardware builder)
    try:
        from . import browser_core

        short = browser_core.doc_length_unit(doc)
    except Exception:
        short = None
    return UNIT_BY_SHORT.get(short or "mm", "Millimeter")


def _dxf_of(path):
    """A DWG's drawing as a DXF (dwg.as_dxf); any other file as it is. InsertError: why not."""
    from . import dwg

    try:
        return dwg.as_dxf(path)
    except dwg.DwgError as exc:
        raise InsertError(str(exc))


def dxf_file_unit(path):
    """mm per unit the DXF (or DWG) file declares ($INSUNITS), or None when it says nothing."""
    try:
        path = _dxf_of(path)
        with open(path, "rb") as handle:
            head = handle.read(200000)
    except OSError:
        return None
    from . import dxf_read_core

    if head.startswith(dxf_read_core.BINARY):
        try:
            with open(path, "rb") as handle:
                return _dxf_unit_of(dxf_read_core.read(handle.read()))
        except dxf_read_core.DxfError:
            return None
    return dxf_head_unit(head)


def dxf_head_unit(head):
    """The same of the first bytes of a DXF that is a text."""
    head = head.decode("latin-1").replace("\r", "")
    match = re.search(r"\$INSUNITS\s*\n\s*70\s*\n\s*(\d+)", head)
    if not match:
        # Fission 180's own drawing and flat pattern DXFs are R12, which has no unit
        # variable: a comment at the top says which (an exported drawing inserted in an inch
        # design came in 25.4 times too big)
        from .drawing_core import DxfWriter

        said = re.search(r"^\s*999\s*\n\s*Fission 180 DXF: units (\w+)", head, re.M)
        for words, per_unit in DxfWriter.UNITS.values():
            if said and said.group(1) == words:
                return per_unit
        # an older file that only says English or metric (AutoCAD R14)
        match = re.search(r"\$MEASUREMENT\s*\n\s*70\s*\n\s*(\d+)", head)
        if match:
            return 1.0 if int(match.group(1)) else 25.4
        return None
    return DXF_UNITS.get(int(match.group(1)))


def _dxf_unit_of(drawing):
    code = drawing.unit_code()
    if code is not None:
        return DXF_UNITS.get(code)
    measurement = str(drawing.header.get("$MEASUREMENT", "")).strip()
    return {"0": 25.4, "1": 1.0}.get(measurement)


def dxf_unit_factor(file_unit, chosen=None, design=1.0):
    """How much the curves FreeCAD read from a DXF are scaled (pure). FreeCAD reads a DXF
    that declares its unit ($INSUNITS, `file_unit` mm per unit) in mm already, and one that
    declares none as if its numbers were mm. `chosen`: mm per unit of the Unit Type the
    person chose (None: "As in the file"); `design`: mm per unit of the design's unit.
    Fusion: "if the DXF has no units information, the design's units are used" (help Insert
    DXF), so a unit-less file in an inch design counts in inches (it came in 25.4 times too
    small: files bug hunt, 2026-12-18)."""
    if chosen is None:
        return 1.0 if file_unit else float(design or 1.0)
    return float(chosen) / (file_unit or 1.0)


# -- mesh placement maths (pure) ---------------------------------------------------------
def scale_matrix(factor):
    import FreeCAD as App

    return App.Matrix(factor, 0, 0, 0, 0, factor, 0, 0, 0, 0, factor, 0, 0, 0, 0, 1)


def flip_up_matrix():
    """Flip Up Direction: a Y-up file turned to Z-up (90 degrees about X, Y -> Z)."""
    import FreeCAD as App

    return App.Rotation(App.Vector(1, 0, 0), 90).toMatrix()


def bounds_after(bounds, scale=1.0, flip=False):
    """Bounding box ((xmin, ymin, zmin), (xmax, ymax, zmax)) after the scale and the flip."""
    (x0, y0, z0), (x1, y1, z1) = bounds
    if flip:  # (x, y, z) -> (x, -z, y)
        y0, y1, z0, z1 = -z1, -z0, y0, y1
    return (
        (x0 * scale, y0 * scale, z0 * scale),
        (x1 * scale, y1 * scale, z1 * scale),
    )


def center_offset(bounds):
    """Center: the position that puts the box's middle on the origin."""
    (x0, y0, z0), (x1, y1, z1) = bounds
    return (-(x0 + x1) / 2.0, -(y0 + y1) / 2.0, -(z0 + z1) / 2.0)


def ground_offset(bounds, position):
    """Move to Ground: the position (x, y kept) that rests the lowest point on Z = 0."""
    (_x0, _y0, z0), _top = bounds
    return (position[0], position[1], -z0)


def placement_of(position, angles):
    """Placement from X/Y/Z distances and X/Y/Z angles (degrees, applied X then Y then Z)."""
    import FreeCAD as App

    rot = App.Rotation(App.Vector(0, 0, 1), angles[2])
    rot = rot.multiply(App.Rotation(App.Vector(0, 1, 0), angles[1]))
    rot = rot.multiply(App.Rotation(App.Vector(1, 0, 0), angles[0]))
    return App.Placement(App.Vector(*position), rot)


def angles_of(placement):
    """(X, Y, Z) angles in degrees of a placement, the inverse of placement_of."""
    yaw, pitch, roll = placement.Rotation.toEulerAngles("XYZ")
    return (round(yaw, 6), round(pitch, 6), round(roll, 6))


# -- meshes ----------------------------------------------------------------------------------
# What read_mesh had to put right in the file it read last ("" when nothing): the Insert Mesh
# dialog and the AI tools say it.
READ_NOTE = {"text": "", "path": None}


def read_mesh(path):
    """The triangles of an STL / OBJ / 3MF / PLY / FBX / USD file, in the file's own numbers. Triangles with a
    corner that is no number are left out, and a binary STL that stops early (a download that
    broke off) gives the whole triangles in it: READ_NOTE says so."""
    import Mesh

    READ_NOTE.update(text="", path=path)
    if not path or not os.path.isfile(path):
        raise InsertError(tr("The file was not found: {file}", file=(path or tr("(no file)"))))
    ext = os.path.splitext(path)[1].lower()
    if ext not in MESH_EXTENSIONS:
        raise InsertError(
            tr("Choose an STL, OBJ, 3MF, PLY, FBX or USD file ({ending} is not one).", ending=(ext or tr("no ending")))
        )
    window = _reading_window(path)
    try:
        mesh, failed = _read_here(path, ext), None
        if mesh is None:
            try:
                mesh = Mesh.Mesh(path)
            except Exception as exc:
                mesh, failed = Mesh.Mesh(), exc
    finally:
        if window is not None:
            window.close()
    if mesh.CountFacets == 0 and ext == ".stl":
        mesh = _whole_triangles(path) or mesh
    if mesh.CountFacets == 0:
        if failed is not None:
            raise InsertError(tr("The file could not be read as a mesh: {error}", error=str(failed)))
        raise InsertError(tr("The file holds no triangles."))
    if not math.isfinite(mesh.Area):  # (a corner that is no number makes the area none)
        mesh = _without_broken_corners(mesh)
    if not mesh.Area > 0.0:
        raise InsertError(
            tr("The file holds only triangles with no area (all their corners on one line or in "
            "one point), so there is no shape to insert.")
        )
    if READ_NOTE["text"]:
        log("Insert Mesh: %s" % READ_NOTE["text"])
    return mesh


READING_FROM = 40 << 20  # bytes: a file this big (800,000 triangles as STL) says it is read


def _reading_window(path):
    """The window that says a big file is being read (5 s for 4 million triangles; it was a
    frozen window). FreeCAD's reader cannot be stopped half-way, so it has no Cancel."""
    import FreeCAD as App

    try:
        size = os.path.getsize(path)
        if not App.GuiUp or size < READING_FROM:
            return None
        from .progress_window import ProgressWindow

        window = ProgressWindow(
            tr("Reading {file} ({size} MB)...", file=os.path.basename(path), size="%d" % (size >> 20)),
            cancel=None,
            name="Fission180ReadingMesh",
        )
        window.pump()
        return window
    except Exception as exc:
        log("Insert Mesh: no window while reading (%s)" % exc)
        return None


def _read_here(path, ext):
    """A 3MF, PLY, FBX or USD, or an OBJ with what FreeCAD's reader leaves out (mesh_files_core), as a
    mesh; None: FreeCAD reads it (also a file this reader cannot make sense of; FreeCAD does not
    know FBX and USD: InsertError says what is wrong with one)."""
    if ext == ".stl":
        return None
    import Mesh

    from . import mesh as mesh_steps
    from . import mesh_files_core

    try:
        if ext == ".3mf":
            points, facets, facts = mesh_files_core.read_3mf(path)
            _FACTS_3MF.update(key=_file_key(path), facts=facts)
        elif ext == ".ply":
            points, facets = mesh_files_core.read_ply(path)
        elif ext in OWN_READERS:
            points, facets = _read_scene(path, ext)
        else:
            with open(path, "rb") as handle:
                if not mesh_files_core.obj_needs_care(handle.read()):
                    return None
            points, facets = mesh_files_core.read_obj(path)
        if not len(facets):
            if ext in OWN_READERS[1:]:
                raise InsertError(tr("The file holds no meshes. {why}", why=READ_NOTE["text"]))
            return None
        mesh = mesh_steps.from_topology(points, facets)
        if mesh.CountFacets == len(facets):
            return mesh
        # (a list of points and facets drops the facets at an edge more than two share)
        corners = points[facets].reshape(-1, 3).tolist()
        return Mesh.Mesh(corners)
    except InsertError:
        raise
    except Exception as exc:
        if ext == ".ply" and isinstance(exc, mesh_files_core.FileError):
            raise InsertError(tr("The PLY file could not be read: {error}.", error=str(exc)))
        if ext in OWN_READERS[1:]:
            raise InsertError(tr("The file could not be read: {error}.", error=str(exc).rstrip(".")))
        log("Insert Mesh: %s is read by FreeCAD instead (%s)" % (os.path.basename(path), exc))
        return None


def _read_scene(path, ext):
    """(points, facets) of an FBX or USD file, Z up; what of it does not come in is said."""
    if ext == ".fbx":
        from . import fbx_core

        points, facets, facts = fbx_core.read_fbx(path)
    else:
        from . import usd_core

        points, facets, facts = usd_core.read_usd(path)
        if facts["left_out"]:
            kinds = sorted(facts["left_out"].items())
            _read_note(
                tr(
                    "Left out, because they are no meshes: {parts}.",
                    parts=", ".join("%d %s" % (count, kind) for kind, count in kinds),
                )
            )
        if facts["missing"]:
            _read_note(
                tr(
                    "Parts of it are in other files that were not found: {files}.",
                    files=", ".join(str(m) for m in facts["missing"][:5]),
                )
            )
    _FACTS_3MF.update(key=_file_key(path), facts=facts)
    return points, facets


# the last 3MF, FBX or USD read: which file, and what mesh_files_core.read_3mf said of it (reading a big one
# again for its unit, and again for the import report, took longer than reading its mesh)
_FACTS_3MF = {"key": None, "facts": None}


def _file_key(path):
    try:
        found = os.stat(path)
        return os.path.abspath(path), found.st_size, found.st_mtime_ns
    except OSError:
        return None


def facts_of_3mf(path):
    """{objects, colours, file_unit} of a 3MF, FBX or USD read just now (read_mesh), or None."""
    key = _file_key(path)
    if key is None or key != _FACTS_3MF["key"]:
        return None
    from . import export_report_core

    facts = _FACTS_3MF["facts"]
    unit = facts["unit"]  # (FBX and USD: a Unit Type already)
    if unit not in UNIT_NAMES:
        unit = export_report_core.unit_of_3mf(unit)
    return dict(facts, file_unit=unit)


def _read_note(text):
    READ_NOTE["text"] = (READ_NOTE["text"] + " " + text).strip()


def _whole_triangles(path):
    """The triangles of a binary STL whose header promises another number than the file holds
    (FreeCAD then reads none), or None when the file does not look like one."""
    import numpy as np

    try:
        size = os.path.getsize(path)
        whole = (size - 84) // 50
        if whole < 1:
            return None
        with open(path, "rb") as handle:
            head = handle.read(84)
            data = handle.read(whole * 50)
        said = int.from_bytes(head[80:84], "little")
        if said <= whole and said != 0:
            return None
        record = np.dtype([("n", "<f4", 3), ("p", "<f4", (3, 3)), ("a", "<u2")])
        rows = np.frombuffer(data, dtype=record)
        # a text or some other file renamed .stl reads as wild numbers: not taken
        with np.errstate(all="ignore"):
            normal = np.abs(rows["n"]).max(axis=1)
            sane = (np.abs(rows["p"]).reshape(-1, 9).max(axis=1) < 1e7) & (normal < 1.01)
        if np.count_nonzero(sane) < 0.95 * whole:
            return None
        import Mesh

        mesh = Mesh.Mesh(rows["p"][sane].reshape(-1, 3).astype(float).tolist())
    except Exception as exc:
        log("Insert Mesh: the STL's triangles could not be read one by one (%s)" % exc)
        return None
    if said:
        _read_note(
            tr(
                "The file is cut short: it should hold {promised} triangles and holds {count} (a download that "
                "broke off?). Those were read; MESH > Repair can close the rest.",
                promised="%d" % said,
                count="%d" % whole,
            )
        )
    return mesh


def _without_broken_corners(mesh):
    """The mesh without the triangles that have a corner that is no number (NaN, infinite):
    they broke every later step."""
    import FreeCAD as App
    import Mesh
    import numpy as np

    points, facets = mesh.Topology
    p = np.array([(v.x, v.y, v.z) for v in points], dtype=float).reshape(-1, 3)
    f = np.array(facets, dtype=np.int64).reshape(-1, 3)
    good = np.isfinite(p).all(axis=1) & (np.abs(p) < 1e30).all(axis=1)
    keep = good[f].all(axis=1)
    gone = int(len(f) - np.count_nonzero(keep))
    if gone == len(f):
        raise InsertError(tr("The file holds no usable triangles: their corners are not numbers."))
    used, back = np.unique(f[keep], return_inverse=True)
    _read_note(
        trn("{n} triangle with corners that are not numbers was left out.", "{n} triangles with corners that are not numbers were left out.", gone)
    )
    return Mesh.Mesh((
        [App.Vector(*q) for q in p[used].tolist()],
        [tuple(t) for t in back.reshape(-1, 3).tolist()],
    ))


def mesh_file_unit(path):
    """The Unit Type a mesh file names itself, or None. FBX and USD say it. A 3MF says its unit (`<model
    unit="inch">`, millimetre when it says none); STL and OBJ say nothing. FreeCAD reads the
    numbers as they are, so Insert Mesh starts at the unit the file names: a 3MF exported in
    inches came back 25.4 times too small (files bug hunt, 2026-12-18)."""
    ext = os.path.splitext(path or "")[1].lower()
    if ext not in OWN_READERS:
        return None
    try:
        known = facts_of_3mf(path)
        if known is None and ext != ".3mf":
            _read_scene(path, ext)
            known = facts_of_3mf(path)
        if known is not None:
            return known["file_unit"] if known["file_unit"] in UNIT_NAMES else None
        import zipfile

        from . import export_report_core

        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if name.lower().endswith(".model"):
                    text = archive.read(name).decode("utf-8", "replace")
                    unit = export_report_core.three_mf_facts(text)["file_unit"]
                    return unit if unit in UNIT_NAMES else None
    except Exception:
        return None
    return None


def mesh_bounds(mesh):
    box = mesh.BoundBox
    return ((box.XMin, box.YMin, box.ZMin), (box.XMax, box.YMax, box.ZMax))


def kernel_copy(obj):
    """The triangles of a mesh body without its placement. FreeCAD hands out a mesh body's
    Mesh with the body's Placement baked in (its points, bounds and Topology are all moved),
    so the triangles as stored are read from a copy put back at the origin."""
    import FreeCAD as App

    mesh = obj.Mesh.copy()
    mesh.Placement = App.Placement()
    return mesh


def placed_bounds(obj, rotation_only=False):
    """Bounds of a mesh body as it stands; rotation_only: turned but not moved (what Center
    and Move to Ground need to work out the position)."""
    import FreeCAD as App

    mesh = kernel_copy(obj)
    placement = obj.Placement
    if rotation_only:
        placement = App.Placement(App.Vector(), placement.Rotation)
    mesh.transform(placement.toMatrix())
    return mesh_bounds(mesh)


def mesh_info(mesh, obj=None, then=None):
    """What the dialog says about a mesh: triangles, points, watertight, size. Of a big mesh
    body `obj` the watertight part is None until it is known; `then` is called when it is."""
    from . import mesh as mesh_mod

    (x0, y0, z0), (x1, y1, z1) = mesh_bounds(mesh)
    if obj is not None and mesh.CountFacets >= mesh_mod.NOTE_BIG:
        solid = mesh_mod.watertight(obj, then)
    else:
        solid = bool(mesh.isSolid())
    return {
        "facets": mesh.CountFacets,
        "points": mesh.CountPoints,
        "solid": solid,
        "size": (x1 - x0, y1 - y0, z1 - z0),
    }


# mm: a mesh smaller or bigger than this was most likely made in another unit
ODD_SIZES = (1.0, 5000.0)


def size_hint(size):
    """What the Insert Mesh dialog says of a mesh so small or so big (mm) that its file most
    likely counts in another unit (an STL does not say which), else ""."""
    longest = max(size)
    if 0 < longest < ODD_SIZES[0]:
        return tr("That is very small: if it should be bigger, choose another Unit Type.")
    if longest > ODD_SIZES[1]:
        return tr("That is very big: if it should be smaller, choose another Unit Type.")
    return ""


def where_it_is(obj):
    """" It is 60 x 40 x 35 mm." for the AI's import answer, with size_hint's words and how far
    from the origin a scan sits (scanners count from their own zero)."""
    lo, hi = placed_bounds(obj)
    size = [b - a for a, b in zip(lo, hi)]
    # no-tr: begin (the AI's answer)
    text = " It is %s mm." % " x ".join("%.4g" % s for s in size)
    if size_hint(size):
        text += " " + size_hint(size).replace("choose another Unit Type", "import it with another unit")
    away = max(max(abs(a), abs(b)) for a, b in zip(lo, hi))
    if away > 10.0 * max(size):
        text += " It sits far from the origin, about (%s): mesh_modify kind move with center: true brings it back." % ", ".join(
            "%.5g" % ((a + b) / 2.0) for a, b in zip(lo, hi)
        )
    # no-tr: end
    return text


def transformed_mesh(mesh, scale=1.0, flip=False):
    """A copy of the mesh in design units (scaled) and Z-up (flipped) as asked."""
    copy = mesh.copy()
    if flip:
        copy.transform(flip_up_matrix())
    if abs(scale - 1.0) > 1e-12:
        copy.transform(scale_matrix(scale))
    return copy


def _mesh_props(obj):
    bodies.add_prop(obj, "App::PropertyString", "SourceFile", "Insert", "The file it came from")  # no-tr
    bodies.add_prop(obj, "App::PropertyString", "UnitType", "Insert", "The file's unit type")  # no-tr
    bodies.add_prop(obj, "App::PropertyBool", "FlipUp", "Insert", "Y-up file turned Z-up")  # no-tr
    bodies.add_prop(obj, "App::PropertyFloat", "UnitScale", "Insert", "mm per file unit")  # no-tr


def make_mesh_body(doc, mesh, path, unit="Millimeter", flip=False, label=None, component=None):
    """The mesh body of Insert Mesh: a Mesh::Feature holding the file's triangles in design
    units, named after the file. Its Placement is the position / rotation of the dialog.
    `component`: the component it goes into (Fusion: the active one)."""
    scale = unit_scale(unit)
    obj = doc.addObject(MESH_TYPE, "MeshBody")
    obj.Label = label or _mesh_label(doc, path)
    if component is not None:
        component.addObject(obj)
    obj.Mesh = transformed_mesh(mesh, scale, flip)
    bodies.mark(obj, TYPE_MESH)
    _mesh_props(obj)
    obj.SourceFile = path or ""
    obj.UnitType = unit
    obj.FlipUp = bool(flip)
    obj.UnitScale = scale
    try:  # inserted while the timeline is rolled back: it goes in at the history marker
        from . import timeline_ops

        timeline_ops.place_root_step(obj)
    except Exception as exc:
        log("timeline: the mesh body stays at the end (%s)" % exc)
    return obj


def _mesh_label(doc, path):
    base = os.path.splitext(os.path.basename(path or ""))[0] or "Mesh"
    labels = {o.Label for o in doc.Objects}
    label, n = base, 1
    while label in labels:
        n += 1
        label = "%s (%d)" % (base, n)
    return label


def update_mesh_body(obj, unit, flip):
    """Change the Unit Type / Flip Up of an inserted mesh: its triangles are re-scaled and
    turned from what they are (the file is not needed again)."""
    old_scale = float(getattr(obj, "UnitScale", 1.0) or 1.0)
    old_flip = bool(getattr(obj, "FlipUp", False))
    scale = unit_scale(unit)
    changed = abs(scale - old_scale) > 1e-12 or bool(flip) != old_flip
    if not changed:
        return False
    placement = obj.Placement
    mesh = kernel_copy(obj)
    if abs(scale - old_scale) > 1e-12:
        mesh.transform(scale_matrix(scale / old_scale))
    if bool(flip) != old_flip:
        matrix = flip_up_matrix()
        if not flip:
            matrix = matrix.inverse()
        mesh.transform(matrix)
    obj.Mesh = mesh
    obj.Placement = placement  # setting the Mesh resets the body's placement
    obj.UnitType = unit
    obj.FlipUp = bool(flip)
    obj.UnitScale = scale
    return True


def is_mesh_body(obj):
    """A mesh body: an inserted mesh, or the MESH tab's step that holds a body now
    (Mesh::FeaturePython, mesh.py)."""
    try:
        return obj is not None and obj.TypeId in (MESH_TYPE, "Mesh::FeaturePython")
    except Exception:
        return False


def mesh_bodies(doc):
    return [o for o in doc.Objects if is_mesh_body(o)]


# -- Convert Mesh ----------------------------------------------------------------------------
class ConvertStopped(InsertError):
    """The person pressed Cancel or Esc in Convert Mesh's progress window."""

    def __init__(self):
        super().__init__(
            tr("Stopped: nothing was converted. Method Faceted is the quickest, or make the mesh "
            "smaller first (MESH > MODIFY > Reduce).")
        )


_RUN = [None]  # what the running conversion tells how far it is (0..1); returns False to stop


def _tick(fraction):
    if _RUN[0] is not None and _RUN[0](fraction) is False:
        raise ConvertStopped()


def _part(work, start, end, here=False):
    """work(report) of one part of the conversion, which is `start` to `end` of the whole.
    report(0..1) says how far the part is and raises ConvertStopped after Cancel. Plain numbers
    are worked out beside the window, so it keeps answering (mesh_fit.beside); `here`: on the
    window's own thread, for what makes shapes."""
    if _RUN[0] is None:
        return work(lambda _fraction: None)
    from . import mesh_fit, mesh_fit_core

    share = mesh_fit.Share(_RUN[0], start, end)

    def told(report):
        def tell(fraction):
            if report(fraction) is False:
                raise ConvertStopped()

        tell(0.0)
        return work(tell)

    try:
        return told(share) if here else mesh_fit.beside(told, share)
    except mesh_fit_core.Cancelled:
        raise ConvertStopped()


@contextlib.contextmanager
def _within(start, end):
    """What is converted in here is `start` to `end` of the whole."""
    from . import mesh_fit

    whole = _RUN[0]
    if whole is not None:
        _RUN[0] = mesh_fit.Share(whole, start, end)
    try:
        yield
    finally:
        _RUN[0] = whole


def solid_from_mesh(mesh, method="Prismatic", tolerance=None, fit=None):
    """_solid_from_mesh, with one progress window over the whole of it for a big mesh. Cancel
    stops it (ConvertStopped): before, it only stopped the fitting and one flat face per
    triangle was built all the same, which on a big mesh takes as long again."""
    from . import mesh_fit

    if _RUN[0] is not None or mesh is None:
        return _solid_from_mesh(mesh, method, tolerance, fit)
    window = None
    mesh_fit.STATE["cancelled"] = False
    mesh_fit.STATE["last"] = None
    try:
        if mesh_fit.PROGRESS is None:
            window = mesh_fit.window_for(int(mesh.CountFacets))
        _RUN[0] = mesh_fit.PROGRESS or window
        solid = _solid_from_mesh(mesh, method, tolerance, fit)
        _tick(1.0)  # (pressed during FreeCAD's last step, which cannot be stopped)
        return solid
    except ConvertStopped:
        mesh_fit.STATE["cancelled"] = True
        log("Convert Mesh: stopped, nothing converted")
        raise
    finally:
        _RUN[0] = None
        if window is not None:
            window.close()


def _solid_from_mesh(mesh, method="Prismatic", tolerance=None, fit=None):
    """A solid from a watertight mesh (a compound of solids when the mesh is several separate
    parts: _solid_of_parts). Faceted keeps one flat face per triangle; Prismatic
    merges the triangles that lie in one plane into one face and, like Fusion's Prismatic,
    fits true surfaces where the mesh is round (mesh_fit: a hole becomes one cylindrical
    face, a countersink a cone, a dome a sphere, a round fillet a torus; patch 0.1.0-beta.4.5.1).
    fit="only": InsertError at once when a big mesh's faces cannot be fitted.
    fit=False keeps the round areas as thin flat faces (the reading of a mesh for a rebuild,
    recognize_mesh, works on those); None: fit for Prismatic. Organic (Fusion's is a T-spline
    fit, an extension) does what Prismatic does and then fits smooth B-spline surfaces to the
    free-form areas left (mesh_organic_core).

    The flat faces are built from the mesh's own edges (mesh_convert_core, wave 8: 76,000
    triangles in about 11 s instead of 4 min 40 s of sewing); a mesh that way does not close
    into a solid of its volume is sewn as before (_sewn_solid). When the fitting finds no
    round area or cannot make a right solid of it, the flat faces are built."""
    if mesh is None or mesh.CountFacets == 0:
        raise InsertError(tr("The mesh body has no triangles."))
    if mesh.CountFacets > MOST_TRIANGLES:  # (said at once, not after the memory is full)
        raise _TooManyFaces(TOO_MANY_TRIANGLES % format(mesh.CountFacets, ","))
    if method == "Faceted":
        _not_too_many(mesh.CountFacets)
    from . import mesh as mesh_steps

    if not mesh_steps.is_closed(mesh):
        raise InsertError(NOT_WATERTIGHT)
    if tolerance is None:
        tolerance = max(1e-4, 1e-5 * mesh.BoundBox.DiagonalLength)
    mesh = mesh_steps.outward(mesh)
    if mesh_steps.volume(mesh) <= 1e-9 * mesh_steps.size_of(mesh) ** 3:
        raise InsertError(tr("The mesh encloses no space (it is a flat sheet), so it is no solid."))
    original = mesh
    if fit is None:
        fit = method in ("Prismatic", "Organic")
    from . import mesh_fit

    first, hopeless = None, False
    tried = fit and method == "Prismatic" and mesh.CountFacets >= FIT_FIRST and mesh.countComponents() == 1
    if tried:
        first = _fitted_solid(mesh)
        # (next to nothing round in it, or a noisy scan that made no solid: cut apart where it
        # crosses itself it makes none either)
        last = mesh_fit.STATE["last"] or {}
        hopeless = first is None and bool(last.get("hardly_round") or last.get("noise"))
        if first is not None and _crosses_nowhere(first):
            return first
        if first is None and fit == "only":
            raise InsertError(tr("Its faces could not be fitted."))
    mesh, clean = _untangled(mesh)
    mesh = _without_crumbs(original, mesh)
    parted = original if _only_folds(original, mesh) else mesh
    if first is not None and (mesh is original or parted is original):
        return first  # (the mesh cuts itself nowhere, or only where its noise folds over)
    if parted.countComponents() > 1:
        return _solid_of_parts(parted, method, tolerance, fit)
    if fit:
        fitted = None
        if not tried and _only_folds(original, mesh):
            # (a noisy scan's "crossings" are folds of its noise: cut apart they leave
            # slivers the fitting cannot close round, while the fitted faces replace the
            # folds; mesh_fit keeps a solid only when it is valid and of the mesh's volume)
            log("Convert Mesh: the crossings are only folds of the noise; fitting the mesh as it came")
            fitted = _fitted_solid(original, method == "Organic")
        if fitted is None and not hopeless and not (tried and mesh is original):
            fitted = _fitted_solid(mesh, method == "Organic")
        if fitted is not None:
            return fitted
        last = mesh_fit.STATE.get("last") or {}
        if last.pop("rounded", None) is not None:  # (fitted, but its faces cut each other)
            last["why"] = "the fitted faces cut each other"  # no-tr
    try:
        solid = _solid_from_regions(mesh, method != "Faceted", tolerance, 0.9 if fit else 0.1)
    except (ConvertStopped, _TooManyFaces):
        raise
    except Exception as exc:  # (never a wrong body: the old way instead, said in the log)
        solid = None
        clean = False
        log("Convert Mesh: built by sewing (%s)" % exc)
    if solid is None:
        solid = _sewn_solid(mesh, "Faceted" if method == "Faceted" else "Prismatic", tolerance)
    # (faces built one per region of a mesh known not to cut itself cannot cross: the
    # costly check, 8 s at 44,700 triangles, only where that is not known)
    if not clean and not solid.isValid():
        raise InsertError(
            tr("The mesh does not make a valid solid (its faces cross or fold). Repair it first "
            "(MESH tab > Repair, Rebuild).")
        )
    return solid


# triangles: from here a mesh in one piece is fitted before it is searched for places where it cuts
# itself (fitted 2 s, searched 35 s for 16,780 long thin triangles; 10 s for a scan of 170,000)
FIT_FIRST = 3000
FEW_FACES = 300


def _crosses_nowhere(solid):
    """Whether a fitted solid is known not to cut itself: OpenCASCADE's own check of its faces
    against each other, on one of few faces (else False: the mesh is searched as before)."""
    from .bop_check import bop_check

    if len(solid.Faces) > FEW_FACES:
        return False
    try:
        bop_check(solid)
        return True
    except Exception as exc:
        log("Convert Mesh: the fitted solid is checked again (%s)" % str(exc).strip()[:120])
        return False


def scan_note():
    """What Prismatic did with the noisy scan it converted last, or ""."""
    from . import mesh_fit

    if (mesh_fit.STATE.get("last") or {}).get("rounded") is None:
        return ""
    return convert_note()


def convert_note():
    """What to say after Prismatic made something else than expected: of a noisy scan its
    faces with sharp edges; of a free-form body (nothing in it flat or round) facets."""
    from . import mesh_fit

    last = mesh_fit.STATE.get("last") or {}
    rounded = last.get("rounded")
    if rounded is not None:
        said = [tr("The scan's noise (about {size} mm) was cleaned off.", size="%.2g" % (last.get("noise") or 0.0))]
        if rounded.get("radius"):
            said.append(
                tr(
                    "Its small rounded edges (radius about {radius} mm, {length} mm of them in all) were left "
                    "sharp: put them back with Fillet.",
                    radius="%.2g" % rounded["radius"],
                    length="%.0f" % rounded["length"],
                )
            )
        return tjoin(" ", said)
    if last.get("noise") and last.get("why"):
        return (
            tr("This noisy scan is not made of flat and round faces alone, so the solid has one flat "
            "face per triangle. Method Organic makes smooth faces.")
        )
    if (last.get("free_form") or 0.0) < 0.5:
        return ""
    return (
        tr("This is mostly a free-form body: where nothing flat or round fits, Prismatic makes one "
        "flat face per triangle. Method Organic makes smooth faces.")
    )


NOT_WATERTIGHT = (
    tr("The mesh is not watertight (it has holes or loose triangles), so it cannot become a "
    "solid. Repair the mesh first (MESH tab > Repair).")
)


def _solid_of_parts(mesh, method, tolerance, fit):
    """A mesh of several shells: each separate part a solid of its own, with the shells inside
    it that face in as its hollows. (All the faces in one shell made an invalid solid: two
    cubes in one STL.)"""
    import Part

    from . import mesh as mesh_steps

    solids, done = [], 0
    for outer, hollows in mesh_steps.lumps(mesh):
        before = done / mesh.CountFacets
        done += outer.CountFacets + sum(hollow.CountFacets for hollow in hollows)
        with _within(before, min(1.0, done / mesh.CountFacets)):
            solid = _solid_with_hollows(outer, hollows, method, tolerance, fit)
        want = mesh_steps.volume(outer) - sum(mesh_steps.volume(h) for h in hollows)
        if fit and hollows and abs(solid.Volume - want) > 0.01 * want:
            # (one wall fitted round and the other left flat: a thin wall could be cut through)
            solid = _solid_with_hollows(outer, hollows, method, tolerance, False)
        solids += solid.Solids
    if not solids:
        raise InsertError(NOT_WATERTIGHT)
    return solids[0] if len(solids) == 1 else Part.Compound(solids)


def _solid_with_hollows(outer, hollows, method, tolerance, fit):
    """The solid of one part: its outer shell and the shells of its hollows (facing in)."""
    import Part

    solid = solid_from_mesh(outer, method, tolerance, fit=fit)
    if not hollows:
        return solid
    inner = []
    for hollow in hollows:
        hollow = hollow.copy()
        hollow.flipNormals()
        inner.append(solid_from_mesh(hollow, method, tolerance, fit=fit))
    shells = [solid.Solids[0].OuterShell] + [s.Solids[0].OuterShell.reversed() for s in inner]
    made = Part.Solid(Part.Compound(shells))
    want = solid.Volume - sum(s.Volume for s in inner)
    if made.isValid() and abs(made.Volume - want) <= 1e-3 * solid.Volume:
        return made
    return solid.cut(inner)


def _without_crumbs(original, untangled):
    """The untangled mesh without the specks its untangling cut off a mesh in one piece (blisters
    where a scan's noise folds over: a dome came out as itself and 5 specks of 4 faces)."""
    try:
        if untangled is original or original.countComponents() != 1 or untangled.countComponents() < 2:
            return untangled
        parts = sorted(untangled.getSeparateComponents(), key=lambda p: -abs(float(p.Volume)))
        least = 1e-4 * abs(float(parts[0].Volume))
        kept = parts[0]
        for part in parts[1:]:
            if abs(float(part.Volume)) >= least:
                kept.addMesh(part)
        return kept if kept.isSolid() else untangled
    except Exception as exc:
        log("Convert Mesh: specks were not looked for (%s)" % exc)
        return untangled


def _only_folds(original, untangled):
    """Whether untangling changed the mesh only a little (folds of a scan's noise, not two
    bodies pushed into each other): under 0.1 % of its volume and 1 % of its triangles (10 % of
    a mesh in one piece: a fine noisy scan of 12,600 triangles had 2.4 %)."""
    if untangled is original:
        return False
    try:
        before, after = int(original.CountFacets), int(untangled.CountFacets)
        volume = abs(float(original.Volume))
        share = 0.1 if original.countComponents() == 1 else 0.01
        return abs(after - before) <= share * before and abs(abs(float(untangled.Volume)) - volume) <= 1e-3 * volume
    except Exception:
        return False


def _untangled(mesh):
    """A closed mesh that cuts itself (two shells crossing or touching, as an STL of parts
    pushed into each other often is) as the one body it encloses, by the exact mesh
    booleans; the mesh itself when it does not, or when that cannot be worked out. (As a
    solid, crossing faces make an invalid shape.) Returns (mesh, known not to cut itself)."""
    from . import mesh as mesh_steps
    from . import mesh_boolean_core

    try:
        points, facets = mesh_steps._arrays(mesh)
        found = _part(
            lambda report: mesh_boolean_core.untangle(points, facets, report), 0.0, 0.1
        )
    except ConvertStopped:
        raise
    except Exception as exc:
        log("Convert Mesh: crossings not looked for (%s)" % exc)
        return mesh, False
    if found is None:
        return mesh, True
    fixed = mesh_steps.from_topology(*found)
    log(
        "Convert Mesh: the mesh cuts itself; converted as the body it encloses "
        "(%d -> %d triangles)" % (mesh.CountFacets, fixed.CountFacets)
    )
    return fixed, True


def _fitted_solid(mesh, organic=False):
    """Prismatic's round areas fitted (mesh_fit.solid), or None: then the flat faces. Never
    raises: a failed or cancelled fitting is said in the log."""
    from . import mesh_fit, mesh_fit_core

    try:
        progress = mesh_fit.Share(_RUN[0], 0.1, 0.9) if _RUN[0] is not None else None
        solid, stats = mesh_fit.solid(mesh, progress=progress, organic=organic)
    except mesh_fit_core.Cancelled:
        raise ConvertStopped()
    except Exception as exc:  # (never a wrong body: the flat faces instead, said in the log)
        log("Convert Mesh: the round areas could not be fitted (%s); flat faces built" % exc)
        return None
    if solid is None and stats.get("why") not in (None, "no round area found"):
        log("Convert Mesh: round areas not fitted (%s); flat faces built" % stats["why"])
    return solid


class _NotFlat(ValueError):
    """Regions OpenCASCADE finds not flat enough for one flat face: `facets`, their
    triangles."""

    def __init__(self, facets):
        super().__init__("%d triangles in regions that are not flat enough" % len(facets))  # no-tr
        self.facets = facets


MOST_TRIANGLES = 1000000  # of a mesh: this many take 2 GB and minutes before a face is made
TOO_MANY_TRIANGLES = (
    tr("The mesh has %s triangles, too many to convert. Give it fewer first (MESH tab > Reduce or "
    "Remesh), then convert it.")
)
MOST_FLAT = 150000  # flat faces of one solid: 100,000 take 4 GB of memory and minutes to show
TOO_MANY_FACES = (
    tr("The solid would have %s flat faces, too many to work with. Give the mesh fewer faces first "
    "(MESH tab > Reduce or Remesh), then convert it.")
)


def _not_too_many(count):
    if count > MOST_FLAT:
        raise _TooManyFaces(TOO_MANY_FACES % format(count, ","))


class _TooManyFaces(InsertError):
    pass


def _solid_from_regions(mesh, prismatic, tolerance, start=0.1):
    """The solid of mesh_convert_core.faces: one OpenCASCADE vertex per mesh point and one
    edge per outline edge, shared by the two faces on it, so the shell is closed as built.
    Raises when it is not (the caller sews instead). Regions that are flat within the tolerance
    but not flat enough for OpenCASCADE stay triangles (one such region of a fine ball sent the
    whole mesh to the sewing: 26 s for 19,800 triangles); the faces already made are used again
    then (three rounds of 100,000: 113 s). `start`: how far the conversion is by now."""
    from . import mesh as mesh_steps
    from . import mesh_convert_core

    points, facets = mesh_steps._arrays(mesh)
    if not mesh_convert_core.closed_two_manifold(facets):
        raise ValueError("the mesh is not a closed two-manifold")  # no-tr
    points = list(map(tuple, points.tolist()))
    facets = list(map(tuple, facets.tolist()))
    apart, made = set(), _Made(points)
    middle = start + 0.25 * (0.98 - start)  # finding the flat faces | making them
    for _ in range(8):
        found, stats = _part(
            lambda _report: mesh_convert_core.faces(points, facets, prismatic, tolerance, apart),
            start,
            middle,
        )
        _not_too_many(len(found))
        try:
            return _part(
                lambda report: _solid_of_faces(mesh, made, found, stats, report),
                middle,
                0.98,
                here=True,
            )
        except _NotFlat as exc:
            apart |= exc.facets
    raise ValueError("the regions are not flat enough")  # no-tr


REPORT_EVERY = 250  # faces built between two looks at the progress window


class _Made:
    """The OpenCASCADE vertices, edges and flat faces made so far, each once."""

    def __init__(self, points):
        self.points = points
        self.vertices, self.edges, self.faces = {}, {}, {}

    def vertex(self, i):
        import FreeCAD as App
        import Part

        v = self.vertices.get(i)
        if v is None:
            v = self.vertices[i] = Part.Vertex(App.Vector(*self.points[i]))
        return v

    def edge(self, a, b):
        """The edge from point a to point b: made once, run the other way by the other face."""
        import Part

        key = (a, b) if a < b else (b, a)
        e = self.edges.get(key)
        if e is None:
            e = self.edges[key] = Part.Edge(self.vertex(key[0]), self.vertex(key[1]))
        return e if a < b else e.reversed()

    def face(self, loops, normal):
        """The flat face inside the first of `loops`, the others its holes. Raises when they are
        not flat enough."""
        import FreeCAD as App
        import Part

        key = tuple(map(tuple, loops))
        face = self.faces.get(key)
        if face is not None:
            return face
        wires = [
            Part.Wire([self.edge(a, b) for a, b in zip(loop, loop[1:] + loop[:1])])
            for loop in loops
        ]
        if len(wires) == 1:
            face = Part.Face(wires[0])
            u0, u1, v0, v1 = face.ParameterRange
            if face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).dot(App.Vector(*normal)) < 0:
                face.reverse()
        else:
            # one flat region: its outer loop and the holes in it, wound as seen from outside
            # (outer counter-clockwise about the outward normal, holes clockwise), on a plane
            # facing out: no search for which loop lies in which (a face maker's is slow)
            plane = Part.Plane(App.Vector(*self.points[loops[0][0]]), App.Vector(*normal))
            face = Part.Face(plane, wires[0])
            face = face.cutHoles(wires[1:]) or face
        self.faces[key] = face
        return face


def _solid_of_faces(mesh, kept, found, stats, report):
    """_solid_from_regions' OpenCASCADE part."""
    import Part

    made = []
    not_flat = set()
    for n, ((loops, normal), members) in enumerate(zip(found, stats["members"])):
        if n % REPORT_EVERY == 0:
            report(n / len(found))
        try:
            made.append(kept.face(loops, normal))
        except Exception:
            if len(loops) > 1 or len(members) < 2:
                raise
            not_flat.update(members)
    if not_flat:
        raise _NotFlat(not_flat)
    report(1.0)  # (from here on OpenCASCADE works on the whole solid at once: no Cancel)
    if all(len(loops) == 1 for loops, _normal in found):
        shells = [Part.Shell(made)]
    else:
        # (Part.Shell takes minutes on a flat face with hundreds of holes: 90 s for a plate
        # face with 601. Sewing faces that already share their edges only finds them shared:
        # 5 s for the whole 94,000-triangle plate.)
        joined = Part.Compound(made)
        joined.sewShape()
        shells = joined.Shells
    if len(shells) != 1 or not shells[0].isClosed() or len(shells[0].Faces) != len(made):
        raise ValueError("the faces do not close into one shell")  # no-tr
    from . import mesh as mesh_steps
    from .shell_solid import solid_of

    solid = solid_of(shells[0])

    volume = mesh_steps.volume(mesh)  # (right far from the origin too)
    if volume > 0 and abs(solid.Volume - volume) > 0.005 * volume + 1e-9:
        raise ValueError("volume %.6g instead of the mesh's %.6g" % (solid.Volume, volume))  # no-tr
    return solid


def _sewn_solid(mesh, method, tolerance):
    """The way before wave 8: a face per triangle, sewn, merged (Prismatic)."""
    import Part

    _not_too_many(mesh.CountFacets)
    shape = Part.Shape()
    shape.makeShapeFromMesh(mesh.Topology, tolerance, True)
    if shape.isNull() or not shape.Faces:
        raise InsertError(tr("The triangles could not be sewn into faces."))
    try:
        solid = Part.makeSolid(shape)
    except Exception:
        raise InsertError(NOT_WATERTIGHT)
    if solid.isNull() or not solid.Solids:
        raise InsertError(tr("The mesh does not close into a solid."))
    if solid.Volume < 0:
        solid.reverse()
    if method == "Prismatic":
        try:
            merged = merge_faces.refined(solid)
            if not merged.isNull() and merged.Solids:
                solid = merged
        except Exception as exc:
            warn("Convert Mesh: faces could not be merged (%s); kept faceted" % exc)
    return solid


class ConvertMeshFeature:
    """Saved in files as "fission180.insert.ConvertMeshFeature": keep the name and properties."""

    def __init__(self, obj):
        obj.Proxy = self
        self.ensure_properties(obj, new=True)

    @staticmethod
    def ensure_properties(obj, new=False):
        def add(kind, name, doc):
            if name not in obj.PropertiesList:
                obj.addProperty(kind, name, "ConvertMesh", doc)
                return True
            return False

        # no-tr: begin (the properties' descriptions, kept in the design)
        add("App::PropertyLink", "Source", "The mesh body it converts")
        if add(
            "App::PropertyEnumeration",
            "Method",
            "Faceted; Prismatic (flat faces merged, round areas fitted); Organic (and free-form "
            "areas smooth surfaces)",
        ):
            obj.Method = METHODS
            obj.Method = "Prismatic"
        else:
            try:  # (a step saved before Organic was offered)
                if list(obj.getEnumerationsOfProperty("Method")) != METHODS:
                    kept = obj.Method
                    obj.Method = METHODS
                    obj.Method = kept
            except Exception:
                pass
        if add("App::PropertyBool", "Parametric", "Follows the mesh body; off: a base feature"):
            obj.Parametric = True
        add("App::PropertyFloat", "Tolerance", "Sewing tolerance (0: from the mesh size)")
        if add(
            "App::PropertyBool",
            "FitRound",
            "Prismatic: round areas fitted with true surfaces (off in designs converted before "
            "0.1.0-beta.4.5.1, so their faces and the steps that use them stay as they were)",
        ):
            obj.FitRound = bool(new)
        # no-tr: end
        bodies.mark(obj, TYPE_CONVERT)

    def onDocumentRestored(self, obj):
        self.ensure_properties(obj)

    def execute(self, obj):
        try:
            self._build(obj)
        except Exception:
            bodies.pass_through(obj)
            raise

    def _build(self, obj):
        source = obj.Source
        if not obj.Parametric and not obj.Shape.isNull() and obj.Shape.Solids:
            return  # a base feature: made once, never rebuilt from the mesh
        if source is None or not is_mesh_body(source):
            raise InsertError(tr("Its mesh body is gone (deleted?). Edit the step and pick one."))
        tolerance = float(obj.Tolerance) or None
        fit = obj.Method == "Organic" or (
            obj.Method == "Prismatic" and bool(getattr(obj, "FitRound", True))
        )
        solid = solid_from_mesh(kernel_copy(source), obj.Method, tolerance, fit=fit)
        from . import mesh as mesh_steps

        solid.Placement = mesh_steps.global_placement(source).multiply(solid.Placement)
        body = bodies.body_of(obj)
        if body is not None and not (
            solid.Placement.isIdentity() and body.getGlobalPlacement().isIdentity()
        ):  # (else as it is: the copy of 100,000 faces took 13 s)
            solid = bodies.to_local(solid, body)
        obj.Shape = solid

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def convert_mesh(mesh_obj, method="Prismatic", parametric=True, label=None):
    """Convert Mesh: a new body whose first step builds a solid from the mesh body. Returns
    (body, step). The mesh body is hidden, as the solid takes its place in the view."""
    doc = mesh_obj.Document
    # (in the mesh body's own component)
    body = bodies.new_body(doc, label=label or mesh_obj.Label + " (solid)", like=mesh_obj)  # no-tr
    step = bodies.insert_after_tip(body, CONVERT_TYPE, "ConvertMesh")
    ConvertMeshFeature(step)
    step.Source = mesh_obj
    step.Method = method
    step.Parametric = bool(parametric)
    _attach_step_view(step)
    return body, step


def _attach_step_view(obj):
    try:
        import FreeCAD as App

        if not App.GuiUp:
            return
        from .bodies_gui import StepViewProvider

        StepViewProvider(obj.ViewObject)
    except Exception:
        pass


def convert_steps(doc):
    return [o for o in doc.Objects if bodies.kind(o) == TYPE_CONVERT]


# -- STEP ------------------------------------------------------------------------------------
# STEP and IGES files come in with their structure (components, copies): step_import.py.
# What is kept here is shared with it: the part colours and the labels.
def _view_colours(obj):
    """[(r, g, b)] per face of an object's view (empty headless)."""
    try:
        vobj = obj.ViewObject
        if vobj is None or "ShapeAppearance" not in vobj.PropertiesList:
            return []
        return [tuple(float(c) for c in m.DiffuseColor[:3]) for m in vobj.ShapeAppearance]
    except Exception:
        return []


def _unique_label(doc, label, taken):
    labels = {o.Label for o in doc.Objects} | taken
    base, n = label, 1
    while label in labels:
        n += 1
        label = "%s (%d)" % (base, n)
    taken.add(label)
    return label


def insert_step(doc, path, parent=None):
    """Insert STEP: the file as one component with its structure (step_import). Returns the
    bodies made."""
    from . import exchange_core, step_import

    if not path or not os.path.isfile(path):
        raise InsertError(tr("The file was not found: {file}", file=(path or tr("(no file)"))))
    try:
        made = step_import.import_file(doc, path, exchange_core.INSERT, parent)
    except exchange_core.ExchangeError as exc:
        raise InsertError(str(exc))
    return made.bodies


def _remove_quietly(doc, obj):
    try:
        if doc.getObject(obj.Name) is not None:
            doc.removeObject(obj.Name)
    except Exception:
        pass


def _colour_body(body, colours):
    """The STEP part's colours as a Fission 180 Appearance (saved, undone, kept by later steps)."""
    if not colours:
        return
    try:
        from . import appearance

        tip = body.Tip
        distinct = {tuple(round(c, 3) for c in col) for col in colours}
        if len(distinct) == 1 or tip is None or len(colours) != len(tip.Shape.Faces):
            appearance.set_body(body, appearance.custom(colours[0]))
            return
        # Per-face colours: the most used colour for the body, the others on their faces.
        counts = {}
        for col in colours:
            key = tuple(round(c, 3) for c in col)
            counts[key] = counts.get(key, 0) + 1
        main = max(counts, key=counts.get)
        appearance.set_body(body, appearance.custom(main))
        for key in counts:
            if key == main:
                continue
            names = [
                "Face%d" % (i + 1)
                for i, col in enumerate(colours)
                if tuple(round(c, 3) for c in col) == key
            ]
            appearance.set_faces(body, tip, names, appearance.custom(key))
    except Exception as exc:
        warn("Insert STEP: colours not kept (%s)" % exc)


# -- SVG / DXF into a sketch -----------------------------------------------------------------
def _temp_document():
    """A hidden throw-away document for FreeCAD's importers. Returns (document, the name
    of the design that was active): making a document makes it the active one, and
    closing it leaves FreeCAD's active document pointing at the closed one in the GUI."""
    import FreeCAD as App

    design = App.ActiveDocument
    active = design.Name if design is not None else None
    scratch = App.newDocument("Fission180Import", "import", True, True)
    same_units(scratch, design)
    return scratch, active


def same_units(scratch, design):
    """A throw-away document takes the design's units as it is made. FreeCAD shows every
    length in the units of the document it last touched: a hidden document left in
    millimetres set an inch design's dialogs back to mm (book parity report, bug 2; the
    design's own units are held by design_units either way)."""
    try:
        if design is not None and scratch is not None:
            from . import design_units

            design_units.same_units(scratch, design)
    except Exception:
        pass
    try:  # (what restore_active_document compares with, see there)
        import FreeCAD as App

        _STEPS_BEFORE.append(App.getActiveTransaction())
    except Exception:
        pass


_STEPS_BEFORE = []  # the open undo step when each throw-away document was made (a stack)


def _close_scratch_step():
    """FreeCAD's importers and exporters open undo steps of their own in the throw-away
    document (importDXF: "DXF Post-processing") and leave them the application's open step
    when that document is closed: the person's next change, in their design, was then filed
    under that name and joined whatever came after (found by the test harness's undo check
    on every DXF export, wave 7). A step that was not open before the throw-away document
    was made, and still is after it is closed, is closed here; a dialog's own step, open
    before, is left alone."""
    if not _STEPS_BEFORE:
        return
    before = _STEPS_BEFORE.pop()
    try:
        import FreeCAD as App

        now = App.getActiveTransaction()
        if now and not before:
            App.closeActiveTransaction(True)
            log("closed the undo step a throw-away document left open (%s)" % now[0])
    except Exception as exc:
        warn("the throw-away document's undo step: %s" % exc)


def _close_temp(doc, active):
    import FreeCAD as App

    try:
        App.closeDocument(doc.Name)
    except Exception:
        pass
    restore_active_document(active)


def restore_active_document(name):
    """Make the design `name` the active document again (after a throw-away document)."""
    import FreeCAD as App

    _close_scratch_step()
    if not name or name not in App.listDocuments():
        return
    try:
        App.setActiveDocument(name)
    except Exception as exc:
        warn("active design not restored: %s" % exc)
    if App.GuiUp:
        try:
            import FreeCADGui as Gui

            gdoc = Gui.getDocument(name)
            if gdoc is not None and gdoc.ActiveView is not None:
                Gui.getMainWindow().setActiveWindow(gdoc.ActiveView)
        except Exception:
            pass


class _svg_question_off:
    """FreeCAD's SVG importer asks, in a box of its own, whether a file "not produced by
    Inkscape" counts 96 or 90 pixels per inch (book parity report: white text on white).
    Fusion asks nothing: 96 per inch, the SVG standard's (and what this module's docs
    promise). While the importer runs, the box it would show answers Yes without showing."""

    class _Box:
        Yes, No = 1, 0

        def __init__(self, *_args, **_kwargs):
            pass

        def __getattr__(self, _name):  # setText, setInformativeText, setStandardButtons...
            return lambda *_args, **_kwargs: None

        def exec_(self):
            return self.Yes

        exec = exec_

    def __init__(self, module):
        self.module = module
        self.was = None

    def __enter__(self):
        real = getattr(self.module, "QtWidgets", None)
        if real is None:
            return self
        self.was = real
        box = self._Box

        class _Widgets:
            QMessageBox = box

            def __getattr__(self, name):
                return getattr(real, name)

        self.module.QtWidgets = _Widgets()
        return self

    def __exit__(self, *exc):
        if self.was is not None:
            self.module.QtWidgets = self.was
        return False


class _dxf_dialog_off:
    """FreeCAD's DXF importer shows its own import dialog in the GUI: Fission 180's dialog has
    the choices (units, layers), so FreeCAD's is kept off for the import and the user's own
    setting is put back afterwards."""

    GROUP = "User parameter:BaseApp/Preferences/Mod/Draft"  # no-tr
    KEY = "dxfShowDialog"

    def __enter__(self):
        import FreeCAD as App

        self.grp = App.ParamGet(self.GROUP)
        contents = self.grp.GetContents() or []
        self.had = any(entry[1] == self.KEY for entry in contents)
        self.was = self.grp.GetBool(self.KEY, True)
        self.grp.SetBool(self.KEY, False)
        return self

    def __exit__(self, *exc):
        try:
            if self.had:
                self.grp.SetBool(self.KEY, self.was)
            else:
                self.grp.RemBool(self.KEY)
        except Exception:
            pass
        return False


def _layer_of(obj, layers):
    for layer, members in layers.items():
        if obj.Name in members:
            return layer
    return None


_SVG_ROOT = re.compile(rb"<(?:[\w-]+:)?svg\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>")
_SVG_SIZE = re.compile(rb"\s(width|height)\s*=\s*(\"[^\"]*\"|'[^']*')")


def _svg_without_percent(path):
    """The bytes of an SVG whose width or height is "100%" (most made for the web) without the
    two: its numbers are pixels then, 96 to the inch. FreeCAD took a percent for 100 mm, and a
    30 mm logo came in 9 metres wide. None: nothing to change."""
    with open(path, "rb") as handle:
        data = handle.read()
    root = _SVG_ROOT.search(data)
    if root is None:
        return None
    sizes = [v[1:-1].strip() for _name, v in _SVG_SIZE.findall(root.group(0))]
    if not any(v.endswith(b"%") for v in sizes):
        return None
    return data[: root.start()] + _SVG_SIZE.sub(b"", root.group(0)) + data[root.end() :]


def _svg_ready(path):
    """The bytes to read instead of the file at `path` (svg_tidy: what FreeCAD's reader gets
    wrong put right), None when it is fine as it is."""
    from . import svg_tidy

    fixed = _svg_without_percent(path)
    try:
        if fixed is None:
            with open(path, "rb") as handle:
                data = handle.read()
        else:
            data = fixed
        return svg_tidy.tidy(data) or fixed
    except Exception as exc:  # (a damaged file: the reader says so, or reads what it can)
        warn("Insert SVG: read as it is (%s)" % exc)
        return fixed


class _svg_centimetres:
    """FreeCAD's SVG reader counts a length in cm (a rectangle's width="2cm") a hundred times too
    small: it is given in mm while the file is read."""

    def __init__(self, module):
        self.module = module
        self.was = getattr(module, "getsize", None)

    def __enter__(self):
        was = self.was
        if was is None:
            return self

        def getsize(length, mode="discard", base=1):
            if isinstance(length, str) and mode.startswith("css"):
                match = re.fullmatch(r"\s*([-+0-9.eE]+)\s*cm\s*", length)
                if match:
                    length = "%rmm" % (float(match.group(1)) * 10.0)
            return was(length, mode, base)

        self.module.getsize = getsize
        return self

    def __exit__(self, *exc):
        if self.was is not None:
            self.module.getsize = self.was
        return False


def _read_curves_file(path, ext, doc):
    """FreeCAD's importer on the file (a DXF's facts, None for an SVG)."""
    if ext == ".svg":
        import importSVG

        folder = None
        try:
            fixed = _svg_ready(path)
            if fixed is not None:
                folder = tempfile.mkdtemp(prefix="fission180-svg-")
                path = os.path.join(folder, "drawing.svg")
                with open(path, "wb") as handle:
                    handle.write(fixed)
            with _svg_question_off(importSVG), _svg_centimetres(importSVG):
                importSVG.insert(path, doc.Name)
        finally:
            if folder is not None:
                shutil.rmtree(folder, ignore_errors=True)
        return None
    import importDXF

    with _dxf_dialog_off(), _tidied(path) as ready:
        return _insert_dxf(importDXF, ready, doc.Name)


@contextlib.contextmanager
def _tidied(path):
    """The file to read: `path`, or a copy with what FreeCAD's reader gets wrong put right
    (dxf_tidy: parts of ellipses, mirrored arcs, blocks), removed again afterwards."""
    from . import dxf_tidy

    copy = None
    try:
        # (latin-1: every byte comes back as it was, whatever letters the file is in)
        with open(path, "r", encoding="latin-1") as handle:
            text = dxf_tidy.tidy(handle.read())
        if text is not None:
            number, copy = tempfile.mkstemp(suffix=".dxf")
            with os.fdopen(number, "w", encoding="latin-1") as handle:
                handle.write(text)
    except Exception as exc:
        warn("Insert DXF: read as it is (%s)" % exc)
        if copy is not None:
            _forget_file(copy)
            copy = None
    try:
        yield copy or path
    finally:
        if copy is not None:
            _forget_file(copy)


def _forget_file(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _block_definitions(doc):
    """The names of the objects that only say what a DXF's blocks look like. FreeCAD keeps them
    in a hidden group; they came in as curves of their own, twice, beside the blocks placed."""
    names = set()
    for group in doc.Objects:
        if group.Name.startswith("_BlockDefinitions"):
            for block in group.Group:
                names.add(block.Name)
                names.update(o.Name for o in block.OutListRecursive)
    return names


def read_curves(path, notes=None):
    """[(layer name, [edges])] of an SVG or DXF file, read with FreeCAD's importers into a
    throw-away document. The edges lie in the XY plane, in mm (the importers scale the
    file's units; SVG px count 96 per inch, as FreeCAD reads them). `notes` (a dict): filled
    with what the file had that does not come in (export_report_core.curve_items: entities
    FreeCAD cannot read, texts and dimensions, points, pictures, curves not flat)."""
    if not path or not os.path.isfile(path):
        raise InsertError(tr("The file was not found: {file}", file=(path or tr("(no file)"))))
    path = _dxf_of(path)
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".svg", ".dxf"):
        raise InsertError(tr("Choose an SVG, DXF or DWG file."))
    if ext == ".dxf":
        found = _read_dxf(path, notes)
        if found is not None:
            return found
    doc, active = _temp_document()
    try:
        try:
            stats = _read_curves_file(path, ext, doc)
        except InsertError:
            raise
        except Exception as exc:  # ("unclosed token: line 2, column 2": no words for a person)
            log("insert: %s: %r" % (path, exc))
            raise InsertError(
                tr("The file could not be read: it is damaged, cut off or no {ext} file.", ext=ext[1:].upper())
            )
        if ext == ".svg":
            if notes is not None:
                _svg_notes(path, notes)
        else:
            if notes is not None:
                from . import export_report_core

                notes.update(export_report_core.dxf_facts(stats))
        doc.recompute()
        layers = {}
        for obj in doc.Objects:
            if obj.TypeId == "App::FeaturePython" and "Group" in obj.PropertiesList:
                try:
                    members = {m.Name for m in obj.Group}
                except Exception:
                    members = set()
                if members:
                    layers[obj.Label] = members
        found = {}
        order = []
        blocks = _block_definitions(doc) if ext == ".dxf" else ()
        for obj in doc.Objects:
            if obj.Name in blocks:
                continue
            shape = getattr(obj, "Shape", None)
            if shape is None or shape.isNull() or not shape.Edges:
                continue
            if obj.TypeId == "App::FeaturePython" and "Group" in obj.PropertiesList:
                continue  # a layer (its shape is the compound of its members)
            layer = _layer_of(obj, layers) or ("Layer 0" if ext == ".dxf" else "SVG")
            if layer not in found:
                found[layer] = []
                order.append(layer)
            # shape.Edges already carry the shape's own placement (a translated circle
            # moved twice when it was put on again: found by the SVG scenario)
            for edge in shape.Edges:
                found[layer].append(edge.copy())
                if notes is not None and edge.BoundBox.ZLength > 1e-6:
                    notes["flattened"] = notes.get("flattened", 0) + 1
        return [(layer, found[layer]) for layer in order if found[layer]]
    finally:
        _close_temp(doc, active)


def _read_dxf(path, notes=None):
    """read_curves() of a DXF by Fission 180's own reader (dxf_read_core says why); None when it
    cannot make sense of the file: FreeCAD's reader tries."""
    from . import dxf_read_core as core
    from . import export_report_core

    try:
        with open(path, "rb") as handle:
            drawing = core.read(handle.read())
        scale = dxf_file_unit(path) or 1.0
        found, flattened = {}, 0
        for layer, curve in drawing.curves:
            edge = _dxf_edge(curve, scale)
            if edge is None:
                continue
            found.setdefault(layer, []).append(edge)
            if edge.BoundBox.ZLength > 1e-6:
                flattened += 1
    except Exception as exc:
        log("Insert DXF: %s is read by FreeCAD instead (%s)" % (os.path.basename(path), exc))
        return None
    if notes is not None:
        stats = {"entityCounts": drawing.counts}
        stats["unsupportedFeatures"] = {"'%s'" % k: n for k, n in drawing.unsupported.items()}
        notes.update(export_report_core.dxf_facts(stats))
        if flattened:
            notes["flattened"] = flattened
    return list(found.items())


def _dxf_edge(curve, scale):
    """A curve of dxf_read_core as an edge in mm; None for one without a length."""
    import FreeCAD as App
    import Part

    from . import dxf_read_core as core

    def vec(p):
        return App.Vector(*p) * scale

    kind = curve[0]
    if kind == "line":
        a, b = vec(curve[1]), vec(curve[2])
        return Part.makeLine(a, b) if (a - b).Length > 1e-7 else None
    if kind == "conic":
        _k, centre, u, v, t0, t1 = curve
        long, short, shift = core.main_axes(u, v)
        c, a, b = vec(centre), vec(long), vec(short)
        if b.Length < 1e-7:
            return None
        whole = abs(t1 - t0) >= core.FULL - 1e-9
        if abs(a.Length - b.Length) <= 1e-9 * a.Length:
            u, v = vec(u), vec(v)
            if whole:
                return Part.Circle(c, u.cross(v), a.Length).toShape()
            on = [c + u * math.cos(t) + v * math.sin(t) for t in (t0, (t0 + t1) / 2.0, t1)]
            return Part.Arc(*on).toShape() if (on[0] - on[2]).Length > 1e-7 else None
        ellipse = Part.Ellipse(c + a, c + b, c)
        return (
            ellipse.toShape()
            if whole
            else Part.ArcOfEllipse(ellipse, t0 - shift, t1 - shift).toShape()
        )
    spline = Part.BSplineCurve()
    if kind == "through":
        points = [vec(p) for p in curve[1]]
        points = [p for i, p in enumerate(points) if not i or (p - points[i - 1]).Length > 1e-7]
        if len(points) < 2:
            return None
        if (points[0] - points[-1]).Length <= 1e-7 and len(points) > 3:
            spline.interpolate(points[:-1], PeriodicFlag=True)
        else:
            spline.interpolate(points)
        return spline.toShape()
    _k, degree, knots, poles, weights = curve
    values, times = [], []
    for knot in knots:
        if values and knot - values[-1] <= 1e-9 * max(1.0, abs(knots[-1] - knots[0])):
            times[-1] += 1
        else:
            values.append(knot)
            times.append(1)
    points = [vec(p) for p in poles]
    spline.buildFromPolesMultsKnots(points, times, values, False, degree, weights or [1.0] * len(points))
    # (knots that are not doubled at the ends: the curve is only what lies between these two)
    return spline.toShape(knots[degree], knots[-degree - 1])


def _insert_dxf(importDXF, path, doc_name):
    """FreeCAD's DXF import into `doc_name`; returns the importer's statistics (entity
    counts, entities it cannot read) when FreeCAD gives them (1.1: _import_dxf_file, the
    function insert() itself runs), else None."""
    run = getattr(importDXF, "_import_dxf_file", None)
    if run is not None:
        try:
            result = run(path, doc_name)
            stats = result[1] if isinstance(result, tuple) and len(result) > 1 else None
            return stats if isinstance(stats, dict) else None
        except TypeError:
            pass  # another FreeCAD's signature: the public insert below
    importDXF.insert(path, doc_name)
    return None


def _svg_notes(path, notes):
    try:
        from . import export_report_core

        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            notes.update(export_report_core.svg_facts(handle.read()))
    except Exception as exc:
        log("Insert SVG: the file was not looked into (%s)" % exc)


def curves_bounds(edges):
    """((xmin, ymin), (xmax, ymax)) of edges in the XY plane, or None when there are none."""
    box = None
    for edge in edges:
        try:
            # (a spline's plain box goes round its control points: a circle of an SVG counted
            # 10 % too wide, and the picture's middle was not on the sketch's origin)
            b = edge.optimalBoundingBox(False, False)
        except Exception:
            b = edge.BoundBox
        if box is None:
            box = [b.XMin, b.YMin, b.XMax, b.YMax]
        else:
            box = [
                min(box[0], b.XMin),
                min(box[1], b.YMin),
                max(box[2], b.XMax),
                max(box[3], b.YMax),
            ]
    return ((box[0], box[1]), (box[2], box[3])) if box else None


def plane_matrix(dx=0.0, dy=0.0, angle=0.0, scale=1.0, flip_h=False, flip_v=False):
    """The 2D transform of Fusion's Insert SVG / DXF dialog on the sketch plane: flips about
    the origin's axes, then the scale, then the turn (degrees, counter-clockwise positive on
    the sketch), then the X / Y distance. Returns a FreeCAD Matrix."""
    import FreeCAD as App

    sx = -1.0 if flip_h else 1.0
    sy = -1.0 if flip_v else 1.0
    m = App.Matrix(sx * scale, 0, 0, 0, 0, sy * scale, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
    turn = App.Rotation(App.Vector(0, 0, 1), angle).toMatrix()
    move = App.Matrix()
    move.move(App.Vector(dx, dy, 0))
    return move.multiply(turn.multiply(m))


def plane_transform_point(
    point, dx=0.0, dy=0.0, angle=0.0, scale=1.0, flip_h=False, flip_v=False, origin=(0.0, 0.0)
):
    """plane_matrix applied to an (x, y) point, for tests and the preview maths. `origin`:
    the file's point that lands on the sketch origin (an SVG's middle: Fusion centres the
    image on the sketch origin) and that the flips, scale and turn go about."""
    x, y = point[0] - origin[0], point[1] - origin[1]
    if flip_h:
        x = -x
    if flip_v:
        y = -y
    x, y = x * scale, y * scale
    a = math.radians(angle)
    x, y = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
    return (x + dx, y + dy)


def sketch_geometry(edge):
    """The Sketcher geometry for an edge lying in the XY plane, or None if it has no
    sketchable kind (a straight line, a circle or arc, an ellipse or arc, a spline; the rest
    is turned into a spline)."""
    import Part

    curve = edge.Curve
    kind = curve.TypeId
    closed = edge.isClosed()
    first, last = edge.FirstParameter, edge.LastParameter
    try:
        if kind == "Part::GeomLine":
            a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
            if (a - b).Length < 1e-9:
                return None
            return Part.LineSegment(_flat(a), _flat(b))
        if kind == "Part::GeomCircle":
            circle = Part.Circle(_flat(curve.Center), Part.Circle().Axis, curve.Radius)
            if closed:
                return circle
            return _arc(edge, circle, first, last)
        if kind == "Part::GeomEllipse":
            ellipse = Part.Ellipse(_flat(curve.Center), curve.MajorRadius, curve.MinorRadius)
            along = curve.value(0.0) - curve.Center  # (its long axis)
            ellipse.AngleXU = math.atan2(along.y, along.x)
            if closed:
                return ellipse
            if curve.Axis.z < 0:  # (a mirrored file: it runs the other way round)
                first, last = -last, -first
            return Part.ArcOfEllipse(ellipse, first, last)
        if kind == "Part::GeomBSplineCurve":
            spline = curve.copy()
            if not closed and (
                abs(first - spline.FirstParameter) > 1e-9 or abs(last - spline.LastParameter) > 1e-9
            ):
                spline.segment(first, last)
            spline = _flat_spline(spline)
            return spline
        spline = curve.toBSpline(first, last)
        return _flat_spline(spline)
    except Exception as exc:
        warn("Insert: an edge was skipped (%s: %s)" % (kind, exc))
        return None


def _flat(vector):
    import FreeCAD as App

    return App.Vector(vector.x, vector.y, 0.0)


def _arc(edge, circle, first, last):
    import Part

    a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
    mid = edge.valueAt((first + last) / 2.0)
    try:
        return Part.ArcOfCircle(_flat(a), _flat(mid), _flat(b))
    except Exception:
        return Part.ArcOfCircle(circle, first, last)


def _flat_spline(spline):
    import FreeCAD as App

    poles = [App.Vector(p.x, p.y, 0.0) for p in spline.getPoles()]
    if any(abs(p.z) > 1e-9 for p in spline.getPoles()):
        # (with its weights: without them a circle drawn as a spline came in 27 % too long)
        spline.buildFromPolesMultsKnots(
            poles,
            spline.getMultiplicities(),
            spline.getKnots(),
            spline.isPeriodic(),
            spline.Degree,
            spline.getWeights() if spline.isRational() else None,
        )
    return spline


def curves_to_geometry(edges):
    """Sketcher geometry for a file's edges (what can be sketched; the rest is skipped)."""
    out = []
    for edge in edges:
        geo = sketch_geometry(edge)
        if geo is not None:
            out.append(geo)
    return out


def _spline_moved(curve, point):
    poles = [point(p) for p in curve.getPoles()]
    weights = curve.getWeights() if curve.isRational() else None
    moved = curve.copy()
    moved.buildFromPolesMultsKnots(
        poles,
        curve.getMultiplicities(),
        curve.getKnots(),
        curve.isPeriodic(),
        curve.Degree,
        weights,
    )
    return moved


def transformed_geometry(
    geos, dx=0.0, dy=0.0, angle=0.0, scale=1.0, flip_h=False, flip_v=False, origin=(0.0, 0.0)
):
    """Copies of sketch geometry moved by the dialog's values (see plane_matrix), done on the
    geometry itself so a line stays a line and a circle a circle (OpenCASCADE's shape
    transform would turn them all into B-splines). Arcs are rebuilt from three points, so
    a flip keeps them whole; an ellipse arc under a flip becomes a B-spline."""
    import FreeCAD as App
    import Part

    def point(p):
        x, y = plane_transform_point((p.x, p.y), dx, dy, angle, scale, flip_h, flip_v, origin)
        return App.Vector(x, y, 0.0)

    mirrored = bool(flip_h) != bool(flip_v)
    out = []
    for geo in geos:
        kind = geo.TypeId
        try:
            if kind == "Part::GeomLineSegment":
                out.append(Part.LineSegment(point(geo.StartPoint), point(geo.EndPoint)))
            elif kind == "Part::GeomCircle":
                out.append(Part.Circle(point(geo.Center), App.Vector(0, 0, 1), geo.Radius * scale))
            elif kind == "Part::GeomArcOfCircle":
                a, b = geo.StartPoint, geo.EndPoint
                mid = geo.value((geo.FirstParameter + geo.LastParameter) / 2.0)
                out.append(Part.ArcOfCircle(point(a), point(mid), point(b)))
            elif kind == "Part::GeomEllipse" or (kind == "Part::GeomArcOfEllipse" and not mirrored):
                ellipse = geo.Ellipse if kind == "Part::GeomArcOfEllipse" else geo
                centre = ellipse.Center
                major_end = centre + App.Vector(
                    math.cos(ellipse.AngleXU) * ellipse.MajorRadius,
                    math.sin(ellipse.AngleXU) * ellipse.MajorRadius,
                    0,
                )
                new_centre, new_end = point(centre), point(major_end)
                moved = Part.Ellipse(
                    new_centre, ellipse.MajorRadius * scale, ellipse.MinorRadius * scale
                )
                moved.AngleXU = math.atan2(new_end.y - new_centre.y, new_end.x - new_centre.x)
                if kind == "Part::GeomArcOfEllipse":
                    out.append(Part.ArcOfEllipse(moved, geo.FirstParameter, geo.LastParameter))
                else:
                    out.append(moved)
            elif kind == "Part::GeomBSplineCurve":
                out.append(_spline_moved(geo, point))
            elif hasattr(geo, "toBSpline"):
                out.append(_spline_moved(geo.toBSpline(), point))
        except Exception as exc:
            warn("Insert: a curve could not be moved (%s: %s)" % (kind, exc))
    return out


def add_geometry(sketch, geos, fixed=True):
    """Add geometry to a sketch (fixed in place with a Block constraint, as Fusion fixes
    inserted SVG / DXF geometry). Returns the geometry ids added."""
    import Sketcher

    geos = list(geos)
    if not geos:
        return []
    try:  # one call for all of them: the sketch solves once, not once per curve
        ids = list(sketch.addGeometry(geos, False))
    except Exception:
        ids = []
        for geo in geos:
            try:
                ids.append(sketch.addGeometry(geo, False))
            except Exception as exc:
                warn("Insert: a curve could not be added to the sketch (%s)" % exc)
    if fixed and ids:
        try:
            sketch.addConstraint([Sketcher.Constraint("Block", index) for index in ids])
        except Exception as exc:
            warn("Insert: the curves could not be fixed (%s)" % exc)
    return ids


def add_curves(sketch, edges, fixed=True):
    """Edges straight into a sketch (no move): curves_to_geometry + add_geometry."""
    return add_geometry(sketch, curves_to_geometry(edges), fixed)


def remove_geometry(sketch, ids):
    """Take geometry (and its constraints) out of a sketch again (a preview being redone)."""
    if not ids:
        return
    try:
        sketch.delGeometries(sorted(ids))
    except Exception as exc:
        warn("Insert: old preview geometry not removed (%s)" % exc)


def new_sketch(body, target, label=None):
    """A sketch in `body` flat on `target` ((plane, "") or (feature, "FaceN")), without its own
    undo step (the caller's dialog owns one)."""
    import FreeCADGui as Gui

    from . import sketch_ui, timeline_ops

    owner = timeline_ops.body_of(target[0])
    if owner is not None and owner is not body:
        body = owner
        try:
            Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", body)
        except Exception as exc:
            warn("could not activate %s: %s" % (body.Label, exc))
    target = sketch_ui._earliest(target)
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    sketch.AttachmentSupport = [target]
    sketch.MapMode = "FlatFace"
    if label:
        sketch.Label = label
    body.Document.recompute()
    return sketch


# -- canvases --------------------------------------------------------------------------------
def default_canvas_size(pixels, design_extent=None):
    """(width, height) in mm for an image of (w, h) pixels: the longer side as long as the
    design is big (its bounding box's longest side, 1.3 x like the origin squares), or
    CANVAS_EMPTY_SIZE in an empty design; the picture keeps its proportions."""
    w, h = pixels
    if w <= 0 or h <= 0:
        raise InsertError(tr("The image has no size."))
    longest = CANVAS_EMPTY_SIZE
    if design_extent:
        longest = max(20.0, 1.3 * float(design_extent))
    if w >= h:
        return (longest, longest * h / float(w))
    return (longest * w / float(h), longest)


def calibrate_scale(p1, p2, distance):
    """Calibrate: the factor that makes the two picked points `distance` apart."""
    dx, dy, dz = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
    picked = math.sqrt(dx * dx + dy * dy + dz * dz)
    if picked < 1e-9:
        raise InsertError(tr("Click two different points on the image."))
    if distance <= 0:
        raise InsertError(tr("The distance must be more than 0."))
    return distance / picked


def canvas_rotation(plane_rotation, angle=0.0, flip_h=False, flip_v=False):
    """The canvas's rotation: the plane's frame, turned by `angle` about its normal; a flip
    turns the picture over about the plane's Y (horizontal flip) or X (vertical flip) axis,
    which mirrors it as seen from the front (the image plane shows both sides)."""
    import FreeCAD as App

    rot = plane_rotation.multiply(App.Rotation(App.Vector(0, 0, 1), angle))
    if flip_h:
        rot = rot.multiply(App.Rotation(App.Vector(0, 1, 0), 180))
    if flip_v:
        rot = rot.multiply(App.Rotation(App.Vector(1, 0, 0), 180))
    return rot


def canvas_placement(plane_placement, dx=0.0, dy=0.0, angle=0.0, flip_h=False, flip_v=False):
    import FreeCAD as App

    base = plane_placement.Base + plane_placement.Rotation.multVec(App.Vector(dx, dy, 0))
    return App.Placement(base, canvas_rotation(plane_placement.Rotation, angle, flip_h, flip_v))


def plane_frame(target):
    """The placement of a sketch plane target ((plane, "") or (feature, "FaceN")): the
    plane's own frame, or the flat face's frame with its normal pointing out of the part."""
    import FreeCAD as App

    obj, short = target
    if not short:
        return obj.getGlobalPlacement()
    face = obj.Shape.getElement(short).copy()
    try:
        # A step's shape is in its body's coordinates: a body in a moved or turned component
        # put the canvas where the face would be with the component at the origin (insert /
        # export hunt, 2026-12-18); the canvas stands in the design's coordinates.
        parent = obj.getParentGeoFeatureGroup()
        if parent is not None:
            face.transformShape(parent.getGlobalPlacement().toMatrix(), True)
    except Exception as exc:
        warn("canvas: the face's component was not taken into account (%s)" % exc)
    u0, u1, v0, v1 = face.ParameterRange
    normal = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    from . import flat_faces

    # (the wall of a loft or a tapered extrude can be a spline surface, flat as it is: its plane)
    rotation = flat_faces.surface(face).Rotation
    if rotation.multVec(App.Vector(0, 0, 1)).dot(normal) < 0:
        rotation = rotation.multiply(App.Rotation(App.Vector(1, 0, 0), 180))
    return App.Placement(face.CenterOfMass, rotation)


# no-tr: begin (the properties' descriptions, kept in the design)
CANVAS_PROPS = (
    ("App::PropertyFileIncluded", "ImageData", "The image, kept inside the design file"),
    ("App::PropertyInteger", "CanvasOpacity", "0 (clear) .. 100 (solid)"),
    ("App::PropertyBool", "DisplayThrough", "Seen through the bodies in front of it"),
    ("App::PropertyBool", "FlipHorizontal", "Mirrored left-right"),
    ("App::PropertyBool", "FlipVertical", "Mirrored top-bottom"),
    ("App::PropertyFloat", "XDistance", "Along the plane's X"),
    ("App::PropertyFloat", "YDistance", "Along the plane's Y"),
    ("App::PropertyFloat", "ZAngle", "Turned about the plane's normal (degrees)"),
    ("App::PropertyFloat", "ScaleX", "Width factor"),
    ("App::PropertyFloat", "ScaleY", "Height factor"),
    ("App::PropertyFloat", "BaseWidth", "Width at scale 1 (mm)"),
    ("App::PropertyFloat", "BaseHeight", "Height at scale 1 (mm)"),
    ("App::PropertyPlacement", "PlaneFrame", "The plane it sits on"),
    ("App::PropertyInteger", "PixelWidth", "The image's width in pixels"),
    ("App::PropertyInteger", "PixelHeight", "The image's height in pixels"),
)
# no-tr: end


def make_canvas(doc, path, pixels, frame, size, label=None, container=None):
    """A canvas: an image plane on `frame` (a Placement, design coordinates), `size` = (width,
    height) mm at scale 1. The image file is copied into the design (ImageData), so the design
    opens with its canvas on another machine or after the picture was moved. `container`: the
    component the canvas belongs to (Fusion lists canvases in their component's Canvases
    folder and moves them with it): it goes in there, its frame in the component's own
    coordinates."""
    if not path or not os.path.isfile(path):
        raise InsertError(tr("The image was not found: {file}", file=(path or tr("(no file)"))))
    if os.path.splitext(path)[1].lower() not in IMAGE_EXTENSIONS:
        raise InsertError(tr("Choose a PNG, JPEG, BMP, GIF or TIFF image."))
    obj = doc.addObject(CANVAS_TYPE, "Canvas")
    obj.Label = label or _mesh_label(doc, path)
    bodies.mark(obj, TYPE_CANVAS)
    bodies.hide_from_timeline(obj)  # Fusion keeps canvases out of the timeline
    keeps_copy = _image_kept_in_file(obj)
    for kind, name, text in CANVAS_PROPS:
        if name == "ImageData" and keeps_copy:
            continue  # FreeCAD's own ImageFile already saves the picture inside the design
        bodies.add_prop(obj, kind, name, "Canvas", text)
    if not keeps_copy:
        obj.ImageData = path
    obj.ImageFile = path
    obj.PixelWidth, obj.PixelHeight = int(pixels[0]), int(pixels[1])
    obj.BaseWidth, obj.BaseHeight = float(size[0]), float(size[1])
    obj.ScaleX = obj.ScaleY = 1.0
    obj.CanvasOpacity = 50
    obj.DisplayThrough = True
    if container is not None:
        container.addObject(obj)
        frame = container.getGlobalPlacement().inverse().multiply(frame)
    obj.PlaneFrame = frame
    apply_canvas(obj)
    return obj


def canvas_frame(obj):
    """The plane a canvas sits on, in design coordinates (its PlaneFrame is in its component's
    own coordinates when it belongs to one)."""
    import FreeCAD as App

    frame = App.Placement(obj.PlaneFrame)
    try:
        parent = obj.getParentGeoFeatureGroup()
        if parent is not None:
            return parent.getGlobalPlacement().multiply(frame)
    except Exception as exc:
        warn("canvas: its component's place was not read (%s)" % exc)
    return frame


def _image_kept_in_file(obj):
    """FreeCAD 1.x keeps an image plane's picture inside the design file (ImageFile is a
    PropertyFileIncluded); older FreeCADs kept only the path."""
    try:
        return obj.getTypeIdOfProperty("ImageFile") == "App::PropertyFileIncluded"
    except Exception:
        return False


def canvas_options(obj):
    """The dialog values of a canvas, as a dict."""
    return {
        "opacity": int(obj.CanvasOpacity),
        "display_through": bool(obj.DisplayThrough),
        "flip_h": bool(obj.FlipHorizontal),
        "flip_v": bool(obj.FlipVertical),
        "dx": float(obj.XDistance),
        "dy": float(obj.YDistance),
        "angle": float(obj.ZAngle),
        "scale_x": float(obj.ScaleX),
        "scale_y": float(obj.ScaleY),
    }


def set_canvas_options(obj, **values):
    """Write dialog values (keys as in canvas_options) and lay the image out again."""
    names = {
        "opacity": "CanvasOpacity",
        "display_through": "DisplayThrough",
        "flip_h": "FlipHorizontal",
        "flip_v": "FlipVertical",
        "dx": "XDistance",
        "dy": "YDistance",
        "angle": "ZAngle",
        "scale_x": "ScaleX",
        "scale_y": "ScaleY",
    }
    for key, value in values.items():
        prop = names[key]
        current = getattr(obj, prop)
        if isinstance(current, bool) or prop in (
            "DisplayThrough",
            "FlipHorizontal",
            "FlipVertical",
        ):
            value = bool(value)
        elif prop == "CanvasOpacity":
            value = int(max(0, min(100, value)))
        else:
            value = float(value)
        if current != value:
            setattr(obj, prop, value)
    apply_canvas(obj)


def apply_canvas(obj):
    """XSize / YSize / Placement of the image plane from the canvas's values."""
    width = max(1e-3, float(obj.BaseWidth) * float(obj.ScaleX))
    height = max(1e-3, float(obj.BaseHeight) * float(obj.ScaleY))
    if abs(float(obj.XSize.Value) - width) > 1e-9:
        obj.XSize = width
    if abs(float(obj.YSize.Value) - height) > 1e-9:
        obj.YSize = height
    placement = canvas_placement(
        obj.PlaneFrame,
        float(obj.XDistance),
        float(obj.YDistance),
        float(obj.ZAngle),
        bool(obj.FlipHorizontal),
        bool(obj.FlipVertical),
    )
    if not obj.Placement.isSame(placement, 1e-9):
        obj.Placement = placement


def calibrate_canvas(obj, p1, p2, distance):
    """Scale the canvas so the two picked points (design coordinates) are `distance` apart,
    about its centre. Returns the factor."""
    factor = calibrate_scale(p1, p2, distance)
    obj.ScaleX = float(obj.ScaleX) * factor
    obj.ScaleY = float(obj.ScaleY) * factor
    apply_canvas(obj)
    return factor


def is_canvas(obj):
    try:
        return obj is not None and obj.TypeId == CANVAS_TYPE
    except Exception:
        return False


def canvases(doc):
    return [o for o in doc.Objects if is_canvas(o)]


def restore_canvas_images(doc):
    """A design opened where its image file is not: the copy inside the design is used."""
    fixed = []
    for obj in canvases(doc):
        try:
            if "ImageData" not in obj.PropertiesList:
                continue
            if obj.ImageFile and os.path.isfile(obj.ImageFile):
                continue
            inner = obj.ImageData
            if inner and os.path.isfile(inner):
                obj.ImageFile = inner
                fixed.append(obj.Name)
        except Exception as exc:
            warn("canvas %s: image not restored (%s)" % (obj.Label, exc))
    if fixed:
        log("canvas images taken from the design file: %s" % ", ".join(fixed))
    return fixed


def canvas_point(obj, point):
    """A design point projected onto the canvas's plane (where a click landed on it)."""
    import FreeCAD as App

    placement = obj.getGlobalPlacement()
    normal = placement.Rotation.multVec(App.Vector(0, 0, 1))
    delta = App.Vector(*point) - placement.Base
    return App.Vector(*point) - normal * delta.dot(normal)


def design_extent(doc):
    """The longest side of the box round the design's shown bodies (0 when empty)."""
    box = None
    for body in bodies.list_bodies(doc):
        try:
            if body.Shape.isNull() or not body.Shape.Solids or not bodies.is_shown(body):
                continue
            b = body.Shape.BoundBox
        except Exception:
            continue
        box = b if box is None else box.united(b)
    if box is None:
        return 0.0
    return max(box.XLength, box.YLength, box.ZLength)
