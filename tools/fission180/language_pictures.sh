#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# A picture of every main screen in every language, and tables of the texts that are cut off, the characters no font
# has and the words nobody translated (docs/fission180/dev/languages-pictures.md).
#
#   tools/fission180/language_pictures.sh [CODES] [--screens WORDS] [--jobs N] [--out DIR] [--freecad DIR]
#                                         [--look dark|light|neon] [--window 1600x1000] [--fonts all|bare]
#
#   language_pictures.sh de,fr --jobs 2                 two languages side by side
#   language_pictures.sh xx --screens dialog-solid      only the screens whose names have that word
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck source=gui_env.sh
export FISSION180_GUI_ENV_DIR="${FISSION180_GUI_ENV_DIR:-${REPO}/.fission180-cache/language-env}"
source "${REPO}/tools/fission180/gui_env.sh"
exec python3 "${REPO}/tools/fission180/language_pictures.py" "$@"
