#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Generates Fission 180's application identity images.

    PYTHON tools/fission180/make_app_icons.py            # writes the files listed below
    PYTHON tools/fission180/make_app_icons.py --out DIR  # writes everything into DIR instead

PYTHON has Pillow and PySide6: the unpacked AppImage's (get_freecad.sh), squashfs-root/usr/bin/python.

The mark is original artwork: a disc split in two (fission), one half a sketch with the neutrons of a
nucleus in it, the other the part made from it, half of that a gear, with the amber spark of the split
between them on a blue sheet of graph paper. It is drawn once, as SVG text, by app_mark.py. The bitmaps are
that SVG as Qt draws it, scaled down, so every format shows the same picture; at 32 pixels and less they
show app_mark's simpler one. Nothing is traced from FreeCAD's or Autodesk's artwork.

Files written (all committed; re-run after editing the design):

  src/Gui/Icons/fission180app.svg                   window / taskbar icon (Qt resource)
  src/Gui/Icons/fission180-icon-{16..256}.png       Linux hicolor icons (installed by CMake)
  src/Gui/Icons/fission180splash.png, _2x.png        splash screen (568 x 368 and 2x)
  src/Gui/Icons/fission180about.png                  About dialog banner (552 x 189)
  src/Main/fission180.ico                            icon compiled into Fission180.exe
  src/Mod/Fission180/fission180/icons/fission180.svg     the workbench icon (same mark)
  src/Mod/Fission180/fission180/icons/fission180-small.svg   its simpler one (fission180/app_icon.py)
  package/WindowsInstaller/icons/Fission180.ico      installer / uninstaller icon
  package/WindowsInstaller/graphics/fission180-header.bmp   (150 x 57, 24-bit)
  package/WindowsInstaller/graphics/fission180-banner.bmp   (164 x 314, 24-bit)
  package/WindowsInstaller/graphics/fission180-banner-plain.bmp   (the same without English words)
  tools/fission180/android/app/android/res/mipmap-*/ic_launcher.png
                                                     the Quest app's icon (its Library tile),
                                                     one size per Android screen density

The splash leaves room for what FreeCAD paints on it at start-up: the version number
right after the wordmark (SplashInfoPosition "190,189" in src/Main/MainGui.cpp puts it at
x = 190 + 235 = 425, y = 182, next to a baked "Version" caption) and the loading messages
at the bottom left.
"""

import argparse
import os
import sys

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    sys.exit("[Fission 180] make_app_icons needs Pillow: python3 -m pip install pillow")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app_mark  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

BG_BOTTOM = (31, 99, 181)  # the splash's line
# ---- colours of the larger pictures (Fission 180's dark theme) -----------------------------
DARK = (22, 28, 38)
DARK_BAND = (29, 37, 51)
TEXT = (255, 255, 255)
TEXT_ACCENT = (143, 208, 255)  # "180" in the wordmark, also SplashTextColor
TEXT_SOFT = (207, 216, 227)
TEXT_DIM = (140, 151, 166)

FONT_DIR = "/usr/share/fonts/truetype/dejavu"
FONT_BOLD = os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf")
FONT_REGULAR = os.path.join(FONT_DIR, "DejaVuSans.ttf")

SUBTITLE = "Parametric CAD with the Fusion workflow"
BASED_ON = "Based on FreeCAD, free software under the LGPL-2.1-or-later"
REPO_URL = "github.com/Luca0422git/Fission-180"
# Where FreeCAD paints the version on the splash: SplashInfoPosition "x,y" in
# src/Main/MainGui.cpp is "SPLASH_TEXT_X,SPLASH_INFO_Y"; the number lands at (x + 235, y - 7).
SPLASH_TEXT_X, SPLASH_INFO_Y = 190, 189


CANVAS = 1024  # the mark is drawn at this size and scaled down (antialiasing)


def _gradient(width, height, top, bottom):
    image = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(int(round(top[i] + (bottom[i] - top[i]) * t)) for i in range(3))
        draw.line([(0, y), (width, y)], fill=color + (255,))
    return image


_drawn = {}


def _draw(svg):
    """The picture of the SVG text at CANVAS pixels, as Qt draws it."""
    if svg not in _drawn:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PySide6 import QtCore, QtGui, QtSvg
        except ImportError:
            sys.exit("[Fission 180] make_app_icons needs PySide6 (the Python in the AppImage has it, see the top)")
        app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])  # noqa: F841
        renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(svg.encode("utf-8")))
        if not renderer.isValid():
            sys.exit("[Fission 180] Qt cannot read the mark's SVG")
        image = QtGui.QImage(CANVAS, CANVAS, QtGui.QImage.Format_RGBA8888_Premultiplied)
        image.fill(QtCore.Qt.transparent)
        painter = QtGui.QPainter(image)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        renderer.render(painter)
        painter.end()
        _drawn[svg] = Image.frombytes("RGBa", (CANVAS, CANVAS), bytes(image.constBits()), "raw", "RGBa", image.bytesPerLine())
    return _drawn[svg]


def render_mark(size):
    """The mark as an RGBA image of size x size pixels."""
    picture = _draw(app_mark.small() if size <= app_mark.SMALL_ICON else app_mark.full())
    return picture.resize((size, size), Image.LANCZOS).convert("RGBA")


def font(path, size):
    if not os.path.isfile(path):
        sys.exit("[Fission 180] font not found: %s (install fonts-dejavu-core)" % path)
    return ImageFont.truetype(path, size)


WORD, NUMBER = "Fission", " 180"


def wordmark_size(width, largest):
    """The largest font size up to `largest` whose wordmark fits in `width` pixels."""
    size = largest
    while size > 8 and font(FONT_BOLD, size).getlength(WORD + NUMBER) > width:
        size -= 1
    return size


def wordmark(draw, x, y, size):
    """'Fission' in white, '180' in light blue. Returns the x where the text ends."""
    f = font(FONT_BOLD, size)
    draw.text((x, y), WORD, font=f, fill=TEXT)
    x += f.getlength(WORD)
    draw.text((x, y), NUMBER, font=f, fill=TEXT_ACCENT)
    return x + f.getlength(NUMBER)


def render_splash(scale=1):
    """568 x 368 (times scale). Dark, the mark on the left, the wordmark on the right, a
    lighter band at the bottom for FreeCAD's loading messages. FreeCAD paints the version
    number at (SPLASH_TEXT_X + 235, SPLASH_INFO_Y - 7) = (425, 182): the "Version" caption
    is baked in just left of that spot, on the same baseline."""
    w, h = 568 * scale, 368 * scale
    image = Image.new("RGBA", (w, h), DARK + (255,))
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 318 * scale, w, h], fill=DARK_BAND + (255,))
    draw.rectangle([0, 318 * scale, w, 320 * scale], fill=BG_BOTTOM + (255,))
    image.alpha_composite(render_mark(130 * scale), (36 * scale, 95 * scale))
    x = SPLASH_TEXT_X * scale
    size = wordmark_size((568 - SPLASH_TEXT_X - 22) * scale, 60 * scale)
    wordmark(draw, x, (150 * scale) - size, size)
    caption = font(FONT_REGULAR, 12 * scale)
    draw.text(
        ((SPLASH_TEXT_X + 235 - 6) * scale, (SPLASH_INFO_Y - 7) * scale),
        "Version",
        font=caption,
        fill=TEXT_DIM,
        anchor="rs",
    )
    draw.text((x, 200 * scale), SUBTITLE, font=font(FONT_REGULAR, 16 * scale), fill=TEXT_SOFT)
    draw.text((x, 228 * scale), BASED_ON, font=font(FONT_REGULAR, 12 * scale), fill=TEXT_DIM)
    draw.text((x, 248 * scale), REPO_URL, font=font(FONT_REGULAR, 12 * scale), fill=TEXT_DIM)
    return image


def render_about():
    """552 x 189 banner at the top of Help > About."""
    w, h = 552, 189
    image = Image.new("RGBA", (w, h), DARK + (255,))
    draw = ImageDraw.Draw(image)
    image.alpha_composite(render_mark(120), (24, 34))
    size = wordmark_size(552 - 168 - 16, 48)
    wordmark(draw, 168, 96 - size, size)
    draw.text((171, 112), SUBTITLE, font=font(FONT_REGULAR, 16), fill=TEXT_SOFT)
    draw.text((171, 140), BASED_ON, font=font(FONT_REGULAR, 12), fill=TEXT_DIM)
    draw.text((171, 158), REPO_URL, font=font(FONT_REGULAR, 12), fill=TEXT_DIM)
    return image


def render_nsis_header():
    """150 x 57, shown at the top right of every installer page."""
    image = Image.new("RGBA", (150, 57), DARK + (255,))
    draw = ImageDraw.Draw(image)
    image.alpha_composite(render_mark(44), (6, 6))
    size = wordmark_size(150 - 54 - 4, 17)
    wordmark(draw, 54, 36 - size, size)
    return image


def render_nsis_banner(words=True):
    """164 x 314, the left side of the welcome and finish pages. Without `words`: for every language but English."""
    w, h = 164, 314
    image = _gradient(w, h, DARK_BAND, DARK)
    draw = ImageDraw.Draw(image)
    image.alpha_composite(render_mark(96), (34, 40))
    size = wordmark_size(w - 14, 26)
    width = font(FONT_BOLD, size).getlength(WORD + NUMBER)
    wordmark(draw, (w - width) / 2, 176 - size, size)
    if not words:
        return image
    f = font(FONT_REGULAR, 12)
    for i, line in enumerate(["Parametric CAD with", "the Fusion workflow"]):
        draw.text(((w - f.getlength(line)) / 2, 192 + 18 * i), line, font=f, fill=TEXT_SOFT)
    f = font(FONT_REGULAR, 11)
    line = "based on FreeCAD"
    draw.text(((w - f.getlength(line)) / 2, 284), line, font=f, fill=TEXT_DIM)
    return image


ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]
PNG_SIZES = [16, 32, 48, 64, 128, 256]
# The Android app's launcher icon (AndroidManifest.xml android:icon="@mipmap/ic_launcher"): the
# same mark, one picture per screen density Android knows (48 px at mdpi, Android's own sizes).
ANDROID_LAUNCHER_SIZES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}


def write_ico(path):
    # Pillow drops every size larger than the first image, so the biggest goes first.
    images = [render_mark(s) for s in reversed(ICO_SIZES)]
    images[0].save(path, format="ICO", sizes=[(s, s) for s in ICO_SIZES], append_images=images[1:])


def write_bmp(image, path):
    image.convert("RGB").save(path, format="BMP")  # 24-bit, what NSIS wants


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", help="write everything into this folder instead of the repo")
    args = parser.parse_args(argv)

    if args.out:
        out = os.path.abspath(args.out)
        gui_icons = main_dir = wb_icons = nsis_icons = nsis_graphics = out
        android_res = out  # (the same name in every density: each in its own mipmap-* folder)
    else:
        gui_icons = os.path.join(REPO, "src", "Gui", "Icons")
        main_dir = os.path.join(REPO, "src", "Main")
        wb_icons = os.path.join(REPO, "src", "Mod", "Fission180", "fission180", "icons")
        nsis_icons = os.path.join(REPO, "package", "WindowsInstaller", "icons")
        nsis_graphics = os.path.join(REPO, "package", "WindowsInstaller", "graphics")
        android_res = os.path.join(REPO, "tools", "fission180", "android", "app", "android", "res")
    for folder in {gui_icons, main_dir, wb_icons, nsis_icons, nsis_graphics}:
        os.makedirs(folder, exist_ok=True)

    written = []

    def save(image, path):
        image.save(path)
        written.append(path)

    for path, svg in (
        (os.path.join(gui_icons, "fission180app.svg"), app_mark.full()),
        (os.path.join(wb_icons, "fission180.svg"), app_mark.full()),
        (os.path.join(wb_icons, "fission180-small.svg"), app_mark.small()),
    ):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(svg)
        written.append(path)
    for size in PNG_SIZES:
        save(render_mark(size), os.path.join(gui_icons, "fission180-icon-%d.png" % size))
    save(render_splash(1), os.path.join(gui_icons, "fission180splash.png"))
    save(render_splash(2), os.path.join(gui_icons, "fission180splash_2x.png"))
    save(render_about(), os.path.join(gui_icons, "fission180about.png"))
    for path in (
        os.path.join(main_dir, "fission180.ico"),
        os.path.join(nsis_icons, "Fission180.ico"),
    ):
        write_ico(path)
        written.append(path)
    header = os.path.join(nsis_graphics, "fission180-header.bmp")
    banner = os.path.join(nsis_graphics, "fission180-banner.bmp")
    write_bmp(render_nsis_header(), header)
    plain = os.path.join(nsis_graphics, "fission180-banner-plain.bmp")
    write_bmp(render_nsis_banner(), banner)
    write_bmp(render_nsis_banner(words=False), plain)
    written += [header, banner, plain]
    for density, size in ANDROID_LAUNCHER_SIZES.items():
        folder = os.path.join(android_res, "mipmap-%s" % density)
        os.makedirs(folder, exist_ok=True)
        save(render_mark(size), os.path.join(folder, "ic_launcher.png"))

    for path in written:
        print("[Fission 180] wrote %s" % os.path.relpath(path, REPO if not args.out else args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
