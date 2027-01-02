# SPDX-License-Identifier: LGPL-2.1-or-later
"""The branding pass (an app called Fission 180, installed next to FreeCAD) keeps several files
in step: the names in src/Main/Fission180Branding.h and the CMake variables, the pictures the
C++ asks for and the Qt resource list, the installer's icon and pictures, the program names
the packaging scripts expect. A full build takes hours and only then would show a missing
picture or a wrong name, so these checks run on every push instead.

They read the repository and are skipped in an installed copy of the module.
"""

import importlib.util
import os
import re
import struct
import unittest
from xml.etree import ElementTree

from fission180 import i18n

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
HEADER = os.path.join(REPO, "src", "Main", "Fission180Branding.h")


def _read(*parts):
    with open(os.path.join(REPO, *parts), "r", encoding="utf-8-sig") as handle:
        return handle.read()


def _define(text, name):
    match = re.search(r'#define\s+%s\s+"([^"]*)"' % re.escape(name), text)
    return match.group(1) if match else None


def _cmake_set(text, name):
    match = re.search(r'set\(%s\s+"([^"]*)"\)' % re.escape(name), text)
    return match.group(1) if match else None


def _png_size(path):
    with open(path, "rb") as handle:
        head = handle.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def _ico_sizes(path):
    with open(path, "rb") as handle:
        data = handle.read()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    if reserved != 0 or kind != 1:
        return []
    sizes = []
    for i in range(count):
        entry = data[6 + 16 * i : 6 + 16 * (i + 1)]
        sizes.append((entry[0] or 256, entry[1] or 256))
    return sizes


def _bmp_size(path):
    with open(path, "rb") as handle:
        head = handle.read(30)
    if head[:2] != b"BM":
        return None
    width, height = struct.unpack("<ii", head[18:26])
    bits = struct.unpack("<H", head[28:30])[0]
    return width, abs(height), bits


@unittest.skipUnless(os.path.isfile(HEADER), "needs the repository (not an installed copy)")
class BrandingFilesTest(unittest.TestCase):
    def setUp(self):
        self.header = _read("src", "Main", "Fission180Branding.h")
        self.cmake = _read("cMake", "FreeCAD_Helpers", "InitializeFreeCADBuildOptions.cmake")

    def test_names_agree_between_cpp_and_cmake(self):
        self.assertEqual(_define(self.header, "FISSION180_EXE_NAME"), "Fission180")
        self.assertEqual(_cmake_set(self.cmake, "FISSION180_APP_NAME"), "Fission180")
        desktop_id = _define(self.header, "FISSION180_DESKTOP_ID")
        self.assertEqual(desktop_id, _cmake_set(self.cmake, "FISSION180_DESKTOP_ID"))
        self.assertEqual(
            _define(self.header, "FISSION180_URL"), _cmake_set(self.cmake, "FISSION180_URL")
        )
        # The Linux desktop entry, AppStream data and MIME package carry that id.
        for name in (".desktop", ".metainfo.xml.in", ".xml"):
            self.assertTrue(
                os.path.isfile(os.path.join(REPO, "src", "XDGData", desktop_id + name)), name
            )
        self.assertIn(
            "<id>%s</id>" % desktop_id, _read("src", "XDGData", desktop_id + ".metainfo.xml.in")
        )
        desktop = _read("src", "XDGData", desktop_id + ".desktop")
        self.assertIn("Icon=%s\n" % desktop_id, desktop)
        self.assertIn("Exec=fission180 ", desktop)
        # Qt's window class is the application name: the display name (MainGui.cpp sets it)
        self.assertEqual(_define(self.header, "FISSION180_DISPLAY_NAME"), "Fission 180")
        self.assertIn("StartupWMClass=Fission 180\n", desktop)
        self.assertIn("Name=Fission 180\n", desktop)
        self.assertIn(
            desktop_id + ".desktop", _read("package", "rattler-build", "linux", "create_bundle.sh")
        )

    def test_main_programs_use_the_header(self):
        for name in ("MainGui.cpp", "MainCmd.cpp", "MainPy.cpp"):
            text = _read("src", "Main", name)
            self.assertIn('#include "Fission180Branding.h"', text, name)
            self.assertIn('Config()["ExeName"] = FISSION180_EXE_NAME', text, name)
            self.assertNotIn('Config()["ExeName"] = "FreeCAD"', text, name)
        gui = _read("src", "Main", "MainGui.cpp")
        for key, macro in (
            ("AppIcon", "FISSION180_APP_ICON"),
            ("SplashScreen", "FISSION180_SPLASH"),
            ("AboutImage", "FISSION180_ABOUT_IMAGE"),
            ("StartWorkbench", "FISSION180_START_WORKBENCH"),
            ("DesktopFileName", "FISSION180_DESKTOP_ID"),
            ("Application", "FISSION180_DISPLAY_NAME"),
        ):
            self.assertIn('Config()["%s"] = %s;' % (key, macro), gui, key)
        self.assertEqual(_define(self.header, "FISSION180_START_WORKBENCH"), "Fission180Workbench")

    def test_one_version_file_feeds_cmake_the_programs_and_the_installer(self):
        version = _read("src", "Mod", "Fission180", "VERSION").strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?$")
        # CMake reads the file (not a copy of the number) and hands it to src/Main
        self.assertIn("src/Mod/Fission180/VERSION", self.cmake)
        main = _read("src", "Main", "CMakeLists.txt")
        self.assertIn('FISSION180_VERSION="${FISSION180_VERSION}"', main)
        self.assertIn("#error", self.header)  # no silent fallback number
        for name in ("MainGui.cpp", "MainCmd.cpp", "MainPy.cpp"):
            self.assertIn(
                'Config()["Fission180Version"] = FISSION180_VERSION;', _read("src", "Main", name), name
            )
        # the splash paints it, About names it next to FreeCAD's, the exe's resource carries it
        self.assertIn(
            'Config()["SplashInfoVersion"] = FISSION180_VERSION;', _read("src", "Main", "MainGui.cpp")
        )
        self.assertIn("based on FreeCAD", _read("src", "Gui", "Dialogs", "DlgAbout.cpp"))
        for name in ("freecad.rc.cmake", "freecadCmd.rc.cmake"):
            rc = _read("src", "Main", name)
            self.assertIn('"ProductVersion", "${FISSION180_VERSION}"', rc, name)
            self.assertIn("FILEVERSION ${FISSION180_VERSION_MAJOR}", rc, name)
        # the installer shows Fission 180's version, not FreeCAD's
        nsh = _read("package", "WindowsInstaller", "write_version_nsh.py")
        self.assertIn('ConfigGet("Fission180Version")', nsh)
        # ... the module's VERSION first: a patch release's installer is made from an earlier
        # release's program (0.1.0-beta.4.0.1's said 0.1.0-beta.3.3)
        self.assertIn('"Mod", "Fission180", "VERSION"', nsh)
        self.assertLess(nsh.index("_module_version() or"), nsh.index('ConfigGet("Fission180Version")'))
        # and the splash and About take the module's version before the splash is drawn
        self.assertIn("program_version.at_start()", _read("src", "Mod", "Fission180", "Init.py"))
        self.assertIn("APP_VERSION_DISPLAY", nsh)
        self.assertIn(
            '!define APP_VERSION "${APP_VERSION_DISPLAY}"',
            _read("package", "WindowsInstaller", "Settings.nsh"),
        )
        # and the module's CMake installs the file next to the package
        self.assertRegex(_read("src", "Mod", "Fission180", "CMakeLists.txt"), r"Init\.py\s+InitGui\.py\s+VERSION")

    def test_the_marks_are_what_the_generator_draws_and_qt_can_draw(self):
        """app_mark.py is the one drawing; Qt's own SVG reader leaves filters, clip paths and masks out."""
        spec = importlib.util.spec_from_file_location("app_mark", os.path.join(REPO, "tools", "fission180", "app_mark.py"))
        mark = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mark)
        module = ("src", "Mod", "Fission180", "fission180", "icons")
        for path, drawn in (
            (("src", "Gui", "Icons", "fission180app.svg"), mark.full()),
            (module + ("fission180.svg",), mark.full()),
            (module + ("fission180-small.svg",), mark.small()),
        ):
            self.assertEqual(_read(*path), drawn, "run tools/fission180/make_app_icons.py again: %s" % path[-1])
            for unknown in ("<filter", "clip", "<mask", "<use", "<style"):
                self.assertNotIn(unknown, drawn, path[-1])
            self.assertEqual(ElementTree.fromstring(drawn).get("viewBox"), "0 0 512 512")

    def test_pictures_exist_and_are_qt_resources(self):
        qrc = _read("src", "Gui", "Icons", "resource.qrc")
        icons = os.path.join(REPO, "src", "Gui", "Icons")
        wanted = {
            _define(self.header, "FISSION180_APP_ICON") + ".svg": None,
            _define(self.header, "FISSION180_SPLASH") + ".png": (568, 368),
            _define(self.header, "FISSION180_SPLASH") + "_2x.png": (1136, 736),
            _define(self.header, "FISSION180_ABOUT_IMAGE") + ".png": (552, 189),
        }
        for name, size in wanted.items():
            path = os.path.join(icons, name)
            self.assertTrue(os.path.isfile(path), name)
            self.assertIn("<file>%s</file>" % name, qrc, name)
            if size:
                self.assertEqual(_png_size(path), size, name)
        # The splash leaves its version spot where the C++ puts the number.
        self.assertEqual(_define(self.header, "FISSION180_SPLASH_INFO_POSITION"), "190,189")
        generator = _read("tools", "fission180", "make_app_icons.py")
        self.assertIn("SPLASH_TEXT_X, SPLASH_INFO_Y = 190, 189", generator)
        self.assertIn('Config()["SplashInfoExeName"] = ""', _read("src", "Main", "MainGui.cpp"))

    def test_linux_icons_match_the_install_rules(self):
        cmake = _read("src", "Gui", "CMakeLists.txt")
        match = re.search(r"foreach\(size ([0-9 ]+)\)", cmake)
        self.assertIsNotNone(match, "no foreach(size ...) for the Fission 180 icons")
        sizes = [int(s) for s in match.group(1).split()]
        self.assertIn(16, sizes)
        self.assertIn(256, sizes)
        for size in sizes:
            path = os.path.join(REPO, "src", "Gui", "Icons", "fission180-icon-%d.png" % size)
            self.assertEqual(_png_size(path), (size, size), path)
        self.assertIn("fission180app.svg", cmake)
        self.assertIn("${FISSION180_DESKTOP_ID}.svg", cmake)

    def test_the_linux_files_speak_every_language(self):
        codes = sorted(code for code in i18n.LANGUAGES if code != "en")
        unix = sorted(code.replace("-", "_") for code in codes)
        base = "org.fission180.Fission180"
        desktop = _read("src", "XDGData", base + ".desktop")
        for key in ("Comment", "GenericName"):
            self.assertEqual(sorted(re.findall(r"^%s\[(\w+)\]=.+$" % key, desktop, re.M)), unix, key)
        mime = _read("src", "XDGData", base + ".xml")
        self.assertEqual(sorted(re.findall(r'<comment xml:lang="(\w+)">.', mime)), unix)
        about = _read("src", "XDGData", base + ".metainfo.xml.in")
        self.assertEqual(sorted(re.findall(r'<summary xml:lang="([\w-]+)">.', about)), codes)
        self.assertEqual(sorted(re.findall(r'<p xml:lang="([\w-]+)">.', about)), sorted(codes * about.count("<p>")))
        for text in (mime, about):
            ElementTree.fromstring(text.encode("utf-8"))

    def test_windows_icon_and_program_names(self):
        ico = os.path.join(REPO, "src", "Main", "fission180.ico")
        sizes = _ico_sizes(ico)
        for size in (16, 32, 48, 256):
            self.assertIn((size, size), sizes, "%s lacks %d px" % (ico, size))
        cmake = _read("src", "Main", "CMakeLists.txt")
        self.assertIn('set(FISSION180_WIN_ICON "fission180.ico")', cmake)
        self.assertIn("SET_BIN_DIR(FreeCADMain ${FISSION180_APP_NAME})", cmake)
        self.assertIn("SET_BIN_DIR(FreeCADMainCmd ${FISSION180_APP_NAME}Cmd)", cmake)
        for name in ("freecad.rc.cmake", "freecadCmd.rc.cmake"):
            text = _read("src", "Main", name)
            self.assertIn('"${FISSION180_WIN_ICON}"', text, name)
            self.assertNotIn('"icon.ico"', text, name)
            self.assertIn('"ProductName", "${FISSION180_APP_NAME}"', text, name)
            # (the name in "Open with" and the Task Manager: a name only, so it suits every language)
            self.assertIn('"FileDescription", "Fission 180', text, name)

    def test_packaging_scripts_expect_the_new_names(self):
        windows = _read("package", "rattler-build", "windows", "create_bundle.sh")
        self.assertIn("bin/Fission180Cmd.exe", windows)
        self.assertIn("Library/bin/Fission180*.exe", windows)
        self.assertNotIn("Library/bin/freecad*", windows)
        self.assertIn('version_name="Fission180_', windows)
        linux = _read("package", "rattler-build", "linux", "create_bundle.sh")
        self.assertIn("bin_tmp/fission180cmd", linux)
        self.assertIn('version_name="Fission180_', linux)
        apprun = _read("package", "rattler-build", "linux", "AppDir", "AppRun")
        self.assertIn('MAIN="$HERE/usr/bin/fission180"', apprun)
        self.assertIn("freecadcmd)", apprun)  # the old name still works for the test runner
        self.assertIn(
            "bin/Fission180 ${PREFIX}/bin/fission180", _read("package", "rattler-build", "build.sh")
        )
        self.assertNotIn("ren %LIBRARY_PREFIX%", _read("package", "rattler-build", "build.bat"))
        tests = _read("tools", "fission180", "run_tests.sh")
        self.assertIn("fission180cmd", tests)
        self.assertIn("Fission180Cmd.exe", _read("tools", "fission180", "windows_golden.sh"))

    def test_installer_pictures_and_strings(self):
        folder = os.path.join(REPO, "package", "WindowsInstaller")
        declarations = _read("package", "WindowsInstaller", "include", "declarations.nsh")
        for key, size in (
            ("SETUP_ICON", None),
            ("SETUP_HEADERIMAGE", (150, 57, 24)),
            ("SETUP_WIZARDIMAGE", (164, 314, 24)),
        ):
            match = re.search(r'!define %s "([^"]+)"' % key, declarations)
            self.assertIsNotNone(match, key)
            path = os.path.join(folder, *match.group(1).split("\\"))
            self.assertTrue(os.path.isfile(path), path)
            if size:
                self.assertEqual(_bmp_size(path), size, path)
            else:
                self.assertIn((256, 256), _ico_sizes(path))
        self.assertIn('!define APP_DIR "${APP_NAME}"', declarations)
        self.assertIn("Fission180Cmd.exe", _read("package", "WindowsInstaller", "Settings.nsh"))
        self.assertIn(
            'Section /o "$(SecFileAssocTitle)"',
            _read("package", "WindowsInstaller", "include", "init.nsh"),
        )
        for name in ("install.nsh", "configure.nsh", "uninstall.nsh"):
            self.assertNotIn(
                "FCStdThumbnail.dll $SYSDIR", _read("package", "WindowsInstaller", "setup", name)
            )
        english = _read("package", "WindowsInstaller", "lang", "english.nsh")
        # (what people read says "Fission 180"; APP_NAME, Fission180, names files and keys)
        self.assertIn('FinishPageRun "Launch ${APP_DISPLAY_NAME}"', english)
        self.assertIn('UnInstallRunning "You must close ${APP_DISPLAY_NAME} first!"', english)
        self.assertNotIn("${APP_NAME}", english)
        declarations = _read("package", "WindowsInstaller", "include", "declarations.nsh")
        self.assertIn('!define APP_DISPLAY_NAME "Fission 180"', declarations)
        gui = _read("package", "WindowsInstaller", "include", "gui.nsh")
        self.assertIn('Name "${APP_DISPLAY_NAME} ${APP_VERSION}"', gui)
        # an installed SciForge (the old name) is removed once Fission 180's files are in
        install = _read("package", "WindowsInstaller", "setup", "install.nsh")
        self.assertIn("Call Fission180RemoveSciForge", install)
        utils = _read("package", "WindowsInstaller", "include", "utils.nsh")
        self.assertIn("Function Fission180RemoveSciForge", utils)
        self.assertIn("/S _?=", utils)
        languages = _read("package", "WindowsInstaller", "lang", "TranslatedLanguages.nsh")
        self.assertIn('!insertmacro LANG "english"', languages)

    def test_the_installer_installs_every_folder_of_the_bundle(self):
        """The installer names each folder: one that only the bundle script knew (the renderer, 2026-12-23)
        was in the portable build and not in the installed program, and nothing said so."""
        bundle = _read("package", "rattler-build", "windows", "create_bundle.sh")
        install = _read("package", "WindowsInstaller", "setup", "install.nsh")
        folders = set(re.findall(r"^\s*cp -a \S+ \$\{copy_dir\}/([\w-]+)", bundle, re.M))
        self.assertIn("fission180-renderer", folders)
        folders.discard("share")  # (FreeCAD leaves it out of its installer on purpose)
        for folder in sorted(folders):
            self.assertIn('File /r "${FILES_FREECAD}\\%s\\*.*"' % folder, install)
            self.assertIn('SetOutPath "$INSTDIR\\%s"' % folder, install)

    def test_the_build_makes_the_renderer_before_it_packs_it(self):
        workflow = _read(".github", "workflows", "fission180-build.yml")
        order = ["- name: The renderer, from the cache", "- name: The renderer\n",
                 "- name: Save the renderer to the cache", "- name: Package",
                 "- name: The packed renderer renders"]  # fmt: skip
        places = [workflow.index(step) for step in order]
        self.assertEqual(places, sorted(places))
        self.assertIn("continue-on-error: true", workflow[places[1] : places[2]])
        for system in ("windows", "linux"):
            script = _read("package", "rattler-build", system, "create_bundle.sh")
            self.assertIn("../renderer/fission180-renderer", script)

    def test_build_workflow_ships_the_installer(self):
        workflow = _read(".github", "workflows", "fission180-build.yml")
        self.assertIn('MAKE_INSTALLER: "true"', workflow)
        self.assertIn("Fission180-Windows-installer-", workflow)
        self.assertIn("*-installer.exe", workflow)


if __name__ == "__main__":
    unittest.main()
