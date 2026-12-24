#!/usr/bin/env bash
# bash scratch/corners/run.sh <squashfs-root of the FreeCAD test copy> [body:variant ...]: each body made from its cubes the old way (old), with its
# inside corners filled (fill), and the same with a flatter run into kept bodies (flat); then its corners, its form, and the check (two meshes) with the
# study of the finished part. Four at a time (AT=2 for two; 4 GB each). Answers in scratch/corners/<body>-<variant>.txt, printed at the end
export CORNERS_AT="$(cd "$(dirname "$0")" && pwd)"; export REPO="$(cd "$CORNERS_AT/../.." && pwd)" FC="$1"; shift
one() {
  home="$(mktemp -d)"; mkdir -p "$home/Mod"; ln -s "$REPO/src/Mod/Fission180" "$home/Mod/Fission180"; out="$CORNERS_AT/${1/:/-}"
  export FISSION180_GENERATIVE=1 QT_QPA_PLATFORM=offscreen FREECAD_USER_HOME="$home" FREECAD_USER_DATA="$home" FREECAD_USER_TEMP="$home" XDG_CONFIG_HOME="$home" XDG_DATA_HOME="$home"
  TRIAL="$1" stdbuf -oL "$FC/AppRun" freecadcmd -c "exec(open('$CORNERS_AT/trial.py').read())" 2>&1 < /dev/null | grep --line-buffered -a "^@@\|Error" > "$out.txt"
  case "$1" in free*) study=free2;; *) study=print;; esac
  [ -f "$out.brep" ] && FORCE=2 JUDGE_AT="$REPO/scratch/bodies" BODIES=$study BODY="$out.brep" stdbuf -oL "$FC/AppRun" freecadcmd -c "exec(open('$CORNERS_AT/judge2.py').read())" 2>&1 < /dev/null | grep --line-buffered -a "^@@\|Error\|solver failed" >> "$out.txt"
  rm -rf "$home"
}
export -f one
[ $# -gt 0 ] || set -- free2:old r3_print_1:old r3_print_3:old r4_print_3:old free2:flat r3_print_1:flat r3_print_3:flat r4_print_3:flat free2:fill r3_print_1:fill r3_print_3:fill r4_print_3:fill
printf '%s\n' "$@" | xargs -P "${AT:-4}" -I{} bash -c 'one {}'
for f in "$CORNERS_AT"/*.txt; do echo "== $(basename "$f")"; cat "$f"; done
