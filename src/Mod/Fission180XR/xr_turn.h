// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 VR: whose turn it is with the VR session. Two threads use it, never both at once:
//
//   the GUI thread   every call of the module (VrView's methods) is one turn;
//   the keeper       a second thread that sleeps, and takes over when the GUI thread stays away for
//                    too long (Fission computes): it then shows frames of its own until the GUI
//                    thread wants a turn again, which it gets after at most one frame.
//
// No OpenXR, no OpenGL, no Python: tests/test_xr_turn.cpp runs it on its own (also under
// ThreadSanitizer). All of the session's data belongs to whoever has the turn; the mutex is held only
// while the turn changes hands.

#pragma once

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <exception>
#include <functional>
#include <mutex>
#include <system_error>
#include <thread>

namespace Fission180XR
{

class Turn
{
public:
    using Clock = std::chrono::steady_clock;
    using Ms = std::chrono::milliseconds;

    // What the keeper does, all of it on its own thread while it has the turn. None may throw.
    struct Work
    {
        std::function<void()> began;      // the thread started / ends (its name, Java)
        std::function<void()> ended;
        // how long the GUI thread may stay away now (0: the keeper is not wanted now)
        std::function<Ms()> patience;
        std::function<bool()> takeOver;   // false: it cannot (then giveBack is not called)
        // one frame; how long to wait before the next one (0: at once), or less than 0: enough
        std::function<Ms()> frame;
        std::function<void()> giveBack;
    };

    ~Turn()
    {
        stop();
    }

    bool start(Work work)
    {
        stop();
        _work = std::move(work);
        _quit = false;
        _left = Clock::now();
        try {
            _thread = std::thread([this] { run(); });
        }
        catch (const std::system_error&) {
            return false;
        }
        return true;
    }

    // Ends the keeper (it gives back what it has first). By the GUI thread, also while it has the turn.
    void stop()
    {
        {
            std::lock_guard<std::mutex> lock(_mutex);
            _quit = true;
        }
        _changed.notify_all();
        if (_thread.joinable()) {
            _thread.join();
        }
    }

    // The keeper never takes over while this is set (VR's OpenGL context was left current).
    void block(bool blocked)
    {
        std::lock_guard<std::mutex> lock(_mutex);
        _blocked = blocked;
    }

    enum Kind
    {
        Frame,  // ends the keeper's taking over
        Word    // a word in between its frames, without OpenGL: it goes on after it
    };

    // The turn of the calling thread (a turn inside a turn is the same one).
    void enter(Kind kind)
    {
        std::unique_lock<std::mutex> lock(_mutex);
        const std::thread::id me = std::this_thread::get_id();
        if (_depth > 0 && _owner == me) {
            ++_depth;
            if (kind == Frame) {
                _frameTurn = true;
            }
            return;
        }
        int& waiting = kind == Frame ? _frames : _words;
        ++waiting;
        _changed.notify_all();
        _changed.wait(lock, [&] { return _depth == 0 && (kind == Word || !_takenOver); });
        --waiting;
        _owner = me;
        _depth = 1;
        _frameTurn = kind == Frame;
        if (_frameTurn) {
            const auto away = std::chrono::duration<double, std::milli>(Clock::now() - _left).count();
            if (away < 250.0) {  // (how long Fission usually stays away between two calls)
                _usual += 0.1 * (away - _usual);
            }
        }
    }

    void leave()
    {
        {
            std::lock_guard<std::mutex> lock(_mutex);
            if (_depth == 0 || --_depth > 0) {
                return;
            }
            _owner = std::thread::id();
            if (_frameTurn) {
                _left = Clock::now();
            }
        }
        _changed.notify_all();
    }

    class Hold
    {
    public:
        Hold(Turn& turn, Kind kind)
            : _turn(turn)
        {
            _turn.enter(kind);
        }
        ~Hold()
        {
            _turn.leave();
        }
        Hold(const Hold&) = delete;
        Hold& operator=(const Hold&) = delete;

    private:
        Turn& _turn;
    };

    // How long the GUI thread usually stays away between two turns (ms; only for who has the turn).
    double usualMs() const
    {
        return _usual;
    }

private:
    void run()
    {
        if (_work.began) {
            _work.began();
        }
        std::unique_lock<std::mutex> lock(_mutex);
        while (!_quit) {
            if (_depth > 0 || _frames > 0 || _words > 0 || _blocked) {
                _changed.wait(lock);  // (who has the turn says so when it leaves)
                continue;
            }
            // (nobody has the turn and the mutex is held: the session may be looked at)
            const Ms patience = _work.patience();
            if (patience.count() <= 0) {
                _changed.wait(lock);
                continue;
            }
            const auto due = _left + patience;
            if (Clock::now() < due) {
                _changed.wait_until(lock, due);
                continue;
            }
            takeOver(lock);
        }
        lock.unlock();
        if (_work.ended) {
            _work.ended();
        }
    }

    // The keeper's turn: many frames, with words of the GUI thread in between.
    void takeOver(std::unique_lock<std::mutex>& lock)
    {
        auto mine = [&] {
            _owner = std::this_thread::get_id();
            _depth = 1;
        };
        auto free = [&] {
            _owner = std::thread::id();
            _depth = 0;
        };
        mine();
        _takenOver = true;
        lock.unlock();
        const bool ok = _work.takeOver();
        lock.lock();
        while (ok && !_quit && _frames == 0) {
            lock.unlock();
            const Ms pause = _work.frame();
            lock.lock();
            if (pause.count() < 0) {
                break;
            }
            if (_words > 0 || pause.count() > 0) {
                free();
                _changed.notify_all();
                const auto until = Clock::now() + pause;
                _changed.wait_until(lock, until, [&] { return _quit || _frames > 0; });
                _changed.wait(lock, [&] { return _depth == 0 && (_words == 0 || _quit || _frames > 0); });
                mine();
            }
        }
        lock.unlock();
        if (ok) {
            _work.giveBack();
        }
        lock.lock();
        _takenOver = false;
        _left = Clock::now();
        free();
        _changed.notify_all();
    }

    std::mutex _mutex;
    std::condition_variable _changed;
    std::thread _thread;
    Work _work;
    // (all of these: under the mutex)
    std::thread::id _owner;
    int _depth = 0;           // 0: nobody has the turn
    bool _frameTurn = false;
    bool _takenOver = false;  // the keeper shows frames (it may leave the turn free for a word)
    bool _quit = true;
    bool _blocked = false;
    int _frames = 0, _words = 0;  // who waits
    Clock::time_point _left = Clock::now();
    double _usual = 10.0;
};

// How long the GUI thread may stay away before the keeper takes over: three frames of the headset, or
// half as long again as Fission usually takes, within 40 .. 100 ms (one or two late frames nobody
// notices; from about a tenth of a second on the picture visibly sticks to the head).
inline std::chrono::milliseconds turnPatience(double framePeriodMs, double usualMs)
{
    const double ms = std::max(3.0 * framePeriodMs, 1.5 * usualMs);
    return std::chrono::milliseconds(static_cast<long long>(std::min(100.0, std::max(40.0, ms))));
}

}  // namespace Fission180XR
