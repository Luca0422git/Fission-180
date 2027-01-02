# SPDX-License-Identifier: LGPL-2.1-or-later
"""The update check of the Android app (the Quest, phones and tablets: one APK), its rules (pure
Python: no FreeCAD, no Qt; unit tested in Fission180Tests/unit/test_android_update_core.py).
fission180/android_update.py is the window side.

The PC's check (update_core) downloads and installs the new files itself; the app cannot yet:
installing an APK from inside an app needs the install permission (REQUEST_INSTALL_PACKAGES) and
a FileProvider in the app shell, which changes only with a full release
(docs/fission180/quest-native/apk-releases.md). Until then "Update now" hands the new APK's
address to the browser: it downloads it, the person opens the download and Android installs it
over the app (same signing key: designs and settings stay).

What is here:
  * check(): GitHub's releases (update_core's address, its one GET with a timeout, its rate-limit
    and offline answers), the newest release newer than this app that has an Android app file
    (a release without one is skipped: a patch may go out without an APK), on the channel chosen
    (update_core.choose: version_core orders versions), and one line of what changed from its
    fission180-release.json ("summary", when it has one);
  * apk_name(): which file of a release is the app (the json's role "apk", else the name);
  * should_offer(): Later keeps a version away until a newer one comes; Check for Updates always
    offers it;
  * the words the person reads.
Never raises for bad input from the network: junk gives None / "" or an UpdateError.
"""

import json

from . import update_core, version_core
from .i18n import tr

UpdateError = update_core.UpdateError
MANIFEST_NAME = update_core.MANIFEST_NAME
SUMMARY_LIMIT = 160  # characters of the "what changed" line


# -- which file is the app ------------------------------------------------------------------------
def is_apk(name):
    """A Fission 180 Android app file: Fission180_v<version>-Android-arm64.apk (make_release_files
    names it; any Fission180*.apk is taken, as make_release_files.classify does)."""
    return isinstance(name, str) and name.startswith("Fission180") and name.lower().endswith(".apk")


def apk_name(release, named=""):
    """The release's app file name ("" when it has none). ``named``: the name its
    fission180-release.json gives the role "apk" (taken when the release really lists it)."""
    assets = (release or {}).get("assets") or {}
    if named and is_apk(named) and named in assets:
        return named
    found = sorted(name for name in assets if is_apk(name))
    arm64 = [name for name in found if "android-arm64" in name.lower()]
    return (arm64 or found or [""])[0]


# -- what the release's json adds -----------------------------------------------------------------
def one_line(text, limit=SUMMARY_LIMIT):
    """``text`` as one plain line of at most ``limit`` characters ("" for anything else)."""
    if not isinstance(text, str):
        return ""
    line = " ".join(text.replace("**", "").replace("`", "").split())
    if len(line) > limit:
        cut = line[: limit - 3].rsplit(" ", 1)[0]
        line = (cut or line[: limit - 3]) + "..."
    return line


def read_extra(raw, version):
    """{"apk": file name or "", "summary": one line or ""} from fission180-release.json's text
    (bytes or str), for ``version`` only (a json of another version gives nothing). Never raises."""
    extra = {"apk": "", "summary": ""}
    try:
        if isinstance(raw, (bytes, bytearray)):
            raw = bytes(raw).decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict) or version_core.canonical(data.get("version")) != version:
            return extra
        assets = data.get("assets")
        if isinstance(assets, dict) and is_apk(assets.get("apk")):
            extra["apk"] = assets["apk"]
        extra["summary"] = one_line(data.get("summary"))
    except Exception:
        pass
    return extra


# -- the check -------------------------------------------------------------------------------------
def choose(releases, installed_version, channel):
    """The newest release newer than ``installed_version`` that has an app file, or None."""
    with_app = [release for release in releases or [] if apk_name(release)]
    return update_core.choose(with_app, installed_version, update_core.clean_channel(channel, installed_version))


def check(installed_version, channel, get=None):
    """Ask GitHub. {"status": "newer" | "current", "offer": None or {"version", "tag", "page",
    "apk" (file name), "url" (its download address), "size" (bytes, 0 unknown), "summary"}}.
    Raises UpdateError ("offline", "rate", "http", "data") with a plain sentence."""
    get = get or update_core.http_get
    try:
        body = get(update_core.releases_url(), version=installed_version)
        data = json.loads(body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body)
    except UpdateError:
        raise
    except Exception:
        raise UpdateError("data", tr("GitHub's answer could not be read."))
    if not isinstance(data, list):
        raise UpdateError("data", tr("GitHub's answer was not a list of releases."))
    release = choose(update_core.parse_releases(data, version_core.MAIN), installed_version, channel)
    if release is None:
        return {"status": "current", "offer": None}
    extra = {"apk": "", "summary": ""}
    url = (release.get("assets") or {}).get(MANIFEST_NAME)
    if url:
        try:
            extra = read_extra(get(url, version=installed_version), release["version"])
        except UpdateError:
            pass  # (only the "what changed" line is missing: the app file is in GitHub's list)
    name = apk_name(release, extra["apk"])
    return {
        "status": "newer",
        "offer": {
            "version": release["version"],
            "tag": release.get("tag", ""),
            "page": release.get("page", ""),
            "apk": name,
            "url": release["assets"][name],
            "size": (release.get("sizes") or {}).get(name, 0),
            "summary": extra["summary"],
        },
    }


def should_offer(version, skipped, manual):
    """The box comes for ``version``: always when the person asked (Check for Updates); at start
    unless Later was chosen for this version (or a newer one)."""
    if manual or not skipped:
        return True
    try:
        if version_core.canonical(skipped) is None:  # (a setting that is no version hides nothing)
            return True
        return version_core.newer(version, skipped)
    except Exception:
        return True


# -- the words ------------------------------------------------------------------------------------
TITLE = tr("Fission 180 update")
UPDATE_NOW = tr("Update now")
LATER = tr("Later")


def offer_text(version, installed, summary=""):
    text = tr("Fission 180 {version} is out.", version=version)
    if summary:
        text += "\n%s" % summary
    return text + "\n\n" + tr("You have {installed}.", installed=installed)


def downloading_text(version):
    return (
        tr("The browser is downloading Fission 180 {version}: open the download to install it over this app. "
        "Your designs and settings stay.", version=version)
    )


def up_to_date_text(installed):
    return tr("Fission 180 {installed} is up to date.", installed=installed)


def problem_text(code):
    """One line for a check that could not ask GitHub (rate, offline, anything else)."""
    if code == "rate":
        return tr("GitHub is limiting requests right now, so Fission 180 could not look for updates. Try again in an hour.")
    if code == "offline":
        return tr("Could not reach GitHub, so Fission 180 could not look for updates. Check the internet connection.")
    return tr("Could not read GitHub's answer, so Fission 180 could not look for updates. Try again later.")


BUSY_TEXT = tr("Fission 180 is already checking. Wait a moment.")
