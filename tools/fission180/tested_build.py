#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""A release from a tested full build (docs/fission180/patch-release.md, "A full release from a
tested build"): the files a finished "Fission 180 build" run made are published as they are,
instead of compiling the same commit again from its tag.

Used by .github/workflows/fission180-patch-release.yml (input `build`):

  tested_build.py check --run run.json --jobs jobs.json --artifacts artifacts.json
                        [--github-output FILE]
      run.json: `gh api repos/.../actions/runs/<id>`; jobs.json: `.../runs/<id>/jobs?per_page=100`;
      artifacts.json: `.../runs/<id>/artifacts?per_page=100`. Refuses (exit 1, a sentence saying
      why) unless the run is a finished, green run of fission180-build.yml that built both
      platforms and ran every GUI scenario part, each passed, and its files can still be
      downloaded. Writes run, sha, build_tag and release_files (the dry-run release files'
      artifact) to FILE.
  tested_build.py rename --dir DIR --build-tag TAG --version VERSION
      renames the built files below DIR to the names a tag build gives them
      (Fission180_20261216-02eebfcd-Linux-... -> Fission180_v0.1.0-beta.4.5.0-Linux-...): the
      next patch release finds its version in them (patch_release.renamed).
  tested_build.py same-core --manifest fission180-release.json --core ID
      refuses unless the build's own fission180-release.json has that core id.

Pure standard library and standalone (the workflow runs it from develop while the files come
from an older commit); nothing here talks to GitHub (the workflow's `gh` does).
"""

import argparse
import json
import os
import re
import sys

WORKFLOW = "fission180-build.yml"
# What a release needs of a build, by the names fission180-build.yml uploads them under:
# (what Luca reads, artifact name prefix)
FILES = (
    ("the Windows installer", "Fission180-Windows-installer-"),
    ("the Windows portable build", "Fission180-Windows-portable-"),
    ("the Linux AppImage", "Fission180-Linux-"),
)
RELEASE_FILES = "release-files-"
BUILDS = ("build (win-64", "build (linux-64")
SCENARIO = re.compile(r"^scenarios \((\d+)/(\d+)\)$")


class TestedBuildError(Exception):
    """A reason the build is not published, in a sentence for Luca."""


def _jobs(pages):
    jobs = []
    for page in pages or []:
        if isinstance(page, dict):
            jobs += [j for j in page.get("jobs") or [] if isinstance(j, dict)]
    return jobs


def _artifacts(pages):
    names = []
    for page in pages or []:
        if isinstance(page, dict):
            for entry in page.get("artifacts") or []:
                if isinstance(entry, dict) and entry.get("name") and not entry.get("expired"):
                    names.append(str(entry["name"]))
    return names


def check(run, job_pages, artifact_pages):
    """{run, sha, build_tag, release_files} of a build run that may be published, or
    TestedBuildError saying why it may not."""
    if not isinstance(run, dict) or not run.get("id"):
        raise TestedBuildError("that build run was not found")
    rid = run.get("id")
    path = str(run.get("path") or "").split("@", 1)[0]
    if not path.endswith("/" + WORKFLOW):
        raise TestedBuildError("run %s is not a Fission 180 build (it is %s)" % (rid, path or "unknown"))
    if run.get("status") != "completed":
        raise TestedBuildError("build run %s has not finished yet (%s)" % (rid, run.get("status")))
    if run.get("conclusion") != "success":
        raise TestedBuildError("build run %s did not pass (%s)" % (rid, run.get("conclusion")))
    sha = str(run.get("head_sha") or "")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise TestedBuildError("build run %s has no commit" % rid)

    jobs = _jobs(job_pages)
    for prefix in BUILDS:
        found = [j for j in jobs if str(j.get("name") or "").startswith(prefix)]
        if len(found) != 1 or found[0].get("conclusion") != "success":
            raise TestedBuildError(
                "build run %s did not build %s (a release needs a build of both platforms)"
                % (rid, "Windows" if "win" in prefix else "Linux")
            )
    parts, total = set(), None
    for job in jobs:
        match = SCENARIO.match(str(job.get("name") or ""))
        if not match:
            continue
        if job.get("conclusion") != "success":
            raise TestedBuildError(
                "build run %s: the GUI scenarios part %s/%s did not pass" % (rid, match.group(1), match.group(2))
            )
        parts.add(int(match.group(1)))
        if total not in (None, int(match.group(2))):
            raise TestedBuildError("build run %s has GUI scenario parts of two splits" % rid)
        total = int(match.group(2))
    if not total or parts != set(range(1, total + 1)):
        raise TestedBuildError(
            "build run %s did not run every GUI scenario part (a build started with skip_scenarios "
            "is a build-machine test, never a release)" % rid
        )
    failed = [j.get("name") for j in jobs if j.get("conclusion") not in ("success", "skipped")]
    if failed:
        raise TestedBuildError("build run %s: %s did not pass" % (rid, ", ".join(map(str, failed))))

    names = _artifacts(artifact_pages)
    tags = set()
    for what, prefix in FILES:
        mine = [n[len(prefix):] for n in names if n.startswith(prefix)]
        if len(mine) != 1:
            raise TestedBuildError(
                "build run %s has no %s to download any more (GitHub keeps a build's files for a "
                "limited time): start a new build" % (rid, what)
            )
        tags.add(mine[0])
    if len(tags) != 1:
        raise TestedBuildError("build run %s has files of two builds (%s)" % (rid, ", ".join(sorted(tags))))
    release = [n for n in names if n.startswith(RELEASE_FILES)]
    if len(release) != 1:
        raise TestedBuildError("build run %s has no release files (its last job, release, made none)" % rid)
    return {"run": str(rid), "sha": sha, "build_tag": tags.pop(), "release_files": release[0]}


def release_name(name, build_tag, version):
    """The name a tag build gives a built file: the build tag in it (the date and commit of a
    branch build) replaced by v<version>. Other names unchanged."""
    old = "Fission180_%s-" % build_tag
    if build_tag and name.startswith(old):
        return "Fission180_v%s-%s" % (version, name[len(old):])
    return name


def rename_all(folder, build_tag, version):
    """Renames the built files below ``folder`` (release_name); [(old path, new path)]."""
    done = []
    for root, _dirs, files in os.walk(folder):
        for name in sorted(files):
            new = release_name(name, build_tag, version)
            if new != name:
                os.rename(os.path.join(root, name), os.path.join(root, new))
                done.append((os.path.join(root, name), os.path.join(root, new)))
    return done


def same_core(manifest, core):
    """TestedBuildError unless the build's fission180-release.json has the core id ``core``."""
    built = str((manifest or {}).get("core") or "").strip().lower() if isinstance(manifest, dict) else ""
    core = str(core or "").strip().lower()
    if not built or not core or not (built.startswith(core) or core.startswith(built)):
        raise TestedBuildError(
            "the build's core id (%s) is not its commit's (%s): its files are not that commit's"
            % (built or "none", core or "none")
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
    look = sub.add_parser("check")
    look.add_argument("--run", required=True)
    look.add_argument("--jobs", required=True)
    look.add_argument("--artifacts", required=True)
    look.add_argument("--github-output", default="")
    ren = sub.add_parser("rename")
    ren.add_argument("--dir", required=True)
    ren.add_argument("--build-tag", required=True)
    ren.add_argument("--version", required=True)
    core = sub.add_parser("same-core")
    core.add_argument("--manifest", required=True)
    core.add_argument("--core", required=True)
    args = parser.parse_args(argv)
    try:
        if args.what == "check":
            runs = _load(args.run)
            found = check(runs[0] if runs else None, _load(args.jobs), _load(args.artifacts))
            print("[Fission 180] tested build: run %s, commit %s, files %s"
                  % (found["run"], found["sha"][:10], found["build_tag"]))
            if args.github_output:
                with open(args.github_output, "a", encoding="utf-8") as handle:
                    for key in ("run", "sha", "build_tag", "release_files"):
                        handle.write("%s=%s\n" % (key, found[key]))
        elif args.what == "rename":
            for old, new in rename_all(args.dir, args.build_tag, args.version):
                print("[Fission 180] tested build: %s -> %s" % (os.path.basename(old), os.path.basename(new)))
        else:
            manifests = _load(args.manifest)
            same_core(manifests[0] if manifests else None, args.core)
            print("[Fission 180] tested build: core id %s" % args.core)
    except (TestedBuildError, OSError, ValueError) as exc:
        print("::error::%s" % exc)
        print("[Fission 180] tested build: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
