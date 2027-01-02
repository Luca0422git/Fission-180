# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR is a beta: its name where it is offered, and the box the first time it is started.

VR came from its own update line (Experimental: VR, 0.1.0-beta.4.3.2.vr.1 to .vr.4) and joined the
main line in 0.1.0-beta.4.5.0 (Luca agreed, 2026-12-16: "Label VR 'beta' in the menu and in its
first-run message"). Where Fission 180 offers VR it says "VR (beta)" (LABEL): the VR command in
UTILITIES > UTILITY (commands.VR, ribbon_config), its tooltip, and View's VR button.

The first time a person starts VR (the VR command or View's VR button) a box comes first and says
plainly what beta means here: which setup has been tested (a Meta Quest 3 through Virtual Desktop
on Windows), which have not (SteamVR, Quest Link, Windows Mixed Reality), and that on Linux only an
X11 desktop works, not Wayland. Start VR starts it and the box does not come again (SEEN); Cancel
starts nothing (the box comes again next time). Fusion shows a short note the first time a preview
feature is used; this does the same in Fission 180's own words.

No box on the Quest (Quest mode starts VR by itself: no desktop to read it on), on a phone (flat
mode has no VR), or while VR runs (the command then ends it). Tests: the scenario harness marks the
box as seen (reset_for_tests), the scenario vr_beta asks for it.

FreeCAD and Qt are imported inside the functions, so the texts are unit tested without FreeCAD
(Fission180Tests/unit/test_vr_beta.py). Nothing here raises.
"""

import sys
from .i18n import tr

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
SEEN = "VRBetaNoticeSeen"  # (bool in PARAMS) Start VR was pressed in the box once

LABEL = tr("VR (beta)")
TIP = (
    tr("Your design in a VR headset, at true size; again to end VR. A beta: tested with a Meta Quest 3 "
    "through Virtual Desktop on Windows (start the Virtual Desktop Streamer first).")
)
TITLE = tr("VR (beta)")
TEXT = (
    tr("VR shows your design in a VR headset at true size, with Fission 180's tools in your hands. "
    "It is a beta: it works, but it is not finished, and it has been tested on one setup only.\n\n"
    "Tested: a Meta Quest 3 through Virtual Desktop on Windows (Virtual Desktop's own OpenXR "
    "runtime, VDXR).\n"
    "Not tested yet: SteamVR, Quest Link and Windows Mixed Reality headsets. They may work; if "
    "yours does not, please tell us (Help > Report a Problem).\n"
    "Linux: only an X11 desktop works, not Wayland.\n\n"
    "Before you start: open your headset's PC app (for the Quest 3, the Virtual Desktop Streamer), "
    "put the headset on and connect it to this computer, then press Start VR.")
)
START = tr("Start VR")
CANCEL = tr("Cancel")
BOX_NAME = "Fission180VRBeta"

_STATE = {"box": None}


def _log(msg):
    try:
        from . import log

        log(msg)
    except Exception:
        pass


def _warn(msg):
    try:
        from . import warn

        warn(msg)
    except Exception:
        pass


def _group():
    import FreeCAD as App

    return App.ParamGet(PARAMS)


def seen():
    """True once Start VR was pressed in the box (and when the setting cannot be read: never in
    the way of VR)."""
    try:
        return bool(_group().GetBool(SEEN, False))
    except Exception:
        return True


def _set_seen(value):
    try:
        _group().SetBool(SEEN, bool(value))
    except Exception as exc:
        _warn("VR (beta): could not remember the box: %s" % exc)


def reset_for_tests(seen_already=True):
    """The scenario harness: every scenario starts with the box seen (VR starts at once, as
    before the box); the scenario vr_beta asks for it with seen_already=False."""
    _set_seen(seen_already)
    _close()


def _quiet():
    """No box: VR runs (the command ends it), or Fission runs on the Quest or a phone."""
    try:
        from . import vr_view

        if vr_view.running():
            return True
    except Exception:
        return True
    for name in ("quest_mode", "flat_mode"):
        module = sys.modules.get("fission180." + name)  # (only ever loaded on the Quest / a phone)
        try:
            if module is not None and module.active():
                return True
        except Exception:
            pass
    return False


def box():
    """The box when it is open (tests), else None."""
    found = _STATE["box"]
    try:
        return found if found is not None and found.isVisible() else None
    except RuntimeError:
        return None


def _close():
    found = box()
    _STATE["box"] = None
    if found is not None:
        try:
            found.close()
        except RuntimeError:
            pass


def start(go):
    """The VR command and View's VR button: ``go()`` (vr_view.toggle) at once, or, the first time
    VR is started, once Start VR is pressed in the box. Returns what go() returned, or False while
    the box is open. Never raises."""
    try:
        if seen() or _quiet():
            return go()
        if box() is not None:  # (asked again while it is open: the same box, in front)
            box().raise_()
            return False
        _STATE["box"] = _show(go)
        return False
    except Exception as exc:
        _warn("VR (beta): %s" % exc)
        try:
            return go()
        except Exception as inner:
            _warn("VR: %s" % inner)
            return False


def _show(go):
    """The box (not modal: nothing waits on it, the 3D view and its timers go on)."""
    import FreeCADGui as Gui

    from .compat import QtCore, QtWidgets

    found = QtWidgets.QMessageBox(Gui.getMainWindow())
    found.setObjectName(BOX_NAME)
    found.setWindowTitle(TITLE)
    found.setText(TEXT)
    found.setIcon(QtWidgets.QMessageBox.Information)
    found.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
    yes = found.addButton(START, QtWidgets.QMessageBox.AcceptRole)
    found.addButton(CANCEL, QtWidgets.QMessageBox.RejectRole)
    found.setDefaultButton(yes)
    yes.clicked.connect(lambda _checked=False: QtCore.QTimer.singleShot(0, lambda: _started(go)))
    found.open()
    _log("VR (beta): the first start: what VR is and what has been tested, before it starts")
    return found


def _started(go):
    """Start VR in the box: not shown again, then VR starts."""
    try:
        _STATE["box"] = None
        _set_seen(True)
        _log("VR (beta): Start VR")
        go()
    except Exception as exc:
        _warn("VR: %s" % exc)
