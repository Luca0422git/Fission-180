# SPDX-License-Identifier: LGPL-2.1-or-later
"""S finds a command in the window's language and in English: Fission 180 started again in German and in Japanese
(search_language_child.py), each language chosen as Preferences does it. The translations are a small file of the child's
own profile (they win over the program's)."""

import os
import shutil
import tempfile

import FreeCAD as App

from Fission180Tests.gui import another_start
from Fission180Tests.gui import harness as h

WORDS = {
    "de": {"Fillet": "Verrundung", "Box": "Quader", "Extrude": "Extrudieren", "Offset Face": "Fläche versetzen", "Shell": "Wandstärke",
           "Search commands...": "Befehle suchen ..."},
    "ja": {"Fillet": "フィレット", "Box": "直方体", "Extrude": "押し出し", "Offset Face": "面をオフセット", "Shell": "シェル",
           "Search commands...": "コマンドを検索..."},
}
s = {}


def profile(code):
    """A copy of this run's profile with the language chosen in it."""
    from fission180 import i18n_po, language_choice

    ours, theirs = App.ParamGet(language_choice.GROUP), App.ParamGet(language_choice.FREECAD_GROUP)
    before = theirs.GetString("Language", "")
    language_choice.choose(code)
    App.saveParameter()
    folder = tempfile.mkdtemp(prefix="search-language-")
    shutil.copytree(another_start.profile(), folder, dirs_exist_ok=True)
    ours.RemString("Language")
    theirs.SetString("Language", before) if before else theirs.RemString("Language")
    App.saveParameter()
    data = os.path.relpath(App.getUserAppDataDir(), another_start.profile())
    where = os.path.join(folder, data, "languages", code)
    os.makedirs(where, exist_ok=True)
    with open(os.path.join(where, "zz_test.po"), "w", encoding="utf-8") as stream:
        stream.write(i18n_po.write([i18n_po.Entry("", said="Language: %s\n" % code)] + [i18n_po.Entry(k, said=v) for k, v in WORDS[code].items()]))
    return folder


def other(code, label):
    def begin():
        s["folder"] = profile(code)
        env = {"FISSION180_LANGUAGE": None, "FISSION180_SEARCH_LANGUAGE": code, "FISSION180_ANY_FONT": "1"}
        s[code] = another_start.Start("search_language_" + code, "search_language_child.py", s["folder"], env)

    begin.__name__ = "start_" + code
    begin.done = lambda: code in s and s[code].finished()
    begin.done_what = "the other Fission 180 to finish its checks"
    begin.timeout_s = 300

    def report():
        s[code].report(label)
        shutil.rmtree(s["folder"], ignore_errors=True)

    report.__name__ = "report_" + code
    return [begin, report]


h.run("search_language", other("de", "German") + other("ja", "Japanese"), paced_by="state")
