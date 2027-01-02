# SPDX-License-Identifier: LGPL-2.1-or-later
"""What people see of the choice of a language (language_choice.py has the rules): the line under Preferences >
General > User Language and in Help > About for a language that no native speaker has read yet, the words about the
restart, and Home's line at the first start in another language than English.

Each of them is in the language itself and in English: a person who cannot read the one can read the other."""

from . import language_choice as core
from . import i18n, log, warn
from .compat import QtCore, QtGui, QtWidgets
from .i18n import tr

OPEN_URL = None  # (tests: a function taking the address instead of the browser)
ABOUT = "Gui::Dialog::AboutDialog"


def _both(code, text, **values):
    """`text` (marked with tr() where it is written) in the language `code`, a line break, and in English."""
    first, last = core.said_in(code, i18n.english(text), **values), i18n.fill(i18n.english(text), values)
    return last if first in ("", last) else first + "\n" + last


def state_text(code):
    """"translated by AI, not yet checked by a native speaker" in that language and in English; "" for a language
    that was checked, and for English."""
    if not core.unchecked(code):
        return ""
    return _both(code, tr("translated by AI, not yet checked by a native speaker"))


def restart_text(code):
    """What Preferences says once another language was chosen: in that language, and in the window's of now."""
    text = tr("Restart Fission 180 to see it in the new language.")
    new, now = core.said_in(code, i18n.english(text)), i18n.shown(text)
    if code == i18n.language():
        return ""  # (changed and changed back)
    return now if new in ("", now) else new + "\n" + now


def open_guide():
    try:
        if OPEN_URL is not None:
            OPEN_URL(core.GUIDE)
        else:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(core.GUIDE))
    except Exception as exc:
        warn("language guide: %s" % exc)


class StateRow(QtWidgets.QWidget):
    """Under the list of languages: who has checked the chosen one, and [Help correct it]."""

    def __init__(self, box):
        super().__init__()
        self.setObjectName("Fission180LanguageState")
        self.box = box
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.text = QtWidgets.QLabel("")
        self.text.setObjectName("Fission180LanguageStateText")
        self.text.setWordWrap(True)
        self.text.setStyleSheet("color: #c3cad4;")
        self.help = QtWidgets.QPushButton(tr("Help correct it"))
        self.help.setObjectName("Fission180LanguageHelp")
        self.help.setAutoDefault(False)
        self.help.setToolTip(tr("Opens the guide in your browser: how to correct a translation, without knowing how to code"))
        self.help.clicked.connect(lambda *_: open_guide())
        row.addWidget(self.text, 1)
        row.addWidget(self.help, 0, QtCore.Qt.AlignTop)
        box.currentIndexChanged.connect(lambda *_: self.refresh())
        self.refresh()

    def refresh(self):
        try:
            text = state_text(self.box.currentData() or core.of_system())
            self.text.setText(text)
            self.setVisible(bool(text))
        except Exception as exc:
            warn("language: %s" % exc)


def about(dialog):
    """Help > About (FreeCAD's window): the same line once, for the language the program is in."""
    if dialog.metaObject().className() != ABOUT or dialog.findChild(QtWidgets.QLabel, "Fission180AboutLanguage"):
        return False
    code = i18n.language()
    text = state_text(code)
    page = dialog.findChild(QtWidgets.QWidget, "tab_about")
    if not text or page is None or page.layout() is None:
        return False
    label = QtWidgets.QLabel("%s: %s" % (core.name_of(code), text))
    label.setObjectName("Fission180AboutLanguage")
    label.setWordWrap(True)
    label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
    page.layout().addWidget(label)
    return True


# -- Home's line --------------------------------------------------------------------------------------
_notice = {"code": None}  # what Home's line of this session is about ("": nothing, or closed)


def _notice_text(code):
    own, name, _rtl = i18n.LANGUAGES[code]
    text = tr("Fission 180 is now in {language}. Change it in Preferences.")
    first = core.said_in(code, i18n.english(text), language=own)
    last = i18n.fill(i18n.english(text), {"language": name})
    return first + "\n" + last if first else last


def _to_preferences():
    try:
        from . import preferences_ui

        preferences_ui.show("general")
    except Exception as exc:
        warn("language: %s" % exc)


class Notice:
    """"Fission 180 ist jetzt auf Deutsch. ... / Fission 180 is now in German. ...  [English] [Preferences] [x]",
    once, on Home: in the first session in a language that nobody chose in Preferences."""

    BUTTONS = ("Fission180HomeLanguageEnglish", "Fission180HomeLanguagePreferences", "Fission180HomeLanguageClose")

    def __init__(self, line_class):
        first = _notice["code"] is None
        if first:
            _notice["code"] = core.to_say()
        self.line = line_class(
            "Fission180HomeLanguage",
            [
                ("English", self.BUTTONS[0], self.english),
                (tr("Preferences"), self.BUTTONS[1], _to_preferences),
                ("x", self.BUTTONS[2], self.close),
            ],
        )
        close = self.line.buttons[self.BUTTONS[2]]
        close.setFixedWidth(28)
        close.setStyleSheet("padding: 4px 0px;")
        close.setToolTip(tr("Hide this for good"))
        code = _notice["code"]
        if code:
            self.line.text.setText(_notice_text(code))
        if code and first:
            core.said()
            log("home: said that Fission 180 is in %s now" % i18n.LANGUAGES[code][1])

    def refresh(self):
        self.line.setVisible(bool(_notice["code"]))

    def english(self):
        """[English]: from the next start on."""
        try:
            core.choose("en")
            from . import preferences_ui

            preferences_ui._write_settings_file()
            log("home: English chosen, from the next start on")
            self.line.text.setText(restart_text("en"))
            self.line.buttons[self.BUTTONS[0]].hide()
        except Exception as exc:
            warn("language: %s" % exc)

    def close(self):
        _notice["code"] = ""
        self.refresh()
