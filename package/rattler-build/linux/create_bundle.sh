#!/bin/bash

set -e
set -x

conda_env="AppDir/usr"

mkdir -p ${conda_env}

cp -a ../.pixi/envs/default/* ${conda_env}

echo -e "\nDelete unnecessary stuff"
rm -rf ${conda_env}/include
find ${conda_env} -name \*.a -delete

mv ${conda_env}/bin ${conda_env}/bin_tmp
mkdir ${conda_env}/bin
# FISSION180: the programs are fission180 and fission180cmd (docs/fission180/core-patches.md #12).
cp ${conda_env}/bin_tmp/fission180 ${conda_env}/bin/
cp ${conda_env}/bin_tmp/fission180cmd ${conda_env}/bin
cp ${conda_env}/bin_tmp/ccx ${conda_env}/bin/
cp ${conda_env}/bin_tmp/python ${conda_env}/bin/
cp ${conda_env}/bin_tmp/pip ${conda_env}/bin/
cp ${conda_env}/bin_tmp/pyside6-rcc ${conda_env}/bin/
cp ${conda_env}/bin_tmp/gmsh ${conda_env}/bin/
cp ${conda_env}/bin_tmp/dot ${conda_env}/bin/
cp ${conda_env}/bin_tmp/unflatten ${conda_env}/bin/
rm -rf ${conda_env}/bin_tmp

sed -i '1s|.*|#!/usr/bin/env python|' ${conda_env}/bin/pip

echo -e "\nCopying Icon and Desktop file"
# FISSION180: Fission 180's desktop entry and icon (src/XDGData, src/Gui/Icons).
cp ${conda_env}/share/applications/org.fission180.Fission180.desktop AppDir/
sed -i 's/Exec=fission180/Exec=AppRun/g' AppDir/org.fission180.Fission180.desktop
cp ${conda_env}/share/icons/hicolor/scalable/apps/org.fission180.Fission180.svg AppDir/
# FISSION180: appimagetool's continuous build (333, 2026-10-29) takes the AppImage's icon only as a
# PNG or XPM next to the desktop file, and wants a .DirIcon (docs/fission180/core-patches.md #20).
cp ${conda_env}/share/icons/hicolor/256x256/apps/org.fission180.Fission180.png AppDir/
cp AppDir/org.fission180.Fission180.png AppDir/.DirIcon

# Remove __pycache__ folders and .pyc files
find . -path "*/__pycache__/*" -delete
find . -name "*.pyc" -type f -delete

# FISSION180: ship Python's bytecode, compiled here (docs/fission180/core-patches.md #24,
# efficiency E1-02). A mounted AppImage is read-only, so without it every start compiled the
# ~770 modules it imports again: +3.3 to 5.3 s and +34 MiB at every start. Timestamp .pyc
# (Python's default): the AppImage keeps the files' times, so they stay valid, and a .py
# replaced later (a quick update) is compiled again, never run stale. What a start imports:
# the standard library, FreeCAD's and Fission 180's modules, and from site-packages the
# packages start-up imports (numpy, pivy, PySide6, shiboken6, defusedxml, freecad). A file
# that cannot be compiled is left as source (its module compiles when imported, as before).
python_lib=$("${conda_env}/bin/python" -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')
"${conda_env}/bin/python" -m compileall -q -j 0 -x '/(site-packages|tests?|idle_test)/' \
    "${python_lib}" || echo "Some standard library files were left as source."
for package in numpy pivy PySide6 shiboken6 defusedxml freecad; do
    if [ -d "${python_lib}/site-packages/${package}" ]; then
        "${conda_env}/bin/python" -m compileall -q -j 0 -x '/tests?/' \
            "${python_lib}/site-packages/${package}" || echo "Some ${package} files were left as source."
    fi
done
"${conda_env}/bin/python" -m compileall -q -j 0 "${conda_env}/Mod" "${conda_env}/Ext" \
    || echo "Some FreeCAD / Fission 180 module files were left as source."

# reduce size
rm -rf ${conda_env}/conda-meta/
rm -rf ${conda_env}/doc/global/
rm -rf ${conda_env}/share/gtk-doc/
rm -rf ${conda_env}/lib/cmake/

find . -name "*.h" -type f -delete
find . -name "*.cmake" -type f -delete

# FISSION180: the renderer of the RENDER workspace, a program of its own with its own libraries in a
# folder of its own (tools/fission180/render/build_renderer.py; docs/fission180/core-patches.md #37).
# Without it the bundle is whole and the workspace's commands are greyed.
if [ -f ../renderer/fission180-renderer/cycles ]; then
    cp -a ../renderer/fission180-renderer ${conda_env}/fission180-renderer
    chmod a+x ${conda_env}/fission180-renderer/cycles
else
    echo "No renderer was built: this bundle has none."
fi

python_version=$(${conda_env}/bin/python -c 'import platform; print("py" + platform.python_version_tuple()[0] + platform.python_version_tuple()[1])')
version_name="Fission180_${BUILD_TAG}-Linux-$(uname -m)-${python_version}"  # FISSION180

echo -e "\################"
echo -e "version_name:  ${version_name}"
echo -e "################"

pixi list -e default > AppDir/packages.txt
sed -i "1s/.*/\nLIST OF PACKAGES:/" AppDir/packages.txt
# FISSION180: pixi list reads pixi.lock, which names conda-forge's pivy; the environment has Fission
# 180's build of it (tools/fission180/pivy/build_pc_pivy.sh): its line says so (core-patches.md #27).
python -I ../../../tools/fission180/pivy/pivy_into_env.py package-list --env ../.pixi/envs/default \
    --file AppDir/packages.txt || echo "packages.txt: its pivy line was left as pixi list wrote it."

echo "Running Fission 180 command-line smoke test..."
if ! "${conda_env}/bin/fission180cmd" --safe-mode --version; then
    echo "Fission 180 command-line smoke test failed; the Linux bundle cannot start."
    exit 1
fi

curl -LO https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$(uname -m).AppImage
chmod a+x appimagetool-$(uname -m).AppImage

if [ "${UPLOAD_RELEASE}" == "true" ]; then
    case "${BUILD_TAG}" in
        *weekly*)
            GH_UPDATE_TAG="weeklies"
            ;;
        *rc*)
            GH_UPDATE_TAG="${BUILD_TAG}"
            ;;
        *)
            GH_UPDATE_TAG="latest"
            ;;
    esac
fi

echo -e "\nCreate the appimage"
# export GPG_TTY=$(tty)
chmod a+x ./AppDir/AppRun
# FISSION180: appimagetool's continuous build refuses an AppDir with files other users cannot read
# (the conda environment brings 0700 folders: usr/ssl, usr/var/cache/fontconfig ...): every
# file readable, every folder enterable (docs/fission180/core-patches.md #20).
chmod -R a+rX AppDir
./appimagetool-$(uname -m).AppImage \
  --comp zstd \
  --mksquashfs-opt -Xcompression-level \
  --mksquashfs-opt 22 \
  -u "gh-releases-zsync|Luca0422git|Fission-180|${GH_UPDATE_TAG:-latest}|Fission180*$(uname -m)*.AppImage.zsync" \
  AppDir ${version_name}.AppImage
  # -s --sign-key ${GPG_KEY_ID} \

echo -e "\nCreate hash"
sha256sum ${version_name}.AppImage > ${version_name}.AppImage-SHA256.txt

if [ "${UPLOAD_RELEASE}" == "true" ]; then
    gh release upload --clobber ${BUILD_TAG} "${version_name}.AppImage" "${version_name}.AppImage.zsync" "${version_name}.AppImage-SHA256.txt"
    if [ "${GH_UPDATE_TAG}" == "weeklies" ]; then
        generic_name="Fission180_weekly-Linux-$(uname -m)"
        mv "${version_name}.AppImage" "${generic_name}.AppImage"
        mv "${version_name}.AppImage.zsync" "${generic_name}.AppImage.zsync"
        mv "${version_name}.AppImage-SHA256.txt" "${generic_name}.AppImage-SHA256.txt"
        gh release create weeklies --prerelease | true
        gh release upload --clobber weeklies "${generic_name}.AppImage" "${generic_name}.AppImage.zsync" "${generic_name}.AppImage-SHA256.txt"
    fi
fi
