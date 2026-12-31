# SPDX-License-Identifier: LGPL-2.1-or-later
# Fission 180 on the Quest: PyYAML, which FreeCAD's CAM reads its cutting tools with. Sourced after deps/common.sh by
# build_apk.sh.
#
# PyYAML 6.0.3 = the pyyaml in pixi.lock (what Fission's desktop builds use): its source from PyPI, sha256 as PyPI's
# JSON API lists it (https://pypi.org/pypi/pyyaml/6.0.3/json). Only its Python files (lib/yaml) go into the APK, not the
# C reader (_yaml), which it does without: the files are small.
PYYAML_VERSION="6.0.3"
PYYAML_URL="https://files.pythonhosted.org/packages/05/8e/961c0007c59b8dd7729d542c61a4d537767a59645b82a0b521206e1e25c2/pyyaml-6.0.3.tar.gz"
PYYAML_SHA="d76623373421df22fb4cf8817020cbb7ef15c725b9d5e45f17e189bfc384190f"

# f180_pyyaml DIR PYTHON: downloads it once into DIR, prints the folder with yaml/, its METADATA and LICENSE.
f180_pyyaml() {
    local dir="$1" py="$2" tar out
    tar="${dir}/pyyaml-${PYYAML_VERSION}.tar.gz"
    out="${dir}/site-${PYYAML_VERSION}"
    f180_fetch "${PYYAML_URL}" "${tar}" "${PYYAML_SHA}" >&2 || return 1
    if [ ! -f "${out}/LICENSE" ]; then
        "${py}" -I - "${tar}" "${out}" "${PYYAML_VERSION}" <<'PYEOF' >&2 || return 1
import os, sys, tarfile
source, out, version = sys.argv[1:]
root = "pyyaml-%s/" % version
info = "yaml-%s.dist-info" % version
with tarfile.open(source) as tar:
    files = {root + "PKG-INFO": info + "/METADATA", root + "LICENSE": "LICENSE"}
    for name in tar.getnames():
        if name.startswith(root + "lib/yaml/") and name.endswith(".py"):
            files[name] = "yaml/" + os.path.basename(name)
    for name, place in sorted(files.items(), key=lambda one: one[1] == "LICENSE"):  # (the licence last: then it is whole)
        path = os.path.join(out, place)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as file:
            file.write(tar.extractfile(name).read())
PYEOF
    fi
    echo "${out}"
}
