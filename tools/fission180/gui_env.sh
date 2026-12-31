#!/usr/bin/env bash
# SPDX-License-Identifier: LGPL-2.1-or-later
# The one environment the GUI tests run in: the same virtual screen, fonts and Qt settings on
# GitHub's runners (the tests workflow and the build's scenario parts) and in a local or
# Claude sandbox run, so a scenario sees the same window, dialog sizes and pixels everywhere.
#
#   tools/fission180/gui_env.sh --install   install what it needs (CI; apt-get with sudo)
#   source tools/fission180/gui_env.sh      set the variables (run_tests.sh does this itself)
#   tools/fission180/gui_env.sh --print     show them
#
# What it fixes: an Xvfb screen of 1920 x 1200 at 96 DPI, no window manager (none on CI
# either), Qt at scale 1 with 96 DPI fonts, Mesa's software OpenGL, and only the DejaVu fonts
# (fontconfig sees nothing else, so a sandbox with 100 fonts and a runner with others draw
# the same text). Differences from Luca's Windows PC that no setting removes: Windows draws
# with Segoe UI at its own scale, a GPU renders the 3D view and a window manager places
# dialogs. A scenario whose clicks depend on a dialog's size says so in a comment.
# (FreeCAD's AppRun sets FONTCONFIG_FILE itself: run_tests.sh starts FreeCAD through a copy
# that keeps this one. Before 2026-11-21 it did not, and every machine used its own fonts.)

_fission180_gui_env_repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
_fission180_gui_env_fonts=/usr/share/fonts/truetype/dejavu

if [ "${1:-}" = "--install" ]; then
    set -e
    # xvfb + xauth: the virtual screen; libgl1-mesa-dri: software OpenGL; fonts-dejavu-core:
    # the one font family; python3-numpy: the simulation results' unit tests; python3-pytest: the
    # unit tests of the Electronics workspace
    # (three tries, a minute apart: runs #72-#74 of the tests lost every Linux job to one
    # passing "Temporary failure resolving azure.archive.ubuntu.com" on GitHub's runners)
    # (each with a time limit: on 2026-12-30 one of a build's 11 runners stood still in here for 89 minutes,
    # without a word, until the job's own limit ended it. They take under half a minute)
    set +e
    for _try in 1 2 3; do
        sudo timeout -k 10 180 apt-get -o Acquire::Retries=3 update -qq
        [ "${_try}" -gt 1 ] && sudo timeout -k 10 120 dpkg --configure -a  # (one that was cut off)
        if sudo timeout -k 10 420 apt-get -o Acquire::Retries=3 -o DPkg::Lock::Timeout=60 install -y -qq \
            xvfb xauth libgl1-mesa-dri fonts-dejavu-core python3-numpy python3-pytest; then
            exit 0
        fi
        echo "[Fission 180] gui_env: installing the test packages failed (try ${_try} of 3)"
        [ "${_try}" -lt 3 ] && sleep 60
    done
    exit 1
fi

# FISSION180_GUI_SCALE=1.5 (or 1.25): as on a Windows laptop scaled to 150 %, on a screen that
# many times larger, so the window has the same size in Qt's own pixels. Not used on CI.
_fission180_gui_env_scale="${FISSION180_GUI_SCALE:-1}"
_fission180_gui_env_screen="$(awk -v s="${_fission180_gui_env_scale}" 'BEGIN { printf "%dx%d", 1920 * s, 1200 * s }')"
export FISSION180_XVFB_ARGS="-screen 0 ${_fission180_gui_env_screen}x24 -dpi 96 -nolisten tcp"
export QT_QPA_PLATFORM=xcb
export QT_SCALE_FACTOR="${_fission180_gui_env_scale}"
export QT_ENABLE_HIGHDPI_SCALING=0
export QT_FONT_DPI=96
export LIBGL_ALWAYS_SOFTWARE=1
export LANG=C.UTF-8
export TZ=UTC

# FISSION180_SYSTEM_FONTS=1: the fonts of this machine, as a person sees the program (the pictures of the
# GitHub page: screenshots.sh). Not for tests.
if [ "${FISSION180_SYSTEM_FONTS:-}" = 1 ]; then
    unset FONTCONFIG_FILE
elif [ -d "${_fission180_gui_env_fonts}" ]; then
    _fission180_gui_env_dir="${FISSION180_GUI_ENV_DIR:-${_fission180_gui_env_repo}/.fission180-cache/gui-env}"
    mkdir -p "${_fission180_gui_env_dir}/fontcache" "${_fission180_gui_env_dir}/fonts"
    # Exactly the files of fonts-dejavu-core: GitHub's runners also have fonts-dejavu-extra in
    # the same folder (Condensed, ExtraLight, Oblique, ...), the sandbox does not
    rm -f "${_fission180_gui_env_dir}/fonts/"*.ttf
    for _fission180_gui_env_font in DejaVuSans.ttf DejaVuSans-Bold.ttf DejaVuSansMono.ttf \
        DejaVuSansMono-Bold.ttf DejaVuSansMono-Oblique.ttf DejaVuSansMono-BoldOblique.ttf \
        DejaVuSerif.ttf DejaVuSerif-Bold.ttf; do
        if [ -f "${_fission180_gui_env_fonts}/${_fission180_gui_env_font}" ]; then
            ln -sf "${_fission180_gui_env_fonts}/${_fission180_gui_env_font}" \
                "${_fission180_gui_env_dir}/fonts/${_fission180_gui_env_font}"
        fi
    done
    cat > "${_fission180_gui_env_dir}/fonts.conf" <<EOF
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig>
  <dir>${_fission180_gui_env_dir}/fonts</dir>
  <cachedir>${_fission180_gui_env_dir}/fontcache</cachedir>
  <alias><family>sans-serif</family><prefer><family>DejaVu Sans</family></prefer></alias>
  <alias><family>serif</family><prefer><family>DejaVu Serif</family></prefer></alias>
  <alias><family>monospace</family><prefer><family>DejaVu Sans Mono</family></prefer></alias>
  <!-- Ubuntu's own rendering (fontconfig-config): slight hinting, grey antialiasing; text is as
       wide as with the runners' system fonts before 2026-11-21, so clicks land where they did -->
  <match target="pattern">
    <edit name="antialias" mode="append"><bool>true</bool></edit>
    <edit name="hintstyle" mode="append"><const>hintslight</const></edit>
    <edit name="rgba" mode="append"><const>none</const></edit>
    <edit name="lcdfilter" mode="append"><const>lcddefault</const></edit>
  </match>
  <!-- (fonts-dejavu-core: no hinting below 8 pixels) -->
  <match target="font">
    <test name="family"><string>DejaVu Sans</string></test>
    <test compare="less" name="pixelsize"><double>7.5</double></test>
    <edit name="hinting"><bool>false</bool></edit>
  </match>
  <match target="font">
    <test name="family"><string>DejaVu Serif</string></test>
    <test compare="less" name="pixelsize"><double>7.5</double></test>
    <edit name="hinting"><bool>false</bool></edit>
  </match>
  <match target="font">
    <test name="family"><string>DejaVu Sans Mono</string></test>
    <test compare="less" name="pixelsize"><double>7.5</double></test>
    <edit name="hinting"><bool>false</bool></edit>
  </match>
</fontconfig>
EOF
    export FONTCONFIG_FILE="${_fission180_gui_env_dir}/fonts.conf"
else
    echo "[Fission 180] gui_env: ${_fission180_gui_env_fonts} missing (install fonts-dejavu-core:" \
        "tools/fission180/gui_env.sh --install); the GUI tests use whatever fonts this machine has" >&2
fi

if [ "${1:-}" = "--print" ]; then
    for var in FISSION180_XVFB_ARGS QT_QPA_PLATFORM QT_SCALE_FACTOR QT_ENABLE_HIGHDPI_SCALING \
        QT_FONT_DPI LIBGL_ALWAYS_SOFTWARE LANG TZ FONTCONFIG_FILE; do
        echo "${var}=${!var:-}"
    done
fi

# own_documents PROFILE: prints the XDG_CONFIG_HOME under which Qt's Documents folder is
# PROFILE/Documents, so no test saves into (or finds designs in) the Documents of whoever runs it:
#   XDG_CONFIG_HOME="$(own_documents "${profile}")" ... freecad
own_documents() {
    mkdir -p "$1/config" "$1/Documents"
    echo "XDG_DOCUMENTS_DIR=\"$1/Documents\"" > "$1/config/user-dirs.dirs"
    echo "$1/config"
}
