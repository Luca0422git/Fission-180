#!/usr/bin/env bash
# Runs a heavy command (KiCad over real boards, FreeCAD, a long check) when one of three places on this machine is free,
# at low priority, so that helpers who work side by side do not choke it. Used inside itself it just runs the command.
#
#   tools/fission180/ecad/slot.sh python3 tools/fission180/ecad/compare_drc.py ...
set -euo pipefail
[ -n "${FISSION180_SLOT:-}" ] && exec "$@"
export FISSION180_SLOT=1
base="$(git -C "$(dirname "$0")" rev-parse --path-format=absolute --git-common-dir)/ecad-slot"
while :; do
    for n in 1 2 3; do
        exec 8>"$base.$n"
        flock -n 8 && exec nice -n 12 "$@"
    done
    sleep 1
done
