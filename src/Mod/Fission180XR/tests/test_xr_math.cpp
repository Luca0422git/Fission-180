// SPDX-License-Identifier: LGPL-2.1-or-later
// Unit tests of xr_math.h (no headset, no OpenGL): built and run by
// tools/fission180/xr_check.sh. Prints one line per check, exit 1 on any failure.
// (Holding and scaling the design is Python's now: fission180/vr_math.py has its own tests.)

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

static bool close_to(double a, double b, double tol = 1e-9)
{
    return std::fabs(a - b) < tol;
}

static bool closeV(const Vec3& a, const Vec3& b, double tol = 1e-9)
{
    return length(a - b) < tol;
}

int main()
{
    const double pi = 3.14159265358979323846;

    // vectors
    check(closeV(Vec3 {1, 2, 3} + Vec3 {1, 1, 1}, {2, 3, 4}), "adding vectors");
    check(closeV(Vec3 {1, 2, 3} - Vec3 {1, 1, 1}, {0, 1, 2}), "subtracting vectors");
    check(closeV(Vec3 {1, 2, 3} * 2.0, {2, 4, 6}), "scaling a vector");
    check(close_to(dot({1, 2, 3}, {4, 5, 6}), 32.0), "dot product");
    check(closeV(cross({1, 0, 0}, {0, 1, 0}), {0, 0, 1}), "x cross y is z");
    check(close_to(length({3, 4, 0}), 5.0), "length of (3, 4, 0) is 5");
    check(close_to(length(normalized(Vec3 {0, 7, 0})), 1.0), "normalized vectors have length 1");
    check(closeV(normalized(Vec3 {0, 0, 0}), {0, 0, 0}), "normalizing nothing gives nothing (no division by zero)");

    // rotations
    Quat quarter = axisAngle({0, 1, 0}, pi / 2);
    check(closeV(rotate(quarter, {1, 0, 0}), {0, 0, -1}), "a quarter turn about up takes +x to -z");
    check(closeV(rotate(Quat {}, {1, 2, 3}), {1, 2, 3}), "no rotation leaves a vector as it is");
    check(closeV(rotate(quarter * quarter, {1, 0, 0}), {-1, 0, 0}), "two quarter turns make a half turn");
    check(closeV(rotate(conjugate(quarter), rotate(quarter, {1, 2, 3})), {1, 2, 3}), "the conjugate turns back");
    Quat q = normalized(Quat {1, 2, 3, 4});
    check(close_to(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w, 1.0), "normalized rotations have length 1");
    check(close_to(length(rotate(q, {1, 2, 3})), length({1, 2, 3})), "rotating keeps a vector's length");
    check(closeV(rotate(between({1, 0, 0}, {0, 0, 2}), {1, 0, 0}), {0, 0, 1}), "between() turns one direction onto another");
    check(closeV(rotate(between({1, 0, 0}, {-1, 0, 0}), {1, 0, 0}), {-1, 0, 0}, 1e-9), "between() handles opposite directions");
    check(closeV(rotate(between({0, 1, 0}, {0, 3, 0}), {1, 0, 0}), {1, 0, 0}), "between() the same direction is no turn");

    // a pose: where something is and which way it is turned
    Pose p;
    check(closeV(p.position, {0, 0, 0}) && p.orientation.w == 1.0, "a new pose is at the origin, not turned");

    std::printf("%s: %d failure(s)\n", failures ? "FAILED" : "passed", failures);
    return failures ? 1 : 0;
}
