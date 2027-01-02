"""TechDraw's background jobs: the settings they read are made before the first one, and they run one after the other.

TechDraw projects a drawing view in a background thread, and that thread reads TechDraw's
settings (TechDraw::Preferences::getPreferenceGroup, for example "debug" in
DrawUtil::isCrazy for every edge). FreeCAD's settings are not thread-safe: reading a group that
does not exist yet creates it, and creating it in the background thread while the main thread
writes another setting crashed Fission 180 (GitHub tests run #85, scenario
book_drawings_animation: SIGSEGV in xercesc DOMDocumentImpl::createTextNode from
ParameterGrp::CreateElement, called by DrawUtil::isCrazy). A fresh profile never has the
"debug" group, so the first drawing of every new install took that risk.

prepare() runs at start (Init.py), in the main thread, before any drawing can open: it makes
every group TechDraw's background code reads, so that code only ever finds them. Nothing is
written in them (an empty group changes no setting).

one_at_a_time() runs when the window starts (InitGui.py). TechDraw has one job a view, and OpenCASCADE's search for
outlines keeps where it looks in variables all jobs share (Contap_HContTool.cxx): of several views of a big design worked
out at the same time, one came out without any line now and then, or with a few lines missing and no word about it
(2026-12-30). Every one of its jobs goes through Qt's own pool, so a pool of one makes them wait for each other, whoever
asked for the views. A program with core patch 84 has a lock in that search and says so (Part.HLRBRep.SideBySide): there
the views are worked out side by side.

A design that is closed: TechDraw waits, in the window's thread, for every job of its views, those that have not begun
too. (They cannot be taken out of the pool: TechDraw would wait for them for ever.) Nobody sees their lines any more, so
they run side by side for that moment, unless another open design has a drawing.
"""

import sys

ROOT = "User parameter:BaseApp/Preferences/Mod/TechDraw"  # no-tr

# Every Preferences::getPreferenceGroup name in src/Mod/TechDraw/App (FreeCAD 1.1.4)
GROUPS = (
    "Colors",
    "Decorations",
    "Dimensions",
    "Files",
    "General",
    "HLR",
    "Labels",
    "LeaderLine",
    "PAT",
    "Standards",
    "debug",
)


def paths():
    return [ROOT] + ["%s/%s" % (ROOT, name) for name in GROUPS]


def prepare():
    try:
        import FreeCAD

        for path in paths():
            FreeCAD.ParamGet(path)
    except Exception as exc:
        try:
            import FreeCAD

            FreeCAD.Console.PrintWarning("[Fission 180] TechDraw settings groups: %s\n" % exc)
        except Exception:
            pass


def side_by_side():
    """The running program can work out several views at once. (Part is loaded when the window starts, 2026-12-30; it is not
    loaded for this question, and without an answer the views wait for each other.)"""
    return hasattr(getattr(sys.modules.get("Part"), "HLRBRep", None), "SideBySide")


class _Closing:
    def __init__(self, pool, usual, later):
        self.pool, self.usual, self.later = pool, usual, later

    def one(self):
        self.pool.setMaxThreadCount(1)

    def slotDeletedDocument(self, doc):
        try:
            if self.pool.activeThreadCount() and not _others_with_a_drawing(doc.Name):
                self.pool.setMaxThreadCount(self.usual)
                self.later(self.one)
        except Exception:
            self.one()

    def slotCreatedDocument(self, _doc):
        self.one()  # (one is opened in the same go: a design read again, another version)


def _others_with_a_drawing(name):
    import FreeCAD

    return any(doc.findObjects("TechDraw::DrawPage") for other, doc in FreeCAD.listDocuments().items() if other != name)


_closing = None


def one_at_a_time():
    global _closing
    from .compat import QtCore

    if side_by_side() or _closing is not None:
        return
    import FreeCAD

    pool = QtCore.QThreadPool.globalInstance()
    _closing = _Closing(pool, pool.maxThreadCount(), lambda fn: QtCore.QTimer.singleShot(0, fn))
    _closing.one()
    FreeCAD.addDocumentObserver(_closing)
