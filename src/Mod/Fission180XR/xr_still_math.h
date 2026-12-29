// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR: the maths of the kept picture (xr_still.h): from the last picture of an eye and
// how far away each of its pixels was, a surface in the room that can be looked at from elsewhere.
// No OpenGL, no OpenXR, no Coin: unit tested in tests/test_xr_still.cpp.
//
// "q" is 1 / distance along the eye's view direction (1/m): 0 is infinitely far. A flat surface's q
// is linear across the picture, so a cell whose four corners are right is right all over; and how many
// pixels something is out of place after a head move of t metres is its error in q times t times the
// pixels per unit of tangent (about 800 on a Quest).

#pragma once

#include "xr_math.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace Fission180XR
{
namespace Still
{

// VR's room is drawn in three parts of the depth buffer (Python's: vr_room_core.UI_DEPTH and
// vr_scene_core.ON_TOP_RANGE; Fission180Tests/unit/test_vr_keep_moving.py holds them together): VR's
// own panels and controllers in front of everything, then the handles drawn on top, then the design,
// which has the whole of it (nearer than 8 cm it would be read as a handle: a few centimetres off).
constexpr double UiEnd = 0.5;
constexpr double OnTopEnd = 0.75;
enum Band { BandUi = 0, BandOnTop = 1, BandDesign = 2 };

constexpr int CellPx = 8;             // a cell of the surface: so many pixels wide and high
constexpr double SplitQ = 0.02;       // 1/m: a cell bent more than this holds two things, one behind the other
constexpr uint32_t Fixed24 = 16777215;
constexpr float RimWide = 0.35f;      // so much of the picture's width is carried on past each edge

// What an eye sees: the tangents of its edges.
struct Fov
{
    double left = -1, right = 1, down = -1, up = 1;
};

// One cell as the graphics chip measured it (xr_still.cpp's cell shader): q as a 24 bit part of qMax.
struct CellTexel
{
    uint32_t corner = 0;   // the q at the cell's lower left pixel; bits 24, 25: its band
    uint32_t nearer = 0;   // the nearer thing's q; bits 24, 25: its band; bit 26: there are two things
    uint32_t farther = 0;  // the farther (or only) thing's q; bits 24, 25: its band; bit 26: something
                           // see-through that left no distance; bit 27: nothing at all here (the void)
    uint32_t colour = 0;   // the farther thing's colour, RGBA, 8 bits each, red lowest
};

struct Vertex
{
    float u = 0, v = 0;   // where in the old picture (0 .. 1)
    float q = 0;
    float keep = 0;       // 0: every pixel; > 0: only pixels at least this near (q); < 0: only farther than -keep
    float band = BandDesign;
};

struct Surface
{
    std::vector<Vertex> vertices;       // what was seen: four a quad
    std::vector<uint32_t> index;
    std::vector<Vertex> backVertices;   // what is probably behind it (coarse, blurred)
    std::vector<uint32_t> backIndex;
    std::vector<uint8_t> backColour;    // RGBA, cellsX x cellsY
    std::vector<Vertex> rimVertices;    // the picture's last row and column carried on, past its edges
    std::vector<uint32_t> rimIndex;
    std::vector<uint8_t> rimColour;     // RGBA, cellsX x cellsY: the picture, coarse
    std::vector<uint8_t> farColour;     // RGBA, cellsX x cellsY: only what is farthest away of it
    int cellsX = 0, cellsY = 0;
};

inline int cells(int pixels)
{
    return std::max(1, (std::max(pixels, 1) - 1 + CellPx - 1) / CellPx);
}

// -- the surface --------------------------------------------------------------------------------------
struct Thing  // a piece of what lies behind, while it is being guessed
{
    float q = 0;
    float c[4] = {0, 0, 0, 0};
    bool edge = false;  // holds two things: what is behind here was seen
};

inline float behindTolerance(float q)
{
    return 0.05f + 0.15f * q;
}

// What is behind each cell: its own farther thing where it has two (seen next to the edge), else, when
// something farther was seen near by, that; the nearest edge wins. By halving and doubling the picture.
inline void guessBehind(std::vector<Thing>& level0, int nx, int ny)
{
    struct Level
    {
        int nx, ny;
        std::vector<Thing> things;
    };
    std::vector<Level> up;
    const std::vector<Thing>* below = &level0;
    int bx = nx, by = ny;
    while (bx > 1 || by > 1) {
        Level next;
        next.nx = (bx + 1) / 2;
        next.ny = (by + 1) / 2;
        next.things.resize(size_t(next.nx) * size_t(next.ny));
        for (int y = 0; y < next.ny; ++y) {
            for (int x = 0; x < next.nx; ++x) {
                const Thing* four[4];
                int count = 0;
                for (int dy = 0; dy < 2; ++dy) {
                    for (int dx = 0; dx < 2; ++dx) {
                        if (2 * x + dx < bx && 2 * y + dy < by) {
                            four[count++] = &(*below)[size_t(2 * y + dy) * size_t(bx) + size_t(2 * x + dx)];
                        }
                    }
                }
                float farthest = four[0]->q;
                for (int i = 1; i < count; ++i) {
                    farthest = std::min(farthest, four[i]->q);
                }
                Thing& out = next.things[size_t(y) * size_t(next.nx) + size_t(x)];
                int used = 0;
                for (int i = 0; i < count; ++i) {
                    out.edge = out.edge || four[i]->edge;
                    if (four[i]->q > farthest + behindTolerance(farthest)) {
                        out.edge = true;
                        continue;
                    }
                    out.q += four[i]->q;
                    for (int k = 0; k < 4; ++k) {
                        out.c[k] += four[i]->c[k];
                    }
                    ++used;
                }
                out.q /= float(used);
                for (float& k : out.c) {
                    k /= float(used);
                }
            }
        }
        up.push_back(std::move(next));
        below = &up.back().things;
        bx = up.back().nx;
        by = up.back().ny;
    }
    for (size_t l = up.size(); l-- > 0;) {
        const Level& parent = up[l];
        std::vector<Thing>& children = l > 0 ? up[l - 1].things : level0;
        const int cx = l > 0 ? up[l - 1].nx : nx, cy = l > 0 ? up[l - 1].ny : ny;
        for (int y = 0; y < cy; ++y) {
            for (int x = 0; x < cx; ++x) {
                Thing& t = children[size_t(y) * size_t(cx) + size_t(x)];
                const Thing& p = parent.things[size_t(y / 2) * size_t(parent.nx) + size_t(x / 2)];
                if (!t.edge && t.q > p.q + behindTolerance(p.q)) {
                    const bool edge = t.edge;
                    t = p;
                    t.edge = edge;
                }
            }
        }
    }
}

// A distance for what is see-through and left none (a hologram's faces): that of what was seen around
// it (its edges). values: q, or a negative number where it is not known; filled in place.
inline void fillUnknown(std::vector<float>& values, int nx, int ny)
{
    struct Level
    {
        int nx, ny;
        std::vector<float> sum, weight;
    };
    std::vector<Level> levels;
    Level first {nx, ny, std::vector<float>(values.size()), std::vector<float>(values.size())};
    bool any = false;
    for (size_t i = 0; i < values.size(); ++i) {
        if (values[i] >= 0) {
            first.sum[i] = values[i];
            first.weight[i] = 1;
            any = true;
        }
    }
    if (!any) {
        std::fill(values.begin(), values.end(), 0.0f);
        return;
    }
    levels.push_back(std::move(first));
    while (levels.back().nx > 1 || levels.back().ny > 1) {
        const Level& b = levels.back();
        Level n {(b.nx + 1) / 2, (b.ny + 1) / 2, {}, {}};
        n.sum.assign(size_t(n.nx) * size_t(n.ny), 0);
        n.weight = n.sum;
        for (int y = 0; y < b.ny; ++y) {
            for (int x = 0; x < b.nx; ++x) {
                const size_t from = size_t(y) * size_t(b.nx) + size_t(x);
                const size_t to = size_t(y / 2) * size_t(n.nx) + size_t(x / 2);
                n.sum[to] += b.sum[from];
                n.weight[to] += b.weight[from];
            }
        }
        levels.push_back(std::move(n));
    }
    for (int y = 0; y < ny; ++y) {
        for (int x = 0; x < nx; ++x) {
            float& v = values[size_t(y) * size_t(nx) + size_t(x)];
            for (size_t l = 1; v < 0 && l < levels.size(); ++l) {
                const Level& b = levels[l];
                const size_t at = size_t(y >> l) * size_t(b.nx) + size_t(x >> l);
                if (b.weight[at] > 0) {
                    v = b.sum[at] / b.weight[at];
                }
            }
        }
    }
}

// The colours of what is farthest away, spread over the whole picture: shown where nothing else is.
inline void farthestColours(const std::vector<Thing>& things, int nx, int ny, std::vector<uint8_t>& out)
{
    float lowest = 1e9f;
    for (const Thing& t : things) {
        lowest = std::min(lowest, t.q);
    }
    out.assign(things.size() * 4, 0);
    std::vector<float> plane(things.size());
    for (size_t k = 0; k < 4; ++k) {
        for (size_t i = 0; i < things.size(); ++i) {
            plane[i] = things[i].q <= lowest + 0.1f ? things[i].c[k] : -1.0f;
        }
        fillUnknown(plane, nx, ny);
        for (size_t i = 0; i < things.size(); ++i) {
            out[4 * i + k] = uint8_t(std::min(std::max(plane[i] + 0.5f, 0.0f), 255.0f));
        }
    }
}

// The surface of an eye's old picture (width x height pixels) from its cells: (cells(width) + 1) x
// (cells(height) + 1) texels, the last column and row holding only corners. seeThroughVoid: the void
// is see-through (the real room behind it), so whatever has a colour without a distance is a
// see-through thing; else, when most of the void has one, it is a sky.
inline void buildSurface(const CellTexel* texels, int width, int height, double qMax, bool seeThroughVoid, Surface& out)
{
    const int nx = cells(width), ny = cells(height), sx = nx + 1;
    const size_t count = size_t(nx) * size_t(ny);
    const float unit = float(qMax / double(Fixed24));
    out = Surface();
    out.cellsX = nx;
    out.cellsY = ny;

    auto at = [&](int x, int y) -> const CellTexel& { return texels[size_t(y) * size_t(sx) + size_t(x)]; };
    auto q = [&](uint32_t v) { return float(v & Fixed24) * unit; };
    auto band = [](uint32_t v) { return float((v >> 24) & 3u); };
    auto two = [](const CellTexel& c) { return ((c.nearer >> 26) & 1u) != 0; };
    auto seeThrough = [](const CellTexel& c) { return ((c.farther >> 26) & 1u) != 0; };
    auto nothing = [](const CellTexel& c) { return ((c.farther >> 27) & 1u) != 0; };

    size_t faint = 0, empty = 0;
    for (int y = 0; y < ny; ++y) {
        for (int x = 0; x < nx; ++x) {
            faint += seeThrough(at(x, y)) ? 1 : 0;
            empty += nothing(at(x, y)) ? 1 : 0;
        }
    }
    const bool sky = !seeThroughVoid && faint > empty;  // (a sky has a colour nearly everywhere)
    std::vector<float> guessed;  // q of the see-through things
    if (faint > 0 && !sky) {
        guessed.resize(count);
        for (int y = 0; y < ny; ++y) {
            for (int x = 0; x < nx; ++x) {
                const CellTexel& c = at(x, y);
                const float v = two(c) ? q(c.nearer) : q(c.farther);
                guessed[size_t(y) * size_t(nx) + size_t(x)] = (!two(c) && seeThrough(c)) || v <= 0 ? -1.0f : v;
            }
        }
        fillUnknown(guessed, nx, ny);
    }
    auto faintQ = [&](int x, int y) {
        return guessed.empty() ? 0.0f : guessed[size_t(std::min(y, ny - 1)) * size_t(nx) + size_t(std::min(x, nx - 1))];
    };

    std::vector<Thing> behind(count);
    const float w = float(width), h = float(height);
    auto quad = [&](int x, int y, const float qs[4], float keep, float b) {
        const uint32_t first = uint32_t(out.vertices.size());
        const float u0 = (float(std::min(x * CellPx, width - 1)) + 0.5f) / w;
        const float u1 = (float(std::min((x + 1) * CellPx, width - 1)) + 0.5f) / w;
        const float v0 = (float(std::min(y * CellPx, height - 1)) + 0.5f) / h;
        const float v1 = (float(std::min((y + 1) * CellPx, height - 1)) + 0.5f) / h;
        out.vertices.push_back({u0, v0, qs[0], keep, b});
        out.vertices.push_back({u1, v0, qs[1], keep, b});
        out.vertices.push_back({u0, v1, qs[2], keep, b});
        out.vertices.push_back({u1, v1, qs[3], keep, b});
        for (uint32_t i : {0u, 1u, 2u, 2u, 1u, 3u}) {
            out.index.push_back(first + i);
        }
    };
    for (int y = 0; y < ny; ++y) {
        for (int x = 0; x < nx; ++x) {
            const CellTexel& c = at(x, y);
            const bool faintHere = seeThrough(c) && !guessed.empty();
            const float farQ = faintHere ? faintQ(x, y) : q(c.farther);
            Thing& thing = behind[size_t(y) * size_t(nx) + size_t(x)];
            thing.q = farQ;
            for (int k = 0; k < 4; ++k) {
                thing.c[k] = float((c.colour >> (8 * k)) & 255u);
            }
            // (a crease of one thing is no edge: nothing was seen behind it there)
            thing.edge = two(c) && q(c.nearer) > farQ + behindTolerance(farQ);
            if (nothing(c)) {
                continue;  // (the void: what is drawn behind everything shows it)
            }
            const uint32_t corner[4] = {at(x, y).corner, at(x + 1, y).corner, at(x, y + 1).corner, at(x + 1, y + 1).corner};
            float qs[4];
            if (!two(c)) {
                for (int i = 0; i < 4; ++i) {
                    qs[i] = q(corner[i]);
                    if (faintHere && qs[i] <= 0) {  // (the same guess for each cell that has this corner)
                        const int cx = x + (i & 1), cy = y + (i >> 1);
                        qs[i] = 0.25f * (faintQ(std::max(cx - 1, 0), std::max(cy - 1, 0)) + faintQ(cx, std::max(cy - 1, 0))
                                         + faintQ(std::max(cx - 1, 0), cy) + faintQ(cx, cy));
                    }
                }
                quad(x, y, qs, 0.0f, band(c.farther));
                continue;
            }
            // Two things, one behind the other: each its own quad, through the corners that are its own
            // (level with the rest of it where a corner is the other thing's), and of its picture only
            // the pixels that are its own.
            const float nearQ = q(c.nearer);
            const float middle = std::max(0.5f * (nearQ + q(c.farther)), 1e-6f);
            for (int i = 0; i < 4; ++i) {
                qs[i] = q(corner[i]) < middle ? (faintHere ? farQ : q(corner[i])) : farQ;
            }
            quad(x, y, qs, -middle, band(c.farther));
            for (int i = 0; i < 4; ++i) {
                qs[i] = q(corner[i]) >= middle ? q(corner[i]) : nearQ;
            }
            quad(x, y, qs, middle, band(c.nearer));
        }
    }

    // The rim: from each cell at the picture's edge outwards, as far away as the cell is.
    auto rim = [&](int x, int y, int dx, int dy) {
        const CellTexel& c = at(x, y);
        const Thing& thing = behind[size_t(y) * size_t(nx) + size_t(x)];
        if (nothing(c) || thing.q <= 0) {
            return;
        }
        const float edge[4] = {0.5f / w, (w - 0.5f) / w, 0.5f / h, (h - 0.5f) / h};
        float u0 = (float(std::min(x * CellPx, width - 1)) + 0.5f) / w;
        float u1 = (float(std::min((x + 1) * CellPx, width - 1)) + 0.5f) / w;
        float v0 = (float(std::min(y * CellPx, height - 1)) + 0.5f) / h;
        float v1 = (float(std::min((y + 1) * CellPx, height - 1)) + 0.5f) / h;
        // the q at the cell's corners, or the whole cell's where that is another thing's
        auto cornerQ = [&](int cx, int cy) {
            const float v = q(at(x + cx, y + cy).corner);
            return two(c) || v <= 0 || std::fabs(v - thing.q) > behindTolerance(thing.q) ? thing.q : v;
        };
        float qs[4] = {cornerQ(0, 0), cornerQ(1, 0), cornerQ(0, 1), cornerQ(1, 1)};
        if (dx != 0) {
            qs[0] = qs[1] = qs[dx > 0 ? 1 : 0];
            qs[2] = qs[3] = qs[dx > 0 ? 3 : 2];
            u0 = dx > 0 ? edge[1] : -RimWide;
            u1 = dx > 0 ? 1.0f + RimWide : edge[0];
        }
        if (dy != 0) {
            qs[0] = qs[2] = qs[dy > 0 ? 2 : 0];
            qs[1] = qs[3] = qs[dy > 0 ? 3 : 1];
            v0 = dy > 0 ? edge[3] : -RimWide;
            v1 = dy > 0 ? 1.0f + RimWide : edge[2];
        }
        const uint32_t first = uint32_t(out.rimVertices.size());
        out.rimVertices.push_back({u0, v0, qs[0], 0.0f, BandDesign});
        out.rimVertices.push_back({u1, v0, qs[1], 0.0f, BandDesign});
        out.rimVertices.push_back({u0, v1, qs[2], 0.0f, BandDesign});
        out.rimVertices.push_back({u1, v1, qs[3], 0.0f, BandDesign});
        for (uint32_t i : {0u, 1u, 2u, 2u, 1u, 3u}) {
            out.rimIndex.push_back(first + i);
        }
    };
    for (int x = 0; x < nx; ++x) {
        rim(x, 0, 0, -1);
        rim(x, ny - 1, 0, 1);
    }
    for (int y = 0; y < ny; ++y) {
        rim(0, y, -1, 0);
        rim(nx - 1, y, 1, 0);
    }
    for (int i = 0; i < 4; ++i) {
        rim((i & 1) != 0 ? nx - 1 : 0, (i & 2) != 0 ? ny - 1 : 0, (i & 1) != 0 ? 1 : -1, (i & 2) != 0 ? 1 : -1);
    }
    out.rimColour.resize(count * 4);
    for (size_t i = 0; i < count; ++i) {
        for (size_t k = 0; k < 4; ++k) {
            out.rimColour[4 * i + k] = uint8_t(behind[i].c[k]);
        }
    }
    farthestColours(behind, nx, ny, out.farColour);

    guessBehind(behind, nx, ny);
    out.backColour.resize(count * 4);
    out.backVertices.resize(count);
    for (int y = 0; y < ny; ++y) {
        for (int x = 0; x < nx; ++x) {
            const size_t i = size_t(y) * size_t(nx) + size_t(x);
            for (int k = 0; k < 4; ++k) {
                out.backColour[4 * i + size_t(k)] = uint8_t(std::min(std::max(behind[i].c[k] + 0.5f, 0.0f), 255.0f));
            }
            Vertex& at0 = out.backVertices[i];
            at0.u = (float(x) + 0.5f) * float(CellPx) / w;
            at0.v = (float(y) + 0.5f) * float(CellPx) / h;
            at0.q = behind[i].q;
        }
    }
    for (int y = 0; y + 1 < ny; ++y) {
        for (int x = 0; x + 1 < nx; ++x) {
            const uint32_t i = uint32_t(y * nx + x), up = i + uint32_t(nx);
            const float four[4] = {behind[i].q, behind[i + 1].q, behind[up].q, behind[up + 1].q};
            const float lo = std::min(std::min(four[0], four[1]), std::min(four[2], four[3]));
            const float hi = std::max(std::max(four[0], four[1]), std::max(four[2], four[3]));
            // (infinitely far: drawn anyway; two different things: no sheet stretched between them)
            if (hi <= 0 || hi > lo + 2 * behindTolerance(lo)) {
                continue;
            }
            for (uint32_t k : {i, i + 1, up, up, i + 1, up + 1}) {
                out.backIndex.push_back(k);
            }
        }
    }
}

// -- where the eye is now -------------------------------------------------------------------------------
// Column-major 4 x 4: (the old eye's ray (x, y, -1), q) -> the new eye's clip space (nearest metres in
// front of it; nothing is too far).
inline void moveMatrix(const Pose& oldEye, const Pose& newEye, const Fov& now, double nearest, float out[16])
{
    const Quat back = conjugate(newEye.orientation);
    const Quat turn = back * oldEye.orientation;
    const Vec3 columns[4] = {rotate(turn, {1, 0, 0}), rotate(turn, {0, 1, 0}), rotate(turn, {0, 0, 1}),
                             rotate(back, oldEye.position - newEye.position)};
    const double wide = now.right - now.left, high = now.up - now.down;
    for (int c = 0; c < 4; ++c) {
        const Vec3& e = columns[c];
        out[4 * c + 0] = float((2 * e.x + (now.right + now.left) * e.z) / wide);
        out[4 * c + 1] = float((2 * e.y + (now.up + now.down) * e.z) / high);
        out[4 * c + 2] = float(-e.z - (c == 3 ? 2 * nearest : 0.0));
        out[4 * c + 3] = float(-e.z);
    }
}

// Column-major 3 x 3: a ray of the new eye -> the same direction for the old eye.
inline void backMatrix(const Pose& oldEye, const Pose& newEye, float out[9])
{
    const Quat turn = conjugate(oldEye.orientation) * newEye.orientation;
    const Vec3 columns[3] = {rotate(turn, {1, 0, 0}), rotate(turn, {0, 1, 0}), rotate(turn, {0, 0, 1})};
    for (int c = 0; c < 3; ++c) {
        out[3 * c + 0] = float(columns[c].x);
        out[3 * c + 1] = float(columns[c].y);
        out[3 * c + 2] = float(columns[c].z);
    }
}

// Column-major 4 x 4: room metres -> the eye's clip space.
inline void viewMatrix(const Pose& eye, const Fov& fov, double nearest, float out[16])
{
    Pose room;  // (the room seen from itself: a "ray" (x, y, z) with q 1 is a point in the room)
    moveMatrix(room, eye, fov, nearest, out);
}

// -- the sign that Fission is working ---------------------------------------------------------------------
// A small ring that stands in the room a little below where the head looks, and comes along slowly when
// the head turns away from it.
struct Sign
{
    bool placed = false;
    bool coming = false;
    Vec3 at;
    double shown = 0;  // 0 .. 1: how much of it can be seen
    double turn = 0;   // where the light on the ring is (turns)
};

constexpr double SignAfterS = 0.5;      // the picture is kept for so long before the ring comes
constexpr double SignFadeS = 0.4;
constexpr double SignAheadM = 1.0;
constexpr double SignBelow = 0.24;      // (tangent: 13.5 degrees below where the head looks)
constexpr double SignRadiusM = 0.022;
constexpr double SignLeash = 0.42;      // radians (24 degrees) off its place: it starts to come along
constexpr double SignTurnS = 1.4;       // once round

inline void moveSign(Sign& sign, const Pose& head, double keptFor, double dt)
{
    if (keptFor < SignAfterS) {
        return;
    }
    const Vec3 there = head.position + rotate(head.orientation, normalized(Vec3 {0, -SignBelow, -1})) * SignAheadM;
    if (!sign.placed) {
        sign.placed = true;
        sign.at = there;
    }
    const Vec3 a = normalized(sign.at - head.position), b = normalized(there - head.position);
    const double off = std::acos(std::min(1.0, std::max(-1.0, dot(a, b))));
    const double distance = length(sign.at - head.position);
    if (off > SignLeash || distance < 0.6 * SignAheadM || distance > 1.6 * SignAheadM) {
        sign.coming = true;
    }
    if (sign.coming) {
        sign.at = sign.at + (there - sign.at) * (1.0 - std::exp(-std::max(dt, 0.0) / 0.25));
        if (length(there - sign.at) < 0.03) {
            sign.coming = false;
        }
    }
    sign.shown = std::min(1.0, sign.shown + std::max(dt, 0.0) / SignFadeS);
    sign.turn = std::fmod(sign.turn + std::max(dt, 0.0) / SignTurnS, 1.0);
}

}  // namespace Still
}  // namespace Fission180XR
