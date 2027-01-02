# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sheet nobody sees is not drawn at each change of the design: it is drawn when it is needed.

Every edit and every undo had TechDraw work out all lines of all views again, also with the sheet behind the design: on a big
design that is most of what an edit takes, and Fusion's drawings do not follow each edit by themselves either.

    may wait    with the window, a sheet of ours that is in no window one can see (side by side counts as seen)
    held back   while the design computes, TechDraw's own setting "update the drawings" is off (hold / release): the views keep
                their old lines, and what was to be drawn is noted here. Nothing is written into the design, its file or its
                undo steps.
    needed      the sheet comes to the front (needed: drawn beside the window, the sheet says so after 2 s, drawing_wait)
    ready       somebody reads it: print, PDF, DXF, DWG, a table's file, a picture, an AI tool, a script, a copy of the design
                for somebody else. It returns when the sheet is right. drawing_drawn.of, drawing.view_edge and the like ask too (read): a reader that was
                forgotten gets the new lines all the same, and the log names him.

Opening a design draws nothing either: TechDraw drew all views of all sheets then, seen or not. The same setting is off while
files are read, and the sheets wait (_lines: all that is missing is the lines, what is written on them is right). FreeCAD puts
every sheet whose tab was open in front then: a file says when the design was (FRONT), and it is again.

Save does not wait: the words at the end of the file name the sheets, which are looked after when they are looked at the next
time, and for other programs their views carry a sign in the file (drawing_sign).

A view that was never drawn does not wait, nor does anything without the window."""

import contextlib

import FreeCAD as App

from . import _alive, drawing, drawing_sign, log, warn
from .i18n import tr

LATE = True  # False: every sheet follows every change at once, as until 0.1.0-beta.7.0.5

SETTING = "User parameter:BaseApp/Preferences/Mod/TechDraw/General"  # no-tr
ASKED = ("GlobalUpdateDrawings", "AllowPageOverride")  # (both off: TechDraw draws nothing)
OURS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
SWITCHED = "DrawingsHeldBack"  # (there while TechDraw is switched off, should the program end just then)
TIMEOUT_S = 900.0

_waits = {}  # (design, sheet) -> names of what is to be drawn on it (none: only its texts and marks)
_moved = {}  # (design, sheet) -> names of its views with parts that were moved meanwhile
_drawing = set()  # (design, sheet) being drawn now
_queue = {}  # (design, sheet) being drawn -> names of what TechDraw is still to be asked for
_right = set()  # (design, sheet) looked after to the end since the last change
_new = set()  # (design, view, dimension...) made and not drawn yet
_spans = []  # the designs computing now: (name, whether TechDraw was switched off before)
_was = [None]  # what TechDraw's setting was, while it is switched off
_awake = {}  # design -> how many tools work on its drawings just now
_read = {}  # designs read from their file (opened, Revert) whose sheets were not looked after yet -> was nothing drawn
_reading = [False]  # TechDraw is switched off because files are read
_lines = set()  # (design, sheet) waiting only because it was opened: what is written on it is right
_eyes = {}  # (design, sheet) -> what watches its covered tab


def _key(obj):
    return obj.Document.Name, obj.Name


# ------------------------------------------------------------------ who may wait
def _drawn_on(obj):
    """A view, dimension, text... of a drawing."""
    return obj.TypeId.startswith("TechDraw::") and obj.isDerivedFrom("TechDraw::DrawView")


def _tabs(page):
    """[(the sheet's window, its place among the tabs, or None for a window of its own)]."""
    from . import drawing_ui
    from .compat import QtWidgets

    area = drawing_ui._area()
    found = [(sub.widget(), sub) for sub in (area.subWindowList() if area is not None else [])]
    found += [(widget, None) for widget in QtWidgets.QApplication.topLevelWidgets()]
    return [
        (widget, sub)
        for widget, sub in found
        if widget is not None
        and widget.metaObject().className() == drawing_ui.PAGE_VIEW
        and (sub or widget).windowTitle().replace("[*]", "").strip() == page.Label
    ]


def seen(page):
    """Whether the sheet is in a window one can see. (Covered by another tab it is not.)"""
    try:
        return any(
            widget.isVisible() and (sub is None or not sub.visibleRegion().isEmpty() or sub.mdiArea().activeSubWindow() == sub)
            for widget, sub in _tabs(page)
        )
    except Exception as exc:
        log("sheet %s: %s" % (getattr(page, "Label", "?"), exc))
        return True


def follows(page):
    """The sheet is drawn at once: somebody sees it, or reads it, or it is being drawn."""
    return not LATE or not App.GuiUp or page.Document.Name in _awake or _key(page) in _drawing or seen(page)


def _may_wait(doc):
    pages = drawing.all_pages(doc)
    if not pages or any(follows(page) or not drawing.kind(page) for page in pages):
        return False
    return not any(name == doc.Name for name, _view in _new)


@contextlib.contextmanager
def awake(doc):
    """The design's sheets wait for nothing meanwhile (a tool works on them)."""
    name = doc.Name
    _awake[name] = _awake.get(name, 0) + 1
    try:
        yield
    finally:
        _awake[name] -= 1
        if not _awake[name]:
            del _awake[name]


# ------------------------------------------------------------------ held back while the design computes
def _setting():
    return App.ParamGet(SETTING)


def _switch(off):
    """TechDraw's setting off, or as it was before."""
    group = _setting()
    if off and _was[0] is None:
        there = set(group.GetBools())
        _was[0] = {name: group.GetBool(name, True) if name in there else None for name in ASKED}
        App.ParamGet(OURS).SetBool(SWITCHED, True)
        for name in ASKED:
            group.SetBool(name, False)
    elif not off and _was[0] is not None:
        before, _was[0] = _was[0], None
        for name, value in before.items():
            if value is None:
                group.RemBool(name)
            else:
                group.SetBool(name, value)
        App.ParamGet(OURS).RemBool(SWITCHED)


def begin():
    """The program starts: it could have ended in the middle of a computation last time."""
    if App.ParamGet(OURS).GetBool(SWITCHED, False):
        for name in ASKED:
            _setting().RemBool(name)
        App.ParamGet(OURS).RemBool(SWITCHED)


def held():
    """TechDraw draws nothing at this moment."""
    return _was[0] is not None


def _begins(doc):
    # (a design can have another one computed on the way: each is asked for itself)
    _spans.append((doc.Name, held()))
    _switch(_may_wait(doc))
    if held():
        from . import drawing_ui

        drawing_ui._later(_left_over, ms=0)


def _ends(doc):
    if not held():
        _new.difference_update({key for key in _new if key[0] == doc.Name})
    while _spans:
        name, off = _spans.pop()
        _switch(off)
        if name == doc.Name:
            return


def _left_over():
    """Should FreeCAD ever not say that a computation ended, or a file was read (it does not for a design that is opened
    hidden, or read again): the drawings must not stay switched off."""
    if not held() and not _read:
        return
    if App.isRestoring() or any(getattr(d, "Recomputing", False) for d in App.listDocuments().values()):
        from . import drawing_ui

        drawing_ui._later(_left_over, ms=200)
        return
    _spans.clear()
    _files_read()
    _switch(False)


def _file_is_read(doc):
    """A sheet of a design comes out of its file: TechDraw would draw it once all is read."""
    _read[doc.Name] = bool(LATE and App.GuiUp)
    if _read[doc.Name] and not _reading[0]:
        from . import drawing_ui

        _reading[0] = True
        _switch(True)
        drawing_ui._later(_left_over, ms=0)


def _files_read():
    """Whatever was opened is there: TechDraw may draw again, and the sheets are looked after."""
    from . import doc_opened

    if _reading[0]:
        _reading[0] = False
        if not _spans:
            _switch(False)
    for name in list(_read):
        doc = App.listDocuments().get(name)
        if doc is None:
            _read.pop(name, None)
        elif not getattr(doc, "Restoring", False):
            doc_opened._run_untracked(doc, opened)


class Observer:
    """Never raises. (Added by drawing_ui.enable, with the window.)"""

    def slotBeforeRecomputeDocument(self, doc):
        try:
            _begins(doc)
        except Exception as exc:
            warn("drawings: %s" % exc)

    def slotRecomputedDocument(self, doc):
        try:
            _ends(doc)
        except Exception as exc:
            warn("drawings: %s" % exc)
        self.slotUndoDocument(doc)

    def slotUndoDocument(self, doc):
        """(Now, and not only when drawing_ui looks, a moment later: a program can ask in between.)"""
        try:
            for page in drawing.all_pages(doc):
                put_off(page)
        except Exception as exc:
            warn("drawings: %s" % exc)

    slotRedoDocument = slotUndoDocument

    def slotRecomputedObject(self, obj):
        try:
            if not _drawn_on(obj):
                return
            page = drawing.page_of(obj)
            if held():
                if page is not None:
                    _wait(page, [obj.Name])
                return
            _new.discard(_key(obj))
            if page is not None and _key(page) in _waits:
                _waits[_key(page)].discard(obj.Name)
            if page is not None and obj.Name in _queue.get(_key(page), ()):
                _queue[_key(page)].remove(obj.Name)  # (drawn with a change of the design that came meanwhile)
        except Exception as exc:
            log("drawings: %s" % exc)

    def slotFinishSaveDocument(self, doc, filename):
        """A file written while sheets wait says so: no save waits for them."""
        try:
            pages = drawing.all_pages(doc)
            if App.GuiUp and any(_tabs(page) for page in pages) and not _sheet_in_front(doc):
                from . import design_save

                design_save.add_note(filename, FRONT)
            pages = [page for page in pages if waiting(page) or _key(page) in _drawing]
            pages = [page for page in pages if _key(page) not in _lines]
            if pages:
                from . import design_save

                design_save.add_note(filename, NOTE + ",".join(page.Name for page in pages))
                views = [view.Name for page in pages if drawing.annotations(page) for view in drawing.all_views(page)]
                if views:
                    design_save.add_note(filename, drawing_sign.NOTE + ",".join(views))
                    if not design_save.finishes(filename):  # (FreeCAD's own save, asked for by a script)
                        design_save.finish_copy(filename)
        except Exception as exc:
            warn("sheets of %s: %s" % (filename, exc))

    def slotCreatedObject(self, obj):
        self.slotDeletedObject(obj)  # (an Undo brings one back under its old name)
        try:
            if getattr(obj.Document, "Restoring", False):
                if obj.TypeId == drawing.PAGE and not getattr(obj.Document, "Importing", False):  # (that is a copy)
                    _file_is_read(obj.Document)
            elif _drawn_on(obj):
                _new.add(_key(obj))
        except Exception:
            pass

    def slotActivateDocument(self, doc):
        """The end of an opening, before anything of it is shown or read. (After a Revert: doc_opened.)"""
        try:
            if doc.Name in _read and not getattr(doc, "Restoring", False):
                _files_read()
        except Exception as exc:
            warn("drawings of %s: %s" % (doc.Name, exc))

    def slotDeletedObject(self, obj):
        try:
            if obj.TypeId.startswith("TechDraw::"):
                for kept in (_waits, _moved, _eyes, _queue):
                    kept.pop(_key(obj), None)
                for kept in (_drawing, _new, _right, _lines):
                    kept.discard(_key(obj))
        except Exception:
            pass

    def slotDeletedDocument(self, doc):
        try:
            _read.pop(doc.Name, None)
            for kept in (_waits, _moved, _eyes, _queue):
                for key in [k for k in kept if k[0] == doc.Name]:
                    del kept[key]
            for kept in (_drawing, _new, _right, _lines):
                kept.difference_update({k for k in kept if k[0] == doc.Name})
        except Exception:
            pass


NOTE = "; Fission 180, sheets to look at: "  # no-tr
FRONT = "; Fission 180, the design was in front"  # no-tr


def _sheet_in_front(doc):
    from . import drawing_ui

    page = drawing_ui.active_page()
    return page is not None and page.Document.Name == doc.Name


def opened(doc):
    """A design was opened. Its views have no lines yet; what follows a view's lines (centre marks, hatching, dimensions) is
    as old as it was for the sheets that waited when the file was written."""
    from . import design_save, drawing_ui

    if _reading[0]:  # (after a Revert)
        _files_read()
    pages = drawing.all_pages(doc) if doc.FileName and doc.Name in _read else []
    undrawn = _read.pop(doc.Name, False)
    if not pages:
        return
    note = design_save.note(doc.FileName)
    if FRONT in note and _sheet_in_front(doc):
        drawing_ui.show_design(doc)
    waited = note.partition(NOTE)[2].split(";")[0].split(",")
    with mark_kept(doc):
        _sizes_known(pages)
        for page in pages:
            # (an older Fission 180 that saved the file kept the sign and not the words at its end)
            old = any([_sign_off(view) for view in drawing.all_views(page)]) or page.Name in waited
            names = [obj.Name for obj in [*page.Views, *drawing.all_views(page)] if _drawn_on(obj)] if undrawn else []
            if not drawing.kind(page):  # (not one of ours: as TechDraw does it)
                _draw_again([doc.getObject(name) for name in names])
            elif old or names:
                _wait(page, names)
                if not old:
                    _lines.add(_key(page))
                _watch(page)
                drawing_ui._later(_painted, *_key(page))  # (it was in front when the design was closed)


def _sizes_known(pages):
    """The line of a section along a bent line is drawn on its base view with the size of the part, which TechDraw knows once
    the section was worked out: until then every look at the base view failed ("Complex section failed to create circular arc
    to close profile"). So these alone are worked out once now; for that they need no lines of the base view."""
    bent = [view for page in pages for view in drawing.all_views(page) if view.TypeId == drawing.COMPLEX]
    if bent:
        off = held()
        _switch(False)
        try:
            _draw_again(bent)
        finally:
            _switch(off)


def _sign_off(view):
    """The view's caption as the person knows it. True when the file had a sign there."""
    caption = drawing_sign.off(str(drawing._get(view, "Caption", "") or ""))  # no-tr
    if caption is None:
        return False
    touched = "Touched" in view.State
    view.Caption = caption
    if not touched:
        view.purgeTouched()
    return True


# ------------------------------------------------------------------ what waits
def _wait(page, names=()):
    _waits.setdefault(_key(page), set()).update(names)


def waiting(page):
    try:
        return _key(page) in _waits
    except Exception:
        return False


def put_off(page, moved=(), changed=True, names=()):
    """Asked before a sheet is brought up to date after a change: True when that waits until it is needed. moved: names of
    views whose parts were moved. names: of others that are to be drawn again. changed False: only another look after the
    same change, which a sheet that was looked after to the end does without."""
    if changed:
        _lines.discard(_key(page))
    if follows(page):
        if changed:
            _right.discard(_key(page))
        return False
    if changed or _key(page) not in _right:
        _right.discard(_key(page))
        _wait(page, [*moved, *names])
        _moved.setdefault(_key(page), set()).update(moved)
        _watch(page)
    return True


def _watch(page):
    """A covered tab says when it is painted: one sees it then (tabs put side by side activate nothing)."""
    from .compat import QtCore, QtWidgets

    key = _key(page)
    views = [view for widget, _sub in _tabs(page) for view in widget.findChildren(QtWidgets.QGraphicsView)[:1]]
    ports = [view.viewport() for view in views]
    if all(any(eye.port is port for eye in _eyes.get(key, ())) for port in ports):
        return  # (also when the sheet has no tab. One that was closed and opened again has another one to look at)

    class Eye(QtCore.QObject):
        def eventFilter(self, _obj, event):
            try:
                if event.type() == QtCore.QEvent.Paint and self in _eyes.get(self.key, ()):
                    from . import drawing_ui

                    for eye in _eyes.pop(self.key):
                        if _alive(eye):
                            eye.deleteLater()  # (and with it the filter)
                    drawing_ui._later(_painted, *self.key)
            except Exception as exc:
                log("sheet's tab: %s" % exc)
            return False

    eyes = _eyes[key] = [eye for eye in _eyes.get(key, ()) if _alive(eye)]
    for port in ports:
        if not any(eye.port is port for eye in eyes):
            eye = Eye(port)
            eye.port, eye.key = port, key
            eyes.append(eye)
            port.installEventFilter(eye)


def _painted(doc_name, name):
    """The sheet may be in sight now: what waits is drawn then."""
    doc = App.listDocuments().get(doc_name)
    page = doc.getObject(name) if doc is not None else None
    if page is None or not waiting(page):
        return
    if seen(page):
        needed(page)
    else:
        _watch(page)


# ------------------------------------------------------------------ drawn when it is needed
@contextlib.contextmanager
def mark_kept(doc):
    """What a sheet is given when it is brought up to date (texts, marks, places) follows from the design: a design nobody
    changed gets no star from looking at its drawing. An edit gave it one already."""
    from .versions_ui import is_modified, set_modified

    unmarked = LATE and App.GuiUp and not is_modified(doc)
    try:
        yield
    finally:
        if unmarked and is_modified(doc):
            set_modified(doc, False)


def needed(page):
    """The sheet comes to the front: what waits is drawn, beside the window. True when something waited."""
    _look_at_read()
    if page is None or not waiting(page):
        return False
    from . import drawing_ui

    doc, key = page.Document, _key(page)
    if drawing_ui.hlr_busy() or getattr(doc, "Recomputing", False) or getattr(doc, "Transacting", False):
        drawing_ui._later(_painted, *key, ms=100)  # (TechDraw drops what comes while it draws)
        return True
    with mark_kept(doc):
        _draw(page, _waits.pop(key), _moved.pop(key, ()))
        _ask_next(*key)
    return True


def _draw(page, names, moved):
    from . import drawing_drawn, drawing_track

    doc = page.Document
    _drawing.add(_key(page))
    objects = [obj for obj in map(doc.getObject, names) if drawing.alive(obj)]
    if objects:
        log("drawing %s: %d thing(s) drawn now" % (page.Label, len(objects)))
        drawing_track.prepare_views([obj for obj in objects if obj.Name in moved and drawing.is_view(obj)])
    later = [obj for obj in objects if drawing.is_section(obj) or obj.TypeId == drawing.DETAIL]
    for obj in later:
        drawing_drawn.not_yet(obj)  # (after what they are taken from: only then their place on the part is known)
    now = sorted((obj for obj in objects if obj not in later), key=_views_first)
    _queue[_key(page)] = [obj.Name for obj in now]


def _views_first(obj):
    return not drawing.is_view(obj), obj.ID


def _ask_next(doc_name, name):
    """TechDraw is asked for one view at a time, and the window lives in between: it copies all parts of a view and looks for
    their middle before its thread begins. What stands on the views comes with the last one."""
    from . import drawing_ui

    key = doc_name, name
    doc = App.listDocuments().get(doc_name)
    if doc is None or doc.getObject(name) is None:
        _queue.pop(key, None)
    if key not in _queue:
        return
    if getattr(doc, "Recomputing", False) or getattr(doc, "Transacting", False):
        drawing_ui._later(_ask_next, *key, ms=50)
        return
    objects = [obj for obj in map(doc.getObject, _queue[key]) if drawing.alive(obj)]
    views = [obj for obj in objects if drawing.is_view(obj)]
    if len(views) > 1:
        objects = views[:1]
    _queue[key] = [name for name in _queue[key] if name not in {obj.Name for obj in objects}]
    with mark_kept(doc):
        _draw_again(objects)
    if len(views) > 1:
        drawing_ui._later(_ask_next, *key, ms=0)
    else:
        _queue.pop(key, None)
        drawing_ui.refresh_drawings(doc_name)


def asking(doc):
    """Some of its views are still to be asked for."""
    return any(name == doc.Name for name, _page in _queue)


def _draw_again(objects):
    for obj in sorted(objects, key=_views_first):
        try:
            obj.touch()
            obj.recompute()
            obj.purgeTouched()  # (it has everything now: the next edit has nothing to draw here)
        except Exception as exc:
            warn("%s not drawn again: %s" % (obj.Label, exc))


def being_drawn(page):
    return _key(page) in _drawing


def looked_after(page, busy, last=False):
    """The sheet was brought up to date after its views were drawn (drawing_ui). busy: some are drawn once more. last: that
    was the look after TechDraw had drawn all."""
    key = _key(page)
    if not busy and key not in _waits and key not in _queue and (last or key in _drawing):
        _drawing.discard(key)
        _lines.discard(key)
        _right.add(key)


def _look_at_read():
    """Somebody asks for a sheet right after a file was read."""
    if _read and not App.isRestoring():
        _files_read()


def ready(what, window="", lines=True):
    """Before somebody reads a sheet, or all sheets of a design: returns when they are right. window: the words of the small
    window that is shown while it takes longer. lines False: a sheet that only was not drawn since it was opened is right as
    it is (for a design file). False: Cancel was pressed there, or it did not come to an end."""
    if not App.GuiUp or not LATE or what is None:
        return True
    from . import drawing_exploded, drawing_ui

    _look_at_read()

    moved = getattr(drawing_ui.STATE.get("observer"), "moved", {})
    doc = what.Document if drawing.is_page(what) else what
    if doc.Name in moved:  # (parts moved a moment ago)
        drawing_ui.STATE["observer"]._redraw_moved(doc.Name)
    if not (_waits or _drawing or drawing_exploded.STALE):
        return True
    pages = [what] if drawing.is_page(what) else drawing.all_pages(what)
    for page in pages:
        if not waiting(page) and any((doc.Name, view.Name) in drawing_exploded.STALE for view in drawing.all_views(page)):
            _wait(page)  # (noted as to be drawn again, by a look at the sheet that nobody follows)
    pages = [page for page in pages if _key(page) in _waits or _key(page) in _drawing]
    pages = [page for page in pages if lines or _key(page) not in _lines]
    if not pages or held() or getattr(doc, "Recomputing", False):
        return not pages
    import time

    from .compat import QtCore, QtWidgets

    shown = None
    if window:
        from .progress_window import ProgressWindow

        shown = ProgressWindow(window, name="Fission180LateDrawing", after_ms=500, width=380)
    began = time.monotonic()
    try:
        while True:
            pages = [page for page in pages if drawing.alive(page) and (_key(page) in _waits or _key(page) in _drawing)]
            if not pages:
                return True
            if not drawing_ui.hlr_busy():
                for page in pages:
                    needed(page)
            drawing_ui.run_due()
            if shown is not None:
                shown.pump()
                if shown.cancelled():
                    return False
            else:
                QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ExcludeUserInputEvents, 50)
            time.sleep(0.005)  # on purpose: the pace of looking
            if time.monotonic() - began > TIMEOUT_S:
                warn("drawing %s: not all of it was drawn" % pages[0].Label)
                return False
    finally:
        if shown is not None:
            shown.close()


def must_be_ready(pages):
    """Before sheets go to a file or a printer. Raises DrawingError after Cancel."""
    from . import turns

    turns.finish()  # (what follows the last change of the design: used-up bodies, joints)
    for page in pages:
        if not ready(page, tr("Drawing {page}, which follows the design...", page=page.Label)):
            raise drawing.DrawingError(tr("Stopped: {page} was not drawn to the end, so nothing was written.", page=page.Label))


_asked = []


def read(view):
    """A view's lines are read (drawing_drawn, drawing.view_edge...). Those who read sheets call ready() first: here is what
    was forgotten."""
    _look_at_read()
    if not _waits or _asked or not App.GuiUp or not any(view.Name in names for names in _waits.values()):
        return
    page = drawing.page_of(view)
    if page is None or not waiting(page) or view.Name not in _waits[_key(page)]:
        return
    import traceback

    who = [f for f in traceback.extract_stack()[:-1] if "drawing_drawn" not in f.filename][-7:]
    log("drawing %s is read while it waits: %s" % (page.Label, " < ".join("%s:%d" % (f.name, f.lineno) for f in reversed(who))))
    _asked.append(page)
    try:
        ready(page)
    finally:
        _asked.pop()
