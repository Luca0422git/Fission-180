# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every character Fission shows, through Qt's Android font lookup (run by android_fonts_check.sh,
in the FreeCAD AppImage's Python, on the f180androidfonts platform: Qt 6.8.3's own Android font
database reading a copy of an Android /system/fonts).

    android_fonts_probe.py MODULE OUT

MODULE: src/Mod/Fission180. For each character of android_fonts_core.ui_characters(MODULE), Qt
lays it out (QTextLayout, Qt's real fallback: the font in use, then its fallback list) in four
places: alone and after words in the interface font (Roboto), in a monospace font and in Neon
Lights' Chakra Petch. A glyph 0 (or no real font behind the glyph) is a box. First as the app
starts on Android ("before"), then after fission180.android_fonts.install() ("after"; Qt's caches
are emptied by it, as in the app). Writes OUT/android_fonts-result.json and the pictures
OUT/android_fonts-before.png and -after.png. Exit 0 when nothing is a box after install().
"""
import json
import os
import sys

PLACES = ("alone", "after words", "monospace", "Neon")
SAMPLES = (  # (where, text) for the pictures
    ("VR keyboard and number pad", "⌫  ⇧  ←  →  ÷  ×  −  •"),
    ("Ribbon", "CREATE ▾   MODIFY ▾   INSPECT ▾"),
    ("Menus and panels", "▸ ▲ ▼ ☐ ☑ ✓ ✕ ★ ☆ ⚑ ⚠ ≡ ⋮ ‹ › …"),
    ("Dimension signs", "⌀ □ ° ± ⌓ ↕ ⌴ ⌵"),
)


def _font(place, neon):
    from PySide6 import QtGui

    if place == "monospace":
        font = QtGui.QFont("monospace")
        font.setStyleHint(QtGui.QFont.Monospace)
    elif place == "Neon":
        font = QtGui.QFont(neon)
    else:
        font = QtGui.QFont()
    font.setPixelSize(20)
    return font


def _look(char, place, neon):
    """The family that draws CHAR in PLACE, None for a box."""
    from PySide6 import QtGui

    text = ("CREATE " + char) if place == "after words" else char
    layout = QtGui.QTextLayout(text, _font(place, neon))
    layout.beginLayout()
    layout.createLine()
    layout.endLayout()
    runs = []
    for run in layout.glyphRuns():
        raw = run.rawFont()
        real = raw.isValid() and len(raw.fontTable("head")) > 0  # (Qt's box engine has no tables)
        if not real or 0 in run.glyphIndexes():
            return None
        runs.append((len(run.glyphIndexes()), raw.familyName()))
    # (after words in another font: two runs, the character's is the shorter)
    return min(runs)[1] if runs else "?"


def _survey(chars, neon):
    return {place: {c: _look(c, place, neon) for c in chars} for place in PLACES}


def _picture(path, title, chars, survey):
    from PySide6 import QtCore, QtGui

    image = QtGui.QImage(1500, 120 + 46 * (len(SAMPLES) + 1 + (len(chars) + 31) // 32), QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor("#1e1e1e"))
    painter = QtGui.QPainter(image)
    painter.setPen(QtGui.QColor("#e8e8e8"))
    small = QtGui.QFont()
    small.setPixelSize(18)
    big = QtGui.QFont()
    big.setPixelSize(30)
    painter.setFont(small)
    painter.drawText(QtCore.QPointF(20, 34), title)
    y = 90
    for where, text in SAMPLES:
        painter.setFont(small)
        painter.drawText(QtCore.QPointF(20, y), where)
        painter.setFont(big)
        painter.drawText(QtCore.QPointF(330, y), text)
        y += 46
    painter.setFont(small)
    painter.drawText(QtCore.QPointF(20, y), "Every character (%d)" % len(chars))
    for i in range(0, len(chars), 32):
        painter.setFont(big)
        painter.drawText(QtCore.QPointF(330, y), " ".join(chars[i:i + 32]))
        y += 46
    painter.end()
    image.save(path)


def main():
    module, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    os.makedirs(out, exist_ok=True)
    import PySide6
    from PySide6 import QtCore, QtGui, QtWidgets  # noqa: F401  (fission180.compat's names)

    sys.modules.setdefault("PySide", PySide6)  # (fission180.compat imports FreeCAD's "PySide")
    sys.path.insert(0, module)
    from fission180 import android_fonts, neon_style
    from fission180 import android_fonts_core as core

    app = QtGui.QGuiApplication([sys.argv[0], "-platform", "f180androidfonts"])
    families = QtGui.QFontDatabase.families()
    found = core.ui_characters(module)
    chars = sorted(found, key=ord)
    neon, _display = neon_style.load_fonts()
    print("[Fission 180] android_fonts_check: %d font families from %s, the interface font %s, Neon's %s; "
          "%d characters Fission shows" % (len(families), os.environ.get("F180_ANDROID_FONT_DIR"),
                                           app.font().family(), neon or "(not loaded)", len(chars)))
    result = {"font_dir": os.environ.get("F180_ANDROID_FONT_DIR"), "families": len(families),
              "interface_font": app.font().family(), "characters": "".join(chars)}
    for stage in ("before", "after"):
        if stage == "after":
            result["installed"] = android_fonts.install()
            result["fallback_lists"] = dict(android_fonts.STATE["environment"])
            result["taken"] = list(android_fonts.STATE["families"])
        survey = _survey(chars, neon)
        boxes = {place: "".join(c for c in chars if survey[place][c] is None) for place in PLACES}
        result[stage] = {"boxes": boxes, "drawn_by": {place: {c: survey[place][c] for c in chars} for place in PLACES}}
        for place in PLACES:
            print("[Fission 180] android_fonts_check: %s install(), %-11s %d of %d are boxes%s"
                  % (stage, place + ":", len(boxes[place]), len(chars),
                     (": " + " ".join(boxes[place])) if boxes[place] else ""))
        _picture(os.path.join(out, "android_fonts-%s.png" % stage),
                 "Qt's Android font lookup, %s Fission's fonts (%s)" % (
                     "without" if stage == "before" else "with", str(result["font_dir"])),
                 chars, survey)
    after = result["after"]["boxes"]
    result["passed"] = bool(result["installed"]) and not any(after.values())
    for c in chars:
        if any(result["before"]["drawn_by"][p][c] is None for p in PLACES):
            print("[Fission 180] android_fonts_check:   %-40s before: box, after: %s" % (
                core.describe(c)[:40], result["after"]["drawn_by"]["alone"][c] or "BOX"))
    missing_where = {c: found[c][:3] for c in chars if any(c in after[p] for p in PLACES)}
    result["missing_where"] = missing_where
    with open(os.path.join(out, "android_fonts-result.json"), "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=1)
    for c, files in missing_where.items():
        print("[Fission 180] android_fonts_check: still a box: %s (%s)" % (core.describe(c), ", ".join(files)))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
