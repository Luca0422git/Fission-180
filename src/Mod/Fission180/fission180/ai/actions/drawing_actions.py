# SPDX-License-Identifier: LGPL-2.1-or-later
"""AI actions for drawings, with Fission 180's drawing code: the code behind File > New
Drawing and every command of the DRAWING tab (drawing.py on FreeCAD's TechDraw,
drawing_annot.py, drawing_tools.py, drawing_sheets.py, drawing_breakout.py,
drawing_exploded.py, drawing_export.py, flatpattern_drawing.py). A dialog's clicks become
arguments: a view's elements are found the way the commands infer them from clicks (a pick
{kind, near} in the view's own mm), places on the sheet are [x, y] mm, and where the AI
gives no place a free one is worked out (fission180/ai/drawing_core_ai.py). Each changing call
is one undo step; get_drawing reads everything back (and draws the sheet,
fission180/ai/drawing_picture.py).

With the Fission 180 window, TechDraw draws a view's lines in a thread: every call waits
until it is done (_idle), before it reads a view and before it answers, so the next call
finds the view's elements and the answer's numbers are the drawing's."""

import base64
import math
import os
import tempfile
import time

import FreeCAD as App

from ... import log, warn
from .. import bridge_core
from .. import drawing_core_ai as aicore
from ..executor import UserError, json_result
from . import action

KIND_NAMES = {"projected": "ProjectedView", "base": "BaseView"}
SYMBOL_REACH = 12.0  # mm on the sheet from its edge a symbol placed by default stands
IDLE_TIMEOUT_S = 180.0  # TechDraw drawing a big assembly's views


# -- finding things -------------------------------------------------------------------------------
def _pages(doc):
    return [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"]


def _page(ctx, ident=None):
    """The drawing (or sheet) an id names, or that a view / item of it is on; the newest
    drawing by default."""
    from ... import drawing

    doc = ctx.need_doc()
    if ident:
        obj = ctx.resolve(ident, "drawing")
        page = obj if drawing.is_page(obj) else _sheet_of_item(obj)
        if page is None:
            raise UserError("%r is not a drawing or a view of one." % ident)
        return page
    found = drawing.drawings(doc) or _pages(doc)
    if not found:
        raise UserError("The design has no drawing yet: call create_drawing first.")
    return found[-1]


def _sheet_of_item(obj):
    """The sheet a view, dimension, balloon, note, symbol or table stands on, or None (a
    body that a drawing shows is no item of it: drawing.page_of finds the drawing through
    its list of sources)."""
    from ... import drawing

    if drawing.is_page(obj):
        return obj
    page = drawing.page_of(obj)
    if page is None:
        return None
    if drawing.is_view(obj) or obj.Name in [v.Name for v in getattr(page, "Views", [])]:
        return page
    return None


def _view(ctx, ident):
    from ... import drawing

    obj = ctx.resolve(ident, "drawing view")
    if not drawing.is_view(obj):
        raise UserError(
            "%r is not a drawing view (get_drawing lists the views: BaseView, "
            "ProjectedView...)." % ident
        )
    return obj


def _sheet(page):
    from ... import drawing, drawing_core

    try:
        return drawing_core.sheet_size(drawing.standard_of(page), drawing.sheet_of(page))
    except Exception:
        return (420.0, 297.0)


def _area(page):
    from ... import drawing, drawing_core

    return drawing_core.drawing_area(
        drawing.standard_of(page), drawing.sheet_of(page), layout=drawing.layout_of(page)
    )


def _offset(page, kind):
    """Where a projected view goes, from its parent (a fraction of the sheet)."""
    w, h = _sheet(page)
    dx = {"Right": 0.32, "Left": -0.28, "Top": 0.0, "Bottom": 0.0}.get(kind)
    dy = {"Top": 0.32, "Bottom": -0.32, "Right": 0.0, "Left": 0.0}.get(kind)
    if dx is None:  # an isometric corner view
        dx = 0.32 if "Right" in kind else -0.28
        dy = 0.3 if "Top" in kind else -0.3
    if page.ProjectionType == "First angle":  # ISO: the top view goes below the front
        dx, dy = -dx, -dy
    return dx * w, dy * h


def _scale_text(scale):
    return aicore.scale_text(scale)


# -- TechDraw drawing in its thread (the window) ---------------------------------------------------
def _hlr_busy():
    try:
        from PySide import QtCore

        return QtCore.QThreadPool.globalInstance().activeThreadCount() > 0
    except Exception:
        return False


def _idle(doc=None, timeout=IDLE_TIMEOUT_S):
    """With the window, wait until TechDraw has drawn every view (its lines are worked out
    in Qt's thread pool and handed over through the event loop): a view read before is
    empty, and one recomputed meanwhile keeps its old lines. Without the window TechDraw
    draws at once: nothing to wait for."""
    if not App.GuiUp:
        return True
    from ... import drawing_late

    if doc is not None:
        drawing_late.ready(doc)  # (sheets behind the design are not drawn at each of its changes)
    try:
        from PySide import QtCore, QtWidgets
    except Exception:
        return True
    start = time.time()
    quiet = 0
    while time.time() - start < timeout:
        busy = _hlr_busy() or (doc is not None and getattr(doc, "Recomputing", False))
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 20)
        quiet = 0 if busy else quiet + 1
        if quiet >= 2:  # (the thread's result reaches its view through one more event)
            return True
        time.sleep(0.005)
    warn("AI drawing: TechDraw was still drawing after %d s" % timeout)
    return False


def _settle(doc):
    """Inside a change: TechDraw draws the views, then what follows the views (the title
    block's scale, parts lists, centre marks, annotations on their edges) is brought up to
    date as the dialogs' OK does (drawing_ui.refresh_drawings), and projected views stay on
    their parents' lines."""
    from ... import drawing, drawing_late

    with drawing_late.awake(doc):
        waiting = drawing.waiting_views(doc)
        doc.recompute()
        _idle(doc)
        drawing.just_drawn(waiting)
        for page in drawing.all_pages(doc):
            try:
                drawing.refresh(page)
                drawing.keep_aligned(page)
            except Exception as exc:
                warn("AI drawing refresh %s: %s" % (page.Label, exc))
        doc.recompute()
        _idle(doc)


def _fresh(doc):
    """Before a drawing is read or exported: it shows the design as it is now. With the window
    drawing_ui looks after every change of the design, but a moment later; without one nothing
    did (an exported DXF had the deleted part in its parts list, and a hole's old centre mark)."""
    from ... import drawing

    _idle(doc)
    try:
        if App.GuiUp and drawing.all_pages(doc):
            from ... import drawing_track

            for page in drawing.all_pages(doc):
                drawing_track.follow_page(page)
        _settle(doc)
    except Exception as exc:
        warn("AI drawing: %s" % exc)


def _looks(doc):
    """With the window: what a view's style means for its look (drawing_ui.apply_view_looks)."""
    if not App.GuiUp:
        return
    try:
        from ... import drawing, drawing_ui

        for page in drawing.all_pages(doc):
            drawing_ui.apply_view_looks(page)
    except Exception as exc:
        log("AI drawing looks: %s" % exc)


def _change(ctx, fn, doc=None):
    """fn() as one undo step (ctx.change), TechDraw idle before and after, everything that
    follows the views refreshed inside the step. DrawingError -> a plain refusal."""
    from ... import drawing, drawing_late, drawing_sheets

    doc = doc or ctx.need_doc()
    _idle(doc)

    def work():
        try:
            value = fn()
        except (drawing.DrawingError, drawing_sheets.SheetError) as exc:
            raise UserError(str(exc))
        _settle(doc)
        return value

    with drawing_late.awake(doc):
        value = ctx.change(work)
        _idle(doc)
    _looks(doc)
    return value


def _recompute(page):
    try:
        page.Document.recompute()
    except Exception:
        pass


def _view_info(view):
    """A view as the answers and get_drawing describe it."""
    from ... import drawing

    x, y = drawing.view_position(view)
    hw, hh = drawing.view_extent(view)
    return "%s %r (id %r) at [%g, %g], %g x %g mm on the sheet, scale %s" % (
        (drawing.kind(view) or view.TypeId.split("::")[-1]),
        view.Label,
        view.Name,
        aicore.r(x, 2),
        aicore.r(y, 2),
        aicore.r(2 * hw, 1),
        aicore.r(2 * hh, 1),
        _scale_text(drawing.scale_of(view)),
    )


def _blocked(page, skip=()):
    """Rectangles on the sheet something already covers (views, tables, the title block)."""
    from ... import drawing_tools

    return drawing_tools.taken(page, skip)


def _place_free(view, page, prefer=None):
    """A view placed by the AI without a place goes where it covers nothing and lies within
    the frame (Fusion's person drops it on empty paper)."""
    from ... import drawing, drawing_core

    rect = drawing.view_rect(view)
    blocked = _blocked(page, skip=(view.Name,))
    area = drawing_core.frame_rect(drawing.standard_of(page), drawing.sheet_of(page))
    inside = all(rect[i] >= area[i] and rect[i + 2] <= area[i + 2] for i in (0, 1))
    if inside and not any(aicore.overlaps(rect, b, 2.0) for b in blocked):
        return False
    w, h = rect[2] - rect[0], rect[3] - rect[1]
    spot = aicore.free_spot(_area(page), blocked, (w, h), prefer)
    if spot is None:
        return False
    _set_place(view, *spot)
    return True


def _overlap_note(view, how=True):
    """What a view lies on (other views, tables, the title block) or reaches past (the
    sheet's frame), said so the AI moves it: a person sees it."""
    from ... import drawing

    page = drawing.page_of(view)
    if page is None or not getattr(view, "Visibility", True):
        return ""
    rect = drawing.view_rect(view)
    hits = []
    for other in drawing.all_views(page):
        if drawing.same(other, view) or not getattr(other, "Visibility", True):
            continue
        if drawing.same(drawing._get(view, "Fission180BrokenOf", None), other):
            continue
        if aicore.overlaps(rect, drawing.view_rect(other)):
            hits.append("%s (%s)" % (other.Name, other.Label))
    notes = []
    if hits:
        notes.append("it overlaps %s" % ", ".join(hits))
    w, h = _sheet(page)
    if rect[0] < 0 or rect[1] < 0 or rect[2] > w or rect[3] > h:
        notes.append("it reaches off the sheet")
    if not notes:
        return ""
    if not how:
        return "; ".join(notes)
    return (
        " Note: %s: move it (modify_drawing kind move), give it a smaller scale "
        "(edit_drawing_view) or a bigger sheet." % "; ".join(notes)
    )


def _only_view(page, kind):
    """The view a table or centre marks are for when the call names none: the sheet's only
    one, for bends the only one of a flat pattern."""
    from ... import drawing, flatpattern_drawing

    views = [v for v in drawing.all_views(page) if getattr(v, "Visibility", True)]
    if kind in ("bend_table", "bend_note"):
        views = [v for v in views if flatpattern_drawing.flat_of(v) is not None]
    if len(views) == 1:
        return views[0]
    raise UserError(
        "%s needs view: %s has %s."
        % (kind, page.Label, ", ".join("%s (%s)" % (v.Name, v.Label) for v in views) or "none")
    )


def _sheet_note(page, objects=None, how=True):
    """What a machine shop would send the sheet back for (drawing_check.py): with `objects`
    only what they have a part in. "" when nothing is wrong."""
    from ... import drawing_check

    try:
        if objects is None:
            found = drawing_check.problems(page)
        else:
            found = drawing_check.about(page, [o for o in objects if o is not None])
    except Exception as exc:
        warn("AI drawing check: %s" % exc)
        return ""
    if not found:
        return ""
    fix = ": move it (modify_drawing kind move), or use a smaller scale or a bigger sheet"
    return " Look at the sheet: %s%s." % (drawing_check.words(found), fix if how else "")


def _settle_place(page, obj, spots, put):
    """A new thing placed without `at`: to the first spot where it covers nothing."""
    from ... import drawing_check

    try:
        page.Document.recompute()
        _idle(page.Document)
        drawing_check.clear(page, obj, spots, put)
    except Exception as exc:
        warn("AI drawing place of %s: %s" % (obj.Label, exc))


def _material_note(bodies):
    """Said when a drawing or a parts list names a material nobody chose."""
    from ... import material

    names = []
    for body in bodies:
        try:
            said = material.effective(body)[0]
        except Exception:
            continue
        if said.endswith("(default)"):
            names.append((body.Label, said.replace(" (default)", "")))
    if not names:
        return ""
    return (
        " %s is only the default material, nobody chose it for %s (physical_material): the title "
        "block's MATERIAL stays empty."
        % (
            names[0][1],
            ", ".join(n for n, _m in names[:5]) + (" and others" if len(names) > 5 else ""),
        )
    )


def _table_corner(page, layout, side, full=()):
    """The top left corner of a table placed without `at`: on empty paper, near the top left
    or right; the notes and dimensions count as covered too. No empty place: that corner of the
    sheet all the same, or `full` when that is None."""
    from ... import drawing_check

    tw, th = layout["width"], layout["height"]
    x0, _y0, x1, y1 = _area(page)
    blocked = _blocked(page) + drawing_check.note_rects(page)
    prefer = (x1 - tw / 2.0, y1 - th / 2.0) if side == "right" else None
    for margin in (aicore.FREE_MARGIN, 3.0):
        spot = aicore.free_spot(_area(page), blocked, (tw, th), prefer, margin=margin)
        if spot:
            return (spot[0] - tw / 2.0, spot[1] + th / 2.0)
    # (left of the title block too: a narrow strip of an A4 is free there only)
    whole = drawing_core_frame(page)
    inner = (whole[0] + 3.0, whole[1] + 3.0, whole[2] - 3.0, whole[3] - 3.0)
    spot = aicore.free_spot(inner, blocked, (tw, th), prefer, margin=3.0)
    if spot:
        return (spot[0] - tw / 2.0, spot[1] + th / 2.0)
    if full is None:
        return None
    return (max(x0, x1 - tw), y1) if side == "right" else (x0, y1)


def _place_annotation(page, view, obj, anchor, first):
    """A symbol, leader or note placed without `at` (first: where it stands, page mm)."""
    from ... import drawing_annot

    now = [first]

    def put(spot):
        _move_symbol(obj, spot[0] - now[0][0], spot[1] - now[0][1])
        now[0] = spot

    start = drawing_annot.page_point(view, anchor)
    if start is not None:
        _settle_place(page, obj, aicore.symbol_spots(start, first), put)


def _arrow_to(view, info, obj, first):
    """The arrow of a leader or note that got a free spot, on its text's side of the hole."""
    from ... import drawing_annot

    data = drawing_annot.annotation_data(obj)
    anchor = _anchor_of(view, info, _stands(obj, view, first))
    if anchor != data.get("anchor"):
        drawing_annot.update_annotation(obj, dict(data, anchor=anchor))


def _stands(obj, view, first):
    """Where an annotation stands now (page mm)."""
    from ... import drawing, drawing_annot

    off = drawing_annot.annotation_data(obj).get("off")
    if not off or view is None:
        return first
    x, y = drawing.view_position(view)
    return x + off[0], y + off[1]


def _bodies(ctx, idents):
    return [ctx.body_of(i) for i in idents]


def _flat_pattern(ctx, ident):
    """A flat pattern from its id or a sheet metal body's (its flat pattern)."""
    from ... import bodies, drawing, flatpattern

    obj = ctx.resolve(ident, "flat pattern or sheet metal body")
    if flatpattern.is_flat_pattern(obj):
        return obj
    body = obj if bodies.is_body(obj) else bodies.body_of(obj)
    for fp in flatpattern.all_of(obj.Document):
        if body is not None and drawing.same(fp.Body, body):
            if fp.Shape.Solids:
                return fp
    raise UserError(
        "%r has no flat pattern: make one first (flat_pattern, SHEET METAL > CREATE > Create "
        "Flat Pattern)." % ident
    )


def _page_sources(page):
    from ... import drawing

    found = [s for s in (getattr(page, "Fission180Sources", []) or []) if drawing.alive(s)]
    return found or drawing.design_bodies(page.Document, visible_only=True)


# -- CREATE: the drawing --------------------------------------------------------------------------
@action("create_drawing")
def create_drawing(ctx, args):
    from ... import design_units, drawing, drawing_core, drawing_exploded

    doc = ctx.need_doc()
    contents = ""
    if args.get("flat_pattern"):
        sources = [_flat_pattern(ctx, args["flat_pattern"])]
    elif args.get("bodies"):
        sources = _bodies(ctx, args["bodies"])
    elif args.get("contents") == "full_assembly":
        contents = "Full Assembly"
        try:
            sources = drawing.sources_for(doc, contents)
        except drawing.DrawingError as exc:
            raise UserError(str(exc))
    else:
        sources = drawing.design_bodies(doc, visible_only=True) or drawing.design_bodies(doc)
        if args.get("contents") == "visible_only":
            contents = "Visible Only"
    board = args.get("storyboard")
    if board:
        why = drawing_exploded.why_none(doc)
        if why:
            raise UserError(why)
        if board not in drawing_exploded.storyboards(doc):
            raise UserError(
                "The design has no storyboard %r: it has %s (anim_storyboards lists them)."
                % (board, ", ".join(drawing_exploded.storyboards(doc)))
            )

    chosen = None
    if args.get("configuration"):
        if board:
            raise UserError("Give storyboard or configuration, not both.")
        from .configuration_actions import _row

        chosen = _row(doc, args["configuration"])
        if not sources:  # (what the design shows now is a lattice: the solid it is made of)
            from ... import bodies

            sources = [b for b in bodies.list_bodies(doc) if bodies.has_solid(b)]

    # as the Create Drawing dialog: an inch design is drawn in inches, to ASME (an AI's drawing
    # of one came out in millimetres on an ISO sheet, 2026-12-22)
    units = args.get("units") or ("in" if design_units.design_is_inch(doc) else "mm")
    standard = args.get("standard")
    if standard is None:
        sheet = str(args.get("sheet") or "").upper()
        of_sheet = [s for s in ("ISO", "ASME") if sheet in drawing_core.sheet_names(s)]
        standard = of_sheet[0] if of_sheet else drawing_core.default_standard(units)

    def work():
        page = drawing.create_drawing(
            doc,
            sources,
            standard=standard,
            units=units,
            sheet=args.get("sheet"),
            title_block=args.get("title_block", True),
            label=args.get("label"),
            contents=contents,
        )
        if board:  # (From Animation: every view of the drawing shows the storyboard's end)
            drawing._add(page, "App::PropertyString", "Fission180Storyboard", board)
        if chosen:
            drawing._add(page, "App::PropertyString", "Fission180Configuration", chosen)
        if args.get("automatic"):
            views = drawing.add_automatic_views(page, sources, board, chosen)
            for view in views:
                _first_look(view, args)
            return page, views
        area = _area(page)
        x, y = args.get("at", ((area[0] + area[2]) / 2.0, (area[1] + area[3]) / 2.0))
        base = drawing.add_base_view(
            page,
            sources,
            x,
            y,
            args.get("base_view", "Front"),
            args.get("style"),
            args.get("scale"),
        )
        if board or chosen:
            if board:
                drawing_exploded.add_exploded(base, board)
            else:
                from ... import drawing_configuration

                drawing_configuration.set_configuration(base, chosen)
            if "scale" not in args:
                drawing.set_scale(
                    base,
                    drawing.automatic_scale(page, drawing.drawing_light.real(base.Source), drawing.orientation_of(base)),
                )
        doc.recompute()
        _idle(doc)
        views = [base]
        for kind in args.get("projected") or []:
            views.append(drawing.add_projected(base, kind, x, y))  # (laid out below)
            if "style" not in args:
                drawing.plain_isometric(views[-1])
        for view in views:
            _first_look(view, args)
        # (laid out by the parts' own sizes before TechDraw draws anything: it draws each
        # view once, at its scale and place)
        fits = _lay_out(page, base, views[1:], "scale" not in args, args.get("at"), _size_model)
        drawing._add(page, "App::PropertyBool", "Fission180AutoFits", bool(fits))
        return page, views

    def whole():
        page, views = work()
        room = None
        fits = drawing._get(page, "Fission180AutoFits", True)
        if (args.get("parts_list") or not fits) and not args.get("dimensions"):
            # (before TechDraw draws anything: a gearbox's views take 40 s, once is enough)
            room = _make_room(page, views, args, drawn=False)
        _settle(doc)
        return page, views, _finish_sheet(ctx, page, views, args, room)

    page, views, note = _change(ctx, whole, doc)
    return bridge_core.result(
        "Done: drawing %r (id %r) on a %s %s sheet, scale %s; views %s.%s"
        % (
            page.Label,
            page.Name,
            drawing.standard_of(page),
            drawing.sheet_of(page),
            _scale_text(drawing.scale_of(views[0])),
            ", ".join("%s (%s)" % (v.Name, v.Label) for v in views),
            note + _material_note(sources) + _kept_note(ctx, doc),
        )
    )


def _kept_note(ctx, doc, changed=True):
    """Where a drawing is kept: asked by a reader who looked for its file."""
    from .document_actions import is_modified

    return " The drawing is saved with the design, which has %s." % (
        "unsaved changes (save)" if changed or is_modified(ctx, doc) else "no unsaved changes"
    )


def _general_note(page):
    """Asked for once, with a workshop drawing: a shop wants to know both."""
    from ... import drawing_general, drawing_sheets

    now = drawing_general.read(drawing_sheets.main_page(page))
    missing = [k for k in drawing_general.KEYS if not now[k]]
    if not missing:
        return ""
    return (
        " The sheet gives no %s: ask the person, then edit_title_block %s."
        % (
            " and no ".join(k.replace("_", " ") for k in missing),
            ", ".join(
                '%s "%s"' % (k, {"general_tolerance": "ISO 2768-mK"}.get(k, "Ra 3.2"))
                for k in missing
            ),
        )
    )


def _finish_sheet(ctx, page, views, args, room=None):
    """What goes on a sheet once its views are drawn (inside the call's undo step): places,
    `dimensions`, `parts_list`. The sentences for the answer."""
    from ... import drawing

    if args.get("dimensions"):  # (how many there are is known once the views are drawn)
        room = _make_room(page, views, args)
    room = room or {}
    laid = _layout_notes(page, views)
    notes = [room.get("note")] + list(laid)
    if args.get("dimensions"):
        notes.append(_dimension_views(ctx, page, views, _inside))
    if args.get("parts_list"):
        try:
            text = _parts_list(ctx, page, views[0], {}, _inside, room.get("table"))
            notes.append(text[0].upper() + text[1:])
        except UserError as exc:  # (the drawing is made; the list needs a decision)
            notes.append("No parts list: %s" % exc)
    text = "".join(" " + n for n in notes if n)
    # (what is wrong with the views is said above when they do not fit)
    text += _sheet_note(page, drawing.annotations(page) if laid else None)
    return text + (_general_note(page) if args.get("dimensions") else "")


def _paper(page):
    """(the paper inside the frame, the title block's rectangle or None) for drawing_pack."""
    from ... import drawing, drawing_core

    x0, y0, x1, y1 = drawing_core_frame(page)
    title = None
    if drawing._get(page, "Fission180TitleBlock", False):
        title = drawing_core.title_block_rect(
            drawing.standard_of(page), drawing.sheet_of(page), drawing.layout_of(page)
        )
    return (x0 + 5.0, y0 + 5.0, x1 - 5.0, y1 - 5.0), title


def _list_size(page, view):
    """((w, h) of the view's parts list on the sheet, how many rows)."""
    from ... import drawing, drawing_core, drawing_settings

    rows = drawing.parts_rows_for(view)
    layout = drawing_core.table_layout(rows, text=drawing_settings.table_text(page))
    return (layout["width"], layout["height"]), len(rows)


def _balloons_index(views):
    """Which of the views gets the balloons: the isometric one shows most parts."""
    from ... import drawing

    return next((i for i, v in enumerate(views) if drawing.is_isometric(v)), 0)


def _make_room(page, views, args, drawn=True):
    """Lay the views out again so that the dimension lines of the first view, the balloons and the
    parts list have paper of their own: another arrangement first, then a smaller scale. {"table":
    the parts list's corner or None, "note": what the answer says of the scale}."""
    from ... import drawing, drawing_core, drawing_pack

    said = {"table": None, "note": ""}
    if args.get("at"):
        return said  # (the caller's own place stays)
    base, before = views[0], drawing.scale_of(views[0])
    kinds = [""] + [drawing._get(v, "Fission180Kind", "") or "Right" for v in views[1:]]
    sizes = [_size_model(v) for v in views]
    margins = {}
    if args.get("dimensions"):
        margins = _dimension_margins(views)
    every = [a / float(b) for a, b in drawing_core.SCALES]
    smaller = [s for s in every if s <= before + 1e-9] or [before]
    whole, title = _paper(page)

    def pack(scales, **more):
        return drawing_pack.pack(sizes, kinds, scales, page.ProjectionType, whole, title, **more)

    table = balloons = plan = None
    if args.get("parts_list"):
        table, count = _list_size(page, base)
        balloons = (_balloons_index(views), count)
    if args.get("scale"):
        plan = (
            pack([before], table=table, margins=margins, balloons=balloons)
            or pack([before], margins=margins)
            or pack([before])
        )
        if plan is None:
            plan = pack(smaller, table=table, margins=margins, balloons=balloons)
            if plan is not None:
                said["note"] = "%s is too big for these views on this %s sheet: drawn at %s." % (
                    _scale_text(before),
                    drawing.sheet_of(page),
                    _scale_text(plan["scale"]),
                )
    elif table:
        scales = smaller if margins else every
        plan = pack(scales, table=table, margins=margins, balloons=balloons)
    else:
        plan = pack(smaller, margins=margins)
    if plan is None:
        return said
    changed = abs(plan["scale"] - before) > 1e-12
    if changed:
        drawing.set_scale(base, plan["scale"])
    drawing.set_place(base, *plan["places"][0])
    for view, (cx, cy) in zip(views[1:], plan["places"][1:]):
        _set_place(view, cx, cy)
    drawing._add(page, "App::PropertyBool", "Fission180AutoFits", True)
    if changed and drawn:
        _settle(page.Document)
    said["table"] = plan.get("table")
    return said


def _dimension_margins(views):
    """{index: (left, bottom, right, top)} mm of paper the automatic dimensions of each view take
    (the rows of the top view ran off the sheet: only the base view's were counted)."""
    from .. import drawing_auto

    index, out = {v.Name: i for i, v in enumerate(views)}, {}
    for view, planned, (up, right) in _dimension_plans(views, holes=False)[0]:
        rows = [sum(1 for d in planned if d["type"] == t) for t in ("DistanceX", "DistanceY")]
        high, wide = (drawing_auto.room(n) for n in rows)
        out[index[view.Name]] = (
            wide if right < 0 else 0.0,
            high if up < 0 else 0.0,
            wide if right > 0 else 0.0,
            high if up > 0 else 0.0,
        )
    return out


def _first_look(view, args):
    """A view an AI makes without saying how: no lines where a round only runs into a flat
    (drawn in full they read as edges, a rounded corner as a shaft), and an isometric one
    without hidden edges."""
    from ... import drawing

    if "tangent_edges" not in args and drawing.tangent_of(view) != "Off":
        if not drawing.is_isometric(view):
            drawing._style(view, drawing.style_of(view), "Off")
    if "style" not in args:
        drawing.plain_isometric(view)


def _only_component(sources):
    """The one component all the bodies are in, or None."""
    from ... import components

    homes = {components.component_of(b) for b in sources}
    return homes.pop() if len(homes) == 1 else None


def _part_note(page, sources):
    """The name, material and number of the part a sheet is for, written at its top left: the
    title block is the whole drawing's."""
    from ... import drawing

    shown = drawing.components_of(sources)
    if not shown:
        return
    counts = {}
    for comp in drawing.components_of(drawing.design_bodies(page.Document, visible_only=True)):
        counts[comp["name"]] = counts.get(comp["name"], 0) + 1
    lines = [
        ", ".join(
            [c["name"]]
            + [c[k] for k in ("description", "material") if c.get(k)]
            + ["Qty %d" % counts.get(c["name"], 1)]
        )
        for c in shown
    ]
    x0, _y0, _x1, y1 = _area(page)
    drawing.add_text(page, lines, (x0 + 5.0 + 1.1 * max(len(t) for t in lines), y1 - 5.0), 5.0)


def _layout_notes(page, views):
    """What a new drawing's views lie on or reach past, as they stand on the sheet (it said "too
    big even at 1:200" of a base view placed by hand whose isometric view left the sheet)."""
    from ... import drawing

    if getattr(page, "Fission180AutoFits", True) is not False:
        return []
    notes = []
    for view in views:
        if _overlap_note(view) and drawing.is_isometric(view):
            _place_free(view, page)  # (it stands anywhere; the others stay on their line)
        said = _overlap_note(view, how=False)
        if said:
            notes.append("%s (%s): %s." % (view.Name, view.Label, said))
    if notes:
        notes.append(_where_it_fits(page, views))
    return notes


def _where_it_fits(page, views):
    """Where the base view has to stand, or how small it has to be drawn, for all of the views
    to fit the sheet."""
    from ... import drawing, drawing_core

    base, children = views[0], views[1:]
    kids = [(drawing._get(v, "Fission180Kind", "") or "Right", _size_model(v)) for v in children]
    now = drawing.scale_of(base)
    scales = [a / float(b) for a, b in drawing_core.SCALES if a / float(b) < now - 1e-9]
    plan = aicore.layout_views(
        _size_model(base), kids, page.ProjectionType, _area(page), [now] + scales
    )
    if not plan["fits"]:
        return "They do not fit this sheet at any scale: take a bigger one."
    if plan["scale"] >= now - 1e-9:
        return "All of them fit at %s with at [%g, %g], or without at." % (
            _scale_text(now),
            aicore.r(plan["base"][0], 1),
            aicore.r(plan["base"][1], 1),
        )
    return "All of them fit this sheet at scale %s (without at), or on a bigger sheet." % (
        _scale_text(plan["scale"])
    )


# -- the sizes a workshop needs, in one call -------------------------------------------------------
def _shown_elements(view):
    """The view's visible lines, circles and arcs (an arc with its two ends) for
    drawing_auto.plan."""
    from ... import drawing

    found = []
    for info in view_elements(view):
        if info.get("hidden"):
            continue
        if info["kind"] == "arc":
            ends = [v.Point for v in drawing.view_edge(view, info["name"]).Vertexes]
            if len(ends) > 1:
                info["p1"], info["p2"] = (ends[0].x, ends[0].y), (ends[-1].x, ends[-1].y)
        elif info["kind"] == "curve":  # (a round seen from the side: a straight spline)
            edge = drawing.view_edge(view, info["name"])
            ends = [v.Point for v in edge.Vertexes]
            if len(ends) == 2 and edge.Length - (ends[1] - ends[0]).Length < 1e-6:
                info["kind"] = "line"
                info["p1"], info["p2"] = (ends[0].x, ends[0].y), (ends[1].x, ends[1].y)
        found.append(info)
    return found


def _with_holes(view, elements):
    """The circles of `elements` with how deep their holes go (drawing_dim_holes)."""
    from ... import drawing_dim_holes

    known = {}
    for info in elements:
        if info["kind"] == "circle":
            try:
                info["says"] = drawing_dim_holes.says(
                    view, info["center"], info["radius"], known
                )
            except Exception as exc:
                warn("AI drawing: hole at %s: %s" % (info["center"], exc))
    return elements


def _auto_plan(view, placed=((), ()), rounds=((), ()), kind="", holes=True):
    from ... import drawing
    from .. import drawing_auto

    page = drawing.page_of(view)
    first = page.ProjectionType == "First angle"
    # the sides no projected view stands on (ISO puts the top view below, the right one left); a
    # projected view's own are away from the base view
    up, right = (1, 1) if first else (-1, -1)
    if kind in ("Top", "Bottom"):
        up = 1 if (kind == "Top") != first else -1
    elif kind in ("Right", "Left"):
        right = 1 if (kind == "Right") != first else -1
    found = drawing_auto.plan(
        _with_holes(view, _shown_elements(view)) if holes else _shown_elements(view),
        drawing._all_vertexes(view),
        drawing.scale_of(view),
        (up, right),
        rounds=rounds,
        placed=placed,
    )
    found["sides"] = (up, right)
    return found


def _make_planned(view, planned):
    from ... import drawing, drawing_annot, drawing_dim_holes

    made = []
    for one in planned:
        if "vertexes" in one:
            refs = ["Vertex%d" % i for i in one["vertexes"]]
        else:
            refs = [one["element"]]
        if _same_dimension(view, refs, one["type"]) is not None:
            continue
        dim = drawing.add_dimension(
            view, refs, one["type"], drawing.local_to_page(view, one["at"])
        )
        if one.get("count", 1) > 1:
            data = drawing_annot.dimension_settings(dim)
            data["prefix"] = "%dx " % one["count"]
            drawing_annot.set_dimension_settings(dim, data)
        if one.get("says"):
            drawing_dim_holes.put(dim)
        made.append(dim)
    return made


def _place_rounds(page, view, dims, sides):
    """The holes' and rounds' sizes of an automatic drawing on free paper: "2x \u23008" stood
    across the outline of the view."""
    from ... import drawing, drawing_check, drawing_settings
    from .. import drawing_auto

    if not dims:
        return
    rounds = [d for d in dims if d.Type in ("Diameter", "Radius")]
    _settle(page.Document)  # (their texts, and the other dimensions' lines, are known then)
    for dim in dims:
        _beside_short(page, dim)
    rect, high = drawing.view_rect(view), drawing_settings.text_height(page)
    for dim in rounds:
        info = drawing.edge_info(view, _first_name(dim))
        if info is None or "center" not in info:
            continue
        x, y = drawing.view_position(view)
        first = (x + drawing._value(dim.X), y + drawing._value(dim.Y))
        start = drawing.local_to_page(view, info["center"])
        wide = drawing_check.CHAR * high * max(4, len(drawing.dimension_text(dim)))
        outside = drawing_auto.spots_outside(rect, start, (wide, high), sides)
        outside = _uncrossed(page, dim, start, outside)
        near = [
            drawing.local_to_page(view, spot)
            for spot in aicore.dimension_spots(
                dim.Type,
                [info],
                _local_extent(view),
                drawing.scale_of(view),
                drawing.page_to_local(view, first),
            )
        ]
        if dim.Type == "Diameter" and outside:
            spots = outside + near
            drawing.place_dimension(dim, spots[0])
        else:  # (a round corner's radius keeps its place at the corner when that is free)
            spots = [first] + near + outside
        _settle_place(page, dim, spots, lambda at, d=dim: drawing.place_dimension(d, at))


def _beside_short(page, dim):
    """The number of a dimension too short for it, beside it where it covers least."""
    from ... import drawing, drawing_dim_place

    spots = drawing_dim_place.beside(dim)
    if spots:
        drawing.place_dimension(dim, spots[0])
        _settle_place(page, dim, spots, lambda at: drawing.place_dimension(dim, at))


def _uncrossed(page, dim, start, spots):
    """`spots` for a round's text, those first whose leader from `start` crosses the fewest of
    the sheet's other dimensions."""
    from ... import drawing_check

    lines = []
    for one in drawing_check.things(page):
        if one["kind"] == "note" and one["name"] != dim.Name:
            lines += one["ink"].lines
            for _text, box in one["ink"].texts:
                lines += list(zip(box, box[1:] + box[:1]))

    def crossed(spot):
        return sum(1 for p, q in lines if aicore.segments_cross(start, spot, p, q))

    return sorted(spots, key=crossed)  # (sorted keeps the shortest first among equals)


def _first_name(dim):
    subs = dim.References2D[0][1]
    return subs if isinstance(subs, str) else list(subs)[0]


def _inside(ctx, fn, doc):
    """_change for work that is part of a call's one undo step already."""
    value = fn()
    _settle(doc)
    return value


def _dimension_plans(views, holes=True):
    """([(view, planned dimensions, the sides they stand on)], [what is left out]) of an automatic
    drawing, no size twice. holes: with how deep each goes (slow on a part full of them)."""
    from ... import drawing, drawing_core
    from .. import drawing_auto

    located = {"width": [], "height": [], "depth": []}  # (places in the design, along each)
    base_axes = drawing.axes_of(views[0])
    lines = dict(zip(("width", "height", "depth"), base_axes))

    def in_design(view, way, axis):
        """(where the view's middle lies along the design's direction, which way its axis runs)"""
        axes, middle = drawing.axes_of(view), drawing.centre_of(view)
        run, line = axes[axis], lines[way]
        sign = 1.0 if drawing_core.v_dot(run, line) > 0 else -1.0
        return drawing_core.v_dot(middle, line), sign

    # what a view's x and y are, seen from the base view
    ways = {
        "": ("width", "height"),
        "Top": ("width", "depth"),
        "Bottom": ("width", "depth"),
        "Right": ("depth", "height"),
        "Left": ("depth", "height"),
    }
    rounds, plans, left = set(), [], []
    sides = {"width": [], "height": [], "depth": []}
    for view in views:
        kind = drawing._get(view, "Fission180Kind", "")
        if drawing.is_isometric(view) or drawing_core.is_iso_kind(kind) or kind not in ways:
            continue
        across, up = ways[kind]
        lined = (tuple(sides[across]), tuple(sides[up]))
        frame = [in_design(view, way, i) for i, way in enumerate((across, up))]
        placed = [
            [(place - middle) * sign for place in located[way]]
            for way, (middle, sign) in zip((across, up), frame)
        ]
        found = _auto_plan(view, placed, lined, kind, holes)
        shown = _shown_elements(view)  # (seen from the side in the views after it)
        for way, axis in ((across, 0), (up, 1)):
            for value in drawing_auto.round_sides(shown, axis):
                sides[way] += [value, -value] if way == "depth" else [value]
        planned = []
        for one in found["dimensions"]:
            if one["type"] in ("Diameter", "Radius"):
                key = (one["type"], round(one["value"], 3), one.get("says", ""))
                if key in rounds:
                    continue
                rounds.add(key)
            planned.append(one)
        points = drawing._all_vertexes(view)
        for one in planned:
            if one["type"] in ("DistanceX", "DistanceY"):
                axis = 0 if one["type"] == "DistanceX" else 1
                middle, sign = frame[axis]
                located[(across, up)[axis]] += [
                    middle + sign * points[i][axis] for i in one["vertexes"]
                ]
        for axis, values in enumerate(found["covered"]):  # (a row of fins: every one of them)
            middle, sign = frame[axis]
            located[(across, up)[axis]] += [middle + sign * v for v in values]
        plans.append((view, planned, found["sides"]))
        left += ["%s: %s" % (view.Name, text) for text in found["left"]]
    return plans, left


def _dimension_views(ctx, page, views, change=_change):
    """Dimension type auto on each view that takes dimensions, no size twice: the sentence
    for the answer. (The first view gives width and height; the others what it cannot show.)"""
    from ... import drawing

    doc = page.Document
    _idle(doc)
    plans, left = _dimension_plans(views)

    def work():
        made = [(view, _make_planned(view, planned)) for view, planned, _sides in plans]
        for (view, dims), (_view1, _planned, side) in zip(made, plans):
            _place_rounds(page, view, dims, side)
        return made

    made = change(ctx, work, doc)
    said = [
        "%s: %s" % (view.Name, ", ".join(drawing.dimension_text(d) for d in dims))
        for view, dims in made
        if dims
    ]
    text = "Dimensions: %s." % ("; ".join(said) if said else "none needed")
    if left:
        text += " Not dimensioned: %s." % "; ".join(left)
    return text


def _no_place(page, view, size):
    """Why the parts list is not made: it lay on the view, its balloons on it and off the sheet.
    With the scale at which there is room, when there is one."""
    from ... import drawing, drawing_core

    ring = drawing_core.BALLOON_GAP + drawing_core.BALLOON_SIZE / 2.0
    x0, y0, x1, y1 = _area(page)
    w, h = _size1(view)
    now = drawing.scale_of(view)
    scale = place = None
    if len(drawing.all_views(page)) == 1:
        for a, b in drawing_core.SCALES:
            s = a / float(b)
            wide, high = w * s + 2 * ring, h * s + 2 * ring
            beside = wide + size[0] + 8.0 <= x1 - x0 and max(high, size[1]) <= y1 - y0
            under = high + size[1] + 8.0 <= y1 - y0 and max(wide, size[0]) <= x1 - x0
            if s < now + 1e-9 and (beside or under):  # (the list at the right, or on top)
                scale = _scale_text(s)
                place = (x0 + wide / 2.0, y1 - high / 2.0 if beside else y0 + high / 2.0)
                break
    ways = ["a bigger sheet (drawing_sheet)", "a sheet of its own for the list"]
    moves = _moves_for_list(page, size)
    if moves:
        ways.insert(0, moves)
    elif scale:
        ways.insert(
            0,
            "%s at scale %s (edit_drawing_view) and moved to [%g, %g] (modify_drawing kind move)"
            % (view.Label, scale, aicore.r(place[0], 1), aicore.r(place[1], 1)),
        )
    return (
        "There is no free place for the parts list (%g x %g mm) and its balloons on this %s sheet. "
        "What helps: %s. Or give at, its top left corner, to put it there all the same."
        % (aicore.r(size[0], 1), aicore.r(size[1], 1), drawing.sheet_of(page), "; or ".join(ways))
    )


def _balloon_view(page, view, rows):
    """(the view the balloons go on, [(row, anchor)]): the isometric one, or the one that shows
    more of the parts; `view` when no other view shows the same parts."""
    from ... import drawing

    shown = sorted(b.Name for b in drawing._view_sources(view))
    others = [
        v
        for v in drawing.all_views(page)
        if drawing.is_isometric(v)
        and getattr(v, "Visibility", True)
        and not drawing.same(v, view)
        and sorted(b.Name for b in drawing._view_sources(v)) == shown
    ]
    best = None
    for one in others[:1] + [view]:
        found = drawing.balloon_anchors(one, rows)
        if best is None or len(found) > len(best[1]):
            best = (one, found)
        if len(found) == len(rows):
            break  # (measuring every part of another view takes long on a big assembly)
    return best


def _move_that_helps(page, parent, view):
    """A new view that found no free place on its line: the move of its base view, with
    everything in line with it, that makes one; "" when there is none."""
    from ... import drawing, drawing_check, drawing_pack, drawing_tools

    base = parent
    while drawing.alive(drawing._get(base, "Fission180Parent", None)):
        base = base.Fission180Parent
    family, more = [base], True
    while more:  # (what follows the base view: keep_aligned)
        names = {v.Name for v in family}
        more = [
            v
            for v in drawing.all_views(page)
            if v.Name not in names
            and v.TypeId != drawing.DETAIL
            and any(
                getattr(drawing._get(v, prop, None), "Name", None) in names
                for prop in ("Fission180Parent", "BaseView")
            )
        ]
        family += more
    whole, _title = _paper(page)
    found = None
    # (first right beside its parent, where it stands once there is room)
    dx, dy = _beside_parent(parent, view)
    boxes = []
    for one in family:
        rect, round_it = drawing_check.paper_of(page, one)
        boxes += [] if one.Name == view.Name else [rect] + round_it
    rect = drawing_check.paper_of(page, view)[0]
    x, y = drawing.view_position(view)
    px, py = drawing.view_position(parent)
    for spot in ((px + dx, py + dy), (x, y)):
        mine = [rect[i] + (spot[i % 2] - (x, y)[i % 2]) for i in range(4)]
        if any(aicore.overlaps(mine, b, -0.5) for b in boxes):
            continue
        fixed = drawing_tools.taken(page, skip=[v.Name for v in family])
        found = drawing_pack.shift(boxes + [tuple(mine)], fixed, whole)
        if found:
            break
    if not found:
        return " No move of the views makes room for it: a smaller scale or a bigger sheet does."
    moves = ["%s by [%g, %g]" % ((base.Name,) + found)] if any(found) else []
    if math.hypot(spot[0] - x, spot[1] - y) > 1.0:
        to = (aicore.r(spot[0] + found[0], 1), aicore.r(spot[1] + found[1], 1))
        moves.append("%s to [%g, %g]" % ((view.Name,) + to))
    return " It has room after modify_drawing kind move: %s." % ", then ".join(moves)


def _beside_parent(parent, view):
    """(dx, dy) from a view to one on its line, right beside it on the side where it stands."""
    from ... import drawing

    (px, py), (x, y) = drawing.view_position(parent), drawing.view_position(view)
    far = math.hypot(x - px, y - py) or 1.0
    ux, uy = (x - px) / far, (y - py) / far
    pw, ph = drawing.view_extent(parent)
    w, h = drawing.view_extent(view)
    reach = min(
        (pw + w + aicore.VIEW_GAP) / abs(ux) if abs(ux) > 1e-6 else 1e9,
        (ph + h + aicore.VIEW_GAP) / abs(uy) if abs(uy) > 1e-6 else 1e9,
    )
    return ux * reach, uy * reach


def _moves_for_list(page, size):
    """The moves (and the scale) that make room for a parts list of `size` on a sheet with a base
    view and the views projected from it, in words; "" when there are none."""
    from ... import drawing, drawing_core, drawing_pack

    bases = drawing.base_views(page)
    views = [v for v in drawing.all_views(page) if getattr(v, "Visibility", True)]
    kids = [v for v in views if drawing.same(drawing._get(v, "Fission180Parent", None), bases[0])]
    if len(bases) != 1 or len(kids) + 1 != len(views) or not kids:
        return ""
    views = bases + kids
    now = drawing.scale_of(views[0])
    if any(abs(drawing.scale_of(v) - now) > 1e-9 for v in views):
        return ""
    margins = {}
    for i, view in enumerate(views):
        rect, box = drawing.view_rect(view), drawing.balloon_box(view)
        margins[i] = (rect[0] - box[0], rect[1] - box[1], box[2] - rect[2], box[3] - rect[3])
    whole, title = _paper(page)
    plan = drawing_pack.pack(
        [_size1(v) for v in views],
        [""] + [drawing._get(v, "Fission180Kind", "") or "Right" for v in kids],
        [now] + [a / float(b) for a, b in drawing_core.SCALES if a / float(b) < now - 1e-9],
        page.ProjectionType,
        whole,
        title,
        table=size,
        margins=margins,
        balloons=(_balloons_index(views), len(drawing.parts_rows_for(views[0]))),
    )
    if plan is None:
        return ""
    text = ""
    if plan["scale"] < now - 1e-9:
        text = "%s at scale %s (edit_drawing_view), then " % (
            views[0].Name,
            _scale_text(plan["scale"]),
        )
    return "%smove %s (modify_drawing kind move, to, in this order), the list at [%g, %g]" % (
        text,
        ", ".join(
            "%s to [%g, %g]" % (v.Name, aicore.r(x, 1), aicore.r(y, 1))
            for v, (x, y) in zip(views, plan["places"])
        ),
        aicore.r(plan["table"][0], 1),
        aicore.r(plan["table"][1], 1),
    )


def _parts_list(ctx, page, view, args, change=_change, place=None):
    """The parts list of a view (add_drawing_annotation parts_list, create_drawing parts_list):
    where nothing stands yet unless a place was given; the sentence for the answer."""
    from ... import drawing, drawing_core, drawing_settings, drawing_tools

    if drawing.parts_list_of(page) is not None:
        raise UserError(
            "%s already has a parts list (id %r): modify_drawing moves or deletes it."
            % (page.Label, drawing.parts_list_of(page).Name)
        )
    rows = drawing.parts_rows_for(view)
    layout = drawing_core.table_layout(rows, text=drawing_settings.table_text(page))
    size = (layout["width"], layout["height"])
    free = place or _table_corner(page, layout, "right", None)
    if free is None and "at" not in args:
        raise UserError(_no_place(page, view, size))
    at = args.get("at") or free
    want = args.get("balloons", True)

    def work():
        on = found = None
        if want:
            on, found = (view, None) if args.get("view") else _balloon_view(page, view, rows)
        made = drawing.add_parts_list(page, view, tuple(at), want, on, found)
        over = drawing_tools.table_rect(made[0])[2] - (drawing_core_frame(page)[2] - 4.0)
        if "at" not in args and over > 0:  # (a wide table ran through an A3's frame)
            drawing_tools.move_to(page.Document, drawing_tools.places_of([made[0]]), -over, 0.0)
        return made

    table, balloons = change(ctx, work, page.Document)
    rows = drawing.table_rows(table)
    rect = drawing_tools.table_rect(table)
    at = (rect[0], rect[3])
    text = "parts list %r with %d rows (%s) and %d balloons on %s, at [%g, %g], %g x %g mm." % (
        table.Name,
        len(rows),
        ", ".join("%s %s x%s" % (r.get("Item"), r.get("PartNumber"), r.get("Qty")) for r in rows),
        len(balloons),
        (balloons[0].SourceView if balloons else view).Label,
        aicore.r(at[0], 1),
        aicore.r(at[1], 1),
        aicore.r(size[0], 1),
        aicore.r(size[1], 1),
    )
    missing = len(rows) - len(balloons) if want else 0
    if missing > 0:
        text += " %d rows' parts are hidden in this view: no balloon." % missing
    hits = [
        "%s (%s)" % (v.Name, v.Label)
        for v in drawing.all_views(page)
        if getattr(v, "Visibility", True) and aicore.overlaps(rect, drawing.view_rect(v))
    ]
    w, h = _sheet(page)
    if rect[0] < 0 or rect[1] < 0 or rect[2] > w or rect[3] > h:
        hits.append("the sheet's edge")
    if hits:
        text += " It covers %s: %s." % (
            ", ".join(hits),
            (
                "there is no free place for it on this sheet: a bigger sheet, or a sheet of its own"
                if free is None
                else "its free place is [%g, %g] (modify_drawing kind move, or leave at out)"
                % (aicore.r(free[0], 1), aicore.r(free[1], 1))
            ),
        )
    return text


def _size1(view):
    """(w, h) of what a view draws, at 1:1 (mm)."""
    from ... import drawing

    s = drawing.scale_of(view) or 1.0
    hw, hh = drawing.view_extent(view)
    return 2.0 * hw / s, 2.0 * hh / s


def _size_model(view):
    """(w, h) a view will draw at 1:1, from its parts' box seen its way (before TechDraw
    has drawn it: drawing.model_extent)."""
    from ... import drawing

    sources = [s for s in getattr(view, "Source", []) or [] if drawing.alive(s)]
    w, h, _d = drawing.model_extent(sources, drawing.axes_of(view))
    return w, h


def _set_place(view, x, y):
    """A view's place (without TechDraw drawing it again: drawing.set_place); a projected
    view also keeps it as its offset from its parent (so drawing.keep_aligned does not put
    it back)."""
    from ... import drawing

    drawing.set_place(view, x, y)
    parent = drawing.parent_of(view)
    if parent is not None and "Fission180Offset" in view.PropertiesList:  # (and sections)
        px, py = drawing.view_position(parent)
        view.Fission180Offset = [x - px, y - py]


def _lay_out(page, base, children, rescale, at=None, size_of=None):
    """A base view and the views projected from it side by side by their real sizes, the
    block centred on the sheet's free area (or the base view kept at `at`), at the largest
    standard scale up to the base view's own at which it fits (rescale), as a person lays
    them out. True when it fits."""
    from ... import drawing, drawing_core

    if not children and at is not None:
        return True
    size_of = size_of or _size1
    s = drawing.scale_of(base) or 1.0
    kids = [(drawing._get(v, "Fission180Kind", "") or "Right", size_of(v)) for v in children]
    scales = [s]
    if rescale:
        scales = [a / float(b) for a, b in drawing_core.SCALES if a / float(b) <= s + 1e-9] or [s]
    plan = aicore.layout_views(size_of(base), kids, page.ProjectionType, _area(page), scales, at=at)
    if abs(plan["scale"] - s) > 1e-12:
        drawing.set_scale(base, plan["scale"])
    drawing.set_place(base, *plan["base"])
    for view, (cx, cy) in zip(children, plan["children"]):
        _set_place(view, cx, cy)
    return plan["fits"]


def _beside(parent, view, kind):
    """A projected view placed beside its parent by both views' sizes."""
    from ... import drawing

    page = drawing.page_of(parent)
    dx, dy = aicore.projected_offset(
        _size1(parent), _size1(view), kind, page.ProjectionType, drawing.scale_of(parent) or 1.0
    )
    px, py = drawing.view_position(parent)
    if not _slide_free(view, (px, py), (dx, dy)) and drawing.is_isometric(view):
        # (an isometric view is bound to no line of its parent: in a first angle drawing the
        # one of a base view on the left went off the sheet, though the sheet was half empty)
        _place_free(view, page)


def _slide_free(view, origin, offset, step=5.0, tries=60):
    """Put a view at origin + offset, or further out along the offset's direction when
    something already covers that place (a person keeps a projected or section view on its
    line and moves it past the views in the way); the first place when there is no free one
    on the sheet."""
    from ... import drawing

    spot = _free_along(
        drawing.page_of(view), (view.Name,), drawing.view_extent(view), origin, offset, step, tries
    )
    if spot is not None:
        _set_place(view, *spot)
        return True
    _set_place(view, origin[0] + offset[0], origin[1] + offset[1])
    return False


def _free_along(page, skip, half, origin, offset, step=5.0, tries=60):
    """The first place origin + offset (+ more along it) where a view of half size `half`
    covers nothing and stays on the sheet's free area, or None."""
    blocked = _blocked(page, skip=skip)
    area = _area(page)
    hw, hh = half
    length = math.hypot(*offset) or 1.0
    ux, uy = offset[0] / length, offset[1] / length
    for i in range(tries):
        x = origin[0] + offset[0] + ux * step * i
        y = origin[1] + offset[1] + uy * step * i
        rect = (x - hw, y - hh, x + hw, y + hh)
        inside = rect[0] >= area[0] - 1e-6 and rect[2] <= area[2] + 1e-6
        inside = inside and rect[1] >= area[1] - 1e-6 and rect[3] <= area[3] + 1e-6
        if not inside:
            return None
        if not any(aicore.overlaps(rect, b, 2.0) for b in blocked):
            return x, y
    return None


def _roomy_side(parent, args):
    """Which side of its cut line a section goes (+1: left of the line's direction) when
    the AI did not say: the first one with room for it on the sheet, from the size its
    parts will have seen its way (worked out before TechDraw draws anything: a section of
    a big assembly takes long, once is enough). Fusion: where the section is placed decides
    which way it looks."""
    from ... import drawing
    from ... import drawing_core as core

    page = drawing.page_of(parent)
    line = [tuple(p) for p in args["line"]]
    scale = args.get("scale") or drawing.scale_of(parent) or 1.0
    sources = [s for s in getattr(parent, "Source", []) or [] if drawing.alive(s)]
    phw, phh = drawing.view_extent(parent)
    origin = drawing.view_position(parent)
    for sign in (1.0, -1.0):
        nx, ny = _cut_normal(line, sign)
        (x1, y1), (x2, y2) = line[0], line[1]
        mid = ((x1 + x2) / 2.0, (y1 + y2) / 2.0)
        info = core.section_line(
            line[0], line[1], (mid[0] + nx * 10.0, mid[1] + ny * 10.0), page.ProjectionType
        )
        if info is None:
            return 1.0
        direction, xdir, _normal = core.section_axes(drawing.axes_of(parent), info)
        w, h, _d = drawing.model_extent(sources, core.view_axes(direction, xdir))
        shw, shh = w * scale / 2.0, h * scale / 2.0
        reach = abs(nx) * (phw + shw) + abs(ny) * (phh + shh) + aicore.VIEW_GAP
        if _free_along(page, (), (shw, shh), origin, (nx * reach, ny * reach)) is not None:
            return sign
    return 1.0


def _cut_normal(line, side_sign):
    (x1, y1), (x2, y2) = line[0], line[1]
    length = math.hypot(x2 - x1, y2 - y1) or 1.0
    return -(y2 - y1) / length * side_sign, (x2 - x1) / length * side_sign


def _along_cut(parent, section, normal):
    """A section view placed beside its parent along its cut line's normal (where it
    slides: drawing.keep_aligned), by both views' sizes."""
    from ... import drawing

    phw, phh = drawing.view_extent(parent)
    shw, shh = drawing.view_extent(section)
    nx, ny = normal
    reach = abs(nx) * (phw + shw) + abs(ny) * (phh + shh) + aicore.VIEW_GAP
    return _slide_free(section, drawing.view_position(parent), (nx * reach, ny * reach))


def _clear_of_parent(parent, view):
    """An auxiliary view slid along its axis (drawing.keep_aligned) to stand clear of its
    parent by both views' sizes, lined up with it. True when it moved."""
    from ... import drawing

    axis = drawing._axis_of(view)
    if axis is None:
        return False
    phw, phh = drawing.view_extent(parent)
    vhw, vhh = drawing.view_extent(view)
    ax, ay = axis
    reach = abs(ax) * (phw + vhw) + abs(ay) * (phh + vhh) + aicore.VIEW_GAP
    px, py = drawing.view_position(parent)
    cx, cy = drawing.view_position(view)
    if (cx - px) * ax + (cy - py) * ay < 0:
        reach = -reach
    shift = drawing._axis_shift(view)
    offset = [shift[0] + ax * reach, shift[1] + ay * reach]
    drawing.set_place(view, px + offset[0], py + offset[1])
    view.Fission180Offset = offset
    return True


def _make_section(parent, args, sign):
    """A section view of `parent` along args' line, placed on the side `sign` of it (+1:
    left of the line's direction) unless args give its place. Returns (view, normal)."""
    from ... import drawing

    px, py = drawing.view_position(parent)
    line = [tuple(p) for p in args["line"]]
    normal = _cut_normal(line, sign)
    hw, hh = drawing.view_extent(parent)
    reach = 2.0 * (abs(normal[0]) * hw + abs(normal[1]) * hh) + aicore.VIEW_GAP
    pos = args.get("at", (px + normal[0] * reach, py + normal[1] * reach))
    side = _section_side(args, line, drawing.page_to_local(parent, pos))
    depth = None
    if args.get("depth_mode", "Full") != "Full":
        depth = (args["depth_mode"], float(args.get("depth", 0.0)))
    view = drawing.add_section(
        parent,
        line[0],
        line[1],
        side,
        pos,
        args.get("label"),
        args.get("scale"),
        points=line if len(line) > 2 else None,
        depth=depth,
    )
    return view, normal


# -- CREATE: views --------------------------------------------------------------------------------
def _section_side(args, line, side):
    if "side" not in args:
        return side
    (x1, y1), (x2, y2) = line[0], line[1]
    mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    length = math.hypot(x2 - x1, y2 - y1) or 1.0
    nx, ny = -(y2 - y1) / length, (x2 - x1) / length
    s = 1.0 if int(args["side"]) >= 0 else -1.0
    return (mx + s * nx * 10.0, my + s * ny * 10.0)


@action("add_drawing_view")
def add_drawing_view(ctx, args):
    from ... import drawing, drawing_breakout, drawing_exploded

    # (the parent is a view: "There is no drawing called ..." named the wrong thing)
    parent = _view(ctx, args["parent"]) if args.get("parent") else None
    if args.get("drawing") or parent is None:
        page = _page(ctx, args.get("drawing"))
    else:
        page = _sheet_of_item(parent) or _page(ctx)
    kind = args["kind"]
    w, h = _sheet(page)
    doc = page.Document
    if kind == "exploded":
        why = drawing_exploded.why_none(doc)
        if why:
            raise UserError(why)
        board = args.get("storyboard") or drawing_exploded.front_storyboard(doc)
        if board not in drawing_exploded.storyboards(doc):
            raise UserError(
                "The design has no storyboard %r: it has %s."
                % (board, ", ".join(drawing_exploded.storyboards(doc)))
            )
    if kind in ("base", "exploded"):
        if args.get("flat_pattern"):
            sources = [_flat_pattern(ctx, args["flat_pattern"])]
        elif args.get("bodies"):
            sources = _bodies(ctx, args["bodies"])
        else:
            sources = _page_sources(page)
        if not sources:
            raise UserError("The design has no solid bodies to draw.")
    placed = "at" in args

    def work():
        if kind in ("base", "exploded"):
            area = _area(page)  # (the middle of the free paper; moved off what it covers)
            x, y = args.get("at", ((area[0] + area[2]) / 2.0, (area[1] + area[3]) / 2.0))
            view = drawing.add_base_view(
                page,
                sources,
                x,
                y,
                args.get("orientation", "Front"),
                args.get("style"),
                args.get("scale"),
            )
            _first_look(view, args)
            if kind == "exploded":
                drawing_exploded.add_exploded(view, board)
                if "scale" not in args:
                    drawing.set_scale(
                        view,
                        drawing.automatic_scale(
                            page, drawing.drawing_light.real(view.Source), drawing.orientation_of(view)
                        ),
                    )
        elif kind == "projected":
            px, py = drawing.view_position(parent)
            dx, dy = _offset(page, args["direction"])
            x, y = args.get("at", (px + dx, py + dy))
            view = drawing.add_projected(parent, args["direction"], x, y)
            if "style" not in args:
                drawing.plain_isometric(view)
        elif kind == "auxiliary":
            line = [tuple(p) for p in args["line"]]
            if len(line) != 2:
                raise UserError(
                    "An auxiliary view looks square to one straight edge: line "
                    "[[x1, y1], [x2, y2]]."
                )
            if "side" in args:
                sign = 1.0 if int(args["side"]) >= 0 else -1.0
            else:
                # (away from the view's middle: the side a slanted face of the outline faces;
                # the view shows the part as seen from where it stands)
                nx, ny = _cut_normal(line, 1.0)
                mid = ((line[0][0] + line[1][0]) / 2.0, (line[0][1] + line[1][1]) / 2.0)
                sign = 1.0 if mid[0] * nx + mid[1] * ny >= 0 else -1.0
            nx, ny = _cut_normal(line, sign)
            px, py = drawing.view_position(parent)
            hw, hh = drawing.view_extent(parent)
            reach = 2.0 * (abs(nx) * hw + abs(ny) * hh) + aicore.VIEW_GAP
            view = drawing.add_auxiliary(
                parent, line[0], line[1], args.get("at", (px + nx * reach, py + ny * reach))
            )
        elif kind == "section":
            if "side" in args or "at" in args:
                sign = 1.0 if int(args.get("side", 1)) >= 0 else -1.0
            else:
                sign = _roomy_side(parent, args)
            view, normal = _make_section(parent, args, sign)
        elif kind == "detail":
            px, py = drawing.view_position(parent)
            pos = args.get("at", (px + 0.3 * w, py - 0.3 * h))
            view = drawing.add_detail(
                parent,
                tuple(args["center"]),
                args["radius"],
                pos,
                args.get("label"),
                args.get("scale"),
            )
        elif kind == "break":
            if parent.TypeId in (drawing.DETAIL, drawing.BROKEN):
                raise UserError("Break a base, projected or section view (not %s)." % parent.Label)
            view = drawing.add_break(
                parent, tuple(args["start"]), tuple(args["end"]), args.get("gap", 10.0)
            )
        else:  # breakout
            depth = None
            if not args.get("through_all"):
                depth = args.get("depth") or drawing_breakout.default_depth(parent)
            drawing_breakout.add_breakout(parent, [tuple(p) for p in args["boundary"]], depth)
            view = parent
        if args.get("style") and kind not in ("base", "exploded"):
            drawing.set_view_style(view, args["style"])
        doc.recompute()
        _idle(doc)
        if not placed:
            moved = False
            if kind == "projected":
                _beside(parent, view, args["direction"])
                moved = True
            elif kind == "section":
                moved = True
                _along_cut(parent, view, normal)  # (by its real size now)
            elif kind == "auxiliary":
                moved = _clear_of_parent(parent, view)
            if kind in ("base", "exploded", "detail"):
                moved = _place_free(view, page)
            if moved:
                doc.recompute()
                _idle(doc)
        return view

    view = _change(ctx, work, doc)
    wrong = _sheet_note(page, [view]) or _overlap_note(view)
    if wrong and kind in ("projected", "section", "auxiliary") and not placed:
        wrong += _move_that_helps(page, parent, view)
    extra = ""
    if kind == "breakout":
        data = drawing_breakout.breakout_of(view) or {}
        depth = data.get("depth")
        extra = " Breakout %s." % ("through all" if depth is None else "%g mm deep" % depth)
    elif kind == "break":
        extra = " It stands in for %s (hidden); deleting it brings that back." % parent.Label
    elif kind == "exploded":
        extra = " It shows storyboard %r at its end." % drawing_exploded.storyboard_of(view)
    return bridge_core.result(
        "Done: %s view: %s on %s.%s%s"
        % (
            kind,
            _view_info(view),
            page.Label,
            extra,
            wrong,
        )
    )


# -- MODIFY > Edit View ----------------------------------------------------------------------------
@action("edit_drawing_view")
def edit_drawing_view(ctx, args):
    from ... import drawing, drawing_breakout, drawing_cut, drawing_exploded

    view = _view(ctx, args["view"])
    doc = view.Document
    if "orientation" in args and drawing.kind(view) != "BaseView":
        raise UserError(
            "Only a base view takes an orientation (its projected views turn with it): "
            "%s is a %s." % (view.Label, drawing.kind(view) or "view")
        )
    if "storyboard" in args and drawing.kind(view) != "BaseView":
        raise UserError("Only a base view shows a storyboard (its projected views follow it).")
    if "configuration" in args and drawing.kind(view) != "BaseView":
        raise UserError("Only a base view shows a configuration (its projected views follow it).")
    if "gap" in args and view.TypeId != drawing.BROKEN:
        raise UserError("%s is not a broken view (gap is a break's)." % view.Label)
    if ("depth_mode" in args or "hatch" in args) and not drawing.is_section(view):
        raise UserError("%s is not a section view." % view.Label)
    breakout_change = bool(args.get("remove_breakout")) or (
        not drawing.is_section(view) and ("depth" in args or "through_all" in args)
    )
    if breakout_change and not drawing_breakout.has_breakout(view):
        raise UserError("%s has no breakout (add_drawing_view kind breakout)." % view.Label)

    def work():
        if "storyboard" in args:
            name = args["storyboard"]
            if name != drawing_exploded.MODEL and name not in drawing_exploded.storyboards(doc):
                raise UserError(
                    "The design has no storyboard %r (Model: the design as it is)." % name
                )
            drawing_exploded.set_representation(view, name)
        if "configuration" in args:
            from ... import drawing_configuration
            from .configuration_actions import _row

            row_id = _row(doc, args["configuration"]) if args["configuration"] else ""
            try:
                drawing_configuration.set_configuration(view, row_id)
            except drawing.DrawingError as exc:
                raise UserError(str(exc))
        if "orientation" in args:
            drawing.set_base_orientation(view, args["orientation"])
        if "thread_edges" in args:
            from ... import drawing_threads

            drawing_threads.set_shown(view, bool(args["thread_edges"]))
        if "style" in args or "tangent_edges" in args:
            drawing.set_view_style(
                view, args.get("style", drawing.style_of(view)), args.get("tangent_edges")
            )
        if "scale" in args:
            drawing.set_scale(view, float(args["scale"]))
        if "label" in args or "show_label" in args:
            drawing.set_view_label(view, text=args.get("label"), shown=args.get("show_label"))
        if "center_marks" in args:
            settings = dict(drawing.auto_mark_settings(view))
            settings.update({k: bool(v) for k, v in args["center_marks"].items()})
            drawing.set_auto_marks(view, settings)
        if "depth_mode" in args:
            drawing.set_section_depth(view, args["depth_mode"], float(args.get("depth", 0.0)))
        elif "depth" in args and drawing.is_section(view):
            drawing.set_section_depth(view, "Distance", float(args["depth"]))
        if "hatch" in args:
            drawing_cut.set_hatched(view, bool(args["hatch"]))
        if "uncut" in args:
            if not drawing.is_section(view):
                raise UserError("uncut is for section views.")
            names = []
            for ident in args["uncut"]:
                rows = [
                    r
                    for r in drawing_cut.parts_of(view)
                    if ident == r["label"] or ident in [b.Name for b in r["bodies"]]
                ]
                if not rows:
                    raise UserError(
                        "The section shows no part %r: %s."
                        % (ident, ", ".join(r["label"] for r in drawing_cut.parts_of(view)))
                    )
                names += [b.Name for b in rows[0]["bodies"]]
            drawing_cut.set_uncut(view, names)
        if "gap" in args:
            view.Gap = float(args["gap"])
        if args.get("remove_breakout"):
            drawing_breakout.remove_breakout(view)
        elif breakout_change:
            drawing_breakout.set_depth(view, None if args.get("through_all") else args["depth"])
        return view

    before = {v.Name: _look_of(v) for v in drawing.all_views(drawing.page_of(view))}
    _change(ctx, work, doc)
    marks = _marks_note(view) if "center_marks" in args else ""
    return bridge_core.result("Done: %s.%s%s" % (_view_info(view), marks, _followers(view, before)))


def _marks_note(view):
    """What the automatic centre marks of a view are now."""
    from ... import drawing

    found = drawing.auto_marks_of(view)
    marks, lines = len(found.get("marks", [])), len(found.get("lines", []))
    if marks or lines:
        return " It has %d automatic centre marks and %d centre lines now." % (marks, lines)
    if any(drawing.auto_mark_settings(view).values()):
        return " It shows no such round: no centre marks were made."
    return " Its automatic centre marks and lines are gone."


def _look_of(view):
    from ... import drawing

    return drawing.style_of(view), drawing.tangent_of(view), round(drawing.scale_of(view), 9)


def _followers(view, before):
    """The other views an edit changed too, named (a reader changed the front view's style and
    did not know that the top and right views had changed with it)."""
    from ... import drawing

    after = {v.Name: v for v in drawing.all_views(drawing.page_of(view))}
    names = [
        "%s (%s)" % (n, after[n].Label)
        for n, was in before.items()
        if n != view.Name and n in after and _look_of(after[n]) != was
    ]
    if not names:
        return ""
    return (
        " The views projected from it changed with it: %s. Edit one of them by itself to give "
        "it a style or scale of its own." % ", ".join(names)
    )


# -- MODIFY > Move, Rotate, Delete -----------------------------------------------------------------
def _items(ctx, idents):
    found = []
    for ident in idents:
        obj = ctx.resolve(ident, "drawing item")
        if obj.Name not in [o.Name for o in found]:
            found.append(obj)
    return found


def _movable(obj):
    from ... import drawing, drawing_annot, drawing_tools

    return (
        drawing.is_view(obj)
        or obj.TypeId in (drawing.BALLOON, drawing.ANNOTATION, drawing.DIMENSION)
        or drawing_tools._is_table(obj)
        or drawing_annot.is_annotation(obj)
    )


def _item_place(obj):
    """Where an item stands on the sheet (page mm)."""
    from ... import drawing

    if drawing.is_view(obj):
        return drawing.view_position(obj)
    if obj.TypeId == drawing.BALLOON:
        return drawing.balloon_page_points(obj)[1]
    if obj.TypeId == drawing.DIMENSION and obj.References2D:
        x, y = drawing.view_position(obj.References2D[0][0])
        return x + drawing._value(obj.X), y + drawing._value(obj.Y)
    if _symbol(obj):  # (its text's or frame's place, what `at` was; its X is the picture's middle)
        from ... import drawing_annot

        data = drawing_annot.annotation_data(obj)
        view = drawing_annot.annotation_view(obj, data)
        off = data.get("off")
        if view is not None and off and data.get("kind") != "sketch":
            x, y = drawing.view_position(view)
            return x + off[0], y + off[1]
    return drawing._value(obj.X), drawing._value(obj.Y)


@action("modify_drawing")
def modify_drawing(ctx, args):
    from ... import drawing, drawing_sheets, drawing_tools

    doc = ctx.need_doc()
    items = _items(ctx, args["items"])
    kind = args["kind"]
    if kind == "delete":
        pages = [o for o in items if drawing.is_page(o)]
        rest = [o for o in items if not drawing.is_page(o)]
        for obj in rest:
            if _sheet_of_item(obj) is None:
                raise UserError(
                    "%r is not on a drawing: delete_step deletes design steps, "
                    "modify_drawing only what is on a drawing's sheet." % obj.Name
                )
        sheets = []
        for page in pages:
            for sheet in drawing_sheets.sheets(page):
                if sheet.Name not in [s.Name for s in sheets]:
                    sheets.append(sheet)
        if App.GuiUp:  # (a drawing's tab goes before its page: drawing_close)
            try:
                from ... import drawing_ui

                for sheet in sheets:
                    drawing_ui.close_tab(sheet)
            except Exception as exc:
                warn("AI drawing: closing a tab: %s" % exc)

        def work():
            removed = drawing.delete_objects(doc, [o for o in rest if drawing.alive(o)])
            for sheet in sheets:
                if drawing.alive(sheet):
                    removed += drawing.delete_drawing(sheet)
            return removed

        removed = _change(ctx, work, doc)
        return bridge_core.result(
            "Done: deleted %d objects (%s)." % (len(removed), ", ".join(removed[:30]))
        )
    for obj in items:
        if kind == "rotate" and not drawing_tools.can_rotate(obj):
            raise UserError(
                "Only views turn (%r is a %s)." % (obj.Name, obj.TypeId.split("::")[-1])
            )
        if kind == "move" and not _movable(obj):
            raise UserError(
                "%r cannot be moved: give views, tables, text, balloons, symbols or "
                "dimensions." % obj.Name
            )

    turn_note = []

    def work():
        if kind == "rotate":
            hidden = drawing_tools.rotate_to(
                doc, drawing_tools.rotations_of(items), float(args["angle"])
            )
            turn_note.append(drawing.turn_message(hidden))
            return
        if "to" in args:
            x, y = _item_place(items[0])
            dx, dy = args["to"][0] - x, args["to"][1] - y
        else:
            dx, dy = args["by"]
        plain = [o for o in items if o.TypeId != drawing.DIMENSION and not _symbol(o)]
        drawing_tools.move_to(doc, drawing_tools.places_of(plain), dx, dy)
        for obj in items:
            if obj.TypeId == drawing.DIMENSION:
                obj.X = drawing._value(obj.X) + dx
                obj.Y = drawing._value(obj.Y) + dy
            elif _symbol(obj):
                _move_symbol(obj, dx, dy)

    _change(ctx, work, doc)
    parts = []
    for obj in items:
        x, y = _item_place(obj)
        rot = ""
        if drawing.is_view(obj):
            rot = ", turned %g°" % aicore.r(drawing._value(getattr(obj, "Rotation", 0.0)), 2)
        parts.append("%s at [%g, %g]%s" % (obj.Name, aicore.r(x, 2), aicore.r(y, 2), rot))
    note = " ".join(t for t in turn_note if t)
    note = (" " + note if note else "") + _sheet_note(_sheet_of_item(items[0]), items)
    return bridge_core.result("Done: %s.%s" % ("; ".join(parts), note))


def _symbol(obj):
    from ... import drawing_annot

    return drawing_annot.is_annotation(obj)


def _move_symbol(obj, dx, dy):
    """A leader's text, a symbol, an ordinate's value moves; its arrow stays on its edge
    (the same as dragging it on the sheet)."""
    from ... import drawing_annot

    data = drawing_annot.annotation_data(obj)
    drawing_annot.move(data, drawing_annot.annotation_view(obj, data), dx, dy)
    drawing_annot.update_annotation(obj, data)


# -- MODIFY > Title Block --------------------------------------------------------------------------
@action("edit_title_block")
def edit_title_block(ctx, args):
    from ... import drawing, drawing_general, drawing_sheets

    page = _page(ctx, args.get("drawing"))
    general = {k: str(args[k]) for k in drawing_general.KEYS if k in args}
    typed = any(k in args for k in ("values", "fields", "logo"))
    if typed and (
        drawing.title_template(page) is None or not getattr(page, "Fission180TitleBlock", True)
    ):
        raise UserError("This sheet has no title block (it was made with title_block false).")
    values = {k: str(v) for k, v in (args.get("values") or {}).items()}
    own = {k: str(v) for k, v in (args.get("fields") or {}).items()}
    unknown = sorted(set(own) - set(drawing.title(page)))
    if unknown:
        mine = sorted(set(drawing.title(page)) - set(drawing.core.TITLE_KEYS))
        raise UserError(
            "This title block has no field %s (its own fields: %s). A person adds one with "
            "MODIFY > Title Block Layout." % (", ".join(unknown), ", ".join(mine) or "none")
        )
    values.update(own)
    logo = None
    if args.get("logo"):
        try:
            logo = drawing_sheets.logo_from(args["logo"])
        except (OSError, ValueError) as exc:
            raise UserError("The logo %s cannot be used: %s" % (args["logo"], exc))

    def change():
        if "logo" in args:
            drawing_sheets.set_logo(page, logo)
        if values:
            drawing_sheets.set_title_everywhere(page, values)
        if general:  # (as a typed field: on every sheet of the drawing)
            return [drawing_general.write(sheet, general) for sheet in drawing_sheets.sheets(page)]
        return []

    notes = [n for n in _change(ctx, change, page.Document) if n is not None]
    now = drawing.title(page)
    said = ["%s %r" % (k, now.get(k, "")) for k in values]
    if "logo" in args:
        said.append("the logo %s" % ("in every title block" if logo else "taken out"))
    text = "Done: title block of %s: %s." % (page.Label, ", ".join(said)) if said else "Done."
    if general:
        lines = [t for n in notes[:1] for t in n.Text]
        text += (
            " The note over the title block of every sheet: %s." % " / ".join(lines)
            if lines
            else " The general notes are gone from every sheet."
        )
        for note in notes:
            text += _sheet_note(drawing.page_of(note), [note])
    return bridge_core.result(text)


# -- the sheet bar ---------------------------------------------------------------------------------
def _sheet_rows(page):
    from ... import drawing_sheets

    return [
        "%d. %s (id %r)" % (i + 1, drawing_sheets.sheet_name(s), s.Name)
        for i, s in enumerate(drawing_sheets.sheets(page))
    ]


def _gui_sheet_bars(page):
    if not App.GuiUp:
        return
    try:
        from ... import drawing_sheets_ui

        drawing_sheets_ui._refresh_bars(page)
    except Exception as exc:
        log("AI drawing: sheet bar: %s" % exc)


@action("drawing_sheet")
def drawing_sheet(ctx, args):
    from ... import drawing, drawing_general, drawing_sheets

    page = _page(ctx, args.get("drawing"))
    doc = page.Document
    action_name = args["action"]
    if action_name == "add":
        sources = _bodies(ctx, args["bodies"]) if args.get("bodies") else []

        def add():
            sheet = drawing_sheets.add_sheet(page, args.get("index"))
            if args.get("name"):  # (it was dropped without a word: "Sheet 2")
                drawing_sheets.rename_sheet(sheet, args["name"])
            if not sources:
                drawing_general.carry(drawing_sheets.main_page(sheet), sheet)
                return sheet, [], ""
            views = drawing.add_automatic_views(sheet, sources, part=_only_component(sources))
            _part_note(sheet, sources)
            _settle(doc)
            said = _finish_sheet(ctx, sheet, views, args)
            drawing_general.carry(drawing_sheets.main_page(sheet), sheet)
            return sheet, views, said

        made, views, note = _change(ctx, add, doc)
        _gui_sheet_bars(made)
        text = "Done: sheet %r (id %r) added." % (drawing_sheets.sheet_name(made), made.Name)
        if views:
            text += " Views of %s at %s: %s." % (
                ", ".join(b.Label for b in sources),
                _scale_text(drawing.scale_of(views[0])),
                ", ".join("%s (%s)" % (v.Name, v.Label) for v in views),
            )
            text += note
        return bridge_core.result("%s Sheets: %s." % (text, "; ".join(_sheet_rows(made))))
    if action_name == "settings":
        off = _change(
            ctx,
            lambda: drawing_sheets.set_sheet_settings(
                page, args.get("standard"), args.get("sheet")
            ),
            doc,
        )
        _gui_sheet_bars(page)
        return bridge_core.result(
            "Done: %s is %s %s, %g x %g mm.%s"
            % (
                (drawing_sheets.sheet_name(page), drawing.standard_of(page), drawing.sheet_of(page))
                + tuple(_sheet(page))
                + (" Now off the sheet (move them): %s." % ", ".join(off) if off else "",)
            )
        )
    if action_name == "document_settings":
        from ... import drawing_settings

        wanted = aicore.document_settings(args)
        _change(ctx, lambda: drawing_settings.set_settings(page, wanted), doc)
        now = drawing_settings.settings(page)
        said = ["%s %s" % (k, "by the standard" if v == "" else v) for k, v in sorted(now.items())]
        return bridge_core.result("Done: every sheet of the drawing now has %s." % ", ".join(said))
    if action_name == "rename":
        _change(ctx, lambda: drawing_sheets.rename_sheet(page, args["name"]), doc)
    elif action_name == "move":
        _change(ctx, lambda: drawing_sheets.move_sheet(page, int(args["index"])), doc)
    else:
        order = drawing_sheets.sheets(page)
        if len(order) <= 1:
            raise UserError(
                "A drawing keeps at least one sheet: delete the whole drawing with "
                "modify_drawing kind delete instead."
            )
        rest = [s for s in order if not drawing.same(s, page)]
        if App.GuiUp:
            try:
                from ... import drawing_sheets_ui, drawing_ui

                index = [i for i, s in enumerate(order) if drawing.same(s, page)][0]
                if drawing.same(drawing_ui.active_page(), page):
                    drawing_sheets_ui.switch_to(rest[min(index, len(rest) - 1)])
                else:
                    drawing_ui.close_tab(page)
            except Exception as exc:
                warn("AI drawing: the sheet's tab: %s" % exc)
        shown = _change(ctx, lambda: drawing_sheets.delete_sheet(page), doc)
        _gui_sheet_bars(shown)
        return bridge_core.result(
            "Done: sheet deleted. Sheets: %s." % "; ".join(_sheet_rows(shown))
        )
    _gui_sheet_bars(page)
    return bridge_core.result("Done. Sheets: %s." % "; ".join(_sheet_rows(page)))


# -- dimensions ------------------------------------------------------------------------------------
def _edge_counts(view):
    """(visible, hidden) model edges of a view: TechDraw numbers the visible ones first,
    then the hidden ones, then its cosmetic lines (centre marks, centre lines...)."""
    from ... import drawing

    try:
        return drawing.edge_counts(view)
    except Exception:
        return None, None


def view_elements(view, limit=3000, cosmetic=False):
    """[info] of every element of a view (drawing.edge_info: lines, circles, arcs), each
    marked "hidden" when it is a hidden edge; the cosmetic lines Fission 180 draws on a view
    (centre marks and lines, edge extensions) only with cosmetic (marked so)."""
    from ... import drawing

    visible, hidden = _edge_counts(view)
    found = []
    misses = 0
    for i in range(limit):
        info = drawing.edge_info(view, "Edge%d" % i)
        if info is None:
            misses += 1
            if misses > 3:
                break
            continue
        misses = 0
        if visible is not None and i >= visible:
            if i >= visible + hidden:
                if not cosmetic:
                    continue
                info["cosmetic"] = True
            else:
                info["hidden"] = True
        found.append(info)
    return found


def view_vertexes(view, limit=3000):
    from ... import drawing

    found = []
    for i in range(limit):
        info = drawing.edge_info(view, "Vertex%d" % i)
        if info is None:
            break
        found.append(info)
    return found


def _distance(info, point):
    px, py = point
    if info["kind"] == "line":
        (x1, y1), (x2, y2) = info["p1"], info["p2"]
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        t = (
            0.0
            if length < 1e-12
            else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / length))
        )
        return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))
    if info["kind"] in ("circle", "arc"):
        cx, cy = info["center"]
        return abs(math.hypot(px - cx, py - cy) - info["radius"])
    if info["kind"] == "vertex":
        return math.hypot(px - info["point"][0], py - info["point"][1])
    return float("inf")


def _gap(info, point):
    """How far `point` is from an element, for the check that a pick is near it: a circle or
    an arc also counts as near at its centre (it is picked by its centre too)."""
    gap = _distance(info, point)
    if info["kind"] in ("circle", "arc"):
        cx, cy = info["center"]
        gap = min(gap, math.hypot(point[0] - cx, point[1] - cy))
    return gap


def _near_room(elements):
    """How far from an element a pick may be (mm of the part): a quarter of the view's size,
    at least 5 mm."""
    xs, ys = [], []
    for e in elements:
        for key in ("p1", "p2", "point", "center"):
            if key in e:
                xs.append(e[key][0])
                ys.append(e[key][1])
        if "center" in e and "radius" in e:
            xs += [e["center"][0] - e["radius"], e["center"][0] + e["radius"]]
            ys += [e["center"][1] - e["radius"], e["center"][1] + e["radius"]]
    if not xs:
        return float("inf")
    return max(5.0, 0.25 * math.hypot(max(xs) - min(xs), max(ys) - min(ys)))


def _find(view, elements, pick, index, what="picks[%d]"):
    label = what % index if "%d" in what else what
    kind = pick.get("kind")
    if kind == "vertex":
        candidates = view_vertexes(view)
    else:
        candidates = [e for e in elements if kind in (None, e["kind"])]
    if "radius" in pick:
        candidates = [
            e
            for e in candidates
            if e["kind"] in ("circle", "arc") and abs(e["radius"] - pick["radius"]) < 1e-3
        ]
    if not candidates:
        raise UserError(
            "%s: the view has no such element (get_drawing with edges true " "lists them)." % label
        )
    if "near" in pick:  # (a visible edge before the hidden one drawn on it)
        best = min(
            candidates, key=lambda e: (round(_distance(e, pick["near"]), 6), bool(e.get("hidden")))
        )
        gap = _gap(best, pick["near"])
        room = _near_room(elements or candidates)
        if math.isfinite(gap) and gap > room:
            # (a point far from every element took the nearest anyway: a point in the wrong
            # coordinates, the sheet's, gave a dimension on an edge nobody asked for)
            raise UserError(
                "%s: nothing is near [%s] (the nearest %s is %.1f mm from it): near is a point "
                "of the view in model mm from the view's centre (x right, y up), as "
                "get_drawing with edges true lists the edges (not a point of the sheet)."
                % (label, ", ".join("%g" % v for v in pick["near"]), best["kind"], gap)
            )
        return best
    shown = [e for e in candidates if not e.get("hidden")]
    if len(shown) == 1:
        return shown[0]
    if len(candidates) > 1:
        raise UserError(
            "%s: %d elements match: give near [x, y] (get_drawing with "
            "edges true lists them)." % (label, len(candidates))
        )
    return candidates[0]


def _need_flat(view):
    from ... import drawing

    if drawing.is_isometric(view):
        raise UserError(
            "An isometric view cannot be dimensioned: its lengths are drawn shorter. "
            "Dimension a front, top or side view."
        )


FORCED = {
    "linear": ("DistanceX", "DistanceY"),
    "aligned": ("Distance",),
    "radius": ("Radius",),
    "diameter": ("Diameter",),
    "angular": ("Angle", "Angle3Pt"),
}


def _texts_taken(view):
    """Local points of the texts of the dimensions a view already has."""
    from ... import drawing

    out = []
    page = drawing.page_of(view)
    x, y = drawing.view_position(view)
    s = drawing.scale_of(view) or 1.0
    for dim in drawing.annotations(page) if page is not None else []:
        if dim.TypeId == drawing.DIMENSION and dim.References2D:
            if drawing.same(dim.References2D[0][0], view):
                out.append((drawing._value(dim.X) / s, drawing._value(dim.Y) / s))
    if str(drawing._get(view, "Caption", "") or ""):
        # (SECTION A-A stands under the view: a width went right through it)
        out.append((0.0, -_local_extent(view)[1] - aicore.GAP / s))
    return out


def _clear_spot(page, view, start, reach, width=0.0):
    """Where a symbol or a note placed without `at` goes: `reach` mm out from its edge, turned
    aside or further out when a dimension's text, another symbol or another view is there. A
    note (`width` mm of text, written away from the edge) goes outside the view's outline."""
    from ... import drawing, drawing_annot

    x, y = drawing.view_position(view)
    s = drawing.scale_of(view) or 1.0
    taken = [(x + u * s, y + v * s) for u, v in _texts_taken(view)]
    for obj in drawing.annotations(page):
        if drawing_annot.is_annotation(obj) and drawing._get(obj, "Fission180Rendered", None):
            taken.append((drawing._value(obj.X), drawing._value(obj.Y)))
    rect = drawing.view_rect(view)
    blocked = _blocked(page, skip=(view.Name,))
    sheet = drawing_core_frame(page)
    first = aicore.outward(rect, start, reach)
    way = math.atan2(first[1] - start[1], first[0] - start[0])

    def leaves(a):
        """How far from the edge the outline ends in a direction."""
        c, n = math.cos(a), math.sin(a)
        out = []
        for k, low, high in ((c, rect[0] - start[0], rect[2] - start[0]),
                             (n, rect[1] - start[1], rect[3] - start[1])):  # fmt: skip
            if abs(k) > 1e-6:
                out.append((high if k > 0 else low) / k)
        return max(0.0, min(out)) if out else 0.0

    turns = (0.0, 35.0, -35.0, 60.0, -60.0)
    if width:
        # (the shortest way out first: a hole in the middle of a plate has no "outward")
        ways = [math.radians(d) for d in range(15, 360, 15) if d % 90]
        ways.sort(key=lambda a: (leaves(a), abs(math.remainder(a - way, 2 * math.pi))))
    else:
        ways = [way + math.radians(t) for t in turns]
    for far in (1.0, 1.5, 2.2):
        for a in ways:
            out = leaves(a) + reach * 0.6 * far if width else reach * far
            spot = (start[0] + math.cos(a) * out, start[1] + math.sin(a) * out)
            side = 1.0 if spot[0] >= start[0] else -1.0
            x0, x1 = sorted((spot[0], spot[0] + side * width))
            box = (x0 - 2.0, spot[1] - 7.0, x1 + 2.0, spot[1] + 4.0)
            if width and not (sheet[0] < box[0] and box[2] < sheet[2]
                              and sheet[1] < box[1] and box[3] < sheet[3]):  # fmt: skip
                continue
            if width and any(aicore.overlaps(box, b) for b in blocked):
                continue
            if all(
                t[0] < x0 - 12.0 or t[0] > x1 + 12.0 or abs(spot[1] - t[1]) > 7.0 for t in taken
            ):
                return spot
    return first


def drawing_core_frame(page):
    from ... import drawing, drawing_core

    return drawing_core.frame_rect(drawing.standard_of(page), drawing.sheet_of(page))


def _refs_for(view, infos, result):
    from ... import drawing

    refs = []
    for i, info in enumerate(infos):
        if i in result.get("use_centers", []):
            centre = drawing.center_vertex(view, info["center"])
            if centre is None:
                raise UserError("The centre of that circle is not a point of the view.")
            refs.append(centre)
        else:
            refs.append(info["name"])
    return refs


def _dimension_answer(dims):
    from ... import drawing

    parts = []
    for dim in dims:
        value = drawing.dimension_value(dim)
        parts.append(
            "%s %r: %s (written %r, at [%g, %g])"
            % (
                (dim.Type, dim.Name, ("%.6g" % value) if value is not None else "?")
                + (drawing.dimension_text(dim),)
                + tuple(aicore.r(v, 1) for v in _item_place(dim))
            )
        )
    return "; ".join(parts)


@action("add_drawing_dimension")
def add_drawing_dimension(ctx, args):
    forced = args.get("type")
    if forced == "ordinate":
        return _ordinate(ctx, args)
    if forced in ("baseline", "chain"):
        return _stacked(ctx, args, forced == "chain")
    if forced == "auto":
        view = _view(ctx, args["view"])
        _idle(view.Document)
        _need_flat(view)
        from ... import drawing

        found = _auto_plan(view)
        page = drawing.page_of(view)

        def work():
            dims = _make_planned(view, found["dimensions"])
            _place_rounds(page, view, dims, found["sides"])
            return dims

        made = _change(ctx, work, view.Document)
        text = "Done: %d dimensions on %s: %s." % (len(made), view.Label, _dimension_answer(made))
        if found["left"]:
            text += " Not dimensioned: %s." % "; ".join(found["left"])
        return bridge_core.result(text + _sheet_note(page, made))
    from ... import drawing, drawing_core, drawing_dim_holes

    view = _view(ctx, args["view"])
    _idle(view.Document)
    _need_flat(view)
    elements = view_elements(view)
    infos = [_find(view, elements, pick, i) for i, pick in enumerate(args["picks"])]
    if forced == "arc_length":
        return _arc_length(ctx, view, infos[0], args)
    place = drawing.page_to_local(view, args["at"]) if "at" in args else None
    turn = drawing.rotation_of(view)  # (horizontal is the paper's, on a turned view too)
    result = drawing_core.infer_dimension(
        [drawing_core.turned_info(i, turn) for i in infos],
        drawing_core.turned(place, turn) if place is not None else None,
    )
    if "error" in result:
        raise UserError(result["error"])
    if "need" in result:
        raise UserError("One more element is needed for that dimension.")
    if forced:
        allowed = FORCED[forced]
        if result["type"] not in allowed:
            swap = {
                ("linear", "Distance"): aicore.linear_axis(infos),
                ("aligned", "DistanceX"): "Distance",
                ("aligned", "DistanceY"): "Distance",
                ("radius", "Diameter"): "Radius",
                ("diameter", "Radius"): "Diameter",
            }.get((forced, result["type"]))
            if swap is None:
                raise UserError("That is not something a %s dimension measures." % forced)
            result["type"] = swap
    refs = _refs_for(view, infos, result)
    if "at" in args:
        position = tuple(args["at"])
    else:
        local = aicore.dimension_place(
            result["type"],
            infos,
            _local_extent(view),
            drawing.scale_of(view),
            _texts_taken(view),
        )
        position = drawing.local_to_page(view, local)
    page = drawing.page_of(view)
    twin = _same_dimension(view, refs, result["type"])

    def work():
        made = drawing.add_dimension(view, refs, result["type"], position)
        if result["type"] == "Diameter":
            drawing_dim_holes.put(made)
        if "at" not in args:
            spots = [
                drawing.local_to_page(view, spot)
                for spot in aicore.dimension_spots(
                    result["type"], infos, _local_extent(view), drawing.scale_of(view), local
                )
            ]
            _settle_place(page, made, spots, lambda at: drawing.place_dimension(made, at))
            _beside_short(page, made)
        return made

    dim = _change(ctx, work, page.Document)
    text = "Done: dimension on %s: %s; it measures %s." % (
        view.Label,
        _dimension_answer([dim]),
        ", ".join(aicore.element_text(i) for i in infos),
    )
    if twin is not None:
        # (Fusion lets a drawing hold the same dimension twice; the agent is told, as a
        # second call with the same picks is most often a repeat by mistake)
        text += (
            " %s measures the same on this view already: the drawing now shows it twice "
            '(modify_drawing kind "delete" with items ["%s"] takes this one away).'
            % (twin.Name, dim.Name)
        )
    return bridge_core.result(text + _sheet_note(page, [dim]))


def _same_dimension(view, refs, dim_type):
    """A dimension of `view` of the same type on the same elements (in any order), or None."""
    from ... import drawing

    wanted = sorted(refs)
    page = drawing.page_of(view)
    for obj in getattr(page, "Views", None) or []:
        try:
            if obj.TypeId != drawing.DIMENSION or obj.Type != dim_type:
                continue
            links = obj.References2D or []
            if not links or not all(v is view for v, _s in links):
                continue
            subs = []
            for _v, sub in links:  # (a sub-element name, or a tuple of them)
                subs += [sub] if isinstance(sub, str) else list(sub)
            if sorted(subs) == wanted:
                return obj
        except Exception:
            continue
    return None


def _local_extent(view):
    from ... import drawing

    hw, hh = drawing.view_extent(view)
    s = drawing.scale_of(view) or 1.0
    return hw / s, hh / s


def _arc_length(ctx, view, info, args):
    from ... import drawing, drawing_annot

    if info["kind"] != "arc":
        raise UserError(
            "An arc length needs an arc (part of a circle): a whole circle takes a diameter."
        )
    page = drawing.page_of(view)
    anchor = drawing_annot.make_anchor(view, info["name"], aicore.element_point(info))
    if "at" in args:
        at = tuple(args["at"])
    else:  # (out from the arc's centre, 8 mm past the arc on the sheet)
        centre = drawing.local_to_page(view, info["center"])
        mid = drawing_annot.page_point(view, anchor) or centre
        at = aicore.outward((centre[0], centre[1], centre[0], centre[1]), mid, 8.0)
    base = drawing.view_position(view)
    data = {"kind": "arc", "anchor": anchor, "off": [at[0] - base[0], at[1] - base[1]]}
    obj = _change(ctx, lambda: drawing_annot.add_annotation(page, data, view), page.Document)
    return bridge_core.result(
        "Done: arc length %r on %s: %s (%s)."
        % (obj.Name, view.Label, drawing_annot.describe(obj), aicore.element_text(info))
    )


def _anchor_of(view, info, toward=None):
    """The point an arrow or a measure takes on a picked element. toward: the text's place on
    the sheet, for a leader: it touches a circle on that side, not across it."""
    from ... import drawing, drawing_annot

    point = aicore.element_point(info)
    if toward is not None and info.get("kind") in ("circle", "arc"):
        point = drawing.page_to_local(view, toward)
    return drawing_annot.make_anchor(view, info["name"], point)


def _on_the_sheet(page, start, at, width, height=4.0):
    """(place, words): a note's place moved in as far as its text (`width` mm, written away
    from the arrow at `start`) needs to stay inside the frame, and what to say about it."""
    x0, y0, x1, y1 = drawing_core_frame(page)
    side = 1.0 if at[0] >= start[0] else -1.0
    room = width + 5.0  # (the landing and a gap)
    low, high = (x0 + 1.0, x1 - 1.0 - room) if side > 0 else (x0 + 1.0 + room, x1 - 1.0)
    x = min(max(at[0], low), high) if low < high else at[0]
    y = min(max(at[1], y0 + height), y1 - 4.0)
    if abs(x - at[0]) < 1e-6 and abs(y - at[1]) < 1e-6:
        return (at[0], at[1]), ""
    return (x, y), " (Moved in from [%g, %g]: its text ran over the sheet's frame.)" % (at[0], at[1])


def _ordinate(ctx, args):
    """Fusion's Ordinate Dimension: the origin's 0 and a value per point, along x, y or
    both, their texts on one line each (OrdinatePanel's code)."""
    from ... import drawing, drawing_annot

    view = _view(ctx, args["view"])
    _idle(view.Document)
    _need_flat(view)
    page = drawing.page_of(view)
    elements = view_elements(view)
    origin_info = _find(view, elements, args["origin"], 0, "origin")
    infos = [_find(view, elements, pick, i) for i, pick in enumerate(args["picks"])]
    axes = ["x", "y"] if args.get("axis", "both") == "both" else [args["axis"]]
    rect = drawing.view_rect(view)
    at = args.get("at")

    def work():
        origin = _anchor_of(view, origin_info)
        made = []
        for axis in axes:
            line = aicore.ordinate_lines(rect, axis, at)
            o_page = drawing.local_to_page(view, drawing_annot.centre_point(origin))
            if not drawing_annot.has_zero(page, view, origin, axis):
                zero = (o_page[0], line) if axis == "x" else (line, o_page[1])
                made.append(drawing_annot.add_ordinate(view, origin, origin, axis, zero))
            for info in infos:
                anchor = _anchor_of(view, info)
                f = drawing.local_to_page(view, drawing_annot.centre_point(anchor))
                place = (f[0], line) if axis == "x" else (line, f[1])
                made.append(drawing_annot.add_ordinate(view, origin, anchor, axis, place))
        return made

    made = _change(ctx, work, page.Document)
    rows = [
        "%s %r = %s"
        % (
            drawing_annot.annotation_data(o).get("axis"),
            o.Name,
            _num(drawing_annot.ordinate_value(o)),
        )
        for o in made
    ]
    return bridge_core.result(
        "Done: %d ordinate values on %s from %s: %s."
        % (len(made), view.Label, aicore.element_text(origin_info), "; ".join(rows))
    )


def _num(value):
    return "?" if value is None else "%g" % aicore.r(value, 4)


def _stacked(ctx, args, chain):
    """Fusion's Baseline / Chain Dimension from an existing horizontal or vertical
    dimension (StackPanel's code)."""
    from ... import drawing, drawing_annot

    base = ctx.resolve(args["from"], "dimension")
    if base.TypeId != drawing.DIMENSION or base.Type not in ("DistanceX", "DistanceY"):
        raise UserError(
            "%r is not a horizontal or vertical dimension: Baseline and Chain go on from one "
            "(make it with type linear first)." % args["from"]
        )
    view = base.References2D[0][0]
    if "view" in args and not drawing.same(_view(ctx, args["view"]), view):
        raise UserError("The picks must be on %s, the view of %s." % (view.Label, base.Name))
    _idle(view.Document)
    page = drawing.page_of(view)
    elements = view_elements(view)
    targets = []
    for i, pick in enumerate(args["picks"]):
        info = _find(view, elements, pick, i)
        local = aicore.element_point(info)
        if info["kind"] in ("circle", "arc"):
            name = drawing.center_vertex(view, info["center"])
        elif info["kind"] == "vertex":
            name = info["name"]
        else:  # a line: its end nearer the pick
            near = pick.get("near", local)
            local = min(
                (info["p1"], info["p2"]), key=lambda p: math.hypot(p[0] - near[0], p[1] - near[1])
            )
            name = drawing_annot.vertex_at(view, local)
        if name is None:
            raise UserError("picks[%d]: that is not a point the view can measure to." % i)
        targets.append((name, tuple(local)))
    points = drawing_annot.dimension_points(base)
    if points is None:
        raise UserError("%s has no ends to go on from." % base.Name)
    target_pages = [drawing.local_to_page(view, t[1]) for t in targets]
    end = aicore.baseline_start(points, target_pages)
    if chain:
        end = 1 - end  # (a chain goes on from the end nearer the new points)
    name, end_page = drawing_annot.base_reference(base, points[end])
    if name is None:
        raise UserError("%s's end is not a point Fission 180 can measure from." % base.Name)
    spacing = 8.0

    def work():
        made = []
        start_name, start_page = name, end_page
        base_text = drawing_annot.dimension_line_offset(base)
        for count, (vertex, local) in enumerate(targets, start=1):
            target = drawing.local_to_page(view, local)
            if vertex == start_name:
                raise UserError("A point is the one the dimension starts from: pick another.")
            if chain:
                at = _chain_text(base.Type, base_text, start_page, target)
            else:
                at = drawing_annot.stacked_position(
                    base.Type, base_text, start_page, target, spacing, count
                )
            made.append(drawing.add_dimension(view, [start_name, vertex], base.Type, at))
            if chain:
                start_name, start_page = vertex, target
        return made

    made = _change(ctx, work, page.Document)
    return bridge_core.result(
        "Done: %d %s dimensions from %s: %s."
        % (len(made), "chain" if chain else "baseline", base.Name, _dimension_answer(made))
    )


def _chain_text(dim_type, base_text, start, target):
    if dim_type == "DistanceX":
        return (start[0] + target[0]) / 2.0, base_text[1]
    return base_text[0], (start[1] + target[1]) / 2.0


# -- DIMENSIONS > Edit Dimension -------------------------------------------------------------------
@action("edit_drawing_dimension")
def edit_drawing_dimension(ctx, args):
    from ... import drawing, drawing_annot
    from ... import drawing_dims_core as dc

    dims = []
    for ident in args["dimensions"]:
        dim = ctx.resolve(ident, "dimension")
        if dim.TypeId != drawing.DIMENSION:
            raise UserError(
                "%r is not a dimension (ordinates and arc lengths are written by Fission 180: "
                "delete and make them again to change them)." % ident
            )
        dims.append(dim)
    plans = []
    for dim in dims:
        data = aicore.dimension_settings(args, drawing_annot.dimension_settings(dim))
        problem = dc.validate(data, drawing.dimension_value(dim), drawing_annot.dimension_kind(dim))
        if problem:
            raise UserError("%s: %s" % (dim.Name, problem))
        plans.append((dim, data))
    page = drawing.page_of(dims[0])

    def work():
        for dim, data in plans:
            drawing_annot.set_dimension_settings(dim, data)
        if "at" in args:
            drawing.place_dimension(dims[0], tuple(args["at"]))
        if "arrange" in args:
            from ... import drawing_arrange, drawing_arrange_core

            try:
                drawing_arrange.arrange(
                    dims[0], dims[1:], args["arrange"], float(args.get("spacing", 8.0))
                )
            except drawing_arrange_core.ArrangeError as exc:
                raise UserError(str(exc))

    _change(ctx, work, page.Document)
    return bridge_core.result(
        "Done: %s.%s" % (_dimension_answer(dims), _sheet_note(page, dims))
    )


# -- TEXT and TABLES -------------------------------------------------------------------------------
def _find_row(ctx, page, table, ident):
    """The parts-list row a component name, part number or body id names."""
    from ... import bodies, components, drawing

    rows = drawing.table_rows(table)
    wanted = str(ident).strip()
    for row in rows:
        if str(row.get("PartNumber", "")).strip().lower() == wanted.lower():
            return row
    try:
        obj = ctx.resolve(wanted, "component or body")
    except UserError:
        obj = None
    names = set()
    if obj is not None:
        if bodies.is_body(obj):
            names.add(obj.Name)
        elif components.is_component(obj):
            names |= {b.Name for b in components.bodies_in(obj.Document, obj, recursive=True)}
        else:
            body = bodies.body_of(obj)
            if body is not None:
                names.add(body.Name)
    for row in rows:
        if names & set(row.get("bodies") or []):
            return row
    raise UserError(
        "The parts list has no row %r: its rows are %s."
        % (ident, ", ".join("%s %s" % (r.get("Item"), r.get("PartNumber")) for r in rows))
    )


@action("add_drawing_annotation")
def add_drawing_annotation(ctx, args):
    from ... import drawing, drawing_annot, drawing_annot_core, drawing_core, flatpattern_drawing

    kind = args["kind"]
    view = _view(ctx, args["view"]) if args.get("view") else None
    page = (
        _page(ctx, args.get("drawing"))
        if args.get("drawing") or view is None
        else drawing.page_of(view)
    )
    w, h = _sheet(page)
    doc = page.Document
    _idle(doc)
    if view is not None and not drawing.same(drawing.page_of(view), page):
        raise UserError("%s is on another sheet than %s." % (view.Label, page.Label))
    alone = ("text", "sketch", "revision_table", "configuration_table", "parts_list")
    if view is None and kind not in alone:
        view = _only_view(page, kind)

    if kind == "text":
        at = args.get("at", (0.1 * w, 0.12 * h))
        # (TechDraw centres a note on its place: a long line near the left edge began off the
        # sheet; it is moved in as far as it needs)
        size = args.get("size", 3.5)
        lines = str(args["text"]).split("\n")
        half = 1.25 * max(drawing_annot_core.text_width(t, size) for t in lines) / 2.0
        fx0, _fy0, fx1, _fy1 = drawing_core_frame(page)
        if 2.0 * half + 4.0 < fx1 - fx0:
            at = (min(max(at[0], fx0 + half + 2.0), fx1 - half - 2.0), at[1])
        note = _change(
            ctx,
            lambda: drawing.add_text(
                page, str(args["text"]).split("\n"), at, args.get("size", 3.5)
            ),
            doc,
        )
        return bridge_core.result(
            "Done: text %r on %s, its middle at [%g, %g].%s"
            % (note.Name, page.Label, at[0], at[1], _sheet_note(page, [note]))
        )

    if kind == "configuration_table":
        from ... import drawing_configtable

        at = args.get("at", (0.08 * w, 0.95 * h))
        try:
            chosen = [column for column, _caption in drawing_configtable.choices(doc)]
        except drawing.DrawingError as exc:
            raise UserError(str(exc))
        table = _change(ctx, lambda: drawing_configtable.add(page, chosen, at), doc)
        return bridge_core.result(
            "Done: configuration table %r with %d rows on %s."
            % (table.Name, len(drawing.table_rows(table)), page.Label)
        )

    if kind == "leader":
        info = _find(view, view_elements(view), args["pick"], 0, "pick")
        anchor = _anchor_of(view, info)
        start = drawing_annot.page_point(view, anchor)
        lines = str(args["text"]).split("\n")
        room = max(drawing_annot_core.text_width(t, 3.5) for t in lines)
        at = tuple(args["at"]) if "at" in args else _clear_spot(page, view, start, 15.0, room)
        at, moved = _on_the_sheet(page, start, at, room, 5.3 * len(lines))
        anchor = _anchor_of(view, info, at)
        base = drawing.view_position(view)
        data = {
            "kind": "leader",
            "anchor": anchor,
            "off": [at[0] - base[0], at[1] - base[1]],
            "lines": str(args["text"]).split("\n"),
        }

        def work():
            made = drawing_annot.add_annotation(page, data, view)
            if "at" not in args:
                _place_annotation(page, view, made, anchor, at)
                _arrow_to(view, info, made, at)
            return made

        obj = _change(ctx, work, doc)
        at = _stands(obj, view, at)
        return bridge_core.result(
            "Done: leader %r on %s, its arrow on %s, its text at [%g, %g].%s"
            % (
                obj.Name,
                view.Label,
                aicore.element_text(info),
                aicore.r(at[0], 2),
                aicore.r(at[1], 2),
                moved + _sheet_note(page, [obj]),
            )
        )

    if kind == "sketch":
        from ... import drawing_sketch_core

        try:
            shapes = [drawing_sketch_core.shape(one) for one in args["shapes"]]
        except drawing_sketch_core.SketchError as exc:
            raise UserError(str(exc))
        data = {"kind": "sketch", "off": [0.0, 0.0], "shapes": shapes}
        obj = _change(ctx, lambda: drawing_annot.add_annotation(page, data, view), doc)
        return bridge_core.result(
            "Done: sketch %r on %s: %s."
            % (obj.Name, (view or page).Label, drawing_sketch_core.said(shapes))
        )

    if kind == "hole_note":
        from ... import drawing_holenote, drawing_holenote_core

        info = _find(view, view_elements(view), args["pick"], 0, "pick")
        anchor = _anchor_of(view, info)
        start = drawing_annot.page_point(view, anchor)
        lines = drawing_holenote.lines_for(view, anchor) or []
        room = max([drawing_holenote_core.runs_width(runs) for runs in lines] or [45.0])
        at = tuple(args["at"]) if "at" in args else _clear_spot(page, view, start, 15.0, room)
        at, moved = _on_the_sheet(page, start, at, room, 5.3 * max(1, len(lines)))
        anchor = _anchor_of(view, info, at)

        def work():
            made = drawing_holenote.add_note(page, view, anchor, at)
            if "at" not in args:
                _place_annotation(page, view, made, anchor, at)
                _arrow_to(view, info, made, at)
            return made

        obj = _change(ctx, work, doc)
        at = _stands(obj, view, at)
        return bridge_core.result(
            "Done: hole note %r on %s (%s), at [%g, %g]: %s.%s"
            % (
                obj.Name,
                view.Label,
                aicore.element_text(info),
                aicore.r(at[0], 2),
                aicore.r(at[1], 2),
                " / ".join(drawing_annot.annotation_data(obj).get("text") or []),
                moved + _sheet_note(page, [obj]),
            )
        )

    if kind == "hole_table":
        from ... import drawing_holetable

        vertexes = [e for e in view_vertexes(view) if e.get("point")]
        if "origin" in args:
            info = _find(view, view_elements(view) + vertexes, args["origin"], 0, "origin")
            anchor = _anchor_of(view, info)
        else:
            hw, hh = _local_extent(view)
            anchor = drawing_holetable.corner_anchor(view, (-hw, -hh))
            if anchor is None and vertexes:
                info = min(vertexes, key=lambda e: e["point"][0] + e["point"][1])
                anchor = _anchor_of(view, info)
        if anchor is None:
            raise UserError("%s has no corner to measure from: give origin." % view.Label)
        point = anchor.get("local") or (0.0, 0.0)
        if "at" in args:
            at = tuple(args["at"])
        else:  # (on empty paper, near the top left)
            rows, _marks, _origin = drawing_holetable.work_out(view, anchor)
            from ... import drawing_settings

            layout = drawing_core.table_layout(
                rows, columns=drawing_holetable.COLUMNS, text=drawing_settings.table_text(page)
            )
            at = _table_corner(page, layout, "left")
        table = _change(
            ctx, lambda: drawing_holetable.add_hole_table(page, view, anchor, at), doc
        )
        rows = drawing_holetable.rows_of(table)
        return bridge_core.result(
            "Done: hole table %r of %s, X and Y from (%g, %g): %s.%s"
            % (
                table.Name,
                view.Label,
                aicore.r(point[0]),
                aicore.r(point[1]),
                "; ".join("%s X %s Y %s %s" % (r["Tag"], r["X"], r["Y"], r["Size"]) for r in rows),
                _sheet_note(page, [table]),
            )
        )

    if kind == "revision_table":
        from ... import drawing_revisions

        def work():
            table = drawing_revisions.revision_table_of(page)
            new = args.get("revisions") or []
            if table is not None and not new:
                raise UserError(
                    "%s has its revision table already: give revisions to add to it." % page.Label
                )
            if table is None:
                table = drawing_revisions.add_revision_table(page, first=not new)
                if "at" in args:
                    left, _y0, _x1, top = drawing_revisions.rect_of(table)
                    at = args["at"]
                    drawing_revisions.move_corner(table, at[0] - left, at[1] - top)
            for row in new:
                drawing_revisions.add_revision(
                    table, row["description"], row.get("by"), row.get("date")
                )
            return table

        table = _change(ctx, work, doc)
        return bridge_core.result(
            "Done: revision table %r on %s: %s."
            % (
                table.Name,
                page.Label,
                "; ".join(
                    " ".join(r[k] for k in ("Rev", "Description", "Date", "By") if r[k])
                    for r in drawing_revisions.rows_of(table)
                ),
            )
        )

    if kind == "parts_list":
        if view is None:  # (Fusion: a drawing with one base view does not ask which)
            bases = [v for v in drawing.all_views(page) if drawing.kind(v) == "BaseView"]
            if not bases:
                raise UserError("%s has no base view to list the parts of." % page.Label)
            view = bases[0] if len(bases) == 1 else _only_view(page, kind)
        return bridge_core.result(
            "Done: " + _parts_list(ctx, page, view, args) + _material_note(drawing._view_sources(view))
        )

    if kind == "bend_table":
        if flatpattern_drawing.flat_of(view) is None:
            raise UserError(
                "%s does not show a flat pattern: a bend table needs a flat pattern view "
                "(create_drawing or add_drawing_view with flat_pattern)." % view.Label
            )
        at = args.get("at")  # (none: on empty paper)
        table, balloons = _change(
            ctx, lambda: flatpattern_drawing.add_bend_table(page, view, at), doc
        )
        rows = drawing.table_rows(table)
        return bridge_core.result(
            "Done: bend table %r with %d bends (%s) and their identifiers on %s.%s"
            % (
                table.Name,
                len(rows),
                "; ".join(
                    "%s %s %s R%s" % (r["Item"], r["Direction"], r["Angle"], r["Radius"])
                    for r in rows
                ),
                view.Label,
                _sheet_note(page, [table] + list(balloons)),
            )
        )

    if kind == "bend_note":
        fp = flatpattern_drawing.flat_of(view)
        if fp is None:
            raise UserError(
                "%s does not show a flat pattern (bend notes go on its bend lines)." % view.Label
            )
        count = len(flatpattern_drawing.bend_rows(fp))
        if not count:
            raise UserError("That flat pattern has no bends.")
        wanted = args.get("bends") or list(range(1, count + 1))
        bad = [b for b in wanted if not 1 <= b <= count]
        if bad:
            raise UserError(
                "The flat pattern has bends 1 to %d (B1..B%d), not %s." % (count, count, bad)
            )
        have = {
            int(getattr(n, "Fission180Bend", -1))
            for n in flatpattern_drawing.bend_notes_of(page, view)
        }
        todo = [b for b in wanted if b - 1 not in have]
        if not todo:
            raise UserError("Those bends have their notes already.")
        notes = _change(
            ctx, lambda: [flatpattern_drawing.add_bend_note(page, view, b - 1) for b in todo], doc
        )
        return bridge_core.result(
            "Done: %d bend notes on %s: %s."
            % (
                len(notes),
                view.Label,
                "; ".join("B%d %s" % (b, " ".join(n.Text)) for b, n in zip(todo, notes)),
            )
        )

    if kind == "balloon":
        table = drawing.parts_list_of(page)
        if table is None:
            raise UserError(
                "Balloons number the parts list's rows: make the parts list first "
                "(add_drawing_annotation kind parts_list)."
            )
        row = _find_row(ctx, page, table, args["component"])
        anchor = drawing.component_anchor(view, row.get("bodies", []))
        if anchor is None:
            raise UserError(
                "%s does not show %s (hidden or off the view)."
                % (view.Label, row.get("PartNumber"))
            )
        if "at" in args:
            spot = tuple(args["at"])
        else:
            spot = drawing_core.balloon_layout(
                drawing.balloon_box(view),
                [anchor],
                _blocked(page, skip=(view.Name,)),
                drawing_core.frame_rect(drawing.standard_of(page), drawing.sheet_of(page)),
            )[0]
        balloon = _change(ctx, lambda: drawing.add_balloon_at(view, anchor, spot, row["Item"]), doc)
        return bridge_core.result(
            "Done: balloon %r (%s, %s) on %s at [%g, %g]."
            % (
                balloon.Name,
                row["Item"],
                row.get("PartNumber"),
                view.Label,
                aicore.r(spot[0], 2),
                aicore.r(spot[1], 2),
            )
        )

    # center_marks: every circle that has no mark yet
    def work():
        have = [m["c"] for m in drawing.center_marks(view)]
        made = []
        for info in view_elements(view):
            if info["kind"] == "circle":
                c = info["center"]
                if all(math.hypot(c[0] - h[0], c[1] - h[1]) > 1e-6 for h in have):
                    made.append(drawing.add_center_mark(view, info["name"]))
                    have.append(c)
        if not made:
            if have:
                raise UserError("Every circle of %s has its centre mark already." % view.Label)
            raise UserError("%s shows no circle." % view.Label)
        return made

    made = _change(ctx, work, doc)
    return bridge_core.result("Done: %d centre marks on %s." % (len(made), view.Label))


# -- GEOMETRY --------------------------------------------------------------------------------------
@action("add_drawing_geometry")
def add_drawing_geometry(ctx, args):
    from ... import drawing, drawing_tools

    view = _view(ctx, args["view"])
    doc = view.Document
    _idle(doc)
    kind = args["kind"]
    elements = view_elements(view)
    picks = args.get("picks") or []
    infos = [_find(view, elements, pick, i) for i, pick in enumerate(picks)]
    if kind == "center_mark":
        if not infos:
            return add_drawing_annotation(ctx, {"kind": "center_marks", "view": view.Name})
        for i, info in enumerate(infos):
            if info["kind"] not in ("circle", "arc"):
                raise UserError(
                    "picks[%d] is a %s: a centre mark goes on a circle or an arc."
                    % (i, info["kind"])
                )
        have = [m["c"] for m in drawing.center_marks(view)]
        for i, info in enumerate(infos):
            c = info["center"]
            if any(math.hypot(c[0] - h[0], c[1] - h[1]) < 1e-6 for h in have):
                raise UserError(
                    "picks[%d] (%s) has a centre mark already." % (i, aicore.element_text(info))
                )

        def work():
            return [drawing.add_center_mark(view, info["name"]) for info in infos]

        made = _change(ctx, work, doc)
        return bridge_core.result(
            "Done: %d centre marks on %s: %s."
            % (len(made), view.Label, "; ".join(aicore.element_text(i) for i in infos))
        )
    if kind == "centerline":
        _change(ctx, lambda: drawing.add_centerline(view, infos[0]["name"], infos[1]["name"]), doc)
        return bridge_core.result(
            "Done: centre line on %s between %s and %s."
            % (view.Label, aicore.element_text(infos[0]), aicore.element_text(infos[1]))
        )
    if kind == "edge_extension":
        for i, info in enumerate(infos):
            if info["kind"] != "line":
                raise UserError(
                    "picks[%d] is a %s: edge extensions take straight edges." % (i, info["kind"])
                )
        _change(
            ctx, lambda: drawing.add_edge_extension(view, infos[0]["name"], infos[1]["name"]), doc
        )
        ext = drawing.extensions_of(view)
        corner = ext[-1].get("point") if ext else None
        return bridge_core.result(
            "Done: edge extension on %s%s: dimension to that corner with a vertex pick there."
            % (
                view.Label,
                (
                    (" meeting at (%g, %g)" % (aicore.r(corner[0]), aicore.r(corner[1])))
                    if corner
                    else ""
                ),
            )
        )
    # center_mark_pattern
    shape = _change(
        ctx, lambda: drawing_tools.add_mark_pattern(view, [i["name"] for i in infos]), doc
    )
    what = "a line" if shape[0] == "line" else "a bolt circle of R%g" % aicore.r(shape[2])
    return bridge_core.result(
        "Done: centre mark pattern on %s: %d holes on %s." % (view.Label, len(infos), what)
    )


# -- SYMBOLS ---------------------------------------------------------------------------------------
def _row(spec):
    return {
        "char": spec.get("characteristic", "position"),
        "dia": bool(spec.get("diameter_zone", False)),
        "tol": "%g" % float(spec.get("tolerance", 0.1)),
        "mod": spec.get("material", ""),
        "datums": [
            [str(d).strip().upper(), ""] for d in spec.get("datums") or [] if str(d).strip()
        ],
    }


def _revision_symbol(ctx, page, view, args):
    """A revision marker or cloud: on the sheet, moving with the view when one is given."""
    from ... import drawing, drawing_annot, drawing_revisions

    table = drawing_revisions.revision_table_of(page)
    newest = drawing_revisions.latest(drawing_revisions.rows_of(table)) if table else ""
    base = drawing.view_position(view) if view is not None else (0.0, 0.0)
    at = args["at"]
    data = {
        "kind": "revmark" if args["kind"] == "revision_marker" else "revcloud",
        "anchor": None,
        "off": [at[0] - base[0], at[1] - base[1]],
        "rev": str(args.get("revision") or newest or "A").strip().upper(),
    }
    if data["kind"] == "revcloud":
        size = [float(v) for v in args["size"]]
        if min(size) < 2.0:
            raise UserError("A revision cloud is at least 2 x 2 mm.")
        data["size"] = size
    obj = _change(ctx, lambda: drawing_annot.add_annotation(page, data, view), page.Document)
    return bridge_core.result(
        "Done: %s %r on %s: revision %s."
        % (
            args["kind"].replace("_", " "),
            obj.Name,
            view.Label if view is not None else page.Label,
            data["rev"],
        )
    )


@action("add_drawing_symbol")
def add_drawing_symbol(ctx, args):
    from ... import drawing, drawing_annot

    kind = args["kind"]
    view = _view(ctx, args["view"]) if args.get("view") else None
    page = drawing.page_of(view) if view is not None else _page(ctx, args.get("drawing"))
    doc = page.Document
    _idle(doc)
    if kind in ("revision_marker", "revision_cloud"):
        return _revision_symbol(ctx, page, view, args)
    anchor = None
    info = None
    if view is not None:
        info = _find(view, view_elements(view), args["pick"], 0, "pick")
        anchor = _anchor_of(view, info)
    if "at" in args:
        at = tuple(args["at"])
    else:  # (beside the edge, away from the view's middle, like a person puts it)
        at = _clear_spot(page, view, drawing_annot.page_point(view, anchor), SYMBOL_REACH)
    base = drawing.view_position(view) if view is not None else (0.0, 0.0)
    data = {
        "kind": {
            "surface_texture": "texture",
            "feature_control_frame": "fcf",
            "datum_identifier": "datum",
            "welding_symbol": "weld",
        }[kind],
        "anchor": anchor,
        "off": [at[0] - base[0], at[1] - base[1]],
    }
    if kind == "surface_texture":
        start = drawing_annot.page_point(view, anchor)
        if start is not None and math.hypot(at[0] - start[0], at[1] - start[1]) < 2.0:
            data["off"] = [start[0] - base[0], start[1] - base[1]]  # (on the edge)
        data["texture"] = {
            "kind": args.get("texture", "removal"),
            "value": args.get("value", "Ra 3.2"),
            "lay": args.get("lay", ""),
            "all_around": bool(args.get("all_around", False)),
        }
    elif kind == "feature_control_frame":
        row1 = _row(dict(args, characteristic=args.get("characteristic", "position")))
        if "diameter_zone" not in args:
            row1["dia"] = row1["char"] == "position"  # (a position zone is round)
        fcf = {"row1": row1}
        if args.get("second_row"):
            fcf["row2"] = _row(dict(args["second_row"], characteristic=row1["char"]))
            fcf["composite"] = True
        data["fcf"] = fcf
    elif kind == "welding_symbol":
        data["weld"] = {
            "type": args.get("weld", "fillet"),
            "side": args.get("side", "arrow"),
            "size": str(args.get("weld_size", "")).strip(),
            "length": str(args.get("length", "")).strip(),
            "all_around": bool(args.get("all_around", False)),
            "field": bool(args.get("field", False)),
            "tail": str(args.get("tail", "")).strip(),
        }
    else:
        letter = str(args.get("letter") or drawing_annot.next_datum_letter(page)).strip().upper()
        if letter in drawing_annot.used_datum_letters(page):
            raise UserError(
                "Datum %s is used already on this drawing: take another letter." % letter
            )
        data["letter"] = letter

    def work():
        made = drawing_annot.add_annotation(page, data, view)
        if "at" not in args and view is not None:
            _place_annotation(page, view, made, anchor, at)
        return made

    obj = _change(ctx, work, doc)
    return bridge_core.result(
        "Done: %s %r on %s%s: %s.%s"
        % (
            kind.replace("_", " "),
            obj.Name,
            view.Label if view is not None else page.Label,
            (" (%s)" % aicore.element_text(info)) if info else "",
            drawing_annot.describe(obj),
            _sheet_note(page, [obj]),
        )
    )


# -- TABLES > Renumber, Align Balloons -------------------------------------------------------------
def _balloon(ctx, page, ident):
    from ... import drawing, drawing_sheets, drawing_tools

    doc = page.Document
    obj = doc.getObject(str(ident))
    if obj is not None and obj.TypeId == drawing.BALLOON:
        return obj
    for sheet in drawing_sheets.sheets(page):
        for balloon in drawing_tools.balloons_of(sheet):
            if str(balloon.Text).strip() == str(ident).strip() or balloon.Label == ident:
                return balloon
    raise UserError(
        "There is no balloon %r on %s (get_drawing lists the balloons and their numbers)."
        % (ident, page.Label)
    )


@action("edit_balloons")
def edit_balloons(ctx, args):
    from ... import drawing, drawing_tools

    page = _page(ctx, args.get("drawing"))
    doc = page.Document
    if args["kind"] == "renumber":
        balloon = _balloon(ctx, page, args["balloon"])
        home = drawing.page_of(balloon)
        old, new = _change(ctx, lambda: drawing_tools.renumber(home, balloon, int(args["to"])), doc)
        table = drawing.parts_list_of(home)
        rows = drawing.table_rows(table) if table is not None else []
        return bridge_core.result(
            "Done: item %d is now %d. Parts list: %s."
            % (old, new, ", ".join("%s %s" % (r.get("Item"), r.get("PartNumber")) for r in rows))
        )
    balloons = [_balloon(ctx, page, b) for b in args["balloons"]]
    way = _change(ctx, lambda: drawing_tools.align_balloons(balloons, tuple(args["at"])), doc)
    spots = [drawing.balloon_page_points(b)[1] for b in balloons]
    return bridge_core.result(
        "Done: %d balloons on one %s line: %s."
        % (
            len(balloons),
            "level" if way == "horizontal" else "upright",
            ", ".join(
                "%s at [%g, %g]" % (b.Text, aicore.r(p[0], 2), aicore.r(p[1], 2))
                for b, p in zip(balloons, spots)
            ),
        )
    )


# -- reading --------------------------------------------------------------------------------------
def _rounded_info(info):
    info = dict(info)
    for key in ("p1", "p2", "center", "point"):
        if key in info:
            info[key] = [aicore.r(v, 4) for v in info[key]]
    if "radius" in info:
        info["radius"] = aicore.r(info["radius"], 4)
    return info


def _once(view, infos):
    """The elements without the hidden lines that lie right under a visible one (a through
    hole's far rim, the back edge of a flat side): on the sheet they cannot be seen, and a
    reader took them for a second hole."""
    from ... import drawing

    shown = [i for i in infos if not i.get("hidden")]

    def on(p, line):
        return _distance(line, p) < 1e-3

    def same_arc(a, b):
        keys = [drawing._edge_key(drawing.view_edge(view, i["name"]), 3) for i in (a, b)]
        return keys[0] is not None and keys[0] == keys[1]

    def covered(info):
        for other in shown:
            if info["kind"] == "line" == other["kind"]:
                if on(info["p1"], other) and on(info["p2"], other):
                    return True
            elif "center" in info and "center" in other:
                gap = math.dist(info["center"], other["center"])
                if gap < 1e-3 and abs(info["radius"] - other["radius"]) < 1e-3:
                    if other["kind"] == "circle" or same_arc(info, other):
                        return True
        return False

    return [i for i in infos if not (i.get("hidden") and covered(i))]


def _view_row(view, edges=False, named=False):
    from ... import drawing, drawing_breakout, drawing_cut, drawing_exploded, flatpattern_drawing

    x, y = drawing.view_position(view)
    hw, hh = drawing.view_extent(view)
    item = {
        "id": view.Name,
        "label": view.Label,
        "kind": drawing.kind(view) or view.TypeId.split("::")[-1],
        "orientation": drawing.seen_from(view),
        "scale": drawing.scale_of(view),
        "scale_text": _scale_text(drawing.scale_of(view)),
        "at": [aicore.r(x, 3), aicore.r(y, 3)],
        "half_size_mm": [aicore.r(hw, 3), aicore.r(hh, 3)],
        "style": drawing.style_of(view),
    }
    if not getattr(view, "Visibility", True):
        item["hidden"] = True
    rotation = drawing._value(getattr(view, "Rotation", 0.0))
    if abs(rotation) > 1e-9:
        item["rotation"] = aicore.r(rotation, 3)
    if drawing.label_shown(view):
        item["view_label"] = drawing.view_label(view)
    parent = drawing.parent_of(view)
    if parent is not None:
        item["parent"] = parent.Name
    if drawing._get(view, "Fission180Kind", ""):
        item["direction"] = view.Fission180Kind
    shows = []
    fp = flatpattern_drawing.flat_of(view)
    if fp is not None:
        item["flat_pattern"] = fp.Name
        shows = [fp.Name]
    else:
        shows = [s.Name for s in drawing._view_sources(view)]
    item["shows"] = shows
    board = drawing_exploded.storyboard_of(view)
    if board:
        item["storyboard"] = board
    if drawing.is_section(view):
        mode, value = drawing.section_depth(view)
        item["section"] = {
            "letter": view.SectionSymbol,
            "line": [[aicore.r(a, 3) for a in p] for p in drawing.section_points(view)],
            "type": drawing.section_kind_of(view),
            "depth": mode if mode != "Distance" else "%s %g mm" % (mode, value),
            "hatch": drawing_cut.hatched(view),
            "uncut": drawing_cut.uncut_names(view),
        }
    if view.TypeId == drawing.DETAIL:
        a = view.AnchorPoint
        item["detail"] = {
            "letter": view.Reference,
            "center": [aicore.r(a.x, 3), aicore.r(a.y, 3)],
            "radius": aicore.r(drawing._value(view.Radius), 3),
        }
    if view.TypeId == drawing.BROKEN:
        original = drawing._get(view, "Fission180BrokenOf", None)
        item["break"] = {
            "of": original.Name if drawing.alive(original) else None,
            "gap": aicore.r(drawing._value(view.Gap), 3),
            "axis": drawing._get(view, "Fission180BreakAxis", ""),
        }
    data = drawing_breakout.breakout_of(view)
    if data:
        item["breakout"] = {
            "boundary": [[aicore.r(a, 3) for a in p] for p in data.get("points", [])],
            "depth": data.get("depth"),
        }
    marks = drawing.center_marks(view)
    if marks:
        item["center_marks"] = [
            {"center": [aicore.r(m["c"][0]), aicore.r(m["c"][1])], "radius": aicore.r(m["r"])}
            for m in marks
        ]
    try:
        lines = list(getattr(view, "CenterLines", []) or [])
        if lines:
            item["centerlines"] = len(lines)
    except Exception:
        pass
    auto = drawing.auto_mark_settings(view)
    if any(auto.values()):
        item["automatic_center_marks"] = sorted(k for k, v in auto.items() if v)
    ext = drawing.extensions_of(view)
    if ext:
        item["edge_extensions"] = len(ext)
    try:
        from ... import drawing_tools

        patterns = drawing_tools.mark_patterns(view)
        if patterns:
            item["center_mark_patterns"] = [
                {"kind": p.get("kind"), "holes": len(p.get("pts", []))} for p in patterns
            ]
    except Exception:
        pass
    if edges and named is not True and drawing.is_isometric(view):
        # (no size goes on it, and it was a third of the answer: blind round 2)
        item["elements_note"] = (
            "an isometric view takes no dimensions: its lines are left out (view names it: listed)"
        )
    elif edges:
        elements = [_rounded_info(i) for i in _once(view, view_elements(view))]
        item["elements"] = aicore.short_elements(elements)
        points = [tuple(_rounded_info(i)["point"]) for i in view_vertexes(view)]
        item["points"] = aicore.other_points(points, elements)[:400]
        if not item["points"]:
            item.pop("points")
    return item


def _dimension_row(dim):
    from ... import drawing

    value = drawing.dimension_value(dim)
    entry = {
        "id": dim.Name,
        "dimension_type": dim.Type,
        "value": aicore.r(value, 6) if value is not None else None,
        "text": drawing.dimension_text(dim),
    }
    try:
        view = dim.References2D[0][0]
        entry["view"] = view.Name
        measures = []
        for _v, subs in dim.References2D:
            # (one name, or a list of them: FreeCAD gives either, the window a list)
            for sub in [subs] if isinstance(subs, str) else list(subs):
                info = drawing.edge_info(view, sub)
                measures.append(aicore.element_text(info) if info else sub)
        entry["measures"] = measures
        entry["at"] = [aicore.r(v, 2) for v in _item_place(dim)]
    except Exception:
        pass
    return entry


def _annotation_row(obj):
    """What stands on the sheet, without what its kind and id say already."""
    row = _annotation_facts(obj)
    if row.get("kind") not in (None, "other"):
        row.pop("type", None)
    if row.get("label") == row["id"]:
        row.pop("label")
    return row


def _annotation_facts(obj):
    from ... import drawing, drawing_annot, drawing_tools, flatpattern_drawing

    entry = {"id": obj.Name, "label": obj.Label, "type": obj.TypeId.split("::")[-1]}
    if obj.TypeId == drawing.DIMENSION:
        entry.update(_dimension_row(obj))
        entry["kind"] = "dimension"
        return entry
    if obj.TypeId == drawing.BALLOON:
        origin, spot = drawing.balloon_page_points(obj)
        entry.update(
            {
                "kind": "balloon",
                "number": str(obj.Text),
                "view": obj.SourceView.Name if obj.SourceView is not None else None,
                "at": [aicore.r(spot[0], 2), aicore.r(spot[1], 2)],
                "points_at": [aicore.r(origin[0], 2), aicore.r(origin[1], 2)],
            }
        )
        return entry
    if drawing_annot.is_annotation(obj):
        data = drawing_annot.annotation_data(obj)
        entry["kind"] = data.get("kind")
        entry["text"] = drawing_annot.describe(obj)
        entry["view"] = data.get("view") or None
        if data.get("kind") == "ordinate":
            entry["axis"] = data.get("axis")
            entry["value"] = aicore.r(drawing_annot.ordinate_value(obj) or 0.0, 4)
        return entry
    if drawing_tools._is_table(obj):
        # (a hole table and a revision table said "parts_list" too, until 2026-12-22)
        entry["kind"] = {
            flatpattern_drawing.TYPE: "bend_table",
            "HoleTable": "hole_table",
            "RevisionTable": "revision_table",
        }.get(drawing.kind(obj), "parts_list")
        rows = [
            {k: v for k, v in row.items() if k not in ("members",)}
            for row in drawing.table_rows(obj)
        ]
        entry["rows"] = rows
        return entry
    if obj.TypeId == drawing.ANNOTATION:
        entry["kind"] = (
            "bend_note" if drawing.kind(obj) == flatpattern_drawing.NOTE_TYPE else "text"
        )
        entry["text"] = "\n".join(map(drawing.core.said_line, obj.Text))
        entry["at"] = [aicore.r(drawing._value(obj.X), 2), aicore.r(drawing._value(obj.Y), 2)]
        return entry
    entry["kind"] = drawing.kind(obj) or "other"
    return entry


def _sheet_row(page, edges, only=None):
    from ... import drawing, drawing_sheets

    views = [
        _view_row(v, edges and (only is None or v.Name == only), named=v.Name == only)
        for v in drawing.all_views(page)
    ]
    for view in views[1:]:
        if view["shows"] == views[0]["shows"] and len(view["shows"]) > 1:
            view["shows"] = "as %s" % views[0]["id"]
    row = {
        "id": page.Name,
        "label": page.Label,
        "sheet_name": drawing_sheets.sheet_name(page),
        "standard": drawing.standard_of(page),
        "sheet": drawing.sheet_of(page),
        "units": drawing.units_of(page),
        "sheet_size_mm": list(_sheet(page)),
        "title_block": drawing.title(page),
        "views": views,
        "annotations": [_annotation_row(o) for o in drawing.annotations(page)],
    }
    return row


def sheet_picture(page, width=1200):
    """A PNG (bytes) of one sheet, drawn from its DXF (drawing_picture.py)."""
    from ... import drawing, drawing_core
    from .. import drawing_picture

    folder = tempfile.mkdtemp(prefix="fission180-picture-")
    path = os.path.join(folder, "sheet.dxf")
    try:
        drawing.export_dxf(page, path, "mm")
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
    finally:
        try:
            os.remove(path)
            os.rmdir(folder)
        except OSError:
            pass
    entities = drawing_core.read_dxf_entities(text)
    from ... import drawing_pdf_export, drawing_pdf_font

    font, _why = drawing_pdf_font.load(drawing_pdf_export.font_path())
    return drawing_picture.render(entities, _sheet(page), width, font)


def _faults(sheets):
    """get_drawing's "to_correct" (what lies over what, or outside the frame) and
    "sizes_not_given" (drawing_check.py)."""
    from ... import drawing, drawing_check, drawing_rounds, drawing_sheets

    row = {}
    try:
        found = []
        for sheet in sheets:
            before = "%s: " % drawing_sheets.sheet_name(sheet) if len(sheets) > 1 else ""
            found += [before + p["text"] for p in drawing_check.problems(sheet)]
            for view in drawing.all_views(sheet):
                if drawing_rounds.false_circles(view):
                    found.append(
                        "%s%s shows a round circle where the part's outline is wavy (FreeCAD draws it so): do "
                        "not make it by this view; send a STEP file along" % (before, view.Label)
                    )
        if found:
            row["to_correct"] = found[:12]
        missing = drawing_check.missing_sizes(sheets)
        if missing:
            row["sizes_not_given"] = missing[:20]
    except Exception as exc:
        warn("AI drawing check: %s" % exc)
    return row


@action("get_drawing")
def get_drawing(ctx, args):
    from ... import drawing, drawing_sheets

    doc = ctx.need_doc()
    _fresh(doc)
    only = _view(ctx, args["view"]).Name if args.get("view") else None
    if args.get("drawing") or only:
        chosen = _page(ctx, args.get("drawing") or only)
        mains = [drawing_sheets.main_page(chosen)]
    else:
        chosen = None
        mains = drawing.drawings(doc) or _pages(doc)
    out = []
    for main in mains:
        sheets = drawing_sheets.sheets(main)
        if chosen is not None and drawing_sheets.is_sheet_page(chosen):
            sheets = [chosen]
        first = _sheet_row(sheets[0], args.get("edges"), only)
        row = dict(first)
        row["id"] = main.Name
        row["label"] = main.Label
        row["sheets"] = [
            {"id": s.Name, "name": drawing_sheets.sheet_name(s)}
            for s in drawing_sheets.sheets(main)
        ]
        contents = drawing._get(main, "Fission180Contents", "")
        if contents:
            row["contents"] = contents
        board = drawing._get(main, "Fission180Storyboard", "")
        if board:
            row["storyboard"] = board
        row.update(_faults(sheets))
        if len(sheets) > 1:
            row["more_sheets"] = [_sheet_row(s, args.get("edges"), only) for s in sheets[1:]]
        out.append(row)
    data = {"drawings": out}
    if out:
        data["kept"] = _kept_note(ctx, doc, False).strip()
    if not (args.get("picture") or args.get("picture_only")):
        return json_result(data, compact=True)
    page = chosen or mains[-1]
    try:
        png = sheet_picture(page, int(args.get("width", 1200)))
    except Exception as exc:
        warn("AI drawing picture: %s" % exc)
        raise UserError("The sheet could not be drawn: %s" % exc)
    text = "A picture of %s (%s %s, %d px wide), drawn from its DXF.\n" % (
        page.Label,
        drawing.standard_of(page),
        drawing.sheet_of(page),
        int(args.get("width", 1200)),
    )
    if args.get("picture_only"):
        return bridge_core.result(text.strip(), base64.b64encode(png).decode("ascii"))
    body = json_result(data, compact=True)["text"]
    return bridge_core.result(text + body, base64.b64encode(png).decode("ascii"))


# -- EXPORT ----------------------------------------------------------------------------------------
@action("export_drawing")
def export_drawing(ctx, args):
    from ... import drawing, drawing_export, drawing_sheets

    page = _page(ctx, args.get("drawing"))
    path = ctx.full_path(args["path"])
    fmt = args["format"]
    sheets = args.get("sheets") or ("all" if fmt == "pdf" else "current")
    which = page if sheets == "current" else "all"
    targets = [path]
    if fmt in ("dxf", "dwg"):
        targets = [t for _s, t in drawing_sheets.dxf_paths(page, path, which)]
    for target in targets:
        from .document_actions import _check_overwrite

        _check_overwrite(ctx, target)
    _fresh(page.Document)
    try:
        if fmt == "pdf":
            written = drawing_sheets.export_pdf(page, path, which)
            written = [written] if isinstance(written, str) else written
        elif fmt == "dxf":
            written = drawing_sheets.export_dxf(page, path, which)
        elif fmt == "dwg":
            if drawing_export.dwg_converter() is None:
                raise UserError(
                    "Not written: a DWG file can only be made by a DWG converter program and "
                    "none is installed on this computer (LibreDWG's dxf2dwg, the ODA File "
                    "Converter or QCAD; FreeCAD's Preferences > Import-Export > DWG names its "
                    "place). Export format dxf instead: AutoCAD and every other DWG program "
                    "open it; or ask the person to install one of the three."
                )
            written = drawing_export.export_dwg(page, path, which)
        else:
            table = _csv_table(ctx, page, args.get("table"))
            written = [drawing_export.export_csv(table, path)]
            rows = len(drawing_export.table_cells(table)) - 1
            return bridge_core.result(
                "Exported %s (%s, %d rows) to %s." % (table.Label, page.Label, rows, written[0])
            )
    except drawing.DrawingError as exc:
        raise UserError(str(exc))
    written = [w for w in (written or []) if w] or [path]
    from .document_actions import export_losses

    plain = ""
    if fmt == "pdf" and not ctx.host.gui:
        from ... import drawing_pdf_plain

        plain = drawing_pdf_plain.notes(drawing_sheets.sheets(page) if which == "all" else [page])
    names = os.path.basename(str(written[0])) if len(written) == 1 else "%d files" % len(written)
    lost = export_losses(
        page.Document,
        page,
        "drawing_" + ("dxf" if fmt == "dwg" else fmt),
        names,
        which="current" if (fmt != "pdf" and sheets == "current") else "all",
    )
    return bridge_core.result(
        "Exported %s to %s.%s%s%s%s"
        % (
            page.Label,
            ", ".join(map(str, written)),
            plain,
            _before_sending(page, which),
            lost,
            _kept_note(ctx, page.Document, False),
        )
    )


def _before_sending(page, which):
    """What is wrong with the sheets just exported, and the sizes they do not give."""
    from ... import drawing_sheets

    sheets = drawing_sheets.sheets(page) if which == "all" else [page]
    row = _faults(sheets)
    text = ""
    if row.get("to_correct"):
        text += " Before you send it: %s." % "; ".join(row["to_correct"][:6])
    if row.get("sizes_not_given"):
        names = row["sizes_not_given"]
        more = " and %d more" % (len(names) - 10) if len(names) > 10 else ""
        text += " No dimension or note gives %s%s." % (", ".join(names[:10]), more)
    return text


def _csv_table(ctx, page, ident):
    from ... import drawing, drawing_export

    tables = drawing_export.tables(page)
    if ident:
        obj = ctx.resolve(ident, "table")
        if not drawing_export.is_table(obj):
            raise UserError(
                "%r is not a table (a parts list, bend, hole or revision table)." % ident
            )
        return obj
    if not tables:
        raise UserError(
            "%s has no table: make the parts list first (add_drawing_annotation kind "
            "parts_list) or a bend table." % page.Label
        )
    for table, _caption in tables:
        if drawing.kind(table) == "PartsList":
            return table
    return tables[0][0]
