"""Fission 180 > Diagnostics: what version am I on and what could not be found?"""

import sys

import FreeCAD as App

from . import RECENT, __version__, mirror, registry
from .i18n import tr


def report(recent_lines=60):
    """The text of Fission 180 > Diagnostics. recent_lines: how many of the last Fission 180
    messages follow (0: none, and no heading: Report a Problem adds its own 200)."""
    try:
        fc_version = ".".join(str(p) for p in App.Version()[:3])
    except Exception:
        fc_version = "unknown"
    try:
        from .compat import QtCore

        qt = QtCore.qVersion()
    except Exception:
        qt = "unknown"
    try:
        from . import build_info

        build = "%s %s" % (build_info.COMMIT, build_info.DATE)
    except Exception:
        build = "unknown"
    # Which program this is (Fission180.exe since the branding pass, FreeCAD.exe before it)
    # and where its settings live: a Fission 180 must say Fission 180 and %APPDATA%\Fission180, a
    # quick update on FreeCAD says FreeCAD and FreeCAD's folder.
    try:
        program = App.ConfigGet("ExeName")
        home = App.getHomePath()
        settings = App.getUserAppDataDir()
    except Exception:
        program = home = settings = "unknown"
    # The compiled part this build has (the update check installs the small module update only
    # over the same one; "unknown" for a source tree or a quick update from a test run).
    try:
        from . import update_core

        core_id = update_core.installed_core() or "unknown"
    except Exception:
        core_id = "unknown"
    # (sent to whoever helps: English in every language)
    # no-tr: begin
    lines = [
        "Fission 180 %s (build %s)" % (__version__, build.strip()),
        "FreeCAD %s" % fc_version,
        "Python %s" % sys.version.split()[0],
        "Qt %s" % qt,
        "Program: %s in %s" % (program, home),
        "Settings folder: %s" % settings,
        "Update core: %s" % core_id,
        "Update line: %s" % _line_text(),
        "",
    ]
    if registry.MISSING:
        lines.append("Commands not found in this FreeCAD (skipped):")
        lines.extend("  - %s" % m for m in sorted(set(registry.MISSING)))
    else:
        lines.append("All configured commands were found.")
    if recent_lines:
        lines += ["", "Recent Fission 180 messages (newest last):"]
        lines.extend("  " + m for m in RECENT[-recent_lines:])
        if not RECENT:
            lines.append("  (none)")
    # no-tr: end
    return "\n".join(lines)


def run_self_check(dialog, box):
    """Diagnostics > Neon self-check: run it with the dialog out of the way, then show its report
    in the box (ready to copy)."""
    try:
        from .compat import QtCore, QtWidgets
        from . import neon_selfcheck

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        dialog.hide()
        try:
            report = neon_selfcheck.run()
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            dialog.show()
            dialog.raise_()
        box.setPlainText(report)
        return report
    except Exception as exc:
        App.Console.PrintWarning("[Fission 180] Neon self-check: %s\n" % exc)
        return ""


PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr


def _line_text():
    """This build's update line, and the one the update check follows if another."""
    try:
        from . import update_ui, version_core

        own, chosen = update_ui.program_line(), update_ui.line()
        text = version_core.line_label(own)
        if chosen != own:
            text += " (updates from %s)" % version_core.line_label(chosen)  # no-tr
        return text
    except Exception:
        return "unknown"


def test_lines():
    """True when there is an update line besides Fission 180 to switch to (version_core.LINES)."""
    try:
        from . import version_core

        return len(version_core.LINES) > 1
    except Exception:
        return False


def experimental_lines():
    try:
        return bool(App.ParamGet(PARAMS).GetBool("ShowExperimentalLines", False))
    except Exception:
        return False


def set_experimental_lines(on):
    """Diagnostics > Experimental update lines: Preferences > Updates shows Updates from."""
    try:
        App.ParamGet(PARAMS).SetBool("ShowExperimentalLines", bool(on))
        App.Console.PrintMessage(
            "[Fission 180] experimental update lines %s\n" % ("shown" if on else "hidden")
        )
    except Exception:
        pass


def show():
    text = report()
    App.Console.PrintMessage("[Fission 180] diagnostics\n%s\n" % text)
    try:
        import FreeCADGui as Gui
        from .compat import QtGui, QtWidgets

        dialog = QtWidgets.QDialog(Gui.getMainWindow())
        dialog.setWindowTitle(tr("Fission 180 Diagnostics"))
        dialog.resize(760, 520)
        layout = QtWidgets.QVBoxLayout(dialog)
        layout.addWidget(
            QtWidgets.QLabel(tr("Select all and copy this text when reporting a problem:"))
        )
        box = mirror.keep(QtWidgets.QPlainTextEdit(text))
        box.setReadOnly(True)
        box.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        layout.addWidget(box)
        buttons = QtWidgets.QDialogButtonBox()
        copy = buttons.addButton(tr("Copy"), QtWidgets.QDialogButtonBox.ActionRole)
        copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(box.toPlainText()))
        check = buttons.addButton(tr("Neon self-check"), QtWidgets.QDialogButtonBox.ActionRole)
        check.setObjectName("Fission180NeonSelfCheck")
        check.setToolTip(
            tr("Orbits a sample part with the Neon Lights effects off and on, measures the idle CPU\n"
            "and checks the 3D view's shader (about half a minute). Copy the result and send it.")
        )
        check.clicked.connect(lambda: run_self_check(dialog, box))
        if test_lines():  # (none since VR joined Fission 180 as a beta, 0.1.0-beta.4.5.0)
            lines = buttons.addButton(tr("Experimental update lines"), QtWidgets.QDialogButtonBox.ActionRole)
            lines.setObjectName("Fission180ExperimentalLines")
            lines.setCheckable(True)
            lines.setChecked(experimental_lines())
            lines.setToolTip(
                tr("On: Preferences > General > Updates shows 'Updates from', where you can switch to\n"
                "a test line (less tested than the normal versions).")
            )
            lines.toggled.connect(set_experimental_lines)
        buttons.addButton(QtWidgets.QDialogButtonBox.Close)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        dialog.exec_()
    except Exception:
        pass
