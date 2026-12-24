#!/usr/bin/env bash
# bash scratch/proof/run.sh <squashfs-root of the FreeCAD test copy>: the check's number for round notches with splinters and uneven facets, and for
# facets round a rod, each on three meshes, beside the round truth. Small meshes (under 1.5 GB each), three at a time (AT=)
export AT_="$(cd "$(dirname "$0")" && pwd)"; export REPO="$(cd "$AT_/../.." && pwd)" FC="$1"
one() {
  home="$(mktemp -d)"; mkdir -p "$home/Mod"; ln -s "$REPO/src/Mod/Fission180" "$home/Mod/Fission180"; name="${1%%=*}"; what="${1#*=}"; name="$name-$(echo "$what" | cut -c1-6 | tr ':,.' '___')"
  env "${1%%=*}=$what" QT_QPA_PLATFORM=offscreen FREECAD_USER_HOME="$home" FREECAD_USER_DATA="$home" FREECAD_USER_TEMP="$home" XDG_CONFIG_HOME="$home" XDG_DATA_HOME="$home" \
    stdbuf -oL "$FC/AppRun" freecadcmd -c "exec(open('$AT_/proof.py').read())" 2>&1 < /dev/null | grep --line-buffered -a "^@@\|Error\|line " > "$AT_/$name.txt"
}
export -f one
printf '%s\n' NOTCH=25:5:t:0:.02:.05:.1:.3 NOTCH=u0:5:0,u.05:5:0,u.1:5:0 NOTCH=40:5:0:.02:.05:.1:.3 NOTCH=60:3:t:0:.02:.05:.1:.3 ROD=4:4:1:t,4:4:2,4:4:3 ROD=2.5:5:1:t,5:2.5:1:t | xargs -P "${AT:-3}" -I{} bash -c 'one {}'
cat "$AT_"/*.txt
