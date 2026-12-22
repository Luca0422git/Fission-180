# SPDX-License-Identifier: LGPL-2.1-or-later
"""How many steps Undo goes back: STEPS, with and without the window.

A FreeCAD design is made with room for 20 Undo steps (App/private/DocumentP.h). The number in
the preferences (MaxUndoSize, which Fission 180 sets to STEPS: theme.DOCUMENT_SETTINGS) is given
to a design only by its window half (Gui/Document.cpp). Without a window there is no such half,
so a design an AI built without one kept 20: a run of 23 steps could not be taken back whole.

FreeCAD has no Python command for that number, so it is set with FreeCAD's own function in its
App library, called by its exported name (the four names are in the published Linux and Windows
builds; checked 2026-12-22). In a build without them Undo keeps FreeCAD's 20."""

import sys

from . import log

STEPS = 100
FREECADS = 20

# (GCC / Clang, MSVC) names of what is used
_APP = ("_ZN3App11Application12_pcSingletonE", "?_pcSingleton@Application@App@@0PEAV12@EA")
_DOCUMENT = (
    "_ZNK3App11Application11getDocumentEPKc",
    "?getDocument@Application@App@@QEBAPEAVDocument@2@PEBD@Z",
)
_GET = (
    "_ZNK3App8Document19getMaxUndoStackSizeEv",
    "?getMaxUndoStackSize@Document@App@@QEBAIXZ",
)
_SET = (
    "_ZN3App8Document19setMaxUndoStackSizeEj",
    "?setMaxUndoStackSize@Document@App@@QEAAXI@Z",
)

_found = {"calls": None, "said": False}
_observer = {"app": None}


def _left_alone(why):
    if not _found["said"]:
        _found["said"] = True
        log("Undo keeps %d steps without a window here (%s)" % (FREECADS, why))


def _library():
    """FreeCAD's App library, already loaded by the program (never loaded anew)."""
    import ctypes

    if sys.platform.startswith("win"):
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetModuleHandleW.restype = ctypes.c_void_p
        kernel.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
        handle = kernel.GetModuleHandleW("FreeCADApp.dll")
        return ctypes.CDLL("FreeCADApp.dll", handle=handle) if handle else None
    if sys.platform.startswith("linux"):
        import os

        return ctypes.CDLL("libFreeCADApp.so", mode=os.RTLD_NOLOAD | os.RTLD_NOW)
    return None  # (nothing published for other systems: their names are not checked)


def _calls():
    """(the program, its getDocument, a design's get, its set), or () when this build has them
    not."""
    if _found["calls"] is None:
        _found["calls"] = ()
        try:
            import ctypes

            library = _library()
            if library is not None:
                name = 1 if sys.platform.startswith("win") else 0
                program = ctypes.c_void_p.in_dll(library, _APP[name])
                find, get, give = (getattr(library, n[name]) for n in (_DOCUMENT, _GET, _SET))
                find.restype, find.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_char_p]
                get.restype, get.argtypes = ctypes.c_uint, [ctypes.c_void_p]
                give.restype, give.argtypes = None, [ctypes.c_void_p, ctypes.c_uint]
                _found["calls"] = (program, find, get, give)
        except Exception as exc:
            _left_alone(exc)
    return _found["calls"]


def _pointer(doc):
    program, find, _get, _give = _calls()
    return find(program.value, doc.Name.encode("utf-8")) if program.value else None


def of(doc):
    """How many steps Undo keeps in this design (FreeCAD's number when it cannot be read)."""
    try:
        design = _pointer(doc) if _calls() else None
        return int(_calls()[2](design)) if design else FREECADS
    except Exception:
        return FREECADS


def give(doc, steps=STEPS):
    """Undo keeps `steps` steps in this design from now on. True when it does. Never raises."""
    try:
        design = _pointer(doc) if _calls() else None
        if not design:
            return False
        now = int(_calls()[2](design))
        if not 0 < now <= 10000:  # (no such number: this is not what it was taken for)
            return False
        if now != steps:
            _calls()[3](design, int(steps))
        return int(_calls()[2](design)) == steps
    except Exception as exc:
        _left_alone(exc)
        return False


class _Watch:
    def slotCreatedDocument(self, doc):
        try:
            give(doc)
        except Exception:
            pass


def install():
    """Every design made or opened from now on, and those open (once; for a program without
    a window: with one FreeCAD gives each design the number itself). Never raises."""
    try:
        import FreeCAD as App

        if _observer["app"] is None and not App.GuiUp:
            _observer["app"] = _Watch()
            App.addDocumentObserver(_observer["app"])
            for doc in App.listDocuments().values():
                give(doc)
    except Exception:
        pass
