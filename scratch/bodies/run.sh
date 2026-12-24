#!/usr/bin/env bash
# bash scratch/bodies/run.sh <squashfs-root of the FreeCAD test copy> [bodies]: the check of Shape Optimization and Generative Design on finished
# bodies, four at a time (needs 4 x 4 GB; AT=2 for two); the answers are in scratch/bodies/<body>.txt and printed at the end
export JUDGE_AT="$(cd "$(dirname "$0")" && pwd)"; export REPO="$(cd "$JUDGE_AT/../.." && pwd)" FC="$1"; shift
one() {
  what=judge; [ "$1" = ring ] && what=ring
  home="$(mktemp -d)"; mkdir -p "$home/Mod"; ln -s "$REPO/src/Mod/Fission180" "$home/Mod/Fission180"
  BODIES="$1" FISSION180_GENERATIVE=1 QT_QPA_PLATFORM=offscreen FREECAD_USER_HOME="$home" FREECAD_USER_DATA="$home" FREECAD_USER_TEMP="$home" XDG_CONFIG_HOME="$home" XDG_DATA_HOME="$home" \
    stdbuf -oL "$FC/AppRun" freecadcmd -c "exec(open('$JUDGE_AT/$what.py').read())" 2>&1 < /dev/null | grep --line-buffered -a "^@@\|Error\|solver failed\|inside crease\|weakest\|a finer mesh" > "$JUDGE_AT/$1.txt"
}
export -f one
printf '%s\n' ${@:-free6 free5 bracket print pair form cut cut2 free6b ring mill2 free2 gravity free4 mill3} | xargs -P "${AT:-4}" -I{} bash -c 'one {}'
cat "$JUDGE_AT"/*.txt
