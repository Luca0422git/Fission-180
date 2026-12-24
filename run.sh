#!/bin/bash
# run.sh <checkout> <out folder> [-j 3] [names]: judge.py with FreeCAD's own python. FREECAD=<folder of AppRun> (tools/fission180/get_freecad.sh); SCRIPT=forms.py or bytes.py: those instead
tree=$1; out=$2; shift 2
FREECAD=${FREECAD:-$tree/.fission180-cache/freecad/squashfs-root}
export PYTHONPATH=$FREECAD/usr/lib QT_QPA_PLATFORM=offscreen OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
exec "$FREECAD/AppRun" python "$(dirname "$(readlink -f "$0")")/${SCRIPT:-judge.py}" --tree "$tree" --out "$out" "$@"
