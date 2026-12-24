# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest (W4b, app shell): the CA certificates the APK ships (Python's ssl finds
# none on the Quest: docs/fission180/quest-native/app-shell.md section 5.4). Sourced after
# deps/common.sh by build_apk.sh and linux_smoke.sh.
#
# certifi 2025.11.12 = the certifi in pixi.lock (conda-forge certifi-2025.11.12-pyhd8ed1ab_0, what
# Fission's desktop builds use); its wheel from PyPI, sha256 as PyPI's JSON API lists it
# (https://pypi.org/pypi/certifi/2025.11.12/json) and as measured. The wheel is a zip: only
# certifi/cacert.pem is read out of it (no code from it runs).
CERTIFI_VERSION="2025.11.12"
CERTIFI_WHEEL_URL="https://files.pythonhosted.org/packages/70/7d/9bc192684cea499815ff478dfcdc13835ddf401365057044fb721ec6bddb/certifi-2025.11.12-py3-none-any.whl"
CERTIFI_WHEEL_SHA="97de8790030bbd5c2d96b7ec782fc2f7820ef8dba6db909ccf95449f2d062d4b"

# f180_cacert DIR PYTHON: downloads the wheel once into DIR, writes DIR/cacert-<version>.pem, prints
# that path. Fails (non-zero) when the download or the checksum fails.
f180_cacert() {
    local dir="$1" py="$2" wheel pem
    wheel="${dir}/certifi-${CERTIFI_VERSION}-py3-none-any.whl"
    pem="${dir}/cacert-${CERTIFI_VERSION}.pem"
    f180_fetch "${CERTIFI_WHEEL_URL}" "${wheel}" "${CERTIFI_WHEEL_SHA}" >&2 || return 1
    if [ ! -f "${pem}" ]; then
        "${py}" -I -c 'import sys, zipfile; open(sys.argv[2] + ".part", "wb").write(zipfile.ZipFile(sys.argv[1]).read("certifi/cacert.pem"))' \
            "${wheel}" "${pem}" && mv "${pem}.part" "${pem}" || return 1
    fi
    echo "${pem}"
}
