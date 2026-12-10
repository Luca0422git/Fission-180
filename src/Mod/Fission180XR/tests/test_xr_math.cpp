// SPDX-License-Identifier: LGPL-2.1-or-later
// Unit tests of xr_math.h (no headset, no OpenGL): built and run by
// tools/fission180/xr_check.sh. Prints one line per check, exit 1 on any failure.

#include "../xr_math.h"

#include <cstdio>

using namespace Fission180XR;

static int failures = 0;

static void check(bool ok, const char* what)
{
    std::printf("%s %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) {
        ++failures;
    }
}

static bool near(double a, double b, double tol = 1e-9)
{
    return std::fabs(a - b) < tol;
}

static bool nearV(const Vec3& a, const Vec3& b, double tol = 1e-9)
{
    return length(a - b) < tol;
}

static Hand hand(double x, double y, double z, bool grabbing, Quat q = {})
{
    Hand h;
    h.tracked = true;
    h.grabbing = grabbing;
    h.pose.position = {x, y, z};
    h.pose.orientation = q;
    return h;
}

int main()
{
    // rotations
    Quat quarter = axisAngle({0, 1, 0}, 3.14159265358979323846 / 2);
    check(nearV(rotate(quarter, {1, 0, 0}), {0, 0, -1}), "a quarter turn about up takes +x to -z");
    check(nearV(rotate(between({1, 0, 0}, {0, 0, 2}), {1, 0, 0}), {0, 0, 1}), "between() turns one direction onto another");
    check(nearV(rotate(between({1, 0, 0}, {-1, 0, 0}), {1, 0, 0}), {-1, 0, 0}, 1e-9), "between() handles opposite directions");

    // snapping to true size
    check(Grab::snap(1.04) == 1.0, "4 % off true size snaps to exactly 1:1");
    check(Grab::snap(0.95) == 1.0, "5 % under true size snaps to exactly 1:1");
    check(Grab::snap(1.2) == 1.2, "20 % over true size stays as it is");

    // nothing held: nothing moves
    {
        Grab g;
        g.model.position = {0, 1.2, -0.5};
        Hand hs[2] = {hand(0, 1, 0, false), hand(0.3, 1, 0, false)};
        g.update(hs);
        check(nearV(g.model.position, {0, 1.2, -0.5}) && g.model.scale == 1.0, "open hands leave the design where it is, at true size");
    }

    // one hand: carried like it is glued to the hand
    {
        Grab g;
        g.model.position = {0, 1.2, -0.5};
        Hand hs[2] = {hand(0, 0, 0, false), hand(0.1, 1.2, -0.4, true)};
        g.update(hs);
        check(nearV(g.model.position, {0, 1.2, -0.5}), "grabbing does not make the design jump");
        hs[1].pose.position = {0.3, 1.0, -0.4};
        g.update(hs);
        check(nearV(g.model.position, {0.2, 1.0, -0.5}), "moving the hand moves the design by the same amount");
        hs[1].pose.orientation = quarter;
        g.update(hs);
        // offset from the hand (0.3, 1, -0.4) to the design (0.2, 1, -0.5) is (-0.1, 0, -0.1);
        // a quarter turn about up (+x to -z, +z to +x) makes it (-0.1, 0, 0.1)
        check(nearV(g.model.position, {0.2, 1.0, -0.3}), "turning the hand swings the design around the hand");
        check(g.model.scale == 1.0, "one hand never changes the size");
        hs[1].grabbing = false;
        g.update(hs);
        Vec3 left = g.model.position;
        hs[1].pose.position = {5, 5, 5};
        g.update(hs);
        check(nearV(g.model.position, left), "letting go leaves the design where it was");
    }

    // two hands: scale about the point between them
    {
        Grab g;
        g.model.position = {0, 1.2, -0.5};
        Hand hs[2] = {hand(-0.1, 1.2, -0.5, true), hand(0.1, 1.2, -0.5, true)};
        g.update(hs);
        check(g.handsHolding() == 2, "both hands holding");
        hs[0].pose.position = {-0.3, 1.2, -0.5};
        hs[1].pose.position = {0.3, 1.2, -0.5};
        g.update(hs);
        check(near(g.model.scale, 3.0), "hands three times further apart: three times bigger");
        check(nearV(g.model.position, {0, 1.2, -0.5}), "scaling about the middle keeps the middle still");
        hs[0].pose.position = {-0.104, 1.2, -0.5};
        hs[1].pose.position = {0.104, 1.2, -0.5};
        g.update(hs);
        check(g.model.scale == 1.0, "back near the start: snapped to exactly true size");
        hs[0].pose.position = {-0.0001, 1.2, -0.5};
        hs[1].pose.position = {0.0001, 1.2, -0.5};
        g.update(hs);
        check(g.model.scale >= Grab::MinScale, "hands together: never smaller than the limit");
    }

    // two hands: turning the line between them turns the design
    {
        Grab g;
        g.model.position = {0.0, 1.0, 0.0};
        Hand hs[2] = {hand(-0.1, 1.0, 0, true), hand(0.1, 1.0, 0, true)};
        g.update(hs);
        hs[0].pose.position = {0, 1.0, 0.1};
        hs[1].pose.position = {0, 1.0, -0.1};
        g.update(hs);
        check(nearV(rotate(g.model.orientation, {1, 0, 0}), {0, 0, -1}, 1e-9), "turning both hands a quarter turn turns the design a quarter turn");
        check(g.model.scale == 1.0, "turning without pulling apart keeps true size");
    }

    // from two hands back to one: no jump
    {
        Grab g;
        g.model.position = {0, 1, 0};
        Hand hs[2] = {hand(-0.1, 1, 0, true), hand(0.1, 1, 0, true)};
        g.update(hs);
        hs[0].pose.position = {-0.2, 1, 0};
        hs[1].pose.position = {0.2, 1, 0};
        g.update(hs);
        Vec3 before = g.model.position;
        double scale = g.model.scale;
        hs[0].grabbing = false;
        g.update(hs);
        check(nearV(g.model.position, before) && g.model.scale == scale, "letting go with one hand keeps the design and its size");
    }

    // the pinch's dead band
    {
        Pinch p;
        check(!p.update(0.03), "fingers 3 cm apart: not pinching");
        check(p.update(0.015), "fingers 1.5 cm apart: pinching");
        check(p.update(0.03), "opening to 3 cm keeps holding (no flicker)");
        check(!p.update(0.04), "opening past 3.5 cm lets go");
        Squeeze s;
        check(!s.update(0.5) && s.update(0.8) && s.update(0.5) && !s.update(0.2), "controller grip has the same dead band");
    }

    std::printf("%s: %d failure(s)\n", failures ? "FAILED" : "passed", failures);
    return failures ? 1 : 0;
}
