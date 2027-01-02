# SPDX-License-Identifier: LGPL-2.1-or-later
"""Import and export with structure (Fusion's STEP assemblies, IGES, DXF of a sketch), the
decisions without FreeCAD or Qt, so they are unit tested on their own. Spec and sources:
docs/fission180/parity/insert-export.md ("Part 2").

A file's structure is read into plain nodes (step_import.read_tree makes them from what
FreeCAD's STEP reader builds):

    {"name": "Wheel",            the product's name in the file
     "kind": "assembly"|"part",  an assembly holds other nodes, a part holds solids
     "key": "LinkGroup001",      the definition: two occurrences of one part share it
     "link": None|"LinkGroup001" a repeated occurrence: the key of what it repeats
     "pieces": [...],            the part's solids (opaque to this module)
     "children": [...]}          an assembly's nodes

Fusion's rules (Autodesk handout "Fusion 360 Large Model Management": "STEP files retain
component structure and names"; forum: "STEP files imported into Fusion create
components"; the guesses are marked in the parity doc):

- every product becomes a component named after it, nested as in the file; a part's solids
  are its bodies (Body1, Body2 ... in each component, as Fusion numbers bodies);
- an assembly that holds a part of its own name (FreeCAD and Fission 180 write a component's
  bodies so) keeps that part's solids as its own bodies, not one level deeper;
- a part repeated in the file comes in once; the other occurrences are copies of it
  (linked occurrences: "Wheel:1", "Wheel:2");
- File > Open: the file's top product is the design itself (its parts and assemblies are
  the design's components; a single part's solids are bodies of the design);
- Insert into the current design: the whole file is one component named after the file.
"""

import re

from .ecad import files as electronics_files
from .i18n import tfmt, tjoin, tr, trn

ASSEMBLY = "assembly"
PART = "part"

OPEN = "open"
INSERT = "insert"

# File > Open and Insert take these (FreeCAD reads STEP and IGES; SAT: sat_core, flat faces only).
STEP_EXTENSIONS = (".step", ".stp")
IGES_EXTENSIONS = (".iges", ".igs")
SAT_EXTENSIONS = (".sat",)
CAD_EXTENSIONS = STEP_EXTENSIONS + IGES_EXTENSIONS + SAT_EXTENSIONS
# File > Open (and Home's Open) of a mesh file: a new design holding it as a mesh body (Fusion
# opens an uploaded STL or OBJ as a design; insert / export hunt, 2026-12-18: they were refused)
MESH_EXTENSIONS = (".stl", ".obj", ".3mf", ".ply", ".fbx", ".usdz", ".usda", ".usdc", ".usd")
DESIGN_EXTENSION = ".fcstd"
NOT_READ = {
    ".sab": tr("SAB is the binary form of SAT (ACIS), which is not published. Save the part as STEP "
    "in the other program."),
    ".smt": tr("SMT is Autodesk's own format; save the part as STEP in the other program."),
    ".f3d": tr("F3D is Fusion's own archive; export the design from Fusion as STEP."),
    ".dwg": tr("DWG is a drawing: use INSERT > Insert DXF, which takes DWG files too, in a new design."),
}


class ExchangeError(ValueError):
    """Something the user has to change (a file Fission 180 cannot read, nothing to export)."""


class Stopped(ExchangeError):
    """The person pressed Cancel."""


def node(name, kind, key=None, link=None, pieces=None, children=None, place=None):
    """A node of a file's structure (see the module's doc)."""
    return {
        "name": name or "",
        "kind": kind,
        "key": key,
        "link": link,
        "pieces": list(pieces or []),
        "children": list(children or []),
        "place": place,
    }


def file_kind(path):
    """'step', 'iges', 'sat', 'mesh', 'design' or the reason the file cannot be opened
    (ExchangeError)."""
    ext = _ext(path)
    if ext in STEP_EXTENSIONS:
        return "step"
    if ext in IGES_EXTENSIONS:
        return "iges"
    if ext in SAT_EXTENSIONS:
        return "sat"
    if ext in MESH_EXTENSIONS:
        return "mesh"
    if ext == DESIGN_EXTENSION:
        return "design"
    if electronics_files.is_ours(path):  # (KiCad's and EAGLE's; what is in the file decides: ecad/files.py)
        return "electronics"
    if ext in NOT_READ:
        raise ExchangeError(NOT_READ[ext])
    if ext:
        raise ExchangeError(
            tr(
                "Fission 180 opens designs (.FCStd), STEP (.step, .stp), IGES (.iges, .igs), SAT (.sat) and "
                "mesh (.stl, .obj, .3mf, .ply, .fbx, .usdz, .usda) files and KiCad projects (.kicad_pro), "
                "not {ending}.",
                ending=ext,
            )
        )
    raise ExchangeError(
        tr(
            "Fission 180 opens designs (.FCStd), STEP (.step, .stp), IGES (.iges, .igs), SAT (.sat) and "
            "mesh (.stl, .obj, .3mf, .ply, .fbx, .usdz, .usda) files and KiCad projects (.kicad_pro)."
        )
    )


def _ext(path):
    match = re.search(r"(\.[^./\\]+)$", path or "")
    return match.group(1).lower() if match else ""


def base_name(path):
    """'Robot' for /a/b/Robot.step (also for Windows paths)."""
    name = re.split(r"[/\\]", path or "")[-1]
    return re.sub(r"\.[^.]*$", "", name) or "Imported"


# -- the structure -----------------------------------------------------------------------
def normalize(n):
    """Fold a part named like its assembly into the assembly (its solids become the
    assembly's own bodies), everywhere in the tree. Returns a new node."""
    out = dict(n)
    out["pieces"] = list(n.get("pieces") or [])
    children = []
    for child in n.get("children") or []:
        child = normalize(child)
        if (
            n.get("kind") == ASSEMBLY
            and child["kind"] == PART
            and not child.get("link")
            and child["name"] == n.get("name")
            and not out["pieces"]
        ):
            out["pieces"] = list(child["pieces"])
            out["folded"] = child.get("key")
            continue
        children.append(child)
    out["children"] = children
    return out


def plan(tops, mode, file_label):
    """What a file becomes: {"component": label or None (Insert: the file's component),
    "pieces": the solids that become bodies at that level, "children": the nodes that
    become components there, "top": the node whose frame that level has (or None),
    "part_name": the name a single body there takes (a single part's), or None}."""
    tops = [normalize(t) for t in tops if t is not None]
    if len(tops) == 1 and tops[0]["kind"] == ASSEMBLY:
        level = {"pieces": tops[0]["pieces"], "children": tops[0]["children"], "top": tops[0]}
    elif len(tops) == 1:
        level = {"pieces": tops[0]["pieces"], "children": [], "top": tops[0]}
    else:
        level = {"pieces": [], "children": tops, "top": None}
    level["component"] = file_label if mode == INSERT else None
    # a single part opened at the design's root names its body; an assembly's own bodies
    # are numbered
    level["part_name"] = tops[0]["name"] if len(tops) == 1 and tops[0]["kind"] == PART else None
    return level


def body_labels(count, at_root=False, part_name=None, names=()):
    """Names of the bodies a part's solids become: the ones the file gives them (`names`, "" for
    a solid without; step_names.py), else Body1, Body2 ... in a component (Fusion numbers
    bodies per component); a single solid opened at the design's root keeps the part's name
    (else the file's names would be gone). A name used twice in a part counts once."""
    if count <= 0:
        return []
    if at_root and count == 1 and part_name:
        return [part_name]
    names = [str(n or "").strip() for n in list(names)[:count]]
    names += [""] * (count - len(names))
    names = [n if n not in names[:i] else "" for i, n in enumerate(names)]
    taken = set(names)
    out = []
    for i, name in enumerate(names):
        n = i + 1
        while not name and "Body%d" % n in taken:
            n += 1
        name = name or "Body%d" % n
        taken.add(name)
        out.append(name)
    return out


def describe(comps, instances, solids, name):
    parts = []
    if comps:
        parts.append(trn("{n} component", "{n} components", comps))
    if instances:
        parts.append(trn("{n} copy", "{n} copies", instances))
    parts.append(trn("{n} body", "{n} bodies", solids))
    return tfmt("{name}: {parts}", name=name, parts=tjoin(", ", parts))


# -- export ---------------------------------------------------------------------------------
# (label, file ending, kind) of the Export dialog's Type list, in Fusion's order for the
# kinds Fission 180 writes (Autodesk support "How to export a CAD design from Fusion").
EXPORT_TYPES = [
    ("STEP", ".step", "step"),
    ("IGES", ".igs", "iges"),
    ("SAT", ".sat", "sat"),  # (bodies with flat faces only: sat_core)
    ("STL (Binary)", ".stl", "stl"),
    ("STL (ASCII)", ".stl", "stl_ascii"),
    ("3MF", ".3mf", "3mf"),
    ("OBJ", ".obj", "obj"),
    ("FBX", ".fbx", "fbx"),
    ("USDZ", ".usdz", "usdz"),  # (wave 7) Fusion's File > Export > USDZ, for AR
    ("USDA", ".usda", "usda"),  # (the same scene as a text file, for Blender and the like)
    ("DXF", ".dxf", "dxf"),
    ("DWG", ".dwg", "dwg"),
    # Fusion's first type, its archive (.f3d): the whole design with its timeline, sketches,
    # parameters and hidden bodies, in one file to send. Fission 180's is its design file.
    (tr("Fission 180 Design"), ".FCStd", "design"),
]
CAD_KINDS = ("step", "iges", "sat")
FLAT_KINDS = ("dxf", "dwg")
DESIGN_KINDS = ("design",)

DWG_NONE = (
    tr("DWG is AutoCAD's own format: a free program has to write it, and none is installed (the ODA "
    "File Converter, LibreDWG or QCAD). Get a DWG Converter helps you to one, or export DXF: "
    "AutoCAD and every other CAD program open DXF too.")
)


def export_kind(label):
    for entry in EXPORT_TYPES:
        if entry[0] == label:
            return entry[2]
    raise ExchangeError(tr("Unknown type: {type}", type=label))


def export_extension(label):
    for entry in EXPORT_TYPES:
        if entry[0] == label:
            return entry[1]
    raise ExchangeError(tr("Unknown type: {type}", type=label))


def mirror_plan(units):
    """How a component tree is written to STEP so that Fission 180 (and Fusion) read the same
    components back. `units`: [{"name", "bodies": n, "children": [...], "instance_of":
    name or None, "id": name}] (one per component). Returns [{"id", "as": "part" |
    "assembly" | "link" | "skip", "children": [...], "bodies_part": bool}]: a component
    with bodies only is a part of its name; with components in it, an assembly holding a
    part of its own name for its bodies (folded back by normalize()); a copy of a component
    that is written too is a second occurrence of it; an empty component is left out (STEP
    has no empty product)."""
    written = set()

    def collect(items):
        for u in items:
            if not u.get("instance_of"):
                written.add(u["id"])
            collect(u.get("children") or [])

    collect(units)

    def one(u):
        kids = [one(c) for c in u.get("children") or []]
        kids = [k for k in kids if k["as"] != "skip"]
        if u.get("instance_of") and u["instance_of"] in written:
            return {"id": u["id"], "as": "link", "children": [], "bodies_part": False}
        if not kids and not u.get("bodies"):
            return {"id": u["id"], "as": "skip", "children": [], "bodies_part": False}
        if not kids:
            return {"id": u["id"], "as": "part", "children": [], "bodies_part": True}
        return {"id": u["id"], "as": "assembly", "children": kids, "bodies_part": bool(u["bodies"])}

    return [one(u) for u in units]


def dxf_name(sketch_label):
    """The file name Save As DXF suggests for a sketch."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", (sketch_label or "").strip()).strip(". ")
    return (name or "sketch") + ".dxf"
