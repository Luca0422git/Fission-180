# SPDX-License-Identifier: LGPL-2.1-or-later
"""The slim lines at the top of Home, under the recovery banner and in its style (brief
docs/fission180/dev/briefs/beta-release.md, R2 and R4):

  * after a session that did not end cleanly:
        Fission 180 closed unexpectedly last time.   [Report it] [Dismiss]
  * the first time Fission 180 starts:
        Welcome to Fission 180 0.1.0-beta. It works like Fusion: the ribbon, the timeline, S for
        search. This is a beta: save often.   [Cheat sheet] [Open an example]
        [Report a problem] [x]
  * the first time Fission 180 starts in another language than English (language_ui.py):
        Fission 180 ist jetzt auf Deutsch. ... / Fission 180 is now in German. Change it in
        Preferences.   [English] [Preferences] [x]
No popup, no tour. home_ui.HomeView holds one Notices widget; each line hides itself when
there is nothing to say. The rules are notices_core.py, the crash log is crashlog.py.

Test seams: OPEN_URL (a function taking an address, for the cheat sheet when its file is
missing; None = the browser).
"""

import os
import shutil

from . import ROOT, __version__, log, warn
from . import notices_core as core
from .compat import QtCore, QtGui, QtWidgets
from . import language_fonts, layout_items, screens
from .i18n import tr

ROOT_OF_MODULE = os.path.dirname(ROOT)  # src/Mod/Fission180 (installed: Mod/Fission180)
PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
OPEN_URL = None

# the recovery banner's look (home_ui: #Fission180HomeRecovery); %s is the line's object name
QSS = """
#%s { background: #5a4a2a; border-radius: 3px; }
#Fission180HomeNoticeText { background: transparent; }
"""

_state = {"welcome": None, "sheet": None}


# -- the welcome flag -----------------------------------------------------------------------
def _get_flag():
    import FreeCAD as App

    return App.ParamGet(PREFS).GetBool(core.WELCOME_FLAG, False)


def _set_flag(value):
    import FreeCAD as App

    App.ParamGet(PREFS).SetBool(core.WELCOME_FLAG, bool(value))


def welcome():
    if _state["welcome"] is None:
        _state["welcome"] = core.Welcome(_get_flag, _set_flag)
    return _state["welcome"]


def reset_for_tests(shown=True):
    """The scenario harness: later scenarios of a shared profile start without the welcome
    line (shown=True: the flag says it was shown); a scenario that wants it sets the flag
    False and calls this with shown=False."""
    try:
        _set_flag(shown)
        welcome().reset()
        page = _page()
        if page is not None:
            page.refresh()
    except Exception as exc:
        warn("home notices: %s" % exc)


def _page():
    try:
        from . import home_ui

        view = home_ui.view()
        return getattr(view, "notices", None) if view is not None else None
    except Exception:
        return None


# -- the lines ----------------------------------------------------------------------------------
class Line(QtWidgets.QFrame):
    """One slim line: a text and a few buttons."""

    def __init__(self, name, buttons):
        super().__init__()
        self.setObjectName(name)
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        from . import neon_qss_panels

        neon_qss_panels.style(self, QSS % name, "home_notice")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(12, 6, 8, 6)
        row.setSpacing(6)
        self.text = QtWidgets.QLabel("")
        self.text.setObjectName("Fission180HomeNoticeText")
        self.text.setWordWrap(True)
        row.addWidget(self.text, 1)
        self.buttons = {}
        for label, button_name, callback in buttons:
            button = QtWidgets.QPushButton(label)
            button.setObjectName(button_name)
            button.setFocusPolicy(QtCore.Qt.NoFocus)
            # (a button's own click runs a moment later, as Home's buttons do: a command that
            # opens a dialog must not run inside the click)
            button.clicked.connect(lambda *_, cb=callback: QtCore.QTimer.singleShot(0, cb))
            row.addWidget(button)
            self.buttons[button_name] = button
        self.hide()


class Notices(QtWidgets.QWidget):
    """What Home says besides its designs: the crash line, then the welcome line."""

    def __init__(self):
        super().__init__()
        self.setObjectName("Fission180HomeNotices")
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(6)
        self.crash = Line(
            "Fission180HomeCrash",
            [
                (tr("Report it"), "Fission180HomeCrashReport", report),
                (tr("Dismiss"), "Fission180HomeCrashDismiss", self.dismiss_crash),
            ],
        )
        self.crash.text.setText(core.CRASH_TEXT)
        self.welcome = Line(
            "Fission180HomeWelcome",
            [
                (tr("Cheat sheet"), "Fission180HomeWelcomeSheet", open_cheat_sheet),
                (tr("Open an example"), "Fission180HomeWelcomeExample", open_example),
                (tr("Report a problem"), "Fission180HomeWelcomeReport", report),
                ("x", "Fission180HomeWelcomeClose", self.close_welcome),
            ],
        )
        close = self.welcome.buttons["Fission180HomeWelcomeClose"]
        close.setFixedWidth(28)
        close.setStyleSheet("padding: 4px 0px;")
        close.setToolTip(tr("Hide this for good"))
        self.welcome.text.setText(core.welcome_text(__version__))
        if not core.module_file(ROOT_OF_MODULE, core.EXAMPLE_FILE):
            self.welcome.buttons["Fission180HomeWelcomeExample"].hide()  # not installed: no button
        self.no_font = Line("Fission180HomeNoFont", [])  # (the window's language has no font here)
        self.no_font.text.setText(language_fonts.lacking())
        from . import language_ui

        self.language = language_ui.Notice(Line)
        column.addWidget(self.crash)
        column.addWidget(self.no_font)
        column.addWidget(self.language.line)
        column.addWidget(self.welcome)
        self.no_font.setVisible(bool(language_fonts.lacking()))
        self.refresh()

    def refresh(self):
        """Show each line when it has something to say."""
        try:
            from . import crashlog

            self.crash.setVisible(bool(crashlog.pending()))
        except RuntimeError:
            return
        except Exception as exc:
            warn("home notices: crash line: %s" % exc)
        try:
            self.language.refresh()
            self.welcome.setVisible(welcome().visible())
        except RuntimeError:
            return
        except Exception as exc:
            warn("home notices: welcome line: %s" % exc)

    def showEvent(self, event):
        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self._refresh_safely)

    def _refresh_safely(self):
        try:
            self.refresh()
        except RuntimeError:
            pass
        except Exception as exc:
            warn("home notices: %s" % exc)

    def dismiss_crash(self):
        try:
            from . import crashlog

            crashlog.dismiss()
            log("home: the unexpected-close line was dismissed")
        except Exception as exc:
            warn("home notices: dismiss: %s" % exc)
        self._refresh_safely()

    def close_welcome(self):
        try:
            welcome().close()
            log("home: the welcome line was hidden for good")
        except Exception as exc:
            warn("home notices: %s" % exc)
        self._refresh_safely()


# -- what the buttons do ---------------------------------------------------------------------
def report():
    """Report it / Report a problem: the dialog (report_ui)."""
    try:
        from . import report_ui

        report_ui.open_dialog()
    except Exception as exc:
        warn("home notices: report: %s" % exc)


def open_url(url):
    if OPEN_URL is not None:
        return OPEN_URL(url)
    return QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))


def _size_on(parent, width, height):
    """(width, height) no larger than the screen the window opens on, its title bar and edges
    included: on a phone's 686-pixel-high screen 700 put the Close button off the screen
    (2026-12-14; dialog_fit would only fix it once the window has the keyboard)."""
    try:
        area = screens.of(parent).availableGeometry()
        return max(320, min(width, area.width() - 40)), max(240, min(height, area.height() - 40))
    except Exception:
        return width, height


class CheatSheet(QtWidgets.QDialog):
    """The cheat sheet shown in a window of its own, so it opens without a browser, a Markdown
    program or an internet connection."""

    def __init__(self, parent, markdown):
        super().__init__(parent)
        self.setObjectName("Fission180CheatSheet")
        self.setWindowTitle(tr("Fission 180 cheat sheet"))
        self.resize(*_size_on(parent, 820, 700))
        column = QtWidgets.QVBoxLayout(self)
        self.browser = QtWidgets.QTextBrowser()
        self.browser.setObjectName("Fission180CheatSheetText")
        self.browser.setOpenLinks(False)
        self.browser.setMarkdown(markdown)
        self.browser.anchorClicked.connect(self._link)
        column.addWidget(self.browser, 1)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        close = QtWidgets.QPushButton(tr("Close"))
        close.setObjectName("Fission180CheatSheetClose")
        close.clicked.connect(self.close)
        row.addWidget(close)
        layout_items.add_layout(column, row)

    def _link(self, url):
        try:
            if url.scheme() in ("http", "https"):
                open_url(url.toString())
        except Exception as exc:
            warn("cheat sheet: %s" % exc)


def cheat_sheet_dialog():
    page = _state["sheet"]
    try:
        if page is not None and page.isVisible():
            return page
    except RuntimeError:
        pass
    return None


def open_cheat_sheet():
    """[Cheat sheet]: the module's own copy in a window; the page on GitHub when the copy is
    missing."""
    try:
        import FreeCADGui as Gui

        shown = cheat_sheet_dialog()
        if shown is not None:
            shown.raise_()
            return shown
        path = core.module_file(ROOT_OF_MODULE, core.CHEAT_SHEET_FILE)
        if not path:
            warn("cheat sheet: %s is not installed, opening it on GitHub" % core.CHEAT_SHEET_FILE)
            open_url(core.CHEAT_SHEET_URL)
            return None
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        page = CheatSheet(Gui.getMainWindow(), text)
        page.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        _state["sheet"] = page
        page.show()
        log("home: cheat sheet opened")
        return page
    except Exception as exc:
        warn("home notices: cheat sheet: %s" % exc)
        return None


def open_example():
    """[Open an example]: the Raspberry Pi 5 case. It is copied once to Fission 180's folder
    (the installed copy may be somewhere that cannot be written; an earlier copy, which
    the person may have changed, is never overwritten) and opened from there."""
    try:
        import FreeCAD as App

        from . import home_ui

        source = core.module_file(ROOT_OF_MODULE, core.EXAMPLE_FILE)
        if not source:
            warn("example: %s is not installed" % core.EXAMPLE_FILE)
            return None
        target = core.example_copy_target(App.getUserAppDataDir())
        if not os.path.isfile(target):
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(source, target)
        log("home: opening the example %s" % target)
        return home_ui.open_design(target)
    except Exception as exc:
        warn("home notices: example: %s" % exc)
        return None
