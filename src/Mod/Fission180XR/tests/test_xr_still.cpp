// SPDX-License-Identifier: LGPL-2.1-or-later
// Unit tests of xr_still_math.h: the last picture as a surface in the room (no headset, no OpenGL).
// Built and run by tools/fission180/xr_check.sh. Prints one line per check, exit 1 on any failure.
// (The pictures themselves: still_check.cpp.)

#include "../xr_still_math.h"

#include <cstdio>
#include <string>

using namespace Fission180XR;
using namespace Fission180XR::Still;

static int failures = 0;

static void check(bool ok, const std::string& what)
{
    std::printf("%s %s\n", ok ? "ok  " : "FAIL", what.c_str());
    if (!ok) {
        ++failures;
    }
}

static const double qMax = 50;

static uint32_t fixed(double q, int band = BandDesign)
{
    return uint32_t(q / qMax * Fixed24 + 0.5) | (uint32_t(band) << 24);
}

// A picture of nx x ny cells, all of it as far away as q(x, y) says at the corners.
template<typename Fn>
static std::vector<CellTexel> plain(int nx, int ny, Fn q, uint32_t colour = 0xff808080u)
{
    std::vector<CellTexel> t(size_t(nx + 1) * size_t(ny + 1));
    for (int y = 0; y <= ny; ++y) {
        for (int x = 0; x <= nx; ++x) {
            CellTexel& c = t[size_t(y) * size_t(nx + 1) + size_t(x)];
            c.corner = fixed(q(x, y));
            c.farther = fixed(q(x + 0.5, y + 0.5));
            c.colour = colour;
        }
    }
    return t;
}

int main()
{
    check(cells(1) == 1 && cells(9) == 1 && cells(10) == 2 && cells(1680) == 210 && cells(17) == 2, "how many cells a picture has");

    const int nx = 12, ny = 8, w = nx * CellPx + 1, h = ny * CellPx + 1;
    {   // one slanted plane: one closed sheet
        auto t = plain(nx, ny, [](double x, double y) { return 0.5 + 0.03 * x + 0.02 * y; });
        Surface s;
        buildSurface(t.data(), w, h, qMax, false, s);
        check(s.index.size() == size_t(6 * nx * ny) && s.vertices.size() == size_t(4 * nx * ny), "a plane: one square a cell");
        bool closed = true, whole = true, right = true;
        for (int y = 0; y < ny; ++y) {
            for (int x = 0; x + 1 < nx; ++x) {
                const Vertex* a = &s.vertices[size_t(4 * (y * nx + x))];
                const Vertex* b = a + 4;
                closed = closed && a[1].u == b[0].u && a[1].q == b[0].q && a[3].v == b[2].v && a[3].q == b[2].q;
                whole = whole && a[0].keep == 0;
                right = right && std::fabs(a[3].q - (0.5 + 0.03 * (x + 1) + 0.02 * (y + 1))) < 1e-4;
            }
        }
        check(closed, "neighbours share their corners exactly (no cracks)");
        check(whole && right, "all of it is shown, as far away as it was");
        check(s.backIndex.size() == size_t(6 * (nx - 1) * (ny - 1)), "what is behind it: the same plane, coarse");
        check(s.rimIndex.size() == size_t(6 * (2 * (nx + ny) + 4)), "its edges carried on all round, corners too");
        bool outwards = true;
        for (const Vertex& v : s.rimVertices) {
            outwards = outwards && v.q > 0 && v.u >= -RimWide - 1e-6 && v.u <= 1 + RimWide + 1e-6
                && (v.u <= 0.02f || v.u >= 0.98f || v.v <= 0.02f || v.v >= 0.98f);
        }
        check(outwards, "outside the picture only");
        check(s.backColour[0] == 0x80 && s.farColour[4 * 5 + 1] == 0x80 && s.rimColour[3] == 0xff, "the coarse colours are the picture's");
    }
    {   // a near thing in the middle of a wall
        auto t = plain(nx, ny, [](double, double) { return 0.5; }, 0xff0000ffu);
        auto at = [&](int x, int y) -> CellTexel& { return t[size_t(y) * size_t(nx + 1) + size_t(x)]; };
        for (int y = 2; y <= 5; ++y) {
            for (int x = 4; x <= 8; ++x) {
                CellTexel& c = at(x, y);
                const bool edge = x == 4 || x == 8 || y == 2 || y == 5;
                if (edge) {
                    c.nearer = fixed(2.0, BandUi) | (1u << 26);
                    c.farther = fixed(0.5);
                }
                else {
                    c.farther = fixed(2.0, BandUi);
                    c.colour = 0xff00ff00u;
                }
                if (x > 4 && y > 2) {
                    c.corner = fixed(2.0, BandUi);
                }
            }
        }
        Surface s;
        buildSurface(t.data(), w, h, qMax, false, s);
        const int edges = 5 * 4 - 3 * 2;
        check(s.index.size() == size_t(6 * (nx * ny + edges)), "a cell with an edge in it: two squares");
        int nearer = 0, farther = 0;
        bool level = true;
        for (size_t i = 0; i < s.vertices.size(); i += 4) {
            const Vertex* v = &s.vertices[i];
            nearer += v->keep > 0 ? 1 : 0;
            farther += v->keep < 0 ? 1 : 0;
            for (int k = 1; k < 4; ++k) {
                level = level && std::fabs(v[k].q - v[0].q) < 1e-3;
            }
        }
        check(nearer == edges && farther == edges, "each with its own pixels");
        check(level, "and none stretched from the near thing to the wall");
        bool wall = true, red = true;
        for (const Vertex& v : s.backVertices) {
            wall = wall && std::fabs(v.q - 0.5) < 1e-3;
        }
        for (size_t i = 0; i < s.backColour.size(); i += 4) {
            red = red && s.backColour[i] == 0xff && s.backColour[i + 1] == 0;
        }
        check(wall && red, "behind the near thing is the wall, in the wall's colour");
    }
    {   // the void: nothing drawn; a sky has a colour and no distance; a see-through thing neither
        auto t = plain(nx, ny, [](double, double) { return 0.0; }, 0x00000000u);
        for (auto& c : t) {
            c.farther |= 1u << 27;
        }
        Surface s;
        buildSurface(t.data(), w, h, qMax, true, s);
        check(s.index.empty() && s.backIndex.empty() && s.rimIndex.empty(), "an empty room: nothing to draw");
        for (auto& c : t) {
            c.farther = fixed(0) | (1u << 26);
            c.colour = 0xffcc9966u;
        }
        buildSurface(t.data(), w, h, qMax, false, s);
        bool infinite = !s.index.empty();
        for (const Vertex& v : s.vertices) {
            infinite = infinite && v.q == 0;
        }
        check(infinite, "a sky stays infinitely far");
        // a see-through block whose edges left a distance
        for (auto& c : t) {
            c = CellTexel();
            c.farther = fixed(0) | (1u << 27);
        }
        for (int y = 2; y < 6; ++y) {
            for (int x = 3; x < 9; ++x) {
                CellTexel& c = t[size_t(y) * size_t(nx + 1) + size_t(x)];
                c.farther = fixed(0) | (1u << 26);
                c.colour = 0x80404040u;
                if (x == 3 || x == 8) {
                    c.nearer = fixed(1.0) | (1u << 26);
                }
            }
        }
        buildSurface(t.data(), w, h, qMax, true, s);
        bool there = !s.index.empty();
        for (const Vertex& v : s.vertices) {
            there = there && v.q > 0.7 && v.q < 1.1;
        }
        check(there, "a see-through thing is as far away as its edges");
    }
    {   // a picture of one cell, and of odd sizes
        for (int size : {1, 2, 8, 9, 10, 61}) {
            auto t = plain(cells(size), cells(size + 3), [](double, double) { return 1.0; });
            Surface s;
            buildSurface(t.data(), size, size + 3, qMax, false, s);
            for (const Vertex& v : s.vertices) {
                if (!(v.u > 0 && v.u < 1 && v.v > 0 && v.v < 1)) {
                    ++failures;
                }
            }
        }
        check(failures == 0, "any size of picture");
    }
    {   // where a point of the old picture is for the moved eye
        Pose old, now;
        old.position = {1, 1.5, 2};
        old.orientation = axisAngle({0, 1, 0}, 0.3);
        now.position = {1.1, 1.45, 1.9};
        now.orientation = axisAngle({1, 0.2, 0}, -0.2) * old.orientation;
        const Fov fov {-1.3, 0.8, -1.4, 0.9};
        const Vec3 point {0.2, 1.1, 0.3};
        const Vec3 seen = rotate(conjugate(old.orientation), point - old.position);
        const double ray[4] = {seen.x / -seen.z, seen.y / -seen.z, -1, 1 / -seen.z};
        float m[16];
        moveMatrix(old, now, fov, 0.02, m);
        double c[4] = {0, 0, 0, 0};
        for (int r = 0; r < 4; ++r) {
            for (int k = 0; k < 4; ++k) {
                c[r] += m[4 * k + r] * ray[k];
            }
        }
        const Vec3 is = rotate(conjugate(now.orientation), point - now.position);
        const double x = (is.x / -is.z - fov.left) / (fov.right - fov.left), y = (is.y / -is.z - fov.down) / (fov.up - fov.down);
        check(std::fabs(0.5 + 0.5 * c[0] / c[3] - x) < 1e-5 && std::fabs(0.5 + 0.5 * c[1] / c[3] - y) < 1e-5,
              "a point of the room is drawn where the moved eye sees it");
        check(std::fabs(0.5 + 0.5 * c[2] / c[3] - (1 - 0.02 / -is.z)) < 1e-5, "as deep as it is");
        viewMatrix(now, fov, 0.02, m);
        const double p[4] = {point.x, point.y, point.z, 1};
        double d[4] = {0, 0, 0, 0};
        for (int r = 0; r < 4; ++r) {
            for (int k = 0; k < 4; ++k) {
                d[r] += m[4 * k + r] * p[k];
            }
        }
        check(std::fabs(d[0] / d[3] - c[0] / c[3]) < 1e-5 && std::fabs(d[1] / d[3] - c[1] / c[3]) < 1e-5, "and so is a point given in metres");
    }
    {   // the ring
        Sign sign;
        Pose head;
        head.position = {0, 1.5, 0};
        moveSign(sign, head, 0.2, 0.014);
        check(!sign.placed && sign.shown == 0, "the ring does not come at once");
        for (int i = 0; i < 72; ++i) {
            moveSign(sign, head, 0.5 + i / 72.0, 1 / 72.0);
        }
        check(sign.placed && sign.shown == 1 && std::fabs(length(sign.at - head.position) - SignAheadM) < 1e-9 && sign.at.y < 1.4,
              "then it stands in front, a little below");
        const Vec3 stood = sign.at;
        head.orientation = axisAngle({0, 1, 0}, 0.3);
        moveSign(sign, head, 2, 1 / 72.0);
        check(length(sign.at - stood) == 0, "it stays where it is when the head turns a little");
        head.orientation = axisAngle({0, 1, 0}, 1.2);
        moveSign(sign, head, 2, 1 / 72.0);
        check(length(sign.at - stood) > 0 && length(sign.at - stood) < 0.1, "it comes along slowly when the head turns away");
        for (int i = 0; i < 200; ++i) {
            moveSign(sign, head, 3, 1 / 72.0);
        }
        const Vec3 want = head.position + rotate(head.orientation, normalized(Vec3 {0, -SignBelow, -1}));
        check(length(sign.at - want) < 0.05 && !sign.coming, "and is in front again after a moment");
    }
    std::printf(failures == 0 ? "ALL OK\n" : "%d FAILED\n", failures);
    return failures == 0 ? 0 : 1;
}
