# Fission 180: non-GUI init. FreeCAD runs it before InitGui.py, also without a window
# (FreeCADCmd). It brings over what the program saved under its old name, SciForge, before a
# design can open or a setting is read: the old designs' step names, then (once) the
# settings and the user files. See fission180/legacy.py. Never stops FreeCAD's start.
try:
    from fission180 import legacy as _legacy

    _legacy.at_start()
except Exception as _exc:
    import FreeCAD

    FreeCAD.Console.PrintWarning("[Fission 180] names saved by SciForge: %s\n" % _exc)

# The window's language (fission180/language_choice.py): settled once the settings are there and before FreeCAD reads
# which language its own windows are in, which it does when its window is made.
try:
    from fission180 import i18n as _i18n

    _i18n.language()
except Exception as _exc:
    import FreeCAD

    FreeCAD.Console.PrintWarning("[Fission 180] the window's language: %s\n" % _exc)

# FreeCAD changes the countersink or counterbore of some tapped holes while a design opens: put
# back as saved, before anything is computed (fission180/hole_heads.py).
try:
    from fission180 import hole_heads as _hole_heads

    _hole_heads.install()
except Exception as _exc:
    import FreeCAD

    FreeCAD.Console.PrintWarning("[Fission 180] hole watch: %s\n" % _exc)

# Forms, code parts and scene settings that an older Fission 180 saved without their Python part get it
# back when the design is opened (fission180/adopt.py).
try:
    from fission180 import adopt as _adopt

    _adopt.install()
except Exception as _exc:
    import FreeCAD

    FreeCAD.Console.PrintWarning("[Fission 180] steps saved by an older version: %s\n" % _exc)

# Study results and toolpaths of an older Fission 180 that are up to date when the design is opened are noted
# with what tells a changed part today (fission180/shape_print.py).
try:
    from fission180 import shape_print as _shape_print

    _shape_print.install()
except Exception as _exc:
    import FreeCAD

    FreeCAD.Console.PrintWarning("[Fission 180] results of an older version: %s\n" % _exc)

# The interface size chosen in Preferences (General > Appearance): Qt takes it only before the
# window is made, which is now (fission180/interface_scale.py).
try:
    from fission180 import interface_scale as _interface_scale

    _interface_scale.at_start()
except Exception as _exc:
    import FreeCAD

    FreeCAD.Console.PrintWarning("[Fission 180] interface size: %s\n" % _exc)

# The version on the splash, in Help > About and in the Windows installer: this module's
# (VERSION), not the one the program was compiled with, which a patch release does not change
# (fission180/program_version.py). Before the splash is drawn, which is now.
try:
    from fission180 import program_version as _program_version

    _program_version.at_start()
except Exception as _exc:
    import FreeCAD

    FreeCAD.Console.PrintWarning("[Fission 180] version on the splash: %s\n" % _exc)

# TechDraw reads its settings from a background thread while it projects a drawing view, and
# FreeCAD's settings are not thread-safe: the groups it reads are made now, in the main thread
# (fission180/techdraw_threads.py; a crash in the tests, run #85).
try:
    from fission180 import techdraw_threads as _techdraw_threads

    _techdraw_threads.prepare()
except Exception as _exc:
    import FreeCAD

    FreeCAD.Console.PrintWarning("[Fission 180] TechDraw settings groups: %s\n" % _exc)

# The Quest (Android): VR is the only screen there. What must be settled before any workbench's
# InitGui.py runs (BIM's and Draft's start-up code not run, ...: fission180/quest_mode.py).
# Nothing happens on a PC.
try:
    from fission180 import quest_mode as _quest_mode

    _quest_mode.at_init()
except Exception as _exc:
    import FreeCAD

    FreeCAD.Console.PrintWarning("[Fission 180] Quest mode at start: %s\n" % _exc)
