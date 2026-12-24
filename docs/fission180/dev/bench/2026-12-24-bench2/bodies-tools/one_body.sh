#!/bin/bash
# TREE=<checkout> FC=<squashfs-root> WORK=<folder> one_body.sh BODY : one body as a person gets it; a line in WORK/ends.txt when it ends,
# when a step passes 6 GB (over 9 GB it is ended), and when it plans a mesh of over 200000 nodes (then it is ended)
S="${WORK:?a folder for the list of results}"; n=$1; cd "${TREE:?a checkout with scratch/bodies}" || exit 1; export OMP_NUM_THREADS=2 AT=1; b=$(date +%s); top=0; o=$S/ends.txt
bash scratch/bodies/run.sh "${FC:?squashfs-root of FreeCAD}" $n >/dev/null 2>&1 & r=$!
while kill -0 $r 2>/dev/null; do
  for p in $(pgrep -f "usr/bin/+(freecadcmd|ccx|gmsh)"); do
    m=$(awk '/VmRSS/{print int($2/1000)}' /proc/$p/status 2>/dev/null); [ "${m:-0}" -gt 6000 ] && [ $m -gt $((top+300)) ] || continue
    q=$p; while [ "${q:-1}" -gt 1 ] && [ $q != $r ]; do q=$(awk '/PPid/{print $2}' /proc/$q/status 2>/dev/null); done; [ "$q" = $r ] || continue
    top=$m; echo "$n OVER 6 GB: $(cat /proc/$p/comm) $m MB at $(( $(date +%s)-b )) s, after: $(grep -a '^@@ .* mesh' scratch/bodies/$n.txt | tail -1 | cut -c1-60)" >> $o
    [ $m -gt 9000 ] && { echo "$n ENDED over 9 GB: $(cat /proc/$p/comm) $m MB" >> $o; kill $p; }
  done
  w=$(grep -ao 'a finer mesh of about [0-9]* nodes' scratch/bodies/$n.txt 2>/dev/null | awk '{print $6}' | sort -n | tail -1)
  if [ "${w:-0}" -gt 200000 ]; then
    echo "$n ENDED at $(( $(date +%s)-b )) s: it planned a mesh of $w nodes (over 200000)" >> $o
    for p in $(pgrep -f "usr/bin/+freecadcmd"); do tr '\0' '\n' < /proc/$p/environ 2>/dev/null | grep -qx "BODIES=$n" && { c=$(pgrep -P $p); kill $p $c; }; done; sleep 3; break
  fi
  sleep 1
done
echo "$n ended after $(( $(date +%s)-b )) s, $(grep -ac '^@@ .* mesh [0-9]*:' scratch/bodies/$n.txt) meshes: $(grep -a VERDICT scratch/bodies/$n.txt | tr '\n' ' ' || true)" >> $o
