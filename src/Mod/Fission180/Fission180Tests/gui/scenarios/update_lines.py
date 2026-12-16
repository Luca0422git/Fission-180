# SPDX-License-Identifier: LGPL-2.1-or-later
"""Update lines once VR joined Fission 180 as a beta (0.1.0-beta.4.5.0), against the FAKE GitHub.

The lines came first (docs/superpowers/specs/2026-12-10-update-lines-design.md; Luca, 2026-12-10:
"id perfer to be able to switch to experimental vr and download the big updates through fission
instead of getting the download from github every time"). Then VR joined the main line and the
Experimental: VR line ended (version_core.RETIRED_LINES): Fission 180 is the only line, VR-line
installs move to it, and nothing is ever offered from the VR line again. Old installs: the unit
tests (test_vr_line_ended.py) run the rules they shipped with.

A  Preferences > General > Updates has no "Updates from" row, also with the old Diagnostics
   setting "Experimental update lines" still on: there is no other line to choose.
B  An install that came from the VR line (0.1.0-beta.4.3.2.vr.4, then the full installer of
   0.1.0-beta.4.5.0): its settings still say Updates from: Experimental: VR. The check follows
   Fission 180 anyway; at the start the setting goes (one log line). A newer Fission 180 is offered
   as an update, not a switch, and a VR-line release never, even with a higher number; Update now
   is the quick update (same line, same core).
C  A program whose LINE file still says experimental-vr is on Fission 180 too: "Fission 180
   0.1.0-beta.4.5.0 is up to date." while only VR-line releases are newer.
D  "Updated to 0.1.0-beta.4.5.0 · What's new" opens the Fission 180 release's page.
"""

import FreeCAD as App
from PySide import QtWidgets

from Fission180Tests.gui import fake_github as fg
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"
VERSION = "0.1.0-beta.4.5.0"  # the first Fission 180 with VR in it
NEXT = "0.1.0-beta.4.5.1"
VR4 = "0.1.0-beta.4.3.2.vr.4"  # the last VR-line release
LATER_VR = "0.1.0-beta.4.9.0.vr.1"  # (were one ever published: higher than any Fission 180 here)
VR_PREFIX = "fission180-exp-vr-v"
CORE = "core450"
WINDOWS = {"os": "windows", "kind": "installed", "home": "C:\\Program Files\\Fission180"}
NAMES = ("UpdateLastCheck", "UpdateLater", "UpdateAvailable", "UpdateChannel", "UpdateLine", "ShowExperimentalLines")
s = {}


def group():
    return App.ParamGet(PARAMS)


def forget_prefs():
    for name in NAMES:
        for kind in ("Float", "String", "Bool"):
            try:
                getattr(group(), "Rem" + kind)(name)
            except Exception:
                pass


def answer():
    from fission180 import update_ui

    box = update_ui._state.get("answer")
    try:
        return box if box is not None and box.isVisible() else None
    except RuntimeError:
        return None


def answer_text():
    box = answer()
    return box.text() if box is not None else ""


def close_answer():
    box = answer()
    if box is not None:
        w.click(box.buttons()[-1])
        h.wait_for(lambda: answer() is None, "the answer to close")


def home_line():
    from fission180 import home_ui

    page = home_ui.view()
    found = getattr(page, "update_line", None) if page is not None else None
    return found.text.text() if found is not None and found.isVisible() else ""


def as_program(version, line, core):
    from fission180 import update_ui

    update_ui.__version__ = version
    update_ui.INSTALLED = {"version": version, "core": core, "line": line}
    update_ui.PROGRAM_LINE = line


def reset(version=VERSION, line="main", core=CORE):
    from fission180 import update_ui

    close_answer()
    forget_prefs()
    update_ui._state["release"], update_ui._state["version"] = None, ""
    update_ui._state["switch"], update_ui._state["updated"] = False, ""
    s["fake"].clear()
    as_program(version, line, core)
    update_ui.LAYOUT = dict(WINDOWS)
    update_ui._changed()
    QtWidgets.QApplication.processEvents()


def publish_both():
    """Fission 180 4.5.0 and 4.5.1, and VR-line releases around them (newest first, as GitHub)."""
    s["fake"].publish(VERSION, core=CORE)
    s["fake"].publish(VR4, core="vrcore", tag_prefix=VR_PREFIX)
    s["fake"].publish(NEXT, core=CORE)
    s["fake"].publish(LATER_VR, core="vrcore", tag_prefix=VR_PREFIX)


def manual_check():
    from fission180 import update_ui

    update_ui.start_check(manual=True)
    h.wait_for(lambda: not update_ui._state["busy"] and answer() is not None, "the check to answer")


def dialog():
    from fission180 import preferences_ui

    d = preferences_ui.PreferencesDialog.last
    try:
        return d if d is not None and d.isVisible() else None
    except RuntimeError:
        return None


def open_preferences():
    from fission180 import home_ui

    old = dialog()
    if old is not None:
        old.reject()
        h.settle("Preferences to close")
    home_ui.show()
    h.settle("Home to show")
    w.click(home_ui.view().preferences_button)
    h.wait_for(lambda: dialog() is not None, "Preferences to open")


def line_combo():
    d = dialog()
    combo = d.widgets.get("update_line") if d is not None else None
    try:
        return combo if combo is not None and combo.isVisibleTo(d) else None
    except RuntimeError:
        return None


# -- steps ---------------------------------------------------------------------------------------
def setup():
    from fission180 import home_ui, update_core, update_ui

    s["fake"] = fg.FakeGitHub()
    s["old_base"] = update_core.API_BASE
    update_core.API_BASE = s["fake"].base
    s["old_version"] = update_ui.__version__
    s["opened"] = []
    update_ui.OPEN_URL = s["opened"].append
    reset()
    home_ui.show()
    h.settle("Home to show")


def a_no_updates_from_row():
    from fission180 import diagnostics, update_ui, version_core

    reset()
    h.check("A Fission 180 is the only line", list(version_core.LINES) == ["main"], list(version_core.LINES))
    open_preferences()
    h.check("A no Updates from row", line_combo() is None)
    dialog().reject()
    h.settle("Preferences to close")
    diagnostics.set_experimental_lines(True)  # (the old Diagnostics setting, left on)
    h.check("A ... and none with the old Diagnostics setting on", not update_ui.lines_shown())
    open_preferences()
    h.check("A (Preferences agrees)", line_combo() is None)
    h.shot("preferences_updates_one_line")
    dialog().reject()
    h.settle("Preferences to close")


def b_an_install_from_the_vr_line():
    from fission180 import update_core, update_ui

    reset()
    group().SetBool("ShowExperimentalLines", True)
    group().SetString("UpdateLine", "experimental-vr")  # what vr.4 kept, chosen or by default
    group().SetString("UpdateAvailable", VR4)
    h.check("B Updates from: Experimental: VR is read as Fission 180", update_ui.line() == "main", update_ui.line())
    h.check("B ... and hides no row", not update_ui.lines_shown())
    h.check("B at the start the setting goes", update_ui.forget_ended_line())
    h.check("B ... gone", group().GetString("UpdateLine", "") == "", group().GetString("UpdateLine", ""))
    h.check("B ... with what the VR line's check had found", group().GetString("UpdateAvailable", "") == "")
    h.check("B ... once", not update_ui.forget_ended_line())
    publish_both()
    manual_check()
    text = answer_text()
    h.check("B a newer Fission 180 is offered as an update", text == "Fission 180 %s is available (you have %s)." % (NEXT, VERSION), text)
    h.check("B ... not as a switch", not update_ui._state["switch"])
    h.check("B the VR line's higher number is never offered", LATER_VR not in text and "Experimental" not in text, text)
    h.shot("answer_after_the_vr_line")
    close_answer()
    h.check("B Home's line says the same", home_line() == "Fission 180 %s is available." % NEXT, home_line())
    release = update_ui._state["release"]
    kind = update_core.plan(update_ui.installed(), release, update_ui.layout())["kind"] if release else ""
    h.check("B Update now is the quick update (same line, same core)", kind == "module", kind)


def c_a_line_file_saying_experimental_vr():
    from fission180 import update_ui

    reset(line="experimental-vr")
    h.check("C the program is on Fission 180", update_ui.program_line() == "main", update_ui.program_line())
    h.check("C ... and follows it", update_ui.line() == "main", update_ui.line())
    s["fake"].publish(VERSION, core=CORE)
    s["fake"].publish(LATER_VR, core="vrcore", tag_prefix=VR_PREFIX)
    manual_check()
    text = answer_text()
    h.check("C only a VR-line release is newer: up to date", text == "Fission 180 %s is up to date." % VERSION, text)
    close_answer()
    h.check("C no line on Home", home_line() == "", home_line())


def d_whats_new_after_the_update():
    from fission180 import update_ui

    reset()
    update_ui._state["updated"] = VERSION
    update_ui.whats_new()
    url = s["opened"][-1] if s["opened"] else ""
    h.check("D What's new opens the Fission 180 release", url.endswith("/releases/tag/fission180-v" + VERSION), url)
    update_ui._state["updated"] = ""


def teardown():
    from fission180 import update_core, update_ui

    close_answer()
    d = dialog()
    if d is not None:
        d.reject()
    forget_prefs()
    update_ui.OPEN_URL = None
    update_ui.LAYOUT = update_ui.INSTALLED = update_ui.PROGRAM_LINE = None
    update_core.API_BASE = s["old_base"]
    update_ui.__version__ = s["old_version"]
    update_ui._state["release"], update_ui._state["version"] = None, ""
    update_ui._state["switch"], update_ui._state["updated"] = False, ""
    update_ui._changed()
    try:
        s["fake"].stop()
    except Exception:
        pass
    h.expect_no_errors("the update lines")


h.run(
    "update_lines",
    [
        setup,
        a_no_updates_from_row,
        b_an_install_from_the_vr_line,
        c_a_line_file_saying_experimental_vr,
        d_whats_new_after_the_update,
        teardown,
    ],
    paced_by="state",
)
