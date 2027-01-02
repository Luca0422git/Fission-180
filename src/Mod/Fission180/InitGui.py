# Fission 180 workbench registration. FreeCAD executes this file at startup.
import FreeCAD
import FreeCADGui

# The crash log goes first, before anything else of Fission 180 can go wrong (fission180/crashlog.py;
# it never raises and never stops the start).
try:
    from fission180 import crashlog as _crashlog

    _crashlog.start()
except Exception as _exc:
    FreeCAD.Console.PrintWarning("[Fission 180] crash log not started: %s\n" % _exc)

# The window's language, before the first text is shown (fission180/i18n_qt.py; nothing happens in English).
try:
    from fission180 import i18n_qt as _i18n_qt

    _i18n_qt.install()
except Exception as _exc:
    FreeCAD.Console.PrintWarning("[Fission 180] the window's language: %s\n" % _exc)

# Numbers with a point in every box, and read with a comma too (fission180/number_signs.py).
try:
    from fission180 import number_signs as _number_signs

    _number_signs.install()
except Exception as _exc:
    FreeCAD.Console.PrintWarning("[Fission 180] the signs of numbers: %s\n" % _exc)

# FreeCAD's own names inside a design (planes, units, drawing views) stay English (fission180/i18n_freecad.py).
try:
    from fission180 import i18n_freecad as _i18n_freecad

    _i18n_freecad.install()
except Exception as _exc:
    FreeCAD.Console.PrintWarning("[Fission 180] FreeCAD's names in English: %s\n" % _exc)


class Fission180Workbench(FreeCADGui.Workbench):
    def __init__(self):
        import fission180
        from fission180.i18n import shown, tr  # (here: FreeCAD runs this file so that its own names are not seen in here)

        self.__class__.MenuText = "Fission 180"
        self.__class__.ToolTip = shown(tr("Fusion-style workflow layer for FreeCAD"))
        self.__class__.Icon = fission180.icon_path("fission180.svg")

    def Initialize(self):
        # Runs once, the first time the workbench is selected.
        try:
            from fission180 import workbench

            workbench.build(self)
        except Exception as exc:  # never take FreeCAD down with us
            import traceback

            FreeCAD.Console.PrintError("[Fission 180] Initialize failed: %s\n" % exc)
            FreeCAD.Console.PrintError(traceback.format_exc() + "\n")

    def Activated(self):
        try:
            from fission180 import workbench

            workbench.activated()
        except Exception as exc:
            FreeCAD.Console.PrintError("[Fission 180] Activated failed: %s\n" % exc)

    def Deactivated(self):
        try:
            from fission180 import workbench

            workbench.deactivated()
        except Exception as exc:
            FreeCAD.Console.PrintError("[Fission 180] Deactivated failed: %s\n" % exc)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


FreeCADGui.addWorkbench(Fission180Workbench())

# FreeCAD opens in Fission 180 (Preferences > General > Start in Fission 180). FreeCAD picks the
# workbench it opens in after every InitGui.py has run, so this counts for this start.
try:
    from fission180 import start_in

    start_in.at_launch()
except Exception as _exc:
    FreeCAD.Console.PrintError("[Fission 180] start in Fission 180: %s\n" % _exc)


def _fission180_startup():
    try:
        from fission180 import shell

        shell.startup()
    except Exception as exc:  # never take FreeCAD down with us
        FreeCAD.Console.PrintError("[Fission 180] startup check failed: %s\n" % exc)
    try:  # the old menus FreeCAD keeps at every workbench switch (each sketch: two) go
        from fission180 import menu_leftovers

        menu_leftovers.install()
    except Exception as exc:
        FreeCAD.Console.PrintWarning("[Fission 180] old menus: %s\n" % exc)
    try:  # each step as text into the Python console only while that panel is open
        from fission180 import console_echo

        console_echo.install()
    except Exception as exc:
        FreeCAD.Console.PrintWarning("[Fission 180] the Python console's text: %s\n" % exc)


# Python's garbage collector on the window's thread only: run on a worker thread it could
# deadlock with Qt (fission180/gc_main_thread.py).
try:
    from fission180 import gc_main_thread as _gc_main_thread

    _gc_main_thread.install()
except Exception as _exc:
    FreeCAD.Console.PrintWarning("[Fission 180] garbage collection on the window's thread: %s\n" % _exc)

# TechDraw's jobs disturb each other when several run at once: views came out without lines (fission180/techdraw_threads.py).
try:
    from fission180 import techdraw_threads as _techdraw_threads

    _techdraw_threads.one_at_a_time()
except Exception as _exc:
    FreeCAD.Console.PrintWarning("[Fission 180] TechDraw's jobs one after the other: %s\n" % _exc)

# Once FreeCAD's window runs: follow workbench changes (see shell.startup).
try:
    from PySide import QtCore

    QtCore.QTimer.singleShot(0, _fission180_startup)
except Exception as _exc:
    FreeCAD.Console.PrintError("[Fission 180] startup check not scheduled: %s\n" % _exc)

# The Quest (Android): every window off the screen, the 3D view not drawing, VR started by itself
# once FreeCAD runs (after the start above: fission180/quest_mode.py). Nothing happens on a PC.
try:
    from fission180 import quest_mode as _quest_mode

    _quest_mode.at_gui_init()
except Exception as _exc:
    FreeCAD.Console.PrintWarning("[Fission 180] Quest mode at window start: %s\n" % _exc)
