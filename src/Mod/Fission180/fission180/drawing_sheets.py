# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several sheets in one drawing (Fusion's Sheet Bar), on TechDraw (no Qt: the sheet bar
is in drawing_sheets_ui.py).

A TechDraw page is one sheet. A Fission 180 drawing is its first page (Fission180Type
"Drawing", listed in the browser) plus the pages added as further sheets (Fission180Type
"DrawingSheet", Fission180DrawingOf = the first page's name, not listed). The first page
keeps the order of all sheets (Fission180Sheets: page names) and every page its sheet
name (Fission180SheetName, "Sheet 1"...). A sheet's number is its place in that order:
the title block shows "2 / 3" and follows when sheets are added, deleted or moved.
Fields typed into a title block are the drawing's (they show on every sheet); the scale
is each sheet's own (its first base view).
"""

import os

import FreeCAD as App

from . import drawing, drawing_settings
from . import log, warn
from .i18n import tr

SHEET_TYPE = "DrawingSheet"


class SheetError(ValueError):
    """A sheet operation that cannot be done, with a sentence that says why."""


def is_sheet_page(obj):
    return drawing.is_page(obj) and drawing.kind(obj) == SHEET_TYPE


def main_page(page):
    """The drawing (first page) a sheet belongs to."""
    if page is None or not is_sheet_page(page):
        return page
    name = drawing._get(page, "Fission180DrawingOf", "")
    main = page.Document.getObject(name) if name else None
    return main if drawing.alive(main) else page


def sheets(page):
    """Every sheet of the drawing `page` belongs to, in the Sheet Bar's order."""
    main = main_page(page)
    if main is None:
        return []
    doc = main.Document
    names = list(drawing._get(main, "Fission180Sheets", []) or [])
    found = []
    for name in names:
        obj = doc.getObject(name)
        if drawing.is_page(obj) and obj not in found:
            found.append(obj)
    if main not in found:
        found.insert(0, main)
    # a sheet made by an older version or brought back by Undo without the list
    for obj in drawing.all_pages(doc):
        if is_sheet_page(obj) and drawing._get(obj, "Fission180DrawingOf", "") == main.Name:
            if obj not in found:
                found.append(obj)
    return found


def sheet_number(page):
    """(number, count) of a sheet in its drawing."""
    found = sheets(page)
    for i, sheet in enumerate(found):
        if drawing.same(sheet, page):
            return i + 1, len(found)
    return 1, max(1, len(found))


def sheet_name(page):
    name = drawing._get(page, "Fission180SheetName", "")
    if name:
        return name
    number, _count = sheet_number(page)
    return "Sheet %d" % number  # no-tr


def _save_order(main, pages):
    drawing._add(main, "App::PropertyStringList", "Fission180Sheets", [p.Name for p in pages])


def page_label(main, name):
    """The tab title of a further sheet: the drawing's name and the sheet's."""
    return "%s: %s" % (main.Label, name)


def relabel(main):
    """Further sheets' labels follow the drawing's name (Rename in the browser)."""
    for page in sheets(main):
        if page is main:
            continue
        want = page_label(main, sheet_name(page))
        if page.Label != want:
            page.Label = want


def _next_name(main):
    taken = {sheet_name(p) for p in sheets(main)}
    n = len(taken) + 1
    while "Sheet %d" % n in taken:  # no-tr
        n += 1
    return "Sheet %d" % n  # no-tr


def add_sheet(page, index=None):
    """A new, empty sheet in the drawing of `page` (Fusion: the Sheet Bar's +, the same
    size and title block as the active sheet), at `index` in the order (the end by
    default). Returns the new page."""
    main = main_page(page)
    doc = main.Document
    order = sheets(main)
    if "Fission180SheetName" not in main.PropertiesList:
        drawing._add(main, "App::PropertyString", "Fission180SheetName", "Sheet 1")
    name = _next_name(main)
    sources = [s for s in (drawing._get(page, "Fission180Sources", []) or []) if drawing.alive(s)]
    if not sources:
        sources = [
            s for s in (drawing._get(main, "Fission180Sources", []) or []) if drawing.alive(s)
        ]
    new = drawing.create_drawing(
        doc,
        sources or drawing.design_bodies(doc),
        standard=drawing.standard_of(page),
        units=drawing.units_of(page),
        sheet=drawing.sheet_of(page),
        title_block=bool(drawing._get(page, "Fission180TitleBlock", True)),
        label=page_label(main, name),
        contents=drawing._get(main, "Fission180Contents", ""),
        layout=drawing.layout_of(page),
        settings=drawing_settings.settings(page),
    )
    drawing._mark(new, SHEET_TYPE)
    drawing._add(new, "App::PropertyString", "Fission180DrawingOf", main.Name)
    drawing._add(new, "App::PropertyString", "Fission180SheetName", name)
    edits = list(drawing._get(main, "Fission180TitleEdits", []) or [])
    typed = {k: v for k, v in drawing.title(main).items() if k in edits}
    if typed:
        drawing.set_title(new, typed, by_hand=True)
    if index is None or index < 0 or index > len(order):
        index = len(order)
    order.insert(index, new)
    _save_order(main, order)
    refresh_titles(main)
    log("sheet %s added to %s (%d sheets)" % (name, main.Label, len(order)))
    return new


def set_sheet_settings(page, standard=None, sheet=None):
    """Another standard (ISO / ASME) or size for one sheet of a drawing (Fusion: a sheet's
    size and standard can be changed after the drawing was made; it was fixed at Create
    Drawing). The sheet is drawn again at its new size with its title block (every field
    kept: what was typed and what follows the design, Size and Standard now the new ones);
    the projection follows the standard (first angle for ISO, third angle for ASME: the
    projected views go to their sides). Without a size, a new standard takes the size that
    stands where the old one did (A3 -> B). Views, tables and notes stay where they are on
    the paper: returns the labels of those that are now (partly) off the sheet."""
    standard = standard or drawing.standard_of(page)
    if standard not in drawing.core.STANDARDS:
        raise SheetError(tr("Choose ASME or ISO."))
    old_standard, old_sheet = drawing.standard_of(page), drawing.sheet_of(page)
    if not sheet:
        sheet = drawing.core.same_size_in(old_standard, old_sheet, standard)
    if sheet not in drawing.core.sheet_names(standard):
        raise SheetError(
            tr("{standard} has no {sheet} sheet: choose one of {sizes}.", standard=standard, sheet=sheet, sizes=", ".join(drawing.core.sheet_names(standard)))
        )
    if (standard, sheet) == (old_standard, old_sheet):
        return []
    old_corner = drawing.core.frame_rect(old_standard, old_sheet)[2:]
    texts = drawing.title(page)
    template = drawing._get(page, "Template", None)
    title_block = bool(drawing._get(page, "Fission180TitleBlock", True))
    if template is not None:
        template.Template = drawing.template_file(
            standard,
            sheet,
            title_block,
            drawing.layout_of(page),
            drawing_settings.projection_for(page, standard),
        )
    page.Fission180Standard = standard
    page.Fission180Sheet = sheet
    set_projection(page, drawing_settings.projection_for(page, standard), False)
    if texts:
        drawing.set_title(page, texts, by_hand=False)
    drawing.refresh_title(page)
    drawing.keep_aligned(page)
    rects, labels = [], []
    for view in drawing.all_views(page):
        try:
            rects.append(drawing.view_rect(view))
            labels.append(view.Label)
        except Exception:
            continue
    _keep_in_corner(page, old_corner, drawing.core.frame_rect(standard, sheet)[2:])
    from . import drawing_tools

    for obj in drawing.annotations(page):
        # (every table: the parts list, a hole table, a revision table, a bend table; they
        # were left out, so a table now beyond the sheet's edge was not said)
        if drawing_tools._is_table(obj):
            try:
                rects.append(drawing_tools.table_rect(obj))
                labels.append(obj.Label)
            except Exception:
                continue
    off = [labels[i] for i in drawing.core.off_sheet(rects, standard, sheet)]
    log(
        "sheet %s: %s %s (was %s %s)%s"
        % (
            page.Label,
            standard,
            sheet,
            old_standard,
            old_sheet,
            (", off it: %s" % off) if off else "",
        )
    )
    return off


def _keep_in_corner(page, old, new):
    """A revision table hanging from the frame's top right corner (where it is made) goes to
    the new frame's corner: it stayed at the old one, in the middle of a bigger sheet or off
    a smaller one."""
    from . import drawing_revisions

    table = drawing_revisions.revision_table_of(page)
    if table is None:
        return
    corner = list(drawing._get(table, "Fission180Corner", []) or [])
    if len(corner) == 2 and abs(corner[0] - old[0]) < 1e-6 and abs(corner[1] - old[1]) < 1e-6:
        drawing_revisions.move_corner(table, new[0] - old[0], new[1] - old[1])


def set_projection(page, projection, template=True):
    """First or third angle for one sheet: its symbol in the title block, and each projected
    view on its side. True when it changed."""
    if page.ProjectionType == projection:
        return False
    page.ProjectionType = projection
    holder = drawing._get(page, "Template", None)
    if template and holder is not None:
        texts = drawing.title(page)
        holder.Template = drawing.template_file(
            drawing.standard_of(page),
            drawing.sheet_of(page),
            bool(drawing._get(page, "Fission180TitleBlock", True)),
            drawing.layout_of(page),
            projection,
        )
        if texts:
            drawing.set_title(page, texts, by_hand=False)
        drawing.refresh_title(page)
    _swap_projected(page)
    return True


def _swap_projected(page):
    """First angle <-> third angle: each projected view goes to the other side of its parent
    (the view from the right stands left of the front view in first angle, right of it in
    third angle)."""
    for view in drawing.all_views(page):
        parent = drawing._get(view, "Fission180Parent", None)
        if not drawing.alive(parent) or not drawing._get(view, "Fission180Kind", ""):
            continue
        px, py = drawing.view_position(parent)
        x, y = drawing.view_position(view)
        drawing.set_place(view, px - (x - px), py - (y - py))
        if "Fission180Offset" in view.PropertiesList:
            view.Fission180Offset = [px - x, py - y]


def rename_sheet(page, name):
    name = (name or "").strip()
    if not name:
        raise SheetError(tr("Give the sheet a name."))
    main = main_page(page)
    for other in sheets(main):
        if not drawing.same(other, page) and sheet_name(other) == name:
            raise SheetError(tr("Another sheet of this drawing is called {name}.", name=name))
    drawing._add(page, "App::PropertyString", "Fission180SheetName", name)
    if page is not main:
        page.Label = page_label(main, name)


def move_sheet(page, index):
    """Move a sheet to place `index` (0 = first) of the Sheet Bar."""
    main = main_page(page)
    order = sheets(main)
    current = [i for i, p in enumerate(order) if drawing.same(p, page)]
    if not current:
        return False
    sheet = order.pop(current[0])
    index = max(0, min(len(order), index))
    order.insert(index, sheet)
    _save_order(main, order)
    refresh_titles(main)
    return current[0] != index


def _promote(new_main, old_main):
    """The first page is being deleted: another sheet becomes the drawing."""
    order = [p for p in sheets(old_main) if not drawing.same(p, old_main)]
    label = old_main.Label
    edits = list(drawing._get(old_main, "Fission180TitleEdits", []) or [])
    contents = drawing._get(old_main, "Fission180Contents", "")
    drawing._mark(new_main, drawing.TYPE)
    drawing._add(new_main, "App::PropertyString", "Fission180DrawingOf", "")
    drawing._add(new_main, "App::PropertyStringList", "Fission180TitleEdits", edits)
    drawing._add(new_main, "App::PropertyString", "Fission180Contents", contents)
    if drawing._get(old_main, drawing_settings.PROP, ""):
        shared = getattr(old_main, drawing_settings.PROP)
        drawing._add(new_main, "App::PropertyString", drawing_settings.PROP, shared)
    for page in order:
        if page is not new_main:
            drawing._add(page, "App::PropertyString", "Fission180DrawingOf", new_main.Name)
    _save_order(new_main, order)
    return label


def delete_sheet(page):
    """Delete one sheet and everything on it (Fusion: right-click > Delete Sheet). The
    last sheet of a drawing cannot go (delete the drawing in the browser instead).
    Returns the sheet to show next."""
    main = main_page(page)
    order = sheets(main)
    if len(order) <= 1:
        raise SheetError(
            tr("A drawing keeps at least one sheet: delete the whole drawing in the browser "
            "(Drawings folder) instead.")
        )
    index = [i for i, p in enumerate(order) if drawing.same(p, page)][0]
    rest = [p for p in order if not drawing.same(p, page)]
    show = rest[min(index, len(rest) - 1)]
    if drawing.same(page, main):
        label = _promote(rest[0], main)
        main = rest[0]
        drawing.delete_drawing(page)
        main.Label = label
        relabel(main)
    else:
        drawing.delete_drawing(page)
        _save_order(main, rest)
    refresh_titles(main)
    return show


def refresh_titles(page):
    """Every sheet's number and count in its title block."""
    changed = False
    for sheet in sheets(page):
        try:
            changed |= drawing.refresh_title(sheet)
        except Exception as exc:
            warn("title block of %s: %s" % (sheet.Label, exc))
    return changed


def set_title_everywhere(page, values):
    """Typed title block fields are the drawing's: every sheet shows them."""
    for sheet in sheets(page):
        drawing.set_title(sheet, values, by_hand=True)


LOGO_PIXELS = 1200  # a bigger picture is made smaller: a logo is a few centimetres wide


def logo_from(path):
    """A picture file as a drawing's logo (drawing_core.logo_of): a PNG or JPEG of a fair size as
    it is, else drawn into a PNG (a TIFF, an SVG, a photo of 6000 pixels). Raises ValueError or
    OSError with what is wrong."""
    with open(path, "rb") as handle:
        raw = handle.read(40_000_000)
    size = drawing.core.picture_size(raw)
    if not size or max(size) > LOGO_PIXELS:
        from PySide import QtCore, QtGui

        reader = QtGui.QImageReader(path)
        reader.setAutoTransform(True)
        full = reader.size()
        if full.isValid() and (max(full.width(), full.height()) > LOGO_PIXELS or not size):
            reader.setScaledSize(full.scaled(LOGO_PIXELS, LOGO_PIXELS, QtCore.Qt.KeepAspectRatio))
        image = reader.read()
        if image.isNull():
            raise ValueError(tr("That file is not a picture that can be read: {reason}", reason=reader.errorString()))
        data = QtCore.QBuffer()
        data.open(QtCore.QIODevice.WriteOnly)
        image.save(data, "PNG")
        raw = bytes(data.data())
    return drawing.core.logo_of(raw)


def set_logo(page, logo):
    """The drawing's logo (drawing_core.logo_of; None: none) in every sheet's title block. A block
    that has no field for one gets it on its left (Title Block Layout moves it)."""
    for sheet in sheets(page):
        if not drawing._get(sheet, "Fission180TitleBlock", True):
            continue
        try:
            layout = drawing.core.with_logo(drawing.layout_of(sheet), logo)
        except ValueError as exc:
            raise SheetError(str(exc))
        plain = layout == drawing.core.clean_layout(drawing.core.default_layout())
        drawing.set_layout(sheet, None if plain else layout)


# ------------------------------------------------------------------ export
def caught_up(pages):
    """Before sheets go to a file or a printer: the dimensions on the edges they measure and their
    texts beside them (with the window that look comes up to 1.5 s after a change)."""
    from . import drawing_late, drawing_track

    drawing_late.must_be_ready(pages)
    for sheet in pages:
        try:
            for obj in drawing.annotations(sheet):
                if obj.TypeId == drawing.DIMENSION and obj.References2D:
                    obj.recompute()
            drawing_track.follow_page(sheet)
        except Exception as exc:
            warn("dimensions of %s: %s" % (sheet.Label, exc))


def export_pdf(page, path, which="all"):
    """Fusion's Export PDF: all sheets in one PDF (which="all") or the given sheet, each
    page its sheet's size, with layers, searchable text, links and metadata
    (drawing_pdf_export.py)."""
    from . import drawing_pdf_export

    pages = sheets(page) if which == "all" else [page]
    caught_up(pages)
    if not App.GuiUp:  # (TechDraw prints from its window only)
        from . import drawing_pdf_plain

        return drawing_pdf_plain.export(pages, path)
    return drawing_pdf_export.export(pages, path)


def dxf_paths(page, path, which="all"):
    """[(sheet, file)] of an Export DXF: one file per sheet, named after the sheet when
    there are several (a DXF holds one sheet)."""
    pages = sheets(page) if which == "all" else [page]
    if len(pages) == 1:
        return [(pages[0], path)]
    stem, ext = os.path.splitext(path)
    out, used = [], set()
    for sheet in pages:
        # (two sheets whose names come to the same file, "A/B" and "a:b", overwrote each other)
        name = first = _safe(sheet_name(sheet))
        number = 2
        while name.lower() in used:
            name = "%s (%d)" % (first, number)
            number += 1
        used.add(name.lower())
        out.append((sheet, "%s - %s%s" % (stem, name, ext or ".dxf")))
    return out


FILE_NAME = 80  # characters of a sheet's name in its file's name (a disk takes 255 in all)


def _safe(name):
    name = "".join(c if c.isalnum() or c in " -_." else "_" for c in name).strip()
    return name[:FILE_NAME].strip(" .") or "Sheet"


def export_dxf(page, path, which="all"):
    written = []
    caught_up(sheets(page) if which == "all" else [page])
    for sheet, target in dxf_paths(page, path, which):
        drawing.export_dxf(sheet, target)
        written.append(target)
    return written


def sheet_title_value(page):
    number, count = sheet_number(page)
    return "%d / %d" % (number, count)
