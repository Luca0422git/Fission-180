#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of the Experimental: VR releases (docs/superpowers/specs/2026-12-10-update-lines-design.md).

Used by .github/workflows/fission180-vr-release.yml (Luca's tap: publish a finished VR build)
and fission180-patch-release.yml (a quick VR release):

  vr_release.py candidates --runs runs.json [--run ID]
      prints the ids of the build runs whose files the workflow looks up (the newest green ones
      on experimental-vr, or the one named), one a line
  vr_release.py pick-run --runs runs.json --artifacts DIR [--run ID] [--github-output FILE]
      the build run to publish: the one named, or the newest green one on experimental-vr that
      made BOTH platforms (DIR/<run id>.json: what `gh api .../actions/runs/<id>/artifacts`
      says). A build started with platforms windows or linux is green too; publishing it would
      ship a VR update without the Linux AppImage or the Windows installer.
  vr_release.py prune --releases releases.json [--keep 3]
      prints the VR release tags to delete: all but the newest `keep` (installs in the field
      read only GitHub's 10 newest releases; many VR releases would hide the normal ones)

Pure standard library; nothing here talks to GitHub (the workflow's `gh` does).
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "src", "Mod", "Fission180"))

from fission180 import version_core  # noqa: E402

BRANCH = "experimental-vr"
KEEP = 3
CANDIDATES = 10  # how many of the newest green VR builds are looked at for one of both platforms
# What a release needs of a build, by the names fission180-build.yml uploads them under
# (Fission180-Windows-installer-<tag>, Fission180-Linux-<tag>): (what Luca reads, name prefix)
PLATFORMS = (
    ("the Windows installer", "Fission180-Windows-installer-"),
    ("the Linux AppImage", "Fission180-Linux-"),
)


class VrReleaseError(Exception):
    """A reason nothing is published, in a sentence for Luca."""


def prune(tags, keep=KEEP):
    """The VR release tags older than the ``keep`` newest; never a tag of another line."""
    vr = [t for t in tags or [] if version_core.line_of(t) == version_core.EXPERIMENTAL_VR]
    vr.sort(key=lambda t: version_core.parse(version_core.canonical(t)), reverse=True)
    return vr[keep:]


def artifact_names(pages):
    """The names of a build run's files that can still be downloaded, from the pages of
    `gh api repos/.../actions/runs/<id>/artifacts` (GitHub deletes them after 30 days)."""
    names = []
    for page in pages or []:
        for entry in (page.get("artifacts") or []) if isinstance(page, dict) else []:
            if isinstance(entry, dict) and entry.get("name") and not entry.get("expired"):
                names.append(str(entry["name"]))
    return names


def missing_platforms(names):
    """What a release needs that a build run's files lack ([] when it made both platforms)."""
    return [what for what, prefix in PLATFORMS if not any(str(n).startswith(prefix) for n in names or [])]


def _green(runs):
    """The green build runs on experimental-vr, newest first."""
    good = [
        r
        for r in runs or []
        if isinstance(r, dict) and r.get("head_branch") == BRANCH and r.get("conclusion") == "success"
    ]
    return sorted(good, key=lambda r: r.get("created_at") or "", reverse=True)


def _lacks(run, artifacts):
    """Why a green run cannot be published, in words ("" when it can)."""
    names = (artifacts or {}).get(str(run.get("id")))
    if names is None:
        return "its files were not looked up"
    missing = missing_platforms(names)
    if not missing:
        return ""
    return "it has no %s" % " and no ".join(m.replace("the ", "", 1) for m in missing)


def candidates(runs, wanted=None, limit=CANDIDATES):
    """The ids of the build runs whose files pick_run needs to know: the one named when it is a
    green run on experimental-vr (else none: pick_run says why), or the newest green ones."""
    good = _green(runs)
    if wanted not in (None, "", 0):
        return [r["id"] for r in good if str(r.get("id")) == str(wanted)]
    return [r["id"] for r in good[: max(int(limit), 0)]]


def pick_run(runs, wanted=None, artifacts=None, skipped=None):
    """The build run to publish: ``wanted`` (a run id) if it is a green run on experimental-vr
    that made both platforms, else the newest such run. artifacts: {run id (str): [names of its
    files that can still be downloaded]} (artifact_names); a run not in it is not published
    (its files were not looked up: older than the candidates). skipped: a list told, in a sentence each, which newer green runs were passed over."""
    good = _green(runs)
    if wanted not in (None, "", 0):
        for run in runs or []:
            if isinstance(run, dict) and str(run.get("id")) == str(wanted):
                if run not in good:
                    raise VrReleaseError(
                        "build run %s is not a green build of %s (branch %s, result %s)"
                        % (wanted, BRANCH, run.get("head_branch"), run.get("conclusion"))
                    )
                lacks = _lacks(run, artifacts)
                if lacks:
                    raise VrReleaseError(
                        "build run %s cannot be published: %s. A VR release needs a build of both "
                        "platforms (platforms: both), so that Windows and Linux both get the update"
                        % (wanted, lacks)
                    )
                return run
        raise VrReleaseError("build run %s was not found among the Fission 180 build runs" % wanted)
    if not good:
        raise VrReleaseError("no green Fission 180 build on %s yet: ask Claude to start one" % BRANCH)
    for run in good:
        if str(run.get("id")) not in (artifacts or {}):
            continue  # (older than the candidates whose files were looked up)
        lacks = _lacks(run, artifacts)
        if not lacks:
            return run
        if skipped is not None:
            skipped.append("build run %s (%s)" % (run.get("id"), lacks))
    raise VrReleaseError(
        "no green Fission 180 build on %s made both platforms (the Windows installer and the Linux "
        "AppImage): ask Claude to start one with platforms: both" % BRANCH
    )


def _load(path):
    """JSON from a file; `gh api --paginate` writes one JSON value per page, back to back."""
    with open(path, "r", encoding="utf-8") as handle:
        text = handle.read()
    values, decoder, at = [], json.JSONDecoder(), 0
    while at < len(text):
        while at < len(text) and text[at].isspace():
            at += 1
        if at >= len(text):
            break
        value, at = decoder.raw_decode(text, at)
        values.append(value)
    return values


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="what", required=True)
    look = sub.add_parser("candidates")
    look.add_argument("--runs", required=True, help="gh api .../actions/workflows/<build>/runs output")
    look.add_argument("--run", default="")
    pick = sub.add_parser("pick-run")
    pick.add_argument("--runs", required=True, help="gh api .../actions/workflows/<build>/runs output")
    pick.add_argument("--artifacts", required=True,
                      help="a folder with <run id>.json: gh api .../actions/runs/<id>/artifacts output")
    pick.add_argument("--run", default="")
    pick.add_argument("--github-output", default="")
    cut = sub.add_parser("prune")
    cut.add_argument("--releases", required=True, help="gh api .../releases output")
    cut.add_argument("--keep", type=int, default=KEEP)
    args = parser.parse_args(argv)
    try:
        if args.what in ("candidates", "pick-run"):
            runs = []
            for page in _load(args.runs):
                runs += page.get("workflow_runs", []) if isinstance(page, dict) else page
        if args.what == "candidates":
            for rid in candidates(runs, args.run.strip() or None):
                print(rid)
        elif args.what == "pick-run":
            artifacts = {}
            for name in sorted(os.listdir(args.artifacts)) if os.path.isdir(args.artifacts) else []:
                if name.endswith(".json"):
                    artifacts[name[: -len(".json")]] = artifact_names(_load(os.path.join(args.artifacts, name)))
            skipped = []
            run = pick_run(runs, args.run.strip() or None, artifacts, skipped)
            for line in skipped:
                print("[Fission 180] VR release: skipped %s" % line)
            print("[Fission 180] VR release: build run %s on %s (both platforms)" % (run["id"], run["head_sha"][:8]))
            if args.github_output:
                with open(args.github_output, "a", encoding="utf-8") as handle:
                    handle.write("run=%s\nsha=%s\n" % (run["id"], run["head_sha"]))
        else:
            tags = []
            for page in _load(args.releases):
                tags += [e.get("tag_name") for e in page if isinstance(e, dict)] if isinstance(page, list) else []
            for tag in prune(tags, args.keep):
                print(tag)
    except VrReleaseError as exc:
        print("::error::%s" % exc)
        print("[Fission 180] VR release: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
