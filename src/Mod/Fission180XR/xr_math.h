// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR (experimental-vr): small vector and rotation maths for the VR module.
//
// No OpenXR, no OpenGL, no Coin: 3D vectors, rotations (quaternions) and poses, unit tested on
// their own (tests/test_xr_math.cpp). Holding, turning and scaling the design is Python's job
// now (fission180/vr_math.py): the C++ module only reports where things are.
//
// Units: metres (OpenXR's), rotations as unit quaternions (x, y, z, w).

#pragma once

#include <cmath>

namespace Fission180XR
{

struct Vec3
{
    double x = 0, y = 0, z = 0;
};

inline Vec3 operator+(const Vec3& a, const Vec3& b)
{
    return {a.x + b.x, a.y + b.y, a.z + b.z};
}
inline Vec3 operator-(const Vec3& a, const Vec3& b)
{
    return {a.x - b.x, a.y - b.y, a.z - b.z};
}
inline Vec3 operator*(const Vec3& a, double s)
{
    return {a.x * s, a.y * s, a.z * s};
}
inline double dot(const Vec3& a, const Vec3& b)
{
    return a.x * b.x + a.y * b.y + a.z * b.z;
}
inline Vec3 cross(const Vec3& a, const Vec3& b)
{
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
inline double length(const Vec3& a)
{
    return std::sqrt(dot(a, a));
}
inline Vec3 normalized(const Vec3& a)
{
    double l = length(a);
    return l > 1e-12 ? a * (1.0 / l) : Vec3 {0, 0, 0};
}

struct Quat
{
    double x = 0, y = 0, z = 0, w = 1;
};

inline Quat operator*(const Quat& a, const Quat& b)
{
    return {a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
            a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
            a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
            a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z};
}
inline Quat conjugate(const Quat& q)
{
    return {-q.x, -q.y, -q.z, q.w};
}
inline Quat normalized(const Quat& q)
{
    double l = std::sqrt(q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w);
    if (l < 1e-12) {
        return {};
    }
    return {q.x / l, q.y / l, q.z / l, q.w / l};
}
inline Vec3 rotate(const Quat& q, const Vec3& v)
{
    // v' = q v q*, written out (t = 2 q.xyz x v; v' = v + w t + q.xyz x t)
    Vec3 u {q.x, q.y, q.z};
    Vec3 t = cross(u, v) * 2.0;
    return v + t * q.w + cross(u, t);
}
inline Quat axisAngle(const Vec3& axis, double angle)
{
    Vec3 a = normalized(axis);
    double s = std::sin(angle / 2);
    return {a.x * s, a.y * s, a.z * s, std::cos(angle / 2)};
}
// The shortest rotation that turns direction a into direction b (both need not be unit).
inline Quat between(const Vec3& from, const Vec3& to)
{
    Vec3 a = normalized(from), b = normalized(to);
    double d = dot(a, b);
    if (d > 1.0 - 1e-12) {
        return {};
    }
    if (d < -1.0 + 1e-12) {  // opposite: half a turn about any axis square to a
        Vec3 axis = cross(Vec3 {1, 0, 0}, a);
        if (length(axis) < 1e-6) {
            axis = cross(Vec3 {0, 1, 0}, a);
        }
        return axisAngle(axis, 3.14159265358979323846);  // (M_PI needs _USE_MATH_DEFINES on MSVC)
    }
    Vec3 c = cross(a, b);
    return normalized(Quat {c.x, c.y, c.z, 1.0 + d});
}

// Where something is in the room (metres) and which way it is turned.
struct Pose
{
    Vec3 position;
    Quat orientation;
};

}  // namespace Fission180XR
