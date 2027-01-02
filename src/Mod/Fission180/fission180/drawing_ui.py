# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's DRAWING workspace in Fission 180: the commands, their dialogs and the mouse on
the sheet (the drawing logic is in drawing.py, the maths in drawing_core.py).

A drawing opens in its own tab (TechDraw's page view). While that tab is the active one
the ribbon shows only the contextual DRAWING tab, like Fusion's Drawing workspace, and
the design's timeline and navigation bar step aside. Clicks on the sheet go to the
command that is open (PageInput): placing a view, drawing a section line, picking edges
for a dimension... With no command open, a double-click edits a view or the title block,
D starts a dimension and Del deletes what is selected.
"""

import math
import os
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import (
    commands,
    doc_opened,
    drawing,
    drawing_cut,
    drawing_drawn,
    drawing_exploded,
    drawing_late,
    drawing_settings,
    drawing_tools,
    log,
    os_files,
    sheet_letters,
    taskui,
    ui_icon_path,
    warn,
)
from . import drawing_core as core
from .compat import QtCore, QtGui, QtWidgets
from .number_box import NumberBox
from . import typed_number
from .i18n import tjoin, tr, trn

PAGE_VIEW = "TechDrawGui::MDIViewPage"
MOUSE_PICK_PIXELS = 8  # how near (screen pixels) a click must be to an edge to pick it
PICK_PIXELS = MOUSE_PICK_PIXELS  # (more on VR's big screen, where a laser clicks: vr_home.Screen._suit)
STATE = {
    "input": None,
    "mode": False,
    "connected": False,
    "observer": None,
    "timeline": False,
    "navbar": False,
}
# How an exported file is opened (a scenario swaps this to record instead of opening).
OPENER = {"open": lambda path: QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))}
SHADED_FACE = (0.82, 0.86, 0.9)
# Section hatching drawn like the edges. FreeCAD's default hatch colour is green with no
# opacity (0x00FF0000), so its hatching never showed on the sheet nor in the PDF.
HATCH_COLOR = (0.13, 0.145, 0.16, 1.0)
OVERLAY_KEY = 0x5F0E  # QGraphicsItem data key (and value) marking Fission 180's preview items
OVERLAY_COLOR = "#ff8a1c"


_LATER = []  # what _later has still to do: (when, the work)


def _later(fn, *args, ms=0):
    def run():
        if entry not in _LATER:
            return  # (run_due was first)
        _LATER.remove(entry)
        try:
            fn(*args)
        except Exception as exc:
            warn("drawing: %s" % exc)

    entry = time.monotonic() + ms / 1000.0, run
    _LATER.append(entry)
    QtCore.QTimer.singleShot(ms, run)


def run_due():
    """For who waits for a sheet in the middle of an AI call, which holds back all timers (ai/alive.py)."""
    now = time.monotonic()
    for entry in sorted((e for e in _LATER if e[0] <= now), key=lambda e: e[0]):
        entry[1]()


# ------------------------------------------------------------------ the page's tab
def _area():
    try:
        return Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    except Exception:
        return None


def active_page():
    """The drawing whose tab is the active one, or None."""
    area = _area()
    sub = area.activeSubWindow() if area is not None else None
    return page_of_window(sub)


def _is_hidden_copy(doc):
    """True for a copy derive._Copy opened hidden (derive_core.copy_name)."""
    return os.path.basename(doc.FileName or "").startswith(".fission180-")


def page_of_window(sub):
    """The drawing shown in an MDI sub-window (TechDraw names the tab after the page)."""
    try:
        if sub is None or sub.widget() is None:
            return None
        if sub.widget().metaObject().className() != PAGE_VIEW:
            return None
        title = sub.windowTitle().replace("[*]", "").strip()
    except RuntimeError:
        return None
    docs = [App.ActiveDocument] if App.ActiveDocument is not None else []
    docs += [d for d in App.listDocuments().values() if d not in docs]
    for doc in docs:
        # (a hidden copy being read holds the same drawing, but has no tab: taken for the page
        # in front, it ended the dialog open on the real one)
        if _is_hidden_copy(doc):
            continue
        for page in drawing.all_pages(doc):
            if page.Label == title:
                return page
    try:
        view = Gui.activeView()
        if view is not None and hasattr(view, "getPage"):
            page = view.getPage()
            if drawing.alive(page):
                return page
    except Exception:
        pass
    return None


def close_tab(page):
    """Close a drawing's tab (before the drawing is deleted: a page removed with undo kept
    keeps its tab open). Outside the delete's undo step, so that Undo brings the drawing
    back closed instead of reopening its tab before its sheet is back."""
    try:
        if page.ViewObject is not None and page.ViewObject.Visibility:
            page.ViewObject.hide()
    except Exception as exc:
        log("tab of %s not closed: %s" % (getattr(page, "Label", "?"), exc))


def active_tab():
    """The active tab (MDI sub-window), to come back to after a drawing is deleted."""
    area = _area()
    return area.activeSubWindow() if area is not None else None


def restore_tab(sub):
    """Make `sub` the active tab again if it still exists (FreeCAD brought another tab to
    the front when a drawing's tab closed, even one in the background)."""
    area = _area()
    if area is None or sub is None:
        return
    try:
        if any(s is sub or s == sub for s in area.subWindowList()) and (
            area.activeSubWindow() is not sub
        ):
            area.setActiveSubWindow(sub)
            _later(sync_mode, ms=0)
    except RuntimeError:
        pass  # (it was the deleted drawing's own tab)


def page_widget():
    """TechDraw's graphics view of the active drawing tab."""
    area = _area()
    sub = area.activeSubWindow() if area is not None else None
    if sub is None or sub.widget() is None:
        return None
    if sub.widget().metaObject().className() != PAGE_VIEW:
        return None
    for child in sub.findChildren(QtWidgets.QGraphicsView):
        return child
    return None


_IN_SIGHT = "fission180_in_sight"  # (a mark on the sheet's view: gone with its tab)


def _keep_middle(gv):
    """When the sheet's view changes its size (the DRAWING ribbon comes, the window grows), its
    middle stays where it is. TechDraw holds the point under the pointer, and with the pointer
    over the view a drawing just opened slid out of the window: a corner of the sheet at the
    pointer, the rest outside. (The wheel still zooms at the pointer: that is the other anchor.)"""
    try:
        gv.setResizeAnchor(QtWidgets.QGraphicsView.AnchorViewCenter)
    except (AttributeError, RuntimeError):
        pass


def _bring_in_sight(gv):
    """The whole sheet, once, in a view that is new: TechDraw fits it before its tab has its
    size. Later the zoom is the user's own (another tab and back changes nothing)."""
    try:
        _keep_middle(gv)
        if gv.property(_IN_SIGHT):
            return
        gv.setProperty(_IN_SIGHT, True)
    except (AttributeError, RuntimeError):
        return
    _later(_fit_sheet, gv, ms=0)  # (after the ribbon and the sheet bar have taken their room)


def _fit_sheet(gv):
    """As Fit (F6) does in a drawing."""
    try:
        rect = gv.scene().itemsBoundingRect()
        if rect.width() > 0 and rect.height() > 0:
            gv.fitInView(rect, QtCore.Qt.KeepAspectRatio)
    except (AttributeError, RuntimeError):
        pass  # the tab was closed meanwhile


def _rez(gv, page):
    """Scene units per millimetre (TechDraw draws at 10 units per mm by default)."""
    try:
        width = float(page.Template.Width)
        rect = gv.scene().sceneRect()
        if width > 0 and rect.width() > 0:
            return rect.width() / (3.0 * width)
    except Exception:
        pass
    return 10.0


def to_page(gv, page, pos):
    """Widget (viewport) pixel -> page millimetres (y up)."""
    r = _rez(gv, page)
    sp = gv.mapToScene(QtCore.QPoint(int(pos.x()), int(pos.y())))
    return sp.x() / r, -sp.y() / r


def to_widget(gv, page, point):
    """Page millimetres -> viewport pixel."""
    r = _rez(gv, page)
    return gv.mapFromScene(QtCore.QPointF(point[0] * r, -point[1] * r))


def mm_per_pixel(gv, page):
    try:
        zoom = gv.transform().m11()
        return 1.0 / (_rez(gv, page) * zoom) if zoom > 0 else 0.5
    except Exception:
        return 0.5


def load_techdraw():
    """TechDraw's GUI module (its page view and view providers), without switching to
    FreeCAD's TechDraw workbench."""
    try:
        import TechDrawGui  # noqa: F401

        from . import i18n_freecad

        i18n_freecad.keep_safely()  # (it brought its own German names for a page and its views)
        return True
    except Exception as exc:
        warn("TechDraw could not be loaded: %s" % exc)
        return False


def open_drawing(page):
    """Show a drawing in its tab (opening it if it was closed)."""
    load_techdraw()
    gdoc = None
    try:
        gdoc = Gui.getDocument(page.Document.Name)
        saved = not gdoc.Modified
    except Exception:
        saved = False
    try:
        if not _bring_forward(page):
            page.ViewObject.show()
        log("drawing %s shown (active: %s)" % (page.Label, getattr(active_page(), "Label", None)))
    except Exception as exc:
        warn("could not open %s: %s" % (page.Label, exc))
        return
    _keep_middle(page_widget())
    if saved:
        # TechDraw opens a tab by setting the page's Visibility, which marked a saved design
        # as changed (Fusion: looking at a drawing changes nothing)
        _not_modified(gdoc)
        _later(_not_modified, gdoc, ms=0)
    _later(sync_mode, ms=50)


def _bring_forward(page):
    """The sheet's tab is there: it comes to the front as with a click on it. (ViewProviderPage.show builds the picture of
    all its views once more: seconds with a big design.)"""
    try:
        views = Gui.getDocument(page.Document.Name).mdiViewsOfType(PAGE_VIEW)
        if not any(drawing.same(view.getPage(), page) for view in views):
            return False
        tabs = drawing_late._tabs(page)  # (by its title: another design's sheet can have the same)
        if len(tabs) != 1 or tabs[0][1] is None or not tabs[0][1].isVisible():
            return False
        _area().setActiveSubWindow(tabs[0][1])
        return True
    except Exception as exc:
        log("tab of %s: %s" % (page.Label, exc))
        return False


def _not_modified(gdoc):
    try:
        gdoc.Modified = False
    except Exception:
        pass


def show_design(doc=None):
    """Back to the design's 3D view tab (Fusion: the design's own tab)."""
    doc = doc or App.ActiveDocument
    area = _area()
    if area is None or doc is None:
        return False
    sub = _design_tab(area, doc)
    if sub is None:
        return False
    area.setActiveSubWindow(sub)
    try:
        sub.widget().setFocus()  # (the keys go to the design, no longer to the sheet)
    except RuntimeError:
        pass
    _later(sync_mode, ms=50)
    return True


def _design_tab(area, doc):
    """The tab of one of the design's own 3D views (the view used last, when it has several),
    or None. Found through the views, never by the tab's title: "Wheel 2" begins like "Wheel",
    and two designs can have one name."""
    try:
        gdoc = Gui.getDocument(doc.Name)
        views = list(gdoc.mdiViewsOfType("Gui::View3DInventor"))
        inside = [view.graphicsView() for view in views]
        # (ActiveView can be a drawing's page, which has no graphicsView of this kind)
        last = getattr(gdoc.ActiveView, "graphicsView", None)
        if last is not None:
            inside.insert(0, last())
    except Exception as exc:
        warn("the tab of %s: %s" % (doc.Label, exc))
        return None
    tabs = [
        sub
        for sub in area.subWindowList()
        if sub.widget() is not None
        and sub.widget().metaObject().className() == "Gui::View3DInventor"
    ]
    for view in inside:
        for sub in tabs:
            if view is not None and sub.isAncestorOf(view):
                return sub
    return None


def _click_focus_only(gv):
    """A drawing's tab takes the keyboard only when clicked. When the widget that has the
    keyboard disappears (a timeline step being rebuilt), Qt hands the keyboard to the next
    widget that takes it from Tab, and a drawing's tab that took it came to the front
    (double-clicking a step in the timeline switched to the drawing)."""
    widget = gv
    while widget is not None and not isinstance(widget, QtWidgets.QMdiSubWindow):
        widget = widget.parentWidget()
    if widget is None:
        return
    for child in [widget] + widget.findChildren(QtWidgets.QWidget):
        if child.focusPolicy() & QtCore.Qt.TabFocus:
            child.setFocusPolicy(QtCore.Qt.ClickFocus)


# ------------------------------------------------------------------ drawing mode
def enable():
    """Called when the Fission 180 interface turns on."""
    sheet_letters.start()
    area = _area()
    if area is not None and not STATE["connected"]:
        area.subWindowActivated.connect(_window_changed)
        STATE["connected"] = True
    if STATE["observer"] is None:
        STATE["observer"] = _Observer()
        App.addDocumentObserver(STATE["observer"])
        drawing_late.begin()
        doc_opened.on_opened(drawing_late.opened)
        drawing_drawn._watch()
        STATE["late"] = drawing_late.Observer()
        App.addDocumentObserver(STATE["late"])
    _DocWatch.ensure()  # (a design closing with a drawing tab open: _leave_sheets)
    if STATE["input"] is None:
        STATE["input"] = PageInput()
    _later(sync_mode, ms=0)


def disable():
    area = _area()
    if area is not None and STATE["connected"]:
        try:
            area.subWindowActivated.disconnect(_window_changed)
        except Exception:
            pass
        STATE["connected"] = False
    if STATE["observer"] is not None:
        try:
            App.removeDocumentObserver(STATE["observer"])
            App.removeDocumentObserver(STATE["late"])
        except Exception:
            pass
        STATE["observer"] = None
    if STATE["input"] is not None:
        STATE["input"].detach()
    _set_mode(False)


def _window_changed(sub=None):
    if sub is None:
        return  # the keyboard went to a panel outside the tabs: the tab stays active
    _later(sync_mode, ms=0)


def sync_mode():
    """Drawing tab active -> DRAWING ribbon; otherwise back to the design's tabs."""
    page = active_page()
    gv = page_widget() if page is not None else None
    if gv is not None:
        try:
            _click_focus_only(gv)
        except RuntimeError:
            pass
    if STATE["input"] is not None:
        if gv is not None:
            STATE["input"].attach(gv, page)
        else:
            STATE["input"].detach()
    if page is not None:
        try:
            from . import drawing_sheets_ui

            drawing_sheets_ui.ensure_bar(page)
        except Exception as exc:
            warn("sheet bar: %s" % exc)
    if gv is not None:
        _bring_in_sight(gv)
    if page is not None:
        drawing_late.needed(page)  # (it was behind the design while that changed)
    current = taskui.current()
    if isinstance(current, DrawingPanel) and (page is None or not drawing.same(current.page, page)):
        current.finish()  # another tab: the drawing command ends, like Fusion's
    _set_mode(page is not None)


def is_on():
    return STATE["mode"]


def _set_mode(on):
    from . import shell

    ribbon = shell.ribbon()
    if ribbon is not None and hasattr(ribbon, "set_drawing_mode"):
        try:
            ribbon.set_drawing_mode(on)
        except Exception as exc:
            warn("drawing ribbon: %s" % exc)
    changed, STATE["mode"] = on != STATE["mode"], on
    from . import workspace_switch

    if on or changed:  # (E on a sheet opened Extrude on the part behind it)
        workspace_switch.hold_design_keys("drawing", on)
    if not changed:
        return
    try:
        from . import navbar_ui, timeline_ui

        # Fusion's Drawing workspace has no timeline (timeline_ui.hold: with Home's, one rule)
        timeline_ui.hold("drawing", on)
        if on:
            navbar_ui.hide()  # the design's orbit / look-at bar
            STATE["navbar"] = True
        else:
            if STATE["navbar"] and shell.is_on():
                navbar_ui.show()
            STATE["navbar"] = False
    except Exception as exc:
        warn("drawing mode: %s" % exc)
    log("drawing mode %s" % ("on" if on else "off"))


class _Observer:
    """After the design was recomputed, keep each drawing's title block, parts list and
    centre marks in step; after a view moved, keep projected views lined up with their
    parent (never inside the recompute or the change itself)."""

    def __init__(self):
        self.pending = set()
        self.moved = {}  # doc name -> names of components moved since the last redraw
        self.titles = []  # [(a sheet's window, its title)] while the design gets another name

    def slotBeforeChangeDocument(self, doc, prop):
        """A design that gets another name (its first Save, Save As) names all its tabs after it, the sheets' too. A sheet's tab
        is known by the sheet's name, so it keeps that."""
        try:
            if prop == "Label":
                labels, area = {page.Label for page in drawing.all_pages(doc)}, _area()
                windows = [sub.widget() for sub in area.subWindowList()] if area is not None and labels else []
                windows += QtWidgets.QApplication.topLevelWidgets() if labels else []
                self.titles = [(one, one.windowTitle()) for one in windows if one is not None and one.metaObject().className() == PAGE_VIEW
                               and one.windowTitle().replace("[*]", "").strip() in labels]
        except Exception as exc:
            log("the names of the sheets' tabs: %s" % exc)

    def slotRelabelDocument(self, _doc):
        for window, title in self.titles:
            try:
                window.setWindowTitle(title)
            except RuntimeError:
                pass  # (closed)
        self.titles = []

    def slotRecomputedDocument(self, doc):
        try:
            if drawing.drawings(doc):
                _later(refresh_drawings, doc.Name, ms=30)
        except Exception:
            pass

    def slotUndoDocument(self, doc):
        # (an Undo that needs no rebuild, undo_fast, recomputes nothing: the drawings still
        # follow what it put back, a component's place among it)
        self.slotRecomputedDocument(doc)

    def slotRedoDocument(self, doc):
        self.slotRecomputedDocument(doc)

    def slotDeletedDocument(self, doc):
        # (after FreeCAD's own handling: its drawing tabs are closed, not yet deleted)
        _drop_closed_tabs()

    def slotDeletedObject(self, obj):
        try:
            if drawing.is_page(obj):
                # Undo took a sheet away while its tab showed: close that tab
                from . import drawing_sheets_ui

                _later(drawing_sheets_ui.close_orphans, ms=50)
        except Exception:
            pass

    slotChangedObjectProperties = ("Placement", "Label", "X", "Y")

    def slotChangedObject(self, obj, prop):
        try:
            if prop == "Placement" and obj.TypeId == "App::Part":
                # a component moved (Drive Joints, a joint, a drag, Move): the views that
                # show its bodies are drawn again (bug hunt 2026-12-18: the drawing kept
                # the old pose, also in the exported PDF / DXF)
                self._component_moved(obj)
                return
            if prop == "Label" and drawing.is_page(obj) and drawing.kind(obj) == drawing.TYPE:
                # a renamed drawing: its further sheets' tab titles follow
                _later(_relabel_sheets, obj.Document.Name, obj.Name, ms=0)
                return
            if prop not in ("X", "Y"):
                return
            if not (drawing.is_view(obj) or drawing.kind(obj) == "DrawingAnnotation"):
                return
            name = obj.Document.Name
            if name in self.pending:
                return
            self.pending.add(name)
            _later(self._align, name, ms=20)
        except Exception:
            pass

    def _component_moved(self, part):
        doc = part.Document
        if not drawing.all_pages(doc):
            return
        self.moved.setdefault(doc.Name, set()).add(part.Name)
        if len(self.moved[doc.Name]) == 1:
            _later(self._redraw_moved, doc.Name, ms=50)

    def _redraw_moved(self, doc_name):
        names = self.moved.pop(doc_name, set())
        doc = App.listDocuments().get(doc_name)
        if doc is None or not names:
            return
        if getattr(doc, "Transacting", False) or getattr(doc, "Recomputing", False):
            self.moved[doc_name] = names
            _later(self._redraw_moved, doc_name, ms=50)
            return
        holders = [doc.getObject(n) for n in names]
        views = drawing.views_inside(doc, [o for o in holders if o is not None])
        views = [v for v in views if not drawing_late.put_off(drawing.page_of(v), [v.Name])]
        if not views:
            return
        from . import drawing_track  # the dimensions on them land on the moved edges

        drawing_track.prepare_views(views)
        drawing_exploded.STALE.update((doc_name, v.Name) for v in views)
        recompute_stale(doc_name)
        _later(refresh_drawings, doc_name, ms=30)  # centre marks, dimensions, breakouts

    def _align(self, doc_name):
        from . import drawing_annot

        self.pending.discard(doc_name)
        doc = App.listDocuments().get(doc_name)
        if doc is None or getattr(doc, "Transacting", False):
            return
        for page in drawing.all_pages(doc):
            drawing.keep_aligned(page)
            drawing_annot.follow(page)


def _relabel_sheets(doc_name, page_name):
    from . import drawing_sheets

    doc = App.listDocuments().get(doc_name)
    page = doc.getObject(page_name) if doc is not None else None
    if drawing.alive(page) and not getattr(doc, "Transacting", False):
        drawing_sheets.relabel(page)


LATE_REFRESH_MS = 1500  # TechDraw draws a view's lines in a thread: look again after this
# doc name -> the number of the latest first look (refresh_drawings with again): the later
# looks of an earlier one (the second and third pass, the depth looks) are left out once a
# newer one has its own coming (a dragged view recomputes the design ten times a second)
_GENERATION = {}


def _current(doc_name, gen):
    """A later look of first look `gen` is still wanted (None: not one of those)."""
    return gen is None or _GENERATION.get(doc_name) == gen


def refresh_drawings(doc_name, again=True, gen=None):
    if not _current(doc_name, gen):
        return  # (a newer recompute's looks come after this one)
    doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
    if doc is None or getattr(doc, "Restoring", False):
        return
    for page in drawing.all_pages(doc):
        if drawing_late.waiting(page) and drawing_late.follows(page):
            drawing_late.needed(page)  # (which looks after all sheets in its turn)
            return
    with drawing_late.mark_kept(doc):
        _refresh_drawings(doc, again, gen)


def _refresh_drawings(doc, again, gen):
    doc_name = doc.Name
    pages = [page for page in drawing.all_pages(doc) if not drawing_late.put_off(page, changed=again)]
    if not pages:
        return  # (nobody sees them)
    if again:
        drawing_drawn.new_change(v for page in pages for v in drawing.all_views(page))
        # a big view's lines can come later than this first look: annotations, marks
        # and extensions that follow edges look once more (it changes only what moved):
        # as soon as TechDraw has drawn the views, and once more after a fixed time
        gen = _GENERATION[doc_name] = _GENERATION.get(doc_name, 0) + 1
        _later(_refresh_when_drawn, doc_name, 0, gen, ms=100)
        _later(_look_late, doc_name, gen, ms=LATE_REFRESH_MS)
    else:
        _later(_watch_depth, doc_name, 0, gen, ms=DEPTH_WATCH_MS[0])
    for page in pages:
        if again and drawing_late.being_drawn(page) and _at_work(doc):
            continue  # (its lines are the old ones still: the look when they are there)
        if not again:  # (the looks once TechDraw has drawn the views, not the first one)
            try:
                from . import drawing_track  # dimensions back on the edges they measure

                drawing_track.follow_page(page)
            except Exception as exc:
                warn("drawing %s: %s" % (getattr(page, "Label", page), exc))
        try:
            drawing.refresh(page)
            drawing.keep_aligned(page)
        except Exception as exc:
            warn("drawing %s: %s" % (page.Label, exc))
        try:
            apply_view_looks(page)
        except Exception as exc:
            import traceback

            log("drawing looks failed:\n%s" % traceback.format_exc())
            warn("drawing looks: %s" % exc)
    if not again:
        from . import drawing_track

        drawing_track.tell_hidden(doc_name)  # (dimensions whose edges are gone)
        _all_drawn(doc_name, last=True)
    if any(d == doc_name for d, _n in drawing_exploded.STALE):
        recompute_stale(doc_name)
    elif not again and _at_work(doc) and _more_looks(doc_name, gen):
        _later(_refresh_when_drawn, doc_name, 0, gen, ms=100)  # (this look had some drawn again)


MOST_LOOKS = 6
_LOOKS = {}  # design -> [which first look, further looks since]


def _more_looks(doc_name, gen):
    """A look that has a view drawn again is followed by one at what came of it, a few times at most."""
    if _LOOKS.get(doc_name, [None])[0] != gen:
        _LOOKS[doc_name] = [gen, 0]
    _LOOKS[doc_name][1] += 1
    return _LOOKS[doc_name][1] <= MOST_LOOKS


def _all_drawn(doc_name, last=False):
    """The sheets are right, unless some of their views are drawn once more."""
    doc = App.getDocument(doc_name)
    busy = _at_work(doc) or any(d == doc_name for d, _n in drawing_exploded.STALE)
    for page in drawing.all_pages(doc):
        drawing_late.looked_after(page, busy, last)


def hlr_busy():
    """TechDraw is drawing a view right now (it removes hidden lines in a thread of Qt's
    pool). A view asked to recompute meanwhile does nothing and keeps its old lines."""
    try:
        return QtCore.QThreadPool.globalInstance().activeThreadCount() > 0
    except Exception:
        return False


def _at_work(doc):
    """The design computes, or lines of its drawings are still to come."""
    if getattr(doc, "Recomputing", False) or drawing_late.asking(doc):
        return True
    return drawing_drawn.arriving(v for page in drawing.all_pages(doc) for v in drawing.all_views(page))


def _look_late(doc_name, gen):
    """While TechDraw still draws, the look that comes when it has done so is enough: its lines are the old ones."""
    if not hlr_busy():
        refresh_drawings(doc_name, False, gen)


def recompute_stale(doc_name, tries=0):
    """Draw again the views noted as stale (an exploded view whose storyboard changed, a
    view changed while TechDraw was still drawing it), once TechDraw is idle."""
    stale = sorted(n for d, n in drawing_exploded.STALE if d == doc_name)
    if not stale:
        return
    doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
    if doc is None:
        drawing_exploded.STALE.difference_update({(doc_name, n) for n in stale})
        return
    if _at_work(doc) and tries < 1200:
        STATE["stale_timer"] = True
        _later(recompute_stale, doc_name, tries + 1, ms=100)
        return
    STATE["stale_timer"] = False
    drawing_exploded.STALE.difference_update({(doc_name, n) for n in stale})
    asked = STATE.setdefault("redrawn", {}).setdefault(doc_name, set())
    for name in stale:
        view = doc.getObject(name)
        if not drawing.alive(view):
            continue
        if view.TypeId == drawing.DETAIL and drawing._get(view.BaseView, "Name", "") in stale:
            if drawing.is_section(view.BaseView):
                drawing_drawn.not_yet(view)  # (TechDraw draws it itself when it has cut the section)
                continue
        try:
            asked.add(name)
            view.touch()
            view.recompute()
            view.purgeTouched()  # (else the next change of the design draws it once more)
        except Exception as exc:
            warn("view %s not drawn again: %s" % (name, exc))
    for page in drawing.all_pages(doc):
        try:
            apply_view_looks(page)
        except Exception as exc:
            log("drawing looks: %s" % exc)
    _later(_follow_when_drawn, doc_name, ms=100)


def _follow_when_drawn(doc_name, tries=0):
    """Once TechDraw has drawn the views recompute_stale asked for (a moved component, an
    exploded view's new storyboard): the balloons' arrows go onto their parts' new lines."""
    doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
    if doc is None:
        return
    busy = _at_work(doc)
    _note_wait(doc_name, busy)
    if busy and tries < 1200:
        _later(_follow_when_drawn, doc_name, tries + 1, ms=100)
        return
    drawn = [doc.getObject(name) for name in STATE.get("redrawn", {}).get(doc_name, ())]
    if _redraw_dropped(doc):
        recompute_stale(doc_name)  # (it follows again once those are drawn)
        return
    for page in drawing.all_pages(doc):
        try:
            drawing.follow_placements(page)  # (what the views show now: drawn again)
            drawing.follow_balloons(page)
        except Exception as exc:
            warn("balloons of %s: %s" % (page.Label, exc))
    if any(drawing.alive(view) and (drawing.is_section(view) or view.TypeId == drawing.DETAIL) for view in drawn):
        refresh_drawings(doc_name, False, _GENERATION.get(doc_name))  # (what stands on them)
    else:
        _all_drawn(doc_name)


def _redraw_dropped(doc):
    """True when TechDraw did not draw a view recompute_stale asked for, which is noted as stale
    again. It draws a view in a thread and drops a recompute that comes while it still counts
    itself drawing, a moment after its thread has ended (an exploded view stayed with its old
    lines for good, now and then: units hunt, the real click)."""
    asked = STATE.get("redrawn", {}).pop(doc.Name, ())
    again = [view for view in map(doc.getObject, asked) if drawing.alive(view)]
    again = drawing_drawn.ask_again(again)
    if not again:
        return False
    drawing_exploded.STALE.update((doc.Name, view.Name) for view in again)
    log("drawing: %d view(s) drawn again (TechDraw had dropped it)" % len(again))
    return True


def _refresh_when_drawn(doc_name, tries=0, gen=None):
    """The second look of refresh_drawings, taken when TechDraw has finished drawing the
    views (it draws in a thread): a centre mark then follows its hole at once, however
    long the view took (it waited a fixed 1.5 s, too short for a big view and a visible
    lag on a small one). Stops waiting once a newer first look has its own waiting."""
    if not _current(doc_name, gen):
        return
    doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
    if doc is None:
        return
    busy = _at_work(doc)
    _note_wait(doc_name, busy)
    if busy and tries < 1200:
        _later(_refresh_when_drawn, doc_name, tries + 1, gen, ms=100)
        return
    refresh_drawings(doc_name, False, gen)


def _note_wait(doc_name, busy):
    """The sheet says what takes long while TechDraw works out a view (drawing_wait)."""
    from . import drawing_wait

    gv = getattr(STATE.get("input"), "gv", None)
    drawing_wait.look(doc_name, busy, gv.viewport() if gv is not None and _alive_widget(gv) else None)


DEPTH_WATCH_MS = (3000, 6000, 12000)  # a big section's lines can come later still


def _watch_depth(doc_name, step=0, gen=None):
    """A straight section switches off its deeper lines (Slice / Distance) and a cut
    hole's seam line once TechDraw has drawn it, however long that takes (a quick look:
    nothing happens when they are done). The looks of a newer first look take over."""
    if not _current(doc_name, gen):
        return
    doc = App.getDocument(doc_name) if doc_name in App.listDocuments() else None
    if doc is None or getattr(doc, "Restoring", False):
        return
    if _at_work(doc):  # (the lines are the old ones still)
        _later(_watch_depth, doc_name, step, gen, ms=500)
        return
    found = False
    try:
        for page in drawing.all_pages(doc):
            if drawing_late.put_off(page, changed=False):
                continue
            for view in drawing.all_views(page):
                kind = view.TypeId
                if kind == drawing.SECTION or kind in (drawing.COMPLEX, drawing.DETAIL):
                    found = True  # (a bent section and a detail of a section too)
                    drawing.refresh_depth(view)
    except Exception as exc:
        warn("section depth: %s" % exc)
    if any(d == doc_name for d, _n in drawing_exploded.STALE):
        recompute_stale(doc_name)  # (lines taken off a section show until it is drawn again)
    if found and step + 1 < len(DEPTH_WATCH_MS):
        _later(
            _watch_depth,
            doc_name,
            step + 1,
            gen,
            ms=DEPTH_WATCH_MS[step + 1] - DEPTH_WATCH_MS[step],
        )


def apply_view_looks(page):
    """What a view's style means for TechDraw's drawing of it (GUI only): Shaded fills
    the faces with one light colour (TechDraw has no shaded rendering); a section's
    hatching is drawn in the edges' colour."""
    try:
        drawing_settings.apply_looks(page)  # (the drawing's text height and line widths)
        from . import drawing_letters

        for view in drawing.all_views(page):
            drawing_letters.apply_look(view)
    except Exception as exc:
        log("looks of %s: %s" % (getattr(page, "Label", "?"), exc))
    for view in drawing.all_views(page):
        _view_look(view)


def _view_look(view):
    try:
        vo = getattr(view, "ViewObject", None)
        if vo is None or "FaceColor" not in vo.PropertiesList:
            return
        shaded = drawing.style_of(view).startswith("Shaded")
        want = 0 if shaded else 100
        if vo.FaceTransparency != want:
            vo.FaceTransparency = want
        # (compared as FreeCAD keeps a colour, 0-255 a channel: at 3 decimals a design opened
        # again looked "different", was set again and marked as changed)
        if shaded and not core.same_color(vo.FaceColor, SHADED_FACE):
            vo.FaceColor = SHADED_FACE
        if drawing.is_section(view):
            # (as wide as the hatching Fission 180 draws; TechDraw's 0.1 mm hardly prints)
            wide = drawing_cut.core_weight()
            if "WeightPattern" in vo.PropertiesList:
                if abs(float(drawing._value(vo.WeightPattern)) - wide) > 1e-6:
                    vo.WeightPattern = wide
            for prop in ("GeomHatchColor", "HatchColor"):
                if prop in vo.PropertiesList and not core.same_color(getattr(vo, prop), HATCH_COLOR):
                    setattr(vo, prop, HATCH_COLOR)
    except Exception as exc:
        # (a view TechDraw could not compute refuses its colours: the view itself
        # shows the problem; the next update tries again)
        log("look of %s not set: %s" % (getattr(view, "Label", "?"), exc))


def look_at_birth(view):
    """The looks of a view that has no lines yet. (TechDraw draws a view anew at each of these properties: a big
    assembly's new views held the window long after their lines were there.)"""
    try:
        page = drawing.page_of(view)
        if page is not None and not drawing.has_geometry(view):
            drawing_settings.apply_line_widths(view, drawing_settings.settings(page))
            _view_look(view)
    except Exception as exc:
        log("look of %s not set: %s" % (getattr(view, "Label", "?"), exc))


# ------------------------------------------------------------------ the mouse on the sheet
class PageInput(QtCore.QObject):
    """The sheet's mouse and keys: to the open drawing command, or the defaults (double-
    click edits, D dimension, Del delete, Esc clears)."""

    KEYS = (
        QtCore.Qt.Key_Escape,
        QtCore.Qt.Key_Return,
        QtCore.Qt.Key_Enter,
        QtCore.Qt.Key_Delete,
        QtCore.Qt.Key_D,
    )

    def __init__(self):
        super().__init__()
        self.gv = None
        self.page = None
        self.handler = None
        self.last = None  # last page point the mouse was at
        self.right = None  # drawing_menu_ui.RightClick, made with the first event
        self.close_watch = None  # _CloseWatch on the drawing's tab window

    def attach(self, gv, page):
        if self.gv is gv:
            self.page = page
            return
        self.detach()
        self.gv = gv
        self.page = page
        try:
            gv.viewport().setMouseTracking(True)
            gv.viewport().installEventFilter(self)
            gv.installEventFilter(self)
        except RuntimeError:
            self.gv = None
            return
        # Leave the sheet's widgets BEFORE they are deleted. Qt sends a deleted widget one
        # last event through its filters, and PySide reaching into the half-deleted widget
        # crashed the program when a drawing's tab was closed (Luca, 2026-10-16; scenario
        # drawing_close: a SIGSEGV in ~QGVPage -> sendThroughObjectEventFilters). The tab's
        # window gets its Close event first (x, Ctrl+W); closing the whole design is
        # announced to the Gui document observers before its views go (_DocWatch).
        window = _tab_window(gv)
        if window is not None:
            self.close_watch = _CloseWatch(self, window)
        _DocWatch.ensure()

    def detach(self):
        watch, self.close_watch = self.close_watch, None
        if watch is not None:
            watch.remove()
        if self.gv is not None:
            try:
                if _alive_widget(self.gv):
                    self.gv.viewport().removeEventFilter(self)
                    self.gv.removeEventFilter(self)
            except RuntimeError:
                pass
        self.gv = None

    def point(self, event):
        pos = event.position() if hasattr(event, "position") else event.pos()
        return to_page(self.gv, self.page, pos)

    def eventFilter(self, obj, event):
        try:
            return self._filter(obj, event)
        except Exception as exc:
            import traceback

            log("drawing input failed:\n%s" % traceback.format_exc())
            warn("drawing input: %s" % exc)
            return False

    def _filter(self, obj, event):
        if self.gv is None or self.page is None or not drawing.alive(self.page):
            return False
        kind = event.type()
        handler = self.handler
        viewport = self.gv.viewport()
        if obj is viewport or kind == QtCore.QEvent.ContextMenu:
            if self.right is None:
                from . import drawing_menu_ui

                self.right = drawing_menu_ui.RightClick()
            if self.right.event(self, event):
                return True
        if obj is viewport:
            if kind == QtCore.QEvent.MouseMove:
                self.last = self.point(event)
                if handler is not None:
                    handler.on_move(self.last, event)
                return False
            if kind == QtCore.QEvent.MouseButtonPress:
                if event.button() != QtCore.Qt.LeftButton:
                    return False
                self.last = self.point(event)
                if handler is not None:
                    return bool(handler.on_press(self.last, event))
                from . import drawing_menu_ui

                drawing_menu_ui.let_through(self.gv, self.page, self.last)
                return False
            if kind == QtCore.QEvent.MouseButtonRelease:
                if event.button() != QtCore.Qt.LeftButton:
                    return False
                if handler is not None:
                    return bool(handler.on_release(self.point(event), event))
                return False
            if kind == QtCore.QEvent.MouseButtonDblClick:
                if event.button() != QtCore.Qt.LeftButton:
                    return False
                point = self.point(event)
                if handler is not None:
                    return bool(handler.on_double(point, event))
                return default_double_click(self.page, point)
            return False
        if obj is self.gv:
            if kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress):
                # a tool with value boxes on the sheet (Create Sketch) takes what is typed
                wants = getattr(handler, "wants_key", None)
                if wants is not None and wants(event):
                    if kind == QtCore.QEvent.ShortcutOverride:
                        event.accept()
                    else:
                        handler.typed_key(event)
                    return True
            if kind == QtCore.QEvent.ShortcutOverride and event.key() in self.KEYS:
                if event.modifiers() & (QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier):
                    return False
                event.accept()
                return True
            if kind == QtCore.QEvent.KeyPress and event.key() in self.KEYS:
                if event.modifiers() & (QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier):
                    return False
                if handler is not None and handler.on_key(event.key(), event):
                    return True
                return default_key(self.page, event.key())
        return False


def _alive_widget(widget):
    """False for a widget whose C++ side is gone (shiboken), True when unsure."""
    try:
        import shiboken6

        return bool(shiboken6.isValid(widget))
    except Exception:
        return widget is not None


def _tab_window(widget):
    """The MDI sub-window (the drawing's tab) holding `widget`, or None."""
    try:
        w = widget
        while w is not None:
            if isinstance(w, QtWidgets.QMdiSubWindow):
                return w
            w = w.parentWidget()
    except RuntimeError:
        pass
    return None


class _CloseWatch(QtCore.QObject):
    """Takes Fission 180's filters off a drawing's widgets when its tab is closed, before Qt
    deletes them, and then itself (a Python filter on a widget being deleted crashes)."""

    def __init__(self, page_input, window):
        super().__init__()
        self.page_input = page_input
        self.window = window
        window.installEventFilter(self)

    def remove(self):
        window, self.window = self.window, None
        if window is not None:
            try:
                if _alive_widget(window):
                    window.removeEventFilter(self)
            except RuntimeError:
                pass

    def eventFilter(self, obj, event):
        try:
            if event.type() == QtCore.QEvent.Close and obj is self.window:
                log("drawing tab closing: drawing input detached")
                self.page_input.detach()  # also removes this watch
                # The close can still be refused (a question answered No): the tab that stays
                # gets its input back at the next window change (sync_mode).
                _later(sync_mode, ms=0)
        except Exception as exc:
            warn("drawing close: %s" % exc)
        return False


class _DocWatch:
    """A Gui document observer: closing a design deletes its drawing tabs without a Close
    event, but the observers hear of it first: detach then."""

    observer = None

    @classmethod
    def ensure(cls):
        if cls.observer is not None:
            return
        try:
            cls.observer = cls()
            Gui.addDocumentObserver(cls.observer)
        except Exception as exc:
            cls.observer = None
            warn("drawing close watch unavailable: %s" % exc)

    def slotDeletedDocument(self, gdoc):
        STATE["closing_tabs"] = _sheet_tabs()
        _leave_sheets()
        try:
            name = gdoc.Document.Name
            inp = STATE.get("input")
            if inp is None or inp.gv is None:
                return
            try:
                same = inp.page is None or inp.page.Document.Name == name
            except Exception:
                same = True  # its page is already gone: leave its widgets
            if same:
                log("design %s closing: drawing input detached" % name)
                inp.detach()
        except Exception as exc:
            warn("drawing close watch: %s" % exc)


def _sheet_tabs():
    area = _area()
    if area is None:
        return []
    found = []
    for sub in area.subWindowList():
        try:
            widget = sub.widget()
            if widget is not None and widget.metaObject().className() == PAGE_VIEW:
                found.append(sub)
        except RuntimeError:
            continue  # (a tab already on its way out)
    return found


def _drop_closed_tabs():
    """FreeCAD 1.1.4 takes a closing design's drawing tabs away and deletes them a moment
    later; until then the main window can still call one its active view, and a drawing
    tab answers "can Redo?" from its design without checking that the design is still
    there. FreeCAD's command update (every 150 ms) came in between: SIGSEGV in
    MDIViewPage::onHasMsg (drawing2_breakout under load; every time when asked at once).
    The tabs noted just before the close (`_DocWatch`) that FreeCAD has now put up for
    deletion are deleted at once (open tabs have nothing waiting: they stay)."""
    tabs, STATE["closing_tabs"] = STATE.get("closing_tabs") or [], []
    for sub in tabs:
        try:
            QtCore.QCoreApplication.sendPostedEvents(sub, QtCore.QEvent.DeferredDelete)
        except RuntimeError:
            continue  # (already deleted)
        except Exception as exc:
            warn("drawing close: %s" % exc)


def _leave_sheets():
    """Tell every drawing tab the mouse has left, while the closing design's view providers
    still exist. FreeCAD 1.1.4 drops them before it closes the design's tabs, and a tab
    whose sheet had a view under the mouse then sent that view a hover-leave that reached
    for its page's dropped view provider: SIGSEGV in ViewProviderPage::getQGSPage from
    QGIViewPart::hoverLeaveEvent (a design closed from Python or the keyboard with the mouse
    on a drawing view; scenario drawing2_symbols, every run since 0.1.0-beta). Left now,
    the sheet has nothing hovered when its tab goes. Other designs' tabs only lose their
    hover look until the mouse moves."""
    area = _area()
    if area is None:
        return
    for sub in list(area.subWindowList()):
        try:
            widget = sub.widget()
            if widget is None or widget.metaObject().className() != PAGE_VIEW:
                continue
            for gv in sub.findChildren(QtWidgets.QGraphicsView):
                QtWidgets.QApplication.sendEvent(gv.viewport(), QtCore.QEvent(QtCore.QEvent.Leave))
        except RuntimeError:
            continue  # (a tab already on its way out)
        except Exception as exc:
            warn("drawing close: %s" % exc)


def default_double_click(page, point):
    """No command open: double-click a dimension or an annotation to edit it (Fusion's
    Dimension dialog...), a view to edit it, the title block to fill it in."""
    try:
        from . import drawing_annot_ui

        if drawing_annot_ui.edit_at(page, point):
            return True
    except Exception as exc:
        warn("edit: %s" % exc)
    try:
        from . import drawing_revisions_ui

        if drawing_revisions_ui.edit_at(page, point):
            return True
    except Exception as exc:
        warn("revision table: %s" % exc)
    try:
        from . import drawing_configtable_ui

        if drawing_configtable_ui.edit_at(page, point):
            return True
    except Exception as exc:
        warn("configuration table: %s" % exc)
    try:
        from . import drawing_breakout_ui

        if drawing_breakout_ui.edit_at(page, point):
            return True
    except Exception as exc:
        warn("breakout: %s" % exc)
    view = view_at(page, point)
    if view is not None:
        _later(edit_view, view)
        return True
    if in_title_block(page, point):
        _later(TitleBlockPanel.start, page)
        return True
    return False


def default_key(page, key):
    if key == QtCore.Qt.Key_D:
        _later(Gui.runCommand, "Fission180_DrawingDimension")
        return True
    if key == QtCore.Qt.Key_Delete:
        _later(delete_selected)
        return True
    if key == QtCore.Qt.Key_Escape:
        Gui.Selection.clearSelection()
        return True
    return False


def in_title_block(page, point):
    if not getattr(page, "Fission180TitleBlock", False):
        return False
    x0, y0, x1, y1 = core.title_block_rect(
        drawing.standard_of(page), drawing.sheet_of(page), drawing.layout_of(page)
    )
    return x0 <= point[0] <= x1 and y0 <= point[1] <= y1


def view_at(page, point, kinds=None, margin=3.0):
    """The view under a page point (the smallest one when views overlap)."""
    best = None
    for view in drawing.all_views(page):
        if kinds is not None and view.TypeId not in kinds:
            continue
        if not getattr(view, "Visibility", True):
            continue
        x, y = drawing.view_position(view)
        half_w, half_h = drawing.view_extent(view)
        if abs(point[0] - x) <= half_w + margin and abs(point[1] - y) <= half_h + margin:
            area = half_w * half_h
            if best is None or area < best[0]:
                best = (area, view)
    return best[1] if best else None


def _tag_of(view, name):
    cosmetic = drawing.cosmetic_of(view, name)
    return str(cosmetic.Tag) if cosmetic is not None else None


def _edges_of(view):
    """[(name, local edge)] of every edge of a view, as TechDraw names them (without the
    hatching Fission 180 draws)."""
    from . import drawing_drawn

    found = []
    hatching, kept = drawing_cut.hatch_tags(view), drawing_drawn.edges(view)
    i = 0
    while i < 5000:
        try:
            edge = drawing.view_edge(view, "Edge%d" % i) if kept is None else kept[i][1]
        except Exception:
            break
        if edge is None:
            break
        if hatching and _tag_of(view, "Edge%d" % i) in hatching:
            i += 1
            continue  # (nothing to click on)
        if not drawing.is_detail_rim(view, edge):  # (under the matting: not a line)
            found.append(("Edge%d" % i, edge))
        i += 1
    return found


def _vertexes_of(view):
    from . import drawing_drawn

    return [("Vertex%d" % i, App.Vector(x, y, 0.0)) for i, (x, y) in enumerate(drawing_drawn.points(view))]


def _out_of_reach(edge, x, y, reach):
    """True when no point of `edge` can be within `reach` of the view point (x, y, 0): the
    point lies outside the edge's box grown by `reach` and a margin. A box holds its edge
    (the margin covers rounding and an edge drawn from a polygon), so such an edge would be
    farther than `reach` anyway. False when the box cannot be read (the caller measures).
    Measuring the distance to every edge of a view took 0.1 to 0.3 s per click."""
    try:
        box = edge.BoundBox
        if not box.isValid():
            return False
        pad = reach + 1e-6 + 0.01 * box.DiagonalLength
        return (
            x < box.XMin - pad
            or x > box.XMax + pad
            or y < box.YMin - pad
            or y > box.YMax + pad
            or box.ZMin - pad > 0.0
            or box.ZMax + pad < 0.0
        )
    except Exception:
        return False


def pick_at(page, point, tolerance, want_vertex=True, kinds=None, curve=None):
    """(view, element name, local point) of the edge or vertex nearest a page point, or
    (view, None, local point) on a view's empty area, or (None, None, None). `curve`
    "circle" or "line" only looks at such edges (a centre mark takes circles only)."""
    import Part

    view = view_at(page, point, kinds)
    if view is None:
        return None, None, None
    local = drawing.page_to_local(view, point)
    s = drawing.scale_of(view) or 1.0
    tol = tolerance / s
    probe = Part.Vertex(App.Vector(local[0], local[1], 0))
    edges = None  # the view's edges, listed once per click
    if want_vertex:
        best = None
        for name, p in _vertexes_of(view):
            d = math.hypot(p.x - local[0], p.y - local[1])
            if d <= tol * 0.6 and (best is None or d < best[0]):
                best = (d, name, p)
        if best is not None:
            edges = _edges_of(view)
            if not _seam_only(view, best[2], edges):
                return view, best[1], local
    best = None
    hidden_shown = bool(getattr(view, "HardHidden", False))
    visible = _visible_signatures(view) if not hidden_shown else None
    near = []
    for name, edge in edges if edges is not None else _edges_of(view):
        if _out_of_reach(edge, local[0], local[1], tol):
            continue  # (farther than tol: measuring it would only say so)
        try:
            d = edge.distToShape(probe)[0]
        except Exception:
            continue
        if d > tol:
            continue
        if curve is not None and not _is_curve(edge, curve):
            continue
        shown = visible is None or _signature(edge, s) in visible
        near.append((round(d, 4), name, shown))
        if not shown:
            continue
        # An edge of the part before a line Fission 180 drew on it: a centre mark's line
        # runs through its circle's 3, 6, 9 and 12 o'clock points, and a click there took
        # the mark's line (no dimension, no second mark came of it).
        drawn = _is_cosmetic(view, name)
        key = (1 if drawn else 0, d)
        if best is None or key[0] < best[2][0] or (key[0] == best[2][0] and d < best[0] - 1e-9):
            best = (d, name, key)
    if best is None and near:
        log("pick at %s: only hidden edges near %s" % (local, near))
    return view, (best[1] if best else None), local


def _seam_only(view, point, edges=None):
    """True for a view point that is nothing but the seam of a full circle: where a round
    edge starts and ends, with no other edge ending there. TechDraw makes it a vertex, but
    to a person it is just a place on the circle: a click on a disc's 3 o'clock point took
    that point and asked for "the second point" instead of giving the diameter. `edges`:
    the view's edges (_edges_of) when the caller listed them already."""
    import Part

    probe = Part.Vertex(App.Vector(point.x, point.y, 0))
    touching = []
    for name, edge in edges if edges is not None else _edges_of(view):
        if _out_of_reach(edge, point.x, point.y, 1e-6):
            continue  # (cannot touch the point)
        try:
            if edge.distToShape(probe)[0] < 1e-6 and not _is_cosmetic(view, name):
                touching.append(edge)  # (a centre mark's line crossing there is no corner)
        except Exception:
            continue
    return bool(touching) and all(edge.isClosed() for edge in touching)


def _is_cosmetic(view, name):
    """True for an edge that is no part of the model: a cosmetic line (a centre mark, an
    edge extension, a pattern's circle) or a TechDraw centre line."""
    for getter in ("getCosmeticEdgeBySelection", "getCenterLineBySelection"):
        try:
            if getattr(view, getter)(name) is not None:
                return True
        except Exception:
            continue
    return False


def _is_curve(edge, curve):
    name = edge.Curve.__class__.__name__
    if curve == "circle":
        return name == "Circle"
    if curve == "line":
        return name in ("Line", "LineSegment")
    return True


def _signature(edge, scale):
    try:
        a = edge.Vertexes[0].Point
        b = edge.Vertexes[-1].Point
        pts = sorted(
            [
                (round(a.x * scale, 3), round(a.y * scale, 3)),
                (round(b.x * scale, 3), round(b.y * scale, 3)),
            ]
        )
        return (tuple(pts), round(edge.Length * scale, 3))
    except Exception:
        return None


def _visible_signatures(view):
    drawing_late.read(view)
    found = set()
    try:
        for edge in view.getVisibleEdges(True):
            found.add(_signature(drawing.unturned(view, edge), 1.0))
    except Exception:
        pass
    return found


def snap_point(view, local, tolerance):
    """A clicked point moved onto a vertex, a circle's centre or an edge's middle near it
    (Fusion snaps the section line and the detail centre to such points)."""
    import Part

    s = drawing.scale_of(view) or 1.0
    tol = tolerance / s
    best = None
    for _name, p in _vertexes_of(view):
        d = math.hypot(p.x - local[0], p.y - local[1])
        if d <= tol and (best is None or d < best[0]):
            best = (d, (p.x, p.y))
    for _name, edge in _edges_of(view):
        try:
            if isinstance(edge.Curve, Part.Circle):
                c = edge.Curve.Center
                candidates = [(c.x, c.y)]
            else:
                m = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                candidates = [(m.x, m.y)]
        except Exception:
            continue
        for q in candidates:
            d = math.hypot(q[0] - local[0], q[1] - local[1])
            if d <= tol and (best is None or d < best[0]):
                best = (d, q)
    return best[1] if best else local


# ------------------------------------------------------------------ lengths in the drawing's units
def unit_of(page):
    """The unit a drawing's dialogs show lengths in: the drawing's own ("mm" or "in",
    chosen in Create Drawing), as Fusion's drawing dialogs do."""
    return "in" if drawing.units_of(page) == "in" else "mm"


def to_units(mm, page):
    return mm / core.MM_PER_IN if unit_of(page) == "in" else mm


def from_units(value, page):
    return value * core.MM_PER_IN if unit_of(page) == "in" else value


def units_text(mm, page):
    """A length as a dialog's text field shows it (no unit: the row's caption has it)."""
    return core._short(round(to_units(mm, page), 4))


class LengthBox(NumberBox):
    """A length box in the drawing's units (an inch drawing read " mm" everywhere: wave
    7, the params builder's list). mm() / set_mm() talk millimetres with the code."""

    def __init__(self, page, lo_mm, hi_mm, value_mm):
        super().__init__()
        self.page = page
        inch = unit_of(page) == "in"
        self.setDecimals(3 if inch else 2)
        self.setSingleStep(0.05 if inch else 1.0)
        self.setRange(to_units(lo_mm, page), to_units(hi_mm, page))
        self.setSuffix(" in" if inch else " mm")
        self.set_mm(value_mm)

    def mm(self):
        return from_units(self.value(), self.page)

    def set_mm(self, value_mm):
        self.setValue(to_units(value_mm, self.page))


# ------------------------------------------------------------------ dialogs: shared base
def _combo(items, current=None, editable=False):
    box = QtWidgets.QComboBox()
    box.addItems(list(items))
    box.setEditable(editable)
    if current is not None:
        index = box.findText(current)
        if index >= 0:
            box.setCurrentIndex(index)
        elif editable:
            box.setEditText(current)
    return box


class DrawingPanel(taskui.Panel):
    """A drawing command's dialog: one undo step; the sheet's clicks come here."""

    title = tr("Drawing")
    icon = "dw_base_view"
    DESIGN_UNIT_TEXTS = False  # (a sheet has units of its own)
    last = None

    def __init__(self, page, transaction):
        super().__init__(page.Document, transaction)
        self.page = page
        self.gv = page_widget()
        self.overlay = []
        self._swept = False  # the whole sheet searched for preview items once (clear_overlay)
        self._scene_ref = None
        self.hint = QtWidgets.QLabel("")
        self.hint.setWordWrap(True)
        self.hint.setObjectName("Fission180DrawingHint")
        self.layout.addRow(self.hint)
        if STATE["input"] is None:
            STATE["input"] = PageInput()
        if self.gv is not None:
            STATE["input"].attach(self.gv, page)
        STATE["input"].handler = self
        type(self).last = self

    def say(self, text):
        try:
            self.hint.setText(text)
        except RuntimeError:
            pass

    def show(self):
        Gui.Control.showDialog(self)
        if self.gv is not None:
            try:
                self.gv.setFocus()
            except RuntimeError:
                pass
        return self

    # -- overlay drawn on the sheet (lines and circles while picking) -------------------
    def _scene(self):
        # One wrapper of the scene for the panel's life: PySide ties the items added through
        # a wrapper to it, and with a new wrapper per call the overlay's items could no
        # longer be removed (a placed table's outline stayed on the sheet).
        try:
            if self._scene_ref is None and self.gv is not None:
                self._scene_ref = self.gv.scene()
            return self._scene_ref
        except RuntimeError:
            return None

    def _keep(self, item):
        item.setZValue(1e6)
        item.setData(OVERLAY_KEY, OVERLAY_KEY)
        self.overlay.append(item)
        return item

    def _pen(self, dashed=False):
        pen = QtGui.QPen(QtGui.QColor(OVERLAY_COLOR))
        pen.setCosmetic(True)
        pen.setWidth(2)
        if dashed:
            pen.setStyle(QtCore.Qt.DashDotLine)
        return pen

    def overlay_line(self, a, b, dashed=True):
        scene = self._scene()
        if scene is None:
            return None
        r = _rez(self.gv, self.page)
        return self._keep(
            scene.addLine(a[0] * r, -a[1] * r, b[0] * r, -b[1] * r, self._pen(dashed))
        )

    def overlay_circle(self, c, radius):
        scene = self._scene()
        if scene is None:
            return None
        r = _rez(self.gv, self.page)
        return self._keep(
            scene.addEllipse(
                (c[0] - radius) * r,
                -(c[1] + radius) * r,
                2 * radius * r,
                2 * radius * r,
                self._pen(),
            )
        )

    def overlay_rect(self, x0, y0, x1, y1):
        scene = self._scene()
        if scene is None:
            return None
        r = _rez(self.gv, self.page)
        return self._keep(
            scene.addRect(
                min(x0, x1) * r, -max(y0, y1) * r, abs(x1 - x0) * r, abs(y1 - y0) * r, self._pen()
            )
        )

    def clear_overlay(self, everything=False):
        """The preview items off the sheet. Every mouse move of a tool comes here: the items
        this panel drew are removed from its own list; the whole sheet (every item TechDraw
        drew) is searched for preview items only the first time and with `everything` (at
        cleanup), so left-overs of an earlier panel still go."""
        drawn, self.overlay = self.overlay, []
        scene = self._scene()
        if scene is None:
            return
        if everything or not getattr(self, "_swept", False):
            self._swept = True
            try:
                for item in scene.items():
                    if item.data(OVERLAY_KEY) == OVERLAY_KEY:
                        scene.removeItem(item)
            except RuntimeError:
                pass
            return
        for item in drawn:
            try:
                if item.scene() is not None:
                    scene.removeItem(item)
            except RuntimeError:
                pass  # (TechDraw deleted it with the sheet's items)

    def tolerance(self):
        return PICK_PIXELS * mm_per_pixel(self.gv, self.page) if self.gv is not None else 2.0

    # -- the sheet's events (override) -------------------------------------------------
    def on_press(self, point, event):
        return True  # a command's clicks never move or select views by accident

    def on_release(self, point, event):
        return True

    def on_move(self, point, event):
        pass

    def on_double(self, point, event):
        return True

    def on_key(self, key, event):
        if key == QtCore.Qt.Key_Escape:
            _later(self.escape)
            return True
        if key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            _later(taskui.press_dialog_button, "accept")
            return True
        return True

    def escape(self):
        """Esc: Cancel, like Fusion (commands that keep what was placed override)."""
        taskui.press_dialog_button("reject")

    def _recompute(self):
        if self._closed:
            return
        try:
            if hlr_busy():
                # TechDraw is still drawing: the views this change touched would do nothing
                # in the recompute and keep their old lines (an option changed twice in a
                # row on a big assembly). They are drawn again when it is idle.
                for view in drawing.all_views(self.page):
                    if "Touched" in view.State:
                        drawing_exploded.STALE.add((self.doc.Name, view.Name))
            self.doc.recompute()
            apply_view_looks(self.page)
            if drawing_exploded.STALE:
                recompute_stale(self.doc.Name)
        except Exception as exc:
            try:
                self.message.setText(str(exc))
            except RuntimeError:
                pass

    def cleanup(self):
        self.clear_overlay(everything=True)
        if STATE["input"] is not None and STATE["input"].handler is self:
            STATE["input"].handler = None
        super().cleanup()

    def accept(self):
        ok = super().accept()
        if ok:
            _later(refresh_drawings, self.doc.Name, ms=50)
        return ok


def _need_page():
    page = active_page()
    if page is None:
        commands.tell(
            tr("Open a drawing first: File > New Drawing, or double-click one in the browser.")
        )
    return page


def _start(panel_class, *args):
    if not commands.finish_open_dialog():
        return None
    page = _need_page()
    if page is None:
        return None
    return _open_panel(lambda: panel_class(page, *args), panel_class.__name__)


def _open_panel(make, name="drawing command"):  # no-tr
    """Make a drawing dialog and show it; one that refuses to start (a DrawingError: "make
    the parts list first") says why next to the mouse and leaves nothing behind."""
    before = _sheet_handler()
    try:
        return make().show()
    except drawing.DrawingError as exc:
        _drop_half_made(before)
        commands.tell(str(exc))
    except Exception as exc:
        _drop_half_made(before)
        warn("%s: %s" % (name, exc))
    return None


def _sheet_handler():
    inp = STATE.get("input")
    return inp.handler if inp is not None else None


def _drop_half_made(before):
    """A dialog that refused in its __init__ had already opened its undo step and taken
    the sheet's mouse: it is put away like a cancelled one. Left as it was, the next mouse
    move on the sheet went to a dialog with half its fields ("'TablePanel' object has no
    attribute 'view'", found with a six-component design) and its open undo step swallowed
    the next command's."""
    half = _sheet_handler()
    if half is None or half is before:
        return
    try:
        half.reject()
    except Exception as exc:
        log("half-made drawing dialog: %s" % exc)
    inp = STATE.get("input")
    if inp is not None and inp.handler is half:
        inp.handler = None
    if taskui._OPEN.get("dialog") is half:
        taskui._OPEN["dialog"] = None


def _single_base(page):
    bases = drawing.base_views(page)
    return bases[0] if len(bases) == 1 else None


# ------------------------------------------------------------------ New Drawing
class CreateDrawingPanel(taskui.Panel):
    """Fusion's Create Drawing dialog (File > New Drawing > From Design)."""

    title = tr("Create Drawing")
    icon = "dw_new"
    DESIGN_UNIT_TEXTS = False  # (sheet sizes)
    last = None

    def __init__(self, doc, preselect=None, storyboard=None):
        super().__init__(doc, tr("New Drawing"))
        type(self).last = self
        # preselect: the bodies of the component the command was started on (the browser's
        # right-click > Create Drawing). Fusion: "The Contents setting is automatically set
        # to Select and the component is added to the selection set."
        wanted = {b.Name for b in (preselect or []) if drawing.alive(b)}
        units = _design_units(doc)
        start = drawing_settings.new_defaults()  # (what a person keeps for new drawings)
        standard = start.get("standard") or core.default_standard(units)
        self.reference = QtWidgets.QLabel(doc.Label)
        self.layout.addRow(tr("Design"), self.reference)
        # Fusion's New Drawing > From Animation: the drawing shows a storyboard's end
        boards = drawing_exploded.storyboards(doc)
        self.representation = _combo(
            [drawing_exploded.MODEL] + boards, storyboard if storyboard in boards else None
        )
        self.representation.setObjectName("Fission180DrawingRepresentation")
        if boards:
            self.layout.addRow(tr("Representation"), self.representation)
        # Fusion: Create Drawing of a configured design picks the configuration
        self.configuration = _configuration_combo(doc, "")
        if self.configuration.count() > 1:
            self.layout.addRow(tr("Configuration"), self.configuration)
        self.contents = _combo([tr("Full Assembly"), tr("Visible Only"), tr("Select")])
        self.contents.setObjectName("Fission180DrawingContents")
        self.layout.addRow(tr("Contents"), self.contents)
        self.bodies = QtWidgets.QListWidget()
        self.bodies.setObjectName("Fission180DrawingBodies")
        self.bodies.setMaximumHeight(110)
        for body in drawing.design_bodies(doc):
            item = QtWidgets.QListWidgetItem(_body_caption(body))
            item.setData(QtCore.Qt.UserRole, body.Name)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            ticked = not wanted or body.Name in wanted
            item.setCheckState(QtCore.Qt.Checked if ticked else QtCore.Qt.Unchecked)
            self.bodies.addItem(item)
        for flat in _flat_patterns(doc):
            # Fusion: a sheet metal part's flat pattern can be drawn instead (sm-flat)
            item = QtWidgets.QListWidgetItem(tr("Flat Pattern / {body}", body=_body_caption(flat.Body)))
            item.setData(QtCore.Qt.UserRole, flat.Name)
            item.setFlags(item.flags() | QtCore.Qt.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.Unchecked)
            self.bodies.addItem(item)
        self.layout.addRow(self.bodies)
        self.bodies.setVisible(False)
        from . import drawing_templates

        self.template = _combo(drawing_templates.choices())
        self.layout.addRow(tr("Template"), self.template)
        self.standard = _combo(core.STANDARDS, standard)
        self.layout.addRow(tr("Standard", about="a norm, like ISO or ASME"), self.standard)
        self.units = _combo(core.UNITS, units)
        self.layout.addRow(tr("Units"), self.units)
        self.sheet = _combo(
            core.sheet_names(standard), start.get("sheet") or core.DEFAULT_SHEET[standard]
        )
        self.layout.addRow(tr("Sheet Size"), self.sheet)
        self.projection = _combo(
            [tr("By the standard")] + list(drawing_settings.PROJECTIONS), start["projection"] or None
        )
        self.projection.setObjectName("Fission180DrawingProjection")
        self.layout.addRow(tr("Projection"), self.projection)
        self.views = _combo([tr("Manual (place the base view)"), tr("Automatic (base, projected, iso)")])
        self.layout.addRow(tr("Views"), self.views)
        self.contents.currentTextChanged.connect(self._contents_changed)
        self.standard.currentTextChanged.connect(self._standard_changed)
        self.finish_layout()
        self.page = None
        # (New Drawing while a flat pattern is open: its first view shows that)
        self.open_flat = _open_flat_pattern(doc)
        if wanted:
            self.contents.setCurrentText("Select")

    def _contents_changed(self, *_args):
        try:
            self.bodies.setVisible(self.contents.currentText() == "Select")
        except RuntimeError:
            pass

    def _standard_changed(self, text):
        try:
            self.sheet.clear()
            self.sheet.addItems(core.sheet_names(text))
            self.sheet.setCurrentText(core.DEFAULT_SHEET.get(text, "A3"))
        except RuntimeError:
            pass

    def chosen_bodies(self):
        found = []
        for i in range(self.bodies.count()):
            item = self.bodies.item(i)
            if item.checkState() == QtCore.Qt.Checked:
                body = self.doc.getObject(item.data(QtCore.Qt.UserRole))
                if body is not None:
                    found.append(body)
        return found

    def accept(self):
        load_techdraw()
        try:
            sources = drawing.sources_for(
                self.doc, self.contents.currentText(), self.chosen_bodies()
            )
            from . import drawing_templates

            title_block, layout = drawing_templates.chosen(self.template.currentText())
            settings = drawing_settings.new_defaults()
            projection = self.projection.currentText()
            known = projection in drawing_settings.PROJECTIONS
            settings["projection"] = projection if known else ""
            self.page = drawing.create_drawing(
                self.doc,
                sources,
                standard=self.standard.currentText(),
                units=self.units.currentText(),
                sheet=self.sheet.currentText(),
                title_block=title_block,
                contents=self.contents.currentText(),
                layout=layout,
                settings=settings,
            )
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            return False
        except Exception as exc:
            self.message.setText(str(exc))
            warn("new drawing: %s" % exc)
            return False
        automatic = self.views.currentIndex() == 1
        page = self.page
        board = self.representation.currentText()
        if board and board != drawing_exploded.MODEL:
            drawing._add(page, "App::PropertyString", "Fission180Storyboard", board)
        elif self.configuration.currentData():
            drawing._add(
                page,
                "App::PropertyString",
                "Fission180Configuration",
                self.configuration.currentData(),
            )
        self.doc.recompute()
        ok = super().accept()
        if ok:
            open_drawing(page)
            if automatic:
                _later(automatic_views, page, ms=300)
            else:
                _later(start_base_view, page, self.open_flat, ms=300)
        return ok


def _configuration_combo(doc, chosen):
    """The configurations a view can show; first the design as it is (the active one)."""
    from . import drawing_configuration

    combo = QtWidgets.QComboBox()
    combo.setObjectName("Fission180DrawingConfiguration")
    combo.addItem(tr("Active (follows the design)"), "")
    try:
        for row_id, name in drawing_configuration.choices(doc):
            combo.addItem(name, row_id)
    except Exception as exc:
        warn("configurations: %s" % exc)
    combo.setCurrentIndex(max(0, combo.findData(chosen)))
    return combo


def _design_units(doc):
    try:
        from . import browser_ui

        unit = browser_ui.units(doc)
        if unit in ("in", "ft"):
            return "in"
    except Exception:
        pass
    return "mm"


def _flat_patterns(doc):
    """The design's sheet metal flat patterns (flatpattern.py) that can be drawn."""
    try:
        from . import flatpattern

        return [f for f in flatpattern.all_of(doc) if f.Body is not None and f.Shape.Solids]
    except Exception:
        return []


def _open_flat_pattern(doc):
    try:
        from . import flatpattern_ui

        flat = flatpattern_ui.active()
        return flat if flat is not None and flat.Document is doc else None
    except Exception:
        return None


def _body_caption(body):
    from . import components

    comp = components.component_of(body)
    return "%s / %s" % (comp.Label, body.Label) if comp is not None else body.Label


def start_base_view(page, flat=None):
    """The Base View dialog; `flat`: the flat pattern it starts with (it was open)."""
    if not drawing.same(active_page(), page):
        open_drawing(page)
    if not commands.finish_open_dialog():
        return None
    shown = drawing._get(page, "Fission180Storyboard", "") or None
    if shown is None and drawing.alive(flat):
        shown = flat.Label
    return _open_panel(lambda: BaseViewPanel(page, None, shown), "base view")  # no-tr


def automatic_views(page):
    """Fusion's Automatic drawing: base view, two projected views and an isometric one,
    laid out on the sheet at the automatic scale. One undo step."""
    doc = page.Document
    sources = [s for s in page.Fission180Sources if drawing.alive(s)]
    if not sources:
        return None
    doc.openTransaction(tr("Automatic Views"))
    try:
        # the scale and the places at which the four views do not touch (they were laid
        # out as if the isometric view were as small as the part's depth, and the kind of
        # each view was read from its direction on the sheet: a long part's corner view
        # counted as a second "Right" view and no view at all was made)
        # (a drawing made From Animation: every view shows the storyboard's end; the same
        # code as the AI's create_drawing automatic)
        storyboard = drawing._get(page, "Fission180Storyboard", "")
        configuration = drawing._get(page, "Fission180Configuration", "")
        base = drawing.add_automatic_views(page, sources, storyboard, configuration)[0]
        doc.recompute()
        taskui._end_transaction(doc)
    except Exception as exc:
        taskui._end_transaction(doc, abort=True)
        warn("automatic views: %s" % exc)
        commands.tell(
            tr("The automatic views could not be made ({error}). Place them yourself: "
            "CREATE > Base View, then Projected View.", error=str(exc))
        )
        return None
    if not getattr(page, "Fission180AutoFits", True):
        commands.tell(
            tr("The design is too big for this sheet even at the smallest scale: the views "
            "overlap. Choose a bigger sheet, or scale the base view down (double-click it).")
        )
    _later(refresh_drawings, doc.Name, ms=100)
    return base


# ------------------------------------------------------------------ Base View
class BaseViewPanel(DrawingPanel):
    """Fusion's Base View: the view follows the mouse until a click places it; the
    Orientation, Style, Scale and Tangent Edges change it live."""

    title = tr("Base View")
    icon = "dw_base_view"

    def __init__(self, page, view=None, representation=None):
        super().__init__(page, tr("Base View") if view is None else tr("Edit View"))
        self.editing = view is not None
        sources = [s for s in getattr(page, "Fission180Sources", []) if drawing.alive(s)]
        if not sources:
            sources = drawing.design_bodies(page.Document)
        if not sources:
            raise drawing.DrawingError(tr("The design has no solid bodies to draw."))
        self.placed = self.editing
        if view is None:
            x0, y0, x1, y1 = core.drawing_area(
                drawing.standard_of(page), drawing.sheet_of(page), layout=drawing.layout_of(page)
            )
            view = drawing.add_base_view(page, sources, (x0 + x1) / 2.0, (y0 + y1) / 2.0)
        self.view = view
        self.orientation = _combo(core.ORIENTATION_NAMES, drawing.orientation_of(view))
        self.orientation.setObjectName("Fission180DrawingOrientation")
        self.style = _combo(core.STYLES, drawing.style_of(view))
        self.style.setObjectName("Fission180DrawingStyle")
        self.scale = _combo(core.scale_choices(), core.format_scale(drawing.scale_of(view)), True)
        self.scale.setObjectName("Fission180DrawingScale")
        self.tangent = _combo(core.TANGENT_EDGES, drawing.tangent_of(view))
        # Fusion's Representation: the design as it is (Model) or one of its animation
        # storyboards, shown at its end: an exploded view
        boards = drawing_exploded.storyboards(page.Document)
        shown = drawing_exploded.shown_name(view)
        if shown and shown not in boards:
            boards = boards + [shown]  # (its storyboard cannot be read now: it stays)
        # ... or, as the view is placed, a flat pattern of the design (a sheet metal box could
        # not be shown folded beside its flat pattern: drawing workflows 2026-12-22)
        from . import flatpattern, flatpattern_drawing

        self.flats = {} if self.editing else {f.Label: f for f in flatpattern.all_of(page.Document)}
        flat = flatpattern_drawing.flat_of(view)
        if flat is not None:
            shown = flat.Label
        names = [drawing_exploded.MODEL] + list(self.flats) + boards
        self.representation = _combo(names, shown or None)
        self.representation.setObjectName("Fission180DrawingRepresentation")
        if boards or self.flats:
            self.layout.addRow(tr("Representation"), self.representation)
        # a view of a configured design: any of its configurations (Fusion's Switch
        # Configuration on a view)
        from . import drawing_configuration

        chosen = drawing_configuration.configuration_of(view)
        if not self.editing:
            chosen = drawing._get(page, "Fission180Configuration", "")
        self.configuration = _configuration_combo(page.Document, "" if not self.editing else chosen)
        if self.configuration.count() > 1:
            self.layout.addRow(tr("Configuration"), self.configuration)
        # Fusion's Switch Configuration > Scope: this view (with the ones projected from it) or
        # every view of the drawing
        self.scope = _combo([tr("View Set"), tr("Drawing")])
        self.scope.setObjectName("Fission180DrawingConfigurationScope")
        if self.configuration.count() > 1 and self.editing:
            self.layout.addRow(tr("Scope"), self.scope)
        self.configuration.currentIndexChanged.connect(lambda *_: self._configuration())
        self.scope.currentIndexChanged.connect(lambda *_: self._configuration())
        self.layout.addRow(tr("Orientation"), self.orientation)
        self.layout.addRow(tr("Style"), self.style)
        self.layout.addRow(tr("Scale", about="of a drawing, like 1:2"), self.scale)
        self.layout.addRow(tr("Tangent Edges"), self.tangent)
        self.show_label = _label_rows(self, view)
        self.auto_boxes = _auto_mark_rows(self, view)
        self.representation.currentTextChanged.connect(self._representation)
        self.orientation.currentTextChanged.connect(self._orientation)
        self.style.currentTextChanged.connect(self._style)
        self.tangent.currentTextChanged.connect(self._style)
        self.scale.currentTextChanged.connect(self._scale)
        self.finish_layout()
        self.say(
            tr("Change the options, then OK.")
            if self.placed
            else tr("Move the view where you want it and click to place it.")
        )
        if representation and not self.editing:
            if representation in boards or representation in self.flats:
                self.representation.setCurrentText(representation)  # (-> _representation)
            else:
                self.message.setText(
                    tr('The design has no storyboard named "{storyboard}": the view shows the design '
                    "as it is.", storyboard=representation)
                )
        elif chosen and not self.editing:
            self.configuration.setCurrentIndex(max(0, self.configuration.findData(chosen)))
        self.doc.recompute()

    def target_view(self):
        return self.view

    def _representation(self, *_args):
        """Model or a storyboard: the view (and the views projected from it) show the
        design as it is, or the storyboard's end. A new view takes the scale its parts
        then fit the sheet at (an exploded assembly is bigger)."""
        if self._closed:
            return
        text = self.representation.currentText()
        try:
            changed = self._flat_or_folded(text)
            if text not in self.flats:
                changed = drawing_exploded.set_representation(self.view, text) or changed
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            return
        except Exception as exc:
            self.message.setText(tr("The storyboard could not be shown: {error}", error=str(exc)))
            warn("representation: %s" % exc)
            return
        if changed:  # (a storyboard shows the design as it is, not one configuration)
            self.configuration.blockSignals(True)
            self.configuration.setCurrentIndex(0)
            self.configuration.blockSignals(False)
        self._took(changed)

    def _flat_or_folded(self, text):
        """A flat pattern was chosen, or something else while the view shows one. True when
        the view shows other parts now."""
        from . import flatpattern_drawing

        now = flatpattern_drawing.flat_of(self.view)
        flat = self.flats.get(text)
        if flat is not None:
            if drawing.same(flat, now):
                return False
            drawing_exploded.set_representation(self.view, drawing_exploded.MODEL)
            flatpattern_drawing.show_flat(self.view, flat)
            self.orientation.blockSignals(True)
            self.orientation.setCurrentText("Top")
            self.orientation.blockSignals(False)
            return True
        if now is None or self.editing:
            return False
        flatpattern_drawing.show_folded(self.view, self.page)
        return True

    def _configuration(self):
        """Another configuration of the design (or the active one, as it is)."""
        if self._closed:
            return
        from . import drawing_configuration

        try:
            chosen = self.configuration.currentData()
            if self.scope.currentText() == "Drawing":
                changed = bool(drawing_configuration.set_for_drawing(self.page, chosen))
            else:
                changed = drawing_configuration.set_configuration(self.view, chosen)
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            # (the list says what the view shows: it stayed as it was)
            shown = self.configuration.findData(drawing_configuration.configuration_of(self.view))
            self.configuration.blockSignals(True)
            self.configuration.setCurrentIndex(max(0, shown))
            self.configuration.blockSignals(False)
            return
        except Exception as exc:
            self.message.setText(tr("The configuration could not be shown: {error}", error=str(exc)))
            warn("drawing of a configuration: %s" % exc)
            return
        if changed:
            self.representation.blockSignals(True)
            self.representation.setCurrentIndex(0)
            self.representation.blockSignals(False)
        self._took(changed)

    def _took(self, changed):
        self.message.setText("")
        if changed and not self.editing:
            scale = drawing.automatic_scale(
                self.page, drawing.drawing_light.real(self.view.Source), drawing.orientation_of(self.view)
            )
            drawing.set_scale(self.view, scale)
            self.scale.blockSignals(True)
            self.scale.setEditText(core.format_scale(scale))
            self.scale.blockSignals(False)
        self.schedule()

    def _orientation(self, *_args):
        if not self._closed:
            drawing.set_base_orientation(self.view, self.orientation.currentText())
            self.schedule()

    def _style(self, _text=None):
        if not self._closed:
            drawing.set_view_style(self.view, self.style.currentText(), self.tangent.currentText())
            self.schedule()

    def _scale(self, text):
        if self._closed:
            return
        value = core.parse_scale(text)
        if value is None:
            self.message.setText(tr("Type a scale like 1:2 or 2:1."))
            return
        self.message.setText("")
        drawing.set_scale(self.view, value)
        self.schedule()

    def on_move(self, point, event):
        if not self.placed and not self._closed:
            self.view.X = point[0]
            self.view.Y = point[1]

    def on_press(self, point, event):
        if not self.placed:
            self.view.X = point[0]
            self.view.Y = point[1]
            self.placed = True
            self.say(tr("Change the options, then OK."))
        return True


# ------------------------------------------------------------------ Projected View
class ProjectedPanel(DrawingPanel):
    """Fusion's Projected View: click the parent view, move round it and click to place a
    view in that direction; several in a row; Enter, Esc or OK ends."""

    title = tr("Projected View")
    icon = "dw_projected_view"

    def __init__(self, page):
        super().__init__(page, tr("Projected View"))
        self.parent = None
        self.preview = None
        self.placed = []
        if not drawing.base_views(page):
            raise drawing.DrawingError(tr("Place a base view first (CREATE > Base View)."))
        self.finish_layout()
        # Fusion: the parent view is clicked first (one that is already selected counts).
        # While the only base view was the parent by itself, a look-alike preview followed
        # the mouse before any click, and the click "on the base view to start" took it
        # away again: "the base view shifted" (book parity report, projects 21 + 22).
        preselected = [v for v in _selected_views(page) if v.TypeId == drawing.PART_VIEW]
        if len(preselected) == 1:
            self._use(preselected[0])
        else:
            self.say(tr("Click the view to project from."))

    def _use(self, view):
        self.parent = view
        self.say(tr("Move round the view and click to place a projected view; Enter or Esc when done."))

    def on_press(self, point, event):
        if self.parent is None:
            view = view_at(self.page, point, (drawing.PART_VIEW,))
            if view is None:
                self.message.setText(tr("Click a base or projected view."))
                return True
            self.message.setText("")
            self._use(view)
            return True
        # where the click is, also when no mouse move came before it (a pointer that
        # jumps to the place and clicks)
        self.on_move(point, event)
        if self.preview is not None:
            self.placed.append(self.preview)
            self.preview = None
            self.message.setText("")
            self.say(tr("Placed. Click to place another one; Enter or Esc when done."))
        elif not self.message.text():
            self.message.setText(
                tr("Move off the view to the side (or the corner) the new view should stand "
                "on, then click.")
            )
        return True

    def on_move(self, point, event):
        if self.parent is None or self._closed:
            return
        px, py = drawing.view_position(self.parent)
        half_w, half_h = drawing.view_extent(self.parent)
        dx, dy = point[0] - px, point[1] - py
        if not core.outside(dx, dy, half_w, half_h):
            self._drop_preview()
            self.message.setText("")
            return
        kind = core.projected_kind(dx, dy, self.page.ProjectionType, half_w, half_h)
        taken = {
            getattr(v, "Fission180Kind", "")
            for v in drawing.children_of(self.parent)
            if not drawing.same(v, self.preview)
        }
        if kind in taken:
            self._drop_preview()
            # (never silently nothing: say why no view follows the mouse here)
            self.message.setText(
                tr("This view already has a {side} view. Move to another side or to a corner (an "
                "isometric view).", side=drawing._kind_label(kind))
            )
            return
        self.message.setText("")
        ox, oy = core.projected_offset(kind, dx, dy)
        if self.preview is not None and getattr(self.preview, "Fission180Kind", "") != kind:
            self._drop_preview()
        if self.preview is None:
            try:
                self.preview = drawing.add_projected(self.parent, kind, px + ox, py + oy)
            except drawing.DrawingError:
                return
            self.schedule()
        else:
            self.preview.X = px + ox
            self.preview.Y = py + oy
            self.preview.Fission180Offset = [ox, oy]

    def _drop_preview(self):
        if self.preview is not None and drawing.alive(self.preview):
            name = self.preview.Name
            try:
                self.page.removeView(self.preview)
            except Exception:
                pass
            self.doc.removeObject(name)
            self.schedule()
        self.preview = None

    def escape(self):
        taskui.press_dialog_button("accept")  # Fusion: Esc ends and keeps the placed views

    def accept(self):
        self._drop_preview()
        if not self.placed:  # (as in DimensionPanel: no undo step that undoes nothing)
            taskui._end_transaction(self.doc, abort=True)
        return super().accept()


# ------------------------------------------------------------------ Auxiliary View
class AuxiliaryPanel(DrawingPanel):
    """Fusion's Auxiliary View: click a straight edge of a view, move away from it to the
    side to look from (the view follows, lined up with its parent square to the edge),
    click to place it; OK."""

    title = tr("Auxiliary View")
    icon = "dw_projected_view"

    def __init__(self, page):
        super().__init__(page, tr("Auxiliary View"))
        self.parent = None
        self.line = None
        self.preview = None
        self.placed = None
        if not drawing.base_views(page):
            raise drawing.DrawingError(tr("Place a base view first (CREATE > Base View)."))
        self.finish_layout()
        self.say(tr("Click a straight edge of a view: the new view looks square to it."))

    def on_press(self, point, event):
        if self.placed is not None:
            return True
        if self.parent is None:
            view, name, _local = pick_at(
                self.page,
                point,
                self.tolerance(),
                want_vertex=False,
                kinds=(drawing.PART_VIEW, drawing.ITEM),
                curve="line",
            )
            info = drawing.edge_info(view, name) if view is not None and name else None
            if info is None or info["kind"] != "line":
                self.message.setText(tr("Click a straight edge of a view."))
                return True
            if drawing.is_isometric(view):
                self.message.setText(
                    tr("Pick an edge of a view seen square (an isometric view's edges are "
                    "foreshortened).")
                )
                return True
            self.message.setText("")
            self.parent, self.line = view, (info["p1"], info["p2"])
            self.say(tr("Move away from the edge to the side to look from, then click."))
            return True
        self.on_move(point, event)  # (a click with no move before it)
        if self.preview is None:
            if not self.message.text():
                self.message.setText(tr("Move off the edge to the side to look from, then click."))
            return True
        self.placed, self.preview = self.preview, None
        self.message.setText("")
        self.say(tr("Placed. Change Style or Scale later by double-clicking the view; OK."))
        return True

    def _side(self, point):
        """+1 / -1: which side of the picked edge a page point is on (0: on it)."""
        local = drawing.page_to_local(self.parent, point)
        (x1, y1), (x2, y2) = self.line
        cross = (x2 - x1) * (local[1] - y1) - (y2 - y1) * (local[0] - x1)
        if abs(cross) < 1e-6:
            return 0
        return 1 if cross > 0 else -1

    def on_move(self, point, event):
        if self.parent is None or self.placed is not None or self._closed:
            return
        side = self._side(point)
        if side == 0:
            return
        if self.preview is not None and drawing.alive(self.preview):
            line = drawing.auxiliary_line_of(self.preview)
            if line is not None and self._side(drawing.local_to_page(self.parent, line[2])) != side:
                self._drop_preview()  # (the other side: the view looks the other way)
        if self.preview is None:
            try:
                self.preview = drawing.add_auxiliary(self.parent, self.line[0], self.line[1], point)
            except drawing.DrawingError as exc:
                self.message.setText(str(exc))
                return
            self.message.setText("")
            self.schedule()
            return
        axis = drawing._axis_of(self.preview)
        if axis is None:
            return
        px, py = drawing.view_position(self.parent)
        shift = drawing._axis_shift(self.preview)
        along = (point[0] - px) * axis[0] + (point[1] - py) * axis[1]
        offset = [shift[0] + axis[0] * along, shift[1] + axis[1] * along]
        self.preview.X = px + offset[0]
        self.preview.Y = py + offset[1]
        self.preview.Fission180Offset = offset

    def _drop_preview(self):
        if self.preview is not None and drawing.alive(self.preview):
            name = self.preview.Name
            try:
                self.page.removeView(self.preview)
            except Exception:
                pass
            self.doc.removeObject(name)
            self.schedule()
        self.preview = None

    def accept(self):
        if self.placed is None:
            self._drop_preview()
            self.message.setText(tr("Click a straight edge, then click where the view goes."))
            return False
        return super().accept()


# ------------------------------------------------------------------ Section View
PLACE_ZONE = 12.0  # mm beyond the parent view's box: a click there places the section


def _section_kind(section):
    """What kind of cut a section view is, for the dialog."""
    kind = drawing.section_kind_of(section)
    return {
        "Full": tr("Full", about="section view"),
        "Half": tr("Half", about="section view"),
        "Offset": tr("Offset", about="section view"),
        "Aligned": tr("Aligned", about="section view"),
    }.get(kind, kind)


class SectionPanel(DrawingPanel):
    """Fusion's Section View: click the view, the cut line's points (more than two make
    a half, offset or aligned section), Enter (or move well away from the view), then
    place the section view on either side (it moves lined up with its parent)."""

    title = tr("Section View")
    icon = "dw_section_view"

    def __init__(self, page, section=None):
        super().__init__(page, tr("Section View") if section is None else tr("Edit View"))
        self.parent = None
        self.points = []
        self.line_done = False
        self.section = section
        self.placed = section is not None
        self.side = None
        self.label = QtWidgets.QLineEdit(section.SectionSymbol if section is not None else "")
        self.label.setObjectName("Fission180DrawingLabel")
        self.kind = QtWidgets.QLabel(
            _section_kind(section) if section is not None else ""
        )
        self.kind.setObjectName("Fission180SectionKind")
        self.scale = _combo(
            core.scale_choices(),
            core.format_scale(drawing.scale_of(section)) if section is not None else "",
            True,
        )
        self.style = _combo(
            core.STYLES, drawing.style_of(section) if section is not None else core.STYLES[0]
        )
        self.style.setObjectName("Fission180DrawingStyle")
        mode, value = drawing.section_depth(section) if section is not None else ("Full", 10.0)
        self.depth = _combo(drawing.DEPTH_MODES, mode)
        self.depth.setObjectName("Fission180SectionDepth")
        self.distance = QtWidgets.QLineEdit(units_text(value or 10.0, page))
        self.distance.setObjectName("Fission180SectionDistance")
        self.hatch = QtWidgets.QCheckBox(tr("Hatch the cut faces"))
        self.hatch.setChecked(section is None or drawing_cut.hatched(section))
        self.layout.addRow(tr("Label", about="the text at a view"), self.label)
        self.layout.addRow(tr("Type"), self.kind)
        self.layout.addRow(tr("Scale", about="of a drawing, like 1:2"), self.scale)
        self.layout.addRow(tr("Style"), self.style)
        self.layout.addRow(tr("Section Depth"), self.depth)
        self.layout.addRow(tr("Distance ({unit})", unit=unit_of(page)), self.distance)
        self.layout.addRow(self.hatch)
        self.cut_list = QtWidgets.QListWidget()  # Fusion's Objects to Cut
        self.cut_list.setObjectName("Fission180ObjectsToCut")
        self.cut_list.setToolTip(tr("Parts without a tick are drawn whole (screws, pins, shafts)"))
        self.cut_list.setMaximumHeight(110)
        self.layout.addRow(tr("Objects to Cut"), self.cut_list)
        self.cut_list.itemChanged.connect(self._cut_changed)
        self._cut_rows()
        self.show_label = _label_rows(self, section, with_text=False)
        self.auto_boxes = _auto_mark_rows(self, section)
        self.label.textChanged.connect(self._label)
        self.scale.currentTextChanged.connect(self._scale)
        self.style.currentTextChanged.connect(self._style)
        self.depth.currentTextChanged.connect(self._depth)
        self.distance.editingFinished.connect(self._depth)
        self.hatch.toggled.connect(self._hatch)
        self._depth_rows()
        self.finish_layout()
        if section is not None:
            self.say(tr("Change the options, then OK."))
        else:
            preselected = _selected_views(page)
            if len(preselected) == 1:
                self._parent(preselected[0])
            else:
                self.say(tr("Click the view to cut."))

    def target_view(self):
        return self.section

    def _depth_rows(self):
        try:
            self.layout.setRowVisible(self.distance, self.depth.currentText() == "Distance")
        except Exception:
            self.distance.setEnabled(self.depth.currentText() == "Distance")

    def _parent(self, view):
        if view.TypeId == drawing.DETAIL:
            self.message.setText(tr("Pick a base, projected or section view (not a detail view)."))
            return
        self.parent = view
        self.message.setText("")
        self.say(tr("Click where the cut line starts (it snaps to points, centres and middles)."))

    def _far_out(self, point):
        """The mouse is well away from the parent view: where a section view goes."""
        px, py = drawing.view_position(self.parent)
        half_w, half_h = drawing.view_extent(self.parent)
        return abs(point[0] - px) > half_w + PLACE_ZONE or abs(point[1] - py) > half_h + PLACE_ZONE

    def on_press(self, point, event):
        if self.placed:
            return True
        if self.parent is None:
            view = view_at(self.page, point)
            if view is None:
                self.message.setText(tr("Click on a view."))
                return True
            self._parent(view)
            return True
        if not self.line_done:
            if len(self.points) >= 2 and self._far_out(point):
                self._finish_line()
                self.on_move(point, event)
                return self._place(point)
            local = snap_point(
                self.parent, drawing.page_to_local(self.parent, point), self.tolerance()
            )
            if self.points:
                local = _straighten(self.points[-1], local)
                last = self.points[-1]
                if math.hypot(local[0] - last[0], local[1] - last[1]) < 1e-6:
                    if len(self.points) >= 2:
                        self._finish_line()  # a click on the last point again ends the line
                        return True
                    self.message.setText(tr("Click a second point away from the first one."))
                    return True
            self.points.append(local)
            self.message.setText("")
            if len(self.points) == 1:
                self.say(tr("Click where the cut line ends."))
            else:
                self.say(
                    tr("Click more points to bend the line, or Enter (or move away from the view) "
                    "and click to place the section view.")
                )
            self._draw_line(None)
            return True
        return self._place(point)

    def _place(self, point):
        if self.section is not None:
            self.placed = True
            self.clear_overlay()
            self.say(tr("Change the options, then OK."))
        return True

    def _finish_line(self):
        if len(self.points) < 2:
            self.message.setText(tr("Click at least two points for the cut line."))
            return False
        kind = core.section_kind(self.points)
        if kind is None:
            self.message.setText(tr("Two points of the cut line are the same: click again."))
            self.points = self.points[:1]
            return False
        self.line_done = True
        self.kind.setText(kind)
        self.clear_overlay()
        self.say(tr("Move to the side the section view goes and click to place it."))
        return True

    def _draw_line(self, mouse_local):
        self.clear_overlay()
        pts = list(self.points)
        if mouse_local is not None:
            pts.append(mouse_local)
        for a, b in zip(pts, pts[1:]):
            self.overlay_line(
                drawing.local_to_page(self.parent, a), drawing.local_to_page(self.parent, b)
            )

    def on_key(self, key, event):
        if (
            key in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter)
            and self.parent is not None
            and not self.line_done
            and not self.placed
        ):
            if self._finish_line() and self.last_point is not None:
                _later(self.on_move, self.last_point, None)
            return True
        return super().on_key(key, event)

    last_point = None

    def on_move(self, point, event):
        if self._closed or self.placed or self.parent is None:
            return
        self.last_point = point
        if not self.line_done:
            if not self.points:
                return
            if len(self.points) >= 2 and self._far_out(point):
                if not self._finish_line():
                    return
            else:
                local = _straighten(self.points[-1], drawing.page_to_local(self.parent, point))
                self._draw_line(local)
                return
        local = drawing.page_to_local(self.parent, point)
        p1, p2 = self.points[0], self.points[1]
        line = core.section_line(p1, p2, local, self.page.ProjectionType)
        if line is None:
            return
        side = (
            1
            if line["n"][0] * (local[0] - line["mid"][0])
            + line["n"][1] * (local[1] - line["mid"][1])
            >= 0
            else -1
        )
        position = core.section_position(drawing.view_position(self.parent), line, point)
        if self.section is None or side != self.side:
            label = self.label.text().strip() if self.section is not None else ""
            self._drop()
            try:
                self.section = drawing.add_section(
                    self.parent,
                    p1,
                    p2,
                    local,
                    position,
                    label=label or None,
                    points=self.points,
                    depth=self._depth_value(),
                )
            except drawing.DrawingError as exc:
                self.message.setText(str(exc))
                self.section = None
                return
            self.side = side
            if not self.hatch.isChecked():
                drawing_cut.set_hatched(self.section, False)
            self._cut_rows()
            if self.style.currentText() != drawing.style_of(self.section):
                drawing.set_view_style(self.section, self.style.currentText())
            if not self.show_label.isChecked():
                drawing.set_view_label(self.section, shown=False)
            _apply_auto_marks(self)
            self._sync_fields()
            self.schedule()
        else:
            self.section.X = position[0]
            self.section.Y = position[1]

    def _sync_fields(self):
        self.label.blockSignals(True)
        self.label.setText(self.section.SectionSymbol)
        self.label.blockSignals(False)
        self.scale.blockSignals(True)
        self.scale.setEditText(core.format_scale(drawing.scale_of(self.section)))
        self.scale.blockSignals(False)
        self.kind.setText(_section_kind(self.section))

    def _drop(self):
        if self.section is not None and drawing.alive(self.section):
            doomed = drawing.dependents(self.section)
            helpers = [
                h
                for h in (
                    drawing._get(self.section, "CuttingToolWireObject", None),
                    drawing._get(self.section, "Fission180DepthClip", None),
                )
                if drawing.alive(h)
            ]
            for obj in doomed:
                try:
                    if obj in list(self.page.Views):
                        self.page.removeView(obj)
                except Exception:
                    pass
                self.doc.removeObject(obj.Name)
            for helper in helpers:
                self.doc.removeObject(helper.Name)
        self.section = None

    def _label(self, text):
        text = text.strip().upper()
        if self.section is None or not text:
            return
        owner = drawing.label_owner(self.page, text, but=self.section)
        if owner:
            # (two views of one drawing with one letter: which A-A is meant?)
            self.message.setText(tr("{view} already has the letter {letter}: choose another.", view=owner, letter=text))
            return
        self.message.setText("")
        self.section.SectionSymbol = text
        self.section.Label = drawing.section_caption(text)
        drawing.apply_caption(self.section)
        self.schedule()

    def _scale(self, text):
        value = core.parse_scale(text)
        if self.section is None or value is None:
            return
        drawing.set_scale(self.section, value)
        self.schedule()

    def _style(self, *_args):
        if self.section is None or self._closed:
            return
        drawing.set_view_style(self.section, self.style.currentText())
        self.schedule()

    def _depth_value(self):
        mode = self.depth.currentText()
        try:
            value = from_units(typed_number.plain(self.distance.text()), self.page)
        except ValueError:
            value = 0.0
        return (mode, value)

    def _no_depth(self):
        """Why what is typed is no distance."""
        try:
            typed_number.plain(self.distance.text())
        except ValueError as exc:
            if "can mean" in str(exc):
                return str(exc)
        return tr("Type how far behind the cut the section shows (more than 0).")

    def _depth(self, *_args):
        if self._closed:
            return
        self._depth_rows()
        if self.section is None:
            return
        mode, value = self._depth_value()
        if mode == "Distance" and value <= 0:
            self.message.setText(self._no_depth())
            return
        try:
            drawing.set_section_depth(self.section, mode, value)
            self.message.setText("")
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            return
        except Exception as exc:
            warn("section depth: %s" % exc)
            return
        self.schedule()

    def _cut_rows(self):
        """One row per part the section shows, ticked when it is cut (none with one part)."""
        rows = drawing_cut.parts_of(self.section) if self.section is not None else []
        rows = rows if len(rows) > 1 else []
        uncut = set(drawing_cut.uncut_names(self.section)) if rows else set()
        self.cut_list.blockSignals(True)
        self.cut_list.clear()
        for row in rows:
            count = len(row["bodies"])
            text = row["label"] + (" (%d)" % count if count > 1 else "")
            item = QtWidgets.QListWidgetItem(text)
            item.setFlags(QtCore.Qt.ItemIsEnabled | QtCore.Qt.ItemIsUserCheckable)
            whole = all(b.Name in uncut for b in row["bodies"])
            item.setCheckState(QtCore.Qt.Unchecked if whole else QtCore.Qt.Checked)
            item.setData(QtCore.Qt.UserRole, [b.Name for b in row["bodies"]])
            self.cut_list.addItem(item)
        self.cut_list.blockSignals(False)
        try:
            self.layout.setRowVisible(self.cut_list, bool(rows))
        except Exception:
            self.cut_list.setVisible(bool(rows))

    def _cut_changed(self, *_args):
        if self._closed or self.section is None:
            return
        names = []
        for i in range(self.cut_list.count()):
            item = self.cut_list.item(i)
            if item.checkState() != QtCore.Qt.Checked:
                names += list(item.data(QtCore.Qt.UserRole))
        try:
            drawing_cut.set_uncut(self.section, names)
            self.message.setText("")
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            self._cut_rows()
            return
        except Exception as exc:
            warn("objects to cut: %s" % exc)
            return
        self.schedule()

    def _hatch(self, on):
        if self.section is None:
            return
        drawing_cut.set_hatched(self.section, bool(on))
        self.schedule()

    def accept(self):
        if self.section is None:
            self.message.setText(tr("Draw the cut line and place the section view first."))
            return False
        mode, value = self._depth_value()
        if mode == "Distance" and value <= 0:
            self.message.setText(self._no_depth())
            return False
        return super().accept()


# ------------------------------------------------------------------ view label and centre marks
def _label_rows(panel, view, with_text=True):
    """Fusion's View Label: its text and whether it shows (the "Show" box). A section's
    or detail's label follows its letter (with_text False: only the box)."""
    text = None
    if with_text:
        text = QtWidgets.QLineEdit(drawing.view_label(view) if view is not None else "")
        text.setObjectName("Fission180ViewLabel")
        panel.layout.addRow(tr("View label"), text)
    shown = QtWidgets.QCheckBox(tr("Show the view label"))
    shown.setObjectName("Fission180ViewLabelShown")
    shown.setChecked(drawing.label_shown(view) if view is not None else not with_text)
    panel.layout.addRow(shown)

    def changed(*_args):
        target = panel.target_view()
        if target is None or panel._closed:
            return
        drawing.set_view_label(
            target, text=text.text() if text is not None else None, shown=shown.isChecked()
        )
        panel.schedule()

    if text is not None:
        text.textEdited.connect(changed)
    shown.toggled.connect(changed)
    panel.label_text = text
    return shown


def _auto_mark_rows(panel, view):
    """Fusion's Automated Center Marks and Center Lines: which round features of the
    view get them."""
    settings = drawing.auto_mark_settings(view) if view is not None else {}
    row = QtWidgets.QWidget()
    # (two rows: three boxes side by side made the dialog wider than the room beside the sheet,
    # and its right side lay outside the window)
    layout = QtWidgets.QGridLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    boxes = {}
    for key, text in (("holes", tr("Holes")), ("cuts", tr("Round Cuts")), ("extrudes", tr("Round Extrudes"))):
        box = QtWidgets.QCheckBox(text)
        box.setObjectName("Fission180AutoMarks_" + key)
        box.setChecked(bool(settings.get(key)))
        box.toggled.connect(lambda _on, p=panel: _apply_auto_marks(p))
        layout.addWidget(box, *divmod(len(boxes), 2))
        boxes[key] = box
    panel.layout.addRow(tr("Center marks"), row)
    panel.thread_edges = None
    if view is None or view.TypeId != drawing.DETAIL:  # (TechDraw's details show none)
        from . import drawing_threads

        box = QtWidgets.QCheckBox(tr("Thread Edges"))
        box.setObjectName("Fission180ThreadEdges")
        box.setChecked(drawing_threads.shown(view) if view is not None else True)
        box.toggled.connect(lambda _on, p=panel: _apply_thread_edges(p))
        panel.layout.addRow(box)
        panel.thread_edges = box
    return boxes


def _apply_thread_edges(panel):
    """Fusion's Thread Edges: the lines of threads that are not modeled."""
    try:
        from . import drawing_threads

        target = panel.target_view()
        box = panel.thread_edges
        if target is None or box is None or panel._closed:
            return
        if box.isChecked() != drawing_threads.shown(target):
            drawing_threads.set_shown(target, box.isChecked())
            panel.schedule()
    except Exception as exc:
        warn("thread edges: %s" % exc)


def _apply_auto_marks(panel):
    _apply_thread_edges(panel)
    try:
        target = panel.target_view()
        if target is None or panel._closed:
            return
        settings = {k: b.isChecked() for k, b in panel.auto_boxes.items()}
        if settings == drawing.auto_mark_settings(target) and not any(settings.values()):
            return
        drawing.set_auto_marks(target, settings)
        panel.schedule()
    except Exception as exc:
        warn("centre marks: %s" % exc)


def _straighten(p1, p2, degrees=3.0):
    """A cut line within a few degrees of level or upright becomes exactly so."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    angle = math.degrees(math.atan2(dy, dx)) % 180.0
    if min(angle, 180.0 - angle) < degrees:
        return (p2[0], p1[1])
    if abs(angle - 90.0) < degrees:
        return (p1[0], p2[1])
    return p2


def _selected_views(page):
    found = []
    try:
        for sel in Gui.Selection.getSelectionEx():
            obj = sel.Object
            if (
                drawing.is_view(obj)
                and drawing.same(drawing.page_of(obj), page)
                and obj.Name not in [f.Name for f in found]
            ):
                found.append(obj)
    except Exception:
        pass
    return found


# ------------------------------------------------------------------ Detail View
class DetailPanel(DrawingPanel):
    """Fusion's Detail View: click the circle's centre, then its size, then place the
    detail (twice the parent's scale)."""

    title = tr("Detail View")
    icon = "dw_detail_view"

    def __init__(self, page, detail=None):
        super().__init__(page, tr("Detail View") if detail is None else tr("Edit View"))
        self.parent = None
        self.centre = None
        self.radius = None
        self.detail = detail
        self.placed = detail is not None
        self.label = QtWidgets.QLineEdit(detail.Reference if detail is not None else "")
        self.label.setObjectName("Fission180DrawingLabel")
        self.scale = _combo(
            core.scale_choices(),
            core.format_scale(drawing.scale_of(detail)) if detail is not None else "",
            True,
        )
        self.style = _combo(
            core.STYLES, drawing.style_of(detail) if detail is not None else core.STYLES[0]
        )
        self.style.setObjectName("Fission180DrawingStyle")
        self.layout.addRow(tr("Label", about="the text at a view"), self.label)
        self.layout.addRow(tr("Scale", about="of a drawing, like 1:2"), self.scale)
        self.layout.addRow(tr("Style"), self.style)
        self.show_label = _label_rows(self, detail, with_text=False)
        self.auto_boxes = _auto_mark_rows(self, detail)
        self.label.textChanged.connect(self._label)
        self.scale.currentTextChanged.connect(self._scale)
        self.style.currentTextChanged.connect(self._style)
        self.finish_layout()
        if detail is not None:
            self.say(tr("Change the options, then OK."))
        else:
            preselected = _selected_views(page)
            if len(preselected) == 1:
                self._parent(preselected[0])
            else:
                self.say(tr("Click the view to take the detail from."))

    def target_view(self):
        return self.detail

    def _style(self, *_args):
        if self.detail is None or self._closed:
            return
        drawing.set_view_style(self.detail, self.style.currentText())
        self.schedule()

    def _parent(self, view):
        self.parent = view
        self.message.setText("")
        self.say(tr("Click the centre of the detail circle."))

    def on_press(self, point, event):
        if self.placed:
            return True
        if self.parent is None:
            view = view_at(self.page, point)
            if view is None:
                self.message.setText(tr("Click on a view."))
                return True
            self._parent(view)
            return True
        local = drawing.page_to_local(self.parent, point)
        if self.centre is None:
            self.centre = snap_point(self.parent, local, self.tolerance())
            self.message.setText("")
            self.say(tr("Move out and click to set the size of the circle."))
            return True
        if self.radius is None:
            radius = math.hypot(local[0] - self.centre[0], local[1] - self.centre[1])
            if radius < 1e-3:
                self.message.setText(tr("Move away from the centre to give the circle a size."))
                return True
            if not drawing._circle_shows_part(self.parent, self.centre, radius):
                # (TechDraw made an invalid detail view of such a circle: a red view)
                self.message.setText(
                    tr("The circle shows nothing of the part: click its centre again, over the "
                    "part's lines.")
                )
                self.centre = None
                self.clear_overlay()
                self.say(tr("Click the centre of the detail circle."))
                return True
            self.message.setText("")
            self.radius = radius
            self.clear_overlay()
            self.say(tr("Move the detail view where you want it and click to place it."))
            self.on_move(point, event)
            return True
        self.placed = True
        self.say(tr("Change the options, then OK."))
        return True

    def on_move(self, point, event):
        if self._closed or self.placed or self.parent is None or self.centre is None:
            return
        if self.radius is None:
            self.clear_overlay()
            local = drawing.page_to_local(self.parent, point)
            r = math.hypot(local[0] - self.centre[0], local[1] - self.centre[1])
            s = drawing.scale_of(self.parent)
            self.overlay_circle(drawing.local_to_page(self.parent, self.centre), r * s)
            return
        if self.detail is None:
            self.detail = drawing.add_detail(self.parent, self.centre, self.radius, point)
            if self.style.currentText() != drawing.style_of(self.detail):
                drawing.set_view_style(self.detail, self.style.currentText())
            if not self.show_label.isChecked():
                drawing.set_view_label(self.detail, shown=False)
            _apply_auto_marks(self)
            self.label.blockSignals(True)
            self.label.setText(self.detail.Reference)
            self.label.blockSignals(False)
            self.scale.blockSignals(True)
            self.scale.setEditText(core.format_scale(drawing.scale_of(self.detail)))
            self.scale.blockSignals(False)
            self.schedule()
        else:
            self.detail.X = point[0]
            self.detail.Y = point[1]

    def _label(self, text):
        text = text.strip().upper()
        if self.detail is None or not text:
            return
        owner = drawing.label_owner(self.page, text, but=self.detail)
        if owner:
            self.message.setText(tr("{view} already has the letter {letter}: choose another.", view=owner, letter=text))
            return
        self.message.setText("")
        self.detail.Reference = text
        self.detail.Label = drawing.detail_caption(self.detail)
        drawing.apply_caption(self.detail)
        self.schedule()

    def _scale(self, text):
        value = core.parse_scale(text)
        if self.detail is None or value is None:
            return
        drawing.set_scale(self.detail, value)
        self.schedule()

    def accept(self):
        if self.detail is None:
            self.message.setText(tr("Click the circle's centre and size, then place the detail."))
            return False
        return super().accept()


# ------------------------------------------------------------------ Break View
class BreakPanel(DrawingPanel):
    """Fusion's Break View: click a view, then the two ends of the part to take out; the
    direction (across or up) follows the view's longer side."""

    title = tr("Break View")
    icon = "dw_break_view"

    def __init__(self, page):
        super().__init__(page, tr("Break View"))
        self.view = None
        self.a = None
        self.broken = None
        self.gap = LengthBox(page, 1.0, 100.0, 10.0)
        self.gap.setObjectName("Fission180DrawingGap")
        self.layout.addRow(tr("Gap", about="between the two halves of a broken view"), self.gap)
        self.gap.valueChanged.connect(self._gap)
        self.finish_layout()
        self.say(tr("Click the view to break."))

    def on_press(self, point, event):
        if self.broken is not None:
            return True
        if self.view is None:
            view = view_at(self.page, point)
            if view is None:
                self.message.setText(tr("Click on a view."))
                return True
            if view.TypeId in (drawing.DETAIL, drawing.BROKEN):
                self.message.setText(tr("Pick a base, projected or section view."))
                return True
            self.view = view
            self.message.setText("")
            self.say(tr("Click where the break starts."))
            return True
        local = drawing.page_to_local(self.view, point)
        if self.a is None:
            self.a = local
            self.say(tr("Click where the break ends."))
            return True
        try:
            self.broken = drawing.add_break(self.view, self.a, local, self.gap.mm())
        except drawing.DrawingError as exc:
            # (both ends are clicked again: a first one off the part refused every second one)
            self.a = None
            self.clear_overlay()
            self.message.setText(str(exc))
            self.say(tr("Click where the break starts."))
            return True
        self.message.setText("")
        self.clear_overlay()
        self.say(tr("Change the gap, then OK."))
        self.schedule()
        return True

    def on_move(self, point, event):
        if self._closed or self.view is None or self.a is None or self.broken is not None:
            return
        self.clear_overlay()
        half_w, half_h = drawing.view_extent(self.view)
        x, y = drawing.view_position(self.view)
        local = drawing.page_to_local(self.view, point)
        horizontal = abs(local[0] - self.a[0]) >= abs(local[1] - self.a[1])
        for p in (self.a, local):
            q = drawing.local_to_page(self.view, p)
            if horizontal:
                self.overlay_line((q[0], y - half_h - 3), (q[0], y + half_h + 3))
            else:
                self.overlay_line((x - half_w - 3, q[1]), (x + half_w + 3, q[1]))

    def _gap(self, _value):
        if self.broken is not None:
            self.broken.Gap = self.gap.mm()
            self.schedule()

    def accept(self):
        if self.broken is None:
            self.message.setText(tr("Click the view and the two ends of the break first."))
            return False
        return super().accept()


# ------------------------------------------------------------------ centre marks and lines
class CenterMarkPanel(DrawingPanel):
    """Fusion's Center Mark: click circles and arcs; each gets a mark. Esc or OK ends."""

    title = tr("Center Mark")
    icon = "dw_center_mark"

    def __init__(self, page):
        super().__init__(page, tr("Center Mark"))
        self.made = []
        self.finish_layout()
        self.say(tr("Click circles or arcs on the views; Enter or Esc when done."))

    def on_press(self, point, event):
        view, name, _local = pick_at(
            self.page, point, self.tolerance(), want_vertex=False, curve="circle"
        )
        info = drawing.edge_info(view, name) if view is not None and name else None
        if info is None or info["kind"] not in ("circle", "arc"):
            self.message.setText(tr("Click on a circle or an arc."))
            return True
        self.message.setText("")
        if any(
            abs(m["c"][0] - info["center"][0]) < 1e-6 and abs(m["c"][1] - info["center"][1]) < 1e-6
            for m in drawing.center_marks(view)
        ):
            self.message.setText(tr("That circle already has a centre mark."))
            return True
        drawing.add_center_mark(view, name)
        self.made.append(view.Name)
        view.requestPaint()
        self.say(
            trn("{n} centre mark. Click more, or Enter / Esc.", "{n} centre marks. Click more, or Enter / Esc.", len(self.made))
        )
        self.schedule()
        return True

    def escape(self):
        taskui.press_dialog_button("accept")


class CenterlinePanel(DrawingPanel):
    """Fusion's Centerline: click two parallel edges; the line goes midway between them."""

    title = tr("Centerline")
    icon = "dw_centerline"

    def __init__(self, page):
        super().__init__(page, "Centerline")
        self.first = None
        self.made = 0
        self.finish_layout()
        self.say(tr("Click the first of two edges that run side by side."))

    def on_press(self, point, event):
        view, name, _local = pick_at(
            self.page, point, self.tolerance(), want_vertex=False, curve="line"
        )
        info = drawing.edge_info(view, name) if view is not None and name else None
        if info is None or info["kind"] != "line":
            self.message.setText(tr("Click a straight edge."))
            return True
        self.message.setText("")
        if self.first is None or self.first[0] is not view:
            self.first = (view, name)
            self.say(tr("Click the second edge."))
            return True
        try:
            drawing.add_centerline(view, self.first[1], name)
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            return True
        self.first = None
        self.made += 1
        self.say(tr("Centreline added. Click two more edges, or Enter / Esc."))
        self.schedule()
        return True

    def escape(self):
        taskui.press_dialog_button("accept")


# ------------------------------------------------------------------ Dimension
class DimensionPanel(DrawingPanel):
    """Fusion's Dimension: click an edge, a circle, or two things; the dimension follows
    the mouse; a click on the sheet places it. The command stays for the next one."""

    title = tr("Dimension")
    icon = "dw_dimension"
    FORCED = {
        "linear": ("DistanceX", "DistanceY"),
        "aligned": ("Distance",),
        "angular": ("Angle",),
        "radius": ("Radius",),
        "diameter": ("Diameter",),
    }

    def __init__(self, page, forced=None):
        super().__init__(page, tr("Dimension"))
        self.forced = forced
        self.picks = []  # [(view, name, info)]
        self.dim = None
        self.made = []
        self.finish_layout()
        self.say(self._first_hint())

    def _first_hint(self):
        return {
            "radius": tr("Click an arc or a circle."),
            "diameter": tr("Click a circle or an arc."),
            "angular": tr("Click two straight edges."),
        }.get(self.forced, tr("Click an edge, a circle, or a point; Esc when done."))

    def on_press(self, point, event):
        view, name, local = pick_at(self.page, point, self.tolerance())
        if name is not None and drawing.is_isometric(view):
            self.message.setText(
                tr("An isometric view cannot be dimensioned: its lengths are drawn shorter "
                "than they are. Dimension a front, top or side view.")
            )
            return True
        if (
            name is not None
            and (not self.picks or drawing.same(self.picks[0][0], view))
            and len(self.picks) < 2
        ):
            info = drawing.edge_info(view, name)
            if self.picks and name == self.picks[0][1]:
                # (a double click on an edge: it read 0, the distance from it to itself)
                self.message.setText(tr("Move away from the edge, then click to place the dimension."))
                return True
            if info is not None:
                self._pick(view, name, info, point)
                return True
        if name is not None and self.picks and not drawing.same(self.picks[0][0], view):
            self.message.setText(tr("A dimension measures within one view: pick from the same view."))
            return True
        if self.dim is not None:
            self._place(point)
            return True
        if not self.picks:
            self.message.setText(tr("Click on an edge, a circle or a point of a view."))
        return True

    def _pick(self, view, name, info, point):
        self.message.setText("")
        self.picks.append((view, name, info))
        Gui.Selection.addSelection(self.doc.Name, view.Name, name)
        self._rebuild(point)

    def _infer(self, place_local=None):
        # (horizontal and vertical are the paper's: as the picks lie on a turned view)
        turn = drawing.rotation_of(self.picks[0][0]) if self.picks else 0.0
        infos = [core.turned_info(p[2], turn) for p in self.picks]
        if place_local is not None:
            place_local = core.turned(place_local, turn)
        result = core.infer_dimension(infos, place_local)
        if "type" in result and self.forced:
            allowed = self.FORCED[self.forced]
            if result["type"] not in allowed:
                if self.forced == "linear" and result["type"] == "Distance":
                    result["type"] = "DistanceX"
                elif self.forced == "aligned" and result["type"] in ("DistanceX", "DistanceY"):
                    result["type"] = "Distance"
                elif self.forced == "radius" and result["type"] == "Diameter":
                    result["type"] = "Radius"
                elif self.forced == "diameter" and result["type"] == "Radius":
                    result["type"] = "Diameter"
                elif self.forced == "angular" and len(infos) < 2:
                    return {"need": "more"}
                else:
                    return {
                        "error": {
                            "linear": tr("That is not something a linear dimension measures."),
                            "aligned": tr("That is not something an aligned dimension measures."),
                            "angular": tr("That is not something an angular dimension measures."),
                            "radius": tr("That is not something a radius dimension measures."),
                            "diameter": tr("That is not something a diameter dimension measures."),
                        }[self.forced]
                    }
        return result

    def _refs(self, result):
        view = self.picks[0][0]
        refs = []
        for i, (_v, name, info) in enumerate(self.picks):
            if i in result.get("use_centers", []):
                centre = drawing.center_vertex(view, info["center"])
                if centre is None:
                    return None
                refs.append(centre)
            else:
                refs.append(name)
        return refs

    def _rebuild(self, point):
        view = self.picks[0][0]
        place_local = drawing.page_to_local(view, point)
        result = self._infer(place_local)
        if "error" in result:
            self.message.setText(result["error"])
            self._clear_picks(keep_message=True)
            return
        if "need" in result:
            self.say(tr("Click the second point or edge."))
            return
        refs = self._refs(result)
        if refs is None:
            self.message.setText(
                tr("Could not find that circle's centre point: pick its edge instead.")
            )
            self._clear_picks(keep_message=True)
            return
        self._drop_dim()
        try:
            self.dim = drawing.add_dimension(view, refs, result["type"], point)
        except Exception as exc:
            self.message.setText(str(exc))
            self._clear_picks(keep_message=True)
            return
        self.say(
            tr("Move the dimension where you want it and click to place it (or click a second edge).")
        )
        self.schedule()

    def on_move(self, point, event):
        if self._closed or self.dim is None or not drawing.alive(self.dim):
            return
        view = self.picks[0][0]
        result = self._infer(drawing.page_to_local(view, point))
        if "type" in result and result["type"] != self.dim.Type:
            self.dim.Type = result["type"]
            self.dim.FormatSpec = core.dimension_format(
                drawing.units_of(self.page), drawing.standard_of(self.page), result["type"]
            )
            self.schedule()
        drawing.place_dimension(self.dim, point)

    def _place(self, point):
        drawing.place_dimension(self.dim, point)
        self.doc.recompute()
        try:
            from . import drawing_dim_place

            if drawing_dim_place.set_beside(self.dim):  # (a short one's number has no room)
                self.doc.recompute()
        except Exception as exc:
            warn("place of a short dimension: %s" % exc)
        self.made.append(self.dim.Name)
        self.dim = None
        self.picks = []
        self.message.setText("")
        Gui.Selection.clearSelection()
        taskui._end_transaction(self.doc)
        self.doc.openTransaction("Dimension")
        self.say(tjoin(" ", [tr("Placed."), self._first_hint()]))

    def _drop_dim(self):
        if self.dim is not None and drawing.alive(self.dim):
            name = self.dim.Name
            try:
                self.page.removeView(self.dim)
            except Exception:
                pass
            self.doc.removeObject(name)
        self.dim = None

    def _clear_picks(self, keep_message=False):
        self._drop_dim()
        self.picks = []
        Gui.Selection.clearSelection()
        if not keep_message:
            self.message.setText("")

    def escape(self):
        if self.picks or self.dim is not None:
            self._clear_picks()
            self.say(self._first_hint())
            return
        taskui.press_dialog_button("accept")

    def accept(self):
        self._drop_dim()
        # Each dimension placed is a finished undo step of its own: what is open now only made
        # and dropped the one that followed the mouse. Kept, it was an undo step that did
        # nothing, and the next Ctrl+Z seemed not to work.
        taskui._end_transaction(self.doc, abort=True)
        return super().accept()


# ------------------------------------------------------------------ Text
class TextPanel(DrawingPanel):
    """Fusion's Text: click two corners of the text box, then type."""

    title = tr("Text")
    icon = "dw_text"

    def __init__(self, page, note=None):
        super().__init__(page, tr("Text") if note is None else tr("Edit Text"))
        self.corner = None
        self.note = note
        self.text = QtWidgets.QPlainTextEdit("\n".join(map(core.said_line, note.Text)) if note is not None else "")
        self.text.setObjectName("Fission180DrawingText")
        self.text.setMaximumHeight(90)
        self.size = LengthBox(
            page,
            1.0,
            50.0,
            float(note.TextSize) if note is not None else drawing_settings.text_height(page),
        )
        self.size.setObjectName("Fission180DrawingTextHeight")
        self.layout.addRow(tr("Text"), self.text)
        self.layout.addRow(tr("Height"), self.size)
        self.text.textChanged.connect(self._typed)
        self.size.valueChanged.connect(self._typed)
        self.finish_layout()
        self.say(
            tr("Click the first corner of the text box.")
            if note is None
            else tr("Change the text, then OK.")
        )

    def on_press(self, point, event):
        if self.note is not None:
            return True
        if self.corner is None:
            self.corner = point
            self.pressed = point
            self.say(tr("Click the opposite corner (or drag to it)."))
            return True
        return self._frame(point)

    pressed = None

    def on_release(self, point, event):
        """Fusion: the text box can also be dragged open."""
        start, self.pressed = self.pressed, None
        if self.note is None and start is not None and self.corner is not None:
            if math.hypot(point[0] - start[0], point[1] - start[1]) > 1.5:
                return self._frame(point)
        return True

    def _frame(self, point):
        x0, y0 = self.corner
        x1, y1 = point
        width = abs(x1 - x0)
        centre = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
        lines = self.text.toPlainText().splitlines() or ["Text"]
        self.note = drawing.add_text(self.page, lines, centre, self.size.mm(), width or None)
        self.clear_overlay()
        self.say(tr("Type the text, then OK."))
        self.schedule()
        try:
            self.text.setFocus()
            if not self.text.toPlainText():
                self.text.setPlainText("")
        except RuntimeError:
            pass
        return True

    def on_move(self, point, event):
        if self._closed or self.corner is None or self.note is not None:
            return
        self.clear_overlay()
        self.overlay_rect(self.corner[0], self.corner[1], point[0], point[1])

    def _typed(self, *_args):
        if self.note is None or self._closed:
            return
        lines = self.text.toPlainText().splitlines() or [""]
        self.note.Text = [core.note_line(line) for line in lines]
        self.note.TextSize = self.size.mm()
        self.schedule()

    def on_key(self, key, event):
        if key == QtCore.Qt.Key_Escape:
            _later(self.escape)
        return True

    def accept(self):
        if self.note is None:
            self.message.setText(tr("Click two corners of the text box first."))
            return False
        if not self.text.toPlainText().strip():
            self.message.setText(tr("Type some text (or Cancel)."))
            return False
        return super().accept()


# ------------------------------------------------------------------ Parts list and balloons
class TablePanel(DrawingPanel):
    """Fusion's Table (parts list): pick the view, then click where the table's top left
    corner goes; balloons appear on the view."""

    title = tr("Table")
    icon = "dw_table"

    def __init__(self, page):
        super().__init__(page, tr("Parts List"))
        if drawing.parts_list_of(page) is not None:
            raise drawing.DrawingError(tr("This drawing already has a parts list."))
        if not drawing.base_views(page):
            raise drawing.DrawingError(
                tr("Place a base view first: the parts list lists what it shows.")
            )
        self.view = _single_base(page)
        self.table = None
        self.layout_size = None
        self.finish_layout()
        if self.view is not None:
            self._use(self.view)
        else:
            self.say(tr("Click the view whose components the table lists."))

    def _use(self, view):
        self.view = view
        rows = drawing.parts_rows_for(view)
        layout = core.table_layout(rows, text=drawing_settings.table_text(self.page))
        self.layout_size = (layout["width"], layout["height"])
        self.say(tr("Move the table where you want it and click to place its top left corner."))

    def on_press(self, point, event):
        if self.table is not None:
            return True
        if self.view is None:
            view = view_at(self.page, point)
            if view is None:
                self.message.setText(tr("Click on a view."))
                return True
            self._use(view)
            return True
        try:
            point = drawing_tools.corner_inside(self.page, point, self.layout_size)
            self.table, balloons = drawing.add_parts_list(self.page, self.view, point)
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))
            return True
        self.clear_overlay()
        rows = drawing.table_rows(self.table)
        self.say(
            trn(
                "Parts list with {n} row and {balloons}. OK to finish.",
                "Parts list with {n} rows and {balloons}. OK to finish.",
                len(rows),
                balloons=trn("{n} balloon", "{n} balloons", len(balloons)),
            )
        )
        have = {b.Text for b in balloons}
        without = [str(r["PartNumber"]) for r in rows if str(r["Item"]) not in have]
        if without:
            # (never a row without its balloon and no word about it)
            self.message.setText(
                trn(
                    "No balloon for {parts}: this view does not show it (hidden behind other "
                    "parts). Use TABLES > Balloon on a view that does.",
                    "No balloon for {parts}: this view does not show them (hidden behind other "
                    "parts). Use TABLES > Balloon on a view that does.",
                    len(without),
                    parts=", ".join(without),
                )
            )
        self.schedule()
        return True

    def on_move(self, point, event):
        if self._closed or self.view is None or self.table is not None or self.layout_size is None:
            return
        self.clear_overlay()
        w, h = self.layout_size
        point = drawing_tools.corner_inside(self.page, point, self.layout_size)
        self.overlay_rect(point[0], point[1], point[0] + w, point[1] - h)

    def accept(self):
        if self.table is None:
            self.message.setText(tr("Click where the table goes first."))
            return False
        return super().accept()


class PartsListPanel(TablePanel):
    """TABLES > Parts List (Fusion has it beside Table, whose dialog starts on Parts List
    too): the same command under the name the book uses."""

    title = tr("Parts List")


class BalloonPanel(DrawingPanel):
    """Fusion's Balloon: click a component's edge on a view, then where the balloon
    goes; its number is the component's item in the parts list."""

    title = tr("Balloon")
    icon = "dw_balloon"

    def __init__(self, page):
        super().__init__(page, "Balloon")
        if drawing.parts_list_of(page) is None:
            raise drawing.DrawingError(
                tr("Balloons number the parts list's rows: make the parts list first "
                "(TABLES > Parts List).")
            )
        self.origin = None
        self.made = []
        self.finish_layout()
        self.say(tr("Click an edge of a component on a view."))

    def on_press(self, point, event):
        if self.origin is None:
            view, name, local = pick_at(self.page, point, self.tolerance(), want_vertex=False)
            if view is None or name is None:
                self.message.setText(tr("Click on an edge of a component."))
                return True
            reach = self.tolerance() / (drawing.scale_of(view) or 1.0)
            body = drawing.component_near(view, local, reach)
            item = drawing.item_for_body(self.page, body) if body is not None else None
            if item is None:
                self.message.setText(tr("That is not one of the parts list's components."))
                return True
            self.message.setText("")
            self.origin = (view, point, item)
            self.say(tr("Click where balloon {item} goes.", item=item))
            return True
        view, origin, item = self.origin
        self.made.append(drawing.add_balloon_at(view, origin, point, item).Name)
        self.origin = None
        self.clear_overlay()
        self.say(tr("Balloon {item} placed. Click the next component, or Enter / Esc.", item=item))
        self.schedule()
        return True

    def on_move(self, point, event):
        if self._closed or self.origin is None:
            return
        self.clear_overlay()
        self.overlay_line(self.origin[1], point, dashed=False)
        self.overlay_circle(point, 4.0)

    def escape(self):
        if self.origin is not None:
            self.origin = None
            self.clear_overlay()
            self.say(tr("Click an edge of a component on a view."))
            return
        taskui.press_dialog_button("accept")


# ------------------------------------------------------------------ editing views, title block
class EditViewPanel(DrawingPanel):
    """Fusion's Drawing View dialog for a projected, auxiliary or broken view: Style and
    Scale (the views projected from it follow; set here, the view keeps them when its
    parent's change, as Fusion's overrides do), a broken view's Gap, the label and centre
    marks."""

    title = tr("Edit View")
    icon = "dw_base_view"

    def __init__(self, page, view):
        super().__init__(page, tr("Edit View"))
        self.view = view
        self.style = _combo(core.STYLES, drawing.style_of(view))
        self.style.setObjectName("Fission180DrawingStyle")
        self.layout.addRow(tr("Style"), self.style)
        self.style.currentTextChanged.connect(self._style)
        self.scale = _combo(core.scale_choices(), core.format_scale(drawing.scale_of(view)), True)
        self.scale.setObjectName("Fission180DrawingScale")
        self.layout.addRow(tr("Scale", about="of a drawing, like 1:2"), self.scale)
        self.scale.currentTextChanged.connect(self._scale)
        self.gap = None
        if view.TypeId == drawing.BROKEN:
            self.gap = LengthBox(page, 1.0, 100.0, float(view.Gap))
            self.layout.addRow(tr("Gap", about="between the two halves of a broken view"), self.gap)
            self.gap.valueChanged.connect(self._gap)
        self.show_label = _label_rows(self, view)
        self.auto_boxes = _auto_mark_rows(self, view)
        self.finish_layout()
        self.say(tr("Change the options, then OK."))

    def target_view(self):
        return self.view

    def _style(self, *_args):
        drawing.set_view_style(self.view, self.style.currentText())
        self.schedule()

    def _scale(self, text):
        if self._closed:
            return
        value = core.parse_scale(text)
        if value is None:
            self.message.setText(tr("Type a scale like 1:2 or 2:1."))
            return
        self.message.setText("")
        drawing.set_scale(self.view, value)
        self.schedule()

    def _gap(self, _value):
        self.view.Gap = self.gap.mm()
        self.schedule()


def edit_view(view):
    """Double-click on a view: the right dialog for it (Fusion: the Drawing View dialog)."""
    if not commands.finish_open_dialog():
        return None
    page = drawing.page_of(view)
    if page is None:
        return None
    if drawing.kind(view) == "BaseView":
        return _open_panel(lambda: BaseViewPanel(page, view), "edit view")  # no-tr
    if drawing.is_section(view):
        return _open_panel(lambda: SectionPanel(page, view), "edit view")  # no-tr
    if view.TypeId == drawing.DETAIL:
        return _open_panel(lambda: DetailPanel(page, view), "edit view")  # no-tr
    return _open_panel(lambda: EditViewPanel(page, view), "edit view")  # no-tr


class TitleBlockPanel(DrawingPanel):
    """Fusion: double-click the title block to fill it in. A field typed here stops
    following the design."""

    title = tr("Title Block")
    icon = "dw_title_block"

    def __init__(self, page):
        super().__init__(page, tr("Edit Title Block"))
        if drawing.title_template(page) is None or not getattr(page, "Fission180TitleBlock", True):
            raise drawing.DrawingError(tr("This sheet has no title block."))
        values = drawing.title(page)
        self.fields = {}
        # (a layout of its own: its fields in its order, those a person added too)
        layout = drawing.layout_of(page)
        captions = {c[0]: str(c[1]).strip().capitalize() for c in (layout or {}).get("cells", [])}
        for key in core.layout_keys(layout) if layout else core.TITLE_KEYS:
            field = QtWidgets.QLineEdit(values.get(key, ""))
            field.setObjectName("Fission180Title_" + key)
            self.fields[key] = field
            caption = core.TITLE_CAPTIONS.get(key) or captions.get(key) or key
            self.layout.addRow(caption, field)
            field.textEdited.connect(lambda text, k=key: self._edited(k, text))
        logo = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(logo)
        row.setContentsMargins(0, 0, 0, 0)
        self.logo_button = QtWidgets.QPushButton(tr("Choose..."))
        self.logo_button.setObjectName("Fission180TitleLogo")
        self.logo_button.setToolTip(tr("A picture of your own in the title block (PNG, JPEG...)"))
        self.logo_button.clicked.connect(lambda: self.choose_logo())
        self.no_logo_button = QtWidgets.QPushButton(tr("Remove"))
        self.no_logo_button.setObjectName("Fission180TitleNoLogo")
        self.no_logo_button.clicked.connect(lambda: self.set_logo(None))
        self.no_logo_button.setEnabled(bool((layout or {}).get("logo")))
        row.addWidget(self.logo_button)
        row.addWidget(self.no_logo_button)
        self.layout.addRow(tr("Logo"), logo)
        self.finish_layout()
        self.say(tr("Type into the fields; OK keeps them."))

    def _edited(self, key, text):
        from . import drawing_sheets

        drawing_sheets.set_title_everywhere(self.page, {key: text})
        self.schedule()

    def choose_logo(self):
        path, _kind = QtWidgets.QFileDialog.getOpenFileName(
            self.form, tr("Logo"), "", tr("Pictures (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.svg *.webp)")
        )
        if path:
            self.set_logo(path)

    def set_logo(self, path):
        """The picture of a file as the drawing's logo, on every sheet (None: no logo)."""
        from . import drawing_sheets

        try:
            logo = drawing_sheets.logo_from(path) if path else None
            drawing_sheets.set_logo(self.page, logo)
            self.message.setText("")
            self.no_logo_button.setEnabled(logo is not None)
            self.schedule()
        except (ValueError, OSError, drawing.DrawingError) as exc:
            self.message.setText(str(exc))
        except Exception as exc:
            self.message.setText(tr("The logo could not be used: {error}", error=str(exc)))
            warn("logo: %s" % exc)

    @classmethod
    def start(cls, page):
        if not commands.finish_open_dialog():
            return None
        return _open_panel(lambda: cls(page), "title block")  # no-tr


# ------------------------------------------------------------------ delete
def delete_selected():
    page = active_page()
    if page is None:
        return False
    if Gui.Control.activeDialog():
        commands.tell(tr("Finish the open command first (OK or Cancel), then delete."))
        return False
    targets = []
    for sel in Gui.Selection.getSelectionEx("", 0):
        obj = sel.Object
        owner = drawing.page_of(obj)
        if owner is not None and owner.Name == page.Name and obj.Name != page.Name:
            if obj.Name not in [t.Name for t in targets]:
                targets.append(obj)
    if not targets:
        log(
            "delete: nothing of %s in the selection %s"
            % (
                page.Name,
                [(x.ObjectName, x.SubElementNames) for x in Gui.Selection.getSelectionEx("", 0)],
            )
        )
        commands.tell(tr("Select views, dimensions, text or balloons on the sheet, then Delete."))
        return False
    doc = page.Document
    Gui.Selection.clearSelection()
    doc.openTransaction("Delete")
    try:
        removed = drawing.delete_objects(doc, targets)
    except Exception as exc:
        taskui._end_transaction(doc, abort=True)
        warn("drawing delete: %s" % exc)
        return False
    taskui._end_transaction(doc)
    doc.recompute()
    log("deleted from %s: %s" % (page.Label, ", ".join(removed)))
    return True


# ------------------------------------------------------------------ export
class ExportDialog(QtWidgets.QDialog):
    """Export PDF / DXF: a name, a folder and whether to open the file afterwards."""

    last = None

    def __init__(self, page, kind):
        super().__init__(Gui.getMainWindow())
        type(self).last = self
        self.page = page
        self.kind = kind
        self.setObjectName("Fission180DrawingExport")
        self.setWindowTitle(tr("Export {format}", format=kind.upper()))
        from . import drawing_sheets

        layout = QtWidgets.QFormLayout(self)
        self.name = QtWidgets.QLineEdit(drawing_sheets.main_page(page).Label)
        self.name.setObjectName("Fission180DrawingExportName")
        # Fusion: All Sheets in one PDF, or the current sheet; a DXF per sheet
        self.sheets = _combo([tr("All Sheets"), tr("Current Sheet")])
        self.sheets.setObjectName("Fission180DrawingExportSheets")
        self.folder = QtWidgets.QLineEdit(_default_folder(page.Document))
        self.folder.setObjectName("Fission180DrawingExportFolder")
        browse = QtWidgets.QPushButton(tr("Browse..."))
        browse.clicked.connect(self._browse)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        self.open_after = QtWidgets.QCheckBox(tr("Open the {format} afterwards", format=kind.upper()))
        self.open_after.setChecked(kind == "pdf")
        self.open_after.setObjectName("Fission180DrawingExportOpen")
        from . import export_ui

        if not export_ui.DESKTOP:  # (the Quest: no program opens it in front of you; the message says where it is)
            self.open_after.setChecked(False)
            self.open_after.hide()
        self.message = QtWidgets.QLabel("")
        self.message.setWordWrap(True)
        self.message.setStyleSheet("color: #ff8a80;")
        layout.addRow(tr("Name"), self.name)
        layout.addRow(tr("Sheets"), self.sheets)
        layout.addRow(tr("Location"), row)
        layout.addRow(self.open_after)
        layout.addRow(self.message)
        buttons = QtWidgets.QDialogButtonBox()
        self.export_button = buttons.addButton(tr("Export"), QtWidgets.QDialogButtonBox.AcceptRole)
        self.export_button.setObjectName("Fission180DrawingExportButton")
        cancel = buttons.addButton(QtWidgets.QDialogButtonBox.Cancel)
        self.export_button.clicked.connect(self._export)
        cancel.clicked.connect(self.reject)
        layout.addRow(buttons)
        self.path = None
        self.paths = []

    def _report(self, which):
        """What the PDF / DXF leaves out of the drawing (export_report_ui: a short message,
        nothing when nothing is lost). Never raises."""
        try:
            from . import export_report_ui, export_ui

            if self.report_kind is None:
                return  # (a table's CSV: nothing of the sheet is in it to lose)
            export_report_ui.report_losses(
                self.page.Document,
                self.page,
                "drawing_" + (self.report_kind or self.kind),
                export_ui.files_label(self.paths),
                which=which,
            )
        except Exception as exc:
            warn("drawing export report: %s" % exc)

    report_kind = ""  # "" = the dialog's kind; a DWG is its DXF converted: "dxf"

    def _write(self, path, which):
        """Write the file(s); the paths written (drawing_export_ui's dialogs override)."""
        from . import drawing_sheets

        if self.kind == "pdf":
            drawing_sheets.export_pdf(self.page, path, which)
            return [path]
        return drawing_sheets.export_dxf(self.page, path, which)

    def _browse(self):
        try:
            folder = QtWidgets.QFileDialog.getExistingDirectory(
                self, tr("Location"), self.folder.text()
            )
            if folder:
                self.folder.setText(folder)
        except Exception as exc:
            warn("export folder: %s" % exc)

    def _export(self):
        try:
            name = self.name.text().strip()
            folder = os.path.expanduser(self.folder.text().strip())
            if not name:
                self.message.setText(tr("Give the file a name."))
                return
            if not folder:
                self.message.setText(tr("Choose where the file goes."))
                return
            if not name.lower().endswith("." + self.kind):
                name += "." + self.kind
            path = os.path.join(folder, name)
            if not os.path.isdir(folder):
                self.message.setText(
                    tr("There is no folder {folder}: choose one that exists (Browse...).", folder=folder)
                )
                return
            which = "all" if self.sheets.currentIndex() == 0 else "current"
            self.paths = self._write(path, which)
            path = self.paths[0]
            self.path = path
            log("exported %s" % ", ".join(self.paths))
            if self.open_after.isChecked():
                OPENER["open"](path)
            self.accept()
            commands.tell(tr("Exported {file}", file=path))
            self._report(which)
        except drawing.DrawingError as exc:
            self.message.setText(str(exc))  # (a refusal that says what to do: no error)
        except Exception as exc:
            self.message.setText(tr("Could not export: {error}", error=os_files.problem(exc)))
            warn("export %s: %s" % (self.kind, exc))


def _default_folder(doc):
    try:
        if doc.FileName:
            return os.path.dirname(doc.FileName)
    except Exception:
        pass
    # (as the system names it: on Windows OneDrive often holds Documents, not the home folder)
    docs = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.DocumentsLocation)
    return docs if os.path.isdir(docs) else os.path.expanduser("~")


def export(kind):
    page = _need_page()
    if page is None or not commands.finish_open_dialog():
        return None
    dialog = ExportDialog(page, kind)
    dialog.show()
    return dialog


# ------------------------------------------------------------------ workspace switcher and browser
def fill_workspace_menu(menu):
    """The Drawing entry of the workspace button: From Design, then the design's drawings."""
    doc = App.ActiveDocument
    new = menu.addAction(QtGui.QIcon(ui_icon_path("dw_new")), tr("From Design..."))
    new.triggered.connect(lambda: _later(Gui.runCommand, "Fission180_NewDrawing"))
    new.setEnabled(doc is not None)
    # Fusion: Drawing > From Animation (an exploded drawing of a storyboard)
    anim = menu.addAction(QtGui.QIcon(ui_icon_path("dw_new")), tr("From Animation..."))
    anim.triggered.connect(lambda: _later(Gui.runCommand, "Fission180_NewDrawingFromAnimation"))
    anim.setEnabled(doc is not None)
    pages = drawing.drawings(doc) if doc is not None else []
    if pages:
        menu.addSeparator()
    for page in pages:
        action = menu.addAction(QtGui.QIcon(ui_icon_path("dw_base_view")), page.Label)
        action.triggered.connect(lambda _=False, p=page: _later(open_drawing, p))


# ------------------------------------------------------------------ commands
class _Base:
    title = ""
    tip = ""
    icon = ""

    def GetResources(self):
        return {"MenuText": self.title, "ToolTip": self.tip, "Pixmap": ui_icon_path(self.icon)}

    def IsActive(self):
        return active_page() is not None

    def Activated(self):
        try:
            self.run()
        except Exception as exc:
            warn("%s failed: %s" % (self.title, exc))

    def run(self):
        pass


class NewDrawingCommand(_Base):
    title = tr("New Drawing")
    tip = tr("A drawing of this design: views, dimensions and a title block on a sheet")
    icon = "dw_new"

    def IsActive(self):
        return App.ActiveDocument is not None

    from_animation = False

    def run(self):
        from . import form_ui

        if form_ui.holds_design():  # (its body is not there yet to draw)
            return
        doc = App.ActiveDocument
        if doc is None:
            commands.tell(tr("Open or make a design first."))
            return
        if self.from_animation:
            reason = drawing_exploded.why_none(doc, for_drawing=True)
            if reason:
                commands.tell(reason)
                return
        if not drawing.design_bodies(doc):
            commands.tell(
                tr("There is nothing to draw yet: the design has no solid bodies. Make a body "
                "first, then File > New Drawing.")
            )
            return
        picked, named = _picked_for_drawing(doc)
        if named and not picked:
            commands.tell(
                tr("{component} has no solid body to draw yet. Make a body in it first, or choose "
                "File > New Drawing for the whole design.", component=named)
            )
            return
        if active_page() is not None:
            show_design(doc)
        if not commands.finish_open_dialog():
            return
        storyboard = None
        if self.from_animation:
            storyboard = drawing_exploded.front_storyboard(doc)
        CreateDrawingPanel(doc, picked, storyboard)
        Gui.Control.showDialog(CreateDrawingPanel.last)


def _picked_for_drawing(doc):
    """(bodies, names) of the components or bodies selected when New Drawing starts (the
    browser's right-click > Create Drawing selects its component first): the solid bodies
    inside them, sub-components included. ([], "") with nothing of the kind selected."""
    from . import components

    solids = drawing.design_bodies(doc)
    solid_names = {b.Name for b in solids}
    found, names = [], []
    try:
        selected = [o for o in Gui.Selection.getSelection(doc.Name) if o is not None]
    except Exception:
        selected = []
    for obj in selected:
        if not components.is_component(obj):
            continue  # (a face or body clicked in the view is no choice of contents)
        inside = components.bodies_in(doc, obj, recursive=True)
        names.append(obj.Label)
        for body in inside:
            if body.Name in solid_names and body.Name not in [b.Name for b in found]:
                found.append(body)
    return found, ", ".join(names)


class NewDrawingFromAnimationCommand(NewDrawingCommand):
    """Fusion's File > New Drawing > From Animation: the Create Drawing dialog with a
    storyboard chosen; the views then show the storyboard's end (an exploded drawing)."""

    title = tr("New Drawing From Animation")
    tip = tr("An exploded drawing: the design as a storyboard of the Animation workspace ends")
    icon = "dw_new"
    from_animation = True


class ExplodedViewCommand(_Base):
    """CREATE > Exploded View: a base view of a storyboard (Fusion: Base View with the
    storyboard chosen under Representation)."""

    title = tr("Exploded View")
    tip = tr("A view of the design taken apart: an animation storyboard's end")
    icon = "dw_base_view"

    def run(self):
        page = _need_page()
        if page is None:
            return
        reason = drawing_exploded.why_none(page.Document)
        if reason:
            commands.tell(reason)
            return
        boards = drawing_exploded.storyboards(page.Document)
        wanted = drawing._get(page, "Fission180Storyboard", "")
        front = drawing_exploded.front_storyboard(page.Document)
        _start(BaseViewPanel, None, wanted if wanted in boards else front)


class BaseViewCommand(_Base):
    title = tr("Base View")
    tip = tr("The first view of the design on the sheet")
    icon = "dw_base_view"

    def run(self):
        page = _need_page()
        if page is not None:
            _start(BaseViewPanel)


class ProjectedViewCommand(_Base):
    title = tr("Projected View")
    tip = tr("Views made from the base view: move round it and click")
    icon = "dw_projected_view"

    def run(self):
        _start(ProjectedPanel)


class AuxiliaryViewCommand(_Base):
    title = tr("Auxiliary View")
    tip = tr("A view square to a slanted edge: its face's true shape")
    icon = "dw_projected_view"

    def run(self):
        _start(AuxiliaryPanel)


class SectionViewCommand(_Base):
    title = tr("Section View")
    tip = tr("Cut a view along a line and show the cut")
    icon = "dw_section_view"

    def run(self):
        _start(SectionPanel)


class DetailViewCommand(_Base):
    title = tr("Detail View")
    tip = tr("A circle of a view, drawn larger")
    icon = "dw_detail_view"

    def run(self):
        _start(DetailPanel)


class BreakViewCommand(_Base):
    title = tr("Break View")
    tip = tr("Leave out the middle of a long view")
    icon = "dw_break_view"

    def run(self):
        _start(BreakPanel)


class CenterMarkCommand(_Base):
    title = tr("Center Mark")
    tip = tr("Cross lines at the centre of circles and arcs")
    icon = "dw_center_mark"

    def run(self):
        _start(CenterMarkPanel)


class CenterlineCommand(_Base):
    title = tr("Centerline")
    tip = tr("A centre line midway between two parallel edges")
    icon = "dw_centerline"

    def run(self):
        _start(CenterlinePanel)


class DimensionCommand(_Base):
    title = tr("Dimension")
    tip = tr("Lengths, distances, angles, radii and diameters: the kind follows what you pick (D)")
    icon = "dw_dimension"
    forced = None

    def run(self):
        _start(DimensionPanel, self.forced)


class LinearDimensionCommand(DimensionCommand):
    title = tr("Linear Dimension")
    tip = tr("A horizontal or vertical distance")
    forced = "linear"


class AlignedDimensionCommand(DimensionCommand):
    title = tr("Aligned Dimension")
    tip = tr("A distance along the picked edge or points")
    forced = "aligned"


class AngularDimensionCommand(DimensionCommand):
    title = tr("Angular Dimension")
    tip = tr("The angle between two edges")
    forced = "angular"


class RadiusDimensionCommand(DimensionCommand):
    title = tr("Radius Dimension")
    tip = tr("The radius of an arc or circle")
    forced = "radius"


class DiameterDimensionCommand(DimensionCommand):
    title = tr("Diameter Dimension")
    tip = tr("The diameter of a circle or arc")
    forced = "diameter"


class TextCommand(_Base):
    title = tr("Text")
    tip = tr("A note on the sheet: click two corners, then type")
    icon = "dw_text"

    def run(self):
        _start(TextPanel)


class TableCommand(_Base):
    title = tr("Table")
    tip = tr("A parts list of the components a view shows, with balloons")
    icon = "dw_table"

    def run(self):
        _start(TablePanel)


class PartsListCommand(_Base):
    title = tr("Parts List")
    tip = tr("The components a view shows, listed with item numbers, and a balloon on each")
    icon = "dw_table"

    def run(self):
        _start(PartsListPanel)


class BalloonCommand(_Base):
    title = tr("Balloon")
    tip = tr("A numbered balloon pointing at a component (needs the parts list)")
    icon = "dw_balloon"

    def run(self):
        _start(BalloonPanel)


class EditViewCommand(_Base):
    title = tr("Edit View")
    tip = tr("Change the selected view (or double-click a view)")
    icon = "dw_base_view"

    def run(self):
        page = _need_page()
        if page is None:
            return
        views = _selected_views(page)
        if len(views) != 1:
            commands.tell(tr("Select one view on the sheet (or double-click it)."))
            return
        edit_view(views[0])


class TitleBlockCommand(_Base):
    title = tr("Title Block")
    tip = tr("Fill in the title block (or double-click it)")
    icon = "dw_title_block"

    def run(self):
        page = _need_page()
        if page is not None:
            TitleBlockPanel.start(page)


class DeleteCommand(_Base):
    title = tr("Delete")
    tip = tr("Delete what is selected on the sheet (a view takes its dimensions along) (Del)")
    icon = "delete"

    def run(self):
        delete_selected()


class ExportPdfCommand(_Base):
    title = tr("Export PDF")
    tip = tr("The sheet as a PDF file")
    icon = "dw_export_pdf"

    def run(self):
        export("pdf")


class ExportDxfCommand(_Base):
    title = tr("Export DXF")
    tip = tr("The sheet as a DXF file (for CAD and laser cutters)")
    icon = "dw_export_dxf"

    def run(self):
        export("dxf")


COMMANDS = {
    "Fission180_NewDrawing": NewDrawingCommand,
    "Fission180_NewDrawingFromAnimation": NewDrawingFromAnimationCommand,
    "Fission180_DrawingExplodedView": ExplodedViewCommand,
    "Fission180_DrawingBaseView": BaseViewCommand,
    "Fission180_DrawingProjectedView": ProjectedViewCommand,
    "Fission180_DrawingSectionView": SectionViewCommand,
    "Fission180_DrawingAuxiliaryView": AuxiliaryViewCommand,
    "Fission180_DrawingDetailView": DetailViewCommand,
    "Fission180_DrawingBreakView": BreakViewCommand,
    "Fission180_DrawingCenterMark": CenterMarkCommand,
    "Fission180_DrawingCenterline": CenterlineCommand,
    "Fission180_DrawingDimension": DimensionCommand,
    "Fission180_DrawingLinearDimension": LinearDimensionCommand,
    "Fission180_DrawingAlignedDimension": AlignedDimensionCommand,
    "Fission180_DrawingAngularDimension": AngularDimensionCommand,
    "Fission180_DrawingRadiusDimension": RadiusDimensionCommand,
    "Fission180_DrawingDiameterDimension": DiameterDimensionCommand,
    "Fission180_DrawingText": TextCommand,
    "Fission180_DrawingTable": TableCommand,
    "Fission180_DrawingPartsList": PartsListCommand,
    "Fission180_DrawingBalloon": BalloonCommand,
    "Fission180_DrawingEditView": EditViewCommand,
    "Fission180_DrawingTitleBlock": TitleBlockCommand,
    "Fission180_DrawingDelete": DeleteCommand,
    "Fission180_DrawingExportPDF": ExportPdfCommand,
    "Fission180_DrawingExportDXF": ExportDxfCommand,
}
