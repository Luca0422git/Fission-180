# SPDX-License-Identifier: LGPL-2.1-or-later
"""The pure logic of Fission's Android side (fission180/quest_android.py), for the Quest and for a
spare phone: where designs are saved, and what the status screen says when VR cannot start. Unit
tested in Fission180Tests/unit/test_quest_android_core.py; nothing here imports FreeCAD or Qt.

What the app's activity tells Python (tools/fission180/android/app/android/src/org/fission180/
FissionActivity.java, in the environment before Qt starts):
  F180_VR_HEADSET        "1" a VR headset (the Quest), "0" a phone or tablet (no VR)
  F180_SHARED_DOCUMENTS  the shared Documents folder (/storage/emulated/0/Documents)
  F180_ALL_FILES_ACCESS  "1" when the person gave Fission 180 all-files access (Android's
                         MANAGE_EXTERNAL_STORAGE), else "0"
  F180_RESULTS_DIR       the app's folder `adb pull` can read (install-status.txt, the status file)

Designs (designs_place): Luca's choice (2026-12-14) is the shared Documents folder, which survives
an uninstall, shows over USB and in the Quest's Files app, and holds what other apps save there.
Fission may use it only with all-files access: without it Android lets an app see only the files it
made itself since it was installed. So: all-files access given and the folder writable -> the
shared folder; otherwise the app's own folder, as before (Android deletes it with the app), with a
notice that says how to give the access. Recovery copies and settings always stay in the app's
private folder.

The status screen (status_text, StatusScreen): plain Android text over Qt's empty view (the app
shows nothing else outside VR). It says which start steps were reached, why VR could not start,
where designs go and where the logs are. It appears at once on a device that is not a VR headset
(a phone has no VR runtime), and on a headset only after VR failed to start STATUS_AFTER_FAILURES
times in a row (a first failure can be the runtime still waking up); it goes when VR starts.
"""

import os
from .i18n import known_text, tjoin, tr, trn

PACKAGE = "org.fission180.Fission180"
DESIGNS_FOLDER = "Fission 180 Designs"  # (the same name as on the PC: Documents/Fission 180 Designs)  # no-tr
SHARED_DOCUMENTS_DEFAULT = "/storage/emulated/0/Documents"
GRANT_IN_SETTINGS = tr("Settings > Apps > Fission 180 > All files access")
STATUS_FILE = "status-screen.txt"  # in F180_RESULTS_DIR: what the status screen shows (adb pull)
STATUS_AFTER_FAILURES = 3  # on a VR headset: failed VR starts in a row before the screen appears

STEPS = ("Python", "FreeCAD", "Fission", "Quest mode")  # no-tr

YES_WORDS = ("1", "true", "yes", "on")
NO_WORDS = ("0", "false", "no", "off")


def _flag(environ, name):
    """True, False or None (not set: unknown)."""
    value = str(environ.get(name, "") or "").strip().lower()
    if value in YES_WORDS:
        return True
    if value in NO_WORDS:
        return False
    return None


def is_headset(environ):
    """True on a VR headset, False on a device the activity found has no VR (a phone), None when
    the activity did not say (a PC test)."""
    return _flag(environ, "F180_VR_HEADSET")


# -- where designs go ------------------------------------------------------------------------------
def shared_designs_folder(environ):
    """<shared Documents>/Fission 180 Designs."""
    documents = str(environ.get("F180_SHARED_DOCUMENTS", "") or "").strip() or SHARED_DOCUMENTS_DEFAULT
    return os.path.join(documents, DESIGNS_FOLDER)


def designs_place(environ, writable):
    """Where designs are saved and opened by default. writable(folder) -> True when the folder
    exists or could be made and a file can be written in it (the caller's check; tests pass a
    stand-in). {"shared": bool, "folder": the shared folder (or None: the app's own folder, the
    caller knows it), "notice": None or the plain sentence the person should see (the shared
    folder could not be used), "why": a short reason for the log}."""
    shared = shared_designs_folder(environ)
    access = _flag(environ, "F180_ALL_FILES_ACCESS")
    if access is False:
        why = tr("Fission 180 has no all-files access")
    else:
        try:
            ok = bool(writable(shared))
        except Exception as exc:
            ok = False
            why = tr("the shared Documents folder cannot be written ({error})", error=exc)
        else:
            why = tr("the shared Documents folder cannot be written")
        if ok:
            return {"shared": True, "folder": shared, "notice": None, "why": "all-files access given"}  # no-tr
    return {"shared": False, "folder": None, "notice": fallback_notice(shared, why), "why": why}


def fallback_notice(shared, why):
    """What the person is told when designs go to the app's own folder instead of the shared one."""
    return (tr("Designs are saved in Fission's own folder on this device, not in {folder} ({reason}). Android deletes "
            "that folder when Fission 180 is uninstalled. To keep designs in the shared Documents "
            "folder, turn on {setting}, then start Fission 180 again.",
            folder=shared, reason=why, setting=GRANT_IN_SETTINGS))


def designs_left_behind(app_folder, names):
    """The notice when designs saved while the shared folder could not be used are still in the
    app's own folder (names: the files in it), or None. Fission never moves them by itself."""
    count = sum(1 for n in names if str(n).lower().endswith(".fcstd"))
    if not count:
        return None
    return trn("{n} design saved earlier is still in Fission's own folder ({folder}), which Android deletes when "
               "Fission 180 is uninstalled: open it and save it into the shared Documents folder to keep it.",
               "{n} designs saved earlier are still in Fission's own folder ({folder}), which Android deletes when "
               "Fission 180 is uninstalled: open each and save it into the shared Documents folder to keep it.",
               count, folder=app_folder)


# -- why VR did not start --------------------------------------------------------------------------
# What Fission180XR says when the device has no OpenXR runtime at all (xr_view.cpp
# Session::createInstance on Android: the loader finds no runtime broker, so its first call fails;
# XR_ERROR_RUNTIME_UNAVAILABLE is -51) and Khronos' loader not starting (xr_android.cpp).
NO_RUNTIME_SIGNS = ("XrResult -51", "XR_ERROR_RUNTIME_UNAVAILABLE", "the OpenXR loader would not start",  # no-tr
                    "no VR runtime found")  # no-tr
NO_MODULE_SIGNS = ("no VR support", "no VR module")  # no-tr


def vr_words(message):
    """VR's own message without the words around it ("VR: VR did not start: <this>")."""
    text = str(message or "").strip()
    for prefix in ("VR: ", "VR did not start: "):  # no-tr
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    return text


def vr_problem(message, headset):
    """The plain reason VR could not start, from VR's own message (vr_view: 'VR did not start:
    ...') and whether the device is a headset (None: not known)."""
    text = vr_words(message)
    if any(sign in text for sign in NO_MODULE_SIGNS):
        return tr("this build of Fission 180 has no VR module")
    if headset is False:
        return tr("this device has no VR runtime (it is not a VR headset)")
    if any(sign in text for sign in NO_RUNTIME_SIGNS):
        return tr("this device has no VR runtime")
    return known_text(text) or tr("VR did not say why")


def shows_at_once(message, headset):
    """True when one failed VR start is enough for the status screen (no VR on this device or
    in this build: trying again cannot help)."""
    words = vr_problem(message, headset)
    return headset is False or words.startswith("this device has no VR runtime") or words.startswith(
        "this build of Fission 180 has no VR module")


class StatusScreen:
    """When the status screen is shown and what it says. failed(message, headset) -> the text to
    show now, or None (not yet: a headset's first failures). started() -> True when the screen was
    shown and must be hidden now. starting(headset) -> the text while the start goes on (a device
    that is not a headset only), or None."""

    def __init__(self, after=STATUS_AFTER_FAILURES):
        self.after = max(1, int(after))
        self.failures = 0  # in a row
        self.shown = False
        self.problem = None  # the plain reason, once VR failed
        self.detail = None  # VR's own words
        self.steps = []  # STEPS reached, in order
        self.notices = []  # sentences the person should see (the designs folder)
        self.designs = None  # where designs go
        self.version = "?"
        self.results = None  # F180_RESULTS_DIR

    def step(self, name):
        if name not in self.steps:
            self.steps.append(name)

    def notice(self, text):
        if text and text not in self.notices:
            self.notices.append(text)

    def failed(self, message, headset):
        self.failures += 1
        self.problem = vr_problem(message, headset)
        self.detail = vr_words(message) or None
        if self.failures >= self.after or shows_at_once(message, headset):
            self.shown = True
            return self.text()
        return None

    def started(self):
        self.failures = 0
        self.problem = self.detail = None
        was, self.shown = self.shown, False
        return was

    def starting(self, headset):
        if headset is not False or self.problem is not None:
            return None
        self.shown = True
        return self.text()

    def text(self):
        return status_text(self.version, self.steps, self.problem, self.detail, self.designs, self.notices,
                           self.results)


def status_text(version, steps, problem, detail, designs, notices, results):
    """The status screen's words (plain text, short lines)."""
    first = tr("Fission 180 {version} started.", version=version) if problem is not None else tr(
        "Fission 180 {version} is starting.", version=version)
    lines = [first, ""]
    lines.append(tr("Start steps:"))
    for name in STEPS:
        lines.append("  %s %s" % ("[x]" if name in steps else "[ ]", name))
    lines.append("  %s VR" % ("[!]" if problem is not None else "[ ]"))
    lines.append("")
    if problem is not None:
        lines.append(tr("VR could not start on this device: {problem}.", problem=problem))
        lines.append(tr("On a phone or tablet Fission 180 opens its own window next (flat mode); on "
                     "a headset it shows itself only in VR."))
        if detail and detail != problem:
            lines.append(tr("(VR said: {detail})", detail=detail))
    else:
        lines.append(tr("This device is not a VR headset: Fission 180 opens its own window when the "
                     "start is done (flat mode)."))
    lines.append("")
    if designs:
        lines.append(tr("Designs: {folder}", folder=designs))
    for text in notices:
        lines.append(text)
    if designs or notices:
        lines.append("")
    lines.append("Logs: adb logcat -b all (Fission 180's lines have the tag Fission180)")  # no-tr
    if results:
        lines.append("Files: adb pull %s (%s, install-status.txt)" % (results, STATUS_FILE))  # no-tr
    return tjoin("\n", lines) + "\n"
