#!/usr/bin/env bash
# pytest for the machine's own python3, where nothing can be installed (Luca's home server: no sudo, and pytest is not
# in its image; the Electronics workspace's unit tests need it: a full build stopped there, 2026-12-29).
#
#   source tools/fission180/get_pytest.sh [target_dir]      (default: .fission180-cache/pytest)
#
# Does nothing when pytest is there. Else it unpacks it below target_dir and sets PYTHONUSERBASE, which only this
# version of Python looks at: FreeCAD's own Python sees nothing of it, and the machine stays as it was.

_fission180_get_pytest() {
    local target name sum url wheel
    python3 -c "import pytest" 2>/dev/null && return 0
    target="$(mkdir -p "${1:-.fission180-cache/pytest}" && cd "${1:-.fission180-cache/pytest}" && pwd)" || return 1
    export PYTHONUSERBASE="${target}"
    name="$(python3 -c "import site; print(site.getusersitepackages())")" || return 1
    mkdir -p "${name}" || return 1
    while read -r sum url; do
        wheel="${target}/${url##*/}"
        curl -fsSL --retry 4 -o "${wheel}" "https://files.pythonhosted.org/packages/${url}" || return 1
        echo "${sum}  ${wheel}" | sha256sum --check --quiet || return 1
        python3 -I -m zipfile -e "${wheel}" "${name}" || return 1
        rm "${wheel}"
    done <<'WHEELS'
50e16d954148559c9a74109af1eaf0c945ba2d8f30f0a3d3335edde19788b6f6 11/92/76a1c94d3afee238333bc0a42b82935dd8f9cf8ce9e336ff87ee14d9e1cf/pytest-8.3.4-py3-none-any.whl
b6a85871a79d2e3b22d2d1b94ac2824226a63c6b741c88f7ae975f18b6778374 ef/a6/62565a6e1cf69e10f5727360368e451d4b7f58beeac6173dc9db836a5b46/iniconfig-2.0.0-py3-none-any.whl
09abb1bccd265c01f4a3aa3f7a7db064b36514d2cba19a2f694fe6150451a759 88/ef/eb23f262cca3c0c4eb7ab1933c3b1f03d021f2c48f54763065b6f0e321be/packaging-24.2-py3-none-any.whl
44e1ad92c8ca002de6377e165f3e0f1be63266ab4d554740532335b9d75ea669 88/5f/e351af9a41f866ac3f1fac4ca0613908d9a41741cfcf2228f4ad853b697d/pluggy-1.5.0-py3-none-any.whl
3111b9d131c238bec2f8f516e123e14ba243563fb135d3fe885990585aa7795b 02/cc/b7e31358aac6ed1ef2bb790a9746ac2c69bcb3c8588b41616914eb106eaf/exceptiongroup-1.2.2-py3-none-any.whl
cb55c73c5f4408779d0cf3eef9f762b9c9f147a77de7b258bef0a5628adc85cc 6e/c2/61d3e0f47e2b74ef40a68b9e6ad5984f6241a942f7cd3bbfbdbd03861ea9/tomli-2.2.1-py3-none-any.whl
WHEELS
    python3 -c "import pytest; print('[Fission 180] pytest %s for these tests' % pytest.__version__)"
}

_fission180_get_pytest "$@" || {
    echo "[Fission 180] get_pytest: could not get pytest"
    return 1 2>/dev/null || exit 1
}
