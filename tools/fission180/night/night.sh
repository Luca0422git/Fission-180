#!/usr/bin/env bash
# One night of random parts on the home server (README.md), as .github/workflows/fission180-night.yml starts it:
#     night.sh OUT      by the environment: HOURS, SEED, WORKERS, HANDS, KEEP (where the program stays unpacked)
# Bugs it finds are what it is for: it only fails when the night itself could not be run.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT="${1:?usage: night.sh OUT}"
KEEP="${KEEP:-${HOME}/.cache/fission180-night}"
HOURS="${HOURS:-8}"
mkdir -p "${OUT}"
if NAME="$(python3 "${HERE}/nights.py" next)"; then
    :
elif [ $? -eq 3 ]; then
    echo "${NAME}" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
    exit 0
else
    exit 1
fi
"${HERE}/get_release.sh" "${KEEP}"
export FISSION180_FC_DIR="${KEEP}"
BEGAN=$(date +%s)
echo "[Fission 180] ${NAME}: ${HOURS} hours, seed ${SEED:-1}, with $(cat "${KEEP}/unpacked")"
python3 "${HERE}/night.py" --out "${OUT}" --seed "${SEED:-1}" --minutes "$(python3 -c "print(60 * float('${HOURS}'))")" \
    --workers "${WORKERS:-5}" --hands "${HANDS:-2}" --shrink 2 --aside
# A try of a few minutes, or a night that a build cut short, does not count as one of the three.
RAN=$(( $(date +%s) - BEGAN ))
[ "${RAN}" -ge 14400 ] || NAME="try-${NAME}-${GITHUB_RUN_ID:-0}"
echo "name=${NAME}" >> "${GITHUB_OUTPUT:-/dev/null}"
{
    echo "### Random parts: ${NAME}"
    echo '```'
    head -c 60000 "${OUT}/report.txt"
    echo '```'
} >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
