#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rules of the Experimental: VR releases (docs/superpowers/specs/2026-12-10-update-lines-design.md).

Used by .github/workflows/fission180-vr-release.yml (Luca's tap: publish a finished VR build)
and fission180-patch-release.yml (a quick VR release):

  vr_release.py pick-run --runs runs.json [--run ID] [--github-output FILE]
      the build run to publish: the one named, or the newest green one on experimental-vr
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


class VrReleaseError(Exception):
    """A reason nothing is published, in a sentence for Luca."""


def prune(tags, keep=KEEP):
    """The VR release tags older than the ``keep`` newest; never a tag of another line."""
    vr = [t for t in tags or [] if version_core.line_of(t) == version_core.EXPERIMENTAL_VR]
    vr.sort(key=lambda t: version_core.parse(version_core.canonical(t)), reverse=True)
    return vr[keep:]


def pick_run(runs, wanted=None):
    """The build run to publish: ``wanted`` (a run id) if it is a green run on experimental-vr,
    else the newest green run there."""
    good = [
        r
        for r in runs or []
        if isinstance(r, dict) and r.get("head_branch") == BRANCH and r.get("conclusion") == "success"
    ]
    if wanted not in (None, "", 0):
        for run in runs or []:
            if isinstance(run, dict) and str(run.get("id")) == str(wanted):
                if run in good:
                    return run
                raise VrReleaseError(
                    "build run %s is not a green build of %s (branch %s, result %s)"
                    % (wanted, BRANCH, run.get("head_branch"), run.get("conclusion"))
                )
        raise VrReleaseError("build run %s was not found among the Fission 180 build runs" % wanted)
    if not good:
        raise VrReleaseError("no green Fission 180 build on %s yet: ask Claude to start one" % BRANCH)
    return max(good, key=lambda r: r.get("created_at") or "")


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
    pick = sub.add_parser("pick-run")
    pick.add_argument("--runs", required=True, help="gh api .../actions/workflows/<build>/runs output")
    pick.add_argument("--run", default="")
    pick.add_argument("--github-output", default="")
    cut = sub.add_parser("prune")
    cut.add_argument("--releases", required=True, help="gh api .../releases output")
    cut.add_argument("--keep", type=int, default=KEEP)
    args = parser.parse_args(argv)
    try:
        if args.what == "pick-run":
            runs = []
            for page in _load(args.runs):
                runs += page.get("workflow_runs", []) if isinstance(page, dict) else page
            run = pick_run(runs, args.run.strip() or None)
            print("[Fission 180] VR release: build run %s on %s" % (run["id"], run["head_sha"][:8]))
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
