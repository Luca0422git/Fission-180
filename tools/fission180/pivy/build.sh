# Fission 180: conda-forge pivy-feedstock's build.sh (pivy 0.6.11 package, info/recipe; BSD-3-Clause,
# conda-forge contributors), Qt 6 only; then the check that both Fission 180 fixes reached the
# wrapper SWIG generated (check_wrapper.py).
set -euo pipefail
echo "USE_QT6 is set ${USE_QT6}"

Python_INCLUDE_DIR="$(python -c 'import sysconfig; print(sysconfig.get_path("include"))')"

cmake -G "Ninja" -B build \
      -D CMAKE_POLICY_VERSION_MINIMUM=3.5 \
      -D CMAKE_BUILD_TYPE:STRING="Release" \
      -D CMAKE_INSTALL_PREFIX:PATH=$PREFIX \
      -D Python_EXECUTABLE:PATH="$PYTHON" \
      -D Python_INCLUDE_DIR:PATH=${Python_INCLUDE_DIR} \
      -D PIVY_USE_QT6:BOOL=$USE_QT6 \
      -D QT_HOST_PATH:PATH="${PREFIX}"

ninja -C build install

"$PYTHON" "$RECIPE_DIR/check_wrapper.py" build
