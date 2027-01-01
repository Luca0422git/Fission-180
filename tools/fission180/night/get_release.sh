#!/usr/bin/env bash
# Fetches the newest published Fission 180 for Linux and unpacks it into DIR/squashfs-root, for the night runs: they try
# what people have (our repairs to FreeCAD's core are in it, get_freecad.sh's FreeCAD has none of them), with the
# Fission 180 files of this checkout.
#     get_release.sh DIR [TAG]        nothing is fetched when DIR holds that release already
set -euo pipefail
DIR="${1:?usage: get_release.sh DIR [TAG]}"
TAG="${2:-}"
API="https://api.github.com/repos/Luca0422git/Fission-180/releases"
mkdir -p "${DIR}"
cd "${DIR}"
fetch() {  # fetch URL FILE [header]
    if command -v curl > /dev/null; then
        curl -fsSL --retry 5 --retry-all-errors ${3:+-H "$3"} "$1" -o "$2"
    else
        python3 -I -c 'import shutil, sys, urllib.request as u
ask = u.Request(sys.argv[1], headers=dict([sys.argv[3].split(": ")] if sys.argv[3:] else []))
shutil.copyfileobj(u.urlopen(ask, timeout=60), open(sys.argv[2], "wb"))' "$@"
    fi
}
# (a beta is a "prerelease": the newest is the first of the list, not "latest")
fetch "${API}?per_page=20" releases.json ${GH_TOKEN:+"Authorization: Bearer ${GH_TOKEN}"}
read -r TAG URL SUMS < <(python3 -I - "${TAG}" <<'PY'
import json, sys
wanted = sys.argv[1]
for row in json.load(open("releases.json")):
    names = {a["name"]: a["browser_download_url"] for a in row["assets"]}
    image = [url for name, url in names.items() if name.endswith(".AppImage") and "Linux-x86_64" in name]
    if row["draft"] or not image or (wanted and row["tag_name"] != wanted):
        continue
    print(row["tag_name"], image[0], names.get("SHA256SUMS.txt", "-"))
    break
PY
)
[ -n "${URL:-}" ] || { echo "no published Fission 180 for Linux found" >&2; exit 1; }
if [ "$(cat unpacked 2>/dev/null)" = "${TAG}" ] && [ -x squashfs-root/AppRun ]; then
    echo "${TAG} is here already"
    exit 0
fi
rm -rf squashfs-root unpacked
fetch "${URL}" program.AppImage
if [ "${SUMS}" != "-" ]; then
    fetch "${SUMS}" SHA256SUMS.txt
    WANT="$(grep -F "$(basename "${URL}")" SHA256SUMS.txt | cut -d' ' -f1)"
    [ "${WANT}" = "$(sha256sum program.AppImage | cut -d' ' -f1)" ] || { echo "${URL}: not the file that was published" >&2; exit 1; }
fi
chmod +x program.AppImage
./program.AppImage --appimage-extract > /dev/null
rm -f program.AppImage
echo "${TAG}" > unpacked
echo "${TAG} unpacked"
