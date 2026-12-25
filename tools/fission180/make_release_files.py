#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes the three generated files of a Fission 180 release (brief beta-release.md, R3):

  fission180-release.json  what the update check reads: version, tag, core id, date, the release
                         notes' address, the files by role, every file's SHA-256 and one
                         line of what changed (the Android app's update box shows it)
  SHA256SUMS.txt         the same hashes in the format `sha256sum -c` reads
  release-notes.md       the GitHub release's text: this version's section of CHANGELOG.md, which
                         file to download, the fixed "Windows protected your PC" text
                         (docs/fission180/smartscreen.md), how to update, the checksums

  tools/fission180/make_release_files.py --tag fission180-v0.1.0-beta --core abc1234 \\
      --assets DIR --out DIR [--date YYYY-MM-DD] [--repo OWNER/NAME] [--require-all]
      [--patch-of VERSION]   (a patch release: its notes start by saying so)

--assets is searched (all sub-folders) for the installer (*-installer.exe), the portable build
(*.7z), the AppImage (*.AppImage), the quick update (Fission180-quick-update-*.zip) and, when there
is one, the app for the Quest and Android phones and tablets (Fission180*.apk).
--require-all: the first four must be there (a release from a tag); without it a missing one is
just left out (a manual dry run of one platform). The app is never required: a release has it
when its build made one (docs/fission180/quest-native/apk-releases.md).

The functions are pure (text in, text out) and unit tested with temp-folder fixtures
(Fission180Tests/unit/test_make_release_files.py). The command line fails with a clear message
when CHANGELOG.md has no section for the version or smartscreen.md is missing: a release
without them must not go out.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO_ROOT, "src", "Mod", "Fission180"))
from fission180 import version_core  # noqa: E402  (pure Python, no FreeCAD)

DEFAULT_REPO = "Luca0422git/Fission-180"
# the roles a release from a tag must have, and the optional ones (the Android app); updaters
# in the field read only the roles they know (update_core.ROLES), so a new role is safe
REQUIRED_ROLES = ("installer", "portable", "appimage", "module")
ROLES = REQUIRED_ROLES + ("apk",)
CHANGELOG = os.path.join(REPO_ROOT, "CHANGELOG.md")
SMARTSCREEN = os.path.join(REPO_ROOT, "docs", "fission180", "smartscreen.md")


class ReleaseFilesError(Exception):
    """A problem to tell the person plainly (the command line prints it and stops)."""


# -- the files of a release ------------------------------------------------------------------
def classify(name):
    """The role of a built file by its name, or "" (checksum files and others are no role)."""
    if name.endswith("-installer.exe"):
        return "installer"
    if name.endswith(".7z"):
        return "portable"
    if name.startswith("Fission180") and name.endswith(".AppImage"):  # (not appimagetool)
        return "appimage"
    if name.startswith("Fission180-quick-update-") and name.endswith(".zip"):
        return "module"
    if name.startswith("Fission180") and name.endswith(".apk"):
        return "apk"
    return ""


def find_assets(folder):
    """{role: path} of the release files below ``folder``. Two files of one role is an error."""
    found = {}
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for name in sorted(files):
            role = classify(name)
            if not role:
                continue
            if role in found:
                raise ReleaseFilesError(
                    "two files for the %s: %s and %s" % (role, found[role], os.path.join(root, name))
                )
            found[role] = os.path.join(root, name)
    return found


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


# -- CHANGELOG.md and smartscreen.md ----------------------------------------------------------
def changelog_section(text, version):
    """The body of ``version``'s section of CHANGELOG.md (the text under a "## " heading that
    names the version, up to the next "## " heading), stripped; None when there is none.
    The heading may be "## 0.1.0-beta", "## [0.1.0-beta] - 2026-10-20", "## v0.1.0-beta (date)":
    the version must stand on its own (0.1.0-beta is not found in a 0.1.0-beta.2 heading)."""
    version = version_core.canonical(version)
    if not version or not isinstance(text, str):
        return None
    name = re.compile(
        r"(?<![0-9A-Za-z_.+-])(?:fission180-v|v)?" + re.escape(version) + r"(?![0-9A-Za-z_+-]|\.[0-9A-Za-z])"
    )
    lines = text.replace("\r\n", "\n").split("\n")
    start = None
    for index, line in enumerate(lines):
        if re.match(r"^##(?!#)\s", line) and name.search(line):
            start = index + 1
            break
    if start is None:
        return None
    body = []
    for line in lines[start:]:
        if re.match(r"^##(?!#)\s", line):
            break
        body.append(line)
    result = "\n".join(body).strip()
    return result or None


def summary_line(section, limit=160):
    """One plain line of what changed (fission180-release.json's "summary": the Android app's update
    box shows it): the section's first paragraph's bold lead (**...**), else its first sentence,
    without Markdown; "" when the section has no text. A bold lead that ends in a colon
    ("**A small update:** ...") only names what follows: the sentence after it is taken."""
    paragraph = []
    for line in (section or "").replace("\r\n", "\n").split("\n"):
        text = line.strip()
        if not text:
            if paragraph:
                break
            continue
        if text.startswith("#") and not paragraph:
            continue
        paragraph.append(text)
    text = " ".join(paragraph)
    bold = re.match(r"^\*\*(.+?)\*\*", text)
    if bold and bold.group(1).rstrip().endswith(":") and text[bold.end():].strip():
        text = text[bold.end():].strip()
        text = text[0].upper() + text[1:]
        bold = None
    if bold:
        text = bold.group(1)
    else:
        text = re.sub(r"^[-*+]\s+", "", text)
        text = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text).replace("**", "").replace("`", "").strip()
    if len(text) > limit:
        text = (text[: limit - 3].rsplit(" ", 1)[0] or text[: limit - 3]) + "..."
    return text


def smartscreen_block(text):
    """The fixed Windows SmartScreen text as a section: its own first-line title becomes a "##"
    heading (any level), or "## Windows protected your PC" is added when it has none."""
    text = text.replace("\r\n", "\n").strip()
    first, _sep, rest = text.partition("\n")
    match = re.match(r"^#{1,6}\s+(.*)$", first)
    if match:
        return "## %s\n%s" % (match.group(1).strip(), rest)
    return "## Windows protected your PC\n\n" + text


# -- the generated files ---------------------------------------------------------------------
def release_json(version, tag, core, date, repo, names, hashes, summary=""):
    """fission180-release.json's text. ``names``: {role: file name}; ``hashes``: {file name: hex};
    ``summary``: one line of what changed (left out when empty; updaters that do not know it
    ignore it)."""
    data = {
        "version": version,
        "tag": tag,
        "core": core,
        "date": date,
        "notes_url": "https://github.com/%s/releases/tag/%s" % (repo, tag),
        "assets": {role: names[role] for role in ROLES if role in names},
        "sha256": {name: hashes[name] for name in sorted(hashes)},
    }
    if summary:
        data["summary"] = summary
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def checksums_text(hashes):
    """SHA256SUMS.txt: `sha256sum -c` format (hash, two spaces, file name), by name."""
    return "".join("%s  %s\n" % (hashes[name], name) for name in sorted(hashes))


def patch_note(version, base_version):
    """The few lines a release without a build (patch_release.py: the base release's program
    with the new Fission 180 files) adds at the top of its notes. A patch number (0.1.0-beta.2.1
    on 0.1.0-beta.2) is "a patch release"; a new beta number (0.1.0-beta.3) says what it is
    built on instead."""
    if version.startswith(base_version + "."):
        first = "**A patch release.**"
    else:
        first = "**Built on %s's program.**" % base_version
    return (
        "%s Only Fission 180's own files changed since %s, so if you have %s "
        "or a later patch, **Help > Check for Updates > Update now** installs %s: on "
        "Windows a small download, on Linux the new AppImage. Fission 180 restarts by itself. The downloads below are %s's program with "
        "%s's Fission 180 files in it."
        % (first, base_version, base_version, version, base_version, version)
    )


def release_notes(version, tag, section, smartscreen, names, hashes, repo=DEFAULT_REPO, patch_of=None):
    parts = [section.strip(), ""]
    if patch_of:
        parts = [patch_note(version, patch_of), ""] + parts
    parts.append("## Which file do I download?")
    parts.append("")
    if "installer" in names:
        parts.append("- **Windows, recommended:** `%s` (the installer)." % names["installer"])
    if "portable" in names:
        parts.append(
            "- **Windows, without installing:** `%s` (unzip it with 7-Zip, then run `bin\\Fission180.exe`)."
            % names["portable"]
        )
    if "appimage" in names:
        parts.append(
            "- **Linux:** `%s` (make it executable with `chmod +x`, then run it)." % names["appimage"]
        )
    if "apk" in names:
        parts.append(
            "- **Meta Quest, Android phones and tablets:** `%s`. Download it on the device itself "
            "(on the Quest, in the headset's browser) and open it; allow installing it if asked. "
            "It installs over an earlier Fission 180 app and keeps your designs."
            % names["apk"]
        )
    parts.append(
        "- You do not need the other files: `fission180-release.json` and the quick update"
        + (" (`%s`)" % names["module"] if "module" in names else "")
        + " are what Fission 180's own updater reads."
    )
    parts += ["", smartscreen_block(smartscreen), ""]
    parts += [
        "## How to update",
        "",
        "Fission 180 checks for updates when it starts (Preferences > General > Updates switches that "
        "off). In Fission 180, open **Help > Check for Updates**, then click **Update now**: it "
        "downloads the new version, checks it against the checksums below and installs it. "
        "You can also download the new installer from this page and run it over the old one.",
        "",
    ]
    if "apk" in names:
        parts += [
            "The Quest and Android app looks for a new version too (from 0.1.0-beta.4.5.3 on): "
            "**Update now** has the browser download the new `.apk`; open the download and it installs "
            "over the app, keeping your designs. Or install the new `.apk` from this page the same way "
            "as the first time.",
            "",
        ]
    if "module" in names:
        parts += [
            "The quick update (`%s`) only swaps Fission 180's own files: unzip it and double-click "
            "`install_update.cmd` (the README inside says more)." % names["module"],
            "",
        ]
    parts += ["## Checksums (SHA-256)", "", "```"]
    parts += ["%s  %s" % (hashes[name], name) for name in sorted(hashes)]
    parts += ["```", ""]
    if "installer" in names:
        parts += [
            "To check a download on Windows, open PowerShell in the folder and run "
            "`Get-FileHash .\\%s -Algorithm SHA256`; the result must be the same as above." % names["installer"],
            "",
        ]
    return "\n".join(parts).rstrip() + "\n"


def build_all(tag, core, date, repo, files, changelog, smartscreen, require_all=False, patch_of=None, line="main"):
    """{file name: text} for the three generated files. ``files``: {role: path of a built
    file}; ``patch_of``: the version a patch release is built on. Raises ReleaseFilesError
    with a plain sentence."""
    if version_core.retired(line):
        raise ReleaseFilesError(
            "the %s line ended (VR is part of Fission 180 since %s): nothing is released on it any more"
            % (line, version_core.RETIRED_LINES[line]["until"])
        )
    version = version_core.canonical(tag)
    if version is None or version_core.tag_for(version, line) != tag:
        raise ReleaseFilesError(
            "%r is not a release tag of the %s line, like %s"
            % (tag, line, version_core.tag_for("0.1.0-beta", line) or "fission180-v0.1.0-beta")
        )
    if not str(core or "").strip():
        raise ReleaseFilesError("the core id is empty (tools/fission180/core_id.sh makes it)")
    if not files:
        raise ReleaseFilesError("no release files found")
    missing = [role for role in REQUIRED_ROLES if role not in files]
    if require_all and missing:
        raise ReleaseFilesError("missing release files: %s" % ", ".join(missing))
    if changelog is None:
        raise ReleaseFilesError("CHANGELOG.md is missing")
    section = changelog_section(changelog, version)
    if section is None:
        raise ReleaseFilesError(
            "CHANGELOG.md has no section for %s (add a heading like '## %s - %s' with what changed)"
            % (version, version, date)
        )
    if smartscreen is None:
        raise ReleaseFilesError("docs/fission180/smartscreen.md is missing")
    names = {role: os.path.basename(path) for role, path in files.items()}
    hashes = {names[role]: sha256_file(path) for role, path in files.items()}
    return {
        "fission180-release.json": release_json(
            version, tag, core, date, repo, names, hashes, summary_line(section)
        ),
        "SHA256SUMS.txt": checksums_text(hashes),
        "release-notes.md": release_notes(
            version, tag, section, smartscreen, names, hashes, repo, patch_of=patch_of
        ),
    }


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return None


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--tag", required=True, help="the release tag, fission180-v<version>")
    parser.add_argument("--core", required=True, help="the core id (tools/fission180/core_id.sh)")
    parser.add_argument("--assets", required=True, help="folder with the built files")
    parser.add_argument("--out", required=True, help="folder for the three generated files")
    parser.add_argument("--date", default="", help="YYYY-MM-DD (default: today, UTC)")
    parser.add_argument("--repo", default=DEFAULT_REPO)
    parser.add_argument("--changelog", default=CHANGELOG)
    parser.add_argument("--smartscreen", default=SMARTSCREEN)
    parser.add_argument("--require-all", action="store_true")
    parser.add_argument("--patch-of", default="", help="a patch release: the version it is built on")
    parser.add_argument("--line", default="main", help="the update line (src/Mod/Fission180/LINE)")
    parser.add_argument(
        "--list-file", default="", help="write the paths to attach to the GitHub release here, one per line"
    )
    args = parser.parse_args(argv)
    date = args.date or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    try:
        files = find_assets(args.assets)
        made = build_all(
            args.tag, args.core, date, args.repo, files,
            _read(args.changelog), _read(args.smartscreen), args.require_all,
            patch_of=version_core.canonical(args.patch_of) if args.patch_of else None,
            line=args.line,
        )  # fmt: skip
    except ReleaseFilesError as exc:
        print("[Fission 180] make_release_files: %s" % exc, file=sys.stderr)
        return 1
    os.makedirs(args.out, exist_ok=True)
    for name, text in made.items():
        with open(os.path.join(args.out, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    if args.list_file:
        attach = [files[role] for role in ROLES if role in files]
        attach += [os.path.join(args.out, name) for name in ("fission180-release.json", "SHA256SUMS.txt")]
        with open(args.list_file, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("".join(path + "\n" for path in attach))
    print("[Fission 180] release files for %s written to %s: %s" % (args.tag, args.out, ", ".join(made)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
