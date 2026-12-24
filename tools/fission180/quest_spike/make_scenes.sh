#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 Quest spike (W1): the test designs as plain-Coin scenes, from real FreeCAD.
#   tools/fission180/quest_spike/make_scenes.sh   -> .fission180-cache/quest-spike/scenes/*.iv + scenes.json
# Designs: Fission's own Pi 5 case (examples/pi5-case), FreeCAD's EngineBlock, AssemblyExample and
# PartDesignExample (data/examples). Needs FreeCAD 1.1.4 (tools/fission180/get_freecad.sh) and xvfb.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "${HERE}/../../.." && pwd)"
CACHE="${REPO}/.fission180-cache/quest-spike"
SQ="${REPO}/.fission180-cache/freecad/squashfs-root"
[ -x "${SQ}/AppRun" ] || "${REPO}/tools/fission180/get_freecad.sh" "${REPO}/.fission180-cache/freecad"
mkdir -p "${CACHE}/scenes" "${CACHE}/fc-home"
# The node types a Coin without FreeCAD knows (FreeCAD's own types get swapped for these).
LD_LIBRARY_PATH="${SQ}/usr/lib" PYTHONHOME="${SQ}/usr" "${SQ}/usr/bin/python" -I -c "
from pivy import coin
coin.SoDB.init(); coin.SoNodeKit.init(); coin.SoInteraction.init()
tl = coin.SoTypeList(); coin.SoType.getAllDerivedFrom(coin.SoNode.getClassTypeId(), tl)
open('${CACHE}/coin_node_types.txt', 'w').write('\n'.join(sorted(tl[i].getName().getString() for i in range(tl.getLength()))) + '\n')
"
F180_REPO="${REPO}" F180_SCENES_OUT="${CACHE}/scenes" F180_COIN_TYPES="${CACHE}/coin_node_types.txt" \
F180_SCENES_IN="${REPO}/src/Mod/Fission180/examples/pi5-case/pi5_case.FCStd ${REPO}/data/examples/EngineBlock.FCStd ${REPO}/data/examples/AssemblyExample.FCStd ${REPO}/data/examples/PartDesignExample.FCStd" \
FREECAD_USER_HOME="${CACHE}/fc-home" timeout 900 xvfb-run -a -s "-screen 0 1920x1200x24" \
    "${SQ}/AppRun" freecad "${HERE}/export_scenes.py" > "${CACHE}/scenes/export.log" 2>&1
grep -a "\[Fission 180\] scene" "${CACHE}/scenes/export.log"
python3 -c "import json,sys; d=json.load(open('${CACHE}/scenes/scenes.json')); sys.exit(1 if d['errors'] or len(d['scenes'])<4 else 0)"
