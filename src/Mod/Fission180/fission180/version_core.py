"""Fission 180's version rules in one place (pure Python, no FreeCAD, unit tested).

Versions follow semantic-versioning order:
    0.1.0-beta < 0.1.0-beta.2 < 0.1.0-beta.10 < 0.1.0-rc.1 < 0.1.0 < 0.1.1-beta
A release tag is the version with the prefix ``fission180-v`` (``fission180-v0.1.0-beta``). The
update check, the release notes and the About/Diagnostics/Home texts all go through here, so
"is this newer?" has exactly one answer. Nothing in this module raises: junk gives None/False.
"""

import re

TAG_PREFIX = "fission180-v"

# Update lines (docs/superpowers/specs/2026-12-10-update-lines-design.md): each line publishes
# releases under its own tag prefix. A prefix must never start with TAG_PREFIX: installs from
# before the lines read every tag starting with it as a normal release. LINES are the lines an
# install can follow today (Preferences > Updates from lists them once there are two or more).
MAIN = "main"
EXPERIMENTAL_VR = "experimental-vr"
LINES = {
    MAIN: {"prefix": TAG_PREFIX, "label": "Fission 180"},  # no-tr
}
# Lines that ended. Their names stay readable, as SciForge's did after the rename (legacy.py):
# their tags still parse and line_of still names their line, so the check of the main line
# leaves their releases out; a LINE file or an "Updates from" setting that names one is the main
# line (clean_line); nothing new is tagged on one (tag_for). Experimental: VR (tags
# fission180-exp-vr-v<version>, 0.1.0-beta.4.3.2.vr.1 to .vr.4) ended when VR joined the main
# line as a beta in 0.1.0-beta.4.5.0: VR-line installs move to the main line from there.
RETIRED_LINES = {
    EXPERIMENTAL_VR: {
        "prefix": "fission180-exp-vr-v",
        "label": "Experimental: VR",  # no-tr (the log)
        "until": "0.1.0-beta.4.5.0",  # the first main-line version with VR in it
    },
}


def _every_line():
    return list(LINES.items()) + list(RETIRED_LINES.items())


_PATTERN = re.compile(
    r"^(?:fission180-v|v)?"  # a tag name or a leading v
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"  # pre-release: beta, beta.2, rc.1
    r"(?:\+[0-9A-Za-z.-]+)?$"  # build metadata: ignored when comparing
)


def _split(text):
    """(major, minor, patch, pre-release text or "") or None."""
    try:
        text = text.strip()
        for _name, line in _every_line():
            if line["prefix"] != TAG_PREFIX and text.startswith(line["prefix"]):
                text = text[len(line["prefix"]) :]
                break
        match = _PATTERN.match(text)
    except Exception:
        return None
    if not match:
        return None
    major, minor, patch, pre = match.groups()
    return int(major), int(minor), int(patch), pre or ""


def parse(text):
    """A comparable key for a version or tag name, or None when it is not a version.

    Keys compare with < and ==; a final release sorts after every pre-release of it, numeric
    pre-release parts compare as numbers (beta.10 > beta.2) and sort before words."""
    parts = _split(text) if isinstance(text, str) else None
    if parts is None:
        return None
    major, minor, patch, pre = parts
    if not pre:
        return (major, minor, patch, (1,))
    identifiers = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split("."))
    return (major, minor, patch, (0, identifiers))


def newer(candidate, current):
    """True when ``candidate`` is a later version than ``current`` (False if either is junk)."""
    a, b = parse(candidate), parse(current)
    return a is not None and b is not None and a > b


def is_prerelease(text):
    """True for 0.1.0-beta, 0.1.0-rc.1...; False for 0.1.0 and for junk."""
    parts = _split(text) if isinstance(text, str) else None
    return bool(parts and parts[3])


def canonical(text):
    """The version without a leading v / tag prefix or build metadata, or None."""
    parts = _split(text) if isinstance(text, str) else None
    if parts is None:
        return None
    major, minor, patch, pre = parts
    return "%d.%d.%d%s" % (major, minor, patch, "-" + pre if pre else "")


def tag_for(text, line=MAIN):
    """The release tag of a version on a line: ``fission180-v0.1.0-beta``; None for junk, an
    unknown line or a line that ended (RETIRED_LINES: nothing new is released on it)."""
    version = canonical(text)
    if not version or line not in LINES:
        return None
    return LINES[line]["prefix"] + version


def line_of(tag):
    """The line a release tag belongs to (also a line that ended:
    ``fission180-exp-vr-v0.1.0-beta.4.3.2.vr.4`` is "experimental-vr"), or None when it is no
    release tag of any line."""
    if not isinstance(tag, str) or canonical(tag) is None:
        return None
    for name, line in _every_line():
        if tag.startswith(line["prefix"]) and tag == line["prefix"] + canonical(tag):
            return name
    return None


def retired(value):
    """True when ``value`` names a line that ended (RETIRED_LINES)."""
    return isinstance(value, str) and value in RETIRED_LINES


def clean_line(value):
    """A line an install can follow; anything else (a line that ended, junk) is the main line."""
    return value if isinstance(value, str) and value in LINES else MAIN


def line_label(line):
    return LINES[clean_line(line)]["label"]
