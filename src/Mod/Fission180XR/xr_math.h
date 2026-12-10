// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR view (experimental-vr): the pure math of holding a design in your hands.
//
// No OpenXR, no OpenGL, no Coin: vectors, rotations, and the Grab state machine that turns
// "where are my two hands and is each one holding on" into "where is the design, which way is
// it turned and how big is it". Unit tested on its own (tests/test_xr_math.cpp).
//
// Units: metres (OpenXR's), rotations as unit quaternions (x, y, z, w). The design's scale is
// the user's scale: 1.0 is TRUE SIZE (1 mm of the design is 1 mm in the room).

#pragma once

#include <algorithm>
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

struct Pose
{
    Vec3 position;
    Quat orientation;
};

// One hand this frame: is it seen at all, is it holding on (pinch or grip), and where is the
// point it holds (between thumb and index finger, or the controller's grip).
struct Hand
{
    bool tracked = false;
    bool grabbing = false;
    Pose pose;
};

// Where the design is in the room. scale is the user's scale (1.0 = true size).
struct ModelPose
{
    Vec3 position;  // metres, the design's centre
    Quat orientation;
    double scale = 1.0;
};

// How the design follows the hands:
// - one hand holding: the design moves and turns with that hand, as if glued to it;
// - two hands holding: pulling them apart or together scales the design about the point
//   between them, and turning the line between them turns the design;
// - near true size, scaling snaps to exactly 1:1 (the whole point is judging real size).
// When a hand starts or stops holding, the current pose is taken as the new start, so the
// design never jumps.
class Grab
{
public:
    static constexpr double MinScale = 0.02;
    static constexpr double MaxScale = 50.0;
    static constexpr double SnapBand = 0.06;  // within 6 % of true size: exactly 1:1

    ModelPose model;

    // Feed both hands (0 = left, 1 = right) once per frame.
    void update(const Hand hands[2])
    {
        bool held[2] = {hands[0].tracked && hands[0].grabbing, hands[1].tracked && hands[1].grabbing};
        int count = int(held[0]) + int(held[1]);
        if (count != _count || held[0] != _held[0] || held[1] != _held[1]) {
            begin(hands, held, count);
        }
        if (count == 1) {
            const Pose& h = hands[held[0] ? 0 : 1].pose;
            model.orientation = normalized(h.orientation * _offsetRot);
            model.position = h.position + rotate(h.orientation, _offsetPos);
        }
        else if (count == 2) {
            Vec3 a = hands[0].pose.position, b = hands[1].pose.position;
            double distance = length(b - a);
            double scale = _startDistance > 1e-4 ? _startScale * distance / _startDistance : _startScale;
            scale = snap(std::clamp(scale, MinScale, MaxScale));
            Quat turn = between(_startDir, b - a);
            Vec3 middle = (a + b) * 0.5;
            model.scale = scale;
            model.orientation = normalized(turn * _startModel.orientation);
            model.position = middle + rotate(turn, (_startModel.position - _startMiddle) * (scale / _startScale));
        }
    }

    int handsHolding() const
    {
        return _count;
    }

    static double snap(double scale)
    {
        return std::fabs(scale - 1.0) < SnapBand ? 1.0 : scale;
    }

private:
    void begin(const Hand hands[2], const bool held[2], int count)
    {
        _count = count;
        _held[0] = held[0];
        _held[1] = held[1];
        _startModel = model;
        _startScale = model.scale;
        if (count == 1) {
            const Pose& h = hands[held[0] ? 0 : 1].pose;
            Quat inv = conjugate(h.orientation);
            _offsetRot = normalized(inv * model.orientation);
            _offsetPos = rotate(inv, model.position - h.position);
        }
        else if (count == 2) {
            Vec3 a = hands[0].pose.position, b = hands[1].pose.position;
            _startDistance = length(b - a);
            _startDir = b - a;
            _startMiddle = (a + b) * 0.5;
        }
    }

    int _count = 0;
    bool _held[2] = {false, false};
    ModelPose _startModel;
    double _startScale = 1.0;
    Quat _offsetRot;
    Vec3 _offsetPos;
    double _startDistance = 0;
    Vec3 _startDir;
    Vec3 _startMiddle;
};

// A pinch with a dead band, so a hand hovering at the threshold does not flicker between
// holding and letting go: closes under 2 cm between thumb tip and index tip, opens over 3.5 cm.
struct Pinch
{
    static constexpr double Close = 0.020;
    static constexpr double Open = 0.035;
    bool closed = false;

    bool update(double distance)
    {
        closed = closed ? distance < Open : distance < Close;
        return closed;
    }
};

// The same for a controller's grip or trigger value (0 .. 1).
struct Squeeze
{
    bool closed = false;

    bool update(double value)
    {
        closed = closed ? value > 0.35 : value > 0.65;
        return closed;
    }
};

}  // namespace Fission180XR
