# SPDX-License-Identifier: LGPL-2.1-or-later
"""The colors that an SVG can name (CSS Color Module Level 3), as "#rrggbb". Pure logic."""

import colorsys
import re
from ..i18n import tr

# no-tr: begin
_NAMES = """
aliceblue f0f8ff antiquewhite faebd7 aqua 00ffff aquamarine 7fffd4 azure f0ffff beige f5f5dc bisque ffe4c4 black 000000
blanchedalmond ffebcd blue 0000ff blueviolet 8a2be2 brown a52a2a burlywood deb887 cadetblue 5f9ea0 chartreuse 7fff00
chocolate d2691e coral ff7f50 cornflowerblue 6495ed cornsilk fff8dc crimson dc143c cyan 00ffff darkblue 00008b
darkcyan 008b8b darkgoldenrod b8860b darkgray a9a9a9 darkgreen 006400 darkgrey a9a9a9 darkkhaki bdb76b
darkmagenta 8b008b darkolivegreen 556b2f darkorange ff8c00 darkorchid 9932cc darkred 8b0000 darksalmon e9967a
darkseagreen 8fbc8f darkslateblue 483d8b darkslategray 2f4f4f darkslategrey 2f4f4f darkturquoise 00ced1
darkviolet 9400d3 deeppink ff1493 deepskyblue 00bfff dimgray 696969 dimgrey 696969 dodgerblue 1e90ff
firebrick b22222 floralwhite fffaf0 forestgreen 228b22 fuchsia ff00ff gainsboro dcdcdc ghostwhite f8f8ff gold ffd700
goldenrod daa520 gray 808080 green 008000 greenyellow adff2f grey 808080 honeydew f0fff0 hotpink ff69b4
indianred cd5c5c indigo 4b0082 ivory fffff0 khaki f0e68c lavender e6e6fa lavenderblush fff0f5 lawngreen 7cfc00
lemonchiffon fffacd lightblue add8e6 lightcoral f08080 lightcyan e0ffff lightgoldenrodyellow fafad2 lightgray d3d3d3
lightgreen 90ee90 lightgrey d3d3d3 lightpink ffb6c1 lightsalmon ffa07a lightseagreen 20b2aa lightskyblue 87cefa
lightslategray 778899 lightslategrey 778899 lightsteelblue b0c4de lightyellow ffffe0 lime 00ff00 limegreen 32cd32
linen faf0e6 magenta ff00ff maroon 800000 mediumaquamarine 66cdaa mediumblue 0000cd mediumorchid ba55d3
mediumpurple 9370db mediumseagreen 3cb371 mediumslateblue 7b68ee mediumspringgreen 00fa9a mediumturquoise 48d1cc
mediumvioletred c71585 midnightblue 191970 mintcream f5fffa mistyrose ffe4e1 moccasin ffe4b5 navajowhite ffdead
navy 000080 oldlace fdf5e6 olive 808000 olivedrab 6b8e23 orange ffa500 orangered ff4500 orchid da70d6
palegoldenrod eee8aa palegreen 98fb98 paleturquoise afeeee palevioletred db7093 papayawhip ffefd5 peachpuff ffdab9
peru cd853f pink ffc0cb plum dda0dd powderblue b0e0e6 purple 800080 rebeccapurple 663399 red ff0000 rosybrown bc8f8f
royalblue 4169e1 saddlebrown 8b4513 salmon fa8072 sandybrown f4a460 seagreen 2e8b57 seashell fff5ee sienna a0522d
silver c0c0c0 skyblue 87ceeb slateblue 6a5acd slategray 708090 slategrey 708090 snow fffafa springgreen 00ff7f
steelblue 4682b4 tan d2b48c teal 008080 thistle d8bfd8 tomato ff6347 turquoise 40e0d0 violet ee82ee wheat f5deb3
white ffffff whitesmoke f5f5f5 yellow ffff00 yellowgreen 9acd32
""".split()
# no-tr: end
NAMES = {name: "#" + value for name, value in zip(_NAMES[::2], _NAMES[1::2])}
WHITE = "#ffffff"
MIXED = tr("a gradient or a pattern")

_HEX = re.compile(r"#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})$")
_CALL = re.compile(r"(rgb|rgba|hsl|hsla)\(([^()]*)\)$")


def color(text):
    """(its color as "#rrggbb", how much of it shows: 0 to 1) of what an SVG says; (None, 0.0) of "none". A color said in
    a way that is not known here keeps the words that say it."""
    said = (text or "").strip().lower()
    if said in ("", "none", "transparent"):
        return None, 0.0
    if said.startswith("url("):
        return MIXED, 1.0
    if said in NAMES:
        return NAMES[said], 1.0
    found = _HEX.match(said)
    if found:
        digits = found.group(1)
        if len(digits) < 6:
            digits = "".join(c + c for c in digits)
        return "#" + digits[:6], int(digits[6:] or "ff", 16) / 255.0
    found = _CALL.match(said)
    parts = [p for p in re.split(r"[\s,/]+", found.group(2).strip())] if found else []
    try:
        if len(parts) in (3, 4):
            seen = _share(parts[3], 1.0) if len(parts) == 4 else 1.0
            if found.group(1).startswith("rgb"):
                three = [_share(p, 255.0) for p in parts[:3]]
            else:
                turn, full, light = float(parts[0].replace("deg", "")) / 360.0, _share(parts[1], 1.0), _share(parts[2], 1.0)
                three = colorsys.hls_to_rgb(turn % 1.0, light, full)
            return "#" + "".join("%02x" % int(v * 255.0 + 0.5) for v in three), seen
    except ValueError:
        pass
    return said, 1.0


def _share(text, whole):
    value = float(text[:-1]) / 100.0 if text.endswith("%") else float(text) / whole
    return min(max(value, 0.0), 1.0)
