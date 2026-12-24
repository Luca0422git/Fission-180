# SPDX-License-Identifier: LGPL-2.1-or-later
"""Texts drawn with a pen: Fission 180's own stroke font, for the canvas, the silkscreen and the Gerber files.

Every glyph below was drawn for Fission 180 (nothing is taken from another font). Only the *room* a character takes and
the lines' distance are those of KiCad's texts, measured on files it exported, so that a board's lettering stays in its place.

    strokes("R1", style, x, y, angle) -> [[(x, y), ...], ...]   chains of points in nm, y down; a dot is two equal points
    width_of("R1", style)             -> nm, the room it takes
    thickness(style)                  -> nm, the pen
    size_of(text, style)              -> (width, height) of the whole block

Markup, as KiCad has it: ~{RESET} a line over it, x_{2} lower and smaller, x^{2} higher and smaller, and the names KiCad
writes for characters that a net name may not hold ("{slash}" is /).

How a glyph is written: `x,y` a point, `hx,y` a quarter of an ellipse to there that leaves level, `vx,y` one that leaves
upright, `/` lifts the pen. Units: 21 to the height of a capital, y up from the line the letters stand on, x from the left
end of the ink; the ink stands in the middle of the glyph's room unless a third value moves it."""

import math
from functools import lru_cache

from .place import cos_sin

UNITS = 21.0  # to a capital's height

# character: "room; strokes" or "room; strokes; from the left"
_GLYPHS = {
    "A": "18; 0,0 7,21 14,0 / 2.3,7 11.7,7",
    "B": "21; 0,11 0,21 7,21 h11.7,16 v7,11 0,11 0,0 7.2,0 h12.7,5.5 v7,11",
    "C": "21; 13,17 v7.3,21 h0,13.5 0,7.5 v7.3,0 h13,4",
    "D": "21; 0,0 0,21 5,21 h13,13 13,8 v5,0 0,0",
    "E": "19; 10.5,21 0,21 0,0 10.5,0 / 0,11 8,11",
    "F": "18; 10,21 0,21 0,0 / 0,11 7.8,11; 4.6",
    "G": "21; 13,17 v7.3,21 h0,13.5 0,7.5 v7.3,0 h13,3.6 13,10 8,10",
    "H": "22; 0,0 0,21 / 12.4,0 12.4,21 / 0,11 12.4,11",
    "I": "10; 0,0 0,21",
    "J": "16; 8,21 8,5 v4,0 h0,4",
    "K": "21; 0,0 0,21 / 12,21 0,8 / 4,12.3 12.6,0",
    "L": "17; 0,21 0,0 9.6,0; 4.6",
    "M": "24; 0,0 0,21 7,6 14,21 14,0",
    "N": "22; 0,0 0,21 12.2,0 12.2,21",
    "O": "22; 6.6,21 h0,13.5 0,7.5 v6.6,0 h13.2,7.5 13.2,13.5 v6.6,21",
    "P": "21; 0,0 0,21 6.7,21 h12.2,15.5 v6.7,10 0,10",
    "Q": "22; 6.6,21 h0,13.5 0,7.5 v6.6,0 h13.2,7.5 13.2,13.5 v6.6,21 / 8.2,5 14.4,-2; 4.2",
    "R": "21; 0,0 0,21 6.5,21 h12,15.7 v6.5,10.4 0,10.4 / 6.2,10.4 12.6,0",
    "S": "20; 11.5,17.6 v6,21 h0.3,16 v5,11.4 7,10.2 h12,5.3 v6,0 h0,3.4",
    "T": "16; 0,21 13.6,21 / 6.8,21 6.8,0",
    "U": "22; 0,21 0,6.6 v6.1,0 h12.2,6.6 12.2,21",
    "V": "18; 0,21 7,0 14,21",
    "W": "24; 0,21 4.6,0 9.4,15 14.2,0 18.8,21",
    "X": "20; 0,21 13,0 / 13,21 0,0",
    "Y": "18; 0,21 7,10 14,21 / 7,10 7,0",
    "Z": "20; 0,21 12.6,21 0,0 12.6,0",
    "a": "19; 0.8,12 v5.4,14 h9.6,9.6 9.6,0 / 9.6,8 4.6,8 h0,4 v4.2,0 h9.6,4.6",
    "b": "19; 0,21 0,0 / 0,7 v5,14 h10,8 10,6 v5,0 h0,7",
    "c": "18; 9.2,11.6 v5,14 h0,8 0,6 v5,0 h9.2,2.4",
    "d": "19; 10,21 10,0 / 10,7 v5,14 h0,8 0,6 v5,0 h10,7",
    "e": "18; 0,7.3 9.8,7.3 9.8,9 v4.9,14 h0,8 0,6 v5,0 h9.2,2.2",
    "f": "12; 7.6,21 h3,17 3,0 / 0,14 7.2,14; 2",
    "g": "19; 10,14 10,-2 v5,-7 h0.6,-5 / 10,7 v5,14 h0,8 0,6 v5,0 h10,7",
    "h": "19; 0,21 0,0 / 0,8 v5.4,14 h9.8,9 9.8,0",
    "i": "10; 0,14 0,0 / 0,20 0,20",
    "j": "10; 3.6,14 3.6,-3 v0,-7 / 3.6,20 3.6,20; 1.4",
    "k": "17; 0,21 0,0 / 9,14 0,5 / 3.4,8.4 9.4,0; 4.4",
    "l": "11; 0,21 0,3 v3,0; 4.6",
    "m": "28; 0,14 0,0 / 0,9 v5,14 h9.2,10 9.2,0 / 9.2,9 v14.2,14 h18.4,10 18.4,0",
    "n": "19; 0,14 0,0 / 0,8 v5.4,14 h9.8,9 9.8,0",
    "o": "19; 5,14 h0,8 0,6 v5,0 h10,6 10,8 v5,14",
    "p": "19; 0,14 0,-7 / 0,7 v5,14 h10,8 10,6 v5,0 h0,7",
    "q": "19; 10,14 10,-7 / 10,7 v5,14 h0,8 0,6 v5,0 h10,7",
    "r": "13; 0,14 0,0 / 0,8 v5.4,14 7,13.7; 4.4",
    "s": "17; 8.7,12 v4.6,14 h0.3,10.6 v4,7.6 5,7 h9,3.6 v4.6,0 h0,2.2",
    "t": "12; 3,20 3,4 v6.6,0 7.8,0.3 / 0,14 7.4,14; 2",
    "u": "19; 0,14 0,5 v4.4,0 h9.8,6 / 9.8,14 9.8,0",
    "v": "16; 0,14 5.4,0 10.8,14",
    "w": "22; 0,14 4.1,0 8.4,11 12.7,0 16.8,14",
    "x": "17; 0,14 10,0 / 10,14 0,0",
    "y": "16; 0,14 5.4,0 / 10.8,14 5,-2.4 v0.4,-7",
    "z": "17; 0,14 9.6,14 0,0 9.6,0",
    "0": "20; 6,21 h0,13.5 0,7.5 v6,0 h12,7.5 12,13.5 v6,21",
    "1": "20; 0,17 5,21 5,0 / 0.4,0 9.6,0",
    "2": "20; 0,17.3 v6,21 h11.6,15.8 10.4,12 0,0 12,0",
    "3": "20; 0.6,21 11.4,21 5,13 6,13 h12,6.6 v5.8,0 h0,3.4",
    "4": "20; 9,0 9,21 0,6.4 13,6.4",
    "5": "20; 11,21 1.2,21 0.3,11.6 2.6,13 6,13.6 h12,6.9 v5.8,0 h0,3.4",
    "6": "20; 10.4,21 h0,7 v6,0 h12,6.6 v6,13 h0,7",
    "7": "20; 0,21 12,21 4,0",
    "8": "20; 6,11.5 h0.8,16.3 v6,21 h11.2,16.3 v6,11.5 h0,5.7 v6,0 h12,5.7 v6,11.5",
    "9": "20; 1.6,0 h12,14 v6,21 h0,14.4 v6,8 h12,14",
    " ": "16;",
    "!": "10; 0,21 0,7 / 0,0.6 0,0.6",
    '"': "16; 0,21 0,15.5 / 6,21 6,15.5",
    "#": "21; 3.4,0 6.4,21 / 9.4,0 12.4,21 / 0.6,14 15.4,14 / 0,7 14.8,7",
    "$": "20; 11.5,16.6 v6,19 h0.3,15 v5,11 7,10 h12,5.8 v6,2 h0,4.6 / 6,22.5 6,-1.5",
    "%": "24; 15,21 1.4,0 / 3,21 h0,18 v3,15 h6,18 v3,21 / 13.4,6 h10.4,3 v13.4,0 h16.4,3 v13.4,6",
    "&": "26; 16,0 4.3,14 v3.4,17.4 7,21 h10.4,17.5 9,13.8 3.2,9.4 0,5 v5.4,0 11,1.4 15.8,9",
    "'": "10; 0,21 0,15.5",
    "(": "14; 4.4,25 1.2,19 0,13 0,5 1.2,-1 4.4,-7; 5.2",
    ")": "14; 0,25 3.2,19 4.4,13 4.4,5 3.2,-1 0,-7; 4.4",
    "*": "16; 5,21 5,11 / 0.7,18.5 9.3,13.5 / 9.3,18.5 0.7,13.5",
    "+": "26; 0,8.5 16,8.5 / 8,16.5 8,0.5",
    ",": "10; 1.6,1 1.4,-1 0,-4",
    "-": "26; 0,8.5 16,8.5",
    ".": "10; 0,0.6 0,0.6",
    "/": "22; 0,-4 16,23",
    ":": "10; 0,12.6 0,12.6 / 0,0.6 0,0.6",
    ";": "10; 1.6,12.6 1.6,12.6 / 1.6,1 1.4,-1 0,-4",
    "<": "26; 15,15 0,8.5 15,2",
    "=": "26; 0,11.7 16,11.7 / 0,5.3 16,5.3",
    ">": "26; 0,15 15,8.5 0,2",
    "?": "18; 0,17.8 v5,21 h10,16.6 8.8,13.2 6,10.6 5,7 / 5,0.6 5,0.6",
    "@": "27; 14,11.2 v10.6,14 h6.4,9.6 v10,5.4 h14,8 / 14,14 14,7.4 v16.4,5.4 h20,10.4 v10.4,20 h0,8.4 v10.4,-3.4 16.4,-1.6",
    "[": "14; 5,25 0,25 0,-7 5,-7; 5",
    "\\": "14; 0,23 12.4,-4",
    "]": "14; 0,25 5,25 5,-7 0,-7; 4",
    "^": "12; 0,17.4 3.6,21.4 7.2,17.4",
    "_": "16; 0,-3.4 16,-3.4",
    "`": "8; 0,21.6 3.6,17.6",
    "{": "14; 5.6,25 h2.4,21.6 2.4,12 0,9 2.4,6 2.4,-3.6 v5.6,-7; 4.4",
    "|": "20; 0,25 0,-7",
    "}": "14; 0,25 h3.2,21.6 3.2,12 5.6,9 3.2,6 3.2,-3.6 v0,-7; 4",
    "~": "15; 0,7.6 v2.8,10.2 5.4,8.9 8.2,7.6 h11,10",
    "¡": "10; 0,-7 0,7 / 0,13.4 0,13.4",
    "¢": "18; 9.2,11.6 v5,14 h0,8 0,6 v5,0 h9.2,2.4 / 5,17.5 5,-3.5",
    "£": "19; 11,17.6 v7.4,21 h3.2,16 3.2,4 0,0 11.6,0 / 0.4,10.4 8.4,10.4",
    "¤": "21; 6.5,14 h1.5,9 v6.5,4 h11.5,9 v6.5,14 / 0,15.5 3,12.5 / 13,15.5 10,12.5 / 0,2.5 3,5.5 / 13,2.5 10,5.5",
    "¥": "24; 0,21 7,10 14,21 / 7,10 7,0 / 1,9.4 13,9.4 / 1,5.4 13,5.4",
    "¦": "10; 0,25 0,12 / 0,6 0,-7",
    "§": "18; 9.4,18.6 v5.2,21 h0.8,17.6 v4,14.6 7,13 h10,9.6 v7,6.4 / 3,13.6 h0,10.4 v3,7 6,5.6 h9.2,2.2 v5,-1.4 h0.6,1",
    "¨": "12; 0,20 0,20 / 6,20 6,20",
    "©": "36; 11,21 h0,10 v11,-1 h22,10 v11,21 / 15.6,13.4 v11.4,16 h6,11 6,9 v11.4,4 h15.6,6.6",
    "ª": "15; 0.4,20 v3.4,21 h6.4,18.2 6.4,13 / 6.4,17.4 3.2,17.4 h0,15.2 v3,13 h6.4,15.6",
    "«": "20; 5,13 0,7.5 5,2 / 11,13 6,7.5 11,2",
    "¬": "26; 0,11 15,11 15,5",
    "\xad": "0;",
    "®": "36; 11,21 h0,10 v11,-1 h22,10 v11,21 / 7.4,4.4 7.4,15.6 11.4,15.6 h15,12.8 v11.4,10 7.4,10 / 11.2,10 15.2,4.4",
    "¯": "12; 0,20 7,20",
    "°": "16; 3.6,21 h0,17.4 v3.6,13.8 h7.2,17.4 v3.6,21",
    "±": "26; 0,10.5 15,10.5 / 7.5,17.5 7.5,3.5 / 0,0 15,0",
    "²": "16; 0,19 v3.6,21 h7,18 6,15.6 0,9.4 7.6,9.4",
    "³": "16; 0.4,21 7,21 3.2,16.6 h7.4,13 v3.4,9.4 h0,11.2",
    "´": "8; 0,17.6 3.6,21.6",
    "µ": "22; 1.4,14 0,-7 / 0.7,3.4 v4.8,0 h10.6,6 / 10.8,14 10.6,2.6 v12.8,0",
    "¶": "23; 14,-5 14,21 5.6,21 h0,15.6 v5.6,10.2 9,10.2 / 9,21 9,-5",
    "·": "16; 0,9.6 0,9.6",
    "¸": "10; 2.4,0 1.6,-2 v4.2,-4.4 v2,-6.8 0,-6.2",
    "¹": "16; 0,18.6 3.2,21 3.2,9.4 / 0,9.4 6.4,9.4",
    "º": "14; 3.4,21 h0,17 v3.4,13 h6.8,17 v3.4,21",
    "»": "20; 0,13 5,7.5 0,2 / 6,13 11,7.5 6,2",
    "¼": "22; 0,19 2.6,21 2.6,11.4 / 16.4,21 3,0 / 15,0 15,9.6 10.4,3 17,3",
    "½": "22; 0,19 2.6,21 2.6,11.4 / 15.4,21 2,0 / 11,7.8 v14,9.6 h17,7 16.4,5 11,0 17.4,0",
    "¾": "22; 0.2,21 5.4,21 2.6,17.4 h5.8,14.4 v2.6,11.4 h0,13 / 17,21 4,0 / 15.6,0 15.6,9.6 11,3 17.6,3",
    "¿": "18; 10,-3.6 v5,-7 h0,-2.6 1.2,0.8 4,3.4 5,7 / 5,13.4 5,13.4",
    "Æ": "26; 0,0 8.4,21 18.4,21 / 8.8,21 8.8,0 18.4,0 / 8.8,11 16.4,11 / 2.8,7 8.8,7",
    "Ð": "21; 2,0 2,21 7,21 h15,13 15,8 v7,0 2,0 / 0,11 8,11; 2.4",
    "×": "26; 0,14.5 12,2.5 / 12,14.5 0,2.5",
    "Ø": "22; 6.6,21 h0,13.5 0,7.5 v6.6,0 h13.2,7.5 13.2,13.5 v6.6,21 / 0.4,-1.4 12.8,22.4",
    "Þ": "21; 0,0 0,21 / 0,16.6 6.7,16.6 h12.2,11 v6.7,5.4 0,5.4",
    "ß": "23; 0,0 0,16 v5.4,21 h10.4,16.4 9,13 6.4,10.8 9.4,8.2 h12.6,4 v8.2,0 5,0.8",
    "æ": "28; 0.6,12.2 v5,14 h9.2,9.6 9.2,4.4 v4,0 h0,4 v4.6,7.6 18.6,7.6 18.6,9 v14,14 h9.2,9 / 9.2,5 v14,0 h18,2.2",
    "ð": "19; 1,18.4 8,21.6 / 2,21 6,20 v10,10 10,6 v5,0 h0,6 v5,12.6 h10,7",
    "÷": "26; 0,8.5 15,8.5 / 7.5,14.6 7.5,14.6 / 7.5,2.4 7.5,2.4",
    "ø": "19; 5,14 h0,8 0,6 v5,0 h10,6 10,8 v5,14 / 0.2,-1 9.8,15",
    "þ": "19; 0,21 0,-7 / 0,7 v5,14 h10,8 10,6 v5,0 h0,7",
    "ı": "10; 0,14 0,0",
    "Ł": "17; 2,21 2,0 11.6,0 / 0,8 8,13; 2.6",
    "ł": "11; 2.4,21 2.4,3 v5.4,0 / 0,9 5,12; 2.2",
    # Greek: the letters that look like Latin ones are in _SAME
    "Γ": "18; 0,0 0,21 10.4,21; 4.6",
    "Δ": "18; 0,0 7.4,21 14.8,0 0,0",
    "Θ": "24; 7,21 h0,13.5 0,7.5 v7,0 h14,7.5 14,13.5 v7,21 / 4,10.6 10,10.6",
    "Λ": "18; 0,0 7,21 14,0",
    "Ξ": "19; 0,21 11,21 / 2,11 9,11 / 0,0 11,0",
    "Π": "22; 0,0 0,21 12.4,21 12.4,0",
    "Σ": "19; 11.4,21 0,21 7,10.8 0,0 11.4,0",
    "Φ": "22; 7.4,21 7.4,0 / 7.4,17 h0,10.5 v7.4,4 h14.8,10.5 v7.4,17",
    "Ψ": "22; 0,20 0,13 v7,6.6 h14,13 14,20 / 7,21 7,0",
    "Ω": "24; 0,0 5.2,0 5.2,3 2,6.4 0,11.4 0,13.4 v7.6,21 h15.2,13.4 15.2,11.4 13.2,6.4 10,3 10,0 15.2,0",
    "α": "21; 11.4,14 9.2,4.6 v5,0 h0,6 0,8 v5,14 h9,8.4 v13,0",
    "β": "19; 0,-7 0,16 v5,21 h9.4,16.4 v5.4,11.8 3.6,11.8 / 5.4,11.8 h10,6 v5,0 h0,4.6",
    "γ": "16; 0,12.6 v2.6,14 5.4,2 5.4,-7 / 11,14 5.4,2",
    "δ": "19; 9,20 v5,21 h1.8,17.6 3,15 7.6,11.6 h10,6.4 v5,0 h0,6.4 v5,12.6",
    "ε": "17; 9,12.2 v4.6,14 h0.8,10.6 v4.4,7.4 6.6,7.4 / 4.4,7.4 h0,3.8 v4.6,0 h9.2,2.4",
    "ζ": "18; 1,21 9.4,21 4.4,16 1.4,11 0,6 0,4.6 v5,0 h9,-3.4 v5.6,-7",
    "η": "19; 0,14 0,0 / 0,8 v5.4,14 h9.8,9 9.8,-7",
    "θ": "19; 5,21 h0,13 0,8 v5,0 h10,8 10,13 v5,21 / 0,10.6 10,10.6",
    "ι": "11; 0,14 0,3 v3,0; 4.6",
    "κ": "17; 0,14 0,0 / 9,14 0,5.4 / 3.2,8.4 9.4,0; 4.4",
    "λ": "16; 0,21 v2.8,18 10.6,0 / 5.2,11.6 0,0",
    "ν": "17; 0,14 5.2,0 8.8,8 9.8,14",
    "ξ": "18; 8.6,21 h1.4,17.4 v5,14 7,14 / 5,14 h0,6 v5,0 h9,-3.4 v5.6,-7",
    "π": "23; 0,14 15.4,14 / 4,14 v3,0 / 11.4,14 11.4,3 v14.4,0",
    "ρ": "20; 0,-7 0,7 v5.2,14 h10.4,8 10.4,6 v5.2,0 h0,5",
    "σ": "20; 13,14 5.2,14 h0,8 0,6 v5.2,0 h10.4,6 10.4,8 v7,14",
    "ς": "18; 9.2,12 v5,14 h0,8 v5,1 h9,-3 v5.6,-7",
    "τ": "20; 0,14 11.6,14 / 5.8,14 5.8,3 v9,0",
    "υ": "19; 0,14 0,5.6 v5,0 h10,7 v8.6,14",
    "φ": "22; 4,14 h0,7 v7,0 h14,7 v10.4,14 h7,10 7,-7",
    "χ": "17; 0,14 v2.6,12.6 8.4,-5.6 v11,-7 / 10.4,14 0.4,-7",
    "ψ": "22; 0,14 0,6 v7,0 h14,6 14,14 / 7,18 7,-7",
    "ω": "22; 2.6,14 h0,6 v4,0 h7.4,5 7.4,9 / 7.4,5 v10.8,0 h14.8,6 v12.2,14",
    "Б": "21; 10.6,21 0,21 0,0 7.2,0 h12,5.8 v7.2,12 0,12",
    "Г": "18; 0,0 0,21 10.6,21; 5",
    "Д": "24; 0,-5 0,0 17.6,0 17.6,-5 / 2,0 h5,7 5.6,21 14.8,21 14.8,0; 3",
    "Ж": "32; 12,0 12,21 / 0.4,21 8,11 12,11 / 23.6,21 16,11 12,11 / 8,11 0,0 / 16,11 24,0",
    "З": "20; 0,17.6 v5.6,21 h11.4,16 v5.6,11.4 3.8,11.4 / 5.6,11.4 h12,5.6 v5.4,0 h0,3.4",
    "И": "22; 0,21 0,0 12.2,21 12.2,0",
    "Л": "22; 0,0 h4,6 4.8,21 14.4,21 14.4,0; 2.4",
    "П": "22; 0,0 0,21 12.2,21 12.2,0",
    "У": "20; 0,21 6.8,7 / 13.8,21 7.6,3.6 v4.2,0 1.6,0; 4",
    "Ф": "22; 8,21 8,0 / 8,18 h0,11.6 0,10 v8,3.4 h16,10 16,11.6 v8,18",
    "Ц": "22; 0,21 0,0 14,0 14,-5 / 11.8,21 11.8,0; 5",
    "Ч": "20; 0,21 0,13.6 v5,9 11,9 / 11,21 11,0",
    "Ш": "30; 0,21 0,0 20,0 20,21 / 10,21 10,0",
    "Щ": "30; 0,21 0,0 22,0 22,-5 / 10,21 10,0 / 20,21 20,0; 5",
    "Ъ": "23; 0,21 5.4,21 5.4,0 11.8,0 h16.8,5.8 v11.8,12 5.4,12; 2.4",
    "Ы": "29; 0,21 0,0 6,0 h11,5.8 v6,12 0,12 / 19,21 19,0",
    "Ь": "21; 0,21 0,0 7.2,0 h12,5.8 v7.2,12 0,12",
    "Э": "21; 0,17 v5.7,21 h13,13.5 13,7.5 v5.7,0 h0,4 / 13,11 4.6,11",
    "Ю": "30; 0,21 0,0 / 0,11 7,11 / 14,21 h7,13.5 7,7.5 v14,0 h21,7.5 21,13.5 v14,21",
    "Я": "21; 12.6,0 12.6,21 5.8,21 h0.4,15.7 v5.8,10.4 12.6,10.4 / 6,10.4 0,0",
    "Є": "21; 13,17 v7.3,21 h0,13.5 0,7.5 v7.3,0 h13,4 / 0,11 8.4,11",
    "Ґ": "18; 0,0 0,21 10.6,21 10.6,25; 5",
    "б": "19; 10,21.6 v8,19.6 4.6,18.4 h0,10 0,6 v5.2,0 h10.6,6 10.6,7 v5.2,13 h0,8",
    "в": "18; 0,0 0,14 5,14 h8.6,10.8 v5,7.6 0,7.6 / 5,7.6 h9.2,3.8 v5,0 0,0",
    "г": "15; 0,0 0,14 8,14; 5",
    "д": "19; 0,-4 0,0 11.4,0 11.4,-4 / 1.4,0 h3.4,5 3.8,14 9.6,14 9.6,0; 4",
    "ж": "24; 8,0 8,14 / 0.4,14 5.2,7.4 8,7.4 / 15.6,14 10.8,7.4 8,7.4 / 5.2,7.4 0,0 / 10.8,7.4 16,0",
    "з": "16; 0,11.8 v4.2,14 h8.4,10.8 v4.2,7.6 3,7.6 / 4.2,7.6 h9,3.8 v4.2,0 h0,2.4; 3",
    "и": "20; 0,14 0,0 10,14 10,0",
    "к": "17; 0,14 0,0 / 8.4,14 0,5.6 / 3,8.4 8.8,0; 4.6",
    "л": "18; 0,0 h3,4 3.6,14 10,14 10,0; 3",
    "м": "22; 0,0 0,14 6,3.4 12,14 12,0",
    "н": "19; 0,14 0,0 / 9.6,14 9.6,0 / 0,7.4 9.6,7.4",
    "п": "19; 0,0 0,14 9.6,14 9.6,0",
    "т": "14; 0,14 10,14 / 5,14 5,0",
    "ф": "22; 7.2,21 7.2,-7 / 7.2,14 h0,8 0,6 v7.2,0 h14.4,6 14.4,8 v7.2,14",
    "ц": "19; 0,14 0,0 11,0 11,-4.4 / 9.4,14 9.4,0; 5",
    "ч": "18; 0,14 0,9.4 v3.8,6 8.6,6 / 8.6,14 8.6,0; 4",
    "ш": "24; 0,14 0,0 14.4,0 14.4,14 / 7.2,14 7.2,0",
    "щ": "24; 0,14 0,0 16,0 16,-4.4 / 7.2,14 7.2,0 / 14.4,14 14.4,0; 5",
    "ъ": "18; 0,14 4,14 4,0 8.4,0 h12.2,4 v8.4,8 4,8; 2.2",
    "ы": "24; 0,14 0,0 4.4,0 h8.4,4 v4.4,8 0,8 / 14.4,14 14.4,0",
    "ь": "17; 0,14 0,0 4.8,0 h8.8,4 v4.8,8 0,8; 4.6",
    "э": "18; 0,11.6 v4.2,14 h9.4,8 9.4,6 v4.2,0 h0,2.4 / 9.4,7.4 3.4,7.4",
    "ю": "26; 0,14 0,0 / 0,7.4 6,7.4 / 11.4,14 h6,8 6,6 v11.4,0 h16.8,6 16.8,8 v11.4,14",
    "я": "18; 9,0 9,14 4.6,14 h0.6,10.4 v4.6,6.8 9,6.8 / 4.6,6.8 0,0",
    "є": "18; 9.2,11.6 v5,14 h0,8 0,6 v5,0 h9.2,2.4 / 0,7.4 6,7.4",
    "ґ": "15; 0,0 0,14 8,14 8,17.4; 5",
    "№": "24; 0,0 0,21 7.6,0 7.6,21 / 12.6,16 h10.6,13 v12.6,10 h14.6,13 v12.6,16 / 10.6,7 14.6,7",
    "–": "12; 0,8.5 11,8.5",
    "—": "24; 0,8.5 23,8.5",
    "‘": "10; 1.6,15.4 0,18 0.4,21",
    "’": "10; 1.6,21 1.4,18.4 0,15.8",
    "“": "16; 1.6,15.4 0,18 0.4,21 / 7,15.4 5.4,18 5.8,21",
    "”": "16; 1.6,21 1.4,18.4 0,15.8 / 7,21 6.8,18.4 5.4,15.8",
    "‚": "10; 1.6,1 1.4,-1 0,-4",
    "„": "16; 1.6,1 1.4,-1 0,-4 / 7,1 6.8,-1 5.4,-4",
    "•": "26; 2.4,11 h0,8.6 v2.4,6.2 h4.8,8.6 v2.4,11 / 1.2,8.6 3.6,8.6 / 2.4,9.8 2.4,7.4",
    "…": "30; 0,0.6 0,0.6 / 10,0.6 10,0.6 / 20,0.6 20,0.6",
    "€": "21; 13.6,17.6 v9,21 h2.6,12.6 2.6,8.4 v9,0 h13.6,3.4 / 0,12.6 10,12.6 / 0,8.4 9,8.4",
    "™": "24; 0,21 7,21 / 3.5,21 3.5,11 / 10,11 10,21 14,14 18,21 18,11",
    "←": "26; 18,8.5 0,8.5 / 5,13.5 0,8.5 5,3.5",
    "→": "26; 0,8.5 18,8.5 / 13,13.5 18,8.5 13,3.5",
    "↑": "26; 5,0 5,18 / 0,13 5,18 10,13",
    "↓": "26; 5,18 5,0 / 0,5 5,0 10,5",
    "↔": "26; 0,8.5 20,8.5 / 5,13.5 0,8.5 5,3.5 / 15,13.5 20,8.5 15,3.5",
    "≤": "26; 15,17 0,11 15,5 / 0,0 15,0",
    "≥": "26; 0,17 15,11 0,5 / 0,0 15,0",
    "≠": "26; 0,11.7 15,11.7 / 0,5.3 15,5.3 / 11.5,16.5 3.5,0.5",
    "≈": "26; 0,10.6 v3.4,13.2 7,11.9 10.6,10.6 h14,13.2 / 0,4.2 v3.4,6.8 7,5.5 10.6,4.2 h14,6.8",
    "∞": "26; 9,8.5 v4.4,12.5 h0,8.5 v4.4,4.5 h9,8.5 v13.6,12.5 h18,8.5 v13.6,4.5 h9,8.5",
    "√": "25; 0,9 3,10.6 7,0 13,23 21,23",
    "∅": "29; 9,18 h0,9 v9,0 h18,9 v9,18 / 1,1 17,17",
    "∆": "18; 0,0 7.4,21 14.8,0 0,0",
    "\ufffd": "20; 0,0 0,21 12,21 12,0 0,0 / 3.4,15.6 v6,17.6 h8.8,14.6 6,11 6,8.6 / 6,4.4 6,4.4",  # not in this font
}

_SAME = {
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P",
    "Τ": "T", "Υ": "Y", "Χ": "X", "ο": "o", "μ": "µ", "\u2126": "Ω", "\u212a": "K", "\u00a0": " ", "\u2009": " ",
    "\u2212": "-", "\u2010": "-", "\u2011": "-", "ϕ": "φ", "⌀": "∅",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X",
    "І": "I", "Ѕ": "S", "Ј": "J", "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i",
    "ѕ": "s", "ј": "j",
}  # fmt: skip

# marks over (and under) a letter, their middle at x = 0, their foot at y = 0
_MARKS = {
    "grave": "-2,3.6 1.4,0",
    "acute": "-1.4,0 2,3.6",
    "circumflex": "-3.4,0 0,3.6 3.4,0",
    "caron": "-3.4,3.6 0,0 3.4,3.6",
    "tilde": "-4,0.8 v-2,2.6 0,1.7 2,0.8 h4,2.8",
    "diaeresis": "-3,1.6 -3,1.6 / 3,1.6 3,1.6",
    "ring": "0,4.4 h-2.2,2.2 v0,0 h2.2,2.2 v0,4.4",
    "macron": "-3.4,1.6 3.4,1.6",
    "breve": "-3.2,3.4 v0,0.4 h3.2,3.4",
    "dot": "0,1.6 0,1.6",
    "double": "-3,0 -0.4,3.6 / 0.8,0 3.4,3.6",
}
_UNDER = {"cedilla": "0.6,0 0,-2 v2.4,-4.4 v0.4,-6.8 -1.6,-6.2", "ogonek": "2,0 v0,-3.4 v2,-5.6 3.4,-5"}

_COMPOSED = {
    "grave": "ÀA ÈE ÌI ÒO ÙU àa èe ìı òo ùu",
    "acute": "ÁA ÉE ÍI ÓO ÚU ÝY áa ée íı óo úu ýy ĆC ćc ŃN ńn ŚS śs ŹZ źz ΆΑ έε ήη ίι όο ύυ ώω άα",
    "circumflex": "ÂA ÊE ÎI ÔO ÛU âa êe îı ôo ûu",
    "caron": "ČC čc ŠS šs ŽZ žz ĚE ěe ŘR řr ŇN ňn",
    "tilde": "ÃA ÑN ÕO ãa ñn õo",
    "diaeresis": "ÄA ËE ÏI ÖO ÜU äa ëe ïı öo üu ÿy ŸY ЁE ёe ЇI їı",
    "ring": "ÅA åa ŮU ůu",
    "macron": "ĀA āa ĒE ēe ĪI īı ŌO ōo ŪU ūu",
    "breve": "ĂA ăa ĞG ğg ЙИ йи",
    "dot": "ĖE ėe ŻZ żz İI",
    "double": "ŐO őo ŰU űu",
    "cedilla": "ÇC çc ŞS şs",
    "ogonek": "ĄA ąa ĘE ęe",
}

# KiCad writes these for characters that would mean something else in a name
_NAMED = {
    "slash": "/", "backslash": "\\", "dblquote": '"', "quote": "'", "lt": "<", "gt": ">", "colon": ":", "tab": " ",
    "return": "\n", "brace": "{", "space": " ", "bar": "|",
}  # fmt: skip

LINE = 1.61  # from line to line, in letter heights
_BASE = 0.4625  # the first line's foot below the text's place when it is centred; the pen lifts it a little


def _quarter(now, to, upright):
    """The points after `now` on a quarter ellipse to `to`."""
    (x0, y0), (x1, y1) = now, to
    steps = 3 if abs(x1 - x0) + abs(y1 - y0) < 6 else 5
    out = []
    for i in range(1, steps + 1):
        a = math.pi / 2 * i / steps
        s, c = (1.0, 0.0) if i == steps else (math.sin(a), 1 - math.cos(a))
        if i == steps:
            c = 1.0
        out.append((x0 + (x1 - x0) * (c if upright else s), y0 + (y1 - y0) * (s if upright else c)))
    return out


def _chains(text):
    chains = []
    for piece in text.split("/"):
        chain = []
        for word in piece.split():
            curve = word[0] if word[0] in "hv" else ""
            x, y = word[len(curve):].split(",")
            to = (float(x), float(y))
            if curve:
                chain += _quarter(chain[-1], to, curve == "v")
            else:
                chain.append(to)
        if chain:
            chains.append(chain)
    return chains


@lru_cache(maxsize=None)
def glyph(char):
    """(room, chains) in the font's units; a character the font does not have is the box with a question mark."""
    char = _SAME.get(char, char)
    if char in _GLYPHS:
        parts = (_GLYPHS[char] + ";;").split(";")
        room, chains = float(parts[0]), _chains(parts[1])
        if not chains:
            return room, ()
        left = min(x for chain in chains for x, _y in chain)
        right = max(x for chain in chains for x, _y in chain)
        start = float(parts[2]) - left if parts[2].strip() else (room - right - left) / 2
        return room, tuple(tuple((x + start, y) for x, y in chain) for chain in chains)
    for mark, pairs in _COMPOSED.items():
        for pair in pairs.split():
            if pair[0] == char:
                return _compose(pair[1], mark)
    if char < " ":
        return 0.0, ()
    return glyph("\ufffd")


def _compose(base, mark):
    room, chains = glyph(base)
    if base == "ı" and mark in ("circumflex", "diaeresis", "macron"):  # (the mark is wider than the letter)
        room, chains = room + 2, tuple(tuple((x + 1, y) for x, y in chain) for chain in chains)
    xs = [x for chain in chains for x, _y in chain]
    middle = (min(xs) + max(xs)) / 2
    if mark in _UNDER:
        added, foot = _chains(_UNDER[mark]), 0.0
    else:
        added = _chains(_MARKS[mark])
        foot = 23.0 if max(y for chain in chains for _x, y in chain) > 15 else 16.6
    return room, chains + tuple(tuple((x + middle, y + foot) for x, y in chain) for chain in added)


def has(char):
    """Whether the font has a drawing of its own for the character."""
    return char == "\ufffd" or glyph(char) != glyph("\ufffd")


# ------------------------------------------------------------------------------------------------------ markup
def runs(text):
    """One line of text as [(characters, level, bar)]: level 0, 1 (raised) or -1 (lowered); bar: the number of the line
    over it, 0 for none (two that touch are two lines)."""
    out, count = [], [0]

    def walk(pos, level, bar, inside):
        plain = []

        def flush():
            if plain:
                out.append(("".join(plain), level, bar))
                del plain[:]

        while pos < len(text):
            char = text[pos]
            if char in "~_^" and text[pos + 1 : pos + 2] == "{" and _closed(text, pos + 1):
                flush()
                if char == "~":
                    count[0] += 1
                pos = walk(
                    pos + 2,
                    {"_": -1, "^": 1}.get(char, level) if level == 0 else level,
                    count[0] if char == "~" and not bar else bar,
                    True,
                )
                continue
            if char == "{":
                end = text.find("}", pos)
                if end > 0 and text[pos + 1 : end] in _NAMED:
                    plain.append(_NAMED[text[pos + 1 : end]])
                    pos = end + 1
                    continue
            if char == "}" and inside:
                flush()
                return pos + 1
            plain.append(char)
            pos += 1
        flush()
        return pos

    walk(0, 0, 0, False)
    return out


def _closed(text, pos):
    deep = 0
    for char in text[pos:]:
        deep += (char == "{") - (char == "}")
        if deep == 0:
            return True
    return False


def shown(text):
    """The text without its markup: what a person reads."""
    return "\n".join("".join(chars for chars, _level, _bar in runs(line)) for line in text.split("\n"))


SMALL = 0.8  # raised and lowered characters


def _line(text):
    """(room, [(chain in letter heights, y up from the foot)])"""
    x, chains, bars = 0.0, [], {}
    for chars, level, bar in runs(text):
        scale = SMALL if level else 1.0
        lift = {0: 0.0, 1: 0.29, -1: -0.11}[level]
        start = x
        for char in chars:
            room, drawn = glyph(char)
            for chain in drawn:
                chains.append([(x + px * scale / UNITS, lift + py * scale / UNITS) for px, py in chain])
            x += room * scale / UNITS
        if bar:
            first, _last, high = bars.get(bar, (start, x, 0.0))
            bars[bar] = (first, x, max(high, lift + 1.28 * scale if level else 1.28))
    for first, last, high in bars.values():
        if last - first > 0.2:
            chains.append([(first + 0.1, high), (last - 0.1, high)])
    return x, chains


# ------------------------------------------------------------------------------------------------------ the text
def thickness(style):
    """The pen's width in nm: the style's own, else 1/8 of the letters (bold 1/5); never above 1/4 of them."""
    small = min(style.height, style.width or style.height)
    if style.thickness > 0:
        return min(style.thickness, small // 4) if small > 0 else style.thickness
    return int(round(small / (5.0 if style.bold else 8.0)))


def text_lines(text):
    """The text's lines: a line end at the very end begins no new one, as in KiCad."""
    return text.removesuffix("\n").split("\n")


@lru_cache(maxsize=4096)
def _block(text, height, width, pen, italic, justify, vertical, spacing):
    """(chains in nm around the text's place, y down, not mirrored; the block's width; its height)"""
    lines = [_line(line) for line in text_lines(text)]
    pitch = LINE * height * spacing
    margin = 0.66 * pen  # KiCad leaves this beside a text
    # the first line's foot
    foot = _BASE * height - 0.05 * pen - pitch * (len(lines) - 1) / 2
    if vertical == "top":
        foot = 1.0475 * height - 0.05 * pen
    elif vertical == "bottom":
        foot = -0.1225 * height - 0.05 * pen - pitch * (len(lines) - 1)
    out, widest = [], 0.0
    for room, chains in lines:
        room *= width
        widest = max(widest, room)
        left = margin if justify == "left" else -margin - room if justify == "right" else -room / 2
        for chain in chains:
            points = []
            for x, y in chain:
                slant = (y * height - height / UNITS) / 8 if italic else 0.0
                points.append((left + x * width + slant, foot - y * height))
            out.append(points)
        foot += pitch
    return out, widest, height * 1.17 + pitch * (len(lines) - 1)


def _of(text, style):
    return _block(
        text, style.height, style.width or style.height, thickness(style), style.italic, style.justify, style.vertical,
        style.line_spacing or 1.0,
    )  # fmt: skip


def strokes(text, style, x=0, y=0, angle=0, mirror=None):
    """The chains of points (nm, whole, y down) of `text` at (x, y), turned by `angle`. `mirror`: read from the back
    (None: as the style says). A text without a height has none."""
    if style.height <= 0:
        return []
    chains, _width, _height = _of(text, style)
    flip = -1 if (style.mirror if mirror is None else mirror) else 1
    c, s = cos_sin(angle)
    floor = math.floor
    out = []
    for chain in chains:
        points = []
        for px, py in chain:
            px *= flip
            points.append((int(floor(px * c + py * s + x + 0.5)), int(floor(-px * s + py * c + y + 0.5))))
        out.append(points)
    return out


def width_of(text, style):
    """The room the text takes across, in nm (the widest line's)."""
    return int(round(_of(text, style)[1]))


def size_of(text, style):
    """(width, height) in nm of the whole block of text, turned not at all."""
    _chains_, width, height = _of(text, style)
    return int(round(width)), int(round(height))


def corners(text, style, x=0, y=0, angle=0, mirror=None):
    """The 4 corners of the block's box on the sheet or board: for picking and for a frame around the text."""
    chains, width, height = _of(text, style)
    flip = -1 if (style.mirror if mirror is None else mirror) else 1
    margin = 0.66 * thickness(style)
    left = margin if style.justify == "left" else -margin - width if style.justify == "right" else -width / 2
    top = 0.0 if style.vertical == "top" else -height if style.vertical == "bottom" else -height / 2
    c, s = cos_sin(angle)
    out = []
    for px, py in ((left, top), (left + width, top), (left + width, top + height), (left, top + height)):
        px *= flip
        out.append((int(round(px * c + py * s + x)), int(round(-px * s + py * c + y))))
    return out
