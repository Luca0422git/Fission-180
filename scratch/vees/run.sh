#!/usr/bin/env bash
# bash scratch/vees/run.sh <squashfs-root of the FreeCAD test copy>: four at a time, 60 cases, about half an hour; prints the table at the end
here="$(cd "$(dirname "$0")" && pwd)"; repo="$(cd "$here/../.." && pwd)"; fc="$1"; n=0
export CREASE_OUT="$here"
while read -r cases; do
  n=$((n + 1)); home="$(mktemp -d)"; mkdir -p "$home/Mod"; ln -s "$repo/src/Mod/Fission180" "$home/Mod/Fission180"
  SET_="$cases" FREECAD_USER_HOME="$home" FREECAD_USER_DATA="$home" FREECAD_USER_TEMP="$home" XDG_CONFIG_HOME="$home" XDG_DATA_HOME="$home" \
    stdbuf -oL "$fc/AppRun" freecadcmd -c "exec(open('$here/crease.py').read())" > "$here/log_$n.txt" 2>&1 < /dev/null &
done < "$here/cases.txt"
wait
grep -h "FAILED\|Error" "$here"/log_*.txt | sort | uniq -c
"$fc/usr/bin/python" "$here/vees.py"
