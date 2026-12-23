#!/usr/bin/env bash
# Runs a heavy command (KiCad over real boards, FreeCAD, a long check) when one of three places on this machine is free,
# at low priority, so that helpers who work side by side do not choke it. Used inside itself it just runs the command.
#
#   tools/fission180/ecad/slot.sh python3 tools/fission180/ecad/compare_drc.py ...
# "--window" first: for tests in FreeCAD's window, which have two places of their own (long KiCad rounds do not hold them up).
set -euo pipefail
places="1 2 3"
[ "${1:-}" = "--window" ] && { places="w1 w2"; shift; }
[ -n "${FISSION180_SLOT:-}" ] && exec "$@"
export FISSION180_SLOT=1
base="$(git -C "$(dirname "$0")" rev-parse --path-format=absolute --git-common-dir)/ecad-slot"
while :; do
    for n in $places; do
        exec 8>"$base.$n"
        flock -n 8 && exec nice -n $([ "$places" = "1 2 3" ] && echo 12 || echo 3) "$@"
    done
    sleep 1
done
