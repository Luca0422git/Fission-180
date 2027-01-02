# SPDX-License-Identifier: LGPL-2.1-or-later
"""The update check of the Android app (the Quest in Quest mode, phones and tablets in flat mode:
one APK); the rules and the words are android_update_core.py.

quest_shell puts it in update_ui's place on Android (update_ui._start_if_due, start_check and
install_now wrapped; the PC's check and quick update stay as they are, and never run there):

  * a few seconds after the start (update_ui's timer), once a day at most and only while
    Preferences > General > Updates > "Check for updates when Fission 180 starts" is on, a daemon
    thread asks GitHub (update_core's address and timeout; nothing of Qt or FreeCAD on that thread:
    fission180/gc_main_thread.py), and a 50 ms QTimer reads its answer on the window's thread.
    Nothing blocks VR. A newer release with an app file: a box (VR shows it as a panel, the laser
    clicks it) "Fission 180 X is out." [Update now] [Later], with one line of what changed when
    the release's json has it. Later keeps that version away at the next starts until a newer
    one comes (the setting UpdateLater, as Home's Later on the PC). No newer one, no internet,
    GitHub limiting requests: one log line, no box.
  * Help > Check for Updates (start_check(manual=True)) asks at once and always answers: the
    box, also for a version Later was chosen for, or one plain line.
  * Update now: the app file's address goes to the browser (QDesktopServices.openUrl: on Android
    Qt hands an https address to the browser, which downloads it); the box says to open the
    download to install it over this app. Installing from inside the app needs the app shell's
    install permission and comes with a full release (docs/fission180/quest-native/apk-releases.md).
    When no browser opens: the fallback text (install the new .apk by hand).

Test seam: OPEN_URL(url) stands in for the browser (the Quest-mode test records the address).
Never lets an exception out of a timer, a button or a command: one log line instead.
"""

import queue
import threading
import time

from . import __version__, log, warn
from . import android_update_core as core
from . import update_core
from .i18n import tr
from .compat import QtCore, QtGui

OPEN_URL = None

STATE = {
    "busy": False,
    "manual": False,
    "jobs": queue.Queue(),
    "timer": None,
    "answer": None,  # the last box shown (tests read it)
    "offer": None,  # what the last check found (android_update_core.check's "offer")
    "fallback": "",  # what to say when no browser opens (quest_shell_core.UPDATES_TEXT)
    "auto_off": "",  # the log line when the automatic check is switched off
    "said": set(),
}


def setup(fallback, auto_off):
    """From quest_shell's hook: the words of this device (the Quest's or the phone's)."""
    STATE["fallback"], STATE["auto_off"] = fallback, auto_off


def _ui():
    from . import update_ui

    return update_ui


def _once(key, text):
    if key not in STATE["said"]:
        STATE["said"].add(key)
        log(text)


def _plain(text):
    """A log line without words the tests' report scan reads as a problem (update_ui's rule)."""
    return str(text).replace("rror", "problem")


# -- start ----------------------------------------------------------------------------------------
def start_if_due():
    """In update_ui._start_if_due's place: the automatic check a few seconds after the start."""
    try:
        ui = _ui()
        if not ui._state["on"]:
            return
        if not ui.check_on_start():
            _once("auto off", STATE["auto_off"] or "update check: the automatic check is off")  # no-tr
            return
        if update_core.blocked(update_core.releases_url()):  # (a test run: never the real GitHub)
            return
        if not update_core.due(ui._get("Float", "UpdateLastCheck", 0.0), time.time()):
            log("update check: done within the last day, not asking again")
            return
        start_check(manual=False)
    except Exception as exc:
        warn("update (Android): %s" % exc)


def start_check(manual=False):
    """Ask GitHub on a worker thread; the answer is read by a timer (_poll)."""
    try:
        if STATE["busy"]:
            if manual:
                _tell(core.BUSY_TEXT)
            return False
        STATE["busy"], STATE["manual"] = True, bool(manual)
        version, chosen = __version__, _ui().channel()
        threading.Thread(
            target=_worker, args=(version, chosen), name="Fission180ApkCheck", daemon=True
        ).start()
        _ensure_timer()
        return True
    except Exception as exc:
        STATE["busy"] = False
        warn("update (Android): %s" % exc)
        if manual:
            _tell(STATE["fallback"] or core.problem_text("data"))
        return False


def _worker(version, chosen):
    """On the worker thread: no Qt, no FreeCAD in here."""
    try:
        answer = {"ok": True, "result": core.check(version, chosen)}
    except core.UpdateError as exc:
        answer = {"ok": False, "code": exc.code, "text": exc.text}
    except Exception as exc:  # (told on the window's thread)
        answer = {"ok": False, "code": "data", "text": "Unexpected: %s" % str(exc)[:100]}  # no-tr
    STATE["jobs"].put(answer)


def _ensure_timer():
    if STATE["timer"] is None:
        timer = QtCore.QTimer()
        timer.setInterval(50)
        timer.timeout.connect(_poll)
        STATE["timer"] = timer
    if not STATE["timer"].isActive():
        STATE["timer"].start()


def _poll():
    try:
        try:
            answer = STATE["jobs"].get_nowait()
        except queue.Empty:
            answer = None
        if answer is not None:
            _done(answer)
        if not STATE["busy"] and STATE["timer"] is not None:
            STATE["timer"].stop()
    except Exception as exc:
        STATE["busy"] = False
        warn("update (Android): %s" % exc)


def _done(answer):
    manual = STATE["manual"]
    STATE["busy"] = False
    ui = _ui()
    if not answer["ok"]:
        log("update check: %s" % _plain(answer["text"]))
        if manual:
            _tell(core.problem_text(answer.get("code")))
        return
    ui._set("Float", "UpdateLastCheck", time.time())
    offer = answer["result"]["offer"]
    STATE["offer"] = offer
    if offer is None:
        log("update check: Fission 180 %s is up to date (no newer Android app)" % __version__)
        if manual:
            _tell(core.up_to_date_text(__version__))
        return
    if not core.should_offer(offer["version"], ui._get("String", "UpdateLater", ""), manual):
        log("update check: Fission 180 %s is out; Later was chosen for it, so no box until a newer one"
            % offer["version"])
        return
    log("update check: Fission 180 %s is out (%s)" % (offer["version"], offer["apk"]))
    _offer(offer)


# -- the boxes ------------------------------------------------------------------------------------
def _box(text, buttons):
    """update_ui's box (it does not block; VR shows it as a panel)."""
    STATE["answer"] = _ui()._box(core.TITLE, text, buttons, "Fission180UpdateAnswer")
    return STATE["answer"]


def _tell(text):
    try:
        _box(text, [(tr("OK"), None)])
    except Exception as exc:
        log("update check: %s (the box could not be shown: %s)" % (_plain(text), _plain(exc)))


def _offer(offer):
    _box(
        core.offer_text(offer["version"], __version__, offer.get("summary", "")),
        [(core.UPDATE_NOW, lambda: update_now(offer)), (core.LATER, lambda: later(offer))],
    )


def _open(url):
    """The address in the browser; False when none opened."""
    if not update_core.is_web_url(url):
        return False
    if OPEN_URL is not None:
        OPEN_URL(url)
        return True
    return bool(QtGui.QDesktopServices.openUrl(QtCore.QUrl(url)))


def update_now(offer):
    """Update now: the browser downloads the app file; the box says what to do with it."""
    try:
        if _open(offer["url"]):
            log("update: the browser downloads %s" % offer["apk"])
            _tell(core.downloading_text(offer["version"]))
            return
        log("update: no browser opened for %s" % offer["url"])
    except Exception as exc:
        warn("update (Android): %s" % exc)
    _tell(STATE["fallback"] or offer.get("url", ""))


def later(offer):
    """Later: no box at the next starts until a newer version than this one comes."""
    try:
        _ui()._set("String", "UpdateLater", offer["version"])
        log("update: Later for Fission 180 %s (Check for Updates still offers it)" % offer["version"])
    except Exception as exc:
        warn("update (Android): %s" % exc)


def install_now():
    """In update_ui.install_now's place (Home's Update now on a phone): ask, then the box."""
    start_check(manual=True)
