#!/usr/bin/env bash
# Fission 180: the "core id" of a commit: the short hash of the last commit that changed anything
# that ends up in the compiled part of the build (FreeCAD's C++ and its packaging) rather
# than Fission 180's own Python module and the docs. Two builds with the same core id have
# the same compiled program, so a release can be installed by replacing only Mod/Fission180
# (the "module update"; update_core.plan decides, brief beta-release.md R3).
#
#   tools/fission180/core_id.sh [COMMIT]      prints the id (default: HEAD)
#
# Needs the full git history of the paths (not a shallow clone): in a shallow clone the id
# would be the oldest commit, which is wrong, so that case fails loudly.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
commit="${1:-HEAD}"
if [ "$(git rev-parse --is-shallow-repository)" = "true" ]; then
    echo "core_id.sh: this is a shallow clone; use fetch-depth: 0 (the history decides the id)" >&2
    exit 2
fi
# VERSION is left out on purpose: a new version number alone must not force the full installer.
# So are the Windows installer's scripts (package/WindowsInstaller): they change how the program
# is put on a computer, not the program, and a patch release makes its installer from the scripts
# of its own commit (fission180-patch-release.yml); counting them would refuse every patch release
# until the next full build (2026-10-28, core-patches.md #19).
# The AppImage's start script (package/rattler-build/linux/AppDir/AppRun) likewise: a shell
# script, not compiled; a patch release puts the one of its own commit into the AppImage
# (repack_module.sh). (2026-11-06: the system's libdrm first, for Luca's CachyOS.)
# tools/fission180/pivy counts: the full build compiles pivy from it (pivy's _coin module with
# Fission 180's two fixes, build_pc_pivy.sh), which only a full build can bring. (2026-12-14)
# tools/fission180/render likewise: the renderer is compiled from it, and a patch release takes the
# renderer of the last full build: a new one would have been left out without a word. Its own test
# scene (test_scene.py) is in it too: a change there asks for a full build it does not need, which
# is the safe side. (2026-12-23)
id="$(git log -1 --format=%h "${commit}" -- src ':!src/Mod/Fission180' \
    cMake CMakeLists.txt CMakePresets.json package ':!package/WindowsInstaller' \
    ':!package/rattler-build/linux/AppDir/AppRun' pixi.toml pixi.lock tools/fission180/pivy tools/fission180/render)"
if [ -z "${id}" ]; then
    echo "core_id.sh: no commit found for the compiled part" >&2
    exit 1
fi
echo "${id}"
