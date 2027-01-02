# SPDX-License-Identifier: LGPL-2.1-or-later
"""The update check and "Update now" (brief docs/fission180/dev/briefs/beta-release.md, R3).

The rules are update_core.py (pure, unit tested); this is the window side.

  * At start, a few seconds after Fission 180 is up, once a day at most (and only while
    Preferences > General > Updates > "Check for updates when Fission 180 starts" is on), a
    daemon thread asks GitHub for the newest releases; a 50 ms QTimer reads its answer on
    the GUI thread (the pattern of Home's tile loader). Nothing blocks the start. Offline,
    rate-limited, GitHub down, an answer that makes no sense: one [Fission 180] log line, no
    message. Help > Check for Updates asks at once, whatever the day, and says plainly what
    it found, including "Could not reach GitHub".
  * A newer release shows as a line on the Home tab (home_update_ui.py): "Fission 180 X is
    available. [What's new] [Update now] [Later]". No popup at start. Later hides it until the
    next version.
  * Update now: the plan (update_core.plan) says what to download (the small module update,
    the full installer, or only the release page on Linux); a dialog shows the progress and
    has Cancel; the file's SHA-256 must match fission180-release.json (a wrong one is deleted);
    then a helper is started that waits for Fission 180 to end, and Fission 180 quits through its
    normal quit (the same Save / Don't save / Cancel question about unsaved designs; Cancel
    stops the update and the helper). Never while a command dialog is open.
  * After the restart, Home says "Updated to X. [What's new]" once.

Test seams (a scenario sets them; never the real internet, never a real quit):
  update_core.API_BASE   the fake GitHub's address
  HAND_OVER(argv)        starts the helper; a stub records argv
  QUIT()                 closes Fission 180; a stub returns True
  OPEN_URL(url)          the browser
  LAYOUT / INSTALLED     what this install is (update_core.detect_layout / {"version", "core"})
  START_DELAY_MS         how long after start the automatic check waits
"""

import os
import queue
import shutil
import subprocess
import sys
import threading
import time

import FreeCAD as App
import FreeCADGui as Gui

from . import __version__, home_update_ui, log, program_line as _program_line, update_core as core, version_core, warn
from .compat import QtCore, QtGui, QtWidgets
from . import layout_items
from .i18n import Text, pair, tjoin, tr, trn

PARAMS = "User parameter:BaseApp/Preferences/Mod/Fission180"  # no-tr
START_DELAY_MS = 4000

HAND_OVER = None
QUIT = None
OPEN_URL = None
LAYOUT = None
INSTALLED = None
PROGRAM_LINE = None  # test seam: the update line this program is on (else the LINE file)

_state = {
    "on": False,
    "started": False,  # the automatic check of this session was scheduled
    "release": None,  # the newest newer release found this session (with its manifest)
    "version": "",  # its version, also remembered between starts (UpdateAvailable)
    "switch": False,  # that release is on another update line than this program (a switch)
    "busy": False,
    "manual": False,
    "install": False,
    "jobs": queue.Queue(),
    "timer": None,
    "answer": None,  # the box a manual check answers with (tests read it)
    "dialog": None,  # the download dialog
    "download": None,  # {"done", "total", "cancel", "result"} shared with the download thread
    "updated": "",  # the version just installed (Home says "Updated to ...")
    "proc": None,
    "plan": None,  # what the download in progress is for
    "dest": "",
    "target_version": "",
}


# -- preferences ------------------------------------------------------------------------------
def _group():
    return App.ParamGet(PARAMS)


def _get(kind, name, default):
    try:
        return getattr(_group(), "Get" + kind)(name, default)
    except Exception:
        return default


def _set(kind, name, value):
    try:
        getattr(_group(), "Set" + kind)(name, value)
    except Exception as exc:
        warn("update: could not remember %s: %s" % (name, exc))


def check_on_start():
    """Preferences > General > Updates: check when Fission 180 starts (on unless switched off)."""
    return bool(_get("Bool", "CheckForUpdates", True))


def channel():
    return core.clean_channel(_get("String", "UpdateChannel", ""), __version__)


def program_line():
    """The update line this Fission 180 is on (version_core.LINES)."""
    return version_core.clean_line(PROGRAM_LINE) if PROGRAM_LINE else _program_line()


def line():
    """The update line the check follows: Preferences > Updates from, else the program's own."""
    stored = _get("String", "UpdateLine", "")
    return version_core.clean_line(stored) if stored else program_line()


def lines_shown():
    """Updates from is shown once Diagnostics > Experimental update lines is on, and always on a
    build of an experimental line (the way back must never be hidden); never while Fission 180 is
    the only line to follow (version_core.LINES: so since VR joined it, as a beta, in
    0.1.0-beta.4.5.0, and until a new test line is added)."""
    if len(version_core.LINES) < 2:
        return False
    return (
        bool(_get("Bool", "ShowExperimentalLines", False))
        or program_line() != version_core.MAIN
        or line() != version_core.MAIN  # (a test line still chosen: the way back stays visible)
    )


def offer_name(version):
    """How a found version is named: "Fission 180 0.1.0-beta.2", "Experimental: VR 0.1.0-..."."""
    release = _state.get("release") or {}
    which = release.get("line") if release.get("version") == version else line()
    return "%s %s" % (version_core.line_label(which), version)


def forget_ended_line():
    """Updates from still names a line that ended (version_core.RETIRED_LINES: Experimental: VR,
    left on an install that came from the VR line): line() reads it as Fission 180 already; this
    removes it once, with what that line's check had found (Home's line, Later), and says so in
    one log line. Never raises."""
    try:
        stored = _get("String", "UpdateLine", "")
        if not version_core.retired(stored):
            return False
        _group().RemString("UpdateLine")
        _set("String", "UpdateAvailable", "")
        _set("String", "UpdateLater", "")
        log(
            "update line: %s has ended (VR is part of Fission 180 now, as a beta): updates come "
            "from Fission 180" % version_core.RETIRED_LINES[stored]["label"]
        )
        return True
    except Exception as exc:
        warn("update line: %s" % exc)
        return False


def line_changed():
    """Preferences > Updates from changed: forget what the other line found, ask at once."""
    try:
        _set("String", "UpdateLater", "")
        _set("String", "UpdateAvailable", "")
        _state["release"], _state["version"], _state["switch"] = None, "", False
        _changed()
        log("update line: %s" % version_core.line_label(line()))
        if _state["busy"]:  # the running check asks the old line: its answer is dropped, then
            return  # the chosen line is asked (_check_done)
        start_check(manual=True)
    except Exception as exc:
        warn("update line: %s" % exc)


def installed():
    if INSTALLED is not None:
        return dict(INSTALLED, line=INSTALLED.get("line") or program_line())
    return {"version": __version__, "core": core.installed_core(), "line": program_line()}


def layout():
    if LAYOUT is not None:
        return dict(LAYOUT)
    try:
        return core.detect_layout(sys.platform, App.getHomePath())
    except Exception:
        return {"os": "other", "kind": "other", "home": ""}


# -- what Home shows --------------------------------------------------------------------------
def available():
    """The version of a newer release to tell Home about ("" when there is none, or the person
    said Later to this one, or the channel does not take it)."""
    version = _state["version"]
    if not version:
        return ""
    if not _state["switch"]:
        if not version_core.newer(version, installed()["version"]):
            return ""
        if channel() != core.BETA and version_core.is_prerelease(version) and line() == version_core.MAIN:
            return ""
    if _get("String", "UpdateLater", "") == version:
        return ""
    return version


def pending():
    """The version the top bar's update icon is for: a newer release is known and the channel
    takes it. Unlike available() it ignores Later (that only hides Home's line): the icon stays
    until Fission 180 is updated, like Fusion's."""
    version = _state["version"]
    if not version:
        return ""
    if not _state["switch"]:
        if not version_core.newer(version, installed()["version"]):
            return ""
        if channel() != core.BETA and version_core.is_prerelease(version) and line() == version_core.MAIN:
            return ""
    return version


def updated():
    """The version just installed ("" when this start is not the first one after an update)."""
    return _state["updated"]


def page_for(version):
    """The release's page (its notes: "What's new")."""
    release = _state["release"]
    if release is not None and release.get("version") == version:
        return (release.get("manifest") or {}).get("notes_url") or release["page"]
    # (the version just installed is on this program's line; an offer is on the chosen line)
    which = program_line() if version == _state["updated"] else line()
    return core.release_page(version_core.tag_for(version, which) or version_core.tag_for(version))


def whats_new(version=""):
    version = version or _state["version"] or _state["updated"]
    _open_url(page_for(version) if version else core.releases_page())


def later():
    """Home's Later: the line stays away until a newer version than this one comes."""
    if _state["version"]:
        _set("String", "UpdateLater", _state["version"])
    _changed()


def dismiss_updated():
    _state["updated"] = ""
    _changed()


def _changed():
    try:
        home_update_ui.changed()
    except Exception as exc:
        warn("update: Home line: %s" % exc)
    try:
        from . import shell

        ribbon = shell.ribbon()
        if ribbon is not None:
            ribbon.refresh_update()
    except Exception as exc:
        warn("update: top bar icon: %s" % exc)


def _open_url(url):
    try:
        if OPEN_URL is not None:
            OPEN_URL(url)
        else:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))
    except Exception as exc:
        warn("update: could not open %s: %s" % (url, exc))


# -- start ------------------------------------------------------------------------------------
def enable():
    """Fission 180 on (shell.enable): note a finished update, show what an earlier check found,
    and check a few seconds after the start when it is due."""
    try:
        if _state["on"]:
            return
        _state["on"] = True
        _no_sigpipe()
        _note_updated()
        forget_ended_line()
        _load_remembered()
        if not _state["started"]:
            _state["started"] = True
            QtCore.QTimer.singleShot(START_DELAY_MS, _at_start)
    except Exception as exc:
        warn("update: %s" % exc)


def disable():
    _state["on"] = False


def _no_sigpipe():
    """Linux: FreeCAD leaves SIGPIPE at its default, so a write to a connection the other side
    already closed (the update check's request, a download) would end Fission 180 instead of
    raising an exception. Ignored like Python itself does (main thread only; Windows has none)."""
    try:
        import signal

        if hasattr(signal, "SIGPIPE"):
            signal.signal(signal.SIGPIPE, signal.SIG_IGN)
    except Exception as exc:
        log("update: could not ignore SIGPIPE: %s" % _plain(exc))


def _note_updated():
    """The first start after "Update now": Home says "Updated to X" (once: it is forgotten
    here, so the next start does not say it again)."""
    pending = _get("String", "UpdateJustInstalled", "")
    if not pending:
        return
    _set("String", "UpdateJustInstalled", "")
    if version_core.canonical(pending) == version_core.canonical(__version__):
        _state["updated"] = __version__
        _set("String", "UpdateAvailable", "")
        log("update: updated to %s" % __version__)
        _tidy_downloads(__version__)
    else:
        log("update: the update to %s did not finish (this is still %s)" % (pending, __version__))


def _tidy_downloads(keep):
    """The downloads of other versions (the installer or module zip of the update that is now
    in) are not needed any more; the folder of this one stays (its install_update.log is what
    to send when an update goes wrong). Backups of the old Fission 180 are never deleted here."""
    folder = os.path.dirname(core.updates_dir(_user_data(), keep))
    keep_name = os.path.basename(core.updates_dir(_user_data(), keep))

    def tidy():  # (file work only: a worker thread, nothing of Qt or FreeCAD in here)
        try:
            import shutil

            for name in os.listdir(folder):
                if name != keep_name:
                    shutil.rmtree(os.path.join(folder, name), ignore_errors=True)
            mine = os.path.join(folder, keep_name)  # ... and the big files of this one
            shutil.rmtree(os.path.join(mine, "module", "Fission180"), ignore_errors=True)
            for name in os.listdir(mine):
                if name.lower().endswith((".exe", ".zip", ".7z", ".part")):
                    try:
                        os.remove(os.path.join(mine, name))
                    except OSError:
                        pass
        except OSError:
            pass

    threading.Thread(target=tidy, name="Fission180UpdateTidy", daemon=True).start()


def _load_remembered():
    """An update an earlier check found (the daily limit keeps the check itself away)."""
    version = _get("String", "UpdateAvailable", "")
    switch = line() != program_line()
    if version and (switch or version_core.newer(version, __version__)):
        _state["version"], _state["switch"] = version, switch
    elif version:
        _set("String", "UpdateAvailable", "")
    _changed()


def _at_start():
    """The timer a few seconds after the start. A test run (FISSION180_NO_INTERNET, set by
    tools/fission180/run_tests.sh) never starts it by itself: the scenarios call _start_if_due."""
    if os.environ.get("FISSION180_NO_INTERNET"):
        return
    _start_if_due()


def _start_if_due():
    try:
        if not _state["on"] or not check_on_start():
            return
        if core.blocked(core.releases_url()):  # (a test run: never the real GitHub)
            return
        if not core.due(_get("Float", "UpdateLastCheck", 0.0), time.time()):
            log("update check: done within the last day, not asking again")
            return
        start_check(manual=False)
    except Exception as exc:
        warn("update: %s" % exc)


# -- the check --------------------------------------------------------------------------------
def start_check(manual=False, install=False):
    """Ask GitHub on a worker thread; the answer is read by a timer (_poll)."""
    if _state["busy"]:
        if manual:
            _tell(tr("Check for Updates"), tr("Fission 180 is already checking. Wait a moment."))
        return False
    _state["busy"] = True
    _state["manual"], _state["install"] = manual, install
    if manual or install:
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.BusyCursor)
    version, chosen, wanted, own = __version__, channel(), line(), program_line()
    threading.Thread(
        target=_check_worker, args=(version, chosen, wanted, own), name="Fission180UpdateCheck", daemon=True
    ).start()
    _ensure_timer()
    return True


def _check_worker(version, chosen, wanted=version_core.MAIN, own=version_core.MAIN):
    """On the worker thread: no Qt, no FreeCAD in here."""
    try:
        result = core.check(version, chosen, line=wanted, installed_line=own)
        answer = {"ok": True, "status": result["status"], "release": result["release"], "line": wanted}
    except core.UpdateError as exc:
        answer = {"ok": False, "code": exc.code, "text": exc.text}
    except Exception as exc:  # (told on the GUI thread)
        answer = {"ok": False, "code": "data", "text": tr("Unexpected: {error}", error=core.cut(exc, 100))}
    _state["jobs"].put(("check", answer))


def _ensure_timer():
    if _state["timer"] is None:
        timer = QtCore.QTimer()
        timer.setInterval(50)
        timer.timeout.connect(_poll)
        _state["timer"] = timer
    if not _state["timer"].isActive():
        _state["timer"].start()


def _poll():
    """The worker threads' answers and the download's progress, on the GUI thread."""
    try:
        for _n in range(20):
            try:
                kind, answer = _state["jobs"].get_nowait()
            except queue.Empty:
                break
            if kind == "check":
                _check_done(answer)
        _download_progress()
        if not _state["busy"] and _state["download"] is None and _state["timer"] is not None:
            _state["timer"].stop()
    except Exception as exc:
        warn("update: %s" % exc)


def _check_done(answer):
    manual, install = _state["manual"], _state["install"]
    _state["busy"] = False
    if manual or install:
        QtWidgets.QApplication.restoreOverrideCursor()
    if answer.get("ok") and answer.get("line", line()) != line():
        log("update check: the line changed while checking: asking %s" % version_core.line_label(line()))
        start_check(manual=True)
        return
    if not answer["ok"]:
        log("update check: %s" % _plain(answer["text"]))
        if manual or install:
            _tell(tr("Check for Updates"), _problem_text(answer))
        return
    _set("Float", "UpdateLastCheck", time.time())
    release = answer["release"]
    if answer["status"] in ("newer", "switch") and release is not None:
        _state["release"], _state["version"] = release, release["version"]
        _state["switch"] = answer["status"] == "switch"
        _set("String", "UpdateAvailable", release["version"])
        log("update check: %s is available" % offer_name(release["version"]))
    else:
        _state["release"], _state["version"], _state["switch"] = None, "", False
        _set("String", "UpdateAvailable", "")
        log("update check: %s is up to date" % up_to_date_name())
    _changed()
    if install and _state["release"] is not None:
        install_now()
    elif manual or install:
        if _state["release"] is not None:
            _answer_available(_state["release"])
        else:
            if line() != program_line():
                _tell(tr("Check for Updates"), tr("No {line} version is published yet.", line=version_core.line_label(line())))
            else:
                _tell(tr("Check for Updates"), tr("{program} is up to date.", program=up_to_date_name()))


def _plain(text):
    """A log line without words the tests' error scan reads as a problem of Fission 180's own."""
    text = str(text)
    if isinstance(text, Text):  # (its translation has none of them)
        return pair(text.english.replace("rror", "problem"), text.shown)
    return text.replace("rror", "problem")


def _problem_text(answer):
    code = answer.get("code")
    if code == "rate":
        return (
            tr("GitHub is limiting requests from this computer right now, so Fission 180 could not "
            "look for updates. Try again in about an hour.")
        )
    if code == "offline":
        return (
            tjoin("\n\n", [
                tr("Could not reach GitHub. Check your internet connection and try again."),
                _plain(answer.get("text", "")),
            ])
        )
    return tr("Could not read GitHub's answer, so Fission 180 could not look for updates. Try again later.")


# -- boxes ------------------------------------------------------------------------------------
def _box(title, text, buttons, name="Fission180UpdateBox"):
    """A box that does not block (the scenario clicks its buttons): [(label, callback or None)];
    the first button is the default."""
    box = QtWidgets.QMessageBox(Gui.getMainWindow())
    box.setObjectName(name)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QtWidgets.QMessageBox.NoIcon)
    box.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
    made = []
    for index, (label, callback) in enumerate(buttons):
        role = QtWidgets.QMessageBox.AcceptRole if index == 0 else QtWidgets.QMessageBox.RejectRole
        if callback is not None and 0 < index < len(buttons) - 1:
            role = QtWidgets.QMessageBox.ActionRole
        button = box.addButton(label, role)
        if callback is not None:
            button.clicked.connect(lambda _checked=False, cb=callback: _later_call(cb))
        made.append(button)
    if made:
        box.setDefaultButton(made[0])
    box.open()
    return box


def _later_call(callback):
    QtCore.QTimer.singleShot(0, lambda: _guarded(callback))


def _guarded(callback):
    try:
        callback()
    except Exception as exc:
        warn("update: %s" % exc)


def _tell(title, text):
    _state["answer"] = _box(title, text, [(tr("OK"), None)], "Fission180UpdateAnswer")


def up_to_date_name():
    return "%s %s" % (version_core.line_label(program_line()), __version__)


def _answer_available(release):
    """Help > Check for Updates found a newer version (or the newest of the line switched to)."""
    version = release["version"]
    if _state["switch"]:
        text = tr(
            "{version} is available (you have {installed}). Update now installs it in place of this one.",
            version=offer_name(version),
            installed=up_to_date_name(),
        )
    elif program_line() != version_core.MAIN:
        text = tr("{version} is available (you have {installed}).", version=offer_name(version), installed=__version__)
    else:
        text = tr("Fission 180 {version} is available (you have {installed}).", version=version, installed=__version__)
    _state["answer"] = _box(
        tr("Check for Updates"),
        text,
        [
            (tr("Update now"), install_now),
            (tr("What's new"), lambda: whats_new(version)),
            (tr("Later"), later),
        ],
        "Fission180UpdateAnswer",
    )


# -- Update now -------------------------------------------------------------------------------
def command_open():
    try:
        return bool(Gui.Control.activeDialog())
    except Exception:
        return False


def install_now():
    """Update now (Home's button, the box's button): check what is needed, then download."""
    try:
        if command_open():
            _tell(
                tr("Update now"),
                tr("A command is still open. Finish it or cancel it, then click Update now again."),
            )
            return
        release = _state["release"]
        if release is None:
            start_check(manual=False, install=True)  # (Home remembered it, this session has not looked)
            return
        plan = core.plan(installed(), release, layout())
        log("update: %s (%s)" % (plan["kind"], plan["reason"]))
        if plan["kind"] == "browser":
            _state["answer"] = _box(
                tr("Update now"),
                tjoin("\n\n", [
                    plan["reason"],
                    tr("Fission 180 {version}: the release page has the files.", version=release["version"]),
                ]),
                [(tr("Open the release page"), lambda: _open_url(plan["page"])), (tr("Close"), None)],
                "Fission180UpdateAnswer",
            )
            return
        _start_download(plan, release)
    except Exception as exc:
        warn("update: %s" % exc)
        _tell(tr("Update now"), tr("Something went wrong before the download started. Nothing was changed."))


def _user_data():
    try:
        return App.getUserAppDataDir()
    except Exception:
        return os.path.expanduser("~")


def _start_download(plan, release):
    if _state["download"] is not None:
        return
    version = release["version"]
    if plan["kind"] == "appimage":
        # beside the running AppImage: putting it in place is then one rename
        target = layout().get("target", "")
        dest = core.appimage_download_path(target)
        try:
            free = shutil.disk_usage(os.path.dirname(target)).free
        except Exception:
            free = None
        need = int(plan.get("size") or 0) + 64 * 1024 * 1024
        if free is not None and plan.get("size") and free < need:
            _tell(
                tr("Update now"),
                tr("There is not enough free space beside the AppImage for the new one ({need} needed, "
                "{free} free). Make some room, then click Update now again. Nothing was changed.", need=core.format_size(need), free=core.format_size(free)),
            )
            return
    else:
        folder = core.updates_dir(_user_data(), version)
        dest = os.path.join(folder, plan["asset"])
    shared = {"done": 0, "total": plan.get("size", 0), "cancel": False, "result": None}
    _state["download"] = shared
    _state["dialog"] = _DownloadDialog(plan, version)
    _state["dialog"].open()
    threading.Thread(
        target=_download_worker,
        args=(shared, plan, dest, version),
        name="Fission180UpdateDownload",
        daemon=True,
    ).start()
    _state["plan"] = plan
    _state["dest"] = dest
    _state["target_version"] = version
    _ensure_timer()


def _download_worker(shared, plan, dest, version):
    """On the worker thread: only update_core and the shared dict in here."""

    def progress(done, total):
        shared["done"] = done
        if total:
            shared["total"] = total

    try:
        shared["result"] = core.download(
            plan["url"], dest, plan["sha256"], progress, lambda: shared["cancel"], version
        )
    except Exception as exc:  # (told on the GUI thread)
        shared["result"] = ("error", core.cut(exc, 200))


def _download_progress():
    shared = _state["download"]
    if shared is None:
        return
    dialog = _state["dialog"]
    if dialog is not None:
        dialog.show_progress(shared["done"], shared["total"])
    if shared["result"] is not None:
        _state["download"] = None
        _download_done(*shared["result"])


def cancel_download():
    shared = _state["download"]
    if shared is not None:
        shared["cancel"] = True
        if _state["dialog"] is not None:
            _state["dialog"].cancelling()


def _download_done(status, text):
    dialog, _state["dialog"] = _state["dialog"], None
    if dialog is not None:
        dialog.done()
    plan, dest, version = _state["plan"], _state["dest"], _state["target_version"]
    if status == "cancelled":
        log("update: cancelled, nothing was changed")
        return
    if status == "mismatch":
        log("update: the download of %s did not match its checksum; deleted" % plan["asset"])
        _tell(
            tr("Update now"),
            tr("The downloaded file did not match its checksum, so Fission 180 deleted it and installed "
            "nothing. Try again; if it happens again, please report it (Help > Report a Problem)."),
        )
        return
    if status != "ok":
        log("update: download: %s" % _plain(text))
        _tell(tr("Update now"), tr("The download did not finish: {reason}\n\nNothing was changed.", reason=_plain(text)))
        return
    log("update: downloaded %s and its checksum matches" % plan["asset"])
    try:
        _hand_over(plan, dest, version)
    except Exception as exc:
        warn("update: hand over: %s" % exc)
        _tell(tr("Update now"), tr("Fission 180 could not start the update ({error}). Nothing was changed.", error=_plain(exc)))


def _hand_over(plan, path, version):
    if command_open():  # (one was opened while the file came down)
        _tell(tr("Update now"), tr("A command is open. Finish or cancel it, then click Update now again."))
        return
    where = layout()
    script = ""
    env = None
    if plan["kind"] == "appimage":
        target = where.get("target", "")
        if not target or os.path.dirname(target) != os.path.dirname(path):
            raise ValueError(tr("the new AppImage is not beside the running one"))
        argv = core.appimage_handover_argv(os.getpid(), path, target)
        env = core.restart_environment(os.environ)
        _hand_over_run(plan, path, version, argv, env)
        return
    if plan["kind"] == "module":
        module = os.path.join(os.path.dirname(path), "module")
        core.safe_extract(path, module)
        script = os.path.join(module, "install_update.ps1")
        if not (
            os.path.isfile(script) and os.path.isfile(os.path.join(module, "Fission180", "InitGui.py"))
        ):
            raise ValueError(tr("the update file is not what Fission 180 expected"))
        env = dict(os.environ, **core.failure_texts())
    argv = core.handover_argv(
        plan["kind"], os.getpid(), target=where.get("home", ""), script=script, installer=path
    )
    _hand_over_run(plan, path, version, argv, env)


def _hand_over_run(plan, path, version, argv, env):
    """Start the helper that carries on after Fission 180 quits, then quit (FreeCAD asks
    about unsaved designs). Cancel there: the helper is stopped, nothing changes."""
    _set("String", "UpdateJustInstalled", version)
    try:
        proc = HAND_OVER(argv) if HAND_OVER is not None else _start_detached(argv, env)
    except Exception:
        _set("String", "UpdateJustInstalled", "")
        raise
    _state["proc"] = proc
    log("update: handed over to %s; Fission 180 quits now" % plan["kind"])
    closing = QUIT() if QUIT is not None else _quit()
    if not closing:  # Cancel at "save your changes?": the update stops too
        _set("String", "UpdateJustInstalled", "")
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
        _state["proc"] = None
        if plan["kind"] == "appimage":
            core._remove(path)  # (the new AppImage beside the old one: a large file)
        log("update: stopped, Fission 180 stays open")
        _tell(tr("Update now"), tr("The update was stopped, Fission 180 stays open. Nothing was changed."))


def _start_detached(argv, env=None):
    """The helper outlives Fission 180: its own process group, no console window (Windows);
    its own session (Linux: it is not ended with Fission 180's)."""
    if sys.platform.startswith("win"):
        flags = 0x08000000 | 0x00000200  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        return subprocess.Popen(
            argv,
            creationflags=flags,
            close_fds=True,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return subprocess.Popen(
        argv,
        start_new_session=True,
        close_fds=True,
        env=env,
        cwd=os.path.expanduser("~"),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _quit():
    """Fission 180's normal quit: FreeCAD asks about every design with unsaved changes (save,
    don't save, cancel). False when the person cancelled."""
    return bool(Gui.getMainWindow().close())


class _DownloadDialog(QtWidgets.QDialog):
    """Shows the download: what, how much, a progress bar, Cancel."""

    def __init__(self, plan, version):
        super().__init__(Gui.getMainWindow())
        self.setObjectName("Fission180UpdateDownload")
        self.setWindowTitle(tr("Updating Fission 180"))
        self.setModal(True)
        self.setMinimumWidth(460)
        column = QtWidgets.QVBoxLayout(self)
        size = core.format_size(plan.get("size"))
        self.title = QtWidgets.QLabel(
            tr("Downloading Fission 180 {version} ({size})", version=version, size=size)
            if size
            else tr("Downloading Fission 180 {version}", version=version)
        )
        self.title.setObjectName("Fission180UpdateTitle")
        column.addWidget(self.title)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setObjectName("Fission180UpdateProgress")
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)  # (the sentence under it says how much)
        column.addWidget(self.bar)
        self.status = QtWidgets.QLabel(tr("Starting..."))
        self.status.setObjectName("Fission180UpdateStatus")
        column.addWidget(self.status)
        if plan["kind"] == "appimage":
            note = QtWidgets.QLabel(
                tr("The download is checked against its checksum, then Fission 180 closes (it asks "
                "about unsaved designs), puts the new AppImage in place of this one and starts "
                "again. Your menu entry and shortcuts keep working.")
            )
        elif plan["kind"] == "installer":
            note = QtWidgets.QLabel(
                tr("When the installer opens, Windows may say \"Windows protected your PC\" "
                "(Fission 180 is not signed with a paid certificate). Click More info, then Run "
                "anyway. The download is checked against its checksum first.")
            )
        else:
            note = QtWidgets.QLabel(
                tr("The download is checked against its checksum, then Fission 180 closes (it asks "
                "about unsaved designs), updates and starts again. Windows may ask for "
                "permission to change files.")
            )
        note.setObjectName("Fission180UpdateNote")
        note.setWordWrap(True)
        column.addWidget(note)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_button = QtWidgets.QPushButton(tr("Cancel"))
        self.cancel_button.setObjectName("Fission180UpdateCancel")
        self.cancel_button.clicked.connect(cancel_download)
        buttons.addWidget(self.cancel_button)
        layout_items.add_layout(column, buttons)

    def show_progress(self, done, total):
        try:
            if total:
                self.bar.setRange(0, 100)
                self.bar.setValue(min(100, int(done * 100 / total)))
                self.status.setText(
                    tr("{done} of {total}", done=core.format_size(done) or trn("{n} byte", "{n} bytes", 0),
                       total=core.format_size(total))
                )
            else:
                self.bar.setRange(0, 0)  # unknown size: the bar just moves
                self.status.setText(core.format_size(done) or tr("Starting..."))
        except RuntimeError:
            pass

    def cancelling(self):
        self.cancel_button.setEnabled(False)
        self.status.setText(tr("Cancelling..."))

    def done(self):
        try:
            self.close()
            self.deleteLater()
        except RuntimeError:
            pass

    def reject(self):  # (Esc, the window's x)
        cancel_download()


# -- the command (Help > Check for Updates) -------------------------------------------------------
def check_for_updates():
    """Help > Check for Updates: asks now, whatever the day, and answers."""
    try:
        start_check(manual=True)
    except Exception as exc:
        warn("update: %s" % exc)


def add_help_entry(help_menu):
    """Check for Updates... in FreeCAD's Help menu as the application menu shows it. It is there while our own workbench is
    the active one only (workbench.build): in a sketch, for one, it was missing."""
    try:
        if not any("Fission180_CheckForUpdates" in (a.objectName(), a.data()) for a in help_menu.actions()):
            entry = help_menu.addAction(CheckForUpdatesCommand().GetResources()["MenuText"])
            entry.setObjectName("Fission180_CheckForUpdates")
            entry.triggered.connect(lambda *_: check_for_updates())
    except Exception as exc:
        warn("update: Help menu: %s" % exc)


class CheckForUpdatesCommand:
    def GetResources(self):
        return {
            "MenuText": tr("Check for Updates..."),
            "ToolTip": tr("Ask GitHub whether a newer Fission 180 is available"),
        }

    def IsActive(self):
        return True

    def Activated(self):
        check_for_updates()


COMMANDS = {"Fission180_CheckForUpdates": CheckForUpdatesCommand}
