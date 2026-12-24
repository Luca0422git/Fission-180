#!/usr/bin/env bash
# Runs a heavy command (KiCad over real boards, FreeCAD, a long check) when one of three places on this machine is free,
# at low priority, so that helpers who work side by side do not choke it. Used inside itself it just runs the command.
#
#   tools/fission180/ecad/slot.sh python3 tools/fission180/ecad/compare_drc.py ...
# "--short" first: for what is done within 90 seconds (longer is stopped); two places of their own, so that it need not wait
# for the long rounds. Long rounds go in pieces of a few minutes, so that others get their turn.
# "--window" first: for tests in FreeCAD's window, which have two places of their own (long KiCad rounds do not hold them up).
set -euo pipefail
places="1 2 3"
[ "${1:-}" = "--window" ] && { places="w1 w2"; shift; }
[ "${1:-}" = "--short" ] && { places="s1 s2"; shift; set -- timeout -k 5 90 "$@"; }
[ -n "${FISSION180_SLOT:-}" ] && exec "$@"
export FISSION180_SLOT=1
base="$(git -C "$(dirname "$0")" rev-parse --path-format=absolute --git-common-dir)/ecad-slot"
exec 9>"$base.queue-${places// /}"  # first come, first served: only the first in the line looks for a free place
flock 9
while :; do
    for n in $places; do
        exec 8>"$base.$n"
        flock -n 8 || continue
        exec 9>&-
        # (the place is held by this script, not by what it starts: a leftover, an Xvfb say, once held a place for hours)
        nice -n $([ "$places" = "1 2 3" ] && echo 12 || { [ "$places" = "s1 s2" ] && echo 8 || echo 3; }) "$@" 8>&- && exit 0 || exit $?
    done
    sleep 1
done
