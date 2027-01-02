# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Windows installer in the program's languages: every text in every language, none left in the scripts,
and (where makensis is installed) the whole installer compiled around an empty program."""

import glob
import os
import re
import shutil
import subprocess
import tempfile
import unittest

from fission180 import i18n

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5))
FOLDER = os.path.join(REPO, "package", "WindowsInstaller")
# our code: (the file in lang/, NSIS' name of the language)
FILES = {
    "en": ("english", "English"),
    "es": ("spanish", "Spanish"),
    "pt-BR": ("portugueseBR", "PortugueseBR"),
    "fr": ("french", "French"),
    "de": ("german", "German"),
    "it": ("italian", "Italian"),
    "zh-CN": ("simpchinese", "SimpChinese"),
    "ja": ("japanese", "Japanese"),
    "ko": ("korean", "Korean"),
    "ru": ("russian", "Russian"),
    "hi": ("hindi", "Hindi"),
    "id": ("indonesian", "Indonesian"),
    "ar": ("arabic", "Arabic"),
}
_TEXT = re.compile(r'^\$\{LangFileString\} (\w+) "(.*)"$', re.M)
# what a text names: ${defines}, $VARIABLES, $(other texts); not $\r, $\n, $\"
_NAMES = re.compile(r"\$\{\w+\}|\$\(\^?\w+\)|\$_?[A-Za-z]\w*")
_VERSION = """!define COPYRIGHT_YEAR 2026
!define APP_VERSION_MAJOR "0"
!define APP_VERSION_MINOR "1"
!define APP_VERSION_PATCH "0"
!define APP_VERSION_DISPLAY "0.1.0-beta"
!define APP_FREECAD_VERSION "1.1.4"
!define APP_VERSION_REVISION "1"
!define APP_NAME "Fission180"
"""


def _read(*parts):
    with open(os.path.join(FOLDER, *parts), encoding="utf-8-sig") as stream:
        return stream.read()


def _texts(name):
    return dict(_TEXT.findall(_read("lang", name + ".nsh")))


def _scripts():
    paths = glob.glob(os.path.join(FOLDER, "*.nsi")) + glob.glob(os.path.join(FOLDER, "*", "*.nsh"))
    paths = [p for p in paths if os.path.basename(os.path.dirname(p)) != "lang"]
    lines = [line.strip() for p in paths for line in _read(p).splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


@unittest.skipUnless(os.path.isdir(FOLDER), "not in the repository")
class InstallerLanguagesTest(unittest.TestCase):
    def test_the_installer_has_the_languages_of_the_program(self):
        listed = re.findall(r'^!insertmacro LANG "(\w+)" "(\w+)" ".+"', _read("lang", "TranslatedLanguages.nsh"), re.M)
        self.assertEqual(listed[0], FILES["en"])  # (the first one is the one for every other language)
        self.assertEqual(sorted(listed), sorted(FILES[code] for code in i18n.LANGUAGES))
        for name, nsis in listed:
            self.assertIn('!insertmacro LANGFILE_EXT "%s"' % nsis, _read("lang", name + ".nsh"))

    def test_every_text_is_there_in_every_language(self):
        english = _texts("english")
        used = " ".join(_scripts())
        for key in english:
            self.assertIn("$(%s)" % key, used)
        for name, _nsis in FILES.values():
            texts = _texts(name)
            self.assertEqual(list(texts), list(english), name)
            self.assertEqual(len(texts), _read("lang", name + ".nsh").count("${LangFileString}"), name)
            for key, text in texts.items():
                with self.subTest(language=name, text=key):
                    names = [sorted(set(_NAMES.findall(t))) for t in (text, english[key])]
                    self.assertEqual(*names)
                    if name != "english":
                        self.assertNotEqual(text, english[key])
                    # NSIS cuts a text at 1,024 letters (with the folder's name in it)
                    self.assertLess(len(text), 850)
                    self.assertNotRegex(text, r'(?<!\\)"')
                    if key.endswith("LinkName"):  # (a file's name)
                        self.assertNotRegex(text, r'[\\/:*?"<>|]')

    def test_no_english_is_left_in_the_scripts(self):
        for line in _scripts():
            shown = re.match(r'(?:MessageBox|DetailPrint|\$\{DetailPrintToBoth\}|Banner::show)\b.*?["\'](.*)', line)
            if shown and "${DETAIL_MESSAGE}" not in line:
                self.assertRegex(shown.group(1), r"^\$\(", line)

    @unittest.skipUnless(shutil.which("makensis"), "makensis is not installed")
    def test_it_compiles(self):
        with tempfile.TemporaryDirectory() as folder:
            scripts = os.path.join(folder, "scripts")
            shutil.copytree(FOLDER, scripts)
            for part in ("bin", "data", "doc", "Ext", "lib", "Mod"):
                os.makedirs(os.path.join(folder, "program", part))
                with open(os.path.join(folder, "program", part, "a.txt"), "w", encoding="utf-8") as stream:
                    stream.write("a")
            # names in one case, no program to ask for its version, no NSIS with a log
            for name, change in (
                ("Settings.nsh", lambda t: re.sub(r"^!(?:system|delfile) .*$", "", t, flags=re.M)),
                ("setup/install.nsh", lambda t: t.replace("  LogSet on\n", "")),
            ):
                with open(os.path.join(scripts, name), encoding="utf-8-sig") as stream:
                    text = change(stream.read())
                with open(os.path.join(scripts, name), "w", encoding="utf-8-sig") as stream:
                    stream.write(text)
            for name in ("Settings.nsh", "License.rtf"):
                os.rename(os.path.join(scripts, name), os.path.join(scripts, name.lower()))
            with open(os.path.join(scripts, "version.nsh"), "w", encoding="utf-8") as stream:
                stream.write(_VERSION)
            done = subprocess.run(
                ["makensis", "-V2", "-DFC_TEST_BUILD", "-DExeFile=" + os.path.join(folder, "fission180-setup.exe"),
                 "-DFILES_FREECAD=" + os.path.join(folder, "program"), "FreeCAD-installer.nsi"],
                cwd=scripts, capture_output=True, text=True, timeout=300,
            )
            said = done.stdout + done.stderr
            self.assertEqual(done.returncode, 0, said[-3000:])
            self.assertNotRegex(said, r"warning:(?!.*(?:9000|Insecure))", said[-3000:])


if __name__ == "__main__":
    unittest.main()
