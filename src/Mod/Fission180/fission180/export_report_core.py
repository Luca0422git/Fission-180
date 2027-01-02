# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an export leaves out and what an import skipped, the rules without FreeCAD or Qt
(unit tested: Fission180Tests/unit/test_export_report_core.py). export_report.py counts what
the design has (the "facts"); this module turns the counts into short sentences, only for
what this design really had, so a part with nothing to lose gives no message at all.

Never drop data silently (docs/fission180/dev/cadcraft-lessons.md, idea 2). Every rule below
was checked against what FreeCAD 1.1.4 really writes and reads back (round trips in
Fission180Tests/golden/export_checks.py and the scenario export_report; findings in
docs/fission180/sessions/2026-10-21-export-report.md):

  every 3D file  holds finished shapes: no timeline, sketches, construction geometry,
                 parameters, joints, physical materials, cosmetic threads, decals or canvases;
  STEP           keeps components, copies and colours (colours only with the window open:
                 FreeCAD's headless writer has no colours); see-through looks come out
                 opaque; bodies come back named Body1, Body2 ... inside a component (a single
                 body at the design's root keeps its name);
  IGES           solids only: no components, no colours; the names are in the file (other
                 programs read them) but Fission 180's own reader brings bodies back as Body1,
                 Body2 ...;
  STL            one mesh: no names, no colours, no unit (the numbers are in the unit chosen
                 but the file cannot say which); curved faces become flat triangles;
  3MF            one object per body with its name, its colours (also a face's own, and how
                 see-through; only with the window open) and the unit; no components;
  OBJ            named groups; no colours (no material file), no unit, no components;
  DXF of a sketch  curves only (lines, arcs, circles, ellipses, splines): no dimensions or
                 constraints, no construction geometry, no points, no projected curves that
                 are only references (projected curves that are "defining", as Project and
                 Auto project make them, are curves of the sketch and are written), and flat
                 in the sketch's own X and Y;
  drawing DXF    Fission 180's own writer: dimensions and symbols as plain lines and text,
                 curves that are not circles or arcs as short straight lines, hatching as
                 separate lines, text without a named font;
  drawing PDF    what the sheet shows (hidden views are not on it).

An item is {"key", "count", "text"}; `formats` is added when reports of several files are
combined (Export Everything).

A STEP written body by body (Export > Selected bodies, Export Everything, the AI's STEP export
with the window open: export.export_step) is flat: each body is a part of its own, so its
components are not kept (facts "flat").
"""

import re
import xml.etree.ElementTree as ElementTree
from .i18n import tfmt, tjoin, tr, trn

# -- formats ---------------------------------------------------------------------------------
FORMAT_NAMES = {
    "step": "STEP",
    "iges": "IGES",
    "stl": "STL",
    "stl_ascii": "STL",
    "3mf": "3MF",
    "obj": "OBJ",
    "usdz": "USDZ",
    "usda": "USDA",
    "fbx": "FBX",
    "sat": "SAT",
    "brep": "BREP",
    "dxf": "DXF",
    "dwg": "DWG",
    "drawing_pdf": "PDF",
    "drawing_dxf": "DXF",
}
SOLID_FORMATS = ("step", "iges", "stl", "stl_ascii", "3mf", "obj", "usdz", "usda", "fbx")
SOLID_FORMATS += ("brep", "sat")
EXACT_FORMATS = ("step", "iges", "brep", "sat")  # exact solids only (no mesh bodies)
MESH_FORMATS = ("stl", "stl_ascii", "3mf", "obj", "usdz", "usda", "fbx")
FLAT_FORMATS = ("dxf", "dwg")
DRAWING_FORMATS = ("drawing_pdf", "drawing_dxf")
_ALIASES = {
    "stp": "step",
    "igs": "iges",
    "brp": "brep",
    "stl (binary)": "stl",
    "stl (ascii)": "stl_ascii",
    "pdf": "drawing_pdf",
}

# 3D Print only says what matters for the print (the file goes to a slicer, not to another
# CAD program): what is left out of the print, colours, bodies merged into one, the unit.
# (3D Print exports the bodies ticked in its dialog, so "hidden" only comes up when a caller
# asks for a whole-design report with purpose "print".)
PRINT_KEYS = (
    "hidden",
    "hidden_components",
    "surfaces",
    "undone",
    "copies_without",
    "open_meshes",
    "gaps",
    "looks",
    "merged",
    "unit",
    "threads",
)

# items in the order they are listed
ORDER = (
    "boxes",
    "hidden",
    "hidden_components",
    "surfaces",
    "meshes",
    "undone",
    "copies_without",
    "open_meshes",
    "gaps",
    "timeline",
    "sketches",
    "construction",
    "parameters",
    "joints",
    "components",
    "merged",
    "names",
    "looks",
    "see_through",
    "materials",
    "threads",
    "pictures",
    "print",
    "curved",
    "unit",
    # DXF of a sketch
    "dimensions",
    "constraints",
    "construction_curves",
    "points",
    "projected",
    "off_plane",
    # drawings
    "sheets_left",
    "hidden_views",
    "drawing_dimensions",
    "symbols",
    "tables",
    "curves",
    "logo",
    "hatching",
    "fonts",
)


class ReportError(ValueError):
    """A format this module does not know."""


def format_key(fmt):
    """The rule key of an export type: "STEP", "STL (Binary)", "3MF", ".stp", "step" ...
    (a drawing's PDF / DXF: "drawing_pdf" / "drawing_dxf")."""
    text = (fmt or "").strip().lower().lstrip(".")
    text = _ALIASES.get(text, text)
    if text in FORMAT_NAMES:
        return text
    raise ReportError(tr("Unknown export type: {type}", type=fmt))


def format_name(fmt):
    return FORMAT_NAMES[format_key(fmt)]


# -- words -----------------------------------------------------------------------------------
def _item(key, count, text):
    return {"key": key, "count": int(count), "text": text}


def _mm(value):
    text = ("%.4f" % float(value)).rstrip("0").rstrip(".")
    return text or "0"


UNIT_WORDS = {
    "Micrometer": tr("micrometres"),
    "Millimeter": tr("millimetres"),
    "Centimeter": tr("centimetres"),
    "Meter": tr("metres"),
    "Inch": tr("inches"),
    "Foot": tr("feet"),
}
MM_PER_UNIT = {
    "Micrometer": 0.001,
    "Millimeter": 1.0,
    "Centimeter": 10.0,
    "Meter": 1000.0,
    "Inch": 25.4,
    "Foot": 304.8,
}
# the units Insert Mesh's Unit Type offers (insert.UNITS): a file in another unit cannot be
# put right there, only scaled
MESH_UNIT_TYPES = ("Centimeter", "Millimeter", "Meter", "Inch", "Foot")


# -- export ----------------------------------------------------------------------------------
def _n(facts, key):
    try:
        return int(facts.get(key) or 0)
    except (TypeError, ValueError):
        return 0


def _left_out(facts, fmt, out):
    """What the export leaves out of the file whatever the format (it was not chosen or the
    format cannot hold that kind of body)."""
    if _n(facts, "hidden"):
        n = _n(facts, "hidden")
        text = trn(
            "{n} body hidden (only shown bodies are exported)",
            "{n} bodies hidden (only shown bodies are exported)",
            n,
        )
        out.append(_item("hidden", n, text))
    if _n(facts, "hidden_components"):
        n = _n(facts, "hidden_components")
        text = trn(
            "{n} component hidden, with its bodies", "{n} components hidden, with their bodies", n
        )
        out.append(_item("hidden_components", n, text))
    if _n(facts, "surfaces"):
        n = _n(facts, "surfaces")
        text = trn(
            "{n} surface body (only solid bodies are exported)",
            "{n} surface bodies (only solid bodies are exported)",
            n,
        )
        out.append(_item("surfaces", n, text))
    if fmt in EXACT_FORMATS and _n(facts, "meshes"):
        n = _n(facts, "meshes")
        text = trn(
            "{n} mesh body ({format} holds exact solids only: export it as STL, 3MF or OBJ)",
            "{n} mesh bodies ({format} holds exact solids only: export them as STL, 3MF or OBJ)",
            n,
            format=FORMAT_NAMES[fmt],
        )
        out.append(_item("meshes", n, text))


def _mesh_gaps(facts, out):
    """What the design seems to have and the mesh bodies in the file do not."""
    undone = list(facts.get("undone") or [])
    if undone:
        text = trn(
            "{n} step that could not be done, so the body is written without it: {steps}",
            "{n} steps that could not be done, so the body is written without them: {steps}",
            len(undone),
            steps=tjoin("; ", undone),
        )
        out.append(_item("undone", len(undone), text))
    n = _n(facts, "copies_without")
    if n:
        text = trn(
            "{n} mesh body of the originals that linked copies of components lack (Paste New copies them)",
            "{n} mesh bodies of the originals that linked copies of components lack (Paste New copies them)",
            n,
        )
        out.append(_item("copies_without", n, text))


def _solid_gaps(gaps, out):
    """[(a body, where)]: solids whose triangles are not closed, a fault of the program that makes them."""
    if not gaps:
        return
    n, told = len(gaps), [tjoin(" ", [part for part in row if part]) for row in gaps]
    if n == 1 and gaps[0][1]:
        text = tr(
            "the closed surface of {body}: a small gap in its triangles {where}.", body=gaps[0][0], where=gaps[0][1]
        )
    elif n == 1:
        text = tr("the closed surface of {body}: a small gap in its triangles.", body=gaps[0][0])
    else:
        text = tr(
            "the closed surface of {count} bodies: small gaps in their triangles ({bodies}).",
            count=n,
            bodies=tjoin("; ", told[:3] + (["..."] if n > 3 else [])),
        )
    advice = trn(
        "A slicer may complain; a finer refinement may close it",
        "A slicer may complain; a finer refinement may close them",
        n,
    )
    out.append(_item("gaps", n, tjoin(" ", [text, advice])))


def _history(facts, out, design_wide=True):
    """What no 3D exchange file holds: how the design was made."""
    n = _n(facts, "timeline")
    if n:
        text = trn(
            "the timeline ({n} step): the file holds the finished shapes only",
            "the timeline ({n} steps): the file holds the finished shapes only",
            n,
        )
        out.append(_item("timeline", n, text))
    n = _n(facts, "sketches")
    if n:
        out.append(_item("sketches", n, trn("{n} sketch", "{n} sketches", n)))
    n = _n(facts, "construction")
    if n:
        text = trn(
            "{n} construction feature (planes, axes, points)",
            "{n} construction features (planes, axes, points)",
            n,
        )
        out.append(_item("construction", n, text))
    n = _n(facts, "parameters")
    if n:
        text = trn(
            "{n} parameter (its value is built in)", "{n} parameters (their values are built in)", n
        )
        out.append(_item("parameters", n, text))
    n = _n(facts, "joints")
    if n and design_wide:
        text = trn(
            "{n} joint (the parts stay where they are now)", "{n} joints (the parts stay where they are now)", n
        )
        out.append(_item("joints", n, text))


def _material_lines(facts, out):
    n = _n(facts, "materials")
    if n:
        text = trn(
            "the physical material of {n} body (mass and density)",
            "the physical material of {n} bodies (mass and density)",
            n,
        )
        out.append(_item("materials", n, text))
    n = _n(facts, "threads")
    if n:
        text = trn(
            "{n} cosmetic thread (only Modeled threads are real shape)",
            "{n} cosmetic threads (only Modeled threads are real shape)",
            n,
        )
        out.append(_item("threads", n, text))
    n = _n(facts, "pictures")
    if n:
        out.append(_item("pictures", n, trn("{n} decal or canvas", "{n} decals and canvases", n)))
    n = _n(facts, "print")
    if n:
        text = trn(
            "what is printed on {n} circuit board (traces, pads, names): a picture, which only USDZ takes along",
            "what is printed on {n} circuit boards (traces, pads, names): a picture, which only USDZ takes along",
            n,
        )
        out.append(_item("print", n, text))


def items(fmt, facts, purpose="file"):
    """The list of what a file of type `fmt` will not keep of the design described by
    `facts` (counts, see export_report.facts). purpose "print": 3D Print, only what matters
    to the print. Empty when nothing is lost."""
    fmt = format_key(fmt)
    facts = facts or {}
    out = []
    if fmt in SOLID_FORMATS:
        _left_out(facts, fmt, out)
        if fmt in MESH_FORMATS:
            _mesh_gaps(facts, out)
        _history(facts, out, design_wide=facts.get("scope", "design") != "bodies")
        comps = _n(facts, "components")
        if comps and (fmt != "step" or facts.get("flat")):
            out.append(
                _item(
                    "components",
                    comps,
                    tr("the components ({count}): every body is written on its own, flat", count=comps),
                )
            )
        solids = _n(facts, "solids")
        meshes = _n(facts, "mesh_bodies")
        together = solids + meshes
        if fmt in ("stl", "stl_ascii") and together > 1 and not facts.get("per_body"):
            out.append(
                _item(
                    "merged",
                    together,
                    trn(
                        "{n} body becomes one mesh: no names, no separate parts",
                        "{n} bodies become one mesh: no names, no separate parts",
                        together,
                    ),
                )
            )
        if fmt == "step":
            n = _n(facts, "names_lost")
            if n:
                out.append(
                    _item(
                        "names",
                        n,
                        trn(
                            "the names of {n} body (they come back as Body1, Body2 ...)",
                            "the names of {n} bodies (they come back as Body1, Body2 ...)",
                            n,
                        ),
                    )
                )
        elif fmt in ("iges", "brep", "sat") and _n(facts, "names_lost"):
            n = _n(facts, "names_lost")
            out.append(
                _item(
                    "names",
                    n,
                    trn(
                        "the names of {n} body ({format} holds unnamed shapes)",
                        "the names of {n} bodies ({format} holds unnamed shapes)",
                        n,
                        format=FORMAT_NAMES[fmt],
                    )
                    if fmt in ("brep", "sat")
                    # the IGES file has them (other programs read them): Fission 180's reader
                    # does not bring them back
                    else trn(
                        "the names of {n} body when Fission 180 opens the file (they come back as "
                        "Body1, Body2 ...; other programs read the names IGES keeps)",
                        "the names of {n} bodies when Fission 180 opens the file (they come back as "
                        "Body1, Body2 ...; other programs read the names IGES keeps)",
                        n,
                    ),
                )
            )
        looks = _n(facts, "looks")
        colours_kept = fmt in ("step", "3mf") and bool(facts.get("colours_written"))
        if fmt in ("usdz", "usda", "fbx"):
            looks = 0  # they keep each body's colour and how see-through it is
        if looks and not colours_kept:
            text = (
                trn(
                    "the colours of {n} body (FreeCAD writes STEP colours only with the window open)",
                    "the colours of {n} bodies (FreeCAD writes STEP colours only with the window open)",
                    looks,
                )
                if fmt == "step"
                else trn(
                    "the colours of {n} body (the file is written without colours)",
                    "the colours of {n} bodies (the file is written without colours)",
                    looks,
                )
            )
            out.append(_item("looks", looks, text))
        n = _n(facts, "see_through") if fmt == "step" else 0  # (a 3MF says how see-through)
        if n and colours_kept:
            out.append(
                _item(
                    "see_through",
                    n,
                    trn(
                        "see-through looks on {n} body (written as solid colours)",
                        "see-through looks on {n} bodies (written as solid colours)",
                        n,
                    ),
                )
            )
        _material_lines(facts, out)
        if fmt in MESH_FORMATS:
            n = _n(facts, "open_meshes")
            if n:
                out.append(
                    _item(
                        "open_meshes",
                        n,
                        trn(
                            "{n} mesh body not closed (holes): a slicer may complain",
                            "{n} mesh bodies not closed (holes): a slicer may complain",
                            n,
                        ),
                    )
                )
            _solid_gaps(facts.get("gaps") or [], out)
            n = _n(facts, "curved")
            if n:
                dev = facts.get("deviation")
                if dev:
                    text = trn(
                        "exact curves: {n} curved face becomes small flat triangles (within {deviation} mm)",
                        "exact curves: {n} curved faces become small flat triangles (within {deviation} mm)",
                        n,
                        deviation=_mm(dev),
                    )
                else:
                    text = trn(
                        "exact curves: {n} curved face becomes small flat triangles",
                        "exact curves: {n} curved faces become small flat triangles",
                        n,
                    )
                out.append(_item("curved", n, text))
            unit = facts.get("unit") or "Millimeter"
            if fmt != "3mf" and unit != "Millimeter":
                out.append(
                    _item(
                        "unit",
                        1,
                        tr(
                            "the unit: the numbers are in {unit}, but the file cannot say so (most "
                            "programs read millimetres)",
                            unit=UNIT_WORDS.get(unit, unit.lower()),
                        ),
                    )
                )
    elif fmt in FLAT_FORMATS:
        n = _n(facts, "dimensions")
        if n:
            out.append(_item("dimensions", n, trn("{n} dimension", "{n} dimensions", n)))
        n = _n(facts, "constraints")
        if n:
            out.append(_item("constraints", n, trn("{n} constraint", "{n} constraints", n)))
        n = _n(facts, "construction_curves")
        if n:
            out.append(
                _item(
                    "construction_curves",
                    n,
                    trn(
                        "{n} construction curve (construction)", "{n} construction curves (construction)", n
                    ),
                )
            )
        n = _n(facts, "points")
        if n:
            out.append(_item("points", n, trn("{n} sketch point", "{n} sketch points", n)))
        n = _n(facts, "projected")
        if n:
            out.append(_item("projected", n, trn("{n} projected curve", "{n} projected curves", n)))
        if facts.get("off_plane"):
            out.append(
                _item(
                    "off_plane",
                    1,
                    tr("where the sketch sits in 3D (the file is flat, in the sketch's own X and Y)"),
                )
            )
    else:  # drawings
        n = _n(facts, "sheets_left")
        if n:
            out.append(
                _item(
                    "sheets_left",
                    n,
                    trn(
                        "{n} other sheet (only the current sheet was exported)",
                        "{n} other sheets (only the current sheet was exported)",
                        n,
                    ),
                )
            )
        n = _n(facts, "hidden_views")
        if n:
            out.append(_item("hidden_views", n, trn("{n} hidden view", "{n} hidden views", n)))
        boxes = facts.get("boxes") or []
        if boxes and fmt == "drawing_pdf":
            out.append(
                _item(
                    "boxes",
                    len(boxes),
                    tr(
                        'the letters of "{text}": this computer has no font for them, so they are boxes in the PDF. '
                        "Install a font for that language (Linux: the package {package}), then export again",
                        text=boxes[0][:30],
                        package=facts.get("package") or "fonts-noto-cjk",  # no-tr
                    ),
                )
            )
        if fmt == "drawing_dxf":
            n = _n(facts, "drawing_dimensions")
            if n:
                out.append(
                    _item(
                        "drawing_dimensions",
                        n,
                        trn(
                            "{n} dimension as plain lines and text: it no longer measures the view",
                            "{n} dimensions as plain lines and text: they no longer measure the views",
                            n,
                        ),
                    )
                )
            n = _n(facts, "symbols")
            if n:
                out.append(
                    _item(
                        "symbols",
                        n,
                        trn(
                            "{n} symbol (GD&T, datums, surface finish, notes) as plain lines and text",
                            "{n} symbols (GD&T, datums, surface finish, notes) as plain lines and text",
                            n,
                        ),
                    )
                )
            n = _n(facts, "tables")
            if n:
                out.append(
                    _item(
                        "tables",
                        n,
                        trn(
                            "{n} parts list as plain lines and text", "{n} parts lists as plain lines and text", n
                        ),
                    )
                )
            n = _n(facts, "curves")
            if n:
                out.append(
                    _item(
                        "curves",
                        n,
                        trn(
                            "{n} curved edge that is not a circle or an arc, as short straight lines",
                            "{n} curved edges that are not circles or arcs, as short straight lines",
                            n,
                        ),
                    )
                )
            if _n(facts, "logo"):
                out.append(_item("logo", 1, tr("the logo in the title block (the PDF has it)")))
            n = _n(facts, "hatching")
            if n:
                out.append(
                    _item(
                        "hatching",
                        n,
                        trn(
                            "the hatching of {n} section view as separate lines (no hatch area)",
                            "the hatching of {n} section views as separate lines (no hatch area)",
                            n,
                        ),
                    )
                )
            if _n(facts, "texts"):
                out.append(
                    _item(
                        "fonts",
                        _n(facts, "texts"),
                        tr("the font of the text (the DXF names none: other programs use their own)"),
                    )
                )
    if purpose == "print":
        out = [i for i in out if i["key"] in PRINT_KEYS]
    rank = {key: n for n, key in enumerate(ORDER)}
    out.sort(key=lambda i: rank.get(i["key"], len(ORDER)))
    return out


def combine(reports):
    """One list for several files written at once (Export Everything): `reports` is
    [(format name, items)]. An item every file loses is listed once; one only some lose
    says which ("STL, OBJ: the colours of 2 bodies (the file is written without colours)":
    the files first, so the line never ends in two sets of brackets). Mesh bodies left out
    of the STEP are in the mesh files written with it: the line says so, without the advice
    to export them as STL, 3MF or OBJ."""
    names = [name for name, _ in reports]
    found = {}
    order = []
    for name, entries in reports:
        for entry in entries:
            key = (entry["key"], entry["text"])
            if key not in found:
                found[key] = dict(entry, formats=[])
                order.append(key)
            if name not in found[key]["formats"]:
                found[key]["formats"].append(name)
    out = []
    for key in order:
        entry = found[key]
        if len(entry["formats"]) < len(set(names)):
            if entry["key"] == "meshes":
                others = [n for n in names if n not in entry["formats"]]
                entry["text"] = trn(
                    "{n} mesh body not in the {formats} (exact solids only): it is in the {others}",
                    "{n} mesh bodies not in the {formats} (exact solids only): they are in the {others}",
                    entry["count"],
                    formats=", ".join(entry["formats"]),
                    others=", ".join(others),
                )
            else:
                entry["text"] = tfmt(
                    "{formats}: {text}", formats=", ".join(entry["formats"]), text=entry["text"]
                )
        out.append(entry)
    rank = {key: n for n, key in enumerate(ORDER)}
    out.sort(key=lambda i: rank.get(i["key"], len(ORDER)))
    return out


def summary(file_name, entries, verb="Not in"):  # no-tr
    """One line for the log and the AI: "Not in two.stl: the timeline (6 steps); 2
    sketches." Empty when nothing is lost."""
    if not entries:
        return ""
    return "%s %s: %s." % (verb, file_name, "; ".join(e["text"] for e in entries))


# -- import ----------------------------------------------------------------------------------
def mesh_items(facts):
    """What an inserted mesh file (STL, OBJ, 3MF) has that Fission 180 does not take, or what
    is wrong with it. facts: open_edges, non_manifold, flipped, pieces, objects (a 3MF's
    objects, which come in as one mesh body), colours (bool), file_unit and unit (a 3MF's
    own unit and the Unit Type it came in with)."""
    facts = facts or {}
    out = []
    n = _n(facts, "open_edges")
    if n:
        out.append(
            _item(
                "open_edges",
                n,
                trn(
                    "the mesh is not closed: {n} open edge (holes); it is not a watertight solid",
                    "the mesh is not closed: {n} open edges (holes); it is not a watertight solid",
                    n,
                ),
            )
        )
    n = _n(facts, "non_manifold")
    if n:
        out.append(
            _item(
                "non_manifold",
                n,
                trn(
                    "{n} edge shared by more than two triangles", "{n} edges shared by more than two triangles", n
                ),
            )
        )
    n = _n(facts, "flipped")
    if n:
        text = trn("{n} triangle facing the wrong way", "{n} triangles facing the wrong way", n)
        out.append(_item("flipped", n, text))
    n = _n(facts, "objects")
    if n > 1:
        out.append(
            _item(
                "objects",
                n,
                trn(
                    "the file's {n} object came in as one mesh body (its name is not kept)",
                    "the file's {n} objects came in as one mesh body (their names are not kept)",
                    n,
                ),
            )
        )
    elif _n(facts, "pieces") > 1:
        n = _n(facts, "pieces")
        out.append(_item("pieces", n, trn(
            "the mesh is {n} separate piece in one body",
            "the mesh is {n} separate pieces in one body",
            n,
        )))
    if facts.get("colours"):
        out.append(_item("colours", 1, tr("the file's colours (Insert Mesh takes the shape only)")))
    file_unit, unit = facts.get("file_unit"), facts.get("unit")
    if file_unit and unit and file_unit != unit and file_unit not in MESH_UNIT_TYPES:
        # Unit Type has no such unit (a 3MF in microns): only a scale puts it right
        factor = MM_PER_UNIT.get(file_unit, 1.0) / MM_PER_UNIT.get(unit, 1.0)
        out.append(
            _item(
                "unit",
                1,
                tr(
                    "the file says its numbers are in {file_unit}; it came in as {unit}: scale it by {factor} "
                    "if the size is wrong (Unit Type has no {file_unit})",
                    file_unit=UNIT_WORDS.get(file_unit, file_unit),
                    unit=UNIT_WORDS.get(unit, unit),
                    factor=("%.6f" % factor).rstrip("0").rstrip("."),
                ),
            )
        )
    elif file_unit and unit and file_unit != unit:
        out.append(
            _item(
                "unit",
                1,
                tr(
                    "the file says its numbers are in {file_unit}; it came in as {unit}: change Unit Type "
                    "if the size is wrong",
                    file_unit=UNIT_WORDS.get(file_unit, file_unit),
                    unit=UNIT_WORDS.get(unit, unit),
                ),
            )
        )
    return out


def cad_items(facts):
    """What a STEP / IGES file held that did not come in, or came in changed. facts:
    loose_faces (faces of a part that also has solids: only the solids are taken),
    loose_curves (curves and points: only solids and surfaces are taken), sewn (open
    shells that came in as surface bodies), invalid (bodies whose shape has errors)."""
    facts = facts or {}
    out = []
    n = _n(facts, "loose_faces")
    if n:
        out.append(
            _item(
                "loose_faces",
                n,
                trn(
                    "{n} loose face that is not part of a solid (only the solids of those parts came in)",
                    "{n} loose faces that are not part of a solid (only the solids of those parts came in)",
                    n,
                ),
            )
        )
    n = _n(facts, "loose_curves")
    if n:
        out.append(
            _item(
                "loose_curves",
                n,
                trn(
                    "{n} curve or point (only solids and surfaces are brought in)",
                    "{n} curves and points (only solids and surfaces are brought in)",
                    n,
                ),
            )
        )
    n = _n(facts, "sewn")
    if n:
        out.append(
            _item(
                "sewn",
                n,
                trn(
                    "{n} set of loose faces became surface bodies (they do not close into a solid)",
                    "{n} sets of loose faces became surface bodies (they do not close into a solid)",
                    n,
                ),
            )
        )
    n = _n(facts, "invalid")
    if n:
        out.append(
            _item(
                "invalid",
                n,
                trn(
                    "{n} body with geometry errors from the file: later steps on them may fail",
                    "{n} bodies with geometry errors from the file: later steps on them may fail",
                    n,
                ),
            )
        )
    return out


# DXF entities that Insert DXF does not take on purpose (curves go into sketches; FreeCAD's
# importer is told not to bring texts and dimensions, and points are not curves)
DXF_TEXTS = ("TEXT", "MTEXT", "ATTRIB", "ATTDEF", "DIMENSION", "LEADER", "MLEADER", "TOLERANCE")
DXF_POINTS = ("POINT",)


def dxf_facts(stats):
    """facts for curve_items from the statistics FreeCAD's DXF importer returns
    (Import.readDXF: entityCounts, unsupportedFeatures {"Entity type 'HATCH'": [(line,
    handle), ...]})."""
    stats = stats or {}
    counts = dict(stats.get("entityCounts") or {})
    unsupported = {}
    for key, places in (stats.get("unsupportedFeatures") or {}).items():
        match = re.search(r"'([^']+)'", str(key))
        name = match.group(1) if match else str(key)
        try:
            n = len(places)
        except TypeError:
            n = int(places or 0)
        unsupported[name] = unsupported.get(name, 0) + n
    texts = sum(int(counts.get(k, 0)) for k in DXF_TEXTS if k not in unsupported)
    points = sum(int(counts.get(k, 0)) for k in DXF_POINTS if k not in unsupported)
    return {"unsupported": unsupported, "texts": texts, "points": points}


def svg_facts(text):
    """facts for curve_items from an SVG's text: the texts and pictures in it (FreeCAD's
    SVG reader takes paths and shapes only)."""
    texts = images = 0
    try:
        root = ElementTree.fromstring(text)
        for element in root.iter():
            tag = element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""
            if tag == "text":
                texts += 1
            elif tag == "image":
                images += 1
    except Exception:
        texts = len(re.findall(r"<(?:\w+:)?text[\s>]", text or ""))
        images = len(re.findall(r"<(?:\w+:)?image[\s>/]", text or ""))
    return {"texts": texts, "images": images}


DXF_NAMES = {
    "HATCH": lambda n: trn("{n} hatch", "{n} hatches", n),
    "SOLID": lambda n: trn("{n} filled area", "{n} filled areas", n),
    "3DFACE": lambda n: trn("{n} 3D face", "{n} 3D faces", n),
    "IMAGE": lambda n: trn("{n} picture", "{n} pictures", n),
    "WIPEOUT": lambda n: trn("{n} wipeout", "{n} wipeouts", n),
    "MESH": lambda n: trn("{n} mesh", "{n} meshes", n),
    "3DSOLID": lambda n: trn("{n} 3D solid", "{n} 3D solids", n),
    "REGION": lambda n: trn("{n} region", "{n} regions", n),
    "BODY": lambda n: trn("{n} 3D body", "{n} 3D bodies", n),
}


def curve_items(facts, kind="dxf"):
    """What an SVG / DXF held that is not in the sketch. facts: unsupported {entity: n}
    (FreeCAD cannot read them), texts (texts and dimensions), points, images (SVG
    pictures), skipped (curves a sketch could not take), flattened (curves that were not
    flat, laid onto the sketch plane)."""
    facts = facts or {}
    out = []
    for name, n in sorted((facts.get("unsupported") or {}).items()):
        if not n:
            continue
        if name in DXF_NAMES:
            what = DXF_NAMES[name](n)
        else:
            what = trn("{n} {entity} entity", "{n} {entity} entities", n, entity=name)
        text = trn("{what} (FreeCAD cannot read it)", "{what} (FreeCAD cannot read them)", n, what=what)
        out.append(_item("unsupported", n, text))
    n = _n(facts, "texts")
    if n:
        text = (
            trn(
                "{n} text or dimension (only curves go into the sketch)",
                "{n} texts and dimensions (only curves go into the sketch)",
                n,
            )
            if kind == "dxf"
            else trn(
                "{n} text (only curves go into the sketch)", "{n} texts (only curves go into the sketch)", n
            )
        )
        out.append(_item("texts", n, text))
    n = _n(facts, "points")
    if n:
        text = trn(
            "{n} point (only curves go into the sketch)", "{n} points (only curves go into the sketch)", n
        )
        out.append(_item("points", n, text))
    n = _n(facts, "images")
    if n:
        out.append(_item("images", n, trn("{n} picture", "{n} pictures", n)))
    n = _n(facts, "skipped")
    if n:
        text = trn("{n} curve a sketch cannot hold", "{n} curves a sketch cannot hold", n)
        out.append(_item("skipped", n, text))
    n = _n(facts, "flattened")
    if n:
        text = trn(
            "{n} curve not flat in the file, laid flat on the sketch",
            "{n} curves not flat in the file, laid flat on the sketch",
            n,
        )
        out.append(_item("flattened", n, text))
    return out


def open_edges(facets):
    """(open edges, edges shared by more than two triangles) of a mesh given as its
    triangles' point indices [(a, b, c), ...]."""
    count = {}
    for facet in facets:
        a, b, c = facet[0], facet[1], facet[2]
        for p, q in ((a, b), (b, c), (c, a)):
            key = (p, q) if p < q else (q, p)
            count[key] = count.get(key, 0) + 1
    single = sum(1 for v in count.values() if v == 1)
    many = sum(1 for v in count.values() if v > 2)
    return single, many


_UNIT_3MF = {
    "micron": "Micrometer",
    "millimeter": "Millimeter",
    "centimeter": "Centimeter",
    "meter": "Meter",
    "inch": "Inch",
    "foot": "Foot",
}


def unit_of_3mf(word):
    """Fusion's name of a 3MF's unit word ("inch" -> "Inch"), or None."""
    return _UNIT_3MF.get(word)


def three_mf_facts(model_xml):
    """{objects, colours, file_unit} of a 3MF's 3D/3dmodel.model text: how many mesh
    objects, whether it has colours or materials, the unit it says (default millimetre)."""
    objects = 0
    colours = False
    unit = "millimeter"
    try:
        root = ElementTree.fromstring(model_xml)
        unit = root.attrib.get("unit", "millimeter")
        for element in root.iter():
            tag = element.tag.rsplit("}", 1)[-1] if isinstance(element.tag, str) else ""
            if tag == "object" and any(
                (c.tag.rsplit("}", 1)[-1] if isinstance(c.tag, str) else "") == "mesh"
                for c in element
            ):
                objects += 1
            elif tag in ("basematerials", "colorgroup", "texture2dgroup", "color"):
                colours = True
    except Exception:
        objects = len(re.findall(r"<(?:\w+:)?mesh[\s>]", model_xml or ""))
        colours = bool(re.search(r"basematerials|colorgroup|displaycolor", model_xml or ""))
        match = re.search(r'<model[^>]*unit="([a-z]+)"', model_xml or "")
        unit = match.group(1) if match else "millimeter"
    return {"objects": objects, "colours": colours, "file_unit": _UNIT_3MF.get(unit)}


def obj_has_colours(text):
    """True when an OBJ names a material file or materials (its colours)."""
    return bool(re.search(r"^\s*(mtllib|usemtl)\s", text or "", re.MULTILINE))


def notice_lines(entries, limit=8):
    """The lines a notice shows: the first `limit` items, then "... and N more"."""
    lines = [e["text"] for e in entries[:limit]]
    if len(entries) > limit:
        lines.append(tr("... and {count} more (see the Report view)", count=len(entries) - limit))
    return lines
