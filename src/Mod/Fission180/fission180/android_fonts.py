# SPDX-License-Identifier: LGPL-2.1-or-later
"""Android: Fission's symbol fonts registered with Qt and put first in Qt's fallback lists, so every
character Fission shows is drawn (the backspace key's erase sign, the ribbon's small triangles, the
dimension signs, ...) instead of a box. Why, which fonts and how Qt finds them:
android_fonts_core.py.

quest_mode.at_gui_init() calls install() on Android (the Quest and phones) and in the PC tests
that pretend to be one (FISSION180_TEST_QUEST_MODE); a PC never runs it, so the PC's fonts never
change (and Qt on a PC does not read QT_ANDROID_FONTS). The fonts only fill the gaps of the font in
use: Roboto (or Neon Lights' Chakra Petch) still draws every character it has. Never raises.
"""

import os

from . import ROOT, log, warn
from . import android_fonts_core as core

STATE = {
    "installed": False,  # install() ran to the end
    "families": [],  # Fission's families Qt took, in their fallback order
    "failed": [],  # "<file>: <why>" for a font Qt could not take
    "environment": {},  # Qt's Android fallback lists as set (QT_ANDROID_FONTS...)
}


def install():
    """Puts Fission's fallback families in Qt's Android fallback lists (QT_ANDROID_FONTS and its
    monospace and serif lists), then registers the font files with Qt; registering empties Qt's
    font caches, so text already laid out is looked up again with the new lists. True when every
    font was taken. Never raises."""
    try:
        from .compat import QtGui

        for name, value in core.fallback_environment(os.environ, core.families()):
            os.environ[name] = value  # (Qt reads them from the C environment: os.environ sets it)
            STATE["environment"][name] = value
        got = []
        STATE["failed"] = []
        for path, family in core.font_paths(ROOT):
            ident = QtGui.QFontDatabase.addApplicationFont(path)
            names = QtGui.QFontDatabase.applicationFontFamilies(ident) if ident >= 0 else []
            if family in names:
                got.append(family)
            else:
                STATE["failed"].append("%s: %s" % (os.path.basename(path),
                                                   "Qt could not read it" if ident < 0 else "families %s" % names))  # no-tr
        STATE["families"] = got
        STATE["installed"] = True
        log("Android: characters the interface font lacks are drawn with Fission's fonts %s%s"
            % (", ".join(got) or "(none)", "" if not STATE["failed"] else " (not taken: %s)" % "; ".join(STATE["failed"])))
        return not STATE["failed"]
    except Exception as exc:
        warn("Android: the symbol fonts: %s" % exc)
        return False
