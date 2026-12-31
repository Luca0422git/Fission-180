#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""How many nights (README.md): three after a big update, or after the parts are made up another way, and no more. Each
night leaves its results on GitHub as an artifact night-<update>-g<way of making parts>-<1, 2, 3>: those are counted.

    nights.py next                 the name of the next night, or a line why there is none (exit 3)
    nights.py waiting              the build that waits for the home server, if one does

By the environment, as in every workflow: GITHUB_REPOSITORY, GITHUB_RUN_ID, GH_TOKEN."""

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
NIGHTS = 3
LABEL = "fission180-build"  # of the home server's runner


def update():
    """0.1.0-beta.7.2 and its patch 0.1.0-beta.7.2.1 -> "7.2": a patch starts no new nights."""
    version = (HERE.parents[2] / "src/Mod/Fission180/VERSION").read_text(encoding="utf-8").strip()
    found = re.match(r"[\d.]+-beta\.(\d+(?:\.\d+)?)", version) or re.match(r"(\d+\.\d+)", version)
    return found.group(1)


def name(number):
    kind = re.search(r"^KIND = (\d+)", (HERE / "make.py").read_text(encoding="utf-8"), re.M).group(1)
    return "night-%s-g%s-%d" % (update(), kind, number)


def ask(path):
    request = urllib.request.Request("https://api.github.com/repos/%s/actions/%s" % (os.environ["GITHUB_REPOSITORY"], path))
    request.add_header("Accept", "application/vnd.github+json")
    if os.environ.get("GH_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GH_TOKEN"])
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.load(answer)


def following():
    """The name of the next night, or None: there were enough."""
    for number in range(1, NIGHTS + 1):
        if not ask("artifacts?per_page=1&name=" + name(number))["total_count"]:
            return name(number)
    return None


def waiting():
    """The build that waits for the home server, or "". What GitHub does not answer is asked again the next time."""
    try:
        for status in ("queued", "in_progress"):
            for run in ask("runs?per_page=50&status=" + status)["workflow_runs"]:
                if str(run["id"]) == os.environ.get("GITHUB_RUN_ID"):
                    continue
                for job in ask("runs/%s/jobs?per_page=100" % run["id"])["jobs"]:
                    if job["status"] == "queued" and LABEL in job["labels"]:
                        return "%s, %s" % (run["name"], job["name"])
    except (OSError, ValueError, KeyError) as why:
        print("[Fission 180] night: GitHub did not say whether a build waits: %r" % why, file=sys.stderr, flush=True)
    return ""


def main():
    if sys.argv[1:] == ["next"]:
        found = following()
        if found is None:
            print("%d nights were run for %s already: the next ones come with the next big update, or when the parts are "
                  "made up another way (KIND in make.py)." % (NIGHTS, name(1)[:-2]))
            sys.exit(3)
        print(found)
    elif sys.argv[1:] == ["waiting"]:
        print(waiting())
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
