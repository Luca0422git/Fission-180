@REM Fission 180: conda-forge pivy-feedstock's build.bat (pivy 0.6.11 package, info/recipe; BSD-3-Clause,
@REM conda-forge contributors), Qt 6 only; then the check that both Fission 180 fixes reached the
@REM wrapper SWIG generated (check_wrapper.py).
cmake -G "Ninja" -B build -S . ^
    -D CMAKE_POLICY_VERSION_MINIMUM=3.5 ^
    -D CMAKE_BUILD_TYPE="Release" ^
    -D CMAKE_INSTALL_PREFIX:FILEPATH=%LIBRARY_PREFIX% ^
    -D Python_EXECUTABLE:FILEPATH=%PREFIX%/python ^
    -D PIVY_USE_QT6:BOOL=%USE_QT6%
if %ERRORLEVEL% neq 0 exit 1

ninja -C build install
if %ERRORLEVEL% neq 0 exit 1

"%PYTHON%" "%RECIPE_DIR%\check_wrapper.py" build
if %ERRORLEVEL% neq 0 exit 1
