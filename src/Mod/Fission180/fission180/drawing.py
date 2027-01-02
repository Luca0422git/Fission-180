# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drawings of a design, on FreeCAD's TechDraw (no Qt: the commands live in drawing_ui.py).

A drawing is a TechDraw page (``TechDraw::DrawPage``, Fission180Type "Drawing") inside the
design's own file, so it always updates with the design and is saved with it (Fusion keeps
drawings as separate files linked to the design; see docs/fission180/parity/drawings.md).

    page                    DrawPage  + Fission 180's settings (standard, units, sheet...)
      Sheet                 DrawSVGTemplate: Fission 180's own title block (drawing_core)
      base view             DrawViewPart (Fission180Type BaseView)
      projected views       DrawViewPart made from a parent view (Fission180Parent, Kind);
                            kept lined up with the parent by keep_aligned()
      section / detail      DrawViewSection / DrawViewDetail with BaseView = their parent
      broken view           DrawBrokenView standing in for the view it breaks
      dimensions            DrawViewDimension (References2D = the picked view edges)
      centre marks          cosmetic lines of the view (dash-dot), remembered on the view
      centre lines          TechDraw centre lines between two edges
      text                  DrawViewAnnotation
      parts list            DrawViewSymbol drawing drawing_core's table
      balloons              DrawViewBalloon

Coordinates: page millimetres, origin bottom left, y up. A view's own coordinates are
unscaled millimetres from the view's centre ("local"), y up.
"""

import datetime
import getpass
import json
import math
import os
import re

import FreeCAD as App

from . import change_log, drawing_added
from . import drawing_core as core
from . import drawing_dims_core as dims_core
from . import drawing_light
from . import drawing_sight
from . import log, warn
from .i18n import tr, trn

V = App.Vector
TYPE = "Drawing"
PAGE = "TechDraw::DrawPage"
GROUP = "TechDraw::DrawProjGroup"
ITEM = "TechDraw::DrawProjGroupItem"
PART_VIEW = "TechDraw::DrawViewPart"
SECTION = "TechDraw::DrawViewSection"
DETAIL = "TechDraw::DrawViewDetail"
COMPLEX = "TechDraw::DrawComplexSection"
BROKEN = "TechDraw::DrawBrokenView"
DIMENSION = "TechDraw::DrawViewDimension"
BALLOON = "TechDraw::DrawViewBalloon"
ANNOTATION = "TechDraw::DrawViewAnnotation"
SYMBOL = "TechDraw::DrawViewSymbol"
VIEW_TYPES = (ITEM, PART_VIEW, SECTION, COMPLEX, DETAIL, BROKEN)
LINE_DASHDOT = 4  # TechDraw line styles: 1 continuous, 2 dash, 3 dot, 4 dash-dot
LINE_DASHED = 2
CENTER_EXTENSION = 3.0  # mm on the paper a centre mark reaches past its circle
HATCH_FILE = "FCPAT.pat"  # TechDraw's own patterns
HATCH_NAME = "Diagonal4"  # 45 degree lines, like ANSI31
HATCH_SPACING = 4.0  # mm on the paper between the hatch lines (Diagonal4's spacing)


class DrawingError(ValueError):
    """A drawing operation that cannot be done, with a sentence that says why."""


# ------------------------------------------------------------------ small helpers
def _add(obj, kind, name, value=None):
    if name not in obj.PropertiesList:
        obj.addProperty(kind, name, "Fission180", "", 0)
    if value is not None:
        setattr(obj, name, value)


def _mark(obj, fission180_type):
    """Fission 180's name for the object; drawing objects are never timeline steps."""
    _add(obj, "App::PropertyString", "Fission180Type", fission180_type)
    _add(obj, "App::PropertyBool", "Fission180Timeline", False)


def _add_to_page(page, view, x=None, y=None):
    """Put a view on the page at (x, y): TechDraw's addView moves a new view to the
    middle of the sheet, so the position is set after it."""
    if x is None:
        x, y = _value(view.X), _value(view.Y)
    page.addView(view)
    view.X = x
    view.Y = y
    if App.GuiUp and is_view(view):
        from . import drawing_ui

        drawing_ui.look_at_birth(view)


def _get(obj, name, default=""):
    try:
        return getattr(obj, name)
    except Exception:
        return default


def same(a, b):
    """The same document object (compared by name: FreeCAD may hand out new wrappers)."""
    try:
        return a is not None and b is not None and a.Name == b.Name and a.Document == b.Document
    except Exception:
        return False


def alive(obj):
    try:
        return obj is not None and bool(obj.isAttachedToDocument())
    except Exception:
        return False


def kind(obj):
    return _get(obj, "Fission180Type", "") or ""


def is_page(obj):
    try:
        return obj is not None and obj.TypeId == PAGE
    except Exception:
        return False


def is_section(obj):
    """A section view: a straight cut (DrawViewSection) or one with several segments
    (DrawComplexSection)."""
    try:
        return obj.TypeId in (SECTION, COMPLEX)
    except Exception:
        return False


def is_view(obj):
    try:
        return obj.TypeId in VIEW_TYPES
    except Exception:
        return False


def all_pages(doc):
    """Every TechDraw page of the design: each sheet of each drawing."""
    if doc is None:
        return []
    # (kept: a component that moves asks, and an assembly that opens asks once for each component)
    return change_log.listed(
        doc, PAGE, lambda: sorted([o for o in doc.findObjects(PAGE) if o.TypeId == PAGE], key=lambda o: o.ID)
    )


def drawings(doc):
    """The design's drawings (their first sheets), in the order they were made; further
    sheets of a drawing (drawing_sheets.py) are not drawings of their own."""
    return [p for p in all_pages(doc) if kind(p) != "DrawingSheet"]


def page_of(obj):
    """The drawing an object of it belongs to."""
    if obj is None:
        return None
    if is_page(obj):
        return obj
    # (not TechDraw's findParentPage: it crashes FreeCAD for a view on no page yet)
    for parent in getattr(obj, "InList", []):
        if is_page(parent):
            return parent
        if parent.TypeId == GROUP:
            return page_of(parent)
    return None


def group_of(item):
    for parent in getattr(item, "InList", []):
        if parent.TypeId == GROUP:
            return parent
    return None


def standard_of(page):
    return _get(page, "Fission180Standard", "") or (
        "ASME" if _get(page, "ProjectionType", "") == "Third angle" else "ISO"
    )


def units_of(page):
    return _get(page, "Fission180Units", "") or "mm"


def sheet_of(page):
    standard = standard_of(page)
    return _get(page, "Fission180Sheet", "") or core.DEFAULT_SHEET[standard]


def scale_of(view):
    try:
        return float(view.getScale())
    except Exception:
        try:
            return float(view.Scale)
        except Exception:
            return 1.0


def _value(q):
    return float(getattr(q, "Value", q))


def view_position(view):
    """Where a view's centre is on the page (mm, y up)."""
    x, y = _value(view.X), _value(view.Y)
    if view.TypeId == ITEM:
        group = group_of(view)
        if group is not None:
            x += _value(group.X)
            y += _value(group.Y)
    return x, y


def page_to_local(view, point):
    """A page point in a view's own coordinates (unscaled, from its centre, y up)."""
    x, y = view_position(view)
    s = scale_of(view) or 1.0
    angle = math.radians(_value(getattr(view, "Rotation", 0.0)))
    u, v = (point[0] - x) / s, (point[1] - y) / s
    if abs(angle) > 1e-12:
        c, sn = math.cos(-angle), math.sin(-angle)
        u, v = u * c - v * sn, u * sn + v * c
    return u, v


def local_to_page(view, point):
    x, y = view_position(view)
    s = scale_of(view)
    angle = math.radians(_value(getattr(view, "Rotation", 0.0)))
    u, v = point[0] * s, point[1] * s
    if abs(angle) > 1e-12:
        c, sn = math.cos(angle), math.sin(angle)
        u, v = u * c - v * sn, u * sn + v * c
    return x + u, y + v


def rotation_of(view):
    """How far a view is turned on the sheet (degrees, MODIFY > Rotate)."""
    return _value(getattr(view, "Rotation", 0.0))


def unturned(view, edge):
    """An edge (or vertex, or line of getVisibleEdges) TechDraw gives of a view, in the view's
    own directions. TechDraw gives those of a turned view turned, and takes centre marks and
    all else unturned, as page_to_local and local_to_page do: a click on a turned view found
    nothing and a centre mark landed beside its hole (drawings bug hunt 2026-12-21)."""
    angle = rotation_of(view)
    if abs(angle) < 1e-9 or edge is None:
        return edge
    edge = edge.copy()
    edge.rotate(V(0, 0, 0), V(0, 0, 1), -angle)
    return edge


def _right_now(view):
    """A view that waits, its sheet behind the design, is drawn before it is read."""
    from . import drawing_late

    drawing_late.read(view)


def view_edge(view, name):
    """view.getEdgeBySelection(name) in the view's own directions (raises as it does)."""
    _right_now(view)
    return unturned(view, view.getEdgeBySelection(name))


def view_vertex(view, name):
    _right_now(view)
    return unturned(view, view.getVertexBySelection(name))


def axes_of(view):
    d = view.Direction
    x = view.XDirection
    return core.view_axes((d.x, d.y, d.z), (x.x, x.y, x.z))


def centre_of(view):
    """The model point at the middle of a view (its own coordinates' origin).

    TechDraw centres a view on the exact bounding box of its parts seen along the view
    (a copy without the 3D view's mesh); its getGeometricCenter() measures the meshed
    parts instead, which is off by the mesh's sag on curved faces (0.02 mm on an R8
    fillet): marks and cuts made from it missed TechDraw's lines by that much. A
    straight or offset section is centred on what lies behind its cut."""
    if getattr(view, "TypeId", "") in (SECTION, COMPLEX):
        try:
            from . import drawing_depth

            centre = drawing_depth.cut_centre(view)
            if centre is not None:
                return centre
        except Exception as exc:
            log("section centre of %s: %s" % (getattr(view, "Label", "?"), exc))
    try:
        from . import drawing_box

        x, y, d = axes_of(view)
        box = drawing_box.seen_along([s for s in getattr(view, "Source", []) if alive(s)], (x, y, d))
        if box is not None:
            c = box.Center
            return core.to_model((x, y, d), (d[0] * c.z, d[1] * c.z, d[2] * c.z), c.x, c.y)
    except Exception as exc:
        log("view centre of %s: %s" % (getattr(view, "Label", "?"), exc))
    try:
        c = view.getGeometricCenter()
        return (c.x, c.y, c.z)
    except Exception:
        return (0.0, 0.0, 0.0)


def view_extent(view):
    """(half width, half height) of a view on the page (mm), from its visible edges."""
    xs, ys = [], []
    try:
        for edge in view.getVisibleEdges(True):
            box = edge.BoundBox
            xs += [box.XMin, box.XMax]
            ys += [box.YMin, box.YMax]
    except Exception:
        pass
    if not xs:
        return 10.0, 10.0
    half_w, half_h = max(abs(min(xs)), abs(max(xs))), max(abs(min(ys)), abs(max(ys)))
    if getattr(view, "TypeId", "") == DETAIL:
        # (its round boundary too: a detail went past the sheet's frame, and its label stood
        # inside the circle in the DXF)
        rim = _value(getattr(view, "Radius", 0.0)) * scale_of(view)
        half_w, half_h = max(half_w, rim), max(half_h, rim)
    return half_w, half_h


def has_geometry(view):
    _right_now(view)
    try:
        return bool(view.getVisibleEdges())
    except Exception:
        return False


def all_views(page):
    """Every view on a drawing, in page order."""
    found = []
    for obj in getattr(page, "Views", []):
        if obj.TypeId == GROUP:
            found += [v for v in obj.Views if alive(v)]
        elif is_view(obj):
            found.append(obj)
    return found


def annotations(page):
    """Everything on a drawing that is not a view: dimensions, balloons, text, tables."""
    return [o for o in getattr(page, "Views", []) if not is_view(o) and o.TypeId != GROUP]


EMPTIED = "Fission180Emptied"  # (on a view: every part it showed is deleted, so it is hidden)


def base_views(page):
    """The drawing's base views (Fusion: the first view placed of the design)."""
    return [v for v in all_views(page) if kind(v) == "BaseView" and not _get(v, EMPTIED, False)]


def parent_of(view):
    """The view a projected, section or detail view was made from."""
    parent = _get(view, "Fission180Parent", None)
    if alive(parent):
        return parent
    parent = _get(view, "BaseView", None)
    return parent if alive(parent) else None


def children_of(view):
    """Projected views made from `view` (they follow its style, scale and moves)."""
    found = []
    for user in getattr(view, "InList", []):
        if is_view(user) and same(_get(user, "Fission180Parent", None), view):
            found.append(user)
    return sorted(found, key=lambda o: o.ID)


def base_view_of(obj):
    """The base view a view hangs off."""
    seen = set()
    while obj is not None and obj.Name not in seen:
        seen.add(obj.Name)
        if kind(obj) == "BaseView":
            return obj
        obj = parent_of(obj)
    return None


# ------------------------------------------------------------------ the design
def design_bodies(doc, visible_only=False):
    """Bodies of the design that hold a solid (what a drawing can show)."""
    from . import bodies

    return bodies.solid_bodies(doc, visible_only=visible_only)


def sources_for(doc, contents, chosen=None):
    """The bodies a new drawing shows: Fusion's Contents choice (Full Assembly, Visible
    Only, Select)."""
    if contents == "Select":
        found = [b for b in (chosen or []) if alive(b)]
    elif contents == "Visible Only":
        found = design_bodies(doc, visible_only=True)
    else:
        found = design_bodies(doc)
    if not found:
        if contents == "Select":
            raise DrawingError(tr("Pick the bodies or components to draw (tick them in the list)."))
        if contents == "Visible Only":
            raise DrawingError(tr("Nothing is shown: show a body, or choose Full Assembly."))
        raise DrawingError(
            tr("There is nothing to draw yet: the design has no solid bodies. Make a body "
            "first, then make the drawing.")
        )
    return found


# account names that are nobody's: DRAWN BY stays empty for the person to fill in
NOBODY = ("root", "user", "admin", "administrator", "guest", "ubuntu", "runner", "nobody")


def _author():
    try:
        name = App.ParamGet("User parameter:BaseApp/Preferences/Document").GetString(
            "prefAuthor", ""
        )
        if name:
            return name
    except Exception:
        pass
    try:
        name = getpass.getuser()
    except Exception:
        return ""
    return "" if name.lower() in NOBODY else name


def _material_text(sources):
    from . import material

    names = []
    for body in sources:
        try:
            label = material.effective(body)[0]
        except Exception:
            label = ""
        if label.endswith("(default)"):
            return ""  # (nobody chose it: "Steel" on a printed part's sheet is wrong)
        if label and label not in names:
            names.append(label)
    return names[0] if len(names) == 1 else ""


def components_of(sources):
    """[{"name", "material", "description", "key", "bodies"}] of the components shown:
    a body inside a component counts as that component; a body at the root as itself."""
    from . import components, material

    from . import bodies

    found = []
    index = {}
    for body in sources:
        if bodies.is_bare(body):
            continue  # (the empty body that holds the design's Origin is no part)
        comp = components.component_of(body)
        unit = comp if comp is not None else body
        key = unit.Name
        nested = _nested_source(comp, body) if comp is not None else None
        if nested is not None:
            # a body in an occurrence of an assembly counts as the component nested in
            # the original that it repeats, once per occurrence (the occurrence holds it
            # flat, or, since wave 7, in a row that stands for that component)
            unit, key = nested, comp.Name + "/" + nested.Name
        if key in index:
            index[key]["bodies"].append(body)
            continue
        try:
            mat = material.effective(body)[0].replace(" (default)", "")
        except Exception:
            mat = ""
        entry = {
            "name": _part_name(unit, comp if nested is not None else None),
            "description": _get(unit, "Label2", "") or "",
            "material": mat,
            "key": key,
            "bodies": [body],
        }
        index[key] = entry
        found.append(entry)
    return found


def _nested_source(occurrence, body):
    """The component nested in an occurrence's original whose body `body` (a copy body of
    the occurrence) repeats (a motor's Case in a motor inserted twice), or None. The
    original lists Case, Cartridge, Cap: the occurrence must count the same parts (it
    counted itself as one part named after the whole motor; beta 3 VEX QA)."""
    try:
        from . import components, instances

        if components.is_holder(occurrence):
            # (wave 7, components-2) a copy keeps a row per part inside it: the row is the
            # same part as the original's component it stands for
            return instances.nested_source(occurrence)
        if not instances.is_instance(occurrence):
            return None
        source_body = instances.source_body(body)
        source = instances.source_of(occurrence)
        if source_body is None or source is None:
            return None
        holder = components.component_of(source_body)
        if holder is None or holder is source:
            return None
        return holder
    except Exception:
        return None


def _part_name(unit, inside=None):
    """A parts-list row's part number (instances.part_number): the one typed in Properties,
    else the component's name. An occurrence of a component ("Screw:2", instances.py: Paste,
    a pattern, a STEP file inserted again, Duplicate With Joints) is the same part as its
    original (Fusion: one row, the count in Qty), also once the original was deleted (its
    occurrences stay, named "Screw:2", "Screw:3": the name without the occurrence number;
    Fusion keeps the component while one remains). A mirrored component is a part of its
    own (Fusion: a new part number; it was counted as its original). ``inside``: the copy
    a nested part is counted through."""
    try:
        from . import instances

        return instances.part_number(unit, inside)
    except Exception:
        pass
    return _number_of(unit)


def _number_of(part):
    """(wave 7, library-2) The Part Number typed in Properties (properties_ui.NUMBER_PROP,
    stored on the component), else the component's name, which is what a part number
    starts as."""
    return (_get(part, "Fission180PartNumber", "") or "").strip() or part.Label


# ------------------------------------------------------------------ the sheet
def template_folder():
    path = os.path.join(App.getUserAppDataDir(), "Fission180", "drawing-templates")
    os.makedirs(path, exist_ok=True)
    return path


LAYOUT_PROP = "Fission180TitleLayout"  # JSON: the sheet's own title block layout ("": ours)


def layout_of(page):
    """The title block layout a sheet was given (drawing_core.default_layout's form), or None
    for Fission 180's own title block."""
    text = _get(page, LAYOUT_PROP, "") or ""
    if not text:
        return None
    try:
        return core.clean_layout(json.loads(text))
    except (ValueError, TypeError) as exc:
        warn("title block layout of %s: %s" % (getattr(page, "Label", "?"), exc))
        return None


def template_file(standard, sheet, title_block=True, layout=None, projection=None):
    """The SVG of a Fission 180 sheet (written once per size and layout; TechDraw keeps a copy
    inside the design file, so the drawing opens anywhere)."""
    suffix = ""
    if layout is not None and title_block:
        import zlib

        key = json.dumps(layout, sort_keys=True).encode("utf-8")
        suffix = "_%08x" % zlib.crc32(key)
    if projection and projection != core.projection_of(standard):
        suffix += "_1st" if projection == "First angle" else "_3rd"
    name = "Fission180_%s_%s%s%s.svg" % (standard, sheet, "" if title_block else "_blank", suffix)
    path = os.path.join(template_folder(), name)
    text = core.template_svg(standard, sheet, {}, title_block, layout, projection)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            if handle.read() == text:
                return path
    except OSError:
        pass
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return path


def next_drawing_label(doc):
    base = "%s Drawing" % doc.Label  # no-tr
    labels = {p.Label for p in drawings(doc)}
    if base not in labels:
        return base
    n = 2
    while "%s %d" % (base, n) in labels:
        n += 1
    return "%s %d" % (base, n)


def create_drawing(
    doc,
    sources,
    standard="ISO",
    units="mm",
    sheet=None,
    title_block=True,
    label=None,
    contents="",
    layout=None,
    empty=False,
    settings=None,
):
    """A new drawing (Fusion: File > New Drawing > From Design) with an empty sheet.
    contents "Full Assembly": the drawing keeps showing every body of the design (one
    added later comes into its views and parts list); otherwise the given bodies.
    settings: its Document Settings (drawing_settings; default: those kept for new drawings)."""
    from . import drawing_settings

    settings = drawing_settings.clean(
        drawing_settings.new_defaults() if settings is None else settings
    )
    projection = settings["projection"] or core.projection_of(standard)
    if standard not in core.STANDARDS:
        raise DrawingError(tr("Choose ASME or ISO."))
    if units not in core.UNITS:
        raise DrawingError(tr("Choose mm or in."))
    sheet = sheet if sheet in core.sheet_names(standard) else core.DEFAULT_SHEET[standard]
    sources = [s for s in sources if alive(s)]
    if not sources and not empty:  # (empty: a sheet to lay out a title block on)
        raise DrawingError(tr("There is nothing to draw: pick at least one body."))
    import TechDraw  # noqa: F401  (registers the types)

    page = doc.addObject(PAGE, "Drawing")
    page.Label = label or next_drawing_label(doc)
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Sheet")
    if layout is not None:
        layout = core.clean_layout(layout)
    template.Template = template_file(standard, sheet, title_block, layout, projection)
    page.Template = template
    page.ProjectionType = projection
    page.KeepUpdated = True
    _mark(page, TYPE)
    _add(page, "App::PropertyString", "Fission180Standard", standard)
    _add(page, "App::PropertyString", "Fission180Units", units)
    _add(page, "App::PropertyString", "Fission180Sheet", sheet)
    _add(page, "App::PropertyBool", "Fission180TitleBlock", bool(title_block))
    # (Global: the bodies may be inside components; a plain link list warned that they
    # were out of its scope on every recompute)
    _add(page, "App::PropertyLinkListGlobal", "Fission180Sources", sources)
    _add(page, "App::PropertyStringList", "Fission180TitleEdits", [])
    _add(page, "App::PropertyString", "Fission180Contents", contents or "")
    drawing_settings.store(page, settings)
    _add(page, "App::PropertyString", LAYOUT_PROP, json.dumps(layout) if layout else "")
    date = datetime.date.today().isoformat()
    values = core.title_values(
        design=doc.Label,
        author=_author(),
        date=date,
        scale="",
        standard=standard,
        sheet=sheet,
        units=units,
        material=_material_text(sources),
    )
    if title_block:
        set_title(page, values, by_hand=False)
    log("drawing %s: %s %s %s" % (page.Label, standard, sheet, units))
    return page


def set_layout(page, layout):
    """Give a sheet another title block layout (None: Fission 180's own). The fields keep
    what they say where the new layout has them. Raises DrawingError with what is wrong."""
    try:
        layout = core.clean_layout(layout) if layout is not None else None
    except ValueError as exc:
        raise DrawingError(str(exc))
    texts = title(page)
    template = title_template(page) or _get(page, "Template", None)
    title_block = bool(_get(page, "Fission180TitleBlock", True))
    _add(page, "App::PropertyString", LAYOUT_PROP)
    page.Fission180TitleLayout = json.dumps(layout) if layout else ""
    if template is not None:
        template.Template = template_file(
            standard_of(page), sheet_of(page), title_block, layout, page.ProjectionType
        )
    if texts:
        set_title(page, texts, by_hand=False)
    refresh_title(page)
    log("title block layout of %s: %s" % (page.Label, "own" if layout else "Fission 180's"))
    return layout


def title_template(page):
    template = _get(page, "Template", None)
    if template is None or "EditableTexts" not in template.PropertiesList:
        return None
    return template


def title(page):
    template = title_template(page)
    if template is None:
        return {}
    return dict(template.EditableTexts)


def set_title(page, values, by_hand=True):
    """Fill title block fields. Fields typed by a person stop following the design."""
    template = title_template(page)
    if template is None:
        return
    texts = dict(template.EditableTexts)
    changed = False
    edits = list(_get(page, "Fission180TitleEdits", []) or [])
    own = layout_of(page) is not None  # (a layout of its own: only its fields)
    for key, value in values.items():
        if key not in texts and (own or key not in core.TITLE_KEYS):
            continue
        value = str(value if value is not None else "")
        if texts.get(key) != value:
            texts[key] = value
            changed = True
        if by_hand and key not in edits:
            edits.append(key)
    if changed:
        template.EditableTexts = texts
    if by_hand and "Fission180TitleEdits" in page.PropertiesList:
        if list(page.Fission180TitleEdits) != edits:
            page.Fission180TitleEdits = edits


def _part_number(page):
    """The design's name, or the Part Number its configuration table gives the configuration
    the sheet shows."""
    from . import configurations

    row_id = _get(page, "Fission180Configuration", "") or None
    return configurations.property_of(page.Document, row_id, "part_number") or page.Document.Label


def auto_title_values(page):
    """The title block fields that follow the design (until typed over)."""
    doc = page.Document
    standard = standard_of(page)
    sources = [s for s in _get(page, "Fission180Sources", []) or [] if alive(s)]
    scale = ""
    bases = base_views(page)
    if bases:
        scale = core.format_scale(scale_of(bases[0]))
    return {
        "Title": doc.Label,
        "PartNumber": _part_number(page),
        "Scale": scale,
        "Size": sheet_of(page),
        "Units": units_of(page),
        "Material": _material_text(sources),
        "Sheet": _sheet_text(page),
        "Standard": standard,
    }


def _sheet_text(page):
    """The title block's sheet number: "2 / 3" (follows added, deleted, moved sheets)."""
    try:
        from . import drawing_sheets

        return drawing_sheets.sheet_title_value(page)
    except Exception as exc:
        warn("sheet number of %s: %s" % (getattr(page, "Label", "?"), exc))
        return "1 / 1"


def refresh_title(page):
    """Keep the automatic fields (scale, name, material...) up to date."""
    if title_template(page) is None:
        return False
    edits = set(_get(page, "Fission180TitleEdits", []) or [])
    current = title(page)
    wanted = {
        k: v
        for k, v in auto_title_values(page).items()
        if k in core.AUTO_KEYS and k not in edits and current.get(k) != v
    }
    if wanted:
        set_title(page, wanted, by_hand=False)
        return True
    return False


# ------------------------------------------------------------------ cosmetic lines
def cosmetic(style, make, *args):
    """What TechDraw makes with `make(*args)` (a cosmetic line, circle or arc) drawn in a line
    style. TechDraw 1.1 keeps the style it is given but draws by a line number it takes from a
    preference when the line is made (Decorations/CenterLineStyle, dashed by default): every
    centre line came out dashed instead of dash-dot, a thread's and a breakout's hatching
    dashed instead of solid. The preference says `style` while the line is made."""
    group = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations")
    unset = -99
    before = group.GetInt("CenterLineStyle", unset)
    _note_added(make, args)
    if before == style:
        return make(*args)
    group.SetInt("CenterLineStyle", style)
    try:
        return make(*args)
    finally:
        if before == unset:
            group.RemInt("CenterLineStyle")
        else:
            group.SetInt("CenterLineStyle", before)


_ADDED_LINES = {}  # (document, view) -> the keys (_line_key) of every line ever added to it


def _note_added(make, args):
    view = getattr(make, "__self__", None)
    if view is None or not args:
        return
    second = args[1]
    if hasattr(second, "x"):
        key = _line_key((args[0].x, args[0].y), (second.x, second.y))
    else:
        key = _line_key((args[0].x, args[0].y), float(second))
    _ADDED_LINES.setdefault((view.Document.Name, view.Name), set()).add(key)


def _line_key(a, b):
    """What tells one line from another: its two ends, or a circle's centre and radius."""
    a = (round(a[0], 2) + 0.0, round(a[1], 2) + 0.0)
    if isinstance(b, float):
        return (a, round(b, 2))
    return tuple(sorted((a, (round(b[0], 2) + 0.0, round(b[1], 2) + 0.0))))


def is_added(view, name, edge):
    """An edge of a view that was added to it (a centre mark, a thread, hatching), also one that
    was taken off since and that TechDraw still lists (it has not drawn the view again)."""
    if cosmetic_of(view, name) is not None:
        return True
    try:
        if view.getCenterLineBySelection(name) is not None:
            return True
    except Exception:
        pass
    known = _ADDED_LINES.get((view.Document.Name, view.Name))
    if not known:
        return False
    curve = edge.Curve
    if hasattr(curve, "Radius") and hasattr(curve, "Center"):
        key = _line_key((curve.Center.x, curve.Center.y), float(curve.Radius))
    else:
        ends = [v.Point for v in edge.Vertexes]
        key = _line_key((ends[0].x, ends[0].y), (ends[-1].x, ends[-1].y))
    # (a hole now as wide as its thread was lies where that was drawn: it lost its centre marks and its row in the hole table)
    from . import drawing_drawn

    return key in known and drawing_drawn.lists_taken_off(view)


def edge_counts(view):
    """(visible, hidden) edges of the parts in a view, in TechDraw's order: "Edge0"... are the
    visible ones, then the hidden ones, then what was added (centre marks, centre lines).
    getVisibleEdges has the added ones in it too: with five centre lines on a view five hidden
    edges were taken for visible ones, and an automatic size went to one."""
    _right_now(view)
    visible, hidden = len(view.getVisibleEdges()), len(view.getHiddenEdges())
    last = visible + hidden - 1
    while visible > 0:
        name = "Edge%d" % last
        try:
            edge = view_edge(view, name)
            if edge is None or not is_added(view, name, edge):
                break
        except Exception:
            break
        visible, last = visible - 1, last - 1
    return visible, hidden


def cosmetic_line(view, start, end, style, weight):
    """A cosmetic line on a view (unscaled view coordinates): its tag."""
    return cosmetic(style, view.makeCosmeticLine, start, end, style, weight)


# ------------------------------------------------------------------ views
def _style(view, style, tangent="Full Length"):  # no-tr
    hidden = style in ("Visible and Hidden Edges", "Shaded with Hidden Edges")
    view.HardHidden = hidden
    view.SmoothHidden = hidden and tangent != "Off"
    view.SmoothVisible = tangent != "Off"
    view.SeamVisible = False
    view.SeamHidden = False
    _add(view, "App::PropertyString", "Fission180Style", style)
    _add(view, "App::PropertyString", "Fission180Tangent", tangent)
    _quick_lines(view)


QUICK_EDGES = 1000  # edges of the parts from which an isometric view is drawn the quick way ...
QUICK_FLAT_EDGES = 2500  # ... and any other new view


def _quick_lines(view):
    """TechDraw compares every drawn line with every other one to merge those that lie on each
    other (ScrubCount). Seen from a slant the teeth of a gear are ellipses and splines, slow to
    compare: the isometric view of a two-stage gearbox was not drawn after five minutes, and is
    in 4 seconds without; its other views took twice as long with it. Dimensions sit on merged
    lines: a view that takes them keeps it but for a big assembly, where it is made."""
    try:
        slanted = is_isometric(view)
        if not slanted and page_of(view) is not None:
            return  # (a style change: its dimensions know its lines by number)
        count = 0
        for source in view.Source:
            count += source.Shape.countElement("Edge")
        wanted = 0 if count >= (QUICK_EDGES if slanted else QUICK_FLAT_EDGES) else 1
        if (view.ScrubCount == 0) != (wanted == 0):
            view.ScrubCount = wanted
    except Exception as exc:
        warn("view %s: %s" % (getattr(view, "Label", "?"), exc))


def style_of(view):
    return _get(view, "Fission180Style", "") or (
        "Visible and Hidden Edges" if _get(view, "HardHidden", False) else "Visible Edges"  # no-tr
    )


def tangent_of(view):
    return _get(view, "Fission180Tangent", "") or (
        "Full Length" if _get(view, "SmoothVisible", True) else "Off"  # no-tr
    )


def model_extent(sources, axes):
    """(width, height, depth) of the sources seen along a view's axes (mm at 1:1): the box
    of the parts where they stand in the design, turned into the view.

    (It measured the corner points of each body where the body sits inside its component:
    a disc, which has two corner points on its seam, counted as a line, and a component
    that was moved counted where it was made. The automatic scale came out too big and the
    automatic views lay on one another: book parity report, chapter 10.)"""
    try:
        from . import drawing_box

        box = drawing_box.seen_along([s for s in sources if alive(s)], axes)
        if box is not None:
            return max(1e-3, box.XLength), max(1e-3, box.YLength), max(1e-3, box.ZLength)
    except Exception as exc:
        log("model extent: %s" % exc)
    return 10.0, 10.0, 10.0


def automatic_scale(page, sources, orientation="Front"):
    """The scale a new base view starts at: the largest standard scale at which the view
    and a projected view beside and above it fit the sheet. (The Automatic views take
    automatic_plan's scale: with the isometric view counted in.)"""
    direction, xdir = orientation_axes(orientation, sources)
    axes = core.view_axes(direction, xdir)
    width, height, depth = model_extent(sources, axes)
    x0, y0, x1, y1 = core.drawing_area(standard_of(page), sheet_of(page), layout=layout_of(page))
    gap = 0.12
    return core.fit_scale(
        (width + depth) * (1 + gap), (height + depth) * (1 + gap), x1 - x0, y1 - y0
    )


def automatic_plan(page, sources, orientation="Front", turn=None):
    """core.automatic_layout for this sheet and these parts: the scale and the places of
    the base view and the three views Automatic adds (core.AUTO_KINDS)."""
    direction, xdir = _turned_axes(orientation, turn, sources)
    axes = core.view_axes(direction, xdir)
    width, height, depth = model_extent(sources, axes)
    iso_axes = core.view_axes(*core.projected_axes(axes, "FrontTopRight"))
    iso_w, iso_h, _iso_d = model_extent(sources, iso_axes)
    standard, sheet, layout = standard_of(page), sheet_of(page), layout_of(page)
    x0, y0, x1, y1 = core.frame_rect(standard, sheet)
    titled = _get(page, "Fission180TitleBlock", True)
    return core.automatic_layout(
        (width, height),
        (width, depth),
        (depth, height),
        (iso_w, iso_h),
        core.drawing_area(standard_of(page), sheet_of(page), layout=layout_of(page)),
        _get(page, "ProjectionType", "") or core.projection_of(standard_of(page)),
        whole=(x0 + 8.0, y0 + 8.0, x1 - 8.0, y1 - 8.0),
        title=core.title_block_rect(standard, sheet, layout) if titled else None,
    )


def add_automatic_views(page, sources, storyboard="", configuration="", part=None):
    """Fusion's Automatic views: a base view (Front; a flat pattern from the top), two
    projected views and an isometric one, laid out on the sheet at the scale at which the
    block of four fits (automatic_plan). storyboard: every view shows its end (a drawing
    made From Animation). Returns the four views; Fission180AutoFits on the page says
    whether they fit. (Create Drawing's Automatic and the AI's create_drawing automatic.)
    part: see add_base_view."""
    base = add_base_view(page, sources, 0.0, 0.0, "Front", scale=1.0, part=part)
    if storyboard:
        from . import drawing_exploded

        drawing_exploded.add_exploded(base, storyboard)
    elif configuration:  # (every view shows this configuration of the design)
        from . import drawing_configuration

        drawing_configuration.set_configuration(base, configuration)
    # (the base view's own orientation: a flat pattern is drawn from the top)
    plan = automatic_plan(page, drawing_light.real(base.Source), orientation_of(base), part_turn(base))
    set_scale(base, plan["scale"])
    base.X, base.Y = plan["views"]["Base"]
    views = [base]
    for kind_name in core.AUTO_KINDS:
        x, y = plan["views"][kind_name]
        views.append(add_projected(base, kind_name, x, y))
    plain_isometric(views[-1])
    if len(sources) == 1:
        # Fusion's automatic drawing marks the holes. (Of one part: an assembly's views would be
        # full of its screws' lines, and TechDraw draws each view once more for them.)
        for view in views[:-1]:
            set_auto_marks(view, {"holes": True, "cuts": True})
    _add(page, "App::PropertyBool", "Fission180AutoFits", bool(plan["fits"]))
    return views


def plain_isometric(view):
    """A new isometric view shows visible edges only: with the hidden ones nobody can read it."""
    if is_isometric(view) and style_of(view) == "Visible and Hidden Edges":
        set_view_style(view, "Visible Edges")  # no-tr


def set_place(view, x, y):
    """Put a view's middle at (x, y) on its sheet without TechDraw working out its lines
    again. A move changes nothing a view draws, but X and Y touch it and the next recompute
    ran its whole hidden-line removal once more (wave 8, ai-drawing: a second or so for a
    small assembly, 15 s a view of a 1,000-face one; a Move of a base view took 90 s). So
    the view is marked up to date again, unless something else was already waiting for its
    recompute."""
    waiting = "Touched" in getattr(view, "State", [])
    if abs(_value(view.X) - x) > 1e-9:
        view.X = x
    if abs(_value(view.Y) - y) > 1e-9:
        view.Y = y
    if not waiting and is_view(view):
        try:
            view.purgeTouched()
        except Exception:
            pass


def view_rect(view, margin=0.0):
    """(x0, y0, x1, y1) of what a view draws on the page (mm)."""
    x, y = view_position(view)
    half_w, half_h = view_extent(view)
    return (x - half_w - margin, y - half_h - margin, x + half_w + margin, y + half_h + margin)


def orientation_axes(name, sources=()):
    """(direction, x direction) of a base view of `sources`: its Front is the design's own
    (Set Current View as Front, front.py); a flat pattern lies on XY whatever that is."""
    from . import front

    doc = sources[0].Document if sources and kind(sources[0]) != "FlatPattern" else None
    for label, direction, xdir in core.ORIENTATIONS:
        if label == name:
            return front.direction(doc, direction), front.direction(doc, xdir)
    return core.ORIENTATIONS[0][1], core.ORIENTATIONS[0][2]


PART_AXES = "Fission180PartAxes"  # on a base view: the component whose own axes it is drawn in


def part_turn(view):
    """How the component a view is drawn square to is turned in the design (a base view made
    with `part`, and the views projected from it), or None: a sheet for one arm of a lamp
    shows the arm level whichever way the lamp stands."""
    seen = 0
    while view is not None and seen < 20:
        name = _get(view, PART_AXES, "")
        if name:
            part = view.Document.getObject(name)
            return part.getGlobalPlacement().Rotation if alive(part) else None
        view, seen = _get(view, "Fission180Parent", None), seen + 1
    return None


def _turned_axes(orientation, turn, sources=()):
    direction, xdir = orientation_axes(orientation, sources)
    if turn is None:
        return direction, xdir
    out = []
    for axis in (direction, xdir):
        v = turn.multVec(V(*axis))
        out.append(tuple(round(c, 12) for c in (v.x, v.y, v.z)))
    return tuple(out)


def follow_parts(page):
    """The base views drawn in their part's own axes turn with it when the assembly moves. True
    when one did."""
    changed = False
    for view in all_views(page):
        if not _get(view, PART_AXES, ""):
            continue
        direction, xdir = _turned_axes(orientation_of(view), part_turn(view), drawing_light.real(view.Source))
        way = drawing_sight.look(view.Source, direction, xdir)
        if (way - view.Direction).Length < 1e-7:
            if (V(*xdir) - view.XDirection).Length < 1e-7:
                continue
        view.Direction, view.XDirection = way, V(*xdir)
        drawing_light.settle(view)
        _turn_children(view)
        changed = True
        if not App.GuiUp:
            family = [view] + children_of(view)
            for one in family:
                one.recompute()
            just_drawn(family)
    return changed


def add_base_view(
    page, sources, x, y, orientation="Front", style=None, scale=None, tangent=None, part=None
):
    """The first view of a drawing (Fusion's Base View). part: a component: the view and those
    projected from it stand square to its own axes (part_turn)."""
    doc = page.Document
    if sources and all(kind(s) == "FlatPattern" for s in sources) and orientation == "Front":
        orientation = "Top"  # a flat pattern lies on XY: drawn from the top (sm-flat)
    style = style or "Visible and Hidden Edges"  # no-tr
    tangent = tangent or "Full Length"  # no-tr
    if scale is None:
        scale = automatic_scale(page, sources, orientation)
    turn = part.getGlobalPlacement().Rotation if part is not None else None
    direction, xdir = _turned_axes(orientation, turn, sources)
    view = doc.addObject(PART_VIEW, "BaseView")
    if part is not None:
        _add(view, "App::PropertyString", PART_AXES, part.Name)
    view.Source = list(sources)
    drawing_sight.aim(view, direction, xdir)
    drawing_light.settle(view)
    view.XDirection = V(*xdir)
    view.ScaleType = "Custom"
    view.Scale = scale
    view.X = x
    view.Y = y
    _style(view, style, tangent)
    _mark(view, "BaseView")
    _add(view, "App::PropertyString", "Fission180Orientation", orientation)
    view.Label = "Base View"
    _add_to_page(page, view)
    return view


def set_base_orientation(view, orientation):
    """A base view's orientation; its projected views turn with it."""
    direction, xdir = _turned_axes(orientation, part_turn(view), drawing_light.real(view.Source))
    drawing_sight.aim(view, direction, xdir)
    drawing_light.settle(view)
    view.XDirection = V(*xdir)
    _add(view, "App::PropertyString", "Fission180Orientation", orientation)
    _turn_children(view)


def _turn_children(view):
    for child in children_of(view):
        child_kind = _get(child, "Fission180Kind", "")
        if not child_kind:
            continue
        if child_kind == AUXILIARY:
            info = _auxiliary_info(view, auxiliary_line_of(child))
            if info is None:
                continue
            direction, xdir, _normal = core.section_axes(axes_of(view), info)
        else:
            direction, xdir = core.projected_axes(axes_of(view), child_kind)
        drawing_sight.aim(child, direction, xdir)
        drawing_light.settle(child)
        child.XDirection = V(*xdir)
        _turn_children(child)


def seen_from(view):
    """What a view looks at, in a word: a projected view's own side ("Top"), a base view's
    orientation, "" for a section or detail (every projected view said "Front")."""
    side = _get(view, "Fission180Kind", "")
    if side:
        return "Isometric" if core.is_iso_kind(side) else side
    return orientation_of(view) if kind(view) == "BaseView" else ""


def orientation_of(view):
    return _get(view, "Fission180Orientation", "") or "Front"


def is_isometric(view):
    """A view looking at the design from a slant (Home, or an isometric projected view):
    its lengths are foreshortened, so Fusion does not dimension it. A section is a true
    view of its cut whatever its direction; a detail is what its parent is."""
    if is_section(view) or is_auxiliary(view):
        return False  # (an auxiliary view shows its slanted face's true size)
    if view.TypeId == DETAIL:
        parent = view.BaseView
        return is_isometric(parent) if alive(parent) else False
    d = view.Direction
    turn = part_turn(view)
    if turn is not None:
        d = turn.inverted().multVec(d)
    big = [abs(c) for c in (d.x, d.y, d.z) if abs(c) > 1e-6]
    return len(big) > 1


OWN_STYLE = "Fission180OwnStyle"
OWN_SCALE = "Fission180OwnScale"


def _family(view, own=None):
    """A view and the views that take a setting from it: the projected views made from it
    at any depth, and a broken view's hidden original (it stands for the same view) or an
    original's broken stand-in. `own` (OWN_STYLE / OWN_SCALE): a projected view whose
    setting was changed on itself keeps it, and so do the views made from it (Fusion: "if
    you override a property in the projected view, it will not update when the base view
    changes")."""
    found = []

    def visit(v):
        if any(same(v, f) for f in found):
            return
        found.append(v)
        for child in children_of(v):
            if not (own and _get(child, own, False)):
                visit(child)
        original = _get(v, "Fission180BrokenOf", None)
        if v.TypeId == BROKEN and alive(original):
            visit(original)
        for user in getattr(v, "InList", []):
            if user.TypeId == BROKEN and same(_get(user, "Fission180BrokenOf", None), v):
                visit(user)

    visit(view)
    return found


def _set_own(view, own):
    """A projected view's setting changed on itself: it no longer follows its parent's."""
    targets = [view]
    original = _get(view, "Fission180BrokenOf", None)
    if view.TypeId == BROKEN and alive(original):
        targets.append(original)
    for target in targets:
        if alive(_get(target, "Fission180Parent", None)):
            _add(target, "App::PropertyBool", own, True)


def set_view_style(view, style, tangent=None):
    """Style of a view; its projected views follow (Fusion: projected views inherit their
    parent's properties), except those whose style was set on them."""
    tangent = tangent or tangent_of(view)
    _set_own(view, OWN_STYLE)
    for target in _family(view, OWN_STYLE):
        _style(target, style, tangent)


def _part_half(view):
    """(half the width, half the height) of the part in a view, at 1:1. From the design: the
    lines on the sheet can still be those of the scale before (a scale being typed), and
    then say ten times too much."""
    if view.TypeId == DETAIL:
        return (_value(view.Radius),) * 2
    if view.TypeId == BROKEN:  # (shorter than its part)
        return tuple(v / (scale_of(view) or 1.0) for v in view_extent(view))
    width, height, _depth = model_extent(_view_sources(view), axes_of(view))
    turn = math.radians(rotation_of(view))
    c, s = abs(math.cos(turn)), abs(math.sin(turn))
    return (width * c + height * s) / 2.0, (width * s + height * c) / 2.0


TURN_BASE = (
    "Fission180TurnBase"  # {"type", "angle"}: what a dimension measures along, and at which turn
)


def turn_dimensions(view, degrees):
    """Before a view is turned by `degrees` more: its dimensions turn with it. TechDraw measures
    "horizontal" along the paper: a length of 80 read 0 on a view turned by 90 degrees. A
    quarter turn makes a horizontal dimension a vertical one; at another angle it is taken
    along the edge itself, or hidden while that would say something else (a sentence says so).
    Returns how many are hidden so."""
    page = page_of(view)
    if page is None or abs(degrees) < 1e-9:
        return 0
    hidden = 0
    now = rotation_of(view)
    for dim in annotations(page):
        if kind(dim) == "DrawingAnnotation":
            hidden += _turn_annotation(dim, view, now, degrees)
            continue
        if dim.TypeId != DIMENSION or not dim.References2D:
            continue
        if not same(dim.References2D[0][0], view):
            continue
        dim.X, dim.Y = core.turned((_value(dim.X), _value(dim.Y)), degrees)
        try:
            base = json.loads(_get(dim, TURN_BASE, "") or "null")
        except ValueError:
            base = None
        if base is None:
            if dim.Type not in ("DistanceX", "DistanceY"):
                continue
            base = {"type": dim.Type, "angle": now, "along": _runs_along(dim)}
        turn = (now + degrees - base["angle"]) % 180.0
        swapped = {"DistanceX": "DistanceY", "DistanceY": "DistanceX"}[base["type"]]
        show = True
        if min(turn, 180.0 - turn) < 1e-6:
            dim.Type, base_text = base["type"], ""
        elif abs(turn - 90.0) < 1e-6:
            dim.Type, base_text = swapped, json.dumps(base)
        else:
            show, base_text = bool(base["along"]), json.dumps(base)
            if show:
                dim.Type = "Distance"
        _add(dim, "App::PropertyString", TURN_BASE, base_text)
        _show_turned(dim, show)
        hidden += not show
    return hidden


def _show_turned(obj, show):
    if show == bool(_get(obj, "Fission180TurnHidden", False)):
        _add(obj, "App::PropertyBool", "Fission180TurnHidden", not show)
        _set_shown(obj, show)


def _turn_annotation(obj, view, now, degrees):
    """The text of an annotation on a view goes round with it; an ordinate measures along the
    other way of the paper after a quarter turn (1 when it cannot be shown at that angle)."""
    from . import drawing_annot

    data = drawing_annot.annotation_data(obj)
    if not (data.get("off") and data.get("anchor")):
        return 0
    if not same(drawing_annot.annotation_view(obj, data), view):
        return 0
    data["off"] = list(core.turned(data["off"], degrees))
    show = True
    if data.get("kind") == "ordinate":
        base = data.get("turn") or {"axis": data.get("axis", "x"), "angle": now}
        turn = (now + degrees - base["angle"]) % 180.0
        if min(turn, 180.0 - turn) < 1e-6:
            data["axis"] = base["axis"]
            data.pop("turn", None)
        else:
            data["turn"] = base
            show = abs(turn - 90.0) < 1e-6
            if show:
                data["axis"] = "y" if base["axis"] == "x" else "x"
        _show_turned(obj, show)
    drawing_annot.save(obj, data)
    return 0 if show else 1


def turn_message(hidden):
    if not hidden:
        return ""
    return trn(
        "{n} dimension measured straight across the view cannot be shown at this angle: hidden "
        "until the view is turned by a multiple of 90 degrees again.",
        "{n} dimensions measured straight across the view cannot be shown at this angle: hidden "
        "until the view is turned by a multiple of 90 degrees again.",
        hidden,
    )


def _runs_along(dim):
    """True when a horizontal or vertical dimension says the straight distance too (its edge
    or its two points run that way)."""
    value = dimension_value(dim)
    infos = []
    for view, names in dim.References2D:
        for name in names if isinstance(names, (list, tuple)) else (names,):
            infos.append(edge_info(view, name))
    if value is None or None in infos:
        return False
    if len(infos) == 1 and infos[0]["kind"] == "line":
        a, b = infos[0]["p1"], infos[0]["p2"]
    elif len(infos) == 2 and all(i["kind"] == "vertex" for i in infos):
        a, b = infos[0]["point"], infos[1]["point"]
    elif len(infos) == 2 and all(i["kind"] == "line" for i in infos):
        return True  # (two edges side by side: the distance between them)
    else:
        return False
    return abs(math.hypot(b[0] - a[0], b[1] - a[1]) - value) < 1e-6


def _keep_apart(view, scale):
    """Before a view takes a new scale: its dimensions, ordinates and leaders' texts stay as
    far from the part on the paper as they are (one inside the part keeps its place on it).
    They kept their place on the sheet: at twice the scale the dimensions stood on the bigger
    part's own lines."""
    old = scale_of(view)
    page = page_of(view)
    if page is None or not old or abs(scale - old) < 1e-9 or not has_geometry(view):
        return
    from . import drawing_annot

    from . import drawing_carry

    half = [v * old for v in _part_half(view)]
    for obj in annotations(page):
        try:
            if obj.TypeId == DIMENSION and obj.References2D:
                if same(obj.References2D[0][0], view):
                    place = (_value(obj.X), _value(obj.Y))
                    obj.X, obj.Y = core.at_new_scale(place, half, scale / old)
                    if view.TypeId == BROKEN:
                        drawing_carry.at_new_scale(obj, half, scale / old)
            elif drawing_annot.is_annotation(obj):
                data = drawing_annot.annotation_data(obj)
                if (
                    data.get("off")
                    and data.get("anchor")
                    and (same(drawing_annot.annotation_view(obj, data), view))
                ):
                    data["off"] = list(core.at_new_scale(data["off"], half, scale / old))
                    drawing_annot.save(obj, data)
        except Exception as exc:
            log("%s at the new scale: %s" % (getattr(obj, "Label", "?"), exc))


def set_scale(view, scale):
    """Scale of a view; its projected views follow, except those whose scale was set on
    them (Fusion's Drawing View dialog has Scale for a projected view too)."""
    if not scale > 0:
        raise DrawingError(tr("The scale of a view must be more than 0."))
    _set_own(view, OWN_SCALE)
    for target in _family(view, OWN_SCALE):
        _keep_apart(target, scale)
        target.ScaleType = "Custom"
        target.Scale = scale
        if target.TypeId == DETAIL:
            target.Label = detail_caption(target)
            apply_caption(target)


def add_projected(parent, kind_name, x, y):
    """A projected view of `parent` (Fusion's Projected View) at page point (x, y)."""
    page = page_of(parent)
    doc = parent.Document
    existing = [v for v in children_of(parent) if _get(v, "Fission180Kind", "") == kind_name]
    if existing:
        raise DrawingError(tr("There is already a {side} view of that view.", side=_kind_label(kind_name)))
    direction, xdir = core.projected_axes(axes_of(parent), kind_name)
    view = doc.addObject(PART_VIEW, "ProjectedView")
    view.Source = _view_sources(parent)  # (not a breakout's trimmed copy)
    clip = _get(parent, "Fission180DepthClip", None)
    if core.is_iso_kind(kind_name) and has_breakout(parent) and alive(clip):
        # Fusion: an isometric view made from a view with a breakout shows its cut
        _add(view, "App::PropertyLinkListGlobal", "Fission180CutSources", _view_sources(parent))
        view.Source = [clip]
    else:
        from . import drawing_exploded

        drawing_exploded.inherit(parent, view)  # (an exploded view's projections too)
    drawing_sight.aim(view, direction, xdir)
    drawing_light.settle(view)
    view.XDirection = V(*xdir)
    view.ScaleType = "Custom"
    view.Scale = scale_of(parent)
    view.X = x
    view.Y = y
    _style(view, style_of(parent), tangent_of(parent))
    _mark(view, "ProjectedView")
    _add(view, "App::PropertyLink", "Fission180Parent", parent)
    _add(view, "App::PropertyString", "Fission180Kind", kind_name)
    px, py = view_position(parent)
    _add(view, "App::PropertyFloatList", "Fission180Offset", [x - px, y - py])
    view.Label = "%s View" % _kind_label(kind_name)
    _add_to_page(page, view)
    return view


AUXILIARY = "Auxiliary"  # Fission180Kind of an auxiliary view


def is_auxiliary(view):
    return _get(view, "Fission180Kind", "") == AUXILIARY


def auxiliary_line_of(view):
    """(p1, p2, side) of an auxiliary view: the parent's edge it looks square to and a
    point on the side it stands (parent view coordinates), or None."""
    try:
        p1, p2, side = json.loads(view.Fission180AuxLine)
        return tuple(p1), tuple(p2), tuple(side)
    except Exception:
        return None


def _auxiliary_info(parent, line):
    """section_line of an auxiliary view's edge. Whatever the drawing's projection, the
    view shows the part as seen from the side it stands on: moving away from a slanted
    face shows that face (in first angle projection it would have shown its back, and the
    face's true shape only with the view across the parent)."""
    if line is None:
        return None
    return core.section_line(line[0], line[1], line[2], "Third angle")  # no-tr


def add_auxiliary(parent, p1, p2, place):
    """Fusion's Auxiliary View: `parent` seen square to the line p1-p2 (a straight edge of
    the view, parent view coordinates, unscaled), so a slanted face that the parent shows
    foreshortened shows its true shape. The view goes on the side of the page point
    `place`, lined up with the parent across the line (it slides only away from it); like
    a projected view it takes the parent's style and scale. It shows the part as seen
    from the side it stands on (_auxiliary_info)."""
    page = page_of(parent)
    doc = parent.Document
    if parent.TypeId not in (PART_VIEW, ITEM) or is_isometric(parent):
        raise DrawingError(
            tr("Pick an edge of a base, projected or auxiliary view seen square (not an "
            "isometric, section or detail view).")
        )
    side = page_to_local(parent, place)
    info = _auxiliary_info(parent, (p1, p2, side))
    if info is None:
        raise DrawingError(tr("Pick a straight edge of the view (the line has no length)."))
    reach = (side[0] - info["mid"][0]) * info["n"][0] + (side[1] - info["mid"][1]) * info["n"][1]
    if abs(reach) < 1e-6:
        raise DrawingError(tr("Move off the edge to the side the view should stand on, then click."))
    direction, xdir, _normal = core.section_axes(axes_of(parent), info)
    view = doc.addObject(PART_VIEW, "AuxiliaryView")
    view.Source = _view_sources(parent)
    from . import drawing_exploded

    drawing_exploded.inherit(parent, view)
    drawing_sight.aim(view, direction, xdir)
    drawing_light.settle(view)
    view.XDirection = V(*xdir)
    view.ScaleType = "Custom"
    view.Scale = scale_of(parent)
    _style(view, style_of(parent), tangent_of(parent))
    _mark(view, "AuxiliaryView")
    _add(view, "App::PropertyLink", "Fission180Parent", parent)
    _add(view, "App::PropertyString", "Fission180Kind", AUXILIARY)
    _add(
        view,
        "App::PropertyString",
        "Fission180AuxLine",
        json.dumps([list(p1)[:2], list(p2)[:2], list(side)[:2]]),
    )
    axis = _axis_of(view)
    px, py = view_position(parent)
    along = (place[0] - px) * axis[0] + (place[1] - py) * axis[1]
    shift = _axis_shift(view)
    offset = [shift[0] + axis[0] * along, shift[1] + axis[1] * along]
    view.X = px + offset[0]
    view.Y = py + offset[1]
    _add(view, "App::PropertyFloatList", "Fission180Offset", offset)
    view.Label = "Auxiliary View"
    _add_to_page(page, view)
    return view


def _axis_shift(view):
    """Where across its axis a view stands from its parent's middle (page mm): (0, 0) but
    for an auxiliary view, which is lined up with its parent point by point along the
    picked edge: the middles of the two views lie apart along the edge by as much as the
    middles of what they show do."""
    if not is_auxiliary(view):
        return (0.0, 0.0)
    try:
        parent = parent_of(view)
        line = auxiliary_line_of(view)
        # (keep_aligned asks while a view is dragged, ten times a second: the two middles
        # come from the parts' boxes, worked out again only when something they depend on
        # changed)
        key = _shift_key(view, parent, line)
        if key is not None and _SHIFTS.get((view.Document.Name, view.Name), (None,))[0] == key:
            return _SHIFTS[(view.Document.Name, view.Name)][1]
        info = _auxiliary_info(parent, line)
        t = info["t"]
        x, y, _d = axes_of(parent)
        big_t = core.v_add(core.v_mul(x, t[0]), core.v_mul(y, t[1]))
        cc, cp = centre_of(view), centre_of(parent)
        apart = sum((cc[i] - cp[i]) * big_t[i] for i in range(3)) * (scale_of(parent) or 1.0)
        page_t = _page_dir(parent, t)
        shift = (page_t[0] * apart, page_t[1] * apart)
        if key is not None:
            _SHIFTS[(view.Document.Name, view.Name)] = (key, shift)
        return shift
    except Exception as exc:
        log("auxiliary view %s: %s" % (getattr(view, "Label", "?"), exc))
        return (0.0, 0.0)


_SHIFTS = {}  # (document, auxiliary view) -> (_shift_key, shift)


def _shift_key(view, parent, line):
    """What an auxiliary view's shift depends on: the two views' axes, scales and turns,
    its edge, and the parts (their shapes and where they stand)."""
    try:
        from . import shape_id

        parts = []
        for src in list(getattr(view, "Source", []) or []):
            if alive(src):
                parts.append((src.Name, shape_id.of(src.Shape), str(src.getGlobalPlacement())))
        return (
            tuple(axes_of(view)),
            tuple(axes_of(parent)),
            scale_of(view),
            scale_of(parent),
            _value(getattr(parent, "Rotation", 0.0)),
            tuple(map(tuple, line)),
            tuple(parts),
        )
    except Exception:
        return None


def _page_dir(view, d):
    """A direction in a view's own coordinates on the page (the view may be turned)."""
    a = local_to_page(view, (0.0, 0.0))
    b = local_to_page(view, (d[0], d[1]))
    length = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
    return ((b[0] - a[0]) / length, (b[1] - a[1]) / length)


def _axis_of(view):
    """The page direction a view may slide along from its parent (None: free)."""
    child_kind = _get(view, "Fission180Kind", "")
    if child_kind in ("Right", "Left"):
        return (1.0, 0.0)
    if child_kind in ("Top", "Bottom"):
        return (0.0, 1.0)
    if child_kind == AUXILIARY:
        parent = parent_of(view)
        line = auxiliary_line_of(view)
        if parent is not None and line is not None:
            info = core.section_line(line[0], line[1], line[2], "Third angle")  # no-tr
            if info is not None:
                return _page_dir(parent, info["n"])
        return None
    if is_section(view):
        line = section_line_of(view)
        parent = parent_of(view)
        if line is not None and parent is not None:
            info = core.section_line(line[0], line[1], line[2], "Third angle")  # no-tr
            if info is not None:
                return info["n"]
    return None


_LAST = {}  # (document, view) -> last page position seen by keep_aligned


def keep_aligned(page):
    """Projected and section views stay lined up with their parent (Fusion): the parent
    moved -> they move with it; one of them moved -> it slides along its axis only."""
    changed = False
    doc_name = page.Document.Name
    views = all_views(page)
    for view in views:
        parent = _get(view, "Fission180Parent", None) if view.TypeId != DETAIL else None
        if is_section(view):
            parent = _get(view, "BaseView", None)
        if not alive(parent):
            continue
        axis = _axis_of(view)
        if axis is None and is_section(view):
            continue
        px, py = view_position(parent)
        cx, cy = view_position(view)
        offset = list(_get(view, "Fission180Offset", []) or [])
        if len(offset) != 2:
            offset = [cx - px, cy - py]
        last_p = _LAST.get((doc_name, parent.Name))
        last_c = _LAST.get((doc_name, view.Name))
        parent_moved = last_p is not None and (
            abs(last_p[0] - px) > 1e-7 or abs(last_p[1] - py) > 1e-7
        )
        child_moved = last_c is not None and (
            abs(last_c[0] - cx) > 1e-7 or abs(last_c[1] - cy) > 1e-7
        )
        if child_moved and not parent_moved:
            offset = [cx - px, cy - py]
        if axis is not None:
            shift = _axis_shift(view)
            along = (offset[0] - shift[0]) * axis[0] + (offset[1] - shift[1]) * axis[1]
            offset = [shift[0] + axis[0] * along, shift[1] + axis[1] * along]
        if list(_get(view, "Fission180Offset", []) or []) != offset:
            _add(view, "App::PropertyFloatList", "Fission180Offset", offset)
        tx, ty = px + offset[0], py + offset[1]
        if abs(tx - cx) > 1e-7 or abs(ty - cy) > 1e-7:
            set_place(view, tx, ty)
            changed = True
    for view in all_views(page):
        _LAST[(doc_name, view.Name)] = view_position(view)
    return changed


def _kind_label(kind):
    names = {
        "FrontTopRight": tr("Isometric (top right)"),
        "FrontTopLeft": tr("Isometric (top left)"),
        "FrontBottomRight": tr("Isometric (bottom right)"),
        "FrontBottomLeft": tr("Isometric (bottom left)"),
        "Top": tr("Top", about="view"),
        "Bottom": tr("Bottom", about="view"),
        "Left": tr("Left", about="view"),
        "Right": tr("Right", about="view"),
    }
    return names.get(kind, kind)


def _drawing_sheets(page):
    try:
        from . import drawing_sheets

        return drawing_sheets.sheets(page) or [page]
    except Exception:
        return [page]


def used_labels(page, but=None):
    """The section and detail letters a drawing uses, on every sheet (a section on sheet 2
    was lettered A again beside sheet 1's SECTION A-A). `but`: a view left out."""
    labels = []
    for sheet in _drawing_sheets(page):
        for view in all_views(sheet):
            if but is not None and same(view, but):
                continue
            for prop in ("SectionSymbol", "Reference"):
                value = _get(view, prop, "")
                if value:
                    labels.append(value)
    return labels


def _free_label(page, label=None):
    """The letter a new section or detail gets: `label` when no view of the drawing has it
    (else refused), the next free one without it."""
    if not label:
        return core.next_label(used_labels(page))
    owner = label_owner(page, label)
    if owner:
        raise DrawingError(tr("{view} already has the letter {letter}: choose another.", view=owner, letter=label))
    return str(label).strip().upper()


def label_owner(page, text, but=None):
    """The caption of the view of the drawing that already has the letter `text` (another
    than `but`), or None."""
    text = str(text or "").strip().upper()
    for sheet in _drawing_sheets(page):
        for view in all_views(sheet):
            if but is not None and same(view, but):
                continue
            for prop in ("SectionSymbol", "Reference"):
                if str(_get(view, prop, "") or "").strip().upper() == text:
                    return view.Label
    return None


def add_section(parent, p1, p2, side, position, label=None, scale=None, points=None, depth=None):
    """Section View: cut along the line p1-p2 (parent view coordinates) and look from the
    side the view is placed on (third angle) or from the other side (first angle).

    points: the whole cut line when it has bends (Fusion's half, offset and aligned
    sections): TechDraw's complex section cuts along it (the first segment sets the
    viewing direction). depth: ("Full" | "Slice" | "Distance", mm)."""
    page = page_of(parent)
    doc = parent.Document
    projection = page.ProjectionType
    pts = core.simplify_line([tuple(p) for p in (points or [p1, p2])])
    if len(pts) < 2:
        raise DrawingError(tr("Click at least two points for the cut line."))
    p1, p2 = pts[0], pts[1]
    line = core.section_line(p1, p2, side, projection)
    if line is None or math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-3:
        raise DrawingError(tr("The section line has no length: click two different points."))
    section_kind = core.section_kind(pts)
    if section_kind is None:
        raise DrawingError(tr("Two points of the cut line are the same: click different points."))
    axes = axes_of(parent)
    direction, xdir, normal = core.section_axes(axes, line)
    mid = line["mid"]
    middle = centre_of(parent)
    origin = core.to_model(axes, middle, mid[0], mid[1])
    if not _line_cuts(parent, pts, axes, middle):
        # (an empty section view was made: TechDraw had nothing to draw)
        raise DrawingError(
            tr("The cut line does not cross the part: draw it across the part (a section view "
            "shows what the line cuts).")
        )
    label = _free_label(page, label)
    complex_cut = len(pts) > 2
    if depth is not None and depth[0] != "Full":
        # (refused before anything is made)
        if depth[0] not in DEPTH_MODES:
            raise DrawingError(tr("Choose Full, Slice or Distance."))
        if depth[0] == "Distance" and (depth[1] if len(depth) > 1 else 0.0) <= 0:
            raise DrawingError(tr("Type how far behind the cut the section shows (more than 0)."))
    section = doc.addObject(COMPLEX if complex_cut else SECTION, "Section")
    section.Source = _view_sources(parent)
    section.Direction = V(*direction)
    section.XDirection = V(*xdir)
    section.SectionNormal = V(*normal)
    section.SectionOrigin = V(*origin)
    section.SectionDirection = "Aligned"
    section.SectionSymbol = label
    section.ScaleType = "Custom"
    section.Scale = scale if scale else scale_of(parent)
    section.X = position[0]
    section.Y = position[1]
    if complex_cut:
        profile = _plane_sketch(parent, "SectionLine", list(zip(pts, pts[1:])), "DrawingProfile")
        section.CuttingToolWireObject = profile
        section.ProjectionStrategy = "Aligned" if section_kind == "Aligned" else "Offset"
    _hatch(section)
    _add_to_page(page, section)
    section.BaseView = parent
    _mark(section, "CutView")  # (a "Section" type would be an analysis in the browser)
    _add(section, "App::PropertyStringList", "Fission180Line", [json.dumps([p1, p2, side])])
    _add(section, "App::PropertyString", "Fission180Points", json.dumps([list(p) for p in pts]))
    _add(section, "App::PropertyString", "Fission180SectionKind", section_kind)
    px, py = view_position(parent)
    _add(
        section, "App::PropertyFloatList", "Fission180Offset", [position[0] - px, position[1] - py]
    )
    # Fusion's section views show no hidden edges by default
    style = {"Visible and Hidden Edges": "Visible Edges", "Shaded with Hidden Edges": "Shaded"}  # no-tr
    _style(section, style.get(style_of(parent), style_of(parent)), tangent_of(parent))
    section.Label = section_caption(label)
    apply_caption(section)  # written under the view, also in the PDF
    from . import drawing_cut

    drawing_cut.start_uncut(section)  # (fasteners are drawn whole, as in Fusion)
    if complex_cut:
        # TechDraw draws a complex section's arrows on the parent with the part's size it
        # works out when the section computes, 0 until then: a repaint of the parent before
        # that (the recompute's progress lets the window paint between the parent and the
        # section) failed: "Complex section failed to create circular arc to close profile"
        # (drawing2_reopen failed 2 runs of 3 on develop, 2026-12-18). It computes now.
        try:
            profile.recompute()
            section.recompute()
        except Exception as exc:
            warn("section %s: %s" % (section.Label, exc))
        if section_kind == "Aligned":
            wait_for_detail_cuts()
    if depth is not None and depth[0] != "Full":
        set_section_depth(section, depth[0], depth[1] if len(depth) > 1 else 0.0)
    from . import drawing_spots

    drawing_spots.record(section)  # (it goes on cutting the hole its line went through)
    return section


def _line_cuts(parent, pts, axes, middle):
    """True when a section line (parent view coordinates) cuts a part the view shows: the
    plane through one of its segments, along the view's direction, meets a part."""
    shapes = []
    from . import bodies

    for src in _view_sources(parent):
        try:
            shape = bodies.global_shape(src)
        except Exception:
            shape = getattr(src, "Shape", None)
        if shape is not None and not shape.isNull():
            shapes.append(shape)
    if not shapes:
        return True  # (nothing to tell: TechDraw decides)
    d = V(*axes[2])
    for a, b in zip(pts, pts[1:]):
        pa = V(*core.to_model(axes, middle, a[0], a[1]))
        pb = V(*core.to_model(axes, middle, b[0], b[1]))
        n = (pb - pa).cross(d)
        if n.Length < 1e-12:
            continue
        n.normalize()
        for shape in shapes:
            try:
                if shape.slice(n, n.dot(pa)):
                    return True
            except Exception:
                return True  # (cannot tell: let TechDraw cut)
    return False


def section_points(section):
    """The cut line's points (parent view coordinates)."""
    try:
        pts = json.loads(_get(section, "Fission180Points", "") or "[]")
        if len(pts) >= 2:
            return [tuple(p) for p in pts]
    except ValueError:
        pass
    line = section_line_of(section)
    return [line[0], line[1]] if line else []


def section_kind_of(section):
    return _get(section, "Fission180SectionKind", "") or core.section_kind(section_points(section))


def _plane_sketch(view, name, segments, fission180_type):
    """A hidden sketch in a view's plane through its centre holding line segments given in
    the view's own coordinates (TechDraw's break lines and complex section profiles must
    be sketches lying square to the view)."""
    import Part
    import Sketcher  # noqa: F401

    doc = view.Document
    xa, ya, da = axes_of(view)
    centre = centre_of(view)
    matrix = App.Matrix(
        xa[0],
        ya[0],
        da[0],
        centre[0],
        xa[1],
        ya[1],
        da[1],
        centre[1],
        xa[2],
        ya[2],
        da[2],
        centre[2],
        0.0,
        0.0,
        0.0,
        1.0,
    )
    sketch = doc.addObject("Sketcher::SketchObject", name)
    sketch.Placement = App.Placement(matrix)
    for a, b in segments:
        sketch.addGeometry(Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0)))
    _set_shown(sketch, False)
    _mark(sketch, fission180_type)
    return sketch


# ------------------------------------------------------------------ section depth
DEPTH_MODES = (tr("Full", about="section view"), tr("Slice", about="section view"), tr("Distance"))
SLICE_DEPTH = 0.01  # mm behind the cut a Slice keeps (only the cut faces show)


def section_depth(section):
    """(mode, distance) of a section view (Fusion's Section Depth)."""
    try:
        data = json.loads(_get(section, "Fission180Depth", "") or "{}")
    except ValueError:
        data = {}
    mode = data.get("mode", "Full")
    return (mode if mode in DEPTH_MODES else "Full"), float(data.get("value", 0.0) or 0.0)


def set_section_depth(section, mode, value=0.0):
    """Fusion's Section Depth: Full shows everything behind the cut; Slice only what the
    cut line cuts through; Distance what lies up to `value` mm behind it (behind each run
    of a line with bends: drawing_bent.py). TechDraw draws
    everything behind its cut: the lines that lie deeper are switched off
    (drawing_depth.py)."""
    from . import drawing_depth

    if mode not in DEPTH_MODES:
        raise DrawingError(tr("Choose Full, Slice or Distance."))
    if mode == "Distance" and value <= 0:
        raise DrawingError(tr("Type how far behind the cut the section shows (more than 0)."))
    _add(
        section,
        "App::PropertyString",
        "Fission180Depth",
        json.dumps({"mode": mode, "value": value}),
    )
    drawing_depth.refresh(section, force=True)
    return section


def refresh_depth(view):
    """A Slice / Distance section follows the design: the lines beyond its depth are
    worked out again when its lines or the parts changed. True when it changed."""
    from . import drawing_cut, drawing_depth, drawing_drawn

    if view.TypeId == DETAIL:
        if drawing_drawn.lost(view) or drawing_drawn.lost(view.BaseView):
            return False  # (it is drawn first)
        return drawing_cut.refresh(view)
    if not is_section(view):
        return False

    with drawing_drawn.looked_at([view]), drawing_depth.one_look():
        changed = drawing_depth.refresh(view)
        return drawing_cut.refresh(view) or changed  # (its hatching, its parts left whole)


def _hatch(section):
    """Fusion hatches cut faces with 45 degree lines (ANSI31)."""
    try:
        path = os.path.join(App.getResourceDir(), "Mod", "TechDraw", "PAT", HATCH_FILE)
        if os.path.isfile(path):
            section.CutSurfaceDisplay = "PatHatch"
            section.FileGeomPattern = path
            section.NameGeomPattern = HATCH_NAME
            section.HatchScale = 1.0
    except Exception as exc:
        warn("section hatch: %s" % exc)


def section_caption(label):
    """What the drawing writes under a section view (Fusion: SECTION A-A)."""
    return "SECTION %s-%s" % (label, label)


def detail_caption(detail):
    """What the drawing writes under a detail view: its letter and its scale."""
    return "DETAIL %s (%s)" % (detail.Reference, core.format_scale(scale_of(detail)))


def default_caption(view):
    """What a view's label says unless a person typed another text: SECTION A-A, DETAIL
    B (2:1), or the view's name."""
    if is_section(view):
        return section_caption(view.SectionSymbol)
    if view.TypeId == DETAIL:
        return detail_caption(view)
    return view.Label


def view_label(view):
    return _get(view, "Fission180ViewLabel", "") or default_caption(view)


def label_shown(view):
    """Fusion shows the labels of section and detail views, not of the others, until a
    person changes that."""
    if "Fission180LabelShown" in view.PropertiesList:
        return bool(view.Fission180LabelShown)
    return is_section(view) or view.TypeId == DETAIL


def set_view_label(view, text=None, shown=None):
    """Edit a view's label (Fusion's View Label): its text and whether it shows."""
    if text is not None:
        text = text.strip()
        _add(
            view,
            "App::PropertyString",
            "Fission180ViewLabel",
            "" if text == default_caption(view) else text,
        )
    if shown is not None:
        _add(view, "App::PropertyBool", "Fission180LabelShown", bool(shown))
    apply_caption(view)


CUT_OFF = "Fission180CutOff"  # (on a section: its cut line lies off the part now)


def apply_caption(view):
    want = view_label(view) if label_shown(view) else ""
    if _get(view, CUT_OFF, False):
        want = "%s (cut line off the part)" % view_label(view)  # no-tr (written on the sheet)
    wrong = _wrong_configuration(view)
    if wrong:
        want = "%s (%s)" % (view_label(view), wrong)
    if _get(view, "Caption", None) != want:
        view.Caption = want


def _wrong_configuration(view):
    """Why a view of a configuration does not show what the table says now, or ""."""
    try:
        from . import drawing_configuration

        return drawing_configuration.wrong_words(view)
    except Exception as exc:
        warn("caption of %s: %s" % (view.Label, exc))
        return ""


def section_line_of(section):
    try:
        p1, p2, side = json.loads(section.Fission180Line[0])
        return tuple(p1), tuple(p2), tuple(side)
    except Exception:
        return None


def add_detail(parent, centre, radius, position, label=None, scale=None):
    """Detail View: the part of the parent inside a circle (parent coordinates), larger."""
    page = page_of(parent)
    doc = parent.Document
    if radius <= 1e-6:
        raise DrawingError(tr("Make the circle bigger: drag away from its centre."))
    if not _circle_shows_part(parent, centre, radius):
        # (TechDraw made an invalid detail view: an error in the Report view, a red view)
        raise DrawingError(tr("The circle shows nothing of the part: put it over the part's lines."))
    label = _free_label(page, label)
    detail = doc.addObject(DETAIL, "Detail")
    detail.Source = _view_sources(parent)
    detail.Direction = parent.Direction
    detail.XDirection = parent.XDirection
    detail.AnchorPoint = V(centre[0], centre[1], 0)
    detail.Radius = radius
    detail.Reference = label
    detail.ScaleType = "Custom"
    detail.Scale = scale if scale else scale_of(parent) * core.DEFAULT_DETAIL_FACTOR
    detail.X = position[0]
    detail.Y = position[1]
    _add_to_page(page, detail)
    detail.BaseView = parent
    _mark(detail, "DetailView")
    _style(detail, style_of(parent), tangent_of(parent))
    detail.Label = detail_caption(detail)
    apply_caption(detail)
    from . import drawing_spots

    drawing_spots.record(detail)  # (it stays on the hole or corner it was put on)
    from . import drawing_letters

    drawing_letters.settle(parent)
    return detail


def _circle_shows_part(parent, centre, radius):
    """True when a detail circle (parent view coordinates, unscaled) holds some of what the
    view draws: one of its lines comes inside the circle, or the part is under its centre."""
    import Part

    s = scale_of(parent) or 1.0
    edges = [unturned(parent, e) for e in _visible_edges_local(parent)]
    if not edges:
        return True  # (not drawn yet: nothing to tell)
    tip = Part.Vertex(V(centre[0] * s, centre[1] * s, 0.0))
    for edge in edges:
        try:
            if edge.distToShape(tip)[0] < radius * s:
                return True
        except Exception:
            return True
    return component_at(parent, centre) is not None


def _part_span(view, axis):
    """(first, last) place of the part's own lines along the view's axis (0 across, 1 up)."""
    from . import drawing_carry

    try:
        return drawing_carry.span_of(view, axis)
    except ValueError:
        return None  # (not drawn yet)


def add_break(view, a, b, gap=None):
    """Break View: the part of a view between a and b (view coordinates) is taken out and
    the two ends move together. TechDraw does this with a broken view that stands in for
    the original one (kept hidden, so removing the break brings it back)."""
    page = page_of(view)
    doc = view.Document
    if view.TypeId == BROKEN:
        raise DrawingError(tr("This view is already broken: remove its break first (Delete)."))
    if view.TypeId in (DETAIL,):
        raise DrawingError(tr("A detail view cannot be broken: break its parent instead."))
    du, dv = b[0] - a[0], b[1] - a[1]
    horizontal = abs(du) >= abs(dv)
    if (abs(du) if horizontal else abs(dv)) < 1e-3:
        raise DrawingError(tr("Click two different points along the view to break it."))
    from . import drawing_carry

    if drawing_carry.stand_in(view) is not None:
        raise DrawingError(tr("This view is already broken: remove its break first (Delete)."))
    span = _part_span(view, 0 if horizontal else 1)
    ends = sorted((a[0], b[0]) if horizontal else (a[1], b[1]))
    if span is not None and not (span[0] < ends[0] and ends[1] < span[1]):
        # (a break over the whole part left nothing: an invalid view with no lines)
        raise DrawingError(
            tr("Click both points on the part: the break takes out what lies between them, and "
            "both ends of the part stay.")
        )
    # TechDraw's break object: a sketch with two lines across the view at the break's
    # ends, in the view's own plane (an edge object failed in the GUI: "TopoDS::Edge")
    half_w, half_h = view_extent(view)
    s = scale_of(view) or 1.0
    reach = (max(half_w, half_h) / s) + 5.0
    segments = []
    for end in (a, b):
        if horizontal:
            segments.append(((end[0], -reach), (end[0], reach)))
        else:
            segments.append(((-reach, end[1]), (reach, end[1])))
    marker = _plane_sketch(view, "DrawingBreak", segments, "DrawingBreak")
    broken = doc.addObject(BROKEN, "BrokenView")
    broken.Source = _view_sources(view)
    broken.Breaks = [marker]
    broken.Direction = view.Direction
    broken.XDirection = view.XDirection
    broken.ScaleType = "Custom"
    broken.Scale = scale_of(view)
    broken.Rotation = rotation_of(view)
    if gap is not None:
        broken.Gap = gap
    x, y = view_position(view)
    broken.X = x
    broken.Y = y
    # (its name and Fission 180's settings before it goes on the page: TechDraw's page view
    # refused a new name for a broken view it was still computing)
    broken.Label = "%s (broken)" % view.Label
    _style(broken, style_of(view), tangent_of(view))
    _mark(broken, "BreakView")
    _add(broken, "App::PropertyLink", "Fission180BrokenOf", view)
    _add(
        broken,
        "App::PropertyString",
        "Fission180BreakAxis",
        "horizontal" if horizontal else "vertical",
    )
    _add_to_page(page, broken)
    _set_shown(view, False)
    return broken


def _set_shown(view, shown):
    try:
        view.Visibility = bool(shown)
    except Exception:
        pass
    try:
        if App.GuiUp and view.ViewObject is not None:
            view.ViewObject.Visibility = bool(shown)
    except Exception:
        pass


# ------------------------------------------------------------------ geometry of picks
def edge_info(view, name, edge=None):
    """What a picked view element is, in view coordinates (unscaled, y up), for
    drawing_core.infer_dimension: a line, circle, arc, vertex or other curve. edge: view_edge(view, name), when known."""
    try:
        if name.startswith("Vertex"):
            vertex = view_vertex(view, name)
            p = vertex.Point
            return {"kind": "vertex", "point": (p.x, p.y), "name": name}
        if not name.startswith("Edge"):
            return None
        edge = view_edge(view, name) if edge is None else edge
    except Exception:
        return None
    return line_info(view, name, edge, _flat_point, 1.0)


def _flat_point(p):
    return p.x, p.y


def line_info(view, name, edge, to_view, size):
    """edge_info of a line of a view; to_view, size: where its points are in the view and how long 1 mm of it
    is there (drawing_drawn.seen)."""
    import Part

    from . import shape_read

    curve = shape_read.of("Curve", "Edge")(edge)
    if isinstance(curve, (Part.Line, Part.LineSegment)) or curve.__class__.__name__ == "Line":
        corners = shape_read.of("Vertexes")(edge)
        return {"kind": "line", "p1": to_view(corners[0].Point), "p2": to_view(corners[-1].Point), "name": name}
    if isinstance(curve, Part.Circle):
        from . import drawing_rounds

        radius = curve.Radius * size
        if not drawing_rounds.real(view, name, radius):
            return {"kind": "curve", "name": name}  # (a free curve TechDraw took for a circle)
        full = edge.isClosed() or abs(edge.Length * size - 2 * math.pi * radius) < 1e-6
        return {
            "kind": "circle" if full else "arc",
            "center": to_view(curve.Center),
            "radius": radius,
            "name": name,
        }
    ends = _straight_ends(edge, size)
    if ends is not None:
        return {"kind": "line", "p1": to_view(ends[0]), "p2": to_view(ends[1]), "name": name}
    return {"kind": "curve", "name": name}


def _straight_ends(edge, size=1.0):
    """The two ends of a spline that is a straight line, or None (size: how long 1 mm of it is in the view). A circle seen from the side
    (every end face of a turned part, a hole's rim in a section) comes from TechDraw as such a
    spline; TechDraw itself measures it as a line, but here it was a "curve" that nothing could
    be dimensioned to (parity round, the drawing of a bearing housing, 2026-12-22)."""
    try:
        corners = edge.Vertexes
        if len(corners) < 2:
            return None
        a, b = corners[0].Point, corners[-1].Point
        chord = b - a
        long = chord.Length * size
        if long < 1e-6 or abs(edge.Length * size - long) > 1e-5 * max(1.0, long):
            return None
        first, last = edge.FirstParameter, edge.LastParameter
        for k in (0.2, 0.4, 0.6, 0.8):
            off = edge.valueAt(first + (last - first) * k) - a
            if off.cross(chord).Length * size > 1e-4 * chord.Length:
                return None
    except Exception:
        return None
    return a, b


def center_vertex(view, center, tol=1e-4):
    """The name of the view vertex at a circle's centre (TechDraw adds one per circle)."""
    best, best_d = None, None
    for i, p in enumerate(_all_vertexes(view)):
        d = math.hypot(p[0] - center[0], p[1] - center[1])
        if best_d is None or d < best_d:
            best, best_d = i, d
    if best is not None and best_d <= max(tol, 1e-3):
        return "Vertex%d" % best
    return None


def _all_vertexes(view):
    """Every vertex of a view by index (unscaled, y up), as selection names count them."""
    from . import drawing_drawn

    return drawing_drawn.points(view)


# ------------------------------------------------------------------ dimensions
def _check_picks(view, refs, dim_type):
    """Refuse (DrawingError) what cannot be measured, before anything is made: TechDraw keeps
    such a dimension on the sheet and reports an error on it at every update."""
    infos = [edge_info(view, name) for name in refs]
    if not infos or None in infos:
        raise DrawingError(tr("That edge or point is not on the view any more: click it again."))
    if len(set(refs)) != len(refs):
        raise DrawingError(tr("Click two different edges or points: that was the same one twice."))
    if dim_type in ("Radius", "Diameter") and infos[0]["kind"] not in ("circle", "arc"):
        raise DrawingError(tr("A radius or a diameter is measured on a circle or an arc."))


def add_dimension(view, refs, dim_type, position):
    """A dimension of the picked elements of one view, its text at a page position."""
    refs = list(refs)
    _check_picks(view, refs, dim_type)
    page = page_of(view)
    doc = view.Document
    dim = doc.addObject(DIMENSION, "Dimension")
    dim.Type = dim_type
    dim.References2D = [(view, r) for r in refs]
    dim.MeasureType = "Projected"
    dim.FormatSpec = core.dimension_format(units_of(page), standard_of(page), dim_type)
    dim.ShowUnits = False
    page.addView(dim)
    place_dimension(dim, position)
    _mark(dim, "Dimension")
    from . import drawing_track  # what it measures, so it follows the part

    drawing_track.record_dimension(dim)
    return dim


def place_dimension(dim, position):
    view = dim.References2D[0][0] if dim.References2D else None
    if view is None:
        return
    x, y = view_position(view)
    dim.X = position[0] - x
    dim.Y = position[1] - y


def dimension_value(dim):
    if not dim.References2D and not list(_get(dim, "References3D", []) or []):
        return None  # (put aside, what it measured is gone: drawing_track)
    _right_now(dim)
    try:
        return float(dim.getRawValue())
    except Exception:
        return None


def dimension_text(dim):
    from . import drawing_annot

    if _get(dim, "Fission180DimSettings", "") or drawing_annot._formatted(page_of(dim)):
        text = drawing_annot.dimension_one_line(dim)
        if text:
            return text
    value = dimension_value(dim)
    if value is None:
        return ""
    page = page_of(dim)
    if dim.Type in ("Angle", "Angle3Pt"):
        return "%s°" % core._short(round(value, 2))
    text = core.format_value(value, units_of(page) if page is not None else "mm")
    if dim.Type == "Diameter":
        return core.DIAMETER_SIGN + text
    if dim.Type == "Radius":
        return "R" + text
    return text


# ------------------------------------------------------------------ centre marks and lines
def add_center_mark(view, edge_name):
    """Fusion's Center Mark on a circle or arc: two dash-dot lines crossing at its
    centre, a little past the circle."""
    info = edge_info(view, edge_name)
    if info is None or info["kind"] not in ("circle", "arc"):
        raise DrawingError(tr("Click a circle or an arc for a centre mark."))
    return _make_mark(view, info["center"], info["radius"])


def _mark_lines(view, center, radius):
    """The two lines of a centre mark, drawn on the view: their tags."""
    s = scale_of(view) or 1.0
    reach = radius + CENTER_EXTENSION / s
    cx, cy = center
    return [
        cosmetic_line(view, V(cx - reach, cy, 0), V(cx + reach, cy, 0), LINE_DASHDOT, 0.18),
        cosmetic_line(view, V(cx, cy - reach, 0), V(cx, cy + reach, 0), LINE_DASHDOT, 0.18),
    ]


def _mark_source(view, center, radius, elems=None):
    """The round edge of the part a centre mark is on (drawing_track), or ""."""
    from . import drawing_annot, drawing_track

    elems = drawing_annot.elements(view) if elems is None else elems
    for shape in ("circle", "arc"):
        info = {"kind": shape, "center": tuple(center), "radius": radius}
        text = drawing_track.edge_at(view, info, elems)
        if text:
            return text
    return ""


def _make_mark(view, center, radius):
    cx, cy = center
    source = _mark_source(view, center, radius)  # (looked for before its own lines are there)
    tags = _mark_lines(view, center, radius)
    marks = center_marks(view)
    marks.append({"tags": tags, "c": [cx, cy], "r": radius, "src": source})
    _save_marks(view, marks)
    return tags


def center_marks(view):
    try:
        return [json.loads(t) for t in _get(view, "Fission180CenterMarks", []) or []]
    except Exception:
        return []


def _save_marks(view, marks):
    _add(view, "App::PropertyStringList", "Fission180CenterMarks", [json.dumps(m) for m in marks])


def remove_center_mark(view, index):
    marks = center_marks(view)
    if not 0 <= index < len(marks):
        return
    drawing_added.erase(view, marks[index]["tags"])
    del marks[index]
    _save_marks(view, marks)


def circles_of(view):
    """[(centre, radius)] of the full circles a view shows (unscaled, y up)."""
    import Part

    found = []
    s = scale_of(view) or 1.0
    _right_now(view)
    try:
        edges = [unturned(view, e) for e in view.getVisibleEdges(True)]
    except Exception:
        return found
    for edge in edges:
        curve = edge.Curve
        if isinstance(curve, Part.Circle) and edge.isClosed():
            if is_detail_rim(view, edge, scaled=True):
                continue
            c = curve.Center
            found.append(((c.x / s, c.y / s), curve.Radius / s))
    return found


LOST_MARKS = "Fission180LostMarks"  # the marks whose circle is gone, for when it is back (Undo)


def _drawn_for_scale(view, tag, radius):
    """A centre mark's line reaches CENTER_EXTENSION past its circle on the paper at the
    view's scale now (after a new scale the marks stayed as long as at the old one, and the
    DXF had both)."""
    try:
        line = view.getCosmeticEdge(drawing_added.names_now(view, [tag])[0])
        length = line.Start.distanceToPoint(line.End)
    except Exception:
        return True  # (cannot tell)
    return abs(length / 2.0 - radius - CENTER_EXTENSION / (scale_of(view) or 1.0)) < 1e-4


def _lost_marks(view):
    try:
        return [json.loads(t) for t in _get(view, LOST_MARKS, []) or []]
    except ValueError:
        return []


def follow_center_marks(view):
    """After the design changed: a centre mark goes with its own circle or arc of the part
    (drawing_track); one whose circle is gone goes too, and is drawn again when the circle
    is back (Undo). It never goes to another hole's circle. A mark that knows no circle of
    the part (a section's, an exploded view's, or from before 2026-12-21) follows the nearest
    free circle of its size, as before."""
    from . import drawing_annot, drawing_track

    if not has_geometry(view):
        return False
    carried = _carry_marks(view) if view.TypeId == BROKEN else False
    marks, lost = center_marks(view), _lost_marks(view)
    if not marks and not lost:
        return carried
    elems = drawing_annot.elements(view)
    round_ones = [i for _n, i in elems if i["kind"] in ("circle", "arc")]
    changed = noted = False
    keep, gone, guess = [], [], []

    def put(mark, info, source):
        nonlocal changed, noted
        (cx, cy), r = info["center"], info["radius"]
        at = mark["tags"] and math.hypot(mark["c"][0] - cx, mark["c"][1] - cy) < 1e-4
        at = at and _drawn_for_scale(view, mark["tags"][0], r)
        if not at or abs(mark["r"] - r) > 1e-4:
            drawing_added.erase(view, mark["tags"])
            mark = dict(mark, tags=_mark_lines(view, (cx, cy), r), c=[cx, cy], r=r)
            changed = True
        if mark.get("src") != source:
            mark = dict(mark, src=source)
            noted = True
        keep.append(mark)

    for mark in marks + lost:
        if mark.get("carried"):
            keep.append(mark)
            continue
        if not mark.get("src"):
            guess.append(mark)
            continue
        info, source = drawing_track.now(view, mark["src"], elems)
        if info is not None:
            put(mark, info, source)
        elif mark["tags"] and source == drawing_track.LATER:
            keep.append(mark)
        else:
            if mark["tags"]:
                drawing_added.erase(view, mark["tags"])
                changed = True
            gone.append(dict(mark, tags=[]))
    for mark in guess:
        (cx, cy), r = mark["c"], mark["r"]
        free = [
            i
            for i in round_ones
            if not any(
                math.hypot(i["center"][0] - k["c"][0], i["center"][1] - k["c"][1]) < 1e-4
                for k in keep
            )
        ]
        here = [i for i in free if abs(i["radius"] - r) < 1e-4]
        there = [i for i in here if math.hypot(i["center"][0] - cx, i["center"][1] - cy) < 1e-4]
        pool = there or [i for i in here if i["kind"] == "circle"]
        pool = pool or [
            i for i in free if i["kind"] == "circle" and abs(i["radius"] - r) < max(1.0, 0.5 * r)
        ]
        if not pool:
            drawing_added.erase(view, mark["tags"])
            changed = True
            continue
        best = min(pool, key=lambda i: math.hypot(i["center"][0] - cx, i["center"][1] - cy))
        put(mark, best, _mark_source(view, best["center"], best["radius"], elems))
    if changed or noted or len(gone) != len(lost):
        _save_marks(view, keep)
        _add(view, "App::PropertyStringList", LOST_MARKS, [json.dumps(m) for m in gone])
    if changed:
        try:
            # TechDraw draws a view's cosmetic lines from its last recompute: without one
            # the sheet kept showing the mark where the hole was
            view.recompute()
        except Exception as exc:
            warn("centre marks of %s: %s" % (view.Label, exc))
    return changed or carried


CARRIED_LINES = "Fission180CarriedLines"  # (on a broken view: its view's centre lines)


def _carry_marks(broken):
    """The centre marks of the view a broken view stands for, drawn on it too."""
    from . import drawing_carry

    wanted = drawing_carry.marks_for(broken)
    if wanted is None:
        return False
    lines = [[round(c, 6) for c in (*p, *q)] for p, q in drawing_carry.lines_for(broken) or []]
    try:
        drawn = json.loads(_get(broken, CARRIED_LINES, "") or "{}")
    except ValueError:
        drawn = {}
    fresh = lines != drawn.get("lines", [])
    if fresh:
        drawing_added.erase(broken, drawn.get("tags"))
        tags = [
            cosmetic_line(broken, V(a, b, 0), V(c, d, 0), LINE_DASHDOT, 0.18)
            for a, b, c, d in lines
        ]
        text = json.dumps({"lines": lines, "tags": tags})
        _add(broken, "App::PropertyString", CARRIED_LINES, text)
    marks = center_marks(broken)
    have = [m for m in marks if m.get("carried")]
    if len(have) == len(wanted) and all(
        math.hypot(m["c"][0] - c[0], m["c"][1] - c[1]) < 1e-4
        and abs(m["r"] - r) < 1e-4
        and _drawn_for_scale(broken, m["tags"][0], r)
        for m, (c, r) in zip(have, wanted)
    ):
        if fresh:
            broken.recompute()
        return fresh
    for mark in have:
        drawing_added.erase(broken, mark["tags"])
    keep = [m for m in marks if not m.get("carried")]
    for c, r in wanted:
        keep.append({"tags": _mark_lines(broken, c, r), "c": list(c), "r": r, "carried": True})
    _save_marks(broken, keep)
    broken.recompute()
    return True


def add_centerline(view, first, second):
    """Fusion's Centerline: the line midway between two parallel edges."""
    a, b = edge_info(view, first), edge_info(view, second)
    if not a or not b or a["kind"] != "line" or b["kind"] != "line":
        raise DrawingError(tr("Click two straight edges that run side by side."))
    da = (a["p2"][0] - a["p1"][0], a["p2"][1] - a["p1"][1])
    db = (b["p2"][0] - b["p1"][0], b["p2"][1] - b["p1"][1])
    cross = da[0] * db[1] - da[1] * db[0]
    norm = math.hypot(*da) * math.hypot(*db)
    if norm < 1e-12 or abs(cross / norm) > math.sin(math.radians(1.0)):
        raise DrawingError(
            tr("These edges are not parallel: a centreline goes between two edges that run "
            "side by side.")
        )
    if first == second:
        raise DrawingError(tr("Click two different edges: that was the same edge twice."))
    apart = da[0] * (b["p1"][1] - a["p1"][1]) - da[1] * (b["p1"][0] - a["p1"][0])
    if abs(apart) / math.hypot(*da) < 1e-6:
        raise DrawingError(
            tr("These two edges lie on the same line, so there is no middle between them: click "
            "two edges that run side by side.")
        )
    if abs(da[0]) < 1e-9:
        mode = 0  # vertical
    elif abs(da[1]) < 1e-9:
        mode = 1  # horizontal
    else:
        mode = 2
    tag = _make_centerline(view, [first, second], mode)
    lines = centerlines_of(view)
    lines.append(
        {"tag": tag, "mode": mode, "edges": [_line_anchor(view, n) for n in (first, second)]}
    )
    _save_centerlines(view, lines)
    return tag


def _make_centerline(view, names, mode):
    """A TechDraw centre line between two edges, reaching CENTER_EXTENSION past their ends
    on the paper like Fission 180's centre marks and automatic centre lines (TechDraw's
    stopped at the edges' ends)."""
    tag = view.makeCenterLine(list(names), mode)
    try:
        view.getCenterLine(tag).Extension = CENTER_EXTENSION
    except Exception as exc:
        warn("centre line of %s: %s" % (getattr(view, "Label", "?"), exc))
    return tag


def _line_anchor(view, name):
    """An edge of a view remembered so it is found again after the design changes (its
    3D source when drawing_track knows it, its shape otherwise)."""
    from . import drawing_annot

    info = edge_info(view, name) or {}
    p1, p2 = info.get("p1", (0.0, 0.0)), info.get("p2", (0.0, 0.0))
    anchor = drawing_annot.make_anchor(view, name, ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2))
    try:
        from . import drawing_track

        tracked = drawing_track.follow_anchor(view, anchor, drawing_annot.elements(view))
        if tracked is not None:
            anchor = tracked
    except Exception as exc:
        log("centre line source: %s" % exc)
    return anchor


def centerlines_of(view):
    """[{"tag", "mode", "edges": [anchor, anchor]}] of the centre lines made with
    Centerline (drawing_annot anchors on the two edges)."""
    try:
        return json.loads(_get(view, "Fission180Centerlines", "") or "[]")
    except Exception:
        return []


LOST_LINES = "Fission180LostCenterlines"  # (centrelines whose edges are gone)


def _lost_centerlines(view):
    try:
        return json.loads(_get(view, LOST_LINES, "") or "[]")
    except ValueError:
        return []


def _save_centerlines(view, lines):
    _add(view, "App::PropertyString", "Fission180Centerlines", json.dumps(lines, sort_keys=True))


def follow_centerlines(view):
    """After the design changed: a centre line stays between its two edges. TechDraw
    keeps the edges' names, and a change renumbers them: the line went between two other
    edges (between the sides of two different holes, in the middle of nowhere; drawings bug
    hunt 2, 2026-12-18). Edges found again (by their 3D source, else the most alike
    line) give it its new names; one whose edge is gone is removed. True when something
    changed."""
    lines, lost = centerlines_of(view), _lost_centerlines(view)
    if not (lines or lost) or not has_geometry(view):
        return False
    from . import drawing_annot, drawing_track

    elems = drawing_annot.elements(view)
    by_name = dict(elems)
    changed = False
    keep, gone = [], []
    for line in lines + lost:
        try:
            current = drawing_added.centre_line(view, line["tag"])
        except Exception:
            current = None
        if current is None and line["tag"]:
            changed = True  # (deleted by a person: forget it)
            continue
        anchors = []
        for anchor in line["edges"]:
            # (by its 3D source when it was known when the line was made: noted now, it
            # would be the source of whatever edge has the name after the change)
            if anchor.get("src") and drawing_track.anchor_gone(view, anchor):
                anchors.append(None)
                continue
            new = drawing_track.follow_anchor(view, anchor, elems) if anchor.get("src") else None
            if new is None:
                new, _moved = drawing_annot.resolve_anchor(anchor, elems)
            info = by_name.get(new.get("ref"))
            if (
                info is None
                or info["kind"] != "line"
                or not drawing_annot._same_sig(drawing_annot._sig(info), new.get("sig") or [])
            ):
                new = None  # (its edge is gone)
            anchors.append(new)
        if None in anchors:
            if line["tag"]:
                drawing_added.erase(view, [line["tag"]], drawing_added.CENTRE_LINES)
                changed = True
            if all(anchor.get("src") for anchor in line["edges"]):
                gone.append(dict(line, tag=""))  # (drawn again when its edges are back: Undo)
            continue
        names = [a["ref"] for a in anchors]
        if anchors != line["edges"]:
            changed = True
        if current is None or list(current.Edges) != names:
            if current is not None:
                drawing_added.erase(view, [line["tag"]], drawing_added.CENTRE_LINES)
            line = dict(line, tag=_make_centerline(view, names, line.get("mode", 2)))
            changed = True
        keep.append(dict(line, edges=anchors))
    if changed:
        _save_centerlines(view, keep)
        _add(view, "App::PropertyString", LOST_LINES, json.dumps(gone, sort_keys=True))
        try:
            view.recompute()
        except Exception as exc:
            warn("centre lines of %s: %s" % (view.Label, exc))
    return changed


# ------------------------------------------------------------------ automatic centre marks
AUTO_KINDS = ("holes", "extrudes", "cuts")


def auto_mark_settings(view):
    """Fusion's Automated Center Marks and Center Lines of a view: which round features
    get them (Holes, Round Extrudes, Round Cuts)."""
    try:
        data = json.loads(_get(view, "Fission180AutoMarks", "") or "{}")
    except ValueError:
        data = {}
    return {k: bool(data.get(k)) for k in AUTO_KINDS}


def set_auto_marks(view, settings):
    data = {k: bool(settings.get(k)) for k in AUTO_KINDS}
    _add(view, "App::PropertyString", "Fission180AutoMarks", json.dumps(data, sort_keys=True))
    return refresh_auto_marks(view, force=True)


def has_breakout(view):
    """True when a view has a Breakout Section View (drawing_breakout.py)."""
    return bool(_get(view, "Fission180Breakout", ""))


def views_inside(doc, holders):
    """The views of the design's drawings that show a body inside one of `holders`
    (components that moved: Drive Joints, a joint, a drag, Move). A view links its bodies,
    not their components, so FreeCAD does not redraw it when only a component moves."""
    names = {h.Name for h in holders if alive(h)}
    if not names:
        return []
    found = []
    for page in all_pages(doc):
        for view in all_views(page):
            try:
                for src in _view_sources(view):
                    if src.Name in names or names & {o.Name for o in src.InListRecursive}:
                        found.append(view)
                        break
            except Exception:
                continue
    return found


def _view_sources(view):
    """The parts a view shows (a breakout's trimmed copy stands for its parts)."""
    cut = [s for s in (_get(view, "Fission180CutSources", []) or []) if alive(s)]
    if cut:
        return cut
    own = drawing_light.real([s for s in getattr(view, "Source", []) if alive(s)])
    return [s for s in own if alive(s) and kind(s) != "DrawingDepth"]


def round_features(view):
    """[(kind, axis point, axis direction, radius, (t0, t1))] of the full round faces of
    the parts a view shows: holes and round cuts are inner cylinders, round extrudes
    outer ones (a fillet is only part of a round and is left out)."""
    import Part

    groups = {}
    for src in _view_sources(view):
        try:
            shape = shape_shown(view, src)
        except Exception:
            continue
        if shape is None:
            continue
        for face in shape.Faces:
            surface = face.Surface
            if not isinstance(surface, Part.Cylinder):
                continue
            axis = V(surface.Axis)
            axis.normalize()
            centre = V(surface.Center)
            radius = surface.Radius
            u0, u1, v0, v1 = face.ParameterRange
            span = abs(u1 - u0)
            # convex or concave: the face's outward normal points away from the axis on a
            # boss, towards it in a hole (normalAt already points out of the solid)
            u, v = (u0 + u1) / 2.0, (v0 + v1) / 2.0
            point = face.valueAt(u, v)
            normal = face.normalAt(u, v)
            radial = point - centre
            radial = radial - axis * radial.dot(axis)
            inner = normal.dot(radial) < 0
            # one round, possibly in several faces: the same axis line and radius
            base = centre - axis * centre.dot(axis)
            key = (
                round(abs(axis.x), 4),
                round(abs(axis.y), 4),
                round(abs(axis.z), 4),
                round(base.x, 3),
                round(base.y, 3),
                round(base.z, 3),
                round(radius, 4),
                inner,
            )
            ts = [(vx.Point - centre).dot(axis) for vx in face.Vertexes]
            entry = groups.setdefault(key, [0.0, centre, axis, radius, [], inner])
            entry[0] += span
            entry[4] += ts
    found = []
    for total, centre, axis, radius, ts, inner in groups.values():
        if total < math.radians(300.0) or not ts:
            continue
        found.append(("hole" if inner else "extrude", centre, axis, radius, (min(ts), max(ts))))
    return found


def auto_mark_geometry(view, settings=None):
    """{"marks": [[cx, cy, r]], "lines": [[x1, y1, x2, y2]]} (view coordinates) of the
    automatic centre marks (rounds seen end on) and centre lines (rounds seen from the
    side) of a view."""
    settings = settings or auto_mark_settings(view)
    want_inner = settings.get("holes") or settings.get("cuts")
    want_outer = settings.get("extrudes")
    marks, lines = [], []
    if not (want_inner or want_outer):
        return {"marks": marks, "lines": lines}
    axes = axes_of(view)
    d = axes[2]
    centre = centre_of(view)
    s = scale_of(view) or 1.0
    for feature, point, axis, radius, (t0, t1) in round_features(view):
        if feature == "hole" and not want_inner:
            continue
        if feature == "extrude" and not want_outer:
            continue
        along = abs(axis.x * d[0] + axis.y * d[1] + axis.z * d[2])
        if along > 0.9999:
            u, v = core.to_view(axes, centre, (point.x, point.y, point.z))
            mark = [round(u, 6), round(v, 6), round(radius, 6)]
            if mark not in marks:
                marks.append(mark)
        elif along < 1e-4:
            reach = CENTER_EXTENSION / s
            a = point + axis * (t0 - reach)
            b = point + axis * (t1 + reach)
            ua = core.to_view(axes, centre, (a.x, a.y, a.z))
            ub = core.to_view(axes, centre, (b.x, b.y, b.z))
            line = [round(ua[0], 6), round(ua[1], 6), round(ub[0], 6), round(ub[1], 6)]
            if line not in lines and [line[2], line[3], line[0], line[1]] not in lines:
                lines.append(line)
    return {"marks": marks, "lines": lines}


def auto_marks_of(view):
    try:
        return json.loads(_get(view, "Fission180AutoGeometry", "") or "{}")
    except ValueError:
        return {}


def round_centres(view):
    """The centres (view coordinates) of the circles and arcs of its parts a view shows, without
    what is drawn on it: a hole the design has covered has no circle here any more."""
    import Part

    found = []
    i = 0
    while i < 20000:
        name = "Edge%d" % i
        i += 1
        try:
            edge = view_edge(view, name)
            if edge is None:
                break
        except Exception:
            break
        try:
            if isinstance(edge.Curve, Part.Circle) and not is_added(view, name, edge):
                c = edge.Curve.Center
                found.append((c.x, c.y))
        except Exception:
            continue
    return found


def seen_end_on(view, rounds):
    """Those of `rounds` ((u, v, ...) each) whose hole or boss the view shows. (All of them
    while TechDraw has not drawn it.)"""
    if not rounds or not has_geometry(view):
        return rounds
    centres = round_centres(view)
    return [
        r for r in rounds if any(math.hypot(r[0] - u, r[1] - v) < 1e-3 for u, v in centres)
    ]


def refresh_auto_marks(view, force=False):
    """Make the automatic centre marks and lines again when the design changed them."""
    if "Fission180AutoMarks" not in view.PropertiesList and not force:
        return False
    if not has_geometry(view):
        return False
    geometry = auto_mark_geometry(view)
    # (a hole the design covered kept its cross on the empty face)
    geometry["marks"] = seen_end_on(view, geometry["marks"])
    geometry["scale"] = scale_of(view) or 1.0  # (the marks reach past their circles on the paper)
    old = auto_marks_of(view)
    if (
        not force
        and abs(old.get("scale", geometry["scale"]) - geometry["scale"]) < 1e-9
        and old.get("marks", []) == geometry["marks"]
        and old.get("lines", []) == geometry["lines"]
    ):
        return False
    drawing_added.erase(view, _get(view, "Fission180AutoTags", []))
    tags = []
    s = scale_of(view) or 1.0
    for cx, cy, r in geometry["marks"]:
        reach = r + CENTER_EXTENSION / s
        tags.append(
            cosmetic_line(view, V(cx - reach, cy, 0), V(cx + reach, cy, 0), LINE_DASHDOT, 0.18)
        )
        tags.append(
            cosmetic_line(view, V(cx, cy - reach, 0), V(cx, cy + reach, 0), LINE_DASHDOT, 0.18)
        )
    for x1, y1, x2, y2 in geometry["lines"]:
        tags.append(cosmetic_line(view, V(x1, y1, 0), V(x2, y2, 0), LINE_DASHDOT, 0.18))
    _add(view, "App::PropertyStringList", "Fission180AutoTags", tags)
    _add(
        view, "App::PropertyString", "Fission180AutoGeometry", json.dumps(geometry, sort_keys=True)
    )
    try:
        view.recompute()
    except Exception as exc:
        warn("centre marks of %s: %s" % (view.Label, exc))
    return True


# ------------------------------------------------------------------ edge extensions
def _intersection(a, b):
    """Where two lines (each ((x1, y1), (x2, y2))) meet, or None when parallel."""
    (x1, y1), (x2, y2) = a
    (x3, y3), (x4, y4) = b
    den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(den) < 1e-12:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
    return x1 + t * (x2 - x1), y1 + t * (y2 - y1)


def extensions_of(view):
    try:
        return [json.loads(t) for t in _get(view, "Fission180Extensions", []) or []]
    except ValueError:
        return []


def _save_extensions(view, items):
    _add(
        view,
        "App::PropertyStringList",
        "Fission180Extensions",
        [json.dumps(i, sort_keys=True) for i in items],
    )


def _extension_cosmetics(view, item):
    """Draw an edge extension: thin lines from both edges' nearer ends to where they
    meet and a point there (to dimension to)."""
    a, b = item["a"], item["b"]
    la = ((a[0], a[1]), (a[2], a[3]))
    lb = ((b[0], b[1]), (b[2], b[3]))
    point = _intersection(la, lb)
    if point is None:
        return None
    tags = []
    for line in (la, lb):
        near = min(line, key=lambda p: math.hypot(p[0] - point[0], p[1] - point[1]))
        if math.hypot(near[0] - point[0], near[1] - point[1]) > 1e-6:
            tags.append(
                cosmetic_line(view, V(near[0], near[1], 0), V(point[0], point[1], 0), 1, 0.13)
            )
    vertex = view.makeCosmeticVertex(V(point[0], point[1], 0))
    return {
        "a": a,
        "b": b,
        "edges": item.get("edges", []),
        "srcs": item.get("srcs", []),
        "tags": tags,
        "vertex": vertex,
        "point": [point[0], point[1]],
    }


def _remove_extension(view, item):
    drawing_added.erase(view, item.get("tags"))
    if item.get("vertex"):
        try:
            view.removeCosmeticVertex(item["vertex"])
        except Exception:
            pass


def add_edge_extension(view, first, second):
    """Fusion's Edge Extension: two straight edges extended to where they would meet
    (a filleted or chamfered corner's sharp corner), with a point there."""
    a, b = edge_info(view, first), edge_info(view, second)
    if not a or not b or a["kind"] != "line" or b["kind"] != "line":
        raise DrawingError(tr("Click two straight edges."))
    sig_a = [a["p1"][0], a["p1"][1], a["p2"][0], a["p2"][1]]
    sig_b = [b["p1"][0], b["p1"][1], b["p2"][0], b["p2"][1]]
    if _intersection((a["p1"], a["p2"]), (b["p1"], b["p2"])) is None:
        raise DrawingError(
            tr("These edges are parallel: they never meet. Click two edges at an angle.")
        )
    if not has_geometry(view):
        raise DrawingError(tr("The view is still being drawn: try again in a moment."))
    from . import drawing_track

    srcs = [drawing_track.source_of(view, name) for name in (first, second)]
    item = _extension_cosmetics(
        view, {"a": sig_a, "b": sig_b, "edges": [first, second], "srcs": srcs}
    )
    items = extensions_of(view)
    items.append(item)
    _save_extensions(view, items)
    return item


LOST_EXTENSIONS = "Fission180LostExtensions"  # (extensions of edges that are gone)


def refresh_extensions(view):
    """Edge extensions follow their edges after the design changed."""
    items = extensions_of(view)
    try:
        lost = [json.loads(t) for t in _get(view, LOST_EXTENSIONS, []) or []]
    except ValueError:
        lost = []
    if not (items or lost) or not has_geometry(view):
        return False
    from . import drawing_annot, drawing_track

    elems = drawing_annot.elements(view)
    changed = noted = False
    keep, gone = [], []
    for item in items + lost:
        drawn = "vertex" in item
        moved = not drawn
        sigs, srcs, missing, later = [], [], False, False
        old = item.get("srcs") or ["", ""]
        for key, src in zip(("a", "b"), old):
            if src:
                info, text = drawing_track.now(view, src, elems)
                if info is None:
                    missing |= text == drawing_track.GONE
                    later |= text == drawing_track.LATER
                    info, text = {"kind": "line", "p1": item[key][:2], "p2": item[key][2:]}, src
                sig = drawing_annot._sig(info)
                moved |= not drawing_annot._same_sig(sig, item[key])
                if drawing_annot._same_sig(sig, item[key]):
                    sig = item[key]
            else:
                anchor = {"ref": "?", "kind": "line", "sig": item[key], "t": 0.5}
                new, did = drawing_annot.resolve_anchor(anchor, elems)
                moved |= did
                sig = new["sig"]
                info = {"kind": "line", "p1": tuple(sig[:2]), "p2": tuple(sig[2:])}
                text = drawing_track.edge_at(view, info, elems)  # (made before 2026-12-21)
            sigs.append(sig)
            srcs.append(text)
        if missing or (later and not drawn):
            # an edge is gone from the part: so is the corner (until it is back: Undo)
            if drawn:
                _remove_extension(view, item)
                changed = True
            gone.append({"a": sigs[0], "b": sigs[1], "edges": item.get("edges", []), "srcs": old})
            continue
        if not moved:
            if srcs != old:
                item = dict(item, srcs=srcs)
                noted = True
            keep.append(item)
            continue
        if drawn:
            _remove_extension(view, item)
        made = _extension_cosmetics(
            view, {"a": sigs[0], "b": sigs[1], "edges": item.get("edges", []), "srcs": srcs}
        )
        if made is not None:
            keep.append(made)
        changed = True
    if changed or noted:
        _save_extensions(view, keep)
        _add(view, "App::PropertyStringList", LOST_EXTENSIONS, [json.dumps(i) for i in gone])
    if changed:
        try:
            view.recompute()
        except Exception as exc:
            warn("edge extensions of %s: %s" % (view.Label, exc))
    return changed


# ------------------------------------------------------------------ text, balloons, tables
def add_text(page, lines, position, size=None, width=None):
    """A text note at the page point `position`. Empty text is refused, as in the dialog
    (2026-12-18: through the API an empty note was made, an invisible object to find).
    size: its height on the paper (default: the drawing's text height)."""
    if size is None:
        from . import drawing_settings

        size = drawing_settings.text_height(page)
    lines = [str(line) for line in (lines or [])]
    if not "".join(lines).strip():
        raise DrawingError(tr("Type some text: a text note cannot be empty."))
    if not size > 0:
        raise DrawingError(tr("The text size must be more than 0."))
    doc = page.Document
    note = doc.addObject(ANNOTATION, "Text")
    note.Text = [core.note_line(line) for line in lines]
    note.TextSize = size
    if width:
        try:
            note.MaxWidth = width
        except Exception:
            pass
    note.X = position[0]
    note.Y = position[1]
    _add_to_page(page, note)
    _mark(note, "DrawingText")
    note.Label = "Text"
    return note


def add_balloon_at(view, origin, position, text, middle=None):
    """A balloon whose arrow points at the page point `origin` and whose circle is at the
    page point `position` (mm on the sheet), whatever the view's scale. The arrow is
    attached to the part it points at (attach_balloon: it follows the part). `middle`:
    centre_of(view) when the caller has it.

    TechDraw keeps a balloon's two points in its view's own units (it draws them at
    X * the view's scale from the view's middle). Page offsets were written there as they
    were, so in a 1:2 view every balloon stood at half its distance, its arrow off its
    part and the balloons on one another (book parity report, chapter 10)."""
    x, y = view_position(view)
    s = scale_of(view) or 1.0
    balloon = add_balloon(
        view,
        (x + (origin[0] - x) / s, y + (origin[1] - y) / s),
        (x + (position[0] - x) / s, y + (position[1] - y) / s),
        text,
    )
    try:
        attach_balloon(balloon, middle=middle)
    except Exception as exc:
        warn("balloon %s: not attached to its part: %s" % (balloon.Label, exc))
    return balloon


def add_balloon(view, origin, position, text):
    """A balloon given TechDraw's way: `origin` (the arrow's tip) and `position` (the
    circle) are the view's position plus offsets in the view's own, unscaled units (a bend
    identifier, flatpattern_drawing.py). For points on the sheet: add_balloon_at."""
    page = page_of(view)
    doc = view.Document
    # (TechDraw touches the view a balloon is put on, and the next recompute worked out the
    # view's lines again for nothing: 45 s for the parts list of a 1,000-face assembly)
    waiting = "Touched" in getattr(view, "State", [])
    balloon = doc.addObject(BALLOON, "Balloon")
    balloon.SourceView = view
    x, y = view_position(view)
    balloon.OriginX = origin[0] - x
    balloon.OriginY = origin[1] - y
    balloon.X = position[0] - x
    balloon.Y = position[1] - y
    balloon.Text = str(text)
    balloon.BubbleShape = "Circular"
    balloon.EndType = "Filled arrow"  # no-tr
    page.addView(balloon)
    _mark(balloon, "Balloon")
    if not waiting and "Touched" in getattr(view, "State", []):
        try:
            view.purgeTouched()
        except Exception:
            pass
    return balloon


def balloon_page_points(balloon):
    """(the arrow's tip, the circle's middle) of a balloon on the sheet (page mm)."""
    view = balloon.SourceView
    x, y = view_position(view) if view is not None else (0.0, 0.0)
    s = (scale_of(view) or 1.0) if view is not None else 1.0
    return (
        (x + _value(balloon.OriginX) * s, y + _value(balloon.OriginY) * s),
        (x + _value(balloon.X) * s, y + _value(balloon.Y) * s),
    )


# ------------------------------------------------------------------ balloons follow their parts
# Fusion's balloon is attached to its part: when the design changes (the part moves, grows,
# the view takes in another part and is centred again) its arrow stays on the part. Here
# each balloon remembers the body under its arrow and that point on the body, in the body's
# own coordinates (Fission180BalloonAt, JSON):
#     {"body": name, "at": [x, y, z], "origin": [OriginX, OriginY] as last written}
# After every change (refresh) the point is taken where the view shows the part now; if it
# is no longer on one of the part's visible edges, the arrow goes to the nearest one (and
# the point is remembered there). An arrow a person dragged is attached where it points
# now. ({"none": true, ...}: no part under the arrow; it stays where it is.)
BALLOON_AT = "Fission180BalloonAt"
BALLOON_REACH = 0.2  # view units round an outline point that count as on the part
BALLOON_ON_EDGE = 1e-3  # mm on the paper: an arrow this close to an edge is on it
BALLOON_TRIES = 8  # the nearest edges looked at for one of the part's own


def _followable(view):
    """A view whose balloons can follow their parts: a base or projected view of parts
    (sections, details and broken views place their lines otherwise; a flat pattern's bend
    identifiers follow their bends: flatpattern_drawing)."""
    if not alive(view) or view.TypeId not in (PART_VIEW, ITEM):
        return False
    return not any(kind(s) == "FlatPattern" for s in getattr(view, "Source", []) if alive(s))


def balloon_attachment(balloon):
    try:
        data = json.loads(_get(balloon, BALLOON_AT, "") or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _save_attachment(balloon, data):
    _add(balloon, "App::PropertyString", BALLOON_AT)
    text = json.dumps(data, sort_keys=True)
    if _get(balloon, BALLOON_AT, "") != text:
        setattr(balloon, BALLOON_AT, text)


def _origin_of(balloon):
    return [_value(balloon.OriginX), _value(balloon.OriginY)]


def _row_bodies(page, text):
    """The bodies of the parts-list row a balloon's number names ([] without one)."""
    table = parts_list_of(page) if page is not None else None
    if table is None:
        return []
    doc = page.Document
    for row in table_rows(table):
        if str(row.get("Item")) == str(text).strip():
            found = [doc.getObject(n) for n in row.get("bodies", [])]
            return [b for b in found if alive(b)]
    return []


def _owned_at(view, own, local, reach, middle, sources, strict=False):
    """(body, depth) when the part nearest the viewer at a view point (or a point `reach`
    round it: on an outline the sight line only touches) is one of the bodies named in
    `own`; else None. `strict`: not where another part is in front at the point itself (a
    line where two parts meet, such as a post standing on a plate, is the front one's)."""
    points = [local]
    if reach > 0:
        for k in range(8):
            angle = k * math.pi / 4.0
            points.append((local[0] + reach * math.cos(angle), local[1] + reach * math.sin(angle)))
    for i, point in enumerate(points):
        hit = _sight_hit(view, sources, point, middle=middle)
        if hit is not None and hit[0].Name in own:
            return hit
        if strict and i == 0 and hit is not None:
            return None
    return None


def _point_on(view, body, local, depth, middle):
    """The point of `body` (its shape's own coordinates) a view shows at `local`, `depth`
    towards the viewer; None when the view hides the body."""
    axes = axes_of(view)
    d = axes[2]
    base = core.to_model(axes, middle, local[0], local[1])
    p = V(*core.v_add(base, core.v_mul(d, depth - core.v_dot(base, d))))
    place = _shown_placement(view, body)
    if place is False:
        return None
    if place is not None:
        p = place.inverse().multVec(p)
    return [p.x, p.y, p.z]


def _edge_boxes(view):
    """[((x0, y0, x1, y1), edge)] of the visible edges of a view (page mm from the view's
    position, as getVisibleEdges gives them)."""
    found = []
    for edge in _visible_edges_local(view):
        try:
            box = edge.BoundBox
        except Exception:
            continue
        found.append(((box.XMin, box.YMin, box.XMax, box.YMax), edge))
    return found


def _nearest_owned(view, own, target, middle, sources, boxes, limit=None):
    """(spot, body, point on it) of the nearest point of a visible edge of the parts named in
    `own` to `target` (page mm from the view's position; spot likewise), looking at the
    BALLOON_TRIES nearest edges (within `limit` mm when given), or None."""
    import Part

    tip = Part.Vertex(V(target[0], target[1], 0.0))

    def measure(edge):
        try:
            return edge.distToShape(tip)[0]
        except Exception:
            return float("inf")

    x, y = view_position(view)
    for d, edge in core.nearest_first(boxes, target, measure, BALLOON_TRIES):
        if limit is not None and d > limit:
            break
        try:
            p = edge.distToShape(tip)[1][0][0]
        except Exception:
            continue
        local = page_to_local(view, (x + p.x, y + p.y))
        hit = _owned_at(view, own, local, BALLOON_REACH, middle, sources, strict=True)
        if hit is None:
            continue
        at = _point_on(view, hit[0], local, hit[1], middle)
        if at is not None:
            return (p.x, p.y), hit[0], at
    return None


def _set_origin(balloon, view, spot):
    """Put a balloon's arrow tip at `spot` (page mm from the view's position). True when it
    moved."""
    s = scale_of(view) or 1.0
    origin = [spot[0] / s, spot[1] / s]
    if not core.moved_by_hand(_origin_of(balloon), origin):
        return False
    balloon.OriginX = origin[0]
    balloon.OriginY = origin[1]
    return True


BALLOON_SNAP = 3.0  # mm on the paper: a placed arrow this near its part goes onto its edge


def attach_balloon(balloon, middle=None, boxes=None):
    """Remember the part a balloon's arrow points at (its parts-list row's when it numbers
    one) and the point on it, so that the arrow follows the part. An arrow put a little off
    the part (a click beside its edge) goes onto the nearest edge of the part. False when
    no such part is there (the arrow then stays where it is)."""
    view = getattr(balloon, "SourceView", None)
    if not _followable(view):
        return False
    if middle is None:
        middle = centre_of(view)
    sources = _view_sources(view)
    own = _row_bodies(page_of(view), balloon.Text) or sources
    names = {b.Name for b in own}
    tip = balloon_page_points(balloon)[0]
    local = page_to_local(view, tip)
    hit = _owned_at(view, names, local, BALLOON_REACH, middle, sources)
    found = None
    if hit is not None:
        at = _point_on(view, hit[0], local, hit[1], middle)
        found = (hit[0], at) if at is not None else None
    if found is None and has_geometry(view):
        x, y = view_position(view)
        boxes = boxes if boxes is not None else _edge_boxes(view)
        near = _nearest_owned(
            view, names, (tip[0] - x, tip[1] - y), middle, sources, boxes, limit=BALLOON_SNAP
        )
        if near is not None:
            _set_origin(balloon, view, near[0])
            found = (near[1], near[2])
    data = {"origin": _origin_of(balloon)}
    if found is None:
        data["none"] = True
        _save_attachment(balloon, data)
        return False
    data.update({"body": found[0].Name, "at": [round(c, 9) for c in found[1]]})
    _save_attachment(balloon, data)
    return True


def follow_balloons(page, skip=()):
    """Every balloon's arrow back on its part after the design or a view changed (see
    above); the balloons of the views named in `skip` are left as they are. True when an
    arrow moved."""
    changed = False
    middles, edges = {}, {}
    for balloon in [o for o in annotations(page) if o.TypeId == BALLOON]:
        view = getattr(balloon, "SourceView", None)
        if view is not None and getattr(view, "Name", None) in skip:
            continue
        try:
            changed |= _follow_balloon(balloon, middles, edges)
        except Exception as exc:
            warn("balloon %s: %s" % (getattr(balloon, "Label", "?"), exc))
    return changed


def _show_with_part(balloon):
    """A balloon whose part was deleted is hidden (it pointed at nothing with a number the
    parts list no longer has), and shown again when the part is back (Undo). One whose number
    still has another body in the parts list goes to that. True when something changed."""
    data = balloon_attachment(balloon)
    if not data.get("body"):
        return False
    gone = not alive(balloon.Document.getObject(data["body"]))
    hidden = bool(_get(balloon, "Fission180PartGone", False))
    if gone and _row_bodies(page_of(balloon), balloon.Text):
        attach_balloon(balloon)
        gone = False
    if gone == hidden:
        return False
    _add(balloon, "App::PropertyBool", "Fission180PartGone", gone)
    _set_shown(balloon, not gone)
    return True


def _follow_balloon(balloon, middles, edges):
    from . import drawing_carry

    if _show_with_part(balloon) or drawing_carry.follow_balloon(balloon):
        return True
    view = getattr(balloon, "SourceView", None)
    if not _followable(view) or not has_geometry(view):
        return False
    if view.Name not in middles:
        middles[view.Name] = centre_of(view)
    middle = middles[view.Name]
    if view.Name not in edges:
        edges[view.Name] = _edge_boxes(view)
    data = balloon_attachment(balloon)
    if not data or core.moved_by_hand(data.get("origin"), _origin_of(balloon)):
        # a balloon from before balloons followed their parts, or one whose arrow a person
        # dragged: attached where it points now
        before = _origin_of(balloon)
        attach_balloon(balloon, middle=middle, boxes=edges[view.Name])
        return core.moved_by_hand(before, _origin_of(balloon))
    if data.get("none"):
        return False
    body = view.Document.getObject(data.get("body") or "")
    if not alive(body) or not data.get("at"):
        return False
    place = _shown_placement(view, body)
    if place is False:
        return False  # (an exploded view whose storyboard hides the part: it stays)
    point = V(*data["at"])
    if place is not None:
        point = place.multVec(point)
    u, v = core.to_view(axes_of(view), middle, (point.x, point.y, point.z))
    x, y = view_position(view)
    page_at = local_to_page(view, (u, v))
    target = (page_at[0] - x, page_at[1] - y)
    import Part

    tip = Part.Vertex(V(target[0], target[1], 0.0))

    def measure(edge):
        try:
            return edge.distToShape(tip)[0]
        except Exception:
            return float("inf")

    nearest = core.nearest_first(edges[view.Name], target, measure, 1)
    spot = target
    if not (nearest and nearest[0][0] <= BALLOON_ON_EDGE):
        # the point is no longer on an edge (the part grew, shrank, turned another side to
        # the view): the nearest visible edge that is the part's own
        from . import components

        comp = components.component_of(body)
        sources = _view_sources(view)
        own = {
            b.Name
            for b in sources
            if b.Name == body.Name or (comp is not None and same(components.component_of(b), comp))
        }
        near = _nearest_owned(view, own, target, middle, sources, edges[view.Name])
        if near is not None:
            spot = near[0]
            data["body"], data["at"] = near[1].Name, [round(c, 9) for c in near[2]]
        # (else no edge of the part near: the arrow goes where the part's point is)
    moved = _set_origin(balloon, view, spot)
    moved |= _out_with_view(balloon, view, data)
    data["origin"] = _origin_of(balloon)
    _save_attachment(balloon, data)
    return moved


def _out_with_view(balloon, view, data):
    """A balloon beside its view stays as far from it when the view grows or shrinks (it stood on
    the part then). Its row keeps its line; it never goes over the sheet's frame."""
    s = scale_of(view) or 1.0
    now = [round(v, 6) for v in view_extent(view)]
    was, data["half"] = data.get("half"), now
    if not was or was == now or abs(data.get("scale", s) - s) > 1e-9:
        data["scale"] = s
        return False
    from . import drawing_dim_place

    data["scale"] = s
    text = (_value(balloon.X) * s, _value(balloon.Y) * s)
    free = list(text)
    for k in (0, 1):
        if abs(text[k]) > was[k]:
            free[k] += math.copysign(now[k] - was[k], text[k])
    spot = drawing_dim_place.on_sheet(view, text, free, inside=core.BALLOON_ROUND + 1.0)
    if max(abs(spot[0] - text[0]), abs(spot[1] - text[1])) < 1e-6:
        return False
    balloon.X, balloon.Y = spot[0] / s, spot[1] / s
    return True


def parts_list_of(page):
    for obj in annotations(page):
        if kind(obj) == "PartsList":
            return obj
    return None


def parts_rows_for(view):
    sources = _view_sources(view)
    comps = components_of(sources)
    rows = core.parts_rows(comps)
    by_key = {}
    for comp in comps:
        by_key[comp["key"]] = comp
    for row in rows:
        row["bodies"] = [b.Name for key in row["members"] for b in by_key[key]["bodies"]]
    return rows


def add_parts_list(page, view, top_left, balloons=True, on=None, found=None):
    """Fusion's Table (parts list) for the components a view shows, its top left corner
    at `top_left`; balloons on the view for every row (Fusion adds them too). on: another view
    of the same parts for the balloons, found: balloon_anchors of it."""
    if parts_list_of(page) is not None:
        raise DrawingError(tr("This drawing already has a parts list."))
    doc = page.Document
    rows = parts_rows_for(view)
    if not rows:
        raise DrawingError(tr("The view shows no components."))
    table = doc.addObject(SYMBOL, "PartsList")
    _mark(table, "PartsList")
    _add(table, "App::PropertyLink", "Fission180View", view)
    _add(table, "App::PropertyFloatList", "Fission180Corner", [top_left[0], top_left[1]])
    table.Label = "Parts List"
    _add_to_page(page, table)
    _draw_table(table, rows, top_left)
    made = []
    if balloons:
        made = add_row_balloons(on or view, rows, found)
    return table, made


def _header_at_bottom(page, top_left):
    try:
        height = _value(page.Template.Height)
    except Exception:
        height = core.sheet_size(standard_of(page), sheet_of(page))[1]
    return top_left[1] < height / 2.0


def _parts_layout(page, rows, top_left):
    from . import drawing_settings

    bottom = _header_at_bottom(page, top_left)
    high = drawing_settings.table_text(page)
    return core.table_layout(rows, header_at_bottom=bottom, text=high)


def _draw_table(table, rows, top_left):
    layout = _parts_layout(page_of(table), rows, top_left)
    table.Symbol = core.table_svg(layout)
    table.X = top_left[0] + layout["width"] / 2.0
    table.Y = top_left[1] - layout["height"] / 2.0
    _add(table, "App::PropertyString", "Fission180Rows", json.dumps(_plain_rows(rows)))
    return layout


def _plain_rows(rows):
    return [{k: v for k, v in row.items() if k != "members"} for row in rows]


def table_rows(table):
    try:
        return json.loads(table.Fission180Rows)
    except Exception:
        return []


def table_layout_of(table):
    corner = list(_get(table, "Fission180Corner", []) or [0.0, 0.0])
    return _parts_layout(page_of(table), table_rows(table), corner), corner


def refresh_parts_list(table):
    """The rows follow the components the view shows (a renamed or added component)."""
    view = _get(table, "Fission180View", None)
    if not alive(view):
        return False
    rows = numbered_rows(table, parts_rows_for(view))
    if _plain_rows(rows) == table_rows(table):
        return False
    corner = list(table.Fission180Corner)
    _draw_table(table, rows, corner)
    return True


def numbered_rows(table, rows):
    """The rows with the item numbers TABLES > Renumber gave them (kept on the table by
    each row's first body), in item order. A row that came later takes the next free
    number. Without a Renumber: the rows as they are."""
    try:
        given = json.loads(_get(table, "Fission180Items", "") or "{}")
    except ValueError:
        given = {}
    if not given:
        return rows
    used, out, later = set(), [], []
    for row in rows:
        row = dict(row)
        key = (row.get("bodies") or [str(row.get("PartNumber", ""))])[0]
        number = given.get(key)
        if isinstance(number, int) and number not in used:
            row["Item"] = number
            used.add(number)
            out.append(row)
        else:
            later.append(row)
    n = 1
    for row in later:
        while n in used:
            n += 1
        row["Item"] = n
        used.add(n)
        out.append(row)
    return sorted(out, key=lambda r: r["Item"])


def balloon_anchors(view, rows):
    """[(row, the page point its balloon's arrow points at)] of the rows whose parts a view shows."""
    middle = centre_of(view)  # (once: it measures every part the view shows)
    found = [(row, component_anchor(view, row.get("bodies", []), middle)) for row in rows]
    return [(row, anchor) for row, anchor in found if anchor is not None]


def add_row_balloons(view, rows, found=None):
    """A balloon per parts-list row on `view`, none on another and none on a neighbouring
    view (core.balloon_layout: they stood on a ray from the view's middle through each
    component, so the balloons of parts on one axle lay on one another)."""
    found = balloon_anchors(view, rows) if found is None else found
    if not found:
        return []
    middle = centre_of(view)
    page = page_of(view)
    blocked = [
        balloon_box(v) for v in all_views(page) if not same(v, view) and _get(v, "Visibility", True)
    ]
    try:
        blocked += [view_rect_of_symbol(o) for o in annotations(page) if kind(o) == "PartsList"]
        from . import drawing_revisions

        blocked += [
            drawing_revisions.rect_of(o) for o in annotations(page) if kind(o) == "RevisionTable"
        ]
    except Exception:
        pass
    if _get(page, "Fission180TitleBlock", False):
        blocked.append(core.title_block_rect(standard_of(page), sheet_of(page), layout_of(page)))
    area = core.frame_rect(standard_of(page), sheet_of(page))
    anchors = [anchor for _row, anchor in found]
    runs = runs_at(view, anchors)
    spots = core.balloon_layout(balloon_box(view), anchors, blocked, area, runs=runs)
    return [
        add_balloon_at(view, anchor, spot, row["Item"], middle=middle)
        for (row, anchor), spot in zip(found, spots)
    ]


def runs_at(view, anchors):
    """"level", "upright" or None for each page point: how the view's edge there runs."""
    x, y = view_position(view)
    boxes = [box for box, _edge in _edge_boxes(view)]
    found = []
    for ax, ay in anchors:
        run = None
        for box in boxes:
            wide, high = box[2] - box[0], box[3] - box[1]
            if core.box_gap(box, (ax - x, ay - y)) < 1e-2:
                if high < 1e-3 < wide:
                    run = "level"
                elif wide < 1e-3 < high:
                    run = "upright"
        found.append(run)
    return found


def balloon_box(view):
    """The box round a view that its balloons stand outside of: the view with the texts of its
    dimensions (a balloon lay on a height's number: a welded frame, 2026-12-22)."""
    x0, y0, x1, y1 = view_rect(view)
    x, y = view_position(view)
    for dim in annotations(page_of(view)):
        if dim.TypeId != DIMENSION or not dim.References2D or not getattr(dim, "Visibility", True):
            continue
        if same(dim.References2D[0][0], view):
            u, v = x + _value(dim.X), y + _value(dim.Y)
            x0, y0, x1, y1 = min(x0, u - 5.0), min(y0, v - 5.0), max(x1, u + 5.0), max(y1, v + 5.0)
    return x0, y0, x1, y1


def view_rect_of_symbol(table):
    """(x0, y0, x1, y1) of a parts list on the page."""
    layout, corner = table_layout_of(table)
    return (corner[0], corner[1] - layout["height"], corner[0] + layout["width"], corner[1])


def component_anchor(view, body_names, middle=None):
    """A page point on the outline of the given bodies as the view shows them (the middle
    of the longest visible edge that is theirs: an edge where two components touch is the
    nearer one's), for a balloon's arrow. `middle`: centre_of(view), when the caller has it
    (it measures every part the view shows: once per parts list, not once per edge tried)."""
    if middle is None:
        middle = centre_of(view)
    doc = view.Document
    wanted = [doc.getObject(name) for name in body_names]
    wanted = [b for b in wanted if alive(b)]
    if not wanted:
        return None
    names = {b.Name for b in wanted}
    s = scale_of(view) or 1.0
    candidates = []
    drawn = _cosmetic_keys(view, s)  # (a trail line of an exploded view crossed the Base: its
    for edge in _visible_edges_local(view):  # balloon pointed at the line, not at the part)
        if drawn and _edge_key(edge) in drawn:
            continue
        at = (edge.FirstParameter + edge.LastParameter) / 2.0
        mid = edge.valueAt(at)
        try:
            t = edge.tangentAt(at)
            across = (-t.y, t.x)
        except Exception:
            across = (0.0, 0.0)
        candidates.append((edge.Length, (mid.x, mid.y), across))  # (as on the sheet)
    candidates.sort(key=lambda c: -c[0])
    fallback = None
    for _length, (mx, my), across in candidates:
        # The middle of an outline edge is where the sight line only touches its part: on
        # a round part the line lies along the round face and the measurement finds
        # nothing (a disc standing alone in an exploded view got no balloon). A point a
        # little to either side of the edge is looked at too.
        local = None
        for step in (0.0, 0.2, -0.2):
            test = (mx / s + across[0] * step, my / s + across[1] * step)
            test = core.turned(test, -rotation_of(view))
            if _sight_hit(view, wanted, test, middle=middle) is not None:
                local = test
                break
            if across == (0.0, 0.0):
                break
        if local is None:
            continue  # not on these bodies at all
        if fallback is None:
            fallback = (mx, my)
        owner = component_at(view, local, middle=middle)
        if owner is not None and owner.Name in names:
            x, y = view_position(view)
            return x + mx, y + my
    if fallback is None:
        return None
    x, y = view_position(view)
    return x + fallback[0], y + fallback[1]


def _visible_edges_local(view):
    _right_now(view)
    try:
        return list(view.getVisibleEdges(True))
    except Exception:
        return []


def _sight_line(view, local_point, middle=None):
    """The line through a point of a view along the view's direction, and that direction
    (towards the viewer). `middle`: centre_of(view) if the caller has it."""
    import Part

    axes = axes_of(view)
    if middle is None:
        middle = centre_of(view)
    p = core.to_model(axes, middle, local_point[0], local_point[1])
    d = axes[2]
    far = 1e4
    line = Part.makeLine(
        V(*core.v_add(p, core.v_mul(d, far))), V(*core.v_sub(p, core.v_mul(d, far)))
    )
    return line, d


def _sight_hit(view, bodies, local_point, tolerance=0.05, middle=None):
    """(body, depth) of the body nearest to the viewer that the sight line through a view
    point touches (depth: how far towards the viewer), or None.

    The line is in design coordinates (as the view shows the parts); a body's Shape is where
    it sits inside its component, so the line is taken into each body's component first (a
    design of inserted parts has every component moved: the VEX journey's balloons found no
    part and walked every edge of the view for minutes). A body whose box the line misses
    is passed over without measuring, and so is one whose box starts behind the part found
    (a parts list of 60 parts standing in rows measured every part behind the front one)."""
    import Part

    line, d = _sight_line(view, local_point, middle)
    ends = [line.Vertexes[0].Point, line.Vertexes[-1].Point]
    met = []
    for i, body in enumerate(bodies):
        try:
            shape = body.Shape
            place = _shown_placement(view, body)
            if place is False:
                continue  # (an exploded view whose storyboard hides this part)
            a, b = ends
            if place is not None:
                back = place.inverse()
                a, b = back.multVec(a), back.multVec(b)
            box = shape.BoundBox
            box.enlarge(tolerance)
            entry = _enters_box(a, b, box)
            if entry is not None:
                met.append((entry, i, body, shape, place, a, b))
        except Exception:
            continue
    met.sort(key=lambda m: m[:2])  # (the line starts at the viewer: the nearest box first)
    top = core.v_dot(tuple(ends[0]), d)
    length = (ends[1] - ends[0]).Length
    hits = []
    for entry, i, body, shape, place, a, b in met:
        if hits and top - entry * length < max(h[2] for h in hits) - 1e-5:
            break
        try:
            test = Part.makeLine(a, b)
            dist, pairs, shape = _nearest_to_line(shape, test, a, b, tolerance)
        except Exception:
            continue
        if dist > tolerance or not pairs:
            continue
        points = [p for p, _q in pairs]
        try:
            # (where the line runs along a face, distToShape gives any one point of it)
            points += [v.Point for v in shape.section(test).Vertexes]
        except Exception:
            pass
        if place is not None:
            points = [place.multVec(p) for p in points]
        hits.append((i, body, max(core.v_dot((p.x, p.y, p.z), d) for p in points)))
    best = None
    for _i, body, depth in sorted(hits, key=lambda h: h[0]):
        if best is None or depth > best[1] + 1e-6:
            best = (body, depth)
    return best


def _nearest_to_line(shape, line, a, b, tolerance):
    """(distance, [(point on the shape, point on the line)], the faces measured) from a shape
    to the line a-b, which starts and ends outside it: only the faces whose box the line
    passes through are measured. A gear has hundreds of faces and takes half a second whole:
    the balloons of a gearbox's parts list took 40 seconds."""
    import Part

    faces = shape.Faces
    if not faces:
        dist, pairs, _info = shape.distToShape(line)
        return dist, pairs, shape
    near = []
    for face in faces:
        box = face.BoundBox
        box.enlarge(tolerance)
        if _segment_meets_box(a, b, box):
            near.append(face)
    if not near:
        return float("inf"), [], shape
    dist, pairs = float("inf"), []
    for face in near:
        gap, found, _info = face.distToShape(line)
        if gap < dist - 1e-9:
            dist, pairs = gap, list(found)
        elif gap <= dist + 1e-9:
            pairs += found
    return dist, pairs, Part.makeCompound(near)


def _shown_placement(view, body):
    """Where a view shows the component a body sits in: the design's placement, or for an
    exploded view the storyboard's (None: not moved at all; False: not shown)."""
    place = _parent_placement(body)
    try:
        from . import drawing_exploded

        if not drawing_exploded.shows(view, body):
            return False
        move = drawing_exploded.body_move(view, body)
    except Exception:
        move = None
    if move is None:
        return place
    return move.multiply(place) if place is not None else move


def shape_shown(view, body):
    """A body's shape where `view` shows it, in the design's coordinates (an exploded view
    shows its parts where the storyboard puts them), or None when the view hides it."""
    from . import bodies, drawing_configuration

    if drawing_configuration.configuration_of(view):  # (as that configuration has it)
        return drawing_configuration.shape_of(view, body)
    shape = bodies.global_shape(body)
    try:
        from . import drawing_exploded

        if not drawing_exploded.shows(view, body):
            return None
        move = drawing_exploded.body_move(view, body)
    except Exception:
        move = None
    return shape.transformed(move.toMatrix(), True) if move is not None else shape


def _parent_placement(obj):
    """The design placement of the component a body sits in (None: at the design's root or
    not moved)."""
    try:
        parent = obj.getParentGeoFeatureGroup()
        place = parent.getGlobalPlacement() if parent is not None else None
    except Exception:
        return None
    if place is None or place.isIdentity():
        return None
    return place


def _segment_meets_box(a, b, box):
    """Whether the segment a-b passes through the box."""
    return _enters_box(a, b, box) is not None


def _enters_box(a, b, box):
    """How far along the segment a-b (0 to 1) it enters the box, None when it misses it (the
    slab test)."""
    t0, t1 = 0.0, 1.0
    for p, q, lo, hi in (
        (a.x, b.x, box.XMin, box.XMax),
        (a.y, b.y, box.YMin, box.YMax),
        (a.z, b.z, box.ZMin, box.ZMax),
    ):
        step = q - p
        if abs(step) < 1e-15:
            if p < lo or p > hi:
                return None
            continue
        u0, u1 = (lo - p) / step, (hi - p) / step
        if u0 > u1:
            u0, u1 = u1, u0
        t0, t1 = max(t0, u0), min(t1, u1)
        if t0 > t1:
            return None
    return t0


def component_at(view, local_point, sources=None, middle=None):
    """The component (or root body) a picked point of a view belongs to: the body nearest
    to the viewer along the sight line through it (where two touch, the one in front)."""
    hit = _sight_hit(view, sources or _view_sources(view), local_point, middle=middle)
    return hit[0] if hit is not None else None


def component_near(view, local_point, reach, sources=None, middle=None):
    """component_at for a click: the part at the point, or at one of eight points `reach`
    (view units) round it. A click on an outline edge lands a hair outside the part as
    often as inside, and exactly on a round part's outline the sight line only touches."""
    if middle is None:
        middle = centre_of(view)
    found = component_at(view, local_point, sources, middle)
    if found is not None or reach <= 0:
        return found
    for k in range(8):
        angle = math.pi * k / 4.0
        test = (
            local_point[0] + reach * math.cos(angle),
            local_point[1] + reach * math.sin(angle),
        )
        found = component_at(view, test, sources, middle)
        if found is not None:
            return found
    return None


def item_for_body(page, body):
    """The parts-list item number of the component a body is in."""
    table = parts_list_of(page)
    if table is None:
        return None
    for row in table_rows(table):
        if body.Name in row.get("bodies", []):
            return row["Item"]
    return None


# ------------------------------------------------------------------ keeping up with the design
def schema_length_unit():
    """The length unit FreeCAD writes values in now ("mm", "in", ...)."""
    try:
        unit = App.Units.Quantity(1.0, App.Units.Length).getUserPreferred()[2]
        return "in" if unit in ("in", '"') else unit
    except Exception:
        return "mm"


def refresh_dimensions(page):
    """Every dimension's text from its settings (drawing_annot.apply_dimension_text): a
    drawing in other units than FreeCAD's current ones, or a dimension with a tolerance
    or other text, writes its text itself and follows each value."""
    from . import drawing_annot

    return drawing_annot.refresh_dimension_texts(page)


def follow_assembly(page):
    """A Full Assembly drawing shows the design's bodies as they are now: a body or
    component added later comes into the views that show the whole design (and so into
    the parts list). True when the views changed."""
    if _get(page, "Fission180Contents", "") != "Full Assembly":
        return False
    wanted = design_bodies(page.Document)
    if not wanted:
        return False
    old = [s for s in (_get(page, "Fission180Sources", []) or []) if alive(s)]
    names = sorted(b.Name for b in wanted)
    if sorted(b.Name for b in old) == names:
        return False
    old_names = sorted(b.Name for b in old)
    page.Fission180Sources = wanted
    changed = []
    from . import drawing_configuration

    for view in all_views(page):
        if drawing_configuration.configuration_of(view):
            continue  # (it shows the bodies its configuration has)
        current = sorted(s.Name for s in _view_sources(view))
        if current == old_names or not current:
            if has_breakout(view):
                from . import drawing_breakout

                drawing_breakout.set_sources(view, wanted)  # its trimmed copy follows
            elif any(kind(s) == "DrawingDepth" for s in view.Source):
                # (an isometric view showing its parent's breakout)
                _add(view, "App::PropertyLinkListGlobal", "Fission180CutSources", list(wanted))
            else:
                view.Source = list(wanted)
            changed.append(view)
    for view in sorted(changed, key=lambda v: v.ID):
        try:
            view.recompute()
        except Exception as exc:
            warn("view %s: %s" % (view.Label, exc))
    log("drawing %s shows %d bodies now" % (page.Label, len(wanted)))
    return True


# (document name, view name) -> (where the components of the view's parts stood, the
# view's lines then) at the last look (follow_placements)
_PLACED = {}


def _placed_key(view):
    """Where the components of the parts a view draws stand ("" when it draws no body of
    its own: an exploded view's or a breakout's copy is followed by its own module)."""
    parts = []
    for src in drawing_light.real(s for s in getattr(view, "Source", []) or [] if alive(s)):
        if not alive(src) or kind(src) == "DrawingDepth":
            continue
        place = _parent_placement(src)
        pose = []
        if place is not None:
            b, q = place.Base, place.Rotation.Q
            pose = [round(v, 7) for v in (b.x, b.y, b.z, q[0], q[1], q[2], q[3])]
        parts.append([src.Name] + pose)
    return json.dumps(sorted(parts)) if parts else ""


def _lines_key(view):
    """A short summary of the lines a view has drawn: they change when TechDraw draws the view again with the parts
    elsewhere. (Not drawing_drawn.mark: a view can be drawn again where its parts were, before the light copies of them
    have moved.)"""

    def work():
        total, count = 0.0, 0
        for edge in _visible_edges_local(view):
            try:
                box = edge.BoundBox
            except Exception:
                continue
            count += 1
            total += box.XMin + 2.0 * box.YMin + 3.0 * box.XMax + 5.0 * box.YMax
        return "%d:%.6f" % (count, total)

    from . import drawing_drawn

    drawn = drawing_drawn.of(view)
    return work() if drawn is None else drawn.keep("where they are", work)  # no-tr


def _techdraw_busy():
    """With the window: TechDraw is still working out a view's lines in Qt's thread pool
    (what the views show is their old lines until it is done)."""
    if not App.GuiUp:
        return False
    try:
        from .compat import QtCore

        return QtCore.QThreadPool.globalInstance().activeThreadCount() > 0
    except Exception:
        return False


def waiting_views(doc):
    """The views the next recompute of the design draws (new or changed ones)."""
    return [v for v in doc.Objects if is_view(v) and "Touched" in getattr(v, "State", [])]


def just_drawn(views):
    """Without the window: these views were drawn a moment ago, their parts where they stand.
    follow_placements drew every new view a second time (a gearbox's four: 40 s more)."""
    if App.GuiUp:
        return
    for view in views:
        try:
            if alive(view):
                _PLACED[(view.Document.Name, view.Name)] = (_placed_key(view), _lines_key(view))
        except Exception as exc:
            log("view just drawn: %s" % exc)


def follow_placements(page):
    """A view draws its parts where their components stand, but TechDraw draws a view
    again only when a body it links changed: a component moved (Move, a joint, Undo of
    either) could leave the views showing it where it was. A view whose parts' components
    stand elsewhere than at the last look, and whose lines are still the ones it had then
    (nothing drew it again meanwhile), is drawn again: with the window noted in
    drawing_exploded.STALE (drawn once TechDraw is idle), without it at once. While
    TechDraw is still drawing (with the window), nothing is decided: a later look does.
    Returns the names of the views to be drawn again."""
    if _techdraw_busy():
        return []
    doc = page.Document
    again = []
    for view in all_views(page):
        key = _placed_key(view)
        if not key:
            continue
        memo = (doc.Name, view.Name)
        old = _PLACED.get(memo)
        # (the lines are read at every look: a view drawn again meanwhile for any reason,
        # this module's own request included, is then known to show the parts as they stand)
        lines = _lines_key(view)
        _PLACED[memo] = (key, lines)
        if old is None and not App.GuiUp:
            again.append(view)  # (without the window nobody saw what moved before this look)
        elif old is not None and old[0] != key and old[1] == lines:
            again.append(view)
    for view in again:
        if App.GuiUp:
            from . import drawing_exploded

            drawing_exploded.STALE.add((doc.Name, view.Name))
            continue
        try:
            view.touch()
            view.recompute()
        except Exception as exc:
            warn("view %s: %s" % (view.Label, exc))
        _PLACED[(doc.Name, view.Name)] = (_placed_key(view), _lines_key(view))
    if again:
        log("drawing %s: %d view(s) drawn again (a component moved)" % (page.Label, len(again)))
    return [v.Name for v in again]


def _has_part(view):
    """False when nothing a view draws has a shape any more."""
    from . import drawing_configuration

    if drawing_configuration.configuration_of(view):
        return not drawing_configuration.copy_of(view).Shape.isNull()
    for source in list(_view_sources(view)):
        try:
            if not source.Shape.isNull() and source.Shape.Edges:
                return True
        except Exception:
            return True  # (cannot tell)
    return False


def _show_with_design(view):
    """TechDraw keeps the last lines it drew when a view has nothing left to draw: the sheet
    and its PDF went on showing a part that was deleted. Such a view is hidden, and shown
    again when its part is back (Undo). A straight section whose cut line no longer crosses
    the part keeps its last picture too: that is written under it. True when this changed."""
    from . import drawing_carry, drawing_track

    changed = False
    empty = not _has_part(view)
    if empty != bool(_get(view, EMPTIED, False)):
        _add(view, "App::PropertyBool", EMPTIED, empty)
        _set_shown(view, not empty and drawing_carry.stand_in(view) is None)
        if empty:
            drawing_track.note_emptied(view)
        changed = True
    if view.TypeId == SECTION and not empty:
        off = not _plane_cuts(view)
        if off != bool(_get(view, CUT_OFF, False)):
            _add(view, "App::PropertyBool", CUT_OFF, off)
            apply_caption(view)
            changed = True
    return changed


def _plane_cuts(section):
    """True when a straight section's plane goes through one of the parts it shows."""
    import Part

    from . import bodies

    origin, normal = V(section.SectionOrigin), V(section.SectionNormal)
    if normal.Length < 1e-9:
        return True
    turn = App.Rotation(normal, V(0, 0, 1))
    for source in _view_sources(section):
        try:
            shape = Part.Shape(bodies.global_shape(source))
            shape.Placement = App.Placement(turn.multVec(origin) * -1.0, turn).multiply(
                shape.Placement
            )
            box = shape.BoundBox
            if box.ZMin < -1e-6 and box.ZMax > 1e-6:
                return True
        except Exception as exc:
            log("section %s: %s" % (section.Label, exc))
            return True
    return False


def _refresh_configurations(page):
    """The views of a configuration follow the design (drawing_configuration.refresh) and are
    drawn again: with the window once TechDraw is idle, as an exploded view's."""
    from . import drawing_configuration, drawing_exploded

    again = drawing_configuration.refresh(page)
    for view in again:
        if App.GuiUp:
            drawing_exploded.STALE.add((page.Document.Name, view.Name))
        else:
            view.touch()
            view.recompute()
    return bool(again)


def refresh(page):
    """After the design changed: the bodies a Full Assembly drawing shows, title block,
    parts list, centre marks. True when anything changed."""
    from . import drawing_drawn

    with drawing_drawn.looked_at(all_views(page)):
        return _refresh(page)


def _refresh(page):
    changed = False
    try:
        changed |= follow_assembly(page)
    except Exception as exc:
        warn("drawing contents: %s" % exc)
    for view in all_views(page):
        try:
            changed |= _show_with_design(view)
        except Exception as exc:
            warn("view %s: %s" % (view.Label, exc))
        try:
            from . import drawing_spots

            changed |= drawing_spots.follow(view)
        except Exception as exc:
            warn("place of %s: %s" % (view.Label, exc))
    try:
        changed |= follow_parts(page)
    except Exception as exc:
        warn("views in a part's own axes: %s" % exc)
    for view in drawing_light.refresh(page):  # (parts that have modeled threads now)
        changed = True
        if App.GuiUp:
            from . import drawing_exploded

            drawing_exploded.STALE.add((page.Document.Name, view.Name))
        else:
            view.recompute()
    redrawing = []
    try:
        redrawing = follow_placements(page)
        changed |= bool(redrawing)
    except Exception as exc:
        warn("moved components: %s" % exc)
    if App.GuiUp and not _techdraw_busy():
        from . import drawing_drawn, drawing_exploded

        for view in drawing_drawn.ask_again(all_views(page)):
            drawing_exploded.STALE.add((page.Document.Name, view.Name))
    if not App.GuiUp:
        # (with the window drawing_ui does it once TechDraw has drawn the views)
        from . import drawing_track

        try:
            _draw_details_again(page)
        except Exception as exc:
            warn("detail views: %s" % exc)
        changed |= drawing_track.follow_page(page)
    try:
        changed |= refresh_title(page)
    except Exception as exc:
        warn("drawing title block: %s" % exc)
    try:
        changed |= refresh_dimensions(page)
    except Exception as exc:
        warn("dimensions: %s" % exc)
    for view in all_views(page):
        try:
            if has_breakout(view):
                from . import drawing_breakout

                changed |= drawing_breakout.refresh(view)
            else:
                changed |= refresh_depth(view)
        except Exception as exc:
            warn("section depth / breakout of %s: %s" % (view.Label, exc))
    try:
        from . import drawing_exploded  # exploded views follow their storyboards

        changed |= drawing_exploded.refresh(page)
    except Exception as exc:
        warn("exploded views: %s" % exc)
    try:
        changed |= _refresh_configurations(page)
    except Exception as exc:
        warn("views of a configuration: %s" % exc)
    table = parts_list_of(page)
    if table is not None:
        try:
            changed |= refresh_parts_list(table)
        except Exception as exc:
            warn("parts list: %s" % exc)
    try:
        from . import drawing_holetable  # hole tables follow their holes

        changed |= drawing_holetable.refresh(page)
    except Exception as exc:
        warn("hole tables: %s" % exc)
    try:
        from . import drawing_configtable

        changed |= drawing_configtable.refresh(page)
    except Exception as exc:
        warn("configuration tables: %s" % exc)
    try:
        # (arrows on their parts; with the window, while TechDraw still draws, or for a view
        # still to be drawn again, a later look does it: the lines are the old ones until
        # then, drawing_ui._follow_when_drawn)
        if not _techdraw_busy():
            skip = ()
            if App.GuiUp:
                from . import drawing_exploded

                skip = set(redrawing) | {
                    n for d, n in drawing_exploded.STALE if d == page.Document.Name
                }
            changed |= follow_balloons(page, skip=skip)
    except Exception as exc:
        warn("balloons: %s" % exc)
    try:
        from . import flatpattern_drawing  # a flat pattern's bend table (sm-flat)

        changed |= flatpattern_drawing.refresh(page)
    except Exception as exc:
        warn("bend table: %s" % exc)
    for view in all_views(page):
        try:
            changed |= follow_center_marks(view)
        except Exception as exc:
            warn("centre marks of %s: %s" % (view.Label, exc))
        try:
            changed |= follow_centerlines(view)
        except Exception as exc:
            warn("centre lines of %s: %s" % (view.Label, exc))
        try:
            from . import drawing_holenote  # a cosmetic thread's own circle, seen end on

            changed |= drawing_holenote.sync_thread_marks(view)
        except Exception as exc:
            warn("threads of %s: %s" % (view.Label, exc))
        try:
            from . import drawing_tools

            changed |= drawing_tools.follow_mark_patterns(view)
        except Exception as exc:
            warn("centre mark patterns of %s: %s" % (view.Label, exc))
        try:
            changed |= refresh_auto_marks(view)
        except Exception as exc:
            warn("automatic centre marks of %s: %s" % (view.Label, exc))
        try:
            changed |= refresh_extensions(view)
        except Exception as exc:
            warn("edge extensions of %s: %s" % (view.Label, exc))
    try:
        from . import drawing_annot

        changed |= drawing_annot.follow(page, geometry=True)
    except Exception as exc:
        warn("annotations: %s" % exc)
    try:
        from . import drawing_letters

        changed |= drawing_letters.refresh(page)
    except Exception as exc:
        warn("letters of details: %s" % exc)
    if not App.GuiUp:
        drawing_track.tell_hidden(page.Document.Name)
    return changed


# ------------------------------------------------------------------ deleting
def dependents(obj):
    """What goes with a drawing object when it is deleted (Fusion: a view takes its
    dimensions, balloons, and the views made from it)."""
    found = []
    todo = [obj]
    seen = set()
    while todo:
        current = todo.pop()
        if current.Name in seen:
            continue
        seen.add(current.Name)
        found.append(current)
        for user in getattr(current, "InList", []):
            if user.TypeId in (DIMENSION, BALLOON, SECTION, DETAIL, BROKEN, COMPLEX):
                todo.append(user)
            elif user.TypeId == SYMBOL and kind(user) in (
                "PartsList",
                "DrawingAnnotation",
                "HoleTable",
            ):
                todo.append(user)
            elif is_view(user) and same(_get(user, "Fission180Parent", None), current):
                todo.append(user)
        if current.TypeId == GROUP:
            todo += list(current.Views)
    return found


def delete_objects(doc, objects):
    """Delete drawing objects and what depends on them (Fusion: a view takes its
    dimensions, balloons and the views made from it along). Returns the deleted names."""
    names = []
    from . import drawing_carry

    for obj in objects:
        if alive(obj) and obj.TypeId == BROKEN:
            drawing_carry.before_break_goes(obj)
    for obj in objects:
        if not alive(obj):
            continue
        for target in dependents(obj):
            if target.Name not in names:
                names.append(target.Name)
    # a broken view's original comes back; its break line goes
    for name in list(names):
        obj = doc.getObject(name)
        if obj is not None and obj.TypeId == BROKEN:
            original = _get(obj, "Fission180BrokenOf", None)
            if alive(original) and original.Name not in names:
                _set_shown(original, True)
            for marker in obj.Breaks:
                if marker.Name not in names:
                    names.append(marker.Name)
        # a section's cut line (several segments) and a breakout's trimmed copy go with it
        if obj is not None and is_view(obj):
            for helper in (
                _get(obj, "CuttingToolWireObject", None),
                _get(obj, "Fission180DepthClip", None),
            ):
                if alive(helper) and helper.Name not in names:
                    names.append(helper.Name)
            # an exploded view's copy goes when no view that stays draws it
            copy = _get(obj, "Fission180Exploded", None)
            if alive(copy) and copy.Name not in names:
                users = [u for u in copy.InList if is_view(u) and u.Name not in names]
                if not users:
                    names.append(copy.Name)
    names += [n for n in drawing_light.unused(doc, names) if n not in names]
    rank = {DIMENSION: 0, BALLOON: 0, SYMBOL: 0, ANNOTATION: 0}
    order = [doc.getObject(n) for n in names if doc.getObject(n) is not None]
    if any(o.TypeId in (DETAIL, COMPLEX) for o in order):
        wait_for_detail_cuts()
    order.sort(key=lambda o: (rank.get(o.TypeId, 1), -o.ID))
    removed = []
    for obj in order:
        if not alive(obj):
            continue
        try:
            page = page_of(obj)
            name = obj.Name
            if page is not None and obj in list(page.Views):
                try:
                    page.removeView(obj)
                except Exception:
                    pass
            doc.removeObject(name)
            removed.append(name)
        except Exception as exc:
            warn("could not delete %s: %s" % (getattr(obj, "Label", "?"), exc))
    return removed


def _draw_details_again(page):
    """Without a window: the page's detail views as the design is now (a design changed twice
    in a row left them at the first change: wait_for_detail_cuts), and its aligned sections
    (TechDraw lays them flat in a thread: they stayed empty without a window)."""
    details = [
        v
        for v in all_views(page)
        if v.TypeId == DETAIL
        or (v.TypeId == COMPLEX and _get(v, "ProjectionStrategy", "") == "Aligned")
    ]
    if not details:
        return
    wait_for_detail_cuts()
    for view in details:
        view.touch()
        view.recompute()
    wait_for_detail_cuts()


def wait_for_detail_cuts(timeout_ms=30000):
    """Without a window, TechDraw (1.1) works a detail view out at once and then a second
    time in a thread it never waits for (DrawViewDetail::detailExec has no return after its
    no-GUI branch). A detail deleted (or its document closed) while that thread ran ended
    FreeCAD ("QUnhandledException", drawings bug hunt 2, 2026-12-18). Waits for the threads
    when there is no window (with one, the cut runs once and is waited for)."""
    if App.GuiUp:
        return True
    try:
        from .compat import QtCore, running_qt

        done = bool(QtCore.QThreadPool.globalInstance().waitForDone(int(timeout_ms)))
        # TechDraw hears that the cut is done through an event, and leaves a detail as it is
        # until then: without events it never drew the detail again after the first time (the
        # DXF went on showing a hole that was deleted; drawings bug hunt 3, 2026-12-21).
        running_qt().processEvents()
        return done
    except Exception as exc:
        log("waiting for detail cuts: %s" % exc)
        return False


def delete_drawing(page):
    """A whole drawing: its views, annotations and its sheet."""
    doc = page.Document
    objects = list(page.Views)
    removed = delete_objects(doc, objects)
    template = _get(page, "Template", None)
    name = page.Name
    doc.removeObject(name)
    if alive(template):
        doc.removeObject(template.Name)
    return removed + [name]


# ------------------------------------------------------------------ export
def export_pdf(page, path):
    """The sheet as a PDF with layers, searchable text, links and metadata
    (drawing_pdf_export.py; needs FreeCAD's GUI: TechDraw prints its own page view)."""
    from . import drawing_late, drawing_pdf_export

    drawing_late.must_be_ready([page])
    return drawing_pdf_export.export([page], path)


def sheet_size_of(page):
    """(width, height) of the sheet in mm."""
    try:
        template = page.Template
        width, height = _value(template.Width), _value(template.Height)
        if width > 0 and height > 0:
            return width, height
    except Exception:
        pass
    return core.sheet_size(standard_of(page), sheet_of(page))


def print_pdf(page, path):
    """The sheet as TechDraw prints it (Qt's PDF writer), nothing added."""
    import TechDrawGui

    from . import drawing_late

    drawing_late.must_be_ready([page])
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    TechDrawGui.exportPageAsPdf(page, path)
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise DrawingError(tr("The PDF could not be written to {path}.", path=path))
    return path


def export_dxf(page, path, unit=None):
    """The sheet as a DXF (R12): frame and title block, every view (visible, hidden,
    centre lines on their own layers), dimensions, text, balloons and the parts list. Its
    numbers are in the drawing's units (Fusion: an inch drawing's DXF is in inches), or `unit`."""
    from . import drawing_late

    drawing_late.must_be_ready([page])
    dxf = core.DxfWriter(unit=unit or units_of(page))
    dxf.layer("SHEET", 7)
    dxf.layer("VISIBLE", 7)
    dxf.layer("HIDDEN", 8, "HIDDEN")
    dxf.layer("CENTER", 1, "CENTER")
    dxf.layer("HATCH", 8)
    dxf.layer("THREAD", 8)
    dxf.layer("DIMENSIONS", 3)
    dxf.layer("TEXT", 7)
    dxf.layer("TABLE", 7)
    standard, sheet = standard_of(page), sheet_of(page)
    try:
        dxf.limits = core.sheet_size(standard, sheet)  # (the paper: $LIMMIN / $LIMMAX)
    except Exception:
        pass
    write_sheet(dxf, page)
    from . import export

    with export.whole(path, DrawingError) as part:
        with open(part, "w", encoding="utf-8", newline="\r\n") as handle:
            handle.write(dxf.to_text())
    return path


def write_sheet(dxf, page):
    """Everything a sheet shows, given to a writer as lines, circles, arcs, texts and filled
    arrow heads in page mm on named layers: core.DxfWriter, or drawing_pdf_plain.SheetInk, which
    also takes the frame's line widths (`pen`) and pictures (`image`)."""
    standard, sheet = standard_of(page), sheet_of(page)
    values = title(page)
    for prim in core.template_primitives(
        standard,
        sheet,
        values,
        bool(_get(page, "Fission180TitleBlock", True)),
        layout_of(page),
        page.ProjectionType,
    ):
        dxf.pen = prim[-1] if prim[0] in ("line", "circle") else None
        if prim[0] == "line":
            dxf.line(prim[1], prim[2], prim[3], prim[4], "SHEET")
        elif prim[0] == "circle":
            dxf.circle(prim[1], prim[2], prim[3], "SHEET")
        elif prim[0] == "image":
            if hasattr(dxf, "image"):  # (a DXF of this kind, R12, holds no pictures)
                dxf.image(*prim[1:6])
        elif prim[4]:
            align = {"middle": "center", "end": "right"}.get(prim[6], "left")
            dxf.text(prim[1], prim[2], prim[3], prim[4], "SHEET", align)
    dxf.pen = None
    for view in all_views(page):
        if not _get(view, "Visibility", True):
            continue
        _dxf_view(dxf, view)
    for obj in annotations(page):
        if not _get(obj, "Visibility", True):
            continue  # (what it measured or numbered is gone from the design)
        try:
            dxf_object(dxf, obj)
        except Exception as exc:
            warn("sheet: %s: %s" % (getattr(obj, "Label", "?"), exc))


def _dxf_edge(dxf, edge, ox, oy, layer):
    import Part

    curve = edge.Curve
    if isinstance(curve, Part.Circle):
        c = curve.Center
        r = curve.Radius
        if edge.isClosed():
            dxf.circle(ox + c.x, oy + c.y, r, layer)
            return
        a = edge.valueAt(edge.FirstParameter)
        b = edge.valueAt(edge.LastParameter)
        m = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
        start = math.degrees(math.atan2(a.y - c.y, a.x - c.x))
        end = math.degrees(math.atan2(b.y - c.y, b.x - c.x))
        mid = math.degrees(math.atan2(m.y - c.y, m.x - c.x))
        # counter-clockwise from start must pass through mid; else swap
        if (mid - start) % 360.0 > (end - start) % 360.0:
            start, end = end, start
        dxf.arc(ox + c.x, oy + c.y, r, start, end, layer)
        return
    if curve.__class__.__name__ in ("Line", "LineSegment"):
        a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
        dxf.line(ox + a.x, oy + a.y, ox + b.x, oy + b.y, layer)
        return
    try:
        points = edge.discretize(Deflection=0.02)
    except Exception:
        points = [edge.Vertexes[0].Point, edge.Vertexes[-1].Point]
    dxf.polyline([(ox + p.x, oy + p.y) for p in points], layer)


def _cosmetic_layers(view, s):
    """{_edge_key: layer} of the view's TechDraw centre lines and of its cosmetic lines that
    are not solid, as getVisibleEdges(True) gives them (scaled by s): a dash-dot line (a
    centre line, a centre mark pattern's) goes on CENTER, a dashed one (a hidden thread's
    circle) on HIDDEN, a thread's thin line on THREAD. They were all solid lines on
    VISIBLE."""
    layers = {}
    i = 0
    while i < 5000:
        name = "Edge%d" % i
        try:
            edge = view.getEdgeBySelection(name)
        except Exception:
            break
        if edge is None:
            break
        i += 1
        layer = None
        try:
            if view.getCenterLineBySelection(name) is not None:
                layer = "CENTER"
        except Exception:
            pass
        if layer is None:
            try:
                cosmetic = view.getCosmeticEdgeBySelection(name)
                style = cosmetic.Format.get("style") if cosmetic is not None else None
                layer = {LINE_DASHDOT: "CENTER", LINE_DASHED: "HIDDEN"}.get(style)
                if cosmetic is not None and style == 1 and cosmetic.Format.get("weight", 1) < 0.2:
                    layer = "THREAD"  # (a thread's thin line: R12 has no line widths)
                    if abs(cosmetic.Format.get("weight", 1) - 0.13) < 1e-6:
                        layer = "HATCH"  # (drawing_cut's)
            except Exception:
                pass
        if layer:
            try:
                scaled = edge.copy()
                scaled.scale(s, V(0, 0, 0))
                layers[_edge_key(scaled)] = layer
            except Exception:
                continue
    return layers


def cosmetic_of(view, name):
    """The added line an edge of a view is, or None (TechDraw raises for any other edge)."""
    try:
        return view.getCosmeticEdgeBySelection(name)
    except Exception:
        return None


def _cosmetic_keys(view, s):
    """{_edge_key} of the lines Fission 180 drew on a view (trail lines, centre marks, threads),
    as getVisibleEdges(True) gives them (scaled by s)."""
    keys = set()
    if not (_get(view, "CosmeticEdges", None) or _get(view, "CenterLines", None)):
        return keys
    for i in range(5000):
        name = "Edge%d" % i
        try:
            edge = view.getEdgeBySelection(name)
        except Exception:
            break
        if edge is None:
            break
        try:
            if cosmetic_of(view, name) is None and view.getCenterLineBySelection(name) is None:
                continue
            scaled = edge.copy()
            scaled.scale(s, V(0, 0, 0))
            keys.add(_edge_key(scaled))
        except Exception:
            continue
    return keys


def _edge_key(edge, digits=4):
    """What an edge of a view looks like on the paper (kind, ends, centre, radius), rounded:
    a hidden edge with the key of a visible one lies right under it."""
    import Part

    def pt(p):
        return (round(p.x, digits), round(p.y, digits))

    try:
        curve = edge.Curve
        ends = tuple(sorted(pt(v.Point) for v in edge.Vertexes))
        if isinstance(curve, Part.Circle):
            return ("circle", pt(curve.Center), round(curve.Radius, digits), ends)
        if curve.__class__.__name__ in ("Line", "LineSegment"):
            return ("line", ends)
        box = edge.BoundBox
        return (
            "curve",
            ends,
            tuple(round(v, digits) for v in (box.XMin, box.YMin, box.XMax, box.YMax)),
            round(edge.Length, digits),
        )
    except Exception:
        return None


DETAIL_FUDGE = 1.01  # TechDraw's DrawViewDetail cuts 1% beyond the circle (m_fudge)


def _detail_clip(view):
    """The boundary of a detail view on the paper (scaled, from the view's centre): exactly
    the asked circle (or square, TechDraw's square matting). TechDraw cuts the part 1% beyond
    it and hides that rim under the white matting on the sheet; a DXF has no matting, so the
    lines are trimmed to the boundary and the cut's own rim (8.08 for a circle of 8) is left
    out. {"face", "outline", "rim"} or None."""
    import Part

    try:
        r = _value(view.Radius) * (scale_of(view) or 1.0)
        if r <= 1e-9:
            return None
        square = (
            App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations").GetInt(
                "MattingStyle", 0
            )
            != 0
        )
        if square:
            corners = [V(-r, -r, 0), V(r, -r, 0), V(r, r, 0), V(-r, r, 0), V(-r, -r, 0)]
            wire = Part.makePolygon(corners)
            outline = wire
        else:
            outline = Part.makeCircle(r)
            wire = Part.Wire(outline)
        return {"face": Part.Face(wire), "outline": outline, "r": r, "square": square}
    except Exception as exc:
        warn("DXF: boundary of %s: %s" % (getattr(view, "Label", "?"), exc))
        return None


def is_detail_rim(view, edge, scaled=False, tol=1e-3):
    """True for an edge of a detail view (unscaled view coordinates, or scaled ones with
    scaled=True) that is only the rim of TechDraw's cut, 1% beyond the detail's circle and
    hidden under its white matting on the sheet: not a line of the part. It was offered
    to clicks and to centre marks (a centre mark of 9.09 on a detail of 9, a dimension
    of 18.18)."""
    clip = detail_clip(view, scaled)
    return clip is not None and _on_rim(edge, clip, tol)


def detail_clip(view, scaled=False):
    """The boundary TechDraw cuts a detail view at, for _on_rim; None for any other view."""
    if getattr(view, "TypeId", "") != DETAIL:
        return None
    try:
        r = _value(view.Radius) * ((scale_of(view) or 1.0) if scaled else 1.0)
        square = (
            App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations").GetInt(
                "MattingStyle", 0
            )
            != 0
        )
    except Exception:
        return None
    return {"r": r, "square": square}


def _on_rim(edge, clip, tol=1e-3):
    """The edge is part of the cut's rim, 1% beyond a detail view's boundary."""
    import Part

    rim = clip["r"] * DETAIL_FUDGE
    try:
        if clip["square"]:
            box = edge.BoundBox
            return (
                abs(box.XMin - box.XMax) < tol
                and abs(abs(box.XMin) - rim) < tol
                or abs(box.YMin - box.YMax) < tol
                and abs(abs(box.YMin) - rim) < tol
            )
        curve = edge.Curve
        return (
            isinstance(curve, Part.Circle)
            and math.hypot(curve.Center.x, curve.Center.y) < tol
            and abs(curve.Radius - rim) < tol
        )
    except Exception:
        return False


def _clipped(edges, clip):
    """A detail view's edges trimmed to its boundary, without the cut's rim."""
    out = []
    r = clip["r"]
    for edge in edges:
        if _on_rim(edge, clip):
            continue
        try:
            box = edge.BoundBox
            corners = [(x, y) for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax)]
            if clip["square"]:
                far = max(max(abs(x), abs(y)) for x, y in corners)
            else:
                far = max(math.hypot(x, y) for x, y in corners)
            if far <= r + 1e-6:
                out.append(edge)
                continue
            out.extend(e for e in edge.common(clip["face"]).Edges if e.Length > 1e-6)
        except Exception:
            out.append(edge)
    return out


def _same_segment(edge, segments):
    try:
        a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
    except Exception:
        return False
    for p, q in segments:
        if (
            math.hypot(a.x - p[0], a.y - p[1]) < 1e-4 and math.hypot(b.x - q[0], b.y - q[1]) < 1e-4
        ) or (
            math.hypot(a.x - q[0], a.y - q[1]) < 1e-4 and math.hypot(b.x - p[0], b.y - p[1]) < 1e-4
        ):
            return True
    return False


def dxf_object(dxf, obj):
    """One dimension, text, balloon, symbol or table of a sheet as a DXF holds it."""
    if obj.TypeId == DIMENSION:
        _dxf_dimension(dxf, obj)
    elif obj.TypeId == ANNOTATION:
        lines = [core.said_line(line) for line in obj.Text]
        size = _value(obj.TextSize)
        x, y = _value(obj.X), _value(obj.Y)
        room = _value(_get(obj, "MaxWidth", 0.0))
        if room > 0.0:  # (a note in a box: wrapped in it, from its left edge)
            lines = [part for line in lines for part in _wrapped(line, size, room)]
        top = y - 0.7 * size + (len(lines) - 1) * size * NOTE_LINE / 2.0
        # (several lines start under one another, as on the sheet)
        many = len(lines) > 1 or room > 0.0
        align = "left" if many else "center"
        wide = room if room > 0.0 else max(text_width(line, size) for line in lines)
        left = x - wide / 2.0 if many else x
        for i, line in enumerate(lines):
            dxf.text(left, top - i * size * NOTE_LINE, size, line, "TEXT", align)
    elif obj.TypeId == BALLOON:
        _dxf_balloon(dxf, obj)
    elif kind(obj) == "DrawingAnnotation":
        from . import drawing_annot

        drawing_annot.to_dxf(dxf, obj)
    elif kind(obj) in (
        "PartsList",
        "BendTable",
        "RevisionTable",
        "HoleTable",
        "ConfigurationTable",
    ):
        if kind(obj) == "PartsList":
            layout, corner = table_layout_of(obj)
        elif kind(obj) == "RevisionTable":
            from . import drawing_revisions

            layout, corner = drawing_revisions.layout_of(obj)
        elif kind(obj) == "ConfigurationTable":
            from . import drawing_configtable

            layout, corner = drawing_configtable.layout_of(obj)
        elif kind(obj) == "HoleTable":
            from . import drawing_holetable

            layout, corner = drawing_holetable.layout_of(obj)
        else:  # a flat pattern's bend table (flatpattern_drawing.py; wave 8: it was
            # left out of the DXF, so of the AI's picture of the sheet too)
            from . import flatpattern_drawing

            layout = flatpattern_drawing.layout_of(obj)
            corner = (
                _value(obj.X) - layout["width"] / 2.0,
                _value(obj.Y) + layout["height"] / 2.0,
            )
        for x1, y1, x2, y2, _w in layout["lines"]:
            dxf.line(
                corner[0] + x1, corner[1] + y1, corner[0] + x2, corner[1] + y2, "TABLE"
            )
        for x, y, size, text, anchor in layout["texts"]:
            dxf.text(
                corner[0] + x,
                corner[1] + y,
                size,
                text,
                "TABLE",
                "center" if anchor == "middle" else "left",
            )


def _dxf_view(dxf, view):
    ox, oy = view_position(view)
    s = scale_of(view)
    marks = []
    for mark in center_marks(view):
        cx, cy = mark["c"]
        reach = mark["r"] + CENTER_EXTENSION / (s or 1.0)
        marks.append(((s * (cx - reach), s * cy), (s * (cx + reach), s * cy)))
        marks.append(((s * cx, s * (cy - reach)), (s * cx, s * (cy + reach))))
    auto = auto_marks_of(view)
    for cx, cy, r in auto.get("marks", []):
        reach = r + CENTER_EXTENSION / (s or 1.0)
        marks.append(((s * (cx - reach), s * cy), (s * (cx + reach), s * cy)))
        marks.append(((s * cx, s * (cy - reach)), (s * cx, s * (cy + reach))))
    for x1, y1, x2, y2 in auto.get("lines", []):
        marks.append(((s * x1, s * y1), (s * x2, s * y2)))
    turn = rotation_of(view)

    def on_sheet(lines):  # (a turned view's own lines, from getVisibleEdges, are turned)
        return [(core.turned(p, turn), core.turned(q, turn)) for p, q in lines]

    if abs(turn) > 1e-9:
        marks = on_sheet(marks)
    for p, q in marks:
        dxf.line(ox + p[0], oy + p[1], ox + q[0], oy + q[1], "CENTER")
    extended = []  # (the extension lines: TechDraw lists them with the view's edges too)
    for item in extensions_of(view):
        point = item.get("point")
        for key in ("a", "b"):
            sig = item.get(key) or []
            if point and len(sig) == 4:
                ends = ((sig[0], sig[1]), (sig[2], sig[3]))
                near = min(ends, key=lambda e: math.hypot(e[0] - point[0], e[1] - point[1]))
                a = local_to_page(view, near)
                b = local_to_page(view, point)
                dxf.line(a[0], a[1], b[0], b[1], "VISIBLE")
                extended.append(((s * near[0], s * near[1]), (s * point[0], s * point[1])))
    if abs(turn) > 1e-9:
        extended = on_sheet(extended)
    cosmetic_layers = _cosmetic_layers(view, s)
    hatch = []
    if has_breakout(view):
        from . import drawing_breakout

        for x1, y1, x2, y2 in drawing_breakout.hatch_of(view):
            hatch.append(((s * x1, s * y1), (s * x2, s * y2)))
        if abs(turn) > 1e-9:
            hatch = on_sheet(hatch)
    from . import drawing_depth

    def deeper(edge):
        return (is_section(view) or view.TypeId == DETAIL) and drawing_depth.is_hidden(
            view, edge, s
        )

    try:
        visible = view.getVisibleEdges(True)
    except Exception:
        visible = []
    clip = _detail_clip(view) if view.TypeId == DETAIL else None
    if clip is not None:
        visible = _clipped(visible, clip)
    drawn = set()
    for edge in visible:
        if _same_segment(edge, marks) or _same_segment(edge, hatch) or deeper(edge):
            continue
        if _same_segment(edge, extended):
            continue  # (written above; it was written twice)
        key = _edge_key(edge)
        # a centre line (Centerline), a centre mark pattern's dash-dot line, a hidden
        # thread's dashed circle: on their layers (they were solid lines on VISIBLE)
        _dxf_edge(dxf, edge, ox, oy, cosmetic_layers.get(key, "VISIBLE"))
        drawn.add(key)
    if clip is not None and _get(view, "ShowMatting", True):
        _dxf_edge(dxf, clip["outline"], ox, oy, "VISIBLE")
    for p, q in hatch:
        dxf.line(ox + p[0], oy + p[1], ox + q[0], oy + q[1], "HATCH")
    if _get(view, "HardHidden", False):
        try:
            hidden = view.getHiddenEdges(True)
            for edge in _clipped(hidden, clip) if clip is not None else hidden:
                # (a hidden edge right under a visible one, a through hole's far end seen
                # through it, was written a second time on HIDDEN: on the sheet the visible
                # line covers it, in the DXF it was a duplicate; Fusion leaves it out)
                key = _edge_key(edge)
                if not deeper(edge) and (key is None or key not in drawn):
                    _dxf_edge(dxf, edge, ox, oy, "HIDDEN")
                    drawn.add(key)
        except Exception:
            pass
    dxf_view_notes(dxf, view)
    if is_section(view):
        from . import drawing_cut

        # (hatched by Fission 180 itself: its lines came with the view's)
        if drawing_cut.hatched(view) and not drawing_cut._own(view):
            try:
                for a, b in on_sheet(section_hatch(view)):
                    dxf.line(ox + a[0], oy + a[1], ox + b[0], oy + b[1], "HATCH")
            except Exception as exc:
                warn("DXF: hatching of %s: %s" % (view.Label, exc))


def dxf_view_notes(dxf, view):
    """What a view writes round itself and on its parent: its caption, a section's cut line
    with its letters, a detail's circle with its letter."""
    label = _get(view, "Caption", "") or ""  # no-tr
    if label:
        ox, oy = view_position(view)
        half_h = view_extent(view)[1]
        dxf.text(ox, oy - half_h - CAPTION_DROP, _label_size(), label, "TEXT", "center")
    if is_section(view):
        _dxf_section_line(dxf, view)
    if view.TypeId == DETAIL:
        parent = view.BaseView
        if alive(parent):
            px, py = local_to_page(parent, (view.AnchorPoint.x, view.AnchorPoint.y))
            r = _value(view.Radius) * scale_of(parent)
            dxf.circle(px, py, r, "CENTER")
            from . import drawing_letters

            spot = drawing_letters.spot(view, _label_size())
            dxf.text(spot[0], spot[1], _label_size(), view.Reference, "TEXT", "left")


def section_faces(section):
    """The faces a section cuts, in the section view's own coordinates (unscaled, from
    its centre; the faces lie in a plane square to the view's direction; a cut line with
    bends: those of each of its runs)."""
    import Part

    if section.TypeId == COMPLEX:  # (a cut line with bends had no hatching in the DXF)
        from . import drawing_bent

        return drawing_bent.cut_faces(section)
    # (TechDraw cuts what the parent view shows)
    parent = _get(section, "BaseView", None)
    sources = [s for s in getattr(parent, "Source", []) if alive(s)] if alive(parent) else []
    sources = sources or [s for s in section.Source if alive(s)]
    shapes = [s.Shape for s in sources if not s.Shape.isNull()]
    if not shapes:
        return []
    normal = section.SectionNormal
    origin = section.SectionOrigin
    x, y, d = axes_of(section)
    c = centre_of(section)
    matrix = App.Matrix(x[0], x[1], x[2], 0, y[0], y[1], y[2], 0, d[0], d[1], d[2], 0)
    matrix.move(matrix.multVec(V(-c[0], -c[1], -c[2])))
    faces = []
    # Each body is cut by itself: two parts that touch (a sleeve on a stick) give the same
    # outline twice, and one face made of all the outlines together was "invalid" (an error
    # in the Report view at Export DXF; replay of the book's Drawings chapter).
    for shape in shapes:
        wires = shape.slice(normal, normal.dot(origin))
        if not wires:
            continue
        face = Part.makeFace(wires, "Part::FaceMakerBullseye")
        faces.extend(face.transformed(matrix).Faces)
    return faces


def section_hatch(section, spacing=HATCH_SPACING):
    """The hatch lines of a section's cut faces on the paper, relative to the view's
    position: [((x1, y1), (x2, y2))]. For the DXF (the sheet shows TechDraw's own)."""
    import Part

    s = scale_of(section) or 1.0
    found = []
    for face in section_faces(section):
        box = face.BoundBox
        z = (box.ZMin + box.ZMax) / 2.0
        for a, b in core.hatch_lines((box.XMin, box.YMin, box.XMax, box.YMax), spacing / s, 45.0):
            line = Part.LineSegment(V(a[0], a[1], z), V(b[0], b[1], z)).toShape()
            for edge in face.common(line).Edges:
                p, q = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
                if (q - p).Length > 1e-6:
                    found.append(((s * p.x, s * p.y), (s * q.x, s * q.y)))
    return found


def _cut_ends(section, parent):
    """The ends of a straight cut line as TechDraw draws it (parent view coordinates): the part's
    size along it, about the plane's place, and a little more."""
    pts = section_points(section)
    dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
    n = math.hypot(dx, dy)
    if n < 1e-9:
        return None
    dx, dy = dx / n, dy / n
    s = scale_of(parent) or 1.0
    along = []
    for edge in _visible_edges_local(parent):
        edge = unturned(parent, edge)
        for point in edge.discretize(Number=2 if edge.Length < 1e-3 else 25):
            along.append((point.x * dx + point.y * dy) / s)
    if not along:
        return None
    half = (max(along) - min(along)) / 2.0 + CUT_PAST / s
    u, v = core.to_view(axes_of(parent), centre_of(parent), tuple(section.SectionOrigin))[:2]
    return [(u - dx * half, v - dy * half), (u + dx * half, v + dy * half)]


def _dxf_section_line(dxf, section):
    parent = section.BaseView
    line = section_line_of(section)
    if not alive(parent) or line is None:
        return
    p1, p2, _side = line
    pts = section_points(section) or [p1, p2]
    if len(pts) == 2:
        pts = _cut_ends(section, parent) or pts
    for q1, q2 in zip(pts, pts[1:]):
        qa = local_to_page(parent, q1)
        qb = local_to_page(parent, q2)
        dxf.line(qa[0], qa[1], qb[0], qb[1], "CENTER")
    a = local_to_page(parent, pts[0])
    b = local_to_page(parent, pts[-1])
    info = core.section_line(p1, p2, _side, page_of(section).ProjectionType)
    if info is None:
        return
    # arrows at both ends point the way the section is seen (against `look`)
    lx, ly = -info["look"][0], -info["look"][1]
    high = _label_size()
    for end in (a, b):
        tail = (end[0] - lx * 8.0, end[1] - ly * 8.0)
        dxf.line(tail[0], tail[1], end[0], end[1], "DIMENSIONS")
        _arrow(dxf, end, (lx, ly), "DIMENSIONS")
        dxf.text(
            tail[0] - lx * 6.5,
            tail[1] - ly * 6.5 - high / 2.0,
            high,
            section.SectionSymbol,
            "TEXT",
            "center",
        )


def _arrow(dxf, tip, direction, layer, length=3.0, width=1.0):
    dx, dy = direction
    n = math.hypot(dx, dy) or 1.0
    dx, dy = dx / n, dy / n
    bx, by = tip[0] - dx * length, tip[1] - dy * length
    dxf.solid(
        [(tip[0], tip[1]), (bx - dy * width, by + dx * width), (bx + dy * width, by - dx * width)],
        layer,
    )


# Where TechDraw puts things round a text of height h (its QGIView... classes; measured on the
# sheet, 2026-12-22: the DXF had its dimension lines through the middle of their texts, the text of
# an upright dimension level across the part, balloons two thirds as big, and small captions)
DIM_DROP = 1.02  # x h, from the middle of a dimension's text down to its line
DIM_PAST = 2.8  # mm an extension line goes past the dimension line
CAPTION_DROP = 11.6  # mm from a view's lower edge to the foot of its caption
NOTE_LINE = 2.25  # x h, from one line of a note to the next
NOTE_CHAR = 0.62  # x h, how wide a letter of a note is on the whole
LEVEL_BIT = 3.0  # mm of level line before an ASME radius or diameter
KINK = 5.0  # mm of level line at a balloon
CUT_PAST = 10.0  # mm a cut line goes past the part


def _label_size():
    """How high TechDraw writes captions, section and detail letters (mm; its preference)."""
    group = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Labels")
    return group.GetFloat("LabelSize", 5.0)


_LETTERS = {}  # osifont, read once: {"font": it or None}


def text_width(text, high):
    """How wide a text with capitals `high` mm high is on the sheet (osifont's own letters: a
    note in capitals started 12 mm too far right in the DXF)."""
    if "font" not in _LETTERS:
        try:
            from . import drawing_pdf_export, drawing_pdf_font

            font, why = drawing_pdf_font.load(drawing_pdf_export.font_path())
            _LETTERS["font"] = None if why else font
        except Exception as exc:
            log("letters of the sheet: %s" % exc)
            _LETTERS["font"] = None
    font = _LETTERS["font"]
    if font is None:
        return NOTE_CHAR * high * core.letter_count(text)
    if not core.foreign(text):
        return font.width(text) / 1000.0 * high * core.FONT_SIZE
    # (Chinese, Arabic...: letters osifont lacks are about as wide as letter_count says)
    own = "".join(c for c in text if font.covers(c))
    strange = "".join(c for c in text if not font.covers(c))
    return font.width(own) / 1000.0 * high * core.FONT_SIZE + core.TABLE_CHAR * high * core.letter_count(strange)


def _wrapped(line, high, room):
    """A line of a note cut at its spaces into lines no wider than `room` mm."""
    out = [""]
    if any(core.wide(c) for c in line):
        # (Chinese, Japanese and Korean have a break between any two letters)
        for word in re.findall(r" |[^ \u1100-\uffef]+|.", line):
            if out[-1] and text_width(out[-1] + word, high) > room:
                out.append("" if word == " " else word)
            else:
                out[-1] += word
        return out
    for word in line.split(" "):
        longer = word if not out[-1] else out[-1] + " " + word
        if out[-1] and text_width(longer, high) > room:
            out.append(word)
        else:
            out[-1] = longer
    return out


# A dimension with its two tolerances over one another, measured on the window's PDF (x the
# number's height h): their height, how far behind the number, their feet above the number's middle,
# how much lower the dimension's line runs.
TOLERANCE, TOL_GAP, TOL_OVER, TOL_UNDER, TOL_DROP = 0.65, 0.42, 0.22, -0.83, 0.31


def _stack_of(dxf, dim):
    """{"main", "over", "under"} for a writer that sets tolerances over one another (SheetInk; a
    DXF has them in one line), or None."""
    if not getattr(dxf, "stacks", False):
        return None
    from . import drawing_annot

    texts = drawing_annot.dimension_texts(dim)
    if not texts or not (texts["over"] or texts["under"]):
        return None
    return None if texts["framed"] or len(texts["lines"]) > 1 else texts


def _stacked(dxf, texts, middle, angle, high, layer):
    small = TOLERANCE * high
    first = text_width(texts["main"], high)
    behind = max(text_width(texts[k] or "0", small) for k in ("over", "under"))
    start = -(first + TOL_GAP * high + behind) / 2.0
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))

    def put(along, up, size, text):
        x = middle[0] + along * c - up * s
        y = middle[1] + along * s + up * c
        dxf.text(x, y, size, text, layer, "left", angle)

    put(start, -high / 2.0, high, texts["main"])
    start += first + TOL_GAP * high
    put(start, TOL_OVER * high, small, texts["over"] or "0")
    put(start, TOL_UNDER * high, small, texts["under"] or "0")


def _dxf_centred(dxf, middle, angle, high, text, layer):
    """A text whose middle is at `middle`, written at an angle (degrees)."""
    a = math.radians(angle)
    foot = (middle[0] + math.sin(a) * high / 2.0, middle[1] - math.cos(a) * high / 2.0)
    dxf.text(foot[0], foot[1], high, text, layer, "center", angle)


LEVEL_KINK = 4.0  # mm of level line from an upright ASME dimension to its number beside it


def _level_aside(a, b, middle, along, wide, high):
    """How far beside its line the level number of an upright dimension stands that has no room in
    it (0: it has, or the dimension is no upright one). Measured on the window's sheet."""
    if abs(along[1]) < 0.7:
        return 0.0
    ends = [(p[0] - middle[0]) * along[0] + (p[1] - middle[1]) * along[1] for p in (a, b)]
    low, top = min(ends), max(ends)
    if dims_core.text_fits_line(top - low, (low + top) / 2.0, along, wide, high, 3.0):
        return 0.0
    aside = wide / 2.0 + LEVEL_KINK + 1.0
    off = min(abs((middle[0] - p[0]) * along[1] - (middle[1] - p[1]) * along[0]) for p in (a, b))
    return aside if off > aside else 0.0


def _dxf_line_of(dxf, a, b, way, reach, middle, layer):
    """A dimension's line from a to b, on to a text that stands beside it (`reach` mm past the
    text's middle `middle`; less than 0: up to it), its arrows from outside when they have no
    room between."""
    along = [(p[0] - a[0]) * way[0] + (p[1] - a[1]) * way[1] for p in (a, b, middle)]
    low, top = min(along[:2]), max(along[:2])
    outside = top - low < dims_core.SHORT
    start, end = (low - 7.0, top + 7.0) if outside else (low, top)
    if along[2] > top:
        end = max(end, along[2] + reach)
    elif along[2] < low:
        start = min(start, along[2] - reach)

    def at(t):
        return a[0] + way[0] * t, a[1] + way[1] * t

    dxf.line(*at(start), *at(end), layer)
    sign = -1.0 if outside else 1.0
    _arrow(dxf, at(low), (-way[0] * sign, -way[1] * sign), layer)
    _arrow(dxf, at(top), (way[0] * sign, way[1] * sign), layer)


def _dxf_level(dxf, dim, origin, middle, high, text):
    """A dimension laid out the ASME way (Y14.5): its text level, in a gap of its line, or at the
    level end of a round one's leader. False for an angle (written as ISO's)."""
    layer = "DIMENSIONS"
    wide = high * (NOTE_CHAR * core.letter_count(text) + 0.8)  # (the text and a little air)
    tall = high * 1.8
    lx, ly = middle
    view = dim.References2D[0][0]
    if dim.Type in core.LINEAR_TYPES:
        p, q = dim.getLinearPoints()
        a, b = (origin[0] + p.x, origin[1] - p.y), (origin[0] + q.x, origin[1] - q.y)
        along = {"DistanceX": (1.0, 0.0), "DistanceY": (0.0, 1.0)}.get(dim.Type)
        if along is None:
            n = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
            along = ((b[0] - a[0]) / n, (b[1] - a[1]) / n)
        up = (-along[1], along[0])
        aside = _level_aside(a, b, (lx, ly), along, text_width(text, high), high)
        spots = []
        for end in (a, b):
            off = (lx - end[0]) * up[0] + (ly - end[1]) * up[1]
            off -= math.copysign(aside, off)  # (the line stands nearer to the part than its number)
            if abs(off) > 1e-6:
                past = off + math.copysign(DIM_PAST, off)
                tip = (end[0] + up[0] * past, end[1] + up[1] * past)
                dxf.line(end[0], end[1], tip[0], tip[1], layer)
            spots.append((end[0] - lx) * along[0] + (end[1] - ly) * along[1])
        # half of the gap: where the line leaves the text's box
        half = min(
            wide / 2.0 / abs(along[0]) if abs(along[0]) > 1e-9 else 1e9,
            tall / 2.0 / abs(along[1]) if abs(along[1]) > 1e-9 else 1e9,
        )
        low, top = sorted(spots)
        if aside:
            side = math.copysign(1.0, (lx - a[0]) * up[0] + (ly - a[1]) * up[1])
            on = (lx - up[0] * side * aside, ly - up[1] * side * aside)
            a2, b2 = [(on[0] + along[0] * t, on[1] + along[1] * t) for t in (low, top)]
            _dxf_line_of(dxf, a2, b2, along, 0.0, on, layer)
            near = (on[0] + up[0] * side * LEVEL_KINK, on[1] + up[1] * side * LEVEL_KINK)
            dxf.line(on[0], on[1], near[0], near[1], layer)
            _dxf_centred(dxf, middle, 0.0, high, text, layer)
            return True

        def stroke(s, e):
            if e - s > 1e-6:
                ends = [(lx + along[0] * t, ly + along[1] * t) for t in (s, e)]
                dxf.line(ends[0][0], ends[0][1], ends[1][0], ends[1][1], layer)

        within = low < half and top > -half
        if not within or not dims_core.text_fits_line(
            top - low, (low + top) / 2.0, along, wide, high, 3.0
        ):
            if within:  # (no room in the line: beside it, as on the sheet)
                shift = top + half + 2.0 + (7.0 if top - low < dims_core.SHORT else 0.0)
                middle = (lx + along[0] * shift, ly + along[1] * shift)
            a2, b2 = [(lx + along[0] * t, ly + along[1] * t) for t in (low, top)]
            _dxf_line_of(dxf, a2, b2, along, -half, middle, layer)
        else:
            stroke(low, min(top, -half))
            stroke(max(low, half), top)
            for t, way in ((low, -1.0), (top, 1.0)):
                at = (lx + along[0] * t, ly + along[1] * t)
                _arrow(dxf, at, (along[0] * way, along[1] * way), layer)
    elif dim.Type in ("Radius", "Diameter"):
        name = dim.References2D[0][1]
        info = edge_info(view, name if isinstance(name, str) else name[0])
        if not info or "center" not in info:
            return False
        cx, cy = local_to_page(view, info["center"])
        r = info["radius"] * scale_of(view)
        side = 1.0 if lx >= cx else -1.0
        knee = (lx - side * (wide / 2.0 + LEVEL_BIT), ly)
        n = math.hypot(knee[0] - cx, knee[1] - cy)
        if n < 1e-9:
            return False
        ux, uy = (knee[0] - cx) / n, (knee[1] - cy) / n
        start = (cx - ux * r, cy - uy * r) if dim.Type == "Diameter" else (cx, cy)
        dxf.line(start[0], start[1], knee[0], knee[1], layer)
        dxf.line(knee[0], knee[1], lx - side * wide / 2.0, ly, layer)
        _arrow(dxf, (cx + ux * r, cy + uy * r), (ux, uy), layer)
        if dim.Type == "Diameter":
            _arrow(dxf, start, (-ux, -uy), layer)
    else:
        return False
    _dxf_centred(dxf, middle, 0.0, high, text, layer)
    return True


def _dxf_dimension(dxf, dim):
    if not dim.References2D:
        return
    from . import drawing_settings

    high = drawing_settings.size_of(dim)
    view = dim.References2D[0][0]
    ox, oy = view_position(view)
    text = dimension_text(dim)
    lx, ly = ox + _value(dim.X), oy + _value(dim.Y)
    layer = "DIMENSIONS"
    stack = _stack_of(dxf, dim) if dim.Type in core.LINEAR_TYPES else None
    drop = (DIM_DROP + (TOL_DROP if stack else 0.0)) * high
    if drawing_settings.level(page_of(dim)) and _dxf_level(dxf, dim, (ox, oy), (lx, ly), high, text):
        return
    if dim.Type in core.LINEAR_TYPES:
        p, q = dim.getLinearPoints()  # (y down, from the view's centre)
        a = (ox + p.x, oy - p.y)
        b = (ox + q.x, oy - q.y)
        if dim.Type == "DistanceX":
            angle = 0.0
        elif dim.Type == "DistanceY":
            angle = 90.0  # (read from the right, ISO 129-1)
        else:
            angle = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
            angle = (angle + 90.0) % 180.0 - 90.0
            angle = 90.0 if angle < -90.0 + 1e-6 else angle
        turn = math.radians(angle)
        up = (-math.sin(turn), math.cos(turn))
        on = (lx - up[0] * drop, ly - up[1] * drop)  # (the line runs under its text)
        ends = []
        for end in (a, b):
            off = (on[0] - end[0]) * up[0] + (on[1] - end[1]) * up[1]
            at = (end[0] + up[0] * off, end[1] + up[1] * off)
            ends.append(at)
            if abs(off) > 1e-6:
                past = off + math.copysign(DIM_PAST, off)
                tip = (end[0] + up[0] * past, end[1] + up[1] * past)
                dxf.line(end[0], end[1], tip[0], tip[1], layer)
        a2, b2 = ends
        way = (math.cos(turn), math.sin(turn))
        wide = text_width(text, high)
        _dxf_line_of(dxf, a2, b2, way, wide / 2.0, (lx, ly), layer)
        if stack:
            _stacked(dxf, stack, (lx, ly), angle, high, layer)
        else:
            _dxf_centred(dxf, (lx, ly), angle, high, text, layer)
    elif dim.Type in ("Radius", "Diameter"):
        name = dim.References2D[0][1]
        info = edge_info(view, name if isinstance(name, str) else name[0])
        angle = 0.0
        if info and "center" in info:
            cx, cy = local_to_page(view, info["center"])
            r = info["radius"] * scale_of(view)
            away = math.hypot(lx - cx, ly - cy)
            lean = math.asin(max(-1.0, min(1.0, drop / away))) if away > 1e-9 else 0.0
            # (from the centre, passing under the text)
            way = math.atan2(ly - cy, lx - cx)
            way += lean if lx < cx - 1e-9 else -lean
            ux, uy = math.cos(way), math.sin(way)
            reach = max(r, (lx - cx) * ux + (ly - cy) * uy + 0.3 * high * len(text))
            tip = (cx + ux * r, cy + uy * r)
            start = (cx - ux * r, cy - uy * r) if dim.Type == "Diameter" else (cx, cy)
            dxf.line(start[0], start[1], cx + ux * reach, cy + uy * reach, layer)
            _arrow(dxf, tip, (ux, uy), layer)
            if dim.Type == "Diameter":
                _arrow(dxf, start, (-ux, -uy), layer)
            angle = math.degrees(way) + (180.0 if lx < cx - 1e-9 else 0.0)
            angle = (angle + 180.0) % 360.0 - 180.0
        _dxf_centred(dxf, (lx, ly), angle, high, text, layer)
    elif dim.Type in ("Angle", "Angle3Pt") and _dxf_angle(dxf, dim, (ox, oy), (lx, ly), layer):
        dxf.text(lx, ly + 1.0, high, text, layer, "center")
    else:
        dxf.text(lx, ly, high, text, layer, "center")


def _dxf_angle(dxf, dim, origin, text_at, layer):
    """An angle's arc with its arrows and the lines out to it (the DXF had only its number
    until 2026-12-21). False when TechDraw does not say where the angle is."""
    points = [(origin[0] + p.x, origin[1] - p.y) for p in dim.getAnglePoints()[:3]]
    if len(points) < 3:
        return False
    found = core.angle_drawing(points[2], points[0], points[1], text_at)
    if found is None:
        return False
    (cx, cy), r = points[2], found["radius"]
    dxf.arc(cx, cy, r, found["start"], found["end"], layer)
    for a, b in found["lines"]:
        dxf.line(a[0], a[1], b[0], b[1], layer)
    for tip, direction in found["arrows"]:
        _arrow(dxf, tip, direction, layer)
    return True


def _dxf_balloon(dxf, balloon):
    from . import drawing_settings

    high = drawing_settings.size_of(balloon)
    origin, spot = balloon_page_points(balloon)
    r = high * math.hypot(1.2, 0.5 * len(str(balloon.Text)))  # (as big as TechDraw draws it)
    side = 1.0 if origin[0] >= spot[0] else -1.0
    bend = (spot[0] + side * (r + KINK), spot[1])
    dx, dy = origin[0] - bend[0], origin[1] - bend[1]
    dxf.circle(spot[0], spot[1], r, "DIMENSIONS")
    dxf.line(spot[0] + side * r, spot[1], bend[0], bend[1], "DIMENSIONS")
    dxf.line(bend[0], bend[1], origin[0], origin[1], "DIMENSIONS")
    _arrow(dxf, origin, (dx, dy), "DIMENSIONS")
    dxf.text(spot[0], spot[1] - high / 2.0, high, balloon.Text, "DIMENSIONS", "center")
