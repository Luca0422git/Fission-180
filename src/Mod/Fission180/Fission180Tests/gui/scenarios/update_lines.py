# SPDX-License-Identifier: LGPL-2.1-or-later
"""Update lines (docs/superpowers/specs/2026-12-10-update-lines-design.md; Luca, 2026-12-10: "id
perfer to be able to switch to experimental vr and download the big updates through fission
instead of getting the download from github every time"), against the FAKE GitHub.

A  A normal Fission 180: Preferences > General > Updates has no "Updates from" row.
B  Diagnostics' "Experimental update lines" on: the row is there, "Fission 180" chosen, its
   choices Fission 180 / Experimental: VR.
C  Choosing Experimental: VR and OK checks at once: the answer offers "Experimental: VR
   0.1.0-beta.4.3.2.vr.1" although the normal 0.1.0-beta.4.3.2 is what is installed; Home's
   line and the top bar icon say the same; Update now would use the full installer.
D  Back to Fission 180: up to date (0.1.0-beta.4.3.2 is installed), Home's line gone.
E  No VR release published: "No Experimental: VR version is published yet."
F  A VR build: the row is shown without the Diagnostics switch; a newer VR build is offered;
   choosing Fission 180 offers the normal 0.1.0-beta.4.3.2 although its number is lower.
"""

import FreeCAD as App
from PySide import QtWidgets

from Fission180Tests.gui import fake_github as fg
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import widget_input as w

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"
MAIN_VERSION = "0.1.0-beta.4.3.2"
VR_VERSION = "0.1.0-beta.4.3.2.vr.1"
VR_PREFIX = "fission180-exp-vr-v"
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


def reset(version=MAIN_VERSION, line="main", core="maincore"):
    from fission180 import update_ui

    close_answer()
    forget_prefs()
    update_ui._state["release"], update_ui._state["version"] = None, ""
    update_ui._state["switch"] = False
    s["fake"].clear()
    as_program(version, line, core)
    update_ui.LAYOUT = dict(WINDOWS)
    update_ui._changed()
    QtWidgets.QApplication.processEvents()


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


def choose_line(label):
    """Pick a line in the open Preferences and press OK: the check runs at once."""
    from fission180 import update_ui

    combo = line_combo()
    h.check("the Updates from row is there to choose %s" % label, combo is not None)
    if combo is None:
        return
    combo.setCurrentIndex(combo.findText(label))
    w.click(dialog().ok_button)
    h.wait_for(lambda: not update_ui._state["busy"] and answer() is not None, "the check after the switch")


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


def a_hidden_on_a_normal_build():
    reset()
    open_preferences()
    h.check("A no Updates from row on a normal Fission 180", line_combo() is None)


def b_shown_after_the_diagnostics_switch():
    from fission180 import diagnostics, update_ui

    diagnostics.set_experimental_lines(True)
    h.check("B the switch is remembered", group().GetBool("ShowExperimentalLines", False))
    h.check("B lines are shown now", update_ui.lines_shown())
    open_preferences()
    combo = line_combo()
    h.check("B the Updates from row is there", combo is not None)
    if combo is not None:
        items = [combo.itemText(n) for n in range(combo.count())]
        h.check("B its choices", items == ["Fission 180", "Experimental: VR"], items)
        h.check("B Fission 180 chosen", combo.currentText() == "Fission 180", combo.currentText())
        parent = combo.parentWidget()
        while parent is not None and not isinstance(parent, QtWidgets.QScrollArea):
            parent = parent.parentWidget()
        if parent is not None:
            parent.ensureWidgetVisible(combo)
        h.settle("the page to scroll")
        h.shot("preferences_update_line")


def c_switch_to_vr():
    from fission180 import update_core, update_ui

    s["fake"].publish(MAIN_VERSION, core="maincore")
    s["fake"].publish(VR_VERSION, core="vrcore", tag_prefix=VR_PREFIX)
    choose_line("Experimental: VR")
    box = answer()
    text = box.text() if box is not None else ""
    h.check("C the answer offers the VR build", ("Experimental: VR %s" % VR_VERSION) in text, text)
    h.check("C ... as a switch from what is installed", ("Fission 180 %s" % MAIN_VERSION) in text, text)
    h.shot("answer_switch_to_vr")
    close_answer()
    h.check("C Home's line names the VR build", home_line() == "Experimental: VR %s is available." % VR_VERSION, home_line())
    release = update_ui._state["release"]
    kind = update_core.plan(update_ui.installed(), release, update_ui.layout())["kind"] if release else ""
    h.check("C Update now would use the full installer", kind == "installer", kind)


def d_back_to_main_up_to_date():
    open_preferences()
    choose_line("Fission 180")
    box = answer()
    text = box.text() if box is not None else ""
    h.check("D back on Fission 180: up to date", text == "Fission 180 %s is up to date." % MAIN_VERSION, text)
    close_answer()
    h.check("D Home's line gone", home_line() == "", home_line())


def e_no_vr_release_yet():
    s["fake"].clear()
    s["fake"].publish(MAIN_VERSION, core="maincore")
    open_preferences()
    choose_line("Experimental: VR")
    box = answer()
    text = box.text() if box is not None else ""
    h.check("E no VR version yet", text == "No Experimental: VR version is published yet.", text)
    close_answer()


def f_a_vr_build():
    from fission180 import update_ui

    reset(VR_VERSION, "experimental-vr", "vrcore")
    h.check("F a VR build shows the lines without the switch", update_ui.lines_shown())
    s["fake"].publish(MAIN_VERSION, core="maincore")
    s["fake"].publish("0.1.0-beta.4.3.2.vr.2", core="vrcore", tag_prefix=VR_PREFIX)
    open_preferences()
    combo = line_combo()
    h.check("F Experimental: VR chosen on a VR build", combo is not None and combo.currentText() == "Experimental: VR")
    dialog().reject()
    h.settle("Preferences to close")
    if combo is not None:  # Help > Check for Updates on the VR line
        update_ui.start_check(manual=True)
        h.wait_for(lambda: not update_ui._state["busy"] and answer() is not None, "the check")
        box = answer()
        text = box.text() if box is not None else ""
        h.check("F a newer VR build is offered", "Experimental: VR 0.1.0-beta.4.3.2.vr.2" in text, text)
        close_answer()
    open_preferences()
    choose_line("Fission 180")
    box = answer()
    text = box.text() if box is not None else ""
    h.check("F back to Fission 180 although its number is lower", ("Fission 180 %s" % MAIN_VERSION) in text, text)
    close_answer()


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
    update_ui._state["switch"] = False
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
        a_hidden_on_a_normal_build,
        b_shown_after_the_diagnostics_switch,
        c_switch_to_vr,
        d_back_to_main_up_to_date,
        e_no_vr_release_yet,
        f_a_vr_build,
        teardown,
    ],
    paced_by="state",
)
